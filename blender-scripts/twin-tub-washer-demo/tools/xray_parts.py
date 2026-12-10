#!/usr/bin/env python3
"""内部零件 X 光识别图：隐藏指定外壳件，按零件 ID 伪彩色并标注 ID（用于定位进风口/PTC/出风口等）。
用法: venv/bin/python tools/xray_parts.py <out.png> '<camera json>' '<hide ids json>' [--variant vertical] [--only ids-json]
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import capture  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

out, cam, hide = sys.argv[1], json.loads(sys.argv[2]), json.loads(sys.argv[3])
variant = sys.argv[sys.argv.index("--variant") + 1] if "--variant" in sys.argv else "vertical"
only = json.loads(sys.argv[sys.argv.index("--only") + 1]) if "--only" in sys.argv else None
minsize = float(sys.argv[sys.argv.index("--minsize") + 1]) if "--minsize" in sys.argv else 0.012
JS = """([cam, hide, only, minsize]) => { const D = window.DEMO, P = D.product, THREE_V = D.camera.position.constructor;
  const scene = D.scene; const Box = (o) => { const b = { min: [1e9,1e9,1e9], max: [-1e9,-1e9,-1e9] };
    o.updateWorldMatrix(true, true); o.traverse((m) => { if (!m.isMesh) return; m.geometry.computeBoundingBox(); const bb = m.geometry.boundingBox.clone().applyMatrix4(m.matrixWorld);
      for (let k = 0; k < 3; k++) { const a = ['x','y','z'][k]; b.min[k] = Math.min(b.min[k], bb.min[a]); b.max[k] = Math.max(b.max[k], bb.max[a]); } }); return b; };
  const labels = [];
  for (const [id, o] of P.parts) {
    const vis = only ? only.includes(id) : !hide.includes(id); o.visible = vis; if (!vis) continue;
    const h = (id * 2654435761) % 360; const col = `hsl(${h},75%,55%)`;
    o.traverse((m) => { if (m.isMesh) m.material = new m.material.constructor({ color: col, roughness: 0.7, metalness: 0, side: 2 }); });
    const b = Box(o); const sz = Math.max(b.max[0]-b.min[0], b.max[1]-b.min[1], b.max[2]-b.min[2]);
    if (sz >= minsize) labels.push([id, new THREE_V((b.min[0]+b.max[0])/2, (b.min[1]+b.max[1])/2, (b.min[2]+b.max[2])/2), col]);
  }
  for (const k of Object.keys(D.panel.panels)) D.panel.panels[k].mesh.visible = false;
  return labels.length; }"""
LBL = """() => { const D = window.DEMO, P = D.product, V = D.camera.position.constructor; const c = document.createElement('canvas');
  const r = D.renderer.domElement.getBoundingClientRect(); c.width = r.width; c.height = r.height; c.style.cssText = 'position:absolute;left:0;top:0;pointer-events:none';
  document.querySelector('#stage').appendChild(c); const g = c.getContext('2d'); g.font = 'bold 13px sans-serif';
  for (const [id, o] of P.parts) { if (!o.visible) continue; const b = new (D.scene.constructor === undefined ? Object : Object)();
    let mn = [1e9,1e9,1e9], mx = [-1e9,-1e9,-1e9]; o.traverse((m) => { if (!m.isMesh) return; m.geometry.computeBoundingBox(); const bb = m.geometry.boundingBox.clone().applyMatrix4(m.matrixWorld);
      mn = [Math.min(mn[0], bb.min.x), Math.min(mn[1], bb.min.y), Math.min(mn[2], bb.min.z)]; mx = [Math.max(mx[0], bb.max.x), Math.max(mx[1], bb.max.y), Math.max(mx[2], bb.max.z)]; });
    if (Math.max(mx[0]-mn[0], mx[1]-mn[1], mx[2]-mn[2]) < %MIN%) continue;
    const p = new V((mn[0]+mx[0])/2, (mn[1]+mx[1])/2, (mn[2]+mx[2])/2).project(D.camera);
    if (p.z > 1) continue; const x = (p.x*0.5+0.5)*r.width, y = (-p.y*0.5+0.5)*r.height;
    g.fillStyle = 'rgba(0,0,0,0.75)'; const t = 'g' + id; const w = g.measureText(t).width; g.fillRect(x - 2, y - 11, w + 4, 14); g.fillStyle = '#fff'; g.fillText(t, x, y); }
  return true; }"""
httpd, port = capture.serve()
with sync_playwright() as pw:
    b, page, logs = capture.open_page(pw, port, 1600, 1000, f"&variant={variant}")
    page.evaluate("window.DEMO.seek(0.001, {labels:false, captions:false, review:'xraytool', doors:[0,0], yaw:0})")
    page.evaluate(JS, [cam, hide, only, minsize])
    page.evaluate("([c]) => window.DEMO.seek(0.001, {camera: c, labels:false, captions:false, doors:[0,0], yaw:0})", [cam])
    page.evaluate(LBL.replace("%MIN%", str(minsize)))
    page.locator("#stage").screenshot(path=out)
    b.close()
httpd.shutdown()
print("写入", out)
