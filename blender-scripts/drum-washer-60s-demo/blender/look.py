"""材质、灯光、地台、相机 —— 沿用 0.7kg 60 秒母版的画面语言（暗场、轮廓光、缎面黑地面、圆台发光环、AgX），
产品材质按滚筒工程（web/js/materials.js，依据实拍 IMG_5948/5949 与内桶实拍）换成 Blender Principled。
每种材质带一个 XRAY 节点（0 = 实体，1 = 透明），按“门 / 机身 / 滚筒”分组各自控制，用于透视镜头。
"""
import bpy, math
from pathlib import Path
from mathutils import Vector
import numpy as np
import product as PR

BODY = (0.81, 0.79, 0.795)


def principled(name, color, metallic=0.0, rough=0.5, coat=0.0, coat_rough=0.1, **kw):
    m = bpy.data.materials.new(name); m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = list(color) + [1.0]
    b.inputs["Metallic"].default_value = metallic; b.inputs["Roughness"].default_value = rough
    b.inputs["Coat Weight"].default_value = coat; b.inputs["Coat Roughness"].default_value = coat_rough
    for k, v in kw.items():
        b.inputs[k].default_value = v
    return m


def img(nt, path, cs="sRGB", uv=None):
    n = nt.nodes.new("ShaderNodeTexImage"); n.image = bpy.data.images.load(str(path), check_existing=True)
    n.image.colorspace_settings.name = cs
    if uv:
        u = nt.nodes.new("ShaderNodeUVMap"); u.uv_map = uv; nt.links.new(u.outputs["UV"], n.inputs["Vector"])
    return n


def base_materials(ROOT):
    M = {
        "body": principled("body_white", BODY, 0.0, 0.34, 0.35, 0.22),
        "lifter": principled("lifter_body_color", BODY, 0.0, 0.42, 0.15, 0.35, **{"Sheen Weight": 0.2}),
        "doorGlass": principled("door_black_glass", (0.004, 0.004, 0.005), 0.0, 0.04, 0.6, 0.03, IOR=1.52),
        "doorSurround": principled("door_dark_surround", (0.008, 0.009, 0.012), 0.0, 0.18),
        "chrome": principled("chrome_edge", (0.8, 0.8, 0.79), 1.0, 0.1),
        "rubber": principled("gasket_black_rubber", (0.014, 0.015, 0.017), 0.0, 0.62),
        "steelPolished": principled("stainless_polished", (0.86, 0.86, 0.85), 1.0, 0.11),
        "screw": principled("screw_steel", (0.7, 0.7, 0.7), 1.0, 0.28),
        "hingeClear": principled("hinge_clear_plastic", (0.85, 0.88, 0.9), 0.0, 0.22, 0.5, **{"Transmission Weight": 0.85}),
        "hingeWhite": principled("hinge_white_plastic", BODY, 0.0, 0.4, 0.1),
        "hingeMetal": principled("hinge_metal", (0.55, 0.55, 0.56), 0.9, 0.3),
        "interior": principled("interior_dark_plastic", (0.05, 0.052, 0.056), 0.0, 0.65),
        "blueLightModule": principled("blue_light_module", (0.78, 0.78, 0.8), 0.0, 0.38, 0.1),
    }
    sd = principled("stainless_drum_wall", (0.86, 0.86, 0.85), 1.0, 0.18); nt = sd.node_tree; b = nt.nodes["Principled BSDF"]
    nrm = img(nt, ROOT / "assets/tex/diamond_normal.png", "Non-Color", "cyl")
    nm = nt.nodes.new("ShaderNodeNormalMap"); nm.uv_map = "cyl"; nm.inputs["Strength"].default_value = 0.8
    nt.links.new(nrm.outputs["Color"], nm.inputs["Color"]); nt.links.new(nm.outputs["Normal"], b.inputs["Normal"])
    ao = img(nt, ROOT / "assets/tex/diamond_ao.png", "Non-Color", "cyl")
    mul = nt.nodes.new("ShaderNodeMix"); mul.data_type = "RGBA"; mul.blend_type = "MULTIPLY"; mul.inputs["Factor"].default_value = 0.85
    mul.inputs[6].default_value = (0.86, 0.86, 0.85, 1); nt.links.new(ao.outputs["Color"], mul.inputs[7]); nt.links.new(mul.outputs[2], b.inputs["Base Color"])
    M["steelDiamond"] = sd
    return M


