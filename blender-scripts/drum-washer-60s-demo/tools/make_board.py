#!/usr/bin/env python3
"""生成两款滚筒产品的 60 秒分镜：config/board_<kind>.json（Blender 场景时间轴）+ config/master_<kind>.json（拼接 / 字卡 / 音效 / 音乐）。
结构沿用 0.7kg 60 秒母版：黑场亮相 → 环绕 → 开门看内桶 → 放衣物 → 面板选程序 → 洗涤 → 加热洗 → 甩干 → 烘干 → （蓝光 / 双桶同洗）→ 壁挂 → 开门即停 → 落台收尾。
无品牌、无解说、不标转速；卖点只用已核对的：显示贴设计稿的程序键、旧工程已确认的加热洗·巴氏除菌约 65℃ / 热风约 45℃ / 蓝光模块位置，
以及用户 2026-11-09 补充：洗涤容量 0.9kg、带甩干款需壁挂（桌面版无甩干）、开门即停。
坐标：产品坐标（米，Y 上、正面 +Z、观者右 +X）。机位 orbit：az=0 在正前方，az>0 向观者右侧绕；el 俯角。
"""
import json, copy
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]

def orbit(az, el, dist, target, lens=50):
    return {"orbit": {"az": az, "el": el, "dist": dist}, "target": list(target), "lens": lens}

def shot(id_, name, t0, t1, keys, **kw):
    """keys: [(相对时间 0..1, orbit)]"""
    return {"id": id_, "name": name, "t0": t0, "t1": t1, "keys": [{"u": u, **k} for u, k in keys], **kw}

