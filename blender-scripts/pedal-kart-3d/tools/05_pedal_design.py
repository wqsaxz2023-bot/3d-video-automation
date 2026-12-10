"""脚踏款新增件的概念几何 + 链条走向 + 干涉检查。
坐标沿用原STEP：X 向前，Z 向上，Y：+Y 为车辆左侧（驾驶员视角），单位 mm。
用法: python -I 05_pedal_design.py <拆件目录> <方案输出目录>
"""
import sys, os, json, math, glob
import numpy as np, trimesh
from shapely.geometry import Polygon, LineString, box as sbox
from shapely.ops import unary_union

src, out = sys.argv[1], sys.argv[2]
nd = os.path.join(out, "new_parts"); os.makedirs(nd, exist_ok=True)
Yc = -1480.0

# ---------------- 设计参数 ----------------
P = dict(
    BB=(-315.0, -80.0),          # 中轴中心 (X,Z)
    crank=89.0,                   # 曲柄长
    chainline_dy=87.0,            # 链条中心线（左侧 +Y）
    front_T=18, rear_T=12, pitch=12.7,
    rear_axle=(-818.3, -205.0),   # 原后轮中心
    idlerU=(-465.0, -171.0, 14.0),  # 上链(受力边)导轮: 链条从其下方通过
    idlerL=(-440.0, -216.0, 14.0),  # 下链(回链)导轮: 链条从其下方通过
    pedal_dy=(116.0, 178.0),      # 脚踏在Y向的内外端
    crank_dy=106.0,
    guard_offset=13.0, guard_dy=(77.0, 97.0), guard_rear_cut=-668.0,
)
r_front = P["pitch"] / (2 * math.sin(math.pi / P["front_T"]))
r_rear = P["pitch"] / (2 * math.sin(math.pi / P["rear_T"]))
P["r_front"], P["r_rear"] = round(r_front, 2), round(r_rear, 2)


def Y(dy): return Yc + dy


# ---------------- 链条路径（带轮系切线） ----------------
def tangent(cA, rA, sA, cB, rB, sB):
    """从圆A(方向sA)出发到圆B(方向sB)的公切线; s=+1逆时针(X右Z上), -1顺时针"""
    D = np.subtract(cB, cA); L = np.linalg.norm(D); a = math.atan2(D[1], D[0])
    k = sA * rA - sB * rB
    b = math.acos(max(-1, min(1, k / L)))
    phi = a - b
    w = np.array([math.cos(phi), math.sin(phi)])        # 法向
    nA, nB = sA * w, sB * w
    return np.array(cA) + rA * nA, np.array(cB) + rB * nB


def arc(c, r, s, p0, p1, n=24):
    a0 = math.atan2(p0[1] - c[1], p0[0] - c[0]); a1 = math.atan2(p1[1] - c[1], p1[0] - c[0])
    if s > 0:
        while a1 <= a0: a1 += 2 * math.pi
    else:
        while a1 >= a0: a1 -= 2 * math.pi
    m = max(2, int(abs(a1 - a0) / (2 * math.pi) * 72))
    return [(c[0] + r * math.cos(a0 + (a1 - a0) * t / m), c[1] + r * math.sin(a0 + (a1 - a0) * t / m)) for t in range(m + 1)]


wheels = [  # (center, r, dir)  顺序 = 链条走向
    (P["BB"], r_front, +1),                       # 前链轮 逆时针
    (P["idlerU"][:2], P["idlerU"][2], -1),        # 上导轮 顺时针（链在下）
    (P["rear_axle"], r_rear, +1),                 # 后链轮
    (P["idlerL"][:2], P["idlerL"][2], +1),        # 下导轮（链在下，向上折）
]
tans = []
for i in range(len(wheels)):
    a, b = wheels[i], wheels[(i + 1) % len(wheels)]
    tans.append(tangent(a[0], a[1], a[2], b[0], b[1], b[2]))
path = []
for i in range(len(wheels)):
    c, r, s = wheels[i]
    p_in = tans[i - 1][1]; p_out = tans[i][0]
    path += arc(c, r, s, p_in, p_out)
    path.append(tuple(tans[i][1]))
path = np.array(path)
seglen = np.linalg.norm(np.diff(np.vstack([path, path[:1]]), axis=0), axis=1).sum()
links = seglen / P["pitch"]
P["chain_length_mm"] = round(seglen, 1); P["chain_links_calc"] = round(links, 1)
P["chain_links_use"] = int(math.ceil(links / 2) * 2)

