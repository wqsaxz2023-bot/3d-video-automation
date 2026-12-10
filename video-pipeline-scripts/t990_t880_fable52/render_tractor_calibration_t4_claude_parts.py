#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_tractor_calibration_t4_claude_parts.py
=============================================
T-990（经典绿）& T-880（经典红）12V 儿童电动拖拉机 + 可拆手动翻斗后斗
Stage 1 六机位定图 + 2x3 总览拼版（Blender 4.2.3 LTS / Colab T4 OptiX）

与 v8 参考脚本的本质区别：
  * 资产改用 assets_parts/ 下“按物理配件独立分件”的 GLB：每个 GLB 节点 = 一个原始 CAD 实体
    (STEP MANIFOLD_SOLID_BREP / BREP_WITH_VOIDS)，网格层面 100% 物理分离。
  * 材质严格按“独立对象名 -> 角色 -> 材质”逐件赋予，来源为 parts_color_manifest.json
    （缺失时回退到对象名内嵌的角色 token）。脚本中不存在任何坐标框 / 面片级改色代码。
  * GLB 已是标准 glTF Y-up，导入后即 Blender Z-up，地面 z=0，无需根节点旋转或包围盒抬升。
  * 05 翻斗：把独立的车箱对象（底板/侧板/端板/四角锁扣）挂到后铰链轴上的空物体，
    整体绕 Y 轴向车尾（-X）倾斜 28°，不改动任何顶点。
  * 后斗扁平占位轮已在 GLB 中删除；沿用 v8 已验证的 4 只中空胎纹轮胎 + 6 辐内凹轮毂盘。

用法（Colab）：
  blender -b -P render_tractor_calibration_t4_claude_parts.py -- \
      --assets-dir /content/assets_parts --outdir /content/out [--views all] [--samples 64] \
      [--res 1080x1920] [--device auto] [--manifest /content/assets_parts/parts_color_manifest.json]
