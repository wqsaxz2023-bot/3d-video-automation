"""C 温暖简约家居洗衣角 · realistic-v1（Blender Cycles）
布局：浅橡木门板下柜 + 暖白石英台面，后墙暖米色微肌理乳胶漆（无瓷砖），右墙窗（白框、透明玻璃）射入低角度暖色午后阳光；
后墙左侧两层橡木层板（扫描藤篮、扫描陶瓷瓶）；地面橡木地板（真实木纹贴图 + 程序化拼缝）。坐标同 A。
"""
import bpy, bmesh, math, random
from mathutils import Vector
from lib import (box, lathe, link, mesh_obj, srgb, kelvin, mat_simple, mat_img_pbr, import_gltf_asset, uv_planar_by_normal, mat_end_grain, ASSETS, shade, new_mat, nn, lk, madd, mix_rgb)
from room_a_v2 import mat_quartz_v2, mat_wall_stucco, mat_stoneware, towel
from components import wall_box, window, cabinet_run, counter, fill_light, sky_sun

FLOOR, CEIL = -0.86, 1.64
LW, RW, BW, FW = -1.4, 1.1, 0.32, -2.8
WIN_U, WIN_Z = (-0.25, 0.85), (0.22, 1.42)     # 右墙窗：u 沿墙（世界 y = −u），z 高
SHELF_Z = (0.52, 0.88); SHELF_T = 0.038; SHELF_TOP = tuple(z + SHELF_T for z in SHELF_Z)   # 层板上表面（道具放置高度，修正：原先误用 A 的 0.538）


def mat_oak_planks(name, plank_w=0.18, plank_l=1.2):
    """橡木地板：white_oak_veneer 真实木纹（UV 沿 x）× 板缝（错缝砖块纹理）+ 逐板明度差"""
    m = mat_img_pbr(name, "white_oak_veneer", 0.6, normal=0.3, rough_add=0.08, ao=0.3, spec=0.45)
    nt = m.node_tree; b = nt.nodes["Principled BSDF"]
    tc = nt.nodes.new("ShaderNodeTexCoord")
    br = nn(nt, "ShaderNodeTexBrick", Scale=1.0, **{"Mortar Size": 0.0012, "Mortar Smooth": 0.3, "Brick Width": plank_l, "Row Height": plank_w})
    br.offset = 0.37; br.offset_frequency = 1
    br.inputs["Color1"].default_value = (0.9, 0.9, 0.9, 1); br.inputs["Color2"].default_value = (1.05, 1.05, 1.05, 1); br.inputs["Mortar"].default_value = (0.35, 0.33, 0.3, 1)
    lk(nt, tc.outputs["Object"], br.inputs["Vector"])
    base_link = b.inputs["Base Color"].links[0].from_socket
    col = mix_rgb(nt, 1.0, base_link, br.outputs["Color"], "MULTIPLY")
    lk(nt, col, b.inputs["Base Color"])
    return m


