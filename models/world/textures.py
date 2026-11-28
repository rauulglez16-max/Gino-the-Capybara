# Procedural, tileable textures for Gino's world (bark, leaves, needles, planks, stone, roof tiles, ground).
# Pure numpy + Pillow. Each texture: colour (sRGB) and, where useful, a normal map made from a height field.
import numpy as np
from PIL import Image, ImageDraw, ImageFilter
import os, math, sys

OUT = sys.argv[1] if len(sys.argv) > 1 else 'tex'
os.makedirs(OUT, exist_ok=True)
R = np.random.default_rng(7)


def vnoise(n, cells, seed=0):
    """Tileable value noise, n x n, with `cells` lattice cells per side (smooth interpolation)."""
    g = np.random.default_rng(seed).random((cells, cells))
    t = np.arange(n) * cells / n
    i0 = np.floor(t).astype(int); f = t - i0; f = f * f * (3 - 2 * f); i1 = (i0 + 1) % cells
    a = g[i0][:, i0]; b = g[i0][:, i1]; c = g[i1][:, i0]; d = g[i1][:, i1]
    fy = f[:, None]; fx = f[None, :]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(n, base=4, octaves=6, seed=0, aniso=(1, 1)):
    out = np.zeros((n, n)); amp = 1; tot = 0
    for o in range(octaves):
        cy, cx = base * 2 ** o * aniso[0], base * 2 ** o * aniso[1]
        if cy == cx: out += amp * vnoise(n, int(cx), seed + o)
        else:   # anisotropic: stretch by sampling a separate lattice per axis
            gy = int(cy); gx = int(cx)
            g = np.random.default_rng(seed + o).random((gy, gx))
            ty = np.arange(n) * gy / n; tx = np.arange(n) * gx / n
            y0 = np.floor(ty).astype(int); x0 = np.floor(tx).astype(int)
            fy = ty - y0; fx = tx - x0; fy = fy * fy * (3 - 2 * fy); fx = fx * fx * (3 - 2 * fx)
            y1 = (y0 + 1) % gy; x1 = (x0 + 1) % gx
            a = g[y0][:, x0]; b = g[y0][:, x1]; c = g[y1][:, x0]; d = g[y1][:, x1]
            fy = fy[:, None]; fx = fx[None, :]
            out += amp * ((a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy)
        tot += amp; amp *= 0.5
    return out / tot


def normal_from_height(h, strength=4.0):
    dx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * strength
    dy = (np.roll(h, -1, 0) - np.roll(h, 1, 0)) * strength
    nz = np.ones_like(h); l = np.sqrt(dx * dx + dy * dy + 1)
    n = np.stack([-dx / l, dy / l, nz / l], -1)      # OpenGL (glTF) convention: +Y up in texture
    return Image.fromarray(((n * 0.5 + 0.5) * 255).astype(np.uint8))


def bleed(img):
    a = np.asarray(img).astype(float); al = a[..., 3:4] / 255
    big = Image.fromarray((a[..., :3] * al).astype(np.uint8)).filter(ImageFilter.GaussianBlur(12))
    w = np.asarray(Image.fromarray((al[..., 0] * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(12))).astype(float)[..., None] / 255
    fill = np.asarray(big).astype(float) / np.maximum(w, 1e-3)
    a[..., :3] = a[..., :3] * al + np.clip(fill, 0, 255) * (1 - al)
    return Image.fromarray(a.astype(np.uint8))


def save(img, name, q=88):
    p = os.path.join(OUT, name)
    if img.mode == 'RGBA': img = bleed(img)
    if name.endswith('.png'): img.save(p, optimize=True)
    else: img.convert('RGB').save(p, quality=q)


def colorize(h, stops):
    """Map 0..1 field to colours by linear stops [(t,(r,g,b)),...]."""
    ts = np.array([s[0] for s in stops]); cs = np.array([s[1] for s in stops], float)
    out = np.stack([np.interp(h, ts, cs[:, k]) for k in range(3)], -1)
    return Image.fromarray(np.clip(out, 0, 255).astype(np.uint8))


def norm01(a):
    return (a - a.min()) / (a.max() - a.min() + 1e-9)


# ---------------------------------------------------------------- bark: deep vertical furrows
def bark(n=512):
    ridge = fbm(n, 3, 6, 11, aniso=(1, 6))        # stretched: long vertical plates
    ridge = 1 - np.abs(ridge * 2 - 1)               # ridged
    fine = fbm(n, 16, 4, 12)
    h = norm01(ridge ** 2.2 * 0.8 + fine * 0.25)
    moss = np.clip((fbm(n, 4, 4, 13) - 0.58) * 4, 0, 1) * (1 - h)
    col = np.asarray(colorize(h, [(0, (38, 28, 20)), (0.35, (78, 60, 44)), (0.7, (118, 98, 78)), (1, (150, 132, 112))]), float)
    col = col * (1 - moss[..., None] * 0.6) + np.array([82, 102, 52]) * moss[..., None] * 0.6
    save(Image.fromarray(col.astype(np.uint8)), 'bark.jpg'); save(normal_from_height(h, 9), 'bark_n.jpg')


# ---------------------------------------------------------------- leaves: a card full of small leaves, neutral colour (tinted by season)
def leaf_shape(d, cx, cy, L, W, ang, fill, vein):
    pts = []
    for k in range(25):
        t = k / 24; w = math.sin(math.pi * t) ** 0.8 * W
        pts.append((t * L, w))
    pts += [(t, -w) for (t, w) in reversed(pts)]
    ca, sa = math.cos(ang), math.sin(ang)
    P = [(cx + x * ca - y * sa, cy + x * sa + y * ca) for x, y in pts]
    d.polygon(P, fill=fill)
    d.line([(cx, cy), (cx + L * 0.95 * ca, cy + L * 0.95 * sa)], fill=vein, width=1)


def leaves(n=512, name='leaves', count=170, size=(34, 60), seed=3, twig=True, needle=False):
    img = Image.new('RGBA', (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(img); r = np.random.default_rng(seed)
    c = n / 2
    if twig:   # a few twigs radiating from the card's bottom middle so the leaves attach to something
        for k in range(5):
            a = -math.pi / 2 + (k - 2) * 0.42 + r.normal() * 0.1
            d.line([(c, n * 0.98), (c + math.cos(a) * n * 0.45, n * 0.98 + math.sin(a) * n * 0.8)], fill=(92, 72, 52, 255), width=3)
    for i in range(count):
        # leaves clustered in a round blob, denser in the middle
        rr = (r.random() ** 0.6) * n * 0.44; a = r.random() * 6.283
        x, y = c + math.cos(a) * rr, c + math.sin(a) * rr * 0.92
        L = r.uniform(*size); W = L * r.uniform(0.32, 0.42)
        ang = math.atan2(y - n * 0.98, x - c) + r.normal() * 0.6
        v = int(r.uniform(150, 255)); g = int(v * r.uniform(0.93, 1.0)); b = int(v * r.uniform(0.82, 0.92))
        leaf_shape(d, x - math.cos(ang) * L * 0.1, y - math.sin(ang) * L * 0.1, L, W, ang, (v, g, b, 255), (int(v * 0.75), int(g * 0.75), int(b * 0.7), 255))
    a = np.asarray(img).astype(float)
    # self-shadow: darken leaves under other leaves a little (cheap: blur alpha and use as occlusion)
    occ = np.asarray(img.split()[3].filter(ImageFilter.GaussianBlur(10))).astype(float) / 255
    a[..., :3] *= (1.05 - occ[..., None] * 0.35)
    img = Image.fromarray(np.clip(a, 0, 255).astype(np.uint8))
    save(img, name + '.png')


def needles(n=512, name='needles', seed=5):
    """A fir branch seen from above: a midrib with dense needles both sides, drooping tip. Neutral green-grey."""
    img = Image.new('RGBA', (n, n), (0, 0, 0, 0)); d = ImageDraw.Draw(img); r = np.random.default_rng(seed)
    def branch(x0, y0, x1, y1, w, depth):
        d.line([(x0, y0), (x1, y1)], fill=(90, 74, 58, 255), width=max(1, int(w)))
        L = math.hypot(x1 - x0, y1 - y0); ux, uy = (x1 - x0) / L, (y1 - y0) / L
        for k in range(int(L / 2.2)):
            t = k / (L / 2.2); px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
            for s in (-1, 1):
                nl = (14 + r.random() * 10) * (1 - t * 0.5) * (0.7 if depth else 1)
                a = math.atan2(uy, ux) + s * (0.9 + r.normal() * 0.15)
                v = int(r.uniform(140, 235))
                d.line([(px, py), (px + math.cos(a) * nl, py + math.sin(a) * nl)], fill=(int(v * 0.86), v, int(v * 0.82), 255), width=2)
        if depth:
            for k in range(1, 7):
                t = k / 7; px, py = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
                for s in (-1, 1):
                    a = math.atan2(uy, ux) + s * 0.75; l2 = L * 0.38 * (1 - t * 0.7)
                    branch(px, py, px + math.cos(a) * l2, py + math.sin(a) * l2, w * 0.5, depth - 1)
    branch(n / 2, n * 0.99, n / 2, n * 0.04, 4, 1)
    save(img, name + '.png')


# ---------------------------------------------------------------- house materials
def planks(n=512):
    rows = 8; h = np.zeros((n, n)); col = np.zeros((n, n, 3))
    grain = fbm(n, 2, 6, 21, aniso=(8, 1))           # long horizontal grain
    r = np.random.default_rng(21)
    for k in range(rows):
        y0, y1 = k * n // rows, (k + 1) * n // rows
        tone = r.uniform(0.8, 1.1)
        h[y0:y1] = 0.7 + grain[y0:y1] * 0.3
        h[y0:y0 + 3] = 0.05; h[y1 - 2:y1] = 0.25     # gaps between boards
        base = np.array([152, 112, 76]) * tone
        g = grain[y0:y1, :, None]
        col[y0:y1] = base * (0.78 + g * 0.4)
        col[y0:y0 + 3] = (40, 30, 22)
        bx = int(r.uniform(0, n)); col[y0:y1, bx:bx + 3] = (50, 38, 28); h[y0:y1, bx:bx + 3] = 0.1   # board ends
    save(Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)), 'planks.jpg'); save(normal_from_height(h, 6), 'planks_n.jpg')


def walls(n=512):
    p = np.asarray(Image.open(os.path.join(OUT, 'planks.jpg')), float)
    lum = p.mean(-1, keepdims=True) / 128
    col = np.array([236, 222, 196])[None, None] * (0.78 + 0.25 * np.clip(lum, 0, 1.4))
    weather = fbm(n, 6, 4, 99)[..., None]
    col = col * (0.9 + weather * 0.15)
    save(Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)), 'walls.jpg')


