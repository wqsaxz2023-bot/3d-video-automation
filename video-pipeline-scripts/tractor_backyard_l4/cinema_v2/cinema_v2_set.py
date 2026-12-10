#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
cinema_v2_set.py
================
「秋日黄金时刻 · 小小农场主的收获接力」v2 场景扩展模块（Blender 4.2 LTS / Cycles）。
由 render_tractor_backyard_cinema_v2_l4.py 导入，不单独运行。定稿场景脚本与 v1 脚本均不修改。

内容
  * Terrain            微起伏地形 terrain_z(x, y)：3 倍频程细节 ±2.5 cm + 低频缓坡 ±6 cm；
                       车道 / 停车位 / 叶堆 / 石板 / 道具 / 栅栏脚按 0.3 m 软边压平到 z=0；水洼下凹 2 cm。
                       草坪网格、近景加密片、落叶落地判定、道具摆放全部调用同一个函数。
  * build_lawn_v2      2.5 cm 草坪网格（numpy 直写）+ 近景 1.25 cm 加密片（边界线性缝合，无裂缝），
                       逐顶点属性：grass / grass_edge / leaves / flowers / moss / clover / sway / v2_mask(湿润,苔藓,车辙)
  * 水洼（IOR 1.333 透射水面 + 25 cm 湿润过渡 + 着色器环形涟漪）、石缝苔藓 / 三叶草、红砖花坛、长椅草帽、
    木箱南瓜苹果、原木堆、镀锌洒水壶、程序化野花 / 灌木 / 蕨类 / 苔石（Poly Haven 候选素材可用时优先用）
  * resolve_asset      Poly Haven：files/<id> 校验 → assets?type= 按分类 / 标签检索同类 → 程序化兜底；结果缓存
  * Gobo 树冠遮光板、14×12×4 m 均匀体积域（各向异性 0.72）、倾倒扬尘局部体积、微尘点云（确定性漂移时钟）
  * 落叶材质 v2（透光 0.40、叶脉调制、叶缘焦褐、斑点）、主角枫叶网格 + 材质、车漆橘皮清漆、轮胎湿泥
  * sanitize_ids       把导入件里带型号代号的 ID 名 / 自定义属性统一改成 GREEN_* / RED_*（代号从 manifest 推导，
                       本文件不出现任何型号或品牌明文）
