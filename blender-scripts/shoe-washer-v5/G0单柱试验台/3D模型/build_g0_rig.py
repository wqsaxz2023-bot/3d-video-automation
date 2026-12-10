# G0 单柱试验台 3D 模型（Blender 4.5，按《G0试验台结构简图》尺寸，单位 mm）
# 用法：Blender -b -P build_g0_rig.py -- <输出目录> [preview|final]
# 坐标：X 宽（左 − / 右 +），Y 深（前 − / 后 +），Z 高；原点在框架底面中心。
import bpy, bmesh, math, json, sys, os
from mathutils import Vector, Matrix
from bpy_extras.object_utils import world_to_camera_view

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else os.path.dirname(os.path.abspath(__file__))
MODE = argv[1] if len(argv) > 1 else "preview"
os.makedirs(OUT, exist_ok=True)
MM = 0.001

bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
coll = {}

def collection(name):
    if name not in coll:
        c = bpy.data.collections.new(name); scene.collection.children.link(c); coll[name] = c
    return coll[name]

def link(o, cname):
    for c in o.users_collection: c.objects.unlink(o)
    collection(cname).objects.link(o)
    return o

# ---------- 材质 ----------
def principled(name, color, metal=0.0, rough=0.5, spec=0.5):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = spec
    return m

def clear_mat(name, tint=(0.92, 0.96, 1.0), gloss=0.12, rough=0.04):
    # 薄壁透明件：透明 + 反射混合，避免厚玻璃折射和黑影
    m = bpy.data.materials.new(name); m.use_nodes = True
    nt = m.node_tree; nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    mix = nt.nodes.new("ShaderNodeMixShader"); mix.inputs[0].default_value = gloss
    tr = nt.nodes.new("ShaderNodeBsdfTransparent"); tr.inputs[0].default_value = (*tint, 1)
    gl = nt.nodes.new("ShaderNodeBsdfGlossy"); gl.inputs["Roughness"].default_value = rough
    nt.links.new(tr.outputs[0], mix.inputs[1]); nt.links.new(gl.outputs[0], mix.inputs[2])
    nt.links.new(mix.outputs[0], out.inputs[0])
    m.surface_render_method = "BLENDED"
    return m

M = {
    "alu":    principled("铝型材", (0.42, 0.44, 0.47), metal=0.8, rough=0.45),
    "alu_d":  principled("深色铝", (0.12, 0.13, 0.15), metal=0.7, rough=0.35),
    "steel":  principled("不锈钢", (0.75, 0.75, 0.76), metal=1.0, rough=0.22),
    "motor":  principled("电机黑", (0.02, 0.02, 0.025), metal=0.3, rough=0.45),
    "pom":    principled("POM 白", (0.85, 0.85, 0.82), rough=0.35),
    "pa12":   principled("PA12 灰", (0.22, 0.23, 0.25), rough=0.75),
    "blue":   principled("滑块蓝", (0.10, 0.22, 0.42), metal=0.3, rough=0.4),
    "brush":  principled("刷背黄", (0.85, 0.62, 0.08), rough=0.5),
    "bristle":principled("软毛白", (0.90, 0.90, 0.86), rough=0.6),
    "hard":   principled("硬毛琥珀", (0.55, 0.30, 0.06), rough=0.5),
    "red":    principled("警示红", (0.70, 0.04, 0.03), rough=0.4),
    "yellow": principled("警示黄", (0.85, 0.65, 0.02), rough=0.5),
    "spring": principled("弹簧红", (0.55, 0.06, 0.05), metal=0.8, rough=0.3),
    "cfs":    principled("恒力弹簧紫", (0.35, 0.22, 0.55), metal=0.8, rough=0.3),
    "pcb":    principled("电控灰", (0.26, 0.28, 0.30), rough=0.55),
    "pump":   principled("泵蓝灰", (0.25, 0.33, 0.45), rough=0.5),
    "pp":     principled("PP 浅蓝", (0.45, 0.65, 0.82), rough=0.4),
    "upper":  principled("鞋面浅灰蓝", (0.55, 0.62, 0.70), rough=0.85),
    "mid":    principled("中底白", (0.93, 0.93, 0.91), rough=0.6),
    "outsole":principled("大底黑", (0.03, 0.03, 0.035), rough=0.65),
    "collar": principled("鞋口深灰", (0.06, 0.06, 0.07), rough=0.8),
    "floor":  principled("地面", (0.32, 0.33, 0.35), rough=0.8),
    "label":  principled("标签白", (0.95, 0.95, 0.95), rough=0.5),
    "acrylic":clear_mat("亚克力", tint=(0.97, 0.99, 1.0), gloss=0.05, rough=0.03),
    "cover":  clear_mat("防溅盖", tint=(0.97, 0.99, 1.0), gloss=0.07),
    "water":  clear_mat("水", tint=(0.55, 0.78, 0.95), gloss=0.15),
    "slurry": clear_mat("泥浆水", tint=(0.72, 0.60, 0.40), gloss=0.10),
    "ppbox":  clear_mat("PP 半透明箱", tint=(0.90, 0.90, 0.88), gloss=0.10, rough=0.3),
    "tube":   clear_mat("硅胶管", tint=(0.85, 0.92, 0.95), gloss=0.2),
    "cup":    clear_mat("集液杯", tint=(0.95, 0.95, 0.95), gloss=0.2),
}