def stone(n=512, name='stone', cells=7, seed=31, tint=(150, 142, 130)):
    """Rounded field stones in mortar (Voronoi)."""
    r = np.random.default_rng(seed); P = r.random((cells * cells, 2)) * n
    yy, xx = np.mgrid[0:n, 0:n]
    best = np.full((n, n), 1e9); second = np.full((n, n), 1e9); idx = np.zeros((n, n), int)
    for i, (px, py) in enumerate(P):
        for ox in (-n, 0, n):
            for oy in (-n, 0, n):
                dd = np.hypot(xx - px - ox, yy - py - oy)
                m = dd < best; second = np.where(m, best, np.minimum(second, dd)); idx = np.where(m, i, idx); best = np.minimum(best, dd)
    edge = second - best
    bump = np.clip(edge / 14, 0, 1) ** 0.5
    fine = fbm(n, 12, 4, seed + 1)
    h = bump * (0.75 + fine * 0.25)
    tones = r.uniform(0.75, 1.15, len(P))[idx]
    base = np.array(tint, float)[None, None] * tones[..., None] * (0.82 + fine[..., None] * 0.35)
    mortar = np.array([96, 90, 82], float)
    col = base * bump[..., None] + mortar * (1 - bump[..., None])
    save(Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)), name + '.jpg'); save(normal_from_height(h, 5), name + '_n.jpg')


