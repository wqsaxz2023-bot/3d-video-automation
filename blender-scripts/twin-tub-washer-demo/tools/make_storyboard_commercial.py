#!/usr/bin/env python3
"""商业短视频（30 秒）3D 分镜生成器：同一套镜头/动作，按画幅分别计算机位、产品大小与位置。

输出（均为新文件，不改既有 storyboard*.json）：
  web/config/storyboard_commercial_v916.json   竖屏 9:16（1080×1920）
  web/config/storyboard_commercial_h169.json   横屏 16:9（1920×1080）
  build/commercial/shots_manifest.json          每个镜头在 3D 时间轴中的区间 + 成片时长，供逐镜头渲染与 Remotion 剪辑

设计：
- 每个镜头在 3D 时间轴上独占一段 [start, start + 成片时长 + HANDLE)，多出的 HANDLE 秒供 Remotion 交叉淡化；
- 镜头参数用 目标点 + 方位角/仰角/距离 + 画面可见高度 描述，竖屏/横屏各给可见高度与产品在画面中的偏移；
- 引擎在竖屏时会把 fov 当作“水平视场”换算，这里预先反算，保证最终竖直视场等于设计值；
- 字幕、标注都交给 Remotion；3D 引擎只导出标注锚点的逐帧屏幕坐标（exportAnchors）。
- 不显示温度数字（未经确认）；不使用气泡/密集水珠（用户 2026-10-16 要求）。
"""
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FPS = 30
HANDLE = 0.5  # 秒

# 机位关键帧：t 为镜头内局部时间（秒）
def K(t, target, az, el, dist, vh_l, vh_p, off_l=(0, 0), off_p=(0, 0), ease="inOut"):
    return dict(t=t, target=target, az=az, el=el, dist=dist, vh={"h169": vh_l, "v916": vh_p}, off={"h169": off_l, "v916": off_p}, ease=ease)

HERO = [0, 0.335, 0]
DOOR_U = [0, 0.494, 0.171]   # 上门玻璃中心（世界坐标）

SHOTS = [
    dict(id="S01", name="钩子·整机", c=2.8, cam=[
        K(0, HERO, 32, 8, 2.05, 0.98, 1.28, (-0.17, 0), (0, -0.05)),
        K(3.3, HERO, 21, 10, 1.82, 0.93, 1.22, (-0.17, 0), (0, -0.05), "out")]),
    dict(id="S02", name="上下双筒开门", c=3.6, cam=[
        K(0, [-0.10, 0.335, 0.08], 29, 9, 2.0, 0.98, 1.26, (-0.13, 0), (0, -0.06)),
        K(4.1, [-0.10, 0.34, 0.08], 24, 8, 1.80, 0.93, 1.20, (-0.13, 0), (0, -0.06), "linear")]),
    dict(id="S03", name="不锈钢内桶特写", c=3.2, cam=[
        K(0, [-0.01, 0.495, 0.12], 25.3, 7.2, 1.04, 0.52, 0.74, (-0.09, 0), (0, 0)),
        K(3.7, [-0.015, 0.50, -0.05], 16.8, 5.1, 0.50, 0.30, 0.42, (-0.07, 0), (0, 0))]),
    dict(id="S04", name="门上控制面板", c=3.0, cam=[
        K(0, DOOR_U, 17, 6, 0.66, 0.34, 0.52, (-0.14, 0), (0, 0)),
        K(0.9, DOOR_U, 9, 3.6, 0.37, 0.185, 0.29, (-0.14, 0), (0, 0)),
        K(3.5, DOOR_U, 8, 3.4, 0.345, 0.175, 0.275, (-0.14, 0), (0, 0), "linear")]),
    dict(id="S05", name="滚筒洗涤", c=3.0, cam=[
        K(0, [0, 0.49, 0.06], 6.2, 1.9, 0.93, 0.46, 0.64, (-0.12, 0), (0, 0)),
        K(3.5, [0, 0.495, 0.06], 5.0, 1.6, 0.85, 0.43, 0.60, (-0.12, 0), (0, 0), "linear")]),
    dict(id="S06", name="脱水", c=2.6, cam=[
        K(0, [0, 0.497, 0.06], 13, 4, 0.86, 0.43, 0.60, (-0.12, 0), (0, 0)),
        K(3.1, [0, 0.50, 0.06], 9, 3, 0.78, 0.40, 0.56, (-0.12, 0), (0, 0), "linear")]),
    dict(id="S07", name="加热洗·巴氏除菌", c=3.0, cam=[
        K(0, [0, 0.43, -0.03], 15, 17, 0.88, 0.56, 0.64, (-0.08, 0), (0, 0)),
        K(3.5, [0, 0.43, -0.03], 12, 16, 0.82, 0.53, 0.60, (-0.08, 0), (0, 0), "linear")]),
    dict(id="S08", name="热风烘干", c=3.2, cam=[
        K(0, [0, 0.53, 0.02], 30, 27, 1.06, 0.52, 0.76, (-0.10, 0), (0, 0)),
        K(3.7, [0, 0.53, 0.02], 25, 25, 0.98, 0.49, 0.72, (-0.10, 0), (0, 0), "linear")]),
    dict(id="S09", name="适用说明", c=2.6, cam=[
        K(0, HERO, -30, 11, 2.0, 0.98, 1.66, (-0.20, 0), (0, 0.16)),
        K(3.1, HERO, -20, 10, 1.88, 0.95, 1.60, (-0.20, 0), (0, 0.16), "linear")]),
    dict(id="S10", name="收尾·行动", c=3.0, cam=[
        K(0, HERO, 14, 7, 1.95, 0.98, 1.66, (-0.18, 0), (0, 0.04)),
        K(3.5, HERO, 6, 6, 1.78, 0.93, 1.60, (-0.18, 0), (0, 0.04), "out")]),
]

