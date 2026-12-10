#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_tractor_backyard_video_l4.py
===================================
T-990（经典绿）& T-880（经典红）儿童电动拖拉机 ——「秋日后院」20 秒竖屏动画
Blender 4.2.3 LTS / Cycles / L4 GPU 运行时

场景完全复用同目录 render_tractor_scene_backyard_l4.py（已定稿）：
  * CC0 秋林 HDRI / 草地 / 石板 / 栅栏 / 草丛 / 足球（首次运行自动下载到 --cache-dir 并缓存）
  * 程序化落叶、石板小径、L 形栅栏、倾倒叶堆、斗内落叶床
  * 分件 GLB 按 CAD 实体名逐件赋材质（零串色）
  * 镜 01/02/03/04 修正后的机位作为本片各镜的锚点 / 收尾构图，镜 03 独立 +0.35 EV
本脚本只在其上增加：车轮 / 挂车轮滚动绑定、绿车大灯、红车翻斗动画、动态落叶、
逐镜相机运动、断点续渲、抽检拼版和 MP4 封装。

镜头（每镜 5 s；30 fps = 150 帧，24 fps = 120 帧；全片 4 镜 = 20 s）
  S01_hero_drive            绿车沿石板小径旁的平滑弧线驶入并停稳；主车 4 轮 + 挂车 4 轮按各自轮心的
                            行驶距离 / 滚动半径积分自转（不打滑）；1.2–2.2 s 大灯平滑点亮；
                            相机沿石板侧推轨跟拍，终点落在定稿镜 01 构图。
  S02_low_wheel_hero        贴地低机位仰拍，绿车缓行；镜头从前轮胎推进到前配重 / 大灯，排气管在景深中；
                            全程红车在画右缘之外。
  S03_red_dump_action       定稿镜 03 广角机位（+0.35 EV）缓慢微推 + 横移；红色后斗绕后铰链轴 0°→28°
                            平滑翻起、停留、缓降回位；斗内落叶按倾角逐片释放，沿叶床滑向倾倒口、翻过后端板、
                            带空气阻力与飘摆落到地面叶堆，叶床同步塌陷。
  S04_dual_backyard_finale  双车完整同框：摇臂从低位后方升起并缓推至定稿镜 04 构图后定格；秋林逆光；
                            翻起的后斗口有零星落叶，空中有随风飘落的秋叶。

输出
  <outdir>/shots/<shot_id>/<shot_id>_0001.png …    逐帧 PNG（断点续渲：已存在且完整的帧自动跳过）
  <outdir>/contact_sheet.png                         抽检拼版（行 = 镜头，列 = 帧）
  <outdir>/video/<shot_id>_<fps>fps.mp4             --encode 时逐镜封装
  <outdir>/video/tractor_backyard_film_<fps>fps.mp4 四镜齐全时拼接整片

用法（L4 GPU 运行时，/content 目录）
  关键帧抽检：
    blender -b -P render_tractor_backyard_video_l4.py -- \
        --assets-dir /content/assets_parts --outdir /content/video_check --cache-dir /content/cc0_cache \
        --quality preview --res 540x960 --frames 1,75,150
  全量成片：
    blender -b -P render_tractor_backyard_video_l4.py -- \
        --assets-dir /content/assets_parts --outdir /content/video_final --cache-dir /content/cc0_cache \
        --quality final --encode
  只补某几镜 / 某几帧：--shots S01,S03  --frames 1-30,75,150  （--force 覆盖重渲）