def board(kind):
    single = kind == "single"
    D = "main" if single else "upper"                 # 主演示的门/滚筒
    cy = 0.171713 if single else 0.501553             # 主滚筒中心高度
    mid = 0.166 if single else 0.34                   # 整机中心高度
    Hh = 0.332 if single else 0.679
    s = 1.0 if single else 1.55                       # 整机镜头距离系数
    dc = (0, cy, 0.03)                                # 看内桶的目标点
    glass = (0, cy, 0.226 if single else 0.241)       # 门玻璃面板中心
    S = []
    S.append(shot("A_hook", "黑场轮廓光亮相", 0.0, 3.0, [(0, orbit(24, 7, 1.05 * s, (0, mid, 0))), (1, orbit(20, 8, 0.95 * s, (0, mid, 0)))]))
    S.append(shot("B_orbit", "环绕外观", 3.0, 6.0, [(0, orbit(20, 9, 0.95 * s, (0, mid, 0))), (1, orbit(-38, 13, 0.9 * s, (0, mid, 0)))]))
    if single:
        S.append(shot("C_door", "开门·不锈钢内桶", 6.0, 9.5, [(0, orbit(14, 6, 0.8, (0, mid, 0.02))), (0.45, orbit(10, 6, 0.62, (0, cy, 0.03))), (1, orbit(6, 5, 0.40, dc, 40))]))
        S.append(shot("D_putin", "放入内裤袜子 → 关门", 9.5, 13.0, [(0, orbit(4, 16, 0.50, (0, cy, 0.02), 40)), (0.7, orbit(8, 12, 0.56, (0, cy, 0.04), 40)), (1, orbit(10, 10, 0.60, (0, cy, 0.06), 40))]))
    else:
        S.append(shot("C_door", "开门·不锈钢内桶（上下）", 6.0, 9.5, [(0, orbit(14, 6, 1.25, (0, mid, 0.02))), (0.45, orbit(10, 6, 1.05, (0, mid, 0.03))), (1, orbit(6, 5, 0.42, dc, 40))]))
        S.append(shot("D_putin", "上桶放内裤 · 下桶放袜子 → 关门", 9.5, 13.0, [(0, orbit(4, 10, 1.0, (0, mid, 0.03), 45)), (0.7, orbit(8, 9, 1.05, (0, mid, 0.04), 45)), (1, orbit(10, 9, 1.1, (0, mid, 0.05), 45))]))
    S.append(shot("E_panel", "开机 → 选程序：加热 → 启动", 13.0, 17.0, [(0, orbit(2, 3, 0.36, glass, 50)), (1, orbit(5, 4, 0.32, glass, 50))]))
    S.append(shot("F_wash", "门透明 · 进水 · 正反转洗涤", 17.0, 22.0, [(0, orbit(16, 7, 0.62, dc, 45)), (1, orbit(6, 6, 0.54, dc, 45))]))
    S.append(shot("G_heat", "加热洗 · 巴氏除菌（透视）", 22.0, 27.0, [(0, orbit(-34, 12, 0.66, (0, cy - 0.03, -0.02), 45)), (1, orbit(-44, 14, 0.62, (0, cy - 0.03, -0.02), 45))]))
    S.append(shot("H_spin", "排水 · 高速甩干", 27.0, 31.5, [(0, orbit(12, 6, 0.6, dc, 45)), (1, orbit(4, 5, 0.52, dc, 45))]))
    S.append(shot("I_dry_key", "按单烘", 31.5, 33.5, [(0, orbit(-3, 3, 0.33, glass, 50)), (1, orbit(-1, 3, 0.31, glass, 50))]))
    S.append(shot("J_dry", "热风烘干风路（透视）", 33.5, 39.5, [(0, orbit(36, 24, 0.80, (0, cy + 0.02, -0.01), 45)), (1, orbit(56, 26, 0.74, (0, cy + 0.02, -0.01), 45))]))
    if single:
        S.append(shot("K_blue", "蓝光抑菌（透视）", 39.5, 43.5, [(0, orbit(-18, 22, 0.66, (0, cy + 0.02, 0.0), 45)), (1, orbit(-30, 24, 0.62, (0, cy + 0.02, 0.0), 45))]))
    else:
        S.append(shot("K_both", "上下两桶同时洗", 39.5, 43.5, [(0, orbit(16, 7, 1.12, (0, mid, 0.02), 50)), (1, orbit(8, 6, 1.02, (0, mid, 0.02), 50))]))
    S.append(shot("L_wall", "带甩干款 · 壁挂安装", 43.5, 48.5, [(0, orbit(38, 4, 1.15 * s, (0, mid, 0), 50)), (1, orbit(14, 2, 1.0 * s, (0, mid, 0), 50))], wall=True))
    S.append(shot("M_stop", "开门即停", 48.5, 53.5, [(0, orbit(24, 6, 0.70, (0, cy, 0.04), 45)), (1, orbit(30, 7, 0.72, (0, cy, 0.04), 45))]))
    S.append(shot("N_end", "落台收尾", 53.5, 60.0, [(0, orbit(26, 7, 1.1 * s, (0, mid + 0.02 * s, 0))), (0.45, orbit(22, 8, 1.0 * s, (0, mid + 0.04 * s, 0))), (1, orbit(20, 8, 1.02 * s, (0, mid + 0.04 * s, 0)))]))

    other = None if single else "lower"
    # ---- 门（度）----
    doors = {D: [[0, 0], [6.6, 0], [8.0, 100], [12.0, 100], [12.9, 0], [50.2, 0], [51.1, 62], [53.5, 62], [53.6, 0]]}
    if other:
        doors[other] = [[0, 0], [7.0, 0], [8.4, 100], [12.1, 100], [13.0, 0]]
    # ---- 滚筒转速（转/分，正反转；甩干 / 开门即停）----
    wash = [[17.6, 0], [17.9, 46], [18.9, 46], [19.2, 0], [19.4, 0], [19.7, -46], [20.7, -46], [21.0, 0], [21.2, 0], [21.5, 46], [22.0, 46]]
    heat = [[22.0, 46], [22.3, 30], [23.6, 30], [23.9, 0], [24.1, 0], [24.4, -30], [25.7, -30], [26.0, 0], [26.2, 0], [26.5, 30], [27.0, 30], [27.3, 0]]
    spin = [[28.3, 0], [29.5, 420], [30.9, 420], [31.5, 0]]
    dry = [[34.0, 0], [34.4, 40], [39.2, 40], [39.6, 0]]
    blue = [[39.8, 0], [40.2, 20], [43.2, 20], [43.5, 0]]
    stop = [[48.5, 140], [50.2, 140], [50.75, 0]]
    rpm = {D: [[0, 0]] + wash + heat + spin + dry + (blue if single else [[39.8, 0], [40.1, 46], [41.1, 46], [41.4, 0], [41.6, 0], [41.9, -46], [42.9, -46], [43.2, 0]]) + [[48.4, 0]] + stop + [[60, 0]]}
    if other:
        rpm[other] = [[0, 0], [39.8, 0], [40.1, -46], [41.1, -46], [41.4, 0], [41.6, 0], [41.9, 46], [42.9, 46], [43.2, 0], [60, 0]]
    # ---- 透视（每个零件的透明度由模式决定；0 = 实体）----
    xray = [  # [t0, t1, 模式, 渐变秒]
        [17.2, 22.0, "door", 0.5], [22.0, 27.0, "heatwash", 0.4], [27.0, 31.5, "door", 0.3],
        [33.6, 39.5, "drying", 0.5], [48.5, 50.2, "door_half", 0.0]]
    if single: xray.append([39.5, 43.5, "bluelight", 0.4])
    else: xray.append([39.5, 43.5, "door_both", 0.3])
    water = {D: [[0, 0], [17.4, 0], [18.6, 0.85], [27.2, 0.85], [28.3, 0], [60, 0]]}
    if other: water[other] = [[0, 0], [39.6, 0], [40.4, 0.85], [43.5, 0.85], [43.6, 0]]
    B = {
        "kind": kind, "fps": 60, "duration": 60.0, "main": D, "other": other, "shots": S,
        "doors": doors, "rpm": rpm, "xray": xray, "water": water,
        "water_warm": [[0, 0], [22.6, 0], [24.6, 1], [27.0, 1], [27.4, 0]],
        "heater_water": [[0, 0], [22.4, 0], [23.0, 1], [26.6, 1], [27.0, 0]],
        "heater_dry": [[0, 0], [34.2, 0], [34.8, 1], [39.0, 1], [39.4, 0]],
        "airflow": [[0, 0], [34.4, 0], [35.2, 1], [39.0, 1], [39.4, 0]],
        "blue": [[0, 0], [40.0, 0], [40.6, 1], [43.0, 1], [43.4, 0]] if single else None,
        "inner_light": [[0, 0], [7.4, 0], [8.4, 1], [12.2, 1], [12.9, 0]],
        "lights": {   # 灯光强度倍率
            "rim": [[0, 0], [0.4, 0], [2.2, 1], [60, 1]],
            "key": [[0, 0], [2.4, 0], [3.6, 1], [60, 1]],
            "fill": [[0, 0], [2.4, 0], [3.6, 1], [60, 1]],
            "top": [[0, 0], [2.8, 0], [4.0, 1], [60, 1]],
            "world": [[0, 0.03], [2.6, 0.03], [3.8, 1], [60, 1]],
            "ring": [[0, 0], [55.8, 0], [56.6, 1], [60, 1]],
        },
        "drop": {"t0": 55.2, "t1": 55.75, "h": 0.05},   # 收尾：从 5cm 落到圆台
        "garments": {
            D: {"items": [{"kind": "brief", "color": "#f0a9b8"}, {"kind": "brief", "color": "#f6f2ea"}], "t_in": 9.8, "visible": [9.8, 54.0]},
            **({other: {"items": [{"kind": "sock", "color": "#3b3f46"}, {"kind": "sock", "color": "#d9d4cb"}, {"kind": "sock", "color": "#9aa3ad"}], "t_in": 10.3, "visible": [10.3, 54.0]}} if other else {}),
        },
        "panel": {
            D: {"steps": [{"t": 0, "on": False}, {"t": 13.45, "on": True, "digits": " 35", "lit": ["canopen"]},
                          {"t": 15.25, "digits": " 45"}, {"t": 16.25, "lit": ["washing", "lock", "forbid"]},
                          {"t": 22.3, "lit": ["washing", "lock", "forbid", "sterilizing"]}, {"t": 27.3, "lit": ["washing", "lock", "forbid"], "digits": " 12"},
                          {"t": 32.05, "lit": ["drying", "lock", "forbid"], "digits": " 30"}, {"t": 39.6, "on": False},
                          {"t": 48.0, "on": True, "digits": " 08", "lit": ["washing", "lock", "forbid"]}, {"t": 50.2, "lit": ["canopen"]}, {"t": 53.4, "on": False}],
                "taps": [{"t": 13.4, "key": "power"}, {"t": 14.3, "key": "standard"}, {"t": 14.75, "key": "quick"}, {"t": 15.2, "key": "heat"}, {"t": 16.2, "key": "start"}, {"t": 32.0, "key": "dry"}]},
        },
    }
    if other:
        B["panel"][other] = {"steps": [{"t": 0, "on": False}, {"t": 39.55, "on": True, "digits": " 35", "lit": ["washing", "lock", "forbid"]}, {"t": 43.5, "on": False}], "taps": []}
        B["panel"][D]["steps"] = [s for s in B["panel"][D]["steps"] if s["t"] != 39.6]
        B["panel"][D]["steps"] += [{"t": 39.55, "on": True, "digits": " 35", "lit": ["washing", "lock", "forbid"]}, {"t": 43.5, "on": False}]
    B["panel"][D]["steps"].sort(key=lambda s: s["t"])
    return B


