# V5 洗鞋机组装图纸（A3 横向，格式对齐《V4洗鞋机-组装图纸.pdf》）
# 输入：lineart.py 生成的视图 PNG、3D 模型的整机外观渲染、V5 BOM 表
# 用法：python3 make_drawings.py <视图目录> <整机外观 PNG> <BOM xlsx> <输出 PDF>
import json, os, sys
import numpy as np
import pymupdf as fitz
import openpyxl

VIEWDIR, RENDER, BOM, OUTPDF = sys.argv[1:5]
FONT = "/System/Library/Fonts/Hiragino Sans GB.ttc"
FN = "hs"
F = fitz.Font(fontfile=FONT)
K = 72 / 25.4                     # mm → pt
DATE, VER = "2026-10-22", "V5.0-D1"
TOTAL = 5
meta = json.load(open(os.path.join(VIEWDIR, "views.json"), encoding="utf-8"))
INDEX = {v: int(k) for k, v in meta["index"].items()}

BLACK = (0.08, 0.09, 0.1); GREY = (0.45, 0.47, 0.5); RED = (0.75, 0.1, 0.08); BLUE = (0.12, 0.31, 0.62)

def P(x, y): return fitz.Point(x * K, y * K)

def text(pg, x, y, s, size=7, color=BLACK, align="l", rotate=0):
    s = s.replace("−", "-").replace("Ø", "Φ")     # Hiragino 无数学负号
    w = F.text_length(s, fontsize=size) / K
    if rotate == 0:
        dx = {"l": 0, "c": -w / 2, "r": -w}[align]
        pg.insert_text(P(x + dx, y), s, fontsize=size, fontname=FN, color=color)
    else:   # 竖排（自下而上），x,y 为文字中心线的中点
        pg.insert_text(P(x, y + w / 2), s, fontsize=size, fontname=FN, color=color, rotate=90)

def line(pg, x1, y1, x2, y2, w=0.35, color=BLACK, dashes=None):
    pg.draw_line(P(x1, y1), P(x2, y2), color=color, width=w, dashes=dashes)

def arrow(pg, x, y, dx, dy, size=1.6, color=BLACK):
    n = (dx * dx + dy * dy) ** 0.5; dx, dy = dx / n, dy / n
    px, py = -dy, dx
    pts = [P(x, y), P(x - dx * size + px * size * 0.32, y - dy * size + py * size * 0.32),
           P(x - dx * size - px * size * 0.32, y - dy * size - py * size * 0.32)]
    sh = pg.new_shape(); sh.draw_polyline(pts); sh.finish(color=color, fill=color, closePath=True, width=0.2); sh.commit()

# ---------- 图框与标题栏 ----------
def frame(pg, title, no, scale, sheet):
    pg.draw_rect(fitz.Rect(5 * K, 5 * K, 415 * K, 292 * K), color=GREY, width=0.3)
    pg.draw_rect(fitz.Rect(20 * K, 10 * K, 410 * K, 287 * K), color=BLACK, width=0.9)
    x0, y0 = 230, 245
    pg.draw_rect(fitz.Rect(x0 * K, y0 * K, 410 * K, 287 * K), color=BLACK, width=0.8)
    line(pg, x0, 255, 410, 255, 0.5)
    for y in (263, 271, 279): line(pg, x0, y, 410, y, 0.3)
    for x in (245, 320, 335): line(pg, x, 255, x, 287, 0.3)
    text(pg, x0 + 3, 251.6, title, 10.5)
    text(pg, 407, 251.6, "V5 洗鞋机", 9, align="r")
    rows = [("项目", "V5 立式旋转刷洗鞋机", "图号", no), ("比例", scale, "张次", f"第 {sheet} 张 共 {TOTAL} 张"),
            ("投影", "第一角画法 · 单位 mm", "版本", VER), ("设计", "Claude（AI 生成）", "日期", DATE)]
    for i, (a, b, c, d) in enumerate(rows):
        y = 255 + 8 * i + 5.4
        text(pg, 237.5, y, a, 7.5, align="c"); text(pg, 248, y, b, 7.5)
        text(pg, 327.5, y, c, 7.5, align="c"); text(pg, 338, y, d, 7.5)
    text(pg, 24, 283.5, "概念设计 · 未经样机验证 · 不可用于开模", 8, RED)

