"""Build the Racer3D tree prototypes and export assets/models/trees.glb.

    Blender -b --python blender/build_trees.py

Seven procedurally authored tree/shrub prototypes share one GLB scene.  Each
prototype has:
  * tapered, subtly bent trunk with root flare + branching limbs (real
    geometry, UV-mapped for tiling bark textures),
  * an inner lumpy canopy core (dense foliage texture),
  * crossed leaf-sprig cards mapped into the 4x4 leaf atlas (alpha-clipped
    in Godot): broadleaf sprigs for oak/maple/birch/bush, needle sprays for
    pine/cypress.
Godot (scripts/trees.gd) instances these as chunked MultiMeshes so the forest
is detailed up close while staying cheap on mobile.
Materials are exported without textures; Godot assigns the generated PBR
textures (tools/gen_tree_textures.py) at load time by material name.
"""
import bpy
import bmesh
import math
import os
import random
import sys
from math import sin, cos, pi, radians, sqrt
from mathutils import Vector, Matrix, noise

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
MODELS = os.path.join(ROOT, "assets", "models")
os.makedirs(MODELS, exist_ok=True)

MAT_NAMES = ["Bark", "BarkBirch", "LeafAtlas", "LeafCore"]


# --------------------------------------------------------------------------- helpers

def make_materials():
    cols = {
        "Bark": (0.26, 0.19, 0.12),
        "BarkBirch": (0.78, 0.76, 0.70),
        "LeafAtlas": (0.20, 0.31, 0.09),
        "LeafCore": (0.09, 0.14, 0.045),
    }
    mats = []
    for nm in MAT_NAMES:
        m = bpy.data.materials.new(nm)
        m.use_nodes = True
        bsdf = m.node_tree.nodes.get("Principled BSDF")
        c = cols[nm]
        bsdf.inputs["Base Color"].default_value = (c[0], c[1], c[2], 1.0)
        bsdf.inputs["Roughness"].default_value = 0.88
        bsdf.inputs["Metallic"].default_value = 0.0
        mats.append(m)
    return mats


def rand_unit(rng):
    while True:
        v = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-1, 1)))
        if 0.05 < v.length <= 1.0:
            return v.normalized()


def perpendicular(v):
    a = Vector((1, 0, 0)) if abs(v.x) < 0.8 else Vector((0, 1, 0))
    p = v.cross(a)
    if p.length < 1e-5:
        p = v.cross(Vector((0, 0, 1)))
    return p.normalized()


def _frame(tangent, prev_right):
    t = tangent.normalized()
    r = prev_right - t * prev_right.dot(t)
    if r.length < 1e-4:
        r = perpendicular(t)
    r.normalize()
    u = t.cross(r).normalized()
    return t, r, u


def add_tube(bm, uv_layer, mat_idx, pts, radii, sides=8, u_around=2.0, v_scale=0.55, cap=True, phase=0.0):
    """Add a tapered tube along pts (Blender Z up). UV: u wraps, v runs along length."""
    if len(pts) < 2:
        return
    # cumulative length for v
    lens = [0.0]
    for i in range(1, len(pts)):
        lens.append(lens[-1] + (pts[i] - pts[i - 1]).length)
    rings = []
    prev_r = perpendicular((pts[1] - pts[0]).normalized())
    for i, p in enumerate(pts):
        if i == 0:
            tan = (pts[1] - pts[0]).normalized()
        elif i == len(pts) - 1:
            tan = (pts[-1] - pts[-2]).normalized()
        else:
            tan = (pts[i + 1] - pts[i - 1]).normalized()
        t, r, u = _frame(tan, prev_r)
        prev_r = r
        rad = radii[i] if isinstance(radii, (list, tuple)) else radii
        ring = []
        for j in range(sides):
            a = 2.0 * pi * j / sides + phase
            # organic radial wobble (deterministic)
            wob = 1.0 + 0.06 * noise.noise(Vector((p.x * 1.7 + j * 0.31, p.y * 1.7, p.z * 0.9 + j * 0.17)))
            q = p + (r * cos(a) + u * sin(a)) * rad * wob
            ring.append(bm.verts.new(q))
        rings.append((ring, lens[i]))
    for i in range(len(rings) - 1):
        ra, va = rings[i]
        rb, vb = rings[i + 1]
        for j in range(sides):
            j2 = (j + 1) % sides
            verts = [ra[j], ra[j2], rb[j2], rb[j]]
            f = bm.faces.new(verts)
            f.material_index = mat_idx
            f.smooth = True
            u0 = j / sides * u_around
            u1 = (j + 1) / sides * u_around
            v0 = va * v_scale
            v1 = vb * v_scale
            uvs = [(u0, v0), (u1, v0), (u1, v1), (u0, v1)]
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv
    if cap:
        # close bottom and top (hidden/under foliage) so shadows are solid
        for idx, flip in ((0, True), (len(rings) - 1, False)):
            ring = rings[idx][0]
            verts = list(reversed(ring)) if flip else list(ring)
            try:
                f = bm.faces.new(verts)
                f.material_index = mat_idx
                f.smooth = True
                for loop in f.loops:
                    loop[uv_layer].uv = (0.5, 0.02)
            except ValueError:
                pass


