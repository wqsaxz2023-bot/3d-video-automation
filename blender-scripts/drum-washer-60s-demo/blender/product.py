"""滚筒类产品（上下双筒 / 0.9kg 单滚筒）导入 Blender：GLB 零件 + 细节层 + 刚体校正 + 材质角色 + 门铰链/滚筒转轴。
与 Three.js 工程（双桶洗衣机_功能演示 / 单筒洗衣机_功能演示 web/js/product.js）的处理一一对应，沿用用户已确认的全部修正：
- GLB 来自用户 OBJ（双筒：洗衣机-0611-改_x_t.obj；单筒：洗衣机_stp_2.obj），节点 extras.source_group_id = 零件号；
- 细节层（双筒）：原始 OBJ 适度抽稀 + 高模法线的零件几何，按包围盒中心对齐后替换；
- corrections：对象级刚体矩阵（产品坐标，米）；hidden：用户要求隐藏的零件；
- 坐标：产品 (x, y, z)（Y 上、正面 +Z）→ Blender (x, -z, y)。不移动任何顶点（只做刚体变换）。
用法（在其他 Blender 脚本里）：  import product; P = product.load(ROOT, "twin" | "single")
"""
import bpy, json, math
from pathlib import Path
from mathutils import Vector, Matrix
import numpy as np

PROJ = Path("$HOME/Documents/ClaudeCodeProjects")
SRC = {
    "twin": {"dir": PROJ / "双桶洗衣机_功能演示/web", "label": "上下双筒"},
    "single": {"dir": PROJ / "单筒洗衣机_功能演示/web", "label": "0.9kg 单滚筒"},
}
GLB_MATERIAL_ROLE = {
    "Photo matched white cabinet": "body", "Dark door surround": "doorSurround", "Photo matched dark glossy door": "doorGlass",
    "Chrome edge": "chrome", "Rubber parts": "rubber", "Interior neutral metal": "interior",
}
C = Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))   # 产品 → Blender（绕 X +90°）
CI = C.inverted()


def P(x, y, z):
    return Vector((x, -z, y))


def srgb2lin(v):
    return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4


def rigid(c):
    """产品坐标下的刚体矩阵 → Blender 坐标"""
    if c["type"] in ("rotate_z", "rotate_y"):
        ax = Vector((0, 0, 1)) if c["type"] == "rotate_z" else Vector((0, 1, 0))
        ctr = Vector(c["center"])
        m = Matrix.Translation(ctr) @ Matrix.Rotation(math.radians(c["deg"]), 4, ax) @ Matrix.Translation(-ctr)
    elif c["type"] == "translate":
        m = Matrix.Translation(Vector(c["offset"]))
    elif c["type"] == "matrix":
        v = c["m"]; m = Matrix([v[0:4], v[4:8], v[8:12], v[12:16]])
    else:
        raise ValueError(c["type"])
    return C @ m @ CI


def _import(path):
    before = set(bpy.data.objects)
    kw = dict(filepath=str(path))
    try:
        bpy.ops.import_scene.gltf(**kw, merge_vertices=True)
    except TypeError:
        bpy.ops.import_scene.gltf(**kw)
    return [o for o in bpy.data.objects if o not in before]


def _collect_parts(objs):
    """source_group_id → 单个网格对象（多子网格的零件节点合并成一个对象，材质槽按原顺序）"""
    parts = {}
    for o in objs:
        if "source_group_id" not in o.keys():
            continue
        gid = int(o["source_group_id"])
        if gid in parts:
            continue
        if o.type == "MESH":
            parts[gid] = o
            continue
        meshes = [c for c in o.children_recursive if c.type == "MESH"]
        if not meshes:
            continue
        bpy.ops.object.select_all(action="DESELECT")
        for m in meshes:
            m.select_set(True)
        bpy.context.view_layer.objects.active = meshes[0]
        if len(meshes) > 1:
            bpy.ops.object.join()
        j = bpy.context.view_layer.objects.active
        for k in o.keys():
            j[k] = o[k]
        parts[gid] = j
    return parts


def _world_mesh(o):
    """对象的网格在世界坐标下的顶点数组"""
    me = o.data
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    M = np.array(o.matrix_world)
    return co @ M[:3, :3].T + M[:3, 3]


