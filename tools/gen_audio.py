"""Synthesize every Racer3D sound effect, loop and music track from scratch.

Pure Python (stdlib only) -> WAV assets committed under assets/audio/.
Run:

    python tools/gen_audio.py

Sound design (all synthesized, no samples):
    engine_loop.wav      2.0 s seamless firing-pulse + exhaust-noise loop (pitched by RPM at runtime)
    tire_skid.wav        1.4 s seamless tyre squeal / scrub loop (gated by lateral slip)
    offtrack_loop.wav    1.2 s seamless gravel/grass rumble loop
    wind_loop.wav        3.0 s seamless speed wind loop
    ambient_loop.wav     8.0 s stereo outdoor breeze + sparse birds/insects
    collision.wav        0.7 s barrier impact thump + noise + metal partials
    ui_click.wav         0.07 s menu tick
    ui_confirm.wav       0.18 s menu confirm blip
    countdown_beep.wav   0.26 s start-light beep
    countdown_go.wav     0.55 s GO beep chord
    lap_chime.wav        0.75 s lap-complete two-tone chime
    finish_fanfare.wav   2.4 s checkered-flag arpeggio fanfare
    music_loop.wav       24.0 s stereo 120 BPM synthwave loop (12 bars, Am-F-C-G)
"""
import array
import math
import os
import random
import wave

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUT = os.path.join(ROOT, "assets", "audio")
os.makedirs(OUT, exist_ok=True)
TAU = 2.0 * math.pi


def midi(note):
    return 440.0 * (2.0 ** ((note - 69) / 12.0))


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def write_wav(name, left, right=None, sr=32000):
    """Write float samples (-1..1) as 16-bit PCM WAV. Returns duration seconds."""
    l = array.array("h", (int(clamp(v, -1.0, 1.0) * 32767.0) for v in left))
    if right is not None:
        r = array.array("h", (int(clamp(v, -1.0, 1.0) * 32767.0) for v in right))
        data = array.array("h", [0]) * (len(l) * 2)
        data[0::2] = l
        data[1::2] = r
        ch = 2
    else:
        data = l
        ch = 1
    path = os.path.join(OUT, name)
    with wave.open(path, "wb") as w:
        w.setnchannels(ch)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(data.tobytes())
    dur = len(left) / sr
    print("[audio] %-22s %5.2fs %s %6.1f KB" % (name, dur, "stereo" if ch == 2 else "mono", os.path.getsize(path) / 1024.0))


def normalize(buf, peak=0.9):
    m = max(1e-9, max(abs(v) for v in buf))
    g = peak / m
    for i in range(len(buf)):
        buf[i] *= g
    return buf


def normalize_stereo(l, r, peak=0.9):
    m = 1e-9
    for v in l:
        if abs(v) > m: m = abs(v)
    for v in r:
        if abs(v) > m: m = abs(v)
    g = peak / m
    for i in range(len(l)):
        l[i] *= g
        r[i] *= g
    return l, r


def rms_norm(buf, target=0.2):
    s = math.sqrt(sum(v * v for v in buf) / max(1, len(buf)))
    if s > 1e-9:
        g = target / s
        for i in range(len(buf)):
            buf[i] *= g
    return buf


def circular_noise(n, rng, smooth=1):
    """Periodic white noise, optionally smoothed circularly (moving average)."""
    x = [rng.uniform(-1.0, 1.0) for _ in range(n)]
    if smooth > 1:
        x = circular_ma(x, smooth)
    return x


def circular_ma(x, k):
    """Circular moving average window k."""
    n = len(x)
    if k <= 1:
        return list(x)
    out = [0.0] * n
    half = k // 2
    # initial sum for i=0
    s = 0.0
    for j in range(-half, -half + k):
        s += x[j % n]
    inv = 1.0 / k
    for i in range(n):
        out[i] = s * inv
        s += x[(i - half + k) % n] - x[(i - half) % n]
    return out


