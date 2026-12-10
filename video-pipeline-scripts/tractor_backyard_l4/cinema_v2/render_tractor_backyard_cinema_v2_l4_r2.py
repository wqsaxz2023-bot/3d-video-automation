#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_tractor_backyard_cinema_v2_l4.py
=======================================
「秋日黄金时刻 · 小小农场主的收获接力」L4 电影级故事化 v2 —— 主渲染脚本
Blender 4.2.3 LTS · Cycles · Colab L4（24 GB，OptiX）

方案：fable_out/tractor_backyard_cinema_v2_plan.md（v1 视频脚本与定稿场景脚本保持不动，本脚本以模块方式复用）
  * 场景模块：优先导入 render_tractor_scene_backyard_l4_v2（存在即用），否则回落到定稿 render_tractor_scene_backyard_l4
  * 复用 v1：Baker / DrivePath / rig_main_wheels / rig_headlights / 叶床几何常量 / png_complete / contact_sheet
  * 场景扩展：cinema_v2_set.py（微地形、水洼、苔藓、道具、植被、Gobo、体积、微尘、材质升级、脱敏改名）
  * 声音：本脚本导出帧级 sfx_cues.json；配乐 / 拟音 / −14 LUFS 母版与封装见 cinema_v2_audio.py（--encode 自动调用）

成片：28.75 s / 1080×1920 / 24 fps / 7 镜 / 690 帧（96 BPM，1 拍 = 15 帧，1 小节 = 60 帧）
  S01_macro_awaken         120 帧  世界时钟 0.00–5.00 s       微距唤醒：主角枫叶落上引擎盖，大灯三级点亮，前轮碾叶
  S02_backyard_journey     120 帧  5.00–10.00 s              前 3/4 跟拍全车穿越后院（22→26 mm）：树影 Gobo 扫车身，水洼倒影，环绕 35°
  S03_meet_rackfocus        90 帧  10.00–13.75 s             过肩双移焦：绿车点头 + 双闪，主角叶被风吹进红车斗
  S04_dump_pour_close       60 帧  13.75–16.25 s             倾倒近景（双机位 A），2 mm / 8 Hz 衰减手持震动
  S05_golden_rain_slowmo    90 帧  15.10–16.60 s（0.4×）     逆光金雨慢动作（双机位 B），焦点对象 = 主角叶
  S06_craft_macro_slider    90 帧  17.00–20.71 s（借位）     质感微距 4 插镜 30/15/15/30：漆面高光条 / 胎纹 / 排气管 / 方向盘
  S07_sunset_crane_finale  120 帧  21.00–26.00 s             日落摇臂落版：后斗放下，主角叶落进水洼起涟漪，末 30 帧近定格

用法（Colab L4，/content）
  动态分镜（M1，540×960 / 16 spp / 无体积）：
    blender -b -P render_tractor_backyard_cinema_v2_l4.py -- --assets-dir $W/assets_parts \
        --outdir $W/cinema_v2 --cache-dir $W/_polyhaven --tier preview --device OPTIX
  lookdev 关键帧 + 显存探针（M2）：  --tier recommended --frames keys --vram-probe
  成片（M3，可 3 个运行时并行）：     --tier recommended --order interleave --chunk 0/3   （1/3、2/3 同理）
  只补某镜 / 某帧：                    --shots S01,S05 --frames 1-30,61,90:5   （--force 覆盖重渲）
  声画封装（M4）：                     --encode（或单独运行 cinema_v2_audio.py all）
  场景缓存：首次 --save-blend，之后 --load-blend <outdir>/cinema_v2_scene.blend 跳过 5–10 min 重建

输出（文件名与元数据均已脱敏，不含型号 / 品牌 / 非商业字样）
  <outdir>/shots/<shot>/<shot>_0001.png       16-bit PNG 逐帧母版（原子写盘，断点续渲）
  <outdir>/exr/<shot>/<shot>_0001.exr         --exr：多层 EXR（半浮点 DWAA，重新调色用）
  <outdir>/contact_sheet.png                  7 镜 × 5 关键帧抽检拼版
  <outdir>/render_ledger.jsonl                逐帧台账：耗时 / 显存峰值 / GPU 占用 / 采样上限
  <outdir>/sfx_cues.json                      帧级拟音提示表（事件 + 连续层 + 声像 / 距离）
  <outdir>/kv/KV_<shot>_<frame>.png           --kv：3 张 2160×3840 竖版 KV（A 档采样）
