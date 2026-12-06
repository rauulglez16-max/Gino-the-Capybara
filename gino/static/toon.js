// Cartoon looks for Gino's videos. They are drawn on top of the finished 3D picture, so every model, season and
// effect in his world gets them for free:
//   'cel'       - a cartoon: flat patches of colour with soft steps of light and dark ink outlines
//   'storybook' - a painted picture book: soft brush strokes, warm paper and light pencil lines
//   'bright'    - a bright toy-like 3D cartoon: smooth and plush, extra colourful, thin soft outlines
//   'flat'      - a flat TV cartoon: every surface one flat colour with a single shadow tone, thick black lines
import * as THREE from 'three';
import { Pass, FullScreenQuad } from 'three/addons/postprocessing/Pass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';

export const TOONS = ['cel', 'storybook', 'bright', 'flat'];
const SETTINGS = {   // r: how big the brush is (smooths fur and small details away), the rest is how the picture is drawn
  cel: { r: 4, style: 0 },
  storybook: { r: 4, style: 1 },
  bright: { r: 3, style: 2 },
  flat: { r: 2, style: 3, flatMats: true },
};

const VERT = 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }';

// Kuwahara brush: each pixel takes the average colour of the calmest of the four squares around it, so flat areas
// get flat and edges stay sharp, like paint.
const brush = r => ({
  uniforms: { tDiffuse: { value: null }, res: { value: new THREE.Vector2(1, 1) } },
  vertexShader: VERT,
  fragmentShader: `uniform sampler2D tDiffuse; uniform vec2 res; varying vec2 vUv;
    #define R ${r}
    void main(){
      vec2 px = 1.0 / res; vec3 m[4]; vec3 s[4];
      for (int k = 0; k < 4; k++) { m[k] = vec3(0.0); s[k] = vec3(0.0); }
      for (int j = -R; j <= R; j++) for (int i = -R; i <= R; i++) {
        vec3 c = texture2D(tDiffuse, vUv + vec2(float(i), float(j)) * px).rgb, c2 = c * c;
        if (i <= 0 && j <= 0) { m[0] += c; s[0] += c2; }
        if (i >= 0 && j <= 0) { m[1] += c; s[1] += c2; }
        if (i <= 0 && j >= 0) { m[2] += c; s[2] += c2; }
        if (i >= 0 && j >= 0) { m[3] += c; s[3] += c2; }
      }
      float n = float((R + 1) * (R + 1)), best = 1e9; vec3 col = vec3(0.0);
      for (int k = 0; k < 4; k++) { vec3 mu = m[k] / n; vec3 v = abs(s[k] / n - mu * mu); float vv = v.r + v.g + v.b;
        if (vv < best) { best = vv; col = mu; } }
      gl_FragColor = vec4(col, 1.0); }`,
});

