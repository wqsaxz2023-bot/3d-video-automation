# 0.7kg 波轮洗衣机 · 15 秒 Blender 产品广告（可批量渲染模板）

Blender 4.5（EEVEE Next / Cycles Metal）本地渲染，不调用生成式模型、云渲染或付费 API。
画面不带品牌（用户 2026-10-13 要求）。

产品几何来自新版 OBJ（2026-10-12）。来源链：电商图工程的零件拆分 → `assets/glb/base0–2.glb` + `config/parts_map.json`。材质角色、上盖铰链、内桶转轴都沿用已核对的结论。

## 分镜（`config/ad_15s.json`）

| 时间 | 画面 | 实现 |
|---|---|---|
| 0–3 秒 | 黑背景，轮廓灯照亮产品边缘 | 两条细长面光源从后侧逐渐亮起，其余灯为 0 |
| 3–6 秒 | 镜头环绕展示外观 | 球坐标补点的圆弧机位，主光/顶光/补光逐渐升起 |
| 6–7.6 秒 | 黑玻璃盖面特写 | 细条灯从左后扫到右前，形成扫光反射 |
| 7.6–10.4 秒 | 开盖，镜头进入不锈钢内桶 | 上盖绕实测铰链转到 95°，内桶慢转，菱形压纹法线贴图，桶口补光 |
| 10.4–13 秒 | 控制面板依次亮起 | 电源键涟漪 → 圆环与数码 → 6 个程序键依次点亮 → 中间“烘干”亮起，数码显示 2:30 |
| 13–15 秒 | 产品落入展示场景，回到正面收尾 | 从 5cm 高处落到圆台，地台发光环和环境光亮起，片尾文字渐入 |

- 水珠已去掉（2026-10-16 用户要求：密集小水珠对密集恐惧症观众不友好）。现在用扫光表现质感：
  - 0.6–2.9 秒和 13.85–14.95 秒，竖向细条灯只产生镜面反射，机身上滑过一道高光；
  - 6–7.5 秒盖面扫光照旧；
  - 恢复水珠：把 `config/ad_15s.json → droplets.enabled` 设为 true。
- 材质：
  - 石墨灰金属漆机身；
  - 黑玻璃面板（发光层为逐帧图像序列）；
  - 不锈钢压纹内桶；
  - 白色桶口圈、黑色底座、缎面黑地面。
- 后期：AgX 色彩管理，合成里加辉光。

## 自动化 / 批量

```bash
tools/batch.py                                                # 全部变体，16:9 预览（EEVEE，960×540）
tools/batch.py --aspects 16x9,1x1,9x16 --quality final        # 三种画幅正式版
tools/batch.py --variants 07kg_graphite --quality final --engine BLENDER_EEVEE_NEXT
```

| 配置 | 作用 |
|---|---|
| `config/ad_15s.json` | 时间轴：相机关键帧、开盖角、内桶转速、灯光强度曲线、扫光路径、面板序列、水珠、片尾文字、画幅 |
| `config/variants.json` | 变体：型号（GLB 目录 + parts_map）与配色。只加真实存在的配色或型号 |
| `blender/build_scene.py` | 按配置搭场景并保存 `build/scene_<变体>_<画幅>_<质量>.blend`，可直接在 Blender 打开修改 |
| `blender/render_frames.py` | 逐帧渲染，已有的帧会跳过，可断点续渲 |
| `tools/panel_seq.py` | 面板发光序列，复用已按 UI 贴纸核对的面板图案代码 |
| `tools/make_textures.py` | 菱形压纹贴图 |
| `tools/encode.sh` | 用 FFmpeg 编码 H.264（BT.709） |

- **画幅**：
  - 16:9 用于网站首页和京东；1:1 用于天猫主图视频；9:16 用于抖音。
  - 相机按水平视场适配，三种画幅里产品宽度一致。
  - 片尾文字的位置：16:9 在左侧，1:1 和 9:16 在下方。
- **换型号**：
  1. 提供该型号的 GLB 批次和 parts_map（零件角色、铰链、转轴）；
  2. 在 `variants.json` 加一行；
  3. 如果面板功能键不同，同时改 `web/js/panel07.js` 的按键表。

## 配音解说 + 字幕（`config/voiceover.json`，脚本表见 `review/配音脚本.md`）

```bash
python3 -c "import json;c=json.load(open('config/voiceover.json'));json.dump([l['speak'] for l in c['lines']],open('build/voice_groups.json','w'),ensure_ascii=False)"
$HOME/Documents/Codex/抖音工作流/bin/c-voice --groups-json build/voice_groups.json --output-dir build/voice_vN   # C 女声，本机离线
$HOME/Documents/Codex/抖音工作流/bin/clip-python tools/voiceover.py --voice build/voice_vN --aspect 16x9 --out build/audio_vN   # 混音 + ASS 字幕
tools/mux.sh <画面.mp4> build/audio_vN 16x9 renders/<成片>.mp4                                                            # 合成，-16 LUFS
```

- 每句话的开始时间 `t0` 必须落在对应镜头内。`voiceover.py` 会检查句子之间是否重叠、是否超出片长。
- 字幕字号和位置按画幅自动设定。9:16 版本的字幕会放得更高，避开手机底部的界面。
- 配音生成时不要同时渲染视频，8GB 内存不够两者同时跑。

## 成片（2026-10-13，用户确认画面与配音后）

| 文件 | 规格 |
|---|---|
| `renders/final/0.7kg波轮洗衣机_15秒广告_9x16_4K60.mp4` | 2160×3840，60fps，15 秒，H.264 High@5.2，约 26Mbps，AAC 256k，-16 LUFS |
| `renders/final/0.7kg波轮洗衣机_15秒广告_1x1_4K60.mp4` | 2160×2160，60fps，从同一 9:16 渲染居中裁出（水平视场一致，构图相同） |