def add_blob(bm, uv_layer, center, radii, mat_idx, rng, rings=6, segs=10, noise_amp=0.22, u_tiles=3.0, v_tiles=2.0):
    """Lumpy UV-sphere canopy core."""
    cx, cy, cz = center
    rx, ry, rz = radii if isinstance(radii, (list, tuple)) else (radii, radii, radii)
    # vertices: bottom pole, rings, top pole
    rows = []
    bot = bm.verts.new(Vector((cx, cy, cz - rz)))
    for i in range(1, rings):
        lat = -pi * 0.5 + pi * i / rings
        row = []
        for j in range(segs):
            lon = 2.0 * pi * j / segs
            dx, dy, dz = cos(lat) * cos(lon), cos(lat) * sin(lon), sin(lat)
            n = noise.noise(Vector((dx * 1.6 + cx * 0.31, dy * 1.6 + cy * 0.31, dz * 1.6 + cz * 0.23)))
            n2 = noise.noise(Vector((dx * 3.7 + 4.3, dy * 3.7 + cy * 0.17, dz * 3.7 + 1.1)))
            k = 1.0 + noise_amp * n + noise_amp * 0.4 * n2
            row.append(bm.verts.new(Vector((cx + dx * rx * k, cy + dy * ry * k, cz + dz * rz * k))))
        rows.append((row, lat))
    top = bm.verts.new(Vector((cx, cy, cz + rz)))

    def luv(lon_t, lat_t, u_off):
        return (lon_t * u_tiles + u_off, (lat_t / pi + 0.5) * v_tiles)

    # bottom fan
    row0, lat0 = rows[0]
    for j in range(segs):
        j2 = (j + 1) % segs
        f = bm.faces.new([bot, row0[j2], row0[j]])
        f.material_index = mat_idx
        f.smooth = True
        lon0 = 2.0 * pi * j / segs
        lon1 = 2.0 * pi * (j + 1) / segs
        uvs = [luv(lon0 + pi / segs, -pi / 2, cx * 0.13), luv(lon1, lat0, cx * 0.13), luv(lon0, lat0, cx * 0.13)]
        for loop, uv in zip(f.loops, uvs):
            loop[uv_layer].uv = uv
    # side quads
    for i in range(len(rows) - 1):
        row_a, lat_a = rows[i]
        row_b, lat_b = rows[i + 1]
        for j in range(segs):
            j2 = (j + 1) % segs
            f = bm.faces.new([row_a[j], row_a[j2], row_b[j2], row_b[j]])
            f.material_index = mat_idx
            f.smooth = True
            lon0 = 2.0 * pi * j / segs
            lon1 = 2.0 * pi * (j + 1) / segs
            uo = cx * 0.13
            uvs = [luv(lon0, lat_a, uo), luv(lon1, lat_a, uo), luv(lon1, lat_b, uo), luv(lon0, lat_b, uo)]
            for loop, uv in zip(f.loops, uvs):
                loop[uv_layer].uv = uv
    # top fan
    rowl, latl = rows[-1]
    for j in range(segs):
        j2 = (j + 1) % segs
        f = bm.faces.new([rowl[j], rowl[j2], top])
        f.material_index = mat_idx
        f.smooth = True
        lon0 = 2.0 * pi * j / segs
        lon1 = 2.0 * pi * (j + 1) / segs
        uvs = [luv(lon0, latl, cx * 0.13), luv(lon1, latl, cx * 0.13), luv((lon0 + lon1) * 0.5, pi / 2, cx * 0.13)]
        for loop, uv in zip(f.loops, uvs):
            loop[uv_layer].uv = uv


