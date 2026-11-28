// The realistic look of Gino's world: Blender-made trees, firs, bushes, rocks, his cottage and the mountains
// (static/models/world.glb, made by models/world/build_world.py), textured ground, and autumn's falling leaves.
// world.js loads this before it builds anything; install() swaps the simple-shape builders in kit.js's B table for
// these models. If the file can't load (or ?oldworld is in the address) the old shapes are used as before.
import * as THREE from 'three';
import { GLTFLoader } from 'three/addons/loaders/GLTFLoader.js';
import { MeshoptDecoder } from 'three/addons/libs/meshopt_decoder.module.js';
import { B, env, leaf, U } from './kit.js?v=3';

const snowU = { value: 0 };
const leafMats = new Map();
let lib = null;

// Snow settles on whatever faces up (winter only).
function snowy(m, extraKey = '') {
  const prev = m.onBeforeCompile;
  m.onBeforeCompile = (sh, r) => {
    prev && prev(sh, r);
    sh.uniforms.uSnow = snowU;
    sh.fragmentShader = 'uniform float uSnow;\n' + sh.fragmentShader.replace('#include <normal_fragment_maps>', `#include <normal_fragment_maps>
      { vec3 upV = normalize((viewMatrix * vec4(0., 1., 0., 0.)).xyz);
        float sn = smoothstep(0.35, 0.7, dot(normal, upV)) * uSnow;
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.93, 0.95, 0.98), sn); }`);
  };
  const pk = m.customProgramCacheKey?.bind(m);
  m.customProgramCacheKey = () => (pk ? pk() : '') + 'snow' + extraKey;
  return m;
}

export async function load(url = '/static/models/world.glb') {
  const gltf = await new GLTFLoader().setMeshoptDecoder(MeshoptDecoder).loadAsync(url);
  lib = {};
  gltf.scene.traverse(n => {
    if (n.isMesh) {
      n.castShadow = true; n.receiveShadow = true;
      const m = n.material; m.vertexColors = true;
      if (/leaves|needles/.test(m.name)) { m.alphaTest = 0.35; m.transparent = false; m.depthWrite = true; m.side = THREE.FrontSide; m.roughness = 0.8; }
      if (m.name === 'glass') { m.emissive = new THREE.Color('#ffc76a'); m.emissiveIntensity = 0; n.userData.nightGlow = 2.6; n.castShadow = false; }
      if (m.name === 'mountain') n.castShadow = false;
    }
  });
  for (const c of gltf.scene.children) lib[c.name] = c;
  for (const k of ['bark', 'rock', 'roof', 'stone', 'timber', 'planks', 'walls']) { const m = findMat(k); if (m) snowy(m); }
  return lib;
}
function findMat(name) { let f = null; for (const o of Object.values(lib)) o.traverse(n => { if (n.isMesh && n.material.name === name) f = n.material; }); return f; }

