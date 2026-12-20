"""Build the Racer3D Raceway environment and export GLB.

    /Applications/Blender.app/Contents/MacOS/Blender -b --python blender/build_track.py

Outputs:
    blender/track.blend
    assets/models/track.glb

All geometry is derived from blender/track_def.py, the same source that
generates the Rust centreline (rust/src/track_data.rs).
Blender coordinates: X = Godot x, Y = -Godot z, Z up.
"""
import bpy
import bmesh
import math
import os
import sys
import random
from math import radians, sin, cos, pi, sqrt
from mathutils import Vector, Matrix, Euler, noise

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import track_def as td
import build_car as bc

MODELS = os.path.join(ROOT, "assets", "models")
L = td.TRACK_LENGTH
HW = td.HALF_WIDTH


def bp(s, lat=0.0, z=0.0):
    x, zz = td.point_at(s, lat)
    return Vector((x, -zz, z))


def tangent_yaw(s):
    """Blender Z rotation for an object whose local +X follows the track."""
    _, _, phi, _ = td.pose_at(s)
    return -phi


def crown(lat):
    return 0.035 * (1.0 - (lat / HW) ** 2)


# --------------------------------------------------------------------------- materials

def build_track_materials():
    bc.build_materials()  # car materials are reused (glass, grille, carbon ...)
    M = bc.make_mat
    M("Asphalt", base=(0.5, 0.5, 0.5), tex="asphalt_albedo.png", normal_tex="asphalt_normal.png", rough_tex="asphalt_rough.png", normal_strength=1.0)
    M("Grass", base=(0.5, 0.5, 0.5), tex="grass_albedo.png", normal_tex="grass_normal.png", rough=0.95, normal_strength=0.9)
    M("Curb", base=(0.8, 0.8, 0.8), tex="curb_albedo.png", normal_tex="curb_normal.png", rough=0.62, normal_strength=1.0)
    M("Checker", base=(0.8, 0.8, 0.8), tex="checker_albedo.png", rough=0.62)
    M("RubberDecal", base=(0.2, 0.2, 0.2), tex="rubber_decal.png", tex_alpha=True, blend=True, double_sided=True, rough=0.85)
    M("Concrete", base=(0.5, 0.5, 0.5), tex="concrete_albedo.png", normal_tex="concrete_normal.png", rough_tex="concrete_rough.png", normal_strength=1.0)
    M("RoadPaint", base=(0.86, 0.85, 0.81), base_is_srgb=True, rough=0.58)
    M("Galvanized", base=(0.58, 0.60, 0.63), base_is_srgb=True, metallic=0.85, rough=0.42, double_sided=True)
    M("SteelDark", base=(0.12, 0.13, 0.15), base_is_srgb=True, metallic=0.6, rough=0.5)
    M("SteelLight", base=(0.62, 0.64, 0.66), base_is_srgb=True, metallic=0.7, rough=0.38)
    M("TireStack", base=(0.024, 0.024, 0.027), rough=0.90)
    M("TireRed", base=(0.58, 0.05, 0.035), base_is_srgb=True, rough=0.82)
    M("TireWhite", base=(0.80, 0.79, 0.75), base_is_srgb=True, rough=0.82)
    M("PitGlass", base=(0.03, 0.05, 0.07), base_is_srgb=True, metallic=0.75, rough=0.06, clearcoat=0.8)
    M("RoofMembrane", base=(0.15, 0.16, 0.18), base_is_srgb=True, rough=0.8)
    M("SignYellow", base=(0.93, 0.60, 0.015), base_is_srgb=True, rough=0.42)
    M("SignDark", base=(0.035, 0.036, 0.04), base_is_srgb=True, rough=0.5)
    M("SignWhite", base=(0.88, 0.87, 0.82), base_is_srgb=True, rough=0.45)
    M("SignRed", base=(0.62, 0.06, 0.04), base_is_srgb=True, rough=0.45)
    M("LampGlow", base=(1.0, 0.95, 0.85), base_is_srgb=True, rough=0.3, emission=(1.0, 0.92, 0.78), emission_strength=2.2)
    M("StartLightRed", base=(0.5, 0.02, 0.015), base_is_srgb=True, rough=0.15, emission=(1.0, 0.05, 0.03), emission_strength=2.4)
    M("TreeTrunk", base=(0.15, 0.10, 0.065), base_is_srgb=True, rough=0.92)
    M("FoliageDark", base=(0.075, 0.125, 0.04), base_is_srgb=True, rough=0.88)
    M("FoliageMid", base=(0.12, 0.18, 0.055), base_is_srgb=True, rough=0.86)
    M("FoliageOlive", base=(0.20, 0.23, 0.075), base_is_srgb=True, rough=0.88)
    M("Hill", base=(0.20, 0.255, 0.16), base_is_srgb=True, rough=0.96)
    for nm, col in (("SeatRed", (0.60, 0.07, 0.055)), ("SeatYellow", (0.86, 0.60, 0.04)),
                    ("SeatWhite", (0.80, 0.79, 0.74)), ("SeatGrey", (0.33, 0.34, 0.36)),
                    ("SeatNavy", (0.06, 0.09, 0.17))):
        M(nm, base=col, base_is_srgb=True, rough=0.72)
    for nm, col in (("FanRed", (0.55, 0.07, 0.06)), ("FanYellow", (0.88, 0.64, 0.08)),
                    ("FanWhite", (0.84, 0.83, 0.80)), ("FanNavy", (0.07, 0.11, 0.22)),
                    ("FanOrange", (0.80, 0.30, 0.04)), ("FanBlack", (0.05, 0.05, 0.06)),
                    ("FanTeal", (0.05, 0.32, 0.33))):
        M(nm, base=col, base_is_srgb=True, rough=0.85)
    for nm, col in (("SkinA", (0.72, 0.52, 0.38)), ("SkinB", (0.50, 0.34, 0.24)), ("SkinC", (0.30, 0.20, 0.14))):
        M(nm, base=col, base_is_srgb=True, rough=0.7)


# --------------------------------------------------------------------------- generic mesh helpers

