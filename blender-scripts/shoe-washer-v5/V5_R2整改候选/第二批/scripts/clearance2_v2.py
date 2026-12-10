#!/usr/bin/env python3
# R2 第二批实体检查 v2：clearance2.py 的整改版。原 clearance2.py 保留不动，本文件另存。
# 状态：2026-10-29 编写，待 Codex 复核。本文件只做过 AST 语法解析，从未导入或运行，没有任何计算结果。
#
# 相对原版（详见 ../clearance2_v2_修改说明_待Codex审核.md）：
#   - main 入口，仅导入不触发任何计算；默认 --mode check：留证 + 读模型 + 组件筛选自检，不扫描。
#   - 留证：实际解释器/版本、包元数据与实际导入版本、两个 GLB 与本脚本 SHA256、参数 hash、组件身份。
#   - 完整扫描需显式 --mode full 且提供复核过的 --selection-lock；各阶段原子落盘，
#     状态 running / complete / partial / failed / not_computed，半成品不会冒充完成。
#   - 窗口接触对截面线段做 X 裁剪（原版只筛顶点）；截面按 Z 缓存后旋转。
#   - None 不再默认 R=50；负位移截断前后都记录；每个位姿保存相交/包含/接触/距离状态。
#   - FCL 表面相交与实体包含分开判定；外层非闭合时记为不可判定，不算通过。
#   - C1 解析核对由实际组件包围盒导出；C5 端刷覆盖未实现，显式 not_computed。
#
# 用法：
#   python3 clearance2_v2.py --orig <原GLB> --cand <候选GLB> --out <输出目录> [--mode env|check|selftest|full] ...
#   env      只记录解释器、包元数据和文件 hash，不导入几何库、不读模型。
#   check    （默认）另外实际导入依赖、读两个模型、做组件筛选/身份/单位自检，写选择清单和锁候选，不扫描。
#   selftest 合成构型回归（独立/包含/相交/贴面/开口网格/窗口裁剪/截面闭合），不读模型。
#   full     按 --stages 分阶段计算；必须提供 --selection-lock，且与本次筛选逐项一致。
# 结果只是静态 / 离散位姿几何证据，不是清洗、力控、动态扫掠或量产验收。
import argparse, hashlib, importlib, importlib.metadata, json, logging, math, os, platform, signal, sys, tempfile, time, traceback
from datetime import datetime

np = None          # 延迟导入：仅 check / selftest / full 模式才导入 numpy / trimesh
trimesh = None

SCRIPT_VERSION = "clearance2_v2 草稿 2026-10-29（待 Codex 复核，未运行）"
PX, PY, BZ0 = -115.0, -40.0, 400.0     # 鞋轴心 XY、模型导出姿态 BZ：沿用原脚本，未独立核实
NOMINAL_R = 50.0                        # 刷毛尖面名义位置 R=50：沿用原脚本口径，未独立核实
MODELS = {"orig": "原V5", "cand": "R2候选"}
ALL_STAGES = ("c1", "c2", "c3", "c5", "c7", "conv")
PKGS = ("numpy", "trimesh", "python-fcl", "scipy", "shapely", "rtree", "networkx", "embreex", "manifold3d")
IMPORTS = ("numpy", "trimesh", "fcl", "scipy", "rtree", "shapely")
NOT_CLEAR = ("surface_intersect", "contained", "contact_within_tol", "clear_surface_but_containment_undeterminable", "error")
EPS = 1e-6
LOG = logging.getLogger("clearance2_v2")


class Interrupted(BaseException):
    pass


def _on_signal(signum, frame):
    raise Interrupted(f"收到信号 {signum}")


# ---------------------------------------------------------------- 角色与筛选
def _h(c, ax):
    return float(c.bounds[1][ax] - c.bounds[0][ax])


# 判据沿用原脚本，仅记录理由；“刚性件 / 刷毛”区分等语义未独立核实，靠 check 输出 + 人工复核 + 锁文件确认身份
FILTERS = {
    "coupling_h18_20": ("Z高≈18 或 ≈20（±2.5），沿用原 C1 判据；原收敛对照另用底Z>575，v2 统一用本判据并锁定组件ID",
                        lambda c: abs(_h(c, 2) - 18) < 2.5 or abs(_h(c, 2) - 20) < 2.5),
    "thin_above_598": ("Z厚<5 且 底Z>598，沿用原脚本",
                       lambda c: _h(c, 2) < 5 and c.bounds[0][2] > 598),
    "brush_rigid": ("Y厚<9.5 或 底Y>40 或 Z高<7，沿用原脚本对刷头刚性件的推断",
                    lambda c: _h(c, 1) < 9.5 or c.bounds[0][1] > 40 or _h(c, 2) < 7),
}
# 角色 = [(前缀, 侧, 过滤器, 是否必需)]；侧按节点名子串匹配，沿用原脚本
ROLES = {
    "slider":      [("B07", None, None, True)],
    "coupling":    [("B05", None, "coupling_h18_20", True)],
    "drip":        [("A04", None, "thin_above_598", True)],
    "shoe":        [("X01", None, None, True)],
    "brush_rigid": [("C05", "左", "brush_rigid", True), ("C11", "左", None, False)],
    "brush_group": [("C05", "左", None, True), ("C09", "左", None, False), ("C11", "左", None, False)],
    "arm":         [("D01", "左", None, True)],
    "partition":   [("D03", None, None, True)],
}
STAGE_ROLES = {"c1": ("slider",), "c2": ("shoe", "brush_rigid"), "c3": ("shoe", "brush_group", "arm"),
               "c5": ("shoe",), "c7": ("shoe", "arm", "partition"), "conv": ("slider", "coupling")}


