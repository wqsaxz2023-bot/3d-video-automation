"""水中舒展的内裤（慢镜头专用，不做布料解算）。
用户 2026-10-17：布料解算的慢镜头里衣物“拧到一起像收缩了，让它舒展开”。改为：平铺内裤在水中随水流慢慢转动、漂移，
形变由程序逐帧计算，写成 PC2 点缓存，由 Mesh Cache 修改器读取：
  · 转动滞后：衣物绕竖直方向转动时，边缘比中心慢半拍（从中心向边缘延迟传播），换向时边缘从一侧扫到另一侧；
  · 边缘飘动：转得越快，边缘的波纹越明显，波纹从前缘传向后缘；
  · 水中起伏：低频慢波 + 细小褶皱，边缘比中心起伏大，腰带较挺；静态的轻微弯曲让面料不像平板。
路径 keys: [t, 方位角°, 半径 m, 高度 m, 偏航°, 俯仰°, 横滚°]，Blender 世界坐标（内桶轴 = z 轴）。衣物正面默认朝向 face 点（机位），
偏航为绕竖直轴（正值 = 俯视逆时针，与内桶正转同向）。
"""
import bpy, bmesh, math, struct
import numpy as np
from pathlib import Path
from mathutils import Matrix, Vector
import garments


def hermite(keys, ts):
    """关键帧三次 Hermite 插值（切线取相邻关键帧差分），两端之外保持端值。"""
    K = np.asarray(keys, float); T = K[:, 0]; V = K[:, 1:]; n = len(T)
    D = np.array([(V[min(i + 1, n - 1)] - V[max(i - 1, 0)]) / (T[min(i + 1, n - 1)] - T[max(i - 1, 0)]) for i in range(n)])
    out = np.empty((len(ts), V.shape[1]))
    for j, t in enumerate(ts):
        if t <= T[0]: out[j] = V[0]; continue
        if t >= T[-1]: out[j] = V[-1]; continue
        i = int(np.searchsorted(T, t) - 1); h = T[i + 1] - T[i]; u = (t - T[i]) / h
        out[j] = (2*u**3 - 3*u**2 + 1) * V[i] + (u**3 - 2*u**2 + u) * h * D[i] + (-2*u**3 + 3*u**2) * V[i + 1] + (u**3 - u**2) * h * D[i + 1]
    return out


def lag(x, fps, tau):
    """一阶滞后（面料对水流变化的响应慢半拍）。"""
    if tau <= 0: return x.copy()
    y = np.empty_like(x); y[0] = x[0]; a = 1 - math.exp(-1 / (fps * tau))
    for i in range(1, len(x)): y[i] = y[i - 1] + (x[i] - y[i - 1]) * a
    return y


