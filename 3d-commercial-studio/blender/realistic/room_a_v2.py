"""A 现代洗衣区 · realistic-v2（独立预设；v1 = room_a.py 保持不动）

相对 v1（用户 10-20 视觉验收意见）：
- 层板：Poly Haven white_oak_veneer 真实木纹沿长度方向 + 端面年轮（不再是浅色积木）
- 墙砖 / 台面 / 柜门：逐块粗糙度与微倾、釉面起伏、台面淡纹与颗粒、柜门粗糙度起伏；不刻意做脏
- 材质分离：暖白乳胶漆（stucco 微凹凸）/ 冷白釉面砖 / 灰米色石英台面 / 浅灰褐柜门 / 中灰地砖 / 橡木
- 毛巾：三种折法（三折、对折、卷）+ 层间塌陷 + 毛圈/华夫格真实织物贴图 + 包边；不同随机种子避免重复褶皱
- 衣篮：Poly Haven wicker_basket_02 扫描模型（含斜靠的篮盖）；棕色瓶 → 无品牌陶瓷按压瓶；上层板放扫描芦荟盆栽
- 光：窗光更强、补光更弱（反差与方向感），AgX 对比度可配
"""
import bpy, bmesh, math, random
from mathutils import Vector
from lib import (box, lathe, link, mesh_obj, ray_vis, srgb, kelvin, new_mat, nn, lk, obj_coord, ramp, mix_rgb, math_n, madd, bump, shade,
                 mat_paint, mat_simple, mat_img_pbr, uv_planar_by_normal, mat_end_grain, import_gltf_asset, ASSETS, img)

FLOOR, CEIL = -0.86, 1.64
LW, RW, BW, FW = -1.2, 1.45, 0.32, -4.2
WIN_Y, WIN_Z = (-0.65, 0.15), (0.22, 1.42)
TOWEL_SUBD = 2   # render.py 动画模式下按配置降为 1（8GB 内存）


# ---------------- 材质 ----------------
def mat_tiles_v2(name, swz, size, grout, colors, grout_color, rough, offset=(0.0, 0.0), tilt=0.0012, rough_var=0.12):
    """瓷砖 v2：逐块色差 + 逐块粗糙度 + 逐块微倾（铺贴不可能绝对共面）+ 釉面低频起伏 + 缝凹圆角"""
    m, nt, b = new_mat(name)
    co = obj_coord(nt, swz)
    off = nn(nt, "ShaderNodeVectorMath", _operation="ADD"); off.inputs[1].default_value = (offset[0], offset[1], 0); lk(nt, co, off.inputs[0])
    def brick(c1, c2, mortar):
        br = nn(nt, "ShaderNodeTexBrick", Scale=1.0, **{"Mortar Size": grout, "Mortar Smooth": 0.45, "Bias": 0.0, "Brick Width": size[0], "Row Height": size[1]})
        br.offset = 0.0; br.squash = 1.0
        br.inputs["Color1"].default_value = c1; br.inputs["Color2"].default_value = c2; br.inputs["Mortar"].default_value = mortar
        lk(nt, off.outputs[0], br.inputs["Vector"]); return br
    br = brick(srgb(colors[0]), srgb(colors[1]), srgb(grout_color))
    rnd = brick((0, 0, 0, 1), (1, 1, 1, 1), (0.5, 0.5, 0.5, 1))   # 每块一个随机数
    rnd2 = nn(nt, "ShaderNodeTexBrick", Scale=1.0, **{"Mortar Size": grout, "Bias": 0.0, "Brick Width": size[0], "Row Height": size[1]})
    rnd2.offset = 0.0; rnd2.inputs["Color1"].default_value = (1, 1, 1, 1); rnd2.inputs["Color2"].default_value = (0, 0, 0, 1)
    sv = nn(nt, "ShaderNodeVectorMath", _operation="ADD"); sv.inputs[1].default_value = (0.37, 0.71, 0); lk(nt, off.outputs[0], sv.inputs[0]); lk(nt, sv.outputs[0], rnd2.inputs["Vector"])
    sp = nn(nt, "ShaderNodeTexNoise", Scale=260.0, Detail=2.0); lk(nt, co, sp.inputs["Vector"])
    col = mix_rgb(nt, 0.05, br.outputs["Color"], sp.outputs["Color"], "OVERLAY")
    lk(nt, col, b.inputs["Base Color"])
    r_tile = madd(nt, rnd.outputs["Color"], rough_var, rough - rough_var / 2)
    lk(nt, mix_rgb(nt, br.outputs["Fac"], (r_tile), (0.85, 0.85, 0.85, 1)), b.inputs["Roughness"])
    # 局部坐标（块内 0..1）→ 逐块微倾
    sep = nt.nodes.new("ShaderNodeSeparateXYZ"); lk(nt, off.outputs[0], sep.inputs[0])
    fu = math_n(nt, "FRACT", math_n(nt, "DIVIDE", sep.outputs[0], size[0])); fv = math_n(nt, "FRACT", math_n(nt, "DIVIDE", sep.outputs[1], size[1]))
    bwv = nt.nodes.new("ShaderNodeRGBToBW"); lk(nt, rnd.outputs["Color"], bwv.inputs[0])
    bwv2 = nt.nodes.new("ShaderNodeRGBToBW"); lk(nt, rnd2.outputs["Color"], bwv2.inputs[0])
    tu = math_n(nt, "MULTIPLY", math_n(nt, "SUBTRACT", bwv.outputs[0], 0.5), fu)
    tv = math_n(nt, "MULTIPLY", math_n(nt, "SUBTRACT", bwv2.outputs[0], 0.5), fv)
    tiltH = math_n(nt, "MULTIPLY", math_n(nt, "ADD", tu, tv), tilt / 0.001)
    lo = nn(nt, "ShaderNodeTexNoise", Scale=3.0, Detail=2.0); lk(nt, co, lo.inputs["Vector"])
    h = math_n(nt, "ADD", tiltH, math_n(nt, "MULTIPLY", lo.outputs["Fac"], 0.35))
    h = math_n(nt, "SUBTRACT", h, br.outputs["Fac"])
    lk(nt, bump(nt, h, 1.0, 0.001), b.inputs["Normal"])
    b.inputs["Specular IOR Level"].default_value = 0.5
    return m


