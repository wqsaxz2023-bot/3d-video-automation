# R2 θ-Z-R 分区：示意鞋网格按材质分大底 / 中底（白边）/ 鞋面 / 鞋口，逐个 Z 截面、逐个 θ 求刷头方向（+Y）上的最外接触点
# 输出：每点的区域标签、R（离轴心）、接触点、法向近似；白边 θ 带随 Z 的变化；路径段内 R 起伏与所需簧座速度
# 用法：python3 path_zones.py <shoe-washer-v5.glb> <输出目录>
import sys, json, math, csv
import numpy as np, trimesh
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.colors import ListedColormap
from matplotlib import font_manager

GLB, OUT = sys.argv[1], sys.argv[2]
PX, PY, HEEL_Z = -115.0, -40.0, 266.0
sc = trimesh.load(GLB, force="scene")
ZONE_BY_MAT = {"大底深灰": "大底", "中底白": "白边", "鞋面灰白": "鞋面", "鞋口橙": "鞋口"}
mats = {}
for node in sc.graph.nodes_geometry:
    if not node.replace("_", " ").startswith("X01"): continue
    T, g = sc.graph[node]; m = sc.geometry[g].copy(); m.apply_transform(T)
    v = m.vertices * 1000.0; m.vertices = np.c_[v[:, 0], -v[:, 2], v[:, 1]]
    name = getattr(m.visual.material, "name", "") or ""
    z = next((z for k, z in ZONE_BY_MAT.items() if k in name), None)
    if z: mats[z] = trimesh.util.concatenate([mats[z], m]) if z in mats else m
assert set(mats) >= {"大底", "白边", "鞋面"}, mats.keys()

def section_pts(m, z):
    s = m.section(plane_origin=[0, 0, z], plane_normal=[0, 0, 1])
    if s is None: return None
    return np.asarray(s.vertices)[:, :2] - [PX, PY]

THS = np.arange(-180, 181, 2)
ZS = np.arange(270, 556, 4)
rows, grid, rgrid = [], np.full((len(ZS), len(THS)), -1), np.full((len(ZS), len(THS)), np.nan)
codes = {"大底": 0, "白边": 1, "鞋面": 2, "鞋口": 3}
for i, z in enumerate(ZS):
    secs = {k: section_pts(m, z) for k, m in mats.items()}
    for j, th in enumerate(THS):
        t = math.radians(th); c, s = math.cos(t), math.sin(t)
        best = (None, -1e9, None)
        for k, p in secs.items():
            if p is None or len(p) == 0: continue
            y = s * p[:, 0] + c * p[:, 1]                 # 鞋转 θ 后各点的 +Y 坐标
            n = int(np.argmax(y))
            if y[n] > best[1] + 0.3 or (abs(y[n] - best[1]) <= 0.3 and k == "白边"):
                best = (k, float(y[n]), p[n])
        if best[0] is None: continue
        xl = z - HEEL_Z
        zone = best[0]
        if zone == "鞋面" and xl > 250: zone = "鞋尖"
        if xl < 45 and zone in ("鞋面", "大底"): zone = "后跟" if zone == "鞋面" else "跟部大底"
        grid[i, j] = {"大底": 0, "白边": 1, "鞋面": 2, "鞋口": 3, "鞋尖": 4, "后跟": 5, "跟部大底": 6}[zone]
        rgrid[i, j] = best[1]
        rows.append({"Z": int(z), "离鞋跟": int(xl), "θ": int(th), "区域": zone, "R_mm": round(best[1], 1),
                     "接触点_鞋局部x": round(float(best[2][0]), 1), "接触点_鞋局部y": round(float(best[2][1]), 1)})