// gentle wind in the leaves: the higher up the card, the more it moves
function sway(m, amt, mix2) {
  m.onBeforeCompile = sh => {
    sh.uniforms.uTime = U.time;
    if (mix2) {   // autumn: every little bunch of leaves turns at its own pace, so one tree shows several colours
      const c1 = m.color, c2 = new THREE.Color(mix2).multiplyScalar(c1.r + c1.g + c1.b > 0 ? 1.45 : 1); sh.uniforms.uMix = { value: new THREE.Vector3(c2.r / Math.max(0.03, c1.r), c2.g / Math.max(0.03, c1.g), c2.b / Math.max(0.03, c1.b)) };
      sh.vertexShader = 'varying float vVar;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n { vec3 lp = (modelMatrix * vec4(position, 1.)).xyz - (modelMatrix * vec4(0., 0., 0., 1.)).xyz; vVar = fract(sin(dot(floor(lp * 1.3), vec3(12.9898, 78.233, 37.719))) * 43758.5453); }');
      sh.fragmentShader = 'uniform vec3 uMix; varying float vVar;\n' + sh.fragmentShader.replace('#include <color_fragment>', '#include <color_fragment>\n diffuseColor.rgb *= mix(vec3(1.), uMix, smoothstep(0.3, 0.7, vVar));');
    }
    sh.vertexShader = 'uniform float uTime;\n' + sh.vertexShader.replace('#include <begin_vertex>', `#include <begin_vertex>
      { vec3 o = (modelMatrix * vec4(0., 0., 0., 1.)).xyz, wp = (modelMatrix * vec4(position, 1.)).xyz;   // in metres, whatever the file's packing
        float ph = uTime * 1.6 + o.x * 0.3 + o.z * 0.23 + (wp.x - o.x) * 0.8 + (wp.z - o.z) * 0.6;
        float k = ${amt.toFixed(4)} * clamp(wp.y - o.y, 0., 8.);
        vec3 d = vec3(sin(ph) * k, sin(ph * 1.3) * k * 0.3, cos(ph * 0.8) * k * 0.6);
        transformed += (inverse(modelMatrix) * vec4(d, 0.)).xyz; }`);
  };
  m.customProgramCacheKey = () => 'leafsway' + amt + (mix2 ? 'mix' : '');
}
// leaves get the season's colour (and sway in the wind); winter trees lose them
function leafMat(src, color, far, thin = 0, mix2 = null) {
  const k = src.name + color + far + thin + mix2;
  if (!leafMats.has(k)) { const m = src.clone(); if (far) m.alphaTest = 0.12; if (thin) m.alphaTest = thin; m.color.set(color).multiplyScalar(src.name === 'needles' ? 1.25 : 1.45); sway(m, src.name === 'needles' ? 0.01 : 0.025, mix2); leafMats.set(k, m); }
  return leafMats.get(k);
}
function put(g, name, { color, bare = false, scale = 1, far = false, thin = 0, mix2 = null } = {}) {
  // the model sits in a holder: the file's own node scale (packed vertex positions) must stay as it is
  const o = lib[name].clone(true), w = new THREE.Group(); o.name = ''; w.name = name; w.add(o);
  o.traverse(n => {
    if (!n.isMesh) return;
    if (/leaves|needles/.test(n.material.name)) { if (bare) n.visible = false; else n.material = leafMat(n.material, color, far, thin, mix2); }
  });
  w.scale.setScalar(scale); g.add(w); return w;
}

