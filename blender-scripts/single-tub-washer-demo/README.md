# 单筒洗衣机 · 三维功能演示（HTML + Three.js）

素材：桌面素材库 `川科特视频剪辑/素材库/途特洗衣机/0.9kg单滚筒/03_参数资料/洗衣机_stp_2.obj/.mtl`（副本在 `assets/`，只读）。与双筒工程（`../双桶洗衣机_功能演示`）同一套方法、材质、显示界面和功能动画；单筒只有一个滚筒，没有横竖版本。

只用本机工具：Three.js r180（浏览器渲染）、Playwright 无头 Chromium（逐帧截图）、FFmpeg（编码）、Blender 4.5（仅用于抽稀）。**不调用任何生成式视频/图像模型、付费 API 或云 GPU。**

- 模型审查报告：[review/模型审查报告.md](review/模型审查报告.md)
- 审核静帧：`review/stills/`
- 交互预览：`web/index.html`
- 预览视频（9:16 竖屏）：`renders/单筒_竖屏预览_540x960_v3.mp4`

## 1. 打开交互预览

```bash
cd web && python3 -m http.server 8766 --bind 127.0.0.1
```

浏览器访问 `http://127.0.0.1:8766/index.html`。空格播放/暂停，←/→ 切分镜，时间轴可拖动；“着色”可切换真实材质、零件角色核验和 MTL 历史色（仅供审核）。
URL 参数：`?quality=fast` 关闭 AO/MSAA；`?t=12` 从第 12 秒开始；`?autoplay=0`。

分镜（50 秒，9:16 竖屏）：360°展示 / 开门 / 不锈钢内桶特写 / 洗涤 / 脱水 / 操作控制区 / 加热洗·巴氏除菌 / 烘干 / 蓝光抑菌 / 收尾。
竖屏预览：浏览器窗口调成竖向即可（页面按宽高自动切换竖屏版式），或用 `?w=540&h=960` 固定尺寸。

## 2. 修改分镜

`tools/make_storyboard.py` 生成 `web/config/storyboard.json`，内容包括机位、门开合（`tracks.doorMain`，单位度）、内桶转速（`tracks.drumMainRpm`，转/分）、门透视、字幕、3D 标注、显示界面时间轴和烘干/加热洗参数。也可以直接改 JSON。时间轴是确定性的，浏览器预览与逐帧导出完全一致。

## 3. 零件与材质

`tools/build_parts_map.py` 生成 `web/config/parts_map.json`，内容包括零件角色、门铰链与内桶转轴、隐藏件，以及每项的依据与核验状态。单筒 CAD 方向本身正确，不需要刚体校正。

## 4. 导出

```bash
PY=$HOME/Documents/Codex/抖音工作流/runtime/venv/bin/python
$PY tools/capture.py batch --spec review/still_spec.json --size 1080x1920 --scale 2 --outdir build/stills_2x_portrait   # 竖屏审核静帧（再缩到 1080×1920）
tools/export_mp4.sh 单筒_竖屏预览_540x960 540x960 0 50   # 轻量竖屏预览
tools/export_mp4.sh 单筒_竖屏测试_1080x1920 1080x1920 0 50
tools/render_4k.sh                                         # 正式 4K 竖屏 2160×3840（审核通过后）→ renders/单筒洗衣机_功能演示_竖屏4K.mp4
```

### 正式 4K 竖屏成片

```bash
tools/render_4k.sh        # → renders/单筒洗衣机_功能演示_竖屏4K.mp4（+ .probe.json）
```

Playwright 无头 Chromium 以 1080×1920 布局、设备像素比 2 逐帧渲染出 2160×3840 无损 PNG（`build/frames/final4k_portrait`，可断点续渲）；
FFmpeg 编码参数为 H.264 High@5.2、CRF 16、yuv420p、BT.709、30fps，共 50 秒、1500 帧。脚本会自动核对帧尺寸、帧数，并做完整解码校验。
成片画面只有产品功能文案，没有“示意/预览/生成/修改/审核”等制作提示（2026-10-09 确认）。

## 5. 重建流程（从原始 OBJ 开始）

```bash
P=$HOME/Documents/Codex/抖音工作流/bin/clip-python
$P -I tools/obj_audit.py assets/洗衣机_stp_2.obj build/obj_audit.json   # 流式审查
$P -I tools/segment_obj.py assets/洗衣机_stp_2.obj                      # 单组 OBJ → 60 个连通分量零件（20 秒，峰值 1.4GB）
$P -I tools/build_base_obj.py                                           # 4 批 GLB 坐标 OBJ + 抽稀比例
tools/run_base.sh                                                       # Blender 逐批抽稀 + 法线传递 → web/assets/base/base0–3.glb
$P -I tools/analyze_single.py                                           # 零件包围盒、提升筋方位、桶壁圆度
$P -I tools/hinge_sweep.py                                              # 开门 0–105° 碰撞扫描
$P -I tools/fill_door_hole.py                                           # 门内壳原蓝光孔补平 → build/edits/g21.obj（再跑 build_base_obj + run_base.sh base3）
$P -I tools/relocate_blue_light.py                                      # 蓝光模块 g48 改到盛水筒上方风机旁（刚体矩阵）
$P -I tools/build_parts_map.py && $P -I tools/make_storyboard.py
```

识别辅助：`tools/part_sheet.py`（单零件图）、`tools/xray_parts.py`（伪彩色 + ID）、`tools/contact_sheet.py`（静帧联系表）。
`tools/legacy_twin/` 是从双筒工程带过来的专用脚本（面框圆坑、敲落孔、横版分镜），单筒不使用。

## 6. 素材引用

| 文件 | 来源 | 说明 |
|---|---|---|
| `assets/洗衣机_stp_2.obj/.mtl` | 桌面素材库 0.9kg单滚筒/03_参数资料 | 原件副本，SHA256 一致，只读 |
| `web/assets/base/*.glb` | 本工程由原始 OBJ 生成 | 60 个零件，101.6 万三角面 |
| `reference/显示贴设计稿_*.jpg`、`实拍_显示屏启动.png` | 双筒工程 reference（用户提供） | 显示界面版式依据，仅作对照，不进画面 |
| `web/vendor/three/` | Three.js r180（MIT） | 本地离线 |
