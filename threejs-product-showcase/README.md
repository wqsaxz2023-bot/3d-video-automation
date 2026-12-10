# 三款洗衣机 Three.js 产品展示 · 预览工程

三条各 45 秒、1080×1920、30fps、1350 帧的带声预览：A = 0.7kg 顶开盖波轮机，B = 0.9kg 前开单滚筒，C = 双滚筒（竖版 + 横版）。
真实 CAD 派生模型 + Three.js 实时渲染 + HTML/CSS 字幕 + Playwright 逐帧截图 + FFmpeg 封装。任务书在 `$HOME/Documents/Codex/2026-11-13/洗衣机_千问导演交付/`（01–08）。当前进度看 `STATUS.md`。

渲染后端是 Three.js r180 的 WebGL 光栅化（PMREM 环境反射、阴影贴图、MSAA + 超采样），**不是光线追踪**。

## 目录

| 路径 | 内容 |
|---|---|
| `web/index.html`、`web/css/style.css` | 渲染入口；WebGL 画布与字幕层在同一容器里，被同一张截图捕获 |
| `web/js/main.js` | 引擎：`ready` / `renderFrame`、每帧基线复位、结构示意的深度预通道、字幕 |
| `web/js/stage.js` | 摄影棚：背景、柔光箱环境、灯光阴影、地台/墙面/台面 |
| `web/js/products.js` | 三款适配器：语义角色 → 真实零件 ID、视图预设、配色白名单、C 横版装配 |
| `web/js/fx.js` | 示意层：水体、气流带、加热辉光、预烘焙衣物、DS05 面板脚本 |
| `web/js/timeline.js` | 纯函数时间轴：关键帧采样、转速积分、校验 |
| `web/js/lib/` | 从三个原工程复制的加载器/材质/面板模块（来源见 `asset_manifest.json`） |
| `web/config/timeline_{A,B,C}.json` | 27 镜完整时间轴（机位、动作、字幕、音效、转场、依据、验收点） |
| `web/config/{A,B,C}_parts_map.json` | 原工程的零件映射（原样复制） |
| `web/assets/`、`web/vendor/three/` | GLB、字体、衣物模拟数据、Three.js r180（本地副本，不联网） |
| `tools/` | 时间轴生成、捕获、封装、声音、QA、资产清单 |
| `audio/` | 代码合成的 45 秒音轨与报告 |
| `cache/frames/` | PNG 帧缓存（带 manifest，身份不匹配拒绝复用） |
| `output/preview/{A_07kg,B_09kg,C_twin}/` | 预览 MP4、接触表、关键帧、QA |
| `review/`、`logs/` | 审核静帧、关键帧表、确定性检查、渲染日志 |

## 运行环境（全部复用本机已有，不安装任何东西）

```bash
PY="$HOME/Documents/Codex/抖音工作流/bin/python"   # Python 3.13 + playwright 1.63.0 + pillow 12.3.0 + numpy 2.5.3
# Chromium：PLAYWRIGHT_BROWSERS_PATH=$HOME/Documents/Codex/抖音工作流/runtime/playwright（chromium-1243），capture.py 里已设置
# FFmpeg 9.0.2：$HOME/Documents/Codex/抖音工作流/bin/ffmpeg（有 colorspace / loudnorm，无 zscale）
```

精确版本见 `requirements.lock.txt`。没有 npm 依赖：Three.js 是 vendored 的本地文件，页面用 import map 加载，所以没有 package.json / node_modules。

## 接口合同

- `await window.video.ready`：字体、GLB、细节层、时间轴、语义映射全部加载并校验通过才 resolve；任何引用缺失、零件数不符、着色器编译失败都会 reject，不显示代理模型。
- `await window.video.renderFrame(i)`：`i` 为 0–1349 的整数；时间只取 `i/30`；每次先把所有节点恢复到基线再按绝对帧求值；返回 `{frameIndex, timeSeconds, shotId, width, height, ready}`。
- `window.ready`、`window.renderFrame` 是同一实现的别名。
- 转速是分段线性轨道的精确积分，不做 `rotation += delta`；随机量只有固定种子的程序纹理。

## 常用命令（都在工程根目录执行）

```bash
"$PY" tools/build_timelines.py                 # 重新生成三份时间轴 JSON（JSON 才是渲染与声音的时间源）
```

```bash
"$PY" tools/keyframes.py A                     # 每镜 3 帧的关键帧接触表（540×960）
```

```bash
"$PY" tools/capture.py verify --product A --size 1080x1920 --out logs/verify_A_1080.json   # 任意帧确定性 + 页面/着色器错误
```

```bash
sh tools/produce.sh A all                      # 渲染 1350 帧 → 合成音轨 → 封装 → 回读 → 确定性 → QA
```

```bash
"$PY" tools/asset_manifest.py                  # 资产清单与映射
```

浏览器预览：在 `web/` 下起任意静态服务器后打开 `index.html?product=A&w=540&h=960&f=300`（`f` = 帧号）。

`produce.sh` 一次只开一个浏览器；三款请串行执行（本机 8 GiB 内存）。时间轴、源码或资产变了以后，旧帧目录会被拒绝复用，换 `VER=v2 sh tools/produce.sh A all` 另开目录。

## 色彩与封装

截图是 sRGB PNG。`tools/encode.py` 用导演 04 文件里已诊断的滤镜做真实转换（RGB → BT.709 矩阵 full-range 12bit 4:4:4 → `colorspace` 做 sRGB→BT.709 传递函数与 limited 量程），再写 BT.709 标签；音频显式映射真实 WAV，补齐并裁到 45 秒，不使用 `-shortest`。封装后 ffprobe 回读并完整解码，QA 里另做一次 MP4→sRGB 的回环对比。

## 声音

`tools/make_audio.py` 用 numpy 合成 80 BPM 的延音/脉冲配乐和后期设计音效，音效时间取自时间轴 JSON（帧 × 1600 采样）。没有外部素材和旁白。它不是产品噪声或提示音的实录。

## 只读与边界

三个原产品工程、统一 Studio 和原始 OBJ 只读，未改动；旧的暂停渲染队列没有恢复；没有调用生成式图片/视频服务或付费云渲染；本轮不做 4K。
