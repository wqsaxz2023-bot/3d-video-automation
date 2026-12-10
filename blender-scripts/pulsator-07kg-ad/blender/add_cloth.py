"""在已搭好的场景（build_scene.py --config config/pilot_cloth.json）上加：贴身衣物布料模拟、内桶碰撞代理（随内桶转动）、
水体（进水上升）、水流力场（浮力/湍流/旋涡）、机身与上盖渐变为透明 X 光。烘焙布料缓存后另存 .blend。

用法: Blender -b <scene.blend> --python blender/add_cloth.py -- --config config/pilot_cloth.json --out build/scene_pilot_cloth.blend
衣物为代码建模的通用款（内裤、袜子），不代表具体面料；水与布料的互动为力场近似。
"""
import bpy, bmesh, json, math, sys, time
from pathlib import Path
from mathutils import Vector, Matrix, Euler
ROOT = Path(__file__).resolve().parents[1]
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(n, d=None): return argv[argv.index(n) + 1] if n in argv else d
cfg = json.load(open(arg("--config", str(ROOT / "config/pilot_cloth.json"))))
CL = cfg["cloth"]; OUT = arg("--out", str(ROOT / "build/scene_pilot_cloth.blend"))
sc = bpy.context.scene; FPS = sc.render.fps; NF = sc.frame_end
t0 = time.time()
def P(x, y, z): return Vector((x, -z, y))
def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c] + [1.0]
def smooth(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)
def track(keys, t):
    if t <= keys[0][0]: return keys[0][1]
    for (ta, va), (tb, vb) in zip(keys, keys[1:]):
        if t <= tb: return va + (vb - va) * smooth((t - ta) / max(1e-6, tb - ta))
    return keys[-1][1]
def link(o): sc.collection.objects.link(o); return o
def attach(o, parent):
    bpy.context.view_layer.update(); mw = o.matrix_world.copy(); o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted(); o.matrix_world = mw
bas = bpy.data.objects["BASKET_AXIS"]

# ---------------- 衣物：柔软内裤 + 袜子（blender/garments.py，一个布料物体，自碰撞）----------------
sys.path.insert(0, str(ROOT / "blender")); import garments
CP = CL.get("physics", {})
if CL.get("float"):   # 慢镜头：衣物舒展地漂在水中（程序化形变，不做布料解算），见 blender/float_garments.py
    import float_garments
    CLOTHS = []; FLOATS = float_garments.build(cfg, sc, Path(OUT).with_suffix("").parent / (Path(OUT).stem + "_pc2"))
else:
    clothes = garments.make_garments("CLOTHES", [(g["type"], Matrix.Translation(P(*g["pos"])) @ Euler([math.radians(v) for v in g["rot"]]).to_matrix().to_4x4() @ Matrix.Scale(g.get("scale", 1.0), 4), g["color"]) for g in CL["garments"]], sc, NF, CP)
    CLOTHS = [clothes]
    if CP.get("time_scale"): clothes.modifiers["cloth"].settings.time_scale = CP["time_scale"]   # 慢镜头：物理按比例放慢
    if CL.get("init_state"):   # 从已沉在桶底的状态开始（只算洗涤段，省时间）：基础形状 = 起始状态，静止形状 = 原始平铺衣物
        import numpy as np
        S0 = np.load(ROOT / CL["init_state"]); me_ = clothes.data
        assert len(S0) == len(me_.vertices), (len(S0), len(me_.vertices))
        clothes.shape_key_add(name="Basis", from_mix=False); rest = clothes.shape_key_add(name="REST", from_mix=False)
        for v, p_ in zip(me_.shape_keys.key_blocks["Basis"].data, S0): v.co = p_
        for v, p_ in zip(me_.vertices, S0): v.co = p_
        rest.value = 0.0
        clothes.modifiers["cloth"].settings.rest_shape_key = rest
        print("起始状态", CL["init_state"], flush=True)
    if CL.get("static"):   # 不解算：衣物停在起始状态（倒洗衣液、脱水、烘干、开盖即停等镜头），默认随内桶一起转
        clothes.modifiers.remove(clothes.modifiers["cloth"]); CLOTHS = []
        SM = CL.get("static_morph")   # 例：脱水升速时衣物从桶底甩到桶壁（两个已解算状态之间插值，配合运动模糊）
        if SM:
            import numpy as np
            S1 = np.load(ROOT / SM["state"]); kb = clothes.shape_key_add(name="MORPH", from_mix=False)
            for v, p_ in zip(kb.data, S1): v.co = p_
            for f in range(1, NF + 1):
                kb.value = track(SM["keys"], (f - 1) / FPS); kb.keyframe_insert("value", frame=f)
        if CL.get("static_follow_basket", True): attach(clothes, bas)

    print(f"衣物 {len(CL['garments'])} 件 {len(clothes.data.vertices)} 顶点 {time.time() - t0:.1f}s", flush=True)

