"""Build the Racer3D hero car (GT3-style racer) procedurally and export GLB.

    /Applications/Blender.app/Contents/MacOS/Blender -b --python blender/build_car.py

Outputs:
    blender/car.blend
    assets/models/car.glb

Car faces +Y in Blender (-> -Z in Godot / glTF).  Hierarchy in the GLB:
    Racer3D_GT (empty)
      Body            static body, aero, lights, interior, brakes calipers
      Wheel_FL/FR/RL/RR   wheel meshes with origin at the wheel centre
"""
import bpy
import bmesh
import math
import os
import sys
from math import radians, sin, cos, pi, sqrt, exp
from mathutils import Vector, Matrix, Euler

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
TEX = os.path.join(ROOT, "assets", "textures")
MODELS = os.path.join(ROOT, "assets", "models")
os.makedirs(MODELS, exist_ok=True)
sys.path.insert(0, HERE)

def _font_path(bundled, mac_path):
    """Prefer the repo-bundled font so asset builds also run on Windows/Linux."""
    local = os.path.join(ROOT, "assets", "fonts", bundled)
    if os.path.exists(local):
        return local
    return mac_path


FONT_DIN = _font_path("DINCondensedBold.ttf", "/System/Library/Fonts/Supplemental/DIN Condensed Bold.ttf")
FONT_DIN_ALT = _font_path("DINAlternateBold.ttf", "/System/Library/Fonts/Supplemental/DIN Alternate Bold.ttf")
FONT_AVENIR_COND = _font_path("DINCondensedBold.ttf", "/System/Library/Fonts/Avenir Next Condensed.ttc")

# --------------------------------------------------------------------------- geometry constants
Y_REAR, Y_FRONT = -2.27, 2.27
Z_FLOOR = 0.115
WHEEL_R = 0.360
WHEELBASE = 2.66
Y_AXLE_F, Y_AXLE_R = 1.38, -1.28
X_WHEEL = 0.86
W_TIRE_F, W_TIRE_R = 0.285, 0.34
ARCH_R = WHEEL_R + 0.040
RIM_R = 0.262

# --------------------------------------------------------------------------- profile curves

def curve_eval(keys, x):
    xs = [k[0] for k in keys]
    ys = [k[1] for k in keys]
    if x <= xs[0]:
        return ys[0]
    if x >= xs[-1]:
        return ys[-1]
    i = 0
    while xs[i + 1] < x:
        i += 1
    x0, x1, y0, y1 = xs[i], xs[i + 1], ys[i], ys[i + 1]
    h = x1 - x0
    t = (x - x0) / h
    m0 = (ys[i + 1] - ys[i - 1]) / (xs[i + 1] - xs[i - 1]) if i > 0 else (y1 - y0) / h
    m1 = (ys[i + 2] - ys[i]) / (xs[i + 2] - xs[i]) if i + 2 < len(xs) else (y1 - y0) / h
    t2, t3 = t * t, t * t * t
    return (2 * t3 - 3 * t2 + 1) * y0 + (t3 - 2 * t2 + t) * h * m0 + (-2 * t3 + 3 * t2) * y1 + (t3 - t2) * h * m1


K_W = [  # half width of the body at its widest point
    (-2.27, 0.72), (-2.20, 0.835), (-2.05, 0.925), (-1.85, 0.975), (-1.55, 0.99), (-1.28, 1.00),
    (-0.95, 0.985), (-0.45, 0.955), (0.0, 0.945), (0.5, 0.955), (0.95, 0.975), (1.38, 0.995),
    (1.68, 0.975), (1.9, 0.935), (2.08, 0.875), (2.20, 0.80), (2.27, 0.70),
]
K_ZB = [  # shoulder / beltline height
    (-2.27, 0.76), (-2.15, 0.825), (-1.9, 0.885), (-1.6, 0.915), (-1.28, 0.93), (-0.95, 0.905),
    (-0.5, 0.875), (0.0, 0.86), (0.5, 0.85), (0.9, 0.845), (1.15, 0.85), (1.38, 0.855),
    (1.65, 0.84), (1.9, 0.79), (2.08, 0.735), (2.2, 0.645), (2.27, 0.585),
]
K_ZT = [  # centre line top height
    (-2.27, 0.74), (-2.22, 0.80), (-2.10, 0.855), (-1.85, 0.895), (-1.5, 0.925), (-1.28, 0.945),
    (-1.1, 0.98), (-0.8, 1.07), (-0.55, 1.165), (-0.35, 1.205), (-0.15, 1.222), (0.05, 1.218),
    (0.14, 1.20), (0.3, 1.135), (0.5, 1.04), (0.68, 0.945), (0.84, 0.865), (0.95, 0.84),
    (1.2, 0.81), (1.5, 0.78), (1.8, 0.715), (2.02, 0.65), (2.18, 0.59), (2.27, 0.525),
]
K_XR = [  # rail (roof edge / hood crown line) half width
    (-2.27, 0.36), (-2.1, 0.50), (-1.8, 0.56), (-1.4, 0.58), (-1.2, 0.59), (-0.9, 0.60),
    (-0.56, 0.625), (-0.2, 0.63), (0.14, 0.635), (0.4, 0.655), (0.65, 0.695), (0.84, 0.72),
    (0.9, 0.68), (1.05, 0.62), (1.3, 0.57), (1.6, 0.52), (1.9, 0.45), (2.1, 0.38), (2.27, 0.25),
]


def W_of(y):
    return curve_eval(K_W, y)


def zb_of(y):
    return curve_eval(K_ZB, y)


def zt_of(y):
    return curve_eval(K_ZT, y)


def xr_of(y):
    return curve_eval(K_XR, y)


def zr_of(y):
    zt, zb = zt_of(y), zb_of(y)
    dz = zt - zb
    if dz >= 0.16:
        return zt - 0.032
    if dz >= 0.0:
        return zt - 0.032 * (dz / 0.16)
    return zt + 0.35 * (-dz)


def side_x(y, z):
    W = W_of(y)
    return W * (0.955 + 0.045 * exp(-((z - 0.55) / 0.30) ** 2))


def arch_blend(y):
    """Return (b, ax) for the active wheel arch at station y."""
    for y_ax, wt in ((Y_AXLE_F, W_TIRE_F), (Y_AXLE_R, W_TIRE_R)):
        dy = abs(y - y_ax)
        if dy < ARCH_R:
            b = max(0.0, min(1.0, (ARCH_R - dy) / 0.07))
            b = b * b * (3 - 2 * b)
            az = WHEEL_R + sqrt(max(ARCH_R * ARCH_R - dy * dy, 0.0))
            return b, az, X_WHEEL - wt * 0.5 - 0.055
    return 0.0, 0.0, 0.0


def half_profile(y):
    """23 points (x>=0, z) from bottom centre to top centre at station y."""
    W, zb, zt, xr, zr = W_of(y), zb_of(y), zt_of(y), xr_of(y), zr_of(y)
    b, az, xw = arch_blend(y)
    zf = Z_FLOOR
    pts = []
    # col 0: bottom centre
    pts.append((0.0, zf))
    # col 1: floor edge
    pts.append((W * 0.86, zf))
    # cols 2..5: lower side / wheel-arch detour
    base = [(side_x(y, 0.17), 0.17), (side_x(y, 0.25), 0.25), (side_x(y, 0.33), 0.33), (side_x(y, 0.42), 0.42)]
    if b > 0.0:
        well = [
            (xw, zf + 0.02),
            (xw, max(az - 0.14, zf + 0.05)),
            (side_x(y, max(az, 0.2)) - 0.045, max(az - 0.012, zw_safe(az))),
            (side_x(y, az + 0.05), az + 0.05),
        ]
        for k in range(4):
            pts.append((base[k][0] + (well[k][0] - base[k][0]) * b, base[k][1] + (well[k][1] - base[k][1]) * b))
    else:
        pts.extend(base)
    # cols 6..12: outer side up to shoulder
    z5 = pts[5][1]
    for k in range(1, 7):
        t = k / 7.0
        z = z5 + (zb - z5) * t
        pts.append((side_x(y, z), z))
    pts.append((W * 0.977, zb))  # col 12: shoulder  (replaces the k=7 point)
    # cols 13..16: shoulder -> rail (Bezier)
    S = Vector((W * 0.977, zb))
    R = Vector((xr, zr))
    dzr = zr - zb
    C1 = Vector((S.x - 0.02, S.y + 0.55 * dzr)) if dzr > 0.01 else Vector((S.x - 0.06, S.y + 0.30 * dzr))
    C2 = Vector((R.x + 0.075, R.y - 0.22 * dzr))
    for k in range(1, 4):
        t = k / 4.0
        mt = 1 - t
        p = S * (mt ** 3) + C1 * (3 * mt * mt * t) + C2 * (3 * mt * t * t) + R * (t ** 3)
        pts.append((p.x, p.y))
    pts.append((R.x, R.y))  # col 16
    # cols 17..22: rail -> top centre (Bezier)
    T = Vector((0.0, zt))
    dz2 = zt - zr
    D1 = Vector((R.x * 0.72, zr + 0.62 * dz2))
    D2 = Vector((0.0, zt - 0.18 * dz2))
    for k in range(1, 6):
        t = k / 6.0
        mt = 1 - t
        p = R * (mt ** 3) + D1 * (3 * mt * mt * t) + D2 * (3 * mt * t * t) + T * (t ** 3)
        pts.append((p.x, p.y))
    pts.append((0.0, zt))  # col 22
    return pts