def mat_quartz_v2(name, color, rough, vein=0.07, speckle=0.8, speckle_scale=700.0):
    """石英台面 v2：细颗粒（0.5–2mm）+ 淡淡的流纹 + 粗糙度起伏（使用痕迹不刻意做脏）"""
    m, nt, b = new_mat(name)
    co = obj_coord(nt); base = srgb(color)
    v = nn(nt, "ShaderNodeTexVoronoi", Scale=speckle_scale, Randomness=1.0); lk(nt, co, v.inputs["Vector"])
    sp = ramp(nt, v.outputs["Distance"], [(0.0, shade(base, speckle)), (0.06, shade(base, 1 - (1 - speckle) / 4)), (0.12, base), (1.0, base)])
    v2 = nn(nt, "ShaderNodeTexVoronoi", Scale=300.0, Randomness=1.0); lk(nt, co, v2.inputs["Vector"])
    sp2 = ramp(nt, v2.outputs["Distance"], [(0.0, shade(base, 1.1)), (0.05, base), (1.0, base)])
    wv = nn(nt, "ShaderNodeTexWave", Scale=1.3, Distortion=9.0, Detail=6.0, **{"Detail Roughness": 0.7}); wv.bands_direction = "DIAGONAL"; lk(nt, co, wv.inputs["Vector"])
    vr = ramp(nt, wv.outputs["Fac"], [(0.0, shade(base, 1.0 - vein)), (0.08, base), (1.0, base)])
    c = mix_rgb(nt, 1.0, sp.outputs["Color"], sp2.outputs["Color"], "MULTIPLY")
    c = mix_rgb(nt, 1.0, c, vr.outputs["Color"], "MULTIPLY")
    c = mix_rgb(nt, 1.0, c, (1 / max(1e-3, base[1]) * 0.9 + 0.1,) * 3 + (1,), "MULTIPLY") if False else c
    lk(nt, c, b.inputs["Base Color"])
    rn = nn(nt, "ShaderNodeTexNoise", Scale=6.0, Detail=5.0, Roughness=0.6); lk(nt, co, rn.inputs["Vector"])
    lk(nt, ramp(nt, rn.outputs["Fac"], [(0.3, (rough - 0.07,) * 3 + (1,)), (0.75, (rough + 0.08,) * 3 + (1,))]).outputs["Color"], b.inputs["Roughness"])
    fn = nn(nt, "ShaderNodeTexNoise", Scale=900.0, Detail=2.0); lk(nt, co, fn.inputs["Vector"])
    lk(nt, bump(nt, fn.outputs["Fac"], 0.06, 0.0002), b.inputs["Normal"])
    return m


def mat_lacquer_v2(name, color, rough):
    """哑光烤漆柜门 v2：粗糙度大尺度起伏（擦拭方向的轻微光泽差）+ 橘皮 + 极轻明度差"""
    m, nt, b = new_mat(name)
    co = obj_coord(nt); base = srgb(color)
    t = nn(nt, "ShaderNodeTexNoise", Scale=2.0, Detail=3.0); lk(nt, co, t.inputs["Vector"])
    lk(nt, ramp(nt, t.outputs["Fac"], [(0.3, shade(base, 0.985)), (0.7, shade(base, 1.01))]).outputs["Color"], b.inputs["Base Color"])
    sw = nn(nt, "ShaderNodeTexWave", Scale=4.0, Distortion=3.0, Detail=2.0); sw.bands_direction = "X"; lk(nt, co, sw.inputs["Vector"])
    rn = nn(nt, "ShaderNodeTexNoise", Scale=9.0, Detail=4.0); lk(nt, co, rn.inputs["Vector"])
    rmix = math_n(nt, "ADD", math_n(nt, "MULTIPLY", sw.outputs["Fac"], 0.3), math_n(nt, "MULTIPLY", rn.outputs["Fac"], 0.7))
    lk(nt, ramp(nt, rmix, [(0.25, (rough - 0.09,) * 3 + (1,)), (0.75, (rough + 0.07,) * 3 + (1,))]).outputs["Color"], b.inputs["Roughness"])
    op = nn(nt, "ShaderNodeTexNoise", Scale=420.0, Detail=1.0); lk(nt, co, op.inputs["Vector"])
    lk(nt, bump(nt, op.outputs["Fac"], 0.06, 0.0003), b.inputs["Normal"])
    return m


