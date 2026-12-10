"""B 公寓封闭阳台洗衣角 · realistic-v1（Blender Cycles）
布局：洗衣柜（白门板 + 白石英台面）靠在阳台矮墙前，矮墙上方是整面铝合金推拉窗（深灰框、透明玻璃），窗外为 CC0 实拍 HDRI（公寓楼与草坪）；
顶部升降晾衣杆 + 空衣架；左右为乳胶漆墙；相机侧是通往客厅的门洞（暖色漫射补光）。日光与天光经窗直接进入。
坐标同 A：台面上表面 z=0，产品底面中心在原点。
"""
import bpy, bmesh, math, random
from mathutils import Vector
from lib import (box, lathe, link, mesh_obj, srgb, kelvin, mat_simple, mat_img_pbr, import_gltf_asset, ASSETS, shade, new_mat, lk)
from room_a_v2 import mat_tiles_v2, mat_quartz_v2, mat_lacquer_v2, mat_wall_stucco, mat_stoneware, towel
from room_a import tube
from components import wall_box, window, cabinet_run, counter, fill_light, sky_sun

FLOOR, CEIL = -0.86, 1.64
LW, RW, BW, FW = -1.5, 1.7, 0.34, -2.6
PARAPET, WIN_TOP = 0.12, 1.48


def hanger(name, x, y, z_rod, mat):
    """塑料衣架（挂钩 + 三角肩），挂在晾衣杆上"""
    bm = bmesh.new()
    pts = [(x - 0.2, y, z_rod - 0.16), (x, y, z_rod - 0.05), (x + 0.2, y, z_rod - 0.16), (x - 0.2, y, z_rod - 0.16)]
    tube(bm, pts, 0.004, 0.004, False, 8)
    hook = [(x, y, z_rod - 0.05), (x, y, z_rod - 0.01)] + [(x + 0.016 * math.sin(a), y, z_rod + 0.016 * math.cos(a)) for a in [i * math.pi / 8 for i in range(0, 13)]]
    tube(bm, hook, 0.0025, 0.0025, False, 6)
    o = mesh_obj(name, bm, mat)
    for p in o.data.polygons: p.use_smooth = True
    return o


