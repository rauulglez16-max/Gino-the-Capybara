// A building site in Gino's world: beaver builders in hard hats, machines, and a building that grows over a few real
// days (gino/buildings.py keeps the clock; world.js asks for a site for each building in /api/live).
// createSite({ scene, ground, x, z, rotY, beavers, name }) -> { group, setProgress(p 0..1, hoursLeft), update(t, dt) }
// p: 0-0.26 digging + foundations, 0.26-0.62 walls block by block, 0.56-0.9 columns, roof frame and tiles,
// 0.9-1 banners and the ribbon, 1 = open (the crew, fence and machines go home). The beavers come from
// static/models/beavers.glb (models/beavers). A new kind of building can reuse the site: give it a builder like
// museum() below that returns the same parts.
import * as THREE from 'three';

const C = h => new THREE.Color(h);
const M = (color, o = {}) => new THREE.MeshStandardMaterial({ color, roughness: 0.8, metalness: 0, ...o });
const box = (w, h, d) => new THREE.BoxGeometry(w, h, d);
const cyl = (r1, r2, h, n = 16) => new THREE.CylinderGeometry(r1, r2, h, n);
const smooth = (a, b, v) => THREE.MathUtils.smoothstep(v, a, b);
const seg = (p, a, b) => THREE.MathUtils.clamp((p - a) / (b - a), 0, 1);
function add(parent, geo, mat, x = 0, y = 0, z = 0, rx = 0, ry = 0, rz = 0) {
  const m = new THREE.Mesh(geo, mat); m.position.set(x, y, z); m.rotation.set(rx, ry, rz); m.castShadow = m.receiveShadow = true; parent.add(m); return m;
}
function rng(seed) { let s = seed; return () => (s = (s * 9301 + 49297) % 233280) / 233280; }

function textTex(lines, w = 1024, h = 512, bg = '#f6efe0', fg = '#3a2a1c', border = '#3a2a1c') {
  const cv = document.createElement('canvas'); cv.width = w; cv.height = h; const x = cv.getContext('2d');
  x.fillStyle = bg; x.fillRect(0, 0, w, h); if (border) { x.strokeStyle = border; x.lineWidth = 18; x.strokeRect(9, 9, w - 18, h - 18); }
  x.fillStyle = fg; x.textAlign = 'center'; x.textBaseline = 'middle';
  let y = h / 2 - (lines.length - 1) * h * 0.13;
  for (const [txt, size, font] of lines) { x.font = `${font || 'bold'} ${size}px Georgia, serif`; x.fillText(txt, w / 2, y); y += h * 0.26; }
  const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t;
}