def build(cfg):
    M = cfg["materials"]; Lc = cfg["light"]; Pp = cfg.get("props", {})
    paint = mat_wall_stucco("paint", M["paint"]["color"], M["paint"]["roughness"], M["paint"].get("normal", 0.2))
    ceil_paint = mat_wall_stucco("ceiling", M.get("ceiling", "#efebe5"), 0.92, 0.06)
    quartz = mat_quartz_v2("quartz", M["quartz"]["color"], M["quartz"]["roughness"], M["quartz"].get("vein", 0.04))
    oak = mat_img_pbr("oak_door", "white_oak_veneer", 0.6, normal=0.3, rough_add=0.1, ao=0.25, spec=0.45)
    oak_end = mat_end_grain("oak_end", "#a88a66")
    floor_m = mat_oak_planks("oak_floor")
    plinth_m = mat_simple("plinth", "#6d5a46", 0.6)
    handle_m = mat_simple("handle_brass", M.get("handle", "#9c7b4c"), 0.35, 1.0)
    frame_m = mat_simple("frame_white", "#efede8", 0.4)
    glass = mat_simple("clear_glass", (1, 1, 1), 0.0, 0.0, **{"Transmission Weight": 1.0, "IOR": 1.5})
    sill = mat_quartz_v2("sill", "#e6e0d6", 0.3, 0.02)

    # ---- 壳体：右墙开窗 ----
    box("wall_back", LW - 0.2, RW + 0.2, BW, BW + 0.2, FLOOR, CEIL, paint)
    box("wall_left", LW - 0.2, LW, FW, BW + 0.2, FLOOR, CEIL, paint)
    y_a, y_b = -WIN_U[1], -WIN_U[0]
    wall_box("wall_right", RW, RW + 0.2, FW, BW + 0.2, FLOOR, CEIL, paint, holes=[(RW - 0.1, RW + 0.3, y_a, y_b, WIN_Z[0], WIN_Z[1])])
    box("wall_front", LW - 0.2, RW + 0.2, FW - 0.2, FW, FLOOR, CEIL, paint)
    fl = box("floor", LW - 0.2, RW + 0.2, FW - 0.2, BW + 0.2, FLOOR - 0.03, FLOOR, None)
    fl.data.materials.append(floor_m); uv_planar_by_normal(fl, "x")
    box("ceiling", LW - 0.2, RW + 0.2, FW - 0.2, BW + 0.2, CEIL, CEIL + 0.05, ceil_paint)
    sk = mat_simple("skirting", "#ebe5dc", 0.5)
    box("skirt_l", LW, LW + 0.012, FW, BW, FLOOR, FLOOR + 0.08, sk, bevel=0.0015)
    window("win", "right", RW, WIN_U[0], WIN_U[1], WIN_Z[0], WIN_Z[1], frame_m, glass, panes=2, frame=0.05, sash=0.04, depth_in=0.07, sill_m=sill)

    # ---- 橡木门板下柜 + 台面（左端到墙，右端离窗墙 0.25m） ----
    x0, x1 = LW, 0.85
    fy = cabinet_run("cab", x0, x1, BW, 0.58, FLOOR, -0.033, 4, None, oak, plinth_m, handle_m, handle="bar")
    for o in [o for o in bpy.data.objects if o.name.startswith("cab_door")]:
        o.data.materials.clear(); o.data.materials.append(oak); o.data.materials.append(oak_end); uv_planar_by_normal(o, "z", end_mat_index=None)
    counter("counter", x0, x1 + 0.01, fy - 0.02, BW, quartz)

    # ---- 后墙左侧橡木层板 ----
    for k, z in enumerate(SHELF_Z):
        sh = box(f"shelf{k}", -1.2, -0.5, 0.08, BW, z, z + SHELF_T, None, bevel=0.0015)
        sh.data.materials.append(oak); sh.data.materials.append(oak_end); uv_planar_by_normal(sh, "x", end_mat_index=1)

    # ---- 道具 ----
    def tm(nm, hexc):
        return (mat_img_pbr(f"terry_{nm}", "terry_cloth", 0.35, tint=hexc, normal=0.9, rough_add=0.15, ao=0.5, sheen=0.8, spec=0.3),
                mat_img_pbr(f"hem_{nm}", "waffle_pique_cotton", 0.22, tint=shade(srgb(hexc), 0.97), normal=0.5, rough_add=0.1, ao=0.3, sheen=0.4, spec=0.35))
    waffle = lambda nm, hexc: (mat_img_pbr(f"waffle_{nm}", "waffle_pique_cotton", 0.3, tint=hexc, normal=0.7, rough_add=0.12, ao=0.45, sheen=0.5, spec=0.3),) * 2
    thin = cfg.get("towelStyle") == "thin"
    TK = dict(bulge=0.6, fill=0.97, crease=1.0, fuzz=cfg.get("towelFuzz", 0.0)) if thin else {}
    if Pp.get("towels", True):
        if thin:
            o1, t1 = towel("towel_c0", "tri", -0.52, 0.1, 0.0, 0.31, 0.205, 0.0092, tm("cream", "#e9dfcf"), 81, yaw=math.radians(-1.5), layers=6, sag=0.004, **TK)
            o2, t2 = towel("towel_c1", "bi", -0.515, 0.104, t1 - 0.002, 0.3, 0.2, 0.0105, tm("clay", "#c99a7e"), 83, yaw=math.radians(2.0), layers=5, sag=0.006, **TK)
        else:
            o1, t1 = towel("towel_c0", "tri", -0.52, 0.1, 0.0, 0.31, 0.205, 0.0135, tm("cream", "#e9dfcf"), 81, yaw=math.radians(-1.5), layers=4, sag=0.004)
            o2, t2 = towel("towel_c1", "bi", -0.515, 0.104, t1 - 0.004, 0.3, 0.2, 0.015, tm("clay", "#c99a7e"), 83, yaw=math.radians(2.0), layers=3, sag=0.006)
        towel("towel_roll", "roll", -0.86, 0.2, SHELF_TOP[0], 0.26, 0.0, 0.0055, waffle("oat", "#ddd2c0"), 85, yaw=math.radians(92))
    if Pp.get("dispenser", True):
        sw = mat_stoneware("stoneware", "#d8c8b4", 0.42); brass = mat_simple("pump_brass", "#a8854f", 0.3, 1.0)
        bx, by = -0.8, 0.22
        lathe("dispenser", [(0.0, 0.0), (0.033, 0.0), (0.036, 0.003), (0.037, 0.012), (0.037, 0.11), (0.035, 0.128), (0.026, 0.142), (0.016, 0.148), (0.0155, 0.156), (0.0, 0.156)], sw, (bx, by, 0.0), 72)
        lathe("pump_collar", [(0.0, 0.0), (0.0175, 0.0), (0.0178, 0.002), (0.0178, 0.012), (0.012, 0.0135), (0.0, 0.0135)], brass, (bx, by, 0.154), 48)
        lathe("pump_stem", [(0.0, 0.0), (0.0045, 0.0), (0.0045, 0.022), (0.0, 0.022)], brass, (bx, by, 0.166), 24)
        box("pump_head", bx - 0.013, bx + 0.013, by - 0.011, by + 0.011, 0.186, 0.204, brass, bevel=0.005, seg=4)
        box("pump_nozzle", bx - 0.004, bx + 0.004, by - 0.044, by - 0.011, 0.193, 0.2, brass, bevel=0.0025, seg=3)
    if Pp.get("basketShelf", True):   # 层板上只放篮身（扫描模型的斜靠篮盖会伸出层板端头悬空），坐在层板上表面
        root, ms = import_gltf_asset("wicker_basket_02", (-0.66, 0.2, SHELF_TOP[0]), rot_z=math.radians(6))
        for o in ms:
            if "lid" in o.name: bpy.data.objects.remove(o, do_unlink=True)
    if Pp.get("vase", True):
        import_gltf_asset("ceramic_vase_02", (-0.95, 0.2, SHELF_TOP[1]), rot_z=0.0)
    if Pp.get("plant", True):
        import_gltf_asset("potted_plant_04", (0.6, 0.18, 0.0), rot_z=math.radians(200))

    # ---- 光：右窗午后暖阳 + 实拍天光；相机侧补光 ----
    pl = (RW + 0.03, (y_a + y_b) / 2, (WIN_Z[0] + WIN_Z[1]) / 2)
    sky_sun(Lc, [(pl, (0, math.radians(90), 0), y_b - y_a, WIN_Z[1] - WIN_Z[0])], ASSETS)
    fill_light(Lc, FW + 0.05, z=0.75, x=-0.2)
