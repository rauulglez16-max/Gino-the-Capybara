// Gino's meadow, hand-drawn as a 2D cartoon: the sky for every hour (dawn, day, sunset, a starry night), the
// season (snow, spring green, cherry blossom, summer, autumn leaves), the weather, and each of his real things in its
// real spot. Thinner, softer lines and calmer colours than Gino himself, the way TV cartoons draw backgrounds, so he
// stands out. Used by cartoon.html.
(() => {
const LINE = '#3a2a2e';
// his meadow is a grid of 16 x 10 squares (row 0 at the back, row 9 at the front), each CELL wide. Everything is a flat
// cut-out standing up in a real 3D layout, seen through a simple camera (cartoon.html), so things further away are
// smaller and close-ups see the sky behind him.
const COLS = 16, ROWS = 10, CELL = 210;
const world = (x, y) => ({ X: (x - (COLS - 1) / 2) * CELL, Z: y * CELL });

let SW = 5;   // line width in the current drawing's own units (set so lines are ~4-5 px on screen)
// the line style, plus any extra attributes (an extra stroke or stroke-width replaces the usual one)
const L = (x = '') => (/(^|\s)stroke=/.test(x) ? '' : `stroke="${LINE}" `) + (/stroke-width=/.test(x) ? '' : `stroke-width="${SW}" `) + `stroke-linejoin="round" stroke-linecap="round" ${x}`;
const P = (d, f, x = '') => `<path d="${d}" fill="${f}" ${L(x)}/>`;
const E = (cx, cy, rx, ry, f, x = '') => `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="${f}" ${L(x)}/>`;
const R = (x, y, w, h, f, r = 0, xx = '') => `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${f}" ${L(xx)}/>`;
const C = (cx, cy, r, f, x = '') => `<circle cx="${cx}" cy="${cy}" r="${r}" fill="${f}" ${L(x)}/>`;
const F2 = (d, f) => `<path d="${d}" fill="${f}"/>`;
const T = (x, y, size, text) => `<text x="${x}" y="${y}" font-size="${size}" text-anchor="middle" dominant-baseline="central" font-family="Noto Color Emoji, Apple Color Emoji, Segoe UI Emoji, sans-serif">${text}</text>`;
const esc = s => String(s || '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[c]);
const lerp = (a, b, k) => a + (b - a) * k;
const clamp01 = v => Math.max(0, Math.min(1, v));
function rng(seed) { let s = seed >>> 0 || 1; return () => (s = (s * 1664525 + 1013904223) >>> 0) / 4294967296; }
function mix(c1, c2, k) {
  const a = parseInt(c1.slice(1), 16), b = parseInt(c2.slice(1), 16);
  const ch = sh => Math.round(lerp((a >> sh) & 255, (b >> sh) & 255, k));
  return '#' + ((1 << 24) + (ch(16) << 16) + (ch(8) << 8) + ch(0)).toString(16).slice(1);
}

// ------------------------------------------------------------------ the time of year
const SEASONS = {
  winter:    { ground: '#f4f8fd', groundS: '#d5e2f1', hill1: '#e9f2fb', hill2: '#d6e4f3', mount: '#a9b9e6', leaf: ['#36885a', '#3f9a5c'], snow: true, path: '#c9d3e0', flowers: false },
  spring:    { ground: '#8fd16a', groundS: '#78bd56', hill1: '#a5dc7e', hill2: '#86c96a', mount: '#9fb6e0', leaf: ['#4cae4c', '#62c25a'], path: '#d9c09a', flowers: true },
  sakura:    { ground: '#97d272', groundS: '#80c05e', hill1: '#acdd84', hill2: '#8fcd70', mount: '#b3b8e6', leaf: ['#ffb7d0', '#ff9fc2'], blossom: true, path: '#dcc39e', flowers: true },
  summer:    { ground: '#7fcb55', groundS: '#69b746', hill1: '#97d867', hill2: '#7cc455', mount: '#8fb0de', leaf: ['#3d9e45', '#4fb24f'], path: '#e0c592', flowers: true },
  autumn:    { ground: '#bcc35a', groundS: '#a3ab49', hill1: '#d2b85e', hill2: '#c19a4c', mount: '#a7a7d6', leaf: ['#f08a2c', '#e05a2e'], path: '#d6b48a', flowers: false },
};
const pal = (season, look) => SEASONS[look === 'sakura' ? 'sakura' : season] || SEASONS.summer;

// ------------------------------------------------------------------ the sky, hour by hour
//   [hour, top, middle, bottom, how dark the world is (0..1)]
const SKY = [[0, '#0d1238', '#1d2a63', '#2f3d7a', 0.62], [4.8, '#0d1238', '#1d2a63', '#2f3d7a', 0.62],
  [6.2, '#5a6cc0', '#e9a7b6', '#ffd29a', 0.25], [8, '#7ec3ef', '#bfe3f6', '#f3e9f2', 0], [16.5, '#7ec3ef', '#bfe3f6', '#f3e9f2', 0],
  [18.4, '#5d63b8', '#f39a8a', '#ffc37a', 0.2], [20.2, '#141a4a', '#2a3577', '#47448a', 0.55], [24, '#0d1238', '#1d2a63', '#2f3d7a', 0.62]];
function skyAt(h, grey) {
  h = ((h % 24) + 24) % 24;
  let i = 0; while (i < SKY.length - 2 && SKY[i + 1][0] <= h) i++;
  const a = SKY[i], b = SKY[i + 1], k = clamp01((h - a[0]) / (b[0] - a[0] || 1));
  let c = [1, 2, 3].map(j => mix(a[j], b[j], k));
  if (grey) c = c.map(x => mix(x, '#9aa3b5', 0.55 * grey));
  return { top: c[0], mid: c[1], bot: c[2], dark: lerp(a[4], b[4], k) };
}

// the backdrop: drawn in screen space with a little sideways drift (parallax) as the camera moves
function backdrop(v) {
  const { W, H, hour, t, pal: p, weather } = v, cam = v.cam;
  const grey = weather === 'rain' || weather === 'snow' || weather === 'cloudy' || weather === 'fog' ? (weather === 'cloudy' ? 0.6 : 0.85) : 0;
  const sky = skyAt(hour, grey);
  SW = 5;
  // where the horizon is on screen, so the hills line up with the meadow
  const hz = v.horizon;
  let s = `<defs><linearGradient id="sky" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${sky.top}"/><stop offset="0.6" stop-color="${sky.mid}"/><stop offset="1" stop-color="${sky.bot}"/></linearGradient>
    <radialGradient id="glow" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#fff3b0" stop-opacity="0.9"/><stop offset="1" stop-color="#fff3b0" stop-opacity="0"/></radialGradient></defs>`;
  s += `<rect x="-10" y="-10" width="${W + 20}" height="${H + 20}" fill="url(#sky)"/>`;
  const night = sky.dark > 0.35, px = -cam.X * 0.6;   // px: how far the camera has moved sideways, in screen px
  const sk = W / 1080;   // drawn for a 1080-wide screen, scaled to the real one
  s += `<g transform="scale(${sk})">`;
  const top = Math.min(hz / sk, 1920);   // the sky's height on a 1080-wide screen
  if (night) {   // stars and the moon
    const r = rng(7);
    for (let i = 0; i < 70; i++) { const x = ((r() * 1300 + px * 0.03) % 1300 + 1300) % 1300 - 110, y = r() * top * 0.85, tw = 0.5 + 0.5 * Math.sin(t * 2 + i);
      s += `<circle cx="${x}" cy="${y}" r="${1.6 + r() * 3}" fill="#fff8d8" opacity="${(sky.dark - 0.3) * 2 * (0.5 + 0.5 * tw)}"/>`; }
    s += `<circle cx="${780 + px * 0.02}" cy="${top * 0.22}" r="120" fill="url(#glow)" opacity="0.5"/>` + C(780 + px * 0.02, top * 0.22, 64, '#fff6d6') + `<circle cx="${806 + px * 0.02}" cy="${top * 0.22 - 14}" r="54" fill="${sky.top}"/>`;
  } else if (!grey || grey < 0.7) {   // the sun, low at dawn and dusk, high at midday
    const h = ((hour % 24) + 24) % 24, k = clamp01((h - 6) / 13), sy = top * (0.75 - Math.sin(k * Math.PI) * 0.55);
    const sx = 200 + k * 700 + px * 0.02;
    s += `<circle cx="${sx}" cy="${sy}" r="170" fill="url(#glow)"/>` + C(sx, sy, 78, sky.dark > 0.1 ? '#ffd08a' : '#fff4b8');
  }
  // clouds drifting by
  const cl = (x, y, k, c) => P(`M${x} ${y} q0 -${40 * k} ${45 * k} -${40 * k} q${15 * k} -${45 * k} ${70 * k} -${35 * k} q${45 * k} -${25 * k} ${80 * k} ${15 * k} q${50 * k} 0 ${45 * k} ${60 * k} z`, c);
  const cc = night ? '#4a5590' : grey ? '#e4e8ef' : '#ffffff';
  const wrapX = x => ((x % 1400) + 1400) % 1400 - 250;
  const n = grey ? 6 : 3;
  for (let i = 0; i < n; i++) s += cl(wrapX(80 + i * 470 + t * (10 + i * 3) + px * 0.05), top * (0.18 + (i % 3) * 0.17), 1.4 - (i % 3) * 0.25, cc);
  s += `</g>`;
  // far mountains and hills (they slide sideways slower than the meadow, so it feels deep)
  const hill = (shift, y0, amp, seed, fill, snowcap) => {
    const r = rng(seed); let d = `M-200 ${H + 10} L-200 ${y0}`;
    const off = ((px * shift) % 600 + 600) % 600;
    for (let x = -200 - off; x < W + 800; x += 300) d += ` Q${x + 150} ${y0 - amp * (0.5 + r())} ${x + 300} ${y0 - amp * 0.3 * r()}`;
    d += ` L${W + 800} ${H + 10} Z`;
    return P(d, fill) + (snowcap ? '' : '');
  };
  // mountains with snowy tops
  const r = rng(3), mOff = ((px * 0.12) % 520 + 520) % 520;
  let m = '';
  for (let x = -520 - mOff; x < W + 520; x += 260) {
    const peak = hz - (190 + r() * 200) * sk, w = (240 + r() * 120) * sk;
    m += P(`M${x - w} ${hz + 40} L${x} ${peak} L${x + w} ${hz + 40} Z`, p.mount);
    const cap = 0.28;
    m += P(`M${x - w * cap} ${peak + (hz + 40 - peak) * cap} L${x} ${peak} L${x + w * cap} ${peak + (hz + 40 - peak) * cap} L${x + w * cap * 0.4} ${peak + (hz + 40 - peak) * cap * 0.75} L${x} ${peak + (hz + 40 - peak) * cap * 1.05} L${x - w * cap * 0.4} ${peak + (hz + 40 - peak) * cap * 0.7} Z`, '#ffffff');
  }
  s += m;
  s += hill(0.25, hz - 60 * sk, 120 * sk, 11, p.hill2);
  s += hill(0.45, hz + 10 * sk, 70 * sk, 12, p.hill1);
  return { svg: s, sky };
}

// ------------------------------------------------------------------ his things, drawn
// Each is drawn standing on (0, 0), about 200 wide for a thing of size 1; `r` is a steady random for this thing.
const leaves = (p, r) => p.leaf[Math.floor(r() * p.leaf.length)];
const snowTop = (p, d) => p.snow ? P(d, '#ffffff') : '';
const glowAt = [];   // lights to draw on top at night: [x, y, radius]

const PROPS = {
  house(o, p, r, v) {
    const wall = o.color || '#f2c07e';
    let s = R(-150, -230, 300, 230, wall);
    s += P('M-185 -215 L0 -360 L185 -215 Q0 -240 -185 -215 Z', '#d45a4c');
    if (p.snow) s += P('M-185 -215 Q0 -240 185 -215 Q170 -250 0 -352 Q-170 -250 -185 -215 Z', '#ffffff');
    s += R(90, -340, 40, 80, '#b77a5c');
    s += P('M-38 0 L-38 -92 Q0 -132 38 -92 L38 0 Z', '#7d4b31');
    const win = v.night ? '#ffd86b' : '#ffe7a1';
    s += R(-125, -170, 60, 54, win, 8) + R(65, -170, 60, 54, win, 8);
    s += `<path d="M-95 -170 V-116 M-125 -143 H-65 M95 -170 V-116 M65 -143 H125" stroke="${LINE}" stroke-width="${SW * 0.7}"/>`;
    if (v.night) glowAt.push([-95, -143, 90], [95, -143, 90]);
    if (v.look === 'christmas') {   // Christmas lights along the roof, blinking
      const bulbs = ['#ff5a5a', '#ffd23f', '#4fc3f7', '#7ee081'];
      for (let i = 0; i < 9; i++) { const x = -165 + i * 41, y = -222 + Math.sin(i / 8 * Math.PI) * 10, on = (Math.floor(v.t * 3) + i) % 2;
        s += `<circle cx="${x}" cy="${y}" r="10" fill="${bulbs[i % 4]}" opacity="${on ? 1 : 0.45}" stroke="${LINE}" stroke-width="${SW * 0.6}"/>`;
        if (v.night && on) glowAt.push([x, y, 26]); }
      s += C(0, -110, 26, 'none', `stroke="#2f8f4e" stroke-width="${SW * 2.4}"`) + `<circle cx="0" cy="-86" r="7" fill="#e3343f"/>`;   // a wreath on the door
    }
    for (let i = 0; i < 3; i++) { const k = (v.t * 0.35 + i / 3) % 1; s += `<circle cx="${110 + k * 40}" cy="${-350 - k * 150}" r="${12 + k * 22}" fill="#ffffff" opacity="${(1 - k) * 0.9}" ${L()}/>`; }
    return s;
  },
  tent(o, p) { return P('M-150 0 L0 -230 L150 0 Z', o.color || '#ef8a4c') + P('M-40 0 L0 -150 L40 0 Z', '#7d4b31') + snowTop(p, 'M-50 -150 L0 -230 L50 -150 Q0 -140 -50 -150 Z'); },
  pond(o, p, r, v) {
    let s = E(0, -10, 190, 60, v.night ? '#3f6aa0' : '#7cc7ef') + E(0, -6, 150, 40, v.night ? '#5582b8' : '#a3dcf6', 'stroke="none"');
    for (let i = 0; i < 3; i++) { const k = (v.t * 0.4 + i / 3) % 1; s += `<ellipse cx="${-60 + i * 60}" cy="${-10 + (i % 2) * 12}" rx="${20 + k * 50}" ry="${6 + k * 14}" fill="none" stroke="#ffffff" stroke-width="${SW * 0.8}" opacity="${1 - k}"/>`; }
    s += E(-120, -28, 26, 10, '#5fae4c') + E(140, 6, 22, 9, '#5fae4c');   // lily pads
    return s;
  },
  fountain(o) { return E(0, -20, 120, 36, '#cfd5de') + R(-24, -150, 48, 130, '#d9dee6') + E(0, -150, 60, 18, '#cfd5de') + P('M0 -160 Q-40 -220 -70 -150 M0 -160 Q40 -220 70 -150', 'none', 'stroke="#7cc7ef"') + E(0, -24, 96, 24, '#8fd0f2', 'stroke="none"'); },
  well() { return R(-80, -110, 160, 110, '#b9b0a4', 10) + `<path d="M-70 -110 V-230 M70 -110 V-230" stroke="${LINE}" stroke-width="${SW * 3}"/>` + P('M-110 -220 L0 -290 L110 -220 Z', '#d45a4c') + R(-10, -200, 20, 50, '#8a5a3c'); },
  garden(o, p) {
    let s = R(-160, -50, 320, 50, '#8a5a3c', 14);
    for (let i = 0; i < 5; i++) { const x = -128 + i * 64; s += p.snow ? E(x, -54, 26, 12, '#ffffff') : P(`M${x} -50 Q${x - 26} -110 ${x - 6} -120 Q${x} -90 ${x} -50 Q${x + 6} -100 ${x + 26} -112 Q${x + 22} -70 ${x} -50 Z`, '#5fbf4a'); }
    return s;
  },
  pumpkins() { let s = ''; for (const [x, k] of [[-80, 1], [40, 1.3], [120, 0.8]]) s += E(x, -42 * k, 56 * k, 42 * k, '#ff9a1f') + `<path d="M${x} ${-84 * k} q6 -20 18 -24" stroke="#3f8f3c" stroke-width="${SW * 1.6}" fill="none"/>`; return s; },
  tree(o, p, r) {
    const c = o.color || leaves(p, r);
    let s = R(-18, -140, 36, 140, '#8a5a3c');
    s += C(-60, -190, 80, c) + C(60, -200, 84, c) + C(0, -270, 96, c);
    if (p.snow) s += P('M-70 -330 Q0 -390 70 -330 Q0 -350 -70 -330 Z', '#fff');
    if (p.blossom) for (let i = 0; i < 8; i++) s += `<circle cx="${-80 + r() * 160}" cy="${-320 + r() * 180}" r="10" fill="#fff0f6"/>`;
    return s;
  },
  pine(o, p) {
    let s = R(-16, -40, 32, 50, '#8a5a3c');
    for (let i = 0; i < 3; i++) { const w = 120 - i * 30, y = -30 - i * 80;
      s += P(`M${-w} ${y} Q0 ${y - 170} ${w} ${y} Q0 ${y + 24} ${-w} ${y} Z`, i % 2 ? '#3f9a5c' : '#36885a');
      if (p.snow) s += P(`M${-w * 0.5} ${y - 66} Q0 ${y - 156} ${w * 0.5} ${y - 66} Q0 ${y - 54} ${-w * 0.5} ${y - 66} Z`, '#ffffff'); }
    return s;
  },
  bush(o, p, r) { const c = o.color || leaves(p, r); return C(-50, -50, 60, c) + C(40, -56, 64, c) + C(0, -96, 60, c) + (p.snow ? P('M-50 -140 Q0 -170 50 -140 Q0 -150 -50 -140 Z', '#fff') : ''); },
  flowers(o, p, r) {
    let s = '';
    for (let i = 0; i < 6; i++) { const x = -90 + i * 36, h = 40 + r() * 40, c = o.color || ['#ff6b8b', '#ffd23f', '#b48cff', '#ff9a4a'][i % 4];
      s += `<path d="M${x} 0 V${-h}" stroke="#3f8f3c" stroke-width="${SW * 1.2}"/>` + C(x, -h, 15, c) + `<circle cx="${x}" cy="${-h}" r="5" fill="#fff3a0"/>`; }
    return s;
  },
  mushroom(o) { return R(-26, -70, 52, 70, '#fff3e0', 16) + P('M-90 -60 Q0 -180 90 -60 Z', o.color || '#e3343f') + `<circle cx="-30" cy="-96" r="12" fill="#fff"/><circle cx="26" cy="-110" r="10" fill="#fff"/>`; },
  rock(o, p) { return P('M-110 0 Q-120 -80 -40 -100 Q40 -130 100 -60 Q120 -10 100 0 Z', '#aab0bb') + snowTop(p, 'M-50 -96 Q20 -130 80 -80 Q20 -96 -50 -96 Z'); },
  bed(o) { return R(-140, -60, 280, 50, '#8a5a3c', 10) + R(-130, -90, 260, 40, o.color || '#9ad0f5', 14) + R(-130, -100, 70, 34, '#fff', 14); },
  hammock(o) { return `<path d="M-150 0 V-170 M150 0 V-170" stroke="${LINE}" stroke-width="${SW * 3.2}"/>` + `<path d="M-150 0 V-170 M150 0 V-170" stroke="#8a5a3c" stroke-width="${SW * 2}"/>` + P('M-150 -150 Q0 -40 150 -150 Q0 -80 -150 -150 Z', o.color || '#e8414a'); },
  swing(o) { return P('M-130 0 L-100 -240 L100 -240 L130 0', 'none', `stroke-width="${SW * 2.2}"`) + `<path d="M-50 -240 V-80 M50 -240 V-80" stroke="${LINE}" stroke-width="${SW * 0.8}"/>` + R(-70, -86, 140, 18, o.color || '#c99a6b', 6); },
  bench(o, p) { return R(-130, -70, 260, 22, o.color || '#c99a6b', 6) + R(-130, -120, 260, 22, o.color || '#c99a6b', 6) + R(-110, -50, 20, 50, '#8a5a3c') + R(90, -50, 20, 50, '#8a5a3c') + (p.snow ? R(-126, -84, 252, 12, '#fff', 6, 'stroke="none"') : ''); },
  table() { return R(-120, -100, 240, 24, '#c99a6b', 6) + R(-100, -80, 20, 80, '#8a5a3c') + R(80, -80, 20, 80, '#8a5a3c'); },
  picnic() { return P('M-170 0 L-120 -60 L120 -60 L170 0 Z', '#f6f6f6') + `<path d="M-130 -30 H130 M-60 -60 L-80 0 M60 -60 L80 0" stroke="#e3343f" stroke-width="${SW * 2}"/>` + E(-40, -66, 36, 20, '#c47a3c') + C(60, -74, 18, '#e3343f'); },
  bookshelf(o) { let s = R(-100, -230, 200, 230, o.color || '#a5683f', 8); for (let i = 0; i < 3; i++) { s += R(-86, -214 + i * 70, 172, 58, '#6d4128', 4); for (let j = 0; j < 6; j++) s += R(-80 + j * 27, -206 + i * 70, 20, 50, ['#e8414a', '#4fc3f7', '#ffd23f', '#7ee081', '#b48cff', '#ff9a4a'][(i + j) % 6], 3); } return s; },
  easel(o) { return `<path d="M-70 0 L0 -260 L70 0 M0 -260 L0 0" stroke="${LINE}" stroke-width="${SW * 3}"/><path d="M-70 0 L0 -260 L70 0 M0 -260 L0 0" stroke="#b77a4c" stroke-width="${SW * 1.8}"/>` + R(-80, -230, 160, 130, '#fffaf0', 6) + P('M-60 -130 Q-20 -200 20 -150 Q50 -120 60 -190', 'none', `stroke="#e8414a" stroke-width="${SW * 2}"`) + C(-30, -190, 18, '#ffd23f', 'stroke="none"'); },
  gallery(o) { return R(-200, -260, 400, 260, '#f3eadb') + P('M-220 -260 L0 -340 L220 -260 Z', '#9a6b4a') + R(-150, -200, 100, 80, '#9ad0f5') + R(-20, -200, 80, 100, '#ffd8a0') + R(80, -200, 70, 70, '#c7a4ff') + P('M-40 0 L-40 -80 L40 -80 L40 0', '#7d4b31'); },
  statue(o) { return R(-60, -60, 120, 60, '#c9c9d1') + E(0, -120, 50, 60, '#d9d9e1') + C(0, -200, 36, '#d9d9e1'); },
  sign(o) { return R(-12, -140, 24, 140, '#8a5a3c') + R(-90, -200, 180, 80, '#d7a46c', 10); },
  capsule(o) { return R(-60, -110, 120, 110, '#9aa7b8', 20) + R(-60, -70, 120, 20, '#ffd23f', 4); },
  mailbox() { return R(-10, -120, 20, 120, '#8a5a3c') + P('M-50 -120 L-50 -170 Q0 -210 50 -170 L50 -120 Z', '#3e8ed0') + R(46, -190, 8, 40, '#e3343f'); },
  flag(o) { return R(-6, -260, 12, 260, '#ccc') + P('M6 -256 L120 -226 L6 -196 Z', o.color || '#e8414a'); },
  fence() { let s = ''; for (let i = 0; i < 4; i++) s += R(-130 + i * 80, -90, 22, 90, '#c99a6b', 6); return s + R(-140, -70, 280, 16, '#c99a6b', 6); },
  arch(o, p, r) { return P('M-120 0 L-120 -180 Q0 -300 120 -180 L120 0 L90 0 L90 -170 Q0 -260 -90 -170 L-90 0 Z', '#8a5a3c') + C(-90, -200, 20, leaves(p, r)) + C(60, -240, 22, leaves(p, r)); },
  lamp(o, p, r, v) {
    let s = R(-9, -230, 18, 230, '#4a4a5a') + P('M-30 -230 L30 -230 L22 -280 L-22 -280 Z', v.night ? '#ffe07a' : '#fff0b8') + P('M-36 -280 L0 -306 L36 -280 Z', '#4a4a5a');
    if (v.night) glowAt.push([0, -255, 110]);
    return s;
  },
  campfire(o, p, r, v) {
    let s = P('M-80 -10 L80 -30 M-80 -30 L80 -10', 'none', `stroke="#8a5a3c" stroke-width="${SW * 4}"`);
    const fl = Math.sin(v.t * 14) * 8, fl2 = Math.cos(v.t * 11) * 6;
    s += P(`M-50 -20 Q-60 -90 ${-10 + fl} -150 Q0 -100 20 -110 Q${40 + fl2} -150 30 -170 Q80 -90 50 -20 Z`, '#ff8a2a') + P(`M-24 -24 Q-26 -70 ${4 + fl2} -100 Q30 -60 24 -24 Z`, '#ffd23f', 'stroke="none"');
    glowAt.push([0, -70, v.night ? 200 : 90]);
    return s;
  },
  windmill(o, p, r, v) {
    let s = P('M-60 0 L-36 -260 L36 -260 L60 0 Z', o.color || '#f2e3c8') + P('M-50 -250 L0 -310 L50 -250 Z', '#d45a4c');
    const a = v.t * 60; s += `<g transform="translate(0 -250) rotate(${a})">`;
    for (let i = 0; i < 4; i++) s += `<g transform="rotate(${i * 90})">` + R(-14, -150, 28, 140, '#fff', 4) + `</g>`;
    return s + C(0, 0, 14, '#8a5a3c') + `</g>`;
  },
  boat(o) { return P('M-130 -40 L130 -40 L90 0 L-90 0 Z', o.color || '#c47a3c') + `<path d="M0 -40 V-200" stroke="${LINE}" stroke-width="${SW * 1.4}"/>` + P('M4 -196 L90 -60 L4 -60 Z', '#fff'); },
  snowman(o) { return C(0, -70, 70, '#fff') + C(0, -170, 48, '#fff') + `<circle cx="-16" cy="-178" r="6" fill="${LINE}"/><circle cx="16" cy="-178" r="6" fill="${LINE}"/>` + P('M0 -164 L40 -158 L0 -150 Z', '#ff9a1f') + R(-40, -230, 80, 14, LINE) + R(-26, -276, 52, 50, LINE); },
  telescope() { return `<path d="M-50 0 L0 -110 L50 0 M0 -110 L0 0" stroke="${LINE}" stroke-width="${SW * 1.6}"/>` + `<g transform="translate(0 -120) rotate(-30)">` + R(-90, -24, 180, 48, '#3e8ed0', 18) + R(80, -32, 30, 64, '#ffd23f', 6) + `</g>`; },
  piano(o) { return R(-140, -170, 280, 170, o.color || '#2a2a3a', 12) + R(-120, -110, 240, 34, '#fff', 4) + Array.from({ length: 7 }, (_, i) => R(-100 + i * 32, -110, 14, 20, '#2a2a3a', 2, 'stroke="none"')).join(''); },
  beehive() { return R(-10, -150, 20, 150, '#8a5a3c') + E(0, -200, 70, 60, '#ffc23f') + `<path d="M-64 -214 H64 M-66 -186 H66" stroke="${LINE}" stroke-width="${SW}"/>` + C(0, -170, 12, LINE); },
  mound(o, p, r) {
    if (p.snow) return P('M-130 0 Q-110 -80 -20 -90 Q60 -100 110 -40 Q130 -10 125 0 Z', '#ffffff') + F2('M30 -86 Q90 -80 115 -36 Q125 -12 122 0 L40 0 Q70 -40 30 -86 Z', '#dbe6f3');
    const c = leaves(p, r); return C(-50, -40, 50, c) + C(30, -46, 56, c) + C(-10, -76, 46, c);
  },
  path() { return ''; },   // paths and bridges are drawn flat on the ground, under everything
  bridge() { return ''; },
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
const FLAT = new Set(['path', 'bridge', 'pond']);   // lie on the ground: drawn before everything that stands up
const TALL = { house: 1.25, gallery: 1.2, windmill: 1.1, pine: 1.1, tree: 1.1 };
const SHADOW = { house: 1.5, gallery: 1.8, tent: 1.3, bench: 1.2, picnic: 1.4, flowers: 0.9, snowman: 0.7, pine: 1, tree: 1.1 };
const size = it => Math.max(0.4, Math.min(2.5, +it.size || 1));

// one of his things, drawn where it stands (at: where its foot is on screen, s: how big things are there). Something
// he invented that isn't one of the kinds above: its emoji on a little wooden sign (the 3D world floats it over a plinth).
function prop(it, v, line) {
  const kind = kindOf(it), r = rng((it.id || 1) * 7 + 3);
  const at = it.at || v.place(it.x, it.y);
  if (!at) return { svg: '', glows: [] };
  const k = at.s * size(it) * (TALL[kind] || 1) * 0.92 * (it.pop ?? 1);
  if (k <= 0.001) return { svg: '', glows: [] };
  SW = line / k;
  glowAt.length = 0;
  const color = /^#[0-9a-f]{6}$/i.test(it.color || '') ? it.color : null;
  const inner = kind ? PROPS[kind]({ color, name: it.name }, v.pal, r, v)
    : R(-10, -150, 20, 150, '#8a5a3c') + C(0, -190, 62, '#f7e7c6') + T(0, -188, 70, esc(it.emoji || '📦'));
  const flip = r() < 0.5 && !['house', 'gallery', 'piano', 'bookshelf'].includes(kind) ? -1 : 1;
  const glows = glowAt.map(([x, y, rr]) => ({ x: at.x + x * k * flip, y: at.y + y * k, r: rr * k }));
  const shadow = it.at || kind === 'lamp' || kind === 'mound' || kind === 'rock' ? '' : `<ellipse cx="0" cy="0" rx="${120 * (SHADOW[kind] || 1)}" ry="${Math.max(6, 120 * (SHADOW[kind] || 1) * (at.flat || 0.3))}" fill="rgba(40,50,90,0.16)"/>`;
  return { svg: `<g transform="translate(${at.x.toFixed(1)} ${at.y.toFixed(1)}) scale(${(k * flip).toFixed(4)} ${k.toFixed(4)})">${shadow}${inner}</g>`, glows };
}
// paths, bridges and the pond: flat on the ground, so squashed by how steeply the camera looks down at them
function flatThing(it, v, line) {
  const kind = kindOf(it), at = v.place(it.x, it.y);
  if (!at) return '';
  const k = at.s * size(it), q = at.flat;
  SW = line / k;
  const r = rng((it.id || 1) * 7 + 3);
  if (kind === 'path') { let s = ''; for (let i = 0; i < 6; i++) s += E(-90 + i * 36 + r() * 10, (r() - 0.5) * 120, 26, 26, v.pal.path); return `<g transform="translate(${at.x} ${at.y}) scale(${k} ${k * q})">${s}</g>`; }
  if (kind === 'bridge') return `<g transform="translate(${at.x} ${at.y}) scale(${k})">` + P('M-150 0 Q0 -90 150 0 L150 -24 Q0 -114 -150 -24 Z', '#b77a4c') + `<path d="M-130 -30 Q0 -120 130 -30" stroke="${LINE}" stroke-width="${SW}" fill="none"/></g>`;
  return `<g transform="translate(${at.x} ${at.y}) scale(${k} ${k * q})">` + E(0, 0, 190, 190, v.night ? '#3f6aa0' : '#7cc7ef') + E(0, 6, 150, 140, v.night ? '#5582b8' : '#a3dcf6', 'stroke="none"') +
    [0, 1, 2].map(i => { const kk = (v.t * 0.4 + i / 3) % 1; return `<ellipse cx="${-60 + i * 60}" cy="${(i % 2) * 40 - 20}" rx="${20 + kk * 50}" ry="${20 + kk * 50}" fill="none" stroke="#ffffff" stroke-width="${SW * 0.8}" opacity="${1 - kk}"/>`; }).join('') +
    E(-120, -60, 26, 26, '#5fae4c') + E(140, 40, 22, 22, '#5fae4c') + `</g>`;
}

// the whole picture for one frame. v: W, H, horizon (screen y), cam {X}, place(x, y) -> {x, y, s, flat, d} for a spot
// of the meadow (or null if it's behind the camera), hour, t, season, look, weather, items, actors
//   actors: [{d, svg}] (Gino, the duck...) drawn in among his things by how far away they are
function scene(v) {
  v.pal = pal(v.season, v.look);
  const back = backdrop(v);
  v.night = back.sky.dark > 0.35;
  const line = 4.2 * v.W / 1080;   // world lines, in screen px
  let s = back.svg;
  const p = v.pal, hz = v.horizon;
  // the ground
  SW = line;
  s += `<rect x="-10" y="${hz}" width="${v.W + 20}" height="${Math.max(0, v.H - hz + 10)}" fill="${p.ground}"/>`;
  s += `<path d="M-10 ${hz} H${v.W + 10}" stroke="${LINE}" stroke-width="${SW}"/>`;
  const r = rng(5);
  for (let i = 0; i < 90; i++) {   // soft patches on the ground (and flowers in spring and summer)
    const x = -8 + r() * 32, y = -4 + r() * 18, rad = 40 + r() * 90, at = v.place(x, y);
    if (!at || at.d < 150) continue;
    s += `<ellipse cx="${at.x}" cy="${at.y}" rx="${rad * at.s}" ry="${Math.max(1, rad * at.s * at.flat * 0.5)}" fill="${p.groundS}" opacity="0.8"/>`;
    if (p.flowers && i % 2) s += `<circle cx="${at.x + 60 * at.s}" cy="${at.y}" r="${7 * at.s}" fill="${['#fff', '#ffd23f', '#ff8fb0'][i % 3]}"/>`;
  }
  // little marks on the ground: snow drifts, pebbles and leaves, so it doesn't look empty
  for (let i = 0; i < 520; i++) {
    const x = -7 + r() * 30, y = -3 + r() * 20, kind = r(), at = v.place(x, y);
    if (!at || at.d < 120 || (at.s < 0.3 && i % 4) || at.x < -100 || at.x > v.W + 100 || at.y > v.H + 50) continue;
    const k = at.s, q = at.flat;
    if (kind < 0.5) s += `<path d="M${at.x - 34 * k} ${at.y} q${34 * k} ${-16 * k} ${68 * k} 0" fill="none" stroke="${LINE}" stroke-width="${Math.max(1, line * 0.55)}" opacity="0.28" stroke-linecap="round"/>`;
    else if (kind < 0.8) s += `<ellipse cx="${at.x}" cy="${at.y}" rx="${12 * k}" ry="${Math.max(1, 12 * k * Math.max(q, 0.45))}" fill="${p.pebble || '#b9c0cc'}" stroke="${LINE}" stroke-width="${Math.max(1, line * 0.5)}" opacity="0.8"/>`;
    else if (!p.snow) s += `<ellipse cx="${at.x}" cy="${at.y}" rx="${10 * k}" ry="${Math.max(1, 6 * k)}" fill="${p.leaf[0]}" opacity="0.7" transform="rotate(${(r() - 0.5) * 60} ${at.x} ${at.y})"/>`;
  }
  // a little darker towards the front, for depth
  s += `<defs><linearGradient id="near" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="${p.groundS}" stop-opacity="0"/><stop offset="1" stop-color="${p.groundS}" stop-opacity="0.7"/></linearGradient></defs>`;
  s += `<rect x="-10" y="${Math.max(-10, hz)}" width="${v.W + 20}" height="${Math.max(0, v.H - Math.max(-10, hz) + 10)}" fill="url(#near)"/>`;
  const glows = [], things = [];
  for (const it of v.items) {
    const kind = kindOf(it);
    if (it.hidden) continue;
    if (FLAT.has(kind) && !it.at) { s += flatThing(it, v, line); continue; }
    const at = v.place(it.x, it.y); if (at) things.push({ d: at.d, it });
  }
  // trees and pines around his meadow
  for (let i = 0; i < 26; i++) {
    const side = i % 2 ? 1 : -1, x = side < 0 ? -2.4 - (i % 5) * 1.1 : 17.4 + (i % 5) * 1.1, y = -1 + ((i * 1.37) % 11);
    const at = v.place(x, y); if (at) things.push({ d: at.d, it: { id: 900 + i, x, y, kind: i % 3 ? 'pine' : 'tree', size: 1.1 + (i % 3) * 0.2 } });
  }
  const rs = rng(21);
  for (let i = 0; i < 46; i++) {   // and snow mounds (or bushes), rocks in front of his meadow, close to the camera
    const x = -5 + rs() * 26, y = 10 + rs() * 7, kind = rs() < 0.75 ? 'mound' : 'rock', at = v.place(x, y);
    if (!at || at.d < 150) continue;
    const near = v.keepClear;   // nothing may hide Gino
    if (near && at.d < near.d && Math.abs(at.x - near.x) < near.w + 160 * at.s) continue;
    things.push({ d: at.d, it: { id: 980 + i, x, y, kind, size: 0.8 + rs() * 0.8 } });
  }
  for (let i = 0; i < 12; i++) { const x = -3 + i * 2, y = -1.6 - (i % 2) * 0.8, at = v.place(x, y); if (at) things.push({ d: at.d, it: { id: 950 + i, x, y, kind: i % 2 ? 'pine' : 'tree', size: 1.0 + (i % 3) * 0.15 } }); }
  const all = [...things, ...v.actors.map(a => ({ d: a.d, actor: a }))].sort((a, b) => b.d - a.d);
  for (const o of all) {
    if (o.actor) { s += o.actor.svg; continue; }
    const d = prop(o.it, v, line);
    s += d.svg; glows.push(...d.glows);
  }
  // night: the world gets darker and bluer; windows, lamps and the fire glow on top
  if (back.sky.dark > 0.02) {
    s += `<rect x="-10" y="-10" width="${v.W + 20}" height="${v.H + 20}" fill="#1a1f55" opacity="${(back.sky.dark * 0.62).toFixed(3)}"/>`;
    for (const gl of glows) s += `<circle cx="${gl.x}" cy="${gl.y}" r="${gl.r}" fill="url(#glow)" opacity="${Math.min(0.85, back.sky.dark * 1.4)}"/>`;
  }
  // weather
  const W = v.W, H = v.H;
  if (v.weather === 'rain') {
    let d = ''; for (let i = 0; i < 90; i++) { const x = ((i * 97 + v.t * 160) % (W + 200)) - 100, y = ((i * 211 + v.t * 1900) % (H + 200)) - 100; d += `M${x} ${y} l-14 46 `; }
    s += `<path d="${d}" stroke="#dbe9ff" stroke-width="${3 * W / 1080}" stroke-linecap="round" opacity="0.75"/>`;
  }
  if (v.weather === 'snow') {
    for (let i = 0; i < 55; i++) { const x = ((i * 137 + v.t * 30 + Math.sin(v.t + i) * 20) % (W + 40)) - 20, y = ((i * 263 + v.t * 110) % (H + 40)) - 20;
      s += `<circle cx="${x}" cy="${y}" r="${(4 + (i % 3) * 2.5) * W / 1080}" fill="#fff" opacity="0.9"/>`; }
  }
  if (v.weather === 'fog') s += `<rect width="${W}" height="${H}" fill="#e8ecf2" opacity="0.35"/>`;
  return s;
}

window.ToonWorld = { prop, scene, world, kindOf, COLS, ROWS, CELL, FLAT };
})();
