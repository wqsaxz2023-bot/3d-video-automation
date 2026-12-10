#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_tractor_scene_backyard_l4.py
===================================
T-990（经典绿）& T-880（经典红）儿童电动拖拉机 ——「秋日后院」场景渲染（Blender 4.2 LTS / Colab L4）

场景：秋日后院草坪一角。T-990 停在石板小径旁，后斗装满落叶；T-880 在后方把后斗翻起，
落叶倒在地上的叶堆里；L 形木栅栏围出后院一角，栅栏外是 HDRI 的秋日林地。

所有外部素材都来自 Poly Haven（CC0，可商用），第一次运行时自动下载到 --cache-dir：
  HDRI     autumn_forest_04（林边低角度金色阳光，无电线）
  地面     leafy_grass（漫反射 / 粗糙度 / 法线）
  石板     rock_face_04
  栅栏     weathered_planks
  草丛     grass_medium_01（glTF 模型 + dry_diff 枯草贴图）
  道具     football（glTF 模型）
落叶、石板、栅栏结构、叶堆都是脚本程序化生成，不需要额外素材。

拖拉机分件 GLB、材质与后斗翻斗逻辑直接复用同目录的
render_tractor_calibration_t4_claude_parts.py（按 CAD 实体名赋材质，不做任何坐标框改色）。

用法（Colab L4）：
  blender -b -P render_tractor_scene_backyard_l4.py -- \
      --assets-dir /content/assets_parts --outdir /content/scene_out \
      [--shots all] [--samples 512] [--res 1080x1920] [--device auto] [--quality final]

本机 CPU 预览：
  --quality preview --res 270x480 --samples 16
"""

import argparse
import json
import math
import os
import random
import sys
import time
import urllib.request

import bpy
from mathutils import Euler, Matrix, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
import render_tractor_calibration_t4_claude_parts as parts  # noqa: E402

PH_API = "https://api.polyhaven.com/files/"
UA = {"User-Agent": "blender-scene-render/1.0"}

# ------------------------------------------------------------------------------------------------
# 场景布局（世界坐标，米；拖拉机局部坐标：车头 +X，左 +Y，地面 z=0）
# ------------------------------------------------------------------------------------------------
GREEN_SET = {"loc": (0.0, 0.0, 0.0), "yaw_deg": 0.0}
RED_SET = {"loc": (-1.55, 2.05, 0.0), "yaw_deg": 205.0}   # 车头朝 -X 偏 +Y，后斗朝向场地中央
RED_TILT_DEG = 28.0
FENCE_BACK_Y = 3.75
FENCE_LEFT_X = -4.6
PATH_POINTS = [(1.15, -2.05), (0.4, -1.72), (-0.4, -1.55), (-1.2, -1.6), (-2.0, -1.78), (-2.75, -2.1),
               (-3.4, -2.55)]
FOOTBALL_POS = (0.72, 0.78)

# 机位：loc, target, lens(mm), fstop, focus point, sun 相对机位方位角偏移（度）
SHOTS = {
    # sun_rel：太阳方位 = 机位方位（从被摄体看向机位）+ sun_rel。负值 = 从画面右侧打光
    # 主视觉：T-990 车头 3/4 单车特写，车斗向画面深处延伸（T-880 在画外，避免半截入画）；右侧低角度暖光
    "01_hero_backyard": dict(loc=(2.1, -1.4, 0.72), target=(-0.8, 0.05, 0.36), lens=42.0, fstop=4.0,
                             focus=(-0.05, -0.2, 0.4), sun_rel=-60.0),
    # 贴地低机位：前轮 + 车头大灯，前景落叶虚化
    # 机位比试跑版更偏正面：试跑时 T-880 车头在画面右缘露出半截，现在整车落在右缘外 ≥2.5°
    "02_low_front_wheel": dict(loc=(1.15, -0.55, 0.16), target=(-0.25, -0.05, 0.3), lens=30.0, fstop=2.8,
                               focus=(0.02, -0.3, 0.22), sun_rel=-55.0),
    # 翻斗卸叶：从 T-880 左侧看后斗扬起、落叶倒进叶堆；逆光让叶子透光
    # 试跑时 T-880 车身被左缘切掉、画面偏暗 -> 机位后退 + 广角，整台红车与叶堆都入画，并单独提 0.35 EV
    "03_dump_leaves": dict(loc=(1.79, -0.13, 0.85), target=(-0.14, 2.17, 0.32), lens=22.0, fstop=4.5,
                           focus=(0.1, 2.75, 0.3), sun_rel=110.0, exposure=0.35),
    # 低一点的 45° 总览：两台车 + 栅栏一角 + 栅栏外的树林
    # 试跑时 T-880 尾斗和叶堆被右缘切掉 -> 视线右转约 6°、焦距 30→24，叶堆右缘留出约 10% 画幅
    "04_overview_45": dict(loc=(3.6, -3.0, 2.1), target=(-0.57, 1.32, 0.35), lens=24.0, fstop=8.0,
                           focus=(-0.6, 0.6, 0.3), sun_rel=-55.0),
}

QUALITY = {
    # density per m², texture res, HDRI res
    "final": dict(grass=60.0, grass_edge=14.0, leaves_ground=60.0, leaves_trailer=5200.0, leaves_pile=3600.0,
                  tex="2k", model="1k", hdri="4k"),
    "preview": dict(grass=10.0, grass_edge=3.0, leaves_ground=10.0, leaves_trailer=1600.0, leaves_pile=900.0,
                    tex="1k", model="1k", hdri="2k"),
}


def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser()
    ap.add_argument("--assets-dir", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--cache-dir", default=None, help="Poly Haven download cache (default <outdir>/_polyhaven)")
    ap.add_argument("--shots", default="all")
    ap.add_argument("--samples", type=int, default=512)
    ap.add_argument("--res", default="1080x1920")
    ap.add_argument("--device", default="auto")
    ap.add_argument("--quality", default="final", choices=sorted(QUALITY))
    ap.add_argument("--hdri", default="autumn_forest_04")
    ap.add_argument("--exposure", type=float, default=0.0)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--save-blend", action="store_true", help="also save the assembled scene as .blend")
    return ap.parse_args(argv)


# ------------------------------------------------------------------------------------------------
# Poly Haven 下载（CC0）
# ------------------------------------------------------------------------------------------------
def _fetch(url, dst):
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst
    os.makedirs(os.path.dirname(dst), exist_ok=True)
    tmp = dst + ".part"
    for attempt in range(4):
        try:
            req = urllib.request.Request(url, headers=UA)
            with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as fh:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    fh.write(chunk)
            os.replace(tmp, dst)
            return dst
        except Exception as exc:  # network hiccup -> retry
            print(f"[PolyHaven] retry {attempt + 1}/4 {url}: {exc}", flush=True)
            time.sleep(2 + attempt * 3)
    raise RuntimeError(f"Poly Haven download failed: {url}. Check Colab internet or pre-fill --cache-dir.")


def _ph_files(asset_id, cache):
    meta = os.path.join(cache, f"{asset_id}.files.json")
    if not os.path.exists(meta):
        _fetch(PH_API + asset_id, meta)
    with open(meta, "r", encoding="utf-8") as fh:
        return json.load(fh)


def ph_texture(asset_id, res, cache, maps=("Diffuse", "Rough", "nor_gl")):
    files = _ph_files(asset_id, cache)
    out = {}
    for m in maps:
        url = files[m][res]["jpg"]["url"]
        out[m] = _fetch(url, os.path.join(cache, asset_id, os.path.basename(url)))
    return out


def ph_hdri(asset_id, res, cache):
    files = _ph_files(asset_id, cache)
    url = files["hdri"][res]["hdr"]["url"]
    return _fetch(url, os.path.join(cache, asset_id, os.path.basename(url)))


def ph_model(asset_id, res, cache, extra_maps=()):
    files = _ph_files(asset_id, cache)
    g = files["gltf"][res]["gltf"]
    root = os.path.join(cache, asset_id)
    path = _fetch(g["url"], os.path.join(root, os.path.basename(g["url"])))
    for rel, info in g.get("include", {}).items():
        _fetch(info["url"], os.path.join(root, rel))
    extras = {}
    for m in extra_maps:
        url = files[m][res]["jpg"]["url"]
        extras[m] = _fetch(url, os.path.join(root, "textures", os.path.basename(url)))
    return path, extras


# ------------------------------------------------------------------------------------------------
# 通用工具
# ------------------------------------------------------------------------------------------------
def new_collection(name, parent=None, exclude=False):
    col = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(col)
    if exclude:
        bpy.context.view_layer.layer_collection.children[name].exclude = True
    return col


def link_only(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def mesh_object(name, verts, faces, col, uvs=None, smooth=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if uvs is not None:
        uv = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li in poly.loop_indices:
                uv.data[li].uv = uvs[me.loops[li].vertex_index]
    me.update()
    if smooth:
        me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    return ob


def node(nt, idname, loc=(0, 0), **props):
    n = nt.nodes.new(idname)
    n.location = loc
    for k, v in props.items():
        setattr(n, k, v)
    return n


def look_at(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


# ------------------------------------------------------------------------------------------------
# 材质
# ------------------------------------------------------------------------------------------------
def pbr_world_box_material(name, tex, scale=1.0, tint=None, bump=1.0, box=False):
    """Poly Haven PBR set mapped in world space (box projection for vertical surfaces)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial", (900, 0))
    bsdf = node(nt, "ShaderNodeBsdfPrincipled", (600, 0))
    geo = node(nt, "ShaderNodeNewGeometry", (-900, 0))
    tc = node(nt, "ShaderNodeTexCoord", (-900, -200))
    mp = node(nt, "ShaderNodeMapping", (-700, 0))
    mp.inputs["Scale"].default_value = (1.0 / scale, 1.0 / scale, 1.0 / scale)
    nt.links.new((geo.outputs["Position"] if box else tc.outputs["Object"]), mp.inputs["Vector"])

    def img(path, colorspace, y):
        n = node(nt, "ShaderNodeTexImage", (-450, y))
        n.image = bpy.data.images.load(path, check_existing=True)
        n.image.colorspace_settings.name = colorspace
        if box:
            n.projection = "BOX"
            n.projection_blend = 0.25
        nt.links.new(mp.outputs["Vector"], n.inputs["Vector"])
        return n

    dif = img(tex["Diffuse"], "sRGB", 300)
    rgh = img(tex["Rough"], "Non-Color", 0)
    nor = img(tex["nor_gl"], "Non-Color", -300)
    col_out = dif.outputs["Color"]
    if tint is not None:
        mix = node(nt, "ShaderNodeMix", (150, 300), data_type="RGBA", blend_type="MULTIPLY")
        mix.inputs["Factor"].default_value = 1.0
        nt.links.new(col_out, mix.inputs[6])
        mix.inputs[7].default_value = (*tint, 1.0)
        col_out = mix.outputs[2]
    nt.links.new(col_out, bsdf.inputs["Base Color"])
    nt.links.new(rgh.outputs["Color"], bsdf.inputs["Roughness"])
    nm = node(nt, "ShaderNodeNormalMap", (150, -300))
    nm.inputs["Strength"].default_value = bump
    nt.links.new(nor.outputs["Color"], nm.inputs["Color"])
    nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return mat


