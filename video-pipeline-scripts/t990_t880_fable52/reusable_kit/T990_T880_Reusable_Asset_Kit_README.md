# T-990 & T-880 3D 资产、实拍分色与棚拍配置归档（可直接复用）

> **脱敏说明**：本归档已严格清除品牌、厂家、产地、价格及非商业标识，可直接用于后续宣传片、海报、电商主图或 3D 场景调用。

## 1. 模型文件说明（100% CAD 实体独立分件，零串色）
- **OBJ + MTL 通用分件包**：`t990_t880_trailer_obj_mtl_kit.zip`（含 `t990_green_parts.obj/.mtl`、`t880_red_parts.obj/.mtl`、`trailer_green_parts.obj/.mtl`、`trailer_red_parts.obj/.mtl`），已转为 **Z-up、单位米、底面接地 `Z=0`**，每个 CAD 实体为独立 `o <node>` 与 `g <role>`，自带 `usemtl` 分色，可直接导入 Blender / C4D / KeyShot / Maya / Unreal。
- **GLB 高精度分件目录**：[assets_parts](https://drive.google.com/drive/folders/<REDACTED_GDRIVE_ID>)（含 `t990.glb`、`t880.glb`、`trailer.glb` 与 163KB 完整实体映射表 `parts_color_manifest.json`）。
- **核心渲染脚本**：[render_tractor_calibration_t4_claude_parts.py](https://drive.google.com/file/d/<REDACTED_GDRIVE_ID>/view?usp=drivesdk)（Blender 4.2.3 LTS / Cycles OptiX）。

## 2. 实拍分色与 PBR 材质表（Blender AgX 线性 RGB / sRGB 参考）
| 材质名 | 适用配件 | 线性 RGB | sRGB 参考 | Metallic | Roughness | Clearcoat / 特效 |
| --- | --- | --- | --- | --- | --- | --- |
| `green_body` | T-990 引擎盖、后挡泥板、两侧半圆护板、前配重块、后斗车箱 | `(0.014, 0.20, 0.022)` | `#1E7B27` | `0.03` | `0.20` | Coat `0.80` |
| `red_body` | T-880 引擎盖、后挡泥板、两侧半圆护板、前配重块、后斗车箱 | `(0.42, 0.009, 0.009)` | `#AE1919` | `0.04` | `0.18` | Coat `0.85` |
| `charcoal` | 双车下半车身、座椅（含靠背）、方向盘、排气管、前格栅、底盘、后斗车架 | `(0.018, 0.019, 0.022)` | `#242528` | `0.02` | `0.46` | Coat `0.06` |
| `step_grey` | 双车两侧圆孔防滑脚踏板 | `(0.36, 0.38, 0.42)` | `#A2A6AE` | `0.30` | `0.40` | Coat `0.08` |
| `tire_rubber` | 双车四只主车轮胎 + 后斗四只中空胎纹胎 | `(0.016, 0.017, 0.019)` | `#212225` | `0.00` | `0.75` | — |
| `rim_silver` | T-990 主车四轮毂 + T-990 后斗 6 辐内凹轮毂盘 | `(0.40, 0.42, 0.46)` | `#AAAEB5` | `0.80` | `0.25` | Coat `0.15` |
| `rim_gunmetal` | T-880 主车四轮毂（深枪灰） | `(0.18, 0.19, 0.21)` | `#75787E` | `0.78` | `0.26` | Coat `0.15` |
| `yellow_accent` | 双车后斗四角锁扣/拖钩锁销 + T-880 后斗 6 辐内凹轮毂盘 | `(0.86, 0.58, 0.01)` | `#EECC19` | `0.00` | `0.28` | Coat `0.45` |
| `headlight_glass` | T-990 前大灯透明外罩 | `(0.96, 0.98, 1.0)` | `#FBFDFE` | `0.00` | `0.04` | IOR `1.50` · Trans `0.90` |
| `chrome_reflector` | T-990 前大灯内部反光杯 | `(0.88, 0.90, 0.92)` | `#F1F3F6` | `0.98` | `0.06` | Emiss `1.4` |
| `headlight_t880` | T-880 前大灯灯罩 | `(0.92, 0.95, 0.98)` | `#F6FAFD` | `0.10` | `0.08` | Trans `0.75` · Emiss `2.5` |
| `amber_reflector` | 后挡泥板琥珀尾灯 | `(0.95, 0.38, 0.02)` | `#F9A526` | `0.00` | `0.15` | Coat `0.60` · Emiss `0.6` |

## 3. 关键结构与动画参数
- **后斗实拍四轮**（程序化生成替换原 CAD 扁平占位轮）：半径 `0.098m`，胎宽 `0.068m`，轮毂盘占轮径 `62%`（6 辐内凹 + 6 螺栓 + 14 越野胎纹），四轮世界坐标 `FL(-1.333, -0.148, 0.098)`、`FR(-1.333, 0.148, 0.098)`、`RL(-1.564, -0.148, 0.098)`、`RR(-1.564, 0.148, 0.098)`。
- **后斗倾倒枢轴**：世界坐标 `(-1.667, 0.0, 0.2535)`，仅旋转 `trailer_bed` 与 `trailer_latch` 部件绕 Y 轴 `-28°`（向车尾 `-X` 倾倒）。
- **棚拍色彩管理**：Blender 4.2.3 LTS + Cycles OptiX，`AgX - Medium High Contrast`，`Exposure = 0.0`。

## 4. 本次成片交付归档
- **30 秒 1080×1920 30fps 成片 MP4**：[tractor_t990_t880_1080x1920.mp4](https://drive.google.com/file/d/<REDACTED_GDRIVE_ID>/view?usp=drivesdk)
- **ProRes 422 HQ 无损母版**：[tractor_t990_t880_prores422hq.mov](https://drive.google.com/file/d/<REDACTED_GDRIVE_ID>/view?usp=drivesdk)
- **Stage 1 六图定稿目录**：[tractor_stage1_calibration_v9_parts](https://drive.google.com/drive/folders/<REDACTED_GDRIVE_ID>)
