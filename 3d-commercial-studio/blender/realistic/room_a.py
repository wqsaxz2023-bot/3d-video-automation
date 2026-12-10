"""A 现代洗衣区 / 卫生间干区 · realistic-v1（Blender 坐标：X 右，Y 向后墙，Z 上；台面上表面 z=0，产品底面中心在原点）

布局与旧版 room-a@1 同一概念（台面 + 下柜 + 后墙竖砖 + 左侧磨砂窗 + 左侧层板 + 右侧衣篮），按真实家装尺寸重做：
- 台面 30mm 石英、3mm 倒角、前沿出挑 20mm；下柜门 18mm、门缝 3mm、踢脚内缩；右侧到顶高柜收口
- 后墙 300×600 竖向通缝砖（2mm 缝）到顶；左墙乳胶漆，200mm 墙厚窗洞、白色铝窗框 + 中梃 + 磨砂玻璃、石材窗台
- 毛巾：折叠层 + 圆滚折边 + 层间错位 + 前沿起伏与折痕褶皱 + 毛圈材质；衣篮：真实经纬编织几何
- 不放植物（用户 10-19：植物无法写实则减少）
"""
import bpy, bmesh, math, random
from mathutils import Vector
from lib import (box, lathe, link, mesh_obj, ray_vis, srgb, kelvin, new_mat, nn, lk, obj_coord, ramp,
                 mat_tiles, mat_quartz, mat_paint, mat_lacquer, mat_oak, mat_terry, mat_rattan, mat_simple)

FLOOR, CEIL = -0.86, 1.64
LW, RW, BW, FW = -1.2, 1.45, 0.32, -4.2          # 左/右/后/前墙内表面
WIN_Y, WIN_Z = (-0.65, 0.15), (0.22, 1.42)        # 左墙窗洞（Blender y、z）


def folded_towel(name, cx, cy, z0, W, D, layers, t, mat, seed, yaw=0.0):
    """折叠毛巾：一条布沿深度来回折 layers 层，折边为半圆滚边（正面 -Y 是主折边）。再加厚度、细分、错位与褶皱。"""
    rnd = random.Random(seed)
    pts = []  # (d, h, layer, bend_weight) ；d=0 后沿，d=D 前沿
    r = t * 0.5
    nstraight = 22
    for i in range(layers):
        h = t / 2 + i * t * 0.96
        fwd = i % 2 == 0
        d_end = D * (0.86 if i == layers - 1 else 1.0)
        ds = [D * k / nstraight for k in range(nstraight + 1)]
        if i == layers - 1: ds = [d for d in ds if d <= d_end] + [d_end]
        if not fwd: ds = list(reversed(ds))
        if i > 0: ds = ds[1:]
        for d in ds: pts.append((d, h, i, 0.0))
        if i < layers - 1:   # 折弯：前沿（偶数层后）向 +d 外凸，后沿向 -d 外凸
            dc = D if fwd else 0.0
            for k in range(1, 10):
                a = math.pi * k / 10
                pts.append((dc + (1 if fwd else -1) * r * math.sin(a), h + r - r * math.cos(a), i + k / 10, 1.0))
    nx = 44
    ph = [rnd.uniform(0, 6.28) for _ in range(6)]
    bm = bmesh.new(); grid = []
    for (d, h, li, bw) in pts:
        row = []
        lay = li / max(1, layers - 1)
        for j in range(nx + 1):
            u = j / nx; x = (u - 0.5) * W
            xx, dd, hh = x, d, h
            # 层间错位（布料不会完美对齐）
            xx += 0.0025 * math.sin(li * 1.7 + ph[0]) + 0.0012 * math.sin(li * 3.1 + ph[1])
            # 中间略鼓（毛圈蓬松），上层更明显；每层鼓起位置不同
            hh += 0.0028 * (1 - (2 * u - 1) ** 2) * (0.5 + 0.5 * lay) * (0.8 + 0.4 * math.sin(li * 2.3 + ph[1]))
            # 顶层表面缓和起伏（布面不是平板）
            if li >= layers - 1.0:
                hh += 0.0012 * math.sin(2 * math.pi * (u * 1.7 + d / D * 0.8) + ph[3]) + 0.0007 * math.sin(2 * math.pi * (u * 4.3 - d / D * 1.9) + ph[5])
            # 两侧包边波浪（布边不齐）
            side = abs(2 * u - 1) ** 8
            xx += math.copysign(1, 2 * u - 1) * side * (0.003 * math.sin(2 * math.pi * d / D * 1.6 + li + ph[2]) - 0.002)
            hh += side * 0.0015 * math.sin(2 * math.pi * d / D * 2.2 + li * 1.4)
            # 前折边起伏：沿宽度的缓波 + 两端微收
            front = max(0.0, (d - D * 0.75) / (D * 0.25)) if d <= D else 1.0
            dd += front * (0.0028 * math.sin(2 * math.pi * u * 1.3 + ph[2]) + 0.0012 * math.sin(2 * math.pi * u * 3.7 + ph[3]) - 0.003 * (2 * u - 1) ** 6)
            # 折边附近的细褶：靠近折弯处沿宽度的小波纹，向内衰减
            near = math.exp(-abs(D - d) / 0.025) if d <= D + r else 1.0
            hh += near * 0.0009 * math.sin(2 * math.pi * x / 0.031 + ph[4] + li) * (0.6 + 0.4 * math.sin(2 * math.pi * x / 0.11 + ph[5]))
            # 顶层前沿轻微下垂
            if li >= layers - 1.0: hh -= 0.0018 * (d / D) ** 2
            row.append(bm.verts.new((xx, dd, hh)))
        grid.append(row)
    for a in range(len(grid) - 1):
        for j in range(nx):
            bm.faces.new((grid[a][j], grid[a][j + 1], grid[a + 1][j + 1], grid[a + 1][j]))
    # 变换到世界：宽度 X，深度 d → -Y（d=D 为前沿朝相机）
    cy0 = cy + D / 2; ca, sa = math.cos(yaw), math.sin(yaw)
    for v in bm.verts:
        x, d, h = v.co
        lx, ly = x, -(d - D / 2)
        v.co = Vector((cx + lx * ca - ly * sa, cy + lx * sa + ly * ca, z0 + h))
    o = mesh_obj(name, bm, mat)
    so = o.modifiers.new("thick", "SOLIDIFY"); so.thickness = t * 0.86; so.offset = 0.0; so.use_even_offset = True
    sd = o.modifiers.new("subd", "SUBSURF"); sd.levels = 1; sd.render_levels = 2
    for p in o.data.polygons: p.use_smooth = True
    top = z0 + t / 2 + (layers - 1) * t * 0.96 + t * 0.43 + 0.002
    return o, top