def ground_material(grass_tex):
    """leafy_grass tiled at 2.2 m, broken up with a large-scale hue/value noise so the tiling never reads."""
    mat = pbr_world_box_material("Ground_LeafyGrass", grass_tex, scale=2.2, bump=1.2)
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    base_link = bsdf.inputs["Base Color"].links[0]
    src = base_link.from_socket
    tc = node(nt, "ShaderNodeTexCoord", (-900, 400))
    noise = node(nt, "ShaderNodeTexNoise", (-450, 650))
    noise.inputs["Scale"].default_value = 0.22
    noise.inputs["Detail"].default_value = 3.0
    nt.links.new(tc.outputs["Object"], noise.inputs["Vector"])
    ramp = node(nt, "ShaderNodeValToRGB", (-200, 650))
    ramp.color_ramp.elements[0].position = 0.35
    ramp.color_ramp.elements[0].color = (0.82, 0.86, 0.70, 1.0)   # slightly drier / yellower patches
    ramp.color_ramp.elements[1].position = 0.68
    ramp.color_ramp.elements[1].color = (1.0, 1.0, 1.0, 1.0)
    nt.links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    mix = node(nt, "ShaderNodeMix", (350, 450), data_type="RGBA", blend_type="MULTIPLY")
    mix.inputs["Factor"].default_value = 1.0
    nt.links.remove(base_link)
    nt.links.new(src, mix.inputs[6])
    nt.links.new(ramp.outputs["Color"], mix.inputs[7])
    nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
    return mat