# ---------- 视图放置与坐标映射 ----------
class View:
    def __init__(self, pg, key, x0, y0, label=None):
        v = meta["views"][key]
        self.key, self.ratio = key, v["ratio"]
        self.u0, self.u1, self.v0, self.v1 = v["win"]
        self.x0, self.y0 = x0, y0
        self.w, self.h = (self.u1 - self.u0) / self.ratio, (self.v1 - self.v0) / self.ratio
        self.x1, self.y1 = x0 + self.w, y0 + self.h
        pg.insert_image(fitz.Rect(x0 * K, y0 * K, self.x1 * K, self.y1 * K), filename=os.path.join(VIEWDIR, f"{key}.png"))
        self.idx = np.load(os.path.join(VIEWDIR, f"{key}_idx.npy"))
        if label: text(pg, x0, y0 - 2.5, label, 9)
    def uv(self, p):
        x, y, z = p
        return {"front": (x, z), "BB": (x, z), "left": (-y, z), "AA": (-y, z),
                "top": (x, y), "CC": (x, y), "DD": (x, y)}[self.key]
    def map(self, p):
        u, v = self.uv(p)
        return self.x0 + (u - self.u0) / self.ratio, self.y0 + (self.v1 - v) / self.ratio
    def owner(self, p):
        # 锚点所在像素的零件名，用来核对气球指的是不是那个零件
        x, y = self.map(p)
        H, W = self.idx.shape
        c = int((x - self.x0) / self.w * W); r = int((y - self.y0) / self.h * H)
        if not (0 <= r < H and 0 <= c < W): return None
        i = int(self.idx[r, c]); return meta["index"].get(str(i)) if i else None

MISMATCH = []
def balloons(pg, view, items, left_x, right_x, ylim=(14, 240), split=None):
    split = split if split is not None else (view.x0 + view.x1) / 2
    pts = []
    for code, p in items:
        ax, ay = view.map(p)
        own = view.owner(p)
        if own is None or not own.startswith(code):
            MISMATCH.append((view.key, code, own))
        pts.append((code, ax, ay))
    for side, cx in (("L", left_x), ("R", right_x)):
        grp = sorted([q for q in pts if (q[1] < split) == (side == "L")], key=lambda q: q[2])
        if not grp: continue
        ys, gap = [], 7.4
        for _, _, ay in grp:
            y = max(ay, ylim[0])
            if ys and y < ys[-1] + gap: y = ys[-1] + gap
            ys.append(y)
        over = ys[-1] - ylim[1]
        if over > 0: ys = [y - over for y in ys]
        for (code, ax, ay), y in zip(grp, ys):
            r = 3.3
            ex = cx + (r if side == "L" else -r)
            line(pg, ex, y, ax, ay, 0.3)
            pg.draw_circle(P(ax, ay), 0.55 * K, color=BLACK, fill=BLACK)
            pg.draw_circle(P(cx, y), r * K, color=BLACK, fill=(1, 1, 1), width=0.5)
            text(pg, cx, y + 1.25, code, 6.2, align="c")

def dim_h(pg, view, a, b, at, off, label, ext_from=None):
    (x1, y1), (x2, y2) = view.map(a), view.map(b)
    y = at
    for x, yy in ((x1, y1 if ext_from is None else ext_from), (x2, y2 if ext_from is None else ext_from)):
        line(pg, x, yy + (0.8 if y > yy else -0.8), x, y + (1.2 if y > yy else -1.2), 0.25)
    line(pg, x1, y, x2, y, 0.3); arrow(pg, x1, y, -1, 0); arrow(pg, x2, y, 1, 0)
    text(pg, (x1 + x2) / 2, y - 1.0, label, 7, align="c")

def dim_v(pg, view, a, b, at, label, ext_from=None):
    (x1, y1), (x2, y2) = view.map(a), view.map(b)
    x = at
    for yy, xx in ((y1, x1 if ext_from is None else ext_from), (y2, x2 if ext_from is None else ext_from)):
        line(pg, xx + (0.8 if x > xx else -0.8), yy, x + (1.2 if x > xx else -1.2), yy, 0.25)
    line(pg, x, y1, x, y2, 0.3); arrow(pg, x, y1, 0, 1); arrow(pg, x, y2, 0, -1)
    text(pg, x - 1.0, (y1 + y2) / 2, label, 7, rotate=90)

