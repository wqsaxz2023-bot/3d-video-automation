# 复制自 $HOME/Documents/ClaudeCodeProjects/波轮洗衣机0.7kg_Blender广告/blender/garments.py（2026-10-18，未修改；SHA256 前16位 e3b1d6c72abce341）。与 0.7kg 演示视频同一套内裤网格与针织面料。
"""柔软衣物（内裤、袜子）：高分辨率网格 + 针织面料材质 + 软布料参数。
供 add_cloth.py（洗衣机场景）与 cloth_lab.py（单独看衣物质感）共用。
只做内裤、袜子（用户 2026-10-16：不要文胸等带海绵的衣物）。衣物为通用款式，不代表具体面料或品牌。
"""
import bpy, bmesh, math
from mathutils import Vector, Matrix


def srgb(h):
    h = h.lstrip("#"); c = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [(v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4) for v in c] + [1.0]


RES = {"brief_n": 96, "brief_r": 28, "sock_s": 24, "sock_k": 16}


def brief(bm, M, N=None, R=None):
    """内裤：腰口椭圆筒（上部 3 行为松紧腰带）→ 下半部收窄为前后片 → 裆部连接，留出两个腿口。
    返回每个面的材质序号列表（0 = 面料，1 = 腰带/滚边）。尺寸约：腰平铺宽 28cm、前片高 20cm。"""
    N = N or RES["brief_n"]; R = R or RES["brief_r"]
    rx, rz, H = 0.12, 0.007, 0.13   # 平铺的内裤：前后片相距约 1.4cm，轮廓（腰带、腿口）一眼可认
    rows = []
    for j in range(R + 1):
        a = j / R
        s = 1 - 0.30 * a * a
        y = -H * a
        rows.append([bm.verts.new(M @ Vector((rx * s * math.cos(2 * math.pi * i / N), y, rz * s * math.sin(2 * math.pi * i / N)))) for i in range(N)])
    def ang(i): return 2 * math.pi * (i + 0.5) / N
    def dist(th, c): return abs((th - c + math.pi) % (2 * math.pi) - math.pi)
    def keep(j, i):
        if j < R * 0.45: return True
        x = (j - R * 0.45) / (R * 0.55)
        wf = math.pi / 2.1 + (0.32 - math.pi / 2.1) * x ** 0.8     # 前片收窄到裆宽
        wb = math.pi / 2.1 + (0.46 - math.pi / 2.1) * x ** 0.9     # 后片略宽
        th = ang(i)
        return dist(th, math.pi / 2) < wf or dist(th, -math.pi / 2) < wb
    mats = []
    for j in range(R):
        for i in range(N):
            if keep(j, i):
                bm.faces.new([rows[j][i], rows[j][(i + 1) % N], rows[j + 1][(i + 1) % N], rows[j + 1][i]])
                mats.append(1 if j < 3 else 0)
    # 裆部：底行前片列 ↔ 对称的后片列，向下弯过去
    cols = [i for i in range(N + 1) if dist(2 * math.pi * i / N, math.pi / 2) <= 0.32 + 1e-6]
    cols = [i % N for i in cols]
    K = 10; prev = [rows[R][i] for i in cols]; back = [rows[R][(N - i) % N] for i in cols]
    down = M.to_3x3() @ Vector((0, -1, 0))
    for k in range(1, K):
        a = k / K
        cur = [bm.verts.new(rows[R][i].co.lerp(rows[R][(N - i) % N].co, a) + down * 0.02 * math.sin(math.pi * a)) for i in cols]
        for c in range(len(cols) - 1):
            bm.faces.new([prev[c], prev[c + 1], cur[c + 1], cur[c]]); mats.append(0)
        prev = cur
    for c in range(len(cols) - 1):
        bm.faces.new([prev[c], prev[c + 1], back[c + 1], back[c]]); mats.append(0)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    return mats