def leaf_material():
    """Autumn leaf: per-instance random colour (yellow → orange → red → brown), midrib, back-light translucency."""
    mat = bpy.data.materials.new("Leaf_Autumn")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial", (1100, 0))
    bsdf = node(nt, "ShaderNodeBsdfPrincipled", (500, 120))
    bsdf.inputs["Roughness"].default_value = 0.55
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.15
    trans = node(nt, "ShaderNodeBsdfTranslucent", (500, -250))
    mixs = node(nt, "ShaderNodeMixShader", (850, 0))
    mixs.inputs["Fac"].default_value = 0.28
    oi = node(nt, "ShaderNodeObjectInfo", (-900, 200))
    ramp = node(nt, "ShaderNodeValToRGB", (-650, 200))
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (0.55, 0.30, 0.02, 1.0)   # golden yellow
    els[1].position, els[1].color = 1.0, (0.16, 0.07, 0.025, 1.0)  # dry brown
    for p, c in ((0.28, (0.62, 0.17, 0.012)), (0.52, (0.42, 0.045, 0.015)), (0.74, (0.30, 0.14, 0.03))):
        e = els.new(p)
        e.color = (*c, 1.0)
    nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])
    uv = node(nt, "ShaderNodeUVMap", (-900, -150))
    sep = node(nt, "ShaderNodeSeparateXYZ", (-700, -150))
    nt.links.new(uv.outputs["UV"], sep.inputs["Vector"])
    rib = node(nt, "ShaderNodeMath", (-500, -150), operation="SUBTRACT")
    rib.inputs[1].default_value = 0.5
    nt.links.new(sep.outputs["Y"], rib.inputs[0])
    absn = node(nt, "ShaderNodeMath", (-330, -150), operation="ABSOLUTE")
    nt.links.new(rib.outputs[0], absn.inputs[0])
    sm = node(nt, "ShaderNodeMapRange", (-160, -150))
    sm.inputs["From Min"].default_value = 0.0
    sm.inputs["From Max"].default_value = 0.05
    sm.inputs["To Min"].default_value = 0.62
    sm.inputs["To Max"].default_value = 1.0
    nt.links.new(absn.outputs[0], sm.inputs["Value"])
    mul = node(nt, "ShaderNodeMix", (150, 200), data_type="RGBA", blend_type="MULTIPLY")
    mul.inputs["Factor"].default_value = 1.0
    nt.links.new(ramp.outputs["Color"], mul.inputs[6])
    nt.links.new(sm.outputs["Result"], mul.inputs[7])
    nt.links.new(mul.outputs[2], bsdf.inputs["Base Color"])
    nt.links.new(mul.outputs[2], trans.inputs["Color"])
    nt.links.new(bsdf.outputs["BSDF"], mixs.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mixs.inputs[2])
    nt.links.new(mixs.outputs["Shader"], out.inputs["Surface"])
    return mat


def simple_material(name, color, roughness=0.8, noise_bump=0.0, noise_scale=8.0, color2=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    bsdf.inputs["Roughness"].default_value = roughness
    if color2 is None and noise_bump <= 0:
        bsdf.inputs["Base Color"].default_value = (*color, 1.0)
        return mat
    tc = node(nt, "ShaderNodeTexCoord", (-900, 0))
    nz = node(nt, "ShaderNodeTexNoise", (-650, 0))
    nz.inputs["Scale"].default_value = noise_scale
    nz.inputs["Detail"].default_value = 8.0
    nz.inputs["Roughness"].default_value = 0.62
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    ramp = node(nt, "ShaderNodeValToRGB", (-400, 150))
    ramp.color_ramp.elements[0].color = (*color, 1.0)
    ramp.color_ramp.elements[1].color = (*(color2 or color), 1.0)
    nt.links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    if noise_bump > 0:
        bp = node(nt, "ShaderNodeBump", (-200, -200))
        bp.inputs["Strength"].default_value = noise_bump
        bp.inputs["Distance"].default_value = 0.004
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], bsdf.inputs["Normal"])
    return mat


# ------------------------------------------------------------------------------------------------
# 世界：HDRI（自动找太阳方向并按机位旋转）+ mist 雾气
# ------------------------------------------------------------------------------------------------
class HdriWorld:
    def __init__(self, hdri_path, exposure_strength=1.0):
        import numpy as np
        self.img = bpy.data.images.load(hdri_path, check_existing=True)
        w, h = self.img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        self.img.pixels.foreach_get(px)
        px = px.reshape(h, w, 4)[..., :3]
        lum = px @ np.array([0.2126, 0.7152, 0.0722], dtype=np.float32)
        r, c = np.unravel_index(int(np.argmax(lum)), lum.shape)  # rows start at the bottom in Blender
        u, v = (c + 0.5) / w, (r + 0.5) / h
        # Blender equirect: u = 0.5 - atan2(y, x) / 2pi ; v = 0.5 + elevation / pi
        self.sun_az_img = math.degrees((0.5 - u) * 2.0 * math.pi)
        self.sun_el = math.degrees((v - 0.5) * math.pi)
        band = px[int(h * 0.50):int(h * 0.53)]            # just above the horizon
        self.horizon_rgb = tuple(float(x) for x in band.reshape(-1, 3).mean(axis=0))
        print(f"[HDRI] {os.path.basename(hdri_path)} sun az={self.sun_az_img:.1f} el={self.sun_el:.1f} "
              f"peak={float(lum.max()):.0f} horizon={tuple(round(x, 3) for x in self.horizon_rgb)}", flush=True)
        del px, lum

        world = bpy.data.worlds.new("Backyard_World")
        bpy.context.scene.world = world
        world.use_nodes = True
        nt = world.node_tree
        nt.nodes.clear()
        out = node(nt, "ShaderNodeOutputWorld", (600, 0))
        bg = node(nt, "ShaderNodeBackground", (350, 0))
        bg.inputs["Strength"].default_value = exposure_strength
        env = node(nt, "ShaderNodeTexEnvironment", (50, 0))
        env.image = self.img
        self.mapping = node(nt, "ShaderNodeMapping", (-200, 0))
        tc = node(nt, "ShaderNodeTexCoord", (-400, 0))
        nt.links.new(tc.outputs["Generated"], self.mapping.inputs["Vector"])
        nt.links.new(self.mapping.outputs["Vector"], env.inputs["Vector"])
        nt.links.new(env.outputs["Color"], bg.inputs["Color"])
        nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
        # HDRI 的太阳贴着地平线且被树干遮挡，直射光太弱 -> 加一盏同方位的暖色太阳灯给出主光和长影
        sun = bpy.data.lights.new("Sun_Key", "SUN")
        sun.energy = 4.2
        sun.angle = math.radians(1.2)
        sun.color = (1.0, 0.80, 0.58)
        self.sun = bpy.data.objects.new("Sun_Key", sun)
        bpy.context.scene.collection.objects.link(self.sun)
        self.sun_lamp_el = max(self.sun_el, 13.0)
        world.mist_settings.start = 4.0
        world.mist_settings.depth = 30.0
        world.mist_settings.falloff = "QUADRATIC"

    def set_sun_azimuth(self, az_deg):
        """Rotate the environment so the HDRI sun sits at world azimuth az_deg (atan2(y, x))."""
        rot = math.radians(self.sun_az_img - az_deg)
        self.mapping.inputs["Rotation"].default_value = (0.0, 0.0, rot)
        az, el = math.radians(az_deg), math.radians(self.sun_lamp_el)
        to_sun = Vector((math.cos(az) * math.cos(el), math.sin(az) * math.cos(el), math.sin(el)))
        self.sun.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()
        print(f"  [Sun] world azimuth {az_deg:.1f} deg, HDRI elevation {self.sun_el:.1f} deg, "
              f"key lamp elevation {self.sun_lamp_el:.1f} deg", flush=True)


