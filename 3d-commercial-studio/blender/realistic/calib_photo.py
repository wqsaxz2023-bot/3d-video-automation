"""实拍对照校准场景（不进入成片）：复现产品资料库 01_闭盖实拍.jpg 的拍摄条件近似——
木纹办公桌 + 室内日光/日光灯 HDRI（Poly Haven CC0 empty_play_room，无人）+ 盖上方手持的纸板（实拍中压暗玻璃盖）。
用于并排比较机身缎面漆高光宽度/强度与黑玻璃盖层次，校准产品材质参数（底色与几何不变）。"""
import bpy, math
from mathutils import Vector
from lib import box, mat_simple, mat_img_pbr, uv_planar_by_normal, ASSETS
from components import sky_sun


def build(cfg):
    desk = mat_img_pbr("desk_wood", "white_oak_veneer", 0.6, tint="#8a6a4c", normal=0.2, rough_add=0.15, ao=0.2, spec=0.4)
    d = box("desk", -0.6, 0.6, -0.45, 0.35, -0.025, 0.0, None, bevel=0.002); d.data.materials.append(desk); uv_planar_by_normal(d, "x")
    C = cfg.get("cardboard")
    if C:
        cb = mat_simple("cardboard", "#9c7650", 0.85)
        o = box("cardboard", -0.22, 0.22, -0.02, 0.0, 0.0, 0.3, cb)   # 竖直放置后旋转成手持角度
        o.location = (0, 0, 0); o.rotation_euler = (math.radians(C.get("tiltDeg", 70)), 0, math.radians(C.get("yawDeg", 0)))
        o.location = Vector(C["pos"])
    sky_sun(cfg["light"], [], ASSETS)
