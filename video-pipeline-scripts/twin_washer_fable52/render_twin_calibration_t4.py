#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
render_twin_calibration_t4.py
=============================
双滚筒洗衣机（竖版上下双筒 / 横版左右双筒）· 阶段一 校色 / 双彩屏 / 双门开启 核验静帧渲染脚本
目标环境：Google Colab Pro · Tesla T4 16GB · Blender 4.2.3 LTS（headless）· Cycles OptiX / CUDA

一键输出 6 张核验静帧（9:16，默认 1080x1920）：
  01_vert_grey_closed_display.png   竖版 · 深邃金属银灰 · 关门 · 双彩屏点亮
  02_vert_white_closed_display.png  竖版 · 珠光纯白   · 关门 · 双彩屏点亮
  03_vert_duo_color_compare.png     竖版 · 灰 / 白 双色同框（防发白核心验收）
  04_vert_open_doors_drums.png      竖版 · 上下双门开启 100° · 不锈钢内桶 + 同色提升筋
  05_horiz_duo_color_display.png    横版 · 左右双筒 · 灰 / 白 双色 · 双彩屏文字正向
  06_horiz_open_doors_drums.png     横版 · 左右双门开启 100° · 左铰链 / 右锁舌方口 / 内桶 + 同色提升筋
另附：qc_report.json（双色明度 L* / 提升筋同色同步 / 铰链侧 / 彩屏正向 / 开门干涉 / 尺寸）、
      00_contact_sheet.png（6 图拼版）、textures/panel_*.png（13 cm 彩屏贴图）。

用法（Colab）：
  blender -b --factory-startup -P render_twin_calibration_t4.py -- \
      --assets-dir /content/twin_assets \
      --parts-map  /content/twin_assets/parts_map_twin_sanitized.json \
      --outdir     /content/twin_out/stage1 \
      --views all --samples 64 --res 1080x1920 --device auto
  可选：--led-image 实拍彩屏.png（自动找环、抠底、去两侧黄点、按环归一到 Ø130 mm）
        --stage graphite|porcelain   （石墨展厅 / 高调亮棚，两者都必须通过防发白判据）
        --views 01,03,05             （或 vert / horiz / color / open）
        --percent 50                 （按比例缩小分辨率做快速打样）

工程约定（与 parts_map 完全一致，原始顶点零改动，全部为对象级矩阵 / 父子级操作）：
  product 坐标：Y 上、正面 +Z、观者右 +X（米）；Blender 世界 = (x, -z, y)，正面朝 -Y。
  竖版  ：执行 parts_map["corrections"]。
  横版  ：执行 corrections 中未被 exclude_corrections 排除的条目 + variants.horizontal.corrections，
          再整机绕正面 Z 轴 -90°（frame.rotate_z_deg / frame.position），彩屏相对机身 +90° 保持文字正向。
  隐藏件：parts_map["hidden"]（38, 51, 101, 121, 80, 141）不实例化。
  提升筋：上桶 104/185/205、下桶 50/169/209 —— 材质 = 机身同色漆；父级 = 对应内桶旋转枢轴（同步转动）。