def make_ribbon(name, mat, s0, s1, lat0, lat1, ds=1.5, cols=1, z_fn=None, uv_mode="lat", u_tiles=1.0, v_scale=6.0, v_offset=0.0, lat_fn=None):
    """Ribbon following the circuit. lat0/lat1 may be callables of s."""
    n = max(1, int(math.ceil((s1 - s0) / ds)))
    verts, uvs, faces = [], [], []
    for i in range(n + 1):
        s = s0 + (s1 - s0) * i / n
        a = lat0(s) if callable(lat0) else lat0
        b = lat1(s) if callable(lat1) else lat1
        for j in range(cols + 1):
            t = j / cols
            d = a + (b - a) * t
            xg, zg = td.point_at(s, d)
            z = z_fn(s, t, d) if z_fn else 0.0
            verts.append((xg, -zg, z))
            if uv_mode == "lat":
                uvs.append((t * u_tiles, s / v_scale + v_offset))
            else:
                uvs.append((s / u_tiles, t))
    for i in range(n):
        for j in range(cols):
            A = i * (cols + 1) + j
            B = A + 1
            C = (i + 1) * (cols + 1) + j + 1
            D = (i + 1) * (cols + 1) + j
            faces.append((A, B, C, D))
    return make_mesh_obj(name, verts, faces, [mat], uvs=uvs, smooth=True, sharp_angle=70, register=True)


def make_profile_ribbon(name, mat, s0, s1, ds, profile_fn, side=1, u_along=8.0, uv_v_mode="norm", smooth_angle=65, closed=False, z_base=0.0):
    """Extrude a 2D profile (lat_offset, z) along the circuit; lateral = side*(8.5-style base inside profile_fn)."""
    n = max(1, int(math.ceil((s1 - s0) / ds)))
    verts, uvs, faces = [], [], []
    m = None
    for i in range(n + 1):
        s = s0 + (s1 - s0) * i / n
        prof = profile_fn(s)
        m = len(prof)
        for j, (d, z) in enumerate(prof):
            xg, zg = td.point_at(s, d)
            verts.append((xg, -zg, z_base + z))
            if uv_v_mode == "norm":
                vv = j / (m - 1)
            else:
                vv = j
            uvs.append((s / u_along, vv))
    for i in range(n):
        for j in range(m - 1):
            A = i * m + j
            B = A + 1
            C = (i + 1) * m + j + 1
            D = (i + 1) * m + j
            faces.append((A, B, C, D) if side > 0 else (A, D, C, B))
    return make_mesh_obj(name, verts, faces, [mat], uvs=uvs, smooth=True, sharp_angle=smooth_angle, register=True)


def make_mesh_obj(name, verts, faces, mats, uvs=None, smooth=True, sharp_angle=45, mat_idx=None, register=True):
    me = bpy.data.meshes.new(name)
    me.from_pydata(verts, [], faces)
    me.update()
    if mat_idx is not None:
        for p, mi in zip(me.polygons, mat_idx):
            p.material_index = mi
    if uvs is not None:
        uvl = me.uv_layers.new(name="UVMap")
        for poly in me.polygons:
            for li in poly.loop_indices:
                uvl.data[li].uv = uvs[me.loops[li].vertex_index]
    bm = bmesh.new()
    bm.from_mesh(me)
    bm.normal_update()
    ang = radians(sharp_angle)
    for f in bm.faces:
        f.smooth = smooth
    if smooth:
        for e in bm.edges:
            if len(e.link_faces) == 2:
                try:
                    e.smooth = e.calc_face_angle() < ang
                except Exception:
                    e.smooth = True
            else:
                e.smooth = False
    bm.to_mesh(me)
    bm.free()
    for m in mats:
        me.materials.append(bc.MATS[m] if isinstance(m, str) else m)
    ob = bpy.data.objects.new(name, me)
    bc.SCENE.collection.objects.link(ob)
    if register:
        bc.ALL_DETAILS.append(ob)
    return ob


# --------------------------------------------------------------------------- road

def build_road():
    make_ribbon("Road", "Asphalt", 0.0, L, -HW, HW, ds=1.5, cols=10,
                z_fn=lambda s, t, d: crown(d), uv_mode="lat", u_tiles=2.0, v_scale=6.0)
    # subtle edge lines (white paint) on both sides
    for sgn in (-1, 1):
        make_ribbon("EdgeLine", "RoadPaint", 0.0, L, sgn * (HW - 0.22), sgn * (HW - 0.10), ds=2.0, cols=1,
                    z_fn=lambda s, t, d: crown(d) + 0.004)
    # start/finish checker strip (13 m x 2 m)
    make_ribbon("StartLine", "Checker", -1.0, 1.0, -HW, HW, ds=0.5, cols=13,
                z_fn=lambda s, t, d: crown(d) + 0.008, uv_mode="lat", u_tiles=1.0, v_scale=2.0, v_offset=0.5)
    # grid slots (white brackets) behind the line
    for i in range(6):
        s_i = L - 9.0 - i * 6.5
        lane = -2.5 if i % 2 == 0 else 2.5
        yaw = tangent_yaw(s_i)
        p = bp(s_i + 1.55, lane, 0.062)
        bc.add_box("GridBar", "RoadPaint", p, (0.14, 2.25, 0.010), rot=(0, 0, yaw), bevel=0.002, segs=1, box_uv_scale=1.0)
        for lr in (-1.02, 1.02):
            p2 = bp(s_i + 1.05, lane + lr, 0.062)
            bc.add_box("GridTick", "RoadPaint", p2, (0.86, 0.12, 0.010), rot=(0, 0, yaw), bevel=0.002, segs=1, box_uv_scale=1.0)


def kappa_at_s(s):
    s = s % L
    for seg in td.SEGMENTS:
        if s <= seg["s1"] + 1e-9:
            if seg["kind"] == "arc":
                return seg["sweep"] / seg["length"]
            return 0.0
    return 0.0