const draw = style => ({
  uniforms: { tDiffuse: { value: null }, tDepth: { value: null }, res: { value: new THREE.Vector2(1, 1) },
    near: { value: 0.2 }, far: { value: 900 }, time: { value: 0 } },
  vertexShader: VERT,
  fragmentShader: `#include <packing>
    uniform sampler2D tDiffuse; uniform sampler2D tDepth; uniform vec2 res; uniform float near; uniform float far; uniform float time;
    varying vec2 vUv;
    #define STYLE ${style}
    float zAt(vec2 uv) { return -perspectiveDepthToViewZ(texture2D(tDepth, uv).x, near, far); }
    float lum(vec3 c) { return dot(c, vec3(0.299, 0.587, 0.114)); }
    float hash(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
    float noise(vec2 p) { vec2 i = floor(p), f = fract(p); f = f * f * (3.0 - 2.0 * f);
      return mix(mix(hash(i), hash(i + vec2(1, 0)), f.x), mix(hash(i + vec2(0, 1)), hash(i + vec2(1, 1)), f.x), f.y); }
    float fbm(vec2 p) { return noise(p) * 0.5 + noise(p * 2.1) * 0.25 + noise(p * 4.3) * 0.125 + noise(p * 8.7) * 0.0625; }
    vec3 rgb2hsv(vec3 c) { vec4 K = vec4(0.0, -1.0 / 3.0, 2.0 / 3.0, -1.0); vec4 p = mix(vec4(c.bg, K.wz), vec4(c.gb, K.xy), step(c.b, c.g));
      vec4 q = mix(vec4(p.xyw, c.r), vec4(c.r, p.yzx), step(p.x, c.r)); float d = q.x - min(q.w, q.y);
      return vec3(abs(q.z + (q.w - q.y) / (6.0 * d + 1e-10)), d / (q.x + 1e-10), q.x); }
    vec3 hsv2rgb(vec3 c) { vec3 p = abs(fract(c.xxx + vec3(1.0, 2.0 / 3.0, 1.0 / 3.0)) * 6.0 - 3.0);
      return c.z * mix(vec3(1.0), clamp(p - 1.0, 0.0, 1.0), c.y); }
    // outlines: where the distance jumps (the edge of a shape against what's behind it), or where colour changes sharply
    float edge(vec2 uv, float w, float dk, float lk) {
      vec2 px = w / res; float z = zAt(uv);
      float zl = zAt(uv - vec2(px.x, 0.0)), zr = zAt(uv + vec2(px.x, 0.0)), zd = zAt(uv - vec2(0.0, px.y)), zu = zAt(uv + vec2(0.0, px.y));
      float lap = abs(zl + zr + zd + zu - 4.0 * z) / max(z, 0.5);
      float de = smoothstep(dk, dk * 2.5, lap / (1.0 + z * 0.08)) * (1.0 - smoothstep(60.0, 200.0, z));   // far hills: fewer lines
      float l0 = lum(texture2D(tDiffuse, uv).rgb);
      float gx = lum(texture2D(tDiffuse, uv + vec2(px.x, 0.0)).rgb) - lum(texture2D(tDiffuse, uv - vec2(px.x, 0.0)).rgb);
      float gy = lum(texture2D(tDiffuse, uv + vec2(0.0, px.y)).rgb) - lum(texture2D(tDiffuse, uv - vec2(0.0, px.y)).rgb);
      float le = smoothstep(lk, lk * 2.0, length(vec2(gx, gy)) / (0.15 + l0));
      return max(de, le * 0.8);
    }
    void main(){
      vec3 c = texture2D(tDiffuse, vUv).rgb;
      vec2 pix = vUv * res;
    #if STYLE == 0
      // cartoon: two hard steps of light per colour (plus a highlight), bold colour, thick dark ink
      vec3 h = rgb2hsv(c);
      float v = h.z;
      float aa = 0.03;   // soft by a hair so the steps don't flicker
      float q = mix(0.24, 0.52, smoothstep(0.3 - aa, 0.3 + aa, v));
      q = mix(q, 0.82, smoothstep(0.6 - aa, 0.6 + aa, v));
      q = mix(q, v, smoothstep(0.8, 0.86, v));   // snow and bright highlights stay smooth
      h.y = min(1.0, h.y * 1.45 + 0.05); h.z = mix(v, q, 0.9);
      c = hsv2rgb(h);
      float e = max(edge(vUv, 1.6, 0.03, 0.45), edge(vUv, 0.8, 0.03, 0.45));
      c = mix(c, vec3(0.1, 0.06, 0.04), e);
    #elif STYLE == 1
      // storybook: soft watercolour paint, warm paper showing through, light wobbly pencil lines
      vec2 wob = (vec2(noise(pix * 0.04), noise(pix * 0.04 + 17.0)) - 0.5) * 3.0 / res;
      float e = edge(vUv + wob, 1.2, 0.045, 0.6);
      float l = lum(c);
      c = mix(vec3(l), c, 0.8);                                          // softer colour
      c = mix(c, vec3(1.0, 0.96, 0.86), 0.16);                           // pastel, like paint thinned with water
      c *= vec3(1.04, 1.0, 0.9);                                         // warm, like old picture books
      float paper = fbm(pix * 0.3), blot = fbm(pix * 0.025 + 3.0);
      c *= 0.84 + paper * 0.22 + (blot - 0.5) * 0.12;                    // paper grain and blotches of paint
      float pool = smoothstep(0.02, 0.12, length(vec2(dFdx(l), dFdy(l))));
      c *= 1.0 - pool * 0.12;                                            // paint pools darker at the edges of shapes
      c = mix(c, vec3(0.32, 0.22, 0.15), e * 0.6);
      vec2 d = vUv - 0.5; float frame = smoothstep(0.43, 0.6, max(abs(d.x) * 1.08, abs(d.y)) + (fbm(pix * 0.02) - 0.5) * 0.1);
      c = mix(c, vec3(0.97, 0.93, 0.83) * (0.94 + paper * 0.08), frame * 0.9);   // the page shows round the edge
    #elif STYLE == 3
      // flat TV cartoon: the surfaces are already flat colours (see flatten below); make them bold and clean, then
      // ink every outline thick and black
      vec3 h = rgb2hsv(c);
      h.y = min(1.0, h.y * 1.35 + 0.05);
      float v = h.z * 5.0; h.z = mix(h.z, (floor(v) + smoothstep(0.35, 0.65, fract(v))) / 5.0, 0.8) * 1.05;
      c = hsv2rgb(h);
      float e = max(max(edge(vUv, 2.2, 0.025, 0.35), edge(vUv, 1.4, 0.025, 0.35)), edge(vUv, 0.7, 0.025, 0.35));
      c = mix(c, vec3(0.07, 0.06, 0.07), smoothstep(0.15, 0.6, e));
    #else
      // bright toy cartoon: smooth like a soft toy, sunny and very colourful, shadows tinted blue-violet, no lines
      vec3 h = rgb2hsv(c);
      h.y = min(1.0, h.y * 1.75 + 0.06); h.z = pow(h.z, 0.8);
      float v = h.z * 4.0; h.z = mix(h.z, (floor(v) + smoothstep(0.25, 0.75, fract(v))) / 4.0, 0.65);
      c = hsv2rgb(h);
      float l = lum(c);
      c += (1.0 - smoothstep(0.0, 0.55, l)) * vec3(0.03, 0.02, 0.12);    // cool, colourful shadows
      c *= mix(vec3(1.0), vec3(1.06, 1.02, 0.92), smoothstep(0.5, 1.0, l));   // warm, sunny highlights
      float e = edge(vUv, 1.0, 0.05, 1.4);
      c = mix(c, c * 0.6, e * 0.5);
    #endif
      gl_FragColor = vec4(clamp(c, 0.0, 1.0), 1.0); }`,
});