def towel_stack(prefix, cx, cy, z0, specs, seed):
    """specs: [(W, D, layers, t, mat), ...] 自下而上"""
    rnd = random.Random(seed); z = z0; objs = []
    for k, (W, D, L, t, m) in enumerate(specs):
        o, top = folded_towel(f"{prefix}_{k}", cx + rnd.uniform(-0.006, 0.006), cy + rnd.uniform(-0.005, 0.005), z, W, D, L, t, m, seed * 10 + k, yaw=math.radians(rnd.uniform(-1.6, 1.6)))
        objs.append(o); z = top - 0.0015   # 上一条压在下一条上，轻微压缩
    return objs, z


def tube(bm, path, rad_v, rad_h, closed, segs=8):
    """沿路径的椭圆截面管：rad_v 竖向半径、rad_h 水平半径（路径大致水平时有效）"""
    n = len(path); rings = []
    for i, p in enumerate(path):
        q0 = path[(i - 1) % n] if closed or i > 0 else path[i]
        q1 = path[(i + 1) % n] if closed or i < n - 1 else path[i]
        tng = (Vector(q1) - Vector(q0)).normalized()
        up = Vector((0, 0, 1))
        side = tng.cross(up)
        if side.length < 1e-6: side = Vector((1, 0, 0))
        side.normalize(); up2 = side.cross(tng).normalized()
        ring = []
        for s in range(segs):
            a = 2 * math.pi * s / segs
            ring.append(bm.verts.new(Vector(p) + side * (rad_h * math.cos(a)) + up2 * (rad_v * math.sin(a))))
        rings.append(ring)
    m = n if closed else n - 1
    for i in range(m):
        A, B = rings[i], rings[(i + 1) % n]
        for s in range(segs):
            bm.faces.new((A[s], A[(s + 1) % segs], B[(s + 1) % segs], B[s]))