def load(ROOT, kind, variant=None, keep_hidden=False):
    S = SRC[kind]; W = S["dir"]
    PM = json.load(open(W / "config/parts_map.json"))
    glbs = PM["glb"] if isinstance(PM["glb"], list) else [PM["glb"]]
    objs = []
    for g in glbs:
        objs += _import(W / g)
    parts = _collect_parts(objs)
    n_exp = PM.get("part_count", 240)
    print(f"[{kind}] 零件 {len(parts)} / {n_exp}", flush=True)

    # ---- 细节层（替换几何，保持零件材质槽对应）----
    report = []
    det = (PM.get("variants", {}).get(variant, {}).get("detail") if variant else None) or PM.get("detail", [])
    for d in det:
        dobjs = _import(W / d)
        bpy.context.view_layer.update()
        for o in dobjs:
            if o.type != "MESH":
                continue
            name = o.name.split(".")[0]
            src = o.parent.name.split(".")[0] if (not name.startswith("g") and o.parent) else name
            if not (src.startswith("g") and src[1:].isdigit()):
                continue
            gid = int(src[1:])
            if gid not in parts:
                continue
            base = parts[gid]
            # 与 Three.js 工程完全一致：基础零件“局部”几何的包围盒 vs 细节零件“世界”几何的包围盒，按中心对齐后直接作为基础零件的局部几何，
            # 再由基础零件自身的节点变换（含 2026-10-06 已烘进 GLB 的门盖 −90° 等）摆放。
            me0 = base.data; bl = np.empty(len(me0.vertices) * 3); me0.vertices.foreach_get("co", bl); bl = bl.reshape(-1, 3)
            dw = _world_mesh(o)
            bs, ds = bl.max(0) - bl.min(0), dw.max(0) - dw.min(0)
            err = float(np.abs(bs - ds).max() * 1000)
            if err > 2.5:
                report.append((gid, "skip", round(err, 2))); continue
            off = (dw.max(0) + dw.min(0)) / 2 - (bl.max(0) + bl.min(0)) / 2
            me = o.data.copy()
            co = dw - off
            me.vertices.foreach_set("co", co.ravel())
            # 材质槽：细节子网格材质名 = 源材质标签 → 基础零件第 k 个子网格
            labels = list(base.get("source_material_labels", []))
            bmats = [s.material for s in base.material_slots]
            remap = []
            for s in o.material_slots:
                nm = s.material.name.split(".")[0] if s.material else ""
                k = 0 if len(bmats) == 1 else (labels.index(nm) if nm in labels else 0)
                remap.append(k)
            idx = np.empty(len(me.polygons), dtype=np.int32); me.polygons.foreach_get("material_index", idx)
            me.materials.clear()
            for m in bmats:
                me.materials.append(m)
            if remap:
                me.polygons.foreach_set("material_index", np.array(remap, dtype=np.int32)[np.clip(idx, 0, len(remap) - 1)])
            old = base.data; base.data = me; base["detail"] = True
            if old.users == 0:
                bpy.data.meshes.remove(old)
            report.append((gid, "ok", round(err, 2)))
        for o in dobjs:
            bpy.data.objects.remove(o, do_unlink=True)
    if report:
        print(f"[{kind}] 细节层", report, flush=True)

    # ---- 统一坐标：GLB = 产品绕 Y 转 180°；导入后再绕 Blender Z 转 180° → Blender (x, -z, y) ----
    R180 = Matrix.Rotation(math.pi, 4, "Z")
    for o in parts.values():
        mw = o.matrix_world.copy(); o.parent = None; o.matrix_world = R180 @ mw
    for o in list(bpy.data.objects):
        if o not in parts.values():
            bpy.data.objects.remove(o, do_unlink=True)
    # ---- 刚体校正 ----
    V = dict(PM)
    if variant and variant in PM.get("variants", {}):
        vv = PM["variants"][variant]; skip = set(vv.get("exclude_corrections", []))
        V["corrections"] = [c for c in PM.get("corrections", []) if c["id"] not in skip] + vv.get("corrections", [])
        for k in ("doors", "drums", "frame", "panel"):
            if k in vv: V[k] = vv[k]
    for c in V.get("corrections", []):
        M = rigid(c)
        for gid in c["ids"]:
            parts[gid].matrix_world = M @ parts[gid].matrix_world
    bpy.ops.object.select_all(action="DESELECT")
    for o in parts.values():
        o.select_set(True)
        if o.data.users > 1:
            o.data = o.data.copy()
    bpy.context.view_layer.objects.active = next(iter(parts.values()))
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    for gid, o in parts.items():
        o.name = f"g{gid}"

    # ---- 法线：折角 30°（不锈钢细节件保留高模传递法线）----
    keep = {i for r in ("steelPolished", "steelDiamond", "screw") for i in PM.get("roles", {}).get(r, {}).get("ids", [])}
    crease = math.radians(PM.get("normal_crease_deg", 30))
    for gid, o in parts.items():
        me = o.data
        if gid in keep and o.get("detail"):
            continue
        if PM.get("recompute_normals"):
            try:
                with bpy.context.temp_override(object=o, active_object=o, selected_objects=[o], selected_editable_objects=[o]):
                    bpy.ops.mesh.customdata_custom_splitnormals_clear()
            except Exception:
                pass
            try:
                me.shade_smooth(); me.set_sharp_from_angle(angle=crease)
            except Exception:
                for p in me.polygons: p.use_smooth = True

    # ---- 角色：按零件 + 子网格（GLB 材质名）----
    roleOf = {i: r for r, spec in PM.get("roles", {}).items() for i in spec.get("ids", [])}
    face_roles = {}
    for gid, o in parts.items():
        rs = []
        for k, s in enumerate(o.material_slots):
            gname = s.material.name.split(".")[0] if s.material else ""
            role = roleOf.get(gid) or GLB_MATERIAL_ROLE.get(gname) or "interior"
            for ov in PM.get("primitive_overrides", []):
                if ov["id"] == gid and ov["primitive"] == k:
                    role = ov["role"]
            if gid in roleOf and PM["roles"][roleOf[gid]].get("keep_glb_primitives") and GLB_MATERIAL_ROLE.get(gname):
                role = GLB_MATERIAL_ROLE[gname]
            rs.append(role)
        face_roles[gid] = rs or [roleOf.get(gid, "interior")]

    hidden = set() if keep_hidden else set(PM.get("hidden", {}).get("ids", []))
    for gid in hidden:
        if gid in parts:
            bpy.data.objects.remove(parts.pop(gid), do_unlink=True)
            face_roles.pop(gid, None)

    return {"kind": kind, "pm": PM, "V": V, "parts": parts, "roles": face_roles, "label": S["label"]}


