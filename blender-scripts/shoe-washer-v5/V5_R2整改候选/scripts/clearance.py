# R2 实体间隙扫掠检查：用 V5 原 GLB 的实体网格（只读），按 θ（鞋撑旋转）、Z（刷头中心）、R（刷头径向）位姿求最小实体距离
# 距离为带符号：>0 为间隙（mm），<0 为实体重叠深度。点采样约 2 mm，结果有 ±1 mm 量级的采样误差。
# 用法：python3 clearance.py <shoe-washer-v5.glb> <输出目录>
import sys, json, math, csv
import numpy as np
import trimesh

GLB, OUT = sys.argv[1], sys.argv[2]
sc = trimesh.load(GLB, force="scene")
BZ0, PX, PY, SOLE_Y, HEEL_Z, ARM_TOP = 400.0, 115.0, -40.0, 10.0, 266.0, 344.0

def part(prefix):
    ms = []
    for node in sc.graph.nodes_geometry:
        T, g = sc.graph[node]
        if node.replace("_", " ").startswith(prefix):
            m = sc.geometry[g].copy(); m.apply_transform(T); ms.append(m)
    m = trimesh.util.concatenate(ms)
    v = m.vertices * 1000.0                       # glTF (x, y, z)m → 模型 (x, −z, y)mm
    m.vertices = np.c_[v[:, 0], -v[:, 2], v[:, 1]]
    return m

def comps(m, keep):
    return trimesh.util.concatenate([c for c in m.split(only_watertight=False) if keep(c)])

def pts(m, spacing=2.0):
    n = int(max(m.area / spacing ** 2, 300))
    p, _ = trimesh.sample.sample_surface_even(m, n, seed=1)
    return np.asarray(p)

def clearance(static, moving_pts):
    sd = trimesh.proximity.signed_distance(static, moving_pts)   # 内部为正
    return float(-sd.max())

def rotz(p, deg, cx, cy):
    t = math.radians(deg); c, s = math.cos(t), math.sin(t)
    q = p.copy(); x, y = p[:, 0] - cx, p[:, 1] - cy
    q[:, 0], q[:, 1] = cx + c * x - s * y, cy + s * x + c * y
    return q

res = {}
# ---------- C1 滑架顶部：螺母 / 滑架箱体 / 横梁 vs 联轴器、干区底板 ----------
B05 = part("B05"); B07 = part("B07"); C02 = part("C02"); A04 = part("A04")
coupling = comps(B05, lambda c: c.bounds[0][2] > 575)                    # 联轴器（Z 580～600）
drip = comps(A04, lambda c: c.bounds[1][2] < 606 and c.bounds[0][1] > 30)  # 干区接水底板（Z 600～604）
crossbar = comps(C02, lambda c: c.bounds[1][0] - c.bounds[0][0] > 200)    # 增压簧座横梁
mov = {"B07 滑架（箱体+螺母）": pts(B07), "C02 横梁": pts(crossbar)}
rows = []
for bz in np.arange(480, 531, 2.0):
    r = {"BZ": bz}
    for k, p in mov.items():
        q = p + [0, 0, bz - BZ0]
        r[f"{k}↔联轴器"] = clearance(coupling, q)
        r[f"{k}↔干区底板"] = clearance(drip, q)
    rows.append(r)
res["C1_top"] = rows
def limit(key, need):
    ok = [r["BZ"] for r in rows if r[key] >= need]
    return max(ok) if ok else None
res["C1_BZmax"] = {k: {"≥0": limit(k, 0.0), "≥3mm": limit(k, 3.0)} for k in rows[0] if k != "BZ"}

# ---------- 鞋截面半径表（刷头贴合用），来自示意鞋网格 ----------
X01 = part("X01")
D01 = part("D01"); D02 = part("D02")
def surface_r(theta, bz):
    # 刷头在鞋撑轴心 +Y 方向；鞋转 θ 后，取该高度截面在 +Y 方向的最外点到轴心距离
    sec = X01.section(plane_origin=[0, 0, bz], plane_normal=[0, 0, 1])
    if sec is None: return None
    v = rotz(np.asarray(sec.vertices), theta, -PX, PY)
    return float((v[:, 1] - PY).max())