def racing_line_lateral():
    """Smoothed lateral offset of the rubbered-in racing line along the lap."""
    step = 1.0
    n = int(round(L / step))
    raw = []
    for i in range(n):
        s = i * step
        # inside of a corner: right turns -> +lateral, left turns -> -lateral
        raw.append(2.35 * max(-1.0, min(1.0, kappa_at_s(s) / 0.028)))
    # box blur a few passes (wrap around)
    for _ in range(14):
        raw = [(raw[(i - 1) % n] + raw[i] + raw[(i + 1) % n]) / 3.0 for i in range(n)]

    def fn(s):
        u = (s % L) / step
        i = int(u) % n
        j = (i + 1) % n
        t = u - int(u)
        return raw[i] * (1 - t) + raw[j] * t
    return fn


def build_racing_line():
    rl = racing_line_lateral()
    make_ribbon("RacingLine", "RubberDecal", 0.0, L, lambda s: rl(s) - 1.75, lambda s: rl(s) + 1.75,
                ds=1.5, cols=3, z_fn=lambda s, t, d: crown(rl(s)) + 0.007, uv_mode="lat", u_tiles=1.0, v_scale=5.0)
    # a few heavy braking skid marks at corner entries
    skids = [(104, 132, 3.2, 4.3), (186, 214, 2.6, 4.6), (314, 332, -1.5, 2.4), (336, 351, 2.6, -0.8),
             (482, 503, 3.0, 4.2), (552, 566, 2.0, 3.8)]
    for k, (s0, s1, l0, l1) in enumerate(skids):
        make_ribbon("Skid", "RubberDecal", s0, s1, lambda s, a=l0, b=l1, s0=s0, s1=s1: a + (b - a) * (s - s0) / (s1 - s0) - 0.36,
                    lambda s, a=l0, b=l1, s0=s0, s1=s1: a + (b - a) * (s - s0) / (s1 - s0) + 0.36,
                    ds=1.2, cols=1, z_fn=lambda s, t, d: crown(d) + 0.009, uv_mode="lat", u_tiles=1.0, v_scale=3.0)


def build_curbs():
    # (radius, sweep) arcs longer than 60 degrees get proper red/white curbs
    prof_u = [(0.00, -0.01), (0.02, 0.046), (0.16, 0.056), (0.55, 0.054), (0.95, 0.044), (1.12, 0.018), (1.22, -0.025)]

    def prof_fn(side, s):
        return [(side * (HW - 0.04 + u), z) for (u, z) in prof_u]

    for seg in td.SEGMENTS:
        if seg["kind"] != "arc" or abs(math.degrees(seg["sweep"])) < 60:
            continue
        s0 = seg["s0"] - 7.0
        s1 = seg["s1"] + 7.0
        for side in (-1, 1):
            make_profile_ribbon("Curb", "Curb", s0, s1, 0.5, lambda s, sd=side: prof_fn(sd, s), side=side,
                                u_along=8.0, uv_v_mode="norm", smooth_angle=50)


# --------------------------------------------------------------------------- armco + tyre walls

CORNER_ARCS = [seg for seg in td.SEGMENTS if seg["kind"] == "arc" and abs(math.degrees(seg["sweep"])) >= 60]
# outside tyre walls (all proper corners are right-handers -> outside = left, lateral negative)
TIRE_ZONES = [(seg["s0"] - 11.0, seg["s1"] + 11.0) for seg in CORNER_ARCS]


def build_armco():
    wbeam = [(-0.00, 0.31), (-0.05, 0.355), (-0.05, 0.415), (0.00, 0.465), (-0.05, 0.515), (-0.05, 0.575), (0.00, 0.63), (0.00, 0.73)]

    def intervals_for(side):
        if side > 0:
            return [(0.0, L)]
        # left side: cut out the tyre-wall zones (wrap-aware)
        cuts = sorted([(a % L, b % L) if b < L else (a, L) for a, b in TIRE_ZONES])
        # TIRE_ZONES are within [0, L]; build complement
        out = []
        cur = 0.0
        for a, b in sorted(TIRE_ZONES):
            a = max(0.0, a)
            b = min(L, b)
            if a > cur + 4.0:
                out.append((cur + 1.5, a - 1.5))
            cur = max(cur, b)
        if cur < L - 4.0:
            out.append((cur + 1.5, L - 0.5))
        # handle wrap: first interval starting at 0 and last ending at L are contiguous across the line
        return out

    for side in (-1, 1):
        ivs = intervals_for(side)
        for (a, b) in ivs:
            if b - a < 3.0:
                continue

            def prof(s, sd=side):
                return [(sd * (8.50 + off), z) for (off, z) in wbeam]

            make_profile_ribbon("Armco", "Galvanized", a, b, 1.5, prof, side=side, u_along=2.0, uv_v_mode="index", smooth_angle=35)
            # posts every 4 m
            s = a + 1.5
            while s < b:
                yaw = tangent_yaw(s)
                bc.add_box("ArmcoPost", "SteelDark", bp(s, side * 8.60, 0.40), (0.11, 0.15, 0.80), rot=(0, 0, yaw), bevel=0.0, box_uv_scale=0.5)
                # block spacer between post and rail
                bc.add_box("ArmcoBlock", "SteelDark", bp(s, side * 8.53, 0.53), (0.20, 0.09, 0.30), rot=(0, 0, yaw), bevel=0.0, box_uv_scale=0.5)
                s += 4.0


def build_tire_walls():
    for (s0, s1) in TIRE_ZONES:
        s = s0
        idx = 0
        while s <= s1:
            lat = -8.70
            for k in range(3):
                z = 0.115 + k * 0.238
                mat = "TireStack"
                if k == 2:
                    if idx % 6 == 2:
                        mat = "TireRed"
                    elif idx % 6 == 4:
                        mat = "TireWhite"
                c = bp(s, lat, z)
                bc.add_cyl("TireWall", mat, c, 0.305, 0.232, axis="Z", verts=14, box_uv_scale=0.5)
            s += 0.60
            idx += 1


# --------------------------------------------------------------------------- signs & text helpers

