"""Blender 后台：按 config/ad_15s.json + config/variants.json 搭建 15 秒产品广告场景并保存 .blend（可在 Blender 里直接打开修改）。

用法:
  Blender -b --factory-startup --python blender/build_scene.py -- --variant 07kg_graphite --aspect 16x9 --quality preview [--out build/scene.blend]
产品几何：assets/glb/base*.glb（新版 OBJ 2026-10-12 按零件拆分的 GLB，节点 extras.source_group_id = 零件号），材质角色、上盖铰链、内桶转轴读 parts_map。
坐标：产品坐标 (x, y, z)（Y 上、正面 +Z）→ Blender (x, -z, y)。不修改任何顶点位置（只做刚体变换、材质、UV）。
"""
import bpy, bmesh, json, math, sys, time
from pathlib import Path
from mathutils import Vector, Matrix
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(name, default=None):
    return argv[argv.index(name) + 1] if name in argv else default
VARIANT, ASPECT, QUALITY = arg("--variant", "07kg_graphite"), arg("--aspect", "16x9"), arg("--quality", "preview")
OUT = arg("--out", str(ROOT / f"build/scene_{VARIANT}_{ASPECT}_{QUALITY}.blend"))
ENGINE = arg("--engine", "")
CFG_PATH = Path(arg("--config", str(ROOT / "config/ad_15s.json")))
cfg = json.load(open(CFG_PATH))
VAR = next(v for v in json.load(open(ROOT / "config/variants.json"))["variants"] if v["id"] == VARIANT)
PM = json.load(open(ROOT / VAR["model"]["parts_map"]))
FPS, DUR = int(arg("--fps", cfg["fps"])), cfg["duration"]
NF = round(DUR * FPS)
t0 = time.time()

def P(x, y, z):  # 产品坐标 → Blender
    return Vector((x, -z, y))

def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c] + [1.0]

def lerp(a, b, x): return a + (b - a) * x
def smooth(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)
def track(keys, t):  # 分段平滑插值 [[t, v], ...]
    if t <= keys[0][0]: return keys[0][1]
    for (ta, va), (tb, vb) in zip(keys, keys[1:]):
        if t <= tb: return lerp(va, vb, smooth((t - ta) / max(1e-6, tb - ta)))
    return keys[-1][1]

# ---------------- 场景与导入 ----------------
bpy.ops.wm.read_factory_settings(use_empty=True)
sc = bpy.context.scene
sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = NF
for f in sorted((ROOT / VAR["model"]["glb_dir"]).glob("base*.glb")):
    bpy.ops.import_scene.gltf(filepath=str(f))
parts = {}
for o in list(bpy.data.objects):
    if o.type == "MESH" and "source_group_id" in o.keys():
        parts[int(o["source_group_id"])] = o
    elif o.type == "EMPTY" and not o.children:
        bpy.data.objects.remove(o)
assert len(parts) == PM["part_count"], (len(parts), PM["part_count"])
# GLB = 产品绕 Y 转 180°；导入后再绕 Blender Z 转 180° → Blender (x, -z, y)
R180 = Matrix.Rotation(math.pi, 4, "Z")
for o in parts.values():
    mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = R180 @ mw
bpy.ops.object.select_all(action="DESELECT")
for o in parts.values(): o.select_set(True)
bpy.context.view_layer.objects.active = next(iter(parts.values()))
bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
for o in parts.values():
    o.name = f"g{o['source_group_id']}"
    for p in o.data.polygons: p.use_smooth = True
for oid in [i for i in PM.get("hide_unless_focus", []) if i not in cfg.get("keep_hidden_parts", [])]:  # 盖内 PTC/传感器导线会穿出内衬（实拍无此线）；烘干镜头可保留 PTC（keep_hidden_parts）
    if oid in parts: bpy.data.objects.remove(parts.pop(oid))
print(f"导入 {len(parts)} 个零件 {time.time() - t0:.1f}s", flush=True)