def roof(n=512):
    """Overlapping clay/slate-ish tiles (rounded bottoms), rows offset."""
    rows, colsN = 8, 8; h = np.zeros((n, n)); col = np.zeros((n, n, 3)); r = np.random.default_rng(41)
    yy, xx = np.mgrid[0:n, 0:n]; tw = n / colsN; th = n / rows
    fine = fbm(n, 16, 4, 42)
    for k in range(rows):
        off = (k % 2) * tw / 2
        for c in range(-1, colsN + 1):
            cx = c * tw + off + tw / 2; y0 = k * th
            tone = r.uniform(0.78, 1.12)
            lx = (xx - cx) / (tw / 2); ly = (yy - y0) / (th * 1.35)
            inside = (np.abs(lx) < 0.94) & (ly >= 0) & (ly <= 1) & ((ly < 0.75) | (lx ** 2 + ((ly - 0.75) / 0.25) ** 2 < 1))
            hh = 0.3 + ly * 0.7
            m = inside & (hh > h)
            h = np.where(m, hh, h)
            base = np.array([158, 74, 52]) * tone
            col = np.where(m[..., None], base[None, None] * (0.7 + 0.4 * ly[..., None]), col)
    col *= (0.85 + fine[..., None] * 0.3)
    save(Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)), 'roof.jpg'); save(normal_from_height(h, 7), 'roof_n.jpg')


