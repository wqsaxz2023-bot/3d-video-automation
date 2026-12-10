"""静帧降噪：用 Blender 合成器的 Denoise 节点（内置 Intel OpenImageDenoise）处理路径追踪截图，只有颜色输入（没有法线/反照率通道）。
输入文件只读，输出到新文件（已存在则中止）。
用法：<Blender> -b --factory-startup --disable-autoexec --python-exit-code 1 -P oidn_denoise.py -- <输入.png> <输出.png>
"""
import bpy, sys, os
src, dst = sys.argv[sys.argv.index("--") + 1:][:2]
if os.path.exists(dst): raise SystemExit("输出已存在，不覆盖：" + dst)
img = bpy.data.images.load(src)
w, h = img.size
sc = bpy.context.scene
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, 100
sc.view_settings.view_transform = "Standard"; sc.view_settings.look = "None"; sc.sequencer_colorspace_settings.name = "sRGB"
sc.use_nodes = True
nt = sc.node_tree; nt.nodes.clear()
n_img = nt.nodes.new("CompositorNodeImage"); n_img.image = img
n_dn = nt.nodes.new("CompositorNodeDenoise"); n_dn.prefilter = "ACCURATE"
n_out = nt.nodes.new("CompositorNodeComposite")
nt.links.new(n_img.outputs["Image"], n_dn.inputs["Image"]); nt.links.new(n_dn.outputs["Image"], n_out.inputs["Image"])
sc.render.image_settings.file_format = "PNG"; sc.render.image_settings.color_mode = "RGB"; sc.render.image_settings.color_depth = "8"
sc.render.filepath = dst
# 合成器渲染（无三维场景内容，只跑合成节点）
for o in list(sc.objects): bpy.data.objects.remove(o)
bpy.ops.render.render(write_still=True)
print("OIDN_DONE", dst, w, h, flush=True)