def build(cfg):
    M = cfg["materials"]; Lc = cfg["light"]; Pp = cfg.get("props", {})
    paint = mat_wall_stucco("paint", M["paint"]["color"], M["paint"]["roughness"], M["paint"].get("normal", 0.12))
    ceil_paint = mat_wall_stucco("ceiling", M.get("ceiling", "#efede8"), 0.92, 0.06)
    ft = M["floorTile"]
    tile_floor = mat_tiles_v2("tile_floor", "xy", ft["size"], ft["grout"], ft["colors"], ft["groutColor"], ft["roughness"], offset=(-LW, -BW), tilt=0.0008, rough_var=0.08)
    quartz = mat_quartz_v2("quartz", M["quartz"]["color"], M["quartz"]["roughness"], M["quartz"].get("vein", 0.03))
    door = mat_lacquer_v2("door", M["lacquer"]["color"], M["lacquer"]["roughness"])
    plinth_m = mat_simple("plinth", "#d7d3cc", 0.6)
    handle_m = mat_simple("handle", M.get("handle", "#2b2a28"), 0.32, 0.85)
    alu = mat_simple("alu_frame", M.get("frame", "#3a3c3f"), 0.42, 0.75)
    glass = mat_simple("clear_glass", (1, 1, 1), 0.0, 0.0, **{"Transmission Weight": 1.0, "IOR": 1.5})
    sill = mat_quartz_v2("sill", "#dcd7cf", 0.3, 0.02)

    # ---- 壳体：后墙 = 阳台矮墙 + 整面窗洞 ----
    hole = (LW + 0.05, RW - 0.05, BW - 0.05, BW + 0.3, PARAPET, WIN_TOP)
    wall_box("wall_back", LW - 0.2, RW + 0.2, BW, BW + 0.24, FLOOR, CEIL, paint, holes=[hole])
    box("wall_left", LW - 0.2, LW, FW, BW + 0.24, FLOOR, CEIL, paint)
    box("wall_right", RW, RW + 0.2, FW, BW + 0.24, FLOOR, CEIL, paint)
    # 前墙（相机身后）带通往客厅的门洞：门洞外是明亮室内（补光）
    wall_box("wall_front", LW - 0.2, RW + 0.2, FW - 0.2, FW, FLOOR, CEIL, paint, holes=[(-0.4, 1.1, FW - 0.3, FW + 0.1, FLOOR, 1.2)])
    box("floor", LW - 0.2, RW + 0.2, FW - 0.6, BW + 0.24, FLOOR - 0.04, FLOOR, tile_floor)
    box("ceiling", LW - 0.2, RW + 0.2, FW - 0.6, BW + 0.24, CEIL, CEIL + 0.05, ceil_paint)
    sk = mat_simple("skirting", "#e8e5df", 0.5)
    for nm, x0, x1 in (("l", LW, LW + 0.012), ("r", RW - 0.012, RW)):
        box(f"skirt_{nm}", x0, x1, FW, BW, FLOOR, FLOOR + 0.08, sk, bevel=0.0015)
    window("win", "back", BW, LW + 0.05, RW - 0.05, PARAPET, WIN_TOP, alu, glass, panes=4, frame=0.055, sash=0.045, depth_in=0.08, sill_m=sill)

    # ---- 洗衣柜 + 台面 ----
    x0, x1 = -0.85, 0.85
    fy = cabinet_run("cab", x0, x1, BW, 0.58, FLOOR, -0.033, 3, door, door, plinth_m, handle_m, handle="bar")
    counter("counter", x0 - 0.01, x1 + 0.01, fy - 0.02, BW, quartz)

    # ---- 顶部升降晾衣杆 + 空衣架 ----
    rack = mat_simple("rack_alu", "#c8c9cb", 0.3, 0.9)
    zr = 1.32
    for y in (0.05, -0.3):
        bm = bmesh.new(); tube(bm, [(LW + 0.25, y, zr), (RW - 0.25, y, zr)], 0.013, 0.013, False, 16)
        o = mesh_obj(f"rack_rod{y}", bm, rack)
        for p in o.data.polygons: p.use_smooth = True
    for x in (LW + 0.45, RW - 0.45):
        box(f"rack_drop{x}", x - 0.012, x + 0.012, -0.14, -0.1, zr, CEIL, rack)
        box(f"rack_bar{x}", x - 0.012, x + 0.012, -0.32, 0.07, zr + 0.01, zr + 0.03, rack)
    hm = mat_simple("hanger", "#e9e7e3", 0.45)
    if Pp.get("hangers", True):
        for i, x in enumerate((-0.9, -0.62, 0.95)):
            hanger(f"hanger{i}", x, 0.05, zr, hm)

    # ---- 道具 ----
    def tm(nm, hexc):
        return (mat_img_pbr(f"terry_{nm}", "terry_cloth", 0.35, tint=hexc, normal=0.9, rough_add=0.15, ao=0.5, sheen=0.8, spec=0.3),
                mat_img_pbr(f"hem_{nm}", "waffle_pique_cotton", 0.22, tint=shade(srgb(hexc), 0.97), normal=0.5, rough_add=0.1, ao=0.3, sheen=0.4, spec=0.35))
    thin = cfg.get("towelStyle") == "thin"
    TK = dict(bulge=0.6, fill=0.97, crease=1.0, fuzz=cfg.get("towelFuzz", 0.0)) if thin else {}
    if Pp.get("towels", True):
        if thin:
            o1, t1 = towel("towel_b0", "bi", -0.55, 0.12, 0.0, 0.32, 0.21, 0.0105, tm("white", "#f1eee8"), 71, yaw=math.radians(-2), layers=5, sag=0.006, **TK)
            o2, t2 = towel("towel_b1", "tri", -0.548, 0.118, t1 - 0.002, 0.3, 0.2, 0.0088, tm("blue", "#c7cfd4"), 73, yaw=math.radians(1.5), layers=6, sag=0.004, **TK)
        else:
            o1, t1 = towel("towel_b0", "bi", -0.55, 0.12, 0.0, 0.32, 0.21, 0.016, tm("white", "#f1eee8"), 71, yaw=math.radians(-2), layers=3, sag=0.006)
            o2, t2 = towel("towel_b1", "tri", -0.548, 0.118, t1 - 0.005, 0.3, 0.2, 0.0125, tm("blue", "#c7cfd4"), 73, yaw=math.radians(1.5), layers=4, sag=0.004)
    if Pp.get("dispenser", True):
        sw = mat_stoneware("stoneware", "#e3ddd3", 0.42); steel = mat_simple("pump_steel", "#b9b8b4", 0.28, 1.0)
        bx, by = -0.77, 0.22
        lathe("dispenser", [(0.0, 0.0), (0.033, 0.0), (0.036, 0.003), (0.037, 0.012), (0.037, 0.11), (0.035, 0.128), (0.026, 0.142), (0.016, 0.148), (0.0155, 0.156), (0.0, 0.156)], sw, (bx, by, 0.0), 72)
        lathe("pump_collar", [(0.0, 0.0), (0.0175, 0.0), (0.0178, 0.002), (0.0178, 0.012), (0.012, 0.0135), (0.0, 0.0135)], steel, (bx, by, 0.154), 48)
        lathe("pump_stem", [(0.0, 0.0), (0.0045, 0.0), (0.0045, 0.022), (0.0, 0.022)], steel, (bx, by, 0.166), 24)
        box("pump_head", bx - 0.013, bx + 0.013, by - 0.011, by + 0.011, 0.186, 0.204, steel, bevel=0.005, seg=4)
        box("pump_nozzle", bx - 0.004, bx + 0.004, by - 0.044, by - 0.011, 0.193, 0.2, steel, bevel=0.0025, seg=3)
    if Pp.get("basket", True):
        import_gltf_asset("wicker_basket_02", (0.5, 0.1, 0.0), rot_z=math.radians(-8))
    if Pp.get("plant", True):
        import_gltf_asset("potted_plant_04", (0.72, 0.2, 0.0), rot_z=math.radians(70))

    # ---- 纱帘（v2）：压低窗景、给产品一个柔和的亮背景；半透明（透射 + 透明混合），轻微褶皱 ----
    Cu = cfg.get("curtain")
    if Cu:
        cm, nt, b = new_mat("voile"); nt.nodes.remove(b); out = nt.nodes["Material Output"]
        tr = nt.nodes.new("ShaderNodeBsdfTranslucent"); tr.inputs["Color"].default_value = srgb(Cu.get("color", "#f3f1ec"))
        df = nt.nodes.new("ShaderNodeBsdfDiffuse"); df.inputs["Color"].default_value = srgb(Cu.get("color", "#f3f1ec"))
        tp = nt.nodes.new("ShaderNodeBsdfTransparent")
        m1 = nt.nodes.new("ShaderNodeMixShader"); m1.inputs[0].default_value = 0.45; lk(nt, df.outputs[0], m1.inputs[1]); lk(nt, tr.outputs[0], m1.inputs[2])
        m2 = nt.nodes.new("ShaderNodeMixShader"); m2.inputs[0].default_value = Cu.get("opacity", 0.6); lk(nt, tp.outputs[0], m2.inputs[1]); lk(nt, m1.outputs[0], m2.inputs[2])
        lk(nt, m2.outputs[0], out.inputs["Surface"])
        for k, (x0, x1) in enumerate(Cu["panels"]):
            bm = bmesh.new(); nx = int((x1 - x0) / 0.01); nz = 40; rows = []
            y = Cu.get("y", BW + 0.05); z0, z1 = Cu.get("z", (PARAPET + 0.02, CEIL - 0.04))
            for iz in range(nz + 1):
                z = z0 + (z1 - z0) * iz / nz; row = []
                for ix in range(nx + 1):
                    x = x0 + (x1 - x0) * ix / nx
                    amp = Cu.get("amp", 0.018) * (1.0 + 0.35 * (1 - iz / nz))
                    yy = y - amp * (0.5 + 0.5 * math.sin(2 * math.pi * (x - x0) / Cu.get("pleat", 0.11) + 0.4 * math.sin(z * 3 + k)))
                    row.append(bm.verts.new((x, yy, z)))
                rows.append(row)
            for iz in range(nz):
                for ix in range(nx):
                    bm.faces.new((rows[iz][ix], rows[iz][ix + 1], rows[iz + 1][ix + 1], rows[iz + 1][ix]))
            o = mesh_obj(f"voile{k}", bm, cm)
            for pg in o.data.polygons: pg.use_smooth = True
        box("curtain_track", LW + 0.05, RW - 0.05, BW + 0.02, BW + 0.08, CEIL - 0.04, CEIL, mat_simple("track", "#e9e7e3", 0.4))

    # ---- 光：实拍天光 + 太阳 + 门户；门洞补光 ----
    portal_loc = ((LW + RW) / 2, BW + 0.03, (PARAPET + WIN_TOP) / 2)
    sky_sun(Lc, [(portal_loc, (math.radians(-90), 0, 0), RW - LW - 0.1, WIN_TOP - PARAPET)], ASSETS)
    fill_light(Lc, FW - 0.25, z=0.3, x=0.35)