def build(cfg, sc, out_dir):
    CL = cfg["cloth"]; FG = CL["float"]; FPS = sc.render.fps; NF = sc.frame_end
    out_dir = Path(out_dir); out_dir.mkdir(parents=True, exist_ok=True)
    face = np.array(FG["face"], float); ts = np.arange(NF) / FPS
    objs = []
    for gi, g in enumerate(CL["garments"]):
        s = g.get("scale", 0.46); rng = np.random.default_rng(g.get("seed", 11 + gi))
        bm = bmesh.new()
        idx = (garments.brief if g["type"] == "brief" else garments.sock)(bm, Matrix.Scale(s, 4) @ Matrix.Translation((0, 0.075, 0)))
        bm.faces.ensure_lookup_table()
        for f, k in zip(bm.faces, idx): f.material_index = k
        # 腿口边界由网格方格裁出、呈锯齿状 → 沿边界平滑（腰口那一圈本来就是光滑椭圆，不动）
        ytop = max(v.co.y for v in bm.verts); bnd = [v for v in bm.verts if v.is_boundary and v.co.y < ytop - 1e-5]
        for _ in range(FG.get("edge_smooth", 10)):
            new = {}
            for v in bnd:
                nb = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
                if len(nb) == 2: new[v] = v.co * 0.5 + (nb[0].co + nb[1].co) * 0.25
            for v, c in new.items(): v.co = c
        for v in bm.verts: v.co.z *= FG.get("open", 2.4)   # 水里的内裤前后片自然分开一些，有体积感（不是压扁的两层）
        name = f"FLOAT_{gi}"; me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free(); me.validate()
        for p in me.polygons: p.use_smooth = True
        me.materials.append(garments.knit(g["color"])); me.materials.append(garments.knit(g["color"], band=True))
        o = bpy.data.objects.new(name, me); sc.collection.objects.link(o)
        V0 = np.array([v.co[:] for v in me.vertices]); x0, y0, z0 = V0.T
        xm = np.abs(x0).max(); yc = (y0.max() + y0.min()) / 2; ym = (y0.max() - y0.min()) / 2
        rn = np.sqrt((x0 / xm) ** 2 + ((y0 - yc) / ym) ** 2)
        flex = 0.25 + 0.75 * np.clip(rn, 0, 1) ** 1.5
        flex[y0 > y0.max() - 3.2 * 0.13 * s / garments.RES["brief_r"]] *= 0.45   # 松紧腰带较挺

        # ---- 路径与朝向 ----
        Pk = hermite(g["path"], ts); az = np.radians(Pk[:, 0])
        pos = np.c_[Pk[:, 1] * np.cos(az), Pk[:, 1] * np.sin(az), Pk[:, 2]]
        Rs = []
        for i in range(NF):
            d = face[:2] - pos[i, :2]; d = d / np.linalg.norm(d)
            zl = Vector((d[0], d[1], 0.0)); yl = Vector((0, 0, 1.0)); xl = yl.cross(zl)
            Rb = Matrix((xl, yl, zl)).transposed()
            yaw, pitch, roll = np.radians(Pk[i, 3:6])
            Rs.append(Rb @ Matrix.Rotation(yaw, 3, "Y") @ Matrix.Rotation(pitch, 3, "X") @ Matrix.Rotation(roll, 3, "Z"))
        o.rotation_mode = "QUATERNION"; qp = None
        for i in range(NF):
            q = Rs[i].to_quaternion()
            if qp is not None and q.dot(qp) < 0: q.negate()
            qp = q; o.location = pos[i]; o.rotation_quaternion = q
            o.keyframe_insert("location", frame=i + 1); o.keyframe_insert("rotation_quaternion", frame=i + 1)
        # 局部角速度（相邻帧旋转差）
        W = np.zeros((NF, 3))
        for i in range(NF - 1):
            aa = (Rs[i].transposed() @ Rs[i + 1]).to_quaternion().to_axis_angle()
            W[i] = np.array(aa[0]) * aa[1] * FPS
        W[-1] = W[-2]
        tau = FG.get("response", 0.25); W = np.c_[[lag(W[:, k], FPS, tau) for k in range(3)]].T

        # ---- 逐帧形变 ----
        cy, cp, cf = FG.get("yaw_lag", 0.5), FG.get("pitch_lag", 0.3), FG.get("flutter", 0.008)
        dly = FG.get("edge_delay", 0.3)
        waves = [(a, 2 * math.pi / lam * math.cos(th), 2 * math.pi / lam * math.sin(th), om, rng.uniform(0, 2 * math.pi))
                 for a, lam, om in FG.get("waves", [[0.0045, 0.09, 1.2], [0.0035, 0.07, 1.6], [0.003, 0.11, 0.9], [0.0012, 0.035, 2.2], [0.001, 0.028, 2.6], [0.0008, 0.022, 3.0]])
                 for th in [rng.uniform(0, 2 * math.pi)]]
        static = sum(a * np.sin(kx * x0 + ky * y0 + ph) for a, kx, ky, _, ph in waves[:2]) * 0.8
        cup = FG.get("cup", -0.006) * (x0 / xm) ** 2   # 面料不是平板：两侧略向后弯
        ex = x0 * np.abs(x0) / xm; ey = (y0 - yc) * np.abs(y0 - yc) / ym
        dx = np.abs(x0) / xm; dy = np.abs(y0 - yc) / ym
        out = np.empty((NF, len(V0), 3), np.float32)
        for i, t in enumerate(ts):
            td_x = t - dly * dx; td_y = t - dly * dy
            wy = np.interp(td_x, ts, W[:, 1]); wx = np.interp(td_y, ts, W[:, 0])
            dz = cup + static
            dz = dz + cy * wy * ex          # 绕竖轴转：边缘滞后（慢半拍，从中心传到边缘）
            dz = dz - cp * wx * ey          # 俯仰：上下边滞后
            sp = np.interp(t, ts, W[:, 1]); kf = 2 * math.pi / FG.get("flutter_len", 0.045) * math.tanh(sp / 0.15)
            dz = dz + cf * abs(sp) * dx ** 1.5 * np.sin(kf * x0 - 2.4 * t)   # 边缘飘动：从前缘向后缘传
            dz = dz + flex * sum(a * np.sin(kx * x0 + ky * y0 - om * t + ph) for a, kx, ky, om, ph in waves)
            out[i] = np.c_[x0, y0, z0 + dz]
        fp = out_dir / f"{name}.pc2"
        with open(fp, "wb") as fh:
            fh.write(struct.pack("<12siiffi", b"POINTCACHE2\0", 1, len(V0), 1.0, 1.0, NF)); fh.write(out.astype("<f4").tobytes())
        mc = o.modifiers.new("float_cache", "MESH_CACHE"); mc.cache_format = "PC2"; mc.filepath = str(fp); mc.frame_start = 1.0
        sub = o.modifiers.new("smooth", "SUBSURF"); sub.levels = 0; sub.render_levels = 1
        sol = o.modifiers.new("thickness", "SOLIDIFY"); sol.thickness = 0.0007; sol.offset = 0
        # 检查：衣物离桶壁的距离（世界坐标最大半径）
        rmax, zr = 0.0, [9, -9]
        for i in range(int(FPS * 0.8), NF, 3):
            Mw = np.array(Rs[i]); Pw = out[i] @ Mw.T + pos[i]; rmax = max(rmax, np.hypot(Pw[:, 0], Pw[:, 1]).max())
            zr = [min(zr[0], Pw[:, 2].min()), max(zr[1], Pw[:, 2].max())]
        print(f"漂浮衣物 {name} {len(V0)} 顶点  宽 {2 * xm * 100:.1f}cm  最大半径 {rmax:.3f}  z {zr[0]:.3f}..{zr[1]:.3f}  |ω|max {np.abs(W[:, 1]).max():.2f}rad/s", flush=True)
        objs.append(o)
    return objs
