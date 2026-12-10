#!/usr/bin/env python3
"""FFmpeg 封装（按导演 04 合同）：PNG 序列（sRGB）→ H.264 BT.709 limited，真实做 sRGB→BT.709 传递函数转换，不只写标签。

  encode.py sample --frames DIR --start 210 --count 150 --out X_silent.mp4        # 无声动作样片（文件名须含 silent）
  encode.py final  --frames DIR --audio audio/A_master_45s.wav --out X.mp4        # 45s / 1350 帧 / 带声预览

final 会先核对：0–1349 帧连续且无多余帧、尺寸一致、音频真实存在且为 48kHz 立体声 2,160,000 采样；不使用 -shortest。
"""
import argparse, json, subprocess, sys
from pathlib import Path

FF = "$HOME/Documents/Codex/抖音工作流/bin/ffmpeg"
FP = "$HOME/Documents/Codex/抖音工作流/bin/ffprobe"
VF = ("scale=in_range=full:out_range=full:out_color_matrix=bt709,format=yuv444p12,"
      "colorspace=ispace=bt709:iprimaries=bt709:itrc=iec61966-2-1:irange=pc:space=bt709:primaries=bt709:trc=bt709:range=tv:format=yuv420p:fast=0,setsar=1")
COLOR = ["-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv"]


def run(cmd):
    print("$ " + " ".join(f"'{c}'" if (" " in c or "[" in c) else c for c in cmd), flush=True)
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        print(r.stderr[-3000:], file=sys.stderr); sys.exit(r.returncode)
    return r


def check_frames(d, start, count):
    from PIL import Image
    d = Path(d); size = None
    for i in range(start, start + count):
        p = d / f"f_{i:05d}.png"
        if not p.exists(): sys.exit(f"缺帧 {p}")
        if i in (start, start + count - 1) or i % 150 == 0:
            with Image.open(p) as im:
                if size is None: size = im.size
                elif im.size != size: sys.exit(f"帧尺寸不一致 {p} {im.size} ≠ {size}")
    return size


def probe(path):
    r = run([FP, "-v", "error", "-count_frames", "-show_entries",
             "stream=index,codec_type,codec_name,width,height,pix_fmt,r_frame_rate,avg_frame_rate,nb_read_frames,duration,color_space,color_transfer,color_primaries,color_range,sample_rate,channels:format=duration,size",
             "-of", "json", str(path)])
    return json.loads(r.stdout)


def cmd_sample(a):
    out = Path(a.out)
    if "silent" not in out.name: sys.exit("无声样片文件名必须含 silent")
    size = check_frames(a.frames, a.start, a.count)
    out.parent.mkdir(parents=True, exist_ok=True)
    run([FF, "-hide_banner", "-y", "-framerate", "30", "-start_number", str(a.start), "-i", str(Path(a.frames) / "f_%05d.png"),
         "-vf", VF, "-frames:v", str(a.count), "-r", "30", "-fps_mode", "cfr", "-c:v", "libx264", "-preset", "medium", "-crf", "17", "-pix_fmt", "yuv420p", *COLOR, "-an", "-movflags", "+faststart", str(out)])
    info = probe(out); v = info["streams"][0]
    assert int(v["nb_read_frames"]) == a.count, v
    print(json.dumps({"out": str(out), "frames": v["nb_read_frames"], "size": [v["width"], v["height"]], "src": size, "audio": "none (silent test)"}, ensure_ascii=False))


def cmd_final(a):
    out = Path(a.out)
    if out.exists() and not a.force: sys.exit(f"输出已存在，不覆盖：{out}（确需重出请加 --force 或换版本名）")
    frames = Path(a.frames)
    extra = [p.name for p in frames.glob("f_*.png") if not (0 <= int(p.stem[2:]) < 1350)]
    if extra: sys.exit(f"帧目录有多余帧：{extra[:5]}")
    n = len(list(frames.glob("f_*.png")))
    if n != 1350: sys.exit(f"帧数 {n} ≠ 1350")
    size = check_frames(frames, 0, 1350)
    audio = Path(a.audio)
    if not audio.exists() or audio.stat().st_size < 1000: sys.exit(f"音频不存在或为空：{audio}")
    ai = probe(audio)["streams"][0]
    if not (ai["codec_type"] == "audio" and int(ai["sample_rate"]) == 48000 and int(ai["channels"]) == 2 and abs(float(ai["duration"]) - 45.0) < 1e-3):
        sys.exit(f"音频规格不符（需 48kHz 立体声 45.000s）：{ai}")
    out.parent.mkdir(parents=True, exist_ok=True)
    run([FF, "-hide_banner", "-y" if a.force else "-n", "-framerate", "30", "-start_number", "0", "-i", str(frames / "f_%05d.png"), "-i", str(audio),
         "-filter_complex", f"[0:v]{VF}[v];[1:a]aresample=48000,asetpts=PTS-STARTPTS,apad,atrim=start=0:end=45[a]",
         "-map", "[v]", "-map", "[a]", "-frames:v", "1350", "-t", "45", "-r", "30", "-fps_mode", "cfr",
         "-c:v", "libx264", "-preset", "slow", "-crf", "16", "-pix_fmt", "yuv420p", *COLOR,
         "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2", "-movflags", "+faststart", str(out)])
    info = probe(out)
    run([FF, "-v", "error", "-i", str(out), "-map", "0:v:0", "-map", "0:a:0", "-f", "null", "-"])   # 完整解码
    v = next(s for s in info["streams"] if s["codec_type"] == "video"); au = next(s for s in info["streams"] if s["codec_type"] == "audio")
    ok = (int(v["nb_read_frames"]) == 1350 and v["r_frame_rate"] == "30/1" and [v["width"], v["height"]] == list(size) and abs(float(v["duration"]) - 45) < 1e-3
          and v.get("color_space") == "bt709" and v.get("color_transfer") == "bt709" and v.get("color_primaries") == "bt709" and v.get("color_range") == "tv"
          and int(au["sample_rate"]) == 48000 and int(au["channels"]) == 2)
    rep = {"out": str(out), "ok": ok, "video": v, "audio": au, "format": info["format"], "full_decode": "ok"}
    Path(str(out) + ".probe.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1))
    print(json.dumps({"out": str(out), "ok": ok, "frames": v["nb_read_frames"], "v_dur": v["duration"], "a_dur": au["duration"], "fmt_dur": info["format"]["duration"], "bytes": info["format"]["size"]}, ensure_ascii=False))
    sys.exit(0 if ok else 5)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("sample"); s.set_defaults(fn=cmd_sample); s.add_argument("--frames", required=True); s.add_argument("--start", type=int, required=True); s.add_argument("--count", type=int, required=True); s.add_argument("--out", required=True)
    f = sub.add_parser("final"); f.set_defaults(fn=cmd_final); f.add_argument("--frames", required=True); f.add_argument("--audio", required=True); f.add_argument("--out", required=True); f.add_argument("--force", action="store_true")
    a = ap.parse_args(); a.fn(a)
