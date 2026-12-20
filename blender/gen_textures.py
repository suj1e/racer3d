"""Procedural PBR texture set for Racer3D (run inside Blender).

    /Applications/Blender.app/Contents/MacOS/Blender -b --python blender/gen_textures.py

Everything is generated with numpy (no external image assets) and saved as PNG
into assets/textures/.  Albedo maps are authored in sRGB, normal/roughness maps
are raw data.  All noise is periodic so the maps tile seamlessly.
"""
import os
import sys
import math
import numpy as np
import bpy

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEX = os.path.join(ROOT, "assets", "textures")
TMP = os.path.join(ROOT, "blender", "_tmp_text")
os.makedirs(TEX, exist_ok=True)
os.makedirs(TMP, exist_ok=True)
sys.path.insert(0, HERE)

# --------------------------------------------------------------------------- utils


def save_png(name, arr):
    """arr: HxWx3 or HxWx4 float in 0..1, row 0 = top of image."""
    h, w = arr.shape[:2]
    if arr.shape[2] == 3:
        arr = np.dstack([arr, np.ones((h, w, 1), np.float32)])
    img = bpy.data.images.new(name, width=w, height=h, alpha=True, float_buffer=False)
    img.pixels.foreach_set(np.ascontiguousarray(arr[::-1]).astype(np.float32).ravel())
    img.filepath_raw = os.path.join(TEX, name)
    img.file_format = "PNG"
    img.save()
    bpy.data.images.remove(img)
    print("[tex] wrote", name, w, "x", h)


def load_png_raw(path):
    img = bpy.data.images.load(path)
    img.colorspace_settings.name = "Non-Color"
    w, h = img.size
    buf = np.empty(w * h * 4, dtype=np.float32)
    img.pixels.foreach_get(buf)
    bpy.data.images.remove(img)
    return buf.reshape(h, w, 4)[::-1].copy()


def smooth(t):
    return t * t * (3.0 - 2.0 * t)


def value_noise(h, w, cy, cx, rng):
    gy = rng.random((cy, cx), dtype=np.float32)
    ys = (np.arange(h, dtype=np.float32) + 0.5) / h * cy
    xs = (np.arange(w, dtype=np.float32) + 0.5) / w * cx
    y0 = np.floor(ys).astype(int) % cy
    y1 = (y0 + 1) % cy
    fy = smooth(ys - np.floor(ys))[:, None]
    x0 = np.floor(xs).astype(int) % cx
    x1 = (x0 + 1) % cx
    fx = smooth(xs - np.floor(xs))[None, :]
    a = gy[np.ix_(y0, x0)]
    b = gy[np.ix_(y0, x1)]
    c = gy[np.ix_(y1, x0)]
    d = gy[np.ix_(y1, x1)]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def fbm(h, w, cells, octaves, rng, gain=0.5, aspect=1.0, lac=2.0):
    tot = np.zeros((h, w), np.float32)
    amp = 1.0
    norm = 0.0
    c = float(cells)
    for _ in range(octaves):
        cy = max(1, int(round(c / aspect)))
        cx = max(1, int(round(c)))
        tot += amp * value_noise(h, w, cy, cx, rng)
        norm += amp
        amp *= gain
        c *= lac
    return tot / norm


def blur(a, sigma, wrap_x=True, wrap_y=True):
    if sigma <= 0:
        return a
    h, w = a.shape
    fy = np.fft.fftfreq(h)[:, None]
    fx = np.fft.rfftfreq(w)[None, :]
    filt = np.exp(-2.0 * (np.pi ** 2) * (sigma ** 2) * (fx * fx + fy * fy))
    return np.fft.irfft2(np.fft.rfft2(a) * filt, s=a.shape).astype(np.float32)


def normal_from_height(h, strength=2.0, wrap_x=True, wrap_y=True):
    """Tangent-space normal map (OpenGL/Blender/Godot convention). H rows top->down."""
    if wrap_x:
        dx = (np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)) * 0.5
    else:
        dx = np.gradient(h, axis=1)
    if wrap_y:
        drow = (np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)) * 0.5
    else:
        drow = np.gradient(h, axis=0)
    nx = -dx * strength
    ny = drow * strength
    nz = np.ones_like(h)
    l = np.sqrt(nx * nx + ny * ny + nz * nz)
    return np.dstack([nx / l * 0.5 + 0.5, ny / l * 0.5 + 0.5, nz / l * 0.5 + 0.5]).astype(np.float32)