# ---------------- 材质 ----------------
def principled(name, color, metallic=0.0, rough=0.5, coat=0.0, coat_rough=0.1, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = srgb(color) if isinstance(color, str) else list(color) + [1.0]
    b.inputs["Metallic"].default_value = metallic; b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = coat_rough
    for k, v in kw.items(): b.inputs[k].default_value = v
    return m

C = VAR.get("colors", {})
MAT = {
    "bodyGraphite": principled("body_graphite", C.get("bodyGraphite", "#6b6d71"), 0.4, 0.36, 0.45, 0.16),
    "baseBlack": principled("base_black", C.get("baseBlack", "#08090a"), 0.0, 0.5, 0.08, 0.4),
    "lidEdge": principled("lid_edge_black_gloss", "#0b0c0e", 0.0, 0.2, 0.8, 0.08),
    "trimGrey": principled("trim_light_grey", C.get("trimGrey", "#d4d5d7"), 0.0, 0.36, 0.3, 0.3),
    "tubWhite": principled("tub_white_plastic", (0.82, 0.82, 0.83), 0.0, 0.42, 0.12, 0.3),
    "steelPolished": principled("stainless_polished", (0.86, 0.86, 0.85), 1.0, 0.11),
    "rubber": principled("rubber_black", (0.014, 0.015, 0.017), 0.0, 0.62),
    "hingeDark": principled("hinge_dark", "#141517", 0.0, 0.5),
    "interior": principled("interior_dark", (0.05, 0.052, 0.056), 0.0, 0.65),
}
def img_node(nt, path, colorspace="sRGB", uv=None):
    n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(str(path), check_existing=True)
    n.image.colorspace_settings.name = colorspace
    if uv:
        u = nt.nodes.new("ShaderNodeUVMap"); u.uv_map = uv; nt.links.new(u.outputs["UV"], n.inputs["Vector"])
    return n
# 不锈钢内桶侧壁：菱形压纹法线 + 凹槽遮蔽（圆柱 UV 'cyl'）
sd = principled("stainless_drum_wall", (0.86, 0.86, 0.85), 1.0, 0.18); nt = sd.node_tree; b = nt.nodes["Principled BSDF"]
nrm = img_node(nt, ROOT / "assets/tex/diamond_normal.png", "Non-Color", "cyl")
nm = nt.nodes.new("ShaderNodeNormalMap"); nm.uv_map = "cyl"; nm.inputs["Strength"].default_value = 1.0
nt.links.new(nrm.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
ao = img_node(nt, ROOT / "assets/tex/diamond_ao.png", "Non-Color", "cyl")
mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 0.85
mul.inputs[6].default_value = (0.86, 0.86, 0.85, 1); nt.links.new(ao.outputs["Color"], mul.inputs[7]); nt.links.new(mul.outputs[2], b.inputs["Base Color"])
MAT["steelDiamond"] = sd
# 上盖黑玻璃面板：暗丝印底色 + 发光序列（build/panel_seq，按视频帧号）
pg = principled("lid_glass_panel", "#050506", 0.0, 0.03, 1.0, 0.02); nt = pg.node_tree; b = nt.nodes["Principled BSDF"]
pr = img_node(nt, ROOT / "assets/tex/panel_print.png", "sRGB", "panel"); nt.links.new(pr.outputs["Color"], b.inputs["Base Color"])
PSEQ = ROOT / cfg["panel_seq_dir"] if cfg.get("panel_seq_dir") else ROOT / ("build/panel_seq" if FPS == cfg["fps"] else f"build/panel_seq_{FPS}")   # 每个镜头可用自己的面板序列
rng = json.load(open(PSEQ / "range.json"))
seq = img_node(nt, PSEQ / f"p_{rng['first']:04d}.png", "sRGB", "panel")
seq.image.source = "SEQUENCE"; iu = seq.image_user
iu.frame_start = rng["first"]; iu.frame_duration = rng["last"] - rng["first"] + 1; iu.frame_offset = rng["first"] - 1; iu.use_auto_refresh = True; iu.use_cyclic = False
nt.links.new(seq.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 3.2
MAT["lidGlass"] = pg
# 水珠
wd = principled("water_drop", (1, 1, 1), 0.0, 0.02, IOR=1.33)
wd.node_tree.nodes["Principled BSDF"].inputs["Transmission Weight"].default_value = 1.0
for attr, val in (("use_raytrace_refraction", True), ("thickness_mode", "SPHERE")):
    try: setattr(wd, attr, val)
    except Exception: pass

role_of = {i: r for r, spec in PM["roles"].items() for i in spec["ids"]}
for gid, o in parts.items():
    m = MAT.get(role_of.get(gid, "interior"), MAT["interior"])
    o.data.materials.clear(); o.data.materials.append(m)

# 内桶 g36：侧壁（|n_z|<0.55）用压纹不锈钢，桶底/桶口水平面用抛光不锈钢；圆柱 UV 绕 Blender Z
def cyl_uv(o, tile=0.048):
    me = o.data; uvl = me.uv_layers.new(name="cyl")
    co = np.array([v.co[:] for v in me.vertices])
    for p in me.polygons:
        c = Vector((0, 0, 0))
        for li in p.loop_indices: c += Vector(co[me.loops[li].vertex_index])
        c /= len(p.loop_indices); ac = math.atan2(c.y, c.x)
        for li in p.loop_indices:
            x, y, z = co[me.loops[li].vertex_index]; a = math.atan2(y, x)
            if a - ac > math.pi: a -= 2 * math.pi
            if ac - a > math.pi: a += 2 * math.pi
            r = max(math.hypot(x, y), 0.09)
            uvl.data[li].uv = (a * r / tile, z / tile)
    me.uv_layers.active = uvl
basket = parts[36]
basket.data.materials.clear(); basket.data.materials.append(MAT["steelDiamond"]); basket.data.materials.append(MAT["steelPolished"])
for p in basket.data.polygons: p.material_index = 0 if abs(p.normal.z) < 0.55 else 1
cyl_uv(basket)
# 面板玻璃 g70：平面 UV（面板中心与 240mm 覆盖范围同 Three.js 工程）
gl = parts[VAR["model"]["panel_glass_part"]]
cx, _, cz = [v / 1000 for v in PM["panel"]["center_mm"]]; S = PM["panel"]["size_mm"] / 1000
uvl = gl.data.uv_layers.new(name="panel")
for li, l in enumerate(gl.data.loops):
    x, y, z = gl.data.vertices[l.vertex_index].co   # Blender：x = 产品 x，y = -产品 z
    uvl.data[li].uv = (0.5 + (x - cx) / S, 0.5 + (y + cz) / S)
gl.data.materials.clear(); gl.data.materials.append(MAT["lidGlass"])
print(f"材质 {time.time() - t0:.1f}s", flush=True)

# ---------------- 刚体组：产品根（收尾下落）→ 上盖铰链 / 内桶转轴 ----------------
def empty(name, loc, parent=None):
    e = bpy.data.objects.new(name, None); e.empty_display_size = 0.05; sc.collection.objects.link(e)
    e.location = loc
    if parent: e.parent = parent
    return e
root = empty("PRODUCT_ROOT", (0, 0, 0))
lid_e = empty("LID_HINGE", P(*PM["doors"]["lid"]["hinge"]), root)
bas_e = empty("BASKET_AXIS", P(*PM["drums"]["basket"]["center"]), root)
def attach(o, parent):
    mw = o.matrix_world.copy(); o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted(); o.matrix_world = mw
bpy.context.view_layer.update()
lid_ids = set(PM["doors"]["lid"]["parts"]); bas_ids = set(PM["drums"]["basket"]["parts"])
for gid, o in parts.items():
    attach(o, lid_e if gid in lid_ids else bas_e if gid in bas_ids else root)

# ---------------- 水珠（机身上半部 + 上盖外侧，避开面板圆环区） ----------------
D = cfg["droplets"]; rs = np.random.default_rng(D["seed"])
def tri_data(o):
    me = o.data; me.calc_loop_triangles()
    V = np.array([(o.matrix_world @ v.co)[:] for v in me.vertices])
    T = np.array([t.vertices[:] for t in me.loop_triangles])
    return V, T
def sample(objs, n, keep):
    Vs, Ts, off = [], [], 0
    for o in objs:
        V, T = tri_data(o); Vs.append(V); Ts.append(T + off); off += len(V)
    V = np.concatenate(Vs); T = np.concatenate(Ts)
    A = V[T]; cr = np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]); ar = np.linalg.norm(cr, axis=1); nrm_ = cr / (ar[:, None] + 1e-12)
    ok = keep(A.mean(1), nrm_) & (ar > 0); w = ar * ok; w /= w.sum()
    idx = rs.choice(len(T), n, p=w); r1 = np.sqrt(rs.random(n)); r2 = rs.random(n)
    pts = A[idx, 0] * (1 - r1)[:, None] + A[idx, 1] * (r1 * (1 - r2))[:, None] + A[idx, 2] * (r1 * r2)[:, None]
    return pts, nrm_[idx]
def drop_mesh(name, pts, nrms, parent):
    bm = bmesh.new()
    for p, n in zip(pts, nrms):
        r = rs.uniform(*D["radius_mm"]) / 1000 * (1 if rs.random() > 0.15 else 0.5)
        rot = Vector((0, 0, 1)).rotation_difference(Vector(n)).to_matrix().to_4x4()
        M = Matrix.Translation(Vector(p) + Vector(n) * r * D["flatten"] * 0.35) @ rot @ Matrix.Diagonal((r * rs.uniform(0.85, 1.2), r, r * D["flatten"], 1))
        bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0, matrix=M)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); sc.collection.objects.link(o); o.data.materials.append(wd); attach(o, parent)
    return o
