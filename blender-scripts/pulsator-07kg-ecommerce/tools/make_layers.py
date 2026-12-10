#!/usr/bin/env python3
"""生成 web/config/layers.json：电商图每个 3D 图层的机位、开盖角、面板状态、灯光、X 光与特效参数。

坐标：产品坐标（米，Y 上，正面 +Z = 出水嘴，观者右 +X，底脚 y=0）。orbit.az 从正面向右转的角度，el 俯角。
size 为最终像素（版式页 CSS 尺寸 × 2）；预览时 render_layers.py --scale 0.5 缩小渲染。
零件编号见 web/config/parts_map.json（沿用旧版编号）。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

BASKET = [36, 34, 38, 35, 68, 69, 96]
LID = [70, 71, 79, 75, 62, 88, 89, 90, 91, 92, 93, 94, 95, 76, 78, 80, 82, 84, 85, 83, 86, 81]
DRY = [80, 82, 84, 85, 83, 86]
SPRINGS = [7, 9, 11, 13, 15, 37, 40, 41, 42, 43, 44, 45]
SHELL = [61, 52, 60] + [28, 29, 30, 31, 39, 57, 58, 59]

PANEL_STD = {"on": True, "digits": "0:35", "active": "std"}
PANEL_DRY = {"on": True, "digits": "2:30", "active": "dry"}
PANEL_95 = {"on": True, "digits": "1:05", "active": "heat95"}
PANEL_45 = {"on": True, "digits": "0:45", "active": "heat45"}

# 棚拍灯光预设
L_HERO = {"key": {"pos": [-1.5, 2.8, 1.9], "int": 2.4}, "rim": {"pos": [1.9, 1.3, -1.5], "int": 1.8}, "fill": {"pos": [1.9, 0.7, 1.6], "int": 0.55}}
L_SOFT = {"key": {"pos": [-1.0, 3.4, 1.4], "int": 2.0}, "rim": {"pos": [1.8, 1.4, -1.6], "int": 1.4}, "fill": {"pos": [1.6, 0.8, 1.8], "int": 0.6}}
L_DARK = {"key": {"pos": [-1.6, 2.4, 1.2], "int": 1.6}, "rim": {"pos": [1.8, 1.0, -1.4], "int": 2.6, "color": "#dfe8ff"}, "fill": {"pos": [1.5, 0.5, 1.5], "int": 0.25}, "hemi": {"int": 0.15}}

GLASS_WARM = {"color": "#fff3ea", "opacity": 0.01, "rim": 0.2, "rimPow": 3.0, "rimColor": "#fff6ee", "specAlpha": 0.4, "env": 0.9, "ids": SHELL}
SEMI_WARM = {"color": "#ffe6cc", "opacity": 0.03, "rim": 0.3, "rimPow": 2.2, "rimColor": "#ffffff", "specAlpha": 0.4}
LAKE = {"type": "lake", "platform": [{"r": 0.36, "h": 0.05, "y": 0, "rim": 0.0016, "color": "#6b7079"}], "waterY": -0.035,
        "zenith": "#1d4f8c", "horizon": "#d2e1ee", "deep": "#1a4a80", "mountH": 0.08, "mountA": "#3f5068", "mountB": "#2b3a4e", "glowK": 0.35, "waveAmp": 0.22}
L_LAKE = {"key": {"pos": [-1.6, 2.6, 1.8], "int": 2.7}, "rim": {"pos": [1.8, 1.2, -1.6], "int": 2.6}, "fill": {"pos": [1.8, 0.6, 1.6], "int": 0.75}, "hemi": {"int": 0.45, "sky": "#dfeaff", "ground": "#8a96a6"}}


def orbit(az, el, dist, target, fov=26, shift=None):
    c = {"orbit": {"az": az, "el": el, "dist": dist, "target": target}, "fov": fov}
    if shift:
        c["shift"] = shift
    return c


def xray_hot(level, steam=True):
    """加热洗/除菌洗 X 光：透明机身（只留外壳、外桶、桶口圈），不锈钢内桶映出暖光，加热器发光，桶内热水+气泡（+蒸汽）。"""
    fx = [{"type": "water", "level": 0.232, "color": "#ff9a5a" if level > 0.7 else "#ffb47a", "opacity": 0.24, "emissive": "#ff5a1e" if level > 0.7 else "#ff7a30", "emissiveIntensity": 0.3 * level},
          {"type": "bubbles", "count": int(120 + 160 * level), "y0": 0.13, "y1": 0.23, "color": "#fff0e0", "size": [0.0008, 0.0026]}]
    if steam:
        fx.append({"type": "steam", "count": 70, "y0": 0.3, "y1": 0.47, "opacity": 0.07, "size": 0.07})
    return {
        "env": "warm", "envIntensity": 1.0, "exposure": 1.05, "shadow": {"opacity": 0, "contact": 0},
        "xray": {"glass": GLASS_WARM, "semi": {**SEMI_WARM, "ids": [0, 77]}, "solid": BASKET + [3, 70, 71]},
        "overrides": [{"ids": [36], "props": {"color": "#ffd8c0", "emissive": "#ff5a1e", "emissiveIntensity": 0.05 * level, "roughness": 0.2}},
                      {"ids": [34], "props": {"color": "#ffd9a0", "emissive": "#ffa030", "emissiveIntensity": 0.3 * level}}],
        "glow": [{"ids": [3], "color": "#ff3a0a", "intensity": 3.0 * level}],
        "fx": fx,
        "lights": {"key": {"pos": [-1.6, 2.6, 1.8], "int": 1.7, "color": "#ffe6cc"}, "rim": {"pos": [1.8, 1.2, -1.6], "int": 1.3, "color": "#ffc89a"},
                   "points": [{"pos": [0, 0.2, 0], "color": "#ff6a2a", "int": 0.25 + 0.15 * level, "distance": 0.25}, {"pos": [0.0, 0.22, 0.3], "color": "#ffb070", "int": 0.5, "distance": 0.7}]},
    }


def xray_dry():
    """烘干 X 光：上盖半透明露出风机/PTC（发热），内桶半透明不锈钢，热风条带从出风口卷入内桶。"""
    return {
        "env": "studio", "envIntensity": 1.0, "exposure": 1.05, "shadow": {"opacity": 0, "contact": 0},
        "xray": {"glass": GLASS_WARM, "semi": {**SEMI_WARM, "ids": [0, 77, 70, 71, 79]}, "solid": BASKET + DRY},
        "glow": [{"ids": [82], "color": "#ff5a14", "intensity": 2.4}],
        "overrides": [{"ids": [36], "props": {"transparent": True, "opacity": 0.5, "depthWrite": False}}, {"ids": [34], "props": {"transparent": True, "opacity": 0.6, "depthWrite": False}}],
        "show": [82],
        "fx": [{"type": "airflow", "ribbon": True, "color0": "#fff6ee", "color1": "#ff9a52", "opacity": 1.0, "width": 0.011, "head": 0.86, "fadeIn": 0.18,
                "spiral": {"count": 14, "yTop": 0.285, "yBottom": 0.13, "r0": 0.02, "r1": 0.09, "turns": 1.0, "start": [0, 0.29, 0.03], "startSpread": 0.04}},
               {"type": "airflow", "color0": "#ffffff", "color1": "#ff8a3a", "opacity": 0.8, "width": 0.0014, "head": 0.8,
                "spiral": {"count": 22, "yTop": 0.287, "yBottom": 0.14, "r0": 0.015, "r1": 0.085, "turns": 1.2, "start": [0, 0.292, 0.03], "startSpread": 0.03}}],
        "lights": {"key": {"pos": [-1.6, 2.6, 1.8], "int": 1.7, "color": "#fff0e0"}, "rim": {"pos": [1.8, 1.2, -1.6], "int": 1.2, "color": "#ffd8b0"}},
    }


L = {}
# ---------------- 主图 ----------------
L["M1_scene"] = {"size": [3840, 3840], "env": "cool", "envIntensity": 1.3, "exposure": 1.12, "world": LAKE,
                 "camera": orbit(26, 14, 1.9, [0, 0.19, 0], 30, [0.14, 0.04]), "panel": PANEL_STD, "panelBoost": 2.0, "panelEnv": 0.2, "lights": L_LAKE}
L["M2_hot"] = {"size": [3840, 3840], **xray_hot(1.0), "camera": orbit(14, 9, 1.5, [0, 0.165, 0], 26, [0, 0.05])}
L["M3_dry"] = {"size": [3840, 3840], **xray_dry(), "camera": orbit(16, 24, 1.6, [0, 0.19, 0], 27, [0.14, 0.07])}
L["M4_top"] = {"size": [3840, 2600], "env": "bright", "envIntensity": 1.1, "exposure": 1.1, "shadow": {"opacity": 0.22, "contact": 0.45},
               "camera": orbit(0, 46, 1.0, [0, 0.24, 0], 30, [0, 0.1]), "panel": PANEL_STD, "panelBoost": 1.8, "panelEnv": 0.18, "lights": L_SOFT}
L["M5_open"] = {"size": [3840, 3840], "env": "bright", "envIntensity": 1.15, "exposure": 1.12, "lid": 95, "shadow": {"opacity": 0.24, "contact": 0.45},
                "camera": orbit(28, 40, 1.4, [0, 0.25, -0.03], 27, [0.12, 0.07]), "steelEnv": 1.0, "lights": L_HERO}
# ---------------- 详情 ----------------
L["D01_scene"] = {**L["M1_scene"], "size": [3840, 7200], "camera": orbit(24, 10, 1.9, [0, 0.2, 0], 34, [0, 0.17])}
L["D03_basket"] = {"size": [3840, 3400], "env": "cool", "envIntensity": 1.2, "exposure": 1.1, "lid": 95, "shadow": {"opacity": 0, "contact": 0},
                   "camera": {"pos": [0.0, 0.62, 0.16], "target": [0, 0.2, -0.005], "fov": 34}, "steelEnv": 1.2,
                   "lights": {"key": {"pos": [0.3, 3.0, 0.8], "int": 2.2}, "rim": {"pos": [1.8, 1.4, -1.6], "int": 1.0}, "points": [{"pos": [0, 0.33, 0.05], "color": "#e8f0ff", "int": 0.6, "distance": 0.6}]}}
L["D04_top"] = {**L["M4_top"], "size": [3840, 3000], "camera": orbit(0, 48, 1.02, [0, 0.24, 0], 30, [0, 0.12])}
L["D05_warm"] = {"size": [3840, 4400], **xray_hot(0.45, steam=False), "camera": orbit(16, 10, 1.42, [0, 0.17, 0], 26, [0, 0.03])}
L["D06_hot"] = {"size": [3840, 4400], **xray_hot(1.0), "camera": orbit(14, 9, 1.42, [0, 0.17, 0], 26, [0, 0.03])}
L["D07_dry"] = {"size": [3840, 4400], **xray_dry(), "camera": orbit(18, 24, 1.3, [0, 0.19, 0], 27, [0, 0.03]),
                "project": [[0.0, 0.305, -0.03], [0.035, 0.305, 0.02], [0.05, 0.2, 0.05]], "project_labels": ["风机", "PTC 加热", "热风入桶"]}
L["D07_panel"] = {"size": [1400, 1400], "env": "studio", "exposure": 1.1, "panel": PANEL_DRY, "panelBoost": 2.0, "panelEnv": 0.12, "shadow": {"opacity": 0, "contact": 0},
                  "camera": {"pos": [0.0, 0.775, 0.045], "target": [0, 0.338, -0.005], "fov": 30}, "lights": L_SOFT}  # 近似俯拍：圆环外的 6 个程序键、3 个按键和文字都落在圆形小图内
L["D08_macro"] = {"size": [3840, 3600], "env": "bright", "envIntensity": 1.3, "exposure": 1.12, "lid": 95, "shadow": {"opacity": 0, "contact": 0}, "steelEnv": 1.15,
                  "camera": {"pos": [0.03, 0.43, 0.13], "target": [0.0, 0.17, -0.06], "fov": 40},
                  "lights": {"key": {"pos": [0.4, 3.0, 1.2], "int": 2.4}, "rim": {"pos": [1.8, 1.4, -1.6], "int": 1.0}, "points": [{"pos": [0.02, 0.36, 0.06], "color": "#ffffff", "int": 0.9, "distance": 0.6}]}}
L["D09_wash"] = {"size": [3840, 3600], "env": "bright", "envIntensity": 1.2, "exposure": 1.1, "lid": 95, "background": "#9aa4ae", "shadow": {"opacity": 0, "contact": 0},
                 "camera": {"pos": [0.0, 0.6, 0.2], "target": [0, 0.2, -0.01], "fov": 28}, "basket": 0.6,
                 "fx": [{"type": "vortex", "y": 0.22, "depth": 0.04, "radius": 0.094, "color": "#3fa4ff", "opacity": 0.62, "emissive": "#0a4c8c", "emissiveIntensity": 0.3, "sheets": 10, "sheetH": 0.035, "drops": 260, "dropH": 0.085}],
                 "lights": {"key": {"pos": [0.3, 3.0, 1.0], "int": 2.4}, "rim": {"pos": [1.8, 1.4, -1.6], "int": 1.2}, "points": [{"pos": [0, 0.36, 0.05], "color": "#e8f4ff", "int": 0.7, "distance": 0.6}]}}
L["D10_spin"] = {"size": [3840, 3200], "env": "cool", "envIntensity": 1.3, "exposure": 1.12, "lid": 95, "background": "#1b2433", "shadow": {"opacity": 0, "contact": 0},
                 "camera": {"pos": [0.0, 0.6, 0.17], "target": [0, 0.2, -0.01], "fov": 29}, "steelEnv": 1.25,
                 "motionBlur": {"samples": 24, "from": 0.0, "to": 0.55},
                 "lights": {"key": {"pos": [0.3, 3.0, 1.0], "int": 2.2}, "rim": {"pos": [1.8, 1.4, -1.6], "int": 1.6, "color": "#cfe0ff"}, "points": [{"pos": [0, 0.36, 0.05], "color": "#e8f0ff", "int": 0.7, "distance": 0.6}]}}
L["D11_rear"] = {"size": [3840, 3000], "env": "dark", "envIntensity": 1.4, "exposure": 1.15, "yaw": 180, "shadow": {"opacity": 0.35, "contact": 0.6},
                 "camera": {"pos": [0.0, 0.14, 0.62], "target": [0, 0.07, 0.1], "fov": 30}, "lights": L_DARK,
                 "project": [[0.041, 0.025, -0.128], [0.0, 0.026, -0.13], [-0.042, 0.03, -0.134]], "project_labels": ["排水口", "电源线", "进水口"]}
L["D12_open"] = {"size": [3840, 4000], "env": "bright", "envIntensity": 1.15, "exposure": 1.12, "lid": 95, "shadow": {"opacity": 0.24, "contact": 0.45},
                 "camera": orbit(18, 30, 1.32, [0, 0.29, -0.06], 28, [0, 0.04]), "lights": L_HERO,
                 "project": [{"part": 84, "at": [0.5, 0.5, 0.5]}, {"part": 79, "at": [0.12, 0.5, 0.5]}, {"part": 36, "at": [0.75, 1.0, 0.6]}]}
L["D13_springs"] = {"size": [3840, 3800], "env": "cool", "envIntensity": 1.0, "exposure": 1.05, "shadow": {"opacity": 0, "contact": 0},
                    "camera": orbit(30, 12, 1.32, [0, 0.16, 0], 26, [0, 0.03]),
                    "xray": {"glass": {"color": "#bfe3ff", "opacity": 0.012, "rim": 0.3, "rimPow": 2.6, "rimColor": "#9fd6ff", "specAlpha": 0.45, "ids": SHELL + [70, 71]},
                             "solid": SPRINGS, "semi": {"color": "#bfe3ff", "opacity": 0.04, "rim": 0.4, "rimPow": 2.2, "rimColor": "#bfe6ff", "specAlpha": 0.4, "ids": [0, 77] + BASKET}},
                    "glow": [{"ids": SPRINGS, "color": "#2fb8ff", "intensity": 0.9}],
                    "lights": {"key": {"pos": [-1.6, 2.6, 1.8], "int": 1.6, "color": "#e6f2ff"}, "rim": {"pos": [1.8, 1.2, -1.6], "int": 1.6, "color": "#bfe0ff"}}}
L_CLOSE = {"key": {"pos": [-1.6, 2.4, 1.2], "int": 1.8}, "rim": {"pos": [1.8, 1.0, -1.4], "int": 2.8, "color": "#dfe8ff"}, "fill": {"pos": [1.5, 0.5, 1.5], "int": 0.4}, "hemi": {"int": 0.2}}
L["D14_panel"] = {"size": [3400, 2200], "env": "dark", "envIntensity": 1.3, "exposure": 1.12, "panel": PANEL_STD, "panelBoost": 2.0, "panelEnv": 0.25, "shadow": {"opacity": 0, "contact": 0},
                  "camera": {"pos": [0.12, 0.56, 0.36], "target": [0, 0.33, -0.01], "fov": 26}, "lights": L_DARK, "background": "#141518"}
L["D14_spout"] = {"size": [1640, 1640], "env": "dark", "envIntensity": 1.5, "exposure": 1.1, "shadow": {"opacity": 0, "contact": 0}, "background": "#141518",
                  "camera": {"pos": [0.0, 0.40, 0.46], "target": [0, 0.305, 0.13], "fov": 20}, "lights": L_CLOSE}
L["D14_edge"] = {"size": [1640, 1640], "env": "dark", "envIntensity": 1.5, "exposure": 1.15, "shadow": {"opacity": 0, "contact": 0}, "background": "#141518",
                 "camera": {"pos": [0.46, 0.36, 0.40], "target": [0.13, 0.27, 0.12], "fov": 24}, "lights": L_CLOSE}
L["D14_base"] = {"size": [3400, 1600], "env": "dark", "envIntensity": 1.5, "exposure": 1.15, "shadow": {"opacity": 0.35, "contact": 0.6}, "background": "#141518",
                 "camera": {"pos": [0.40, 0.12, 0.60], "target": [0.06, 0.05, 0.1], "fov": 20}, "lights": L_CLOSE}
L["D15_front"] = {"size": [2600, 2800], "env": "bright", "envIntensity": 1.1, "exposure": 1.12, "panel": PANEL_STD, "panelBoost": 1.4, "shadow": {"opacity": 0.2, "contact": 0.5},
                  "camera": orbit(0, 6, 2.2, [0, 0.17, 0], 14), "lights": L_HERO,
                  "project": [[-0.1595, 0.0, 0.16], [0.1595, 0.0, 0.16], [-0.1595, 0.339, 0.16], [0.1595, 0.339, 0.16], [0.1595, 0.0, -0.16]],
                  "project_labels": ["左下前", "右下前", "左上前", "右上前", "右下后"]}

out = ROOT / "web/config/layers.json"
out.write_text(json.dumps(L, ensure_ascii=False, indent=1))
print("图层", len(L), out)