// Copies the 3D picture's distances (needed for the outlines) into a picture of their own, straight after the
// RenderPass: the cartoon passes can't read the depth of a picture they're also drawing into.
class DepthGrab extends Pass {
  constructor(u) {
    super(); this.u = u; this.needsSwap = false;
    this.rt = new THREE.WebGLRenderTarget(4, 4, { type: THREE.HalfFloatType, depthBuffer: false });
    this.quad = new FullScreenQuad(new THREE.ShaderMaterial({ uniforms: { tDepth: { value: null } }, vertexShader: VERT,
      fragmentShader: 'uniform sampler2D tDepth; varying vec2 vUv; void main(){ gl_FragColor = vec4(texture2D(tDepth, vUv).x, 0.0, 0.0, 1.0); }' }));
    u.tDepth.value = this.rt.texture;
  }
  setSize(w, h) { this.rt.setSize(w, h); }
  render(renderer, writeBuffer, readBuffer) {
    this.quad.material.uniforms.tDepth.value = readBuffer.depthTexture;
    renderer.setRenderTarget(this.rt); this.quad.render(renderer);
  }
}

export function makeToon(style, camera, scene) {
  const s = SETTINGS[style]; if (!s) return null;
  const a = new ShaderPass(brush(s.r)), b = new ShaderPass(draw(s.style));
  const grab = new DepthGrab(b.uniforms);
  const setSize = (w, h) => { a.uniforms.res.value.set(w, h); b.uniforms.res.value.set(w, h); };
  // flat: swap every lit surface for a cartoon one (its own colour in full light, one flat tone in shadow); wind,
  // snow and other tweaks on the original surface carry over
  const ramp = new THREE.DataTexture(new Uint8Array([150, 150, 150, 255, 255, 255, 255, 255]), 2, 1);
  ramp.minFilter = ramp.magFilter = THREE.NearestFilter; ramp.needsUpdate = true;
  const swapped = new WeakMap(); let sky = null;
  const flatten = m => {
    if (!(m.isMeshStandardMaterial || m.isMeshLambertMaterial || m.isMeshPhongMaterial)) return m;
    let t = swapped.get(m);
    if (!t) {
      t = new THREE.MeshToonMaterial({ color: m.color, map: m.map, gradientMap: ramp, vertexColors: m.vertexColors,
        transparent: m.transparent, opacity: m.opacity, side: m.side, alphaTest: m.alphaTest, depthWrite: m.depthWrite,
        emissive: m.emissive, emissiveMap: m.emissiveMap, emissiveIntensity: m.emissiveIntensity, fog: m.fog });
      t.onBeforeCompile = m.onBeforeCompile; t.userData = m.userData;
      const k = m.customProgramCacheKey.bind(m); t.customProgramCacheKey = () => k() + 'toon';
      swapped.set(m, t); swapped.set(t, t);
    }
    return t;
  };
  const tick = () => {
    if (s.flatMats && !sky) {   // cartoon surfaces don't take light from the sky picture: a soft sky light stands in for it
      sky = new THREE.HemisphereLight('#dcecff', '#f4f1ea', 1); scene.add(sky); }
    if (sky) sky.intensity = (scene.environmentIntensity ?? 0.6) * 1.05;
    if (s.flatMats) scene.traverseVisible(o => { if (o.isMesh && !o.userData.shell && o.material)
      o.material = Array.isArray(o.material) ? o.material.map(flatten) : flatten(o.material); });
    b.uniforms.near.value = camera.near; b.uniforms.far.value = camera.far;
    // emoji, hearts and words in his world: solid in the distance picture, so lines behind them don't show through
    scene.traverseVisible(o => { const m = o.isSprite && o.material; if (m && !m.userData.toon) { m.userData.toon = true; m.depthWrite = true; m.alphaTest = 0.35; m.needsUpdate = true; } });
  };
  return { grab, passes: [a, b], setSize, tick };
}