def master(kind, B):
    single = kind == "single"
    segs = [{"id": s["id"], "name": s["name"], "src": f"build/frames/{kind}_{{Q}}", "src_fps": "{FPS}", "in": s["t0"], "dur": round(s["t1"] - s["t0"], 3)} for s in B["shots"]]
    segs[-1]["hold"] = "fill"
    K = "K_blue" if single else "K_both"
    cards = [
        {"seg": "A_hook", "t0": 0.7, "t1": 2.9, "title": "内裤袜子 天天手洗太累？"},
        {"seg": "B_orbit", "t0": 0.25, "t1": 2.85, "title": "0.9kg 小滚筒" if single else "上下双筒", "sub": "贴身小件 单独洗" if single else "每桶 0.9kg · 两个桶分开洗"},
        {"seg": "C_door", "t0": 1.4, "t1": 3.4, "title": "不锈钢内桶", "sub": "三条提升筋"},
        {"seg": "E_panel", "t0": 1.0, "t1": 3.9, "title": "6种程序 按键切换", "sub": "标准 · 快洗 · 加热 · 顽渍 · 单脱 · 洁桶"},
        {"seg": "F_wash", "t0": 0.6, "t1": 4.8, "title": "正反转洗涤"},
        {"seg": "G_heat", "t0": 0.4, "t1": 4.8, "title": "加热洗 · 巴氏除菌", "sub": "洗涤水加热至约 65℃"},
        {"seg": "H_spin", "t0": 1.2, "t1": 4.4, "title": "高速甩干", "sub": "带甩干款需壁挂安装"},
        {"seg": "I_dry_key", "t0": 0.6, "seg1": "J_dry", "t1": 5.7, "title": "单烘 热风烘干", "sub": "风机送风 → PTC 加热 · 热风约 45℃"},
        {"seg": K, "t0": 0.3, "t1": 3.9, "title": "蓝光抑菌" if single else "上下两桶 同时洗", "sub": "蓝光照射桶内衣物" if single else "内裤 · 袜子 不混洗"},
        {"seg": "L_wall", "t0": 0.3, "t1": 4.8, "title": "带甩干款 · 壁挂安装", "sub": "桌面版不带甩干 · 放台面即可"},
        {"seg": "M_stop", "t0": 1.75, "t1": 4.9, "title": "开门即停", "sub": "门一打开 滚筒立即停转", "accent": True},
    ]
    end = {"seg": "N_end", "t0": 2.7, "title": "0.9kg 滚筒洗烘" if single else "上下双筒 洗烘",
           "sub": ("" if single else "每桶 0.9kg · ") + "加热洗 · 巴氏除菌 · 热风烘干 · 开门即停" + (" · 蓝光抑菌" if single else "")}
    W = lambda keys, k=5.0: [[a, b * k] for a, b in keys]   # wash 音效按 250 转归一，46 转放大
    rel = lambda seg, keys: [[round(a - next(s for s in B["shots"] if s["id"] == seg)["t0"], 3), b] for a, b in keys]
    rpmD = B["rpm"][B["main"]]
    def rpm_seg(seg, t0, t1):
        sh = next(s for s in B["shots"] if s["id"] == seg); ks = [[a, b] for a, b in rpmD if t0 <= a <= t1]
        return [[round(a - sh["t0"], 3), abs(b) * 5.0] for a, b in ks]
    sfx = [
        {"seg": "A_hook", "t": 0.0, "type": "riser", "args": [2.7], "gain": 0.45},
        {"seg": "B_orbit", "t": 0.0, "type": "whoosh", "args": [1.0], "gain": 0.3},
        {"seg": "C_door", "t": 0.6, "type": "click", "gain": 0.4},
        {"seg": "C_door", "t": 1.6, "type": "whoosh", "args": [1.1, False], "gain": 0.3},
        {"seg": "D_putin", "t": 0.75, "type": "cloth", "gain": 0.55}, {"seg": "D_putin", "t": 1.05, "type": "cloth", "gain": 0.45},
        {"seg": "D_putin", "t": 1.3, "type": "cloth", "gain": 0.45},
        {"seg": "D_putin", "t": 3.3, "type": "lid_close", "gain": 0.8},
        {"seg": "E_panel", "t": 0.4, "type": "beep", "args": [1319, 0.45], "gain": 0.6},
        {"seg": "E_panel", "t": 1.3, "type": "beep", "gain": 0.45}, {"seg": "E_panel", "t": 1.75, "type": "beep", "gain": 0.45},
        {"seg": "E_panel", "t": 2.2, "type": "beep", "gain": 0.5}, {"seg": "E_panel", "t": 3.2, "type": "beep", "args": [1760, 0.5, 2637], "gain": 0.6},
        {"seg": "F_wash", "t": 0.3, "type": "fill", "args": [1.6], "gain": 0.75},
        {"seg": "F_wash", "t": 0.6, "type": "wash", "args": [4.4, rpm_seg("F_wash", 17.6, 22.0)], "gain": 0.8},
        {"seg": "G_heat", "t": 0.0, "type": "wash", "args": [5.0, rpm_seg("G_heat", 22.0, 27.3), 0.4], "gain": 0.55},
        {"seg": "G_heat", "t": 0.4, "type": "hum", "args": [4.4, 100, 0.3], "gain": 0.55},
        {"seg": "H_spin", "t": 0.2, "type": "drain", "args": [1.2], "gain": 0.8},
        {"seg": "H_spin", "t": 1.3, "type": "spin", "args": [3.2, 0.0, 1.2], "gain": 0.85},
        {"seg": "I_dry_key", "t": 0.5, "type": "beep", "args": [1760, 0.45, 2349], "gain": 0.6},
        {"seg": "J_dry", "t": 0.5, "type": "fan", "args": [5.4], "gain": 0.6},
        {"seg": "J_dry", "t": 0.8, "type": "hum", "args": [4.8, 90, 0.25], "gain": 0.45},
        {"seg": K, "t": 0.5, "type": "sparkle" if single else "wash", "args": [2637] if single else [3.5, [[0, 0], [0.3, 230], [3.3, 230], [3.5, 0]]], "gain": 0.4 if single else 0.6},
        {"seg": "L_wall", "t": 0.0, "type": "whoosh", "args": [1.2], "gain": 0.3},
        {"seg": "M_stop", "t": 0.0, "type": "spin", "args": [1.75, 0.0, 0.01, 90, 160, 0.4], "gain": 0.55},
        {"seg": "M_stop", "t": 1.7, "type": "click", "args": [1400, 0.08], "gain": 0.5},
        {"seg": "M_stop", "t": 1.7, "type": "stop", "args": [0.6, 160], "gain": 0.6},
        {"seg": "N_end", "t": 1.4, "type": "whoosh", "args": [0.8], "gain": 0.3},
        {"seg": "N_end", "t": 2.2, "type": "thud", "gain": 0.9},
        {"seg": "N_end", "t": 2.4, "type": "sparkle", "args": [2093], "gain": 0.35},
    ]
    music = [
        {"seg0": "A_hook", "t0": 0.0, "seg1": "C_door", "t1": 0.0, "layers": {"pad": 0.8}},
        {"seg0": "C_door", "t0": 0.0, "seg1": "G_heat", "t1": 0.0, "layers": {"pad": 0.7, "pluck": 0.8, "kick": 0.7, "hat": 0.5}},
        {"seg0": "G_heat", "t0": 0.0, "seg1": "H_spin", "t1": 0.0, "layers": {"pad": 0.8, "pluck": 0.4}},
        {"seg0": "H_spin", "t0": 0.0, "seg1": "M_stop", "t1": 1.7, "layers": {"pad": 0.7, "pluck": 0.8, "kick": 0.8, "hat": 0.6}},
        {"seg0": "M_stop", "t0": 1.7, "seg1": "N_end", "t1": 0.0, "layers": {"pad": 0.6, "pluck": 0.3}},
        {"seg0": "N_end", "t0": 0.0, "layers": {"pad": 1.0, "pluck": 0.6}},
    ]
    return {"_doc": f"{kind} 60 秒功能演示（9:16）。由 tools/make_board.py 生成，勿手改。无品牌、无解说、不标转速。",
            "fps": "{FPS}", "size": "{SIZE}", "total": 60.0, "segments": segs, "cards": cards, "end_title": end, "labels": [],
            "sfx": sfx, "music": music, "music_dips": [{"seg": "M_stop", "t": 1.7, "depth": 0.75, "len": 0.7}]}