# ---------------- 内桶碰撞代理（不渲染，随内桶转动）----------------
def collider(o, friction=20):
    m = o.modifiers.new("collision", "COLLISION"); c = o.collision
    c.thickness_outer = 0.004; c.thickness_inner = 0.004; c.cloth_friction = friction; c.damping = CL.get("collider_damping", 0.6)
    c.use_culling = True; c.use_normal = True   # 单面碰撞：法线朝向衣物一侧（桶壁/漏斗朝内、桶底朝上、盖板朝下）
    o.hide_render = True; o.display_type = "WIRE"; return o
z0, z1, R = 0.124, 0.285, 0.093
bm = bmesh.new()
wall = bmesh.ops.create_cone(bm, cap_ends=False, segments=64, radius1=R, radius2=R, depth=z1 - z0, matrix=Matrix.Translation((0, 0, (z0 + z1) / 2)))
bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=list(bm.faces))   # 桶壁法线朝内
bmesh.ops.create_circle(bm, cap_ends=True, segments=64, radius=R, matrix=Matrix.Translation((0, 0, z0)))
bmesh.ops.create_cone(bm, cap_ends=True, segments=24, radius1=0.016, radius2=0.016, depth=0.032, matrix=Matrix.Translation((0, 0, z0 + 0.016)))
for k in (range(0) if CL.get("smooth_collider") else range(3)):   # 桶壁三条竖筋 + 桶底三条短筋（实物有，帮助翻动衣物）；慢镜头可关掉（衣物不被筋条挤成团）
    a = 2 * math.pi * k / 3
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((0.086 * math.cos(a), 0.086 * math.sin(a), 0.2)) @ Matrix.Rotation(a, 4, "Z") @ Matrix.Diagonal((0.012, 0.007, 0.14, 1)))
    bmesh.ops.create_cube(bm, size=1, matrix=Matrix.Translation((0.042 * math.cos(a + 1), 0.042 * math.sin(a + 1), z0 + 0.004)) @ Matrix.Rotation(a + 1, 4, "Z") @ Matrix.Diagonal((0.045, 0.006, 0.008, 1)))
pm = bpy.data.meshes.new("BASKET_COLLIDER"); bm.to_mesh(pm); bm.free()
pc = collider(link(bpy.data.objects.new("BASKET_COLLIDER", pm)), CL.get("basket_friction", 20)); attach(pc, bas)
if CL.get("containment"):   # 保护层：桶壁外侧一层静止的隐形筒（法线朝内），高速时个别穿过桶壁的布料顶点被挡回桶内
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=False, segments=96, radius1=0.0965, radius2=0.0965, depth=0.2, matrix=Matrix.Translation((0, 0, 0.2)))
    bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=list(bm.faces))
    bmesh.ops.create_circle(bm, cap_ends=True, segments=96, radius=0.0965, matrix=Matrix.Translation((0, 0, 0.119)))
    km = bpy.data.meshes.new("CONTAIN"); bm.to_mesh(km); bm.free()
    kc = collider(link(bpy.data.objects.new("CONTAIN_COLLIDER", km)), 0); kc.collision.thickness_outer = 0.003
bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=False, segments=48, radius1=0.094, radius2=0.30, depth=0.30, matrix=Matrix.Translation((0, 0, 0.285 + 0.15)))
bm.faces.ensure_lookup_table(); bmesh.ops.reverse_faces(bm, faces=list(bm.faces))   # 漏斗法线朝内
fm = bpy.data.meshes.new("FUNNEL"); bm.to_mesh(fm); bm.free()
funnel = collider(link(bpy.data.objects.new("FUNNEL_COLLIDER", fm)), 2)
for f, x in ((1, 0.0), (round(2.4 * FPS), 0.0), (round(2.4 * FPS) + 1, 1.5)):   # 落完后移开，不影响关盖
    funnel.location = (x, 0, 0); funnel.keyframe_insert("location", frame=f)
# 关盖后的“盖子”碰撞：盖合上时滑入桶口，防止水流把衣物推出桶口
bm = bmesh.new(); bmesh.ops.create_circle(bm, cap_ends=True, segments=48, radius=0.1); bmesh.ops.reverse_faces(bm, faces=list(bm.faces)); cm = bpy.data.meshes.new("CAP"); bm.to_mesh(cm); bm.free()
cap = collider(link(bpy.data.objects.new("CAP_COLLIDER", cm)), 5)
for f, x in ((1, 0.8), (round(CL["cap_in"] * FPS), 0.8), (round(CL["cap_in"] * FPS) + 1, 0.0)):
    cap.location = (x, 0, 0.278); cap.keyframe_insert("location", frame=f)

# ---------------- 水流力场（进水后启用）：浮力、湍流、随转向的旋涡 ----------------
def field(name, kind, loc=(0, 0, 0.17)):
    e = link(bpy.data.objects.new(name, None)); e.location = loc
    bpy.context.view_layer.objects.active = e
    with bpy.context.temp_override(object=e, active_object=e, selected_objects=[e]):
        bpy.ops.object.forcefield_toggle()
    e.field.type = kind; return e
wind = field("WATER_BUOY", "WIND"); wind.rotation_euler = (0, 0, 0)
turb = field("WATER_TURB", "TURBULENCE"); turb.field.size = 0.04; turb.field.noise = 0.0
vort = field("WATER_VORTEX", "VORTEX")
rpm = cfg["basket_rpm"]
# 水的旋转滞后于内桶（一阶惯性，时间常数 tau 秒）：换向时内桶先反转，水和衣物还在往前冲 → 产生翻滚
WF0 = CL.get("water_forces", {}); TAU = WF0.get("tau", 0.0)
WATER_RPM = []; w_ = 0.0
for f in range(1, NF + 1):
    b_ = track(rpm, (f - 1) / FPS)
    w_ = b_ if TAU <= 0 else w_ + (b_ - w_) * (1 - math.exp(-1 / (FPS * TAU)))
    WATER_RPM.append((b_, w_))
for f in range(1, NF + 1):
    t = (f - 1) / FPS; lv = track(CL["water"], t)
    WF = CL.get("water_forces", {})
    b_, w_ = WATER_RPM[f - 1]
    wind.field.strength = (WF.get("buoy", 0.9) + WF.get("buoy_slip", 0.0) * abs(b_ - w_)) * lv; wind.field.keyframe_insert("strength", frame=f)   # 换向时水流涌起，把衣物托起翻滚
    b_, w_ = WATER_RPM[f - 1]
    turb.field.strength = (WF.get("turb", 0.6) + WF.get("turb_slip", 0.0) * abs(b_ - w_)) * lv; turb.field.keyframe_insert("strength", frame=f)
    vort.field.strength = WF.get("vortex", 0.012) * (w_ if TAU > 0 else track(rpm, t)) * lv; vort.field.keyframe_insert("strength", frame=f)
    for o in CLOTHS:
        WF = CL.get("water_forces", {}); st = o.modifiers["cloth"].settings
        st.air_damping = CP.get("air", 1.0) + WF.get("damp", 7.0) * lv; st.keyframe_insert("air_damping", frame=f)   # 水中阻尼大
        st.effector_weights.gravity = 1.0 + (WF.get("gravity_in_water", 1.0) - 1.0) * lv; st.effector_weights.keyframe_insert("gravity", frame=f)   # 浮力：水中重力减小

