"""ParcelDie Wave 2 structural expansion: 30 more genuinely distinct packaging structures.

Every builder returns the same result dict the geometry engine expects:
    {"faces": [...], "holes": [...], "extra_folds": [...], (optional) "perf": [...],
     "model_parts": [...], (optional) "tilt_x": degrees}

Wave 0 (17) + Wave 1 (28) = 45 base structures are untouched; this module adds #46-#75:
  Bakery & food         : macaron-sleeve-tray, cupcake-carrier-4, donut-flat-box, popcorn-box,
                          sushi-boat-tray, hotdog-tray, sandwich-wedge, egg-carton-6
  Beverage & tubes      : wine-neck-carrier, beer-can-wrap-4, round-cylinder-tube, oval-tube-box,
                          coffee-bag-gusset
  Cosmetics & retail    : angled-tuck-box, steep-collar-jar-box, header-bag-card, euro-hang-box,
                          tear-away-display-box, trapezoid-cosmetic-box
  Apparel, gift & event : garment-flat-box, bowtie-mailer, petal-top-box, treasure-chest-box,
                          star-box, lantern-gable-box
  Shipping, office & disp: corner-crush-mailer, folder-pocket-a4, magazine-file-holder,
                          counter-easel-stand, bin-divider-tote
"""
from __future__ import annotations

import math

from . import geometry as g
from . import structures_wave1 as w1

_f = w1._f
_gap = w1._gap
_rect = w1._rect
_rrect = w1._rrect
_stadium = w1._stadium
_ellipse = w1._ellipse
_newell = w1._newell
_rounded_outer = w1._rounded_outer
_ngon_pts = w1._ngon_pts
_rect_pts = w1._rect_pts
_ring_specs = w1._ring_specs
_ring_finish = w1._ring_finish
_open_tray = w1._open_tray
_hull_walls = w1._hull_walls
_mk = w1._mk
L3 = w1.L3
_shift_faces = w1._shift_faces


# --------------------------------------------------------------------------- tiny helpers

def _p(pts):
    """Return polygon points in positive-area orientation (y-down clockwise)."""
    pts = [(float(x), float(y)) for x, y in pts]
    if g.poly_area(pts) < 0:
        pts = list(reversed(pts))
    return pts


def _bbox(faces):
    xs, ys = [], []
    for f in faces:
        for x, y in f["poly"]:
            xs.append(x)
            ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


def _tile_after(faces, ref_faces, gap=None, align_top=True):
    """Shift `faces` in flat so they sit to the right of `ref_faces` with a clear gap."""
    rx0, ry0, rx1, ry1 = _bbox(ref_faces)
    fx0, fy0, fx1, fy1 = _bbox(faces)
    if gap is None:
        gap = max(24.0, 0.06 * (rx1 - rx0))
    dx = rx1 + gap - fx0
    dy = (ry0 - fy0) if align_top else 0.0
    _shift_faces(faces, dx, dy)
    return faces


def _raw_centroids(faces):
    """Folded (raw model, s=1) centroid of every face id."""
    raw = w1._fold_raw(faces)
    out = {}
    for fid, pts in raw.items():
        n = len(pts)
        out[fid] = (sum(p[0] for p in pts) / n, sum(p[1] for p in pts) / n, sum(p[2] for p in pts) / n)
    return out, raw


def _raw_bbox(faces):
    raw = w1._fold_raw(faces)
    xs = [p[0] for pts in raw.values() for p in pts]
    ys = [p[1] for pts in raw.values() for p in pts]
    zs = [p[2] for pts in raw.values() for p in pts]
    return (min(xs), min(ys), min(zs)), (max(xs), max(ys), max(zs))


def _flat_centroid(face):
    cx, cy = g.poly_centroid(face["poly"])
    return cx, -cy          # raw model (y up)


def _tuck_face(parent, x0, x1, y_hinge, depth, t, fid="tuck", label="TUCK FLAP", inset_x=0.0):
    """Tuck flap attached along a horizontal hinge at y_hinge, folding into the wall below it."""
    gap = _gap(t)
    pts = _rounded_outer(x0 + inset_x, x1 - inset_x, y_hinge, y_hinge - depth, min(8.0, depth * 0.3, (x1 - x0) * 0.06), n=4)
    # nudge one-and-a-half layer gaps INSIDE the front wall (+y in model space). Lifting along the
    # tuck's own normal pushed it OUTSIDE the wall, so the flap showed as a ghost outline on the
    # outer front face; a tuck belongs tucked inside.
    return _f(fid, label, pts, parent=parent, hinge=((x0 + inset_x, y_hinge), (x1 - inset_x, y_hinge)),
              angle=90.0, nudge=(0.0, gap * 1.5, 0.0))


def _divider_x(prefix, length, height, part):
    """Free-standing divider: foot strip on the floor + vertical wall running along flat x."""
    fw = min(16.0, max(8.0, 0.14 * height))
    faces = [
        _f(prefix + "foot", "FOOT", _rect(0, 0, length, fw), part=part),
        _f(prefix + "wall", "DIVIDER", _rect(0, -height, length, 0), parent=prefix + "foot",
           hinge=((0, 0), (length, 0)), angle=90.0, part=part),
    ]
    return faces


def _divider_y(prefix, depth, height, part):
    """Free-standing divider wall perpendicular to x (runs along flat y)."""
    fw = min(16.0, max(8.0, 0.14 * height))
    faces = [
        _f(prefix + "foot", "FOOT", _rect(0, 0, fw, depth), part=part),
        _f(prefix + "wall", "DIVIDER", _rect(-height, 0, 0, depth), parent=prefix + "foot",
           hinge=((0, 0), (0, depth)), angle=90.0, part=part),
    ]
    return faces


def _rrect_pts(L, W, r, z, n=4):
    pts = g.rounded_rect(-L / 2.0, -W / 2.0, L / 2.0, W / 2.0, r, n=n)
    return [(x, y, z) for x, y in pts]


def _ellipse_pts(rx, ry, z, n=20):
    return [(rx * math.cos(2 * math.pi * i / n), ry * math.sin(2 * math.pi * i / n), z) for i in range(n)]


# =========================================================================== 1. macaron sleeve tray

def _build_macaron_sleeve_tray(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    clr = 1.6
    ht = 0.72 * Hm
    # The sleeve wraps the WHOLE tray with a uniform clr clearance on every side (same assembly
    # rule as tie-belt-sleeve): the tray slides out of the open sleeve ends and never pokes past
    # the sleeve walls, and both parts share one axis / one centre.
    Ls = Lm + 2 * clr
    ws = Wm + 2 * clr
    hs = Hm + 2 * clr

    # ---- sleeve tile (outer wrap tube around the tray, open ends) ----
    sf = []
    sf.append(_f("s_base", "SLEEVE BOTTOM", _rect(0, 0, Ls, ws), part="sleeve"))
    sf.append(_f("s_back", "SLEEVE SIDE", _rect(0, -hs, Ls, 0), parent="s_base",
                 hinge=((0, 0), (Ls, 0)), angle=90.0, part="sleeve"))
    sf.append(_f("s_front", "SLEEVE SIDE", _rect(0, ws, Ls, ws + hs), parent="s_base",
                 hinge=((0, ws), (Ls, ws)), angle=90.0, part="sleeve"))
    sf.append(_f("s_top", "SLEEVE TOP", _rect(0, -hs - ws, Ls, -hs), parent="s_back",
                 hinge=((0, -hs), (Ls, -hs)), angle=90.0, part="sleeve", print=True))
    # glue tab tucked inside the front sleeve wall — 2026-12-27 batch-2 audit: at exactly 90°
    # with an inward nudge the hinge edge sat inside the front wall while closing and cut through
    # it at 55–58 %; a 2° over-fold keeps the tab just inside the wall without crossing it
    inset_x = min(3.5, Ls * 0.08)
    sf.append(_f("s_glue", "GLUE", _rect(inset_x, -hs - ws - 12.0, Ls - inset_x, -hs - ws), parent="s_top",
                 hinge=((inset_x, -hs - ws), (Ls - inset_x, -hs - ws)), angle=92.0, small=True,
                 part="sleeve"))
    # big top window
    wx0, wx1 = Ls * 0.14, Ls * 0.86
    wy0, wy1 = -hs - ws + ws * 0.16, -hs - ws + ws * 0.84
    holes = [{"points": _rrect(wx0, wy0, wx1, wy1, min(9.0, (wx1 - wx0) * 0.14), n=4),
              "face": "s_top", "kind": "window"}]

    # ---- tray tile ----
    tf = _open_tray(Lm, Wm, ht, 90.0, "tray", "t_", t)
    for f in tf:
        f["part"] = "tray"
    for f in tf:
        if f["id"] == "t_front":
            f["print"] = True
    _tile_after(tf, sf)

    # ---- two lengthwise divider strips ----
    d1 = _divider_x("d1_", 0.90 * Lm, ht * 0.80, "div1")
    _tile_after(d1, tf)
    d2 = _divider_x("d2_", 0.90 * Lm, ht * 0.80, "div2")
    _tile_after(d2, tf)
    # stack the second divider below the first so the tiles never collide
    d1x0, d1y0, d1x1, d1y1 = _bbox(d1)
    d2x0, d2y0, d2x1, d2y1 = _bbox(d2)
    _shift_faces(d2, d1x0 - d2x0, d1y1 + max(14.0, 0.08 * ht) - d2y0)

    faces = sf + tf + d1 + d2
    cen, _raw = _raw_centroids(faces)
    sc = cen["s_base"]
    tc = cen["t_base"]
    tray_off = (sc[0] - tc[0], sc[1] - tc[1], gap)
    # tray base centre after assembly (raw model)
    tgt_cx = sc[0]
    tgt_cy = sc[1]
    d1c = cen["d1_wall"]
    d1_off = (tgt_cx - d1c[0], tgt_cy + Wm / 6.0 - d1c[1], gap * 2.0)
    d2c = cen["d2_wall"]
    d2_off = (tgt_cx - d2c[0], tgt_cy - Wm / 6.0 - d2c[1], gap * 2.0)
    # 2026-12-27 batch-2 audit: default part motion slid the folding tray, dividers and sleeve
    # diagonally through each other (3 penetrations at 70-95 %).  Sequence now: every part folds
    # in its own tile (fold_choreo._macaron_overrides) -> dividers lift, hover over the tray and
    # drop in (0.58-0.82) -> tray + seated dividers slide along the sleeve's open end (0.82-0.90).
    T = [round(tray_off[0], 3), round(tray_off[1], 3), round(tray_off[2], 3)]
    ox, oy, oz = T
    z_hi = round(max(oz + 70.0, 85.0), 3)
    parts = [
        {"id": "sleeve", "root": "s_base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "tray", "root": "t_base", "assembled": T,
         "waypoints": [[0.0, oy, oz], [0.0, oy, oz], [0.0, oy, oz], [ox, oy, oz]],
         "fs": 0.58, "fe": 0.98},
    ]
    for pid, d_off, root in (("div1", d1_off, "d1_foot"), ("div2", d2_off, "d2_foot")):
        # D' = in-tray seat while the tray still sits at its flat tile (D - T: both then slide by T)
        dpx, dpy, dpz = round(d_off[0] - ox, 3), round(d_off[1] - oy, 3), round(d_off[2] - oz, 3)
        parts.append({"id": pid, "root": root, "assembled": [round(v, 3) for v in d_off],
                      "waypoints": [[0.0, 0.0, z_hi], [dpx, dpy, z_hi], [dpx, dpy, dpz]],
                      "fs": 0.58, "fe": 0.90})
    return {"faces": faces, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 2. cupcake carrier 4

def _build_cupcake_carrier_4(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    clr = 3.0
    hb = Hm
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -hb, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + hb), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-hb, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + hb, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # raised dome lid: slightly larger lid panel with a deep 4-side skirt
    Wl = Wm + 2 * clr
    sd = 0.34 * hb
    lid = _rect(-clr, -hb - Wl, Lm + clr, -hb)
    # corner glue tabs bond the base side walls to the front / back walls
    facing_tabs = w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, hb, hb, 90.0, t)
    faces += facing_tabs
    faces.append(_f("lid", "DOME LID", lid, parent="back", hinge=((0, -hb), (Lm, -hb)), angle=90.0, print=True))
    # front skirt hangs outside the front wall (with clr clearance)
    faces.append(_f("sk_front", "LID SKIRT", _rect(-clr, -hb - Wl - sd, Lm + clr, -hb - Wl), parent="lid",
                    hinge=((-clr, -hb - Wl), (Lm + clr, -hb - Wl)), angle=90.0))
    faces.append(_f("sk_left", "LID SKIRT", _rect(-clr - sd, -hb - Wl, -clr, -hb), parent="lid",
                    hinge=((-clr, -hb), (-clr, -hb - Wl)), angle=90.0))
    faces.append(_f("sk_right", "LID SKIRT", _rect(Lm + clr, -hb - Wl, Lm + clr + sd, -hb), parent="lid",
                    hinge=((Lm + clr, -hb), (Lm + clr, -hb - Wl)), angle=90.0))
    # 4-hole cutout insert shelf (separate part sitting half height inside)
    Li = max(10.0, Lm - 2 * t - 1.2)
    Wi = max(10.0, Wm - 2 * t - 1.2)
    ins = [_f("ins_base", "CUP INSERT", _rect(0, 0, Li, Wi), part="insert")]
    ins_holes = []
    r = min(Li * 0.16, Wi * 0.19)
    _tile_after(ins, faces)
    # cut the 4 cup holes from the TILED insert-shelf position (tiling shifts the face in the
    # blank, so hole coords must be read from the face's real bounds, not the pre-tile rect)
    ix0, iy0, ix1, iy1 = _bbox([ins[0]])
    for fx in (0.28, 0.72):
        for fy in (0.30, 0.70):
            ins_holes.append({"points": _ellipse(ix0 + fx * (ix1 - ix0), iy0 + fy * (iy1 - iy0), r, r, n=18),
                              "face": "ins_base", "kind": "cup"})
    cen, _raw = _raw_centroids(faces + ins)
    bc = cen["base"]
    ic = cen["ins_base"]
    ox, oy, oz = bc[0] - ic[0], bc[1] - ic[1], 0.58 * hb
    # 2026-12-27 audit: the shelf used to slide diagonally in from its flat tile across the
    # folding walls (3 penetrations at 70 % and 85 %). It now lifts straight up over its tile,
    # hovers above the open base and drops straight down into the box BEFORE the lid closes.
    z_hi = round(oz + max(200.0, hb + Wl + 80.0), 3)
    parts = [
        {"id": "main", "root": "base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "insert", "root": "ins_base", "assembled": [ox, oy, oz],
         "waypoints": [[0.0, 0.0, z_hi], [round(ox, 3), round(oy, 3), z_hi]],
         "fs": 0.42, "fe": 0.56},
    ]
    return {"faces": faces + ins, "holes": ins_holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 3. donut flat box

def _build_donut_flat_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    hb = Hm
    hf = 0.62 * hb
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -hb, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + hf), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-hb, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + hb, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # lid with a semicircular thumb scoop cut into its front edge
    r = min(0.13 * Lm, 0.42 * Wm)
    cx = Lm / 2.0
    yf = -hb - Wm
    pts = [(0.0, yf)]
    n = 10
    for k in range(0, n + 1):
        a = math.pi - math.pi * k / n
        pts.append((cx + r * math.cos(a), yf + r * math.sin(a)))
    pts.append((Lm, yf))
    pts.append((Lm, -hb))
    pts.append((0.0, -hb))
    lid = _p(pts)
    faces.append(_f("lid", "LID", lid, parent="back", hinge=((0, -hb), (Lm, -hb)), angle=90.0, print=True))
    # split front tuck flaps either side of the scoop: they fold down OUTSIDE the front wall
    # (the thumb scoop at the lid front edge exposes the front wall's top edge for lifting) and
    # each carries a real LOCK TAB (protruding tongue at its bottom edge) that lands 1:1 on its
    # receiving slit in the front wall — the old smooth in-side tucks stopped 5 mm above the
    # slits and left two orphan holes (user screenshot 2026-12-25)
    th = max(1.8, min(3.0, 0.018 * Lm))
    sb = max(2.6, th * 1.5)
    slit_z = hf - sb
    z_b = slit_z + th / 2.0 + 2.0            # tuck main bottom edge, just above the slit
    td = hb - z_b
    tab_h = min(14.0, max(6.0, 0.5 * td))
    for fid, xa, xb in (("tuck_l", 0.0, cx - r), ("tuck_r", cx + r, Lm)):
        ins = min(3.0, (xb - xa) * 0.1)
        x0, x1 = xa + ins, xb - ins
        w_tuck = x1 - x0
        wl_slit = max(8.0, 0.62 * w_tuck)
        rc = min(6.0, td * 0.3, w_tuck * 0.08)
        yb = yf - td
        xc = (x0 + x1) / 2.0
        tw_tab = max(6.0, min(wl_slit * 0.92, w_tuck - 2.0 * rc - 6.0))
        tx0, tx1 = xc - tw_tab / 2.0, xc + tw_tab / 2.0
        chf = min(2.5, tw_tab * 0.15, tab_h * 0.4)
        pts = [(x0, yf), (x0, yb + rc)]
        for k in range(1, 5):
            a = math.pi + (math.pi / 2.0) * k / 4.0
            pts.append((x0 + rc + rc * math.cos(a), yb + rc + rc * math.sin(a)))
        pts += [(tx0, yb), (tx0, yb - tab_h + chf), (tx0 + chf, yb - tab_h),
                (tx1 - chf, yb - tab_h), (tx1, yb - tab_h + chf), (tx1, yb)]
        pts.append((x1 - rc, yb))
        for k in range(1, 5):
            a = 1.5 * math.pi + (math.pi / 2.0) * k / 4.0
            pts.append((x1 - rc + rc * math.cos(a), yb + rc + rc * math.sin(a)))
        pts.append((x1, yf))
        faces.append(_f(fid, "TUCK FLAP", _p(pts), parent="lid",
                        hinge=((x0, yf), (x1, yf)), angle=90.0, small=True,
                        nudge=(0.0, -gap * 1.5, 0.0)))
    # side vent slots
    holes = []
    for side, xw in (("left", -hb / 2.0), ("right", Lm + hb / 2.0)):
        for fy in (0.22, 0.50, 0.78):
            holes.append({"points": _ellipse(xw, Wm * fy, 0.30 * hb, min(0.055 * Wm, hb * 0.12), n=16),
                          "face": side, "kind": "vent"})
    # 2026-12-27 glue audit: the side walls only hinged on the base — their back / front edges
    # met the back and front walls as dry butt joints, so the bakery box corners splayed open.
    # Add the 4 chamfered corner glue tabs (side wall back edge -> inside back wall, side wall
    # front edge -> inside the lower 0.62·H front wall).
    faces += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, hb, hf, 90.0, t)
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 4. popcorn box