def zw_safe(az):
    return az


def top_z_at(y, x):
    """Interpolate top surface height at station y, lateral x (>=0)."""
    pts = half_profile(y)
    xs = [p[0] for p in pts[16:23]]
    zs = [p[1] for p in pts[16:23]]
    if x <= xs[0]:
        return curve_eval(list(zip(xs, zs)), x)
    return curve_eval(list(zip(xs, zs)), min(x, xs[-1]))


# --------------------------------------------------------------------------- materials

def srgb(c):
    def f(u):
        u = u / 255.0 if u > 1.0 else u
        return u / 12.92 if u <= 0.04045 else ((u + 0.055) / 1.055) ** 2.4
    return (f(c[0]), f(c[1]), f(c[2]), 1.0)


MATS = {}


def make_mat(name, base=(0.5, 0.5, 0.5), base_is_srgb=False, metallic=0.0, rough=0.5, alpha=1.0,
             emission=None, emission_strength=0.0, clearcoat=0.0, cc_rough=0.03,
             tex=None, normal_tex=None, rough_tex=None, normal_strength=1.0,
             blend=False, double_sided=False, ior=1.5, transmission=0.0, tex_alpha=False):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    nt = m.node_tree
    nt.nodes.clear()
    out = nt.nodes.new("ShaderNodeOutputMaterial")
    out.location = (500, 0)
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.location = (120, 0)
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    col = srgb(base) if base_is_srgb else (base[0], base[1], base[2], 1.0)
    bsdf.inputs["Base Color"].default_value = col
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["Roughness"].default_value = rough
    bsdf.inputs["Alpha"].default_value = alpha
    bsdf.inputs["IOR"].default_value = ior
    try:
        bsdf.inputs["Coat Weight"].default_value = clearcoat
        bsdf.inputs["Coat Roughness"].default_value = cc_rough
    except Exception:
        pass
    if transmission > 0.0:
        try:
            bsdf.inputs["Transmission Weight"].default_value = transmission
        except Exception:
            pass
    if emission is not None:
        bsdf.inputs["Emission Color"].default_value = (*emission[:3], 1.0)
        bsdf.inputs["Emission Strength"].default_value = emission_strength

    def add_tex(path, non_color, x, y, label):
        img = bpy.data.images.load(path)
        if non_color:
            img.colorspace_settings.name = "Non-Color"
        node = nt.nodes.new("ShaderNodeTexImage")
        node.image = img
        node.location = (x, y)
        node.label = label
        return node

    if tex:
        t = add_tex(os.path.join(TEX, tex), False, -420, 220, "albedo")
        nt.links.new(t.outputs["Color"], bsdf.inputs["Base Color"])
        if tex_alpha:
            nt.links.new(t.outputs["Alpha"], bsdf.inputs["Alpha"])
    if rough_tex:
        t = add_tex(os.path.join(TEX, rough_tex), True, -420, -40, "roughness")
        nt.links.new(t.outputs["Color"], bsdf.inputs["Roughness"])
    if normal_tex:
        t = add_tex(os.path.join(TEX, normal_tex), True, -420, -300, "normal")
        nm = nt.nodes.new("ShaderNodeNormalMap")
        nm.location = (-100, -300)
        nm.inputs["Strength"].default_value = normal_strength
        nt.links.new(t.outputs["Color"], nm.inputs["Color"])
        nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
    if blend or alpha < 1.0:
        m.surface_render_method = "BLENDED"
        try:
            m.use_transparency_overlap = False
        except Exception:
            pass
    if double_sided:
        m.use_backface_culling = False
    m.use_backface_culling = not (double_sided or blend)
    MATS[name] = m
    return m


def build_materials():
    # paints / coatings
    make_mat("Paint_Yellow", base=(0.925, 0.56, 0.008), base_is_srgb=True, metallic=0.12, rough=0.28, clearcoat=1.0, cc_rough=0.022)
    make_mat("Paint_Black", base=(40, 40, 44), base_is_srgb=True, metallic=0.25, rough=0.32, clearcoat=0.7, cc_rough=0.03)
    make_mat("Carbon", base=(0.03, 0.03, 0.03), tex="carbon_albedo.png", normal_tex="carbon_normal.png",
             rough=0.30, metallic=0.15, normal_strength=0.85, clearcoat=0.9, cc_rough=0.035)
    make_mat("Carbon_Matte", base=(0.035, 0.035, 0.038), rough=0.55, metallic=0.2, tex="carbon_albedo.png", normal_tex="carbon_normal.png", normal_strength=0.8)
    # glass & trim
    make_mat("Glass", base=(0.016, 0.022, 0.028), base_is_srgb=True, metallic=0.12, rough=0.035, alpha=0.88, clearcoat=1.0, blend=True, double_sided=True)
    make_mat("Trim_Black", base=(0.010, 0.010, 0.012), rough=0.55)
    make_mat("Grille", base=(0.012, 0.012, 0.014), rough=0.42, metallic=0.4)
    make_mat("Underbody", base=(0.02, 0.02, 0.022), rough=0.8)
    # rubber
    make_mat("TireTread", base=(0.03, 0.03, 0.03), tex="tire_tread_albedo.png", normal_tex="tire_tread_normal.png",
             rough_tex="tire_tread_rough.png", normal_strength=1.2, rough=0.9)
    make_mat("TireSidewall", base=(0.03, 0.03, 0.03), tex="tire_sidewall_albedo.png", normal_tex="tire_sidewall_normal.png", rough=0.82, normal_strength=1.1)
    make_mat("Rubber_Plain", base=(0.022, 0.022, 0.024), rough=0.86)
    # wheels & brakes
    make_mat("Rim_Dark", base=(0.52, 0.52, 0.54), base_is_srgb=True, metallic=1.0, rough=0.27)
    make_mat("Rim_Lip", base=(0.86, 0.86, 0.88), base_is_srgb=True, metallic=1.0, rough=0.12)
    make_mat("Brake_Disc", base=(0.46, 0.46, 0.48), base_is_srgb=True, metallic=1.0, rough=0.40)
    make_mat("Caliper_Red", base=(0.82, 0.055, 0.03), base_is_srgb=True, metallic=0.1, rough=0.28, clearcoat=0.8)
    make_mat("Exhaust_Metal", base=(0.52, 0.47, 0.42), base_is_srgb=True, metallic=1.0, rough=0.34)
    make_mat("Steel_Cage", base=(0.55, 0.56, 0.58), base_is_srgb=True, metallic=1.0, rough=0.38)
    make_mat("Chrome", base=(0.82, 0.82, 0.84), base_is_srgb=True, metallic=1.0, rough=0.10)
    # lights
    make_mat("Headlight_Lens", base=(0.20, 0.235, 0.275), base_is_srgb=True, metallic=0.75, rough=0.06, emission=(0.50, 0.66, 1.0), emission_strength=0.35, clearcoat=1.0)
    make_mat("DRL_LED", base=(0.9, 0.95, 1.0), base_is_srgb=True, rough=0.2, emission=(0.85, 0.93, 1.0), emission_strength=6.0)
    make_mat("Taillight_Red", base=(0.30, 0.012, 0.008), base_is_srgb=True, metallic=0.2, rough=0.10, emission=(1.0, 0.03, 0.015), emission_strength=1.25, clearcoat=1.0)
    make_mat("Lens_Dark", base=(0.02, 0.02, 0.025), rough=0.08, metallic=0.5, clearcoat=1.0)
    # interior
    make_mat("Seat_Fabric", base=(0.035, 0.035, 0.04), rough=0.93)
    make_mat("Seat_Accent", base=(0.72, 0.45, 0.03), base_is_srgb=True, rough=0.9)
    make_mat("Interior_Dark", base=(0.028, 0.028, 0.03), rough=0.82)
    make_mat("Mirror_Glass", base=(0.78, 0.8, 0.82), base_is_srgb=True, metallic=1.0, rough=0.02)
    # decals
    make_mat("Decal_White", base=(0.92, 0.91, 0.87), base_is_srgb=True, rough=0.42, metallic=0.0)
    make_mat("Decal_Black", base=(0.025, 0.025, 0.028), rough=0.45)