# ---------------- 水体 ----------------
bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=96, radius1=0.0915, radius2=0.0915, depth=1.0, matrix=Matrix.Translation((0, 0, 0.5)))
wm = bpy.data.meshes.new("WATER"); bm.to_mesh(wm); bm.free()
for p in wm.polygons: p.use_smooth = True
water = link(bpy.data.objects.new("WATER", wm)); water.location = (0, 0, 0.125)
wmat = bpy.data.materials.new("water"); wmat.use_nodes = True; nt = wmat.node_tree
for n in list(nt.nodes):
    if n.type != "OUTPUT_MATERIAL": nt.nodes.remove(n)
wout = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
gl_ = nt.nodes.new("ShaderNodeBsdfGlossy"); gl_.inputs["Roughness"].default_value = 0.04; gl_.inputs["Color"].default_value = (0.85, 0.93, 1.0, 1)
tr_ = nt.nodes.new("ShaderNodeBsdfTransparent"); tr_.inputs["Color"].default_value = (0.80, 0.90, 1.0, 1)
em_ = nt.nodes.new("ShaderNodeEmission"); em_.inputs["Color"].default_value = (0.35, 0.62, 1.0, 1); em_.inputs["Strength"].default_value = 0.05
fr_ = nt.nodes.new("ShaderNodeFresnel"); fr_.inputs["IOR"].default_value = 1.33
mx_ = nt.nodes.new("ShaderNodeMixShader"); ad_ = nt.nodes.new("ShaderNodeAddShader")
nz = nt.nodes.new("ShaderNodeTexNoise"); nz.noise_dimensions = "4D"; nz.inputs["Scale"].default_value = 60
bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.3; bp.inputs["Distance"].default_value = 0.002
nt.links.new(nz.outputs["Fac"], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], gl_.inputs["Normal"]); nt.links.new(bp.outputs["Normal"], fr_.inputs["Normal"])
nt.links.new(fr_.outputs[0], mx_.inputs[0]); nt.links.new(tr_.outputs[0], mx_.inputs[1]); nt.links.new(gl_.outputs[0], mx_.inputs[2])
nt.links.new(mx_.outputs[0], ad_.inputs[0]); nt.links.new(em_.outputs[0], ad_.inputs[1]); nt.links.new(ad_.outputs[0], wout.inputs["Surface"])
try: wmat.surface_render_method = "BLENDED"
except Exception: pass
if CL.get("underwater"):   # 机位在水里：水体加淡蓝体积散射（水下的通透蓝色与纵深感）
    pv = nt.nodes.new("ShaderNodeVolumePrincipled"); pv.inputs["Color"].default_value = (0.62, 0.86, 1.0, 1)
    pv.inputs["Density"].default_value = CL["underwater"].get("density", 2.5); pv.inputs["Absorption Color"].default_value = (0.55, 0.8, 1.0, 1)
    nt.links.new(pv.outputs[0], wout.inputs["Volume"])
    tr_.inputs["Color"].default_value = (1, 1, 1, 1)
    sc.eevee.volumetric_tile_size = "4"; sc.eevee.volumetric_samples = 64; sc.eevee.volumetric_end = 3.0