# ---------- 几何工具 ----------
def finish(o, name, mat, cname, bevel=0.0):
    o.name = name
    if bevel:
        bm = o.modifiers.new("倒角", "BEVEL"); bm.width = bevel * MM; bm.segments = 2; bm.limit_method = "ANGLE"
    o.data.materials.clear(); o.data.materials.append(mat)
    return link(o, cname)

def box(name, x0, x1, y0, y1, z0, z1, mat, cname, bevel=0.0):
    bpy.ops.mesh.primitive_cube_add(size=1, location=((x0 + x1) / 2 * MM, (y0 + y1) / 2 * MM, (z0 + z1) / 2 * MM))
    o = bpy.context.active_object
    o.scale = (abs(x1 - x0) * MM, abs(y1 - y0) * MM, abs(z1 - z0) * MM)
    bpy.ops.object.transform_apply(scale=True)
    return finish(o, name, mat, cname, bevel)

def cyl(name, r, z0, z1, x, y, mat, cname, axis="Z", verts=48, bevel=0.0):
    h = abs(z1 - z0)
    c = (z0 + z1) / 2
    loc = {"Z": (x, y, c), "X": (c, x, y), "Y": (x, c, y)}[axis]
    rot = {"Z": (0, 0, 0), "X": (0, math.pi / 2, 0), "Y": (math.pi / 2, 0, 0)}[axis]
    bpy.ops.mesh.primitive_cylinder_add(vertices=verts, radius=r * MM, depth=h * MM,
                                        location=tuple(v * MM for v in loc), rotation=rot)
    o = bpy.context.active_object
    bpy.ops.object.shade_smooth()
    return finish(o, name, mat, cname, bevel)

def ring(name, r_in, r_out, z0, z1, x, y, mat, cname):
    bm = bmesh.new()
    bmesh.ops.create_circle(bm, cap_ends=False, radius=r_out * MM, segments=64)
    outer = list(bm.verts)
    bmesh.ops.create_circle(bm, cap_ends=False, radius=r_in * MM, segments=64)
    inner = [v for v in bm.verts if v not in outer]
    bm.verts.ensure_lookup_table()
    for i in range(64):
        a, b = outer[i], outer[(i + 1) % 64]; c, d = inner[(i + 1) % 64], inner[i]
        bm.faces.new((a, b, c, d))
    geom = bm.faces[:]
    ext = bmesh.ops.extrude_face_region(bm, geom=geom)
    bmesh.ops.translate(bm, verts=[e for e in ext["geom"] if isinstance(e, bmesh.types.BMVert)], vec=(0, 0, (z1 - z0) * MM))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    o.location = (x * MM, y * MM, z0 * MM)
    for p in me.polygons: p.use_smooth = True
    me.materials.append(mat)
    return link(o, cname)

def tube(name, pts, r, mat, cname):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    sp = cu.splines.new("POLY"); sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts): p.co = (q[0] * MM, q[1] * MM, q[2] * MM, 1)
    cu.bevel_depth = r * MM; cu.bevel_resolution = 4; cu.use_fill_caps = True
    o = bpy.data.objects.new(name, cu); scene.collection.objects.link(o)
    cu.materials.append(mat)
    return link(o, cname)

def helix(name, x, y0, y1, z, r, wire, turns, mat, cname):
    n = int(turns * 24)
    pts = [(x + r * math.cos(2 * math.pi * turns * i / n), y0 + (y1 - y0) * i / n, z + r * math.sin(2 * math.pi * turns * i / n)) for i in range(n + 1)]
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    sp = cu.splines.new("NURBS"); sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts): p.co = (q[0] * MM, q[1] * MM, q[2] * MM, 1)
    sp.use_endpoint_u = True; sp.order_u = 3
    cu.bevel_depth = wire * MM; cu.bevel_resolution = 3
    o = bpy.data.objects.new(name, cu); scene.collection.objects.link(o)
    cu.materials.append(mat)
    return link(o, cname)

