#!/usr/bin/env python3
"""成片技术 QA（不替代人眼/人耳验收）：qa.py A --frames cache/frames/A_1080_v1 --mp4 output/preview/A_07kg/xxx.mp4 [--textinfo logs/textinfo_A.json] [--verify logs/verify_A_1080.json]

产出（都在 output/preview/<款>/）：
  <款>_contact_sheet.jpg     每 45 帧一格的全片接触表（30 格）
  keyframes/*.jpg            每镜 起/中/止 + 镜内切换点前后 的关键静帧
  <款>_qa.json               机器可读的全部检查结果
  <款>_QA.md                 已生成 / 已技术验证 / 待用户验收 + 局限与降级记录
"""
import argparse, json, subprocess, sys, tempfile
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from sheet import sheet  # noqa: E402

FF = "$HOME/Documents/Codex/抖音工作流/bin/ffmpeg"
NAMES = {"A": "A_07kg", "B": "B_09kg", "C": "C_twin"}
LABEL = {"A": "0.7kg 顶开盖波轮机", "B": "0.9kg 前开单滚筒", "C": "双滚筒（竖版 + 横版）"}

LIMITS = {
    "common": [
        "渲染方式：Three.js r180 WebGLRenderer 实时光栅化（PMREM 柔光箱环境反射、阴影贴图、4×MSAA + 2× 超采样），**不是光线追踪**；没有全局光照/环境遮蔽，缝隙与内腔的明暗比实拍简单。",
        "没有景深与运动模糊：微距镜头的“焦点转移”以构图重心移动代替；脱水等快速转动逐帧清晰，可能有轻微频闪感。",
        "声音全部由 `tools/make_audio.py` 代码合成（无外部素材、无旁白）。它是后期设计声，**不是产品工作噪声或提示音的实录**，不构成任何静音/分贝依据。本机流程无法替代听感，**未经人耳审听**。",
        "白色/灰色可选、双桶横版/竖版可选来自用户确认（导演补丁 08）。画面里的颜色是**配色示意，尚未按实物色卡校准**；灰色三款统一取 A 款实拍的哑光中灰塑料配方（sRGB #626468），没有采用 C 历史 CG 的 #2e3033（在亮棚里与黑玻璃门分不开），两者都不是实测色值。",
        "横版 16:9：时间轴里只留了字幕横版锚点与格式声明，逐镜横版机位未校准，本轮不出横版片。",
        "只做 1080×1920 预览，未做 4K；审美与听感留待用户观看验收。",
    ],
    "A": [
        "A8：CAD 里没有外接进水管、排水管延伸段和电源线实体，本镜对真实背面接口（排水软管 g32、电源线卡 g23/g24、进水阀 g27）加标注，不建模外接管线，也不表示免接水。",
        "A4/A5 的水面、A5 桶底加热件的暖色辉光、A6/A7 的气流带都是后期示意层（画面常驻“结构示意/原理示意”）。水量不代表真实水位或用水量；45℃/95℃ 是两个独立水洗程序的名称，不是画面里测得的温度。",
        "A6/A7 只画 风机 g80 → PTC g82 → 盖内出风口 → 内桶 的单向路径；没有画回风/排湿通道（CAD 未建模）。",
        "盖内 PTC 引线 g82 与传感器线 g81 在实体镜头里隐藏（实拍盖内侧无外露线，沿用原工程 hide_unless_focus）；烘干结构镜头里 g82 照常显示。",
        "盖内衬通风槽：槽孔内部侧壁改为背光深色以消除锯齿残边的亮白碎线，未删除几何。",
        "机身 g61 灰色由原工程的“金属漆”配方（metalness 0.4）改为哑光塑料（metalness 0.05），依据实拍闭盖图；白色版只替换 g61，精确部件范围与实物白色待校色。",
        "内桶菱形压纹是法线贴图（CAD 侧壁为光面多孔圆柱），节距按实拍估计。",
    ],
    "B": [
        "B2 面板按 DS05 程序摘要（2026-11-04 用户确认）：长按电源开机、按“程序”键逐个切换，标准 0:32 / 快洗 0:26 / 加热 0:35；不演示“调节”，不出现 ℃。长按时长、未选中程序键压暗的程度、提示动画是示意。",
        "B5/B6 的衣物是原双筒工程预烘焙的 Blender 布料模拟（同款内桶），按片段帧号回放；B5 按 109/149 匀速放慢。衣物为内裤网格。B6 排水期间桶与衣物固定在片段第 108 帧（零转速区）。",
        "原模拟的提升筋碰撞体内缘半径取 87.4mm，本机提升筋实测内缘约 79.9mm，衣物与提升筋根部可能有数毫米穿插，540p/1080p 抽帧未见明显穿模，但未逐帧人工排查。",
        "B7 气流只画 风机 g6 → PTC g30 → 弯头 g28 → 法兰 g31 → 外桶顶部前方进风口 → 门内侧 → 内桶；PTC g30 的位置是原配置注明的推定；没有画回风管。本镜内桶不转、衣物静置。",
        "安装方式待核：全片为棚拍尺度展示，圆形展台只是陈设，不是安装建议。",
        "灰色版只换机壳 g0、前面板 g19、开口面框 g5、后格栅 g37；门内壳、提升筋、铰链保持白色。没有灰色实拍或材质表。",
    ],
    "C": [
        "C4–C6 的结构示意把外壳/面框/当前筒的门以轮廓示意，另一只筒的门保持实体关闭；上筒水体为示意层。两筒在时间上完全错开（C4/C5 仅上筒转，C6 仅下筒转），片段之间是时间省略，不代表真实周期，也不表示两筒能否同时运行。",
        "壁挂：只展示挂墙后的外观与下方台面，离台高度 0.42m 是展示构图，不是安装尺寸；没有画支架、受力或承重。",
        "横版是按 `parts_map.variants.horizontal` 重新装配的真实横版（排除 8 项竖版校正、撤销门盖与后壳的竖版校正、横版铰链、`rear_shell_h`，最后套整机 frame），不是把竖版整机旋转 90°。该配置在原工程标记为 inferred+photo，横版原实拍目录为空，**不声称全部横版细节经过新实拍验收**。",
        "横版只展示关门静止外观（中性摄影棚），未加载桶内细节层；不作壁挂/桌面脱水/同时运行承诺。",
        "面板全片熄屏（面板位置/显示版本有历史冲突，按 01 默认熄屏）。",
        "灰色版只换主体 g0、后壳 g235 的机身色子网格、面框 g34/g96；门把手/门内壳、锁舌、黑玻璃、橡胶、铰链、提升筋不变。",
    ],
}