def rgb(r, g, b):
    return np.array([r, g, b], np.float32) / 255.0


def gray3(a):
    return np.dstack([a, a, a])


def clamp01(a):
    return np.clip(a, 0.0, 1.0)


# --------------------------------------------------------------------------- asphalt

def make_asphalt():
    S = 1024
    rng = np.random.default_rng(11)
    macro = fbm(S, S, 3, 5, rng)
    mid = fbm(S, S, 14, 4, rng)
    dust = fbm(S, S, 4, 3, rng)
    grain = rng.normal(0.0, 1.0, (S, S)).astype(np.float32)
    grain_b = blur(grain, 0.7)
    stone = clamp01((grain - 0.95) * 2.4) * (0.55 + 0.45 * mid)
    pit = clamp01((-grain - 1.05) * 2.2) * 0.8

    # cracks: wandering vertical-ish seams (wrap along y)
    yy = np.arange(S, dtype=np.float32)[:, None] / S
    xx = np.arange(S, dtype=np.float32)[None, :] / S
    crack = np.zeros((S, S), np.float32)
    for k, (x0, amp, freq, thick) in enumerate([(0.18, 0.030, 2.0, 0.0018), (0.63, 0.022, 3.0, 0.0014), (0.86, 0.034, 1.0, 0.0013)]):
        cx = x0 + amp * np.sin(2 * np.pi * (freq * yy + 0.13 * k)) + 0.35 * amp * np.sin(2 * np.pi * (freq * 2.7 * yy + 0.41 + k))
        dx = np.abs(xx - cx) * np.sqrt(1.0 + (2 * np.pi * freq * amp * np.cos(2 * np.pi * (freq * yy + 0.13 * k))) ** 2)
        seg = clamp01(1.0 - dx / thick)
        g1 = value_noise(1, 8, 1, 8, np.random.default_rng(90 + k))[0]
        g1 = np.interp(np.arange(S) / S * 8.0, np.arange(9), np.append(g1, g1[0]))
        gate = clamp01((g1 - 0.35) * 5.0)[:, None]
        crack = np.maximum(crack, seg * gate)
    # tar repair seam (horizontal, wavy)
    seam_y = 0.52 + 0.008 * np.sin(2 * np.pi * (xx * 2.0))
    seam = clamp01(1.0 - np.abs(yy - seam_y) / 0.010)
    seam = blur(seam, 0.6)

    base = 60.0 + (macro - 0.5) * 20.0 + (mid - 0.5) * 12.0
    col = np.zeros((S, S, 3), np.float32)
    col[..., 0] = base + 2.0
    col[..., 1] = base + 1.0
    col[..., 2] = base - 1.0
    col += stone[..., None] * np.array([96, 90, 80], np.float32)
    col -= pit[..., None] * 26.0
    col += (dust[..., None] - 0.5) * np.array([22, 14, 4], np.float32)
    col -= (crack * 0.55)[..., None] * base[..., None]
    col = col * (1.0 - seam[..., None] * 0.45) + seam[..., None] * (base * 0.42)[..., None] * np.array([1.0, 0.98, 0.95])
    # faint broad rubbered-in racing surface strip
    groove = np.exp(-((yy - 0.5) / 0.22) ** 2) * 0.10
    col *= (1.0 - groove[..., None])
    col = clamp01(col / 255.0)
    save_png("asphalt_albedo.png", col)

    height = 0.50 + grain_b * 0.10 + stone * 0.55 - pit * 0.35 + (mid - 0.5) * 0.35 + (macro - 0.5) * 0.25 - crack * 1.4 - seam * 0.35
    height = blur(height, 0.5)
    save_png("asphalt_normal.png", normal_from_height(height, 3.2))

    rough = 0.88 + (macro - 0.5) * 0.10 + (mid - 0.5) * 0.06 - stone * 0.16 + pit * 0.06 - crack * 0.1 - seam * 0.24
    save_png("asphalt_rough.png", gray3(clamp01(rough)))


# --------------------------------------------------------------------------- grass

