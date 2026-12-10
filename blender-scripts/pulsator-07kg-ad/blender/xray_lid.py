"""透明上盖（X 光）。
做法：上盖零件保留原材质（Dithered，写深度，前后遮挡正确），按 X 光系数淡出；另复制一层只有“玻璃边缘光”的外壳（Blended）按系数淡入。
修正 2026-10-17 用户反馈：原先把上盖材质整体改成 Blended，系数为 0 时也不写深度，白色内衬被画在黑玻璃面板之上——
合盖时看不到操作面板、开盖后内衬出现条纹；镜头切到透明上盖时应先看到操作面板再变透明。
过渡顺序（用户 2026-10-17：透明↔不透明过渡时不要显示内部结构，只显示操作面板渐渐变化）：
  变透明：内部零件在玻璃面板还不透明时瞬间隐去（被面板挡住看不到）→ 玻璃面板与外壳平滑淡出（Blended，无颗粒）→ 玻璃边缘光外壳淡入；
  变不透明：倒过来。内部零件只有 0/1 两种状态，不会出现半透明的内部结构。
apply(...) 给新场景用；unwrap_all() 先撤掉旧做法（已烘焙布料的 .blend 不用重算）。
"""
import bpy


def smooth(x): x = min(1, max(0, x)); return x * x * (3 - 2 * x)
def track(keys, t):
    if t <= keys[0][0]: return keys[0][1]
    for (ta, va), (tb, vb) in zip(keys, keys[1:]):
        if t <= tb: return va + (vb - va) * smooth((t - ta) / max(1e-6, tb - ta))
    return keys[-1][1]


def ctrl_group(sc, keys):
    grp = bpy.data.node_groups.get("XRAY_CTRL")
    if grp is None:
        grp = bpy.data.node_groups.new("XRAY_CTRL", "ShaderNodeTree")
        grp.interface.new_socket("Factor", in_out="OUTPUT", socket_type="NodeSocketFloat")
        gv = grp.nodes.new("ShaderNodeValue"); go = grp.nodes.new("NodeGroupOutput"); grp.links.new(gv.outputs[0], go.inputs[0])
    gv = next(n for n in grp.nodes if n.type == "VALUE")
    if gv.outputs[0].id_data.animation_data: gv.outputs[0].id_data.animation_data_clear()
    FPS = sc.render.fps
    for f in range(1, sc.frame_end + 1):
        gv.outputs[0].default_value = track(keys, (f - 1) / FPS); gv.outputs[0].keyframe_insert("default_value", frame=f)
    return grp


def unwrap_all():
    """撤掉旧做法：材质输出前的“原材质 ↔ 透明+边缘光”混合节点（由 XRAY_CTRL 驱动）→ 直接接回原材质，渲染方式回到 Dithered。"""
    n = 0
    for m in bpy.data.materials:
        if not m.use_nodes: continue
        nt = m.node_tree; out = next((x for x in nt.nodes if x.type == "OUTPUT_MATERIAL"), None)
        if not out or not out.inputs["Surface"].links: continue
        mx = out.inputs["Surface"].links[0].from_node
        if mx.type != "MIX_SHADER" or not mx.inputs[0].links: continue
        g = mx.inputs[0].links[0].from_node
        if g.type != "GROUP" or not g.node_tree or g.node_tree.name != "XRAY_CTRL": continue
        src = mx.inputs[1].links[0].from_socket
        nt.links.new(src, out.inputs["Surface"]); n += 1
        try: m.surface_render_method = "DITHERED"
        except Exception: pass
    return n


