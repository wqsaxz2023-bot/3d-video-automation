# R2 第二批路径：40 mm 宽刷面 X 窗口接触（替代整截面投影）、接触法向 / 掠射、左右镜像（含非对称变体）、R 速度插值收敛
# 用法：python3 path2.py <原 GLB> <输出目录>
import sys, json, math, csv
import numpy as np, trimesh
from scipy.interpolate import CubicSpline

GLB, OUT = sys.argv[1:3]
PX, PY, HEEL_Z, HALF_W, COMP = -115.0, -40.0, 266.0, 20.0, 3.0
sc = trimesh.load(GLB, force="scene")
MAT = {"大底深灰": "大底", "中底白": "白边", "鞋面灰白": "鞋面", "鞋口橙": "鞋口"}
mats = {}
for node in sc.graph.nodes_geometry:
    if not node.replace("_", " ").startswith("X01"): continue
    T, g = sc.graph[node]; m = sc.geometry[g].copy(); m.apply_transform(T)
    v = m.vertices * 1000.0; m.vertices = np.c_[v[:, 0], -v[:, 2], v[:, 1]]
    z = next((z for k, z in MAT.items() if k in (getattr(m.visual.material, "name", "") or "")), None)
    if z: mats[z] = trimesh.util.concatenate([mats[z], m]) if z in mats else m

def variant(mats, kind):
    out = {}
    for k, m in mats.items():
        m = m.copy(); v = m.vertices.copy()
        xl = v[:, 2] - HEEL_Z; lat = v[:, 0] - PX            # 鞋局部：沿鞋长 = Z，左右 = X
        if kind == "非对称":                                   # 内侧（lat<0）足弓 90～170 收窄 15%
            w = np.clip(1 - np.abs(xl - 130) / 40, 0, 1) * 0.15
            v[:, 0] = np.where(lat < 0, PX + lat * (1 - w), v[:, 0])
        if kind.endswith("镜像"):
            v[:, 0] = PX - (v[:, 0] - PX)
        m.vertices = v; out[k] = m
    return out

def dense_section(m, z, step=0.5):
    s = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if s is None: return None
    pts = []
    for line in s.discrete:
        line = np.asarray(line)[:, :2]
        for a, b in zip(line[:-1], line[1:]):
            n = max(int(np.linalg.norm(b - a) / step), 1)
            pts.append(a + (b - a) * np.linspace(0, 1, n, endpoint=False)[:, None])
    return np.vstack(pts) - [PX, PY] if pts else None

def contact(secs, th):
    """鞋转 θ：窗口 |x|≤20 内最外点 R、窗口内压缩 3 mm 范围接触到的区域、该点法向与刷头轴夹角；整截面投影 R 对照"""
    t = math.radians(th); c, s = math.cos(t), math.sin(t)
    allp = {k: np.c_[c * p[:, 0] - s * p[:, 1], s * p[:, 0] + c * p[:, 1]] for k, p in secs.items() if p is not None}
    if not allp: return None
    Rproj = max(p[:, 1].max() for p in allp.values())
    win = {k: p[np.abs(p[:, 0]) <= HALF_W] for k, p in allp.items()}
    win = {k: p for k, p in win.items() if len(p)}
    if not win: return {"R窗口": None, "R投影": Rproj, "区域": "窗口无鞋面"}
    R = max(p[:, 1].max() for p in win.values())
    zones = sorted({k for k, p in win.items() if (p[:, 1] >= R - COMP).any()})
    k0 = max(win, key=lambda k: win[k][:, 1].max()); p = win[k0]; i = int(np.argmax(p[:, 1]))
    nb = p[np.linalg.norm(p - p[i], axis=1) < 4]
    ang = 0.0
    if len(nb) > 3:
        d = nb - nb.mean(0); _, _, vt = np.linalg.svd(d); tang = vt[0]; nrm = np.array([-tang[1], tang[0]])
        ang = math.degrees(math.acos(min(1, abs(nrm[1]))))
    return {"R窗口": round(R, 2), "R投影": round(Rproj, 2), "区域": "+".join(zones), "主区域": k0, "法向夹角": round(ang, 1)}