const pick = (r, a) => a[Math.floor(r() * a.length)];
export function install() {
  const winter = env.season === 'winter';
  snowU.value = winter ? 1 : 0; tickers.clear();
  B.tree = (g, o, r) => {
    const c = o.color || leaf(r), pink = env.season === 'sakura';
    if (env.season === 'autumn' && !o.color) {   // half-turned, thinning crowns; a few trees already nearly bare
      const AUT = [['#e0782a', '#c8402a'], ['#e6b93a', '#e0782a'], ['#c8402a', '#8a3a24'], ['#d9a23a', '#7f9a3f'], ['#e89a30', '#e6c84a']];
      const [a, b] = pick(r, AUT), k = r(), thin = o.far ? (k < 0.18 ? 0.75 : 0.2) : (k < 0.3 ? 0.62 : 0.48);
      if (!o.far) autumnTree(g, r);
      return put(g, pick(r, ['tree_a', 'tree_b', 'tree_c']), { color: new THREE.Color(a).multiplyScalar(0.95), scale: 0.95, far: !!o.far, thin, mix2: b });
    }
    put(g, pick(r, ['tree_a', 'tree_b', 'tree_c']), { color: new THREE.Color(c).offsetHSL(0, pink ? 0.25 : 0.06, pink ? 0.12 : 0.07), bare: winter && !o.color, scale: 0.95, far: !!o.far });
  };
  B.fruit_tree = (g, o, r) => {
    const t = put(g, 'tree_c', { color: new THREE.Color(winter ? '#cfdcde' : '#4f9446').offsetHSL(0, 0.06, 0.07), bare: winter, scale: 0.9 });
    const fc = o.color || (/apple|cherry/.test(o.name) ? '#d9463e' : /lemon|banana/.test(o.name) ? '#f2d64b' : /plum|berry/.test(o.name) ? '#8a4fc9' : '#f39a2e');
    if (winter) return;
    // hang fruit on the outside of the crown
    const leafMesh = []; t.traverse(n => { if (n.isMesh && /leaves/.test(n.material.name)) leafMesh.push(n); });
    t.updateMatrixWorld(true); const rel = new THREE.Matrix4().copy(t.matrixWorld).invert().multiply(leafMesh[0].matrixWorld);
    const p = leafMesh[0].geometry.attributes.position, v = new THREE.Vector3(), fm = new THREE.MeshStandardMaterial({ color: fc, roughness: 0.45 });
    const geo = new THREE.SphereGeometry(0.11, 12, 9);
    for (let i = 0, tries = 0; i < 18 && tries < 400; tries++) { v.fromBufferAttribute(p, Math.floor(r() * p.count)).applyMatrix4(rel); if (v.y < 2.4) continue; i++;
      const m = new THREE.Mesh(geo, fm); m.position.copy(v).multiplyScalar(0.9 * t.scale.x); m.castShadow = true; g.add(m); }
  };
  B.pine = (g, o, r) => put(g, pick(r, ['fir_a', 'fir_b']), { color: new THREE.Color(o.color || (winter ? '#5f8f7a' : '#56905a')), scale: 0.95, far: !!o.far });
  B.bush = (g, o, r) => {
    put(g, pick(r, ['bush_a', 'bush_b']), { color: new THREE.Color(o.color || (winter ? '#7f8f7a' : leaf(r))).offsetHSL(0, 0, 0) });
    if (/berry/.test(o.name)) for (let i = 0; i < 12; i++) { const m = new THREE.Mesh(new THREE.SphereGeometry(0.05, 8, 6), new THREE.MeshStandardMaterial({ color: '#c9365a', roughness: 0.4 })); const a = r() * 6.28; m.position.set(Math.cos(a) * 0.6, 0.3 + r() * 0.4, Math.sin(a) * 0.6); g.add(m); }
  };
  B.rock = (g, o, r) => { const k = pick(r, ['rock_a', 'rock_b', 'rock_c']); const x = put(g, k, { scale: 1.5 }); x.rotation.y = r() * 6.28; if (o.color) x.traverse(n => { if (n.isMesh) { n.material = n.material.clone(); n.material.color.set(o.color); } }); };
  B.house = (g, o) => { const h = put(g, 'cottage'); if (o.color) h.traverse(n => { if (n.isMesh && n.material.name === 'planks') { n.material = n.material.clone(); n.material.color.set(o.color); } });
    const l = new THREE.PointLight('#ffc76a', 0, 10, 1.5); l.position.set(0, 0.9, 1.6); l.userData.nightLight = 6; g.add(l); };
}