def _build_popcorn_box(L, W, H, t):
    Hf = H + t
    k = 0.68
    Lt, Wt = L + t, W + t
    top = _rect_pts(Lt, Wt, Hf / 2.0)
    bot = _rect_pts(Lt * k, Wt * k, -Hf / 2.0)
    ring = _ring_specs(top, bot, "", start_label="SIDE", small=False)
    ring[0]["label"] = "FRONT"
    ring[1]["label"] = "SIDE"
    ring[2]["label"] = "BACK"
    ring[3]["label"] = "SIDE"
    ring[0]["print"] = True
    extras = []
    # base flap on wall 0 bottom edge
    base_pts = [bot[0], bot[3], bot[2], bot[1]]
    extras.append({"id": "base", "label": "BASE", "pts": base_pts, "parent": "wall0",
                   "shared": (bot[0], bot[1]), "small": False})
    # scalloped rim flange above every top edge (continues the wall plane, angle 0)
    for wi, spec in enumerate(ring):
        a, b = spec["top_edge"]
        T0, T1 = a, b
        B0, B1 = spec["bot_edge"]
        up = ((T0[0] + T1[0]) / 2.0 - (B0[0] + B1[0]) / 2.0,
              (T0[1] + T1[1]) / 2.0 - (B0[1] + B1[1]) / 2.0,
              (T0[2] + T1[2]) / 2.0 - (B0[2] + B1[2]) / 2.0)
        ul = math.sqrt(sum(v * v for v in up)) or 1.0
        up = tuple(v / ul for v in up)
        ex = (T1[0] - T0[0], T1[1] - T0[1], T1[2] - T0[2])
        el = math.sqrt(sum(v * v for v in ex)) or 1.0
        nsc = 3
        r = el / (2.0 * nsc)
        pts = [T0]
        nseg = 6
        for s in range(nsc):
            c = (s + 0.5) / nsc
            for j in range(1, nseg):
                u = (s + j / nseg) / nsc
                bulge = r * math.sin(math.pi * (j / nseg))
                pts.append((T0[0] + ex[0] * u + up[0] * bulge,
                            T0[1] + ex[1] * u + up[1] * bulge,
                            T0[2] + ex[2] * u + up[2] * bulge))
        pts.append(T1)
        wn = _newell(spec["pts"])
        if sum(x * y for x, y in zip(_newell(pts), wn)) < 0:
            pts = list(reversed(pts))
        extras.append({"id": "scallop%d" % wi, "label": "SCALLOP RIM", "pts": pts,
                       "parent": spec["id"], "shared": (a, b), "small": True, "angle": 0.0})
    faces, folded, by_id, tilt, _flat = _ring_finish(ring, extras, t)
    return {"faces": faces, "holes": [], "extra_folds": [], "tilt_x": tilt}


# =========================================================================== 5. sushi boat tray