def loop_crossfade(x, n, fade):
    """Force a seamless loop from n+fade samples by equal-power crossfading the tail into the head."""
    out = [0.0] * n
    for i in range(n):
        if i < fade:
            t = i / fade
            a = math.sqrt(t)
            b = math.sqrt(1.0 - t)
            out[i] = x[i] * a + x[i + n] * b
        else:
            out[i] = x[i]
    return out


def softclip(x, drive=1.0, gain=1.0):
    return [math.tanh(v * drive) * gain for v in x]


def add_note(buf, sr, start, dur, freq, amp=0.2, kind="sine", attack=0.005, decay=None, pan_l=None, pan_r=None, detune=0.0, phase=0.0, sustain=None, release=0.03):
    """Additive one-shot note into mono or stereo buffers (L/R provided for stereo)."""
    n0 = int(start * sr)
    n = int(dur * sr)
    end = min(len(buf), n0 + n)
    att_n = max(1, int(attack * sr))
    rel_n = max(1, int(release * sr))
    total = end - n0
    if total <= 0:
        return
    if pan_l is not None:
        # stereo: pan_l/pan_r constant gains
        gl, gr = pan_l, pan_r
        f = freq * (2.0 ** (detune / 1200.0))
        w = TAU * f / sr
        for i in range(total):
            t = i / sr
            a = 1.0
            if i < att_n:
                a = i / att_n
            if i > total - rel_n:
                a *= (total - i) / rel_n
            if decay is not None:
                a *= math.exp(-t / decay)
            if sustain is not None:
                # ADS: attack, hold, release handled above; sustain scales body
                a *= sustain
            p = w * i + phase
            if kind == "sine":
                v = math.sin(p)
            elif kind == "tri":
                v = (2.0 / math.pi) * math.asin(math.sin(p))
            elif kind == "saw":
                v = 0.0
                for h in range(1, 7):
                    v += math.sin(h * p) / h
                v *= 0.55
            elif kind == "square":
                v = 0.0
                for h in (1, 3, 5, 7):
                    v += math.sin(h * p) / h
                v *= 0.8
            elif kind == "bell":
                v = math.sin(p) * 0.65 + math.sin(2.76 * p) * 0.22 * math.exp(-t * 5.0) + math.sin(5.4 * p) * 0.12 * math.exp(-t * 8.0)
            elif kind == "brass":
                v = sum(math.sin(h * p) / (h ** 1.25) for h in (1, 2, 3, 4, 5))
                v *= 0.55
            else:
                v = math.sin(p)
            val = v * a * amp
            buf[n0 + i] += val * gl
            if pan_r is not None:
                buf_r = None
    else:
        w = TAU * freq / sr
        for i in range(total):
            t = i / sr
            a = 1.0
            if i < att_n:
                a = i / att_n
            if i > total - rel_n:
                a *= (total - i) / rel_n
            if decay is not None:
                a *= math.exp(-t / decay)
            if sustain is not None:
                a *= sustain
            p = w * i + phase
            if kind == "sine":
                v = math.sin(p)
            elif kind == "tri":
                v = (2.0 / math.pi) * math.asin(math.sin(p))
            elif kind == "saw":
                v = 0.0
                for h in range(1, 6):
                    v += math.sin(h * p) / h
                v *= 0.55
            elif kind == "square":
                v = 0.0
                for h in (1, 3, 5, 7):
                    v += math.sin(h * p) / h
                v *= 0.8
            elif kind == "bell":
                v = math.sin(p) * 0.65 + math.sin(2.76 * p) * 0.22 * math.exp(-t * 5.0) + math.sin(5.4 * p) * 0.12 * math.exp(-t * 8.0)
            elif kind == "brass":
                v = sum(math.sin(h * p) / (h ** 1.25) for h in (1, 2, 3, 4, 5))
                v *= 0.55
            else:
                v = math.sin(p)
            buf[n0 + i] += v * a * amp


