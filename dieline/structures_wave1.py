"""ParcelDie Wave 1 structural expansion: 28 genuinely distinct packaging structures.

Every builder returns the same result dict the geometry engine expects:
    {"faces": [...], "holes": [...], "extra_folds": [...], (optional) "perf": [...],
     "model_parts": [...], (optional) "tilt_x": degrees}

Most shapes are classic box nets (base + walls + flaps) built from flat rectangles.  The
tapered / wrapped shapes (cup sleeve, cone, noodle pail, tote, hex tube, triangular
tube, ...) are built from a real 3D facet model and unfolded into a fan-shaped flat blank
with a small rigid-unfold engine (`_net_faces`), so the folded result closes exactly.
"""
from __future__ import annotations

import math

from . import geometry as g

# --------------------------------------------------------------------------- tiny helpers


def _f(*a, **k):
    return g._f(*a, **k)


def _gap(t):
    return g._layer_gap(t)


def _rect(x0, y0, x1, y1):
    return g.rect(x0, y0, x1, y1)


def _rrect(x0, y0, x1, y1, r, n=5):
    return g.rounded_rect(x0, y0, x1, y1, r, n=n)


def _rounded_outer(x0, x1, y_hinge, y_outer, rc, n=4):
    """Rectangle x0..x1 between y_hinge and y_outer with rounded corners on the outer edge only.

    The corner arcs bulge OUTWARD past the corner (a true rounded corner) for both fold
    directions (y_outer above or below the hinge). The earlier formula swept the arcs the wrong
    way, which scalloped the corners inward (a concave scoop + a spike); wave 3 already carried
    the corrected geometry as its own _r_outer helper.
    """
    rc = max(0.0, min(rc, (x1 - x0) / 2.0 - 1e-6, abs(y_outer - y_hinge) * 0.49))
    s = 1.0 if y_outer > y_hinge else -1.0
    pts = [(x0, y_hinge)]
    if rc < 1e-6:
        pts += [(x0, y_outer), (x1, y_outer), (x1, y_hinge)]
        if g.poly_area(pts) < 0:
            pts = list(reversed(pts))
        return pts
    pts.append((x0, y_outer - s * rc))
    for k in range(1, n + 1):
        th = math.pi - s * (math.pi / 2.0) * k / float(n)
        pts.append((x0 + rc + rc * math.cos(th), (y_outer - s * rc) + rc * math.sin(th)))
    cx, cy = x1 - rc, y_outer - s * rc
    for k in range(0, n + 1):
        th = s * (math.pi / 2.0) * (1.0 - k / float(n))
        pts.append((cx + rc * math.cos(th), cy + rc * math.sin(th)))
    pts.append((x1, y_hinge))
    if g.poly_area(pts) < 0:
        pts = list(reversed(pts))
    return pts


def _stadium(cx, cy, w, h, n=8):
    return g.stadium_loop(cx, cy, w, h, n=n)


def _ellipse(cx, cy, rx, ry, n=20):
    return g.ellipse_loop(cx, cy, rx, ry, n=n)


def _newell(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (nx / l, ny / l, nz / l)


def _ang(n1, n2):
    d = max(-1.0, min(1.0, n1[0] * n2[0] + n1[1] * n2[1] + n1[2] * n2[2]))
    return math.degrees(math.acos(d))


def _orient_out(pts, cx=0.0, cy=0.0):
    """Reverse a 3D polygon so its Newell normal points away from the vertical axis."""
    n = _newell(pts)
    c = [sum(p[k] for p in pts) / len(pts) for k in range(3)]
    if n[0] * (c[0] - cx) + n[1] * (c[1] - cy) < 0:
        return list(reversed(pts))
    return list(pts)


def _key(p):
    return (round(p[0], 4), round(p[1], 4), round(p[2], 4))


def _circ_int(p1, r1, p2, r2):
    x1, y1 = p1
    x2, y2 = p2
    d = math.hypot(x2 - x1, y2 - y1)
    if d < 1e-9:
        return [(x1 + r1, y1), (x1 - r1, y1)]
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h2 = r1 * r1 - a * a
    h = math.sqrt(max(0.0, h2))
    xm = x1 + a * (x2 - x1) / d
    ym = y1 + a * (y2 - y1) / d
    ox = -(y2 - y1) / d * h
    oy = (x2 - x1) / d * h
    return [(xm + ox, ym + oy), (xm - ox, ym - oy)]


def _side2(a, b, p):
    return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])


def _fold_angle(parent_pts, child_pts, shared):
    """Dihedral fold angle (deg) from the 3D faces, independent of winding."""
    A, B = shared
    h = (B[0] - A[0], B[1] - A[1], B[2] - A[2])
    hl2 = sum(v * v for v in h) or 1.0

    def perp(pts):
        c = [sum(p[k] for p in pts) / len(pts) for k in range(3)]
        d = [c[k] - A[k] for k in range(3)]
        t = sum(d[k] * h[k] for k in range(3)) / hl2
        v = [d[k] - h[k] * t for k in range(3)]
        l = math.sqrt(sum(x * x for x in v)) or 1.0
        return [x / l for x in v]

    vp = perp(parent_pts)
    vc = perp(child_pts)
    dot = max(-1.0, min(1.0, sum(a * b for a, b in zip(vp, vc))))
    return 180.0 - math.degrees(math.acos(dot))


def _canon_flat(pts3d):
    """Isometric 2D layout of a planar 3D polygon (local frame, edge 0-1 along +x)."""
    n = len(pts3d)
    D = [[math.dist(pts3d[i], pts3d[j]) for j in range(n)] for i in range(n)]
    fp = [None] * n
    fp[0] = (0.0, 0.0)
    if n > 1:
        fp[1] = (D[0][1], 0.0)
    # place remaining vertices using distances to two already placed vertices; choose the
    # candidate that matches the remaining pairwise distances / consistent side
    placed = {0, 1} if n > 1 else {0}
    for k in range(2, n):
        # use previous two vertices (convex polygon walk)
        a, b = k - 1, k - 2
        cands = _circ_int(fp[a], D[a][k], fp[b], D[b][k])
        if len(cands) == 2:
            # choose the one with correct distance to vertex 0 (or to vertex 1) if informative
            e0 = abs(math.dist(cands[0], fp[0]) - D[0][k])
            e1 = abs(math.dist(cands[1], fp[0]) - D[0][k])
            if abs(e0 - e1) < 1e-6:
                # fall back: keep the polygon convex (same side as vertex k-2 -> k-1 turn)
                c0 = _side2(fp[b], fp[a], cands[0])
                c1 = _side2(fp[b], fp[a], cands[1])
                c = cands[0] if abs(c0) > abs(c1) else cands[1]
            else:
                c = cands[0] if e0 < e1 else cands[1]
        else:
            c = cands[0]
        fp[k] = c
    return [tuple(p) for p in fp]


def _rigid_map(src, A, B, ia, ib, reflect):
    """Map 2D polygon src so src[ia] -> A, src[ib] -> B (optionally mirrored across that edge)."""
    ax, ay = src[ia]
    bx, by = src[ib]
    vx, vy = bx - ax, by - ay
    wx, wy = B[0] - A[0], B[1] - A[1]
    lv = math.hypot(vx, vy) or 1.0
    lw = math.hypot(wx, wy) or 1.0
    # coordinates of each point in the local frame of src edge (u along edge, v perpendicular)
    cos_a = (vx * wx + vy * wy) / (lv * lw)
    sin_a = (vx * wy - vy * wx) / (lv * lw)
    out = []
    for (px, py) in src:
        rx, ry = px - ax, py - ay
        u = (rx * vx + ry * vy) / lv
        v = (-rx * vy + ry * vx) / lv
        if reflect:
            v = -v
        # map u along target edge (scaled to lw/lv ~ 1), v to the left normal
        ux, uy = wx / lw, wy / lw
        nx, ny = -uy, ux
        out.append((A[0] + ux * u * lw / lv + nx * v * lw / lv,
                    A[1] + uy * u * lw / lv + ny * v * lw / lv))
    return out


def _net_faces(specs):
    """Unfold a connected 3D facet model into flat engine faces.

    Each spec: dict(id, label, pts=[3D...] (oriented outward), parent=id|None,
                    shared=(3D pt, 3D pt) shared with the parent, optional small/print/lift/nudge/part).
    """
    by_id = {s["id"]: s for s in specs}
    flat_pts = {}
    flat_polys = {}
    done = set()
    remaining = list(specs)
    while remaining:
        progressed = False
        for s in list(remaining):
            if s.get("parent") is not None and s["parent"] not in done:
                continue
            pts = s["pts"]
            keys = [_key(p) for p in pts]
            canon = _canon_flat(pts)
            if s.get("parent") is None:
                fp = list(canon)
            else:
                pa, pb = s["shared"]
                ka, kb = _key(pa), _key(pb)
                pflat = flat_pts[s["parent"]]
                ppoly = flat_polys[s["parent"]]
                A, B = pflat[ka], pflat[kb]
                ia, ib = keys.index(ka), keys.index(kb)
                pcent = g.poly_centroid([tuple(p) for p in ppoly])
                pside = _side2(A, B, pcent)
                f0 = _rigid_map(canon, A, B, ia, ib, False)
                f1 = _rigid_map(canon, A, B, ia, ib, True)
                c0 = _side2(A, B, g.poly_centroid(f0))
                c1 = _side2(A, B, g.poly_centroid(f1))
                # choose the solution on the opposite side of AB from the parent
                cands = [(c0, f0), (c1, f1)]
                if pside >= 0:
                    pick = min(cands, key=lambda t: t[0])
                else:
                    pick = max(cands, key=lambda t: t[0])
                fp = pick[1]
            flat_pts[s["id"]] = {keys[i]: fp[i] for i in range(len(pts))}
            flat_polys[s["id"]] = [tuple(p) for p in fp]
            done.add(s["id"])
            remaining.remove(s)
            progressed = True
        if not progressed:
            raise ValueError("net has disconnected faces: %s" % [s["id"] for s in remaining])

    faces = []
    for s in specs:
        pts = s["pts"]
        n = _newell(pts)
        if s.get("parent") is None:
            ang = 0.0
            hinge = None
        else:
            ang = s.get("angle")
            if ang is None:
                ang = _fold_angle(by_id[s["parent"]]["pts"], pts, s["shared"])
            pa, pb = s["shared"]
            bl = flat_pts[s["parent"]]
            hinge = (bl[_key(pa)], bl[_key(pb)])
        poly = list(flat_polys[s["id"]])
        if g.poly_area(poly) < 0:
            poly = list(reversed(poly))
        fc = _f(s["id"], s["label"], poly, parent=s.get("parent"), hinge=hinge, angle=ang,
                part=s.get("part", "main"), small=s.get("small", False))
        if s.get("print"):
            fc["print"] = True
        if s.get("lift"):
            fc["lift"] = float(s["lift"])
        if s.get("nudge"):
            fc["nudge"] = tuple(s["nudge"])
        faces.append(fc)
    folded = _fold_raw(faces)
    return faces, folded, by_id, flat_pts


def _fold_raw(faces):
    mfs = []
    for f in faces:
        poly = [(x, -y) for x, y in f["poly"]]
        hinge = None
        if f.get("hinge") and f.get("parent"):
            a = (f["hinge"][0][0], -f["hinge"][0][1])
            b = (f["hinge"][1][0], -f["hinge"][1][1])
            a, b = g._orient_hinge(poly, a, b)
            hinge = {"a": [a[0], a[1]], "b": [b[0], b[1]], "angle": f["angle"]}
        mfs.append({"id": f["id"], "poly": poly, "parent": f.get("parent"), "hinge": hinge})
    return g.fold_transforms(mfs, 1.0)


def _map3to2(pts3d, flat_map, q):
    """Map a 3D point lying on a face's plane to its flat 2D coordinates."""
    p0, p1, p2 = pts3d[0], pts3d[1], pts3d[2]
    v1 = (p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])
    v2 = (p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2])
    w = (q[0] - p0[0], q[1] - p0[1], q[2] - p0[2])
    a11 = sum(x * x for x in v1)
    a12 = sum(x * y for x, y in zip(v1, v2))
    a22 = sum(x * x for x in v2)
    b1 = sum(x * y for x, y in zip(w, v1))
    b2 = sum(x * y for x, y in zip(w, v2))
    det = a11 * a22 - a12 * a12
    if abs(det) < 1e-12:
        a, b = 0.0, 0.0
    else:
        a = (b1 * a22 - b2 * a12) / det
        b = (b2 * a11 - b1 * a12) / det
    k0 = _key(p0)
    k1 = _key(p1)
    k2 = _key(p2)
    f0 = flat_map[k0]
    f1 = flat_map[k1]
    f2 = flat_map[k2]
    return (f0[0] + a * (f1[0] - f0[0]) + b * (f2[0] - f0[0]),
            f0[1] + a * (f1[1] - f0[1]) + b * (f2[1] - f0[1]))


def _tilt_for(faces, folded, ref_pt3d, face_id):
    """Angle (deg) about model x so the rim plane containing ref_pt3d becomes level."""
    k = _key(ref_pt3d)
    # locate the vertex in the face's flat polygon: the face's flat vertices were produced from
    # its pts3d, so check the folded face vertices against the folded position of a helper:
    # simply find the folded vertex whose (y,z) matches the rim by taking the face's max-|z| corner.
    pts = folded[face_id]
    # pick the corner with the largest |z| (the top rim corner furthest from the root edge)
    best = max(pts, key=lambda p: abs(p[2]))
    if abs(best[2]) < 1e-6:
        return 0.0
    return math.degrees(math.atan2(best[1], best[2]))


# --------------------------------------------------------------------------- general polygonal ring


def _ngon_pts(n, R, z, rot=0.0):
    """Regular n-gon vertices (CCW seen from +z) at radius R (circumradius), height z."""
    out = []
    for k in range(n):
        a = rot + 2 * math.pi * k / n
        out.append((R * math.cos(a), R * math.sin(a), z))
    return out


def _rect_pts(L, W, z):
    return [(-L / 2.0, -W / 2.0, z), (L / 2.0, -W / 2.0, z),
            (L / 2.0, W / 2.0, z), (-L / 2.0, W / 2.0, z)]


def _ring_specs(top, bot, prefix, part="main", start_label="WALL", small=False):
    """Lateral faces of a prism / frustum ring between matching top and bottom polygons."""
    n = len(top)
    specs = []
    for i in range(n):
        j = (i + 1) % n
        pts = [top[i], top[j], bot[j], bot[i]]
        sp = {"id": "%swall%d" % (prefix, i), "label": "%s %d" % (start_label, i + 1), "pts": pts,
              "parent": ("%swall%d" % (prefix, i - 1)) if i > 0 else None,
              "shared": (top[i], bot[i]) if i > 0 else None, "small": small, "part": part,
              "top_edge": (top[i], top[j]), "bot_edge": (bot[i], bot[j]),
              "left_edge": (top[i], bot[i]), "right_edge": (top[j], bot[j])}
        specs.append(sp)
    return specs


def _fold_point(faces, fid, pt2):
    """Fold one flat (y-down) point of a face through its hinge chain (model y-up raw coords)."""
    by_id = {f["id"]: f for f in faces}

    def ori(f):
        if not (f.get("hinge") and f.get("parent")):
            return None
        poly = [(x, -y) for x, y in f["poly"]]
        a = (f["hinge"][0][0], -f["hinge"][0][1])
        b = (f["hinge"][1][0], -f["hinge"][1][1])
        return g._orient_hinge(poly, a, b)

    p = (pt2[0], -pt2[1], 0.0)
    cur = by_id[fid]
    guard = 0
    while cur is not None and guard < 64:
        ab = ori(cur)
        if ab is not None:
            a, b = ab
            p = g.rot_about_axis(p, (a[0], a[1], 0.0), (b[0], b[1], 0.0), math.radians(cur["angle"]))
        cur = by_id.get(cur.get("parent"))
        guard += 1
    return p