def sock(bm, M, S=None):
    """袜子：袜口罗纹（材质 1）+ 袜筒 + 脚跟弯 + 脚掌，脚尖收口。平放时偏扁。"""
    S = S or RES["sock_s"]; K = RES["sock_k"]
    pts = []
    for k in range(K): pts.append((Vector((0, -0.07 * k / (K - 1), 0)), Vector((0, -1, 0))))   # 短袜：袜筒 7cm
    KH = max(4, K // 2)
    for k in range(1, KH + 1):
        a = math.pi / 2 * k / KH; c = Vector((0, -0.07, 0.025))
        pts.append((c + Vector((0, -0.025 * math.sin(a), -0.025 * math.cos(a))), Vector((0, -math.cos(a), math.sin(a)))))
    for k in range(1, K): pts.append((Vector((0, -0.095, 0.025 + 0.09 * k / (K - 1))), Vector((0, 0, 1))))   # 脚掌 9cm
    rings = []
    for n_, (c, d) in enumerate(pts):
        t = 1.0 if n_ < len(pts) - 5 else (len(pts) - n_) / 5.5
        side = Vector((1, 0, 0)); up = d.cross(side).normalized()
        rings.append([bm.verts.new(M @ (c + side * 0.0375 * t * math.cos(2 * math.pi * s / S) + up * 0.006 * t * math.sin(2 * math.pi * s / S))) for s in range(S)])   # 平放的袜子：宽约 7.5cm
    mats = []
    for r, (a, b) in enumerate(zip(rings, rings[1:])):
        for s in range(S):
            bm.faces.new([a[s], a[(s + 1) % S], b[(s + 1) % S], b[s]]); mats.append(1 if r < 3 else 0)
    tip = bm.verts.new(M @ (pts[-1][0] + Vector((0, 0, 0.004))))
    for s in range(S):
        bm.faces.new([rings[-1][s], rings[-1][(s + 1) % S], tip]); mats.append(0)
    return mats


_mats = {}
def knit(hexc, band=False):
    """针织棉面料：哑光 + 绒感（Sheen）+ 细密针织纹凹凸（物体坐标，约 0.4mm）；腰带/罗纹略深、纹路更明显。"""
    key = (hexc, band)
    if key in _mats: return _mats[key]
    m = bpy.data.materials.new(f"fabric_{hexc}{'_band' if band else ''}"); m.use_nodes = True
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    col = srgb(hexc)
    if band: col = [c * 0.86 for c in col[:3]] + [1]
    b.inputs["Base Color"].default_value = col; b.inputs["Roughness"].default_value = 0.92
    b.inputs["Sheen Weight"].default_value = 1.0; b.inputs["Sheen Roughness"].default_value = 0.35
    b.inputs["Specular IOR Level"].default_value = 0.25
    tc = nt.nodes.new("ShaderNodeTexCoord")
    wv = nt.nodes.new("ShaderNodeTexWave"); wv.wave_type = "BANDS"; wv.bands_direction = "Z" if not band else "X"
    wv.inputs["Scale"].default_value = 2400 if not band else 900; wv.inputs["Distortion"].default_value = 1.5
    nz = nt.nodes.new("ShaderNodeTexNoise"); nz.inputs["Scale"].default_value = 5000; nz.inputs["Detail"].default_value = 1
    mx = nt.nodes.new("ShaderNodeMath"); mx.operation = "MULTIPLY"
    nt.links.new(tc.outputs["Object"], wv.inputs["Vector"]); nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nt.links.new(wv.outputs["Fac"], mx.inputs[0]); nt.links.new(nz.outputs["Fac"], mx.inputs[1])
    bp = nt.nodes.new("ShaderNodeBump"); bp.inputs["Strength"].default_value = 0.12 if not band else 0.25; bp.inputs["Distance"].default_value = 0.0002
    nt.links.new(mx.outputs[0], bp.inputs["Height"]); nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    _mats[key] = m
    return m


SOFT = {"quality": 10, "mass": 0.15, "tension": 10, "shear": 5, "bending": 0.1, "damping": 5, "air": 1.0,   # 柔软针织（接近 Blender 丝绸/棉预设，真实尺度下稳定）
        "self_collision": True, "cloth_collide": False, "collision_quality": 5}


def make_garment(name, kind, M, color, scene, frame_end, phys=None):
    """建一件衣物物体：布料（软针织参数）→ 细分 → 加厚（0.7mm）。返回物体。"""
    P = {**SOFT, **(phys or {})}
    bm = bmesh.new(); mats = (brief if kind == "brief" else sock)(bm, M)
    bm.faces.ensure_lookup_table()
    for f, k in zip(bm.faces, mats): f.material_index = k
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.validate()
    for p in me.polygons: p.use_smooth = True
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    me.materials.append(knit(color)); me.materials.append(knit(color, band=True))
    cl = o.modifiers.new("cloth", "CLOTH"); s = cl.settings
    s.quality = P["quality"]; s.mass = P["mass"]; s.air_damping = P["air"]   # 轻柔飘落
    s.tension_stiffness = P["tension"]; s.compression_stiffness = P["tension"]; s.shear_stiffness = P["shear"]; s.bending_stiffness = P["bending"]
    s.tension_damping = P["damping"]; s.compression_damping = P["damping"]; s.shear_damping = P["damping"]; s.bending_damping = 0.5
    cs = cl.collision_settings; cs.collision_quality = P["collision_quality"]; cs.distance_min = 0.0015
    cs.use_self_collision = P["self_collision"]; cs.self_distance_min = 0.001; cs.self_friction = 5
    cl.point_cache.frame_start = 1; cl.point_cache.frame_end = frame_end
    if P["cloth_collide"]:
        o.modifiers.new("collision", "COLLISION"); o.collision.thickness_outer = 0.0012; o.collision.thickness_inner = 0.0012; o.collision.cloth_friction = 6
    sub = o.modifiers.new("smooth", "SUBSURF"); sub.levels = 0; sub.render_levels = 1
    sol = o.modifiers.new("thickness", "SOLIDIFY"); sol.thickness = 0.0007; sol.offset = 0
    return o


def make_garments(name, items, scene, frame_end, phys=None):
    """多件衣物合成一个布料物体（自碰撞同时处理衣物之间与衣物自身的碰撞，比多物体互碰稳定）。
    items = [(kind, M, color), ...]。每件衣物用各自颜色的两种材质（面料 / 腰带罗纹）。"""
    P = {**SOFT, **(phys or {})}
    bm = bmesh.new(); face_mat = []; mats = []
    for kind, M, color in items:
        n0 = len(bm.faces); idx = (brief if kind == "brief" else sock)(bm, M)
        for k in (0, 1):
            if (color, k) not in mats: mats.append((color, k))
        face_mat += [mats.index((color, k)) for k in idx]
    bm.faces.ensure_lookup_table()
    for f, k in zip(bm.faces, face_mat): f.material_index = k
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.validate()
    for p in me.polygons: p.use_smooth = True
    for color, k in mats: me.materials.append(knit(color, band=bool(k)))
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    cl = o.modifiers.new("cloth", "CLOTH"); s = cl.settings
    s.quality = P["quality"]; s.mass = P["mass"]; s.air_damping = P["air"]
    s.tension_stiffness = P["tension"]; s.compression_stiffness = P["tension"]; s.shear_stiffness = P["shear"]; s.bending_stiffness = P["bending"]
    s.tension_damping = P["damping"]; s.compression_damping = P["damping"]; s.shear_damping = P["damping"]; s.bending_damping = 0.5
    cs = cl.collision_settings; cs.collision_quality = P["collision_quality"]; cs.distance_min = 0.0015
    cs.use_self_collision = P["self_collision"]; cs.self_distance_min = 0.0012; cs.self_friction = 5
    cl.point_cache.frame_start = 1; cl.point_cache.frame_end = frame_end
    sub = o.modifiers.new("smooth", "SUBSURF"); sub.levels = 0; sub.render_levels = 1
    sol = o.modifiers.new("thickness", "SOLIDIFY"); sol.thickness = 0.0007; sol.offset = 0
    return o
