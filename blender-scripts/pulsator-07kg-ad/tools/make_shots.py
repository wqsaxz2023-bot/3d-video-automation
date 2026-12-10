#!/usr/bin/env python3
"""60 秒母版的新镜头配置：在已有配置（15 秒广告 / 试验片 / 250 转洗涤）上覆盖差异，写到 config/shots/<id>.json。
每个镜头由 tools/render_shot.py 搭场景 → 依次运行 pipeline 里的附加脚本 → 渲染帧。
画面规则：不带品牌、不标转速、不加密集水珠/气泡/颗粒；只演示用户确认过的功能。
用法: python3 tools/make_shots.py
"""
import copy, json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "config/shots"; OUT.mkdir(parents=True, exist_ok=True)
load = lambda n: json.load(open(ROOT / f"config/{n}.json"))


def merge(a, b):
    a = copy.deepcopy(a)
    for k, v in b.items():
        if isinstance(v, dict) and isinstance(a.get(k), dict) and not v.get("_replace"): a[k] = merge(a[k], v)
        else: a[k] = {kk: vv for kk, vv in v.items() if kk != "_replace"} if isinstance(v, dict) else v
    return a


def const(v, d): return [[0, v], [d, v]]


def lights(d, **kw):
    L = {k: const(1, d) for k in ("rim_l", "rim_r", "top", "key", "fill")}
    L.update({k: const(0, d) for k in ("streak", "inner", "stage", "world")})
    for k, v in kw.items(): L[k] = v if isinstance(v, list) else const(v, d)
    return L


def cam(*keys): return {"keys": [{"t": t, "pos": p, "target": g, "lens": l} for t, p, g, l in keys]}


INTERIOR_CLOTH = {"init_state": "build/clothes_state_f120.npy", "static": True, "cap_in": 99, "physics": {}, "water_forces": {}}
SHOTS = {}

# ---- E 倒 5ml 洗衣液（4 秒）：量杯到位后停住展示 5ml 高亮刻度，再倾倒进内桶 ----
d = 4.0
SHOTS["E_detergent"] = ("pilot_cloth", {
    "_doc": "母版 E：5ml 洗衣液直接倒进内桶（用户 2026-10-16），量杯停住展示 5ml 刻度（字卡在后期叠加）",
    "duration": d, "lid": const(95, d), "basket_rpm": const(0, d), "product_drop": const(0, d),
    "camera": cam((0, [0.10, 0.455, 0.20], [0.03, 0.42, 0.07], 70), (1.95, [0.095, 0.45, 0.19], [0.03, 0.42, 0.07], 72),
                  (2.6, [0.17, 0.53, 0.17], [0.005, 0.30, 0.02], 40), (d, [0.165, 0.525, 0.16], [0.005, 0.295, 0.02], 41)),
    "lights": lights(d, inner=1), "aspects": {"9x16": {"lens_mul": const(1.0, d)}},
    "cloth": {**INTERIOR_CLOTH, "water": const(0, d), "xray": const(0, d), "wash_light": const(0.8, d)},
    "detergent": {"ml": 5, "cup_from": [0.17, 0.53, 0.2], "cup_at": [0.03, 0.40, 0.07], "target": [0.0, 0.2, 0.0], "tilt_deg": 120,
                  "t_in": 0.0, "t_at": 0.7, "t_tilt": 2.0, "t_pour0": 2.4, "t_pour1": 3.1, "t_out": 3.8, "_replace": True},
    "pipeline": ["add_cloth", "add_detergent"], "samples": 16})

# ---- G 选程序（2.8 秒）：电源 → 按“程序”键切到 加热洗 → 启动 ----
d = 2.8
PANEL_CAM = cam((0, [0.0, 0.8, 0.34], [0, 0.335, -0.008], 50), (d, [0.0, 0.745, 0.30], [0, 0.335, -0.008], 50))
OTHERS = [[99, k] for k in ("std", "fast", "soak", "heat45", "heat95", "spin")]
SHOTS["G_panel"] = ("ad_15s", {
    "_doc": "母版 G：面板选程序（只用 UI 贴纸上的真实按键）。select 模式：按“程序”键逐个切换，只有当前程序全亮",
    "duration": d, "lid": const(0, d), "basket_rpm": const(0, d), "product_drop": const(0, d), "camera": PANEL_CAM,
    "lights": lights(d), "sweeps": [], "aspects": {"9x16": {"lens_mul": const(1.9, d)}},
    "panel": {"power_on": 0.2, "fade_in": 0.4, "idle": 0.2, "step_fade": 0.12, "select": True,
              "programs": [[0.85, "std"], [1.05, "fast"], [1.25, "soak"], [1.45, "heat45"]] + [o for o in OTHERS if o[1] not in ("std", "fast", "soak", "heat45")],
              "dry_on": 99, "digits": [[0.2, "8:88"]],
              "taps": [[0.2, "power"], [0.85, "clover"], [1.05, "clover"], [1.25, "clover"], [1.45, "clover"], [2.1, "playPause"]],
              "seq_t0": 0.0, "seq_t1": d, "px": 2048, "_replace": True},
    "panel_seq_dir": "build/shots/panel_G", "pipeline": [], "samples": 16})