- **流程**：
  1. `tools/panel_seq.py --fps 60`；
  2. `build_scene.py --aspect 9x16 --quality final --engine BLENDER_EEVEE_NEXT --fps 60`；
  3. `render_frames.py --samples 16`（EEVEE，4K 下 16 与 32 采样无可见差别）；
  4. `tools/voiceover.py --aspect 9x16/1x1`（字幕 + 片尾文字）；
  5. `tools/finish_4k.sh`。
- **耗时**：渲染约 2 小时 15 分。开盖/内桶/面板段每帧 9–13 秒，其余约 5 秒。帧缓存约 6GB，在 `build/frames/07kg_graphite_9x16_final_60fps/`。

### 无解说版（2026-10-13 用户要求）

| 版本 | 声音 | 画面文字 | 生成命令 |
|---|---|---|---|
| `*_4K60_无解说无字幕.mp4` | 铺底音乐 + 面板提示音、落台声 | 只有片尾“0.7kg 洗烘一体” | `voiceover.py --no-voice --no-subs --out build/audio_final_novo`，然后 `tools/finish_4k.sh "" build/audio_final_novo _无解说无字幕` |
| `*_4K60_纯净版无文字.mp4` | 同上 | 无任何文字 | `voiceover.py --no-voice --no-text`，然后 `finish_4k.sh` 加后缀 `_纯净版无文字` |

两个版本都不用重新渲染画面。每个版本合成 9:16 和 1:1 约需 3–4 分钟。

### 去水珠版（2026-10-16）

- 旧版带水珠的成片已移到 `renders/final/旧版_带水珠/`，帧缓存移到 `build/frames/旧版_带水珠_9x16_final_60fps/`。
- 新版重新渲染 4K 60 帧，同样输出三种版本（带解说字幕 / 无解说无字幕 / 纯净版），各有 9:16 和 1:1。

## 声音规则（2026-10-16 起）

以后不做解说版，声音用背景音乐加音效（用户要求，并确认要带音效）。
- `config/voiceover.json → narration: false`。`tools/voiceover.py` 默认不放人声、不出字幕；片尾文字保留，加 `--no-text` 可以去掉。
- `tools/finish_4k.sh` 默认使用 `build/audio_final_novo`：背景音乐加音效（面板提示音、落台声）。
- 60 秒母版的音效跟着画面动作配，都用代码合成：进水、洗涤水声、脱水电机声、烘干风声、关盖声。
- 已经做好的解说版保留在 `renders/final/`，不删除。以后如果又需要解说，给 `voiceover.py` 加 `--with-voice`。

## 60 秒功能演示母版（2026-10-17 起）

用户确认换向慢镜头 v3 后开始组装。画面 9:16，背景音乐加音效，无解说，不标转速，不出现杀菌率数字，无品牌。

| 时间 | 段落 | 来源 |
|---|---|---|
| 0–8 秒 | 黑场亮相 → 环绕 → 开盖进内桶 | 15 秒广告 4K 帧（`build/frames/07kg_graphite_9x16_final_60fps`） |
| 8–15.5 秒 | 放入内裤袜子 → 倒 5ml 洗衣液（字卡“洗衣液只需 5ml · 量好再倒 · 不要多倒”）→ 合盖 | 试验片帧 `build/shots/D_pilot`；新镜头 `E_detergent` |
| 15.5–27.7 秒 | 选程序（加热洗）→ 自动进水 → 正反转洗涤 → 换向慢镜头 | `G_panel`；试验片；`build/wash250_frames`；`build/slowmo3_frames` |
| 27.4–35.6 秒 | 45℃ 分解污渍 → 95℃ 除菌 | `blender/macro_stain.py` → `K_macro`；`blender/macro_bacteria.py` → `L_bacteria` |
| 35.3–46.4 秒 | 排水、高速脱水 → 加烘干（2:30）→ 烘干风路 | `M_spin`、`G2_dry`、`N_dry`（`blender/add_airflow.py`） |
| 46.4–55.4 秒 | 背面接口与进排水管 → 开盖即停 | `O_install`（`blender/add_install.py`）、`P_lidstop` |
| 55.4–60 秒 | 落台收尾 + 片尾文字 | 15 秒广告 4K 帧 |

流程：
1. `python3 tools/make_shots.py`：在已有配置上覆盖差异，写出 `config/shots/*.json`。
2. `python3 tools/render_shot.py <镜头>`：面板序列 → `build_scene.py` → pipeline 附加脚本 → 渲染到 `build/shots/<镜头>/`。加 `--frames` 只出测试帧。
3. `clip-python tools/master_assemble.py`：按 `config/master_60s.json` 拼接、交叉淡化，叠加字卡、接口标注和片尾文字，混入 `tools/master_audio.py` 合成的音乐与音效（响度 -16 LUFS）。

镜头说明：
- **静止衣物**：倒洗衣液、脱水、烘干、开盖即停这几个镜头不做布料解算。衣物用试验片第 120 帧沉底后的状态（`build/clothes_state_f120.npy`），随内桶转动。脱水升速时，在桶底与桶壁两个状态之间插值。
- **烘干风路**：风机 g80 → PTC g82 → 出风口 → 内桶，用户 2026-10-16 确认。PTC 只显示装在出风罩里的部分，导线段遮掉。气流用沿路径流动的暖色光带表现，不画颗粒。
- **安装**：龙头装在侧墙。如果装在背后的墙上，镜头会被墙挡住。机身背面用小聚光照接口；轮廓光会在背面反出大片银白，所以压到约 5%，保持石墨灰本色。
