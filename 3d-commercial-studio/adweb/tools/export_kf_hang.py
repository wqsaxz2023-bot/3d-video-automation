"""只读导出 build/kf_one/kf_full.blend 里已固化的挂起内裤 KF_BRIEFS_HANG（2098 顶点，修改器：加厚 0.9mm → 细分 2 级）、
它所在的夹式衣架 KF_HANGER0（横梁、挂钩座、两只夹子与弹簧、挂钩曲线）和墙面横杆 KF_RAIL（含两端立柱与装饰圈）。
不运行任何建模/解算脚本；按物体自身修改器求值后导出，位置、大小原样（产品坐标：x=X, y=Z, z=−Y）。源 .blend 不保存。
内裤颜色在源工程里是顶点属性 trim 经颜色渐变混合粉色本体与玫瑰色滚边，这里一并导出 trim 与渐变节点，网页端按同一规则上色。
用法：<Blender> -b kf_full.blend --factory-startup --disable-autoexec --python-exit-code 1 -P export_kf_hang.py -- <输出目录>
输出：kf_hang.json（物体列表、材质参数、渐变）+ 每个物体的 <名>.pos.bin（float32）/<名>.idx.bin（uint32）/ 内裤另有 trim.bin（float32）
"""
import bpy, sys, os, json, hashlib
import numpy as np

OUT = sys.argv[sys.argv.index("--") + 1:][0]
os.makedirs(OUT, exist_ok=True)
O = bpy.data.objects
dg = bpy.context.evaluated_depsgraph_get()
names = ["KF_BRIEFS_HANG", "KF_RAIL", "KF_RAIL_POST0", "KF_RAIL_POST1", "KF_RAIL_ROSE0", "KF_RAIL_ROSE1"] + sorted(n.name for n in O if n.name.startswith("KF_HANGER0_"))

def mat_info(m):
    if not m: return None
    pr = next((n for n in m.node_tree.nodes if n.type == "BSDF_PRINCIPLED"), None)
    g = lambda k: pr.inputs[k].default_value if pr else None
    return {"name": m.name, "baseLinear": [round(x, 4) for x in g("Base Color")[:3]], "roughness": round(g("Roughness"), 3), "metallic": round(g("Metallic"), 3),
            "sheen": round(g("Sheen Weight"), 3), "coat": round(g("Coat Weight"), 3)}

out = {"source": bpy.data.filepath, "sourceSha256": hashlib.sha256(open(bpy.data.filepath, "rb").read()).hexdigest(), "objects": [],
       "note": "坐标为产品坐标（米，Y 上，正面 +Z）；按物体自身修改器求值（内裤：加厚 0.9mm → 细分 2 级；衣架零件：倒角）"}
for n in names:
    o = O.get(n)
    if not o: print("缺物体", n, flush=True); continue
    ev = o.evaluated_get(dg)
    me = bpy.data.meshes.new_from_object(ev, depsgraph=dg)   # 曲线（挂钩）也按其几何转网格
    me.transform(o.matrix_world)
    me.calc_loop_triangles()
    co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get("co", co); co = co.reshape(-1, 3)
    P = np.stack([co[:, 0], co[:, 2], -co[:, 1]], 1).astype(np.float32)
    tri = np.empty(len(me.loop_triangles) * 3, np.uint32); me.loop_triangles.foreach_get("vertices", tri)
    stem = n
    P.tofile(os.path.join(OUT, stem + ".pos.bin")); tri.tofile(os.path.join(OUT, stem + ".idx.bin"))
    ent = {"name": n, "verts": len(P), "tris": len(tri) // 3, "material": mat_info(o.active_material if o.type != "CURVE" else (o.data.materials[0] if o.data.materials else None)),
           "bboxMin": P.min(0).round(4).tolist(), "bboxMax": P.max(0).round(4).tolist(), "mods": [(m.name, m.type) for m in o.modifiers] if o.type == "MESH" else ["curve"]}
    a = me.attributes.get("trim")
    if a is not None:
        t = np.empty(len(me.vertices), np.float32); a.data.foreach_get("value", t); t.tofile(os.path.join(OUT, stem + ".trim.bin")); ent["trim"] = True
    out["objects"].append(ent)
    bpy.data.meshes.remove(me)
    print("导出", n, ent["verts"], "顶点", ent["tris"], "三角", flush=True)
# 内裤混合材质：渐变（trim → 系数）与两种颜色（源工程 KF_briefs_pink / KF_briefs_trim）
mix = bpy.data.materials["KF_briefs_mix"]
ramp = next(n for n in mix.node_tree.nodes if n.type == "VALTORGB").color_ramp
out["briefsMix"] = {"ramp": [[round(e.position, 4), [round(c, 4) for c in e.color[:3]]] for e in ramp.elements], "interpolation": ramp.interpolation,
                    "pink": mat_info(bpy.data.materials["KF_briefs_pink"]), "trim": mat_info(bpy.data.materials["KF_briefs_trim"]), "mix": mat_info(mix)}
json.dump(out, open(os.path.join(OUT, "kf_hang.json"), "w"), ensure_ascii=False, indent=1)
print("KF_DONE", len(out["objects"]), flush=True)