pc = P(cx, 0.338, cz)
if D.get("enabled", True):   # 2026-10-16 起默认关闭（对密集恐惧症观众不友好），改用扫光
    body_pts, body_n = sample([parts[61]], D["body_count"], lambda c, n: (c[:, 2] > D["min_height"]) & (n[:, 2] > -0.15))
    drop_mesh("DROPS_BODY", body_pts, body_n, root)
    lid_pts, lid_n = sample([parts[70], parts[71]], D["lid_count"], lambda c, n: (n[:, 2] > 0.2) & (np.hypot(c[:, 0] - pc.x, c[:, 1] - pc.y) > D["panel_clear_mm"] / 1000))
    drop_mesh("DROPS_LID", lid_pts, lid_n, lid_e)

# ---------------- 收尾展示场景：黑色镜面地面 + 圆台 + 发光环 ----------------
ST = cfg["stage"]
bpy.ops.mesh.primitive_plane_add(size=120, location=(0, 0, -ST["pedestal_h"])); floor = bpy.context.object; floor.name = "FLOOR"
floor.data.materials.append(principled("floor_black_satin", (0.003, 0.003, 0.0035), 0.0, 0.6, 0.0, 0.1, **{"Specular IOR Level": 0.0}))  # 缎面黑：只柔和地映出产品，不映出灯片
bpy.ops.mesh.primitive_cylinder_add(vertices=256, radius=ST["pedestal_r"], depth=ST["pedestal_h"], location=(0, 0, -ST["pedestal_h"] / 2)); ped = bpy.context.object; ped.name = "PEDESTAL"
ped.data.materials.append(principled("pedestal_dark", (0.02, 0.021, 0.024), 0.3, 0.5, 0.0, 0.2))
bpy.ops.mesh.primitive_torus_add(major_radius=ST["pedestal_r"] - 0.004, minor_radius=0.0018, major_segments=256, minor_segments=12, location=(0, 0, -0.0008)); ring = bpy.context.object; ring.name = "PEDESTAL_RING"
rm = bpy.data.materials.new("ring_emission"); rm.use_nodes = True; rn = rm.node_tree; rn.nodes.remove(rn.nodes["Principled BSDF"])
em = rn.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (0.85, 0.9, 1.0, 1); rn.links.new(em.outputs[0], rn.nodes["Material Output"].inputs[0])
ring.data.materials.append(rm)