# ---------------- 网格工具 ----------------
def cyl_y(x, z, dy0, dy1, r, sections=48):
    m = trimesh.creation.cylinder(radius=r, height=abs(dy1 - dy0), sections=sections)
    m.apply_transform(trimesh.transformations.rotation_matrix(math.pi / 2, [1, 0, 0]))
    m.apply_translation([x, Y((dy0 + dy1) / 2), z]); return m


def ring_y(x, z, dy0, dy1, ro, ri, teeth=0):
    pts = []
    n = max(teeth * 2, 96)
    for k in range(n):
        a = 2 * math.pi * k / n
        rr = ro - (2.2 if (teeth and k % 2) else 0)
        pts.append((rr * math.cos(a), rr * math.sin(a)))
    poly = Polygon(pts).difference(Polygon([(ri * math.cos(2 * math.pi * k / 48), ri * math.sin(2 * math.pi * k / 48)) for k in range(48)]))
    m = trimesh.creation.extrude_polygon(poly, abs(dy1 - dy0))   # 沿 +Z 挤出; 平面坐标 (u,v)=(X,Z)
    m.apply_transform(np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]]))  # (u,v,w)->(X=u, Y=w, Z=v)
    m.apply_translation([x, Y(min(dy0, dy1)), z]); return m


def extrude_xz(poly, dy0, dy1):
    m = trimesh.creation.extrude_polygon(poly, abs(dy1 - dy0))
    m.apply_transform(np.array([[1, 0, 0, 0], [0, 0, 1, 0], [0, 1, 0, 0], [0, 0, 0, 1]]))
    m.apply_translation([0, Y(min(dy0, dy1)), 0]); return m


def bar(p0, p1, w, dy0, dy1):
    """X-Z 平面内的圆头杆，沿Y挤出"""
    return extrude_xz(LineString([p0, p1]).buffer(w / 2, cap_style=1), dy0, dy1)


def boxm(x0, x1, dy0, dy1, z0, z1):
    m = trimesh.creation.box(extents=[x1 - x0, abs(dy1 - dy0), z1 - z0])
    m.apply_translation([(x0 + x1) / 2, Y((dy0 + dy1) / 2), (z0 + z1) / 2]); return m


new = {}
bx, bz = P["BB"]; cl = P["chainline_dy"]
# N01 中轴支架: 两块侧板 + 底板(座在P068上表面 Z=-151) + 中轴管
new["N01_中轴支架"] = trimesh.util.concatenate([
    cyl_y(bx, bz, -36.5, 36.5, 20.0),
    extrude_xz(Polygon([(bx - 34, -151), (bx + 34, -151), (bx + 16, bz - 4), (bx - 16, bz - 4)]), 30, 34),
    extrude_xz(Polygon([(bx - 34, -151), (bx + 34, -151), (bx + 16, bz - 4), (bx - 16, bz - 4)]), -34, -30),
    boxm(bx - 36, bx + 36, -40, 40, -154, -150),
])
new["N02_中轴"] = cyl_y(bx, bz, -112, 112, 7.5)
crank_ang = math.radians(35)  # 左曲柄角度（展示姿态）
for side, ang in ((+1, crank_ang), (-1, crank_ang + math.pi)):
    ex, ez = bx + P["crank"] * math.cos(ang), bz + P["crank"] * math.sin(ang)
    dy0 = side * (P["crank_dy"] - 4); dy1 = side * (P["crank_dy"] + 6)
    new[f"N03_曲柄_{'左' if side > 0 else '右'}"] = trimesh.util.concatenate([
        bar((bx, bz), (ex, ez), 22, min(dy0, dy1), max(dy0, dy1)), ])
    pd0, pd1 = side * P["pedal_dy"][0], side * P["pedal_dy"][1]
    new[f"N04_脚踏_{'左' if side > 0 else '右'}"] = trimesh.util.concatenate([
        boxm(ex - 36, ex + 36, min(pd0, pd1) + (8 if side > 0 else 0), max(pd0, pd1) - (0 if side > 0 else 8), ez - 11, ez + 11),
        cyl_y(ex, ez, min(side * (P["crank_dy"] + 6), side * P["pedal_dy"][0]), max(side * (P["crank_dy"] + 6), side * P["pedal_dy"][0]), 6)])