"""

import argparse
import json
import math
import os
import re
import sys

import bpy
from mathutils import Vector

ALL_VIEWS = [
    "01_t990_green_hero_34",
    "02_t880_red_hero_34",
    "03_dual_t990_t880_lineup",
    "04_t990_cockpit_detail",
    "05_t990_trailer_dump_action",
    "06_t880_side_profile",
]

# ------------------------------------------------------------------------------------------------
# 角色 -> 材质（green = T-990 配色方案，red = T-880 配色方案）；与 manifest["role_material"] 一致，
# 仅在 manifest 缺失时作为内置回退。
# ------------------------------------------------------------------------------------------------
BUILTIN_ROLE_MATERIAL = {
    "hood": ("green_body", "red_body"),
    "rear_fender": ("green_body", "red_body"),
    "semicircle_side_panel": ("green_body", "red_body"),
    "semicircle_fender_arc": ("green_body", "red_body"),
    "front_counterweight": ("green_body", "red_body"),
    "trailer_bed": ("green_body", "red_body"),
    "body_lower_shell": ("charcoal", "charcoal"),
    "front_grille": ("charcoal", "charcoal"),
    "seat": ("charcoal", "charcoal"),
    "steering": ("charcoal", "charcoal"),
    "exhaust": ("charcoal", "charcoal"),
    "dashboard_console": ("charcoal", "charcoal"),
    "side_stripe_trim": ("charcoal", "charcoal"),
    "chassis_mech": ("charcoal", "charcoal"),
    "trailer_chassis": ("charcoal", "charcoal"),
    "footboard": ("step_grey", "step_grey"),
    "tire": ("tire_rubber", "tire_rubber"),
    "rim": ("rim_silver", "rim_gunmetal"),
    "headlight_lens": ("headlight_glass", "headlight_t880"),
    "headlight_reflector": ("chrome_reflector", "headlight_t880"),
    "headlight_lightbar": ("headlight_t880", "headlight_t880"),
    "hood_ornament": ("trim_chrome", "trim_chrome"),
    "fender_lamp": ("amber_reflector", "amber_reflector"),
    "trailer_latch": ("yellow_accent", "yellow_accent"),
    "trailer_hitch": ("yellow_accent", "yellow_accent"),
}
TRAILER_HUB_MATERIAL = {"green": "rim_silver", "red": "yellow_accent"}
TRAILER_WHEELS = [  # v8 已验证位置（世界坐标，挂车与主车同一原点）
    ("Trailer_Wheel_FL", (-1.333, -0.148, 0.098)),
    ("Trailer_Wheel_FR", (-1.333, 0.148, 0.098)),
    ("Trailer_Wheel_RL", (-1.564, -0.148, 0.098)),
    ("Trailer_Wheel_RR", (-1.564, 0.148, 0.098)),
]
DUMP_TILT_DEG = 28.0
SUFFIX_RE = re.compile(r"\.\d{3,}$")


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets-dir", required=True, help="directory containing t990.glb / t880.glb / trailer.glb")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--manifest", default=None, help="default: <assets-dir>/parts_color_manifest.json")
    ap.add_argument("--views", default="all")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--res", default="1080x1920")
    ap.add_argument("--device", default="auto")
    return ap.parse_args(argv)


# ------------------------------------------------------------------------------------------------
# manifest / role lookup
# ------------------------------------------------------------------------------------------------
class PartsCatalog:
    def __init__(self, manifest_path):
        self.manifest = None
        self.role_material = dict(BUILTIN_ROLE_MATERIAL)
        self.node_role = {}  # model -> {node: role}
        self.dump = None
        self.trailer_wheels = TRAILER_WHEELS
        if manifest_path and os.path.exists(manifest_path):
            with open(manifest_path, "r", encoding="utf-8") as fh:
                self.manifest = json.load(fh)
            for role, m in self.manifest.get("role_material", {}).items():
                self.role_material[role] = (m["green_scheme_T990"], m["red_scheme_T880"])
            for model, info in self.manifest["models"].items():
                self.node_role[model] = {p["node"]: p["role"] for p in info["parts"] if p.get("node")}
            tr = self.manifest["models"].get("trailer", {})
            self.dump = tr.get("dump")
            pw = tr.get("procedural_wheels", {}).get("positions_world")
            if pw:
                self.trailer_wheels = [(f"Trailer_Wheel_{k}", tuple(pw[k])) for k in ("FL", "FR", "RL", "RR")]
            print(f"[Manifest] {manifest_path}: " + ", ".join(f"{m}={len(v)} parts" for m, v in self.node_role.items()),
                  flush=True)
        else:
            print("[Manifest] not found -> using role tokens embedded in node names", flush=True)
        self._roles_by_len = sorted(self.role_material.keys(), key=len, reverse=True)

    def role_of(self, model, obj_name):
        node = SUFFIX_RE.sub("", obj_name)
        if model in self.node_role:
            return node, self.node_role[model].get(node)
        # fallback: "<MODEL>_<role>[_F|_R]_<L|R|C><nn>"
        body = node.split("_", 1)[1] if "_" in node else node
        for role in self._roles_by_len:
            if body.startswith(role + "_"):
                return node, role
        return node, None

    def material_key(self, role, scheme):
        pair = self.role_material[role]
        return pair[0] if scheme == "green" else pair[1]

    def tilt_nodes(self):
        if self.dump:
            return set(self.dump["tilt_nodes"])
        return None  # fallback resolved by role in style_trailer

    def dump_pivot(self):
        if self.dump:
            return Vector(self.dump["pivot_world"])
        return Vector((-1.667, 0.0, 0.2535))  # centre of the rear dump hinges


# ------------------------------------------------------------------------------------------------
# render setup / materials（沿用 v8 的已调校参数）
# ------------------------------------------------------------------------------------------------
def clear_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def setup_render(res_w, res_h, samples, device_pref):
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.samples = samples
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 6
    scene.cycles.transparent_max_bounces = 6
    scene.render.resolution_x = res_w
    scene.render.resolution_y = res_h
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGB"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        scene.view_settings.look = "None"
    scene.view_settings.exposure = 0.0

    prefs = bpy.context.preferences.addons["cycles"].preferences
    chosen = "CPU"
    order = ["OPTIX", "CUDA"] if device_pref == "auto" else [device_pref.upper()]
    for backend in order:
        if backend == "CPU":
            continue
        try:
            prefs.compute_device_type = backend
            prefs.get_devices()
            devs = [d for d in prefs.devices if d.type == backend]
            if devs:
                for d in prefs.devices:
                    d.use = (d.type == backend)
                scene.cycles.device = "GPU"
                chosen = backend
                break
        except Exception:
            pass
    if chosen == "CPU":
        scene.cycles.device = "CPU"
    print(f"[Render] Engine=CYCLES Device={chosen} Res={res_w}x{res_h} Samples={samples}", flush=True)


def make_mat(name, base_color, metallic=0.0, roughness=0.35, coat=0.0, ior=1.48, transmission=0.0,
             emission=None, emission_strength=3.0):
    if name in bpy.data.materials:
        return bpy.data.materials[name]
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (*base_color, 1.0)
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["IOR"].default_value = ior
    if "Coat Weight" in bsdf.inputs:
        bsdf.inputs["Coat Weight"].default_value = coat
        bsdf.inputs["Coat Roughness"].default_value = 0.08
    if "Transmission Weight" in bsdf.inputs and transmission > 0:
        bsdf.inputs["Transmission Weight"].default_value = transmission
    if emission is not None and "Emission Color" in bsdf.inputs:
        bsdf.inputs["Emission Color"].default_value = (*emission, 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def build_materials():
    return {
        "green_body": make_mat("Tractor_Green_Gloss", (0.014, 0.20, 0.022), metallic=0.03, roughness=0.20, coat=0.80),
        "red_body": make_mat("Tractor_Red_Gloss", (0.42, 0.009, 0.009), metallic=0.04, roughness=0.18, coat=0.85),
        "charcoal": make_mat("Chassis_Charcoal", (0.018, 0.019, 0.022), metallic=0.02, roughness=0.46, coat=0.06),
        "tire_rubber": make_mat("Tire_Rubber", (0.016, 0.017, 0.019), metallic=0.0, roughness=0.75),
        "rim_silver": make_mat("Rim_Silver_Grey", (0.40, 0.42, 0.46), metallic=0.80, roughness=0.25, coat=0.15),
        "rim_gunmetal": make_mat("Rim_Gunmetal_Grey", (0.18, 0.19, 0.21), metallic=0.78, roughness=0.26, coat=0.15),
        "step_grey": make_mat("Footboard_Grey", (0.36, 0.38, 0.42), metallic=0.30, roughness=0.40, coat=0.08),
        "yellow_accent": make_mat("Accent_Yellow", (0.86, 0.58, 0.01), metallic=0.0, roughness=0.28, coat=0.45),
        "headlight_glass": make_mat("Headlight_Clear_Glass", (0.96, 0.98, 1.0), metallic=0.0, roughness=0.04,
                                    ior=1.50, transmission=0.90),
        "chrome_reflector": make_mat("Headlight_Chrome_Reflector", (0.88, 0.90, 0.92), metallic=0.98, roughness=0.06,
                                     emission=(0.95, 0.96, 1.0), emission_strength=1.4),
        "headlight_t880": make_mat("Headlight_T880", (0.92, 0.95, 0.98), metallic=0.1, roughness=0.08,
                                   transmission=0.75, emission=(0.95, 0.96, 1.0), emission_strength=2.5),
        "amber_reflector": make_mat("Fender_Amber_Reflector", (0.95, 0.38, 0.02), metallic=0.0, roughness=0.15,
                                    coat=0.6, emission=(1.0, 0.45, 0.05), emission_strength=0.6),
        "trim_chrome": make_mat("Trim_Chrome", (0.80, 0.82, 0.85), metallic=0.95, roughness=0.12),
    }


# ------------------------------------------------------------------------------------------------
# import + per-part material assignment (by object name only)
# ------------------------------------------------------------------------------------------------
def import_parts_glb(filepath, collection_name, offset=(0.0, 0.0, 0.0)):
    col = bpy.data.collections.new(collection_name)
    bpy.context.scene.collection.children.link(col)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=filepath, import_shading="NORMALS")
    imported = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(f"{collection_name}_ROOT", None)
    col.objects.link(root)
    for o in imported:
        for c in list(o.users_collection):
            c.objects.unlink(o)
        col.objects.link(o)
        if o.parent is None:
            o.parent = root
    root.location = Vector(offset)  # GLB already Y-up with ground at z=0
    bpy.context.view_layer.update()
    meshes = [o for o in imported if o.type == "MESH"]
    print(f"[Import] {collection_name}: {len(meshes)} part objects from {os.path.basename(filepath)} @ {tuple(offset)}",
          flush=True)
    return root, meshes, col


def assign_part_materials(meshes, model, scheme, mats, catalog):
    """One CAD solid = one object = one material. No face-level or coordinate-based colouring."""
    stats, unknown, dropped = {}, [], []
    for o in meshes:
        node, role = catalog.role_of(model, o.name)
        if role is None:
            unknown.append(node)
            continue
        if role.startswith("DROP"):
            dropped.append(node)
            continue
        if o.data.users > 1:
            o.data = o.data.copy()
        key = catalog.material_key(role, scheme)
        o.data.materials.clear()
        o.data.materials.append(mats[key])
        o["part_role"] = role
        o["part_material"] = key
        stats.setdefault(f"{role}->{key}", []).append(node)
    if unknown:
        raise RuntimeError(f"[{model}] {len(unknown)} objects without a role in manifest: {unknown[:8]}")
    for o in [o for o in meshes if SUFFIX_RE.sub("", o.name) in dropped]:
        bpy.data.objects.remove(o, do_unlink=True)
    for k in sorted(stats):
        print(f"  [{model}/{scheme}] {k}: {len(stats[k])} parts", flush=True)
    return stats


# ------------------------------------------------------------------------------------------------
# 后斗：v8 已验证的中空胎纹轮胎 + 6 辐内凹轮毂（原样保留）
# ------------------------------------------------------------------------------------------------
def _relink(obj, col, parent):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    obj.parent = parent


def build_hollow_tire_ring(name, r_inner, r_outer, width, tire_mat, col, parent_empty):
    import bmesh  # only used to build the procedural tyre mesh, never to recolour CAD faces
    bm = bmesh.new()
    hw = width * 0.5
    profile = [
        (r_inner, -hw * 0.85),
        (r_outer - 0.008, -hw),
        (r_outer, -hw * 0.72),
        (r_outer, hw * 0.72),
        (r_outer - 0.008, hw),
        (r_inner, hw * 0.85),
    ]
    segs = 48
    rings = []
    for s in range(segs):
        ang = (2.0 * math.pi * s) / segs
        ca, sa = math.cos(ang), math.sin(ang)
        rings.append([bm.verts.new((r * ca, y, r * sa)) for (r, y) in profile])
    n_p = len(profile)
    for s in range(segs):
        r0, r1 = rings[s], rings[(s + 1) % segs]
        for p in range(n_p):
            p_next = (p + 1) % n_p
            bm.faces.new((r0[p], r0[p_next], r1[p_next], r1[p]))
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    col.objects.link(obj)
    obj.parent = parent_empty
    obj.data.materials.append(tire_mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    return obj


def create_trailer_wheel(name, world_loc, hub_mat, tire_mat, col, radius=0.098, width=0.068):
    wheel_empty = bpy.data.objects.new(name, None)
    col.objects.link(wheel_empty)
    wheel_empty.location = Vector(world_loc)
    hub_r = radius * 0.62
    tire_body_r = radius - 0.006
    build_hollow_tire_ring(f"{name}_TireRing", hub_r * 0.96, tire_body_r, width, tire_mat, col, wheel_empty)

    lug_count = 14
    for i in range(lug_count):
        ang = (2.0 * math.pi * i) / lug_count
        lx = math.cos(ang) * (radius - 0.004)
        lz = math.sin(ang) * (radius - 0.004)
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(lx, 0.0, lz))
        lug = bpy.context.active_object
        lug.name = f"{name}_Lug_{i}"
        lug.scale = (0.008, width * 0.90, 0.014)
        lug.rotation_euler = (0.0, -ang, 0.0)
        _relink(lug, col, wheel_empty)
        lug.data.materials.append(tire_mat)

    bpy.ops.mesh.primitive_cylinder_add(vertices=36, radius=hub_r, depth=width * 0.56,
                                        location=(0, 0, 0), rotation=(math.pi / 2.0, 0.0, 0.0))
    hub_dish = bpy.context.active_object
    hub_dish.name = f"{name}_HubDish"
    _relink(hub_dish, col, wheel_empty)
    hub_dish.data.materials.append(hub_mat)
    for p in hub_dish.data.polygons:
        p.use_smooth = True

    side_sign = 1.0 if world_loc[1] >= 0 else -1.0
    bpy.ops.mesh.primitive_torus_add(major_radius=hub_r * 0.92, minor_radius=0.007, major_segments=36,
                                     minor_segments=12, location=(0, side_sign * (width * 0.34), 0),
                                     rotation=(math.pi / 2.0, 0.0, 0.0))
    rim_lip = bpy.context.active_object
    rim_lip.name = f"{name}_RimLip"
    _relink(rim_lip, col, wheel_empty)
    rim_lip.data.materials.append(hub_mat)

    spoke_y = side_sign * (width * 0.31)
    for s in range(6):
        sang = (2.0 * math.pi * s) / 6.0
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(math.cos(sang) * (hub_r * 0.52), spoke_y,
                                                            math.sin(sang) * (hub_r * 0.52)))
        spoke = bpy.context.active_object
        spoke.name = f"{name}_Spoke_{s}"
        spoke.scale = (hub_r * 0.68, 0.010, 0.011)
        spoke.rotation_euler = (0.0, -sang, 0.0)
        _relink(spoke, col, wheel_empty)
        spoke.data.materials.append(hub_mat)

    cap_y = side_sign * (width * 0.36)
    bpy.ops.mesh.primitive_cylinder_add(vertices=24, radius=hub_r * 0.32, depth=0.014, location=(0, cap_y, 0),
                                        rotation=(math.pi / 2.0, 0.0, 0.0))
    cap = bpy.context.active_object
    cap.name = f"{name}_Cap"
    _relink(cap, col, wheel_empty)
    cap.data.materials.append(hub_mat)

    for b in range(6):
        bang = (2.0 * math.pi * b) / 6.0 + math.pi / 6.0
        bpy.ops.mesh.primitive_cylinder_add(vertices=12, radius=0.005, depth=0.012,
                                            location=(math.cos(bang) * (hub_r * 0.55), cap_y,
                                                      math.sin(bang) * (hub_r * 0.55)),
                                            rotation=(math.pi / 2.0, 0.0, 0.0))
        bolt = bpy.context.active_object
        bolt.name = f"{name}_Bolt_{b}"
        _relink(bolt, col, wheel_empty)
        bolt.data.materials.append(hub_mat)
    return wheel_empty


def tilt_trailer_bed(meshes, catalog, col, root_offset, tilt_rear_deg):
    """Rotate the independent bed objects (floor, walls, corner latches) about the rear hinge axis."""
    bpy.context.view_layer.update()
    names = catalog.tilt_nodes()
    if names is None:
        bed = [o for o in meshes if o.get("part_role") in ("trailer_bed", "trailer_latch")]
    else:
        bed = [o for o in meshes if SUFFIX_RE.sub("", o.name) in names]
    if not bed:
        raise RuntimeError("no trailer bed objects found for dump action")
    pivot_w = catalog.dump_pivot() + Vector(root_offset)
    pivot = bpy.data.objects.new(f"{col.name}_DumpHinge", None)
    col.objects.link(pivot)
    pivot.location = pivot_w
    bpy.context.view_layer.update()
    for o in bed:
        mw = o.matrix_world.copy()
        o.parent = pivot
        o.matrix_world = mw
    # 绕 Y 轴负角度：后铰链前方（+X）部分抬起，车箱整体向车尾（-X）倾倒
    pivot.rotation_euler = (0.0, math.radians(-abs(tilt_rear_deg)), 0.0)
    bpy.context.view_layer.update()
    print(f"  [Dump] {len(bed)} independent bed objects tilted -{abs(tilt_rear_deg)} deg about hinge {tuple(pivot_w)}",
          flush=True)


def style_trailer(meshes, mats, col, catalog, scheme="green", tilt_rear_deg=0.0, root_offset=(0, 0, 0)):
    assign_part_materials(meshes, "trailer", scheme, mats, catalog)
    if abs(tilt_rear_deg) > 1e-3:
        tilt_trailer_bed(meshes, catalog, col, root_offset, tilt_rear_deg)
    hub_mat = mats[TRAILER_HUB_MATERIAL[scheme]]
    ox, oy, oz = root_offset
    for wname, (wx, wy, wz) in catalog.trailer_wheels:
        create_trailer_wheel(f"{col.name}_{wname}", (ox + wx, oy + wy, oz + wz), hub_mat, mats["tire_rubber"], col,
                             radius=0.098, width=0.068)
    print(f"[Style Trailer {scheme}] bed/latches/hitch by part name + 4 hollow treaded tyres, hub={TRAILER_HUB_MATERIAL[scheme]}",
          flush=True)


def load_tractor_set(assets_dir, catalog, mats, tractor, scheme, offset, tilt=0.0):
    tag = tractor.upper()
    _, m_t, _ = import_parts_glb(os.path.join(assets_dir, f"{tractor}.glb"), tag, offset)
    assign_part_materials(m_t, tractor, scheme, mats, catalog)
    _, m_tr, col_tr = import_parts_glb(os.path.join(assets_dir, "trailer.glb"), f"Trailer_{tag}", offset)
    style_trailer(m_tr, mats, col_tr, catalog, scheme, tilt, offset)


# ------------------------------------------------------------------------------------------------
# studio / camera（与 v8 相同）
# ------------------------------------------------------------------------------------------------
def setup_studio(dual_mode=False):
    bpy.ops.mesh.primitive_plane_add(size=18.0, location=(-0.6, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "Studio_Floor"
    floor.data.materials.append(make_mat("Studio_Floor_Mat", (0.10, 0.105, 0.115), metallic=0.05, roughness=0.35,
                                         coat=0.15))
    world = bpy.data.worlds.new("StudioWorld")
    bpy.context.scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputWorld")
    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Color"].default_value = (0.055, 0.058, 0.064, 1.0)
    bg.inputs["Strength"].default_value = 0.85
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    def add_area(name, loc, target, energy, size_x, size_y, color=(1.0, 0.99, 0.97)):
        bpy.ops.object.light_add(type="AREA", location=loc)
        lt = bpy.context.active_object
        lt.name = name
        lt.data.energy = energy
        lt.data.shape = "RECTANGLE"
        lt.data.size = size_x
        lt.data.size_y = size_y
        lt.data.color = color
        lt.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        return lt

    tgt = (-0.75, 0.0, 0.30)
    add_area("Key_Light", (1.6, -1.8, 2.2), tgt, 350 if not dual_mode else 480, 2.2, 1.4, (1.0, 0.98, 0.95))
    add_area("Fill_Light", (1.4, 2.2, 1.6), tgt, 175 if not dual_mode else 240, 2.5, 1.6, (0.90, 0.94, 1.0))
    add_area("Rim_Light", (-2.6, 0.4, 1.8), tgt, 260 if not dual_mode else 350, 2.4, 0.9, (0.96, 0.98, 1.0))
    add_area("Top_Softbox", (-0.6, 0.0, 2.8), tgt, 165 if not dual_mode else 220, 2.8, 1.6, (1.0, 1.0, 1.0))


def add_camera(loc, target, lens=42.0):
    bpy.ops.object.camera_add(location=loc)
    cam = bpy.context.active_object
    cam.data.lens = lens
    cam.data.sensor_width = 36.0
    cam.data.clip_start = 0.02
    cam.data.clip_end = 50.0
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()
    bpy.context.scene.camera = cam
    return cam


def build_view(view_name, assets_dir, outdir, res_w, res_h, samples, device, catalog):
    clear_scene()
    setup_render(res_w, res_h, samples, device)
    mats = build_materials()

    if view_name == "01_t990_green_hero_34":
        setup_studio(dual_mode=False)
        load_tractor_set(assets_dir, catalog, mats, "t990", "green", (0, 0, 0))
        add_camera((1.35, -2.05, 0.95), (-0.75, 0.0, 0.30), lens=40.0)

    elif view_name == "02_t880_red_hero_34":
        setup_studio(dual_mode=False)
        load_tractor_set(assets_dir, catalog, mats, "t880", "red", (0, 0, 0))
        add_camera((1.35, -2.05, 0.95), (-0.75, 0.0, 0.30), lens=40.0)

    elif view_name == "03_dual_t990_t880_lineup":
        setup_studio(dual_mode=True)
        load_tractor_set(assets_dir, catalog, mats, "t990", "green", (0.08, -0.48, 0))
        load_tractor_set(assets_dir, catalog, mats, "t880", "red", (-0.22, 0.48, 0))
        add_camera((2.05, -2.35, 1.25), (-0.75, 0.0, 0.28), lens=38.0)

    elif view_name == "04_t990_cockpit_detail":
        setup_studio(dual_mode=False)
        load_tractor_set(assets_dir, catalog, mats, "t990", "green", (0, 0, 0))
        add_camera((-0.25, -0.95, 1.05), (-0.58, 0.0, 0.36), lens=45.0)

    elif view_name == "05_t990_trailer_dump_action":
        setup_studio(dual_mode=False)
        load_tractor_set(assets_dir, catalog, mats, "t990", "green", (0, 0, 0), tilt=DUMP_TILT_DEG)
        add_camera((-2.25, -1.95, 1.02), (-1.25, 0.0, 0.35), lens=38.0)

    elif view_name == "06_t880_side_profile":
        setup_studio(dual_mode=False)
        load_tractor_set(assets_dir, catalog, mats, "t880", "red", (0, 0, 0))
        add_camera((-0.82, -3.95, 0.62), (-0.82, 0.0, 0.28), lens=38.0)

    else:
        raise ValueError(f"unknown view {view_name}")

    out_path = os.path.join(outdir, f"{view_name}.png")
    bpy.context.scene.render.filepath = out_path
    bpy.ops.render.render(write_still=True)
    print(f"[Saved] {out_path}", flush=True)
    return out_path


# ------------------------------------------------------------------------------------------------
# contact sheet: PIL if available, otherwise Blender's own image API (Blender ships without PIL)
# ------------------------------------------------------------------------------------------------
def make_contact_sheet(paths, out_path):
    try:
        from PIL import Image
        imgs = [Image.open(p).convert("RGB") for p in paths]
        w, h = imgs[0].size
        tw, th = w // 2, h // 2
        sheet = Image.new("RGB", (tw * 3, th * 2), (18, 20, 24))
        for i, im in enumerate(imgs[:6]):
            r, c = divmod(i, 3)
            sheet.paste(im.resize((tw, th), Image.Resampling.LANCZOS), (c * tw, r * th))
        sheet.save(out_path, "PNG")
        print(f"[ContactSheet] {out_path} (PIL)", flush=True)
        return
    except ImportError:
        pass
    import numpy as np
    tiles = []
    for p in paths:
        img = bpy.data.images.load(p, check_existing=False)
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        px = px.reshape(h, w, 4)[: h // 2 * 2, : w // 2 * 2]
        px = px.reshape(h // 2, 2, w // 2, 2, 4).mean(axis=(1, 3))
        tiles.append(px)
        bpy.data.images.remove(img)
    th, tw = tiles[0].shape[:2]
    sheet = np.zeros((th * 2, tw * 3, 4), dtype=np.float32)
    sheet[..., :3] = (18 / 255, 20 / 255, 24 / 255)
    sheet[..., 3] = 1.0
    for i, t in enumerate(tiles[:6]):
        r, c = divmod(i, 3)
        rr = 1 - r  # Blender pixel rows start at the bottom
        sheet[rr * th:(rr + 1) * th, c * tw:(c + 1) * tw] = t
    out = bpy.data.images.new("ContactSheet", width=tw * 3, height=th * 2, alpha=False)
    out.pixels.foreach_set(sheet.reshape(-1))
    out.filepath_raw = out_path
    out.file_format = "PNG"
    out.save()
    print(f"[ContactSheet] {out_path} (bpy)", flush=True)


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    res_w, res_h = [int(x) for x in args.res.lower().split("x")]
    manifest = args.manifest or os.path.join(args.assets_dir, "parts_color_manifest.json")
    catalog = PartsCatalog(manifest)
    views = ALL_VIEWS if args.views == "all" else [v.strip() for v in args.views.split(",") if v.strip()]
    for v in views:
        build_view(v, args.assets_dir, args.outdir, res_w, res_h, args.samples, args.device, catalog)
    all_paths = [os.path.join(args.outdir, f"{v}.png") for v in ALL_VIEWS]
    if all(os.path.exists(p) for p in all_paths):
        make_contact_sheet(all_paths, os.path.join(args.outdir, "00_contact_sheet.png"))
    print("STAGE1_DONE", flush=True)


if __name__ == "__main__":
    main()
