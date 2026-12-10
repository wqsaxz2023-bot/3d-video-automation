# 内衣精灵主图 · 0.7kg 波轮 4K 代码渲染

按用户提供的主图（`reference/主图参考_1265.png`）的版式、背景和文字，用代码重绘 4K 方图；产品只取自
桌面素材库 `途特洗衣机/0.7kg波轮/03_参数资料/桌面洗衣机_stp.obj`（只读，未改动、未复制）。
不调用任何生成式图像模型、外部模型或付费 API。

## 成品

| 文件 | 说明 |
|---|---|
| `output/内衣精灵主图_4K_3840.png` | 3840×3840 无损 PNG（2×2 超采样） |
| `output/内衣精灵主图_4K_3840.jpg` | 同图 JPG（质量 95，4:4:4），电商后台上传用 |
| `output/对比_参考图vs4K渲染.jpg` | 左：参考主图；右：本次渲染 |

## 三层合成（web/index.html）

1. **背景**（`js/background.js`）：天空竖向渐变色值按参考图逐行取样；白色圆台面左边缘按参考图逐行实测；4K 下叠 ±1 级抖动防色带。
2. **产品**（`js/product.js`）：Three.js r180 物理材质 + 代码搭建的棚拍环境光（窄条窗光、左侧竖条灯、顶灯、轮廓灯），后左主光 VSM 柔和投影 + 接地阴影，透明输出。
3. **文字**（`js/overlay.js`）：内容与位置沿用参考图，每段的墨迹外框在参考图上实测（`config/layout.json → texts[].box`），代码按字高定字号、按宽度定横向缩放（“一键洗涤”“售后无忧”按字距），字体为系统自带兰亭黑 SC Heavy/Demibold（`tools/extract_ttc.py` 从系统 .ttc 拆出，放在 `build/fonts/`）。

## 产品几何与材质

| 角色 | 零件（连通分量号） | 材质 |
|---|---|---|
| 机身 | 61 | 石墨灰细腻金属漆 |
| 底座 | 52 | 黑色哑光塑料 |
| 上盖面板 | 70 | 黑色钢化玻璃，面板图案代码绘制（`js/panel.js`） |
| 上盖侧沿 | 79、71 | 黑色亮面 |
| 口沿圈 + 出水嘴 | 60 | 浅灰哑光塑料（用户实拍 `reference/口沿颜色实拍.webp` 取色） |
| 其他可见小件 | 29 个 | 深色塑料/橡胶 |

- OBJ：479 万顶点 / 958 万三角面，单位 mm，Y 向上，外形 319×339×319mm（与“宽 33 × 深 33 × 高 35cm”一致）；正面 = 出水嘴 = +X，铰链在 -X。
- 从 73 个方向渲染零件 ID，统计可见像素，99 个连通分量里只有 35 个外部可见；内部件不加载（`build/visibility.json`）。
- 几何未做任何修改。唯一的着色处理：玻璃顶面用 4 次多项式曲面拟合法线，消除 CAD 三角化在镜面反光上造成的波纹（只改法线，不动顶点）。
- 产品按真实比例渲染。参考图里的机身比真机高约 1.5 倍，这次没有为贴合参考图去拉伸模型。

## 面板图案依据

功能键按用户提供的 UI 贴纸 `reference/UI贴纸_功能键.webp` 核对（贴纸外圆 Ø183mm，按此换算 mm 位置）：
上方从左到右为 标准洗 / 快速洗 / 浸泡洗 / 加热洗（45℃）/ 除菌洗（95℃）/ 脱水，下方为 程序 / 电源 / 启动/暂停。
名称、顺序、位置、图标和图标配色都与贴纸一致，核对图见 `output/功能键核对_贴纸vs渲染.jpg`；平面核对页是 `web/panel_preview.html`。
按用户要求只核对功能键，紫色四段圆环和 8:88 数码沿用参考主图；中间“烘干”与贴纸一致；贴纸上的“川科特”字样、双白圈和刀模线不画。
玻璃盖反光的灯位已调整，9 个功能键都不被反光遮挡（灯位在 `js/product.js → LIGHTING.env.boxes`，`render.py --extra "&envOff=0"` 可逐个关灯排查）。

## 相机角度与原图一致（用户 2026-10-09 要求）

`tools/ref_features.py` 从原图量出紫色圆环椭圆（中心、长短轴比、倾角）、出水嘴尖、产品顶边/左右边/底边，
`tools/fit_camera.py` 用模型真实几何反算相机（只调相机，不改模型比例），结果写进 `web/config/layout.json → product`：
方位 99.9°、俯角 47.3°、竖直视场 30.9°；产品外框 590–1234 × 237–1090，原图约 595–1225 × 235–1081，出水嘴、圆环中心误差在几像素内。
剩余差异来自 AI 原图本身的造型：圆环倾角差约 7°（原图竖边是竖直的，说明相机没歪，是 AI 把面板画斜了）、左肩比真机饱满。
灯光按原图逐点比亮度调过（左侧大面积高光、右侧暗部带亮边、底座近黑、玻璃盖左侧弧形反光），
玻璃盖反光的灯位用 `render.py --extra "&envOff=…&envAdd=…"` 探针确定（`build/probe_grid.png`）。

## 原图改字版（用户 2026-10-09 要求：背景、产品颜色角度都不变，只改一行字）

`tools/edit_original.py` 直接在原图 `reference/原图_改字用.webp` 上把“专注杀菌”改成“一键烘干”：
框外背景拟合平滑渐变去掉原字 → 兰亭黑 Heavy 按原字墨迹框重写，笔画粗细用原字覆盖率标定。
逐像素核对：只有 x 96–430、y 352–445 内有改动，其余像素与原图一致。

| 文件 | 说明 |
|---|---|
| `output/内衣精灵主图_一键烘干_原图版_1265.png/.jpg` | 原尺寸，推荐使用 |
| `output/内衣精灵主图_一键烘干_原图版_3840.png/.jpg` | Lanczos 插值放大到 3840，没有新增细节 |

换别的文字：`clip-python -I tools/edit_original.py --text 新文字`

## 重新渲染

```bash
P=$HOME/Documents/Codex/抖音工作流/bin/clip-python          # numpy/PIL
V=$HOME/Documents/Codex/抖音工作流/runtime/venv/bin/python   # Playwright
$P -I tools/parse_obj.py        # 解析原始 OBJ → build/obj_v.npy, obj_f.npy, segments.json（约 30 秒）
$P -I tools/components.py       # 连通分量 + build/web/full.bin
$V tools/review.py vis          # 多方向可见性 → build/visibility.json
$P -I tools/build_product.py    # 按材质角色导出可见零件 → build/web/product.bin（84MB）
$V tools/render.py --out 1265 --save build/preview.png                          # 快速预览
$V tools/render.py --out 3840 --ss 2 --save output/内衣精灵主图_4K_3840.png --jpg  # 正式 4K
```

浏览器预览：在本目录运行 `python3 -m http.server 8766 --bind 127.0.0.1`，打开 `http://127.0.0.1:8766/web/index.html`
（`?out=1265&cmp=0.5` 会叠加半透明参考图核对对位；`?layer=bg,text` 只看背景+文字）。
取景（方位/俯角/焦距/产品外框）在 `web/config/layout.json → product`，灯光与材质在 `web/js/product.js` 顶部的 `MATERIALS` / `LIGHTING`。
