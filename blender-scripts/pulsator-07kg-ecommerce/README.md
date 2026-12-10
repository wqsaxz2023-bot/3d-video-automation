# 0.7kg 波轮洗衣机（内衣精灵）· 电商图 5 主图 + 15 详情（4K 代码渲染）

产品几何只取自桌面素材库 `途特洗衣机/0.7kg波轮/03_参数资料/桌面洗衣机_stp.obj`，即 2026-10-12 新版（只读，副本在 `assets/`，SHA256 `01f13a19…`，与素材库一致）。
版式和表现手法参考桌面 `洗烘一体洗衣机/` 案例（主图 5 张、详情 17 张、SKU 3 张），副本在 `reference/洗烘一体案例/`。
不调用生成式图像模型、外部服务或付费 API。所有图片都不带品牌（用户 2026-10-13 要求）。三维部分由 Three.js 本地渲染，排版由 HTML/CSS 完成，最后用 Playwright 截图输出。

## 成品（`output/`）

| 文件 | 尺寸 | 说明 |
|---|---|---|
| `主图/主图1–5.png/.jpg` | 3840×3840 | 无损 PNG + JPG（质量 94，4:4:4） |
| `详情/详情01–15.png/.jpg` | 宽 3840，高 5600–8400 | 同上 |
| `上传尺寸/主图/*.jpg` | 800×800 | 平台上传尺寸（与案例相同） |
| `上传尺寸/详情/*.jpg` | 宽 790 | 平台上传尺寸（与案例相同） |
| `主图总览.jpg`、`详情总览.jpg` | — | 审核总览 |

| 编号 | 内容 | 主要表现 |
|---|---|---|
| 主图1 | 主 KV：高温煮洗 / 一键烘干 | 代码生成的湖面、远山、石台，面板点亮 |
| 主图2 | 95℃ 高温煮洗 | 透明 X 光机身，不锈钢内桶映出暖光，加热器发光，热水、气泡、蒸汽 |
| 主图3 | 洗完直接烘 / 一键烘干 | 上盖风机 + PTC 发热，热风条带卷入内桶，面板 2:30 小图 |
| 主图4 | 6 种洗涤程序 | 面板图案的全息投影（功能键按 UI 贴纸） |
| 主图5 | 上开盖 / 不锈钢内桶 | 开盖 95°，菱形压纹桶壁特写 |
| 详情01 | 主 KV（竖版） | 湖面石台 |
| 详情02 | 8 大实用功能 | 卡片总览 |
| 详情03 | 身材小 容量够用（0.7kg） | 俯视内桶、适用衣物图标、机身尺寸 |
| 详情04 | 6 种程序 | 全息面板 |
| 详情05 | 45℃ 加热洗 | X 光温水 + 温度计 |
| 详情06 | 95℃ 高温煮洗 | X 光热水 + 蒸汽 |
| 详情07 | 洗烘一体 一键烘干 | X 光风路 + ①②③ 标注，烘干 2:30，洗烘随心组合（6 种程序都能加烘干 / 单独烘干） |
| 详情08 | 不锈钢内桶 | 菱形压纹微距 |
| 详情09 | 全自动洗涤 | 桶内旋转水流，进水 → 洗涤 → 排水 → 脱水 |
| 详情10 | 独立脱水 | 内桶旋转运动模糊（多帧平均） |
| 详情11 | 自动进排水 | 背面接口：排水口 / 电源线 / 进水口 |
| 详情12 | 上开盖设计 | 盖内白色内衬、椭圆凸台与出风口 |
| 详情13 | 四角减振 | X 光，四角弹簧高亮 |
| 详情14 | 品质细节 | 面板、前端凹口、机身、底座 |
| 详情15 | 产品参数 | 正视图尺寸线 + 参数表 |

## 新版 OBJ 与旧版的差异（`tools/compare_old.py`、`tools/diff_geometry.py`）

- 规模：新版 30.9MB，37.8 万顶点、75.8 万三角面、92 个连通分量；旧版 421MB、958 万面、99 个分量。外形包围盒一致，都是 319×339×319mm。
- 表面对照：在两版表面上各按约 0.6mm 间距均匀撒点，用 1mm 体素互查。
  - 新版没有新增表面。
  - 删除了旧零件 72（盖内圆形内板）、73（盖内格栅），以及旧 74（桶口圈）的约 7.6%。
- 删掉圆形内板后，露出盖内衬上的椭圆凸台和格栅出风口，与实拍上盖内侧一致。这正是视频工程审查报告里记的"CAD 为圆形，实拍为椭圆"那一处。
- 零件编号沿用旧版（`tools/export_segmented.py`），已核对的材质角色、上盖铰链、内桶转轴可以直接用。旧 74 并入 77，旧 8/10/12/14 并入 9/11/13/15。
- 上盖外壳 g71 与内衬 g79 的重合面仍在，继续用 `tools/fix_lid_overlap.py` 输出派生副本处理（原 OBJ 不动）。

## 流程

```bash
P=$HOME/Documents/Codex/抖音工作流/bin/clip-python          # numpy/PIL
V=$HOME/Documents/Codex/抖音工作流/runtime/venv/bin/python   # Playwright
$P -I tools/parse_obj.py && $P -I tools/components.py        # 新版 OBJ → npy 缓存 + 连通分量
$P -I tools/compare_old.py && $P -I tools/diff_geometry.py   # 与旧版对照
$P -I tools/export_segmented.py && $P -I tools/fix_lid_overlap.py && $P -I tools/build_base_obj.py && ./tools/run_base.sh   # → web/assets/base/base0–2.glb
$P -I tools/build_parts_map.py                               # 材质角色 / 铰链 / 转轴
$P -I tools/make_layers.py                                   # 3D 图层参数 → web/config/layers.json
$V tools/render_layers.py --scale 0.5 --outdir web/layers_prev && $V tools/compose.py --dpr 0.5 --L layers_prev --out build/preview   # 预览
$V tools/render_layers.py --outdir web/layers && $V tools/compose.py --dpr 2 --L layers --out output --web                         # 正式 4K
```

- `web/render.html` + `js/still.js` 负责 3D 图层。
  - 分块渲染：`setViewOffset` 带重叠边，GTAO、SMAA 不出接缝，任意分辨率都可以。
  - 透明背景输出时先反预乘，再做色调映射。
  - X 光玻璃材质在 `js/stillfx.js`：镜面反射和菲涅尔边缘不随透明度变淡。
  - 湖面、天空、远山在 `js/worlds.js`，全部是着色器生成。
- `web/layout.html` + `js/pages.js` 负责 20 页版式，文字、图标、标注线都在这里改。全息面板复用 `js/panel07.js` 的面板图案代码。
- 改文案：编辑 `web/js/pages.js` 后只需重跑 `compose.py`，约 1 分钟。改机位或特效：编辑 `tools/make_layers.py`，然后重跑 `render_layers.py` 和 `compose.py`。

文案依据和待确认事项见 `review/审核说明.md`。
