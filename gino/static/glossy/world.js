// Gino's glossy world: the shiny 3D kids-show look of his videos (dad's pick "A: Glossy 3D", 2026-12-16). An upright,
// chubby Gino with a big head, huge shiny eyes and arms that wave, his duck, and a bright toy-like version of his meadow:
// lollipop trees, round hills, his real things in their real spots, the real season, weather and time of day.
// Same building blocks as the plush look (plush/world.js) but smooth and glossy, like a nursery-rhyme cartoon.
// Used by glossy.html (the video camera page). Built from soft shapes, so the server can film it without a graphics card.
import * as THREE from 'three';
import { RoomEnvironment } from 'three/addons/environments/RoomEnvironment.js';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { DecalGeometry } from 'three/addons/geometries/DecalGeometry.js';

const C = c => new THREE.Color(c);
const lerp = (a, b, k) => a + (b - a) * k;
const clamp01 = v => Math.max(0, Math.min(1, v));
const smooth = (a, b, t) => THREE.MathUtils.smoothstep(t, a, b);
function rng(seed) { let s = seed >>> 0 || 1; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; }

// his meadow: 16 x 10 squares (row 0 at the back), each CELL wide, centred on the middle (as on /live)
export const CELL = 2, COLS = 16, ROWS = 10;
export const cell = (x, y) => new THREE.Vector3((x - (COLS - 1) / 2) * CELL, 0, (y - (ROWS - 1) / 2) * CELL);

// ------------------------------------------------------------------ the time of year
const SEASONS = {
  winter: { ground: '#e6f1fc', groundS: '#cfe3f6', hill: ['#d6e7f8', '#c6dcf3', '#e8f2fc'], leaf: ['#3f9a63', '#4aa86a', '#368a5a'], snow: true, flowers: false, path: '#cfd7e3' },
  spring: { ground: '#6ad656', groundS: '#90e26e', hill: ['#79c157', '#97d56c', '#b2e184'], leaf: ['#5cbf4e', '#7fd15a', '#4bb06a'], flowers: true, path: '#e0c9a2' },
  sakura: { ground: '#8fd068', groundS: '#a5db7c', hill: ['#80c35f', '#9ad470', '#b9e28a'], leaf: ['#ffb3cf', '#ff9cc1', '#ffc6dc'], blossom: true, flowers: true, path: '#e3cba6' },
  summer: { ground: '#62cf4c', groundS: '#86de62', hill: ['#79d86f', '#8fe07a', '#a6ea8a'], leaf: ['#4fae48', '#6cc254', '#3e9f5e'], flowers: true, path: '#e6cb98' },
  autumn: { ground: '#b9bf5a', groundS: '#cbc767', hill: ['#c9a85a', '#d7b862', '#b99b55'], leaf: ['#f39a35', '#e8692f', '#f2c14a'], flowers: false, leaves: true, path: '#dcbb90' },
};
const palFor = (season, look) => ({ ...(SEASONS[look === 'sakura' ? 'sakura' : season] || SEASONS.summer), xmas: look === 'christmas' });

// the sky, hour by hour: [hour, top, middle, bottom, how dark the world is (0..1)] (as in the 2D cartoon)
const SKY = [[0, '#0d1238', '#1d2a63', '#2f3d7a', 0.62], [4.8, '#0d1238', '#1d2a63', '#2f3d7a', 0.62],
  [6.2, '#5a6cc0', '#e9a7b6', '#ffd29a', 0.25], [8, '#4fb9ff', '#a8e2ff', '#e8f8ff', 0], [16.5, '#4fb9ff', '#a8e2ff', '#e8f8ff', 0],
  [18.4, '#5d63b8', '#f39a8a', '#ffc37a', 0.2], [20.2, '#141a4a', '#2a3577', '#47448a', 0.55], [24, '#0d1238', '#1d2a63', '#2f3d7a', 0.62]];
function skyAt(h, grey) {
  h = ((h % 24) + 24) % 24;
  let i = 0; while (i < SKY.length - 2 && SKY[i + 1][0] <= h) i++;
  const a = SKY[i], b = SKY[i + 1], k = clamp01((h - a[0]) / (b[0] - a[0] || 1));
  const c = [1, 2, 3].map(j => C(a[j]).lerp(C(b[j]), k));
  if (grey) for (const x of c) x.lerp(C('#9aa3b5'), 0.55 * grey);
  return { top: c[0], mid: c[1], bot: c[2], dark: lerp(a[4], b[4], k) };
}