# ---------------- 灯光（面积光，强度按 lights 时间轴从暗到亮） ----------------
target = empty("LIGHT_TARGET", P(0, 0.2, 0))
def area(name, loc, size, size_y, energy, color=(1, 1, 1), tgt=target):
    L = bpy.data.lights.new(name, "AREA"); L.shape = "RECTANGLE"; L.size = size; L.size_y = size_y; L.energy = energy; L.color = color
    o = bpy.data.objects.new(name, L); sc.collection.objects.link(o); o.location = loc
    c = o.constraints.new("TRACK_TO"); c.target = tgt; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    return o
LIG = {
    "rim_l": area("RIM_L", P(-0.85, 0.42, -0.75), 0.12, 1.8, 38, (0.88, 0.93, 1.0)),
    "rim_r": area("RIM_R", P(0.85, 0.38, -0.7), 0.12, 1.8, 34, (0.88, 0.93, 1.0)),
    "top": area("TOP", P(0.0, 1.5, 0.05), 0.9, 0.9, 4, (1, 0.98, 0.96)),
    "key": area("KEY", P(-0.9, 0.75, 0.9), 0.7, 1.1, 5, (1.0, 0.97, 0.93)),
    "fill": area("FILL", P(1.0, 0.45, 0.9), 0.5, 0.8, 3.5, (0.92, 0.95, 1.0)),
    "streak": area("STREAK", P(*cfg["streak_path"]["from"]), 0.03, 1.6, 9, (1, 1, 1), empty("STREAK_TARGET", P(0, 0.335, 0))),
    "inner": area("INNER", P(0.0, 0.40, 0.04), 0.14, 0.14, 0.35, (1, 1, 1), empty("INNER_TARGET", P(0, 0.12, -0.02))),
}
# 扫光：竖向细条面光源沿直线掠过，机身漆面高光随之滑动（替代水珠表现质感）
SW = []
for s_ in cfg.get("sweeps", []):
    o = area(s_["name"], P(*s_["from"]), s_["size"][0], s_["size"][1], 0.0, (1, 1, 1), empty(s_["name"] + "_TARGET", P(*s_["target"])))
    o.data.diffuse_factor = 0.0; o.data.volume_factor = 0.0   # 只留镜面反射：机身上是一道细高光滑过，而不是整体被照亮
    try: o.visible_diffuse = False; o.visible_volume_scatter = False
    except Exception: pass
    SW.append((s_, o))
