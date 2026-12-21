"""Generate procedural tree textures (bark, birch bark, foliage core, leaf atlas).

Pure numpy + stdlib PNG writer; run with any Python that has numpy (Blender's
bundled Python works):

    "/d/opt/Blender Foundation/Blender 5.3/5.3/python/bin/python.exe" tools/gen_tree_textures.py

Outputs (assets/textures/):
    bark_albedo.png / bark_normal.png / bark_rough.png       (tiling trunk bark)
    bark_birch_albedo.png / bark_birch_normal.png            (birch trunk)
    foliage_core.png                                         (dense canopy core)
    leaf_atlas.png                                           (4x4 RGBA leaf-sprig atlas)
"""
import os
import struct
import zlib
import math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEX = os.path.join(ROOT, "assets", "textures")
os.makedirs(TEX, exist_ok=True)


# --------------------------------------------------------------------------- png + noise helpers

def save_png(name, arr):
    """arr: HxWx3 or HxWx4 float in 0..1, row 0 = top of image."""
    arr = np.clip(arr, 0.0, 1.0)
    h, w, _c = arr.shape
    if _c == 3:
        arr = np.dstack([arr, np.ones((h, w, 1), np.float32)])
    data = (arr * 255.0 + 0.5).astype(np.uint8)
    rows = bytearray()
    for y in range(h):
        rows.append(0)  # filter type 0
        rows.extend(data[y].tobytes())

    def chunk(tag, payload):
        return struct.pack(">I", len(payload)) + tag + payload + struct.pack(">I", zlib.crc32(tag + payload) & 0xffffffff)

    png = b"\x89PNG\r\n\x1a\n"
    # rows always carry an RGBA tuple after the alpha fill above
    png += chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
    png += chunk(b"IDAT", zlib.compress(bytes(rows), 6))
    png += chunk(b"IEND", b"")
    path = os.path.join(TEX, name)
    with open(path, "wb") as f:
        f.write(png)
    print("[tree_tex] wrote", name, w, "x", h, len(png), "bytes")


def smooth(t):
    return t * t * (3.0 - 2.0 * t)


def clamp01(a):
    return np.clip(a, 0.0, 1.0)


def vnoise(h, w, cy, cx, rng):
    """Periodic bilinear value noise in 0..1."""
    grid = rng.random((cy, cx), dtype=np.float32)
    ys = (np.arange(h, dtype=np.float32) + 0.5) / h * cy
    xs = (np.arange(w, dtype=np.float32) + 0.5) / w * cx
    y0 = np.floor(ys).astype(int) % cy
    x0 = np.floor(xs).astype(int) % cx
    y1 = (y0 + 1) % cy
    x1 = (x0 + 1) % cx
    fy = smooth(ys - np.floor(ys))[:, None]
    fx = smooth(xs - np.floor(xs))[None, :]
    a = grid[y0][:, x0]
    b = grid[y0][:, x1]
    c = grid[y1][:, x0]
    d = grid[y1][:, x1]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(h, w, cy, cx, octaves, rng, gain=0.5):
    out = np.zeros((h, w), np.float32)
    amp, tot = 1.0, 0.0
    for o in range(octaves):
        out += vnoise(h, w, cy * (2 ** o), cx * (2 ** o), rng) * amp
        tot += amp
        amp *= gain
    return out / tot


def blur(a, sigma):
    h, w = a.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    filt = np.exp(-2.0 * (np.pi ** 2) * (sigma ** 2) * (fx * fx + fy * fy))
    return np.fft.irfft2(np.fft.rfft2(a) * filt, s=a.shape).astype(np.float32)


def normal_from_height(hgt, strength=2.0, wrap_x=True, wrap_y=True):
    if wrap_x:
        dx = (np.roll(hgt, -1, axis=1) - np.roll(hgt, 1, axis=1)) * 0.5
    else:
        dx = np.gradient(hgt, axis=1)
    if wrap_y:
        drow = (np.roll(hgt, -1, axis=0) - np.roll(hgt, 1, axis=0)) * 0.5
    else:
        drow = np.gradient(hgt, axis=0)
    nx = -dx * strength
    ny = drow * strength
    nz = np.ones_like(hgt)
    l = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.dstack([nx / l * 0.5 + 0.5, ny / l * 0.5 + 0.5, nz / l * 0.5 + 0.5]).astype(np.float32)