def mat_wall_stucco(name, color, rough=0.9, normal=0.12):
    """乳胶漆墙 v2：Poly Haven white_stucco 的法线/粗糙度做微观肌理（按真实尺度 1m/张），底色用指定暖白"""
    m, nt, b = new_mat(name)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    d = ASSETS / "white_stucco"
    def tex(fn, cs):
        n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(str(d / fn), check_existing=True); n.image.colorspace_settings.name = cs
        n.projection = "BOX"; n.projection_blend = 0.3; lk(nt, tc.outputs["Object"], n.inputs["Vector"]); return n
    base = srgb(color)
    lo = nn(nt, "ShaderNodeTexNoise", Scale=0.8, Detail=3.0); lk(nt, tc.outputs["Object"], lo.inputs["Vector"])
    lk(nt, ramp(nt, lo.outputs["Fac"], [(0.3, shade(base, 0.975)), (0.7, shade(base, 1.015))]).outputs["Color"], b.inputs["Base Color"])
    r = tex("white_stucco_rough_2k.jpg", "Non-Color"); lk(nt, madd(nt, r.outputs["Color"], 0.3, rough - 0.15), b.inputs["Roughness"])
    nmap = tex("white_stucco_nor_gl_2k.jpg", "Non-Color")
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.space = "OBJECT" if False else "TANGENT"; nm.inputs["Strength"].default_value = normal
    # BOX 投影下切线空间不严格；改用置换图做凹凸（稳定）
    dsp = tex("white_stucco_disp_2k.jpg", "Non-Color")
    lk(nt, bump(nt, dsp.outputs["Color"], normal, 0.0008), b.inputs["Normal"])
    nt.nodes.remove(nmap); nt.nodes.remove(nm)
    return m


def mat_stoneware(name, color, rough=0.45):
    """无品牌陶瓷按压瓶：哑光釉 + 细小深色铁点 + 釉面微起伏"""
    m, nt, b = new_mat(name)
    co = obj_coord(nt); base = srgb(color)
    v = nn(nt, "ShaderNodeTexVoronoi", Scale=420.0, Randomness=1.0); lk(nt, co, v.inputs["Vector"])
    lk(nt, ramp(nt, v.outputs["Distance"], [(0.0, shade(base, 0.45)), (0.05, base), (1.0, base)]).outputs["Color"], b.inputs["Base Color"])
    b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = 0.15; b.inputs["Coat Roughness"].default_value = 0.25
    w = nn(nt, "ShaderNodeTexNoise", Scale=60.0, Detail=2.0); lk(nt, co, w.inputs["Vector"])
    lk(nt, bump(nt, w.outputs["Fac"], 0.08, 0.0004), b.inputs["Normal"])
    return m