wm.materials.append(wmat)
LW = bpy.data.lights.new("WASH_LIGHT", "AREA"); LW.shape = "DISK"; LW.size = 0.17; LW.color = (0.95, 0.98, 1.0)
lw_o = link(bpy.data.objects.new("WASH_LIGHT", LW)); lw_o.location = (0, 0, 0.272)
for f in range(1, NF + 1):
    LW.energy = CL.get("wash_light_energy", 1.4) * track(CL.get("wash_light", [[0, 0], [3.4, 0], [4.2, 1], [10, 1]]), (f - 1) / FPS); LW.keyframe_insert("energy", frame=f)
for f in range(1, NF + 1):
    t = (f - 1) / FPS; lv = track(CL["water"], t)
    water.scale = (1, 1, max(1e-4, CL["water_height"] * lv)); water.keyframe_insert("scale", frame=f)
    water.hide_render = lv < 0.01; water.keyframe_insert("hide_render", frame=f)
    nz.inputs["W"].default_value = t * 0.8; nz.inputs["W"].keyframe_insert("default_value", frame=f)

# ---------------- 透明 X 光 ----------------
if CL.get("xray_mode") == "lid":   # 只把上盖做成透明：原零件按系数淡出（Dithered，前后遮挡正确）+ 玻璃边缘光外壳淡入，见 blender/xray_lid.py
    import xray_lid
    if CL.get("xray_keep"):   # 烘干镜头：风机/PTC/出风罩保持实体，透过透明上盖可见
        for o in bpy.data.objects:
            if o.type == "MESH" and o.name[1:].isdigit() and int(o.name[1:]) in CL["xray_keep"]:
                for slot in o.material_slots:
                    if slot.material and not slot.material.name.endswith("_keep"):
                        nm = slot.material.name + "_keep"; slot.material = bpy.data.materials.get(nm) or slot.material.copy(); slot.material.name = nm
    n_ = xray_lid.apply(sc, bpy.data.objects["LID_HINGE"], CL["xray"], CL.get("xray_rim", 1.6), CL.get("xray_keep", []))
    print("X 光上盖外壳", n_, flush=True)