def col_of(stops, t):
    """Piecewise-linear colour lookup. stops: [(pos, (r,g,b)), ...]."""
    out = np.zeros(t.shape + (3,), np.float32)
    for i in range(len(stops) - 1):
        p0, c0 = stops[i]
        p1, c1 = stops[i + 1]
        m = (t >= p0) & (t <= p1) if i == len(stops) - 2 else (t >= p0) & (t < p1)
        k = ((t - p0) / max(p1 - p0, 1e-6))[..., None]
        seg = np.array(c0, np.float32) * (1 - k) + np.array(c1, np.float32) * k
        out = np.where(m[..., None], seg, out)
    out = np.where((t < stops[0][0])[..., None], np.array(stops[0][1], np.float32), out)
    out = np.where((t > stops[-1][0])[..., None], np.array(stops[-1][1], np.float32), out)
    return out


# --------------------------------------------------------------------------- bark

def make_bark():
    S, H = 512, 1024
    rng = np.random.default_rng(202601)
    # long vertical plates: high frequency around (x), low along the trunk (y)
    low = fbm(H, S, 2, 6, 3, rng)
    n1 = fbm(H, S, 5, 26, 4, rng, 0.55)
    n2 = fbm(H, S, 12, 68, 3, rng, 0.55)
    n3 = fbm(H, S, 32, 140, 2, rng, 0.5)
    # fissure field: deep narrow cracks between raised corky plates
    warp = (low - 0.5) * 1.6
    yy = np.arange(H, dtype=np.float32)[:, None] / H
    xx = np.arange(S, dtype=np.float32)[None, :] / S
    # wavy vertical ridges
    ridge1 = np.sin((xx + 0.035 * np.sin(2 * np.pi * (yy * 3.0 + low)) + warp * 0.08) * 2 * np.pi * 11)
    ridge2 = np.sin((xx + 0.025 * np.sin(2 * np.pi * (yy * 5.0 + low * 1.3))) * 2 * np.pi * 23 + 1.7)
    plates = 0.55 + 0.20 * ridge1 + 0.12 * ridge2 + 0.34 * (n1 - 0.5) + 0.22 * (n2 - 0.5) + 0.12 * (n3 - 0.5)
    # horizontal break cracks
    hc = vnoise(H, S, 42, 4, rng)
    hcracks = clamp01((hc - 0.78) * 8.0)
    height = clamp01(plates - 0.28 * hcracks)
    # sharpen relief a little
    height = np.power(clamp01(height), 1.15)
    height = blur(height, 0.6)
    # fine grain
    grain = rng.normal(0.0, 1.0, (H, S)).astype(np.float32)
    grain = blur(grain, 0.5)

    # colour ramp (sRGB authored): crevices nearly black-brown -> weathered grey-brown ridges
    stops = [
        (0.00, (0.032, 0.024, 0.017)),
        (0.22, (0.095, 0.068, 0.045)),
        (0.45, (0.225, 0.170, 0.112)),
        (0.68, (0.375, 0.310, 0.225)),
        (0.86, (0.510, 0.455, 0.360)),
        (1.00, (0.620, 0.565, 0.470)),
    ]
    alb = col_of(stops, height)
    # warm/cool variation per plate
    warmth = fbm(H, S, 6, 18, 3, rng)
    alb *= (0.86 + 0.28 * warmth)[..., None]
    alb += grain[..., None] * 0.022
    # moss / lichen in damp crevices and north faces
    moss_n = fbm(H, S, 3, 12, 4, rng)
    moss = clamp01((moss_n - 0.53) * 4.2) * (0.55 + 0.45 * (1.0 - height))
    moss *= 0.55
    moss_col = np.array([0.205, 0.255, 0.105], np.float32)
    alb = alb * (1 - moss[..., None]) + moss_col * moss[..., None]
    # subtle grey lichen spots
    spots = clamp01((fbm(H, S, 30, 44, 2, rng) - 0.72) * 6.0) * 0.35
    alb = alb * (1 - spots[..., None]) + np.array([0.52, 0.53, 0.47], np.float32) * spots[..., None]
    save_png("bark_albedo.png", alb)

    save_png("bark_normal.png", normal_from_height(height, 9.0))
    rough = clamp01(0.76 + 0.17 * (1.0 - height) + 0.06 * (moss_n - 0.5) + 0.04 * (warmth - 0.5) + grain * 0.015)
    save_png("bark_rough.png", np.dstack([rough, rough, rough]))


