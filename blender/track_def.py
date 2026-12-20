"""Single source of truth for the Racer3D circuit geometry.

Coordinates are given in Godot world space on the ground plane:
    x = east (right on a top-down map), z = south (down on a top-down map)
    forward(phi) = (cos(phi), sin(phi))
A right-hand turn increases phi, i.e. the car turns toward +z.
Blender uses (X, Y) = (x, -z), Z up.

The module is pure Python (no third-party dependencies) so it can be imported
both by Blender (asset generation) and by the system Python (Rust data export).
"""
import math

HALF_WIDTH = 6.5          # asphalt half width (m)
WALL_OFFSET = 8.35        # barrier line from centreline (m)
TRACK_NAME = "Racer3D Raceway"

# (kind, value_a, value_b)  line: (length)  arc: (radius, sweep_degrees, +right/-left)
PRIMITIVES = [
    ("line", 125.00),            # start/finish straight (x=-30 -> x=95, z=0)
    ("arc", 40.0, 90.0),         # T1  right 90  (turn 1)
    ("line", 22.00),
    ("arc", 30.0, 90.0),         # T2  right 90
    ("line", 65.00),
    ("arc", 22.0, 45.0),         # chicane: right
    ("arc", 22.0, -45.0),        # chicane: left
    ("line", 12.00),
    ("arc", 22.0, -45.0),        # chicane: left
    ("arc", 22.0, 45.0),         # chicane: right
    ("line", 27.7624),
    ("arc", 30.0, 90.0),         # T3  right 90
    ("line", 22.00),
    ("arc", 40.0, 90.0),         # T4  right 90
    ("line", 22.00),             # back to start/finish line
]

START = (-30.0, 0.0)
START_PHI = 0.0


def _arc_path(p, phi, radius, sweep_deg, step=0.25):
    """Return list of (x, z, phi) samples along an arc excluding the start point."""
    sweep = math.radians(sweep_deg)
    right = (-math.sin(phi), math.cos(phi))
    sgn = 1.0 if sweep_deg >= 0 else -1.0
    cx = p[0] + sgn * radius * right[0]
    cz = p[1] + sgn * radius * right[1]
    theta0 = math.atan2(p[1] - cz, p[0] - cx)
    arc_len = radius * abs(sweep)
    n = max(1, int(math.ceil(arc_len / step)))
    out = []
    for i in range(1, n + 1):
        t = i / n
        th = theta0 + sweep * t
        out.append((cx + radius * math.cos(th), cz + radius * math.sin(th), phi + sweep * t))
    return out, (cx, cz), arc_len


def build_segments():
    """Build primitives with their start pose and arc-length range."""
    p = START
    phi = START_PHI
    s = 0.0
    segs = []
    for prim in PRIMITIVES:
        if prim[0] == "line":
            length = prim[1]
            seg = dict(kind="line", s0=s, s1=s + length, length=length,
                       p0=p, phi0=phi, p1=(p[0] + length * math.cos(phi), p[1] + length * math.sin(phi)), phi1=phi)
            p = seg["p1"]
            s += length
            segs.append(seg)
        else:
            radius, sweep = prim[1], prim[2]
            path, center, arc_len = _arc_path(p, phi, radius, sweep)
            seg = dict(kind="arc", s0=s, s1=s + arc_len, length=arc_len, p0=p, phi0=phi,
                       p1=(path[-1][0], path[-1][1]), phi1=phi + math.radians(sweep),
                       center=center, radius=radius, sweep=math.radians(sweep))
            p = seg["p1"]
            phi = seg["phi1"]
            s += arc_len
            segs.append(seg)
    return segs, p, phi, s


SEGMENTS, END_POINT, END_PHI, TRACK_LENGTH = build_segments()


def eval_prim(seg, s):
    """Evaluate position/tangent angle at arc-length s inside a segment."""
    t = min(max(s - seg["s0"], 0.0), seg["length"])
    if seg["kind"] == "line":
        return (seg["p0"][0] + t * math.cos(seg["phi0"]), seg["p0"][1] + t * math.sin(seg["phi0"])), seg["phi0"]
    cx, cz = seg["center"]
    theta0 = math.atan2(seg["p0"][1] - cz, seg["p0"][0] - cx)
    th = theta0 + (seg["sweep"] / seg["length"]) * t
    r = seg["radius"]
    return (cx + r * math.cos(th), cz + r * math.sin(th)), seg["phi0"] + (seg["sweep"] / seg["length"]) * t


def pose_at(s):
    """Return (x, z, phi, curvature) at arc length s (wraps around the lap)."""
    s = s % TRACK_LENGTH
    for seg in SEGMENTS:
        if s <= seg["s1"] + 1e-9:
            (x, z), phi = eval_prim(seg, s)
            curv = (seg["sweep"] / seg["length"]) if seg["kind"] == "arc" else 0.0
            return x, z, phi, curv
    seg = SEGMENTS[-1]
    (x, z), phi = eval_prim(seg, seg["length"])
    return x, z, phi, 0.0


def point_at(s, lateral=0.0):
    """Point at arc length s offset laterally (+ = right of travel direction)."""
    x, z, phi, _ = pose_at(s)
    return x + lateral * (-math.sin(phi)), z + lateral * math.cos(phi)


def resample(step=1.0):
    """Closed centreline resampled at equal arc-length spacing."""
    n = int(round(TRACK_LENGTH / step))
    pts = []
    for i in range(n):
        s = i * (TRACK_LENGTH / n)
        x, z, phi, _ = pose_at(s)
        pts.append((x, z, s, phi))
    return pts, TRACK_LENGTH / n


if __name__ == "__main__":
    print(TRACK_NAME, "length %.2f m" % TRACK_LENGTH, "end", END_POINT, "phi", math.degrees(END_PHI) % 360)
    for i, seg in enumerate(SEGMENTS):
        if seg["kind"] == "arc":
            print("  arc %2d s=%6.1f..%6.1f R=%4.1f sweep=%+5.1f center=(%.1f, %.1f)" % (
                i, seg["s0"], seg["s1"], seg["radius"], math.degrees(seg["sweep"]), seg["center"][0], seg["center"][1]))
        else:
            print("  line %2d s=%6.1f..%6.1f len=%5.1f -> (%.2f, %.2f)" % (i, seg["s0"], seg["s1"], seg["length"], seg["p1"][0], seg["p1"][1]))
