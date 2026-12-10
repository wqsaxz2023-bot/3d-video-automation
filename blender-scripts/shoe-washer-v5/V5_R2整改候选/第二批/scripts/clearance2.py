# R2 第二批实体检查：FCL 三角网格精确最小距离 / 相交（双向，不依赖采样）+ 解析核对 + 采样收敛对照
# 原模型与候选模型各跑一遍。距离单位 mm；0 表示接触或相交（FCL 相交时距离记 0，另报 in_collision）。
# 用法：python3 clearance2.py <原 GLB> <候选 GLB> <输出目录>
import sys, json, math
import numpy as np, trimesh
from trimesh.collision import CollisionManager

ORIG, CAND, OUT = sys.argv[1:4]
PX, PY, BZ0, HEEL_Z, SOLE_Y = -115.0, -40.0, 400.0, 266.0, 10.0

def load(glb):
    sc = trimesh.load(glb, force="scene"); parts = {}
    for node in sc.graph.nodes_geometry:
        T, g = sc.graph[node]; m = sc.geometry[g].copy(); m.apply_transform(T)
        v = m.vertices * 1000.0; m.vertices = np.c_[v[:, 0], -v[:, 2], v[:, 1]]
        key = node.replace("_", " ")
        parts[key] = trimesh.util.concatenate([parts[key], m]) if key in parts else m
    return parts
def get(P, prefix, side=None):
    ms = [m for k, m in P.items() if k.startswith(prefix) and (side is None or side in k)]
    return trimesh.util.concatenate(ms)
def comps(m, keep): return trimesh.util.concatenate([c for c in m.split(only_watertight=False) if keep(c)])
def Tz(dz): T = np.eye(4); T[2, 3] = dz; return T
def Ty(dy): T = np.eye(4); T[1, 3] = dy; return T
def Rz(deg): return trimesh.transformations.rotation_matrix(math.radians(deg), [0, 0, 1], [PX, PY, 0])
def dist(a, b, Ta=None, Tb=None):
    cm = CollisionManager(); cm.add_object("b", b, transform=Tb if Tb is not None else np.eye(4))
    hit = cm.in_collision_single(a, transform=Ta if Ta is not None else np.eye(4))
    d = 0.0 if hit else cm.min_distance_single(a, transform=Ta if Ta is not None else np.eye(4))
    return round(float(d), 2), bool(hit)

def windowed_R(shoe, theta, bz, half_w=20.0, zspan=(-26, 26)):
    """刷面宽 40（X 窗口 ±20），刷毛高度 BZ±26 内，鞋转 θ 后在窗口里的最外 +Y 点到轴心距离；无点则返回 None"""
    best = None
    for dz in np.linspace(zspan[0], zspan[1], 7):
        s = shoe.section(plane_origin=[0, 0, bz + dz], plane_normal=[0, 0, 1])
        if s is None: continue
        v = trimesh.transform_points(np.c_[np.asarray(s.vertices)[:, :2], np.zeros(len(s.vertices))], Rz(theta))
        sel = np.abs(v[:, 0] - PX) <= half_w
        if sel.any():
            y = float(v[sel, 1].max() - PY); best = y if best is None else max(best, y)
    return best