def face_rot(code):
    """Rotation placing XY-plane text onto a vertical sign facing the given direction."""
    if code == "-x":      # viewer at -X looking +X: right = -Y, up = +Z, normal = -X
        bx, by, bz = (0, -1, 0), (0, 0, 1), (-1, 0, 0)
    elif code == "+x":    # viewer at +X looking -X
        bx, by, bz = (0, 1, 0), (0, 0, 1), (1, 0, 0)
    elif code == "-y":    # viewer at -Y looking +Y
        bx, by, bz = (1, 0, 0), (0, 0, 1), (0, -1, 0)
    else:                 # viewer at +Y looking -Y
        bx, by, bz = (-1, 0, 0), (0, 0, 1), (0, 1, 0)
    return Matrix((bx, by, bz)).transposed().to_euler()


def add_sign_text(text, mat, size, loc, face, spacing=1.08, font=None, extrude=0.02):
    bc.add_flat_text("SignText", text, bc.MATS[mat], size, Vector(loc), face_rot(face), font=font or bc.FONT_DIN_ALT, extrude=extrude, spacing=spacing)


# --------------------------------------------------------------------------- start / finish gantry

def build_gantry():
    gx = td.START[0]  # -30, start line x in Godot -> Blender X
    for sy in (-8.95, 8.95):
        # tower legs
        for dx in (-0.24, 0.24):
            bc.add_box("GantryLeg", "SteelDark", (gx + dx, sy, 3.15), (0.13, 0.13, 6.3), bevel=0.012, segs=2, box_uv_scale=0.3)
        # horizontal + diagonal bracing on the track-facing face (x dir)
        for k in range(6):
            z0 = 0.45 + k * 1.05
            bc.add_box("GantryBrace", "SteelDark", (gx, sy, z0), (0.55, 0.07, 0.07), bevel=0.008, segs=1, box_uv_scale=0.3)
            diag_len = math.hypot(0.55, 1.05)
            ang = math.atan2(1.05, 0.55) * (1 if k % 2 == 0 else -1)
            bc.add_box("GantryDiag", "SteelDark", (gx, sy, z0 + 0.52), (diag_len, 0.055, 0.055), rot=(0, -ang, 0), bevel=0.006, segs=1, box_uv_scale=0.3)
        # footing
        bc.add_box("GantryFoot", "Concrete", (gx, sy, 0.22), (0.95, 0.95, 0.44), bevel=0.04, segs=2, box_uv_scale=1.5)
    # bridge truss along Y at x = gx
    for zc in (5.42, 6.12):
        for dx in (-0.24, 0.24):
            bc.add_box("GantryChord", "SteelDark", (gx + dx, 0.0, zc), (0.11, 18.0, 0.11), bevel=0.01, segs=1, box_uv_scale=0.3)
    nb = 14
    for k in range(nb + 1):
        y = -8.95 + 17.9 * k / nb
        bc.add_box("GantryStrut", "SteelDark", (gx, y, 5.77), (0.50, 0.06, 0.66), rot=(radians(90), 0, 0), bevel=0.0, box_uv_scale=0.3)
        if k < nb:
            y2 = -8.95 + 17.9 * (k + 0.5) / nb
            dl = math.hypot(17.9 / nb, 0.70)
            ang = math.atan2(0.70, 17.9 / nb) * (1 if k % 2 == 0 else -1)
            bc.add_box("GantryDiag2", "SteelDark", (gx, y2, 5.77), (0.055, dl, 0.055), rot=(ang, 0, 0), bevel=0.0, box_uv_scale=0.3)
    # sign board (dark) + yellow/white typography on both faces
    bc.add_box("GantryBoard", "SignDark", (gx, 0.0, 5.80), (0.20, 12.6, 0.86), bevel=0.02, segs=2, box_uv_scale=0.5)
    for sgn, face in ((-1, "-x"), (1, "+x")):
        add_sign_text("RACER3D", "SignYellow", 0.56, (gx + sgn * 0.115, 1.55, 5.80), face, spacing=1.10)
        add_sign_text("RACEWAY", "SignWhite", 0.44, (gx + sgn * 0.115, -2.55, 5.80), face, spacing=1.16)
        # yellow accent ticks at the ends
        for ey in (-5.9, 5.9):
            bc.add_box("BoardAccent", "SignYellow", (gx + sgn * 0.108, ey, 5.80), (0.012, 0.45, 0.52), bevel=0.0, box_uv_scale=0.5)
    # start light pods under the bridge (two rows of 5 lamps, visible from both directions)
    for k in range(5):
        y = -2.4 + k * 1.2
        bc.add_box("LightPod", "SteelDark", (gx, y, 5.02), (0.30, 0.46, 0.34), bevel=0.035, segs=2, box_uv_scale=0.3)
        for sgn in (-1, 1):
            bc.add_ellipsoid("LightLens", "StartLightRed", (gx + sgn * 0.155, y, 5.02), (0.035, 0.10, 0.10), segs=16, rings=8, box_uv_scale=0.3)
    # small hanger struts from truss to pods
    for k in range(5):
        y = -2.4 + k * 1.2
        bc.add_box("LightHanger", "SteelDark", (gx, y, 5.27), (0.07, 0.07, 0.22), bevel=0.0, box_uv_scale=0.3)


# --------------------------------------------------------------------------- pit lane & pit building

