"""生成外观方案审核页（本地HTML，图片相对路径）。python -I 09_review_page.py <项目目录>"""
import sys, os, json, csv, html
root = sys.argv[1]
d = json.load(open(os.path.join(root, "02_方案", "design.json")))
P = d["params"]
rows = list(csv.DictReader(open(os.path.join(root, "02_方案", "零件处理清单.csv"), encoding="utf-8-sig")))
R = "03_外观渲染/"


def img(fn, cap):
    return f'<figure><img src="{R}{html.escape(fn)}" loading="lazy"><figcaption>{cap}</figcaption></figure>'


rep = {a: b for a, b in d["report"]}
clr = rep["离地间隙(前轮着地 Z=-317.5)"]
reach = rep["髋点(-650,-70)到中轴距离/最远踏点"]
params = [
    ("驱动方式", "前置中轴 → 链条 → 左后轮单边驱动（右后轮自由转），固定齿：前蹬前进、后蹬倒车"),
    ("中轴位置", f"原坐标 X={P['BB'][0]}, Z={P['BB'][1]}（转向立柱下方、纵管夹座P068上方）；中轴离地 {clr['中轴中心高']} mm"),
    ("曲柄 / 脚踏", f"曲柄 {P['crank']:.0f} mm；脚踏中心距车中心 ±{(P['pedal_dy'][0]+P['pedal_dy'][1])/2:.0f} mm；脚踏最低点离地 {clr['脚踏最低']} mm"),
    ("链轮 / 速比", f"前 {P['front_T']}T / 后 {P['rear_T']}T，速比 {P['gear_ratio']}；Ø200轮每圈踏行 {P['m_per_crank_rev']} m，60 rpm ≈ {P['kmh_at_60rpm']} km/h"),
    ("链条", f"1/2\"×1/8\"，计算 {P['chain_links_calc']} 节 → 取 {P['chain_links_use']} 节；左侧链线距车中心 {P['chainline_dy']} mm；上下各一个导轮绕开座椅和后车身前唇"),
    ("链罩", f"唯一新开模；全包链条与两个导轮，后端插入后车身；最低点离地 {clr['链罩最低']} mm"),
    ("刹车", "原左侧操纵杆外壳(P023/P025)改作手刹杆 → 拉线 → 右后抱闸鼓（装在原右电机齿轮箱位置）"),
    ("人机(估算)", f"髋点估算(-650,-70)到中轴 {reach[0]} mm，最远踏点 {reach[1]} mm → 适合腿长约 42–45 cm（约 4–6 岁），详细阶段用人体模型复核"),
    ("干涉检查", f"脚踏+鞋体扫掠：{rep['脚踏+鞋体扫掠(5mm余量) 碰到的保留件']}；链罩(+3mm)：{rep['链罩(+3mm) 与保留件重叠点数']}"),
]
risks = [
    "原STEP无零件名，零件名称是我按形状/位置/颜色识别的，需要你们工程确认（尤其 P023/P025 原功能、P027 旋钮、P067/P068 夹座与 P055 扳手的用途）。",
    "原模型中后轮中心比前轮高 12.5 mm（后轮悬空），渲染时整车绕前轮着地点后仰 1.06° 落地；需确认原车实际轮位。",
    "后车身 P088 需在左侧前唇开约 12 mm 的链条让位口（局部镶件改模），这是除链罩外唯一的模具改动。",
    "左后轮靠原轮辋的齿形驱动口传动，需要原轮辋/齿轮箱输出端的齿形图纸来设计钢制驱动套。",
    "转向打到极限时前轮内侧与脚尖的间隙，需按实际转角(及是否有限位)复核；必要时加转向限位。",
    "固定齿无飞轮：车被推动或下坡时脚踏会跟转。是否改为飞轮+倒刹，需对照 EN71-1:2026 新版骑乘玩具刹车条款，请检测机构确认。",
    "儿童年龄段目前按原车尺寸推定为 4–6 岁；若目标年龄不同，中轴位置/曲柄长度需调整（可用 80 mm 曲柄覆盖更小的孩子）。",
]
legend = ('<div class="legend"><span style="background:#ccced4"></span>保留原件'
          '<span style="background:#f2d91a"></span>保留外壳·改用途'
          '<span style="background:#ff8c00"></span>局部改模'
          '<span style="background:#2673f2"></span>新增外购/钣金/机加(无塑料模)'
          '<span style="background:#1abf40"></span>新开模(链罩)'
          '<span style="background:#ff00bf"></span>取消的电动件</div>')
