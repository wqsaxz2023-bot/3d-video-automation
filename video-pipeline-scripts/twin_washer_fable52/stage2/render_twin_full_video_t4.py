#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_twin_full_video_t4.py
============================
《经纬 · WARP & WEFT》45 秒（1350 帧 @ 30 fps，1080×1920）双滚筒洗衣机全片渲染脚本
复用 render_twin_calibration_t4.py 的精确装配、材质（防灰发白）、彩屏与质检内核。

用法（Colab T4）：
  # 1) 关键帧抽检（16 镜代表帧，约 3 分钟）
  blender -b --factory-startup -P render_twin_full_video_t4.py -- \
    --assets-dir /content/twin_assets --parts-map ... --outdir .../keyframes \
    --frames 40,120,200,290,370,440,520,600,710,820,900,980,1060,1140,1220,1295 --samples 48

  # 2) 全片断点续渲（1350 帧，自动跳过已存在帧）
  blender -b --factory-startup -P render_twin_full_video_t4.py -- \
    --assets-dir /content/twin_assets --parts-map ... --outdir .../frames \
    --start-frame 0 --end-frame 1349 --samples 48 --res 1080x1920 --device auto
"""

import argparse
import glob
import json
import math
import os
import sys
import time

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPT_DIR not in sys.path:
    sys.path.insert(0, SCRIPT_DIR)

import bpy
from mathutils import Matrix, Quaternion, Vector

import render_twin_calibration_t4 as cal

TOTAL_FRAMES = 1350
FPS = 30.0

# 16 镜时间表（与渲染计划 §4 严格对齐，共计 1350 帧 = 45.0s）
SHOTS = [
    ("S01", 0, 79),      # 竖版灰 · 经线光丝
    ("S02", 80, 159),    # 竖版灰 · 底座升至门心
    ("S03", 160, 239),   # 竖版灰白并立
    ("S04", 240, 319),   # 竖版白 · 圆屏点亮 0:32 / En
    ("S05", 320, 399),   # 竖版白 · 双门开启 100°
    ("S06", 400, 479),   # 竖版白 · 上桶内桶+白提升筋同步转动
    ("S07", 480, 559),   # 竖版白 · 仅上桶洗涤运行
    ("S08", 560, 639),   # 竖版白 · 推入圆屏
    ("S09", 640, 779),   # 竖→横 · 圆屏不动、世界转 -90°
    ("S10", 780, 859),   # 横版 · 白下灰上壁龛展示
    ("S11", 860, 939),   # 横版灰 · 左桶单脱高速旋转
    ("S12", 940, 1019),  # 横版白 · 右桶加热洗（琥珀光）
    ("S13", 1020, 1099), # 横版灰 · PTC 热风烘干透视气流（后上方出风口排出）
    ("S14", 1100, 1179), # 横版白 · 右桶蓝光抑菌
    ("S15", 1180, 1239), # 横版灰 · 左右双门开启 100°
    ("S16", 1240, 1349), # 尾声 · 四台经纬同框
]


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3.0 - 2.0 * t)


def shot_for_frame(f):
    for name, s, e in SHOTS:
        if s <= f <= e:
            t = (f - s) / max(1, e - s)
            return name, s, e, t
    return "S16", 1240, 1349, 1.0


def parse_video_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser(description="《经纬》45s 全片渲染（Blender 4.2 Cycles）")
    ap.add_argument("--assets-dir", required=True)
    ap.add_argument("--parts-map", default=None)
    ap.add_argument("--outdir", default="./twin_full_frames")
    ap.add_argument("--start-frame", type=int, default=0)
    ap.add_argument("--end-frame", type=int, default=TOTAL_FRAMES - 1)
    ap.add_argument("--frames", default=None, help="指定逗号分隔帧号（用于关键帧抽检）")
    ap.add_argument("--samples", type=int, default=48)
    ap.add_argument("--res", default="1080x1920")
    ap.add_argument("--percent", type=int, default=100)
    ap.add_argument("--device", default="auto", choices=["auto", "optix", "cuda", "cpu"])
    ap.add_argument("--stage", default="graphite", choices=["graphite", "porcelain"])
    ap.add_argument("--panel-res", type=int, default=1024)
    ap.add_argument("--panel-strength", type=float, default=3.2)
    ap.add_argument("--font", default=None)
    ap.add_argument("--bloom", type=float, default=0.12)
    ap.add_argument("--force", action="store_true", help="覆盖已存在帧")
    ap.add_argument("--seed", type=int, default=7)
    return ap.parse_args(argv)


def add_glow_ring(coll, name, center, normal, radius, thickness, color, strength):
    """在桶内创建自发光环（用于加热琥珀光 / 蓝光抑菌）。"""
    nu, nv = 64, 8
    n = Vector(normal).normalized()
    ref = Vector((1, 0, 0)) if abs(n.x) < 0.8 else Vector((0, 0, 1))
    u = n.cross(ref).normalized()
    v = n.cross(u).normalized()
    verts, faces = [], []
    for i in range(nu):
        a = 2 * math.pi * i / nu
        radial = u * math.cos(a) + v * math.sin(a)
        for j in range(nv):
            b = 2 * math.pi * j / nv
            p = Vector(center) + radial * (radius + thickness * math.cos(b)) + n * (thickness * math.sin(b))
            verts.append(tuple(p))
    for i in range(nu):
        for j in range(nv):
            a = i * nv + j
            b2 = ((i + 1) % nu) * nv + j
            c2 = ((i + 1) % nu) * nv + (j + 1) % nv
            d = i * nv + (j + 1) % nv
            faces.append((a, b2, c2, d))
    mat = bpy.data.materials.new(name + "_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = color + (1.0,)
    em.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs[0])
    ob = cal._mesh_obj(name, verts, faces, coll, mat)
    ob.visible_shadow = False
    return ob


def add_airflow_splines(coll, pts, color=(1.0, 0.58, 0.22), strength=6.0, radius=0.0045):
    """沿着风道路径生成暖色热风“纬线”发光曲线（S13 专用）。"""
    cu = bpy.data.curves.new("TW_airflow_curve", "CURVE")
    cu.dimensions = "3D"
    cu.bevel_depth = radius
    cu.bevel_resolution = 4
    sp = cu.splines.new("NURBS")
    sp.points.add(len(pts) - 1)
    for i, p in enumerate(pts):
        sp.points[i].co = (p[0], p[1], p[2], 1.0)
    sp.use_endpoint_u = True
    mat = bpy.data.materials.new("TW_airflow_mat")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = color + (1.0,)
    em.inputs["Strength"].default_value = strength
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs[0])
    cu.materials.append(mat)
    ob = bpy.data.objects.new("TW_airflow", cu)
    coll.objects.link(ob)
    ob.visible_shadow = False
    return ob


def set_shell_xray(inst, alpha=0.22):
    """S13 透视段：外壳/后壳切为半透 22%，显出内部风道与后上方出风口。"""
    mat = bpy.data.materials.get("TW_xray_shell")
    if mat is None:
        mat = bpy.data.materials.new("TW_xray_shell")
        mat.use_nodes = True
        nt = mat.node_tree
        nt.nodes.clear()
        tr = nt.nodes.new("ShaderNodeBsdfTransparent")
        gl = nt.nodes.new("ShaderNodeBsdfPrincipled")
        gl.inputs["Base Color"].default_value = (0.24, 0.25, 0.27, 1.0)
        gl.inputs["Metallic"].default_value = 0.85
        gl.inputs["Roughness"].default_value = 0.25
        mx = nt.nodes.new("ShaderNodeMixShader")
        mx.inputs["Fac"].default_value = alpha
        out = nt.nodes.new("ShaderNodeOutputMaterial")
        nt.links.new(tr.outputs[0], mx.inputs[1])
        nt.links.new(gl.outputs[0], mx.inputs[2])
        nt.links.new(mx.outputs[0], out.inputs[0])
    for pid in (0, 235):
        for o in inst.parts.get(pid, []):
            cal.assign_material(o, mat)
            o.visible_shadow = False


def render_frame(ctx, frame_idx, out_png):
    scene = ctx["scene"]
    coll = ctx["coll"]
    args = ctx["args"]
    cal.clear_shot(coll)
    ctx["mats"].reset_view()

    shot, s0, s1, t = shot_for_frame(frame_idx)
    st = smoothstep(t)

    # 默认参数
    insts = []
    cam_yaw = -15.0
    cam_pitch = 6.0
    cam_focal = 70.0
    cam_margin = 0.09
    grad_scale = 1.0
    fill = False
    has_shelf = False
    shelf_top = 0.0
    custom_cam = None

    if shot == "S01":
        # 竖版灰 · 经线光丝扫过
        inst = cal.build_instance(ctx, "vertical", "grey", "grey0", {})
        for d in inst.decals.values():
            d.hide_render = True
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 0.0, {})
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal = lerp(-8.0, -14.0, st), 5.0, lerp(100.0, 94.0, st)
        grad_scale = lerp(0.08, 0.55, st)

    elif shot == "S02":
        # 竖版灰 · 底座升至门心
        inst = cal.build_instance(ctx, "vertical", "grey", "grey0", {})
        for d in inst.decals.values():
            d.hide_render = True
        lo, hi = cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 0.0, {})
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal = lerp(-16.0, -12.0, st), lerp(2.0, 7.0, st), 85.0
        grad_scale = lerp(0.6, 1.0, st)

    elif shot == "S03":
        # 竖版灰白并立（防发白同框）
        g = cal.build_instance(ctx, "vertical", "grey", "grey0", {})
        w = cal.build_instance(ctx, "vertical", "white", "white1", {})
        for d in list(g.decals.values()) + list(w.decals.values()):
            d.hide_render = True
        cal.place_instance(ctx, g, -0.215, 0.0, 0.0)
        cal.place_instance(ctx, w, 0.215, 0.0, 0.0)
        cal.pose_instance(g, 0.0, {})
        cal.pose_instance(w, 0.0, {})
        insts = [g, w]
        cam_yaw, cam_pitch, cam_focal, cam_margin = lerp(-12.0, -6.0, st), 5.0, 62.0, 0.07

    elif shot == "S04":
        # 竖版白 · 双彩屏点亮（上 0:32 / 下 En）
        panels = {"upper": "wash_0032", "lower": "idle_En"}
        inst = cal.build_instance(ctx, "vertical", "white", "white0", panels)
        if frame_idx < 272 and "lower" in inst.decals:
            inst.decals["lower"].hide_render = True
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 0.0, {})
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal = -8.0, 4.0, lerp(78.0, 88.0, st)

    elif shot == "S05":
        # 竖版白 · 上下双门开启 0→100°
        inst = cal.build_instance(ctx, "vertical", "white", "white0", {"upper": "idle_En", "lower": "idle_En"})
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        du = smoothstep((frame_idx - 326) / 30.0) * 100.0
        dl = smoothstep((frame_idx - 338) / 30.0) * 100.0
        inst.door_pivots["upper"].rotation_quaternion = Quaternion(
            inst.door_spec["upper"]["axis"], math.radians(du * inst.door_spec["upper"]["sign"]))
        inst.door_pivots["lower"].rotation_quaternion = Quaternion(
            inst.door_spec["lower"]["axis"], math.radians(dl * inst.door_spec["lower"]["sign"]))
        bpy.context.view_layer.update()
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal, cam_margin, fill = 20.0, 9.0, lerp(55.0, 65.0, st), 0.07, True

    elif shot == "S06":
        # 竖版白 · 上桶内桶 + 3 白色提升筋同步转动 0→240°
        inst = cal.build_instance(ctx, "vertical", "white", "white0", {"upper": "idle_En", "lower": "idle_En"})
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 100.0, {"upper": 240.0 * t, "lower": 0.0})
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal, cam_margin, fill = 18.0, 10.0, 80.0, 0.05, True

    elif shot == "S07":
        # 竖版白 · 仅上桶洗涤运行（下桶静止 En）
        inst = cal.build_instance(ctx, "vertical", "white", "white0", {"upper": "wash_0032", "lower": "idle_En"})
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 0.0, {"upper": 360.0 * t, "lower": 0.0})
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal = -6.0, 5.0, lerp(68.0, 74.0, st)

    elif shot == "S08":
        # 竖版白 · 推进圆屏
        inst = cal.build_instance(ctx, "vertical", "white", "white0", {"upper": "wash_0032", "lower": "idle_En"})
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 0.0, {"upper": 360.0 + 180.0 * t, "lower": 0.0})
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal = lerp(-6.0, 0.0, st), lerp(5.0, 2.0, st), lerp(74.0, 128.0, st)

    elif shot == "S09":
        # 转 · 圆屏不动，世界绕屏转 -90°（竖版灰 → 横版灰）
        # 前半段竖版灰渐转横，后半段横版灰拉远落定，屏内文字始终正向
        if t < 0.45:
            inst = cal.build_instance(ctx, "vertical", "grey", "grey0", {"upper": "wash_0032", "lower": "idle_En"})
            cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
            cal.pose_instance(inst, 0.0, {})
            insts = [inst]
            roll_deg = -90.0 * smoothstep(t / 0.45)
            cam_yaw, cam_pitch, cam_focal = 0.0, 3.0, lerp(115.0, 75.0, t / 0.45)
            custom_cam = {"roll_deg": roll_deg}
        else:
            inst = cal.build_instance(ctx, "horizontal", "grey", "grey0", {"upper": "wash_0032", "lower": "idle_En"})
            cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
            cal.pose_instance(inst, 0.0, {})
            insts = [inst]
            tt = smoothstep((t - 0.45) / 0.55)
            cam_yaw, cam_pitch, cam_focal, grad_scale = lerp(-4.0, -12.0, tt), lerp(3.0, 6.0, tt), lerp(75.0, 62.0, tt), 0.7

    elif shot == "S10":
        # 横版 · 白下灰上壁龛展示
        w = cal.build_instance(ctx, "horizontal", "white", "white0", {"lower": "idle_En", "upper": "idle_En"})
        g = cal.build_instance(ctx, "horizontal", "grey", "grey1", {"lower": "idle_En", "upper": "idle_En"})
        _, hi_w = cal.place_instance(ctx, w, 0.0, 0.0, 0.0)
        shelf_top = hi_w.z + 0.14 + 0.032
        cal.place_instance(ctx, g, 0.0, 0.0, shelf_top)
        cal.pose_instance(w, 0.0, {})
        cal.pose_instance(g, 0.0, {})
        insts = [w, g]
        has_shelf = True
        cam_yaw, cam_pitch, cam_focal, cam_margin, grad_scale = lerp(-14.0, -6.0, st), 6.0, 60.0, 0.07, 0.6

    elif shot == "S11":
        # 横版灰 · 左桶单脱高速旋转（右桶 En 静止）
        inst = cal.build_instance(ctx, "horizontal", "grey", "grey0", {"lower": "spin_0006", "upper": "idle_En"})
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 0.0, {"lower": 1440.0 * t, "upper": 0.0})
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal, grad_scale = -10.0, 6.0, lerp(68.0, 76.0, st), 0.65

    elif shot == "S12":
        # 横版白 · 右桶加热洗（桶底琥珀微光）
        inst = cal.build_instance(ctx, "horizontal", "white", "white0", {"lower": "idle_En", "upper": "wash_0032"})
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 0.0, {"upper": 120.0 * t, "lower": 0.0})
        # 右桶底部添加琥珀 PTC 微光
        add_glow_ring(coll, "TW_ptc_amber", (0.16, -0.02, 0.08), (0, -1, 0), 0.065, 0.008, (1.0, 0.45, 0.10), 7.5)
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal = 10.0, 8.0, lerp(72.0, 80.0, st)

    elif shot == "S13":
        # 横版灰 · PTC 热风烘干透视气流（从后壳上方出风口排出）
        inst = cal.build_instance(ctx, "horizontal", "grey", "grey0", {"lower": "idle_En", "upper": "dry_2H"})
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 0.0, {"upper": 90.0 * t, "lower": 0.0})
        set_shell_xray(inst, alpha=0.22)
        # 暖色热风曲线：顶部风机 -> 上方 PTC -> 前上部进风口 -> 内桶回旋 -> 后壳上方出风口排出
        pts = [
            (0.16, 0.04, 0.27),
            (0.16, -0.09, 0.25),
            (0.16, -0.14, 0.17),
            (0.16, -0.05, 0.13),
            (0.16, 0.06, 0.20),
            (0.16, 0.18, 0.24 + 0.03 * st),
        ]
        add_airflow_splines(coll, pts, color=(1.0, 0.56, 0.18), strength=7.0, radius=0.005)
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal, grad_scale = lerp(-26.0, -12.0, st), 14.0, 54.0, 0.6

    elif shot == "S14":
        # 横版白 · 右桶蓝光抑菌
        inst = cal.build_instance(ctx, "horizontal", "white", "white0", {"lower": "idle_En", "upper": "wash_0032"})
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        cal.pose_instance(inst, 0.0, {"upper": 90.0 * t, "lower": 0.0})
        add_glow_ring(coll, "TW_blue_light", (0.16, -0.05, 0.16), (0, -1, 0), 0.080, 0.006, (0.20, 0.50, 1.0), 8.0)
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal = 8.0, 5.0, lerp(76.0, 68.0, st)

    elif shot == "S15":
        # 横版灰 · 左右双门各绕自身左侧铰链开启 100°
        inst = cal.build_instance(ctx, "horizontal", "grey", "grey0", {"upper": "idle_En", "lower": "idle_En"})
        cal.place_instance(ctx, inst, 0.0, 0.0, 0.0)
        du = smoothstep((frame_idx - 1184) / 26.0) * 100.0
        dl = smoothstep((frame_idx - 1196) / 26.0) * 100.0
        inst.door_pivots["upper"].rotation_quaternion = Quaternion(
            inst.door_spec["upper"]["axis"], math.radians(du * inst.door_spec["upper"]["sign"]))
        inst.door_pivots["lower"].rotation_quaternion = Quaternion(
            inst.door_spec["lower"]["axis"], math.radians(dl * inst.door_spec["lower"]["sign"]))
        bpy.context.view_layer.update()
        insts = [inst]
        cam_yaw, cam_pitch, cam_focal, cam_margin, grad_scale, fill = 14.0, 18.0, 50.0, 0.06, 0.6, True

    else:  # S16
        # 尾声 · 四台同框（竖版灰/白作经，横版灰/白作纬）
        v_g = cal.build_instance(ctx, "vertical", "grey", "vgrey0", {"upper": "idle_En", "lower": "idle_En"})
        v_w = cal.build_instance(ctx, "vertical", "white", "vwhite1", {"upper": "idle_En", "lower": "idle_En"})
        h_w = cal.build_instance(ctx, "horizontal", "white", "hwhite2", {"upper": "idle_En", "lower": "idle_En"})
        h_g = cal.build_instance(ctx, "horizontal", "grey", "hgrey3", {"upper": "idle_En", "lower": "idle_En"})
        cal.place_instance(ctx, v_g, -0.58, -0.18, 0.0)
        cal.place_instance(ctx, v_w, 0.58, -0.18, 0.0)
        _, hi_hw = cal.place_instance(ctx, h_w, 0.0, 0.14, 0.0)
        shelf_top = hi_hw.z + 0.12 + 0.032
        cal.place_instance(ctx, h_g, 0.0, 0.14, shelf_top)
        for ii in (v_g, v_w, h_w, h_g):
            cal.pose_instance(ii, 0.0, {})
        insts = [v_g, v_w, h_w, h_g]
        has_shelf = True
        cam_yaw, cam_pitch, cam_focal, cam_margin, grad_scale = -4.0, 7.0, lerp(52.0, 48.0, st), 0.08, 0.7

    objs = [o for i in insts for o in i.all_objects()]
    lo, hi = cal.world_bbox(objs)
    if has_shelf:
        cal.build_shelf(coll, cal.stage_materials(args.stage)[1],
                        lo.x - 0.06, hi.x + 0.06, lo.y + 0.08, hi.y + 0.05, shelf_top, 0.032)

    cam = cal.fit_camera(scene, coll, lo, hi, cam_yaw, cam_pitch, cam_focal, cam_margin)
    if custom_cam and "roll_deg" in custom_cam:
        cam.rotation_quaternion = cam.rotation_quaternion @ Quaternion((0, 0, 1), math.radians(custom_cam["roll_deg"]))

    cal.build_stage(ctx, scene, coll, lo, hi, cam.location.copy(), args.stage,
                    wall_gap=0.04 if has_shelf else None, grad_scale=grad_scale, fill=fill)

    bpy.context.view_layer.update()
    scene.render.filepath = out_png
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    cal.log("Frame %04d (%s) %.1fs" % (frame_idx, shot, time.time() - t0))


def main():
    args = parse_video_args()
    os.makedirs(args.outdir, exist_ok=True)
    args.outdir = os.path.abspath(args.outdir)
    texdir = os.path.join(args.outdir, "textures")
    os.makedirs(texdir, exist_ok=True)

    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    scene.name = "TW_VIDEO"
    scene.unit_settings.system = "METRIC"

    # 补全 cal 参数兼容字段
    args.id_regex = None
    args.id_source = "auto"
    args.no_chrome_rim = False
    args.door_deg = 100.0
    args.led_image = None
    args.led_rotate_deg = 0.0

    dev, _ = cal.setup_device(scene, args.device)
    cal.setup_render(scene, args, dev)

    asset_root, base_glb = cal.resolve_assets(args.assets_dir)
    pm_path = cal.resolve_parts_map(args.parts_map, asset_root, args.assets_dir)
    pm = cal.PartsMap(pm_path)

    all_detail = set(glob.glob(os.path.join(asset_root, "detail", "*.glb")))
    for v in ("vertical", "horizontal"):
        for e in pm.detail_list(v):
            p = cal.resolve_detail(asset_root, e)
            if p:
                all_detail.add(p)

    ms = cal.import_masters(base_glb, sorted(all_detail), args, pm)
    ms.asset_root = asset_root
    cal.detect_precorrected(ms, pm)
    bpy.context.view_layer.layer_collection.children[ms.coll.name].exclude = True

    shot = bpy.data.collections.new("TW_SHOT")
    scene.collection.children.link(shot)

    painter = cal.PanelPainter(args.panel_res, args.font, texdir, scene.cycles.device)
    tex_cache = {}

    def panel_tex(state):
        if state in tex_cache:
            return tex_cache[state]
        path = os.path.join(texdir, "panel_%s.png" % state)
        if not os.path.isfile(path):
            cal.save_png_array(painter.paint(state), path)
        tex_cache[state] = path
        return path

    mats = cal.MaterialLib()
    ctx = {"scene": scene, "coll": shot, "pm": pm, "ms": ms, "mats": mats, "args": args,
           "panel_tex": panel_tex, "panel_mats": {}}

    if args.frames:
        frame_list = [int(x.strip()) for x in args.frames.split(",") if x.strip()]
    else:
        frame_list = list(range(max(0, args.start_frame), min(TOTAL_FRAMES, args.end_frame + 1)))

    for f in frame_list:
        out_png = os.path.join(args.outdir, "twin_%04d.png" % f)
        if os.path.isfile(out_png) and not args.force:
            continue
        render_frame(ctx, f, out_png)


if __name__ == "__main__":
    main()