"""

import argparse
import bisect
import math
import os
import random
import re
import shutil
import subprocess
import sys
import time

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)
try:
    import render_tractor_scene_backyard_l4_v2 as scn  # noqa: E402
except ImportError:
    import render_tractor_scene_backyard_l4 as scn  # noqa: E402

parts = scn.parts

# ------------------------------------------------------------------------------------------------
# 时间线
# ------------------------------------------------------------------------------------------------
SHOT_ORDER = ["S01_hero_drive", "S02_low_wheel_hero", "S03_red_dump_action", "S04_dual_backyard_finale"]
SHOT_SECONDS = 5.0
PRE_ROLL = 3        # 每镜首尾各多烘焙 3 帧，运动模糊的快门采样永远落在本镜自己的关键帧内
PAD_FRAMES = 12     # 全局时间线上相邻两镜之间的空档（不渲染）

VIDEO_QUALITY = {
    "final": dict(scene="final", samples=128, adaptive=0.012, dump_leaves=220, lip_leaves=10, drift_leaves=44),
    "preview": dict(scene="preview", samples=32, adaptive=0.03, dump_leaves=80, lip_leaves=5, drift_leaves=16),
}

# ------------------------------------------------------------------------------------------------
# 绿车运动（拖拉机局部坐标：车头 +X，左 +Y；地面 z=0）
# ------------------------------------------------------------------------------------------------
DRIVE_BEZIER = ((-2.40, -0.22), (-1.55, -0.15), (-0.85, 0.0), (0.0, 0.0))   # 终点 = 定稿停车位
DRIVE_T_CRUISE, DRIVE_T_STOP = 2.3, 4.3     # 匀速段结束 / 余弦减速至停稳（s）
CREEP_X0, CREEP_X1 = -0.42, 0.0             # S02 缓行区间
FRONT_REAR_SPLIT_X = -0.53                  # 前后桥分界（前轮心 x≈-0.21，后轮心 x≈-0.85）
WHEEL_ROLES = ("tire", "rim")
TRAILER_WHEEL_RADIUS = 0.098
TRAILER_WHEEL_RE = re.compile(r"_Trailer_Wheel_(FL|FR|RL|RR)$")

HEADLIGHT_ROLES = ("headlight_lens", "headlight_reflector", "headlight_lightbar")
HEADLIGHT_RAMP = (1.2, 2.2)
LAMP_RGB = (1.0, 0.93, 0.80)
LAMP_EMISSION = {"headlight_lens": 0.6, "headlight_reflector": 5.0, "headlight_lightbar": 4.0}
LAMP_SPOT_W = 9.0

# ------------------------------------------------------------------------------------------------
# 红车翻斗 + 叶床（数值取自分件清单包围盒与场景脚本 fill_trailer / leaf_pile）
# ------------------------------------------------------------------------------------------------
DUMP_MAX_DEG = scn.RED_TILT_DEG
DUMP_UP = (0.4, 2.0)
DUMP_DOWN = (3.3, 4.7)
BED_CX, BED_SX, BED_SY = -1.416, 0.47, 0.30
BED_BASE, BED_CROWN = 0.43, 0.12            # 满载叶床
BED_REAR_X = BED_CX - BED_SX / 2.0
WALL_TOP = 0.484                            # 后端板顶面
WALL_OUT_X = -1.6916                        # 后端板外侧面
EXIT_X = WALL_OUT_X - 0.012
RAMP_X0, RAMP_LEN = -1.60, 0.06             # 叶片在后端板前 6 cm 内抬升到板顶
SLUMP_MAX_DEG = 10.0                        # 倾倒后叶床绕后缘塌陷角度
SINK_MAX = 0.025
FLOW_LAG = 0.6
PILE_LOCAL = (-2.02, 0.0)
PILE_R, PILE_H = (0.42, 0.34), 0.2

SLIDE_VMAX, SLIDE_MIN_ACC = 1.1, 0.35
LEAF_SUBSTEPS = 4
LEAF_REST_Z = 0.007
LAND_BLEND = 0.14
GRAVITY = Vector((0.0, 0.0, -9.81))

# ------------------------------------------------------------------------------------------------
# 相机：ref = 场景脚本中修正后的定稿机位
# ------------------------------------------------------------------------------------------------
CAMS = {
    "S01_hero_drive": dict(ref="01_hero_backyard", start=(1.55, -2.25, 0.52), via=(2.0, -2.05, 0.56),
                           lens0=38.0, settle=4.6),
    "S02_low_wheel_hero": dict(ref="02_low_front_wheel", start=(1.25, -0.62, 0.15), end=(0.82, -0.46, 0.19),
                               aim0=(-0.21, -0.25, 0.20), aim1=(-0.03, -0.12, 0.29),
                               focus0=(-0.13, -0.27, 0.17), focus1=(0.05, -0.06, 0.25), lens=(28.0, 32.0)),
    "S03_red_dump_action": dict(ref="03_dump_leaves", back=0.30, left=0.06, rise=0.03),
    # 收尾改为侧逆光（太阳在画右缘外约 12°），逆光下整体 +0.2 EV
    "S04_dual_backyard_finale": dict(ref="04_overview_45", back=0.55, z0=1.15, aim0=(-0.52, 1.22, 0.30),
                                     t_move=3.9, t_rise=3.6, sun_rel=145.0, exposure=0.20),
}

FRAMING_EXPECT = {
    "S01_hero_drive": {"green": "inside", "red": "outside"},
    "S02_low_wheel_hero": {"red": "outside"},
    "S03_red_dump_action": {"red": "inside", "pile": "inside"},
    "S04_dual_backyard_finale": {"green": "inside", "red": "inside", "pile": "inside", "football": "inside"},
}


# ------------------------------------------------------------------------------------------------
# 参数
# ------------------------------------------------------------------------------------------------
def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser(description="Autumn backyard tractor animation renderer")
    ap.add_argument("--assets-dir", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--cache-dir", default=None, help="CC0 asset cache (default <outdir>/_cc0_cache)")
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--shots", default="all", help="all | comma list, e.g. S01_hero_drive,S03 (prefix ok)")
    ap.add_argument("--frames", default="all", help="all | keys | 1,75,150 | 1-30 | 1-150:10")
    ap.add_argument("--quality", default="final", choices=sorted(VIDEO_QUALITY))
    ap.add_argument("--res", default="1080x1920")
    ap.add_argument("--samples", type=int, default=None, help="default: preview 32 / final 128")
    ap.add_argument("--fps", type=int, default=30, choices=(24, 30))
    ap.add_argument("--device", default="OPTIX", help="OPTIX | CUDA | CPU | auto")
    ap.add_argument("--motion-blur", default="on", help="on | off | <shutter>, default on (shutter 0.45)")
    ap.add_argument("--shutter", type=float, default=0.45)
    ap.add_argument("--encode", action="store_true", help="encode MP4 with ffmpeg after rendering")
    ap.add_argument("--crf", type=int, default=16)
    ap.add_argument("--force", action="store_true", help="re-render frames that already exist")
    ap.add_argument("--hdri", default="autumn_forest_04")
    ap.add_argument("--exposure", type=float, default=0.0, help="global EV offset on top of per-shot EV")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--no-render", action="store_true", help="build + bake + framing report only")
    ap.add_argument("--no-framing-check", action="store_true")
    ap.add_argument("--no-contact-sheet", action="store_true")
    ap.add_argument("--save-blend", action="store_true")
    args = ap.parse_args(argv)
    mb = str(args.motion_blur).strip().lower()
    if mb in ("off", "0", "false", "no", "none"):
        args.use_mb = False
    elif mb in ("on", "1", "true", "yes"):
        args.use_mb = True
    else:
        args.use_mb, args.shutter = True, float(mb)
    return args


def parse_shots(spec):
    if spec.strip().lower() == "all":
        return list(SHOT_ORDER)
    out = []
    for tok in [s.strip() for s in spec.split(",") if s.strip()]:
        hit = [s for s in SHOT_ORDER if s == tok or s.lower().startswith(tok.lower())]
        if len(hit) != 1:
            raise SystemExit(f"unknown shot '{tok}', choose from {SHOT_ORDER}")
        if hit[0] not in out:
            out.append(hit[0])
    return [s for s in SHOT_ORDER if s in out]


def parse_frames(spec, n):
    spec = (spec or "all").strip().lower()
    if spec == "all":
        return list(range(1, n + 1))
    want = set()
    for tok in [s.strip() for s in spec.split(",") if s.strip()]:
        if tok in ("keys", "key"):
            want |= {1, (n + 1) // 2, n}
            continue
        if tok in ("last", "end"):
            want.add(n)
            continue
        m = re.fullmatch(r"(\d+)-(\d+)(?::(\d+))?", tok)
        if m:
            a, b, st = int(m.group(1)), int(m.group(2)), int(m.group(3) or 1)
            want |= set(range(a, b + 1, max(1, st)))
        else:
            want.add(int(tok))
    ok = sorted(f for f in want if 1 <= f <= n)
    dropped = sorted(f for f in want if not 1 <= f <= n)
    if dropped:
        print(f"[Frames] outside 1..{n}, ignored: {dropped}", flush=True)
    if not ok:
        raise SystemExit("no valid frames selected")
    return ok


# ------------------------------------------------------------------------------------------------
# 数学工具
# ------------------------------------------------------------------------------------------------
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def smoother(x):
    x = clamp(x)
    return x * x * x * (x * (6.0 * x - 15.0) + 10.0)


def lerp(a, b, u):
    return a + (b - a) * u


def lerp3(a, b, u):
    return Vector(a).lerp(Vector(b), u)


def bez2(p0, p1, p2, u):
    p0, p1, p2 = Vector(p0), Vector(p1), Vector(p2)
    return (1.0 - u) ** 2 * p0 + 2.0 * u * (1.0 - u) * p1 + u * u * p2


def pose_point(pose, local):
    x, y, yaw = pose
    c, s = math.cos(yaw), math.sin(yaw)
    lx, ly, lz = local
    return Vector((x + lx * c - ly * s, y + lx * s + ly * c, lz))


def descendants(root):
    out, stack = [], list(root.children)
    while stack:
        o = stack.pop()
        out.append(o)
        stack.extend(o.children)
    return out


def meshes_of(root):
    return [o for o in descendants(root) if o.type == "MESH"]


def world_bbox_center(o):
    pts = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return sum(pts, Vector()) / 8.0, pts


def surf_full(x, y):
    """Full trailer leaf bed height (same formula as the scene script's fill_trailer, emptied=False)."""
    nx = clamp((x - BED_CX) / (BED_SX / 2.0), -1.0, 1.0)
    ny = clamp(y / (BED_SY / 2.0), -1.0, 1.0)
    return BED_BASE + BED_CROWN * (1 - nx * nx) * (1 - ny * ny) + 0.012 * math.sin(7 * nx + 3 * ny)


def hinge_matrix(pivot, deg):
    return Matrix.Translation(pivot) @ Matrix.Rotation(math.radians(-deg), 4, "Y") @ Matrix.Translation(-pivot)


def slump_matrix(beta_deg, sink):
    """Leaf bed slump about its rear edge (front sinks while the load pours out), in untilted bed space."""
    a = Vector((BED_REAR_X, 0.0, BED_BASE))
    return (Matrix.Translation((0.0, 0.0, -sink)) @ Matrix.Translation(a)
            @ Matrix.Rotation(math.radians(beta_deg), 4, "Y") @ Matrix.Translation(-a))


# ------------------------------------------------------------------------------------------------
# 时间线 / 运动曲线
# ------------------------------------------------------------------------------------------------
class Timeline:
    def __init__(self, fps, n):
        self.fps, self.n = fps, n
        self.local = list(range(1 - PRE_ROLL, n + PRE_ROLL + 1))

    def base(self, sid):
        return 1 + PRE_ROLL + SHOT_ORDER.index(sid) * (self.n + PAD_FRAMES)

    def g(self, sid, lf):
        return self.base(sid) + lf - 1

    def t(self, lf):
        return (lf - 1) / float(self.fps)

    @property
    def last(self):
        return self.g(SHOT_ORDER[-1], self.n + PRE_ROLL)


class DrivePath:
    """Cubic Bezier on the lawn, re-parameterised by arc length."""

    def __init__(self, pts, n=800):
        self.p = [Vector((x, y)) for x, y in pts]
        self.us, self.ss = [], []
        acc, prev = 0.0, None
        for i in range(n + 1):
            u = i / n
            q = self._pt(u)
            if prev is not None:
                acc += (q - prev).length
            self.us.append(u)
            self.ss.append(acc)
            prev = q
        self.length = acc

    def _pt(self, u):
        p0, p1, p2, p3 = self.p
        v = 1.0 - u
        return v ** 3 * p0 + 3 * v * v * u * p1 + 3 * v * u * u * p2 + u ** 3 * p3

    def _d(self, u):
        p0, p1, p2, p3 = self.p
        v = 1.0 - u
        return 3 * v * v * (p1 - p0) + 6 * v * u * (p2 - p1) + 3 * u * u * (p3 - p2)

    def pose(self, s):
        if s <= 0.0:
            d = self._d(0.0).normalized()
            q = self.p[0] + d * s
        elif s >= self.length:
            d = self._d(1.0).normalized()
            q = self.p[3] + d * (s - self.length)
        else:
            i = max(1, bisect.bisect_left(self.ss, s))
            s0, s1 = self.ss[i - 1], self.ss[i]
            u = lerp(self.us[i - 1], self.us[i], (s - s0) / max(s1 - s0, 1e-12))
            q, d = self._pt(u), self._d(u)
        return q.x, q.y, math.atan2(d.y, d.x)


class Motion:
    def __init__(self, fps):
        self.fps = fps
        self.path = DrivePath(DRIVE_BEZIER)
        td = DRIVE_T_STOP - DRIVE_T_CRUISE
        self.vmax = self.path.length / (DRIVE_T_CRUISE + td / 2.0)
        self._flow = None
        print(f"[Motion] drive path {self.path.length:.2f} m, cruise {self.vmax:.2f} m/s, "
              f"stop at {DRIVE_T_STOP:.1f} s", flush=True)

    # --- green tractor -------------------------------------------------------------------------
    def drive_s(self, t):
        t1, t2 = DRIVE_T_CRUISE, DRIVE_T_STOP
        td = t2 - t1
        if t <= t1:
            return self.vmax * t
        if t < t2:
            tau = t - t1
            return self.vmax * (t1 + tau / 2.0 + td / (2.0 * math.pi) * math.sin(math.pi * tau / td))
        return self.path.length

    def green_pose(self, sid, t):
        if sid == "S01_hero_drive":
            return self.path.pose(self.drive_s(t))
        if sid == "S02_low_wheel_hero":
            d, u = CREEP_X1 - CREEP_X0, t / SHOT_SECONDS
            if u < 0.0:
                x = CREEP_X0 + d * 1.2 * u
            elif u > 1.0:
                x = CREEP_X1 + d * 0.8 * (u - 1.0)
            else:
                x = CREEP_X0 + d * (1.2 * u - 0.2 * u * u)     # 缓行，末段轻微减速
            return x, 0.0, 0.0
        g = scn.GREEN_SET
        return g["loc"][0], g["loc"][1], math.radians(g["yaw_deg"])

    def wheel_angles(self, sid, times, wheels, sub=8):
        """Rolling without slip: dθ = (Δ wheel-centre · heading) / rolling radius, per wheel."""
        out = [[] for _ in wheels]
        ang = [0.0] * len(wheels)

        def centres(t):
            x, y, yaw = self.green_pose(sid, t)
            c, s = math.cos(yaw), math.sin(yaw)
            return [(x + w["lx"] * c - w["ly"] * s, y + w["lx"] * s + w["ly"] * c) for w in wheels], c, s

        prev, _, _ = centres(times[0])
        for i, tf in enumerate(times):
            if i > 0:
                t0 = times[i - 1]
                for j in range(1, sub + 1):
                    cur, c, s = centres(t0 + (tf - t0) * j / sub)
                    for k, w in enumerate(wheels):
                        ds = (cur[k][0] - prev[k][0]) * c + (cur[k][1] - prev[k][1]) * s
                        ang[k] += ds / w["r"]
                    prev = cur
            for k in range(len(wheels)):
                out[k].append(ang[k])
        return out

    def headlight(self, sid, t):
        if sid == "S01_hero_drive":
            return smoother((t - HEADLIGHT_RAMP[0]) / (HEADLIGHT_RAMP[1] - HEADLIGHT_RAMP[0]))
        return 1.0

    # --- red dump ------------------------------------------------------------------------------
    def dump_deg(self, sid, t):
        if sid == "S04_dual_backyard_finale":
            return DUMP_MAX_DEG
        if sid != "S03_red_dump_action":
            return 0.0
        (u0, u1), (d0, d1) = DUMP_UP, DUMP_DOWN
        if t < u0:
            return 0.0
        if t < u1:
            return DUMP_MAX_DEG * smoother((t - u0) / (u1 - u0))
        if t < d0:
            return DUMP_MAX_DEG
        if t < d1:
            return DUMP_MAX_DEG * (1.0 - smoother((t - d0) / (d1 - d0)))
        return 0.0

    def tilt_cross_time(self, deg):
        target = clamp(deg / DUMP_MAX_DEG)
        lo, hi = 0.0, 1.0
        for _ in range(40):
            mid = 0.5 * (lo + hi)
            if smoother(mid) < target:
                lo = mid
            else:
                hi = mid
        return DUMP_UP[0] + hi * (DUMP_UP[1] - DUMP_UP[0])

    def set_releases(self, releases):
        t0, dt = -0.5, 1.0 / 240.0
        n = int((SHOT_SECONDS + 1.5) / dt) + 2
        if releases:
            inv = 1.0 / len(releases)
            vals = [sum(smoother((t0 + i * dt - r) / FLOW_LAG) for r in releases) * inv for i in range(n)]
        else:
            vals = [0.0] * n
        self._flow = (t0, dt, vals)

    def dump_flow(self, t):
        if self._flow is None:
            return 0.0
        t0, dt, vals = self._flow
        f = (t - t0) / dt
        i = int(math.floor(f))
        if i < 0:
            return vals[0]
        if i >= len(vals) - 1:
            return vals[-1]
        return lerp(vals[i], vals[i + 1], f - i)

    def bed_state(self, sid, t):
        if sid == "S03_red_dump_action":
            f = self.dump_flow(t)
            return SLUMP_MAX_DEG * f, SINK_MAX * f
        if sid == "S04_dual_backyard_finale":
            return SLUMP_MAX_DEG, SINK_MAX
        return 0.0, 0.0

    # --- cameras -------------------------------------------------------------------------------
    def camera(self, sid, t):
        c = CAMS[sid]
        ref = scn.SHOTS[c["ref"]]
        rloc, rtgt = Vector(ref["loc"]), Vector(ref["target"])
        if sid == "S01_hero_drive":
            u = smoother(t / c["settle"])
            pose = self.green_pose(sid, t)
            # 绿车停在原点，终点目标 / 焦点与定稿镜 01 完全一致
            return (bez2(c["start"], c["via"], rloc, u), pose_point(pose, ref["target"]),
                    lerp(c["lens0"], ref["lens"], u), pose_point(pose, ref["focus"]))
        if sid == "S02_low_wheel_hero":
            u = smoother(t / SHOT_SECONDS)
            pose = self.green_pose(sid, t)
            return (lerp3(c["start"], c["end"], u), pose_point(pose, lerp3(c["aim0"], c["aim1"], u)),
                    lerp(c["lens"][0], c["lens"][1], u), pose_point(pose, lerp3(c["focus0"], c["focus1"], u)))
        h = (rtgt - rloc).to_2d().normalized()
        if sid == "S03_red_dump_action":
            left = Vector((-h.y, h.x))
            start = rloc.copy()
            start.xy = rloc.xy - h * c["back"] + left * c["left"]
            start.z += c["rise"]
            u = smoother(t / SHOT_SECONDS)
            return start.lerp(rloc, u), rtgt, ref["lens"], Vector(ref["focus"])
        start = rloc.copy()
        start.xy = rloc.xy - h * c["back"]
        start.z = c["z0"]
        uh, uz = smoother(t / c["t_move"]), smoother(t / c["t_rise"])
        loc = Vector((lerp(start.x, rloc.x, uh), lerp(start.y, rloc.y, uh), lerp(start.z, rloc.z, uz)))
        return loc, lerp3(c["aim0"], rtgt, uh), ref["lens"], Vector(ref["focus"])

    @staticmethod
    def shot_light(sid):
        c = CAMS[sid]
        ref = scn.SHOTS[c["ref"]]
        cam_az = math.degrees(math.atan2(ref["loc"][1] - ref["target"][1], ref["loc"][0] - ref["target"][0]))
        return cam_az + c.get("sun_rel", ref["sun_rel"]), c.get("exposure", ref.get("exposure", 0.0)), ref["fstop"]


# ------------------------------------------------------------------------------------------------
# 关键帧批量烘焙
# ------------------------------------------------------------------------------------------------
INTERP_CODE = {"CONSTANT": 0, "LINEAR": 1, "BEZIER": 2}


class Baker:
    def __init__(self):
        self.tracks = {}

    def add(self, idb, path, index, frame, value, interp="LINEAR"):
        key = (idb.as_pointer(), path, index)
        tr = self.tracks.get(key)
        if tr is None:
            tr = self.tracks[key] = dict(id=idb, path=path, index=index, interp=interp, kf={})
        tr["kf"][float(frame)] = float(value)

    def add_vec(self, idb, path, frame, vec, interp="LINEAR"):
        for i, v in enumerate(vec):
            self.add(idb, path, i, frame, v, interp)

    def flush(self):
        n_keys = 0
        for tr in self.tracks.values():
            idb = tr["id"]
            ad = idb.animation_data or idb.animation_data_create()
            if ad.action is None:
                ad.action = bpy.data.actions.new(f"ACT_{idb.name}")
            fcs = ad.action.fcurves
            fc = fcs.find(tr["path"], index=tr["index"]) or fcs.new(tr["path"], index=tr["index"])
            pairs = sorted(tr["kf"].items())
            kps = fc.keyframe_points
            start = len(kps)
            kps.add(len(pairs))
            if start == 0:
                kps.foreach_set("co", [c for fv in pairs for c in fv])
                ok = False
                try:
                    kps.foreach_set("interpolation", [INTERP_CODE[tr["interp"]]] * len(pairs))
                    ok = kps[0].interpolation == tr["interp"]
                except Exception:
                    ok = False
                if not ok:
                    for kp in kps:
                        kp.interpolation = tr["interp"]
            else:
                for i, (f, v) in enumerate(pairs):
                    kp = kps[start + i]
                    kp.co = (f, v)
                    kp.interpolation = tr["interp"]
            fc.update()
            n_keys += len(pairs)
        print(f"[Bake] {len(self.tracks)} f-curves, {n_keys} keys", flush=True)


# ------------------------------------------------------------------------------------------------
# 绿车绑定：车轮滚动轴、大灯
# ------------------------------------------------------------------------------------------------
def rig_main_wheels(grp):
    """Group tyre + rim solids per wheel and hang them on an axle pivot (group at identity here)."""
    bpy.context.view_layer.update()
    clusters = {}
    for o in meshes_of(grp):
        if o.get("part_role") not in WHEEL_ROLES:
            continue
        c, _ = world_bbox_center(o)
        key = ("F" if c.x > FRONT_REAR_SPLIT_X else "R") + ("L" if c.y > 0 else "R")
        clusters.setdefault(key, []).append((o, c))
    wheels = []
    for key in ("FL", "FR", "RL", "RR"):
        items = clusters.get(key, [])
        if not items:
            print(f"  [Wheels] {grp.name}: no parts for wheel {key}", flush=True)
            continue
        tyres = [c for o, c in items if o.get("part_role") == "tire"] or [c for _, c in items]
        cx = sum(c.x for c in tyres) / len(tyres)
        cz = sum(c.z for c in tyres) / len(tyres)
        cy = sum(c.y for _, c in items) / len(items)
        piv = bpy.data.objects.new(f"{grp.name}_Axle_{key}", None)
        bpy.context.scene.collection.objects.link(piv)
        piv.empty_display_size = 0.08
        piv.parent = grp
        piv.location = (cx, cy, cz)
        bpy.context.view_layer.update()
        for o, _ in items:
            mw = o.matrix_world.copy()
            o.parent = piv
            o.matrix_parent_inverse = Matrix.Identity(4)
            o.matrix_world = mw
        wheels.append(dict(obj=piv, lx=cx, ly=cy, r=cz, name=key))
        print(f"  [Wheels] {grp.name} {key}: centre=({cx:.3f}, {cy:.3f}, {cz:.3f}) rolling r={cz:.4f} "
              f"parts={len(items)}", flush=True)
    for o in descendants(grp):
        m = TRAILER_WHEEL_RE.search(o.name)
        if o.type == "EMPTY" and m:
            wheels.append(dict(obj=o, lx=o.location.x, ly=o.location.y, r=TRAILER_WHEEL_RADIUS,
                               name="T" + m.group(1)))
    print(f"  [Wheels] {grp.name}: {len(wheels)} rolling wheels (main + trailer)", flush=True)
    bpy.context.view_layer.update()
    return wheels


def rig_headlights(grp, tag):
    """Per-tractor lamp materials (shared library materials stay untouched) + two warm spot lamps."""
    lamps = dict(sockets=[], lights=[])
    copies = {}
    lenses = []
    bpy.context.view_layer.update()
    for o in meshes_of(grp):
        role = o.get("part_role")
        if role not in HEADLIGHT_ROLES or not o.data.materials:
            continue
        if role not in copies:
            m = o.data.materials[0].copy()
            m.name = f"{tag}_{role}_lamp"
            bsdf = next(n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
            bsdf.inputs["Emission Color"].default_value = (*LAMP_RGB, 1.0)
            bsdf.inputs["Emission Strength"].default_value = 0.0
            copies[role] = m
            lamps["sockets"].append((m.node_tree, bsdf.inputs["Emission Strength"], LAMP_EMISSION[role]))
        o.data.materials[0] = copies[role]
        if role == "headlight_lens":
            _, pts = world_bbox_center(o)
            lenses.append(Vector((max(p.x for p in pts), sum(p.y for p in pts) / 8, sum(p.z for p in pts) / 8)))
    aim = Vector((math.cos(math.radians(5.0)), 0.0, -math.sin(math.radians(5.0))))
    for i, p in enumerate(lenses):
        ld = bpy.data.lights.new(f"{tag}_Headlamp_{i}", "SPOT")
        ld.energy = 0.0
        ld.color = LAMP_RGB
        ld.spot_size = math.radians(55.0)
        ld.spot_blend = 0.55
        ld.shadow_soft_size = 0.015
        lo = bpy.data.objects.new(f"{tag}_Headlamp_{i}", ld)
        bpy.context.scene.collection.objects.link(lo)
        lo.parent = grp
        lo.location = p + Vector((0.012, 0.0, 0.0))
        lo.rotation_euler = aim.to_track_quat("-Z", "Y").to_euler()
        lamps["lights"].append((ld, LAMP_SPOT_W))
    print(f"  [Headlights] {tag}: {len(copies)} lamp materials, {len(lenses)} spot lamps", flush=True)
    return lamps


# ------------------------------------------------------------------------------------------------
# 草坪：把绿车的静态占位排除换成「行驶车道」（车身下稀疏、轮辙更稀）
# ------------------------------------------------------------------------------------------------
def lane_exclusion(motion, wheels, body=(-1.76, 0.11, -0.38, 0.38), lane_w=0.45, track_w=0.25):
    poses, s, L = [], 0.0, motion.path.length
    while s <= L:
        poses.append(motion.path.pose(s))
        s += 0.04
    poses.append(motion.path.pose(L))
    poses += [motion.green_pose("S02_low_wheel_hero", 0.25 * k) for k in range(21)]
    pre = [(x, y, math.cos(yw), math.sin(yw)) for x, y, yw in poses]
    cell, grid = 0.2, {}
    xs, ys = [], []
    for x, y, c, sn in pre:
        for w in wheels:
            px, py = x + w["lx"] * c - w["ly"] * sn, y + w["lx"] * sn + w["ly"] * c
            grid.setdefault((math.floor(px / cell), math.floor(py / cell)), []).append((px, py))
        for bx in (body[0], body[1]):
            for by in (body[2], body[3]):
                xs.append(x + bx * c - by * sn)
                ys.append(y + bx * sn + by * c)
    x0, x1, y0, y1 = min(xs) - 0.3, max(xs) + 0.3, min(ys) - 0.3, max(ys) + 0.3

    def f(p):
        if not (x0 <= p.x <= x1 and y0 <= p.y <= y1):
            return 1.0
        d_body = 1e9
        for x, y, c, sn in pre:
            dx, dy = p.x - x, p.y - y
            qx, qy = dx * c + dy * sn, -dx * sn + dy * c
            d = math.hypot(max(body[0] - qx, 0.0, qx - body[1]), max(body[2] - qy, 0.0, qy - body[3]))
            if d < d_body:
                d_body = d
                if d == 0.0:
                    break
        w_body = lane_w + (1.0 - lane_w) * min(1.0, d_body / 0.15)
        gx, gy = math.floor(p.x / cell), math.floor(p.y / cell)
        d_tr = 1e9
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for px, py in grid.get((gx + i, gy + j), ()):
                    d_tr = min(d_tr, math.hypot(p.x - px, p.y - py))
        w_tr = track_w + (1.0 - track_w) * clamp((d_tr - 0.035) / 0.08)
        return min(w_body, w_tr)
    return f


# ------------------------------------------------------------------------------------------------
# 场景组装（全部调用定稿场景脚本的函数）
# ------------------------------------------------------------------------------------------------
def setup_render_video(args, res, samples, vq):
    scn.setup_render(res[0], res[1], samples, args.device)
    scene = bpy.context.scene
    if scene.cycles.device == "CPU" and args.device.upper() != "CPU":
        print(f"[Render] {args.device} unavailable -> GPU auto-detect", flush=True)
        scn.setup_render(res[0], res[1], samples, "auto")
    c = scene.cycles
    c.adaptive_threshold = vq["adaptive"]
    c.use_animated_seed = True
    scene.render.fps = args.fps
    scene.render.fps_base = 1.0
    scene.render.image_settings.compression = 15
    scene.render.use_motion_blur = bool(args.use_mb)
    scene.render.motion_blur_shutter = args.shutter
    for holder in (scene.render, c):
        if hasattr(holder, "motion_blur_position"):
            holder.motion_blur_position = "CENTER"
    print(f"[Render] {args.fps} fps, motion blur={'on' if args.use_mb else 'off'} shutter={args.shutter:.2f}, "
          f"animated seed, adaptive threshold {vq['adaptive']}", flush=True)


def build_video_scene(args, vq, cache, motion):
    sq = scn.QUALITY[vq["scene"]]
    parts.clear_scene()
    res = tuple(int(v) for v in args.res.lower().split("x"))
    samples = args.samples or vq["samples"]
    setup_render_video(args, res, samples, vq)
    world = scn.HdriWorld(scn.ph_hdri(args.hdri, sq["hdri"], cache), exposure_strength=0.85)
    scn.setup_compositor(world.horizon_rgb)

    env_col = scn.new_collection("Environment")
    src_col = scn.new_collection("_ScatterSources", exclude=False)
    leaf_src = scn.new_collection("_LeafVariants", parent=src_col)
    grass_src = scn.new_collection("_GrassVariants", parent=src_col)

    manifest = args.manifest or os.path.join(args.assets_dir, "parts_color_manifest.json")
    catalog = parts.PartsCatalog(manifest)
    mats = parts.build_materials()
    green, _ = scn.load_tractor_group("SET_T990_green", args.assets_dir, catalog, mats, "t990", "green", 0.0)
    wheels = rig_main_wheels(green)
    lamps = rig_headlights(green, "T990")
    red, red_hinge = scn.load_tractor_group("SET_T880_red", args.assets_dir, catalog, mats, "t880", "red",
                                            DUMP_MAX_DEG)
    if red_hinge is None:
        raise RuntimeError("red trailer dump hinge not found")

    leaf_mat = scn.leaf_material()
    leaf_objs = scn.make_leaf_variants(leaf_src, leaf_mat, args.seed)
    litter = scn.simple_material("Leaf_Litter_Base", (0.11, 0.05, 0.018), roughness=0.85, noise_bump=0.6,
                                 noise_scale=40.0, color2=(0.24, 0.10, 0.02))
    scn.fill_trailer(green, None, env_col, leaf_src, litter, sq["leaves_trailer"], args.seed + 20)
    red_bed = scn.fill_trailer(red, red_hinge, env_col, leaf_src, litter, sq["leaves_trailer"] * 0.8,
                               args.seed + 21, emptied=False)          # 满载出场，倾倒过程中塌陷
    scn.place(green, scn.GREEN_SET)
    scn.place(red, scn.RED_SET)

    pile_c = scn.world_of(scn.RED_SET, PILE_LOCAL)
    pile = scn.leaf_pile("Leaf_Pile_Dump", env_col, pile_c, leaf_src, litter, sq["leaves_pile"], args.seed + 30,
                         r=PILE_R, h=PILE_H)

    grass_tex = scn.ph_texture("leafy_grass", sq["tex"], cache)
    wood_tex = scn.ph_texture("weathered_planks", sq["tex"], cache)
    stones = scn.build_path(env_col, args.seed, scn.ph_texture("rock_face_04", sq["tex"], cache))
    exclusions = [lane_exclusion(motion, wheels), scn.footprint_exclusion(scn.RED_SET),
                  scn.disc_exclusion(pile_c, 0.42), scn.disc_exclusion(scn.FOOTBALL_POS, 0.16)]
    exclusions += [scn.disc_exclusion((s.location.x, s.location.y), 0.2, soft=0.06) for s in stones]
    lawn = scn.build_lawn(env_col, scn.ground_material(grass_tex), exclusions,
                          leaf_boosts=[(pile_c, 1.2, 0.8), ((scn.FENCE_LEFT_X, scn.FENCE_BACK_Y), 2.5, 0.5)])
    scn.build_fence(env_col, wood_tex)
    scn.load_football(cache, sq["model"], env_col, scn.FOOTBALL_POS)

    grass_objs = scn.load_grass(cache, sq["model"], grass_src)
    edge_src = scn.new_collection("_GrassEdgeVariants", parent=src_col)
    lawn_set = [o for o in grass_objs if any(k in o.name for k in ("large", "mid", "small"))] or grass_objs
    edge_set = [o for o in grass_objs if any(k in o.name for k in ("tall", "mid"))] or grass_objs
    for o in grass_objs:
        scn.link_only(o, grass_src)
        if o not in lawn_set:
            grass_src.objects.unlink(o)
            src_col.objects.link(o)
    for o in edge_set:
        edge_src.objects.link(o)
    gh = sorted(o.dimensions.z for o in lawn_set)[len(lawn_set) // 2]
    gs = 0.075 / max(gh, 1e-3)
    eh = max(o.dimensions.z for o in edge_set)
    es = 0.38 / max(eh, 1e-3)
    scn.scatter(lawn, "Scatter_Grass", sq["grass"], instance_col=grass_src, vgroup="grass",
                scale=(gs * 0.75, gs * 1.25), tilt=0.08, seed=args.seed + 40)
    scn.scatter(lawn, "Scatter_GrassEdge", sq["grass_edge"], instance_col=edge_src, vgroup="grass_edge",
                scale=(es * 0.8, es * 1.2), tilt=0.12, seed=args.seed + 41)
    scn.scatter(lawn, "Scatter_LawnLeaves", sq["leaves_ground"], instance_col=leaf_src, vgroup="leaves",
                scale=(0.8, 1.2), tilt=0.18, seed=args.seed + 42)
    bpy.context.view_layer.layer_collection.children[src_col.name].exclude = True

    return dict(world=world, env_col=env_col, green=green, red=red, red_hinge=red_hinge, red_bed=red_bed,
                wheels=wheels, lamps=lamps, leaf_objs=leaf_objs, pile=pile, pile_c=pile_c, res=res,
                samples=samples, football=bpy.data.objects.get("Football_ROOT"))


# ------------------------------------------------------------------------------------------------
# 动态落叶：斗内 → 滑出倾倒口 → 阻力 + 飘摆下落 → 落在叶堆 / 草坪
# ------------------------------------------------------------------------------------------------
class LeafEnv:
    def __init__(self, motion, hinge, pile_c):
        self.m = motion
        self.red_w = (Matrix.Translation(Vector(scn.RED_SET["loc"]))
                      @ Matrix.Rotation(math.radians(scn.RED_SET["yaw_deg"]), 4, "Z"))
        self.red_r3 = self.red_w.to_3x3()
        self.pivot = hinge.location.copy()
        self.pile_c = pile_c
        self.wind = Vector((0.05, 0.02, 0.0))

    def bed_pose(self, sid, t, x, y, spin, spec):
        a = self.m.dump_deg(sid, t)
        beta, sink = self.m.bed_state(sid, t)
        h = hinge_matrix(self.pivot, a)
        if spec["mode"] == "lip":
            p_b = Vector((x, y, WALL_TOP + 0.010))
            rb = h.to_3x3()
        else:
            s = slump_matrix(beta, sink)
            p_b = s @ Vector((x, y, surf_full(x, y) + 0.012))
            ramp = smoother((RAMP_X0 - p_b.x) / RAMP_LEN)
            p_b.z = lerp(p_b.z, max(p_b.z, WALL_TOP + 0.014), ramp)
            rb = h.to_3x3() @ s.to_3x3()
        r_bed = self.red_r3 @ rb
        rot = r_bed @ Matrix.Rotation(spin, 3, "Z") @ spec["R0"]
        return self.red_w @ (h @ p_b), rot.to_quaternion(), p_b, r_bed

    def ground_z(self, x, y):
        nx, ny = (x - self.pile_c[0]) / PILE_R[0], (y - self.pile_c[1]) / PILE_R[1]
        d = nx * nx + ny * ny
        if d >= 1.0:
            return 0.0
        return max(0.0, PILE_H * (1 - d) ** 1.3 - 0.01 + 0.015 * math.sin(5 * nx) * math.cos(4 * ny))

    def keepout(self, p):
        if p.y > scn.FENCE_BACK_Y - 0.2 or p.x < scn.FENCE_LEFT_X + 0.2:
            return True
        for cfg in (scn.GREEN_SET, scn.RED_SET):
            if scn.footprint_exclusion(cfg, margin=0.25, soft=0.01)(p) < 0.5:
                return True
        return False


def _rand_axis(rng):
    v = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1)))
    return v.normalized() if v.length > 1e-6 else Vector((0.0, 0.0, 1.0))


