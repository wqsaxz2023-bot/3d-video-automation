"""衣物腿口/裤口边界平滑（不重算布料）：内裤腿口由网格方格裁出，边界呈锯齿，4K 下明显。给 CLOTHES 加一个只作用于边界顶点的“平滑”修改器
（布料解算之后、细分之前），边界顶点逐帧向相邻顶点平均，锯齿被抹平。静止衣物（无布料修改器）同样适用。
用法: Blender -b <scene.blend> --python blender/smooth_garment_edges.py [-- --out <另存.blend>]
"""
import bpy, bmesh, sys
argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
out = argv[argv.index("--out") + 1] if "--out" in argv else bpy.data.filepath
o = bpy.data.objects.get("CLOTHES")
if o and "edge_smooth" not in o.modifiers:
    bm = bmesh.new(); bm.from_mesh(o.data); bnd = [v.index for v in bm.verts if v.is_boundary]; bm.free()
    vg = o.vertex_groups.get("edge") or o.vertex_groups.new(name="edge"); vg.add(bnd, 1.0, "REPLACE")
    sm = o.modifiers.new("edge_smooth", "SMOOTH"); sm.factor = 0.65; sm.iterations = 10; sm.vertex_group = "edge"
    idx = next((i for i, m in enumerate(o.modifiers) if m.type == "CLOTH"), -1) + 1   # 放在布料之后（没有布料时放最前）
    bpy.context.view_layer.objects.active = o
    with bpy.context.temp_override(object=o, active_object=o):
        bpy.ops.object.modifier_move_to_index(modifier="edge_smooth", index=idx)
    print("EDGE_SMOOTH", len(bnd), "boundary verts", [m.name for m in o.modifiers], flush=True)
bpy.ops.wm.save_as_mainfile(filepath=out)