def build_pit_complex():
    # pit lane ribbon (infield side of the start straight, lateral +)
    make_ribbon("PitLane", "Asphalt", -14.0, 100.0, 9.7, 14.4, ds=2.0, cols=2, z_fn=lambda s, t, d: 0.004, uv_mode="lat", u_tiles=1.0, v_scale=6.0)
    make_ribbon("PitEntry", "Asphalt", -48.0, -14.0, lambda s: 6.55, lambda s: 8.6 + (14.4 - 8.6) * (s + 48.0) / 34.0,
                ds=2.0, cols=3, z_fn=lambda s, t, d: 0.002, uv_mode="lat", u_tiles=1.0, v_scale=6.0)
    make_ribbon("PitExit", "Asphalt", 100.0, 132.0, lambda s: 9.7 - (9.7 - 6.55) * (s - 100.0) / 32.0, lambda s: 14.4,
                ds=2.0, cols=3, z_fn=lambda s, t, d: 0.002, uv_mode="lat", u_tiles=1.0, v_scale=6.0)
    # pit lane edge lines
    make_ribbon("PitLine", "RoadPaint", -30.0, 100.0, 9.78, 9.90, ds=3.0, z_fn=lambda s, t, d: 0.012)
    make_ribbon("PitLine2", "RoadPaint", -14.0, 100.0, 14.22, 14.34, ds=3.0, z_fn=lambda s, t, d: 0.012)

    # ---- concrete pit wall with sponsor boards ----
    s = -20.0
    while s < 86.0:
        p = bp(s + 1.0, 8.46, 0.52)
        # only the straight part of the lap is straight here (s in [-30, 95])
        yaw = tangent_yaw(s + 1.0)
        bc.add_box("PitWallBlock", "Concrete", p, (1.94, 0.26, 1.04), rot=(0, 0, yaw), bevel=0.03, segs=2, box_uv_scale=1.4)
        s += 2.0
    boards = [(-14.0, "SignYellow", "RACER3D", "SignDark"), (-2.0, "SignWhite", "RACEWAY", "SignDark"),
              (10.0, "SignRed", "GT SPORT", "SignWhite"), (22.0, "SignDark", "RACER3D", "SignYellow"),
              (34.0, "SignYellow", "RACER3D", "SignDark"), (46.0, "SignWhite", "RACEWAY", "SignDark"),
              (58.0, "SignRed", "GT SPORT", "SignWhite"), (70.0, "SignDark", "RACER3D", "SignYellow")]
    for (sc, bg, txt, fg) in boards:
        p = bp(sc, 8.30, 0.63)
        yaw = tangent_yaw(sc)
        bc.add_box("PitBoard", bg, p, (9.4, 0.05, 0.62), rot=(0, 0, yaw), bevel=0.012, segs=1, box_uv_scale=0.5)
        add_sign_text(txt, fg, 0.44, (p.x, p.y - 0.035, 0.63), "+y", spacing=1.12, extrude=0.012)
    # yellow pit wall cap stripe
    make_ribbon("PitWallCap", "SignYellow", -20.0, 86.0, 8.34, 8.58, ds=4.0, z_fn=lambda s, t, d: 1.055, cols=1)

    # ---- pit building (infield, X -58..48, front face at Blender Y=-15.4) ----
    y_front, y_back = -15.4, -25.2
    x0, x1 = -58.0, 46.0
    cx, ly = (x0 + x1) * 0.5, (y_front + y_back) * 0.5
    bc.add_box("PitBuilding", "Concrete", (cx, ly, 3.1), (x1 - x0, y_front - y_back, 6.2), bevel=0.06, segs=2, box_uv_scale=2.2)
    # roof canopy with overhang over the pit lane
    roof_front = -12.0
    bc.add_box("PitRoof", "RoofMembrane", (cx, (roof_front + y_back - 0.6) * 0.5, 6.38), (x1 - x0 + 2.6, y_back - 0.6 - roof_front, 0.30), bevel=0.04, segs=2, box_uv_scale=2.0)
    bc.add_box("PitRoofFascia", "SignDark", (cx, roof_front + 0.02, 6.38), (x1 - x0 + 2.6, 0.10, 0.50), bevel=0.02, segs=1, box_uv_scale=0.5)
    # canopy columns along the pit lane
    for k in range(10):
        x = -55.0 + k * 11.0
        bc.add_cyl("CanopyColumn", "SteelLight", (x, roof_front + 0.35, 3.15), 0.15, 6.3, axis="Z", verts=16, box_uv_scale=0.4)
    # garage openings + yellow lintels
    n_gar = 14
    for k in range(n_gar):
        gx = -52.0 + k * 7.0
        bc.add_box("GarageDoor", "Grille", (gx, y_front + 0.02, 1.85), (5.2, 0.12, 3.35), bevel=0.03, segs=2, box_uv_scale=0.6)
        bc.add_box("GarageLintel", "SignYellow", (gx, y_front + 0.04, 3.62), (5.4, 0.10, 0.10), bevel=0.01, segs=1, box_uv_scale=0.5)
        # workshop interior hint: horizontal shutter slats
        for zz in (1.1, 1.9, 2.7):
            bc.add_box("GarageSlat", "SignDark", (gx, y_front + 0.09, zz), (5.0, 0.03, 0.06), bevel=0.0, box_uv_scale=0.5)
    # upper floor glazing band + mullions
    bc.add_box("PitGlazing", "PitGlass", (cx, y_front + 0.03, 5.02), (x1 - x0 - 2.0, 0.10, 1.20), bevel=0.02, segs=1, box_uv_scale=0.8)
    for k in range(30):
        x = x0 + 2.0 + k * 3.5
        bc.add_box("PitMullion", "SteelLight", (x, y_front + 0.08, 5.02), (0.08, 0.08, 1.22), bevel=0.0, box_uv_scale=0.4)
    # signage on the canopy fascia facing the track (+Y)
    add_sign_text("RACER3D", "SignYellow", 0.62, (-22.0, roof_front + 0.085, 6.38), "+y", spacing=1.12)
    add_sign_text("RACE TEAM", "SignWhite", 0.40, (14.0, roof_front + 0.085, 6.38), "+y", spacing=1.14)

    # ---- timing tower at the east end ----
    tx0, tx1 = 46.5, 57.0
    ty0, ty1 = -15.0, -23.5
    tcx, tcy = (tx0 + tx1) * 0.5, (ty0 + ty1) * 0.5
    bc.add_box("TowerBody", "Concrete", (tcx, tcy, 7.6), (tx1 - tx0, ty0 - ty1, 15.2), bevel=0.07, segs=2, box_uv_scale=2.4)
    bc.add_box("TowerGlass", "PitGlass", (tcx, ty0 + 0.03, 11.6), (tx1 - tx0 - 1.8, 0.10, 3.6), bevel=0.02, segs=1, box_uv_scale=0.8)
    for k in range(4):
        bc.add_box("TowerMullion", "SteelLight", (tx0 + 1.4 + k * 2.55, ty0 + 0.09, 11.6), (0.10, 0.10, 3.62), bevel=0.0, box_uv_scale=0.4)
    bc.add_box("TowerCap", "RoofMembrane", (tcx, tcy - 0.5, 15.35), (tx1 - tx0 + 2.2, ty0 - ty1 + 1.2, 0.34), bevel=0.05, segs=2, box_uv_scale=2.0)
    bc.add_box("TowerSignBoard", "SignDark", (tcx, ty0 + 0.06, 14.35), (9.6, 0.14, 0.86), bevel=0.02, segs=1, box_uv_scale=0.5)
    add_sign_text("RACER3D", "SignYellow", 0.58, (tcx, ty0 + 0.145, 14.35), "+y", spacing=1.12)
    # timing display board with red LED frame
    bc.add_box("TimingBoard", "SignDark", (tcx, ty0 + 0.07, 7.6), (8.2, 0.14, 2.5), bevel=0.03, segs=2, box_uv_scale=0.5)
    for dz in (-1.12, 1.12):
        bc.add_box("TimingLedFrame", "StartLightRed", (tcx, ty0 + 0.15, 7.6 + dz), (7.7, 0.03, 0.07), bevel=0.0, box_uv_scale=0.5)
    add_sign_text("TIMING", "SignWhite", 0.62, (tcx, ty0 + 0.155, 7.75), "+y", spacing=1.22)
    add_sign_text("RACER3D RACEWAY", "SignYellow", 0.24, (tcx, ty0 + 0.155, 7.05), "+y", spacing=1.2, extrude=0.01)
    # timing tower glazing frame accent
    bc.add_box("TowerBelt", "SignYellow", (tcx, ty0 + 0.04, 9.25), (tx1 - tx0 - 0.6, 0.10, 0.14), bevel=0.01, segs=1, box_uv_scale=0.5)


