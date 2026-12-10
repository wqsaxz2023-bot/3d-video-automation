"""高质量导出：按源工程的成片渲染链求值 CLOTHES——布料（已烘焙）→ 腿口/裤口边界平滑（同 blender/smooth_garment_edges.py：
factor 0.65、10 次，只作用于边界顶点）→ 细分 1 级（源工程 render_levels=1）→ 加厚 0.7mm（源工程 SOLIDIFY）。
只在内存里加修改器与 UV，源 .blend 只读、不保存。UV 按 flat_layout.json 的衣物主平面投影（供针织法线贴图）。
用法：<Blender> -b scene_pilot_cloth.blend --factory-startup --disable-autoexec --python-exit-code 1 -P export_clothes_hq.py -- <输出目录> <片段名> <起始帧> <结束帧>
输出：<片段名>.bin（float32 [帧, 顶点, 3]，产品坐标）、<片段名>.json（帧范围、源哈希）、<片段名>_mesh.json（三角面、材质号、UV）
"""
import bpy, bmesh, sys, os, json, hashlib
import numpy as np
argv = sys.argv[sys.argv.index("--") + 1:]
OUT, CLIP, F0, F1 = argv[0], argv[1], int(argv[2]), int(argv[3])
sc = bpy.context.scene
o = bpy.data.objects["CLOTHES"]; me = o.data
flat = json.load(open(os.path.join(OUT, "flat_layout.json")))
mj = json.load(open(os.path.join(OUT, "mesh.json")))
vg_of = mj["vertGarment"]
# UV（静止形态 → 产品坐标 → 主平面投影 / 1.1cm）
uvl = me.uv_layers.new(name="knit")
co = np.array([v.co[:] for v in me.vertices]); prod = np.stack([co[:, 0], co[:, 2], -co[:, 1]], 1)
uvv = np.zeros((len(co), 2))
for i, g in enumerate(vg_of):
    R = np.array(flat[g]["R"]); c = np.array(flat[g]["c"]); d = prod[i] - c
    uvv[i] = [R[0] @ d / 0.011, R[2] @ d / 0.011]
for lp in me.loops: uvl.data[lp.index].uv = uvv[lp.vertex_index]
# 源工程渲染链
bm = bmesh.new(); bm.from_mesh(me); bnd = [v.index for v in bm.verts if v.is_boundary]; bm.free()
vg = o.vertex_groups.new(name="edge"); vg.add(bnd, 1.0, "REPLACE")
sm = o.modifiers.new("edge_smooth", "SMOOTH"); sm.factor = 0.65; sm.iterations = 10; sm.vertex_group = "edge"
idx = next(i for i, m in enumerate(o.modifiers) if m.type == "CLOTH") + 1
with bpy.context.temp_override(object=o, active_object=o):
    bpy.ops.object.modifier_move_to_index(modifier="edge_smooth", index=idx)
sub = o.modifiers["smooth"]; sub.levels = sub.render_levels; sub.show_viewport = True
sol = o.modifiers["thickness"]; sol.show_viewport = True
print("MODS", [(m.name, m.type) for m in o.modifiers], "subsurf", sub.levels, "solidify", sol.thickness, "boundary", len(bnd), flush=True)

frames, nV, topo = [], None, None
for f in range(F0, F1 + 1):
    sc.frame_set(f)
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); m = ev.to_mesh()
    if topo is None:
        m.calc_loop_triangles()
        tris = np.empty(len(m.loop_triangles) * 3, np.int32); m.loop_triangles.foreach_get("vertices", tris)
        tmat = np.empty(len(m.loop_triangles), np.int32); m.loop_triangles.foreach_get("material_index", tmat)
        uv = np.zeros((len(m.vertices), 2)); cnt = np.zeros(len(m.vertices))
        ul = m.uv_layers.get("knit")
        for lp in m.loops: uv[lp.vertex_index] += ul.data[lp.index].uv; cnt[lp.vertex_index] += 1
        uv /= np.maximum(cnt, 1)[:, None]
        nV = len(m.vertices); topo = (tris, tmat, uv)
    assert len(m.vertices) == nV
    a = np.empty(nV * 3, np.float32); m.vertices.foreach_get("co", a); ev.to_mesh_clear()
    a = a.reshape(-1, 3); frames.append(np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1))
arr = np.stack(frames).astype(np.float32); arr.tofile(os.path.join(OUT, CLIP + ".bin"))
tris, tmat, uv = topo
json.dump({"verts": nV, "tris": tris.tolist(), "triMat": tmat.tolist(), "uv": np.round(uv, 4).reshape(-1).tolist()}, open(os.path.join(OUT, CLIP + "_mesh.json"), "w"))
src = bpy.data.filepath
json.dump({"clip": CLIP, "source": src, "sourceSha256": hashlib.sha256(open(src, "rb").read()).hexdigest(), "frameRange": [F0, F1], "fps": sc.render.fps,
           "frames": len(frames), "verts": nV, "binSha256": hashlib.sha256(arr.tobytes()).hexdigest(),
           "chain": "cloth(baked) → edge_smooth(SMOOTH 0.65×10, boundary only) → subsurf L1 → solidify 0.7mm（同源工程成片渲染链）"},
          open(os.path.join(OUT, CLIP + ".json"), "w"), ensure_ascii=False)
print("EXPORTED", CLIP, arr.shape, "tris", len(tris) // 3, flush=True)