_GHOST = {}
def ghost(m):
    """透视用副本：混合透明（BLENDED，不写深度，叠在里面的风路光带、衣物、加热件都看得见），透明度读物体属性 xr"""
    if m.name in _GHOST: return _GHOST[m.name]
    g = m.copy(); g.name = m.name + "__ghost"; nt = g.node_tree; out = nt.nodes["Material Output"]
    src = out.inputs["Surface"].links[0].from_socket
    at = nt.nodes.new("ShaderNodeAttribute"); at.attribute_type = "OBJECT"; at.attribute_name = "xr"
    tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader")
    nt.links.new(at.outputs["Fac"], mx.inputs[0]); nt.links.new(src, mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs["Surface"])
    for a, v in (("surface_render_method", "BLENDED"), ("use_transparency_overlap", True), ("use_backface_culling", True), ("use_transparent_shadow", False)):
        try: setattr(g, a, v)
        except Exception: pass
    _GHOST[m.name] = g
    return g


def cyl_uv(o, center_b, tile=0.048):
    """滚筒侧壁圆柱 UV：轴 = Blender Y（产品 Z），center_b = 滚筒中心（Blender 坐标）"""
    me = o.data; uvl = me.uv_layers.get("cyl") or me.uv_layers.new(name="cyl")
    M = o.matrix_world
    co = np.array([(M @ v.co)[:] for v in me.vertices]); cx, cz = center_b.x, center_b.z
    li_v = np.empty(len(me.loops), dtype=np.int64); me.loops.foreach_get("vertex_index", li_v)
    P = co[li_v]; a = np.arctan2(P[:, 2] - cz, P[:, 0] - cx); r = np.maximum(np.hypot(P[:, 2] - cz, P[:, 0] - cx), 0.09)
    # 每个面内处理 ±π 跳变
    for p in me.polygons:
        s = slice(p.loop_start, p.loop_start + p.loop_total); aa = a[s]
        ac = math.atan2(np.sin(aa).mean(), np.cos(aa).mean())
        aa = np.where(aa - ac > math.pi, aa - 2 * math.pi, aa); aa = np.where(ac - aa > math.pi, aa + 2 * math.pi, aa); a[s] = aa
    uv = np.stack([a * r / tile, P[:, 1] / tile], 1)
    uvl.data.foreach_set("uv", uv.ravel())


def assign_materials(Pd, ROOT):
    """每个角色一种材质（带 xr 透视）；零件按子网格角色分配材质槽；滚筒侧壁加圆柱 UV"""
    BASE = base_materials(ROOT)
    for gid, o in Pd["parts"].items():
        roles = Pd["roles"][gid]
        idx = np.empty(len(o.data.polygons), dtype=np.int32); o.data.polygons.foreach_get("material_index", idx)
        uniq = sorted(set(roles)); slot = {r: i for i, r in enumerate(uniq)}
        o.data.materials.clear()
        for r in uniq: o.data.materials.append(BASE.get(r, BASE["interior"]))
        o.data.polygons.foreach_set("material_index", np.array([slot[roles[min(i, len(roles) - 1)]] for i in idx], dtype=np.int32))
        o["xr"] = 0.0
    for n, d in Pd["V"]["drums"].items():
        cb = PR.P(*d["center"])
        for i in d["parts"]:
            o = Pd["parts"].get(i)
            if o and "steelDiamond" in Pd["roles"][i]: cyl_uv(o, cb)
    Pd["mats"] = BASE
    return BASE


def bbox(Pd):
    pts = []
    for o in Pd["parts"].values():
        pts += [o.matrix_world @ Vector(c) for c in o.bound_box]
    a = np.array([p[:] for p in pts]); return Vector(a.min(0)), Vector(a.max(0))


def area(name, loc, size, size_y, energy, color=(1, 1, 1), target=None):
    L = bpy.data.lights.new(name, "AREA"); L.shape = "RECTANGLE"; L.size = size; L.size_y = size_y; L.energy = energy; L.color = color
    o = bpy.data.objects.new(name, L); bpy.context.scene.collection.objects.link(o); o.location = loc
    if target:
        c = o.constraints.new("TRACK_TO"); c.target = target; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    return o


def stage(Pd, ped_h=0.03, ped_r=None):
    lo, hi = bbox(Pd); w = max(hi.x - lo.x, hi.y - lo.y)
    ped_r = ped_r or w * 0.95
    sc = bpy.context.scene
    bpy.ops.mesh.primitive_plane_add(size=120, location=(0, 0, lo.z - ped_h)); fl = bpy.context.object; fl.name = "FLOOR"
    fl.data.materials.append(principled("floor_black_satin", (0.003, 0.003, 0.0035), 0.0, 0.6, **{"Specular IOR Level": 0.0}))
    bpy.ops.mesh.primitive_cylinder_add(vertices=256, radius=ped_r, depth=ped_h, location=(0, 0, lo.z - ped_h / 2)); ped = bpy.context.object; ped.name = "PEDESTAL"
    ped.data.materials.append(principled("pedestal_dark", (0.02, 0.021, 0.024), 0.3, 0.5))
    bpy.ops.mesh.primitive_torus_add(major_radius=ped_r - 0.004, minor_radius=0.0018, major_segments=256, minor_segments=12, location=(0, 0, lo.z - 0.0008)); ring = bpy.context.object; ring.name = "PEDESTAL_RING"
    rm = bpy.data.materials.new("ring_emission"); rm.use_nodes = True; rn = rm.node_tree; rn.nodes.remove(rn.nodes["Principled BSDF"])
    em = rn.nodes.new("ShaderNodeEmission"); em.name = "RING"; em.inputs["Color"].default_value = (0.85, 0.9, 1.0, 1); em.inputs["Strength"].default_value = 0.0
    rn.links.new(em.outputs[0], rn.nodes["Material Output"].inputs[0]); ring.data.materials.append(rm)
    return {"floor": fl, "ped": ped, "ring": ring, "ring_em": em, "floor_z": lo.z - ped_h}


