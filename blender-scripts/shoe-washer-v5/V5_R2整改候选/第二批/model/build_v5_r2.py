# V5 洗鞋机 · R2 候选模型（由 build_v5_model.py 复制修改：M1 分级恒力、M2 回撤钩/拨叉、M3 后限位霍尔、M4 竖向铰接托板、M5 联轴器移入干区、M6 Z 制动器、M7 C 形刷头；C06 取消）
# V5 洗鞋机 · 概念 3D 模型（Blender 4.5），格式对齐 V4：
#   零件名 = V5 BOM 零件号 + 名称；示意鞋 X01/X02 不在 BOM 内；A10、G07、H、I 类不建模
#   渲染：整机外观 / 半透明内部 / 内部爆炸（白底、平涂、深色描边）
#   导出：GLB（m，Y 向上）、OBJ+MTL（mm，Z 向上，按零件分组）、STL（mm，整机单一网格）
# 用法：Blender -b -P build_v5_model.py -- <输出目录> [preview|final]
# 坐标（mm）：X 宽（左 −/右 +），Y 深（前 −/后 +），Z 高；原点在底座底面中心
import bpy, bmesh, math, os, sys
from mathutils import Vector, Matrix

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
OUT = argv[0] if argv else os.path.dirname(os.path.abspath(__file__))
MODE = argv[1] if len(argv) > 1 else "preview"
os.makedirs(OUT, exist_ok=True)
MM = 0.001
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
COLL = {}
GROUP = {}          # 零件 → 爆炸分组

def collection(name):
    if name not in COLL:
        c = bpy.data.collections.new(name); scene.collection.children.link(c); COLL[name] = c
    return COLL[name]

def place(o, cname, group):
    for c in list(o.users_collection): c.objects.unlink(o)
    collection(cname).objects.link(o)
    GROUP[o.name] = group
    return o

# ---------- 材质（V4 风格：平涂、低高光） ----------
MATS = {}
def mat(key, name, color, alpha=1.0, metal=0.0, rough=0.6):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Metallic"].default_value = metal
    b.inputs["Roughness"].default_value = rough
    b.inputs["Specular IOR Level"].default_value = 0.25
    b.inputs["Alpha"].default_value = alpha
    m.diffuse_color = (*color, alpha)
    if alpha < 1: m.surface_render_method = "BLENDED"
    MATS[key] = m
    return m

for k, n, c, *rest in [
    ("shell", "外壳浅灰", (0.70, 0.71, 0.72)),
    ("base", "底座深灰蓝", (0.24, 0.27, 0.32)),
    ("cavity", "腔体 PP 浅灰", (0.62, 0.65, 0.68)),
    ("lid", "茶色 PC", (0.36, 0.25, 0.16), 0.55),
    ("panel", "面板黑", (0.03, 0.035, 0.04)),
    ("key", "按键白", (0.85, 0.86, 0.87)),
    ("led", "进度灯蓝", (0.15, 0.45, 0.85)),
    ("motor", "电机黑", (0.06, 0.06, 0.07)),
    ("alu", "铝件", (0.55, 0.57, 0.60), 1.0, 0.6, 0.4),
    ("steel", "不锈钢", (0.72, 0.73, 0.75), 1.0, 0.8, 0.3),
    ("carriage", "滑架深灰", (0.24, 0.27, 0.31)),
    ("pom", "POM 白", (0.86, 0.86, 0.83)),
    ("post", "鞋撑 PP+GF 深灰", (0.30, 0.32, 0.35)),
    ("brush", "刷背青绿", (0.06, 0.42, 0.45)),
    ("soft", "软毛白", (0.90, 0.90, 0.86)),
    ("hard", "硬毛琥珀", (0.78, 0.48, 0.12)),
    ("spring", "压簧红", (0.70, 0.12, 0.10)),
    ("cfs", "恒力弹簧紫", (0.42, 0.30, 0.62)),
    ("hall", "霍尔黑", (0.05, 0.05, 0.06)),
    ("magnet", "磁铁红", (0.80, 0.15, 0.12)),
    ("tank", "水箱浅蓝", (0.55, 0.72, 0.88), 0.7),
    ("pp_blue", "喷淋条蓝", (0.35, 0.55, 0.78)),
    ("pump", "泵蓝", (0.14, 0.28, 0.52)),
    ("ptc", "PTC 橙", (0.72, 0.40, 0.14)),
    ("pcb", "PCB 绿", (0.12, 0.42, 0.22)),
    ("chip", "器件黑", (0.08, 0.09, 0.09)),
    ("psu", "电源灰", (0.60, 0.61, 0.62)),
    ("tube", "硅胶管", (0.80, 0.86, 0.90)),
    ("cable", "线缆黑", (0.08, 0.08, 0.09)),
    ("upper", "鞋面灰白", (0.80, 0.81, 0.84)),
    ("midsole", "中底白", (0.93, 0.93, 0.91)),
    ("outsole", "大底深灰", (0.22, 0.23, 0.25)),
    ("collar", "鞋口橙", (0.88, 0.50, 0.12)),
    ("felt", "附件 TPE 灰", (0.45, 0.47, 0.50)),
]:
    mat(k, n, c, *rest)