def make_birch_bark():
    S, H = 256, 512
    rng = np.random.default_rng(771)
    # horizontal lenticels / dark dashes on cream papery bark
    stripes = vnoise(H, S, 72, 4, rng)
    dashes = vnoise(H, S, 54, 11, rng)
    blotch = fbm(H, S, 4, 6, 3, rng)
    marks = clamp01((stripes - 0.63) * 4.5) * clamp01((dashes - 0.48) * 5.0)
    fine = fbm(H, S, 40, 30, 2, rng)
    base = np.array([0.79, 0.77, 0.71], np.float32)
    alb = np.ones((H, S, 3), np.float32) * base
    alb *= (0.84 + 0.28 * blotch)[..., None]
    alb = alb * (1 - 0.12 * clamp01((fine - 0.55) * 3.0))[..., None]
    alb = alb * (1 - 0.86 * marks[..., None]) + np.array([0.10, 0.085, 0.07], np.float32) * 0.86 * marks[..., None]
    # faint salmon/grey peel patches
    peel = clamp01((blotch - 0.62) * 4.0) * 0.32
    alb = alb * (1 - peel[..., None]) + np.array([0.62, 0.54, 0.46], np.float32) * peel[..., None]
    save_png("bark_birch_albedo.png", alb)
    hgt = 0.5 + 0.35 * (stripes - 0.5) + 0.25 * (fine - 0.5) - 0.55 * marks
    save_png("bark_birch_normal.png", normal_from_height(blur(clamp01(hgt), 0.6), 4.0))


# --------------------------------------------------------------------------- foliage core

def make_foliage_core():
    S = 256
    rng = np.random.default_rng(5150)
    a = fbm(S, S, 12, 12, 4, rng)
    b = fbm(S, S, 44, 44, 3, rng)
    c = fbm(S, S, 5, 5, 2, rng)
    t = clamp01(0.5 + 0.55 * (a - 0.5) + 0.30 * (b - 0.5))
    stops = [
        (0.00, (0.038, 0.060, 0.024)),
        (0.35, (0.080, 0.125, 0.042)),
        (0.62, (0.140, 0.200, 0.062)),
        (0.85, (0.230, 0.290, 0.090)),
        (1.00, (0.330, 0.370, 0.130)),
    ]
    alb = col_of(stops, t)
    alb *= (0.82 + 0.36 * c)[..., None]
    # leaf-like speckle highlights / holes (dark)
    speck = clamp01((b - 0.58) * 5.0)
    alb += speck[..., None] * np.array([0.07, 0.08, 0.025], np.float32)
    holes = clamp01((0.36 - a) * 6.0)
    alb *= (1.0 - 0.55 * holes)[..., None]
    save_png("foliage_core.png", alb)


# --------------------------------------------------------------------------- leaf atlas

def _smoothstep(e0, e1, x):
    t = clamp01((x - e0) / (e1 - e0))
    return t * t * (3.0 - 2.0 * t)


def _blend(dst, rgb, alpha):
    """In-place src-over blend. alpha HxW in 0..1; rgb HxWx3."""
    a = alpha[..., None]
    da = dst[..., 3:4]
    oa = a + da * (1.0 - a)
    dst[..., :3] = np.where(oa > 1e-6, (rgb * a + dst[..., :3] * da * (1.0 - a)) / np.maximum(oa, 1e-6), dst[..., :3])
    dst[..., 3:4] = oa


