// Cartoon Gino and his duck friend, drawn as flat 2D shapes with thick ink lines (an original design: a wide,
// flat-topped capybara head, big round eyes and chunky eyebrows that carry his feelings). Every part is drawn from a
// few numbers, so he can change his face and move from one frame to the next. Used by cartoon.html.
(() => {
const INK = '#1b1214';
const C = { fur: '#c98447', furS: '#a8683a', muz: '#ecb77e', nose: '#4a2a1c', belly: '#e6b277',
  scarf: '#e8414a', scarfS: '#bf2c36', orange: '#ff9a1f', orangeS: '#e57a0c', leaf: '#56b84a', white: '#ffffff',
  blush: '#ff8fa3' };
let LW = 11;   // ink line width (in Gino's own units); cartoon.html sets it so lines look the same at any zoom
const P = (d, fill, extra = '') => `<path d="${d}" fill="${fill}" stroke="${INK}" stroke-width="${LW}" stroke-linejoin="round" stroke-linecap="round" ${extra}/>`;
const E = (cx, cy, rx, ry, fill, extra = '') => `<ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="${fill}" stroke="${INK}" stroke-width="${LW}" ${extra}/>`;
const F = (d, fill, extra = '') => `<path d="${d}" fill="${fill}" ${extra}/>`;   // no line: shading
const line = (d, w = LW) => `<path d="${d}" fill="none" stroke="${INK}" stroke-width="${w}" stroke-linecap="round" stroke-linejoin="round"/>`;
let uid = 0;

// his faces: brow angle/height, eyelids (0 open .. 1 shut), where the pupils look and how big, and the mouth
const FACES = {
  happy:   { browA: -8, browY: -6, lidT: 0, lidB: 0.18, look: [0, 4], pup: 1, mouth: 'grin' },
  cheeky:  { browA: 0, browY: 0, browL: -26, lidT: 0.18, lidB: 0, look: [26, 0], pup: 1, mouth: 'smirk' },
  grumpy:  { browA: 24, browY: 22, lidT: 0.42, lidB: 0, look: [0, 8], pup: 0.9, mouth: 'frown' },
  sad:     { browA: -22, browY: 4, lidT: 0.3, lidB: 0, look: [0, 14], pup: 1.1, mouth: 'frown' },
  shocked: { browA: -14, browY: -20, lidT: 0, lidB: 0, look: [0, 0], pup: 0.55, mouth: 'o' },
  calm:    { browA: 0, browY: 0, lidT: 0.08, lidB: 0, look: [0, 0], pup: 1, mouth: 'smile' },
  curious: { browA: -4, browY: -18, browL: 14, lidT: 0, lidB: 0, look: [22, -10], pup: 1.05, mouth: 'o-small' },
  hopeful: { browA: -16, browY: -10, lidT: 0, lidB: 0.05, look: [0, -6], pup: 1.25, mouth: 'smile' },
  sleepy:  { browA: -4, browY: 8, lidT: 0.55, lidB: 0.1, look: [0, 6], pup: 1, mouth: 'smile' },
  asleep:  { browA: 0, browY: 10, lidT: 1, lidB: 0, look: [0, 0], pup: 1, mouth: 'smile', closed: true },
  bliss:   { browA: -8, browY: -4, lidT: 1, lidB: 0, look: [0, 0], pup: 1, mouth: 'grin', closed: true, happyEyes: true },
  talk:    { browA: -6, browY: -12, lidT: 0, lidB: 0.08, look: [0, 2], pup: 1, mouth: 'talk' },
};
// his feelings (the words his mind uses) -> one of the faces above
const MOOD = { happy: 'happy', excited: 'happy', proud: 'bliss', joyful: 'happy', playful: 'cheeky', cheeky: 'cheeky',
  content: 'calm', calm: 'calm', relaxed: 'calm', peaceful: 'calm', cosy: 'calm', cozy: 'calm', inspired: 'happy',
  curious: 'curious', thoughtful: 'curious', hopeful: 'hopeful', sleepy: 'sleepy', tired: 'sleepy',
  grumpy: 'grumpy', frustrated: 'grumpy', annoyed: 'grumpy', angry: 'grumpy', sad: 'sad', lonely: 'sad',
  worried: 'sad', anxious: 'sad', bored: 'sleepy', surprised: 'shocked', amazed: 'shocked' };
const faceFor = mood => {
  const m = String(mood || '').toLowerCase();
  if (FACES[m]) return m;
  for (const k in MOOD) if (m.includes(k)) return MOOD[k];
  return 'calm';
};

function eye(s, f, blink, id) {   // s = -1 left, 1 right
  const cx = 100 * s, cy = -752, rx = 80, ry = 92;
  const lidT = Math.max(f.lidT, blink), lidB = f.lidB;
  let o = '';
  if (lidT > 0.97) {   // shut: a fur-coloured eye with a curved line (a happy ^ when he's delighted)
    o += E(cx, cy, rx, ry, C.fur);
    o += f.happyEyes ? line(`M${cx - 52} ${cy + 10} Q${cx} ${cy - 50} ${cx + 52} ${cy + 10}`, LW * 1.2)
                     : line(`M${cx - 56} ${cy + 4} Q${cx} ${cy + 42} ${cx + 56} ${cy + 4}`, LW * 1.2);
  } else {
    const px = cx + f.look[0], py = cy + 10 + f.look[1];
    o += `<clipPath id="${id}${s}"><ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}"/></clipPath>`;
    o += E(cx, cy, rx, ry, C.white);
    o += `<g clip-path="url(#${id}${s})">`;
    o += `<circle cx="${px}" cy="${py}" r="${40 * f.pup}" fill="${INK}"/>`;
    o += `<circle cx="${px + 13 * f.pup}" cy="${py - 15 * f.pup}" r="${12 * f.pup}" fill="#fff"/>`;
    if (lidT > 0.01) { const y = cy - ry + 2 * ry * lidT; o += `<rect x="${cx - rx - 10}" y="${cy - ry - 10}" width="${2 * rx + 20}" height="${y - (cy - ry - 10)}" fill="${C.fur}"/>` +
      `<path d="M${cx - rx - 10} ${y} L${cx + rx + 10} ${y}" stroke="${INK}" stroke-width="${LW}"/>`; }
    if (lidB > 0.01) { const y = cy + ry - 2 * ry * lidB; o += `<path d="M${cx - rx - 10} ${y + 30} Q${cx} ${y - 22} ${cx + rx + 10} ${y + 30} L${cx + rx + 10} ${cy + ry + 10} L${cx - rx - 10} ${cy + ry + 10} Z" fill="${C.fur}" stroke="${INK}" stroke-width="${LW}"/>`; }
    o += `</g><ellipse cx="${cx}" cy="${cy}" rx="${rx}" ry="${ry}" fill="none" stroke="${INK}" stroke-width="${LW}"/>`;
  }
  // eyebrow: a chunky rounded bar
  const a = (f.browA * -s) + (s < 0 && f.browL ? f.browL : 0), by = cy - ry - 16 + f.browY + (s < 0 && f.browL ? -22 : 0);
  o += `<g transform="translate(${cx} ${by}) rotate(${a})"><rect x="-62" y="-15" width="124" height="30" rx="15" fill="${INK}"/></g>`;
  return o;
}

function mouth(kind, open) {
  const y = -578;
  switch (kind) {
    case 'grin': return P(`M-92 ${y - 6} Q0 ${y + 4} 92 ${y - 6} Q70 ${y + 96} 0 ${y + 100} Q-70 ${y + 96} -92 ${y - 6} Z`, '#6b1d22') +
      F(`M-46 ${y + 72} Q0 ${y + 40} 46 ${y + 72} Q20 ${y + 96} 0 ${y + 96} Q-20 ${y + 96} -46 ${y + 72} Z`, '#ff7a8a') +
      F(`M-60 ${y + 1} L60 ${y + 1} L54 ${y + 22} L-54 ${y + 22} Z`, '#fff');
    case 'smirk': return line(`M-60 ${y + 30} Q10 ${y + 56} 82 ${y + 8}`);
    case 'frown': return line(`M-56 ${y + 46} Q0 ${y + 14} 56 ${y + 46}`);
    case 'o': return E(0, y + 50, 36, 50, '#6b1d22') + F(`M-22 ${y + 78} Q0 ${y + 62} 22 ${y + 78} Q0 ${y + 96} -22 ${y + 78}Z`, '#ff7a8a');
    case 'o-small': return E(0, y + 38, 20, 24, '#6b1d22');
    case 'talk': { const h = 14 + open * 70;
      return P(`M-70 ${y} Q0 ${y + 10} 70 ${y} Q50 ${y + h} 0 ${y + h + 6} Q-50 ${y + h} -70 ${y} Z`, '#6b1d22') +
        (open > 0.4 ? F(`M-34 ${y + h - 10} Q0 ${y + h - 34} 34 ${y + h - 10} Q0 ${y + h + 4} -34 ${y + h - 10}Z`, '#ff7a8a') : ''); }
    default: return line(`M-64 ${y + 14} Q0 ${y + 60} 64 ${y + 14}`);
  }
}

// what he wears changes with the time of year, like in his 3D world
function scarf(o) {
  const col = o.outfit === 'autumn' ? ['#ff8a2a', '#d9661a'] : [C.scarf, C.scarfS];
  if (o.outfit !== 'winter' && o.outfit !== 'christmas' && o.outfit !== 'autumn') return '';
  let s = P('M-262 -500 C-120 -440 120 -440 262 -500 C276 -460 262 -428 246 -414 C112 -356 -112 -356 -246 -414 C-262 -428 -276 -460 -262 -500 Z', col[0]);
  s += P('M120 -420 C150 -350 160 -290 140 -220 L80 -232 C96 -290 90 -340 62 -400 Z', col[1]);
  s += F('M100 -280 L146 -270 L142 -248 L94 -260 Z', '#fff') + F('M110 -330 L150 -318 L148 -298 L104 -310 Z', '#fff');
  return s;
}
function hat(o) {
  if (o.outfit === 'christmas')   // a little Santa hat, worn at an angle
    return `<g transform="translate(-120 -830) rotate(-14)">` + P('M-110 0 C-90 -150 40 -230 150 -170 C110 -150 70 -90 90 0 Z', '#e3343f') +
      E(158, -168, 34, 34, '#fff') + P('M-130 -6 C-40 -30 60 -30 112 -6 C120 18 110 40 96 42 C10 24 -60 24 -124 40 C-140 34 -142 10 -130 -6 Z', '#fff') + `</g>`;
  if (o.outfit === 'flower')     // a flower tucked behind his ear
    return `<g transform="translate(-200 -820)">` + [0, 72, 144, 216, 288].map(a => `<g transform="rotate(${a})">` + E(0, -34, 24, 30, '#ffb3cf') + `</g>`).join('') + E(0, 0, 18, 18, '#ffd84a') + `</g>`;
  if (o.outfit === 'summer')     // sunglasses pushed up on his head
    return `<g transform="translate(0 -836)">` + P('M-170 -20 L-30 -20 L-40 30 L-160 30 Z', '#2a2a3a') + P('M30 -20 L170 -20 L160 30 L40 30 Z', '#2a2a3a') + line('M-30 -10 L30 -10') + `</g>`;
  return '';
}

// o: x, y (his feet), k (size), face, talk (0..1 mouth open), blink, squash, headTilt, armWave, armR, orangeY,
//    orangeR, flip, rot (whole body, for rolling over), lw (ink width in screen px), outfit, carry (svg on his back),
//    clipBelow (water line: only what's above it shows)
function gino(o) {
  const f = typeof o.face === 'object' ? o.face : FACES[o.face] || FACES.calm, sq = o.squash || 1, K = o.k || 1;
  LW = o.lw ? o.lw / K : 11;
  const id = 'g' + (uid++);
  let s = '';
  if (o.clipBelow !== undefined) s += `<clipPath id="${id}w"><rect x="${o.x - 2000}" y="${o.y - 4000}" width="4000" height="${o.clipBelow - o.y + 4000}"/></clipPath><g clip-path="url(#${id}w)">`;
  s += `<g transform="translate(${o.x} ${o.y}) rotate(${o.rot || 0} 0 ${-300 * K}) scale(${K * (o.flip || 1) / Math.sqrt(sq)} ${K * sq})">`;
  if (!o.rot && o.clipBelow === undefined && !o.noShadow) s += `<ellipse cx="0" cy="6" rx="270" ry="40" fill="rgba(0,0,0,0.22)"/>`;
  for (const k of [-1, 1]) s += P(`M${k * 70 - 70} -50 Q${k * 70 - 74} 14 ${k * 70 - 20} 14 L${k * 70 + 50} 14 Q${k * 70 + 86} 14 ${k * 70 + 74} -50 Z`, C.furS);
  s += P('M-262 -60 C-290 -300 -200 -470 0 -478 C200 -470 290 -300 262 -60 C250 10 -250 10 -262 -60 Z', C.fur);
  s += F('M120 -440 C230 -380 270 -250 250 -70 C240 -10 150 -6 90 -10 C190 -120 200 -330 120 -440 Z', C.furS);
  s += P('M-150 -330 C-170 -150 -120 -40 0 -36 C120 -40 170 -150 150 -330 C80 -360 -80 -360 -150 -330 Z', C.belly);
  if (o.carry) s += `<g transform="translate(-40 -470)">${o.carry}</g>`;   // something he's carrying, on his back
  const wave = o.armWave || 0, wr = o.armR || 0;
  s += `<g transform="translate(-232 -330) rotate(${18 + wave})">` + P('M-20 -10 C-70 40 -78 120 -46 150 C-16 172 20 150 24 120 C30 70 30 20 30 0 Z', C.fur) + `</g>`;
  s += `<g transform="translate(232 -330) rotate(${-18 + wr})">` + P('M20 -10 C70 40 78 120 46 150 C16 172 -20 150 -24 120 C-30 70 -30 20 -30 0 Z', C.furS) + `</g>`;
  s += `<g transform="rotate(${o.headTilt || 0} 0 -520)">`;
  for (const k of [-1, 1]) s += P(`M${k * 170} -800 C${k * 160} -860 ${k * 250} -880 ${k * 262} -818 Z`, C.furS);
  s += P('M-290 -560 C-312 -700 -260 -826 -110 -838 L110 -838 C260 -826 312 -700 290 -560 C280 -488 180 -470 0 -470 C-180 -470 -280 -488 -290 -560 Z', C.fur);
  s += P('M-170 -560 C-176 -650 -120 -690 0 -690 C120 -690 176 -650 170 -560 C166 -470 120 -432 0 -432 C-120 -432 -166 -470 -170 -560 Z', C.muz);
  s += P('M-110 -640 C-110 -676 110 -676 110 -640 C110 -610 60 -604 0 -604 C-60 -604 -110 -610 -110 -640 Z', C.nose);
  s += `<ellipse cx="-42" cy="-636" rx="14" ry="8" fill="${INK}"/><ellipse cx="42" cy="-636" rx="14" ry="8" fill="${INK}"/>`;
  s += `<ellipse cx="-46" cy="-660" rx="26" ry="7" fill="rgba(255,255,255,0.35)"/>`;
  for (const k of [-1, 1]) s += `<ellipse cx="${k * 228}" cy="-590" rx="40" ry="22" fill="${C.blush}" opacity="0.85"/>`;
  s += mouth(o.talk > 0 ? 'talk' : f.mouth, o.talk || 0);
  s += eye(-1, f, o.blink || 0, id) + eye(1, f, o.blink || 0, id);
  s += hat(o);
  s += `</g>`;
  s += scarf(o);
  if (!o.noOrange) {   // his orange, on his head
    const oy = o.orangeY || 0;
    s += `<g transform="rotate(${o.headTilt || 0} 0 -520)"><g transform="translate(${o.outfit === 'christmas' ? 150 : 205} ${-862 + oy - (o.outfit === 'christmas' ? 30 : 0)}) rotate(${(o.orangeR || 0)})">` + E(0, 0, 66, 60, C.orange) +
         F('M20 -40 C50 -30 60 0 52 24 C40 10 30 -20 20 -40 Z', C.orangeS) +
         P('M0 -58 C20 -96 70 -96 86 -76 C60 -60 30 -56 0 -58 Z', C.leaf) + `</g></g>`;
  }
  s += `</g>`;
  if (o.clipBelow !== undefined) s += `</g>`;
  return s;
}
// where his face is, for speech bubbles (relative to his feet, before scaling)
const FACE_AT = [0, -660], HEAD_TOP = -880;

// his duck friend: o: x, y, k, flip, rot, step (-1..1 waddle), quack (0..1 beak open), flap, shadow, asleep, lw
function duck(o) {
  const K = o.k || 1; LW = o.lw ? o.lw / K : 11;
  let s = `<g transform="translate(${o.x} ${o.y}) scale(${(o.flip || 1) * K} ${K}) rotate(${o.rot || 0})">`;
  if (o.shadow) s += `<ellipse cx="0" cy="4" rx="110" ry="20" fill="rgba(0,0,0,0.2)"/>`;
  const st = o.step || 0;
  if (!o.swim) {
    s += `<path d="M-30 -40 L${-40 + st * 16} 0 M30 -40 L${36 - st * 16} 0" stroke="${INK}" stroke-width="${LW * 2}" stroke-linecap="round"/>`;
    s += `<path d="M-30 -40 L${-40 + st * 16} 0 M30 -40 L${36 - st * 16} 0" stroke="#ffa41b" stroke-width="${LW}" stroke-linecap="round"/>`;
  }
  s += P('M-120 -140 C-150 -60 -90 -30 0 -30 C110 -30 140 -90 120 -150 C100 -210 -60 -220 -120 -140 Z', '#ffffff');
  const fl = o.flap || 0;
  s += P(`M-60 -150 C-${100 + fl * 40} ${-170 - fl * 60} -150 ${-110 - fl * 40} -90 -80 C-60 -80 -40 -110 -60 -150 Z`, '#e9ecf3');
  s += P('M40 -150 C20 -230 60 -290 120 -290 C180 -290 210 -240 190 -190 C176 -150 120 -140 90 -150 Z', '#2fae64');
  s += `<rect x="40" y="-170" width="150" height="20" rx="10" fill="#fff" stroke="${INK}" stroke-width="${LW * 0.75}"/>`;
  const q = o.quack || 0;
  s += P(`M180 -240 C230 -246 260 -236 262 -222 C250 ${-204 + q * 10} 210 -200 184 -206 Z`, '#ffa41b');
  if (q) s += P(`M184 -206 C210 -${196 - q * 26} 246 ${-190 + q * 20} 250 -206 Z`, '#ffa41b');
  if (o.asleep) s += E(140, -240, 26, 30, '#2fae64') + line('M118 -236 Q140 -222 162 -236');
  else s += E(140, -240, 26, 30, '#fff') + `<circle cx="${148}" cy="-236" r="13" fill="${INK}"/><circle cx="152" cy="-241" r="4" fill="#fff"/>`;
  s += `</g>`;
  return s;
}

function heart(x, y, sc, lw = 6) {
  LW = lw / sc;
  return `<g transform="translate(${x} ${y}) scale(${sc})">` + P('M0 30 C-60 -10 -60 -60 -28 -66 C-10 -70 0 -56 0 -46 C0 -56 10 -70 28 -66 C60 -60 60 -10 0 30 Z', '#ff4f6d') + `</g>`;
}
function zzz(x, y, sc, t) {
  let s = '';
  for (let i = 0; i < 3; i++) { const k = (t * 0.5 + i / 3) % 1;
    s += `<text x="${x + k * 60 * sc + i * 10 * sc}" y="${y - k * 160 * sc}" font-size="${(36 + i * 14) * sc}" font-family="DejaVu Sans, sans-serif" font-weight="900" fill="#fff" stroke="${INK}" stroke-width="${3 * sc}" paint-order="stroke" opacity="${Math.sin(k * Math.PI)}">Z</text>`; }
  return s;
}

window.Toon = { gino, duck, heart, zzz, faceFor, FACES, FACE_AT, HEAD_TOP, C, INK };
})();
