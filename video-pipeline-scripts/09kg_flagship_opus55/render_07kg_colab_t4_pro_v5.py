#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_07kg_colab_t4_pro.py
===========================
0.7kg 桌面迷你波轮洗衣机（ZGN-07 / ZGN-03 / ZGN-06 外观共模）· 商业级 PBR 渲染管线
目标：Blender 4.2 LTS · Cycles（OptiX/CUDA）· AgX · Google Colab Tesla T4 16GB · 无头运行

核心原则
--------
* 严禁清空 25 个 CAD 材质槽：脚本从不调用 materials.clear()，只按槽名
  （____stp_2Material0 ~ 24，正则 Material(\\d+)）把每个槽位“替换”为对应 PBR 材质，
  槽位数量在赋材质前后做断言校验。
* 零外部依赖：所有贴图（LED 88:8 彩环触控屏、大理石、拉丝、珠光微粒）全部程序化生成；
  仅使用 Blender 内置的 bpy / mathutils / numpy。
* 断点续渲：每帧/每张先写 *.partial.png 再原子 rename；重跑自动跳过已完成且 PNG 完整的文件。

用法（Colab）
-------------
  blender -b --factory-startup -noaudio -P render_07kg_colab_t4_pro.py -- \\
      --obj /content/model/洗衣机_stp_2.obj --out /content/drive/MyDrive/zgn07_render \\
      --mode diagnostic|cards|s04|s06|s09|all [--samples N] [--variant grey|white|both]

常用附加参数
  --res-scale 50          预览分辨率百分比
  --frames 1-48           只渲染部分帧（支持 "1-48" / "1,60,120" / "100-"）
  --frame-step 4          抽帧预览
  --remap 19=body_paint,8=tub_dark   诊断后修正槽位→材质预设
  --front-rot 0           在固定正立姿态之后再额外绕 Z 旋转（度，一般不需要）
  （v3 固定姿态：前开门单滚筒正立 raw X→+Z、raw Y→-Y、raw Z→+X，det=+1 无镜像；
    Slot 21 四只立脚踩 Z=0 地面，Slot 12/15 圆形前门正对 -Y 镜头）
  --clip-cull auto|off    默认 auto：剔除突出前门圆轮廓 / 突出门玻璃面的卡簧凸耳（Slot 12/8/16/5）
  --clip-slots 12,8,16,5  卡簧几何检测槽（Slot 12 按门圆径向直接裁掉凸耳）
  --hide-slots 18,19,22   默认整槽隐藏：门锁舌 / 门锁扣手模块 / 铰链支架（不改槽位数量，只删面）
  --led-layout door|full  LED 贴图：door=暖香槟金 #F5D26B 分段圆环 + 8:88 + 简洁图标 + 底部电源键（默认）
  --led-scale 1.0 --led-offset 0,0   LED 面板缩放 / 平移（mm，+X 右 / +Z 上，前门正面投影）
  --cull deep             剔除底部完全不可见的内部小件（9,14,24,7,3,6）以提速
  --cache auto|off|PATH   归一化+平滑后的网格缓存（第二次运行跳过 268MB OBJ 导入）
  --encode                全部帧完成后若系统存在 ffmpeg 则自动封装 MP4
  --dry-run --save-blend  只搭场景并保存 .blend，不渲染