// ---------------------------------------------------------------- the museum itself (W x D footprint, front at +z)
const W = 8, D = 5.6, WALL = 4.0, BW = 0.5, BH = 0.25, BD = 0.34;
function museum(stone, roofCol) {
  const g = new THREE.Group(), r = rng(3);
  const parts = {};
  // steps / base
  const base = new THREE.Group(); g.add(base); parts.base = base;
  [[W + 1.6, D + 2.6, 0], [W + 1.0, D + 2.0, 0.18], [W + 0.4, D + 1.4, 0.36]].forEach(([w, d, y], i) =>
    add(base, box(w, 0.18, d), M(C('#cfc6b4').offsetHSL(0, 0, -i * 0.03)), 0, y + 0.09, 0.4));
  // walls: block by block (an instanced mesh whose count grows)
  const holes = [[0, 0, 1.5, 2.8], [-2.6, 1.3, 1.1, 1.5], [2.6, 1.3, 1.1, 1.5]];   // front: door, two windows [x, y0, w, h]
  const sideHoles = [[0, 1.3, 1.1, 1.5]];
  const blocks = [];
  const rows = Math.round(WALL / BH);
  for (let j = 0; j < rows; j++) {
    const y = 0.54 + j * BH + BH / 2, off = (j % 2) * BW / 2;
    const run = (len, place, hl) => { for (let u = -len / 2 + off; u < len / 2 - 0.01; u += BW) { const c = u + BW / 2;
      if (c + BW / 2 > len / 2 - 0.2 || c - BW / 2 < -len / 2 + 0.2) continue; if (hl.some(([hx, hy, hw, hh]) => Math.abs(c - hx) < hw / 2 + 0.05 && y - 0.54 > hy && y - 0.54 < hy + hh)) continue;
      blocks.push([...place(c), y, j]); } };
    run(W, c => [c, D / 2, 0], holes); run(W, c => [c, -D / 2, 0], []);
    run(D - BD * 2, c => [-W / 2 + BD / 2, c, Math.PI / 2], sideHoles); run(D - BD * 2, c => [W / 2 - BD / 2, c, Math.PI / 2], sideHoles);
  }
  blocks.sort((a, b) => a[4] - b[4] || r() - 0.5);
  const bm = new THREE.InstancedMesh(box(BW - 0.02, BH - 0.02, BD), M('#ffffff', { roughness: 0.9 }), blocks.length);
  const m4 = new THREE.Matrix4(), q = new THREE.Quaternion(), col = new THREE.Color();
  blocks.forEach(([x, z, ry, y], i) => { q.setFromAxisAngle(new THREE.Vector3(0, 1, 0), ry); m4.compose(new THREE.Vector3(x, y, z), q, new THREE.Vector3(1, 1, 1)); bm.setMatrixAt(i, m4);
    bm.setColorAt(i, col.copy(stone).offsetHSL((r() - 0.5) * 0.02, (r() - 0.5) * 0.05, (r() - 0.5) * 0.07)); });
  bm.castShadow = bm.receiveShadow = true; bm.count = 0; g.add(bm); parts.blocks = bm; parts.nBlocks = blocks.length;
  // inside back (so you don't see through the door)
  const inner = add(g, box(W - 0.8, 0.05, D - 0.8), M('#cbbd9f'), 0, 0.56, 0); parts.inner = inner;
  const quoins = new THREE.Group(); g.add(quoins); parts.quoins = quoins;
  for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) add(quoins, box(0.62, WALL, 0.62), M('#efe8da'), a * (W / 2 - 0.12), 0.54 + WALL / 2, b * (D / 2 - 0.12));
  // door, windows, cornice
  const trim = new THREE.Group(); g.add(trim); parts.trim = trim;
  add(trim, box(1.4, 2.7, 0.08), M('#6b3f22'), 0, 0.54 + 1.35, D / 2 + 0.12);
  add(trim, box(0.04, 2.6, 0.1), M('#4a2a16'), 0, 0.54 + 1.35, D / 2 + 0.17);
  for (const s of [-1, 1]) add(trim, new THREE.SphereGeometry(0.05, 10, 8), M('#d8b04a', { metalness: 0.8, roughness: 0.3 }), s * 0.12, 0.54 + 1.3, D / 2 + 0.2);
  const glass = M('#9cc3d8', { roughness: 0.1, metalness: 0.3, emissive: C('#ffd98a'), emissiveIntensity: 0.15 });
  for (const s of [-1, 1]) { add(trim, box(1.0, 1.4, 0.06), glass, s * 2.6, 0.54 + 2.05, D / 2 + 0.05); add(trim, box(1.2, 0.12, 0.25), M('#e8e0cf'), s * 2.6, 0.54 + 1.28, D / 2 + 0.12);
    add(trim, box(0.05, 1.4, 0.08), M('#e8e0cf'), s * 2.6, 0.54 + 2.05, D / 2 + 0.1); add(trim, box(1.0, 0.05, 0.08), M('#e8e0cf'), s * 2.6, 0.54 + 2.05, D / 2 + 0.1);
    add(trim, box(0.06, 1.4, 1.0), glass, s * (W / 2 + 0.02), 0.54 + 2.05, 0); }
  add(trim, box(W + 0.3, 0.3, D + 0.3), M('#e8e0cf'), 0, 0.54 + WALL + 0.15, 0);   // cornice
  // portico: four columns, frieze with the name, pediment
  const porch = new THREE.Group(); g.add(porch); parts.porch = porch;
  for (const cx of [-3.3, -1.1, 1.1, 3.3]) { add(porch, cyl(0.26, 0.3, WALL, 20), M('#efe8da'), cx, 0.54 + WALL / 2, D / 2 + 1.25);
    add(porch, box(0.7, 0.2, 0.7), M('#e3dccd'), cx, 0.64, D / 2 + 1.25); add(porch, box(0.72, 0.22, 0.72), M('#e3dccd'), cx, 0.54 + WALL - 0.11, D / 2 + 1.25); }
  const frieze = add(porch, box(W + 0.3, 0.7, 1.9), M('#ebe4d5'), 0, 0.54 + WALL + 0.35, D / 2 + 0.95);
  const name = new THREE.Mesh(new THREE.PlaneGeometry(5.6, 0.56), new THREE.MeshStandardMaterial({ map: textTex([["GINO'S MUSEUM", 150]], 1400, 140, '#ebe4d5', '#5a4630', null), roughness: 0.9 }));
  name.position.set(0, 0.54 + WALL + 0.35, D / 2 + 1.91); porch.add(name);
  // roof (trusses first, then tiles row by row) + pediment triangle
  const RH = 1.7, roof = new THREE.Group(); g.add(roof); parts.roof = roof;
  const tri = new THREE.Shape([new THREE.Vector2(-W / 2 - 0.2, 0), new THREE.Vector2(W / 2 + 0.2, 0), new THREE.Vector2(0, RH)]);
  const ped = new THREE.Mesh(new THREE.ExtrudeGeometry(tri, { depth: 0.3, bevelEnabled: false }), M('#ece5d6')); ped.position.set(0, 0.54 + WALL + 0.7, D / 2 + 1.6); ped.castShadow = true; roof.add(ped);
  const back = ped.clone(); back.position.z = -D / 2 - 0.2; roof.add(back);
  const oc = add(roof, new THREE.CircleGeometry(0.32, 24), M('#9cc3d8', { roughness: 0.1, emissive: C('#ffd98a'), emissiveIntensity: 0.2 }), 0, 0.54 + WALL + 0.7 + 0.62, D / 2 + 1.91);
  parts.pediment = [ped, back, oc];
  const trusses = new THREE.Group(); roof.add(trusses); parts.trusses = trusses;
  const wood = M('#b88a55');
  const L = Math.hypot(W / 2 + 0.3, RH), ang = Math.atan2(RH, W / 2 + 0.3);
  for (let z = -D / 2; z <= D / 2 + 1.6; z += 0.9) for (const s of [-1, 1]) add(trusses, box(L, 0.14, 0.12), wood, s * (W / 4 + 0.08), 0.54 + WALL + 0.7 + RH / 2, z, 0, 0, -s * ang);
  const tiles = [], TR = 9, TC = 22, tl = D + 2.0;
  for (let i = 0; i < TR; i++) for (const s of [-1, 1]) for (let k = 0; k < TC; k++) tiles.push([i, s, k]);
  tiles.sort((a, b) => a[0] - b[0] || r() - 0.5);
  const tm = new THREE.InstancedMesh(box(L / TR + 0.04, 0.07, tl / TC + 0.02), M('#ffffff', { roughness: 0.7 }), tiles.length);
  tiles.forEach(([i, s, k], n) => { const u = (i + 0.5) / TR; const x = s * (W / 2 + 0.3) * (1 - u), y = 0.54 + WALL + 0.78 + RH * u, z = -D / 2 - 0.2 + (k + 0.5) * tl / TC;
    q.setFromEuler(new THREE.Euler(0, 0, -s * ang)); m4.compose(new THREE.Vector3(x, y, z), q, new THREE.Vector3(1, 1, 1)); tm.setMatrixAt(n, m4);
    tm.setColorAt(n, col.copy(roofCol).offsetHSL(0, (r() - 0.5) * 0.06, (r() - 0.5) * 0.08)); });
  tm.castShadow = tm.receiveShadow = true; tm.count = 0; roof.add(tm); parts.tiles = tm; parts.nTiles = tiles.length;
  // banners either side of the door
  const banners = new THREE.Group(); g.add(banners); parts.banners = banners;
  const bt = textTex([['🖼️', 200, ''], ['ART', 120], ['by Gino', 80, 'italic']], 400, 900, '#c4602a', '#fff6e6', '#8a3d16');
  for (const s of [-1, 1]) { const b = new THREE.Mesh(new THREE.PlaneGeometry(0.75, 1.7), new THREE.MeshStandardMaterial({ map: bt, side: THREE.DoubleSide, roughness: 0.9 })); b.position.set(s * 2.2, 0.54 + 3.1, D / 2 + 1.55); banners.add(b);
    add(banners, cyl(0.025, 0.025, 0.9), M('#3a2a1c'), s * 2.2, 0.54 + 3.98, D / 2 + 1.55, 0, 0, Math.PI / 2); }
  return { g, parts };
}

