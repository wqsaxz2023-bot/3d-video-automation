# 双筒洗衣机 · 三维功能演示（HTML + Three.js）

本工程只用本机工具：Three.js r180（浏览器渲染）、Playwright 无头 Chromium（逐帧截图）、FFmpeg（编码）、
Blender 4.5（仅用于从原始 OBJ 抽取零件并适度抽稀）。**不调用任何生成式视频/图像模型、付费 API 或云 GPU。**

- 模型审查报告：[review/模型审查报告.md](review/模型审查报告.md)
- 审核静帧：`review/stills/`
- 交互预览：`web/index.html`
- 原始素材：`assets/`（只读，SHA256 与桌面素材库一致，从未改写）

## 1. 打开交互预览

```bash
cd web && python3 -m http.server 8765 --bind 127.0.0.1
```

浏览器访问 `http://127.0.0.1:8765/index.html`（需要本地 HTTP，不能直接双击 file://）。

| 操作 | 说明 |
|---|---|
| 播放/暂停、空格 | 30 秒分镜播放 |
| 时间轴拖动 | 任意时刻定格 |
| 镜头按钮、←/→ | 跳到 9 个分镜：360°展示 / 双桶开盖 / 不锈钢内桶特写 / 洗涤运动示意 / 脱水示意 / 操作控制区 / 加热洗·巴氏除菌 / 烘干 / 收尾（共 44 秒） |
| 自由视角 | 鼠标环绕/缩放（关闭后回到分镜机位） |
| 着色 | 真实材质 / 零件角色核验（伪彩色+图例）/ MTL 历史色（仅审核） |

版本：`?variant=horizontal` 为横版（左右双筒），默认竖版；界面底栏“版本”可切换。横版分镜 `web/config/storyboard_horizontal.json` 由 `tools/make_storyboard_horizontal.py` 从竖版生成（时间轴/显示/字幕沿用，机位与标注锚点重设）。

URL 参数：`?detail=0` 只加载 15MB 轻量模型（低配快速）；`?quality=fast` 关闭 AO/MSAA；`?t=12` 从第 12 秒开始；`?autoplay=0`。

## 2. 修改分镜（不用改代码）

`web/config/storyboard.json`：镜头机位（`shots[].camera.keys`）、门开合角度（`tracks.doorUpper/doorLower`，度）、
内桶转速（`tracks.drumUpperRpm`，转/分，自动积分为角度）、门体透视（`tracks.doorGhost`）、字幕/角标/实拍小窗/3D 标注。
时间轴是确定性的：任意时刻都能直接求值，所以浏览器预览与逐帧导出完全一致。

功能动画（烘干/加热洗）：`web/js/functions.js`；参数在 `storyboard*.json → functions`（X 光透视零件、粒子路径、水位/水温/发光轨道），由 `tools/add_function_shots.py` 与 `tools/function_paths.py` 生成（竖版盛水筒组件 −90° 装配，坐标自动旋转）。
零件识别辅助：`tools/xray_parts.py`（内部零件伪彩色+ID）、`tools/part_sheet.py`（单零件识别图）。

门玻璃触控显示：`web/js/panel.js` 按显示贴设计稿（`reference/显示贴设计稿_戴森滚筒显示贴_2050100277.jpg`）用 Canvas 代码绘制，上下门同款，尺寸见 `parts_map.json → panel.radius_m`（0.065 = Ø13cm）。
亮灭、数码管、指示灯、触控涟漪由 `storyboard.json → panels` 控制；指示灯 id：forbid/washing/lock/drying/canopen/hosting/sterilizing/wifi。版式核对：`tools/panel_compare.py`。

## 3. 零件与校正配置

`web/config/parts_map.json` 由 `tools/build_parts_map.py` 生成：零件材质角色、对象级刚体校正、门铰链与内桶转轴分组，
每项写明依据与核验状态（geometry / photo / user / inferred）。所有校正都是对象矩阵变换，不改顶点。