def _ring_finish(ring_specs, extras, t, tilt=True, glue_fold=False, glue_out=False):
    """Add the closing glue tab to a ring, unfold ring + extras, compute the upright tilt.

    glue_fold=True: fold the glue tab around the closing corner onto the inside of the FIRST wall
    (it is drawn as a flat continuation of the last wall in 3D, so without the fold it stays in
    the last wall's plane and pokes out of the ring by the tab width — 2026-12-27 batch-2 audit:
    noodle-takeout / sushi-boat-tray).
    """
    gap = _gap(t)
    last = ring_specs[-1]
    first = ring_specs[0]
    T0, B0 = last["right_edge"]
    Ti, Tj = last["top_edge"]
    d = (Tj[0] - Ti[0], Tj[1] - Ti[1], Tj[2] - Ti[2])
    dl = math.sqrt(sum(v * v for v in d)) or 1.0
    gwidth = max(5.0, min(12.0, 0.07 * dl + 4.0))
    ex = tuple(v / dl * gwidth for v in d)
    glue_pts = [B0, T0, (T0[0] + ex[0], T0[1] + ex[1], T0[2] + ex[2]), (B0[0] + ex[0], B0[1] + ex[1], B0[2] + ex[2])]
    if glue_fold:
        # 2026-12-27 batch-2 audit: on a tapered ring the last wall's rim direction is NOT the
        # first wall's rim direction, so a tab cut perpendicular to the corner edge would tilt
        # past the first wall's rim (noodle-takeout poked 3.3 mm above the top edge).  Cut the tab
        # strip along the FIRST wall's own top / bottom rim edges instead, so when folded around
        # the closing corner it lies flush inside the first wall.
        ft0, ft1 = first["top_edge"]
        fb0, fb1 = first["bot_edge"]
        _k0 = _key(T0)
        ot = ft1 if _key(ft0) == _k0 else ft0
        ob = fb1 if _key(fb0) == _key(B0) else fb0
        ut = (ot[0] - T0[0], ot[1] - T0[1], ot[2] - T0[2])
        ub = (ob[0] - B0[0], ob[1] - B0[1], ob[2] - B0[2])
        utl = math.sqrt(sum(v * v for v in ut)) or 1.0
        ubl = math.sqrt(sum(v * v for v in ub)) or 1.0
        gt = min(gwidth, 0.8 * utl)
        gb = min(gwidth, 0.8 * ubl)
        glue_pts = [B0, T0,
                    (T0[0] + ut[0] / utl * gt, T0[1] + ut[1] / utl * gt, T0[2] + ut[2] / utl * gt),
                    (B0[0] + ub[0] / ubl * gb, B0[1] + ub[1] / ubl * gb, B0[2] + ub[2] / ubl * gb)]
    nf = _newell(first["pts"])
    if sum(a * b for a, b in zip(_newell(glue_pts), nf)) < 0:
        glue_pts = list(reversed(glue_pts))
    glue_spec = {"id": "glue", "label": "GLUE", "pts": glue_pts, "parent": last["id"],
                 "shared": (T0, B0), "small": True, "lift": gap}
    if glue_fold:
        # dihedral between the last wall and the first wall across the shared closing edge.  The
        # tab is seated one layer gap INSIDE the first wall (glue_out=False) or OUTSIDE it
        # (glue_out=True: a large closing dihedral (noodle-takeout ~89°) with an inward lift
        # makes the hinge edge sit inside the wall and cross it mid-swing, so the glue lap goes
        # on the OUTSIDE of the first wall there; the small 11° corner fold of sushi-boat-tray
        # stays clean on the inside).
        glue_spec["angle"] = _fold_angle(last["pts"], glue_pts, (T0, B0))
        glue_spec["lift"] = gap if glue_out else -gap
    all_specs = list(ring_specs) + [glue_spec] + list(extras)
    faces, folded, by_id, flat_pts = _net_faces(all_specs)
    tilt_deg = 0.0
    if tilt:
        best_pt, best_z = None, -1.0
        for sp in ring_specs:
            fmap = flat_pts[sp["id"]]
            for T in sp["top_edge"]:
                k = _key(T)
                if k not in fmap:
                    continue
                p = _fold_point(faces, sp["id"], fmap[k])
                if abs(p[2]) > best_z and abs(p[1]) > 1e-6:
                    best_z, best_pt = abs(p[2]), p
        if best_pt is not None and best_z > 1e-6:
            tilt_deg = math.degrees(math.atan2(best_pt[1], best_pt[2]))
    return faces, folded, by_id, tilt_deg, flat_pts


# =========================================================================== builders

# ---------------------------------------------------------------- 1. burger clamshell


