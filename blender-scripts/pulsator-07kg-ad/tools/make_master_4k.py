#!/usr/bin/env python3
"""由预览母版配置 config/master_60s.json 生成 4K 60 帧版 config/master_60s_4k.json：新镜头改用 build/shots_4k/<镜头>（按半帧渲染的 60 帧序列，
第 j 帧 = 场景时间 (j-1)/60 秒），15 秒广告的 4K60 帧不变。时间线、字卡、标注、音效完全相同。
"""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
c = json.load(open(ROOT / "config/master_60s.json"))
MAP = {"D_putin": "D_pilot", "F_close": "D_pilot", "H_fill": "D_pilot", "E_detergent": "E_detergent", "G_panel": "G_panel", "I_wash": "I_wash",
       "J_slowmo": "J_slowmo", "K_macro45": "K_macro", "G3_heat95": "G3_heat95", "L_macro95": "L_bacteria", "M_spin": "M_spin", "G2_dry": "G2_dry",
       "N_dry": "N_dry", "O_install": "O_install", "P_lidstop": "P_lidstop"}
for s in c["segments"]:
    if s["id"] in MAP: s["src"] = f"build/shots_4k/{MAP[s['id']]}"; s["src_fps"] = 60
c["size"] = [2160, 3840]; c["fps"] = 60
c["_doc_4k"] = "4K 60 帧版（tools/make_master_4k.py 生成，勿手改；改 config/master_60s.json 后重新生成）"
(ROOT / "config/master_60s_4k.json").write_text(json.dumps(c, ensure_ascii=False, indent=1))
print("写入 config/master_60s_4k.json")
