# 写实版场景版本清单（版本缓存与回退）

每个版本都有：一份独立的预设 JSON、一个构建器（新增能力都用配置开关控制，默认值保持旧版行为）、一个编辑器预览房间、一个场景库条目、各自的输出目录。

- Cycles 镜头缓存键包含“配置文件 + blender/realistic/*.py”的指纹，所以不同版本的缓存互不覆盖。
- **回退**：在场景库里选旧版本条目即可（旧 JSON 与旧输出都保留）。
- 代码回退用 git（每轮修订都有提交）。

| 场景 | 版本 | 场景库条目 | 预设 JSON | 构建器 | 编辑器预览房间 | 输出目录（output/场景版_待审核/） | 状态 |
|---|---|---|---|---|---|---|---|
| A | realistic-v1 | room-a-real | room-a_realistic-v1.json | room_a.py | A2 | A_写实版_realistic-v1 | 用户 10-20 不通过；缓推中止于 16/180 帧，未出片 |
| A | realistic-v2 | room-a-real2 | room-a_realistic-v2.json | room_a_v2.py | A3 | A_写实版_realistic-v2 | 静帧已交付；缓推 15 帧后停止（材质再校准，帧存于 build/realistic/_superseded/） |
| A | realistic-v3 | room-a-real3 | room-a_realistic-v3.json | room_a_v2.py（towelStyle=thin、towelFuzz、quartz speckle） | A3 | A_写实版_realistic-v3 | 当前：静帧 + 3 秒样片；之后 6 秒推进与 30 秒 |
| B | realistic-v1 | room-b-real | room-b_realistic-v1.json | room_b_v1.py | B2（同布局实时近似） | B_写实版_realistic-v1 | 静帧已交付 |
| B | realistic-v2 | room-b-real2 | room-b_realistic-v2.json | room_b_v1.py（curtain、towelStyle） | B3（含纱帘） | B_写实版_realistic-v2 | 当前：静帧 + 3 秒样片 |
| C | realistic-v1 | room-c-real | room-c_realistic-v1.json | room_c_v1.py | C2 | C_写实版_realistic-v1 | 静帧已交付 |
| C | realistic-v2 | room-c-real2 | room-c_realistic-v2.json | room_c_v1.py（towelStyle、曝光/白平衡） | C2 | C_写实版_realistic-v2 | 当前：静帧 + 3 秒样片 |

**编辑器预览说明**
- 预览房间与 Cycles 使用同一布局、尺寸、道具位置、产品位置与 photo cam，并按配色近似材质。
- 光照是 Three.js 实时近似，不是全局光照。
- 每个版本都有同机位的“预览与导出对照”图。

**功能镜头**
- 写实版的面板特写和透视统一用 `cutaway-warm`（Three.js）。
- 背景亮度和色温按 Cycles 房间实测校准：墙 172/165/153 ↔ 背景 173/165/153。

## 10-20 补充

- **C 构建器修正**（room_c_v1.py）：
  - 层板上的道具原先放在 0.538m（误用了 A 的层板高度），比 C 的层板上表面 0.558m 低 2cm，陷进层板。
  - 扫描藤篮的斜靠篮盖伸出层板端头，悬空。
  - 已改为：坐在层板上表面；层板上只放篮身。
  - 受影响的 C v2 全景 / 中景静帧会重渲，旧图存于 `review/realistic/_superseded/c2_1080_shelf_float/`。
  - C v1 的旧静帧同样有这个问题，保留不改。
- **编辑器预览道具**：用 `blender/realistic/export_preview_props.py` 从 Cycles 构建器导出道具 glTF（`library/scenes/realistic/preview_props/*.glb`）。
  - 内容：毛巾、扫描藤篮 / 盆栽 / 花瓶、按压瓶、纱帘、晾衣杆，应用修改器、不含毛发。
  - 毛巾为节省体积做了减面，并把底色烘成简单材质。
  - 预览房间加载后替换占位道具，轮廓、体积、位置与 Cycles 一致；光照仍为实时近似。
  - 对应关系：A3 → A v3，B2 → B v1，B3 → B v2，C2 → C v2。
- **3 秒样片**（10-20 18:47 全部完成）：
  - A v3 / B v2 / C v2 各 90 帧，1080×1920，32 spp，完整解码通过。
  - 检查结论在各版本目录的 `短片检查_3s/`：
    - `检查结论.md`；
    - `分块局部闪烁检查.json`：分块运动补偿残差，用来查局部闪烁；
    - `相邻帧差x6_中段.png`；
    - `首中尾帧对照.jpg`。
  - 这些只是技术检查，不等于摄影级通过。
- **B 真同机位对比**（10-20 18:58）：B v1 用 v2 机位重渲，见 `B_写实版_realistic-v2/前后对比/同机位_v1_vs_v2/`。
  - 旧的 `realistic-v1_vs_realistic-v2_*.png` 两边机位不同，只作历史记录。
- **crossCut**（10-20 21:15）：在 A v3、B v2、C v2 的场景库条目里设 `photo.crossCut: true`。
  - 效果：Cycles 场景镜头与 Three.js 功能镜头的交界一律硬切。原因是不同机位之间的跨渲染器叠化会产生产品重影。
  - A v1、A v2、B v1、C v1 不设，仍按原样叠化，可回退。
- **allCut**（10-21）：在 A v3、B v2、C v2 的场景库条目里设 `photo.allCut: true`。
  - 效果：所有镜头之间硬切；功能效果的起止若落在硬切边界上，不做淡入淡出（时间线 `fx.params.fadeIn/fadeOut`，参数缺省时行为不变）。
  - 原因：同渲染器叠化在不同机位之间同样有产品重影；叠化把手帧会串入下一镜头的 X 光；X 光渐变在引擎里是分段跳变。
  - 对比：A v3 30 秒 v1（叠化）与 v2（全硬切）都保留。