// After the world is built: nicer ground (texture detail + rock on steep slopes) and real mountains.
export function landscape(scene, texBase = '/static/textures/') {
  const tl = new THREE.TextureLoader(), T = f => { const t = tl.load(texBase + f); t.wrapS = t.wrapT = THREE.RepeatWrapping; t.colorSpace = THREE.SRGBColorSpace; t.anisotropy = 8; return t; };
  const grassT = T('grass_d.jpg'), rockT = T('rock.jpg'), dirtT = T('dirt.jpg');
  scene.traverse(n => {
    if (n.isMesh && n.geometry.type === 'PlaneGeometry' && n.geometry.parameters.width === 440) {
      const m = n.material;
      m.onBeforeCompile = sh => {
        Object.assign(sh.uniforms, { tGrass: { value: grassT }, tRock: { value: rockT }, tDirt: { value: dirtT }, uSnow: snowU });
        sh.vertexShader = 'varying vec3 vWP; varying vec3 vWN;\n' + sh.vertexShader.replace('#include <project_vertex>', '#include <project_vertex>\n vWP = (modelMatrix * vec4(transformed, 1.)).xyz; vWN = normalize(mat3(modelMatrix) * objectNormal);');
        sh.fragmentShader = 'uniform sampler2D tGrass, tRock, tDirt; uniform float uSnow; varying vec3 vWP; varying vec3 vWN;\n' + sh.fragmentShader.replace('#include <color_fragment>', env.lite ? `#include <color_fragment>
          { float lum = dot(texture2D(tGrass, vWP.xz * 0.35).rgb, vec3(0.333)) * 1.45;   // phones and the video camera: just the fine grain
            diffuseColor.rgb *= clamp(lum, 0.55, 1.35); }` : `#include <color_fragment>
          { vec2 p = vWP.xz;
            vec3 g1 = texture2D(tGrass, p * 0.35).rgb, g2 = texture2D(tGrass, p * 0.047 + 0.3).rgb;
            float lum = dot(g1, vec3(0.333)) * 1.45 * (0.8 + dot(g2, vec3(0.333)) * 0.55);
            vec3 base = diffuseColor.rgb * clamp(lum, 0.55, 1.35);
            float patchy = 0.5 * smoothstep(0.62, 0.8, texture2D(tDirt, p * 0.021).r * 1.15 + texture2D(tGrass, p * 0.011).r * 0.3) * (1. - uSnow);
            vec3 dirt = texture2D(tDirt, p * 0.28).rgb * 0.95;
            base = mix(base, mix(base, dirt, 0.65), patchy * 0.55);
            float steep = smoothstep(0.8, 0.62, vWN.y);
            vec3 rk = (texture2D(tRock, vec2(p.x * 0.12, vWP.y * 0.3)).rgb * abs(vWN.z) + texture2D(tRock, vec2(p.y * 0.12, vWP.y * 0.3)).rgb * abs(vWN.x)) / max(0.001, abs(vWN.x) + abs(vWN.z));
            base = mix(base, rk * diffuseColor.rgb * 2.2 * mix(vec3(1.), vec3(1.25), uSnow), steep * 0.5);
            diffuseColor.rgb = base; }`);
      };
      m.customProgramCacheKey = () => 'realground' + env.lite; m.needsUpdate = true;
    }
  });
  // mountains: swap the 7-sided cones for sculpted peaks (same size and place)
  const peaks = ['mountain_a', 'mountain_b', 'mountain_c'].map(k => lib[k]);
  const pm = peaks[0].children.length ? peaks[0].children[0].material : peaks[0].material;
  const mm = pm.clone(); mm.roughness = 1; if (env.lite) { mm.map = null; mm.normalMap = null; }   // far away anyway; keeps the video camera quick
  const snowLine = { value: env.season === 'winter' ? 12 : 30 };   // metres above the valley
  mm.onBeforeCompile = sh => {
    sh.uniforms.uLine = snowLine;
    sh.vertexShader = 'varying float vH; varying vec3 vWN2;\n' + sh.vertexShader.replace('#include <begin_vertex>', '#include <begin_vertex>\n vH = (modelMatrix * vec4(position, 1.)).y; vWN2 = normalize(mat3(modelMatrix) * normal);');
    sh.fragmentShader = 'uniform float uLine; varying float vH; varying vec3 vWN2;\n' + sh.fragmentShader.replace('#include <color_fragment>', `#include <color_fragment>
      { float flat_ = smoothstep(0.35, 0.8, normalize(vWN2).y);
        float s = smoothstep(uLine - 2., uLine + 2., vH + (flat_ - 0.5) * 12.);
        diffuseColor.rgb = mix(diffuseColor.rgb, vec3(0.94, 0.96, 1.0), s); }`);
  };
  mm.customProgramCacheKey = () => 'peak' + env.lite;
  const old = []; scene.traverse(n => { if (n.isMesh && n.geometry.type === 'ConeGeometry' && n.geometry.parameters.radialSegments === 7 && n.position.length() > 100) old.push(n); });
  old.forEach((n, i) => {
    const { radius, height } = n.geometry.parameters;
    const p = new THREE.Group(); p.add(peaks[i % 3].clone(true)); p.traverse(q => { if (q.isMesh) { q.material = mm; q.castShadow = false; } });
    p.position.set(n.position.x, -3, n.position.z); p.scale.set(radius * 2 / 62, height / 40, radius * 2 / 62); p.rotation.y = i * 1.7;
    scene.add(p); n.visible = false;
  });
}