def _build_sushi_boat_tray(L, W, H, t):
    Hf = H + t
    k = 0.80
    Lt, Wt = L + t, W + t
    r_top = min(Wt * 0.42, Hf * 0.55)
    top = _rrect_pts(Lt, Wt, r_top, Hf / 2.0, n=4)
    bot = _rrect_pts(Lt * k, Wt * k, r_top * k, -Hf / 2.0, n=4)
    # 2026-12-27 batch-2 audit: a _net_faces ring is folded in a frame rooted on facet 0.  When
    # the root is a rounded-corner facet (its chord sits at 22.5° to the box axes) the upright
    # ring stays yawed ~12.6° from the box axes even after tiltX and the outer envelope comes out
    # 233.8 × 130.8 instead of 231.5 × 96.5.  Root the ring on the long straight BACK side so the
    # folded tray is axis-aligned, and label only the four straight walls (the 16 corner-arc
    # facets were printed as WALL n labels on top of each other).
    n0 = len(top)
    _ot = list(top)

    def _straight(i):
        dx = abs(_ot[(i + 1) % n0][0] - _ot[i][0])
        dy = abs(_ot[(i + 1) % n0][1] - _ot[i][1])
        return min(dx, dy) <= 0.01 * max(dx, dy)

    long_idx = [i for i in range(n0) if _straight(i) and abs(_ot[(i + 1) % n0][0] - _ot[i][0]) >= abs(_ot[(i + 1) % n0][1] - _ot[i][1])]
    front0 = min(long_idx, key=lambda i: (_ot[i][1] + _ot[(i + 1) % n0][1]) / 2.0)
    start = (front0 - (n0 // 2)) % n0
    top = top[start:] + top[:start]
    bot = bot[start:] + bot[:start]
    ring = _ring_specs(top, bot, "", start_label="WALL", small=False)
    for i, sp in enumerate(ring):
        if _straight((start + i) % n0):
            if i == n0 // 2:
                sp["label"] = "FRONT"
                sp["print"] = True
            elif i == 0:
                sp["label"] = "BACK WALL"
            else:
                sp["label"] = "SIDE WALL"
        else:
            sp["label"] = "WALL"
            sp["small"] = True
    n = len(top)
    base_pts = [bot[0]] + [bot[(n - i) % n] for i in range(1, n)]
    extras = [{"id": "base", "label": "BASE", "pts": base_pts, "parent": "wall0",
               "shared": (bot[0], bot[1]), "small": False}]
    # glue tab folds around the closing corner onto the inside of the BACK wall
    faces, folded, by_id, tilt, _flat = _ring_finish(ring, extras, t, glue_fold=True)
    return {"faces": faces, "holes": [], "extra_folds": [], "tilt_x": tilt}


# =========================================================================== 6. hotdog tray

def _build_hotdog_tray(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    faces = []
    fl = 108.0
    # wall length is sized so the vertical height of the leaning wall equals H + t
    hw = Hm / math.sin(math.radians(fl)) + 0.4
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "LONG WALL", _rect(0, -hw, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=fl))
    faces.append(_f("front", "LONG WALL", _rect(0, Wm, Lm, Wm + hw), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=fl, print=True))
    # end lips stand straight up (90°): a leaning lip would sweep into the 108° long walls
    # at all four corners. Keep them shorter than the long wall's vertical height.
    hf = min(0.30 * Hm, 0.85 * (Hm / 1.0))
    faces.append(_f("left", "END LIP", _rect(-hf, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "END LIP", _rect(Lm, 0, Lm + hf, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # 2026-12-27 glue audit: corner glue tabs on every long wall end edge.  The old tray had
    # NO corner bond at all — the leaning long walls and the upright end lips met as butt
    # joints, so the four corners opened on a real board.  A leaning wall (108°) and the
    # vertical end lip are still perpendicular planes, so a tab folded 90° about the wall's
    # end edge lands flat in the lip plane (a slanted parallelogram inside the end lip,
    # z = 0.951·d − 0.309·tw … 0.951·d, nudged one layer gap inside the lip face).
    gap = _gap(t)
    tw = min(10.0, max(4.0, 0.18 * Wm))
    sin18, cos18 = math.sin(math.radians(18.0)), math.cos(math.radians(18.0))   # leaning wall 108°
    d_lo = (0.6 + sin18 * tw) / cos18
    d_hi = min(hw - 0.5, (hf - 1.2) / cos18)
    if d_hi - d_lo >= 3.0 and tw >= 2.0:
        for side, x_edge, nx in (("l", 0.0, gap), ("r", Lm, -gap)):
            sx = -1.0 if side == "l" else 1.0      # tab sits OUTSIDE the wall's x span
            # back wall: flat y from 0 down to -d (tab on the outside of the wall's x range)
            faces.append(_f("glue_b_" + side, "GLUE TAB",
                            [(x_edge, -d_lo), (x_edge + sx * tw, -d_lo),
                             (x_edge + sx * tw, -d_hi), (x_edge, -d_hi)],
                            parent="back", hinge=((x_edge, -d_lo), (x_edge, -d_hi)),
                            angle=90.0, small=True, is_glue=True, nudge=(nx, 0.0, 0.0)))
            # front wall: flat y from Wm up to Wm + d
            faces.append(_f("glue_f_" + side, "GLUE TAB",
                            [(x_edge, Wm + d_lo), (x_edge + sx * tw, Wm + d_lo),
                             (x_edge + sx * tw, Wm + d_hi), (x_edge, Wm + d_hi)],
                            parent="front", hinge=((x_edge, Wm + d_lo), (x_edge, Wm + d_hi)),
                            angle=90.0, small=True, is_glue=True, nudge=(nx, 0.0, 0.0)))
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 7. sandwich wedge

def _build_sandwich_wedge(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    slant = math.hypot(Lm, Hm)
    phi = math.degrees(math.atan2(Hm, Lm))
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    # tall back wall along x = 0 (hinge runs along y)
    faces.append(_f("back", "BACK WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    # sloped front panel from back top down to the front base edge
    ang = 90.0 + phi
    faces.append(_f("front", "SLOPED FRONT", _rect(-Hm - slant, 0, -Hm, Wm), parent="back",
                    hinge=((-Hm, 0), (-Hm, Wm)), angle=ang, print=True))
    # triangular end caps on the back wall's two vertical edges
    left = _p([(-Hm, 0.0), (0.0, 0.0), (0.0, -Lm)])
    right = _p([(-Hm, Wm), (0.0, Wm), (0.0, Wm + Lm)])
    faces.append(_f("cap_l", "END CAP", left, parent="back", hinge=((0.0, 0.0), (-Hm, 0.0)), angle=90.0))
    faces.append(_f("cap_r", "END CAP", right, parent="back", hinge=((0.0, Wm), (-Hm, Wm)), angle=90.0))
    # front display window cut into the sloped panel
    cx = -Hm - slant / 2.0
    cy = Wm / 2.0
    ww = 0.44 * slant
    wh = 0.54 * Wm
    holes = [{"points": _rrect(cx - ww / 2.0, cy - wh / 2.0, cx + ww / 2.0, cy + wh / 2.0,
                               min(12.0, ww * 0.12), n=4), "face": "front", "kind": "window"}]
    # glue tab along the sloped front's bottom edge — 2026-12-27 batch-2 audit: the old -90° fold
    # swung the tab up in FRONT of the base (it stuck 10 mm past the base edge and poked 9.5 mm
    # above the wedge floor).  Folding by (180° - phi + 2.5°) lays the 14 mm tab on TOP of the base
    # panel inside the wedge, from the front edge back toward the spine — a 2.5° pre-bent glue flap
    # (free edge 0.6 mm proud of the base) so it never z-fights the base and stays in its footprint.
    gx = -Hm - slant
    gts = min(14.0, max(5.0, 0.3 * Lm))
    faces.append(_f("front_glue", "GLUE TAB", _rect(gx - gts, 0, gx, Wm), parent="front",
                    hinge=((gx, 0), (gx, Wm)), angle=180.0 - phi + 2.5, small=True, is_glue=True))
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 8. egg carton 6

def _build_egg_carton_6(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    hb = Hm
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -hb, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + hb), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-hb, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + hb, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # flat top deck with 6 cup cut-outs
    y0 = -hb - Wm
    faces.append(_f("lid", "CUP DECK", _rect(0, y0, Lm, -hb), parent="back",
                    hinge=((0, -hb), (Lm, -hb)), angle=90.0, print=True))
    holes = []
    rx = min(Lm * 0.11, Wm * 0.17)
    ry = min(Wm * 0.16, Lm * 0.11)
    for fx in (0.20, 0.50, 0.80):
        for fy in (0.30, 0.70):
            holes.append({"points": _ellipse(Lm * fx, y0 + Wm * fy, rx, ry, n=18),
                          "face": "lid", "kind": "cup"})
    # front lock tuck (tucks INSIDE the front wall — folds together with the lid so it stays
    # vertical and slides down inside the front wall, 2026-12-27 batch-2 audit)
    td = min(0.42 * hb, 0.6 * Wm)
    faces.append(_tuck_face("lid", 0.0, Lm, y0, td, t, fid="tuck", label="LOCK TUCK", inset_x=min(3.5, 0.06 * Lm)))
    # side lock ears fold down OUTSIDE the side walls and lock at the receiving slit line
    # (2026-12-27: the inward nudge sent them inside the walls and through them at 90–95 %)
    ew = min(0.28 * hb, 22.0)
    el = min(0.24 * Wm, 0.4 * Lm)
    yl = y0 + (Wm - el) / 2.0
    faces.append(_f("ear_l", "LOCK EAR", _p([(0, yl), (-ew, yl + ew * 0.4), (-ew, yl + el - ew * 0.4), (0, yl + el)]),
                    parent="lid", hinge=((0, yl), (0, yl + el)), angle=90.0, small=True,
                    nudge=(-_gap(t) * 1.4, 0.0, 0.0)))
    faces.append(_f("ear_r", "LOCK EAR", _p([(Lm, yl), (Lm, yl + el), (Lm + ew, yl + el - ew * 0.4), (Lm + ew, yl + ew * 0.4)]),
                    parent="lid", hinge=((Lm, yl), (Lm, yl + el)), angle=90.0, small=True,
                    nudge=(_gap(t) * 1.4, 0.0, 0.0)))
    # 2026-12-27 glue audit: side / front / back walls only hinged on the base (dry butt
    # corners).  Four corner glue tabs bond the side walls to the inside of the back / front
    # walls so the carrier keeps its square corners while the cup deck folds down.
    faces += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, hb, hb, 90.0, t)
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 9. wine neck carrier

def _build_wine_neck_carrier(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    hf = 0.74 * Hm
    drop = Hm - hf
    slant = math.hypot(Wm, drop)
    phi = math.degrees(math.atan2(drop, Wm))
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + hf), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _p([(0, 0), (-Hm, 0), (-hf, Wm), (0, Wm)]), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _p([(Lm, 0), (Lm + Hm, 0), (Lm + hf, Wm), (Lm, Wm)]), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # corner glue tabs bond the side walls to the back / sloped front walls. The back tabs stop
    # 2 mm below the back wall top so the sloping roof (which starts at that top edge) never
    # cuts through them.
    faces += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, Hm - 2.0, hf, 90.0, t)
    # sloped roof from back top down to front top
    ang = 90.0 + phi
    y_roof = -Hm - slant
    faces.append(_f("roof", "SLOPED ROOF", _rect(0, y_roof, Lm, -Hm), parent="back",
                    hinge=((0, -Hm), (Lm, -Hm)), angle=ang))
    # glue tab at the roof's far edge — folds down inside the front wall to close the seam.
    # The roof sits at 90+phi from the back wall, so the tab folds 90-phi to hang vertically
    # (a plain 90° sliced 89 mm through the front wall); nudge it 1.5 gap inside the front wall.
    gts = min(14.0, max(5.0, 0.3 * hf))
    faces.append(_f("roof_glue", "GLUE TAB", _rect(0, y_roof - gts, Lm, y_roof), parent="roof",
                    hinge=((0, y_roof), (Lm, y_roof)), angle=90.0 - phi, small=True, is_glue=True,
                    nudge=(0.0, _gap(t) * 1.5, 0.0)))
    # die-cut finger grip in the roof
    cy = -Hm - slant * 0.46
    gw = min(Lm * 0.52, 70.0)
    gh = min(max(10.0, 0.16 * Lm), 0.22 * slant)
    holes = [{"points": _stadium(Lm / 2.0, cy, gw, gh, n=8), "face": "roof", "kind": "handle"}]
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 10. beer can wrap 4

def _build_beer_can_wrap_4(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    Hs = Hm
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hs, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + Hs), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("top", "CAN TOP", _rect(0, -Hs - Wm, Lm, -Hs), parent="back",
                    hinge=((0, -Hs), (Lm, -Hs)), angle=90.0))
    # glue tab tucked inside the front wall
    ix = min(3.0, Lm * 0.05)
    faces.append(_f("glue", "GLUE", _rect(ix, -Hs - Wm - 12.0, Lm - ix, -Hs - Wm), parent="top",
                    hinge=((ix, -Hs - Wm), (Lm - ix, -Hs - Wm)), angle=90.0, small=True,
                    nudge=(0.0, gap, 0.0)))
    # 4 can-top cut-outs (2 x 2)
    holes = []
    y0 = -Hs - Wm
    rx = min(Lm * 0.185, Wm * 0.20, 34.0)
    ry = rx
    for fx in (0.27, 0.73):
        for fy in (0.28, 0.72):
            holes.append({"points": _ellipse(Lm * fx, y0 + Wm * fy, rx, ry, n=20),
                          "face": "top", "kind": "window"})
    # finger grip slots on the front wall
    for fx in (0.30, 0.70):
        holes.append({"points": _stadium(Lm * fx, Wm + Hs * 0.52, Lm * 0.16, min(9.0, Hs * 0.10), n=8),
                      "face": "front", "kind": "handle"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 11/12. round & oval composite tubes

def _tube_shell(loop_top, loop_bot, Hpart, t, part, prefix, cap, skip_first_label=False):
    """Open cylindrical / oval ring with an optional end disc (cap='bottom'|'top')."""
    ring = _ring_specs(loop_top, loop_bot, prefix, start_label="WALL", small=False)
    for i, sp in enumerate(ring):
        sp["part"] = part
    if skip_first_label:
        ring[0]["small"] = True
    extras = []
    if cap == "bottom":
        n = len(loop_bot)
        pts = [loop_bot[0]] + [loop_bot[(n - i) % n] for i in range(1, n)]
        if _newell(pts)[2] > 0:
            pts = list(reversed(pts))
        extras.append({"id": prefix + "bottom", "label": "BASE DISC", "pts": pts,
                       "parent": prefix + "wall0", "shared": (loop_bot[0], loop_bot[1]),
                       "small": False, "part": part})
    elif cap == "top":
        pts = list(loop_top)
        if _newell(pts)[2] < 0:
            pts = list(reversed(pts))
        extras.append({"id": prefix + "top", "label": "LID TOP", "pts": pts,
                       "parent": prefix + "wall0", "shared": (loop_top[0], loop_top[1]),
                       "small": False, "part": part, "print": True})
    faces, folded, by_id, tilt, flat_pts = _ring_finish(ring, extras, t, tilt=True)
    n = len(loop_top)
    e1 = (loop_top[0][0] - loop_top[-1][0], loop_top[0][1] - loop_top[-1][1])
    e2 = (loop_top[1][0] - loop_top[0][0], loop_top[1][1] - loop_top[0][1])
    turn0 = math.degrees(math.atan2(e1[0] * e2[1] - e1[1] * e2[0], e1[0] * e2[0] + e1[1] * e2[1]))
    for f in faces:
        if f["id"] == "glue":
            f["id"] = prefix + "glue"
            f["part"] = part
            # the ring seam tab must fold around the last corner by the missing turning angle so
            # it lies on wall 0; with angle 0 it stuck out flat past the corner and pierced the
            # slip lid (round / oval tubes)
            f["angle"] = turn0
            # keep the seam tab's layer lift below the slip-lid clearance (thick boards: bflute
            # gap 1.5 mm > 1.2 mm lid clearance put it coplanar with the lid wall 0)
            if f.get("lift"):
                f["lift"] = min(f["lift"], 0.5)
    return faces, tilt


def _build_round_tube(L, W, H, t, oval=False):
    Hm = H + t
    if oval:
        rx = max(8.0, (L + t) / 2.0)
        ry = max(8.0, (W + t) / 2.0)
        loop = lambda z: _ellipse_pts(rx, ry, z, n=20)
        clr = 1.4
        lid_loop = lambda z: _ellipse_pts(rx + clr, ry + clr, z, n=20)
    else:
        R = max(8.0, (L + t) / 2.0)
        loop = lambda z: _ngon_pts(16, R, z)
        clr = 1.2
        lid_loop = lambda z: _ngon_pts(16, R + clr, z)
    # body part: full height ring with bottom disc
    top_b = loop(Hm / 2.0)
    bot_b = loop(-Hm / 2.0)
    bfaces, _ = _tube_shell(top_b, bot_b, Hm, t, "base", "", "bottom")
    # lid part: short slip-lid ring with top disc, slightly larger radius
    hl = max(10.0, 0.17 * Hm)
    top_l = lid_loop(hl / 2.0)
    bot_l = lid_loop(-hl / 2.0)
    lfaces, _ = _tube_shell(top_l, bot_l, hl, t, "lid", "l", "top")
    _tile_after(lfaces, bfaces, gap=max(26.0, 0.14 * (L + t)))
    # assemble: lid sits at the top of the body, centred on the same axis
    cen, raw = _raw_centroids(bfaces + lfaces)
    (bx0, by0, bz0), (bx1, by1, bz1) = _raw_bbox(bfaces)
    (lx0, ly0, lz0), (lx1, ly1, lz1) = _raw_bbox(lfaces)
    # in ring models raw y is the horizontal cross-section axis and raw z is height? use raw bbox
    # top of the tube = the end with the higher raw y?  Determine from ring finish: straight ring
    # folded raw has height along raw y? we align by bbox centres and vertical range.
    # body vertical extent in raw y (from earlier straight ring test: raw y in [-H, 0]).
    dx = (bx0 + bx1) / 2.0 - (lx0 + lx1) / 2.0
    dz = (bz0 + bz1) / 2.0 - (lz0 + lz1) / 2.0
    dy = by1 - ly1          # align top ends
    parts = [
        {"id": "base", "root": "wall0", "assembled": [0.0, 0.0, 0.0]},
        {"id": "lid", "root": "lwall0", "assembled": [dx, dy, dz]},
    ]
    return {"faces": bfaces + lfaces, "holes": [], "extra_folds": [], "model_parts": parts}


def _build_round_cylinder_tube(L, W, H, t):
    return _build_round_tube(L, W, H, t, oval=False)


def _build_oval_tube_box(L, W, H, t):
    return _build_round_tube(L, W, H, t, oval=True)


# =========================================================================== 13. coffee bag gusset

def _build_coffee_bag_gusset(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    gwidth = min(16.0, max(10.0, 0.12 * Wm))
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
    faces[0]["print"] = True
    # flat rectangular bottom: gusset flaps below front/back flaps (layered apart)
    dg = Lm / 2.0 - 0.2
    df = Wm / 2.0 - 0.25
    for pid, xa, xb in (("side_l", x[1], x[2]), ("side_r", x[3], x[4])):
        faces.append(_f("bot_" + pid, "BOTTOM FLAP", _rect(xa, Hm, xb, Hm + dg), parent=pid,
                        hinge=((xa, Hm), (xb, Hm)), angle=90.0, small=True, nudge=(0.0, -gap, 0.0)))
    for pid, xa, xb in (("front", x[0], x[1]), ("back", x[2], x[3])):
        faces.append(_f("bot_" + pid, "BOTTOM FLAP", _rect(xa, Hm, xb, Hm + df), parent=pid,
                        hinge=((xa, Hm), (xb, Hm)), angle=90.0, small=True, nudge=(0.0, gap, 0.0)))
    # tin-tie folded top: front & back top flaps meet at the centre
    cf = Wm / 2.0 - 0.25
    for pid, xa, xb in (("front", x[0], x[1]), ("back", x[2], x[3])):
        faces.append(_f("top_" + pid, "TIN-TIE TOP", _rect(xa, -cf, xb, 0), parent=pid,
                        hinge=((xa, 0), (xb, 0)), angle=90.0))
    # side-gusset centre crease + tin-tie fold creases
    extra_folds = [
        {"points": [[Lm + Wm / 2.0, 2.0], [Lm + Wm / 2.0, Hm - 2.0]], "kind": "crease"},
        {"points": [[2 * Lm + Wm + Wm / 2.0, 2.0], [2 * Lm + Wm + Wm / 2.0, Hm - 2.0]], "kind": "crease"},
    ]
    for pid, xa in (("front", x[0]), ("back", x[2])):
        for fy in (-cf * 0.35, -cf * 0.72):
            extra_folds.append({"points": [[xa + 2.0, fy], [xa + Lm - 2.0, fy]], "kind": "crease"})
    # one-way degassing valve on the front panel
    holes = [{"points": _ellipse(Lm / 2.0, Hm * 0.20, min(6.0, Lm * 0.07), min(6.0, Lm * 0.07), n=16),
              "face": "front", "kind": "valve"}]
    return {"faces": faces, "holes": holes, "extra_folds": extra_folds}


# =========================================================================== 14. angled tuck box

def _build_angled_tuck_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    Hl = Hm
    Hr = max(0.5 * Hm, 0.64 * Hm)
    drop = Hl - Hr
    slant = math.hypot(Lm, drop)
    phi = math.degrees(math.atan2(drop, Lm))
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _p([(0, 0), (Lm, 0), (Lm, -Hr), (0, -Hl)]), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _p([(0, Wm), (0, Wm + Hl), (Lm, Wm + Hr), (Lm, Wm)]), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "HIGH SIDE", _rect(-Hl, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "LOW SIDE", _rect(Lm, 0, Lm + Hr, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # diagonal roof hinged on the tall left wall, sloping down to the low right wall
    A = 90.0 + phi
    faces.append(_f("roof", "DIAGONAL LID", _rect(-Hl - slant, 0, -Hl, Wm), parent="left",
                    hinge=((-Hl, 0), (-Hl, Wm)), angle=A))
    inset = min(0.12 * Wm, 12.0)
    td = min(0.34 * Hr, 0.45 * Wm)
    xr = -Hl - slant
    # the diagonal lid sits at 90+phi, so the tuck folds 90-phi to hang vertical just inside the
    # low right side wall (a plain 90° poked 0.3 mm through the wall along 48 mm)
    faces.append(_f("tuck", "TUCK FLAP", _rect(xr - td, inset, xr, Wm - inset), parent="roof",
                    hinge=((xr, inset), (xr, Wm - inset)), angle=90.0 - phi,
                    nudge=(-gap * 1.5, 0.0, 0.0)))
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 15. steep collar jar box

def _build_steep_collar_jar_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    clr = 3.2
    ho = 0.62 * Hm
    # outer double-wall base tray (wider, low)
    of = _open_tray(Lm + 2 * clr, Wm + 2 * clr, ho, 90.0, "base", "b_", t)
    # inner tall tray (the locking collar) with a lid + round display window
    inf = _open_tray(Lm, Wm, Hm, 90.0, "inner", "i_", t)
    y_lid = -Hm - Wm
    inf.append(_f("i_lid", "WINDOW LID", _rect(0, y_lid, Lm, -Hm), parent="i_back",
                  hinge=((0, -Hm), (Lm, -Hm)), angle=90.0, print=True, part="inner"))
    _tile_after(inf, of)
    # round window centred on the TILED lid (tiling moves the face, so read its real position)
    lid_face = [f for f in inf if f["id"] == "i_lid"][0]
    lx0, ly0, lx1, ly1 = _bbox([lid_face])
    holes = [{"points": _ellipse((lx0 + lx1) / 2.0, (ly0 + ly1) / 2.0,
                                min(Lm, Wm) * 0.29, min(Lm, Wm) * 0.29, n=22),
              "face": "i_lid", "kind": "window"}]
    # locking slots cut into the outer wall top rim (front & back)
    for fid, x0, x1 in (("b_front", 0, 0), ("b_back", 0, 0)):
        pass
    faces = of + inf
    # assemble: inner collar sits inside the outer tray, lifted by one layer gap above the outer base
    bc = _flat_centroid([f for f in of if f["id"] == "b_base"][0])
    ic = _flat_centroid([f for f in inf if f["id"] == "i_base"][0])
    off = [bc[0] - ic[0], bc[1] - ic[1], gap]
    parts = [
        {"id": "base", "root": "b_base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "inner", "root": "i_base", "assembled": off},
    ]
    return {"faces": faces, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 16. header bag card (flat)

def _build_header_bag_card(L, W, H, t):
    Lm, Wm = L + t, W + t
    gap = _gap(t)
    faces = []
    faces.append(_f("back", "BACK PANEL", _rect(0, 0, Lm, Wm)))
    faces.append(_f("front", "FRONT PANEL", _rect(0, Wm, Lm, 2 * Wm), parent="back",
                    hinge=((0, Wm), (Lm, Wm)), angle=180.0, nudge=(0.0, 0.0, 2.0 * gap), print=True))
    # euro hang slot through both layers (aligned when folded)
    sw = min(Lm * 0.34, 44.0)
    sh = min(9.0, Wm * 0.16)
    ya = 0.34 * Wm
    yb = 2 * Wm - ya
    holes = [
        {"points": _stadium(Lm / 2.0, ya, sw, sh, n=8), "face": "back", "kind": "hang"},
        {"points": _stadium(Lm / 2.0, yb, sw, sh, n=8), "face": "front", "kind": "hang"},
    ]
    # a fold line marking the saddle crease
    extra_folds = [{"points": [[2.0, Wm * 0.62], [Lm - 2.0, Wm * 0.62]], "kind": "crease"}]
    return {"faces": faces, "holes": holes, "extra_folds": extra_folds}


# =========================================================================== 17. euro hang box (tube)

def _build_euro_hang_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    hdr = max(26.0, min(0.44 * Hm, 62.0))
    gwidth = min(16.0, max(10.0, 0.12 * Wm))
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    x5 = x[4] + gwidth
    faces = []
    faces.append(_f("p1", "FRONT", _rect(x[0], 0, x[1], Hm), print=True))
    faces.append(_f("p2", "SIDE", _rect(x[1], 0, x[2], Hm), parent="p1",
                    hinge=((x[1], 0), (x[1], Hm)), angle=90.0))
    # back panel with integrated tall header above the box top
    rc = min(10.0, hdr * 0.25, Lm * 0.10)
    back = [(x[2], 0), (x[2], -hdr + rc)]
    for k in range(1, 5):
        ang = math.pi + (math.pi / 2.0) * k / 4.0
        back.append((x[2] + rc + rc * math.cos(ang), -hdr + rc + rc * math.sin(ang)))
    back.append((x[3] - rc, -hdr))
    for k in range(1, 5):
        ang = 1.5 * math.pi + (math.pi / 2.0) * k / 4.0
        back.append((x[3] - rc + rc * math.cos(ang), -hdr + rc + rc * math.sin(ang)))
    back += [(x[3], 0), (x[3], Hm), (x[2], Hm)]
    faces.append(_f("p3", "BACK + HEADER", _p(back), parent="p2",
                    hinge=((x[2], 0), (x[2], Hm)), angle=90.0))
    faces.append(_f("p4", "SIDE", _rect(x[3], 0, x[4], Hm), parent="p3",
                    hinge=((x[3], 0), (x[3], Hm)), angle=90.0))
    faces.append(_f("glue", "GLUE", [(x[4], 0), (x5, min(4.0, Hm * 0.06)), (x5 - 3.0, Hm - min(4.0, Hm * 0.06)), (x[4], Hm)],
                    parent="p4", hinge=((x[4], 0), (x[4], Hm)), angle=90.0, small=True, nudge=(0.0, 0.0, gap)))
    # top lid hinged on the front panel top edge
    faces.append(_f("lid", "TOP LID", _rect(0, -Wm, Lm, 0), parent="p1",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    inset = min(3.5, 0.06 * Lm)
    td = min(0.40 * Hm, 0.75 * Wm)
    faces.append(_f("tuck", "TUCK", _rect(inset, -Wm - td, Lm - inset, -Wm), parent="lid",
                    hinge=((inset, -Wm), (Lm - inset, -Wm)), angle=90.0, lift=gap * 1.5))
    # base flap hinged on the front panel bottom edge
    faces.append(_f("base", "BASE", _rect(0, Hm, Lm, Hm + Wm), parent="p1",
                    hinge=((0, Hm), (Lm, Hm)), angle=90.0))
    # euro peg slot in the header
    holes = [{"points": _stadium((x[2] + x[3]) / 2.0, -hdr * 0.55, min(Lm * 0.42, 44.0), min(10.0, hdr * 0.22), n=8),
              "face": "p3", "kind": "hang"}]
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 18. tear-away display box

def _build_tear_away_display_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "PERFORATED FRONT", _rect(0, Wm, Lm, Wm + Hm), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    y0 = -Hm - Wm
    faces.append(_f("lid", "LID", _rect(0, y0, Lm, -Hm), parent="back",
                    hinge=((0, -Hm), (Lm, -Hm)), angle=90.0))
    td = min(0.40 * Hm, 0.70 * Wm)
    faces.append(_tuck_face("lid", 0.0, Lm, y0, td, t, fid="tuck", label="TUCK", inset_x=min(3.5, 0.06 * Lm)))
    # perforated rip-open front panel (SRP tear-away)
    px0, px1 = 0.10 * Lm, 0.90 * Lm
    py_top = Wm + Hm * 0.16
    py_mid = Wm + Hm * 0.30
    perf = [
        {"points": [[px0, py_top], [px0, Wm + Hm - 1.0]], "face": "front"},
        {"points": [[px1, py_top], [px1, Wm + Hm - 1.0]], "face": "front"},
        {"points": [[px0, py_top], [px1, py_top]], "face": "front"},
        {"points": [[px0, py_mid], [px1, py_mid]], "face": "front"},
    ]
    # display shelf lip notch
    holes = [{"points": _stadium(Lm / 2.0, Wm + Hm * 0.09, min(Lm * 0.30, 70.0), min(10.0, Hm * 0.07), n=8),
              "face": "front", "kind": "handle"}]
    return {"faces": faces, "holes": holes, "extra_folds": [], "perf": perf}


# =========================================================================== 19. trapezoid cosmetic box

def _build_trapezoid_cosmetic_box(L, W, H, t):
    Hf = H + t
    k = 0.78
    Lt, Wt = L + t, W + t
    top = _rect_pts(Lt, Wt, Hf / 2.0)
    bot = _rect_pts(Lt * k, Wt * k, -Hf / 2.0)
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
    lid_pts = list(top)
    if _newell(lid_pts)[2] < 0:
        lid_pts = list(reversed(lid_pts))
    extras.append({"id": "lid", "label": "TOP LID", "pts": lid_pts, "parent": "wall2",
                   "shared": (top[2], top[3]), "small": False})
    faces, folded, by_id, tilt, _flat = _ring_finish(ring, extras, t)
    return {"faces": faces, "holes": [], "extra_folds": [], "tilt_x": tilt}


# =========================================================================== 20. garment flat box

def _build_garment_flat_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    clr = 1.9
    r = min(0.13 * min(Lm, Wm), 42.0)
    base_out = g.rounded_rect(0, 0, Lm, Wm, r, n=4)
    bfaces = [_f("b_base", "BASE PANEL", base_out, part="base")]
    bfaces += _hull_walls("b_", base_out, Hm, 90.0, "base", "b_base", glue=True, t=t)
    for f in bfaces:
        if f["id"] == "b_base":
            f["print"] = True
    lid_out = g.rounded_rect(0, 0, Lm + 2 * clr, Wm + 2 * clr, r + clr, n=4)
    lfaces = [_f("l_base", "LID PANEL", lid_out, part="lid", print=True)]
    lfaces += _hull_walls("l_", lid_out, 0.42 * Hm, -90.0, "lid", "l_base", glue=True, t=t)
    _tile_after(lfaces, bfaces, gap=max(30.0, 0.06 * Lm))
    parts = [
        {"id": "base", "root": "b_base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "lid", "root": "l_base", "assembled": None, "z_lift": Hm + gap},
    ]
    return {"faces": bfaces + lfaces, "holes": [], "extra_folds": [], "model_parts": parts}


# =========================================================================== 21. bowtie mailer

def _build_bowtie_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + Hm), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    y0 = -Hm - Wm
    faces.append(_f("lid", "LID", _rect(0, y0, Lm, -Hm), parent="back",
                    hinge=((0, -Hm), (Lm, -Hm)), angle=90.0))
    td = min(0.40 * Hm, 0.7 * Wm)
    faces.append(_tuck_face("lid", 0.0, Lm, y0, td, t, fid="tuck", label="TUCK", inset_x=min(3.5, 0.06 * Lm)))
    # decorative bow ears on the lid left / right edges
    a = y0 + Wm * 0.20
    b = y0 + Wm * 0.80
    cy = (a + b) / 2.0
    h0 = 0.29 * Wm
    h1 = 0.46 * Wm
    # swallow-tail wings fold 90° DOWN over the side walls and tuck neatly against them (nudged
    # one layer gap outside the wall plane so they never z-fight); the wing stays 0.86·H long so
    # its notched tip ends above the floor instead of poking through it.
    el = min(max(12.0, 0.52 * Lm), 0.86 * Hm)
    nd = 0.22 * el
    ear_l = _p([(0.0, cy - h0), (0.0, cy + h0), (-el, cy + h1), (-el + nd, cy), (-el, cy - h1)])
    ear_r = _p([(Lm, cy - h0), (Lm, cy + h0), (Lm + el, cy + h1), (Lm + el - nd, cy), (Lm + el, cy - h1)])
    ang_ear = 90.0
    faces.append(_f("ear_l", "BOW EAR", ear_l, parent="lid", hinge=((0.0, cy - h0), (0.0, cy + h0)),
                    angle=ang_ear, nudge=(-gap, 0.0, 0.0)))
    faces.append(_f("ear_r", "BOW EAR", ear_r, parent="lid", hinge=((Lm, cy - h0), (Lm, cy + h0)),
                    angle=ang_ear, nudge=(gap, 0.0, 0.0)))
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 22. petal top box

def _petal_h(x0, x1, ybase, direction, length, n=12):
    cx = (x0 + x1) / 2.0
    half = (x1 - x0) / 2.0 * 0.94
    pts = [(cx + half, ybase)]
    for i in range(1, n + 1):
        u = i / n
        w = half * (0.94 - 0.44 * (u ** 1.5) + 0.28 * math.sin(math.pi * u) * 0.35)
        pts.append((cx + w, ybase + direction * length * u))
    pts.append((cx, ybase + direction * length * 1.06))
    for i in range(n, 0, -1):
        u = i / n
        w = half * (0.94 - 0.44 * (u ** 1.5) + 0.28 * math.sin(math.pi * u) * 0.35)
        pts.append((cx - w, ybase + direction * length * u))
    pts.append((cx - half, ybase))
    return _p(pts)


def _petal_v(y0, y1, xbase, direction, length, n=12):
    by = (y0 + y1) / 2.0
    half = (y1 - y0) / 2.0 * 0.94
    pts = [(xbase, by + half)]
    for i in range(1, n + 1):
        u = i / n
        w = half * (0.94 - 0.44 * (u ** 1.5) + 0.28 * math.sin(math.pi * u) * 0.35)
        pts.append((xbase + direction * length * u, by + w))
    pts.append((xbase + direction * length * 1.06, by))
    for i in range(n, 0, -1):
        u = i / n
        w = half * (0.94 - 0.44 * (u ** 1.5) + 0.28 * math.sin(math.pi * u) * 0.35)
        pts.append((xbase + direction * length * u, by - w))
    pts.append((xbase, by - half))
    return _p(pts)


def _build_petal_top_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    # petal shingles: earlier they overlapped 30% at 0.3 mm steps and read as one flat lid.
    # Shorter petals (0.46·span -> tips just meet at the centre) and 0.6 mm step layering give
    # the sculpted four-petal closure (2026-12-25)
    dp = max(0.60, 1.25 * gap)
    plen = 0.46
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + Hm), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # 4 interlocking curved petal flaps from wall tops, layered by tiny z nudges
    yf = Wm + Hm
    yb = -Hm
    xl = -Hm
    xr = Lm + Hm
    pet_front = _petal_h(0, Lm, yf, +1.0, plen * Wm)
    pet_back = _petal_h(0, Lm, yb, -1.0, plen * Wm)
    pet_left = _petal_v(0, Wm, xl, -1.0, plen * Lm)
    pet_right = _petal_v(0, Wm, xr, +1.0, plen * Lm)
    def _base_edge(poly, axis, val):
        pts = [p for p in poly if abs(p[axis] - val) < 1e-6]
        pts.sort()
        return (pts[0], pts[-1])
    faces.append(_f("petal_front", "PETAL", pet_front, parent="front",
                    hinge=_base_edge(pet_front, 1, yf), angle=90.0, nudge=(0.0, 0.0, dp * 1.0)))
    faces.append(_f("petal_right", "PETAL", pet_right, parent="right",
                    hinge=_base_edge(pet_right, 0, xr), angle=90.0, nudge=(0.0, 0.0, dp * 2.0)))
    faces.append(_f("petal_back", "PETAL", pet_back, parent="back",
                    hinge=_base_edge(pet_back, 1, yb), angle=90.0, nudge=(0.0, 0.0, dp * 3.0)))
    faces.append(_f("petal_left", "PETAL", pet_left, parent="left",
                    hinge=_base_edge(pet_left, 0, xl), angle=90.0, nudge=(0.0, 0.0, dp * 4.0)))
    # corner glue tabs bond the four walls at the box corners (under the interlocking petals)
    faces += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, Hm, Hm, 90.0, t)
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 23. treasure chest box

def _build_treasure_chest_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    hb = Hm
    alpha = math.radians(40.0)
    topW = 0.36 * Wm
    sh = (Wm - topW) / 2.0
    slant = sh / math.cos(alpha)
    rise = sh * math.tan(alpha)
    skirt_d = 0.24 * hb
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -hb, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + hb), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-hb, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + hb, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # arched lid facets hinged from the back wall top
    y1 = -hb
    y2 = y1 - slant
    y3 = y2 - topW
    y4 = y3 - slant
    faces.append(_f("arch_back", "ARCH BACK", _rect(0, y2, Lm, y1), parent="back",
                    hinge=((0, y1), (Lm, y1)), angle=50.0))
    faces.append(_f("arch_top", "ARCH TOP", _rect(0, y3, Lm, y2), parent="arch_back",
                    hinge=((0, y2), (Lm, y2)), angle=40.0))
    faces.append(_f("arch_front", "ARCH FRONT", _rect(0, y4, Lm, y3), parent="arch_top",
                    hinge=((0, y3), (Lm, y3)), angle=40.0))
    inset = min(4.0, 0.06 * Lm)
    faces.append(_f("skirt", "FRONT SKIRT", _rect(inset, y4 - skirt_d, Lm - inset, y4), parent="arch_front",
                    hinge=((inset, y4), (Lm - inset, y4)), angle=50.0, lift=gap * 1.6))
    # arched side caps continuing the left/right walls (angle 0)
    cap_l = _p([(-hb, 0.0), (-hb - rise, sh), (-hb - rise, sh + topW), (-hb, Wm)])
    cap_r = _p([(Lm + hb, 0.0), (Lm + hb, Wm), (Lm + hb + rise, sh + topW), (Lm + hb + rise, sh)])
    faces.append(_f("cap_l", "ARCH SIDE", cap_l, parent="left",
                    hinge=((-hb, 0.0), (-hb, Wm)), angle=0.0))
    faces.append(_f("cap_r", "ARCH SIDE", cap_r, parent="right",
                    hinge=((Lm + hb, 0.0), (Lm + hb, Wm)), angle=0.0))
    # corner glue tabs bond the base walls at all four corners
    faces += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, hb, hb, 90.0, t)
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 24. star box (2-piece, TUBE prism strip)

def _star_outline(Lw, Ww, inner_ratio=0.42):
    pts = []
    for k in range(10):
        a = math.pi / 2.0 + k * math.pi / 5.0
        R = 1.0 if k % 2 == 0 else inner_ratio
        pts.append((R * math.cos(a), R * math.sin(a)))
    minx = min(p[0] for p in pts); maxx = max(p[0] for p in pts)
    miny = min(p[1] for p in pts); maxy = max(p[1] for p in pts)
    sx = Lw / (maxx - minx); sy = Ww / (maxy - miny)
    cx = (minx + maxx) / 2.0; cy = (miny + maxy) / 2.0
    out = [((x - cx) * sx, (y - cy) * sy) for x, y in pts]
    if g.poly_area(out) < 0:
        out = list(reversed(out))
    return out


def _turning_angles(outline):
    n = len(outline)
    out = []
    for i in range(n):
        a = outline[(i - 1) % n]; b = outline[i]; c = outline[(i + 1) % n]
        e1 = (b[0] - a[0], b[1] - a[1])
        e2 = (c[0] - b[0], c[1] - b[1])
        cross = e1[0] * e2[1] - e1[1] * e2[0]
        dot = e1[0] * e2[0] + e1[1] * e2[1]
        out.append(math.degrees(math.atan2(cross, dot)))
    return out


def _prism_walls(outline, height, prefix, part, t, glue_outside=True):
    """Prism walls as a flat strip of rectangles folded by the polygon's signed turning angles."""
    n = len(outline)
    xs = [0.0]
    for i in range(n):
        a = outline[i]
        b = outline[(i + 1) % n]
        xs.append(xs[-1] + math.hypot(b[0] - a[0], b[1] - a[1]))
    turns = _turning_angles(outline)
    faces = []
    for i in range(n):
        if i == 0:
            faces.append(_f(prefix + "w0", "WALL 1", _rect(xs[0], 0, xs[1], height), part=part))
        else:
            faces.append(_f(prefix + "w%d" % i, "WALL %d" % (i + 1), _rect(xs[i], 0, xs[i + 1], height),
                            parent=prefix + "w%d" % (i - 1), hinge=((xs[i], 0), (xs[i], height)),
                            angle=turns[i], part=part))
    gwidth = min(14.0, max(8.0, 0.22 * (xs[1] - xs[0])))
    # Wrap-around seam tab. On the outside of wall 0 it clears the sharp star tip (inside, the
    # adjacent wall cuts across it over the full box height); shapes with a reflex seam corner
    # (heart cleft) can glue inside instead.
    gn = max(0.15, 0.5 * t)
    faces.append(_f(prefix + "glue", "GLUE", _rect(xs[n], 0, xs[n] + gwidth, height),
                    parent=prefix + "w%d" % (n - 1), hinge=((xs[n], 0), (xs[n], height)),
                    angle=turns[0], part=part, small=True,
                    nudge=(0.0, 0.0, (-1.0 if glue_outside else 1.0) * gn)))
    faces[0]["print"] = True
    return faces, xs


def _star_cap_part(outline, prefix, part, fw, label, flip=False):
    """Separate polygon end cap: small root strip + cross-section panel folded 90°.

    The cap polygon is built in the unfolded prism cross-section frame so it matches the wall
    strip exactly once folded; keeping it a separate part avoids the flat-blank overlap that a
    non-convex cap attached directly to a wall edge would cause. `flip` mirrors the cap for
    clockwise outlines (heart) whose strip folds the other way.
    """
    n = len(outline)
    P = [(0.0, 0.0)]
    th = 0.0
    for i in range(n):
        a = outline[i]
        b = outline[(i + 1) % n]
        l = math.hypot(b[0] - a[0], b[1] - a[1])
        P.append((P[-1][0] + math.cos(th) * l, P[-1][1] + math.sin(th) * l))
        e1 = (b[0] - a[0], b[1] - a[1])
        c = outline[(i + 2) % n]
        e2 = (c[0] - b[0], c[1] - b[1])
        th += math.atan2(e1[0] * e2[1] - e1[1] * e2[0], e1[0] * e2[0] + e1[1] * e2[1])
    P = P[:-1]
    e0 = math.hypot(outline[1][0] - outline[0][0], outline[1][1] - outline[0][1])
    hr = min(2.4, max(1.0, 0.06 * e0))
    cap_flat = _p([(p[0], p[1] if flip else -p[1]) for p in P])
    foot = _rect(0, -fw, hr, 0) if flip else _rect(0, 0, hr, fw)
    faces = [
        _f(prefix + "foot", "BASE TAB", foot, part=part),
        _f(prefix + "cap", label, cap_flat, parent=prefix + "foot",
           hinge=((0.0, 0.0), (hr, 0.0)), angle=90.0, part=part),
    ]
    return faces


def _prism_cap_from_walls(walls, n, prefix, part, fw, label):
    """End cap for a fold-strip prism, built from the walls' own folded plan ring.

    The cap panel must fold onto the exact plan polygon the wall ring closes into. The strip
    ring has a small flat bottom edge (the heart tip) that serves as the cap hinge: the plan is
    shifted so that edge lies along the hinge and the whole polygon sits on the fold-up side.
    """
    raw = w1._fold_raw(walls)
    pts = []
    for i in range(n):
        p = raw[walls[i]["id"]]
        if i == 0:
            pts.append((p[0][0], p[0][2]))
        pts.append((p[1][0], p[1][2]))
    pts = pts[:-1]
    zmin = min(z for _, z in pts)
    k = None
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        if abs(a[1] - zmin) < 1e-5 and abs(b[1] - zmin) < 1e-5 and abs(a[0] - b[0]) > 0.2:
            k = i
            break
    if k is None:  # fallback: split the lowest vertex into a 2 mm flat edge
        k = min(range(n), key=lambda i: pts[i][1])
        a = pts[k]
        pts = pts[:k] + [(a[0] + 1.0, a[1]), (a[0] - 1.0, a[1])] + pts[k + 1:]
    a = pts[k]
    b = pts[(k + 1) % len(pts)]
    xa = min(a[0], b[0])
    e0 = abs(a[0] - b[0])
    flat = [(x - xa, z - zmin) for x, z in pts]
    hr = min(2.4, max(0.6, 0.35 * e0), e0)
    cap_flat = _p(flat)
    faces = [
        _f(prefix + "foot", "BASE TAB", _rect(0, -fw, hr, 0), part=part),
        _f(prefix + "cap", label, cap_flat, parent=prefix + "foot",
           hinge=((0.0, 0.0), (hr, 0.0)), angle=90.0, part=part),
    ]
    return faces


def _build_star_box(L, W, H, t):
    Hm = H + t
    clr = 1.7
    gap = _gap(t)
    hl = 0.42 * Hm
    fw = 1.2
    base_out = _star_outline(L + t, W + t)
    lid_out = _star_outline(L + t + 2 * clr, W + t + 2 * clr)
    bwalls, _ = _prism_walls(base_out, Hm, "b", "base", t)
    lwalls, _ = _prism_walls(lid_out, hl, "l", "lid", t)
    bcap = _star_cap_part(base_out, "bc", "bcap", fw, "STAR BASE")
    lcap = _star_cap_part(lid_out, "lc", "lcap", fw, "STAR TOP")
    # 2-row tiling: base walls | base cap, then lid walls | lid cap below
    big = max(30.0, 0.10 * max(L, W))
    _tile_after(bcap, bwalls, gap=big)
    _tile_after(lwalls, bwalls, gap=big)
    b_x0, b_y0, b_x1, b_y1 = _bbox(bwalls + bcap)
    l_x0, l_y0, l_x1, l_y1 = _bbox(lwalls)
    _shift_faces(lwalls, 0.0, b_y1 + big - l_y0)
    _tile_after(lcap, lwalls, gap=big)
    faces = bwalls + bcap + lwalls + lcap

    (bx0, by0, bz0), (bx1, by1, bz1) = _raw_bbox(bwalls)
    (lbx0, lby0, lbz0), (lbx1, lby1, lbz1) = _raw_bbox(lwalls)
    (bcx0, bcy0, bcz0), (bcx1, bcy1, bcz1) = _raw_bbox(bcap)
    (lcx0, lcy0, lcz0), (lcx1, lcy1, lcz1) = _raw_bbox(lcap)
    # base walls stay at origin; lid walls slide onto the base rim
    lwall_off = [(bx0 + bx1) / 2.0 - (lbx0 + lbx1) / 2.0,
                 by1 - lby1,
                 (bz0 + bz1) / 2.0 - (lbz0 + lbz1) / 2.0]
    # base cap: centred on the base, raised fw above the rim plane so its root tab stays inside
    bcap_off = [(bx0 + bx1) / 2.0 - (bcx0 + bcx1) / 2.0,
                by0 + fw - bcy1,
                (bz0 + bz1) / 2.0 - (bcz0 + bcz1) / 2.0]
    # lid cap: centred on the lid, flush with the lid top
    lcap_local = [(lbx0 + lbx1) / 2.0 - (lcx0 + lcx1) / 2.0,
                  lby1 - lcy1,
                  (lbz0 + lbz1) / 2.0 - (lcz0 + lcz1) / 2.0]
    lcap_off = [lwall_off[0] + lcap_local[0], lwall_off[1] + lcap_local[1], lwall_off[2] + lcap_local[2]]
    parts = [
        {"id": "base", "root": "bw0", "assembled": [0.0, 0.0, 0.0]},
        {"id": "bcap", "root": "bcfoot", "assembled": bcap_off},
        {"id": "lid", "root": "lw0", "assembled": lwall_off},
        {"id": "lcap", "root": "lcfoot", "assembled": lcap_off},
    ]
    return {"faces": faces, "holes": [], "extra_folds": [], "model_parts": parts}


# =========================================================================== 25. lantern gable box (hex body + pyramidal crown + handle)

def _build_lantern_gable_box(L, W, H, t):
    Hm = H + t
    gap = _gap(t)
    R = max(10.0, (L + t) / 2.0)
    s = R
    gwidth = min(14.0, max(8.0, 0.22 * s))
    xs = [i * s for i in range(7)]
    faces = []
    for i in range(6):
        faces.append(_f("p%d" % (i + 1), "WALL %d" % (i + 1), _rect(xs[i], 0, xs[i + 1], Hm),
                        parent=("p%d" % i) if i > 0 else None,
                        hinge=((xs[i], 0), (xs[i], Hm)) if i > 0 else None, angle=60.0))
    faces.append(_f("glue", "GLUE", _rect(xs[6], 0, xs[6] + gwidth, Hm), parent="p6",
                    hinge=((xs[6], 0), (xs[6], Hm)), angle=60.0, small=True, nudge=(0.0, 0.0, gap)))
    faces[0]["print"] = True
    alt = s * math.sqrt(3) / 2.0
    # base hex cap on p1 bottom edge
    faces.append(_f("base", "BASE", _p([(xs[0], Hm), (xs[1], Hm), (xs[1] + 0.5 * s, Hm + alt),
                                        (xs[1], Hm + 2 * alt), (xs[0], Hm + 2 * alt), (xs[0] - 0.5 * s, Hm + alt)]),
                    parent="p1", hinge=((xs[0], Hm), (xs[1], Hm)), angle=90.0))
    # tapered crown roof: 6 trapezoid facets folding inward from each wall top
    ra = 0.24 * R
    su = ra
    ap = (R - ra) * math.sqrt(3) / 2.0
    rh = 0.20 * Hm
    slant = math.hypot(ap, rh)
    alpha = math.degrees(math.atan2(rh, ap))
    ang_roof = 90.0 - alpha
    for i in range(6):
        xc = (xs[i] + xs[i + 1]) / 2.0
        pts = _p([(xs[i], 0.0), (xs[i + 1], 0.0), (xc + su / 2.0, -slant), (xc - su / 2.0, -slant)])
        faces.append(_f("roof%d" % i, "CROWN ROOF", pts, parent="p%d" % (i + 1),
                        hinge=((xs[i], 0.0), (xs[i + 1], 0.0)), angle=ang_roof))
    # apex cap hexagon attached to roof0 top edge
    xc0 = (xs[0] + xs[1]) / 2.0
    cap_y = -slant
    a_alt = su * math.sqrt(3) / 2.0
    top_hex = _p([(xc0 - su / 2.0, cap_y), (xc0 + su / 2.0, cap_y),
                  (xc0 + su, cap_y - a_alt), (xc0 + su / 2.0, cap_y - 2 * a_alt),
                  (xc0 - su / 2.0, cap_y - 2 * a_alt), (xc0 - su, cap_y - a_alt)])
    faces.append(_f("apex", "APEX CAP", top_hex, parent="roof0",
                    hinge=((xc0 - su / 2.0, cap_y), (xc0 + su / 2.0, cap_y)), angle=alpha))
    # carry handle tab rising from the apex cap far edge
    far_y = cap_y - 2 * a_alt
    hw = 1.75 * su
    hh = 0.72 * R
    hx0 = xc0 - hw / 2.0
    hx1 = xc0 + hw / 2.0
    rc = min(10.0, hw * 0.28, hh * 0.24)
    handle = _p([(hx0, far_y), (hx0, far_y - hh + rc)] +
                # left rounded corner: left side -> top edge
                [(hx0 + rc - rc * math.cos(math.pi / 2 * k / 4), far_y - hh + rc - rc * math.sin(math.pi / 2 * k / 4)) for k in range(1, 5)] +
                # right rounded corner: top edge -> right side (centre at hx1 - rc, not hx0 + rc)
                [(hx1 - rc + rc * math.sin(math.pi / 2 * k / 4), far_y - hh + rc - rc * math.cos(math.pi / 2 * k / 4)) for k in range(1, 5)] +
                [(hx1, far_y)])
    faces.append(_f("handle", "HANDLE", handle, parent="apex",
                    hinge=((xc0 - su / 2.0, far_y), (xc0 + su / 2.0, far_y)), angle=-90.0))
    holes = [{"points": _stadium(xc0, far_y - hh * 0.55, hw * 0.58, min(14.0, hh * 0.24), n=8),
              "face": "handle", "kind": "handle"}]
    # decorative lantern windows on two opposite walls
    for wi in (1, 4):
        cx = (xs[wi] + xs[wi + 1]) / 2.0
        holes.append({"points": _rrect(cx - s * 0.24, Hm * 0.22, cx + s * 0.24, Hm * 0.68,
                                       s * 0.14, n=4), "face": "p%d" % (wi + 1), "kind": "window"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 26. corner crush mailer

def _build_corner_crush_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    hb = Hm
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -hb, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + hb), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-hb, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + hb, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    y0 = -hb - Wm
    faces.append(_f("lid", "LID", _rect(0, y0, Lm, -hb), parent="back",
                    hinge=((0, -hb), (Lm, -hb)), angle=90.0))
    td = min(0.40 * hb, 0.7 * Wm)
    faces.append(_tuck_face("lid", 0.0, Lm, y0, td, t, fid="tuck", label="TUCK", inset_x=min(3.5, 0.06 * Lm)))
    # corner cushion bumpers: fold 90° INWARD around the corner so each pad wraps flat against
    # the inside face of the back / front wall (the old ±56° flare stuck out as 38 mm spikes)
    bw = min(0.30 * min(Lm, Wm), 46.0)
    # left wall corners (hinges along flat x at y=0 and y=Wm)
    faces.append(_f("bump_lb", "CORNER BUMPER", _rect(-hb, -bw, 0, 0), parent="left",
                    hinge=((-hb, 0), (0, 0)), angle=90.0, nudge=(0.0, -gap, 0.0)))
    faces.append(_f("bump_lf", "CORNER BUMPER", _rect(-hb, Wm, 0, Wm + bw), parent="left",
                    hinge=((-hb, Wm), (0, Wm)), angle=90.0, nudge=(0.0, gap, 0.0)))
    faces.append(_f("bump_rb", "CORNER BUMPER", _rect(Lm, -bw, Lm + hb, 0), parent="right",
                    hinge=((Lm, 0), (Lm + hb, 0)), angle=90.0, nudge=(0.0, -gap, 0.0)))
    faces.append(_f("bump_rf", "CORNER BUMPER", _rect(Lm, Wm, Lm + hb, Wm + bw), parent="right",
                    hinge=((Lm, Wm), (Lm + hb, Wm)), angle=90.0, nudge=(0.0, gap, 0.0)))
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 27. folder pocket a4 (flat)

def _build_folder_pocket_a4(L, W, H, t):
    Lm, Wm = L + t, W + t
    gap = _gap(t)
    faces = []
    faces.append(_f("back", "BACK COVER", _rect(0, 0, Lm, Wm)))
    faces.append(_f("front", "FRONT COVER", _rect(-Lm, 0, 0, Wm), parent="back",
                    hinge=((0, 0), (0, Wm)), angle=180.0, nudge=(0.0, 0.0, 2.0 * gap), print=True))
    # interior document pocket (separate die-cut part with a diagonal top edge)
    pw = 0.84 * Lm
    ph = 0.56 * Wm
    A = (0.0, 0.20 * ph)
    B = (pw, 0.55 * ph)
    pocket_poly = _p([A, B, (pw, ph), (0.0, ph)])
    pfaces = [_f("pocket_panel", "DIAGONAL POCKET", pocket_poly, part="pocket")]
    # a shallow folded pocket lip along the diagonal top edge gives the pocket a readable edge
    lh = min(8.0, 0.14 * ph)
    abx, aby = B[0] - A[0], B[1] - A[1]
    abl = math.hypot(abx, aby) or 1.0
    nx, ny = aby / abl, -abx / abl
    lip_poly = _p([A, B, (B[0] + nx * lh, B[1] + ny * lh), (A[0] + nx * lh, A[1] + ny * lh)])
    pfaces.append(_f("pocket_lip", "POCKET LIP", lip_poly, parent="pocket_panel",
                     hinge=(A, B), angle=90.0, part="pocket"))
    _tile_after(pfaces, faces, gap=max(26.0, 0.06 * Lm))
    # assemble the pocket inset into the back cover (reads as the inside pocket)
    pc = _flat_centroid(pfaces[0])
    tcx = 0.09 * Lm + pw / 2.0
    tcy = Wm - 0.07 * Wm - ph / 2.0
    off = [tcx - pc[0], (-tcy) - pc[1], gap]
    parts = [
        {"id": "main", "root": "back", "assembled": [0.0, 0.0, 0.0]},
        {"id": "pocket", "root": "pocket_panel", "assembled": off},
    ]
    return {"faces": faces + pfaces, "holes": [], "extra_folds": [], "model_parts": parts}


# =========================================================================== 28. magazine file holder

def _build_magazine_file_holder(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    hb = Hm
    hf = 0.30 * Hm
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    # back wall with a curved finger scoop in its top edge
    dip = 0.14 * hb
    span = 0.56 * Lm
    cx = Lm / 2.0
    top = [(0.0, -hb)]
    for k in range(31):
        t01 = k / 30.0
        x = cx - span / 2.0 + span * t01
        y = -hb + dip * (0.5 - 0.5 * math.cos(2 * math.pi * t01))
        top.append((x, y))
    top += [(Lm, -hb), (Lm, 0.0), (0.0, 0.0)]
    faces.append(_f("back", "BACK WALL", _p(top), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0, print=True))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + hf), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("left", "SLOPED SIDE", _p([(0, 0), (-hb, 0), (-hf, Wm), (0, Wm)]), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SLOPED SIDE", _p([(Lm, 0), (Lm + hb, 0), (Lm + hf, Wm), (Lm, Wm)]), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # corner glue tabs bond the sloped side walls to the back / low front walls
    faces += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, hb, hf, 90.0, t)
    # oval hand-hold cut-outs on both sloped sides
    holes = []
    for fid, xw in (("left", -hb / 2.0), ("right", Lm + hb / 2.0)):
        cxw = xw
        cyw = Wm * 0.26
        rx = min(0.28 * hb, 18.0)
        ry = min(0.12 * Wm, 16.0)
        holes.append({"points": _ellipse(cxw, cyw, rx, ry, n=18), "face": fid, "kind": "handle"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 29. counter easel stand

def _build_counter_easel_stand(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    faces = []
    faces.append(_f("base", "FOOT", _rect(0, 0, Lm, Wm)))
    rc = min(0.16 * Lm, 24.0)
    board = _rounded_outer(0.0, Lm, 0.0, -Hm, rc, n=5)
    faces.append(_f("board", "DISPLAY BOARD", board, parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0, print=True))
    # rear easel leg attached to the board top edge
    off = min(0.72 * Wm, 0.42 * Hm)
    phi = math.degrees(math.atan2(off, Hm))
    Lg = math.hypot(off, Hm)
    xl0 = Lm * 0.24
    xl1 = Lm * 0.76
    leg = _rounded_outer(xl0, xl1, -Hm, -Hm - Lg, rc * 0.8, n=5)
    # negative fold opens the leg BEHIND the board (+y, opposite the foot plate), so it props the
    # upright board like a real easel instead of crossing the display face and the foot
    faces.append(_f("leg", "EASEL LEG", leg, parent="board",
                    hinge=((xl0, -Hm), (xl1, -Hm)), angle=-(180.0 - phi)))
    # die-cut display window + die-cut hang slot on the board
    wy0 = -Hm * 0.62
    wy1 = -Hm * 0.24
    holes = [
        {"points": _rrect(Lm * 0.18, wy0, Lm * 0.82, wy1, min(14.0, Lm * 0.07), n=4),
         "face": "board", "kind": "window"},
        {"points": _stadium(Lm / 2.0, -Hm * 0.84, min(Lm * 0.26, 46.0), min(9.0, Hm * 0.035), n=8),
         "face": "board", "kind": "hang"},
    ]
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 30. bin divider tote

def _build_bin_divider_tote(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    hb = Hm
    hf = 0.58 * Hm
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -hb, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0, print=True))
    # front wall with a wide U-shaped scoop opening
    dip = 0.48 * hf
    span = 0.72 * Lm
    cx = Lm / 2.0
    top = [(0.0, Wm), (0.0, Wm + hf), (cx - span / 2.0, Wm + hf)]
    for k in range(1, 30):
        t01 = k / 30.0
        x = cx - span / 2.0 + span * t01
        y = Wm + hf - dip * (0.5 - 0.5 * math.cos(2 * math.pi * t01))
        top.append((x, y))
    top += [(cx + span / 2.0, Wm + hf), (Lm, Wm + hf), (Lm, Wm)]
    faces.append(_f("front", "SCOOP FRONT", _p(top), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("left", "SIDE WALL", _p([(0, 0), (-hb, 0), (-hf, Wm), (0, Wm)]), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _p([(Lm, 0), (Lm + hb, 0), (Lm + hf, Wm), (Lm, Wm)]), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # corner glue tabs bond the sloped side walls to the back / scoop front walls
    faces += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, hb, hf, 90.0, t)
    # side hand-hold cut-outs
    holes = []
    for fid, xw in (("left", -hb * 0.55), ("right", Lm + hb * 0.55)):
        holes.append({"points": _ellipse(xw, Wm * 0.30, min(0.24 * hb, 22.0), min(0.14 * Wm, 24.0), n=18),
                      "face": fid, "kind": "handle"})
    # two drop-in divider panels (separate parts)
    depth = max(10.0, Wm - 2 * t - 1.5)
    dh = hb * 0.82
    d1 = _divider_y("d1_", depth, dh, "div1")
    _tile_after(d1, faces)
    d2 = _divider_y("d2_", depth, dh, "div2")
    d1x0, d1y0, d1x1, d1y1 = _bbox(d1)
    d2x0, d2y0, d2x1, d2y1 = _bbox(d2)
    _shift_faces(d2, d1x0 - d2x0, d1y1 + max(20.0, 0.10 * dh) - d2y0)
    allf = faces + d1 + d2
    cen, _raw = _raw_centroids(allf)
    bc = cen["base"]
    c1 = cen["d1_wall"]
    c2 = cen["d2_wall"]
    off1 = (bc[0] - Lm / 6.0 - c1[0], bc[1] - c1[1], gap)
    off2 = (bc[0] + Lm / 6.0 - c2[0], bc[1] - c2[1], gap)
    parts = [
        {"id": "main", "root": "base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "div1", "root": "d1_foot", "assembled": list(off1)},
        {"id": "div2", "root": "d2_foot", "assembled": list(off2)},
    ]
    return {"faces": allf, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== metadata

SPECS = {
    "macaron-sleeve-tray": _mk(
        "Macaron Sleeve Tray", "Drawer Sleeve", "food",
        "Ribbed drawer tray + windowed outer sleeve",
        "Shallow ribbed tray with two lengthwise dividers and a slide-off outer sleeve cut with a large top window — pastries stay visible and lift out as a drawer.",
        L3(180, 90, 30), "fc350",
        {"L": "Length", "W": "Width", "H": "Tray height"},
        [(180, 90, 30), (200, 100, 35), (150, 80, 26), (220, 110, 40)],
        [("Outer sleeve", "wrap tube (L + t + 2·clr), window 0.72 × 0.68 of the top panel"), ("Inner tray", "(L + t) × (W + t), walls 0.72·(H + t)"),
         ("Dividers ×2", "0.90·L walls, 0.80 × 0.72·(H + t), 1/3 and 2/3 across"), ("Layers", "tray rests gap above sleeve bottom")],
        "Macarons, petit fours, chocolates, sushi rolls, bakery sampling trays."),
    "cupcake-carrier-4": _mk(
        "4-Cupcake Dome Carrier", "Cup carrier", "food",
        "Hinged bakery box · raised dome lid + 4-cup insert shelf",
        "Hinged bakery box with a deep-skirted raised dome lid and a separate 4-hole insert shelf that holds cupcakes upright.",
        L3(280, 200, 95), "eflute",
        {"L": "Length", "W": "Width", "H": "Box height"},
        [(280, 200, 95), (300, 220, 105), (240, 170, 85), (340, 240, 110)],
        [("Base", "(L + t) × (W + t), walls H + t"), ("Dome lid", "(L + 2 clr) × (W + 2 clr), 4 skirts 0.30·H"),
         ("Cup insert shelf", "(L − 2t − 1.2) × (W − 2t − 1.2), 4 holes"), ("Shelf height", "0.58 · wall height")],
        "Cupcakes, muffins, mini cakes, macaron towers, bakery party packs."),
    "donut-flat-box": _mk(
        "Donut Flat Bakery Box", "Low bakery box", "food",
        "Wide low hinged box · thumb scoop + side vents",
        "Wide, low hinged bakery box with a semicircular thumb scoop in the lid front edge, split tuck flaps and ventilating slots on both side walls.",
        L3(350, 250, 70), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(350, 250, 70), (400, 280, 80), (300, 220, 60), (450, 320, 90)],
        [("Base", "(L + t) × (W + t)"), ("Walls", "H + t; front wall 0.62 × (H + t)"), ("Lid", "(L + t) × (W + t) with semicircular scoop"),
         ("Tuck flaps ×2", "either side of the scoop"), ("Side vents", "3 oval slots per side wall"),
         ("Corner glue tabs ×4", "side wall back / front edges bond inside the back wall and the 0.62·(H + t) front wall")],
        "Donuts, pastries, cookies, cinnamon rolls, flat bakery assortments."),
    "popcorn-box": _mk(
        "Scalloped Popcorn Box", "Frustum carton", "food",
        "Flared square carton · scalloped rim",
        "Flared square-bottom movie popcorn carton: a tapered four-panel frustum with a folded base and a scalloped rim flange standing above the opening.",
        L3(130, 100, 190), "fc350",
        {"L": "Top length", "W": "Top width", "H": "Height"},
        [(130, 100, 190), (150, 115, 220), (110, 85, 160), (170, 130, 250)],
        [("Taper", "bottom rim = 0.68 × top rim"), ("Panels ×4", "trapezoid walls unfolded from the frustum"),
         ("Scallops ×4", "three semicircular bumps on every rim edge"), ("Base", "full base flap folded 90°")],
        "Movie popcorn, fries, chips, snack mixes, cotton candy, street snacks."),
    "sushi-boat-tray": _mk(
        "Sushi Boat Tray", "Flared open boat", "food",
        "Flared rounded-rectangle open boat tray",
        "A low, elongated open food boat: rounded-rectangle rims flare outward from a smaller base with a full folded base panel — the classic sushi tray silhouette.",
        L3(230, 95, 55), "eflute",
        {"L": "Top length", "W": "Top width", "H": "Height"},
        [(230, 95, 55), (260, 110, 60), (200, 85, 48), (280, 120, 68)],
        [("Taper", "bottom rim = 0.80 × top rim"), ("Panels", "20 rounded-rectangle wall facets (16 corner arcs + 4 straight)"),
         ("Base", "bottom rim polygon, fold ≈ 77° (0.80 taper)"), ("Rim", "rounded corners r = min(0.42·(W + t), 0.55·(H + t))")],
        "Sushi platters, poke bowls, appetizer boats, finger food, meal trays."),
    "hotdog-tray": _mk(
        "Hotdog Scoop Tray", "U-channel boat", "food",
        "Long open flared U-channel street-food tray",
        "Long narrow open food boat: two long walls and two short end lips flare outward at 108° from a flat base so a hotdog or sausage roll sits ready to grab.",
        L3(220, 80, 55), "eflute",
        {"L": "Length", "W": "Width", "H": "Long wall height"},
        [(220, 80, 55), (240, 90, 60), (190, 70, 48), (260, 100, 68)],
        [("Base", "(L + t) × (W + t)"), ("Long walls ×2", "height H + t, folded 108° (leaning in 18° from vertical)"),
         ("End lips ×2", "height 0.30 × (H + t), upright 90°"),
         ("Corner glue tabs ×4", "on each long wall end edge; fold 90° into the upright end-lip plane and bond inside the end lip")],
        "Hotdogs, sausage rolls, churros, corn dogs, snack boats."),
    "sandwich-wedge": _mk(
        "Sandwich Wedge Box", "Triangular wedge", "food",
        "Tall triangle wedge · sloped front + display window",
        "A tall triangular grab-and-go sandwich pack: a vertical back wall, a sloped front panel landing on the base front edge, triangular end caps and a large front display window.",
        L3(120, 65, 130), "fc350",
        {"L": "Base length", "W": "Sandwich width", "H": "Height"},
        [(120, 65, 130), (135, 72, 145), (105, 58, 115), (150, 80, 160)],
        [("Back wall", "(W + t) × (H + t)"), ("Sloped front", "length √(L² + H²) down to base front edge"),
         ("End caps ×2", "right triangles L × H"), ("Window", "0.44·slant × 0.54·W on the sloped front")],
        "Sandwiches, wraps, paninis, cake slices, tiramisu wedges."),
    "egg-carton-6": _mk(
        "6-Cup Egg Carrier", "Flat-top carrier", "food",
        "Flat-top 6-cup carrier · lock tuck + ears",
        "One-piece 6-cup egg or truffle carrier: low tray walls, a flat top deck punched with six cup cut-outs, a rounded front lock tuck and side lock ears.",
        L3(230, 150, 75), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(230, 150, 75), (250, 165, 82), (200, 130, 65), (280, 180, 90)],
        [("Base", "(L + t) × (W + t), walls H + t"), ("Cup deck", "2 rows × 3 oval cut-outs"),
         ("Lock tuck", "0.42·H front flap"), ("Lock ears ×2", "fold outside the side walls"),
         ("Corner glue tabs ×4", "side wall back / front edges bond inside the back and front walls")],
        "Eggs, chocolate truffles, cake pops, macarons, bath melts."),
    "wine-neck-carrier": _mk(
        "Wine Bottle Carrier", "Sloped-top carrier", "food",
        "Single-bottle tall carrier · sloped roof + finger grip",
        "Tall single-bottle carrier with a sloped roof (back high, front low) and a die-cut oval finger grip cut straight through the roof.",
        L3(100, 100, 330), "eflute",
        {"L": "Width", "W": "Depth", "H": "Back height"},
        [(100, 100, 330), (110, 110, 350), (95, 95, 300), (120, 120, 380)],
        [("Back wall", "(L + t) × (H + t)"), ("Front wall", "0.74·(H + t)"), ("Sides ×2", "trapezoids back H to front 0.74·H"),
         ("Sloped roof", "√(W² + drop²), hinged at back top"), ("Finger grip", "oval slot in the roof")],
        "Wine and spirit bottles, olive oil, champagne, tall gift bottles."),
    "beer-can-wrap-4": _mk(
        "4-Can Wrap Sleeve", "Clip sleeve", "food",
        "Open-ended 4-can wrap sleeve · 4 top cut-outs",
        "Open-ended wrap-around 4-can multipack sleeve: bottom, two long walls and a top deck punched with four circular can-top cut-outs plus two finger grip slots.",
        L3(165, 120, 135), "eflute",
        {"L": "Length (2 cans)", "W": "Width", "H": "Can height"},
        [(165, 120, 135), (180, 125, 140), (150, 115, 130), (190, 130, 150)],
        [("Base", "(L + t) × (W + t)"), ("Walls ×2", "length L, height H + t"), ("Top deck", "4 circular cut-outs 2 × 2"),
         ("Finger grips", "2 oval slots on the front wall"), ("Ends", "open — cans show through")],
        "Beer and soda 4-packs, sparkling cans, RTD multipacks, party packs."),
    "round-cylinder-tube": _mk(
        "Round Paper Tube", "Cylinder + slip lid", "gift",
        "Cylindrical composite tube · full wrap + slip lid",
        "Classic cylindrical paper tube: a 16-facet wrap body with a folded base disc and a slightly larger slip-lid ring with its own top disc.",
        L3(90, 90, 220), "fc350",
        {"L": "Diameter", "W": "Diameter (derived)", "H": "Height"},
        [(90, 90, 220), (100, 100, 250), (70, 70, 180), (120, 120, 300)],
        [("Body wrap", "16 panels × (π·(L + t)/16) × (H + t)"), ("Base disc", "16-gon folded 90°"),
         ("Slip lid", "ring height 0.17·H, radius + 1.2 mm"), ("Lid top", "16-gon cap")],
        "Tea tins, candles, cosmetics, posters, matcha, luxury gift tubes."),
    "oval-tube-box": _mk(
        "Oval Gift Tube", "Elliptical tube", "gift",
        "Elliptical rigid tube + matching slip lid",
        "Elliptical cross-section rigid gift tube: a 20-facet oval wrap body with a folded oval base and a matching larger slip lid with an oval top cap.",
        L3(140, 90, 200), "fc350",
        {"L": "Major diameter", "W": "Minor diameter", "H": "Height"},
        [(140, 90, 200), (160, 100, 230), (120, 80, 170), (180, 115, 260)],
        [("Body wrap", "20 oval facets × (H + t)"), ("Base cap", "oval 20-gon folded 90°"),
         ("Slip lid", "ring height 0.17·H, +1.4 mm clearance"), ("Lid top", "oval 20-gon cap")],
        "Fragrance sets, scarves, sunglasses, candles, artisan chocolates, gift tubes."),
    "coffee-bag-gusset": _mk(
        "Gusseted Coffee Bag", "Tin-tie bag", "food",
        "Flat-bottom side-gusseted bag · tin-tie top + valve",
        "Tall flat-bottom side-gusseted coffee bean bag: four panels with centre-crease gussets, four folded bottom flaps, a folded tin-tie top seal and a round degassing valve.",
        L3(120, 70, 260), "fc350",
        {"L": "Bag width", "W": "Gusset depth", "H": "Bag height"},
        [(120, 70, 260), (130, 75, 280), (100, 60, 220), (150, 85, 320)],
        [("Panels", "front / gusset / back / gusset + glue seam"), ("Bottom", "4 flat-fold flaps on two layers"),
         ("Tin-tie top", "front & back top flaps 0.5·W deep + fold creases"), ("Valve", "Ø 0.14·L degassing hole on the front")],
        "Coffee beans, loose-leaf tea, protein powder, granola, pet treats."),
    "angled-tuck-box": _mk(
        "Diagonal Lid Tuck Box", "Angled tuck carton", "beauty",
        "Sloped-top carton · diagonal roof + tuck",
        "Sloped-top perfume carton: the side walls step down from tall to low, the front and back walls follow the diagonal and a tilted roof panel hinges from the tall side with a tuck flap.",
        L3(95, 65, 150), "fc350",
        {"L": "Length", "W": "Width", "H": "Tall side height"},
        [(95, 65, 150), (105, 72, 165), (85, 58, 135), (115, 78, 180)],
        [("Walls", "tall H, low 0.64·H, diagonal front & back"), ("Roof", "√(L² + drop²), hinged on the tall side"),
         ("Tuck", "0.34·low height, tucked inside the low wall")],
        "Perfume and serum cartons, candlesticks, lipstick sets, boutique retail cartons."),
    "steep-collar-jar-box": _mk(
        "Double-Wall Jar Carton", "Stepped collar box", "beauty",
        "Double-wall base tray + inner locking collar",
        "Double-wall cosmetic jar carton: a wider low outer tray wraps a tall inner locking collar that rises above it and closes with a round-window lid to display the jar.",
        L3(110, 110, 130), "fc350",
        {"L": "Jar length", "W": "Jar width", "H": "Inner height"},
        [(110, 110, 130), (125, 125, 145), (95, 95, 115), (140, 140, 160)],
        [("Outer tray", "(L + 2·clr) × (W + 2·clr), walls 0.62·H"), ("Inner collar", "(L + t) × (W + t) full height"),
         ("Window lid", "(L) × (W), circular cut-out 0.58·min(L,W)"), ("Layer", "collar lifted one gap above the outer base")],
        "Face cream jars, candles, bath salts, honey jars, supplements, gift jars."),
    "header-bag-card": _mk(
        "Saddle Header Card", "Bag topper card", "display",
        "Folded saddle header · euro hang slot through both layers",
        "Folded saddle-header topper card that straddles a poly bag: two equal panels hinge 180° over each other with a matching euro hang slot punched through both layers.",
        L3(120, 60, 80), "fc350",
        {"L": "Card width", "W": "Topper depth (per side)", "H": "Extra header height"},
        [(120, 60, 80), (140, 70, 90), (100, 50, 70), (160, 80, 100)],
        [("Panels ×2", "(L + t) × (W + t), folded 180°"), ("Euro slot", "0.34·L × 9 mm in both panels (aligned)"),
         ("Saddle crease", "fold line 0.62·W from the top")],
        "Polybag retail headers, apparel bags, cable and accessory bags, craft packs."),
    "euro-hang-box": _mk(
        "Euro Hang Box", "Pegboard box", "display",
        "Tuck box with tall integrated back header + euro slot",
        "Retail tuck carton with a tall rounded back panel rising above the box with a euro peg slot, top lid, tuck flap and folded base.",
        L3(80, 45, 130), "fc350",
        {"L": "Width", "W": "Depth", "H": "Box height"},
        [(80, 45, 130), (90, 50, 145), (70, 40, 115), (100, 55, 160)],
        [("Panels ×4", "front / side / back+header / side + glue"), ("Header", "0.44·H tall above the back panel, euro slot"),
         ("Lid + tuck", "top lid from the front, tuck inside the back"), ("Base", "full base flap from the front panel")],
        "Small electronics, cosmetics, toys, hardware, pegboard impulse items."),
    "tear-away-display-box": _mk(
        "Tear-Away Shelf Display", "SRP carton", "display",
        "Perforated rip-open front · shelf-ready carton",
        "Retail shelf-ready carton with a perforated U-shaped rip panel and a horizontal tear strip across the front so the top front tears away to display product on shelf.",
        L3(240, 160, 180), "eflute",
        {"L": "Length", "W": "Depth", "H": "Height"},
        [(240, 160, 180), (260, 175, 195), (215, 145, 160), (290, 195, 220)],
        [("Base", "(L + t) × (W + t), four walls H + t"), ("Lid", "full lid from the back + tuck"),
         ("Rip panel", "vertical perforations at 0.10·L and 0.90·L, top at 0.16·H"), ("Tear strip", "second perforation at 0.30·H")],
        "Retail shelf-ready packs, sachets, cosmetics displays, snack cartons, promo cases."),
    "trapezoid-cosmetic-box": _mk(
        "Trapezoid Skincare Box", "Tapered lid box", "beauty",
        "Tapered trapezoid box · narrower base, flat lid",
        "Luxury skincare carton whose walls flare outward from a narrower trapezoid base to a wider top rim, closed with a flat top lid hinged on the back wall.",
        L3(120, 85, 150), "fc350",
        {"L": "Top length", "W": "Top width", "H": "Height"},
        [(120, 85, 150), (130, 92, 165), (105, 75, 135), (145, 100, 180)],
        [("Taper", "base rim = 0.78 × top rim"), ("Panels ×4", "trapezoid walls unfolded from the frustum"),
         ("Top lid", "full lid folded 90° from the back"), ("Base", "full base flap folded 90°")],
        "Skincare jars, serums, creams, perfume sets, luxury retail cartons."),
    "garment-flat-box": _mk(
        "Rounded Shirt Box", "Two-piece flat box", "apparel",
        "Wide shallow rounded-corner two-piece box",
        "Wide shallow two-piece apparel gift box: a deep rounded-corner base tray and a larger rounded lid with a hanging skirt that telescopes over the walls.",
        L3(420, 300, 70), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(420, 300, 70), (450, 320, 80), (380, 270, 62), (500, 350, 90)],
        [("Base tray", "rounded rect r 0.13·min, walls H + t"), ("Lid", "rounded rect + 2·clr, skirt 0.42·H"),
         ("Corners", "faceted rounded corners from the hull walls")],
        "Shirts, knitwear, gift apparel, boxed sets, wide flat gifts."),
    "bowtie-mailer": _mk(
        "Bow-Tie Favour Box", "Winged favour box", "gift",
        "Fold-out winged favour box · decorative bow ears",
        "Small hinged favour box with a tuck lid that carries two notched swallow-tail wing ears folded down over the side walls — a tied bow-ribbon silhouette in one piece.",
        L3(110, 110, 45), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(110, 110, 45), (120, 120, 50), (95, 95, 38), (135, 135, 56)],
        [("Base", "(L + t) × (W + t), four walls H + t"), ("Lid", "full lid from the back + front tuck"),
         ("Bow ears ×2", "0.52·L swallow-tail wings tucked 90° down over the side walls")],
        "Wedding favours, jewellery, chocolates, corporate sweets, party favours."),
    "petal-top-box": _mk(
        "Petal-Top Flower Box", "Interlocking petals", "gift",
        "Four curved petal flaps interlocking on top",
        "Square gift box whose four curved petal flaps fold in from the wall tops and overlap in layers to close as a flower — no lid, no glue, a petal rosette from above.",
        L3(120, 110, 55), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(120, 110, 55), (135, 120, 62), (105, 95, 48), (150, 135, 70)],
        [("Base", "(L + t) × (W + t), four walls H + t"), ("Petals ×4", "curved, 0.62 of the span, layered"),
         ("Closure", "all four fold 90° inward, staggered by layer gap")],
        "Jewellery, chocolates, candles, wedding favours, small luxury gifts."),
    "treasure-chest-box": _mk(
        "Treasure Chest Box", "Arched-lid chest", "gift",
        "Curved arched-lid vintage chest with side arches",
        "Vintage treasure chest favour box: rectangular base and walls, a three-facet arched lid with front skirt and matching arched side caps that close the ends of the lid.",
        L3(220, 150, 105), "eflute",
        {"L": "Length", "W": "Width", "H": "Wall height"},
        [(220, 150, 105), (240, 165, 115), (200, 135, 95), (270, 185, 130)],
        [("Tub", "(L + t) × (W + t), walls H + t"), ("Arch lid", "3 facets, 40° slopes + flat top 0.36·W"),
         ("Front skirt", "0.24·H hanging outside the front wall"), ("Side arches ×2", "attached to the side-wall tops, angle 0")],
        "Party favours, jewellery, keepsakes, chocolate chests, pirate-themed gifts."),
    "star-box": _mk(
        "Star Gift Box", "Star 2-piece", "gift",
        "5-point star two-piece gift box · base tray + lid",
        "Five-pointed star gift box in two pieces: a deep star tray folded from a prism wall strip and a larger matching star lid with its own skirt walls.",
        L3(150, 150, 70), "fc350",
        {"L": "Star width", "W": "Star height", "H": "Inner height"},
        [(150, 150, 70), (165, 165, 80), (130, 130, 60), (190, 190, 90)],
        [("Outline", "5-point star, inner radius 0.42·outer"), ("Base tray", "10 wall panels, height H + t, star base"),
         ("Lid", "scaled +3.4 mm, skirt 0.42·H, star top"), ("Wall folds", "signed turning angles (+144° / −72°)")],
        "Christmas and party favours, jewellery, soaps, confectionery, star-theme gifts."),
    "lantern-gable-box": _mk(
        "Hex Lantern Box", "Hex lantern", "gift",
        "Tall hexagonal lantern · pyramidal crown + handle",
        "Tall hexagonal lantern favour box: six wrap panels with decorative window cut-outs, a folded hex base, a six-facet tapered crown roof, hex apex cap and a die-cut carry handle.",
        L3(110, 95, 220), "fc350",
        {"L": "Across corners", "W": "Across flats (derived)", "H": "Body height"},
        [(110, 95, 220), (120, 104, 240), (100, 87, 200), (135, 117, 270)],
        [("Hex wrap", "6 panels × side (L + t)/2, height H + t"), ("Crown roof", "6 trapezoid facets, rise 0.20·H"),
         ("Apex cap", "small hexagon folded to level"), ("Handle", "die-cut tab with oval grip on the apex")],
        "Wedding and party lanterns, candles, fairy lights, tea and sweets, festive favours."),
    "corner-crush-mailer": _mk(
        "Corner-Crush Mailer", "Bumper mailer", "ecommerce",
        "E-commerce mailer · double folded corner bumper fins",
        "E-commerce mailer box with a hinged lid and tuck plus four thick corner bumper flaps folded diagonally out from the side walls to cushion impacts at every corner.",
        L3(240, 180, 80), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(240, 180, 80), (260, 200, 90), (220, 160, 72), (290, 220, 100)],
        [("Base", "(L + t) × (W + t), walls H + t"), ("Lid + tuck", "full lid from the back, 0.40·H tuck"),
         ("Corner bumpers ×4", "0.22·min(L,W) fins folded 62° out")],
        "Electronics, ceramics, glassware, subscription boxes, fragile e-commerce sends."),
    "folder-pocket-a4": _mk(
        "Presentation Folder + Pocket", "Folder + pocket", "ecommerce",
        "Presentation folder · diagonal interior document pocket",
        "Presentation folder with a hinged front cover, a back cover and a separate diagonal-edged document pocket that sits inside the back cover.",
        L3(230, 315, 30), "fc350",
        {"L": "Cover width", "W": "Cover height", "H": "Spine / pocket margin"},
        [(230, 315, 30), (245, 330, 34), (210, 297, 26), (260, 350, 38)],
        [("Covers ×2", "(L + t) × (W + t), hinged 180°"), ("Pocket", "0.84·L × 0.56·W, diagonal top edge"),
         ("Layers", "pocket sits one gap above the back, cover two gaps above")],
        "Contracts, proposals, certificates, press kits, event welcome folders."),
    "magazine-file-holder": _mk(
        "Magazine File Holder", "Desktop file", "display",
        "Open-back sloped-front desktop file organizer",
        "Desktop magazine and binder file holder: a tall back wall with a curved finger scoop, low front wall, sloped side walls with oval hand-holds and an open top.",
        L3(245, 180, 260), "eflute",
        {"L": "Width", "W": "Depth", "H": "Back height"},
        [(245, 180, 260), (260, 190, 275), (225, 165, 240), (290, 210, 300)],
        [("Base", "(L + t) × (W + t)"), ("Back wall", "(H + t) with curved 0.14·H finger scoop"),
         ("Front wall", "0.30·H"), ("Sides ×2", "sloped trapezoid walls + oval hand-holds")],
        "Magazines, binders, files, notebooks, mail, brochure display at reception."),
    "counter-easel-stand": _mk(
        "Counter Easel Stand", "Tabletop easel", "display",
        "Die-cut retail tabletop display board with folding rear leg",
        "Die-cut retail tabletop easel: a vertical display board with a die-cut window and hang slot, hinged to a floor foot and propped by a folding rear easel leg.",
        L3(210, 125, 290), "eflute",
        {"L": "Board width", "W": "Foot depth", "H": "Board height"},
        [(210, 125, 290), (230, 140, 310), (190, 115, 265), (250, 150, 340)],
        [("Foot", "(L + t) × (W + t) on the table"), ("Board", "(L + t) × (H + t) upright, rounded top corners"),
         ("Rear leg", "hinged at board top, folds to the foot rear"), ("Window + slot", "rounded display window + oval hang slot")],
        "Countertop promotions, price cards, menu boards, photo displays, tabletop signage."),
    "bin-divider-tote": _mk(
        "Parts Bin Divider Tote", "Warehouse bin", "shipping",
        "Heavy-duty warehouse picking bin · scoop front + 2 dividers",
        "Heavy-duty warehouse parts picking bin: tall back wall, low front wall with a wide U-shaped scoop opening, sloped side walls with hand-holds and two drop-in divider panels.",
        L3(400, 300, 200), "bflute",
        {"L": "Length", "W": "Depth", "H": "Back height"},
        [(400, 300, 200), (420, 315, 215), (360, 270, 180), (460, 345, 240)],
        [("Base", "(L + t) × (W + t)"), ("Back wall", "H + t"), ("Scoop front", "0.58·H with U-scoop 0.48·front"),
         ("Sides ×2", "sloped back H to front 0.58·H + hand-holds"), ("Dividers ×2", "0.82·H panels at 1/3 and 2/3 length")],
        "Parts picking, parts storage, picking shelves, works-in-progress bins, warehouse kits."),
}


BUILDERS = {
    "macaron-sleeve-tray": _build_macaron_sleeve_tray,
    "cupcake-carrier-4": _build_cupcake_carrier_4,
    "donut-flat-box": _build_donut_flat_box,
    "popcorn-box": _build_popcorn_box,
    "sushi-boat-tray": _build_sushi_boat_tray,
    "hotdog-tray": _build_hotdog_tray,
    "sandwich-wedge": _build_sandwich_wedge,
    "egg-carton-6": _build_egg_carton_6,
    "wine-neck-carrier": _build_wine_neck_carrier,
    "beer-can-wrap-4": _build_beer_can_wrap_4,
    "round-cylinder-tube": _build_round_cylinder_tube,
    "oval-tube-box": _build_oval_tube_box,
    "coffee-bag-gusset": _build_coffee_bag_gusset,
    "angled-tuck-box": _build_angled_tuck_box,
    "steep-collar-jar-box": _build_steep_collar_jar_box,
    "header-bag-card": _build_header_bag_card,
    "euro-hang-box": _build_euro_hang_box,
    "tear-away-display-box": _build_tear_away_display_box,
    "trapezoid-cosmetic-box": _build_trapezoid_cosmetic_box,
    "garment-flat-box": _build_garment_flat_box,
    "bowtie-mailer": _build_bowtie_mailer,
    "petal-top-box": _build_petal_top_box,
    "treasure-chest-box": _build_treasure_chest_box,
    "star-box": _build_star_box,
    "lantern-gable-box": _build_lantern_gable_box,
    "corner-crush-mailer": _build_corner_crush_mailer,
    "folder-pocket-a4": _build_folder_pocket_a4,
    "magazine-file-holder": _build_magazine_file_holder,
    "counter-easel-stand": _build_counter_easel_stand,
    "bin-divider-tote": _build_bin_divider_tote,
}

# Structures whose fold height runs along the flat sheet's y axis (3D viewer turns them upright)
TUBE = {
    "popcorn-box", "sushi-boat-tray", "coffee-bag-gusset", "round-cylinder-tube", "oval-tube-box",
    "euro-hang-box", "trapezoid-cosmetic-box", "star-box", "lantern-gable-box",
}

# Flat-folded pieces (stay flat at 100%, like an envelope)
FLAT = {"header-bag-card", "folder-pocket-a4"}

# Derived second dimension (across corners -> across flats) and its label
DERIVED = {
    "lantern-gable-box": (math.sqrt(3) / 2.0, "ACROSS FLATS"),
}


def register():
    """Merge the Wave 2 structures into the geometry engine (idempotent)."""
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