SHELL_MATS = ["shell", "base", "cavity", "lid", "panel", "key", "led"]

# ---------- 几何工具 ----------
def _new(name, me, mkey):
    o = bpy.data.objects.new(name, me); scene.collection.objects.link(o)
    me.materials.append(MATS[mkey])
    return o

def box(name, x0, x1, y0, y1, z0, z1, mkey):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=(abs(x1 - x0) * MM, abs(y1 - y0) * MM, abs(z1 - z0) * MM), verts=bm.verts)
    bmesh.ops.translate(bm, vec=((x0 + x1) / 2 * MM, (y0 + y1) / 2 * MM, (z0 + z1) / 2 * MM), verts=bm.verts)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    return _new(name, me, mkey)

def cyl(name, r, a0, a1, p, q, mkey, axis="Z", seg=40, r2=None):
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r * MM, radius2=(r2 if r2 is not None else r) * MM, depth=abs(a1 - a0) * MM)
    c = (a0 + a1) / 2
    if axis == "Z":
        bmesh.ops.translate(bm, vec=(p * MM, q * MM, c * MM), verts=bm.verts)
    elif axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "Y"), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(c * MM, p * MM, q * MM), verts=bm.verts)
    else:
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(math.pi / 2, 3, "X"), verts=bm.verts)
        bmesh.ops.translate(bm, vec=(p * MM, c * MM, q * MM), verts=bm.verts)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for f in me.polygons: f.use_smooth = len(f.vertices) == 4
    return _new(name, me, mkey)

