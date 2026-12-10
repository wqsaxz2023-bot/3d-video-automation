"""写实渲染公用：坐标换算、程序化 PBR 材质、几何构件、产品导入（与 60 秒母版同一 GLB 与材质）、photo cam、Cycles 设置。

坐标：Studio 产品坐标 (x, y, z)（米，Y 上，正面 +Z，产品底面中心为原点、台面 y=0）→ Blender (x, -z, y)。
场景几何直接在世界坐标里建网格（物体原点 = 世界原点），因此材质的 Object 坐标就是真实米制尺度。
"""
import bpy, bmesh, json, math, random
from pathlib import Path
from mathutils import Vector, Matrix
import numpy as np


def S2B(x, y, z):
    return Vector((x, -z, y))


def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c] + [1.0]


def kelvin(k):
    """色温 → 线性 RGB（Tanner Helland 近似，归一到最大分量 1）"""
    t = k / 100
    r = 255 if t <= 66 else 329.698727446 * ((t - 60) ** -0.1332047592)
    g = 99.4708025861 * math.log(t) - 161.1195681661 if t <= 66 else 288.1221695283 * ((t - 60) ** -0.0755148492)
    b = 255 if t >= 66 else (0 if t <= 19 else 138.5177312231 * math.log(t - 10) - 305.0447927307)
    c = [min(255, max(0, v)) / 255 for v in (r, g, b)]
    lin = [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c]
    m = max(lin); return [v / m for v in lin]


# ---------------- 节点工具 ----------------
def new_mat(name):
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; return m, nt, nt.nodes["Principled BSDF"]


def nn(nt, kind, **inp):
    n = nt.nodes.new(kind)
    for k, v in inp.items():
        if k.startswith("_"): setattr(n, k[1:], v)
        else: n.inputs[k].default_value = v
    return n


def lk(nt, a, b): nt.links.new(a, b)


def obj_coord(nt, swizzle=None, scale=(1, 1, 1)):
    """物体坐标（米）；swizzle 例如 'xz' 把墙面的 (x, z) 映到纹理 (u, v)"""
    tc = nt.nodes.new("ShaderNodeTexCoord")
    if not swizzle and scale == (1, 1, 1): return tc.outputs["Object"]
    sp = nt.nodes.new("ShaderNodeSeparateXYZ"); lk(nt, tc.outputs["Object"], sp.inputs[0])
    cb = nt.nodes.new("ShaderNodeCombineXYZ"); idx = {"x": 0, "y": 1, "z": 2}
    sw = swizzle or "xyz"
    for i, ch in enumerate(sw):
        mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = scale[i]
        lk(nt, sp.outputs[idx[ch]], mul.inputs[0]); lk(nt, mul.outputs[0], cb.inputs[i])
    return cb.outputs[0]


def ramp(nt, fac, stops):
    r = nt.nodes.new("ShaderNodeValToRGB"); el = r.color_ramp.elements
    el[0].position, el[0].color = stops[0][0], stops[0][1]
    el[1].position, el[1].color = stops[-1][0], stops[-1][1]
    for p, c in stops[1:-1]:
        e = el.new(p); e.color = c
    lk(nt, fac, r.inputs["Fac"]); return r


def bump(nt, height, strength, distance, normal=None):
    b = nn(nt, "ShaderNodeBump", Strength=strength, Distance=distance)
    lk(nt, height, b.inputs["Height"])
    if normal is not None: lk(nt, normal, b.inputs["Normal"])
    return b.outputs["Normal"]


def mix_rgb(nt, fac, a, b, blend="MIX"):
    m = nt.nodes.new("ShaderNodeMix"); m.data_type = "RGBA"; m.blend_type = blend
    if isinstance(fac, float): m.inputs["Factor"].default_value = fac
    else: lk(nt, fac, m.inputs["Factor"])
    for slot, v in ((6, a), (7, b)):
        if isinstance(v, (list, tuple)): m.inputs[slot].default_value = v
        else: lk(nt, v, m.inputs[slot])
    return m.outputs[2]


def math_n(nt, op, a, b=None):
    m = nt.nodes.new("ShaderNodeMath"); m.operation = op
    for i, v in enumerate((a, b)):
        if v is None: continue
        if isinstance(v, (int, float)): m.inputs[i].default_value = v
        else: lk(nt, v, m.inputs[i])
    return m.outputs[0]