BASE = {k: o.data.energy for k, o in LIG.items()}
# 顶部柔光只做漫射照明：不在黑玻璃面板与机身上留下整片反光（面板前缘曾出现灰色光片）
LIG["top"].data.specular_factor = 0.0
try: LIG["top"].visible_glossy = False
except Exception: pass
w = sc.world = bpy.data.worlds.new("WORLD"); w.use_nodes = True
wb = w.node_tree.nodes["Background"]; wb.inputs["Color"].default_value = (0.012, 0.013, 0.016, 1)

# ---------------- 相机（单调三次插值，逐帧烘焙；画幅比例改变时水平视场不变） ----------------
cam_d = bpy.data.cameras.new("CAM"); cam_d.sensor_fit = "HORIZONTAL"; cam_d.sensor_width = 36; cam_d.clip_start = 0.01; cam_d.clip_end = 60
cam = bpy.data.objects.new("CAM", cam_d); sc.collection.objects.link(cam); sc.camera = cam
cam_t = empty("CAM_TARGET", (0, 0, 0))
c = cam.constraints.new("TRACK_TO"); c.target = cam_t; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
DROP0 = cfg["product_drop"][0][1]; T_LAND = cfg["product_drop"][-2][0]
def key_state(k):
    tg = Vector(k["target"])
    if "orbit" in k:
        o = k["orbit"]; az, el = math.radians(o["az"]), math.radians(o["el"])
        pos = tg + Vector((math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el))) * o["dist"]
    else: pos = Vector(k["pos"])
    lift = DROP0 if k["t"] <= T_LAND else 0.0   # 落地前相机跟随悬空的产品
    return [*(P(*pos) + Vector((0, 0, lift))), *(P(*tg) + Vector((0, 0, lift))), k["lens"]]