def setup_compositor(haze_rgb):
    scene = bpy.context.scene
    bpy.context.view_layer.use_pass_mist = True
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = node(nt, "CompositorNodeRLayers", (-900, 0))
    comp = node(nt, "CompositorNodeComposite", (900, 0))
    # 1) 空气透视：远处叠一层与地平线同色的暖雾
    hz = node(nt, "CompositorNodeMixRGB", (-600, 100), blend_type="MIX")
    hz.inputs[2].default_value = (*[c * 0.9 for c in haze_rgb], 1.0)
    fac = node(nt, "CompositorNodeMath", (-750, -150), operation="MULTIPLY")
    fac.inputs[1].default_value = 0.30
    nt.links.new(rl.outputs["Mist"], fac.inputs[0])
    nt.links.new(fac.outputs[0], hz.inputs["Fac"])
    nt.links.new(rl.outputs["Image"], hz.inputs[1])
    # 2) 柔和辉光
    gl = node(nt, "CompositorNodeGlare", (-350, 100), glare_type="FOG_GLOW", quality="HIGH", mix=-0.88,
              threshold=1.6, size=8)
    nt.links.new(hz.outputs["Image"], gl.inputs["Image"])
    # 3) 暗角
    em = node(nt, "CompositorNodeEllipseMask", (-350, -250), width=0.92, height=0.95)
    blur = node(nt, "CompositorNodeBlur", (-150, -250), filter_type="FAST_GAUSS", use_relative=True,
                factor_x=28.0, factor_y=28.0)
    nt.links.new(em.outputs["Mask"], blur.inputs["Image"])
    mr = node(nt, "CompositorNodeMapRange", (50, -250))
    mr.inputs["To Min"].default_value = 0.74
    mr.inputs["To Max"].default_value = 1.0
    nt.links.new(blur.outputs["Image"], mr.inputs["Value"])
    vg = node(nt, "CompositorNodeMixRGB", (300, 50), blend_type="MULTIPLY")
    vg.inputs["Fac"].default_value = 1.0
    nt.links.new(gl.outputs["Image"], vg.inputs[1])
    nt.links.new(mr.outputs["Value"], vg.inputs[2])
    nt.links.new(vg.outputs["Image"], comp.inputs["Image"])


def setup_render(res_w, res_h, samples, device):
    parts.setup_render(res_w, res_h, samples, device)
    scene = bpy.context.scene
    c = scene.cycles
    c.use_adaptive_sampling = True
    c.adaptive_threshold = 0.012
    c.max_bounces = 10
    c.diffuse_bounces = 4
    c.glossy_bounces = 4
    c.transmission_bounces = 8
    c.transparent_max_bounces = 16
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.blur_glossy = 0.8
    c.sample_clamp_indirect = 8.0
    c.denoiser = "OPENIMAGEDENOISE"
    if hasattr(c, "denoising_use_gpu"):
        c.denoising_use_gpu = c.device == "GPU"
    scene.render.use_persistent_data = True     # build the BVH once, render every shot from it
    scene.render.film_transparent = False
    scene.view_settings.look = "AgX - Medium High Contrast"


# ------------------------------------------------------------------------------------------------
# 程序化几何：落叶、石板、栅栏、叶堆、斗内落叶
# ------------------------------------------------------------------------------------------------
def make_leaf_variants(col, mat, seed):
    rng = random.Random(seed)
    leaves = []
    specs = [  # (lobes, lobe depth, length m, width ratio, cup)
        (5, 0.42, 0.085, 0.95, 0.10),   # maple-like
        (5, 0.30, 0.070, 0.90, 0.16),
        (1, 0.00, 0.080, 0.48, 0.12),   # birch/elm-like oval
        (3, 0.22, 0.065, 0.75, 0.20),
    ]
    for i, (lobes, depth, length, wr, cup) in enumerate(specs):
        n = 44
        verts = [(0.0, 0.0, 0.004)]
        uvs = [(0.5, 0.5)]
        for k in range(n):
            t = 2 * math.pi * k / n
            if lobes > 1:
                r = 1.0 - depth * (0.5 - 0.5 * math.cos(lobes * t)) ** 0.7
                r *= 0.72 + 0.28 * math.cos(t) ** 2 if lobes == 3 else 1.0
            else:
                r = 1.0
            r *= 1.0 + 0.035 * math.sin(n * t / 2.0)      # serrated edge
            x = math.cos(t) * r * length * 0.5
            y = math.sin(t) * r * length * 0.5 * wr
            z = cup * (x * x + y * y) / (length * 0.5) + 0.004 + rng.uniform(-0.0006, 0.0006)
            z += 0.18 * x * x / length * (1 if i % 2 else -1)   # gentle curl along the length
            verts.append((x, y, z))
            uvs.append((x / length + 0.5, y / (length * wr) + 0.5))
        faces = [(0, 1 + k, 1 + (k + 1) % n) for k in range(n)]
        # stem
        sv = len(verts)
        verts += [(-length * 0.5, -0.0012, 0.004), (-length * 0.5, 0.0012, 0.004),
                  (-length * 0.78, 0.0012, 0.006), (-length * 0.78, -0.0012, 0.006)]
        uvs += [(0, 0.49), (0, 0.51), (0, 0.51), (0, 0.49)]
        faces.append((sv, sv + 1, sv + 2, sv + 3))
        ob = mesh_object(f"Leaf_Var{i}", verts, faces, col, uvs=uvs)
        ob.data.materials.append(mat)
        leaves.append(ob)
    return leaves


def make_stone(name, radius, rng, col, mat):
    n = 16
    top, bot = 0.012, -0.04
    verts, faces = [], []
    rs = [radius * rng.uniform(0.84, 1.08) for _ in range(n)]
    sx, sy = rng.uniform(0.85, 1.15), rng.uniform(0.7, 1.0)
    for k in range(n):
        t = 2 * math.pi * k / n
        r = rs[k]
        verts.append((math.cos(t) * r * sx, math.sin(t) * r * sy, bot))
        verts.append((math.cos(t) * r * sx * 0.96, math.sin(t) * r * sy * 0.96, top))
    verts.append((0, 0, top + 0.004))
    c = len(verts) - 1
    for k in range(n):
        a0, a1 = 2 * k, 2 * ((k + 1) % n)
        faces.append((a0, a1, a1 + 1, a0 + 1))
        faces.append((a0 + 1, a1 + 1, c))
    ob = mesh_object(name, verts, faces, col)
    ob.data.materials.append(mat)
    bev = ob.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.008
    bev.segments = 3
    bev.limit_method = "ANGLE"
    return ob


def build_path(col, seed, rock_tex):
    rng = random.Random(seed + 11)
    mat = pbr_world_box_material("Stone_Flag", rock_tex, scale=0.9, tint=(1.3, 1.24, 1.15), bump=1.0, box=True)
    stones = []
    for i, (x, y) in enumerate(PATH_POINTS):
        st = make_stone(f"Path_Stone_{i:02d}", rng.uniform(0.17, 0.21), rng, col, mat)
        st.location = (x + rng.uniform(-0.04, 0.04), y + rng.uniform(-0.04, 0.04), 0.0)
        st.rotation_euler = (rng.uniform(-0.015, 0.015), rng.uniform(-0.015, 0.015), rng.uniform(0, math.pi))
        stones.append(st)
    return stones