def add_card(bm, uv_layer, mat_idx, center, up, normal, width, height, cell):
    up = up.normalized()
    n = normal - up * normal.dot(up)
    if n.length < 0.05:
        n = perpendicular(up)
    n.normalize()
    right = up.cross(n).normalized()
    bl = center - right * (width * 0.5) - up * (height * 0.5)
    br = center + right * (width * 0.5) - up * (height * 0.5)
    tr = center + right * (width * 0.5) + up * (height * 0.5)
    tl = center - right * (width * 0.5) + up * (height * 0.5)
    col = cell % 4
    row = cell // 4
    pad = 0.008
    u0 = col * 0.25 + pad
    u1 = (col + 1) * 0.25 - pad
    v_top = 1.0 - row * 0.25 - pad
    v_bot = 1.0 - (row + 1) * 0.25 + pad
    verts = [bm.verts.new(bl), bm.verts.new(br), bm.verts.new(tr), bm.verts.new(tl)]
    f = bm.faces.new(verts)
    f.material_index = mat_idx
    f.smooth = True
    uvs = [(u0, v_bot), (u1, v_bot), (u1, v_top), (u0, v_top)]
    for loop, uv in zip(f.loops, uvs):
        loop[uv_layer].uv = uv


def add_card_pair(bm, uv_layer, mat_idx, center, up, width, height, cell, rng, normal_hint=None):
    up = up.normalized()
    # two cards crossed around the up axis
    if normal_hint is None or (normal_hint - up * normal_hint.dot(up)).length < 0.05:
        n1 = perpendicular(up)
        # random roll so the crossed pair has varied azimuth
        ang = rng.uniform(0, 2 * pi)
        q = Matrix.Rotation(ang, 4, up)
        n1 = q @ n1
    else:
        n1 = (normal_hint - up * normal_hint.dot(up)).normalized()
        ang = rng.uniform(-0.5, 0.5)
        n1 = Matrix.Rotation(ang, 4, up) @ n1
    n2 = up.cross(n1).normalized()
    add_card(bm, uv_layer, mat_idx, center, up, n1, width, height, cell)
    add_card(bm, uv_layer, mat_idx, center, up, n2, width, height, cell)


def add_leaf_cluster(bm, uv_layer, rng, center, radius, pairs, size, cells, mat_idx=2,
                     normal_hint=None, up_bias=Vector((0, 0, 0.35)), flatten=1.0):
    """Volumetric leaf-spray cloud around `center`."""
    for k in range(pairs):
        d = rand_unit(rng)
        p = center + Vector((d.x * radius, d.y * radius, d.z * radius * flatten)) * rng.uniform(0.35, 1.0)
        # growth direction mostly up/outward with random spread
        up = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), rng.uniform(-0.4, 1.0))) + up_bias
        if up.length < 0.1:
            up = Vector((0, 0, 1))
        up.normalize()
        w = size * rng.uniform(0.80, 1.25)
        h = size * rng.uniform(0.85, 1.30)
        cell = rng.choice(cells)
        add_card_pair(bm, uv_layer, mat_idx, p, up, w, h, cell, rng, normal_hint=normal_hint)


def make_tree(name, rng, mat_idx_bark, builder):
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new("UVMap")
    builder(bm, uv, rng)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.scene.collection.objects.link(ob)
    return ob


# --------------------------------------------------------------------------- broadleaf builder