# --------------------------------------------------------------------------- mesh helpers
SCENE = None
ALL_DETAILS = []   # joined into Body


def finalize_bm(bm, name, mats, sharp_angle=38.0, box_uv_scale=None, register=True):
    bm.normal_update()
    for f in bm.faces:
        f.smooth = True
        f.normal_update()
    ang = radians(sharp_angle)
    for e in bm.edges:
        if len(e.link_faces) == 2:
            try:
                e.smooth = e.calc_face_angle() < ang
            except Exception:
                e.smooth = True
        else:
            e.smooth = False
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    if not isinstance(mats, (list, tuple)):
        mats = [mats]
    for m in mats:
        if isinstance(m, str):
            m = MATS[m]
        me.materials.append(m)
    ob = bpy.data.objects.new(name, me)
    SCENE.collection.objects.link(ob)
    if box_uv_scale:
        box_uv(me, box_uv_scale)
    if register:
        ALL_DETAILS.append(ob)
    return ob


def box_uv(me, scale):
    uv = me.uv_layers.new(name="UVMap") if len(me.uv_layers) == 0 else me.uv_layers[0]
    for poly in me.polygons:
        n = poly.normal
        ax = max(range(3), key=lambda i: abs(n[i]))
        for li in poly.loop_indices:
            v = me.vertices[me.loops[li].vertex_index].co
            if ax == 0:
                u, w = v.y, v.z
            elif ax == 1:
                u, w = v.x, v.z
            else:
                u, w = v.x, v.y
            uv.data[li].uv = (u / scale, w / scale)


def apply_transform(bm, loc=(0, 0, 0), rot=(0, 0, 0), scale=(1, 1, 1)):
    M = Matrix.Translation(Vector(loc)) @ Euler(rot, "XYZ").to_matrix().to_4x4() @ Matrix.Diagonal((*scale, 1.0))
    bmesh.ops.transform(bm, matrix=M, verts=bm.verts)


def add_box(name, mat, loc, size, rot=(0, 0, 0), bevel=0.012, segs=3, box_uv_scale=0.22, sharp=40.0):
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    if bevel > 0:
        b = min(bevel, min(size) * 0.45)
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=b, segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True)
    apply_transform(bm, loc, rot)
    return finalize_bm(bm, name, mat, sharp_angle=sharp, box_uv_scale=box_uv_scale)


def add_cyl(name, mat, loc, radius, depth, axis="Z", rot=None, verts=28, bevel=0.0, segs=2, box_uv_scale=0.22, scale_xy=None, radius2=None):
    bm = bmesh.new()
    r2 = radius if radius2 is None else radius2
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=radius, radius2=r2, depth=depth)
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True)
    if scale_xy:
        bmesh.ops.scale(bm, vec=(scale_xy[0], scale_xy[1], 1.0), verts=bm.verts)
    if axis == "X":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(radians(90), 3, "Y"), verts=bm.verts)
    elif axis == "Y":
        bmesh.ops.rotate(bm, cent=(0, 0, 0), matrix=Matrix.Rotation(radians(-90), 3, "X"), verts=bm.verts)
    apply_transform(bm, loc, rot or (0, 0, 0))
    return finalize_bm(bm, name, mat, sharp_angle=40, box_uv_scale=box_uv_scale)


def add_ellipsoid(name, mat, loc, radii, rot=(0, 0, 0), segs=28, rings=16, box_uv_scale=0.22):
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=segs, v_segments=rings, radius=1.0)
    bmesh.ops.scale(bm, vec=Vector(radii), verts=bm.verts)
    apply_transform(bm, loc, rot)
    return finalize_bm(bm, name, mat, sharp_angle=85, box_uv_scale=box_uv_scale)


