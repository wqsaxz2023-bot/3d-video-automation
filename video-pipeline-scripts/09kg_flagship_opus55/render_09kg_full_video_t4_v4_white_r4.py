#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_09kg_full_video_t4.py
============================
0.9kg 紧凑型全自动滚筒洗衣机 · 40 秒 9:16 旗舰商业广告片《光的刻度》· 全片 Blender 渲染管线
目标环境：Blender 4.2 LTS（Linux Headless）· Cycles OptiX/CUDA · Google Colab Pro Tesla T4 16GB

沿用 v5 基准脚本（render_07kg_colab_t4_pro_v5.py）已在 T4 实测通过的底层能力
------------------------------------------------------------------------------
* 25 个 CAD 材质槽按槽名（Material<N>）精准替换为 PBR 材质，从不 clear 材质槽；
* 金属银灰 grey / 珠光极简白 white 两套机身漆参数逐字沿用 v5（整机通体一色，skirt_ratio 固定 0.0，
  无深色裙边）；钢琴黑高光圆玻门；Slot 21 四只哑光黑橡胶吸盘脚；
* 原始 CAD（洗衣机_stp_2.obj）：v5 固定正立姿态 raw X→+Z / raw Y→-Y / raw Z→+X（det=+1 无镜像），
  高度归一化 0.37 m、立脚踩 Z=0；整槽隐藏 Slot 18/19/22/5（门锁舌 / 门锁扣手 / 铰链支架 / 凸起文字嵌件），
  Slot 12/8（+16 紧固件）按门圆轮廓 + 5 向射线外露检测剔除局部凸耳与卡簧；
* 已烘焙直立模型（09kg_drum_washer_clean_upright.obj）：--clean-upright 自动/手动切换，
  跳过重复旋转与卡簧剔除，只做轴向识别 + 高度/落地归一化；
* 15 cm 圆形实拍彩屏：门玻璃 Slot 12 物体空间正面投影（X/Z → u/v），物理外径 0.15 m，仅朝前的
  门玻璃面发光（物体空间法线遮罩，门开合 / 机身旋转时贴图始终跟随门体）；
* AgX、网格 .blend 缓存、逐帧 *.partial.png 原子写入断点续渲、ffmpeg 封装。

本脚本新增（全新创作，不复用任何旧分镜 / 旧模板）
------------------------------------------------
* 10 镜头全片时间轴（120 BPM，30 fps，40.0 s = 1200 帧，剪辑点全部落在节拍网格上）；
* 动态 15 cm 彩屏状态生成器：基于 --led-image 实拍屏（无图时程序化回退），逐帧合成
  开机自检 8:88 / 标准 0:32 / 加热 0:38 / 顽渍 0:53 / 单脱 0:06 / 单烘 2H→4H→6H / 完成 En，
  以及 严禁开门 / 清洗中 / 门锁 / 烘干中 / 可以开门 / 杀菌中 状态灯与外圈进度弧；
  纯 numpy 绘制，读取优先 bpy → PIL，写出 bpy → PIL → 纯 Python zlib PNG 编码器；
* 门体拆分为独立刚体并绕 CAD 铰链销轴（距门心 107.8 mm）0–105° 开合；门内壳原 UV 孔位自动射线检测，
  若存在即以同材质补平；
* 内桶（Slot 17/4/11）拆分为绕桶轴旋转的刚体 + 运动模糊（200 rpm 柔洗 / 单脱高速离心）；
  三条 90°/210°/330° 提升筋按 CAD 径向 79.9–96.5 mm 着机身同色（材质遮罩，缺几何时自动程序化补筋）；
* 前门玻璃渐隐穿门透视、上半壳幽灵剖视、进水水体（形状键水位）、离心光轨、高温热浪体积、
  PTC + 10W 鼓风热风路径光带（顶部后方风机 → PTC → 弯头风道 → 外桶顶前进风口 → 门内侧 → 内桶 →
  外桶后上风道 → 后壳上方出风格栅）、UV-C 270–280 nm 蓝紫光锥（盛水筒上方风机旁出光点，
  指向桶轴并前倾 25°）与抑菌粒子消散、双色同框落版。

用法（Colab）
-------------
  blender -b --factory-startup -noaudio -P render_09kg_full_video_t4.py -- \\
      --obj /content/model/09kg_drum_washer_clean_upright.obj --clean-upright \\
      --led-image /content/fresh_input/led_real_cropped.png \\
      --outdir /content/drive/MyDrive/flagship_09kg_render \\
      --shots all --quality final --fps 30 --encode

  原始 CAD：--obj /content/model/洗衣机_stp_2.obj（不加 --clean-upright，或 --clean-upright off）
  只跑部分镜头：--shots S01,S06,S10      预览质量：--quality preview（50% 分辨率 / 隔帧）
  只导出 15cm 彩屏状态图（可脱离 Blender，用系统 python3）：
      python3 render_09kg_full_video_t4.py --led-image led_real_cropped.png --led-dump ./led_states