def _common_spec(rng, mode, fast):
    ang = rng.uniform(0, 2 * math.pi)
    return dict(
        mode=mode,
        R0=Euler((rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), rng.uniform(0, 2 * math.pi))).to_matrix(),
        mu=rng.uniform(0.32, 0.42), vy=rng.uniform(-0.05, 0.05), spin=rng.uniform(-1.2, 1.2),
        kick=(rng.uniform(-0.08, 0.08), rng.uniform(-0.08, 0.08), rng.uniform(0.0, 0.05)),
        drag=rng.uniform(3.0, 4.5) if fast else rng.uniform(8.0, 11.0),
        amp=rng.uniform(1.2, 2.6) if fast else rng.uniform(1.5, 3.0),
        omega=rng.uniform(7.0, 12.0) if fast else rng.uniform(2.5, 5.0),
        phi=rng.uniform(0, 2 * math.pi), flutter_dir=(math.cos(ang), math.sin(ang)),
        axis=_rand_axis(rng), rate=rng.uniform(4.0, 9.0) if fast else rng.uniform(1.5, 4.0),
        q_land=(Quaternion((0, 0, 1), rng.uniform(0, 2 * math.pi))
                @ Quaternion((1, 0, 0), rng.uniform(-0.15, 0.15) + (math.pi if rng.random() < 0.35 else 0.0))
                @ Quaternion((0, 1, 0), rng.uniform(-0.15, 0.15))),
        scale=rng.uniform(0.8, 1.2),
    )