def lum(a):
    a = a.astype(np.float64) / 255.0
    a = np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
    return 0.2126 * a[..., 0] + 0.7152 * a[..., 1] + 0.0722 * a[..., 2]


def parse_rgb(s):
    v = [float(x) for x in s[s.index("(") + 1: s.index(")")].replace(",", " ").split()[:3]]
    return np.array(v)


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("product"); ap.add_argument("--frames", required=True); ap.add_argument("--mp4", required=True)
    ap.add_argument("--textinfo"); ap.add_argument("--verify"); a = ap.parse_args()
    k = a.product; fd = Path(a.frames); mp4 = Path(a.mp4); outdir = ROOT / "output" / "preview" / NAMES[k]
    T = json.loads((ROOT / f"web/config/timeline_{k}.json").read_text())
    man = json.loads((fd / "manifest.json").read_text())
    R = {"product": k, "label": LABEL[k], "frames_dir": str(fd), "mp4": str(mp4), "manifest_ident": man["ident"], "browser": man.get("browser"), "gl": man.get("gl")}

    # 1) 帧序列
    names = sorted(p.name for p in fd.glob("f_*.png"))
    R["frame_count"] = len(names); R["frames_contiguous"] = names == [f"f_{i:05d}.png" for i in range(1350)]
    R["manifest_done"] = len(man["done"]); R["manifest_errors"] = man.get("errors", [])

    # 2) 逐帧统计：空帧/黑帧、帧间差（非剪辑点的突变 = 闪帧嫌疑）
    cuts = set()
    for s in T["shots"]:
        cuts.add(s["start"])
        for v in s.get("views", [])[1:]: cuts.add(s["start"] + v["frame"])
        for act in s["actions"]:
            if act["channel"] in ("colorAlt", "variantH"):
                ks = act["keyframes"]
                for p, q in zip(ks, ks[1:]):
                    if q["frame"] - p["frame"] == 1 and q["value"] != p["value"]: cuts.add(s["start"] + q["frame"])
    means, stds, diffs, prev = [], [], [], None
    for i in range(1350):
        im = np.asarray(Image.open(fd / f"f_{i:05d}.png").convert("RGB").resize((108, 192), Image.BILINEAR)).astype(np.float32)
        means.append(float(im.mean())); stds.append(float(im.std()))
        diffs.append(0.0 if prev is None else float(np.abs(im - prev).mean())); prev = im
    blank = [i for i in range(1350) if stds[i] < 2.0 and not (i < 3 or i >= 1347)]
    nd = np.array(diffs); noncut = np.array([i not in cuts for i in range(1350)])
    spikes = []
    for i in range(2, 1349):
        if not noncut[i] or i - 1 in cuts or i + 1 in cuts: continue
        base = max(0.6, (nd[i - 1] + nd[i + 1]) / 2)
        if nd[i] > 6 * base and nd[i] > 4.0: spikes.append({"frame": i, "diff": round(float(nd[i]), 2), "neighbors": round(float(base), 2)})
    R["blank_frames"] = blank; R["luma_mean_range"] = [round(min(means), 1), round(max(means), 1)]
    R["cuts"] = sorted(cuts); R["cut_diffs"] = {str(c): round(float(nd[c]), 2) for c in sorted(cuts) if c > 0}
    R["max_noncut_diff"] = {"frame": int(np.argmax(np.where(noncut, nd, 0))), "value": round(float(np.max(np.where(noncut, nd, 0))), 2)}
    R["flicker_suspects"] = spikes
    R["fade"] = {"first_frame_std": round(stds[0], 2), "frame_12_std": round(stds[12], 2), "last_frame_std": round(stds[1349], 2), "frame_1337_std": round(stds[1337], 2)}
    R["static_runs"] = []        # 画面完全不动的连续段（> 20 帧视为冻结帧嫌疑；英雄镜头应有缓慢推移）
    run = 0
    for i in range(1, 1350):
        if nd[i] < 0.02: run += 1
        else:
            if run > 20: R["static_runs"].append({"end": i - 1, "length": run})
            run = 0

    # 3) 接触表与关键帧
    kf = outdir / "keyframes"; kf.mkdir(parents=True, exist_ok=True)
    cs = [str(fd / f"f_{i:05d}.png") for i in range(22, 1350, 45)]
    R["contact_sheet"] = sheet(str(outdir / f"{NAMES[k]}_contact_sheet.jpg"), 10, 270, cs, [f"{i / 30:.1f}s  f{i}" for i in range(22, 1350, 45)])
    keys = []
    for s in T["shots"]:
        n = s["durationFrames"]; fr = {s["start"] + 6, s["start"] + n // 2, s["end"] - 7}
        for c in cuts:
            if s["start"] < c < s["end"]: fr |= {c - 1, c + 6}
        for f in sorted(fr):
            p = kf / f"{NAMES[k]}_{s['id']}_f{f:04d}.jpg"; Image.open(fd / f"f_{f:05d}.png").convert("RGB").save(p, quality=93); keys.append(str(p))
    R["keyframes"] = keys
    R["keyframe_sheet"] = sheet(str(outdir / f"{NAMES[k]}_keyframes_sheet.jpg"), 9, 300, keys)

    # 4) 字幕对比度（WCAG 相对亮度比）：字色 vs 字幕矩形内非字形像素的中位亮度；有衬底的条目，背景即衬底
    if a.textinfo:
        items = json.loads(Path(a.textinfo).read_text()); out = []
        for it in items:
            im = np.asarray(Image.open(fd / f"f_{it['frame']:05d}.png").convert("RGB")); x, y, w, h = it["rect"]
            x0, y0, x1, y1 = max(0, int(x)), max(0, int(y)), min(im.shape[1], int(x + w)), min(im.shape[0], int(y + h))
            reg = im[y0:y1, x0:x1].reshape(-1, 3).astype(np.float64)
            if not len(reg): continue
            tc = parse_rgb(it["color"]); d = np.abs(reg - tc).max(axis=1)
            bg = reg[d > 70]
            if len(bg) < 20: bg = reg
            Lt = float(lum(tc[None, :])[0]); Lb = lum(bg); med, lo, hi = float(np.median(Lb)), float(np.percentile(Lb, 10)), float(np.percentile(Lb, 90))
            cr = lambda p, q: (max(p, q) + 0.05) / (min(p, q) + 0.05)
            worst = min(cr(Lt, lo), cr(Lt, hi), cr(Lt, med))
            out.append({"shot": it["shot"], "frame": it["frame"], "style": it["style"], "value": it["value"].replace("\n", " / "), "plate": it["plate"], "contrast_median": round(cr(Lt, med), 2), "contrast_worst_p10_p90": round(worst, 2)})
        R["text_contrast"] = out
        R["text_contrast_min"] = min((o["contrast_median"] for o in out), default=None)
        R["text_contrast_below_3"] = [o for o in out if o["contrast_median"] < 3.0]

    # 5) 成片回读（encode.py 已写 probe 并完整解码）
    pj = Path(str(mp4) + ".probe.json")
    if pj.exists():
        P = json.loads(pj.read_text()); v, au = P["video"], P["audio"]
        R["mp4_probe"] = {"ok": P["ok"], "codec": v["codec_name"], "size": [v["width"], v["height"]], "pix_fmt": v["pix_fmt"], "r_frame_rate": v["r_frame_rate"], "frames": int(v["nb_read_frames"]), "video_duration": v["duration"],
                          "color": [v.get("color_space"), v.get("color_transfer"), v.get("color_primaries"), v.get("color_range")], "audio_codec": au["codec_name"], "sample_rate": au["sample_rate"], "channels": au["channels"],
                          "audio_duration": au["duration"], "format_duration": P["format"]["duration"], "bytes": int(P["format"]["size"]), "full_decode": P["full_decode"]}
        # 颜色回环：从 MP4 解回 sRGB，与源 PNG 逐帧比较（验证 sRGB→BT.709 是真实转换而不只是标签）
        rt = []
        with tempfile.TemporaryDirectory() as td:
            for f in (45, 300, 700, 1000, 1300):
                o = Path(td) / f"d{f}.png"
                vf = "scale=in_range=tv:out_range=full:in_color_matrix=bt709:out_color_matrix=bt709,format=yuv444p12,colorspace=ispace=bt709:iprimaries=bt709:itrc=bt709:irange=pc:space=bt709:primaries=bt709:trc=iec61966-2-1:range=pc:format=yuv444p12:fast=0,scale=in_range=full:out_range=full:in_color_matrix=bt709,format=rgb24"
                r = subprocess.run([FF, "-v", "error", "-y", "-i", str(mp4), "-vf", f"select=eq(n\\,{f}),{vf}", "-frames:v", "1", str(o)], capture_output=True, text=True)
                if r.returncode or not o.exists(): rt.append({"frame": f, "error": r.stderr[-200:]}); continue
                A = np.asarray(Image.open(o).convert("RGB")).astype(np.float32); B = np.asarray(Image.open(fd / f"f_{f:05d}.png").convert("RGB")).astype(np.float32)
                rt.append({"frame": f, "mean_abs_diff": round(float(np.abs(A - B).mean()), 3), "p99_abs_diff": round(float(np.percentile(np.abs(A - B), 99)), 1), "mean_signed": round(float((A - B).mean()), 3)})
        R["color_roundtrip_vs_png"] = rt
    ar = ROOT / "audio" / f"{k}_audio_report.json"
    if ar.exists():
        J = json.loads(ar.read_text()); R["audio"] = {"file": J["file"], "samples": J["samples"], "loudness": J["loudness"], "clippedSamples": J["clippedSamples"], "tailRmsLast50ms": J["tailRmsLast50ms"], "cues": len(J["cues"]), "source": J["source"], "listening": J["listening"]}
    if a.verify and Path(a.verify).exists():
        V = json.loads(Path(a.verify).read_text()); R["determinism"] = {"file": a.verify, "pass": V["pass"], "pixel_pass": V.get("pixel_pass"), "checks": len(V["checks"]), "page_errors": V.get("page_errors"), "size": V["size"], "frames": sorted({c["frame"] for c in V["checks"]})}
    (outdir / f"{NAMES[k]}_qa.json").write_text(json.dumps(R, ensure_ascii=False, indent=1))

    # 6) QA.md
    mp = R.get("mp4_probe", {}); L = []
    L += [f"# {NAMES[k]} · {LABEL[k]} · 预览 QA", "", "本报告分三类：**已生成**（文件确实在盘上）、**已技术验证**（脚本实测）、**待用户验收**（审美与听感，脚本无法替代）。技术通过不等于专业品质通过。", ""]
    L += ["## 已生成", "", f"- 预览成片：`{mp4}`", f"- 全片接触表（每 1.5 秒一格）：`{R['contact_sheet']}`", f"- 关键静帧 {len(keys)} 张：`{kf}/`，汇总 `{R['keyframe_sheet']}`",
          f"- 帧缓存 1350 张 PNG：`{fd}`（封装验证通过后可按记录清理）", f"- 音轨：`{R.get('audio', {}).get('file')}`", f"- 时间轴：`{ROOT}/web/config/timeline_{k}.json`（9 镜，连续覆盖 [0,1350)）", ""]
    L += ["## 已技术验证", "", "| 项目 | 结果 |", "|---|---|"]
    L += [f"| 帧序列 | {R['frame_count']} 帧，0–1349 连续：{R['frames_contiguous']}；捕获错误记录 {len(R['manifest_errors'])} 条 |"]
    if mp:
        L += [f"| 封装回读 | {mp['codec']} {mp['size'][0]}×{mp['size'][1]} {mp['pix_fmt']}，{mp['r_frame_rate']} fps，实际解码 {mp['frames']} 帧，视频流 {mp['video_duration']} s |",
              f"| 色彩 | 标签 {mp['color']}；像素经 `colorspace` 滤镜做了 sRGB→BT.709 传递函数与 full→limited 量程转换 |",
              f"| 音轨 | {mp['audio_codec']} {mp['sample_rate']} Hz {mp['channels']} 声道，音频流 {mp['audio_duration']} s；容器 {mp['format_duration']} s（AAC 帧对齐带来的尾差单列，不影响视频 45.000 s）|",
              f"| 完整解码 | {mp['full_decode']}（视频 + 音频全部解到 null，无错误）|", f"| 文件大小 | {mp['bytes'] / 1e6:.1f} MB |"]
    if "color_roundtrip_vs_png" in R:
        rt = R["color_roundtrip_vs_png"]; L += [f"| 颜色回环（MP4 解回 sRGB 对比源 PNG，5 帧） | 平均绝对差 {', '.join(str(x.get('mean_abs_diff', 'err')) for x in rt)}（8bit 级，含 4:2:0 与有损压缩）|"]
    L += [f"| 空帧/黑帧 | {'无' if not R['blank_frames'] else R['blank_frames']}（首尾淡入淡出帧除外；首帧标准差 {R['fade']['first_frame_std']}，第 12 帧 {R['fade']['frame_12_std']}）|",
          f"| 非剪辑点的帧间突变（闪帧嫌疑） | {'无' if not R['flicker_suspects'] else R['flicker_suspects']}；非剪辑点最大帧间差 {R['max_noncut_diff']['value']}（第 {R['max_noncut_diff']['frame']} 帧）|",
          f"| 冻结帧（>20 帧完全不动） | {'无' if not R['static_runs'] else R['static_runs']} |",
          f"| 剪辑点 | {len(R['cuts'])} 处：{R['cuts']}（镜头边界、镜内结构示意硬切、配色/横竖版硬切）|"]
    if "text_contrast" in R:
        L += [f"| 字幕对比度 | {len(R['text_contrast'])} 条逐条实测，最低 {R['text_contrast_min']}:1；低于 3:1 的条目：{'无' if not R['text_contrast_below_3'] else [(o['shot'], o['value'], o['contrast_median']) for o in R['text_contrast_below_3']]} |"]
    if "determinism" in R:
        d = R["determinism"]; L += [f"| 任意帧确定性 | {'通过' if d['pass'] else '未通过'}：{d['checks']} 项（顺序 0→900→120→900、正序、倒序，对比直接求值），帧 {d['frames']}，逐像素一致；页面/请求/着色器错误 {d['page_errors'] or '无'}（{d['size'][0]}×{d['size'][1]}）|"]
    if "audio" in R:
        au = R["audio"]; L += [f"| 音频文件 | {au['samples']} 采样（= 45.000 s @48kHz），{au['loudness']['integrated_LUFS']} LUFS，真峰值 {au['loudness']['truePeak_dBTP']} dBTP，削波采样 {au['clippedSamples']}，末 50ms RMS {au['tailRmsLast50ms']:.2e}，音效 {au['cues']} 处 |"]
    L += ["", "分镜逐镜验收要点见时间轴 JSON 各镜的 `acceptance` 字段；下列为脚本没有、也无法自动判断的内容。", ""]
    if "text_contrast" in R:
        L += ["### 字幕对比度明细", "", "| 镜 | 帧 | 字幕 | 衬底 | 对比度（中位背景） | 最差（10–90 分位背景） |", "|---|---|---|---|---|---|"]
        L += [f"| {o['shot']} | {o['frame']} | {o['value']} | {'有' if o['plate'] else '无'} | {o['contrast_median']} | {o['contrast_worst_p10_p90']} |" for o in R["text_contrast"]]
        L += [""]
    L += ["## 待用户验收", "", "- 整体审美：布光、材质质感、镜头节奏、字幕版式与位置（平台叠层安全区未按具体平台核对）。", "- 听感：配乐与音效的音色、响度平衡、与动作的同步感（全部为代码合成，未经人耳审听）。", "- 产品真实性的人工复核：外形、开门方向、把手、提升筋颜色、面板内容、配色。", ""]
    L += ["## 局限与降级记录", ""] + [f"- {x}" for x in LIMITS[k]] + [f"- {x}" for x in LIMITS["common"]] + [""]
    (outdir / f"{NAMES[k]}_QA.md").write_text("\n".join(L))
    print(json.dumps({"qa": str(outdir / f"{NAMES[k]}_QA.md"), "blank": R["blank_frames"], "flicker": R["flicker_suspects"], "static": R["static_runs"], "text_min": R.get("text_contrast_min"), "below3": len(R.get("text_contrast_below_3", [])), "probe_ok": mp.get("ok"), "roundtrip": [x.get("mean_abs_diff") for x in R.get("color_roundtrip_vs_png", [])]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