def _draw_ellipse(dst, cx, cy, rx, ry, angle, color, rng, vein=0.55, soft=1.0, alpha=1.0, edge_dark=0.28):
    """Draw a pointed leaf centred at (cx,cy) with half-length rx, half-width ry."""
    h, w = dst.shape[:2]
    x0 = max(0, int(cx - max(rx, ry) - 2))
    x1 = min(w, int(cx + max(rx, ry) + 3))
    y0 = max(0, int(cy - max(rx, ry) - 2))
    y1 = min(h, int(cy + max(rx, ry) + 3))
    if x1 <= x0 or y1 <= y0:
        return
    ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32)
    dx = xs - cx
    dy = ys - cy
    ca, sa = math.cos(angle), math.sin(angle)
    # local: pu along leaf (base at -1, tip at +1), pv across
    pu = (dx * ca + dy * sa) / rx
    pv = (-dx * sa + dy * ca) / ry
    prof = np.power(np.clip(1.0 - pu * pu, 0.0, 1.0), 0.72)
    wob = 1.0 + 0.06 * np.sin(pu * 5.0 + rng.random() * 6.0)
    # signed distance approx in pixels across edge
    half_w = prof * ry * wob
    edge = (half_w - np.abs(pv) * ry) * soft
    mask = (np.abs(pu) <= 1.0) * _smoothstep(-0.6, 0.9, edge)
    mask = mask * alpha
    # colour: darker toward edge and base, central midrib lighter
    grad = 0.80 + 0.22 * (1.0 - np.abs(pv) ** 1.6) + 0.10 * pu
    grad = grad * (1.0 - edge_dark * (1.0 - _smoothstep(0.0, 0.35, edge)))
    vein_mask = np.exp(-((pv) / 0.075) ** 2) * 0.85
    side = np.exp(-((np.abs(pu) * 1.0 + np.abs(pv) * 0.25 - 0.45) / 0.07) ** 2) * 0.32
    vcol = np.array([min(color[0] * 1.35 + 0.03, 1.0), min(color[1] * 1.30 + 0.03, 1.0), min(color[2] * 1.15 + 0.02, 1.0)], np.float32)
    col = np.array(color, np.float32) * grad[..., None]
    vm = clamp01(vein_mask * vein + side)
    col = col * (1 - vm[..., None]) + vcol * vm[..., None]
    rgb = np.broadcast_to(col, mask.shape + (3,)).copy()
    sub = dst[y0:y1, x0:x1]
    _blend(sub, rgb, mask.astype(np.float32))


def _draw_line(dst, pts, width, color, alpha=1.0):
    h, w = dst.shape[:2]
    col = np.array(color, np.float32)
    for i in range(len(pts) - 1):
        ax, ay = pts[i]
        bx, by = pts[i + 1]
        x0 = max(0, int(min(ax, bx) - width - 2))
        x1 = min(w, int(max(ax, bx) + width + 3))
        y0 = max(0, int(min(ay, by) - width - 2))
        y1 = min(h, int(max(ay, by) + width + 3))
        if x1 <= x0 or y1 <= y0:
            continue
        ys, xs = np.mgrid[y0:y1, x0:x1].astype(np.float32)
        vx, vy = bx - ax, by - ay
        l2 = max(vx * vx + vy * vy, 1e-6)
        t = np.clip(((xs - ax) * vx + (ys - ay) * vy) / l2, 0.0, 1.0)
        px = ax + t * vx
        py = ay + t * vy
        dist = np.sqrt((xs - px) ** 2 + (ys - py) ** 2)
        mask = _smoothstep(width + 0.8, width - 0.4, dist) * alpha
        rgb = np.broadcast_to(col, mask.shape + (3,)).copy()
        _blend(dst[y0:y1, x0:x1], rgb, mask.astype(np.float32))


def _rng_for(cell):
    return np.random.default_rng(4000 + cell * 37)


