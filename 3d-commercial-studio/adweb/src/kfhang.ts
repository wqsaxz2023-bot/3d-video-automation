// 挂起内裤 + 夹式衣架 + 墙面横杆：build/kf_one/kf_full.blend 已固化的现成物体（adweb/tools/export_kf_hang.py 只读导出），原位、原大小。
// 路径追踪英雄帧与实时渲染正片共用。内裤拆成本体 / 滚边两个单材质网格（路径追踪器不能有多材质分组网格，见 README）。
import * as THREE from 'three';

export async function loadKfHang(opts: { only?: string | null } = {}) {
  const D = '/library/garments/kf_briefs_hang/';
  const meta = await fetch(D + 'kf_hang.json').then((r) => r.json());
  const lin = (c: number[]) => new THREE.Color().setRGB(c[0], c[1], c[2], THREE.LinearSRGBColorSpace);
  const g = new THREE.Group(); g.name = 'KF_HANG';
  const BM = meta.briefsMix;
  const shared = new Map<string, THREE.Material>();
  // 源工程：trim 属性经线性渐变（0.45→0、0.55→1）在粉色本体与玫瑰色滚边之间混合；这里按三角面平均 trim ≥ 0.5 分成两组材质
  const pink = new THREE.MeshPhysicalMaterial({ color: lin(BM.pink.baseLinear), roughness: BM.pink.roughness, sheen: BM.pink.sheen, sheenRoughness: 0.6, sheenColor: lin(BM.pink.baseLinear).lerp(new THREE.Color(1, 1, 1), 0.3), side: THREE.DoubleSide });
  const trim = new THREE.MeshPhysicalMaterial({ color: lin(BM.trim.baseLinear), roughness: BM.trim.roughness, sheen: BM.trim.sheen, sheenRoughness: 0.6, sheenColor: lin(BM.trim.baseLinear).lerp(new THREE.Color(1, 1, 1), 0.3), side: THREE.DoubleSide });
  const only = opts.only;   // 诊断：brief 只加内裤，hw 只加衣架与横杆
  for (const o of meta.objects) {
    if ((only === 'brief' && !o.trim) || (only === 'hw' && o.trim)) continue;
    const [pos, idx] = await Promise.all([fetch(D + o.name + '.pos.bin').then((r) => r.arrayBuffer()), fetch(D + o.name + '.idx.bin').then((r) => r.arrayBuffer())]);
    const geo = new THREE.BufferGeometry(); geo.setAttribute('position', new THREE.BufferAttribute(new Float32Array(pos as ArrayBuffer), 3));
    let index: Uint32Array = new Uint32Array(idx as ArrayBuffer), mat: THREE.Material | THREE.Material[];
    if (o.trim) {
      // 拆成两个单材质网格（粉色本体 / 滚边），不用“材质数组 + 分组”：2026-11-03 对照实验显示 three-gpu-pathtracer 0.0.24
      // 在这个场景里遇到多材质分组网格时，全场材质映射会在多次运行间随机错乱（只加衣架横杆 3/3 稳定，加分组内裤 2/3 错乱）
      const t = new Float32Array((await fetch(D + o.name + '.trim.bin').then((r) => r.arrayBuffer())) as ArrayBuffer);
      const A: number[] = [], B: number[] = [];
      for (let k = 0; k < index.length; k += 3) ((t[index[k]] + t[index[k + 1]] + t[index[k + 2]]) / 3 >= 0.5 ? B : A).push(index[k], index[k + 1], index[k + 2]);
      for (const [ids, m, nm] of [[A, pink, '_body'], [B, trim, '_trim']] as const) {
        const gi = geo.clone(); gi.setIndex(new THREE.BufferAttribute(new Uint32Array(ids), 1)); gi.computeVertexNormals();
        gi.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(gi.attributes.position.count * 2), 2));
        const part = new THREE.Mesh(gi, m); part.name = o.name + nm; g.add(part);
      }
      continue;
    } else {
      const m = o.material || { name: 'default', baseLinear: [0.9, 0.9, 0.9], roughness: 0.4, metallic: 0 };
      if (!shared.has(m.name)) shared.set(m.name, new THREE.MeshStandardMaterial({ color: lin(m.baseLinear), roughness: m.roughness, metalness: m.metallic, side: THREE.DoubleSide }));
      mat = shared.get(m.name)!;   // 同名材质共用（衣架白塑料、弹簧钢、镀铬），减少路径追踪的材质数
    }
    geo.setIndex(new THREE.BufferAttribute(index, 1)); geo.computeVertexNormals();
    // 路径追踪器合并全部几何时要求各网格属性一致：补上与产品/房间网格相同的 uv（全 0，无贴图）
    geo.setAttribute('uv', new THREE.BufferAttribute(new Float32Array(geo.attributes.position.count * 2), 2));
    const mesh = new THREE.Mesh(geo, mat); mesh.name = o.name; g.add(mesh);
  }
  g.userData.objects = meta.objects.map((o: any) => [o.name, o.verts]);
  return g;
}