def ruler(pg, view, x, levels, label_x, axis="z"):
    # 纵向高度标尺：竖线 + 刻度 + 右侧标签（自动错开）
    ys = [view.map((0, 0, z))[1] if axis == "z" else None for z, _ in levels]
    line(pg, x, min(ys), x, max(ys), 0.3)
    order = sorted(range(len(levels)), key=lambda i: ys[i])
    placed = []
    for i in order:
        y = ys[i]
        ty = y if not placed or y >= placed[-1] + 3.4 else placed[-1] + 3.4
        placed.append(ty)
        line(pg, x - 1.5, y, x + 1.5, y, 0.3)
        line(pg, x + 1.5, y, label_x - 1, ty, 0.2, GREY)
        text(pg, label_x, ty + 1.1, levels[i][1], 6.5)

def notes(pg, x, y, title, lines_, width=150, size=7):
    text(pg, x, y, title, 8.5)
    y += 5.5
    for s in lines_:
        # 按宽度折行
        buf = ""
        for ch in s:
            if F.text_length(buf + ch, fontsize=size) / K > width:
                # 尽量在空格或标点处折行，避免把数字拆开
                cut = max(buf.rfind(c) for c in " ；，、。）")
                head, tail = (buf[:cut + 1], buf[cut + 1:]) if cut > 8 else (buf, "")
                text(pg, x, y, head, size); y += size * 0.5 + 1.6; buf = "   " + tail.lstrip()
            buf += ch
        text(pg, x, y, buf, size); y += size * 0.5 + 2.4
    return y

doc = fitz.open()
def new_page():
    pg = doc.new_page(width=420 * K, height=297 * K)
    pg.insert_font(fontname=FN, fontfile=FONT)
    return pg

# =============== 第 1 张：总装图 · 三视图（1:6） ===============
pg = new_page()
frame(pg, "总装图 · 三视图", "SW5-000-01", "1:6", 1)
fv = View(pg, "front", 48, 20, "主视图")
lv = View(pg, "left", 160, 20, "左视图")
tv = View(pg, "top", 48, 160, "俯视图")
# 尺寸
dim_v(pg, fv, (0, 0, 0), (0, 0, 710), 26, "710")
dim_v(pg, fv, (0, 0, 0), (0, 0, 600), 32, "600")
dim_v(pg, fv, (0, 0, 0), (0, 0, 100), 37.5, "100")
dim_h(pg, fv, (-260, 0, -12), (260, 0, -12), 151, 0, "520")
dim_h(pg, lv, (0, 210, -12), (0, -210, -12), 151, 0, "420")
dim_h(pg, lv, (0, 210, 710), (0, 30, 710), 16, 0, "180")
dim_h(pg, lv, (0, 30, 710), (0, -210, 710), 16, 0, "240（翻盖）")
dim_h(pg, tv, (-260, -210, 0), (260, -210, 0), 259, 0, "520")
dim_v(pg, tv, (0, -210, 0), (0, 210, 0), 142.5, "420")
balloons(pg, fv, [("E01", (-150, 0, 712)), ("A04", (60, 0, 680)), ("A06", (150, 0, 610)), ("A05", (-60, 0, 602)),
                  ("G03", (-50, 0, 545)), ("A09", (-120, 0, 350)), ("A03", (-257.5, 0, 250)), ("A01", (-150, 0, 50)), ("A07", (-220, 0, -6))],
         41, 150, ylim=(16, 146), split=1e9)
balloons(pg, lv, [("A05", (0, -100, 602.5)), ("A03", (0, 0, 400)), ("A01", (0, 0, 50)),
                  ("G06", (0, 255, 50)), ("E11", (0, 235, 30)), ("A07", (0, -170, -6))],
         150, 262, ylim=(16, 146), split=1e9)
balloons(pg, tv, [("G06", (-200, 300, 0)), ("E01", (-150, 90, 0)), ("A04", (-60, 120, 0)), ("F04", (176, 160, 0)),
                  ("E07", (190, 70, 0)), ("A06", (150, 26, 0)), ("A05", (-60, -90, 0)), ("A03", (-257.5, -100, 0))],
         41, 150, ylim=(160, 252), split=1e9)
