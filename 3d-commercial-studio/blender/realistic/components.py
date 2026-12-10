"""写实场景通用构件（B/C 及后续场景复用；A v1/v2 保持各自独立代码不动）。
Blender 坐标：X 右，Y 向后墙，Z 上；台面上表面 z=0，产品底面中心在原点。
"""
import bpy, bmesh, math
from mathutils import Vector
from lib import box, link, mesh_obj, ray_vis, mat_simple, kelvin


def wall_box(name, x0, x1, y0, y1, z0, z1, mat, holes=()):
    """墙体（可布尔开多个洞：holes = [(x0,x1,y0,y1,z0,z1), ...]）"""
    w = box(name, x0, x1, y0, y1, z0, z1, mat)
    for i, h in enumerate(holes):
        c = box(f"{name}_cut{i}", *h)
        md = w.modifiers.new(f"hole{i}", "BOOLEAN"); md.operation = "DIFFERENCE"; md.object = c; md.solver = "EXACT"
        c.hide_render = True; c.hide_viewport = True
    return w


def _map(axis, u, w, z):
    """窗在墙面局部坐标：u 沿墙、w 进深（正值朝室外）、z 高 → 世界坐标。axis='back'：墙法线 −Y（墙在 +Y）；'left'：墙在 −X；'right'：墙在 +X"""
    if axis == "back": return (u, w, z)
    if axis == "left": return (-w, u, z)
    return (w, -u, z)


def wbox(name, axis, u0, u1, w0, w1, z0, z1, mat, bevel=0.001):
    a = _map(axis, u0, w0, z0); b = _map(axis, u1, w1, z1)
    return box(name, min(a[0], b[0]), max(a[0], b[0]), min(a[1], b[1]), max(a[1], b[1]), z0, z1, mat, bevel=bevel)


def window(prefix, axis, wall_in, u0, u1, z0, z1, frame_m, glass_m, panes=2, frame=0.05, sash=0.04, depth_in=0.06, sill_m=None, clear=True):
    """铝窗：外框 + 竖梃（panes 扇）+ 扇框 + 玻璃（透明：对阴影/漫射光线不可见，日光与天光直接入室）+ 可选窗台石。
    wall_in = 墙内表面坐标（back: y；left: x 取正值距离；right: x）。框在墙厚中部。"""
    w0 = wall_in + depth_in; w1 = w0 + 0.06
    e = 0.002; zb = z0 + (0.015 if sill_m else 0.0)
    wbox(f"{prefix}_head", axis, u0 - e, u1 + e, w0, w1, z1 - frame, z1 + e, frame_m)
    wbox(f"{prefix}_sill", axis, u0 - e, u1 + e, w0, w1, zb, zb + frame, frame_m)
    wbox(f"{prefix}_jamb0", axis, u0 - e, u0 + frame, w0, w1, zb + frame, z1 - frame, frame_m)
    wbox(f"{prefix}_jamb1", axis, u1 - frame, u1 + e, w0, w1, zb + frame, z1 - frame, frame_m)
    pw = (u1 - u0 - 2 * frame) / panes; glass = []
    for k in range(panes):
        a = u0 + frame + k * pw; b = a + pw
        if k > 0: wbox(f"{prefix}_mull{k}", axis, a - 0.022, a + 0.022, w0, w1, zb + frame, z1 - frame, frame_m)
        aa, bb = a + (0.022 if k > 0 else 0), b - (0.022 if k < panes - 1 else 0)
        ws0, ws1 = w0 + 0.012, w1 - 0.012
        wbox(f"{prefix}_s{k}_t", axis, aa, bb, ws0, ws1, z1 - frame - sash, z1 - frame, frame_m)
        wbox(f"{prefix}_s{k}_b", axis, aa, bb, ws0, ws1, zb + frame, zb + frame + sash, frame_m)
        wbox(f"{prefix}_s{k}_l", axis, aa, aa + sash, ws0, ws1, zb + frame + sash, z1 - frame - sash, frame_m)
        wbox(f"{prefix}_s{k}_r", axis, bb - sash, bb, ws0, ws1, zb + frame + sash, z1 - frame - sash, frame_m)
        g = wbox(f"{prefix}_glass{k}", axis, aa + sash, bb - sash, (w0 + w1) / 2 - 0.002, (w0 + w1) / 2 + 0.002, zb + frame + sash, z1 - frame - sash, glass_m, bevel=0)
        ray_vis(g, camera=True, diffuse=False, glossy=True, transmission=True, shadow=False, scatter=False) if clear else ray_vis(g, camera=True, diffuse=False, glossy=False, transmission=True, shadow=False, scatter=False)
        glass.append(g)
    if sill_m is not None:
        wbox(f"{prefix}_stone", axis, u0 - 0.02, u1 + 0.02, wall_in - 0.03, w1 + 0.02, z0 - 0.005, z0 + 0.02, sill_m, bevel=0.002)
    return glass