def make_leaf_cell_broadleaf(cell, variant, rng):
    """Broadleaf sprig: curved twig with 6-11 leaves filling most of the cell."""
    size = 256
    img = np.zeros((size, size, 4), np.float32)
    # palette in sRGB: realistic muted greens, occasional yellow/lighter leaves
    palettes = [
        [(0.14, 0.24, 0.075), (0.19, 0.30, 0.09), (0.24, 0.34, 0.10), (0.31, 0.38, 0.115)],
        [(0.11, 0.20, 0.065), (0.16, 0.27, 0.08), (0.22, 0.32, 0.095), (0.29, 0.37, 0.12)],
        [(0.16, 0.26, 0.085), (0.22, 0.33, 0.10), (0.30, 0.39, 0.13), (0.39, 0.43, 0.15)],
        [(0.12, 0.23, 0.08), (0.18, 0.30, 0.10), (0.25, 0.36, 0.12), (0.34, 0.41, 0.14)],
    ]
    pal = palettes[variant % len(palettes)]
    # twig from bottom-centre curving up to corner-ish
    p0 = np.array([size * 0.30 + rng.uniform(-10, 10), size * 0.93])
    p1 = np.array([size * 0.52 + rng.uniform(-14, 14), size * 0.55])
    p2 = np.array([size * 0.64 + rng.uniform(-18, 18), size * 0.12 + rng.uniform(0, 12)])
    twig = []
    for k in range(21):
        t = k / 20.0
        q = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2
        twig.append((float(q[0]), float(q[1])))
    _draw_line(img, twig, 2.6, (0.20, 0.15, 0.09), 1.0)
    n_leaves = 8 + variant % 4
    for i in range(n_leaves):
        t = 0.10 + 0.82 * (i + 0.5) / n_leaves
        q = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2
        # tangent of twig
        dq = 2 * (1 - t) * (p1 - p0) + 2 * t * (p2 - p1)
        base_ang = math.atan2(dq[1], dq[0])
        side = -1.0 if i % 2 == 0 else 1.0
        ang = base_ang + side * rng.uniform(0.65, 1.25)
        # leaves get larger toward the middle, smaller at tip
        size_k = 0.70 + 0.45 * math.sin(math.pi * min(max(t, 0.1), 0.9))
        rx = rng.uniform(40, 58) * size_k * (0.85 if variant % 2 else 1.0)
        ry = rx * rng.uniform(0.32, 0.42)
        # petiole
        lx = q[0] + math.cos(ang) * rx * 0.95
        ly = q[1] + math.sin(ang) * rx * 0.95
        _draw_line(img, [(q[0], q[1]), (lx, ly)], 1.6, (0.21, 0.17, 0.08), 1.0)
        col = pal[rng.integers(0, len(pal))] + rng.normal(0, 0.025, 3)
        _draw_ellipse(img, lx, ly, rx, ry, ang, tuple(clamp01(np.array(col, np.float32))), rng,
                      vein=0.62, edge_dark=0.30)
    # terminal leaf
    tip = np.array(twig[-1])
    ang = math.atan2(p2[1] - p1[1], p2[0] - p1[0]) + rng.uniform(-0.25, 0.25)
    rx = rng.uniform(42, 56)
    col = tuple(clamp01(np.array(pal[1], np.float32) + rng.normal(0, 0.02, 3)))
    _draw_ellipse(img, tip[0] + math.cos(ang) * rx * 0.8, tip[1] + math.sin(ang) * rx * 0.8, rx, rx * 0.36, ang, col, rng)
    # clip to cell with 8px transparent margin for mip safety
    _clip_border(img, 6)
    return img


def make_leaf_cell_conifer(cell, variant, rng):
    """Conifer needle spray: a central woody twig with dense needles."""
    size = 256
    img = np.zeros((size, size, 4), np.float32)
    # branch centered vertically? Card UVs orient branch along cell; twig from bottom to top
    xmid = size * 0.5 + rng.uniform(-10, 10)
    p0 = np.array([xmid + rng.uniform(-8, 8), size * 0.96])
    p1 = np.array([size * 0.5 + rng.uniform(-10, 10), size * 0.5])
    p2 = np.array([size * 0.5 + rng.uniform(-12, 12), size * 0.06])
    pts = []
    for k in range(25):
        t = k / 24.0
        q = (1 - t) ** 2 * p0 + 2 * (1 - t) * t * p1 + t * t * p2
        pts.append((float(q[0]), float(q[1])))
    _draw_line(img, pts, 2.2, (0.19, 0.13, 0.075), 1.0)
    palette = [
        (0.085, 0.155, 0.085),
        (0.105, 0.190, 0.095),
        (0.130, 0.225, 0.105),
        (0.165, 0.265, 0.115),
    ]
    n = 26 + variant * 2
    for i in range(n):
        t = 0.04 + 0.92 * i / (n - 1)
        idx = min(int(t * 24), 23)
        q = pts[idx]
        # needle direction: out and up (toward tip) at ~35-65 deg each side
        side = -1.0 if i % 2 == 0 else 1.0
        ang = -math.pi * 0.5 + side * rng.uniform(0.62, 1.05)
        length = rng.uniform(38, 68) * (0.70 + 0.35 * math.sin(math.pi * max(t, 0.05)))
        end = (q[0] + math.cos(ang) * length, q[1] + math.sin(ang) * length)
        col = palette[rng.integers(0, len(palette))]
        s = rng.uniform(0.85, 1.15)
        col = (col[0] * s, col[1] * s, col[2] * s)
        _draw_line(img, [q, end], rng.uniform(1.15, 1.65), col, 0.96)
    _clip_border(img, 6)
    return img