def make_grass():
    S = 1024
    rng = np.random.default_rng(21)
    macro = fbm(S, S, 3, 5, rng)
    mid = fbm(S, S, 12, 4, rng)
    fine = rng.random((S, S)).astype(np.float32)
    fine = blur(fine, 0.9)
    fine = (fine - fine.min()) / (fine.max() - fine.min())
    blades = fbm(S, S, 180, 2, rng, gain=0.6)

    yy = np.arange(S, dtype=np.float32)[:, None] / S
    xx = np.arange(S, dtype=np.float32)[None, :] / S
    # mowing stripes (6 bands along x) with soft edges, plus faint perpendicular banding
    stripe = np.sin(2 * np.pi * 6.0 * xx + 0.6 * np.sin(2 * np.pi * yy * 2.0))
    stripe = smooth(clamp01(stripe * 0.5 + 0.5)) - 0.5
    dry = clamp01((macro - 0.52) * 3.0)
    lush = np.array([58, 90, 38], np.float32)
    olive = np.array([103, 112, 48], np.float32)
    col = lush[None, None, :] * (1 - dry[..., None]) + olive[None, None, :] * dry[..., None]
    tone = 0.82 + 0.36 * mid + 0.22 * (fine - 0.5) + 0.12 * (blades - 0.5)
    col = col * tone[..., None]
    col *= (1.0 + stripe[..., None] * 0.11)
    col += (macro[..., None] - 0.5) * np.array([16, 18, 4], np.float32)
    save_png("grass_albedo.png", clamp01(col / 255.0))

    height = 0.5 + (blades - 0.5) * 0.9 + (fine - 0.5) * 0.25 + (mid - 0.5) * 0.3
    save_png("grass_normal.png", normal_from_height(height, 2.4))


# --------------------------------------------------------------------------- carbon fibre

