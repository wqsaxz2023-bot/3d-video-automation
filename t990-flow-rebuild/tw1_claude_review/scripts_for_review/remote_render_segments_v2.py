#!/usr/bin/env python3
"""
遠端低記憶體分段串行渲染腳本（僅輸出獨立分段與時間軸，不覆蓋任何既有產物）。
- 目標機器：4 GB RAM、無 Swap，嚴格單段串行並限制執行緒（-threads 2）。
- 不重跑音訊混音，保留既有 work/build/mix_final.wav 與 green_tractor_master_aligned.mp4。
- 輸出新目錄：work/vsegs_v2/seg_00.mp4 .. seg_10.mp4
- 輸出新時間軸：aligned_timeline_v2.json
"""
import json
import os
import subprocess
import sys

W = os.path.abspath(sys.argv[1])
os.chdir(W)

FPS = 24
SRC = "green_tractor_master_clean.mp4"
TMP = os.path.join(W, "work", "build")
SEGS_DIR = os.path.join(W, "work", "vsegs_v2")
os.makedirs(SEGS_DIR, exist_ok=True)

# 讀取既有 scripts/build_aligned.py 的剪輯表（PIECES、TAIL_FRAMES、PLAN）
src_code = open("scripts/build_aligned.py", encoding="utf-8").read()
ns = {"__file__": "scripts/build_aligned.py"}
cut_idx = src_code.index("TARGET_RMS = -20.0")
exec(compile(src_code[:cut_idx], "build_aligned_defs", "exec"), ns)

PIECES = ns["PIECES"]
TAIL_FRAMES = ns["TAIL_FRAMES"]
PLAN = ns["PLAN"]
out_starts = ns["out_starts"]
TOTAL_OUT_FRAMES = ns["TOTAL_OUT_FRAMES"]
TOTAL_OUT = ns["TOTAL_OUT"]
src2out = ns["src2out"]
lines_meta = ns["lines_meta"]

# 1. 分段串行編碼（純視訊無音軌，保留下載後在本機與 mix_final.wav 合成）
manifest = []
for i, (f0, f1, nout, desc) in enumerate(PIECES):
    seg_name = f"seg_{i:02d}.mp4"
    seg_path = os.path.join(SEGS_DIR, seg_name)
    nin = f1 - f0

    vf_parts = [f"trim=start_frame={f0}:end_frame={f1}", "setpts=PTS-STARTPTS"]
    if nout != nin:
        r_ = nout / nin
        vf_parts.extend([
            f"setpts=(PTS-STARTPTS)*{r_:.6f}",
            f"framerate=fps={FPS}",
            "tpad=stop_mode=clone:stop=3",
            f"trim=end_frame={nout}",
            "setpts=PTS-STARTPTS",
        ])
    if i == len(PIECES) - 1 and TAIL_FRAMES > 0:
        vf_parts.append(f"tpad=stop_mode=clone:stop={TAIL_FRAMES}")
    vf_parts.extend([f"setpts=N/({FPS}*TB)", "format=yuv420p"])
    vf = ",".join(vf_parts)

    cmd = [
        "ffmpeg", "-hide_banner", "-v", "error", "-y",
        "-threads", "2", "-i", SRC, "-an",
        "-vf", vf,
        "-c:v", "libx264", "-preset", "fast", "-crf", "17",
        "-profile:v", "high", "-pix_fmt", "yuv420p", "-r", str(FPS),
        "-color_primaries", "smpte170m", "-color_trc", "bt709", "-colorspace", "smpte170m",
        "-x264-params", "threads=2:lookahead_threads=1:rc-lookahead=20",
        "-movflags", "+faststart",
        seg_path,
    ]
    print(f"[SEG {i+1:02d}/{len(PIECES):02d}] frames {f0}->{f1} (out={nout}) -> {seg_name}", flush=True)
    subprocess.check_call(cmd)

    # 逐段唯讀解碼驗證，確保無損壞
    subprocess.check_call([
        "ffmpeg", "-hide_banner", "-v", "error",
        "-threads", "1", "-i", seg_path, "-f", "null", "-"
    ])
    dur = float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", seg_path
    ], text=True).strip())
    manifest.append({
        "index": i,
        "file": seg_name,
        "src_frames": [f0, f1],
        "out_frames": nout + (TAIL_FRAMES if i == len(PIECES) - 1 else 0),
        "duration": round(dur, 4),
        "note": desc,
    })

# 2. 產出新檔名 aligned_timeline_v2.json（讀取既有 _t.wav 時長，不重跑混音）
def wav_dur(p):
    return float(subprocess.check_output([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1", p
    ], text=True).strip())

report = []
for lid in sorted(PLAN, key=lambda k: PLAN[k][0]):
    anchor, maxpause, tempo = PLAN[lid]
    meta = lines_meta[lid]
    raw_dur = wav_dur(f"adr_lines/{lid}.wav")
    fin = wav_dur(os.path.join(TMP, f"{lid}_t.wav"))
    o_start = src2out(anchor)
    old_win = meta["end"] - meta["start"]
    report.append(dict(
        id=lid, seq=meta["seq"], role=meta["role"], text=meta["text"],
        raw_wav_duration=round(raw_dur, 3),
        before=dict(
            master_start=meta["master_start"], master_end=meta["master_end"],
            window=round(old_win, 3), implied_rate=round(raw_dur / old_win, 3),
        ),
        after=dict(
            anchor_in_master=anchor, out_start=round(o_start, 3),
            out_end=round(o_start + fin, 3), duration=round(fin, 3),
            atempo=tempo, pause_cap=maxpause, effective_rate=round(raw_dur / fin, 3),
        ),
    ))

report.sort(key=lambda r: r["after"]["out_start"])
for a, b in zip(report, report[1:]):
    a["after"]["gap_to_next"] = round(b["after"]["out_start"] - a["after"]["out_end"], 3)

with open("aligned_timeline_v2.json", "w", encoding="utf-8") as f:
    json.dump(dict(
        master_video=SRC,
        segments_dir="work/vsegs_v2",
        audio_track="work/build/mix_final.wav",
        fps=FPS,
        output_duration=round(TOTAL_OUT, 4),
        segments=manifest,
        lines=report,
    ), f, ensure_ascii=False, indent=2)

print(f"[ALL DONE] {len(manifest)} segments verified, total_out={TOTAL_OUT:.3f}s")