def build_fence(col, wood_tex):
    mat = pbr_world_box_material("Fence_Wood", wood_tex, scale=1.4, tint=(1.55, 1.38, 1.18), bump=0.8, box=True)
    picket_w, gap, h, thick = 0.095, 0.035, 1.05, 0.022
    # one shared picket mesh with a pointed top
    hw = picket_w / 2
    pv = [(-hw, -thick / 2, 0), (hw, -thick / 2, 0), (hw, -thick / 2, h), (0, -thick / 2, h + 0.06),
          (-hw, -thick / 2, h), (-hw, thick / 2, 0), (hw, thick / 2, 0), (hw, thick / 2, h),
          (0, thick / 2, h + 0.06), (-hw, thick / 2, h)]
    pf = [(0, 1, 2, 3, 4), (9, 8, 7, 6, 5), (0, 5, 6, 1), (1, 6, 7, 2), (2, 7, 8, 3), (3, 8, 9, 4), (4, 9, 5, 0)]
    proto = mesh_object("Fence_Picket_Mesh", pv, pf, col, smooth=False)
    proto.data.materials.append(mat)
    bev = proto.modifiers.new("Bevel", "BEVEL")
    bev.width = 0.004
    bev.segments = 2

    def box(name, size, loc):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=loc)
        b = bpy.context.active_object
        b.name = name
        b.scale = size
        link_only(b, col)
        b.data.materials.append(mat)
        bm = b.modifiers.new("Bevel", "BEVEL")
        bm.width = 0.006
        bm.segments = 2
        return b

    def run(p0, p1, tag):
        p0, p1 = Vector(p0), Vector(p1)
        d = p1 - p0
        length = d.length
        ang = math.atan2(d.y, d.x)
        n = int(length / (picket_w + gap))
        for k in range(n):
            t = (k + 0.5) * (picket_w + gap)
            pos = p0 + d.normalized() * t
            o = bpy.data.objects.new(f"Fence_{tag}_Picket_{k:03d}", proto.data)
            col.objects.link(o)
            o.location = (pos.x, pos.y, 0.02)
            o.rotation_euler = (0, 0, ang)
        mid = (p0 + p1) / 2
        nrm = Vector((-math.sin(ang), math.cos(ang), 0)) * (thick / 2 + 0.022)
        for zz in (0.28, 0.82):
            r = box(f"Fence_{tag}_Rail_{zz}", (length, 0.04, 0.085), (mid.x + nrm.x, mid.y + nrm.y, zz))
            r.rotation_euler = (0, 0, ang)
        k = 0
        posts = max(2, int(length / 2.2) + 1)
        for k in range(posts):
            pos = p0 + d * (k / (posts - 1))
            b = box(f"Fence_{tag}_Post_{k}", (0.09, 0.09, 1.2), (pos.x + nrm.x * 2.2, pos.y + nrm.y * 2.2, 0.6))
            b.rotation_euler = (0, 0, ang)

    run((FENCE_LEFT_X, FENCE_BACK_Y), (4.8, FENCE_BACK_Y), "Back")
    run((FENCE_LEFT_X, -3.6), (FENCE_LEFT_X, FENCE_BACK_Y), "Left")
    proto.hide_render = True
    proto.hide_viewport = True


def heightfield(name, col, cx, cy, sx, sy, z_of, res=24, mat=None):
    """Grid over [cx±sx/2, cy±sy/2]; z_of(nx, ny) with nx, ny in [-1, 1]."""
    verts, faces = [], []
    for j in range(res + 1):
        for i in range(res + 1):
            nx, ny = -1 + 2 * i / res, -1 + 2 * j / res
            verts.append((cx + nx * sx / 2, cy + ny * sy / 2, z_of(nx, ny)))
    for j in range(res):
        for i in range(res):
            a = j * (res + 1) + i
            faces.append((a, a + 1, a + res + 2, a + res + 1))
    ob = mesh_object(name, verts, faces, col)
    if mat:
        ob.data.materials.append(mat)
    return ob


def build_lawn(col, mat, exclusions, leaf_boosts, step=0.1):
    """Lawn grid (ends just behind the fence) with vertex groups for grass, fence-edge tufts and leaves."""
    x0, x1 = FENCE_LEFT_X - 0.25, 8.0
    y0, y1 = -8.0, FENCE_BACK_Y + 0.25
    nx, ny = int((x1 - x0) / step), int((y1 - y0) / step)
    verts, faces = [], []
    for j in range(ny + 1):
        for i in range(nx + 1):
            verts.append((x0 + i * step, y0 + j * step, 0.0))
    for j in range(ny):
        for i in range(nx):
            a = j * (nx + 1) + i
            faces.append((a, a + 1, a + nx + 2, a + nx + 1))
    ob = mesh_object("Lawn", verts, faces, col, smooth=False)
    ob.data.materials.append(mat)
    vg_g = ob.vertex_groups.new(name="grass")
    vg_e = ob.vertex_groups.new(name="grass_edge")
    vg_l = ob.vertex_groups.new(name="leaves")
    for idx, (x, y, _) in enumerate(verts):
        p = Vector((x, y, 0))
        g = 1.0
        for ex in exclusions:
            g = min(g, ex(p))
        if y > FENCE_BACK_Y - 0.05 or x < FENCE_LEFT_X + 0.05:
            g = 0.0
        # taller tufts along the fence base
        de = min(abs(y - FENCE_BACK_Y), abs(x - FENCE_LEFT_X))
        edge = max(0.0, 1.0 - de / 0.55) if (y < FENCE_BACK_Y and x > FENCE_LEFT_X) else 0.0
        leaf = 0.22 + 0.55 * max(0.0, 1.0 - de / 1.6)
        for (c, r, w) in leaf_boosts:
            d = (p - Vector((c[0], c[1], 0))).length
            leaf += w * max(0.0, 1.0 - d / r)
        vg_g.add([idx], max(0.0, g) * (1.0 - edge), "REPLACE")
        vg_e.add([idx], edge * max(0.0, g), "REPLACE")
        vg_l.add([idx], min(1.0, leaf), "REPLACE")
    # far ground so the HDRI's own ground never shows under the horizon line
    bpy.ops.mesh.primitive_plane_add(size=160.0, location=(0, 0, -0.012))
    far = bpy.context.active_object
    far.name = "Ground_Far"
    link_only(far, col)
    far.data.materials.append(mat)
    far.visible_camera = False      # camera sees the HDRI forest floor beyond the fence, not a flat plane
    far.visible_glossy = False
    return ob