def madd(nt, a, mul, add):
    m = nt.nodes.new("ShaderNodeMath"); m.operation = "MULTIPLY_ADD"
    lk(nt, a, m.inputs[0]); m.inputs[1].default_value = mul; m.inputs[2].default_value = add
    return m.outputs[0]


def shade(c, k):
    return [c[0] * k, c[1] * k, c[2] * k, 1.0]


# ---------------- 程序化 PBR 材质（真实米制尺度） ----------------
def mat_tiles(name, swz, size, grout, colors, grout_color, rough, offset=(0.0, 0.0), bond=0.0, wave=0.00035):
    """瓷砖：每块砖色差 + 2mm 缝 + 缝内凹 1mm 圆角 + 砖面低频起伏；粗糙度砖/缝分开"""
    m, nt, b = new_mat(name)
    co = obj_coord(nt, swz)
    off = nn(nt, "ShaderNodeVectorMath", _operation="ADD"); off.inputs[1].default_value = (offset[0], offset[1], 0); lk(nt, co, off.inputs[0])
    br = nn(nt, "ShaderNodeTexBrick", Scale=1.0, **{"Mortar Size": grout, "Mortar Smooth": 0.35, "Bias": 0.0, "Brick Width": size[0], "Row Height": size[1]})
    br.offset = bond; br.offset_frequency = 2; br.squash = 1.0
    br.inputs["Color1"].default_value = srgb(colors[0]); br.inputs["Color2"].default_value = srgb(colors[1]); br.inputs["Mortar"].default_value = srgb(grout_color)
    lk(nt, off.outputs[0], br.inputs["Vector"])
    # 釉面细微斑点（真实瓷砖的颗粒），按砖面世界尺度
    sp = nn(nt, "ShaderNodeTexNoise", Scale=220.0, Detail=2.0); lk(nt, co, sp.inputs["Vector"])
    col = mix_rgb(nt, 0.06, br.outputs["Color"], sp.outputs["Color"], "OVERLAY")
    lk(nt, col, b.inputs["Base Color"])
    lk(nt, madd(nt, br.outputs["Fac"], 0.92 - rough, rough), b.inputs["Roughness"])
    # 高度：缝凹 + 砖面低频起伏（反射轻微变形，避免“完美平面”）
    lo = nn(nt, "ShaderNodeTexNoise", Scale=2.2, Detail=1.0); lk(nt, co, lo.inputs["Vector"])
    h = madd(nt, lo.outputs["Fac"], wave / 0.001, 0.0)
    hm = math_n(nt, "SUBTRACT", h, br.outputs["Fac"])
    lk(nt, bump(nt, hm, 1.0, 0.001), b.inputs["Normal"])
    b.inputs["Specular IOR Level"].default_value = 0.5
    return m


def mat_quartz(name, color, rough):
    """石英台面：细颗粒斑点（1–2mm）+ 低频色差 + 粗糙度起伏 + 极细凹凸"""
    m, nt, b = new_mat(name)
    co = obj_coord(nt)
    base = srgb(color)
    v = nn(nt, "ShaderNodeTexVoronoi", Scale=520.0, Randomness=1.0); lk(nt, co, v.inputs["Vector"])
    sp = ramp(nt, v.outputs["Distance"], [(0.0, shade(base, 0.72)), (0.08, shade(base, 0.9)), (0.16, base), (1.0, base)])
    v2 = nn(nt, "ShaderNodeTexVoronoi", Scale=260.0, Randomness=1.0); lk(nt, co, v2.inputs["Vector"])
    sp2 = ramp(nt, v2.outputs["Distance"], [(0.0, shade(base, 1.08)), (0.06, base), (1.0, base)])
    lo = nn(nt, "ShaderNodeTexNoise", Scale=3.0, Detail=3.0); lk(nt, co, lo.inputs["Vector"])
    tone = ramp(nt, lo.outputs["Fac"], [(0.3, shade(base, 0.97)), (0.7, shade(base, 1.02))])
    c = mix_rgb(nt, 0.5, sp.outputs["Color"], sp2.outputs["Color"], "MULTIPLY")
    c = mix_rgb(nt, 1.0, c, tone.outputs["Color"], "MULTIPLY")
    c = math_mul_color(nt, c, 1.0 / max(1e-3, base[1]))
    lk(nt, c, b.inputs["Base Color"])
    rn = nn(nt, "ShaderNodeTexNoise", Scale=18.0, Detail=4.0); lk(nt, co, rn.inputs["Vector"])
    rg = ramp(nt, rn.outputs["Fac"], [(0.3, (rough - 0.06,) * 3 + (1,)), (0.7, (rough + 0.06,) * 3 + (1,))])
    lk(nt, rg.outputs["Color"], b.inputs["Roughness"])
    fn = nn(nt, "ShaderNodeTexNoise", Scale=700.0, Detail=2.0); lk(nt, co, fn.inputs["Vector"])
    lk(nt, bump(nt, fn.outputs["Fac"], 0.08, 0.0003), b.inputs["Normal"])
    return m