def woven_basket(cx, cy, z0, R0, R1, H, mat_fn):
    """经纬编织篮：N 根竖向经条 + 逐行纬条（在经条内外交替穿插）+ 双股绞绳口沿 + 底板"""
    N = 28; objs = []
    Rz = lambda z: R0 + (R1 - R0) * (z - z0) / H
    bm = bmesh.new()
    for k in range(N):
        a = 2 * math.pi * k / N
        path = [(cx + Rz(z) * math.cos(a), cy + Rz(z) * math.sin(a), z) for z in [z0 + 0.008 + (H - 0.012) * s / 12 for s in range(13)]]
        tube(bm, path, 0.0022, 0.0022, False, 6)
    o = mesh_obj("basket_stakes", bm, mat_fn(0)); o["rand"] = 0; objs.append(o)
    pitch = 0.0066; rows = int((H - 0.03) / pitch)
    for rI in range(rows):
        z = z0 + 0.016 + rI * pitch
        bm = bmesh.new(); M = N * 6
        path = []
        for s in range(M):
            th = 2 * math.pi * s / M
            rr = Rz(z) + 0.0030 * math.cos(N * th / 2 + rI * math.pi) + 0.0004 * math.sin(th * 3 + rI)
            path.append((cx + rr * math.cos(th), cy + rr * math.sin(th), z + 0.0004 * math.sin(th * 5 + rI * 1.3)))
        tube(bm, path, 0.0031, 0.0016, True, 8)
        o = mesh_obj(f"basket_row{rI:02d}", bm, None); objs.append(o)
    # 口沿：两股绞绳
    zt = z0 + H - 0.008
    for st in range(2):
        bm = bmesh.new(); M = 360; path = []
        for s in range(M):
            th = 2 * math.pi * s / M; tw = th * 42 + st * math.pi
            rr = Rz(zt) + 0.0042 * math.cos(tw)
            path.append((cx + rr * math.cos(th), cy + rr * math.sin(th), zt + 0.0042 * math.sin(tw)))
        tube(bm, path, 0.0036, 0.0036, True, 8)
        objs.append(mesh_obj(f"basket_rim{st}", bm, None))
    bm = bmesh.new(); bmesh.ops.create_cone(bm, cap_ends=True, segments=64, radius1=R0 - 0.002, radius2=R0 - 0.002, depth=0.008)
    for v in bm.verts: v.co += Vector((cx, cy, z0 + 0.004))
    objs.append(mesh_obj("basket_base", bm, None))
    for i, o in enumerate(objs):
        m = mat_fn(i)
        o.data.materials.clear(); o.data.materials.append(m)
        for p in o.data.polygons: p.use_smooth = True
    return objs


