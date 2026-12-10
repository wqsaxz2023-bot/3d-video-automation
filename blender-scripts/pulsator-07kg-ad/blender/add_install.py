"""安装镜头：背面三个接口（从背后看左→右：排水口 g32 / 电源线 g23-24 / 进水口 g27，用户图一）接上管线。
  · 排水管：伸缩波纹管，内径 1.5cm（用户 2026-10-16），接排水口后沿地面引走；
  · 电源线：黑色线缆；
  · 进水管：白色 2 分 PE 管（外径约 6.35mm），沿墙上到水龙头下的三通，接三通侧口；
  · 三通下方继续接大洗衣机的进水管（灰色），“一个龙头两台机器都能用”（用户 2026-10-16）。
管件、龙头、墙面为通用造型（无品牌）。另写出各标注点的屏幕坐标 build/shots/<shot>_labels.json，供后期叠加标注。
用法: Blender -b <scene.blend> --python blender/add_install.py -- --config config/shots/O_install.json --out <out.blend>
"""
import bpy, bmesh, json, math, sys
from pathlib import Path
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view
ROOT = Path(__file__).resolve().parents[1]
argv = sys.argv[sys.argv.index("--") + 1:]
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
cfg = json.load(open(arg("--config"))); IN = cfg["install"]
sc = bpy.context.scene; FPS = sc.render.fps; NF = sc.frame_end
def P(x, y, z): return Vector((x, -z, y))
def link(o): sc.collection.objects.link(o); return o

for n in ("PEDESTAL", "PEDESTAL_RING"):   # 本镜头不用展示圆台：产品直接放在地面上，管线落地
    if n in bpy.data.objects: bpy.data.objects[n].hide_render = True
bpy.data.objects["FLOOR"].location.z = 0.0

def mat(name, color, metal=0.0, rough=0.5, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True; b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1); b.inputs["Metallic"].default_value = metal; b.inputs["Roughness"].default_value = rough
    for k, v in kw.items(): b.inputs[k].default_value = v
    return m
M = {"hose": mat("drain_hose_grey", (0.62, 0.64, 0.66), 0, 0.42), "pe": mat("pe_tube_white", (0.86, 0.87, 0.86), 0, 0.3),
     "cord": mat("power_cord_black", (0.02, 0.02, 0.022), 0, 0.55), "chrome": mat("chrome", (0.9, 0.9, 0.9), 1.0, 0.07),
     "white": mat("connector_white", (0.9, 0.9, 0.9), 0, 0.35), "big": mat("washer_hose_grey", (0.32, 0.33, 0.35), 0, 0.5),
     "wall": mat("wall_charcoal", (0.03, 0.031, 0.034), 0, 0.85)}

def catmull(pts, n):
    P_ = [pts[0]] + pts + [pts[-1]]; out = []
    for i in range(1, len(P_) - 2):
        p0, p1, p2, p3 = P_[i - 1], P_[i], P_[i + 1], P_[i + 2]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(pts[-1]); return out
def resample(pts, step):
    L = [0.0]
    for a, b in zip(pts, pts[1:]): L.append(L[-1] + (b - a).length)
    out, s, i = [], 0.0, 0
    while s <= L[-1]:
        while L[i + 1] < s: i += 1
        t = (s - L[i]) / max(1e-9, L[i + 1] - L[i]); out.append((pts[i].lerp(pts[i + 1], t), s)); s += step
    return out
def sweep(name, prod_pts, rfun, material, step=0.002, seg=20, caps=True):
    pts = catmull([P(*p) for p in prod_pts], 12); smp = resample(pts, step)
    bm = bmesh.new(); rings = []; prev_a = None
    for i, (p, s) in enumerate(smp):
        tng = (smp[min(i + 1, len(smp) - 1)][0] - smp[max(i - 1, 0)][0]).normalized()
        if prev_a is None:
            ref = Vector((0, 0, 1)) if abs(tng.z) < 0.9 else Vector((1, 0, 0)); a = tng.cross(ref).normalized()
        else: a = (prev_a - tng * prev_a.dot(tng)).normalized()   # 平行传输，管子不扭
        prev_a = a; bv = tng.cross(a); r = rfun(s)
        rings.append([bm.verts.new(p + (a * math.cos(2 * math.pi * k / seg) + bv * math.sin(2 * math.pi * k / seg)) * r) for k in range(seg)])
    for r0, r1 in zip(rings, rings[1:]):
        for k in range(seg): bm.faces.new([r0[k], r0[(k + 1) % seg], r1[(k + 1) % seg], r1[k]])
    if caps:
        bm.faces.new(list(reversed(rings[0]))); bm.faces.new(rings[-1])
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = link(bpy.data.objects.new(name, me)); o.data.materials.append(material); return o
def cyl(name, a, b, r, material, seg=32):
    return sweep(name, [a, b], lambda s: r, material, step=max(0.001, (Vector(b) - Vector(a)).length / 4), seg=seg)