"""

import argparse
import glob
import json
import math
import os
import re
import struct
import sys
import tempfile
import time
import zipfile

try:
    import bpy
    from mathutils import Matrix, Quaternion, Vector
    from mathutils.bvhtree import BVHTree
    IN_BLENDER = True
except ImportError:  # 允许在普通 Python 下做语法检查 / 查看帮助
    IN_BLENDER = False

try:
    import numpy as np
except ImportError:
    np = None


# =============================================================================
# 0. 常量与默认值（全部可被 parts_map 覆盖）
# =============================================================================
SCRIPT_VERSION = "stage1-cal-2026.11"
DEFAULT_HIDDEN = (38, 51, 101, 121, 80, 141)
DEFAULT_LIFTERS = {"upper": (104, 185, 205), "lower": (50, 169, 209)}
GLASS_IDS = {"upper": 75, "lower": 239}            # 门玻璃（钢琴黑）
DOOR_SHELL_IDS = (21, 238)                        # 门内壳（机身色）
EXPECTED_DIMS_MM = {                               # 宽 x 深 x 高
    "vertical": (318.3, 339.2, 679.2),
    "horizontal": (679.2, 339.2, 318.3),
}
DOOR_OPEN_DEG = 100.0
PANEL_DIAMETER_M = 0.130
RING_R_NORM = 0.87          # 发光外圈 Ø113 / Ø130

# 防发白目标（显示参考 sRGB → CIE L*，在最终 PNG 上对机身可见表面做中位数统计）
QC_GREY_LSTAR = (34.0, 60.0)
QC_WHITE_LSTAR_MIN = 84.0
QC_DELTA_LSTAR_MIN = 26.0
GRAD_CARD = (5.0, 0.25)      # 渐变反光卡 顶/底 自发光强度（灰机正面金属渐变的唯一“亮源”）

# 机身漆面 PBR（Blender 4.2 Principled BSDF 线性参数）
PAINT = {
    "grey": {   # 深邃缎面钛银灰：高金属度 + 暗基色 + 半量清漆 + 清漆下微粒片
        "base": (0.235, 0.245, 0.265),
        "metallic": 0.90,
        "rough_lo": 0.22, "rough_hi": 0.26,
        "spec_tint": (0.86, 0.88, 0.92),
        "coat": 0.50, "coat_rough": 0.06, "coat_ior": 1.50,
        "flake_scale": 9000.0, "flake_strength": 0.035,
    },
    "white": {  # 珠光瓷白：非金属 + 高清漆 + 微量 sheen + 掠射珠光偏冷
        "base": (0.80, 0.80, 0.78),
        "pearl": (0.79, 0.80, 0.84),
        "metallic": 0.0,
        "rough": 0.30,
        "coat": 0.80, "coat_rough": 0.04, "coat_ior": 1.50,
        "sheen": 0.12, "sheen_rough": 0.35, "sheen_tint": (1.0, 0.985, 0.96),
    },
}

# 彩屏状态机：一次只允许一只桶处于运行态（严禁“两桶同时独立运行”的画面暗示）
PANEL_STATES = {
    "wash_0032": {"cells": "032", "colon": True, "chips": {"nodoor", "washing", "lock"},
                  "program": "std", "running": True},
    "spin_0006": {"cells": "006", "colon": True, "chips": {"nodoor", "washing", "lock"},
                  "program": "spin", "running": True},
    "dry_2H": {"cells": " 2H", "colon": False, "chips": {"nodoor", "drying", "lock"},
               "program": "dry", "running": True},
    "idle_En": {"cells": " En", "colon": False, "chips": {"okdoor"},
                "program": None, "running": False},
}

# 6 个核验视图
VIEWS = [
    {"key": "01", "name": "01_vert_grey_closed_display", "variant": "vertical",
     "items": [{"color": "grey", "x": 0.0, "panels": {"upper": "wash_0032", "lower": "idle_En"}}],
     "doors": 0.0, "yaw": -18.0, "pitch": 6.0, "focal": 70.0, "margin": 0.10,
     "tags": ("vert", "color")},
    {"key": "02", "name": "02_vert_white_closed_display", "variant": "vertical",
     "items": [{"color": "white", "x": 0.0, "panels": {"upper": "idle_En", "lower": "spin_0006"}}],
     "doors": 0.0, "yaw": -18.0, "pitch": 6.0, "focal": 70.0, "margin": 0.10,
     "tags": ("vert", "color")},
    {"key": "03", "name": "03_vert_duo_color_compare", "variant": "vertical",
     "items": [{"color": "grey", "x": -0.215, "panels": {"upper": "wash_0032", "lower": "idle_En"}},
               {"color": "white", "x": 0.215, "panels": {"upper": "wash_0032", "lower": "idle_En"}}],
     "doors": 0.0, "yaw": -6.0, "pitch": 5.0, "focal": 60.0, "margin": 0.07,
     "tags": ("vert", "color")},
    {"key": "04", "name": "04_vert_open_doors_drums", "variant": "vertical",
     "items": [{"color": "white", "x": 0.0, "panels": {"upper": "idle_En", "lower": "idle_En"},
                "drum_phase": {"upper": 23.0, "lower": 0.0}}],
     "doors": DOOR_OPEN_DEG, "yaw": 20.0, "pitch": 9.0, "focal": 55.0, "margin": 0.07, "fill": True,
     "tags": ("vert", "open")},
    {"key": "05", "name": "05_horiz_duo_color_display", "variant": "horizontal",
     # 白下灰上：白漆靠漫反射受光不怕层板遮挡；灰漆靠“看见什么”定明度，放上层保证反光卡完整入镜
     "items": [{"color": "white", "x": 0.0, "shelf": 0, "panels": {"lower": "idle_En", "upper": "dry_2H"}},
               {"color": "grey", "x": 0.0, "shelf": 1, "panels": {"lower": "spin_0006", "upper": "idle_En"}}],
     "doors": 0.0, "yaw": -10.0, "pitch": 6.0, "focal": 60.0, "margin": 0.07, "grad": 0.6,
     "tags": ("horiz", "color")},
    {"key": "06", "name": "06_horiz_open_doors_drums", "variant": "horizontal",
     "items": [{"color": "grey", "x": 0.0, "panels": {"upper": "idle_En", "lower": "idle_En"},
                "drum_phase": {"upper": 0.0, "lower": 31.0}}],
     "doors": DOOR_OPEN_DEG, "yaw": 14.0, "pitch": 18.0, "focal": 50.0, "margin": 0.06, "fill": True, "grad": 0.6,
     "tags": ("horiz", "open")},
]

T0 = time.time()


def log(msg, level="INFO"):
    print("[twin-cal %7.1fs] %-5s %s" % (time.time() - T0, level, msg), flush=True)


# =============================================================================
# 1. 命令行
# =============================================================================
def parse_args():
    argv = sys.argv
    argv = argv[argv.index("--") + 1:] if "--" in argv else []
    ap = argparse.ArgumentParser(
        prog="blender -b --factory-startup -P render_twin_calibration_t4.py --",
        description="双滚筒洗衣机 阶段一 校色/彩屏/开门 核验静帧（Blender 4.2 Cycles）")
    ap.add_argument("--assets-dir", required=True,
                    help="资产目录（含 washer_base.glb 与 detail/*.glb），也可直接给 .zip")
    ap.add_argument("--parts-map", default=None, help="parts_map_twin_sanitized.json 路径")
    ap.add_argument("--led-image", default=None, help="实拍彩屏图（可选）；缺省用程序化高精绘制")
    ap.add_argument("--led-rotate-deg", type=float, default=0.0, help="实拍彩屏图额外旋转校正（逆时针为正）")
    ap.add_argument("--outdir", default="./twin_stage1_out")
    ap.add_argument("--views", default="all", help="all | 01,02,... | vert | horiz | color | open")
    ap.add_argument("--samples", type=int, default=64)
    ap.add_argument("--res", default="1080x1920")
    ap.add_argument("--percent", type=int, default=100, help="分辨率百分比（快速打样用）")
    ap.add_argument("--device", default="auto", choices=["auto", "optix", "cuda", "cpu"])
    ap.add_argument("--stage", default="graphite", choices=["graphite", "porcelain"])
    ap.add_argument("--panel-res", type=int, default=2048)
    ap.add_argument("--panel-strength", type=float, default=3.2, help="彩屏自发光强度")
    ap.add_argument("--font", default=None, help="CJK 字体（缺省用 Blender 自带 Noto Sans CJK）")
    ap.add_argument("--id-regex", default=None, help="自定义对象名 → 零件 ID 正则（第 1 组为数字）")
    ap.add_argument("--id-source", default="auto", choices=["auto", "name", "order"])
    ap.add_argument("--door-deg", type=float, default=DOOR_OPEN_DEG)
    ap.add_argument("--bloom", type=float, default=0.12, help="彩屏辉光混合量（0 关闭）")
    ap.add_argument("--no-chrome-rim", action="store_true", help="不添加门玻璃镀铬细边")
    ap.add_argument("--no-qc-collision", action="store_true", help="跳过开门干涉检查")
    ap.add_argument("--save-blend", action="store_true", help="每个视图另存 .blend 便于排查")
    ap.add_argument("--seed", type=int, default=7)
    return ap.parse_args(argv)


# =============================================================================
# 2. 坐标工具：product(Y上,+Z前) ↔ Blender(Z上,-Y前)
# =============================================================================
def p2b(v):
    return Vector((float(v[0]), -float(v[2]), float(v[1])))


def rot_about(center_b, axis_b, deg):
    """绕 center_b、轴 axis_b 旋转 deg 度的 4x4 矩阵（Blender 世界坐标）。"""
    c = Vector(center_b)
    r = Matrix.Rotation(math.radians(deg), 4, Vector(axis_b).normalized())
    return Matrix.Translation(c) @ r @ Matrix.Translation(-c)


def correction_matrix(corr):
    t = corr.get("type")
    if t == "rotate_z":
        return rot_about(p2b(corr.get("center", (0, 0, 0))), p2b((0, 0, 1)), float(corr["deg"]))
    if t == "translate":
        return Matrix.Translation(p2b(corr.get("offset", (0, 0, 0))))
    raise ValueError("未知校正类型: %r" % t)


def world_bbox(objs):
    lo = Vector((1e9, 1e9, 1e9))
    hi = Vector((-1e9, -1e9, -1e9))
    found = False
    for o in objs:
        if o.type != "MESH":
            continue
        mw = o.matrix_world
        for c in o.bound_box:
            w = mw @ Vector(c)
            lo = Vector((min(lo.x, w.x), min(lo.y, w.y), min(lo.z, w.z)))
            hi = Vector((max(hi.x, w.x), max(hi.y, w.y), max(hi.z, w.z)))
            found = True
    if not found:
        return Vector((0, 0, 0)), Vector((0, 0, 0))
    return lo, hi


def srgb_to_lstar(rgb):
    """rgb: (...,3) 显示参考 sRGB 0..1 → CIE L*。"""
    c = np.where(rgb <= 0.04045, rgb / 12.92, ((rgb + 0.055) / 1.055) ** 2.4)
    y = 0.2126 * c[..., 0] + 0.7152 * c[..., 1] + 0.0722 * c[..., 2]
    f = np.where(y > 0.008856, np.cbrt(y), 7.787 * y + 16.0 / 116.0)
    return 116.0 * f - 16.0


def srgb_to_linear(c):
    return tuple((x / 12.92) if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in c)


# =============================================================================
# 3. parts_map 与资产定位
# =============================================================================
class PartsMap:
    def __init__(self, path):
        with open(path, "r", encoding="utf-8") as f:
            self.raw = json.load(f)
        pm = self.raw
        self.path = path
        self.hidden = set(int(i) for i in pm.get("hidden", {}).get("ids", DEFAULT_HIDDEN))
        for i in DEFAULT_HIDDEN:            # 用户确认的隐藏件，强制并入
            self.hidden.add(i)
        roles = pm.get("roles", {})
        self.role_ids = {k: set(int(i) for i in v.get("ids", [])) for k, v in roles.items()}
        groups = pm.get("groups", {})
        lif = groups.get("lifters", DEFAULT_LIFTERS)
        self.lifters = {k: tuple(int(i) for i in lif.get(k, DEFAULT_LIFTERS[k])) for k in ("upper", "lower")}
        self.lifter_set = set(self.lifters["upper"]) | set(self.lifters["lower"])
        self.drums = pm.get("drums", {})
        self.tub_internal = set()
        for k in ("upper", "lower"):
            self.tub_internal |= set(int(i) for i in pm.get("tub_assembly", {}).get(k, []))
        self.groups = groups
        self.door_y = pm.get("door_y", {"upper": 0.501553, "lower": 0.177606})
        self.panel = pm.get("panel", {})
        self.var_h = pm.get("variants", {}).get("horizontal", {})

    # ---- 变体相关 ----
    def corrections(self, variant):
        base = list(self.raw.get("corrections", []))
        if variant == "vertical":
            return base
        excl = set(self.var_h.get("exclude_corrections", []))
        return [c for c in base if c.get("id") not in excl] + list(self.var_h.get("corrections", []))

    def doors(self, variant):
        if variant == "horizontal" and "doors" in self.var_h:
            return self.var_h["doors"]
        return self.raw.get("doors", {})

    def panel_rotation(self, variant):
        if variant == "horizontal":
            return float(self.var_h.get("panel", {}).get("rotation_deg", 90.0))
        return 0.0

    def frame(self, variant):
        if variant == "horizontal":
            fr = self.var_h.get("frame", {})
            return float(fr.get("rotate_z_deg", -90.0)), fr.get("position", [-0.339576, 0.159163, 0.0])
        return 0.0, [0.0, 0.0, 0.0]

    def detail_list(self, variant):
        if variant == "horizontal" and "detail" in self.var_h:
            return list(self.var_h["detail"])
        return list(self.raw.get("detail", []))

    def role_of(self, pid):
        r = self.role_ids
        if pid in self.lifter_set:
            return "lifter"
        if pid in GLASS_IDS.values():
            return "glass"
        if pid in r.get("steelDiamond", ()):
            return "steel_diamond"
        if pid in r.get("steelPolished", ()):
            return "steel_polished"
        if pid in r.get("rubber", ()):
            return "rubber"
        if pid in r.get("hingeClear", ()):
            return "clear"
        if pid in r.get("screw", ()):
            return "screw"
        if pid in r.get("hingeWhite", ()) or pid in r.get("body", ()) or pid in DOOR_SHELL_IDS:
            return "body"
        if pid in self.tub_internal:
            return "internal"
        return "body"


def resolve_assets(assets_dir):
    if assets_dir.lower().endswith(".zip") and os.path.isfile(assets_dir):
        dst = os.path.join(tempfile.gettempdir(), "twin_assets_unzip")
        os.makedirs(dst, exist_ok=True)
        with zipfile.ZipFile(assets_dir) as zf:
            for m in zf.infolist():
                target = os.path.realpath(os.path.join(dst, m.filename))
                if not target.startswith(os.path.realpath(dst) + os.sep) and target != os.path.realpath(dst):
                    raise RuntimeError("zip 内含越界路径: %s" % m.filename)
            zf.extractall(dst)
        log("已解压资产包 → %s" % dst)
        assets_dir = dst
    assets_dir = os.path.abspath(assets_dir)
    hits = glob.glob(os.path.join(assets_dir, "**", "washer_base.glb"), recursive=True)
    if not hits:
        raise FileNotFoundError("在 %s 下未找到 washer_base.glb" % assets_dir)
    base_glb = sorted(hits, key=len)[0]
    root = os.path.dirname(base_glb)
    return root, base_glb


def resolve_parts_map(arg, asset_root, assets_dir):
    cands = []
    if arg:
        cands.append(arg)
    cands += [os.path.join(asset_root, "parts_map_twin_sanitized.json"),
              os.path.join(os.path.dirname(asset_root), "parts_map_twin_sanitized.json"),
              os.path.join(assets_dir, "parts_map_twin_sanitized.json"),
              os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "input",
                           "parts_map_twin_sanitized.json")]
    for c in cands:
        if c and os.path.isfile(c):
            return os.path.abspath(c)
    raise FileNotFoundError("找不到 parts_map_twin_sanitized.json（请用 --parts-map 指定）")


def resolve_detail(asset_root, entry):
    name = os.path.basename(entry)
    for c in (os.path.join(asset_root, "detail", name), os.path.join(asset_root, entry),
              os.path.join(asset_root, entry.replace("assets/", "", 1)),
              os.path.join(os.path.dirname(asset_root), entry)):
        if os.path.isfile(c):
            return os.path.abspath(c)
    return None


def glb_node_table(path):
    """直接解析 GLB JSON 块：返回 [(node_index, name, extras_dict, has_mesh)]，用于 ID 兜底映射。"""
    with open(path, "rb") as f:
        head = f.read(12)
        if len(head) < 12 or head[:4] != b"glTF":
            return []
        clen, ctype = struct.unpack("<I4s", f.read(8))
        if ctype != b"JSON":
            return []
        js = json.loads(f.read(clen).decode("utf-8"))
    out = []
    for i, n in enumerate(js.get("nodes", [])):
        out.append((i, n.get("name", ""), n.get("extras", {}) or {}, "mesh" in n))
    return out


# =============================================================================
# 4. 资产导入 → 母版对象（只读母版，后续全部用共享网格的链接副本）
# =============================================================================
ID_PATTERNS = [
    r"^(?:g|grp|group|part|p|id|obj|node)[\s_\-\.]*0*(\d{1,3})(?!\d)",
    r"^0*(\d{1,3})(?!\d)",
    r"(?:^|[\s_\-\.])(?:g|grp|part|p|id)[\s_\-]*0*(\d{1,3})(?!\d)",
    r"(?:^|[\s_\-])0*(\d{1,3})(?:\.\d{3})?$",
]
PROP_KEYS = ("source_group_id", "part_id", "partId", "gid", "id", "pid", "group_id", "twin_id")


def object_part_id(obj, custom_regex=None):
    for k in PROP_KEYS:
        if k in obj.keys():
            try:
                v = int(obj[k])
                if 0 <= v <= 999:
                    return v
            except (TypeError, ValueError):
                pass
    names = [obj.name]
    if obj.data is not None and hasattr(obj.data, "name"):
        names.append(obj.data.name)
    pats = [custom_regex] if custom_regex else ID_PATTERNS
    for nm in names:
        for p in pats:
            m = re.search(p, nm, re.IGNORECASE)
            if m:
                v = int(m.group(1))
                if 0 <= v <= 999:
                    return v
    return None


class Masters:
    def __init__(self):
        self.base = {}          # id -> [obj]
        self.detail = {}        # abs path -> {id: [obj]}
        self.unmapped = []      # 无法识别 ID 的对象
        self.coll = None
        self.asset_root = None
        self.precorrected = {}


def _import_glb(path, coll):
    before = set(bpy.data.objects)
    lc = bpy.context.view_layer.layer_collection.children[coll.name]
    bpy.context.view_layer.active_layer_collection = lc
    bpy.ops.import_scene.gltf(filepath=path, import_shading="NORMALS")
    new = [o for o in bpy.data.objects if o not in before]
    # 拍平层级 + 绕 Blender Z 轴旋转 180°（等价于 Three.js frame.rotation.y = Math.PI：GLB 正面 -Z → 产品正面 +Z / Blender -Y）
    m_flip = Matrix.Rotation(math.pi, 4, "Z")
    for o in new:
        mw = m_flip @ o.matrix_world.copy()
        o.parent = None
        o.matrix_world = mw
    meshes = []
    for o in new:
        if o.type == "MESH":
            meshes.append(o)
            for c in list(o.users_collection):
                if c != coll:
                    c.objects.unlink(o)
            if coll not in o.users_collection:
                coll.objects.link(o)
        else:
            bpy.data.objects.remove(o, do_unlink=True)
    return meshes


def _ensure_smooth(objs, crease_deg):
    """GLB 无法线时（导入后整块平直着色），用 Smooth by Angle 恢复（只写锐边属性，不动顶点）。"""
    need = [o for o in objs if o.type == "MESH" and not o.data.has_custom_normals
            and len(o.data.polygons) and not any(p.use_smooth for p in o.data.polygons[:64])]
    if not need:
        return 0
    try:
        with bpy.context.temp_override(selected_editable_objects=need, selected_objects=need,
                                       active_object=need[0], object=need[0]):
            bpy.ops.object.shade_smooth_by_angle(angle=math.radians(crease_deg), keep_sharp_edges=True)
    except Exception as e:  # 运算符不可用时退化为整体平滑
        log("shade_smooth_by_angle 不可用（%s），改用整体平滑" % e, "WARN")
        for o in need:
            o.data.shade_smooth()
    return len(need)


def _assign_ids(meshes, path, args, label):
    """返回 {id: [obj]}，并把 ID 写入对象自定义属性 twin_id。"""
    out, miss = {}, []
    if args.id_source in ("auto", "name"):
        for o in meshes:
            pid = object_part_id(o, args.id_regex)
            if pid is None:
                miss.append(o)
            else:
                out.setdefault(pid, []).append(o)
    use_order = args.id_source == "order" or (
        args.id_source == "auto" and label == "base" and len(out) < 0.6 * max(1, len(meshes)))
    if use_order:
        # 兜底：按 GLB 节点顺序（仅网格节点，1 起）映射，适配“零件序号即 ID”的打包方式
        table = [t for t in glb_node_table(path) if t[3]]
        byname = {}
        for o in meshes:
            byname.setdefault(o.name.split(".")[0], []).append(o)
        out, miss = {}, []
        for k, (_, nm, extras, _) in enumerate(table, start=1):
            pid = None
            for key in PROP_KEYS:
                if key in extras:
                    try:
                        pid = int(extras[key])
                    except (TypeError, ValueError):
                        pid = None
                    break
            pid = pid or k
            for o in byname.get(nm[:63], []):
                out.setdefault(pid, []).append(o)
        mapped = set(x for v in out.values() for x in v)
        miss = [o for o in meshes if o not in mapped]
        log("%s: 名称中未识别到 ID，已按 GLB 节点顺序映射（%d 个）" % (label, len(out)), "WARN")
    for pid, objs in out.items():
        for o in objs:
            o["twin_id"] = pid
    return out, miss


def vertex_bbox(objs):
    """按真实顶点计算世界包围盒（母版对象不在视图层时 bound_box 可能未求值）。"""
    lo = np.full(3, 1e9)
    hi = np.full(3, -1e9)
    for o in objs:
        if o.type != "MESH" or len(o.data.vertices) == 0:
            continue
        co = np.empty(len(o.data.vertices) * 3, np.float32)
        o.data.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3).astype(np.float64)
        mw = np.array(o.matrix_world, np.float64)
        w = co @ mw[:3, :3].T + mw[:3, 3]
        lo = np.minimum(lo, w.min(0))
        hi = np.maximum(hi, w.max(0))
    return Vector(lo.tolist()), Vector(hi.tolist())


def _bbox_center(objs):
    lo, hi = vertex_bbox(objs)
    return (lo + hi) * 0.5, hi - lo


def import_masters(base_glb, detail_files, args, pm):
    ms = Masters()
    coll = bpy.data.collections.new("TW_MASTERS")
    bpy.context.scene.collection.children.link(coll)
    ms.coll = coll
    crease = float(pm.raw.get("normal_crease_deg", 30))

    meshes = _import_glb(base_glb, coll)
    ms.base, miss = _assign_ids(meshes, base_glb, args, "base")
    ms.unmapped += miss
    n_smooth = _ensure_smooth(meshes, crease) if pm.raw.get("recompute_normals", True) else 0
    tri = sum(len(o.data.polygons) for o in meshes)
    log("washer_base.glb：%d 个网格对象，识别零件 ID %d 个，未识别 %d，多边形 %d，补平滑 %d"
        % (len(meshes), len(ms.base), len(miss), tri, n_smooth))

    for fp in detail_files:
        dm = _import_glb(fp, coll)
        ids, dmiss = _assign_ids(dm, fp, args, "detail")
        # 未带 ID 的高精件：按包围盒与母版零件匹配（中心 < 3mm 且尺寸差 < 8%）
        for o in dmiss:
            c, s = _bbox_center([o])
            best, bd = None, 1e9
            for pid, objs in ms.base.items():
                bc, bs = _bbox_center(objs)
                d = (bc - c).length
                if d < bd and all(abs(a - b) <= 0.08 * max(b, 1e-3) + 1e-3 for a, b in zip(s, bs)):
                    best, bd = pid, d
            if best is not None and bd < 0.003:
                o["twin_id"] = best
                ids.setdefault(best, []).append(o)
            else:
                ms.unmapped.append(o)
                o["twin_id"] = -1
                ids.setdefault(-1, []).append(o)
        # detail/*.glb 门壳与锁舌(21,52 / 238,123)源自未旋转原始 OBJ，对齐到 washer_base 竖版门盖 -90° 基准
        for pid, c_y in ((21, pm.door_y["upper"]), (52, pm.door_y["upper"]),
                         (238, pm.door_y["lower"]), (123, pm.door_y["lower"])):
            if pid in ids:
                m_door = rot_about(p2b((0.0, float(c_y), 0.0)), p2b((0, 0, 1)), -90.0)
                for o in ids[pid]:
                    o.matrix_world = m_door @ o.matrix_world
        _ensure_smooth(dm, crease) if pm.raw.get("recompute_normals", True) else None
        ms.detail[fp] = ids
        log("detail %s：%d 对象 → 替换零件 %s" % (os.path.basename(fp), len(dm),
                                            sorted(k for k in ids if k >= 0)))
    return ms


# =============================================================================
# 5. 材质库（Blender 4.2 Principled BSDF 插槽名严格对齐）
# =============================================================================
def _set(node, name, value):
    sock = node.inputs.get(name)
    if sock is None:
        log("Principled 插槽缺失: %s" % name, "WARN")
        return
    sock.default_value = value


def _new_mat(name):
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (600, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (300, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    return m, nt, bsdf


def mat_paint(color):
    m, nt, b = _new_mat("TW_paint_%s" % color)
    P = PAINT[color]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.location = (-900, 0)
    if color == "grey":
        _set(b, "Base Color", P["base"] + (1.0,))
        _set(b, "Metallic", P["metallic"])
        _set(b, "Specular IOR Level", 0.5)
        _set(b, "Specular Tint", P["spec_tint"] + (1.0,))
        _set(b, "Coat Weight", P["coat"])
        _set(b, "Coat Roughness", P["coat_rough"])
        _set(b, "Coat IOR", P["coat_ior"])
        # 微粒粗糙度：0.22–0.26 低频起伏（避免整面均匀“塑料感”）
        nz = nt.nodes.new("ShaderNodeTexNoise")
        nz.location = (-600, 150)
        nz.inputs["Scale"].default_value = 2600.0
        nz.inputs["Detail"].default_value = 2.0
        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.location = (-350, 150)
        mr.inputs["From Min"].default_value = 0.30
        mr.inputs["From Max"].default_value = 0.70
        mr.inputs["To Min"].default_value = P["rough_lo"]
        mr.inputs["To Max"].default_value = P["rough_hi"]
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        nt.links.new(nz.outputs["Fac"], mr.inputs["Value"])
        nt.links.new(mr.outputs["Result"], b.inputs["Roughness"])
        # 清漆下金属微片：只扰动底层法线，Coat Normal 保持光滑（真实清漆结构）
        vr = nt.nodes.new("ShaderNodeTexVoronoi")
        vr.location = (-600, -150)
        vr.inputs["Scale"].default_value = P["flake_scale"]
        bump = nt.nodes.new("ShaderNodeBump")
        bump.location = (-350, -150)
        bump.inputs["Strength"].default_value = P["flake_strength"]
        bump.inputs["Distance"].default_value = 0.00005
        nt.links.new(tc.outputs["Object"], vr.inputs["Vector"])
        nt.links.new(vr.outputs["Distance"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    else:
        _set(b, "Metallic", P["metallic"])
        _set(b, "Roughness", P["rough"])
        _set(b, "Specular IOR Level", 0.5)
        _set(b, "Coat Weight", P["coat"])
        _set(b, "Coat Roughness", P["coat_rough"])
        _set(b, "Coat IOR", P["coat_ior"])
        _set(b, "Sheen Weight", P["sheen"])
        _set(b, "Sheen Roughness", P["sheen_rough"])
        _set(b, "Sheen Tint", P["sheen_tint"] + (1.0,))
        # 珠光：掠射角基色轻微偏冷（Layer Weight Facing 驱动）
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.location = (-600, 100)
        lw.inputs["Blend"].default_value = 0.35
        mix = nt.nodes.new("ShaderNodeMix")
        mix.data_type = "RGBA"
        mix.location = (-300, 100)
        mix.inputs["A"].default_value = P["base"] + (1.0,)
        mix.inputs["B"].default_value = P["pearl"] + (1.0,)
        nt.links.new(lw.outputs["Facing"], mix.inputs["Factor"])
        nt.links.new(mix.outputs["Result"], b.inputs["Base Color"])
    m["twin_role"] = "paint_" + color
    return m


def mat_simple(name, **kw):
    m, nt, b = _new_mat(name)
    for k, v in kw.items():
        _set(b, k, v)
    return m


def mat_steel_diamond(name, pivot, radius=0.0952):
    """12 mm 菱形压纹不锈钢：纹理坐标取自内桶枢轴 → 纹理随桶同步转动；周向 50 格无缝。"""
    m, nt, b = _new_mat(name)
    _set(b, "Base Color", (0.63, 0.63, 0.64, 1.0))
    _set(b, "Metallic", 1.0)
    _set(b, "Roughness", 0.16)
    _set(b, "Anisotropic", 0.35)
    tc = nt.nodes.new("ShaderNodeTexCoord")
    tc.object = pivot
    tc.location = (-1500, 0)
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    sep.location = (-1300, 0)
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    n_cells = max(8, int(round(2 * math.pi * radius / 0.012)))
    pitch = 2 * math.pi * radius / n_cells

    def mnode(op, a=None, bval=None, loc=(0, 0)):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = op
        n.location = loc
        if bval is not None:
            n.inputs[1].default_value = bval
        if a is not None:
            n.inputs[0].default_value = a
        return n

    at = mnode("ARCTAN2", loc=(-1100, 100))
    nt.links.new(sep.outputs["Y"], at.inputs[0])
    nt.links.new(sep.outputs["X"], at.inputs[1])
    u = mnode("MULTIPLY", bval=radius / pitch, loc=(-900, 100))
    nt.links.new(at.outputs[0], u.inputs[0])
    v = mnode("MULTIPLY", bval=1.0 / pitch, loc=(-900, -100))
    nt.links.new(sep.outputs["Z"], v.inputs[0])
    s_add = mnode("ADD", loc=(-700, 100))
    s_sub = mnode("SUBTRACT", loc=(-700, -100))
    for n in (s_add, s_sub):
        nt.links.new(u.outputs[0], n.inputs[0])
        nt.links.new(v.outputs[0], n.inputs[1])
    tri = []
    for i, src in enumerate((s_add, s_sub)):
        fr = mnode("FRACT", loc=(-500, 100 - 200 * i))
        nt.links.new(src.outputs[0], fr.inputs[0])
        sb = mnode("SUBTRACT", bval=0.5, loc=(-350, 100 - 200 * i))
        nt.links.new(fr.outputs[0], sb.inputs[0])
        ab = mnode("ABSOLUTE", loc=(-200, 100 - 200 * i))
        nt.links.new(sb.outputs[0], ab.inputs[0])
        tri.append(ab)
    mx = mnode("MAXIMUM", loc=(-50, 0))
    nt.links.new(tri[0].outputs[0], mx.inputs[0])
    nt.links.new(tri[1].outputs[0], mx.inputs[1])
    h = mnode("SUBTRACT", a=0.5, loc=(100, 0))
    nt.links.new(mx.outputs[0], h.inputs[1])
    bump = nt.nodes.new("ShaderNodeBump")
    bump.location = (200, -250)
    bump.inputs["Strength"].default_value = 0.55
    bump.inputs["Distance"].default_value = 0.0012
    nt.links.new(h.outputs[0], bump.inputs["Height"])
    nt.links.new(bump.outputs["Normal"], b.inputs["Normal"])
    return m


def mat_panel(name, image_path, strength):
    """彩屏：Transparent + Emission 相加 —— 透光显示叠在钢琴黑玻璃上，黑底处完全透明，无照片倒影。"""
    m = bpy.data.materials.get(name)
    if m:
        bpy.data.materials.remove(m)
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    img = bpy.data.images.load(image_path, check_existing=False)
    img.colorspace_settings.name = "sRGB"
    tex = nt.nodes.new("ShaderNodeTexImage")
    tex.image = img
    tex.interpolation = "Cubic"
    tex.extension = "CLIP"
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Strength"].default_value = strength
    tr = nt.nodes.new("ShaderNodeBsdfTransparent")
    add = nt.nodes.new("ShaderNodeAddShader")
    nt.links.new(tex.outputs["Color"], em.inputs["Color"])
    nt.links.new(tr.outputs[0], add.inputs[0])
    nt.links.new(em.outputs[0], add.inputs[1])
    nt.links.new(add.outputs[0], out.inputs["Surface"])
    return m


class MaterialLib:
    def __init__(self):
        self.cache = {}

    def reset_view(self):
        """菱形压纹材质绑定的是本视图的内桶枢轴对象，换视图前清除。"""
        for key in [k for k in self.cache if k[0] == "steel_diamond"]:
            m = self.cache.pop(key)
            if m and m.users == 0:
                bpy.data.materials.remove(m)

    def get(self, role, color, pivot=None):
        key = (role, color if role in ("body", "lifter") else None, pivot.name if pivot else None)
        if key in self.cache:
            return self.cache[key]
        if role in ("body", "lifter"):
            m = self.cache.get(("body", color, None)) or mat_paint(color)   # 提升筋 = 同一机身漆材质
            self.cache[("body", color, None)] = m
        elif role == "steel_diamond":
            m = mat_steel_diamond("TW_steel_diamond_%s_%d" % (pivot.name if pivot else "static",
                                                               len(self.cache)), pivot)
        elif role == "steel_polished":
            m = mat_simple("TW_steel_polished", **{"Base Color": (0.66, 0.66, 0.67, 1), "Metallic": 1.0,
                                                   "Roughness": 0.07, "Anisotropic": 0.25})
        elif role == "screw":
            m = mat_simple("TW_screw", **{"Base Color": (0.56, 0.57, 0.58, 1), "Metallic": 1.0,
                                          "Roughness": 0.28})
        elif role == "glass":
            m = mat_simple("TW_piano_black_glass", **{"Base Color": (0.004, 0.004, 0.005, 1),
                                                      "Metallic": 0.0, "Roughness": 0.015, "IOR": 1.52,
                                                      "Specular IOR Level": 0.6, "Coat Weight": 1.0,
                                                      "Coat Roughness": 0.0})
        elif role == "rubber":
            m = mat_simple("TW_rubber", **{"Base Color": (0.018, 0.018, 0.02, 1), "Roughness": 0.62,
                                           "Specular IOR Level": 0.35, "Sheen Weight": 0.2})
        elif role == "clear":
            m = mat_simple("TW_clear_latch", **{"Base Color": (0.95, 0.97, 1.0, 1), "Roughness": 0.12,
                                                "IOR": 1.49, "Transmission Weight": 1.0})
        elif role == "chrome":
            m = mat_simple("TW_chrome", **{"Base Color": (0.92, 0.92, 0.93, 1), "Metallic": 1.0,
                                           "Roughness": 0.04})
        else:  # internal
            m = mat_simple("TW_internal", **{"Base Color": (0.08, 0.08, 0.085, 1), "Roughness": 0.55})
        self.cache[key] = m
        return m


def assign_material(obj, mat):
    if len(obj.material_slots) == 0:
        obj.data.materials.append(None)        # 仅新增材质槽，不改几何
    for slot in obj.material_slots:
        slot.link = "OBJECT"
        slot.material = mat


# =============================================================================
# 6. 13 cm 圆形触控彩屏贴图（numpy SDF 高精绘制 + Blender 字形渲染中文标签 + 实拍抠底）
# =============================================================================
SEG = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd",
       "6": "afgedc", "7": "abc", "8": "abcdefg", "9": "abcdfg", "E": "afged", "n": "ceg",
       "H": "bcefg", "h": "cefg", "r": "eg", "o": "cdeg", "-": "g", "P": "abefg", "A": "abcefg",
       "F": "aefg", "d": "bcdeg", "b": "cdefg", "C": "adef", "U": "bcdef", "L": "def", " ": ""}

PROGRAMS = [  # key, 标签, 位置, 配色（sRGB）
    ("std", "标准", (-0.600, -0.030), ((1.0, 0.35, 0.55), (0.35, 0.75, 1.0), (1.0, 0.85, 0.30))),
    ("quick", "快洗", (-0.360, -0.030), ((0.30, 0.62, 1.0), (0.85, 0.95, 1.0), (0.18, 0.40, 0.90))),
    ("heat", "加热", (-0.120, -0.030), ((1.0, 0.70, 0.25), (1.0, 0.90, 0.60), (0.95, 0.45, 0.15))),
    ("stain", "顽渍", (0.120, -0.030), ((0.70, 0.55, 1.0), (0.95, 0.92, 1.0), (0.45, 0.35, 0.95))),
    ("spin", "单脱", (0.360, -0.030), ((0.40, 0.85, 1.0), (1.0, 0.70, 0.85), (0.60, 0.75, 1.0))),
    ("clean", "洁桶", (0.600, -0.030), ((0.85, 0.88, 0.92), (0.55, 0.60, 0.70), (1.0, 1.0, 1.0))),
]
ROW2 = [
    ("prog", "程序", (-0.450, -0.355), ((0.25, 0.50, 1.0), (0.80, 0.90, 1.0), (0.20, 0.30, 0.75))),
    ("start", "启动", (-0.150, -0.355), ((0.25, 0.45, 1.0), (0.70, 0.85, 1.0), (0.15, 0.30, 0.85))),
    ("dry", "单烘", (0.150, -0.355), ((0.55, 0.80, 1.0), (0.95, 0.97, 1.0), (0.35, 0.55, 0.85))),
    ("adjust", "调节", (0.450, -0.355), None),
]
CHIPS = [  # key, 文本行, x
    ("nodoor", ("严禁", "开门"), -0.520),
    ("washing", ("清洗", "中"), -0.260),
    ("lock", None, 0.000),
    ("drying", ("烘干", "中"), 0.260),
    ("okdoor", ("可以", "开门"), 0.520),
]
CHIP_Y = 0.225
CHIP_COLORS = {"nodoor": (1.0, 0.22, 0.20), "okdoor": (0.25, 0.95, 0.45), "washing": (1, 1, 1),
               "drying": (1, 1, 1), "lock": (1, 1, 1)}


class PanelPainter:
    def __init__(self, n, font_path, outdir, device_cfg):
        self.n = int(n)
        lin = ((np.arange(self.n, dtype=np.float32) + 0.5) / self.n) * 2.0 - 1.0
        self.xs = lin
        self.ys = -lin
        self.px = 2.0 / self.n
        self.font_path = font_path
        self.outdir = outdir
        self.device_cfg = device_cfg
        self.label_status = "pending"

    # ---------- 基础 SDF 绘制 ----------
    def _win(self, x0, x1, y0, y1):
        n = self.n
        c0 = max(0, int((x0 + 1) / 2 * n) - 2)
        c1 = min(n, int((x1 + 1) / 2 * n) + 3)
        r0 = max(0, int((1 - y1) / 2 * n) - 2)
        r1 = min(n, int((1 - y0) / 2 * n) + 3)
        return (slice(r0, r1), slice(c0, c1)), self.xs[c0:c1][None, :], self.ys[r0:r1][:, None]

    def stamp(self, cv, bbox, sdf, color, k=1.0):
        sl, X, Y = self._win(*bbox)
        if X.size == 0 or Y.size == 0:
            return
        d = sdf(X, Y) + 0.0 * X + 0.0 * Y
        cov = np.clip(0.5 - d / self.px, 0.0, 1.0)
        col = np.asarray(color, np.float32) * k
        np.maximum(cv[sl], cov[..., None] * col, out=cv[sl])

    @staticmethod
    def sd_circle(cx, cy, r):
        return lambda X, Y: np.hypot(X - cx, Y - cy) - r

    @staticmethod
    def sd_ring(cx, cy, r, w):
        return lambda X, Y: np.abs(np.hypot(X - cx, Y - cy) - r) - w * 0.5

    @staticmethod
    def sd_arc(cx, cy, r, w, a_mid, a_half):
        def f(X, Y):
            dr = np.abs(np.hypot(X - cx, Y - cy) - r) - w * 0.5
            a = np.arctan2(Y - cy, X - cx)
            da = np.abs((a - a_mid + np.pi) % (2 * np.pi) - np.pi)
            return np.maximum(dr, (da - a_half) * r)
        return f

    @staticmethod
    def sd_seg(ax, ay, bx, by, r):
        def f(X, Y):
            pax, pay = X - ax, Y - ay
            bax, bay = bx - ax, by - ay
            h = np.clip((pax * bax + pay * bay) / max(bax * bax + bay * bay, 1e-12), 0.0, 1.0)
            return np.hypot(pax - bax * h, pay - bay * h) - r
        return f

    @staticmethod
    def sd_rbox(cx, cy, hw, hh, rr):
        def f(X, Y):
            qx = np.abs(X - cx) - (hw - rr)
            qy = np.abs(Y - cy) - (hh - rr)
            return (np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) +
                    np.minimum(np.maximum(qx, qy), 0) - rr)
        return f

    @staticmethod
    def sd_tri(p0, p1, p2):
        area = (p1[0] - p0[0]) * (p2[1] - p0[1]) - (p2[0] - p0[0]) * (p1[1] - p0[1])
        pts = (p0, p1, p2) if area < 0 else (p0, p2, p1)     # 统一为顺时针点序

        def f(X, Y):
            d = None
            for i in range(3):
                ax, ay = pts[i]
                bx, by = pts[(i + 1) % 3]
                ex, ey = bx - ax, by - ay
                ln = math.hypot(ex, ey)
                nx, ny = -ey / ln, ex / ln          # 顺时针点序的外法线
                s = (X - ax) * nx + (Y - ay) * ny
                d = s if d is None else np.maximum(d, s)
            return d
        return f

    def seg(self, cv, ax, ay, bx, by, r, col, k=1.0):
        pad = r + 3 * self.px
        self.stamp(cv, (min(ax, bx) - pad, max(ax, bx) + pad, min(ay, by) - pad, max(ay, by) + pad),
                   self.sd_seg(ax, ay, bx, by, r), col, k)

    # ---------- 部件 ----------
    def ring(self, cv, k=1.0):
        r, w = RING_R_NORM, 0.030
        gap = math.radians(2.4)
        quarter = math.pi / 4
        for i in range(4):                  # 四段弧：缺口位于 12 / 3 / 6 / 9 点
            mid = quarter + i * math.pi / 2
            self.stamp(cv, (-1, 1, -1, 1), self.sd_arc(0, 0, r, w, mid, quarter - gap), (1, 1, 1), 0.95 * k)
        for a in (0, math.pi / 2, math.pi, 1.5 * math.pi):   # 缺口外侧刻度
            ca, sa = math.cos(a), math.sin(a)
            self.seg(cv, ca * 0.905, sa * 0.905, ca * 0.94, sa * 0.94, 0.008, (1, 1, 1), 0.7 * k)

    def digit(self, cv, ch, cx, cy, w=0.17, h=0.30, t=0.021, k=1.0):
        on = SEG.get(ch, "")
        g = t * 1.35
        hw, hh = w / 2, h / 2
        segs = {
            "a": (-hw + g, hh, hw - g, hh), "d": (-hw + g, -hh, hw - g, -hh), "g": (-hw + g, 0, hw - g, 0),
            "b": (hw, hh - g, hw, g), "c": (hw, -g, hw, -hh + g),
            "f": (-hw, hh - g, -hw, g), "e": (-hw, -g, -hw, -hh + g),
        }
        for s in on:
            ax, ay, bx, by = segs[s]
            self.seg(cv, cx + ax, cy + ay, cx + bx, cy + by, t, (1, 1, 1), k)

    def digits(self, cv, state):
        cy = 0.505
        xs = (-0.305, 0.045, 0.290)
        for ch, x in zip(state["cells"], xs):
            self.digit(cv, ch, x, cy)
        if state["colon"]:
            for dy in (0.065, -0.065):
                self.stamp(cv, (-0.16, -0.10, cy + dy - 0.03, cy + dy + 0.03),
                           self.sd_circle(-0.130, cy + dy, 0.020), (1, 1, 1))

    def orb(self, cv, cx, cy, r, pal, k):
        sl, X, Y = self._win(cx - r - 0.01, cx + r + 0.01, cy - r - 0.01, cy + r + 0.01)
        dx, dy = X - cx, Y - cy
        rr = np.hypot(dx, dy) / r
        cov = np.clip(0.5 - (np.hypot(dx, dy) - r) / self.px, 0, 1)
        ang = (np.arctan2(dy, dx) + np.pi) / (2 * np.pi)
        c1, c2, c3 = (np.asarray(c, np.float32) for c in pal)
        t = 0.5 + 0.5 * np.sin(ang * 2 * np.pi * 2 + rr * 3.2)
        col = c1 * t[..., None] + c3 * (1 - t)[..., None]
        col = col * (1 - 0.45 * np.clip(rr, 0, 1) ** 2)[..., None]
        hl = np.exp(-(((dx + 0.35 * r) ** 2 + (dy - 0.38 * r) ** 2) / (0.09 * r * r)))
        col = col + c2 * (0.65 * hl)[..., None]
        np.maximum(cv[sl], np.clip(col, 0, 1) * (cov * k)[..., None], out=cv[sl])
        # 外圈细描边
        self.stamp(cv, (cx - r - 0.02, cx + r + 0.02, cy - r - 0.02, cy + r + 0.02),
                   self.sd_ring(cx, cy, r + 0.009, 0.004), (0.85, 0.9, 1.0), 0.55 * k)

    def glyph(self, cv, key, cx, cy, r, k):
        W = (1, 1, 1)
        t = 0.0065
        if key == "std":
            self.stamp(cv, (cx - r, cx + r, cy - r, cy + r), self.sd_circle(cx, cy - 0.15 * r, 0.30 * r), W, 0.9 * k)
            self.stamp(cv, (cx - r, cx + r, cy - r, cy + r),
                       self.sd_tri((cx, cy + 0.55 * r), (cx + 0.26 * r, cy - 0.05 * r), (cx - 0.26 * r, cy - 0.05 * r)),
                       W, 0.9 * k)
        elif key in ("quick", "heat", "dry"):
            n = 3
            for i in range(n):
                off = (i - 1) * 0.32 * r
                pts = []
                for j in range(9):
                    s = -0.5 + j / 8.0
                    if key == "heat":
                        pts.append((cx + off + 0.10 * r * math.sin(s * 2 * math.pi * 1.5), cy + s * 1.1 * r))
                    else:
                        pts.append((cx + s * 1.1 * r, cy + off + 0.08 * r * math.sin(s * 2 * math.pi * 1.5)))
                for (ax, ay), (bx, by) in zip(pts[:-1], pts[1:]):
                    self.seg(cv, ax, ay, bx, by, t, W, 0.9 * k)
        elif key == "stain":
            for a in (0.0, math.pi / 2):
                ca, sa = math.cos(a), math.sin(a)
                self.seg(cv, cx - ca * 0.55 * r, cy - sa * 0.55 * r, cx + ca * 0.55 * r, cy + sa * 0.55 * r, t * 1.2, W, k)
            for a in (math.pi / 4, 3 * math.pi / 4):
                ca, sa = math.cos(a), math.sin(a)
                self.seg(cv, cx - ca * 0.3 * r, cy - sa * 0.3 * r, cx + ca * 0.3 * r, cy + sa * 0.3 * r, t * 0.8, W, k)
        elif key == "spin":
            self.stamp(cv, (cx - r, cx + r, cy - r, cy + r), self.sd_arc(cx, cy, 0.55 * r, 2 * t, 0.6, 1.9), W, 0.9 * k)
            self.stamp(cv, (cx - r, cx + r, cy - r, cy + r), self.sd_arc(cx, cy, 0.28 * r, 2 * t, 3.7, 1.9), W, 0.9 * k)
        elif key == "clean":
            self.stamp(cv, (cx - r, cx + r, cy - r, cy + r), self.sd_ring(cx, cy, 0.52 * r, 2 * t), W, 0.9 * k)
            self.stamp(cv, (cx - r, cx + r, cy - r, cy + r), self.sd_circle(cx, cy, 0.14 * r), W, 0.9 * k)
        elif key == "prog":
            self.stamp(cv, (cx - r, cx + r, cy - r, cy + r), self.sd_ring(cx, cy, 0.40 * r, 2 * t), W, 0.9 * k)
            for i in range(6):
                a = i * math.pi / 3
                self.stamp(cv, (cx - r, cx + r, cy - r, cy + r),
                           self.sd_circle(cx + math.cos(a) * 0.62 * r, cy + math.sin(a) * 0.62 * r, 0.08 * r), W, 0.9 * k)
        elif key == "start":
            self.stamp(cv, (cx - r, cx + r, cy - r, cy + r),
                       self.sd_tri((cx - 0.38 * r, cy + 0.38 * r), (cx + 0.12 * r, cy), (cx - 0.38 * r, cy - 0.38 * r)),
                       W, 0.95 * k)
            for dx in (0.25, 0.42):
                self.seg(cv, cx + dx * r, cy - 0.34 * r, cx + dx * r, cy + 0.34 * r, t, W, 0.95 * k)

    def chips(self, cv, state, labels):
        for key, lines, x in CHIPS:
            lit = key in state["chips"]
            col = CHIP_COLORS[key]
            self.stamp(cv, (x - 0.13, x + 0.13, CHIP_Y - 0.10, CHIP_Y + 0.10),
                       lambda X, Y, x=x: np.abs(self.sd_rbox(x, CHIP_Y, 0.105, 0.078, 0.025)(X, Y)) - 0.0025,
                       (0.75, 0.78, 0.82), 0.55 if lit else 0.30)
            k = 1.0 if lit else 0.18
            if key == "lock":
                self.stamp(cv, (x - 0.06, x + 0.06, CHIP_Y - 0.06, CHIP_Y + 0.01),
                           lambda X, Y, x=x: np.abs(self.sd_rbox(x, CHIP_Y - 0.022, 0.036, 0.030, 0.008)(X, Y)) - 0.004,
                           col, k)
                self.stamp(cv, (x - 0.05, x + 0.05, CHIP_Y, CHIP_Y + 0.07),
                           self.sd_arc(x, CHIP_Y + 0.010, 0.024, 0.008, math.pi / 2, math.pi / 2), col, k)
            else:
                labels.append({"text": lines[0], "x": x, "y": CHIP_Y + 0.030, "size": 0.052, "color": col, "k": k})
                labels.append({"text": lines[1], "x": x, "y": CHIP_Y - 0.035, "size": 0.052, "color": col, "k": k})

    def programs(self, cv, state, labels):
        hi = state.get("program")
        for key, text, (x, y), pal in PROGRAMS + ROW2:
            k = 1.0 if (hi is None or key == hi) else 0.55
            r = 0.062
            # 底框（参考稿中的按键分区线，极弱）
            self.stamp(cv, (x - 0.12, x + 0.12, y - 0.15, y + 0.10),
                       lambda X, Y, x=x, y=y: np.abs(self.sd_rbox(x, y - 0.035, 0.100, 0.112, 0.022)(X, Y)) - 0.002,
                       (0.6, 0.65, 0.7), 0.22)
            if key == hi:     # 当前程序：外发光环
                self.stamp(cv, (x - 0.11, x + 0.11, y - 0.11, y + 0.11), self.sd_ring(x, y, r + 0.028, 0.006),
                           (0.55, 0.85, 1.0), 1.0)
            if pal is None:   # 调节：+ / −
                self.seg(cv, x - 0.075, y, x - 0.015, y, 0.007, (1, 1, 1), k)
                self.seg(cv, x - 0.045, y - 0.030, x - 0.045, y + 0.030, 0.007, (1, 1, 1), k)
                self.seg(cv, x + 0.020, y, x + 0.075, y, 0.007, (1, 1, 1), k)
            else:
                self.orb(cv, x, y, r, pal, k)
                self.glyph(cv, key, x, y, r, k)
            labels.append({"text": text, "x": x, "y": y - 0.115, "size": 0.058, "color": (1, 1, 1), "k": 0.95 * k})

    def bottom(self, cv, state, labels):
        # Wi-Fi
        x, y = -0.300, -0.640
        for i, rr in enumerate((0.030, 0.055, 0.080)):
            self.stamp(cv, (x - 0.1, x + 0.1, y - 0.02, y + 0.1),
                       self.sd_arc(x, y - 0.03, rr, 0.010, math.pi / 2, 0.70), (1, 1, 1), 0.9)
        self.stamp(cv, (x - 0.02, x + 0.02, y - 0.05, y - 0.01), self.sd_circle(x, y - 0.030, 0.009), (1, 1, 1), 0.9)
        # 电源（红）
        x, y = 0.0, -0.655
        red = (1.0, 0.13, 0.12)
        self.stamp(cv, (x - 0.1, x + 0.1, y - 0.1, y + 0.1), self.sd_ring(x, y, 0.082, 0.004), (0.6, 0.6, 0.65), 0.35)
        self.stamp(cv, (x - 0.07, x + 0.07, y - 0.07, y + 0.07),
                   self.sd_arc(x, y, 0.046, 0.011, -math.pi / 2, math.radians(140)), red, 1.0)
        self.seg(cv, x, y + 0.005, x, y + 0.058, 0.0065, red, 1.0)
        # 状态签（托管 / 杀菌）
        for (l1, l2), cx in ((("托管", "中"), 0.250), (("杀菌", "中"), 0.420)):
            cy = -0.600
            self.stamp(cv, (cx - 0.1, cx + 0.1, cy - 0.1, cy + 0.1),
                       lambda X, Y, cx=cx, cy=cy: np.abs(self.sd_rbox(cx, cy, 0.072, 0.064, 0.02)(X, Y)) - 0.0022,
                       (0.75, 0.78, 0.82), 0.28)
            labels.append({"text": l1, "x": cx, "y": cy + 0.024, "size": 0.044, "color": (1, 1, 1), "k": 0.22})
            labels.append({"text": l2, "x": cx, "y": cy - 0.030, "size": 0.044, "color": (1, 1, 1), "k": 0.22})

    # ---------- 中文标签：Blender 字形引擎 + 正交 Cycles 小渲染（无需 PIL / 系统字体） ----------
    def _font(self):
        cands = []
        if self.font_path:
            cands.append(self.font_path)
        cands.append(os.path.join(bpy.utils.resource_path("LOCAL"), "datafiles", "fonts", "Noto Sans CJK Regular.woff2"))
        cands += ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                  "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
                  "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
                  "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf"]
        for c in cands:
            if c and os.path.isfile(c):
                try:
                    return bpy.data.fonts.load(c, check_existing=True)
                except Exception as e:
                    log("字体加载失败 %s: %s" % (c, e), "WARN")
        return None

    def render_labels(self, labels, tag):
        font = self._font()
        if font is None:
            self.label_status = "skipped: 无可用 CJK 字体"
            log("未找到 CJK 字体，彩屏仅绘制图形（可用 --font 指定）", "WARN")
            return None
        main = bpy.context.window.scene if bpy.context.window else bpy.context.scene
        sc = bpy.data.scenes.new("TW_LABELS_" + tag)
        try:
            mats = {}
            for i, L in enumerate(labels):
                if L["k"] <= 0.01:
                    continue
                cu = bpy.data.curves.new("lab%d" % i, "FONT")
                cu.body = L["text"]
                cu.font = font
                cu.align_x = "CENTER"
                cu.align_y = "CENTER"
                cu.size = L["size"] * 1.62
                ob = bpy.data.objects.new("lab%d" % i, cu)
                ob.location = (L["x"], L["y"], 0.0)
                sc.collection.objects.link(ob)
                col = tuple(min(1.0, c * L["k"]) for c in L["color"])
                key = tuple(round(c, 3) for c in col)
                if key not in mats:
                    m = bpy.data.materials.new("TW_lab_%d" % len(mats))
                    m.use_nodes = True
                    nt = m.node_tree
                    nt.nodes.clear()
                    em = nt.nodes.new("ShaderNodeEmission")
                    em.inputs["Color"].default_value = srgb_to_linear(key) + (1.0,)
                    out = nt.nodes.new("ShaderNodeOutputMaterial")
                    nt.links.new(em.outputs[0], out.inputs[0])
                    mats[key] = m
                cu.materials.append(mats[key])
            cd = bpy.data.cameras.new("lab_cam")
            cd.type = "ORTHO"
            cd.ortho_scale = 2.0
            cam = bpy.data.objects.new("lab_cam", cd)
            cam.location = (0, 0, 5)
            sc.collection.objects.link(cam)
            sc.camera = cam
            w = bpy.data.worlds.new("lab_world")
            w.use_nodes = True
            w.node_tree.nodes["Background"].inputs["Strength"].default_value = 0.0
            sc.world = w
            sc.render.engine = "CYCLES"
            sc.cycles.device = self.device_cfg
            sc.cycles.samples = 24
            sc.cycles.use_denoising = False
            sc.cycles.use_adaptive_sampling = False
            sc.render.resolution_x = self.n
            sc.render.resolution_y = self.n
            sc.render.resolution_percentage = 100
            sc.render.film_transparent = False
            sc.view_settings.view_transform = "Standard"
            sc.view_settings.look = "None"
            sc.render.image_settings.file_format = "PNG"
            sc.render.image_settings.color_mode = "RGB"
            path = os.path.join(self.outdir, "_labels_%s.png" % tag)
            sc.render.filepath = path
            with bpy.context.temp_override(scene=sc):
                bpy.ops.render.render(write_still=True, scene=sc.name)
            arr = load_png_array(path)
            os.remove(path)
            self.label_status = "ok (%s)" % font.name
            return arr[..., :3]
        finally:
            for o in list(sc.collection.objects):
                data = o.data
                bpy.data.objects.remove(o, do_unlink=True)
                if data is not None and data.users == 0:
                    if isinstance(data, bpy.types.Curve):
                        bpy.data.curves.remove(data)
                    elif isinstance(data, bpy.types.Camera):
                        bpy.data.cameras.remove(data)
            bpy.data.scenes.remove(sc)
            if bpy.context.window:
                bpy.context.window.scene = main

    @staticmethod
    def _blur(a, r):
        if r < 1:
            return a
        for ax in (0, 1):
            c = np.cumsum(np.pad(a, [(r + 1, r) if i == ax else (0, 0) for i in range(a.ndim)], mode="edge"),
                          axis=ax, dtype=np.float64)
            hi = np.take(c, np.arange(2 * r + 1, c.shape[ax]), axis=ax)
            lo = np.take(c, np.arange(0, c.shape[ax] - 2 * r - 1), axis=ax)
            a = ((hi - lo) / (2 * r + 1)).astype(np.float32)
        return a

    def paint(self, state_key):
        st = PANEL_STATES[state_key]
        cv = np.zeros((self.n, self.n, 3), np.float32)
        labels = []
        self.ring(cv)
        self.digits(cv, st)
        self.chips(cv, st, labels)
        self.programs(cv, st, labels)
        self.bottom(cv, st, labels)
        lab = self.render_labels(labels, state_key)
        if lab is not None and lab.shape[:2] == cv.shape[:2]:
            np.maximum(cv, lab, out=cv)
        # LED 透光柔辉（缩小 → 盒式模糊 ×2 → 放大回加）
        f = 4
        small = cv[::f, ::f]
        g = self._blur(self._blur(small, max(1, self.n // 400)), max(1, self.n // 400))
        g = np.repeat(np.repeat(g, f, axis=0), f, axis=1)[: self.n, : self.n]
        cv = np.clip(cv + 0.28 * g, 0, 1)
        return self._mask(cv)

    def _mask(self, cv):
        X = self.xs[None, :]
        Y = self.ys[:, None]
        rr = np.hypot(X, Y)
        cv *= np.clip((0.995 - rr) / (3 * self.px), 0, 1)[..., None]
        return cv

    # ---------- 实拍彩屏：找环 → 圆拟合 → 归一 → 抠底 → 去两侧黄点 ----------
    def from_photo(self, path, rot_deg):
        arr = load_png_array(path)[..., :3]
        h, w = arr.shape[:2]
        lum = arr.max(-1)
        chroma = arr.max(-1) - arr.min(-1)
        ys, xs = np.nonzero((lum > 0.80) & (chroma < 0.22))
        if len(xs) < 400:
            cx, cy, R = w / 2.0, h / 2.0, 0.45 * min(w, h)
            log("实拍彩屏：亮环像素不足，按画面中心裁切", "WARN")
        else:
            cx, cy = float(np.median(xs)), float(np.median(ys))
            for _ in range(3):   # Kasa 代数圆拟合 + 离群剔除
                d = np.hypot(xs - cx, ys - cy)
                rm = np.median(d)
                keep = np.abs(d - rm) < 0.12 * rm
                xk, yk = xs[keep].astype(np.float64), ys[keep].astype(np.float64)
                A = np.stack([xk, yk, np.ones_like(xk)], 1)
                bb = xk ** 2 + yk ** 2
                sol = np.linalg.lstsq(A, bb, rcond=None)[0]
                cx, cy = sol[0] / 2, sol[1] / 2
                R = math.sqrt(max(1.0, sol[2] + cx * cx + cy * cy))
        scale = R / RING_R_NORM
        n = self.n
        X = np.broadcast_to(self.xs[None, :], (n, n))
        Y = np.broadcast_to(self.ys[:, None], (n, n))
        a = math.radians(rot_deg)
        xr = X * math.cos(a) + Y * math.sin(a)
        yr = -X * math.sin(a) + Y * math.cos(a)
        sx = cx + xr * scale
        sy = cy - yr * scale
        x0 = np.clip(np.floor(sx).astype(np.int32), 0, w - 2)
        y0 = np.clip(np.floor(sy).astype(np.int32), 0, h - 2)
        fx = np.clip(sx - x0, 0, 1)[..., None]
        fy = np.clip(sy - y0, 0, 1)[..., None]
        out = (arr[y0, x0] * (1 - fx) * (1 - fy) + arr[y0, x0 + 1] * fx * (1 - fy) +
               arr[y0 + 1, x0] * (1 - fx) * fy + arr[y0 + 1, x0 + 1] * fx * fy)
        # 抠底：只保留“像自发光”的像素 —— 高亮（白环/数码/文字）或 高饱和且足够亮（彩色图标/红绿状态字），
        # 手指、机身、环境倒影等低亮低饱和内容整体压黑
        def smooth(e0, e1, x):
            t = np.clip((x - e0) / (e1 - e0), 0, 1)
            return t * t * (3 - 2 * t)
        lum = out.max(-1)
        chroma = out.max(-1) - out.min(-1)
        keep = np.maximum(smooth(0.42, 0.62, lum), smooth(0.18, 0.35, chroma) * smooth(0.25, 0.45, lum))
        bp = 0.12
        out = np.clip((out - bp) / (1 - bp), 0, 1) * keep[..., None]
        r_, g_, b_ = out[..., 0], out[..., 1], out[..., 2]
        yellow = (r_ > 0.45) & (g_ > 0.35) & (b_ < 0.55 * g_) & (np.abs(X) > 0.55) & (np.abs(Y) < 0.35)
        if yellow.any():
            yellow = self._blur(yellow.astype(np.float32), 6) > 0.02
            out[yellow] = 0.0
        self.label_status = "photo"
        return self._mask(out.astype(np.float32))


def load_png_array(path):
    """读取图片为 (H,W,4) float32，行序自上而下，值为文件内编码值（sRGB 8bit → /255）。"""
    img = bpy.data.images.load(path, check_existing=False)
    try:
        w, h = img.size
        buf = np.empty(w * h * 4, np.float32)
        img.pixels.foreach_get(buf)
        return buf.reshape(h, w, 4)[::-1].copy()
    finally:
        bpy.data.images.remove(img)


def save_png_array(arr, path):
    """arr: (H,W,3|4) float 0..1，自上而下 → 8bit PNG。"""
    h, w = arr.shape[:2]
    if arr.shape[2] == 3:
        arr = np.concatenate([arr, np.ones((h, w, 1), np.float32)], axis=2)
    img = bpy.data.images.new("tw_save", w, h, alpha=True)
    try:
        img.pixels.foreach_set(np.ascontiguousarray(arr[::-1], dtype=np.float32).ravel())
        img.filepath_raw = path
        img.file_format = "PNG"
        img.save()
    finally:
        bpy.data.images.remove(img)


# =============================================================================
# 7. 实例装配：链接副本 → parts_map 校正 → 门铰链枢轴 → 内桶同步枢轴 → 彩屏贴花 → 整机姿态
# =============================================================================
class Instance:
    def __init__(self, tag, variant, color):
        self.tag = tag
        self.variant = variant
        self.color = color
        self.root = None
        self.parts = {}            # id -> [obj]
        self.door_pivots = {}      # 'upper'/'lower' -> empty
        self.drum_pivots = {}
        self.decals = {}
        self.door_spec = {}
        self.drum_spec = {}
        self.qc = {}

    def all_objects(self):
        out = [o for v in self.parts.values() for o in v]
        out += list(self.decals.values())
        return out


def _new_empty(name, coll, size=0.03):
    e = bpy.data.objects.new(name, None)
    e.empty_display_type = "ARROWS"
    e.empty_display_size = size
    coll.objects.link(e)
    return e


def _parent_keep(child, parent, parent_world):
    child.parent = parent
    child.matrix_parent_inverse = parent_world.inverted()


def choose_sources(ms, pm, variant):
    """零件来源：detail 高精件优先（按变体选择竖/横版后壳），其余取 washer_base。"""
    v_files = set(resolve_detail(ms.asset_root, e) for e in pm.detail_list("vertical"))
    h_files = set(resolve_detail(ms.asset_root, e) for e in pm.detail_list("horizontal"))
    v_files.discard(None)
    h_files.discard(None)
    excl = (h_files - v_files) if variant == "vertical" else (v_files - h_files)
    src = {pid: ("base", objs) for pid, objs in ms.base.items()}
    for fp, ids in ms.detail.items():
        if fp in excl:
            continue
        for pid, objs in ids.items():
            if pid >= 0:
                src[pid] = (fp, objs)
            else:
                src.setdefault(-1, (fp, []))[1].extend(objs)
    return src


def build_instance(ctx, variant, color, tag, panel_states):
    pm, ms, mats, coll = ctx["pm"], ctx["ms"], ctx["mats"], ctx["coll"]
    inst = Instance(tag, variant, color)
    root = _new_empty("TW_%s_root" % tag, coll, 0.1)
    inst.root = root
    src = choose_sources(ms, pm, variant)

    # 1) 链接副本（共享网格数据，不改顶点）
    for pid, (origin, objs) in src.items():
        if pid in pm.hidden:
            continue
        lst = []
        for m in objs:
            o = m.copy()
            o.name = "TW_%s_%s_%s" % (tag, pid, m.name[:24])
            coll.objects.link(o)
            o.hide_render = False
            o.hide_viewport = False
            o.matrix_world = m.matrix_world.copy()
            o["twin_id"] = pid
            o["twin_inst"] = tag
            o["twin_src"] = os.path.basename(origin) if origin != "base" else "base"
            lst.append(o)
        inst.parts[pid] = lst

    # 2) 对象级校正（按 parts_map 顺序；detail 若已预校正则跳过）
    applied = []
    for corr in pm.corrections(variant):
        M = correction_matrix(corr)
        hit = 0
        for pid in corr.get("ids", []):
            for o in inst.parts.get(int(pid), []):
                if ms.precorrected.get((o["twin_src"], int(pid), corr.get("id"))):
                    continue
                o.matrix_world = M @ o.matrix_world
                hit += 1
        applied.append((corr.get("id"), hit))
    inst.qc["corrections_applied"] = applied

    # 3) 全部零件挂到整机根节点（此时根为单位矩阵）
    for objs in inst.parts.values():
        for o in objs:
            o.parent = root
            o.matrix_parent_inverse = Matrix.Identity(4)

    # 4) 双内桶旋转枢轴：内桶 + 6 条提升筋 + 卡扣同挂一个枢轴（同步旋转硬约束）
    for dk, spec in pm.drums.items():
        center = p2b(spec.get("center", (0, pm.door_y.get(dk, 0), 0)))
        axis = p2b(spec.get("axis", (0, 0, 1))).normalized()
        q0 = Vector((0, 0, 1)).rotation_difference(axis)
        piv = _new_empty("TW_%s_drum_%s" % (tag, dk), coll, 0.06)
        piv.parent = root
        piv.rotation_mode = "QUATERNION"
        piv.location = center
        piv.rotation_quaternion = q0
        Mp = Matrix.Translation(center) @ q0.to_matrix().to_4x4()
        ids = [int(i) for i in spec.get("parts", [])]
        for lid in pm.lifters.get(dk, ()):           # 防御：提升筋必须在枢轴内
            if lid not in ids:
                ids.append(lid)
        for pid in ids:
            for o in inst.parts.get(pid, []):
                _parent_keep(o, piv, Mp)
        inst.drum_pivots[dk] = piv
        inst.drum_spec[dk] = {"center": center, "axis": axis, "q0": q0, "ids": ids}

    # 5) 双门铰链枢轴（Ø5 销轴；铰链支架 / 嵌件留在机身侧不随门转）
    for dk, spec in pm.doors(variant).items():
        hinge = p2b(spec["hinge"])
        axis = p2b(spec["axis"]).normalized()
        piv = _new_empty("TW_%s_door_%s" % (tag, dk), coll, 0.05)
        piv.parent = root
        piv.rotation_mode = "QUATERNION"
        piv.location = hinge
        Mp = Matrix.Translation(hinge)
        for pid in spec.get("parts", []):
            if int(pid) in pm.hidden:
                continue
            for o in inst.parts.get(int(pid), []):
                _parent_keep(o, piv, Mp)
        inst.door_pivots[dk] = piv
        inst.door_spec[dk] = {"hinge": hinge, "axis": axis, "sign": float(spec.get("open_sign", 1)),
                              "max": float(spec.get("max_deg", 105)), "ids": [int(i) for i in spec.get("parts", [])]}

    # 6) 材质（提升筋 = 机身漆同一材质对象）
    for pid, objs in inst.parts.items():
        role = pm.role_of(pid) if pid > 0 else "body"
        for o in objs:
            pivot = None
            if role == "steel_diamond":
                for dk, sp in inst.drum_spec.items():
                    if pid in sp["ids"]:
                        pivot = inst.drum_pivots[dk]
            assign_material(o, mats.get(role, color, pivot))
            o["twin_role"] = role
    bpy.context.view_layer.update()

    # 7) 彩屏贴花 + 镀铬细边（门处于关闭位时构建，挂在门枢轴上随门转）
    rot = pm.panel_rotation(variant)
    for dk in pm.panel.get("doors", ["upper", "lower"]):
        glass = inst.parts.get(GLASS_IDS[dk], [])
        state = panel_states.get(dk, "idle_En")
        tex = ctx["panel_tex"](state)
        dec = build_decal(ctx, inst, dk, glass, rot, tex, state)
        if dec is not None:
            inst.decals[dk] = dec
        if not ctx["args"].no_chrome_rim and glass:
            rim = build_chrome_rim(ctx, inst, dk, glass)
            if rim is not None:
                inst.parts.setdefault(-2, []).append(rim)
    return inst


def _glass_bvh(glass_objs, depsgraph):
    trees = []
    for g in glass_objs:
        ev = g.evaluated_get(depsgraph)
        trees.append((BVHTree.FromObject(ev, depsgraph), g.matrix_world.copy()))
    return trees


def _ray_glass(trees, origin, direction):
    best = None
    for tree, mw in trees:
        inv = mw.inverted()
        lo = inv @ origin
        ld = (inv.to_3x3() @ direction).normalized()
        hit = tree.ray_cast(lo, ld)
        if hit[0] is not None:
            w = mw @ hit[0]
            d = (w - origin).length
            if best is None or d < best[1]:
                best = (w, d)
    return best


def build_decal(ctx, inst, dk, glass_objs, rot_deg, tex_path, state):
    """在门玻璃前表面（实测穹面）上逐顶点投射 Ø130 mm 圆形网格，偏移 0.35 mm，UV 正向。"""
    pm = ctx["pm"]
    coll = ctx["coll"]
    R = float(pm.panel.get("radius_m", PANEL_DIAMETER_M / 2))
    off = pm.panel.get("offset_m", [0, 0])
    door_y = float(pm.door_y[dk])
    center = p2b((off[0], door_y + off[1], 0.0))
    front = p2b((0, 0, 1))
    a = math.radians(rot_deg)
    right = p2b((math.cos(a), math.sin(a), 0))          # 横版：彩屏相对机身 +90°
    up = p2b((-math.sin(a), math.cos(a), 0))
    dg = bpy.context.evaluated_depsgraph_get()
    trees = _glass_bvh(glass_objs, dg) if glass_objs else []
    rings, segs = 56, 144
    pts2 = [(0.0, 0.0)]
    for i in range(1, rings + 1):
        rr = R * i / rings
        for j in range(segs):
            t = 2 * math.pi * j / segs
            pts2.append((rr * math.cos(t), rr * math.sin(t)))
    verts, depth_fallback, misses = [], None, 0
    hits = []
    for (u, v) in pts2:
        o = center + right * u + up * v + front * 1.0
        h = _ray_glass(trees, o, -front) if trees else None
        hits.append(h)
        if h is not None and (depth_fallback is None or (h[0] - center).dot(front) > depth_fallback):
            depth_fallback = (h[0] - center).dot(front)
    if depth_fallback is None:
        depth_fallback = 0.215 if not glass_objs else 0.2
        log("%s/%s 门玻璃射线全部未命中，彩屏改为平面贴花" % (inst.tag, dk), "WARN")
    for (u, v), h in zip(pts2, hits):
        if h is None:
            misses += 1
            p = center + right * u + up * v + front * depth_fallback
        else:
            p = h[0]
        verts.append(tuple(p + front * 0.00035))
    faces = []
    for j in range(segs):
        faces.append((0, 1 + j, 1 + (j + 1) % segs))
    for i in range(1, rings):
        b0 = 1 + (i - 1) * segs
        b1 = 1 + i * segs
        for j in range(segs):
            j2 = (j + 1) % segs
            faces.append((b0 + j, b1 + j, b1 + j2, b0 + j2))
    me = bpy.data.meshes.new("TW_%s_panel_%s" % (inst.tag, dk))
    me.from_pydata(verts, [], faces)
    uvl = me.uv_layers.new(name="UVMap")
    uv = []
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            u, v = pts2[vi]
            uv += [0.5 + 0.5 * u / R, 0.5 + 0.5 * v / R]
    uvl.data.foreach_set("uv", uv)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(me.name, me)
    coll.objects.link(ob)
    ob.visible_shadow = False
    mkey = "TW_panel_%s" % state
    mat = ctx["panel_mats"].get(mkey)
    if mat is None:
        mat = mat_panel(mkey, tex_path, ctx["args"].panel_strength)
        ctx["panel_mats"][mkey] = mat
    me.materials.append(mat)
    ob["twin_role"] = "panel"
    ob["twin_inst"] = inst.tag
    ob["panel_up_root"] = tuple(up)
    ob["panel_state"] = state
    piv = inst.door_pivots.get(dk)
    if piv is not None:
        _parent_keep(ob, piv, Matrix.Translation(inst.door_spec[dk]["hinge"]))
    else:
        ob.parent = inst.root
    inst.qc.setdefault("panel_ray_miss", {})[dk] = misses
    return ob


def build_chrome_rim(ctx, inst, dk, glass_objs):
    """镀铬细边：测门玻璃外缘半径与该半径处穹面深度，新建细圆环（新几何，原件不动）。"""
    door_y = float(ctx["pm"].door_y[dk])
    center = p2b((0, door_y, 0))
    front = p2b((0, 0, 1))
    rmax = 0.0
    for g in glass_objs:
        me = g.data
        n = len(me.vertices)
        if n == 0:
            continue
        co = np.empty(n * 3, np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        mw = np.array(g.matrix_world, np.float64)
        w = co @ mw[:3, :3].T + mw[:3, 3]
        c = np.array(center)
        f = np.array(front)
        rel = w - c
        rad = rel - np.outer(rel @ f, f)
        rmax = max(rmax, float(np.sqrt((rad ** 2).sum(1)).max()))
    if rmax < 0.05:
        return None
    dg = bpy.context.evaluated_depsgraph_get()
    trees = _glass_bvh(glass_objs, dg)
    right, up = p2b((1, 0, 0)), p2b((0, 1, 0))
    r_probe = rmax - 0.0015
    zs = []
    for k in range(24):
        t = 2 * math.pi * k / 24
        o = center + right * (r_probe * math.cos(t)) + up * (r_probe * math.sin(t)) + front
        h = _ray_glass(trees, o, -front)
        if h:
            zs.append((h[0] - center).dot(front))
    if len(zs) < 12:
        return None
    zc = sorted(zs)[len(zs) // 2]
    R, r = rmax - 0.0009, 0.0009
    nu, nv = 192, 10
    verts, faces = [], []
    for i in range(nu):
        t = 2 * math.pi * i / nu
        radial = right * math.cos(t) + up * math.sin(t)
        for j in range(nv):
            s = 2 * math.pi * j / nv
            p = center + radial * (R + r * math.cos(s)) + front * (zc + r * math.sin(s))
            verts.append(tuple(p))
    for i in range(nu):
        for j in range(nv):
            a = i * nv + j
            b = ((i + 1) % nu) * nv + j
            c2 = ((i + 1) % nu) * nv + (j + 1) % nv
            d = i * nv + (j + 1) % nv
            faces.append((a, b, c2, d))
    me = bpy.data.meshes.new("TW_%s_rim_%s" % (inst.tag, dk))
    me.from_pydata(verts, [], faces)
    for p in me.polygons:
        p.use_smooth = True
    ob = bpy.data.objects.new(me.name, me)
    ctx["coll"].objects.link(ob)
    me.materials.append(ctx["mats"].get("chrome", None))
    ob["twin_role"] = "chrome"
    ob["twin_inst"] = inst.tag
    _parent_keep(ob, inst.door_pivots[dk], Matrix.Translation(inst.door_spec[dk]["hinge"]))
    return ob


def place_instance(ctx, inst, x=0.0, y=0.0, floor_z=0.0):
    """整机姿态：横版绕正面 Z 轴 −90° + frame.position；再贴地（报告贴地修正量）。"""
    pm = ctx["pm"]
    deg, pos = pm.frame(inst.variant)
    M = Matrix.Translation(p2b(pos)) @ Matrix.Rotation(math.radians(deg), 4, p2b((0, 0, 1)))
    inst.root.matrix_world = Matrix.Translation((x, y, 0)) @ M
    bpy.context.view_layer.update()
    objs = [o for o in inst.all_objects() if o.get("twin_role") not in ("panel",)]
    lo, hi = world_bbox(objs)
    dz = floor_z - lo.z
    inst.root.matrix_world = Matrix.Translation((x, y, dz)) @ M
    bpy.context.view_layer.update()
    lo, hi = world_bbox(objs)
    inst.qc["floor_snap_mm"] = round(dz * 1000, 2)
    inst.qc["bbox_mm"] = [round((hi - lo)[i] * 1000, 1) for i in range(3)]
    return lo, hi


def pose_instance(inst, door_deg, drum_phase):
    for dk, piv in inst.door_pivots.items():
        sp = inst.door_spec[dk]
        ang = max(0.0, min(door_deg, sp["max"]))
        piv.rotation_quaternion = Quaternion(sp["axis"], math.radians(ang * sp["sign"]))
    for dk, piv in inst.drum_pivots.items():
        sp = inst.drum_spec[dk]
        ph = math.radians(float((drum_phase or {}).get(dk, 0.0)))
        piv.rotation_quaternion = Quaternion(sp["axis"], ph) @ sp["q0"]
    bpy.context.view_layer.update()


# =============================================================================
# 8. QC：提升筋同色同步 / 铰链左侧·锁舌右侧 / 彩屏正向 / 尺寸 / 开门干涉 / 双色明度
# =============================================================================
def _center(objs):
    lo, hi = world_bbox(objs)
    return (lo + hi) * 0.5


def qc_closed(ctx, inst):
    pm = ctx["pm"]
    q = inst.qc
    body_mat = ctx["mats"].get("body", inst.color)
    # 提升筋：同色 + 父级为内桶枢轴
    lif = {}
    for dk, ids in pm.lifters.items():
        for pid in ids:
            objs = inst.parts.get(pid, [])
            ok_mat = bool(objs) and all(s.material == body_mat for o in objs for s in o.material_slots)
            ok_par = bool(objs) and all(o.parent == inst.drum_pivots.get(dk) for o in objs)
            lif[str(pid)] = {"present": bool(objs), "same_color": ok_mat, "on_drum_pivot": ok_par}
    q["lifters"] = lif
    # 同步旋转数值验证：枢轴转 37° 前后，提升筋相对桶壁矩阵不变
    sync = {}
    for dk, piv in inst.drum_pivots.items():
        wall_ids = [i for i in pm.groups.get("drum_wall", {}).get(dk, [])] or inst.drum_spec[dk]["ids"][:1]
        wall = [o for i in wall_ids for o in inst.parts.get(int(i), [])]
        lifs = [o for i in pm.lifters[dk] for o in inst.parts.get(i, [])]
        if not wall or not lifs:
            sync[dk] = "missing parts"
            continue
        q_old = piv.rotation_quaternion.copy()
        rel0 = [wall[0].matrix_world.inverted() @ o.matrix_world for o in lifs]
        moved0 = [o.matrix_world.copy() for o in lifs]
        piv.rotation_quaternion = Quaternion(inst.drum_spec[dk]["axis"], math.radians(37.0)) @ q_old
        bpy.context.view_layer.update()
        rel1 = [wall[0].matrix_world.inverted() @ o.matrix_world for o in lifs]
        err = max(max(abs(a[i][j] - b[i][j]) for i in range(4) for j in range(4)) for a, b in zip(rel0, rel1))
        moved = min(math.degrees(o.matrix_world.to_quaternion().rotation_difference(m.to_quaternion()).angle)
                    for o, m in zip(lifs, moved0))
        piv.rotation_quaternion = q_old
        bpy.context.view_layer.update()
        sync[dk] = {"rel_matrix_err": round(err, 9), "probe_deg": 37.0,
                    "lifter_rotated_deg": round(moved, 3),
                    "pass": err < 1e-5 and abs(moved - 37.0) < 0.05}
    q["drum_sync"] = sync
    # 铰链在门左侧、锁舌在右侧（世界坐标 / 观者视角 = 世界 X）
    side = {}
    for dk, piv in inst.door_pivots.items():
        glass = inst.parts.get(GLASS_IDS[dk], [])
        latch_id = next((i for i in inst.door_spec[dk]["ids"] if i in pm.role_ids.get("hingeClear", ())), None)
        gc = _center(glass) if glass else None
        hx = piv.matrix_world.translation.x
        lx = _center(inst.parts.get(latch_id, [])).x if latch_id and inst.parts.get(latch_id) else None
        if gc is not None:
            side[dk] = {"hinge_left": hx < gc.x - 0.05,
                        "latch_right": (lx is not None and lx > gc.x + 0.03),
                        "door_center_x_mm": round(gc.x * 1000, 1)}
    q["hinge_latch_side"] = side
    # 彩屏正向
    up = {}
    for dk, dec in inst.decals.items():
        u_root = Vector(dec["panel_up_root"])
        u_world = (inst.root.matrix_world.to_3x3() @ u_root).normalized()
        up[dk] = {"up_dot_worldZ": round(u_world.z, 4), "upright": u_world.z > 0.99, "state": dec["panel_state"]}
    q["panel_upright"] = up
    exp = EXPECTED_DIMS_MM[inst.variant]
    got = q.get("bbox_mm", [0, 0, 0])
    q["dims_check_mm"] = {"expected_WxDxH": exp, "bbox_WxDxH": [got[0], got[1], got[2]],
                          "delta": [round(got[i] - exp[i], 1) for i in range(3)]}


def _tri_world(o):
    me = o.data
    me.calc_loop_triangles()
    nv, nt = len(me.vertices), len(me.loop_triangles)
    if nt == 0:
        return None, None
    co = np.empty(nv * 3, np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3).astype(np.float64)
    mw = np.array(o.matrix_world, np.float64)
    co = co @ mw[:3, :3].T + mw[:3, 3]
    tri = np.empty(nt * 3, np.int32)
    me.loop_triangles.foreach_get("vertices", tri)
    return co, tri.reshape(-1, 3)


def _bvh(objs):
    allv, allt, off = [], [], 0
    for o in objs:
        v, t = _tri_world(o)
        if v is None:
            continue
        allv.append(v)
        allt.append(t + off)
        off += len(v)
    if not allv:
        return None
    v = np.concatenate(allv)
    t = np.concatenate(allt)
    return BVHTree.FromPolygons(v.tolist(), t.tolist(), all_triangles=True, epsilon=0.0)


def qc_collision(ctx, inst, deg):
    """开门干涉：门体（随门件）与机身固定件三角形相交对数，0° 基线 vs 目标角度，报告新增接触。"""
    res = {}
    for dk, piv in inst.door_pivots.items():
        door_objs = [o for o in inst.all_objects() if o.parent == piv and o.type == "MESH"
                     and o.get("twin_role") not in ("panel", "chrome")]
        if not door_objs:
            continue
        lo0, hi0 = world_bbox(door_objs)
        q_old = piv.rotation_quaternion.copy()
        sp = inst.door_spec[dk]
        piv.rotation_quaternion = Quaternion(sp["axis"], math.radians(min(deg, sp["max"]) * sp["sign"]))
        bpy.context.view_layer.update()
        lo1, hi1 = world_bbox(door_objs)
        lo = Vector((min(lo0.x, lo1.x), min(lo0.y, lo1.y), min(lo0.z, lo1.z))) - Vector((0.003,) * 3)
        hi = Vector((max(hi0.x, hi1.x), max(hi0.y, hi1.y), max(hi0.z, hi1.z))) + Vector((0.003,) * 3)
        fixed = []
        for o in inst.all_objects():
            if o in door_objs or o.type != "MESH" or o.get("twin_role") in ("panel", "chrome"):
                continue
            if any(o.parent == p for p in inst.drum_pivots.values()):
                continue
            a, b = world_bbox([o])
            if a.x <= hi.x and b.x >= lo.x and a.y <= hi.y and b.y >= lo.y and a.z <= hi.z and b.z >= lo.z:
                fixed.append(o)
        counts = {}
        for label, q in (("open", piv.rotation_quaternion.copy()), ("closed", Quaternion())):
            piv.rotation_quaternion = q
            bpy.context.view_layer.update()
            dtree = _bvh(door_objs)
            per = {}
            for f in fixed:
                ft = _bvh([f])
                if dtree is None or ft is None:
                    continue
                n = len(dtree.overlap(ft))
                if n:
                    per["%s(id %s)" % (f.name, f.get("twin_id"))] = n
            counts[label] = per
        piv.rotation_quaternion = q_old
        bpy.context.view_layer.update()
        new = {k: v - counts["closed"].get(k, 0) for k, v in counts["open"].items()
               if v > counts["closed"].get(k, 0)}
        res[dk] = {"angle_deg": min(deg, sp["max"]), "fixed_parts_checked": len(fixed),
                   "contacts_closed": sum(counts["closed"].values()),
                   "contacts_open": sum(counts["open"].values()),
                   "new_contacts": new, "pass": not new}
    inst.qc["door_collision"] = res


def qc_luminance(ctx, scene, cam, png_path, instances):
    """在最终 PNG 上对每台机身可见“漆面”像素做 L* 统计（相机射线命中判定，排除彩屏/玻璃/背景）。"""
    arr = load_png_array(png_path)
    H, W = arr.shape[:2]
    dg = bpy.context.evaluated_depsgraph_get()
    cam_m = cam.matrix_world
    cdat = cam.data
    half_h = (cdat.sensor_height * 0.5) / cdat.lens
    half_w = half_h * W / H
    origin = cam_m.translation
    rot = cam_m.to_3x3().normalized()
    step = max(4, int(min(W, H) / 90))
    samples = {i.tag: [] for i in instances}
    front = {i.tag: [] for i in instances}
    tags = set(samples)
    for py in range(step // 2, H, step):
        for px in range(step // 2, W, step):
            nx = (px + 0.5) / W * 2 - 1
            ny = 1 - (py + 0.5) / H * 2
            d = (rot @ Vector((nx * half_w, ny * half_h, -1.0))).normalized()
            hit, loc, nrm, idx, ob, mtx = scene.ray_cast(dg, origin, d)
            if not hit or ob is None:
                continue
            ob = ob.original
            if ob.get("twin_role") not in ("body",) or ob.get("twin_inst") not in tags:
                continue
            patch = arr[max(0, py - 1):py + 2, max(0, px - 1):px + 2, :3].reshape(-1, 3)
            val = patch.mean(0)
            samples[ob["twin_inst"]].append(val)
            if -d.dot(nrm.normalized()) > 0.80:          # 正对镜头的主视面
                front[ob["twin_inst"]].append(val)
    out = {}
    for tag, s in samples.items():
        if len(s) < 20:
            out[tag] = {"n": len(s), "note": "可见漆面采样不足"}
            continue
        L = srgb_to_lstar(np.array(s, np.float32))
        rec = {"n_all": int(len(L)), "L_all_median": round(float(np.median(L)), 2),
               "L_all_p10": round(float(np.percentile(L, 10)), 2),
               "L_all_p90": round(float(np.percentile(L, 90)), 2)}
        f = front[tag]
        if len(f) >= 20:
            Lf = srgb_to_lstar(np.array(f, np.float32))
            rec.update({"n_front": int(len(Lf)), "L_front_median": round(float(np.median(Lf)), 2)})
        rec["L_median"] = rec.get("L_front_median", rec["L_all_median"])   # 判据取主视面
        out[tag] = rec
    return out


def judge_luminance(lum, instances):
    verdict = {}
    greys = [i.tag for i in instances if i.color == "grey"]
    whites = [i.tag for i in instances if i.color == "white"]
    for t in greys:
        L = lum.get(t, {}).get("L_median")
        if L is not None:
            verdict[t] = {"grey_in_range": QC_GREY_LSTAR[0] <= L <= QC_GREY_LSTAR[1],
                          "target": list(QC_GREY_LSTAR), "L": L}
    for t in whites:
        L = lum.get(t, {}).get("L_median")
        if L is not None:
            verdict[t] = {"white_bright": L >= QC_WHITE_LSTAR_MIN, "target_min": QC_WHITE_LSTAR_MIN, "L": L}
    if greys and whites:
        Lg = lum.get(greys[0], {}).get("L_median")
        Lw = lum.get(whites[0], {}).get("L_median")
        if Lg is not None and Lw is not None:
            verdict["duo_delta_L"] = {"delta": round(Lw - Lg, 2), "min": QC_DELTA_LSTAR_MIN,
                                      "pass": (Lw - Lg) >= QC_DELTA_LSTAR_MIN}
    return verdict


# =============================================================================
# 9. 舞台：石墨展厅 / 高调亮棚 + 负补光黑旗 + 渐变反光卡 + 自动构图相机
# =============================================================================
def _mesh_obj(name, verts, faces, coll, mat=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    ob = bpy.data.objects.new(name, me)
    coll.objects.link(ob)
    if mat:
        me.materials.append(mat)
    return ob


def build_cove(coll, center, size, wall_y, mat, cove_r=None):
    """无缝弧形影棚（地面 → R 弧 → 背墙）。"""
    W = max(6.0, size * 8)
    R = cove_r if cove_r else max(0.4, size * 0.9)
    H = max(3.0, size * 5)
    prof = [(center.y - W * 0.6, 0.0), (wall_y - R, 0.0)]
    for i in range(1, 12):
        t = i / 12 * math.pi / 2
        prof.append((wall_y - R + R * math.sin(t), R - R * math.cos(t)))
    prof += [(wall_y, R), (wall_y, H)]
    verts, faces = [], []
    xs = (center.x - W / 2, center.x + W / 2)
    for (y, z) in prof:
        verts.append((xs[0], y, z))
        verts.append((xs[1], y, z))
    for i in range(len(prof) - 1):
        a = 2 * i
        faces.append((a, a + 1, a + 3, a + 2))
    ob = _mesh_obj("TW_cove", verts, faces, coll, mat)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


def _area(coll, name, energy, sx, sy, pos, target, color=(1, 1, 1), spread=180.0, glossy=True):
    ld = bpy.data.lights.new(name, "AREA")
    ld.shape = "RECTANGLE"
    ld.size = sx
    ld.size_y = sy
    ld.energy = energy
    ld.color = color
    ld.spread = math.radians(spread)
    ob = bpy.data.objects.new(name, ld)
    coll.objects.link(ob)
    ob.location = pos
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = (Vector(target) - Vector(pos)).to_track_quat("-Z", "Y")
    ob.visible_camera = False
    ob.visible_glossy = glossy
    return ob


def _card(coll, name, w, h, pos, target, mat):
    ob = _mesh_obj(name, [(-w / 2, -h / 2, 0), (w / 2, -h / 2, 0), (w / 2, h / 2, 0), (-w / 2, h / 2, 0)],
                   [(0, 1, 2, 3)], coll, mat)
    uv = ob.data.uv_layers.new(name="UVMap")
    uv.data.foreach_set("uv", [0, 0, 1, 0, 1, 1, 0, 1])
    ob.location = pos
    ob.rotation_mode = "QUATERNION"
    ob.rotation_quaternion = (Vector(target) - Vector(pos)).to_track_quat("Z", "Y")
    ob.visible_camera = False
    ob.visible_shadow = False
    return ob


def _glossy_only(ob):
    """负补光件只对镜面反射可见：相机看不到、漫反射/阴影不受影响 → 只“压黑”金属，不压暗白漆与布景。"""
    ob.visible_camera = False
    ob.visible_shadow = False
    ob.visible_diffuse = False
    ob.visible_transmission = False
    ob.visible_volume_scatter = False
    ob.visible_glossy = True
    return ob


def _flag_mat():
    m = bpy.data.materials.get("TW_black_flag") or mat_simple(
        "TW_black_flag", **{"Base Color": (0.004, 0.004, 0.004, 1), "Roughness": 1.0, "Specular IOR Level": 0.0})
    return m


def _gradient_card_mat(top, bottom):
    name = "TW_grad_card_%.3f_%.3f" % (top, bottom)
    m = bpy.data.materials.get(name)
    if m:
        return m
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["UV"], sep.inputs["Vector"])
    pw = nt.nodes.new("ShaderNodeMath")
    pw.operation = "POWER"
    pw.inputs[1].default_value = 2.2
    nt.links.new(sep.outputs["Y"], pw.inputs[0])
    mr = nt.nodes.new("ShaderNodeMapRange")
    mr.inputs["To Min"].default_value = bottom
    mr.inputs["To Max"].default_value = top
    nt.links.new(pw.outputs[0], mr.inputs["Value"])
    em = nt.nodes.new("ShaderNodeEmission")
    em.inputs["Color"].default_value = (0.96, 0.97, 1.0, 1)
    nt.links.new(mr.outputs["Result"], em.inputs["Strength"])
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    nt.links.new(em.outputs[0], out.inputs[0])
    return m


def _get_or(name, **kw):
    return bpy.data.materials.get(name) or mat_simple(name, **kw)


def stage_materials(stage):
    if stage == "graphite":
        floor = _get_or("TW_stage_graphite", **{"Base Color": (0.020, 0.021, 0.023, 1), "Roughness": 0.30,
                                                   "Specular IOR Level": 0.45})
        shelf = _get_or("TW_stage_shelf_g", **{"Base Color": (0.030, 0.031, 0.033, 1), "Roughness": 0.45})
        world = ((0.0045, 0.0048, 0.0055), 1.0)
    else:
        floor = _get_or("TW_stage_porcelain", **{"Base Color": (0.62, 0.62, 0.63, 1), "Roughness": 0.55,
                                                    "Specular IOR Level": 0.3})
        shelf = _get_or("TW_stage_shelf_p", **{"Base Color": (0.10, 0.10, 0.105, 1), "Roughness": 0.45})
        world = ((0.60, 0.61, 0.63), 1.0)
    return floor, shelf, world


def setup_world(scene, color, strength):
    w = bpy.data.worlds.get("TW_world") or bpy.data.worlds.new("TW_world")
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = tuple(color) + (1.0,)
    bg.inputs["Strength"].default_value = strength
    scene.world = w


def build_stage(ctx, scene, coll, lo, hi, cam_pos, stage, wall_gap=None, grad_scale=1.0, fill=False):
    c = (lo + hi) * 0.5
    s = max((hi - lo).x, (hi - lo).y, (hi - lo).z)
    floor_mat, shelf_mat, (wc, ws) = stage_materials(stage)
    setup_world(scene, wc, ws)
    if wall_gap is None:
        build_cove(coll, c, s, hi.y + max(0.6, 0.9 * s), floor_mat)
    else:   # 壁龛式：背墙贴近机身，小圆角
        build_cove(coll, c, s, hi.y + wall_gap, floor_mat, cove_r=0.03)
    tgt = Vector((c.x, c.y, lo.z + 0.55 * (hi.z - lo.z)))
    v = cam_pos - tgt
    cam_az = math.atan2(v.x, -v.y)

    def at(az_deg, el_deg, dist):
        a = cam_az + math.radians(az_deg)
        e = math.radians(el_deg)
        return tgt + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e), math.sin(e))) * dist

    k = (s / 0.7) ** 2
    # 主光：前左高位大柔光（照亮白机漫反射；不落在灰机正面的镜面反射路径上）
    d = 2.3 * s + 0.6
    _area(coll, "TW_key", 260.0 * k * (d / 2.2) ** 2, 1.1 * s, 0.75 * s, at(-45, 34, d), tgt)
    # 顶光：大面积低强度，给顶面与上缘圆角一条柔高光
    d2 = 1.8 * s + 0.4
    _area(coll, "TW_top", 90.0 * k * (d2 / 1.7) ** 2, 1.0 * s, 0.55 * s, at(0, 78, d2), tgt)
    # 双侧后方条灯：勾勒竖向圆角“经线”高光（灰机轮廓的立体感来源）
    d3 = 1.9 * s + 0.4
    for sgn in (-1, 1):
        _area(coll, "TW_strip_%s" % ("L" if sgn < 0 else "R"), 120.0 * k * (d3 / 1.8) ** 2,
              0.06 * s, 1.6 * s, at(sgn * 128, 14, d3), tgt, color=(0.97, 0.98, 1.0), spread=60.0)
    if fill:   # 开门核验专用：机位方向柔光补进桶腔，照亮不锈钢内桶与提升筋（颜色判定镜头不启用）
        # 仰角 42°：远离灰机正面镜面反射方向（≈ −俯仰角），避开 0.24 粗糙度反射瓣，防止补光把灰面“洗白”
        _area(coll, "TW_drum_fill", 0.45 * 260.0 * k * (d / 2.2) ** 2, 0.5 * s, 0.35 * s, at(0, 42, d), tgt)
    # 背景光池：背墙上的柔和光晕，分离机身轮廓（不进入正面反射）
    sp = bpy.data.lights.new("TW_backpool", "SPOT")
    sp.energy = 420.0 * k * (stage == "graphite") + 80.0 * k * (stage != "graphite")
    sp.spot_size = math.radians(55)
    sp.spot_blend = 1.0
    sp.shadow_soft_size = 0.4
    so = bpy.data.objects.new("TW_backpool", sp)
    coll.objects.link(so)
    so.location = tgt + Vector((0, -0.2 * s, 1.6 * s))
    so.rotation_mode = "QUATERNION"
    so.rotation_quaternion = (Vector((c.x, hi.y + 0.9 * s, lo.z + 0.7 * s)) - so.location).to_track_quat("-Z", "Y")
    # 负补光：相机身后黑旗 + 相机右侧黑旗 + 前上黑旗（灰机大面只“看见”黑色 → 不发白）
    flag = _flag_mat()
    dist_cam = (cam_pos - tgt).length
    _card(coll, "TW_flag_back", 4.0 * s + 2, 3.0 * s + 2, tgt + (cam_pos - tgt) * 1.35, tgt, flag)
    _card(coll, "TW_flag_right", 1.6 * s + 0.6, 2.4 * s + 0.6, at(70, 8, 1.3 * s + 0.4), tgt, flag)
    _card(coll, "TW_flag_left", 1.2 * s + 0.4, 2.4 * s + 0.6, at(-95, 8, 1.3 * s + 0.4), tgt, flag)
    _card(coll, "TW_flag_top_front", 2.0 * s + 0.6, 1.2 * s + 0.4, at(0, 42, 1.4 * s + 0.4), tgt, flag)
    if stage == "porcelain":
        # 高调亮棚“黑帐篷”：①机前地面黑卡（挡住亮地面在灰机下半身的反射）②前半球黑穹顶（挡住亮环境）
        # 二者都只对 glossy 光线可见；灯与渐变卡都在穹顶内部，背墙方向留空给灰机轮廓边缘提亮
        half = 3.0 * s + 1.5            # 方形黑卡（朝上），后沿贴住机身最前端
        fl = _card(coll, "TW_flag_floor", 2 * half, 2 * half,
                   Vector((c.x, lo.y - 0.015 - half, lo.z + 0.0015)),
                   Vector((c.x, lo.y - 0.015 - half, lo.z + 1.0)), flag)
        _glossy_only(fl)
        Rd = 1.25 * max(dist_cam * 1.2, d + 0.5, 2.3 * s + 1.0)
        verts, faces = [], []
        na, ne = 48, 12
        for i in range(na + 1):
            a = cam_az + math.radians(-110 + 220 * i / na)
            for j in range(ne + 1):
                e = math.radians(-2 + 92 * j / ne)
                verts.append(tuple(tgt + Vector((math.sin(a) * math.cos(e), -math.cos(a) * math.cos(e),
                                                 math.sin(e))) * Rd))
        for i in range(na):
            for j in range(ne):
                a0 = i * (ne + 1) + j
                faces.append((a0, a0 + ne + 1, a0 + ne + 2, a0 + 1))
        dome = _mesh_obj("TW_black_tent", verts, faces, coll, flag)
        _glossy_only(dome)
    # 渐变反光卡：放在“机身正面(法线 -Y)对相机的镜面反射方向”上 —— r = 2(n·v)n − v
    # 只有这一块受控的亮源进入灰机正面的反射，明度由它决定（上亮下暗的钛金属渐变），其余方向全是黑旗
    vdir = (cam_pos - tgt).normalized()
    nrm = Vector((0.0, -1.0, 0.0))
    r = 2.0 * nrm.dot(vdir) * nrm - vdir
    r_h = Vector((r.x, r.y, 0.0)).normalized() if Vector((r.x, r.y, 0.0)).length > 1e-6 else -nrm
    if stage == "porcelain":      # 亮棚环境已贡献基础亮度，反光卡减量
        grad_scale *= 0.55
    grad = _gradient_card_mat(top=GRAD_CARD[0] * grad_scale, bottom=GRAD_CARD[1] * grad_scale)
    _card(coll, "TW_grad_card", 2.0 * s + 0.4, 1.4 * s + 0.3,
          tgt + r_h * (dist_cam * 1.10) + Vector((0, 0, 0.10 * s)), tgt, grad)
    return c, s


def fit_camera(scene, coll, lo, hi, yaw, pitch, focal, margin):
    cd = bpy.data.cameras.new("TW_cam")
    cd.lens = focal
    cd.sensor_fit = "VERTICAL"
    cd.sensor_height = 36.0
    cd.clip_start = 0.02
    cd.clip_end = 100.0
    cam = bpy.data.objects.new("TW_cam", cd)
    coll.objects.link(cam)
    scene.camera = cam
    W, H = scene.render.resolution_x, scene.render.resolution_y
    tgt = (lo + hi) * 0.5
    y, p = math.radians(yaw), math.radians(pitch)
    dvec = Vector((math.sin(y) * math.cos(p), -math.cos(y) * math.cos(p), math.sin(p)))
    corners = [Vector((x, yy, z)) for x in (lo.x, hi.x) for yy in (lo.y, hi.y) for z in (lo.z, hi.z)]
    half_h = 18.0 / focal
    half_w = half_h * W / H
    lim = 1.0 - margin

    def project(pos, aim):
        inv = (aim - pos).to_track_quat("-Z", "Y").to_matrix().transposed()
        pts = []
        for c in corners:
            lc = inv @ (c - pos)
            if lc.z >= -1e-4:
                return None
            pts.append((lc.x / -lc.z / half_w, lc.y / -lc.z / half_h))
        return pts

    def solve(aim):
        a, b = 0.05, 60.0
        for _ in range(60):
            m = 0.5 * (a + b)
            pts = project(aim + dvec * m, aim)
            if pts is not None and all(abs(x) <= lim and abs(yy) <= lim for x, yy in pts):
                b = m
            else:
                a = m
        return b

    aim = tgt.copy()
    for _ in range(3):      # 迭代：按投影包络把主体居中，再重新求最小距离
        dist = solve(aim)
        pos = aim + dvec * dist
        pts = project(pos, aim)
        if pts is None:
            break
        mx = 0.5 * (min(p[0] for p in pts) + max(p[0] for p in pts))
        my = 0.5 * (min(p[1] for p in pts) + max(p[1] for p in pts))
        rq = (aim - pos).to_track_quat("-Z", "Y").to_matrix()
        aim = aim + rq @ Vector((mx * half_w * dist, my * half_h * dist, 0.0))
    dist = solve(aim)
    pos = aim + dvec * dist
    cam.location = pos
    cam.rotation_mode = "QUATERNION"
    cam.rotation_quaternion = (aim - pos).to_track_quat("-Z", "Y")
    return cam


def build_shelf(coll, mat, x0, x1, y0, y1, z_top, thick=0.032):
    v = [(x0, y0, z_top - thick), (x1, y0, z_top - thick), (x1, y1, z_top - thick), (x0, y1, z_top - thick),
         (x0, y0, z_top), (x1, y0, z_top), (x1, y1, z_top), (x0, y1, z_top)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    return _mesh_obj("TW_shelf", v, f, coll, mat)


# =============================================================================
# 10. 渲染设置 / 设备
# =============================================================================
def setup_device(scene, want):
    prefs = bpy.context.preferences.addons["cycles"].preferences
    order = {"auto": ["OPTIX", "CUDA"], "optix": ["OPTIX", "CUDA"], "cuda": ["CUDA"], "cpu": []}[want]
    for t in order:
        try:
            prefs.compute_device_type = t
        except TypeError:
            continue
        try:
            prefs.refresh_devices()
        except Exception:
            prefs.get_devices()
        devs = [d for d in prefs.devices if d.type == t]
        if devs:
            for d in prefs.devices:
                d.use = (d.type == t)
            scene.cycles.device = "GPU"
            log("Cycles 设备：%s → %s" % (t, ", ".join(d.name for d in devs)))
            if want not in ("auto", t.lower()):
                log("请求的 %s 不可用，已回退 %s" % (want, t), "WARN")
            return "GPU", t
    try:
        prefs.compute_device_type = "NONE"
    except TypeError:
        pass
    scene.cycles.device = "CPU"
    if want != "cpu":
        log("未检测到 OptiX/CUDA GPU，回退 CPU（耗时会显著增加）", "WARN")
    return "CPU", "CPU"


def setup_render(scene, args, dev):
    w, h = (int(x) for x in args.res.lower().split("x"))
    r = scene.render
    r.engine = "CYCLES"
    r.resolution_x, r.resolution_y = w, h
    r.resolution_percentage = max(5, min(100, args.percent))
    r.film_transparent = False
    r.use_persistent_data = True
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGB"
    r.image_settings.color_depth = "8"
    r.image_settings.compression = 15
    r.filter_size = 1.2
    cy = scene.cycles
    cy.samples = args.samples
    cy.use_adaptive_sampling = True
    cy.adaptive_threshold = 0.01
    cy.adaptive_min_samples = min(32, args.samples)
    cy.use_denoising = True
    cy.denoiser = "OPENIMAGEDENOISE"
    if hasattr(cy, "denoising_use_gpu"):
        cy.denoising_use_gpu = dev == "GPU"
    cy.denoising_input_passes = "RGB_ALBEDO_NORMAL"
    cy.denoising_prefilter = "ACCURATE"
    if hasattr(cy, "denoising_quality"):
        cy.denoising_quality = "HIGH"
    cy.max_bounces = 12
    cy.diffuse_bounces = 3
    cy.glossy_bounces = 6
    cy.transmission_bounces = 8
    cy.transparent_max_bounces = 16
    cy.caustics_reflective = False
    cy.caustics_refractive = False
    cy.blur_glossy = 0.5
    cy.sample_clamp_indirect = 6.0
    cy.seed = args.seed
    if hasattr(cy, "use_light_tree"):
        cy.use_light_tree = True
    vs = scene.view_settings
    vs.view_transform = "AgX"
    for lk in ("AgX - Medium High Contrast", "Medium High Contrast", "None"):
        try:
            vs.look = lk
            break
        except TypeError:
            continue
    vs.exposure = 0.0
    vs.gamma = 1.0
    scene.display_settings.display_device = "sRGB"
    # 彩屏辉光（只吃 >1.0 的自发光高光）
    scene.use_nodes = True
    nt = scene.node_tree
    nt.nodes.clear()
    rl = nt.nodes.new("CompositorNodeRLayers")
    comp = nt.nodes.new("CompositorNodeComposite")
    if args.bloom > 0:
        gl = nt.nodes.new("CompositorNodeGlare")
        gl.glare_type = "FOG_GLOW"
        gl.quality = "HIGH"
        gl.threshold = 1.0
        gl.size = 7
        gl.mix = -1.0 + 2.0 * max(0.0, min(0.5, args.bloom))
        nt.links.new(rl.outputs["Image"], gl.inputs["Image"])
        nt.links.new(gl.outputs["Image"], comp.inputs["Image"])
    else:
        nt.links.new(rl.outputs["Image"], comp.inputs["Image"])


# =============================================================================
# 11. 视图主流程
# =============================================================================
def select_views(spec):
    s = spec.strip().lower()
    if s == "all":
        return list(VIEWS)
    toks = [t.strip() for t in s.split(",") if t.strip()]
    out = []
    for v in VIEWS:
        for t in toks:
            if t == v["key"] or t == v["key"].lstrip("0") or t == v["name"] or t in v["tags"]:
                out.append(v)
                break
    if not out:
        raise SystemExit("--views 未匹配任何视图: %s" % spec)
    return out


def clear_shot(coll):
    for o in list(coll.objects):
        data = o.data
        bpy.data.objects.remove(o, do_unlink=True)
        if data is not None and getattr(data, "users", 1) == 0:
            if isinstance(data, bpy.types.Mesh):
                bpy.data.meshes.remove(data)
            elif isinstance(data, bpy.types.Light):
                bpy.data.lights.remove(data)
            elif isinstance(data, bpy.types.Camera):
                bpy.data.cameras.remove(data)


def detect_precorrected(ms, pm):
    """detail 高精件若已烘焙了某条校正（中心更接近“校正后”的母版中心），记录下来避免二次旋转。"""
    pre = {}
    for variant in ("vertical", "horizontal"):
        for corr in pm.corrections(variant):
            M = correction_matrix(corr)
            for fp, ids in ms.detail.items():
                for pid in corr.get("ids", []):
                    pid = int(pid)
                    if pid not in ids or pid not in ms.base:
                        continue
                    bc = _bbox_center(ms.base[pid])[0]
                    dc = _bbox_center(ids[pid])[0]
                    d_raw = (dc - bc).length
                    d_cor = (dc - (M @ bc)).length
                    if d_cor + 0.003 < d_raw:
                        pre[(os.path.basename(fp), pid, corr.get("id"))] = True
    if pre:
        log("detail 已预校正条目：%d（将跳过对应二次校正）" % len(pre), "WARN")
    ms.precorrected = pre


def render_view(ctx, view):
    scene = ctx["scene"]
    coll = ctx["coll"]
    args = ctx["args"]
    clear_shot(coll)
    ctx["mats"].reset_view()
    insts = []
    variant = view["variant"]
    shelf_top = 0.0
    for idx, it in enumerate(view["items"]):
        tag = "%s%d" % (it["color"], idx)
        inst = build_instance(ctx, variant, it["color"], tag, it.get("panels", {}))
        floor_z = 0.0
        if it.get("shelf", 0) > 0:
            floor_z = shelf_top
        lo, hi = place_instance(ctx, inst, x=it.get("x", 0.0), floor_z=floor_z)
        if it.get("shelf") == 0:          # 下层机顶面 + 14 cm 留白 + 层板厚
            shelf_top = hi.z + 0.14 + 0.032
        qc_closed(ctx, inst)
        pose_instance(inst, view["doors"] if view["doors"] <= 0 else args.door_deg, it.get("drum_phase"))
        if view["doors"] > 0 and not args.no_qc_collision:
            t = time.time()
            qc_collision(ctx, inst, args.door_deg)
            log("  开门干涉检查 %.1fs" % (time.time() - t))
        insts.append(inst)
    objs = [o for i in insts for o in i.all_objects()]
    lo, hi = world_bbox(objs)
    has_shelf = any(it.get("shelf", 0) > 0 for it in view["items"])
    if has_shelf:
        y_front = lo.y + 0.06          # 层板前沿退到门玻璃穹面之后（~60 mm），减少对下层机的遮光
        build_shelf(coll, stage_materials(args.stage)[1],
                    lo.x - 0.09, hi.x + 0.09, y_front, hi.y + 0.05, shelf_top, 0.032)
    cam = fit_camera(scene, coll, lo, hi, view["yaw"], view["pitch"], view["focal"], view["margin"])
    build_stage(ctx, scene, coll, lo, hi, cam.location.copy(), args.stage,
                wall_gap=0.04 if has_shelf else None, grad_scale=view.get("grad", 1.0),
                fill=view.get("fill", False))
    bpy.context.view_layer.update()
    out_png = os.path.join(args.outdir, view["name"] + ".png")
    scene.render.filepath = out_png
    t = time.time()
    bpy.ops.render.render(write_still=True)
    dt = time.time() - t
    log("渲染完成 %s（%.1fs）" % (os.path.basename(out_png), dt))
    lum = qc_luminance(ctx, scene, cam, out_png, insts)
    rep = {"file": os.path.basename(out_png), "render_s": round(dt, 1), "variant": variant,
           "luminance_Lstar": lum, "luminance_verdict": judge_luminance(lum, insts),
           "instances": {i.tag: i.qc for i in insts}}
    if args.save_blend:
        bpy.ops.wm.save_as_mainfile(filepath=os.path.join(args.outdir, view["name"] + ".blend"), copy=True)
    return rep


def contact_sheet(outdir, names):
    tiles = []
    for nm in names:
        p = os.path.join(outdir, nm + ".png")
        if os.path.isfile(p):
            a = load_png_array(p)[..., :3]
            f = max(1, a.shape[1] // 360)
            tiles.append(a[::f, ::f][:640, :360])
    if not tiles:
        return
    th = max(t.shape[0] for t in tiles)
    tw = max(t.shape[1] for t in tiles)
    cols = 3
    rows = (len(tiles) + cols - 1) // cols
    g = 8
    sheet = np.full((rows * th + (rows + 1) * g, cols * tw + (cols + 1) * g, 3), 0.06, np.float32)
    for i, t in enumerate(tiles):
        r, c = divmod(i, cols)
        y0 = g + r * (th + g)
        x0 = g + c * (tw + g)
        sheet[y0:y0 + t.shape[0], x0:x0 + t.shape[1]] = t
    save_png_array(sheet, os.path.join(outdir, "00_contact_sheet.png"))


def summarize(report):
    lines = []
    ok_all = True
    for v in report["views"]:
        flags = []
        for tag, q in v["instances"].items():
            for dk, s in q.get("drum_sync", {}).items():
                if isinstance(s, dict) and not s.get("pass"):
                    flags.append("%s 内桶同步 %s 未通过" % (tag, dk))
            for pid, l in q.get("lifters", {}).items():
                if not (l["present"] and l["same_color"] and l["on_drum_pivot"]):
                    flags.append("%s 提升筋 %s 异常 %s" % (tag, pid, l))
            for dk, s in q.get("hinge_latch_side", {}).items():
                if not (s["hinge_left"] and s["latch_right"]):
                    flags.append("%s %s 门铰链/锁舌侧别异常 %s" % (tag, dk, s))
            for dk, s in q.get("panel_upright", {}).items():
                if not s["upright"]:
                    flags.append("%s %s 彩屏未正向" % (tag, dk))
            for dk, s in q.get("door_collision", {}).items():
                if not s["pass"]:
                    flags.append("%s %s 门开启新增接触 %s" % (tag, dk, s["new_contacts"]))
        for k, s in v["luminance_verdict"].items():
            bad = (("grey_in_range" in s and not s["grey_in_range"]) or
                   ("white_bright" in s and not s["white_bright"]) or ("pass" in s and not s["pass"]))
            if bad:
                flags.append("明度判据 %s 未达标 %s" % (k, s))
        ok_all &= not flags
        lines.append("%-34s %s" % (v["file"], "PASS" if not flags else "CHECK: " + " | ".join(flags)))
    return ok_all, lines


def main():
    if not IN_BLENDER:
        print(__doc__)
        print("\n请在 Blender 4.2 中运行：blender -b --factory-startup -P render_twin_calibration_t4.py -- --assets-dir ...")
        sys.exit(2)
    if np is None:
        raise SystemExit("Blender 内置 numpy 不可用")
    args = parse_args()
    os.makedirs(args.outdir, exist_ok=True)
    args.outdir = os.path.abspath(args.outdir)
    texdir = os.path.join(args.outdir, "textures")
    os.makedirs(texdir, exist_ok=True)
    log("render_twin_calibration_t4 %s · Blender %s" % (SCRIPT_VERSION, bpy.app.version_string))

    # 干净场景
    scene = bpy.context.scene
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        bpy.data.collections.remove(c)
    scene.name = "TW_CAL"
    scene.unit_settings.system = "METRIC"
    dev, dev_t = setup_device(scene, args.device)
    setup_render(scene, args, dev)

    asset_root, base_glb = resolve_assets(args.assets_dir)
    pm_path = resolve_parts_map(args.parts_map, asset_root, args.assets_dir)
    pm = PartsMap(pm_path)
    log("parts_map: %s（隐藏 %s）" % (pm_path, sorted(pm.hidden)))

    all_detail = set(glob.glob(os.path.join(asset_root, "detail", "*.glb")))
    for v in ("vertical", "horizontal"):
        for e in pm.detail_list(v):
            p = resolve_detail(asset_root, e)
            if p:
                all_detail.add(p)
            else:
                log("parts_map 列出的 detail 缺失：%s" % e, "WARN")
    ms = import_masters(base_glb, sorted(all_detail), args, pm)
    ms.asset_root = asset_root
    detect_precorrected(ms, pm)
    # 母版集合排除出视图层：只作为共享网格数据源
    bpy.context.view_layer.layer_collection.children[ms.coll.name].exclude = True
    missing_core = [i for i in sorted(pm.lifter_set | set(GLASS_IDS.values()))
                    if i not in ms.base and not any(i in d for d in ms.detail.values())]
    if missing_core:
        log("关键零件缺失（请核对 ID 命名或 --id-regex）：%s" % missing_core, "WARN")

    shot = bpy.data.collections.new("TW_SHOT")
    scene.collection.children.link(shot)

    # 彩屏贴图
    painter = PanelPainter(args.panel_res, args.font, texdir, scene.cycles.device)
    tex_cache = {}
    photo = None
    if args.led_image:
        photo = painter.from_photo(args.led_image, args.led_rotate_deg)
        save_png_array(photo, os.path.join(texdir, "panel_photo_keyed.png"))

    def panel_tex(state):
        if state in tex_cache:
            return tex_cache[state]
        path = os.path.join(texdir, ("panel_photo_keyed.png" if photo is not None else "panel_%s.png" % state))
        if photo is None:
            t = time.time()
            save_png_array(painter.paint(state), path)
            log("彩屏贴图 %s（%.1fs，标签：%s）" % (os.path.basename(path), time.time() - t, painter.label_status))
        tex_cache[state] = path
        return path

    mats = MaterialLib()
    ctx = {"scene": scene, "coll": shot, "pm": pm, "ms": ms, "mats": mats, "args": args,
           "panel_tex": panel_tex, "panel_mats": {}}
    views = select_views(args.views)
    report = {"script": SCRIPT_VERSION, "blender": bpy.app.version_string, "device": dev_t,
              "stage": args.stage, "samples": args.samples, "res": args.res, "percent": args.percent,
              "parts_map": pm_path, "hidden_ids": sorted(pm.hidden),
              "paint": {k: {kk: vv for kk, vv in v.items()} for k, v in PAINT.items()},
              "targets": {"grey_Lstar": QC_GREY_LSTAR, "white_Lstar_min": QC_WHITE_LSTAR_MIN,
                          "delta_Lstar_min": QC_DELTA_LSTAR_MIN},
              "unmapped_objects": [o.name for o in ms.unmapped][:50],
              "panel_labels": None, "views": []}
    for v in views:
        log("── 视图 %s ──" % v["name"])
        rep = render_view(ctx, v)
        report["views"].append(rep)
        report["panel_labels"] = painter.label_status
        with open(os.path.join(args.outdir, "qc_report.json"), "w", encoding="utf-8") as f:
            json.dump(report, f, ensure_ascii=False, indent=1, default=str)
    contact_sheet(args.outdir, [v["name"] for v in views])
    ok, lines = summarize(report)
    report["summary"] = {"all_pass": ok, "lines": lines}
    with open(os.path.join(args.outdir, "qc_report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1, default=str)
    log("══ 阶段一核验汇总 ══")
    for ln in lines:
        log(ln)
    log("输出目录：%s（总耗时 %.1fs）" % (args.outdir, time.time() - T0))


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        import traceback
        traceback.print_exc()
        sys.exit(1)
