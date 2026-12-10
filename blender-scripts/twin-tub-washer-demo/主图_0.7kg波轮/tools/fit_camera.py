#!/usr/bin/env python3
"""用真实模型几何反算相机，使渲染角度与参考主图一致（不改模型比例）。

拟合参数：az（方位）、el（俯角）、fov（竖直视场）、dist（距离）、sx/sy（画面平移，等同 three.js setViewOffset）。
目标（参考图实测，tools/ref_features.py）：
  面板紫色圆环椭圆的中心、长短轴比、倾角 —— 决定俯角与朝向（绝对大小取决于面板画法，不参与）
  出水嘴尖位置、产品顶边、左边（y 400–900）、右边（y 300–550，下方混入地面阴影不用）、底边（低权重）
相机模型与 web/js/product.js 完全一致：target=(0,-0.12,0)，up=+Y，竖直 fov，方图。
输出 build/camera_fit.json，并打印各项残差。
"""
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
B = ROOT / "build"
D = 1265
TARGET = np.array([0.0, -0.12, 0.0])
REF = json.load(open(B / "ref_features.json"))
META = json.load(open(B / "web/product.json"))
BUF = (B / "web/product.bin").read_bytes()


def role_pos(role):
    r = META["roles"][role]
    return np.frombuffer(BUF, np.float32, r["nverts"] * 3, r["pos_offset"]).reshape(-1, 3).astype(np.float64)


body, base, lid, trim, edge = (role_pos(k) for k in ["body", "base", "lid_glass", "trim", "lid_edge"])
SIL = np.concatenate([body[::23], base[::90], lid[::15], trim[::30], edge[::150]])  # 约 2 万点，足够定轮廓
# 面板圆环：半径 44mm（web/js/panel.js PANEL.ringR），圆心 = 玻璃盖中心，高度取玻璃面在 r≈44mm 处的实测高度
lc = (np.array(META["roles"]["lid_glass"]["min"]) + np.array(META["roles"]["lid_glass"]["max"])) / 2
rr = np.hypot(lid[:, 0] - lc[0], lid[:, 2] - lc[2])
top = lid[:, 1] > lid[:, 1].max() - 0.008
# 顶面中部 CAD 顶点稀疏，用顶面顶点拟合 y = c0 + c1·r² 求 r=44mm 处高度
cf = np.polyfit(rr[top] ** 2, lid[top, 1], 1)
ring_y = float(np.polyval(cf, 0.044 ** 2))
print(f"玻璃顶面 r=44mm 处高度 {ring_y*1000:.1f}mm（顶点 {top.sum()} 个，中心 {np.polyval(cf, 0)*1000:.1f}mm）")
th = np.linspace(0, 2 * np.pi, 720, endpoint=False)
RING = np.stack([lc[0] + 0.044 * np.cos(th), np.full_like(th, ring_y), lc[2] + 0.044 * np.sin(th)], -1)
# 出水嘴尖：口沿件在正前方（|z|<3mm、x>100mm）的最低点
sel = (np.abs(trim[:, 2]) < 0.003) & (trim[:, 0] > 0.10)
SPOUT = trim[sel][np.argmin(trim[sel][:, 1])]


def project(P, p):
    az, el, fov, dist, sx, sy = p
    a, e = np.radians(az), np.radians(el)
    cam = TARGET + dist * np.array([np.cos(e) * np.sin(a), np.sin(e), np.cos(e) * np.cos(a)])
    f = TARGET - cam; f /= np.linalg.norm(f)
    r = np.cross(f, [0, 1, 0]); r /= np.linalg.norm(r)
    u = np.cross(r, f)
    q = P - cam
    xc, yc, zc = q @ r, q @ u, q @ f
    t = np.tan(np.radians(fov) / 2)
    nx, ny = xc / zc / t, yc / zc / t
    return np.stack([(nx + 1) / 2 * D - sx, (1 - ny) / 2 * D - sy], -1)


def ellipse(pts):
    seg = np.linalg.norm(np.roll(pts, -1, 0) - pts, axis=1)  # 按弧长加权 = 像素均匀分布
    w = seg / seg.sum()
    c = (pts * w[:, None]).sum(0)
    d = pts - c
    C = (d * w[:, None]).T @ d
    ev, evec = np.linalg.eigh(C)
    ang = np.degrees(np.arctan2(evec[1, 1], evec[0, 1]))
    return c, np.sqrt(2 * ev[1]), np.sqrt(2 * ev[0]), ang


def ang_diff(a, b):
    d = (a - b) % 180
    return min(d, 180 - d)


ROWS_L = {int(y): v[0] for y, v in REF["rows"].items() if 400 <= int(y) <= 900}
ROWS_R = {int(y): v[1] for y, v in REF["rows"].items() if 300 <= int(y) <= 550}