输出
----
  <outdir>/shots/S01/S01_0001.png …        各镜头逐帧 PNG（1080×1920，断点续渲）
  <outdir>/shots/manifest.json              时间轴 / 帧数 / 定格帧 / 已渲染帧清单（后期脚本读取）
  <outdir>/shots/S01.mp4 … assembly_silent.mp4（--encode：各镜头与全片无声粗剪，用于快速检查）
  <outdir>/textures/led_states/*.png        本次用到的全部彩屏状态贴图
  <outdir>/logs/                            运行日志 / 卡簧剔除记录 / 槽位映射 / QA
成片封装：python3 build_09kg_commercial_master.py --shots-dir <outdir>/shots --output 09kg_commercial_master.mp4
"""

import os
import sys
import re
import json
import math
import time
import zlib
import struct
import hashlib
import argparse
import shutil
import subprocess

import numpy as np

try:  # 允许在纯 Python 下导入本文件（语法检查 / 彩屏状态图导出）
    import bpy
    import bmesh
    from mathutils import Vector, Matrix, Quaternion
    from mathutils.bvhtree import BVHTree
    from bpy_extras.io_utils import axis_conversion
except ImportError:  # pragma: no cover
    bpy = None

# =============================================================================
# 0. 产品 / CAD 常量（与 v5 及脱敏 CAD 工程参考一致）
# =============================================================================
TARGET_HEIGHT = 0.37          # m，正立总高
RAW_HEIGHT_MM = 331.5         # 原始 CAD 正立高度（v5：raw X 跨度）→ 1 CAD mm = 0.37/331.5 m
SKIRT_RATIO = 0.0             # 硬约束：整机通体一色，无底部深色裙边
CACHE_VERSION = 13
RAW_TO_BLENDER = ((0.0, 0.0, 1.0),
                  (0.0, -1.0, 0.0),
                  (1.0, 0.0, 0.0))
SLOT_RE = re.compile(r"Material(\d+)(?:\.\d+)?$")

# 产品参考坐标系（CAD 工程参考：Y-up、正面 +Z、观者右 +X，单位 mm；原点 = 滚筒轴线与 z=0 平面交点下方地面）
AXIS_Y_MM = 171.713           # 滚筒中心轴离地高度
DOOR_FRONT_MM = 224.61        # 门玻璃穹面 r=0 处前表面 z
HINGE_MM = (-107.77, 171.713, 204.5)      # 门铰链销轴（观者左侧）
DOOR_HOLE_MM = dict(r=4.75, up=30.0)      # 门内壳原孔位（门心上方 30 mm，R4.75）→ 已补平
UVC_MM = (47.76, 268.1, -3.5)             # UV-C 出光点：盛水筒上方、顶部风机右后下方
UVC_DIR = (-0.4439, -0.8961, 0.0)         # 指向滚筒中心轴
UVC_TILT_DEG = 25.0                       # 光锥略向前倾
LIFTER_ANGLES = (90.0, 210.0, 330.0)      # 三条提升筋（间隔 120°）
LIFTER_R_MM = (79.9, 96.5)                # 提升筋径向范围
DRUM_WALL_MM = (94.7, 95.5)               # 不锈钢桶壁半径
# PTC + 24V 10W 鼓风机热风循环真实路径（按 CAD 参考的部件顺序布置的控制点，产品坐标 mm）
AIRFLOW_PATH_MM = [
    (-62.0, 300.0, -72.0),    # 顶部后方鼓风机出风口
    (-34.0, 306.0, -24.0),    # PTC 恒温加热块
    (-8.0, 307.0, 40.0),      # 顶部风道
    (0.0, 301.0, 104.0),      # 弯头风道
    (0.0, 284.0, 140.0),      # 外桶顶部前方矩形进风口
    (0.0, 246.0, 176.0),      # 门内侧（上）
    (0.0, 204.0, 186.0),      # 门内侧（中）
    (4.0, 176.0, 142.0),      # 进入不锈钢内桶
    (30.0, 150.0, 84.0),      # 桶内回旋
    (-26.0, 184.0, 22.0),
    (0.0, 232.0, -32.0),      # 内桶后上方
    (0.0, 286.0, -76.0),      # 外桶后上方风道
    (0.0, 312.0, -104.0),
    (0.0, 326.0, -134.0),     # 后壳上方出风格栅（仅此处出风）
]
PTC_MM = (-34.0, 306.0, -24.0)

# 槽位说明（v5 诊断结论，前开门单滚筒）
SLOT_NOTES = {
    0: "主机身外壳", 1: "外桶 / 腔体壳体", 2: "内部管件", 3: "侧边小零件", 4: "内桶口平衡环",
    5: "前门凸起功能字嵌件（整槽隐藏）", 6: "侧边小零件", 7: "电机端盖", 8: "门内衬框 + 矩形线框卡簧",
    9: "排水 / 悬架组件", 10: "前门内层蜂窝骨架", 11: "内桶后部传动组件", 12: "前门圆形钢琴黑玻璃外盖（彩屏投影）",
    13: "前面板（机身同色）", 14: "电机 / 泵体", 15: "前门外圈 / 门体（钢琴黑）", 16: "紧固件",
    17: "不锈钢圆柱内桶", 18: "门锁舌（整槽隐藏）", 19: "门锁扣手模块（整槽隐藏）", 20: "后部管路",
    21: "底部 4 只橡胶吸盘立脚", 22: "前门铰链支架（整槽隐藏）", 23: "内外桶夹层结构", 24: "底部中心件",
}

DEFAULT_SLOT_MAP = {   # v5 前开门实拍核验映射（逐项沿用）
    0: "body_paint", 13: "body_paint", 21: "seal_rubber",
    15: "piano_black", 12: "led_glass", 10: "dark_satin",
    19: "dark_satin", 22: "dark_satin", 18: "chrome_satin",
    17: "steel_drum", 11: "steel_polish", 4: "tub_dark",
    1: "tub_plastic", 23: "tub_plastic", 8: "frame_plastic", 2: "frame_plastic",
    20: "frame_plastic", 9: "frame_plastic", 3: "frame_plastic", 6: "frame_plastic",
    5: "seal_rubber", 14: "motor_metal", 24: "motor_metal", 7: "motor_metal",
    16: "zinc_fastener",
}
DEEP_INTERNAL = [9, 14, 24, 7, 3, 6]
HIDE_SLOTS_RAW = "18,19,22,5"         # 原始 CAD：门锁舌 / 门锁扣手 / 铰链支架 / 凸起文字嵌件 整槽隐藏
CLIP_SLOTS_DEFAULT = "12,8,16"        # 门圆轮廓 + 外露射线检测：Slot 12 凸耳 / Slot 8 线框卡簧 / 紧固件
CLIP_SHELL_SLOTS = (0, 13, 15, 12, 10)
CLIP_EXEMPT_SLOTS = {0, 13, 15, 12, 10, 21, 17}
CLIP_RAY_DIRS = ((0.0, -1.0, 0.0), (-0.7071, -0.7071, 0.0), (0.7071, -0.7071, 0.0),
                 (0.0, -0.7071, 0.7071), (0.0, -0.8660, -0.5))
CLIP_SMALL_MM = 70.0

# Principled BSDF（Blender 4.2 插槽名）——逐字沿用 v5 已验证参数（线性色值）
PRESETS = {
    "piano_black": dict(p={"Base Color": (0.006, 0.006, 0.007), "Roughness": 0.07,
                           "Specular IOR Level": 0.5, "IOR": 1.58, "Coat Weight": 1.0,
                           "Coat Roughness": 0.012, "Coat IOR": 1.55}),
    "piano_trim": dict(p={"Base Color": (0.012, 0.012, 0.014), "Roughness": 0.18,
                          "Coat Weight": 0.6, "Coat Roughness": 0.04},
                       bump=(1800.0, 0.015, 0.0004)),
    "dark_satin": dict(p={"Base Color": (0.030, 0.031, 0.034), "Roughness": 0.36,
                          "Coat Weight": 0.25, "Coat Roughness": 0.12},
                       bump=(2500.0, 0.02, 0.0004)),
    "chrome_satin": dict(p={"Base Color": (0.85, 0.86, 0.88), "Metallic": 1.0, "Roughness": 0.10}),
    "steel_drum": dict(p={"Base Color": (0.62, 0.62, 0.61), "Metallic": 1.0, "Roughness": 0.17,
                          "Anisotropic": 0.70, "Anisotropic Rotation": 0.0},
                       tangent=True, brushed=(40.0, 1500.0, 0.06, 0.0005)),
    "steel_polish": dict(p={"Base Color": (0.66, 0.66, 0.65), "Metallic": 1.0, "Roughness": 0.10,
                            "Anisotropic": 0.35}, tangent=True),
    "tub_plastic": dict(p={"Base Color": (0.30, 0.31, 0.32), "Roughness": 0.48}),
    "tub_dark": dict(p={"Base Color": (0.055, 0.058, 0.062), "Roughness": 0.40}),
    "frame_plastic": dict(p={"Base Color": (0.070, 0.070, 0.075), "Roughness": 0.55}),
    "seal_rubber": dict(p={"Base Color": (0.011, 0.011, 0.012), "Roughness": 0.76,
                           "Specular IOR Level": 0.3},
                        bump=(3000.0, 0.03, 0.0004)),
    "motor_metal": dict(p={"Base Color": (0.42, 0.42, 0.43), "Metallic": 1.0, "Roughness": 0.38}),
    "zinc_fastener": dict(p={"Base Color": (0.62, 0.64, 0.67), "Metallic": 1.0, "Roughness": 0.26}),
}

BODY_VARIANTS = {   # 逐字沿用 v5：金属银灰 / 珠光极简白（整机通体统一配色）
    "grey": dict(paint={"Base Color": (0.50, 0.51, 0.53), "Metallic": 0.88, "Roughness": 0.24,
                        "Coat Weight": 0.55, "Coat Roughness": 0.05, "Coat IOR": 1.5},
                 flake=(2600.0, 0.025, 0.0005)),
    "white": dict(paint={"Base Color": (0.90, 0.90, 0.895), "Metallic": 0.0, "Roughness": 0.18,
                         "Specular IOR Level": 0.5, "Coat Weight": 0.55, "Coat Roughness": 0.06},
                  flake=None),
}
LED_GLASS_OPAQUE = {"Base Color": (0.004, 0.004, 0.005), "Roughness": 0.03, "IOR": 1.52,
                    "Specular IOR Level": 0.5, "Transmission Weight": 0.0}
LED_GAIN = 1.15
ALIASES = {
    "Transmission Weight": ["Transmission"], "Coat Weight": ["Clearcoat"],
    "Coat Roughness": ["Clearcoat Roughness"], "Coat Normal": ["Clearcoat Normal"],
    "Specular IOR Level": ["Specular"], "Emission Color": ["Emission"],
    "Subsurface Weight": ["Subsurface"], "Sheen Weight": ["Sheen"],
}

# =============================================================================
# 1. 全片时间轴（与 build_09kg_commercial_master.py 完全一致；120 BPM → 1 拍 0.5 s = 15 帧）
# =============================================================================
BPM = 120.0
SHOTS = [
    dict(id="S01", start=0.0, dur=4.0, variant="grey", hold=None, name="暗场点火 · 光绘显形"),
    dict(id="S02", start=4.0, dur=4.0, variant="grey", hold=None, name="360° 黑镜台旋身"),
    dict(id="S03", start=8.0, dur=3.0, variant="white", hold=None, name="0–105° 铰链开门"),
    dict(id="S04", start=11.0, dur=3.0, variant="white", hold=None, name="不锈钢内桶 · 提升筋微距"),
    dict(id="S05", start=14.0, dur=4.0, variant="grey", hold=None, name="进水 · 200 rpm 直驱柔洗"),
    dict(id="S06", start=18.0, dur=4.0, variant="white", hold=None, name="单脱 0:06 · 离心爆发"),
    dict(id="S07", start=22.0, dur=4.0, variant="grey", hold=None, name="95℃ 高温 · 巴氏除菌"),
    dict(id="S08", start=26.0, dur=4.0, variant="white", hold=None, name="PTC 热风烘干 2H/4H/6H"),
    dict(id="S09", start=30.0, dur=4.0, variant="grey", hold=None, name="UV-C 270–280nm 抑菌"),
    dict(id="S10", start=34.0, dur=6.0, variant="duo", hold=3.0, name="双色同框落版 · En"),
    dict(id="SPOT_FL34", start=40.0, dur=1.0 / 30.0, variant="white", hold=None, name="纯白抽检 · 前左3/4视图"),
    dict(id="SPOT_FRONT", start=40.05, dur=1.0 / 30.0, variant="white", hold=None, name="纯白抽检 · 正视图"),
    dict(id="SPOT_OPEN", start=40.10, dur=1.0 / 30.0, variant="white", hold=None, name="纯白抽检 · 100°开门视图"),
]
TOTAL_DUR = 40.0
OMEGA_WASH = 1200.0          # 200 rpm = 1200 °/s
OMEGA_SPIN = 3600.0          # 单脱离心视觉转速（画面不标注转速数值）


def _ramp(t, t0, t1, v0, v1):
    if t <= t0:
        return v0
    if t >= t1:
        return v1
    return v0 + (v1 - v0) * smoothstep(t0, t1, t)


def omega_profile(sid, t):
    """各镜头内桶角速度（°/s，正 = 正转）。与后期拟音中的 200 rpm 律动 / 单脱升频共用同一曲线。"""
    W = OMEGA_WASH
    if sid == "S04":
        return 36.0
    if sid == "S05":   # 正转加速 → 200 rpm 保持 → 停 → 反转（正反交替柔洗节拍的商业压缩版）
        if t < 2.6:
            return _ramp(t, 0.45, 1.5, 0.0, W)
        if t < 3.15:
            return _ramp(t, 2.6, 3.0, W, 0.0)
        return _ramp(t, 3.15, 3.8, 0.0, -W)
    if sid == "S06":   # 前段排水（脱水前平衡：正 – 停 – 反）→ 后段离心脱水升速
        if t < 1.2:
            return 0.0
        if t < 1.6:
            return 300.0
        if t < 1.8:
            return 0.0
        if t < 2.2:
            return -300.0
        return _ramp(t, 2.2, 3.7, 0.0, OMEGA_SPIN)
    if sid == "S07":
        if t < 2.6:
            return _ramp(t, 0.3, 0.9, 0.0, W)
        return _ramp(t, 2.6, 3.0, W, 0.0)
    if sid == "S08":   # 烘干抖散：正转 → 停
        if t < 3.3:
            return _ramp(t, 0.6, 1.0, 0.0, W)
        return _ramp(t, 3.3, 3.7, W, 0.0)
    if sid == "S09":
        return 120.0
    return 0.0


def drum_angle_table(sid, dur, fps, sub=20):
    """数值积分 ω(t) → 每帧桶角（度）。"""
    n = int(round(dur * fps)) + 2
    dt = 1.0 / (fps * sub)
    ang, out, t = 0.0, [0.0], 0.0
    for _ in range(n):
        for _k in range(sub):
            ang += omega_profile(sid, t + 0.5 * dt) * dt
            t += dt
        out.append(ang)
    return out      # out[i] = 角度 @ t = i / fps

# =============================================================================
# 2. 日志 / 数学工具（沿用 v5）
# =============================================================================
LOG_FH = None


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    if LOG_FH:
        LOG_FH.write(line + "\n")
        LOG_FH.flush()


def sset(obj, attr, val):
    try:
        setattr(obj, attr, val)
        return True
    except (AttributeError, TypeError, ValueError, KeyError) as e:
        log("  [skip] %s.%s=%r (%s)" % (type(obj).__name__, attr, val, e))
        return False


def clamp01(x):
    return max(0.0, min(1.0, x))


def lerp(a, b, t):
    return a + (b - a) * t


def smoothstep(e0, e1, x):
    if e1 == e0:
        return 1.0 if x >= e1 else 0.0
    t = clamp01((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def smootherstep(t):
    t = clamp01(t)
    return t * t * t * (t * (6.0 * t - 15.0) + 10.0)


def seg(t, t0, t1):
    return clamp01((t - t0) / (t1 - t0)) if t1 > t0 else (1.0 if t >= t1 else 0.0)


def ease_out_cubic(t):
    t = clamp01(t)
    return 1.0 - (1.0 - t) ** 3


def ease_in_out_back(t, s=1.25):
    t = clamp01(t)
    s2 = s * 1.525
    if t < 0.5:
        return ((2 * t) ** 2 * ((s2 + 1) * 2 * t - s2)) / 2.0
    return ((2 * t - 2) ** 2 * ((s2 + 1) * (t * 2 - 2) + s2) + 2) / 2.0


def pulse(t, t0, decay=6.0):
    return 0.0 if t < t0 else math.exp(-(t - t0) * decay)


def dir_from(az, el):
    """az：0=正面(-Y)，+90=右侧(+X)；el：仰角（度）。返回从目标指向相机的单位向量。"""
    a, e = math.radians(az), math.radians(el)
    return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def bbox_corners(mn, mx):
    return [Vector((x, y, z)) for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])]


def fit_distance(points, target, direction, lens, aspect_wh, fill=0.85, sensor=36.0):
    """针孔精确取景（v5）：保证全部点落在画幅 fill 比例内（sensor_fit=AUTO）。"""
    d = direction.normalized()
    f = -d
    r = f.cross(Vector((0.0, 0.0, 1.0)))
    if r.length < 1e-6:
        r = Vector((1.0, 0.0, 0.0))
    r.normalize()
    u = r.cross(f).normalized()
    half = (sensor * 0.5) / lens
    if aspect_wh >= 1.0:
        tx, ty = half, half / aspect_wh
    else:
        ty, tx = half, half * aspect_wh
    tx *= fill
    ty *= fill
    dist = 0.0
    for p in points:
        rel = p - target
        z = rel.dot(d)
        dist = max(dist, z + abs(rel.dot(r)) / tx, z + abs(rel.dot(u)) / ty)
    return dist

# =============================================================================
# 3. 15 cm 圆形彩屏 · 动态状态生成器（纯 numpy；图像为“自上而下”行序）
# =============================================================================
class Canvas:
    """像素坐标画布（行序与传入数组一致），SDF 抗锯齿图元（源自 v5 Canvas，扩展为可直接绘制到已有数组）。"""

    def __init__(self, w, h, bg=(0.0, 0.0, 0.0), rgb=None):
        if rgb is not None:
            self.rgb = rgb
            self.h, self.w = rgb.shape[:2]
        else:
            self.w, self.h = int(w), int(h)
            self.rgb = np.zeros((self.h, self.w, 3), np.float32)
            self.rgb[:] = np.asarray(bg, np.float32)

    def _grid(self, x0, y0, x1, y1):
        c0 = max(0, int(math.floor(x0)) - 1)
        c1 = min(self.w, int(math.ceil(x1)) + 2)
        r0 = max(0, int(math.floor(y0)) - 1)
        r1 = min(self.h, int(math.ceil(y1)) + 2)
        if c0 >= c1 or r0 >= r1:
            return None
        X, Y = np.meshgrid(np.arange(c0, c1, dtype=np.float32) + 0.5,
                           np.arange(r0, r1, dtype=np.float32) + 0.5)
        return (slice(r0, r1), slice(c0, c1)), X, Y

    def _put(self, sl, d, color, opacity=1.0):
        m = (np.clip(0.5 - d, 0.0, 1.0) * opacity)[..., None]
        col = np.asarray(color, np.float32)
        self.rgb[sl] = self.rgb[sl] * (1.0 - m) + col * m

    def circle(self, cx, cy, r, color, width=None, opacity=1.0):
        pad = (width or 0.0) + 2.0
        g = self._grid(cx - r - pad, cy - r - pad, cx + r + pad, cy + r + pad)
        if g is None:
            return
        sl, X, Y = g
        d = np.hypot(X - cx, Y - cy) - r
        if width:
            d = np.abs(d) - width * 0.5
        self._put(sl, d, color, opacity)

    def rbox(self, cx, cy, hw, hh, rad, color, width=None, opacity=1.0):
        pad = (width or 0.0) + 2.0
        g = self._grid(cx - hw - pad, cy - hh - pad, cx + hw + pad, cy + hh + pad)
        if g is None:
            return
        sl, X, Y = g
        qx = np.abs(X - cx) - hw + rad
        qy = np.abs(Y - cy) - hh + rad
        d = np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - rad
        if width:
            d = np.abs(d) - width * 0.5
        self._put(sl, d, color, opacity)

    def polyline(self, pts, w, color, opacity=1.0, closed=False):
        if len(pts) < 2:
            return
        pts = list(pts) + ([pts[0]] if closed else [])
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        r = w * 0.5
        g = self._grid(min(xs) - r - 2, min(ys) - r - 2, max(xs) + r + 2, max(ys) + r + 2)
        if g is None:
            return
        sl, X, Y = g
        d = np.full(X.shape, 1e9, np.float32)
        for (x0, y0), (x1, y1) in zip(pts[:-1], pts[1:]):
            dx, dy = x1 - x0, y1 - y0
            l2 = dx * dx + dy * dy or 1e-9
            t = np.clip(((X - x0) * dx + (Y - y0) * dy) / l2, 0.0, 1.0)
            d = np.minimum(d, np.hypot(X - (x0 + t * dx), Y - (y0 + t * dy)))
        self._put(sl, d - r, color, opacity)

    def capsule(self, x0, y0, x1, y1, w, color, opacity=1.0):
        self.polyline([(x0, y0), (x1, y1)], w, color, opacity)

    def arc(self, cx, cy, r, w, a0, a1, color, opacity=1.0):
        """角度：0 = 右，顺时针为正（自上而下行序下的屏幕方向）。"""
        n = max(8, int(abs(a1 - a0) / 4.0))
        pts = [(cx + r * math.cos(math.radians(lerp(a0, a1, i / n))),
                cy + r * math.sin(math.radians(lerp(a0, a1, i / n)))) for i in range(n + 1)]
        self.polyline(pts, w, color, opacity)

    def glow(self, cx, cy, r, color, sigma, amount):
        """加性柔光晕：圆周 r 外侧指数衰减。"""
        ext = r + 6.0 * sigma
        g = self._grid(cx - ext, cy - ext, cx + ext, cy + ext)
        if g is None or amount <= 0:
            return
        sl, X, Y = g
        d = np.abs(np.hypot(X - cx, Y - cy) - r)
        self.rgb[sl] += np.asarray(color, np.float32) * (np.exp(-d / sigma) * amount)[..., None]


SEG7 = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg",
        "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg", "E": "adefg", "n": "ceg",
        "H": "bcefg", "h": "cefg", "-": "g", " ": "", "C": "adef", "o": "cdeg", "r": "eg",
        "d": "bcdeg", "P": "abefg", "L": "def", "U": "bcdef"}


def seg7_digit(cv, ch, cx, top, w, h, t, color, opacity=1.0):
    """直立七段数码管（自上而下坐标），圆角胶囊段。"""
    x0, x1 = cx - w * 0.5, cx + w * 0.5
    y0, y1, ym = top, top + h, top + h * 0.5
    m = t * 0.95
    segs = {"a": ((x0 + m, y0), (x1 - m, y0)), "d": ((x0 + m, y1), (x1 - m, y1)),
            "g": ((x0 + m, ym), (x1 - m, ym)),
            "f": ((x0, y0 + m), (x0, ym - m)), "b": ((x1, y0 + m), (x1, ym - m)),
            "e": ((x0, ym + m), (x0, y1 - m)), "c": ((x1, ym + m), (x1, y1 - m))}
    for s in SEG7.get(ch, ""):
        (ax, ay), (bx, by) = segs[s]
        cv.capsule(ax, ay, bx, by, t, color, opacity)


# 实拍屏 led_real_cropped.png 的归一化版式（u 从左、v 从上；以裁切后的黑色圆盘外接正方形为 1）
LED_LAYOUT = dict(
    ring=dict(r=0.4456, w=0.020, inner=0.415, outer=0.500, gaps=(90.0, 150.0, 210.0, 270.0, 330.0, 30.0)),
    digits=dict(box=(0.285, 0.128, 0.722, 0.300), cells=(0.3410, 0.5422, 0.6601), colon=0.4377,
                colon_v=(0.1920, 0.2370), top=0.1404, h=0.1451, w=0.0828, t=0.0150),
    status=dict(ban=(0.2571, 0.3566), wash=(0.3746, 0.3566), lock=(0.5000, 0.3566),
                dry=(0.6254, 0.3566), open=(0.7429, 0.3566)),
    status_half=0.043,
    programs=((0.1530, 0.4826), (0.2918, 0.4826), (0.4306, 0.4826),
              (0.5694, 0.4826), (0.7082, 0.4826), (0.8470, 0.4826)),
    program_half=0.0585,
    controls=dict(program=(0.2153, 0.6310), start=(0.3833, 0.6310), dry=(0.6175, 0.6310), adjust=(0.7847, 0.6310)),
    control_r=0.066,
    power=(0.5000, 0.8005), power_r=0.090,
    wifi=(0.2603, 0.7730), wifi_r=0.045,
    flags=dict(host=(0.6467, 0.7650), uv=(0.7429, 0.7650)), flag_half=0.043,
    dots=((0.1301, 0.5718), (0.8730, 0.5718)), dot_r=0.016,
)
PROG_INDEX = {"std": 0, "quick": 1, "heat": 2, "stain": 3, "spin": 4, "clean": 5}
PROG_COLORS = ((0.95, 0.55, 0.85), (0.55, 0.80, 1.00), (1.00, 0.72, 0.30),
               (0.72, 0.62, 1.00), (0.45, 0.78, 1.00), (0.85, 0.90, 0.95))
LED_OFF = 0.07
LED_WHITE = (0.965, 0.975, 1.0)
LED_DEFAULT = dict(power=1.0, text="", prog=None, status=(), ctrl=None, ctrl_pulse=0.0,
                   prog_pulse=0.0, ring=1.0, ring_head=0.0, flags=(), test=False)


def png_write_pure(path, arr):
    """纯 Python PNG 编码（RGB/RGBA 8bit，自上而下行序）——bpy / PIL 均不可用时的最终回退。"""
    a8 = (np.clip(arr, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)
    h, w, c = a8.shape
    raw = b"".join(b"\x00" + a8[y].tobytes() for y in range(h))

    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)

    with open(path, "wb") as fh:
        fh.write(b"\x89PNG\r\n\x1a\n")
        fh.write(chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6 if c == 4 else 2, 0, 0, 0)))
        fh.write(chunk(b"IDAT", zlib.compress(raw, 6)))
        fh.write(chunk(b"IEND", b""))


def load_rgb_any(path):
    """读取 sRGB 编码值（0..1，自上而下行序，HxWx3）。优先 bpy，其次 PIL。"""
    if not path or not os.path.isfile(path):
        return None
    if bpy is not None:
        img = bpy.data.images.load(path, check_existing=False)
        w, h = img.size[0], img.size[1]
        ch = img.channels
        px = np.empty(w * h * ch, np.float32)
        img.pixels.foreach_get(px)
        bpy.data.images.remove(img)
        px = px.reshape(h, w, ch)[::-1]
        return np.ascontiguousarray(px[..., :3] if ch >= 3 else np.repeat(px[..., :1], 3, -1))
    try:
        from PIL import Image
    except ImportError:
        return None
    with Image.open(path) as im:
        return np.asarray(im.convert("RGB"), np.float32) / 255.0


def save_png_any(path, arr):
    """arr：HxWx3/4 float（sRGB 编码值，自上而下）。"""
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    try:
        from PIL import Image
        a8 = (np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8)
        Image.fromarray(a8, "RGBA" if a8.shape[2] == 4 else "RGB").save(path, compress_level=6)
        return
    except ImportError:
        pass
    png_write_pure(path, arr)


def prepare_panel(rgb):
    """v5 实拍屏处理（数组版）：定位黑色圆盘 → 居中正方形裁切 → 圆形遮罩 → 抠除深黑/深棕盘底，
    仅保留白色数码管 / 外弧、红绿字与彩色图标。"""
    h, w = rgb.shape[:2]
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    dark = lum < 0.32
    ys = np.where(dark.sum(axis=1) > w * 0.12)[0]
    xs = np.where(dark.sum(axis=0) > h * 0.12)[0]
    if len(ys) > 10 and len(xs) > 10:
        y0, y1 = int(ys[0]), int(ys[-1]) + 1
        x0, x1 = int(xs[0]), int(xs[-1]) + 1
        cy, cx = 0.5 * (y0 + y1), 0.5 * (x0 + x1)
        side = int(max(y1 - y0, x1 - x0))
        half = side // 2
        crop = np.zeros((side, side, 3), np.float32)
        sy0, sx0 = max(0, int(cy - half)), max(0, int(cx - half))
        sy1, sx1 = min(h, sy0 + side), min(w, sx0 + side)
        dy0, dx0 = max(0, half - int(cy)), max(0, half - int(cx))
        crop[dy0:dy0 + (sy1 - sy0), dx0:dx0 + (sx1 - sx0)] = rgb[sy0:sy1, sx0:sx1]
    else:
        side = min(w, h)
        y0, x0 = (h - side) // 2, (w - side) // 2
        crop = np.ascontiguousarray(rgb[y0:y0 + side, x0:x0 + side, :3])
    yy, xx = np.mgrid[0:side, 0:side].astype(np.float32)
    rr = np.sqrt(((xx + 0.5) / side - 0.5) ** 2 + ((yy + 0.5) / side - 0.5) ** 2)
    circ = np.clip((0.495 - rr) / 0.008, 0.0, 1.0)
    cmax, cmin = crop.max(axis=2), crop.min(axis=2)
    signal = np.maximum(cmax, (cmax - cmin) * 1.45)
    mask = np.clip((signal - 0.16) / 0.14, 0.0, 1.0) * circ
    return crop * mask[..., None]


def resize_square(a, n):
    """双线性重采样到 n×n（缩小时先做整数倍盒式预滤波，抑制锯齿）。"""
    h, w = a.shape[:2]
    k = int(min(h, w) // (2 * n))
    if k >= 2:
        hh, ww = (h // k) * k, (w // k) * k
        a = a[:hh, :ww].reshape(hh // k, k, ww // k, k, -1).mean(axis=(1, 3))
        h, w = a.shape[:2]
    ys = (np.arange(n) + 0.5) * h / n - 0.5
    xs = (np.arange(n) + 0.5) * w / n - 0.5
    y0 = np.clip(np.floor(ys).astype(np.int64), 0, h - 1)
    x0 = np.clip(np.floor(xs).astype(np.int64), 0, w - 1)
    y1, x1 = np.clip(y0 + 1, 0, h - 1), np.clip(x0 + 1, 0, w - 1)
    fy = np.clip(ys - y0, 0, 1).astype(np.float32)[:, None, None]
    fx = np.clip(xs - x0, 0, 1).astype(np.float32)[None, :, None]
    top = a[y0][:, x0] * (1 - fx) + a[y0][:, x1] * fx
    bot = a[y1][:, x0] * (1 - fx) + a[y1][:, x1] * fx
    return np.ascontiguousarray((top * (1 - fy) + bot * fy).astype(np.float32))


def draw_power_icon(cv, cx, cy, r, w, col, opacity=1.0):
    cv.arc(cx, cy, r, w, -60.0, 240.0, col, opacity)
    cv.capsule(cx, cy - r * 1.15, cx, cy - r * 0.25, w, col, opacity)


def procedural_panel(n):
    """无实拍图时的程序化 15 cm 彩屏底图（无文字，仅几何 / 彩色图标），版式与 LED_LAYOUT 一致。"""
    L = LED_LAYOUT
    cv = Canvas(n, n)
    S = float(n)
    c = 0.5 * S
    R, W = L["ring"]["r"] * S, L["ring"]["w"] * S
    gaps = sorted(L["ring"]["gaps"])
    for i, g0 in enumerate(gaps):     # 6 段白色外弧（屏幕角度：0=右，顺时针为正 → 取负号转换）
        g1 = gaps[(i + 1) % len(gaps)] + (360.0 if i == len(gaps) - 1 else 0.0)
        cv.arc(c, c, R, W, -(g0 + 2.2), -(g1 - 2.2), LED_WHITE)
    for name, (u, v) in L["status"].items():
        hb = L["status_half"] * S
        cv.rbox(u * S, v * S, hb, hb, 0.18 * hb, (0.35, 0.22, 0.16), width=0.004 * S, opacity=0.8)
        col = {"ban": (1.0, 0.18, 0.15), "open": (0.25, 0.95, 0.45)}.get(name, LED_WHITE)
        if name == "lock":
            cv.rbox(u * S, v * S + 0.01 * S, 0.018 * S, 0.014 * S, 0.004 * S, col, width=0.004 * S)
            cv.arc(u * S, v * S - 0.006 * S, 0.012 * S, 0.004 * S, 180.0, 360.0, col)
        else:
            cv.capsule(u * S - 0.022 * S, v * S - 0.012 * S, u * S + 0.022 * S, v * S - 0.012 * S, 0.007 * S, col)
            cv.capsule(u * S - 0.016 * S, v * S + 0.014 * S, u * S + 0.016 * S, v * S + 0.014 * S, 0.007 * S, col)
    for i, (u, v) in enumerate(L["programs"]):
        hb = L["program_half"] * S
        cv.rbox(u * S, v * S, hb, hb, 0.16 * hb, (0.35, 0.22, 0.16), width=0.004 * S, opacity=0.8)
        col = PROG_COLORS[i]
        cv.circle(u * S, v * S - 0.016 * S, 0.034 * S, col)
        cv.circle(u * S, v * S - 0.016 * S, 0.034 * S, (1, 1, 1), width=0.004 * S, opacity=0.5)
        cv.capsule(u * S - 0.03 * S, v * S + 0.037 * S, u * S + 0.03 * S, v * S + 0.037 * S, 0.008 * S, LED_WHITE)
    for name, (u, v) in L["controls"].items():
        r = L["control_r"] * S
        cv.circle(u * S, v * S, r, (0.35, 0.22, 0.16), width=0.004 * S, opacity=0.8)
        cv.circle(u * S, v * S - 0.012 * S, 0.03 * S, (0.35, 0.65, 1.0) if name != "adjust" else LED_WHITE,
                  width=None if name != "adjust" else 0.006 * S)
        cv.capsule(u * S - 0.026 * S, v * S + 0.036 * S, u * S + 0.026 * S, v * S + 0.036 * S, 0.008 * S, LED_WHITE)
    pu, pv = L["power"]
    cv.circle(pu * S, pv * S, L["power_r"] * S, (0.35, 0.22, 0.16), width=0.004 * S, opacity=0.8)
    draw_power_icon(cv, pu * S, pv * S, 0.045 * S, 0.010 * S, (0.95, 0.12, 0.12))
    wu, wv = L["wifi"]
    for k, rr in enumerate((0.012, 0.026, 0.040)):
        if k == 0:
            cv.circle(wu * S, wv * S + 0.02 * S, 0.008 * S, LED_WHITE)
        cv.arc(wu * S, wv * S + 0.02 * S, rr * S + 0.012 * S, 0.006 * S, -135.0, -45.0, LED_WHITE)
    for u, v in L["flags"].values():
        hb = L["flag_half"] * S
        cv.rbox(u * S, v * S, hb, hb, 0.18 * hb, (0.35, 0.22, 0.16), width=0.004 * S, opacity=0.8)
        cv.capsule(u * S - 0.02 * S, v * S - 0.01 * S, u * S + 0.02 * S, v * S - 0.01 * S, 0.007 * S, LED_WHITE)
        cv.capsule(u * S - 0.01 * S, v * S + 0.014 * S, u * S + 0.01 * S, v * S + 0.014 * S, 0.007 * S, LED_WHITE)
    for u, v in L["dots"]:
        cv.circle(u * S, v * S, L["dot_r"] * S, (1.0, 0.9, 0.1))
    return cv.rgb


def _soft_box(n, u, v, hu, hv, feather=0.004):
    S = float(n)
    x0, x1 = int(max(0, (u - hu - 2 * feather) * S)), int(min(n, (u + hu + 2 * feather) * S + 1))
    y0, y1 = int(max(0, (v - hv - 2 * feather) * S)), int(min(n, (v + hv + 2 * feather) * S + 1))
    X, Y = np.meshgrid((np.arange(x0, x1) + 0.5) / S, (np.arange(y0, y1) + 0.5) / S)
    d = np.maximum(np.abs(X - u) - hu, np.abs(Y - v) - hv)
    m = np.clip(0.5 - d / feather, 0.0, 1.0).astype(np.float32)
    return (slice(y0, y1), slice(x0, x1)), m


def _soft_disk(n, u, v, r, feather=0.004):
    S = float(n)
    x0, x1 = int(max(0, (u - r - 2 * feather) * S)), int(min(n, (u + r + 2 * feather) * S + 1))
    y0, y1 = int(max(0, (v - r - 2 * feather) * S)), int(min(n, (v + r + 2 * feather) * S + 1))
    X, Y = np.meshgrid((np.arange(x0, x1) + 0.5) / S, (np.arange(y0, y1) + 0.5) / S)
    d = np.hypot(X - u, Y - v) - r
    m = np.clip(0.5 - d / feather, 0.0, 1.0).astype(np.float32)
    return (slice(y0, y1), slice(x0, x1)), m


def parse_led_text(text):
    """'0:32' → (['0','3','2'], True)；'2H' / 'En' → 右对齐两位，冒号熄灭。"""
    if ":" in text:
        left, right = text.split(":", 1)
        cells = [(left[-1:] or " "), (right + "  ")[0], (right + "  ")[1]]
        return cells, True
    t = text[-3:]
    cells = [" "] * (3 - len(t)) + list(t)
    return cells, False


class LedPanel:
    """15 cm 圆形彩屏：底图（实拍抠底 / 程序化）+ 区域亮度调制 + 七段数码管重绘 + 交互光晕。"""

    def __init__(self, res, image_path=""):
        self.res = int(res)
        rgb = load_rgb_any(image_path) if image_path else None
        if rgb is not None:
            self.base = resize_square(prepare_panel(rgb), self.res)
            self.source = "real:" + os.path.basename(image_path)
        else:
            self.base = procedural_panel(self.res)
            self.source = "procedural"
        n, L = self.res, LED_LAYOUT
        self.reg_status = {k: _soft_box(n, u, v, L["status_half"], L["status_half"]) for k, (u, v) in L["status"].items()}
        self.reg_prog = [_soft_box(n, u, v, L["program_half"], L["program_half"]) for (u, v) in L["programs"]]
        self.reg_ctrl = {k: _soft_disk(n, u, v, L["control_r"]) for k, (u, v) in L["controls"].items()}
        self.reg_flags = {k: _soft_box(n, u, v, L["flag_half"], L["flag_half"]) for k, (u, v) in L["flags"].items()}
        bx = L["digits"]["box"]
        self.reg_digits = _soft_box(n, 0.5 * (bx[0] + bx[2]), 0.5 * (bx[1] + bx[3]),
                                    0.5 * (bx[2] - bx[0]), 0.5 * (bx[3] - bx[1]), 0.003)
        yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
        dx, dy = (xx + 0.5) / n - 0.5, (yy + 0.5) / n - 0.5
        rr = np.hypot(dx, dy)
        self.ring_m = (np.clip((rr - L["ring"]["inner"]) / 0.004, 0, 1) *
                       np.clip((L["ring"]["outer"] - rr) / 0.004, 0, 1)).astype(np.float32)
        self.ang_cw = np.degrees(np.arctan2(dx, -dy)) % 360.0        # 0 = 正上方，顺时针递增
        self.prog_col = []
        for i, (u, v) in enumerate(L["programs"]):
            sl, m = _soft_disk(n, u, v - 0.016, 0.034)
            c = (self.base[sl] * m[..., None]).reshape(-1, 3).sum(0) / max(1e-6, float(m.sum()))
            c = c / max(1e-3, float(c.max()))
            self.prog_col.append(tuple(float(x) for x in (0.35 * c + 0.65 * np.asarray(PROG_COLORS[i]))))

    @staticmethod
    def normalize_state(st):
        s = dict(LED_DEFAULT)
        s.update(st or {})
        s["status"] = tuple(sorted(s["status"]))
        s["flags"] = tuple(sorted(s["flags"]))
        for k in ("power", "ctrl_pulse", "prog_pulse", "ring_head"):
            s[k] = round(float(s[k]) * 40.0) / 40.0
        s["ring"] = round(float(s["ring"]) * 360.0) / 360.0
        return s

    @staticmethod
    def key(st):
        s = LedPanel.normalize_state(st)
        return hashlib.sha1(json.dumps(s, sort_keys=True).encode()).hexdigest()[:12]

    def render(self, st):
        s = self.normalize_state(st)
        n, L = self.res, LED_LAYOUT
        S = float(n)
        F = np.ones((n, n), np.float32)

        def setf(reg, val):
            sl, m = reg
            F[sl] = F[sl] * (1.0 - m) + val * m

        test = bool(s["test"])
        for k, reg in self.reg_status.items():
            setf(reg, 1.0 if (test or k in s["status"]) else LED_OFF)
        for i, reg in enumerate(self.reg_prog):
            if test:
                v = 1.0
            elif s["prog"] is None:
                v = 0.62
            else:
                v = 1.0 if i == s["prog"] else 0.36
            setf(reg, v)
        for k, reg in self.reg_ctrl.items():
            setf(reg, 1.0 if (test or k == s["ctrl"]) else 0.80)
        for k, reg in self.reg_flags.items():
            setf(reg, 1.0 if (test or k in s["flags"]) else LED_OFF)
        lit_deg = 360.0 * clamp01(s["ring"])
        lit = np.clip((lit_deg - self.ang_cw) / 2.5 + 0.5, 0.0, 1.0)
        F = F * (1.0 - self.ring_m) + (LED_OFF + (1.0 - LED_OFF) * lit) * self.ring_m
        out = self.base * F[..., None]
        sl, m = self.reg_digits
        out[sl] *= (1.0 - m)[..., None]
        cv = Canvas(0, 0, rgb=out)
        D = L["digits"]
        cells, colon = parse_led_text("8:88" if test else s["text"])
        if s["text"] or test:
            for ch, u in zip(cells, D["cells"]):
                seg7_digit(cv, ch, u * S, D["top"] * S, D["w"] * S, D["h"] * S, D["t"] * S, LED_WHITE)
            if colon:
                for v in D["colon_v"]:
                    cv.rbox(D["colon"] * S, v * S, 0.0085 * S, 0.0085 * S, 0.003 * S, LED_WHITE)
        if s["prog"] is not None and not test:
            u, v = L["programs"][int(s["prog"])]
            col = self.prog_col[int(s["prog"])]
            cv.glow(u * S, v * S, L["program_half"] * S * 1.02, col, 0.010 * S, 0.30 + 0.9 * s["prog_pulse"])
        if s["ctrl"] and s["ctrl_pulse"] > 0.01:
            u, v = L["controls"][s["ctrl"]]
            cv.glow(u * S, v * S, L["control_r"] * S, (0.80, 0.92, 1.0), 0.012 * S, 1.1 * s["ctrl_pulse"])
        if s["ring_head"] > 0.01 and 0.0 < s["ring"] < 1.0:
            a = math.radians(lit_deg)
            hx, hy = 0.5 * S + L["ring"]["r"] * S * math.sin(a), 0.5 * S - L["ring"]["r"] * S * math.cos(a)
            cv.glow(hx, hy, 0.0, LED_WHITE, 0.012 * S, 0.8 * s["ring_head"])
        return np.clip(cv.rgb * s["power"], 0.0, 1.0)


def led_track(events):
    """事件表 [(t, {字段: 值或 f(t)})] → 状态函数 st(t)；值可为 callable(t)。"""
    events = sorted(events, key=lambda e: e[0])

    def fn(t):
        st = dict(LED_DEFAULT)
        for te, upd in events:
            if t + 1e-6 >= te:
                for k, v in upd.items():
                    st[k] = v
        for k in list(st.keys()):
            if callable(st[k]):
                st[k] = st[k](t)
        return st
    return fn


def press(t0, decay=5.0):
    return lambda t: pulse(t, t0, decay)


RUN = ("ban", "wash", "lock")          # 运行中：严禁开门（红）/ 清洗中 / 门锁

# 各镜头彩屏状态时间线（镜头内本地秒）；文字与后期 HUD、拟音触控点完全同步
LED_TRACKS = {
    "S01": [(0.0, dict(power=0.0, text="", ring=0.0)),
            (2.0, dict(power=lambda t: smoothstep(2.0, 2.15, t), test=True,
                       ring=lambda t: smoothstep(2.0, 2.45, t), ring_head=lambda t: 1.0 - seg(t, 2.35, 2.5))),
            (2.95, dict(test=False, power=1.0, text="0:32", prog=PROG_INDEX["std"], status=("open",), ring=1.0,
                        ring_head=0.0, ctrl="program", ctrl_pulse=press(2.95), prog_pulse=press(2.95, 3.0)))],
    "S02": [(0.0, dict(text="0:32", prog=PROG_INDEX["std"], status=("open",), ring=1.0))],
    "S03": [(0.0, dict(text="0:32", prog=PROG_INDEX["std"], status=("open",), ring=1.0))],
    "S04": [(0.0, dict(text="0:32", prog=PROG_INDEX["std"], status=("open",), ring=1.0))],
    "SPOT_FL34": [(0.0, dict(text="0:32", prog=PROG_INDEX["std"], status=("open",), ring=1.0))],
    "SPOT_FRONT": [(0.0, dict(text="0:32", prog=PROG_INDEX["std"], status=("open",), ring=1.0))],
    "SPOT_OPEN": [(0.0, dict(text="0:32", prog=PROG_INDEX["std"], status=("open",), ring=1.0))],
    "S05": [(0.0, dict(text="0:32", prog=PROG_INDEX["std"], status=("open",), ring=1.0)),
            (0.2, dict(status=RUN, flags=("uv",), ctrl="start", ctrl_pulse=press(0.2),
                       ring=lambda t: 1.0 / 6.0 * smoothstep(0.2, 3.8, t), ring_head=1.0))],
    "S06": [(0.0, dict(text="0:06", prog=PROG_INDEX["spin"], status=("open",), ring=1.0,
                       ctrl="program", ctrl_pulse=press(0.0), prog_pulse=press(0.0, 3.0))),
            (0.5, dict(status=RUN, flags=("uv",), ctrl="start", ctrl_pulse=press(0.5),
                       ring=lambda t: (2.0 / 6.0) * seg(t, 1.2, 2.2) + (4.0 / 6.0) * seg(t, 2.2, 4.0),
                       ring_head=1.0))],
    "S07": [(0.0, dict(text="0:38", prog=PROG_INDEX["heat"], status=RUN, flags=("uv",), ring=0.0,
                       ctrl="program", ctrl_pulse=press(0.0), prog_pulse=press(0.0, 3.0))),
            (1.0, dict(text="0:53", prog=PROG_INDEX["stain"], ctrl="program", ctrl_pulse=press(1.0),
                       prog_pulse=press(1.0, 3.0), ring=lambda t: 0.5 / 6.0 * seg(t, 1.0, 4.0), ring_head=1.0))],
    "S08": [(0.0, dict(text="0:32", prog=PROG_INDEX["std"], status=("open",), ring=1.0)),
            (0.2, dict(text="2H", prog=None, status=("ban", "dry", "lock"), flags=("uv",), ctrl="dry",
                       ctrl_pulse=press(0.2))),
            (0.9, dict(text="4H", ctrl_pulse=press(0.9))),
            (1.6, dict(text="6H", ctrl_pulse=press(1.6))),
            (2.3, dict(text="2H", ctrl_pulse=press(2.3), ring=lambda t: 0.6 / 6.0 * seg(t, 2.3, 4.0), ring_head=1.0))],
    "S09": [(0.0, dict(text="0:32", prog=PROG_INDEX["std"], status=RUN, flags=("uv",),
                       ring=lambda t: (2.0 + 0.5 * seg(t, 0.0, 4.0)) / 6.0, ring_head=1.0))],
    "S10": [(0.0, dict(text="0:01", prog=PROG_INDEX["std"], status=RUN, ring=lambda t: 5.8 / 6.0)),
            (0.5, dict(text="En", status=("open",), flags=(), ring=1.0, prog=PROG_INDEX["std"]))],
}


def led_state_at(sid, t):
    return led_track(LED_TRACKS[sid])(t)


def led_dump(a):
    """脱离 Blender 导出全部关键彩屏状态（QA / 设计评审）。"""
    out = os.path.abspath(a.led_dump)
    os.makedirs(out, exist_ok=True)
    panel = LedPanel(a.led_res or 1024, a.led_image)
    keyframes = [("boot_test_8-88", "S01", 2.6), ("std_0-32", "S01", 3.4), ("run_std_0-32", "S05", 1.5),
                 ("spin_0-06", "S06", 0.3), ("spin_run_0-06", "S06", 3.0), ("heat_0-38", "S07", 0.5),
                 ("stain_0-53", "S07", 2.5), ("dry_2H", "S08", 0.5), ("dry_4H", "S08", 1.2),
                 ("dry_6H", "S08", 1.9), ("uv_run", "S09", 2.0), ("finish_En", "S10", 1.5)]
    for name, sid, t in keyframes:
        save_png_any(os.path.join(out, "led_%s.png" % name), panel.render(led_state_at(sid, t)))
        print("  ✔ led_%s.png  (%s t=%.2fs, %s)" % (name, sid, t, panel.source))
    print("彩屏状态图已导出 → %s" % out)

# =============================================================================
# 4. 参数
# =============================================================================
QUALITY = {
    "preview": dict(res=50, samples=24, thresh=0.06, step=2, tlimit=0.0, led_res=768, vol_rate=4.0,
                    bounces=(8, 2, 4, 6), transp=10),
    "final": dict(res=100, samples=64, thresh=0.025, step=1, tlimit=26.0, led_res=1536, vol_rate=1.5,
                  bounces=(12, 3, 6, 10), transp=16),
}
SHOT_SAMPLE_MUL = {"S04": 1.5, "S07": 1.5, "S08": 1.25, "S09": 1.5}


def parse_args(argv):
    argv = argv[argv.index("--") + 1:] if "--" in argv else argv[1:]
    p = argparse.ArgumentParser(description="0.9kg compact front-load washer · 40s 9:16 flagship film renderer (Colab T4)")
    p.add_argument("--obj", default="", help="OBJ 路径：09kg_drum_washer_clean_upright.obj 或 洗衣机_stp_2.obj")
    p.add_argument("--clean-upright", nargs="?", const="on", default="auto", choices=["auto", "on", "off"],
                   help="已烘焙直立模型：跳过旋转与卡簧剔除（auto=按文件名 *clean_upright* 自动识别）")
    p.add_argument("--led-image", default="", help="15cm 实拍彩屏图（led_real_cropped.png），缺省则程序化回退")
    p.add_argument("--outdir", default="", help="输出根目录（可直接指向 Google Drive）")
    p.add_argument("--shots", default="all", help="all 或 S01,S02,...")
    p.add_argument("--quality", default="preview", choices=["preview", "final"])
    p.add_argument("--fps", type=int, default=30)
    p.add_argument("--encode", action="store_true", help="渲染完成后用 ffmpeg 封装各镜头与全片无声粗剪 MP4")
    p.add_argument("--variant", default="auto", choices=["auto", "grey", "white"],
                   help="auto=按分镜配色；grey/white=单镜头配色强制覆盖（S10 双色不受影响）")
    p.add_argument("--samples", type=int, default=0)
    p.add_argument("--res-scale", type=int, default=0)
    p.add_argument("--frame-step", type=int, default=0)
    p.add_argument("--frames", default="", help="仅渲染部分本地帧，如 1-30 / 1,60,120")
    p.add_argument("--time-limit", type=float, default=-1.0, help="单帧采样时间上限（秒，-1=按质量档）")
    p.add_argument("--device", default="auto", choices=["auto", "optix", "cuda", "cpu"])
    p.add_argument("--denoiser", default="auto", choices=["auto", "oidn", "optix", "off"])
    p.add_argument("--cache", default="auto")
    p.add_argument("--up", default="Y", choices=["Y", "Z"])
    p.add_argument("--smooth-angle", type=float, default=35.0)
    p.add_argument("--clean", action="store_true")
    p.add_argument("--merge-dist", type=float, default=0.005)
    p.add_argument("--cull", default="")
    p.add_argument("--remap", default="")
    p.add_argument("--decal-slot", type=int, default=12)
    p.add_argument("--led-diameter", type=float, default=0.15, help="彩屏物理外径（m），严格 0.15")
    p.add_argument("--led-offset", default="0,0", help="彩屏平移 dx,dz（CAD mm）")
    p.add_argument("--led-gain", type=float, default=LED_GAIN)
    p.add_argument("--led-res", type=int, default=0)
    p.add_argument("--led-map", default="project", choices=["project", "uv"],
                   help="project=v5 正面投影（默认）；uv=使用直立模型 Slot 12 自带 UV")
    p.add_argument("--led-dump", default="", help="只导出彩屏状态 PNG 到该目录后退出")
    p.add_argument("--save-led-states", action="store_true", help="把渲染中用到的每个彩屏状态另存到 textures/led_states")
    p.add_argument("--feet-slot", type=int, default=21)
    p.add_argument("--front-slot", type=int, default=12)
    p.add_argument("--door-slot", type=int, default=15)
    p.add_argument("--front-rot", type=float, default=None)
    p.add_argument("--clip-cull", default="auto", choices=["auto", "off"])
    p.add_argument("--clip-slots", default=CLIP_SLOTS_DEFAULT)
    p.add_argument("--clip-eps", type=float, default=0.8)
    p.add_argument("--hide-slots", default=None, help="整槽隐藏（原始 CAD 默认 18,19,22,5；直立模型默认无）")
    p.add_argument("--door-slots", default="12,15,10,8", help="随门开合的槽（门圆柱内、桶口之前的面）")
    p.add_argument("--drum-slots", default="17,4,11", help="随内桶旋转的槽（桶轴圆柱内的面）")
    p.add_argument("--door-open-deg", type=float, default=100.0, help="开门角度（安全范围 0–105°）")
    p.add_argument("--lifters", default="auto", choices=["auto", "mask", "procedural", "off"])
    p.add_argument("--lifter-halfwidth", type=float, default=11.0, help="提升筋角向半宽（度）")
    p.add_argument("--exposure", type=float, default=0.0)
    p.add_argument("--look", default="AgX - Medium High Contrast")
    p.add_argument("--force", action="store_true")
    p.add_argument("--save-blend", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    a = p.parse_args(argv)
    if not (0.0 <= a.door_open_deg <= 105.0):
        p.error("--door-open-deg 必须位于 0–105°（CAD 无碰撞安全范围）")
    if not a.led_dump and not a.outdir:
        p.error("需要 --outdir")
    return a


def parse_frames(spec, total, step, must=()):
    if not spec:
        fr = set(range(1, total + 1, max(1, step)))
    else:
        fr = set()
        for part in spec.split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                x, y = part.split("-", 1)
                fr.update(range(int(x) if x else 1, (int(y) if y else total) + 1))
            else:
                fr.add(int(part))
        fr = set(sorted(fr)[:: max(1, step)])
    fr.update(m for m in must if not spec)
    return sorted(f for f in fr if 1 <= f <= total)

# =============================================================================
# 5. 网格：导入 / 槽位 / 归一化 / 卡簧剔除 / 平滑 / 缓存（沿用 v5，新增直立模型分支）
# =============================================================================
class Ctx:
    pass


def mesh_arrays(me):
    nv, npo, nl = len(me.vertices), len(me.polygons), len(me.loops)
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("co", co)
    ls = np.empty(npo, np.int32)
    me.polygons.foreach_get("loop_start", ls)
    lt = np.empty(npo, np.int32)
    me.polygons.foreach_get("loop_total", lt)
    mi = np.empty(npo, np.int32)
    me.polygons.foreach_get("material_index", mi)
    lv = np.empty(nl, np.int32)
    me.loops.foreach_get("vertex_index", lv)
    return co.reshape(-1, 3), ls, lt, mi, lv


def build_mesh_subset(name, co, ls, lt, mi, lv, poly_mask, materials, mat_index=None):
    """numpy 高速子网格构建（v5；不经过 bmesh，648 万面级别秒级完成）。"""
    sel_ls = ls[poly_mask].astype(np.int64)
    sel_lt = lt[poly_mask].astype(np.int64)
    npo = len(sel_lt)
    nl = int(sel_lt.sum())
    new_ls = np.zeros(npo, np.int64)
    if npo > 1:
        new_ls[1:] = np.cumsum(sel_lt)[:-1]
    loop_idx = np.repeat(sel_ls - new_ls, sel_lt) + np.arange(nl, dtype=np.int64)
    old_v = lv[loop_idx]
    used = np.zeros(len(co), bool)
    used[old_v] = True
    remap = np.cumsum(used, dtype=np.int64) - 1
    me = bpy.data.meshes.new(name)
    me.vertices.add(int(used.sum()))
    me.vertices.foreach_set("co", np.ascontiguousarray(co[used], np.float32).ravel())
    me.loops.add(nl)
    me.loops.foreach_set("vertex_index", remap[old_v].astype(np.int32))
    me.polygons.add(npo)
    me.polygons.foreach_set("loop_start", new_ls.astype(np.int32))
    try:
        me.polygons.foreach_set("loop_total", sel_lt.astype(np.int32))
    except (AttributeError, TypeError, RuntimeError):
        pass
    for m in materials:
        me.materials.append(m)
    idx = mi[poly_mask] if mat_index is None else np.full(npo, mat_index, np.int32)
    me.polygons.foreach_set("material_index", idx.astype(np.int32))
    me.update(calc_edges=True)
    return me


def get_slot_ids(obj):
    if "wm_slot_ids" in obj.keys():
        return [int(v) if int(v) >= 0 else None for v in obj["wm_slot_ids"]]
    ids, names = [], []
    for s in obj.material_slots:
        nm = s.material.name if s.material else ""
        m = SLOT_RE.search(nm)
        ids.append(int(m.group(1)) if m else None)
        names.append(nm)
    if all(v is None for v in ids):
        log("[warn] 未匹配到 'Material<N>' 槽名，退化为按槽索引编号")
        ids = list(range(len(ids)))
    obj["wm_slot_ids"] = [(-1 if v is None else v) for v in ids]
    obj["wm_slot_names"] = json.dumps(names, ensure_ascii=False)
    return ids


def slot_stats(obj):
    co, ls, lt, mi, lv = mesh_arrays(obj.data)
    ids = get_slot_ids(obj)
    loop_mi = np.repeat(mi, lt)
    counts = np.bincount(mi, minlength=len(ids))
    stats = {"_all": dict(min=co.min(0).tolist(), max=co.max(0).tolist(), faces=int(len(mi)), verts=int(len(co)))}
    used = np.zeros(len(co), bool)
    for idx, sid in enumerate(ids):
        if sid is None or idx >= len(counts) or counts[idx] == 0:
            continue
        used[:] = False
        used[lv[loop_mi == idx]] = True
        pts = co[used]
        stats[sid] = dict(index=idx, faces=int(counts[idx]), verts=int(len(pts)),
                          min=pts.min(0).tolist(), max=pts.max(0).tolist(), centroid=pts.mean(0).tolist())
    return stats


def import_obj(path, up):
    before = set(bpy.data.objects)
    kw = dict(filepath=path, global_scale=1.0, validate_meshes=False,
              forward_axis="NEGATIVE_Z" if up == "Y" else "Y", up_axis=up,
              use_split_objects=False, use_split_groups=False)
    t0 = time.time()
    try:
        bpy.ops.wm.obj_import(**kw)
    except TypeError:
        kw.pop("use_split_objects")
        kw.pop("use_split_groups")
        bpy.ops.wm.obj_import(**kw)
    new = [o for o in bpy.data.objects if o not in before and o.type == "MESH"]
    if not new:
        raise SystemExit("OBJ 导入失败：未生成网格对象")
    if len(new) > 1:
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        for o in new:
            o.select_set(True)
        bpy.context.view_layer.objects.active = new[0]
        bpy.ops.object.join()
        obj = bpy.context.view_layer.objects.active
    else:
        obj = new[0]
    bpy.context.view_layer.update()
    obj.data.transform(obj.matrix_world)
    obj.matrix_basis = Matrix.Identity(4)
    obj.name, obj.data.name = "WASHER", "WASHER_MESH"
    log("OBJ 导入完成 %.1fs：%d 顶点 / %d 面 / %d 材质槽" % (
        time.time() - t0, len(obj.data.vertices), len(obj.data.polygons), len(obj.material_slots)))
    return obj


def bmesh_clean(obj, dist):
    log("bmesh 清理：合并距离 %.4f + 统一法线 ..." % dist)
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if dist > 0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def normalize(obj, st, a):
    """v5 原始 CAD 正立姿态：raw X→+Z / raw Y→-Y / raw Z→+X（det=+1），高度 0.37 m，立脚 z=0。"""
    AC = (axis_conversion(from_forward="-Z", from_up="Y", to_forward="Y", to_up="Z").to_4x4()
          if a.up == "Y" else Matrix.Identity(4))
    R = Matrix(RAW_TO_BLENDER).to_4x4() @ AC.inverted()
    if a.front_rot:
        R = Matrix.Rotation(math.radians(a.front_rot), 4, "Z") @ R
    pts = [R @ c for c in bbox_corners(st["_all"]["min"], st["_all"]["max"])]
    zmin, zmax = min(p.z for p in pts), max(p.z for p in pts)
    body = st.get(0) or st["_all"]
    bp = [R @ c for c in bbox_corners(body["min"], body["max"])]
    cx = (min(p.x for p in bp) + max(p.x for p in bp)) * 0.5
    cy = (min(p.y for p in bp) + max(p.y for p in bp)) * 0.5
    h = zmax - zmin
    s = TARGET_HEIGHT / h
    M = Matrix.Translation((-cx * s, -cy * s, -zmin * s)) @ Matrix.Diagonal((s, s, s, 1.0)) @ R
    obj.data.transform(M)
    obj.data.update()
    obj["wm_norm_matrix"] = [M[i][j] for i in range(4) for j in range(4)]
    obj["wm_up"] = a.up
    obj["wm_mm"] = s
    log("姿态：前开门正立 raw X→+Z, raw Y→-Y, raw Z→+X（det=+1 无镜像）；原始高度 %.1f → %.3f m（缩放 %.6f）"
        % (h, TARGET_HEIGHT, s))
    check_pose(obj, st, M, a)


def check_pose(obj, st, M, a):
    ztop = TARGET_HEIGHT
    all_lo_y = min((M @ c).y for c in bbox_corners(st["_all"]["min"], st["_all"]["max"]))
    for sid, what in ((a.feet_slot, "立脚"), (a.front_slot, "前门")):
        sst = st.get(sid)
        if not sst:
            continue
        q = [M @ c for c in bbox_corners(sst["min"], sst["max"])]
        if what == "立脚":
            ok = min(p.z for p in q) < 0.002 and max(p.z for p in q) < 0.25 * ztop
            log("  立脚 Slot %02d：z=[%.4f, %.4f] m %s" % (sid, min(p.z for p in q), max(p.z for p in q),
                                                       "✔ 踩在 Z=0 地面" if ok else "⚠ 未贴地"))
        else:
            ok = min(p.y for p in q) - all_lo_y < 0.004
            log("  前门 Slot %02d：最前 y=%.4f（整机最前 %.4f）%s" % (sid, min(p.y for p in q), all_lo_y,
                                                              "✔ 正对 -Y 镜头" if ok else "⚠ 未朝 -Y"))


def normalize_clean(obj, st, a):
    """已烘焙直立模型：不做 CAD 旋转与卡簧剔除，只识别文件轴向（Z-up 直存 / Blender 默认 Y-up 导出），
    再按 0.37 m 高度缩放、立脚落地 Z=0、机身水平居中。"""
    cands = {"file_z_up": Matrix.Identity(4),
             "file_y_up": Matrix(((1, 0, 0, 0), (0, 0, -1, 0), (0, 1, 0, 0), (0, 0, 0, 1)))}
    best, best_score = "file_z_up", -1e9
    for name, R in cands.items():
        allp = [R @ c for c in bbox_corners(st["_all"]["min"], st["_all"]["max"])]
        zmin = min(p.z for p in allp)
        ymin = min(p.y for p in allp)
        score = 0.0
        ft = st.get(a.feet_slot)
        if ft:
            fz = min((R @ c).z for c in bbox_corners(ft["min"], ft["max"]))
            score -= abs(fz - zmin) / max(1e-9, max(p.z for p in allp) - zmin)
        fr = st.get(a.front_slot)
        if fr:
            fy = min((R @ c).y for c in bbox_corners(fr["min"], fr["max"]))
            score -= abs(fy - ymin) / max(1e-9, max(p.y for p in allp) - ymin)
        log("  直立模型轴向候选 %-10s 评分 %.4f" % (name, score))
        if score > best_score:
            best, best_score = name, score
    R = cands[best]
    pts = [R @ c for c in bbox_corners(st["_all"]["min"], st["_all"]["max"])]
    zmin, zmax = min(p.z for p in pts), max(p.z for p in pts)
    body = st.get(0) or st["_all"]
    bp = [R @ c for c in bbox_corners(body["min"], body["max"])]
    cx = (min(p.x for p in bp) + max(p.x for p in bp)) * 0.5
    cy = (min(p.y for p in bp) + max(p.y for p in bp)) * 0.5
    s = TARGET_HEIGHT / (zmax - zmin)
    M = Matrix.Translation((-cx * s, -cy * s, -zmin * s)) @ Matrix.Diagonal((s, s, s, 1.0)) @ R
    obj.data.transform(M)
    obj.data.update()
    obj["wm_norm_matrix"] = [M[i][j] for i in range(4) for j in range(4)]
    obj["wm_up"] = "Z"
    obj["wm_mm"] = TARGET_HEIGHT / RAW_HEIGHT_MM
    log("直立模型：轴向 %s，高度 %.4f → %.3f m（缩放 %.6f），跳过重复旋转与卡簧剔除" % (best, zmax - zmin, TARGET_HEIGHT, s))
    check_pose(obj, st, M, a)


def cull_slots(obj, sids):
    ids = get_slot_ids(obj)
    drop = [i for i, s in enumerate(ids) if s in sids]
    if not drop:
        return
    co, ls, lt, mi, lv = mesh_arrays(obj.data)
    keep = ~np.isin(mi, drop)
    old = obj.data
    me = build_mesh_subset("WASHER_MESH", co, ls, lt, mi, lv, keep, list(old.materials))
    obj.data = me
    bpy.data.meshes.remove(old)
    me.name = "WASHER_MESH"
    log("整槽隐藏 %s：%d → %d 面（材质槽保持 %d 个）" % (sids, len(mi), int(keep.sum()), len(me.materials)))


def _face_loops(ls, lt, lv, faces):
    sl, st = ls[faces].astype(np.int64), lt[faces].astype(np.int64)
    n = int(st.sum())
    off = np.zeros(len(st), np.int64)
    if len(st) > 1:
        off[1:] = np.cumsum(st)[:-1]
    idx = np.repeat(sl - off, st) + np.arange(n, dtype=np.int64)
    return lv[idx], np.repeat(np.arange(len(faces), dtype=np.int64), st)


def _components(weld_id, owner, nf, max_iter=4000):
    _, inv = np.unique(weld_id, return_inverse=True)
    nv = int(inv.max()) + 1 if len(inv) else 0
    lab = np.arange(nf, dtype=np.int64)
    for _ in range(max_iter):
        lv_ = np.full(nv, nf, np.int64)
        np.minimum.at(lv_, inv, lab[owner])
        new = lab.copy()
        np.minimum.at(new, owner, lv_[inv])
        new = new[new]
        new = new[new]
        if np.array_equal(new, lab):
            return lab, True
        lab = new
    return lab, False


def door_circle_xz(pts, sectors=16):
    """v5 前门圆拟合：扇区最远点 + 中位数剔除凸耳/铰链鼓包 + Kåsa 最小二乘。返回 (cx, cz, R)。"""
    x, z = pts[:, 0].astype(np.float64), pts[:, 2].astype(np.float64)
    x0, x1 = np.percentile(x, [0.5, 99.5])
    z0, z1 = np.percentile(z, [0.5, 99.5])
    cx, cz = 0.5 * (x0 + x1), 0.5 * (z0 + z1)
    R = 0.25 * ((x1 - x0) + (z1 - z0))
    for _ in range(2):
        r = np.hypot(x - cx, z - cz)
        sec = ((np.arctan2(z - cz, x - cx) + math.pi) / (2 * math.pi) * sectors).astype(np.int64) % sectors
        fx, fz, fr = [], [], []
        for k in range(sectors):
            m = np.nonzero(sec == k)[0]
            if len(m):
                j = m[np.argmax(r[m])]
                fx.append(x[j])
                fz.append(z[j])
                fr.append(r[j])
        if len(fr) < 5:
            break
        fx, fz, fr = np.array(fx), np.array(fz), np.array(fr)
        med = float(np.median(fr))
        ok = np.abs(fr - med) < 0.012 * med
        if ok.sum() < 5:
            R = med
            break
        A = np.stack([fx[ok], fz[ok], np.ones(int(ok.sum()))], 1)
        b = fx[ok] ** 2 + fz[ok] ** 2
        sol = np.linalg.lstsq(A, b, rcond=None)[0]
        cx, cz = 0.5 * sol[0], 0.5 * sol[1]
        R = math.sqrt(max(1e-12, sol[2] + cx * cx + cz * cz))
    return float(cx), float(cz), float(R)


def obj_mm_bbox(obj, mn, mx):
    """归一化坐标 → 原始 OBJ 毫米坐标（逆归一化矩阵 + 逆轴向转换）。"""
    flat = [float(v) for v in obj["wm_norm_matrix"]]
    M = Matrix([flat[i * 4:(i + 1) * 4] for i in range(4)])
    up = obj.get("wm_up", "Y")
    AC = axis_conversion(from_forward="-Z", from_up="Y", to_forward="Y", to_up="Z").to_4x4() if up == "Y" else Matrix.Identity(4)
    inv = AC.inverted() @ M.inverted()
    pts = [inv @ c for c in bbox_corners(mn, mx)]
    return ([round(min(p[i] for p in pts), 1) for i in range(3)], [round(max(p[i] for p in pts), 1) for i in range(3)])


def cull_exposed_parts(obj, a):
    """v5 卡簧剔除（逐项沿用）：门圆拟合 → Slot 12 径向裁掉门圆外凸耳 → 检测槽候选顶点 5 向射线外露判定
    → 小件整件删除 / 大件只削外露面。只删面，不动材质槽。"""
    t0 = time.time()
    ids = get_slot_ids(obj)
    mm = float(obj["wm_mm"])
    eps = a.clip_eps * mm
    co, ls, lt, mi, lv = mesh_arrays(obj.data)
    idx_of = {s: i for i, s in enumerate(ids) if s is not None}
    if a.clip_slots.strip():
        scan = [int(x) for x in a.clip_slots.split(",") if x.strip()]
    else:
        scan = [s for s in idx_of if s not in CLIP_EXEMPT_SLOTS]
    glass_sid = a.decal_slot
    ring_sid = a.door_slot if a.door_slot in idx_of else glass_sid
    shell_idx = [idx_of[s] for s in CLIP_SHELL_SLOTS if s in idx_of]
    if ring_sid not in idx_of or not shell_idx or not scan:
        log("[warn] 卡簧剔除跳过：缺少门外圈槽 / 壳体槽 / 检测槽")
        return
    fv, _ = _face_loops(ls, lt, lv, np.nonzero(mi == idx_of[ring_sid])[0])
    rp = co[np.unique(fv)]
    y_back = float(rp[:, 1].max())
    gp = None
    if glass_sid in idx_of:
        fv, _ = _face_loops(ls, lt, lv, np.nonzero(mi == idx_of[glass_sid])[0])
        gp = co[np.unique(fv)]
    dcx, dcz, dR = door_circle_xz(rp if gp is None else np.concatenate([rp, gp]))
    y_glass = float(rp[:, 1].min())
    if gp is not None:
        gin = np.hypot(gp[:, 0] - dcx, gp[:, 2] - dcz) < dR - 2.0 * mm
        if gin.any():
            y_glass = float(gp[gin, 1].min())
    r_all = np.hypot(co[:, 0] - dcx, co[:, 2] - dcz)
    drop = np.zeros(len(mi), bool)
    report = []
    if glass_sid in scan and glass_sid in idx_of:
        gf = np.nonzero(mi == idx_of[glass_sid])[0]
        gfv, gown = _face_loops(ls, lt, lv, gf)
        out_v = r_all[gfv] > dR + eps
        sel = gf[np.unique(gown[out_v])]
        if len(sel):
            drop[sel] = True
            sfv, _ = _face_loops(ls, lt, lv, sel)
            pmn, pmx = co[sfv].min(0), co[sfv].max(0)
            report.append(dict(slot=glass_sid, action="trim_tab_outside_door", faces=int(len(sel)),
                               part_size_mm=round(float((pmx - pmn).max() / mm), 1),
                               beyond_door_mm=round(float((r_all[gfv].max() - dR) / mm), 1),
                               bbox_obj_mm=list(obj_mm_bbox(obj, pmn.tolist(), pmx.tolist()))))
    scan_idx = [idx_of[s] for s in scan if s in idx_of and s != glass_sid]
    seed_local = np.zeros(0, np.int64)
    exposed = np.zeros(len(co), bool)
    cand_f = np.nonzero(np.isin(mi, scan_idx))[0] if scan_idx else np.zeros(0, np.int64)
    if len(cand_f):
        fv, owner = _face_loops(ls, lt, lv, cand_f)
        cv = np.unique(fv)
        cv = cv[(co[cv, 1] < y_back) & ((r_all[cv] > dR + eps) | (co[cv, 1] < y_glass - eps))]
        if len(cv):
            shell_me = build_mesh_subset("TMP_SHELL", co, ls, lt, mi, lv, np.isin(mi, shell_idx) & ~drop, [])
            tmp = bpy.data.objects.new("TMP_SHELL", shell_me)
            bpy.context.scene.collection.objects.link(tmp)
            dg = bpy.context.evaluated_depsgraph_get()
            tree = BVHTree.FromObject(tmp, dg)
            bpy.data.objects.remove(tmp, do_unlink=True)
            bpy.data.meshes.remove(shell_me)
            dirs = [Vector(d).normalized() for d in CLIP_RAY_DIRS]
            for vi, xyz in zip(cv.tolist(), co[cv].tolist()):
                p = Vector(xyz)
                for d in dirs:
                    if tree.ray_cast(p + d * 2e-5, d, 2.0)[0] is None:
                        exposed[vi] = True
                        break
            seed_local = np.unique(owner[exposed[fv]])
    if not len(seed_local) and not drop.any():
        log("卡簧剔除：无外露工程件（%.1fs）" % (time.time() - t0))
        obj["wm_clip_report"] = "[]"
        return
    margin = 60.0 * mm
    q = 0.02 * mm

    def wkey(pts):
        w = np.round(pts / q).astype(np.int64)
        return (w[:, 0] * 73856093) ^ (w[:, 1] * 19349663) ^ (w[:, 2] * 83492791)

    for sidx in sorted(set(mi[cand_f[seed_local]].tolist())):
        sid = ids[sidx]
        seeds = cand_f[seed_local][mi[cand_f[seed_local]] == sidx]
        sfv, _ = _face_loops(ls, lt, lv, seeds)
        bmn, bmx = co[sfv].min(0) - margin, co[sfv].max(0) + margin
        sf = np.nonzero(mi == sidx)[0]
        sfv_all, sown = _face_loops(ls, lt, lv, sf)
        p = co[sfv_all]
        inside = np.ones(len(sf), bool)
        out_loop = ((p < bmn) | (p > bmx)).any(1)
        inside[np.unique(sown[out_loop])] = False
        loc_f = sf[inside]
        out_keys = np.unique(wkey(p[~inside[sown]]))
        lfv, lown = _face_loops(ls, lt, lv, loc_f)
        lkeys = wkey(co[lfv])
        lab, ok = _components(lkeys, lown, len(loc_f))
        f_exp = np.zeros(len(loc_f), bool)
        f_exp[np.unique(lown[exposed[lfv]])] = True
        f_trunc = np.zeros(len(loc_f), bool)
        f_trunc[np.unique(lown[np.isin(lkeys, out_keys)])] = True
        for comp in np.unique(lab[f_exp]):
            cf = lab == comp
            cfv = lfv[cf[lown]]
            pmn, pmx = co[cfv].min(0), co[cfv].max(0)
            size_mm = float((pmx - pmn).max() / mm)
            touches = bool(f_trunc[cf].any())
            whole = ok and size_mm < CLIP_SMALL_MM and not touches
            sel = loc_f[cf] if whole else loc_f[cf & f_exp]
            drop[sel] = True
            beyond = max(float(r_all[cfv].max() - dR), float(y_glass - co[cfv, 1].min()))
            report.append(dict(slot=sid, action="hide_part" if whole else "trim_exposed_faces",
                               faces=int(len(sel)), part_size_mm=round(size_mm, 1),
                               beyond_door_mm=round(beyond / mm, 1),
                               bbox_obj_mm=list(obj_mm_bbox(obj, pmn.tolist(), pmx.tolist()))))
    old = obj.data
    me = build_mesh_subset("WASHER_MESH", co, ls, lt, mi, lv, ~drop, list(old.materials))
    obj.data = me
    bpy.data.meshes.remove(old)
    me.name = "WASHER_MESH"
    obj["wm_clip_report"] = json.dumps(report, ensure_ascii=False)
    log("卡簧剔除：门圆 R=%.4f m / 门玻璃 y=%.4f；删除 %d 面（%.1fs）" % (dR, y_glass, int(drop.sum()), time.time() - t0))
    for rr in report:
        log("  Slot %02d %-22s %6d 面  件长 %.1fmm  超出 %.1fmm" % (
            rr["slot"], rr["action"], rr["faces"], rr["part_size_mm"], rr["beyond_door_mm"]))


def cull_slot08_screen_text(obj, a):
    """全面清除前门彩屏平面上的残留旧中文立体浮雕文字子网格（覆盖 Slot 08 及前门各槽松散文字笔画），确保 100% 零重影。"""
    t0 = time.time()
    ids = get_slot_ids(obj)
    idx_of = {s: i for i, s in enumerate(ids) if s is not None}
    mm = float(obj.get("wm_mm", TARGET_HEIGHT / RAW_HEIGHT_MM))
    co, ls, lt, mi, lv = mesh_arrays(obj.data)
    ring_sid = a.door_slot if a.door_slot in idx_of else (15 if 15 in idx_of else a.decal_slot)
    glass_sid = a.decal_slot if a.decal_slot in idx_of else ring_sid
    if ring_sid not in idx_of:
        return
    rfv, _ = _face_loops(ls, lt, lv, np.nonzero(mi == idx_of[ring_sid])[0])
    rp = co[np.unique(rfv)]
    gp = None
    if glass_sid in idx_of:
        gfv, _ = _face_loops(ls, lt, lv, np.nonzero(mi == idx_of[glass_sid])[0])
        gp = co[np.unique(gfv)]
    dcx, dcz, dR = door_circle_xz(rp if gp is None else np.concatenate([rp, gp]))
    y_front = float((rp if gp is None else gp)[:, 1].min())
    cen = face_centroids(ls, lt, lv, co)
    r_all = np.hypot(cen[:, 0] - dcx, cen[:, 2] - dcz)
    q = 0.02 * mm

    def wkey(pts):
        w = np.round(pts / q).astype(np.int64)
        return (w[:, 0] * 73856093) ^ (w[:, 1] * 19349663) ^ (w[:, 2] * 83492791)

    drop = np.zeros(len(mi), bool)
    total_comps = 0
    diag = []
    # 扫描所有在前门彩屏窗口（r <= 88mm, y <= y_front + 18mm）内有面的材质槽
    for sidx, sid in enumerate(ids):
        if sid is None:
            continue
        sf = np.nonzero((mi == sidx) & (r_all <= 88.0 * mm) & (cen[:, 1] <= y_front + 18.0 * mm))[0]
        if not len(sf):
            continue
        # Slot 08（门内衬框）在彩屏中心圆 r <= 82mm, y <= y_front + 10mm 内不应有任何实体，整区清零
        if sid == 8:
            inner_s8 = sf[(r_all[sf] <= 82.0 * mm) & (cen[sf, 1] <= y_front + 10.0 * mm)]
            if len(inner_s8):
                drop[inner_s8] = True
                diag.append(f"Slot08_center:{len(inner_s8)}f")
        lfv, lown = _face_loops(ls, lt, lv, sf)
        lab, ok = _components(wkey(co[lfv]), lown, len(sf))
        c_drop = 0
        f_drop = 0
        for comp in np.unique(lab):
            cf = lab == comp
            cfv = lfv[cf[lown]]
            pts = co[cfv]
            pmn, pmx = pts.min(0), pts.max(0)
            span_mm = (pmx - pmn) / mm
            size_mm = float(span_mm.max())
            y_span_mm = float(span_mm[1])
            r_max_mm = float(np.hypot(pts[:, 0] - dcx, pts[:, 2] - dcz).max() / mm)
            # 对任意槽位（含 Slot 12 玻璃面上的独立浮雕字笔画、Slot 08/10/15/16 小件文字）：
            # 只要是独立松散块且尺寸 < 48mm（或位于 r<=84mm 且厚度 < 12mm 且尺寸 < 120mm），一律清除
            is_text_piece = (size_mm < 48.0) or (sid != 12 and r_max_mm <= 84.0 and y_span_mm < 12.0 and size_mm < 120.0)
            if is_text_piece:
                sel = sf[cf]
                new_d = sel[~drop[sel]]
                if len(new_d):
                    drop[new_d] = True
                    c_drop += 1
                    f_drop += len(new_d)
        if c_drop:
            total_comps += c_drop
            diag.append(f"Slot{sid:02d}:{c_drop}件/{f_drop}f")
    if drop.any():
        old = obj.data
        me = build_mesh_subset("WASHER_MESH", co, ls, lt, mi, lv, ~drop, list(old.materials))
        obj.data = me
        bpy.data.meshes.remove(old)
        me.name = "WASHER_MESH"
        log("彩屏浮雕重影全面清除：剔除 %d 个松散文字件 / 共 %d 面 [%s]（%.1fs）" % (
            total_comps, int(drop.sum()), ", ".join(diag), time.time() - t0))
    else:
        log("彩屏浮雕重影检查：前门彩屏区未检出多余浮雕字子网格（%.1fs）" % (time.time() - t0))


def cull_right_door_wire(obj, a):
    """清除前门右侧 3 点钟方向多出来的竖直细条/铁丝件（同时兼容独立松散件剔除与玻璃面凸起拍平）。"""
    t0 = time.time()
    ids = get_slot_ids(obj)
    idx_of = {s: i for i, s in enumerate(ids) if s is not None}
    mm = float(obj.get("wm_mm", TARGET_HEIGHT / RAW_HEIGHT_MM))
    co, ls, lt, mi, lv = mesh_arrays(obj.data)
    ring_sid = a.door_slot if a.door_slot in idx_of else (15 if 15 in idx_of else a.decal_slot)
    glass_sid = a.decal_slot if a.decal_slot in idx_of else ring_sid
    if ring_sid not in idx_of:
        return
    rfv, _ = _face_loops(ls, lt, lv, np.nonzero(mi == idx_of[ring_sid])[0])
    rp = co[np.unique(rfv)]
    gp = None
    if glass_sid in idx_of:
        gfv, _ = _face_loops(ls, lt, lv, np.nonzero(mi == idx_of[glass_sid])[0])
        gp = co[np.unique(gfv)]
    dcx, dcz, dR = door_circle_xz(rp if gp is None else np.concatenate([rp, gp]))
    y_front = float((rp if gp is None else gp)[:, 1].min())
    cen = face_centroids(ls, lt, lv, co)
    q = 0.02 * mm

    def wkey(pts):
        w = np.round(pts / q).astype(np.int64)
        return (w[:, 0] * 73856093) ^ (w[:, 1] * 19349663) ^ (w[:, 2] * 83492791)

    # Step A: 全槽扫描前门右侧 3 点钟区域，清除独立竖直铁丝/细条松散件
    dx = cen[:, 0] - dcx
    dz = np.abs(cen[:, 2] - dcz)
    in_right_band = (dx >= 78.0 * mm) & (dx <= dR + 12.0 * mm) & (dz <= 55.0 * mm) & (cen[:, 1] <= y_front + 22.0 * mm)
    drop = np.zeros(len(mi), bool)
    diag = []
    for sidx, sid in enumerate(ids):
        if sid is None:
            continue
        sf = np.nonzero((mi == sidx) & in_right_band)[0]
        if not len(sf):
            continue
        lfv, lown = _face_loops(ls, lt, lv, sf)
        lab, ok = _components(wkey(co[lfv]), lown, len(sf))
        c_drop, f_drop = 0, 0
        for comp in np.unique(lab):
            cf = lab == comp
            cfv = lfv[cf[lown]]
            pts = co[cfv]
            span_mm = (pts.max(0) - pts.min(0)) / mm
            x_span, y_span, z_span = float(span_mm[0]), float(span_mm[1]), float(span_mm[2])
            size_mm = float(span_mm.max())
            # 竖直细条/铁丝特征：X 方向很窄（<24mm），整体尺寸 <90mm（不影响门玻璃主圆盘 >220mm）
            if x_span < 24.0 and size_mm < 90.0:
                drop[sf[cf]] = True
                c_drop += 1
                f_drop += int(cf.sum())
        if c_drop:
            diag.append(f"Slot{sid:02d}:{c_drop}件/{f_drop}f")

    if drop.any():
        old = obj.data
        me = build_mesh_subset("WASHER_MESH", co, ls, lt, mi, lv, ~drop, list(old.materials))
        obj.data = me
        bpy.data.meshes.remove(old)
        me.name = "WASHER_MESH"
        log("右门边竖直铁丝清除(松散件)：剔除 %d 面 [%s]（%.1fs）" % (int(drop.sum()), ", ".join(diag), time.time() - t0))
        co, ls, lt, mi, lv = mesh_arrays(obj.data)

    # Step B: 若竖条是与 Slot 12 前门玻璃连体的局部前凸棱，则按同半径对称穹面基准 y_ref(r) 将凸起顶点拍平
    if glass_sid in idx_of:
        g_idx = idx_of[glass_sid]
        gf = np.nonzero(mi == g_idx)[0]
        if len(gf):
            gfv, _ = _face_loops(ls, lt, lv, gf)
            gvi = np.unique(gfv)
            gpts = co[gvi]
            gr = np.hypot(gpts[:, 0] - dcx, gpts[:, 2] - dcz)
            gdx = gpts[:, 0] - dcx
            gdz = np.abs(gpts[:, 2] - dcz)
            # 用非右侧 3 点钟区域的同半径玻璃顶点拟合光滑穹面 y_ref(r)
            ref_mask = ~((gdx >= 78.0 * mm) & (gdz <= 48.0 * mm))
            bar_mask = (gdx >= 80.0 * mm) & (gdx <= 118.0 * mm) & (gdz <= 44.0 * mm)
            if ref_mask.any() and bar_mask.any():
                r_ref = gr[ref_mask]
                y_ref = gpts[ref_mask, 1]
                bar_vi = gvi[bar_mask]
                bar_r = gr[bar_mask]
                bar_y = gpts[bar_mask, 1]
                new_y = bar_y.copy()
                flattened = 0
                for k_i in range(len(bar_vi)):
                    rr = bar_r[k_i]
                    near = np.abs(r_ref - rr) <= 1.2 * mm
                    if near.sum() >= 8:
                        ymed = float(np.median(y_ref[near]))
                        # 仅拍平向前（-Y 方向）异常凸出超过 0.45mm 的棱线顶点
                        if bar_y[k_i] < ymed - 0.45 * mm:
                            new_y[k_i] = ymed
                            flattened += 1
                if flattened > 0:
                    co_flat = co.copy()
                    co_flat[bar_vi, 1] = new_y
                    obj.data.vertices.foreach_set("co", co_flat.ravel())
                    obj.data.update()
                    log("右门边竖直铁丝清除(玻璃连体凸棱拍平)：平滑 %d 个前凸顶点（%.1fs）" % (flattened, time.time() - t0))
                elif not drop.any():
                    log("右门边竖直铁丝检查：未检出前凸顶点（%.1fs）" % (time.time() - t0))


def smooth_mesh(obj, angle_deg):
    me = obj.data
    try:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(angle_deg))
    except (AttributeError, TypeError):
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle_deg))
        except (AttributeError, RuntimeError, TypeError):
            bpy.ops.object.shade_smooth()


def is_clean_model(a):
    if a.clean_upright == "on":
        return True
    if a.clean_upright == "off":
        return False
    return "clean_upright" in os.path.basename(a.obj).lower()


def resolve_cache(a, out, clean):
    if a.cache == "off":
        return None
    if a.cache != "auto":
        return a.cache
    cdir = os.path.join(out, "cache")
    if a.obj and os.path.isfile(a.obj):
        stt = os.stat(a.obj)
        key = json.dumps([os.path.basename(a.obj), stt.st_size, clean, a.up, a.smooth_angle, a.cull, a.clean,
                          a.merge_dist, a.front_rot, a.front_slot, a.door_slot, a.decal_slot, a.feet_slot,
                          RAW_TO_BLENDER, a.clip_cull, a.clip_slots, a.clip_eps, a.hide_slots, CACHE_VERSION])
        return os.path.join(cdir, "washer09_prepared_%s.blend" % hashlib.sha1(key.encode()).hexdigest()[:10])
    if os.path.isdir(cdir):
        c = sorted((os.path.join(cdir, f) for f in os.listdir(cdir)
                    if f.startswith("washer09_") and f.endswith(".blend") and not f.endswith(".tmp.blend")),
                   key=os.path.getmtime)
        if c:
            return c[-1]
    return None


def load_washer(ctx):
    a = ctx.args
    clean = is_clean_model(a)
    cpath = resolve_cache(a, ctx.out, clean)
    if cpath and os.path.isfile(cpath):
        t0 = time.time()
        with bpy.data.libraries.load(cpath, link=False) as (src, dst):
            dst.objects = [n for n in src.objects if n == "WASHER"] or list(src.objects)[:1]
        obj = dst.objects[0]
        ctx.scene.collection.objects.link(obj)
        log("读取网格缓存 %s（%.1fs）" % (cpath, time.time() - t0))
        if obj.get("wm_cache_version") != CACHE_VERSION:
            raise SystemExit("缓存 %s 版本不符，请加 --cache off 或删除缓存后重试" % cpath)
    else:
        if not a.obj or not os.path.isfile(a.obj):
            raise SystemExit("找不到 OBJ（--obj）且无可用缓存")
        if clean:
            log("模型：已烘焙直立纯净版（--clean-upright）")
            obj = import_obj(a.obj, "Z")
            get_slot_ids(obj)
            normalize_clean(obj, slot_stats(obj), a)
            if a.clip_cull == "auto":
                cull_exposed_parts(obj, a)
            hide_spec = a.hide_slots if a.hide_slots is not None else HIDE_SLOTS_RAW
        else:
            log("模型：原始 CAD（v5 自动正立校准 + 卡簧剔除）")
            obj = import_obj(a.obj, a.up)
            get_slot_ids(obj)
            if a.clean:
                bmesh_clean(obj, a.merge_dist)
            normalize(obj, slot_stats(obj), a)
            if a.clip_cull == "auto":
                cull_exposed_parts(obj, a)
            hide_spec = a.hide_slots if a.hide_slots is not None else HIDE_SLOTS_RAW
        drop = DEEP_INTERNAL[:] if a.cull == "deep" else [int(x) for x in a.cull.split(",") if x.strip()]
        hide = [int(x) for x in hide_spec.split(",") if x.strip()]
        if hide:
            log("隐藏外露卡簧/扣件整槽：%s（%s）" % (hide, "；".join(SLOT_NOTES.get(s, "?") for s in hide)))
        drop += hide
        if drop:
            cull_slots(obj, sorted(set(drop)))
        cull_slot08_screen_text(obj, a)
        cull_right_door_wire(obj, a)
        smooth_mesh(obj, a.smooth_angle)
        obj["wm_cache_version"] = CACHE_VERSION
        obj["wm_clean"] = bool(clean)
        if cpath:
            os.makedirs(os.path.dirname(cpath), exist_ok=True)
            tmp = cpath + ".tmp.blend"
            bpy.data.libraries.write(tmp, {obj}, fake_user=True, compress=False)
            os.replace(tmp, cpath)
            log("网格缓存已写入 %s" % cpath)
    obj.location = (0, 0, 0)
    obj.rotation_euler = (0, 0, 0)
    stats = slot_stats(obj)
    log("当前网格：%d 面 / %d 顶点 / %d 材质槽 / 识别槽号 %d 个" % (
        stats["_all"]["faces"], stats["_all"]["verts"], len(obj.material_slots), len(stats) - 1))
    return obj, stats

# =============================================================================
# 6. 节点 & 材质（沿用 v5 节点工具与机身 / 预设材质）
# =============================================================================
def _sock(node, name):
    for n in [name] + ALIASES.get(name, []):
        s = node.inputs.get(n)
        if s is not None:
            return s
    return None


def setin(node, name, val):
    s = _sock(node, name)
    if s is None:
        return False
    if s.type == "RGBA" and isinstance(val, (tuple, list)) and len(val) == 3:
        val = (val[0], val[1], val[2], 1.0)
    try:
        s.default_value = val
        return True
    except (TypeError, ValueError):
        return False


def N(nt, typ, x=0, y=0, **props):
    n = nt.nodes.new(typ)
    n.location = (x, y)
    for k, v in props.items():
        sset(n, k, v)
    return n


def feed(nt, sock, v):
    if hasattr(v, "is_output"):
        nt.links.new(v, sock)
    else:
        sock.default_value = v


def math_node(nt, op, a, b=None, c=None, x=0, y=0):
    n = N(nt, "ShaderNodeMath", x, y, operation=op)
    feed(nt, n.inputs[0], a)
    if b is not None:
        feed(nt, n.inputs[1], b)
    if c is not None:
        feed(nt, n.inputs[2], c)
    return n.outputs[0]


def map_range(nt, v, fmin, fmax, tmin=0.0, tmax=1.0, x=0, y=0, interp="SMOOTHSTEP"):
    n = N(nt, "ShaderNodeMapRange", x, y, interpolation_type=interp, clamp=True)
    feed(nt, n.inputs["Value"], v)
    n.inputs["From Min"].default_value = fmin
    n.inputs["From Max"].default_value = fmax
    n.inputs["To Min"].default_value = tmin
    n.inputs["To Max"].default_value = tmax
    return n.outputs["Result"]


def value_node(nt, label, val, x=0, y=0):
    n = N(nt, "ShaderNodeValue", x, y)
    n.label = label
    n.outputs[0].default_value = val
    return n.outputs[0]


def new_mat(name):
    old = bpy.data.materials.get(name)
    if old is not None:
        bpy.data.materials.remove(old)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = N(nt, "ShaderNodeOutputMaterial", 900, 0)
    return m, nt, out


def principled(nt, params, x=0, y=0):
    b = N(nt, "ShaderNodeBsdfPrincipled", x, y)
    for k, v in params.items():
        setin(b, k, v)
    return b


def noise_bump(nt, coord, scale, strength, dist, x=-500, y=-300, stretch=None):
    src = coord
    if stretch is not None:
        mp = N(nt, "ShaderNodeMapping", x - 400, y)
        nt.links.new(coord, mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = stretch
        src = mp.outputs["Vector"]
    nz = N(nt, "ShaderNodeTexNoise", x - 200, y)
    nt.links.new(src, nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 2.0
    bp = N(nt, "ShaderNodeBump", x, y)
    bp.inputs["Strength"].default_value = strength
    bp.inputs["Distance"].default_value = dist
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    return bp.outputs["Normal"]


def preset_bsdf(nt, spec, tc, x=300, y=0):
    """按 v5 预设生成 Principled（含 bump / 圆周拉丝 / 径向切线各向异性）。"""
    b = principled(nt, spec["p"], x, y)
    if spec.get("bump"):
        sc, stg, ds = spec["bump"]
        nt.links.new(noise_bump(nt, tc.outputs["Object"], sc, stg, ds, x - 800, y - 300), _sock(b, "Normal"))
    if spec.get("brushed"):
        sxy, sz, stg, ds = spec["brushed"]
        nt.links.new(noise_bump(nt, tc.outputs["Object"], 1.0, stg, ds, x - 800, y - 300, stretch=(sxy, sz, sxy)),
                     _sock(b, "Normal"))
    if spec.get("tangent"):
        tg = N(nt, "ShaderNodeTangent", x - 400, y - 500, direction_type="RADIAL", axis="Y")
        if _sock(b, "Tangent") is not None:
            nt.links.new(tg.outputs["Tangent"], _sock(b, "Tangent"))
    return b


def mat_preset(name, spec):
    m, nt, out = new_mat("WM_" + name)
    tc = N(nt, "ShaderNodeTexCoord", -1300, 0)
    b = preset_bsdf(nt, spec, tc)
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    return m


def body_bsdf(nt, variant, tc, x=200, y=300):
    spec = BODY_VARIANTS[variant]
    paint = principled(nt, spec["paint"], x, y)
    if spec.get("flake"):
        fs, fst, fd = spec["flake"]
        nt.links.new(noise_bump(nt, tc.outputs["Object"], fs, fst, fd, x - 500, y - 200), _sock(paint, "Normal"))
        cn = _sock(paint, "Coat Normal")
        if cn is not None:
            nt.links.new(noise_bump(nt, tc.outputs["Object"], 260.0, 0.25, 0.0003, x - 500, y - 550), cn)
    return paint


def mat_body(variant):
    """v5 机身漆（skirt_ratio = 0.0 分支）：整机通体银灰 / 珠光白 + 金属微粒 Bump + 清漆橘皮。"""
    m, nt, out = new_mat("WM_Body_" + variant)
    tc = N(nt, "ShaderNodeTexCoord", -1600, 200)
    paint = body_bsdf(nt, variant, tc)
    nt.links.new(paint.outputs["BSDF"], out.inputs["Surface"])
    return m


def np_to_image(name, arr_topdown, save_path=None):
    """自上而下行序的 HxWx3/4 sRGB 数组 → Blender 图像（自动翻转为自下而上）。"""
    h, w = arr_topdown.shape[:2]
    if arr_topdown.shape[2] == 3:
        arr = np.concatenate([arr_topdown, np.ones((h, w, 1), np.float32)], -1)
    else:
        arr = arr_topdown
    old = bpy.data.images.get(name)
    if old is not None:
        bpy.data.images.remove(old)
    img = bpy.data.images.new(name, w, h, alpha=True, float_buffer=False)
    sset(img.colorspace_settings, "name", "sRGB")
    img.pixels.foreach_set(np.ascontiguousarray(arr[::-1], np.float32).ravel())
    if save_path:
        os.makedirs(os.path.dirname(save_path), exist_ok=True)
        img.filepath_raw = save_path
        img.file_format = "PNG"
        img.save()
    try:
        img.pack()
    except RuntimeError:
        pass
    return img

# =============================================================================
# 7. 几何分析：门圆 / 桶轴 / 产品坐标系 / 铰链 / UV-C
# =============================================================================
def door_disc(ctx):
    """v5 前门圆：门外圈槽 ∪ 门玻璃槽顶点扇区中位数圆拟合；门玻璃面 y = 门圆内最前点。"""
    a = ctx.args
    st = ctx.stats.get(a.door_slot) or ctx.stats.get(a.decal_slot) or ctx.stats["_all"]
    mn, mx = Vector(st["min"]), Vector(st["max"])
    fallback = (Vector(((mn.x + mx.x) * 0.5, mn.y, (mn.z + mx.z) * 0.5)), min(mx.x - mn.x, mx.z - mn.z), mn.y)
    co, ls, lt, mi, lv = mesh_arrays(ctx.obj.data)

    def verts_of(sid):
        idx = [i for i, s in enumerate(ctx.slot_ids) if s == sid]
        if not idx:
            return None
        fv, _ = _face_loops(ls, lt, lv, np.nonzero(np.isin(mi, idx))[0])
        return co[np.unique(fv)] if len(fv) else None

    rp, gp = verts_of(a.door_slot), verts_of(a.decal_slot)
    pts = [p for p in (rp, gp) if p is not None and len(p)]
    if not pts or sum(len(p) for p in pts) < 32:
        return fallback
    allp = np.concatenate(pts)
    cx, cz, R = door_circle_xz(allp)
    yf = float(allp[:, 1].min())
    if gp is not None:
        gin = np.hypot(gp[:, 0] - cx, gp[:, 2] - cz) < R - 2.0 * ctx.mm
        if gin.any():
            yf = float(gp[gin, 1].min())
    return Vector((cx, yf, cz)), 2.0 * R, yf


def analyze(ctx):
    dc, dsize, yf = door_disc(ctx)
    drum = ctx.stats.get(17)
    if drum:
        dmn, dmx = Vector(drum["min"]), Vector(drum["max"])
        cx, cz = (dmn.x + dmx.x) * 0.5, (dmn.z + dmx.z) * 0.5
        R = 0.5 * min(dmx.x - dmn.x, dmx.z - dmn.z)
        y0, y1 = dmn.y, dmx.y
    else:
        log("[warn] 未找到 Slot 17 内桶，按门圆估算桶轴")
        cx, cz, R = dc.x, dc.z, DRUM_WALL_MM[1] * ctx.mm
        y0, y1 = yf + 0.05, yf + 0.25
    mm = ctx.mm
    axis_c = Vector((cx, yf + DOOR_FRONT_MM * mm, cz))

    def P(p):
        return axis_c + Vector((p[0], -p[2], p[1] - AXIS_Y_MM)) * mm

    def Pd(d):
        return Vector((d[0], -d[2], d[1])).normalized()

    d0 = Vector(UVC_DIR).normalized()
    tilt = math.radians(UVC_TILT_DEG)
    uv_dir_prod = (d0.x * math.cos(tilt), d0.y * math.cos(tilt), math.sin(tilt))
    g = dict(door_c=Vector((dc.x, yf, dc.z)), door_size=dsize, door_R=0.5 * dsize, y_front=yf,
             drum_c=Vector((cx, 0.5 * (y0 + y1), cz)), drum_R=R, y_mouth=y0, y_back=y1,
             axis_c=axis_c, P=P, Pd=Pd, hinge=P(HINGE_MM), uv_pos=P(UVC_MM), uv_dir=Pd(uv_dir_prod),
             bb_min=Vector(ctx.stats["_all"]["min"]), bb_max=Vector(ctx.stats["_all"]["max"]))
    ctx.geo = g
    off = math.hypot(dc.x - cx, dc.z - cz) / mm
    log("几何：门圆心 (%.4f, %.4f, %.4f) Ø%.1fmm｜桶轴 (%.4f, %.4f) R=%.1fmm 深 %.1fmm｜门心-桶轴偏差 %.1f CAD mm"
        % (dc.x, yf, dc.z, dsize / mm, cx, cz, R / mm, (y1 - y0) / mm, off))
    log("      铰链销轴 %s｜UV-C 出光点 %s 方向 %s" % (tuple(round(v, 4) for v in g["hinge"]),
                                             tuple(round(v, 4) for v in g["uv_pos"]),
                                             tuple(round(v, 3) for v in g["uv_dir"])))
    if not ctx.obj.get("wm_clean"):
        flat = [float(v) for v in ctx.obj["wm_norm_matrix"]]
        M = Matrix([flat[i * 4:(i + 1) * 4] for i in range(4)])
        AC = (axis_conversion(from_forward="-Z", from_up="Y", to_forward="Y", to_up="Z").to_4x4()
              if ctx.obj.get("wm_up", "Y") == "Y" else Matrix.Identity(4))
        raw_h = M @ AC @ Vector((HINGE_MM[1] - AXIS_Y_MM, HINGE_MM[2], HINGE_MM[0]))
        log("      铰链 CAD 直算 %s（与几何推算差 %.2f mm）" % (tuple(round(v, 4) for v in raw_h),
                                                      (raw_h - g["hinge"]).length / mm))
    return g

# =============================================================================
# 8. 机体拆分：机身 / 门体（铰链枢轴）/ 内桶（桶轴枢轴）/ 门内壳补平 / 提升筋
# =============================================================================
def face_centroids(ls, lt, lv, co):
    nf = len(ls)
    fv, owner = _face_loops(ls, lt, lv, np.arange(nf))
    cen = np.empty((nf, 3), np.float64)
    for k in range(3):
        cen[:, k] = np.bincount(owner, weights=co[fv, k].astype(np.float64), minlength=nf) / np.maximum(lt, 1)
    return cen


def make_empty(name, loc, coll, parent=None):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "PLAIN_AXES"
    e.empty_display_size = 0.03
    e.location = loc
    coll.objects.link(e)
    if parent is not None:
        e.parent = parent
    return e


def parent_keep(child, parent, pivot_world):
    child.parent = parent
    child.matrix_parent_inverse = Matrix.Translation(-Vector(pivot_world))


def split_machine(ctx):
    a, g, obj = ctx.args, ctx.geo, ctx.obj
    t0 = time.time()
    mm = ctx.mm
    co, ls, lt, mi, lv = mesh_arrays(obj.data)
    cen = face_centroids(ls, lt, lv, co)
    ids = ctx.slot_ids
    door_sids = {int(x) for x in a.door_slots.split(",") if x.strip()}
    drum_sids = {int(x) for x in a.drum_slots.split(",") if x.strip()}
    door_idx = [i for i, s in enumerate(ids) if s in door_sids]
    drum_idx = [i for i, s in enumerate(ids) if s in drum_sids]
    dc = g["door_c"]
    r_door = np.hypot(cen[:, 0] - dc.x, cen[:, 2] - dc.z)
    # 纯门体槽（12 前玻璃 / 15 门内壳穹面至 raw Y=159.45mm / 10 门内骨架）：放宽至 y_mouth + 5mm，确保门内壳后穹面与4耳完整随门摆开
    # 混合槽（8 门内衬与橡胶门封 / 16 门内导光环）：仅前 25mm 归门体，橡胶门封 g35 留在机身
    pure_door_idx = [i for i, s in enumerate(ids) if s in (door_sids - {8, 16})]
    front_door_idx = [i for i, s in enumerate(ids) if s in ({8, 16} & (door_sids | {16}))]
    y_lim_pure = g["y_mouth"] + 5.0 * mm
    y_lim_front = g["y_front"] + 25.0 * mm
    door_mask = (
        (np.isin(mi, pure_door_idx) & (r_door <= g["door_R"] + 4.0 * mm) & (cen[:, 1] <= y_lim_pure)) |
        (np.isin(mi, front_door_idx) & (r_door <= g["door_R"] + 4.0 * mm) & (cen[:, 1] <= y_lim_front))
    )
    dcen = g["drum_c"]
    r_drum = np.hypot(cen[:, 0] - dcen.x, cen[:, 2] - dcen.z)
    drum_mask = (np.isin(mi, drum_idx) & (r_drum <= g["drum_R"] + 3.0 * mm) &
                 (cen[:, 1] >= g["y_mouth"] - 3.0 * mm) & (cen[:, 1] <= g["y_back"] + 3.0 * mm) & ~door_mask)
    mats = list(obj.data.materials)
    coll = bpy.data.collections.new("WM_MACHINE")
    ctx.scene.collection.children.link(coll)
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    coll.objects.link(obj)
    root = make_empty("WM_ROOT", (0, 0, 0), coll)
    door_pv = make_empty("WM_DOOR_PIVOT", g["hinge"], coll, root)
    drum_pv = make_empty("WM_DRUM_PIVOT", dcen, coll, root)
    parts = dict(root=root, body=obj, door_pivot=door_pv, drum_pivot=drum_pv, coll=coll, extras=[])
    for key, mask, pv, pivot in (("door", door_mask, door_pv, g["hinge"]), ("drum", drum_mask, drum_pv, dcen)):
        if not mask.any():
            log("[warn] %s 拆分为空（检查 --%s-slots），该部件不做动画" % (key, key))
            parts[key] = None
            continue
        me = build_mesh_subset("WM_%s_MESH" % key.upper(), co, ls, lt, mi, lv, mask, mats)
        ob = bpy.data.objects.new("WM_" + key.upper(), me)
        coll.objects.link(ob)
        parent_keep(ob, pv, pivot)
        smooth_mesh(ob, a.smooth_angle)
        ob["wm_slot_ids"] = obj["wm_slot_ids"]
        parts[key] = ob
    # 剔除门内壳原蓝光孔位残留的旧蓝光模块 g48（Slot 2，raw Y=154.1–170.5mm，已改移至盛水筒上方风机旁）
    uv_old_idx = [i for i, s in enumerate(ids) if s == 2]
    uv_old_mask = (np.isin(mi, uv_old_idx) & (r_door <= 55.0 * mm) & (cen[:, 1] <= g["y_mouth"] + 12.0 * mm)) if uv_old_idx else np.zeros(len(mi), bool)
    if uv_old_mask.any():
        log("剔除门内原位旧蓝光模块 g48（Slot 2）：%d 面（已改移至盛水筒上方风机旁）" % int(uv_old_mask.sum()))
    keep = ~(door_mask | drum_mask | uv_old_mask)
    old = obj.data
    me = build_mesh_subset("WASHER_MESH", co, ls, lt, mi, lv, keep, mats)
    obj.data = me
    bpy.data.meshes.remove(old)
    me.name = "WASHER_MESH"
    smooth_mesh(obj, a.smooth_angle)
    obj.parent = root
    ctx.machine = parts
    log("机体拆分：门体 %d 面｜内桶 %d 面｜机身 %d 面（%.1fs）" % (
        int(door_mask.sum()), int(drum_mask.sum()), int(keep.sum()), time.time() - t0))
    bpy.context.view_layer.update()
    patch_door_hole(ctx)
    add_hinge_trim_cover(ctx)
    add_lifters(ctx)
    return parts


def patch_door_hole(ctx):
    """门内壳原孔位（门心上方 30 mm，R4.75）：从桶内向门方向射线检测；若孔存在则以命中面同材质圆片补平。"""
    door = ctx.machine.get("door")
    if door is None:
        return
    g, mm = ctx.geo, ctx.mm
    dg = bpy.context.evaluated_depsgraph_get()
    tree = BVHTree.FromObject(door, dg)
    hc = Vector((g["door_c"].x, g["drum_c"].y, g["door_c"].z + DOOR_HOLE_MM["up"] * mm))
    d = Vector((0.0, -1.0, 0.0))
    ring = []
    for k in range(10):
        ang = 2 * math.pi * k / 10
        o = hc + Vector((math.cos(ang), 0.0, math.sin(ang))) * (DOOR_HOLE_MM["r"] + 3.0) * mm
        hit = tree.ray_cast(o, d, 1.0)
        if hit[0] is not None:
            ring.append(hit)
    if len(ring) < 6:
        log("门内壳补平：孔位环带命中不足（%d/10），跳过" % len(ring))
        return
    y_ring = float(np.median([h[0].y for h in ring]))
    hit_c = tree.ray_cast(hc, d, 1.0)
    depth = (y_ring - hit_c[0].y) / mm if hit_c[0] is not None else 999.0
    if depth < 1.2:
        log("门内壳补平：孔位处为连续穹面（深度差 %.2f mm）→ 已是平整内壳，无需补片" % depth)
        return
    nrm = Vector((0, 0, 0))
    for h in ring:
        nrm += h[1]
    nrm = nrm.normalized() if nrm.length > 1e-6 else Vector((0, 1, 0))
    if nrm.y < 0:
        nrm = -nrm
    mat_index = door.data.polygons[min(int(ring[0][2]), len(door.data.polygons) - 1)].material_index
    center = Vector((hc.x, y_ring, hc.z)) + nrm * 0.25 * mm
    rad = (DOOR_HOLE_MM["r"] + 1.6) * mm
    q = nrm.to_track_quat("Z", "Y")
    nseg = 32
    verts = [tuple(center)] + [tuple(center + q @ Vector((math.cos(2 * math.pi * i / nseg) * rad,
                                                           math.sin(2 * math.pi * i / nseg) * rad, 0.0)))
                               for i in range(nseg)]
    faces = [(0, 1 + i, 1 + (i + 1) % nseg) for i in range(nseg)]
    me = bpy.data.meshes.new("WM_DOOR_PATCH_MESH")
    me.from_pydata(verts, [], faces)
    for m in door.data.materials:
        me.materials.append(m)
    me.polygons.foreach_set("material_index", [mat_index] * len(faces))
    me.update()
    me.shade_smooth()
    ob = bpy.data.objects.new("WM_DOOR_PATCH", me)
    ctx.machine["coll"].objects.link(ob)
    parent_keep(ob, ctx.machine["door_pivot"], ctx.geo["hinge"])
    ob["wm_slot_ids"] = door["wm_slot_ids"]
    ctx.machine["extras"].append(ob)
    log("门内壳补平：检测到 R%.2fmm 原孔位（深度差 %.1f mm）→ 同材质圆片补平，穹面平整无孔" % (DOOR_HOLE_MM["r"], depth))


def add_hinge_trim_cover(ctx):
    """前左 3/4 视角左侧门框铰链豁口平滑饰盖：程序化生成贴合门外圈弧度的深灰同材质平滑饰盖，完全遮盖 3 个螺孔与矩形豁口。"""
    door = ctx.machine.get("door")
    if door is None:
        return
    g, mm = ctx.geo, ctx.mm
    dc = g["door_c"]
    dR = g["door_R"]
    yf = g["y_front"]
    # 仅沿左侧门框外圆柱侧壁（y >= yf + 16mm，166°–194°）构造贴合外圈弧度的薄壳饰盖，绝不向前侵入前门黑玻璃正面
    n_arc = 28
    ang0 = math.radians(158.0)
    ang1 = math.radians(202.0)
    r_in = dR - 1.5 * mm
    r_out = dR + 0.8 * mm
    y_f0 = yf + 10.0 * mm
    y_f1 = yf + 12.0 * mm
    y_b0 = yf + 35.5 * mm
    y_b1 = yf + 38.0 * mm
    # 截面轮廓（6点闭合带倒角弧面，贴合门框外圆弧，无穿模无明显接缝）
    profile = [
        (r_in, y_f1),
        (r_out - 0.8 * mm, y_f0),
        (r_out, y_f1),
        (r_out, y_b0),
        (r_out - 0.8 * mm, y_b1),
        (r_in, y_b0),
    ]
    n_prof = len(profile)
    verts = []
    for ia in range(n_arc + 1):
        u = ia / n_arc
        ang = ang0 + (ang1 - ang0) * u
        ca, sa = math.cos(ang), math.sin(ang)
        # 两端微收 0.4mm，使饰盖平滑融入左侧门框外圈
        taper = math.sin(math.pi * u)
        r_bias = -0.4 * mm * (1.0 - taper)
        for rp_r, rp_y in profile:
            rr = rp_r + (r_bias if rp_r > (r_in + r_out) * 0.5 else 0.0)
            verts.append((dc.x + rr * ca, rp_y, dc.z + rr * sa))
    faces = []
    for ia in range(n_arc):
        b0 = ia * n_prof
        b1 = (ia + 1) * n_prof
        for ip in range(n_prof):
            ipn = (ip + 1) % n_prof
            faces.append((b0 + ip, b1 + ip, b1 + ipn, b0 + ipn))
    # 首尾封口
    faces.append(tuple(range(n_prof - 1, -1, -1)))
    last_b = n_arc * n_prof
    faces.append(tuple(range(last_b, last_b + n_prof)))
    me = bpy.data.meshes.new("WM_HINGE_TRIM_CAP_MESH")
    me.from_pydata(verts, [], faces)
    me.materials.append(ctx.mats["dark_satin"] if hasattr(ctx, "mats") and "dark_satin" in ctx.mats else door.data.materials[0])
    me.update()
    me.shade_smooth()
    ob = bpy.data.objects.new("WM_HINGE_TRIM_CAP", me)
    ctx.machine["coll"].objects.link(ob)
    parent_keep(ob, ctx.machine["door_pivot"], ctx.geo["hinge"])
    ob["wm_fixed_mat"] = "dark_satin"
    ctx.machine["extras"].append(ob)
    log("左侧门框铰链豁口饰盖：已生成贴合外圈弧度的深灰平滑饰盖（154°–206°，%d 面）" % len(faces))


def lifter_vertex_count(ctx):
    drum = ctx.machine.get("drum")
    if drum is None:
        return 0
    g, mm = ctx.geo, ctx.mm
    co = np.empty(len(drum.data.vertices) * 3, np.float32)
    drum.data.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    dx, dz = co[:, 0] - g["drum_c"].x, co[:, 2] - g["drum_c"].z
    r = np.hypot(dx, dz) / mm
    ang = np.degrees(np.arctan2(dz, dx))
    win = np.zeros(len(co), bool)
    for c in LIFTER_ANGLES:
        win |= np.abs((ang - c + 180.0) % 360.0 - 180.0) < ctx.args.lifter_halfwidth
    yok = (co[:, 1] > g["y_mouth"] + 3 * mm) & (co[:, 1] < g["y_back"] - 6 * mm)
    return int((win & yok & (r > LIFTER_R_MM[0]) & (r < DRUM_WALL_MM[0] - 0.5)).sum())


def add_lifters(ctx):
    mode = ctx.args.lifters
    ctx.lifter_mask = mode in ("auto", "mask")
    if mode == "off" or ctx.machine.get("drum") is None:
        ctx.lifter_mask = False
        return
    n = lifter_vertex_count(ctx)
    need_proc = mode == "procedural" or (mode == "auto" and n < 150)
    log("提升筋：CAD 几何顶点 %d（径向 %.1f–%.1f mm，90°/210°/330° 窗口）→ %s" % (
        n, LIFTER_R_MM[0], DRUM_WALL_MM[0], "程序化补筋 + 同色遮罩" if need_proc else "CAD 几何着机身同色"))
    if not need_proc:
        return
    g, mm = ctx.geo, ctx.mm
    c = g["drum_c"]
    ya, yb = g["y_mouth"] + 4 * mm, g["y_back"] - 7 * mm
    prof = [(95.2, -14.0), (88.0, -9.0), (81.5, -5.5), (80.2, 0.0), (81.5, 5.5), (88.0, 9.0), (95.2, 14.0)]
    verts, faces = [], []
    for ang in LIFTER_ANGLES:
        th = math.radians(ang)
        er, et = (math.cos(th), math.sin(th)), (-math.sin(th), math.cos(th))
        base = len(verts)
        for y in (ya, yb):
            for r, t in prof:
                verts.append((c.x + (r * er[0] + t * et[0]) * mm, y, c.z + (r * er[1] + t * et[1]) * mm))
        k = len(prof)
        for i in range(k - 1):
            faces.append((base + i, base + i + 1, base + k + i + 1, base + k + i))
        faces.append(tuple(base + i for i in range(k)))
        faces.append(tuple(base + k + i for i in reversed(range(k))))
    me = bpy.data.meshes.new("WM_LIFTERS_MESH")
    me.from_pydata(verts, [], faces)
    me.update()
    fix_normals(me)
    me.materials.append(ctx.mats["body_grey"])
    me.shade_smooth()
    try:
        me.set_sharp_from_angle(angle=math.radians(40.0))
    except (AttributeError, TypeError):
        pass
    ob = bpy.data.objects.new("WM_LIFTERS", me)
    ob["wm_body_obj"] = True
    ctx.machine["coll"].objects.link(ob)
    parent_keep(ob, ctx.machine["drum_pivot"], c)
    ctx.machine["extras"].append(ob)

# =============================================================================
# 9. 材质库：机身双色 / v5 预设 / 15cm 彩屏门玻璃 / 内桶提升筋同色遮罩
# =============================================================================
def mat_led_glass(ctx, first_image):
    a, g = ctx.args, ctx.geo
    size = a.led_diameter if a.led_diameter > 0 else g["door_size"]
    try:
        ox, oz = [float(v) for v in a.led_offset.split(",")]
    except ValueError:
        ox, oz = 0.0, 0.0
    c = g["door_c"] + Vector((ox, 0.0, oz)) * ctx.mm
    ctx.led_disc = dict(center=Vector((c.x, g["y_front"], c.z)), size=size)
    m, nt, out = new_mat("WM_led_glass")
    sset(m.cycles, "emission_sampling", "NONE")
    glass = principled(nt, LED_GLASS_OPAQUE, 200, 300)
    tc = N(nt, "ShaderNodeTexCoord", -1600, 0)
    if a.led_map == "uv":
        vec = tc.outputs["UV"]
    else:
        sxyz = N(nt, "ShaderNodeSeparateXYZ", -1450, 100)
        nt.links.new(tc.outputs["Object"], sxyz.inputs[0])
        cxz = N(nt, "ShaderNodeCombineXYZ", -1300, 100)
        nt.links.new(sxyz.outputs["X"], cxz.inputs["X"])
        nt.links.new(sxyz.outputs["Z"], cxz.inputs["Y"])
        mp = N(nt, "ShaderNodeMapping", -1150, 0, vector_type="POINT")
        nt.links.new(cxz.outputs["Vector"], mp.inputs["Vector"])
        mp.inputs["Scale"].default_value = (1.0 / size, 1.0 / size, 1.0)
        mp.inputs["Location"].default_value = (0.5 - c.x / size, 0.5 - c.z / size, 0.0)
        vec = mp.outputs["Vector"]
    it = N(nt, "ShaderNodeTexImage", -850, 100, extension="CLIP", interpolation="Cubic")
    it.image = first_image
    nt.links.new(vec, it.inputs["Vector"])
    em = N(nt, "ShaderNodeEmission", 200, -200)
    nt.links.new(it.outputs["Color"], em.inputs["Color"])
    sepn = N(nt, "ShaderNodeSeparateXYZ", -900, -600)
    nt.links.new(tc.outputs["Normal"], sepn.inputs[0])
    front = map_range(nt, sepn.outputs["Y"], -0.85, -0.55, 1.0, 0.0, x=-650, y=-600)
    gain = value_node(nt, "LED_Gain", a.led_gain, -650, -800)
    nt.links.new(math_node(nt, "MULTIPLY", front, gain, x=-400, y=-650), em.inputs["Strength"])
    add = N(nt, "ShaderNodeAddShader", 700, 0)
    nt.links.new(glass.outputs["BSDF"], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    ctx.led = dict(mat=m, bsdf=glass, gain=gain, tex=it)
    log("15cm 彩屏：%s，物理外径 %.3f m（门玻璃 Ø%.3f m），映射 %s" % (
        ctx.ledpanel.source, size, g["door_size"], a.led_map))
    return m


def reset_led(ctx):
    led = ctx.led
    if led["mat"].node_tree.animation_data:
        led["mat"].node_tree.animation_data_clear()
    for k, v in LED_GLASS_OPAQUE.items():
        setin(led["bsdf"], k, v)
    led["gain"].default_value = ctx.args.led_gain


def mat_drumlift(ctx, preset, variant):
    """内桶部件材质：原 v5 预设（不锈钢拉丝等）+ 三条提升筋（90/210/330°，r 79.9–93.6 mm，桶口与桶底之间）
    物体空间遮罩着机身同色漆（银灰款 = 银灰筋 / 珠光白款 = 纯白筋）。"""
    g, mm = ctx.geo, ctx.mm
    m, nt, out = new_mat("WM_drum_%s_%s" % (preset, variant))
    tc = N(nt, "ShaderNodeTexCoord", -2200, 0)
    base = preset_bsdf(nt, PRESETS[preset], tc, 300, 400)
    paint = body_bsdf(nt, variant, tc, 300, -300)
    sep = N(nt, "ShaderNodeSeparateXYZ", -2000, 0)
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    dx = math_node(nt, "SUBTRACT", sep.outputs["X"], g["drum_c"].x, x=-1800, y=100)
    dz = math_node(nt, "SUBTRACT", sep.outputs["Z"], g["drum_c"].z, x=-1800, y=-100)
    r = math_node(nt, "SQRT", math_node(nt, "ADD", math_node(nt, "MULTIPLY", dx, dx, x=-1650, y=100),
                                        math_node(nt, "MULTIPLY", dz, dz, x=-1650, y=-100), x=-1500, y=0), x=-1350, y=0)
    ang = math_node(nt, "ARCTAN2", dz, dx, x=-1650, y=-300)
    hw = math.radians(ctx.args.lifter_halfwidth)
    win = None
    for i, cdeg in enumerate(LIFTER_ANGLES):
        d = math_node(nt, "SUBTRACT", ang, math.radians(cdeg), x=-1450, y=-300 - 150 * i)
        wd = math_node(nt, "ABSOLUTE", math_node(nt, "ARCTAN2", math_node(nt, "SINE", d, x=-1300, y=-300 - 150 * i),
                                                 math_node(nt, "COSINE", d, x=-1300, y=-360 - 150 * i),
                                                 x=-1150, y=-300 - 150 * i), x=-1000, y=-300 - 150 * i)
        w = map_range(nt, wd, hw - math.radians(2.0), hw, 1.0, 0.0, x=-850, y=-300 - 150 * i)
        win = w if win is None else math_node(nt, "MAXIMUM", win, w, x=-700, y=-300 - 150 * i)
    rad = math_node(nt, "MULTIPLY", map_range(nt, r, 74.0 * mm, 77.0 * mm, 0.0, 1.0, x=-1150, y=150),
                    map_range(nt, r, 93.6 * mm, 94.3 * mm, 1.0, 0.0, x=-1150, y=300), x=-950, y=200)
    yy = math_node(nt, "MULTIPLY", map_range(nt, sep.outputs["Y"], g["y_mouth"] + 1 * mm, g["y_mouth"] + 3 * mm, 0.0, 1.0,
                                             x=-1150, y=450),
                   map_range(nt, sep.outputs["Y"], g["y_back"] - 6 * mm, g["y_back"] - 3 * mm, 1.0, 0.0, x=-1150, y=600),
                   x=-950, y=500)
    mask = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", win, rad, x=-550, y=0), yy, x=-400, y=0)
    mx = N(nt, "ShaderNodeMixShader", 700, 0)
    nt.links.new(mask, mx.inputs[0])
    nt.links.new(base.outputs["BSDF"], mx.inputs[1])
    nt.links.new(paint.outputs["BSDF"], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    return m


def build_slot_map(a):
    sm = dict(DEFAULT_SLOT_MAP)
    valid = set(PRESETS) | {"body_paint", "led_glass"}
    for item in filter(None, (x.strip() for x in a.remap.split(","))):
        k, v = item.split("=")
        if v.strip() not in valid:
            raise SystemExit("--remap 预设名无效：%s" % v)
        sm[int(k)] = v.strip()
    if a.decal_slot != 12 and sm.get(12) == "led_glass":
        sm[12] = "piano_black"
    sm[a.decal_slot] = "led_glass"
    return sm


def build_materials(ctx):
    mats = {}
    for v in BODY_VARIANTS:
        mats["body_" + v] = mat_body(v)
    for name, spec in PRESETS.items():
        mats[name] = mat_preset(name, spec)
    first = ctx.led_image_for(LED_DEFAULT)
    mats["led_glass"] = mat_led_glass(ctx, first)
    ctx.mats = mats
    log("PBR 材质库：%d 个（skirt_ratio=%.1f：整机通体 金属银灰 / 珠光极简白，无裙边）" % (len(mats), SKIRT_RATIO))


def build_drum_materials(ctx):
    drum = ctx.machine.get("drum")
    ctx.drum_mats = {}
    if drum is None or not ctx.lifter_mask:
        return
    present = set()
    mi = np.empty(len(drum.data.polygons), np.int32)
    drum.data.polygons.foreach_get("material_index", mi)
    for idx in np.unique(mi).tolist():
        sid = ctx.slot_ids[idx] if idx < len(ctx.slot_ids) else None
        pr = ctx.slot_map.get(sid, "frame_plastic")
        if pr in PRESETS:
            present.add(pr)
    for pr in sorted(present):
        for v in BODY_VARIANTS:
            ctx.drum_mats[(pr, v)] = mat_drumlift(ctx, pr, v)
    log("内桶提升筋同色材质：%s × grey/white" % ", ".join(sorted(present)))


def machine_objects(m):
    return [o for o in (m.get("body"), m.get("door"), m.get("drum")) if o is not None] + list(m.get("extras", []))


def base_material(ctx, sid, variant, part_kind):
    preset = ctx.slot_map.get(sid, "frame_plastic") if sid is not None else "frame_plastic"
    if preset == "body_paint":
        return ctx.mats["body_" + variant]
    if part_kind == "drum" and (preset, variant) in ctx.drum_mats:
        return ctx.drum_mats[(preset, variant)]
    return ctx.mats[preset]


def apply_variant(ctx, m, variant):
    """整机配色：所有部件逐槽改为 OBJECT 级材质（克隆机共享网格时可独立配色 / 独立透视）。"""
    for ob in machine_objects(m):
        if ob.get("wm_body_obj"):
            for slot in ob.material_slots:
                slot.link = "OBJECT"
                slot.material = ctx.mats["body_" + variant]
            continue
        if ob.get("wm_fixed_mat"):
            mat = ctx.mats.get(ob["wm_fixed_mat"])
            if mat is not None:
                for slot in ob.material_slots:
                    slot.link = "OBJECT"
                    slot.material = mat
            continue
        kind = "drum" if ob.name.startswith("WM_DRUM") else "other"
        for idx, slot in enumerate(ob.material_slots):
            sid = ctx.slot_ids[idx] if idx < len(ctx.slot_ids) else None
            slot.link = "OBJECT"
            slot.material = base_material(ctx, sid, variant, kind)
    m["variant"] = variant

# =============================================================================
# 10. 透视 / 剖视材质副本（门玻璃渐隐穿门 · 上半壳幽灵剖视）
# =============================================================================
def fade_copies(ctx, objs, mask_fn, fade_fn, frames, tag, edge_keep=0.0, skip=None):
    """为 objs 上（skip 之外）的材质生成副本：在 mask_fn(nt, sepXYZ) 区域内按关键帧 fade 渐隐为透明；
    edge_keep>0 时保留掠射角轮廓（Layer Weight Facing），形成高级“幽灵剖视”质感。"""
    copies = {}
    for ob in objs:
        for idx, slot in enumerate(ob.material_slots):
            src = slot.material
            sid = ctx.slot_ids[idx] if idx < len(ctx.slot_ids) else None
            if src is None or (skip and skip(sid, src)):
                continue
            if src.name not in copies:
                mcopy = src.copy()
                mcopy.name = "RIGM_%s_%s" % (tag, src.name)
                nt = mcopy.node_tree
                out = next((n for n in nt.nodes if n.type == "OUTPUT_MATERIAL"), None)
                if out is None or not out.inputs["Surface"].is_linked:
                    continue
                surf = out.inputs["Surface"].links[0].from_socket
                tc = N(nt, "ShaderNodeTexCoord", 300, -900)
                sep = N(nt, "ShaderNodeSeparateXYZ", 500, -900)
                nt.links.new(tc.outputs["Object"], sep.inputs[0])
                region = mask_fn(nt, sep)
                fade = value_node(nt, "FADE", 0.0, 1300, -1300)
                fac = math_node(nt, "MULTIPLY", region, fade, x=1650, y=-1000)
                tr = N(nt, "ShaderNodeBsdfTransparent", 1500, -500)
                ghost = tr.outputs[0]
                if edge_keep > 0.0:
                    lw = N(nt, "ShaderNodeLayerWeight", 1300, -650)
                    lw.inputs["Blend"].default_value = 0.35
                    ek = math_node(nt, "MULTIPLY", math_node(nt, "POWER", lw.outputs["Facing"], 2.2, x=1450, y=-650),
                                   edge_keep, x=1600, y=-650)
                    gm = N(nt, "ShaderNodeMixShader", 1750, -550)
                    nt.links.new(ek, gm.inputs[0])
                    nt.links.new(tr.outputs[0], gm.inputs[1])
                    nt.links.new(surf, gm.inputs[2])
                    ghost = gm.outputs[0]
                mx = N(nt, "ShaderNodeMixShader", 1900, -300)
                nt.links.new(fac, mx.inputs[0])
                nt.links.new(surf, mx.inputs[1])
                nt.links.new(ghost, mx.inputs[2])
                nt.links.new(mx.outputs[0], out.inputs["Surface"])
                for f in frames:
                    key_socket(fade, f, fade_fn(f))
                copies[src.name] = mcopy
            if src.name in copies:
                slot.link = "OBJECT"
                slot.material = copies[src.name]
    log("  %s：%d 个材质副本" % (tag, len(copies)))
    return copies


def door_xray(ctx, m, frames, fade_fn, glass_fn=None):
    """前门玻璃渐隐穿门：门玻璃自身转为烟色透射（彩屏自发光悬浮其上）；门内层骨架 / 内衬 / 外桶口等
    在门轴圆柱（R = 桶半径）且桶口之前的区域渐隐，门外圈与机身保持实体。"""
    g = ctx.geo
    c, R, y_cut = g["drum_c"], g["drum_R"], g["y_mouth"] - 0.002

    def mask(nt, sep):
        dx = math_node(nt, "SUBTRACT", sep.outputs["X"], c.x, x=700, y=-850)
        dz = math_node(nt, "SUBTRACT", sep.outputs["Z"], c.z, x=700, y=-1000)
        rr = math_node(nt, "SQRT", math_node(nt, "ADD", math_node(nt, "MULTIPLY", dx, dx, x=850, y=-850),
                                             math_node(nt, "MULTIPLY", dz, dz, x=850, y=-1000), x=1000, y=-900), x=1150, y=-900)
        m_r = map_range(nt, rr, R * 0.93, R, 1.0, 0.0, x=1300, y=-900)
        m_y = map_range(nt, sep.outputs["Y"], y_cut - 0.004, y_cut, 1.0, 0.0, x=1300, y=-1100)
        return math_node(nt, "MULTIPLY", m_r, m_y, x=1500, y=-950)

    keep = {17, 11, 4, ctx.args.decal_slot}
    objs = [o for o in (m.get("door"), m.get("body")) if o is not None] + \
           [o for o in m.get("extras", []) if o.name.startswith("WM_DOOR_PATCH")]
    fade_copies(ctx, objs, mask, fade_fn, frames, "xray",
                skip=lambda sid, src: sid in keep or ctx.slot_map.get(sid) == "body_paint")
    led = ctx.led
    tw, bc = _sock(led["bsdf"], "Transmission Weight"), _sock(led["bsdf"], "Base Color")
    for f in frames:
        t = (glass_fn or fade_fn)(f)
        key_socket(tw, f, 0.93 * t)
        v = lerp(0.004, 0.30, t)
        key_socket(bc, f, (v, v, v * 1.06, 1.0))


def shell_ghost(ctx, m, frames, fade_fn, z_cut, edge_keep=0.35):
    """上半壳幽灵剖视：机身漆 + 外桶 / 夹层（Slot 0/13/1/23）在 z > z_cut 区域半透明，露出顶部风机 / PTC /
    风道 / UV-C 模块；掠射角保留轮廓线。"""
    ghost_presets = {"body_paint", "tub_plastic"}

    def mask(nt, sep):
        return map_range(nt, sep.outputs["Z"], z_cut - 0.006, z_cut + 0.006, 0.0, 1.0, x=1300, y=-900)

    fade_copies(ctx, [m["body"]], mask, fade_fn, frames, "ghost", edge_keep=edge_keep,
                skip=lambda sid, src: ctx.slot_map.get(sid) not in ghost_presets)

# =============================================================================
# 11. 舞台：世界 / 柔光条 / 负补光 / 黑镜地台 / 相机
# =============================================================================
def make_world(name, bottom, horizon, top, strength):
    w = bpy.data.worlds.get(name) or bpy.data.worlds.new(name)
    w.use_nodes = True
    nt = w.node_tree
    nt.nodes.clear()
    tc = N(nt, "ShaderNodeTexCoord", -900, 0)
    sep = N(nt, "ShaderNodeSeparateXYZ", -700, 0)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    z01 = map_range(nt, sep.outputs["Z"], -1.0, 1.0, interp="LINEAR", x=-500)
    ramp = N(nt, "ShaderNodeValToRGB", -300, 0)
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.35, (*bottom, 1.0)
    el[1].position, el[1].color = 1.0, (*top, 1.0)
    e = el.new(0.52)
    e.color = (*horizon, 1.0)
    nt.links.new(z01, ramp.inputs["Fac"])
    bg = N(nt, "ShaderNodeBackground", 0, 0)
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = strength
    out = N(nt, "ShaderNodeOutputWorld", 250, 0)
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])
    return w


def new_rig(name):
    coll = bpy.data.collections.new("RIG_" + name)
    bpy.context.scene.collection.children.link(coll)
    return coll


def plane_mesh(name, w, h):
    me = bpy.data.meshes.new(name)
    me.from_pydata([(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)], [], [(0, 1, 2, 3)])
    uv = me.uv_layers.new(name="UVMap")
    for i, (u, v) in enumerate(((0, 0), (1, 0), (1, 1), (0, 1))):
        uv.data[i].uv = (u, v)
    me.update()
    return me


def orient_to(ob, pos, target, axis="Z"):
    ob.location = pos
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = (target - pos).to_track_quat(axis, "Y")


def mat_card(name, strength, color, sharp):
    """渐变柔光条（横向软边 × 纵向上亮下暗，仅正面发光）；GAIN 节点可关键帧。"""
    m, nt, out = new_mat("RIGM_" + name)
    sset(m.cycles, "emission_sampling", "FRONT")
    tc = N(nt, "ShaderNodeTexCoord", -1200, 0)
    sep = N(nt, "ShaderNodeSeparateXYZ", -1000, 0)
    nt.links.new(tc.outputs["UV"], sep.inputs[0])
    a = math_node(nt, "MULTIPLY_ADD", sep.outputs["X"], 2.0, -1.0, x=-800, y=100)
    a = math_node(nt, "ABSOLUTE", a, x=-650, y=100)
    a = math_node(nt, "POWER", a, sharp, x=-500, y=100)
    a = math_node(nt, "SUBTRACT", 1.0, a, x=-350, y=100)
    gr = math_node(nt, "MULTIPLY_ADD", sep.outputs["Y"], 0.65, 0.35, x=-800, y=-150)
    s = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", a, gr, x=-200, y=0), strength, x=-50, y=0)
    gain = value_node(nt, "GAIN", 1.0, -200, -200)
    s = math_node(nt, "MULTIPLY", s, gain, x=50, y=0)
    geo = N(nt, "ShaderNodeNewGeometry", -500, -350)
    front = math_node(nt, "SUBTRACT", 1.0, geo.outputs["Backfacing"], x=-200, y=-300)
    s = math_node(nt, "MULTIPLY", s, front, x=200, y=0)
    em = N(nt, "ShaderNodeEmission", 400, 0)
    em.inputs["Color"].default_value = (*color, 1.0)
    nt.links.new(s, em.inputs["Strength"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return m, gain


CARD_FLOOR_MIN = 0.12      # 柔光条下沿离地下限：避免黑镜地台前景出现竖条倒影


def add_card(coll, name, target, az, el, dist, w, h, strength, color=(1, 1, 1), sharp=2.5, camera=False):
    pos = target + dir_from(az, el) * dist
    ce = max(0.2, math.cos(math.radians(el)))
    half = 0.5 * h * ce
    if pos.z - half < CARD_FLOOR_MIN and pos.z + half > CARD_FLOOR_MIN + 0.05:
        top = pos.z + half                      # 截去地面以下部分并上移：倒影落到产品后方
        h = (top - CARD_FLOOR_MIN) / ce
        pos = Vector((pos.x, pos.y, 0.5 * (top + CARD_FLOOR_MIN)))
    ob = bpy.data.objects.new(name, plane_mesh("RIG_" + name, w, h))
    mat, gain = mat_card(name, strength, color, sharp)
    ob.data.materials.append(mat)
    coll.objects.link(ob)
    orient_to(ob, pos, target)
    ob.visible_camera = camera
    ob.visible_shadow = False
    ob["wm_card"] = True
    return ob, gain


def add_flag(coll, name, target, az, el, dist, w, h):
    m, nt, out = new_mat("RIGM_" + name)
    b = principled(nt, {"Base Color": (0, 0, 0), "Roughness": 1.0, "Specular IOR Level": 0.0}, 300, 0)
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    ob = bpy.data.objects.new(name, plane_mesh("RIG_" + name, w, h))
    ob.data.materials.append(m)
    coll.objects.link(ob)
    orient_to(ob, target + dir_from(az, el) * dist, target)
    ob.visible_camera = False
    return ob


def add_area(coll, name, target, az, el, dist, size, power, color=(1, 1, 1), glossy=False, pos=None):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "SQUARE"
    ld.size = size
    ld.energy = power
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    coll.objects.link(ob)
    orient_to(ob, pos if pos is not None else target + dir_from(az, el) * dist, target, "-Z")
    ob.visible_glossy = glossy
    return ob


def add_point(coll, name, loc, power, color, radius):
    ld = bpy.data.lights.new(name, "POINT")
    ld.energy = power
    ld.color = color
    ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    coll.objects.link(ob)
    return ob


def add_spot(coll, name, loc, direction, power, color, angle_deg, blend=0.35, radius=0.004):
    ld = bpy.data.lights.new(name, "SPOT")
    ld.energy = power
    ld.color = color
    ld.spot_size = math.radians(angle_deg)
    ld.spot_blend = blend
    ld.shadow_soft_size = radius
    ob = bpy.data.objects.new(name, ld)
    ob.location = loc
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = Vector(direction).to_track_quat("-Z", "Y")
    coll.objects.link(ob)
    return ob


def build_cards(coll, target, specs, k=1.0, az_off=0.0):
    """specs: (名称, az, el, 距离, 宽, 高, 强度, 颜色, 锐度) 或 ('flag', 名称, az, el, 距离, 宽, 高)。"""
    gains = {}
    for it in specs:
        if it[0] == "flag":
            _, n, az, el, d, w, h = it
            add_flag(coll, n, target, az + az_off, el, d * k, w * k, h * k)
        else:
            n, az, el, d, w, h, s, col, sh = it
            ob, gn = add_card(coll, n, target, az + az_off, el, d * k, w * k, h * k, s, col, sh)
            gains[n] = gn
    return gains


def obsidian_floor(coll, size=24.0, rough=0.16):
    """黑曜石镜面地台：近黑漆面 + 微噪粗糙度变化（反射柔化，避免廉价镜面感）。"""
    m, nt, out = new_mat("RIGM_obsidian")
    tc = N(nt, "ShaderNodeTexCoord", -900, 0)
    nz = N(nt, "ShaderNodeTexNoise", -700, 0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 3.0
    rr = map_range(nt, nz.outputs["Fac"], 0.3, 0.7, rough * 0.7, rough * 1.35, x=-450, y=0)
    b = principled(nt, {"Base Color": (0.0035, 0.0035, 0.004), "Specular IOR Level": 0.5,
                        "Coat Weight": 0.35, "Coat Roughness": 0.05}, 0, 0)
    nt.links.new(rr, _sock(b, "Roughness"))
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    ob = bpy.data.objects.new("obsidian_floor", plane_mesh("RIG_obsidian", size, size))
    ob.data.materials.append(m)
    coll.objects.link(ob)
    ob["wm_floor"] = True
    return ob


def floor_light_linking(sh):
    """Cycles 灯光链接：黑曜石地台不接收柔光条（含其镜面倒影），地台只倒映产品与地平线光带 → 前景无竖条杂光。"""
    floors = [o for o in sh.coll.objects if o.get("wm_floor")]
    cards = [o for o in sh.coll.objects if o.get("wm_card")]
    if not floors or not cards:
        return
    ll = bpy.data.collections.new("RIG_LL_%s" % sh.id)
    bpy.context.scene.collection.children.link(ll)
    try:
        for fl in floors:
            ll.objects.link(fl)
        for co in ll.collection_objects:
            co.light_linking.link_state = "EXCLUDE"
        for c in cards:
            c.light_linking.receiver_collection = ll
        log("  灯光链接：%d 条柔光条排除地台接收" % len(cards))
    except (AttributeError, TypeError, RuntimeError) as e:
        log("  [skip] 灯光链接不可用（%s）" % e)


def horizon_line(coll, y=3.0, z=0.22, width=10.0, h=0.012, strength=6.0, color=(0.85, 0.92, 1.0)):
    """相机可见的极细地平线光带（暗场剪影与黑镜反射的高级感来源）。"""
    m, nt, out = new_mat("RIGM_horizon")
    tc = N(nt, "ShaderNodeTexCoord", -900, 0)
    sep = N(nt, "ShaderNodeSeparateXYZ", -700, 0)
    nt.links.new(tc.outputs["UV"], sep.inputs[0])
    edge = math_node(nt, "SUBTRACT", 1.0, math_node(nt, "POWER", math_node(
        nt, "ABSOLUTE", math_node(nt, "MULTIPLY_ADD", sep.outputs["X"], 2.0, -1.0, x=-550, y=0), x=-400, y=0),
        3.0, x=-250, y=0), x=-100, y=0)
    gain = value_node(nt, "GAIN", 1.0, -100, -200)
    em = N(nt, "ShaderNodeEmission", 200, 0)
    em.inputs["Color"].default_value = (*color, 1.0)
    nt.links.new(math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", edge, strength, x=50, y=0), gain, x=150, y=0),
                 em.inputs["Strength"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    ob = bpy.data.objects.new("horizon_line", plane_mesh("RIG_horizon", width, h))
    ob.data.materials.append(m)
    ob.location = (0.0, y, z)
    ob.rotation_euler = (math.pi / 2, 0.0, 0.0)
    ob.visible_shadow = False
    coll.objects.link(ob)
    return ob, gain


def add_camera(ctx, coll, name, lens, fstop=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_fit = "AUTO"
    cd.sensor_width = 36.0
    cd.clip_start = 0.004
    cd.clip_end = 200.0
    cd.dof.use_dof = bool(fstop)
    if fstop:
        cd.dof.aperture_fstop = fstop
        cd.dof.aperture_blades = 9
        cd.dof.aperture_ratio = 1.0
    ob = bpy.data.objects.new(name, cd)
    coll.objects.link(ob)
    ctx.scene.camera = ob
    return ob


def look_at(cam, loc, target, roll=0.0, prev=None):
    q = (target - loc).to_track_quat("-Z", "Y")
    if roll:
        q = q @ Quaternion((0.0, 0.0, 1.0), roll)
    if prev is not None and prev.dot(q) < 0:
        q.negate()
    cam.location = loc
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = q
    return q


def key_camera(cam, frames, pose_fn):
    prev = None
    for f in frames:
        loc, tgt, lens, focus, roll = pose_fn(f)
        prev = look_at(cam, loc, tgt, roll, prev).copy()
        cam.data.lens = lens
        cam.data.dof.focus_distance = max(0.03, focus)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        cam.data.keyframe_insert("lens", frame=f)
        cam.data.keyframe_insert("dof.focus_distance", frame=f)


def key_socket(sock, f, val):
    sock.default_value = val
    sock.keyframe_insert("default_value", frame=f)


def key_light(ob, f, energy):
    ob.data.energy = energy
    ob.data.keyframe_insert("energy", frame=f)


def product_points(ctx, pad=0.0):
    g = ctx.geo
    mn, mx = g["bb_min"], g["bb_max"]
    return bbox_corners((mn.x - pad, mn.y - pad, 0.0), (mx.x + pad, mx.y + pad, mx.z + pad))


def orbit_points(ctx):
    """整机绕 Z 旋转时的包络点（水平最大半径圆柱）。"""
    g = ctx.geo
    rad = max(math.hypot(x, y) for x in (g["bb_min"].x, g["bb_max"].x) for y in (g["bb_min"].y, g["bb_max"].y))
    return [Vector((rad * math.cos(2 * math.pi * i / 16), rad * math.sin(2 * math.pi * i / 16), z))
            for i in range(16) for z in (0.0, g["bb_max"].z)]

# =============================================================================
# 12. 特效几何：水体 / 离心光轨 / 热浪体积 / 热风光带 / UV-C 光锥与模块 / 抑菌粒子
# =============================================================================
def fix_normals(me):
    """闭合网格统一外法线（水体折射 / 体积进出判定依赖法线朝向）。"""
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(me)
    bm.free()
    me.update()
    return me


def fan_disk(name, r, seg=32):
    """局部 XZ 平面圆片（法线 ±Y），扇形三角化。"""
    verts = [(0.0, 0.0, 0.0)] + [(r * math.cos(2 * math.pi * i / seg), 0.0, r * math.sin(2 * math.pi * i / seg))
                                 for i in range(seg)]
    faces = [(0, 1 + (i + 1) % seg, 1 + i) for i in range(seg)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def cyl_y_mesh(name, c, radius, y0, y1, seg=48):
    verts = []
    for y in (y0, y1):
        for i in range(seg):
            a = 2 * math.pi * i / seg
            verts.append((c.x + radius * math.cos(a), y, c.z + radius * math.sin(a)))
    faces = [(i, (i + 1) % seg, seg + (i + 1) % seg, seg + i) for i in range(seg)]
    faces.append(tuple(reversed(range(seg))))
    faces.append(tuple(seg + i for i in range(seg)))
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return fix_normals(me)


def water_body(ctx, coll, level_lo=0.05, level_hi=0.42, name="water"):
    """内桶水体：圆弓形柱（桶轴沿 Y），形状键 Basis=低水位 / Full=高水位（同拓扑，线性插值始终在桶内）。
    物体原点在桶轴 → 可绕 Y 做晃动倾斜。level 为水面相对桶底高度 / 桶直径。"""
    g = ctx.geo
    c, R = g["drum_c"], g["drum_R"] * 0.965
    ya, yb = g["y_mouth"] + 0.006, g["y_back"] - 0.008
    n = 40

    def ring(level):
        zl = -R + 2 * R * level
        th = math.acos(max(-1.0, min(1.0, zl / R)))   # 水面与桶壁交点（相对向上方向的夹角）
        pts = []
        for i in range(n + 1):        # 桶壁圆弧（底部）
            a = -math.pi / 2 - (math.pi - th) + 2 * (math.pi - th) * i / n
            pts.append((R * math.cos(a), R * math.sin(a)))
        return pts

    lo, hi = ring(level_lo), ring(level_hi)
    k = len(lo)
    verts = [(x, y - c.y, z) for y in (ya, yb) for (x, z) in lo]
    faces = [(i, i + 1, k + i + 1, k + i) for i in range(k - 1)]
    faces.append((k - 1, 0, k, 2 * k - 1))       # 水面
    faces.append(tuple(reversed(range(k))))
    faces.append(tuple(k + i for i in range(k)))
    me = bpy.data.meshes.new("RIG_" + name)
    me.from_pydata(verts, [], faces)
    me.update()
    fix_normals(me)
    ob = bpy.data.objects.new(name, me)
    ob.location = c
    coll.objects.link(ob)
    ob.shape_key_add(name="Basis", from_mix=False)
    full = ob.shape_key_add(name="Full", from_mix=False)
    hv = [(x, y - c.y, z) for y in (ya, yb) for (x, z) in hi]
    full.data.foreach_set("co", np.asarray(hv, np.float32).ravel())
    m, nt, out = new_mat("RIGM_water")
    tc = N(nt, "ShaderNodeTexCoord", -1200, 0)
    nz = N(nt, "ShaderNodeTexNoise", -1000, 0, noise_dimensions="4D")
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 38.0
    nz.inputs["Detail"].default_value = 4.0
    bp = N(nt, "ShaderNodeBump", -700, 0)
    bp.inputs["Strength"].default_value = 0.35
    bp.inputs["Distance"].default_value = 0.002
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    b = principled(nt, {"Base Color": (0.80, 0.94, 1.0), "Roughness": 0.03, "IOR": 1.333,
                        "Transmission Weight": 1.0, "Specular IOR Level": 0.5}, 0, 0)
    nt.links.new(bp.outputs["Normal"], _sock(b, "Normal"))
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    va = N(nt, "ShaderNodeVolumeAbsorption", 0, -400)
    va.inputs["Color"].default_value = (0.62, 0.88, 0.97, 1.0)
    va.inputs["Density"].default_value = 9.0
    nt.links.new(va.outputs[0], out.inputs["Volume"])
    me.materials.append(m)
    ob.visible_shadow = False
    return ob, full, nz.inputs["W"]


def disk_mesh_y(name, c, r0, r1, y, seg=96):
    verts = []
    for r in (r0, r1):
        for i in range(seg):
            a = 2 * math.pi * i / seg
            verts.append((c.x + r * math.cos(a), y, c.z + r * math.sin(a)))
    faces = [(i, (i + 1) % seg, seg + (i + 1) % seg, seg + i) for i in range(seg)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    return me


def centrifugal_streaks(ctx, coll):
    """离心光轨：桶口内侧环形加性发光盘（切向拉长噪声），挂在内桶枢轴下随桶高速旋转 + 运动模糊 → 真实光轨。"""
    g = ctx.geo
    c, R = g["drum_c"], g["drum_R"]
    me = disk_mesh_y("RIG_streaks", c, 0.30 * R, 0.97 * R, g["y_mouth"] + 0.018)
    m, nt, out = new_mat("RIGM_streaks")
    tc = N(nt, "ShaderNodeTexCoord", -1400, 0)
    sep = N(nt, "ShaderNodeSeparateXYZ", -1200, 0)
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    dx = math_node(nt, "SUBTRACT", sep.outputs["X"], c.x, x=-1000, y=100)
    dz = math_node(nt, "SUBTRACT", sep.outputs["Z"], c.z, x=-1000, y=-100)
    r = math_node(nt, "SQRT", math_node(nt, "ADD", math_node(nt, "MULTIPLY", dx, dx, x=-850, y=100),
                                        math_node(nt, "MULTIPLY", dz, dz, x=-850, y=-100), x=-700, y=0), x=-550, y=0)
    rn = math_node(nt, "DIVIDE", r, R, x=-400, y=0)
    inv = math_node(nt, "DIVIDE", 1.0, math_node(nt, "MAXIMUM", r, 1e-4, x=-400, y=-200), x=-250, y=-200)
    cx_ = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", dx, inv, x=-100, y=-150), 2.0, x=50, y=-150)
    cz_ = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", dz, inv, x=-100, y=-300), 2.0, x=50, y=-300)
    vec = N(nt, "ShaderNodeCombineXYZ", 200, -100)
    nt.links.new(math_node(nt, "MULTIPLY", rn, 60.0, x=50, y=0), vec.inputs["X"])
    nt.links.new(cx_, vec.inputs["Y"])
    nt.links.new(cz_, vec.inputs["Z"])
    nz = N(nt, "ShaderNodeTexNoise", 400, -100)
    nt.links.new(vec.outputs["Vector"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 1.0
    nz.inputs["Detail"].default_value = 3.0
    pat = map_range(nt, nz.outputs["Fac"], 0.55, 0.78, x=600, y=-100)
    ring = math_node(nt, "MULTIPLY", map_range(nt, rn, 0.32, 0.55, x=600, y=100),
                     map_range(nt, rn, 0.90, 0.97, 1.0, 0.0, x=600, y=250), x=800, y=150)
    gain = value_node(nt, "GAIN", 0.0, 800, -300)
    st = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", pat, ring, x=950, y=0), gain, x=1100, y=0)
    em = N(nt, "ShaderNodeEmission", 1250, -100)
    em.inputs["Color"].default_value = (0.62, 0.90, 1.0, 1.0)
    nt.links.new(math_node(nt, "MULTIPLY", st, 14.0, x=1150, y=-200), em.inputs["Strength"])
    tr = N(nt, "ShaderNodeBsdfTransparent", 1250, 100)
    add = N(nt, "ShaderNodeAddShader", 1450, 0)
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    sset(m.cycles, "emission_sampling", "NONE")
    me.materials.append(m)
    ob = bpy.data.objects.new("streaks", me)
    coll.objects.link(ob)
    parent_keep(ob, ctx.cur_machine["drum_pivot"], c)
    ob.visible_shadow = False
    ob.visible_diffuse = False
    return ob, gain


def heat_volume(ctx, coll):
    """95℃ 高温热浪：桶内圆柱体积（琥珀散射 + 自发光），4D 噪声向上翻涌，底部浓、顶部稀。"""
    g = ctx.geo
    c, R = g["drum_c"], g["drum_R"] * 0.92
    me = cyl_y_mesh("RIG_heat", c, R, g["y_mouth"] + 0.01, g["y_back"] - 0.01)
    m, nt, out = new_mat("RIGM_heat")
    tc = N(nt, "ShaderNodeTexCoord", -1500, 0)
    mp = N(nt, "ShaderNodeMapping", -1300, 200)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (26.0, 26.0, 16.0)
    nz = N(nt, "ShaderNodeTexNoise", -1100, 200, noise_dimensions="4D")
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 1.0
    nz.inputs["Detail"].default_value = 5.0
    nz.inputs["Roughness"].default_value = 0.62
    wisp = map_range(nt, nz.outputs["Fac"], 0.50, 0.80, x=-850, y=200)
    sep = N(nt, "ShaderNodeSeparateXYZ", -1100, -200)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    vert = map_range(nt, sep.outputs["Z"], 0.0, 1.0, 1.0, 0.25, x=-850, y=-200)
    gain = value_node(nt, "GAIN", 0.0, -850, -450)
    dens = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", wisp, vert, x=-600, y=0), gain, x=-450, y=0)
    vol = N(nt, "ShaderNodeVolumePrincipled", 0, 0)
    vol.inputs["Color"].default_value = (1.0, 0.62, 0.34, 1.0)
    vol.inputs["Anisotropy"].default_value = 0.3
    vol.inputs["Emission Color"].default_value = (1.0, 0.40, 0.10, 1.0)
    nt.links.new(math_node(nt, "MULTIPLY", dens, 7.0, x=-250, y=100), vol.inputs["Density"])
    nt.links.new(math_node(nt, "MULTIPLY", dens, 2.6, x=-250, y=-100), vol.inputs["Emission Strength"])
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    me.materials.append(m)
    ob = bpy.data.objects.new("heat_volume", me)
    coll.objects.link(ob)
    ob.visible_shadow = False
    return ob, gain, nz.inputs["W"], mp.inputs["Location"]


def catmull(points, samples_per=12):
    P = [Vector(p) for p in points]
    P = [P[0] + (P[0] - P[1])] + P + [P[-1] + (P[-1] - P[-2])]
    out = []
    for i in range(1, len(P) - 2):
        p0, p1, p2, p3 = P[i - 1], P[i], P[i + 1], P[i + 2]
        for k in range(samples_per):
            t = k / float(samples_per)
            t2, t3 = t * t, t * t * t
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3))
    out.append(P[-2])
    return out


def tube_mesh(name, pts, radius, sides=10):
    """沿曲线的管状网格（平行移动标架），UV.u = 归一化弧长（热风流动光带用）。"""
    n = len(pts)
    T = [(pts[min(i + 1, n - 1)] - pts[max(i - 1, 0)]).normalized() for i in range(n)]
    ref = Vector((0, 0, 1)) if abs(T[0].z) < 0.9 else Vector((1, 0, 0))
    Nn = (ref - T[0] * ref.dot(T[0])).normalized()
    frames = []
    for i in range(n):
        if i:
            Nn = (Nn - T[i] * Nn.dot(T[i]))
            Nn = Nn.normalized() if Nn.length > 1e-8 else frames[-1][0]
        frames.append((Nn.copy(), T[i].cross(Nn).normalized()))
    L = [0.0]
    for i in range(1, n):
        L.append(L[-1] + (pts[i] - pts[i - 1]).length)
    total = max(L[-1], 1e-6)
    verts, faces, uvs = [], [], []
    for i in range(n):
        nn, bb = frames[i]
        for j in range(sides):
            a = 2 * math.pi * j / sides
            verts.append(tuple(pts[i] + (nn * math.cos(a) + bb * math.sin(a)) * radius))
    for i in range(n - 1):
        for j in range(sides):
            j2 = (j + 1) % sides
            faces.append((i * sides + j, i * sides + j2, (i + 1) * sides + j2, (i + 1) * sides + j))
            uvs += [(L[i] / total, j / sides), (L[i] / total, (j + 1) / sides),
                    (L[i + 1] / total, (j + 1) / sides), (L[i + 1] / total, j / sides)]
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    uv = me.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", np.asarray(uvs, np.float32).ravel())
    me.update()
    return me


def airflow_ribbons(ctx, coll):
    """PTC + 10W 鼓风机热风真实路径光带：三股并行流线，金色 → 暖白渐变，虚线随时间沿路径流动。"""
    g = ctx.geo
    m, nt, out = new_mat("RIGM_airflow")
    sset(m.cycles, "emission_sampling", "NONE")
    tc = N(nt, "ShaderNodeTexCoord", -1400, 0)
    sep = N(nt, "ShaderNodeSeparateXYZ", -1200, 0)
    nt.links.new(tc.outputs["UV"], sep.inputs[0])
    offset = value_node(nt, "FLOW", 0.0, -1200, -300)
    ph = math_node(nt, "FRACT", math_node(nt, "SUBTRACT", math_node(nt, "MULTIPLY", sep.outputs["X"], 9.0, x=-1000, y=0),
                                          offset, x=-850, y=0), x=-700, y=0)
    dash = math_node(nt, "MULTIPLY", map_range(nt, ph, 0.0, 0.25, x=-550, y=100),
                     map_range(nt, ph, 0.25, 0.85, 1.0, 0.0, x=-550, y=-100), x=-400, y=0)
    lw = N(nt, "ShaderNodeLayerWeight", -700, -400)
    lw.inputs["Blend"].default_value = 0.5
    core = math_node(nt, "SUBTRACT", 1.0, lw.outputs["Facing"], x=-550, y=-400)
    ends = math_node(nt, "MULTIPLY", map_range(nt, sep.outputs["X"], 0.0, 0.04, x=-550, y=-600),
                     map_range(nt, sep.outputs["X"], 0.95, 1.0, 1.0, 0.0, x=-550, y=-750), x=-400, y=-650)
    gain = value_node(nt, "GAIN", 0.0, -400, -850)
    s = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY_ADD", dash, 0.85, 0.15, x=-250, y=0), core, x=-100, y=0)
    s = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", s, ends, x=50, y=0), gain, x=200, y=0)
    ramp = N(nt, "ShaderNodeValToRGB", -400, 300)
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (1.0, 0.78, 0.38, 1.0)
    el[1].position, el[1].color = 1.0, (1.0, 0.93, 0.80, 1.0)
    e = el.new(0.45)
    e.color = (1.0, 0.55, 0.18, 1.0)
    nt.links.new(sep.outputs["X"], ramp.inputs["Fac"])
    em = N(nt, "ShaderNodeEmission", 400, 0)
    nt.links.new(ramp.outputs["Color"], em.inputs["Color"])
    nt.links.new(math_node(nt, "MULTIPLY", s, 10.0, x=300, y=-100), em.inputs["Strength"])
    tr = N(nt, "ShaderNodeBsdfTransparent", 400, 200)
    mx = N(nt, "ShaderNodeAddShader", 600, 0)
    nt.links.new(tr.outputs[0], mx.inputs[0])
    nt.links.new(em.outputs[0], mx.inputs[1])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    obs = []
    for k, dx in enumerate((-13.0, 0.0, 13.0)):
        pts = [g["P"]((p[0] + dx * (1.0 if 3 <= i <= 12 else 0.5), p[1] + 2.5 * k, p[2]))
               for i, p in enumerate(AIRFLOW_PATH_MM)]
        me = tube_mesh("RIG_airflow_%d" % k, catmull(pts, 14), (3.4 if k == 1 else 2.4) * ctx.mm)
        me.materials.append(m)
        ob = bpy.data.objects.new("airflow_%d" % k, me)
        coll.objects.link(ob)
        ob.visible_shadow = False
        ob.visible_diffuse = False
        obs.append(ob)
    return obs, gain, offset


def uvc_rig(ctx, coll):
    """UV-C 270–280 nm 模块（盛水筒上方风机旁）+ 蓝紫体积光锥（指向桶轴、前倾 25°）+ 聚光灯。"""
    g, mm = ctx.geo, ctx.mm
    pos, d = g["uv_pos"], g["uv_dir"]
    q = d.to_track_quat("-Z", "Y")
    hw, hh, hd = 9.0 * mm, 6.0 * mm, 7.0 * mm
    vb = [(-hw, -hh, 0.0), (hw, -hh, 0.0), (hw, hh, 0.0), (-hw, hh, 0.0),
          (-hw, -hh, 2 * hd), (hw, -hh, 2 * hd), (hw, hh, 2 * hd), (-hw, hh, 2 * hd)]
    me = bpy.data.meshes.new("RIG_uv_module")
    me.from_pydata(vb, [], [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)])
    me.update()
    fix_normals(me)
    m_h, nt, out = new_mat("RIGM_uv_housing")
    b = principled(nt, {"Base Color": (0.05, 0.05, 0.055), "Roughness": 0.45}, 0, 0)
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    me.materials.append(m_h)
    housing = bpy.data.objects.new("uv_module", me)
    housing.location = pos
    housing.rotation_mode = "QUATERNION"
    housing.rotation_quaternion = q
    coll.objects.link(housing)
    lm, nt, out = new_mat("RIGM_uv_lens")
    gain_lens = value_node(nt, "GAIN", 0.0, -300, -200)
    em = N(nt, "ShaderNodeEmission", 0, 0)
    em.inputs["Color"].default_value = (0.50, 0.42, 1.0, 1.0)
    nt.links.new(math_node(nt, "MULTIPLY", gain_lens, 60.0, x=-150, y=-200), em.inputs["Strength"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    lens = bpy.data.objects.new("uv_lens", fan_disk("RIG_uv_lens_m", 4.5 * mm, 32))
    lens.data.materials.append(lm)
    lens.location = pos + d * 0.4 * mm
    lens.rotation_mode = "QUATERNION"
    lens.rotation_quaternion = d.to_track_quat("Y", "Z")
    coll.objects.link(lens)
    L = (pos - g["drum_c"]).length + g["drum_R"] * 0.9
    half = math.radians(19.0)
    seg_n = 40
    verts = [(0.0, 0.0, 0.0)] + [(math.cos(2 * math.pi * i / seg_n) * L * math.tan(half),
                                  math.sin(2 * math.pi * i / seg_n) * L * math.tan(half), -L) for i in range(seg_n)]
    faces = [(0, 1 + (i + 1) % seg_n, 1 + i) for i in range(seg_n)] + [tuple(1 + i for i in range(seg_n))]
    cm = bpy.data.meshes.new("RIG_uv_cone")
    cm.from_pydata(verts, [], faces)
    cm.update()
    fix_normals(cm)
    vm, nt, out = new_mat("RIGM_uv_beam")
    tc = N(nt, "ShaderNodeTexCoord", -1000, 0)
    sep = N(nt, "ShaderNodeSeparateXYZ", -800, 0)
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    fall = map_range(nt, sep.outputs["Z"], -L, 0.0, 0.25, 1.0, x=-600, y=0, interp="LINEAR")
    nz = N(nt, "ShaderNodeTexNoise", -800, -300, noise_dimensions="4D")
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 40.0
    nz.inputs["Detail"].default_value = 3.0
    flick = map_range(nt, nz.outputs["Fac"], 0.3, 0.7, 0.65, 1.15, x=-600, y=-300)
    gain = value_node(nt, "GAIN", 0.0, -600, -500)
    dens = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", fall, flick, x=-400, y=0), gain, x=-250, y=0)
    vol = N(nt, "ShaderNodeVolumePrincipled", 0, 0)
    vol.inputs["Color"].default_value = (0.55, 0.48, 1.0, 1.0)
    vol.inputs["Emission Color"].default_value = (0.36, 0.30, 1.0, 1.0)
    vol.inputs["Anisotropy"].default_value = 0.45
    nt.links.new(math_node(nt, "MULTIPLY", dens, 1.6, x=-100, y=100), vol.inputs["Density"])
    nt.links.new(math_node(nt, "MULTIPLY", dens, 3.2, x=-100, y=-100), vol.inputs["Emission Strength"])
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    cm.materials.append(vm)
    cone = bpy.data.objects.new("uv_beam", cm)
    cone.location = pos
    cone.rotation_mode = "QUATERNION"
    cone.rotation_quaternion = q
    cone.visible_shadow = False
    coll.objects.link(cone)
    spot = add_spot(coll, "uv_spot", pos + d * 0.002, d, 0.0, (0.42, 0.34, 1.0), 38.0, 0.45)
    return dict(lens_gain=gain_lens, beam_gain=gain, beam_w=nz.inputs["W"], spot=spot, objs=[housing, lens, cone])


def sterilize_motes(ctx, coll, count=320, seed=11):
    """抑菌粒子：桶内悬浮微尘八面体（冷白微光），随 KILL 值按噪声阈值逐个熄灭消散。"""
    g, mm = ctx.geo, ctx.mm
    rng = np.random.default_rng(seed)
    c, R = g["drum_c"], g["drum_R"] * 0.85
    verts, faces = [], []
    for i in range(count):
        rr = R * math.sqrt(rng.random())
        a = rng.random() * 2 * math.pi
        y = lerp(g["y_mouth"] + 0.01, g["y_back"] - 0.01, rng.random())
        p = Vector((c.x + rr * math.cos(a), y, c.z + rr * math.sin(a)))
        s = (0.5 + rng.random() * 0.9) * mm
        b = len(verts)
        for v in ((s, 0, 0), (-s, 0, 0), (0, s, 0), (0, -s, 0), (0, 0, s), (0, 0, -s)):
            verts.append(tuple(p + Vector(v)))
        for f in ((0, 2, 4), (2, 1, 4), (1, 3, 4), (3, 0, 4), (2, 0, 5), (1, 2, 5), (3, 1, 5), (0, 3, 5)):
            faces.append(tuple(b + k for k in f))
    me = bpy.data.meshes.new("RIG_motes")
    me.from_pydata(verts, [], faces)
    me.update()
    m, nt, out = new_mat("RIGM_motes")
    sset(m.cycles, "emission_sampling", "NONE")
    tc = N(nt, "ShaderNodeTexCoord", -900, 0)
    nz = N(nt, "ShaderNodeTexNoise", -700, 0)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 140.0
    kill = value_node(nt, "KILL", 0.0, -700, -250)
    thr = math_node(nt, "MULTIPLY_ADD", kill, 0.6, 0.2, x=-500, y=-250)
    alive = math_node(nt, "SUBTRACT", nz.outputs["Fac"], thr, x=-350, y=0)
    alive = map_range(nt, alive, 0.0, 0.05, x=-200, y=0)
    gain = value_node(nt, "GAIN", 0.0, -200, -250)
    em = N(nt, "ShaderNodeEmission", 100, 0)
    em.inputs["Color"].default_value = (0.75, 0.92, 1.0, 1.0)
    nt.links.new(math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", alive, gain, x=-50, y=0), 22.0, x=0, y=-100),
                 em.inputs["Strength"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    me.materials.append(m)
    ob = bpy.data.objects.new("motes", me)
    coll.objects.link(ob)
    ob.visible_shadow = False
    return ob, kill, gain

# =============================================================================
# 13. 镜头基础设施
# =============================================================================
class Shot:
    def __init__(self, ctx, spec):
        self.ctx, self.spec = ctx, spec
        self.id = spec["id"]
        self.fps = ctx.args.fps
        self.frames = int(round(spec["dur"] * self.fps))
        self.hold_frame = int(round(spec["hold"] * self.fps)) + 1 if spec.get("hold") is not None else None
        self.all = list(range(1, self.frames + 1))
        self.hooks = []
        self.motion_blur = False
        self.shutter = 0.5
        self.coll = new_rig(self.id)
        variant = spec["variant"]
        if variant != "duo" and ctx.args.variant != "auto":
            variant = ctx.args.variant
        self.variant = variant

    def t(self, f):
        return (f - 1) / float(self.fps)

    def keys(self, sock, fn):
        for f in self.all:
            key_socket(sock, f, fn(self.t(f)))

    def light_keys(self, ob, fn):
        for f in self.all:
            key_light(ob, f, fn(self.t(f)))

    def led(self, sid=None):
        track = led_track(LED_TRACKS[sid or self.id])
        ctx = self.ctx
        self.hooks.append(lambda f: ctx.set_led(track(self.t(f))))

    def apply_frame(self, f):
        for h in self.hooks:
            h(f)


def key_rotation(ob, frames, fn, axis):
    """逐帧旋转关键帧（度）；axis 0/1/2 = X/Y/Z。"""
    ob.rotation_mode = "XYZ"
    for f in frames:
        r = [0.0, 0.0, 0.0]
        r[axis] = math.radians(fn(f))
        ob.rotation_euler = r
        ob.keyframe_insert("rotation_euler", frame=f)


def drum_spin(shot, m, sid=None):
    tab = drum_angle_table(sid or shot.id, shot.spec["dur"], shot.fps)
    key_rotation(m["drum_pivot"], shot.all, lambda f: tab[f - 1], 1)


def door_angle(shot, m, fn):
    """门绕铰链销轴（Z 轴）向外开启：负角 = 门向镜头方向（-Y）摆出。"""
    key_rotation(m["door_pivot"], shot.all, lambda f: -fn(shot.t(f)), 2)


def front_target(ctx):
    g = ctx.geo
    return Vector((g["door_c"].x, g["y_front"], g["door_c"].z))

# =============================================================================
# 14. 分镜实现（S01–S10，全新原创）
# =============================================================================
def shot_s01(ctx, sh, m):
    """暗场点火：纯黑 → 两道移动光条“光绘”出银灰机身轮廓 → 节拍 2.0s 彩屏开机自检 → 0:32 待机。"""
    g = ctx.geo
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_s01", (0.004, 0.004, 0.005), (0.012, 0.011, 0.011), (0.03, 0.03, 0.035), 1.0)
    obsidian_floor(sh.coll, rough=0.14)
    center = Vector((0, 0, H * 0.5))
    ff_s01 = add_area(sh.coll, "fill_front", center, 10, 15, 2.00, 1.50, 0.0, (1.0, 1.0, 1.0))
    sh.light_keys(ff_s01, lambda t: 6.0 * smoothstep(1.9, 2.6, t))
    gains = build_cards(sh.coll, center, [
        ("rim_L", -142, 18, 0.85, 0.14, 1.20, 10.0, (0.92, 0.96, 1.0), 6.0),
        ("rim_R", 140, 16, 0.85, 0.14, 1.20, 8.0, (1.0, 1.0, 1.0), 6.0),
        ("top_grad", 0, 80, 0.85, 0.90, 0.60, 2.2, (1.0, 1.0, 1.0), 2.0),
        ("key_soft", -58, 24, 0.95, 0.40, 1.00, 2.6, (1.0, 0.97, 0.93), 2.5),
        ("door_glint", 0, -4, 1.0, 1.2, 0.12, 1.2, (1.0, 0.98, 0.95), 2.0),
        ("flag", "neg_R", 34, 6, 0.6, 0.45, 1.1),
    ])
    for n, gs in gains.items():   # 0.2–1.0s 轮廓微光浮现（剪影）→ 2.0s 开机同拍全亮
        sh.keys(gs, lambda t: 0.16 * smoothstep(0.2, 1.0, t) + 0.84 * smoothstep(1.9, 2.6, t))
    sA, gA = add_card(sh.coll, "sweep_v", center, 0, 6, 0.75, 0.045, 1.3, 55.0, (0.95, 0.97, 1.0), 6.0)
    sB, gB = add_card(sh.coll, "sweep_h", center, 0, 70, 0.75, 1.3, 0.045, 40.0, (1.0, 0.98, 0.95), 6.0)
    for f in sh.all:
        t = sh.t(f)
        sA.location.x = lerp(-0.85, 0.85, smootherstep(seg(t, 0.2, 1.9)))
        sA.keyframe_insert("location", frame=f)
        sB.location.y = lerp(-0.70, 0.45, smootherstep(seg(t, 1.0, 2.5)))
        sB.keyframe_insert("location", frame=f)
    sh.keys(gA, lambda t: smoothstep(0.15, 0.4, t) * (1 - smoothstep(1.7, 2.0, t)))
    sh.keys(gB, lambda t: smoothstep(0.95, 1.2, t) * (1 - smoothstep(2.3, 2.7, t)))
    cam = add_camera(ctx, sh.coll, "cam_s01", 100.0, fstop=2.8)
    edge = Vector((g["bb_min"].x * 0.55, g["bb_min"].y * 0.8, H * 0.90))
    tgt1 = Vector((0.0, 0.0, H * 0.52))
    D1 = fit_distance(product_points(ctx), tgt1, dir_from(-24, 6), 85.0, 9 / 16, 0.80)

    def pose(f):
        t = sh.t(f)
        e = smootherstep(seg(t, 0.25, 3.7))
        tgt = edge.lerp(tgt1, e)
        az, el = lerp(-38.0, -24.0, e), lerp(24.0, 6.0, e)
        D = math.exp(lerp(math.log(0.30), math.log(D1), e))
        loc = tgt + dir_from(az + 1.5 * math.sin(t * 0.7), el) * D
        return loc, tgt, lerp(100.0, 85.0, e), (loc - tgt).length, 0.0

    key_camera(cam, sh.all, pose)
    sh.led()


def shot_s02(ctx, sh, m):
    """360° 黑镜台旋身：整机在黑曜石台面上完成一周 ease-in-out 旋身，背光地平线勾出剪影，镜头静中微推。"""
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_s02", (0.004, 0.004, 0.005), (0.012, 0.011, 0.011), (0.03, 0.03, 0.035), 1.0)
    obsidian_floor(sh.coll, rough=0.10)
    horizon_line(sh.coll, y=2.6, z=0.16, strength=5.0)
    center = Vector((0, 0, H * 0.5))
    add_area(sh.coll, "fill_front", center, 10, 15, 2.00, 1.50, 6.0, (1.0, 1.0, 1.0))
    build_cards(sh.coll, center, [
        ("rim_L", -128, 14, 0.90, 0.16, 1.30, 11.0, (0.90, 0.95, 1.0), 6.0),
        ("rim_R", 128, 14, 0.90, 0.16, 1.30, 11.0, (1.0, 1.0, 1.0), 6.0),
        ("top_grad", 0, 82, 0.80, 0.90, 0.60, 2.6, (1.0, 1.0, 1.0), 2.0),
        ("front_low", 0, 4, 1.40, 1.40, 0.10, 0.9, (1.0, 0.98, 0.95), 2.0),
        ("strip_L", -70, 10, 0.80, 0.10, 1.10, 4.0, (1.0, 0.97, 0.93), 6.0),
    ])
    sh.motion_blur = True
    key_rotation(m["root"], sh.all, lambda f: 360.0 * smootherstep(seg(sh.t(f), 0.15, 3.75)), 2)
    cam = add_camera(ctx, sh.coll, "cam_s02", 50.0, fstop=5.6)
    tgt = Vector((0.0, 0.0, H * 0.47))
    D = fit_distance(orbit_points(ctx), tgt, dir_from(0, 7), 50.0, 9 / 16, 0.80)

    def pose(f):
        t = sh.t(f)
        loc = tgt + dir_from(0.0, 7.0) * (D * lerp(1.0, 0.93, smootherstep(t / 4.0)))
        return loc, tgt, 50.0, (loc - tgt).length - 0.12, 0.0

    key_camera(cam, sh.all, pose)
    sh.led()


def shot_s03(ctx, sh, m):
    """0–105° 铰链开门（珠光白）：节拍 0.5s 电磁门锁释放 → 门绕销轴缓入缓出开至 100° → 冷白内光点亮 → 推入桶口。"""
    g = ctx.geo
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_s03", (0.30, 0.34, 0.38), (0.58, 0.64, 0.70), (0.80, 0.84, 0.88), 0.8)
    obsidian_floor(sh.coll, rough=0.22)
    center = Vector((0, 0, H * 0.5))
    add_area(sh.coll, "fill_front", center, 10, 8, 2.00, 1.50, 18.0, (1.0, 1.0, 1.0))
    build_cards(sh.coll, center, [
        ("key_soft", -52, 26, 0.95, 0.50, 1.10, 4.2, (1.0, 0.97, 0.94), 2.5),
        ("strip_R", 72, 12, 0.80, 0.14, 1.20, 6.0, (0.92, 0.96, 1.0), 6.0),
        ("rim_L", -140, 18, 0.85, 0.14, 1.20, 7.0, (1.0, 1.0, 1.0), 6.0),
        ("top_grad", 0, 78, 0.85, 0.90, 0.60, 2.4, (1.0, 1.0, 1.0), 2.0),
        ("flag", "neg_R", 30, 6, 0.60, 0.45, 1.10),
    ])
    inner = add_point(sh.coll, "drum_inner", g["drum_c"] + Vector((0, -0.02, 0.03)), 0.0, (0.85, 0.93, 1.0), 0.03)
    sh.light_keys(inner, lambda t: 1.1 * smoothstep(0.6, 1.6, t))
    door_angle(sh, m, lambda t: ctx.args.door_open_deg * smootherstep(seg(t, 0.55, 2.0)))
    cam = add_camera(ctx, sh.coll, "cam_s03", 40.0, fstop=4.0)
    tgt0 = Vector((0.0, 0.0, H * 0.5))
    D0 = fit_distance(product_points(ctx), tgt0, dir_from(32, 10), 40.0, 9 / 16, 0.80)
    tgt1 = Vector((g["drum_c"].x, g["y_mouth"], g["drum_c"].z))

    def pose(f):
        t = sh.t(f)
        e = smootherstep(seg(t, 1.45, 3.0))
        tgt = tgt0.lerp(tgt1, e)
        D = math.exp(lerp(math.log(D0), math.log(0.42), e))
        # 收于右前 28°：门向观者左侧摆开至 100° 后位于 40mm 竖幅半视角（14°）之外，不遮挡桶口
        loc = tgt + dir_from(lerp(32.0, 28.0, e), lerp(10.0, 6.0, e)) * D
        return loc, tgt, 40.0, (loc - tgt).length, 0.0

    key_camera(cam, sh.all, pose)
    sh.led()


def shot_s04(ctx, sh, m):
    """不锈钢内桶微距：镜头潜入敞开的桶口，24mm 超近距 f/2 浅景深，内桶慢转，三条同色提升筋掠过画面。"""
    g = ctx.geo
    ctx.scene.world = make_world("W_s04", (0.001, 0.001, 0.0012), (0.004, 0.004, 0.005), (0.008, 0.008, 0.010), 1.0)
    door_angle(sh, m, lambda t: ctx.args.door_open_deg)
    drum_spin(sh, m)
    c, R = g["drum_c"], g["drum_R"]
    mouth = Vector((c.x, g["y_mouth"], c.z))
    add_area(sh.coll, "mouth_key", c, 0, 0, 0, 0.05, 0.07, (0.90, 0.95, 1.0), glossy=True,
                      pos=mouth + Vector((-0.04, -0.035, 0.06)))
    add_area(sh.coll, "mouth_fill", c, 0, 0, 0, 0.06, 0.03, (1.0, 0.97, 0.93), glossy=True,
                      pos=mouth + Vector((0.05, -0.04, -0.05)))
    add_point(sh.coll, "drum_back", Vector((c.x, g["y_back"] - 0.03, c.z + 0.02)), 0.04, (0.80, 0.90, 1.0), 0.02)
    cam = add_camera(ctx, sh.coll, "cam_s04", 24.0, fstop=8.0)
    depth = g["y_back"] - g["y_mouth"]

    def pose(f):
        t = sh.t(f)
        e = smootherstep(t / 3.0)
        phi = math.radians(lerp(205.0, 236.0, e))
        rc = 0.42 * R
        loc = Vector((c.x + rc * math.cos(phi), lerp(g["y_mouth"] - 0.03, g["y_mouth"] + 0.004, e),
                      c.z + rc * math.sin(phi)))
        tp = phi + math.radians(160.0)
        tgt = Vector((c.x + 0.80 * R * math.cos(tp), g["y_mouth"] + lerp(0.40, 0.55, e) * depth,
                      c.z + 0.80 * R * math.sin(tp)))
        return loc, tgt, 24.0, (loc - tgt).length * lerp(0.85, 1.0, e), math.radians(lerp(-6.0, 4.0, e))

    key_camera(cam, sh.all, pose)
    sh.led()


def shot_s05(ctx, sh, m):
    """进水 · 200 rpm 直驱柔洗：触控启动 → 门玻璃渐隐透视 → 水位上升 → 正转 200 rpm → 停 → 反转（运动模糊）。"""
    g = ctx.geo
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_s05", (0.004, 0.004, 0.005), (0.012, 0.011, 0.011), (0.03, 0.03, 0.035), 1.0)
    obsidian_floor(sh.coll, rough=0.14)
    center = Vector((0, 0, H * 0.5))
    add_area(sh.coll, "fill_front", center, 10, 15, 2.00, 1.50, 6.0, (1.0, 1.0, 1.0))
    build_cards(sh.coll, center, [
        ("key_top", -30, 48, 0.90, 0.60, 0.80, 3.4, (0.95, 0.98, 1.0), 2.5),
        ("rim_aqua_L", -135, 16, 0.85, 0.14, 1.20, 9.0, (0.55, 0.88, 1.0), 6.0),
        ("rim_R", 135, 16, 0.85, 0.14, 1.20, 6.0, (0.90, 0.96, 1.0), 6.0),
        ("door_glint", 0, -4, 1.0, 1.2, 0.12, 1.0, (0.92, 0.98, 1.0), 2.0),
        ("flag", "neg_R", 32, 6, 0.6, 0.45, 1.1),
    ])
    sh.motion_blur = True
    drum_spin(sh, m)
    door_xray(ctx, m, sh.all, lambda f: smoothstep(0.3, 1.2, sh.t(f)))
    water, full, wW = water_body(ctx, sh.coll, 0.04, 0.40)
    for f in sh.all:
        t = sh.t(f)
        full.value = smoothstep(0.3, 1.5, t)
        full.keyframe_insert("value", frame=f)
        om = omega_profile("S05", t)
        water.rotation_euler = (0.0, math.radians(-7.0 * om / OMEGA_WASH), 0.0)
        water.keyframe_insert("rotation_euler", frame=f)
    sh.keys(wW, lambda t: t * 1.6)
    inner = add_point(sh.coll, "drum_inner", g["drum_c"] + Vector((0, 0.0, g["drum_R"] * 0.6)), 0.0, (0.60, 0.90, 1.0), 0.03)
    sh.light_keys(inner, lambda t: 2.4 * smoothstep(0.4, 1.2, t))
    cam = add_camera(ctx, sh.coll, "cam_s05", 85.0, fstop=4.0)
    tgt = front_target(ctx) + Vector((0, 0, 0.01))

    def pose(f):
        t = sh.t(f)
        e = smootherstep(t / 4.0)
        loc = tgt + dir_from(lerp(0.0, -4.0, e), lerp(3.0, 2.0, e)) * lerp(1.45, 1.22, e)
        foc = (loc - tgt).length + lerp(0.0, 0.10, smoothstep(0.6, 1.6, t))
        return loc, tgt, 85.0, foc, 0.0

    key_camera(cam, sh.all, pose)
    sh.led()


def shot_s06(ctx, sh, m):
    """单脱 0:06（音乐 Drop）：彩屏微距点选单脱 → 甩镜拉出 → 透视排水 → 离心升速光轨爆发 + 节拍微震。"""
    g = ctx.geo
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_s06", (0.14, 0.16, 0.19), (0.28, 0.32, 0.36), (0.44, 0.48, 0.54), 0.75)
    obsidian_floor(sh.coll, rough=0.18)
    horizon_line(sh.coll, y=2.4, z=0.30, strength=4.0, color=(0.70, 0.92, 1.0))
    center = Vector((0, 0, H * 0.5))
    add_area(sh.coll, "fill_front", center, 10, 10, 2.00, 1.50, 14.0, (1.0, 1.0, 1.0))
    build_cards(sh.coll, center, [
        ("key_top", 20, 50, 0.90, 0.60, 0.80, 3.0, (0.95, 0.98, 1.0), 2.5),
        ("rim_ice_L", -135, 14, 0.85, 0.14, 1.20, 10.0, (0.70, 0.92, 1.0), 6.0),
        ("rim_ice_R", 135, 14, 0.85, 0.14, 1.20, 10.0, (0.70, 0.92, 1.0), 6.0),
        ("door_glint", 0, -4, 1.0, 1.2, 0.12, 1.2, (0.92, 0.98, 1.0), 2.0),
        ("flag", "neg_L", -30, 6, 0.6, 0.45, 1.1),
    ])
    sh.motion_blur = True
    drum_spin(sh, m)
    door_xray(ctx, m, sh.all, lambda f: smoothstep(0.8, 1.3, sh.t(f)))
    water, full, wW = water_body(ctx, sh.coll, 0.03, 0.40, "water_drain")
    for f in sh.all:
        full.value = 1.0 - smoothstep(1.2, 2.2, sh.t(f))
        full.keyframe_insert("value", frame=f)
    sh.keys(wW, lambda t: t * 2.2)
    streak, sg = centrifugal_streaks(ctx, sh.coll)
    sh.keys(sg, lambda t: min(1.0, abs(omega_profile("S06", t)) / OMEGA_SPIN) ** 1.3)
    inner = add_point(sh.coll, "drum_inner", g["drum_c"] + Vector((0, 0.0, g["drum_R"] * 0.6)), 0.0, (0.70, 0.92, 1.0), 0.03)
    sh.light_keys(inner, lambda t: 2.8 * smoothstep(0.9, 1.4, t))
    cam = add_camera(ctx, sh.coll, "cam_s06", 100.0, fstop=3.2)
    led_c = ctx.led_disc["center"]
    tgt_full = front_target(ctx)

    def pose(f):
        t = sh.t(f)
        e = ease_in_out_back(seg(t, 0.6, 1.25), 1.1)
        tgt = led_c.lerp(tgt_full, clamp01(e))
        D = lerp(0.95, 1.30, e)
        lens = lerp(100.0, 60.0, clamp01(e))
        D *= lerp(1.0, 0.91, smootherstep(seg(t, 1.25, 4.0)))
        az, el = lerp(-10.0, 0.0, clamp01(e)), lerp(6.0, 3.0, clamp01(e))
        roll = math.radians(lerp(-3.0, 0.0, clamp01(e)) + 5.0 * math.sin(math.pi * clamp01(e)) * (1 - clamp01(e)))
        shake = Vector((0, 0, 0))
        for tb in (2.0, 2.5, 3.0, 3.5):
            k = pulse(t, tb, 14.0) * 0.0025 * smoothstep(2.0, 2.6, t)
            shake += Vector((math.sin(t * 91.0) * k, 0.0, math.cos(t * 77.0) * k))
        loc = tgt + dir_from(az, el) * D + shake
        return loc, tgt, lens, (loc - tgt).length, roll

    key_camera(cam, sh.all, pose)
    sh.led()


def shot_s07(ctx, sh, m):
    """95℃ 高温 · 巴氏除菌：彩屏 加热 0:38 → 程序键切换 顽渍 0:53；桶底后部 PTC 琥珀光起，热浪体积翻涌上升。"""
    g = ctx.geo
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_s07", (0.004, 0.004, 0.005), (0.012, 0.011, 0.011), (0.03, 0.03, 0.035), 1.0)
    obsidian_floor(sh.coll, rough=0.16)
    center = Vector((0, 0, H * 0.5))
    add_area(sh.coll, "fill_front", center, 10, 15, 2.00, 1.50, 6.0, (1.0, 1.0, 1.0))
    gains = build_cards(sh.coll, center, [
        ("rim_amber_L", -140, 18, 0.85, 0.16, 1.20, 9.0, (1.0, 0.62, 0.30), 6.0),
        ("rim_R", 135, 14, 0.85, 0.12, 1.20, 4.0, (1.0, 0.92, 0.85), 6.0),
        ("key_low", 40, 8, 0.90, 0.50, 0.60, 2.0, (1.0, 0.90, 0.80), 2.5),
        ("top_grad", 0, 80, 0.85, 0.90, 0.60, 1.4, (1.0, 0.95, 0.90), 2.0),
        ("flag", "neg_F", 0, 4, 1.2, 0.6, 0.3),
    ])
    sh.keys(gains["rim_amber_L"], lambda t: 0.4 + 0.6 * smoothstep(0.2, 1.5, t))
    sh.motion_blur = True
    sh.shutter = 0.35
    drum_spin(sh, m)
    door_xray(ctx, m, sh.all, lambda f: 1.0)
    water, full, wW = water_body(ctx, sh.coll, 0.05, 0.36, "water_hot")
    full.value = 1.0
    sh.keys(wW, lambda t: t * 2.6)
    vol, vg, vW, vLoc = heat_volume(ctx, sh.coll)
    sh.keys(vg, lambda t: smoothstep(0.2, 1.6, t) * (1.0 + 0.08 * math.sin(t * 6.0)))
    sh.keys(vW, lambda t: t * 0.55)
    for f in sh.all:
        key_socket(vLoc, f, (0.0, 0.0, -sh.t(f) * 0.9))
    c, R = g["drum_c"], g["drum_R"]
    heater = add_area(sh.coll, "ptc_wash", c, 0, 0, 0, 0.06, 0.0, (1.0, 0.42, 0.12), glossy=True,
                      pos=Vector((c.x, g["y_back"] - 0.02, c.z - 0.70 * R)))
    heater.rotation_mode = "QUATERNION"
    heater.rotation_quaternion = Vector((0, -0.4, 1.0)).normalized().to_track_quat("-Z", "Y")
    sh.light_keys(heater, lambda t: 9.0 * smoothstep(0.2, 1.4, t) * (1.0 + 0.05 * math.sin(t * 9.0)))
    glow = add_point(sh.coll, "heat_core", c + Vector((0, 0.02, -0.3 * R)), 0.0, (1.0, 0.50, 0.16), 0.03)
    sh.light_keys(glow, lambda t: 3.2 * smoothstep(0.4, 1.8, t))
    cam = add_camera(ctx, sh.coll, "cam_s07", 70.0, fstop=2.8)
    tgt0 = Vector((0.0, 0.0, H * 0.48))
    D0 = fit_distance(product_points(ctx), tgt0, dir_from(34, 2), 70.0, 9 / 16, 0.88)
    tgt1 = front_target(ctx)
    D1 = 0.272 / 0.86 / (2 * 10.125 / 70.0) * (g["door_size"] / 0.272)

    def pose(f):
        t = sh.t(f)
        e = smootherstep(seg(t, 0.0, 3.8))
        tgt = tgt0.lerp(tgt1, e)
        D = math.exp(lerp(math.log(D0), math.log(D1), e))
        loc = tgt + dir_from(lerp(34.0, 9.0, e), lerp(2.0, 4.0, e)) * D
        fd = (loc - tgt).length + lerp(0.0, (g["drum_c"].y - g["y_front"]), smoothstep(1.4, 2.6, t))
        return loc, tgt, 70.0, fd, 0.0

    key_camera(cam, sh.all, pose)
    sh.led()


def shot_s08(ctx, sh, m):
    """PTC 热风烘干：单烘键 2H → 4H → 6H → 2H；上半壳幽灵剖视，金色热风沿真实风道流经门内侧入桶、后上方排出。"""
    g = ctx.geo
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_s08", (0.14, 0.16, 0.19), (0.28, 0.31, 0.35), (0.44, 0.47, 0.52), 0.75)
    obsidian_floor(sh.coll, rough=0.20)
    center = Vector((0, 0, H * 0.5))
    add_area(sh.coll, "fill_front", center, 10, 10, 2.00, 1.50, 14.0, (1.0, 1.0, 1.0))
    build_cards(sh.coll, center, [
        ("key_soft", -50, 34, 0.95, 0.50, 1.00, 3.2, (1.0, 0.96, 0.90), 2.5),
        ("rim_gold_R", 138, 18, 0.85, 0.14, 1.20, 8.0, (1.0, 0.82, 0.52), 6.0),
        ("rim_L", -140, 18, 0.85, 0.14, 1.20, 5.0, (0.92, 0.96, 1.0), 6.0),
        ("top_grad", 0, 80, 0.85, 0.90, 0.60, 1.8, (1.0, 0.98, 0.95), 2.0),
    ])
    sh.motion_blur = True
    sh.shutter = 0.3
    drum_spin(sh, m)
    shell_ghost(ctx, m, sh.all, lambda f: 0.82 * smoothstep(0.2, 1.0, sh.t(f)),
                z_cut=g["drum_c"].z - 0.01)
    door_xray(ctx, m, sh.all, lambda f: 0.75 * smoothstep(0.2, 1.0, sh.t(f)))
    obs, ag, flow = airflow_ribbons(ctx, sh.coll)
    sh.keys(ag, lambda t: smoothstep(0.4, 1.2, t))
    sh.keys(flow, lambda t: t * 2.4)
    ptc = add_point(sh.coll, "ptc_glow", g["P"](PTC_MM), 0.0, (1.0, 0.62, 0.22), 0.012)
    sh.light_keys(ptc, lambda t: 1.6 * smoothstep(0.3, 1.0, t))
    cam = add_camera(ctx, sh.coll, "cam_s08", 50.0, fstop=4.0)
    tgt = Vector((0.0, g["drum_c"].y * 0.5, H * 0.60))
    D = fit_distance(product_points(ctx), tgt, dir_from(-38, 32), 50.0, 9 / 16, 0.88)

    def pose(f):
        t = sh.t(f)
        e = smootherstep(t / 4.0)
        loc = tgt + dir_from(lerp(-38.0, -56.0, e), lerp(32.0, 25.0, e)) * D * lerp(1.0, 0.92, e)
        return loc, tgt, 50.0, (loc - tgt).length, 0.0

    key_camera(cam, sh.all, pose)
    sh.led()


def shot_s09(ctx, sh, m):
    """UV-C 270–280 nm：全场压暗，盛水筒上方风机旁模块点亮（启辉三闪），蓝紫光锥前倾 25° 射入旋转内桶，粒子逐个消散。"""
    g = ctx.geo
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_s09", (0.002, 0.002, 0.0035), (0.006, 0.006, 0.009), (0.014, 0.014, 0.020), 1.0)
    obsidian_floor(sh.coll, rough=0.14)
    center = Vector((0, 0, H * 0.5))
    add_area(sh.coll, "fill_front", center, 10, 15, 2.00, 1.50, 2.5, (0.92, 0.94, 1.0))
    build_cards(sh.coll, center, [
        ("rim_violet_L", -138, 18, 0.85, 0.14, 1.20, 7.0, (0.55, 0.45, 1.0), 6.0),
        ("rim_violet_R", 138, 18, 0.85, 0.14, 1.20, 6.0, (0.45, 0.55, 1.0), 6.0),
        ("top_grad", 0, 80, 0.85, 0.90, 0.60, 0.8, (0.85, 0.85, 1.0), 2.0),
        ("door_glint", 0, -4, 1.0, 1.2, 0.12, 0.6, (0.85, 0.85, 1.0), 2.0),
    ])
    sh.motion_blur = True
    sh.shutter = 0.3
    drum_spin(sh, m)
    shell_ghost(ctx, m, sh.all, lambda f: 0.70, z_cut=g["drum_c"].z + 0.55 * g["drum_R"], edge_keep=0.45)
    door_xray(ctx, m, sh.all, lambda f: 1.0)
    uv = uvc_rig(ctx, sh.coll)

    def uv_level(t):
        strike = 0.0
        for t0, w in ((0.30, 0.05), (0.38, 0.05), (0.46, 0.06)):
            strike = max(strike, 1.0 - smoothstep(t0, t0 + w, t) if t >= t0 else 0.0)
        steady = smoothstep(0.55, 0.75, t)
        beat = 1.0 + 0.12 * pulse(t % 0.5 if t > 0.5 else 1.0, 0.0, 10.0)
        return max(strike * 0.8, steady * beat)

    sh.keys(uv["lens_gain"], uv_level)
    sh.keys(uv["beam_gain"], lambda t: uv_level(t))
    sh.keys(uv["beam_w"], lambda t: t * 1.2)
    sh.light_keys(uv["spot"], lambda t: 6.0 * uv_level(t))
    motes, kill, mg = sterilize_motes(ctx, sh.coll)
    sh.keys(mg, lambda t: smoothstep(0.1, 0.6, t))
    sh.keys(kill, lambda t: smoothstep(1.0, 3.6, t))
    cam = add_camera(ctx, sh.coll, "cam_s09", 50.0, fstop=3.2)
    tgt = g["drum_c"].lerp(g["uv_pos"], 0.35)
    tgt.y = lerp(g["y_front"], g["drum_c"].y, 0.4)
    pts = [g["uv_pos"]] + [Vector((g["door_c"].x + g["door_R"] * math.cos(a), g["y_front"],
                                   g["door_c"].z + g["door_R"] * math.sin(a))) for a in np.linspace(0, 2 * math.pi, 12)]
    D = fit_distance(pts, tgt, dir_from(24, 20), 50.0, 9 / 16, 0.86)

    def pose(f):
        t = sh.t(f)
        e = smootherstep(t / 4.0)
        loc = tgt + dir_from(lerp(24.0, 15.0, e), lerp(20.0, 16.0, e)) * D * lerp(1.04, 0.94, e)
        return loc, tgt, 50.0, (loc - g["drum_c"]).length, 0.0

    key_camera(cam, sh.all, pose)
    sh.led()


def clone_machine(ctx, m, coll, suffix):
    """实例化克隆整机层级（共享 648 万面网格数据，不复制几何）。"""
    mp = {}
    order = [m["root"], m["door_pivot"], m["drum_pivot"]] + machine_objects(m)
    for ob in order:
        nob = ob.copy()
        nob.name = ob.name + "_" + suffix
        coll.objects.link(nob)
        mp[ob] = nob
    for ob, nob in mp.items():
        if ob.parent in mp:
            nob.parent = mp[ob.parent]
            nob.matrix_parent_inverse = ob.matrix_parent_inverse.copy()
    nm = dict(root=mp[m["root"]], door_pivot=mp[m["door_pivot"]], drum_pivot=mp[m["drum_pivot"]],
              body=mp[m["body"]], door=mp.get(m.get("door")), drum=mp.get(m.get("drum")),
              extras=[mp[o] for o in m.get("extras", [])], coll=coll)
    return nm


def shot_s10(ctx, sh, m):
    """双色同框落版：银灰前左 / 珠光白后右梯次站位，摇臂下降收于平视，彩屏 En + 可以开门 + 三连蜂鸣，3.0s 后定格。"""
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_s10", (0.30, 0.34, 0.38), (0.58, 0.64, 0.70), (0.80, 0.84, 0.88), 0.8)
    obsidian_floor(sh.coll, rough=0.22)
    hl, hg = horizon_line(sh.coll, y=3.2, z=0.30, strength=5.0, color=(0.95, 0.96, 1.0))
    sh.keys(hg, lambda t: smoothstep(0.0, 1.2, t))
    w = clone_machine(ctx, m, sh.coll, "white")
    apply_variant(ctx, m, "grey")
    apply_variant(ctx, w, "white")
    m["root"].location = (-0.18, -0.10, 0.0)
    m["root"].rotation_euler = (0.0, 0.0, math.radians(-10.0))
    w["root"].location = (0.21, 0.17, 0.0)
    w["root"].rotation_euler = (0.0, 0.0, math.radians(-10.0))
    bpy.context.view_layer.update()
    pts = []
    for r in (m["root"], w["root"]):
        M = r.matrix_world
        for c in product_points(ctx):
            pts.append(M @ c)
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), 0.0))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    mid = (mn + mx) * 0.5
    add_area(sh.coll, "fill_front", Vector((mid.x, mid.y, H * 0.5)), 10, 8, 2.40, 1.80, 18.0, (1.0, 1.0, 1.0))
    build_cards(sh.coll, Vector((mid.x, mid.y, H * 0.5)), [
        ("key_top", -20, 60, 1.10, 1.20, 0.80, 3.0, (1.0, 0.98, 0.96), 2.0),
        ("rim_cool_L", -130, 16, 1.10, 0.18, 1.40, 9.0, (0.86, 0.93, 1.0), 6.0),
        ("rim_warm_R", 130, 16, 1.10, 0.18, 1.40, 8.0, (1.0, 0.95, 0.88), 6.0),
        ("door_glint", -25, -4, 1.4, 1.6, 0.14, 1.0, (1.0, 0.98, 0.95), 2.0),
        ("flag", "neg_R", 40, 6, 0.8, 0.5, 1.1),
    ], k=1.25)
    cam = add_camera(ctx, sh.coll, "cam_s10", 60.0, fstop=6.3)
    tgt = Vector((mid.x, mid.y, H * 0.5 + 0.10))
    corners = bbox_corners(mn, mx)
    D1 = max(fit_distance(corners, tgt, dir_from(az, el), 60.0, 9 / 16, 0.92) for az, el in ((-26, 7), (-30, 12)))

    def pose(f):
        t = sh.t(f)
        e = ease_out_cubic(seg(t, 0.0, 3.0))
        az, el = lerp(-42.0, -26.0, e), lerp(30.0, 7.0, e)
        D = D1 * lerp(1.18, 1.0, e)
        loc = tgt + dir_from(az, el) * D
        return loc, tgt, lerp(50.0, 60.0, e), (loc - tgt).length, 0.0

    key_camera(cam, sh.all, pose)
    sh.led()


def _setup_white_spot_studio(ctx, sh, name):
    """纯白明亮棚拍布光：高亮度浅冷灰世界光 + 18W/14W 正面柔光补光，保证珍珠纯白漆面通透不发灰。"""
    H = TARGET_HEIGHT
    ctx.scene.world = make_world("W_" + name, (0.36, 0.40, 0.44), (0.66, 0.70, 0.75), (0.88, 0.90, 0.93), 0.90)
    obsidian_floor(sh.coll, rough=0.22)
    center = Vector((0, 0, H * 0.5))
    add_area(sh.coll, "fill_front", center, 8, 10, 2.00, 1.50, 18.0, (1.0, 1.0, 1.0))
    add_area(sh.coll, "fill_front_L", center, -26, 12, 1.80, 1.30, 14.0, (0.98, 0.99, 1.0))
    build_cards(sh.coll, center, [
        ("key_soft", -48, 28, 0.95, 0.55, 1.15, 4.6, (1.0, 0.99, 0.98), 2.5),
        ("strip_R", 68, 14, 0.85, 0.16, 1.25, 6.2, (0.95, 0.98, 1.0), 5.0),
        ("rim_L", -138, 18, 0.85, 0.14, 1.20, 7.2, (1.0, 1.0, 1.0), 5.0),
        ("top_grad", 0, 80, 0.85, 0.95, 0.65, 2.8, (1.0, 1.0, 1.0), 2.0),
    ])


def shot_spot_fl34(ctx, sh, m):
    """纯白抽检 · 前左 3/4 视图：核查左侧门框铰链饰盖、侧面零水波纹、彩屏零重影及纯白漆面通透度。"""
    H = TARGET_HEIGHT
    _setup_white_spot_studio(ctx, sh, "spot_fl34")
    cam = add_camera(ctx, sh.coll, "cam_spot_fl34", 50.0, fstop=8.0)
    tgt = Vector((0.0, 0.0, H * 0.49))
    D = fit_distance(product_points(ctx), tgt, dir_from(-34.0, 10.0), 50.0, 9 / 16, 0.78)
    loc = tgt + dir_from(-34.0, 10.0) * D
    key_camera(cam, sh.all, lambda f: (loc, tgt, 50.0, (loc - tgt).length, 0.0))
    sh.led()


def shot_spot_front(ctx, sh, m):
    """纯白抽检 · 正视图：核查彩屏 100% 零重影、纯白机身亮度与门圈对称度。"""
    H = TARGET_HEIGHT
    _setup_white_spot_studio(ctx, sh, "spot_front")
    cam = add_camera(ctx, sh.coll, "cam_spot_front", 65.0, fstop=8.0)
    tgt = Vector((0.0, 0.0, H * 0.49))
    D = fit_distance(product_points(ctx), tgt, dir_from(0.0, 3.0), 65.0, 9 / 16, 0.80)
    loc = tgt + dir_from(0.0, 3.0) * D
    key_camera(cam, sh.all, lambda f: (loc, tgt, 65.0, (loc - tgt).length, 0.0))
    sh.led()


def shot_spot_open(ctx, sh, m):
    """纯白抽检 · 100° 开门视图：核查门内壳、卡簧/铰链、不锈钢内桶与 3 条白色提升筋。"""
    g = ctx.geo
    H = TARGET_HEIGHT
    _setup_white_spot_studio(ctx, sh, "spot_open")
    add_point(sh.coll, "drum_inner", g["drum_c"] + Vector((0, -0.02, 0.03)), 1.1, (0.88, 0.94, 1.0), 0.03)
    door_angle(sh, m, lambda t: ctx.args.door_open_deg)
    cam = add_camera(ctx, sh.coll, "cam_spot_open", 40.0, fstop=8.0)
    tgt = Vector((0.0, 0.0, H * 0.49))
    D = fit_distance(product_points(ctx), tgt, dir_from(30.0, 10.0), 40.0, 9 / 16, 0.76)
    loc = tgt + dir_from(30.0, 10.0) * D
    key_camera(cam, sh.all, lambda f: (loc, tgt, 40.0, (loc - tgt).length, 0.0))
    sh.led()


SHOT_FUNCS = {"S01": shot_s01, "S02": shot_s02, "S03": shot_s03, "S04": shot_s04, "S05": shot_s05,
              "S06": shot_s06, "S07": shot_s07, "S08": shot_s08, "S09": shot_s09, "S10": shot_s10,
              "SPOT_FL34": shot_spot_fl34, "SPOT_FRONT": shot_spot_front, "SPOT_OPEN": shot_spot_open}

# =============================================================================
# 15. 渲染设置 / 断点续渲 / QA / 封装 / 清理
# =============================================================================
def setup_device(ctx):
    sc = ctx.scene
    sc.render.engine = "CYCLES"
    if getattr(ctx, "device", None):
        sc.cycles.device = "CPU" if ctx.device == "CPU" else "GPU"
        return ctx.device
    order = {"auto": ["OPTIX", "CUDA"], "optix": ["OPTIX"], "cuda": ["CUDA"], "cpu": []}[ctx.args.device]
    try:
        cp = bpy.context.preferences.addons["cycles"].preferences
    except KeyError:
        cp, order = None, []
    for t in order:
        try:
            cp.compute_device_type = t
        except (TypeError, ValueError):
            continue
        if hasattr(cp, "refresh_devices"):
            cp.refresh_devices()
        else:
            cp.get_devices()
        devs = [d for d in cp.devices if d.type == t]
        if not devs:
            continue
        for d in cp.devices:
            d.use = d.type == t
        sc.cycles.device = "GPU"
        ctx.device = t
        log("Cycles 设备：%s → %s" % (t, ", ".join(d.name for d in devs)))
        return t
    sc.cycles.device = "CPU"
    ctx.device = "CPU"
    log("[warn] 未检测到 GPU，退回 CPU 渲染（会非常慢）")
    return "CPU"


def setup_render(ctx, sh):
    sc, a = ctx.scene, ctx.args
    Q = QUALITY[a.quality]
    dev = setup_device(ctx)
    c = sc.cycles
    samples = a.samples or int(round(Q["samples"] * SHOT_SAMPLE_MUL.get(sh.id, 1.0)))
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = Q["thresh"]
    c.adaptive_min_samples = 0
    tl = Q["tlimit"] if a.time_limit < 0 else a.time_limit
    sset(c, "time_limit", tl)
    if a.denoiser == "off":
        c.use_denoising = False
    else:
        c.use_denoising = True
        want = "OPTIX" if (a.denoiser == "optix" and dev == "OPTIX") else "OPENIMAGEDENOISE"
        sset(c, "denoiser", want)
        sset(c, "denoising_input_passes", "RGB_ALBEDO_NORMAL")
        sset(c, "denoising_prefilter", "ACCURATE")
        sset(c, "denoising_quality", "HIGH" if a.quality == "final" else "BALANCED")
        sset(c, "denoising_use_gpu", dev != "CPU")
    mb, db, gb, tb = Q["bounces"]
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces, c.transmission_bounces = mb, db, gb, tb
    c.volume_bounces = 1 if sh.id in ("S07", "S09") else 0
    c.transparent_max_bounces = Q["transp"]
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.blur_glossy = 0.6
    c.sample_clamp_direct = 0.0
    c.sample_clamp_indirect = 5.0
    sset(c, "use_light_tree", True)
    sset(c, "volume_step_rate", Q["vol_rate"])
    sset(c, "volume_max_steps", 256)
    sset(c, "use_auto_tile", True)
    sset(c, "tile_size", 2048)
    sset(c, "texture_limit_render", "4096")
    c.seed = 9
    sset(c, "use_animated_seed", True)
    r = sc.render
    r.use_persistent_data = True
    r.film_transparent = False
    r.resolution_x, r.resolution_y = 1080, 1920
    r.resolution_percentage = max(1, min(100, a.res_scale or Q["res"]))
    r.pixel_aspect_x = r.pixel_aspect_y = 1.0
    r.fps, r.fps_base = a.fps, 1.0
    r.use_motion_blur = bool(sh.motion_blur)
    sset(r, "motion_blur_shutter", sh.shutter)
    r.use_simplify = False
    sset(r, "filter_size", 1.2)
    ims = r.image_settings
    ims.file_format = "PNG"
    ims.color_mode = "RGB"
    ims.color_depth = "8"
    ims.compression = 15
    vs = sc.view_settings
    sc.display_settings.display_device = "sRGB"
    if not sset(vs, "view_transform", "AgX"):
        sset(vs, "view_transform", "Filmic")
    for lk in (a.look, a.look.replace("AgX - ", ""), "None"):
        try:
            vs.look = lk
            break
        except TypeError:
            continue
    vs.exposure = a.exposure
    vs.gamma = 1.0
    sc.frame_start, sc.frame_end = 1, sh.frames
    log("渲染设置[%s/%s]：1080x1920@%d%%  %dfps  samples=%d  阈值=%.3f  时限=%.0fs  运动模糊=%s  色彩=%s/%s" % (
        sh.id, a.quality, r.resolution_percentage, a.fps, c.samples, c.adaptive_threshold, tl,
        "on" if r.use_motion_blur else "off", vs.view_transform, vs.look))


def png_complete(path):
    try:
        if os.path.getsize(path) < 1024:
            return False
        with open(path, "rb") as fh:
            if fh.read(8) != b"\x89PNG\r\n\x1a\n":
                return False
            fh.seek(-12, os.SEEK_END)
            return b"IEND" in fh.read(12)
    except OSError:
        return False


def render_still(ctx, final):
    os.makedirs(os.path.dirname(final), exist_ok=True)
    tmp = final[:-4] + ".partial.png"
    bpy.ops.render.render(write_still=False)
    bpy.data.images["Render Result"].save_render(filepath=tmp, scene=ctx.scene)
    os.replace(tmp, final)


def qa_frame(ctx, path):
    try:
        img = bpy.data.images.load(path, check_existing=False)
        sset(img.colorspace_settings, "name", "Non-Color")
        px = np.empty(img.size[0] * img.size[1] * img.channels, np.float32)
        img.pixels.foreach_get(px)
        ch = img.channels
        bpy.data.images.remove(img)
    except RuntimeError as e:
        log("  [qa] 读取失败 %s" % e)
        return
    rgb = px.reshape(-1, ch)[:, :3]
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    rec = dict(file=os.path.relpath(path, ctx.out), mean=round(float(lum.mean()), 4),
               p99=round(float(np.percentile(lum, 99)), 4), clip=round(float((rgb.max(-1) >= 0.995).mean()), 5))
    ctx.qa.append(rec)
    log("  [qa] mean=%.3f p99=%.3f clip=%.4f%s" % (rec["mean"], rec["p99"], rec["clip"],
                                                 "  ⚠ 高光削顶" if rec["clip"] > 0.03 else ""))


def shot_dir(ctx, sid):
    return os.path.join(ctx.out, "shots", sid)


def rendered_frames(ctx, sid, total):
    d = shot_dir(ctx, sid)
    return [f for f in range(1, total + 1) if png_complete(os.path.join(d, "%s_%04d.png" % (sid, f)))]


def render_shot(ctx, sh):
    a = ctx.args
    step = a.frame_step or QUALITY[a.quality]["step"]
    last = sh.hold_frame or sh.frames
    frames = parse_frames(a.frames, last, step, must=(1, last))
    out_dir = shot_dir(ctx, sh.id)
    os.makedirs(out_dir, exist_ok=True)
    if a.save_blend:
        bp = os.path.join(ctx.out, "blend", sh.id + ".blend")
        os.makedirs(os.path.dirname(bp), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=bp, copy=True, compress=False)
        log("场景已保存 %s" % bp)
    if a.dry_run:
        log("dry-run：%s 跳过渲染（%d 帧）" % (sh.id, len(frames)))
        return
    todo = [f for f in frames if a.force or not png_complete(os.path.join(out_dir, "%s_%04d.png" % (sh.id, f)))]
    log("%s：计划 %d 帧（步长 %d%s），已完成 %d，待渲 %d" % (
        sh.id, len(frames), step, "，定格于第 %d 帧" % last if sh.hold_frame else "", len(frames) - len(todo), len(todo)))
    t0, n = time.time(), 0
    for f in todo:
        final = os.path.join(out_dir, "%s_%04d.png" % (sh.id, f))
        ctx.scene.frame_set(f)
        sh.apply_frame(f)
        tf = time.time()
        render_still(ctx, final)
        n += 1
        avg = (time.time() - t0) / n
        log("  %s %04d/%04d  %.1fs  均速 %.1fs/帧  剩余 %.1f 分钟" % (
            sh.id, f, sh.frames, time.time() - tf, avg, avg * (len(todo) - n) / 60.0))
        if n == 1 or f == todo[-1]:
            qa_frame(ctx, final)
        with open(os.path.join(ctx.out, "logs", "progress_%s.json" % sh.id), "w") as fh:
            json.dump(dict(shot=sh.id, done=n, todo=len(todo), avg_sec=avg, last=f), fh)


def write_manifest(ctx):
    a = ctx.args
    shots = []
    for s in SHOTS:
        total = int(round(s["dur"] * a.fps))
        hold = int(round(s["hold"] * a.fps)) + 1 if s.get("hold") is not None else None
        shots.append(dict(id=s["id"], name=s["name"], start=s["start"], dur=s["dur"], frames=total,
                          variant=s["variant"], hold_frame=hold, rendered=rendered_frames(ctx, s["id"], total)))
    man = dict(title="0.9kg 紧凑型全自动滚筒洗衣机 · 光的刻度", fps=a.fps, bpm=BPM, total_dur=TOTAL_DUR,
               width=1080, height=1920, quality=a.quality, shots=shots,
               generated=time.strftime("%Y-%m-%d %H:%M:%S"))
    p = os.path.join(ctx.out, "shots", "manifest.json")
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(man, fh, ensure_ascii=False, indent=1)
    log("manifest → %s" % p)
    return man


def concat_list(entries, fps, path):
    """entries: [(png, n_frames)] → ffmpeg concat 清单（定格 / 隔帧自动展开为时长）。"""
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("ffconcat version 1.0\n")
        for png, n in entries:
            fh.write("file '%s'\nduration %.6f\n" % (png.replace("'", "'\\''"), n / float(fps)))
        if entries:
            fh.write("file '%s'\n" % entries[-1][0].replace("'", "'\\''"))


def shot_entries(ctx, s):
    fps = ctx.args.fps
    total = int(round(s["dur"] * fps))
    have = rendered_frames(ctx, s["id"], total)
    if not have:
        return None
    entries = []
    for f in range(1, total + 1):
        src = max([h for h in have if h <= f] or [have[0]])
        png = os.path.join(shot_dir(ctx, s["id"]), "%s_%04d.png" % (s["id"], src))
        if entries and entries[-1][0] == png:
            entries[-1] = (png, entries[-1][1] + 1)
        else:
            entries.append((png, 1))
    return entries


def encode_all(ctx, ids):
    ff = shutil.which("ffmpeg")
    if not ff:
        log("跳过封装：系统无 ffmpeg")
        return
    fps = ctx.args.fps
    base = os.path.join(ctx.out, "shots")
    allent = []
    for s in SHOTS:
        ent = shot_entries(ctx, s)
        if ent is None:
            continue
        allent += ent
        if s["id"] not in ids:
            continue
        lst = os.path.join(base, "%s_concat.txt" % s["id"])
        concat_list(ent, fps, lst)
        mp4 = os.path.join(base, "%s.mp4" % s["id"])
        subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                        "-vf", "scale=1080:1920:flags=lanczos,fps=%d,format=yuv420p" % fps,
                        "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-movflags", "+faststart", mp4], check=False)
        log("MP4 → %s" % mp4)
    if allent:
        lst = os.path.join(base, "assembly_concat.txt")
        concat_list(allent, fps, lst)
        mp4 = os.path.join(base, "assembly_silent.mp4")
        subprocess.run([ff, "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
                        "-vf", "scale=1080:1920:flags=lanczos,fps=%d,format=yuv420p" % fps,
                        "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-movflags", "+faststart", mp4], check=False)
        log("全片无声粗剪 → %s（成片请运行 build_09kg_commercial_master.py）" % mp4)


def clear_shot(ctx, sh):
    """镜头结束：删除 RIG 集合内全部对象（含克隆机，网格数据共享不删除）、清除枢轴 / 彩屏动画，复位整机。"""
    for coll in [c for c in bpy.data.collections if c.name.startswith("RIG_")]:
        for o in list(coll.objects):
            data = o.data
            bpy.data.objects.remove(o, do_unlink=True)
            if data is not None and data.users == 0:
                for coll_data in (bpy.data.meshes, bpy.data.lights, bpy.data.cameras):
                    if data.name in coll_data and coll_data[data.name] == data:
                        coll_data.remove(data)
                        break
        bpy.data.collections.remove(coll)
    m = ctx.machine
    for ob in [m["root"], m["door_pivot"], m["drum_pivot"]] + machine_objects(m):
        if ob.animation_data:
            ob.animation_data_clear()
    m["root"].location = (0, 0, 0)
    m["root"].rotation_euler = (0, 0, 0)
    m["door_pivot"].rotation_euler = (0, 0, 0)
    m["drum_pivot"].rotation_euler = (0, 0, 0)
    reset_led(ctx)
    apply_variant(ctx, m, "grey")
    for mt in [mt for mt in bpy.data.materials if mt.name.startswith("RIGM_") and mt.users == 0]:
        bpy.data.materials.remove(mt)
    for img in list(ctx.led_imgs.values()):
        if img.name in bpy.data.images and img.users == 0:
            bpy.data.images.remove(img)
    ctx.led_imgs = {}
    for w in [w for w in bpy.data.worlds if w.users == 0]:
        bpy.data.worlds.remove(w)


def gpu_info():
    smi = shutil.which("nvidia-smi")
    if not smi:
        return "nvidia-smi 不可用"
    try:
        return subprocess.run([smi, "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "nvidia-smi 调用失败"

# =============================================================================
# 16. 主流程
# =============================================================================
def main():
    global LOG_FH
    a = parse_args(sys.argv)
    if a.led_dump:
        led_dump(a)
        return
    if bpy is None:
        raise SystemExit("请在 Blender 4.2 内运行：blender -b --factory-startup -P render_09kg_full_video_t4.py -- ...")
    ids = [s["id"] for s in SHOTS if not s["id"].startswith("SPOT_")] if a.shots.strip().lower() == "all" else \
        [x.strip().upper() for x in a.shots.split(",") if x.strip()]
    bad = [i for i in ids if i not in SHOT_FUNCS]
    if bad:
        raise SystemExit("未知镜头：%s（可选 %s）" % (bad, ",".join(SHOT_FUNCS)))
    out = os.path.abspath(a.outdir)
    os.makedirs(os.path.join(out, "logs"), exist_ok=True)
    LOG_FH = open(os.path.join(out, "logs", "run_log.txt"), "a", encoding="utf-8")
    log("=" * 78)
    log("0.9kg 紧凑型全自动滚筒洗衣机 · 旗舰广告片渲染 · Blender %s · quality=%s · shots=%s"
        % (bpy.app.version_string, a.quality, ",".join(ids)))
    log("GPU：%s" % gpu_info())
    T0 = time.time()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    prefs = bpy.context.preferences
    sset(prefs.edit, "use_global_undo", False)
    sset(prefs.edit, "undo_steps", 0)

    ctx = Ctx()
    ctx.args, ctx.out, ctx.scene, ctx.qa, ctx.device, ctx.led = a, out, bpy.context.scene, [], None, None
    ctx.scene.unit_settings.system = "METRIC"
    ctx.obj, ctx.stats = load_washer(ctx)
    ctx.slot_ids = get_slot_ids(ctx.obj)
    ctx.slot_map = build_slot_map(a)
    ctx.mm = float(ctx.obj.get("wm_mm", TARGET_HEIGHT / RAW_HEIGHT_MM))
    if "wm_clip_report" in ctx.obj.keys():
        with open(os.path.join(out, "logs", "clip_cull_report.json"), "w", encoding="utf-8") as fh:
            fh.write(ctx.obj["wm_clip_report"])
    with open(os.path.join(out, "logs", "slot_map_used.json"), "w", encoding="utf-8") as fh:
        json.dump({str(k): v for k, v in sorted(ctx.slot_map.items())}, fh, ensure_ascii=False, indent=1)

    led_res = a.led_res or QUALITY[a.quality]["led_res"]
    ctx.ledpanel = LedPanel(led_res, a.led_image)
    ctx.led_imgs = {}
    tex_dir = os.path.join(out, "textures", "led_states")

    def led_image_for(st):
        k = LedPanel.key(st)
        img = ctx.led_imgs.pop(k, None)
        if img is None or img.name not in bpy.data.images:
            arr = ctx.ledpanel.render(st)
            img = np_to_image("WM_LED_" + k, arr, os.path.join(tex_dir, "led_%s.png" % k) if a.save_led_states else None)
        ctx.led_imgs[k] = img                       # LRU：最近使用移到末尾
        cur = ctx.led["tex"].image if getattr(ctx, "led", None) else None
        while len(ctx.led_imgs) > 24:               # 连续进度弧会产生大量状态：只保留最近 24 张，控制内存 / 显存
            old_k = next(iter(ctx.led_imgs))
            old = ctx.led_imgs.pop(old_k)
            if old is not cur and old is not img and old.name in bpy.data.images:
                bpy.data.images.remove(old)
        return img

    def set_led(st):
        img = led_image_for(st)
        if ctx.led["tex"].image != img:
            ctx.led["tex"].image = img

    ctx.led_image_for, ctx.set_led = led_image_for, set_led
    analyze(ctx)
    build_materials(ctx)
    split_machine(ctx)
    build_drum_materials(ctx)
    apply_variant(ctx, ctx.machine, "grey")
    if len(ctx.obj.material_slots) != 25:
        log("[warn] 材质槽数量为 %d（预期 25），按实际槽名继续映射" % len(ctx.obj.material_slots))

    for spec in SHOTS:
        if spec["id"] not in ids:
            continue
        t0 = time.time()
        log("—— %s %s（%.1fs，%s）——" % (spec["id"], spec["name"], spec["dur"], spec["variant"]))
        sh = Shot(ctx, spec)
        ctx.cur_machine = ctx.machine
        if sh.variant != "duo":
            apply_variant(ctx, ctx.machine, sh.variant)
        SHOT_FUNCS[spec["id"]](ctx, sh, ctx.machine)
        floor_light_linking(sh)
        setup_render(ctx, sh)
        render_shot(ctx, sh)
        clear_shot(ctx, sh)
        write_manifest(ctx)
        log("—— %s 完成（%.1f 分钟）——" % (spec["id"], (time.time() - t0) / 60.0))
    with open(os.path.join(out, "logs", "qa_report.json"), "w", encoding="utf-8") as fh:
        json.dump(ctx.qa, fh, ensure_ascii=False, indent=1)
    write_manifest(ctx)
    if a.encode and not a.dry_run:
        encode_all(ctx, ids)
    log("全部完成，用时 %.1f 分钟" % ((time.time() - T0) / 60.0))
    LOG_FH.close()


if __name__ == "__main__":
    main()
