#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_tractor_full_video_t4.py
===============================
T-990（经典绿）& T-880（经典红）12V 儿童电动拖拉机 + 可拆手动翻斗后斗
Stage 2 全片 30 秒（900 帧 @ 30fps，1080x1920 竖屏）分件动画渲染脚本
Blender 4.2.3 LTS / Cycles OptiX / AgX

特性：
- 100% 沿用 Stage 1 v9_parts 已验证的物理分件 GLB（assets_parts/）与材质系统
- 7 镜（S01–S07）总计 900 帧，支持 --shots / --quality (preview|final) / --frames / 断点续渲
- 真实物理动画：车轮自转、车身行驶、前大灯/琥珀尾灯脉冲、后斗绕后铰链轴向 -X 倾倒 28°
"""

import argparse
import json
import math
import os
import re
import sys

import bpy
from mathutils import Vector

FPS = 30
TOTAL_FRAMES = 900

SHOTS = [
    ("S01", 1, 135),    # 4.5s: 双车并列亮相 + 车灯渐亮
    ("S02", 136, 270),  # 4.5s: T-990 绿 前3/4动力推进
    ("S03", 271, 405),  # 4.5s: T-880 红 侧身巡航
    ("S04", 406, 540),  # 4.5s: T-990 驾驶舱与尾灯细节
    ("S05", 541, 705),  # 5.5s: T-990 可拆后斗 0°->28°->0° 倾倒
    ("S06", 706, 795),  # 3.0s: T-990 2.4G遥控与自主驾驶双模式
    ("S07", 796, 900),  # 3.5s: 双车英雄并列收尾定格
]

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
TRAILER_WHEELS = [
    ("Trailer_Wheel_FL", (-1.333, -0.148, 0.098)),
    ("Trailer_Wheel_FR", (-1.333, 0.148, 0.098)),
    ("Trailer_Wheel_RL", (-1.564, -0.148, 0.098)),
    ("Trailer_Wheel_RR", (-1.564, 0.148, 0.098)),
]
SUFFIX_RE = re.compile(r"\.\d{3,}$")


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets-dir", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--shots", default="all", help="all or comma-separated e.g. S01,S05")
    ap.add_argument("--quality", default="final", choices=["preview", "final"])
    ap.add_argument("--frames", default="", help="optional comma-separated global frames for quick check")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--force", action="store_true")
    return ap.parse_args(argv)


class PartsCatalog:
    def __init__(self, manifest_path):
        self.role_material = dict(BUILTIN_ROLE_MATERIAL)
        self.node_role = {}
        self.dump = None
        self.trailer_wheels = TRAILER_WHEELS
        if manifest_path and os.path.exists(manifest_path):
            with open(manifest_path, "r", encoding="utf-8") as fh:
                manifest = json.load(fh)
            for role, m in manifest.get("role_material", {}).items():
                self.role_material[role] = (m["green_scheme_T990"], m["red_scheme_T880"])
            for model, info in manifest["models"].items():
                self.node_role[model] = {p["node"]: p["role"] for p in info["parts"] if p.get("node")}
            tr = manifest["models"].get("trailer", {})
            self.dump = tr.get("dump")
            pw = tr.get("procedural_wheels", {}).get("positions_world")
            if pw:
                self.trailer_wheels = [(f"Trailer_Wheel_{k}", tuple(pw[k])) for k in ("FL", "FR", "RL", "RR")]
        self._roles_by_len = sorted(self.role_material.keys(), key=len, reverse=True)

    def role_of(self, model, obj_name):
        node = SUFFIX_RE.sub("", obj_name)
        if model in self.node_role:
            return node, self.node_role[model].get(node)
        body = node.split("_", 1)[1] if "_" in node else node
        for role in self._roles_by_len:
            if body.startswith(role + "_"):
                return node, role
        return node, None

    def material_key(self, role, scheme):
        pair = self.role_material[role]
        return pair[0] if scheme == "green" else pair[1]

    def tilt_nodes(self):
        return set(self.dump["tilt_nodes"]) if self.dump else None

    def dump_pivot(self):
        if self.dump:
            return Vector(self.dump["pivot_world"])
        return Vector((-1.667, 0.0, 0.2537))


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
    scene.render.fps = FPS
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
    return chosen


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


def set_emission(mat, strength):
    for n in mat.node_tree.nodes:
        if n.type == "BSDF_PRINCIPLED" and "Emission Strength" in n.inputs:
            n.inputs["Emission Strength"].default_value = strength


def _relink(obj, col, parent):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)
    obj.parent = parent


def import_parts_glb(filepath, collection_name, offset=(0.0, 0.0, 0.0)):
    col = bpy.data.collections.new(collection_name)
    bpy.context.scene.collection.children.link(col)
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=filepath, import_shading="NORMALS")
    imported = [o for o in bpy.data.objects if o not in before]
    root = bpy.data.objects.new(f"{collection_name}_ROOT", None)
    col.objects.link(root)
    for o in imported:
        _relink(o, col, root if o.parent is None else o.parent)
    root.location = Vector(offset)
    bpy.context.view_layer.update()
    meshes = [o for o in imported if o.type == "MESH"]
    return root, meshes, col


def assign_part_materials(meshes, model, scheme, mats, catalog):
    dropped = []
    kept = []
    for o in meshes:
        node, role = catalog.role_of(model, o.name)
        if role is None:
            raise RuntimeError(f"[{model}] unknown node {node}")
        if role.startswith("DROP"):
            dropped.append(o)
            continue
        if o.data.users > 1:
            o.data = o.data.copy()
        key = catalog.material_key(role, scheme)
        o.data.materials.clear()
        o.data.materials.append(mats[key])
        o["part_role"] = role
        kept.append(o)
    for o in dropped:
        bpy.data.objects.remove(o, do_unlink=True)
    return kept


def build_hollow_tire_ring(name, r_inner, r_outer, width, tire_mat, col, parent_empty):
    import bmesh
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


def create_trailer_wheel(name, local_loc, hub_mat, tire_mat, col, parent_root, radius=0.098, width=0.068):
    wheel_empty = bpy.data.objects.new(name, None)
    col.objects.link(wheel_empty)
    wheel_empty.parent = parent_root
    wheel_empty.location = Vector(local_loc)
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

    side_sign = 1.0 if local_loc[1] >= 0 else -1.0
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


def group_main_wheels(meshes, col, root):
    """Group main tractor tire & rim meshes by (F/R, L/R) into rotatable pivots."""
    groups = {}
    for o in meshes:
        if o.get("part_role") not in ("tire", "rim"):
            continue
        m = re.search(r"_(F|R)_(L|R)\d+", o.name)
        if not m:
            continue
        key = f"{m.group(1)}_{m.group(2)}"
        groups.setdefault(key, []).append(o)

    pivots = []
    bpy.context.view_layer.update()
    for key, objs in groups.items():
        pts = [o.matrix_world @ Vector(v) for o in objs for v in o.bound_box]
        xs = [p.x for p in pts]
        ys = [p.y for p in pts]
        zs = [p.z for p in pts]
        cx = 0.5 * (min(xs) + max(xs))
        cy = 0.5 * (min(ys) + max(ys))
        cz = 0.5 * (min(zs) + max(zs))
        piv = bpy.data.objects.new(f"{col.name}_Wheel_{key}", None)
        col.objects.link(piv)
        piv.parent = root
        piv.matrix_world.translation = Vector((cx, cy, cz))
        bpy.context.view_layer.update()
        for o in objs:
            mw = o.matrix_world.copy()
            o.parent = piv
            o.matrix_world = mw
        r = max(0.08, 0.5 * (max(zs) - min(zs)))
        pivots.append((piv, r))
    return pivots


def load_rigged_tractor_set(assets_dir, catalog, mats, tractor, scheme, offset=(0.0, 0.0, 0.0)):
    tag = tractor.upper()
    master = bpy.data.objects.new(f"Rig_{tag}", None)
    bpy.context.scene.collection.objects.link(master)
    master.location = Vector(offset)

    root_t, m_t, col_t = import_parts_glb(os.path.join(assets_dir, f"{tractor}.glb"), tag, (0, 0, 0))
    root_t.parent = master
    kept_t = assign_part_materials(m_t, tractor, scheme, mats, catalog)
    main_wheels = group_main_wheels(kept_t, col_t, root_t)

    root_tr, m_tr, col_tr = import_parts_glb(os.path.join(assets_dir, "trailer.glb"), f"Trailer_{tag}", (0, 0, 0))
    root_tr.parent = master
    kept_tr = assign_part_materials(m_tr, "trailer", scheme, mats, catalog)

    # 翻斗枢轴
    names = catalog.tilt_nodes()
    bed = [o for o in kept_tr if SUFFIX_RE.sub("", o.name) in names] if names else [
        o for o in kept_tr if o.get("part_role") in ("trailer_bed", "trailer_latch")
    ]
    dump_pivot = bpy.data.objects.new(f"{col_tr.name}_DumpHinge", None)
    col_tr.objects.link(dump_pivot)
    dump_pivot.parent = root_tr
    dump_pivot.location = catalog.dump_pivot()
    bpy.context.view_layer.update()
    for o in bed:
        mw = o.matrix_world.copy()
        o.parent = dump_pivot
        o.matrix_world = mw

    # 挂车轮组
    hub_mat = mats[TRAILER_HUB_MATERIAL[scheme]]
    trailer_wheels = []
    for wname, wloc in catalog.trailer_wheels:
        w = create_trailer_wheel(f"{col_tr.name}_{wname}", wloc, hub_mat, mats["tire_rubber"], col_tr, root_tr,
                                 radius=0.098, width=0.068)
        trailer_wheels.append((w, 0.098))

    return {
        "master": master,
        "wheels": main_wheels + trailer_wheels,
        "dump_pivot": dump_pivot,
    }


def setup_studio(dual_mode=False):
    bpy.ops.mesh.primitive_plane_add(size=24.0, location=(-0.6, 0.0, 0.0))
    floor = bpy.context.active_object
    floor.name = "Studio_Floor"
    floor.data.materials.append(make_mat("Studio_Floor_Mat", (0.10, 0.105, 0.115), metallic=0.05, roughness=0.35, coat=0.15))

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
    add_area("Key_Light", (1.6, -1.8, 2.2), tgt, 360 if not dual_mode else 490, 2.2, 1.4, (1.0, 0.98, 0.95))
    add_area("Fill_Light", (1.4, 2.2, 1.6), tgt, 180 if not dual_mode else 245, 2.5, 1.6, (0.90, 0.94, 1.0))
    add_area("Rim_Light", (-2.6, 0.4, 1.8), tgt, 270 if not dual_mode else 360, 2.4, 0.9, (0.96, 0.98, 1.0))
    add_area("Top_Softbox", (-0.6, 0.0, 2.8), tgt, 170 if not dual_mode else 225, 2.8, 1.6, (1.0, 1.0, 1.0))


def set_camera_look(cam, loc, target, lens=40.0):
    cam.location = Vector(loc)
    cam.data.lens = lens
    cam.rotation_euler = (Vector(target) - Vector(loc)).to_track_quat("-Z", "Y").to_euler()


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def lerp(a, b, t):
    return a + (b - a) * t


def lerp_vec(a, b, t):
    return tuple(lerp(a[i], b[i], t) for i in range(len(a)))


def spin_wheels(rig, distance_m):
    for piv, r in rig["wheels"]:
        piv.rotation_euler = (0.0, distance_m / r, 0.0)


def build_shot_scene(shot_id, assets_dir, catalog, res_w, res_h, samples, device):
    clear_scene()
    backend = setup_render(res_w, res_h, samples, device)
    mats = build_materials()

    bpy.ops.object.camera_add(location=(1.5, -2.0, 1.0))
    cam = bpy.context.active_object
    cam.data.sensor_width = 36.0
    cam.data.clip_start = 0.02
    cam.data.clip_end = 50.0
    bpy.context.scene.camera = cam

    rigs = {}
    if shot_id in ("S01", "S07"):
        setup_studio(dual_mode=True)
        rigs["t990"] = load_rigged_tractor_set(assets_dir, catalog, mats, "t990", "green", (0.08, -0.48, 0.0))
        rigs["t880"] = load_rigged_tractor_set(assets_dir, catalog, mats, "t880", "red", (-0.22, 0.48, 0.0))
    elif shot_id in ("S02", "S04", "S05", "S06"):
        setup_studio(dual_mode=False)
        rigs["t990"] = load_rigged_tractor_set(assets_dir, catalog, mats, "t990", "green", (0.0, 0.0, 0.0))
    elif shot_id == "S03":
        setup_studio(dual_mode=False)
        rigs["t880"] = load_rigged_tractor_set(assets_dir, catalog, mats, "t880", "red", (0.0, 0.0, 0.0))
    else:
        raise ValueError(shot_id)

    return cam, rigs, mats, backend


def update_shot_frame(shot_id, u, cam, rigs, mats):
    e = ease(u)
    if shot_id == "S01":
        # 双车亮相 + 车灯渐亮
        glow = ease(min(1.0, u / 0.55))
        set_emission(mats["chrome_reflector"], 0.2 + 1.4 * glow)
        set_emission(mats["headlight_t880"], 0.3 + 2.5 * glow)
        set_emission(mats["amber_reflector"], 0.2 + 0.6 * glow)
        loc = lerp_vec((2.45, -2.65, 1.38), (1.85, -2.05, 1.08), e)
        tgt = lerp_vec((-0.78, 0.0, 0.28), (-0.68, 0.0, 0.30), e)
        set_camera_look(cam, loc, tgt, lens=lerp(36.0, 40.0, e))

    elif shot_id == "S02":
        # T-990 前行动力推进
        dist = 0.55 * e
        rigs["t990"]["master"].location = Vector((dist, 0.0, 0.0))
        spin_wheels(rigs["t990"], dist)
        loc = lerp_vec((1.45 + dist * 0.4, -2.15, 0.96), (1.18 + dist, -1.78, 0.84), e)
        tgt = (-0.55 + dist, 0.0, 0.31)
        set_camera_look(cam, loc, tgt, lens=40.0)

    elif shot_id == "S03":
        # T-880 经典大红侧身巡航
        dist = 0.50 * e
        rigs["t880"]["master"].location = Vector((dist, 0.0, 0.0))
        spin_wheels(rigs["t880"], dist)
        loc = lerp_vec((-1.15 + dist * 0.5, -3.75, 0.65), (-0.55 + dist * 0.8, -3.55, 0.58), e)
        tgt = (-0.82 + dist * 0.8, 0.0, 0.28)
        set_camera_look(cam, loc, tgt, lens=38.0)

    elif shot_id == "S04":
        # T-990 驾驶舱与尾灯细节 + 琥珀尾灯呼吸
        pulse = 0.6 + 0.9 * (0.5 - 0.5 * math.cos(u * 4.0 * math.pi))
        set_emission(mats["amber_reflector"], pulse)
        loc = lerp_vec((-0.18, -0.92, 1.08), (-0.42, -0.86, 0.94), e)
        tgt = lerp_vec((-0.55, 0.0, 0.38), (-0.64, 0.0, 0.34), e)
        set_camera_look(cam, loc, tgt, lens=45.0)

    elif shot_id == "S05":
        # 后斗向车尾 (-X) 倾倒 0 -> 28 -> 0 度
        if u < 0.20:
            tilt = 0.0
        elif u < 0.52:
            tilt = 28.0 * ease((u - 0.20) / 0.32)
        elif u < 0.72:
            tilt = 28.0
        else:
            tilt = 28.0 * (1.0 - ease((u - 0.72) / 0.28))
        rigs["t990"]["dump_pivot"].rotation_euler = (0.0, math.radians(-tilt), 0.0)
        loc = lerp_vec((-2.35, -2.05, 1.08), (-2.05, -1.78, 0.94), e)
        tgt = (-1.25, 0.0, 0.35)
        set_camera_look(cam, loc, tgt, lens=38.0)

    elif shot_id == "S06":
        # 2.4G 遥控与自主驾驶双模式动态 + 灯光律动
        dist = 0.42 * e
        rigs["t990"]["master"].location = Vector((dist, 0.0, 0.0))
        spin_wheels(rigs["t990"], dist)
        blink = 1.4 + 0.8 * math.sin(u * 6.0 * math.pi)
        set_emission(mats["chrome_reflector"], blink)
        set_emission(mats["amber_reflector"], 0.6 + 0.6 * math.sin(u * 6.0 * math.pi))
        loc = lerp_vec((1.55 + dist * 0.5, 1.85, 0.98), (1.15 + dist, -1.90, 0.90), e)
        tgt = (-0.50 + dist, 0.0, 0.30)
        set_camera_look(cam, loc, tgt, lens=40.0)

    elif shot_id == "S07":
        # 双车英雄并列收尾定格
        set_emission(mats["chrome_reflector"], 1.5)
        set_emission(mats["headlight_t880"], 2.5)
        set_emission(mats["amber_reflector"], 0.7)
        loc = lerp_vec((1.88, -2.15, 1.12), (2.25, -2.55, 1.32), e)
        tgt = (-0.75, 0.0, 0.28)
        set_camera_look(cam, loc, tgt, lens=38.0)


def main():
    args = parse_args()
    frames_dir = os.path.join(args.outdir, "frames")
    os.makedirs(frames_dir, exist_ok=True)
    res_w, res_h = (720, 1280) if args.quality == "preview" else (1080, 1920)
    samples = 24 if args.quality == "preview" else 48
    manifest = args.manifest or os.path.join(args.assets_dir, "parts_color_manifest.json")
    catalog = PartsCatalog(manifest)

    wanted_shots = None if args.shots == "all" else {s.strip().upper() for s in args.shots.split(",") if s.strip()}
    wanted_frames = {int(f.strip()) for f in args.frames.split(",") if f.strip()} if args.frames else None

    for shot_id, f_start, f_end in SHOTS:
        if wanted_shots is not None and shot_id not in wanted_shots:
            continue
        shot_frames = [f for f in range(f_start, f_end + 1) if (wanted_frames is None or f in wanted_frames)]
        if not shot_frames:
            continue
        if not args.force and all(
            os.path.exists(os.path.join(frames_dir, f"frame_{f:04d}.png"))
            and os.path.getsize(os.path.join(frames_dir, f"frame_{f:04d}.png")) > 10240
            for f in shot_frames
        ):
            print(f"[Skip] {shot_id} ({len(shot_frames)} frames already rendered)", flush=True)
            continue

        cam, rigs, mats, backend = build_shot_scene(shot_id, args.assets_dir, catalog, res_w, res_h, samples, args.device)
        print(f"[Shot] {shot_id} frames {f_start}..{f_end} ({len(shot_frames)} to render) device={backend} {res_w}x{res_h}@{samples}", flush=True)
        span = max(1, f_end - f_start)
        for f in shot_frames:
            out_png = os.path.join(frames_dir, f"frame_{f:04d}.png")
            tmp_png = os.path.join(frames_dir, f".tmp_frame_{f:04d}.png")
            if not args.force and os.path.exists(out_png) and os.path.getsize(out_png) > 10240:
                continue
            u = (f - f_start) / span
            update_shot_frame(shot_id, u, cam, rigs, mats)
            bpy.context.view_layer.update()
            bpy.context.scene.render.filepath = tmp_png
            bpy.ops.render.render(write_still=True)
            os.replace(tmp_png, out_png)
            if f == shot_frames[0] or f == shot_frames[-1] or f % 30 == 0:
                print(f"  [Saved] {shot_id} frame_{f:04d}.png", flush=True)

    print("STAGE2_RENDER_DONE", flush=True)


if __name__ == "__main__":
    main()