new["N05_前链轮18T"] = ring_y(bx, bz, cl - 1.5, cl + 1.5, r_front + 4.5, 18, P["front_T"])
new["N09_后链轮12T"] = ring_y(*P["rear_axle"], cl - 1.5, cl + 1.5, r_rear + 4.5, 8, P["rear_T"])
for k, nm in (("idlerU", "N07_导轮_上"), ("idlerL", "N07_导轮_下")):
    x, z, r = P[k]
    new[nm] = trimesh.util.concatenate([ring_y(x, z, cl - 5, cl + 5, r - 3, 4), ring_y(x, z, cl - 7, cl - 5, r + 3, 4), ring_y(x, z, cl + 5, cl + 7, r + 3, 4)])
# 导轮支架：夹在左侧纵管(dy≈+43, Z≈-178)上
tube_dy = 43.0
new["N07_导轮支架"] = trimesh.util.concatenate([
    extrude_xz(Polygon([(-485, -186), (-420, -186), (-425, -205), (-440, -232), (-462, -190), (-480, -158), (-470, -150)]).convex_hull, cl - 10, cl - 7),
    boxm(-480, -425, tube_dy - 9, cl - 7, -188, -168)])
ax, az = P["rear_axle"]
new["N08_后驱动轴"] = cyl_y(ax, az, -150, 150, 6.0)
new["N10_轮毂驱动套"] = cyl_y(ax, az, 96, 108, 14.0)
new["N11_后轴承座_左"] = trimesh.util.concatenate([cyl_y(ax, az, 60, 72, 16), boxm(ax - 22, ax + 22, 60, 64, az - 10, az + 38)])
new["N11_后轴承座_右"] = trimesh.util.concatenate([cyl_y(ax, az, -72, -60, 16), boxm(ax - 22, ax + 22, -64, -60, az - 10, az + 38)])
new["N12_刹车鼓"] = cyl_y(ax, az, -96, -78, 30)
new["N12_抱闸带"] = trimesh.util.concatenate([ring_y(ax, az, -94, -80, 33, 30.5), boxm(ax + 25, ax + 60, -92, -82, az + 20, az + 34)])

# 链条（扫掠矩形截面）
def sweep_chain(pts, dy, w=7.8, h=10.5):
    n = len(pts); V = []; F = []
    for i in range(n):
        p0, p1 = pts[i - 1], pts[(i + 1) % n]
        t = np.array(p1) - np.array(p0); t /= np.linalg.norm(t) + 1e-9
        nn = np.array([-t[1], t[0]])
        for a, b in ((-h / 2, -w / 2), (h / 2, -w / 2), (h / 2, w / 2), (-h / 2, w / 2)):
            q = np.array(pts[i]) + nn * a
            V.append([q[0], Y(dy + b), q[1]])
    for i in range(n):
        j = (i + 1) % n
        for k in range(4):
            a, b = i * 4 + k, i * 4 + (k + 1) % 4
            c, d = j * 4 + (k + 1) % 4, j * 4 + k
            F += [[a, b, c], [a, c, d]]
    return trimesh.Trimesh(V, F, process=True)


dense = []
for i in range(len(path)):
    a, b = path[i], path[(i + 1) % len(path)]
    L = np.linalg.norm(b - a); m = max(1, int(L / 6))
    for t in range(m): dense.append(a + (b - a) * t / m)
new["N06_链条"] = sweep_chain(dense, cl)

# N14 链罩（新开模）：链条闭环外扩 + 导轮包覆，后端插入后车身止于 X=-695
loop = Polygon(path)
guard2d = unary_union([loop.buffer(P["guard_offset"]),
                       Polygon([(x + (P['idlerU'][2] + 6) * math.cos(t), z + (P['idlerU'][2] + 6) * math.sin(t)) for x, z, _ in [P['idlerU']] for t in np.linspace(0, 2 * math.pi, 40)])])
guard2d = guard2d.intersection(sbox(P["guard_rear_cut"], -400, 0, 200)).simplify(0.8)
g0, g1 = P["guard_dy"]
shell_out = extrude_xz(guard2d, g1 - 2.5, g1)                                  # 外侧面板
rim = extrude_xz(guard2d.difference(guard2d.buffer(-2.5)), g0, g1)             # 周边围边
inner = extrude_xz(guard2d.difference(Polygon([(bx + 30 * math.cos(t), bz + 30 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 40)])).difference(guard2d.buffer(-14)), g0, g0 + 2.5)  # 内侧只保留一圈边 + 轴孔
new["N14_链罩(新开模)"] = trimesh.util.concatenate([shell_out, rim, inner])
P["guard_bbox_XZ"] = [round(v, 1) for v in guard2d.bounds]