// ---------------------------------------------------------------- machines
const YEL = () => M('#f2b51a', { roughness: 0.45, metalness: 0.15 });
const DARK = () => M('#2b2b2d', { roughness: 0.7 });
function digger() {
  const g = new THREE.Group(), y = YEL(), d = DARK();
  for (const s of [-1, 1]) { add(g, box(2.6, 0.55, 0.55), d, 0, 0.3, s * 0.75); for (let i = -1; i <= 1; i++) add(g, cyl(0.24, 0.24, 0.58, 14), M('#555'), i * 0.95, 0.3, s * 0.75, Math.PI / 2); }
  const top = new THREE.Group(); top.position.y = 0.62; g.add(top);
  add(top, box(2.2, 0.7, 1.7), y, -0.2, 0.35, 0); add(top, box(0.6, 0.6, 1.6), d, -1.2, 0.4, 0);
  add(top, box(0.95, 1.0, 0.85), y, 0.35, 1.15, 0.38); add(top, box(0.8, 0.75, 0.8), M('#9cc3d8', { roughness: 0.1, metalness: 0.3, transparent: true, opacity: 0.55 }), 0.38, 1.18, 0.38);
  add(top, cyl(0.05, 0.05, 0.6), d, -0.8, 1.0, -0.5);
  const boom = new THREE.Group(); boom.position.set(0.7, 0.6, -0.35); top.add(boom);
  add(boom, box(2.2, 0.32, 0.3), y, 1.0, 0, 0); boom.rotation.z = 0.55;
  const stick = new THREE.Group(); stick.position.set(2.05, 0, 0); boom.add(stick);
  add(stick, box(1.6, 0.24, 0.24), y, 0.75, 0, 0); stick.rotation.z = -1.7;
  const bucket = new THREE.Group(); bucket.position.set(1.55, 0, 0); stick.add(bucket);
  add(bucket, box(0.5, 0.45, 0.6), d, 0.15, -0.1, 0); bucket.rotation.z = -0.6;
  const dirt = add(bucket, new THREE.SphereGeometry(0.28, 10, 8), M('#6b4a2c'), 0.15, 0.08, 0); dirt.scale.y = 0.6;
  return { g, top, boom, stick, bucket, cab: top };
}
function crane(h = 13) {
  const g = new THREE.Group(), y = M('#e8a10f', { roughness: 0.45, metalness: 0.3 });
  add(g, box(1.6, 0.4, 1.6), M('#9a9a96'), 0, 0.2, 0);
  const s = 0.75, n = Math.round(h / 0.75);
  for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) add(g, box(0.09, h, 0.09), y, a * s / 2, h / 2 + 0.4, b * s / 2);
  for (let i = 0; i < n; i++) { const yy = 0.4 + i * 0.75; for (let k = 0; k < 4; k++) { const brace = add(g, box(0.04, 1.06, 0.04), y, 0, yy + 0.375, 0);
    const ang = k * Math.PI / 2; brace.position.x = Math.sin(ang) * s / 2; brace.position.z = Math.cos(ang) * s / 2; brace.rotation.set(0, ang, (i % 2 ? 1 : -1) * 0.78); } }
  const top = new THREE.Group(); top.position.y = h + 0.4; g.add(top);
  add(top, box(1.0, 0.9, 1.0), y, 0, 0.45, 0); add(top, box(0.7, 0.7, 0.7), M('#9cc3d8', { roughness: 0.1, metalness: 0.4 }), 0.3, -0.25, 0.35);
  for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) add(top, box(9.5, 0.07, 0.07), y, 3.4, 0.95 + (b > 0 ? 0 : 0.0), a * 0.3);
  for (let i = 0; i < 12; i++) add(top, box(0.05, 0.6, 0.05), y, -1 + i * 0.75, 1.15, 0, 0, 0, (i % 2 ? 1 : -1) * 0.6);
  add(top, box(9.5, 0.07, 0.07), y, 3.4, 1.45, 0);
  add(top, box(2.6, 0.12, 0.6), y, -2.2, 0.95, 0); add(top, box(0.8, 0.9, 0.8), M('#888884'), -3.0, 0.5, 0);
  add(top, cyl(0.03, 0.03, 2.0), y, 0, 2.0, 0);
  const trolley = new THREE.Group(); trolley.position.set(6, 0.85, 0); top.add(trolley);
  add(trolley, box(0.5, 0.2, 0.6), DARK());
  const cable = add(trolley, cyl(0.015, 0.015, 1, 6), DARK(), 0, -0.5, 0);
  const hook = new THREE.Group(); trolley.add(hook);
  add(hook, box(0.25, 0.3, 0.15), M('#e0b020'), 0, 0, 0);
  const load = new THREE.Group(); hook.add(load);
  add(load, box(1.1, 0.12, 1.1), M('#a07b4e'), 0, -0.9, 0);
  for (let i = 0; i < 3; i++) for (let k = 0; k < 2; k++) add(load, box(BW - 0.02, BH - 0.02, BD), M('#e6dcc6'), (k - 0.5) * 0.52, -0.71, (i - 1) * 0.36);
  for (const [a, b] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) { const l = add(load, cyl(0.01, 0.01, 1.0, 4), DARK(), a * 0.25, -0.4, b * 0.25); l.rotation.set(b * 0.5, 0, -a * 0.5); }
  return { g, top, trolley, cable, hook, load, setDrop(dy) { cable.scale.y = dy; cable.position.y = -dy / 2; hook.position.y = -dy; } };
}
function mixer() {
  const g = new THREE.Group();
  add(g, box(1.4, 0.12, 0.7), DARK(), 0, 0.45, 0);
  for (const s of [-1, 1]) add(g, cyl(0.3, 0.3, 0.12, 16), M('#333'), -0.3, 0.3, s * 0.42, Math.PI / 2);
  add(g, box(0.1, 0.5, 0.1), DARK(), 0.6, 0.25, 0);
  const pts = [[0, 0.0], [0.38, 0.05], [0.5, 0.35], [0.46, 0.7], [0.25, 0.95], [0.18, 1.02]].map(([x, y]) => new THREE.Vector2(x, y));
  const drum = new THREE.Mesh(new THREE.LatheGeometry(pts, 24), M('#e2621f', { roughness: 0.5, side: THREE.DoubleSide }));
  drum.castShadow = true; const piv = new THREE.Group(); piv.position.set(0.1, 0.95, 0); piv.rotation.z = -0.9; piv.add(drum); g.add(piv);
  for (let i = 0; i < 4; i++) { const f = add(drum, box(0.06, 0.6, 0.04), M('#b0481a'), 0, 0.45, 0); f.position.x = Math.cos(i * 1.57) * 0.47; f.position.z = Math.sin(i * 1.57) * 0.47; f.rotation.y = -i * 1.57; }
  return { g, drum };
}
function wheelbarrow() {
  const g = new THREE.Group();
  const tray = new THREE.Mesh(new THREE.CylinderGeometry(0.42, 0.28, 0.32, 4, 1, true), M('#2f7d4a', { side: THREE.DoubleSide, metalness: 0.3, roughness: 0.5 }));
  tray.rotation.y = Math.PI / 4; tray.scale.set(1.3, 1, 0.9); tray.position.set(0.55, 0.55, 0); tray.castShadow = true; g.add(tray);
  const sand = add(g, new THREE.SphereGeometry(0.33, 12, 8), M('#c9a46a'), 0.55, 0.62, 0); sand.scale.set(1.2, 0.35, 0.85);
  add(g, cyl(0.17, 0.17, 0.08, 16), M('#222'), 1.05, 0.17, 0, Math.PI / 2);
  for (const s of [-1, 1]) { add(g, box(1.3, 0.04, 0.04), M('#555'), 0.35, 0.45, s * 0.22, 0, 0, -0.15); add(g, box(0.04, 0.4, 0.04), M('#555'), 0.25, 0.22, s * 0.22); }
  return { g, sand };
}
function scaffold(w, d, h) {
  const g = new THREE.Group(), pole = M('#9aa0a6', { metalness: 0.6, roughness: 0.4 }), plank = M('#c9a46a');
  const lv = Math.max(1, Math.round(h / 1.5));
  for (const [sx, sz, len, alongX] of [[0, d / 2 + 0.7, w + 1.4, true], [0, -d / 2 - 0.7, w + 1.4, true], [-w / 2 - 0.7, 0, d + 1.4, false], [w / 2 + 0.7, 0, d + 1.4, false]]) {
    const n = Math.round(len / 1.8);
    for (let i = 0; i <= n; i++) for (const o of [0, 0.7]) { const u = -len / 2 + i * len / n;
      const px = alongX ? u : sx + Math.sign(sx) * (o - 0.35), pz = alongX ? sz + Math.sign(sz) * (o - 0.35) : u;
      add(g, cyl(0.035, 0.035, lv * 1.5 + 0.5, 6), pole, px, (lv * 1.5 + 0.5) / 2, pz); }
    for (let k = 1; k <= lv; k++) { const yy = k * 1.5;
      add(g, box(alongX ? len : 0.75, 0.06, alongX ? 0.75 : len), plank, sx, yy, sz);
      for (const o of [-0.35, 0.35]) add(g, cyl(0.025, 0.025, len, 6), pole, alongX ? sx : sx + o, yy + 0.9, alongX ? sz + o : sz, alongX ? 0 : Math.PI / 2, 0, alongX ? Math.PI / 2 : 0); }
  }
  return g;
}
function barrier(len) {
  const g = new THREE.Group(), tex = (() => { const cv = document.createElement('canvas'); cv.width = 256; cv.height = 32; const x = cv.getContext('2d');
    for (let i = 0; i < 8; i++) { x.fillStyle = i % 2 ? '#ffffff' : '#e5531a'; x.beginPath(); x.moveTo(i * 32, 32); x.lineTo(i * 32 + 32, 0); x.lineTo(i * 32 + 64, 0); x.lineTo(i * 32 + 32, 32); x.fill(); }
    const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace; t.wrapS = THREE.RepeatWrapping; t.repeat.x = len / 1.6; return t; })();
  add(g, box(len, 0.22, 0.05), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.6 }), 0, 0.85, 0);
  for (const s of [-1, 1]) { add(g, box(0.06, 0.95, 0.06), M('#ddd'), s * (len / 2 - 0.1), 0.47, 0); add(g, box(0.5, 0.08, 0.3), M('#333'), s * (len / 2 - 0.1), 0.04, 0); }
  return g;
}
function cone() { const g = new THREE.Group(); add(g, box(0.36, 0.04, 0.36), M('#e5531a'), 0, 0.02, 0); add(g, cyl(0.03, 0.15, 0.55, 14), M('#ef5f1f', { roughness: 0.5 }), 0, 0.3, 0);
  add(g, cyl(0.075, 0.105, 0.1, 14), M('#fff'), 0, 0.33, 0); return g; }