// ---------------------------------------------------------------- autumn: leaves drifting down, a carpet of fallen leaves, mushrooms
function leafShape() {
  const sh = new THREE.Shape(); sh.moveTo(0, -0.5); sh.bezierCurveTo(0.5, -0.25, 0.4, 0.3, 0, 0.5); sh.bezierCurveTo(-0.4, 0.3, -0.5, -0.25, 0, -0.5);
  const g = new THREE.ShapeGeometry(sh, 5), p = g.attributes.position;
  for (let i = 0; i < p.count; i++) p.setZ(i, Math.abs(p.getX(i)) * 0.3 + p.getY(i) * p.getY(i) * 0.15);   // folded and curled
  g.computeVertexNormals(); return g;
}
const COLS = ['#e0782a', '#c8402a', '#e6b93a', '#b9502a', '#d9a23a', '#8a3a24', '#e89a30', '#9a7a3a'];
const tickers = new Set();
export function tick(t) { for (const f of tickers) f(t); }   // called by world.js every frame
let _lg = null, _lm = null;
const leafGeo = () => _lg || (_lg = leafShape());
const leafMatA = () => _lm || (_lm = new THREE.MeshStandardMaterial({ roughness: 0.75, side: THREE.DoubleSide }));
// one of Gino's own trees in autumn: a ring of fallen leaves under it and a few letting go (in the tree's own space)
function autumnTree(g, r) {
  const N = env.lite ? 120 : 240, carpet = new THREE.InstancedMesh(leafGeo(), leafMatA(), N), o = new THREE.Object3D(), c = new THREE.Color();
  for (let i = 0; i < N; i++) { const a = r() * 6.28, d = Math.sqrt(r()) * 2.5;
    o.position.set(Math.cos(a) * d, 0.07, Math.sin(a) * d); o.rotation.set(-Math.PI / 2 + (r() - 0.5) * 0.5, (r() - 0.5) * 0.5, r() * 6.28); o.scale.setScalar(0.3 + r() * 0.18); o.updateMatrix();
    carpet.setMatrixAt(i, o.matrix); carpet.setColorAt(i, c.set(COLS[Math.floor(r() * COLS.length)]).offsetHSL(0, -0.05, (r() - 0.5) * 0.12)); }
  carpet.receiveShadow = true; carpet.userData.noAO = true; g.add(carpet);
  const DN = env.lite ? 14 : 36, drift = new THREE.InstancedMesh(leafGeo(), leafMatA(), DN), L = [];
  for (let i = 0; i < DN; i++) { L.push({ t0: r() * 14, dur: 9 + r() * 6, a: r() * 6.28, d: r(), sp: 0.6 + r() * 0.8, sz: 0.32 + r() * 0.12 }); drift.setColorAt(i, c.set(COLS[Math.floor(r() * COLS.length)])); }
  drift.frustumCulled = false; g.add(drift);
  const f = t => {
    let root = g; while (root.parent) root = root.parent;
    if (!root.isScene) { if (g.userData.dead) tickers.delete(f); g.userData.dead = true; return; }   // removed from his world
    for (let i = 0; i < DN; i++) { const q = L[i], life = ((t + q.t0 * q.dur) % (q.dur + 4)) / q.dur, fall = Math.min(1, life), ang = q.a + fall * 1.2, rad = 0.6 + q.d * 1.6 + fall * 1.2;
      o.position.set(Math.cos(ang) * rad + Math.sin(t * q.sp + i) * 0.5 * fall, THREE.MathUtils.lerp(3.4 * (0.7 + q.d * 0.4), 0.08, fall * fall * (3 - 2 * fall)) + (fall < 1 ? Math.sin(t * 2.3 * q.sp + i) * 0.15 : 0), Math.sin(ang) * rad);
      if (fall < 1) o.rotation.set(Math.sin(t * 2.1 * q.sp + i) * 0.9, t * q.sp * 1.5 + i, Math.cos(t * 1.7 * q.sp + i) * 0.7); else o.rotation.set(-Math.PI / 2, 0, q.a);
      o.scale.setScalar(q.sz * (life > 1.3 ? Math.max(0, (1.4 - life) * 10) : 1)); o.updateMatrix(); drift.setMatrixAt(i, o.matrix); }
    drift.instanceMatrix.needsUpdate = true;
  };
  tickers.add(f);
}
// the wider woods in autumn (scenery trees around his home), the lawn's scattered leaves, mushrooms
export function autumn(scene, groundY) {
  const trees = []; scene.updateMatrixWorld(true);
  scene.traverse(n => { if (/^tree_[abc]$/.test(n.name)) { const p = new THREE.Vector3(); n.getWorldPosition(p); const s = new THREE.Vector3(); n.getWorldScale(s); trees.push([p, s.x]); } });
  const near = trees.filter(([p]) => Math.hypot(p.x, p.z) < 45).slice(0, env.lite ? 8 : 40);
  const geo = leafGeo(), mat = leafMatA(), o = new THREE.Object3D(), c = new THREE.Color();
  let r = 12345; const rnd = () => (r = (r * 16807) % 2147483647) / 2147483647;
  // fallen leaves: thick under each tree's crown, thinner across the lawn
  trees.sort((a, b) => Math.hypot(a[0].x, a[0].z) - Math.hypot(b[0].x, b[0].z));
  const FN = env.lite ? 4000 : 9000, carpet = new THREE.InstancedMesh(geo, mat, FN); let k = 0;
  for (const [p, s] of trees) {
    const n = Math.hypot(p.x, p.z) < 45 ? 260 : 60;
    for (let i = 0; i < n && k < FN; i++) { const a = rnd() * 6.28, d = Math.sqrt(rnd()) * 2.6 * s, x = p.x + Math.cos(a) * d, z = p.z + Math.sin(a) * d;
      o.position.set(x, groundY(x, z) + 0.06, z); o.rotation.set(-Math.PI / 2 + (rnd() - 0.5) * 0.5, (rnd() - 0.5) * 0.5, rnd() * 6.28); o.scale.setScalar(0.3 + rnd() * 0.18); o.updateMatrix();
      carpet.setMatrixAt(k, o.matrix); carpet.setColorAt(k++, c.set(COLS[Math.floor(rnd() * COLS.length)]).offsetHSL(0, -0.05, (rnd() - 0.5) * 0.12)); }
  }
  for (; k < FN; k++) { const x = (rnd() - 0.5) * 44, z = (rnd() - 0.5) * 30;
    o.position.set(x, groundY(x, z) + 0.06, z); o.rotation.set(-Math.PI / 2 + (rnd() - 0.5) * 0.5, 0, rnd() * 6.28); o.scale.setScalar(0.28 + rnd() * 0.14); o.updateMatrix();
    carpet.setMatrixAt(k, o.matrix); carpet.setColorAt(k, c.set(COLS[Math.floor(rnd() * COLS.length)]).offsetHSL(0, -0.1, -0.05)); }
  carpet.receiveShadow = true; scene.add(carpet);
  // leaves letting go: each one drifts down from a crown, rocking and spinning, rests on the ground a while, then fades away
  const DN = near.length ? (env.lite ? 140 : 420) : 0, drift = new THREE.InstancedMesh(geo, mat, DN), L = [];
  for (let i = 0; i < DN; i++) { const [p, s] = near[i % near.length]; L.push({ p, s, t0: rnd() * 14, dur: 9 + rnd() * 6, a: rnd() * 6.28, d: rnd(), sp: 0.6 + rnd() * 0.8, sz: 0.32 + rnd() * 0.12 });
    drift.setColorAt(i, c.set(COLS[Math.floor(rnd() * COLS.length)])); }
  drift.frustumCulled = false; drift.castShadow = true; scene.add(drift);
  // quiet flakes: the old orange dots are replaced by the real leaves
  scene.traverse(n => { if (n.isPoints && n.material.size !== undefined && n.geometry.attributes.position.count === 900) n.geometry.setDrawRange(0, 0); });
  // clumps of little brown mushrooms at the foot of some trees
  const capM = new THREE.MeshStandardMaterial({ color: '#9a5a32', roughness: 0.6 }), stemM = new THREE.MeshStandardMaterial({ color: '#efe4cc', roughness: 0.8 });
  const capG = new THREE.SphereGeometry(0.5, 14, 8, 0, 6.29, 0, 1.6), stemG = new THREE.CylinderGeometry(0.12, 0.16, 1, 8);
  near.slice(0, 14).forEach(([p, s], j) => { for (let i = 0; i < 5; i++) { const a = rnd() * 6.28, d = 0.6 * s + rnd() * 0.6, x = p.x + Math.cos(a) * d, z = p.z + Math.sin(a) * d, h = 0.1 + rnd() * 0.12, y = groundY(x, z);
    const st = new THREE.Mesh(stemG, stemM); st.scale.set(h * 0.8, h, h * 0.8); st.position.set(x, y + h / 2, z); const cp = new THREE.Mesh(capG, capM); cp.scale.set(h * 1.3, h * 0.6, h * 1.3); cp.position.set(x, y + h * 0.95, z); cp.rotation.set((rnd() - 0.5) * 0.4, 0, (rnd() - 0.5) * 0.4); scene.add(st, cp); } });
  if (!near.length) return;
  tickers.add(t => {
    for (let i = 0; i < DN; i++) { const q = L[i], life = ((t + q.t0 * q.dur) % (q.dur + 4)) / q.dur;   // 0..1 falling, 1..1.4 resting
      const fall = Math.min(1, life), h0 = 3.6 * q.s, ang = q.a + fall * 1.2, rad = (0.6 + q.d * 1.6) * q.s + fall * 1.2;
      const x = q.p.x + Math.cos(ang) * rad + Math.sin(t * q.sp + i) * 0.5 * fall, z = q.p.z + Math.sin(ang) * rad, gy = groundY(x, z) + 0.07;
      const y = THREE.MathUtils.lerp(q.p.y + h0 * (0.7 + q.d * 0.4), gy, fall * fall * (3 - 2 * fall)) + (fall < 1 ? Math.sin(t * 2.3 * q.sp + i) * 0.15 : 0);
      o.position.set(x, y, z);
      if (fall < 1) o.rotation.set(Math.sin(t * 2.1 * q.sp + i) * 0.9, t * q.sp * 1.5 + i, Math.cos(t * 1.7 * q.sp + i) * 0.7); else o.rotation.set(-Math.PI / 2, 0, q.a);
      o.scale.setScalar(q.sz * (life > 1.3 ? Math.max(0, (1.4 - life) * 10) : 1)); o.updateMatrix(); drift.setMatrixAt(i, o.matrix); }
    drift.instanceMatrix.needsUpdate = true;
  });
}