def add_stereo_note(bl, br, sr, start, dur, freq, amp=0.15, kind="sine", attack=0.005, decay=None, pan=0.0, detune=0.0):
    """Add a note with equal-power pan (-1..1) to stereo buffers."""
    n0 = int(start * sr)
    n = int(dur * sr)
    total = min(len(bl) - n0, n)
    if total <= 0:
        return
    att_n = max(1, int(attack * sr))
    rel_n = max(1, int(min(0.08, dur * 0.3) * sr))
    f = freq * (2.0 ** (detune / 1200.0))
    w = TAU * f / sr
    # equal-power pan
    ang = (pan + 1.0) * 0.25 * math.pi
    gl = math.cos(ang)
    gr = math.sin(ang)
    for i in range(total):
        t = i / sr
        a = 1.0
        if i < att_n:
            a = i / att_n
        if i > total - rel_n:
            a *= (total - i) / rel_n
        if decay is not None:
            a *= math.exp(-t / decay)
        p = w * i
        if kind == "sine":
            v = math.sin(p)
        elif kind == "tri":
            v = (2.0 / math.pi) * math.asin(math.sin(p))
        elif kind == "saw":
            v = 0.0
            for h in range(1, 7):
                v += math.sin(h * p) / h
            v *= 0.55
        elif kind == "square":
            v = 0.0
            for h in (1, 3, 5, 7):
                v += math.sin(h * p) / h
            v *= 0.8
        elif kind == "pluck":
            v = math.sin(p) + 0.45 * math.sin(2 * p) * math.exp(-t * 9.0) + 0.25 * math.sin(3 * p) * math.exp(-t * 14.0)
            v *= 0.6
        else:
            v = math.sin(p)
        val = v * a * amp
        bl[n0 + i] += val * gl
        br[n0 + i] += val * gr


# --------------------------------------------------------------------------- loops

def make_engine():
    sr = 32000
    N = int(2.0 * sr)
    rng = random.Random(101)
    # periodic exhaust/intake noise (crossfaded seamless)
    fade = int(0.15 * sr)
    noise = [rng.uniform(-1.0, 1.0) for _ in range(N + fade)]
    noise = loop_crossfade(noise, N, fade)
    low = circular_ma(noise, 13)
    mid = circular_ma(noise, 5)
    out = [0.0] * N
    f0 = 60.0  # sample firing frequency (integer cycles in 2 s)
    for i in range(N):
        t = i / sr
        ph = TAU * f0 * t
        # combustion pulse stack + waveshaping growl
        v = (math.sin(ph) + 0.52 * math.sin(2 * ph + 0.25) + 0.34 * math.sin(3 * ph + 0.7)
             + 0.22 * math.sin(4 * ph + 1.1) + 0.16 * math.sin(6 * ph + 0.2)
             + 0.10 * math.sin(8 * ph + 1.6) + 0.07 * math.sin(12 * ph + 0.4)
             + 0.04 * math.sin(18 * ph + 2.2))
        v = math.tanh(v * 1.55) * 0.70
        # firing modulation (30 cycles in 2 s) + slow beat
        v *= 0.78 + 0.22 * math.sin(TAU * 15.0 * t)
        # exhaust rush and high mechanical whine
        v += low[i] * 0.65 + mid[i] * 0.30
        v += 0.035 * math.sin(TAU * 300.0 * t + 0.6) + 0.02 * math.sin(TAU * 600.0 * t)
        out[i] = v
    # two-pass circular smoothing to tame harshness
    out = rms_norm(out, 0.26)
    normalize(out, 0.88)
    write_wav("engine_loop.wav", out, sr=sr)