for k, m in new.items():
    m.export(os.path.join(nd, k + ".stl"))

# ---------------- 干涉/间隙检查 ----------------
removed = ["P042", "P044", "P049", "P080", "P085", "P086", "P065", "P072", "P087"]
trailer = ["P058", "P059", "P060", "P061", "P062", "P063", "P064"]
keep = {os.path.basename(f)[:4]: trimesh.load(f) for f in glob.glob(os.path.join(src, "stl", "*.stl"))
        if os.path.basename(f)[:4] not in removed + trailer}
verts = {k: m.vertices for k, m in keep.items()}
rep = []


def check_box(name, x0, x1, dy0, dy1, z0, z1, margin=0.0):
    hits = []
    for k, v in verts.items():
        dy = v[:, 1] - Yc
        s = (v[:, 0] > x0 - margin) & (v[:, 0] < x1 + margin) & (dy > dy0 - margin) & (dy < dy1 + margin) & (v[:, 2] > z0 - margin) & (v[:, 2] < z1 + margin)
        if s.any(): hits.append(k)
    return hits


# 1) 脚踏+鞋体扫掠（每10°），鞋体：脚掌在踏板上，前伸60/后伸110，高60，宽 = 踏板宽
sweep_hits = {}
for deg in range(0, 360, 10):
    a = math.radians(deg); ex, ez = bx + P["crank"] * math.cos(a), bz + P["crank"] * math.sin(a)
    for side in (+1, -1):
        d0, d1 = sorted((side * P["pedal_dy"][0], side * P["pedal_dy"][1]))
        h = check_box("pedal", ex - 36, ex + 36, d0, d1, ez - 11, ez + 11, margin=5)
        h += check_box("shoe", ex - 110, ex + 60, d0, d1, ez + 11, ez + 70, margin=5)
        for k in h: sweep_hits.setdefault(k, []).append(f"{deg}°{'L' if side > 0 else 'R'}")
rep.append(("脚踏+鞋体扫掠(5mm余量) 碰到的保留件", {k: v[:6] + (['...'] if len(v) > 6 else []) for k, v in sweep_hits.items()} or "无"))

# 2) 链罩/链条 与保留件（在链罩Y范围内的点是否落入链罩轮廓）
from shapely import contains_xy
gh = {}
for k, v in verts.items():
    dy = v[:, 1] - Yc; s = (dy > g0 - 3) & (dy < g1 + 3)
    if s.any():
        inside = contains_xy(guard2d.buffer(3), v[s, 0], v[s, 2])
        if inside.any(): gh[k] = int(inside.sum())
rep.append(("链罩(+3mm) 与保留件重叠点数", gh or "无"))

# 3) 链条在后车身前唇处的高度
dn = np.array(dense); xs = dn[:, 0]; up = dn[(xs < -680) & (xs > -720)]
rep.append(("链条在X=-720~-680(后车身前唇)处节线Z范围", [round(up[:, 1].min(), 1), round(up[:, 1].max(), 1)]))
# 4) 离地
ground = -317.5
rep.append(("离地间隙(前轮着地 Z=-317.5)", {"脚踏最低": round(bz - P['crank'] - 11 - ground, 1), "链罩最低": round(guard2d.bounds[1] - ground, 1), "中轴中心高": round(bz - ground, 1)}))
# 5) 人机：髋点估算
hip = (-650.0, -70.0)
dist = math.hypot(bx - hip[0], bz - hip[1])
rep.append(("髋点(-650,-70)到中轴距离/最远踏点", [round(dist, 1), round(dist + P['crank'], 1)]))
P["gear_ratio"] = round(P["front_T"] / P["rear_T"], 3)
P["m_per_crank_rev"] = round(math.pi * 200 * P["gear_ratio"] / 1000, 3)
P["kmh_at_60rpm"] = round(P["m_per_crank_rev"] * 60 * 60 / 1000, 2)

json.dump(dict(params=P, report=[[a, b] for a, b in rep], new_parts=list(new)), open(os.path.join(out, "design.json"), "w"), ensure_ascii=False, indent=1)
for a, b in rep: print(a, ":", b)
print(json.dumps({k: P[k] for k in ['r_front', 'r_rear', 'chain_length_mm', 'chain_links_calc', 'chain_links_use', 'gear_ratio', 'kmh_at_60rpm', 'guard_bbox_XZ']}, ensure_ascii=False))
