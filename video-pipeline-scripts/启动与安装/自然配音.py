from pathlib import Path
import os, sys
from datetime import datetime
script=Path('$HOME/Documents/Codex/抖音工作流/tools/generate_c_voice.py')
if '--output-dir' not in sys.argv:
    sys.argv += ['--output-dir', str(Path('$HOME/Desktop/川科特视频剪辑/审核区/配音试听')/datetime.now().strftime('%Y%m%d-%H%M%S-%f'))]
os.execv(sys.executable, [sys.executable, str(script), *sys.argv[1:]])