# ------------------------------------------------------------------------------------------------
# Geometry Nodes 散布
# ------------------------------------------------------------------------------------------------
def scatter(target, name, density, instance_col=None, instance_obj=None, vgroup=None, scale=(0.8, 1.2),
            tilt=0.12, keep_base=True, seed=0, normal_align=True):
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = node(ng, "NodeGroupInput", (-1200, 0))
    go = node(ng, "NodeGroupOutput", (900, 0))
    dist = node(ng, "GeometryNodeDistributePointsOnFaces", (-800, 0), distribute_method="RANDOM")
    ng.links.new(gi.outputs[0], dist.inputs["Mesh"])
    dist.inputs["Seed"].default_value = seed
    if vgroup:
        na = node(ng, "GeometryNodeInputNamedAttribute", (-1200, -250), data_type="FLOAT")
        na.inputs["Name"].default_value = vgroup
        mul = node(ng, "ShaderNodeMath", (-1000, -250), operation="MULTIPLY")
        mul.inputs[1].default_value = density
        ng.links.new(na.outputs["Attribute"], mul.inputs[0])
        ng.links.new(mul.outputs[0], dist.inputs["Density"])
    else:
        dist.inputs["Density"].default_value = density
    rv = node(ng, "FunctionNodeRandomValue", (-800, -300), data_type="FLOAT_VECTOR")
    rv.inputs["Min"].default_value = (-tilt, -tilt, 0.0)
    rv.inputs["Max"].default_value = (tilt, tilt, 2 * math.pi)
    rv.inputs["Seed"].default_value = seed + 1
    e2r = node(ng, "FunctionNodeEulerToRotation", (-550, -300))
    ng.links.new(rv.outputs["Value"], e2r.inputs["Euler"])
    rot = node(ng, "FunctionNodeRotateRotation", (-300, -150), rotation_space="LOCAL")
    if normal_align:
        ng.links.new(dist.outputs["Rotation"], rot.inputs["Rotation"])
    ng.links.new(e2r.outputs["Rotation"], rot.inputs["Rotate By"])
    rs = node(ng, "FunctionNodeRandomValue", (-300, -400), data_type="FLOAT")
    rs.inputs[2].default_value = scale[0]
    rs.inputs[3].default_value = scale[1]
    rs.inputs["Seed"].default_value = seed + 2
    iop = node(ng, "GeometryNodeInstanceOnPoints", (100, 0))
    ng.links.new(dist.outputs["Points"], iop.inputs["Points"])
    ng.links.new(rot.outputs["Rotation"], iop.inputs["Rotation"])
    ng.links.new(rs.outputs[1], iop.inputs["Scale"])
    if instance_col is not None:
        ci = node(ng, "GeometryNodeCollectionInfo", (-300, 250), transform_space="ORIGINAL")
        ci.inputs["Collection"].default_value = instance_col
        ci.inputs["Separate Children"].default_value = True
        ci.inputs["Reset Children"].default_value = True
        ng.links.new(ci.outputs["Instances"], iop.inputs["Instance"])
        iop.inputs["Pick Instance"].default_value = True
        ri = node(ng, "FunctionNodeRandomValue", (-300, 450), data_type="INT")
        ri.inputs[4].default_value = 0
        ri.inputs[5].default_value = len(instance_col.objects) - 1
        ri.inputs["Seed"].default_value = seed + 3
        ng.links.new(ri.outputs[2], iop.inputs["Instance Index"])
    else:
        oi = node(ng, "GeometryNodeObjectInfo", (-300, 250), transform_space="ORIGINAL")
        oi.inputs["Object"].default_value = instance_obj
        oi.inputs["As Instance"].default_value = True
        ng.links.new(oi.outputs["Geometry"], iop.inputs["Instance"])
    if keep_base:
        join = node(ng, "GeometryNodeJoinGeometry", (500, 0))
        ng.links.new(iop.outputs["Instances"], join.inputs[0])
        ng.links.new(gi.outputs[0], join.inputs[0])
        ng.links.new(join.outputs[0], go.inputs[0])
    else:
        ng.links.new(iop.outputs["Instances"], go.inputs[0])
    mod = target.modifiers.new(name, "NODES")
    mod.node_group = ng
    return mod


# ------------------------------------------------------------------------------------------------
# 外部模型：草丛（鲜草 / 枯草两种贴图）、足球
# ------------------------------------------------------------------------------------------------
def import_gltf(path, col):
    before = set(bpy.data.objects)
    bpy.ops.import_scene.gltf(filepath=path)
    new = [o for o in bpy.data.objects if o not in before]
    for o in new:
        link_only(o, col)
    return new


def load_grass(cache, res, src_col):
    path, extras = ph_model("grass_medium_01", res, cache, extra_maps=("dry_diff",))
    objs = [o for o in import_gltf(path, src_col) if o.type == "MESH"]
    dry_img = bpy.data.images.load(extras["dry_diff"], check_existing=True)
    variants = []
    for o in objs:
        o.parent = None
        o.location = (0, 0, 0)
        o.rotation_euler = (0, 0, 0)
        bpy.context.view_layer.update()
        dims = o.dimensions
        for m in o.data.materials:
            if m is None or not m.use_nodes:
                continue
            nt = m.node_tree
            bsdf = next((n for n in nt.nodes if n.type == "BSDF_PRINCIPLED"), None)
            if bsdf is None or not bsdf.inputs["Base Color"].links:
                continue
            fresh = bsdf.inputs["Base Color"].links[0].from_socket
            tex = bsdf.inputs["Base Color"].links[0].from_node
            dry = node(nt, "ShaderNodeTexImage", (tex.location.x, tex.location.y - 320))
            dry.image = dry_img
            if tex.inputs.get("Vector") and tex.inputs["Vector"].links:
                nt.links.new(tex.inputs["Vector"].links[0].from_socket, dry.inputs["Vector"])
            oi = node(nt, "ShaderNodeObjectInfo", (tex.location.x, tex.location.y + 260))
            gt = node(nt, "ShaderNodeMath", (tex.location.x + 200, tex.location.y + 260), operation="GREATER_THAN")
            gt.inputs[1].default_value = 0.58            # ≈40 % 的草丛用枯草贴图：秋天的草坪
            nt.links.new(oi.outputs["Random"], gt.inputs[0])
            mix = node(nt, "ShaderNodeMix", (tex.location.x + 300, tex.location.y), data_type="RGBA")
            nt.links.new(gt.outputs[0], mix.inputs["Factor"])
            nt.links.new(fresh, mix.inputs[6])
            nt.links.new(dry.outputs["Color"], mix.inputs[7])
            nt.links.new(mix.outputs[2], bsdf.inputs["Base Color"])
        variants.append(o)
        print(f"  [Grass] {o.name}: {tuple(round(d, 3) for d in dims)} m", flush=True)
    return variants


def load_football(cache, res, col, loc):
    path, _ = ph_model("football", res, cache)
    objs = import_gltf(path, col)
    for o in [o for o in objs if "deflated" in o.name.lower()]:   # the glTF ships an inflated + deflated ball
        objs.remove(o)
        bpy.data.objects.remove(o, do_unlink=True)
    meshes = [o for o in objs if o.type == "MESH"]
    root = bpy.data.objects.new("Football_ROOT", None)
    col.objects.link(root)
    for o in objs:
        if o.parent is None:
            o.parent = root
    bpy.context.view_layer.update()
    zs = [(o.matrix_world @ Vector(c)).z for o in meshes for c in o.bound_box]
    size = max(zs) - min(zs)
    s = 0.21 / size if size > 0 else 1.0
    root.scale = (s, s, s)
    root.location = (loc[0], loc[1], -min(zs) * s - 0.006)
    root.rotation_euler = (0.3, 0.2, 0.9)
    print(f"  [Football] native size {size:.3f} m -> scaled to 0.21 m", flush=True)


