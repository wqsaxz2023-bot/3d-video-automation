"""下载 Poly Haven（CC0）贴图/模型到 library/assets/polyhaven/<id>/，并登记来源（URL、许可、SHA256、日期）到 library/assets/SOURCES.json。
只下载图片与 glTF（数据文件），不执行任何下载内容。
用法：python3 tools/assets/fetch_polyhaven.py tex:white_oak_veneer model:wicker_basket_02 ...
"""
import json, sys, hashlib, urllib.request, datetime
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
LIB = ROOT / "library/assets"; LIB.mkdir(parents=True, exist_ok=True)
SRC = LIB / "SOURCES.json"
reg = json.loads(SRC.read_text()) if SRC.exists() else {"_doc": "外部资产登记：来源、许可、文件哈希。Poly Haven 全部资产为 CC0（https://polyhaven.com/license），可免费商用、无需署名。", "assets": {}}
UA = {"User-Agent": "chuankete-studio-asset-fetch/1.0 (local CC0 asset download)"}
def fetch(url, timeout=120, tries=4):
    for k in range(tries):
        try: return urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=timeout).read()
        except Exception as e:
            if k == tries - 1: raise
            print("  重试", k + 1, url[-50:], e)
def get(url, dest):
    dest.parent.mkdir(parents=True, exist_ok=True)
    data = fetch(url)
    dest.write_bytes(data); return hashlib.sha256(data).hexdigest(), len(data)
for spec in sys.argv[1:]:
    kind, aid = spec.split(":")
    if aid in reg["assets"] and all((LIB / "polyhaven" / aid / f).exists() for f in reg["assets"][aid]["files"]): print(aid, "已存在，跳过"); continue
    info = json.loads(fetch(f"https://api.polyhaven.com/info/{aid}", 30))
    files = json.loads(fetch(f"https://api.polyhaven.com/files/{aid}", 30))
    out = LIB / "polyhaven" / aid; rec = {"source": f"https://polyhaven.com/a/{aid}", "name": info.get("name"), "authors": info.get("authors"), "license": "CC0 1.0（Poly Haven）", "kind": kind, "resolution": "2k", "downloaded": datetime.date.today().isoformat(), "files": {}}
    if kind == "tex":
        for key, short in (("Diffuse", "diff"), ("nor_gl", "nor_gl"), ("Rough", "rough"), ("AO", "ao"), ("Displacement", "disp")):
            if key not in files: continue
            u = files[key]["2k"]["jpg"]["url"]; f = out / f"{aid}_{short}_2k.jpg"
            h, n = get(u, f); rec["files"][f.name] = {"url": u, "sha256": h, "bytes": n}
    elif kind == "hdri":
        h_ = files["hdri"]["2k"]["hdr"]; f = out / Path(h_["url"]).name
        h, n = get(h_["url"], f); rec["files"][f.name] = {"url": h_["url"], "sha256": h, "bytes": n}
    else:
        g = files["gltf"]["2k"]["gltf"]; f = out / Path(g["url"]).name
        h, n = get(g["url"], f); rec["files"][f.name] = {"url": g["url"], "sha256": h, "bytes": n}
        for rel, inc in g.get("include", {}).items():
            h, n = get(inc["url"], out / rel); rec["files"][rel] = {"url": inc["url"], "sha256": h, "bytes": n}
        rec["dimensions_mm"] = info.get("dimensions")
    reg["assets"][aid] = rec
    SRC.write_text(json.dumps(reg, ensure_ascii=False, indent=1))   # 每个资产完成即登记
    print(aid, kind, len(rec["files"]), "files", sum(v["bytes"] for v in rec["files"].values()) // 1024, "KB", "dims", rec.get("dimensions_mm"))
SRC.write_text(json.dumps(reg, ensure_ascii=False, indent=1))