"""

import argparse
import importlib
import importlib.util
import json
import math
import os
import random
import re
import shutil
import subprocess
import sys
import threading
import time

import bpy
from mathutils import Euler, Matrix, Quaternion, Vector

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

# 场景模块：v2 存在就用 v2（其内部错误照常抛出），否则回落定稿脚本
if importlib.util.find_spec("render_tractor_scene_backyard_l4_v2") is not None:
    scn = importlib.import_module("render_tractor_scene_backyard_l4_v2")
else:
    scn = importlib.import_module("render_tractor_scene_backyard_l4")
SCENE_MODULE = scn.__name__
import render_tractor_backyard_video_l4 as v1  # noqa: E402
v1.scn = scn                                     # v1 辅助函数与 v2 共用同一个场景模块
parts = scn.parts
import cinema_v2_set as cset  # noqa: E402

smoother, clamp, lerp = v1.smoother, v1.clamp, v1.lerp
pose_point, meshes_of, descendants = v1.pose_point, v1.meshes_of, v1.descendants

# ================================================================================================
# 时间线（24 fps，96 BPM：1 拍 = 15 帧，1 小节 = 60 帧）
# ================================================================================================
FPS, BPM = 24, 96
FRAMES_PER_BEAT = FPS * 60 // BPM
PRE_ROLL, PAD_FRAMES = 3, 12

SHOTS = [
    dict(id="S01_macro_awaken", n=120, w0=0.00, speed=1.0),
    dict(id="S02_backyard_journey", n=120, w0=5.00, speed=1.0),
    dict(id="S03_meet_rackfocus", n=90, w0=10.00, speed=1.0),
    dict(id="S04_dump_pour_close", n=60, w0=13.75, speed=1.0),
    dict(id="S05_golden_rain_slowmo", n=90, w0=15.10, speed=0.4),
    dict(id="S06_craft_macro_slider", n=90, w0=17.00, speed=1.0, subs=(("a", 30), ("b", 15), ("c", 15), ("d", 30))),
    dict(id="S07_sunset_crane_finale", n=120, w0=21.00, speed=1.0, freeze_from=91, freeze_rate=0.25),
]
SHOT_IDS = [s["id"] for s in SHOTS]
SHOT = {s["id"]: s for s in SHOTS}
KEYFRAMES = {"S01": [1, 31, 61, 91, 120], "S02": [1, 30, 60, 90, 120], "S03": [1, 23, 46, 68, 90],
             "S04": [1, 15, 30, 45, 60], "S05": [1, 23, 45, 68, 90], "S06": [15, 38, 53, 70, 90],
             "S07": [1, 30, 61, 91, 120]}
KV_FRAMES = (("S01_macro_awaken", 70), ("S05_golden_rain_slowmo", 45), ("S07_sunset_crane_finale", 100))

# ================================================================================================
# 档位（方案 3.2）
# ================================================================================================
TIERS = {
    # 动态分镜：540×960、16 spp、关闭体积、OptiX AI 降噪
    "preview": dict(res=(540, 960), samples=16, min_samples=1, threshold=0.05, denoiser="OPTIX",
                    quality="FAST", prefilter="FAST", bounces=(8, 3, 3, 8, 0, 16), clamp=(10.0, 1.0),
                    caustics=False, tex_limit="2048", volume="off", density=0.35, dump=300, drift=90,
                    lawn_step=0.05, patches=False, dust=0.25, tex="1k", hdri="2k", scene_q="preview",
                    step_rate=1.0, holes=False),
    "fast": dict(res=(1080, 1920), samples=256, min_samples=32, threshold=0.015, denoiser="OIDN",
                 quality="BALANCED", prefilter="ACCURATE", bounces=(12, 4, 4, 12, 1, 32), clamp=(10.0, 1.0),
                 caustics=False, tex_limit="4096", volume="uniform", density=0.5, dump=600, drift=160,
                 lawn_step=0.035, patches=False, dust=0.5, tex="2k", hdri="4k", scene_q="final", step_rate=1.0,
                 holes=False),
    "recommended": dict(res=(1080, 1920), samples=512, min_samples=64, threshold=0.008, denoiser="OIDN",
                        quality="HIGH", prefilter="ACCURATE", bounces=(16, 6, 8, 16, 2, 64), clamp=(8.0, 0.6),
                        caustics=True, tex_limit="OFF", volume="full", density=1.0, dump=1200, drift=300,
                        lawn_step=0.025, patches=True, dust=1.0, tex="4k", hdri="8k", scene_q="final",
                        step_rate=1.0, holes=False),
    "ultra": dict(res=(1080, 1920), samples=1024, min_samples=128, threshold=0.005, denoiser="OIDN",
                  quality="HIGH", prefilter="ACCURATE", bounces=(24, 8, 12, 24, 3, 96), clamp=(6.0, 0.4),
                  caustics=True, tex_limit="OFF", volume="full", density=1.6, dump=1800, drift=400,
                  lawn_step=0.02, patches=True, dust=1.3, tex="4k", hdri="8k", scene_q="final", step_rate=0.5,
                  holes=True),
}
TIER_ALIASES = {"animatic": "preview", "b": "recommended", "a": "ultra", "c": "fast"}
VRAM_LIMIT_MB = 21000

# ================================================================================================
# 布景（世界坐标，米；拖拉机局部：车头 +X，左 +Y；红车 / 叶堆沿用定稿位置）
# ================================================================================================
RED_SET = scn.RED_SET
START = dict(loc=(-1.10, -0.85, 0.0), yaw_deg=0.0)       # 绿车起点（S01，左栅栏板条逆光）
TURN_IN = (-0.20, -0.85)                             # 直行段终点
MEET = dict(loc=(0.67, 1.38, 0.0), yaw_deg=100.0)        # S03 会合点（红车左侧，车头朝过肩机位）
PARK = dict(loc=(-1.15, 1.19, 0.0), yaw_deg=205.0)       # S07 并肩停车位（红车左侧 0.95 m）
FOOTBALL_V2 = (2.55, 0.25)
T_GO, T_ACC, T_CRUISE, T_TURN, T_STOP = 3.75, 5.00, 8.50, 10.00, 11.60
T_B0, T_B1 = 17.0, 20.5                              # 会合点 → 停车位（S06 借位期间，画外）
BODY_RECT = (-1.76, 0.11, 0.38)                      # 车 + 挂车占地（局部 x0, x1, |y|）

# 大灯：灯条 / 反光碗 / 透镜分别在第 31 / 46 / 61 帧点亮（各落一拍）；S03 双闪
LAMP_STAGES = (1.25, 1.875, 2.50)
LAMP_RAMP = 3.0 / FPS
BLINKS = (11.875, 12.1875)
RED_LAMPS_ON = 20.80

# 红车翻斗（世界时钟）：13.90 → 15.3125 s 平滑翻到 28°（落在第 7 小节第 1 拍的反拍），S07 开场 2 s 放下
DUMP_UP = (13.90, 15.3125)
DUMP_DOWN = (21.00, 23.00)
DUMP_MAX_DEG = v1.DUMP_MAX_DEG

# 主角枫叶
HERO_LAND_HOOD = 1.20
HERO_HOOD_LOCAL = (-0.10, -0.075)
HERO_TRAILER_LOCAL = (-1.40, 0.03)
HERO_GUST = (12.80, 13.60)
HERO_RED_LOCAL = (-1.47, 0.04)
HERO_RELEASE = 15.02
HERO_PILE_LAND = 16.50
HERO_BLOW = (23.00, 23.50)                           # S07 第 2.0 s 起风，第 2.5 s（第 61 帧，拍点）落水

# 每镜光色与大气（方案 1.4）：sun_az 可为绝对方位或按几何求解
LOOK = {
    "S01_macro_awaken": dict(rgb=(1.00, 0.85, 0.68), el=16.0, vol=0.060, ev=0.00, energy=4.8, gobo=False,
                             streaks=False, az=200.0, ev_wheel=0.8),
    # M2: flank read too dark (black body plastic under a ~half-closed canopy) -> +0.3 EV and a more open gobo
    "S02_backyard_journey": dict(rgb=(1.00, 0.82, 0.62), el=14.0, vol=0.025, ev=0.30, energy=4.2, gobo=True,
                                 streaks=False, az=-50.0, gobo_cut=0.56),
    "S03_meet_rackfocus": dict(rgb=(1.00, 0.79, 0.58), el=12.0, vol=0.020, ev=0.35, energy=4.2, gobo=True,
                               streaks=False),
    "S04_dump_pour_close": dict(rgb=(1.00, 0.76, 0.52), el=10.0, vol=0.030, ev=0.20, energy=4.4, gobo=False,
                                streaks=False, az=-60.0),
    "S05_golden_rain_slowmo": dict(rgb=(1.00, 0.72, 0.46), el=8.0, vol=0.050, ev=0.35, energy=5.2, gobo=False,
                                   streaks=True, fence_shadow=False),
    "S06_craft_macro_slider": dict(rgb=(1.00, 0.93, 0.85), el=22.0, vol=0.015, ev=0.20, energy=3.8, gobo=False,
                                   streaks=False, az=-40.0),
    "S07_sunset_crane_finale": dict(rgb=(1.00, 0.62, 0.36), el=6.0, vol=0.035, ev=0.55, energy=5.5, gobo=True,
                                    streaks=True, az=0.0),
}

DUST = {  # 每镜微尘点云：视锥近 / 远距离（m）与点数（推荐档）
    "S01_macro_awaken": (0.06, 0.8, 15000), "S02_backyard_journey": (0.3, 3.0, 15000),
    "S03_meet_rackfocus": (0.15, 2.6, 15000), "S04_dump_pour_close": (0.2, 2.0, 15000),
    "S05_golden_rain_slowmo": (1.3, 3.3, 60000), "S06_craft_macro_slider": (0.08, 0.8, 10000),
    "S07_sunset_crane_finale": (0.8, 5.0, 20000),
}

FRAMING_EXPECT = {
    "S01_macro_awaken": {"hero": ("overlap", (1.3, 2.7))},       # 75 mm macro: the leaf is larger than the frame
    "S02_backyard_journey": {"green": ("inside", (0.0, 5.0))},   # front-3/4 wide: nose + trailer tail in frame
    "S03_meet_rackfocus": {"green": ("inside", (1.7, 2.7))},
    "S04_dump_pour_close": {"pile": ("overlap", None)},
    "S05_golden_rain_slowmo": {"hero": ("inside", (0.6, 3.4))},
    "S07_sunset_crane_finale": {"green": ("inside", (2.0, 5.0)), "red": ("inside", (2.0, 5.0)),
                                "puddle_b": ("inside", (2.0, 5.0))},
}
SAFE_ZONE = dict(top=0.14, bottom=0.20, right=0.12)


# ================================================================================================
# 参数
# ================================================================================================
def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser(description="Autumn backyard cinema v2 renderer")
    ap.add_argument("--assets-dir", default=None, help="dir with the part GLBs + parts_color_manifest.json")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--cache-dir", default=None, help="CC0 cache (default <outdir>/_cc0_cache)")
    ap.add_argument("--manifest", default=None)
    ap.add_argument("--tier", default="recommended", help="preview | fast | recommended | ultra (animatic = preview)")
    ap.add_argument("--shots", default="all", help="all | none | comma list (prefix ok: S01,S05)")
    ap.add_argument("--frames", default="all", help="all | keys | 1,61,90 | 1-30 | 1-120:8 (per-shot local)")
    ap.add_argument("--order", default="film", choices=("film", "interleave"))
    ap.add_argument("--chunk", default=None, help="k/N: render only film frames with (index-1) mod N == k")
    ap.add_argument("--res", default=None, help="override tier resolution, e.g. 1080x1920")
    ap.add_argument("--samples", type=int, default=None, help="override tier max samples")
    ap.add_argument("--density-scale", type=float, default=None, help="vegetation / leaf density multiplier")
    ap.add_argument("--device", default="OPTIX", help="OPTIX | CUDA | CPU | auto")
    ap.add_argument("--compositor", default="auto", choices=("auto", "cpu", "gpu"),
                    help="auto = GPU when a GPU context exists, else CPU")
    ap.add_argument("--motion-blur", default="on", help="on | off (shutter 180° = 0.5 frame, centred)")
    ap.add_argument("--exr", action="store_true", help="also write multilayer EXR masters")
    ap.add_argument("--halation", action="store_true", help="red-channel highlight halation in the comp chain")
    ap.add_argument("--true-freeze", action="store_true", help="S07 last 30 frames = copies of frame 91")
    ap.add_argument("--kv", action="store_true", help="render the 3 portrait KV stills at 2160x3840 (A samples)")
    ap.add_argument("--vram-probe", action="store_true", help="96x170 probe render; auto density 0.85x if > 21 GB")
    ap.add_argument("--save-blend", action="store_true")
    ap.add_argument("--load-blend", default=None)
    ap.add_argument("--encode", action="store_true", help="run cinema_v2_audio.py all (music+foley+master+mux)")
    ap.add_argument("--no-persistent", action="store_true",
                    help="disable persistent data (low-RAM hosts only; costs a BVH rebuild per frame)")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--hdri", default="autumn_forest_04")
    ap.add_argument("--exposure", type=float, default=0.0, help="global EV offset")
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--offline-assets", action="store_true", help="never query Poly Haven for candidate assets")
    ap.add_argument("--no-render", action="store_true", help="build + bake + framing + cues only")
    ap.add_argument("--no-framing-check", action="store_true")
    ap.add_argument("--no-contact-sheet", action="store_true")
    ap.add_argument("--no-audit", action="store_true")
    args = ap.parse_args(argv)
    t = args.tier.strip().lower()
    t = TIER_ALIASES.get(t, t)
    if t not in TIERS:
        raise SystemExit(f"unknown tier {args.tier}; choose preview | fast | recommended | ultra")
    args.tier = t
    args.use_mb = str(args.motion_blur).strip().lower() not in ("off", "0", "false", "no", "none")
    if args.load_blend is None and not args.assets_dir:
        raise SystemExit("--assets-dir is required unless --load-blend is given")
    if args.chunk:
        m = re.fullmatch(r"(\d+)/(\d+)", args.chunk.strip())
        if not m or not 0 <= int(m.group(1)) < int(m.group(2)):
            raise SystemExit("--chunk must be k/N with 0 <= k < N")
        args.chunk = (int(m.group(1)), int(m.group(2)))
    return args


def parse_shots(spec):
    s = spec.strip().lower()
    if s == "all":
        return list(SHOT_IDS)
    if s in ("none", ""):
        return []
    out = []
    for tok in [x.strip() for x in spec.split(",") if x.strip()]:
        hit = [i for i in SHOT_IDS if i == tok or i.lower().startswith(tok.lower())]
        if len(hit) != 1:
            raise SystemExit(f"unknown shot '{tok}', choose from {SHOT_IDS}")
        if hit[0] not in out:
            out.append(hit[0])
    return [i for i in SHOT_IDS if i in out]


def parse_frames(spec, sid):
    n = SHOT[sid]["n"]
    spec = (spec or "all").strip().lower()
    if spec == "all":
        return list(range(1, n + 1))
    want = set()
    for tok in [s.strip() for s in spec.split(",") if s.strip()]:
        if tok in ("keys", "key"):
            want |= set(KEYFRAMES[sid[:3]])
            continue
        if tok in ("last", "end"):
            want.add(n)
            continue
        m = re.fullmatch(r"(\d+)-(\d+)(?::(\d+))?", tok)
        if m:
            a, b, st = int(m.group(1)), int(m.group(2)), int(m.group(3) or 1)
            want |= set(range(a, b + 1, max(1, st)))
        elif tok.isdigit():
            want.add(int(tok))
        else:
            raise SystemExit(f"bad --frames token '{tok}'")
    return sorted(f for f in want if 1 <= f <= n)


# ================================================================================================
# 时间线：镜头 → 段（S06 拆 4 段，每段独立相机与预卷，段间切换不会产生跨段运动模糊）
# ================================================================================================
class Timeline:
    def __init__(self):
        self.segs, self.film0 = [], {}
        cursor, film = 1, 1
        for s in SHOTS:
            self.film0[s["id"]] = film
            film += s["n"]
            subs = s.get("subs") or (("", s["n"]),)
            lf0 = 1
            for tag, n in subs:
                base = cursor + PRE_ROLL
                self.segs.append(dict(sid=s["id"], key=s["id"][:3] + tag, tag=tag, lf0=lf0, n=n, base=base))
                cursor = base + n + PRE_ROLL + PAD_FRAMES
                lf0 += n
        self.total_film = film - 1
        self.last = cursor

    def seg_of(self, sid, lf):
        cand = [g for g in self.segs if g["sid"] == sid]
        for g in cand:
            if g["lf0"] <= lf < g["lf0"] + g["n"]:
                return g
        return cand[0] if lf < cand[0]["lf0"] else cand[-1]

    @staticmethod
    def g(seg, lf):
        return seg["base"] + lf - seg["lf0"]

    @staticmethod
    def local_range(seg):
        return list(range(seg["lf0"] - PRE_ROLL, seg["lf0"] + seg["n"] + PRE_ROLL))

    @staticmethod
    def t_local(lf):
        return (lf - 1) / float(FPS)

    @staticmethod
    def world(sid, lf):
        s = SHOT[sid]
        ff = s.get("freeze_from")
        if ff and lf > ff:
            return s["w0"] + (ff - 1) / FPS + s["freeze_rate"] * (lf - ff) / FPS
        return s["w0"] + s["speed"] * (lf - 1) / FPS

    def film_index(self, sid, lf):
        return self.film0[sid] + lf - 1

    def shots_at_world(self, tw):
        """All (sid, fractional local frame) whose world window contains tw (S04/S05 overlap -> both)."""
        out = []
        for s in SHOTS:
            if s.get("subs"):
                continue
            t_end = self.world(s["id"], s["n"])
            if s["w0"] - 1e-6 <= tw <= t_end + 1e-6:
                ff = s.get("freeze_from")
                if ff and tw > self.world(s["id"], ff):
                    lf = ff + (tw - self.world(s["id"], ff)) * FPS / s["freeze_rate"]
                else:
                    lf = 1 + (tw - s["w0"]) * FPS / s["speed"]
                out.append((s["id"], lf))
        return out


# ================================================================================================
# 路径（多段三次贝塞尔，弧长参数化，复用 v1 DrivePath）
# ================================================================================================
class ChainPath:
    def __init__(self, cubics):
        self.parts = [v1.DrivePath(c) for c in cubics]
        self.offsets, acc = [], 0.0
        for p in self.parts:
            self.offsets.append(acc)
            acc += p.length
        self.length = acc

    def pose(self, s):
        for p, o in zip(reversed(self.parts), reversed(self.offsets)):
            if s >= o or p is self.parts[0]:
                return p.pose(s - o)
        return self.parts[0].pose(s)


def _dir(deg):
    return math.cos(math.radians(deg)), math.sin(math.radians(deg))


def _pose(cfg):
    return cfg["loc"][0], cfg["loc"][1], math.radians(cfg["yaw_deg"])


def world_of(cfg, local):
    return pose_point(_pose(cfg), (local[0], local[1], local[2] if len(local) > 2 else 0.0))


def az_of(v):
    return math.degrees(math.atan2(v.y, v.x))


def catmull(pts, ts, t):
    """Centripetal-free uniform Catmull–Rom through (ts, pts); clamps outside."""
    if t <= ts[0]:
        return Vector(pts[0])
    if t >= ts[-1]:
        return Vector(pts[-1])
    i = max(0, min(len(ts) - 2, next(k for k in range(len(ts) - 1) if ts[k] <= t <= ts[k + 1])))
    p0 = Vector(pts[max(i - 1, 0)])
    p1, p2 = Vector(pts[i]), Vector(pts[i + 1])
    p3 = Vector(pts[min(i + 2, len(pts) - 1)])
    u = (t - ts[i]) / (ts[i + 1] - ts[i])
    u2, u3 = u * u, u * u * u
    return 0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u2 + (-p0 + 3 * p1 - 3 * p2 + p3) * u3)


# ================================================================================================
# 世界时钟：所有动作都是世界时间 t 的确定性函数
# ================================================================================================
class World:
    def __init__(self):
        sx, sy = START["loc"][:2]
        mx, my = MEET["loc"][:2]
        dm = _dir(MEET["yaw_deg"])
        straight = ((sx, sy), (sx + (TURN_IN[0] - sx) / 3, sy), (sx + 2 * (TURN_IN[0] - sx) / 3, sy), TURN_IN)
        turn = (TURN_IN, (TURN_IN[0] + 0.75, TURN_IN[1]), (mx - 1.0 * dm[0], my - 1.0 * dm[1]), (mx, my))
        self.routeA = ChainPath([straight, turn])
        px, py = PARK["loc"][:2]
        dp = _dir(PARK["yaw_deg"])
        self.routeB = ChainPath([((mx, my), (mx + 0.7 * dm[0], my + 0.7 * dm[1]),
                                  (px - 0.9 * dp[0], py - 0.9 * dp[1]), (px, py))])
        # 速度曲线：起步 1.25 s → 匀速 → 转弯降到 0.8 → 余弦停稳；按路线长度解出巡航速度
        self.vc = self.routeA.length / 6.115
        self._dt = 1.0 / 480.0
        self._t0 = -1.0
        n = int((28.0 - self._t0) / self._dt) + 2
        s, acc = [], 0.0
        for i in range(n):
            t = self._t0 + i * self._dt
            s.append(acc)
            acc += self.speed_A(t) * self._dt
        k = self.routeA.length / max(acc, 1e-9)
        self._sA = [v * k for v in s]
        self.wheels = None
        self.pitch_amp = math.radians(0.6)
        print(f"[World] route A {self.routeA.length:.2f} m (cruise {self.vc:.2f} m/s, go {T_GO:.2f} s, stop "
              f"{T_STOP:.2f} s), route B {self.routeB.length:.2f} m ({T_B0:.1f}-{T_B1:.1f} s, off screen)", flush=True)

    # ---- green tractor -----------------------------------------------------------------------
    def speed_A(self, t):
        vc = self.vc
        if t < T_GO:
            return 0.0
        if t < T_ACC:
            return vc * smoother((t - T_GO) / (T_ACC - T_GO))
        if t < T_CRUISE:
            return vc
        if t < T_TURN:
            return vc * (1.0 - 0.2 * smoother((t - T_CRUISE) / (T_TURN - T_CRUISE)))
        if t < T_STOP:
            return 0.8 * vc * (1.0 - smoother((t - T_TURN) / (T_STOP - T_TURN)))
        return 0.0

    def s_A(self, t):
        f = (t - self._t0) / self._dt
        i = int(math.floor(f))
        if i < 0:
            return 0.0
        if i >= len(self._sA) - 1:
            return self._sA[-1]
        return lerp(self._sA[i], self._sA[i + 1], f - i)

    def s_B(self, t):
        return self.routeB.length * smoother((t - T_B0) / (T_B1 - T_B0))

    def green_pose_w(self, t):
        if t < T_B0:
            return self.routeA.pose(self.s_A(t))
        if t <= T_B1:
            return self.routeB.pose(self.s_B(t))
        return self.routeB.pose(self.routeB.length)

    def green_pose(self, seg, t):
        if seg["sid"].startswith("S06"):
            return _pose(PARK)
        return self.green_pose_w(t)

    def pitch(self, t):
        """Nose dip 0.6° on stopping, damped rebound (rotation about the rear axle)."""
        tau = t - T_STOP
        if tau <= 0.0 or tau > 2.5:
            return 0.0
        return self.pitch_amp * 1.35 * math.sin(math.pi * tau / 0.34) * math.exp(-tau / 0.38)

    def build_wheel_table(self, wheels):
        self.wheels = wheels
        dt = 1.0 / 240.0
        t0, t1 = -1.0, 28.0
        n = int((t1 - t0) / dt) + 1
        ang = [0.0] * len(wheels)
        table = [[0.0] * n for _ in wheels]

        def centres(t):
            x, y, yaw = self.green_pose_w(t)
            c, s = math.cos(yaw), math.sin(yaw)
            return [(x + w["lx"] * c - w["ly"] * s, y + w["lx"] * s + w["ly"] * c) for w in wheels], c, s
        prev, _, _ = centres(t0)
        for i in range(1, n):
            cur, c, s = centres(t0 + i * dt)
            for k, w in enumerate(wheels):
                ang[k] += ((cur[k][0] - prev[k][0]) * c + (cur[k][1] - prev[k][1]) * s) / w["r"]
                table[k][i] = ang[k]
            prev = cur
        self._wt = (t0, dt, table)

    def wheel_angle(self, k, t):
        t0, dt, table = self._wt
        f = (t - t0) / dt
        i = max(0, min(len(table[k]) - 2, int(math.floor(f))))
        return lerp(table[k][i], table[k][i + 1], clamp(f - i, 0.0, 1.0))

    def wheel_angles(self, seg, t, lf):
        if seg["sid"].startswith("S06"):
            base = [self.wheel_angle(k, 21.0) for k in range(len(self.wheels))]
            if seg["tag"] == "b":                      # 胎纹插镜：轮胎缓转 15°
                u = smoother((lf - seg["lf0"]) / float(seg["n"]))
                return [a + math.radians(15.0) * u for a in base]
            return base
        return [self.wheel_angle(k, t) for k in range(len(self.wheels))]

    def wheel_omega(self, t):
        if not self.wheels:
            return 0.0
        k = len(self.wheels) - 1 if len(self.wheels) < 3 else 2
        return (self.wheel_angle(k, t + 0.01) - self.wheel_angle(k, t - 0.01)) / 0.02

    # ---- lamps -------------------------------------------------------------------------------
    @staticmethod
    def _ramp(t, t0):
        return smoother((t - t0) / LAMP_RAMP)

    def lamp_level(self, role, t, has_lightbar):
        s1, s2, s3 = (self._ramp(t, x) for x in LAMP_STAGES)
        if role == "headlight_lightbar":
            v = s1
        elif role == "headlight_reflector":
            v = s2
        elif role == "headlight_lens":
            v = s3 if has_lightbar else 0.25 * s1 + 0.75 * s3
        else:                                            # spot lamps
            v = s3
        for b in BLINKS:
            d = abs(t - b)
            if d < 0.09:
                v *= 0.12 + 0.88 * smoother(d / 0.09)
        return v

    @staticmethod
    def red_lamp_level(t):
        return smoother((t - RED_LAMPS_ON) / 0.12)

    # ---- red dump ----------------------------------------------------------------------------
    @staticmethod
    def dump_deg(t):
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

    @staticmethod
    def dump_omega(t):
        return (World.dump_deg(t + 0.01) - World.dump_deg(t - 0.01)) / 0.02

    @staticmethod
    def tilt_cross_time(deg):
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
        t0, dt = 13.0, 1.0 / 240.0
        n = int((28.0 - t0) / dt) + 2
        if releases:
            inv = 1.0 / len(releases)
            rs = sorted(releases)
            vals = []
            for i in range(n):
                t = t0 + i * dt
                vals.append(sum(smoother((t - r) / v1.FLOW_LAG) for r in rs if r < t + 1e-9) * inv)
        else:
            vals = [0.0] * n
        self._flow = (t0, dt, vals)

    def dump_flow(self, t):
        t0, dt, vals = getattr(self, "_flow", (0.0, 1.0, [0.0, 0.0]))
        f = (t - t0) / dt
        i = int(math.floor(f))
        if i < 0:
            return vals[0]
        if i >= len(vals) - 1:
            return vals[-1]
        return lerp(vals[i], vals[i + 1], f - i)

    def bed_state(self, t):
        f = self.dump_flow(t)
        return v1.SLUMP_MAX_DEG * f, v1.SINK_MAX * f

    # ---- wind / clocks -----------------------------------------------------------------------
    @staticmethod
    def gust(t):
        g = 0.18 + 0.10 * math.sin(0.9 * t + 0.4) + 0.06 * math.sin(2.3 * t + 1.7) + 0.04 * math.sin(5.1 * t)
        for c, w, a in ((12.95, 0.45, 0.9), (23.15, 0.40, 0.75), (14.8, 1.2, 0.25)):
            g += a * math.exp(-((t - c) / w) ** 2)
        return max(0.0, g)

    def wind(self, t):
        g = self.gust(t)
        return Vector((0.05 + 0.9 * g * 0.6, 0.02 + 0.9 * g * 0.25, 0.0))

    @staticmethod
    def dust_clock(tw):
        return tw


# ================================================================================================
# 动态落叶（世界时钟仿真，结果按任意帧的世界时间取样；S04/S05 双机位看到的是同一次倾倒）
# ================================================================================================
class LeafTrack:
    def __init__(self, t0, h, pos, quat, phase):
        self.t0, self.h, self.pos, self.quat, self.phase = t0, h, pos, quat, phase
        self.t_release = self.t_exit = self.t_land = self.t_spawn = None

    def at(self, t):
        f = (t - self.t0) / self.h
        i = int(math.floor(f))
        if i <= 0:
            return self.pos[0].copy(), self.quat[0].copy()
        if i >= len(self.pos) - 1:
            return self.pos[-1].copy(), self.quat[-1].copy()
        u = f - i
        q0, q1 = self.quat[i], self.quat[i + 1]
        if q0.dot(q1) < 0:
            q1 = -q1
        return self.pos[i].lerp(self.pos[i + 1], u), q0.slerp(q1, u)

    def flying(self, t):
        a = self.t_release if self.t_release is not None else self.t_spawn
        return a is not None and a <= t and (self.t_land is None or t < self.t_land)


class LeafEnvV2:
    def __init__(self, world, hinge, terrain, pile_c, heaps, keepouts):
        self.w = world
        self.red_w = (Matrix.Translation(Vector((*RED_SET["loc"][:2], 0.0)))
                      @ Matrix.Rotation(math.radians(RED_SET["yaw_deg"]), 4, "Z"))
        self.red_r3 = self.red_w.to_3x3()
        self.pivot = hinge.location.copy()
        self.terrain, self.pile_c, self.heaps, self.keepouts = terrain, pile_c, heaps, keepouts

    def bed_pose(self, t, x, y, spin, spec):
        a = self.w.dump_deg(t)
        beta, sink = self.w.bed_state(t)
        h = v1.hinge_matrix(self.pivot, a)
        s = v1.slump_matrix(beta, sink)
        p_b = s @ Vector((x, y, v1.surf_full(x, y) + 0.012))
        ramp = smoother((v1.RAMP_X0 - p_b.x) / v1.RAMP_LEN)
        p_b.z = lerp(p_b.z, max(p_b.z, v1.WALL_TOP + 0.014), ramp)
        r_bed = self.red_r3 @ h.to_3x3() @ s.to_3x3()
        rot = r_bed @ Matrix.Rotation(spin, 3, "Z") @ spec["R0"]
        return self.red_w @ (h @ p_b), rot.to_quaternion(), p_b, r_bed

    def ground_z(self, x, y):
        z = self.terrain.z(x, y)
        for (cx, cy), (rx, ry), hh in [(self.pile_c, v1.PILE_R, v1.PILE_H)] + self.heaps:
            nx, ny = (x - cx) / rx, (y - cy) / ry
            d = nx * nx + ny * ny
            if d < 1.0:
                z = max(z, hh * (1 - d) ** 1.3 - 0.01 + 0.015 * math.sin(5 * nx) * math.cos(4 * ny))
        return z

    def keepout(self, p):
        if p.y > scn.FENCE_BACK_Y - 0.2 or p.x < scn.FENCE_LEFT_X + 0.2:
            return True
        return any(f(p) < 0.5 for f in self.keepouts)


def simulate_leaf_v2(spec, env, t0, t1, h_rec=1.0 / 120.0, sub=2):
    """v1 leaf model (bed rest → slide → drag / flutter flight → land), clocked by world time; records phases."""
    w = env.w
    dt = h_rec / sub
    n_rec = int(math.ceil((t1 - t0) / h_rec)) + 1
    phase = "fly" if spec["mode"] == "drift" else "rest"
    x, y = spec.get("x", 0.0), spec.get("y", 0.0)
    speed = spin = 0.0
    pos = Vector(spec.get("pos", (0.0, 0.0, 0.0)))
    vel = Vector(spec.get("vel", (0.0, 0.0, 0.0)))
    q_fly0, t_fly0 = spec.get("q0", Quaternion()), t0
    recs = []
    t_release = t_exit = t_land = None
    t = t0
    for step in range(n_rec * sub):
        if step % sub == 0:
            if phase in ("rest", "slide"):
                p_w, q_w, _, _ = env.bed_pose(t, x, y, spin, spec)
                recs.append((p_w, q_w, phase))
            elif phase == "fly":
                recs.append((pos.copy(), q_fly0 @ Quaternion(spec["axis"], spec["rate"] * (t - t_fly0)), phase))
            else:
                recs.append((pos.copy(), None, phase))
        if phase == "rest" and t >= spec.get("t_release", 1e9):
            phase, t_release = "slide", t
        if phase == "slide":
            a = w.dump_deg(t)
            beta, _ = w.bed_state(t)
            slope = math.radians(a + beta)
            acc = 9.81 * (math.sin(slope) - spec["mu"] * math.cos(slope))
            speed = min(v1.SLIDE_VMAX, speed + max(acc, v1.SLIDE_MIN_ACC) * dt)
            x -= speed * dt
            y = clamp(y + spec["vy"] * dt, -0.15, 0.15)
            spin += spec["spin"] * dt
            p_w, q_w, p_b, r_bed = env.bed_pose(t + dt, x, y, spin, spec)
            if p_b.x < v1.EXIT_X:
                pos = p_w
                vel = r_bed @ Vector((-speed, 0.0, 0.3 * speed)) + Vector(spec["kick"])
                q_fly0, t_fly0, phase, t_exit = q_w, t + dt, "fly", t + dt
        elif phase == "fly":
            ph = spec["omega"] * (t - t_fly0) + spec["phi"]
            fd, amp = spec["flutter_dir"], spec["amp"]
            a_fl = Vector((fd[0] * amp * math.sin(ph), fd[1] * amp * math.sin(ph), 0.35 * amp * math.cos(ph)))
            vel = vel + (v1.GRAVITY + a_fl - (vel - w.wind(t)) * spec["drag"]) * dt
            pos = pos + vel * dt
            gz = env.ground_z(pos.x, pos.y) + v1.LEAF_REST_Z
            if pos.z <= gz and vel.z < 0.0:
                pos.z = gz
                phase, t_land = "land", t + dt
        t += dt
    q_land = spec["q_land"]
    poss, quats, phases = [], [], []
    for i, (p, q, ph) in enumerate(recs):
        tr = t0 + i * h_rec
        if q is None:
            qq = q_land
        elif ph == "fly" and t_land is not None and t_land - tr < v1.LAND_BLEND:
            ql = q_land if q.dot(q_land) >= 0.0 else -q_land
            qq = q.slerp(ql, smoother(1.0 - (t_land - tr) / v1.LAND_BLEND))
        else:
            qq = q
        poss.append(p)
        quats.append(qq.normalized())
        phases.append(ph)
    tr = LeafTrack(t0, h_rec, poss, quats, phases)
    tr.t_release, tr.t_exit, tr.t_land = t_release, t_exit, t_land
    if spec["mode"] == "drift":
        tr.t_spawn = t0
    return tr


# ================================================================================================
# 主角枫叶（美术样条控制，不走物理仿真）
# ================================================================================================
class HeroLeaf:
    def __init__(self, world, env, ctx):
        self.w, self.env, self.ctx = world, env, ctx
        rng = random.Random(4242)
        self.R0 = Euler((0.0, 0.0, rng.uniform(0, 6.28))).to_matrix()
        self.spec = dict(R0=self.R0, mode="heap")
        sp = _pose(START)
        land = ctx["hero_hood_point"]
        self.hood_local = land["local"]
        self.hood_q_local = land["q_local"]
        # S01 fall: from above (out of frame) into the light beam, onto the hood edge
        L = Vector(self.hood_local)
        self.fall_pts = [L + Vector((0.06, -0.10, 0.42)), L + Vector((-0.03, -0.02, 0.27)),
                         L + Vector((0.04, -0.06, 0.13)), L + Vector((0.0, -0.01, 0.04)), L]
        self.fall_ts = [-0.6, 0.15, 0.6, 1.0, HERO_LAND_HOOD]
        bx, by = HERO_TRAILER_LOCAL
        self.trailer_local = Vector((bx, by, v1.surf_full(bx, by) + 0.016))
        self.hood_to_trailer_pts = [L, L + Vector((-0.05, 0.02, 0.10)), L + Vector((-0.45, 0.08, 0.32)),
                                    self.trailer_local + Vector((0.12, 0.0, 0.18)), self.trailer_local]
        self.hood_to_trailer_ts = [3.00, 3.25, 3.70, 4.15, 4.40]
        self.sp = sp

    # helpers
    def _green(self, t):
        x, y, yaw = self.w.green_pose_w(t)
        return x, y, yaw

    def _tumble(self, t, t0, rate, axis=(0.6, 0.3, 0.75)):
        return Quaternion(Vector(axis).normalized(), rate * (t - t0))

    def red_bed_point(self, t, x=None):
        x = HERO_RED_LOCAL[0] if x is None else x
        p, q, _, _ = self.env.bed_pose(t, x, HERO_RED_LOCAL[1], 0.0, self.spec)
        return p, q

    @staticmethod
    def slide_x(tau):
        """Bed slide: 3 m/s² up to 1 m/s (same kinematics for the pose and the exit search)."""
        if tau <= 0.0:
            return HERO_RED_LOCAL[0]
        if tau < 1.0 / 3.0:
            return HERO_RED_LOCAL[0] - 1.5 * tau * tau
        return HERO_RED_LOCAL[0] - 1.0 / 6.0 - (tau - 1.0 / 3.0)

    def exit_state(self):
        if not hasattr(self, "_exit"):
            t, dt = HERO_RELEASE, 1.0 / 480.0
            while True:
                t += dt
                p, q, p_b, _ = self.env.bed_pose(t, self.slide_x(t - HERO_RELEASE), HERO_RED_LOCAL[1], 0.0, self.spec)
                if p_b.x < v1.EXIT_X or t > HERO_RELEASE + 1.0:
                    break
            self._exit = (t, p, q)
        return self._exit

    def pose(self, t):
        """→ (world location, world quaternion)"""
        ctx = self.ctx
        if t < HERO_LAND_HOOD:
            gp = self.sp
            loc_l = catmull(self.fall_pts, self.fall_ts, t)
            u = smoother((t - (HERO_LAND_HOOD - 0.3)) / 0.3)
            q_air = self._tumble(t, -0.6, 2.2) @ self.hood_q_local
            q = q_air.slerp(self.hood_q_local, u) if u > 0 else q_air
            return self._to_world(gp, loc_l, q)
        if t < self.hood_to_trailer_ts[0]:
            return self._to_world(self._green(t), Vector(self.hood_local), self.hood_q_local)
        if t < self.hood_to_trailer_ts[-1]:
            loc_l = catmull(self.hood_to_trailer_pts, self.hood_to_trailer_ts, t)
            u = smoother((t - (self.hood_to_trailer_ts[-1] - 0.25)) / 0.25)
            q = self._tumble(t, 3.0, 4.0) @ self.hood_q_local
            q_rest = Quaternion((0, 0, 1), 0.9)
            return self._to_world(self._green(t), loc_l, q.slerp(q_rest, u) if u > 0 else q)
        if t < HERO_GUST[0]:
            return self._to_world(self._green(t), self.trailer_local, Quaternion((0, 0, 1), 0.9))
        if t < HERO_GUST[1]:
            g = self._green(HERO_GUST[0])
            p0, q0 = self._to_world(g, self.trailer_local, Quaternion((0, 0, 1), 0.9))
            p1, q1 = self.red_bed_point(HERO_GUST[1])
            cam = ctx["cam_S03"]
            near = cam + (p1 - cam).normalized() * 0.55 + Vector((0.0, 0.0, 0.05))
            mid = p0.lerp(near, 0.5) + Vector((0.0, 0.0, 0.45))
            ts = [HERO_GUST[0], HERO_GUST[0] + 0.25, HERO_GUST[0] + 0.55, HERO_GUST[1]]
            p = catmull([p0, mid, near, p1], ts, t)
            u = smoother((t - (HERO_GUST[1] - 0.18)) / 0.18)
            q = q0 @ self._tumble(t, HERO_GUST[0], 7.0)
            if u > 0:
                q = q.slerp(q1 if q.dot(q1) >= 0 else -q1, u)
            return p, q
        if t < HERO_RELEASE:
            return self.red_bed_point(t)
        t_exit, p_exit, q_exit = self.exit_state()
        if t < t_exit:
            return self.red_bed_point(t, self.slide_x(t - HERO_RELEASE))
        land = ctx["hero_pile_point"]
        if t < HERO_PILE_LAND:
            f = ctx["s05_focal_point"]
            pts = [p_exit, p_exit + Vector((0.05, -0.03, 0.10)), f + Vector((0.02, 0.0, 0.06)),
                   f + Vector((-0.03, 0.02, -0.08)), land]
            ts = [t_exit, t_exit + 0.18, t_exit + 0.55, t_exit + 0.95, HERO_PILE_LAND]
            p = catmull(pts, ts, t)
            q = q_exit @ Quaternion((1, 0, 0), 2 * math.pi * 1.2 * (t - t_exit) / (HERO_PILE_LAND - t_exit)) \
                @ Quaternion((0, 0, 1), 0.6 * (t - t_exit))
            u = smoother((t - (HERO_PILE_LAND - 0.15)) / 0.15)
            if u > 0:
                ql = Quaternion((0, 0, 1), 2.1)
                q = q.slerp(ql if q.dot(ql) >= 0 else -ql, u)
            return p, q
        if t < 20.95:
            return land, Quaternion((0, 0, 1), 2.1)
        heap_top, water = ctx["hero_heap_point"], ctx["hero_water_point"]
        q_heap = Quaternion((0, 0, 1), -0.7) @ Quaternion((1, 0, 0), 0.12)
        if t < HERO_BLOW[0]:
            wob = 0.04 * math.sin(9.0 * t) * smoother((t - (HERO_BLOW[0] - 0.6)) / 0.6)
            return heap_top, q_heap @ Quaternion((1, 0, 0), wob)
        if t < HERO_BLOW[1]:
            pts = [heap_top, heap_top + Vector((0.05, 0.03, 0.16)), water.lerp(heap_top, 0.45) + Vector((0, 0, 0.18)),
                   water + Vector((0.0, 0.0, 0.05)), water]
            ts = [HERO_BLOW[0], HERO_BLOW[0] + 0.12, HERO_BLOW[0] + 0.28, HERO_BLOW[1] - 0.06, HERO_BLOW[1]]
            p = catmull(pts, ts, t)
            q = q_heap @ self._tumble(t, HERO_BLOW[0], 9.0, axis=(1.0, 0.2, 0.3))
            u = smoother((t - (HERO_BLOW[1] - 0.1)) / 0.1)
            if u > 0:
                qw = Quaternion((0, 0, 1), 1.3)
                q = q.slerp(qw if q.dot(qw) >= 0 else -qw, u)
            return p, q
        age = t - HERO_BLOW[1]
        bob = 0.0018 * math.sin(2 * math.pi * age / 0.42) * math.exp(-age / 0.9)
        drift = Vector((0.012, 0.006, 0.0)) * (1.0 - math.exp(-age / 1.6))
        return water + drift + Vector((0.0, 0.0, bob)), Quaternion((0, 0, 1), 1.3 + 0.08 * (1 - math.exp(-age)))

    @staticmethod
    def _to_world(gpose, local, q_local):
        x, y, yaw = gpose
        p = pose_point((x, y, yaw), tuple(local))
        return p, Quaternion((0, 0, 1), yaw) @ q_local


# ================================================================================================
# 相机（每段一个相机；返回 loc, aim, lens, fstop, focus 点）
# ================================================================================================
class Cameras:
    def __init__(self, world, ctx):
        self.w, self.ctx = world, ctx
        rb = ctx["role_bbox"]
        self.rb = rb
        # S03：红车右侧过肩（斗内落叶清晰），看向 2 m 外的会合点
        self.c3 = world_of(RED_SET, (-1.55, -0.55, 0.62))
        self.c3_wall = world_of(RED_SET, (-1.50, -0.19, 0.49))
        self.meet_front = pose_point(_pose(MEET), (0.0, 0.0, 0.33))
        # S04：叶堆后低机位仰拍斗尾
        gate = world_of(RED_SET, (-1.70, 0.0, 0.48))
        d = _dir(RED_SET["yaw_deg"] + 180.0 - 20.0)
        self.c4 = Vector((gate.x + 0.9 * d[0], gate.y + 0.9 * d[1], 0.35))
        self.c4_aim = gate + Vector((0.0, 0.0, 0.12))
        # S05：对侧逆光，太阳躲在翻起的斗沿后
        self.q5 = world_of(RED_SET, (-1.86, 0.0, 0.30))
        yard = _dir(RED_SET["yaw_deg"] + 125.0)        # 35° off the yard axis: keeps the parked green out of frame
        self.c5 = self.q5 + Vector((2.4 * yard[0], 2.4 * yard[1], 0.02))
        self.lip = self._raised_lip()
        # S07：两车并肩 3/4 正面，摇臂从低位升到 1.6 m
        pr = pose_point(_pose(RED_SET), (-0.45, 0.0, 0.0))
        pg = pose_point(_pose(PARK), (-0.45, 0.0, 0.0))
        self.pair = (pr + pg) * 0.5
        dv = _dir(RED_SET["yaw_deg"] + 35.0)
        self.c7_end = Vector((self.pair.x + 2.95 * dv[0], self.pair.y + 2.95 * dv[1], 1.25))
        look = (self.pair - self.c7_end).to_2d().normalized()
        self.look7 = look
        self.c7_start = Vector((self.c7_end.x - 0.6 * look.x, self.c7_end.y - 0.6 * look.y, 0.30))
        # S01 wheel camera: measured front-right wheel (fallback = the old hard-coded tyre point)
        wl = ctx.get("wheels") or []
        self.fr = next((w for w in wl if w["name"] == "FR"), None) or dict(lx=-0.10, ly=-0.30, r=0.12, name="FR")

    def _ground(self, p):
        tr = self.ctx.get("terrain")                   # absent on the pre-terrain density probe -> 0
        return tr.z(p.x, p.y) if tr is not None else 0.0

    def _raised_lip(self):
        hinge = self.ctx["red_hinge"]
        piv = hinge.location
        top = Vector((-1.141, 0.0, 0.491))
        m = v1.hinge_matrix(piv, DUMP_MAX_DEG)
        return world_of(RED_SET, tuple(m @ top))

    # ---- light helpers ------------------------------------------------------------------------
    def sun(self, sid):
        lk = LOOK[sid]
        if "az" in lk:
            return lk["az"], lk["el"]
        if sid == "S01_macro_awaken":
            return 180.0, lk["el"]
        if sid == "S03_meet_rackfocus":
            return az_of((self.meet_front - self.c3).to_2d()) - 45.0, lk["el"]
        if sid == "S05_golden_rain_slowmo":
            v = self.lip - self.c5
            return az_of(v.to_2d()), math.degrees(math.atan2(v.z, v.to_2d().length)) + 0.4
        return -40.0, lk["el"]

    def gobo_target(self, sid):
        if sid == "S02_backyard_journey":
            return pose_point(self.w.green_pose_w(7.5), (-0.6, 0.0, 0.3))
        if sid == "S03_meet_rackfocus":
            return pose_point(_pose(MEET), (-0.6, 0.0, 0.3))
        return self.pair + Vector((0.0, 0.0, 0.3))

    # ---- per segment ------------------------------------------------------------------------
    def at(self, seg, lf, tw, hero_pos):
        t = Timeline.t_local(lf)
        key = seg["key"]
        w = self.w
        if key == "S01":
            sp = _pose(START)
            fr = self.fr
            c0, a0 = Vector((0.22, -0.42, 0.42)), Vector((-0.07, -0.075, 0.43))
            c_push = c0 + (a0 - c0).normalized() * 0.08 * smoother(t / 2.75)
            # M2 fix: the old end pose aimed at the *parked* tyre position, so once the car rolled off (3.75 s+)
            # the 50 mm frame stared into the underbody shadow and the crush happened below the frame edge
            # (frame 120 almost black). The wheel camera now sits at grass height ahead-right of the two crush
            # leaves and pans with the front-right tyre; a 0.25 s lag lets tyre + body slide out frame right
            # (the planned wipe into S02).
            crush_x = fr["lx"] + 0.11                                # between the two S01 crush leaves
            c1 = Vector((crush_x + 0.20, fr["ly"] - 0.36, 0.0))
            c1.z = self._ground(pose_point(sp, tuple(c1))) + 0.14
            u = smoother((t - 2.75) / 1.1)                           # settled at ~3.85 s: frame 91 is clean
            loc = pose_point(sp, tuple(c_push)).lerp(pose_point(sp, tuple(c1)), u)
            tyre_pt = (fr["lx"] + 0.35 * fr["r"], fr["ly"] - 0.03, 0.45 * fr["r"])   # front-low tread + leaves
            aim = pose_point(sp, tuple(a0)).lerp(pose_point(w.green_pose_w(tw - 0.25), tyre_pt), u)
            lens, fstop = lerp(75.0, 40.0, u), lerp(2.0, 4.0, u)     # ~0.4 m: f/4 keeps tread + leaf in focus
            lens_pt = pose_point(sp, (0.0, -0.08, 0.35))
            tyre = pose_point(w.green_pose_w(tw), tyre_pt)
            if t < 1.25:
                focus = hero_pos
            elif t < 1.85:
                focus = hero_pos.lerp(lens_pt, smoother((t - 1.25) / 0.6))
            elif t < 2.75:
                focus = lens_pt
            else:
                focus = lens_pt.lerp(tyre, smoother((t - 2.75) / 1.1))
            return loc, aim, lens, fstop, focus
        if key == "S02":
            # M2 fix: side-on 35 mm at 1.0 m is only ~0.58 m wide in 9:16, so the 1.87 m car + trailer was cut at
            # both ends and the trailer load never read. Now a front-3/4 tracking wide (2.1 m, 22 -> 26 mm) with
            # the lens at seat height so the leaf load reads; the turn still orbits toward the nose
            # (25° -> 60°, ending ~30° off the nose so the cut into the near head-on S03 keeps an angle change).
            lag = 0.12
            x, y, yaw = w.green_pose_w(tw - lag)
            uo = smoother((t - 3.5) / 1.5)
            phi = math.radians(lerp(25.0, 60.0, uo))
            d = 2.1
            bc = Vector((-0.65, 0.0))
            loc_l = (bc.x + math.sin(phi) * d, -math.cos(phi) * d, 0.50 + 0.08 * uo)
            loc = pose_point((x, y, yaw), loc_l)
            # aim slightly toward the trailer early on: the near nose and the far trailer tail balance in frame
            aim = pose_point(w.green_pose_w(tw), (lerp(-0.75, -0.65, uo), 0.0, 0.50))
            focus = pose_point(w.green_pose_w(tw), (-0.45, -0.25, 0.30))
            return loc, aim, lerp(22.0, 26.0, uo), 2.8, focus
        if key == "S03":
            loc = self.c3 + (self.meet_front - self.c3).normalized() * 0.03 * smoother(t / 3.75)
            aim = self.meet_front.lerp(self.c3_wall, 0.22) + Vector((0.0, 0.0, 0.02))
            g_front = pose_point(w.green_pose_w(tw), (0.0, 0.0, 0.33))
            if t < 1.6:
                focus = self.c3_wall
            elif t < 2.2:
                focus = self.c3_wall.lerp(g_front, smoother((t - 1.6) / 0.6))
            elif t < 2.8:
                focus = g_front
            elif t < 3.6:
                focus = hero_pos
            else:
                focus = hero_pos.lerp(self.c3_wall, smoother((t - 3.6) / 0.15))
            return loc, aim, 50.0, 2.0, focus
        if key == "S04":
            loc = self.c4.copy()
            if t > 0.15:
                tau = t - 0.15
                dec = math.exp(-tau / 1.1)
                loc += Vector((math.sin(2 * math.pi * 8 * tau), math.sin(2 * math.pi * 8 * tau + 2.1),
                               math.sin(2 * math.pi * 8 * tau + 4.0))) * 0.002 * dec
            return loc, self.c4_aim, 28.0, 4.0, self.c4_aim
        if key == "S05":
            u = smoother(t / 3.75)
            d = (self.q5 - self.c5).normalized()
            loc = self.c5 + d * 0.10 * u + Vector((0.0, 0.0, 0.03 * u))
            aim = self.q5 + Vector((0.0, 0.0, 0.10))
            return loc, aim, 100.0, 2.8, None               # focus_object = hero leaf
        if key.startswith("S06"):
            return self._s06(seg, lf)
        if key == "S07":
            uz = smoother(t / 2.0)
            uh = smoother(t / 3.0)
            ff = SHOT["S07_sunset_crane_finale"]["freeze_from"]
            tail = smoother((lf - ff) / 30.0) if lf > ff else 0.0
            c = Vector((lerp(self.c7_start.x, self.c7_end.x, uh), lerp(self.c7_start.y, self.c7_end.y, uh),
                        lerp(self.c7_start.z, self.c7_end.z, uz)))
            c += (self.pair - self.c7_end).normalized() * 0.03 * tail      # < 1 % of the distance
            right = Vector((self.look7.y, -self.look7.x, 0.0))
            aim = self.pair + right * 0.17 + Vector((0.0, 0.0, lerp(0.30, 0.66, uz)))
            lens = lerp(24.0, 26.0, smoother(t / 3.0))     # both sets incl. trailers must fit the 9:16 width
            return c, aim, lens, 5.6, self.pair + Vector((0.0, 0.0, 0.3))
        raise KeyError(key)

    def _s06(self, seg, lf):
        rb = self.rb
        tag = seg["tag"]
        u = smoother((lf - seg["lf0"]) / float(seg["n"]))
        pk = _pose(PARK)

        def W(v):
            return pose_point(pk, tuple(v))
        if tag == "a":          # 引擎盖清漆曲面：100 mm f/5.6，滑轨横移 30 cm
            lo, hi = rb["hood"]
            xc = 0.5 * (lo.x + hi.x)
            tgt = Vector((lerp(xc + 0.12, xc - 0.12, u), hi.y * 0.78, hi.z - 0.035))
            cam = tgt + Vector((0.03, 0.44, 0.12))
            return W(cam), W(tgt), 100.0, 5.6, W(tgt)
        if tag == "b":          # 越野胎纹 + 湿泥 + 卡住的碎叶：100 mm f/4，侧逆光
            wl = next((w for w in self.ctx["wheels"] if w["name"] == "FL"), self.ctx["wheels"][0])
            tgt = Vector((wl["lx"] + wl["r"] * 0.62, wl["ly"] + 0.02, wl["r"] * 0.72))
            cam = tgt + Vector((0.30, 0.30, 0.03 + 0.02 * u))
            return W(cam), W(tgt), 100.0, 4.0, W(tgt)
        if tag == "c":          # 排气管口：100 mm f/4，竖向滑轨 10 cm
            lo, hi = rb["exhaust"]
            tgt = Vector((0.5 * (lo.x + hi.x), 0.5 * (lo.y + hi.y), hi.z - 0.02))
            cam = tgt + Vector((0.30, -0.26, lerp(-0.07, 0.03, u)))
            return W(cam), W(tgt + Vector((0, 0, lerp(-0.03, 0.0, u)))), 100.0, 4.0, W(tgt)
        lo, hi = rb["steering"]  # 方向盘：85 mm f/2.8，中心盖 → 轮辐移焦 + 缓推
        hub = Vector((0.5 * (lo.x + hi.x) + 0.02, 0.0, hi.z - 0.035))
        spoke = hub + Vector((0.0, -0.07, -0.01))
        cam = hub + Vector((0.34, -0.24, 0.16)) * lerp(1.0, 0.92, u)
        return W(cam), W(hub), 85.0, 2.8, W(hub.lerp(spoke, smoother((u - 0.25) / 0.5)))


# ================================================================================================
# 渲染设置
# ================================================================================================
def apply_render_settings(args, tier, res, samples):
    scn.setup_render(res[0], res[1], samples, args.device)
    scene = bpy.context.scene
    if scene.cycles.device == "CPU" and args.device.upper() != "CPU":
        print(f"[Render] {args.device} unavailable -> GPU auto-detect", flush=True)
        scn.setup_render(res[0], res[1], samples, "auto")
    c = scene.cycles
    on_gpu = c.device == "GPU"
    prefs = bpy.context.preferences.addons["cycles"].preferences
    backend = prefs.compute_device_type if on_gpu else "CPU"
    for d in prefs.devices:                      # GPU only: no CPU + GPU hybrid
        if on_gpu and d.type == "CPU":
            d.use = False
    c.samples = samples
    c.adaptive_min_samples = min(tier["min_samples"], samples)
    c.use_adaptive_sampling = True
    c.adaptive_threshold = tier["threshold"]
    c.use_denoising = True
    if tier["denoiser"] == "OPTIX" and backend == "OPTIX":
        c.denoiser = "OPTIX"
    else:
        c.denoiser = "OPENIMAGEDENOISE"
        c.denoising_input_passes = "RGB_ALBEDO_NORMAL"
        c.denoising_prefilter = tier["prefilter"]
        if hasattr(c, "denoising_quality"):
            c.denoising_quality = tier["quality"]
        if hasattr(c, "denoising_use_gpu"):
            c.denoising_use_gpu = on_gpu
    tb, db, gb, trb, vb, tpb = tier["bounces"]
    c.max_bounces, c.diffuse_bounces, c.glossy_bounces = tb, db, gb
    c.transmission_bounces, c.volume_bounces, c.transparent_max_bounces = trb, vb, tpb
    c.caustics_reflective = bool(tier["caustics"])
    c.caustics_refractive = False
    c.sample_clamp_indirect, c.blur_glossy = tier["clamp"]
    c.sample_clamp_direct = 0.0
    c.use_light_tree = True
    c.texture_limit_render = tier["tex_limit"]
    c.use_auto_tile = True
    c.tile_size = 2048
    c.use_animated_seed = True
    c.volume_step_rate = 1.0
    scene.render.use_persistent_data = not getattr(args, "no_persistent", False)
    scene.render.fps, scene.render.fps_base = FPS, 1.0
    scene.render.use_motion_blur = bool(args.use_mb)
    scene.render.motion_blur_shutter = 0.5
    for holder in (scene.render, c):
        if hasattr(holder, "motion_blur_position"):
            holder.motion_blur_position = "CENTER"
    im = scene.render.image_settings
    im.file_format, im.color_mode, im.color_depth, im.compression = "PNG", "RGB", "16", 15
    scene.render.use_stamp = False
    for p in dir(scene.render):
        if p.startswith("use_stamp_"):
            try:
                setattr(scene.render, p, False)
            except (AttributeError, TypeError):
                pass
    if hasattr(scene.render, "compositor_device"):
        want = args.compositor
        if want == "auto":
            want = "cpu" if bpy.app.background else "gpu"
        scene.render.compositor_device = "GPU" if want == "gpu" else "CPU"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except TypeError:
        pass
    print(f"[Render] tier={args.tier} {res[0]}x{res[1]} samples {c.adaptive_min_samples}-{samples} "
          f"threshold {tier['threshold']} denoiser={c.denoiser} bounces={tier['bounces']} clamp={tier['clamp']} "
          f"device={backend} compositor={getattr(scene.render, 'compositor_device', 'CPU')} "
          f"motion blur={'180°' if args.use_mb else 'off'}", flush=True)


def setup_compositor_v2(haze_rgb, halation=False):
    """Mist → Bloom → Streaks (keyed per shot) → [Halation] → dispersion → ASC-CDL with product-colour
    protection (object index 1 = vehicles take 30 % of the grade) → vignette → Composite."""
    scene = bpy.context.scene
    vl = bpy.context.view_layer
    vl.use_pass_mist = True
    vl.use_pass_object_index = True
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    N = cset.node
    rl = N(nt, "CompositorNodeRLayers", (-1400, 0))
    comp = N(nt, "CompositorNodeComposite", (1600, 0))
    hz = N(nt, "CompositorNodeMixRGB", (-1150, 100), blend_type="MIX")
    hz.inputs[2].default_value = (*[c * 0.9 for c in haze_rgb], 1.0)
    fac = N(nt, "CompositorNodeMath", (-1300, -150), operation="MULTIPLY", name="MistAmt", label="MistAmt")
    fac.inputs[1].default_value = 0.10
    nt.links.new(rl.outputs["Mist"], fac.inputs[0])
    nt.links.new(fac.outputs[0], hz.inputs["Fac"])
    nt.links.new(rl.outputs["Image"], hz.inputs[1])
    bloom = N(nt, "CompositorNodeGlare", (-950, 100), name="Bloom")
    try:
        bloom.glare_type = "BLOOM"
    except TypeError:
        bloom.glare_type = "FOG_GLOW"
    bloom.quality, bloom.mix, bloom.threshold, bloom.size = "HIGH", -0.85, 1.2, 7
    nt.links.new(hz.outputs["Image"], bloom.inputs["Image"])
    st = N(nt, "CompositorNodeGlare", (-750, 100), name="Streaks", glare_type="STREAKS", quality="HIGH")
    st.streaks, st.threshold, st.mix, st.fade, st.angle_offset = 6, 8.0, -1.0, 0.92, math.radians(15)
    nt.links.new(bloom.outputs["Image"], st.inputs["Image"])
    last = st.outputs["Image"]
    if halation:
        sep = N(nt, "CompositorNodeSeparateColor", (-550, 300))
        nt.links.new(last, sep.inputs["Image"])
        hi = N(nt, "CompositorNodeMath", (-400, 300), operation="SUBTRACT", use_clamp=True)
        hi.inputs[1].default_value = 1.0
        nt.links.new(sep.outputs["Red"], hi.inputs[0])
        bl = N(nt, "CompositorNodeBlur", (-250, 300), filter_type="FAST_GAUSS", use_relative=True,
               factor_x=0.6, factor_y=0.6)
        nt.links.new(hi.outputs[0], bl.inputs["Image"])
        add = N(nt, "CompositorNodeMath", (-100, 300), operation="MULTIPLY_ADD")
        nt.links.new(bl.outputs["Image"], add.inputs[0])
        add.inputs[1].default_value = 0.15
        nt.links.new(sep.outputs["Red"], add.inputs[2])
        cc = N(nt, "CompositorNodeCombineColor", (50, 300))
        nt.links.new(add.outputs[0], cc.inputs["Red"])
        nt.links.new(sep.outputs["Green"], cc.inputs["Green"])
        nt.links.new(sep.outputs["Blue"], cc.inputs["Blue"])
        nt.links.new(sep.outputs["Alpha"], cc.inputs["Alpha"])
        last = cc.outputs["Image"]
    ld = N(nt, "CompositorNodeLensdist", (-350, 100))
    ld.inputs["Distortion"].default_value = 0.0
    ld.inputs["Dispersion"].default_value = 0.006
    nt.links.new(last, ld.inputs["Image"])
    cb = N(nt, "CompositorNodeColorBalance", (0, 100), correction_method="OFFSET_POWER_SLOPE")
    cb.slope = (1.03, 1.015, 0.985)        # highlights +3 % gold
    cb.offset = (-0.004, 0.0015, 0.003)    # shadows +2 % cyan
    cb.power = (1.0, 1.0, 1.0)
    nt.links.new(ld.outputs["Image"], cb.inputs["Image"])
    idm = N(nt, "CompositorNodeIDMask", (0, -200), index=1, use_antialiasing=True)
    nt.links.new(rl.outputs["IndexOB"], idm.inputs["ID value"])
    pm = N(nt, "CompositorNodeMath", (200, -200), operation="MULTIPLY")
    pm.inputs[1].default_value = 0.70
    nt.links.new(idm.outputs["Alpha"], pm.inputs[0])
    prot = N(nt, "CompositorNodeMixRGB", (350, 50), blend_type="MIX")
    nt.links.new(pm.outputs[0], prot.inputs["Fac"])
    nt.links.new(cb.outputs["Image"], prot.inputs[1])
    nt.links.new(ld.outputs["Image"], prot.inputs[2])
    em = N(nt, "CompositorNodeEllipseMask", (350, -350), width=0.92, height=0.95)
    blur = N(nt, "CompositorNodeBlur", (550, -350), filter_type="FAST_GAUSS", use_relative=True,
             factor_x=28.0, factor_y=28.0)
    nt.links.new(em.outputs["Mask"], blur.inputs["Image"])
    mr = N(nt, "CompositorNodeMapRange", (750, -350))
    mr.inputs["To Min"].default_value = 0.80
    mr.inputs["To Max"].default_value = 1.0
    nt.links.new(blur.outputs["Image"], mr.inputs["Value"])
    vg = N(nt, "CompositorNodeMixRGB", (1000, 50), blend_type="MULTIPLY")
    vg.inputs["Fac"].default_value = 1.0
    nt.links.new(prot.outputs["Image"], vg.inputs[1])
    nt.links.new(mr.outputs["Value"], vg.inputs[2])
    nt.links.new(vg.outputs["Image"], comp.inputs["Image"])
    return dict(mist=fac, streaks=st)


def tex_chain(asset, want, cache):
    order = ["8k", "4k", "2k", "1k"]
    for r in order[order.index(want):] if want in order else order:
        try:
            return scn.ph_texture(asset, r, cache), r
        except (KeyError, RuntimeError):
            continue
    raise RuntimeError(f"no texture resolution available for {asset}")


def hdri_chain(asset, want, cache):
    order = ["8k", "4k", "2k", "1k"]
    for r in order[order.index(want):] if want in order else order:
        try:
            return scn.ph_hdri(asset, r, cache), r
        except (KeyError, RuntimeError):
            continue
    raise RuntimeError(f"no HDRI resolution available for {asset}")


# ================================================================================================
# 场景组装
# ================================================================================================
def role_bboxes(grp):
    bpy.context.view_layer.update()
    out = {}
    for o in meshes_of(grp):
        r = o.get("part_role")
        if not r:
            continue
        _, pts = v1.world_bbox_center(o)
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
        if r in out:
            a, b = out[r]
            lo = Vector((min(a.x, lo.x), min(a.y, lo.y), min(a.z, lo.z)))
            hi = Vector((max(b.x, hi.x), max(b.y, hi.y), max(b.z, hi.z)))
        out[r] = (lo, hi)
    return out


def lamp_roles(lamps, tag):
    """Map v1 rig_headlights sockets back to their roles via the per-tractor lamp material names."""
    by_tree = {m.node_tree.as_pointer(): m.name for m in bpy.data.materials if m.use_nodes and m.node_tree}
    out = []
    for tree, sock, on in lamps["sockets"]:
        name = by_tree.get(tree.as_pointer(), "")
        role = name[len(tag) + 1:-5] if name.startswith(tag + "_") and name.endswith("_lamp") else "headlight_lens"
        out.append((tree, sock, on, role))
    return out


def route_poses(world, step=0.05):
    poses = []
    for path in (world.routeA, world.routeB):
        s = 0.0
        while s <= path.length:
            poses.append(path.pose(s))
            s += step
        poses.append(path.pose(path.length))
    return poses


def build_scene(args, tier, cache, world, density):
    t_build = time.time()
    sq = scn.QUALITY[tier["scene_q"]]
    parts.clear_scene()
    res = tuple(int(v) for v in args.res.lower().split("x")) if args.res else tier["res"]
    samples = args.samples or tier["samples"]
    apply_render_settings(args, tier, res, samples)
    hdri_path, hres = hdri_chain(args.hdri, tier["hdri"], cache)
    hw = scn.HdriWorld(hdri_path, exposure_strength=0.85)
    comp = setup_compositor_v2(hw.horizon_rgb, args.halation)
    resolver = cset.AssetResolver(cache, offline=args.offline_assets)

    env_col = scn.new_collection("Environment")
    prop_col = scn.new_collection("Props")
    fx_col = scn.new_collection("FX")
    src_col = scn.new_collection("_ScatterSources", exclude=False)
    leaf_src = scn.new_collection("_LeafVariants", parent=src_col)
    grass_src = scn.new_collection("_GrassVariants", parent=src_col)
    misc_src = scn.new_collection("_ProtoMisc", parent=src_col)

    manifest = args.manifest or os.path.join(args.assets_dir, "parts_color_manifest.json")
    codes = cset.sensitive_codes(manifest)
    green_key = next((k for k, v in codes.items() if v == "GREEN"), None)
    red_key = next((k for k, v in codes.items() if v == "RED"), None)
    if not green_key or not red_key:
        raise RuntimeError("manifest does not name the green / red vehicle models")
    catalog = parts.PartsCatalog(manifest)
    mats = parts.build_materials()
    cset.upgrade_vehicle_materials(mats)
    green, _ = scn.load_tractor_group("GREEN_SET", args.assets_dir, catalog, mats, green_key, "green", 0.0)
    wheels = v1.rig_main_wheels(green)
    lamps_g = v1.rig_headlights(green, "GREEN")
    rbox = role_bboxes(green)
    red, red_hinge = scn.load_tractor_group("RED_SET", args.assets_dir, catalog, mats, red_key, "red",
                                            DUMP_MAX_DEG)          # tilt > 0 builds the dump hinge (keyed later)
    if red_hinge is None:
        raise RuntimeError("red trailer dump hinge not found")
    lamps_r = v1.rig_headlights(red, "RED")
    for grp in (green, red):
        for o in meshes_of(grp):
            o.pass_index = 1                      # product-colour protection mask

    rng = random.Random(args.seed + 900)
    leaf_mat = cset.leaf_material_v2(holes=tier["holes"])
    leaf_objs = scn.make_leaf_variants(leaf_src, leaf_mat, args.seed)
    for o in leaf_objs:
        cset.add_edge_attr(o)
    litter = scn.simple_material("Leaf_Litter_Base", (0.11, 0.05, 0.018), roughness=0.85, noise_bump=0.6,
                                 noise_scale=40.0, color2=(0.24, 0.10, 0.02))
    scn.fill_trailer(green, None, env_col, leaf_src, litter, sq["leaves_trailer"], args.seed + 20)
    red_bed = scn.fill_trailer(red, red_hinge, env_col, leaf_src, litter, sq["leaves_trailer"] * 0.8,
                               args.seed + 21, emptied=False)
    cset.tread_leaves(wheels, leaf_objs, env_col, rng)
    world.build_wheel_table(wheels)
    scn.place(green, START)
    scn.place(red, RED_SET)

    # ---- piles, path stones -------------------------------------------------------------------
    pile_c = scn.world_of(RED_SET, v1.PILE_LOCAL)
    pile = scn.leaf_pile("Leaf_Pile_Dump", env_col, pile_c, leaf_src, litter, sq["leaves_pile"] * density ** 0.5,
                         args.seed + 30, r=v1.PILE_R, h=v1.PILE_H)
    cams_probe = Cameras(world, dict(role_bbox=rbox, red_hinge=red_hinge, wheels=wheels))
    look7 = cams_probe.look7
    right7 = Vector((look7.y, -look7.x))
    e7 = cams_probe.c7_end.to_2d()
    heap_c = e7 + look7 * 1.30 - right7 * 0.35
    heap_r, heap_h = (0.30, 0.25), 0.14
    heap = scn.leaf_pile("Leaf_Heap_Front", env_col, (heap_c.x, heap_c.y), leaf_src, litter,
                         sq["leaves_pile"] * 0.8 * density ** 0.5, args.seed + 31, r=heap_r, h=heap_h)
    rock_tex, _ = tex_chain("rock_face_04", tier["tex"] if tier["tex"] != "4k" else "4k", cache)
    stones = scn.build_path(env_col, args.seed, rock_tex)
    stone_xy = [(s.location.x, s.location.y) for s in stones]

    # ---- puddles ------------------------------------------------------------------------------
    pud_a = None
    for tc in (7.0, 6.6, 7.4, 6.2, 7.8, 8.2):
        cand = pose_point(world.green_pose_w(tc), (-0.5, -0.64, 0.0)).to_2d()
        if min((cand - Vector(p)).length for p in stone_xy) > 0.42:
            pud_a = cand
            break
    pud_a = pud_a or pose_point(world.green_pose_w(7.0), (-0.5, -0.64, 0.0)).to_2d()
    pud_b = e7 + look7 * 2.00 + right7 * 0.12      # mirror point of the cars for a 1.25 m camera
    puddles = [("A", pud_a, (0.30, 0.18), world.green_pose_w(7.0)[2]),
               ("B", pud_b, (0.30, 0.22), math.atan2(look7.y, look7.x))]

    # ---- props layout -------------------------------------------------------------------------
    bench_loc, bench_yaw = (-3.95, -0.25), 0.0
    crate_loc, crate_yaw = (3.35, 1.85), math.radians(15.0)
    logs_loc, logs_yaw = (2.9, 3.30), 0.0
    can_loc, can_yaw = tuple(pose_point(world.green_pose_w(6.4), (-0.25, -0.86, 0.0)).to_2d()), math.radians(-25)
    planter_corner, arm_a, arm_b = (scn.FENCE_LEFT_X + 0.15, scn.FENCE_BACK_Y - 0.15), 2.4, 2.0

    # ---- terrain ------------------------------------------------------------------------------
    bounds = (scn.FENCE_LEFT_X - 0.25, 8.0, -8.0, scn.FENCE_BACK_Y + 0.25)
    terrain = cset.Terrain(args.seed + 3, bounds)
    for (x, y, yaw) in route_poses(world, 0.05) + [_pose(START), _pose(MEET), _pose(PARK)]:
        terrain.flat_rect(x, y, yaw, BODY_RECT[0] - 0.08, BODY_RECT[1] + 0.08, BODY_RECT[2] + 0.06)
    rx, ry, ryaw = _pose(RED_SET)
    terrain.flat_rect(rx, ry, ryaw, -1.82, 0.15, 0.42)
    terrain.flat_disc(pile_c[0], pile_c[1], 0.48)
    terrain.flat_disc(heap_c.x, heap_c.y, 0.34)
    terrain.flat_disc(FOOTBALL_V2[0], FOOTBALL_V2[1], 0.16)
    for p in stone_xy:
        terrain.flat_disc(p[0], p[1], 0.24)
    for _, c, (prx, pry), yaw in puddles:
        terrain.add_puddle(c.x, c.y, prx, pry, yaw)
    terrain.flat_rect(bench_loc[0], bench_loc[1], bench_yaw, -0.25, 0.25, 0.66)
    terrain.flat_rect(crate_loc[0], crate_loc[1], crate_yaw, -0.35, 0.80, 0.40)
    terrain.flat_rect(logs_loc[0], logs_loc[1], logs_yaw, -0.32, 0.32, 0.5)
    terrain.flat_disc(can_loc[0], can_loc[1], 0.2)
    cx_, cy_ = planter_corner
    terrain.flat_rect(cx_ + arm_a / 2, cy_ - 0.225, 0.0, -arm_a / 2 - 0.05, arm_a / 2 + 0.05, 0.28)
    terrain.flat_rect(cx_ + 0.225, cy_ - arm_b / 2, 0.0, -0.28, 0.28, arm_b / 2 + 0.05)
    terrain.flat_segment(scn.FENCE_LEFT_X, scn.FENCE_BACK_Y, 4.8, scn.FENCE_BACK_Y, 0.15)
    terrain.flat_segment(scn.FENCE_LEFT_X, -3.6, scn.FENCE_LEFT_X, scn.FENCE_BACK_Y, 0.15)
    terrain.finalize()

    # ---- frustum density samples (7 shots' camera trajectories) -------------------------------
    tl = Timeline()
    cam_samples = []
    for seg in tl.segs:
        for k in range(5):
            lf = seg["lf0"] + int(round(k * (seg["n"] - 1) / 4.0))
            tw = tl.world(seg["sid"], lf)
            loc, aim, lens, _, _ = cams_probe.at(seg, lf, tw, Vector((0, 0, 0.5)))
            rot = (aim - loc).to_track_quat("-Z", "Y").to_matrix()
            cam_samples.append((tuple(loc), [tuple(r) for r in rot], lens))

    np = __import__("numpy")
    lane_poses = route_poses(world, 0.05) + [_pose(START), _pose(MEET), _pose(PARK)]
    red_ex = scn.footprint_exclusion(RED_SET)
    track_pts = []
    for (x, y, yaw) in lane_poses[::2]:
        c, s = math.cos(yaw), math.sin(yaw)
        for w in wheels:
            track_pts.append((x + w["lx"] * c - w["ly"] * s, y + w["lx"] * s + w["ly"] * c))
    track_pts = np.array(track_pts)

    def attr_fn(me, X, Y):
        X = X.astype(np.float64)
        Y = Y.astype(np.float64)
        n = len(X)
        Z = terrain.z_np(X, Y)
        dens = cset.frustum_density(X, Y, Z, cam_samples, res)
        # lane: sparse grass under the body path, sparser in the wheel tracks (v1 rule, vectorised)
        d_body = np.full(n, 1e3)
        for (x, y, yaw) in lane_poses:
            c, s = math.cos(yaw), math.sin(yaw)
            dx, dy = X - x, Y - y
            qx, qy = dx * c + dy * s, -dx * s + dy * c
            ex = np.maximum(np.maximum(BODY_RECT[0] - qx, 0.0), qx - BODY_RECT[1])
            ey = np.maximum(np.abs(qy) - BODY_RECT[2], 0.0)
            np.minimum(d_body, np.hypot(ex, ey), out=d_body)
        w_lane = 0.45 + 0.55 * np.minimum(1.0, d_body / 0.15)
        d_tr = np.full(n, 1e3)
        near = np.nonzero(d_body < 0.2)[0]
        for i0 in range(0, len(near), 4000):
            idx = near[i0:i0 + 4000]
            dd = np.hypot(X[idx, None] - track_pts[None, :, 0], Y[idx, None] - track_pts[None, :, 1]).min(axis=1)
            d_tr[idx] = dd
        w_track = 0.25 + 0.75 * np.clip((d_tr - 0.035) / 0.08, 0.0, 1.0)
        tr_wear = 1.0 - np.clip((d_tr - 0.03) / 0.06, 0.0, 1.0)
        ex = np.minimum(w_lane, w_track)
        # red footprint (0 under the red set), discs
        yaw = math.radians(RED_SET["yaw_deg"])
        c, s = math.cos(-yaw), math.sin(-yaw)
        dx, dy = X - RED_SET["loc"][0], Y - RED_SET["loc"][1]
        qx, qy = dx * c - dy * s, dx * s + dy * c
        ddx = np.maximum(np.maximum(-1.78 - qx, 0.0), qx - 0.13)
        ddy = np.maximum(np.maximum(-0.40 - qy, 0.0), qy - 0.40)
        ex = np.minimum(ex, np.minimum(1.0, np.hypot(ddx, ddy) / 0.12))

        def disc(cx, cy, r, soft=0.08):
            return np.clip((np.hypot(X - cx, Y - cy) - r) / soft, 0.0, 1.0)
        ex = np.minimum(ex, disc(pile_c[0], pile_c[1], 0.42))
        ex = np.minimum(ex, disc(heap_c.x, heap_c.y, 0.30))
        ex = np.minimum(ex, disc(FOOTBALL_V2[0], FOOTBALL_V2[1], 0.16))
        ex = np.minimum(ex, disc(can_loc[0], can_loc[1], 0.13, 0.05))
        d_st = np.full(n, 1e3)
        for p in stone_xy:
            np.minimum(d_st, np.hypot(X - p[0], Y - p[1]), out=d_st)
        ex = np.minimum(ex, np.clip((d_st - 0.2) / 0.06, 0.0, 1.0))
        e_p = terrain.puddle_e_np(X, Y)
        ex = np.minimum(ex, np.clip((e_p - 1.0) / 0.15, 0.0, 1.0))
        for (lx, ly, lyaw, x0, x1, hy, wv) in ((bench_loc[0], bench_loc[1], bench_yaw, -0.2, 0.2, 0.62, 0.4),
                                                (crate_loc[0], crate_loc[1], crate_yaw, -0.3, 0.75, 0.36, 0.0),
                                                (logs_loc[0], logs_loc[1], logs_yaw, -0.3, 0.3, 0.45, 0.0)):
            c, s = math.cos(lyaw), math.sin(lyaw)
            qx, qy = (X - lx) * c + (Y - ly) * s, -(X - lx) * s + (Y - ly) * c
            inside = (qx > x0) & (qx < x1) & (np.abs(qy) < hy)
            ex = np.where(inside, np.minimum(ex, wv), ex)
        inside_pl = (((X > cx_) & (X < cx_ + arm_a) & (Y > cy_ - 0.45) & (Y < cy_)) |
                     ((X > cx_) & (X < cx_ + 0.45) & (Y > cy_ - arm_b) & (Y < cy_)))
        ex = np.where(inside_pl, 0.0, ex)
        fence = (Y > scn.FENCE_BACK_Y - 0.05) | (X < scn.FENCE_LEFT_X + 0.05)
        ex = np.where(fence, 0.0, ex)
        de = np.minimum(np.abs(Y - scn.FENCE_BACK_Y), np.abs(X - scn.FENCE_LEFT_X))
        in_yard = (Y < scn.FENCE_BACK_Y) & (X > scn.FENCE_LEFT_X)
        edge = np.where(in_yard, np.maximum(0.0, 1.0 - de / 0.55), 0.0)
        near_lvl = dens >= 599.0
        sway = np.where(near_lvl, 1.0, 0.0) * ex * (1.0 - edge)
        grass = dens / 600.0 * ex * (1.0 - edge) * np.where(near_lvl, 0.65, 1.0)
        leaves = 0.22 + 0.55 * np.maximum(0.0, 1.0 - de / 1.6)
        for (cx, cy), r, wv in ((pile_c, 1.2, 0.8), ((scn.FENCE_LEFT_X, scn.FENCE_BACK_Y), 2.5, 0.5),
                                ((heap_c.x, heap_c.y), 0.9, 0.7)):
            leaves += wv * np.maximum(0.0, 1.0 - np.hypot(X - cx, Y - cy) / r)
        leaves = np.minimum(1.0, leaves) * np.where(e_p < 1.0, 0.0, 1.0)
        nz = cset.value_noise_np(X * 1.3, Y * 1.3, 91)
        flowers = (np.clip((d_st - 0.26) / 0.1, 0, 1) * np.clip((0.75 - d_st) / 0.2, 0, 1) * (Y < -1.3) +
                   0.6 * edge * np.clip(nz, 0, 1) + 0.25 * np.clip(nz - 0.45, 0, 1)) * ex
        moss = np.where(d_st > 0.17, 1.0 - np.clip(np.abs(d_st - 0.205) / 0.05, 0, 1), 0.0)
        moss = np.maximum(moss, 0.7 * np.where(fence, 0.0, np.maximum(0.0, 1.0 - de / 0.12)))
        clover = (np.clip((d_st - 0.22) / 0.05, 0, 1) * np.clip((0.45 - d_st) / 0.1, 0, 1) +
                  0.35 * np.clip(cset.value_noise_np(X * 2.1, Y * 2.1, 92) - 0.4, 0, 1)) * ex
        shrub = edge * np.clip(cset.value_noise_np(X * 0.9, Y * 0.9, 93) + 0.2, 0, 1) * np.where(fence, 0, 1)
        corner = np.maximum(0.0, 1.0 - np.hypot(X - logs_loc[0], Y - logs_loc[1]) / 1.0)
        fern = np.maximum(edge * np.clip(cset.value_noise_np(X * 1.7, Y * 1.7, 94) - 0.1, 0, 1), corner * 0.8)
        fern *= np.where(fence, 0, 1) * ex
        rocks = np.maximum(edge * 0.6, corner) * np.clip(cset.value_noise_np(X * 2.7, Y * 2.7, 95) - 0.2, 0, 1)
        wet = np.clip(1.0 - (e_p - 1.0) / 0.9, 0.0, 1.0) * 0.8
        wet = np.where(e_p < 1.0, 1.0, wet)
        for name, arr in (("grass", grass), ("grass_edge", edge * ex), ("leaves", leaves), ("flowers", flowers),
                          ("moss", moss), ("clover", clover), ("shrub", shrub), ("fern", fern), ("rocks", rocks),
                          ("sway", sway)):
            cset.set_point_attr(me, name, np.clip(arr, 0.0, 1.0))
        rgba = np.stack([wet, np.clip(moss * 0.9, 0, 1), tr_wear * (d_body < 0.05), np.ones(n)], axis=1)
        cset.set_color_attr(me, "v2_mask", rgba)

    grass_tex, gres = tex_chain("leafy_grass", "8k" if tier["tex"] == "4k" else tier["tex"], cache)
    mud_id = resolver.resolve("mud", ["brown_mud_leaves_01", "brown_mud_02"], "textures", ["mud", "wet"])
    moss_id = resolver.resolve("moss", ["moss_wood", "mossy_rock", "forest_moss"], "textures", ["moss"])
    mud_tex = moss_tex = None
    for aid, slot in ((mud_id, "mud"), (moss_id, "moss")):
        if aid:
            try:
                t, _ = tex_chain(aid, tier["tex"], cache)
                if slot == "mud":
                    mud_tex = t
                else:
                    moss_tex = t
            except Exception as exc:
                print(f"  [Asset] {aid} texture failed ({exc}) -> procedural", flush=True)
    ground = cset.ground_material_v2(scn, grass_tex, mud_tex, moss_tex)
    patches = []
    if tier["patches"]:
        s0 = pose_point(_pose(START), (0.0, 0.0, 0.0))
        patches.append((s0.x - 0.6, s0.y - 1.2, s0.x + 0.9, s0.y + 0.4))
        patches.append((min(heap_c.x, pud_b.x) - 0.7, min(heap_c.y, pud_b.y) - 0.6,
                        max(heap_c.x, pud_b.x) + 0.7, max(heap_c.y, pud_b.y) + 0.6))
    lawns = cset.build_lawn_v2(env_col, ground, terrain, attr_fn, bounds, tier["lawn_step"], patches)
    bpy.ops.mesh.primitive_plane_add(size=160.0, location=(0, 0, -0.08))
    far = bpy.context.active_object
    far.name = "Ground_Far"
    scn.link_only(far, env_col)
    far.data.materials.append(ground)
    far.visible_camera = False
    far.visible_glossy = False

    # ---- water -------------------------------------------------------------------------------
    water_objs = {}
    for tag, c, (prx, pry), yaw in puddles:
        mat, handles = cset.water_material(f"Puddle_Water_{tag}", ripple=(tag == "B"))
        verts = [(0.0, 0.0, 0.0)] + [(prx * 1.02 * math.cos(2 * math.pi * k / 64), pry * 1.02 *
                                      math.sin(2 * math.pi * k / 64), 0.0) for k in range(64)]
        faces = [(0, 1 + k, 1 + (k + 1) % 64) for k in range(64)]
        wo = cset.py_mesh(f"Puddle_{tag}", verts, faces, env_col, smooth=False, mat=mat)
        wo.location = (c.x, c.y, -0.006)
        wo.rotation_euler = (0, 0, yaw)
        water_objs[tag] = (wo, handles)

    # ---- fence, football ----------------------------------------------------------------------
    wood_tex, _ = tex_chain("weathered_planks", tier["tex"], cache)
    fence_col = scn.new_collection("Fence")
    before = set(bpy.data.objects)
    scn.build_fence(fence_col, wood_tex)
    fence = [o for o in bpy.data.objects if o not in before and not o.hide_render]
    scn.load_football(cache, sq["model"], prop_col, FOOTBALL_V2)

    # ---- vegetation ---------------------------------------------------------------------------
    grass_objs = scn.load_grass(cache, sq["model"], grass_src)
    extra = cset.try_ph_models(scn, resolver, "grass_extra", ["grass_medium_02", "grass_bermuda_01"],
                               ["grass"], cache, sq["model"], grass_src)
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
    for o in extra:                     # Collection Info resets child transforms: keep only similar-height tufts
        if 0.6 * gh <= o.dimensions.z <= 1.6 * gh:
            scn.link_only(o, grass_src)
            lawn_set.append(o)
    eh = max(o.dimensions.z for o in edge_set)
    es = 0.38 / max(eh, 1e-3)

    def proto_col(name, objs):
        c = scn.new_collection(name, parent=src_col)
        for o in objs:
            scn.link_only(o, c)
        return c
    fl = cset.try_ph_models(scn, resolver, "flowers", ["dandelion_01", "celandine_01"], ["flower", "plant"],
                            cache, sq["model"], misc_src)
    fl_scale = cset.normalize_height(fl, 0.16) if fl else 1.0
    fl = fl or cset.flower_variants(misc_src, rng)
    sh = cset.try_ph_models(scn, resolver, "shrub", ["shrub_01", "shrub_02", "shrub_sorrel_01"], ["shrub", "bush"],
                            cache, sq["model"], misc_src)
    sh_scale = cset.normalize_height(sh, 0.45) if sh else 1.0
    sh = sh or cset.shrub_variants(misc_src, rng)
    fe = cset.try_ph_models(scn, resolver, "fern", ["fern_02"], ["fern"], cache, sq["model"], misc_src)
    fe_scale = cset.normalize_height(fe, 0.28) if fe else 1.0
    fe = fe or cset.fern_variants(misc_src, rng)
    rk = cset.try_ph_models(scn, resolver, "rocks", ["rock_moss_set_01", "rock_moss_set_02"], ["rock", "moss"],
                            cache, sq["model"], misc_src)
    rk_scale = cset.normalize_height(rk, 0.08) if rk else 1.0
    rk = rk or cset.moss_rock_variants(misc_src, rng)
    mc = cset.moss_variants(misc_src, rng)
    cols = dict(flowers=proto_col("_Flowers", fl), shrub=proto_col("_Shrubs", sh), fern=proto_col("_Ferns", fe),
                rocks=proto_col("_Rocks", rk), moss=proto_col("_Moss", [o for o in mc if "Moss" in o.name]),
                clover=proto_col("_Clover", [o for o in mc if "Clover" in o.name]))
    D = density
    sway_clocks = []
    for k, lawn in enumerate(lawns):
        sd = args.seed + 40 + 10 * k
        cset.scatter_v2(lawn, "Scatter_Grass", 600.0 * D, grass_src, attr="grass", scale=(gs * 0.75, gs * 1.25),
                        tilt=0.08, seed=sd)
        cset.scatter_v2(lawn, "Scatter_GrassEdge", 14.0 * D, edge_src, attr="grass_edge",
                        scale=(es * 0.8, es * 1.2), tilt=0.12, seed=sd + 1)
        cset.scatter_v2(lawn, "Scatter_LawnLeaves", 75.0 * D, leaf_src, attr="leaves", scale=(0.8, 1.2), tilt=0.18,
                        seed=sd + 2)
        cset.scatter_v2(lawn, "Scatter_Flowers", 30.0 * D, cols["flowers"], attr="flowers",
                        scale=(0.75 * fl_scale, 1.25 * fl_scale), tilt=0.15, seed=sd + 3, align=False)
        cset.scatter_v2(lawn, "Scatter_Moss", 900.0 * D, cols["moss"], attr="moss", scale=(0.7, 1.3), tilt=0.1,
                        seed=sd + 4)
        cset.scatter_v2(lawn, "Scatter_Clover", 120.0 * D, cols["clover"], attr="clover", scale=(0.8, 1.3),
                        tilt=0.2, seed=sd + 5)
        cset.scatter_v2(lawn, "Scatter_Shrubs", 3.0 * D, cols["shrub"], attr="shrub",
                        scale=(0.75 * sh_scale, 1.2 * sh_scale), tilt=0.05, seed=sd + 6, align=False)
        cset.scatter_v2(lawn, "Scatter_Ferns", 4.0 * D, cols["fern"], attr="fern",
                        scale=(0.8 * fe_scale, 1.2 * fe_scale), tilt=0.1, seed=sd + 7, align=False)
        cset.scatter_v2(lawn, "Scatter_Rocks", 1.5 * D, cols["rocks"], attr="rocks",
                        scale=(0.7 * rk_scale, 1.4 * rk_scale), tilt=0.3, seed=sd + 8)
        # near-camera grass band sways (own object -> only ~5k instances re-sync per frame)
        sw = bpy.data.objects.new(lawn.name + "_SwayBand", lawn.data)
        env_col.objects.link(sw)
        _, (ng, clock) = cset.scatter_v2(sw, "Scatter_GrassSway", 600.0 * 0.35 * D, grass_src, attr="sway",
                                         scale=(gs * 0.8, gs * 1.3), tilt=0.08, seed=sd + 9,
                                         sway=0.12, keep_base=False)
        sway_clocks.append((ng, clock))

    # ---- props --------------------------------------------------------------------------------
    brick = cset.brick_material(scn, resolver, tier["tex"], cache)
    soil = cset.noise_material("Planter_Soil", (0.035, 0.022, 0.013), (0.07, 0.045, 0.025), scale=40, roughness=0.95,
                               bump=0.5)
    _, soil_objs = cset.build_planter(prop_col, terrain, planter_corner, arm_a, arm_b, brick, soil)
    for k, so in enumerate(soil_objs):
        cset.scatter_v2(so, "Scatter_PlanterShrub", 5.0, cols["shrub"], attr="plant",
                        scale=(0.7 * sh_scale, 1.1 * sh_scale), tilt=0.05, seed=args.seed + 70 + k, align=False)
        cset.scatter_v2(so, "Scatter_PlanterFlower", 45.0, cols["flowers"], attr="plant",
                        scale=(0.8 * fl_scale, 1.3 * fl_scale), tilt=0.15, seed=args.seed + 75 + k, align=False)
    wood_mat = scn.pbr_world_box_material("Props_Wood", wood_tex, scale=0.8, tint=(1.35, 1.2, 1.05), bump=0.8,
                                          box=True)
    iron = cset.principled("Bench_Iron", (0.03, 0.032, 0.035), 0.45, metallic=0.85)
    cset.build_bench(prop_col, terrain, bench_loc, bench_yaw, wood_mat, iron, cset.straw_material())
    cset.build_crate(prop_col, terrain, crate_loc, crate_yaw, wood_mat, rng)
    bark, rings = cset.bark_material(scn, resolver, tier["tex"], cache)
    cset.build_log_pile(prop_col, terrain, logs_loc, logs_yaw, bark, rings, rng)
    cset.build_watering_can(prop_col, terrain, can_loc, can_yaw, cset.galvanized_material())

    # ---- light rig: gobo, volume, dust, puffs, strip light ------------------------------------
    gobo = cset.build_gobo(fx_col, args.seed)
    vol_obj, vol_density = None, None
    dust_vol = None
    if tier["volume"] != "off":
        vol_obj, vol_density = cset.build_volume_domain(fx_col, (0.1, 0.1, 1.95), (14.0, 12.0, 4.0))
        if tier["volume"] == "full":
            dust_vol = cset.build_dust_volume(fx_col, (pile_c[0], pile_c[1], 0.0), 0.8, tier["step_rate"])
    dust_mat = cset.dust_material()
    dust = {}
    for seg in tl.segs:
        if seg["tag"] not in ("", "a"):
            continue
        sid = seg["sid"]
        d0, d1, npts = DUST[sid]
        pts = []
        sub_segs = [g for g in tl.segs if g["sid"] == sid]
        for sg in sub_segs:
            for k in range(4):
                lf = sg["lf0"] + int(round(k * (sg["n"] - 1) / 3.0))
                loc, aim, lens, _, _ = cams_probe.at(sg, lf, tl.world(sid, lf), Vector((0, 0, 0.5)))
                fwd = (aim - loc).normalized()
                rot = fwd.to_track_quat("-Z", "Y").to_matrix()
                th = 18.0 / lens
                for dd in (d0, d1):
                    for sxv in (-1, 1):
                        for syv in (-1, 1):
                            v = rot @ Vector((sxv * th * 9 / 16 * dd, syv * th * dd, -dd))
                            pts.append(loc + v)
        lo = Vector((min(p.x for p in pts), min(p.y for p in pts), max(0.0, min(p.z for p in pts))))
        hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts) + 0.05))
        n = max(500, int(npts * tier["dust"]))
        ob, ng, clock = cset.build_dust_cloud(fx_col, f"AirDust_{sid[:3]}", lo, hi, n, args.seed + len(dust),
                                              (0.04, 0.015, 0.006), dust_mat)
        dust[sid] = (ob, ng, clock)
    pmat, pfade = cset.puff_material()
    puff = cset.build_puff(fx_col, "CrushPuff", 260, args.seed + 7, pmat)
    debris_src = cset.debris_variants(misc_src, leaf_mat, rng)
    strip_ld = bpy.data.lights.new("Product_StripLight", "AREA")
    strip_ld.shape = "RECTANGLE"
    strip_ld.size, strip_ld.size_y = 0.9, 0.035
    strip_ld.energy = 0.0
    strip_ld.color = (1.0, 0.97, 0.92)
    strip = bpy.data.objects.new("Product_StripLight", strip_ld)
    fx_col.objects.link(strip)
    strip.visible_camera = False
    strip.visible_diffuse = False

    # ---- hero leaf ----------------------------------------------------------------------------
    hero = cset.hero_leaf(env_col)
    hero.data.materials.append(cset.hero_leaf_material())
    bpy.context.view_layer.layer_collection.children[src_col.name].exclude = True

    # ---- hero anchor points ---------------------------------------------------------------------
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    lx, ly = HERO_HOOD_LOCAL
    o_w = pose_point(_pose(START), (lx, ly, 1.2))
    hit, loc_hit, nrm, _, hobj, _ = bpy.context.scene.ray_cast(dg, o_w, Vector((0, 0, -1)))
    sp = _pose(START)
    if hit and hobj is not None and hobj in descendants(green):
        z_l = loc_hit.z + 0.0025
        n_l = Matrix.Rotation(-sp[2], 3, "Z") @ nrm
    else:
        z_l, n_l = rbox.get("hood", (Vector(), Vector((0, 0, 0.49))))[1].z, Vector((0, 0, 1))
        print("  [Hero] hood ray-cast missed -> bbox height", flush=True)
    q_local = n_l.to_track_quat("Z", "X") @ Quaternion((0, 0, 1), 0.4)
    land_pile = Vector((pile_c[0] + 0.06, pile_c[1] - 0.08, 0.0))
    env_probe = LeafEnvV2(world, red_hinge, terrain, pile_c, [((heap_c.x, heap_c.y), heap_r, heap_h)], [])
    land_pile.z = env_probe.ground_z(land_pile.x, land_pile.y) + 0.008
    heap_top = Vector((heap_c.x, heap_c.y, env_probe.ground_z(heap_c.x, heap_c.y) + 0.01))
    water_pt = Vector((pud_b.x + 0.04, pud_b.y + 0.02, -0.006 + 0.0015))
    s05_focal = cams_probe.c5 + (cams_probe.q5 - cams_probe.c5) * 0.86 + Vector((0, 0, 0.14))

    ctx = dict(world_obj=hw, comp=comp, green=green, red=red, red_hinge=red_hinge, red_bed=red_bed, wheels=wheels,
               lamps_g=lamp_roles(lamps_g, "GREEN"), lamps_r=lamp_roles(lamps_r, "RED"),
               has_lightbar=any(r == "headlight_lightbar" for *_, r in lamp_roles(lamps_g, "GREEN")),
               lamp_lights_g=lamps_g["lights"], lamp_lights_r=lamps_r["lights"], role_bbox=rbox, leaf_objs=leaf_objs,
               debris_src=debris_src, pile=pile, pile_c=pile_c, heap=heap, heap_c=heap_c, heap_r=heap_r,
               heap_h=heap_h, terrain=terrain, puddles=puddles, water=water_objs, fence=fence, gobo=gobo,
               vol_obj=vol_obj, vol_density=vol_density, dust_vol=dust_vol, dust=dust, puff=puff, puff_fade=pfade,
               strip=strip, hero=hero, env_col=env_col, fx_col=fx_col, res=res, samples=samples,
               sway_clocks=sway_clocks, football=bpy.data.objects.get("Football_ROOT"), codes=codes,
               hero_hood_point=dict(local=(lx, ly, z_l), q_local=q_local), hero_pile_point=land_pile,
               hero_heap_point=heap_top, hero_water_point=water_pt, s05_focal_point=s05_focal,
               cam_S03=cams_probe.c3, stones=stone_xy, density=density, hdri_res=hres, grass_res=gres)
    print(f"[Scene] built in {time.time() - t_build:.0f}s  (scene module {SCENE_MODULE}, density x{density:.2f}, "
          f"HDRI {hres}, ground {gres}, puddles A=({pud_a.x:.2f},{pud_a.y:.2f}) B=({pud_b.x:.2f},{pud_b.y:.2f}))",
          flush=True)
    return ctx


# ================================================================================================
# 动态落叶 / 碎叶 / 碾压
# ================================================================================================
def keepout_fns():
    fs = [scn.footprint_exclusion(RED_SET, margin=0.25, soft=0.01)]
    for cfg in (MEET, PARK):
        fs.append(scn.footprint_exclusion(cfg, margin=0.25, soft=0.01))
    return fs


def build_dynamic(ctx, world, tl, tier, seed, density):
    env = LeafEnvV2(world, ctx["red_hinge"], ctx["terrain"], ctx["pile_c"],
                    [((ctx["heap_c"].x, ctx["heap_c"].y), ctx["heap_r"], ctx["heap_h"])], keepout_fns())
    rng = random.Random(seed + 500)
    out = dict(env=env, dump=[], drift=[], crush=[], debris=[])

    def make(tag, spec, src=None):
        src = src or rng.choice(ctx["leaf_objs"])
        o = bpy.data.objects.new(f"Leaf_Dyn_{tag}_{len(out['dump']) + len(out['drift']):04d}", src.data)
        ctx["env_col"].objects.link(o)
        o.scale = (spec["scale"],) * 3
        return o

    # ---- S04/S05 倾倒：同一次物理过程，两机位各看一遍 -----------------------------------------------
    n_dump = tier["dump"]
    t_sim0, t_sim1 = 13.55, 21.2
    t0 = time.time()
    specs = []
    for _ in range(n_dump):
        sp = v1._common_spec(rng, "heap", fast=True)
        sp["x"], sp["y"] = rng.uniform(-1.61, -1.24), rng.uniform(-0.13, 0.13)
        frac = (sp["x"] + 1.61) / 0.37
        theta = clamp(11.0 + 15.0 * frac + rng.uniform(-2.5, 2.5), 8.0, DUMP_MAX_DEG - 0.8)
        delay = rng.uniform(0.0, 0.2) + min(rng.expovariate(1.0 / 0.45), 1.3)
        sp["t_release"] = min(world.tilt_cross_time(theta) + delay, DUMP_DOWN[0] - 1.5)
        specs.append(sp)
    world.set_releases([s["t_release"] for s in specs])
    landed = 0
    for sp in specs:
        tr = simulate_leaf_v2(sp, env, t_sim0, t_sim1)
        landed += int(tr.t_land is not None)
        out["dump"].append(dict(obj=make("Dump", sp), track=tr, shots=("S04", "S05"), spec=sp))
    print(f"[Leaves] dump: {n_dump} leaves simulated in {time.time() - t0:.0f}s, {landed} landed by "
          f"{t_sim1:.1f}s", flush=True)

    # ---- 飘叶：每镜一组，只在本镜显示 -----------------------------------------------------------------
    n_drift = tier["drift"]
    share = {"S01": 0.03, "S02": 0.22, "S03": 0.15, "S04": 0.22, "S07": 0.38}
    cams = ctx["cams"]
    for key, frac in share.items():
        k = max(2, int(round(n_drift * frac)))
        sid = next(i for i in SHOT_IDS if i.startswith(key))
        segs = [g for g in tl.segs if g["sid"] == sid]
        seg = segs[0]
        lf_mid = seg["lf0"] + seg["n"] // 2
        tw0 = tl.world(sid, 1)
        tw1 = tl.world("S05_golden_rain_slowmo", 90) if key == "S04" else tl.world(sid, SHOT[sid]["n"])
        loc, aim, lens, _, _ = cams.at(seg, lf_mid, tl.world(sid, lf_mid), Vector((0, 0, 0.5)))
        fwd = (aim - loc).normalized()
        span = {"S01": (0.25, 0.7), "S02": (0.6, 3.0), "S03": (0.4, 2.6), "S04": (0.5, 2.5), "S07": (1.0, 5.5)}[key]
        made = 0
        for _ in range(k):
            for _attempt in range(10):
                sp = v1._common_spec(rng, "drift", fast=False)
                d = rng.uniform(*span)
                side = Vector((-fwd.y, fwd.x, 0.0)).normalized() * rng.uniform(-0.6, 0.6) * d * 0.5
                base = loc + fwd * d + side
                fall_t = tw1 - tw0 + 1.5
                sp["pos"] = (base.x - 0.15 * fall_t, base.y - 0.05 * fall_t,
                             max(0.3, base.z + rng.uniform(0.3, 1.0) + 0.25 * fall_t))
                sp["vel"] = tuple(world.wind(tw0 - 1.5))
                sp["q0"] = Euler((rng.uniform(0, 6.28), rng.uniform(0, 6.28), rng.uniform(0, 6.28))).to_quaternion()
                if key == "S01":
                    sp["scale"] *= 0.9
                tr = simulate_leaf_v2(sp, env, tw0 - 1.5, tw1 + 0.2)
                if not env.keepout(tr.pos[-1]) and all(not env.keepout(p) or p.z > 1.2 for p in tr.pos[::12]):
                    shots = ("S04", "S05") if key == "S04" else (key,)
                    out["drift"].append(dict(obj=make("Drift", sp), track=tr, shots=shots, spec=sp))
                    made += 1
                    break
        print(f"[Leaves] drift {key}: {made} wind-blown leaves", flush=True)

    # ---- S01 / S02 车轮碾叶 -------------------------------------------------------------------------
    fr = next((w for w in ctx["wheels"] if w["name"] == "FR"), ctx["wheels"][0])
    fl = next((w for w in ctx["wheels"] if w["name"] == "FL"), ctx["wheels"][-1])
    sp0 = _pose(START)
    crush_pts = [(fr, pose_point(sp0, (fr["lx"] + 0.07, fr["ly"], 0.0)), "S01"),
                 (fr, pose_point(sp0, (fr["lx"] + 0.15, fr["ly"] + 0.02, 0.0)), "S01")]
    s_lo, s_hi = 0.55, world.routeA.length - 0.6
    for k in range(10):
        s = s_lo + (s_hi - s_lo) * (k + 0.5) / 10.0
        w = fr if k % 2 else fl
        crush_pts.append((w, pose_point(world.routeA.pose(s), (w["lx"], w["ly"], 0.0)), "S02"))
    for i, (w, p, key) in enumerate(crush_pts):
        t_c = None
        for j in range(int(26 * 240)):
            t = j / 240.0
            c = pose_point(world.green_pose_w(t), (w["lx"], w["ly"], 0.0))
            x, y, yaw = world.green_pose_w(t)
            fwd = Vector((math.cos(yaw), math.sin(yaw), 0.0))
            if t > T_GO - 0.1 and (p - c).dot(fwd) <= 0.0 and (p - c).length < 0.12:
                t_c = t
                break
        if t_c is None:
            continue
        src = ctx["leaf_objs"][i % len(ctx["leaf_objs"])]
        o = bpy.data.objects.new(f"Leaf_Crush_{i:02d}", src.data)
        ctx["env_col"].objects.link(o)
        z = ctx["terrain"].z(p.x, p.y) + 0.004
        o.location = (p.x, p.y, z)
        o.rotation_euler = (0.05, -0.04, rng.uniform(0, 6.28))
        o.scale = (1.15, 1.15, 1.15)
        speed = world.speed_A(t_c)
        out["crush"].append(dict(obj=o, t=t_c, pos=Vector((p.x, p.y, z)), speed=speed, key=key))
    for c in out["crush"]:
        if c["key"] != "S01":
            continue
        for k in range(8):
            src = rng.choice(ctx["debris_src"])
            o = bpy.data.objects.new(f"Leaf_Debris_{len(out['debris']):02d}", src.data)
            ctx["env_col"].objects.link(o)
            ang = rng.uniform(0, 2 * math.pi)
            v = Vector((math.cos(ang) * rng.uniform(0.2, 0.55), math.sin(ang) * rng.uniform(0.2, 0.55),
                        rng.uniform(0.6, 1.2)))
            out["debris"].append(dict(obj=o, t0=c["t"], p0=c["pos"].copy(), v0=v, axis=v1._rand_axis(rng),
                                      rate=rng.uniform(8, 20)))
    first = ", ".join("%.2fs" % c["t"] for c in out["crush"][:3])
    print(f"[Leaves] crush: {len(out['crush'])} leaves under the wheels ({first} ...), "
          f"{len(out['debris'])} debris", flush=True)
    return out


def debris_pose(d, t, ground_z):
    """Ballistic fragment with light drag; freezes where it lands."""
    tau = t - d["t0"]
    if tau <= 0:
        return d["p0"].copy(), Quaternion(), True
    if "t_land" not in d:
        gz = ground_z + 0.002
        tl_ = 0.02
        while tl_ < 3.0:
            z = d["p0"].z + d["v0"].z * tl_ - 4.9 * tl_ * tl_ - d["v0"].z * 0.35 * tl_ * tl_
            if z <= gz:
                break
            tl_ += 1.0 / 480.0
        d["t_land"], d["gz"] = tl_, gz
    tau = min(tau, d["t_land"])
    p = d["p0"] + d["v0"] * tau + Vector((0, 0, -4.9 * tau * tau)) - d["v0"] * (0.35 * tau * tau)
    p.z = max(p.z, d["gz"])
    return p, Quaternion(d["axis"], d["rate"] * tau), False


# ================================================================================================
# 相机 + 全部动画烘焙
# ================================================================================================
def make_cameras(tl, hero):
    scene = bpy.context.scene
    cams = {}
    for seg in tl.segs:
        name = f"CAM_{seg['sid']}" + (f"_{seg['tag']}" if seg["tag"] else "")
        cd = bpy.data.cameras.new(name)
        cd.sensor_fit, cd.sensor_width = "AUTO", 36.0
        cd.clip_start, cd.clip_end = 0.01, 400.0
        cd.dof.use_dof = True
        cd.dof.aperture_blades = 7
        if seg["key"] == "S05":
            cd.dof.focus_object = hero
        co = bpy.data.objects.new(name, cd)
        scene.collection.objects.link(co)
        mk = scene.timeline_markers.new(name[4:], frame=seg["base"] - PRE_ROLL)
        mk.camera = co
        cams[seg["key"]] = co
    scene.camera = cams[tl.segs[0]["key"]]
    return cams


def bake_all(ctx, world, tl, cams, camfn, dyn, hero_leaf, args):
    bk = v1.Baker()
    scene = bpy.context.scene
    hw = ctx["world_obj"]
    wtree = scene.world.node_tree
    map_sock = hw.mapping.inputs["Rotation"]
    map_path = map_sock.path_from_id("default_value")
    sun_obj, sun_ld = hw.sun, hw.sun.data
    green, hinge, bed = ctx["green"], ctx["red_hinge"], ctx["red_bed"]
    comp = ctx["comp"]
    nt_comp = scene.node_tree
    mist_path = comp["mist"].inputs[1].path_from_id("default_value")
    streak_path = comp["streaks"].path_from_id("mix")
    hero = ctx["hero"]
    terrain = ctx["terrain"]
    has_lb = ctx["has_lightbar"]
    vol_on = ctx["vol_obj"] is not None
    dust_vol = ctx["dust_vol"]
    gobo = ctx["gobo"]
    gobo_mat = gobo.active_material or gobo.data.materials[0]
    gobo_cut = next((n for n in gobo_mat.node_tree.nodes if n.type == "MATH" and n.operation == "GREATER_THAN"), None)
    strip = ctx["strip"]
    wob, w_handles = ctx["water"]["B"]
    ripple_path = None
    if w_handles:
        wmat = wob.data.materials[0]
        age_node = w_handles["age"]
        ripple_path = age_node.outputs[0].path_from_id("default_value")
        c_local = Matrix.Rotation(-wob.rotation_euler.z, 3, "Z") @ (ctx["hero_water_point"] - wob.location)
        w_handles["center"].inputs[0].default_value = c_local.x
        w_handles["center"].inputs[1].default_value = c_local.y
    hidden_tracks = []

    for seg in tl.segs:
        sid = seg["sid"]
        lk = LOOK[sid]
        lfs = Timeline.local_range(seg)
        gs = [Timeline.g(seg, lf) for lf in lfs]
        tws = [Timeline.world(sid, lf) for lf in lfs]
        g0 = gs[0]
        # ---- per-shot light, atmosphere, comp ---------------------------------------------------
        az, el = camfn.sun(sid)
        hw.set_sun_azimuth(az)
        a, e = math.radians(az), math.radians(el)
        to_sun = Vector((math.cos(a) * math.cos(e), math.sin(a) * math.cos(e), math.sin(e)))
        sun_obj.rotation_euler = (-to_sun).to_track_quat("-Z", "Y").to_euler()
        bk.add(wtree, map_path, 2, g0, map_sock.default_value[2], "CONSTANT")
        bk.add_vec(sun_obj, "rotation_euler", g0, tuple(sun_obj.rotation_euler), "CONSTANT")
        bk.add_vec(sun_ld, "color", g0, lk["rgb"], "CONSTANT")
        bk.add(sun_ld, "energy", 0, g0, lk["energy"], "CONSTANT")
        bk.add(nt_comp, mist_path, 0, g0, 0.10 if vol_on else 0.30, "CONSTANT")
        bk.add(nt_comp, streak_path, 0, g0, -0.95 if lk["streaks"] else -1.0, "CONSTANT")
        if vol_on:
            bk.add(ctx["vol_density"].node.id_data, ctx["vol_density"].path_from_id("default_value"), 0, g0,
                   lk["vol"], "CONSTANT")
        for fo in ctx["fence"]:
            bk.add(fo, "visible_shadow", 0, g0, 1.0 if lk.get("fence_shadow", True) else 0.0, "CONSTANT")
        bk.add(gobo, "hide_render", 0, g0, 0.0 if lk["gobo"] else 1.0, "CONSTANT")
        if gobo_cut is not None:                     # per-shot canopy openness (material default 0.62)
            bk.add(gobo_mat.node_tree, gobo_cut.inputs[1].path_from_id("default_value"), 0, g0,
                   lk.get("gobo_cut", 0.62), "CONSTANT")
        if lk["gobo"]:
            tgt = camfn.gobo_target(sid)
            for g, tw in zip(gs, tws):
                sway = math.radians(1.5) * math.sin(2 * math.pi * 0.2 * tw)
                p = tgt + to_sun * 3.4 + Vector((0.03 * math.sin(2 * math.pi * 0.2 * tw + 1.0), 0.0, 0.0))
                q = to_sun.to_track_quat("Z", "Y") @ Quaternion((0, 0, 1), sway)
                bk.add_vec(gobo, "location", g, tuple(p))
                bk.add_vec(gobo, "rotation_euler", g, tuple(q.to_euler("XYZ")))
        if dust_vol is not None:
            ob, h = dust_vol
            bk.add(ob, "hide_render", 0, g0, 0.0 if seg["key"] in ("S04", "S05") else 1.0, "CONSTANT")
        for dsid, (dob, dng, dclock) in ctx["dust"].items():
            bk.add(dob, "hide_render", 0, g0, 0.0 if dsid == sid else 1.0, "CONSTANT")
        if seg["key"] in ("S01",):
            bk.add(ctx["puff"], "hide_render", 0, g0, 0.0, "CONSTANT")
        else:
            bk.add(ctx["puff"], "hide_render", 0, g0, 1.0, "CONSTANT")
        bk.add(strip.data, "energy", 0, g0, 0.0, "CONSTANT")

        prev = None
        for g, tw, lf in zip(gs, tws, lfs):
            t_loc = Timeline.t_local(lf)
            ev = lk["ev"] + args.exposure
            if sid == "S01_macro_awaken":
                ev += -6.0 * (1.0 - smoother(t_loc / 0.5)) + lk["ev_wheel"] * smoother((t_loc - 2.75) / 1.0)
            bk.add(scene, "view_settings.exposure", 0, g, ev)
            # green pose + pitch nod + wheels
            x, y, yaw = world.green_pose(seg, tw)
            th = world.pitch(tw) if not sid.startswith("S06") else 0.0
            dz = -0.85 * math.sin(th)
            bk.add_vec(green, "location", g, (x, y, dz))
            bk.add_vec(green, "rotation_euler", g, (0.0, th, yaw))
            for wd, a_ in zip(ctx["wheels"], world.wheel_angles(seg, tw, lf)):
                bk.add(wd["obj"], "rotation_euler", 1, g, a_)
            for tree, sock, on, role in ctx["lamps_g"]:
                bk.add(tree, sock.path_from_id("default_value"), 0, g, on * world.lamp_level(role, tw, has_lb))
            for ld, on in ctx["lamp_lights_g"]:
                bk.add(ld, "energy", 0, g, on * world.lamp_level("spot", tw, has_lb))
            rl = world.red_lamp_level(tw)
            for tree, sock, on, role in ctx["lamps_r"]:
                bk.add(tree, sock.path_from_id("default_value"), 0, g, on * 0.8 * rl)
            for ld, on in ctx["lamp_lights_r"]:
                bk.add(ld, "energy", 0, g, on * 0.7 * rl)
            # red dump + bed slump
            bk.add(hinge, "rotation_euler", 1, g, math.radians(-world.dump_deg(tw)))
            beta, sink = world.bed_state(tw)
            mtx = v1.slump_matrix(beta, sink)
            bk.add_vec(bed, "location", g, tuple(mtx.translation))
            bk.add(bed, "rotation_euler", 1, g, math.radians(beta))
            # hero leaf
            hp, hq = hero_leaf.pose(tw)
            bk.add_vec(hero, "location", g, tuple(hp))
            he = hq.to_euler("XYZ", ctx["_hero_prev"]) if ctx.get("_hero_prev") else hq.to_euler("XYZ")
            ctx["_hero_prev"] = he
            bk.add_vec(hero, "rotation_euler", g, tuple(he))
            # camera
            loc, aim, lens, fstop, focus = camfn.at(seg, lf, tw, hp)
            cam = cams[seg["key"]]
            q = (aim - loc).to_track_quat("-Z", "Y")
            e = q.to_euler("XYZ", prev) if prev is not None else q.to_euler("XYZ")
            prev = e
            bk.add_vec(cam, "location", g, tuple(loc))
            bk.add_vec(cam, "rotation_euler", g, tuple(e))
            bk.add(cam.data, "lens", 0, g, lens)
            bk.add(cam.data, "dof.aperture_fstop", 0, g, fstop)
            if focus is not None:
                bk.add(cam.data, "dof.focus_distance", 0, g, max(0.02, (focus - loc).length))
            # clocks: dust / sway / ripple / dump dust
            clock = world.dust_clock(tw)
            if sid in ctx["dust"]:
                bk.add(ctx["dust"][sid][1], ctx["dust"][sid][2].outputs[0].path_from_id("default_value"), 0, g,
                       clock)
            for ng, ck in ctx["sway_clocks"]:
                bk.add(ng, ck.outputs[0].path_from_id("default_value"), 0, g, tw * 0.9)
            if ripple_path:
                bk.add(wmat.node_tree, ripple_path, 0, g, tw - HERO_BLOW[1])
            if dust_vol is not None and seg["key"] in ("S04", "S05"):
                ob, h = dust_vol
                fl_now = world.dump_flow(tw)
                amt = 9.0 * smoother((tw - 14.55) / 0.5) * (1.0 - smoother((tw - 15.9) / 1.4)) * min(1.0, fl_now * 3)
                bk.add(h["amount"].id_data, h["amount"].outputs[0].path_from_id("default_value"), 0, g, amt)
                bk.add(h["w"].node.id_data, h["w"].path_from_id("default_value"), 0, g, tw * 0.6)
            # S06a product strip light glides opposite to the slider
            if seg["key"] == "S06a":
                pk = _pose(PARK)
                lo, hi = ctx["role_bbox"]["hood"]
                xc = 0.5 * (lo.x + hi.x)
                u = smoother((lf - seg["lf0"]) / float(seg["n"]))
                sl = pose_point(pk, (lerp(xc - 0.25, xc + 0.25, u), hi.y + 0.38, hi.z + 0.42))
                tgt = pose_point(pk, (xc, hi.y * 0.7, hi.z - 0.03))
                bk.add_vec(strip, "location", g, tuple(sl))
                bk.add_vec(strip, "rotation_euler", g, tuple((tgt - sl).to_track_quat("-Z", "Y").to_euler()))
                bk.add(strip.data, "energy", 0, g, 60.0)
            # S01 crush puff
            c0 = next((c for c in dyn["crush"] if c["key"] == "S01"), None) if seg["key"] == "S01" else None
            if c0 is not None:
                age = tw - c0["t"]
                s_ = 0.01 + 0.11 * smoother(age / 0.6) if age > 0 else 0.001
                bk.add_vec(ctx["puff"], "location", g, tuple(c0["pos"] + Vector((0, 0, 0.01 + 0.03 * max(age, 0)))))
                bk.add_vec(ctx["puff"], "scale", g, (s_, s_, s_ * 0.8))
                fade = 1.0 - (0.85 * smoother(age / 0.12) * (1.0 - smoother((age - 0.4) / 0.9)) if age > 0 else 0.0)
                bk.add(ctx["puff_fade"].node.id_data, ctx["puff_fade"].path_from_id("default_value"), 0, g, fade)
        ctx["_hero_prev"] = None

    # ---- dynamic leaves: keyed only where they matter ------------------------------------------------
    def seg_frames(keys):
        out = []
        for seg in tl.segs:
            if seg["key"] in keys:
                for lf in Timeline.local_range(seg):
                    out.append((Timeline.g(seg, lf), Timeline.world(seg["sid"], lf)))
        return out
    dump_frames = seg_frames(("S04", "S05"))
    s06_first = next(g for g in tl.segs if g["key"] == "S06a")
    s07 = next(g for g in tl.segs if g["key"] == "S07")
    tail = [(s06_first["base"] - PRE_ROLL, 17.0), (s07["base"] - PRE_ROLL, 21.0)]
    for d in dyn["dump"]:
        o, tr = d["obj"], d["track"]
        prev = None
        for g, tw in dump_frames + tail:
            p, q = tr.at(tw)
            e = q.to_euler("XYZ", prev) if prev is not None else q.to_euler("XYZ")
            prev = e
            bk.add_vec(o, "location", g, tuple(p))
            bk.add_vec(o, "rotation_euler", g, tuple(e))
    for d in dyn["drift"]:
        o, tr = d["obj"], d["track"]
        frames = seg_frames(d["shots"])
        prev = None
        for g, tw in frames:
            p, q = tr.at(tw)
            e = q.to_euler("XYZ", prev) if prev is not None else q.to_euler("XYZ")
            prev = e
            bk.add_vec(o, "location", g, tuple(p))
            bk.add_vec(o, "rotation_euler", g, tuple(e))
        bk.add(o, "hide_render", 0, 1, 1.0, "CONSTANT")
        for seg in tl.segs:
            vis = seg["key"] in d["shots"]
            bk.add(o, "hide_render", 0, seg["base"] - PRE_ROLL, 0.0 if vis else 1.0, "CONSTANT")
    # crush flatten (two keys at the contact time, in every shot whose window contains it)
    for c in dyn["crush"]:
        o = c["obj"]
        hits = tl.shots_at_world(c["t"])
        for sid, lfc in hits:
            seg = tl.seg_of(sid, int(lfc))
            gc = seg["base"] + (lfc - seg["lf0"])
            bk.add_vec(o, "scale", gc - 0.6, (1.15, 1.15, 1.15))
            bk.add_vec(o, "scale", gc + 0.9, (1.32, 1.24, 0.22))
        if not hits:
            first_after = next((g for g in tl.segs if tl.world(g["sid"], g["lf0"]) > c["t"]), tl.segs[-1])
            bk.add_vec(o, "scale", first_after["base"] - PRE_ROLL - 1, (1.15, 1.15, 1.15))
            bk.add_vec(o, "scale", first_after["base"] - PRE_ROLL, (1.32, 1.24, 0.22))
    for d in dyn["debris"]:
        o = d["obj"]
        gz = terrain.z(d["p0"].x, d["p0"].y)
        prev = None
        for g, tw in seg_frames(("S01",)):
            p, q, hidden = debris_pose(d, tw, gz)
            e = q.to_euler("XYZ", prev) if prev is not None else q.to_euler("XYZ")
            prev = e
            bk.add_vec(o, "location", g, tuple(p))
            bk.add_vec(o, "rotation_euler", g, tuple(e))
            bk.add(o, "hide_render", 0, g, 1.0 if hidden else 0.0, "CONSTANT")
        s02 = next(g for g in tl.segs if g["key"] == "S02")
        bk.add(o, "hide_render", 0, s02["base"] - PRE_ROLL, 1.0, "CONSTANT")
    bk.flush()
    scene.frame_start, scene.frame_end = 1, tl.last
    hw.set_sun_azimuth(camfn.sun(SHOT_IDS[0])[0])


# ================================================================================================
# 构图校验（被摄对象包围盒投影 + 9:16 平台安全区）
# ================================================================================================
def framing_report(ctx, tl, cams, shots):
    from bpy_extras.object_utils import world_to_camera_view
    scene = bpy.context.scene
    subjects = {"green": meshes_of(ctx["green"]), "red": meshes_of(ctx["red"]), "pile": [ctx["pile"]],
                "hero": [ctx["hero"]], "puddle_b": [ctx["water"]["B"][0]]}
    all_ok = True
    for sid in shots:
        for key, (expect, window) in FRAMING_EXPECT.get(sid, {}).items():
            n = SHOT[sid]["n"]
            fr = sorted({1, n} | set(range(1, n + 1, max(1, n // 8))))
            if window:
                fr = [f for f in fr if window[0] <= Timeline.t_local(f) <= window[1]] or fr
            bad, worst = [], None
            for f in fr:
                seg = tl.seg_of(sid, f)
                scene.frame_set(Timeline.g(seg, f))
                cam = cams[seg["key"]]
                scene.camera = cam
                x0 = y0 = 1e9
                x1 = y1 = -1e9
                behind = False
                for o in subjects[key]:
                    mw = o.matrix_world
                    for c in o.bound_box:
                        v = world_to_camera_view(scene, cam, mw @ Vector(c))
                        if v.z <= 0.0:
                            behind = True
                            continue
                        x0, x1, y0, y1 = min(x0, v.x), max(x1, v.x), min(y0, v.y), max(y1, v.y)
                if expect == "inside":
                    ok = not behind and x0 >= -0.002 and x1 <= 1.002 and y0 >= -0.002 and y1 <= 1.002
                    m = min(x0, 1.0 - x1, y0, 1.0 - y1)
                else:
                    ok = not behind and x1 > 0 and x0 < 1 and y1 > 0 and y0 < 1
                    m = min(x1, 1 - x0, y1, 1 - y0)
                worst = m if worst is None else min(worst, m)
                if not ok:
                    bad.append(f)
            all_ok &= not bad
            print(f"[Framing] {'OK  ' if not bad else 'WARN'} {sid:<26} {key:<9} expect {expect:<7} worst margin "
                  f"{worst:+.3f}" + (f"  off at frames {bad}" if bad else ""), flush=True)
    # 9:16 safe zone on the end card (top 14 % / bottom 20 % / right 12 % free of key product)
    if "S07_sunset_crane_finale" in shots:
        sid = "S07_sunset_crane_finale"
        seg = tl.seg_of(sid, 120)
        scene.frame_set(Timeline.g(seg, 120))
        cam = cams[seg["key"]]
        scene.camera = cam
        for key in ("green", "red"):
            pts = [world_to_camera_view(scene, cam, o.matrix_world @ Vector(c)) for o in subjects[key]
                   for c in o.bound_box]
            pts = [p for p in pts if p.z > 0]
            if not pts:
                continue
            x1, y0, y1 = max(p.x for p in pts), min(p.y for p in pts), max(p.y for p in pts)
            viol = []
            if y1 > 1 - SAFE_ZONE["top"]:
                viol.append(f"top {y1:.2f}")
            if y0 < SAFE_ZONE["bottom"]:
                viol.append(f"bottom {y0:.2f}")
            if x1 > 1 - SAFE_ZONE["right"]:
                viol.append(f"right {x1:.2f}")
            all_ok &= not viol
            print(f"[SafeZone] {'OK  ' if not viol else 'WARN'} S07 end card {key:<5} "
                  + (", ".join(viol) if viol else "clear of top 14% / bottom 20% / right 12%"), flush=True)
    print(f"[Framing] {'all checks passed' if all_ok else 'see WARN lines (bbox-based, conservative)'}", flush=True)


# ================================================================================================
# 帧级拟音提示表
# ================================================================================================
def export_sfx_cues(ctx, world, tl, cams, camfn, dyn, hero_leaf, path):
    """Analytic cameras (same functions that were baked) -> no frame_set per frame, runs in seconds."""
    res = ctx["res"]
    aspect = res[0] / float(res[1])
    n_film = tl.total_film
    cont = {k: [0.0] * n_film for k in ("wind", "rustle", "landings", "motor_rpm", "motor_load", "motor_pan",
                                         "motor_dist", "grass_press", "dump_speed", "dump_flow_rate", "pile_hits",
                                         "pour_pan", "pour_dist", "slowmo", "world_t")}
    shot_of = []
    frames = []
    for s in SHOTS:
        for lf in range(1, s["n"] + 1):
            frames.append((s["id"], lf))
    dump_tracks = [d["track"] for d in dyn["dump"]]
    drift_by_shot = {}
    for d in dyn["drift"]:
        for k in d["shots"]:
            drift_by_shot.setdefault(k, []).append(d["track"])
    pour = world_of(RED_SET, (-1.86, 0.0, 0.3))

    def cam_state(seg, lf):
        tw_ = Timeline.world(seg["sid"], lf)
        loc, aim, lens, _, _ = camfn.at(seg, lf, tw_, hero_leaf.pose(tw_)[0])
        return loc, (aim - loc).to_track_quat("-Z", "Y").to_matrix(), lens

    def project(cs, p):
        loc, rot, lens = cs
        d = rot.transposed() @ (Vector(p) - loc)
        hh = 18.0 / lens if aspect < 1.0 else 18.0 / lens / aspect
        hw_ = hh * aspect
        z = -d.z
        if z <= 1e-6:
            return (-1.0 if d.x < 0 else 1.0), (Vector(p) - loc).length, False
        x = 0.5 + 0.5 * d.x / (z * hw_)
        y = 0.5 + 0.5 * d.y / (z * hh)
        return clamp(2.0 * x - 1.0, -1.0, 1.0), (Vector(p) - loc).length, (0 <= x <= 1 and 0 <= y <= 1)
    prev_tw = {}
    for i, (sid, lf) in enumerate(frames):
        seg = tl.seg_of(sid, lf)
        cam = cam_state(seg, lf)
        tw = Timeline.world(sid, lf)
        dtw = tw - prev_tw.get(sid, tw - SHOT[sid]["speed"] / FPS)
        prev_tw[sid] = tw
        shot_of.append(sid)
        cont["world_t"][i] = round(tw, 4)
        cont["slowmo"][i] = SHOT[sid]["speed"] if not (SHOT[sid].get("freeze_from") and
                                                        lf > SHOT[sid]["freeze_from"]) else SHOT[sid]["freeze_rate"]
        cont["wind"][i] = round(world.gust(tw), 4)
        if sid.startswith("S06"):
            om = math.radians(15.0) / (15 / FPS) if seg["tag"] == "b" else 0.0
        else:
            om = world.wheel_omega(tw)
        cont["motor_rpm"][i] = round(abs(om) * 60.0 / (2 * math.pi), 2)
        cont["motor_load"][i] = round(abs(world.wheel_omega(tw + 0.05) - world.wheel_omega(tw - 0.05)) / 0.1, 3) \
            if not sid.startswith("S06") else 0.0
        gp = pose_point(world.green_pose(seg, tw), (-0.4, 0.0, 0.2))
        pan, dist, _ = project(cam, gp)
        cont["motor_pan"][i], cont["motor_dist"][i] = round(pan, 3), round(dist, 3)
        sp_ = world.speed_A(tw) if tw < T_B0 else (0.0 if tw > T_B1 else world.routeB.length / (T_B1 - T_B0))
        cont["grass_press"][i] = round(sp_ if not sid.startswith("S06") else 0.0, 3)
        cont["dump_speed"][i] = round(abs(world.dump_omega(tw)), 3)
        cont["dump_flow_rate"][i] = round(max(0.0, (world.dump_flow(tw + 0.02) - world.dump_flow(tw - 0.02)) / 0.04),
                                          4)
        tracks = dump_tracks + drift_by_shot.get(sid[:3], [])
        cont["rustle"][i] = sum(1 for tr in tracks if tr.flying(tw))
        lands = sum(1 for tr in dump_tracks if tr.t_land is not None and tw - dtw < tr.t_land <= tw)
        cont["landings"][i] = sum(1 for tr in tracks if tr.t_land is not None and tw - dtw < tr.t_land <= tw)
        cont["pile_hits"][i] = lands
        pan, dist, _ = project(cam, pour)
        cont["pour_pan"][i], cont["pour_dist"][i] = round(pan, 3), round(dist, 3)

    events = []

    def emit(kind, tw, pos, intensity=1.0, **extra):
        for sid, lfc in tl.shots_at_world(tw):
            f = int(round(lfc))
            if not 1 <= f <= SHOT[sid]["n"]:
                continue
            seg = tl.seg_of(sid, f)
            cam = cam_state(seg, f)
            p = pos(tw) if callable(pos) else pos
            pan, dist, vis = project(cam, p)
            fi = tl.film_index(sid, 1) - 1 + lfc
            events.append(dict(type=kind, film_frame=round(fi, 3), t=round((fi - 1) / FPS, 4), world_t=round(tw, 4),
                               shot=sid, intensity=round(intensity, 3), pan=round(pan, 3), dist=round(dist, 3),
                               on_screen=bool(vis), slowmo=SHOT[sid]["speed"], **extra))
    lamp = pose_point(_pose(START), (0.0, -0.08, 0.35))
    for k, t_ in enumerate(LAMP_STAGES):
        emit("headlight_click", t_, lamp, 0.7 + 0.15 * k, stage=k + 1)
    for t_ in BLINKS:
        emit("headlight_ding", t_, lambda t: pose_point(world.green_pose_w(t), (0.0, 0.0, 0.35)), 0.8)
    emit("motor_relay", T_GO, lambda t: pose_point(world.green_pose_w(t), (-0.4, 0.0, 0.2)), 1.0)
    emit("motor_stop", T_STOP, lambda t: pose_point(world.green_pose_w(t), (-0.4, 0.0, 0.2)), 0.8)
    for c in dyn["crush"]:
        emit("leaf_crush", c["t"], c["pos"], clamp(0.5 + c["speed"] / max(world.vc, 1e-3) * 0.5, 0.3, 1.0))
    emit("dump_start", DUMP_UP[0], world_of(RED_SET, (-1.4, 0.0, 0.4)), 0.8)
    emit("dump_limit_thunk", DUMP_UP[1], world_of(RED_SET, (-1.6, 0.0, 0.3)), 1.0)
    emit("dust_puff", 14.70, pour, 0.8)
    emit("bed_lower_start", DUMP_DOWN[0], world_of(RED_SET, (-1.4, 0.0, 0.4)), 0.6)
    emit("bed_lower_end", DUMP_DOWN[1], world_of(RED_SET, (-1.4, 0.0, 0.4)), 0.7)
    emit("wind_gust", HERO_GUST[0], lambda t: hero_leaf.pose(t)[0], 1.0)
    emit("hero_land", HERO_GUST[1], lambda t: hero_leaf.pose(t)[0], 0.5)
    emit("hero_land", HERO_LAND_HOOD, lambda t: hero_leaf.pose(t)[0], 0.4)
    emit("hero_land", HERO_PILE_LAND, lambda t: hero_leaf.pose(t)[0], 0.5)
    emit("wind_gust", HERO_BLOW[0], lambda t: hero_leaf.pose(t)[0], 0.8)
    emit("water_drop", HERO_BLOW[1], ctx["hero_water_point"], 1.0)
    emit("ripple", HERO_BLOW[1] + 0.05, ctx["hero_water_point"], 0.6)
    events.sort(key=lambda e: e["film_frame"])
    cuts = [dict(film_frame=tl.film_index(s["id"], 1), shot=s["id"]) for s in SHOTS]
    for g in tl.segs:
        if g["tag"] and g["lf0"] > 1:
            cuts.append(dict(film_frame=tl.film_index(g["sid"], g["lf0"]), shot=g["sid"] + "_" + g["tag"]))
    data = dict(version=2, fps=FPS, bpm=BPM, frames_per_beat=FRAMES_PER_BEAT, frames=n_film,
                duration=n_film / float(FPS),
                shots=[dict(id=s["id"], film_start=tl.film_index(s["id"], 1), film_end=tl.film_index(s["id"], s["n"]),
                            world_start=s["w0"], speed=s["speed"]) for s in SHOTS],
                cuts=sorted(cuts, key=lambda c: c["film_frame"]), shot_of_frame=shot_of, continuous=cont,
                events=events)
    tmp = path + ".partial"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, separators=(",", ":"))
    os.replace(tmp, path)
    print(f"[Cues] {path}: {len(events)} events, {len(cont)} continuous layers x {n_film} frames", flush=True)


# ================================================================================================
# 渲染：顺序 / 交错、切片、原子写盘、台账、GPU 监控
# ================================================================================================
class GpuMonitor:
    def __init__(self, period=2.0):
        self.smi = shutil.which("nvidia-smi")
        self.samples, self.lock, self.stop = [], threading.Lock(), threading.Event()
        self.period = period
        self.th = None
        if self.smi:
            self.th = threading.Thread(target=self._run, daemon=True)
            self.th.start()

    def _run(self):
        while not self.stop.is_set():
            try:
                out = subprocess.run([self.smi, "--query-gpu=memory.used,utilization.gpu",
                                      "--format=csv,noheader,nounits"], capture_output=True, text=True,
                                     timeout=5).stdout.strip().splitlines()
                if out:
                    mem, util = [float(x) for x in out[0].split(",")[:2]]
                    with self.lock:
                        self.samples.append((time.time(), mem, util))
                        self.samples = self.samples[-4000:]
            except Exception:
                pass
            self.stop.wait(self.period)

    def window(self, t0, t1):
        with self.lock:
            s = [x for x in self.samples if t0 <= x[0] <= t1]
        if not s:
            return None, None
        return max(x[1] for x in s), sum(x[2] for x in s) / len(s)


class StatsHook:
    rx = re.compile(r"Peak[: ]+([\d.]+)\s*([KMG])", re.I)

    def __init__(self):
        self.peak_mb = 0.0
        bpy.app.handlers.render_stats.append(self)

    def __call__(self, stats):
        m = self.rx.search(stats or "")
        if m:
            v = float(m.group(1)) * {"K": 1 / 1024.0, "M": 1.0, "G": 1024.0}[m.group(2).upper()]
            self.peak_mb = max(self.peak_mb, v)

    def reset(self):
        v, self.peak_mb = self.peak_mb, 0.0
        return v


def shot_dir(outdir, sid):
    return os.path.join(outdir, "shots", sid)


def frame_path(outdir, sid, f):
    return os.path.join(shot_dir(outdir, sid), f"{sid}_{f:04d}.png")


def interleave(items):
    n = len(items)
    seen, order = set(), []
    step = 1
    while step * 2 <= max(1, n):
        step *= 2
    step = min(step, 8)
    while step >= 1:
        for i in range(0, n, step):
            if i not in seen:
                seen.add(i)
                order.append(items[i])
        step //= 2
    return order


def render_frames(ctx, tl, cams, jobs, args, tier, monitor, stats):
    scene = bpy.context.scene
    res = ctx["res"]
    ledger = os.path.join(args.outdir, "render_ledger.jsonl")
    for sid in {s for s, _ in jobs}:
        d = shot_dir(args.outdir, sid)
        os.makedirs(d, exist_ok=True)
        for name in os.listdir(d):
            if name.endswith(".partial.png"):
                try:
                    os.remove(os.path.join(d, name))
                except OSError:
                    pass
    total = len(jobs)
    rendered = skipped = copied = 0
    durations = []
    freeze = SHOT["S07_sunset_crane_finale"]["freeze_from"]
    for k, (sid, f) in enumerate(jobs):
        out = frame_path(args.outdir, sid, f)
        if not args.force and v1.png_complete(out, res):
            skipped += 1
            continue
        if args.true_freeze and sid.startswith("S07") and f > freeze:
            src = frame_path(args.outdir, sid, freeze)
            if v1.png_complete(src, res):
                tmp = os.path.join(shot_dir(args.outdir, sid), f".{sid}_{f:04d}.partial.png")
                shutil.copyfile(src, tmp)
                os.replace(tmp, out)
                copied += 1
                continue
            f_render, dest = freeze, src             # render the hold frame first
        else:
            f_render, dest = f, out
        seg = tl.seg_of(sid, f_render)
        g = Timeline.g(seg, f_render)
        scene.frame_set(g)
        scene.camera = cams[seg["key"]]
        tmp = os.path.join(shot_dir(args.outdir, sid), f".{sid}_{f_render:04d}.partial.png")
        scene.render.filepath = tmp
        stats.reset()
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        dt = time.time() - t0
        if not v1.png_complete(tmp, res):
            raise RuntimeError(f"render output incomplete: {tmp}")
        os.replace(tmp, dest)
        if dest != out:
            shutil.copyfile(dest, out + ".partial")
            os.replace(out + ".partial", out)
        if args.exr:
            save_exr(args.outdir, sid, f_render)
        peak = stats.reset()
        gmem, gutil = monitor.window(t0, time.time()) if monitor else (None, None)
        rendered += 1
        durations.append(dt)
        rec = dict(shot=sid, frame=f_render, film=tl.film_index(sid, f_render), global_frame=g,
                   seconds=round(dt, 2), cycles_peak_mb=round(peak, 1),
                   gpu_mem_peak_mb=gmem, gpu_util_mean=round(gutil, 1) if gutil is not None else None,
                   samples_max=scene.cycles.samples, samples_min=scene.cycles.adaptive_min_samples,
                   threshold=scene.cycles.adaptive_threshold, tier=args.tier, res=f"{res[0]}x{res[1]}",
                   unix_time=int(time.time()))
        with open(ledger, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(rec) + "\n")
        recent = durations[-12:]
        eta = (total - k - 1) * sum(recent) / len(recent)
        mem = f"peak {peak / 1024.0:5.2f} GB" if peak > 0 else "peak n/a"
        if gmem:
            mem += f" / smi {gmem / 1024.0:5.2f} GB util {gutil:4.0f}%"
        print(f"[Frame] {sid} {f_render:04d}/{SHOT[sid]['n']:04d} film {rec['film']:03d}  {dt:6.1f}s  {mem}  "
              f"done={rendered} skip={skipped}  ETA<= {eta / 60.0:.1f} min", flush=True)
    print(f"[Render] rendered {rendered}, skipped {skipped}, freeze copies {copied}", flush=True)


def save_exr(outdir, sid, f):
    scene = bpy.context.scene
    img = bpy.data.images.get("Render Result")
    if img is None:
        return
    d = os.path.join(outdir, "exr", sid)
    os.makedirs(d, exist_ok=True)
    im = scene.render.image_settings
    keep = (im.file_format, im.color_mode, im.color_depth)
    im.file_format, im.color_depth = "OPEN_EXR_MULTILAYER", "16"
    im.exr_codec = "DWAA"
    path = os.path.join(d, f"{sid}_{f:04d}.exr")
    try:
        img.save_render(path + ".partial.exr", scene=scene)
        os.replace(path + ".partial.exr", path)
    finally:
        im.file_format, im.color_mode, im.color_depth = keep


def vram_probe(tl, cams, stats, monitor):
    scene = bpy.context.scene
    r = scene.render
    keep = (r.resolution_x, r.resolution_y)
    r.resolution_x, r.resolution_y = 96, 170
    seg = tl.seg_of("S05_golden_rain_slowmo", 45)
    scene.frame_set(Timeline.g(seg, 45))
    scene.camera = cams[seg["key"]]
    tmpd = bpy.app.tempdir or "/tmp"
    r.filepath = os.path.join(tmpd, "cinema_v2_probe.png")
    stats.reset()
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    peak = stats.reset()
    gmem, _ = monitor.window(t0 - 1, time.time() + 1) if monitor else (None, None)
    r.resolution_x, r.resolution_y = keep
    best = max(peak, gmem or 0.0)
    print(f"[VRAM] probe peak cycles={peak / 1024.0:.2f} GB smi={((gmem or 0) / 1024.0):.2f} GB "
          f"({time.time() - t0:.0f}s)", flush=True)
    return best


def render_kv(ctx, tl, cams, args):
    scene = bpy.context.scene
    c, r = scene.cycles, scene.render
    keep = (r.resolution_x, r.resolution_y, c.samples, c.adaptive_min_samples, c.adaptive_threshold)
    A = TIERS["ultra"]
    r.resolution_x, r.resolution_y = 2160, 3840
    c.samples, c.adaptive_min_samples, c.adaptive_threshold = A["samples"], A["min_samples"], A["threshold"]
    d = os.path.join(args.outdir, "kv")
    os.makedirs(d, exist_ok=True)
    for sid, f in KV_FRAMES:
        out = os.path.join(d, f"KV_{sid}_{f:04d}.png")
        if not args.force and v1.png_complete(out, (2160, 3840)):
            continue
        seg = tl.seg_of(sid, f)
        scene.frame_set(Timeline.g(seg, f))
        scene.camera = cams[seg["key"]]
        r.filepath = out + ".partial.png"
        t0 = time.time()
        bpy.ops.render.render(write_still=True)
        os.replace(out + ".partial.png", out)
        print(f"[KV] {out} ({time.time() - t0:.0f}s)", flush=True)
    r.resolution_x, r.resolution_y, c.samples, c.adaptive_min_samples, c.adaptive_threshold = keep


def build_contact_sheet(outdir, shots):
    rows = []
    for sid in shots:
        paths = [frame_path(outdir, sid, f) for f in KEYFRAMES[sid[:3]] if v1.png_complete(frame_path(outdir, sid, f))]
        if paths:
            rows.append((sid, paths))
    if rows:
        v1.contact_sheet(rows, os.path.join(outdir, "contact_sheet.png"), tile_w=216)


def run_encode(args):
    script = os.path.join(HERE, "cinema_v2_audio.py")
    py = sys.executable if sys.executable and "python" in os.path.basename(sys.executable).lower() else \
        (shutil.which("python3") or "python3")
    cmd = [py, script, "all", "--render-dir", args.outdir, "--outdir", os.path.join(args.outdir, "audio")]
    if args.assets_dir:
        cmd += ["--assets-dir", args.assets_dir]
    print("[Encode] " + " ".join(cmd), flush=True)
    rc = subprocess.run(cmd).returncode
    print(f"[Encode] audio/master pipeline exit code {rc}", flush=True)


def run_audit(args, codes):
    try:
        import cinema_v2_audio as au
    except Exception as exc:
        print(f"[Audit] skipped ({exc})", flush=True)
        return
    au.audit_tree(args.outdir, extra_codes=list(codes))


# ================================================================================================
def main():
    args = parse_args()
    tier = TIERS[args.tier]
    os.makedirs(args.outdir, exist_ok=True)
    cache = args.cache_dir or os.path.join(args.outdir, "_cc0_cache")
    shots = parse_shots(args.shots)
    tl = Timeline()
    print(f"[Plan] {len(SHOTS)} shots / {tl.total_film} frames @ {FPS} fps ({tl.total_film / FPS:.2f} s, {BPM} BPM, "
          f"{FRAMES_PER_BEAT} frames per beat); tier={args.tier}; scene module {SCENE_MODULE}", flush=True)
    for s in SHOTS:
        print(f"  [Plan] {s['id']:<26} film {tl.film_index(s['id'], 1):3d}-{tl.film_index(s['id'], s['n']):3d}  "
              f"world {s['w0']:5.2f}-{tl.world(s['id'], s['n']):5.2f}s  x{s['speed']}", flush=True)
    t0 = time.time()
    world = World()
    stats = StatsHook()
    monitor = GpuMonitor()
    codes = {}
    density = args.density_scale if args.density_scale is not None else tier["density"]
    if args.load_blend:
        bpy.ops.wm.open_mainfile(filepath=args.load_blend)
        scene = bpy.context.scene
        res = tuple(int(v) for v in args.res.lower().split("x")) if args.res else tier["res"]
        apply_render_settings(args, tier, res, args.samples or tier["samples"])
        cams = {}
        for seg in tl.segs:
            name = f"CAM_{seg['sid']}" + (f"_{seg['tag']}" if seg["tag"] else "")
            cams[seg["key"]] = bpy.data.objects[name]
        ctx = dict(res=res)
        codes = json.loads(scene.get("cinema_v2_codes", "{}"))
        print(f"[Blend] loaded {args.load_blend} (built at tier {scene.get('cinema_v2_tier', '?')})", flush=True)
    else:
        for attempt in range(3):
            ctx = build_scene(args, tier, cache, world, density)
            codes = ctx["codes"]
            hero_obj = ctx["hero"]
            tl_cams = make_cameras(tl, hero_obj)
            camfn = Cameras(world, ctx)
            ctx["cams"] = camfn
            dyn = build_dynamic(ctx, world, tl, tier, args.seed, density)
            hero_leaf = HeroLeaf(world, dyn["env"], ctx)
            bake_all(ctx, world, tl, tl_cams, camfn, dyn, hero_leaf, args)
            cams = tl_cams
            n_ren = cset.sanitize_ids(codes)
            print(f"[Sanitize] {n_ren} datablock names / properties renamed to GREEN_* / RED_*", flush=True)
            if not args.vram_probe:
                break
            peak = vram_probe(tl, cams, stats, monitor)
            if peak <= VRAM_LIMIT_MB or args.density_scale is not None or attempt == 2:
                break
            density *= 0.85
            print(f"[VRAM] {peak / 1024.0:.1f} GB > {VRAM_LIMIT_MB / 1024.0:.0f} GB -> rebuild at density "
                  f"x{density:.2f}", flush=True)
        scene = bpy.context.scene
        scene["cinema_v2_tier"] = args.tier
        scene["cinema_v2_density"] = density
        scene["cinema_v2_codes"] = json.dumps(codes)
        print(f"[Scene] built + baked in {time.time() - t0:.0f}s", flush=True)
        export_sfx_cues(ctx, world, tl, cams, camfn, dyn, hero_leaf, os.path.join(args.outdir, "sfx_cues.json"))
        if not args.no_framing_check:
            framing_report(ctx, tl, cams, shots)
        if args.save_blend:
            path = os.path.join(args.outdir, "cinema_v2_scene.blend")
            bpy.ops.wm.save_as_mainfile(filepath=path)
            print(f"[Blend] {path}", flush=True)
    if not args.no_render and shots:
        jobs = []
        for sid in shots:
            for f in parse_frames(args.frames, sid):
                jobs.append((sid, f))
        if args.chunk:
            k, n = args.chunk
            jobs = [(s, f) for s, f in jobs if (tl.film_index(s, f) - 1) % n == k]
        if args.order == "interleave":
            jobs = interleave(jobs)
        print(f"[Render] {len(jobs)} frames queued (order {args.order}"
              + (f", chunk {args.chunk[0]}/{args.chunk[1]}" if args.chunk else "") + ")", flush=True)
        render_frames(ctx, tl, cams, jobs, args, tier, monitor, stats)
    if args.kv:
        render_kv(ctx, tl, cams, args)
    if not args.no_contact_sheet:
        build_contact_sheet(args.outdir, SHOT_IDS)
    if args.encode:
        run_encode(args)
    if not args.no_audit:
        run_audit(args, codes)
    monitor.stop.set()
    print(f"CINEMA_V2_DONE ({time.time() - t0:.0f}s)", flush=True)


if __name__ == "__main__":
    main()