pg.insert_image(fitz.Rect(268 * K, 128 * K, 404 * K, 221.5 * K), filename=RENDER)
pg.draw_rect(fitz.Rect(268 * K, 128 * K, 404 * K, 221.5 * K), color=GREY, width=0.3)
text(pg, 270, 226, "整机外观（示意渲染）", 7, GREY)
notes(pg, 270, 26, "说明", [
    "1. 外形 520 × 420 × 710 mm（宽 × 深 × 高，不含脚垫 12）。",
    "2. 空载质量 ≤16 kg（目标）。",
    "3. 尺寸为设计目标值，未经样机验证。",
    "4. 相对 V5 方案初稿：高度 660 → 710、撑臂离轴心 80，均为 3D 建模核算结果，已同步到方案和 BOM。",
    "5. 前部为顶开翻盖（茶色 PC），后部为顶部干区（清水箱、Z 电机、预紧电机、进水阀）。",
    "6. 剖切位置：A–A 过左鞋位中心 X = −115；B–B 过两鞋撑轴心 Y = −40；C–C 俯剖 Z = 80；D–D 俯剖 Z = 690（坐标原点在底座底面中心，X 向右、Y 向后、Z 向上）。",
    "7. 气球编号即 BOM 零件号，见第 5 张。",
], width=130)

# =============== 第 2 张：剖视图 A–A（1:3） ===============
pg = new_page()
frame(pg, "剖视图 A–A（左鞋位中心纵剖）", "SW5-000-02", "1:4", 2)
av = View(pg, "AA", 48, 24, "A–A（X = −115，从左向右看；前 → 右）")
balloons(pg, av, [
    ("E01", (-115, 90, 655)), ("A04", (-115, 120, 708)), ("A08", (-115, 208, 350)), ("B06", (-70, 172, 560)),
    ("B05", (0, 179.5, 590)), ("B07", (-115, 168, 450)), ("C04", (-85, 125, 448)), ("C02", (-115, 116, 465)),
    ("C03", (-115, 77, 452)), ("C05", (-115, 22, 400)), ("F02", (0, 176, 48)), ("G02", (-115, 125, 23)), ("F03", (-115, 50, 53)),
    ("X01", (-115, -20, 450)), ("D02", (-115, -45, 420)), ("D01", (-115, -120, 300)), ("A05", (-115, -100, 602.5)),
    ("D03", (0, -175, 380)), ("A09", (-115, -207.5, 350)), ("A02", (-115, -150, 108)), ("E09", (-60, -171, 123)),
    ("B03", (-115, -40, 130)), ("B02", (-115, -20, 74)), ("E08", (-115, -150, 44)), ("B01", (0, -95, 28)), ("A01", (-115, -208.5, 50)),
], 38, 198, ylim=(27, 236))
ruler(pg, av, 210, [(0, "0 底面"), (100, "100 底座顶"), (110, "110 腔底"), (196, "196 轮毂顶面"), (266, "266 鞋跟底端"),
                     (300, "300 刷头中心下限"), (400, "400 刷头示意位"), (526, "526 刷头中心上限"), (556, "556 鞋尖（45 码）"),
                     (600, "600 腔顶 / 翻盖"), (710, "710 顶面")], 216)
for k, (y_, lab) in enumerate(((-210, "−210 前面板"), (-40, "−40 鞋撑轴心"), (10, "10 大底面"), (172, "172 Z 轴"), (210, "210 后盖"))):
    x_, _ = av.map((0, y_, 0)); line(pg, x_, 216, x_, 219 + 3.6 * (k % 2), 0.3); text(pg, x_, 223.5 + 3.6 * (k % 2), lab, 6.3, align="c")
line(pg, av.map((0, 210, 0))[0], 217.5, av.map((0, -210, 0))[0], 217.5, 0.3)
notes(pg, 280, 26, "说明", [
    "1. 剖切平面过左鞋位中心 X = −115；斜线区为剖面。",
    "2. 示意鞋为 45 码，鞋头朝上、大底朝后（Y = 10）；鞋跟底端离轮毂 70，下方留空给刷头下沿上翻毛。",
    "3. 撑臂离轴心 80，从轮毂横向伸出，沿鞋带一侧鞋外上升后插入鞋口。",
    "4. 刷头示于中段 Z = 400；刷头中心行程 300～526，上限受顶部干区底板限制。",
    "5. 刷压：恒力弹簧 C04 约 6 N 打底，预紧电机 C01 经六角轴、小丝杠推动增压簧座横梁（C02），增压簧 C06 再加 0～16 N；霍尔 C07 测滑块位移换算刷压。",
    "6. 立管顶面高出最高水位 ≥40；轮毂外有迷宫伞罩。",
    "7. 喷淋条 E05 在两侧后角，本剖面看不到，见 B–B。",
], width=120)