def board_h():
    """横版（左右双筒，壁挂带甩干款，功能同竖版；用户 2026-11-10）：时间轴、面板、衣物与竖版双筒相同，只换机位（世界坐标）与配色。
    世界坐标：整机绕正面轴 −90° 落地；CAD 上桶 = 观者右（x≈+0.162），下桶 = 左（x≈−0.162）；门心高 y≈0.159；门玻璃前沿 z≈0.241。"""
    B = board("twin"); B.update(kind="twin_h", model="twin", variant="horizontal", data_kind="twin", palette="graphite_whitehandle", body_mat=["#2e3033", 0.25, 0.45, 0.25, 0.22])   # 对齐 0.7kg 成片里的深石墨灰观感（用户 2026-11-10）
    R, Y = 0.162, 0.159; mid = (0, Y, 0); dc = (R, Y, 0.03); glass = (R, Y, 0.241)
    S = []
    S.append(shot("A_hook", "黑场轮廓光亮相", 0.0, 3.0, [(0, orbit(24, 7, 1.40, mid)), (1, orbit(20, 8, 1.30, mid))]))
    S.append(shot("B_orbit", "环绕外观", 3.0, 6.0, [(0, orbit(20, 9, 1.30, mid)), (1, orbit(-38, 13, 1.25, mid))]))
    S.append(shot("C_door", "开门·不锈钢内桶（左右）", 6.0, 9.5, [(0, orbit(14, 6, 1.35, (0, Y, 0.02))), (0.45, orbit(10, 6, 1.05, (0.06, Y, 0.03))), (1, orbit(6, 5, 0.42, dc, 40))]))
    S.append(shot("D_putin", "右桶放内裤 · 左桶放袜子 → 关门", 9.5, 13.0, [(0, orbit(4, 12, 1.25, (0, Y, 0.03), 45)), (0.7, orbit(8, 11, 1.3, (0, Y, 0.04), 45)), (1, orbit(10, 10, 1.35, (0, Y, 0.05), 45))]))
    S.append(shot("E_panel", "开机 → 选程序：加热 → 启动", 13.0, 17.0, [(0, orbit(2, 3, 0.36, glass, 50)), (1, orbit(5, 4, 0.32, glass, 50))]))
    S.append(shot("F_wash", "门透明 · 进水 · 正反转洗涤", 17.0, 22.0, [(0, orbit(16, 7, 0.62, dc, 45)), (1, orbit(6, 6, 0.54, dc, 45))]))
    S.append(shot("G_heat", "加热洗 · 巴氏除菌（透视）", 22.0, 27.0, [(0, orbit(34, 12, 0.70, (R, Y - 0.03, -0.02), 45)), (1, orbit(44, 14, 0.66, (R, Y - 0.03, -0.02), 45))]))
    S.append(shot("H_spin", "排水 · 高速甩干", 27.0, 31.5, [(0, orbit(12, 6, 0.6, dc, 45)), (1, orbit(4, 5, 0.52, dc, 45))]))
    S.append(shot("I_dry_key", "按单烘", 31.5, 33.5, [(0, orbit(-3, 3, 0.33, glass, 50)), (1, orbit(-1, 3, 0.31, glass, 50))]))
    S.append(shot("J_dry", "热风烘干风路（透视）", 33.5, 39.5, [(0, orbit(36, 24, 0.85, (R, Y + 0.02, -0.01), 45)), (1, orbit(56, 26, 0.80, (R, Y + 0.02, -0.01), 45))]))
    S.append(shot("K_both", "左右两桶同时洗", 39.5, 43.5, [(0, orbit(16, 8, 1.35, (0, Y, 0.02), 50)), (1, orbit(8, 7, 1.25, (0, Y, 0.02), 50))]))
    S.append(shot("L_wall", "带甩干款 · 壁挂安装", 43.5, 48.5, [(0, orbit(38, 4, 1.55, mid, 50)), (1, orbit(14, 2, 1.40, mid, 50))], wall=True))
    S.append(shot("M_stop", "开门即停", 48.5, 53.5, [(0, orbit(24, 6, 0.72, (R, Y, 0.04), 45)), (1, orbit(30, 7, 0.74, (R, Y, 0.04), 45))]))
    S.append(shot("N_end", "落台收尾", 53.5, 60.0, [(0, orbit(26, 7, 1.45, (0, Y + 0.02, 0))), (0.45, orbit(22, 8, 1.35, (0, Y + 0.03, 0))), (1, orbit(20, 8, 1.37, (0, Y + 0.03, 0)))]))
    B["shots"] = S
    return B


