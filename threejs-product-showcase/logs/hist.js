() => {
  const E = window.video.engine, P = E.P, out = { horiz: {}, wallZ: {}, wallX: {} };
  const inv = P.root.matrixWorld.clone().invert();
  const V = P.root.position.constructor; const a = new V(), b = new V(), c = new V(), n = new V();
  P.parts.get(79).traverse((m) => { if (!m.isMesh) return; const M = inv.clone().multiply(m.matrixWorld); const pos = m.geometry.attributes.position;
    for (let t = 0; t < pos.count / 3; t++) { a.fromBufferAttribute(pos, t*3).applyMatrix4(M); b.fromBufferAttribute(pos, t*3+1).applyMatrix4(M); c.fromBufferAttribute(pos, t*3+2).applyMatrix4(M);
      n.subVectors(b, a).cross(c.clone().sub(a)); const area = n.length() / 2; n.normalize();
      const cx = Math.abs((a.x+b.x+c.x)/3), cy = (a.y+b.y+c.y)/3, cz = (a.z+b.z+c.z)/3;
      if (cx > 0.0865 && cx < 0.1035 && cy > 0.300) {
        if (Math.abs(n.y) >= 0.5) { const k = (cy*1000).toFixed(0) + (n.y > 0 ? 'u' : 'd'); out.horiz[k] = (out.horiz[k] || 0) + area * 1e6; }
        else if (m.userData.role === 'lidSlotCavity' || cy > 0.3108) { const k = (Math.round(cz*100)).toString(); out.wallZ[k] = (out.wallZ[k]||0) + 1; const kx = (cx*1000).toFixed(0); out.wallX[kx] = (out.wallX[kx]||0)+1; }
      } } });
  for (const k in out.horiz) out.horiz[k] = Math.round(out.horiz[k]);
  return out;
}