def simulate_leaf(spec, env, sid, times):
    m = env.m
    sub = LEAF_SUBSTEPS
    dt = 1.0 / (m.fps * sub)
    t_rec0 = times[0]
    t_start = min(t_rec0, spec.get("t_spawn", t_rec0))
    n_pre = int(math.ceil((t_rec0 - t_start) / dt - 1e-9))
    t = t_rec0 - n_pre * dt
    total = n_pre + (len(times) - 1) * sub
    phase = "fly" if spec["mode"] == "drift" else "rest"
    x, y = spec.get("x", 0.0), spec.get("y", 0.0)
    speed = spin = 0.0
    pos = Vector(spec.get("pos", (0.0, 0.0, 0.0)))
    vel = Vector(spec.get("vel", (0.0, 0.0, 0.0)))
    q_fly0, t_fly0 = spec.get("q0", Quaternion()), t
    t_land, recs = None, []
    for step in range(total + 1):
        if step >= n_pre and (step - n_pre) % sub == 0:
            if phase in ("rest", "slide"):
                p_w, q_w, _, _ = env.bed_pose(sid, t, x, y, spin, spec)
                recs.append((t, p_w, q_w, phase))
            elif phase == "fly":
                recs.append((t, pos.copy(), q_fly0 @ Quaternion(spec["axis"], spec["rate"] * (t - t_fly0)), phase))
            else:
                recs.append((t, pos.copy(), None, phase))
        if step == total:
            break
        if phase == "rest" and t >= spec["t_release"]:
            phase = "slide"
        if phase == "slide":
            a = m.dump_deg(sid, t)
            beta, _ = m.bed_state(sid, t)
            slope = math.radians(a + beta)
            acc = 9.81 * (math.sin(slope) - spec["mu"] * math.cos(slope))
            speed = min(SLIDE_VMAX, speed + max(acc, SLIDE_MIN_ACC) * dt)
            x -= speed * dt
            y = clamp(y + spec["vy"] * dt, -0.15, 0.15)
            spin += spec["spin"] * dt
            p_w, q_w, p_b, r_bed = env.bed_pose(sid, t + dt, x, y, spin, spec)
            if p_b.x < EXIT_X:                 # 翻过后端板，进入自由飘落
                pos = p_w
                vel = r_bed @ Vector((-speed, 0.0, 0.3 * speed)) + Vector(spec["kick"])
                q_fly0, t_fly0, phase = q_w, t + dt, "fly"
        elif phase == "fly":
            ph = spec["omega"] * (t - t_fly0) + spec["phi"]
            fd, amp = spec["flutter_dir"], spec["amp"]
            a_fl = Vector((fd[0] * amp * math.sin(ph), fd[1] * amp * math.sin(ph), 0.35 * amp * math.cos(ph)))
            vel = vel + (GRAVITY + a_fl - (vel - env.wind) * spec["drag"]) * dt
            pos = pos + vel * dt
            gz = env.ground_z(pos.x, pos.y) + LEAF_REST_Z
            if pos.z <= gz and vel.z < 0.0:
                pos.z = gz
                phase, t_land = "land", t + dt
        t += dt

    q_land = spec["q_land"]
    locs, rots, prev = [], [], None
    for t_r, p, q, ph in recs:
        if q is None:
            qq = q_land
        elif ph == "fly" and t_land is not None and t_land - t_r < LAND_BLEND:
            ql = q_land if q.dot(q_land) >= 0.0 else -q_land
            qq = q.slerp(ql, smoother(1.0 - (t_land - t_r) / LAND_BLEND))
        else:
            qq = q
        e = qq.to_euler("XYZ", prev) if prev is not None else qq.to_euler("XYZ")
        prev = e
        locs.append(p)
        rots.append(e)
    return locs, rots, (recs[-1][1] if recs else pos)