def build(cfg):
    M = cfg["materials"]; Lc = cfg["light"]; Pp = cfg.get("props", {})
    paint = mat_paint("paint_wall", M["paint"]["color"], M["paint"]["roughness"])
    ceil_paint = mat_paint("paint_ceiling", "#f2f1ee", 0.92, 0.06)
    wt = M["wallTile"]; ft = M["floorTile"]
    tile_back = mat_tiles("tile_back", "xz", wt["size"], wt["grout"], wt["colors"], wt["groutColor"], wt["roughness"], offset=(-LW, 0.0))
    tile_floor = mat_tiles("tile_floor", "xy", ft["size"], ft["grout"], ft["colors"], ft["groutColor"], ft["roughness"], offset=(-LW, -BW))
    quartz = mat_quartz("quartz", M["quartz"]["color"], M["quartz"]["roughness"])
    lacq = mat_lacquer("lacquer", M["lacquer"]["color"], M["lacquer"]["roughness"])
    plinth_m = mat_simple("plinth", "#4a4845", 0.7)
    oak = mat_oak("oak", M["oak"]["light"], M["oak"]["dark"], M["oak"]["roughness"])
    handle_m = mat_simple("handle_black", "#1a1a1a", 0.38, 0.6)
    frame_m = mat_simple("window_frame_white", "#eeeeeb", 0.38)

    # ---- 房间壳体（全封闭，保证间接光真实） ----
    box("wall_back", LW - 0.2, RW + 0.2, BW, BW + 0.2, FLOOR, CEIL, tile_back)
    y0, y1 = WIN_Y; z0, z1 = WIN_Z
    # 左墙：整块墙体布尔开窗洞（不用拼接盒子，避免共面面片的黑色伪影）
    wl = box("wall_left", LW - 0.2, LW, FW, BW + 0.2, FLOOR, CEIL, paint)
    cut = box("wall_left_cut", LW - 0.3, LW + 0.1, y0, y1, z0, z1)
    md = wl.modifiers.new("window_hole", "BOOLEAN"); md.operation = "DIFFERENCE"; md.object = cut; md.solver = "EXACT"
    cut.hide_render = True; cut.hide_viewport = True
    box("wall_right", RW, RW + 0.2, FW, BW + 0.2, FLOOR, CEIL, paint)
    box("wall_front", LW - 0.2, RW + 0.2, FW - 0.2, FW, FLOOR, CEIL, paint)
    box("floor", LW - 0.2, RW + 0.2, FW - 0.2, BW + 0.2, FLOOR - 0.04, FLOOR, tile_floor)
    box("ceiling", LW - 0.2, RW + 0.2, FW - 0.2, BW + 0.2, CEIL, CEIL + 0.05, ceil_paint)
    # 踢脚线（左右墙、前墙）
    sk = mat_simple("skirting", "#e9e7e2", 0.55)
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
        x = b - 0.035 if k % 2 == 0 else a + 0.035
        bar(f"base_handle{k}", x, dz1 - 0.04, 0.16)
    # 右侧到顶高柜
    tx0, tx1 = 0.853, RW
    box("tall_plinth", tx0, tx1, -0.20, BW, FLOOR, FLOOR + 0.10, plinth_m)
    box("tall_carcass", tx0, tx1, -0.26, BW, FLOOR + 0.10, CEIL, lacq)
    box("tall_door_low", tx0 + 0.003, tx1 - 0.003, -0.278, -0.26, dz0, 0.70, lacq, bevel=0.0015)
    box("tall_door_up", tx0 + 0.003, tx1 - 0.003, -0.278, -0.26, 0.703, CEIL - 0.006, lacq, bevel=0.0015)
    bar("tall_handle_low", tx0 + 0.04, 0.66, 0.16); bar("tall_handle_up", tx0 + 0.04, 0.90, 0.16)

    # ---- 窗：铝框 + 中梃 + 扇框 + 磨砂玻璃 + 石材窗台 + 窗外漫射发光面 ----
    fx0, fx1 = -1.335, -1.275
    e2 = 0.002; zb = z0 + 0.015   # 外框嵌入墙洞 2mm、坐在窗台石上（嵌入 5mm），避免共面面片
    box("win_head", fx0, fx1, y0 - e2, y1 + e2, z1 - 0.05, z1 + e2, frame_m, bevel=0.001)
    box("win_sillframe", fx0, fx1, y0 - e2, y1 + e2, zb, zb + 0.05, frame_m, bevel=0.001)
    box("win_jamb_b", fx0, fx1, y1 - 0.05, y1 + e2, zb + 0.05, z1 - 0.05, frame_m, bevel=0.001)   # 竖框只在上下框之间，转角不重叠（重叠的共面面会出黑块）
    box("win_jamb_f", fx0, fx1, y0 - e2, y0 + 0.05, zb + 0.05, z1 - 0.05, frame_m, bevel=0.001)
    ym = (y0 + y1) / 2
    box("win_mullion", fx0, fx1, ym - 0.025, ym + 0.025, zb + 0.05, z1 - 0.05, frame_m, bevel=0.001)
    glass = mat_simple("frosted_glass", (1, 1, 1), 0.42, 0.0, **{"Transmission Weight": 1.0, "IOR": 1.5})
    for nm, a, b in (("b", ym + 0.025, y1 - 0.05), ("f", y0 + 0.05, ym - 0.025)):
        s = 0.038; xa, xb = -1.322, -1.288
        box(f"sash_{nm}_t", xa, xb, a, b, z1 - 0.05 - s, z1 - 0.05, frame_m, bevel=0.001)
        box(f"sash_{nm}_b", xa, xb, a, b, zb + 0.05, zb + 0.05 + s, frame_m, bevel=0.001)
        box(f"sash_{nm}_l", xa, xb, a, a + s, zb + 0.05 + s, z1 - 0.05 - s, frame_m, bevel=0.001)
        box(f"sash_{nm}_r", xa, xb, b - s, b, zb + 0.05 + s, z1 - 0.05 - s, frame_m, bevel=0.001)
        g = box(f"glass_{nm}", -1.307, -1.303, a + s, b - s, zb + 0.05 + s, z1 - 0.05 - s, glass)
        ray_vis(g, camera=True, diffuse=False, glossy=False, transmission=True, shadow=False, scatter=False)
    box("win_handle", -1.275, -1.255, ym - 0.06, ym - 0.045, 0.76, 0.86, frame_m, bevel=0.003)
    box("win_sill", -1.36, -1.18, y0 - 0.02, y1 + 0.02, z0 - 0.005, z0 + 0.02, quartz, bevel=0.002)   # 窗台石：嵌入墙洞两侧，顶面高出洞口 2cm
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
    bm.faces.new(vs)
    e = mesh_obj("window_emitter", bm, em)   # 顶点顺序使法线朝 +X（室内）

    # ---- 补光：相机身后门洞方向的大面积弱暖光 ----
    F = Lc["fill"]
    ld = bpy.data.lights.new("FILL", "AREA"); ld.shape = "RECTANGLE"; ld.size, ld.size_y = F["size"]
    ld.energy = F["strength"]; ld.color = kelvin(F["colorK"]); ld.spread = math.radians(130)
    lo = bpy.data.objects.new("FILL", ld); link(lo); lo.location = (0.4, FW + 0.05, 0.75); lo.rotation_euler = (math.radians(90), 0, 0)
    lo.visible_camera = False; lo.visible_glossy = False   # 只补漫射光，不在机身上留下矩形反光

    # ---- 层板 ----
    for k, z in enumerate((0.50, 0.85)):
        box(f"shelf{k}", -1.02, -0.42, 0.10, BW, z, z + 0.035, oak, bevel=0.0015)

    # ---- 道具 ----
    rnd_cols = {"white": "#f1eee8", "oat": "#ddd3c4", "sage": "#b9c2b0", "grey": "#cfcac3"}
    tm = {k: mat_terry(f"terry_{k}", c, seed=i * 3.1) for i, (k, c) in enumerate(rnd_cols.items())}
    if Pp.get("towelsShelf", True):
        towel_stack("towel_shelf", -0.74, 0.205, 0.535, [(0.33, 0.19, 4, 0.0125, tm["grey"]), (0.32, 0.185, 4, 0.0125, tm["white"])], 3)
    if Pp.get("towelsCounter", True):
        towel_stack("towel_counter", -0.64, 0.10, 0.0, [(0.31, 0.20, 4, 0.0125, tm["oat"]), (0.30, 0.195, 4, 0.0125, tm["sage"])], 7)
    if Pp.get("basket", True):
        rm = [mat_rattan(f"rattan_{k}", k) for k in range(5)]
        woven_basket(0.56, 0.06, 0.0, 0.118, 0.13, 0.19, lambda i: rm[i % 5])
    if Pp.get("bottle", True):
        amber = mat_simple("amber_glass", "#8a4a12", 0.06, 0.0, **{"Transmission Weight": 1.0, "IOR": 1.5})
        prof = [(0.0, 0.0), (0.033, 0.0), (0.036, 0.004), (0.036, 0.15), (0.033, 0.165), (0.016, 0.185), (0.012, 0.19), (0.012, 0.212), (0.0, 0.212)]
        bo = lathe("bottle", prof, amber, (-0.97, 0.20, 0.0), 64)
        so = bo.modifiers.new("wall", "SOLIDIFY"); so.thickness = 0.0025; so.offset = -1.0
        cork = mat_oak("cork_wood", "#b8956a", "#9b7650", 0.6, axis="x")
        lathe("bottle_cap", [(0.0, 0.0), (0.0135, 0.0), (0.0135, 0.022), (0.0125, 0.024), (0.0, 0.024)], cork, (-0.97, 0.20, 0.205), 48)
    if Pp.get("jar", True):
        cer = mat_simple("ceramic_white", "#ece9e3", 0.32, 0.0, **{"Coat Weight": 0.3, "Coat Roughness": 0.15})
        lathe("jar", [(0.0, 0.0), (0.046, 0.0), (0.05, 0.004), (0.052, 0.06), (0.05, 0.11), (0.046, 0.118), (0.0, 0.118)], cer, (-0.56, 0.22, 0.885), 64)
        lid = mat_oak("jar_lid_oak", "#c9a57a", "#a47b52", 0.55, axis="x")
        lathe("jar_lid", [(0.0, 0.0), (0.047, 0.0), (0.047, 0.012), (0.044, 0.016), (0.0, 0.016)], lid, (-0.56, 0.22, 1.003), 64)

    w = bpy.data.worlds.new("world_black"); w.use_nodes = True
    # 室外（只可能经缝隙看到）= 与窗外漫射光同色同亮，避免黑缝
    w.node_tree.nodes["Background"].inputs["Color"].default_value = kelvin(Lc["window"]["colorK"]) + [1.0]
    w.node_tree.nodes["Background"].inputs["Strength"].default_value = Lc["window"]["strength"]
    bpy.context.scene.world = w