# ---------------- 毛巾（三种折法） ----------------
def towel(name, kind, cx, cy, z0, W, D, t, mats, seed, yaw=0.0, layers=4, sag=0.0, bulge=1.0, fill=0.86, crease=1.0, fuzz=0.0, hem=0.0, jitter=1.0):
    """bulge：中部蓬起倍数；fill：布厚/层距（薄而实的毛巾 ≈0.8）；crease：折边圆角倍数（<1 折痕更利落）。
    hem：两侧包边卷边高度（米，>0 时侧边形成圆鼓的包边条并用包边材质，侧面不再像切开的薄片）；jitter：层间错位倍数。默认值 = v2 行为"""
    """kind：'tri' 三折叠放 / 'bi' 对折（更厚更塌）/ 'roll' 卷。mats=(布面, 包边)。UV：u=宽度方向米、v=沿布长方向米。
    返回 (obj, top_z)"""
    rnd = random.Random(seed); ph = [rnd.uniform(0, 6.28) for _ in range(8)]
    pts = []   # (d, h, s, layer)
    if kind in ("tri", "bi"):
        r = t * (0.62 if kind == "bi" else 0.5) * crease
        s = 0.0; prev = None
        for i in range(layers):
            h = t / 2 + i * t * (0.9 if kind == "bi" else 0.94)
            fwd = i % 2 == 0
            ds = [D * k / 24 for k in range(25)]
            if not fwd: ds = list(reversed(ds))
            if i == layers - 1:   # 顶层布端不到头（按行进方向截断）
                cut = D * (0.84 + 0.1 * rnd.random())
                ds = [d for d in ds if d <= cut] if fwd else [d for d in ds if d >= D - cut]
            if i > 0: ds = ds[1:]
            for d in ds:
                if prev: s += math.hypot(d - prev[0], h - prev[1])
                pts.append((d, h, s, i)); prev = (d, h)
            if i < layers - 1:
                dc = D if fwd else 0.0; h2 = t / 2 + (i + 1) * t * (0.9 if kind == "bi" else 0.94); rr = (h2 - h) / 2
                for k in range(1, 12):
                    a = math.pi * k / 12
                    d = dc + (1 if fwd else -1) * rr * 1.15 * crease * math.sin(a); hh = h + rr - rr * math.cos(a)
                    s += math.hypot(d - prev[0], hh - prev[1]); pts.append((d, hh, s, i + k / 12)); prev = (d, hh)
        top = z0 + t / 2 + (layers - 1) * t * (0.9 if kind == "bi" else 0.94) + t * 0.45
    else:   # roll：沿宽度方向卷起，截面为压扁的阿基米德螺线
        turns = 2.6; r0 = 0.012; Rr = r0 + t * turns
        n = 160; s = 0.0; prev = None
        for k in range(n + 1):
            th = 2 * math.pi * turns * k / n; rr = r0 + t * th / (2 * math.pi)
            d = D / 2 + rr * math.cos(th + ph[0]); hh = Rr * 0.86 + rr * math.sin(th + ph[0]) * 0.86
            if prev: s += math.hypot(d - prev[0], hh - prev[1])
            pts.append((d, hh, s, th / (2 * math.pi))); prev = (d, hh)
        top = z0 + 2 * Rr * 0.86 + t * 0.4
    # 去掉零长度相邻点（会产生退化面，加厚时在折弯处炸出尖刺）
    clean = [pts[0]]
    for q in pts[1:]:
        if math.hypot(q[0] - clean[-1][0], q[1] - clean[-1][1]) > 1e-4: clean.append(q)
    pts = clean
    L = pts[-1][2]
    nx = 48
    bm = bmesh.new(); grid = []
    uv_rows = []
    for (d, h, s, li) in pts:
        row = []; uvr = []
        for j in range(nx + 1):
            u = j / nx; x = (u - 0.5) * W
            xx, dd, hh = x, d, h
            if kind != "roll":
                xx += jitter * (0.003 * math.sin(li * 1.9 + ph[1]) + 0.0015 * math.sin(li * 3.3 + ph[2]))           # 层间错位
                hh += 0.0032 * bulge * (1 - (2 * u - 1) ** 2) * (0.5 + 0.5 * li / max(1, layers - 1)) * (0.7 + 0.6 * math.sin(li * 2.1 + ph[3]))   # 中部蓬起
                hh -= sag * (abs(2 * u - 1) ** 3) * (li / max(1, layers - 1))                              # 两侧塌落
                front = max(0.0, (d - D * 0.7) / (D * 0.3)) if d <= D else 1.0
                dd += front * (0.0032 * math.sin(2 * math.pi * u * (1.1 + 0.4 * rnd.random()) + ph[4]) - 0.004 * (2 * u - 1) ** 6)
                near = math.exp(-abs(D - d) / 0.03) if d <= D + t else 1.0
                hh += near * 0.0011 * math.sin(2 * math.pi * x / (0.028 + 0.01 * math.sin(li + ph[5])) + ph[6] + li) * (0.5 + 0.5 * math.sin(2 * math.pi * x / 0.13 + ph[7]))
                if li >= layers - 1.0:
                    hh += 0.0014 * math.sin(2 * math.pi * (u * 1.5 + d / D * 0.7) + ph[3]) + 0.0008 * math.sin(2 * math.pi * (u * 3.9 - d / D * 1.7) + ph[5])
                side = abs(2 * u - 1) ** 8
                xx += math.copysign(1, 2 * u - 1) * side * (0.004 * math.sin(2 * math.pi * s / 0.17 + ph[2]) - 0.0025)
                if hem > 0:   # 包边：外侧约 1.2cm 鼓起成圆条，最外缘向下收（布边卷进去）
                    e = max(0.0, (abs(2 * u - 1) - 0.92) / 0.08)
                    hh += hem * math.sin(math.pi * min(1.0, e * 1.15)) - hem * 0.6 * e ** 3
            else:
                dd += 0.002 * math.sin(2 * math.pi * u * 1.3 + ph[1]) * (li / turns)
                hh += 0.0015 * math.sin(2 * math.pi * u * 2.1 + ph[2])
                side = abs(2 * u - 1) ** 10
                dd += side * 0.003 * math.sin(s * 40)
            row.append(bm.verts.new((xx, dd, hh))); uvr.append((x, s))
        grid.append(row); uv_rows.append(uvr)
    uvl = bm.loops.layers.uv.new("UVMap")
    hem_len = 0.035
    for a in range(len(grid) - 1):
        for j in range(nx):
            f = bm.faces.new((grid[a][j], grid[a][j + 1], grid[a + 1][j + 1], grid[a + 1][j]))
            for lp, (ai, jj) in zip(f.loops, ((a, j), (a, j + 1), (a + 1, j + 1), (a + 1, j))):
                lp[uvl].uv = uv_rows[ai][jj]
            sm = uv_rows[a][0][1]
            uj = abs(2 * (j + 0.5) / nx - 1)
            f.material_index = 1 if (sm < hem_len or sm > L - hem_len or (hem > 0 and uj > 0.92)) else 0
    ca, sa = math.cos(yaw), math.sin(yaw)
    for v in bm.verts:
        x, d, h = v.co
        lx, ly = x, -(d - D / 2)
        v.co = Vector((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, z0 + h))
    o = mesh_obj(name, bm, None)
    o.data.materials.append(mats[0]); o.data.materials.append(mats[1])
    so = o.modifiers.new("thick", "SOLIDIFY"); so.thickness = t * fill; so.offset = 0.0; so.use_even_offset = False; so.thickness_clamp = 0.8   # 不用等厚（折弯处会爆尖刺），并限制偏移
    sd = o.modifiers.new("subd", "SUBSURF"); sd.levels = 1; sd.render_levels = TOWEL_SUBD
    for p in o.data.polygons: p.use_smooth = True
    if fuzz > 0:   # 毛圈绒面：短纤维（真实 Cycles 曲线，长约 2.5mm），密度按布面积
        area = sum(f.area for f in o.data.polygons) * 2
        ps = o.modifiers.new("terry_fuzz", "PARTICLE_SYSTEM").particle_system; st = ps.settings
        st.type = "HAIR"; st.count = int(min(9000, area * fuzz)); st.hair_length = 0.0026; st.emit_from = "FACE"; st.use_emit_random = True
        st.child_type = "INTERPOLATED"; st.child_percent = 6; st.rendered_child_count = 18; st.child_length = 1.0
        st.roughness_1 = 0.0012; st.roughness_1_size = 0.4; st.roughness_endpoint = 0.0008; st.roughness_2 = 0.0005
        st.use_advanced_hair = False   # 简单模式：长度 = hair_length（高级模式下长度由法向速度决定，会变成米级）
        st.root_radius = 1.0; st.radius_scale = 0.00018; st.tip_radius = 0.6; st.material = 1
        ps.seed = seed
        st.display_percentage = 10
    return o, top


