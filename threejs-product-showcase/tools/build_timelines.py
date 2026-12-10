#!/usr/bin/env python3
"""生成三份 27 镜时间轴 JSON（web/config/timeline_A.json / _B / _C）。
JSON 是渲染（web/js/main.js）与声音（tools/make_audio.py）共用的唯一时间源；本脚本只是书写工具。
依据：导演修订分镜 02、声音转场 05、产品事实 01、审查补充 03。帧区间一律半开 [start,end)，镜内帧号相对 start。
机位：az 方位角（0=正面 +Z，正值=观者右侧 +X），el 俯仰角，dist 机位到目标点距离（米），target 世界坐标（米，y=0 为台面）。
焦段按 36mm 片门长边换算；数值已在真实模型包围盒上校准（A 319×339×319mm，B 300×332×323mm，C 318×679×339mm，C 抬升 0.42m）。
"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "web" / "config"
D = "$HOME/Documents/ClaudeCodeProjects"
TITLE_Y, TAG_POS = 0.80, [0.07, 0.072]


def K(frame, az, el, dist, target, focal=None, easing=None):
    k = {"frame": frame, "az": az, "el": el, "dist": dist, "target": target}
    if focal: k["focal"] = focal
    if easing: k["easing"] = easing
    return k


def cam(focal, keys, easing="linear", h169=None):
    c = {"projection": "perspective", "focalLengthMm": focal, "filmGaugeMm": 36, "coordinateConvention": "meters-y-up-front-positive-z",
         "positionDefinition": "orbit(az,el,dist) around target; calibrated on real model bounds", "easing": easing, "keyframes": keys}
    if h169: c["h169"] = h169
    return c


def act(channel, keys, easing="linear", note=None):
    a = {"channel": channel, "easing": easing, "keyframes": [{"frame": f, "value": v} for f, v in keys]}
    if note: a["note"] = note
    return a


def title(value, s, e, y=TITLE_Y, tone=None):
    t = {"style": "title", "value": value, "startFrame": s, "endFrame": e, "positionNormalized": [0.5, y], "positionH169": [0.5, 0.84], "maxWidthNormalized": 0.84, "animation": "opacity-only", "fadeFrames": 6}
    if tone: t["tone"] = tone
    return t


def tag(value, s, e, kind=None, fade=4):
    t = {"style": "tag", "value": value, "startFrame": s, "endFrame": e, "positionNormalized": TAG_POS, "positionH169": [0.06, 0.09], "animation": "opacity-only", "fadeFrames": fade}
    if kind: t["kind"] = kind
    return t


def vtag(value, s, e, first=False):
    """角落小标签（配色/版本）：与剪辑点同帧切换（不淡化），片中第一个可淡入。"""
    return tag(value, s, e, kind="variant", fade=4 if first else 0)


EV08 = {"path": "$HOME/Documents/Codex/2026-11-13/洗衣机_千问导演交付/08_白灰双色与双桶横版_导演执行补丁.md", "locator": "镜头时间表 / 配色实现与证据边界 / C横版资产与装配", "type": "director-patch (用户确认：三款白/灰可选，双桶横/竖可选)"}


def cue(cid, sfx, s, e, gain=-18.0):
    return {"id": cid, "sfx": sfx, "startFrame": s, "endFrame": e, "type": "designed-sfx", "gainDb": gain, "sourcePath": None, "source": "tools/make_audio.py 代码合成"}


def shot(sid, start, end, camera, view="real", actions=None, text=None, cues=None, tin="cut", note=None, evidence=None, views=None, bgm=None, checks=None, substitution=None):
    s = {"schemaVersion": "director-shot-1.0", "id": sid, "start": start, "end": end, "durationFrames": end - start,
         "startSeconds": round(start / 30, 4), "endSeconds": round(end / 30, 4), "camera": camera, "view": view,
         "actions": actions or [], "text": text or [],
         "audio": {"voiceover": False, "isProductNoiseEvidence": False, "bgm": {"trackId": sid[0] + "-theme", "continuousAcrossShots": True, "note": bgm or ""}, "cues": cues or []},
         "transition": {"in": {"type": tin, "durationFrames": 12 if tin == "fade-from-background" else 0}, "out": {"type": "cut", "durationFrames": 0}, "addsTimelineFrames": False},
         "evidence": evidence or [], "acceptance": checks or [], "substitution": substitution}
    if views: s["views"] = views
    if note: s["directorNote"] = note
    return s


def wrap(pid, label, sources, shots, bpm_note):
    return {"schemaVersion": "director-timeline-1.0", "product": {"id": pid, "label": label, **sources, "sourceReadOnly": True, "semanticMappingStatus": "verified-at-load (web/js/products.js; asset_mapping.json)"},
            "fps": 30, "timelineDurationFrames": 1350, "durationSeconds": 45, "fadeInFrames": 12, "fadeOutFrames": 12,
            "formats": {"v916": {"preview": [1080, 1920], "final": [2160, 3840], "status": "preview-rendered-this-round"},
                        "h169": {"preview": [1920, 1080], "final": [3840, 2160], "status": "config-only: 字幕锚点 positionH169 已留；逐镜横版机位 camera.h169 尚未校准，本轮不出横版片"}},
            "audio": {"sampleRate": 48000, "channels": 2, "bpm": 80, "voiceover": False, "note": bpm_note, "isProductNoiseEvidence": False},
            "variants": "白色 / 灰色 可选（用户确认，导演补丁 08）；颜色的精确色值与部件范围为预览示意，尚未按实物色卡校准",
            "renderBackend": "Three.js r180 WebGLRenderer (rasterization, PMREM environment, shadow maps, MSAA+2x supersampling); not ray tracing",
            "shots": shots}


# =============================================================================================== A
def build_A():
    ev_fact = {"path": f"{D}/川科特_3D_Commercial_Studio/library/products/07kg-xihong/product.json", "locator": "capacity, structure, features, model", "type": "local-product-record"}
    ev_map = {"path": f"{D}/波轮洗衣机0.7kg_电商图/web/config/parts_map.json", "locator": "doors.lid, drums.basket, functions_geometry", "type": "verified-part-map"}
    ev_lid = {"path": f"{D}/波轮洗衣机0.7kg_电商图/reference/实拍_上盖内侧.png", "locator": "whole-image", "type": "product-photo"}
    C0 = [0, 0.185, 0]
    S = []
    S.append(shot("A1", 0, 90, cam(50, [K(0, 30, 13, 1.46, C0), K(89, 25, 13, 1.32, C0)]),
        actions=[act("lookKey", [(0, 0.12), (44, 1.0)], "smoothstep"), act("lookEnv", [(0, 0.22), (48, 1.0)], "smoothstep"), act("lookRim", [(0, 1.9), (60, 1.0)], "smoothstep"), act("lookFill", [(0, 0.3), (44, 1.0)], "smoothstep")],
        text=[title("0.7kg 小件专洗", 24, 86)], cues=[cue("a1-rise", "riser", 0, 60, -20), cue("a1-ping", "glassPing", 40, 80, -19)], tin="fade-from-background",
        bgm="冷色延音渐入", evidence=[ev_fact], checks=["3 秒内整机清楚可见", "内桶静止", "灰机身/黑玻璃盖/黑底座"]))
    S.append(shot("A2", 90, 210, cam(85, [K(0, -20, 30, 0.86, [0.0, 0.305, 0.105]), K(119, 13, 25, 0.82, [0.0, 0.305, 0.105])]),
        actions=[act("lookEnvRot", [(0, -18), (119, 14)]), act("lookKey", [(0, 0.42), (119, 0.42)]), act("lookEnv", [(0, 0.7), (119, 0.7)]), act("lookExposure", [(0, 0.8), (119, 0.8)])],
        text=[title("精巧结构", 12, 110)], cues=[cue("a2-ping", "glassPing", 52, 92, -20)], bgm="加入稀疏 80BPM 脉冲",
        note="85mm 微距弧移；未做景深模拟（预览版局限），焦点转移以构图重心从 V 形凹口移向玻璃盖表示",
        evidence=[ev_fact], checks=["浅灰口沿不是镀铬", "机身不是黑玻璃"]))
    S.append(shot("A3", 210, 360, cam(50, [K(0, 22.5, 19, 1.6, [0, 0.285, -0.02]), K(149, 37.5, 19, 1.6, [0, 0.285, -0.02])], easing="smootherstep"),
        actions=[act("lidDeg", [(0, 0), (6, 0), (54, 95), (98, 95), (144, 0)], "smootherstep", "后铰链 parts_map.doors.lid.hinge；开至约 95°"), act("lookFill", [(0, 1), (54, 1.5), (98, 1.5), (144, 1)], "smoothstep")],
        text=[title("无内盖 投取方便", 9, 141)], cues=[cue("a3-open", "lidOpen", 6, 54, -18), cue("a3-close", "lidClose", 140, 150, -16)],
        bgm="脉冲保持", evidence=[ev_fact, ev_map, ev_lid], checks=["停机开盖，内桶全程静止", "尾帧回到闭合", "盖内无外露导线（g81/g82 按原配置隐藏）"]))
    S.append(shot("A4", 360, 540, cam(40, [K(0, 16, 46, 1.12, [0, 0.215, 0]), K(179, 4, 56, 0.86, [0, 0.215, 0])], easing="smoothstep"), view="basket",
        actions=[act("basketRpm", [(0, 0), (6, 0), (20, 40), (84, 40), (98, 0), (104, 0), (118, -40), (170, -40), (179, 0)], "linear", "整个内桶正反转（无独立波轮）；约 3 秒换向为历史记录，画面不标转速"),
                 act("water", [(0, 0.42), (179, 0.42)])],
        text=[tag("结构示意", 0, 180), title("不锈钢菱形压纹", 12, 170)], cues=[cue("a4-water", "water", 6, 178, -24), cue("a4-tick1", "tick", 98, 108, -22), cue("a4-tick2", "tick", 172, 180, -22)],
        bgm="增加细节律动", evidence=[ev_fact, ev_map], checks=["不穿过未透明化实体", "无独立小波轮", "换向含平滑减速"],
        note="外壳/上盖/外桶以菲涅尔轮廓示意，内桶为真实实体；水面为后期示意层"))
    S.append(shot("A5", 540, 690, cam(65, [K(0, 52, 5, 1.42, [0.01, 0.15, 0]), K(149, 52, 5, 1.42, [0.01, 0.15, 0])]), view="heat",
        actions=[act("basketRpm", [(0, 0), (10, 0), (24, 30), (70, 30), (84, 0), (92, 0), (106, -30), (140, -30), (149, 0)]), act("water", [(0, 0.42), (149, 0.42)]),
                 act("heatGlow", [(0, 0), (12, 0), (48, 1), (149, 1)], "smoothstep", "桶底加热件 g3；小范围暖色")],
        text=[tag("结构示意", 0, 150),
              {"style": "card", "big": "45", "unit": "℃", "value": "加热洗", "startFrame": 16, "endFrame": 144, "positionNormalized": [0.29, 0.705], "positionH169": [0.36, 0.72], "fadeFrames": 6},
              {"style": "card", "big": "95", "unit": "℃", "value": "高温洗", "startFrame": 46, "endFrame": 144, "positionNormalized": [0.71, 0.705], "positionH169": [0.64, 0.72], "fadeFrames": 6},
              {"style": "note", "value": "两个独立程序", "startFrame": 60, "endFrame": 144, "positionNormalized": [0.5, 0.868], "positionH169": [0.5, 0.92], "fadeFrames": 6}],
        cues=[cue("a5-card45", "chime", 16, 46, -19), cue("a5-card95", "chime2", 46, 76, -19), cue("a5-water", "water", 10, 148, -27)],
        bgm="和声缓慢变暖", evidence=[ev_fact, ev_map], checks=["两张字卡并列，不画 45→95 升温", "无顶部热风同时工作", "温度属于水洗程序"]))
    S.append(shot("A6", 690, 840, cam(40, [K(0, 38, 42, 0.62, [0, 0.292, 0.0]), K(149, 22, 36, 0.54, [0, 0.292, 0.0])], easing="smoothstep"), view="dryLid",
        actions=[act("airflow", [(0, 0), (10, 0), (50, 1), (149, 1)], "smoothstep")],
        text=[tag("原理示意", 0, 150), title("盖内热风烘干", 12, 141)], cues=[cue("a6-air", "air", 10, 150, -22)], bgm="暖色延音替换水洗动机",
        evidence=[ev_fact, ev_map, ev_lid], checks=["风机→PTC→出风口→内桶，仅沿已知路径", "桶底加热停用", "盖保持闭合"],
        note="盖外壳以轮廓示意（局部去壳），风机 g80 / PTC g82 / 罩 g84 g85 / 挡片 g83 g86 为真实零件"))
    S.append(shot("A7", 840, 990, cam(50, [K(0, 22, 34, 0.98, [0, 0.235, 0]), K(149, 14, 30, 1.1, [0, 0.235, 0])]), view="dryLid",
        actions=[act("airflow", [(0, 1), (40, 0.78), (149, 0.78)], "smoothstep", "降低示意亮度"), act("basketRpm", [(0, 14), (149, 14)], "linear", "烘干时内桶低速转动")],
        text=[tag("原理示意", 0, 150), title("盖内热风烘干", 0, 141)], cues=[cue("a7-air", "air", 0, 150, -24)], bgm="不再加层",
        evidence=[ev_fact, ev_map], checks=["无回风管/排湿口", "无温度/效率/均匀承诺", "单向气流进入内桶"]))
    S.append(shot("A8", 990, 1140, cam(35, [K(0, 204, 15, 1.02, [0, 0.14, 0]), K(149, 192, 11, 1.36, [0, 0.14, 0])], easing="easeOutSoft"),
        actions=[act("lookRim", [(0, 0.35), (149, 0.35)]), act("lookEnvRot", [(0, 180), (149, 180)], "linear", "背面机位：把柔光箱环境转到背面，接口受光清楚")],
        text=[title("小件专洗", 12, 141),
              {"style": "pin", "value": "排水口", "anchor": "drain", "offset": [-0.19, 0.075], "pad": 7.5, "startFrame": 30, "endFrame": 141, "fadeFrames": 6},
              {"style": "pin", "value": "电源线", "anchor": "power", "offset": [0.0, 0.105], "pad": 3.2, "startFrame": 40, "endFrame": 141, "fadeFrames": 6},
              {"style": "pin", "value": "进水口", "anchor": "inlet", "offset": [0.19, 0.075], "pad": 7.5, "startFrame": 50, "endFrame": 141, "fadeFrames": 6}],
        cues=[cue("a8-sweep", "sweep", 0, 40, -22)], bgm="减少脉冲，保留和声", evidence=[ev_fact, ev_map],
        checks=["不暗示免接水", "不虚构水管接头", "接口位置取自真实零件 g32 / g23 g24 / g27"],
        note="CAD 中没有外接进水管、排水管延伸段与电源线实体，本镜按真实背面接口加标注，不建模外接管线（见降级记录）"))
    S.append(shot("A9", 1140, 1350, cam(50, [K(0, 46, 12, 1.38, C0), K(209, 38, 11, 1.26, C0)]),
        actions=[act("lookEnvRot", [(0, 0), (209, 26)]), act("colorAlt", [(0, 0), (104, 0), (105, 1), (209, 1)], "linear", "0=灰色（默认，g61 实拍哑光中灰塑料）；1=白色（只换 g61 的材质副本）。第 105 帧硬切，相机与背景连续")],
        text=[vtag("灰色", 0, 105, first=True), vtag("白色", 105, 210), title("白色 / 灰色 可选", 12, 210)],
        cues=[cue("a9-ping", "glassPing", 0, 40, -20), cue("a9-color", "chime", 105, 135, -21)], bgm="主题自然收束，末 30 帧渐出",
        evidence=[ev_fact, EV08], checks=["完整轮廓", "[1140,1245) 灰色 / [1245,1350) 白色，同机位匹配剪辑", "只换机壳 g61；口沿/黑玻璃盖/盖沿/底座不变", "盖闭合、内桶静止、无示意特效", "末 12 帧回到底色"],
        note="白色版的精确部件范围与实物白色尚未校色：配色示意待实物校色（写入 QA，不上画面）"))
    return wrap("07kg-xihong", "0.7kg 顶开盖波轮机", {"assets": "web/assets/A/base0-2.glb（新版 OBJ 派生，92 零件）", "partMapPath": f"{D}/波轮洗衣机0.7kg_电商图/web/config/parts_map.json"}, S, "A 偏冷：D 小调延音 + 稀疏脉冲 + 玻璃泛音")


# =============================================================================================== B
def build_B():
    ev_spec = {"path": f"{D}/川科特_3D_Commercial_Studio/library/products/09kg-single/spec/DS05_程序摘要.md", "locator": "第48–76行 用户确认（2026-11-04）", "type": "local-product-record"}
    ev_map = {"path": f"{D}/单筒洗衣机_功能演示/web/config/parts_map.json", "locator": "doors.main, drums.main, corrections, functions_geometry", "type": "verified-part-map"}
    ev_panel = {"path": f"{D}/川科特_3D_Commercial_Studio/library/products/09kg-single/panel/panel_on_032_standard_DS05.png", "locator": "whole-image", "type": "panel-reference"}
    C0 = [0, 0.205, 0.06]
    S = []
    S.append(shot("B1", 0, 90, cam(50, [K(0, 22, 8, 1.66, C0), K(89, 17, 8, 1.52, C0)]),
        text=[title("0.9kg 小件专洗", 24, 86)], cues=[cue("b1-hit", "softHit", 0, 40, -20), cue("b1-air", "airTex", 10, 60, -28)], tin="fade-from-background",
        bgm="暖白主题延音渐入", evidence=[ev_map], checks=["门闭合、筒静止、面板熄灭", "白机身不过曝"]))
    S.append(shot("B2", 90, 240, cam(85, [K(0, -3, 1, 0.80, [0, 0.207, 0.22]), K(149, 4, 2, 0.74, [0, 0.207, 0.22])]),
        actions=[act("panelT", [(0, 0), (149, 149 / 30)], "linear", "面板脚本时间（秒）：0.5–1.7 长按电源示意，1.7 点亮（标准 0:32），2.75 程序键→快洗 0:26，3.7 程序键→加热 0:35")],
        text=[title("长按开机 程序切换", 12, 141, tone="plate")], cues=[cue("b2-on", "uiTone", 51, 81, -20), cue("b2-prog1", "uiTone2", 82, 104, -21), cue("b2-prog2", "uiTone2", 111, 133, -21)],
        bgm="稀疏脉冲", evidence=[ev_spec, ev_panel], checks=["35/45/55 不出现 ℃", "不点击上排程序图标，只按“程序”键", "不演示调节"],
        note="提示音为后期设计，不是产品实录；长按时长为示意"))
    S.append(shot("B3", 240, 390, cam(45, [K(0, 24, 9, 1.98, [-0.1, 0.2, 0.12]), K(149, 38, 9, 1.98, [-0.1, 0.2, 0.12])], easing="smootherstep"),
        actions=[act("doorDeg", [(0, 0), (6, 0), (58, 100), (98, 100), (144, 0)], "smootherstep", "左铰链 parts_map.doors.main.hinge；开启角度 100°（原配置上限 105°，沿用双筒实拍推定）")],
        text=[title("圆角机身", 9, 141)], cues=[cue("b3-open", "doorOpen", 6, 58, -18), cue("b3-close", "doorClose", 140, 150, -16)],
        bgm="保持同一音乐底", evidence=[ev_map], checks=["停机空桶开门", "右侧锁扣可见", "旧蓝光孔已补平、模块在新位置", "尾帧门已关"]))
    S.append(shot("B4", 390, 540, cam(40, [K(0, 14, 8, 1.3, [0, 0.207, 0.1]), K(149, 5, 6, 0.96, [0, 0.207, 0.1])], easing="smoothstep"), view="real",
        views=[{"frame": 0, "view": "real"}, {"frame": 24, "view": "drum"}],
        actions=[act("panelT", [(0, 100), (149, 100)], "linear", "运行中面板（清洗中）；仅在前 24 帧实体门可见时显示"),
                 act("drumRpm", [(0, 0), (30, 0), (44, 44), (82, 44), (94, 0), (100, 0), (112, -44), (140, -44), (149, 0)]), act("water", [(0, 0), (23, 0), (24, 0.42), (149, 0.42)], "step")],
        text=[tag("结构示意", 24, 150), title("不锈钢内桶", 30, 141)], cues=[cue("b4-water", "water", 30, 148, -25), cue("b4-tick", "tick", 94, 104, -22)],
        bgm="温和节奏层", evidence=[ev_map], checks=["先门闭合实体画面，再硬切结构示意", "不穿实体玻璃", "提升筋白色"]))
    S.append(shot("B5", 540, 690, cam(50, [K(0, 7, 5, 0.92, [0, 0.2, 0.12]), K(149, 4, 5, 0.88, [0, 0.2, 0.12])]), view="drum",
        actions=[act("clothFrame", [(0, 0), (149, 109)], "linear", "预烘焙布料片段 S05S06 第 0–109 帧，按 109/149 匀速回放；内桶转角取烘焙时同一条转速曲线，衣物与提升筋逐帧对应"),
                 act("water", [(0, 0.36), (149, 0.36)])],
        text=[tag("结构示意", 0, 150), title("专属小件洗护", 9, 141)], cues=[cue("b5-cloth", "clothWater", 10, 148, -24)], bgm="音乐稳定",
        evidence=[ev_map, {"path": f"{D}/双桶洗衣机_功能演示/web/assets/garments/sim/S05S06.json", "locator": "Blender 布料模拟烘焙（同款内桶 Ø190.4、三条提升筋）", "type": "baked-simulation"}],
        checks=["不写/不暗示无缠绕、静音", "衣物确定性回放", "衣物为内裤（原项目衣物口径之一）"]))
    S.append(shot("B6", 690, 840, cam(60, [K(0, -13, 6, 1.12, [0, 0.205, 0.1]), K(149, -8, 6, 1.06, [0, 0.205, 0.1])]), view="drum",
        actions=[act("clothFrame", [(0, 80), (25, 105), (28, 108), (68, 108), (149, 189)], "linear", "洗涤末段（片段 80–105）→ 停转（105–108，烘焙转速曲线 18.10–18.25s 为零转速区）→ 排水期间固定在片段第 108 帧（桶与衣物都不动）→ 水排空后才推进到脱水（108→189，1:1 回放）"),
                 act("water", [(0, 0.36), (30, 0.36), (68, 0.0), (149, 0.0)], "smoothstep", "停转后排水，水排空后才进入脱水")],
        text=[tag("结构示意", 0, 150), title("洗涤 / 独立脱水", 9, 141)], cues=[cue("b6-water", "water", 0, 30, -26), cue("b6-drain", "drain", 30, 70, -22), cue("b6-spin", "spin", 72, 150, -23)],
        bgm="节奏不加速", evidence=[ev_map], checks=["阶段先后清楚", "门一直关闭", "不标转速", "排水完成前不进入脱水"]))
    S.append(shot("B7", 840, 990, cam(65, [K(0, 32, 30, 1.3, [0, 0.235, 0.085]), K(149, 22, 26, 1.18, [0, 0.235, 0.085])], easing="smoothstep"), view="dry",
        actions=[act("airflow", [(0, 0), (8, 0), (48, 1), (149, 1)], "smoothstep"), act("clothFrame", [(0, 0), (149, 0)], "linear", "衣物静置（片段第 0 帧）；本镜内桶不转")],
        text=[tag("原理示意", 0, 150), title("热风烘干", 12, 141)], cues=[cue("b7-air", "air", 8, 150, -22)], bgm="暖色和声替换",
        evidence=[ev_map], checks=["不虚构回风管", "不写 65℃/杀菌/巴氏除菌", "PTC g30 位置为原配置注明的推定"],
        note="风机 g6、PTC 罩 g27、弯头风道 g28、法兰 g31 为真实零件；气流只画 风机→PTC→弯头→法兰→外桶顶部前方进风口→门内侧→内桶"))
    S.append(shot("B8", 990, 1140, cam(35, [K(0, -32, 12, 1.42, [0, 0.19, 0.05]), K(149, -24, 10, 1.9, [0, 0.19, 0.05])], easing="easeOutSoft"),
        text=[title("0.9kg 小件专洗", 12, 141)], cues=[cue("b8-sweep", "sweep", 0, 40, -22)], bgm="减少节奏层",
        evidence=[ev_map], checks=["机器不运行", "不给安装/台面脱水/免安装建议", "只作棚拍尺度展示"]))
    S.append(shot("B9", 1140, 1350, cam(50, [K(0, 7, 5, 1.6, C0), K(209, 0, 4, 1.46, C0)]),
        actions=[act("lookEnvRot", [(0, -16), (209, 10)]), act("colorAlt", [(0, 0), (104, 0), (105, 1), (209, 1)], "linear", "0=白色（默认，暖白缎面）；1=灰色（只换机壳 g0 / 前面板 g19 / 面框 g5 / 后格栅 g37 的机身色材质副本）")],
        text=[vtag("白色", 0, 105, first=True), vtag("灰色", 105, 210), title("白色 / 灰色 可选", 12, 210)],
        cues=[cue("b9-ping", "glassPing", 0, 40, -20), cue("b9-color", "chime", 105, 135, -21)], bgm="末 30 帧平滑收束",
        evidence=[ev_map, EV08], checks=["[1140,1245) 白色 / [1245,1350) 灰色", "黑玻璃门、门内壳、提升筋、铰链不随机身变灰", "门闭合、筒静止、面板熄灭", "无品牌型号", "末 12 帧淡出"],
        note="灰色无产品级实拍/材质表，预览取 A 款实拍灰同一配方：配色示意待实物校色"))
    return wrap("09kg-single", "0.9kg 前开单滚筒", {"assets": "web/assets/B/base0-3.glb（60 零件，含 blue_light_relocated 校正与门内壳补孔）", "partMapPath": f"{D}/单筒洗衣机_功能演示/web/config/parts_map.json"}, S, "B 偏暖：F 大调延音 + 稀疏脉冲")


# =============================================================================================== C
def build_C():
    ev_map = {"path": f"{D}/双桶洗衣机_功能演示/web/config/parts_map.json", "locator": "doors, drums, corrections, tub_assembly", "type": "verified-part-map"}
    ev_closed = {"path": f"{D}/双桶_小衣服搬家记/02_参考图/prod_closed.jpg", "locator": "whole-image", "type": "product-photo"}
    ev_open = {"path": f"{D}/双桶_小衣服搬家记/02_参考图/prod_open.jpg", "locator": "whole-image", "type": "product-photo"}
    ev_handle = {"path": f"{D}/双桶_小衣服搬家记/02_参考图/ref_门把手_用户提供.png", "locator": "whole-image", "type": "product-photo"}
    CY = 0.76  # 机身竖直中心（底面抬升 0.42 + 半高 0.34）
    T2 = [0, 0.72, 0.08]
    S = []
    S.append(shot("C1", 0, 90, cam(50, [K(0, -15, 4, 2.0, [0, 0.7, 0.05]), K(89, -11, 4, 1.84, [0, 0.7, 0.05])]),
        text=[title("上下双筒 分区洗护", 24, 86)], cues=[cue("c1-hit", "softHit", 0, 40, -20), cue("c1-ping", "glassPing", 36, 76, -20)], tin="fade-from-background",
        bgm="中性主题缓入", evidence=[ev_map, ev_closed], checks=["真实模型，非 proxy", "不画支架", "双门关闭、两筒静止"]))
    S.append(shot("C2", 90, 240, cam(60, [K(0, 28, 6, 1.98, [-0.13, 0.9, 0.12]), K(149, 37, 6, 1.98, [-0.13, 0.9, 0.12])], easing="smootherstep"),
        actions=[act("doorUpperDeg", [(0, 0), (8, 0), (58, 100), (104, 100), (146, 0)], "smootherstep", "左铰链 parts_map.doors.upper.hinge"), act("focusUpper", [(0, 0), (58, 0.5), (104, 0.5), (146, 0)], "smoothstep")],
        text=[title("上筒 贴身小件", 9, 141, y=0.105)], cues=[cue("c2-open", "doorOpen", 8, 58, -18), cue("c2-close", "doorClose", 142, 150, -16)],
        bgm="稀疏高音点", evidence=[ev_map, ev_open], checks=["左铰链、右把手", "下门关闭静止", "空桶停机"]))
    S.append(shot("C3", 240, 390, cam(60, [K(0, 28, 9, 1.98, [-0.13, 0.62, 0.12]), K(149, 37, 9, 1.98, [-0.13, 0.62, 0.12])], easing="smootherstep"),
        actions=[act("doorLowerDeg", [(0, 0), (8, 0), (58, 100), (104, 100), (144, 0)], "smootherstep", "左铰链 parts_map.doors.lower.hinge"), act("focusLower", [(0, 0), (58, 0.5), (104, 0.5), (144, 0)], "smoothstep")],
        text=[title("下筒 袜子分区", 9, 141)], cues=[cue("c3-open", "doorOpen2", 8, 58, -18), cue("c3-close", "doorClose", 140, 150, -16)],
        bgm="同音色、音高略变", evidence=[ev_map, ev_open], checks=["上门已关", "下门展示后关好", "顺序开门只是镜头安排"]))
    camC = lambda n: cam(45, [K(0, -11, 4, 1.95, T2), K(n - 1, -7, 4, 1.86, T2)])
    S.append(shot("C4", 390, 570, cam(45, [K(0, -12, 4, 1.66, T2), K(179, -9, 4, 1.58, T2)]), view="real",
        views=[{"frame": 0, "view": "real"}, {"frame": 18, "view": "upper"}],
        actions=[act("drumUpperRpm", [(0, 0), (26, 0), (40, 44), (88, 44), (100, 0), (106, 0), (118, -44), (179, -44)], "linear", "仅上筒洗涤正反转"),
                 act("waterUpper", [(0, 0), (17, 0), (18, 0.42), (179, 0.42)], "step"), act("focusUpper", [(0, 0), (17, 0), (18, 0.8), (179, 0.8)], "step"), act("lookKey", [(0, 1), (17, 1), (18, 0.82), (179, 0.82)], "step")],
        text=[tag("结构示意", 18, 180), title("上筒 贴身小件", 24, 170)], cues=[cue("c4-water", "water", 26, 180, -25), cue("c4-tick", "tick", 100, 110, -22)],
        bgm="主题脉冲稳定", evidence=[ev_map], checks=["双门闭合", "下筒静止、无运行音效", "不给真实玻璃虚构透明度（硬切到结构示意）", "不写互不干扰"]))
    S.append(shot("C5", 570, 660, cam(45, [K(0, -9, 4, 1.58, T2), K(89, -7.5, 4, 1.54, T2)]), view="upper",
        actions=[act("drumUpperRpm", [(0, -44), (20, -22), (38, -7), (54, 0), (89, 0)], "linear", "上筒减速至完全停止；尾部 ≥9 帧两筒均静止"),
                 act("waterUpper", [(0, 0.42), (89, 0.42)]), act("focusUpper", [(0, 0.8), (54, 0.8), (89, 0)], "smoothstep"), act("lookKey", [(0, 0.82), (54, 0.82), (89, 1)], "smoothstep")],
        text=[tag("结构示意", 0, 90)], cues=[cue("c5-waterout", "waterOut", 0, 60, -26)], bgm="音乐仍连续",
        evidence=[ev_map], checks=["中间留可识别静止帧", "下筒仍静止", "片段间为时间省略，不代表真实周期"]))
    S.append(shot("C6", 660, 840, cam(45, [K(0, -9, 4, 1.58, T2), K(179, -6, 4, 1.5, T2)]), view="lower",
        actions=[act("drumLowerRpm", [(0, 0), (9, 0), (60, 140), (150, 140), (176, 0), (179, 0)], "linear", "仅下筒脱水视觉转动；首 9 帧静止；不标转速"),
                 act("focusLower", [(0, 0.8), (150, 0.8), (179, 0)], "smoothstep"), act("lookKey", [(0, 0.82), (150, 0.82), (179, 1)], "smoothstep")],
        text=[tag("结构示意", 0, 180), title("下筒 袜子分区", 12, 170)], cues=[cue("c6-spin", "spin", 9, 178, -23)], bgm="主题脉冲恢复，不更快",
        evidence=[ev_map], checks=["上筒静止", "下筒为已排水状态（无水体）", "无两筒同时转", "不写独立风道"]))
    S.append(shot("C7", 840, 900, cam(35, [K(0, -26, -5, 1.7, [0, 0.62, 0.05]), K(59, -21, 1, 2.25, [0, 0.54, 0.05])], easing="easeOutSoft"),
        text=[title("壁挂安装 释放台面", 5, 56)], cues=[cue("c7-sweep", "sweep", 0, 36, -22)], bgm="降低节奏密度",
        evidence=[ev_map, EV08], checks=["两筒静止", "不画受力线/承重测试/支架构造", "字幕只适用于这张竖版画面"],
        note="壁挂为“带甩干款需壁挂”的项目记录；离台高度 0.42m 仅为展示构图，不是安装尺寸"))
    S.append(shot("C8", 900, 1020, cam(85, [K(0, 30, 6, 0.86, [0.07, 0.925, 0.2]), K(119, 20, 4, 0.8, [0.07, 0.925, 0.2])]),
        actions=[act("lookEnvRot", [(0, -14), (119, 20)])],
        text=[title("曲面玻璃门", 10, 112, tone="plate")], cues=[cue("c8-ping1", "glassPing", 14, 54, -20), cue("c8-ping2", "glassPing2", 66, 106, -21)], bgm="主题音色简化",
        evidence=[ev_map, ev_closed, ev_handle], checks=["门在浅圆凹碗内", "不加厚白门圈", "不写平齐/无门框", "面板熄屏", "标题用克制衬底，不压把手"]))
    TH = [0, 0.165, 0.07]   # 横版落地后的机身中心（宽约 679 / 高约 318 mm，仅供构图）
    S.append(shot("C9", 1020, 1350, cam(50, [K(0, 40, -3, 2.1, [0, 0.7, 0.05]), K(119, 36, -2, 2.0, [0, 0.7, 0.05]), K(120, 17, 9, 2.2, TH), K(329, 11, 8, 2.08, TH)]),
        actions=[act("lookEnvRot", [(0, 0), (119, 12), (120, -10), (329, 14)]),
                 act("colorAlt", [(0, 1), (59, 1), (60, 0), (119, 0), (120, 1), (224, 1), (225, 0), (329, 0)], "linear", "1=灰色，0=白色（默认）。只换 g0 / g235 的机身色子材质 / 面框 g34 g96 的材质副本；门把手/门内壳、锁舌、黑玻璃、橡胶、钢件、铰链、提升筋不变"),
                 act("variantH", [(0, 0), (119, 0), (120, 1), (329, 1)], "linear", "0=竖版壁挂布景；1=真实横版装配（parts_map.variants.horizontal）+ 中性摄影棚地台。第 120 帧硬切，不做变形过渡")],
        text=[vtag("竖版 · 灰色", 0, 60, first=True), vtag("竖版 · 白色", 60, 120), vtag("横版 · 灰色", 120, 225), vtag("横版 · 白色", 225, 330),
              title("白色 / 灰色 可选\n横版 / 竖版 可选", 0, 330, y=0.775)],
        cues=[cue("c9-motif", "motif", 0, 60, -19), cue("c9-color1", "chime", 60, 90, -22), cue("c9-cut", "softHit", 120, 160, -21), cue("c9-color2", "chime2", 225, 255, -22)], bgm="末 30 帧自然收束",
        evidence=[ev_map, ev_closed, EV08,
                  {"path": f"{D}/双桶洗衣机_功能演示/web/config/parts_map.json", "locator": "variants.horizontal（exclude_corrections / corrections / doors / frame）", "type": "verified-part-map (status: inferred+photo)"},
                  {"path": f"{D}/滚筒洗衣机_60秒功能演示_Blender/review/horizontal_keyframe/v2/横版_配色B_01_正面三分之四.png", "locator": "whole-image", "type": "existing-CG-reference (非横版实拍)"}],
        checks=["[1020,1080) 竖版灰 / [1080,1140) 竖版白 / [1140,1245) 横版灰 / [1245,1350) 横版白", "两筒静止、门关闭、面板熄屏", "横版为真实横版装配，不是竖版整机旋转", "横版两扇门左铰链、右把手", "横版不作壁挂/桌面脱水/同时运行承诺", "竖→横为明确剪辑", "末 12 帧淡出"],
        note="产品版本展示，不表达可变色、变形或用户自行旋转改装。横版配置历史标记 inferred+photo，横版原实拍目录为空；不声称全部横版细节经新实拍验收"))
    return wrap("twin", "双滚筒（竖版壁挂外观 + 横版外观）", {"assets": "web/assets/C/washer_base.glb + detail/*.glb（240 零件；竖版装配校正；片尾另加载 variants.horizontal 真实横版装配 + rear_shell_h）", "partMapPath": f"{D}/双桶洗衣机_功能演示/web/config/parts_map.json"}, S, "C 中性：A 小调/多利亚延音 + 稀疏脉冲")


def validate(T):
    cur = 0
    for s in T["shots"]:
        assert s["start"] == cur, (s["id"], s["start"], cur)
        assert s["end"] - s["start"] == s["durationFrames"] and 0 <= s["start"] < s["end"] <= T["timelineDurationFrames"]
        for a in s["actions"]:
            fs = [k["frame"] for k in a["keyframes"]]
            assert fs == sorted(set(fs)) and fs[0] >= 0 and fs[-1] <= s["durationFrames"] - 1, (s["id"], a["channel"], fs)
        for t in s["text"]:
            assert 0 <= t["startFrame"] < t["endFrame"] <= s["durationFrames"], (s["id"], t["value"])
        for c in s["audio"]["cues"]:
            assert 0 <= c["startFrame"] < c["endFrame"] <= s["durationFrames"], (s["id"], c["id"])
        cur = s["end"]
    assert cur == T["timelineDurationFrames"] == 1350
    assert len(T["shots"]) == 9


if __name__ == "__main__":
    for name, fn in [("A", build_A), ("B", build_B), ("C", build_C)]:
        T = fn(); validate(T)
        p = OUT / f"timeline_{name}.json"; p.write_text(json.dumps(T, ensure_ascii=False, indent=1))
        json.loads(p.read_text())
        print(p, len(T["shots"]), "shots", T["shots"][-1]["end"], "frames")
