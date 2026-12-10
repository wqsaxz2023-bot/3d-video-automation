() => {
  const E = window.video.engine, THREE_ = E.stage.scene.constructor; const out = { report: window.video.report, parts: {} };
  const role = new Map(); for (const m of E.P.meshes) role.set(m.userData.partId, m.userData.role);
  for (const [id, o] of E.P.parts) {
    o.updateWorldMatrix(true, true);
    let mn = [1e9, 1e9, 1e9], mx = [-1e9, -1e9, -1e9], tris = 0;
    o.traverse((m) => { if (!m.isMesh) return; const p = m.geometry.attributes.position, e = m.matrixWorld.elements; tris += (m.geometry.index ? m.geometry.index.count : p.count) / 3;
      for (let i = 0; i < p.count; i += 3) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i); const w = [e[0]*x+e[4]*y+e[8]*z+e[12], e[1]*x+e[5]*y+e[9]*z+e[13], e[2]*x+e[6]*y+e[10]*z+e[14]]; for (let k = 0; k < 3; k++) { if (w[k] < mn[k]) mn[k] = w[k]; if (w[k] > mx[k]) mx[k] = w[k]; } } });
    out.parts[id] = { role: role.get(id), visible: o.visible, tris, min: mn.map((v) => +(v * 1000).toFixed(1)), max: mx.map((v) => +(v * 1000).toFixed(1)) };
  }
  return out;
}