keys = cfg["camera"]["keys"]; KT, KV = [], []
for a, bk in zip(keys, keys[1:] + [None]):
    KT.append(a["t"]); KV.append(key_state(a))
    if bk and "orbit" in a and "orbit" in bk:   # 环绕段：按球坐标补中间点，保证是圆弧而不是弦
        n = max(1, int(abs(bk["orbit"]["az"] - a["orbit"]["az"]) / 10))
        for i in range(1, n):
            x = i / n; o = {kk: lerp(a["orbit"][kk], bk["orbit"][kk], x) for kk in ("az", "el", "dist")}
            tg = [lerp(a["target"][j], bk["target"][j], x) for j in range(3)]
            KT.append(lerp(a["t"], bk["t"], x)); KV.append(key_state({"t": lerp(a["t"], bk["t"], x), "orbit": o, "target": tg, "lens": lerp(a["lens"], bk["lens"], x)}))
KT = np.array(KT); KV = np.array(KV)
def pchip(x, y, xq):  # Fritsch–Carlson 单调三次
    h = np.diff(x); d = np.diff(y) / h; m = np.zeros_like(y)
    for i in range(1, len(x) - 1):
        if d[i - 1] * d[i] > 0:
            w1, w2 = 2 * h[i] + h[i - 1], h[i] + 2 * h[i - 1]; m[i] = (w1 + w2) / (w1 / d[i - 1] + w2 / d[i])
    i = np.clip(np.searchsorted(x, xq) - 1, 0, len(x) - 2); t = (xq - x[i]) / h[i]
    h00, h10, h01, h11 = 2 * t**3 - 3 * t**2 + 1, t**3 - 2 * t**2 + t, -2 * t**3 + 3 * t**2, t**3 - t**2
    return h00 * y[i] + h10 * h[i] * m[i] + h01 * y[i + 1] + h11 * h[i] * m[i + 1]
TQ = np.array([(f - 1) / FPS for f in range(1, NF + 1)])
CV = np.stack([pchip(KT, KV[:, j], np.clip(TQ, KT[0], KT[-1])) for j in range(7)], 1)
AS = cfg["aspects"][ASPECT]
for f in range(1, NF + 1):
    t = TQ[f - 1]; v = CV[f - 1]
    cam.location = v[0:3]; cam.keyframe_insert("location", frame=f)
    cam_t.location = v[3:6]; cam_t.keyframe_insert("location", frame=f)
    cam_d.lens = v[6] * (track(AS["lens_mul"], t) if "lens_mul" in AS else 1.0); cam_d.keyframe_insert("lens", frame=f)   # 竖屏/方屏：按镜头放大产品
    cam_d.shift_x = -AS.get("end_shift_x", 0) * smooth((t - 13.0) / 1.2); cam_d.keyframe_insert("shift_x", frame=f)   # 收尾：产品让出文字区
    # 上盖 / 内桶 / 产品下落 / 灯光
    lid_e.rotation_euler.x = PM["doors"]["lid"]["open_sign"] * math.radians(track(cfg["lid"], t)); lid_e.keyframe_insert("rotation_euler", index=0, frame=f)
    x = (t - cfg["product_drop"][-2][0]) / (cfg["product_drop"][-1][0] - cfg["product_drop"][-2][0])
    root.location.z = DROP0 if x <= 0 else DROP0 * (1 - (1 - (1 - min(1, x)) ** 3)) if x < 1 else 0.0
    root.keyframe_insert("location", index=2, frame=f)
    for k, o in LIG.items():
        o.data.energy = BASE[k] * track(cfg["lights"][k], t); o.data.keyframe_insert("energy", frame=f)
    for s_, o in SW:
        x = (t - s_["t0"]) / (s_["t1"] - s_["t0"]); xc = min(1, max(0, x))
        o.location = P(*[lerp(a, b, smooth(xc)) for a, b in zip(s_["from"], s_["to"])]); o.keyframe_insert("location", frame=f)
        o.data.energy = s_["energy"] * (math.sin(math.pi * xc) ** 0.7 if 0 < x < 1 else 0.0); o.data.keyframe_insert("energy", frame=f)
    sp = cfg["streak_path"]; xs = smooth((t - sp["t0"]) / (sp["t1"] - sp["t0"]))
    LIG["streak"].location = P(*[lerp(a, b, xs) for a, b in zip(sp["from"], sp["to"])]); LIG["streak"].keyframe_insert("location", frame=f)
    s = track(cfg["lights"]["stage"], t); em.inputs["Strength"].default_value = ST["ring_emission"] * s; em.inputs["Strength"].keyframe_insert("default_value", frame=f)
    wb.inputs["Strength"].default_value = track(cfg["lights"]["world"], t); wb.inputs["Strength"].keyframe_insert("default_value", frame=f)