def plan_dump_leaves(rng, n, motion):
    specs = []
    for _ in range(n):
        sp = _common_spec(rng, "heap", fast=True)
        sp["x"], sp["y"] = rng.uniform(-1.61, -1.24), rng.uniform(-0.13, 0.13)
        frac = (sp["x"] + 1.61) / 0.37                      # 后部先滑、前部后滑
        theta = clamp(11.0 + 15.0 * frac + rng.uniform(-2.5, 2.5), 8.0, DUMP_MAX_DEG - 0.8)
        delay = rng.uniform(0.0, 0.2) + min(rng.expovariate(1.0 / 0.45), 1.3)
        sp["t_release"] = min(motion.tilt_cross_time(theta) + delay, DUMP_DOWN[0] - 0.12)
        specs.append(sp)
    return specs


def build_dynamic_leaves(ctx, motion, tl, vq, seed):
    env = LeafEnv(motion, ctx["red_hinge"], ctx["pile_c"])
    rng = random.Random(seed + 500)
    times = [tl.t(lf) for lf in tl.local]
    sets = []

    def make(tag, sid, spec, locs, rots, hidden_before):
        src = rng.choice(ctx["leaf_objs"])
        o = bpy.data.objects.new(f"Leaf_Dyn_{tag}_{len(sets):03d}", src.data)
        ctx["env_col"].objects.link(o)
        o.scale = (spec["scale"],) * 3
        o.location, o.rotation_euler = locs[0], rots[0]
        sets.append(dict(obj=o, sid=sid, locs=locs, rots=rots, hidden_before=hidden_before))

    # S03：翻斗倾倒
    sid = "S03_red_dump_action"
    specs = plan_dump_leaves(rng, vq["dump_leaves"], motion)
    motion.set_releases([s["t_release"] for s in specs])
    landed = 0
    for sp in specs:
        locs, rots, end = simulate_leaf(sp, env, sid, times)
        landed += int(end.z < 0.3)
        make("Dump", sid, sp, locs, rots, False)
    print(f"[Leaves] {sid}: {len(specs)} leaves, {landed} settled on the pile / lawn by the end of the shot",
          flush=True)

    # S04：后斗口零星滑落 + 空中随风飘落
    sid = "S04_dual_backyard_finale"
    for _ in range(vq["lip_leaves"]):
        sp = _common_spec(rng, "lip", fast=True)
        sp["x"], sp["y"] = rng.uniform(-1.689, -1.668), rng.uniform(-0.14, 0.14)
        sp["t_release"] = rng.uniform(0.15, 3.4)
        locs, rots, _ = simulate_leaf(sp, env, sid, times)
        make("Lip", sid, sp, locs, rots, True)
    n_drift = 0
    for _ in range(vq["drift_leaves"]):
        for _attempt in range(12):
            sp = _common_spec(rng, "drift", fast=False)
            sp["t_spawn"] = -1.5
            sp["pos"] = (rng.uniform(-2.8, 2.2), rng.uniform(-1.4, 3.2), rng.uniform(1.0, 5.0))
            sp["vel"] = tuple(env.wind)
            sp["q0"] = Euler((rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0, 6.28))).to_quaternion()
            locs, rots, end = simulate_leaf(sp, env, sid, times)
            if not env.keepout(end) and all(not env.keepout(p) or p.z > 1.2 for p in locs[::6]):
                make("Drift", sid, sp, locs, rots, True)
                n_drift += 1
                break
    print(f"[Leaves] {sid}: {vq['lip_leaves']} leaves off the raised bed lip, {n_drift} wind-blown leaves",
          flush=True)
    return sets