def build(cfg):
    M = cfg["materials"]; Lc = cfg["light"]; Pp = cfg.get("props", {})
    paint = mat_wall_stucco("paint_wall", M["paint"]["color"], M["paint"]["roughness"], M["paint"].get("normal", 0.12))
    ceil_paint = mat_wall_stucco("paint_ceiling", M.get("ceiling", "#efede8"), 0.92, 0.06)
    wt = M["wallTile"]; ft = M["floorTile"]
    tile_back = mat_tiles_v2("tile_back", "xz", wt["size"], wt["grout"], wt["colors"], wt["groutColor"], wt["roughness"], offset=(-LW, 0.0), tilt=wt.get("tilt", 0.0012), rough_var=wt.get("roughVar", 0.12))
    tile_floor = mat_tiles_v2("tile_floor", "xy", ft["size"], ft["grout"], ft["colors"], ft["groutColor"], ft["roughness"], offset=(-LW, -BW), tilt=0.0008, rough_var=0.08)
    quartz = mat_quartz_v2("quartz", M["quartz"]["color"], M["quartz"]["roughness"], M["quartz"].get("vein", 0.07), M["quartz"].get("speckle", 0.8), M["quartz"].get("speckleScale", 700.0))
    lacq = mat_lacquer_v2("lacquer", M["lacquer"]["color"], M["lacquer"]["roughness"])
    plinth_m = mat_simple("plinth", "#3d3b38", 0.7)
    handle_m = mat_simple("handle", M.get("handle", "#2b2a28"), 0.32, 0.85)
    frame_m = mat_simple("window_frame_white", "#eeeeeb", 0.38)

    # ---- 房间壳体 ----
    box("wall_back", LW - 0.2, RW + 0.2, BW, BW + 0.2, FLOOR, CEIL, tile_back)
    y0, y1 = WIN_Y; z0, z1 = WIN_Z
    wl = box("wall_left", LW - 0.2, LW, FW, BW + 0.2, FLOOR, CEIL, paint)
    cut = box("wall_left_cut", LW - 0.3, LW + 0.1, y0, y1, z0, z1)
    md = wl.modifiers.new("window_hole", "BOOLEAN"); md.operation = "DIFFERENCE"; md.object = cut; md.solver = "EXACT"
    cut.hide_render = True; cut.hide_viewport = True
    box("wall_right", RW, RW + 0.2, FW, BW + 0.2, FLOOR, CEIL, paint)
    box("wall_front", LW - 0.2, RW + 0.2, FW - 0.2, FW, FLOOR, CEIL, paint)
    box("floor", LW - 0.2, RW + 0.2, FW - 0.2, BW + 0.2, FLOOR - 0.04, FLOOR, tile_floor)
    box("ceiling", LW - 0.2, RW + 0.2, FW - 0.2, BW + 0.2, CEIL, CEIL + 0.05, ceil_paint)
    sk = mat_simple("skirting", "#e6e2db", 0.5)
    box("skirt_left", LW, LW + 0.012, FW, -0.30, FLOOR, FLOOR + 0.08, sk, bevel=0.0015)
    box("skirt_right", RW - 0.012, RW, FW, -0.30, FLOOR, FLOOR + 0.08, sk, bevel=0.0015)

    # ---- 台面与下柜 ----
    cx0, cx1 = -1.2, 0.85
    box("counter", cx0, cx1, -0.30, BW, -0.03, 0.0, quartz, bevel=0.003, seg=4)
    box("base_carcass", cx0, cx1, -0.26, BW, FLOOR + 0.10, -0.03, lacq)
    box("base_plinth", cx0, cx1, -0.20, BW, FLOOR, FLOOR + 0.10, plinth_m)
    dz0, dz1 = FLOOR + 0.103, -0.033
    box("base_filler", cx0, cx0 + 0.04, -0.278, -0.26, dz0, dz1, lacq, bevel=0.0012)
    xs = cx0 + 0.043; w = (cx1 - 0.003 - xs - 3 * 0.003) / 4
    doors = []
    for k in range(4):
        a = xs + k * (w + 0.003); doors.append((a, a + w))
        box(f"base_door{k}", a, a + w, -0.278, -0.26, dz0, dz1, lacq, bevel=0.0015)
    def bar(name, x, z_top, length):
        box(name, x - 0.006, x + 0.006, -0.304, -0.292, z_top - length, z_top, handle_m, bevel=0.0045, seg=4)
        for zz in (z_top - 0.016, z_top - length + 0.016):
            box(name + "_post", x - 0.004, x + 0.004, -0.294, -0.278, zz - 0.004, zz + 0.004, handle_m, bevel=0.002)
    for k, (a, b) in enumerate(doors):
        bar(f"base_handle{k}", b - 0.035 if k % 2 == 0 else a + 0.035, dz1 - 0.04, 0.16)
    tx0, tx1 = 0.853, RW
    box("tall_plinth", tx0, tx1, -0.20, BW, FLOOR, FLOOR + 0.10, plinth_m)
    box("tall_carcass", tx0, tx1, -0.26, BW, FLOOR + 0.10, CEIL, lacq)
    box("tall_door_low", tx0 + 0.003, tx1 - 0.003, -0.278, -0.26, dz0, 0.70, lacq, bevel=0.0015)
    box("tall_door_up", tx0 + 0.003, tx1 - 0.003, -0.278, -0.26, 0.703, CEIL - 0.006, lacq, bevel=0.0015)
    bar("tall_handle_low", tx0 + 0.04, 0.66, 0.16); bar("tall_handle_up", tx0 + 0.04, 0.90, 0.16)

    # ---- 窗（同 v1） ----
    fx0, fx1 = -1.335, -1.275
    e2 = 0.002; zb = z0 + 0.015
    box("win_head", fx0, fx1, y0 - e2, y1 + e2, z1 - 0.05, z1 + e2, frame_m, bevel=0.001)
    box("win_sillframe", fx0, fx1, y0 - e2, y1 + e2, zb, zb + 0.05, frame_m, bevel=0.001)
    box("win_jamb_b", fx0, fx1, y1 - 0.05, y1 + e2, zb + 0.05, z1 - 0.05, frame_m, bevel=0.001)
    box("win_jamb_f", fx0, fx1, y0 - e2, y0 + 0.05, zb + 0.05, z1 - 0.05, frame_m, bevel=0.001)
    ym = (y0 + y1) / 2
    box("win_mullion", fx0, fx1, ym - 0.025, ym + 0.025, zb + 0.05, z1 - 0.05, frame_m, bevel=0.001)
    hd = Lc.get("mode") == "hdri"
    glass = mat_simple("clear_glass" if hd else "frosted_glass", (1, 1, 1), 0.0 if hd else 0.42, 0.0, **{"Transmission Weight": 1.0, "IOR": 1.5})
    glass_objs = []
    for nm, a, b in (("b", ym + 0.025, y1 - 0.05), ("f", y0 + 0.05, ym - 0.025)):
        s = 0.038; xa, xb = -1.322, -1.288
        box(f"sash_{nm}_t", xa, xb, a, b, z1 - 0.05 - s, z1 - 0.05, frame_m, bevel=0.001)
        box(f"sash_{nm}_b", xa, xb, a, b, zb + 0.05, zb + 0.05 + s, frame_m, bevel=0.001)
        box(f"sash_{nm}_l", xa, xb, a, a + s, zb + 0.05 + s, z1 - 0.05 - s, frame_m, bevel=0.001)
        box(f"sash_{nm}_r", xa, xb, b - s, b, zb + 0.05 + s, z1 - 0.05 - s, frame_m, bevel=0.001)
        g = box(f"glass_{nm}", -1.307, -1.303, a + s, b - s, zb + 0.05 + s, z1 - 0.05 - s, glass)
        ray_vis(g, camera=True, diffuse=False, glossy=hd, transmission=True, shadow=False, scatter=False); glass_objs.append(g)
    box("win_handle", -1.275, -1.255, ym - 0.06, ym - 0.045, 0.76, 0.86, frame_m, bevel=0.003)
    box("win_sill", -1.36, -1.18, y0 - 0.02, y1 + 0.02, z0 - 0.005, z0 + 0.02, quartz, bevel=0.002)
    if Lc.get("mode") == "hdri":
        daylight_hdri(Lc, y0, y1, z0, z1, glass_objs)
        return finish_props(cfg, Pp, M)
    em, nt, b = new_mat("window_daylight")
    nt.nodes.remove(b); out = nt.nodes["Material Output"]
    es = nt.nodes.new("ShaderNodeEmission"); col = kelvin(Lc["window"]["colorK"])
    tc = nt.nodes.new("ShaderNodeTexCoord"); sp = nt.nodes.new("ShaderNodeSeparateXYZ"); lk(nt, tc.outputs["Object"], sp.inputs[0])
    gz = nt.nodes.new("ShaderNodeMapRange"); gz.inputs["From Min"].default_value = z0; gz.inputs["From Max"].default_value = z1
    gz.inputs["To Min"].default_value = 1.0 - Lc["window"]["topBoost"] / 2; gz.inputs["To Max"].default_value = 1.0 + Lc["window"]["topBoost"] / 2
    lk(nt, sp.outputs[2], gz.inputs["Value"])
    mul = nt.nodes.new("ShaderNodeMath"); mul.operation = "MULTIPLY"; mul.inputs[1].default_value = Lc["window"]["strength"]
    lk(nt, gz.outputs[0], mul.inputs[0]); lk(nt, mul.outputs[0], es.inputs["Strength"])
    es.inputs["Color"].default_value = col + [1.0]
    lk(nt, es.outputs[0], out.inputs["Surface"])
    bm = bmesh.new()
    vs = [bm.verts.new(v) for v in ((-1.41, y0 - 0.3, z0 - 0.3), (-1.41, y1 + 0.3, z0 - 0.3), (-1.41, y1 + 0.3, z1 + 0.3), (-1.41, y0 - 0.3, z1 + 0.3))]
    bm.faces.new(vs); mesh_obj("window_emitter", bm, em)

    finish_props(cfg, Pp, M)
    w = bpy.data.worlds.new("world_outside"); w.use_nodes = True
    w.node_tree.nodes["Background"].inputs["Color"].default_value = kelvin(Lc["window"]["colorK"]) + [1.0]
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = Lc["window"]["strength"]
    bpy.context.scene.world = w