function pallet(nx, ny, nz, stone) { const g = new THREE.Group(); add(g, box(nx * BW + 0.1, 0.12, nz * BD + 0.15), M('#a07b4e'), 0, 0.06, 0);
  for (let a = 0; a < nx; a++) for (let b = 0; b < ny; b++) for (let c = 0; c < nz; c++) add(g, box(BW - 0.02, BH - 0.02, BD - 0.02), M(stone), (a - (nx - 1) / 2) * BW, 0.12 + BH / 2 + b * BH, (c - (nz - 1) / 2) * BD);
  return g; }
function planks() { const g = new THREE.Group(); for (let i = 0; i < 7; i++) add(g, box(2.6, 0.06, 0.22), M('#c9a46a'), 0, 0.05 + i * 0.065, (i % 3 - 1) * 0.24 + (i % 2) * 0.02, 0, (i % 2) * 0.04); return g; }

// ---------------------------------------------------------------- the whole site
export function createSite({ scene, ground = () => 0, x = 0, z = 0, rotY = 0, scale = 0.7, beavers, name = "Gino's Museum", days = 3 }) {
  // stand on the middle of the plot (world.js levels it); a skirt of earth fills any dip under the edges
  let top = -Infinity, low = Infinity; for (let a = -9; a <= 9; a += 1.5) for (let b = -7; b <= 7; b += 1.5) { const h = ground(x + a * scale, z + b * scale); top = Math.max(top, h); low = Math.min(low, h); }
  const group = new THREE.Group(); group.position.set(x, ground(x, z), z); group.rotation.y = rotY; group.scale.setScalar(scale); scene.add(group);
  const skirt = add(group, cyl(1, 1.15, 1, 40), M('#8a6a48', { roughness: 1 }), 0, -0.5, 0.4); skirt.scale.set(W / 2 + 3.4, Math.max(0, top - ground(x, z)) / scale + 0.4, D / 2 + 3.9); skirt.position.y = -skirt.scale.y / 2 - 0.01;
  const stone = C('#e9dcc3'), roofC = C('#5d6f86');
  const { g: house, parts } = museum(stone, roofC); group.add(house);
  // the plot: churned earth, then a concrete slab
  const earth = add(group, new THREE.CircleGeometry(1, 40), M('#7a5a3a', { roughness: 1 }), 0, 0.03, 0.6, -Math.PI / 2); earth.scale.set(W / 2 + 3.2, D / 2 + 3.6, 1); earth.castShadow = false;
  const holeM = add(group, box(W + 0.6, 0.5, D + 0.6), M('#5c4228', { roughness: 1 }), 0, -0.2, 0);
  const slab = add(group, box(W + 0.6, 0.36, D + 0.6), M('#b9b6ae', { roughness: 0.95 }), 0, 0.2, 0);
  const mounds = new THREE.Group(); group.add(mounds);
  for (const [mx, mz, s] of [[-W / 2 - 2.2, -1.8, 1.2], [-W / 2 - 1.6, -3.4, 0.8], [W / 2 + 2.4, -2.8, 0.9]]) { const m = add(mounds, new THREE.SphereGeometry(1, 16, 10), M('#6e5034', { roughness: 1 }), mx, 0, mz); m.scale.set(s * 1.3, s * 0.65, s); }
  // fence around the plot, with the sign
  const fence = new THREE.Group(); group.add(fence);
  const fx = W / 2 + 3.4, fzF = D / 2 + 3.9, fzB = -D / 2 - 3.2;
  for (let u = -fx + 1; u < fx; u += 2.05) { if (Math.abs(u) > 1.6) { const b = barrier(2); b.position.set(u, 0, fzF); fence.add(b); } const b2 = barrier(2); b2.position.set(u, 0, fzB); fence.add(b2); }
  for (let u = fzB + 1; u < fzF; u += 2.05) for (const s of [-1, 1]) { const b = barrier(2); b.position.set(s * fx, 0, u); b.rotation.y = Math.PI / 2; fence.add(b); }
  const sign = new THREE.Group(); sign.position.set(-3.2, 0, fzF + 0.25); group.add(sign);
  const signTex = { tex: null, day: -1 };
  const face = add(sign, new THREE.PlaneGeometry(2.4, 1.3), new THREE.MeshStandardMaterial({ roughness: 0.9 }), 0, 1.75, 0.06);
  add(sign, box(2.6, 1.5, 0.08), M('#3a2a1c'), 0, 1.75, 0); for (const s of [-1, 1]) add(sign, box(0.1, 1.2, 0.1), M('#6b4a2c'), s * 1.0, 0.6, 0);
  function paintSign(p, hoursLeft) { const left = Math.max(1, Math.ceil(hoursLeft)); const key = p >= 1 ? 'open' : Math.ceil(left / 6);
    if (key === signTex.day) return; signTex.day = key; signTex.tex?.dispose();
    signTex.tex = textTex(p >= 1 ? [['NOW OPEN!', 120], [name, 80, 'italic']] : [['Coming soon', 70, 'italic'], [name, 100], [left > 24 ? `opens in ${Math.ceil(left / 24)} days` : `opens in ${left} hour${left === 1 ? '' : 's'}`, 64]], 1024, 560, '#fff6e2', '#3a2a1c', '#e5531a');
    face.material.map = signTex.tex; face.material.needsUpdate = true; }
  const cones = new THREE.Group(); group.add(cones);
  for (const [cx, cz] of [[-1.5, fzF + 0.3], [1.5, fzF + 0.3], [-1.3, fzF + 1.0], [1.3, fzF + 1.0]]) { const c = cone(); c.position.set(cx, 0, cz); cones.add(c); }
  // machines and supplies
  const dig = digger(); dig.g.position.set(W / 2 + 1.0, 0, 1.0); dig.g.rotation.y = Math.PI * 0.95; group.add(dig.g);
  const cr = crane(10); cr.g.position.set(-W / 2 - 2.3, 0, -D / 2 - 1.6); group.add(cr.g);
  const mix = mixer(); mix.g.position.set(W / 2 + 2.2, 0, -2.6); mix.g.rotation.y = -0.6; group.add(mix.g);
  const wb = wheelbarrow(); group.add(wb.g);
  const pal = [pallet(3, 4, 3, stone), pallet(3, 3, 3, stone)]; pal[0].position.set(-W / 2 - 1.8, 0, 2.6); pal[1].position.set(-W / 2 - 1.9, 0, 1.1); pal.forEach(p => group.add(p));
  const pl = planks(); pl.position.set(W / 2 + 1.9, 0, 3.6); pl.rotation.y = 0.2; group.add(pl);
  const sc = scaffold(W, D, WALL + 0.6); group.add(sc);
  // the builders
  const crew = [];
  const B = n => { const src = beavers?.getObjectByName('beaver_' + n); if (!src) return new THREE.Group(); const o = src.clone(); o.position.set(0, 0, 0); o.rotation.set(0, 0, 0);
    o.traverse(m => { if (m.isMesh) { m.castShadow = true; m.receiveShadow = true; } }); return o; };
  const hire = (pose, s = 0.72) => { const o = B(pose); o.scale.setScalar(s); const w = new THREE.Group(); w.add(o); group.add(w); crew.push(w); w.userData = { pose, phase: Math.random() * 6 }; return w; };
  const boss = hire('plans'), hammerer = hire('hammer'), carrier = hire('carry'), pusher = hire('push'), waver = hire('wave'), hammer2 = hire('hammer'), driver = hire('wave', 0.6), craneOp = hire('wave', 0.5);
  dig.cab.add(driver); driver.position.set(0.35, 0.68, 0.38);   // add() moves them out of the group into the cab
  cr.top.add(craneOp); craneOp.position.set(0.25, -0.62, 0.35); craneOp.rotation.y = Math.PI / 2;
  const done = new THREE.Group(); group.add(done);   // after opening: flowers by the steps
  for (const s of [-1, 1]) for (let i = 0; i < 9; i++) { const f = add(done, new THREE.SphereGeometry(0.16, 8, 6), M(['#e85b6c', '#f2c94c', '#ffffff', '#c062b8', '#f08a2c'][i % 5]), s * (1.4 + (i % 3) * 0.35), 0.2, D / 2 + 2.4 + Math.floor(i / 3) * 0.4 + (i % 2) * 0.15); f.scale.y = 0.7; }
  for (let i = 0; i < 6; i++) { const st = add(done, cyl(0.42, 0.46, 0.08, 9), M('#cfc8b8', { roughness: 1 }), (i % 2 - 0.5) * 0.5, 0.04, D / 2 + 2.8 + i * 1.0); st.rotation.y = i; }
  const ribbon = add(group, box(2.0, 0.08, 0.02), M('#d9463e'), 0, 1.25, D / 2 + 2.05);

  let P = 0;
  function setProgress(p, hoursLeft = (1 - p) * days * 24) {
    P = THREE.MathUtils.clamp(p, 0, 1);
    const dig1 = seg(P, 0, 0.14), slab1 = seg(P, 0.12, 0.26), walls = seg(P, 0.26, 0.62), cols = seg(P, 0.56, 0.7), truss = seg(P, 0.64, 0.76), tile = seg(P, 0.74, 0.9);
    const open = P >= 1, finishing = P >= 0.9;
    holeM.visible = P < 0.26;
    holeM.material.color.set(dig1 < 0.05 ? '#7a5a3a' : '#4f3820');
    slab.visible = slab1 > 0; slab.scale.set(1, Math.max(0.01, slab1), 1); slab.position.y = 0.18 * slab1;
    mounds.visible = !open; mounds.scale.setScalar(0.4 + dig1 * 0.6 - seg(P, 0.85, 1) * 0.6 + 0.0001);
    parts.base.visible = P >= 0.24; parts.base.scale.y = Math.max(0.01, seg(P, 0.24, 0.3));
    parts.blocks.count = Math.floor(parts.nBlocks * walls);
    parts.inner.visible = P >= 0.26; parts.quoins.visible = walls > 0; parts.quoins.scale.y = Math.max(0.01, walls); parts.quoins.position.y = 0.54 * (1 - walls);
    parts.trim.visible = walls >= 1; parts.porch.visible = cols > 0;
    parts.porch.children.forEach((c, i) => { c.visible = cols >= 1 || (c.geometry.type === 'CylinderGeometry' ? true : false); });
    parts.porch.children.forEach(c => { if (c.geometry.type === 'CylinderGeometry') { c.scale.y = Math.max(0.01, cols); c.position.y = 0.54 + WALL * cols / 2; } });
    parts.roof.visible = truss > 0; parts.trusses.visible = truss > 0 && tile < 1;
    parts.trusses.children.forEach((c, i, a) => { c.visible = i < Math.ceil(a.length * truss); });
    parts.pediment.forEach(m => m.visible = tile > 0.3);
    parts.tiles.count = Math.floor(parts.nTiles * tile);
    parts.banners.visible = finishing;
    sc.visible = walls > 0 && !finishing; sc.scale.y = Math.max(0.05, Math.min(1, walls * 1.15 + truss * 0.2));
    cr.g.visible = P > 0.24 && P < 0.92; dig.g.visible = P < 0.3; mix.g.visible = P > 0.1 && P < 0.66;
    pal[0].visible = P > 0.2 && P < 0.6; pal[1].visible = P > 0.2 && P < 0.5; pl.visible = P > 0.5 && P < 0.86;
    fence.visible = !open; cones.visible = !open; earth.visible = !open; earth.material.color.set(open ? '#7e9a4a' : '#7a5a3a'); earth.scale.set(open ? W / 2 + 2 : W / 2 + 3.2, open ? D / 2 + 2.2 : D / 2 + 3.6, 1);
    done.visible = open; skirt.visible = !open; ribbon.visible = P > 0.95 && !open;
    for (const w of crew) w.visible = !open;
    driver.visible = dig.g.visible; craneOp.visible = cr.g.visible;
    paintSign(P, hoursLeft);
    place();
  }
  // where each builder stands at this stage
  function place() {
    const early = P < 0.26, mid = P < 0.66;
    boss.position.set(-2.0, 0, D / 2 + 3.0); boss.rotation.y = Math.PI * 0.85;
    if (early) { hammerer.position.set(-W / 2 - 0.6, 0, D / 2 + 0.4); hammerer.rotation.y = 0.8; hammer2.position.set(W / 2 - 1, 0, -D / 2 - 0.6); hammer2.rotation.y = -2.2; }
    else if (mid) { const h = 0.54 + WALL * seg(P, 0.26, 0.62); hammerer.position.set(-1.8, h > 1.6 ? 1.53 : 0.06, D / 2 + 0.75); hammerer.rotation.y = Math.PI; hammer2.position.set(W / 2 + 0.72, h > 1.6 ? 1.53 : 0.06, -0.8); hammer2.rotation.y = -Math.PI / 2; }
    else { hammerer.position.set(-1.6, 0.54 + WALL + 0.7 + 0.5, 0.6); hammerer.rotation.y = 0.3; hammer2.position.set(1.8, 0.54 + WALL + 0.7 + 0.5, -0.4); hammer2.rotation.y = 2.6; }
    waver.position.set(mid ? W / 2 + 0.75 : 0.8, mid ? 3.03 : 0.54 + WALL + 0.7 + 1.1, mid ? 1.4 : 0.2); waver.rotation.y = mid ? -0.4 : 0.2; waver.visible = P > 0.3 && P < 1;
    pusher.visible = P > 0.04 && P < 1;
  }

  function update(t, dt) {
    for (const w of crew) { const o = w.children[0]; if (!o) continue; const ph = w.userData.phase;
      if (w.userData.pose === 'hammer') { o.position.y = Math.abs(Math.sin(t * 5 + ph)) * 0.03; o.rotation.x = Math.sin(t * 10 + ph) * 0.04; }
      else o.position.y = Math.abs(Math.sin(t * 2 + ph)) * 0.02; }
    // the wheelbarrow beaver goes back and forth between the pallets and the walls
    const k = (Math.sin(t * 0.35) + 1) / 2, a = new THREE.Vector3(-W / 2 - 1.2, 0, 3.4), b = new THREE.Vector3(2.2, 0, D / 2 + 2.6);
    const pos = a.clone().lerp(b, k), dir = Math.cos(t * 0.35) >= 0 ? 1 : -1;
    pusher.position.copy(pos); pusher.rotation.y = Math.atan2(-(b.z - a.z) * dir, (b.x - a.x) * dir); pusher.children[0].position.y = Math.abs(Math.sin(t * 6)) * 0.035;
    wb.g.visible = pusher.visible; wb.g.position.copy(pos).add(new THREE.Vector3(0.3, 0, 0).applyAxisAngle(new THREE.Vector3(0, 1, 0), pusher.rotation.y)); wb.g.rotation.y = pusher.rotation.y;
    // the carrier walks along the front with a plank
    const k2 = (Math.sin(t * 0.28 + 1) + 1) / 2, c0 = new THREE.Vector3(W / 2 + 1.6, 0, 3.2), c1 = new THREE.Vector3(-0.5, 0, D / 2 + 1.9);
    carrier.position.copy(c0).lerp(c1, k2); carrier.rotation.y = Math.atan2(-(c1.z - c0.z) * (Math.cos(t * 0.28 + 1) >= 0 ? 1 : -1), (c1.x - c0.x) * (Math.cos(t * 0.28 + 1) >= 0 ? 1 : -1));
    carrier.visible = P > 0.3 && P < 1; carrier.children[0].position.y = Math.abs(Math.sin(t * 6)) * 0.03;
    // machines
    if (dig.g.visible) { dig.top.rotation.y = Math.sin(t * 0.5) * 0.7; dig.boom.rotation.z = 0.45 + Math.sin(t * 0.9) * 0.18; dig.stick.rotation.z = -1.6 + Math.sin(t * 0.9 + 1) * 0.3; dig.bucket.rotation.z = -0.6 + Math.sin(t * 0.9 + 2) * 0.4; }
    if (mix.g.visible) mix.drum.rotation.y += dt * 2.5;
    if (cr.g.visible) { cr.top.rotation.y = -0.6 + Math.sin(t * 0.12) * 0.5; cr.trolley.position.x = 5 + Math.sin(t * 0.2) * 1.5; cr.setDrop(4 + Math.sin(t * 0.3) * 2.5); cr.load.visible = P < 0.9; cr.hook.rotation.y = t * 0.2; }
  }
  setProgress(0); update(0, 0);
  return { group, setProgress, update, get progress() { return P; } };
}