# ---- G2 加烘干（1.6 秒）：加热洗已选中 → 按中间“烘干” → 显示 2:30 ----
d = 1.6
SHOTS["G2_dry"] = ("ad_15s", {
    "_doc": "母版 G2：6 种程序都能加烘干（用户 2026-10-13）——在已选程序上按中间“烘干”，数码显示 2:30（烘干 2.5 小时，用户确认）",
    "duration": d, "lid": const(0, d), "basket_rpm": const(0, d), "product_drop": const(0, d),
    "camera": cam((0, [0.0, 0.76, 0.31], [0, 0.335, -0.008], 50), (d, [0.0, 0.73, 0.285], [0, 0.335, -0.008], 50)),
    "lights": lights(d), "sweeps": [], "aspects": {"9x16": {"lens_mul": const(1.9, d)}},
    "panel": {"power_on": -1, "fade_in": 0.3, "idle": 0.2, "step_fade": 0.12, "select": True,
              "programs": [[-1, "heat45"]] + [o for o in OTHERS if o[1] != "heat45"],
              "dry_on": 0.45, "digits": [[-1, "8:88"], [0.45, "2:30"]], "taps": [[0.45, "dry"]],
              "seq_t0": 0.0, "seq_t1": d, "px": 2048, "_replace": True},
    "panel_seq_dir": "build/shots/panel_G2", "pipeline": [], "samples": 16})

# ---- G3 换成 95℃ 除菌洗（1.4 秒）：加热洗与除菌洗是两个独立程序（用户 2026-10-17 指出不能连在一起演示）→ 按一次“程序”键，选中从加热洗移到除菌洗 ----
d = 1.4
SHOTS["G3_heat95"] = ("ad_15s", {
    "_doc": "母版 G3：另选 95℃ 除菌洗（独立程序，不是加热洗升温）。select 模式，按“程序”键一次",
    "duration": d, "lid": const(0, d), "basket_rpm": const(0, d), "product_drop": const(0, d),
    "camera": cam((0, [0.0, 0.76, 0.31], [0, 0.335, -0.008], 50), (d, [0.0, 0.735, 0.29], [0, 0.335, -0.008], 50)),
    "lights": lights(d), "sweeps": [], "aspects": {"9x16": {"lens_mul": const(1.9, d)}},
    "panel": {"power_on": -1, "fade_in": 0.3, "idle": 0.2, "step_fade": 0.12, "select": True,
              "programs": [[-1, "heat45"], [0.45, "heat95"]] + [o for o in OTHERS if o[1] not in ("heat45", "heat95")],
              "dry_on": 99, "digits": [[-1, "8:88"]], "taps": [[0.45, "clover"]],
              "seq_t0": 0.0, "seq_t1": d, "px": 2048, "_replace": True},
    "panel_seq_dir": "build/shots/panel_G3", "pipeline": [], "samples": 16})

# ---- M 排水 + 脱水（4 秒）：水位降下 → 内桶升到高速（沿用 350 转的画面速度表现约 720 转脱水，用户 2026-10-17）----
d = 4.0
SHOTS["M_spin"] = ("pilot_wash250_only", {
    "_doc": "母版 M：排水后高速脱水。画面转速沿用 350 转（用户：那段转速可以用作甩干），不标转速；衣物从桶底甩到桶壁（两状态插值 + 运动模糊）",
    "duration": d, "lid": const(0, d), "basket_rpm": [[0, 0], [1.3, 0], [2.3, 350], [d, 350]], "product_drop": const(0, d),
    "camera": cam((0, [0.08, 0.76, 0.28], [0, 0.19, 0.0], 42), (d, [0.10, 0.745, 0.26], [0, 0.19, 0.0], 43)),
    "aspects": {"9x16": {"lens_mul": const(1.6, d)}}, "motion_blur": True,
    "cloth": {**INTERIOR_CLOTH, "water": [[0, 1], [1.3, 0], [d, 0]], "wash_light": const(1, d),
              "static_morph": {"state": "build/clothes_state_spinwall.npy", "keys": [[1.5, 0], [2.4, 1]]}},
    "pipeline": ["add_cloth"], "samples": 16})