# ------------------------------------------------------------------------------------------------
# 相机 + 全部动画烘焙
# ------------------------------------------------------------------------------------------------
def make_shot_cameras(tl):
    scene = bpy.context.scene
    cams = {}
    for sid in SHOT_ORDER:
        cd = bpy.data.cameras.new(f"CAM_{sid}")
        cd.sensor_fit = "AUTO"
        cd.sensor_width = 36.0
        cd.clip_start = 0.02
        cd.clip_end = 400.0
        cd.dof.use_dof = True
        cd.dof.aperture_fstop = Motion.shot_light(sid)[2]
        cd.dof.aperture_blades = 7
        co = bpy.data.objects.new(f"CAM_{sid}", cd)
        scene.collection.objects.link(co)
        mk = scene.timeline_markers.new(sid, frame=tl.g(sid, tl.local[0]))
        mk.camera = co
        cams[sid] = co
    scene.camera = cams[SHOT_ORDER[0]]
    return cams


def bake_animation(ctx, motion, tl, cams, leaf_sets, args):
    bk = Baker()
    scene = bpy.context.scene
    world = ctx["world"]
    wtree = scene.world.node_tree
    map_sock = world.mapping.inputs["Rotation"]
    map_path = map_sock.path_from_id("default_value")
    green, hinge, bed = ctx["green"], ctx["red_hinge"], ctx["red_bed"]
    times = [tl.t(lf) for lf in tl.local]
    for sid in SHOT_ORDER:
        gs = [tl.g(sid, lf) for lf in tl.local]
        # 逐镜常量：HDRI 太阳方位、主光、曝光
        sun_az, ev, _ = Motion.shot_light(sid)
        world.set_sun_azimuth(sun_az)
        bk.add(wtree, map_path, 2, gs[0], map_sock.default_value[2], "CONSTANT")
        bk.add_vec(world.sun, "rotation_euler", gs[0], tuple(world.sun.rotation_euler), "CONSTANT")
        bk.add(scene, "view_settings.exposure", 0, gs[0], args.exposure + ev, "CONSTANT")
        # 绿车位姿 + 车轮滚动
        for g, t in zip(gs, times):
            x, y, yaw = motion.green_pose(sid, t)
            bk.add_vec(green, "location", g, (x, y, 0.0))
            bk.add(green, "rotation_euler", 2, g, yaw)
        for w, series in zip(ctx["wheels"], motion.wheel_angles(sid, times, ctx["wheels"])):
            for g, a in zip(gs, series):
                bk.add(w["obj"], "rotation_euler", 1, g, a)
        # 大灯
        for g, t in zip(gs, times):
            lv = motion.headlight(sid, t)
            for tree, sock, on in ctx["lamps"]["sockets"]:
                bk.add(tree, sock.path_from_id("default_value"), 0, g, on * lv)
            for ld, on in ctx["lamps"]["lights"]:
                bk.add(ld, "energy", 0, g, on * lv)
        # 红车后斗 + 叶床塌陷
        for g, t in zip(gs, times):
            bk.add(hinge, "rotation_euler", 1, g, math.radians(-motion.dump_deg(sid, t)))
            beta, sink = motion.bed_state(sid, t)
            mtx = slump_matrix(beta, sink)
            bk.add_vec(bed, "location", g, tuple(mtx.translation))
            bk.add(bed, "rotation_euler", 1, g, math.radians(beta))
        # 相机
        cam = cams[sid]
        prev = None
        for g, t in zip(gs, times):
            loc, aim, lens, focus = motion.camera(sid, t)
            q = (aim - loc).to_track_quat("-Z", "Y")
            e = q.to_euler("XYZ", prev) if prev is not None else q.to_euler("XYZ")
            prev = e
            bk.add_vec(cam, "location", g, tuple(loc))
            bk.add_vec(cam, "rotation_euler", g, tuple(e))
            bk.add(cam.data, "lens", 0, g, lens)
            bk.add(cam.data, "dof.focus_distance", 0, g, (focus - loc).length)
    # 动态落叶
    for ls in leaf_sets:
        o, sid = ls["obj"], ls["sid"]
        gs = [tl.g(sid, lf) for lf in tl.local]
        for g, p, e in zip(gs, ls["locs"], ls["rots"]):
            bk.add_vec(o, "location", g, tuple(p))
            bk.add_vec(o, "rotation_euler", g, tuple(e))
        if ls["hidden_before"]:
            bk.add(o, "hide_render", 0, 1, 1.0, "CONSTANT")
            bk.add(o, "hide_render", 0, gs[0], 0.0, "CONSTANT")
    bk.flush()
    scene.frame_start, scene.frame_end = 1, tl.last
    world.set_sun_azimuth(Motion.shot_light(SHOT_ORDER[0])[0])