# --------------------------------------------------------------------------- grandstand (outside start straight, +Y)

def build_grandstand():
    rng = random.Random(7)
    gx0, gx1 = -58.0, 44.0
    gcx = (gx0 + gx1) * 0.5
    glen = gx1 - gx0
    rows = 10
    row_depth, row_rise = 1.36, 0.47
    y0, z0 = 11.6, 0.62
    seat_mats = ["SeatRed", "SeatYellow", "SeatWhite", "SeatGrey", "SeatNavy"]
    fan_mats = ["FanRed", "FanYellow", "FanWhite", "FanNavy", "FanOrange", "FanBlack", "FanTeal"]
    skin_mats = ["SkinA", "SkinB", "SkinC"]
    # stepped terrace + seats + spectators
    for r in range(rows):
        yf = y0 + r * row_depth
        zt = z0 + r * row_rise
        bc.add_box("StandStep", "Concrete", (gcx, yf + row_depth * 0.5, zt * 0.5), (glen, row_depth + 0.02, zt), bevel=0.025, segs=1, box_uv_scale=2.2)
        # seats
        n_seats = 174
        pitch = (glen - 3.0) / n_seats
        section_mat = ["SeatRed", "SeatYellow", "SeatWhite", "SeatRed", "SeatNavy", "SeatGrey"]
        for i in range(n_seats):
            sx = gx0 + 1.5 + (i + 0.5) * pitch
            smat = section_mat[min(int((i / n_seats) * len(section_mat)), len(section_mat) - 1)]
            bc.add_box("Seat", smat, (sx, yf + 0.82, zt + 0.22), (0.50, 0.44, 0.44), bevel=0.04, segs=1, box_uv_scale=0.5)
            # spectator (about 24% occupancy, denser in the centre sections)
            centre_bias = 0.34 - 0.22 * abs((i / n_seats) - 0.5)
            if rng.random() < centre_bias:
                fm = rng.choice(fan_mats)
                sk = rng.choice(skin_mats)
                bc.add_box("FanTorso", fm, (sx, yf + 0.80, zt + 0.22 + 0.30), (0.40, 0.30, 0.56), bevel=0.09, segs=2, box_uv_scale=0.5)
                bc.add_ellipsoid("FanHead", sk, (sx, yf + 0.80, zt + 0.22 + 0.67), (0.115, 0.115, 0.135), segs=12, rings=8, box_uv_scale=0.5)
    top_y = y0 + rows * row_depth
    top_z = z0 + rows * row_rise
    # back wall + side walls
    bc.add_box("StandBackWall", "Concrete", (gcx, top_y + 0.25, (top_z + 0.6) * 0.5), (glen + 0.8, 0.40, top_z + 0.6), bevel=0.04, segs=2, box_uv_scale=2.2)
    for sx in (gx0 - 0.3, gx1 + 0.3):
        bc.add_box("StandSideWall", "Concrete", (sx, (y0 + top_y) * 0.5, (top_z + 0.6) * 0.5), (0.38, top_y - y0 + 0.5, top_z + 0.6), bevel=0.04, segs=2, box_uv_scale=2.2)
    # front low wall
    bc.add_box("StandFrontWall", "Concrete", (gcx, y0 - 0.25, 0.66), (glen + 0.6, 0.30, 1.32), bevel=0.04, segs=2, box_uv_scale=2.2)
    # roof canopy
    roof_y0, roof_y1, roof_z = y0 - 1.1, top_y + 1.3, top_z + 2.45
    bc.add_box("StandRoof", "RoofMembrane", (gcx, (roof_y0 + roof_y1) * 0.5, roof_z), (glen + 3.4, roof_y1 - roof_y0, 0.30), rot=(radians(3.5), 0, 0), bevel=0.04, segs=2, box_uv_scale=2.0)
    bc.add_box("StandRoofFascia", "SignDark", (gcx, roof_y0 + 0.02, roof_z - 0.07), (glen + 3.4, 0.12, 0.68), bevel=0.02, segs=1, box_uv_scale=0.5)
    add_sign_text("RACER3D RACEWAY", "SignYellow", 0.52, (gcx - 18.0, roof_y0 - 0.05, roof_z - 0.07), "-y", spacing=1.12)
    add_sign_text("GRANDSTAND", "SignWhite", 0.36, (gcx + 28.0, roof_y0 - 0.05, roof_z - 0.07), "-y", spacing=1.18)
    # back columns & raked roof beams
    n_cols = 9
    for k in range(n_cols):
        x = gx0 + 1.5 + k * (glen - 3.0) / (n_cols - 1)
        bc.add_box("StandColumn", "SteelDark", (x, top_y + 0.75, (roof_z + 0.6) * 0.5), (0.42, 0.42, roof_z + 0.6), bevel=0.03, segs=2, box_uv_scale=0.5)
        # raked beam from column top to the front roof edge
        p0 = Vector((x, top_y + 0.6, roof_z - 0.55))
        p1 = Vector((x, roof_y0 + 0.6, roof_z - 0.28))
        d = p1 - p0
        yaw_x = math.atan2(d.z, d.y)  # rotation about X so local Y follows beam
        bc.add_box("StandBeam", "SteelDark", ((p0 + p1) * 0.5), (0.22, d.length, 0.46), rot=(math.atan2(-d.z, d.y), 0, 0), bevel=0.025, segs=1, box_uv_scale=0.5)
    # catch fence: posts + rails
    fy = y0 - 0.55
    for k in range(27):
        x = gx0 + k * glen / 26.0
        bc.add_cyl("FencePost", "SteelDark", (x, fy, 2.15), 0.055, 4.3, axis="Z", verts=10, box_uv_scale=0.4)
    for zz in (1.55, 2.75, 3.95):
        bc.add_cyl("FenceRail", "SteelDark", (gcx, fy, zz), 0.038, glen + 0.4, axis="X", verts=8, box_uv_scale=0.4)