def finish_props(cfg, Pp, M):
    Lc = cfg["light"]
    O = M["oak"]
    oak = mat_img_pbr("oak_face", "white_oak_veneer", O.get("tileM", 0.6), tint=O.get("tint"), normal=0.35, rough_add=O.get("roughAdd", 0.05), ao=0.3, spec=0.45)
    oak_end = mat_end_grain("oak_end", O.get("endColor", "#a98a66"))
    F = Lc["fill"]
    ld = bpy.data.lights.new("FILL", "AREA"); ld.shape = "RECTANGLE"; ld.size, ld.size_y = F["size"]
    ld.energy = F["strength"]; ld.color = kelvin(F["colorK"]); ld.spread = math.radians(130)
    lo = bpy.data.objects.new("FILL", ld); link(lo); lo.location = (0.4, FW + 0.05, 0.75); lo.rotation_euler = (math.radians(90), 0, 0)
    lo.visible_camera = False; lo.visible_glossy = False

    # ---- 橡木层板：面纹沿长度 + 端面年轮 ----
    for k, z in enumerate((0.50, 0.85)):
        sh = box(f"shelf{k}", -1.04, -0.42, 0.08, BW, z, z + 0.038, None, bevel=0.0015)
        sh.data.materials.append(oak); sh.data.materials.append(oak_end)
        uv_planar_by_normal(sh, "x", end_mat_index=1)

    # ---- 道具 ----
    T = cfg.get("towels", {})
    def tm(nm, hexc):
        face = mat_img_pbr(f"terry_{nm}", "terry_cloth", 0.35, tint=hexc, normal=0.9, rough_add=0.15, ao=0.5, sheen=0.8, spec=0.3)
        hemm = mat_img_pbr(f"hem_{nm}", "waffle_pique_cotton", 0.22, tint=shade(srgb(hexc), 0.97), normal=0.5, rough_add=0.1, ao=0.3, sheen=0.4, spec=0.35)
        return (face, hemm)
    waffle = lambda nm, hexc: (mat_img_pbr(f"waffle_{nm}", "waffle_pique_cotton", 0.3, tint=hexc, normal=0.7, rough_add=0.12, ao=0.45, sheen=0.5, spec=0.3),) * 2
    thin = cfg.get("towelStyle") == "thin"   # v3：真实厚度（每层 6–7mm、更多折层、利落折痕、轻微塌陷），避免“软垫”感
    TT = (lambda t, layers: (t * 0.68, layers + 2)) if thin else (lambda t, layers: (t, layers))
    TK = dict(bulge=0.6, fill=0.97, crease=1.0, fuzz=cfg.get("towelFuzz", 0.0)) if thin else {}
    if Pp.get("towelsCounter", True):   # 台面：两条三折（燕麦色在下、白色在上），上面一条稍错开
        a_, l_ = TT(0.0135, 4); o1, t1 = towel("towel_c0", "tri", -0.5, 0.10, 0.0, 0.31, 0.205, a_, tm("oat", "#d9cfbf"), 11, yaw=math.radians(1.5), layers=l_, sag=0.004, **TK)
        a_, l_ = TT(0.0125, 4); o2, t2 = towel("towel_c1", "tri", -0.505, 0.103, t1 - (0.002 if thin else 0.004), 0.30, 0.2, a_, tm("white", "#f0ede7"), 23, yaw=math.radians(-2.2), layers=l_, sag=0.005, **TK)
    if Pp.get("towelsShelf", True):     # 下层板：灰色对折（更塌）+ 一条卷起的华夫格小方巾
        a_, l_ = TT(0.016, 3); o3, t3 = towel("towel_s0", "bi", -0.83, 0.205, 0.538, 0.34, 0.2, a_, tm("grey", "#c9c4bc"), 37, yaw=math.radians(-1.0), layers=l_, sag=0.006, **TK)
        a_, l_ = TT(0.015, 3); o4, t4 = towel("towel_s1", "bi", -0.828, 0.203, t3 - (0.002 if thin else 0.005), 0.33, 0.195, a_, tm("white2", "#ece8e1"), 41, yaw=math.radians(1.8), layers=l_, sag=0.007, **TK)
        towel("towel_roll0", "roll", -0.56, 0.2, 0.538, 0.24, 0.0, 0.0055, waffle("sage", "#b7beac"), 53, yaw=math.radians(90 + 4))
    if Pp.get("basket", True):
        root, ms = import_gltf_asset("wicker_basket_02", (0.47, 0.10, 0.0), rot_z=math.radians(cfg.get("basketYaw", 12)))
        if Pp.get("basketTowel", True):   # 篮里一条卷起的毛巾（露出上沿）
            towel("towel_basket", "roll", 0.46, 0.10, 0.07, 0.17, 0.0, 0.0075, tm("oat2", "#ddd5c8"), 61, yaw=math.radians(20))
    if Pp.get("dispenser", True):         # 无品牌陶瓷按压瓶（替代 v1 棕色玻璃瓶）
        sw = mat_stoneware("stoneware", "#d9d3c9", 0.42)
        steel = mat_simple("pump_steel", "#b9b8b4", 0.28, 1.0)
        bx, by = -0.76, 0.22
        lathe("dispenser", [(0.0, 0.0), (0.033, 0.0), (0.036, 0.003), (0.037, 0.012), (0.037, 0.11), (0.035, 0.128), (0.026, 0.142), (0.016, 0.148), (0.0155, 0.156), (0.0, 0.156)], sw, (bx, by, 0.0), 72)
        lathe("pump_collar", [(0.0, 0.0), (0.0175, 0.0), (0.0178, 0.002), (0.0178, 0.012), (0.012, 0.0135), (0.0, 0.0135)], steel, (bx, by, 0.154), 48)
        lathe("pump_stem", [(0.0, 0.0), (0.0045, 0.0), (0.0045, 0.022), (0.0, 0.022)], steel, (bx, by, 0.166), 24)
        hd = box("pump_head", bx - 0.013, bx + 0.013, by - 0.011, by + 0.011, 0.186, 0.204, steel, bevel=0.005, seg=4)
        box("pump_nozzle", bx - 0.004, bx + 0.004, by - 0.044, by - 0.011, 0.193, 0.2, steel, bevel=0.0025, seg=3)
    if Pp.get("plant", True):             # 扫描芦荟盆栽（真实植物扫描，非程序化）
        import_gltf_asset("potted_plant_04", (-0.92, 0.2, 0.888), rot_z=math.radians(30))
    if Pp.get("vase", False):
        import_gltf_asset("ceramic_vase_02", (-0.6, 0.2, 0.888), rot_z=0.0)