res = {}
for tag, glb in (("原V5", ORIG), ("R2候选", CAND)):
    P = load(glb); r = {}
    B05, B07, A04 = get(P, "B05"), get(P, "B07"), get(P, "A04")
    coup = comps(B05, lambda c: abs((c.bounds[1][2] - c.bounds[0][2]) - 18) < 2.5 or abs((c.bounds[1][2] - c.bounds[0][2]) - 20) < 2.5)
    drip = comps(A04, lambda c: c.bounds[1][2] - c.bounds[0][2] < 5 and c.bounds[0][2] > 598)
    # C1 细扫：BZ 500～531，步长 0.25；精确距离
    c1 = []
    for bz in np.arange(500, 531.01, 0.25):
        d1, h1 = dist(B07, coup, Tz(bz - BZ0)); d2, h2 = dist(B07, drip, Tz(bz - BZ0))
        c1.append({"BZ": float(bz), "滑架↔联轴器": d1, "相交1": h1, "滑架↔干区底板": d2, "相交2": h2})
    r["C1_fine"] = c1
    first_hit = lambda k: next((x["BZ"] for x in c1 if x[k]), None)
    r["C1_首次相交BZ"] = {"联轴器": first_hit("相交1"), "干区底板": first_hit("相交2")}
    # C2 刷头刚性件 ↔ 鞋：刷毛尖面放在窗口接触位置（R），检查刚性件距离；窗口内无鞋面的位姿单列
    shoe = get(P, "X01"); brush = get(P, "C05", "左")
    rigid = comps(brush, lambda c: (c.bounds[1][1] - c.bounds[0][1] < 9.5) or c.bounds[0][1] > 40 or (c.bounds[1][2] - c.bounds[0][2] < 7))
    extra = [get(P, k, "左") for k in ("C11",) if any(x.startswith(k) for x in P)]
    rigid_all = trimesh.util.concatenate([rigid] + extra)
    c2, nowin = [], 0
    bz_hi = 526 if tag == "R2候选" else 506
    for bz in (300, 340, 380, 420, 460, 500, bz_hi):
        for th in range(-180, 180, 15):
            R = windowed_R(shoe, th, bz)
            if R is None: nowin += 1; continue
            dY = R - 50.0                                     # 刷毛尖面原在 R=50
            d, h = dist(rigid_all, shoe, Ty(dY) @ Tz(bz - BZ0), Rz(th))
            c2.append({"BZ": bz, "θ": th, "R窗口": round(R, 1), "刚性件↔鞋": d, "相交": h})
    r["C2_min"] = min(c2, key=lambda x: x["刚性件↔鞋"]); r["C2_相交数"] = sum(x["相交"] for x in c2); r["C2_位姿数"] = len(c2); r["C2_窗口无鞋面位姿"] = nowin
    # C3 刷头组（刷头 + 新增钩/限位）↔ 撑臂，θ 120～240 步长 2，按窗口贴合 + 后退
    arm = get(P, "D01", "左"); grp = trimesh.util.concatenate([brush] + [get(P, k, "左") for k in ("C09", "C11") if any(x.startswith(k) for x in P)])
    c3 = {}
    for bz in (300, 362, 400, 417, 430):
        row = {}
        for back in (0, 30, 45):
            m = 1e9
            for th in range(120, 241, 2):
                R = windowed_R(shoe, th, bz) or 50.0
                d, h = dist(grp, arm, Ty(max(R - 50, 0) + back) @ Tz(bz - BZ0), Rz(th)); m = min(m, d)
            row[f"后退{back}"] = m
        c3[str(bz)] = row
    r["C3_arm"] = c3
    # C5 鞋尖：示意鞋最高点；刷毛区 / 顶部端刷下缘可达高度
    top = float(shoe.bounds[1][2]); apex = shoe.vertices[np.argmax(shoe.vertices[:, 2])]
    r["C5"] = {"鞋最高点Z": round(top, 1), "最高点距轴心": round(float(np.hypot(apex[0] - PX, apex[1] - PY)), 1),
               "BZ上限(3mm,解析)": None}
    # C7 旋转鞋 + 撑臂 ↔ 中隔板，θ 每 5°
    D03 = get(P, "D03"); rot = trimesh.util.concatenate([shoe, arm])
    r["C7_min"] = min(dist(rot, D03, Rz(th))[0] for th in range(0, 360, 5))
    res[tag] = r

# 解析核对：螺母 r11 与联轴器 r9 同轴；滑架顶面 = BZ+70
res["解析"] = {"原V5 螺母顶面接触联轴器下表面": "BZ+70 = 580 → BZ = 510（同轴，径向重叠 9 mm）",
              "候选 滑架顶面接触干区底板": "BZ+70 = 600 → BZ = 530",
              "说明": "接触边界是几何零间隙；可用上限 = 接触边界 − 设计间隙 − 公差链（待定），不能称为精确机械上限"}
res["原V5"]["C5"]["BZ上限(3mm,解析)"] = 510 - 3
res["R2候选"]["C5"]["BZ上限(3mm,解析)"] = 530 - 3
# 采样收敛对照：原模型 BZ=505 滑架↔联轴器，单侧采样带符号距离 vs FCL
P = load(ORIG); B07 = get(P, "B07"); coup = comps(get(P, "B05"), lambda c: c.bounds[0][2] > 575)
conv = []
for sp in (4.0, 2.0, 1.0, 0.5):
    n = int(max(B07.area / sp ** 2, 300)); p, _ = trimesh.sample.sample_surface_even(B07, n, seed=3)
    sd = trimesh.proximity.signed_distance(coup, np.asarray(p) + [0, 0, 105])
    conv.append({"采样间距mm": sp, "点数": n, "采样法间隙": round(float(-sd.max()), 3)})
conv.append({"FCL精确": dist(B07, coup, Tz(105))[0]})
res["收敛对照_BZ505"] = conv
json.dump(res, open(f"{OUT}/clearance2_results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
for t in ("原V5", "R2候选"):
    r = res[t]; print(t, json.dumps({k: v for k, v in r.items() if k != "C1_fine"}, ensure_ascii=False))
print(json.dumps(res["收敛对照_BZ505"], ensure_ascii=False))