# ---- N 烘干（5.5 秒）：透明上盖，风机 → PTC 发热 → 出风口 → 暖风吹进内桶；内桶同时慢转（用户 2026-10-16）----
d = 5.5
SHOTS["N_dry"] = ("pilot_wash250_only", {
    "_doc": "母版 N：烘干风路（用户确认 2026-10-16：风机 g80 → PTC g82 → 上盖出风口 g84 → 内桶；烘干时内桶也转）。气流用柔和的暖色光带表现，不画颗粒",
    "duration": d, "lid": const(0, d), "basket_rpm": [[0, 0], [0.6, 24], [d, 24]], "product_drop": const(0, d),
    "camera": cam((0, [0.15, 0.53, 0.25], [0.0, 0.265, 0.0], 40), (d, [0.135, 0.515, 0.225], [0.0, 0.26, 0.0], 41)),
    "aspects": {"9x16": {"lens_mul": const(1.2, d)}}, "keep_hidden_parts": [82],
    "cloth": {**INTERIOR_CLOTH, "water": const(0, d), "wash_light": const(0.8, d), "xray_keep": [80, 82, 83, 84, 85, 86], "xray_rim": 0.3, "xray": const(1.0, d)},   # 出风罩保持实体：PTC 装在罩内（用户 2026-10-17）
    "airflow": {"t_on": 0.5, "ptc_ramp": [0.4, 1.6], "speed": 0.55, "strength": 9.0, "r": [0.0016, 0.0036], "warm_w": 0.5, "gap": True},
    "pipeline": ["add_cloth", "add_airflow"], "samples": 16})

# ---- P 开盖即停（3.5 秒）：内桶转动中掀开上盖，内桶随即停下（上盖电磁开关，用户 2026-10-16）----
d = 3.5
SHOTS["P_lidstop"] = ("pilot_wash250_only", {
    "_doc": "母版 P：开盖即停。透明上盖下内桶在转 → 掀盖 → 内桶约 0.4 秒内停住",
    "duration": d, "lid": [[0, 0], [1.05, 0], [1.95, 85], [d, 85]], "basket_rpm": [[0, 60], [1.05, 60], [1.45, 0], [d, 0]], "product_drop": const(0, d),
    "panel": {"power_on": -1, "fade_in": 0.2, "idle": 0.2, "step_fade": 0.1, "select": True, "programs": [[-1, "heat45"]] + [o for o in OTHERS if o[1] != "heat45"],
              "dry_on": -1, "digits": [[-1, "2:30"]], "taps": [], "seq_t0": 0.0, "seq_t1": d, "px": 2048, "_replace": True},
    "panel_seq_dir": "build/shots/panel_P",
    "camera": cam((0, [0.0, 0.80, 0.26], [0, 0.22, 0.0], 36), (d, [0.0, 0.78, 0.24], [0, 0.23, 0.0], 36)),
    "aspects": {"9x16": {"lens_mul": const(1.65, d)}},
    "cloth": {**INTERIOR_CLOTH, "water": const(0, d), "wash_light": const(0.8, d), "xray": [[0, 0.95], [0.5, 0.95], [1.0, 0], [d, 0]]},   # 先变成不透明（只看到亮着的面板渐显），再掀盖
    "pipeline": ["add_cloth"], "samples": 16})

# ---- O 安装（5.5 秒）：背面三个接口（排水口 / 电源线 / 进水口，用户图一）→ 1.5cm 伸缩波纹排水管、白色 2 分 PE 进水管接龙头三通，三通下方照常接大洗衣机进水管 ----
d = 5.5
SHOTS["O_install"] = ("ad_15s", {
    "_doc": "母版 O：安装接口（用户 2026-10-16：排水管内径 1.5cm 伸缩波纹管；进水管白色 2 分 PE 管，龙头三通下方可接大洗衣机进水管）。管件、龙头、墙面为通用造型，无品牌",
    "duration": d, "lid": const(0, d), "basket_rpm": const(0, d), "product_drop": const(0, d),
    "camera": cam((0, [0.07, 0.11, -0.43], [0.0, 0.045, -0.13], 50), (2.2, [0.065, 0.12, -0.41], [0.0, 0.045, -0.13], 50),
                  (3.7, [0.12, 0.42, -0.86], [-0.18, 0.30, -0.18], 50), (d, [0.115, 0.425, -0.83], [-0.18, 0.30, -0.18], 50)),
    "lights": lights(d), "sweeps": [], "aspects": {"9x16": {"lens_mul": const(1.0, d)}},
    "install": {"wall_x": -0.42, "faucet_y": 0.56, "faucet_z": -0.22},
    "pipeline": ["add_install"], "samples": 16})

for sid, (base, ov) in SHOTS.items():
    c = merge(load(base), ov); c["shot_id"] = sid
    (OUT / f"{sid}.json").write_text(json.dumps(c, ensure_ascii=False, indent=1))
    print("写入", sid, c["duration"], "s", c.get("pipeline"))
