// Gino's duck friend in the 3D world: a Blender-made mallard (models/duck.glb) with his own little life.
// His mind lives on the server (gino/duck.py): a few times a day he decides what he feels like doing (follow Gino,
// swim, hop on Gino's back, nap next to him...). Here those wishes become movement, every frame, around wherever Gino
// happens to be. He also shows the newest thing he or Gino said in a speech bubble for a few seconds.
import * as THREE from 'three';

const BACK = new THREE.Vector3(-0.32, 1.13, 0);   // where he sits on Gino's back, in Gino's body space
const FOLLOW = new THREE.Vector3(-2.1, 0, 0.9);   // where he likes to be when following: behind Gino and a bit to the side
const BESIDE = new THREE.Vector3(-0.2, 0, 1.45);  // snuggled up next to him
const SWIM_BY = new THREE.Vector3(0.55, 0, 0.92);  // paddling alongside him in the pond
const WALK = 1.2, FLY = 4.2;                      // metres a second: waddling, and flying to catch up
const BUSY = new Set(['roll', 'hops', 'dance', 'zoom', 'stretch']);   // Gino moves too much for a passenger
const v1 = new THREE.Vector3(), v2 = new THREE.Vector3();
const turnTo = (obj, dx, dz, k) => { let d = Math.atan2(-dz, dx) - obj.rotation.y; d = Math.atan2(Math.sin(d), Math.cos(d)); obj.rotation.y += d * k; };

let loader = null;
async function loadModel() {
  if (!loader) { const { GLTFLoader } = await import('three/addons/loaders/GLTFLoader.js'); loader = new GLTFLoader(); }
  return loader.loadAsync('/static/models/duck.glb');
}

// a speech bubble that stays the same size on screen however far away the camera is
function bubble() {
  const c = document.createElement('canvas'); c.width = 640; c.height = 200;
  const t = new THREE.CanvasTexture(c); t.colorSpace = THREE.SRGBColorSpace;
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: t, transparent: true, depthTest: false, depthWrite: false, sizeAttenuation: false }));
  s.renderOrder = 50; s.visible = false; s.center.set(0.5, 0); s.userData.noAO = true;
  s.userData.say = (text, who) => {
    const x = c.getContext('2d'); x.clearRect(0, 0, 640, 200);
    x.font = '600 30px system-ui, -apple-system, Segoe UI, sans-serif';
    const words = String(text).split(/\s+/), lines = []; let line = '';
    for (const w of words) { const tryL = line ? line + ' ' + w : w; if (x.measureText(tryL).width > 560 && line) { lines.push(line); line = w; } else line = tryL; }
    if (line) lines.push(line);
    const shown = lines.slice(0, 3); if (lines.length > 3) shown[2] = shown[2].replace(/\s*\S*$/, '') + '…';
    const h = 34 + shown.length * 38, w = Math.min(600, Math.max(...shown.map(l => x.measureText(l).width)) + 48), x0 = (640 - w) / 2, y0 = 170 - h;
    x.fillStyle = who === 'duck' ? 'rgba(255,253,240,.95)' : 'rgba(255,246,236,.95)'; x.strokeStyle = who === 'duck' ? '#3f7d4e' : '#9a6a3f'; x.lineWidth = 4;
    x.beginPath(); x.roundRect(x0, y0, w, h, 26); x.moveTo(300, 168); x.lineTo(320, 196); x.lineTo(338, 168); x.fill(); x.stroke();
    x.fillStyle = x.strokeStyle; x.beginPath(); x.roundRect(x0 + 3, 166, w - 6, 4, 2); x.fill();   // hide the seam under the little tail
    x.fillStyle = '#2b2a28'; x.textAlign = 'center'; x.textBaseline = 'middle';
    shown.forEach((l, i) => x.fillText(l, 320, y0 + 36 + i * 38));
    t.needsUpdate = true; s.visible = true; s.userData.pop = 1;
  };
  return s;
}