def make_tire_skid():
    sr = 32000
    N = int(1.4 * sr)
    rng = random.Random(202)
    fade = int(0.12 * sr)
    nz = [rng.uniform(-1.0, 1.0) for _ in range(N + fade)]
    nz = loop_crossfade(nz, N, fade)
    band = [a - b for a, b in zip(circular_ma(nz, 3), circular_ma(nz, 22))]
    band = circular_ma(band, 2)
    # squeal partials: integer cycles in loop for seamlessness
    def cyc(f):
        return round(f * N / sr) * sr / N
    f1, f2, f3 = cyc(980.0), cyc(1460.0), cyc(2080.0)
    low = circular_ma(nz, 48)
    out = [0.0] * N
    for i in range(N):
        t = i / sr
        # periodic vibrato / wobble
        vib1 = 0.22 * math.sin(TAU * (6.0 / 1.4) * t)
        vib2 = 0.16 * math.sin(TAU * (9.0 / 1.4) * t + 1.1)
        s = (math.sin(TAU * f1 * t + 1.3 * vib1) * 0.50
             + math.sin(TAU * f2 * t + 1.0 * vib2) * 0.28
             + math.sin(TAU * f3 * t + 0.8 * vib1) * 0.14)
        s *= 0.72 + 0.28 * math.sin(TAU * (4.0 / 1.4) * t + 0.4)
        # noise scrub high-passed + low thrum
        sc = band[i] * (0.55 + 0.25 * math.sin(TAU * (3.0 / 1.4) * t + 2.0))
        out[i] = s * 0.66 + sc * 0.70 + low[i] * 0.35
    normalize(out, 0.82)
    write_wav("tire_skid.wav", out, sr=sr)


def make_offtrack():
    sr = 32000
    N = int(1.2 * sr)
    rng = random.Random(303)
    fade = int(0.10 * sr)
    nz = [rng.uniform(-1.0, 1.0) for _ in range(N + fade)]
    nz = loop_crossfade(nz, N, fade)
    lo = circular_ma(nz, 9)
    mid = circular_ma(nz, 28)
    out = [0.0] * N
    for i in range(N):
        t = i / sr
        # gravel crunch: sparse impulsive pops + low rumble
        crunch = mid[i] * (0.7 + 0.3 * math.sin(TAU * 9.0 * t))
        # periodic earthy thud
        rumble = 0.22 * math.sin(TAU * 55.0 * t + 0.3) + 0.12 * math.sin(TAU * 92.0 * t)
        out[i] = crunch * 1.4 + lo[i] * 0.8 + rumble * 0.5
    # sprinkle periodic crackles
    rng2 = random.Random(304)
    for k in range(140):
        idx = rng2.randrange(N)
        amp = rng2.uniform(0.15, 0.6) * (1.0 if rng2.random() < 0.6 else -1.0)
        ln = rng2.randint(8, 36)
        for j in range(ln):
            out[(idx + j) % N] += amp * math.exp(-j / 6.0) * (1 if (j % 2 == 0) else -0.4)
    normalize(out, 0.80)
    write_wav("offtrack_loop.wav", out, sr=sr)


def make_wind():
    sr = 32000
    N = int(3.0 * sr)
    rng = random.Random(404)
    fade = int(0.25 * sr)
    nz = [rng.uniform(-1.0, 1.0) for _ in range(N + fade)]
    nz = loop_crossfade(nz, N, fade)
    lo = circular_ma(nz, 18)
    mid = circular_ma(nz, 6)
    hi = circular_ma(nz, 3)
    out = [0.0] * N
    for i in range(N):
        t = i / sr
        gust = 0.72 + 0.18 * math.sin(TAU * (1.0 / 3.0) * t) + 0.10 * math.sin(TAU * (2.0 / 3.0) * t + 1.4)
        howl = 0.10 * math.sin(TAU * (420.0 + 18.0 * math.sin(TAU * (1.0 / 3.0) * t)) * t)
        out[i] = (lo[i] * 1.3 + mid[i] * 0.7 + hi[i] * 0.28) * gust + howl * gust
    rms_norm(out, 0.22)
    normalize(out, 0.78)
    write_wav("wind_loop.wav", out, sr=sr)