def belt(name, c1, r1, c2, r2, z0, z1, mat, cname):
    # 两个带轮外切的闭合带（俯视），c = (x, y)
    (x1, y1), (x2, y2) = c1, c2
    dx, dy = x2 - x1, y2 - y1; d = math.hypot(dx, dy); ang = math.atan2(dy, dx)
    beta = math.acos((r1 - r2) / d)
    pts = []
    for i in range(41):  # 大轮外侧弧
        a = ang + beta + (2 * math.pi - 2 * beta) * i / 40
        pts.append((x1 + r1 * math.cos(a), y1 + r1 * math.sin(a)))
    for i in range(41):  # 小轮外侧弧
        a = ang - beta + 2 * beta * i / 40
        pts.append((x2 + r2 * math.cos(a), y2 + r2 * math.sin(a)))
    bm = bmesh.new()
    bot = [bm.verts.new((p[0] * MM, p[1] * MM, z0 * MM)) for p in pts]
    top = [bm.verts.new((p[0] * MM, p[1] * MM, z1 * MM)) for p in pts]
    n = len(pts)
    for i in range(n):
        bm.faces.new((bot[i], bot[(i + 1) % n], top[(i + 1) % n], top[i]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    sol = o.modifiers.new("厚度", "SOLIDIFY"); sol.thickness = 1.6 * MM
    me.materials.append(mat)
    return link(o, cname)

# ---------- 示意鞋 ----------
FOOT = [(0, 0), (3, 20), (12, 30), (35, 34), (80, 33), (125, 30), (175, 41), (210, 48), (240, 47), (265, 38), (280, 24), (288, 10), (290, 0)]
L_SHOE = 290.0
def half_width(x):
    x = max(0.0, min(L_SHOE, x))
    for (xa, wa), (xb, wb) in zip(FOOT, FOOT[1:]):
        if xa <= x <= xb:
            t = (x - xa) / (xb - xa); t = t * t * (3 - 2 * t)
            return wa + (wb - wa) * t
    return 0.0

def outline(n=120):
    right = [(L_SHOE * i / n, half_width(L_SHOE * i / n)) for i in range(n + 1)]
    left = [(x, -w) for x, w in reversed(right[1:-1])]
    return right + left

def slab(name, z0, z1, inset, mat, cname):
    pts = outline()
    pts = [(x, (w - math.copysign(inset, w)) if abs(w) > inset else 0.0) for x, w in pts]
    bm = bmesh.new()
    vb = [bm.verts.new((x * MM, y * MM, z0 * MM)) for x, y in pts]
    vt = [bm.verts.new((x * MM, y * MM, z1 * MM)) for x, y in pts]
    bm.faces.new(vb[::-1]); bm.faces.new(vt)
    n = len(pts)
    for i in range(n):
        bm.faces.new((vb[i], vb[(i + 1) % n], vt[(i + 1) % n], vt[i]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    me.materials.append(mat)
    bv = o.modifiers.new("倒角", "BEVEL"); bv.width = 2.5 * MM; bv.segments = 3
    return link(o, cname)

def upper(name, mat, cname):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=64, ring_count=32, radius=1.0)
    o = bpy.context.active_object
    me = o.data
    for v in me.vertices:
        nx, ny, nz = v.co
        x = 145 + 147 * nx
        hw = half_width(x) * 0.97
        y = ny * hw
        hx = 82 if x < 120 else 82 - (x - 120) * 0.22   # 后高前低
        z = 30 + max(0.0, nz) * hx
        if nz < 0: z = 30 - 0.0
        v.co = (x * MM, y * MM, z * MM)
    bpy.ops.object.shade_smooth()
    return finish(o, name, mat, cname)

def shoe(prefix, cname, world_matrix):
    parts = [
        slab(prefix + "大底", 0, 8, 0, M["outsole"], cname),
        slab(prefix + "中底", 8, 30, 0.6, M["mid"], cname),
        upper(prefix + "鞋面", M["upper"], cname),
    ]
    # 鞋口（开口）与鞋带
    bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=1.0, depth=1.0)
    op = bpy.context.active_object
    op.scale = (40 * MM, 24 * MM, 6 * MM); op.location = (72 * MM, 0, 110 * MM)
    bpy.ops.object.transform_apply(scale=True, location=True)
    parts.append(finish(op, prefix + "鞋口", M["collar"], cname))
    for i, x in enumerate((128, 146, 164, 182)):
        parts.append(box(f"{prefix}鞋带{i+1}", x - 2, x + 2, -22, 22, 103 - (x - 128) * 0.25, 107 - (x - 128) * 0.25, M["bristle"], cname))
    for p in parts:
        p.matrix_world = world_matrix @ p.matrix_world
    return parts

# =============== 主台架 ===============
C_FRAME, C_TANK, C_POST, C_MOTION, C_WET, C_WATER, C_ELEC, C_SEAL, C_ENV = (
    "A 框架", "A 水箱", "B 鞋撑与旋转", "B Z/R 运动", "C 湿端", "E 水路", "F 电控", "I 密封寿命工位", "环境")
W2, D2, H = 300, 350, 1300
# 立柱与横梁（2040）
for sx in (-1, 1):
    for sy in (-1, 1):
        box(f"A1 立柱{'左' if sx<0 else '右'}{'前' if sy<0 else '后'}", sx * W2 - 10, sx * W2 + 10, sy * D2 - 20, sy * D2 + 20, 0, H, M["alu"], C_FRAME, 1)
for z0 in (0, H - 40, 160):
    for sy in (-1, 1):
        box(f"A1 横梁X z{z0}{'前' if sy<0 else '后'}", -W2 + 10, W2 - 10, sy * (D2 - 10) - 10, sy * (D2 - 10) + 10, z0, z0 + 40, M["alu"], C_FRAME, 1)
    for sx in (-1, 1):
        box(f"A1 横梁Y z{z0}{'左' if sx<0 else '右'}", sx * W2 - 10, sx * W2 + 10, -D2 + 20, D2 - 20, z0, z0 + 40, M["alu"], C_FRAME, 1)
box("A1 后中立柱（装 Z 模组）", -20, 20, 310, 350, 40, H - 40, M["alu"], C_FRAME, 1)
box("A1 平台板", -W2 + 10, W2 - 10, -D2 + 20, D2 - 20, 200, 206, M["alu_d"], C_FRAME)
box("A1 下层板", -W2 + 10, W2 - 10, -D2 + 20, D2 - 20, 40, 46, M["alu_d"], C_FRAME)
box("A4 接水托盘", -330, 330, -380, 380, 0, 4, M["pa12"], C_FRAME)

# 亚克力水箱：外 516×416×516，壁厚 8，前壁距框前 36
TX, TY0, TY1, TZ0, TZ1 = 258, -314, 102, 206, 722
box("A2 水箱底板", -TX, TX, TY0, TY1, TZ0, TZ0 + 8, M["acrylic"], C_TANK)
box("A2 水箱前壁", -TX, TX, TY0, TY0 + 8, TZ0, TZ1, M["acrylic"], C_TANK)
box("A2 水箱后壁", -TX, TX, TY1 - 8, TY1, TZ0, TZ1, M["acrylic"], C_TANK)
box("A2 水箱左壁", -TX, -TX + 8, TY0, TY1, TZ0, TZ1, M["acrylic"], C_TANK)
box("A2 水箱右壁", TX - 8, TX, TY0, TY1, TZ0, TZ1, M["acrylic"], C_TANK)
box("A3 防溅盖左", -TX, -15, TY0, TY1, TZ1, TZ1 + 5, M["cover"], C_TANK)
box("A3 防溅盖右", 15, TX, TY0, TY1, TZ1, TZ1 + 5, M["cover"], C_TANK)
box("E 集水", -TX + 8, TX - 8, TY0 + 8, TY1 - 8, TZ0 + 8, TZ0 + 26, M["water"], C_TANK)

# 鞋撑旋转：立管 + 伞形迷宫罩 + 轮毂 + 柱体 + 撑臂
PX, PY = 0, -146
FLOOR = TZ0 + 8
cyl("D2 立管（POM，内装双唇油封）", 20, FLOOR, FLOOR + 60, PX, PY, M["pom"], C_POST)
ring("D1 迷宫伞罩", 24, 30, FLOOR + 38, FLOOR + 82, PX, PY, M["pa12"], C_POST)
cyl("D1 轮毂", 30, FLOOR + 82, FLOOR + 92, PX, PY, M["pa12"], C_POST)
cyl("D1 鞋撑柱", 15, FLOOR + 92, FLOOR + 112, PX, PY, M["pa12"], C_POST)
# 撑臂：从轴心横向伸出，沿鞋带一侧的鞋外上升，再插进鞋口；鞋跟下方留 70 mm 给下沿上翻毛
HEEL_Z = FLOOR + 92 + 70
tube("D1 撑臂（鞋外上升后进鞋口）", [(PX, PY, FLOOR + 104), (PX, PY - 80, FLOOR + 104), (PX, PY - 80, HEEL_Z + 78), (PX, PY - 32, HEEL_Z + 78)], 7, M["pa12"], C_POST)
cyl("B5 SUS 芯轴 Ø10", 5, 140, FLOOR + 92, PX, PY, M["steel"], C_POST)
box("B5 轴承座", PX - 30, PX + 30, PY - 20, PY + 20, 170, 200, M["alu"], C_POST, 1)
cyl("B4 80T 带轮", 26, 150, 158, PX, PY, M["alu_d"], C_POST)
MX, MY = 110, -146
box("B3 θ 步进电机 42-40", MX - 21, MX + 21, MY - 21, MY + 21, 160, 200, M["motor"], C_POST, 2)
cyl("B3 电机轴", 2.5, 148, 160, MX, MY, M["steel"], C_POST)
cyl("B4 16T 带轮", 6, 150, 158, MX, MY, M["alu_d"], C_POST)
belt("B4 GT2 同步带", (PX, PY), 26.8, (MX, MY), 6.8, 150.5, 157, M["motor"], C_POST)
cyl("I4 集液杯（主台架）", 18, 112, 136, PX, PY, M["cup"], C_POST)
box("B7 零位霍尔", PX + 30, PX + 40, PY - 5, PY + 5, FLOOR + 84, FLOOR + 90, M["motor"], C_POST)

# 示意鞋（45 码外形，鞋头朝上、大底朝后）
R = Matrix(((0, -1, 0, 0), (0, 0, -1, 0), (1, 0, 0, 0), (0, 0, 0, 1)))
T = Matrix.Translation(((PX) * MM, (PY + 50) * MM, HEEL_Z * MM))
shoe("H1 试验鞋 ", "H 试验鞋", T @ R)

# Z 模组（后中立柱前方）
ZC = 970                      # 渲染时的 Z 滑块高度（刷头在中段大底）
BZ = ZC - 450                 # 刷头中心高度
box("B1 Z 模组本体", -30, 30, 270, 310, 680, 1240, M["alu"], C_MOTION, 1)
box("B1 Z 模组丝杆护罩", -8, 8, 266, 270, 690, 1230, M["alu_d"], C_MOTION)
box("B1 Z 电机", -21, 21, 269, 311, 632, 680, M["motor"], C_MOTION, 2)
box("B1 Z 滑块", -35, 35, 250, 270, ZC - 35, ZC + 35, M["blue"], C_MOTION, 1)
box("B2 R 滑台连接块", -20, 20, 230, 250, ZC - 10, ZC + 35, M["alu"], C_MOTION, 1)
box("B2 R 滑台本体", -20, 20, 40, 230, ZC + 5, ZC + 35, M["alu"], C_MOTION, 1)
box("B2 R 电机", -14, 14, 0, 40, ZC + 6, ZC + 34, M["motor"], C_MOTION, 1)
box("B2 R 滑块", -25, 25, 110, 150, ZC - 2, ZC + 5, M["blue"], C_MOTION, 1)
# Γ 臂 25×25 铝方管
AY = 41.5
box("D2 Γ 臂水平段", -12.5, 12.5, AY - 12.5, 150, ZC - 27, ZC - 2, M["alu"], C_MOTION, 0.8)
box("D2 Γ 臂竖直段", -12.5, 12.5, AY - 12.5, AY + 12.5, BZ - 60, ZC - 2, M["alu"], C_MOTION, 0.8)

# 湿端（刷头朝 −Y，刷毛尖压到大底 y=−97）
TIP = -97.0
box("C 座板（弹簧座）", -30, 30, 21, 29, BZ - 60, BZ + 40, M["alu_d"], C_WET, 0.6)
box("C 导轨底板", -15, 15, -79, 21, BZ - 60, BZ - 56.5, M["alu_d"], C_WET)
box("C1 MGN9 导轨", -4.5, 4.5, -79, 21, BZ - 56.5, BZ - 50, M["steel"], C_WET)
box("C1 导轨滑块", -10, 10, -49, -19, BZ - 50, BZ - 40, M["blue"], C_WET, 0.6)
box("C4 平行梁称重传感器", -12.5, 12.5, -61, -49, BZ - 40, BZ + 40, M["steel"], C_WET, 0.6)
cyl("C4 传感器孔1", 4, -61.5, -48.5, -2, BZ - 10, M["motor"], C_WET, axis="Y", verts=24)
cyl("C4 传感器孔2", 4, -61.5, -48.5, -2, BZ + 12, M["motor"], C_WET, axis="Y", verts=24)
box("C7 刷背板（L 形）", -20, 20, TIP + 25 + 0, TIP + 25 + 8, BZ - 66, BZ + 30, M["brush"], C_WET, 0.8)
box("C7 下沿托板", -20, 20, TIP, TIP + 25, BZ - 66, BZ - 60, M["brush"], C_WET, 0.8)
for i, y in enumerate((TIP + 5, TIP + 12, TIP + 19)):
    for j, x in enumerate((-14, -5, 5, 14)):
        cyl(f"C7 上翻毛束{i}{j}", 2.0, BZ - 60, BZ - 42, x, y, M["bristle"], C_WET, verts=10)
# 外排软毛 + 内排硬毛（内缩 3 mm）
for i, z in enumerate(range(-24, 25, 8)):
    for j, x in enumerate((-15, -9, 9, 15)):
        cyl(f"C7 软毛束{i}{j}", 2.2, TIP, TIP + 25, x, BZ + z, M["bristle"], C_WET, axis="Y", verts=10)
    for j, x in enumerate((-3, 3)):
        cyl(f"C7 硬毛束{i}{j}", 2.0, TIP + 3, TIP + 25, x, BZ + z, M["hard"], C_WET, axis="Y", verts=10)
helix("C3 增压压簧", -14, 20, -19, BZ - 45, 5, 0.7, 7, M["spring"], C_WET)
cyl("C2 恒力弹簧卷", 12, BZ - 50, BZ - 42, 18, 8, M["cfs"], C_WET)
box("C2 恒力弹簧带", 10, 10.6, -19, 8, BZ - 50, BZ - 42, M["cfs"], C_WET)
box("C6 线性霍尔", 11, 17, -30, -24, BZ - 56.5, BZ - 48, M["motor"], C_WET)
cyl("C6 磁铁", 3, -38, -35, 10.5, BZ - 45, M["red"], C_WET, axis="X", verts=20)
box("C 前限位", -6, 6, -82, -79, BZ - 60, BZ - 48, M["motor"], C_WET)

# 水路：喷淋条、泵、过滤器、管路、排水阀
SX, SY = -120, 80
cyl("E2 喷淋条", 8, FLOOR + 80, FLOOR + 440, SX, SY, M["pp"], C_WATER)
for k, z in enumerate((340, 410, 480, 550, 620)):
    cyl(f"E2 扇形喷嘴{k+1}", 4.5, SY - 18, SY - 6, SX, z, M["pom"], C_WATER, axis="Y", verts=20)
box("E1 隔膜泵", -195, -105, 72, 128, 46, 106, M["pump"], C_WATER, 2)
cyl("E3 200 目过滤器", 22, 46, 146, -40, 100, M["tube"], C_WATER)
cyl("E3 过滤器上盖", 24, 136, 150, -40, 100, M["pp"], C_WATER)
cyl("E3 过滤器下盖", 24, 46, 58, -40, 100, M["pp"], C_WATER)
tube("E4 回水管", [(-200, 60, FLOOR), (-200, 60, 150), (-200, 100, 120), (-195, 100, 90)], 5, M["tube"], C_WATER)
tube("E4 泵出水管", [(-105, 100, 80), (-62, 100, 80)], 5, M["tube"], C_WATER)
tube("E4 供水管", [(-40, 100, 150), (-40, 125, 180), (SX, 125, 180), (SX, 125, 760), (SX, SY, 760), (SX, SY, FLOOR + 440)], 5, M["tube"], C_WATER)
tube("E4 排水管", [(-220, -270, TZ0), (-220, -270, 120)], 8, M["pom"], C_WATER)
box("E4 排水球阀", -232, -208, -282, -258, 140, 164, M["steel"], C_WATER, 1)
box("E4 球阀手柄", -232, -170, -275, -265, 160, 166, M["red"], C_WATER, 1)

# 电控
box("F 电控箱", -392, -302, -120, 120, 380, 560, M["pcb"], C_ELEC, 3)
box("F 电控箱盖", -396, -392, -116, 116, 384, 556, M["pcb"], C_ELEC, 1)
for k, z in enumerate((400, 430, 460)):
    cyl(f"F6 防水接头{k+1}", 6, 560, 572, -347 + (k - 1) * 30, 0, M["motor"], C_ELEC)
box("F5 急停盒", -300, -240, -350, -290, H, H + 50, M["yellow"], C_ELEC, 3)
cyl("F5 急停按钮", 18, H + 50, H + 66, -270, -320, M["red"], C_ELEC)

# =============== 密封寿命工位（放在主台架右侧） ===============
OX = -1000
for sx in (-1, 1):
    for sy in (-1, 1):
        box(f"I 支架腿{sx}{sy}", OX + sx * 280 - 10, OX + sx * 280 + 10, sy * 180 - 10, sy * 180 + 10, 0, 320, M["alu"], C_SEAL, 1)
box("I 支架面板", OX - 300, OX + 300, -200, 200, 320, 326, M["alu_d"], C_SEAL)
box("I1 工位水箱底", OX - 290, OX + 290, -190, 190, 326, 332, M["ppbox"], C_SEAL)
for nm, a in (("前", (-190, -184)), ("后", (184, 190))):
    box(f"I1 工位水箱{nm}壁", OX - 290, OX + 290, a[0], a[1], 326, 650, M["ppbox"], C_SEAL)
for nm, a in (("左", (-290, -284)), ("右", (284, 290))):
    box(f"I1 工位水箱{nm}壁", OX + a[0], OX + a[1], -190, 190, 326, 650, M["ppbox"], C_SEAL)
box("I 泥浆水", OX - 284, OX + 284, -184, 184, 332, 372, M["slurry"], C_SEAL)
for k, dx in enumerate((-115, 115)):
    st = "A NBR" if k == 0 else "B FKM"
    cyl(f"I2 立管 工位{st}", 20, 332, 392, OX + dx, 0, M["pom"], C_SEAL)
    ring(f"I2 迷宫伞罩 工位{st}", 24, 30, 370, 414, OX + dx, 0, M["pa12"], C_SEAL)
    cyl(f"I2 轮毂 工位{st}", 30, 414, 424, OX + dx, 0, M["pa12"], C_SEAL)
    cyl(f"I2 配重鞋撑 工位{st}", 15, 424, 520, OX + dx, 0, M["pa12"], C_SEAL)
    cyl(f"I2 芯轴 工位{st}", 5, 250, 424, OX + dx, 0, M["steel"], C_SEAL)
    cyl(f"I2 80T 带轮 工位{st}", 26, 280, 288, OX + dx, 0, M["alu_d"], C_SEAL)
    cyl(f"I4 集液杯 工位{st}", 18, 220, 244, OX + dx, 0, M["cup"], C_SEAL)
    box(f"I 工位标牌 {st}", OX + dx - 30, OX + dx + 30, -192, -190, 560, 590, M["label"], C_SEAL)
box("I3 工位电机", OX - 21, OX + 21, 30 - 21, 30 + 21, 278, 318, M["motor"], C_SEAL, 2)
cyl("I3 16T 带轮", 6, 280, 288, OX, 30, M["alu_d"], C_SEAL)
belt("I3 同步带 A", (OX - 115, 0), 26.8, (OX, 30), 6.8, 280.5, 287, M["motor"], C_SEAL)
belt("I3 同步带 B", (OX + 115, 0), 26.8, (OX, 30), 6.8, 280.5, 287, M["motor"], C_SEAL)
cyl("I 喷淋管", 6, OX - 200, OX + 200, 120, 600, M["pp"], C_SEAL, axis="X")
for k, dx in enumerate((-115, 115)):
    cyl(f"I 喷嘴{k+1}", 4, 590, 600, OX + dx, 108, M["pom"], C_SEAL)

# =============== 环境、灯光、相机 ===============
bpy.ops.mesh.primitive_plane_add(size=12, location=(0, 0, -0.001))
fl = bpy.context.active_object; finish(fl, "地面", M["floor"], C_ENV)
world = bpy.data.worlds.new("世界"); scene.world = world; world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND"); bg.inputs[0].default_value = (0.80, 0.82, 0.86, 1); bg.inputs[1].default_value = 0.30

def area(name, loc, target, size, energy, color=(1, 1, 1)):
    ld = bpy.data.lights.new(name, "AREA"); ld.size = size; ld.energy = energy; ld.color = color
    o = bpy.data.objects.new(name, ld); scene.collection.objects.link(o)
    o.location = loc
    d = Vector(target) - Vector(loc); o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return link(o, C_ENV)
area("主光", (1.6, -2.2, 2.6), (0, 0, 0.6), 2.0, 260)
area("补光", (-2.4, -1.4, 1.6), (0, 0, 0.6), 2.5, 110, (0.95, 0.97, 1.0))
area("轮廓光", (0.8, 2.6, 2.2), (0, 0, 0.7), 2.0, 160)

def camera(name, loc, target, lens, ortho=None):
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.clip_start = 0.01
    if ortho: cd.type = "ORTHO"; cd.ortho_scale = ortho
    o = bpy.data.objects.new(name, cd); scene.collection.objects.link(o)
    o.location = loc
    d = Vector(target) - Vector(loc); o.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    return link(o, C_ENV)

cams = {
    "01_整机三分之四": (camera("相机 整机", (1.85, -2.05, 1.55), (-0.12, 0.0, 0.64), 44), (2000, 1600)),
    "02_湿端特写": (camera("相机 湿端", (0.46, 0.16, 0.66), (0.0, -0.045, BZ * MM - 0.01), 55), (2000, 1500)),
    "03_侧视": (camera("相机 侧视", (2.6, 0.0, 0.66), (0.0, 0.0, 0.66), 50, ortho=1.45), (1500, 1600)),
    "04_两套台架": (camera("相机 全景", (0.2, -3.7, 1.9), (-0.5, 0.0, 0.55), 35), (2400, 1350)),
}

# 标注锚点（mm）
anchors = {
    "01_整机三分之四": [
        ("2040 铝型材框架 600×700×1300", (-300, -350, 1150)),
        ("急停", (-270, -320, 1366)),
        ("Z 丝杆模组（行程 400）", (0, 290, 1120)),
        ("R 调压滑台（G0 代替 N20）", (0, 140, ZC + 35)),
        ("Γ 臂", (0, 41, 820)),
        ("亚克力水箱 内 500×400×500", (-258, -314, 640)),
        ("湿端：刷头 + 称重 + 弹簧 + 霍尔", (0, -70, BZ + 20)),
        ("试验鞋（鞋头朝上，大底朝后）", (0, -170, 600)),
        ("撑臂：鞋外上升进鞋口，跟下留 70", (0, -226, 380)),
        ("喷淋条", (-120, 80, 560)),
        ("立管 + 双唇油封 + 迷宫伞罩", (0, -146, 270)),
        ("θ 电机 + GT2 5:1 同步带", (110, -146, 180)),
        ("集液杯（漏水称重）", (0, -146, 124)),
        ("泵 + 200 目过滤器", (-110, 100, 90)),
        ("电控箱（离地 ≥300）", (-392, 0, 500)),
    ],
    "02_湿端特写": [
        ("大底（被刷面）", (0, -105, BZ + 70)),
        ("双排刷头：外软毛 PBT 0.15 / 内硬毛 PBT 0.30", (-20, -86, BZ + 30)),
        ("下沿上翻毛（刷跟底端）", (-14, -85, BZ - 45)),
        ("平行梁称重传感器（刷压真值）", (12, -55, BZ + 35)),
        ("导轨滑块", (10, -34, BZ - 45)),
        ("MGN9 不锈钢导轨（径向 ±40）", (-4, -70, BZ - 53)),
        ("增压压簧", (-14, 0, BZ - 40)),
        ("恒力弹簧 ≈6 N", (18, 8, BZ - 42)),
        ("线性霍尔 + 磁铁（位移→刷压）", (14, -27, BZ - 49)),
        ("座板 = 弹簧座（R 滑台推动）", (0, 25, BZ + 30)),
        ("Γ 臂", (0, 41, BZ + 80)),
    ],
    "04_两套台架": [
        ("主台架：P0-1 / P0-3 / P0-4", (300, -350, 1300)),
        ("密封寿命工位：P0-2（24 h 连续）", (-1000, -190, 650)),
        ("工位 A：NBR 油封", (-1115, 0, 520)),
        ("工位 B：FKM 油封", (-885, 0, 520)),
        ("1 电机 + 5:1 同步带双柱同步", (-1000, 30, 280)),
    ],
}

# ---------- 渲染设置 ----------
scene.render.engine = "CYCLES"
prefs = bpy.context.preferences.addons["cycles"].preferences
try:
    prefs.compute_device_type = "METAL"; prefs.get_devices()
    for d in prefs.devices: d.use = True
    scene.cycles.device = "GPU"
except Exception as e:
    print("GPU 不可用，改用 CPU：", e)
final = MODE == "final"
scene.cycles.samples = 64 if final else 24
scene.cycles.use_denoising = True
scene.cycles.max_bounces = 8; scene.cycles.transparent_max_bounces = 24
scene.view_settings.view_transform = "AgX"; scene.view_settings.look = "AgX - Medium High Contrast"
scene.render.image_settings.file_format = "PNG"
scale = 1.0 if final else 0.4

HIDE = {"03_侧视": ["I 密封寿命工位", "F 电控"]}
meta = {}
for key, (cam, (w, h)) in cams.items():
    for c in coll.values(): c.hide_render = c.name in HIDE.get(key, [])
    scene.camera = cam
    scene.render.resolution_x = int(w * scale); scene.render.resolution_y = int(h * scale)
    scene.render.resolution_percentage = 100
    scene.render.filepath = os.path.join(OUT, f"{key}.png")
    bpy.ops.render.render(write_still=True)
    pts = []
    for label, p in anchors.get(key, []):
        co = world_to_camera_view(scene, cam, Vector(tuple(v * MM for v in p)))
        pts.append({"label": label, "u": co.x, "v": 1 - co.y, "depth": co.z})
    meta[key] = {"w": scene.render.resolution_x, "h": scene.render.resolution_y, "anchors": pts}
with open(os.path.join(OUT, "anchors.json"), "w", encoding="utf-8") as f:
    json.dump(meta, f, ensure_ascii=False, indent=1)

for c in coll.values(): c.hide_render = False
if final:
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "G0试验台.blend"))
    # glTF 只认 Principled：透明件换成带透明度的 Principled 再导出
    for key, alpha in (("acrylic", 0.18), ("cover", 0.15), ("water", 0.45), ("slurry", 0.6), ("ppbox", 0.3), ("tube", 0.5), ("cup", 0.35)):
        m = M[key]; tint = next(n for n in m.node_tree.nodes if n.type == "BSDF_TRANSPARENT").inputs[0].default_value[:3]
        nt = m.node_tree; nt.nodes.clear()
        out = nt.nodes.new("ShaderNodeOutputMaterial"); b = nt.nodes.new("ShaderNodeBsdfPrincipled")
        b.inputs["Base Color"].default_value = (*tint, 1); b.inputs["Alpha"].default_value = alpha; b.inputs["Roughness"].default_value = 0.05
        nt.links.new(b.outputs[0], out.inputs[0])
    for o in scene.objects:
        o.select_set(o.type in {"MESH", "CURVE"} and o.name != "地面")
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "G0试验台.glb"), use_selection=True, export_apply=True)
print("DONE", MODE)