"""

import json
import math
import os
import random
import re
import urllib.error
import urllib.request

import bpy
import numpy as np
from mathutils import Matrix, Vector

PH_FILES = "https://api.polyhaven.com/files/"
PH_ASSETS = "https://api.polyhaven.com/assets?type="
UA = {"User-Agent": "blender-scene-render/1.0"}


# ================================================================================================
# 小工具
# ================================================================================================
def node(nt, idname, loc=(0, 0), **props):
    n = nt.nodes.new(idname)
    n.location = loc
    for k, v in props.items():
        setattr(n, k, v)
    return n


def smoothstep(e0, e1, x):
    t = np.clip((x - e0) / (e1 - e0), 0.0, 1.0)
    return t * t * (3.0 - 2.0 * t)


def sstep(e0, e1, x):
    t = min(1.0, max(0.0, (x - e0) / (e1 - e0)))
    return t * t * (3.0 - 2.0 * t)


def link_only(obj, col):
    for c in list(obj.users_collection):
        c.objects.unlink(obj)
    col.objects.link(obj)


def np_mesh(name, verts, faces, col, smooth=True, mat=None):
    """Fast mesh from numpy arrays (faces: (M, k) int array with a fixed corner count)."""
    verts = np.asarray(verts, dtype=np.float32).reshape(-1, 3)
    faces = np.asarray(faces, dtype=np.int32)
    me = bpy.data.meshes.new(name)
    me.vertices.add(len(verts))
    me.vertices.foreach_set("co", verts.ravel())
    if faces.size:
        m, k = faces.shape
        me.loops.add(m * k)
        me.polygons.add(m)
        me.polygons.foreach_set("loop_start", np.arange(0, m * k, k, dtype=np.int32))
        me.polygons.foreach_set("vertices", faces.ravel())
    me.update(calc_edges=True)
    if smooth and faces.size:
        me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    return ob


def py_mesh(name, verts, faces, col, smooth=True, mat=None, uvs=None):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    if uvs is not None:
        uv = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li in poly.loop_indices:
                uv.data[li].uv = uvs[me.loops[li].vertex_index]
    me.update()
    if smooth:
        me.shade_smooth()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    if mat is not None:
        me.materials.append(mat)
    return ob


def set_point_attr(me, name, values, kind="FLOAT"):
    a = me.attributes.get(name) or me.attributes.new(name, kind, "POINT")
    a.data.foreach_set("value", np.asarray(values, dtype=np.float32).ravel())
    return a


def set_color_attr(me, name, rgba):
    a = me.color_attributes.get(name) or me.color_attributes.new(name, "FLOAT_COLOR", "POINT")
    a.data.foreach_set("color", np.asarray(rgba, dtype=np.float32).ravel())
    return a


def lathe(name, profile, col, segs=48, mat=None, smooth=True, radial=None):
    """Surface of revolution about +Z. profile = [(r, z), ...] bottom → top. radial(theta) scales r."""
    verts, faces = [], []
    n = len(profile)
    for s in range(segs):
        th = 2 * math.pi * s / segs
        k = radial(th) if radial else 1.0
        for r, z in profile:
            verts.append((r * k * math.cos(th), r * k * math.sin(th), z))
    for s in range(segs):
        a, b = s * n, ((s + 1) % segs) * n
        for i in range(n - 1):
            faces.append((a + i, b + i, b + i + 1, a + i + 1))
    return py_mesh(name, verts, faces, col, smooth=smooth, mat=mat)


def box_mesh(name, size, loc, col, mat=None, bevel=0.0, rot_z=0.0):
    sx, sy, sz = (s / 2.0 for s in size)
    v = [(-sx, -sy, -sz), (sx, -sy, -sz), (sx, sy, -sz), (-sx, sy, -sz),
         (-sx, -sy, sz), (sx, -sy, sz), (sx, sy, sz), (-sx, sy, sz)]
    f = [(0, 3, 2, 1), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)]
    ob = py_mesh(name, v, f, col, smooth=False, mat=mat)
    ob.location = loc
    ob.rotation_euler = (0, 0, rot_z)
    if bevel > 0:
        m = ob.modifiers.new("Bevel", "BEVEL")
        m.width = bevel
        m.segments = 2
    return ob


def cylinder(name, r, length, col, mat=None, segs=24, axis="X", cap_mat_index=None):
    verts, faces = [], []
    for s in range(segs):
        th = 2 * math.pi * s / segs
        a, b = r * math.cos(th), r * math.sin(th)
        verts += [(-length / 2, a, b), (length / 2, a, b)]
    for s in range(segs):
        i0, i1 = 2 * s, 2 * ((s + 1) % segs)
        faces.append((i0, i1, i1 + 1, i0 + 1))
    c0, c1 = len(verts), len(verts) + 1
    verts += [(-length / 2, 0, 0), (length / 2, 0, 0)]
    caps = []
    for s in range(segs):
        i0, i1 = 2 * s, 2 * ((s + 1) % segs)
        caps.append((c0, i1, i0))
        caps.append((c1, i0 + 1, i1 + 1))
    ob = py_mesh(name, verts, faces + caps, col, smooth=True, mat=mat)
    if cap_mat_index is not None:
        idx = np.zeros(len(faces) + len(caps), dtype=np.int32)
        idx[len(faces):] = cap_mat_index
        ob.data.polygons.foreach_set("material_index", idx)
    if axis == "Z":
        ob.rotation_euler = (0, math.pi / 2, 0)
    elif axis == "Y":
        ob.rotation_euler = (0, 0, math.pi / 2)
    return ob


def hide_source(ob):
    ob.hide_render = True
    ob.hide_viewport = True


# ================================================================================================
# 程序化噪声（numpy，向量化 + 标量快速路径，二者数值完全一致）
# ================================================================================================
def _hash_np(ix, iy, seed):
    h = (ix.astype(np.int64) * 374761393 + iy.astype(np.int64) * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return h.astype(np.float64) / 4294967295.0


def _hash_py(ix, iy, seed):
    h = (ix * 374761393 + iy * 668265263 + seed * 1442695041) & 0xFFFFFFFF
    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
    h = h ^ (h >> 16)
    return h / 4294967295.0


def value_noise_np(x, y, seed):
    ix, iy = np.floor(x), np.floor(y)
    fx, fy = x - ix, y - iy
    ix, iy = ix.astype(np.int64), iy.astype(np.int64)
    ux, uy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = _hash_np(ix, iy, seed)
    b = _hash_np(ix + 1, iy, seed)
    c = _hash_np(ix, iy + 1, seed)
    d = _hash_np(ix + 1, iy + 1, seed)
    return 2.0 * (a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy) - 1.0


def value_noise_py(x, y, seed):
    ix, iy = math.floor(x), math.floor(y)
    fx, fy = x - ix, y - iy
    ux, uy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a = _hash_py(ix, iy, seed)
    b = _hash_py(ix + 1, iy, seed)
    c = _hash_py(ix, iy + 1, seed)
    d = _hash_py(ix + 1, iy + 1, seed)
    return 2.0 * (a + (b - a) * ux + (c - a) * uy + (a - b - c + d) * ux * uy) - 1.0


# ================================================================================================
# 微地形
# ================================================================================================
class Terrain:
    """terrain_z(x, y) = raw(x, y) · flat(x, y) − dips(x, y).  Flat mask is 0 on keep-flat shapes, 1 beyond a
    0.3 m soft edge; it is sampled on a 5 cm grid and bilinearly interpolated (numpy and scalar paths agree)."""

    DETAIL_AMP, SLOPE_AMP = 0.025, 0.06
    DETAIL_WL, SLOPE_WL = 0.42, 3.6

    def __init__(self, seed, bounds, soft=0.3, cell=0.05):
        self.seed = int(seed)
        self.x0, self.x1, self.y0, self.y1 = bounds
        self.soft, self.cell = soft, cell
        self.nx = int(math.ceil((self.x1 - self.x0) / cell)) + 1
        self.ny = int(math.ceil((self.y1 - self.y0) / cell)) + 1
        self.dist = np.full((self.ny, self.nx), 1e3, dtype=np.float64)
        self.mask = np.ones((self.ny, self.nx), dtype=np.float64)
        self.puddles = []
        gx = self.x0 + np.arange(self.nx) * cell
        gy = self.y0 + np.arange(self.ny) * cell
        self.GX, self.GY = np.meshgrid(gx, gy)

    # ---- keep-flat shapes ----------------------------------------------------------------------
    def flat_rect(self, cx, cy, yaw, hx0, hx1, hy):
        """Rectangle in a rotated frame: local x in [hx0, hx1], |local y| <= hy."""
        c, s = math.cos(yaw), math.sin(yaw)
        dx, dy = self.GX - cx, self.GY - cy
        qx, qy = dx * c + dy * s, -dx * s + dy * c
        ex = np.maximum(np.maximum(hx0 - qx, 0.0), qx - hx1)
        ey = np.maximum(np.abs(qy) - hy, 0.0)
        np.minimum(self.dist, np.hypot(ex, ey), out=self.dist)

    def flat_disc(self, cx, cy, r):
        d = np.maximum(np.hypot(self.GX - cx, self.GY - cy) - r, 0.0)
        np.minimum(self.dist, d, out=self.dist)

    def flat_segment(self, x0, y0, x1, y1, hw):
        px, py = self.GX - x0, self.GY - y0
        vx, vy = x1 - x0, y1 - y0
        L2 = max(vx * vx + vy * vy, 1e-12)
        t = np.clip((px * vx + py * vy) / L2, 0.0, 1.0)
        d = np.maximum(np.hypot(px - t * vx, py - t * vy) - hw, 0.0)
        np.minimum(self.dist, d, out=self.dist)

    def add_puddle(self, cx, cy, rx, ry, yaw=0.0, depth=0.02):
        self.puddles.append((cx, cy, rx, ry, yaw, depth))
        self.flat_disc(cx, cy, max(rx, ry) + 0.06)

    def finalize(self):
        self.mask = smoothstep(0.0, self.soft, self.dist)

    # ---- evaluation ----------------------------------------------------------------------------
    def raw_np(self, X, Y):
        f = 1.0 / self.DETAIL_WL
        d = (value_noise_np(X * f, Y * f, self.seed) * 0.57 + value_noise_np(X * f * 2.03, Y * f * 2.03, self.seed + 1)
             * 0.29 + value_noise_np(X * f * 4.11, Y * f * 4.11, self.seed + 2) * 0.14)
        g = 1.0 / self.SLOPE_WL
        s = value_noise_np(X * g + 7.3, Y * g - 2.1, self.seed + 3)
        return self.DETAIL_AMP * d + self.SLOPE_AMP * s

    def raw_py(self, x, y):
        f = 1.0 / self.DETAIL_WL
        d = (value_noise_py(x * f, y * f, self.seed) * 0.57 + value_noise_py(x * f * 2.03, y * f * 2.03, self.seed + 1)
             * 0.29 + value_noise_py(x * f * 4.11, y * f * 4.11, self.seed + 2) * 0.14)
        g = 1.0 / self.SLOPE_WL
        return self.DETAIL_AMP * d + self.SLOPE_AMP * value_noise_py(x * g + 7.3, y * g - 2.1, self.seed + 3)

    def mask_np(self, X, Y):
        fx = np.clip((X - self.x0) / self.cell, 0, self.nx - 1.0001)
        fy = np.clip((Y - self.y0) / self.cell, 0, self.ny - 1.0001)
        ix, iy = np.floor(fx).astype(np.int64), np.floor(fy).astype(np.int64)
        tx, ty = fx - ix, fy - iy
        m = self.mask
        return ((m[iy, ix] * (1 - tx) + m[iy, ix + 1] * tx) * (1 - ty)
                + (m[iy + 1, ix] * (1 - tx) + m[iy + 1, ix + 1] * tx) * ty)

    def mask_py(self, x, y):
        fx = min(max((x - self.x0) / self.cell, 0.0), self.nx - 1.0001)
        fy = min(max((y - self.y0) / self.cell, 0.0), self.ny - 1.0001)
        ix, iy = int(fx), int(fy)
        tx, ty = fx - ix, fy - iy
        m = self.mask
        return ((m[iy, ix] * (1 - tx) + m[iy, ix + 1] * tx) * (1 - ty)
                + (m[iy + 1, ix] * (1 - tx) + m[iy + 1, ix + 1] * tx) * ty)

    def puddle_dip_np(self, X, Y):
        out = np.zeros_like(X, dtype=np.float64)
        for cx, cy, rx, ry, yaw, depth in self.puddles:
            c, s = math.cos(yaw), math.sin(yaw)
            dx, dy = X - cx, Y - cy
            qx, qy = (dx * c + dy * s) / rx, (-dx * s + dy * c) / ry
            e = np.sqrt(qx * qx + qy * qy)
            out += depth * (1.0 - smoothstep(0.55, 1.12, e))
        return out

    def puddle_dip_py(self, x, y):
        out = 0.0
        for cx, cy, rx, ry, yaw, depth in self.puddles:
            c, s = math.cos(yaw), math.sin(yaw)
            dx, dy = x - cx, y - cy
            qx, qy = (dx * c + dy * s) / rx, (-dx * s + dy * c) / ry
            out += depth * (1.0 - sstep(0.55, 1.12, math.sqrt(qx * qx + qy * qy)))
        return out

    def puddle_e_np(self, X, Y):
        """Normalised elliptical distance to the nearest puddle (1 = water edge)."""
        e_min = np.full_like(X, 99.0, dtype=np.float64)
        for cx, cy, rx, ry, yaw, _ in self.puddles:
            c, s = math.cos(yaw), math.sin(yaw)
            dx, dy = X - cx, Y - cy
            qx, qy = (dx * c + dy * s) / rx, (-dx * s + dy * c) / ry
            np.minimum(e_min, np.sqrt(qx * qx + qy * qy), out=e_min)
        return e_min

    def z_np(self, X, Y):
        return self.raw_np(X, Y) * self.mask_np(X, Y) - self.puddle_dip_np(X, Y)

    def z(self, x, y):
        return self.raw_py(x, y) * self.mask_py(x, y) - self.puddle_dip_py(x, y)


# ================================================================================================
# Poly Haven：校验 → 同类检索 → 程序化兜底（结果缓存，离线会话直接复用）
# ================================================================================================
class AssetResolver:
    def __init__(self, cache, offline=False):
        self.cache = cache
        self.offline = offline
        os.makedirs(cache, exist_ok=True)
        self.db_path = os.path.join(cache, "resolved_assets_v2.json")
        try:
            with open(self.db_path, "r", encoding="utf-8") as fh:
                self.db = json.load(fh)
        except (OSError, ValueError):
            self.db = {}
        self._lists = {}

    def _save(self):
        try:
            with open(self.db_path, "w", encoding="utf-8") as fh:
                json.dump(self.db, fh, indent=1, sort_keys=True)
        except OSError:
            pass

    def _get_json(self, url, timeout=25):
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    def _exists(self, asset_id):
        meta = os.path.join(self.cache, f"{asset_id}.files.json")
        if os.path.exists(meta) and os.path.getsize(meta) > 0:
            return True
        if self.offline:
            return False
        try:
            data = self._get_json(PH_FILES + asset_id)
            with open(meta, "w", encoding="utf-8") as fh:
                json.dump(data, fh)
            return True
        except urllib.error.HTTPError as exc:
            return False if exc.code == 404 else None
        except Exception:
            return None

    def _search(self, kind, words):
        if self.offline:
            return None
        if kind not in self._lists:
            try:
                self._lists[kind] = self._get_json(PH_ASSETS + kind, timeout=40)
            except Exception:
                self._lists[kind] = {}
        best, best_score = None, 0
        for aid, info in self._lists[kind].items():
            text = " ".join([aid, info.get("name", "")] + list(info.get("tags", [])) + list(info.get("categories", [])))
            text = text.lower()
            score = sum(1 for w in words if w in text)
            if score > best_score:
                best, best_score = aid, score
        return best

    def resolve(self, key, candidates, kind, words):
        """Return a usable Poly Haven id for this role, or None (→ procedural fallback)."""
        if key in self.db:
            hit = self.db[key]
            if hit is None or self._exists(hit):
                return hit
        for aid in candidates:
            ok = self._exists(aid)
            if ok:
                self.db[key] = aid
                self._save()
                print(f"  [Asset] {key}: {aid}", flush=True)
                return aid
        alt = self._search(kind, words)
        if alt and self._exists(alt):
            self.db[key] = alt
            self._save()
            print(f"  [Asset] {key}: candidates missing -> similar asset {alt}", flush=True)
            return alt
        if not self.offline:
            self.db[key] = None
            self._save()
        print(f"  [Asset] {key}: procedural fallback", flush=True)
        return None


# ================================================================================================
# 材质
# ================================================================================================
def mix_rgb(nt, a, b, fac, loc, blend="MIX"):
    m = node(nt, "ShaderNodeMix", loc, data_type="RGBA", blend_type=blend)
    if isinstance(fac, (int, float)):
        m.inputs["Factor"].default_value = fac
    else:
        nt.links.new(fac, m.inputs["Factor"])
    for sock, val in ((m.inputs[6], a), (m.inputs[7], b)):
        if isinstance(val, tuple):
            sock.default_value = (*val[:3], 1.0)
        else:
            nt.links.new(val, sock)
    return m.outputs[2]


def math_node(nt, op, a, b=None, loc=(0, 0), clamp=False):
    m = node(nt, "ShaderNodeMath", loc, operation=op, use_clamp=clamp)
    for i, v in enumerate((a, b)):
        if v is None:
            continue
        if isinstance(v, (int, float)):
            m.inputs[i].default_value = v
        else:
            nt.links.new(v, m.inputs[i])
    return m.outputs[0]


def principled(name, color, roughness=0.6, metallic=0.0, **inputs):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*color, 1.0)
    b.inputs["Roughness"].default_value = roughness
    b.inputs["Metallic"].default_value = metallic
    for k, v in inputs.items():
        key = k.replace("_", " ")
        if key in b.inputs:
            b.inputs[key].default_value = (*v, 1.0) if isinstance(v, tuple) and len(v) == 3 else v
    return mat


def noise_material(name, c1, c2, scale=12.0, roughness=0.8, bump=0.3, subsurface=0.0, coords="Object",
                   sheen=0.0, translucent=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = roughness
    tc = node(nt, "ShaderNodeTexCoord", (-900, 0))
    nz = node(nt, "ShaderNodeTexNoise", (-650, 0))
    nz.inputs["Scale"].default_value = scale
    nz.inputs["Detail"].default_value = 6.0
    nt.links.new(tc.outputs[coords], nz.inputs["Vector"])
    col = mix_rgb(nt, c1, c2, nz.outputs["Fac"], (-350, 100))
    nt.links.new(col, b.inputs["Base Color"])
    if bump > 0:
        bp = node(nt, "ShaderNodeBump", (-300, -250))
        bp.inputs["Strength"].default_value = bump
        bp.inputs["Distance"].default_value = 0.003
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    if subsurface > 0:
        b.inputs["Subsurface Weight"].default_value = subsurface
        b.inputs["Subsurface Scale"].default_value = 0.02
        nt.links.new(col, b.inputs["Base Color"])
    if sheen > 0 and "Sheen Weight" in b.inputs:
        b.inputs["Sheen Weight"].default_value = sheen
    if translucent > 0:
        out = nt.nodes["Material Output"]
        tr = node(nt, "ShaderNodeBsdfTranslucent", (0, -350))
        nt.links.new(col, tr.inputs["Color"])
        ms = node(nt, "ShaderNodeMixShader", (300, 0))
        ms.inputs["Fac"].default_value = translucent
        nt.links.new(b.outputs["BSDF"], ms.inputs[1])
        nt.links.new(tr.outputs["BSDF"], ms.inputs[2])
        nt.links.new(ms.outputs[0], out.inputs["Surface"])
    return mat


def ground_material_v2(scn, grass_tex, mud_tex=None, moss_tex=None):
    """Definitive leafy_grass ground + per-vertex wet (R) / moss (G) / wheel-track wear (B) from 'v2_mask'."""
    mat = scn.ground_material(grass_tex)
    mat.name = "Ground_LeafyGrass_v2"
    nt = mat.node_tree
    bsdf = nt.nodes["Principled BSDF"]
    base_link = bsdf.inputs["Base Color"].links[0]
    base = base_link.from_socket
    rough_link = bsdf.inputs["Roughness"].links[0]
    rough = rough_link.from_socket
    nt.links.remove(base_link)
    nt.links.remove(rough_link)
    at = node(nt, "ShaderNodeAttribute", (-200, 900), attribute_name="v2_mask", attribute_type="GEOMETRY")
    sep = node(nt, "ShaderNodeSeparateColor", (0, 900))
    nt.links.new(at.outputs["Color"], sep.inputs["Color"])
    wet, moss, wear = sep.outputs[0], sep.outputs[1], sep.outputs[2]
    tc = node(nt, "ShaderNodeTexCoord", (-900, 1100))
    # moss: PBR set when resolved, else high-frequency noise green / brown
    if moss_tex:
        mm = scn.pbr_world_box_material("_moss_tmp", moss_tex, scale=0.6)
        img = next(n for n in mm.node_tree.nodes if n.type == "TEX_IMAGE")
        mimg = node(nt, "ShaderNodeTexImage", (-450, 1150))
        mimg.image = img.image
        mp = node(nt, "ShaderNodeMapping", (-650, 1150))
        mp.inputs["Scale"].default_value = (1 / 0.6,) * 3
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        nt.links.new(mp.outputs["Vector"], mimg.inputs["Vector"])
        moss_col = mimg.outputs["Color"]
        bpy.data.materials.remove(mm)
    else:
        nz = node(nt, "ShaderNodeTexNoise", (-450, 1150))
        nz.inputs["Scale"].default_value = 85.0
        nz.inputs["Detail"].default_value = 8.0
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        moss_col = mix_rgb(nt, (0.045, 0.085, 0.012), (0.11, 0.13, 0.03), nz.outputs["Fac"], (-250, 1150))
    c = mix_rgb(nt, base, moss_col, math_node(nt, "MULTIPLY", moss, 0.9, (150, 1000)), (300, 800))
    # wheel-track wear: slightly drier / browner
    c = mix_rgb(nt, c, (0.20, 0.13, 0.06), math_node(nt, "MULTIPLY", wear, 0.35, (150, 700)), (450, 700))
    # wet transition: albedo x0.6 (x0.35 under water), roughness 0.85 -> 0.25
    if mud_tex:
        mm = scn.pbr_world_box_material("_mud_tmp", mud_tex, scale=0.9)
        img = next(n for n in mm.node_tree.nodes if n.type == "TEX_IMAGE")
        mimg = node(nt, "ShaderNodeTexImage", (-450, 600))
        mimg.image = img.image
        mp2 = node(nt, "ShaderNodeMapping", (-650, 600))
        mp2.inputs["Scale"].default_value = (1 / 0.9,) * 3
        nt.links.new(tc.outputs["Object"], mp2.inputs["Vector"])
        nt.links.new(mp2.outputs["Vector"], mimg.inputs["Vector"])
        c = mix_rgb(nt, c, mimg.outputs["Color"], math_node(nt, "MULTIPLY", wet, 0.7, (150, 500)), (600, 600))
        bpy.data.materials.remove(mm)
    dark = math_node(nt, "MULTIPLY_ADD", wet, -0.5, (650, 450))
    dark.node.inputs[2].default_value = 1.0
    c = mix_rgb(nt, c, dark, 1.0, (800, 500), blend="MULTIPLY")
    nt.links.new(c, bsdf.inputs["Base Color"])
    r1 = math_node(nt, "MULTIPLY", rough, 1.0, (300, -100))
    rr = node(nt, "ShaderNodeMix", (600, -150), data_type="FLOAT")
    nt.links.new(wet, rr.inputs["Factor"])
    nt.links.new(r1, rr.inputs[2])
    rr.inputs[3].default_value = 0.25
    rm = node(nt, "ShaderNodeMix", (800, -150), data_type="FLOAT")
    nt.links.new(moss, rm.inputs["Factor"])
    nt.links.new(rr.outputs[0], rm.inputs[2])
    rm.inputs[3].default_value = 0.92
    nt.links.new(rm.outputs[0], bsdf.inputs["Roughness"])
    return mat


def water_material(name, ripple=False):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.82, 0.86, 0.84, 1.0)
    b.inputs["Roughness"].default_value = 0.01
    b.inputs["IOR"].default_value = 1.333
    b.inputs["Transmission Weight"].default_value = 1.0
    handles = {}
    tc = node(nt, "ShaderNodeTexCoord", (-1500, 0))
    nz = node(nt, "ShaderNodeTexNoise", (-900, -300))
    nz.inputs["Scale"].default_value = 9.0
    nz.inputs["Detail"].default_value = 3.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    height = math_node(nt, "MULTIPLY", nz.outputs["Fac"], 0.08, (-650, -300))
    if ripple:
        # ring packet: h = sin(2π(d − c·age)/λ) · exp(−age/τ) · exp(−((d − c·age)/w)²) · [age > 0]
        age = node(nt, "ShaderNodeValue", (-1500, 300), label="RippleAge", name="RippleAge")
        age.outputs[0].default_value = -1.0
        cxy = node(nt, "ShaderNodeCombineXYZ", (-1500, 150), name="RippleCenter")
        sub = node(nt, "ShaderNodeVectorMath", (-1300, 100), operation="SUBTRACT")
        nt.links.new(tc.outputs["Object"], sub.inputs[0])
        nt.links.new(cxy.outputs[0], sub.inputs[1])
        mulz = node(nt, "ShaderNodeVectorMath", (-1150, 100), operation="MULTIPLY")
        mulz.inputs[1].default_value = (1.0, 1.0, 0.0)
        nt.links.new(sub.outputs[0], mulz.inputs[0])
        ln = node(nt, "ShaderNodeVectorMath", (-1000, 100), operation="LENGTH")
        nt.links.new(mulz.outputs[0], ln.inputs[0])
        front = math_node(nt, "MULTIPLY", age.outputs[0], 0.24, (-1000, 300))
        rel = math_node(nt, "SUBTRACT", ln.outputs["Value"], front, (-850, 200))
        ph = math_node(nt, "MULTIPLY", rel, 2 * math.pi / 0.028, (-700, 250))
        wave = math_node(nt, "SINE", ph, None, (-550, 250))
        gw = math_node(nt, "DIVIDE", rel, 0.05, (-700, 100))
        g2 = math_node(nt, "POWER", gw, 2.0, (-550, 100))
        g3 = math_node(nt, "MULTIPLY", g2, -1.0, (-400, 100))
        env = math_node(nt, "EXPONENT", g3, None, (-250, 100))
        dec0 = math_node(nt, "DIVIDE", age.outputs[0], -1.1, (-700, 450))
        dec = math_node(nt, "EXPONENT", dec0, None, (-550, 450))
        on = math_node(nt, "GREATER_THAN", age.outputs[0], 0.0, (-550, 550))
        r1 = math_node(nt, "MULTIPLY", wave, env, (-100, 250))
        r2 = math_node(nt, "MULTIPLY", r1, dec, (50, 250))
        r3 = math_node(nt, "MULTIPLY", r2, on, (200, 250))
        height = math_node(nt, "ADD", height, r3, (350, 0))
        handles = dict(age=age, center=cxy)
    bp = node(nt, "ShaderNodeBump", (500, -200))
    bp.inputs["Strength"].default_value = 0.35
    bp.inputs["Distance"].default_value = 0.0015
    nt.links.new(height, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return mat, handles


def brick_material(scn, resolver, tex_res, cache):
    aid = resolver.resolve("red_brick", ["red_brick_03", "red_bricks_04", "red_brick_wall"], "textures",
                           ["brick", "red"])
    if aid:
        try:
            tex = scn.ph_texture(aid, tex_res, cache)
            return scn.pbr_world_box_material("Planter_Brick", tex, scale=1.0, box=True)
        except Exception as exc:
            print(f"  [Asset] brick texture failed ({exc}) -> procedural", flush=True)
    mat = bpy.data.materials.new("Planter_Brick")
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.82
    tc = node(nt, "ShaderNodeTexCoord", (-1200, 0))
    at = node(nt, "ShaderNodeAttribute", (-1200, 300), attribute_name="brick_uv", attribute_type="GEOMETRY")
    br = node(nt, "ShaderNodeTexBrick", (-700, 0))
    br.inputs["Scale"].default_value = 1.0
    br.inputs["Brick Width"].default_value = 0.215
    br.inputs["Row Height"].default_value = 0.068
    br.inputs["Mortar Size"].default_value = 0.009
    br.inputs["Mortar Smooth"].default_value = 0.15
    nt.links.new(at.outputs["Vector"], br.inputs["Vector"])
    nz = node(nt, "ShaderNodeTexNoise", (-1000, -300))
    nz.inputs["Scale"].default_value = 30.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    c1 = mix_rgb(nt, (0.30, 0.07, 0.04), (0.40, 0.13, 0.07), nz.outputs["Fac"], (-900, 200))
    br_c1 = br.inputs["Color1"]
    nt.links.new(c1, br_c1)
    br.inputs["Color2"].default_value = (0.22, 0.055, 0.035, 1.0)
    br.inputs["Mortar"].default_value = (0.36, 0.33, 0.29, 1.0)
    nt.links.new(br.outputs["Color"], b.inputs["Base Color"])
    bp = node(nt, "ShaderNodeBump", (-300, -250))
    bp.inputs["Strength"].default_value = 0.5
    bp.inputs["Distance"].default_value = 0.004
    inv = math_node(nt, "SUBTRACT", 1.0, br.outputs["Fac"], (-450, -250))
    nt.links.new(inv, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return mat


def bark_material(scn, resolver, tex_res, cache):
    aid = resolver.resolve("bark", ["bark_brown_02", "bark_brown_01", "pine_bark"], "textures", ["bark", "wood"])
    if aid:
        try:
            tex = scn.ph_texture(aid, tex_res, cache)
            bark = scn.pbr_world_box_material("Log_Bark", tex, scale=0.5, box=True)
        except Exception:
            bark = None
    else:
        bark = None
    if bark is None:
        bark = bpy.data.materials.new("Log_Bark")
        bark.use_nodes = True
        nt = bark.node_tree
        b = nt.nodes["Principled BSDF"]
        b.inputs["Roughness"].default_value = 0.9
        tc = node(nt, "ShaderNodeTexCoord", (-1000, 0))
        mp = node(nt, "ShaderNodeMapping", (-800, 0))
        mp.inputs["Scale"].default_value = (1.0, 6.0, 6.0)
        nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
        wv = node(nt, "ShaderNodeTexWave", (-550, 150), wave_type="BANDS", bands_direction="X")
        wv.inputs["Scale"].default_value = 5.0
        wv.inputs["Distortion"].default_value = 9.0
        wv.inputs["Detail"].default_value = 6.0
        nt.links.new(mp.outputs["Vector"], wv.inputs["Vector"])
        vo = node(nt, "ShaderNodeTexVoronoi", (-550, -150), feature="DISTANCE_TO_EDGE")
        vo.inputs["Scale"].default_value = 14.0
        nt.links.new(mp.outputs["Vector"], vo.inputs["Vector"])
        h = math_node(nt, "MULTIPLY", wv.outputs["Fac"], vo.outputs["Distance"], (-300, 0))
        col = mix_rgb(nt, (0.035, 0.022, 0.014), (0.16, 0.11, 0.07), h, (-100, 150))
        nt.links.new(col, b.inputs["Base Color"])
        bp = node(nt, "ShaderNodeBump", (-100, -200))
        bp.inputs["Strength"].default_value = 0.8
        bp.inputs["Distance"].default_value = 0.006
        nt.links.new(h, bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    rings = bpy.data.materials.new("Log_EndRings")
    rings.use_nodes = True
    nt = rings.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.75
    tc = node(nt, "ShaderNodeTexCoord", (-900, 0))
    mp = node(nt, "ShaderNodeMapping", (-700, 0))
    mp.inputs["Rotation"].default_value = (0.0, math.pi / 2, 0.0)
    nt.links.new(tc.outputs["Object"], mp.inputs["Vector"])
    wv = node(nt, "ShaderNodeTexWave", (-500, 0), wave_type="RINGS", rings_direction="Z")
    wv.inputs["Scale"].default_value = 22.0
    wv.inputs["Distortion"].default_value = 2.0
    wv.inputs["Detail"].default_value = 3.0
    nt.links.new(mp.outputs["Vector"], wv.inputs["Vector"])
    col = mix_rgb(nt, (0.42, 0.28, 0.15), (0.26, 0.15, 0.07), wv.outputs["Fac"], (-250, 0))
    nt.links.new(col, b.inputs["Base Color"])
    return bark, rings


def straw_material():
    mat = bpy.data.materials.new("Hat_Straw")
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.7
    if "Sheen Weight" in b.inputs:
        b.inputs["Sheen Weight"].default_value = 0.3
    tc = node(nt, "ShaderNodeTexCoord", (-1000, 0))
    w1 = node(nt, "ShaderNodeTexWave", (-700, 150), wave_type="BANDS", bands_direction="X")
    w1.inputs["Scale"].default_value = 90.0
    w2 = node(nt, "ShaderNodeTexWave", (-700, -150), wave_type="BANDS", bands_direction="Y")
    w2.inputs["Scale"].default_value = 90.0
    for w in (w1, w2):
        w.inputs["Distortion"].default_value = 0.6
        nt.links.new(tc.outputs["Object"], w.inputs["Vector"])
    weave = math_node(nt, "MULTIPLY", w1.outputs["Fac"], w2.outputs["Fac"], (-450, 0))
    col = mix_rgb(nt, (0.34, 0.24, 0.10), (0.62, 0.48, 0.24), weave, (-250, 0))
    nt.links.new(col, b.inputs["Base Color"])
    bp = node(nt, "ShaderNodeBump", (-250, -250))
    bp.inputs["Strength"].default_value = 0.6
    bp.inputs["Distance"].default_value = 0.0015
    nt.links.new(weave, bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return mat


def galvanized_material():
    mat = bpy.data.materials.new("Can_Galvanized")
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Metallic"].default_value = 1.0
    tc = node(nt, "ShaderNodeTexCoord", (-1000, 0))
    vo = node(nt, "ShaderNodeTexVoronoi", (-700, 150))
    vo.inputs["Scale"].default_value = 160.0      # spangle crystals of hot-dip zinc
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    col = mix_rgb(nt, (0.52, 0.54, 0.55), (0.68, 0.70, 0.71), vo.outputs["Distance"], (-400, 150))
    nt.links.new(col, b.inputs["Base Color"])
    r = math_node(nt, "MULTIPLY_ADD", vo.outputs["Distance"], 0.18, (-400, -50))
    r.node.inputs[2].default_value = 0.28
    nt.links.new(r, b.inputs["Roughness"])
    nz = node(nt, "ShaderNodeTexNoise", (-700, -250))
    nz.inputs["Scale"].default_value = 3.0           # very light dents
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    bp = node(nt, "ShaderNodeBump", (-300, -300))
    bp.inputs["Strength"].default_value = 0.15
    bp.inputs["Distance"].default_value = 0.01
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    return mat


# ---- leaves ------------------------------------------------------------------------------------
def add_edge_attr(ob):
    """Per-vertex radial fraction (0 at the leaf centre, 1 on the outline) for edge browning."""
    me = ob.data
    co = np.empty(len(me.vertices) * 3, dtype=np.float32)
    me.vertices.foreach_get("co", co)
    co = co.reshape(-1, 3)
    r = np.hypot(co[:, 0], co[:, 1])
    rmax = max(float(r.max()), 1e-6)
    set_point_attr(me, "leaf_edge", np.clip(r / rmax, 0, 1))


def leaf_material_v2(holes=False):
    """v1 Leaf_Autumn upgraded: translucency 0.40 modulated by veins, scorched edge, spots (+ optional holes)."""
    mat = bpy.data.materials.new("Leaf_Autumn_v2")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial", (1500, 0))
    bsdf = node(nt, "ShaderNodeBsdfPrincipled", (800, 200))
    bsdf.inputs["Roughness"].default_value = 0.52
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.15
    trans = node(nt, "ShaderNodeBsdfTranslucent", (800, -250))
    oi = node(nt, "ShaderNodeObjectInfo", (-1300, 300))
    ramp = node(nt, "ShaderNodeValToRGB", (-1050, 300))
    els = ramp.color_ramp.elements
    els[0].position, els[0].color = 0.0, (0.55, 0.30, 0.02, 1.0)
    els[1].position, els[1].color = 1.0, (0.16, 0.07, 0.025, 1.0)
    for p, c in ((0.28, (0.62, 0.17, 0.012)), (0.52, (0.42, 0.045, 0.015)), (0.74, (0.30, 0.14, 0.03))):
        e = els.new(p)
        e.color = (*c, 1.0)
    nt.links.new(oi.outputs["Random"], ramp.inputs["Fac"])
    # midrib (UV, as v1) + secondary vein network (Voronoi edges in UV space)
    uv = node(nt, "ShaderNodeUVMap", (-1300, -150))
    sep = node(nt, "ShaderNodeSeparateXYZ", (-1100, -150))
    nt.links.new(uv.outputs["UV"], sep.inputs["Vector"])
    rib = math_node(nt, "ABSOLUTE", math_node(nt, "SUBTRACT", sep.outputs["Y"], 0.5, (-950, -150)), None, (-800, -150))
    rib_m = node(nt, "ShaderNodeMapRange", (-650, -150))
    rib_m.inputs["From Min"].default_value = 0.0
    rib_m.inputs["From Max"].default_value = 0.035
    rib_m.inputs["To Min"].default_value = 1.0
    rib_m.inputs["To Max"].default_value = 0.0
    nt.links.new(rib, rib_m.inputs["Value"])
    vo = node(nt, "ShaderNodeTexVoronoi", (-1000, -450), feature="DISTANCE_TO_EDGE")
    vo.inputs["Scale"].default_value = 9.0
    nt.links.new(uv.outputs["UV"], vo.inputs["Vector"])
    vn = node(nt, "ShaderNodeMapRange", (-800, -450))
    vn.inputs["From Min"].default_value = 0.0
    vn.inputs["From Max"].default_value = 0.035
    vn.inputs["To Min"].default_value = 0.7
    vn.inputs["To Max"].default_value = 0.0
    nt.links.new(vo.outputs["Distance"], vn.inputs["Value"])
    veins = math_node(nt, "MAXIMUM", rib_m.outputs["Result"], vn.outputs["Result"], (-500, -300), clamp=True)
    # scorched edge + spots
    ed = node(nt, "ShaderNodeAttribute", (-1300, 650), attribute_name="leaf_edge", attribute_type="GEOMETRY")
    edm = node(nt, "ShaderNodeMapRange", (-1100, 650))
    edm.inputs["From Min"].default_value = 0.72
    edm.inputs["From Max"].default_value = 1.0
    nt.links.new(ed.outputs["Fac"], edm.inputs["Value"])
    col = mix_rgb(nt, ramp.outputs["Color"], (0.10, 0.045, 0.015), math_node(nt, "MULTIPLY", edm.outputs["Result"],
                  0.75, (-900, 600)), (-650, 450))
    sp = node(nt, "ShaderNodeTexVoronoi", (-1000, 900))
    sp.inputs["Scale"].default_value = 14.0
    nt.links.new(uv.outputs["UV"], sp.inputs["Vector"])
    spm = node(nt, "ShaderNodeMapRange", (-800, 900))
    spm.inputs["From Min"].default_value = 0.06
    spm.inputs["From Max"].default_value = 0.035
    nt.links.new(sp.outputs["Distance"], spm.inputs["Value"])
    spot_mask = math_node(nt, "MULTIPLY", spm.outputs["Result"],
                          math_node(nt, "GREATER_THAN", oi.outputs["Random"], 0.45, (-800, 1050)), (-600, 900))
    col = mix_rgb(nt, col, (0.07, 0.035, 0.012), spot_mask, (-400, 600))
    front = mix_rgb(nt, col, (0.66, 0.44, 0.12), math_node(nt, "MULTIPLY", veins, 0.25, (-300, 300)), (-150, 400))
    nt.links.new(front, bsdf.inputs["Base Color"])
    # transmission: veins block light (darker), lamina glows
    tcol = mix_rgb(nt, col, (0.0, 0.0, 0.0), math_node(nt, "MULTIPLY", veins, 0.6, (-300, -100)), (-100, -100))
    nt.links.new(tcol, trans.inputs["Color"])
    mixs = node(nt, "ShaderNodeMixShader", (1100, 0))
    mixs.inputs["Fac"].default_value = 0.40
    nt.links.new(bsdf.outputs["BSDF"], mixs.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mixs.inputs[2])
    last = mixs.outputs["Shader"]
    if holes:
        hv = node(nt, "ShaderNodeTexVoronoi", (600, -600))
        hv.inputs["Scale"].default_value = 11.0
        nt.links.new(uv.outputs["UV"], hv.inputs["Vector"])
        hole = math_node(nt, "LESS_THAN", hv.outputs["Distance"], 0.045, (800, -600))
        hole = math_node(nt, "MULTIPLY", hole, math_node(nt, "GREATER_THAN", oi.outputs["Random"], 0.8, (800, -750)),
                         (1000, -650))
        tr = node(nt, "ShaderNodeBsdfTransparent", (1100, -400))
        mh = node(nt, "ShaderNodeMixShader", (1300, -100))
        nt.links.new(hole, mh.inputs["Fac"])
        nt.links.new(last, mh.inputs[1])
        nt.links.new(tr.outputs["BSDF"], mh.inputs[2])
        last = mh.outputs["Shader"]
    nt.links.new(last, out.inputs["Surface"])
    return mat


def hero_leaf(col, scale=1.4):
    """Hero maple leaf: 5 pointed lobes, 3 interior rings (smooth curl), petiole; ~0.12 m long."""
    L = 0.085 * scale
    n_out, rings = 180, 4
    lobe_ang = [0.0, math.radians(52), math.radians(-52), math.radians(112), math.radians(-112)]
    lobe_len = [1.0, 0.86, 0.86, 0.55, 0.55]

    def outline(t):
        r = 0.18
        for a, ln in zip(lobe_ang, lobe_len):
            d = math.atan2(math.sin(t - a), math.cos(t - a))
            r = max(r, ln * math.exp(-(d / 0.33) ** 2))
        r *= 1.0 + 0.04 * math.sin(36 * t) * (r > 0.4)
        return r
    verts, uvs = [(0.0, 0.0, 0.0)], [(0.5, 0.5)]
    for k in range(1, rings + 1):
        f = k / rings
        for i in range(n_out):
            t = 2 * math.pi * i / n_out + math.pi / 2           # tip along +Y in the outline
            r = outline(t - math.pi / 2) * f * L * 0.55
            x, y = math.cos(t) * r, math.sin(t) * r
            z = 0.06 * (x * x + y * y) / L - 0.015 * f * f * math.cos(2 * (t - math.pi / 2)) * L
            verts.append((y, -x, z))                            # rotate so the tip points to +X
            uvs.append((y / L + 0.5, -x / L + 0.5))
    faces = []
    for i in range(n_out):
        faces.append((0, 1 + i, 1 + (i + 1) % n_out))
    for k in range(rings - 1):
        a0, a1 = 1 + k * n_out, 1 + (k + 1) * n_out
        for i in range(n_out):
            j = (i + 1) % n_out
            faces.append((a0 + i, a1 + i, a1 + j, a0 + j))
    sv = len(verts)
    verts += [(-0.02 * L, -0.0015, 0.0), (-0.02 * L, 0.0015, 0.0), (-0.42 * L, 0.0015, 0.004),
              (-0.42 * L, -0.0015, 0.004)]
    uvs += [(0.48, 0.5)] * 4
    faces.append((sv, sv + 1, sv + 2, sv + 3))
    ob = py_mesh("HeroLeaf", verts, faces, col, smooth=True, uvs=uvs)
    add_edge_attr(ob)
    return ob


def hero_leaf_material():
    """Hero maple: +15 % saturation, primary veins from the petiole, secondary Voronoi veins, light sheen."""
    mat = bpy.data.materials.new("Leaf_Hero_Maple")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial", (1600, 0))
    bsdf = node(nt, "ShaderNodeBsdfPrincipled", (1000, 200))
    bsdf.inputs["Roughness"].default_value = 0.45
    if "Sheen Weight" in bsdf.inputs:
        bsdf.inputs["Sheen Weight"].default_value = 0.28
    trans = node(nt, "ShaderNodeBsdfTranslucent", (1000, -250))
    tc = node(nt, "ShaderNodeTexCoord", (-1600, 0))
    sep = node(nt, "ShaderNodeSeparateXYZ", (-1400, 0))
    nt.links.new(tc.outputs["Object"], sep.inputs["Vector"])
    x, y = sep.outputs["X"], sep.outputs["Y"]
    r = node(nt, "ShaderNodeVectorMath", (-1400, -200), operation="LENGTH")
    nt.links.new(tc.outputs["Object"], r.inputs[0])
    theta = math_node(nt, "ARCTAN2", y, x, (-1200, 100))
    veins = None
    for k, a in enumerate([0.0, 0.907, -0.907, 1.955, -1.955]):
        d = math_node(nt, "SUBTRACT", theta, a, (-1000, 300 - 120 * k))
        sd = math_node(nt, "SINE", d, None, (-850, 300 - 120 * k))
        cd = math_node(nt, "COSINE", d, None, (-850, 240 - 120 * k))
        perp = math_node(nt, "ABSOLUTE", math_node(nt, "MULTIPLY", sd, r.outputs["Value"], (-700, 300 - 120 * k)),
                         None, (-550, 300 - 120 * k))
        line = math_node(nt, "LESS_THAN", perp, 0.0011 - 0.0002 * min(k, 2), (-400, 300 - 120 * k))
        line = math_node(nt, "MULTIPLY", line, math_node(nt, "GREATER_THAN", cd, 0.0, (-550, 220 - 120 * k)),
                         (-250, 300 - 120 * k))
        veins = line if veins is None else math_node(nt, "MAXIMUM", veins, line, (-100, 300 - 120 * k))
    vo = node(nt, "ShaderNodeTexVoronoi", (-800, -500), feature="DISTANCE_TO_EDGE")
    vo.inputs["Scale"].default_value = 140.0
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    sec = math_node(nt, "LESS_THAN", vo.outputs["Distance"], 0.03, (-600, -500))
    veins2 = math_node(nt, "MAXIMUM", veins, math_node(nt, "MULTIPLY", sec, 0.55, (-450, -500)), (0, -200))
    ed = node(nt, "ShaderNodeAttribute", (-800, 800), attribute_name="leaf_edge", attribute_type="GEOMETRY")
    edm = node(nt, "ShaderNodeMapRange", (-600, 800))
    edm.inputs["From Min"].default_value = 0.55
    edm.inputs["From Max"].default_value = 1.0
    nt.links.new(ed.outputs["Fac"], edm.inputs["Value"])
    base = mix_rgb(nt, (0.62, 0.035, 0.008), (0.78, 0.20, 0.01), edm.outputs["Result"], (-300, 700))
    base = mix_rgb(nt, base, (0.80, 0.42, 0.03), math_node(nt, "MULTIPLY", veins2, 0.45, (-200, 500)), (0, 600))
    nt.links.new(base, bsdf.inputs["Base Color"])
    tcol = mix_rgb(nt, (0.85, 0.08, 0.01), (0.12, 0.01, 0.0), veins2, (300, -200))
    nt.links.new(tcol, trans.inputs["Color"])
    mixs = node(nt, "ShaderNodeMixShader", (1300, 0))
    mixs.inputs["Fac"].default_value = 0.42
    nt.links.new(bsdf.outputs["BSDF"], mixs.inputs[1])
    nt.links.new(trans.outputs["BSDF"], mixs.inputs[2])
    nt.links.new(mixs.outputs["Shader"], out.inputs["Surface"])
    return mat


# ---- vehicles ----------------------------------------------------------------------------------
def upgrade_vehicle_materials(mats):
    """Body plastic: base roughness 0.35, coat 0.35 / 0.05 with a faint orange-peel coat normal;
    tyres: rubber 0.75 with object-space mud + dust; footboard: faint dust. Body stays clean."""
    for key in ("green_body", "red_body"):
        m = mats.get(key)
        if m is None:
            continue
        nt = m.node_tree
        b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Roughness"].default_value = 0.35
        b.inputs["Coat Weight"].default_value = 0.35
        b.inputs["Coat Roughness"].default_value = 0.05
        tc = node(nt, "ShaderNodeTexCoord", (-900, -400))
        nz = node(nt, "ShaderNodeTexNoise", (-650, -400))
        nz.inputs["Scale"].default_value = 800.0
        nz.inputs["Detail"].default_value = 2.0
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        bp = node(nt, "ShaderNodeBump", (-400, -400))
        bp.inputs["Strength"].default_value = 0.02
        bp.inputs["Distance"].default_value = 0.0005
        nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
        nt.links.new(bp.outputs["Normal"], b.inputs["Coat Normal"])
    tire = mats.get("tire_rubber")
    if tire is not None:
        nt = tire.node_tree
        b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        b.inputs["Roughness"].default_value = 0.75
        tc = node(nt, "ShaderNodeTexCoord", (-1000, 0))
        nz = node(nt, "ShaderNodeTexNoise", (-750, 0))
        nz.inputs["Scale"].default_value = 26.0
        nz.inputs["Detail"].default_value = 10.0
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        mud = node(nt, "ShaderNodeMapRange", (-550, 0))
        mud.inputs["From Min"].default_value = 0.52
        mud.inputs["From Max"].default_value = 0.66
        nt.links.new(nz.outputs["Fac"], mud.inputs["Value"])
        col = mix_rgb(nt, (0.016, 0.017, 0.019), (0.075, 0.050, 0.030), math_node(nt, "MULTIPLY",
                      mud.outputs["Result"], 0.6, (-400, 100)), (-250, 100))
        nt.links.new(col, b.inputs["Base Color"])
        rr = math_node(nt, "MULTIPLY_ADD", mud.outputs["Result"], -0.35, (-250, -100))
        rr.node.inputs[2].default_value = 0.75
        nt.links.new(rr, b.inputs["Roughness"])
    step = mats.get("step_grey")
    if step is not None:
        nt = step.node_tree
        b = next(n for n in nt.nodes if n.type == "BSDF_PRINCIPLED")
        tc = node(nt, "ShaderNodeTexCoord", (-900, 0))
        nz = node(nt, "ShaderNodeTexNoise", (-650, 0))
        nz.inputs["Scale"].default_value = 60.0
        nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
        col = mix_rgb(nt, tuple(b.inputs["Base Color"].default_value)[:3], (0.30, 0.26, 0.21),
                      math_node(nt, "MULTIPLY", nz.outputs["Fac"], 0.25, (-450, 0)), (-250, 0))
        nt.links.new(col, b.inputs["Base Color"])


def tread_leaves(wheels, leaf_objs, col, rng, n=3):
    """2-3 leaf fragments stuck in the front tyre treads (they rotate with the wheels)."""
    out = []
    front = [w for w in wheels if w["name"] in ("FL", "FR")]
    for k in range(n):
        w = front[k % len(front)]
        src = rng.choice(leaf_objs)
        o = bpy.data.objects.new(f"Leaf_Tread_{k}", src.data)
        col.objects.link(o)
        o.parent = w["obj"]
        a = rng.uniform(0, 2 * math.pi)
        r = w["r"] - 0.004
        o.location = (r * math.sin(a), rng.uniform(-0.03, 0.03), r * math.cos(a))
        o.rotation_euler = (rng.uniform(-0.4, 0.4), a + math.pi / 2, rng.uniform(0, 6.28))
        o.scale = (0.45, 0.45, 0.45)
        out.append(o)
    return out


# ================================================================================================
# 草坪 v2（numpy 直写网格 + 近景加密片）
# ================================================================================================
def _grid(x0, y0, nx, ny, step):
    xs = x0 + np.arange(nx + 1) * step
    ys = y0 + np.arange(ny + 1) * step
    X, Y = np.meshgrid(xs, ys)
    return X, Y


def _grid_faces(nx, ny, keep=None):
    j, i = np.meshgrid(np.arange(ny), np.arange(nx), indexing="ij")
    a = (j * (nx + 1) + i).ravel()
    f = np.stack([a, a + 1, a + nx + 2, a + nx + 1], axis=1)
    if keep is not None:
        f = f[keep.ravel()]
    return f


def build_lawn_v2(col, mat, terrain, attr_fn, bounds, step, patches=(), patch_div=2):
    """Main lawn grid (faces inside the near patches removed) + finer patches with seam-matched borders."""
    x0, x1, y0, y1 = bounds
    nx, ny = int(round((x1 - x0) / step)), int(round((y1 - y0) / step))
    X, Y = _grid(x0, y0, nx, ny, step)
    Z = terrain.z_np(X, Y)
    cx = x0 + (np.arange(nx) + 0.5) * step
    cy = y0 + (np.arange(ny) + 0.5) * step
    CX, CY = np.meshgrid(cx, cy)
    keep = np.ones((ny, nx), dtype=bool)
    snapped = []
    for (px0, py0, px1, py1) in patches:
        ix0 = int(math.floor((px0 - x0) / step))
        iy0 = int(math.floor((py0 - y0) / step))
        ix1 = int(math.ceil((px1 - x0) / step))
        iy1 = int(math.ceil((py1 - y0) / step))
        ix0, iy0 = max(ix0, 0), max(iy0, 0)
        ix1, iy1 = min(ix1, nx), min(iy1, ny)
        if ix1 - ix0 < 2 or iy1 - iy0 < 2:
            continue
        keep[iy0:iy1, ix0:ix1] = False
        snapped.append((ix0, iy0, ix1, iy1))
    verts = np.stack([X, Y, Z], axis=-1).reshape(-1, 3)
    faces = _grid_faces(nx, ny, keep)
    lawn = np_mesh("Lawn_v2", verts, faces, col, smooth=False, mat=mat)
    attr_fn(lawn.data, verts[:, 0], verts[:, 1])
    objs = [lawn]
    for k, (ix0, iy0, ix1, iy1) in enumerate(snapped):
        s = step / patch_div
        pnx, pny = (ix1 - ix0) * patch_div, (iy1 - iy0) * patch_div
        px, py = x0 + ix0 * step, y0 + iy0 * step
        PX, PY = _grid(px, py, pnx, pny, s)
        PZ = terrain.z_np(PX, PY)
        # seam: border vertices between coarse nodes take the coarse edge's linear value
        for sl in (np.s_[0, :], np.s_[-1, :]):
            row = PZ[sl]
            row[1::patch_div] = 0.5 * (row[0:-1:patch_div] + row[patch_div::patch_div])
        for sl in (np.s_[:, 0], np.s_[:, -1]):
            colv = PZ[sl]
            colv[1::patch_div] = 0.5 * (colv[0:-1:patch_div] + colv[patch_div::patch_div])
        pv = np.stack([PX, PY, PZ], axis=-1).reshape(-1, 3)
        pf = _grid_faces(pnx, pny)
        p = np_mesh(f"Lawn_v2_Near{k}", pv, pf, col, smooth=False, mat=mat)
        attr_fn(p.data, pv[:, 0], pv[:, 1])
        objs.append(p)
    n_v = sum(len(o.data.vertices) for o in objs)
    print(f"  [Lawn] {len(objs)} meshes, {n_v} vertices (step {step * 100:.2f} cm, near patches "
          f"{step / patch_div * 100:.2f} cm)", flush=True)
    return objs


# ================================================================================================
# 散布（Geometry Nodes）：可选「风吹草动」摇摆（实例级旋转，时钟由 Python 烘焙）
# ================================================================================================
def scatter_v2(target, name, density, instance_col, attr=None, scale=(0.8, 1.2), tilt=0.12, seed=0,
               align=True, sway=None, keep_base=True):
    ng = bpy.data.node_groups.new(name, "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = node(ng, "NodeGroupInput", (-1400, 0))
    go = node(ng, "NodeGroupOutput", (1300, 0))
    dist = node(ng, "GeometryNodeDistributePointsOnFaces", (-900, 0), distribute_method="RANDOM")
    ng.links.new(gi.outputs[0], dist.inputs["Mesh"])
    dist.inputs["Seed"].default_value = seed
    if attr:
        na = node(ng, "GeometryNodeInputNamedAttribute", (-1400, -250), data_type="FLOAT")
        na.inputs["Name"].default_value = attr
        mul = node(ng, "ShaderNodeMath", (-1150, -250), operation="MULTIPLY")
        mul.inputs[1].default_value = density
        ng.links.new(na.outputs["Attribute"], mul.inputs[0])
        ng.links.new(mul.outputs[0], dist.inputs["Density"])
    else:
        dist.inputs["Density"].default_value = density
    rv = node(ng, "FunctionNodeRandomValue", (-900, -300), data_type="FLOAT_VECTOR")
    rv.inputs["Min"].default_value = (-tilt, -tilt, 0.0)
    rv.inputs["Max"].default_value = (tilt, tilt, 2 * math.pi)
    rv.inputs["Seed"].default_value = seed + 1
    e2r = node(ng, "FunctionNodeEulerToRotation", (-650, -300))
    ng.links.new(rv.outputs["Value"], e2r.inputs["Euler"])
    rot = node(ng, "FunctionNodeRotateRotation", (-400, -150), rotation_space="LOCAL")
    if align:
        ng.links.new(dist.outputs["Rotation"], rot.inputs["Rotation"])
    ng.links.new(e2r.outputs["Rotation"], rot.inputs["Rotate By"])
    rs = node(ng, "FunctionNodeRandomValue", (-400, -450), data_type="FLOAT")
    rs.inputs[2].default_value = scale[0]
    rs.inputs[3].default_value = scale[1]
    rs.inputs["Seed"].default_value = seed + 2
    iop = node(ng, "GeometryNodeInstanceOnPoints", (0, 0))
    ng.links.new(dist.outputs["Points"], iop.inputs["Points"])
    ng.links.new(rot.outputs["Rotation"], iop.inputs["Rotation"])
    ng.links.new(rs.outputs[1], iop.inputs["Scale"])
    ci = node(ng, "GeometryNodeCollectionInfo", (-400, 250), transform_space="ORIGINAL")
    ci.inputs["Collection"].default_value = instance_col
    ci.inputs["Separate Children"].default_value = True
    ci.inputs["Reset Children"].default_value = True
    ng.links.new(ci.outputs["Instances"], iop.inputs["Instance"])
    iop.inputs["Pick Instance"].default_value = True
    ri = node(ng, "FunctionNodeRandomValue", (-400, 450), data_type="INT")
    ri.inputs[4].default_value = 0
    ri.inputs[5].default_value = max(0, len(instance_col.objects) - 1)
    ri.inputs["Seed"].default_value = seed + 3
    ng.links.new(ri.outputs[2], iop.inputs["Instance Index"])
    last = iop.outputs["Instances"]
    clock = None
    if sway:
        clock = node(ng, "ShaderNodeValue", (100, -500), name="WindClock", label="WindClock")
        clock.outputs[0].default_value = 0.0
        pos = node(ng, "GeometryNodeInputPosition", (100, -300))
        comb = node(ng, "ShaderNodeCombineXYZ", (300, -500))
        ng.links.new(clock.outputs[0], comb.inputs["Z"])
        sc = node(ng, "ShaderNodeVectorMath", (300, -300), operation="SCALE")
        sc.inputs["Scale"].default_value = 1.7
        ng.links.new(pos.outputs[0], sc.inputs[0])
        add = node(ng, "ShaderNodeVectorMath", (500, -350), operation="ADD")
        ng.links.new(sc.outputs[0], add.inputs[0])
        ng.links.new(comb.outputs[0], add.inputs[1])
        nz = node(ng, "ShaderNodeTexNoise", (700, -350), noise_dimensions="3D")
        nz.inputs["Scale"].default_value = 1.0
        nz.inputs["Detail"].default_value = 1.0
        ng.links.new(add.outputs[0], nz.inputs["Vector"])
        sub = node(ng, "ShaderNodeVectorMath", (900, -350), operation="SUBTRACT")
        sub.inputs[1].default_value = (0.5, 0.5, 0.5)
        ng.links.new(nz.outputs["Color"], sub.inputs[0])
        amp = node(ng, "ShaderNodeVectorMath", (1050, -350), operation="MULTIPLY")
        amp.inputs[1].default_value = (sway, sway, 0.0)
        ng.links.new(sub.outputs[0], amp.inputs[0])
        e2 = node(ng, "FunctionNodeEulerToRotation", (1050, -200))
        ng.links.new(amp.outputs[0], e2.inputs["Euler"])
        ri2 = node(ng, "GeometryNodeRotateInstances", (1100, 0))
        ng.links.new(last, ri2.inputs["Instances"])
        ng.links.new(e2.outputs["Rotation"], ri2.inputs["Rotation"])
        last = ri2.outputs["Instances"]
        go.location = (1500, 0)
    if keep_base:
        join = node(ng, "GeometryNodeJoinGeometry", (1300, 100))
        ng.links.new(last, join.inputs[0])
        ng.links.new(gi.outputs[0], join.inputs[0])
        ng.links.new(join.outputs[0], go.inputs[0])
    else:
        ng.links.new(last, go.inputs[0])
    mod = target.modifiers.new(name, "NODES")
    mod.node_group = ng
    return mod, (ng, clock)


# ================================================================================================
# 植被原型（程序化兜底；Poly Haven 候选可用时优先导入）
# ================================================================================================
def _leaflet(verts, faces, base, d, w, length, up=0.0, n=5):
    """Append an elliptical leaflet (fan) from base along direction d (2D), width w."""
    bx, by, bz = base
    dx, dy = d
    px, py = -dy, dx
    i0 = len(verts)
    verts.append((bx, by, bz))
    for k in range(1, n + 1):
        t = k / (n + 1)
        half = w * math.sin(math.pi * t) * 0.5
        z = bz + up * t + 0.15 * length * t * (1 - t)
        cxp, cyp = bx + dx * length * t, by + dy * length * t
        verts.append((cxp + px * half, cyp + py * half, z))
        verts.append((cxp - px * half, cyp - py * half, z))
    verts.append((bx + dx * length, by + dy * length, bz + up))
    tip = len(verts) - 1
    prev_l, prev_r = i0, i0
    for k in range(n):
        l, r = i0 + 1 + 2 * k, i0 + 2 + 2 * k
        if k == 0:
            faces.append((i0, l, r))
        else:
            faces.append((prev_l, l, r, prev_r))
        prev_l, prev_r = l, r
    faces.append((prev_l, tip, prev_r))


def _stem(verts, faces, p0, p1, r=0.0015, segs=5):
    p0, p1 = Vector(p0), Vector(p1)
    ax = (p1 - p0).normalized()
    a = ax.orthogonal().normalized()
    b = ax.cross(a)
    i0 = len(verts)
    for s in range(segs):
        th = 2 * math.pi * s / segs
        off = (a * math.cos(th) + b * math.sin(th)) * r
        verts.append(tuple(p0 + off))
        verts.append(tuple(p1 + off * 0.6))
    for s in range(segs):
        i, j = i0 + 2 * s, i0 + 2 * ((s + 1) % segs)
        faces.append((i, j, j + 1, i + 1))


def flower_variants(col, rng):
    mats = {
        "stem": principled("Flower_Stem", (0.05, 0.16, 0.03), 0.6, Subsurface_Weight=0.2),
        "yellow": principled("Petal_Yellow", (0.85, 0.55, 0.02), 0.45, Subsurface_Weight=0.3, Sheen_Weight=0.3),
        "white": principled("Petal_White", (0.86, 0.84, 0.78), 0.45, Subsurface_Weight=0.3, Sheen_Weight=0.3),
        "purple": principled("Petal_Purple", (0.28, 0.10, 0.45), 0.45, Subsurface_Weight=0.3, Sheen_Weight=0.3),
        "center": principled("Flower_Center", (0.55, 0.30, 0.02), 0.7),
    }
    objs = []
    for i, (petal, n_pet, h) in enumerate((("yellow", 12, 0.16), ("white", 8, 0.20), ("purple", 5, 0.13),
                                            ("yellow", 5, 0.22), ("white", 10, 0.15))):
        verts, faces = [], []
        top = (rng.uniform(-0.01, 0.01), rng.uniform(-0.01, 0.01), h)
        _stem(verts, faces, (0, 0, 0), top)
        n_stem = len(faces)
        for k in range(2):
            a = rng.uniform(0, 6.28)
            _leaflet(verts, faces, (0, 0, 0.02 + 0.03 * k), (math.cos(a), math.sin(a)), 0.012, 0.05, up=0.02)
        n_leaf = len(faces)
        for k in range(n_pet):
            a = 2 * math.pi * k / n_pet
            _leaflet(verts, faces, top, (math.cos(a), math.sin(a)), 0.012 if n_pet > 6 else 0.02,
                     0.016 if n_pet > 6 else 0.02, up=0.004, n=3)
        n_pet_f = len(faces)
        cv = len(verts)
        verts.append((top[0], top[1], top[2] + 0.004))
        for k in range(8):
            a = 2 * math.pi * k / 8
            verts.append((top[0] + 0.004 * math.cos(a), top[1] + 0.004 * math.sin(a), top[2] + 0.002))
        for k in range(8):
            faces.append((cv, cv + 1 + k, cv + 1 + (k + 1) % 8))
        ob = py_mesh(f"Flower_Var{i}", verts, faces, col, smooth=True)
        for m in (mats["stem"], mats[petal], mats["center"]):
            ob.data.materials.append(m)
        idx = np.zeros(len(faces), dtype=np.int32)
        idx[n_leaf:n_pet_f] = 1
        idx[n_pet_f:] = 2
        idx[:n_stem] = 0
        ob.data.polygons.foreach_set("material_index", idx)
        objs.append(ob)
    return objs


def shrub_variants(col, rng, n_var=3):
    pal = [((0.05, 0.13, 0.025), (0.10, 0.17, 0.03)), ((0.32, 0.14, 0.02), (0.45, 0.26, 0.03)),
           ((0.20, 0.03, 0.02), (0.38, 0.09, 0.02))]
    objs = []
    for i in range(n_var):
        c1, c2 = pal[i % len(pal)]
        mat = noise_material(f"Shrub_Leaf_{i}", c1, c2, scale=30.0, roughness=0.55, bump=0.1, translucent=0.3)
        verts, faces = [], []
        H, R = rng.uniform(0.35, 0.55), rng.uniform(0.25, 0.38)
        for b in range(9):
            a = rng.uniform(0, 6.28)
            tip = (math.cos(a) * R * 0.8, math.sin(a) * R * 0.8, H * rng.uniform(0.6, 1.0))
            _stem(verts, faces, (0, 0, 0), tip, r=0.004)
        for k in range(520):
            u, v = rng.random(), rng.random()
            th, ph = 2 * math.pi * u, math.acos(1 - 1.3 * v)
            rr = R * rng.uniform(0.45, 1.0)
            base = (rr * math.sin(ph) * math.cos(th), rr * math.sin(ph) * math.sin(th),
                    H * 0.15 + H * 0.85 * math.cos(ph) * rng.uniform(0.7, 1.0))
            a = rng.uniform(0, 6.28)
            _leaflet(verts, faces, base, (math.cos(a), math.sin(a)), 0.022, 0.035, up=rng.uniform(-0.01, 0.02), n=3)
        objs.append(py_mesh(f"Shrub_Var{i}", verts, faces, col, smooth=True, mat=mat))
    return objs


def fern_variants(col, rng, n_var=2):
    mat = noise_material("Fern_Frond", (0.06, 0.15, 0.025), (0.22, 0.20, 0.04), scale=20, roughness=0.55,
                         bump=0.05, translucent=0.35)
    objs = []
    for i in range(n_var):
        verts, faces = [], []
        for f in range(7):
            a = 2 * math.pi * f / 7 + rng.uniform(-0.2, 0.2)
            L = rng.uniform(0.22, 0.32)
            d = Vector((math.cos(a), math.sin(a), 0))
            for k in range(12):
                t = (k + 0.5) / 12
                p = d * (L * t) + Vector((0, 0, 0.25 * L * math.sin(math.pi * t * 0.9)))
                side = Vector((-d.y, d.x, 0))
                w = (1 - t) * 0.045 + 0.008
                for sgn in (1, -1):
                    dd = (side * sgn + d * 0.35).normalized()
                    _leaflet(verts, faces, tuple(p), (dd.x, dd.y), 0.008, w, up=-0.004, n=2)
        objs.append(py_mesh(f"Fern_Var{i}", verts, faces, col, smooth=True, mat=mat))
    return objs


def moss_variants(col, rng):
    moss_mat = noise_material("Moss_Clump", (0.05, 0.10, 0.015), (0.13, 0.16, 0.035), scale=220, roughness=0.92,
                              bump=0.6)
    clover_mat = principled("Clover_Leaf", (0.04, 0.14, 0.025), 0.5, Subsurface_Weight=0.25)
    objs = []
    for i in range(3):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=2, radius=1.0)
        o = bpy.context.active_object
        o.name = f"Moss_Var{i}"
        link_only(o, col)
        me = o.data
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        r = rng.uniform(0.010, 0.018)
        co[:, :2] *= r * np.array([rng.uniform(0.8, 1.4), rng.uniform(0.8, 1.4)])
        co[:, 2] = np.maximum(co[:, 2], -0.2) * r * 0.45
        co += np.random.default_rng(i).normal(0, r * 0.08, co.shape)
        me.vertices.foreach_set("co", co.ravel())
        me.update()
        me.materials.append(moss_mat)
        me.shade_smooth()
        o.location = (0, 0, 0)
        objs.append(o)
    for i in range(2):
        verts, faces = [], []
        _stem(verts, faces, (0, 0, 0), (0, 0, 0.035), r=0.0008)
        for k in range(3):
            a = 2 * math.pi * k / 3 + i
            _leaflet(verts, faces, (0, 0, 0.035), (math.cos(a), math.sin(a)), 0.012, 0.011, up=0.002, n=3)
        objs.append(py_mesh(f"Clover_Var{i}", verts, faces, col, smooth=True, mat=clover_mat))
    return objs


def moss_rock_variants(col, rng, n_var=3):
    mat = bpy.data.materials.new("Rock_Mossy")
    mat.use_nodes = True
    nt = mat.node_tree
    b = nt.nodes["Principled BSDF"]
    b.inputs["Roughness"].default_value = 0.85
    tc = node(nt, "ShaderNodeTexCoord", (-1000, 0))
    nz = node(nt, "ShaderNodeTexNoise", (-750, 100))
    nz.inputs["Scale"].default_value = 18.0
    nz.inputs["Detail"].default_value = 10.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    rock = mix_rgb(nt, (0.16, 0.15, 0.13), (0.30, 0.29, 0.26), nz.outputs["Fac"], (-500, 100))
    geo = node(nt, "ShaderNodeNewGeometry", (-1000, -300))
    sep = node(nt, "ShaderNodeSeparateXYZ", (-800, -300))
    nt.links.new(geo.outputs["Normal"], sep.inputs["Vector"])
    up = node(nt, "ShaderNodeMapRange", (-600, -300))
    up.inputs["From Min"].default_value = 0.45
    up.inputs["From Max"].default_value = 0.8
    nt.links.new(sep.outputs["Z"], up.inputs["Value"])
    mossy = math_node(nt, "MULTIPLY", up.outputs["Result"], nz.outputs["Fac"], (-400, -300))
    mossy = math_node(nt, "MULTIPLY", mossy, 2.2, (-250, -300), clamp=True)
    col_o = mix_rgb(nt, rock, (0.06, 0.11, 0.02), mossy, (-150, 0))
    nt.links.new(col_o, b.inputs["Base Color"])
    bp = node(nt, "ShaderNodeBump", (-150, -350))
    bp.inputs["Strength"].default_value = 0.5
    nt.links.new(nz.outputs["Fac"], bp.inputs["Height"])
    nt.links.new(bp.outputs["Normal"], b.inputs["Normal"])
    objs = []
    for i in range(n_var):
        bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1.0)
        o = bpy.context.active_object
        o.name = f"Rock_Var{i}"
        link_only(o, col)
        me = o.data
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3).astype(np.float64)
        n = value_noise_np(co[:, 0] * 2.2 + i * 3, co[:, 1] * 2.2 + co[:, 2] * 1.7, 31 + i)
        co *= (1.0 + 0.22 * n)[:, None]
        s = rng.uniform(0.05, 0.11)
        co *= np.array([s * rng.uniform(1.0, 1.5), s, s * rng.uniform(0.5, 0.8)])
        co[:, 2] -= s * 0.25
        me.vertices.foreach_set("co", co.astype(np.float32).ravel())
        me.update()
        me.shade_smooth()
        me.materials.append(mat)
        o.location = (0, 0, 0)
        objs.append(o)
    return objs


def try_ph_models(scn, resolver, key, candidates, words, cache, res, src_col):
    """Import a Poly Haven model for this vegetation role; returns mesh objects or [] for the fallback."""
    aid = resolver.resolve(key, candidates, "models", words)
    if not aid:
        return []
    try:
        path, _ = scn.ph_model(aid, res, cache)
        objs = [o for o in scn.import_gltf(path, src_col) if o.type == "MESH"]
        for o in objs:
            o.parent = None
            o.location = (0, 0, 0)
            o.rotation_euler = (0, 0, 0)
        bpy.context.view_layer.update()
        return objs
    except Exception as exc:
        print(f"  [Asset] {key}: import of {aid} failed ({exc}) -> procedural", flush=True)
        return []


def normalize_height(objs, target_h):
    bpy.context.view_layer.update()
    hs = sorted(o.dimensions.z for o in objs if o.dimensions.z > 1e-4)
    if not hs:
        return 1.0
    return target_h / hs[len(hs) // 2]


# ================================================================================================
# 道具
# ================================================================================================
def build_planter(col, terrain, corner, arm_a, arm_b, brick, soil_mat, width=0.45, height=0.32):
    """L-shaped raised brick planter. corner = outer corner (x, y); arm_a along +x, arm_b along −y (metres)."""
    cx, cy = corner
    objs = []
    t = 0.11
    walls = [  # (name, x0, x1, y0, y1)
        ("A_out", cx, cx + arm_a, cy - t, cy), ("A_in", cx + width, cx + arm_a, cy - width, cy - width + t),
        ("A_end", cx + arm_a - t, cx + arm_a, cy - width, cy),
        ("B_out", cx, cx + t, cy - arm_b, cy), ("B_in", cx + width - t, cx + width, cy - arm_b, cy - width),
        ("B_end", cx, cx + width, cy - arm_b, cy - arm_b + t),
    ]
    for name, x0, x1, y0, y1 in walls:
        z0 = terrain.z(0.5 * (x0 + x1), 0.5 * (y0 + y1)) - 0.03
        o = box_mesh(f"Planter_{name}", (x1 - x0, y1 - y0, height + 0.03), (0.5 * (x0 + x1), 0.5 * (y0 + y1),
                     z0 + (height + 0.03) / 2), col, mat=brick, bevel=0.004)
        # brick UV: (along-wall, z) so the bond follows each wall
        me = o.data
        co = np.empty(len(me.vertices) * 3, dtype=np.float32)
        me.vertices.foreach_get("co", co)
        co = co.reshape(-1, 3)
        along = co[:, 0] + o.location.x if (x1 - x0) >= (y1 - y0) else co[:, 1] + o.location.y
        uvw = np.stack([along, co[:, 2] + o.location.z, np.zeros_like(along)], axis=1)
        a = me.attributes.new("brick_uv", "FLOAT_VECTOR", "POINT")
        a.data.foreach_set("vector", uvw.astype(np.float32).ravel())
        cap = box_mesh(f"Planter_{name}_Cap", (x1 - x0 + 0.02, y1 - y0 + 0.02, 0.03),
                       (0.5 * (x0 + x1), 0.5 * (y0 + y1), z0 + height + 0.045), col, mat=brick, bevel=0.003)
        objs += [o, cap]
    soil = []
    for name, x0, x1, y0, y1 in (("A", cx + t, cx + arm_a - t, cy - width + t, cy - t),
                                 ("B", cx + t, cx + width - t, cy - arm_b + t, cy - width + t)):
        nx_, ny_ = max(2, int((x1 - x0) / 0.04)), max(2, int((y1 - y0) / 0.04))
        X, Y = _grid(x0, y0, nx_, ny_, 1.0)
        X = x0 + (X - x0) * (x1 - x0) / nx_
        Y = y0 + (Y - y0) * (y1 - y0) / ny_
        Z = height - 0.04 + 0.02 * value_noise_np(X * 6, Y * 6, 77)
        v = np.stack([X, Y, Z + terrain.z(0.5 * (x0 + x1), 0.5 * (y0 + y1))], axis=-1).reshape(-1, 3)
        s = np_mesh(f"Planter_Soil_{name}", v, _grid_faces(nx_, ny_), col, smooth=True, mat=soil_mat)
        set_point_attr(s.data, "plant", np.ones(len(v)))
        soil.append(s)
    return objs, soil


def build_bench(col, terrain, loc, yaw, wood, iron, hat_mat):
    x, y = loc
    z0 = terrain.z(x, y)
    rz = yaw
    c, s = math.cos(rz), math.sin(rz)

    def W(lx, ly):
        return (x + lx * c - ly * s, y + lx * s + ly * c)
    parts = []
    L = 1.2
    for k, ly in enumerate((-0.09, 0.0, 0.09)):
        px, py = W(ly, 0)
        parts.append(box_mesh(f"Bench_Seat_{k}", (0.085, L, 0.025), (px, py, z0 + 0.43), col, mat=wood,
                              bevel=0.004, rot_z=rz))
    for k, z in enumerate((0.62, 0.74)):
        px, py = W(-0.16, 0)
        b = box_mesh(f"Bench_Back_{k}", (0.025, L, 0.08), (px, py, z0 + z), col, mat=wood, bevel=0.004, rot_z=rz)
        b.rotation_euler = (0, -0.18, rz)
        parts.append(b)
    for k, ly in enumerate((-L / 2 + 0.08, L / 2 - 0.08)):
        for j, lx in enumerate((-0.12, 0.12)):
            px, py = W(lx, ly)
            parts.append(box_mesh(f"Bench_Leg_{k}{j}", (0.035, 0.04, 0.43), (px, py, z0 + 0.215), col, mat=iron,
                                  bevel=0.003, rot_z=rz))
        px, py = W(-0.15, ly)
        parts.append(box_mesh(f"Bench_BackPost_{k}", (0.03, 0.04, 0.42), (px, py, z0 + 0.62), col, mat=iron,
                              bevel=0.003, rot_z=rz))
    # straw hat on the seat
    prof = [(0.0, 0.0), (0.19, 0.0), (0.205, 0.004), (0.19, 0.012), (0.10, 0.012), (0.095, 0.03),
            (0.09, 0.075), (0.075, 0.095), (0.04, 0.105), (0.0, 0.107)]
    hat = lathe("StrawHat", prof, col, segs=64, mat=hat_mat,
                radial=lambda th: 1.0 + 0.03 * math.cos(2 * th))
    band = principled("Hat_Band", (0.25, 0.05, 0.03), 0.5, Sheen_Weight=0.4)
    rb = lathe("StrawHat_Band", [(0.097, 0.014), (0.0975, 0.034)], col, segs=64, mat=band)
    px, py = W(0.02, 0.28)
    for o in (hat, rb):
        o.location = (px, py, z0 + 0.445)
        o.rotation_euler = (0.05, -0.04, rz + 0.6)
    return parts + [hat, rb]


def build_crate(col, terrain, loc, yaw, wood, rng):
    x, y = loc
    z0 = terrain.z(x, y)
    W_, D_, H_ = 0.5, 0.36, 0.3
    parts = []
    c, s = math.cos(yaw), math.sin(yaw)

    def P(lx, ly, lz):
        return (x + lx * c - ly * s, y + lx * s + ly * c, z0 + lz)
    for k in range(3):
        z = 0.05 + k * 0.1
        for sgn in (-1, 1):
            parts.append(box_mesh(f"Crate_SideL_{k}{sgn}", (W_, 0.015, 0.08), P(0, sgn * D_ / 2, z), col, mat=wood,
                                  bevel=0.002, rot_z=yaw))
            b = box_mesh(f"Crate_SideS_{k}{sgn}", (0.015, D_, 0.08), P(sgn * W_ / 2, 0, z), col, mat=wood,
                         bevel=0.002, rot_z=yaw)
            parts.append(b)
    parts.append(box_mesh("Crate_Floor", (W_, D_, 0.012), P(0, 0, 0.012), col, mat=wood, rot_z=yaw))
    for sx in (-1, 1):
        for sy in (-1, 1):
            parts.append(box_mesh(f"Crate_Post_{sx}{sy}", (0.03, 0.03, H_), P(sx * (W_ / 2 - 0.02),
                                  sy * (D_ / 2 - 0.02), H_ / 2), col, mat=wood, rot_z=yaw))
    pumpkin_m = noise_material("Pumpkin_Skin", (0.55, 0.16, 0.01), (0.70, 0.27, 0.02), scale=6, roughness=0.42,
                               bump=0.15, subsurface=0.15)
    stem_m = noise_material("Pumpkin_Stem", (0.12, 0.10, 0.04), (0.25, 0.20, 0.10), scale=40, roughness=0.8)
    apple_r = noise_material("Apple_Red", (0.30, 0.012, 0.01), (0.55, 0.06, 0.02), scale=9, roughness=0.32,
                             bump=0.02, subsurface=0.1)
    apple_y = noise_material("Apple_Gold", (0.48, 0.36, 0.04), (0.62, 0.42, 0.06), scale=9, roughness=0.34,
                             bump=0.02, subsurface=0.1)

    def pumpkin(name, r, h, p):
        prof = [(0.0, -h * 0.5)] + [(r * math.sin(math.pi * t), -h * 0.5 * math.cos(math.pi * t))
                                    for t in np.linspace(0.08, 0.92, 12)] + [(0.0, h * 0.5)]
        o = lathe(name, prof, col, segs=96, mat=pumpkin_m, radial=lambda th: 1.0 - 0.06 * abs(math.cos(4 * th)))
        o.location = (p[0], p[1], p[2] + h * 0.5)
        st = cylinder(name + "_Stem", 0.012, 0.05, col, mat=stem_m, segs=8, axis="Z")
        st.location = (p[0], p[1], p[2] + h + 0.015)
        st.rotation_euler = (0.25, 1.57, rng.uniform(0, 6))
        return [o, st]
    parts += pumpkin("Pumpkin_A", 0.14, 0.17, P(0.45, 0.28, 0.0))
    parts += pumpkin("Pumpkin_B", 0.10, 0.12, P(0.62, -0.05, 0.0))
    parts += pumpkin("Pumpkin_C", 0.09, 0.11, P(-0.06, 0.0, H_ - 0.06))
    for k in range(9):
        bpy.ops.mesh.primitive_uv_sphere_add(segments=24, ring_count=16, radius=0.036)
        a = bpy.context.active_object
        a.name = f"Apple_{k}"
        link_only(a, col)
        a.scale = (1.0, 1.0, 0.88)
        a.data.materials.append(apple_r if k % 3 else apple_y)
        a.data.shade_smooth()
        lx, ly = rng.uniform(-0.2, 0.18), rng.uniform(-0.13, 0.13)
        a.location = P(lx, ly, H_ - 0.035 + rng.uniform(-0.01, 0.02))
        a.rotation_euler = (rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), 0)
        parts.append(a)
    return parts


def build_log_pile(col, terrain, loc, yaw, bark, rings, rng):
    x, y = loc
    z0 = terrain.z(x, y)
    c, s = math.cos(yaw), math.sin(yaw)
    parts = []
    k = 0
    for row, n in enumerate((4, 3, 2)):
        for i in range(n):
            r = rng.uniform(0.06, 0.075)
            ly = (i - (n - 1) / 2) * 0.15
            lz = 0.07 + row * 0.125
            o = cylinder(f"Log_{k:02d}", r, rng.uniform(0.72, 0.85), col, mat=bark, segs=20, axis="X",
                         cap_mat_index=1)
            o.data.materials.append(rings)
            jit = rng.uniform(-0.03, 0.03)                  # logs lie along yaw+90°, stacked along yaw
            o.location = (x + ly * c - jit * s, y + ly * s + jit * c, z0 + lz)
            o.rotation_euler = (rng.uniform(0, 6.28), 0, yaw + math.pi / 2 + rng.uniform(-0.05, 0.05))
            parts.append(o)
            k += 1
    return parts


def build_watering_can(col, terrain, loc, yaw, metal):
    x, y = loc
    z0 = terrain.z(x, y)
    prof = [(0.0, 0.0), (0.095, 0.0), (0.10, 0.006), (0.10, 0.20), (0.092, 0.215), (0.06, 0.225), (0.055, 0.23),
            (0.0, 0.23)]
    body = lathe("WateringCan_Body", prof, col, segs=48, mat=metal)
    spout = cylinder("WateringCan_Spout", 0.012, 0.28, col, mat=metal, segs=12, axis="X")
    rose = lathe("WateringCan_Rose", [(0.0, 0.0), (0.03, 0.0), (0.03, 0.006), (0.012, 0.03)], col, segs=24,
                 mat=metal)
    bpy.ops.mesh.primitive_torus_add(major_radius=0.085, minor_radius=0.008, major_segments=32, minor_segments=8)
    handle = bpy.context.active_object
    handle.name = "WateringCan_Handle"
    link_only(handle, col)
    handle.data.materials.append(metal)
    for o in (body, spout, rose, handle):
        o.parent = None
    root = bpy.data.objects.new("WateringCan_ROOT", None)
    col.objects.link(root)
    for o, l, r in ((body, (0, 0, 0), (0, 0, 0)), (spout, (0.16, 0, 0.14), (0, -0.75, 0)),
                    (rose, (0.265, 0, 0.245), (0, 1.0, 0)), (handle, (-0.02, 0, 0.23), (math.pi / 2, 0, 0))):
        o.parent = root
        o.location = l
        o.rotation_euler = r
    root.location = (x, y, z0 - 0.004)
    root.rotation_euler = (0, 0, yaw)
    return [body, spout, rose, handle]


# ================================================================================================
# Gobo / 体积 / 微尘
# ================================================================================================
def gobo_material(seed):
    mat = bpy.data.materials.new("Gobo_Canopy")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial", (800, 0))
    tc = node(nt, "ShaderNodeTexCoord", (-900, 0))
    vo = node(nt, "ShaderNodeTexVoronoi", (-650, 100))
    vo.inputs["Scale"].default_value = 2.4
    vo.inputs["Randomness"].default_value = 1.0
    nt.links.new(tc.outputs["Object"], vo.inputs["Vector"])
    nz = node(nt, "ShaderNodeTexNoise", (-650, -150))
    nz.inputs["Scale"].default_value = 6.0
    nz.inputs["Detail"].default_value = 6.0
    nz.noise_dimensions = "4D"                      # W only exists on the 4D variant
    nz.inputs["W"].default_value = float(seed)
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    holes = math_node(nt, "MULTIPLY_ADD", nz.outputs["Fac"], 0.5, (-400, 0))
    nt.links.new(vo.outputs["Distance"], holes.node.inputs[2])
    cut = math_node(nt, "GREATER_THAN", holes, 0.62, (-200, 0))
    dif = node(nt, "ShaderNodeBsdfDiffuse", (200, 150))
    dif.inputs["Color"].default_value = (0.02, 0.025, 0.015, 1.0)
    tr = node(nt, "ShaderNodeBsdfTransparent", (200, -100))
    ms = node(nt, "ShaderNodeMixShader", (500, 0))
    nt.links.new(cut, ms.inputs["Fac"])
    nt.links.new(dif.outputs["BSDF"], ms.inputs[1])
    nt.links.new(tr.outputs["BSDF"], ms.inputs[2])
    nt.links.new(ms.outputs[0], out.inputs["Surface"])
    return mat


def build_gobo(col, seed, size=(4.0, 3.0)):
    sx, sy = size[0] / 2, size[1] / 2
    nx_, ny_ = 4, 3
    X, Y = _grid(-sx, -sy, nx_, ny_, 1.0)
    X = -sx + (X + sx) * (2 * sx) / nx_
    Y = -sy + (Y + sy) * (2 * sy) / ny_
    v = np.stack([X, Y, np.zeros_like(X)], axis=-1).reshape(-1, 3)
    g = np_mesh("Gobo_Canopy", v, _grid_faces(nx_, ny_), col, smooth=False, mat=gobo_material(seed))
    g.visible_camera = False
    g.visible_diffuse = False
    g.visible_glossy = False
    g.visible_transmission = False
    g.visible_volume_scatter = True
    g.visible_shadow = True
    return g


def build_volume_domain(col, center, size, color=(1.0, 0.92, 0.82), anisotropy=0.72):
    ob = box_mesh("Atmosphere_Volume", size, center, col)
    mat = bpy.data.materials.new("Atmosphere_Uniform")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial", (400, 0))
    pv = node(nt, "ShaderNodeVolumePrincipled", (0, 0))
    pv.inputs["Color"].default_value = (*color, 1.0)
    pv.inputs["Density"].default_value = 0.025
    pv.inputs["Anisotropy"].default_value = anisotropy
    nt.links.new(pv.outputs["Volume"], out.inputs["Volume"])
    mat.cycles.homogeneous_volume = True
    mat.cycles.volume_sampling = "MULTIPLE_IMPORTANCE"
    ob.data.materials.append(mat)
    return ob, pv.inputs["Density"]


def build_dust_volume(col, center, size, step_rate=1.0):
    ob = box_mesh("DumpDust_Volume", (size, size, size * 0.6), (center[0], center[1], center[2] + size * 0.3), col)
    mat = bpy.data.materials.new("DumpDust_Noise")
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()
    out = node(nt, "ShaderNodeOutputMaterial", (700, 0))
    tc = node(nt, "ShaderNodeTexCoord", (-800, 0))
    nz = node(nt, "ShaderNodeTexNoise", (-550, 0), noise_dimensions="4D")
    nz.inputs["Scale"].default_value = 5.0
    nz.inputs["Detail"].default_value = 4.0
    nt.links.new(tc.outputs["Object"], nz.inputs["Vector"])
    # spherical falloff from the domain centre
    ln = node(nt, "ShaderNodeVectorMath", (-550, -250), operation="LENGTH")
    nt.links.new(tc.outputs["Object"], ln.inputs[0])
    fall = math_node(nt, "SUBTRACT", 1.0, math_node(nt, "DIVIDE", ln.outputs["Value"], size * 0.5, (-350, -250)),
                     (-200, -250), clamp=True)
    dens = math_node(nt, "MULTIPLY", math_node(nt, "SUBTRACT", nz.outputs["Fac"], 0.42, (-300, 0), clamp=True),
                     fall, (-50, 0))
    amt = node(nt, "ShaderNodeValue", (-300, 250), name="DustAmount", label="DustAmount")
    amt.outputs[0].default_value = 0.0
    dens = math_node(nt, "MULTIPLY", dens, amt.outputs[0], (150, 100))
    pv = node(nt, "ShaderNodeVolumePrincipled", (400, 0))
    pv.inputs["Color"].default_value = (0.72, 0.62, 0.48, 1.0)
    pv.inputs["Anisotropy"].default_value = 0.5
    nt.links.new(dens, pv.inputs["Density"])
    nt.links.new(pv.outputs["Volume"], out.inputs["Volume"])
    mat.cycles.volume_step_rate = step_rate
    ob.data.materials.append(mat)
    return ob, dict(amount=amt, w=nz.inputs["W"])


def dust_material():
    mat = bpy.data.materials.new("Air_Dust")
    mat.use_nodes = True
    b = mat.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.92, 0.86, 0.74, 1.0)
    b.inputs["Roughness"].default_value = 0.45
    b.inputs["Transmission Weight"].default_value = 0.45
    return mat


def build_dust_cloud(col, name, box_min, box_max, n, seed, wind, mat, r_range=(0.0002, 0.0006), amp=0.035):
    """Deterministic air dust: N points in a box; GN drifts them with wind·clock + 4D noise and wraps them in the
    box, so every frame is a pure function of the baked clock (no simulation cache, resumable)."""
    rng = np.random.default_rng(seed)
    lo, hi = np.array(box_min, dtype=np.float64), np.array(box_max, dtype=np.float64)
    pts = lo + rng.random((n, 3)) * (hi - lo)
    me = bpy.data.meshes.new(name)
    me.vertices.add(n)
    me.vertices.foreach_set("co", pts.astype(np.float32).ravel())
    set_point_attr(me, "dust_r", rng.uniform(r_range[0], r_range[1], n))
    me.update()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ng = bpy.data.node_groups.new(name + "_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = node(ng, "NodeGroupInput", (-1200, 0))
    go = node(ng, "NodeGroupOutput", (1200, 0))
    clock = node(ng, "ShaderNodeValue", (-1200, -400), name="DustClock", label="DustClock")
    clock.outputs[0].default_value = 0.0
    pos = node(ng, "GeometryNodeInputPosition", (-1200, -200))
    wv = node(ng, "ShaderNodeVectorMath", (-950, -400), operation="SCALE")
    wv.inputs[0].default_value = tuple(wind)
    ng.links.new(clock.outputs[0], wv.inputs["Scale"])
    nz = node(ng, "ShaderNodeTexNoise", (-950, -150), noise_dimensions="4D")
    nz.inputs["Scale"].default_value = 3.0
    nz.inputs["Detail"].default_value = 1.0
    ng.links.new(pos.outputs[0], nz.inputs["Vector"])
    cw = node(ng, "ShaderNodeMath", (-1100, -550), operation="MULTIPLY")
    cw.inputs[1].default_value = 0.22
    ng.links.new(clock.outputs[0], cw.inputs[0])
    ng.links.new(cw.outputs[0], nz.inputs["W"])
    sub = node(ng, "ShaderNodeVectorMath", (-700, -150), operation="SUBTRACT")
    sub.inputs[1].default_value = (0.5, 0.5, 0.5)
    ng.links.new(nz.outputs["Color"], sub.inputs[0])
    sc = node(ng, "ShaderNodeVectorMath", (-550, -150), operation="SCALE")
    sc.inputs["Scale"].default_value = amp
    ng.links.new(sub.outputs[0], sc.inputs[0])
    add1 = node(ng, "ShaderNodeVectorMath", (-400, -200), operation="ADD")
    ng.links.new(pos.outputs[0], add1.inputs[0])
    ng.links.new(wv.outputs[0], add1.inputs[1])
    add2 = node(ng, "ShaderNodeVectorMath", (-250, -200), operation="ADD")
    ng.links.new(add1.outputs[0], add2.inputs[0])
    ng.links.new(sc.outputs[0], add2.inputs[1])
    wrap = node(ng, "ShaderNodeVectorMath", (-100, -200), operation="WRAP")
    ng.links.new(add2.outputs[0], wrap.inputs[0])
    wrap.inputs[1].default_value = tuple(hi)
    wrap.inputs[2].default_value = tuple(lo)
    sp = node(ng, "GeometryNodeSetPosition", (100, 0))
    ng.links.new(gi.outputs[0], sp.inputs["Geometry"])
    ng.links.new(wrap.outputs[0], sp.inputs["Position"])
    na = node(ng, "GeometryNodeInputNamedAttribute", (100, -300), data_type="FLOAT")
    na.inputs["Name"].default_value = "dust_r"
    m2p = node(ng, "GeometryNodeMeshToPoints", (350, 0), mode="VERTICES")
    ng.links.new(sp.outputs["Geometry"], m2p.inputs["Mesh"])
    ng.links.new(na.outputs["Attribute"], m2p.inputs["Radius"])
    sm = node(ng, "GeometryNodeSetMaterial", (650, 0))
    sm.inputs["Material"].default_value = mat
    ng.links.new(m2p.outputs["Points"], sm.inputs["Geometry"])
    ng.links.new(sm.outputs["Geometry"], go.inputs[0])
    mod = ob.modifiers.new("DustDrift", "NODES")
    mod.node_group = ng
    ob.cycles.use_motion_blur = True
    ob.cycles.use_deform_motion = True
    ob.cycles.motion_steps = 3
    return ob, ng, clock


def build_puff(col, name, n, seed, mat):
    """Crush / impact puff: unit hemisphere of points; scale + material fade are baked per frame."""
    rng = np.random.default_rng(seed)
    d = rng.normal(size=(n, 3))
    d /= np.linalg.norm(d, axis=1, keepdims=True)
    d[:, 2] = np.abs(d[:, 2]) * 0.7
    pts = d * rng.random((n, 1)) ** 0.5
    me = bpy.data.meshes.new(name)
    me.vertices.add(n)
    me.vertices.foreach_set("co", pts.astype(np.float32).ravel())
    me.update()
    ob = bpy.data.objects.new(name, me)
    col.objects.link(ob)
    ng = bpy.data.node_groups.new(name + "_GN", "GeometryNodeTree")
    ng.interface.new_socket("Geometry", in_out="INPUT", socket_type="NodeSocketGeometry")
    ng.interface.new_socket("Geometry", in_out="OUTPUT", socket_type="NodeSocketGeometry")
    gi = node(ng, "NodeGroupInput", (-600, 0))
    go = node(ng, "NodeGroupOutput", (400, 0))
    m2p = node(ng, "GeometryNodeMeshToPoints", (-300, 0), mode="VERTICES")
    m2p.inputs["Radius"].default_value = 0.006       # object scale ~0.05–0.15 -> 0.3–0.9 mm grains
    ng.links.new(gi.outputs[0], m2p.inputs["Mesh"])
    sm = node(ng, "GeometryNodeSetMaterial", (0, 0))
    sm.inputs["Material"].default_value = mat
    ng.links.new(m2p.outputs["Points"], sm.inputs["Geometry"])
    ng.links.new(sm.outputs["Geometry"], go.inputs[0])
    mod = ob.modifiers.new("Puff", "NODES")
    mod.node_group = ng
    return ob


def puff_material():
    mat = bpy.data.materials.new("Puff_Dust")
    mat.use_nodes = True
    nt = mat.node_tree
    out = nt.nodes["Material Output"]
    b = nt.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (0.55, 0.45, 0.32, 1.0)
    b.inputs["Roughness"].default_value = 0.9
    tr = node(nt, "ShaderNodeBsdfTransparent", (0, -300))
    ms = node(nt, "ShaderNodeMixShader", (300, 0), name="PuffFade")
    ms.inputs["Fac"].default_value = 1.0
    nt.links.new(b.outputs["BSDF"], ms.inputs[1])
    nt.links.new(tr.outputs["BSDF"], ms.inputs[2])
    nt.links.new(ms.outputs[0], out.inputs["Surface"])
    return mat, ms.inputs["Fac"]


def debris_variants(col, mat, rng, n=6):
    objs = []
    for i in range(n):
        k = rng.randint(3, 5)
        verts = [(0.0, 0.0, 0.0)]
        for j in range(k):
            a = 2 * math.pi * j / k + rng.uniform(-0.4, 0.4)
            r = rng.uniform(0.004, 0.011)
            verts.append((r * math.cos(a), r * math.sin(a), rng.uniform(-0.001, 0.001)))
        faces = [(0, 1 + j, 1 + (j + 1) % k) for j in range(k)]
        uvs = [(0.5 + v[0] * 20, 0.5 + v[1] * 20) for v in verts]
        o = py_mesh(f"Leaf_Debris_Var{i}", verts, faces, col, smooth=False, mat=mat, uvs=uvs)
        add_edge_attr(o)
        objs.append(o)
    return objs


# ================================================================================================
# 视锥密度权重（7 镜相机轨迹并集 → 近 / 中 / 远三级，静态属性，持久数据照常生效）
# ================================================================================================
def frustum_density(xs, ys, zs, cam_samples, res, near=(600.0, 1.6), mid=(150.0, 4.5), far=30.0, unseen=8.0,
                    margin=0.12):
    """cam_samples: [(loc Vector, rot Matrix3 (camera→world), lens mm)]. Returns density per m² for each vertex."""
    P = np.stack([xs, ys, zs], axis=1).astype(np.float64)
    best = np.full(len(xs), unseen, dtype=np.float64)
    aspect = res[0] / float(res[1])
    for loc, rot, lens in cam_samples:
        R = np.array(rot, dtype=np.float64)
        d = (P - np.array(loc)) @ R            # camera space (x right, y up, -z forward)
        zf = -d[:, 2]
        ok = zf > 0.02
        # sensor_fit AUTO: 36 mm spans the longer (vertical) side in portrait
        if aspect < 1.0:
            th_v = 18.0 / lens
            th_h = th_v * aspect
        else:
            th_h = 18.0 / lens
            th_v = th_h / aspect
        inside = ok & (np.abs(d[:, 0]) <= zf * th_h * (1 + margin) + 0.05) & \
            (np.abs(d[:, 1]) <= zf * th_v * (1 + margin) + 0.05)
        dist = np.linalg.norm(P - np.array(loc), axis=1)
        lvl = np.where(dist < near[1], near[0], np.where(dist < mid[1], mid[0], far))
        best = np.where(inside, np.maximum(best, lvl), best)
    return best


# ================================================================================================
# 脱敏改名
# ================================================================================================
def sensitive_codes(manifest):
    """Model keys of the vehicle GLBs (everything that is not the shared trailer), read from the manifest."""
    try:
        with open(manifest, "r", encoding="utf-8") as fh:
            m = json.load(fh)
    except (OSError, ValueError):
        return {}
    out = {}
    for role, d in m.get("role_material", {}).items():
        for k in d:
            mm = re.fullmatch(r"(green|red)_scheme_(\w+)", k)
            if mm:
                out[mm.group(2).lower()] = mm.group(1).upper()
        break
    for key in m.get("models", {}):
        if key != "trailer" and key.lower() not in out:
            out[key.lower()] = "VEH"
    return out


def _code_regex(codes):
    pats = []
    for c in sorted(codes, key=len, reverse=True):
        m = re.fullmatch(r"([a-z]+)(\d+)", c)
        pats.append(f"{m.group(1)}[-_ ]?{m.group(2)}" if m else re.escape(c))
    return re.compile("|".join(pats), re.IGNORECASE) if pats else None


def sanitize_ids(codes):
    """Rename every datablock / string custom property that carries a model code (GREEN_* / RED_*)."""
    rx = _code_regex(codes)
    if rx is None:
        return 0

    def repl(m):
        return codes.get(re.sub(r"[-_ ]", "", m.group(0)).lower(), "VEH")
    n = 0
    colls = (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.collections, bpy.data.node_groups,
             bpy.data.actions, bpy.data.lights, bpy.data.cameras, bpy.data.images, bpy.data.curves,
             bpy.data.textures, bpy.data.worlds)
    for coll in colls:
        for idb in list(coll):
            new = rx.sub(repl, idb.name)
            if new != idb.name:
                idb.name = new
                n += 1
            for k in list(idb.keys()):
                v = idb.get(k)
                if isinstance(v, str):
                    nv = rx.sub(repl, v)
                    if nv != v:
                        idb[k] = nv
                        n += 1
    for sc in bpy.data.scenes:
        for mk in sc.timeline_markers:
            new = rx.sub(repl, mk.name)
            if new != mk.name:
                mk.name = new
                n += 1
    return n