def make_leaf_cell_shrub(cell, variant, rng):
    """Bushy cluster: several twigs with many small leaves."""
    size = 256
    img = np.zeros((size, size, 4), np.float32)
    palette = [
        (0.16, 0.27, 0.085), (0.21, 0.33, 0.10), (0.27, 0.37, 0.12),
        (0.33, 0.40, 0.14), (0.13, 0.23, 0.075),
    ]
    n_twigs = 3 + variant % 2
    for k in range(n_twigs):
        base = np.array([size * rng.uniform(0.35, 0.65), size * 0.94])
        tip = np.array([size * rng.uniform(0.14, 0.86), size * rng.uniform(0.10, 0.42)])
        ctrl = np.array([size * rng.uniform(0.2, 0.8), size * rng.uniform(0.45, 0.65)])
        path = []
        for j in range(15):
            t = j / 14.0
            q = (1 - t) ** 2 * base + 2 * (1 - t) * t * ctrl + t * t * tip
            path.append((float(q[0]), float(q[1])))
        _draw_line(img, path, 1.8, (0.19, 0.14, 0.085), 1.0)
        leaves = 7 + variant % 3
        for j in range(leaves):
            t = 0.18 + 0.80 * (j + 0.5) / leaves
            idx = min(int(t * 14), 13)
            q = path[idx]
            ang = math.atan2(tip[1] - ctrl[1], tip[0] - ctrl[0]) + (-1 if j % 2 else 1) * rng.uniform(0.7, 1.4)
            rx = rng.uniform(20, 34)
            ry = rx * rng.uniform(0.40, 0.52)
            lx = q[0] + math.cos(ang) * rx * 0.9
            ly = q[1] + math.sin(ang) * rx * 0.9
            col = tuple(clamp01(np.array(palette[rng.integers(0, len(palette))], np.float32) + rng.normal(0, 0.02, 3)))
            _draw_ellipse(img, lx, ly, rx, ry, ang, col, rng, vein=0.5, edge_dark=0.25)
        # terminal sprig
        ang = rng.uniform(0, 2 * math.pi)
        col = tuple(clamp01(np.array(palette[1], np.float32) + rng.normal(0, 0.02, 3)))
        _draw_ellipse(img, tip[0], tip[1], 26, 11, ang, col, rng, vein=0.45)
    _clip_border(img, 6)
    return img


def _clip_border(img, m):
    img[:m, :, :] = 0.0
    img[-m:, :, :] = 0.0
    img[:, :m, :] = 0.0
    img[:, -m:, :] = 0.0


def make_leaf_atlas():
    size = 1024
    cell = 256
    atlas = np.zeros((size, size, 4), np.float32)
    for ci in range(16):
        row, col = ci // 4, ci % 4
        rng = _rng_for(ci)
        if ci < 8:
            img = make_leaf_cell_broadleaf(ci, ci, rng)
        elif ci < 12:
            img = make_leaf_cell_conifer(ci, ci - 8, rng)
        else:
            img = make_leaf_cell_shrub(ci, ci - 12, rng)
        atlas[row * cell:(row + 1) * cell, col * cell:(col + 1) * cell] = img
    # leave cells readable; zero rgb where alpha ~0 to avoid black fringe
    atlas[..., :3] *= (atlas[..., 3:4] > 0.01)
    print("[tree_tex] leaf atlas coverage alpha>0.5:", float((atlas[..., 3] > 0.5).mean()))
    save_png("leaf_atlas.png", atlas)


def main():
    make_bark()
    make_birch_bark()
    make_foliage_core()
    make_leaf_atlas()
    print("[tree_tex] done")


if __name__ == "__main__":
    main()