cnt = {}
for r in rows: cnt[r["脚踏款处理"]] = cnt.get(r["脚踏款处理"], 0) + 1
tbl = "".join(f"<tr class='{'hl' if ('改模' in r['脚踏款处理'] or '开模' in r['脚踏款处理'] or '改用途' in r['脚踏款处理']) else ''}'><td>{html.escape(r['编号'])}</td><td>{html.escape(r['名称(识别)'])}</td><td>{r['类别']}</td><td>{html.escape(r['脚踏款处理'])}</td><td>{html.escape(r['说明'])}</td><td>{r['包围盒mm']}</td></tr>" for r in rows)
doc = f"""<!DOCTYPE html><html lang="zh"><head><meta charset="utf-8"><title>脚踏卡丁车 外观方案 审核稿</title>
<style>
body{{font-family:-apple-system,"PingFang SC",sans-serif;max-width:1200px;margin:24px auto;padding:0 20px;color:#222;line-height:1.6}}
h1{{font-size:26px;margin-bottom:4px}} h2{{margin-top:36px;border-bottom:2px solid #8b1a1a;padding-bottom:4px}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:14px}} figure{{margin:0}} img{{width:100%;border-radius:6px;border:1px solid #ddd}}
figcaption{{font-size:13px;color:#555;text-align:center}} table{{border-collapse:collapse;width:100%;font-size:13px}}
td,th{{border:1px solid #ddd;padding:4px 8px;text-align:left;vertical-align:top}} th{{background:#f3f3f3}} tr.hl td{{background:#fff4e0}}
.legend span{{display:inline-block;width:14px;height:14px;margin:0 4px 0 14px;vertical-align:middle;border:1px solid #999}}
.key{{background:#f7f2ee;border-left:4px solid #8b1a1a;padding:10px 16px}}
</style></head><body>
<h1>儿童卡丁车 · 电动款改脚踏款 — 外观方案（审核稿）</h1>
<div>依据：卡丁车0621.stp（NX 导出，89 个实体）｜日期：2026-11-13｜阶段：外观/总布置，审核通过后再出各零件详细资料</div>
<div class="key"><b>方案要点</b>：原车塑料件 47 个（含轮胎），脚踏款沿用 46 个，只取消 1 个（油门踏板 P087）；其中 P023/P025 外壳不变、改作手刹杆。
模具方面：<b>只新开 1 套（链罩）</b>，另有 <b>1 处局部改模</b>（后车身 P088 链条让位口）。
其余新增件都是钢件/外购件（中轴支架、曲柄脚踏、链轮链条、导轮、后轴、刹车）。电动件（电池、两个电机齿轮箱、开关、按键、油门）全部取消。</div>
<h2>1. 外观效果</h2><div class="grid">
{img('01_脚踏款_左前45.png','脚踏款 左前45°')}{img('00_原电动款_左前45_对比.png','原电动款 同角度对比')}
{img('02_脚踏款_左后45.png','脚踏款 左后45°（链罩一侧）')}{img('03_脚踏款_右前45.png','脚踏款 右前45°')}</div>
<h2>2. 三视图与机构透视</h2><div class="grid">
{img('04_左视图.png','左视图')}{img('05_俯视图.png','俯视图（车头朝左）')}
{img('06_前视图.png','前视图')}{img('07_后视图.png','后视图')}
{img('08_机构透视_左视图(隐藏链罩座椅后车身左后轮).png','机构透视：隐藏链罩、座椅、后车身、左后轮')}{img('09_机构透视_左前45.png','机构透视 左前45°')}</div>
<h2>3. 改动分类</h2>{legend}<div class="grid">
{img('10_改动分类_左前45.png','脚踏款改动分类 左前')}{img('11_改动分类_左后45.png','脚踏款改动分类 左后')}
{img('12_原电动款_取消件高亮.png','原电动款：洋红色为取消件')}{img('13_原电动款_取消件高亮_底部.png','原电动款：取消件（底部视角）')}</div>
<h2>4. 关键参数</h2><table>{''.join(f'<tr><th style="width:120px">{a}</th><td>{html.escape(str(b))}</td></tr>' for a,b in params)}</table>
<h2>5. 待确认事项 / 风险</h2><ol>{''.join(f'<li>{html.escape(x)}</li>' for x in risks)}</ol>
<h2>6. 零件处理清单</h2><p>统计：{'，'.join(f'{k} {v} 行' for k,v in cnt.items())}（高亮行是有改动的件）</p>
<table><tr><th>编号</th><th>名称(识别)</th><th>类别</th><th>脚踏款处理</th><th>说明</th><th>包围盒 mm</th></tr>{tbl}</table>
<h2>7. 审核通过后的下一步</h2><ol><li>中轴支架、导轮支架、后轴承座的钣金图和焊接图</li><li>链罩 3D 造型、拔模、分型面和卡扣/螺丝柱设计</li><li>P088 让位口的改模镶件图</li><li>后驱动轴、轮毂驱动套的机加工图（需要原轮辋齿形）</li><li>外购件规格书（中轴、曲柄、脚踏、链轮、链条、导轮、抱闸）</li><li>装配顺序说明和爆炸图</li></ol>
</body></html>"""
open(os.path.join(root, "外观方案_审核稿.html"), "w", encoding="utf-8").write(doc)
print("ok")