# ------------------------------------------------------------------------------------------------
# 拖拉机组：导入后整体挂到一个空物体上，便于整组平移 / 旋转
# ------------------------------------------------------------------------------------------------
def load_tractor_group(name, assets_dir, catalog, mats, tractor, scheme, tilt):
    before = set(bpy.data.objects)
    parts.load_tractor_set(assets_dir, catalog, mats, tractor, scheme, (0, 0, 0), tilt=tilt)
    new = [o for o in bpy.data.objects if o not in before]
    grp = bpy.data.objects.new(name, None)
    bpy.context.scene.collection.objects.link(grp)
    for o in new:
        if o.parent is None:
            o.parent = grp
    hinge = next((o for o in new if o.name.endswith("_DumpHinge")), None)
    return grp, hinge


def place(grp, cfg):
    grp.location = Vector(cfg["loc"])
    grp.rotation_euler = (0, 0, math.radians(cfg["yaw_deg"]))
    bpy.context.view_layer.update()


def footprint_exclusion(cfg, margin=0.06, soft=0.12):
    """Grass weight 0 under the tractor + trailer footprint (with a soft edge)."""
    yaw = math.radians(cfg["yaw_deg"])
    inv = Matrix.Rotation(-yaw, 4, "Z")
    origin = Vector(cfg["loc"])
    xmin, xmax, ymin, ymax = -1.72 - margin, 0.07 + margin, -0.34 - margin, 0.34 + margin

    def f(p):
        q = inv @ (p - origin)
        dx = max(xmin - q.x, 0.0, q.x - xmax)
        dy = max(ymin - q.y, 0.0, q.y - ymax)
        d = math.hypot(dx, dy)
        return min(1.0, d / soft)
    return f


def disc_exclusion(center, r, soft=0.08):
    c = Vector((center[0], center[1], 0))

    def f(p):
        return min(1.0, max(0.0, ((p - c).length - r) / soft))
    return f


def world_of(cfg, local_xy):
    yaw = math.radians(cfg["yaw_deg"])
    x, y = local_xy
    return (cfg["loc"][0] + x * math.cos(yaw) - y * math.sin(yaw),
            cfg["loc"][1] + x * math.sin(yaw) + y * math.cos(yaw))


def fill_trailer(grp, hinge, col, leaf_col, litter_mat, density, seed, emptied=False):
    """Leaf load inside the trailer bed (inner floor x∈[-1.666,-1.166], y∈[-0.16,0.16], floor z 0.259)."""
    base, crown = (0.33, 0.07) if emptied else (0.43, 0.12)

    def z(nx, ny):
        return base + crown * (1 - nx * nx) * (1 - ny * ny) + 0.012 * math.sin(7 * nx + 3 * ny)
    hf = heightfield(f"{grp.name}_TrailerLeafBed", col, -1.416, 0.0, 0.47, 0.30, z, res=18, mat=litter_mat)
    hf.parent = hinge if hinge is not None else grp
    if hinge is not None:
        # leaf bed is modelled in the *untilted* bed frame -> it tilts together with the bed
        hf.matrix_parent_inverse = Matrix.Translation(hinge.location).inverted()
    scatter(hf, f"{grp.name}_TrailerLeaves", density, instance_col=leaf_col, scale=(0.75, 1.25), tilt=0.5,
            seed=seed)
    return hf


def leaf_pile(name, col, center, leaf_col, litter_mat, density, seed, r=(0.42, 0.34), h=0.2):
    def z(nx, ny):
        d = min(1.0, nx * nx + ny * ny)
        return h * (1 - d) ** 1.3 - 0.01 + 0.015 * math.sin(5 * nx) * math.cos(4 * ny)
    hf = heightfield(name, col, center[0], center[1], 2 * r[0], 2 * r[1], z, res=24, mat=litter_mat)
    scatter(hf, name + "_Leaves", density, instance_col=leaf_col, scale=(0.75, 1.3), tilt=0.6, seed=seed)
    return hf


def falling_leaves(col, leaf_objs, start, end, n, seed):
    rng = random.Random(seed)
    s, e = Vector(start), Vector(end)
    for k in range(n):
        t = rng.random()
        p = s.lerp(e, t) + Vector((rng.uniform(-0.12, 0.12), rng.uniform(-0.15, 0.15), rng.uniform(-0.05, 0.08)))
        src = rng.choice(leaf_objs)
        o = bpy.data.objects.new(f"Leaf_Falling_{k:02d}", src.data)
        col.objects.link(o)
        o.location = p
        o.rotation_euler = (rng.uniform(-1.2, 1.2), rng.uniform(-1.2, 1.2), rng.uniform(0, 6.28))
        sc = rng.uniform(0.8, 1.2)
        o.scale = (sc, sc, sc)


