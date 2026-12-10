# 编辑器预览用窗外背景（派生文件）

- `b_window_view.jpg`：由 Poly Haven CC0 HDRI `hotel_rooftop_balcony`（2K，AgX 色调映射）按 B 写实版同一旋转（rotZ 125°）投影成透视图（水平 100°），只给 Three.js 预览（B2/B3）用作窗外背景。Cycles 成片直接使用原 HDRI。已核对：画面里没有人物。
- 生成方法：`review/realistic` 里的投影脚本（等距柱状 → 透视，Blender 的方位约定为 u = 0.5 − atan2(y, x)/2π）。
