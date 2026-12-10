#!/usr/bin/env python3
"""从帧目录按步长抽帧拼接触表：strip.py DIR start end step out.jpg [cols] [thumb_w]"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent)); from sheet import sheet
d, s, e, st, out = sys.argv[1], int(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]), sys.argv[5]
cols = int(sys.argv[6]) if len(sys.argv) > 6 else 10; tw = int(sys.argv[7]) if len(sys.argv) > 7 else 240
fs = [f"{d}/f_{i:05d}.png" for i in range(s, e, st)]
print(sheet(out, cols, tw, fs, [f"f{i}" for i in range(s, e, st)]))