def add_prism(name, mat, pts_xy, z0, z1, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.0, segs=2, box_uv_scale=0.22, sharp=40.0):
    """Extrude a 2D polygon (x, y) between z0 and z1."""
    bm = bmesh.new()
    n = len(pts_xy)
    vb = [bm.verts.new((p[0], p[1], z0)) for p in pts_xy]
    vt = [bm.verts.new((p[0], p[1], z1)) for p in pts_xy]
    bm.faces.new(list(reversed(vb)))
    bm.faces.new(vt)
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((vb[i], vb[j], vt[j], vt[i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True)
    apply_transform(bm, loc, rot)
    return finalize_bm(bm, name, mat, sharp_angle=sharp, box_uv_scale=box_uv_scale)


def add_prism_x(name, mat, pts_yz, x0, x1, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.0, segs=2, box_uv_scale=0.22, sharp=40.0):
    """Extrude a 2D polygon given in (y, z) along X between x0 and x1."""
    bm = bmesh.new()
    n = len(pts_yz)
    va = [bm.verts.new((x0, p[0], p[1])) for p in pts_yz]
    vb = [bm.verts.new((x1, p[0], p[1])) for p in pts_yz]
    bm.faces.new(va)
    bm.faces.new(list(reversed(vb)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((va[j], va[i], vb[i], vb[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True)
    apply_transform(bm, loc, rot)
    return finalize_bm(bm, name, mat, sharp_angle=sharp, box_uv_scale=box_uv_scale)


def add_prism_y(name, mat, pts_xz, y0, y1, loc=(0, 0, 0), rot=(0, 0, 0), bevel=0.0, segs=2, box_uv_scale=0.22, sharp=40.0):
    """Extrude a 2D polygon given in (x, z) along Y between y0 and y1."""
    bm = bmesh.new()
    n = len(pts_xz)
    va = [bm.verts.new((p[0], y0, p[1])) for p in pts_xz]
    vb = [bm.verts.new((p[0], y1, p[1])) for p in pts_xz]
    bm.faces.new(va)
    bm.faces.new(list(reversed(vb)))
    for i in range(n):
        j = (i + 1) % n
        bm.faces.new((va[j], va[i], vb[i], vb[j]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    if bevel > 0:
        bmesh.ops.bevel(bm, geom=list(bm.edges), offset=bevel, segments=segs, profile=0.5, affect="EDGES", clamp_overlap=True)
    apply_transform(bm, loc, rot)
    return finalize_bm(bm, name, mat, sharp_angle=sharp, box_uv_scale=box_uv_scale)


def add_tube(name, mat, p0, p1, radius, verts=12, box_uv_scale=0.22):
    p0, p1 = Vector(p0), Vector(p1)
    d = p1 - p0
    length = d.length
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=verts, radius1=radius, radius2=radius, depth=length)
    rotq = Vector((0, 0, 1)).rotation_difference(d.normalized())
    bmesh.ops.transform(bm, matrix=Matrix.Translation((p0 + p1) * 0.5) @ rotq.to_matrix().to_4x4(), verts=bm.verts)
    return finalize_bm(bm, name, mat, sharp_angle=50, box_uv_scale=box_uv_scale)


def add_ribbon_yz(name, mat, center_pts, thickness, x0, x1, bevel=0.0, box_uv_scale=0.22):
    """Solid ribbon following a 2D (y,z) centreline with given thickness, extruded along X."""
    n = len(center_pts)
    left, right = [], []
    for i, p in enumerate(center_pts):
        p = Vector(p)
        if i == 0:
            t = Vector(center_pts[1]) - p
        elif i == n - 1:
            t = p - Vector(center_pts[i - 1])
        else:
            t = Vector(center_pts[i + 1]) - Vector(center_pts[i - 1])
        t.normalize()
        nrm = Vector((-t.y, t.x))
        left.append(p + nrm * thickness * 0.5)
        right.append(p - nrm * thickness * 0.5)
    pts = [tuple(p) for p in left] + [tuple(p) for p in reversed(right)]
    return add_prism_x(name, mat, pts, x0, x1, bevel=bevel, box_uv_scale=box_uv_scale)


def make_text_mesh(text, size, font_path, extrude=0.003, bevel_depth=0.0, align_x="CENTER", align_y="CENTER", spacing=1.0):
    font = bpy.data.fonts.load(font_path, check_existing=True)
    cu = bpy.data.curves.new("txt_" + text[:8], type="FONT")
    cu.body = text
    cu.font = font
    cu.size = size
    cu.align_x = align_x
    cu.align_y = align_y
    cu.extrude = extrude * 0.5
    cu.space_character = spacing
    cu.resolution_u = 6
    ob = bpy.data.objects.new("txt", cu)
    SCENE.collection.objects.link(ob)
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    bpy.ops.object.convert(target="MESH")
    ob = bpy.context.view_layer.objects.active
    me = ob.data
    # move origin to geometry centre
    xs = [v.co.x for v in me.vertices]
    ys = [v.co.y for v in me.vertices]
    cx, cy = (min(xs) + max(xs)) * 0.5, (min(ys) + max(ys)) * 0.5
    for v in me.vertices:
        v.co.x -= cx
        v.co.y -= cy
    me.update()
    return ob


def add_flat_text(name, text, mat, size, loc, rot, font=FONT_DIN, extrude=0.003, spacing=1.0, register=True):
    ob = make_text_mesh(text, size, font, extrude=extrude, spacing=spacing)
    ob.name = name
    me = ob.data
    me.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    apply_transform(bm, loc, rot)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    if register:
        ALL_DETAILS.append(ob)
    return ob


def map_text_to_side(text, mat, size, cy, cz, side, offset, font=FONT_DIN, spacing=1.0, extrude=0.004):
    ob = make_text_mesh(text, size, font, extrude=extrude, spacing=spacing)
    me = ob.data
    me.materials.append(mat)
    for v in me.vertices:
        vx, vy, vz = v.co
        y = cy + (vx if side > 0 else -vx)
        z = cz + vy
        x = side * (side_x(y, z) + offset + vz)
        v.co = (x, y, z)
    me.update()
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = False
    ALL_DETAILS.append(ob)
    return ob


def add_side_disc(name, mat, cy, cz, radius, side, offset, segs=40):
    bm = bmesh.new()
    cz_v = bm.verts.new((side * (side_x(cy, cz) + offset), cy, cz))
    ring = []
    for i in range(segs):
        a = 2 * pi * i / segs
        y = cy + radius * cos(a)
        z = cz + radius * sin(a)
        ring.append(bm.verts.new((side * (side_x(y, z) + offset), y, z)))
    for i in range(segs):
        a, b = ring[i], ring[(i + 1) % segs]
        f = bm.faces.new((cz_v, a, b) if side > 0 else (cz_v, b, a))
        f.material_index = 0
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return finalize_bm(bm, name, mat, sharp_angle=80, box_uv_scale=None)


# --------------------------------------------------------------------------- body shell

def build_body_shell():
    body_ys = [Y_REAR + 0.022 + (Y_FRONT - Y_REAR - 0.044) * i / 101 for i in range(102)]
    ys = [Y_REAR, Y_REAR + 0.008] + body_ys + [Y_FRONT - 0.008, Y_FRONT]
    n_st = len(ys)
    grid = [half_profile(y) for y in ys]
    ring_n = 44
    verts = []
    for pts in grid:
        ring = [(p[0], 0.0) for p in pts]  # placeholder
        row = [(p[0], ys[0], p[1]) for p in pts]
        # real ring built below
    verts = []
    for si, y in enumerate(ys):
        pts = grid[si]
        ring = [(pts[j][0], y, pts[j][1]) for j in range(0, 23)] + [(-pts[j][0], y, pts[j][1]) for j in range(21, 0, -1)]
        verts.extend(ring)
    faces = []
    face_info = []  # (y_mid, col)
    for si in range(n_st - 1):
        ymid = (ys[si] + ys[si + 1]) * 0.5
        for k in range(ring_n):
            k2 = (k + 1) % ring_n
            a = si * ring_n + k
            b = si * ring_n + k2
            c = (si + 1) * ring_n + k2
            d = (si + 1) * ring_n + k
            faces.append((a, b, c, d))
            # column index (0..21) in half-profile terms
            if k < 22:
                col = k
            else:
                col = ring_n - 1 - k  # mirror mapping: k=22 -> 21 ... k=43 -> 0
            face_info.append((ymid, col))

    # end caps (fans)
    def add_cap(si, ym):
        pts = grid[si]
        ring_pts = [(pts[j][0], ym, pts[j][1]) for j in range(0, 23)] + [(-pts[j][0], ym, pts[j][1]) for j in range(21, 0, -1)]
        # centroid
        cz = (Z_FLOOR + zt_of(ym)) * 0.5
        cidx = len(verts)
        verts.append((0.0, ym, cz))
        base = si * ring_n
        for k in range(ring_n):
            k2 = (k + 1) % ring_n
            faces.append((cidx, base + k, base + k2))
            face_info.append((ym + (0.03 if ym > 0 else -0.03), 25))  # paint cap

    # caps reuse ring verts of first/last stations
    for si, ym in ((0, Y_REAR), (n_st - 1, Y_FRONT)):
        cz = (Z_FLOOR + zt_of(ym)) * 0.5
        cidx = len(verts)
        verts.append((0.0, ym, cz))
        base = si * ring_n
        for k in range(ring_n):
            k2 = (k + 1) % ring_n
            faces.append((cidx, base + k, base + k2))
            face_info.append((ym, 25))

    me = bpy.data.meshes.new("BodyShell")
    me.from_pydata(verts, [], faces)
    me.update()

    mats = [MATS["Paint_Yellow"], MATS["Paint_Black"], MATS["Carbon"], MATS["Glass"], MATS["Trim_Black"], MATS["Underbody"]]
    for m in mats:
        me.materials.append(m)
    YEL, BLK, CAR, GLA, TRM, UND = range(6)

    def mat_for(y, c):
        if c <= 1:
            return UND
        b, az, xw = arch_blend(y)
        if c in (2, 3, 4) and b > 0.25:
            return TRM
        if c == 25:
            return YEL
        # windshield
        if 0.15 <= y <= 0.88:
            if c >= 17:
                return GLA
            if c == 16:
                return TRM  # frit edge / A pillar inner
        # rear window
        if -1.22 <= y <= -0.56:
            if c >= 17:
                return GLA
            if c == 16:
                return TRM
        # carbon roof
        if -0.56 < y < 0.15 and c >= 16:
            return CAR
        return YEL

    for pi, (ym, c) in enumerate(face_info):
        me.polygons[pi].material_index = mat_for(ym, c)
        me.polygons[pi].use_smooth = True

    # UVs: u along profile, v along length (physical-ish 4 tiles / m)
    uv = me.uv_layers.new(name="UVMap")
    for poly in me.polygons:
        for li in poly.loop_indices:
            vi = me.loops[li].vertex_index
            co = me.vertices[vi].co
            if vi < n_st * ring_n:
                si = vi // ring_n
                k = vi % ring_n
                uv.data[li].uv = (0.15 * k, 4.0 * ys[si])
            else:
                uv.data[li].uv = (4.0 * co.x, 4.0 * co.y)

    ob = bpy.data.objects.new("BodyShell", me)
    SCENE.collection.objects.link(ob)
    # clean up normals & add subsurf
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    bpy.context.view_layer.objects.active = ob
    for o in bpy.context.selected_objects:
        o.select_set(False)
    ob.select_set(True)
    mod = ob.modifiers.new("Subdivision", "SUBSURF")
    mod.levels = 1
    mod.render_levels = 1
    bpy.ops.object.modifier_apply(modifier=mod.name)
    # shade smooth, keep material boundaries smooth (no sharp edges on the shell)
    for p in ob.data.polygons:
        p.use_smooth = True
    return ob


# --------------------------------------------------------------------------- details

def add_side_window_patch(name, mat, fb, ft, rb, rt, c0, c1, side, offset, nu=8, nv=26):
    """Clean-edged glass overlay patch on the greenhouse surface.

    (fb, ft): front edge y at c0 (beltline) / c1 (roof rail); (rb, rt): rear edge.
    """
    bm = bmesh.new()
    rows = []
    for iv in range(nv + 1):
        v = iv / nv
        row = []
        for iu in range(nu + 1):
            u = iu / nu
            cf = c0 + (c1 - c0) * u
            y = (fb + (ft - fb) * u) * (1 - v) + (rb + (rt - rb) * u) * v
            pts = half_profile(y)
            k = min(int(cf), 21)
            t = cf - k
            x = pts[k][0] * (1 - t) + pts[k + 1][0] * t
            z = pts[k][1] * (1 - t) + pts[k + 1][1] * t
            k0 = max(min(int(round(cf)) - 1, 21), 0)
            k1 = min(k0 + 2, 22)
            dx = pts[k1][0] - pts[k0][0]
            dz = pts[k1][1] - pts[k0][1]
            l = math.hypot(dx, dz) or 1.0
            nx, nz = dz / l, -dx / l
            row.append(bm.verts.new((side * (x + nx * offset), y, z + nz * offset)))
        rows.append(row)
    for iv in range(nv):
        for iu in range(nu):
            a = rows[iv][iu]
            b = rows[iv][iu + 1]
            c = rows[iv + 1][iu + 1]
            d = rows[iv + 1][iu]
            bm.faces.new((a, b, c, d))
    bm.normal_update()
    # orient the patch outward (away from the body)
    mid = rows[nv // 2][nu // 2]
    f = mid.link_faces[0] if mid.link_faces else None
    if f is not None:
        if side > 0 and f.normal.x < 0.0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        elif side < 0 and f.normal.x > 0.0:
            bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
        else:
            # fall back to vertical test (roof-adjacent cells)
            pass
    for f in bm.faces:
        f.smooth = True
    bm.normal_update()
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(MATS[mat] if isinstance(mat, str) else mat)
    ob = bpy.data.objects.new(name, me)
    SCENE.collection.objects.link(ob)
    ALL_DETAILS.append(ob)
    return ob


def build_side_windows():
    for side in (-1, 1):
        # black window surround
        add_side_window_patch("WindowSurround", "Trim_Black", 0.815, 0.235, -0.795, -0.545, 11.86, 16.07, side, 0.0045)
        # dark tinted glass
        add_side_window_patch("SideGlass", "Glass", 0.785, 0.205, -0.765, -0.575, 12.02, 15.94, side, 0.0085)


def build_front_details():
    # front splitter (carbon, beveled plan shape)
    plan = [(-0.86, 1.90), (0.86, 1.90), (0.965, 2.06), (0.945, 2.25), (0.74, 2.36), (0.38, 2.405), (0.0, 2.415),
            (-0.38, 2.405), (-0.74, 2.36), (-0.945, 2.25), (-0.965, 2.06)]
    add_prism("Splitter", "Carbon", plan, 0.080, 0.110, bevel=0.012, segs=2)
    for s in (-1, 1):
        add_box("SplitterFence", "Carbon", (s * 0.915, 2.16, 0.145), (0.022, 0.36, 0.075), bevel=0.008)
    # wide front intake mouth, slightly proud of the nose cap
    mouth = [(-0.50, 0.235), (0.50, 0.235), (0.585, 0.315), (0.56, 0.42), (0.36, 0.455), (-0.36, 0.455), (-0.56, 0.42), (-0.585, 0.315)]
    add_prism_y("FrontIntake", "Grille", mouth, 2.262, 2.320, bevel=0.022, segs=3)
    add_box("IntakeBlade", "Carbon_Matte", (0.0, 2.322, 0.345), (1.02, 0.03, 0.022), bevel=0.008, segs=2)
    add_box("IntakeBladeLip", "Carbon_Matte", (0.0, 2.326, 0.225), (1.00, 0.028, 0.020), bevel=0.008, segs=2)
    for s in (-1, 1):
        # brake cooling ducts on the bumper corners
        add_ellipsoid("BrakeDuct", "Grille", (s * 0.625, 2.185, 0.335), (0.078, 0.060, 0.105), rot=(0, 0, s * radians(-24)), segs=24, rings=12)
        # canards (dive planes) on the bumper corners
        add_box("Canard1", "Carbon", (s * 0.865, 2.085, 0.435), (0.21, 0.145, 0.015), rot=(radians(-7), s * radians(-13), s * radians(-21)), bevel=0.007)
        add_box("Canard2", "Carbon", (s * 0.815, 2.155, 0.350), (0.17, 0.125, 0.014), rot=(radians(-5), s * radians(-14), s * radians(-24)), bevel=0.007)
        # headlight cluster on the fender top/front corner
        hx = 0.655
        zs = top_z_at(2.02, hx)
        rot = (radians(-22), s * radians(-7), s * radians(-18))
        add_ellipsoid("HeadlightBase", "Lens_Dark", (s * hx, 2.03, zs + 0.010), (0.232, 0.135, 0.042), rot=rot, segs=32, rings=14)
        add_ellipsoid("HeadlightLens", "Headlight_Lens", (s * (hx - 0.008), 2.046, zs + 0.022), (0.205, 0.100, 0.030), rot=rot, segs=32, rings=16)
        # two compact projector modules under the smoked lens + a slim DRL blade
        for dx, rr in ((-0.050, 0.032), (0.070, 0.027)):
            add_ellipsoid("HeadlightProjector", "Lens_Dark", (s * (hx + dx), 2.086, zs + 0.038), (rr, rr * 0.72, 0.010), rot=rot, segs=20, rings=10)
        add_box("HeadlightDRL", "DRL_LED", (s * (hx + 0.015), 2.168, zs - 0.030), (0.33, 0.018, 0.013), rot=(radians(-16), s * radians(-5), s * radians(-29)), bevel=0.005, segs=2)
    add_torus("TowHook", "Caliper_Red", (-0.36, 2.325, 0.275), 0.032, 0.010, rot=(radians(90), 0, 0))


def add_torus(name, mat, loc, major, minor, rot=(0, 0, 0), major_seg=24, minor_seg=10, box_uv_scale=0.22, register=True):
    bm = bmesh.new()
    rings = []
    for i in range(major_seg):
        a = 2 * pi * i / major_seg
        ring = []
        for j in range(minor_seg):
            b = 2 * pi * j / minor_seg
            r = major + minor * cos(b)
            ring.append(bm.verts.new((r * cos(a), r * sin(a), minor * sin(b))))
        rings.append(ring)
    for i in range(major_seg):
        for j in range(minor_seg):
            v1 = rings[i][j]
            v2 = rings[(i + 1) % major_seg][j]
            v3 = rings[(i + 1) % major_seg][(j + 1) % minor_seg]
            v4 = rings[i][(j + 1) % minor_seg]
            bm.faces.new((v1, v2, v3, v4))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    apply_transform(bm, loc, rot)
    return finalize_bm(bm, name, mat, sharp_angle=85, box_uv_scale=box_uv_scale, register=register)


def build_rear_details():
    wing_z = 1.245
    chord = [(-1.83, wing_z - 0.034), (-1.855, wing_z - 0.024), (-1.895, wing_z - 0.010), (-1.945, wing_z + 0.004),
             (-1.995, wing_z + 0.016), (-2.055, wing_z + 0.026), (-2.115, wing_z + 0.031), (-2.17, wing_z + 0.033),
             (-2.115, wing_z + 0.012), (-2.045, wing_z - 0.006), (-1.965, wing_z - 0.022), (-1.895, wing_z - 0.034)]
    add_prism_x("WingMain", "Carbon", chord, -0.895, 0.895, bevel=0.004, segs=2)
    add_box("WingGurney", "Carbon", (0.0, -2.171, wing_z + 0.044), (1.79, 0.010, 0.030), rot=(radians(-12), 0, 0), bevel=0.003, segs=2)
    ep = [(-2.205, 1.04), (-2.205, 1.405), (-1.955, 1.435), (-1.845, 1.355), (-1.825, 1.17), (-1.93, 1.035)]
    for s in (-1, 1):
        add_prism_x("WingEndplate", "Carbon", ep, s * 0.90 - 0.010, s * 0.90 + 0.010, bevel=0.006, segs=2)
        add_prism_x("WingEndplateAccent", "Paint_Yellow", [(-2.06, 1.10), (-2.06, 1.165), (-1.85, 1.20), (-1.835, 1.155)], s * 0.90 - 0.012, s * 0.90 + 0.012, bevel=0.002, segs=1)
        path = [(-1.58, 0.905), (-1.64, 1.00), (-1.74, 1.10), (-1.86, 1.19), (-1.935, 1.258), (-1.945, 1.29), (-1.895, 1.295)]
        add_ribbon_yz("WingPylon", "Carbon", path, 0.058, s * 0.30 - 0.012, s * 0.30 + 0.012, bevel=0.006)
    # engine cover louvres
    for i in range(6):
        y = -1.12 - i * 0.062
        z = top_z_at(y, 0.30) + 0.008
        add_box("Louvre", "Trim_Black", (0.0, y, z), (0.58, 0.028, 0.016), rot=(radians(-11), 0, 0), bevel=0.006, segs=2)
    # shark fin on the engine cover
    add_prism_x("SharkFin", "Carbon", [(-1.07, 0.985), (-1.24, 0.985), (-1.31, 1.075), (-1.23, 1.07)], -0.012, 0.012, bevel=0.004, segs=2)
    # rear light bar
    add_box("TailHousing", "Lens_Dark", (0.0, -2.275, 0.665), (1.58, 0.07, 0.074), bevel=0.026, segs=3)
    add_box("TailLightBar", "Taillight_Red", (0.0, -2.305, 0.667), (1.46, 0.036, 0.032), bevel=0.014, segs=3)
    for s in (-1, 1):
        add_box("TailCornerHousing", "Lens_Dark", (s * 0.71, -2.255, 0.615), (0.070, 0.065, 0.21), rot=(radians(6), 0, s * radians(-14)), bevel=0.024, segs=3)
        add_box("TailVertical", "Taillight_Red", (s * 0.715, -2.276, 0.612), (0.030, 0.045, 0.155), rot=(radians(6), 0, s * radians(-14)), bevel=0.012, segs=3)
    # rear mesh panel (trapezoid)
    mesh = [(-0.50, 0.345), (0.50, 0.345), (0.585, 0.41), (0.50, 0.485), (-0.50, 0.485), (-0.585, 0.41)]
    add_prism_y("RearMesh", "Grille", mesh, -2.325, -2.262, bevel=0.022, segs=3)
    add_box("RearMeshBar", "Carbon_Matte", (0.0, -2.329, 0.415), (1.04, 0.022, 0.018), bevel=0.006, segs=2)
    # diffuser
    add_box("DiffuserRamp", "Carbon_Matte", (0.0, -2.08, 0.145), (1.54, 0.46, 0.026), rot=(radians(-10), 0, 0), bevel=0.008)
    for x in (-0.64, -0.40, -0.15, 0.15, 0.40, 0.64):
        add_prism_x("DiffuserFin", "Carbon_Matte", [(-1.88, 0.105), (-2.31, 0.215), (-2.31, 0.27), (-1.90, 0.14)], x - 0.012, x + 0.012, bevel=0.004, segs=2)
    # exhaust tips
    for s in (-1, 1):
        add_cyl("ExhaustTip", "Exhaust_Metal", (s * 0.15, -2.30, 0.305), 0.050, 0.16, axis="Y", verts=28, bevel=0.006)
        add_cyl("ExhaustInner", "Trim_Black", (s * 0.15, -2.382, 0.305), 0.041, 0.014, axis="Y", verts=24)
    add_torus("RearTowHook", "Caliper_Red", (0.44, -2.33, 0.30), 0.030, 0.010, rot=(radians(90), 0, 0))
    add_box("RainLight", "Taillight_Red", (0.0, -2.325, 0.56), (0.045, 0.028, 0.05), bevel=0.012, segs=3)


def build_side_details():
    for s in (-1, 1):
        # side skirt blade + end fence
        add_box("SideSkirt", "Carbon", (s * 0.95, 0.05, 0.117), (0.055, 1.78, 0.036), bevel=0.014, segs=3)
        add_box("SideSkirtFinF", "Carbon", (s * 0.962, 0.94, 0.15), (0.020, 0.20, 0.080), rot=(0, s * radians(-14), 0), bevel=0.007)
        # wing mirrors: body colour pod, carbon base, mirror glass
        add_box("MirrorStalk", "Carbon", (s * 0.955, 0.625, 0.878), (0.085, 0.030, 0.024), rot=(0, s * radians(-24), 0), bevel=0.008, segs=2)
        add_ellipsoid("MirrorPod", "Carbon", (s * 1.005, 0.598, 0.922), (0.092, 0.048, 0.040), rot=(0, s * radians(-8), s * radians(-6)), segs=28, rings=14)
        add_box("MirrorGlass", "Mirror_Glass", (s * 1.005, 0.556, 0.920), (0.086, 0.006, 0.046), rot=(0, 0, s * radians(-6)), bevel=0.002, segs=1)
        # door roundel: black outer ring, white disc, race number
        add_side_disc("RoundelRing", "Decal_Black", 0.0, 0.615, 0.238, s, 0.006)
        add_side_disc("RoundelWhite", "Decal_White", 0.0, 0.615, 0.222, s, 0.008)
        map_text_to_side("07", MATS["Decal_Black"], 0.36, 0.0, 0.595, s, 0.012, font=FONT_DIN_ALT, spacing=0.96, extrude=0.004)
        # wordmark on the front fender
        map_text_to_side("RACER3D", MATS["Decal_Black"], 0.068, 0.80, 0.705, s, 0.006, font=FONT_DIN_ALT, spacing=1.10, extrude=0.003)
        add_box("DoorStripe", "Decal_Black", (s * (side_x(0.12, 0.36) + 0.004), 0.12, 0.35), (0.008, 0.80, 0.030), bevel=0.002, segs=1)
    add_cyl("FuelCap", "Chrome", (side_x(-1.02, 0.80) + 0.006, -1.02, 0.80), 0.050, 0.012, axis="X", verts=28, bevel=0.004)
    add_cyl("FuelCapInner", "Decal_Black", (side_x(-1.02, 0.80) + 0.013, -1.02, 0.80), 0.034, 0.006, axis="X", verts=24)


def build_interior():
    # floor tub & firewalls (block see-through)
    add_box("TubFloor", "Interior_Dark", (0.0, -0.15, 0.31), (1.50, 2.05, 0.04), bevel=0.02)
    add_box("Firewall", "Interior_Dark", (0.0, -0.78, 0.62), (1.45, 0.05, 0.62), bevel=0.02)
    add_box("RearShelf", "Interior_Dark", (0.0, -0.96, 0.83), (1.30, 0.42, 0.06), rot=(radians(8), 0, 0), bevel=0.02)
    # dashboard
    add_box("Dash", "Interior_Dark", (0.0, 0.55, 0.80), (1.42, 0.30, 0.16), rot=(radians(-6), 0, 0), bevel=0.04, segs=3)
    add_box("DashBinnacle", "Interior_Dark", (-0.37, 0.475, 0.875), (0.40, 0.12, 0.10), rot=(radians(-14), 0, 0), bevel=0.035, segs=3)
    add_box("DashScreen", "Lens_Dark", (-0.02, 0.455, 0.845), (0.20, 0.012, 0.085), rot=(radians(-16), 0, radians(-12)), bevel=0.006, segs=2)
    # steering wheel
    add_torus("SteeringRim", "Seat_Fabric", (-0.37, 0.37, 0.795), 0.165, 0.021, rot=(radians(68), 0, 0), major_seg=36, minor_seg=10)
    add_torus("SteeringStitch", "Seat_Accent", (-0.37, 0.368, 0.797), 0.166, 0.022, rot=(radians(68), 0, 0), major_seg=8, minor_seg=10)
    add_cyl("SteeringHub", "Interior_Dark", (-0.37, 0.385, 0.787), 0.052, 0.05, axis="Y", rot=(radians(-22), 0, 0), verts=24, bevel=0.01)
    for ang in (90, 210, 330):
        a = radians(ang)
        # spokes in wheel plane (local XY), tilted like the wheel
        ox, oz = 0.105 * cos(a), 0.105 * sin(a)
        add_box("SteeringSpoke", "Interior_Dark", (-0.37 + ox, 0.372, 0.795 + oz * 0.38), (0.028, 0.018, 0.028), rot=(radians(68), radians(ang), 0), bevel=0.006, segs=2)
    add_cyl("SteeringColumn", "Interior_Dark", (-0.37, 0.47, 0.765), 0.028, 0.18, axis="Y", rot=(radians(-20), 0, 0), verts=16)
    add_box("SteeringMarker", "Seat_Accent", (-0.37, 0.354, 0.958), (0.035, 0.026, 0.024), rot=(radians(68), 0, 0), bevel=0.006, segs=2)
    # seats
    for s in (-1, 1):
        x = s * 0.37
        add_box("SeatCushion", "Seat_Fabric", (x, -0.10, 0.455), (0.44, 0.52, 0.11), rot=(radians(-4), 0, 0), bevel=0.045, segs=3)
        add_box("SeatBack", "Seat_Fabric", (x, -0.42, 0.74), (0.44, 0.115, 0.62), rot=(radians(-17), 0, 0), bevel=0.045, segs=3)
        add_box("SeatHeadrest", "Seat_Fabric", (x, -0.535, 1.055), (0.27, 0.10, 0.17), rot=(radians(-17), 0, 0), bevel=0.04, segs=3)
        add_box("SeatBolsterL", "Seat_Fabric", (x - 0.215, -0.14, 0.50), (0.075, 0.50, 0.15), rot=(radians(-4), 0, 0), bevel=0.03, segs=3)
        add_box("SeatBolsterR", "Seat_Fabric", (x + 0.215, -0.14, 0.50), (0.075, 0.50, 0.15), rot=(radians(-4), 0, 0), bevel=0.03, segs=3)
        add_box("SeatStripeCushion", "Seat_Accent", (x, -0.10, 0.512), (0.085, 0.46, 0.012), rot=(radians(-4), 0, 0), bevel=0.004, segs=1)
        add_box("SeatStripeBack", "Seat_Accent", (x, -0.482, 0.75), (0.085, 0.012, 0.52), rot=(radians(-17), 0, 0), bevel=0.004, segs=1)
        add_box("SeatStripeHead", "Seat_Accent", (x, -0.596, 1.055), (0.085, 0.012, 0.15), rot=(radians(-17), 0, 0), bevel=0.004, segs=1)
    # roll cage
    cage = "Steel_Cage"
    r = 0.021
    for s in (-1, 1):
        add_tube("CageMainV", cage, (s * 0.60, -0.62, 0.42), (s * 0.60, -0.62, 1.05), r)
        add_tube("CageMainDiag", cage, (s * 0.60, -0.62, 1.05), (s * 0.60, -0.20, 1.07), r)
        add_tube("CageRearStay", cage, (s * 0.60, -0.62, 1.05), (s * 0.52, -1.08, 0.90), r)
        add_tube("CageDashBar", cage, (s * 0.60, -0.62, 1.02), (s * 0.64, 0.28, 0.80), r)
        add_tube("CageDoorBar", cage, (s * 0.68, -0.60, 0.56), (s * 0.68, 0.42, 0.60), r)
    add_tube("CageMainTop", cage, (-0.60, -0.62, 1.05), (0.60, -0.62, 1.05), r)
    add_tube("CageMainDiagX", cage, (-0.60, -0.62, 0.50), (0.60, -0.62, 1.0), r * 0.85)
    add_tube("CageDashX", cage, (-0.60, -0.62, 1.02), (0.64, 0.28, 0.80), r)
    add_tube("CageDashX2", cage, (0.60, -0.62, 1.02), (-0.64, 0.28, 0.80), r)


def build_glass_banner_and_extras():
    # windshield sun-strip banner.  Text must read correctly from the front of
    # the car (viewer's right is -X), so local X maps to -X.
    yb = 0.265
    zc = zt_of(yb)
    slope = (zt_of(yb + 0.05) - zt_of(yb - 0.05)) / 0.10
    alpha = math.atan(-slope)
    c, sn = cos(alpha), sin(alpha)
    n = Vector((0.0, sn, c))
    bx = Vector((-1.0, 0.0, 0.0))
    by = Vector((0.0, -c, sn))
    bz = Vector((0.0, sn, c))
    rot = Matrix((bx, by, bz)).transposed().to_euler()
    loc = Vector((0.0, yb, zc)) + n * 0.010
    add_flat_text("WindshieldBanner", "RACER3D", MATS["Decal_White"], 0.112, loc, rot, font=FONT_DIN_ALT, extrude=0.004, spacing=1.14)
    # roof camera pod (GT3 style)
    add_ellipsoid("RoofCamPod", "Carbon", (0.0, 0.10, 1.225), (0.055, 0.075, 0.032), segs=20, rings=10)
    add_box("RoofCamLens", "Lens_Dark", (0.0, 0.165, 1.218), (0.045, 0.018, 0.022), bevel=0.006, segs=2)
    # flat underbody floor
    add_box("FlatFloor", "Underbody", (0.0, 0.22, 0.102), (1.68, 3.02, 0.026), bevel=0.012)
    # carbon bonnet vents: two groups of slats on the hood
    for s in (-1, 1):
        for i in range(4):
            y = 1.30 + i * 0.058
            x = s * 0.265
            z = top_z_at(y, x) + 0.009
            add_box("HoodVent", "Trim_Black", (x, y, z), (0.26, 0.030, 0.016), rot=(radians(-9), s * radians(-3), s * radians(-6)), bevel=0.006, segs=2)


# --------------------------------------------------------------------------- wheels

def smooth_chain(ctrl, n):
    """Catmull-Rom resample a chain of 2D points (x, y) -> n points."""
    out = []
    m = len(ctrl)
    for i in range(n):
        t = i / (n - 1) * (m - 1)
        k = min(int(t), m - 2)
        u = t - k
        p0 = Vector(ctrl[max(k - 1, 0)])
        p1 = Vector(ctrl[k])
        p2 = Vector(ctrl[k + 1])
        p3 = Vector(ctrl[min(k + 2, m - 1)])
        out.append(tuple(0.5 * ((2 * p1) + (-p0 + p2) * u + (2 * p0 - 5 * p1 + 4 * p2 - p3) * u * u + (-p0 + 3 * p1 - 3 * p2 + p3) * u * u * u)))
    return out


def build_wheel(width, R, name):
    """Build wheel mesh centred at origin, axle along X, outer face +X."""
    hw = width * 0.5
    segs = 72
    # ---- tyre (lathe around X, Catmull-Rom smoothed profile) ----
    ctrl = [
        (-hw + 0.008, RIM_R - 0.006),
        (-hw - 0.006, RIM_R + 0.026),
        (-hw - 0.004, RIM_R + 0.055),
        (-hw + 0.004, RIM_R + 0.074),
        (-hw + 0.018, R - 0.022),
        (-hw + 0.046, R - 0.004),
        (-hw * 0.35, R + 0.002),
        (0.0, R + 0.004),
        (hw * 0.35, R + 0.002),
        (hw - 0.046, R - 0.004),
        (hw - 0.018, R - 0.022),
        (hw - 0.004, RIM_R + 0.074),
        (hw + 0.004, RIM_R + 0.055),
        (hw + 0.006, RIM_R + 0.026),
        (hw - 0.008, RIM_R - 0.006),
    ]
    prof = smooth_chain(ctrl, 41)
    bm = bmesh.new()
    uv_layer = bm.loops.layers.uv.new("UVMap")
    rings = []
    tread_x0, tread_x1 = -hw + 0.042, hw - 0.042
    for (x, r) in prof:
        ring = []
        for i in range(segs):
            a = 2 * pi * i / segs
            ring.append(bm.verts.new((x, r * cos(a), r * sin(a))))
        rings.append(ring)
    np_ = len(prof)
    for k in range(np_ - 1):
        xa, ra = prof[k]
        xb, rb = prof[k + 1]
        xm, rm = (xa + xb) * 0.5, (ra + rb) * 0.5
        if tread_x0 < xm < tread_x1 and rm > R - 0.010:
            zone = 0  # tread
        elif xm > 0.0 and rm > RIM_R + 0.010:
            zone = 1  # outer sidewall (textured)
        elif rm > RIM_R + 0.010:
            zone = 2  # inner sidewall
        else:
            zone = 3  # bead
        for i in range(segs):
            i2 = (i + 1) % segs
            f = bm.faces.new((rings[k][i], rings[k][i2], rings[k + 1][i2], rings[k + 1][i]))
            f.smooth = True
            f.material_index = 0 if zone == 0 else (1 if zone == 1 else 2)
            for loop, (kk, ii) in zip(f.loops, ((k, i), (k, i2), (k + 1, i2), (k + 1, i))):
                x, r = prof[kk]
                ang = 2 * pi * ii / segs
                if zone == 0:
                    # +U must read left->right as seen from outside (+X): decreasing theta
                    u = 1.0 - ang / (2 * pi) * 3.0
                    v = (x - tread_x0) / (tread_x1 - tread_x0)
                else:
                    u = 1.0 - ang / (2 * pi)
                    v = (r - RIM_R) / (R - RIM_R)
                loop[uv_layer].uv = (u, v)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    tire = finalize_bm(bm, name + "_tire", [MATS["TireTread"], MATS["TireSidewall"], MATS["Rubber_Plain"]], sharp_angle=80, register=False)
    parts = [tire]

    # ---- rim barrel, back plate, lips ----
    parts.append(add_cyl(name + "_barrel", "Rim_Dark", (0.0, 0, 0), RIM_R - 0.020, width - 0.050, axis="X", verts=64, box_uv_scale=0.3))
    parts.append(add_cyl(name + "_backplate", "Trim_Black", (-hw + 0.028, 0, 0), RIM_R - 0.022, 0.012, axis="X", verts=64))
    lip_prof = [(hw - 0.045, RIM_R - 0.036), (hw - 0.022, RIM_R - 0.028), (hw - 0.008, RIM_R - 0.018), (hw + 0.000, RIM_R - 0.007),
                (hw + 0.002, RIM_R + 0.003), (hw - 0.008, RIM_R + 0.012), (hw - 0.022, RIM_R + 0.015)]
    parts.append(lathe_x(name + "_lip", lip_prof, 72, MATS["Rim_Lip"], box_uv_scale=0.3))
    parts.append(lathe_x(name + "_innerlip", [(-hw + 0.022, RIM_R - 0.016), (-hw + 0.008, RIM_R - 0.004), (-hw + 0.016, RIM_R + 0.008)], 64, MATS["Rim_Lip"], box_uv_scale=0.3))

    # ---- 5 twin spokes, nearly flush with the lip (shallow concave) ----
    x_out = hw - 0.004
    r0, r1 = 0.068, RIM_R - 0.026
    for k in range(5):
        base = 2 * pi * k / 5.0 + radians(18)
        for off in (-9.0, 9.0):
            ang = base + radians(off)
            nseg = 6
            for si in range(nseg):
                tm = (si + 0.5) / nseg
                r_mid = r0 + (r1 - r0) * tm
                x_mid = (x_out - 0.040) + 0.020 * tm - 0.014 * sin(pi * tm)
                length = (r1 - r0) / nseg + 0.008
                half_w = 0.022 - 0.009 * tm
                y = r_mid * cos(ang)
                z = r_mid * sin(ang)
                bm2 = bmesh.new()
                bmesh.ops.create_cube(bm2, size=1.0)
                bmesh.ops.scale(bm2, vec=Vector((0.040, length, half_w * 2.0)), verts=bm2.verts)
                bmesh.ops.bevel(bm2, geom=list(bm2.edges), offset=0.007, segments=2, profile=0.5, affect="EDGES", clamp_overlap=True)
                M = Matrix.Translation((x_mid, y, z)) @ Matrix.Rotation(ang, 4, "X")
                bmesh.ops.transform(bm2, matrix=M, verts=bm2.verts)
                parts.append(finalize_bm(bm2, name + "_spoke", MATS["Rim_Dark"], sharp_angle=42, box_uv_scale=0.2, register=False))

    # ---- hub, centre cap, lug nuts, brake disc ----
    parts.append(add_cyl(name + "_hub", "Rim_Dark", (x_out - 0.042, 0, 0), 0.084, 0.072, axis="X", verts=40, bevel=0.012, segs=3))
    parts.append(add_cyl(name + "_hubring", "Trim_Black", (x_out + 0.000, 0, 0), 0.052, 0.020, axis="X", verts=32, bevel=0.006, segs=2))
    parts.append(add_cyl(name + "_cap", "Paint_Yellow", (x_out + 0.008, 0, 0), 0.033, 0.016, axis="X", verts=28, bevel=0.005, segs=2))
    for k in range(5):
        a = 2 * pi * k / 5.0 + radians(54)
        parts.append(add_cyl(name + "_lug", "Chrome", (x_out - 0.002, 0.067 * cos(a), 0.067 * sin(a)), 0.0095, 0.020, axis="X", verts=6))
    parts.append(add_cyl(name + "_disc", "Brake_Disc", (-0.020, 0, 0), 0.196, 0.026, axis="X", verts=72, bevel=0.004))
    parts.append(add_cyl(name + "_hat", "Rim_Dark", (0.006, 0, 0), 0.090, 0.050, axis="X", verts=40, bevel=0.008))

    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    wheel = bpy.context.view_layer.objects.active
    wheel.name = name
    wheel.data.name = name
    return wheel


def lathe_x(name, prof, segs, mat, box_uv_scale=0.25):
    bm = bmesh.new()
    rings = []
    for (x, r) in prof:
        rings.append([bm.verts.new((x, r * cos(2 * pi * i / segs), r * sin(2 * pi * i / segs))) for i in range(segs)])
    for k in range(len(prof) - 1):
        for i in range(segs):
            i2 = (i + 1) % segs
            bm.faces.new((rings[k][i], rings[k][i2], rings[k + 1][i2], rings[k + 1][i]))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    return finalize_bm(bm, name, mat, sharp_angle=55, box_uv_scale=box_uv_scale, register=False)


def build_caliper(side_x, y_axle, z_axle, side, name):
    """Static brake caliper (red) straddling the disc at the rear-top of the wheel."""
    # built for right side (side=+1 -> outer face +X); mirror X for left
    a0, a1 = radians(148), radians(196)
    n = 10
    r_in, r_out = 0.130, 0.214
    x_in, x_out = -0.068, 0.036  # relative to wheel centre

    def mx(x):
        return side_x + (x if side > 0 else -x)

    bm = bmesh.new()
    rings = []
    for i in range(n + 1):
        a = a0 + (a1 - a0) * i / n
        ca, sa = cos(a), sin(a)
        quad = []
        for (r, x) in ((r_in, x_in), (r_out, x_in), (r_out, x_out), (r_in, x_out)):
            quad.append(bm.verts.new((mx(x), y_axle + r * ca, z_axle + r * sa)))
        rings.append(quad)
    for i in range(n):
        for j in range(4):
            j2 = (j + 1) % 4
            a, b, c, d = rings[i][j], rings[i + 1][j], rings[i + 1][j2], rings[i][j2]
            bm.faces.new((a, b, c, d) if side > 0 else (a, d, c, b))
    bm.faces.new(rings[0][::-1] if side > 0 else rings[0])
    bm.faces.new(rings[-1] if side > 0 else rings[-1][::-1])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.bevel(bm, geom=list(bm.edges), offset=0.010, segments=3, profile=0.5, affect="EDGES", clamp_overlap=True)
    ob = finalize_bm(bm, name, MATS["Caliper_Red"], sharp_angle=40, box_uv_scale=0.2, register=False)
    return ob


def join_objects(objs, name):
    valid = []
    for o in objs:
        try:
            _ = o.name
            valid.append(o)
        except ReferenceError:
            pass
    objs = valid
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.join()
    ob = bpy.context.view_layer.objects.active
    ob.name = name
    ob.data.name = name
    return ob


def mirror_mesh_x(ob, name):
    new = ob.copy()
    new.data = ob.data.copy()
    SCENE.collection.objects.link(new)
    new.name = name
    me = new.data
    for v in me.vertices:
        v.co.x = -v.co.x
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.reverse_faces(bm, faces=bm.faces[:])
    bm.to_mesh(me)
    bm.free()
    # mirrored geometry reverses the reading direction: negate U so tyre
    # lettering and tread still read correctly from the left side
    uv = me.uv_layers[0]
    for d in uv.data:
        d.uv.x = -d.uv.x
    me.update()
    return new


def build_car():
    global SCENE
    SCENE = bpy.context.scene
    build_materials()

    shell = build_body_shell()
    ALL_DETAILS.append(shell)

    build_front_details()
    build_rear_details()
    build_side_details()
    build_side_windows()
    build_interior()
    build_glass_banner_and_extras()

    # ---- wheels ----
    wheel_objs = []
    wr_f = build_wheel(W_TIRE_F, 0.360, "tmp_wf")
    wr_r = build_wheel(W_TIRE_R, 0.365, "tmp_wr")
    wl_f = mirror_mesh_x(wr_f, "tmp_wlf")
    wl_r = mirror_mesh_x(wr_r, "tmp_wlr")
    caliper_objs = []
    for nm, x, y, w, R, src in (("Wheel_FR", X_WHEEL, Y_AXLE_F, W_TIRE_F, 0.360, wr_f),
                                 ("Wheel_FL", -X_WHEEL, Y_AXLE_F, W_TIRE_F, 0.360, wl_f),
                                 ("Wheel_RR", X_WHEEL, Y_AXLE_R, W_TIRE_R, 0.365, wr_r),
                                 ("Wheel_RL", -X_WHEEL, Y_AXLE_R, W_TIRE_R, 0.365, wl_r)):
        src.name = nm
        src.data.name = nm
        src.location = (x, y, R)
        wheel_objs.append(src)
        cal = build_caliper(x, y, R, 1 if x > 0 else -1, "Caliper_" + nm[-2:])
        caliper_objs.append(cal)

    # ---- join static parts ----
    body = join_objects(ALL_DETAILS + caliper_objs, "Body")

    # merge material slots by name (after join duplicates may exist)
    # (Blender join already merges identical material pointers)

    # root empty
    root = bpy.data.objects.new("Racer3D_GT", None)
    SCENE.collection.objects.link(root)
    body.parent = root
    for w in wheel_objs:
        w.parent = root

    # statistics
    for o in [body] + wheel_objs:
        print("[car] %-12s verts=%6d polys=%6d mats=%d" % (o.name, len(o.data.vertices), len(o.data.polygons), len(o.data.materials)))

    # ---- export GLB ----
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in [root, body] + wheel_objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = root
    glb = os.path.join(MODELS, "car.glb")
    bpy.ops.export_scene.gltf(
        filepath=glb, export_format="GLB", use_selection=True, export_apply=True,
        export_yup=True, export_materials="EXPORT", export_image_format="AUTO",
        export_texcoords=True, export_normals=True, export_tangents=True,
        export_cameras=False, export_lights=False, export_animations=False,
        export_extras=False,
    )
    print("[car] exported", glb, "%.1f MB" % (os.path.getsize(glb) / 1e6))

    # save blend (remove temp text fonts mismatch not needed)
    blend = os.path.join(HERE, "car.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    print("[car] saved", blend)


if __name__ == "__main__":
    bpy.ops.wm.read_factory_settings(use_empty=True)
    build_car()