# --------------------------------------------------------------------------- floodlights

def build_floodlights():
    poles = [(125.0, -11.5), (268.0, -11.8), (352.0, -10.5), (465.0, -12.0), (578.0, 11.5), (60.0, 11.0)]
    # (s, lateral) converted to Blender positions
    pts = []
    for (s, lat) in poles:
        c = bp(s, lat, 0.0)
        pts.append(c)
    # also a couple in the infield
    pts += [Vector((55.0, -45.0, 0.0)), Vector((-20.0, -50.0, 0.0)), Vector((118.0, -40.0, 0.0))]
    for i, c in enumerate(pts):
        h = 13.0
        bc.add_cyl("FloodPole", "SteelLight", (c.x, c.y, h * 0.5), 0.16, h, axis="Z", verts=14, box_uv_scale=0.4)
        bc.add_cyl("FloodBase", "Concrete", (c.x, c.y, 0.25), 0.42, 0.5, axis="Z", verts=16, box_uv_scale=1.5)
        # aim toward the centre of the circuit
        target = Vector((20.0, -45.0, 0.0))
        ang = math.atan2(-(target.y - c.y), target.x - c.x)  # yaw
        rot = (0, 0, ang)
        # lamp bar
        head = Vector((c.x, c.y, h + 0.1))
        bc.add_box("FloodHead", "SteelDark", head, (0.55, 3.4, 0.34), rot=(radians(-12), 0, ang), bevel=0.04, segs=2, box_uv_scale=0.5)
        for k in range(4):
            off = Vector((-0.0, -1.2 + k * 0.8, 0.0))
            off.rotate(Euler((0, 0, ang), "XYZ"))
            lp = head + off + Vector((-0.29 * cos(ang), 0.29 * sin(ang), -0.12))
            bc.add_box("FloodLamp", "LampGlow", lp, (0.06, 0.62, 0.24), rot=(radians(-12), 0, ang), bevel=0.02, segs=1, box_uv_scale=0.4)


# --------------------------------------------------------------------------- trees, hills, ground

def add_tree(x, y, scale, kind, rng, foliage_mat):
    trunk_h = (2.4 + rng.random() * 1.2) * scale
    # trunk
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=8, radius1=0.20 * scale, radius2=0.11 * scale, depth=trunk_h,
                          matrix=Matrix.Translation((x, y, trunk_h * 0.5)))
    bc.finalize_bm(bm, "TreeTrunk", [bc.MATS["TreeTrunk"]], sharp_angle=60, register=True)
    # foliage blobs
    blobs = []
    if kind == 0:  # broad oak / maple
        for k in range(5):
            a = rng.random() * 2 * pi
            r = rng.random() * 1.1 * scale
            blobs.append((x + r * cos(a), y + r * sin(a), trunk_h + (0.7 + rng.random() * 1.5) * scale, (1.5 + rng.random() * 0.9) * scale))
        blobs.append((x, y, trunk_h + 2.5 * scale, 2.1 * scale))
    elif kind == 1:  # cypress / poplar (tall narrow)
        for k in range(4):
            blobs.append((x + (rng.random() - 0.5) * 0.25 * scale, y + (rng.random() - 0.5) * 0.25 * scale, trunk_h + (0.8 + k * 1.35) * scale, (1.05 - k * 0.16) * scale))
    else:  # cluster of small trees
        for k in range(3):
            a = rng.random() * 2 * pi
            r = rng.random() * 1.2 * scale
            blobs.append((x + r * cos(a), y + r * sin(a), trunk_h + (0.4 + rng.random() * 0.7) * scale, (1.15 + rng.random() * 0.5) * scale))
    for (bx, by, bz, br) in blobs:
        bm = bmesh.new()
        ret = bmesh.ops.create_icosphere(bm, subdivisions=2, radius=1.0)
        for v in bm.verts:
            p = v.co.copy()
            v.co.x *= br * 1.05
            v.co.y *= br * 1.05
            v.co.z *= br * 0.82
            # organic lumpiness
            n = noise.noise(Vector((p.x * 1.3 + bx * 0.3, p.y * 1.3 + by * 0.3, p.z * 1.3 + bz * 0.2)))
            v.co += p * (0.20 * n)
            v.co += Vector((bx, by, bz))
        bc.finalize_bm(bm, "Foliage", [bc.MATS[foliage_mat]], sharp_angle=80, box_uv_scale=2.0, register=True)


