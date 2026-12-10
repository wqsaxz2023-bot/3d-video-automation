"""沿车宽方向取纵向截面（X-Z），检查曲柄/链条走向空间。"""
import sys, os, glob, json, numpy as np, trimesh
import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
src, out = sys.argv[1], sys.argv[2]; dys = [float(x) for x in sys.argv[3].split(",")]
Yc = -1480.0
parts = {p["id"]: p for p in json.load(open(os.path.join(src, "parts.json")))}
skip = {"P058", "P059", "P060", "P061", "P062", "P063", "P064"}
meshes = {os.path.basename(f)[:4]: trimesh.load(f) for f in sorted(glob.glob(os.path.join(src, "stl", "*.stl"))) if os.path.basename(f)[:4] not in skip}
elec = {"P042", "P044", "P049", "P080", "P085", "P086", "P065", "P072", "P087"}
for dy in dys:
    fig, ax = plt.subplots(figsize=(16, 7))
    for n, m in meshes.items():
        seg = trimesh.intersections.mesh_plane(m, plane_normal=[0, 1, 0], plane_origin=[0, Yc + dy, 0])
        if len(seg) == 0: continue
        c = parts[n]["color"] or [.5, .5, .5]
        ax.add_collection(LineCollection(seg[:, :, [0, 2]], colors=["magenta" if n in elec else c], linewidths=1.6 if n in elec else 1))
        pts = seg.reshape(-1, 3); ax.text(pts[:, 0].mean(), pts[:, 2].mean(), n, fontsize=6)
    ax.axhline(-339.7, color="k", lw=.5); ax.set_aspect("equal"); ax.grid(alpha=.3)
    ax.set_xlim(-1000, 0); ax.set_ylim(-360, 220)
    ax.set_title(f"Section Y = Yc{dy:+.0f} mm (magenta = electric parts)")
    fig.savefig(os.path.join(out, f"sec_dy{dy:+04.0f}.png"), dpi=110, bbox_inches="tight"); plt.close(fig)
print("ok")