# ------------------------------------------------------------------------------------------------
# 组装 + 渲染
# ------------------------------------------------------------------------------------------------
def build_scene(args, q, cache):
    parts.clear_scene()
    res_w, res_h = [int(x) for x in args.res.lower().split("x")]
    setup_render(res_w, res_h, args.samples, args.device)
    scene = bpy.context.scene
    scene.view_settings.exposure = args.exposure

    world = HdriWorld(ph_hdri(args.hdri, q["hdri"], cache), exposure_strength=0.85)
    setup_compositor(world.horizon_rgb)

    env_col = new_collection("Environment")
    src_col = new_collection("_ScatterSources", exclude=False)
    leaf_src = new_collection("_LeafVariants", parent=src_col)
    grass_src = new_collection("_GrassVariants", parent=src_col)

    # tractors
    manifest = args.manifest or os.path.join(args.assets_dir, "parts_color_manifest.json")
    catalog = parts.PartsCatalog(manifest)
    mats = parts.build_materials()
    green, _ = load_tractor_group("SET_T990_green", args.assets_dir, catalog, mats, "t990", "green", 0.0)
    red, red_hinge = load_tractor_group("SET_T880_red", args.assets_dir, catalog, mats, "t880", "red",
                                        RED_TILT_DEG)

    # leaf sources + trailer loads (built in tractor-local space, then the groups are placed)
    leaf_mat = leaf_material()
    leaf_objs = make_leaf_variants(leaf_src, leaf_mat, args.seed)
    litter = simple_material("Leaf_Litter_Base", (0.11, 0.05, 0.018), roughness=0.85, noise_bump=0.6,
                             noise_scale=40.0, color2=(0.24, 0.10, 0.02))
    fill_trailer(green, None, env_col, leaf_src, litter, q["leaves_trailer"], args.seed + 20)
    fill_trailer(red, red_hinge, env_col, leaf_src, litter, q["leaves_trailer"] * 0.8, args.seed + 21,
                 emptied=True)
    place(green, GREEN_SET)
    place(red, RED_SET)

    # dumped pile behind the red trailer's rear gate + a few leaves in the air
    pile_c = world_of(RED_SET, (-2.02, 0.0))
    gate = world_of(RED_SET, (-1.74, 0.0))
    leaf_pile("Leaf_Pile_Dump", env_col, pile_c, leaf_src, litter, q["leaves_pile"], args.seed + 30)
    falling_leaves(env_col, leaf_objs, (gate[0], gate[1], 0.36), (pile_c[0], pile_c[1], 0.18), 18, args.seed + 31)

    # ground / path / fence / props
    grass_tex = ph_texture("leafy_grass", q["tex"], cache)
    wood_tex = ph_texture("weathered_planks", q["tex"], cache)
    stones = build_path(env_col, args.seed, ph_texture("rock_face_04", q["tex"], cache))
    exclusions = [footprint_exclusion(GREEN_SET), footprint_exclusion(RED_SET),
                  disc_exclusion(pile_c, 0.42), disc_exclusion(FOOTBALL_POS, 0.16)]
    exclusions += [disc_exclusion((s.location.x, s.location.y), 0.2, soft=0.06) for s in stones]
    lawn = build_lawn(env_col, ground_material(grass_tex), exclusions,
                      leaf_boosts=[(pile_c, 1.2, 0.8), ((FENCE_LEFT_X, FENCE_BACK_Y), 2.5, 0.5)])
    build_fence(env_col, wood_tex)
    load_football(cache, q["model"], env_col, FOOTBALL_POS)

    grass_objs = load_grass(cache, q["model"], grass_src)
    edge_src = new_collection("_GrassEdgeVariants", parent=src_col)
    lawn_set = [o for o in grass_objs if any(k in o.name for k in ("large", "mid", "small"))] or grass_objs
    edge_set = [o for o in grass_objs if any(k in o.name for k in ("tall", "mid"))] or grass_objs
    for o in grass_objs:
        link_only(o, grass_src)
        if o not in lawn_set:
            grass_src.objects.unlink(o)
            src_col.objects.link(o)
    for o in edge_set:
        edge_src.objects.link(o)
    # mowed lawn ~6-9 cm, fence-edge tufts ~30-45 cm
    gh = sorted(o.dimensions.z for o in lawn_set)[len(lawn_set) // 2]
    gs = 0.075 / max(gh, 1e-3)
    eh = max(o.dimensions.z for o in edge_set)
    es = 0.38 / max(eh, 1e-3)
    print(f"  [Grass] lawn variants={len(lawn_set)} scale={gs:.2f}, edge variants={len(edge_set)} scale={es:.2f}",
          flush=True)
    scatter(lawn, "Scatter_Grass", q["grass"], instance_col=grass_src, vgroup="grass",
            scale=(gs * 0.75, gs * 1.25), tilt=0.08, seed=args.seed + 40)
    # stacked modifiers: each one distributes on the real lawn mesh only and joins its instances to the input
    scatter(lawn, "Scatter_GrassEdge", q["grass_edge"], instance_col=edge_src, vgroup="grass_edge",
            scale=(es * 0.8, es * 1.2), tilt=0.12, seed=args.seed + 41)
    scatter(lawn, "Scatter_LawnLeaves", q["leaves_ground"], instance_col=leaf_src, vgroup="leaves",
            scale=(0.8, 1.2), tilt=0.18, seed=args.seed + 42)

    # scatter sources must not render at the origin
    bpy.context.view_layer.layer_collection.children[src_col.name].exclude = True
    return world


def render_shot(name, cfg, world, outdir, base_exposure=0.0):
    scene = bpy.context.scene
    scene.view_settings.exposure = base_exposure + cfg.get("exposure", 0.0)   # per-shot EV offset
    cam_obj = bpy.data.objects.get("Camera")
    if cam_obj is None:
        cam = bpy.data.cameras.new("Camera")
        cam_obj = bpy.data.objects.new("Camera", cam)
        scene.collection.objects.link(cam_obj)
    cam = cam_obj.data
    cam.lens = cfg["lens"]
    cam.sensor_fit = "AUTO"
    cam.sensor_width = 36.0
    cam.clip_start = 0.02
    cam.clip_end = 400.0
    cam_obj.location = Vector(cfg["loc"])
    look_at(cam_obj, cfg["target"])
    focus = Vector(cfg["focus"] or cfg["target"])
    cam.dof.use_dof = True
    cam.dof.focus_distance = (focus - cam_obj.location).length
    cam.dof.aperture_fstop = cfg["fstop"]
    cam.dof.aperture_blades = 7
    scene.camera = cam_obj
    cam_az = math.degrees(math.atan2(cfg["loc"][1] - cfg["target"][1], cfg["loc"][0] - cfg["target"][0]))
    world.set_sun_azimuth(cam_az + cfg["sun_rel"])
    path = os.path.join(outdir, f"{name}.png")
    scene.render.filepath = path
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    print(f"[Saved] {path} ({time.time() - t0:.0f}s)", flush=True)
    return path


def contact_sheet(paths, out_path):
    import numpy as np
    tiles = []
    for p in paths:
        img = bpy.data.images.load(p, check_existing=False)
        w, h = img.size
        px = np.empty(w * h * 4, dtype=np.float32)
        img.pixels.foreach_get(px)
        tiles.append(px.reshape(h, w, 4))
        bpy.data.images.remove(img)
    h, w = tiles[0].shape[:2]
    gap = max(4, w // 60)
    sheet = np.ones((h, len(tiles) * w + (len(tiles) - 1) * gap, 4), dtype=np.float32)
    sheet[..., :3] = 0.06
    for i, t in enumerate(tiles):
        sheet[:, i * (w + gap):i * (w + gap) + w] = t
    out = bpy.data.images.new("Sheet", width=sheet.shape[1], height=h, alpha=False)
    out.pixels.foreach_set(sheet.reshape(-1))
    out.filepath_raw = out_path
    out.file_format = "PNG"
    out.save()
    print(f"[ContactSheet] {out_path}", flush=True)


def main():
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    cache = args.cache_dir or os.path.join(args.outdir, "_polyhaven")
    q = QUALITY[args.quality]
    t0 = time.time()
    world = build_scene(args, q, cache)
    print(f"[Scene] built in {time.time() - t0:.0f}s", flush=True)
    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(args.outdir, "tractor_backyard_scene.blend"))
    names = list(SHOTS) if args.shots == "all" else [s.strip() for s in args.shots.split(",") if s.strip()]
    paths = [render_shot(n, SHOTS[n], world, args.outdir, args.exposure) for n in names]
    if len(paths) > 1:
        contact_sheet(paths, os.path.join(args.outdir, "00_contact_sheet.png"))
    print("SCENE_DONE", flush=True)


if __name__ == "__main__":
    main()