# ---- 侧墙（产品背面朝向镜头，龙头装在画面右侧的侧墙上）----
WX = IN.get("wall_x", -0.42)
bpy.ops.mesh.primitive_plane_add(size=3.0, location=P(WX, 1.0, 0.0), rotation=(0, math.radians(90), 0))
wall = bpy.context.object; wall.name = "WALL"; wall.data.materials.append(M["wall"])

# ---- 排水管：伸缩波纹管（内径 1.5cm → 外径约 2cm，波纹节距 4mm），端部一段光滑接头 ----
def corrugated(s):
    if s < 0.035: return 0.0108
    return 0.0094 + 0.0013 * (0.5 + 0.5 * math.cos(2 * math.pi * (s - 0.035) / 0.004))
sweep("DRAIN_HOSE", [(0.041, 0.025, -0.112), (0.041, 0.025, -0.17), (0.046, 0.019, -0.235), (0.065, 0.0105, -0.31), (0.13, 0.0105, -0.40), (0.27, 0.0105, -0.47), (0.6, 0.0105, -0.55)],
      corrugated, M["hose"], step=0.0006, seg=22)
# ---- 电源线 ----
sweep("POWER_CORD", [(0.0, 0.025, -0.118), (0.0, 0.025, -0.165), (0.006, 0.006, -0.23), (0.02, 0.0036, -0.34), (0.05, 0.0036, -0.5), (0.1, 0.0036, -0.9)],
      lambda s: 0.0034, M["cord"], step=0.003, seg=14)
# ---- 水龙头（侧墙）+ 三通：龙头出水口朝下，三通侧口朝镜头，下口接大洗衣机进水管 ----
fy, fz = IN.get("faucet_y", 0.56), IN.get("faucet_z", -0.22)
cyl("FAUCET_FLANGE", (WX + 0.001, fy, fz), (WX + 0.008, fy, fz), 0.024, M["chrome"])
cyl("FAUCET_BODY", (WX + 0.006, fy, fz), (WX + 0.062, fy, fz), 0.0105, M["chrome"])
cyl("FAUCET_STEM", (WX + 0.03, fy, fz), (WX + 0.03, fy + 0.026, fz), 0.0055, M["chrome"])
cyl("FAUCET_LEVER", (WX + 0.03, fy + 0.03, fz + 0.012), (WX + 0.03, fy + 0.03, fz - 0.032), 0.0045, M["chrome"])
tx = WX + 0.055; ty0 = fy - 0.03
cyl("FAUCET_SPOUT", (tx, fy, fz), (tx, ty0, fz), 0.0085, M["chrome"])
cyl("T_NUT", (tx, ty0 + 0.002, fz), (tx, ty0 - 0.012, fz), 0.0118, M["chrome"], seg=6)            # 六角螺母
cyl("T_BODY", (tx, ty0 - 0.012, fz), (tx, ty0 - 0.062, fz), 0.0102, M["chrome"])
qy = ty0 - 0.034
cyl("T_SIDE", (tx, qy, fz), (tx, qy, fz - 0.03), 0.0062, M["chrome"])
cyl("T_QUICK", (tx, qy, fz - 0.03), (tx, qy, fz - 0.045), 0.0068, M["white"])   # 2 分快接头
cyl("T_BOTTOM_NUT", (tx, ty0 - 0.062, fz), (tx, ty0 - 0.078, fz), 0.0118, M["chrome"], seg=6)
# ---- 进水管：白色 2 分 PE 管，进水口 → 地面 → 侧墙 → 沿墙向上 → 三通侧口 ----
sweep("INLET_PE", [(-0.042, 0.025, -0.115), (-0.042, 0.025, -0.17), (-0.062, 0.0065, -0.24), (-0.16, 0.0034, -0.275), (WX + 0.035, 0.0035, -0.285),
                   (WX + 0.012, 0.06, -0.285), (WX + 0.012, qy - 0.09, -0.285), (tx - 0.012, qy - 0.025, fz - 0.07), (tx, qy, fz - 0.06), (tx, qy, fz - 0.043)],
      lambda s: 0.0032, M["pe"], step=0.002, seg=16)