def math_mul_color(nt, c, k):
    m = nt.nodes.new("ShaderNodeMix"); m.data_type = "RGBA"; m.blend_type = "MULTIPLY"; m.inputs["Factor"].default_value = 1.0
    lk(nt, c, m.inputs[6]); m.inputs[7].default_value = (1, 1, 1, 1); return m.outputs[2]


def mat_paint(name, color, rough=0.9, stipple=0.12):
    """乳胶漆墙：极低频明度起伏 ±2% + 滚筒颗粒凹凸"""
    m, nt, b = new_mat(name)
    co = obj_coord(nt); base = srgb(color)
    lo = nn(nt, "ShaderNodeTexNoise", Scale=0.9, Detail=3.0); lk(nt, co, lo.inputs["Vector"])
    t = ramp(nt, lo.outputs["Fac"], [(0.3, shade(base, 0.975)), (0.7, shade(base, 1.015))])
    lk(nt, t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    st = nn(nt, "ShaderNodeTexNoise", Scale=900.0, Detail=2.0, Roughness=0.6); lk(nt, co, st.inputs["Vector"])
    lk(nt, bump(nt, st.outputs["Fac"], stipple, 0.0004), b.inputs["Normal"])
    return m


def mat_lacquer(name, color, rough=0.5):
    """哑光烤漆柜门：橘皮纹 + 轻微粗糙度起伏"""
    m, nt, b = new_mat(name)
    co = obj_coord(nt); base = srgb(color)
    b.inputs["Base Color"].default_value = base
    rn = nn(nt, "ShaderNodeTexNoise", Scale=12.0, Detail=3.0); lk(nt, co, rn.inputs["Vector"])
    rg = ramp(nt, rn.outputs["Fac"], [(0.3, (rough - 0.05,) * 3 + (1,)), (0.7, (rough + 0.05,) * 3 + (1,))])
    lk(nt, rg.outputs["Color"], b.inputs["Roughness"])
    op = nn(nt, "ShaderNodeTexNoise", Scale=380.0, Detail=1.0); lk(nt, co, op.inputs["Vector"])
    lk(nt, bump(nt, op.outputs["Fac"], 0.05, 0.0003), b.inputs["Normal"])
    return m


def mat_oak(name, light, dark, rough, axis="x"):
    """橡木：沿长度方向拉伸的年轮条纹（2–6mm 间距）+ 导管细纹 + 粗糙度跟随纹理"""
    m, nt, b = new_mat(name)
    sc = {"x": (2.0, 70.0, 70.0), "y": (70.0, 2.0, 70.0)}[axis]
    co = obj_coord(nt, "xyz", sc)
    # 直纹为主：低畸变条带 + 低频噪声调制，色差克制（避免斑马纹/波浪纹）
    n1 = nn(nt, "ShaderNodeTexNoise", Scale=1.0, Detail=6.0, Roughness=0.55, Distortion=0.2); lk(nt, co, n1.inputs["Vector"])
    w = nn(nt, "ShaderNodeTexWave", Scale=1.4, Distortion=1.2, **{"Detail": 2.0, "Detail Scale": 0.6}); w.wave_type = "BANDS"; w.bands_direction = "Y" if axis == "x" else "X"
    lk(nt, co, w.inputs["Vector"])
    f = math_n(nt, "ADD", math_n(nt, "MULTIPLY", w.outputs["Fac"], 0.35), math_n(nt, "MULTIPLY", n1.outputs["Fac"], 0.65))
    c = ramp(nt, f, [(0.25, shade(srgb(light), 0.88)), (0.5, srgb(light)), (0.75, shade(srgb(light), 1.03))])
    sc2 = {"x": (25.0, 900.0, 900.0), "y": (900.0, 25.0, 900.0)}[axis]
    co2 = obj_coord(nt, "xyz", sc2)
    po = nn(nt, "ShaderNodeTexNoise", Scale=1.0, Detail=2.0); lk(nt, co2, po.inputs["Vector"])
    pr = ramp(nt, po.outputs["Fac"], [(0.18, (0.55, 0.55, 0.55, 1)), (0.32, (1, 1, 1, 1))])
    col = mix_rgb(nt, 1.0, c.outputs["Color"], pr.outputs["Color"], "MULTIPLY")
    lk(nt, col, b.inputs["Base Color"])
    lk(nt, madd(nt, po.outputs["Fac"], -0.15, rough + 0.08), b.inputs["Roughness"])
    hh = math_n(nt, "ADD", f, po.outputs["Fac"])
    lk(nt, bump(nt, hh, 0.12, 0.0004), b.inputs["Normal"])
    return m


def mat_terry(name, color, seed=0):
    """毛巾（棉毛圈）：高粗糙 + 绒面光泽 + 毛圈细凹凸 + 毛圈团块色差"""
    m, nt, b = new_mat(name)
    co = obj_coord(nt); base = srgb(color)
    cl = nn(nt, "ShaderNodeTexNoise", _noise_dimensions="4D", Scale=160.0, Detail=2.0, W=seed); lk(nt, co, cl.inputs["Vector"])
    t = ramp(nt, cl.outputs["Fac"], [(0.25, shade(base, 0.86)), (0.75, shade(base, 1.03))])
    lk(nt, t.outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.95
    b.inputs["Sheen Weight"].default_value = 0.9; b.inputs["Sheen Roughness"].default_value = 0.45
    b.inputs["Specular IOR Level"].default_value = 0.25
    lp = nn(nt, "ShaderNodeTexVoronoi", Scale=1100.0, Randomness=1.0); lk(nt, co, lp.inputs["Vector"])
    h = math_n(nt, "ADD", lp.outputs["Distance"], cl.outputs["Fac"])
    lk(nt, bump(nt, h, 0.6, 0.0008), b.inputs["Normal"])
    return m


def mat_rattan(name, seed=0):
    """编织海草/藤：逐根色差（按物体随机）+ 沿纤维细纹 + 中等粗糙"""
    m, nt, b = new_mat(name)
    oi = nt.nodes.new("ShaderNodeObjectInfo")
    co = obj_coord(nt)
    c = ramp(nt, oi.outputs["Random"], [(0.0, srgb("#9c7f55")), (0.5, srgb("#b39467")), (1.0, srgb("#c2a576"))])
    fn = nn(nt, "ShaderNodeTexNoise", Scale=600.0, Detail=2.0); lk(nt, co, fn.inputs["Vector"])
    fr = ramp(nt, fn.outputs["Fac"], [(0.3, (0.82, 0.82, 0.82, 1)), (0.7, (1.0, 1.0, 1.0, 1))])
    col = mix_rgb(nt, 1.0, c.outputs["Color"], fr.outputs["Color"], "MULTIPLY")
    lk(nt, col, b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = 0.72
    lk(nt, bump(nt, fn.outputs["Fac"], 0.25, 0.0004), b.inputs["Normal"])
    return m


def mat_simple(name, color, rough=0.5, metallic=0.0, **kw):
    m, nt, b = new_mat(name)
    b.inputs["Base Color"].default_value = srgb(color) if isinstance(color, str) else list(color) + [1.0]
    b.inputs["Roughness"].default_value = rough; b.inputs["Metallic"].default_value = metallic
    for k, v in kw.items(): b.inputs[k].default_value = v
    return m


# ---------------- 几何 ----------------
def link(o, coll=None):
    (coll or bpy.context.scene.collection).objects.link(o); return o


def mesh_obj(name, bm, mat=None):
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me)
    if mat: me.materials.append(mat)
    return link(o)


def box(name, x0, x1, y0, y1, z0, z1, mat=None, bevel=0.0, seg=3):
    """世界坐标轴对齐盒（Blender 坐标）；bevel>0 加倒角修改器（真实家具边缘 1–3mm）"""
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co = Vector(((x0 + x1) / 2 + v.co.x * (x1 - x0), (y0 + y1) / 2 + v.co.y * (y1 - y0), (z0 + z1) / 2 + v.co.z * (z1 - z0)))
    o = mesh_obj(name, bm, mat)
    if bevel > 0:
        md = o.modifiers.new("bevel", "BEVEL"); md.width = bevel; md.segments = seg; md.limit_method = "ANGLE"; md.harden_normals = False
    return o


def lathe(name, profile, mat, center, segs=64):
    """旋转体：profile=[(r, z), ...]（米），绕 Blender Z 轴"""
    bm = bmesh.new(); rings = []
    for i in range(segs):
        a = 2 * math.pi * i / segs
        rings.append([bm.verts.new((center[0] + r * math.cos(a), center[1] + r * math.sin(a), center[2] + z)) for r, z in profile])
    for i in range(segs):
        A, B = rings[i], rings[(i + 1) % segs]
        for j in range(len(profile) - 1):
            bm.faces.new((A[j], B[j], B[j + 1], A[j + 1]))
    o = mesh_obj(name, bm, mat)
    for p in o.data.polygons: p.use_smooth = True
    return o


def ray_vis(o, camera=True, diffuse=True, glossy=True, transmission=True, shadow=True, scatter=True):
    o.visible_camera = camera; o.visible_diffuse = diffuse; o.visible_glossy = glossy
    o.visible_transmission = transmission; o.visible_shadow = shadow; o.visible_volume_scatter = scatter


# ---------------- 产品（与 60 秒母版同一 GLB + 材质） ----------------
def import_product(cfg):
    P = cfg["product"]; PM = json.load(open(P["partsMap"]))
    before = set(bpy.data.objects)
    for f in sorted(Path(P["glbDir"]).glob("base*.glb")):
        bpy.ops.import_scene.gltf(filepath=str(f))
    parts = {}
    for o in [o for o in bpy.data.objects if o not in before]:
        if o.type == "MESH" and "source_group_id" in o.keys(): parts[int(o["source_group_id"])] = o
        elif o.type == "EMPTY" and not o.children: bpy.data.objects.remove(o)
    assert len(parts) == PM["part_count"], (len(parts), PM["part_count"])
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
    for oid in PM.get("hide_unless_focus", []):
        if oid in parts: bpy.data.objects.remove(parts.pop(oid))
    # 材质：60 秒母版 build_scene.py 同参数（用户确认的深石墨灰）
    def principled(name, color, metallic=0.0, rough=0.5, coat=0.0, coat_rough=0.1):
        m, nt, b = new_mat(name)
        b.inputs["Base Color"].default_value = srgb(color) if isinstance(color, str) else list(color) + [1.0]
        b.inputs["Metallic"].default_value = metallic; b.inputs["Roughness"].default_value = rough
        b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = coat_rough
        return m
    C = P["colors"]
    MAT = {
        "bodyGraphite": principled("body_graphite", C["bodyGraphite"], *P.get("bodyFinish", {}).get("mrcc", (0.4, 0.36, 0.45, 0.16))),
        "baseBlack": principled("base_black", C["baseBlack"], 0.0, 0.5, 0.08, 0.4),
        "lidEdge": principled("lid_edge_black_gloss", "#0b0c0e", 0.0, 0.2, 0.8, 0.08),
        "trimGrey": principled("trim_light_grey", C["trimGrey"], 0.0, 0.36, 0.3, 0.3),
        "tubWhite": principled("tub_white_plastic", (0.82, 0.82, 0.83), 0.0, 0.42, 0.12, 0.3),
        "steelPolished": principled("stainless_polished", (0.86, 0.86, 0.85), 1.0, 0.11),
        "rubber": principled("rubber_black", (0.014, 0.015, 0.017), 0.0, 0.62),
        "hingeDark": principled("hinge_dark", "#141517", 0.0, 0.5),
        "interior": principled("interior_dark", (0.05, 0.052, 0.056), 0.0, 0.65),
    }
    role_of = {i: r for r, spec in PM["roles"].items() for i in spec["ids"]}
    for gid, o in parts.items():
        m = MAT.get(role_of.get(gid, "interior"), MAT["interior"])
        o.data.materials.clear(); o.data.materials.append(m)
    # 面板玻璃 g70：丝印底色（未点亮）；与母版同一平面 UV
    pg, nt, b = new_mat("lid_glass_panel")
    b.inputs["Base Color"].default_value = srgb("#050506"); b.inputs["Roughness"].default_value = 0.03
    # 写实版：单层玻璃界面（母版另加了 Coat 1.0，等于两层反射；明亮室内会把白墙反射成银白）
    b.inputs["Coat Weight"].default_value = P.get("panelCoat", 0.0); b.inputs["Roughness"].default_value = P.get("panelRough", 0.04)
    img = nt.nodes.new("ShaderNodeTexImage"); img.image = bpy.data.images.load(P["panelPrint"], check_existing=True)
    uvn = nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = "panel"; lk(nt, uvn.outputs["UV"], img.inputs["Vector"])
    lk(nt, img.outputs["Color"], b.inputs["Base Color"])
    # 面板发光层：逐帧由 Three.js 同一份 panel07 绘制导出（render.py 按帧换图、设强度）；默认不亮
    gimg = nt.nodes.new("ShaderNodeTexImage"); gimg.name = "PANEL_GLOW"; lk(nt, uvn.outputs["UV"], gimg.inputs["Vector"])
    lk(nt, gimg.outputs["Color"], b.inputs["Emission Color"]); b.inputs["Emission Strength"].default_value = 0.0
    gl = parts[PM["panel"]["glass_part"]]
    cx, _, cz = [v / 1000 for v in PM["panel"]["center_mm"]]; S = PM["panel"]["size_mm"] / 1000
    uvl = gl.data.uv_layers.new(name="panel")
    for li, l in enumerate(gl.data.loops):
        x, y, z = gl.data.vertices[l.vertex_index].co
        uvl.data[li].uv = (0.5 + (x - cx) / S, 0.5 + (y + cz) / S)
    gl.data.materials.clear(); gl.data.materials.append(pg)
    root = bpy.data.objects.new("PRODUCT", None); link(root)
    for o in parts.values(): o.parent = root
    pos = S2B(*P.get("position", [0, 0, 0])); root.location = pos
    root.rotation_euler = (0, 0, math.radians(P.get("yawDeg", 0)))
    return root, parts, MAT


# ---------------- photo cam（与 Three.js 预览同一定义） ----------------
def set_photo_cam(cam, spec, W, H):
    pos = S2B(*spec["pos"]); tgt = S2B(*spec["target"])
    d = tgt - pos
    yaw = math.atan2(-d.x, d.y)
    if spec.get("level", True): pitch = 0.0
    else:
        pitch = math.degrees(math.atan2(d.z, math.hypot(d.x, d.y)))
        pm = spec.get("pitchMax")
        if pm is not None: pitch = max(-pm, min(pm, pitch))
    cam.location = pos
    cam.rotation_euler = (math.radians(90 + pitch), 0.0, yaw)
    cd = cam.data; cd.sensor_fit = "AUTO"; cd.sensor_width = 36.0; cd.lens = spec["focal"]
    cd.shift_x = spec.get("shiftX", 0.0); cd.shift_y = spec.get("shiftY", 0.0)
    cd.clip_start = 0.02; cd.clip_end = 60
    if spec.get("fstop"):
        cd.dof.use_dof = True; cd.dof.aperture_fstop = spec["fstop"]
        fp = S2B(*spec.get("focus", spec["target"]))
        rot = cam.rotation_euler.to_matrix(); fwd = rot @ Vector((0, 0, -1))
        cd.dof.focus_distance = max(0.05, (fp - pos).dot(fwd))
    else:
        cd.dof.use_dof = False
    return pitch


def setup_cycles(W, H, samples, R, light):
    sc = bpy.context.scene
    sc.render.engine = "CYCLES"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type = "METAL"; prefs.get_devices()
    for d in prefs.devices: d.use = d.type == "METAL"
    sc.cycles.device = "GPU"
    sc.cycles.samples = samples; sc.cycles.use_adaptive_sampling = True
    sc.cycles.adaptive_threshold = R.get("adaptiveThreshold", 0.012)
    sc.cycles.use_denoising = True; sc.cycles.denoiser = "OPENIMAGEDENOISE"
    sc.cycles.denoising_input_passes = "RGB_ALBEDO_NORMAL"; sc.cycles.denoising_prefilter = "ACCURATE"
    try: sc.cycles.denoising_use_gpu = True
    except Exception: pass
    B = R.get("bounces", {})
    sc.cycles.max_bounces = B.get("total", 12); sc.cycles.diffuse_bounces = B.get("diffuse", 5)
    sc.cycles.glossy_bounces = B.get("glossy", 6); sc.cycles.transmission_bounces = B.get("transmission", 10)
    sc.cycles.transparent_max_bounces = 12
    sc.cycles.sample_clamp_direct = 0.0; sc.cycles.sample_clamp_indirect = R.get("clampIndirect", 6)
    sc.cycles.blur_glossy = 0.6; sc.cycles.caustics_reflective = False; sc.cycles.caustics_refractive = False
    sc.cycles.use_light_tree = True
    sc.cycles.seed = 7; sc.cycles.use_animated_seed = False
    sc.render.use_persistent_data = True
    if R.get("textureLimit"): sc.cycles.texture_limit_render = str(R["textureLimit"])   # 8GB 内存：动画可限制贴图分辨率
    if R.get("tileSize"): sc.cycles.use_auto_tile = True; sc.cycles.tile_size = int(R["tileSize"])   # 逐帧动画时复用 BVH/着色器，减少每帧同步开销
    sc.render.resolution_x = W; sc.render.resolution_y = H; sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGB"; sc.render.image_settings.color_depth = "8"
    sc.render.film_transparent = False
    vs = sc.view_settings; vs.view_transform = light.get("view", "AgX")
    try: vs.look = light.get("look", "None")
    except Exception as e: print("look 不可用", e)
    vs.exposure = light.get("exposure", 0.0); vs.gamma = 1.0
    try:
        vs.use_white_balance = True; vs.white_balance_temperature = light.get("whiteBalanceK", 6500); vs.white_balance_tint = 0.0
    except Exception as e: print("白平衡不可用", e)
    sc.display_settings.display_device = "sRGB"
    sc.sequencer_colorspace_settings.name = "sRGB"


# ---------------- v2：图像 PBR（Poly Haven CC0）与 UV 工具 ----------------
ASSETS = Path(__file__).resolve().parents[2] / "library/assets/polyhaven"


def img(nt, path, colorspace="sRGB", vec=None):
    n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(str(path), check_existing=True)
    n.image.colorspace_settings.name = colorspace; n.interpolation = "Cubic"
    if vec is not None: lk(nt, vec, n.inputs["Vector"])
    return n


def mat_img_pbr(name, aid, tile_m, tint=None, tint_mode="luma", normal=0.6, rough_add=0.0, rough_mul=1.0, ao=0.6, uv="UVMap", sheen=0.0, spec=0.5):
    """贴图 PBR：UV 以米为单位（tile_m = 一张贴图对应的真实尺寸）。
    tint：只取原图明度细节 × 指定底色（用于把蓝色毛圈布等换成产品场景需要的颜色，保留真实纤维细节）"""
    m, nt, b = new_mat(name)
    uvn = nt.nodes.new("ShaderNodeUVMap"); uvn.uv_map = uv
    sc = nt.nodes.new("ShaderNodeVectorMath"); sc.operation = "SCALE"; sc.inputs["Scale"].default_value = 1.0 / tile_m
    lk(nt, uvn.outputs["UV"], sc.inputs[0]); vec = sc.outputs[0]
    d = ASSETS / aid
    dif = img(nt, d / f"{aid}_diff_2k.jpg", "sRGB", vec)
    col = dif.outputs["Color"]
    if tint:
        bw = nt.nodes.new("ShaderNodeRGBToBW"); lk(nt, col, bw.inputs[0])
        # 明度归一到 ~1 附近（贴图平均明度按 0.5 估计），只保留相对起伏
        k = nt.nodes.new("ShaderNodeMath"); k.operation = "MULTIPLY"; k.inputs[1].default_value = 2.0; lk(nt, bw.outputs[0], k.inputs[0])
        lo = nt.nodes.new("ShaderNodeMapRange"); lo.inputs["From Min"].default_value = 0.0; lo.inputs["From Max"].default_value = 2.0
        lo.inputs["To Min"].default_value = 0.55; lo.inputs["To Max"].default_value = 1.35; lk(nt, k.outputs[0], lo.inputs["Value"])
        col = mix_rgb(nt, 1.0, list(srgb(tint)) if isinstance(tint, str) else tint, lo.outputs[0], "MULTIPLY")
    if ao and (d / f"{aid}_ao_2k.jpg").exists():
        a = img(nt, d / f"{aid}_ao_2k.jpg", "Non-Color", vec)
        col = mix_rgb(nt, ao, col, a.outputs["Color"], "MULTIPLY")
    lk(nt, col, b.inputs["Base Color"])
    r = img(nt, d / f"{aid}_rough_2k.jpg", "Non-Color", vec)
    lk(nt, madd(nt, r.outputs["Color"], rough_mul, rough_add), b.inputs["Roughness"])
    n_ = img(nt, d / f"{aid}_nor_gl_2k.jpg", "Non-Color", vec)
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.uv_map = uv; nm.inputs["Strength"].default_value = normal
    lk(nt, n_.outputs["Color"], nm.inputs["Color"]); lk(nt, nm.outputs["Normal"], b.inputs["Normal"])
    b.inputs["Sheen Weight"].default_value = sheen; b.inputs["Sheen Roughness"].default_value = 0.5
    b.inputs["Specular IOR Level"].default_value = spec
    return m


def uv_planar_by_normal(o, grain_axis="x", end_mat_index=None):
    """按面法线做真实米制 UV：木纹（贴图 V 方向）沿 grain_axis；端面（法线平行 grain_axis）可指定端面材质槽"""
    me = o.data; uvl = me.uv_layers.new(name="UVMap") if "UVMap" not in me.uv_layers else me.uv_layers["UVMap"]
    ax = "xyz".index(grain_axis)
    for p in me.polygons:
        nrm = p.normal; dom = max(range(3), key=lambda i: abs(nrm[i]))
        for li in p.loop_indices:
            co = me.vertices[me.loops[li].vertex_index].co
            if dom == ax:   # 端面：两条横向坐标
                others = [i for i in range(3) if i != ax]; u, v = co[others[0]], co[others[1]]
                if end_mat_index is not None: p.material_index = end_mat_index
            else:
                other = [i for i in range(3) if i not in (ax, dom)][0]; u, v = co[other], co[ax]
            uvl.data[li].uv = (u, v)


def mat_end_grain(name, base_hex):
    """端面木纹：年轮同心环（2–4mm 间距、圆心在板下方）+ 导管点 + 比面纹略深、略粗糙"""
    m, nt, b = new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord"); sp = nt.nodes.new("ShaderNodeSeparateXYZ"); lk(nt, tc.outputs["Object"], sp.inputs[0])
    dy = math_n(nt, "SUBTRACT", sp.outputs[1], -0.25); dz = math_n(nt, "SUBTRACT", sp.outputs[2], -0.35)
    r = math_n(nt, "SQRT", math_n(nt, "ADD", math_n(nt, "MULTIPLY", dy, dy), math_n(nt, "MULTIPLY", dz, dz)))
    ns = nn(nt, "ShaderNodeTexNoise", Scale=40.0, Detail=3.0); lk(nt, tc.outputs["Object"], ns.inputs["Vector"])
    rr = math_n(nt, "ADD", r, math_n(nt, "MULTIPLY", ns.outputs["Fac"], 0.004))
    ring = math_n(nt, "SINE", math_n(nt, "MULTIPLY", rr, 2 * math.pi / 0.003))
    base = srgb(base_hex)
    c = ramp(nt, ring, [(0.0, shade(base, 0.78)), (0.6, shade(base, 0.92)), (1.0, shade(base, 0.86))])
    lk(nt, c.outputs["Color"], b.inputs["Base Color"]); b.inputs["Roughness"].default_value = 0.72
    po = nn(nt, "ShaderNodeTexVoronoi", Scale=900.0); lk(nt, tc.outputs["Object"], po.inputs["Vector"])
    lk(nt, bump(nt, po.outputs["Distance"], 0.25, 0.0004), b.inputs["Normal"])
    return m


def import_gltf_asset(aid, loc, rot_z=0.0, scale=1.0, name=None):
    """导入 Poly Haven glTF 模型（Y 上 → Blender Z 上由导入器处理），底面落到 loc[2]，保持真实尺寸"""
    d = ASSETS / aid; f = next(d.glob("*.gltf"))
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=str(f))
    new = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(name or aid, None); link(root)
    for o in new:
        if o.parent is None: o.parent = root
    bpy.context.view_layer.update()
    meshes = [o for o in new if o.type == "MESH"]
    lo = min((o.matrix_world @ Vector(c)).z for o in meshes for c in o.bound_box)
    root.scale = (scale, scale, scale); root.rotation_euler = (0, 0, rot_z)
    root.location = (loc[0], loc[1], loc[2] - lo * scale)
    return root, meshes