export function createDuck({ scene, gino, G, ground, lite = false, roam = true }) {
  const group = new THREE.Group(); group.visible = false; group.userData.isDuck = true; scene.add(group);
  const say = bubble(); scene.add(say);
  const ginoSay = bubble(); scene.add(ginoSay);
  let mixer = null, acts = {}, clip = '', ready = false, model = null;
  let info = { activity: 'follow_gino', name: '', doing: '' }, ponds = [], asleep = false;
  let mode = 'arrive', target = new THREE.Vector3(), wanderAt = 0, riding = false, hop = null, flying = 0, flapAt = 0, quack = 0;
  const queue = []; let shownId = 0, bubbleUntil = 0, speaker = null, first = true;

  loadModel().then(gltf => {
    model = gltf.scene; group.add(model);
    model.traverse(o => {
      if (!o.isMesh) return; o.castShadow = true; o.receiveShadow = true; o.frustumCulled = false; o.userData.isDuck = true;
      if (o.material?.name === 'DuckFeathers') { const b = o.material; o.material = lite ? new THREE.MeshStandardMaterial({ map: b.map, normalMap: b.normalMap, roughness: 0.65 })
        : new THREE.MeshPhysicalMaterial({ map: b.map, normalMap: b.normalMap, roughness: 0.62, sheen: 0.35, sheenRoughness: 0.4, sheenColor: new THREE.Color('#e8f0e0') }); }
    });
    mixer = new THREE.AnimationMixer(model);
    for (const a of gltf.animations) acts[a.name] = mixer.clipAction(a);
    play('idle', 0);
    // he arrives next to Gino
    const p = gino.position; group.position.set(p.x - 2, ground(p.x - 2, p.z + 1.5), p.z + 1.5); target.copy(group.position);
    ready = group.visible = true;
  }).catch(e => console.warn('duck: not loaded', e));

  function play(name, fade = 0.35, speed = 1) {
    const a = acts[name]; if (!a) return;
    a.timeScale = speed;
    if (clip === name) return;
    const old = acts[clip]; a.reset().setEffectiveWeight(1).play();
    if (old) old.crossFadeTo(a, fade, false); clip = name;
  }

  const pondNear = () => { let best = null, bd = 1e9; for (const o of ponds) { if (o.userData.carried) continue; const d = o.position.distanceTo(group.position); if (d < bd) { bd = d; best = o; } } return best; };
  const inWater = () => ponds.find(o => !o.userData.carried && Math.hypot(o.position.x - group.position.x, o.position.z - group.position.z) < 1.25 * o.scale.x);
  const ginoInPond = () => ponds.some(o => !o.userData.carried && Math.hypot(o.position.x - gino.position.x, o.position.z - gino.position.z) < 1.3 * o.scale.x);
  const ginoLocal = (v, out) => out.copy(v).applyAxisAngle(THREE.Object3D.DEFAULT_UP, gino.rotation.y).add(gino.position);

  function getOff() {   // hop down from Gino's back onto the grass beside him
    if (!riding) return;
    scene.attach(group); riding = false;
    ginoLocal(BESIDE, v1); group.position.set(v1.x, ground(v1.x, v1.z), v1.z); group.rotation.set(0, gino.rotation.y, 0);
  }

  function update(s, pondList) {
    ponds = pondList || []; asleep = !!s.asleep;
    if (!s.duck) { group.visible = say.visible = false; getOff(); return; }
    info = s.duck; group.visible = ready;
    for (const l of s.duck.said || []) {
      if (l.id <= shownId) continue;
      shownId = l.id;
      if (first && Date.now() / 1000 - l.ts > 120) continue;   // just opened the page: don't replay old news
      queue.push(l);
    }
    first = false;
  }

  function wish(c) {
    // what he does right now: his own wish from the server, adjusted to what Gino is up to
    if (!roam) return info.activity === 'sit_on_gino' || info.activity === 'nap_by_gino' && asleep ? 'ride' : 'beside';
    if (asleep) return info.activity === 'sit_on_gino' ? 'ride' : 'nap';
    const a = info.activity;
    if (a === 'sit_on_gino') return BUSY.has(c) ? 'follow' : 'ride';
    if (a === 'snuggle' || a === 'nap_by_gino') return 'beside';
    if (a === 'swim' || a === 'dabble') return ponds.length ? a : 'follow';
    if (a === 'wander') return 'wander';
    if (a === 'preen' || a === 'flap') return a;
    return ginoInPond() && ponds.length ? 'swim' : 'follow';
  }

  function tick(t, dt, c = 'idle') {
    if (!ready || !group.visible) return;
    mixer.update(dt);
    // speech bubbles: one line at a time, above whoever said it
    if (t > bubbleUntil && queue.length) { const l = queue.shift(); speaker = l.who; (l.who === 'duck' ? say : ginoSay).userData.say(l.text, l.who); bubbleUntil = t + 4 + Math.min(6, l.text.length / 18); (l.who === 'duck' ? ginoSay : say).visible = false; }
    if (t > bubbleUntil && speaker) { say.visible = ginoSay.visible = false; speaker = null; }
    for (const b of [say, ginoSay]) { if (!b.visible) continue; b.userData.pop = Math.max(0, (b.userData.pop || 0) - dt * 3); const k = 1 + Math.sin(b.userData.pop * Math.PI) * 0.12; b.scale.set(0.36 * k, 0.1125 * k, 1); }
    group.getWorldPosition(v1); say.position.set(v1.x, v1.y + (riding ? 1.45 : 1.0), v1.z);
    ginoSay.position.set(gino.position.x, gino.position.y + 2.5, gino.position.z);
    quack = Math.max(0, quack - dt);

    const want = wish(c);
    if (want !== mode) { if (mode === 'ride' && want !== 'ride') getOff(); mode = want; wanderAt = 0; hop = null; }

    if (mode === 'ride' || mode === 'nap' && riding) {
      if (riding) { play(asleep ? 'sleep' : quack > 0 ? 'flap' : 'sit', 0.4); return; }
      // waddle up to him, then hop on
      if (!hop) {
        v1.copy(gino.position); const d = Math.hypot(v1.x - group.position.x, v1.z - group.position.z);
        if (d > 1.6) { target.copy(v1); return move(dt, t, 0.9); }
        G.body.updateWorldMatrix(true, false); const to = G.body.localToWorld(v2.copy(BACK));
        hop = { k: 0, from: group.position.clone(), to: to.clone() };
      }
      hop.k = Math.min(1, hop.k + dt * 1.6); play('flap', 0.15, 1.3);
      G.body.updateWorldMatrix(true, false); hop.to.copy(G.body.localToWorld(v2.copy(BACK)));
      group.position.lerpVectors(hop.from, hop.to, hop.k); group.position.y += Math.sin(hop.k * Math.PI) * 0.7;
      turnTo(group, hop.to.x - hop.from.x, hop.to.z - hop.from.z, Math.min(1, dt * 8));
      if (hop.k >= 1) { G.body.attach(group); group.position.copy(BACK); group.rotation.set(0, 0, 0); riding = true; hop = null; }
      return;
    }
    if (mode === 'beside' || mode === 'nap') {
      ginoLocal(BESIDE, target);
      if (!move(dt, t, 0.35)) { play(mode === 'nap' ? 'sleep' : quack > 0 ? 'flap' : 'sit', 0.5); turnTo(group, Math.cos(gino.rotation.y), -Math.sin(gino.rotation.y), Math.min(1, dt * 2)); }
      return;
    }
    if (mode === 'swim' || mode === 'dabble') {
      const p = (ginoInPond() && mode === 'swim' ? ponds.find(o => Math.hypot(o.position.x - gino.position.x, o.position.z - gino.position.z) < 1.3 * o.scale.x) : null) || pondNear();
      if (!p) { mode = 'follow'; return; }
      const r = 0.75 * p.scale.x, a = t * 0.38 + Math.PI;   // round the pond
      if (mode === 'dabble') target.set(p.position.x + 0.55 * p.scale.x, 0, p.position.z + 0.3 * p.scale.x);
      else if (ginoInPond()) ginoLocal(SWIM_BY, target);   // Gino fills most of the pond: paddle alongside him
      else target.set(p.position.x + Math.cos(-a) * r, 0, p.position.z + Math.sin(-a) * r);
      if (!move(dt, t, 0.15, true) && mode === 'dabble' && inWater()) play('dabble', 0.4);
      return;
    }
    if (mode === 'wander') {
      if (t > wanderAt || group.position.distanceTo(gino.position) > 9) {
        const a = Math.random() * 6.283, r = 2 + Math.random() * 4;
        target.set(THREE.MathUtils.clamp(gino.position.x + Math.cos(a) * r, -16, 16), 0, THREE.MathUtils.clamp(gino.position.z + Math.sin(a) * r, -10, 10)); wanderAt = t + 7 + Math.random() * 9;
      }
      if (!move(dt, t, 0.2)) play(Math.sin(t * 0.3) > 0.6 ? 'dabble' : 'idle', 0.5);
      return;
    }
    if (mode === 'preen' || mode === 'flap') {   // near Gino, doing duck things
      ginoLocal(FOLLOW, target);
      if (!move(dt, t, 1.2)) { if (mode === 'flap' && t > flapAt) { quack = 0.9; flapAt = t + 5 + Math.random() * 5; } play(quack > 0 ? 'flap' : 'idle', 0.3); }
      return;
    }
    // follow: tag along behind him
    ginoLocal(FOLLOW, target);
    if (!move(dt, t, 0.8)) { play('idle', 0.5); turnTo(group, gino.position.x - group.position.x, gino.position.z - group.position.z, Math.min(1, dt * 3)); }
  }

  // walk, swim or fly towards target; returns false once he's there
  function move(dt, t, near, swimming = false) {
    if (riding) getOff();
    const dx = target.x - group.position.x, dz = target.z - group.position.z, d = Math.hypot(dx, dz);
    const water = inWater(), gy = ground(group.position.x, group.position.z) + (water ? 0.08 * water.scale.x - 0.06 : 0);
    if (d > 9 && !water) flying = 1; else if (d < 2.5) flying = Math.max(0, flying - dt * 1.5);
    const air = flying > 0 ? Math.sin(Math.min(1, flying) * Math.PI / 2) * 1.6 : 0;
    group.position.y += (gy + air - group.position.y) * Math.min(1, dt * 5);
    if (d <= near) { flying = 0; if (water) play('swim', 0.4, 0.6); return false; }
    const speed = flying > 0 ? FLY : water ? 0.9 : Math.min(2.6, WALK + d * 0.15);
    const step = Math.min(d, speed * dt); group.position.x += dx / d * step; group.position.z += dz / d * step;
    turnTo(group, dx, dz, Math.min(1, dt * 6));
    play(flying > 0 ? 'flap' : water ? 'swim' : 'walk', 0.25, flying > 0 ? 1.4 : water ? 1 : speed / WALK * 1.4);
    return true;
  }

  return {
    group, update, tick,
    get riding() { return riding; },
    get label() { return `🦆 ${info.name || "Gino's duck friend"}${info.doing ? ' · ' + info.doing : ''}`; },
    poke() { quack = 1.2; },   // clicked: a happy flap
  };
}