# ---- 大洗衣机进水管（三通下方，灰色），落地后沿墙引向画面外 ----
by = ty0 - 0.078
sweep("WASHER_HOSE", [(tx, by + 0.004, fz), (tx, by - 0.08, fz), (tx + 0.006, 0.16, fz + 0.012), (tx + 0.02, 0.012, fz + 0.045), (tx + 0.03, 0.009, fz + 0.16), (tx + 0.03, 0.009, 0.8)],
      lambda s: 0.0095 if s > 0.012 else 0.0112, M["big"], step=0.003, seg=20)

# ---- 背面补光（原灯组朝向产品正面；轮廓光在本镜头变成正面光，减弱）----
def area(name, loc, size, energy, tgt):
    L = bpy.data.lights.new(name, "AREA"); L.size = size; L.energy = energy
    o = link(bpy.data.objects.new(name, L)); o.location = loc
    c = o.constraints.new("TRACK_TO"); c.target = tgt; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"; return o
tgt = link(bpy.data.objects.new("REAR_TARGET", None)); tgt.location = P(-0.05, 0.2, -0.25)
area("REAR_SOFT", P(0.85, 0.7, -0.55), 0.6, IN.get("rear_w", 10), tgt)   # 侧后方掠射：避免在机身上形成大片反光（机身是石墨灰，不要被照成银白）
pt = link(bpy.data.objects.new("PORT_TARGET", None)); pt.location = P(0.0, 0.03, -0.13)
SL = bpy.data.lights.new("PORT_SPOT", "SPOT"); SL.energy = IN.get("port_w", 2.2); SL.spot_size = math.radians(16); SL.spot_blend = 0.6; SL.shadow_soft_size = 0.01
so = link(bpy.data.objects.new("PORT_SPOT", SL)); so.location = P(0.07, 0.022, -0.40)   # 低位小聚光只照接口区，光源小，不在机身背面形成大片反光
c = so.constraints.new("TRACK_TO"); c.target = pt; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
for n in ("RIM_L", "RIM_R"):
    o = bpy.data.objects.get(n)
    if o and o.data.animation_data and o.data.animation_data.action:
        try: fcs = list(o.data.animation_data.action.fcurves)
        except Exception: fcs = [fc for l in o.data.animation_data.action.layers for s_ in l.strips for cb in s_.channelbags for fc in cb.fcurves]
        for fc in fcs:
            for kp in fc.keyframe_points: kp.co.y *= IN.get("rim_mul", 0.05)

# ---- 标注点的屏幕坐标（0..1，左上为原点），后期按这些点画引线与文字 ----
ANCH = {"ports": {"排水口": (0.041, 0.025, -0.13), "电源线": (0.0, 0.025, -0.13), "进水口": (-0.042, 0.025, -0.13)},
        "wide": {"drain": (0.052, 0.014, -0.26), "pe": (-0.22, 0.0034, -0.277), "tee": (tx, qy, fz - 0.04), "washer": (tx + 0.004, 0.24, fz + 0.008)}}
cam = sc.camera; res = {}
for grp, f in (("ports", IN.get("label_f_ports", 30)), ("wide", IN.get("label_f_wide", 140))):
    sc.frame_set(f); bpy.context.view_layer.update(); res[grp] = {"frame": f}
    for k, p in ANCH[grp].items():
        v = world_to_camera_view(sc, cam, P(*p)); res[grp][k] = [round(v.x, 4), round(1 - v.y, 4)]
shot = cfg.get("shot_id", "O_install")
(ROOT / f"build/shots/{shot}_labels.json").write_text(json.dumps(res, ensure_ascii=False, indent=1))
bpy.ops.wm.save_as_mainfile(filepath=arg("--out"))
print("安装镜头 OK", res, flush=True)