LY = np.array(list(ROWS_L.keys())); LX = np.array(list(ROWS_L.values()))
RY = np.array(list(ROWS_R.keys())); RX = np.array(list(ROWS_R.values()))


def edges(px):
    # 按 8px 行分箱求每行最左/最右（向量化）
    bi = np.clip((px[:, 1] / 8).astype(int), 0, D // 8 + 1)
    mn = np.full(D // 8 + 2, np.inf); mx = np.full(D // 8 + 2, -np.inf)
    np.minimum.at(mn, bi, px[:, 0]); np.maximum.at(mx, bi, px[:, 0])
    l = mn[(LY / 8).astype(int)]; r = mx[(RY / 8).astype(int)]
    return np.where(np.isfinite(l), l - LX, 60.0), np.where(np.isfinite(r), r - RX, 60.0)


def residuals(p):
    R = REF["ring"]
    c, a, b, ang = ellipse(project(RING, p))
    sp = project(SPOUT[None], p)[0]
    px = project(SIL, p)
    el_, er_ = edges(px)
    res = {
        "环心x": (c[0] - R["cx"], 3), "环心y": (c[1] - R["cy"], 3),
        # 圆环绝对大小取决于面板画法（不是相机），只用长短轴比（≈俯角）和倾角（≈方位）
        "环轴比×100": ((b / a - R["b"] / R["a"]) * 100, 4), "环倾角°": (ang_diff(ang, R["angle_deg"]), 3),
        "嘴尖x": (sp[0] - REF["spout"]["tip_x"], 1.5), "嘴尖y": (sp[1] - REF["spout"]["tip_y"], 1.5),
        "顶边": (px[:, 1].min() - REF["bbox"]["top"], 1),
        "左边均值": (el_.mean(), 1), "右边均值": (er_.mean(), 1.5),
        "底边": (px[:, 1].max() - REF["base_bottom"], 1.2),
    }
    return res


def loss(p):
    if not (5 < p[2] < 60 and p[3] > 0.3 and 0 < p[1] < 80):
        return 1e12
    return sum((v * w) ** 2 for v, w in residuals(p).values())


def nelder_mead(f, x0, step, iters=3000, tol=1e-6):
    n = len(x0)
    pts = [np.array(x0, float)] + [np.array(x0, float) + np.eye(n)[i] * step[i] for i in range(n)]
    vals = [f(x) for x in pts]
    for _ in range(iters):
        o = np.argsort(vals); pts = [pts[i] for i in o]; vals = [vals[i] for i in o]
        if abs(vals[-1] - vals[0]) < tol * (1 + abs(vals[0])):
            break
        c = np.mean(pts[:-1], 0)
        xr = c + (c - pts[-1]); fr = f(xr)
        if fr < vals[0]:
            xe = c + 2 * (c - pts[-1]); fe = f(xe)
            pts[-1], vals[-1] = (xe, fe) if fe < fr else (xr, fr)
        elif fr < vals[-2]:
            pts[-1], vals[-1] = xr, fr
        else:
            xc = c + 0.5 * (pts[-1] - c); fc = f(xc)
            if fc < vals[-1]:
                pts[-1], vals[-1] = xc, fc
            else:
                pts = [pts[0] + 0.5 * (x - pts[0]) for x in pts]; vals = [f(x) for x in pts]
    return pts[0], vals[0]


def main():
    best = None
    for az0 in (98, 106, 114):
        for el0 in (38, 48, 58):
            for fov0 in (20, 34):
                x, v = nelder_mead(loss, [az0, el0, fov0, 1.6, -250, -60], [4, 4, 5, 0.2, 40, 40], iters=900)
                if best is None or v < best[1]:
                    best = (x, v)
    x, v = nelder_mead(loss, best[0], [1, 1, 2, 0.05, 10, 10], iters=6000, tol=1e-9)
    names = ["az", "el", "fov", "dist", "shiftX", "shiftY"]
    fit = dict(zip(names, [round(float(t), 4) for t in x]))
    res = residuals(x)
    print("相机：", fit, " loss", round(v, 1))
    for k, (val, w) in res.items():
        print(f"  {k:6s} {val:+7.1f}")
    px = project(SIL, x)
    fit["bbox"] = {"left": float(px[:, 0].min()), "right": float(px[:, 0].max()), "top": float(px[:, 1].min()), "bottom": float(px[:, 1].max())}
    fit["residuals"] = {k: round(float(val), 2) for k, (val, w) in res.items()}
    fit["ring_y_m"] = ring_y
    (B / "camera_fit.json").write_text(json.dumps(fit, ensure_ascii=False, indent=1))
    print("产品外框", {k: round(v_) for k, v_ in fit["bbox"].items()})


if __name__ == "__main__":
    main()