ZS = np.arange(270, 527, 8); THS = np.arange(-180, 180, 4)
res, rows = {}, []
for name, M in (("左（原示意鞋）", mats), ("右=镜像", variant(mats, "镜像")), ("左-非对称", variant(mats, "非对称")), ("右-非对称镜像", variant(mats, "非对称镜像"))):
    grid = {}
    for z in ZS:
        secs = {k: dense_section(m, z) for k, m in M.items()}
        for th in THS:
            c = contact(secs, th)
            if c is None: continue
            grid[(int(z), int(th))] = c
            if name.startswith("左（"):
                rows.append({"Z": int(z), "θ": int(th), **c, "掠射(>60°)": c.get("法向夹角", 0) > 60})
    res[name] = grid
with open(f"{OUT}/path2_window_contact.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=["Z", "θ", "R窗口", "R投影", "区域", "主区域", "法向夹角", "掠射(>60°)"]); w.writeheader()
    [w.writerow({k: r.get(k) for k in w.fieldnames}) for r in rows]
L = res["左（原示意鞋）"]
summ = {"采样点": len(L),
        "窗口无鞋面": sum(1 for v in L.values() if v["R窗口"] is None),
        "R投影-R窗口>2mm 的点": sum(1 for v in L.values() if v["R窗口"] is not None and v["R投影"] - v["R窗口"] > 2),
        "R投影-R窗口 最大": round(max((v["R投影"] - v["R窗口"]) for v in L.values() if v["R窗口"] is not None), 1),
        "掠射(法向夹角>60°)点": sum(1 for v in L.values() if v.get("法向夹角", 0) > 60),
        "同时接触多区域的点": sum(1 for v in L.values() if "+" in v.get("区域", ""))}
def diff(a, b):
    n = same = 0; dR = []
    for k in a:
        if k in b and a[k]["R窗口"] is not None and b[k]["R窗口"] is not None:
            n += 1; same += a[k]["主区域"] == b[k]["主区域"]; dR.append(abs(a[k]["R窗口"] - b[k]["R窗口"]))
    return {"比较点": n, "主区域一致比例": round(same / max(n, 1), 3), "|ΔR|最大": round(max(dR), 1), "|ΔR|均值": round(float(np.mean(dR)), 2)}
mirror = {"对称示意鞋 左 vs 镜像右": diff(L, res["右=镜像"]),
          "非对称变体 左 vs 镜像右": diff(res["左-非对称"], res["右-非对称镜像"])}

# 速度收敛：大底 ±20° @0.9 Hz、鞋面侧 ±35° @0.7 Hz，Z=420；θ 步长 2/1/0.5°，以及 0.5° 网格三次样条
conv = []
z = 420; secs = {k: dense_section(m, z) for k, m in mats.items()}
for seg, c0, amp, fq in (("大底", 0, 20, 0.9), ("鞋面侧", 90, 35, 0.7)):
    for step in (2.0, 1.0, 0.5):
        th = np.arange(c0 - amp, c0 + amp + 1e-6, step)
        R = np.array([contact(secs, x)["R窗口"] or np.nan for x in th])
        # θ(t) = c0 + amp·sin(ωt)，dR/dt = dR/dθ · dθ/dt，最大 dθ/dt = amp·ω（在中心）
        dRdth = np.gradient(R, th)
        w = 2 * math.pi * fq; dthdt = amp * w * np.sqrt(np.clip(1 - ((th - c0) / amp) ** 2, 0, 1))
        conv.append({"段": seg, "θ步长°": step, "max|dR/dt| mm/s": round(float(np.nanmax(np.abs(dRdth * dthdt))), 1), "R起伏mm": round(float(np.nanmax(R) - np.nanmin(R)), 2)})
    th = np.arange(c0 - amp, c0 + amp + 1e-6, 0.5); R = np.array([contact(secs, x)["R窗口"] for x in th])
    cs = CubicSpline(th, R); tt = np.linspace(0, 1 / fq, 2000); thv = c0 + amp * np.sin(2 * math.pi * fq * tt)
    v = cs(thv, 1) * amp * 2 * math.pi * fq * np.cos(2 * math.pi * fq * tt)
    conv.append({"段": seg, "θ步长°": "0.5 + 三次样条", "max|dR/dt| mm/s": round(float(np.abs(v).max()), 1), "R起伏mm": round(float(R.max() - R.min()), 2)})
json.dump({"窗口接触汇总": summ, "左右镜像": mirror, "速度收敛_Z420": conv}, open(f"{OUT}/path2_results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(json.dumps({"窗口接触汇总": summ, "左右镜像": mirror, "速度收敛_Z420": conv}, ensure_ascii=False, indent=1))