def make_ambient():
    sr = 22050
    N = int(8.0 * sr)
    rng = random.Random(505)
    fade = int(0.5 * sr)
    outL = [0.0] * N
    outR = [0.0] * N
    for ch, out in ((0, outL), (1, outR)):
        nz = [rng.uniform(-1.0, 1.0) for _ in range(N + fade)]
        nz = loop_crossfade(nz, N, fade)
        lo = circular_ma(nz, 32)
        mid = circular_ma(nz, 9)
        for i in range(N):
            t = i / sr
            breeze = 0.65 + 0.15 * math.sin(TAU * (1.0 / 8.0) * t + ch * 1.3) + 0.10 * math.sin(TAU * (3.0 / 8.0) * t + 0.7 + ch)
            out[i] = (lo[i] * 0.9 + mid[i] * 0.35) * breeze
    # sparse birds: FM chirps with stereo placement, all finishing before the loop end
    def chirp(t0, f_start, f_end, dur, amp, pan):
        n0 = int(t0 * sr)
        n = int(dur * sr)
        ang = (pan + 1.0) * 0.25 * math.pi
        gl, gr = math.cos(ang), math.sin(ang)
        for i in range(n):
            t = i / sr
            u = i / n
            f = f_start + (f_end - f_start) * (u ** 0.7) + 120.0 * math.sin(TAU * 38.0 * t)
            env = math.sin(math.pi * min(1.0, u * 1.2)) * math.exp(-t * 9.0) * (0.65 + 0.35 * math.sin(TAU * 55.0 * t))
            v = math.sin(TAU * f * t) * env * amp
            idx = n0 + i
            if 0 <= idx < N:
                outL[idx] += v * gl
                outR[idx] += v * gr
    rngb = random.Random(506)
    events = [(0.7, 3200, 4300, 0.10, -0.5), (0.95, 3600, 3000, 0.08, -0.5),
              (2.45, 2800, 3600, 0.11, 0.6), (2.72, 3500, 3900, 0.07, 0.6),
              (3.1, 3000, 3300, 0.06, 0.55), (4.6, 3900, 2900, 0.10, -0.3),
              (5.3, 3100, 4200, 0.09, 0.4), (5.52, 3400, 3800, 0.07, 0.4),
              (6.7, 2700, 3500, 0.10, -0.6), (6.95, 3600, 3200, 0.07, -0.6)]
    for t0, f0, f1, d, pan in events:
        chirp(t0, f0, f1, d, rngb.uniform(0.07, 0.13), pan)
    # distant insects: faint 5 kHz shimmer
    for i in range(N):
        t = i / sr
        ins = 0.010 * math.sin(TAU * 5200.0 * t) * (0.5 + 0.5 * math.sin(TAU * (3.0 / 8.0) * t + 1.0))
        outL[i] += ins * 0.8 + 0.9 * (outL[i] * 0.0)
        outR[i] += ins * 0.6
    normalize_stereo(outL, outR, 0.55)
    write_wav("ambient_loop.wav", outL, outR, sr=sr)


# --------------------------------------------------------------------------- one-shots

def make_collision():
    sr = 32000
    N = int(0.70 * sr)
    rng = random.Random(606)
    nz = [rng.uniform(-1.0, 1.0) for _ in range(N)]
    hi = circular_ma(nz, 2)
    body = circular_ma(nz, 12)
    out = [0.0] * N
    for i in range(N):
        t = i / sr
        thump = (math.sin(TAU * 62.0 * t) * 0.8 + math.sin(TAU * 94.0 * t) * 0.35) * math.exp(-t / 0.11)
        crash = hi[i] * math.exp(-t / 0.045) * 1.5 + body[i] * math.exp(-t / 0.16) * 1.3
        metal = (math.sin(TAU * 610.0 * t) * 0.30 * math.exp(-t / 0.20)
                 + math.sin(TAU * 1040.0 * t) * 0.20 * math.exp(-t / 0.14)
                 + math.sin(TAU * 1570.0 * t) * 0.12 * math.exp(-t / 0.09))
        out[i] = thump * 0.95 + crash + metal
    # short fade-in to avoid click
    fi = int(0.002 * sr)
    for i in range(fi):
        out[i] *= i / fi
    normalize(out, 0.95)
    write_wav("collision.wav", out, sr=sr)