# Remotion 交叉淡化（镜头 k → k+1 的帧数；0 = 硬切）
TRANSITIONS = {"S01": 8, "S02": 8, "S03": 8, "S04": 8, "S05": 0, "S06": 8, "S07": 8, "S08": 10, "S09": 10}

ASPECT = {"v916": 1080 / 1920, "h169": 1920 / 1080}


def v_add(a, b, k=1.0):
    return [a[i] + b[i] * k for i in range(3)]


def norm(v):
    L = math.sqrt(sum(x * x for x in v)); return [x / L for x in v]


def cross(a, b):
    return [a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0]]


def cam_key(k, aspect_id, t_abs):
    az, el = math.radians(k["az"]), math.radians(k["el"])
    d = [math.sin(az) * math.cos(el), math.sin(el), math.cos(az) * math.cos(el)]
    tgt = list(k["target"]); pos = v_add(tgt, d, k["dist"])
    vh = k["vh"][aspect_id]; asp = ASPECT[aspect_id]; vw = vh * asp
    fwd = [-x for x in d]; right = norm(cross(fwd, [0, 1, 0])); up = cross(right, fwd)
    ox, oy = k["off"][aspect_id]
    shift = v_add([x * (-ox * vw) for x in right], up, -oy * vh)
    pos, tgt = v_add(pos, shift), v_add(tgt, shift)
    vf = 2 * math.degrees(math.atan(vh / 2 / k["dist"]))
    fov = vf if asp >= 1 else 2 * math.degrees(math.atan(math.tan(math.radians(vf / 2)) * asp))
    out = {"t": round(t_abs, 4), "pos": [round(x, 5) for x in pos], "target": [round(x, 5) for x in tgt], "fov": round(fov, 4)}
    if k.get("ease") and k["ease"] != "inOut":
        out["ease"] = k["ease"]
    return out


def layout():
    t = 0.0; rows = []; comp = 0
    for s in SHOTS:
        L = s["c"] + HANDLE
        rows.append(dict(id=s["id"], name=s["name"], board_start=round(t, 4), board_end=round(t + L, 4),
                         comp_frames=round(s["c"] * FPS), clip_frames=round(L * FPS), transition_after=TRANSITIONS.get(s["id"], 0),
                         comp_start_frame=comp))
        comp += round(s["c"] * FPS); t += L
    return rows, round(t, 4), comp