with open(f"{OUT}/path_zone_map.csv", "w", newline="", encoding="utf-8") as f:
    w = csv.DictWriter(f, fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

# 白边 θ 带（θ>0 一侧）随 Z 的范围
band = []
for i, z in enumerate(ZS):
    js = [j for j in range(len(THS)) if grid[i, j] == 1 and THS[j] > 0]
    if js: band.append({"Z": int(z), "离鞋跟": int(z - HEEL_Z), "白边θ起": int(THS[min(js)]), "白边θ止": int(THS[max(js)])})
json.dump(band, open(f"{OUT}/sidewall_band.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# 路径段内 R 起伏（同一 Z、给定摆幅）与所需簧座跟随速度
def r_at(z, th):
    i = int(np.argmin(abs(ZS - z))); j = int(np.argmin(abs(THS - ((th + 180) % 360 - 180))))
    return rgrid[i, j]
segs = [("大底 摆±20° @0.9Hz", 0, 20, 0.9), ("鞋面侧 摆±35° @0.7Hz（中心90°）", 90, 35, 0.7),
        ("鞋带侧 摆±30° @0.7Hz（中心180°）", 180, 30, 0.7), ("白边 摆±10° @0.7Hz（沿白边带中心）", None, 10, 0.7),
        ("后跟 摆±70° @0.45Hz", 0, 70, 0.45)]
dyn = []
for name, c0, amp, fq in segs:
    worst_dr, worst_v = 0, 0
    zs = ZS if "后跟" not in name else ZS[ZS < HEEL_Z + 60]
    for z in zs:
        if c0 is None:
            b = next((x for x in band if x["Z"] == int(z)), None)
            if not b: continue
            cc = (b["白边θ起"] + b["白边θ止"]) / 2
        else:
            cc = c0
        ts = np.linspace(0, 1 / fq, 60)
        th = cc + amp * np.sin(2 * np.pi * fq * ts)
        r = np.array([r_at(z, x) for x in th])
        if np.isnan(r).any(): continue
        worst_dr = max(worst_dr, float(r.max() - r.min()))
        worst_v = max(worst_v, float(np.abs(np.diff(r) / np.diff(ts)).max()))
    dyn.append({"路径段": name, "段内R起伏max_mm": round(worst_dr, 1), "R变化速度max_mm/s": round(worst_v, 1),
                "k=0.5时被动力波动N": round(0.5 * worst_dr, 1), "k=0.2时": round(0.2 * worst_dr, 1)})
json.dump(dyn, open(f"{OUT}/path_dynamics.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# 图：θ-Z 分区
fp = font_manager.FontProperties(fname="/System/Library/Fonts/Hiragino Sans GB.ttc")
cmap = ListedColormap(["#5b5f66", "#f2f2ee", "#9fb4cf", "#e08a2e", "#7fb48c", "#c7a4d9", "#3d4148"])
fig, ax = plt.subplots(figsize=(12, 7), dpi=130)
g = np.ma.masked_less(grid, 0)
ax.imshow(g, origin="lower", aspect="auto", cmap=cmap, vmin=0, vmax=6, extent=[THS[0], THS[-1], ZS[0], ZS[-1]])
ax.axhspan(300, 506, xmin=0, xmax=0.012, color="#1f4e9e")
for y, lab in ((300, "刷头中心下限 300"), (506, "实体检查上限 506（联轴器）"), (558, "示意鞋最高点 558")):
    ax.axhline(y, color="#1f4e9e", lw=0.8, ls="--"); ax.text(-178, y + 2, lab, fontproperties=fp, fontsize=8, color="#1f4e9e")
ax.add_patch(plt.Rectangle((140, 270), 80, 417 - 270, fill=False, hatch="//", ec="#c0392b", lw=1))
ax.text(142, 405, "撑臂扇区（BZ<417 须后退≥30）", fontproperties=fp, fontsize=8, color="#c0392b")
ax.set_xlabel("θ（°，0 = 大底朝刷头）", fontproperties=fp); ax.set_ylabel("截面高度 Z（mm，离底面）", fontproperties=fp)
ax.set_title("立放鞋 θ-Z 接触分区（示意鞋网格；刷头在鞋撑轴心 +Y 方向）", fontproperties=fp)
from matplotlib.patches import Patch
names = ["大底", "白边（中底侧墙）", "鞋面", "鞋口", "鞋尖", "后跟", "跟部大底"]
ax.legend(handles=[Patch(color=cmap(k), label=n) for k, n in enumerate(names)], prop=fp, loc="upper right", fontsize=8)
fig.tight_layout(); fig.savefig(f"{OUT}/../figs/theta_Z_zones.png")
print(json.dumps({"白边带样例": band[::8], "路径段动态": dyn}, ensure_ascii=False, indent=1))