def lights(Pd):
    lo, hi = bbox(Pd); H = hi.z - lo.z; c = (lo + hi) / 2
    tgt = PR.empty("LIGHT_TARGET", c)
    s = H / 0.68   # 以双筒高度为基准缩放灯位
    L = {
        "rim_l": area("RIM_L", c + Vector((-0.85, 0.75, 0.25)) * s, 0.12 * s, 1.8 * s, 34 * s * s, (0.88, 0.93, 1.0), tgt),
        "rim_r": area("RIM_R", c + Vector((0.85, 0.7, 0.2)) * s, 0.12 * s, 1.8 * s, 30 * s * s, (0.88, 0.93, 1.0), tgt),
        "top": area("TOP", c + Vector((0, -0.05, 1.3)) * s, 0.9 * s, 0.9 * s, 6 * s * s, (1, 0.98, 0.96), tgt),
        "key": area("KEY", c + Vector((-0.9, -0.9, 0.55)) * s, 0.7 * s, 1.1 * s, 7 * s * s, (1.0, 0.97, 0.93), tgt),
        "fill": area("FILL", c + Vector((1.0, -0.9, 0.25)) * s, 0.5 * s, 0.8 * s, 4 * s * s, (0.92, 0.95, 1.0), tgt),
    }
    L["top"].data.specular_factor = 0.0
    w = bpy.context.scene.world = bpy.data.worlds.new("WORLD"); w.use_nodes = True
    wb = w.node_tree.nodes["Background"]; wb.inputs["Color"].default_value = (0.012, 0.013, 0.016, 1); wb.inputs["Strength"].default_value = 1.0
    return L, wb


def camera(lens=50):
    sc = bpy.context.scene
    cd = bpy.data.cameras.new("CAM"); cd.sensor_fit = "HORIZONTAL"; cd.sensor_width = 36; cd.clip_start = 0.005; cd.clip_end = 60; cd.lens = lens
    cam = bpy.data.objects.new("CAM", cd); sc.collection.objects.link(cam); sc.camera = cam
    tg = PR.empty("CAM_TARGET", (0, 0, 0))
    c = cam.constraints.new("TRACK_TO"); c.target = tg; c.track_axis = "TRACK_NEGATIVE_Z"; c.up_axis = "UP_Y"
    return cam, tg


def render_settings(W, H, samples=24, engine="BLENDER_EEVEE_NEXT", rt=True, max_rough=0.5, rt_scale="1", shadow_rays=2, shadow_steps=8):
    sc = bpy.context.scene; sc.render.engine = engine
    sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = W, H, 100
    e = sc.eevee
    for attr, val in (("taa_render_samples", samples), ("use_raytracing", rt), ("use_shadows", True), ("shadow_ray_count", shadow_rays), ("shadow_step_count", shadow_steps)):
        try: setattr(e, attr, val)
        except Exception as ex: print("eevee", attr, ex)
    try: e.ray_tracing_options.resolution_scale = rt_scale; e.ray_tracing_method = "SCREEN"; e.ray_tracing_options.trace_max_roughness = max_rough; e.ray_tracing_options.use_denoise = True
    except Exception as ex: print("eevee rt", ex)
    try: e.use_shadow_jitter_viewport = False
    except Exception: pass
    vs = sc.view_settings
    try: vs.view_transform = "AgX"; vs.look = "AgX - Medium High Contrast"
    except Exception as ex: print("cm", ex)
    sc.use_nodes = True; tr = sc.node_tree
    rl = tr.nodes.get("Render Layers") or tr.nodes.new("CompositorNodeRLayers"); co = tr.nodes.get("Composite") or tr.nodes.new("CompositorNodeComposite")
    gn = tr.nodes.new("CompositorNodeGlare")
    try: gn.glare_type = "BLOOM"
    except Exception: gn.glare_type = "FOG_GLOW"
    try: gn.threshold = 1.0; gn.mix = -0.8; gn.size = 6
    except Exception: pass
    tr.links.new(rl.outputs["Image"], gn.inputs["Image"]); tr.links.new(gn.outputs["Image"], co.inputs["Image"])
    sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGB"
