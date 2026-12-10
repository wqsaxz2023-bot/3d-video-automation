# adweb：30 秒家居洗护短片（HTML + Three.js → Playwright 逐帧 → FFmpeg）

浏览器里的 Three.js 场景加 HTML 字卡层，确定性地按时间 t 渲染。Playwright 逐帧截图，FFmpeg 合成。不调用生成式模型或付费 API。

- 产品：复用 `src/engine/product.ts`（07kg-xihong OBJ、partmap、盖铰链、内桶转轴、`panel07` 面板），与 Studio 同一份装配代码。
- 场景：`buildRoom('A3')`（A 写实版 v3 布局）+ `preview_props` GLB，另加纱帘、窗口面光源、产品反射环境与新布光（`src/main.ts`）。
- 衣物：`library/garments/07kg_pilot_clothes/`，旧工程已有 CLOTHES 网格与布料缓存的只读导出，来源见该目录 `PROVENANCE.md`。
- 时间轴、镜头、字卡、面板状态：`src/timeline.ts`。
- 字体：`library/fonts/noto_sans_sc/`（OFL）。

## 运行

```bash
node node_modules/vite/bin/vite.js --config adweb/vite.config.ts      # 预览服务 127.0.0.1:5291（与 Studio 5273 无关）
```

- 浏览器打开 `http://127.0.0.1:5291/adweb/index.html?mode=play` 实时播放；`?t=12.5` 停在某一时刻；`?captions=0` 去掉字卡。
- 逐帧渲染：`node adweb/render.mjs --out build/adweb/<新目录> --fps 24 --from 0 --to 30 --jpg`。**每次都用新目录**：已存在的帧一律跳过、不覆盖。
- 关键帧：`node adweb/render.mjs --out <目录> --times 1.5,9.5,13.5`；拼图：`python3 -I adweb/tools/sheet.py <目录> 7 230`。
- 声音：`"$BLENDER_PYTHON" -I adweb/tools/audio_v2.py build/adweb/audio_v2`，生成音乐、音效与闪避包络（代码合成，项目自有）。

## 路径追踪英雄关键帧（2026-11-03 起）

- `hero.html` + `src/hero.ts`：同一套产品装配与房间布局，用 `three-gpu-pathtracer@0.0.24`（MIT，装在 `adweb/node_modules`，`adweb/package.json`）做全局光照、柔和窗光、反射和景深。布光为 Poly Haven CC0 HDRI 天光加窗口矩形面光源，不用平行光直晒。
- 截图：`node adweb/hero_render.mjs <新文件.png> 1080 1920 320 "shot=h1b&exp=0.85"`（不覆盖已有文件）。可选查询参数：`shot`（`hero`/`h1`/`h1b`/`h1c`/`h2`/`h3`/`wide`）、`exp` 曝光、`env` 环境强度、`key` 窗光强度、`fill` 反光板强度。
- **前提断言（必须）**：`three-gpu-pathtracer` 0.0.24 的 StaticGeometryGenerator 按 mesh.uuid 排序合并几何，每个网格只设一个材质号，但 getMaterials 会把材质数组展开。所以任何“分组 + 材质数组”的多材质网格，都会让排在它后面的网格材质错位；uuid 每次启动都不同，错位的对象也随机。`hero.ts` 在 `setScene` 前遍历全场：遇到材质数组直接报错；单材质网格上的分组一律清掉；同时记录排序后的网格→材质映射。挂起内裤因此拆成本体、滚边两个单材质网格。
- 道具 GLB：等到明确加载成功才冻结场景，30 秒内未成功按失败中止。
- 稳定性与耗时测试：`node adweb/tools/pt_stability.mjs <新目录> 3 540 960 32 "k1:0,h1b:0,k5:0,h1b:95,k1:0"`。脚本独立启动多次，每次渲染多机位、多上盖角度；检查映射跨启动一致、采样确实从 0 重新开始、亮度/对比度/近黑近白比例正常、上下文未丢失；遇到异常自动中止并保留日志。
- 降噪：`adweb/tools/oidn_denoise.py`，用 Blender 内置的 OpenImageDenoise 处理单张静帧，只有颜色输入，输出为新文件。
- 已知限制：这个版本里，带清漆（clearcoat>0）的物理材质会渲染成黑色。所以 `hero.ts` 把产品材质的清漆关掉，光泽改由粗糙度表达。产品零件几何的 OBJ 分组也要清掉，否则材质会取空。

## 投放小样（重新解算）

- `tools/sim_drop_v2.py`：同一 CLOTHES 网格按真实桶口零件重新解算落入，输出 `library/garments/07kg_pilot_clothes/drop_v2/`。
- 页面 `index.html?sample=drop`：4.5 秒小样（D1 投放、D2 落定俯拍），用 `render.mjs --to 4.5` 渲染。

## 工具

| 文件 | 作用 |
|---|---|
| `tools/export_clothes.py` / `export_clothes_hq.py` | 从旧 .blend 只读导出衣物缓存（hq = 源工程成片渲染链：边界平滑 + 细分 + 加厚） |
| `tools/flat_layout.py` | 衣物静止形态的主成分分析（只用于 UV） |
| `tools/rim_check.mjs` | 落桶缓存与真实桶口零件的接近 / 穿插检查（只读） |
| `tools/pose_scan.mjs` | 固定机位扫描缓存帧，挑选可辨认的姿态（只换帧，不改形状） |
| `tools/sheet.py` | 关键帧拼图 |

## 注意

- 预览服务用 `preview_start` 启动时没有监听端口（原因未查明），本次改为在终端后台运行上面的命令。
- 审核记录与版本：`output/30秒家居洗护短片/`（分镜、素材来源与授权、各版预览与说明）。