else:
    # ---------------- 透明 X 光：除内桶、加热件、衣物、水外，所有零件材质混入“玻璃边缘光”----------------
    KEEP_IDS = {36, 34, 38, 35, 68, 69, 96, 3}
    grp = bpy.data.node_groups.new("XRAY_CTRL", "ShaderNodeTree")
    grp.interface.new_socket("Factor", in_out="OUTPUT", socket_type="NodeSocketFloat")
    gv = grp.nodes.new("ShaderNodeValue"); go = grp.nodes.new("NodeGroupOutput"); grp.links.new(gv.outputs[0], go.inputs[0])
    for f in range(1, NF + 1):
        gv.outputs[0].default_value = track(CL["xray"], (f - 1) / FPS); gv.outputs[0].keyframe_insert("default_value", frame=f)
    keep_mats = set()
    for o in bpy.data.objects:
        if o.type == "MESH" and o.name.startswith("g") and o.name[1:].isdigit() and int(o.name[1:]) in KEEP_IDS:
            for slot in o.material_slots:   # 内桶格孔圈、加热件与其他零件共用材质 → 复制一份保持不透明
                if not slot.material: continue
                if slot.material.name.startswith("tub_white_plastic"):
                    slot.material = slot.material.copy(); slot.material.name = "basket_ring_white"
                elif slot.material.name.startswith("interior_dark"):
                    slot.material = slot.material.copy(); slot.material.name = "heater_block"
                keep_mats.add(slot.material.name)
    wrapped = []
    targets = None
    if CL.get("xray_mode") == "lid":   # 只把上盖做成透明：每个上盖零件的材质复制一份再加 X 光
        lid_e = bpy.data.objects["LID_HINGE"]; targets = set()
        for o in bpy.data.objects:
            if o.type == "MESH" and o.parent == lid_e:
                if int(o.name[1:]) in CL.get("xray_keep", []) if o.name[1:].isdigit() else False:   # 烘干镜头：风机/PTC/出风口保持实体，透过透明上盖可见
                    for slot in o.material_slots:
                        if slot.material and not slot.material.name.endswith("_keep"):
                            nm = slot.material.name + "_keep"; slot.material = bpy.data.materials.get(nm) or slot.material.copy(); slot.material.name = nm
                    continue
                for slot in o.material_slots:
                    if slot.material and not slot.material.name.endswith("_lidx"):
                        nm = slot.material.name + "_lidx"
                        slot.material = bpy.data.materials.get(nm) or slot.material.copy(); slot.material.name = nm
                    if slot.material: targets.add(slot.material.name)
    for m in bpy.data.materials:
        if targets is not None and m.name not in targets: continue
        if m.name in keep_mats or m.name.startswith(("fabric_", "water", "floor", "pedestal", "ring_", "end_text")) or not m.use_nodes or not m.users: continue
        nt = m.node_tree; out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
        if not out or not out.inputs["Surface"].links: continue
        src = out.inputs["Surface"].links[0].from_socket
        g = nt.nodes.new("ShaderNodeGroup"); g.node_tree = grp
        tr = nt.nodes.new("ShaderNodeBsdfTransparent"); em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (0.72, 0.84, 1.0, 1)
        lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.25
        pw = nt.nodes.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 2.2
        mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; mu.inputs[1].default_value = CL.get("xray_rim", 1.6)
        nt.links.new(lw.outputs["Facing"], pw.inputs[0]); nt.links.new(pw.outputs[0], mu.inputs[0]); nt.links.new(mu.outputs[0], em.inputs["Strength"])
        ad = nt.nodes.new("ShaderNodeAddShader"); nt.links.new(tr.outputs[0], ad.inputs[0]); nt.links.new(em.outputs[0], ad.inputs[1])
        mx = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(g.outputs[0], mx.inputs[0]); nt.links.new(src, mx.inputs[1]); nt.links.new(ad.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs["Surface"]); wrapped.append(m.name)
        try: m.surface_render_method = "BLENDED"   # 平滑半透明（避免抖动噪点）
        except Exception: pass
    print("X 光材质", len(wrapped), wrapped[:8], flush=True)

# ---------------- 烘焙布料 ----------------
bpy.context.view_layer.update()
if CL.get("disk_cache"):
    bpy.ops.wm.save_as_mainfile(filepath=OUT)
    for o in CLOTHS: o.modifiers["cloth"].point_cache.use_disk_cache = True
sc.frame_set(1)
if CLOTHS:
    with bpy.context.temp_override(scene=sc):
        bpy.ops.ptcache.bake_all(bake=True)
print(f"布料烘焙完成 {time.time() - t0:.0f}s", flush=True)
import numpy as np
for f in ((1, 15, 30, 45, 60, 90, 150, 220, 300) if CLOTHS else ()):
    sc.frame_set(f); dg = bpy.context.evaluated_depsgraph_get(); Vs = []
    for o in CLOTHS:
        ev = o.evaluated_get(dg); m_ = ev.to_mesh(); Vs.append(np.array([(ev.matrix_world @ v.co)[:] for v in m_.vertices])); ev.to_mesh_clear()
    V = np.concatenate(Vs)
    r = np.hypot(V[:, 0], V[:, 1]); inside = ((r < 0.097) & (V[:, 2] > 0.11) & (V[:, 2] < 0.30)).mean()
    print(f"  帧 {f:3d}  桶内比例 {inside:.2f}  z {V[:, 2].min():.3f}..{V[:, 2].max():.3f}  r_max {r.max():.3f}  长度跨度 {np.ptp(V, 0).max():.3f}", flush=True)
bpy.ops.wm.save_as_mainfile(filepath=OUT)
print("保存", OUT, flush=True)
