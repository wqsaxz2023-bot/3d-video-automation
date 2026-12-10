#!/usr/bin/env python3
"""
本機合成與驗收腳本：
將從 tw-1 下載的 11 個獨立視訊分段（vsegs_v2/seg_00.mp4..seg_10.mp4）
與已對齊音軌（mix_final.wav）在本機無損串接並封裝為新檔名成品，再執行完整解碼驗收。
"""
import os
import shutil
import subprocess
import sys
from pathlib import Path

BASE = Path("$HOME/Documents/T990_Flow_Rebuild_v2/tw1_claude_review")
SEGS_DIR = BASE / "vsegs_v2"
MIX_WAV = BASE / "mix_final.wav"
OUT_MP4 = BASE / "T990_Full_Master_VolcCN_Aligned_v2_Clean.mp4"

# 優先使用系統 PATH 中的 ffmpeg，或由環境變數 FFMPEG_BIN 指定
FFMPEG = os.environ.get("FFMPEG_BIN") or shutil.which("ffmpeg")
FFPROBE = os.environ.get("FFPROBE_BIN") or shutil.which("ffprobe")

if not FFMPEG or not FFPROBE:
    print("錯誤：本機找不到 ffmpeg / ffprobe，請先安裝或透過 FFMPEG_BIN/FFPROBE_BIN 指定路徑。")
    sys.exit(1)

segs = sorted(SEGS_DIR.glob("seg_*.mp4"))
if len(segs) != 11:
    print(f"錯誤：預期 11 個分段，實際找到 {len(segs)} 個：{segs}")
    sys.exit(1)

if not MIX_WAV.exists():
    print(f"錯誤：找不到音軌檔案 {MIX_WAV}")
    sys.exit(1)

concat_txt = SEGS_DIR / "concat_local.txt"
concat_txt.write_text("\n".join(f"file '{p.resolve()}'" for p in segs) + "\n", encoding="utf-8")

cmd = [
    FFMPEG, "-hide_banner", "-v", "error", "-y",
    "-f", "concat", "-safe", "0", "-i", str(concat_txt),
    "-i", str(MIX_WAV),
    "-map", "0:v:0", "-map", "1:a:0",
    "-c:v", "copy",
    "-c:a", "aac", "-b:a", "256k", "-ar", "48000",
    "-movflags", "+faststart", "-shortest",
    str(OUT_MP4),
]
subprocess.check_call(cmd)
print(f"[MUX OK] {OUT_MP4} ({OUT_MP4.stat().st_size / 1024 / 1024:.2f} MB)")

# 完整解碼與串流驗收
probe = subprocess.check_output([
    FFPROBE, "-v", "error",
    "-show_entries", "format=duration,size",
    "-show_entries", "stream=codec_type,codec_name,width,height,sample_rate,channels",
    "-of", "default=noprint_wrappers=1", str(OUT_MP4)
], text=True)
print("--- PROBE ---\n" + probe.strip())

subprocess.check_call([FFMPEG, "-hide_banner", "-v", "error", "-i", str(OUT_MP4), "-f", "null", "-"])
print("[DECODE OK] 完整解碼通過，無損壞影格")