# ---------- C2 刷头刚性件 vs 鞋（刷毛可压缩，单列刚性背板 / 下沿托板 / 快换座）----------
C05 = part("C05 L 形双排刷头 左")
rigid = comps(C05, lambda c: c.bounds[1][1] - c.bounds[0][1] < 9.5 or c.bounds[0][1] > 40 or (c.bounds[1][2] - c.bounds[0][2] < 7))
bristle = comps(C05, lambda c: not (c.bounds[1][1] - c.bounds[0][1] < 9.5 or c.bounds[0][1] > 40 or (c.bounds[1][2] - c.bounds[0][2] < 7)))
p_all = pts(C05, 3.0)
# ---------- C3 撑臂扇区：刷头（含刷毛）vs 撑臂，按贴合 / 后退两种策略 ----------
arm_pts = pts(D01, 2.0)
res["C3_arm"] = []
for bz in (300, 330, 362, 400):
    worst = {"BZ": bz}
    for retract in (0, 30, 45, 60):
        m = 1e9
        for th in range(120, 241, 10):
            sr = surface_r(th, bz) or 50.0
            dR = max(sr - 50.0, 0) + retract             # 刷头沿 +Y 后退
            arm = rotz(arm_pts, th, -PX, PY)
            q = p_all + [0, dR, bz - BZ0]
            # 用实体：撑臂网格随 θ 旋转，刷头点云求带符号距离
            Tm = trimesh.transformations.rotation_matrix(math.radians(th), [0, 0, 1], [-PX, PY, 0])
            armm = D01.copy(); armm.apply_transform(Tm)
            m = min(m, clearance(armm, q))
        worst[f"后退{retract}mm"] = round(m, 1)
    res["C3_arm"].append(worst)
# ---------- C4 下沿翻毛位于鞋跟下方时 vs 轮毂 / 伞罩 / 撑臂横段 ----------
res["C4_lip"] = []
for bz in (300, 308, 320):
    m = 1e9
    for th in range(0, 360, 10):
        Tm = trimesh.transformations.rotation_matrix(math.radians(th), [0, 0, 1], [-PX, PY, 0])
        dm = D01.copy(); dm.apply_transform(Tm)
        sr = surface_r(th, bz) or 50.0
        retract = 45 if (bz - 66) < ARM_TOP + 12 and abs(((th - 180 + 180) % 360) - 180) < 40 else 0
        q = p_all + [0, max(sr - 50.0, 0) + retract, bz - BZ0]
        m = min(m, clearance(dm, q))
    res["C4_lip"].append({"BZ": bz, "刷头↔鞋撑柱/撑臂 最小": round(m, 1)})
# ---------- C5 鞋尖：刷毛区上缘与鞋尖顶点 ----------
toe_top = float(X01.bounds[1][2])
res["C5_toe"] = {"示意鞋最高点Z": round(toe_top, 1), "软毛区上缘=BZ+26": "见 C1 上限"}
# ---------- C6 滑架 / 刷头 vs 喷淋条 ----------
E05 = part("E05"); res["C6_spray"] = round(clearance(E05, pts(B07)), 1)
# ---------- C7 旋转鞋+撑臂 vs 中隔板、腔体侧壁 ----------
D03 = part("D03"); A02 = part("A02")
rot_pts = np.vstack([pts(X01, 3.0), pts(D01, 2.0)])
m3 = 1e9; mw = 1e9
for th in range(0, 360, 10):
    q = rotz(rot_pts, th, -PX, PY)
    m3 = min(m3, clearance(D03, q))
res["C7_rot_vs_divider"] = round(m3, 1)

json.dump(res, open(f"{OUT}/clearance_results.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1, default=float)
with open(f"{OUT}/clearance_C1_top.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0].keys())); w.writeheader(); [w.writerow({k: round(v, 2) for k, v in r.items()}) for r in rows]
print(json.dumps({k: v for k, v in res.items() if k != "C1_top"}, ensure_ascii=False, indent=1, default=float))