def build_trees():
    rng = random.Random(2026)
    placed = []

    def try_place(x, y, min_d):
        return all((px - x) ** 2 + (py - y) ** 2 > min_d ** 2 for px, py in placed)

    def valid(x, y):
        # distance to circuit centreline
        best = 1e9
        for i in range(0, len(td.SEGMENTS) * 0 + 585, 3):
            s = i * L / 585.0
            c = bp(s, 0.0, 0.0)
            d = (c.x - x) ** 2 + (c.y - y) ** 2
            if d < best:
                best = d
        if best < 16.5 ** 2:
            return False
        # pit complex / grandstand exclusion
        if -66 < x < 62 and -30 < y < -7:
            return False
        if -64 < x < 52 and 6 < y < 34:
            return False
        if 42 < x < 60 and -26 < y < 25:
            return False
        return True

    # infield trees (south of the start straight, inside the loop)
    infield_regions = [(8, 105, -76, -33), (60, 112, -34, -18), (-42, 0, -56, -30), (20, 92, -88, -80)]
    for i in range(70):
        x = rng.uniform(-140, 200)
        y = rng.uniform(-135, 115)
        if not valid(x, y):
            continue
        if not try_place(x, y, 6.5):
            continue
        placed.append((x, y))
        kind = rng.choice([0, 0, 1, 2])
        fm = rng.choice(["FoliageDark", "FoliageMid", "FoliageMid", "FoliageOlive"])
        add_tree(x, y, rng.uniform(0.9, 1.55), kind, rng, fm)
        if len(placed) >= 52:
            break
    # denser clumps in the infield
    for reg in infield_regions:
        x0, x1, y0, y1 = reg
        for i in range(10):
            x = rng.uniform(x0, x1)
            y = rng.uniform(y0, y1)
            if not valid(x, y) or not try_place(x, y, 5.5):
                continue
            placed.append((x, y))
            kind = rng.choice([0, 1, 2])
            fm = rng.choice(["FoliageDark", "FoliageMid", "FoliageOlive"])
            add_tree(x, y, rng.uniform(0.8, 1.3), kind, rng, fm)
    print("[track] trees:", len(placed))


def build_hills():
    rng = random.Random(99)
    specs = []
    for k in range(14):
        a = 2 * pi * k / 14 + rng.uniform(-0.12, 0.12)
        r = rng.uniform(330, 470)
        specs.append((35 + r * cos(a), -45 + r * sin(a), rng.uniform(110, 190), rng.uniform(80, 150), rng.uniform(28, 62)))
    for (x, y, rx, ry, h) in specs:
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=40, v_segments=20, radius=1.0)
        for v in bm.verts:
            p = v.co.copy()
            # squash bottom half, shape into a hill
            z = max(p.z, -0.15)
            n = noise.noise(Vector((p.x * 1.6 + x * 0.05, p.y * 1.6 + y * 0.05, 0.3)))
            n2 = noise.noise(Vector((p.x * 3.5 + x * 0.1, p.y * 3.5 + y * 0.07, 1.3)))
            k = 1.0 + 0.22 * n + 0.08 * n2
            v.co = Vector((x + p.x * rx * k, y + p.y * ry * k, -4.0 + z * h * (0.86 + 0.3 * n)))
        bc.finalize_bm(bm, "Hill", [bc.MATS["Hill"]], sharp_angle=85, box_uv_scale=40.0, register=True)


def build_ground():
    # large grass plane (slightly below the track), with UV tiling
    S = 1200.0
    verts = [(-S * 0.5, -S * 0.5, -0.035), (S * 0.5, -S * 0.5, -0.035), (S * 0.5, S * 0.5, -0.035), (-S * 0.5, S * 0.5, -0.035)]
    # subdivide for a little gentle undulation far from the track? keep it flat & clean near the circuit
    n = 64
    verts, uvs, faces = [], [], []
    for iy in range(n + 1):
        for ix in range(n + 1):
            x = -S * 0.5 + S * ix / n
            y = -S * 0.5 + S * iy / n
            # gentle rise only very far away (> 150 m from circuit centre)
            dx = x - 20.0
            dy = y + 45.0
            rr = math.hypot(dx, dy)
            z = -0.04
            if rr > 170.0:
                t = min((rr - 170.0) / 200.0, 1.0)
                z += (t * t) * (3.0 + 4.0 * (0.5 + 0.5 * noise.noise(Vector((x * 0.006, y * 0.006, 0.5)))))
            verts.append((x, y, z))
            uvs.append((x / 26.0, y / 26.0))
    for iy in range(n):
        for ix in range(n):
            a = iy * (n + 1) + ix
            b = a + 1
            c = a + (n + 1) + 1
            d = a + (n + 1)
            faces.append((a, b, c, d))
    make_mesh_obj("Ground", verts, faces, ["Grass"], uvs=uvs, smooth=True, sharp_angle=80, register=True)


# --------------------------------------------------------------------------- main

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bc.SCENE = bpy.context.scene
    bc.ALL_DETAILS = []
    build_track_materials()
    build_ground()
    build_road()
    build_racing_line()
    build_curbs()
    build_armco()
    build_tire_walls()
    build_gantry()
    build_pit_complex()
    build_grandstand()
    build_floodlights()
    build_hills()
    build_trees()

    # join everything into one static world mesh
    valid = []
    for o in bc.ALL_DETAILS:
        try:
            _ = o.name
            valid.append(o)
        except ReferenceError:
            pass
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in valid:
        o.select_set(True)
    bpy.context.view_layer.objects.active = valid[0]
    bpy.ops.object.join()
    track = bpy.context.view_layer.objects.active
    track.name = "Track"
    track.data.name = "Track"
    print("[track] verts=%d polys=%d mats=%d" % (len(track.data.vertices), len(track.data.polygons), len(track.data.materials)))

    # export
    for o in bpy.context.selected_objects:
        o.select_set(False)
    track.select_set(True)
    bpy.context.view_layer.objects.active = track
    glb = os.path.join(MODELS, "track.glb")
    bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_materials="EXPORT", export_image_format="AUTO",
                              export_texcoords=True, export_normals=True, export_tangents=False,
                              export_cameras=False, export_lights=False, export_animations=False)
    print("[track] exported", glb, "%.1f MB" % (os.path.getsize(glb) / 1e6))
    blend = os.path.join(HERE, "track.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    print("[track] saved", blend)


if __name__ == "__main__":
    main()