# ---------------------------------------------------------------- 通用
def now():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def sha256_obj(obj):
    return hashlib.sha256(json.dumps(clean(obj), ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def clean(o):
    """转成可严格序列化的 JSON：numpy 标量/数组转原生，非有限浮点转字符串（不写 NaN）。"""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if np is not None:
        if isinstance(o, np.ndarray):
            return clean(o.tolist())
        if isinstance(o, np.bool_):
            return bool(o)
        if isinstance(o, np.integer):
            return int(o)
        if isinstance(o, np.floating):
            o = float(o)
    if isinstance(o, float) and not math.isfinite(o):
        return repr(o)
    return o


def atomic_json(path, obj):
    """同目录临时文件 → fsync → os.replace；中途失败不留半个文件。"""
    d = os.path.dirname(path)
    os.makedirs(d, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".tmp_", suffix=".json", dir=d)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(clean(obj), f, ensure_ascii=False, indent=1, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def frange(a, b, step, inclusive=True):
    n = int(math.floor((b - a) / step + 1e-9))
    xs = [round(a + i * step, 6) for i in range(n + 1)]
    if not inclusive and xs and xs[-1] >= b - 1e-9:
        xs.pop()
    return xs


def import_libs():
    global np, trimesh
    import numpy as _np
    import trimesh as _tm
    np, trimesh = _np, _tm


def I4():
    return np.eye(4)


def Tz(dz):
    T = np.eye(4); T[2, 3] = dz; return T


def Ty(dy):
    T = np.eye(4); T[1, 3] = dy; return T


def Rz(deg):
    """绕过 (PX, PY) 的 Z 轴旋转，与原脚本 rotation_matrix(θ, [0,0,1], [PX,PY,0]) 同向。"""
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    T = np.eye(4)
    T[:2, :2] = [[c, -s], [s, c]]
    T[0, 3] = PX - c * PX + s * PY
    T[1, 3] = PY - s * PX - c * PY
    return T


def apply_T(V, T):
    return V @ T[:3, :3].T + T[:3, 3]


def rot2(P, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    X = P - [PX, PY]
    return np.c_[c * X[:, 0] - s * X[:, 1], s * X[:, 0] + c * X[:, 1]] + [PX, PY]


# ---------------------------------------------------------------- 环境留证
def collect_env(deep):
    env = {"script_version": SCRIPT_VERSION, "python_executable": sys.executable, "python_version": sys.version,
           "platform": platform.platform(), "machine": platform.machine(), "argv": sys.argv, "cwd": os.getcwd(),
           "pid": os.getpid(), "time": now()}
    meta = {}
    for p in PKGS:
        try:
            meta[p] = importlib.metadata.version(p)
        except importlib.metadata.PackageNotFoundError:
            meta[p] = None
    env["package_metadata_versions"] = meta
    try:
        env["loadavg_snapshot"] = list(os.getloadavg())   # 仅快照，不作为资源许可依据
    except OSError:
        env["loadavg_snapshot"] = None
    if deep:
        imp = {}
        for mod in IMPORTS:
            try:
                m = importlib.import_module(mod)
                imp[mod] = {"ok": True, "version": getattr(m, "__version__", None), "file": getattr(m, "__file__", None)}
            except Exception as e:  # 只记录，不安装、不升级
                imp[mod] = {"ok": False, "error": f"{type(e).__name__}: {e}"}
        env["actual_imports"] = imp
    return env


# ---------------------------------------------------------------- 几何读入与组件记录
def load_nodes(glb):
    """逐节点保留（不再按名字合并），GLB 米 → mm，(x, y, z) → (x, −z, y) 使 Z 向上（行列式 +1）。"""
    sc = trimesh.load(glb, force="scene")
    nodes = []
    for node in sorted(sc.graph.nodes_geometry):
        T, g = sc.graph[node]
        m = sc.geometry[g].copy()
        m.apply_transform(T)
        v = np.asarray(m.vertices, dtype=float) * 1000.0
        m.vertices = np.c_[v[:, 0], -v[:, 2], v[:, 1]]
        nodes.append({"node": node, "key": node.replace("_", " "), "geometry": g, "mesh": m})
    return nodes


def geom_hash(m):
    h = hashlib.sha256()
    h.update(np.round(np.asarray(m.vertices, dtype=float), 6).astype("<f8").tobytes())
    h.update(np.asarray(m.faces).astype("<i8").tobytes())
    return h.hexdigest()


def comp_record(cid, mesh):
    v = np.asarray(mesh.vertices, dtype=float)
    finite = bool(len(v) and np.isfinite(v).all())
    wt, wc = bool(mesh.is_watertight), bool(mesh.is_winding_consistent)
    vol = float(mesh.volume) if (finite and wt and wc) else None
    info = {"id": cid, "faces": int(len(mesh.faces)), "vertices": int(len(v)), "finite": finite,
            "bounds": np.round(mesh.bounds, 4).tolist() if finite else None,
            "watertight": wt, "winding_consistent": wc, "volume_mm3": vol,
            "closed_solid": bool(wt and wc and vol is not None and vol > 0),
            "geom_sha256": geom_hash(mesh) if finite else None}
    return {"id": cid, "mesh": mesh, "bounds": np.asarray(mesh.bounds, dtype=float) if finite else None,
            "closed_solid": info["closed_solid"], "info": info}


def make_role(name, comps, errors=(), warnings=(), manifest=None):
    """角色 = 组件列表 + 拼接网格 + 拼接顶点（供包含检查一次性变换）。"""
    role = {"name": name, "comps": comps, "errors": list(errors), "warnings": list(warnings), "manifest": manifest or {}}
    if comps:
        role["mesh"] = trimesh.util.concatenate([c["mesh"] for c in comps])
        role["V"] = np.vstack([np.asarray(c["mesh"].vertices, dtype=float) for c in comps])
        sizes = [len(c["mesh"].vertices) for c in comps]
        role["starts"] = np.r_[0, np.cumsum(sizes)[:-1]].astype(int)
    return role


def merge_roles(name, *roles):
    comps = [dict(c, id=f"{r['name']}:{c['id']}") for r in roles for c in r["comps"]]
    return make_role(name, comps, errors=[e for r in roles for e in r["errors"]])


def select_role(nodes, name, spec, limits):
    comps, errors, warnings, parts, rejected = [], [], [], [], []
    for prefix, side, fname, required in spec:
        hits = [n for n in nodes if n["key"].startswith(prefix) and (side is None or side in n["key"])]
        parts.append({"prefix": prefix, "side": side, "filter": fname, "filter_reason": FILTERS[fname][0] if fname else None,
                      "required": required, "nodes": [n["node"] for n in hits]})
        if not hits:
            (errors if required else warnings).append(f"{prefix}{side or ''} 无匹配节点")
            continue
        n_pass = 0
        for n in hits:
            for k, c in enumerate(n["mesh"].split(only_watertight=False)):
                rec = comp_record(f"{n['node']}#{k}", c)
                if not rec["info"]["finite"] or rec["info"]["faces"] == 0:
                    errors.append(f"{rec['id']} 含非有限坐标或无面"); continue
                if fname and not FILTERS[fname][1](c):
                    rejected.append({"id": rec["id"], "bounds": rec["info"]["bounds"]}); continue
                if name == "coupling":   # 暴露原收敛对照判据（底Z>575）与 C1 判据是否一致
                    rec["info"]["原收敛判据_底Z>575"] = bool(c.bounds[0][2] > 575)
                comps.append(rec); n_pass += 1
        if n_pass == 0:
            (errors if required else warnings).append(f"{prefix}{side or ''} 筛选后为空（过滤器 {fname}）")
    lim = limits.get(name)
    if lim is not None and len(comps) > lim:
        errors.append(f"选中 {len(comps)} 个组件，超过上限 {lim}（疑似异常多选）")
    if not any(c["closed_solid"] for c in comps) and comps:
        warnings.append("无闭合实体组件：以本角色为外层的包含判定将不可判定")
    manifest = {"parts": parts, "components": [c["info"] for c in comps], "n_components": len(comps),
                "rejected_count": len(rejected), "rejected_sample": rejected[:20], "errors": errors, "warnings": warnings}
    return make_role(name, comps, errors, warnings, manifest)


def build_selection(nodes, params):
    keys = [n["key"] for n in nodes]
    dup = sorted({k for k in keys if keys.count(k) > 1})
    lo = np.min([n["mesh"].bounds[0] for n in nodes], axis=0)
    hi = np.max([n["mesh"].bounds[1] for n in nodes], axis=0)
    ext = float(np.max(hi - lo))
    unit_ok = 100.0 <= ext <= 3000.0
    roles = {name: select_role(nodes, name, spec, params["role_component_limits"]) for name, spec in ROLES.items()}
    scene = {"n_nodes": len(nodes), "duplicate_keys_after_underscore_replace": dup, "scene_bounds_mm": [lo.tolist(), hi.tolist()],
             "max_extent_mm": ext, "unit_check": "ok" if unit_ok else "fail：最大尺寸不在 100～3000 mm，疑似单位/坐标错误",
             "transform": "节点世界变换取自 scene.graph；GLB 米×1000 → mm；(x,y,z)→(x,−z,y)，Z 向上",
             "constants": {"PX": PX, "PY": PY, "BZ0": BZ0, "NOMINAL_R": NOMINAL_R, "来源": "沿用原脚本，未独立核实"}}
    if not unit_ok:
        for r in roles.values():
            r["errors"].append("场景单位自检失败")
    return roles, scene


def lock_view(selection):
    return {tag: {"glb_sha256": s["glb_sha256"],
                  "roles": {r: [[c["id"], c["geom_sha256"]] for c in v["components"]] for r, v in s["roles"].items()}}
            for tag, s in selection.items()}


# ---------------------------------------------------------------- 相交 / 包含 / 距离
def containment(A, B, Trel):
    """A 在 Trel 下进入 B 的坐标系。表面不相交时，连通组件要么整体在闭合外层内、要么整体在外，
    所以包围盒包含（必要条件）成立后用一个顶点做 contains 即可；外层非闭合时记为不可判定。"""
    out = {"a_in_b": [], "b_in_a": [], "undeterminable": []}
    for inner, outer, T, key in ((A, B, Trel, "a_in_b"), (B, A, np.linalg.inv(Trel), "b_in_a")):
        Vt = apply_T(inner["V"], T)
        lo = np.minimum.reduceat(Vt, inner["starts"], axis=0)
        hi = np.maximum.reduceat(Vt, inner["starts"], axis=0)
        for i, ci in enumerate(inner["comps"]):
            for co in outer["comps"]:
                olo, ohi = co["bounds"]
                if not (np.all(lo[i] >= olo - EPS) and np.all(hi[i] <= ohi + EPS)):
                    continue
                if not co["closed_solid"]:
                    out["undeterminable"].append(f"{ci['id']} 可能在 {co['id']} 内（外层非闭合实体）")
                    continue
                if bool(co["mesh"].contains(Vt[inner["starts"][i]][None, :])[0]):
                    out[key].append(f"{ci['id']} ⊂ {co['id']}")
    return out


class Pair:
    """a 动、b 定。两侧 FCL BVH 各建一次；每个位姿只设置相对变换 inv(Tb)·Ta。"""

    def __init__(self, a, b, tol):
        from trimesh.collision import CollisionManager
        self.a, self.b, self.tol = a, b, tol
        self.ma = CollisionManager(); self.ma.add_object("a", a["mesh"])
        self.mb = CollisionManager(); self.mb.add_object("b", b["mesh"])

    def query(self, Ta, Tb):
        try:
            Trel = np.linalg.inv(Tb) @ Ta
            self.ma.set_transform("a", Trel)
            hit = bool(self.ma.in_collision_other(self.mb))
            d = None if hit else float(self.ma.min_distance_other(self.mb))
            cont = None if hit else containment(self.a, self.b, Trel)
        except Exception as e:
            return {"state": "error", "error": f"{type(e).__name__}: {e}"}
        if hit:
            state = "surface_intersect"
        elif cont["a_in_b"] or cont["b_in_a"]:
            state = "contained"
        elif d <= self.tol:
            state = "contact_within_tol"         # 不相交但距离≤容差：单列，不并入相交或间隙
        elif cont["undeterminable"]:
            state = "clear_surface_but_containment_undeterminable"
        else:
            state = "clear"
        r = {"state": state, "surface_hit": hit, "distance_mm": d}   # 距离保留原始精度
        if cont and (cont["a_in_b"] or cont["b_in_a"] or cont["undeterminable"]):
            r["containment"] = {k: {"n": len(v), "sample": v[:3]} for k, v in cont.items() if v}
        return r


def count_states(rows):
    c = {}
    for r in rows:
        c[r["state"]] = c.get(r["state"], 0) + 1
    return c


def worst(rows, keys):
    """最差位姿：先看非 clear 状态，再看最小距离；返回原始记录。"""
    bad = [r for r in rows if r["state"] in NOT_CLEAR]
    if bad:
        return {"by": "non_clear_state", "n": len(bad), "first": {k: bad[0].get(k) for k in keys + ["state", "distance_mm"]}}
    d = [r for r in rows if r.get("distance_mm") is not None]
    if not d:
        return None
    m = min(d, key=lambda r: r["distance_mm"])
    return {"by": "min_distance", "pose": {k: m.get(k) for k in keys}, "distance_mm": m["distance_mm"], "state": m["state"]}


# ---------------------------------------------------------------- 40 mm 刷面窗口接触
def clip_segments_x(A, B, xlo, xhi):
    """线段 A→B 按 x∈[xlo, xhi] 裁剪（Liang–Barsky 一维）；两端都在窗口外但跨越窗口的线段也会保留截得部分。"""
    dx = B[:, 0] - A[:, 0]
    flat = np.abs(dx) < 1e-12
    inside = (A[:, 0] >= xlo) & (A[:, 0] <= xhi)
    with np.errstate(divide="ignore", invalid="ignore"):
        t0 = np.where(flat, 0.0, (xlo - A[:, 0]) / np.where(flat, 1.0, dx))
        t1 = np.where(flat, 1.0, (xhi - A[:, 0]) / np.where(flat, 1.0, dx))
    tmin = np.where(flat, 0.0, np.maximum(0.0, np.minimum(t0, t1)))
    tmax = np.where(flat, 1.0, np.minimum(1.0, np.maximum(t0, t1)))
    keep = np.where(flat, inside, tmin <= tmax)
    tmin, tmax = np.where(keep, tmin, 0.0), np.where(keep, tmax, 0.0)
    D = B - A
    return keep, A + D * tmin[:, None], A + D * tmax[:, None]


def normal_angle(d):
    """截面线段法向与 +Y（刷头来向）的夹角，度；>60° 视为掠射（与 path2 同口径）。"""
    n = math.hypot(d[0], d[1])
    return None if n < 1e-12 else math.degrees(math.acos(min(1.0, abs(d[0]) / n)))


class WindowCache:
    """截面与 θ 无关（绕 Z 轴旋转），按 Z 缓存截面线段，再对每个 θ 旋转并裁剪。"""

    def __init__(self, mesh, W):
        self.mesh, self.W, self.sections = mesh, W, {}

    def _section(self, z):
        k = round(float(z), 6)
        if k not in self.sections:
            s = self.mesh.section(plane_origin=[0, 0, k], plane_normal=[0, 0, 1])
            val = None
            if s is not None:
                A, B, poly = [], [], []
                for pi, line in enumerate(s.discrete):
                    L = np.asarray(line, dtype=float)[:, :2]
                    if len(L) >= 2:
                        A.append(L[:-1]); B.append(L[1:]); poly.append(np.full(len(L) - 1, pi))
                if A:
                    val = (np.vstack(A), np.vstack(B), np.concatenate(poly))
            self.sections[k] = val
        return self.sections[k]

    def contact(self, theta, bz):
        W = self.W
        hw = W["half_w"]
        layers, best = [], None
        for dz in np.linspace(W["z_lo"], W["z_hi"], W["n_layers"]):
            z = float(bz + dz)
            sec = self._section(z)
            if sec is None:
                layers.append({"z": z, "state": "no_section"}); continue
            A, B, poly = sec
            Ar, Br = rot2(A, theta), rot2(B, theta)
            keep, P0, P1 = clip_segments_x(Ar, Br, PX - hw, PX + hw)
            if not keep.any():
                layers.append({"z": z, "state": "no_window_contact"}); continue
            idx = np.flatnonzero(keep)
            ym = np.maximum(P0[idx, 1], P1[idx, 1])
            j = int(np.argmax(ym)); seg = idx[j]
            lay = {"z": z, "state": "contact", "R": float(ym[j] - PY),
                   "normal_angle_deg": normal_angle(Br[seg] - Ar[seg]),
                   "polylines_in_window": int(len(np.unique(poly[idx])))}
            layers.append(lay)
            if best is None or lay["R"] > best["R"]:
                best = lay
        return {"R": best["R"] if best else None,            # R 口径同原脚本：窗口内最外 +Y 点 − PY
                "best_layer_z": best["z"] if best else None,
                "normal_angle_deg": best["normal_angle_deg"] if best else None,
                "polylines_in_window": best["polylines_in_window"] if best else 0,
                "layers_contact": sum(1 for l in layers if l["state"] == "contact"), "layers_total": len(layers),
                "layers_no_contact_z": [round(l["z"], 3) for l in layers if l["state"] != "contact"]}


# ---------------------------------------------------------------- 阶段
def analytic_contact(mov, fix, band=0.5):
    """动件沿 Z 平移时顶面碰到定件底面的 BZ，由实际组件包围盒导出（不是常数）。"""
    top = max(c["bounds"][1][2] for c in mov["comps"])
    bot = min(c["bounds"][0][2] for c in fix["comps"])
    tops = [c for c in mov["comps"] if c["bounds"][1][2] >= top - band]
    bots = [c for c in fix["comps"] if c["bounds"][0][2] <= bot + band]
    a0 = np.min([c["bounds"][0][:2] for c in tops], axis=0); a1 = np.max([c["bounds"][1][:2] for c in tops], axis=0)
    b0 = np.min([c["bounds"][0][:2] for c in bots], axis=0); b1 = np.max([c["bounds"][1][:2] for c in bots], axis=0)
    ov = np.minimum(a1, b1) - np.maximum(a0, b0)
    return {"动件顶Z@BZ0": top, "定件底Z": bot, "接触BZ_包围盒估计": BZ0 + (bot - top),
            "顶面组件": [c["id"] for c in tops], "底面组件": [c["id"] for c in bots],
            "XY包围盒重叠mm": ov.tolist(), "XY包围盒重叠": bool((ov > 0).all()),
            "动件在定件下方@BZ0": bool(top <= bot),
            "假设": "沿 Z 纯平移；顶/底面为水平面；XY 包围盒重叠不等于实体投影重叠。仅作交叉核对，以 FCL 二分区间为准"}


def bisect_boundary(rows, q, tol):
    idx = next((i for i, r in enumerate(rows) if r["state"] != "clear"), None)
    if idx is None:
        return {"status": "not_reached", "note": "测试域内各采样位姿均为 clear；不代表测试域外或采样间连续通过"}
    if idx == 0:
        return {"status": "below_domain", "note": "测试域下端已非 clear，边界在域外，需扩大测试域"}
    lo, hi, hs, n = rows[idx - 1]["BZ"], rows[idx]["BZ"], rows[idx]["state"], 0
    while hi - lo > tol and n < 40:
        mid = 0.5 * (lo + hi); s = q(mid)["state"]; n += 1
        if s == "clear":
            lo = mid
        else:
            hi, hs = mid, s
    later = [r["BZ"] for r in rows[idx:] if r["state"] == "clear"]
    return {"status": "bracketed", "last_clear_BZ": lo, "first_non_clear_BZ": hi, "state_at_first_non_clear": hs,
            "bisect_queries": n, "bisect_tol": tol, "clear_again_after_first_non_clear": later[:10],
            "note": "二分假设区间内单调；clear_again 非空说明该假设不成立，需逐点看 rows"}


def stage_c1(ctx, tag):
    R, P, tol = ctx.roles[tag], ctx.params["c1"], ctx.params["tol"]["contact_mm"]
    slider, bzs = R["slider"], frange(P["bz_start"], P["bz_stop"], P["bz_step"])
    pairs, nc = {}, []
    for label, rname in (("滑架↔联轴器", "coupling"), ("滑架↔干区底板", "drip")):
        fix = R[rname]
        if fix["errors"]:
            pairs[label] = {"status": "not_computed", "reason": "；".join(fix["errors"])}
            nc.append(f"C1 {label}"); continue
        pr = Pair(slider, fix, tol)
        q = lambda bz, pr=pr: pr.query(Tz(bz - BZ0), I4())
        rows = [dict(BZ=bz, **q(bz)) for bz in bzs]
        b = bisect_boundary(rows, q, P["bisect_tol"])
        gap, stack = ctx.params["design_gap_mm"], ctx.params["tol_stack_mm"]
        if b["status"] == "bracketed" and gap is not None and stack is not None:
            usable = {"status": "computed_from_input_assumptions", "BZ": b["last_clear_BZ"] - gap - stack,
                      "design_gap_mm": gap, "tol_stack_mm": stack, "note": "设计间隙与公差链是输入假设，不是实测"}
        else:
            usable = {"status": "not_computed", "reason": "未给 --design-gap / --tol-stack 或边界未求得"}
            nc.append(f"C1 {label} 可用上限")
        pairs[label] = {"status": "complete", "test_domain": [P["bz_start"], P["bz_stop"], P["bz_step"]], "rows": rows,
                        "states": count_states(rows), "boundary": b, "analytic_bbox": analytic_contact(slider, fix),
                        "usable_limit": usable}
    done = [p for p in pairs.values() if p["status"] == "complete"]
    status = "complete" if len(done) == len(pairs) else ("partial" if done else "not_computed")
    return status, {"pairs": pairs, "not_computed_items": nc,
                    "headline": {k: (v.get("boundary") or v.get("reason")) for k, v in pairs.items()}}


def c1_upper(c1):
    """C1 二分得到的最小 last_clear_BZ（有可用上限时优先用可用上限）。"""
    if not c1:
        return None, "C1 未完成"
    vals = []
    for label, p in c1["pairs"].items():
        if p.get("status") != "complete" or p["boundary"]["status"] != "bracketed":
            continue
        u = p["usable_limit"]
        vals.append((u["BZ"], f"{label} 可用上限（输入假设）") if u["status"].startswith("computed") else
                    (p["boundary"]["last_clear_BZ"], f"{label} 几何 last_clear_BZ（未扣设计间隙/公差）"))
    return min(vals) if vals else (None, "C1 未求得边界")


def stage_c2(ctx, tag):
    R, P, tol = ctx.roles[tag], ctx.params["c2"], ctx.params["tol"]["contact_mm"]
    bz_list, src = list(P["bz_list"]), "未加入"
    if P["add_bz_hi_from_c1"]:
        hi, src = c1_upper(ctx.result(tag, "c1"))
        if hi is not None:
            bz_list.append(round(hi, 4))
    wc, pr = WindowCache(R["shoe"]["mesh"], ctx.params["window"]), Pair(R["brush_rigid"], R["shoe"], tol)
    rows = []
    for bz in bz_list:
        for th in frange(-180, 180, P["theta_step"], inclusive=False):
            w = wc.contact(th, bz)
            if w["R"] is None:
                rows.append({"BZ": bz, "θ": th, "state": "no_window_contact", "window": w}); continue
            dY = w["R"] - NOMINAL_R
            rows.append(dict({"BZ": bz, "θ": th, "R窗口": w["R"], "dY": dY, "window": w},
                             **pr.query(Ty(dY) @ Tz(bz - BZ0), Rz(th))))
    queried = [r for r in rows if r["state"] != "no_window_contact"]
    nc = [] if queried else ["C2 全部位姿窗口内无鞋面，未做刚性件查询"]
    return ("complete" if queried else "not_computed"), {
        "test_domain": {"BZ": bz_list, "bz_hi_source": src, "theta_step": P["theta_step"]},
        "rows": rows, "states": count_states(rows), "n_poses": len(rows), "n_queried": len(queried),
        "worst": worst(queried, ["BZ", "θ", "R窗口"]), "not_computed_items": nc,
        "note": "有限位姿；不是连续扫掠。刷毛尖面按窗口 R 平移是原脚本的贴合假设，未建刷毛变形"}


def stage_c3(ctx, tag):
    R, P, tol = ctx.roles[tag], ctx.params["c3"], ctx.params["tol"]["contact_mm"]
    wc, pr = WindowCache(R["shoe"]["mesh"], ctx.params["window"]), Pair(R["brush_group"], R["arm"], tol)
    ths = frange(P["theta_start"], P["theta_stop"], P["theta_step"])
    rows, table = [], {}
    for bz in P["bz_list"]:
        wins = {th: wc.contact(th, bz) for th in ths}
        for back in P["back_list"]:
            sub = []
            for th in ths:
                w = wins[th]
                base = {"BZ": bz, "后退": back, "θ": th, "R窗口": w["R"]}
                if w["R"] is None:
                    if P["none_policy"] == "skip":
                        sub.append(dict(base, state="no_window_contact", pose_source="跳过（窗口无鞋面）")); continue
                    raw, how = 0.0, "名义R=50（原脚本默认，非贴合姿态；显式 --c3-none-policy nominal50）"
                else:
                    raw, how = w["R"] - NOMINAL_R, "窗口接触"
                applied = max(raw, 0.0) if P["clamp_negative"] else raw
                q = pr.query(Ty(applied + back) @ Tz(bz - BZ0), Rz(th))
                sub.append(dict(base, dY_raw=raw, dY_applied=applied, clamped=applied != raw, pose_source=how, **q))
            rows += sub
            queried = [r for r in sub if r["state"] != "no_window_contact"]
            table[f"BZ{bz}_后退{back}"] = {"states": count_states(sub), "n_queried": len(queried),
                                          "n_clamped": sum(1 for r in queried if r["clamped"]),
                                          "worst": worst(queried, ["BZ", "后退", "θ", "R窗口", "dY_raw", "dY_applied"])}
    queried = [r for r in rows if r["state"] != "no_window_contact"]
    return ("complete" if queried else "not_computed"), {
        "test_domain": {"BZ": P["bz_list"], "后退": P["back_list"], "θ": [P["theta_start"], P["theta_stop"], P["theta_step"]],
                        "none_policy": P["none_policy"], "clamp_negative": P["clamp_negative"]},
        "table": table, "rows": rows, "not_computed_items": [] if queried else ["C3 无可查询位姿"],
        "note": "BZ 与 θ 为抽样测试域，不覆盖全部有效路径；负位移截断前后都已记录"}


def stage_c5(ctx, tag):
    shoe = ctx.roles[tag]["shoe"]["mesh"]
    V = np.asarray(shoe.vertices)
    apex = V[int(np.argmax(V[:, 2]))]
    hi, src = c1_upper(ctx.result(tag, "c1"))
    items = {"鞋最高点Z": float(apex[2]), "最高点坐标": apex.tolist(),
             "最高点距轴心XY": float(math.hypot(apex[0] - PX, apex[1] - PY)), "来源": "实际 X01 网格（示意鞋，非实鞋）",
             "BZ上限_引自C1": {"BZ": hi, "source": src},
             "端刷有效接触与鞋尖覆盖": {"status": "not_computed",
                                "reason": "未定义 M7 C 形端刷组件身份、刷毛有效长度/柔性变形与覆盖判据；v2 不再用 507/527 常数代替"}}
    return "partial", {"items": items, "not_computed_items": ["C5 端刷有效接触与鞋尖覆盖"]}


def stage_c7(ctx, tag):
    R, P, tol = ctx.roles[tag], ctx.params["c7"], ctx.params["tol"]["contact_mm"]
    pr = Pair(merge_roles("shoe+arm", R["shoe"], R["arm"]), R["partition"], tol)
    rows = [dict({"θ": th}, **pr.query(Rz(th), I4())) for th in frange(0, 360, P["theta_step"], inclusive=False)]
    return "complete", {"test_domain": {"theta_step": P["theta_step"]}, "rows": rows, "states": count_states(rows),
                        "worst": worst(rows, ["θ"]), "note": "离散角度采样，未做连续旋转扫掠", "not_computed_items": []}


def stage_conv(ctx, tag):
    R, P, tol = ctx.roles[tag], ctx.params["conv"], ctx.params["tol"]["contact_mm"]
    c1 = ctx.result(tag, "c1")
    b = (((c1 or {}).get("pairs") or {}).get("滑架↔联轴器") or {}).get("boundary") or {}
    if b.get("status") != "bracketed":
        return "not_computed", {"reason": "C1 滑架↔联轴器 边界未求得，不回退到常数 BZ", "not_computed_items": ["收敛对照"]}
    bz = b["last_clear_BZ"] - P["offset_below_contact"]
    slider, coup = R["slider"], R["coupling"]          # 与 C1 同一锁定组件
    fcl = Pair(slider, coup, tol).query(Tz(bz - BZ0), I4())
    res = {"BZ": bz, "BZ来源": f"C1 last_clear_BZ − {P['offset_below_contact']}", "coupling_ids": [c["id"] for c in coup["comps"]],
           "FCL": fcl}
    if not all(c["closed_solid"] for c in coup["comps"]):
        res["signed_distance"] = {"status": "not_computed", "reason": "联轴器组件不全是闭合实体，带符号距离无可靠内外语义"}
        res["not_computed_items"] = ["收敛对照 带符号距离"]
        return "partial", res
    rows, area = [], float(slider["mesh"].area)
    for sp in P["spacings"]:
        n_req = int(max(area / sp ** 2, P["min_points"]))
        p, _ = trimesh.sample.sample_surface_even(slider["mesh"], n_req, seed=P["seed"])
        p = np.asarray(p, dtype=float) + [0.0, 0.0, bz - BZ0]
        sd = trimesh.proximity.signed_distance(coup["mesh"], p)
        rows.append({"请求采样间距mm": sp, "请求点数": n_req, "实际点数": int(len(p)), "采样法间隙mm": float(-np.max(sd))})
    res["signed_distance"] = {"status": "complete", "rows": rows,
                              "note": "单侧采样；间距只是请求参数，实际点数可能更少；不是误差上界"}
    res["not_computed_items"] = []
    return "complete", res


STAGE_FUNCS = {"c1": stage_c1, "c2": stage_c2, "c3": stage_c3, "c5": stage_c5, "c7": stage_c7, "conv": stage_conv}


# ---------------------------------------------------------------- 阶段运行与落盘
class Ctx:
    def __init__(self, out, params, roles, hashes, resume):
        self.out, self.params, self.roles, self.hashes, self.resume = out, params, roles, hashes, resume
        self.records = {}

    def result(self, tag, stage):
        rec = self.records.get((tag, stage))
        return rec["result"] if rec and rec["status"] in ("complete", "partial") else None

    def run(self, tag, stage, missing_roles):
        path = os.path.join(self.out, "stages", tag, f"{stage}.json")
        up = self.records.get((tag, "c1")) if stage in ("c2", "c5", "conv") else None
        ih = {"code": self.hashes["code"], "glb": self.hashes[tag], "params": self.hashes["params"],
              "selection": self.hashes["selection"][tag], "upstream_c1": sha256_obj(up) if up else None}
        if self.resume and os.path.exists(path):
            try:
                with open(path, encoding="utf-8") as f:
                    prev = json.load(f)
            except (OSError, ValueError):
                prev = None
            if prev and prev.get("status") == "complete" and prev.get("input_hashes") == clean(ih):
                LOG.info("%s/%s 复用已完成且输入一致的结果", tag, stage)
                prev["reused"] = True
                self.records[(tag, stage)] = prev
                return prev
        base = {"model": tag, "model_name": MODELS[tag], "stage": stage, "input_hashes": ih, "started": now()}
        if missing_roles:
            rec = dict(base, status="not_computed", reason=f"所需角色筛选失败：{missing_roles}", finished=now())
            atomic_json(path, rec); self.records[(tag, stage)] = rec
            return rec
        atomic_json(path, dict(base, status="running"))
        LOG.info("开始 %s/%s", tag, stage)
        t0 = time.time()
        try:
            status, result = STAGE_FUNCS[stage](self, tag)
            rec = dict(base, status=status, result=result, finished=now(), elapsed_s=round(time.time() - t0, 1))
        except Interrupted as e:
            atomic_json(path, dict(base, status="failed", error=f"中断：{e}", finished=now()))
            raise
        except Exception as e:
            rec = dict(base, status="failed", error=f"{type(e).__name__}: {e}", traceback=traceback.format_exc(), finished=now())
        atomic_json(path, rec)
        rec = clean(rec)
        self.records[(tag, stage)] = rec
        LOG.info("结束 %s/%s：%s", tag, stage, rec["status"])
        return rec


# ---------------------------------------------------------------- 合成构型回归（selftest）
def selftest(tol):
    from trimesh.creation import box
    cases = []

    def role(name, *meshes):
        return make_role(name, [comp_record(f"{name}#{i}", m) for i, m in enumerate(meshes)])

    def Tx(x):
        T = np.eye(4); T[0, 3] = x; return T

    big = role("big", box(extents=[100, 100, 100]))
    b = box(extents=[100, 100, 100])
    open_big = role("open_big", trimesh.Trimesh(vertices=b.vertices, faces=b.faces[2:], process=False))
    for name, outer, x, expect in (("独立 间隙25", big, 80.0, {"clear"}),
                                   ("小块完全在内", big, 0.0, {"contained"}),
                                   ("跨越表面相交", big, 50.0, {"surface_intersect"}),
                                   ("贴面 距离0", big, 55.0, {"surface_intersect", "contact_within_tol"}),
                                   ("开口外层包住小块", open_big, 0.0, {"clear_surface_but_containment_undeterminable"})):
        small = role("small", box(extents=[10, 10, 10]))
        r = Pair(small, outer, tol).query(Tx(x), I4())
        cases.append({"case": name, "expect": sorted(expect), "actual": r, "pass": r["state"] in expect})
    # 窗口裁剪：矩形截面四角都在 ±20 窗口外，顶边 y=PY+30 横跨窗口；原版只筛顶点会得 None
    shoe = box(extents=[100, 60, 200], transform=Tx(PX) @ Ty(PY) @ Tz(400))
    w = WindowCache(shoe, {"half_w": 20.0, "z_lo": 0.0, "z_hi": 0.0, "n_layers": 1}).contact(0.0, 400.0)
    cases.append({"case": "窗口裁剪 端点在窗口外", "expect": "R≈30", "actual": w,
                  "pass": w["R"] is not None and abs(w["R"] - 30.0) < 1e-6})
    sec = WindowCache(shoe, {})._section(400.0)
    per = float(np.sum(np.linalg.norm(sec[1] - sec[0], axis=1))) if sec else None
    cases.append({"case": "截面闭合（周长=320）", "expect": 320.0, "actual": per,
                  "pass": per is not None and abs(per - 320.0) < 1e-6})
    return cases


# ---------------------------------------------------------------- 主流程
def build_params(a):
    p = {"c1": {"bz_start": 500.0, "bz_stop": 531.0, "bz_step": 0.25, "bisect_tol": 0.01},
         "c2": {"bz_list": [300, 340, 380, 420, 460, 500], "theta_step": 15, "add_bz_hi_from_c1": True},
         "c3": {"bz_list": [300, 362, 400, 417, 430], "back_list": [0, 30, 45], "theta_start": 120, "theta_stop": 240,
                "theta_step": 2, "none_policy": a.c3_none_policy, "clamp_negative": not a.c3_no_clamp},
         "c7": {"theta_step": 5},
         "conv": {"spacings": [4.0, 2.0, 1.0, 0.5], "min_points": 300, "seed": 3, "offset_below_contact": 5.0},
         "window": {"half_w": 20.0, "z_lo": -26.0, "z_hi": 26.0, "n_layers": 7},
         "tol": {"contact_mm": 1e-3},
         "design_gap_mm": a.design_gap, "tol_stack_mm": a.tol_stack,
         # 过滤后组件数上限：超过即判为异常多选。数值为待复核的保守猜测
         "role_component_limits": {"coupling": 4, "drip": 4, "brush_rigid": 64},
         "quick": bool(a.quick)}
    if a.quick:   # 仅供小样本验证，结果必须标注 quick
        p["c1"]["bz_step"] = 1.0
        p["c2"]["theta_step"] = 45
        p["c3"].update(theta_step=10, back_list=[0])
        p["c7"]["theta_step"] = 30
        p["conv"]["spacings"] = [4.0, 2.0]
    return p


def plan_counts(p, stages):
    c = {}
    if "c1" in stages:
        c["c1 位姿查询(两对)"] = 2 * len(frange(p["c1"]["bz_start"], p["c1"]["bz_stop"], p["c1"]["bz_step"]))
        c["c1 二分查询上限(每对)"] = 40
    if "c2" in stages:
        c["c2 位姿上限"] = (len(p["c2"]["bz_list"]) + 1) * len(frange(-180, 180, p["c2"]["theta_step"], inclusive=False))
    if "c3" in stages:
        c["c3 位姿上限"] = len(p["c3"]["bz_list"]) * len(p["c3"]["back_list"]) * len(
            frange(p["c3"]["theta_start"], p["c3"]["theta_stop"], p["c3"]["theta_step"]))
    if "c7" in stages:
        c["c7 位姿"] = len(frange(0, 360, p["c7"]["theta_step"], inclusive=False))
    if "conv" in stages:
        c["conv 带符号距离调用"] = len(p["conv"]["spacings"])
    c["说明"] = ("每个位姿 = FCL 相交 1 次 + 未相交时距离 1 次 + 包围盒满足时 contains；截面按 Z 缓存（每 BZ 至多 "
               f"{p['window']['n_layers']} 次）。以上为每个模型的数量；耗时与峰值内存未测")
    return c


def validate_inputs(a):
    for k in ("orig", "cand"):
        f = getattr(a, k)
        if not f:
            raise SystemExit(f"--{k} 必填")
        if not os.path.isfile(f) or os.path.getsize(f) == 0 or not f.lower().endswith(".glb"):
            raise SystemExit(f"--{k} 不是非空 .glb 文件：{f}")


def validate_out(out, create, inputs):
    out = os.path.abspath(out)
    if os.path.exists(out) and not os.path.isdir(out):
        raise SystemExit(f"输出路径不是目录：{out}")
    if not os.path.exists(out):
        if not create:
            raise SystemExit(f"输出目录不存在：{out}；确认后加 --create-out")
        if not os.path.isdir(os.path.dirname(out)):
            raise SystemExit(f"输出目录的上级不存在：{os.path.dirname(out)}")
        os.makedirs(out)
    for f in inputs:
        if f and os.path.dirname(os.path.abspath(f)) == out:
            raise SystemExit("输出目录不能与模型所在目录相同")
    fd, tmp = tempfile.mkstemp(dir=out, prefix=".probe_")
    os.close(fd); os.unlink(tmp)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="R2 第二批实体检查 v2（默认 check 模式，不扫描）")
    ap.add_argument("--orig"); ap.add_argument("--cand")
    ap.add_argument("--out", required=True)
    ap.add_argument("--create-out", action="store_true")
    ap.add_argument("--mode", choices=("env", "check", "selftest", "full"), default="check")
    ap.add_argument("--stages", default=",".join(ALL_STAGES))
    ap.add_argument("--models", default="orig,cand")
    ap.add_argument("--selection-lock")
    ap.add_argument("--allow-partial-roles", action="store_true", help="角色筛选失败时相关阶段记 not_computed 而不是整体中止")
    ap.add_argument("--resume", action="store_true", help="仅复用 complete 且代码/模型/参数/选择/上游 hash 全一致的阶段")
    ap.add_argument("--quick", action="store_true")
    ap.add_argument("--design-gap", type=float); ap.add_argument("--tol-stack", type=float)
    ap.add_argument("--c3-none-policy", choices=("skip", "nominal50"), default="skip")
    ap.add_argument("--c3-no-clamp", action="store_true")
    a = ap.parse_args(argv)

    stages = [s for s in a.stages.split(",") if s]
    models = [m for m in a.models.split(",") if m]
    if set(stages) - set(ALL_STAGES) or set(models) - set(MODELS) or not models:
        raise SystemExit(f"--stages 只能取 {ALL_STAGES}，--models 只能取 {tuple(MODELS)}")
    if a.mode != "selftest":
        validate_inputs(a)
    out = validate_out(a.out, a.create_out, [a.orig, a.cand])

    LOG.setLevel(logging.INFO)
    fh = logging.FileHandler(os.path.join(out, "clearance2_v2.log"), encoding="utf-8")
    fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
    LOG.addHandler(fh); LOG.addHandler(logging.StreamHandler(sys.stderr))
    signal.signal(signal.SIGTERM, _on_signal); signal.signal(signal.SIGINT, _on_signal)

    params = build_params(a)
    summary = {"script_version": SCRIPT_VERSION, "mode": a.mode, "started": now(), "status": "running",
               "boundary": "静态/离散位姿几何证据；不是清洗、力控、动态扫掠或量产验收；未计算项不得视为通过"}
    summary_path = os.path.join(out, "clearance2_v2_summary.json")
    code = 1
    try:
        atomic_json(summary_path, summary)
        env = collect_env(deep=a.mode != "env")
        hashes = {"code": sha256_file(os.path.abspath(__file__)), "params": sha256_obj(params)}
        if a.mode != "selftest":
            hashes.update(orig=sha256_file(a.orig), cand=sha256_file(a.cand))
        atomic_json(os.path.join(out, "clearance2_v2_env.json"),
                    {"env": env, "inputs": {"orig": a.orig and os.path.abspath(a.orig), "cand": a.cand and os.path.abspath(a.cand)},
                     "hashes": hashes, "params": params, "stages": stages, "models": models})
        if a.mode == "env":
            summary["status"] = "complete_env_only"; code = 0
            return code
        bad = [m for m in ("numpy", "trimesh", "fcl") if not env["actual_imports"][m]["ok"]]
        if bad:
            summary.update(status="failed", error=f"依赖无法导入：{bad}（本脚本不安装/升级）"); code = 2
            return code
        import_libs()
        if a.mode == "selftest":
            cases = selftest(params["tol"]["contact_mm"])
            atomic_json(os.path.join(out, "selftest.json"), {"cases": cases, "note": "库行为回归；通过不代表真实模型通过"})
            summary.update(status="complete_selftest", selftest_pass=all(c["pass"] for c in cases))
            code = 0 if summary["selftest_pass"] else 4
            return code

        # check / full：读模型、筛选、身份留证
        roles, selection = {}, {}
        for tag in models:
            LOG.info("读入 %s", tag)
            nodes = load_nodes(getattr(a, tag))
            r, scene = build_selection(nodes, params)
            roles[tag] = r
            selection[tag] = {"glb": os.path.abspath(getattr(a, tag)), "glb_sha256": hashes[tag], "scene": scene,
                              "roles": {k: v["manifest"] for k, v in r.items()}}
            del nodes
        lock = lock_view(selection)
        hashes["selection"] = {tag: sha256_obj(lock[tag]) for tag in models}
        atomic_json(os.path.join(out, "selection_manifest.json"), {"models": selection, "time": now()})
        atomic_json(os.path.join(out, "selection_lock_candidate.json"),
                    {"note": "人工/Codex 复核 selection_manifest 后，可将本文件复制为锁文件，full 模式逐项比对", "lock": lock})
        atomic_json(os.path.join(out, "plan.json"), {"stages": stages, "models": models, "counts": plan_counts(params, stages)})
        needed = set(r for s in stages for r in STAGE_ROLES[s]) | ({"coupling", "drip"} if "c1" in stages else set())
        role_err = {tag: {k: v["errors"] for k, v in roles[tag].items() if v["errors"] and k in needed} for tag in models}
        role_err = {t: e for t, e in role_err.items() if e}
        summary["role_errors"] = role_err
        if a.mode == "check":
            summary["status"] = "check_failed" if role_err else "check_complete_no_scan"
            code = 2 if role_err else 0
            return code

        # full
        if not a.selection_lock:
            summary.update(status="failed", error="full 模式必须提供 --selection-lock"); code = 3
            return code
        with open(a.selection_lock, encoding="utf-8") as f:
            locked = json.load(f).get("lock", {})
        mism = [t for t in models if locked.get(t) != clean(lock[t])]
        if mism:
            summary.update(status="failed", error=f"组件选择与锁文件不一致：{mism}"); code = 3
            return code
        if role_err and not a.allow_partial_roles:
            summary.update(status="failed", error="角色筛选有错误；如确认只算其余部分，加 --allow-partial-roles"); code = 2
            return code
        ctx = Ctx(out, params, roles, hashes, a.resume)
        recs = {}
        for tag in models:
            for s in [x for x in ALL_STAGES if x in stages]:
                miss = [r for r in STAGE_ROLES[s] if roles[tag][r]["errors"]]
                rec = ctx.run(tag, s, miss)
                recs[f"{tag}/{s}"] = {"status": rec["status"], "reused": rec.get("reused", False),
                                      "error": rec.get("error"), "reason": rec.get("reason"),
                                      "not_computed_items": (rec.get("result") or {}).get("not_computed_items", [])}
        summary["stages"] = recs
        st = {v["status"] for v in recs.values()}
        summary["status"] = "complete" if st == {"complete"} else ("failed" if "failed" in st else "incomplete")
        summary["quick"] = params["quick"]
        code = 0 if summary["status"] == "complete" else 4
        return code
    except Interrupted as e:
        summary.update(status="failed", error=f"中断：{e}"); code = 130
        return code
    except Exception as e:
        summary.update(status="failed", error=f"{type(e).__name__}: {e}", traceback=traceback.format_exc()); code = 1
        return code
    finally:
        summary["finished"] = now()
        summary["exit_code"] = code
        atomic_json(summary_path, summary)


if __name__ == "__main__":
    sys.exit(main())