def brick(n=256):
    rows = 8; h = np.ones((n, n)) * 0.2; col = np.full((n, n, 3), (110, 104, 96), float); r = np.random.default_rng(51); fine = fbm(n, 12, 4, 52)
    for k in range(rows):
        y0 = k * n // rows; off = (k % 2) * n // 8
        for c in range(-1, 5):
            x0 = c * n // 4 + off; tone = r.uniform(0.8, 1.15)
            ys, xs = slice(y0 + 3, y0 + n // rows - 2), slice(max(0, x0 + 3), max(0, min(n, x0 + n // 4 - 2)))
            h[ys, xs] = 0.8; col[ys, xs] = np.array([150, 82, 62]) * tone
    col *= (0.8 + fine[..., None] * 0.35)
    save(Image.fromarray(np.clip(col, 0, 255).astype(np.uint8)), 'brick.jpg'); save(normal_from_height(h * (0.85 + fine * 0.15), 5), 'brick_n.jpg')


def wood(n=256):
    """Dark timber beams: plain grain."""
    g = fbm(n, 2, 6, 61, aniso=(10, 1))
    col = colorize(g, [(0, (52, 36, 24)), (0.5, (84, 60, 40)), (1, (110, 82, 56))])
    save(col, 'timber.jpg'); save(normal_from_height(g, 3), 'timber_n.jpg')


# ---------------------------------------------------------------- ground detail (greyscale-ish, multiplied with the season colour)
def ground(n=512):
    # grass: fine blades/speckles; luminance around 1 so the season colour shows through
    fine = fbm(n, 64, 3, 71); mid = fbm(n, 8, 5, 72)
    streak = fbm(n, 32, 3, 73, aniso=(1, 3))
    lum = 0.75 + fine * 0.35 + mid * 0.2 + (streak - 0.5) * 0.25
    hue = (mid - 0.5) * 0.06
    col = np.stack([lum * (1 + hue), lum, lum * (1 - hue)], -1)
    save(Image.fromarray(np.clip(col * 200, 0, 255).astype(np.uint8)), 'grass_d.jpg')
    save(normal_from_height(fine * 0.5 + streak * 0.5, 3), 'grass_n.jpg')
    # dirt / soil with pebbles
    d = fbm(n, 6, 6, 81); peb = np.clip((fbm(n, 48, 2, 82) - 0.62) * 6, 0, 1)
    h = d * 0.6 + peb * 0.6
    col = colorize(d, [(0, (92, 72, 52)), (0.5, (128, 104, 76)), (1, (160, 136, 104))])
    col = np.asarray(col, float) * (1 - peb[..., None] * 0.25) + peb[..., None] * np.array([150, 146, 138]) * 0.25
    save(Image.fromarray(col.astype(np.uint8)), 'dirt.jpg'); save(normal_from_height(h, 5), 'dirt_n.jpg')
    # rock face: layered strata
    st = fbm(n, 3, 6, 91, aniso=(6, 1)); cr = 1 - np.abs(fbm(n, 6, 5, 92) * 2 - 1)
    h = norm01(st * 0.6 + cr ** 3 * 0.5)
    col = colorize(h, [(0, (70, 68, 64)), (0.5, (122, 118, 110)), (1, (170, 166, 156))])
    save(col, 'rock.jpg'); save(normal_from_height(h, 7), 'rock_n.jpg')


if __name__ == '__main__':
    bark(); leaves(); leaves(name='leaves_small', count=260, size=(20, 34), seed=4); needles()
    planks(); walls(); stone(); stone(256, 'cobble', 6, 33, (132, 128, 120)); roof(); brick(); wood(); ground()
    print('ok', sorted(os.listdir(OUT)))
