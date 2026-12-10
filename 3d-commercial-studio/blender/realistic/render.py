"""写实场景渲染入口（Blender 后台）。

  Blender -b --factory-startup --python blender/realistic/render.py -- \\
      --config library/scenes/realistic/room-a_realistic-v1.json --shots wide,mid,close \\
      --samples 64 --res 1080x1920 --outdir review/realistic/test [--save build/realistic/room-a.blend]
  动画（缓推等）：--camseq cams.json（[{frame, pos, target, focal, shiftY, ...}, ...]）--outdir 帧目录（f_0001.png …）

每次渲染写 <outdir>/render_log.json：渲染器、版本、设备、采样、降噪、分辨率、每张耗时、相机参数、配置文件与哈希。
"""
import bpy, sys, json, time, hashlib, math
from pathlib import Path
HERE = Path(__file__).resolve().parent; sys.path.insert(0, str(HERE))
import lib

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
def arg(k, d=None): return argv[argv.index(k) + 1] if k in argv else d
ROOT = HERE.parents[1]
cfg_path = Path(arg("--config")); cfg_path = cfg_path if cfg_path.is_absolute() else ROOT / cfg_path
cfg = json.load(open(cfg_path))
if arg("--override"):   # 临时覆盖（JSON 片段，深合并），用于试灯 / 试材质
    def merge(a, b):
        for k, v in b.items():
            if isinstance(v, dict) and isinstance(a.get(k), dict): merge(a[k], v)
            else: a[k] = v
    merge(cfg, json.loads(arg("--override")))
W, H = map(int, arg("--res", "1080x1920").split("x"))
samples = int(arg("--samples", str(cfg["render"]["samples"])))
outdir = Path(arg("--outdir", "review/realistic")); outdir = outdir if outdir.is_absolute() else ROOT / outdir
outdir.mkdir(parents=True, exist_ok=True)
t0 = time.time()
bpy.ops.wm.read_factory_settings(use_empty=True)
builder = cfg.get("builder") or {"room-a": "room_a"}[cfg["sceneId"]]   # v2 等独立预设用 cfg.builder 指定构建器
bmod = __import__(builder)
if arg("--camseq") and hasattr(bmod, "TOWEL_SUBD"): bmod.TOWEL_SUBD = int(cfg["render"].get("animTowelSubd", 2))   # 动画：降低布料细分省内存
bmod.build(cfg)
root, parts, MAT = lib.import_product(cfg)
R = dict(cfg["render"])
if arg("--camseq"): R.update({"textureLimit": R.get("animTextureLimit"), "tileSize": R.get("animTileSize")})
lib.setup_cycles(W, H, samples, R, cfg["light"])
camd = bpy.data.cameras.new("CAM"); cam = bpy.data.objects.new("CAM", camd); lib.link(cam); bpy.context.scene.camera = cam
build_s = time.time() - t0
print(f"BUILD {build_s:.1f}s", flush=True)
if arg("--save"):
    sp = Path(arg("--save")); sp = sp if sp.is_absolute() else ROOT / sp; sp.parent.mkdir(parents=True, exist_ok=True)
    lib.set_photo_cam(cam, cfg["cameras"]["wide"], W, H)
    bpy.ops.wm.save_as_mainfile(filepath=str(sp))
log = {"renderer": f"Blender {bpy.app.version_string} Cycles", "device": [d.name for d in bpy.context.preferences.addons['cycles'].preferences.devices if d.use],
       "config": str(cfg_path), "configSha256": hashlib.sha256(cfg_path.read_bytes()).hexdigest()[:16], "override": arg("--override"),
       "version": cfg["version"], "samples": samples, "adaptiveThreshold": bpy.context.scene.cycles.adaptive_threshold, "denoiser": "OIDN albedo+normal",
       "view": [bpy.context.scene.view_settings.view_transform, bpy.context.scene.view_settings.look], "res": [W, H], "buildSec": round(build_s, 1), "renders": []}
prefix = arg("--prefix", "")
if arg("--camseq"):
    seq = json.load(open(arg("--camseq")))
    fr = arg("--frames"); a, b = (map(int, fr.split("-")) if fr else (1, len(seq)))
    pmat = bpy.data.materials.get("lid_glass_panel"); pglow = pmat.node_tree.nodes["PANEL_GLOW"]; pbsdf = pmat.node_tree.nodes["Principled BSDF"]
    GLOW_K = float(cfg.get("panelGlowStrength", 3.0))
    for f in range(a, b + 1):
        spec = seq[f - 1]
        out = outdir / spec.get("file", f"f_{f:04d}.png")
        if out.exists() and out.stat().st_size > 0: continue
        if abs(spec.get("lidDeg", 0)) > 0.01 or abs(spec.get("yawDeg", 0)) > 0.01:
            print(f"WARN frame {f}: lidDeg/yawDeg 非 0，写实版暂不支持开盖/转台，按合盖静置渲染", flush=True)
        pn = spec.get("panel") or {}
        if pn.get("glow") and pn.get("level", 0) > 0:
            pglow.image = bpy.data.images.load(pn["glow"], check_existing=True); pbsdf.inputs["Emission Strength"].default_value = GLOW_K * pn["level"]
        else:
            pbsdf.inputs["Emission Strength"].default_value = 0.0
        lib.set_photo_cam(cam, spec, W, H)
        t1 = time.time(); bpy.context.scene.render.filepath = str(outdir / f".tmp_{f:04d}.png")
        bpy.ops.render.render(write_still=True)
        Path(bpy.context.scene.render.filepath).rename(out)
        log["renders"].append({"frame": f, "sec": round(time.time() - t1, 1)}); print(f"FRAME {f} {time.time() - t1:.1f}s", flush=True)
        json.dump(log, open(outdir / f"{prefix}render_log.json", "w"), ensure_ascii=False, indent=1)
else:
    for shot in arg("--shots", "wide").split(","):
        spec = cfg["cameras"][shot]; pitch = lib.set_photo_cam(cam, spec, W, H)
        out = outdir / f"{prefix}{shot}.png"
        t1 = time.time(); bpy.context.scene.render.filepath = str(out)
        bpy.ops.render.render(write_still=True)
        sec = time.time() - t1
        log["renders"].append({"shot": shot, "file": str(out), "sec": round(sec, 1), "camera": spec, "pitchDeg": round(pitch, 2)})
        print(f"SHOT {shot} {sec:.1f}s -> {out}", flush=True)
lp = outdir / f"{prefix}render_log.json"
json.dump(log, open(lp, "w"), ensure_ascii=False, indent=1)
print("TOTAL", round(time.time() - t0, 1), flush=True)