def master_h(B):
    M = master("twin", B)
    for c in M["cards"]:
        if c["seg"] == "B_orbit": c["title"] = "左右双筒"
        if c["seg"] == "K_both": c["title"] = "左右两桶 同时洗"
    M["end_title"]["title"] = "左右双筒 洗烘"
    for sg in M["segments"]: sg["src"] = sg["src"].replace("twin_", "twin_h_")
    M["_doc"] = "twin_h 横版（左右双筒）60 秒功能演示（9:16）。由 tools/make_board.py 生成，勿手改。"
    return M


if __name__ == "__main__":
    (ROOT / "config").mkdir(exist_ok=True)
    for k in ("single", "twin"):
        B = board(k); M = master(k, B)
        (ROOT / f"config/board_{k}.json").write_text(json.dumps(B, ensure_ascii=False, indent=1))
        (ROOT / f"config/master_{k}.json").write_text(json.dumps(M, ensure_ascii=False, indent=1))
        print("写入", k, len(B["shots"]), "个镜头")
    B = board_h(); (ROOT / "config/board_twin_h.json").write_text(json.dumps(B, ensure_ascii=False, indent=1))
    (ROOT / "config/master_twin_h.json").write_text(json.dumps(master_h(B), ensure_ascii=False, indent=1)); print("写入 twin_h")