def B(rows, sid, local):
    r = next(x for x in rows if x["id"] == sid); return round(r["board_start"] + local, 4)


def garments_spec(rows):
    """内桶内裤（0.7kg 演示视频同款）：上桶两条粉色、下桶两条米白（对应“衣物分筒放”）。
    上桶在洗涤/脱水、加热洗、烘干三段回放 Blender 布料模拟（tools/bake_briefs.py，碰撞体按 drumUpperRpm 转动）；
    其余时间为静置在桶底的形状（S05 模拟第 0 帧 = 桶转角 0 时落定的状态）。下桶始终静置（下桶不转），左右镜像。"""
    r = {x["id"]: x for x in rows}
    clips = {"S05S06": ("S05", "S06"), "S07": ("S07", "S07"), "S08": ("S08", "S08")}
    spec = {"dir": "assets/garments/sim/", "mesh": "mesh.json", "clips": {}, "rest": {"clip": "S05S06", "frame": 0},
            "drums": {"upper": {"color": "#f0a9b8", "use": []}, "lower": {"color": "#f6f2ea", "mirror": True, "use": []}}}
    for name, (a, z) in clips.items():
        t0, t1 = r[a]["board_start"], r[z]["board_end"]
        frames = round((t1 - t0) * FPS)
        meta = ROOT / f"web/assets/garments/sim/{name}.json"
        if meta.exists():   # 模拟必须与当前分镜的起点和帧数一致，否则提升筋与衣物会错位
            m = json.loads(meta.read_text())
            assert abs(m["board_start"] - t0) < 1e-6 and m["frames"] == frames, (name, m["board_start"], t0, m["frames"], frames)
        spec["clips"][name] = {"bin": f"{name}.bin", "t0": t0, "frames": frames}
        spec["drums"]["upper"]["use"].append({"clip": name, "t0": t0, "t1": t1})
    return spec


