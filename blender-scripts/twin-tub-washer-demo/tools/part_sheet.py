#!/usr/bin/env python3
"""单零件识别图：逐个只显示一个零件，按包围盒自动取景（3/4 视角 + 正视），拼成带 ID/尺寸的对照表。
用法: venv/bin/python tools/part_sheet.py <out.jpg> '<ids json>' [--variant vertical]
"""
import io
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

out, ids = sys.argv[1], json.loads(sys.argv[2])
variant = sys.argv[sys.argv.index("--variant") + 1] if "--variant" in sys.argv else "vertical"
O = json.load(open(Path(__file__).resolve().parents[1] / "build/obj_audit.json"))
og = {g["id"]: g for g in O["groups"]}
JS = """([id, view]) => { const D = window.DEMO, P = D.product, V = D.camera.position.constructor;
  for (const [k, o] of P.parts) o.visible = k === id;
  for (const k of Object.keys(D.panel.panels)) D.panel.panels[k].mesh.visible = false;
  const o = P.parts.get(id); let mn = [1e9,1e9,1e9], mx = [-1e9,-1e9,-1e9];
  o.updateWorldMatrix(true, true);
  o.traverse((m) => { if (!m.isMesh) return; m.material = new m.material.constructor({ color: '#c9ccd2', roughness: 0.55, side: 2 });
    m.geometry.computeBoundingBox(); const bb = m.geometry.boundingBox.clone().applyMatrix4(m.matrixWorld);
    mn = [Math.min(mn[0], bb.min.x), Math.min(mn[1], bb.min.y), Math.min(mn[2], bb.min.z)]; mx = [Math.max(mx[0], bb.max.x), Math.max(mx[1], bb.max.y), Math.max(mx[2], bb.max.z)]; });
  const c = new V((mn[0]+mx[0])/2, (mn[1]+mx[1])/2, (mn[2]+mx[2])/2); const s = Math.max(mx[0]-mn[0], mx[1]-mn[1], mx[2]-mn[2]);
  const dir = view === 0 ? new V(0.6, 0.45, 0.65).normalize() : new V(0, 0, 1); const d = s * 1.5 / Math.tan(15 * Math.PI / 180) / 1.6;
  const pos = c.clone().add(dir.multiplyScalar(d + s));
  return { pos: pos.toArray(), target: c.toArray(), fov: 30 }; }"""
httpd, port = capture.serve()
tiles = []
with sync_playwright() as pw:
    b, page, _ = capture.open_page(pw, port, 420, 340, f"&variant={variant}")
    page.evaluate("window.DEMO.seek(0.001, {labels:false, captions:false, doors:[0,0], yaw:0})")
    f = ImageFont.truetype("/System/Library/Fonts/Hiragino Sans GB.ttc", 15)
    for gid in ids:
        row = []
        for view in (0, 1):
            cam = page.evaluate(JS, [gid, view])
            page.evaluate("([c]) => window.DEMO.seek(0.001, {camera: c, labels:false, captions:false, doors:[0,0], yaw:0})", [cam])
            page.evaluate(JS, [gid, view])
            page.evaluate("([c]) => { const D = window.DEMO; D.camera.position.set(...c.pos); D.camera.lookAt(...c.target); D.camera.updateMatrixWorld(); }", [cam])
            page.evaluate("() => new Promise(r => { window.DEMO.renderer.render(window.DEMO.scene, window.DEMO.camera); requestAnimationFrame(() => r()); })")
            row.append(Image.open(io.BytesIO(page.locator("#stage").screenshot())).convert("RGB"))
        im = Image.new("RGB", (840, 364), (255, 255, 255)); im.paste(row[0], (0, 24)); im.paste(row[1], (420, 24))
        g = og[gid]; d = ImageDraw.Draw(im)
        d.text((6, 3), f"g{gid}  {g['size_mm'][0]:.0f}×{g['size_mm'][1]:.0f}×{g['size_mm'][2]:.0f}mm  tris {g['triangles']}  ctr obj({(g['min'][0]+g['max'][0])/2:.0f},{(g['min'][1]+g['max'][1])/2:.0f},{(g['min'][2]+g['max'][2])/2:.0f})",
               fill=(0, 0, 0), font=f)
        tiles.append(im)
    b.close()
httpd.shutdown()
cols = 2
rows = (len(tiles) + cols - 1) // cols
sheet = Image.new("RGB", (840 * cols, 364 * rows), (230, 230, 230))
for i, t in enumerate(tiles):
    sheet.paste(t, ((i % cols) * 840, (i // cols) * 364))
sheet.save(out, quality=85)
print("写入", out, len(tiles))