def empty(name, loc, parent=None, size=0.05):
    e = bpy.data.objects.new(name, None); e.empty_display_size = size
    bpy.context.scene.collection.objects.link(e); e.location = loc
    if parent:
        e.parent = parent
    return e


def attach(o, parent):
    bpy.context.view_layer.update()
    mw = o.matrix_world.copy(); o.parent = parent; o.matrix_parent_inverse = parent.matrix_world.inverted(); o.matrix_world = mw


def rig(Pd):
    """产品根 → 门铰链（绕 Blender Z）/ 滚筒转轴（绕 Blender -Y）"""
    V, parts = Pd["V"], Pd["parts"]
    root = empty("PRODUCT_ROOT", (0, 0, 0))
    doors, drums = {}, {}
    for name, d in V["doors"].items():
        doors[name] = empty(f"DOOR_{name}", P(*d["hinge"]), root)
    for name, d in V["drums"].items():
        drums[name] = empty(f"DRUM_{name}", P(*d["center"]), root)
    bpy.context.view_layer.update()
    owner = {}
    for name, d in V["doors"].items():
        for i in d["parts"]: owner[i] = doors[name]
    for name, d in V["drums"].items():
        for i in d["parts"]: owner[i] = drums[name]
    for gid, o in parts.items():
        attach(o, owner.get(gid, root))
    Pd.update(root=root, doors=doors, drums=drums)
    return Pd


def door_angle(Pd, name, deg):
    d = Pd["V"]["doors"][name]
    return d.get("open_sign", -1) * math.radians(min(deg, d.get("max_deg", 105)))