def cabinet_run(prefix, x0, x1, back_y, depth, floor, top, doors, door_m, carcass_m, plinth_m, handle_m=None, handle="bar", gap=0.003, plinth=0.1):
    """下柜：柜体 + 内缩踢脚 + 门板（等分、3mm 缝、倒角）+ 拉手（bar 立柱拉手 / none 无拉手）。柜门前表面 y = back_y - depth"""
    fy = back_y - depth
    box(f"{prefix}_carcass", x0, x1, fy + 0.018, back_y, floor + plinth, top, carcass_m)
    box(f"{prefix}_plinth", x0, x1, fy + 0.06, back_y, floor, floor + plinth, plinth_m)
    dz0, dz1 = floor + plinth + gap, top - gap
    w = (x1 - x0 - (doors + 1) * gap) / doors
    for k in range(doors):
        a = x0 + gap + k * (w + gap)
        box(f"{prefix}_door{k}", a, a + w, fy, fy + 0.018, dz0, dz1, door_m, bevel=0.0015)
        if handle == "bar" and handle_m is not None:
            x = a + w - 0.035 if k % 2 == 0 else a + 0.035; zt = dz1 - 0.04; L = 0.16
            box(f"{prefix}_h{k}", x - 0.006, x + 0.006, fy - 0.026, fy - 0.014, zt - L, zt, handle_m, bevel=0.0045, seg=4)
            for zz in (zt - 0.016, zt - L + 0.016):
                box(f"{prefix}_h{k}p", x - 0.004, x + 0.004, fy - 0.016, fy, zz - 0.004, zz + 0.004, handle_m, bevel=0.002)
    return fy


def counter(prefix, x0, x1, y_front, y_back, mat, thick=0.03):
    return box(prefix, x0, x1, y_front, y_back, -thick, 0.0, mat, bevel=0.003, seg=4)


def fill_light(Lc, y, z=0.75, x=0.4):
    F = Lc.get("fill")
    if not F or F.get("strength", 0) <= 0: return
    ld = bpy.data.lights.new("FILL", "AREA"); ld.shape = "RECTANGLE"; ld.size, ld.size_y = F["size"]
    ld.energy = F["strength"]; ld.color = kelvin(F["colorK"]); ld.spread = math.radians(130)
    lo = bpy.data.objects.new("FILL", ld); link(lo); lo.location = (x, y, z); lo.rotation_euler = (math.radians(90), 0, 0)
    lo.visible_camera = False; lo.visible_glossy = False


def sky_sun(Lc, portals, assets_dir):
    """实拍 HDRI 天光（CC0）+ 太阳灯 + 光门户（窗洞）。portals = [(loc, rot_euler, size_x, size_y), ...]"""
    H = Lc["hdri"]
    w = bpy.data.worlds.new("world_hdri"); w.use_nodes = True; nt = w.node_tree
    bg = nt.nodes["Background"]; env = nt.nodes.new("ShaderNodeTexEnvironment")
    env.image = bpy.data.images.load(str(assets_dir / H["asset"] / H["file"]), check_existing=True)
    tc = nt.nodes.new("ShaderNodeTexCoord"); mp = nt.nodes.new("ShaderNodeMapping"); mp.inputs["Rotation"].default_value = (0, 0, math.radians(H.get("rotZ", 0)))
    nt.links.new(tc.outputs["Generated"], mp.inputs["Vector"]); nt.links.new(mp.outputs["Vector"], env.inputs["Vector"]); nt.links.new(env.outputs["Color"], bg.inputs["Color"])
    bg.inputs["Strength"].default_value = H.get("strength", 1.0)
    bpy.context.scene.world = w
    S = Lc.get("sun")
    if S:
        sd = bpy.data.lights.new("SUN", "SUN"); sd.energy = S["strength"]; sd.angle = math.radians(S.get("angle", 1.0)); sd.color = kelvin(S.get("colorK", 5600))
        so = bpy.data.objects.new("SUN", sd); link(so)
        d = Vector(S["dir"]).normalized()   # 光线前进方向（世界坐标）
        so.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    for i, (loc, rot, sx, sy) in enumerate(portals):
        pd = bpy.data.lights.new(f"PORTAL{i}", "AREA"); pd.shape = "RECTANGLE"; pd.size = sx; pd.size_y = sy; pd.cycles.is_portal = True
        po = bpy.data.objects.new(f"PORTAL{i}", pd); link(po); po.location = loc; po.rotation_euler = rot