export async function createGlossy(canvas, opts) {
  const { W, H } = opts;
  const P = palFor(opts.season, opts.look);
  const renderer = new THREE.WebGLRenderer({ canvas, antialias: true });
  renderer.setPixelRatio(1); renderer.setSize(W, H, false);
  renderer.shadowMap.enabled = true; renderer.shadowMap.type = THREE.PCFShadowMap;
  renderer.toneMapping = THREE.ACESFilmicToneMapping; renderer.toneMappingExposure = 0.95; renderer.outputColorSpace = THREE.SRGBColorSpace;
  const scene = new THREE.Scene();
  const pmrem = new THREE.PMREMGenerator(renderer);
  scene.environment = pmrem.fromScene(new RoomEnvironment(), 0.04).texture;
  scene.environmentIntensity = 0.45;
  const camera = new THREE.PerspectiveCamera(42, W / H, 0.1, 500);
  
  // materials, one per colour
  const mats = new Map();
  function mat(color, o = {}) {   // smooth and shiny, like a toy fresh out of the box
    const key = color + JSON.stringify(o);
    if (mats.has(key)) return mats.get(key);
    const m = new THREE.MeshPhysicalMaterial({ color: C(color), roughness: o.rough ?? 0.45, metalness: 0,
      sheen: o.sheen ?? 0.2, sheenRoughness: 0.5, sheenColor: C('#fff2dc'), vertexColors: !!o.vc,
      clearcoat: o.clear ?? 0.3, clearcoatRoughness: 0.3, transparent: !!o.opacity, opacity: o.opacity ?? 1 });
    if (o.glow) { m.emissive = C(o.glow); m.emissiveIntensity = 0; m.userData.glow = o.glowK ?? 1; glowMats.push(m); }
    mats.set(key, m); return m;
  }
  const glowMats = [];   // windows, lamps and fires: they light up at night
  const SPH = new THREE.SphereGeometry(1, 40, 28), SPH_LO = new THREE.SphereGeometry(1, 20, 14);
  function add(parent, geo, m, x = 0, y = 0, z = 0, cast = true) {
    const me = new THREE.Mesh(geo, m); me.position.set(x, y, z); me.castShadow = cast; me.receiveShadow = true; parent.add(me); return me;
  }
  const ball = (g, c, x, y, z, sx, sy = sx, sz = sx, o) => { const m = add(g, SPH, typeof c === 'string' ? mat(c, o) : c, x, y, z); m.scale.set(sx, sy, sz); return m; };
  const box = (g, c, x, y, z, w, h, d, r = 0.08) => add(g, new RoundedBoxGeometry(w, h, d, 3, Math.min(r, w / 2, h / 2, d / 2) * 0.999), typeof c === 'string' ? mat(c) : c, x, y, z);
  const cyl = (g, c, x, y, z, rt, rb, h, seg = 20) => add(g, new THREE.CylinderGeometry(rt, rb, h, seg), typeof c === 'string' ? mat(c) : c, x, y, z);
  const cone = (g, c, x, y, z, r, h, seg = 24) => add(g, new THREE.ConeGeometry(r, h, seg), typeof c === 'string' ? mat(c) : c, x, y, z);
  const caps = (g, c, x, y, z, r, len) => add(g, new THREE.CapsuleGeometry(r, len, 6, 14), typeof c === 'string' ? mat(c) : c, x, y, z);

  // ------------------------------------------------------------------ sky, sun, moon, stars, clouds
  const skyU = { top: { value: C('#5fb6f0') }, mid: { value: C('#a9dcf6') }, bot: { value: C('#fff1cf') } };
  scene.add(new THREE.Mesh(new THREE.SphereGeometry(300, 32, 16), new THREE.ShaderMaterial({ side: THREE.BackSide, depthWrite: false, fog: false, uniforms: skyU,
    vertexShader: 'varying vec3 vp; void main(){ vp = position; gl_Position = projectionMatrix*modelViewMatrix*vec4(position,1.); }',
    fragmentShader: 'uniform vec3 top; uniform vec3 mid; uniform vec3 bot; varying vec3 vp;\nvoid main(){ float k = clamp(normalize(vp).y*1.6+0.05,0.,1.);\nvec3 c = k < 0.35 ? mix(bot, mid, k/0.35) : mix(mid, top, (k-0.35)/0.65);\ngl_FragColor = vec4(c,1.);\n#include <colorspace_fragment>\n}' })));
  const sunBall = add(scene, SPH_LO, new THREE.MeshBasicMaterial({ color: C('#ffe36b'), fog: false }), 0, 0, 0, false); sunBall.scale.setScalar(9);
  const moonBall = add(scene, SPH_LO, new THREE.MeshBasicMaterial({ color: C('#f4f1ff'), fog: false }), 0, 0, 0, false); moonBall.scale.setScalar(6);
  const stars = (() => {
    const r = rng(11), pos = [];
    for (let i = 0; i < 500; i++) { const a = r() * 6.283, e = 0.12 + r() * 1.2; pos.push(Math.cos(a) * Math.cos(e) * 280, Math.sin(e) * 280, Math.sin(a) * Math.cos(e) * 280); }
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    const p = new THREE.Points(g, new THREE.PointsMaterial({ color: '#ffffff', size: 2.2, sizeAttenuation: false, transparent: true, opacity: 0, fog: false, depthWrite: false }));
    scene.add(p); return p;
  })();
  const clouds = [];
  for (const [x, y, z, s] of [[-40, 34, -90, 5], [18, 40, -110, 6.5], [60, 30, -80, 4.5], [-80, 28, -60, 4], [0, 46, -150, 8], [-20, 30, 120, 5], [70, 36, 60, 5]]) {
    const g = new THREE.Group(); g.position.set(x, y, z); scene.add(g); clouds.push(g);
    const m = mat('#ffffff', { glow: '#ffffff', glowK: 'cloud', bump: false });
    for (const [a, b, c, r] of [[0, 0, 0, 1], [1.1, -0.2, 0, 0.8], [-1.1, -0.25, 0, 0.75], [0.5, 0.45, 0, 0.7], [-0.5, 0.35, 0.2, 0.65]]) ball(g, m, a * s, b * s, c * s, r * s).castShadow = false;
  }

  // ------------------------------------------------------------------ lights
  const hemi = new THREE.HemisphereLight('#ffffff', C(P.ground), 0.7); scene.add(hemi);
  const sun = new THREE.DirectionalLight('#fff4e0', 2.1);
  sun.castShadow = true; sun.shadow.mapSize.set(2048, 2048); sun.shadow.radius = 7; sun.shadow.bias = -0.0006; sun.shadow.normalBias = 0.03;
  Object.assign(sun.shadow.camera, { left: -14, right: 14, top: 14, bottom: -14, near: 1, far: 90 });
  scene.add(sun, sun.target);
  const fill = new THREE.DirectionalLight('#cfe8ff', 0.45); fill.position.set(20, 12, 25); scene.add(fill);
  const lamps = [];   // a few warm lights for lamps, fires and windows at night (only the nearest ones light up)
  for (let i = 0; i < 3; i++) { const l = new THREE.PointLight('#ffc46b', 0, 9, 1.6); scene.add(l); lamps.push(l); }
  const glowSpots = [];

  // ------------------------------------------------------------------ the ground: a flat meadow rolling into soft hills
  {
    const g = new THREE.PlaneGeometry(400, 400, 220, 220); g.rotateX(-Math.PI / 2);
    const p = g.attributes.position, col = new Float32Array(p.count * 3), a = C(P.ground), b = C(P.groundS), c = new THREE.Color();
    for (let i = 0; i < p.count; i++) {
      const x = p.getX(i), z = p.getZ(i), r = Math.hypot(x / 1.35, z), k = Math.max(0, (r - 17) / 40);
      p.setY(i, k * k * 14 * (1 + 0.5 * Math.sin(x * 0.07) * Math.cos(z * 0.09)) - 0.02);
      const n = 0.5 + 0.5 * Math.sin(x * 0.21 + Math.cos(z * 0.17) * 2) * Math.cos(z * 0.19);
      c.copy(a).lerp(b, n); col.set([c.r, c.g, c.b], i * 3);
    }
    g.setAttribute('color', new THREE.BufferAttribute(col, 3)); g.computeVertexNormals();
    const m = mat('#ffffff', { vc: true, sheen: 0, rough: 0.9, clear: 0 });
    add(scene, g, m, 0, 0, 0, false);
  }
  // far hills
  for (const [x, z, r, i] of [[-60, -110, 45, 0], [20, -130, 60, 1], [90, -100, 42, 2], [-120, -70, 40, 1], [130, -60, 38, 0], [-20, -170, 70, 2], [-130, 40, 40, 0], [140, 60, 44, 2]]) {
    const me = ball(scene, P.hill[i], x, -r * 0.55, z, r, r * 0.7, r * 0.8); me.castShadow = false;
  }

  // ------------------------------------------------------------------ props: lollipop trees and the rest
  const leafOf = (r) => P.leaf[Math.floor(r() * P.leaf.length) % P.leaf.length];
  function snowCap(g, x, y, z, sx, sy = sx * 0.35, sz = sx) { if (P.snow) ball(g, '#ffffff', x, y, z, sx, sy, sz); }
  function lollipop(g, r, c) {
    caps(g, '#b07a4c', 0, 1.0, 0, 0.2, 1.4);
    const lm = c || leafOf(r);
    if (P.snow && !c) {   // winter: bare-ish with snow on top
      for (const [a, b, cc, rr] of [[0, 2.5, 0, 1.0], [0.6, 2.2, 0.2, 0.7], [-0.6, 2.25, 0.1, 0.72]]) ball(g, lm, a, b, cc, rr);
      ball(g, '#ffffff', 0, 3.15, 0, 0.9, 0.45, 0.9);
      return;
    }
    for (const [a, b, cc, rr] of [[0, 2.5, 0, 1.15], [0.72, 2.2, 0.2, 0.8], [-0.72, 2.25, 0.1, 0.85], [0.1, 3.2, -0.1, 0.75]]) ball(g, lm, a, b, cc, rr);
    if (P.blossom) for (let i = 0; i < 10; i++) ball(g, '#fff0f6', (r() - 0.5) * 2.2, 2.0 + r() * 1.6, (r() - 0.5) * 2 + 0.3, 0.14);
    else if (!P.leaves) for (const [a, b, cc] of [[0.85, 2.6, 0.65], [-0.55, 2.95, 0.85], [0.2, 2.05, 1.05]]) ball(g, '#ef5b6b', a, b, cc, 0.15, 0.15, 0.15);
  }
  const PROPS = {
    house(g, o) {
      box(g, o.color || '#f6b8a8', 0, 1.0, 0, 2.6, 2.0, 2.2, 0.35);
      const roof = cone(g, '#d9675a', 0, 2.75, 0, 2.1, 1.6, 4); roof.rotation.y = Math.PI / 4; roof.scale.set(1, 1, 0.95);
      snowCap(g, 0, 3.0, 0, 1.3, 0.55, 1.2);
      box(g, '#8f6bd9', 0, 0.62, 1.1, 0.8, 1.2, 0.2, 0.1);
      ball(g, '#ffd84a', 0.25, 0.65, 1.22, 0.06);
      const wm = mat('#ffe7a1', { glow: '#ffc65a', bump: false });
      box(g, wm, 0.85, 1.3, 1.1, 0.55, 0.55, 0.12, 0.08); box(g, wm, -0.85, 1.3, 1.1, 0.55, 0.55, 0.12, 0.08);
      caps(g, '#b77a5c', 0.8, 3.0, -0.3, 0.18, 0.5);
      glow(g, 0, 1.3, 1.5);
      if (P.xmas) { const bulbs = ['#ff5a5a', '#ffd23f', '#4fc3f7', '#7ee081'];
        for (let i = 0; i < 9; i++) { const b = ball(g, mat(bulbs[i % 4], { glow: bulbs[i % 4], bump: false }), -1.3 + i * 0.325, 2.05, 1.18, 0.07); b.userData.blink = i; blinkers.push(b); }
        add(g, new THREE.TorusGeometry(0.22, 0.07, 10, 24), mat('#2f8f4e'), 0, 1.0, 1.25); }
    },
    tent(g, o) { const t = cone(g, o.color || '#ef8a4c', 0, 0.9, 0, 1.2, 1.8, 3); t.rotation.y = Math.PI; box(g, '#7d4b31', 0, 0.45, 0.62, 0.5, 0.85, 0.05, 0.05); },
    pond(g, o, r) {
      const w = add(g, new THREE.CircleGeometry(1.35, 48).rotateX(-Math.PI / 2), new THREE.MeshPhysicalMaterial({ color: C('#5cc8ef'), roughness: 0.1, clearcoat: 1, metalness: 0 }), 0, 0.04, 0, false);
      w.scale.set(1, 1, 0.75); w.receiveShadow = true; g.userData.water = w;
      for (let k = 0; k < 18; k++) { const a = k / 18 * 6.283; ball(g, '#d8d2c8', Math.cos(a) * 1.42, 0.04, Math.sin(a) * 1.05, 0.2, 0.12, 0.17); }
      add(g, new THREE.CircleGeometry(0.28, 24, 0.4, 5.6).rotateX(-Math.PI / 2), mat('#4cbf55', { bump: false }), -0.45, 0.06, 0.2, false);
      add(g, new THREE.CircleGeometry(0.22, 24, 0.4, 5.6).rotateX(-Math.PI / 2), mat('#4cbf55', { bump: false }), 0.6, 0.06, -0.3, false);
      if (P.snow) w.material.color.set('#bfe6f5');
    },
    fountain(g) { cyl(g, '#cfd5de', 0, 0.2, 0, 1.0, 1.05, 0.4, 32); cyl(g, '#8fd0f2', 0, 0.41, 0, 0.88, 0.88, 0.02, 32); cyl(g, '#d9dee6', 0, 0.9, 0, 0.16, 0.2, 1.0); cyl(g, '#cfd5de', 0, 1.4, 0, 0.5, 0.35, 0.16, 24); ball(g, '#8fd0f2', 0, 1.6, 0, 0.18); },
    well(g) { cyl(g, '#b9b0a4', 0, 0.45, 0, 0.7, 0.7, 0.9, 24); caps(g, '#8a5a3c', -0.6, 1.4, 0, 0.07, 1.2); caps(g, '#8a5a3c', 0.6, 1.4, 0, 0.07, 1.2); const r = cone(g, '#d45a4c', 0, 2.25, 0, 1.0, 0.7, 4); r.rotation.y = Math.PI / 4; },
    garden(g) { box(g, '#8a5a3c', 0, 0.15, 0, 2.4, 0.3, 1.0, 0.1); for (let i = 0; i < 5; i++) P.snow ? ball(g, '#fff', -0.9 + i * 0.45, 0.32, 0, 0.2, 0.08, 0.2) : (ball(g, '#5fbf4a', -0.9 + i * 0.45, 0.45, 0.15, 0.13, 0.2, 0.13), ball(g, '#5fbf4a', -0.9 + i * 0.45, 0.45, -0.15, 0.13, 0.2, 0.13), ball(g, '#ff8a3d', -0.9 + i * 0.45, 0.32, 0, 0.09)); },
    pumpkins(g) { for (const [x, z, k] of [[-0.5, 0.1, 1], [0.35, -0.1, 1.3], [0.95, 0.3, 0.8]]) { ball(g, '#ff9a1f', x, 0.32 * k, z, 0.42 * k, 0.32 * k, 0.42 * k, { clear: 0.3 }); caps(g, '#3f8f3c', x, 0.7 * k, z, 0.04, 0.12); } },
    tree(g, o, r) { lollipop(g, r, o.color); },
    pine(g) { caps(g, '#8a5a3c', 0, 0.35, 0, 0.18, 0.5); for (let i = 0; i < 3; i++) { cone(g, i % 2 ? '#3f9a5c' : '#368a5a', 0, 1.0 + i * 0.75, 0, 1.15 - i * 0.28, 1.3, 20); if (P.snow) cone(g, '#ffffff', 0, 1.35 + i * 0.75, 0, 0.6 - i * 0.12, 0.6, 20); }
      if (P.xmas) { ball(g, mat('#ffd23f', { glow: '#ffd23f', bump: false }), 0, 3.35, 0, 0.18); const bl = ['#ff5a5a', '#4fc3f7', '#ffd23f']; for (let i = 0; i < 10; i++) { const a = i * 2.4, h = 0.9 + (i % 5) * 0.45, rr = 1.0 - (i % 5) * 0.18; const b = ball(g, mat(bl[i % 3], { glow: bl[i % 3], bump: false }), Math.cos(a) * rr, h, Math.sin(a) * rr, 0.08); b.userData.blink = i; blinkers.push(b); } } },
    bush(g, o, r) { const c = o.color || leafOf(r); ball(g, c, 0, 0.55, 0, 0.75); ball(g, c, 0.6, 0.4, 0.1, 0.55); ball(g, c, -0.6, 0.42, 0, 0.58); snowCap(g, 0, 1.15, 0, 0.6); },
    flowers(g, o, r) { for (let i = 0; i < 7; i++) { const x = (r() - 0.5) * 1.6, z = (r() - 0.5) * 1.0, h = 0.35 + r() * 0.3, c = o.color || ['#ff6b8b', '#ffd23f', '#b48cff', '#ff9a4a'][i % 4];
      cyl(g, '#3fa34a', x, h / 2, z, 0.03, 0.03, h, 6); for (let k = 0; k < 5; k++) ball(g, c, x + Math.cos(k * 1.2566) * 0.1, h + 0.02, z + Math.sin(k * 1.2566) * 0.1, 0.08, 0.04, 0.08); ball(g, '#fff3a0', x, h + 0.04, z, 0.06, 0.045, 0.06); } },
    mushroom(g, o) { caps(g, '#fff3e0', 0, 0.3, 0, 0.16, 0.3); const c = ball(g, o.color || '#e3343f', 0, 0.62, 0, 0.45, 0.3, 0.45); for (const [a, b] of [[0.2, 0.1], [-0.15, 0.25], [0.05, -0.28]]) ball(g, '#ffffff', a, 0.86, b, 0.07, 0.04, 0.07); },
    rock(g) { ball(g, '#aab0bb', 0, 0.35, 0, 0.75, 0.48, 0.6); ball(g, '#b9bec8', 0.5, 0.22, 0.2, 0.4, 0.3, 0.35); snowCap(g, 0, 0.78, 0, 0.5, 0.15, 0.4); },
    bed(g, o) { box(g, '#8a5a3c', 0, 0.2, 0, 2.0, 0.3, 1.2, 0.1); box(g, o.color || '#9ad0f5', 0, 0.42, 0.05, 1.9, 0.18, 1.1, 0.09); box(g, '#ffffff', -0.65, 0.55, 0, 0.5, 0.18, 0.8, 0.09); },
    hammock(g, o) { caps(g, '#8a5a3c', -1.1, 0.75, 0, 0.08, 1.4); caps(g, '#8a5a3c', 1.1, 0.75, 0, 0.08, 1.4); const h = ball(g, o.color || '#e8414a', 0, 0.85, 0, 1.0, 0.18, 0.4); h.scale.y = 0.16; },
    swing(g, o) { for (const x of [-0.95, 0.95]) { const l = caps(g, '#8a5a3c', x, 1.0, 0, 0.08, 1.9); } const top = caps(g, '#8a5a3c', 0, 2.0, 0, 0.08, 1.9); top.rotation.z = Math.PI / 2; for (const x of [-0.4, 0.4]) cyl(g, '#d8c7a0', x, 1.3, 0, 0.015, 0.015, 1.4, 6); box(g, o.color || '#c99a6b', 0, 0.6, 0, 1.0, 0.1, 0.45, 0.05); },
    bench(g, o) { const c = o.color || '#c99a6b'; box(g, c, 0, 0.5, 0, 1.9, 0.12, 0.55, 0.06); box(g, c, 0, 0.9, -0.25, 1.9, 0.35, 0.1, 0.05); for (const x of [-0.8, 0.8]) box(g, '#8a5a3c', x, 0.25, 0, 0.12, 0.5, 0.45, 0.04); snowCap(g, 0, 0.6, 0, 0.9, 0.06, 0.25); },
    table(g) { box(g, '#c99a6b', 0, 0.75, 0, 1.6, 0.12, 1.0, 0.05); for (const [x, z] of [[-0.65, -0.35], [0.65, -0.35], [-0.65, 0.35], [0.65, 0.35]]) box(g, '#8a5a3c', x, 0.37, z, 0.1, 0.72, 0.1, 0.04); },
    picnic(g) { box(g, '#f6f6f6', 0, 0.02, 0, 2.0, 0.04, 1.4, 0.02); for (let i = -2; i <= 2; i++) box(g, '#e3343f', i * 0.4, 0.045, 0, 0.12, 0.01, 1.4, 0.005); ball(g, '#c47a3c', -0.3, 0.15, 0.1, 0.32, 0.14, 0.22); ball(g, '#e3343f', 0.4, 0.15, -0.1, 0.14); },
    bookshelf(g, o) { box(g, o.color || '#a5683f', 0, 1.0, 0, 1.4, 2.0, 0.5, 0.06); const cs = ['#e8414a', '#4fc3f7', '#ffd23f', '#7ee081', '#b48cff', '#ff9a4a']; for (let i = 0; i < 3; i++) for (let j = 0; j < 6; j++) box(g, cs[(i + j) % 6], -0.5 + j * 0.2, 0.45 + i * 0.6, 0.2, 0.14, 0.42, 0.12, 0.03); },
    easel(g) { for (const a of [-0.25, 0.25]) { const l = caps(g, '#b77a4c', a * 1.6, 0.9, 0, 0.04, 1.7); l.rotation.z = -a * 0.5; } box(g, '#fffaf0', 0, 1.25, 0.08, 1.1, 0.85, 0.05, 0.02); ball(g, '#e8414a', -0.2, 1.3, 0.12, 0.14, 0.14, 0.02); ball(g, '#ffd23f', 0.22, 1.45, 0.12, 0.11, 0.11, 0.02); ball(g, '#4fc3f7', 0.1, 1.05, 0.12, 0.2, 0.08, 0.02); },
    gallery(g) { box(g, '#f3eadb', 0, 1.0, 0, 3.0, 2.0, 2.0, 0.2); const r = cone(g, '#9a6b4a', 0, 2.5, 0, 2.2, 1.0, 4); r.rotation.y = Math.PI / 4; r.scale.z = 0.7; for (const [x, c] of [[-0.9, '#9ad0f5'], [0, '#ffd8a0'], [0.9, '#c7a4ff']]) box(g, c, x, 1.25, 1.02, 0.6, 0.5, 0.05, 0.03); box(g, '#7d4b31', 0, 0.45, 1.02, 0.6, 0.9, 0.05, 0.05); snowCap(g, 0, 2.6, 0, 1.6, 0.4, 1.1); },
    statue(g) { box(g, '#c9c9d1', 0, 0.3, 0, 0.9, 0.6, 0.9, 0.08); ball(g, '#d9d9e1', 0, 0.95, 0, 0.38, 0.45, 0.35); ball(g, '#d9d9e1', 0.2, 1.45, 0, 0.27); },
    sign(g) { caps(g, '#8a5a3c', 0, 0.6, 0, 0.07, 1.0); box(g, '#d7a46c', 0, 1.3, 0.05, 1.1, 0.55, 0.1, 0.06); },
    capsule(g) { box(g, '#9aa7b8', 0, 0.45, 0, 0.9, 0.9, 0.9, 0.25); box(g, '#ffd23f', 0, 0.6, 0, 0.92, 0.14, 0.92, 0.05); },
    mailbox(g) { caps(g, '#8a5a3c', 0, 0.5, 0, 0.06, 0.8); box(g, '#3e8ed0', 0, 1.1, 0, 0.45, 0.4, 0.7, 0.18); box(g, '#e3343f', 0.26, 1.25, 0.15, 0.04, 0.3, 0.08, 0.02); },
    flag(g, o) { caps(g, '#cccccc', 0, 1.1, 0, 0.05, 2.0); const f = box(g, o.color || '#e8414a', 0.42, 1.85, 0, 0.8, 0.5, 0.05, 0.02); f.userData.wave = true; wavers.push(f); },
    fence(g) { for (let i = 0; i < 4; i++) box(g, '#c99a6b', -1.05 + i * 0.7, 0.4, 0, 0.18, 0.8, 0.12, 0.06); box(g, '#c99a6b', 0, 0.5, 0.07, 2.3, 0.14, 0.06, 0.03); snowCap(g, 0, 0.82, 0, 1.0, 0.05, 0.1); },
    arch(g, o, r) { add(g, new THREE.TorusGeometry(1.0, 0.16, 12, 36, Math.PI), mat('#8a5a3c'), 0, 0.9, 0); caps(g, '#8a5a3c', -1.0, 0.45, 0, 0.16, 0.6); caps(g, '#8a5a3c', 1.0, 0.45, 0, 0.16, 0.6); ball(g, leafOf(r), -0.8, 1.6, 0.1, 0.3); ball(g, leafOf(r), 0.6, 1.85, 0.1, 0.32); },
    lamp(g) { caps(g, '#4a4a5a', 0, 1.0, 0, 0.06, 1.9); ball(g, mat('#fff0b8', { glow: '#ffd36b', glowK: 1.6, bump: false }), 0, 2.15, 0, 0.22, 0.28, 0.22); cone(g, '#4a4a5a', 0, 2.5, 0, 0.3, 0.22, 16); glow(g, 0, 2.1, 0); },
    campfire(g) { for (const a of [0.5, -0.5, 1.6]) { const l = caps(g, '#8a5a3c', 0, 0.12, 0, 0.09, 0.9); l.rotation.set(Math.PI / 2, a, 0); }
      // little flames: soft teardrops (a ball with a cone on top)
      for (const [x, z, k, c] of [[0, 0, 1, '#ff8a2a'], [0.12, 0.1, 0.7, '#ffb12a'], [-0.1, 0.08, 0.55, '#ffd23f']]) {
        const fl = new THREE.Group(); fl.position.set(x, 0.18, z); g.add(fl); const m = mat(c, { glow: c, glowK: -1.3, bump: false });
        ball(fl, m, 0, 0.12 * k, 0, 0.16 * k).castShadow = false; const tip = cone(fl, m, 0, 0.32 * k, 0, 0.155 * k, 0.4 * k, 16); tip.castShadow = false;
        flames.push(fl);
      }
      glow(g, 0, 0.6, 0, true); },
    windmill(g, o) { cyl(g, o.color || '#f2e3c8', 0, 1.4, 0, 0.45, 0.75, 2.8, 20); cone(g, '#d45a4c', 0, 3.1, 0, 0.62, 0.7, 20); const hub = new THREE.Group(); hub.position.set(0, 2.6, 0.6); g.add(hub);
      for (let i = 0; i < 4; i++) { const b = box(hub, '#ffffff', 0, 0.75, 0, 0.3, 1.4, 0.05, 0.05); const p = new THREE.Group(); p.rotation.z = i * Math.PI / 2; hub.remove(b); p.add(b); hub.add(p); }
      ball(hub, '#8a5a3c', 0, 0, 0.05, 0.12); spinners.push(hub); },
    boat(g, o) { const h = ball(g, o.color || '#c47a3c', 0, 0.28, 0, 1.0, 0.3, 0.45); caps(g, '#8a5a3c', 0, 1.1, 0, 0.04, 1.3); const s = cone(g, '#ffffff', 0.3, 1.2, 0, 0.45, 1.2, 3); s.scale.z = 0.08; },
    snowman(g) { ball(g, '#ffffff', 0, 0.5, 0, 0.55); ball(g, '#ffffff', 0, 1.25, 0, 0.38); for (const s of [-1, 1]) ball(g, '#222', 0.13 * s, 1.35, 0.32, 0.05); const n = cone(g, '#ff9a1f', 0, 1.27, 0.48, 0.06, 0.3, 12); n.rotation.x = Math.PI / 2; cyl(g, '#2a2a3a', 0, 1.62, 0, 0.3, 0.3, 0.05, 20); cyl(g, '#2a2a3a', 0, 1.82, 0, 0.2, 0.2, 0.38, 20); },
    telescope(g) { for (const a of [0, 2.1, 4.2]) { const l = caps(g, '#4a4a5a', Math.cos(a) * 0.25, 0.5, Math.sin(a) * 0.25, 0.03, 0.9); l.rotation.set(Math.sin(a) * 0.3, 0, -Math.cos(a) * 0.3); } const t = cyl(g, '#3e8ed0', 0.2, 1.15, 0, 0.13, 0.16, 1.2, 20); t.rotation.z = -1.0; },
    piano(g, o) { box(g, o.color || '#2a2a3a', 0, 0.75, 0, 1.9, 1.3, 0.8, 0.1); box(g, '#ffffff', 0, 0.85, 0.45, 1.7, 0.08, 0.3, 0.02); for (let i = 0; i < 9; i++) box(g, '#111', -0.75 + i * 0.19, 0.9, 0.42, 0.07, 0.05, 0.18, 0.01); },
    beehive(g) { caps(g, '#8a5a3c', 0, 0.6, 0, 0.06, 1.0); for (let i = 0; i < 3; i++) ball(g, '#ffc23f', 0, 1.25 + i * 0.22, 0, 0.42 - i * 0.1, 0.16, 0.42 - i * 0.1); ball(g, '#5a3a20', 0, 1.25, 0.36, 0.08); },
    mound(g, o, r) { if (P.snow) { ball(g, '#ffffff', 0, 0.1, 0, 1.0, 0.5, 0.8); return; } const c = leafOf(r); ball(g, c, -0.4, 0.3, 0, 0.5); ball(g, c, 0.3, 0.35, 0, 0.56); ball(g, c, -0.05, 0.62, 0, 0.45); },
    path(g, o, r) { for (let i = 0; i < 6; i++) { const m = ball(g, P.path, -0.9 + i * 0.36 + r() * 0.1, 0.0, (r() - 0.5) * 0.9, 0.24, 0.04, 0.24); m.castShadow = false; } },
    // his birthday (or 100th day): a party table with a cake and candles, presents, balloons, a banner and confetti
    partyset(g) {
      const pt = opts.party || { kind: 'birthday', years: 1 };
      cyl(g, '#ffffff', 0, 0.74, 0, 0.95, 0.95, 0.08, 40); cyl(g, '#ff9ec4', 0, 0.66, 0, 0.97, 0.97, 0.14, 40);   // cloth
      for (let i = 0; i < 12; i++) { const a = i / 12 * 6.283; ball(g, i % 2 ? '#ffd23f' : '#ff6b8b', Math.cos(a) * 0.97, 0.58, Math.sin(a) * 0.97, 0.06); }
      caps(g, '#c99a6b', 0, 0.35, 0, 0.09, 0.5); cyl(g, '#c99a6b', 0, 0.04, 0, 0.45, 0.5, 0.08, 24);
      // the cake: two soft tiers with drips of icing and sprinkles
      cyl(g, '#ffe3ef', 0, 0.96, 0, 0.5, 0.5, 0.36, 36); cyl(g, '#fff6e8', 0, 1.29, 0, 0.36, 0.36, 0.3, 36);
      for (let i = 0; i < 14; i++) { const a = i / 14 * 6.283; ball(g, '#ff8fb8', Math.cos(a) * 0.5, 1.1, Math.sin(a) * 0.5, 0.075, 0.11, 0.075); }
      for (let i = 0; i < 10; i++) { const a = i / 10 * 6.283; ball(g, '#ff8fb8', Math.cos(a) * 0.36, 1.4, Math.sin(a) * 0.36, 0.06, 0.09, 0.06); }
      const spr = ['#4fc3f7', '#ffd23f', '#7ee081', '#b48cff', '#ff6b8b'];
      for (let i = 0; i < 18; i++) { const a = i * 2.39, k = 0.12 + (i % 4) * 0.06; ball(g, spr[i % 5], Math.cos(a) * k, 1.45, Math.sin(a) * k, 0.025, 0.015, 0.025); }
      // candles: one for each year he's lived (a big one on his 100th day)
      const n = pt.kind === 'birthday' ? Math.max(1, Math.min(9, +pt.years || 1)) : 1, cc = ['#4fc3f7', '#ffd23f', '#7ee081', '#b48cff'];
      for (let i = 0; i < n; i++) {
        const a = i / n * 6.283 + 0.4, k = n === 1 ? 0 : 0.2, x = Math.cos(a) * k, z = Math.sin(a) * k, h = n === 1 ? 0.34 : 0.24;
        cyl(g, cc[i % 4], x, 1.44 + h / 2, z, 0.035, 0.035, h, 10);
        const fl = new THREE.Group(); fl.position.set(x, 1.47 + h, z); g.add(fl);
        const fm = mat('#ffb12a', { glow: '#ffb12a', glowK: -1.6, bump: false });
        ball(fl, fm, 0, 0.03, 0, 0.045).castShadow = false; cone(fl, fm, 0, 0.09, 0, 0.044, 0.11, 10).castShadow = false;
        flames.push(fl);
      }
      glow(g, 0, 1.8, 0, true);
      // presents on the grass
      for (const [x, z, w, h, c, rb] of [[1.35, 0.55, 0.55, 0.45, '#4fc3f7', '#ffd23f'], [1.05, 1.15, 0.42, 0.36, '#ff6b8b', '#ffffff'], [-1.3, 0.8, 0.5, 0.55, '#7ee081', '#ff6b8b']]) {
        const b = new THREE.Group(); b.position.set(x, 0, z); b.rotation.y = x * 0.6; g.add(b);
        box(b, c, 0, h / 2, 0, w, h, w, 0.04); box(b, rb, 0, h / 2 + 0.003, 0, w + 0.02, h + 0.01, 0.08, 0.02); box(b, rb, 0, h / 2 + 0.003, 0, 0.08, h + 0.01, w + 0.02, 0.02);
        for (const s of [-1, 1]) { const l = ball(b, rb, s * 0.08, h + 0.06, 0, 0.09, 0.06, 0.05); l.rotation.z = s * 0.5; }
      }
      // balloons tied to the table, bobbing in the breeze
      const bc = ['#ff4f7b', '#4fc3f7', '#ffd23f', '#b48cff', '#7ee081'];
      [[-0.85, -0.45, 2.7], [-0.6, -0.75, 3.15], [0.75, -0.6, 2.95], [0.95, -0.2, 2.55], [-0.1, -0.85, 3.4]].forEach(([x, z, h], i) => {
        const b = new THREE.Group(); b.position.set(x * 0.9, 0.75, z * 0.9); g.add(b);
        const str = cyl(b, '#ffffff', 0, (h - 0.75) / 2, 0, 0.008, 0.008, h - 0.75, 4); str.castShadow = false;
        const bl = ball(b, mat(bc[i], { clear: 1, rough: 0.15, bump: false }), 0, h - 0.75 + 0.3, 0, 0.3, 0.37, 0.3);
        cone(bl, bc[i], 0, -1.0, 0, 0.12, 0.14, 10).rotation.x = Math.PI;
        b.userData.bob = i; bobbers.push(b);
      });
      // a banner on two poles behind the table, with bunting
      const big = pt.kind === 'birthday', cv = document.createElement('canvas'); cv.width = 1024; cv.height = 192;
      const c2 = cv.getContext('2d'); c2.fillStyle = '#fff6e8'; c2.fillRect(0, 0, 1024, 192);
      c2.font = `700 ${big ? 92 : 80}px Fredoka, Arial Rounded MT Bold, sans-serif`; c2.textAlign = 'center'; c2.textBaseline = 'middle';
      c2.lineWidth = 14; c2.strokeStyle = '#ffffff'; c2.lineJoin = 'round';
      const words = big ? 'HAPPY BIRTHDAY GINO!' : 'HAPPY 100th DAY GINO!';
      const grd = c2.createLinearGradient(80, 0, 944, 0); ['#ff4f7b', '#ff9a1f', '#ffc61f', '#3fbf6a', '#3e9fe0', '#9b6bff'].forEach((cl, k) => grd.addColorStop(k / 5, cl));
      c2.strokeText(words, 512, 100, 960); c2.fillStyle = grd; c2.fillText(words, 512, 100, 960);
      const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace; tex.anisotropy = 4;
      const bn = add(g, new THREE.PlaneGeometry(3.4, 0.64), new THREE.MeshStandardMaterial({ map: tex, roughness: 0.8, side: THREE.DoubleSide }), 0, 2.55, -1.35);
      bn.castShadow = false;
      for (const x of [-1.8, 1.8]) { caps(g, '#c99a6b', x, 1.45, -1.35, 0.06, 2.5); ball(g, '#ffd23f', x, 2.82, -1.35, 0.1); }
      for (let i = 0; i < 11; i++) {
        const x = -1.7 + i * 0.34, y = 2.12 - 0.12 * Math.sin((i + 0.5) / 11 * Math.PI);
        const f = cone(g, bc[i % 5], x, y, -1.33, 0.13, 0.24, 3); f.rotation.set(0, 0, Math.PI); f.scale.z = 0.25;
      }
      // confetti on the grass
      const r2 = rng(77);
      for (let i = 0; i < 40; i++) { const a = r2() * 6.283, k = 1.0 + r2() * 1.5;
        const p = box(g, spr[i % 5], Math.cos(a) * k, 0.012, Math.sin(a) * k, 0.1, 0.012, 0.06, 0.004); p.rotation.y = r2() * 3; p.castShadow = false; }
    },
    bridge(g) { for (let i = -3; i <= 3; i++) { const x = i * 0.3, p = box(g, '#b77a4c', x, 0.12 + 0.3 * Math.cos(x / 1.1), 0, 0.26, 0.08, 1.0, 0.03); p.rotation.z = -Math.sin(x / 1.1) * 0.3; }
      for (const z of [-0.5, 0.5]) { const rail = add(g, new THREE.TorusGeometry(1.05, 0.04, 6, 24, Math.PI * 0.8), mat('#8a5a3c'), 0, -0.25, z); rail.rotation.z = Math.PI * 0.1; } },
  };
  const KEYWORDS = [[/fountain/, 'fountain'], [/\bwell\b/, 'well'], [/pond|pool|lake|water|spring|bath|puddle|onsen/, 'pond'],
    [/pumpkin/, 'pumpkins'], [/garden|vegetable|veggie|crop|farm/, 'garden'], [/hammock/, 'hammock'], [/swing/, 'swing'],
    [/fire\b|bonfire/, 'campfire'], [/house|home|burrow|cottage|hut|cabin/, 'house'], [/tent/, 'tent'], [/pine|christmas tree/, 'pine'],
    [/tree|oak|willow/, 'tree'], [/bush|hedge|shrub/, 'bush'], [/flower|tulip|rose|daisy/, 'flowers'], [/mushroom/, 'mushroom'],
    [/rock|stone|boulder/, 'rock'], [/bed\b/, 'bed'], [/bench|seat/, 'bench'], [/table/, 'table'], [/picnic/, 'picnic'],
    [/book|shelf|library/, 'bookshelf'], [/easel|canvas/, 'easel'], [/gallery|museum/, 'gallery'], [/statue/, 'statue'],
    [/sign/, 'sign'], [/capsule/, 'capsule'], [/mail/, 'mailbox'], [/flag/, 'flag'], [/fence/, 'fence'], [/arch/, 'arch'],
    [/lamp|lantern|light/, 'lamp'], [/windmill/, 'windmill'], [/boat|raft/, 'boat'], [/snowman|snow /, 'snowman'],
    [/telescope|scope/, 'telescope'], [/piano/, 'piano'], [/hive|bee/, 'beehive'], [/path/, 'path'], [/bridge/, 'bridge']];
  function kindOf(it) {
    if (it.kind && PROPS[it.kind]) return it.kind;
    const n = (it.name || '').toLowerCase();
    for (const [re, k] of KEYWORDS) if (re.test(n)) return k;
    return null;
  }
  const spinners = [], flames = [], blinkers = [], wavers = [], bobbers = [];
  function glow(g, x, y, z, fire) { glowSpots.push({ g, at: new THREE.Vector3(x, y, z), fire }); }
  // something he invented that isn't one of the kinds above: its emoji on a round wooden sign
  const emojiMats = new Map();
  function emojiSign(g, emoji) {
    caps(g, '#8a5a3c', 0, 0.6, 0, 0.07, 1.0);
    const disc = cyl(g, '#f7e7c6', 0, 1.45, 0, 0.5, 0.5, 0.12, 32); disc.rotation.x = Math.PI / 2;
    if (!emojiMats.has(emoji)) {
      const cv = document.createElement('canvas'); cv.width = cv.height = 256; const c2 = cv.getContext('2d');
      c2.font = '180px "Noto Color Emoji", "Apple Color Emoji", "Segoe UI Emoji", sans-serif'; c2.textAlign = 'center'; c2.textBaseline = 'middle';
      c2.fillText(emoji, 128, 140);
      const t = new THREE.CanvasTexture(cv); t.colorSpace = THREE.SRGBColorSpace;
      emojiMats.set(emoji, new THREE.MeshStandardMaterial({ map: t, transparent: true, roughness: 0.8 }));
    }
    add(g, new THREE.PlaneGeometry(0.8, 0.8), emojiMats.get(emoji), 0, 1.45, 0.065, false);
    add(g, new THREE.PlaneGeometry(0.8, 0.8), emojiMats.get(emoji), 0, 1.45, -0.065, false).rotation.y = Math.PI;   // and on the back
  }
  const FLAT = new Set(['path', 'bridge', 'pond', 'garden', 'picnic']);
  const TALL = { house: 1.15, gallery: 1.1, tree: 1.0, pine: 1.0, partyset: 1.0 };
  const itemsGroup = new THREE.Group(); scene.add(itemsGroup);
  function build(it) {
    const kind = kindOf(it), r = rng((it.id || 1) * 7 + 3), g = new THREE.Group();
    const color = /^#[0-9a-f]{6}$/i.test(it.color || '') ? it.color : null;
    if (kind) PROPS[kind](g, { color, name: it.name }, r); else emojiSign(g, it.emoji || '📦');
    const s = Math.max(0.4, Math.min(2.5, +it.size || 1)) * (TALL[kind] || 0.85);
    g.userData = { kind, id: it.id, size: s, base: s, flat: FLAT.has(kind) };
    g.scale.setScalar(s);
    if (kind !== 'house' && kind !== 'gallery' && kind !== 'partyset') g.rotation.y = (r() - 0.5) * 0.7;
    return g;
  }

  // the scenery around his meadow (not his own things): lollipop trees, bushes and flowers
  {
    const r = rng(21);
    for (let i = 0; i < 26; i++) {
      const a = (i / 26) * Math.PI * 2 + r() * 0.2, d = 24 + r() * 14, x = Math.cos(a) * d * 1.3, z = Math.sin(a) * d * 0.9 - 6;
      if (z > 4 && Math.abs(x) < 34) continue;   // keep the front open for the camera
      const g = new THREE.Group(); g.position.set(x, 0, z); g.scale.setScalar(1.2 + r() * 0.8); scene.add(g);
      if (i % 4 === 3) PROPS.bush(g, {}, r); else if (P.snow && i % 3 === 0) PROPS.pine(g, {}, r); else lollipop(g, r);
    }
    if (P.flowers) {   // flowers dotted over the meadow, as one quick batch
      const n = 160, stem = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.025, 0.03, 0.38, 5), mat('#3fa34a', { bump: false }), n);
      const head = new THREE.InstancedMesh(SPH_LO, mat('#ffffff', { bump: false }), n);
      const dm = new THREE.Object3D(), cs = ['#ff6b8b', '#ffd23f', '#b48cff', '#ff9a4a', '#69c7ff', '#ffffff'];
      for (let i = 0; i < n; i++) {
        const x = (r() - 0.5) * 44, z = (r() - 0.5) * 30;
        dm.position.set(x, 0.19, z); dm.scale.setScalar(1); dm.rotation.set(0, 0, (r() - 0.5) * 0.2); dm.updateMatrix(); stem.setMatrixAt(i, dm.matrix);
        dm.position.set(x, 0.4, z); dm.scale.set(0.11, 0.06, 0.11); dm.updateMatrix(); head.setMatrixAt(i, dm.matrix); head.setColorAt(i, C(cs[i % cs.length]));
      }
      scene.add(stem, head);
    }
    if (P.leaves) {   // autumn: fallen leaves on the ground
      const n = 220, lv = new THREE.InstancedMesh(new THREE.CircleGeometry(0.12, 6).rotateX(-Math.PI / 2), mat('#ffffff', { bump: false, sheen: 0 }), n), dm = new THREE.Object3D();
      for (let i = 0; i < n; i++) { dm.position.set((r() - 0.5) * 44, 0.02 + r() * 0.01, (r() - 0.5) * 30); dm.rotation.set(0, r() * 6, 0); dm.scale.set(1, 1, 0.6); dm.updateMatrix(); lv.setMatrixAt(i, dm.matrix); lv.setColorAt(i, C(P.leaf[i % 3])); }
      lv.receiveShadow = true; scene.add(lv);
    }
  }

  // ------------------------------------------------------------------ weather: rain, snow, fog
  const rain = (() => {
    const n = 900, m = new THREE.InstancedMesh(new THREE.CylinderGeometry(0.005, 0.005, 0.3, 3), new THREE.MeshBasicMaterial({ color: '#cfe3ff', transparent: true, opacity: 0.55 }), n);
    m.userData.seed = Array.from({ length: n }, (_, i) => { const r = rng(i + 5); const a = r() * 6.283, d = 2.5 + r() * 8; return [Math.cos(a) * d, r(), Math.sin(a) * d]; });   // never right in front of the lens
    m.visible = false; m.frustumCulled = false; scene.add(m); return m;
  })();
  const snow = (() => {
    const n = 1500, pos = new Float32Array(n * 3), r = rng(9);
    for (let i = 0; i < n; i++) pos.set([r() * 2 - 1, r(), r() * 2 - 1], i * 3);
    const g = new THREE.BufferGeometry(); g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
    const p = new THREE.Points(g, new THREE.PointsMaterial({ color: '#ffffff', size: 0.09, transparent: true, opacity: 0.95 }));
    p.userData.base = pos.slice(); p.visible = false; p.frustumCulled = false; scene.add(p); return p;
  })();
  let weather = '';

  // ------------------------------------------------------------------ Gino
  // an upright kids-show capybara (models/gino-glossy/sdf_glossy.py): root (where he stands, yaw 0 = facing +x, as on
  // /live) > turn (the model faces +z: turned to +x, and scaled down) > body (squash, lean) > neck (head), arms, legs
  const GS = 0.52;
  const gino = { root: new THREE.Group(), turn: new THREE.Group(), body: new THREE.Group(), neck: new THREE.Group(), arms: [], legs: [], eyes: [], brows: [] };
  scene.add(gino.root); gino.root.add(gino.turn); gino.turn.rotation.y = Math.PI / 2; gino.turn.scale.setScalar(GS); gino.turn.add(gino.body);
  const NECK_Y = 1.25;
  const FUR = { fur: '#d48a44', light: '#ffe2b8', pink: '#ff9cb5', nose: '#5a3424', blush: 'rgba(255,110,150,', iris: ['#7a4a22', '#3b2010'] };
  {
    const meta = await (await fetch('/static/glossy/gino.json')).json(), buf = await (await fetch('/static/glossy/gino.bin')).arrayBuffer();
    const fur = C(FUR.fur), light = C(FUR.light), pink = C(FUR.pink), dark = C(FUR.fur).lerp(C('#000000'), 0.12);
    const geo = (e, tone) => {
      const q = new Int16Array(buf, e.pos[0], e.pos[1]), pos = new Float32Array(q.length);
      for (let i = 0; i < q.length; i++) pos[i] = q[i] * meta.scale;
      const g = new THREE.BufferGeometry();
      g.setAttribute('position', new THREE.BufferAttribute(pos, 3));
      g.setIndex(new THREE.BufferAttribute(new Uint32Array(buf, e.idx[0], e.idx[1]), 1));
      g.setAttribute('normal', new THREE.BufferAttribute(new Int8Array(buf, e.nrm[0], e.nrm[1]), 3, true));
      const n = pos.length / 3, col = new Float32Array(n * 3), m = e.mask ? new Uint8Array(buf, e.mask[0], e.mask[1]) : null, c = new THREE.Color();
      for (let i = 0; i < n; i++) {   // his fur colours: a pale tummy and muzzle, pink inside his ears
        c.copy(tone || fur);
        if (m) { c.lerp(light, m[i * e.mw] / 255); if (e.mw > 1) c.lerp(pink, m[i * e.mw + 1] / 255); }
        col.set([c.r, c.g, c.b], i * 3);
      }
      g.setAttribute('color', new THREE.BufferAttribute(col, 3));
      return g;
    };
    const skin = mat('#ffffff', { vc: true, rough: 0.42, clear: 0.35, sheen: 0.25 });
    add(gino.body, geo(meta.body), skin);
    gino.neck.position.y = NECK_Y; gino.body.add(gino.neck);
    const head = add(gino.neck, geo(meta.head), skin, 0, -NECK_Y, 0);
    add(gino.neck, geo(meta.nose), new THREE.MeshPhysicalMaterial({ color: C(FUR.nose), roughness: 0.25, clearcoat: 1, clearcoatRoughness: 0.1 }), 0, -NECK_Y, 0);
    // huge glossy eyes: a white ball with a painted iris, two sparkles that always sit up and to the right, like on TV
    const eyeCv = document.createElement('canvas'); eyeCv.width = 1024; eyeCv.height = 512;
    {
      const c = eyeCv.getContext('2d'), w = 1024, h = 512, cx = w * 0.25, cy = h / 2, ry = h * 0.25, r = rng(5);
      c.fillStyle = '#ffffff'; c.fillRect(0, 0, w, h);
      const grd = c.createRadialGradient(cx, cy - ry * 0.2, ry * 0.1, cx, cy, ry); grd.addColorStop(0, FUR.iris[0]); grd.addColorStop(0.75, FUR.iris[0]); grd.addColorStop(1, FUR.iris[1]);
      c.save(); c.translate(cx, cy); c.scale(0.46, 1); c.beginPath(); c.arc(0, 0, ry, 0, 7); c.fillStyle = grd; c.fill();
      for (let i = 0; i < 60; i++) { const a = i / 60 * 6.283; c.strokeStyle = `rgba(255,255,255,${0.05 + 0.08 * r()})`; c.lineWidth = 2; c.beginPath(); c.moveTo(Math.cos(a) * ry * 0.45, Math.sin(a) * ry * 0.45); c.lineTo(Math.cos(a) * ry * 0.92, Math.sin(a) * ry * 0.92); c.stroke(); }
      c.beginPath(); c.arc(0, 0, ry * 0.5, 0, 7); c.fillStyle = '#120a06'; c.fill(); c.lineWidth = 6; c.strokeStyle = FUR.iris[1]; c.beginPath(); c.arc(0, 0, ry, 0, 7); c.stroke(); c.restore();
    }
    const eyeTex = new THREE.CanvasTexture(eyeCv); eyeTex.colorSpace = THREE.SRGBColorSpace; eyeTex.anisotropy = 4;
    const eyeMat = new THREE.MeshPhysicalMaterial({ map: eyeTex, roughness: 0.08, clearcoat: 1, clearcoatRoughness: 0.02 });
    const sparkle = new THREE.MeshBasicMaterial({ color: '#ffffff' });
    const blushCv = document.createElement('canvas'); blushCv.width = blushCv.height = 128;
    { const c = blushCv.getContext('2d'), grd = c.createRadialGradient(64, 64, 0, 64, 64, 64); grd.addColorStop(0, FUR.blush + '0.75)'); grd.addColorStop(1, FUR.blush + '0)'); c.fillStyle = grd; c.fillRect(0, 0, 128, 128); }
    const blushTex = new THREE.CanvasTexture(blushCv); blushTex.colorSpace = THREE.SRGBColorSpace;
    for (const s of [-1, 1]) {
      const e = new THREE.Group(); e.position.set(s * 0.245, 1.93 - NECK_Y, 0.405); e.rotation.y = s * 0.22; gino.neck.add(e);
      const ball2 = add(e, new THREE.SphereGeometry(0.205, 48, 32), eyeMat, 0, 0, 0, false); ball2.scale.set(1, 1.12, 0.85);
      const h1 = add(e, new THREE.CircleGeometry(0.052, 24), sparkle, 0.06, 0.09, 0.175, false); h1.rotation.set(-0.45, 0.3, 0);
      const h2 = add(e, new THREE.CircleGeometry(0.024, 16), sparkle, -0.055, -0.07, 0.18, false); h2.rotation.set(0.3, -0.25, 0);
      gino.eyes.push(e);
      // shut eyes: a happy arch (delighted) or a sleepy curve (asleep), drawn as a soft dark line on the face
      for (const [kind, a0] of [['happy', 0.15], ['sleep', Math.PI + 0.15]]) {
        const pts = new THREE.EllipseCurve(0, kind === 'happy' ? -0.05 : 0.07, 0.15, 0.11, a0, a0 + Math.PI - 0.3).getPoints(16).map(p => new THREE.Vector3(p.x, p.y, 0));
        const arc = add(gino.neck, new THREE.TubeGeometry(new THREE.CatmullRomCurve3(pts), 20, 0.022, 8), mat('#4a2416', { clear: 0 }), s * 0.245, 1.93 - NECK_Y, 0.585, false);
        arc.rotation.y = s * 0.22; arc.visible = false; (gino['shut_' + kind] ||= []).push(arc);
      }
      const br = add(gino.neck, new THREE.CapsuleGeometry(0.03, 0.13, 6, 12), mat('#5a3420', { clear: 0 }), s * 0.25, 2.21 - NECK_Y, 0.33, false);
      br.rotation.z = Math.PI / 2; gino.brows.push(br);
      const bl = add(gino.neck, new THREE.PlaneGeometry(0.3, 0.2), new THREE.MeshBasicMaterial({ map: blushTex, transparent: true, depthWrite: false, polygonOffset: true, polygonOffsetFactor: -4 }), s * 0.43, 1.62 - NECK_Y, 0.43, false);
      bl.rotation.y = s * 0.75;
    }
    // his mouth: painted onto the muzzle (a decal), redrawn whenever it changes: a smile, an open mouth with his two
    // big capybara teeth and a tongue, a little round "o", or a frown
    gino.root.updateMatrixWorld(true);
    const mouthCv = document.createElement('canvas'); mouthCv.width = 512; mouthCv.height = 256;
    const mouthTex = new THREE.CanvasTexture(mouthCv); mouthTex.colorSpace = THREE.SRGBColorSpace;
    const hit = new THREE.Raycaster(head.localToWorld(new THREE.Vector3(0, 1.535, 3)), head.localToWorld(new THREE.Vector3(0, 1.535, 2)).sub(head.localToWorld(new THREE.Vector3(0, 1.535, 3))).normalize()).intersectObject(head)[0];
    const toHead = head.matrixWorld.clone().invert();
    const decal = new DecalGeometry(head, hit.point, new THREE.Euler(-0.35, 0, 0).setFromRotationMatrix(new THREE.Matrix4().extractRotation(head.matrixWorld).multiply(new THREE.Matrix4().makeRotationX(-0.35))), new THREE.Vector3(0.42 * GS, 0.21 * GS, 0.5 * GS));
    decal.applyMatrix4(toHead);
    add(head, decal, new THREE.MeshStandardMaterial({ map: mouthTex, transparent: true, roughness: 0.5, polygonOffset: true, polygonOffsetFactor: -6, depthWrite: false }), 0, 0, 0, false);
    let lastMouth = '';
    gino.setMouth = (open, kind = 'smile') => {
      const key = kind + Math.round(open * 20); if (key === lastMouth) return; lastMouth = key;
      const c = mouthCv.getContext('2d'), w = 512, h = 256, cx = w / 2, top = h * 0.36; c.clearRect(0, 0, w, h); c.lineCap = 'round'; c.lineJoin = 'round';
      if (open < 0.12 && kind !== 'o') {
        c.strokeStyle = '#4a2416'; c.lineWidth = 16; c.beginPath();
        if (kind === 'frown') { c.moveTo(cx - 80, top + 60); c.quadraticCurveTo(cx, top - 5, cx + 80, top + 60); }
        else { c.moveTo(cx - 95, top + 6); c.quadraticCurveTo(cx, top + 85, cx + 95, top + 6); }
        c.stroke();
      } else if (kind === 'o') {
        c.fillStyle = '#6e1a28'; c.beginPath(); c.ellipse(cx, top + 40, 42 + 30 * open, 50 + 30 * open, 0, 0, 7); c.fill();
        c.strokeStyle = '#4a2416'; c.lineWidth = 10; c.stroke();
      } else {
        const mw = 120 + 25 * open, mh = 40 + 115 * open, shape = () => { c.beginPath(); c.moveTo(cx - mw, top); c.quadraticCurveTo(cx, top + 18, cx + mw, top); c.bezierCurveTo(cx + mw * 0.9, top + mh, cx - mw * 0.9, top + mh, cx - mw, top); c.closePath(); };
        shape(); c.fillStyle = '#6e1a28'; c.fill(); c.save(); c.clip();
        c.fillStyle = '#ff6f8a'; c.beginPath(); c.ellipse(cx, top + mh * 0.95, mw * 0.6, mh * 0.45, 0, 0, 7); c.fill();
        c.fillStyle = '#ffffff'; c.beginPath(); c.roundRect(cx - 46, top - 10, 44, 46, 10); c.roundRect(cx + 2, top - 10, 44, 46, 10); c.fill(); c.restore();
        shape(); c.strokeStyle = '#4a2416'; c.lineWidth = 10; c.stroke();
      }
      mouthTex.needsUpdate = true;
    };
    gino.setMouth(0);
    // short arms (pivot at the shoulder) and legs (pivot at the hip)
    const armSkin = mat(FUR.fur, { rough: 0.42, clear: 0.35, sheen: 0.25 });
    for (const s of [-1, 1]) {
      const a = new THREE.Group(); a.position.set(s * 0.5, 1.05, 0.08); gino.body.add(a); add(a, geo(meta.arm, fur), skin); gino.arms.push(a);
      const l = new THREE.Group(); l.position.set(s * 0.27, 0.3, 0.05); gino.body.add(l); add(l, geo(meta.leg, dark), skin); gino.legs.push(l);
    }
    // the orange he balances on his head (a capybara thing)
    gino.orange = ball(gino.neck, mat('#ff9a1f', { clear: 0.5 }), 0, 2.42 - NECK_Y, -0.05, 0.22); gino.orange.visible = false;
    ball(gino.orange, '#3f9a3c', 0.2, 1.0, 0, 0.35, 0.12, 0.2).castShadow = false;
    gino.root.traverse(o => { if (o.isMesh && o.castShadow !== false && !o.material.transparent) o.castShadow = true; });
  }
  // his face in the world (for close-ups and speech bubbles)
  const FACE_L = new THREE.Vector3(0, 1.86 - NECK_Y, 0.4);
  const faceAt = (out = new THREE.Vector3()) => gino.neck.localToWorld(out.copy(FACE_L));
  // his outfit for the season: a red hat for Christmas, a scarf in winter and autumn, a flower in spring
  // (on his birthday or 100th day: a party hat instead)
  {
    if (opts.party) {   // his birthday or 100th day: a stripy party hat with a pompom, a little tilted
      const hat = new THREE.Group(); hat.position.set(0.12, 2.3 - NECK_Y, -0.02); hat.rotation.z = -0.28; gino.neck.add(hat);
      const cv = document.createElement('canvas'); cv.width = 256; cv.height = 256; const c2 = cv.getContext('2d');
      ['#ff4f7b', '#ffd23f', '#4fc3f7', '#7ee081'].forEach((cl, k) => { c2.fillStyle = cl; for (let y = -256 + k * 64; y < 512; y += 256) { c2.beginPath(); c2.moveTo(0, y); c2.lineTo(256, y - 80); c2.lineTo(256, y - 16); c2.lineTo(0, y + 64); c2.fill(); } });
      const tex = new THREE.CanvasTexture(cv); tex.colorSpace = THREE.SRGBColorSpace;
      add(hat, new THREE.ConeGeometry(0.27, 0.72, 32, 1, true), new THREE.MeshPhysicalMaterial({ map: tex, roughness: 0.35, clearcoat: 0.8, side: THREE.DoubleSide }), 0, 0.36, 0);
      ball(hat, mat('#ffffff', { clear: 0 }), 0, 0.76, 0, 0.11);
      add(hat, new THREE.TorusGeometry(0.27, 0.035, 8, 32).rotateX(Math.PI / 2), mat('#ffd23f'), 0, 0.01, 0);
    }
    if (opts.party) {
      if ((opts.season === 'winter' || opts.season === 'autumn') && !P.xmas) {   // he keeps his scarf
        add(gino.body, new THREE.TorusGeometry(0.43, 0.12, 14, 36).rotateX(Math.PI / 2), mat(opts.season === 'winter' ? '#e8414a' : '#f2a33a'), 0, 1.22, 0.02).scale.set(1, 1, 0.95);
      }
    } else if (P.xmas) {
      const hat = new THREE.Group(); hat.position.set(0.05, 2.28 - NECK_Y, -0.05); hat.rotation.z = -0.25; gino.neck.add(hat);
      add(hat, new THREE.TorusGeometry(0.42, 0.1, 12, 32).rotateX(Math.PI / 2), mat('#ffffff', { clear: 0 }));
      const c = cone(hat, '#e3343f', 0.08, 0.42, 0, 0.44, 0.85, 32); c.rotation.z = -0.35;
      ball(hat, '#ffffff', 0.32, 0.8, 0, 0.13);
    } else if (opts.season === 'winter' || opts.season === 'autumn') {
      const sc = add(gino.body, new THREE.TorusGeometry(0.43, 0.12, 14, 36).rotateX(Math.PI / 2), mat(opts.season === 'winter' ? '#e8414a' : '#f2a33a'), 0, 1.22, 0.02);
      sc.scale.set(1, 1, 0.95); const tail = caps(gino.body, opts.season === 'winter' ? '#e8414a' : '#f2a33a', 0.22, 0.98, 0.42, 0.09, 0.3); tail.rotation.z = 0.25;
    } else if (opts.season === 'spring' || opts.look === 'sakura') {
      const f = new THREE.Group(); f.position.set(0.38, 2.22 - NECK_Y, 0.05); gino.neck.add(f);
      for (let k = 0; k < 5; k++) ball(f, '#ffb3cf', Math.cos(k * 1.2566) * 0.08, 0.02, Math.sin(k * 1.2566) * 0.08, 0.07, 0.035, 0.07);
      ball(f, '#ffe36b', 0, 0.04, 0, 0.045);
    }
  }

  // ------------------------------------------------------------------ the duck friend
  const duck = new THREE.Group(); scene.add(duck);
  {
    const dm = mat('#fff6e8'), bm = mat('#ffa21f', { bump: false, clear: 0.4 }), gm = mat('#39b46a', { clear: 0.3 });
    duck.userData.body = new THREE.Group(); duck.add(duck.userData.body); const B = duck.userData.body;
    ball(B, dm, 0, 0.3, 0, 0.3, 0.24, 0.24); ball(B, dm, -0.26, 0.38, 0, 0.12, 0.1, 0.12);
    const hd = new THREE.Group(); hd.position.set(0.18, 0.6, 0); B.add(hd); duck.userData.head = hd;
    ball(hd, gm, 0, 0, 0, 0.17);
    const bill = new THREE.Group(); bill.position.set(0.15, -0.03, 0); hd.add(bill); duck.userData.bill = bill;
    ball(bill, bm, 0.03, 0.01, 0, 0.1, 0.025, 0.08); duck.userData.lower = ball(bill, bm, 0.02, -0.02, 0, 0.09, 0.02, 0.07);
    duck.userData.eyes = [];
    for (const s of [-1, 1]) {
      const eg = new THREE.Group(); eg.position.set(0.1, 0.05, s * 0.12); hd.add(eg); duck.userData.eyes.push(eg);
      ball(eg, mat('#111111', { rough: 0.1, clear: 1, bump: false, sheen: 0 }), 0, 0, 0, 0.035);
      ball(eg, new THREE.MeshBasicMaterial({ color: '#fff' }), 0.02, 0.015, s * 0.02, 0.011);
      const w = new THREE.Group(); w.position.set(-0.02, 0.34, s * 0.2); B.add(w); duck.userData['w' + s] = w;
      const wm = ball(w, dm, 0, 0, 0, 0.2, 0.12, 0.06); wm.rotation.z = 0.25;
      duck.userData['f' + s] = ball(duck, bm, 0.03, 0.03, s * 0.09, 0.08, 0.025, 0.06);
    }
    duck.traverse(o => { if (o.isMesh) o.castShadow = true; });
  }

  // ------------------------------------------------------------------ little hearts (when he's happy)
  const hs = new THREE.Shape(); hs.moveTo(0, -0.5); hs.bezierCurveTo(-0.6, -0.1, -0.6, 0.45, 0, 0.25); hs.bezierCurveTo(0.6, 0.45, 0.6, -0.1, 0, -0.5);
  const heartGeo = new THREE.ExtrudeGeometry(hs, { depth: 0.12, bevelEnabled: true, bevelSize: 0.08, bevelThickness: 0.08, bevelSegments: 5, curveSegments: 20 }); heartGeo.center();
  const hearts = Array.from({ length: 4 }, () => { const h = add(scene, heartGeo, mat('#ff4f7b', { clear: 0.8, bump: false, sheen: 0, rough: 0.35 }), 0, -9, 0, false); h.visible = false; return h; });

  // ------------------------------------------------------------------ each frame: light, sky and little moving things
  const sunDir = new THREE.Vector3();
  function setTime(hour, t, focus) {
    const grey = weather === 'rain' || weather === 'snow' ? 0.85 : weather === 'cloudy' || weather === 'fog' ? 0.6 : 0;
    const sky = skyAt(hour, grey), night = clamp01(sky.dark / 0.62);
    skyU.top.value.copy(sky.top); skyU.mid.value.copy(sky.mid); skyU.bot.value.copy(sky.bot);
    const a = ((hour - 6) / 12) * Math.PI;   // the sun's path across the sky (morning on the left)
    sunDir.set(-Math.cos(a), Math.max(0.25, Math.sin(a)), 0.55).normalize();
    sunBall.position.copy(sunDir).multiplyScalar(220); sunBall.position.y = Math.sin(a) * 160 + 10; sunBall.visible = Math.sin(a) > -0.05;
    sunBall.material.color.set(sky.dark > 0.1 ? '#ffb36b' : '#ffe36b');
    const ma = a + Math.PI; moonBall.position.set(-Math.cos(ma) * 200, Math.sin(ma) * 150 + 10, -120); moonBall.visible = night > 0.3;
    stars.material.opacity = clamp01((night - 0.4) * 2) * (grey ? 0.2 : 1);
    const day = 1 - night;
    sun.color.set(night > 0.2 ? '#b8c6ff' : sky.dark > 0.05 ? '#ffd2a0' : '#fff4e0');
    sun.intensity = (2.4 * Math.pow(day, 1.4) + 0.35 * night) * (grey ? 0.45 : 1);
    sun.shadow.radius = grey ? 14 : 7;
    hemi.intensity = lerp(0.6, 0.3, night) * (grey ? 1.25 : 1);
    hemi.color.copy(sky.mid).lerp(C('#ffffff'), 0.3 - 0.2 * night);
    fill.intensity = 0.45 * day;
    scene.environmentIntensity = lerp(0.45, 0.12, night);
    const f = focus || new THREE.Vector3();
    sun.target.position.copy(f); sun.position.copy(f).addScaledVector(night > 0.5 ? new THREE.Vector3(0.3, 0.8, 0.5).normalize() : sunDir, 40);
    for (const m of glowMats) {   // windows and lamps light up at night; fires always glow; clouds glow softly by day
      const k = m.userData.glow;
      m.emissiveIntensity = k > 0 ? night * 1.4 * k : k === 'cloud' ? 0.35 * (1 - 0.85 * night) : -k;
    }
    // warm light from the nearest lamps, fires and windows at night
    const near = glowSpots.filter(s => s.g.visible && s.g.parent).map(s => ({ s, p: s.g.localToWorld(s.at.clone()) }))
      .sort((p, q) => p.p.distanceToSquared(f) - q.p.distanceToSquared(f));
    lamps.forEach((l, i) => { const n = near[i]; if (!n || (night < 0.25 && !n.s.fire)) { l.intensity = 0; return; }
      l.position.copy(n.p); l.intensity = (n.s.fire ? 2.5 + Math.sin(t * 13) * 0.5 : 0) + night * 6; });
    if (weather === 'fog') scene.fog = scene.fog || new THREE.FogExp2(0xcfd6e0, 0.03); else scene.fog = null;
    if (scene.fog) scene.fog.color.copy(sky.bot);
    // little things that move
    for (const s of spinners) s.rotation.z = t * 1.2;
    for (const f2 of flames) { f2.scale.y = f2.userData.sy ??= f2.scale.y; f2.scale.y = f2.userData.sy * (1 + 0.15 * Math.sin(t * 14 + f2.id)); }
    for (const b of blinkers) b.material.emissiveIntensity = (Math.floor(t * 3) + b.userData.blink) % 2 ? 1.6 : 0.2;
    for (const w of wavers) w.rotation.y = Math.sin(t * 4) * 0.25;
    for (const b of bobbers) { const k = b.userData.bob; b.rotation.z = Math.sin(t * 1.3 + k * 1.7) * 0.07; b.rotation.x = Math.cos(t * 1.1 + k) * 0.05; }
    clouds.forEach((c, i) => { c.userData.x0 ??= c.position.x; c.position.x = c.userData.x0 + t * 0.4 * (1 + i * 0.15); });
    for (const it of itemsGroup.children) if (it.userData.water) it.userData.water.material.color.set(night > 0.5 ? '#3f6aa0' : P.snow ? '#bfe6f5' : '#5cc8ef');
    // rain and snow fall around the camera
    rain.visible = weather === 'rain'; snow.visible = weather === 'snow';
    if (rain.visible) {
      const dm = new THREE.Object3D(), cp = camera.position;
      rain.userData.seed.forEach(([x, y, z], i) => { dm.position.set(cp.x + x, ((y * 8 - t * 9) % 8 + 8) % 8 + cp.y - 4, cp.z + z); dm.rotation.set(0, 0, 0.15); dm.updateMatrix(); rain.setMatrixAt(i, dm.matrix); });
      rain.instanceMatrix.needsUpdate = true;
    }
    if (snow.visible) {
      const p = snow.geometry.attributes.position, b = snow.userData.base, cp = camera.position;
      for (let i = 0; i < p.count; i++) p.setXYZ(i, cp.x + b[i * 3] * 12 + Math.sin(t + i) * 0.3, ((b[i * 3 + 1] * 9 - t * 0.9) % 9 + 9) % 9 + cp.y - 5, cp.z + b[i * 3 + 2] * 12 - 4);
      p.needsUpdate = true;
    }
  }

  return { THREE, renderer, scene, camera, gino, duck, hearts, faceAt, itemsGroup, build, kindOf, FLAT, mat, ball,
    setWeather(w) { weather = w || ''; }, setTime, render() { renderer.render(scene, camera); } };
}