def apply(sc, lid_e, keys, rim=0.9, keep_ids=(), glass_ids=(70, 71)):
    """keys: [[t, 系数]]（0 = 实体，约 0.95 = 只剩玻璃边缘光）。keep_ids：保持实体的零件号（烘干模块等）。"""
    if max(v for _, v in keys) <= 1e-4: return 0   # 本镜头上盖一直是实体：不做任何改动
    grp = ctrl_group(sc, keys)
    # 外壳材质：透明 + 边缘光，按系数淡入（Blended，不投影）
    sh = bpy.data.materials.get("xray_shell")
    if sh is None:
        sh = bpy.data.materials.new("xray_shell"); sh.use_nodes = True; nt = sh.node_tree
        for x in list(nt.nodes):
            if x.type != "OUTPUT_MATERIAL": nt.nodes.remove(x)
        out = next(x for x in nt.nodes if x.type == "OUTPUT_MATERIAL")
        g = nt.nodes.new("ShaderNodeGroup"); g.node_tree = grp
        mr = nt.nodes.new("ShaderNodeMapRange"); mr.inputs["From Min"].default_value = 0.6; mr.inputs["From Max"].default_value = 0.95; mr.clamp = True   # 玻璃面板基本透明后才出现边缘光
        tr = nt.nodes.new("ShaderNodeBsdfTransparent"); tr2 = nt.nodes.new("ShaderNodeBsdfTransparent")
        em = nt.nodes.new("ShaderNodeEmission"); em.inputs["Color"].default_value = (0.72, 0.84, 1.0, 1)
        lw = nt.nodes.new("ShaderNodeLayerWeight"); lw.inputs["Blend"].default_value = 0.25
        pw = nt.nodes.new("ShaderNodeMath"); pw.operation = "POWER"; pw.inputs[1].default_value = 2.2
        mu = nt.nodes.new("ShaderNodeMath"); mu.operation = "MULTIPLY"; mu.inputs[1].default_value = rim
        nt.links.new(lw.outputs["Facing"], pw.inputs[0]); nt.links.new(pw.outputs[0], mu.inputs[0]); nt.links.new(mu.outputs[0], em.inputs["Strength"])
        ad = nt.nodes.new("ShaderNodeAddShader"); nt.links.new(tr2.outputs[0], ad.inputs[0]); nt.links.new(em.outputs[0], ad.inputs[1])
        mx = nt.nodes.new("ShaderNodeMixShader"); nt.links.new(g.outputs[0], mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], mx.inputs[0])
        nt.links.new(tr.outputs[0], mx.inputs[1]); nt.links.new(ad.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs["Surface"])
        try: sh.surface_render_method = "BLENDED"
        except Exception: pass
        # 不关“背面/重叠”：关掉会做深度预通道，把外壳后面的水体、烘干气流等半透明物体整片挡掉
    done = set(); nobj = 0
    for o in list(bpy.data.objects):
        if o.type != "MESH" or o.parent != lid_e or o.name.endswith("_XRAY"): continue
        if o.name[1:].isdigit() and int(o.name[1:]) in keep_ids: continue
        is_glass = o.name[1:].isdigit() and int(o.name[1:]) in glass_ids
        # 1) 原零件：每个材质复制一份（_lidx），在输出前接“原材质 → 透明”淡出（系数 0→0.95 映射为 0→1）
        for slot in o.material_slots:
            m = slot.material
            if not m: continue
            if not m.name.endswith("_lidx"):
                nm = m.name + "_lidx"; m = bpy.data.materials.get(nm) or m.copy(); m.name = nm; slot.material = m
            if is_glass and not m.name.endswith("_glass"):   # 玻璃面板/外壳单独一份材质（平滑淡入淡出）
                nm = m.name.replace("_lidx", "") + "_glass"; m = bpy.data.materials.get(nm) or m.copy(); m.name = nm; slot.material = m
            if m.name in done: continue
            done.add(m.name); nt = m.node_tree; out = next((x for x in nt.nodes if x.type == "OUTPUT_MATERIAL"), None)
            if not out or not out.inputs["Surface"].links: continue
            src = out.inputs["Surface"].links[0].from_socket
            g = nt.nodes.new("ShaderNodeGroup"); g.node_tree = grp
            mr = nt.nodes.new("ShaderNodeMapRange"); mr.clamp = True
            if is_glass:   # 玻璃面板：系数 0.05→0.6 之间平滑淡出（Blended，无颗粒）；不透明时照常写在不透明内衬之前（内衬写深度）
                mr.inputs["From Min"].default_value = 0.05; mr.inputs["From Max"].default_value = 0.6
            else:          # 内部零件：只有 0/1 两种状态，在玻璃面板仍不透明时切换（看不到半透明的内部结构）
                mr.inputs["From Min"].default_value = 0.01; mr.inputs["From Max"].default_value = 0.02
            tr = nt.nodes.new("ShaderNodeBsdfTransparent"); mx = nt.nodes.new("ShaderNodeMixShader"); mx.label = "XRAY_FADE"
            nt.links.new(g.outputs[0], mr.inputs["Value"]); nt.links.new(mr.outputs["Result"], mx.inputs[0])
            nt.links.new(src, mx.inputs[1]); nt.links.new(tr.outputs[0], mx.inputs[2]); nt.links.new(mx.outputs[0], out.inputs["Surface"])
            try: m.surface_render_method = "BLENDED" if is_glass else "DITHERED"
            except Exception: pass
        if is_glass and not o.get("xray_recentered"):   # 半透明物体按原点远近排序：原点都在世界原点时次序不定，黑色盖框 g71 会盖住玻璃面板 → 原点移到各自中心
            from mathutils import Matrix, Vector
            c = sum((Vector(b) for b in o.bound_box), Vector()) / 8
            o.data.transform(Matrix.Translation(-c)); o.matrix_basis = o.matrix_basis @ Matrix.Translation(c); o["xray_recentered"] = 1
        # 2) 玻璃边缘光外壳：共用网格的复制体，物体级材质
        d = o.copy(); d.name = o.name + "_XRAY"; sc.collection.objects.link(d)
        for slot in d.material_slots: slot.link = "OBJECT"; slot.material = sh
        d.visible_shadow = False; nobj += 1
    return nobj