def build_broadleaf(bm, uv, rng, height=9.5, base_r=0.42, spread=4.6, branches=7, crown_frac=0.44,
                    mat_bark=0, leaf_cells=(0, 1, 2, 3, 4, 5, 6, 7), cards=6, card_size=1.55,
                    cluster_r=1.25, core_r=0.34, slender=False, lean=0.35):
    # ---------------- trunk (slightly bent, flared base, sunk 0.25 m)
    lean_dir = Vector((rng.uniform(-1, 1), rng.uniform(-1, 1), 0)) * lean
    top = Vector((lean_dir.x, lean_dir.y, height * (crown_frac + 0.14)))
    ctrl = [
        Vector((0, 0, -0.30)),
        Vector((0, 0, 0.0)),
        Vector((lean_dir.x * 0.18, lean_dir.y * 0.18, height * 0.22)),
        Vector((lean_dir.x * 0.55, lean_dir.y * 0.55, height * 0.40)),
        top,
    ]
    # sample smooth polyline through control points
    def bezier(ps, n):
        out = []
        for i in range(n + 1):
            t = i / n
            mt = 1 - t
            p = ps[0] * (mt ** 3) + ps[1] * (3 * mt * mt * t) + ps[2] * (3 * mt * t * t) + ps[3] * (t ** 3)
            out.append(p)
        return out
    trunk_pts = [Vector((0, 0, -0.30)), Vector((0, 0, 0.0))] + bezier([ctrl[1], ctrl[2], ctrl[3], ctrl[4]], 9)[1:]
    N = len(trunk_pts)
    trunk_r = []
    for i, p in enumerate(trunk_pts):
        z = p.z
        if z < 0.0:
            r = base_r * 1.75
        elif z < 0.45:
            r = base_r * (1.55 - 0.55 * (z / 0.45))  # root flare
        else:
            frac = max(0.0, min(1.0, (z - 0.45) / max(top.z - 0.45, 0.1)))
            r = base_r * (1.0 - 0.62 * frac ** 0.85)
        trunk_r.append(max(r, 0.035))
    add_tube(bm, uv, mat_bark, trunk_pts, trunk_r, sides=10, u_around=2.0, v_scale=0.50)
    # a few buttress roots at the base
    for k in range(4):
        a = 2 * pi * k / 4 + rng.uniform(-0.4, 0.4)
        p0 = Vector((cos(a) * base_r * 0.55, sin(a) * base_r * 0.55, 0.30))
        p1 = Vector((cos(a) * base_r * 2.3, sin(a) * base_r * 2.3, -0.05))
        p2 = Vector((cos(a) * base_r * 3.3, sin(a) * base_r * 3.3, -0.25))
        add_tube(bm, uv, mat_bark, [p0, p1, p2], [base_r * 0.48, base_r * 0.32, base_r * 0.10], sides=6, u_around=1.0, v_scale=0.5)

    def trunk_at(z):
        z = max(0.0, min(z, trunk_pts[-1].z - 0.01))
        for i in range(len(trunk_pts) - 1):
            z0, z1 = trunk_pts[i].z, trunk_pts[i + 1].z
            if z0 <= z <= z1 and z1 > z0 + 1e-5:
                t = (z - z0) / (z1 - z0)
                p = trunk_pts[i].lerp(trunk_pts[i + 1], t)
                r = trunk_r[i] * (1 - t) + trunk_r[i + 1] * t
                return p, r
        return trunk_pts[-1], trunk_r[-1]

    tips = []
    # ---------------- primary limbs
    start_frac = crown_frac * 0.72
    for bi in range(branches):
        hf = start_frac + (0.99 - start_frac) * (bi + 0.3) / branches
        start, tr = trunk_at(height * hf)
        az = bi * 2 * pi / branches + rng.uniform(-0.45, 0.45) + 0.4
        elev = rng.uniform(0.30, 0.75)  # radians above horizontal
        L = spread * rng.uniform(0.62, 0.98) * (1.0 - 0.28 * hf)
        direction = Vector((cos(az) * cos(elev), sin(az) * cos(elev), sin(elev) + 0.15))
        n = 6
        pts = [start]
        d = direction.normalized()
        side = perpendicular(Vector((cos(az), sin(az), 0)))
        wig = rng.uniform(-1, 1)
        p = start.copy()
        for i in range(1, n + 1):
            t = i / n
            # limbs sweep outward then lift at the tips (broadleaf habit)
            dd = (d + Vector((0, 0, 0.55 * t * t)) + side * (0.12 * wig * sin(t * 4.0))).normalized()
            p = p + dd * (L / n)
            pts.append(p.copy())
        br = [tr * 0.55 * (1 - i / n) ** 0.9 + 0.035 for i in range(n + 1)]
        add_tube(bm, uv, mat_bark, pts, br, sides=8, u_around=1.5, v_scale=0.55)
        tips.append((pts[-1], rng.uniform(1.05, 1.4) * cluster_r / 1.25))
        # secondary branches
        for sb in range(2):
            t_along = rng.uniform(0.42, 0.80)
            idx = int(round(t_along * n))
            idx = max(1, min(n - 1, idx))
            sp = pts[idx].copy()
            base_dir = (pts[idx + 1] - pts[idx - 1]).normalized()
            side2 = perpendicular(base_dir)
            if rng.random() < 0.5:
                side2 = -side2
            sdir = (base_dir * 0.45 + side2 * 0.75 + Vector((0, 0, 0.55))).normalized()
            sl = L * rng.uniform(0.42, 0.66)
            sn = 4
            spts = [sp]
            spp = sp.copy()
            for i in range(1, sn + 1):
                tt = i / sn
                dd = (sdir + Vector((0, 0, 0.30 * tt)) + side2 * (0.10 * rng.uniform(-1, 1))).normalized()
                spp = spp + dd * (sl / sn)
                spts.append(spp.copy())
            sr0 = br[idx] * 0.62
            srad = [sr0 * (1 - i / sn) ** 0.85 + 0.018 for i in range(sn + 1)]
            add_tube(bm, uv, mat_bark, spts, srad, sides=6, u_around=1.2, v_scale=0.55)
            tips.append((spts[-1], rng.uniform(0.82, 1.12) * cluster_r / 1.25))
            if rng.random() < 0.45:
                # tertiary twig off the secondary
                si = max(1, sn - 1)
                tp = spts[si]
                td = (spts[si] - spts[si - 1]).normalized()
                tside = perpendicular(td)
                tdir = (td * 0.4 + tside * 0.8 + Vector((0, 0, 0.3))).normalized()
                tl = sl * 0.55
                tpts = [tp, tp + tdir * tl * 0.55, tp + (tdir + Vector((0, 0, 0.25))).normalized() * tl]
                add_tube(bm, uv, mat_bark, tpts, [sr0 * 0.30, sr0 * 0.22, 0.012], sides=5, u_around=1.0, v_scale=0.55)
                tips.append((tpts[-1], rng.uniform(0.70, 0.95) * cluster_r / 1.25))
        # leader / top shoots for a rounder crown
        if bi >= branches - 2:
            lead_top = top + Vector((rng.uniform(-0.5, 0.5), rng.uniform(-0.5, 0.5), height * 0.18))
            lpts = [trunk_at(height * 0.90)[0], (trunk_at(height * 0.90)[0] + lead_top) * 0.5 + Vector((0, 0, 0.3)), lead_top]
            add_tube(bm, uv, mat_bark, lpts, [tr * 0.5, tr * 0.28, 0.03], sides=6, u_around=1.2, v_scale=0.55)
            tips.append((lead_top, cluster_r))

    # ---------------- canopy core (opaque, lumpy, dark) inside the crown
    core_centers = [
        (Vector((top.x, top.y, height * 0.70)), (spread * 0.50, spread * 0.50, height * 0.22)),
    ]
    # one smaller core per 2-3 branch tips for volume
    for i in range(0, len(tips), 3):
        c, r = tips[i]
        core_centers.append((Vector((c.x * 0.88 + top.x * 0.12, c.y * 0.88 + top.y * 0.12, c.z - 0.15)),
                             (r * 0.62, r * 0.62, r * 0.52)))
    for c, rad in core_centers:
        add_blob(bm, uv, c, rad, 3, rng, rings=6, segs=9, noise_amp=0.28, u_tiles=2.5, v_tiles=2.0)

    # ---------------- leaf sprigs around every tip (+ fill between)
    for c, r in tips:
        add_leaf_cluster(bm, uv, rng, c, r, cards, card_size * (0.92 + 0.08 * (c.z / height)), leaf_cells,
                         mat_idx=2, normal_hint=Vector((c.x - top.x, c.y - top.y, 0.2)))
    # extra crown fill clusters
    for k in range(max(3, branches // 2)):
        a = rng.uniform(0, 2 * pi)
        rr = spread * rng.uniform(0.25, 0.55)
        c = Vector((top.x + cos(a) * rr, top.y + sin(a) * rr, height * rng.uniform(0.55, 0.88)))
        add_leaf_cluster(bm, uv, rng, c, cluster_r * 0.9, max(2, cards - 1), card_size, leaf_cells, mat_idx=2,
                         normal_hint=Vector((cos(a), sin(a), 0.25)))


# --------------------------------------------------------------------------- oak / maple / birch

def proto_oak_a(bm, uv, rng):
    build_broadleaf(bm, uv, rng, height=10.6, base_r=0.50, spread=5.4, branches=7, crown_frac=0.44,
                    leaf_cells=(0, 1, 2, 3, 4, 5, 6, 7), cards=6, card_size=1.72, cluster_r=1.35, lean=0.5)


def proto_oak_b(bm, uv, rng):
    build_broadleaf(bm, uv, rng, height=8.9, base_r=0.40, spread=4.5, branches=6, crown_frac=0.42,
                    leaf_cells=(1, 2, 3, 4, 5, 6, 7, 0), cards=5, card_size=1.55, cluster_r=1.20, lean=0.4)


def proto_maple(bm, uv, rng):
    build_broadleaf(bm, uv, rng, height=9.8, base_r=0.36, spread=3.9, branches=7, crown_frac=0.50,
                    leaf_cells=(4, 5, 6, 7, 2, 3), cards=5, card_size=1.50, cluster_r=1.15, lean=0.3)


def proto_birch(bm, uv, rng):
    build_broadleaf(bm, uv, rng, height=9.2, base_r=0.21, spread=2.9, branches=7, crown_frac=0.46,
                    mat_bark=1, leaf_cells=(4, 5, 6, 7, 12, 13, 14, 15), cards=4, card_size=1.08,
                    cluster_r=0.92, lean=0.65)


# --------------------------------------------------------------------------- conifers

def build_pine(bm, uv, rng, height=13.0, base_r=0.36, max_r=3.4, whorls=11):
    # straight trunk with gentle bend
    trunk_pts = []
    trunk_r = []
    nseg = 12
    lean = Vector((rng.uniform(-0.25, 0.25), rng.uniform(-0.25, 0.25), 0))
    for i in range(nseg + 1):
        t = i / nseg
        z = -0.30 + t * (height + 0.30)
        p = Vector((lean.x * t * t, lean.y * t * t, z))
        trunk_pts.append(p)
        if z < 0:
            r = base_r * 1.65
        elif z < 0.45:
            r = base_r * (1.48 - 0.46 * (z / 0.45))
        else:
            frac = max(0.0, min(1.0, (z - 0.45) / height))
            r = base_r * max(0.06, 1.0 - 0.94 * frac ** 0.95)
        trunk_r.append(r)
    add_tube(bm, uv, 0, trunk_pts, trunk_r, sides=9, u_around=2.0, v_scale=0.46)
    # buttress roots
    for k in range(4):
        a = 2 * pi * k / 4 + rng.uniform(-0.4, 0.4)
        p0 = Vector((cos(a) * base_r * 0.5, sin(a) * base_r * 0.5, 0.30))
        p1 = Vector((cos(a) * base_r * 2.0, sin(a) * base_r * 2.0, -0.05))
        p2 = Vector((cos(a) * base_r * 2.8, sin(a) * base_r * 2.8, -0.28))
        add_tube(bm, uv, 0, [p0, p1, p2], [base_r * 0.42, base_r * 0.28, base_r * 0.08], sides=6, u_around=1.0, v_scale=0.5)

    cells = (8, 9, 10, 11)
    z0 = 2.1
    for w in range(whorls):
        t = w / (whorls - 1)
        z = z0 + (height - 0.9 - z0) * t
        # branch length tapers toward the top; a couple of longer lower whorls
        L = max_r * (1.0 - t) ** 0.85 * (0.80 + 0.30 * sin(pi * min(1.0, t * 2.5))) + 0.18
        n_br = 8 if t < 0.75 else 6
        az0 = rng.uniform(0, 2 * pi)
        for b in range(n_br):
            az = az0 + 2 * pi * b / n_br + rng.uniform(-0.25, 0.25)
            # lower branches droop slightly, upper branches angle up
            droop = -0.30 * (1 - t) + 0.28 * t + rng.uniform(-0.12, 0.12)
            d = Vector((cos(az) * cos(droop), sin(az) * cos(droop), sin(droop)))
            start = Vector((lean.x * t * t, lean.y * t * t, z + rng.uniform(-0.15, 0.15)))
            n = 5
            pts = [start]
            p = start.copy()
            side = Vector((-sin(az), cos(az), 0))
            wig = rng.uniform(-1, 1)
            for i in range(1, n + 1):
                tt = i / n
                # branches arch slightly upward toward the end
                dd = (d + Vector((0, 0, 0.42 * tt * tt)) + side * (0.14 * wig * tt)).normalized()
                p = p + dd * (L / n)
                pts.append(p.copy())
            sr = max(0.035, base_r * 0.28 * (1 - 0.72 * t))
            rad = [sr * (1 - i / n) ** 0.85 + 0.014 for i in range(n + 1)]
            add_tube(bm, uv, 0, pts, rad, sides=6, u_around=1.0, v_scale=0.55)
            # conifer needle sprays along the branch (two crossed pairs per branch)
            for frac_c, hscale, wscale in ((0.55, 0.95, 0.52), (0.88, 0.62, 0.40)):
                idx_f = frac_c * n
                i0 = int(idx_f)
                i1 = min(n, i0 + 1)
                center = pts[i0].lerp(pts[i1], idx_f - i0)
                bdir = (pts[i1] - pts[i0]).normalized()
                # spray extends outward along the branch with its twig base near the branch
                up = (bdir + Vector((0, 0, 0.08 + 0.15 * rng.uniform(-1, 1)))).normalized()
                h = max(0.85, L * hscale * 0.85)
                w = max(0.65, L * wscale * 0.85)
                # shift card so it starts around branch junction/outer half
                center2 = center + up * (h * 0.22)
                cell = rng.choice(cells)
                add_card_pair(bm, uv, 2, center2, up, w, h, cell, rng, normal_hint=perp_normal_for(up, az, rng))
        # a small upward leader spray on the top
        if t > 0.55:
            add_leaf_cluster(bm, uv, rng, Vector((lean.x * t * t, lean.y * t * t, z)), 0.55 * (1 - t * 0.4), 2, 1.25, cells, mat_idx=2)
    # top leader
    top = trunk_pts[-1]
    add_leaf_cluster(bm, uv, rng, Vector((top.x, top.y, top.z - 0.35)), 0.55, 4, 1.10, cells, mat_idx=2)
    # dark inner core: a few small ellipsoids along the upper trunk for opacity
    for k in range(3):
        zc = 2.6 + (height * 0.68) * (k + 0.5) / 3.0
        rr = max_r * (0.38 * (1 - (k + 0.5) / 3.0 * 0.6))
        add_blob(bm, uv, Vector((lean.x * (zc / height) ** 2, lean.y * (zc / height) ** 2, zc)), (rr, rr, 0.55), 3, rng, rings=5, segs=8, noise_amp=0.25)


def perp_normal_for(up, az, rng):
    # radial-ish normal gives a nice crossed pair orientation; add randomness
    v = Vector((cos(az), sin(az), rng.uniform(-0.4, 0.4)))
    return v


def proto_pine(bm, uv, rng):
    build_pine(bm, uv, rng, height=13.2, base_r=0.37, max_r=3.5, whorls=12)


def proto_pine_b(bm, uv, rng):
    build_pine(bm, uv, rng, height=10.4, base_r=0.29, max_r=2.5, whorls=9)


def proto_cypress(bm, uv, rng):
    # tall narrow Mediterranean cypress: dense ribbon of upward sprays around a spindle core
    height = 11.8
    base_r = 0.29
    trunk_pts = []
    trunk_r = []
    nseg = 10
    lean = Vector((rng.uniform(-0.15, 0.15), rng.uniform(-0.15, 0.15), 0))
    for i in range(nseg + 1):
        t = i / nseg
        z = -0.30 + t * (height + 0.30)
        trunk_pts.append(Vector((lean.x * t * t, lean.y * t * t, z)))
        if z < 0:
            r = base_r * 1.6
        elif z < 0.4:
            r = base_r * (1.42 - 0.42 * (z / 0.4))
        else:
            frac = max(0.0, min(1.0, (z - 0.4) / height))
            r = base_r * max(0.05, 1.0 - 0.94 * frac ** 0.9)
        trunk_r.append(r)
    add_tube(bm, uv, 0, trunk_pts, trunk_r, sides=8, u_around=2.0, v_scale=0.5)
    # column core: stacked noisy ellipsoids
    core_pts = [
        (1.6, 1.05, 1.5), (3.4, 1.45, 2.2), (5.6, 1.45, 2.4), (7.8, 1.20, 2.2), (9.7, 0.75, 1.6), (11.0, 0.30, 1.0),
    ]
    for zc, rr, rz in core_pts:
        add_blob(bm, uv, Vector((lean.x * (zc / height) ** 2, lean.y * (zc / height) ** 2, zc)), (rr, rr, rz), 3, rng,
                 rings=6, segs=9, noise_amp=0.22, u_tiles=2.5, v_tiles=2.0)
    cells = (8, 9, 10, 11)
    # dense upward sprays on the outer surface
    n_cards = 150
    for k in range(n_cards):
        t = k / (n_cards - 1)
        z = 1.0 + (height - 0.7) * t
        # spindle radius profile: narrow bottom, widest around 3-6 m, pointed top
        prof = sin(pi * (0.12 + 0.86 * t)) ** 0.75
        rr = 1.75 * prof * rng.uniform(0.75, 1.06)
        a = k * 2.399963 + rng.uniform(-0.25, 0.25)  # golden-angle spiral
        pos = Vector((cos(a) * rr, sin(a) * rr, z))
        # growth direction mostly upward, slightly outward
        up = Vector((cos(a) * 0.45 + rng.uniform(-0.25, 0.25), sin(a) * 0.45 + rng.uniform(-0.25, 0.25),
                     1.0 + rng.uniform(-0.25, 0.25))).normalized()
        w = rng.uniform(1.25, 1.85) * (0.72 + 0.35 * prof)
        h = rng.uniform(1.55, 2.25) * (0.72 + 0.35 * prof)
        cell = rng.choice(cells)
        add_card_pair(bm, uv, 2, pos, up, w, h, cell, rng, normal_hint=Vector((cos(a), sin(a), 0.1)))
    add_leaf_cluster(bm, uv, rng, Vector((lean.x, lean.y, height - 0.55)), 0.45, 5, 1.15, cells, mat_idx=2)


def proto_bush(bm, uv, rng):
    # low multi-stem shrub for track edges / understory
    cells = (12, 13, 14, 15)
    height = 2.3
    stems = 7
    for s in range(stems):
        a = 2 * pi * s / stems + rng.uniform(-0.4, 0.4)
        L = rng.uniform(1.3, 2.2)
        start = Vector((rng.uniform(-0.35, 0.35), rng.uniform(-0.35, 0.35), -0.12))
        d = Vector((cos(a) * 0.55, sin(a) * 0.55, 1.0)).normalized()
        n = 4
        pts = [start]
        p = start.copy()
        for i in range(1, n + 1):
            t = i / n
            dd = (d + Vector((cos(a) * 0.25 * t, sin(a) * 0.25 * t, 0.15 * t))).normalized()
            p = p + dd * (L / n)
            pts.append(p.copy())
        add_tube(bm, uv, 0, pts, [0.055 * (1 - i / n) ** 0.8 + 0.008 for i in range(n + 1)], sides=5, u_around=1.0, v_scale=0.8)
        add_leaf_cluster(bm, uv, rng, pts[-1], 0.52, 4, 0.82, cells, mat_idx=2,
                         normal_hint=Vector((cos(a), sin(a), 0.2)))
        add_leaf_cluster(bm, uv, rng, pts[2], 0.42, 2, 0.72, cells, mat_idx=2,
                         normal_hint=Vector((sin(a), -cos(a), 0.2)))
    add_blob(bm, uv, Vector((0, 0, 0.75)), (0.85, 0.85, 0.70), 3, rng, rings=5, segs=8, noise_amp=0.25)
    add_leaf_cluster(bm, uv, rng, Vector((0, 0, 1.25)), 0.55, 6, 0.85, cells, mat_idx=2)


# --------------------------------------------------------------------------- main

def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    mats = make_materials()
    specs = [
        ("Oak_A", 101, proto_oak_a),
        ("Oak_B", 102, proto_oak_b),
        ("Maple", 103, proto_maple),
        ("Birch", 104, proto_birch),
        ("Pine_A", 105, proto_pine),
        ("Pine_B", 106, proto_pine_b),
        ("Cypress", 107, proto_cypress),
        ("Bush", 108, proto_bush),
    ]
    objs = []
    total_tris = 0
    for name, seed, fn in specs:
        ob = make_tree(name, random.Random(seed), 0, fn)
        for m in mats:
            ob.data.materials.append(m)
        ob.data.update()
        tris = sum(len(p.vertices) - 2 for p in ob.data.polygons)
        total_tris += tris
        print("[trees] %-8s verts=%d polys=%d tris=%d height=%.1f" % (
            name, len(ob.data.vertices), len(ob.data.polygons), tris,
            max(v.co.z for v in ob.data.vertices)))
        objs.append(ob)
    # keep every prototype as its own object; export all to one GLB
    for o in bpy.context.selected_objects:
        o.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    glb = os.path.join(MODELS, "trees.glb")
    bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", use_selection=True, export_apply=True,
                              export_yup=True, export_materials="EXPORT", export_image_format="NONE",
                              export_texcoords=True, export_normals=True, export_tangents=False,
                              export_cameras=False, export_lights=False, export_animations=False,
                              export_extras=False)
    print("[trees] exported", glb, "%.2f MB" % (os.path.getsize(glb) / 1e6), "total_tris=%d" % total_tris)
    blend = os.path.join(HERE, "trees.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend)
    print("[trees] saved", blend)


if __name__ == "__main__":
    main()