"""

import os
import sys
import re
import json
import math
import time
import hashlib
import argparse
import colorsys
import shutil
import subprocess

import numpy as np

try:  # 允许在纯 Python 下导入本文件做语法检查 / 贴图单元测试
    import bpy
    import bmesh
    from mathutils import Vector, Matrix, Quaternion
    from bpy_extras.io_utils import axis_conversion
except ImportError:  # pragma: no cover
    bpy = None

# =============================================================================
# 0. 常量：产品、槽位映射、材质预设
# =============================================================================
TARGET_HEIGHT = 0.37          # m，归一化目标高度（= 正立高度，原始 X 跨度 331.5mm）
CACHE_VERSION = 6             # v3：前开门正立姿态 + 前门卡簧剔除写入缓存，旧缓存自动失效
LED_GAIN = 1.15               # v3：LED 面板默认亮度（克制高级，不发白过曝）
LED_GOLD = (0.961, 0.824, 0.420)    # #F5D26B 暖香槟金（sRGB 编码值，直接写入 sRGB 贴图）
# 原始 CAD → Blender 正立姿态（行 = Blender X/Y/Z，列 = raw X/Y/Z）：
#   raw +X（顶面；-X 为 Slot21 立脚所在底面）→ Blender +Z
#   raw +Y（Slot12/15 圆形前门）            → Blender -Y（正对正面镜头）
#   raw +Z                                   → Blender +X
# det = +1（纯旋转，右手系无镜像 → 门上 CAD 中文正立且不左右反）
RAW_TO_BLENDER = ((0.0, 0.0, 1.0),
                  (0.0, -1.0, 0.0),
                  (1.0, 0.0, 0.0))
SLOT_RE = re.compile(r"Material(\d+)(?:\.\d+)?$")

# 简报中给出的槽位面数（用于诊断报告自动核对）
BRIEF_FACES = {
    1: 1209950, 17: 938132, 0: 629526, 8: 609358, 13: 553692, 23: 496468,
    15: 342330, 21: 306632, 10: 275237, 11: 202692, 20: 143872, 9: 121940,
    22: 118126, 2: 108886, 19: 103722, 4: 94920, 5: 83423, 12: 72564,
    14: 28156, 18: 17818, 16: 12498, 24: 5064, 7: 4956, 3: 3772, 6: 2276,
}

SLOT_NOTES = {
    0: "主机身外壳（开口朝前门的方圆体壳）",
    1: "内部外桶 / 腔体壳体",
    2: "内部管件 / 线束槽",
    3: "侧边小零件（内部）",
    4: "内桶口平衡环（实拍为深灰带孔圈）",
    5: "前门功能字/图标嵌件 + 小扣件（门圆内嵌件保留，突出门圆/门玻璃的扣件剔除）",
    6: "侧边小零件（内部）",
    7: "电机端盖",
    8: "门内衬框 + 矩形线框卡簧（raw Y 225.6 > 门面 224.6，突出门玻璃 → 剔除）",
    9: "排水 / 悬架组件",
    10: "前门内层蜂窝骨架（dark_satin，被 Slot 12 覆盖）",
    11: "内桶底部波轮 / 传动组件（实拍为亮面金属轮毂）",
    12: "前门圆形外盖·钢琴黑玻璃（LED 正面投影目标；raw X 122~141.9 小凸耳 → 径向裁掉）",
    13: "前面板 / 圆门外圈面板（与机身同色）",
    14: "电机 / 泵体",
    15: "前门外圈 / 门体（钢琴黑）",
    16: "紧固件 / 轴芯",
    17: "304 不锈钢圆柱内桶（R≈95mm，轴向沿 Y）",
    18: "门锁舌（镀铬小件，默认整槽隐藏）",
    19: "门锁 / 扣手模块（矩形外露卡簧，默认整槽隐藏）",
    20: "后部管路 / 进排水通道",
    21: "底部 4 只圆形橡胶立脚（raw -X 底面 → 踩 Z=0 地面，近黑哑光橡胶）",
    22: "前门铰链支架（角点 r≈125.7mm 超出门圆 122.1mm，默认整槽隐藏）",
    23: "内外桶夹层结构",
    24: "底部中心件",
}

DEFAULT_SLOT_MAP = {   # v3：前开门实拍核验（21 立脚橡胶 / 12 门玻璃 LED / 15 门外圈钢琴黑 / 10 蜂窝骨架）
    0: "body_paint", 13: "body_paint", 21: "seal_rubber",
    15: "piano_black", 12: "led_glass", 10: "dark_satin",
    19: "dark_satin", 22: "dark_satin", 18: "chrome_satin",
    17: "steel_drum", 11: "steel_polish", 4: "tub_dark",
    1: "tub_plastic", 23: "tub_plastic", 8: "frame_plastic", 2: "frame_plastic",
    20: "frame_plastic", 9: "frame_plastic", 3: "frame_plastic", 6: "frame_plastic",
    5: "seal_rubber", 14: "motor_metal", 24: "motor_metal", 7: "motor_metal",
    16: "zinc_fastener",
}
DEEP_INTERNAL = [9, 14, 24, 7, 3, 6]                      # --cull deep
DEFAULT_DECAL_SLOT = 12
HIDE_SLOTS_DEFAULT = "18,19,22"       # 门锁舌 / 门锁扣手模块 / 铰链支架：整槽隐藏
CLIP_SLOTS_DEFAULT = "12,8,16,5"      # 按门圆轮廓做卡簧/凸耳几何剔除
SHELL_PRESETS = {"body_paint", "piano_black", "piano_trim", "led_glass"}
# v3 外露卡簧剔除：外观壳体槽（构成正面/45° 视线的遮挡层，射线检测用）与豁免槽
CLIP_SHELL_SLOTS = (0, 13, 15, 12, 10)
CLIP_EXEMPT_SLOTS = {0, 13, 15, 12, 10, 21, 17}           # --clip-slots "" 时：壳体 / 立脚 / 内桶不检测
CLIP_RAY_DIRS = ((0.0, -1.0, 0.0), (-0.7071, -0.7071, 0.0), (0.7071, -0.7071, 0.0),
                 (0.0, -0.7071, 0.7071), (0.0, -0.8660, -0.5))   # 正面 / 左右前45° / 俯45° / 低机位
CLIP_SMALL_MM = 70.0          # 连通件最大边长 < 70mm 视为卡簧/扣件 → 整件剔除；更大的件只削掉外露面

# Principled BSDF（Blender 4.x 插槽名）——颜色均为线性值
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
    "seal_rubber": dict(p={"Base Color": (0.011, 0.011, 0.012), "Roughness": 0.76,   # 近黑哑光橡胶立脚
                           "Specular IOR Level": 0.3},
                        bump=(3000.0, 0.03, 0.0004)),
    "motor_metal": dict(p={"Base Color": (0.42, 0.42, 0.43), "Metallic": 1.0, "Roughness": 0.38}),
    "zinc_fastener": dict(p={"Base Color": (0.62, 0.64, 0.67), "Metallic": 1.0, "Roughness": 0.26}),
}

BODY_VARIANTS = {   # 机身漆（skirt_ratio>0 时才启用底部裙边分区；默认 0 = 整机同色）
    # grey：实拍同款中亮调缎面金属银灰 / 钛银铝合金烤漆（细腻金属微粒 + 柔和清漆高光过渡）
    "grey": dict(paint={"Base Color": (0.50, 0.51, 0.53), "Metallic": 0.88, "Roughness": 0.24,
                        "Coat Weight": 0.55, "Coat Roughness": 0.05, "Coat IOR": 1.5},
                 flake=(2600.0, 0.025, 0.0005)),
    "white": dict(paint={"Base Color": (0.80, 0.80, 0.78), "Metallic": 0.0, "Roughness": 0.30,
                         "Specular IOR Level": 0.5, "Coat Weight": 0.80, "Coat Roughness": 0.045},
                  flake=(2600.0, 0.015, 0.0005)),
}
SKIRT = {"Base Color": (0.017, 0.017, 0.019), "Roughness": 0.40, "Specular IOR Level": 0.45,
         "Coat Weight": 0.10, "Coat Roughness": 0.20}
RUBBER = {"Base Color": (0.008, 0.008, 0.008), "Roughness": 0.78, "Specular IOR Level": 0.3}
LED_GLASS_OPAQUE = {"Base Color": (0.004, 0.004, 0.005), "Roughness": 0.03, "IOR": 1.52,
                    "Specular IOR Level": 0.5, "Transmission Weight": 0.0}

ALIASES = {  # 兼容 3.x 旧插槽名
    "Transmission Weight": ["Transmission"], "Coat Weight": ["Clearcoat"],
    "Coat Roughness": ["Clearcoat Roughness"], "Coat Normal": ["Clearcoat Normal"],
    "Specular IOR Level": ["Specular"], "Emission Color": ["Emission"],
    "Subsurface Weight": ["Subsurface"], "Sheen Weight": ["Sheen"],
}

DEFAULT_SAMPLES = {"diagnostic": 24, "cards": 512, "s04": 256, "s06": 160, "s09": 192}
DEFAULT_THRESH = {"diagnostic": 0.05, "cards": 0.008, "s04": 0.015, "s06": 0.02, "s09": 0.015}
ANIM = {  # 帧数 / 镜头
    "s04": dict(frames=240, lens=85.0),
    "s06": dict(frames=96, lens=100.0),
    "s09": dict(frames=168, lens=70.0),
}

LOG_FH = None


def log(msg):
    line = "[%s] %s" % (time.strftime("%H:%M:%S"), msg)
    print(line, flush=True)
    if LOG_FH:
        LOG_FH.write(line + "\n")
        LOG_FH.flush()


def sset(obj, attr, val):
    """安全 setattr：版本差异导致的属性缺失只告警不中断。"""
    try:
        setattr(obj, attr, val)
        return True
    except (AttributeError, TypeError, ValueError, KeyError) as e:
        log("  [skip] %s.%s=%r (%s)" % (type(obj).__name__, attr, val, e))
        return False


# =============================================================================
# 1. 数学小工具
# =============================================================================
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


def dir_from(az, el):
    """az：0=正面(-Y)，+90=右侧(+X)；el：仰角（度）。返回从目标指向相机的单位向量。"""
    a, e = math.radians(az), math.radians(el)
    return Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e)))


def bbox_corners(mn, mx):
    return [Vector((x, y, z)) for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])]


def fit_distance(points, target, direction, lens, aspect_wh, fill=0.85, sensor=36.0):
    """针孔精确取景：保证全部点落在画幅 fill 比例内（sensor_fit=AUTO）。"""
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
# 2. 纯 numpy 2D 矢量绘制（LED 触控屏贴图 / 诊断拼图标注）
# =============================================================================
class Canvas:
    """像素坐标画布；第 0 行为图像底部（与 Blender pixels 顺序一致）。"""

    def __init__(self, w, h, bg=(0.0, 0.0, 0.0)):
        self.w, self.h = int(w), int(h)
        self.rgb = np.zeros((self.h, self.w, 3), np.float32)
        self.rgb[:] = np.asarray(bg, np.float32)
        self.a = np.zeros((self.h, self.w), np.float32)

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
        self.a[sl] = np.maximum(self.a[sl], m[..., 0])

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
        n = max(8, int(abs(a1 - a0) / 6.0))
        pts = [(cx + r * math.cos(math.radians(lerp(a0, a1, i / n))),
                cy + r * math.sin(math.radians(lerp(a0, a1, i / n)))) for i in range(n + 1)]
        self.polyline(pts, w, color, opacity)

    def ring(self, cx, cy, r, w, color_fn, glow=0.0, sigma=8.0):
        ext = w * 0.5 + (5.0 * sigma if glow else 0.0) + 2.0
        g = self._grid(cx - r - ext, cy - r - ext, cx + r + ext, cy + r + ext)
        if g is None:
            return
        sl, X, Y = g
        rr = np.hypot(X - cx, Y - cy)
        col = color_fn(np.arctan2(Y - cy, X - cx)).astype(np.float32)
        d = np.abs(rr - r) - w * 0.5
        if glow:
            halo = np.exp(-np.maximum(d, 0.0) / sigma) * glow
            self.rgb[sl] += col * halo[..., None]
        self._put(sl, d, col)

    def blit(self, arr, x0, y0):
        h, w = arr.shape[:2]
        x1, y1 = min(self.w, x0 + w), min(self.h, y0 + h)
        self.rgb[y0:y1, x0:x1] = arr[: y1 - y0, : x1 - x0, :3]
        self.a[y0:y1, x0:x1] = 1.0

    def rgba(self, opaque=True):
        a = np.ones_like(self.a) if opaque else self.a
        return np.concatenate([np.clip(self.rgb, 0, 1), a[..., None]], -1).astype(np.float32)


SEG = {"0": "abcdef", "1": "bc", "2": "abdeg", "3": "abcdg", "4": "bcfg", "5": "acdfg",
       "6": "acdefg", "7": "abc", "8": "abcdefg", "9": "abcdfg", "C": "adef", "E": "adefg",
       "-": "g", " ": ""}


def seven_seg_width(text, h, w_ratio=0.52, gap_ratio=0.26):
    dw, gap, t = h * w_ratio, h * gap_ratio, h * 0.13
    w = 0.0
    for ch in text:
        if ch == ":":
            w += t * 1.6 + gap * 0.5
        elif ch == "o":
            w += h * 0.30
        else:
            w += dw + gap
    return w - gap


def seven_seg(cv, text, x, y, h, color, w_ratio=0.52, gap_ratio=0.26, slant=0.10,
              ghost=None, opacity=1.0):
    """七段数码管（斜体）。ghost：未点亮段的微弱残影（真实 LED 透过烟色面板的质感）。"""
    dw, gap, t = h * w_ratio, h * gap_ratio, h * 0.13
    cur = x

    def sh(px, py):
        return px + (py - y) * slant, py

    for ch in text:
        if ch == ":":
            for fy in (0.3, 0.7):
                px, py = sh(cur + t * 0.8, y + h * fy)
                cv.circle(px, py, t * 0.62, color, opacity=opacity)
            cur += t * 1.6 + gap * 0.5
            continue
        if ch == "o":  # 度数符号
            px, py = sh(cur + h * 0.12, y + h * 0.86)
            cv.circle(px, py, h * 0.085, color, width=t * 0.55, opacity=opacity)
            cur += h * 0.30
            continue
        lit = SEG.get(ch, "")
        x0, x1, y0, y1, ym, m = cur, cur + dw, y, y + h, y + h * 0.5, t * 0.75
        segs = {"a": ((x0 + m, y1), (x1 - m, y1)), "b": ((x1, y1 - m), (x1, ym + m)),
                "c": ((x1, ym - m), (x1, y0 + m)), "d": ((x0 + m, y0), (x1 - m, y0)),
                "e": ((x0, ym - m), (x0, y0 + m)), "f": ((x0, y1 - m), (x0, ym + m)),
                "g": ((x0 + m, ym), (x1 - m, ym))}
        for s, (p0, p1) in segs.items():
            a0, a1 = sh(*p0), sh(*p1)
            if s in lit:
                cv.capsule(a0[0], a0[1], a1[0], a1[1], t, color, opacity)
            elif ghost is not None:
                cv.capsule(a0[0], a0[1], a1[0], a1[1], t, ghost, 0.08)
        cur = x1 + gap
    return cur


def _lerp3(a, b, t):
    a = np.asarray(a, np.float32)
    b = np.asarray(b, np.float32)
    return a + (b - a) * np.asarray(t, np.float32)[..., None]


def draw_icon(cv, name, x, y, s, w, col):
    """极简线性模式图标（无任何文字/标识）。"""
    P = lambda pts: [(x + px * s, y + py * s) for px, py in pts]   # noqa: E731
    if name == "shirt":
        cv.polyline(P([(-0.5, 0.25), (-0.25, 0.45), (-0.1, 0.45), (0, 0.33), (0.1, 0.45), (0.25, 0.45),
                       (0.5, 0.25), (0.36, 0.06), (0.25, 0.14), (0.25, -0.45), (-0.25, -0.45),
                       (-0.25, 0.14), (-0.36, 0.06)]), w, col, closed=True)
    elif name == "drop":
        pts = []
        for i in range(49):
            t = 2 * math.pi * i / 48
            pts.append((0.36 * math.sin(t) * math.sin(t / 2), 0.46 * math.cos(t) - 0.02))
        cv.polyline(P(pts), w, col)
    elif name == "wave":
        for oy in (0.14, -0.14):
            cv.polyline(P([(-0.45 + 0.9 * i / 24, oy + 0.1 * math.sin(i / 24 * 4 * math.pi))
                           for i in range(25)]), w, col)
    elif name == "spin":
        r = 0.36
        cv.arc(x, y, r * s, w, 40, 320, col)
        a = math.radians(320)
        ex, ey = x + r * s * math.cos(a), y + r * s * math.sin(a)
        tx, ty = -math.sin(a), math.cos(a)
        for sgn in (1, -1):
            b = math.radians(150 * sgn)
            wx = tx * math.cos(b) - ty * math.sin(b)
            wy = tx * math.sin(b) + ty * math.cos(b)
            cv.capsule(ex, ey, ex + wx * 0.2 * s, ey + wy * 0.2 * s, w, col)
    elif name == "thermo":
        cv.rbox(x, y + 0.1 * s, 0.1 * s, 0.3 * s, 0.1 * s, col, width=w)
        cv.circle(x, y - 0.28 * s, 0.15 * s, col)
        cv.capsule(x, y - 0.28 * s, x, y + 0.12 * s, w * 1.3, col)
        for k in range(3):
            cv.capsule(x + 0.2 * s, y + (0.02 + 0.12 * k) * s, x + 0.3 * s, y + (0.02 + 0.12 * k) * s, w * 0.8, col)
    elif name == "steam":
        for ox in (-0.22, 0.0, 0.22):
            cv.polyline(P([(ox + 0.08 * math.sin(i / 20 * 3 * math.pi), -0.42 + 0.84 * i / 20)
                           for i in range(21)]), w, col)
    elif name == "heart":
        pts = []
        for i in range(61):
            t = 2 * math.pi * i / 60
            pts.append((0.027 * 16 * math.sin(t) ** 3,
                        0.027 * (13 * math.cos(t) - 5 * math.cos(2 * t) - 2 * math.cos(3 * t) - math.cos(4 * t)) + 0.03))
        cv.polyline(P(pts), w, col)
    elif name == "sun":
        cv.circle(x, y, 0.17 * s, col, width=w)
        for k in range(8):
            a = 2 * math.pi * k / 8
            cv.capsule(x + 0.29 * s * math.cos(a), y + 0.29 * s * math.sin(a),
                       x + 0.43 * s * math.cos(a), y + 0.43 * s * math.sin(a), w, col)
    elif name == "bubbles":
        for (bx, by, br) in ((-0.15, -0.12, 0.2), (0.2, 0.12, 0.14), (0.04, 0.36, 0.08)):
            cv.circle(x + bx * s, y + by * s, br * s, col, width=w)
    elif name == "clock":
        cv.circle(x, y, 0.4 * s, col, width=w)
        cv.capsule(x, y, x, y + 0.25 * s, w, col)
        cv.capsule(x, y, x + 0.18 * s, y, w, col)
    elif name == "power":
        cv.arc(x, y, 0.36 * s, w * 1.1, 120, 420, col)
        cv.capsule(x, y + 0.05 * s, x, y + 0.45 * s, w * 1.1, col)


LED_ICONS = [("shirt", 0.20, 0.865), ("drop", 0.40, 0.885), ("wave", 0.60, 0.885), ("spin", 0.80, 0.865),
             ("thermo", 0.105, 0.645), ("steam", 0.105, 0.425), ("heart", 0.895, 0.645), ("sun", 0.895, 0.425),
             ("bubbles", 0.27, 0.20), ("clock", 0.73, 0.20), ("power", 0.50, 0.125)]


def make_led_decal(n=2048, style="std", layout="door", scale=1.0):
    """程序化 LED 面板贴图，返回 (n,n,4) float32（sRGB 编码，黑底 = 不发光）。
    贴图正方形 = 前门圆外接正方形（正面投影：u→Blender +X 右，v→Blender +Z 上；第 0 行为底部）。
    layout='door'（v3 默认，实拍正面核验）：暖香槟金 #F5D26B 36 段分段外圆环 + 8:88 数码管
      + 4 个简洁线性图标 + 底部电源键；style='hot' → 琥珀 95°C 煮洗态（S04 动画切换）。
    layout='full'：v1 旧版粉紫/青蓝彩环 + 11 图标（保留备用）。scale 缩放整个面板。"""
    if layout != "full":
        S = float(n) * max(0.3, min(2.5, scale))
        cv = Canvas(n, n)
        hot = style == "hot"
        col = (1.0, 0.58, 0.20) if hot else LED_GOLD
        ghost = tuple(c * 0.30 for c in col)        # 未点亮段的烟色面板残影
        cx = cy = 0.5 * n
        R, W, nseg, gap = 0.405 * S, 0.016 * S, 36, 3.4   # 分段外圆环（贴近门圆 81% 半径）
        for i in range(nseg):
            a0 = 90.0 + 360.0 * i / nseg + gap * 0.5
            cv.arc(cx, cy, R, W, a0, a0 + 360.0 / nseg - gap, col, opacity=0.95)
        cv.circle(cx, cy, R - 0.032 * S, col, width=0.0025 * S, opacity=0.28)   # 内侧细发丝圈
        txt = "95oC" if hot else "8:88"
        dh = 0.13 * S
        tw = seven_seg_width(txt, dh)
        seven_seg(cv, txt, cx - tw * 0.5, cy - dh * 0.5 + 0.06 * S, dh, col, ghost=ghost)
        icons = ("thermo", "steam", "drop", "spin") if hot else ("shirt", "drop", "spin", "clock")
        for k, name in enumerate(icons):                       # 数码管下方一排简洁图标
            draw_icon(cv, name, cx + (k - 1.5) * 0.115 * S, cy - 0.105 * S, 0.058 * S, 0.0062 * S, col)
        py = cy - 0.27 * S                                     # 底部电源键
        cv.circle(cx, py, 0.048 * S, col, width=0.005 * S, opacity=0.55)
        draw_icon(cv, "power", cx, py, 0.062 * S, 0.0065 * S, col)
        return cv.rgba(opaque=True)
    S = float(n)
    cv = Canvas(n, n)
    hot = style == "hot"
    if hot:
        c0, c1, c2 = (1.0, 0.45, 0.10), (1.0, 0.20, 0.06), (1.0, 0.80, 0.32)
    else:
        c0, c1, c2 = (1.0, 0.22, 0.78), (0.70, 0.30, 1.0), (0.30, 0.85, 1.0)

    def ring_col(ang):
        t = (np.cos(ang - math.radians(120.0)) * 0.5 + 0.5) ** 1.6
        lo = _lerp3(c0, c1, np.clip(t * 2.0, 0, 1))
        hi = _lerp3(c1, c2, np.clip(t * 2.0 - 1.0, 0, 1))
        return np.where((np.asarray(t) < 0.5)[..., None], lo, hi)

    cx, cy = 0.5 * S, 0.535 * S
    R, W = 0.142 * S, 0.0105 * S
    cv.ring(cx, cy, R, W, ring_col, glow=0.55, sigma=0.014 * S)
    cv.circle(cx, cy, R - 0.024 * S, (0.55, 0.55, 0.65), width=0.0022 * S, opacity=0.35)
    for i in range(36):
        a = 2 * math.pi * i / 36
        r0, r1 = R + 0.024 * S, R + (0.036 if i % 3 == 0 else 0.030) * S
        col = ring_col(np.array(a))
        cv.capsule(cx + r0 * math.cos(a), cy + r0 * math.sin(a), cx + r1 * math.cos(a), cy + r1 * math.sin(a),
                   0.003 * S, col, 0.28)
    txt = "95oC" if hot else "88:8"
    dh = 0.078 * S
    tw = seven_seg_width(txt, dh)
    seven_seg(cv, txt, cx - tw * 0.5, cy - dh * 0.5 + 0.004 * S, dh, (0.97, 0.98, 1.0), ghost=(0.55, 0.55, 0.62))
    for k, dx in enumerate((-0.035, 0.0, 0.035)):
        cv.circle(cx + dx * S, cy + 0.072 * S, 0.0055 * S, (0.85, 0.90, 1.0), opacity=1.0 if k == 1 else 0.7)
    cv.capsule(cx - 0.03 * S, cy - 0.07 * S, cx + 0.03 * S, cy - 0.07 * S, 0.007 * S, (0.75, 0.78, 0.85), 0.6)

    s, w = 0.06 * S, 0.0058 * S
    tint = {"drop": (0.55, 0.88, 1.0), "heart": (1.0, 0.55, 0.85)}
    if hot:
        tint = {"thermo": (1.0, 0.62, 0.22), "steam": (1.0, 0.78, 0.48)}
    for i, (name, u, v) in enumerate(LED_ICONS):
        col = tint.get(name, (0.93, 0.95, 1.0))
        draw_icon(cv, name, u * S, v * S, s, w, col)
        if name != "power":  # 伪文字标签（仅几何短条，不含任何字符）
            ly = (v - 0.058) * S
            ln = (0.026 + 0.012 * ((i * 7) % 3)) * S
            cv.capsule(u * S - ln / 2, ly, u * S + ln / 2, ly, 0.0075 * S, (0.70, 0.72, 0.80), 0.5)
    return cv.rgba(opaque=True)


# =============================================================================
# 3. 参数解析
# =============================================================================
def parse_args(argv):
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    p = argparse.ArgumentParser(description="0.7kg mini washer · Colab T4 commercial renderer")
    p.add_argument("--obj", default="", help="OBJ 路径（Y-up, mm）")
    p.add_argument("--out", required=True, help="输出根目录（可直接指向 Google Drive）")
    p.add_argument("--mode", default="diagnostic", choices=["diagnostic", "cards", "s04", "s06", "s09", "all"])
    p.add_argument("--samples", type=int, default=0, help="最大采样数（0=按模式默认）")
    p.add_argument("--variant", default="grey", choices=["grey", "white", "both"])
    p.add_argument("--res-scale", type=int, default=100)
    p.add_argument("--frames", default="")
    p.add_argument("--frame-step", type=int, default=1)
    p.add_argument("--device", default="auto", choices=["auto", "optix", "cuda", "cpu"])
    p.add_argument("--denoiser", default="auto", choices=["auto", "oidn", "optix", "off"])
    p.add_argument("--adaptive-threshold", type=float, default=0.0)
    p.add_argument("--time-limit", type=float, default=0.0, help="单帧时间上限（秒，0=不限）")
    p.add_argument("--diag-samples", type=int, default=0)
    p.add_argument("--cache", default="auto")
    p.add_argument("--up", default="Y", choices=["Y", "Z"])
    p.add_argument("--smooth-angle", type=float, default=35.0)
    p.add_argument("--clean", action="store_true", help="bmesh 合并重点+重算法线（慢，耗内存）")
    p.add_argument("--merge-dist", type=float, default=0.005, help="--clean 合并距离（原始 mm）")
    p.add_argument("--cull", default="", help="deep 或逗号分隔槽号")
    p.add_argument("--remap", default="", help="如 19=body_paint,8=tub_dark")
    p.add_argument("--decal-slot", type=int, default=DEFAULT_DECAL_SLOT,
                   help="LED 贴图投影槽（v3：前门圆形钢琴黑玻璃外盖 Slot 12）")
    p.add_argument("--decal-res", type=int, default=2048)
    p.add_argument("--led-layout", default="door", choices=["door", "full"])
    p.add_argument("--led-scale", type=float, default=1.0)
    p.add_argument("--led-offset", default="0,0", help="LED 面板平移 dx,dz（mm，+X 右 / +Z 上）")
    p.add_argument("--led-gain", type=float, default=LED_GAIN)
    p.add_argument("--led-diameter", type=float, default=0.15, help="显示屏物理外径（米，默认 0.15 = 15cm；0=铺满门圆）")
    p.add_argument("--led-image", default="", help="真实彩色程序显示屏原图路径（JPG/PNG，自动裁切黑圆盘并抠底自发光）")
    p.add_argument("--feet-slot", type=int, default=21, help="立脚槽（姿态校验 + 底部特写取景）")
    p.add_argument("--front-slot", type=int, default=12, help="前门槽（姿态校验：应位于最 -Y）")
    p.add_argument("--door-slot", type=int, default=15, help="前门外圈槽（门圆拟合 / 门后平面）")
    p.add_argument("--front-rot", type=float, default=None, help="固定姿态之后额外绕 Z 旋转（度）")
    p.add_argument("--clip-cull", default="auto", choices=["auto", "off"])
    p.add_argument("--clip-slots", default=CLIP_SLOTS_DEFAULT,
                   help="卡簧检测槽（空串=除壳体/立脚/内桶外全部槽）")
    p.add_argument("--clip-eps", type=float, default=0.8, help="外露判定容差（原始 mm）")
    p.add_argument("--hide-slots", default=HIDE_SLOTS_DEFAULT, help="整槽隐藏（默认门锁舌/门锁模块/铰链 18,19,22）")
    p.add_argument("--skirt-ratio", type=float, default=0.0,
                   help="底部黑裙边高度/总高（v3 默认 0 = 取消裙边，整机统一银灰/珠光白）")
    p.add_argument("--exposure", type=float, default=0.0)
    p.add_argument("--look", default="AgX - Medium High Contrast")
    p.add_argument("--heat-gain", type=float, default=1.0)
    p.add_argument("--no-shadow", action="store_true")
    p.add_argument("--force", action="store_true", help="忽略断点，重渲已有文件")
    p.add_argument("--save-blend", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--encode", action="store_true")
    return p.parse_args(argv)


def parse_frames(spec, total, step):
    if not spec:
        fr = list(range(1, total + 1))
    else:
        fr = set()
        for part in spec.split(","):
            part = part.strip()
            if not part:
                continue
            if "-" in part:
                a, b = part.split("-", 1)
                a = int(a) if a else 1
                b = int(b) if b else total
                fr.update(range(a, b + 1))
            else:
                fr.add(int(part))
        fr = sorted(f for f in fr if 1 <= f <= total)
    return fr[:: max(1, step)]


# =============================================================================
# 4. 网格：导入 / 槽位识别 / 统计 / 归一化 / 平滑 / 缓存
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
    """numpy 高速子网格构建（不经过 bmesh，648 万面级别秒级完成）。"""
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
    try:  # Blender < 4.0 需要显式 loop_total；4.x 为只读（由 offset 推导）
        me.polygons.foreach_set("loop_total", sel_lt.astype(np.int32))
    except (AttributeError, TypeError, RuntimeError):
        pass
    for m in materials:  # 保持材质槽列表完整
        me.materials.append(m)
    idx = mi[poly_mask] if mat_index is None else np.full(npo, mat_index, np.int32)
    me.polygons.foreach_set("material_index", idx.astype(np.int32))
    me.update(calc_edges=True)
    return me


def get_slot_ids(obj):
    """材质槽索引 → CAD 槽号（按材质名解析，结果持久化到对象自定义属性，赋 PBR 后仍可追溯）。"""
    if "zgn_slot_ids" in obj.keys():
        return [int(v) if int(v) >= 0 else None for v in obj["zgn_slot_ids"]]
    ids, names = [], []
    for s in obj.material_slots:
        nm = s.material.name if s.material else ""
        m = SLOT_RE.search(nm)
        ids.append(int(m.group(1)) if m else None)
        names.append(nm)
    if all(v is None for v in ids):
        log("[warn] 未匹配到 'Material<N>' 槽名，退化为按槽索引编号")
        ids = list(range(len(ids)))
    obj["zgn_slot_ids"] = [(-1 if v is None else v) for v in ids]
    obj["zgn_slot_names"] = json.dumps(names, ensure_ascii=False)
    return ids


def slot_stats(obj):
    co, ls, lt, mi, lv = mesh_arrays(obj.data)
    ids = get_slot_ids(obj)
    loop_mi = np.repeat(mi, lt)   # 4.x 网格 loops 按面连续存储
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
    obj.data.transform(obj.matrix_world)          # 把导入轴向转换烘焙进顶点
    obj.matrix_basis = Matrix.Identity(4)
    obj.name, obj.data.name = "WASHER", "WASHER_MESH"
    log("OBJ 导入完成 %.1fs：%d 顶点 / %d 面 / %d 材质槽" % (
        time.time() - t0, len(obj.data.vertices), len(obj.data.polygons), len(obj.material_slots)))
    return obj


def bmesh_clean(obj, dist):
    log("bmesh 清理：合并距离 %.4f(原始单位) + 统一法线朝外 ..." % dist)
    t0 = time.time()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    if dist > 0:
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=dist)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    log("  清理完成 %.1fs" % (time.time() - t0))


def normalize(obj, st, a):
    """v3 前开门单滚筒正立姿态（实拍正面核验）：毫米 → 米；高度归一化 0.37m，立脚底面 z=0。
    R = Rz(front_rot) @ RAW_TO_BLENDER @ AC⁻¹，其中 AC 为 OBJ 导入器已烘焙的轴向转换（raw→导入坐标），
    先撤销导入转换回到原始 CAD 坐标，再施加固定映射 raw X→+Z / raw Y→-Y / raw Z→+X（det=+1，无镜像）。"""
    AC = (axis_conversion(from_forward="-Z", from_up="Y", to_forward="Y", to_up="Z").to_4x4()
          if a.up == "Y" else Matrix.Identity(4))                # 与 import_obj / obj_mm_bbox 保持一致
    R = Matrix(RAW_TO_BLENDER).to_4x4() @ AC.inverted()
    if a.front_rot:
        R = Matrix.Rotation(math.radians(a.front_rot), 4, "Z") @ R
    det = Matrix(RAW_TO_BLENDER).determinant()
    log("姿态：前开门正立 raw X→+Z, raw Y→-Y, raw Z→+X（det=%+.0f%s）%s" % (
        det, "，右手系无镜像" if det > 0 else " ⚠ 镜像！", "，额外绕 Z %.1f°" % a.front_rot if a.front_rot else ""))
    pts = [R @ c for c in bbox_corners(st["_all"]["min"], st["_all"]["max"])]
    zmin, zmax = min(p.z for p in pts), max(p.z for p in pts)
    body = st.get(0) or st["_all"]
    bp = [R @ c for c in bbox_corners(body["min"], body["max"])]
    cx = (min(p.x for p in bp) + max(p.x for p in bp)) * 0.5
    cy = (min(p.y for p in bp) + max(p.y for p in bp)) * 0.5
    h = zmax - zmin
    ext = [st["_all"]["max"][i] - st["_all"]["min"][i] for i in range(3)]
    if h < 0.7 * max(ext):
        log("[warn] 高度轴(%.1f)明显小于水平尺寸(%s)，请检查 --up" % (h, ["%.1f" % e for e in ext]))
    s = TARGET_HEIGHT / h
    M = Matrix.Translation((-cx * s, -cy * s, -zmin * s)) @ Matrix.Diagonal((s, s, s, 1.0)) @ R
    obj.data.transform(M)
    obj.data.update()
    obj["zgn_norm_matrix"] = [M[i][j] for i in range(4) for j in range(4)]
    obj["zgn_up"] = a.up
    log("归一化：原始正立高度 %.1f → %.3f m（缩放 %.6f）" % (h, TARGET_HEIGHT, s))
    # 姿态自检：立脚槽应贴地（最低），前门槽应在最前（-Y 最小）
    ztop = zmax * s - zmin * s
    for sid, what in ((a.feet_slot, "立脚"), (a.front_slot, "前门")):
        sst = st.get(sid)
        if not sst:
            continue
        q = [M @ c for c in bbox_corners(sst["min"], sst["max"])]
        lo_z, lo_y = min(p.z for p in q), min(p.y for p in q)
        if what == "立脚":
            ok = lo_z < 0.002 and max(p.z for p in q) < 0.25 * ztop
            log("  %s Slot %02d：z=[%.4f, %.4f] m %s" % (what, sid, lo_z, max(p.z for p in q),
                                                     "✔ 踩在 Z=0 地面" if ok else "⚠ 未贴地，请检查 --up / --front-rot"))
        else:
            all_lo_y = min((M @ c).y for c in bbox_corners(st["_all"]["min"], st["_all"]["max"]))
            ok = lo_y - all_lo_y < 0.004
            log("  %s Slot %02d：最前 y=%.4f m（整机最前 %.4f）%s" % (what, sid, lo_y, all_lo_y,
                                                              "✔ 正对 -Y 镜头" if ok else "⚠ 未朝 -Y"))


def cull_slots(obj, sids):
    ids = get_slot_ids(obj)
    drop = [i for i, s in enumerate(ids) if s in sids]
    if not drop:
        return
    co, ls, lt, mi, lv = mesh_arrays(obj.data)
    keep = ~np.isin(mi, drop)
    old = obj.data
    mats = list(old.materials)
    me = build_mesh_subset("WASHER_MESH", co, ls, lt, mi, lv, keep, mats)
    obj.data = me
    bpy.data.meshes.remove(old)
    me.name = "WASHER_MESH"
    log("剔除内部槽 %s：%d → %d 面（材质槽保持 %d 个）" % (sids, len(mi), int(keep.sum()), len(me.materials)))


def _face_loops(ls, lt, lv, faces):
    """faces 的全部 loop 顶点 + 每个 loop 所属的局部面序号。"""
    sl, st = ls[faces].astype(np.int64), lt[faces].astype(np.int64)
    n = int(st.sum())
    off = np.zeros(len(st), np.int64)
    if len(st) > 1:
        off[1:] = np.cumsum(st)[:-1]
    idx = np.repeat(sl - off, st) + np.arange(n, dtype=np.int64)
    return lv[idx], np.repeat(np.arange(len(faces), dtype=np.int64), st)


def _components(weld_id, owner, nf, max_iter=4000):
    """面连通分量（按焊接后的顶点共享）：标签传播 + 指针跳跃，纯 numpy。返回 (标签, 是否收敛)。"""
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
    """前门圆拟合（X/Z 平面）：按 16 个扇区取最远点，以扇区半径中位数剔除凸耳/铰链鼓包等离群扇区，
    再对剩余扇区最远点做 Kåsa 最小二乘圆拟合（迭代 2 次）。返回 (cx, cz, R)，单位与 pts 相同。"""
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
        ok = np.abs(fr - med) < 0.012 * med            # 离群扇区（凸耳 / 鼓包 / 缺口）不参与拟合
        if ok.sum() < 5:
            R = med
            break
        A = np.stack([fx[ok], fz[ok], np.ones(int(ok.sum()))], 1)
        b = fx[ok] ** 2 + fz[ok] ** 2
        sol = np.linalg.lstsq(A, b, rcond=None)[0]
        cx, cz = 0.5 * sol[0], 0.5 * sol[1]
        R = math.sqrt(max(1e-12, sol[2] + cx * cx + cz * cz))
    return float(cx), float(cz), float(R)


def cull_exposed_parts(obj, a):
    """v3 前开门：剔除突出前门圆轮廓 / 突出门玻璃面的卡簧、凸耳、扣件（在已正立的 Blender 坐标中判定）。
    ① 门圆：Slot 15 ∪ Slot 12 顶点做 X/Z 平面分扇区圆拟合（中位数抗凸耳/铰链鼓包）；
       门后平面 y_back = Slot 15 最大 y，门玻璃面 y_glass = Slot 12 门圆内最前 y。
    ② Slot 12（门玻璃自身）：任一顶点径向超出门圆 R+eps 的面直接裁掉 → 去掉 raw X 122~141.9 小凸耳。
    ③ 其它检测槽（默认 8/16/5）：门后平面之前、且（径向 > R+eps 或 比门玻璃更突出 eps）的顶点为候选；
       候选顶点沿 5 个观察方向（正面 / 左右前45° / 俯45° / 低机位）射线，任一方向不被外观壳体
       （0/13/15/12/10）遮挡即“外露”。门圆内功能字嵌件不满足①条件 → 自然保留。
    ④ 含外露顶点的连通件：最大边长 < CLIP_SMALL_MM → 整件删除（卡簧/扣件）；更大结构件 → 只删外露面。
    只删面，不动材质槽；结果写入 obj["zgn_clip_report"]。"""
    from mathutils.bvhtree import BVHTree
    t0 = time.time()
    ids = get_slot_ids(obj)
    flat = [float(v) for v in obj["zgn_norm_matrix"]]
    mm = math.sqrt(flat[0] ** 2 + flat[4] ** 2 + flat[8] ** 2)      # 1 原始 mm = mm 米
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
        log("[warn] 卡簧剔除跳过：缺少门外圈槽 %d / 壳体槽 / 检测槽" % a.door_slot)
        return
    # ① 门圆 / 门后平面 / 门玻璃面
    fv, _ = _face_loops(ls, lt, lv, np.nonzero(mi == idx_of[ring_sid])[0])
    rp = co[np.unique(fv)]
    y_back = float(rp[:, 1].max())
    gp = None
    if glass_sid in idx_of:
        fv, _ = _face_loops(ls, lt, lv, np.nonzero(mi == idx_of[glass_sid])[0])
        gp = co[np.unique(fv)]
    # 门外圈 ∪ 门玻璃全部顶点：扇区最远点 = 门最外缘（凸耳 / 铰链鼓包扇区被中位数剔除）
    dcx, dcz, dR = door_circle_xz(rp if gp is None else np.concatenate([rp, gp]))
    y_glass = float(rp[:, 1].min())
    if gp is not None:
        gin = np.hypot(gp[:, 0] - dcx, gp[:, 2] - dcz) < dR - 2.0 * mm
        if gin.any():
            y_glass = float(gp[gin, 1].min())
    r_all = np.hypot(co[:, 0] - dcx, co[:, 2] - dcz)
    drop = np.zeros(len(mi), bool)
    report = []
    # ② Slot 12 门玻璃：径向裁掉门圆外的凸耳
    if glass_sid in scan and glass_sid in idx_of:
        gf = np.nonzero(mi == idx_of[glass_sid])[0]
        gfv, gown = _face_loops(ls, lt, lv, gf)
        out_v = r_all[gfv] > dR + eps
        sel = gf[np.unique(gown[out_v])]
        if len(sel):
            drop[sel] = True
            sfv, _ = _face_loops(ls, lt, lv, sel)
            pmn, pmx = co[sfv].min(0), co[sfv].max(0)
            C0 = Ctx()
            C0.obj = obj
            omn, omx = obj_mm_bbox(C0, pmn.tolist(), pmx.tolist())
            report.append(dict(slot=glass_sid, action="trim_tab_outside_door", faces=int(len(sel)),
                               part_size_mm=round(float((pmx - pmn).max() / mm), 1),
                               beyond_door_mm=round(float((r_all[gfv].max() - dR) / mm), 1),
                               bbox_obj_mm=[omn, omx]))
    # ③ 其它检测槽：候选顶点
    scan_idx = [idx_of[s] for s in scan if s in idx_of and s != glass_sid]
    seed_local = np.zeros(0, np.int64)
    cand_f = np.nonzero(np.isin(mi, scan_idx))[0] if scan_idx else np.zeros(0, np.int64)
    if len(cand_f):
        fv, owner = _face_loops(ls, lt, lv, cand_f)
        cv = np.unique(fv)
        cv = cv[(co[cv, 1] < y_back) & ((r_all[cv] > dR + eps) | (co[cv, 1] < y_glass - eps))]
        if len(cv):
            # 外观壳体 BVH（临时对象，C 层构建；用完即删）
            shell_me = build_mesh_subset("TMP_SHELL", co, ls, lt, mi, lv, np.isin(mi, shell_idx) & ~drop, [])
            tmp = bpy.data.objects.new("TMP_SHELL", shell_me)
            bpy.context.scene.collection.objects.link(tmp)
            dg = bpy.context.evaluated_depsgraph_get()
            tree = BVHTree.FromObject(tmp, dg)
            bpy.data.objects.remove(tmp, do_unlink=True)
            bpy.data.meshes.remove(shell_me)
            dirs = [Vector(d).normalized() for d in CLIP_RAY_DIRS]
            exposed = np.zeros(len(co), bool)
            for vi, xyz in zip(cv.tolist(), co[cv].tolist()):
                p = Vector(xyz)
                for d in dirs:
                    if tree.ray_cast(p + d * 2e-5, d, 2.0)[0] is None:
                        exposed[vi] = True
                        break
            seed_local = np.unique(owner[exposed[fv]])
    if not len(seed_local) and not drop.any():
        log("卡簧剔除：门圆 R=%.4f m 外 / 门玻璃前无外露工程件（%.1fs）" % (dR, time.time() - t0))
        obj["zgn_clip_report"] = "[]"
        return
    C = Ctx()
    C.obj = obj
    margin = 60.0 * mm
    q = 0.02 * mm                                # 0.02mm 焊接：兼容 STEP 导出的未焊接面片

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
        loc_f = sf[inside]                      # 局部窗口内、同槽的面
        out_keys = np.unique(wkey(p[~inside[sown]]))
        lfv, lown = _face_loops(ls, lt, lv, loc_f)
        lkeys = wkey(co[lfv])
        lab, ok = _components(lkeys, lown, len(loc_f))
        f_exp = np.zeros(len(loc_f), bool)
        f_exp[np.unique(lown[exposed[lfv]])] = True
        f_trunc = np.zeros(len(loc_f), bool)    # 与窗口外的面共点 → 该连通件被窗口截断（实际更大）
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
            omn, omx = obj_mm_bbox(C, pmn.tolist(), pmx.tolist())
            beyond = max(float(r_all[cfv].max() - dR), float(y_glass - co[cfv, 1].min()))
            report.append(dict(slot=sid, action="hide_part" if whole else "trim_exposed_faces",
                               faces=int(len(sel)), part_size_mm=round(size_mm, 1),
                               beyond_door_mm=round(beyond / mm, 1),
                               bbox_obj_mm=[omn, omx]))
    old = obj.data
    me = build_mesh_subset("WASHER_MESH", co, ls, lt, mi, lv, ~drop, list(old.materials))
    obj.data = me
    bpy.data.meshes.remove(old)
    me.name = "WASHER_MESH"
    obj["zgn_clip_report"] = json.dumps(report, ensure_ascii=False)
    log("卡簧剔除：门圆心 (x=%.4f, z=%.4f) R=%.4f m（%.1fmm）/ 门后 y=%.4f / 门玻璃 y=%.4f；删除 %d 面 %.1fs" % (
        dcx, dcz, dR, dR / mm, y_back, y_glass, int(drop.sum()), time.time() - t0))
    for rr in report:
        log("  Slot %02d %-22s %6d 面  件长 %.1fmm  超出门圆/门玻璃 %.1fmm  原始bbox %s" % (
            rr["slot"], rr["action"], rr["faces"], rr["part_size_mm"], rr["beyond_door_mm"], rr["bbox_obj_mm"]))


def smooth_mesh(obj, angle_deg):
    me = obj.data
    t0 = time.time()
    try:
        me.shade_smooth()
        me.set_sharp_from_angle(angle=math.radians(angle_deg))
        how = "Mesh.set_sharp_from_angle"
    except (AttributeError, TypeError):
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        try:
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle_deg))
            how = "ops.shade_smooth_by_angle"
        except (AttributeError, RuntimeError, TypeError):
            bpy.ops.object.shade_smooth()
            how = "ops.shade_smooth"
    log("角度平滑法线 %.0f°（%s，无修改器、不复制网格）%.1fs" % (angle_deg, how, time.time() - t0))


def resolve_cache(a, out):
    if a.cache == "off":
        return None
    if a.cache != "auto":
        return a.cache
    cdir = os.path.join(out, "cache")
    if a.obj and os.path.isfile(a.obj):
        stt = os.stat(a.obj)
        key = json.dumps([os.path.basename(a.obj), stt.st_size, a.up, a.smooth_angle, a.cull, a.clean,
                          a.merge_dist, a.front_rot, a.front_slot, a.door_slot, a.decal_slot, a.feet_slot,
                          RAW_TO_BLENDER, a.clip_cull, a.clip_slots, a.clip_eps, a.hide_slots, CACHE_VERSION])
        return os.path.join(cdir, "washer_prepared_%s.blend" % hashlib.sha1(key.encode()).hexdigest()[:10])
    if os.path.isdir(cdir):
        c = sorted((os.path.join(cdir, f) for f in os.listdir(cdir) if f.endswith(".blend")
                    and not f.endswith(".tmp.blend")), key=os.path.getmtime)
        if c:
            return c[-1]
    return None


def load_washer(ctx):
    a = ctx.args
    cpath = resolve_cache(a, ctx.out)
    if cpath and os.path.isfile(cpath):
        t0 = time.time()
        with bpy.data.libraries.load(cpath, link=False) as (src, dst):
            dst.objects = [n for n in src.objects if n == "WASHER"] or list(src.objects)[:1]
        obj = dst.objects[0]
        ctx.scene.collection.objects.link(obj)
        log("读取网格缓存 %s（%.1fs）" % (cpath, time.time() - t0))
        if obj.get("zgn_cache_version") != CACHE_VERSION:
            raise SystemExit("缓存 %s 为旧版（不含 v3 前开门正立姿态 / 前门卡簧剔除），请加 --obj 重新导入，"
                             "或 --cache off" % cpath)
    else:
        if not a.obj or not os.path.isfile(a.obj):
            raise SystemExit("找不到 OBJ（--obj）且无可用缓存")
        obj = import_obj(a.obj, a.up)
        get_slot_ids(obj)
        if a.clean:
            bmesh_clean(obj, a.merge_dist)
        normalize(obj, slot_stats(obj), a)
        if a.clip_cull == "auto":
            cull_exposed_parts(obj, a)
        drop = DEEP_INTERNAL[:] if a.cull == "deep" else [int(x) for x in a.cull.split(",") if x.strip()]
        hide = [int(x) for x in a.hide_slots.split(",") if x.strip()]
        if hide:
            log("隐藏外露卡簧/扣件整槽：%s（%s）" % (hide, "；".join(SLOT_NOTES.get(s, "?") for s in hide)))
        drop += hide
        if drop:
            cull_slots(obj, sorted(set(drop)))
        smooth_mesh(obj, a.smooth_angle)
        obj["zgn_cache_version"] = CACHE_VERSION
        if cpath:
            os.makedirs(os.path.dirname(cpath), exist_ok=True)
            tmp = cpath + ".tmp.blend"
            t0 = time.time()
            bpy.data.libraries.write(tmp, {obj}, fake_user=True, compress=False)
            os.replace(tmp, cpath)
            log("网格缓存已写入 %s（%.1fs）" % (cpath, time.time() - t0))
    obj.location = (0, 0, 0)
    obj.rotation_euler = (0, 0, 0)
    stats = slot_stats(obj)
    log("当前网格：%d 面 / %d 顶点 / %d 材质槽 / 识别槽号 %d 个" % (
        stats["_all"]["faces"], stats["_all"]["verts"], len(obj.material_slots), len(stats) - 1))
    return obj, stats


# =============================================================================
# 5. 节点 & 材质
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


def mat_preset(name, spec):
    m, nt, out = new_mat("ZGN_" + name)
    b = principled(nt, spec["p"], 300, 0)
    tc = N(nt, "ShaderNodeTexCoord", -1300, 0)
    if spec.get("bump"):
        sc, stg, ds = spec["bump"]
        nt.links.new(noise_bump(nt, tc.outputs["Object"], sc, stg, ds), _sock(b, "Normal"))
    if spec.get("brushed"):
        sxy, sz, stg, ds = spec["brushed"]
        # v3 卧式滚筒：桶轴 = Y → 沿 Y 高频 → 绕桶轴的圆周拉丝纹
        nt.links.new(noise_bump(nt, tc.outputs["Object"], 1.0, stg, ds, stretch=(sxy, sz, sxy)), _sock(b, "Normal"))
    if spec.get("tangent"):  # 绕桶轴(Y)的径向切线 → 圆周拉丝各向异性高光
        tg = N(nt, "ShaderNodeTangent", -100, -500, direction_type="RADIAL", axis="Y")
        if _sock(b, "Tangent") is not None:
            nt.links.new(tg.outputs["Tangent"], _sock(b, "Tangent"))
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    return m


def mat_body(variant, skirt_z):
    """机身：中亮调缎面金属银灰 / 钛银铝合金烤漆（或珠光极简白）+ 金属微粒 Bump + 清漆橘皮。
    v3 默认 skirt_z=0：整机统一配色，不生成裙边/橡胶分区节点（立脚为独立 Slot 21 橡胶材质）；
    skirt_z>0 时才按高度切换为底部深炭黑裙边。"""
    spec = BODY_VARIANTS[variant]
    m, nt, out = new_mat("ZGN_Body_" + variant)
    tc = N(nt, "ShaderNodeTexCoord", -1600, 200)
    sep = N(nt, "ShaderNodeSeparateXYZ", -1350, 450)
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    paint = principled(nt, spec["paint"], 200, 300)
    fs, fst, fd = spec["flake"]
    nt.links.new(noise_bump(nt, tc.outputs["Object"], fs, fst, fd, -300, 100), _sock(paint, "Normal"))
    cn = _sock(paint, "Coat Normal")
    if cn is not None:
        nt.links.new(noise_bump(nt, tc.outputs["Object"], 260.0, 0.25, 0.0003, -300, -250), cn)
    if skirt_z <= 0.0:
        nt.links.new(paint.outputs["BSDF"], out.inputs["Surface"])
        return m
    skirt = principled(nt, SKIRT, 200, -300)
    nt.links.new(noise_bump(nt, tc.outputs["Object"], 3200.0, 0.03, 0.0004, -300, -600), _sock(skirt, "Normal"))
    rubber = principled(nt, RUBBER, 200, -800)
    f_skirt = map_range(nt, sep.outputs["Z"], skirt_z - 0.0008, skirt_z + 0.0008, x=-900, y=500)
    f_feet = map_range(nt, sep.outputs["Z"], 0.0030, 0.0045, x=-900, y=250)
    mx_low = N(nt, "ShaderNodeMixShader", 550, -500)
    nt.links.new(f_feet, mx_low.inputs[0])
    nt.links.new(rubber.outputs["BSDF"], mx_low.inputs[1])
    nt.links.new(skirt.outputs["BSDF"], mx_low.inputs[2])
    mx = N(nt, "ShaderNodeMixShader", 700, 0)
    nt.links.new(f_skirt, mx.inputs[0])
    nt.links.new(mx_low.outputs[0], mx.inputs[1])
    nt.links.new(paint.outputs["BSDF"], mx.inputs[2])
    nt.links.new(mx.outputs[0], out.inputs["Surface"])
    return m


def np_to_image(name, arr, save_path=None):
    h, w = arr.shape[:2]
    old = bpy.data.images.get(name)
    if old is not None:
        bpy.data.images.remove(old)
    img = bpy.data.images.new(name, w, h, alpha=True, float_buffer=False)
    img.pixels.foreach_set(np.ascontiguousarray(arr, np.float32).ravel())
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


def door_disc(ctx):
    """v3 前门圆（正面 X/Z 平面）：门外圈槽（--door-slot，默认 15）∪ LED 门玻璃槽顶点做扇区中位数圆拟合，
    门玻璃面 y = LED 槽门圆内最前点。返回 (中心 Vector(x, y_front, z), 直径, y_front)。失败回退包围盒。"""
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

    rp = verts_of(a.door_slot)
    gp = verts_of(a.decal_slot)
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


def load_led_image_rgba(img_path, out_path=None):
    """加载真实彩色程序显示屏原图：自动定位并裁切黑色圆形盘体（剔除圆外白底与顶边标注），
    将深黑/深棕盘底压为 0 发光，仅保留白色数码管/外弧、红绿字与彩色图标清晰自发光。"""
    raw_img = bpy.data.images.load(img_path, check_existing=False)
    w, h = raw_img.size[0], raw_img.size[1]
    pix = np.array(raw_img.pixels[:], dtype=np.float32).reshape((h, w, 4))
    bpy.data.images.remove(raw_img)
    rgb = pix[:, :, :3]
    # 定位主黑色圆形盘体（忽略圆外白底及顶部细小文字）
    lum = 0.299 * rgb[:, :, 0] + 0.587 * rgb[:, :, 1] + 0.114 * rgb[:, :, 2]
    dark = lum < 0.32
    row_cnt = dark.sum(axis=1)
    col_cnt = dark.sum(axis=0)
    ys = np.where(row_cnt > w * 0.12)[0]
    xs = np.where(col_cnt > h * 0.12)[0]
    if len(ys) > 10 and len(xs) > 10:
        y0, y1 = int(ys[0]), int(ys[-1]) + 1
        x0, x1 = int(xs[0]), int(xs[-1]) + 1
        cy, cx = 0.5 * (y0 + y1), 0.5 * (x0 + x1)
        side = int(max(y1 - y0, x1 - x0))
        half = side // 2
        # 构造居中正方形画布（超出边界填黑）
        crop = np.zeros((side, side, 4), dtype=np.float32)
        sy0 = max(0, int(cy - half))
        sx0 = max(0, int(cx - half))
        sy1 = min(h, sy0 + side)
        sx1 = min(w, sx0 + side)
        dy0 = max(0, half - int(cy))
        dx0 = max(0, half - int(cx))
        crop[dy0:dy0 + (sy1 - sy0), dx0:dx0 + (sx1 - sx0), :3] = rgb[sy0:sy1, sx0:sx1]
    else:
        side = min(w, h)
        y0, x0 = (h - side) // 2, (w - side) // 2
        crop = np.zeros((side, side, 4), dtype=np.float32)
        crop[:, :, :3] = rgb[y0:y0 + side, x0:x0 + side]

    # 圆形遮罩（半径 0.492 彻底去掉圆外白角）
    yy, xx = np.mgrid[0:side, 0:side].astype(np.float32)
    rr = np.sqrt(((xx + 0.5) / side - 0.5) ** 2 + ((yy + 0.5) / side - 0.5) ** 2)
    circ = np.clip((0.495 - rr) / 0.008, 0.0, 1.0)

    # 精确抠除深黑/深棕盘底：保留白色、红色、绿色、黄色及彩色图标
    cmax = crop[:, :, :3].max(axis=2)
    cmin = crop[:, :, :3].min(axis=2)
    sat = cmax - cmin
    # 背景深棕黑约为 RGB(0.11, 0.08, 0.07)，cmax~0.12, sat~0.04
    signal = np.maximum(cmax, sat * 1.45)
    mask = np.clip((signal - 0.16) / 0.14, 0.0, 1.0) * circ

    out_rgba = np.zeros((side, side, 4), dtype=np.float32)
    out_rgba[:, :, :3] = crop[:, :, :3] * mask[:, :, None]
    out_rgba[:, :, 3] = mask

    img = bpy.data.images.new("ZGN_LED_real", width=side, height=side, alpha=True, float_buffer=False)
    img.colorspace_settings.name = "sRGB"
    img.pixels.foreach_set(out_rgba.ravel())
    img.pack()
    if out_path:
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        img.filepath_raw = out_path
        img.file_format = "PNG"
        img.save()
    return img


def mat_led_glass(ctx):
    """前门：高光深邃钢琴黑玻璃 + 沿前门法线（-Y）正面投影的自发光 LED 面板（std/hot 两态可动画切换）。
    v3：投影平面 = Blender X/Z（u→+X 右，v→+Z 上，正面镜头看去正立且不镜像）；
    发光遮罩 = 物体空间法线 -Y 分量（只有朝前的门玻璃面发光，门边/侧面不拉丝；s09 旋转实例同样正确）。"""
    a = ctx.args
    c, door_size, yf = door_disc(ctx)
    size = a.led_diameter if (a.led_diameter and a.led_diameter > 0.0) else door_size
    try:
        ox, oz = [float(v) for v in a.led_offset.split(",")]
    except ValueError:
        ox, oz = 0.0, 0.0
    c = c + Vector((ox, 0.0, oz)) * ctx.mm
    ctx.led_disc = dict(center=Vector((c.x, yf, c.z)), size=size, yfront=yf)
    tex_dir = os.path.join(ctx.out, "textures")
    t0 = time.time()
    if a.led_image and os.path.isfile(a.led_image):
        img_std = load_led_image_rgba(a.led_image, os.path.join(tex_dir, "led_real_cropped.png"))
        img_hot = img_std
        log("LED 真实彩屏贴图加载 %.1fs（文件 %s，物理外径 %.3f m = %.1f cm，门玻璃直径 %.3f m）"
            % (time.time() - t0, os.path.basename(a.led_image), size, size * 100.0, door_size))
    else:
        img_std = np_to_image("ZGN_LED_std", make_led_decal(a.decal_res, "std", a.led_layout, a.led_scale),
                              os.path.join(tex_dir, "led_touch_88-8_std.png"))
        img_hot = np_to_image("ZGN_LED_hot", make_led_decal(a.decal_res, "hot", a.led_layout, a.led_scale),
                              os.path.join(tex_dir, "led_touch_95C_hot.png"))
        log("LED 程序化贴图生成 %.1fs（槽 %d，物理外径 %.3f m = %.1f cm，门玻璃直径 %.3f m，layout=%s）"
            % (time.time() - t0, a.decal_slot, size, size * 100.0, door_size, a.led_layout))

    m, nt, out = new_mat("ZGN_led_glass")
    sset(m.cycles, "emission_sampling", "NONE")   # 大面数发光不进光源树：省显存、降噪点
    glass = principled(nt, LED_GLASS_OPAQUE, 200, 300)
    tc = N(nt, "ShaderNodeTexCoord", -1600, 0)
    sxyz = N(nt, "ShaderNodeSeparateXYZ", -1450, 100)
    nt.links.new(tc.outputs["Object"], sxyz.inputs[0])
    cxz = N(nt, "ShaderNodeCombineXYZ", -1300, 100)          # 正面投影：(X, Z) → (u, v)
    nt.links.new(sxyz.outputs["X"], cxz.inputs["X"])
    nt.links.new(sxyz.outputs["Z"], cxz.inputs["Y"])
    mp = N(nt, "ShaderNodeMapping", -1150, 0, vector_type="POINT")
    nt.links.new(cxz.outputs["Vector"], mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (1.0 / size, 1.0 / size, 1.0)
    mp.inputs["Location"].default_value = (0.5 - c.x / size, 0.5 - c.z / size, 0.0)
    ems = []
    for i, img in enumerate((img_std, img_hot)):
        it = N(nt, "ShaderNodeTexImage", -850, 100 - 320 * i, extension="CLIP", interpolation="Cubic")
        it.image = img
        nt.links.new(mp.outputs["Vector"], it.inputs["Vector"])
        em = N(nt, "ShaderNodeEmission", 200, -200 - 200 * i)
        nt.links.new(it.outputs["Color"], em.inputs["Color"])
        ems.append(em)
    sepn = N(nt, "ShaderNodeSeparateXYZ", -900, -600)
    nt.links.new(tc.outputs["Normal"], sepn.inputs[0])      # 物体空间法线（随 s09 实例旋转）
    front = map_range(nt, sepn.outputs["Y"], -0.85, -0.55, 1.0, 0.0, x=-650, y=-600)   # 法线朝 -Y → 1
    gain = N(nt, "ShaderNodeValue", -650, -800)
    gain.label = "LED_Gain"
    gain.outputs[0].default_value = a.led_gain
    strength = math_node(nt, "MULTIPLY", front, gain.outputs[0], x=-400, y=-650)
    for em in ems:
        nt.links.new(strength, em.inputs["Strength"])
    hotv = N(nt, "ShaderNodeValue", 200, -650)
    hotv.label = "LED_Hot"
    hotv.outputs[0].default_value = 0.0
    mxe = N(nt, "ShaderNodeMixShader", 450, -250)
    nt.links.new(hotv.outputs[0], mxe.inputs[0])
    nt.links.new(ems[0].outputs[0], mxe.inputs[1])
    nt.links.new(ems[1].outputs[0], mxe.inputs[2])
    add = N(nt, "ShaderNodeAddShader", 700, 0)
    nt.links.new(glass.outputs["BSDF"], add.inputs[0])
    nt.links.new(mxe.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    ctx.led = dict(mat=m, bsdf=glass, gain=gain.outputs[0], hot=hotv.outputs[0])
    return m


def reset_led(ctx):
    led = ctx.led
    if led["mat"].node_tree.animation_data:
        led["mat"].node_tree.animation_data_clear()
    for k, v in LED_GLASS_OPAQUE.items():
        setin(led["bsdf"], k, v)
    led["gain"].default_value = ctx.args.led_gain
    led["hot"].default_value = 0.0


def build_materials(ctx):
    mats = {}
    skirt_z = ctx.args.skirt_ratio * TARGET_HEIGHT
    for v in BODY_VARIANTS:
        mats["body_" + v] = mat_body(v, skirt_z)
    for name, spec in PRESETS.items():
        mats[name] = mat_preset(name, spec)
    mats["led_glass"] = mat_led_glass(ctx)
    ctx.mats = mats
    log("PBR 材质库：%d 个（%s）" % (len(mats), "裙边分界 z=%.4f m" % skirt_z if skirt_z > 0
                                     else "无裙边，整机统一 银灰/珠光白"))


def build_slot_map(a):
    sm = dict(DEFAULT_SLOT_MAP)
    valid = set(PRESETS) | {"body_paint", "led_glass"}
    for item in filter(None, (x.strip() for x in a.remap.split(","))):
        k, v = item.split("=")
        if v.strip() not in valid:
            raise SystemExit("--remap 预设名无效：%s（可选：%s）" % (v, ", ".join(sorted(valid))))
        sm[int(k)] = v.strip()
    if a.decal_slot != 12 and sm.get(12) == "led_glass":
        sm[12] = "piano_black"       # LED 改投到其它槽时，顶盖外层退回钢琴黑
    sm[a.decal_slot] = "led_glass"
    return sm


def assign_pbr(ctx):
    """按槽名精准赋材质：只替换 slot.material，绝不 clear 材质槽。"""
    obj = ctx.obj
    n0 = len(obj.material_slots)
    for idx, sid in enumerate(ctx.slot_ids):
        preset = ctx.slot_map.get(sid, "frame_plastic") if sid is not None else "frame_plastic"
        mat = ctx.mats["body_grey"] if preset == "body_paint" else ctx.mats[preset]
        slot = obj.material_slots[idx]
        slot.link = "DATA"
        slot.material = mat
    assert len(obj.material_slots) == n0, "材质槽数量发生变化！"
    lines = ["  %-22s → %s" % ("Material%s" % sid, ctx.slot_map.get(sid, "frame_plastic"))
             for sid in ctx.slot_ids if sid is not None]
    log("25 槽 PBR 映射完成（槽位数 %d 保持不变）：\n%s" % (n0, "\n".join(lines)))


def apply_variant(ctx, ob, variant):
    mat = ctx.mats["body_" + variant]
    for idx, sid in enumerate(ctx.slot_ids):
        if ctx.slot_map.get(sid) == "body_paint":
            slot = ob.material_slots[idx]
            slot.link = "OBJECT"
            slot.material = mat


# =============================================================================
# 6. 世界、灯光、地面、相机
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


def clear_rigs(ctx):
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
    for m in [m for m in bpy.data.materials if m.name.startswith("RIGM_") and m.users == 0]:
        bpy.data.materials.remove(m)
    if getattr(ctx, "led", None):
        reset_led(ctx)
    ctx.obj.location = (0, 0, 0)
    ctx.obj.rotation_euler = (0, 0, 0)
    ctx.obj.hide_render = False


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
    """渐变柔光箱：横向 1-|2u-1|^p 软边衰减 × 纵向上亮下暗；仅正面发光。"""
    m, nt, out = new_mat("RIGM_" + name)
    sset(m.cycles, "emission_sampling", "FRONT")
    tc = N(nt, "ShaderNodeTexCoord", -1200, 0)
    sep = N(nt, "ShaderNodeSeparateXYZ", -1000, 0)
    nt.links.new(tc.outputs["UV"], sep.inputs[0])
    a = math_node(nt, "MULTIPLY_ADD", sep.outputs["X"], 2.0, -1.0, x=-800, y=100)
    a = math_node(nt, "ABSOLUTE", a, x=-650, y=100)
    a = math_node(nt, "POWER", a, sharp, x=-500, y=100)
    a = math_node(nt, "SUBTRACT", 1.0, a, x=-350, y=100)
    g = math_node(nt, "MULTIPLY_ADD", sep.outputs["Y"], 0.65, 0.35, x=-800, y=-150)
    s = math_node(nt, "MULTIPLY", a, g, x=-200, y=0)
    s = math_node(nt, "MULTIPLY", s, strength, x=-50, y=0)
    s.node.label = "CARD_STRENGTH"
    geo = N(nt, "ShaderNodeNewGeometry", -500, -350)
    front = math_node(nt, "SUBTRACT", 1.0, geo.outputs["Backfacing"], x=-200, y=-300)
    s = math_node(nt, "MULTIPLY", s, front, x=100, y=0)
    em = N(nt, "ShaderNodeEmission", 400, 0)
    em.inputs["Color"].default_value = (*color, 1.0)
    nt.links.new(s, em.inputs["Strength"])
    nt.links.new(em.outputs[0], out.inputs["Surface"])
    return m


def add_card(coll, name, target, az, el, dist, w, h, strength, color=(1, 1, 1), sharp=2.5):
    ob = bpy.data.objects.new(name, plane_mesh("RIG_" + name, w, h))
    ob.data.materials.append(mat_card(name, strength, color, sharp))
    coll.objects.link(ob)
    orient_to(ob, target + dir_from(az, el) * dist, target)
    ob.visible_camera = False
    ob.visible_shadow = False
    return ob


def add_flag(coll, name, target, az, el, dist, w, h):
    """负补光旗板：纯黑零反射，相机不可见，但在金属/钢琴漆上反射出暗带勾勒形体。"""
    m, nt, out = new_mat("RIGM_" + name)
    b = principled(nt, {"Base Color": (0, 0, 0), "Roughness": 1.0, "Specular IOR Level": 0.0}, 300, 0)
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    ob = bpy.data.objects.new(name, plane_mesh("RIG_" + name, w, h))
    ob.data.materials.append(m)
    coll.objects.link(ob)
    orient_to(ob, target + dir_from(az, el) * dist, target)
    ob.visible_camera = False
    return ob


def add_area(coll, name, target, az, el, dist, size, power, color=(1, 1, 1), glossy=False):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "SQUARE"
    ld.size = size
    ld.energy = power
    ld.color = color
    ob = bpy.data.objects.new(name, ld)
    coll.objects.link(ob)
    orient_to(ob, target + dir_from(az, el) * dist, target, "-Z")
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


RIGS = {
    # (类型, 名称, az, el, 距离×k, 宽×k, 高×k, 强度, 颜色, 锐度)
    "studio": [
        ("card", "key_softbox", -50, 22, 0.90, 0.50, 1.20, 6.0, (1.0, 0.97, 0.93), 2.5),
        ("card", "strip_R", 70, 12, 0.80, 0.16, 1.30, 7.0, (0.93, 0.97, 1.0), 6.0),
        ("card", "rim_L", -135, 18, 0.85, 0.16, 1.20, 9.0, (1.0, 1.0, 1.0), 6.0),
        ("card", "rim_R", 135, 18, 0.85, 0.16, 1.20, 7.5, (0.93, 0.97, 1.0), 6.0),
        ("card", "top_gradient", 0, 78, 0.80, 1.00, 0.70, 3.5, (1.0, 1.0, 1.0), 2.0),
        # v3 前门钢琴黑玻璃：正前方低位横向柔光条 → 门玻璃下半部一条柔和渐变倒影（正面/±45° 均可见）
        ("card", "door_glint", 0, -5, 1.00, 1.20, 0.16, 1.6, (1.0, 0.98, 0.95), 2.0),
        ("flag", "neg_fill_R", 32, 6, 0.60, 0.45, 1.10),
        ("flag", "neg_fill_L_far", -95, 4, 1.00, 0.35, 0.90),
        ("area", "fill_front", 10, 8, 2.00, 1.50, 18.0, (1.0, 1.0, 1.0)),
    ],
    "s04": [
        ("card", "key_softbox", -60, 22, 0.90, 0.45, 1.10, 3.0, (1.0, 0.97, 0.94), 2.5),
        ("card", "strip_R", 80, 12, 0.80, 0.14, 1.30, 4.0, (0.90, 0.95, 1.0), 6.0),
        ("card", "rim_L_warm", -140, 20, 0.85, 0.16, 1.20, 6.0, (1.0, 0.80, 0.60), 6.0),
        ("card", "rim_R_cool", 140, 20, 0.85, 0.16, 1.20, 6.0, (0.80, 0.90, 1.0), 6.0),
        ("card", "top_gradient", 180, 70, 0.80, 0.90, 0.60, 1.5, (1.0, 1.0, 1.0), 2.0),
        ("card", "door_glint", 0, -5, 1.00, 1.10, 0.14, 0.9, (1.0, 0.96, 0.92), 2.0),
        ("flag", "neg_fill_R", 30, 6, 0.60, 0.45, 1.10),
        ("area", "fill_front", 10, 15, 2.00, 1.50, 6.0, (1.0, 1.0, 1.0)),
    ],
    "s06": [
        ("card", "key_low", -45, 4, 0.70, 0.50, 0.50, 6.0, (1.0, 0.97, 0.93), 2.5),   # v3：压低掠射底部立脚
        ("card", "rim_back_low", 170, 6, 0.90, 1.20, 0.25, 12.0, (1.0, 1.0, 1.0), 3.0),
        ("card", "strip_R", 80, 8, 0.75, 0.16, 0.90, 6.0, (0.93, 0.97, 1.0), 6.0),
        ("card", "top_gradient", 0, 75, 0.80, 0.90, 0.60, 2.5, (1.0, 1.0, 1.0), 2.0),
        ("flag", "neg_fill_R", 35, 3, 0.55, 0.45, 0.60),
        ("area", "fill_front", 0, 10, 1.60, 1.20, 10.0, (1.0, 0.98, 0.95)),
    ],
}


def build_rig(coll, kind, target, k=1.0, az_off=0.0):
    for it in RIGS[kind]:
        if it[0] == "card":
            _, n, az, el, d, w, h, s, col, sh = it
            add_card(coll, n, target, az + az_off, el, d * k, w * k, h * k, s, col, sh)
        elif it[0] == "flag":
            _, n, az, el, d, w, h = it
            add_flag(coll, n, target, az + az_off, el, d * k, w * k, h * k)
        else:
            _, n, az, el, d, size, pw, col = it
            add_area(coll, n, target, az + az_off, el, d * k, size * k, pw * k * k, col)


def floor_mat(name, color, rough, coat=0.0):
    m, nt, out = new_mat("RIGM_" + name)
    b = principled(nt, {"Base Color": color, "Roughness": rough, "Coat Weight": coat, "Coat Roughness": 0.05}, 300, 0)
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    return m


def marble_mat():
    """程序化白色大理石：噪波扭曲 → 波纹条带 → 色带出灰色纹理脉络；抛光清漆。"""
    m, nt, out = new_mat("RIGM_marble")
    tc = N(nt, "ShaderNodeTexCoord", -1500, 0)
    mp = N(nt, "ShaderNodeMapping", -1300, 0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (2.2, 2.2, 2.2)
    mp.inputs["Rotation"].default_value = (0.0, 0.0, 0.6)
    nz = N(nt, "ShaderNodeTexNoise", -1100, -200)
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 2.5
    nz.inputs["Detail"].default_value = 10.0
    nz.inputs["Roughness"].default_value = 0.6
    vm = N(nt, "ShaderNodeVectorMath", -900, 0, operation="MULTIPLY_ADD")
    nt.links.new(nz.outputs["Color"], vm.inputs[0])
    vm.inputs[1].default_value = (0.6, 0.6, 0.6)
    nt.links.new(mp.outputs["Vector"], vm.inputs[2])
    wv = N(nt, "ShaderNodeTexWave", -700, 0, wave_type="BANDS", bands_direction="X")
    nt.links.new(vm.outputs[0], wv.inputs["Vector"])
    wv.inputs["Scale"].default_value = 1.6
    wv.inputs["Distortion"].default_value = 9.0
    wv.inputs["Detail"].default_value = 6.0
    ramp = N(nt, "ShaderNodeValToRGB", -450, 0)
    el = ramp.color_ramp.elements
    el[0].position, el[0].color = 0.0, (0.30, 0.31, 0.33, 1)
    el[1].position, el[1].color = 1.0, (0.86, 0.85, 0.83, 1)
    e = el.new(0.07)
    e.color = (0.76, 0.75, 0.73, 1)
    nt.links.new(wv.outputs["Fac"], ramp.inputs["Fac"])
    b = principled(nt, {"Roughness": 0.16, "Coat Weight": 0.6, "Coat Roughness": 0.03}, 0, 0)
    nt.links.new(ramp.outputs["Color"], _sock(b, "Base Color"))
    nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
    return m


def add_plane(coll, name, size, mat, z=0.0, catcher=False):
    ob = bpy.data.objects.new(name, plane_mesh("RIG_" + name, size, size))
    if mat:
        ob.data.materials.append(mat)
    ob.location = (0, 0, z)
    coll.objects.link(ob)
    if catcher:
        ob.is_shadow_catcher = True
    return ob


def add_cyclorama(coll, name, mat, y_back=1.2, R=0.9, width=8.0, front=-6.0, top=4.0, seg=24):
    prof = [(front, 0.0), (y_back - R, 0.0)]
    for i in range(1, seg + 1):
        th = -math.pi / 2 + (math.pi / 2) * i / seg
        prof.append((y_back - R + R * math.cos(th), R + R * math.sin(th)))
    prof.append((y_back, top))
    n = len(prof)
    verts = [(x, y, z) for x in (-width / 2, width / 2) for (y, z) in prof]
    faces = [(i, i + 1, n + i + 1, n + i) for i in range(n - 1)]
    me = bpy.data.meshes.new("RIG_" + name)
    me.from_pydata(verts, [], faces)
    me.update()
    me.polygons.foreach_set("use_smooth", [True] * len(me.polygons))
    me.materials.append(mat)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    return ob


def add_camera(ctx, coll, name, lens, fstop=None):
    cd = bpy.data.cameras.new(name)
    cd.lens = lens
    cd.sensor_fit = "AUTO"
    cd.sensor_width = 36.0
    cd.clip_start = 0.005
    cd.clip_end = 200.0
    if fstop:
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = fstop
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
        cam.data.dof.focus_distance = max(0.05, focus)
        cam.keyframe_insert("location", frame=f)
        cam.keyframe_insert("rotation_quaternion", frame=f)
        cam.data.keyframe_insert("lens", frame=f)
        cam.data.keyframe_insert("dof.focus_distance", frame=f)


def key_socket(sock, f, val):
    sock.default_value = val
    sock.keyframe_insert("default_value", frame=f)


# =============================================================================
# 7. 渲染设置 / 设备 / 降噪 / 断点续渲 / 验收
# =============================================================================
def setup_device(ctx):
    sc = ctx.scene
    sc.render.engine = "CYCLES"
    if getattr(ctx, "device", None):
        sc.cycles.device = "CPU" if ctx.device == "CPU" else "GPU"
        return ctx.device
    pref = ctx.args.device
    order = {"auto": ["OPTIX", "CUDA"], "optix": ["OPTIX"], "cuda": ["CUDA"], "cpu": []}[pref]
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


def setup_render(ctx, mode, w, h, transparent=False, rgba16=False):
    sc, a = ctx.scene, ctx.args
    dev = setup_device(ctx)
    c = sc.cycles
    samples = DEFAULT_SAMPLES[mode]
    if mode == "diagnostic" and a.diag_samples:
        samples = a.diag_samples
    elif mode != "diagnostic" and a.samples:
        samples = a.samples
    c.samples = samples
    c.use_adaptive_sampling = True
    c.adaptive_threshold = a.adaptive_threshold or DEFAULT_THRESH[mode]
    c.adaptive_min_samples = 0
    sset(c, "time_limit", a.time_limit)
    # 自适应降噪：GPU OIDN（Turing 支持）优先，或 OptiX AI 降噪
    if a.denoiser == "off":
        c.use_denoising = False
    else:
        c.use_denoising = True
        want = "OPTIX" if (a.denoiser == "optix" and dev == "OPTIX") else "OPENIMAGEDENOISE"
        sset(c, "denoiser", want)
        sset(c, "denoising_input_passes", "RGB_ALBEDO_NORMAL")
        sset(c, "denoising_prefilter", "ACCURATE")
        sset(c, "denoising_quality", "HIGH")
        sset(c, "denoising_use_gpu", dev != "CPU")
    c.max_bounces = 12
    c.diffuse_bounces = 3
    c.glossy_bounces = 6
    c.transmission_bounces = 8
    c.volume_bounces = 1
    c.transparent_max_bounces = 16
    c.caustics_reflective = False
    c.caustics_refractive = False
    c.blur_glossy = 0.5
    c.sample_clamp_direct = 0.0
    c.sample_clamp_indirect = 6.0
    sset(c, "use_light_tree", True)
    sset(c, "volume_step_rate", 2.0)
    sset(c, "volume_max_steps", 256)
    sset(c, "use_auto_tile", True)
    sset(c, "tile_size", 2048)
    sset(c, "texture_limit_render", "4096")
    c.seed = 7
    sset(c, "use_animated_seed", mode in ANIM)
    c.film_exposure = 1.0
    r = sc.render
    r.use_persistent_data = True                  # 动画逐帧复用 BVH/着色器：648 万面只构建一次
    r.film_transparent = transparent
    r.resolution_x, r.resolution_y = w, h
    r.resolution_percentage = max(1, min(100, a.res_scale))
    r.pixel_aspect_x = r.pixel_aspect_y = 1.0
    r.fps, r.fps_base = 24, 1.0
    r.use_motion_blur = False
    r.use_simplify = False
    sset(r, "filter_size", 1.2)
    ims = r.image_settings
    ims.file_format = "PNG"
    ims.color_mode = "RGBA" if transparent else "RGB"
    ims.color_depth = "16" if rgba16 else "8"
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
    log("渲染设置[%s]：%dx%d@%d%%  samples=%d  阈值=%.3f  降噪=%s  色彩=%s/%s" % (
        mode, w, h, r.resolution_percentage, c.samples, c.adaptive_threshold,
        getattr(c, "denoiser", "?") if c.use_denoising else "off", vs.view_transform, vs.look))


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
    if png_complete(final) and not ctx.args.force:
        return False
    os.makedirs(os.path.dirname(final), exist_ok=True)
    tmp = final[:-4] + ".partial.png"
    t0 = time.time()
    bpy.ops.render.render(write_still=False)
    bpy.data.images["Render Result"].save_render(filepath=tmp, scene=ctx.scene)
    os.replace(tmp, final)
    log("  ✔ %s（%.1fs）" % (os.path.relpath(final, ctx.out), time.time() - t0))
    return True


def load_pixels(path):
    img = bpy.data.images.load(path, check_existing=False)
    try:
        img.colorspace_settings.name = "Non-Color"   # 读取编码值（16bit PNG 不做线性化）
    except TypeError:
        pass
    w, h, ch = img.size[0], img.size[1], img.channels
    px = np.empty(w * h * ch, np.float32)
    img.pixels.foreach_get(px)
    bpy.data.images.remove(img)
    return px.reshape(h, w, ch)


def qa_image(ctx, path, kind):
    """自动验收：主体覆盖率 / 平均亮度 / 高光削顶比例 / 暗部死黑比例。"""
    try:
        px = load_pixels(path)
    except RuntimeError as e:
        log("  [qa] 读取失败 %s: %s" % (path, e))
        return
    rgb = px[..., :3]
    a = px[..., 3] if (px.shape[2] == 4 and kind == "card") else np.ones(px.shape[:2], np.float32)
    m = a > 0.5
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    if not m.any():
        m = np.ones_like(m)
    rec = dict(file=os.path.relpath(path, ctx.out), coverage=round(float((a > 0.5).mean()), 4),
               mean_lum=round(float(lum[m].mean()), 4), p99_lum=round(float(np.percentile(lum[m], 99)), 4),
               clip=round(float((rgb.max(-1)[m] >= 0.995).mean()), 5), crush=round(float((lum[m] < 0.01).mean()), 4))
    warn = []
    if rec["clip"] > 0.02:
        warn.append("高光削顶>2%：降低 --exposure 或柔光箱强度")
    if rec["mean_lum"] < 0.10:
        warn.append("整体偏暗：提高 --exposure")
    if rec["crush"] > 0.30:
        warn.append("暗部死黑>30%：增大 fill_front")
    if kind == "card" and rec["coverage"] < 0.12:
        warn.append("主体占比过小")
    rec["warnings"] = warn
    ctx.qa.append(rec)
    log("  [qa] cov=%.3f mean=%.3f p99=%.3f clip=%.4f crush=%.3f %s" % (
        rec["coverage"], rec["mean_lum"], rec["p99_lum"], rec["clip"], rec["crush"], "⚠ " + "; ".join(warn) if warn else "OK"))


def write_qa(ctx):
    p = os.path.join(ctx.out, "logs", "qa_report.json")
    old = []
    if os.path.isfile(p):
        try:
            with open(p, encoding="utf-8") as fh:
                old = json.load(fh)
        except (OSError, ValueError):
            old = []
    keep = {r["file"]: r for r in old}
    for r in ctx.qa:
        keep[r["file"]] = r
    with open(p, "w", encoding="utf-8") as fh:
        json.dump(list(keep.values()), fh, ensure_ascii=False, indent=1)


def render_sequence(ctx, out_dir, prefix, total):
    frames = parse_frames(ctx.args.frames, total, ctx.args.frame_step)
    ctx.scene.frame_start, ctx.scene.frame_end = 1, total
    if ctx.args.save_blend:
        bp = os.path.join(ctx.out, "blend", prefix + ".blend")
        os.makedirs(os.path.dirname(bp), exist_ok=True)
        bpy.ops.wm.save_as_mainfile(filepath=bp, copy=True, compress=False)
        log("场景已保存 %s" % bp)
    if ctx.args.dry_run:
        log("dry-run：跳过渲染 %s（%d 帧）" % (prefix, len(frames)))
        return
    todo = [f for f in frames if ctx.args.force or not png_complete(os.path.join(out_dir, "%s_%04d.png" % (prefix, f)))]
    log("%s：共 %d 帧，已完成 %d，待渲 %d（断点续渲）" % (prefix, len(frames), len(frames) - len(todo), len(todo)))
    t_start, n_done = time.time(), 0
    for f in todo:
        final = os.path.join(out_dir, "%s_%04d.png" % (prefix, f))
        ctx.scene.frame_set(f)
        render_still(ctx, final)
        n_done += 1
        avg = (time.time() - t_start) / n_done
        log("  %s 帧 %d  进度 %d/%d  均速 %.1fs/帧  预计剩余 %.1f 分钟" % (
            prefix, f, n_done, len(todo), avg, avg * (len(todo) - n_done) / 60.0))
        if f == todo[0] or f % 24 == 0:
            qa_image(ctx, final, "frame")
            write_qa(ctx)
        with open(os.path.join(ctx.out, "logs", "progress_%s.json" % prefix), "w") as fh:
            json.dump(dict(prefix=prefix, done=n_done, todo=len(todo), avg_sec=avg, last=f), fh)
    if ctx.args.encode:
        encode_mp4(ctx, out_dir, prefix, total)


def encode_mp4(ctx, out_dir, prefix, total):
    ff = shutil.which("ffmpeg")
    missing = [f for f in range(1, total + 1) if not png_complete(os.path.join(out_dir, "%s_%04d.png" % (prefix, f)))]
    if not ff or missing:
        log("跳过 MP4 封装（ffmpeg=%s，缺帧 %d）" % (bool(ff), len(missing)))
        return
    mp4 = os.path.join(out_dir, prefix + ".mp4")
    cmd = [ff, "-y", "-loglevel", "error", "-framerate", "24", "-i", os.path.join(out_dir, prefix + "_%04d.png"),
           "-c:v", "libx264", "-preset", "slow", "-crf", "14", "-pix_fmt", "yuv420p", "-movflags", "+faststart", mp4]
    subprocess.run(cmd, check=False)
    log("MP4 → %s" % mp4)


# =============================================================================
# 8. 模式：diagnostic（25 槽位彩色 ID 诊断）
# =============================================================================
def slot_color(i):
    h = (i * 0.618033988749895) % 1.0
    return colorsys.hsv_to_rgb(h, 0.78, 0.95 if i % 2 == 0 else 0.72)


def obj_mm_bbox(ctx, mn, mx):
    """归一化坐标 → 原始 OBJ 毫米坐标（逆归一化矩阵 + 逆轴向转换），用于与简报表格核对。"""
    flat = [float(v) for v in ctx.obj["zgn_norm_matrix"]]
    M = Matrix([flat[i * 4:(i + 1) * 4] for i in range(4)])
    up = ctx.obj.get("zgn_up", "Y")
    AC = axis_conversion(from_forward="-Z", from_up="Y", to_forward="Y", to_up="Z").to_4x4() if up == "Y" else Matrix.Identity(4)
    inv = AC.inverted() @ M.inverted()
    pts = [inv @ c for c in bbox_corners(mn, mx)]
    return ([round(min(p[i] for p in pts), 1) for i in range(3)], [round(max(p[i] for p in pts), 1) for i in range(3)])


def write_slot_report(ctx, d_out, colors=None):
    os.makedirs(d_out, exist_ok=True)
    rows = []
    for idx, sid in enumerate(ctx.slot_ids):
        if sid is None or sid not in ctx.stats:
            continue
        st = ctx.stats[sid]
        omn, omx = obj_mm_bbox(ctx, st["min"], st["max"])
        col = colors.get(sid) if colors else None
        rows.append(dict(slot=sid, slot_index=idx, faces=st["faces"], brief_faces=BRIEF_FACES.get(sid),
                         faces_match=(BRIEF_FACES.get(sid) == st["faces"]) if sid in BRIEF_FACES else None,
                         preset=ctx.slot_map.get(sid, "frame_plastic"), note=SLOT_NOTES.get(sid, ""),
                         bbox_m=[[round(v, 4) for v in st["min"]], [round(v, 4) for v in st["max"]]],
                         bbox_obj_mm=[omn, omx],
                         diag_hex=("#%02X%02X%02X" % tuple(int(c * 255) for c in col)) if col else None))
    rows.sort(key=lambda r: r["slot"])
    with open(os.path.join(d_out, "slot_report.json"), "w", encoding="utf-8") as fh:
        json.dump(rows, fh, ensure_ascii=False, indent=1)
    L = ["# 25 材质槽诊断报告", "", "| 槽 | 诊断色 | 面数 | 简报面数 | 核对 | 预设材质 | 原始包围盒 X/Y/Z (mm) | 研判 |",
         "|---:|---|---:|---:|:--:|---|---|---|"]
    for r in rows:
        mn, mx = r["bbox_obj_mm"]
        L.append("| %d | %s | %d | %s | %s | `%s` | [%.1f,%.1f] / [%.1f,%.1f] / [%.1f,%.1f] | %s |" % (
            r["slot"], r["diag_hex"] or "-", r["faces"], r["brief_faces"] or "-",
            {True: "✔", False: "✘", None: "-"}[r["faces_match"]], r["preset"],
            mn[0], mx[0], mn[1], mx[1], mn[2], mx[2], r["note"]))
    with open(os.path.join(d_out, "slot_report.md"), "w", encoding="utf-8") as fh:
        fh.write("\n".join(L) + "\n")
    bad = [r["slot"] for r in rows if r["faces_match"] is False]
    log("槽位报告已写出（%d 槽；面数与简报不一致：%s）" % (len(rows), bad or "无"))


def run_diagnostic(ctx):
    d_out = os.path.join(ctx.out, "diagnostic")
    os.makedirs(os.path.join(d_out, "thumbs"), exist_ok=True)
    setup_render(ctx, "diagnostic", 1024, 1024)
    ctx.scene.world = make_world("W_diag", (0.75, 0.76, 0.78), (0.9, 0.9, 0.92), (1.0, 1.0, 1.0), 1.0)
    coll = new_rig("diag")
    sun = bpy.data.lights.new("diag_sun", "SUN")
    sun.energy = 2.0
    sun.angle = math.radians(20)
    so = bpy.data.objects.new("diag_sun", sun)
    coll.objects.link(so)
    so.rotation_mode = "QUATERNION"
    so.rotation_quaternion = (-dir_from(-40, 50)).to_track_quat("-Z", "Y")

    t0 = time.time()
    co, ls, lt, mi, lv = mesh_arrays(ctx.obj.data)
    pieces, colors = {}, {}
    for idx, sid in enumerate(ctx.slot_ids):
        mask = mi == idx
        if sid is None or not mask.any():
            continue
        colors[sid] = slot_color(sid)
        m, nt, out = new_mat("RIGM_diag_%02d" % sid)
        b = principled(nt, {"Base Color": colors[sid], "Roughness": 0.45}, 300, 0)
        nt.links.new(b.outputs["BSDF"], out.inputs["Surface"])
        me = build_mesh_subset("RIG_DIAG_S%02d" % sid, co, ls, lt, mi, lv, mask, [m], mat_index=0)
        try:
            me.shade_smooth()
            me.set_sharp_from_angle(angle=math.radians(ctx.args.smooth_angle))
        except AttributeError:
            pass
        ob = bpy.data.objects.new("DIAG_S%02d" % sid, me)
        coll.objects.link(ob)
        pieces[sid] = ob
    del co, ls, lt, mi, lv
    ctx.obj.hide_render = True    # 原始网格（25 槽完整保留）只隐藏，不修改
    log("诊断：按槽拆分 %d 个临时对象 %.1fs" % (len(pieces), time.time() - t0))
    write_slot_report(ctx, d_out, colors)

    cam = add_camera(ctx, coll, "diag_cam", 50.0)
    allc = bbox_corners(ctx.stats["_all"]["min"], ctx.stats["_all"]["max"])
    center = (Vector(ctx.stats["_all"]["min"]) + Vector(ctx.stats["_all"]["max"])) * 0.5

    def shoot(name, az, el, pts, tgt, fill=0.88):
        D = fit_distance(pts, tgt, dir_from(az, el), cam.data.lens, 1.0, fill)
        look_at(cam, tgt + dir_from(az, el) * D, tgt)
        if not ctx.args.dry_run:
            render_still(ctx, os.path.join(d_out, name + ".png"))

    for name, az, el in (("front", 0, 8), ("right", 90, 8), ("back", 180, 12), ("left", -90, 8),
                         ("top", 0, 89), ("iso", 35, 28)):
        shoot("diag_view_" + name, az, el, allc, center)
    shell = [s for s in pieces if ctx.slot_map.get(s) in SHELL_PRESETS]
    for s in shell:
        pieces[s].hide_render = True
    shoot("diag_view_internal_iso", 35, 28, allc, center)
    shoot("diag_view_internal_top", 0, 89, allc, center)
    for s in shell:
        pieces[s].hide_render = False

    ctx.scene.render.resolution_x = ctx.scene.render.resolution_y = 384
    thumbs = {}
    for sid, ob in sorted(pieces.items()):
        for o in pieces.values():
            o.hide_render = o is not ob
        st = ctx.stats[sid]
        pts = bbox_corners(st["min"], st["max"])
        tgt = (Vector(st["min"]) + Vector(st["max"])) * 0.5
        p = os.path.join(d_out, "thumbs", "slot_%02d.png" % sid)
        shoot(os.path.join("thumbs", "slot_%02d" % sid), 35, 28, pts, tgt, 0.9)
        thumbs[sid] = p
    for o in pieces.values():
        o.hide_render = False
    if not ctx.args.dry_run:
        diag_montage(ctx, d_out, thumbs, colors)
    clear_rigs(ctx)
    for m in [m for m in bpy.data.materials if m.name.startswith("RIGM_diag_") and m.users == 0]:
        bpy.data.materials.remove(m)
    log("诊断完成 → %s" % d_out)


def diag_montage(ctx, d_out, thumbs, colors):
    cell, cols = 400, 5
    rows = int(math.ceil(len(thumbs) / float(cols)))
    cv = Canvas(cell * cols, cell * rows, bg=(0.07, 0.07, 0.08))
    for k, sid in enumerate(sorted(thumbs)):
        r, c = divmod(k, cols)
        x0, y0 = c * cell, (rows - 1 - r) * cell
        if os.path.isfile(thumbs[sid]):
            cv.blit(load_pixels(thumbs[sid]), x0 + 8, y0 + 8)
        col = colors[sid]
        cv.rbox(x0 + cell / 2, y0 + 4, cell / 2 - 4, 4, 1, col)
        cv.rbox(x0 + 52, y0 + cell - 34, 44, 26, 6, (0.0, 0.0, 0.0), opacity=0.75)
        seven_seg(cv, "%02d" % sid, x0 + 18, y0 + cell - 52, 36, (1, 1, 1))
        cv.circle(x0 + 110, y0 + cell - 34, 12, col)
    np_to_image("RIG_diag_sheet", cv.rgba(), os.path.join(d_out, "diag_slots_contact_sheet.png"))
    lg = Canvas(5 * 220, 5 * 120, bg=(0.07, 0.07, 0.08))
    for k, sid in enumerate(sorted(colors)):
        r, c = divmod(k, 5)
        x0, y0 = c * 220, (4 - r) * 120
        lg.rbox(x0 + 55, y0 + 60, 40, 40, 8, colors[sid])
        seven_seg(lg, "%02d" % sid, x0 + 115, y0 + 38, 44, (1, 1, 1))
    np_to_image("RIG_diag_legend", lg.rgba(), os.path.join(d_out, "diag_legend.png"))
    for n in ("RIG_diag_sheet", "RIG_diag_legend"):
        if n in bpy.data.images:
            bpy.data.images.remove(bpy.data.images[n])


# =============================================================================
# 9. 模式：cards（5 角度 2K 透明底参考卡）
# =============================================================================
CARD_SHOTS = [  # 名称, az, el, 焦距, 区域, 光圈（az 0 = 正面 -Y，前开门正对镜头）
    ("01_front", 0, 6, 85.0, None, None),
    ("02_left45", -45, 10, 85.0, None, None),
    ("03_right45", 45, 10, 85.0, None, None),
    ("04_top45", 0, 45, 85.0, None, None),
    ("05_feet_closeup", -35, 2.5, 100.0, "feet", 4.0),   # v3：左前方贴地低机位 → 左前立脚 + 机身底角
]


def variants_of(a):
    return ["grey", "white"] if a.variant == "both" else [a.variant]


def run_cards(ctx):
    setup_render(ctx, "cards", 2048, 2048, transparent=True, rgba16=True)
    ctx.scene.world = make_world("W_cards", (0.03, 0.03, 0.035), (0.16, 0.17, 0.19), (0.45, 0.47, 0.50), 0.8)
    coll = new_rig("cards")
    center = Vector((0, 0, TARGET_HEIGHT * 0.5))
    build_rig(coll, "studio", center)
    if not ctx.args.no_shadow:
        add_plane(coll, "shadow_catcher", 6.0, floor_mat("catcher", (0.8, 0.8, 0.8), 0.5), catcher=True)
    ctx.led["gain"].default_value = ctx.args.led_gain
    cam = add_camera(ctx, coll, "card_cam", 85.0)
    mn, mx = ctx.stats["_all"]["min"], ctx.stats["_all"]["max"]
    allc = bbox_corners(mn, mx)
    feet = ctx.stats.get(ctx.args.feet_slot)
    for v in variants_of(ctx.args):
        apply_variant(ctx, ctx.obj, v)
        for name, az, el, lens, region, fstop in CARD_SHOTS:
            cam.data.lens = lens
            if region == "feet" and feet:   # 底部左前立脚（踩 Z=0）+ 机身底角贴地特写
                fmn = feet["min"]
                lo = (fmn[0] - 0.025, fmn[1] - 0.025, 0.0)
                hi = (fmn[0] + 0.075, fmn[1] + 0.075, max(0.045, feet["max"][2] + 0.03))
                pts = bbox_corners(lo, hi)
                tgt = Vector(((lo[0] + hi[0]) * 0.5, (lo[1] + hi[1]) * 0.5, 0.022))
                fill = 0.90
            elif region in ("feet", "base"):   # 无立脚槽时退回左前底角特写
                pts = bbox_corners((mn[0], mn[1], 0.0), (mn[0] * 0.05, mn[1] * 0.05, 0.09))
                tgt = Vector((mn[0] * 0.5, mn[1] * 0.5, 0.040))
                fill = 0.92
            else:
                pts, tgt, fill = allc, center, 0.86
            D = fit_distance(pts, tgt, dir_from(az, el), lens, 1.0, fill)
            loc = tgt + dir_from(az, el) * D
            if loc.z < 0.010:
                loc.z = 0.010
            look_at(cam, loc, tgt)
            cam.data.dof.use_dof = bool(fstop)
            if fstop:
                cam.data.dof.aperture_fstop = fstop
                cam.data.dof.focus_distance = (loc - tgt).length
            path = os.path.join(ctx.out, "cards", v, "card_%s_%s.png" % (name, v))
            if ctx.args.dry_run:
                continue
            if render_still(ctx, path) or not any(r["file"] == os.path.relpath(path, ctx.out) for r in ctx.qa):
                qa_image(ctx, path, "card")
        write_qa(ctx)
    clear_rigs(ctx)


# =============================================================================
# 10. 模式：S04（85mm 穿盖透视推进 + 95℃ 琥珀热能 + 蒸汽）
# =============================================================================
def steam_material(frames):
    m, nt, out = new_mat("RIGM_steam")
    tc = N(nt, "ShaderNodeTexCoord", -1600, 0)
    mp = N(nt, "ShaderNodeMapping", -1400, 200)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    mp.inputs["Scale"].default_value = (22.0, 22.0, 12.0)
    nz = N(nt, "ShaderNodeTexNoise", -1150, 200, noise_dimensions="4D")
    nt.links.new(mp.outputs["Vector"], nz.inputs["Vector"])
    nz.inputs["Scale"].default_value = 1.0
    nz.inputs["Detail"].default_value = 6.0
    nz.inputs["Roughness"].default_value = 0.6
    wisps = map_range(nt, nz.outputs["Fac"], 0.48, 0.78, x=-900, y=200)
    sep = N(nt, "ShaderNodeSeparateXYZ", -1150, -200)
    nt.links.new(tc.outputs["Generated"], sep.inputs[0])
    zz = sep.outputs["Z"]
    hprof = math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", 1.0, zz, x=-900, y=-150), zz, x=-750, y=-150)
    hprof = math_node(nt, "MULTIPLY", hprof, 4.0, x=-600, y=-150)
    dx = math_node(nt, "SUBTRACT", sep.outputs["X"], 0.5, x=-900, y=-350)
    dy = math_node(nt, "SUBTRACT", sep.outputs["Y"], 0.5, x=-900, y=-450)
    rad = math_node(nt, "SQRT", math_node(nt, "ADD", math_node(nt, "MULTIPLY", dx, dx, x=-750, y=-350),
                                          math_node(nt, "MULTIPLY", dy, dy, x=-750, y=-450), x=-600, y=-400), x=-450, y=-400)
    radial = map_range(nt, rad, 0.36, 0.5, 1.0, 0.0, x=-300, y=-400)   # 中心浓、贴壁淡
    gain = N(nt, "ShaderNodeValue", -300, -650)
    gain.label = "Steam_Gain"
    dens = math_node(nt, "MULTIPLY", wisps, hprof, x=-400, y=100)
    dens = math_node(nt, "MULTIPLY", dens, radial, x=-200, y=100)
    dens = math_node(nt, "MULTIPLY", dens, gain.outputs[0], x=0, y=100)
    dens = math_node(nt, "MULTIPLY", dens, 9.0, x=150, y=100)
    vol = N(nt, "ShaderNodeVolumePrincipled", 400, 0)
    vol.inputs["Color"].default_value = (0.92, 0.92, 0.94, 1)
    vol.inputs["Anisotropy"].default_value = 0.35
    nt.links.new(dens, vol.inputs["Density"])
    nt.links.new(vol.outputs[0], out.inputs["Volume"])
    for f in frames:
        key_socket(gain.outputs[0], f, smoothstep(90, 200, f))
        key_socket(nz.inputs["W"], f, f * 0.018)
        # v3：蒸汽体绕 X 转 90°（局部 Z = 桶轴 = 世界 -Y），局部 +Y = 世界 +Z → 纹理沿世界上方升腾
        key_socket(mp.inputs["Location"], f, (0.0, -f * 0.012, 0.0))
    return m


def add_steam(coll, drum, frames):
    """v3 前开门卧式滚筒：蒸汽圆柱沿桶轴（Y）放置，从桶后 15% 处一直充满到桶口。"""
    mn, mx = Vector(drum["min"]), Vector(drum["max"])
    c = (mn + mx) * 0.5
    r = 0.46 * min(mx.x - mn.x, mx.z - mn.z)
    y0 = mn.y + 0.004                       # 桶口（靠前门）
    y1 = mx.y - 0.15 * (mx.y - mn.y)        # 桶后
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=48, radius1=r, radius2=r, depth=y1 - y0)
    me = bpy.data.meshes.new("RIG_steam")
    bm.to_mesh(me)
    bm.free()
    me.materials.append(steam_material(frames))
    ob = bpy.data.objects.new("steam_volume", me)
    ob.location = (c.x, (y0 + y1) * 0.5, c.z)
    ob.rotation_euler = (math.pi / 2, 0.0, 0.0)
    coll.objects.link(ob)
    ob.visible_shadow = False
    return ob


def door_xray(ctx, frames, center, radius, y_cut, fade_fn):
    """v3 S04 穿门：LED 门玻璃（Slot 12）自身做烟色透射动画；其后的蜂窝骨架(10)/门外圈内碗(15)/
    门内衬(8)/功能字(5)/外桶口(1) 等，为其生成临时材质副本：在“门轴圆柱（X/Z 平面半径 radius，
    y<y_cut 即桶口之前）”内按 fade_fn 渐隐为 Transparent；圆柱外（门外圈、前面板、机身）保持原样。返回还原表。"""
    keep = {17, 11, 4, ctx.args.decal_slot}
    copies, restore = {}, []
    for idx, sid in enumerate(ctx.slot_ids):
        if sid is None or sid in keep or ctx.slot_map.get(sid) == "body_paint":
            continue
        slot = ctx.obj.material_slots[idx]
        src = slot.material
        if src is None:
            continue
        if src.name not in copies:
            m = src.copy()
            m.name = "RIGM_xray_" + src.name
            nt = m.node_tree
            out = next(n for n in nt.nodes if n.type == "OUTPUT_MATERIAL")
            link = out.inputs["Surface"].links[0] if out.inputs["Surface"].is_linked else None
            if link is None:
                continue
            surf = link.from_socket
            tc = N(nt, "ShaderNodeTexCoord", 300, -900)
            sep = N(nt, "ShaderNodeSeparateXYZ", 500, -900)
            nt.links.new(tc.outputs["Object"], sep.inputs[0])
            dx = math_node(nt, "SUBTRACT", sep.outputs["X"], center.x, x=700, y=-850)
            dz = math_node(nt, "SUBTRACT", sep.outputs["Z"], center.z, x=700, y=-1000)
            rr = math_node(nt, "SQRT", math_node(nt, "ADD", math_node(nt, "MULTIPLY", dx, dx, x=850, y=-850),
                                                 math_node(nt, "MULTIPLY", dz, dz, x=850, y=-1000), x=1000, y=-900),
                           x=1150, y=-900)
            m_r = map_range(nt, rr, radius * 0.93, radius, 1.0, 0.0, x=1300, y=-900)
            m_z = map_range(nt, sep.outputs["Y"], y_cut - 0.004, y_cut, 1.0, 0.0, x=1300, y=-1100)   # 桶口之前
            fade = N(nt, "ShaderNodeValue", 1300, -1300)
            fade.label = "XRAY_FADE"
            fac = math_node(nt, "MULTIPLY", math_node(nt, "MULTIPLY", m_r, m_z, x=1500, y=-950),
                            fade.outputs[0], x=1650, y=-1000)
            tr = N(nt, "ShaderNodeBsdfTransparent", 1500, -500)
            mx = N(nt, "ShaderNodeMixShader", 1800, -300)
            nt.links.new(fac, mx.inputs[0])
            nt.links.new(surf, mx.inputs[1])
            nt.links.new(tr.outputs[0], mx.inputs[2])
            nt.links.new(mx.outputs[0], out.inputs["Surface"])
            for f in frames:
                key_socket(fade.outputs[0], f, fade_fn(f))
            copies[src.name] = m
        restore.append((slot, slot.link, src))
        slot.material = copies[src.name]
    log("S04 穿门透视：%d 个材质副本在门轴圆柱（R=%.3f, y<%.3f）内渐隐" % (len(copies), radius, y_cut))
    return restore


def run_s04(ctx):
    a = ctx.args
    total, lens = ANIM["s04"]["frames"], ANIM["s04"]["lens"]
    frames_all = list(range(1, total + 1))
    setup_render(ctx, "s04", 1080, 1920)
    ctx.scene.world = make_world("W_s04", (0.004, 0.004, 0.005), (0.012, 0.011, 0.011), (0.03, 0.03, 0.035), 1.0)
    coll = new_rig("s04")
    H = TARGET_HEIGHT
    center = Vector((0, 0, H * 0.5))
    build_rig(coll, "s04", center)
    add_cyclorama(coll, "cyc_dark", floor_mat("cyc_dark", (0.012, 0.012, 0.013), 0.32))
    drum = ctx.stats.get(17) or ctx.stats["_all"]
    dmn, dmx = Vector(drum["min"]), Vector(drum["max"])
    drum_c = (dmn + dmx) * 0.5                       # v3：卧式滚筒，桶轴沿 Y
    disc = ctx.led_disc   # v3：前门圆（扇区中位数拟合，排除凸耳/铰链鼓包）
    dc, ds = disc["center"], disc["size"]
    win_pts = bbox_corners((dc.x - ds * 0.5, disc["yfront"], dc.z - ds * 0.5),
                           (dc.x + ds * 0.5, disc["yfront"] + 0.01, dc.z + ds * 0.5))
    add_steam(coll, drum, frames_all)
    R = 0.5 * min(dmx.x - dmn.x, dmx.z - dmn.z)
    restore = door_xray(ctx, frames_all, drum_c, R, dmn.y - 0.002, lambda f: smoothstep(40, 150, f))
    # 内桶琥珀热能光（95℃ 煮洗）：桶轴截面（X/Z）三点 + 桶底（后壁）一点
    heats = []
    for i in range(3):
        ang = 2 * math.pi * i / 3 + 0.4
        heats.append(add_point(coll, "heat_%d" % i, drum_c + Vector((math.cos(ang) * R * 0.4, 0.0, math.sin(ang) * R * 0.4)),
                               0.0, (1.0, 0.46, 0.13), 0.02))
    heat_floor = add_point(coll, "heat_back", Vector((drum_c.x, dmx.y - 0.02, drum_c.z)), 0.0, (1.0, 0.35, 0.08), 0.03)
    rim = add_card(coll, "heat_rim", center, 165, 35, 0.8, 0.5, 0.25, 0.0, (1.0, 0.55, 0.25), 3.0)
    rim_em = [n for n in rim.data.materials[0].node_tree.nodes if n.label == "CARD_STRENGTH"]
    for f in frames_all:
        flick = 1.0 + 0.06 * math.sin(f * 0.9) + 0.04 * math.sin(f * 2.3 + 1.0)
        hv = smoothstep(60, 150, f) * flick * a.heat_gain
        for h in heats:
            h.data.energy = 9.0 * hv
            h.data.keyframe_insert("energy", frame=f)
        heat_floor.data.energy = 14.0 * hv
        heat_floor.data.keyframe_insert("energy", frame=f)
        for n in rim_em:
            key_socket(n.inputs[1], f, 4.0 * smoothstep(80, 180, f))
    # LED 门玻璃：钢琴黑 → 烟色半透（透视）；香槟金 8:88 → 琥珀 95°C
    led = ctx.led
    tw = _sock(led["bsdf"], "Transmission Weight")
    bc = _sock(led["bsdf"], "Base Color")
    for f in frames_all:
        t = smoothstep(30, 150, f)
        key_socket(tw, f, 0.93 * t)
        v = lerp(0.004, 0.34, t)
        key_socket(bc, f, (v, v, v * 1.06, 1.0))
        key_socket(led["hot"], f, smoothstep(50, 70, f))
        key_socket(led["gain"], f, lerp(a.led_gain, a.led_gain * 0.8, t))
    # 相机：左前 3/4 微俯整机 → 85mm 沿门轴（-Y→+Y）推进，穿过前门玻璃正视内桶
    cam = add_camera(ctx, coll, "s04_cam", lens, fstop=5.6)
    allc = bbox_corners(ctx.stats["_all"]["min"], ctx.stats["_all"]["max"])
    az0, el0, az1, el1 = -28.0, 14.0, 0.0, 2.0
    D0 = fit_distance(allc, center, dir_from(az0, el0), lens, 9 / 16, 0.86)
    D1 = fit_distance(win_pts, drum_c, dir_from(az1, el1), lens, 9 / 16, 1.05)
    face_pt = Vector((dc.x, disc["yfront"], dc.z))     # 起始对焦：门玻璃面

    def pose(f):
        e = smootherstep((f - 12) / float(total - 36))
        tgt = center.lerp(drum_c, e)
        D = math.exp(lerp(math.log(D0), math.log(D1), e))
        loc = tgt + dir_from(lerp(az0, az1, e), lerp(el0, el1, e)) * D
        fp = face_pt.lerp(drum_c, e)
        return loc, tgt, lens, (loc - fp).length, 0.0

    key_camera(cam, frames_all, pose)
    for v in variants_of(a):
        apply_variant(ctx, ctx.obj, v)
        render_sequence(ctx, os.path.join(ctx.out, "s04", v), "s04_%s" % v, total)
    write_qa(ctx)
    for slot, link, src in restore:     # 还原原 PBR 材质（副本随 clear_rigs 清理）
        slot.link = link
        slot.material = src
    clear_rigs(ctx)


# =============================================================================
# 11. 模式：S06（100mm 低机位大理石台面吸盘特写 + 顺时针 180° 旋切转场）
# =============================================================================
def run_s06(ctx):
    a = ctx.args
    total, lens = ANIM["s06"]["frames"], ANIM["s06"]["lens"]
    frames_all = list(range(1, total + 1))
    setup_render(ctx, "s06", 1080, 1920)
    ctx.scene.render.use_motion_blur = True
    sset(ctx.scene.render, "motion_blur_shutter", 0.5)
    ctx.scene.world = make_world("W_s06", (0.20, 0.19, 0.18), (0.55, 0.54, 0.52), (0.75, 0.76, 0.78), 0.9)
    coll = new_rig("s06")
    # v3：立脚(Slot 21)在底面踩 Z=0 → 灯位回到正面体系，主光左前贴地掠射立脚与机身底沿
    build_rig(coll, "s06", Vector((0, 0, 0.06)))
    add_plane(coll, "marble_counter", 6.0, marble_mat())
    s06_lens = 70.0  # v5：9:16 竖屏水平视场较窄，70mm + R=1.55m 确保前排两只吸盘脚完整入画且留白舒适
    cam = add_camera(ctx, coll, "s06_cam", s06_lens, fstop=5.6)
    R_orb, cam_z = 1.55, 0.032
    feet = ctx.stats.get(a.feet_slot)
    tz = max(0.038, feet["max"][2] + 0.022) if feet else 0.05   # 对准两只吸盘脚与机身底沿
    tgt = Vector((0.0, 0.0, tz))
    half_w = 0.5 * max(ctx.stats["_all"]["max"][0] - ctx.stats["_all"]["min"][0],
                       ctx.stats["_all"]["max"][1] - ctx.stats["_all"]["min"][1])

    def pose(f):
        t = (f - 1) / float(total - 1)
        p = 0.65 * (1 - math.cos(math.pi * t)) * 0.5 + 0.35 * t ** 3   # 先稳后加速 → 旋切甩出
        az = math.radians(100.0 - 180.0 * p)    # 俯视顺时针：右侧(100°) → 正面前门(0°) → 左后(-80°) 甩出
        loc = Vector((math.sin(az) * R_orb, -math.cos(az) * R_orb, cam_z))
        roll = math.radians(-9.0) * smoothstep(0.78, 1.0, t)
        return loc, tgt, s06_lens, R_orb - half_w * 0.78, roll

    key_camera(cam, frames_all, pose)
    for v in variants_of(a):
        apply_variant(ctx, ctx.obj, v)
        render_sequence(ctx, os.path.join(ctx.out, "s06", v), "s06_%s" % v, total)
    write_qa(ctx)
    clear_rigs(ctx)


# =============================================================================
# 12. 模式：S09（双色同框棚拍缓慢环绕 + 末 2 秒静帧落版）
# =============================================================================
def run_s09(ctx):
    total, lens = ANIM["s09"]["frames"], ANIM["s09"]["lens"]
    frames_all = list(range(1, total + 1))
    setup_render(ctx, "s09", 1080, 1920)
    ctx.scene.world = make_world("W_s09", (0.30, 0.34, 0.38), (0.58, 0.64, 0.70), (0.80, 0.84, 0.88), 0.8)
    coll = new_rig("s09")
    grey = ctx.obj
    white = grey.copy()            # 共享同一网格数据（实例化，不复制 648 万面）
    white.name = "WASHER_white"
    coll.objects.link(white)
    # v3：前开门正对 -Y —— 两机向中线内收 ±10°，两扇香槟金 LED 前门同时朝向镜头
    grey.location, grey.rotation_euler = (-0.19, -0.06, 0.0), (0, 0, math.radians(10))
    white.location, white.rotation_euler = (0.19, 0.10, 0.0), (0, 0, math.radians(-10))
    apply_variant(ctx, grey, "grey")
    apply_variant(ctx, white, "white")
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in (grey, white) for c in o.bound_box]
    mn = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    mx = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    mid = (mn + mx) * 0.5
    build_rig(coll, "studio", Vector((mid.x, mid.y, TARGET_HEIGHT * 0.5)), k=1.5)
    add_cyclorama(coll, "cyc_pale", floor_mat("cyc_pale", (0.46, 0.52, 0.58), 0.55), y_back=1.6, R=1.0)
    cam = add_camera(ctx, coll, "s09_cam", lens, fstop=8.0)
    tgt = Vector((mid.x, mid.y, TARGET_HEIGHT * 0.5 + 0.07))   # 目标上移 → 主体下沉，上方留出落版文案空间
    corners = bbox_corners(mn, mx)
    orbit_end = 120
    D = max(fit_distance(corners, tgt, dir_from(lerp(-18, 12, s / 10.0), lerp(9, 13, s / 10.0)), lens, 9 / 16, 0.90)
            for s in range(11))

    def pose(f):
        e = 1.0 - (1.0 - clamp01((f - 1) / float(orbit_end - 1))) ** 3   # ease-out，120 帧后静止
        loc = tgt + dir_from(lerp(-18.0, 12.0, e), lerp(9.0, 13.0, e)) * D
        return loc, tgt, lens, (loc - tgt).length, 0.0

    key_camera(cam, frames_all, pose)
    render_sequence(ctx, os.path.join(ctx.out, "s09"), "s09_duo", total)
    write_qa(ctx)
    clear_rigs(ctx)
    apply_variant(ctx, grey, "grey")


# =============================================================================
# 13. 主流程
# =============================================================================
def gpu_info():
    smi = shutil.which("nvidia-smi")
    if not smi:
        return "nvidia-smi 不可用"
    try:
        return subprocess.run([smi, "--query-gpu=name,memory.total,memory.used", "--format=csv,noheader"],
                              capture_output=True, text=True, timeout=10).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        return "nvidia-smi 调用失败"


def main():
    global LOG_FH
    a = parse_args(sys.argv)
    if bpy is None:
        raise SystemExit("请在 Blender 4.2 内运行：blender -b -P render_07kg_colab_t4_pro.py -- ...")
    out = os.path.abspath(a.out)
    os.makedirs(os.path.join(out, "logs"), exist_ok=True)
    LOG_FH = open(os.path.join(out, "logs", "run_log.txt"), "a", encoding="utf-8")
    log("=" * 72)
    log("ZGN 0.7kg 迷你洗衣机渲染管线 · Blender %s · mode=%s variant=%s" % (bpy.app.version_string, a.mode, a.variant))
    log("GPU：%s" % gpu_info())
    T0 = time.time()

    bpy.ops.wm.read_factory_settings(use_empty=True)
    prefs = bpy.context.preferences
    sset(prefs.edit, "use_global_undo", False)    # 648 万面：关闭撤销栈，避免内存翻倍
    sset(prefs.edit, "undo_steps", 0)

    ctx = Ctx()
    ctx.args, ctx.out, ctx.scene, ctx.qa, ctx.led, ctx.device = a, out, bpy.context.scene, [], None, None
    ctx.scene.unit_settings.system = "METRIC"
    ctx.obj, ctx.stats = load_washer(ctx)
    ctx.slot_ids = get_slot_ids(ctx.obj)
    ctx.slot_map = build_slot_map(a)
    nm = [float(v) for v in ctx.obj["zgn_norm_matrix"]]
    ctx.mm = math.sqrt(nm[0] ** 2 + nm[4] ** 2 + nm[8] ** 2)          # 1 原始 mm 对应的米数
    if "zgn_clip_report" in ctx.obj.keys():
        rep = json.loads(ctx.obj["zgn_clip_report"])
        with open(os.path.join(out, "logs", "clip_cull_report.json"), "w", encoding="utf-8") as fh:
            json.dump(rep, fh, ensure_ascii=False, indent=1)
        log("外露卡簧剔除记录 %d 条（logs/clip_cull_report.json）：%s" % (
            len(rep), ", ".join("S%02d/%s" % (r["slot"], r["action"]) for r in rep) or "无"))
    n_slots = len(ctx.obj.material_slots)
    if n_slots != 25:
        log("[warn] 材质槽数量为 %d（预期 25），按实际槽名继续映射" % n_slots)
    with open(os.path.join(out, "logs", "slot_map_used.json"), "w", encoding="utf-8") as fh:
        json.dump({str(k): v for k, v in sorted(ctx.slot_map.items())}, fh, ensure_ascii=False, indent=1)

    modes = ["diagnostic", "cards", "s04", "s06", "s09"] if a.mode == "all" else [a.mode]
    if "diagnostic" in modes:
        run_diagnostic(ctx)
    pbr_modes = [m for m in modes if m != "diagnostic"]
    if pbr_modes:
        build_materials(ctx)
        assign_pbr(ctx)
        write_slot_report(ctx, os.path.join(out, "logs"))
    for m in pbr_modes:
        t0 = time.time()
        log("—— 开始 %s ——" % m)
        {"cards": run_cards, "s04": run_s04, "s06": run_s06, "s09": run_s09}[m](ctx)
        log("—— %s 结束（%.1f 分钟）——" % (m, (time.time() - t0) / 60.0))
    write_qa(ctx)
    warns = [r for r in ctx.qa if r.get("warnings")]
    log("全部完成，用时 %.1f 分钟；QA 记录 %d 条，告警 %d 条（logs/qa_report.json）" % (
        (time.time() - T0) / 60.0, len(ctx.qa), len(warns)))
    LOG_FH.close()


if __name__ == "__main__":
    main()