## 4. 导出

```bash
# 审核静帧（2× 超采样后缩到 1920×1080）
$HOME/Documents/Codex/抖音工作流/runtime/venv/bin/python tools/capture.py batch --spec review/still_spec.json --size 1920x1080 --scale 2 --outdir build/stills_2x
# 轻量 MP4 测试（无损 PNG 帧序列 → H.264 BT.709）
tools/export_mp4.sh light_540p_v1 960x540
# 1080p 测试
tools/export_mp4.sh test_1080p 1920x1080
# 横版
tools/export_mp4.sh light_540p_h 960x540 0 30 18 "&variant=horizontal"
$HOME/Documents/Codex/抖音工作流/runtime/venv/bin/python tools/capture.py batch --spec review/still_spec_horizontal.json --size 1920x1080 --scale 2 --outdir build/stills_2x --extra "&variant=horizontal"
```

帧序列断点续渲（已存在的帧跳过）。

### 正式 4K 成片

```bash
tools/render_4k.sh vertical      # → renders/双筒洗衣机_功能演示_竖版_4K.mp4
tools/render_4k.sh horizontal    # → renders/双筒洗衣机_功能演示_横版_4K.mp4
```

Playwright 无头 Chromium 以 1920×1080 布局、设备像素比 2 逐帧渲染为 3840×2160 无损 PNG（`build/frames/final4k_*`，可断点续渲），
FFmpeg 编码 H.264 High@5.2、CRF 16、yuv420p、BT.709、30fps；脚本自动核对帧尺寸、帧数并完整解码校验（`renders/*.probe.json`）。
成片文案已去掉“示意/代码绘制/预览/待审核”等制作提示（2026-10-09）。

## 5. 重建流程（从原始 OBJ 开始）

```bash
P=$HOME/Documents/Codex/抖音工作流/bin/clip-python
$P -I tools/obj_audit.py assets/洗衣机-0611-改_x_t.obj build/obj_audit.json   # 流式审查 700MB OBJ（约 30 秒、<1GB 内存）
$P -I tools/glb_audit.py web/assets/washer_base.glb build/glb_audit.json --dump-npz build/glb_geom.npz
$P -I tools/analyze_rig.py        # 门校正方向、提升筋/转轴几何
$P -I tools/hinge_sweep.py        # 铰链轴碰撞扫描
$P -I tools/extract_parts_obj.py  # 按字节区间抽取 31 个关键零件（高精度）
$P -I tools/fill_bezel_pockets.py  # 去掉面框 4 处圆坑（用户 2026-10-09 要求），只改抽取副本
$P -I tools/knockouts.py          # 后壳上方出风口敲落孔：竖版剪 K_B、横版剪 K_A → rear_shell_v/h.obj
tools/run_detail.sh               # Blender 逐批抽稀（一次只开一个 Blender，峰值约 1.3GB）；后壳另跑 rear_shell_v rear_shell_h
$P -I tools/build_parts_map.py    # 生成 web/config/parts_map.json
```

## 6. 素材引用

| 文件 | 来源 | 说明 |
|---|---|---|
| `assets/洗衣机-0611-改_x_t.obj/.mtl` | 桌面素材库 03_参数资料 | 原件副本，只读 |
| `web/assets/washer_base.glb` | 2026-10-06 工程 `双桶洗衣机_代码视频模板/assets/product/washer.glb` | 240 零件轻量 GLB，SHA256 2d7b59b7… 与原锁定值一致 |
| `web/assets/detail/*.glb` | 本工程由原始 OBJ 生成 | 31 个关键可见零件的高精度替换几何 |
| `reference/` | 桌面素材库实拍截图/视频帧、2026-10-07 内桶实拍 | 仅作对照，视频帧经 HLG→SDR LUT 转换 |
| `web/vendor/three/` | Three.js r180（MIT，含 LICENSE） | 本地离线 |