# 内桶转角：转速积分
ang = 0.0; rpm = cfg["basket_rpm"]
for f in range(1, NF + 1):
    t = TQ[f - 1]; ang += track(rpm, t) / 60 * 2 * math.pi / FPS
    bas_e.rotation_euler.z = ang; bas_e.keyframe_insert("rotation_euler", index=2, frame=f)
def fcurves(idb):
    ad = idb.animation_data
    if not ad or not ad.action: return []
    try: return list(ad.action.fcurves)
    except Exception: return [fc for l in ad.action.layers for s in l.strips for cb in s.channelbags for fc in cb.fcurves]
for idb in [cam, cam_t, cam_d, lid_e, root, bas_e, w.node_tree, rm.node_tree] + [o for o in LIG.values()] + [o.data for o in LIG.values()] + [o for _, o in SW] + [o.data for _, o in SW]:
    for fc in fcurves(idb):
        for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
print(f"动画 {NF} 帧 {time.time() - t0:.1f}s", flush=True)

# ---------------- 片尾文字（无品牌）：挂在相机前方，透明度渐入 ----------------
ET = cfg["end_text"]
if ET.get("enabled") and AS.get("text") != "post":   # text=post：片尾文字由 tools/voiceover.py 写进字幕，按画幅排版
    tm = bpy.data.materials.new("end_text"); tm.use_nodes = True; tn = tm.node_tree; tn.nodes.remove(tn.nodes["Principled BSDF"])
    te = tn.nodes.new("ShaderNodeEmission"); te.inputs["Color"].default_value = (1, 1, 1, 1); te.inputs["Strength"].default_value = 1.0
    tt = tn.nodes.new("ShaderNodeBsdfTransparent"); mx = tn.nodes.new("ShaderNodeMixShader")
    tn.links.new(tt.outputs[0], mx.inputs[1]); tn.links.new(te.outputs[0], mx.inputs[2]); tn.links.new(mx.outputs[0], tn.nodes["Material Output"].inputs[0])
    try: tm.surface_render_method = "BLENDED"
    except Exception: pass
    for f in range(1, NF + 1):
        mx.inputs[0].default_value = smooth((TQ[f - 1] - ET["t0"]) / 0.6); mx.inputs[0].keyframe_insert("default_value", frame=f)
    for fc in fcurves(tm.node_tree):
        for kp in fc.keyframe_points: kp.interpolation = "LINEAR"
    dist = 0.5; half_w = dist * 18 / cam_d.lens  # 收尾焦距下的半幅宽（米）
    W_, H_ = AS["size"]; half_h = half_w * H_ / W_
    def text(body, font, size, x, y, align):
        cu = bpy.data.curves.new("TXT", "FONT"); cu.body = body; cu.font = bpy.data.fonts.load(str(ROOT / f"assets/fonts/{font}"))
        cu.size = size; cu.align_x = align; cu.align_y = "CENTER"; cu.materials.append(tm)
        o = bpy.data.objects.new("TXT", cu); sc.collection.objects.link(o); o.parent = cam; o.location = (x, y, -dist); return o
    if AS["text"] == "left":
        x0 = -half_w * (0.86 + 2 * AS.get("end_shift_x", 0))
        text(ET["title"], "LantingheiSC-Heavy.ttf", half_w * 0.095, x0, half_h * 0.13, "LEFT")
        text(ET["sub"], "LantingheiSC-Demibold.ttf", half_w * 0.03, x0, -half_h * 0.05, "LEFT")
    else:
        text(ET["title"], "LantingheiSC-Heavy.ttf", half_w * 0.15, 0, -half_h * 0.62, "CENTER")
        text(ET["sub"], "LantingheiSC-Demibold.ttf", half_w * 0.05, 0, -half_h * 0.78, "CENTER")