# =============== 第 3 张：剖视图 B–B（1:3） ===============
pg = new_page()
frame(pg, "剖视图 B–B（鞋撑轴心横剖）", "SW5-000-03", "1:4", 3)
bv = View(pg, "BB", 50, 28, "B–B（Y = −40，从前向后看）")
balloons(pg, bv, [
    ("A04", (-100, 0, 660)), ("A05", (-60, -40, 602.5)), ("E05", (-200, 0, 400)), ("X01", (-90, -40, 470)),
    ("A02", (-231.75, -40, 300)), ("A03", (-257.5, -40, 200)), ("D03", (0, -40, 250)), ("D01", (-115, -40, 191)), ("B03", (-115, -40, 130)),
    ("B02", (-95, -40, 74)), ("G02", (-200, 0, 25)), ("A01", (-150, -40, 1.5)), ("A07", (-220, 0, -6)),
    ("A06", (150, 0, 610)), ("B06", (70, 0, 590)), ("B05", (0, 0, 500)), ("B07", (175, 0, 450)), ("X02", (90, -40, 470)),
    ("E05", (200, 0, 300)), ("B08", (150, -40, 119)), ("F03", (60, 0, 53)), ("F01", (30, 0, 30)), ("G01", (180, 0, 18)), ("G05", (230, 0, 25)),
], 40, 198, ylim=(31, 236))
dim_h(pg, bv, (-115, 0, 725), (115, 0, 725), 20, 0, "230（两鞋撑中心距）")
dim_h(pg, bv, (-260, 0, -12), (260, 0, -12), 221, 0, "520")
ruler(pg, bv, 210, [(0, "0 底面"), (100, "100 底座顶"), (110, "110 腔底"), (170, "170 立管顶面"), (196, "196 轮毂顶面"),
                     (266, "266 鞋跟底端"), (420, "420 中隔板顶"), (556, "556 鞋尖（45 码）"), (600, "600 腔顶 / 翻盖"), (710, "710 顶面")], 216)
notes(pg, 280, 26, "说明", [
    "1. 剖切平面过两鞋撑轴心 Y = −40；斜线区为剖面。",
    "2. 两鞋撑中心距 230，旋转包络 Ø170；中隔板 D03 防串水。",
    "3. θ 旋转：一个 42 步进电机 B01 经 GT2 同步带 5:1 同时驱动两鞋撑（B02），零位霍尔 B08 定大底朝向。",
    "4. 刷头组在鞋的后方（Y = 10～43），本剖面被鞋遮挡，见 A–A。",
    "5. 喷淋条 E05 固定在后角，不随滑架运动；柱底对接喷嘴 E06 从下方射入中空鞋撑。",
    "6. 底部电气舱：强电只在电源 G02 一次侧和 PTC F01 回路。",
], width=120)