def _build_burger_clamshell(L, W, H, t):
    Lm, Wm = L + t, W + t
    h = H + t                      # depth of each shell half
    gap = _gap(t)
    yb = -h - Wm                   # lid back edge flat y (top of lid)
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + h), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("back", "BACK WALL", _rect(0, -h, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("left", "SIDE WALL", _rect(-h, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + h, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # lid hinged on the back wall top edge with rounded front corners
    lid = _rounded_outer(0.0, Lm, -h, yb, min(10.0, Lm * 0.09, Wm * 0.12), n=5)
    faces.append(_f("lid", "LID / TOP", lid, parent="back", hinge=((0, -h), (Lm, -h)), angle=90.0, print=True))
    # centred trapezoid front lock tab hanging outside the front wall
    tw = Lm * 0.52
    td = min(h * 0.62, 0.45 * Wm)
    tx0 = (Lm - tw) / 2.0
    tx1 = tx0 + tw
    ch = min(6.0, td * 0.3, tw * 0.12)
    pts = [(tx0, yb), (tx1, yb), (tx1 - ch, yb - td), (tx0 + ch, yb - td)]
    faces.append(_f("lock", "LOCK TAB", pts, parent="lid", hinge=((tx0, yb), (tx1, yb)), angle=90.0,
                    small=False, nudge=(0.0, -gap, 0.0)))
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 2. fries scoop


def _build_fries_scoop(L, W, H, t):
    Lm, Wm = L + t, W + t
    hb = H + t
    hf = max(12.0, min(0.42 * hb, hb - 8.0))
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -hb, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0, print=True))
    # curved scoop front lip (dips in the middle)
    cx = Lm / 2.0
    r = max(4.0, min(Lm * 0.30, hf * 0.55))
    pts = [(0, Wm), (0, Wm + hf * 0.82)]
    # shoulder arc from left shoulder to the dip bottom
    pts.append((max(0.0, cx - r - 4.0), Wm + hf * 0.82))
    n = 10
    for k in range(1, n):
        a = math.pi - (math.pi * 0.62) * k / n
        pts.append((cx + (r + 4.0) * math.cos(a), Wm + hf * 0.82 - (hf * 0.82 - hf * 0.30) * max(0.0, math.sin(a)) * 0.9))
    pts.append((min(Lm, cx + r + 4.0), Wm + hf * 0.82))
    pts.append((Lm, Wm + hf * 0.82))
    pts.append((Lm, Wm))
    faces.append(_f("front", "SCOOP LIP", pts, parent="base", hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("left", "SIDE WALL", [(0, 0), (-hb, 0), (-hf, Wm), (0, Wm)], parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", [(Lm, 0), (Lm + hb, 0), (Lm + hf, Wm), (Lm, Wm)], parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 3. cup sleeve (frustum ring)


def _frustum_ring_build(L, W, H, t, n=12, label="SLEEVE", small=True):
    """Round tapered ring: L top diameter, W bottom diameter, H height (tube, upAxis y)."""
    Hf = H + t
    Rt = (L + t) / 2.0
    Rb = (W + t) / 2.0
    top = _ngon_pts(n, Rt, Hf / 2.0)
    bot = _ngon_pts(n, Rb, -Hf / 2.0)
    specs = _ring_specs(top, bot, "", start_label=label, small=small)
    specs[0]["small"] = False
    specs[0]["label"] = label + " 1"
    faces, folded, by_id, tilt, _flat = _ring_finish(specs, [], t)
    return {"faces": faces, "holes": [], "extra_folds": [], "tilt_x": tilt}


def _build_cup_sleeve(L, W, H, t):
    return _frustum_ring_build(L, W, H, t, n=12, label="SLEEVE")


def _build_cone_box(L, W, H, t):
    # narrow tip cone wrap: 12-gon truncated cone (bottom tiny) with lock tab
    Wc = max(8.0, min(W, L * 0.5))
    return _frustum_ring_build(L, Wc, H, t, n=12, label="WRAP")


# ---------------------------------------------------------------- 4. noodle takeout pail


def _build_noodle_takeout(L, W, H, t):
    Hf = H + t
    k = 0.72
    Lt, Wt = L + t, W + t
    Lb, Wb = Lt * k, Wt * k
    top = _rect_pts(Lt, Wt, Hf / 2.0)
    bot = _rect_pts(Lb, Wb, -Hf / 2.0)
    ring = _ring_specs(top, bot, "", start_label="SIDE", small=False)
    ring[0]["label"] = "FRONT"
    ring[1]["label"] = "SIDE"
    ring[2]["label"] = "BACK"
    ring[3]["label"] = "SIDE"
    ring[0]["print"] = True
    extras = []
    # base flap attached to the front wall's bottom edge, covering the whole bottom
    base_pts = [bot[0], bot[3], bot[2], bot[1]]      # normal pointing down
    extras.append({"id": "base", "label": "BASE", "pts": base_pts, "parent": "wall0",
                   "shared": (bot[0], bot[1]), "small": False})
    # two large top flaps from the front and back walls meeting over the top
    d1 = Wt / 2.0 + 1.5
    d2 = Wt / 2.0 + 3.0
    f1 = [top[0], top[1], (top[1][0], top[1][1] + d1, top[1][2]), (top[0][0], top[0][1] + d1, top[0][2])]
    f2 = [top[3], top[2], (top[2][0], top[2][1] - d2, top[2][2]), (top[3][0], top[3][1] - d2, top[3][2])]
    if _newell(f1)[2] < 0:
        f1 = list(reversed(f1))
    if _newell(f2)[2] < 0:
        f2 = list(reversed(f2))
    extras.append({"id": "top1", "label": "TOP FLAP", "pts": f1, "parent": "wall0",
                   "shared": (top[0], top[1]), "small": False})
    extras.append({"id": "top2", "label": "TOP FLAP", "pts": f2, "parent": "wall2",
                   "shared": (top[3], top[2]), "small": False, "lift": _gap(t) * 2.0})
    # 2026-12-27 batch-2 audit: the glue tab folds around the closing corner onto the OUTSIDE of
    # the FRONT wall (it used to stay in the last wall's plane and poke 11 mm out of the pail)
    faces, folded, by_id, tilt, _flat = _ring_finish(ring, extras, t, glue_fold=True, glue_out=True)
    return {"faces": faces, "holes": [], "extra_folds": [], "tilt_x": tilt}


# ---------------------------------------------------------------- 5. cake slice box


def _build_cake_slice(L, W, H, t):
    Wm, Lm, Hm = W + t, L + t, H + t
    ax, ay = Wm / 2.0, Lm            # apex (flat, y-down)
    faces = []
    base = [(0.0, 0.0), (Wm, 0.0), (ax, ay)]
    faces.append(_f("base", "BASE", base))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Wm, 0), parent="base",
                    hinge=((0, 0), (Wm, 0)), angle=90.0))
    lid = [(0.0, -Hm), (Wm, -Hm), (ax, -Hm - Lm)]
    faces.append(_f("lid", "LID / TOP", lid, parent="back", hinge=((0, -Hm), (Wm, -Hm)), angle=90.0, print=True))
    # slanted side walls (folded straight up)
    for side, a, b, i in (("left", (0.0, 0.0), (ax, ay), 0), ("right", (Wm, 0.0), (ax, ay), 1)):
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = dy / ln, -dx / ln
        if i == 0:
            nx, ny = -nx, -ny
        # check outward: move away from the triangle centroid
        c = (Wm / 3.0, Lm / 3.0)
        if (a[0] + dx / 2 - c[0]) * nx + (a[1] + dy / 2 - c[1]) * ny < 0:
            nx, ny = -nx, -ny
        poly = [a, b, (b[0] + nx * Hm, b[1] + ny * Hm), (a[0] + nx * Hm, a[1] + ny * Hm)]
        faces.append(_f("wall_" + side, "SIDE WALL", poly, parent="base", hinge=(a, b), angle=90.0))
        # glue tab along this slanted wall's top (outer) edge — folds INWARD under the lid to
        # bond it (a +90 fold flared the tab outside the lid as a floating wing). The tab is
        # trimmed at both triangle corners so it never pokes past the adjacent slanted wall.
        gtw = max(4.0, min(14.0, 0.22 * min(Hm, Lm)))
        ux, uy = dx / ln, dy / ln
        c3 = (Wm, 0.0) if i == 0 else (0.0, 0.0)

        def _corner_ang(v1x, v1y, v2x, v2y):
            l1 = math.hypot(v1x, v1y) or 1.0
            l2 = math.hypot(v2x, v2y) or 1.0
            cosv = max(-1.0, min(1.0, (v1x * v2x + v1y * v2y) / (l1 * l2)))
            return max(0.2, min(1.5, math.acos(cosv)))
        ang1 = _corner_ang(dx, dy, c3[0] - a[0], c3[1] - a[1])
        ang2 = _corner_ang(-dx, -dy, c3[0] - b[0], c3[1] - b[1])
        # keep the whole tab inside the wedge at the corner, and stop the two tabs from
        # overlapping each other where the triangle narrows toward the apex
        m1 = gtw / max(0.25, math.tan(ang1)) + 1.5
        m2 = max(gtw / max(0.25, math.tan(ang2)), 2.1 * gtw / max(0.3, math.sin(ang2))) + 1.5
        m1 = min(m1, ln * 0.4)
        m2 = min(m2, ln * 0.55)
        t0, t1 = m1 / ln, 1.0 - m2 / ln
        if t1 - t0 < 0.08:
            t0, t1 = 0.2, 0.7
        q1 = (a[0] + dx * t0 + nx * Hm, a[1] + dy * t0 + ny * Hm)
        q2 = (a[0] + dx * t1 + nx * Hm, a[1] + dy * t1 + ny * Hm)
        q3 = (a[0] + dx * t1 + nx * (Hm + gtw), a[1] + dy * t1 + ny * (Hm + gtw))
        q4 = (a[0] + dx * t0 + nx * (Hm + gtw), a[1] + dy * t0 + ny * (Hm + gtw))
        faces.append(_f("glue_" + side, "GLUE TAB", [q1, q2, q3, q4], parent="wall_" + side,
                        hinge=(q1, q2), angle=90.0, small=True, is_glue=True,
                        nudge=(0.0, 0.0, -_gap(t) * (1.5 if i == 0 else 2.5))))
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 6/7. bottle carriers


def _corner_glue_tabs(prefix, x0, y0, Lm, Wm, hb, hf, sign, t, part="main"):
    """Chamfered corner glue tabs on the side walls' back & front edges.

    Every tab hinges on a side wall's end edge and folds 90° with the same sign as the walls to
    bond just inside the back / front wall (nudged one layer gap inward so nothing z-fights).
    hb = wall height at the back edge (y0), hf = wall height at the front edge (y0 + Wm).
    """
    faces = []
    gap = g._layer_gap(t)
    if Lm < 8.0 or Wm < 8.0 or min(hb, hf) < 3.0:
        return faces

    def tab(fid, parent, pts, hinge, nx, ny):
        faces.append(_f(prefix + fid, "GLUE TAB", pts, parent=parent, part=part, hinge=hinge,
                        angle=sign, small=True, is_glue=True, nudge=(nx, ny, 0.0)))

    tw_b = max(3.0, min(22.0, 0.4 * hb, 0.45 * Lm, 0.45 * Wm))
    ch_b = min(4.0, tw_b * 0.3, hb * 0.35)
    tw_f = max(3.0, min(22.0, 0.4 * hf, 0.45 * Lm, 0.45 * Wm))
    ch_f = min(4.0, tw_f * 0.3, hf * 0.35)
    # left wall: back edge tab (y < y0) and front edge tab (y > y0 + Wm)
    tab("tab_lt", prefix + "left",
        [(x0 - hb, y0), (x0 - hb, y0 - tw_b + ch_b), (x0 - hb + ch_b, y0 - tw_b), (x0 - ch_b, y0 - tw_b), (x0, y0)],
        ((x0 - hb, y0), (x0, y0)), 0.0, -gap)
    tab("tab_lb", prefix + "left",
        [(x0 - hf, y0 + Wm), (x0 - hf, y0 + Wm + tw_f - ch_f), (x0 - hf + ch_f, y0 + Wm + tw_f), (x0 - ch_f, y0 + Wm + tw_f), (x0, y0 + Wm)],
        ((x0 - hf, y0 + Wm), (x0, y0 + Wm)), 0.0, gap)
    # right wall
    tab("tab_rt", prefix + "right",
        [(x0 + Lm + hb, y0), (x0 + Lm + hb, y0 - tw_b + ch_b), (x0 + Lm + hb - ch_b, y0 - tw_b), (x0 + Lm + ch_b, y0 - tw_b), (x0 + Lm, y0)],
        ((x0 + Lm, y0), (x0 + Lm + hb, y0)), 0.0, -gap)
    tab("tab_rb", prefix + "right",
        [(x0 + Lm + hf, y0 + Wm), (x0 + Lm + hf, y0 + Wm + tw_f - ch_f), (x0 + Lm + hf - ch_f, y0 + Wm + tw_f), (x0 + Lm + ch_f, y0 + Wm + tw_f), (x0 + Lm, y0 + Wm)],
        ((x0 + Lm, y0 + Wm), (x0 + Lm + hf, y0 + Wm)), 0.0, gap)
    return faces


def _tray_walls(prefix, x0, y0, Lm, Wm, h, t, part="main"):
    """Open-top tray faces in flat: base + 4 walls + corner glue tabs."""
    faces = []
    faces.append(_f(prefix + "base", "BOTTOM", _rect(x0, y0, x0 + Lm, y0 + Wm), part=part))
    faces.append(_f(prefix + "back", "BACK WALL", _rect(x0, y0 - h, x0 + Lm, y0), parent=prefix + "base",
                    hinge=((x0, y0), (x0 + Lm, y0)), angle=90.0, part=part))
    faces.append(_f(prefix + "front", "FRONT WALL", _rect(x0, y0 + Wm, x0 + Lm, y0 + Wm + h), parent=prefix + "base",
                    hinge=((x0, y0 + Wm), (x0 + Lm, y0 + Wm)), angle=90.0, part=part))
    faces.append(_f(prefix + "left", "LEFT WALL", _rect(x0 - h, y0, x0, y0 + Wm), parent=prefix + "base",
                    hinge=((x0, y0), (x0, y0 + Wm)), angle=90.0, part=part))
    faces.append(_f(prefix + "right", "RIGHT WALL", _rect(x0 + Lm, y0, x0 + Lm + h, y0 + Wm), parent=prefix + "base",
                    hinge=((x0 + Lm, y0), (x0 + Lm, y0 + Wm)), angle=90.0, part=part))
    faces += _corner_glue_tabs(prefix, x0, y0, Lm, Wm, h, h, 90.0, t, part=part)
    return faces


def _carrier_divider_part(prefix, cx, cy, flat_len, height, t, handle=False, orient=0, part="main",
                          label="DIVIDER"):
    """A divider wall blank: a small foot strip + one wall (optionally with a raised handle).

    orient 0: wall runs along flat x (length direction) -> faces +-y;
    orient 1: wall runs along flat y (width direction)  -> faces +-x.
    The foot strip lies on the box floor inside the assembled part.
    `height` is the TOTAL wall height including the raised handle (2026-12-27 audit: the handle
    tab used to be added on top of a 0.96*(H+t) wall, poking 68 mm above the declared box height).
    """
    fw = 12.0
    faces = []
    if orient == 0:
        x0, x1 = cx - flat_len / 2.0, cx + flat_len / 2.0
        # foot strip root
        faces.append(_f(prefix + "foot", "FOOT", _rect(x0, cy, x1, cy + fw)))
        htop = cy
        if handle:
            hh = height * 0.36                 # raised handle tab
            body = height - hh                 # shoulder wall below the tab
            hw = flat_len * 0.56
            hx0, hx1 = cx - hw / 2.0, cx + hw / 2.0
            rc = min(10.0, hh * 0.4, hw * 0.2)
            top_y = htop - body
            pts = [(x0, htop), (x0, top_y)]
            # left shoulder with rounded handle corner
            pts.append((hx0, top_y))
            pts.append((hx0 + rc * 0.3, top_y - hh + rc))
            pts.append((hx0 + rc, top_y - hh))
            pts.append((hx1 - rc, top_y - hh))
            pts.append((hx1 - rc * 0.3, top_y - hh + rc))
            pts.append((hx1, top_y))
            pts.append((x1, top_y))
            pts.append((x1, htop))
        else:
            pts = _rect(x0, htop - height, x1, htop)
        faces.append(_f(prefix + "wall", label, pts, parent=prefix + "foot",
                        hinge=((x0, htop), (x1, htop)), angle=90.0))
        hole = None
        if handle:
            hh = height * 0.36
            body = height - hh
            hw = flat_len * 0.56
            top_y = htop - body
            hy = top_y - hh * 0.52
            w = min(hw * 0.72, 90.0)
            sh = max(10.0, min(16.0, hh * 0.28))
            hole = {"points": _stadium(cx, hy, w, sh, n=8), "face": prefix + "wall", "kind": "handle"}
    else:
        y0, y1 = cy - flat_len / 2.0, cy + flat_len / 2.0
        faces.append(_f(prefix + "foot", "FOOT", _rect(cx, y0, cx + fw, y1)))
        faces.append(_f(prefix + "wall", label, _rect(cx - height, y0, cx, y1), parent=prefix + "foot",
                        hinge=((cx, y0), (cx, y1)), angle=90.0))
        hole = None
    for f in faces:
        f["part"] = part
    return faces, hole


def _build_carrier(L, W, H, t, cols, rows=2):
    """Open bottle carrier: tray + lengthwise handle divider + split cross dividers.

    2026-12-27 audit rebuild:
      * handle wall total height = H + t (was 1.96 x -> 68 mm taller than the declared box),
      * cross dividers are tray-wall height (were 0.96 x H, two tall blades),
      * the cross divider is split into a front + back half so the two solid sheets no longer
        pass through each other (91 mm penetration at 100 %),
      * divider spans fit the tray cavity (L - 1 / W/2 - 1.25 per half),
      * each part gets human part labels for the 2D tags.
    """
    Lm, Wm = L + t, W + t
    hw = min(0.46 * (H + t), 0.9 * (H + t))
    wall_h = H + t
    gap = _gap(t)
    # main tray tile at (0,0)
    faces = _tray_walls("b_", 0.0, 0.0, Lm, Wm, hw, t, part="base")
    # base root centroid in flat & model
    bcx, bcy = Lm / 2.0, Wm / 2.0
    bx_model, by_model = bcx, -bcy
    parts = [{"id": "base", "root": "b_base", "assembled": [0.0, 0.0, 0.0]}]
    part_labels = {}
    holes = []
    tile_x = Lm + hw + max(28.0, 0.08 * Lm)
    # divider tile layout cursor
    cursor_x = tile_x
    Ld = max(20.0, L - 1.0)                     # fits the tray cavity (0.5 mm per end)
    Lh = max(10.0, W / 2.0 - 1.25)              # cross half: DL wall + 0.75 clear to the wall
    # lengthwise divider wall (separates the two rows, runs along L, carries handle)
    d_faces, d_hole = _carrier_divider_part("dl_", cursor_x + Ld / 2.0, 0.0, Ld, wall_h, t,
                                            handle=True, orient=0, part="dl", label="HANDLE DIVIDER")
    if d_hole:
        holes.append(d_hole)
    raw = _fold_raw(d_faces)
    wpoly = raw["dl_wall"]
    wcx = sum(p[0] for p in wpoly) / len(wpoly)
    wcy = sum(p[1] for p in wpoly) / len(wpoly)
    off = (bx_model - wcx, by_model - wcy, gap)
    z_dl = round(wall_h + 24.0, 3)          # hover height: wall bottom clears the tray walls
    parts.append({"id": "dl", "root": "dl_foot", "assembled": [round(off[0], 3), round(off[1], 3), round(off[2], 3)],
                  "waypoints": [[0.0, 0.0, z_dl], [round(off[0], 3), round(off[1], 3), z_dl]],
                  "fs": 0.45, "fe": 0.62})
    part_labels["dl"] = "HANDLE DIVIDER"
    faces += d_faces
    cursor_x += Ld + max(26.0, 0.08 * Lm)
    # cross dividers: one column boundary = a front half + a back half butting the DL wall
    for k in range(1, cols):
        cx_flat = cursor_x + hw + 12.0
        for half, sgn in (("f", -1.0), ("b", 1.0)):
            pid = "dc%d%s" % (k, half)
            prefix = pid + "_"
            cy_flat = (Lh / 2.0) if sgn < 0 else (Lh * 1.5 + 14.0)
            c_faces, _ = _carrier_divider_part(prefix, cx_flat, cy_flat, Lh, hw, t,
                                               handle=False, orient=1, part=pid,
                                               label="CROSS DIVIDER")
            raw = _fold_raw(c_faces)
            wpoly = raw[prefix + "wall"]
            wcx = sum(p[0] for p in wpoly) / len(wpoly)
            wcy = sum(p[1] for p in wpoly) / len(wpoly)
            tx = bx_model + (-L / 2.0 + k * L / cols)
            ty = by_model + sgn * (0.75 + Lh / 2.0)
            # cross halves rest one board thickness ABOVE the handle-divider foot strip (their
            # feet overlap near the centre) and drop in AFTER the handle wall is seated.
            z_c = round(gap + t, 3)
            off = (tx - wcx, ty - wcy, z_c)
            z_hi = round(hw + 20.0, 3)
            _fs = 0.62 if half == "f" else 0.76
            _fe = 0.76 if half == "f" else 0.90
            parts.append({"id": pid, "root": prefix + "foot",
                          "assembled": [round(off[0], 3), round(off[1], 3), round(off[2], 3)],
                          "waypoints": [[0.0, 0.0, z_hi], [round(off[0], 3), round(off[1], 3), z_hi]],
                          "fs": _fs, "fe": _fe})
            part_labels[pid] = "CROSS DIVIDER"
            faces += c_faces
        cursor_x += hw + 12.0 + 12.0 + max(26.0, 0.08 * Lm)
    return {"faces": faces, "holes": holes, "extra_folds": [], "model_parts": parts,
            "part_labels": part_labels}


def _build_bottle_carrier_4(L, W, H, t):
    return _build_carrier(L, W, H, t, cols=2, rows=2)


def _build_bottle_carrier_6(L, W, H, t):
    return _build_carrier(L, W, H, t, cols=3, rows=2)
    return _build_carrier(L, W, H, t, cols=3, rows=2)


# ---------------------------------------------------------------- 8. paper bag


def _build_paper_bag(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    gwidth = min(16.0, max(10.0, 0.12 * Lm))
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    x5 = x[4] + gwidth
    ids = ["front", "side_l", "back", "side_r"]
    labels = ["FRONT", "GUSSET", "BACK", "GUSSET"]
    faces = []
    for i in range(4):
        faces.append(_f(ids[i], labels[i], _rect(x[i], 0, x[i + 1], Hm), parent=ids[i - 1] if i else None,
                        hinge=((x[i], 0), (x[i], Hm)) if i else None, angle=90.0))
    tp = min(4.0, Hm * 0.06)
    faces.append(_f("glue", "GLUE", [(x[4], 0), (x5, tp), (x5 - 3.0, Hm - tp), (x[4], Hm)],
                    parent="side_r", hinge=((x[4], 0), (x[4], Hm)), angle=90.0, small=True,
                    nudge=(0.0, 0.0, gap)))
    # top turn-in cuffs on front and back (folded inward, < half depth each so they never meet)
    cuff = min(36.0, max(12.0, 0.42 * Wm))
    for pid, xa, xb in (("front", x[0], x[1]), ("back", x[2], x[3])):
        faces.append(_f("cuff_" + pid, "TOP TURN-IN", _rect(xa, -cuff, xb, 0), parent=pid,
                        hinge=((xa, 0), (xb, 0)), angle=90.0))
    # bottom: gusset flaps (lower layer) + front/back flaps (upper layer)
    dg = Lm / 2.0 - 0.2
    df = Wm / 2.0 - 0.2
    for pid, xa, xb in (("side_l", x[1], x[2]), ("side_r", x[3], x[4])):
        faces.append(_f("bot_" + pid, "BOTTOM FLAP", _rect(xa, Hm, xb, Hm + dg), parent=pid,
                        hinge=((xa, Hm), (xb, Hm)), angle=90.0, small=True, nudge=(0.0, -gap, 0.0)))
    for pid, xa, xb in (("front", x[0], x[1]), ("back", x[2], x[3])):
        faces.append(_f("bot_" + pid, "BOTTOM FLAP", _rect(xa, Hm, xb, Hm + df), parent=pid,
                        hinge=((xa, Hm), (xb, Hm)), angle=90.0, small=True, nudge=(0.0, gap, 0.0)))
    faces[0]["print"] = True
    # die-cut carry handle slots on front and back near the top
    holes = []
    hy = min(28.0, Hm * 0.14)
    hw = min(Lm * 0.55, 120.0)
    hh = min(16.0, max(9.0, hw * 0.18))
    for pid, xa, xb in (("front", x[0], x[1]), ("back", x[2], x[3])):
        cx = (xa + xb) / 2.0
        holes.append({"points": _stadium(cx, hy, hw, hh, n=8), "face": pid, "kind": "handle"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# ---------------------------------------------------------------- 9. tote box


def _build_tote_box(L, W, H, t):
    Hf = H + t
    k = 0.80
    Lt, Wt = L + t, W + t
    Lb, Wb = Lt * k, Wt * k
    top = _rect_pts(Lt, Wt, Hf / 2.0)
    bot = _rect_pts(Lb, Wb, -Hf / 2.0)
    ring = _ring_specs(top, bot, "", start_label="SIDE", small=False)
    ring[0]["label"] = "FRONT"
    ring[1]["label"] = "SIDE"
    ring[2]["label"] = "BACK"
    ring[3]["label"] = "SIDE"
    ring[0]["print"] = True
    extras = []
    base_pts = [bot[0], bot[3], bot[2], bot[1]]
    extras.append({"id": "base", "label": "BASE", "pts": base_pts, "parent": "wall0",
                   "shared": (bot[0], bot[1]), "small": False})
    # carry handles continue the front/back walls above the rim (in the wall plane)
    hh = max(12.0, min(0.42 * Hf, 0.5 * Lt))
    holes3d = []
    for wi in (0, 2):
        wspec = ring[wi]
        a, b = wspec["top_edge"]
        bp0, bp1 = wspec["bot_edge"]
        mb = ((bp0[0] + bp1[0]) / 2.0, (bp0[1] + bp1[1]) / 2.0, (bp0[2] + bp1[2]) / 2.0)
        mt = ((a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0, (a[2] + b[2]) / 2.0)
        up = (mt[0] - mb[0], mt[1] - mb[1], mt[2] - mb[2])
        ul = math.sqrt(sum(v * v for v in up)) or 1.0
        up = tuple(v / ul for v in up)
        ex = (b[0] - a[0], b[1] - a[1], b[2] - a[2])
        el = math.sqrt(sum(v * v for v in ex)) or 1.0
        exu = tuple(v / el for v in ex)
        inset = el * 0.15
        rc = min(12.0, hh * 0.5, inset * 0.9)
        def P(u, v):
            # point in the wall plane: u along top edge from a, v up along the wall
            return (a[0] + exu[0] * u + up[0] * v, a[1] + exu[1] * u + up[1] * v, a[2] + exu[2] * u + up[2] * v)
        hp = [a, b, P(el - inset, hh - rc), P(el - inset - rc * 0.5, hh), P(inset + rc * 0.5, hh), P(inset, hh - rc)]
        wn = _newell(wspec["pts"])
        if sum(x * y for x, y in zip(_newell(hp), wn)) < 0:
            hp = list(reversed(hp))
        hid = "handle%d" % wi
        extras.append({"id": hid, "label": "HANDLE", "pts": hp, "parent": wspec["id"],
                       "shared": (a, b), "small": False, "angle": 0.0})
        # oval carry slot centred in the handle
        hw = el * 0.40
        hh2 = max(7.0, min(13.0, hh * 0.30))
        r = hh2 / 2.0
        cu, cv = el / 2.0, hh * 0.48
        loop3 = []
        n = 8
        for i in range(n + 1):
            ang = -math.pi / 2 + math.pi * i / n
            loop3.append(P(cu - (hw / 2 - r) + r * math.cos(ang), cv + r * math.sin(ang)))
        for i in range(n + 1):
            ang = math.pi / 2 + math.pi * i / n
            loop3.append(P(cu + (hw / 2 - r) + r * math.cos(ang), cv + r * math.sin(ang)))
        holes3d.append({"loop3d": loop3, "face": hid, "spec_pts": wspec["pts"], "kind": "handle"})
    faces, folded, by_id, tilt, flat_pts = _ring_finish(ring, extras, t)
    hole_out = []
    for h in holes3d:
        fid = h["face"]
        spec = by_id[fid]
        # flat map of the handle face is stored under the face id of its net spec
        # (flat_pts keys: handle face id -> {3D key: flat point}); find its own spec pts
        fmap = flat_pts[fid]
        # the handle's pts3d: rebuild from face poly? use the net spec's pts from extras list
        hs = None
        for ex in extras:
            if ex["id"] == fid:
                hs = ex["pts"]
                break
        loop2 = [_map3to2(hs, fmap, q) for q in h["loop3d"]]
        hole_out.append({"points": loop2, "face": fid, "kind": "handle"})
    return {"faces": faces, "holes": hole_out, "extra_folds": [], "tilt_x": tilt}


# ---------------------------------------------------------------- 10. pyramid box


def _build_pyramid(L, W, H, t):
    a = L + t
    h = H + t
    half = a / 2.0
    s = math.sqrt(h * h + half * half)          # slant altitude
    theta = 180.0 - math.degrees(math.atan2(h, half))
    faces = []
    faces.append(_f("base", "SQUARE BASE", _rect(0, 0, a, a)))
    # edges: top y=0 (x 0..a), right x=a (y 0..a), bottom y=a, left x=0
    # top wall
    faces.append(_f("wall_back", "WALL (BACK)", [(0.0, 0.0), (a, 0.0), (a / 2.0, -s)], parent="base",
                    hinge=((0.0, 0.0), (a, 0.0)), angle=theta))
    faces.append(_f("wall_front", "WALL (FRONT)", [(0.0, a), (a / 2.0, a + s), (a, a)], parent="base",
                    hinge=((0.0, a), (a, a)), angle=theta, print=True))
    faces.append(_f("wall_left", "WALL (LEFT)", [(0.0, 0.0), (-s, a / 2.0), (0.0, a)], parent="base",
                    hinge=((0.0, 0.0), (0.0, a)), angle=theta))
    faces.append(_f("wall_right", "WALL (RIGHT)", [(a, 0.0), (a, a), (a + s, a / 2.0)], parent="base",
                    hinge=((a, 0.0), (a, a)), angle=theta))
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 11. stand-up pouch


def _pouch_panel(x0, x1, y_hinge, y_far, rc):
    """Panel polygon: straight hinge edge at y_hinge, rounded far edge with V tear notches.

    Built in a local frame with the top (far) edge at y=0 and the hinge at y=H, then mapped
    so the far edge lands at y_far and the hinge at y_hinge.
    """
    w = x1 - x0
    H = abs(y_hinge - y_far)
    rc = min(rc, w * 0.2, H * 0.25)
    ny = H * 0.13
    nd = min(7.0, w * 0.06)
    pts = [(x0 + rc, 0.0), (x1 - rc, 0.0)]
    for k in range(1, 5):
        ang = -math.pi / 2 + (math.pi / 2) * k / 4
        pts.append((x1 - rc + rc * math.cos(ang), rc + rc * math.sin(ang)))
    pts.append((x1, ny - nd))
    pts.append((x1 - nd, ny))
    pts.append((x1, ny + nd))
    pts.append((x1, H))
    pts.append((x0, H))
    pts.append((x0, ny + nd))
    pts.append((x0 + nd, ny))
    pts.append((x0, ny - nd))
    for k in range(1, 5):
        ang = math.pi + (math.pi / 2) * k / 4
        pts.append((x0 + rc + rc * math.cos(ang), rc + rc * math.sin(ang)))
    if y_far <= y_hinge:
        # far edge above hinge: y = y_far + local_y
        return [(x, y_far + y) for x, y in pts]
    else:
        # far edge below hinge: flip the local frame so the top lands at y_far
        return [(x, y_far - y) for x, y in pts]


def _build_stand_up_pouch(L, W, H, t):
    Lm, Wg, Hm = L + t, W + t, H + t
    gap = _gap(t)
    faces = []
    # front: top at y=0 (far), hinge at y=Hm
    front = _pouch_panel(0.0, Lm, Hm, 0.0, min(12.0, Lm * 0.12))
    faces.append(_f("front", "FRONT", front, print=True))
    # gusset: hinge y=Hm, far y=Hm+Wg (straight rect, center crease)
    faces.append(_f("gusset", "BOTTOM GUSSET", _rect(0, Hm, Lm, Hm + Wg), parent="front",
                    hinge=((0, Hm), (Lm, Hm)), angle=-90.0))
    # back panel attached at gusset far edge (y = Hm+Wg); its top (printed) edge is at the far end
    back = _pouch_panel(0.0, Lm, Hm + Wg, 2 * Hm + Wg, min(12.0, Lm * 0.12))
    faces.append(_f("back", "BACK", back, parent="gusset", hinge=((0, Hm + Wg), (Lm, Hm + Wg)), angle=-90.0))
    extra_folds = [{"points": [[0.0, Hm + Wg / 2.0], [Lm, Hm + Wg / 2.0]], "kind": "crease"}]
    # zip line (perforation) near the top on front and back
    perf = []
    zy_f = Hm * 0.13
    zy_b = 2 * Hm + Wg - Hm * 0.13
    perf.append({"points": [[2.0, zy_f], [Lm - 2.0, zy_f]], "face": "front"})
    perf.append({"points": [[2.0, zy_b], [Lm - 2.0, zy_b]], "face": "back"})
    return {"faces": faces, "holes": [], "extra_folds": extra_folds, "perf": perf}


# ---------------------------------------------------------------- 12. rigid envelope


def _build_rigid_envelope(L, W, H, t):
    Lm, Wm = L + t, W + t
    gap = _gap(t)
    fl = min(max(H, 20.0), 0.6 * Wm) + t    # flap depth
    g = min(18.0, max(10.0, 0.05 * min(Lm, Wm)))  # side glue strip
    faces = []
    faces.append(_f("back", "BACK PANEL", _rect(0, 0, Lm, Wm)))
    # front panel folds over 180° from the left edge
    faces.append(_f("front", "FRONT PANEL", _rect(-Lm, 0, 0, Wm), parent="back",
                    hinge=((0, 0), (0, Wm)), angle=180.0, nudge=(0.0, 0.0, 2 * gap), print=True))
    # top and bottom glue strips on the back panel, folded inward
    faces.append(_f("glue_top", "GLUE STRIP", _rect(0, -g, Lm, 0), parent="back",
                    hinge=((0, 0), (Lm, 0)), angle=180.0, small=True, nudge=(0.0, 0.0, gap)))
    faces.append(_f("glue_bot", "GLUE STRIP", _rect(0, Wm, Lm, Wm + g), parent="back",
                    hinge=((0, Wm), (Lm, Wm)), angle=180.0, small=True, nudge=(0.0, 0.0, gap)))
    # peel-seal flap hinged on the right edge with chamfered outer corners
    ch = min(14.0, fl * 0.25, Wm * 0.1)
    fp = [(Lm, 0), (Lm + fl - ch, 0), (Lm + fl, ch), (Lm + fl, Wm - ch), (Lm + fl - ch, Wm), (Lm, Wm)]
    faces.append(_f("flap", "PEEL-SEAL FLAP", fp, parent="back", hinge=((Lm, 0), (Lm, Wm)),
                    angle=180.0, nudge=(0.0, 0.0, 3 * gap)))
    # tear strip perforations across the flap, parallel to its hinge
    perf = []
    xa = Lm + fl * 0.34
    xb = min(Lm + fl - ch - 1.0, xa + max(8.0, fl * 0.16))
    perf.append({"points": [[xa, 2.5], [xa, Wm - 2.5]], "face": "flap"})
    perf.append({"points": [[xb, 2.5], [xb, Wm - 2.5]], "face": "flap"})
    return {"faces": faces, "holes": [], "extra_folds": [], "perf": perf}


# ---------------------------------------------------------------- 13. vinyl LP mailer


def _build_vinyl_lp_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    y_lid_top = -Hm - Wm
    skirt_d = max(10.0, min(0.52 * Hm, Hm - 4.0))
    wd = max(8.0, min(0.46 * Hm, Hm - 4.0))
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + Hm), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("left", "SIDE WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    faces.append(_f("lid", "LID", _rect(0, y_lid_top, Lm, -Hm), parent="back",
                    hinge=((0, -Hm), (Lm, -Hm)), angle=90.0, print=True))
    # front tuck skirt (hangs outside the front wall)
    faces.append(_f("tuck", "FRONT SKIRT", _rect(0, y_lid_top - skirt_d, Lm, y_lid_top), parent="lid",
                    hinge=((0, y_lid_top), (Lm, y_lid_top)), angle=90.0, nudge=(0.0, -gap, 0.0)))
    # scored bumper wings on the lid sides (hang outside the side walls)
    wm = 3.0
    faces.append(_f("wing_l", "BUMPER WING", _rect(-wd, y_lid_top + wm, 0, -Hm - wm), parent="lid",
                    hinge=((0, y_lid_top + wm), (0, -Hm - wm)), angle=90.0, nudge=(-gap, 0.0, 0.0)))
    faces.append(_f("wing_r", "BUMPER WING", _rect(Lm, y_lid_top + wm, Lm + wd, -Hm - wm), parent="lid",
                    hinge=((Lm, y_lid_top + wm), (Lm, -Hm - wm)), angle=90.0, nudge=(gap, 0.0, 0.0)))
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 14. CD sleeve


def _build_cd_sleeve(L, W, H, t):
    Lm, Wm = L + t, W + t
    gap = _gap(t)
    ear = max(8.0, min(H, 24.0))
    faces = []
    faces.append(_f("back", "BACK PANEL", _rect(0, 0, Lm, Wm)))
    # front panel with semicircular thumb cutout on its free (left) edge
    r = min(15.0, Wm * 0.17, Lm * 0.2)
    cy = Wm / 2.0
    pts = [(-Lm, 0.0), (0.0, 0.0), (0.0, Wm), (-Lm, Wm), (-Lm, cy + r)]
    n = 12
    for k in range(1, n):
        ang = math.pi / 2 - math.pi * k / n
        pts.append((-Lm + r * math.cos(ang), cy + r * math.sin(ang)))
    pts.append((-Lm, cy - r))
    faces.append(_f("front", "FRONT PANEL", pts, parent="back", hinge=((0, 0), (0, Wm)),
                    angle=180.0, nudge=(0.0, 0.0, 2 * gap), print=True))
    faces.append(_f("ear_top", "GLUE EAR", _rect(0, -ear, Lm, 0), parent="back",
                    hinge=((0, 0), (Lm, 0)), angle=180.0, small=True, nudge=(0.0, 0.0, gap)))
    faces.append(_f("ear_bot", "GLUE EAR", _rect(0, Wm, Lm, Wm + ear), parent="back",
                    hinge=((0, Wm), (Lm, Wm)), angle=180.0, small=True, nudge=(0.0, 0.0, gap)))
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 15. book-fold mailer


def _build_book_fold_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    ov = min(8.0, 0.10 * Wm)
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + Hm), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("left", "LEFT WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "RIGHT WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # top flaps: short side flaps first, then overlapping front/back flaps (variable depth)
    dl = Lm / 2.0 - 0.3
    df = Wm / 2.0 + ov
    faces.append(_f("top_l", "TOP FLAP", _rect(-Hm - dl, 0, -Hm, Wm), parent="left",
                    hinge=((-Hm, 0), (-Hm, Wm)), angle=90.0, nudge=(0.0, 0.0, gap)))
    faces.append(_f("top_r", "TOP FLAP", _rect(Lm + Hm, 0, Lm + Hm + dl, Wm), parent="right",
                    hinge=((Lm + Hm, 0), (Lm + Hm, Wm)), angle=90.0, nudge=(0.0, 0.0, gap)))
    faces.append(_f("top_back", "TOP FLAP", _rect(0, -Hm - df, Lm, -Hm), parent="back",
                    hinge=((0, -Hm), (Lm, -Hm)), angle=90.0, nudge=(0.0, 0.0, 2 * gap)))
    faces.append(_f("top_front", "TOP FLAP", _rect(0, Wm + Hm, Lm, Wm + Hm + df), parent="front",
                    hinge=((0, Wm + Hm), (Lm, Wm + Hm)), angle=90.0, nudge=(0.0, 0.0, 3 * gap),
                    print=True))
    # sequential top-flap closes (2026-12-25): all four used to share one window and sliced
    # 102-106 mm through each other at fold = 0.5 -> walls first, then side flaps, back, front
    wins = {"back": (0.08, 0.42), "front": (0.08, 0.42), "left": (0.08, 0.42), "right": (0.08, 0.42),
            "top_l": (0.42, 0.54), "top_r": (0.45, 0.57), "top_back": (0.60, 0.80),
            "top_front": (0.70, 0.90)}
    for fc in faces:
        w = wins.get(fc["id"])
        if w:
            fc["fold_s"], fc["fold_e"] = w
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 16. triangular mailer


def _build_triangular_mailer(L, W, H, t):
    s = L + t
    Hm = H + t
    gap = _gap(t)
    x = [0.0, s, 2 * s, 3 * s]
    ids = ["p1", "p2", "p3"]
    labels = ["FRONT", "SIDE", "BACK"]
    faces = []
    for i in range(3):
        faces.append(_f(ids[i], labels[i], _rect(x[i], 0, x[i + 1], Hm), parent=ids[i - 1] if i else None,
                        hinge=((x[i], 0), (x[i], Hm)) if i else None, angle=120.0))
    gp = min(14.0, max(8.0, 0.25 * s))
    # wrap the seam tab on the OUTSIDE of p1: on the inside, the 60° corner wall p3 cuts across
    # the tab over the full tube height
    faces.append(_f("glue", "GLUE", _rect(x[3], 0, x[3] + gp, Hm), parent="p3",
                    hinge=((x[3], 0), (x[3], Hm)), angle=120.0, small=True, nudge=(0.0, 0.0, -gap)))
    alt = s * math.sqrt(3) / 2.0
    # triangular end closures on the first panel (top & bottom)
    faces.append(_f("end_top", "END CAP", [(0.0, 0.0), (s, 0.0), (s / 2.0, -alt)], parent="p1",
                    hinge=((0.0, 0.0), (s, 0.0)), angle=90.0))
    faces.append(_f("end_bot", "END CAP", [(0.0, Hm), (s, Hm), (s / 2.0, Hm + alt)], parent="p1",
                    hinge=((0.0, Hm), (s, Hm)), angle=90.0))
    faces[0]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 17. magnetic book box


def _build_magnetic_book_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + Hm), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("left", "SPINE WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "RIGHT WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # lid hinged on the spine (left) wall's outer edge, folds over the top
    faces.append(_f("lid", "LID / COVER", _rect(-Hm - Lm, 0, -Hm, Wm), parent="left",
                    hinge=((-Hm, 0), (-Hm, Wm)), angle=90.0, print=True))
    # magnetic front flap hinged on the lid's front edge, folds down outside the front wall
    fl = max(10.0, min(0.5 * Hm, 0.4 * Wm))
    rc = min(8.0, fl * 0.25)
    fl_pts = _rounded_outer(-Hm - Lm, -Hm, Wm, Wm + fl, rc, n=4)
    faces.append(_f("mflap", "MAGNET FLAP", fl_pts, parent="lid", hinge=((-Hm - Lm, Wm), (-Hm, Wm)),
                    angle=90.0, nudge=(0.0, -gap, 0.0)))
    # two little magnet dots on the flap
    holes = []
    r = min(4.0, fl * 0.18, Lm * 0.05)
    cy = Wm + fl * 0.55
    for fx in (0.28, 0.72):
        holes.append({"points": _ellipse(-Hm - Lm + Lm * fx, cy, r, r, n=14), "face": "mflap", "kind": "magnet"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# ---------------------------------------------------------------- 18. shoulder-neck box


def _open_tray(outer_L, outer_W, wall_h, sign, part, prefix, t=0.4):
    """Tray: base panel + 4 walls of height wall_h + corner glue tabs."""
    faces = []
    x0, y0 = 0.0, 0.0
    faces.append(_f(prefix + "base", "LID PANEL" if sign < 0 else "BASE PANEL",
                    _rect(x0, y0, x0 + outer_L, y0 + outer_W), part=part))
    faces.append(_f(prefix + "back", "BACK WALL", _rect(x0, y0 - wall_h, x0 + outer_L, y0), parent=prefix + "base",
                    part=part, hinge=((x0, y0), (x0 + outer_L, y0)), angle=sign))
    faces.append(_f(prefix + "front", "FRONT WALL", _rect(x0, y0 + outer_W, x0 + outer_L, y0 + outer_W + wall_h),
                    parent=prefix + "base", part=part, hinge=((x0, y0 + outer_W), (x0 + outer_L, y0 + outer_W)), angle=sign))
    faces.append(_f(prefix + "left", "SIDE WALL", _rect(x0 - wall_h, y0, x0, y0 + outer_W), parent=prefix + "base",
                    part=part, hinge=((x0, y0), (x0, y0 + outer_W)), angle=sign))
    faces.append(_f(prefix + "right", "SIDE WALL", _rect(x0 + outer_L, y0, x0 + outer_L + wall_h, y0 + outer_W),
                    parent=prefix + "base", part=part, hinge=((x0 + outer_L, y0), (x0 + outer_L, y0 + outer_W)), angle=sign))
    faces += _corner_glue_tabs(prefix, x0, y0, outer_L, outer_W, wall_h, wall_h, sign, t, part=part)
    return faces


def _shift_faces(faces, dx, dy):
    for f in faces:
        f["poly"] = [(x + dx, y + dy) for x, y in f["poly"]]
        if f.get("hinge"):
            (ax, ay), (bx, by) = f["hinge"]
            f["hinge"] = ((ax + dx, ay + dy), (bx + dx, by + dy))
        if f.get("label_pos"):
            lx, ly = f["label_pos"]
            f["label_pos"] = (lx + dx, ly + dy)


def _build_shoulder_neck(L, W, H, t):
    Hm = H + t
    gap = _gap(t)
    hb = 0.50 * Hm
    hc = 0.97 * Hm
    hl = 0.30 * Hm
    # base tray
    bf = _open_tray(L + t, W + t, hb, 90.0, "base", "b_", t)
    # collar tray slightly inset so it sits inside the base walls
    cfaces = _open_tray(max(10.0, L - 0.6), max(10.0, W - 0.6), hc, 90.0, "collar", "c_", t)
    # lid: inverted tray slightly larger than the base walls
    lfaces = _open_tray(L + t + 2.2, W + t + 2.2, hl, -90.0, "lid", "l_", t)
    # place tiles side by side with generous gaps
    def bbox(fs):
        return g._faces_bbox(fs)
    bminx, bminy, bmaxx, bmaxy = bbox(bf)
    gapx = max(26.0, 0.08 * (bmaxx - bminx))
    cminx, cminy, cmaxx, cmaxy = bbox(cfaces)
    _shift_faces(cfaces, bmaxx + gapx - cminx, bminy - cminy)
    cminx, cminy, cmaxx, cmaxy = bbox(cfaces)
    lminx, lminy, lmaxx, lmaxy = bbox(lfaces)
    _shift_faces(lfaces, cmaxx + gapx - lminx, bminy - lminy)
    # assembled offsets (model y-up: (x, -y_flat, z))
    b_base = [f for f in bf if f["id"] == "b_base"][0]["poly"]
    bcx, bcy = g.poly_centroid(tuple(b_base))
    bx, by = bcx, -bcy
    c_base = [f for f in cfaces if f["id"] == "c_base"][0]["poly"]
    ccx, ccy = g.poly_centroid(tuple(c_base))
    coff = (bx - ccx, by - (-ccy), gap)
    parts = [
        {"id": "base", "root": "b_base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "collar", "root": "c_base", "assembled": [coff[0], coff[1], coff[2]]},
        {"id": "lid", "root": "l_base", "assembled": None, "z_lift": Hm + 2.0 * gap},
    ]
    for f in lfaces:
        if f["id"] == "l_base":
            f["print"] = True
    return {"faces": bf + cfaces + lfaces, "holes": [], "extra_folds": [], "model_parts": parts}


# ---------------------------------------------------------------- 19. heart box


def _heart_outline(cx, cy, Lw, Hw, n=20):
    """Heart silhouette mapped to exactly Lw x Hw in flat (y-down) coordinates, positive area.

    The outline follows the convex hull of the parametric heart curve (16 sin³t,
    13 cos t − 5 cos2t − 2 cos3t − cos4t) and keeps the concave cleft dip between the two
    lobes, so every hull edge used for the box walls is a true outline edge (clean blank).
    """
    dense = []
    for i in range(360):
        t = 2 * math.pi * i / 360
        x = 16.0 * (math.sin(t) ** 3)
        y_up = 13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t)
        dense.append((x, -y_up))
    minx = min(p[0] for p in dense); maxx = max(p[0] for p in dense)
    miny = min(p[1] for p in dense); maxy = max(p[1] for p in dense)
    sx = Lw / (maxx - minx); sy = Hw / (maxy - miny)

    def sc(p):
        return (cx - Lw / 2.0 + (p[0] - minx) * sx, cy - Hw / 2.0 + (p[1] - miny) * sy)

    # work in curve units so tolerances scale naturally
    hull = _convex_hull(dense)
    if g.poly_area(hull) < 0:
        hull = list(reversed(hull))
    # simplify near-collinear hull vertices (keep the real corners, tolerance ≈ 1.5 % of width)
    tol = 0.015 * (maxx - minx)
    changed = True
    while changed and len(hull) > 5:
        changed = False
        best_i, best_d = None, None
        n = len(hull)
        for i in range(n):
            a, b, c = hull[i - 1], hull[i], hull[(i + 1) % n]
            ex, ey = c[0] - a[0], c[1] - a[1]
            el = math.hypot(ex, ey) or 1.0
            d = abs((b[0] - a[0]) * ey - (b[1] - a[1]) * ex) / el
            if d < tol and (best_d is None or d < best_d):
                best_i, best_d = i, d
        if best_i is not None:
            hull.pop(best_i)
            changed = True
    nh = len(hull)
    # order dense points by parameter index; find arcs between consecutive hull vertices
    idx_of = {}
    for p in hull:
        best = min(range(len(dense)), key=lambda i: math.dist(dense[i], p))
        idx_of[p] = best
    out = []
    for k in range(nh):
        A = hull[k]
        B = hull[(k + 1) % nh]
        out.append(A)
        ia, ib = idx_of[A], idx_of[B]
        # dense points along the curve from A to B (forward in parameter)
        arc = []
        i = (ia + 1) % len(dense)
        while i != ib:
            arc.append(dense[i])
            i = (i + 1) % len(dense)
        # inward bulge of the arc away from the chord = concave cleft
        ex, ey = B[0] - A[0], B[1] - A[1]
        el = math.hypot(ex, ey) or 1.0
        nx, ny = -ey / el, ex / el
        max_dev = max((abs((p[0] - A[0]) * nx + (p[1] - A[1]) * ny) for p in arc), default=0.0)
        if max_dev > 0.12 * el:
            # keep every ~4th arc point (the cleft dip)
            step = max(1, len(arc) // 6)
            out.extend(arc[::step])
    pts = [sc(p) for p in out]
    # drop near-duplicate points
    eps = max(0.5, 0.003 * min(Lw, Hw))
    clean = []
    for p in pts:
        if not clean or math.dist(p, clean[-1]) > eps:
            clean.append(p)
    if len(clean) > 1 and math.dist(clean[0], clean[-1]) <= eps:
        clean.pop()
    if g.poly_area(clean) < 0:
        clean = list(reversed(clean))
    return clean


def _convex_hull(points):
    """Monotone chain convex hull, returned with positive signed area (y-down convention)."""
    pts = sorted(set((float(x), float(y)) for x, y in points))

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower = []
    for p in pts:
        while len(lower) >= 2 and cross(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    upper = []
    for p in reversed(pts):
        while len(upper) >= 2 and cross(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    hull = lower[:-1] + upper[:-1]
    if g.poly_area(hull) < 0:
        hull = list(reversed(hull))
    return hull


def _poly_overlap(a, b):
    """Rough overlap test for flat polygons (strict interior overlap; touching is fine)."""
    na, nb = len(a), len(b)
    for i in range(na):
        p1, p2 = a[i], a[(i + 1) % na]
        for j in range(nb):
            q1, q2 = b[j], b[(j + 1) % nb]
            if g._proper_intersection(p1, p2, q1, q2) is not None:
                return True
    ca = g.poly_centroid(a)
    cb = g.poly_centroid(b)
    for p in (ca, cb):
        if g.point_in_poly(p, b if p is ca else a):
            return True
    return False


def _hull_walls(prefix, outline, wall_h, sign, part, parent_id, glue=False, t=0.4):
    """Walls along the edges of the convex hull of the outline (free of flat overlaps)."""
    hull = _convex_hull(outline)
    faces = []
    n = len(hull)
    info = []
    for i in range(n):
        a = hull[i]
        b = hull[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy)
        if ln < 1e-3:
            info.append(None)
            continue
        nx, ny = dy / ln, -dx / ln
        quad = [a, b, (b[0] + nx * wall_h, b[1] + ny * wall_h), (a[0] + nx * wall_h, a[1] + ny * wall_h)]
        wid = "%swall%d" % (prefix, i)
        faces.append(_f(wid, "WALL", quad, parent=parent_id, part=part,
                        hinge=(a, b), angle=sign))
        info.append({"a": a, "b": b, "dx": dx, "dy": dy, "ln": ln, "n": (nx, ny), "id": wid})
    if glue:
        gap = g._layer_gap(t)
        for i in range(n):
            cur = info[i]
            nxt = info[(i + 1) % n]
            if not cur or not nxt:
                continue
            e1 = (cur["dx"], cur["dy"])
            e2 = (nxt["dx"], nxt["dy"])
            cross = e1[0] * e2[1] - e1[1] * e2[0]
            dot = e1[0] * e2[0] + e1[1] * e2[1]
            turn = math.degrees(math.atan2(cross, dot))
            if abs(turn) < 20.0 or cur["ln"] < 12.0 or nxt["ln"] < 12.0:
                continue
            tw = max(4.0, min(14.0, 0.30 * wall_h, 0.30 * nxt["ln"]))
            if tw < 4.0:
                continue
            h_t = max(wall_h * 0.5, wall_h - 0.7 * tw)
            b = cur["b"]
            n1 = cur["n"]
            n2 = nxt["n"]
            tab_poly = [b, (b[0] + n2[0] * tw, b[1] + n2[1] * tw),
                        (b[0] + n2[0] * tw + n1[0] * h_t, b[1] + n2[1] * tw + n1[1] * h_t),
                        (b[0] + n1[0] * h_t, b[1] + n1[1] * h_t)]
            # fold the tab by the corner turn onto the NEXT wall (the old -turn sent it back across
            # this wall, cutting 26-36 mm through the neighbouring facet)
            ang = turn * (1.0 if sign > 0 else -1.0)
            faces.append(_f(prefix + "gtab%d" % i, "GLUE TAB", tab_poly, parent=cur["id"], part=part,
                            hinge=(b, (b[0] + n1[0] * h_t, b[1] + n1[1] * h_t)), angle=ang,
                            small=True, is_glue=True, nudge=(-n2[0] * gap, n2[1] * gap, 0.0)))
    return faces


def _heart_prism_outline(Lw, Hw, cleft_frac=0.055, nr=12, tip_frac=0.045):
    """Upright heart polygon for the fold-strip prism (2026-12-25 rebuild).

    A flat horizontal cleft segment (top centre, pointing left) is edge 0; the polygon is listed
    clockwise in the flat frame so the folded prism plan comes out upright: two lobes up, cleft
    at the top, point at the bottom, and the plan bbox is exactly Lw × Hw. Both the cleft and the
    bottom point carry a small flat segment (the bottom one is the end-cap hinge edge).
    """

    def ph(t):
        return (16.0 * math.sin(t) ** 3,
                13.0 * math.cos(t) - 5.0 * math.cos(2 * t) - 2.0 * math.cos(3 * t) - math.cos(4 * t))

    # right half of the parametric heart t in [0, pi] (x >= 0), sampled finely from cleft to tip
    half = [ph(math.pi * i / 2880.0) for i in range(2881)]
    minx = -16.0
    maxx = 16.0
    miny = min(p[1] for p in half)
    maxy = max(p[1] for p in half)
    sx = Lw / (maxx - minx)
    sy = Hw / (maxy - miny)

    def sc(p):
        return ((p[0] - (minx + maxx) / 2.0) * sx, (p[1] - (miny + maxy) / 2.0) * sy)

    hs = [sc(p) for p in half]
    c = cleft_frac * Lw
    i0 = next(i for i, p in enumerate(hs) if p[0] >= c)
    w = tip_frac * Lw
    j1 = max(i for i, p in enumerate(hs) if p[0] >= w)
    a = hs[j1]
    b = hs[j1 + 1]
    tt = (w - a[0]) / (b[0] - a[0]) if abs(b[0] - a[0]) > 1e-9 else 0.0
    yw = a[1] + (b[1] - a[1]) * tt
    body = hs[i0:j1 + 1]
    R = [body[round(k * (len(body) - 1) / (nr - 1))] for k in range(nr)]
    R[0] = (c, hs[i0][1])
    R[-1] = (w, yw)
    Lh = [(-x, y) for x, y in R]
    up = R + list(reversed(Lh))      # cR .. tipR, tipL .. cL  (closing edge cL->cR = cleft flat)
    xs = [p[0] for p in up]
    ys = [p[1] for p in up]
    bxc = (min(xs) + max(xs)) / 2.0
    byc = (min(ys) + max(ys)) / 2.0
    kx = Lw / (max(xs) - min(xs))
    ky = Hw / (max(ys) - min(ys))
    up = [((x - bxc) * kx, (y - byc) * ky) for x, y in up]
    flipped = [(x, -y) for x, y in up]
    rev = flipped[::-1]
    # start at the cleft-right vertex so edge 0 is the cleft flat pointing left (clockwise)
    return [rev[-1]] + rev[:-1]


def _build_heart_box(L, W, H, t):
    from . import structures_wave2 as w2
    Hm = H + t
    Lm, Wm = L + t, W + t
    gap = _gap(t)
    clr = 1.6
    hl = 0.42 * Hm
    fw = 1.2
    base_out = _heart_prism_outline(Lm, Wm)
    lid_out = _heart_prism_outline(Lm + 2 * clr, Wm + 2 * clr)
    bwalls, _ = w2._prism_walls(base_out, Hm, "b", "base", t, glue_outside=False)
    lwalls, _ = w2._prism_walls(lid_out, hl, "l", "lid", t, glue_outside=False)
    bcap = w2._prism_cap_from_walls(bwalls, len(base_out), "bc", "bcap", fw, "HEART BASE")
    lcap = w2._prism_cap_from_walls(lwalls, len(lid_out), "lc", "lcap", fw, "HEART TOP")
    big = max(30.0, 0.10 * max(L, W))
    w2._tile_after(bcap, bwalls, gap=big)
    w2._tile_after(lwalls, bwalls, gap=big)
    b_x0, b_y0, b_x1, b_y1 = w2._bbox(bwalls + bcap)
    l_x0, l_y0, l_x1, l_y1 = w2._bbox(lwalls)
    w2._shift_faces(lwalls, 0.0, b_y1 + big - l_y0)
    w2._tile_after(lcap, lwalls, gap=big)
    faces = bwalls + bcap + lwalls + lcap

    (bx0, by0, bz0), (bx1, by1, bz1) = w2._raw_bbox(bwalls)
    (lbx0, lby0, lbz0), (lbx1, lby1, lbz1) = w2._raw_bbox(lwalls)
    (bcx0, bcy0, bcz0), (bcx1, bcy1, bcz1) = w2._raw_bbox(bcap)
    (lcx0, lcy0, lcz0), (lcx1, lcy1, lcz1) = w2._raw_bbox(lcap)
    lwall_off = [(bx0 + bx1) / 2.0 - (lbx0 + lbx1) / 2.0,
                 by1 - lby1,
                 (bz0 + bz1) / 2.0 - (lbz0 + lbz1) / 2.0]
    # caps: centre them on the wall ring plan (base cap fw above the floor; lid cap flush with the
    # rim top so it rests over the base walls instead of cutting through them)
    bcap_y = _fold_raw(bcap)["bccap"][0][1]
    lcap_y = _fold_raw(lcap)["lccap"][0][1]
    bcap_off = [(bx0 + bx1) / 2.0 - (bcx0 + bcx1) / 2.0,
                by0 + fw - bcap_y,
                (bz0 + bz1) / 2.0 - (bcz0 + bcz1) / 2.0]
    lcap_local = [(lbx0 + lbx1) / 2.0 - (lcx0 + lcx1) / 2.0,
                  lby1 - lcap_y,
                  (lbz0 + lbz1) / 2.0 - (lcz0 + lcz1) / 2.0]
    lcap_off = [lwall_off[0] + lcap_local[0], lwall_off[1] + lcap_local[1], lwall_off[2] + lcap_local[2]]
    parts = [
        {"id": "base", "root": "bw0", "assembled": [0.0, 0.0, 0.0]},
        {"id": "bcap", "root": "bcfoot", "assembled": bcap_off},
        {"id": "lid", "root": "lw0", "assembled": lwall_off},
        {"id": "lcap", "root": "lcfoot", "assembled": lcap_off},
    ]
    return {"faces": faces, "holes": [], "extra_folds": [], "model_parts": parts}


# ---------------------------------------------------------------- 20. pentagon box


def _build_pentagon_box(L, W, H, t):
    return g._build_ngon(L, W, H, t, 5, math.cos(math.pi / 5.0))


# ---------------------------------------------------------------- 22. PDQ display


def _build_pdq_display(L, W, H, t):
    Lm, Wm = L + t, W + t
    hb = H + t
    hh = max(20.0, 0.42 * hb)
    hf = max(8.0, min(0.35 * H, H - 2.0)) + t
    faces = []
    faces.append(_f("base", "BASE PANEL", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -hb, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT LIP", _rect(0, Wm, Lm, Wm + hf), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("left", "SIDE WALL", [(0, 0), (-hb, 0), (-hf, Wm), (0, Wm)], parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", [(Lm, 0), (Lm + hb, 0), (Lm + hf, Wm), (Lm, Wm)], parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # corner glue tabs bond the display walls to the back wall / low front lip
    faces += _corner_glue_tabs("", 0.0, 0.0, Lm, Wm, hb, hf, 90.0, t)
    # shaped die-cut header continuing the back wall
    rc = min(18.0, hh * 0.35, Lm * 0.1)
    sh = min(hh * 0.22, Lm * 0.06)
    hdr = [(0.0, -hb), (Lm, -hb), (Lm, -hb - hh + rc)]
    for k in range(1, 5):
        ang = 0.0 + (math.pi / 2) * k / 4
        hdr.append((Lm - rc + rc * math.cos(ang), -hb - hh + rc - rc * math.sin(ang)))
    # gentle dip in the top edge
    hdr.append((Lm / 2.0 + Lm * 0.18, -hb - hh + sh * 0.4))
    hdr.append((Lm / 2.0, -hb - hh + sh))
    hdr.append((Lm / 2.0 - Lm * 0.18, -hb - hh + sh * 0.4))
    for k in range(1, 5):
        ang = math.pi / 2 + (math.pi / 2) * k / 4
        hdr.append((rc + rc * math.cos(ang), -hb - hh + rc - rc * math.sin(ang)))
    hdr.append((0.0, -hb - hh + rc))
    faces.append(_f("header", "HEADER", hdr, parent="back", hinge=((0, -hb), (Lm, -hb)), angle=0.0))
    faces[2]["print"] = True
    # euro hanging slot in the header
    holes = []
    sw = min(Lm * 0.26, 46.0)
    shh = min(9.0, hh * 0.2)
    holes.append({"points": _stadium(Lm / 2.0, -hb - hh * 0.66, sw, shh, n=8), "face": "header", "kind": "hang"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# ---------------------------------------------------------------- 23. hang-card blister


def _build_hang_card_blister(L, W, H, t):
    Lm, Wm = L + t, W + t
    gap = _gap(t)
    hdr = max(18.0, min(H, 0.42 * Wm))
    rc = min(hdr * 0.5, Lm * 0.16)
    fl = max(16.0, 0.24 * Wm)
    # rounded-top hang card
    card = [(0.0, Wm), (0.0, rc)]
    for k in range(0, 6):
        ang = math.pi + (math.pi / 2) * k / 5
        card.append((rc + rc * math.cos(ang), rc + rc * math.sin(ang)))
    for k in range(0, 6):
        ang = 1.5 * math.pi + (math.pi / 2) * k / 5
        card.append((Lm - rc + rc * math.cos(ang), rc + rc * math.sin(ang)))
    card.append((Lm, Wm))
    # draw top edge right-to-left? fix orientation to positive area
    if g.poly_area(card) < 0:
        card = list(reversed(card))
    faces = []
    faces.append(_f("card", "HANG CARD", card, print=True))
    faces.append(_f("flap", "FOLD-OVER FLAP", _rect(0, Wm, Lm, Wm + fl), parent="card",
                    hinge=((0, Wm), (Lm, Wm)), angle=180.0, nudge=(0.0, 0.0, gap)))
    holes = []
    esw = min(Lm * 0.24, 34.0)
    esh = min(8.0, hdr * 0.3)
    holes.append({"points": _stadium(Lm / 2.0, rc + hdr * 0.28, esw, esh, n=8), "face": "card", "kind": "hang"})
    # large blister window
    ww = Lm * 0.56
    wh = Wm * 0.34
    wcy = rc + hdr * 0.35 + (Wm - fl - rc - hdr * 0.35) * 0.42
    holes.append({"points": _rrect(Lm / 2.0 - ww / 2.0, wcy - wh / 2.0, Lm / 2.0 + ww / 2.0, wcy + wh / 2.0,
                                   min(10.0, wh * 0.2), n=4), "face": "card", "kind": "window"})
    extra = [{"points": [[2.0, Wm * 0.72], [Lm - 2.0, Wm * 0.72]], "kind": "crease"}]
    return {"faces": faces, "holes": holes, "extra_folds": extra}


# ---------------------------------------------------------------- 24. five-panel folder


def _build_five_panel_folder(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    gp = min(16.0, max(10.0, 0.12 * Wm))
    # panels around the cross-section: bottom W, back L, top W, front L, then the glue panel
    x = [0.0, Wm, Wm + Lm, 2 * Wm + Lm, 2 * Wm + 2 * Lm]
    x5 = x[4] + gp
    ids = ["bottom", "back", "top", "front"]
    labels = ["BOTTOM", "BACK", "TOP", "FRONT"]
    faces = []
    for i in range(4):
        faces.append(_f(ids[i], labels[i], _rect(x[i], 0, x[i + 1], Hm), parent=ids[i - 1] if i else None,
                        hinge=((x[i], 0), (x[i], Hm)) if i else None, angle=90.0))
    tp = min(4.0, Hm * 0.06)
    faces.append(_f("glue", "GLUE", [(x[4], 0), (x5, tp), (x5 - 3.0, Hm - tp), (x[4], Hm)],
                    parent="front", hinge=((x[4], 0), (x[4], Hm)), angle=90.0, small=True,
                    nudge=(0.0, 0.0, t + 0.1)))   # one board thickness inside the front panel
    # partial end flaps on the bottom and top panels (meet in the middle of each end)
    de = 0.48 * Lm
    for pid, xa, xb in (("bottom", x[0], x[1]), ("top", x[2], x[3])):
        faces.append(_f("endt_" + pid, "END FLAP", _rect(xa, -de, xb, 0), parent=pid,
                        hinge=((xa, 0), (xb, 0)), angle=90.0, small=False))
        faces.append(_f("endb_" + pid, "END FLAP", _rect(xa, Hm, xb, Hm + de), parent=pid,
                        hinge=((xa, Hm), (xb, Hm)), angle=90.0, small=False))
    faces[2]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 25. full-overlap RSC


def _build_full_overlap_rsc(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gwidth = min(35.0, max(18.0, 0.35 * Wm))
    gap = _gap(t)
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    x5 = x[4] + gwidth
    ch = min(6.0, gwidth * 0.3, Hm * 0.1)
    ids = ["p1", "p2", "p3", "p4"]
    labels = ["FRONT (L)", "SIDE (W)", "BACK (L)", "SIDE (W)"]
    faces = []
    for i in range(4):
        faces.append(_f(ids[i], labels[i], _rect(x[i], 0, x[i + 1], Hm), parent=ids[i - 1] if i else None,
                        hinge=((x[i], 0), (x[i], Hm)) if i else None, angle=90.0))
    tr = max(1.2, gap * 2.0)
    faces.append(_f("glue", "GLUE", [(x[4], tr), (x5, tr + ch), (x5, Hm - ch - tr), (x[4], Hm - tr)],
                    parent="p4", hinge=((x[4], tr), (x[4], Hm - tr)), angle=90.0, small=True,
                    nudge=(0.0, 0.0, t + 0.1)))   # one board thickness inside the front panel
    tl = max(3.0, Wm - 1.0)     # outer flaps: full depth, both overlap each other
    tw = max(3.0, L / 2.0 - 1.5)  # inner side flaps: standard half
    for i in range(4):
        side_flap = (i % 2 == 1)
        fl = tw if side_flap else tl
        faces.append(_f("tf%d" % (i + 1), "TOP FLAP", _rect(x[i], -fl, x[i + 1], 0), parent=ids[i],
                        hinge=((x[i], 0), (x[i + 1], 0)), angle=90.0, small=True,
                        nudge=(0.0, -0.5 * gap if side_flap else (0.5 * gap if i == 0 else 0.5 * gap + 0.8), 0.0)))
        faces.append(_f("bf%d" % (i + 1), "BOTTOM FLAP", _rect(x[i], Hm, x[i + 1], Hm + fl), parent=ids[i],
                        hinge=((x[i], Hm), (x[i + 1], Hm)), angle=90.0, small=True,
                        nudge=(0.0, 0.5 * gap if side_flap else (-0.5 * gap if i == 0 else -0.5 * gap - 0.8), 0.0)))
    faces[0]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 26. octabin bulk bin


def _build_octabin_bin(L, W, H, t):
    R = (L + t) / 2.0
    h = H + t
    faces = g._ngon_part(0.0, 0.0, R, h, t, 90.0, 45.0, "main", "", n=8)
    # two opposite walls get carry handles
    holes = []
    by_id = {f["id"]: f for f in faces}
    for wid in ("wall1", "wall5"):
        f = by_id.get(wid)
        if not f:
            continue
        x0, y0, x1, y1 = g.poly_bbox(f["poly"])
        cx, cy = g.poly_centroid(f["poly"])
        rx = max(10.0, min(46.0, (x1 - x0) * 0.32))
        ry = max(6.0, min(13.0, (y1 - y0) * 0.16))
        loop = ellipse = _ellipse(cx, cy + (y1 - y0) * 0.22, rx, ry, n=18)
        try:
            fit = g._fit_loop_in_poly(lambda k, cx=cx, cy=cy, rx=rx, ry=ry: _ellipse(cx, cy + (y1 - y0) * 0.22, rx * k, ry * k, n=18),
                                      f["poly"], margin=3.0)
        except Exception:
            fit = None
        if fit is not None:
            holes.append({"points": fit, "face": wid, "kind": "handle"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# ---------------------------------------------------------------- 27. gravity dispenser


def _build_dispenser_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    gwidth = min(16.0, max(10.0, 0.12 * Wm))
    # front panel with a U-shaped lower scoop cutout
    cut_w = 0.62 * Lm
    cut_h = 0.56 * Hm
    cx0 = (Lm - cut_w) / 2.0
    cx1 = cx0 + cut_w
    rc = min(10.0, cut_w * 0.12)
    front = [(0.0, 0.0), (Lm, 0.0), (Lm, Hm), (cx1, Hm), (cx1, cut_h + rc)]
    for k in range(1, 5):
        ang = 0.0 + (math.pi / 2) * k / 4
        front.append((cx1 - rc + rc * math.cos(ang), cut_h + rc - rc * math.sin(ang)))
    front.append((cx0, cut_h + rc - rc))  # dummy replaced below
    front = front[:-1]
    # left inner corner
    front.append((cx0 + rc - rc, cut_h + rc))
    for k in range(1, 5):
        ang = math.pi / 2 + (math.pi / 2) * k / 4 * 1.0
        front.append((cx0 + rc + rc * math.cos(ang), cut_h + rc - rc * math.sin(ang)))
    front += [(cx0, Hm), (0.0, Hm)]
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    ids = ["front", "side_l", "back", "side_r"]
    labels = ["FRONT", "SIDE", "BACK", "SIDE"]
    faces = []
    for i in range(4):
        if i == 0:
            faces.append(_f("front", "FRONT", front, print=True))
        else:
            faces.append(_f(ids[i], labels[i], _rect(x[i], 0, x[i + 1], Hm), parent=ids[i - 1],
                            hinge=((x[i], 0), (x[i], Hm)), angle=90.0))
    gp_poly = [(x[4], 0), (x[4] + gwidth, min(4.0, Hm * 0.06)), (x[4] + gwidth - 3.0, Hm - min(4.0, Hm * 0.06)), (x[4], Hm)]
    faces.append(_f("glue", "GLUE", gp_poly, parent="side_r", hinge=((x[4], 0), (x[4], Hm)), angle=90.0,
                    small=True, nudge=(0.0, 0.0, gap)))
    # two top flaps meeting over the top (front + back panels)
    dt = Wm / 2.0 - 0.2
    faces.append(_f("top_front", "TOP FLAP", _rect(0, -dt, Lm, 0), parent="front",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("top_back", "TOP FLAP", _rect(x[2], -dt, x[3], 0), parent="back",
                    hinge=((x[2], 0), (x[3], 0)), angle=90.0, nudge=(0.0, 0.0, gap)))
    # base closes from the back panel's bottom edge
    faces.append(_f("base", "BASE", _rect(x[2], Hm, x[2] + Lm, Hm + Wm), parent="back",
                    hinge=((x[2], Hm), (x[3], Hm)), angle=90.0))
    # handcrafted windows (2026-12-25): the auto choreography left top_back flat at fold = 0.5,
    # coplanar with its already-folded parent back wall (60.6 mm² coincide). Start it early.
    wins = {"side_l": (0.06, 0.28), "back": (0.13, 0.35), "side_r": (0.20, 0.42),
            "glue": (0.27, 0.49), "top_back": (0.26, 0.44), "top_front": (0.32, 0.50),
            "base": (0.44, 0.66)}
    for fc in faces:
        w = wins.get(fc["id"])
        if w:
            fc["fold_s"], fc["fold_e"] = w
    faces[0]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": []}


# ---------------------------------------------------------------- 28. tall hex tube


def _build_hex_tube_tall(L, W, H, t):
    s = (L + t) / 2.0      # hexagon side (L = across corners)
    Hm = H + t
    gap = _gap(t)
    gwidth = min(14.0, max(8.0, 0.22 * s))
    x = [i * s for i in range(7)]
    faces = []
    for i in range(6):
        faces.append(_f("p%d" % (i + 1), "WALL %d" % (i + 1), _rect(x[i], 0, x[i + 1], Hm),
                        parent=("p%d" % i) if i > 0 else None,
                        hinge=((x[i], 0), (x[i], Hm)) if i > 0 else None, angle=60.0))
    faces.append(_f("glue", "GLUE", _rect(x[6], 0, x[6] + gwidth, Hm), parent="p6",
                    hinge=((x[6], 0), (x[6], Hm)), angle=60.0, small=True, nudge=(0.0, 0.0, gap)))
    alt = s * math.sqrt(3) / 2.0
    # hexagon end cap hinged on the first panel's top edge
    hex_top = [(0.0, 0.0), (s, 0.0), (1.5 * s, -alt), (s, -2 * alt), (0.0, -2 * alt), (-0.5 * s, -alt)]
    faces.append(_f("end_top", "HEX END", hex_top, parent="p1", hinge=((0.0, 0.0), (s, 0.0)), angle=90.0))
    # hexagon end cap hinged on the opposite panel's bottom edge
    bx = x[2]
    hex_bot = [(bx, Hm), (bx + s, Hm), (bx + 1.5 * s, Hm + alt), (bx + s, Hm + 2 * alt),
               (bx, Hm + 2 * alt), (bx - 0.5 * s, Hm + alt)]
    faces.append(_f("end_bot", "HEX END", hex_bot, parent="p3", hinge=((bx, Hm), (bx + s, Hm)), angle=90.0))
    faces[0]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== metadata

def _mk(name, code, category, sub, blurb, default, board, labels, presets, formulas, uses, **kw):
    d = {"name": name, "code": code, "category": category, "sub": sub, "blurb": blurb,
         "default": default, "board": board, "labels": labels, "presets": presets,
         "formulas": formulas, "uses": uses}
    d.update(kw)
    return d


L3 = lambda a, b, c: {"L": a, "W": b, "H": c}

SPECS = {
    "burger-clamshell": _mk(
        "Burger Clamshell", "Hinged clamshell", "food",
        "Hinged two-shell clamshell · front lock tab",
        "Fast-food clamshell: a base tray with four walls, a lid hinged on the back wall and a centred trapezoid lock tab that tucks down outside the front wall.",
        L3(120, 110, 40), "fc350",
        {"L": "Length", "W": "Width", "H": "Shell depth (each half)"},
        [(120, 110, 40), (140, 120, 45), (100, 90, 32), (160, 130, 50)],
        [("Base & lid", "(L + t) × (W + t)"), ("Shell depth", "H + t per half (closed box ≈ 2·H + 2t)"),
         ("Lid hinge", "back wall top edge"), ("Lock tab", "0.52·L wide trapezoid, folds outside the front wall")],
        "Burgers, toasties, fried chicken boxes, takeaway meal clamshells."),
    "fries-scoop": _mk(
        "French Fry Scoop", "Open scoop carton", "food",
        "Open-top flared scoop · curved front lip",
        "Open-top takeaway fry scoop with a tall back wall, sloped side walls and a curved, dipped front lip so the fries sit proud of the carton.",
        L3(100, 60, 140), "fc350",
        {"L": "Width (front)", "W": "Depth (base)", "H": "Back wall height"},
        [(100, 60, 140), (120, 70, 160), (80, 50, 110), (140, 80, 180)],
        [("Base", "(L + t) × (W + t)"), ("Back wall", "(L + t) × (H + t)"),
         ("Front scoop lip", "curved dip, height ≈ 0.42·(H + t)"), ("Side walls", "trapezoid from H + t at the back to the lip at the front")],
        "French fries, churros, fried snacks, popcorn cones, street food."),
    "cup-sleeve": _mk(
        "Takeaway Cup Sleeve", "Tapered ring", "food",
        "Curved tapered wrap · interlocking glue tab",
        "A tapered coffee-cup jacket formed from twelve flat panels that curl into a truncated cone with a glue seam — the exact taper of the cup, not a straight tube.",
        L3(90, 62, 55), "fc350",
        {"L": "Top diameter", "W": "Bottom diameter", "H": "Sleeve height"},
        [(90, 62, 55), (100, 70, 60), (80, 56, 50), (110, 76, 65)],
        [("Blank", "12 faceted trapezoid panels unfolded from the cone"), ("Top rim", "regular 12-gon Ø L + t"),
         ("Bottom rim", "regular 12-gon Ø W + t"), ("Glue tab", "folds onto the first panel, lifted one board layer")],
        "Coffee cups, hot drinks, ice cream cups, boba sleeves, jar sleeves."),
    "noodle-takeout": _mk(
        "Noodle Takeout Pail", "Fold-top pail", "food",
        "Tapered Asian takeout pail · fold-in top flaps",
        "Classic tapered takeout pail: four flared walls with a full base flap and two overlapping fold-in top flaps that lock the noodles in without glue.",
        L3(150, 105, 120), "fc350",
        {"L": "Top length", "W": "Top width", "H": "Height"},
        [(150, 105, 120), (130, 95, 100), (170, 115, 135), (190, 130, 150)],
        [("Taper", "bottom rim = 0.72 × top rim"), ("Walls", "4 trapezoid panels unfolded from the tapered box"),
         ("Base flap", "covers the whole bottom, folds 90° inside"), ("Top flaps", "2 overlapping flaps from front and back walls")],
        "Chinese noodles, rice bowls, poke, salads, takeaway meal pails."),
    "cake-slice-box": _mk(
        "Cake Slice Wedge Box", "Triangular wedge box", "food",
        "Triangular single-slice box · flat wedge lid",
        "A single-slice cake wedge: triangular base, vertical back wall and two slanted side walls, closed by a matching triangular lid hinged on the back wall.",
        L3(120, 100, 80), "fc350",
        {"L": "Slice length (back to tip)", "W": "Back width", "H": "Height"},
        [(120, 100, 80), (140, 120, 90), (100, 85, 70), (160, 140, 100)],
        [("Base & lid", "isosceles triangle W + t × L + t"), ("Back wall", "(W + t) × (H + t)"),
         ("Side walls ×2", "slanted quads rising (H + t)"), ("Lid hinge", "back wall top edge")],
        "Cake slices, pies, quiche, cheesecake wedges, sandwich wedges."),
    "bottle-carrier-4": _mk(
        "4-Pack Bottle Carrier", "Open carrier tray", "food",
        "Open 4-bottle crate · centre divider + handle",
        "Open-top 4-pack carrier: low outer tray with a separate cross-divided insert that makes four bottle cells and a tall centre handle wall with a finger slot.",
        L3(130, 110, 190), "eflute",
        {"L": "Length", "W": "Width", "H": "Handle height"},
        [(130, 110, 190), (120, 105, 175), (140, 120, 200), (110, 100, 165)],
        [("Outer tray", "(L + t) × (W + t), walls 0.46·(H + t)"), ("Handle divider", "foot strip + wall, total height H + t incl. raised handle tab (0.36·(H+t)) + finger slot, length L − 1"),
         ("Cross dividers ×2", "front + back halves butting the handle wall: height 0.46·(H + t), length W/2 − 1.25"), ("Cells", "2 × 2 grid")],
        "Beer and cider 4-packs, soda bottles, craft drinks, tasting sets."),
    "bottle-carrier-6": _mk(
        "6-Pack Bottle Carrier", "Open carrier tray", "food",
        "Open 6-bottle crate · twin-row cells + handle",
        "Open-top 6-pack carrier: low outer tray with one lengthwise handle divider and two cross walls forming six twin-row bottle cells.",
        L3(200, 110, 190), "eflute",
        {"L": "Length", "W": "Width", "H": "Handle height"},
        [(200, 110, 190), (190, 105, 180), (210, 120, 200), (180, 100, 170)],
        [("Outer tray", "(L + t) × (W + t), walls 0.46·(H + t)"), ("Divider insert", "handle wall + 2 cross walls on foot strips"),
         ("Handle wall", "raised centre handle with finger slot"), ("Cells", "3 × 2 grid (twin rows)")],
        "Beer and soda 6-packs, bottled water, RTD cans, party packs."),
    "paper-bag": _mk(
        "Gusseted Paper Bag", "Retail shopping bag", "apparel",
        "Gusseted shopping bag · folded cuff + handle slots",
        "Classic retail paper bag: front, gusseted sides and back, a turn-in cuff at the top, die-cut carry handle slots and four layered bottom flaps.",
        L3(220, 100, 300), "fc350",
        {"L": "Bag width", "W": "Gusset depth", "H": "Bag height"},
        [(220, 100, 300), (260, 120, 340), (180, 80, 250), (300, 140, 380)],
        [("Body", "front / gusset / back / gusset panels + glue seam"), ("Top cuff", "front & back turn-in flaps, 0.42·(W + t)"),
         ("Bottom", "4 flaps on two layers (gusset flaps below)"), ("Handles", "die-cut stadium slots on front & back")],
        "Clothing and gift shopping bags, bakery bags, boutique retail."),
    "tote-box": _mk(
        "Carry Tote Box", "Tapered tote", "gift",
        "Tapered favour tote · curved carry handles",
        "A tapered gift tote: four flared walls, a base flap and tall rounded handles with oval carry slots rising above the front and back rims.",
        L3(180, 120, 150), "fc350",
        {"L": "Top length", "W": "Top width", "H": "Body height"},
        [(180, 120, 150), (200, 140, 170), (150, 100, 130), (220, 150, 190)],
        [("Taper", "bottom rim = 0.80 × top rim"), ("Walls", "4 trapezoid panels unfolded from the tapered box"),
         ("Handles ×2", "front & back wall extensions with oval carry slots"), ("Base", "full base flap folded 90° inside")],
        "Favour totes, gift bags, pastry totes, promotional gift packs."),
    "pyramid-box": _mk(
        "Pyramid Favour Box", "Pyramid box", "gift",
        "4-sided pyramid · apex meets at a point",
        "A square-based pyramid favour box: four triangular walls fold up from the square base and meet at a single apex — perfect for a ribbon wrap.",
        L3(90, 90, 110), "fc350",
        {"L": "Base side", "W": "Base side (derived square)", "H": "Pyramid height"},
        [(90, 90, 110), (80, 80, 95), (100, 100, 120), (70, 70, 85)],
        [("Base", "(L + t) square"), ("Walls ×4", "isosceles triangles, altitude √(H² + (L/2)²)"),
         ("Fold angle", "180° − atan(H / (L/2)) so all four apexes meet"), ("Height", "H + t")],
        "Wedding favours, chocolates, party treats, small gift pyramids."),
    "stand-up-pouch": _mk(
        "Stand-Up Pouch", "Doyen pouch", "ecommerce",
        "Gusseted stand-up pouch · tear notches + zip line",
        "Doyen-style stand-up pouch: front, bottom gusset and back panels fold into a standing pouch with tear notches, a zip-line perforation and a centre gusset crease.",
        L3(110, 40, 180), "fc350",
        {"L": "Pouch width", "W": "Bottom gusset depth", "H": "Pouch height"},
        [(110, 40, 180), (100, 35, 160), (120, 45, 200), (90, 32, 140)],
        [("Blank", "front + gusset + back in one column"), ("Gusset fold", "90° + 90° U-fold makes the standing base"),
         ("Zip line", "perforation 13 % below the top edge"), ("Tear notches", "V-notches on both side edges at the top")],
        "Coffee and tea bags, snacks, protein powder, pet treats, stand-up refill packs."),
    "rigid-envelope": _mk(
        "Rigid Document Mailer", "Rigid envelope", "ecommerce",
        "Flat rigid mailer · peel-seal flap + tear strip",
        "A flat rigid document mailer: double-thickness front and back panels with side glue strips, a wide chamfered peel-seal flap and a perforated tear strip.",
        L3(350, 250, 60), "eflute",
        {"L": "Length", "W": "Width", "H": "Peel-seal flap depth"},
        [(350, 250, 60), (420, 297, 70), (260, 180, 48), (310, 220, 55)],
        [("Front & back", "(L + t) × (W + t) folded 180° over each other"), ("Glue strips ×2", "0.05·min(L,W) at top & bottom"),
         ("Peel-seal flap", "H + t deep with chamfered corners"), ("Tear strip", "two parallel perforations across the flap")],
        "Certificates, contracts, photo prints, books, flat rigid e-commerce sends."),
    "vinyl-lp-mailer": _mk(
        "Vinyl LP Mailer", "Wrap mailer", "ecommerce",
        "Wide flat wrap mailer · scored bumper wings",
        "Record mailer: a wide shallow tray with a full wrap-over lid, a front skirt and scored side bumper wings that fold down over the side walls to protect the sleeve corners.",
        L3(335, 335, 25), "eflute",
        {"L": "Length", "W": "Width", "H": "Wall height (corner depth)"},
        [(335, 335, 25), (350, 350, 30), (330, 330, 22), (360, 360, 35)],
        [("Base", "(L + t) × (W + t)"), ("Walls ×4", "(H + t)"), ("Wrap lid", "(L + t) × (W + t), hinged on the back wall"),
         ("Bumper wings ×2", "0.46·(H + t) deep, hang outside the side walls"), ("Front skirt", "0.52·(H + t) deep")],
        "12-inch vinyl records, LP sleeves, framed prints, art books, flat electronics."),
    "cd-sleeve": _mk(
        "CD Pocket Sleeve", "Paper pocket", "ecommerce",
        "Square pocket sleeve · thumb cutout + glue ears",
        "A square paper CD sleeve: front and back panels joined on the spine with top and bottom glue ears and a semicircular thumb cutout on the open edge.",
        L3(127, 127, 20), "fc350",
        {"L": "Sleeve width", "W": "Sleeve height", "H": "Glue ear depth (8–24 mm)"},
        [(127, 127, 20), (127, 127, 22), (140, 125, 20), (120, 120, 20)],
        [("Front & back", "(L + t) × (W + t)"), ("Thumb cutout", "semicircle Ø 0.34·(W + t) on the open edge"),
         ("Glue ears ×2", "H clamped 8–24 mm, folded 180° inside")],
        "CDs, DVDs, promo discs, cards, small flat samples, gift vouchers."),
    "book-fold-mailer": _mk(
        "Book-Fold Cross Mailer", "Cross-wrap mailer", "ecommerce",
        "Cross blank · 4 overlapping wrap flaps",
        "Book mailer from a cross-shaped blank: four walls rise from the base and four top flaps fold over each other (side flaps below, variable-depth front/back flaps above) to wrap the book tight.",
        L3(260, 200, 40), "eflute",
        {"L": "Length", "W": "Width", "H": "Depth (spine thickness)"},
        [(260, 200, 40), (300, 230, 50), (220, 170, 30), (350, 260, 60)],
        [("Base", "(L + t) × (W + t)"), ("Walls ×4", "(H + t)"), ("Side top flaps", "0.5·(L + t) deep, first layer"),
         ("Front/back top flaps", "0.5·(W + t) + overlap, stacked above on layers 2 and 3")],
        "Books, boxed sets, journals, prints, board games, flat e-commerce goods."),
    "triangular-mailer": _mk(
        "Triangular Poster Tube Box", "Triangular tube", "shipping",
        "Triangular prism · anti-roll · end caps",
        "A triangular-section poster tube: three panels roll into a rigid triangular prism that never rolls off a sorting table, closed with triangular end caps at both ends.",
        L3(70, 61, 600), "bflute",
        {"L": "Triangle side", "W": "Triangle height (derived)", "H": "Tube length"},
        [(70, 61, 600), (60, 52, 500), (80, 69, 700), (50, 43, 450)],
        [("Panels ×3", "(L + t) × (H + t), folded 120° into a triangle"), ("End caps ×2", "equilateral triangles, altitude √3/2·(L + t)"),
         ("Anti-roll", "triangle section rests on a flat face, cannot roll")],
        "Posters, plans, drawings, fabrics, rods, glass tubes, rolled prints."),
    "magnetic-book-box": _mk(
        "Magnetic Book Box", "Book-style rigid box", "gift",
        "Hinged spine cover · front magnetic flap",
        "A book-style rigid box: tray walls on four sides, a cover hinged on the spine wall that folds over the top, and a front flap with magnet dots that closes over the front wall.",
        L3(200, 150, 45), "fc350",
        {"L": "Length", "W": "Width", "H": "Wall height"},
        [(200, 150, 45), (240, 180, 55), (160, 120, 35), (280, 200, 65)],
        [("Tray", "(L + t) × (W + t), walls (H + t)"), ("Cover", "hinged on the spine (left) wall top edge"),
         ("Magnetic flap", "0.5·(H + t) deep, hangs outside the front wall"), ("Magnets", "2 die-cut dots on the flap")],
        "Luxury kits, watches, cosmetics sets, books, corporate gifts, presentation boxes."),
    "shoulder-neck-box": _mk(
        "Shoulder Neck Rigid Box", "3-part telescope", "gift",
        "Base tray + stepped neck collar + tall lid",
        "Three-part luxury telescoping box: a base tray, an inset collar tray that rises above it as a stepped shoulder (neck), and a tall outer lid shell that covers the collar.",
        L3(200, 150, 120), "fc350",
        {"L": "Inner length", "W": "Inner width", "H": "Total height"},
        [(200, 150, 120), (240, 180, 140), (160, 120, 95), (260, 200, 160)],
        [("Base tray", "(L + t) × (W + t), walls 0.50·(H + t)"), ("Neck collar", "inset 0.6 mm, wall height 0.97·(H + t)"),
         ("Lid shell", "cap + skirt 0.30·(H + t), cap at 0.50·H above the collar"), ("Parts", "3 separate blanks on one sheet")],
        "Perfume and cosmetics rigid boxes, jewellery, high-end gifting, liquor."),
    "heart-box": _mk(
        "Heart Gift Box", "Heart tray + lid", "gift",
        "Heart-shaped lid & base · parametric curves",
        "Heart-shaped two-piece gift box: a parametric heart tray with walls around the lobes and a matching enlarged lid with a hanging skirt.",
        L3(160, 145, 70), "fc350",
        {"L": "Heart width", "W": "Heart height", "H": "Inner height"},
        [(160, 145, 70), (200, 181, 85), (130, 118, 55), (240, 218, 100)],
        [("Outline", "parametric heart curve (16 sin³t, 13 cos t − 5 cos2t − 2 cos3t − cos4t)"),
         ("Base tray", "heart panel + walls along the convex hull edges, height H + t"),
         ("Lid", "enlarged heart panel + hanging skirt 0.48·(H + t) on the hull edges")],
        "Valentine's chocolates, jewellery, wedding favours, Mother's Day gifts."),
    "pentagon-box": _mk(
        "Pentagon Gift Box", "Pent tray + lid", "gift",
        "Five-sided lid & base · premium gifting",
        "Regular pentagonal tray and lid: five walls each, 72° glue tabs on every edge and a calculated lid clearance. One across-corners dimension drives the across-flats size.",
        L3(140, 113, 60), "fc350",
        {"L": "Across corners (inner diameter)", "W": "Across flats (derived)", "H": "Inner height"},
        [(140, 113, 60), (180, 146, 70), (110, 89, 45), (200, 162, 80)],
        [("Side length", "across corners / 2"), ("Across flats", "cos(36°) × across corners = 0.8090·L"),
         ("Base tray", "regular pentagon, five walls of height H + t"), ("Glue tabs ×5", "72° wedge tabs"), ("Lid", "cleared by 0.8 mm, skirt 0.5·H")],
        "Pentagon gift sets, chocolates, candles, anniversary favours, tea tins."),
    "cone-box": _mk(
        "Cone Treat Wrap", "Cone wrap", "gift",
        "Tapered cone wrap · sector-style lock tab",
        "A tall tapered cone wrap for bouquets and treats: twelve faceted panels unfold like a circular sector and roll into a cone with a lock tab at the seam.",
        L3(110, 20, 200), "fc350",
        {"L": "Top opening diameter", "W": "Tip diameter (8–55 mm)", "H": "Height"},
        [(110, 20, 200), (100, 20, 180), (130, 22, 230), (90, 20, 150)],
        [("Blank", "12 faceted trapezoids unfolded from the cone (sector-style)"), ("Top rim", "regular 12-gon Ø L + t"),
         ("Tip rim", "regular 12-gon Ø W (clamped)" ), ("Lock tab", "glue tab folded onto the first panel")],
        "Flower bouquets, candy and popcorn cones, dried flowers, gift cones, snack cones."),
    "pdq-display": _mk(
        "PDQ Counter Display", "PDQ tray + header", "display",
        "Sloped counter tray · tall die-cut header",
        "Retail counter PDQ: a sloped open tray with a low front lip and sloped sides, a tall shaped header backboard continuing the back wall and a euro hanging slot.",
        L3(200, 150, 260), "eflute",
        {"L": "Base length", "W": "Base width", "H": "Back wall height"},
        [(200, 150, 260), (250, 180, 300), (160, 120, 220), (300, 200, 280)],
        [("Base", "(L + t) × (W + t)"), ("Back wall", "(L + t) × (H + t)"), ("Header", "0.42·(H + t) tall shaped panel above the back wall"),
         ("Front lip", "0.35·H + t"), ("Side walls ×2", "sloped trapezoid back to front")],
        "Counter-top retail display, snack and candy counters, promo PDQ trays, shelf-ready packs."),
    "hang-card-blister": _mk(
        "Hang Card Blister Pack", "Hang card", "display",
        "Pegboard hang card · euro hole + fold-over zone",
        "Retail hang card: a rounded-top card with a euro peg slot, a large blister window and a bottom fold-over flap, with a scored fold line marking the blister zone.",
        L3(140, 200, 40), "fc350",
        {"L": "Card width", "W": "Card height", "H": "Hang header height"},
        [(140, 200, 40), (120, 180, 35), (160, 220, 45), (100, 150, 30)],
        [("Card", "(L + t) × (W + t) with rounded top corners"), ("Euro slot", "0.24·L × 8 mm stadium at the header top"),
         ("Blister window", "0.56·L × 0.34·W rounded rectangle"), ("Fold-over flap", "0.24·W deep, folds 180° onto the card")],
        "Small hardware, cables and chargers, cosmetics, toys, pegboard impulse items."),
    "five-panel-folder": _mk(
        "Five-Panel Folder", "FEFCO 0410", "shipping",
        "Long wrap-around folder · end dust flaps",
        "Long flat wrap-around folder: five panels roll into a rectangular wrap (bottom, back, top, front and a glue panel) and partial end flaps close both ends.",
        L3(60, 80, 300), "bflute",
        {"L": "Cross-section height (wall)", "W": "Depth (base / top)", "H": "Folder length"},
        [(60, 80, 300), (50, 70, 250), (70, 90, 400), (40, 60, 200)],
        [("Panels", "bottom (W), back (L), top (W), front (L), glue"), ("End flaps", "0.48·(L + t) deep on the bottom and top panels"),
         ("Length", "H + t along the tube axis")],
        "Flat electronics, framed prints, books, apparel wrap packs, shelf trays."),
    "full-overlap-rsc": _mk(
        "Full-Overlap RSC", "FEFCO 0203", "shipping",
        "Full-overlap slotted carton · double-thick top/bottom",
        "Full-overlap slotted carton: outer top and bottom flaps run the full depth of the carton so both layers overlap completely over the inner flaps — extra strength for heavy goods.",
        L3(300, 200, 150), "bflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(300, 200, 150), (400, 300, 250), (250, 180, 120), (500, 350, 300)],
        [("Panels ×4", "(L + t), (W + t), (L + t), (W + t)"), ("Outer flaps", "full depth (W + t − 1), both overlap each other"),
         ("Inner flaps", "standard half (L/2)"), ("Layers", "inner flaps, outer 1, outer 2 stacked apart")],
        "Heavy e-commerce shipments, electronics, glassware, books, export cartons."),
    "octabin-bin": _mk(
        "Octagonal Bulk Bin", "Octabin floor bin", "shipping",
        "Open-top octagonal bulk bin · carry handles",
        "Open-top heavy-duty octagonal bulk bin: eight tall walls with 45° corner glue tabs and die-cut carry handles on opposing walls, with no lid so product fills from the top.",
        L3(600, 554, 700), "bflute",
        {"L": "Across corners (inner diameter)", "W": "Across flats (derived)", "H": "Wall height"},
        [(600, 554, 700), (500, 462, 600), (700, 646, 800), (450, 415, 500)],
        [("Side length", "across corners / 2"), ("Across flats", "cos(22.5°) × across corners = 0.9239·L"),
         ("Walls ×8", "height H + t, 45° glue tabs"), ("Handles ×2", "oval hand holes on opposing walls"), ("Top", "open — no lid or top flaps")],
        "Bulk food, produce, waste and recycling dump bins, industrial parts bins."),
    "dispenser-box": _mk(
        "Gravity Dispenser Box", "Counter dispenser", "display",
        "Tall gravity-feed carton · lower scoop cutout",
        "Tall gravity-feed counter dispenser: a carton with a U-shaped cut-out door at the bottom front so product slides forward to be scooped out, closed at the top and base with flaps.",
        L3(160, 130, 320), "eflute",
        {"L": "Length (front)", "W": "Depth", "H": "Height"},
        [(160, 130, 320), (140, 110, 280), (180, 150, 360), (120, 100, 240)],
        [("Front", "(L + t) × (H + t) with a 0.62·L × 0.56·H scoop door"), ("Panels ×4", "front, side, back, side + glue"),
         ("Top flaps ×2", "front & back, meeting at the centre"), ("Base flap", "full flap from the back panel")],
        "Candy and snack dispensers, coffee capsules, tea sachets, retail counter gravity feeds."),
    "hex-tube-tall": _mk(
        "Tall Hex Gift Tube", "Hex tube", "gift",
        "Slim hexagonal tube · hex end caps",
        "Tall slim hexagonal gift tube: six narrow walls roll into a hexagonal column with full hexagonal end caps hinged on opposing walls, sized for umbrellas and bottles.",
        L3(90, 78, 260), "fc350",
        {"L": "Across corners (outer diameter)", "W": "Across flats (derived)", "H": "Tube height"},
        [(90, 78, 260), (80, 69, 230), (100, 87, 300), (70, 61, 200)],
        [("Panels ×6", "side = (L + t)/2, folded 60°"), ("End caps ×2", "regular hexagons hinged on opposing walls (top & bottom)"),
         ("Across flats", "√3/2 × across corners = 0.8660·L")],
        "Umbrellas, wine and spirit bottles, bottled condiments, cutlery sets, slim gift tubes."),
}

BUILDERS = {
    "burger-clamshell": _build_burger_clamshell,
    "fries-scoop": _build_fries_scoop,
    "cup-sleeve": _build_cup_sleeve,
    "noodle-takeout": _build_noodle_takeout,
    "cake-slice-box": _build_cake_slice,
    "bottle-carrier-4": _build_bottle_carrier_4,
    "bottle-carrier-6": _build_bottle_carrier_6,
    "paper-bag": _build_paper_bag,
    "tote-box": _build_tote_box,
    "pyramid-box": _build_pyramid,
    "stand-up-pouch": _build_stand_up_pouch,
    "rigid-envelope": _build_rigid_envelope,
    "vinyl-lp-mailer": _build_vinyl_lp_mailer,
    "cd-sleeve": _build_cd_sleeve,
    "book-fold-mailer": _build_book_fold_mailer,
    "triangular-mailer": _build_triangular_mailer,
    "magnetic-book-box": _build_magnetic_book_box,
    "shoulder-neck-box": _build_shoulder_neck,
    "heart-box": _build_heart_box,
    "pentagon-box": _build_pentagon_box,
    "cone-box": _build_cone_box,
    "pdq-display": _build_pdq_display,
    "hang-card-blister": _build_hang_card_blister,
    "five-panel-folder": _build_five_panel_folder,
    "full-overlap-rsc": _build_full_overlap_rsc,
    "octabin-bin": _build_octabin_bin,
    "dispenser-box": _build_dispenser_box,
    "hex-tube-tall": _build_hex_tube_tall,
}

# Structures whose tube height runs along the flat sheet's y axis (3D viewer turns them upright)
TUBE = {
    "cup-sleeve", "noodle-takeout", "paper-bag", "tote-box", "stand-up-pouch",
    "triangular-mailer", "five-panel-folder", "full-overlap-rsc", "dispenser-box", "hex-tube-tall",
    "cone-box", "heart-box",
}

# Derived second dimension (across-corners -> across-flats) and its label
DERIVED = {
    "pentagon-box": (math.cos(math.pi / 5.0), "ACROSS FLATS"),
    "octabin-bin": (math.cos(math.pi / 8.0), "ACROSS FLATS"),
    "hex-tube-tall": (math.sqrt(3) / 2.0, "ACROSS FLATS"),
    "triangular-mailer": (math.sqrt(3) / 2.0, "TRIANGLE HEIGHT"),
    "pyramid-box": (1.0, "BASE SIDE"),
}


def register():
    """Merge the Wave 1 structures into the geometry engine (idempotent)."""
    g.STRUCTURES.update(SPECS)
    g.STRUCTURE_ORDER[:] = list(g.STRUCTURES.keys())
    g._BUILDERS.update(BUILDERS)
    if hasattr(g, "_TUBE_STRUCTURES"):
        g._TUBE_STRUCTURES |= set(TUBE)
    if hasattr(g, "_ACROSS_FLATS_FACTOR"):
        for slug, (fac, dlabel) in DERIVED.items():
            g._ACROSS_FLATS_FACTOR[slug] = fac
            if slug in g.STRUCTURES:
                g.STRUCTURES[slug]["derived_label"] = dlabel


register()