# ------------------------------------------------------------------------------------------------
# 构图校验（投影各分件包围盒）
# ------------------------------------------------------------------------------------------------
def framing_report(ctx, tl, cams, shots):
    from bpy_extras.object_utils import world_to_camera_view
    scene = bpy.context.scene
    subjects = {"green": meshes_of(ctx["green"]), "red": meshes_of(ctx["red"]), "pile": [ctx["pile"]],
                "football": meshes_of(ctx["football"]) if ctx["football"] else []}
    n = tl.n
    samples = sorted({1, n} | set(range(1, n + 1, max(1, n // 6))))
    all_ok = True
    for sid in shots:
        cam = cams[sid]
        for key, expect in FRAMING_EXPECT[sid].items():
            bad, closest = [], None
            for f in samples:
                scene.frame_set(tl.g(sid, f))
                scene.camera = cam
                x0 = y0 = 1e9
                x1 = y1 = -1e9
                behind = False
                for o in subjects[key]:
                    if o.hide_render:
                        continue
                    mw = o.matrix_world
                    for c in o.bound_box:
                        v = world_to_camera_view(scene, cam, mw @ Vector(c))
                        if v.z <= 0.0:
                            behind = True
                            continue
                        x0, x1, y0, y1 = min(x0, v.x), max(x1, v.x), min(y0, v.y), max(y1, v.y)
                if expect == "inside":
                    ok = not behind and x0 >= -0.002 and x1 <= 1.002 and y0 >= -0.002 and y1 <= 1.002
                    margin = min(x0, 1.0 - x1, y0, 1.0 - y1)
                else:
                    ok = x1 < 0.0 or x0 > 1.0 or y1 < 0.0 or y0 > 1.0 or x0 > x1
                    margin = max(-x1, x0 - 1.0, -y1, y0 - 1.0) if x0 <= x1 else 1.0
                closest = margin if closest is None else min(closest, margin)
                if not ok:
                    bad.append(f)
            status = "OK  " if not bad else "WARN"
            all_ok &= not bad
            print(f"[Framing] {status} {sid:<26} {key:<8} expect {expect:<7} worst margin {closest:+.3f} "
                  f"(fraction of frame)" + (f"  off at frames {bad}" if bad else ""), flush=True)
    print(f"[Framing] {'all checks passed' if all_ok else 'see WARN lines (bbox-based, conservative)'}", flush=True)


# ------------------------------------------------------------------------------------------------
# 渲染 / 断点续渲
# ------------------------------------------------------------------------------------------------
def shot_dir(outdir, sid):
    return os.path.join(outdir, "shots", sid)


def frame_path(outdir, sid, f):
    return os.path.join(shot_dir(outdir, sid), f"{sid}_{f:04d}.png")


def png_complete(path, res=None):
    try:
        if os.path.getsize(path) < 1024:
            return False
        with open(path, "rb") as fh:
            head = fh.read(24)
            fh.seek(-12, os.SEEK_END)
            tail = fh.read(12)
    except OSError:
        return False
    if head[:8] != b"\x89PNG\r\n\x1a\n" or head[12:16] != b"IHDR" or tail[4:8] != b"IEND":
        return False
    if res is not None:
        return (int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")) == tuple(res)
    return True


def render_frames(ctx, tl, cams, shots, frames, outdir, force):
    scene = bpy.context.scene
    res = ctx["res"]
    total = len(shots) * len(frames)
    rendered = skipped = visited = 0
    durations = []
    for sid in shots:
        d = shot_dir(outdir, sid)
        os.makedirs(d, exist_ok=True)
        for name in os.listdir(d):
            if name.endswith(".partial.png"):
                os.remove(os.path.join(d, name))
        cam = cams[sid]
        for f in frames:
            visited += 1
            out = frame_path(outdir, sid, f)
            if not force and png_complete(out, res):
                skipped += 1
                continue
            scene.frame_set(tl.g(sid, f))
            scene.camera = cam
            tmp = os.path.join(d, f".{sid}_{f:04d}.partial.png")
            scene.render.filepath = tmp
            t0 = time.time()
            bpy.ops.render.render(write_still=True)
            if not png_complete(tmp, res):
                raise RuntimeError(f"render output incomplete: {tmp}")
            os.replace(tmp, out)
            dt = time.time() - t0
            durations.append(dt)
            rendered += 1
            recent = durations[-12:]
            eta = (total - visited) * sum(recent) / len(recent)
            print(f"[Frame] {sid} {f:04d}/{tl.n:04d}  {dt:5.1f}s  rendered={rendered} skipped={skipped}  "
                  f"remaining<= {total - visited}  ETA<= {eta / 60.0:.1f} min", flush=True)
    print(f"[Render] rendered {rendered}, skipped (already complete) {skipped}", flush=True)


def contact_sheet(rows, out_path, tile_w=270):
    import numpy as np
    tiles, th, tw = {}, None, None
    for r, (_, paths) in enumerate(rows):
        for c, p in enumerate(paths):
            img = bpy.data.images.load(p, check_existing=False)
            w, h = img.size
            px = np.empty(w * h * 4, dtype=np.float32)
            img.pixels.foreach_get(px)
            bpy.data.images.remove(img)
            px = px.reshape(h, w, 4)
            k = max(1, int(round(w / float(tile_w))))
            hh, ww = (h // k) * k, (w // k) * k
            t = px[:hh, :ww].reshape(hh // k, k, ww // k, k, 4).mean(axis=(1, 3))
            if th is None:
                th, tw = t.shape[:2]
            if t.shape[:2] == (th, tw):
                tiles[(r, c)] = t
    if not tiles:
        return None
    nr, nc, gap = len(rows), max(len(p) for _, p in rows), 8
    hgt, wid = nr * th + (nr + 1) * gap, nc * tw + (nc + 1) * gap
    sheet = np.zeros((hgt, wid, 4), dtype=np.float32)
    sheet[..., :3] = 0.06
    sheet[..., 3] = 1.0
    for (r, c), t in tiles.items():
        y0 = hgt - (r + 1) * (th + gap)          # Blender 像素行自下而上：第一镜放在最上排
        x0 = gap + c * (tw + gap)
        sheet[y0:y0 + th, x0:x0 + tw] = t
    out = bpy.data.images.new("Video_Contact_Sheet", width=wid, height=hgt, alpha=False)
    out.pixels.foreach_set(sheet.reshape(-1))
    out.filepath_raw = out_path
    out.file_format = "PNG"
    out.save()
    bpy.data.images.remove(out)
    print(f"[ContactSheet] {out_path}  rows={[sid for sid, _ in rows]}", flush=True)
    return out_path


def build_contact_sheet(outdir, shots, frames, n, explicit):
    pick = frames if explicit else sorted({1, max(1, n // 4), max(1, n // 2), max(1, 3 * n // 4), n})
    pick = pick if len(pick) <= 8 else [pick[int(round(i * (len(pick) - 1) / 7.0))] for i in range(8)]
    rows = []
    for sid in shots:
        paths = [frame_path(outdir, sid, f) for f in pick if png_complete(frame_path(outdir, sid, f))]
        if paths:
            rows.append((sid, paths))
    if rows:
        contact_sheet(rows, os.path.join(outdir, "contact_sheet.png"))


def encode_videos(outdir, fps, n, crf):
    ff = shutil.which("ffmpeg")
    if not ff:
        print("[Encode] ffmpeg not found on PATH -> skipped", flush=True)
        return
    vdir = os.path.join(outdir, "video")
    os.makedirs(vdir, exist_ok=True)
    clips = []
    for sid in SHOT_ORDER:
        missing = [f for f in range(1, n + 1) if not png_complete(frame_path(outdir, sid, f))]
        if missing:
            print(f"[Encode] {sid}: {len(missing)}/{n} frames missing -> not encoded", flush=True)
            continue
        out = os.path.join(vdir, f"{sid}_{fps}fps.mp4")
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(fps), "-start_number", "1",
               "-i", os.path.join(shot_dir(outdir, sid), f"{sid}_%04d.png"),
               "-vf", "scale=trunc(iw/2)*2:trunc(ih/2)*2", "-c:v", "libx264", "-preset", "slow",
               "-crf", str(crf), "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(fps),
               "-movflags", "+faststart", out]
        if subprocess.run(cmd).returncode == 0:
            clips.append(out)
            print(f"[Encode] {out}", flush=True)
        else:
            print(f"[Encode] ffmpeg failed for {sid}", flush=True)
    if len(clips) == len(SHOT_ORDER):
        lst = os.path.join(vdir, "concat_list.txt")
        with open(lst, "w", encoding="utf-8") as fh:
            for c in clips:
                fh.write("file '" + os.path.abspath(c).replace("'", "'\\''") + "'\n")
        film = os.path.join(vdir, f"tractor_backyard_film_{fps}fps.mp4")
        cmd = [ff, "-y", "-hide_banner", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", lst,
               "-c", "copy", "-movflags", "+faststart", film]
        if subprocess.run(cmd).returncode == 0:
            print(f"[Encode] full film {film} ({len(SHOT_ORDER) * SHOT_SECONDS:.0f} s)", flush=True)
    else:
        print(f"[Encode] full film needs all {len(SHOT_ORDER)} shots complete ({len(clips)} ready)", flush=True)


# ------------------------------------------------------------------------------------------------
def main():
    args = parse_args()
    vq = VIDEO_QUALITY[args.quality]
    n = int(round(SHOT_SECONDS * args.fps))
    shots = parse_shots(args.shots)
    frames = parse_frames(args.frames, n)
    explicit_frames = args.frames.strip().lower() != "all"
    os.makedirs(args.outdir, exist_ok=True)
    cache = args.cache_dir or os.path.join(args.outdir, "_cc0_cache")
    tl = Timeline(args.fps, n)
    print(f"[Plan] {len(SHOT_ORDER)} shots x {n} frames @ {args.fps} fps; render shots={shots}, "
          f"frames/shot={len(frames)}, quality={args.quality}, res={args.res}", flush=True)
    for sid in SHOT_ORDER:
        print(f"  [Plan] {sid:<26} global frames {tl.g(sid, 1)}-{tl.g(sid, n)}", flush=True)

    t0 = time.time()
    motion = Motion(args.fps)
    ctx = build_video_scene(args, vq, cache, motion)
    leaf_sets = build_dynamic_leaves(ctx, motion, tl, vq, args.seed)
    cams = make_shot_cameras(tl)
    bake_animation(ctx, motion, tl, cams, leaf_sets, args)
    print(f"[Scene] built and baked in {time.time() - t0:.0f}s (samples={ctx['samples']})", flush=True)

    if args.save_blend:
        path = os.path.join(args.outdir, "tractor_backyard_video.blend")
        bpy.ops.wm.save_as_mainfile(filepath=path)
        print(f"[Blend] {path}", flush=True)
    if not args.no_framing_check:
        framing_report(ctx, tl, cams, shots)
    if not args.no_render:
        render_frames(ctx, tl, cams, shots, frames, args.outdir, args.force)
    if not args.no_contact_sheet:
        build_contact_sheet(args.outdir, shots, frames, n, explicit_frames)
    if args.encode:
        encode_videos(args.outdir, args.fps, n, args.crf)
    print(f"VIDEO_DONE ({time.time() - t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
