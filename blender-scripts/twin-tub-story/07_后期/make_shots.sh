#!/bin/bash
# 把各镜头统一成 1080x1920 / 24fps / aac 48k；可重复运行，已存在的跳过
cd "$(dirname "$0")/.."
B1=06_视频片段/批次1; B2=06_视频片段/批次2; O=07_后期/shots
V="scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps=24,format=yuv420p"
clip(){ # name src start dur
  [ -f "$O/$1.mp4" ] && return
  ffmpeg -nostdin -v error -y -ss "$3" -t "$4" -i "$2" -vf "$V" -af "aresample=48000,volume=0.25" -ac 2 -c:v libx264 -preset veryfast -crf 18 -c:a aac -b:a 128k "$O/$1.mp4"
}
still(){ # name png dur zoom_end fx fy
  [ -f "$O/$1.mp4" ] && return
  n=$(( $3 * 24 ))
  ffmpeg -nostdin -v error -y -loop 1 -i "$2" -f lavfi -i anullsrc=r=48000:cl=stereo -t "$3" \
    -vf "scale=2160:3840:force_original_aspect_ratio=increase,crop=2160:3840,zoompan=z='1+($4-1)*on/$n':x='(iw-iw/zoom)*$5':y='(ih-ih/zoom)*$6':d=$n:s=1080x1920:fps=24,format=yuv420p" \
    -c:v libx264 -preset veryfast -crf 18 -c:a aac -b:a 128k -shortest "$O/$1.mp4"
}
clip  S01 $B1/C01_v2.mp4 0 5
still S02 05_首帧/C02.png 4 1.22 0.30 0.10
clip  S03 $B1/C03_v2.mp4 0 4.5
clip  S04 $B1/C04_v2.mp4 0 2.2
clip  S05 $B1/C05_v2.mp4 0 2.8
clip  S06 $B2/C06_v3.mp4 0 3.2
clip  S07 $B2/C07_v1.mp4 0.6 3.2
clip  S08 $B2/C08_v1.mp4 0 5
clip  S09 $B2/C09_v1.mp4 0 3.6
clip  S10 $B2/C10_v1.mp4 0 3.6
still S11 05_首帧/C11.png 7 1.04 0.5 0.0
for f in $O/S*.mp4; do echo "$f $(ffprobe -v error -show_entries format=duration -of csv=p=0 $f)"; done