def make_ui():
    sr = 32000
    # click
    N = int(0.075 * sr)
    out = [0.0] * N
    for i in range(N):
        t = i / sr
        out[i] = (math.sin(TAU * 1350.0 * t) * 0.6 + math.sin(TAU * 2700.0 * t) * 0.2) * math.exp(-t / 0.018)
    normalize(out, 0.55)
    write_wav("ui_click.wav", out, sr=sr)
    # confirm (two-note blip)
    N = int(0.22 * sr)
    out = [0.0] * N
    for i in range(N):
        t = i / sr
        f = 700.0 if t < 0.075 else 1050.0
        lt = t if t < 0.075 else t - 0.075
        env = min(1.0, lt / 0.004) * math.exp(-lt / 0.055)
        out[i] = (math.sin(TAU * f * t) * 0.6 + math.sin(TAU * f * 2.0 * t) * 0.18) * env
    normalize(out, 0.6)
    write_wav("ui_confirm.wav", out, sr=sr)


def make_beeps():
    sr = 32000
    # countdown beep 440 Hz, 0.26 s
    N = int(0.26 * sr)
    out = [0.0] * N
    for i in range(N):
        t = i / sr
        env = min(1.0, t / 0.006) * min(1.0, (N / sr - t) / 0.05)
        out[i] = (math.sin(TAU * 440.0 * t) + 0.35 * math.sin(TAU * 880.0 * t) + 0.15 * math.sin(TAU * 1320.0 * t)) * env * 0.6
    normalize(out, 0.72)
    write_wav("countdown_beep.wav", out, sr=sr)
    # GO: bright chord, 0.55 s
    N = int(0.55 * sr)
    out = [0.0] * N
    for i in range(N):
        t = i / sr
        env = min(1.0, t / 0.005) * math.exp(-t / 0.22)
        v = (math.sin(TAU * 880.0 * t) + 0.55 * math.sin(TAU * 1320.0 * t) + 0.4 * math.sin(TAU * 1760.0 * t)
             + 0.25 * math.sin(TAU * 440.0 * t))
        out[i] = v * env * 0.55
    normalize(out, 0.85)
    write_wav("countdown_go.wav", out, sr=sr)


def make_lap_chime():
    sr = 32000
    N = int(0.78 * sr)
    out = [0.0] * N
    notes = [(0.0, 1046.5, 0.50), (0.12, 1568.0, 0.55)]
    for start, f, dur in notes:
        n0 = int(start * sr)
        for i in range(int(dur * sr)):
            idx = n0 + i
            if idx >= N:
                break
            t = i / sr
            env = min(1.0, t / 0.004) * math.exp(-t / 0.16)
            v = (math.sin(TAU * f * t) + 0.30 * math.sin(TAU * f * 2.0 * t) * math.exp(-t / 0.08)
                 + 0.16 * math.sin(TAU * f * 3.01 * t) * math.exp(-t / 0.05))
            out[idx] += v * env * 0.55
    normalize(out, 0.72)
    write_wav("lap_chime.wav", out, sr=sr)


def make_finish():
    sr = 32000
    N = int(2.4 * sr)
    out = [0.0] * N
    # rising C major arpeggio then held chord
    arp = [(0.00, 523.25, 0.9), (0.12, 659.25, 0.9), (0.24, 783.99, 0.9), (0.36, 1046.5, 0.9), (0.54, 1318.5, 0.8)]
    for start, f, dur in arp:
        n0 = int(start * sr)
        for i in range(int(dur * sr)):
            idx = n0 + i
            if idx >= N:
                break
            t = i / sr
            env = min(1.0, t / 0.008) * math.exp(-t / 0.42)
            v = (math.sin(TAU * f * t) + 0.42 * math.sin(TAU * f * 2.0 * t) + 0.22 * math.sin(TAU * f * 3.0 * t)
                 + 0.12 * math.sin(TAU * f * 4.0 * t))
            out[idx] += v * env * 0.32
    for f in (261.63, 329.63, 392.0, 523.25):
        n0 = int(0.60 * sr)
        for i in range(int(1.55 * sr)):
            idx = n0 + i
            if idx >= N:
                break
            t = i / sr
            env = min(1.0, t / 0.04) * math.exp(-t / 0.65)
            v = (math.sin(TAU * f * t) + 0.35 * math.sin(TAU * f * 2 * t) + 0.18 * math.sin(TAU * f * 3 * t))
            out[idx] += v * env * 0.21
    # closing bell shimmer
    for f in (2093.0, 2637.0):
        n0 = int(0.95 * sr)
        for i in range(int(0.9 * sr)):
            idx = n0 + i
            if idx >= N:
                break
            t = i / sr
            out[idx] += math.sin(TAU * f * t) * math.exp(-t / 0.25) * 0.08
    # final fade
    fo = int(0.10 * sr)
    for i in range(fo):
        out[N - 1 - i] *= i / fo
    normalize(out, 0.88)
    write_wav("finish_fanfare.wav", out, sr=sr)


