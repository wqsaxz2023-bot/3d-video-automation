"""只读导出：0.7kg Blender 广告工程里已有的衣物网格 CLOTHES（2 条内裤 + 2 只袜子，一个布料物体）及其已烘焙布料缓存，
供 adweb（Three.js 逐帧渲染）直接使用。不重新建模、不重新解算；源 .blend 只读打开，不保存。

用法：<Blender> -b <源.blend> --factory-startup --disable-autoexec --python-exit-code 1 -P export_clothes.py -- <输出目录> <片段名> <起始帧> <结束帧>
输出（坐标已从 Blender Z 上换成产品坐标：米，Y 上，正面 +Z；x=X, y=Z, z=-Y）：
  <片段名>.bin   float32 [帧, 6480, 3]，只取布料修改器结果（关闭细分/加厚修改器，顶点数与原网格一致）
  <片段名>.json  帧范围、fps、每帧内桶转角（BASKET_AXIS 绕竖轴，弧度，已展开）、上盖相关物体角度、穿模统计
  mesh.json      （首次）三角面索引、每面材质号、每顶点衣物编号、材质颜色、静止（平铺）坐标
"""
import bpy, sys, os, json, math, hashlib
import numpy as np

argv = sys.argv[sys.argv.index("--") + 1:]
OUT, CLIP, F0, F1 = argv[0], argv[1], int(argv[2]), int(argv[3])
os.makedirs(OUT, exist_ok=True)
sc = bpy.context.scene
o = bpy.data.objects["CLOTHES"]
for m in o.modifiers:
    if m.type != "CLOTH": m.show_viewport = False; m.show_render = False
bas = bpy.data.objects.get("BASKET_AXIS")
lids = [x for x in bpy.data.objects if "LID" in x.name.upper() and x.type == "EMPTY"]

def to_prod(a):  # Blender (X,Y,Z) -> 产品 (x,y,z)
    return np.stack([a[:, 0], a[:, 2], -a[:, 1]], 1)

me0 = o.data
nV = len(me0.vertices)
if not os.path.exists(os.path.join(OUT, "mesh.json")):
    tris, tmat = [], []
    for p in me0.polygons:
        v = list(p.vertices)
        for k in range(1, len(v) - 1): tris += [v[0], v[k], v[k + 1]]; tmat.append(p.material_index)
    vg = np.full(nV, -1, int)
    for p in me0.polygons:
        for vi in p.vertices: vg[vi] = p.material_index // 2
    cols = []
    for m in me0.materials:
        pr = m.node_tree.nodes.get("Principled BSDF") if m and m.use_nodes else None
        cols.append({"name": m.name, "linear": [round(c, 5) for c in pr.inputs["Base Color"].default_value[:3]] if pr else None,
                     "roughness": round(pr.inputs["Roughness"].default_value, 3) if pr else None,
                     "sheen": round(pr.inputs["Sheen Weight"].default_value, 3) if pr else None})
    rest = to_prod(np.array([v.co[:] for v in me0.vertices], np.float32))
    json.dump({"verts": nV, "tris": tris, "triMat": tmat, "vertGarment": vg.tolist(), "materials": cols,
               "garments": ["内裤 白 #f6f2ea", "内裤 粉 #f0a9b8", "袜子 浅蓝 #9fc3e6", "袜子 浅灰 #c3c6cc"],
               "rest": np.round(rest, 5).reshape(-1).tolist()}, open(os.path.join(OUT, "mesh.json"), "w"))

frames, angs, lidang, stats = [], [], {x.name: [] for x in lids}, []
prev = None; unwrap = 0.0
for f in range(F0, F1 + 1):
    sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get()
    ev = o.evaluated_get(dg); me = ev.to_mesh()
    assert len(me.vertices) == nV, (len(me.vertices), nV)
    a = np.empty(nV * 3, np.float32); me.vertices.foreach_get("co", a); ev.to_mesh_clear()
    a = a.reshape(-1, 3)
    mw = np.array(o.matrix_world)
    a = (np.c_[a, np.ones(nV)] @ mw.T)[:, :3].astype(np.float32)
    P = to_prod(a); frames.append(P)
    if bas:
        th = bas.matrix_world.to_euler("XYZ").z
        if prev is not None:
            d = th - prev
            while d > math.pi: d -= 2 * math.pi
            while d < -math.pi: d += 2 * math.pi
            unwrap += d
        else: unwrap = th
        prev = th; angs.append(round(unwrap, 6))
    for x in lids: lidang[x.name].append([round(v, 5) for v in x.matrix_world.to_euler("XYZ")])
    r = np.hypot(P[:, 0], P[:, 2])
    stats.append({"f": f, "rMax": round(float(r.max()), 5), "nOver094": int((r > 0.094).sum()), "nOver096": int((r > 0.096).sum()), "yMin": round(float(P[:, 1].min()), 5), "yMax": round(float(P[:, 1].max()), 5)})

arr = np.stack(frames).astype(np.float32)
arr.tofile(os.path.join(OUT, CLIP + ".bin"))
src = bpy.data.filepath
h = hashlib.sha256(open(src, "rb").read()).hexdigest()
json.dump({"clip": CLIP, "source": src, "sourceSha256": h, "frameRange": [F0, F1], "fps": sc.render.fps, "frames": len(frames), "verts": nV,
           "binSha256": hashlib.sha256(arr.tobytes()).hexdigest(), "basketAngle": angs, "lidEmpties": lidang, "stats": stats,
           "note": "坐标=产品坐标（米，Y上，正面+Z）；只含布料修改器结果；内桶转角为 BASKET_AXIS 世界旋转（绕竖轴，已展开）"},
          open(os.path.join(OUT, CLIP + ".json"), "w"), ensure_ascii=False)
print("EXPORTED", CLIP, arr.shape, "rMax", max(s["rMax"] for s in stats), "yMin", min(s["yMin"] for s in stats))