def daylight_hdri(Lc, y0, y1, z0, z1, glass_objs):
    """真实日光：Poly Haven CC0 HDRI（窗外天空与楼宇）+ 太阳灯 + 窗洞光门户（降低噪点）。窗玻璃透明，对阴影光线不可见，使太阳与天光直接进入室内"""
    H = Lc["hdri"]
    w = bpy.data.worlds.new("world_hdri"); w.use_nodes = True; nt = w.node_tree
    bg = nt.nodes["Background"]; env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(ASSETS / H["asset"] / H["file"]), check_existing=True)
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, math.radians(H.get("rotZ", 0)))
    lk(nt, tc.outputs["Generated"], mp.inputs["Vector"]); lk(nt, mp.outputs["Vector"], env.inputs["Vector"]); lk(nt, env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = H.get("strength", 1.0)
    bpy.context.scene.world = w
    S = Lc.get("sun")
    if S:
        sd = bpy.data.lights.new("SUN", "SUN"); sd.energy = S["strength"]; sd.angle = math.radians(S.get("angle", 1.0)); sd.color = kelvin(S.get("colorK", 5600))
        so = bpy.data.objects.new("SUN", sd); link(so)
        el, az = math.radians(S["elevation"]), math.radians(S["azimuth"])   # azimuth：0 = 光从 −X（窗外）射入，正值偏向相机一侧
        d = Vector((math.cos(el) * math.cos(az), -math.cos(el) * math.sin(az), -math.sin(el)))   # 光线前进方向
        so.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    # 光门户：覆盖窗洞，室内一侧
    pd = bpy.data.lights.new("PORTAL", "AREA"); pd.shape = "RECTANGLE"; pd.size = (y1 - y0); pd.size_y = (z1 - z0)
    pd.cycles.is_portal = True
    po = bpy.data.objects.new("PORTAL", pd); link(po); po.location = (LW - 0.19, (y0 + y1) / 2, (z0 + z1) / 2)
    po.rotation_euler = (0, math.radians(90), 0)   # 面向 +X（室内）