def board(aspect_id, rows, duration):
    shots = []
    for s, r in zip(SHOTS, rows):
        keys = [cam_key(k, aspect_id, r["board_start"] + k["t"]) for k in s["cam"]]
        shots.append({"id": s["id"], "name": s["name"], "start": r["board_start"], "end": r["board_end"], "camera": {"mode": "keys", "keys": keys}})
    b = lambda sid, x: B(rows, sid, x)
    e = lambda sid: next(x for x in rows if x["id"] == sid)["board_end"] - 0.01
    cend = lambda sid: b(sid, next(x for x in SHOTS if x["id"] == sid)["c"])   # 成片内容结束 = 转场开始
    tracks = {
        "productYaw": [[0, -32], [b("S01", 3.3), 0], [b("S10", 0), 0], [b("S10", 3.5), 10]],
        "doorUpper": [[0, 0], [b("S02", 0.35), 0], [b("S02", 1.65), 100], [e("S03"), 100], [b("S04", 0), 0]],
        "doorLower": [[0, 0], [b("S02", 0.95), 0], [b("S02", 2.25), 100], [e("S03"), 100], [b("S04", 0), 0]],
        # 门体透视：洗涤/脱水 0.12，加热/烘干 X 光 0.10
        "doorGhost": [[0, 1], [b("S05", 0.25), 1], [b("S05", 0.8), 0.12], [e("S06"), 0.12], [b("S07", 0), 0.10], [e("S08"), 0.10], [b("S09", 0), 1]],
        "drumUpperRpm": [[0, 0],
                         [b("S05", 0.6), 0], [b("S05", 0.9), 46], [b("S05", 1.75), 46], [b("S05", 2.05), 0], [b("S05", 2.2), 0], [b("S05", 2.5), -46], [e("S05"), -46],
                         [b("S06", 0), 0], [b("S06", 0.15), 0], [b("S06", 1.3), 160], [e("S06"), 160],
                         [b("S07", 0), 0], [b("S07", 0.9), 0], [b("S07", 1.2), 30], [e("S07"), 30],
                         [b("S08", 0), 0], [b("S08", 0.4), 0], [b("S08", 0.7), 40], [e("S08"), 40],
                         [b("S09", 0), 0], [duration, 0]],
        "drumLowerRpm": [[0, 0], [duration, 0]],
        "camLight": [[0, 0], [b("S03", 0), 0], [b("S03", 0.4), 1.6], [e("S03"), 1.6], [b("S04", 0), 0]],
        "xrayHeat": [[0, 0], [b("S07", 0), 0], [b("S07", 0.45), 1], [e("S07"), 1], [b("S08", 0), 0]],
        # S07 结束已是全透视：S08 直接从全透视开始，避免“透视→半透明→透视”的闪烁
        "xrayDry": [[0, 0], [e("S07"), 0], [b("S08", 0), 1], [e("S08"), 1], [b("S09", 0), 0]],
        "ptcWaterGlow": [[0, 0], [b("S07", 0.6), 0], [b("S07", 1.2), 1], [cend("S07") - 0.4, 1], [cend("S07"), 0]],
        "ptcDryGlow": [[0, 0], [b("S08", 0.3), 0], [b("S08", 0.8), 1], [cend("S08") - 0.4, 1], [cend("S08"), 0]],   # 与气流带一起在转场前熄灭
        "waterLevel": [[0, 0], [b("S07", 0.2), 0], [b("S07", 1.6), 1], [e("S07"), 1], [b("S08", 0), 0]],
        # 仅用于水色由冷变暖，不在画面上显示任何温度数字
        "waterTemp": [[0, 25], [b("S07", 1.0), 25], [b("S07", 3.3), 58], [e("S07"), 58], [b("S08", 0), 25]],
        "airTemp": [[0, 25], [duration, 25]],
    }
    with open(ROOT / "web/config/storyboard.json") as f:
        base = json.load(f)
    F = json.loads(json.dumps(base["functions"]))
    st = F["drying"]["streams"][0]
    # 结束时间必须落在本镜头 3D 区间内：S09 紧接其后，气流带不做深度测试，越界会叠在下一镜头的整机上（v1 问题，用户 2026-10-18 指出）
    st["t0"], st["t1"] = b("S08", 0.5), cend("S08")   # 在转场开始前（成片内容结束）淡出完毕
    # 热风：改为柔边气流带（functions.js style=ribbon），不用粒子点群（用户 2026-10-16：避免密集小点）
    st["style"] = "ribbon"; st["opacity"] = 0.88; st["flow_repeat"] = 6; st["flow_speed"] = 1.3; st["reveal_s"] = 1.1
    st["ribbon_radius"] = [[0, 0.006], [2, 0.006], [3, 0.0075], [7, 0.0085], [9, 0.010], [11, 0.012], [13, 0.0095], [15, 0.007], [17, 0.008]]
    F["heatwash"]["water"]["t0"], F["heatwash"]["water"]["t1"] = b("S07", 0), cend("S07")   # 转场前淡出，不叠到烘干镜头
    F["heatwash"].pop("bubbles", None)    # 不用气泡
    F["thermos"] = []                     # 不显示温度读数
    F["_doc_commercial"] = "商业版：去掉气泡与温度读数；热风粒子减量放大。"
    # 锚点：提升筋取 104（S03 机位下射线检测无遮挡；185/205 被面框/密封圈挡住），桶壁点在内桶左侧壁 R≈94mm
    anchors = [
        {"id": "lifter", "at": "part:104", "t0": b("S03", 0.9), "t1": cend("S03"), "text": "提升筋"},
        {"id": "steel", "at": [-0.0816, 0.5483, 0.04], "t0": b("S03", 1.2), "t1": cend("S03"), "text": "不锈钢桶壁"},
        {"id": "heater", "at": [0.0, 0.424553, -0.03], "t0": b("S07", 1.0), "t1": cend("S07"), "text": "桶内加热件"},
        {"id": "fan", "at": [0.018, 0.632553, 0.023], "t0": b("S08", 0.9), "t1": cend("S08"), "text": "风机"},
        {"id": "ptc", "at": [0.0, 0.620553, 0.103], "t0": b("S08", 1.2), "t1": cend("S08"), "text": "PTC 加热"},
        {"id": "outlet", "at": [0.0, 0.598153, -0.081], "t0": b("S08", 1.5), "t1": cend("S08"), "text": "出风口"},
    ]
    up_steps = [
        {"t": 0, "on": False},
        {"t": b("S04", 0.35), "on": True, "digits": " 35", "colon": False, "lit": ["canopen"]},
        {"t": b("S04", 2.05), "lit": ["washing", "lock", "forbid"]},
        {"t": b("S04", 2.75), "digits": " 34"},
        {"t": b("S08", 0), "lit": ["drying", "lock", "forbid"]},
        {"t": b("S09", 0), "digits": " 35", "lit": ["canopen"]},
    ]
    # 功能动画时间窗不得跨出所属镜头
    for name, win, sid in (("热风气流带", st, "S08"), ("加热洗水体", F["heatwash"]["water"], "S07")):
        r = next(x for x in rows if x["id"] == sid)
        assert r["board_start"] <= win["t0"] and win["t1"] <= r["board_end"] + 1e-6, (name, win["t0"], win["t1"], r)
    return {
        "title": "双筒洗衣机 商业短视频 30 秒（%s）" % ("竖屏 9:16" if aspect_id == "v916" else "横屏 16:9"),
        "_doc": "由 tools/make_storyboard_commercial.py 生成，请改生成器而不是本文件。每个镜头独占一段 3D 时间（含 %.1f 秒剪辑余量）。" % HANDLE,
        "fps": FPS, "duration": duration, "productOffset": base["productOffset"],
        "shots": shots, "tracks": tracks,
        "captions": [], "badges": [], "pips": [], "labels": [],
        "arrows": [{"drum": "upper", "t0": b("S05", 0.6), "t1": e("S05") + 0.01, "radius": 0.108, "z": 0.19},
                   {"drum": "upper", "t0": b("S06", 0.15), "t1": e("S06") + 0.01, "radius": 0.108, "z": 0.19}],
        "arrowSpinFactor": 0.0,
        "panels": {
            "_doc": base["panels"]["_doc"],
            "upper": {"steps": up_steps, "taps": [{"t": b("S04", 0.3), "key": "power"}, {"t": b("S04", 1.4), "key": "standard"}, {"t": b("S04", 2.0), "key": "start"}]},
            "lower": {"steps": [{"t": 0, "on": False}, {"t": b("S04", 0.35), "on": True, "digits": " 35", "colon": False, "lit": ["canopen"]}], "taps": [{"t": b("S04", 0.3), "key": "power"}]},
        },
        "functions": F,
        "exportAnchors": anchors,
        "garments": garments_spec(rows),
    }


def main():
    rows, duration, comp = layout()
    assert comp == 900, comp
    for a in ("v916", "h169"):
        out = ROOT / f"web/config/storyboard_commercial_{a}.json"
        out.write_text(json.dumps(board(a, rows, duration), ensure_ascii=False, indent=1))
        print("写入", out.relative_to(ROOT))
    man = {"fps": FPS, "handle_s": HANDLE, "board_duration": duration, "comp_frames": comp, "shots": rows,
           "boards": {"v916": "config/storyboard_commercial_v916.json", "h169": "config/storyboard_commercial_h169.json"},
           "sizes": {"v916": [1080, 1920], "h169": [1920, 1080]}}
    p = ROOT / "build/commercial/shots_manifest.json"; p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(man, ensure_ascii=False, indent=1))
    print("写入", p.relative_to(ROOT), "3D 时长", duration, "s，成片", comp, "帧")


if __name__ == "__main__":
    main()