# =============== 第 4 张：剖视图 C–C / D–D（1:4） ===============
pg = new_page()
frame(pg, "剖视图 C–C / D–D（底部电气舱、顶部干区俯剖）", "SW5-000-04", "1:4", 4)
cv = View(pg, "CC", 42, 28, "C–C（Z = 80，从上向下看；前 → 下）")
dv = View(pg, "DD", 232, 28, "D–D（Z = 690，从上向下看；前 → 下）")
balloons(pg, cv, [
    ("G06", (-200, 280, 0)), ("G02", (-155, 125, 0)), ("E10", (-150, 0, 0)), ("F03", (-60, 50, 0)),
    ("E08", (-100, -150, 0)), ("E03", (-185, -150, 0)), ("A01", (-258.5, -100, 0)),
    ("E11", (168, 250, 0)), ("F02", (0, 176, 0)), ("F01", (0, 128, 0)), ("F05", (52, 128, 0)), ("G01", (140, 110, 0)), ("G05", (230, 75, 0)),
    ("B02", (60, -14, 0)), ("B01", (15, -110, 0)), ("G04", (0, -185, 0)), ("E04", (167, -155, 0)),
], 33, 197, ylim=(30, 178))
balloons(pg, dv, [
    ("A08", (-100, 207.5, 0)), ("E01", (-150, 110, 0)), ("C01", (-35, 172, 0)), ("A03", (-257.5, -100, 0)), ("A05", (-100, -90, 0)),
    ("B04", (0, 172, 0)), ("E02", (152, 172, 0)), ("E07", (190, 70, 0)), ("A04", (60, 32, 0)), ("A06", (150, 26, 0)),
], 223, 386, ylim=(30, 178))
dim_h(pg, cv, (-260, -210, 0), (260, -210, 0), 178, 0, "520")
dim_h(pg, dv, (-250, 36, 0), (135, 36, 0), 178, 0, "385（清水箱前段）")
notes(pg, 42, 192, "说明（C–C）", [
    "1. 风机 F02 → PTC F01 → 风道 F03 → 两鞋撑柱底升管，经柱内通道吹入鞋内。",
    "2. 同步带 B02 为一条闭环带：16T 主动轮（B01）+ 2 × 80T 从动轮（鞋撑转轴 B03）。",
    "3. 漏水探针（G04）在舱底前部；舱底开排水孔。",
    "4. 排水软管 E11、电源线 G06 从后盖板引出。",
], width=165)
notes(pg, 232, 192, "说明（D–D）", [
    "5. 清水箱 E01 为 L 形，约 5 L，避开 Z 电机 B04、预紧电机 C01 和进水阀 E02。",
    "6. 洗涤剂投放杯 E07 在干区右前；翻盖 A05 铰链轴线 Y = 26。",
    "7. 干区底板（A04 的一部分）兼作滴水檐，与腔体之间隔开。",
], width=170)

# =============== 第 5 张：明细栏 ===============
pg = new_page()
frame(pg, "明细栏", "SW5-000-05", "—", 5)
wb = openpyxl.load_workbook(BOM, data_only=True); ws = wb["BOM明细"]
rows = []
for r in ws.iter_rows(min_row=2, values_only=True):
    if r[1] and isinstance(r[0], int):
        rows.append((str(r[0]), r[1], r[3], str(r[6]), r[5] or ""))
cols = [("序号", 9), ("代号", 12), ("名称", 70), ("数量", 10), ("材料 / 工艺", 54)]
RH = 7.0
def table(x0, y0, data):
    x = x0
    pg.draw_rect(fitz.Rect(x0 * K, y0 * K, (x0 + sum(w for _, w in cols)) * K, (y0 + RH) * K), color=None, fill=(0.86, 0.93, 0.93))
    for (h, w) in cols:
        text(pg, x + w / 2, y0 + 4.7, h, 7, align="c"); x += w
    for i, row in enumerate(data):
        y = y0 + RH * (i + 1)
        x = x0
        for (h, w), val in zip(cols, row):
            s = str(val)
            while F.text_length(s, fontsize=6.6) / K > w - 2 and len(s) > 1: s = s[:-2] + "…"
            text(pg, x + (w / 2 if h in ("序号", "数量", "代号") else 1.2), y + 4.7, s, 6.6, align="c" if h in ("序号", "数量", "代号") else "l")
            x += w
    W = sum(w for _, w in cols); n = len(data) + 1
    for i in range(n + 1): line(pg, x0, y0 + RH * i, x0 + W, y0 + RH * i, 0.3 if 0 < i < n else 0.6)
    x = x0
    for h, w in cols:
        line(pg, x, y0, x, y0 + RH * n, 0.3); x += w
    line(pg, x0 + W, y0, x0 + W, y0 + RH * n, 0.3)
half = (len(rows) + 1) // 2
table(24, 14, rows[:half])
table(24 + 155 + 8, 14, rows[half:])
notes(pg, 24, 236, "", [
    f"数量为每台用量，共 {len(rows)} 行，与《V5洗鞋机-BOM.xlsx》一致；单价、小计和毛利见 BOM 表。",
    "A10、G07、H、I 类为未建模项（紧固件、线束、包装、人工）；示意鞋 X01 / X02 不在 BOM 内。",
], width=195)

doc.save(OUTPDF, garbage=4, deflate=True)
print("pages", len(doc), "->", OUTPDF)
if MISMATCH:
    print("气球锚点与零件不符：")
    for m in MISMATCH: print("  ", m)
