import subprocess
from pathlib import Path
B=Path('$HOME/Documents/ClaudeCodeProjects/双桶_小衣服搬家记')
R=B/'05_首尾帧_v2/监督版补帧'
F='$HOME/Desktop/川科特视频剪辑/runtime/mac/bin/ffmpeg'
out='/private/tmp/xiaoyifu_control/S15_breeze_v4.mp4'
fil="[0:v]format=rgba[bg];[1:v]format=rgba,rotate=angle='0.007*sin(2*PI*t/5)':ow=iw:oh=ih:c=none[cl];[bg][cl]overlay=0:-20:format=auto[v5];"
# Top half of original protects the visible product and original window lighting exactly.
fil+='[v5]scale=720:1280:flags=lanczos,setsar=1,fps=24[out]'
cmd=[F,'-hide_banner','-loglevel','error','-n','-threads','2','-filter_complex_threads','1']
for p in [R/'S15_晾晒架背景.png',R/'S15_衣物透明层.png']:
 cmd+=['-loop','1','-framerate','24','-i',str(p)]
cmd+=['-filter_complex',fil,'-map','[out]','-an','-c:v','libx264','-preset','medium','-crf','17','-pix_fmt','yuv420p','-r','24','-t','5','-movflags','+faststart',out]
subprocess.run(cmd,check=True)
print(out)