# --------------------------------------------------------------------------- music loop

def make_music():
    sr = 22050
    beat = 0.5          # 120 BPM
    bar = beat * 4      # 2.0 s
    bars = 12
    total = bar * bars  # 24.0 s
    N = int(total * sr)
    L = [0.0] * N
    R = [0.0] * N
    rng = random.Random(707)

    # chords (MIDI notes) -> Am, F, C, G (one bar each, 3 cycles)
    chords = {
        "Am": [57, 60, 64],   # A3 C4 E4
        "F": [53, 57, 60],    # F3 A3 C4
        "C": [48, 52, 55],    # C3 E3 G3
        "G": [55, 59, 62],    # G3 B3 D4
    }
    roots = {"Am": 45, "F": 41, "C": 36, "G": 43}  # A2 F2 C2 G2
    prog = ["Am", "F", "C", "G"] * 3

    # ---- drums
    def add_kick(t0, amp=0.55):
        n0 = int(t0 * sr)
        ln = int(0.38 * sr)
        for i in range(ln):
            idx = n0 + i
            if idx >= N:
                break
            t = i / sr
            # pitch sweep 130 -> 45 Hz
            f = 45.0 + 85.0 * math.exp(-t / 0.030)
            ph = TAU * (45.0 * t + 85.0 * 0.030 * (1.0 - math.exp(-t / 0.030)))
            env = math.exp(-t / 0.11)
            if t < 0.003:
                env *= t / 0.003
            v = math.sin(ph) * env * amp
            L[idx] += v
            R[idx] += v

    def add_hat(t0, amp=0.12, open_=False, pan=0.15):
        n0 = int(t0 * sr)
        ln = int((0.16 if open_ else 0.055) * sr)
        ang = (pan + 1.0) * 0.25 * math.pi
        gl, gr = math.cos(ang), math.sin(ang)
        prev = 0.0
        for i in range(ln):
            idx = n0 + i
            if idx >= N:
                break
            t = i / sr
            w = rng.uniform(-1.0, 1.0)
            # high-passed noise: difference
            hp = w - prev
            prev = w
            env = math.exp(-t / (0.075 if open_ else 0.020))
            if t < 0.001:
                env *= t / 0.001
            v = hp * env * amp
            L[idx] += v * gl
            R[idx] += v * gr

    def add_snare(t0, amp=0.30):
        n0 = int(t0 * sr)
        ln = int(0.20 * sr)
        prev = 0.0
        for i in range(ln):
            idx = n0 + i
            if idx >= N:
                break
            t = i / sr
            w = rng.uniform(-1.0, 1.0)
            bp = w * 0.6 - prev * 0.6
            prev = w
            env = math.exp(-t / 0.055)
            v = bp * env * amp + math.sin(TAU * 185.0 * t) * math.exp(-t / 0.035) * amp * 0.55
            L[idx] += v * 0.92
            R[idx] += v * 0.92

    for b in range(bars):
        t_bar = b * bar
        # kick: four-on-the-floor lightly, stronger on 1 & 3
        for k in range(4):
            tk = t_bar + k * beat
            add_kick(tk, 0.52 if k in (0, 2) else 0.34)
        # snare on 2 and 4
        add_snare(t_bar + beat, 0.26)
        add_snare(t_bar + 3 * beat, 0.30)
        # hats 8ths with offbeat accent
        for k in range(8):
            th = t_bar + k * (beat * 0.5)
            add_hat(th, 0.075 if k % 2 == 0 else 0.12, open_=(k == 7 and b % 2 == 1), pan=0.22 if k % 2 else -0.18)
        # occasional open hat pickup
        if b % 4 == 3:
            add_hat(t_bar + 3.5 * beat, 0.07, open_=True, pan=-0.2)

    # ---- bass (8th-note pulse)
    for b in range(bars):
        ch = prog[b]
        root = roots[ch]
        t_bar = b * bar
        for k in range(8):
            t0 = t_bar + k * beat * 0.5
            note = root + (12 if k in (3, 7) else 0) + (7 if k in (5,) else 0)
            f = midi(note)
            dur = 0.24 if k % 2 == 0 else 0.20
            add_note(L, sr, t0, dur, f, amp=0.22, kind="saw", attack=0.006, decay=0.14, release=0.04)
            add_note(R, sr, t0, dur, f, amp=0.22, kind="saw", attack=0.006, decay=0.14, release=0.04)

    # ---- pad chords (one bar each, slow attack, stereo detune)
    for b in range(bars):
        ch = prog[b]
        t_bar = b * bar
        for idx, note in enumerate(chords[ch]):
            f = midi(note)
            add_stereo_note(L, R, sr, t_bar, bar * 0.98 + 0.22, f, amp=0.070, kind="tri", attack=0.28, decay=None, pan=-0.55, detune=-5.0)
            add_stereo_note(L, R, sr, t_bar, bar * 0.98 + 0.22, f, amp=0.070, kind="tri", attack=0.28, decay=None, pan=0.55, detune=5.0)
            add_stereo_note(L, R, sr, t_bar, bar * 0.98 + 0.22, f * 0.5, amp=0.035, kind="sine", attack=0.30, pan=0.0, detune=0.0)
        # chord stabs / arpeggio 8ths on upper chord tones
        up = [midi(n + 12) for n in chords[ch]]
        seq = [0, 1, 2, 1, 0, 2, 1, 2]
        for k in range(8):
            t0 = t_bar + k * beat * 0.5
            note = up[seq[k]] + (12 if (k in (2, 6)) else 0)
            pan = -0.45 if k % 2 == 0 else 0.45
            add_stereo_note(L, R, sr, t0, 0.24, midi(note), amp=0.085 if k % 2 else 0.065, kind="pluck", attack=0.004, decay=0.11, pan=pan)
            # dotted-eighth delay echo on the other side
            add_stereo_note(L, R, sr, t0 + 0.375, 0.20, midi(note), amp=0.028, kind="pluck", attack=0.004, decay=0.10, pan=-pan)

    # ---- gentle riser / filter sweep every 4 bars (noise swell, specific, ends at bar line)
    for cyc in range(3):
        t0 = cyc * 4 * bar
        # short white-noise lift into each 4-bar phrase... keep subtle
        pass
    # slight stereo width with mid/side via delay
    d = int(0.009 * sr)
    for i in range(N):
        R[i] = R[i] * 0.94 + L[(i - d) % N] * 0.06
    # soft clip and normalise
    for i in range(N):
        L[i] = math.tanh(L[i] * 1.15)
        R[i] = math.tanh(R[i] * 1.15)
    # tiny edge fades to guarantee a click-free loop seam (5 ms)
    fade = int(0.008 * sr)
    for i in range(fade):
        a = i / fade
        L[i] *= a
        R[i] *= a
        L[N - 1 - i] *= a
        R[N - 1 - i] *= a
    normalize_stereo(L, R, 0.84)
    write_wav("music_loop.wav", L, R, sr=sr)


def main():
    import time
    t0 = time.time()
    make_engine()
    make_tire_skid()
    make_offtrack()
    make_wind()
    make_ambient()
    make_collision()
    make_ui()
    make_beeps()
    make_lap_chime()
    make_finish()
    make_music()
    print("[audio] done in %.1fs -> %s" % (time.time() - t0, OUT))


if __name__ == "__main__":
    main()