def ring(name, r_in, r_out, z0, z1, x, y, mkey, seg=48):
    bm = bmesh.new()
    pts = []
    for z in (z0, z1):
        for r in (r_out, r_in):
            pts.append([bm.verts.new(((x + r * math.cos(2 * math.pi * i / seg)) * MM, (y + r * math.sin(2 * math.pi * i / seg)) * MM, z * MM)) for i in range(seg)])
    ob, ib, ot, it = pts
    for i in range(seg):
        j = (i + 1) % seg
        bm.faces.new((ob[i], ob[j], ot[j], ot[i])); bm.faces.new((ib[j], ib[i], it[i], it[j]))
        bm.faces.new((ob[j], ob[i], ib[i], ib[j])); bm.faces.new((ot[i], ot[j], it[j], it[i]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for f in me.polygons: f.use_smooth = True
    return _new(name, me, mkey)

def prism(name, pts_yz, x0, x1, mkey):
    # 侧板等：在 Y-Z 平面给轮廓，沿 X 挤出
    bm = bmesh.new()
    a = [bm.verts.new((x0 * MM, y * MM, z * MM)) for y, z in pts_yz]
    b = [bm.verts.new((x1 * MM, y * MM, z * MM)) for y, z in pts_yz]
    bm.faces.new(a[::-1]); bm.faces.new(b)
    n = len(pts_yz)
    for i in range(n):
        bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    return _new(name, me, mkey)

def curve_mesh(name, pts, r, mkey, kind="POLY"):
    cu = bpy.data.curves.new(name, "CURVE"); cu.dimensions = "3D"
    sp = cu.splines.new(kind); sp.points.add(len(pts) - 1)
    for p, q in zip(sp.points, pts): p.co = (q[0] * MM, q[1] * MM, q[2] * MM, 1)
    if kind == "NURBS": sp.use_endpoint_u = True; sp.order_u = 3
    cu.bevel_depth = r * MM; cu.bevel_resolution = 3; cu.use_fill_caps = True
    o = bpy.data.objects.new(name, cu); scene.collection.objects.link(o)
    bpy.context.view_layer.update()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(bpy.context.evaluated_depsgraph_get()))
    bpy.data.objects.remove(o); bpy.data.curves.remove(cu)
    for f in me.polygons: f.use_smooth = True
    me.materials.clear()
    return _new(name, me, mkey)

def helix(name, x, y0, y1, z, r, wire, turns, mkey):
    n = int(turns * 24)
    pts = [(x + r * math.cos(2 * math.pi * turns * i / n), y0 + (y1 - y0) * i / n, z + r * math.sin(2 * math.pi * turns * i / n)) for i in range(n + 1)]
    return curve_mesh(name, pts, wire, mkey, "NURBS")

def belt_loop(name, circles, z0, z1, t, mkey, seg=96):
    # 多个带轮外切的闭合同步带：按相同角度采样，取外圈凸包，内圈同角度缩 t
    pts = []
    for ci, (cx, cy, r) in enumerate(circles):
        for k in range(seg):
            a = 2 * math.pi * k / seg
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a), ci, a))
    P = sorted(pts, key=lambda p: (p[0], p[1]))
    def cross(o, a, b): return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    lower, upper = [], []
    for p in P:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0: lower.pop()
        lower.append(p)
    for p in reversed(P):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0: upper.pop()
        upper.append(p)
    hull = lower[:-1] + upper[:-1]
    bm = bmesh.new()
    def V(x, y, z): return bm.verts.new((x * MM, y * MM, z * MM))
    ob, ot, ib, it = [], [], [], []
    for x, y, ci, a in hull:
        cx, cy, r = circles[ci]
        xi, yi = cx + (r - t) * math.cos(a), cy + (r - t) * math.sin(a)
        ob.append(V(x, y, z0)); ot.append(V(x, y, z1)); ib.append(V(xi, yi, z0)); it.append(V(xi, yi, z1))
    n = len(hull)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((ob[i], ob[j], ot[j], ot[i])); bm.faces.new((ib[j], ib[i], it[i], it[j]))
        bm.faces.new((ob[j], ob[i], ib[i], ib[j])); bm.faces.new((ot[i], ot[j], it[j], it[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    return _new(name, me, mkey)

def join(name, objs, cname, group):
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs: o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1: bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = name; o.data.name = name
    return place(o, cname, group)

def part(name, objs, group, cname=None):
    return join(name, objs if isinstance(objs, list) else [objs], cname or ("壳体" if group == "shell" else "内部"), group)

# ---------- 示意鞋（45 码外形，与 V4 示意鞋同口径） ----------
FOOT = [(0, 0), (3, 20), (12, 30), (35, 34), (80, 33), (125, 30), (175, 41), (210, 48), (240, 47), (265, 38), (280, 24), (288, 10), (290, 0)]
L_SHOE = 290.0
def half_width(x):
    x = max(0.0, min(L_SHOE, x))
    for (xa, wa), (xb, wb) in zip(FOOT, FOOT[1:]):
        if xa <= x <= xb:
            t = (x - xa) / (xb - xa); t = t * t * (3 - 2 * t)
            return wa + (wb - wa) * t
    return 0.0

def slab(name, z0, z1, inset, mkey):
    n = 120
    right = [(L_SHOE * i / n, half_width(L_SHOE * i / n)) for i in range(n + 1)]
    pts = right + [(x, -w) for x, w in reversed(right[1:-1])]
    pts = [(x, (w - math.copysign(inset, w)) if abs(w) > inset else 0.0) for x, w in pts]
    bm = bmesh.new()
    vb = [bm.verts.new((x * MM, y * MM, z0 * MM)) for x, y in pts]
    vt = [bm.verts.new((x * MM, y * MM, z1 * MM)) for x, y in pts]
    bm.faces.new(vb[::-1]); bm.faces.new(vt)
    for i in range(len(pts)):
        j = (i + 1) % len(pts)
        bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for f in me.polygons: f.use_smooth = len(f.vertices) == 4
    return _new(name, me, mkey)

def upper(name, mkey):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=64, v_segments=32, radius=1.0)
    for v in bm.verts:
        nx, ny, nz = v.co
        x = 145 + 147 * nx
        y = ny * half_width(x) * 0.97
        hx = 82 if x < 120 else 82 - (x - 120) * 0.22
        z = 30 + max(0.0, nz) * hx
        v.co = (x * MM, y * MM, z * MM)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    for f in me.polygons: f.use_smooth = True
    return _new(name, me, mkey)

def shoe(name, M):
    objs = [slab(name + "_大底", 0, 8, 0, "outsole"), slab(name + "_中底", 8, 30, 0.6, "midsole"), upper(name + "_鞋面", "upper")]
    disc = cyl(name + "_鞋口", 1, 0, 1, 0, 0, "collar")
    disc.data.transform(Matrix.Diagonal((40, 24, 6, 1)))
    disc.data.transform(Matrix.Translation((72 * MM, 0, 110 * MM)))
    objs.append(disc)
    for o in objs: o.data.transform(M)
    return objs

# =============== 尺寸基准 ===============
W2, D2 = 260, 210            # 外形半宽、半深
H_BASE, FLOOR, TOP_CAV, H_ALL = 100, 110, 600, 710
DRY_Y0 = 30                  # 顶部干区从 Y=30 往后
PX, PY = 115, -40            # 两鞋撑：X=±115（中心距 230），Y=−40
HUB_TOP = 196
HEEL_Z = HUB_TOP + 70        # 鞋跟底端离轮毂 70 mm，留给下沿上翻毛
ZAX_Y = 172                  # Z 轴（丝杠、光轴、六角轴）所在 Y
BZ = 400                     # 刷头中心高度（示意位置：中段大底）；行程约 300～526，上限受干区底板限制
SOLE_Y = PY + 50             # 大底面 Y=10（朝后）

# =============== A 外观与结构 ===============
ab = [box("_底板", -W2, W2, -D2, D2, 0, 3, "base"),
      box("_前", -W2, W2, -D2, -D2 + 3, 0, H_BASE, "base"), box("_后", -W2, W2, D2 - 3, D2, 0, H_BASE, "base"),
      box("_左", -W2, -W2 + 3, -D2, D2, 0, H_BASE, "base"), box("_右", W2 - 3, W2, -D2, D2, 0, H_BASE, "base")]
part("A01 底座（底部电气舱壳体）", ab, "base")

cv = [box("_腔底", -233.5, 233.5, -198.5, 193.5, FLOOR - 3.5, FLOOR, "cavity"),
      box("_前壁", -233.5, 233.5, -198.5, -195, FLOOR, TOP_CAV, "cavity"),
      box("_后壁", -233.5, 233.5, 190, 193.5, FLOOR, TOP_CAV, "cavity"),
      box("_左壁", -233.5, -230, -198.5, 193.5, FLOOR, TOP_CAV, "cavity"),
      box("_右壁", 230, 233.5, -198.5, 193.5, FLOOR, TOP_CAV, "cavity"),
      box("_溢流堰", -230, 230, 186, 190, TOP_CAV - 60, TOP_CAV - 50, "cavity")]
for sx in (-1, 1):
    cv.append(cyl("_立管凸台", 20, FLOOR, FLOOR + 60, sx * PX, PY, "cavity"))
part("A02 立式洗涤腔体", cv, "chamber", "壳体")

prof = [(-D2, H_BASE), (D2, H_BASE), (D2, H_ALL), (DRY_Y0, H_ALL), (DRY_Y0, TOP_CAV), (-D2, TOP_CAV)]
part("A03 外壳侧板 左", prism("_", prof, -W2, -W2 + 5, "shell"), "shell")
part("A03 外壳侧板 右", prism("_", prof, W2 - 5, W2, "shell"), "shell")
part("A04 顶部干区罩", [box("_顶", -W2 + 5, W2 - 5, DRY_Y0, D2 - 5, H_ALL - 4, H_ALL, "shell"),
                        box("_台阶面", -W2 + 5, W2 - 5, DRY_Y0, DRY_Y0 + 4, TOP_CAV, H_ALL, "shell"),
                        box("_接水底板", -230, 230, DRY_Y0 + 4, 190, TOP_CAV, TOP_CAV + 4, "shell")], "shell")
part("A05 顶开翻盖（茶色 PC）", box("_", -W2 + 5, W2 - 5, -D2 + 2, DRY_Y0 - 2, TOP_CAV, TOP_CAV + 5, "lid"), "shell")
for sx, nm in ((-1, "左"), (1, "右")):
    part(f"A06 翻盖铰链 {nm}", [cyl("_", 6, sx * 150 - 25, sx * 150 + 25, DRY_Y0 - 4, TOP_CAV + 6, "alu", axis="X")], "shell")
for k, (sx, sy) in enumerate(((-1, -1), (1, -1), (-1, 1), (1, 1)), 1):
    part(f"A07 减振脚垫 {k}", cyl("_", 20, -12, 0, sx * (W2 - 40), sy * (D2 - 40), "motor"), "base")
part("A08 后盖板 / 水箱仓", box("_", -W2 + 5, W2 - 5, D2 - 5, D2, H_BASE, H_ALL - 4, "shell"), "shell")
part("A09 前面板", box("_", -W2 + 5, W2 - 5, -D2, -D2 + 5, H_BASE, TOP_CAV, "shell"), "shell")

# =============== B 运动系统 ===============
part("B01 旋转电机 42 步进", [box("_", -21, 21, -116, -74, 8, 48, "motor"), cyl("_轴", 2.5, 48, 70, 0, -95, "steel")], "bay")
bl = [belt_loop("_带", [(-PX, PY, 26.8), (PX, PY, 26.8), (0, -95, 6.8)], 70.5, 77, 1.6, "motor"),
      cyl("_16T", 6, 70, 78, 0, -95, "alu")]
for sx in (-1, 1): bl.append(cyl("_80T", 26, 70, 78, sx * PX, PY, "alu"))
part("B02 旋转同步带组（GT2 5:1）", bl, "bay")
for sx, nm in ((-1, "左"), (1, "右")):
    part(f"B03 鞋撑转轴组件 {nm}", [cyl("_轴", 5, 60, HUB_TOP - 10, sx * PX, PY, "steel"),
                                   box("_轴承座", sx * PX - 28, sx * PX + 28, PY - 20, PY + 20, 82, 100, "alu"),
                                   cyl("_油封", 9, FLOOR + 56, FLOOR + 60, sx * PX, PY, "motor")], "posts")
part("B04 Z 轴电机 42 步进（上移）", [box("_", -21, 21, ZAX_Y - 21, ZAX_Y + 21, TOP_CAV + 28, TOP_CAV + 62, "motor")], "top")
part("B10 Z 断电制动器", [box("_", -20, 20, ZAX_Y - 20, ZAX_Y + 20, TOP_CAV + 62, TOP_CAV + 80, "chip")], "top")
part("B05 Z 轴丝杠组（T8，联轴器在干区）", [cyl("_丝杠", 4, FLOOR + 6, TOP_CAV + 10, 0, ZAX_Y, "steel"),
                              ring("_穿板唇封", 4.2, 12, TOP_CAV + 4, TOP_CAV + 9, 0, ZAX_Y, "motor"),
                              box("_下轴承", -10, 10, ZAX_Y - 10, ZAX_Y + 10, FLOOR, FLOOR + 8, "pom"),
                              cyl("_联轴器", 9, TOP_CAV + 10, TOP_CAV + 28, 0, ZAX_Y, "alu")], "motion")
for sx, nm in ((-1, "左"), (1, "右")):
    part(f"B06 Z 导向光轴 {nm}", cyl("_", 4, FLOOR, TOP_CAV, sx * 70, ZAX_Y, "steel"), "motion")
part("B07 Z 滑架", [box("_", -180, 180, 150, 186, BZ + 30, BZ + 70, "carriage"),
                   cyl("_螺母", 11, BZ + 30, BZ + 70, 0, ZAX_Y, "pom")], "motion")
part("B08 旋转零位霍尔", box("_", PX + 30, PX + 40, PY - 5, PY + 5, FLOOR + 4, FLOOR + 14, "hall"), "posts")
part("B09 滑架信号扁平线", box("_", 120, 140, 186, 187.5, BZ + 70, TOP_CAV, "cable"), "motion")

# =============== C 刷压模块 ===============
part("C01 预紧电机 N20", [box("_", -41, -29, ZAX_Y - 6, ZAX_Y + 6, TOP_CAV + 4, TOP_CAV + 34, "motor")], "top")
cc = [cyl("_六角轴", 4, FLOOR + 6, TOP_CAV, -35, ZAX_Y, "steel", seg=6),
      cyl("_小丝杠", 3, 112, 150, -35, BZ + 65, "steel", axis="Y"),
      box("_增压簧座横梁", -150, 150, 112, 120, BZ + 60, BZ + 70, "alu")]
for sx in (-1, 1): cc.append(box("_簧座耳", sx * PX - 14, sx * PX - 2, 112, 120, BZ + 50, BZ + 60, "alu"))
part("C02 预紧传动（六角轴+横梁）", cc, "motion")
for sx, nm in ((-1, "左"), (1, "右")):
    x = sx * PX
    part(f"C03 径向滑块 {nm}", [box("_燕尾导轨", x - 10, x + 10, 60, 150, BZ + 38, BZ + 46, "pom"),
                              box("_滑块", x - 14, x + 14, 62, 92, BZ + 46, BZ + 58, "pom")], "motion")
    part(f"C04 恒力弹簧组 A-B-C {nm}", [cyl("_A卷", 10, BZ + 44, BZ + 52, x + 30, 130, "cfs"),
                              box("_A带", x + 20, x + 20.6, 92, 130, BZ + 44, BZ + 52, "cfs"),
                              cyl("_B卷", 10, BZ + 28, BZ + 36, x + 30, 130, "cfs"),
                              box("_B带", x + 20, x + 20.6, 92, 130, BZ + 28, BZ + 36, "cfs"),
                              cyl("_C卷", 10, BZ + 44, BZ + 52, x - 32, 132, "cfs"),
                              box("_C带", x - 22.6, x - 22, 92, 132, BZ + 44, BZ + 52, "cfs")], "motion")
    cb = [box("_快换座", x - 10, x + 10, 43, 62, BZ + 46, BZ + 58, "brush"),
          box("_刷背板", x - 20, x + 20, SOLE_Y + 25, SOLE_Y + 33, BZ - 66, BZ + 58, "brush"),
          box("_软毛左", x - 20, x - 8, SOLE_Y, SOLE_Y + 25, BZ - 26, BZ + 26, "soft"),
          box("_软毛右", x + 8, x + 20, SOLE_Y, SOLE_Y + 25, BZ - 26, BZ + 26, "soft"),
          box("_硬毛", x - 5, x + 5, SOLE_Y + 3, SOLE_Y + 25, BZ - 26, BZ + 26, "hard"),
          box("_下沿托板", x - 20, x + 20, SOLE_Y, SOLE_Y + 25, BZ - 66, BZ - 60, "brush"),
          box("_上翻毛", x - 18, x + 18, SOLE_Y + 2, SOLE_Y + 23, BZ - 60, BZ - 42, "soft"),
          box("_上沿托板", x - 20, x + 20, SOLE_Y, SOLE_Y + 25, BZ + 52, BZ + 58, "brush"),
          box("_顶部端刷（向下）", x - 18, x + 18, SOLE_Y + 2, SOLE_Y + 23, BZ + 34, BZ + 52, "soft")]
    part(f"C05 C 形双排刷头 {nm}", cb, "motion")
    part(f"C09 换档拨叉+回撤钩 {nm}", [box("_拨叉", x - 16, x - 12, 96, 112, BZ + 56, BZ + 62, "alu"),
                                     box("_钩臂", x - 21, x - 18, 58, 112, BZ + 50, BZ + 56, "steel"),
                                     box("_钩头", x - 21, x - 14, 57, 60, BZ + 50, BZ + 56, "steel"),
                                     box("_滑块凸耳", x - 18, x - 14, 62, 66, BZ + 48, BZ + 56, "pom")], "motion")
    part(f"C10 后限位+退刷到位霍尔 {nm}", [box("_后限位", x - 10, x + 10, 142, 148, BZ + 46, BZ + 52, "hall"),
                                         box("_到位霍尔", x + 11, x + 16, 134, 141, BZ + 46, BZ + 52, "hall")], "motion")
    part(f"C11 竖向铰接托板组件 {nm}", [cyl("_铰销", 2.5, x - 21, x + 21, SOLE_Y + 28, BZ - 63, "steel", axis="X"),
                                      box("_限力簧座", x + 20, x + 27, SOLE_Y + 25, SOLE_Y + 33, BZ - 72, BZ - 58, "chip")], "motion")
    part(f"C07 刷头位移霍尔 {nm}", [box("_霍尔", x + 10, x + 16, 96, 106, BZ + 38, BZ + 46, "hall"),
                                 cyl("_磁铁", 3, x + 14, x + 17, 86, BZ + 52, "magnet", axis="X")], "motion")
    part(f"C08 滑块限位块 {nm}", box("_", x - 6, x + 6, 56, 60, BZ + 46, BZ + 52, "hall"), "motion")

# =============== D 鞋定位 + 示意鞋 ===============
R = Matrix(((0, -1, 0, 0), (0, 0, -1, 0), (1, 0, 0, 0), (0, 0, 0, 1)))
for sx, nm, xn in ((-1, "左", "X01 示意鞋 左"), (1, "右", "X02 示意鞋 右")):
    x = sx * PX
    arm_y = PY - 80                     # 撑臂离轴心 80，转一圈不碰中隔板和侧壁
    part(f"D01 立式鞋撑柱 {nm}", [ring("_迷宫伞罩", 24, 30, FLOOR + 38, HUB_TOP - 10, x, PY, "post"),
                                 cyl("_轮毂", 30, HUB_TOP - 10, HUB_TOP, x, PY, "post"),
                                 cyl("_柱", 15, HUB_TOP, HUB_TOP + 10, x, PY, "post"),
                                 curve_mesh("_撑臂", [(x, PY, HUB_TOP + 5), (x, arm_y, HUB_TOP + 5), (x, arm_y, HEEL_Z + 78), (x, PY - 32, HEEL_Z + 78)], 7, "post")], "posts")
    part(f"D02 鞋撑附件 M 码 {nm}", [box("_鞋口块", x - 22, x + 22, PY - 70, PY - 30, HEEL_Z + 66, HEEL_Z + 90, "felt"),
                                    box("_内撑", x - 8, x + 8, PY - 20, PY + 10, HEEL_Z + 20, HEEL_Z + 250, "felt")], "posts")
    T = Matrix.Translation((x * MM, (PY + 50) * MM, HEEL_Z * MM))
    part(xn, shoe("_", T @ R), "posts")
part("D03 中隔板（防串水）", box("_", -1.5, 1.5, -195, 60, FLOOR, 420, "cavity"), "chamber", "内部")

# =============== E 水路 ===============
part("E01 清水箱 5 L（可拆）", [box("_后段", -250, -50, DRY_Y0 + 6, 190, TOP_CAV + 6, H_ALL - 6, "tank"),
                               box("_前段", -50, 135, DRY_Y0 + 6, 146, TOP_CAV + 6, H_ALL - 6, "tank"),
                               cyl("_加水盖", 18, H_ALL - 6, H_ALL + 6, -150, 90, "pom")], "top")
part("E02 进水电磁阀", [box("_", 140, 165, ZAX_Y - 12, ZAX_Y + 12, TOP_CAV + 4, TOP_CAV + 30, "motor"),
                       cyl("_接头", 5, 165, 180, ZAX_Y, TOP_CAV + 17, "alu", axis="X")], "top")
part("E03 循环泵（24 V 隔膜泵）", [cyl("_", 27, -220, -150, -150, 32, "pump", axis="X"), box("_座", -225, -145, -180, -120, 3, 8, "pump")], "bay")
part("E04 排水泵", [cyl("_", 24, 135, 200, -155, 30, "pump", axis="X"), box("_座", 130, 205, -182, -128, 3, 8, "pump")], "bay")
for sx, nm in ((-1, "左"), (1, "右")):
    sp = [cyl("_条", 8, FLOOR + 40, 540, sx * 200, 178, "pp_blue")]
    for z in (200, 280, 360, 440, 520):
        sp.append(cyl("_喷嘴", 4.5, 160, 170, sx * 200, z, "pom", axis="Y"))
    part(f"E05 固定竖向喷淋条 {nm}", sp, "chamber", "内部")
    part(f"E06 柱底对接喷嘴 {nm}", cyl("_", 5, FLOOR, FLOOR + 24, sx * PX + 24, PY - 10, "pom"), "chamber", "内部")
part("E07 洗涤剂投放杯", [box("_杯", 150, 230, DRY_Y0 + 10, 100, H_ALL - 30, H_ALL, "pom"), box("_盖", 152, 228, DRY_Y0 + 12, 98, H_ALL, H_ALL + 3, "key")], "top")
part("E08 200 目泵前滤网", [cyl("_", 22, 3, 85, -100, -150, "tube"), cyl("_盖", 24, 75, 88, -100, -150, "pp_blue")], "bay")
part("E09 沉砂盒（可拆）", box("_", -60, 60, -192, -150, FLOOR, FLOOR + 26, "pom"), "chamber", "内部")
part("E10 管路", [curve_mesh("_回水", [(-60, -170, FLOOR), (-60, -170, 95), (-100, -150, 95), (-100, -150, 88)], 5, "tube"),
                 curve_mesh("_泵入", [(-100, -150, 10), (-120, -150, 10), (-150, -150, 32), (-150, -180, 32)], 5, "tube"),
                 curve_mesh("_供水", [(-150, -120, 32), (-150, 60, 32), (-200, 160, 60), (-200, 178, FLOOR + 40)], 5, "tube"),
                 curve_mesh("_分流", [(-200, 170, 90), (200, 170, 90), (200, 178, FLOOR + 40)], 4, "tube")], "bay")
part("E11 排水软管", curve_mesh("_", [(168, -130, 30), (168, 150, 30), (168, D2 + 40, 30), (168, D2 + 90, -5)], 7, "tube"), "bay")

# =============== F 烘干 ===============
part("F01 PTC 加热器 400 W", box("_", -40, 40, 118, 138, 18, 78, "ptc"), "bay")
part("F02 离心风机 24 V", cyl("_", 30, -22, 22, 176, 48, "psu", axis="X"), "bay")   # 出风口朝前对着 PTC
part("F03 风道 + 止回风门", [box("_主风道", -130, 130, -10, 115, 46, 60, "cavity"),
                           cyl("_左升管", 12, 60, 100, -PX + 26, PY + 34, "cavity"), cyl("_右升管", 12, 60, 100, PX - 26, PY + 34, "cavity")], "bay")
slots = [box(f"_槽{i}", 125 + i * 17, 135 + i * 17, 125, 192, H_ALL, H_ALL + 1.5, "panel") for i in range(6)]
part("F04 排湿口格栅", slots, "shell")
part("F05 温控器 + 热熔断器", box("_", 44, 60, 122, 134, 50, 70, "chip"), "bay")

# =============== G 电气与控制 ===============
g1 = [box("_板", 70, 210, 50, 170, 10, 12, "pcb")]
for x0, y0, sx_, sy_, h in ((90, 70, 30, 25, 10), (140, 60, 20, 20, 6), (100, 120, 40, 30, 14), (170, 130, 25, 25, 8)):
    g1.append(box("_器件", x0, x0 + sx_, y0, y0 + sy_, 12, 12 + h, "chip"))
part("G01 主控板", g1, "bay")
part("G02 AC-DC 24 V 100 W 电源", box("_", -235, -75, 80, 170, 3, 43, "psu"), "bay")
g3 = [box("_面罩", -95, 95, -D2 - 2, -D2, 520, 585, "panel"), box("_进度灯", -60, 60, -D2 - 3, -D2 - 2, 570, 576, "led")]
for k, x in enumerate((-50, 0, 50)):
    g3.append(cyl("_键", 11, -D2 - 4, -D2 - 2, x, 545, "key", axis="Y"))
part("G03 按键面板 + 进度灯", g3, "shell")
part("G04 传感器包", [box("_漏水探针", -10, 10, -190, -180, 3, 8, "chip"), cyl("_溢水浮子", 9, FLOOR + 6, FLOOR + 26, 180, -150, "pom"),
                      box("_盖开关", 200, 215, DRY_Y0 - 14, DRY_Y0 - 4, TOP_CAV - 12, TOP_CAV - 2, "chip"),
                      cyl("_水位探针", 3, FLOOR, FLOOR + 40, -180, -150, "steel")], "bay")
part("G05 安全继电器", box("_", 220, 240, 60, 90, 12, 34, "chip"), "bay")
part("G06 电源线（三脚接地）", [curve_mesh("_", [(-200, D2 - 10, 50), (-200, D2 + 60, 50), (-200, D2 + 100, 18)], 4, "cable"),
                               box("_插头", -212, -188, D2 + 92, D2 + 108, -12, 18, "cable")], "bay")

# =============== 渲染：白底描边 ===============
for o in scene.objects:
    if o.type == "MESH": o.data.update()
try:
    scene.render.engine = "BLENDER_EEVEE_NEXT"
except TypeError:
    scene.render.engine = "BLENDER_EEVEE"
scene.view_settings.view_transform = "Standard"
scene.render.film_transparent = True
scene.render.use_freestyle = True
scene.render.line_thickness_mode = "ABSOLUTE"
scene.render.line_thickness = 1.25 if MODE == "final" else 0.8
world = bpy.data.worlds.new("世界"); scene.world = world; world.use_nodes = True
bg = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
bg.inputs[0].default_value = (1, 1, 1, 1); bg.inputs[1].default_value = 0.62
sd = bpy.data.lights.new("主光", "SUN"); sd.energy = 1.3; sd.angle = math.radians(25)
sun = bpy.data.objects.new("主光", sd); scene.collection.objects.link(sun)
sun.rotation_euler = (math.radians(42), 0, math.radians(38))
try:
    scene.eevee.use_shadows = True
except Exception:
    pass

base_vl = scene.view_layers[0]; base_vl.name = "全部"
def setup_freestyle(vl):
    fs = vl.freestyle_settings
    fs.crease_angle = math.radians(140)
    if not fs.linesets: fs.linesets.new("线")
    ls = fs.linesets[0]
    ls.select_by_visibility = True; ls.visibility = "VISIBLE"
    ls.select_silhouette = True; ls.select_border = True; ls.select_crease = True
    if ls.linestyle is None: ls.linestyle = bpy.data.linestyles.get("描边") or bpy.data.linestyles.new("描边")
    ls.linestyle.color = (0.10, 0.11, 0.13); ls.linestyle.thickness = 1.0
setup_freestyle(base_vl)
vl_in = scene.view_layers.new("内部"); setup_freestyle(vl_in)
vl_sh = scene.view_layers.new("壳体"); setup_freestyle(vl_sh)
vl_in.layer_collection.children["壳体"].exclude = True
vl_sh.layer_collection.children["内部"].exclude = True

def compositor(layers):
    scene.use_nodes = True
    nt = scene.node_tree; nt.nodes.clear()
    comp = nt.nodes.new("CompositorNodeComposite")
    prev = None
    for name in layers:
        rl = nt.nodes.new("CompositorNodeRLayers"); rl.layer = name
        ao = nt.nodes.new("CompositorNodeAlphaOver")
        if prev is None: ao.inputs[1].default_value = (1, 1, 1, 1)
        else: nt.links.new(prev, ao.inputs[1])
        nt.links.new(rl.outputs["Image"], ao.inputs[2])
        prev = ao.outputs[0]
    nt.links.new(prev, comp.inputs[0])

def camera(name, loc, target, lens):
    cd = bpy.data.cameras.new(name); cd.lens = lens; cd.clip_start = 0.05
    o = bpy.data.objects.new(name, cd); scene.collection.objects.link(o)
    o.location = loc
    o.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    return o

def render(key, cam, size, layers):
    for vl in scene.view_layers: vl.use = vl.name in layers
    compositor(layers)
    scene.camera = cam
    s = 1.0 if MODE == "final" else 0.5
    scene.render.resolution_x = int(size[0] * s); scene.render.resolution_y = int(size[1] * s)
    scene.render.filepath = os.path.join(OUT, f"渲染-{key}.png")
    bpy.ops.render.render(write_still=True)

cam_main = camera("相机 整机", (-1.50, -1.90, 1.32), (0.0, 0.0, 0.355), 62)
render("整机外观", cam_main, (1600, 1100), ["全部"])
cam_side = camera("相机 半透明", (1.95, -1.20, 1.30), (0.0, 0.02, 0.355), 62)
for k in SHELL_MATS:     # 外壳件半透明
    m = MATS[k]; b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    b.inputs["Alpha"].default_value = {"lid": 0.15, "cavity": 0.05}.get(k, 0.07); m.surface_render_method = "BLENDED"
    m.use_backface_culling = True
render("半透明内部", cam_side, (1600, 1100), ["内部", "壳体"])
for k in SHELL_MATS:
    m = MATS[k]; b = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    a = 0.55 if k == "lid" else 1.0
    b.inputs["Alpha"].default_value = a
    m.surface_render_method = "BLENDED" if a < 1 else "DITHERED"
    m.use_backface_culling = False

# =============== 导出（装配状态） ===============
if MODE == "final":
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "shoe-washer-v5.blend"))
    bpy.ops.object.select_all(action="DESELECT")
    for o in scene.objects:
        if o.type == "MESH": o.select_set(True)
    bpy.context.view_layer.objects.active = next(o for o in scene.objects if o.type == "MESH")
    bpy.ops.export_scene.gltf(filepath=os.path.join(OUT, "shoe-washer-v5.glb"), use_selection=True)
    bpy.ops.wm.obj_export(filepath=os.path.join(OUT, "shoe-washer-v5.obj"), export_selected_objects=True,
                          global_scale=1000.0, forward_axis="Y", up_axis="Z", export_materials=True,
                          export_object_groups=False, apply_modifiers=True)
    bpy.ops.wm.stl_export(filepath=os.path.join(OUT, "shoe-washer-v5.stl"), export_selected_objects=True,
                          global_scale=1000.0, forward_axis="Y", up_axis="Z", apply_modifiers=True, ascii_format=False)

# =============== 内部爆炸 ===============
OFF = {"base": (0, 0, -470), "bay": (0, 0, -250), "chamber": (0, 0, 0), "posts": (0, -30, 430),
       "motion": (0, 90, 690), "top": (0, 60, 1010)}
for o in scene.objects:
    if o.type != "MESH": continue
    g = GROUP.get(o.name)
    if g == "shell":
        o.hide_render = True
    elif g in OFF:
        dx, dy, dz = OFF[g]; o.location = (dx * MM, dy * MM, dz * MM)
# 爆炸图里腔体不透明，壳体集合只留 A02
cam_x = camera("相机 爆炸", (-2.35, -3.15, 2.30), (0.0, 0.05, 0.60), 56)
render("内部爆炸", cam_x, (1500, 1900), ["全部"])
print("DONE", MODE)