def make_carbon():
    S = 512
    tows = 16           # 16 tows per tile
    tw = S // tows      # 32 px per tow
    yy, xx = np.mgrid[0:S, 0:S].astype(np.float32)
    fx = (xx % tw) / tw
    fy = (yy % tw) / tw
    ci = (xx // tw).astype(int)
    cj = (yy // tw).astype(int)
    # 2x2 twill: warp (vertical fibres) on top when ((ci + cj) % 4) < 2
    warp_top = (((ci + cj) % 4) < 2)
    profile_x = np.sin(np.pi * fx) ** 0.55
    profile_y = np.sin(np.pi * fy) ** 0.55
    # fibre waviness along the tow direction
    wave = 0.5 + 0.5 * np.cos(2 * np.pi * ((yy / S) * tows * 2.0 + 0.3 * np.sign(np.sin(np.pi * fx))))
    wave2 = 0.5 + 0.5 * np.cos(2 * np.pi * ((xx / S) * tows * 2.0 + 0.3 * np.sign(np.sin(np.pi * fy))))
    height = np.where(warp_top, profile_x * (0.72 + 0.28 * wave), profile_y * (0.72 + 0.28 * wave2))
    # overlap shading: tows dip under neighbours at edges
    height = height * 0.85 + 0.1
    # fine fibre striations
    rng = np.random.default_rng(31)
    stri_x = value_noise(S, S, S // 2, 96, rng)
    stri_y = value_noise(S, S, 96, S // 2, rng)
    fib = np.where(warp_top, stri_x, stri_y)
    height = height + (fib - 0.5) * 0.08
    height = blur(height, 0.6)
    save_png("carbon_normal.png", normal_from_height(height, 5.0))

    sheen = np.where(warp_top, 0.95, 0.72) * (0.80 + 0.35 * fib)
    base = 10.0 + height * 12.0
    col = np.dstack([base * 0.97 * sheen, base * 0.97 * sheen, base * 1.0 * sheen]) / 255.0
    save_png("carbon_albedo.png", clamp01(col))
    rough = 0.40 + (1.0 - height) * 0.18 + np.where(warp_top, -0.05, 0.05)
    save_png("carbon_rough.png", gray3(clamp01(rough)))


# --------------------------------------------------------------------------- tyre tread

def make_tire_tread():
    W, H = 1024, 256
    vv = ((np.arange(H, dtype=np.float32) + 0.5) / H)[:, None]   # V across tread (rows = v)
    uu = ((np.arange(W, dtype=np.float32) + 0.5) / W)[None, :]
    V = np.broadcast_to(vv, (H, W)).copy()
    U = np.broadcast_to(uu, (H, W)).copy()
    height = np.ones((H, W), np.float32)

    def circ_groove(vc, halfw, power=2.4):
        return clamp01(np.abs((V - vc) / halfw) ** power)

    for vc, hw in [(0.20, 0.034), (0.40, 0.026), (0.60, 0.026), (0.80, 0.034)]:
        height *= circ_groove(vc, hw)

    def lateral(rib0, rib1, period, width, slope, phase):
        p = (np.arange(W, dtype=np.float32)[None, :] + slope * (V * H) + phase) % period
        d = np.minimum(p, period - p)
        prof = clamp01(d / width)
        inrib = (V >= rib0) & (V <= rib1)
        return np.where(inrib, prof, 1.0)

    # shoulders: angled tread blocks; inner ribs: fine sipes
    height *= lateral(0.0, 0.175, 72.0, 9.0, 0.55, 0.0) ** 0.8
    height *= lateral(0.0, 0.175, 72.0, 18.0, 0.55, 36.0) ** 2.2   # shallower notch between blocks
    height *= lateral(0.825, 1.0, 72.0, 9.0, -0.55, 20.0) ** 0.8
    height *= lateral(0.825, 1.0, 72.0, 18.0, -0.55, 56.0) ** 2.2
    height *= lateral(0.225, 0.372, 36.0, 3.6, 0.28, 8.0) ** 0.7
    height *= lateral(0.225, 0.372, 72.0, 3.0, -0.22, 40.0) ** 0.7
    height *= lateral(0.628, 0.775, 36.0, 3.6, -0.28, 22.0) ** 0.7
    height *= lateral(0.628, 0.775, 72.0, 3.0, 0.22, 55.0) ** 0.7
    height *= lateral(0.432, 0.568, 36.0, 3.2, 0.35, 4.0) ** 0.7
    height *= lateral(0.432, 0.568, 36.0, 2.4, -0.35, 22.0) ** 0.7

    rng = np.random.default_rng(41)
    noise = fbm(H, W, 24, 3, rng, aspect=0.25)
    fine = rng.normal(0, 1, (H, W)).astype(np.float32)
    height = clamp01(height * 0.94 + 0.045 + (noise - 0.5) * 0.05)
    # shoulder rounding at the very edges
    edge = clamp01(np.minimum(V, 1 - V) / 0.035)
    height = height * (0.55 + 0.45 * edge)
    height_b = blur(height, 0.8)

    normal = normal_from_height(height_b, 7.5, wrap_x=True, wrap_y=False)
    save_png("tire_tread_normal.png", normal)

    wear = clamp01(height * 1.15 - 0.15)
    base = 13.0 + wear * 24.0 + (noise - 0.5) * 7.0 + fine * 1.6
    col = np.dstack([base * 1.0, base * 0.99, base * 1.02]) / 255.0
    dust = fbm(H, W, 8, 3, rng, aspect=0.25)
    col += ((dust - 0.5) * 0.035)[..., None] * np.array([1.0, 0.92, 0.8])
    save_png("tire_tread_albedo.png", clamp01(col))
    rough = 0.93 - wear * 0.15 + (fine * 0.015)
    save_png("tire_tread_rough.png", gray3(clamp01(rough)))


# --------------------------------------------------------------------------- tyre sidewall

def make_tire_sidewall():
    import text_render
    W, H = 2048, 256
    main_path = os.path.join(TMP, "side_main.png")
    small_path = os.path.join(TMP, "side_small.png")
    text_render.render_text_line("RACER3D  SPORT", main_path, 480, 70,
                                 text_render.FONT_DIN_COND, text_height=0.72, spacing=1.08)
    text_render.render_text_line("265/35 R19    TREADWEAR 280", small_path, 460, 40,
                                 text_render.FONT_AVENIR_COND, text_height=0.62, spacing=1.04)
    main = load_png_raw(main_path)[..., 3]
    small = load_png_raw(small_path)[..., 3]

    rng = np.random.default_rng(51)
    V = (np.arange(H, dtype=np.float32)[:, None] + 0.5) / H
    U = (np.arange(W, dtype=np.float32)[None, :] + 0.5) / W
    macro = fbm(H, W, 6, 4, rng, aspect=8.0)
    fine = rng.normal(0, 1, (H, W)).astype(np.float32)

    # raised rings: rim protector bead and shoulder rib
    ring = np.exp(-((V - 0.96) / 0.035) ** 2) + 0.8 * np.exp(-((V - 0.10) / 0.028) ** 2) + 0.3 * np.exp(-((V - 0.90) / 0.012) ** 2)
    base = 27.0 + (macro - 0.5) * 10.0 + fine * 1.8 + ring * 9.0
    col = np.dstack([base, base * 0.99, base * 1.02]) / 255.0

    # place lettering twice around the circumference
    mask = np.zeros((H, W), np.float32)
    for cx in (341, 1024, 1707):
        x0 = cx - main.shape[1] // 2
        y0 = 98
        mask[y0:y0 + main.shape[0], x0:x0 + main.shape[1]] = np.maximum(mask[y0:y0 + main.shape[0], x0:x0 + main.shape[1]], main)
        xs0 = cx - small.shape[1] // 2
        ys0 = 176
        mask[ys0:ys0 + small.shape[0], xs0:xs0 + small.shape[1]] = np.maximum(mask[ys0:ys0 + small.shape[0], xs0:xs0 + small.shape[1]], small * 0.80)
    mask = clamp01(mask)
    mask_soft = blur(mask, 1.0, wrap_y=False)
    letter = rgb(196, 192, 178)
    # slight rubber grain through the paint
    col_a = col * (1 - mask[..., None] * 0.82) + (letter[None, None, :] * (0.80 + 0.22 * (macro[..., None] - 0.5))) * (mask[..., None] * 0.82)
    save_png("tire_sidewall_albedo.png", clamp01(col_a))

    height = 0.35 + ring * 0.55 + mask_soft * 0.45 + (macro - 0.5) * 0.2 + fine * 0.03
    height = blur(height, 1.0)
    save_png("tire_sidewall_normal.png", normal_from_height(height, 4.5, wrap_x=True, wrap_y=False))


# --------------------------------------------------------------------------- curb

def make_curb():
    W, H = 512, 128
    rng = np.random.default_rng(61)
    U = (np.arange(W, dtype=np.float32)[None, :] + 0.5) / W
    V = (np.arange(H, dtype=np.float32)[:, None] + 0.5) / H
    block = np.floor(U * 4).astype(int) % 4
    red = (block % 2 == 0)
    col = np.where(red[..., None], np.array([190, 30, 26], np.float32)[None, None, :], np.array([226, 222, 212], np.float32)[None, None, :])
    col = np.broadcast_to(col, (H, W, 3)).copy()
    macro = fbm(H, W, 8, 4, rng, aspect=4.0)
    fine = rng.normal(0, 1, (H, W)).astype(np.float32)
    # concrete borders at both edges of the curb
    edge = clamp01((np.abs(V - 0.5) - 0.40) / 0.07)
    concrete = np.array([150, 146, 136], np.float32)
    wear = clamp01((macro - 0.45) * 2.4)
    col = col * (1 - edge[..., None]) + concrete[None, None, :] * edge[..., None]
    col *= (0.80 + 0.28 * macro + 0.05 * fine)[..., None]
    col = col * (1 - wear[..., None] * 0.45) + concrete[None, None, :] * (wear[..., None] * 0.45)
    col *= (1 - edge[..., None] * 0.06)
    # joint lines between blocks
    joint = np.exp(-((((U * 4) % 1.0) - 0.0) ** 4) * 4000.0) + np.exp(-(((1.0 - ((U * 4) % 1.0)) ** 4) * 4000.0) * 0.0)
    joint = clamp01(np.exp(-(np.minimum((U * 4) % 1.0, 1.0 - (U * 4) % 1.0) / 0.012) ** 2))
    col *= (1 - 0.55 * joint[..., None] * (1 - edge[..., None] * 0.6))
    # rubber scuffs along the driving direction
    scuff = fbm(H, W, 3, 3, rng, aspect=5.0)
    scuff_mask = clamp01((scuff - 0.56) * 4.0) * np.exp(-((V - 0.48) / 0.22) ** 2)
    col *= (1 - 0.38 * scuff_mask[..., None])
    save_png("curb_albedo.png", clamp01(col / 255.0))

    height = 0.5 + (macro - 0.5) * 0.3 + fine * 0.05 - joint * 0.5 - edge * 0.15
    save_png("curb_normal.png", normal_from_height(blur(height, 0.8), 3.0))


# --------------------------------------------------------------------------- start/finish checker

def make_checker():
    W, H = 1024, 128
    rng = np.random.default_rng(71)
    xx = np.arange(W)[None, :] // 64
    yy = np.arange(H)[:, None] // 64
    white = ((xx + yy) % 2 == 0).astype(np.float32)
    white = np.broadcast_to(white, (H, W)).copy()
    grain = rng.normal(0, 1, (H, W)).astype(np.float32)
    macro = fbm(H, W, 10, 4, rng, aspect=4.0)
    micro = fbm(H, W, 120, 2, rng, aspect=4.0)
    c_white = rgb(236, 233, 226)
    c_black = rgb(22, 22, 24)
    col = white[..., None] * c_white + (1 - white[..., None]) * c_black
    # rubber / wear blends towards asphalt tones
    asphalt = rgb(64, 64, 66)
    wear = clamp01((macro - 0.52) * 3.0) * 0.55 + 0.10
    col = col * (1 - wear[..., None] * 0.8) + asphalt[None, None, :] * (wear[..., None] * 0.8)
    speck = clamp01((grain - 0.9) * 2.0) * 0.25 * (1 - white * 0.5)
    col *= (0.88 + 0.2 * macro + 0.10 * micro + speck * 0.4)[..., None]
    save_png("checker_albedo.png", clamp01(col))


# --------------------------------------------------------------------------- rubber / skid decal (RGBA)

def make_rubber_decal():
    W, H = 256, 512
    rng = np.random.default_rng(81)
    U = (np.arange(W, dtype=np.float32)[None, :] + 0.5) / W
    streaks = fbm(H, W, 2, 4, rng, gain=0.55, aspect=0.08)   # long streaks along V
    patch = fbm(H, W, 3, 3, rng, aspect=0.25)
    fall = clamp01(1.0 - np.abs(U - 0.5) / 0.5) ** 0.7
    a = fall * clamp01((streaks - 0.38) * 2.6) * (0.35 + 0.65 * streak_boost(patch))
    a = clamp01(a * 0.80)
    col = np.ones((H, W, 3), np.float32) * rgb(14, 13, 13)
    out = np.dstack([col, a[..., None]])
    save_png("rubber_decal.png", out)


def streak_boost(p):
    return clamp01(p * 1.4)


# --------------------------------------------------------------------------- concrete

def make_concrete():
    S = 512
    rng = np.random.default_rng(91)
    macro = fbm(S, S, 3, 5, rng)
    mid = fbm(S, S, 14, 4, rng)
    fine = rng.normal(0, 1, (S, S)).astype(np.float32)
    yy = np.arange(S, dtype=np.float32)[:, None] / S
    xx = np.arange(S, dtype=np.float32)[None, :] / S
    base = 148.0 + (macro - 0.5) * 26.0 + (mid - 0.5) * 18.0 + fine * 2.2
    col = np.dstack([base * 1.0, base * 0.985, base * 0.95]) / 255.0
    # water stains running down
    stain = clamp01((fbm(S, S, 5, 4, rng, aspect=0.2) - 0.52) * 3.0)
    col *= (1 - 0.22 * stain[..., None])
    # panel joints every 128 px in y, one vertical joint at x=0
    joint_y = clamp01(np.exp(-(np.minimum(yy % 0.25, 0.25 - (yy % 0.25)) / 0.004) ** 2))
    joint_x = clamp01(np.exp(-(np.minimum(xx % 0.5, 0.5 - (xx % 0.5)) / 0.004) ** 2))
    joint = np.maximum(joint_y, joint_x)
    col *= (1 - 0.42 * joint[..., None])
    # form-tie holes
    holes = np.zeros((S, S), np.float32)
    for cy in (64, 192, 320, 448):
        for cx in (64, 192, 320, 448):
            holes = np.maximum(holes, np.exp(-((xx * S - cx) ** 2 + (yy * S - cy) ** 2) / 18.0))
    col *= (1 - 0.35 * holes[..., None])
    save_png("concrete_albedo.png", clamp01(col))
    height = 0.5 + (macro - 0.5) * 0.3 + (mid - 0.5) * 0.5 + fine * 0.05 - joint * 0.4 - holes * 0.6
    save_png("concrete_normal.png", normal_from_height(blur(height, 0.7), 2.8))
    rough = 0.86 + (macro - 0.5) * 0.12 + (mid - 0.5) * 0.06
    save_png("concrete_rough.png", gray3(clamp01(rough)))


# --------------------------------------------------------------------------- main

def main():
    make_asphalt()
    make_grass()
    make_carbon()
    make_tire_tread()
    make_tire_sidewall()
    make_curb()
    make_checker()
    make_rubber_decal()
    make_concrete()
    print("[tex] all textures generated in", TEX)


if __name__ == "__main__":
    main()