# ---------------- 渲染设置 ----------------
eng = ENGINE or ("BLENDER_EEVEE_NEXT" if QUALITY == "preview" else "CYCLES")
sc.render.engine = eng
if cfg.get("motion_blur"):   # 高速旋转（350 转/分）需要运动模糊
    sc.render.use_motion_blur = True; sc.render.motion_blur_shutter = 0.5
scale = 1.0 if QUALITY == "final" else 0.5
W_, H_ = AS["size"]; f4k = 2 if QUALITY == "final" else 1
sc.render.resolution_x, sc.render.resolution_y = int(W_ * f4k), int(H_ * f4k)
sc.render.resolution_percentage = int(100 * scale) if QUALITY != "final" else 100
if eng == "CYCLES":
    pr_ = bpy.context.preferences.addons["cycles"].preferences; pr_.compute_device_type = "METAL"; pr_.get_devices()
    for d in pr_.devices: d.use = d.type == "METAL"
    sc.cycles.device = "GPU"; sc.cycles.samples = 96 if QUALITY == "final" else 32; sc.cycles.use_denoising = True
    sc.cycles.max_bounces = 8; sc.cycles.transmission_bounces = 8; sc.cycles.glossy_bounces = 4
else:
    e = sc.eevee
    for attr, val in (("taa_render_samples", 64 if QUALITY == "final" else 24), ("use_raytracing", True), ("use_shadows", True), ("shadow_ray_count", 2), ("shadow_step_count", 8)):
        try: setattr(e, attr, val)
        except Exception as ex: print("eevee", attr, ex)
    try: e.ray_tracing_options.resolution_scale = "1"; e.ray_tracing_method = "SCREEN"
    except Exception as ex: print("eevee rt", ex)
vs = sc.view_settings
try: vs.view_transform = "AgX"; vs.look = "AgX - Medium High Contrast"
except Exception as ex: print("cm", ex)
vs.exposure = 0.0
# 合成：辉光（面板、发光环、扫光）
sc.use_nodes = True; tr = sc.node_tree
rl = tr.nodes.get("Render Layers") or tr.nodes.new("CompositorNodeRLayers"); co = tr.nodes.get("Composite") or tr.nodes.new("CompositorNodeComposite")
gn = tr.nodes.new("CompositorNodeGlare")
try: gn.glare_type = "BLOOM"
except Exception: gn.glare_type = "FOG_GLOW"
try: gn.threshold = 1.0; gn.mix = -0.8; gn.size = 6
except Exception: pass
tr.links.new(rl.outputs["Image"], gn.inputs["Image"]); tr.links.new(gn.outputs["Image"], co.inputs["Image"])
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGB"; sc.render.image_settings.color_depth = "8"
tag = f"{VARIANT}_{ASPECT}_{QUALITY}" + ("" if FPS == cfg["fps"] else f"_{FPS}fps")
sc.render.filepath = str(ROOT / f"build/frames/{tag}/f_")
sc["ad_tag"] = tag
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print(f"保存 {OUT}  引擎 {eng}  {sc.render.resolution_x}×{sc.render.resolution_y}@{sc.render.resolution_percentage}%  {time.time() - t0:.1f}s", flush=True)
