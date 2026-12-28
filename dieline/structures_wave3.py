"""ParcelDie Wave 3 structural expansion (FINAL): 25 more genuinely distinct packaging structures.

Every builder returns the same result dict the geometry engine expects:
    {"faces": [...], "holes": [...], "extra_folds": [...], (optional) "perf": [...],
     "model_parts": [...], (optional) "tilt_x": degrees}

Wave 0 (17) + Wave 1 (28) + Wave 2 (30) = 75 base structures are untouched; this module adds
#76-#100, completing 100 distinct parametric structures:
  E-commerce / electronics / luxury rigid : phone-box-telescope, watch-pillow-box, eyeglasses-case-box,
                                            double-lid-mailer, cube-gift-box, frame-window-box
  Food, bakery & beverage                 : cake-carrier-tall, bento-lunch-box, pizza-slice-tray,
                                            cookie-window-carton, ice-cream-cone-holder, juice-tetra-gable
  Cosmetics, health & pharma              : dropper-serum-box, lipstick-slim-carton, soap-band-belly,
                                            blister-pharma-carton, gift-set-duo-tray
  Retail, apparel & office                : shoe-box-hinged, tie-belt-sleeve, business-card-box,
                                            envelope-clasp-mailer
  Industrial, shipping & display          : pallet-tray-collar, shipping-divider-box,
                                            tier-step-display, hang-tab-sleeve
"""
from __future__ import annotations

import math

from . import geometry as g
from . import structures_wave1 as w1
from . import structures_wave2 as w2

_f = w1._f
_gap = w1._gap
_rect = w1._rect
_rrect = w1._rrect
_stadium = w1._stadium
_ellipse = w1._ellipse
_rounded_outer = w1._rounded_outer
_open_tray = w1._open_tray

_p = w2._p
_bbox = w2._bbox
_tile_after = w2._tile_after
_raw_centroids = w2._raw_centroids
_shift_faces = w2._shift_faces
_divider_x = w2._divider_x
_divider_y = w2._divider_y
_ring_specs = w1._ring_specs
_rect_pts = w1._rect_pts
_ngon_pts = w1._ngon_pts
_mk = w1._mk
L3 = w1.L3


def _r_outer(x0, x1, y_hinge, y_outer, rc, n=4):
    """Rectangle x0..x1 between y_hinge and y_outer with rounded corners on the outer edge only
    (works for both outer directions, unlike the older wave 1 helper)."""
    rc = max(0.0, min(rc, (x1 - x0) / 2.0 - 1e-6, abs(y_outer - y_hinge) * 0.49))
    s = 1.0 if y_outer > y_hinge else -1.0
    if rc < 1e-6:
        return _p([(x0, y_hinge), (x0, y_outer), (x1, y_outer), (x1, y_hinge)])
    pts = [(x0, y_hinge), (x0, y_outer - s * rc)]
    for k in range(1, n + 1):
        th = math.pi - s * (math.pi / 2.0) * k / float(n)
        pts.append((x0 + rc + rc * math.cos(th), (y_outer - s * rc) + rc * math.sin(th)))
    Cx, Cy = x1 - rc, y_outer - s * rc
    for k in range(0, n + 1):
        th = s * (math.pi / 2.0) * (1.0 - k / float(n))
        pts.append((Cx + rc * math.cos(th), Cy + rc * math.sin(th)))
    pts.append((x1, y_hinge))
    return _p(pts)


def _tuck_face(parent, x0, x1, y_hinge, depth, t, fid="tuck", label="TUCK FLAP", inset_x=0.0):
    """Tuck flap attached along a horizontal hinge at y_hinge, folding into the wall below it."""
    gap = _gap(t)
    pts = _r_outer(x0 + inset_x, x1 - inset_x, y_hinge, y_hinge - depth,
                   min(8.0, depth * 0.3, (x1 - x0) * 0.06), n=4)
    return _f(fid, label, pts, parent=parent, hinge=((x0 + inset_x, y_hinge), (x1 - inset_x, y_hinge)),
              angle=90.0, lift=gap * 1.5)


# --------------------------------------------------------------------------- tiny helpers

def _face_bbox(faces, fid):
    for fc in faces:
        if fc["id"] == fid:
            xs = [p[0] for p in fc["poly"]]
            ys = [p[1] for p in fc["poly"]]
            return min(xs), min(ys), max(xs), max(ys)
    raise KeyError(fid)


def _top_dip_wall(x0, x1, y_hinge, y_outer, dip, span, n=16):
    """Wall rectangle with a smooth scoop dip cut out of its free (top) edge."""
    cx = (x0 + x1) / 2.0
    s = 1.0 if y_outer > y_hinge else -1.0
    span = min(span, (x1 - x0) * 0.84)
    xa, xb = cx - span / 2.0, cx + span / 2.0
    pts = [(x0, y_hinge), (x0, y_outer), (xa, y_outer)]
    for k in range(1, n):
        u = k / float(n)
        pts.append((xa + span * u, y_outer - s * dip * math.sin(math.pi * u)))
    pts += [(xb, y_outer), (x1, y_outer), (x1, y_hinge)]
    return _p(pts)


def _arch_window(cx, y_bot, y_top, hw, rb, n=18):
    """Rectangular display window with rounded bottom corners and an arched top."""
    rb = max(0.0, min(rb, hw * 0.6, (y_bot - y_top) * 0.35))
    arch_h = min(hw * 0.92, (y_bot - y_top) * 0.52)
    ys = y_top + arch_h
    pts = [(cx - hw, y_bot - rb)]
    pts.append((cx - hw + rb, y_bot))
    pts.append((cx + hw - rb, y_bot))
    pts.append((cx + hw, y_bot - rb))
    pts.append((cx + hw, ys))
    for k in range(1, n):
        a = math.pi * k / float(n)
        pts.append((cx + hw * math.cos(a), ys - arch_h * math.sin(a)))
    pts.append((cx - hw, ys))
    return pts


def _base_walls(prefix, Lm, Wm, Hm, part="main", print_front=True, t=0.4):
    """Base panel + four walls of equal height Hm (base on the floor at z=0) + corner glue tabs."""
    faces = []
    faces.append(_f(prefix + "base", "BASE", _rect(0, 0, Lm, Wm), part=part))
    faces.append(_f(prefix + "back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent=prefix + "base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0, part=part))
    faces.append(_f(prefix + "front", "FRONT WALL", _rect(0, Wm, Lm, Wm + Hm), parent=prefix + "base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, part=part, print=print_front))
    faces.append(_f(prefix + "left", "SIDE WALL", _rect(-Hm, 0, 0, Wm), parent=prefix + "base",
                    hinge=((0, 0), (0, Wm)), angle=90.0, part=part))
    faces.append(_f(prefix + "right", "SIDE WALL", _rect(Lm, 0, Lm + Hm, Wm), parent=prefix + "base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0, part=part))
    faces += w1._corner_glue_tabs(prefix, 0.0, 0.0, Lm, Wm, Hm, Hm, 90.0, t, part=part)
    return faces


def _add_bottom_tuck(faces, Lm, Wm, Hm, x, t, closure_d, tuck_d, tuck_w, dust_d, on="back"):
    """Bottom closure + tuck + dust flaps for a 4-panel tube carton (matches _tuck_body)."""
    gap = _gap(t)
    if on == "back":
        bpid, bxa = "back", x[2]
    else:
        bpid, bxa = "front", x[0]
    faces.append(_f("bot_closure", "BOTTOM", _rect(bxa, Hm, bxa + Lm, Hm + closure_d), parent=bpid,
                    hinge=((bxa, Hm), (bxa + Lm, Hm)), angle=90.0))
    btx0 = bxa + (Lm - tuck_w) / 2.0
    faces.append(_f("bot_tuck", "TUCK", _rect(btx0, Hm + closure_d, btx0 + tuck_w, Hm + closure_d + tuck_d),
                    parent="bot_closure", hinge=((btx0, Hm + closure_d), (btx0 + tuck_w, Hm + closure_d)),
                    angle=90.0, small=True))
    for pid, xa, xb in (("side_l", x[1], x[2]), ("side_r", x[3], x[4])):
        c = min(dust_d * 0.3, 0.2 * (xb - xa))
        poly = [(xa, Hm), (xa, Hm + dust_d - c), (xa + c, Hm + dust_d), (xb - c, Hm + dust_d),
                (xb, Hm + dust_d - c), (xb, Hm)]
        faces.append(_f("bot_dust_" + pid, "DUST", poly, parent=pid, hinge=((xa, Hm), (xb, Hm)),
                        angle=90.0, small=True, nudge=(0.0, gap, 0.0)))


# =========================================================================== 1. phone box telescope

def _build_phone_box_telescope(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    clr = 1.2
    # ---- body: tall tight fit open tray ----
    body = _open_tray(Lm, Wm, Hm, 90.0, "base", "b_", t)
    for fc in body:
        if fc["id"] == "b_front":
            fc["print"] = True
    # ---- inner shallow cradle tray (holds the phone off the floor) ----
    Lc = max(10.0, Lm - 2 * t - 1.4)
    Wc = max(10.0, Wm - 2 * t - 1.4)
    hc = max(6.0, 0.20 * Hm)
    cradle = _open_tray(Lc, Wc, hc, 90.0, "cradle", "c_", t)
    _tile_after(cradle, body)
    # ---- lid: deep-skirted telescope cover (slightly larger, slides over the top) ----
    hl = max(8.0, 0.34 * Hm)
    Ll = Lm + 2 * t + clr
    Wl = Wm + 2 * t + clr
    lid = _open_tray(Ll, Wl, hl, -90.0, "lid", "l_", t)
    for fc in lid:
        if fc["id"] == "l_base":
            fc["print"] = True
    _tile_after(lid, body + cradle)
    # finger pull notch on the lid top (shallow scoop cut as an opening near the front edge)
    lx0, ly0, lx1, ly1 = _face_bbox(lid, "l_base")
    holes = [{"points": _stadium((lx0 + lx1) / 2.0, ly1 - 0.12 * Wl, min(0.30 * Ll, 34.0), min(8.0, 0.12 * Wl), n=8),
              "face": "l_base", "kind": "thumb"}]
    faces = body + cradle + lid
    cen, _raw = _raw_centroids(faces)
    bc = cen["b_base"]
    cc = cen["c_base"]
    cradle_off = (bc[0] - cc[0], bc[1] - cc[1], gap)
    parts = [
        {"id": "base", "root": "b_base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "lid", "root": "l_base", "assembled": None, "z_lift": Hm + gap},
        {"id": "cradle", "root": "c_base", "assembled": list(cradle_off)},
    ]
    return {"faces": faces, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 2. watch pillow box

def _build_watch_pillow_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    main = _base_walls("", Lm, Wm, Hm, t=t)
    # hinged lid on the back wall top with a rounded display window + clasp + front tuck
    y0 = -Hm
    y1 = y0 - Wm
    main.append(_f("lid", "LID", _rect(0, y1, Lm, y0), parent="back",
                   hinge=((0, y0), (Lm, y0)), angle=90.0, print=True))
    wx0, wx1 = 0.16 * Lm, 0.84 * Lm
    wy0, wy1 = y1 + 0.16 * Wm, y0 - 0.16 * Wm
    holes = [{"points": _rrect(wx0, wy0, wx1, wy1, min(10.0, 0.12 * (wx1 - wx0)), n=4),
              "face": "lid", "kind": "window"}]
    tw = 0.34 * Lm
    tx0 = (Lm - tw) / 2.0
    td = min(0.30 * Hm, 0.55 * Wm)
    main.append(_tuck_face("lid", tx0, tx0 + tw, y1, td, t, fid="clasp", label="CLASP", inset_x=0.0))
    # raised inner plinth (separate part): a small low tray centered on the box floor
    Lp = 0.56 * L
    Wp = 0.56 * W
    hp = max(8.0, 0.44 * Hm)
    plinth = _open_tray(Lp + t, Wp + t, hp, 90.0, "plinth", "p_", t)
    for fc in plinth:
        if fc["id"] == "p_base":
            fc["print"] = True
    _tile_after(plinth, main)
    faces = main + plinth
    cen, _raw = _raw_centroids(faces)
    bc = cen["base"]
    pc = cen["p_base"]
    off = (bc[0] - pc[0], bc[1] - pc[1], gap)
    parts = [
        {"id": "main", "root": "base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "plinth", "root": "p_base", "assembled": list(off)},
    ]
    return {"faces": faces, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 3. eyeglasses case box

def _build_eyeglasses_case_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    hf = 0.84 * Hm
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    # front wall with a centred pinch notch scooped out of its top edge
    span = min(0.34 * Lm, 0.6 * Wm + 24.0)
    dip = min(0.30 * hf, 0.34 * Wm)
    faces.append(_f("front", "FRONT WALL", _top_dip_wall(0.0, Lm, Wm, Wm + hf, dip, span),
                    parent="base", hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # corner glue tabs bond the walls at all four corners
    faces += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, Hm, Hm, 90.0, t)
    y0 = -Hm
    y1 = y0 - Wm
    faces.append(_f("lid", "LID", _rect(0, y1, Lm, y0), parent="back",
                    hinge=((0, y0), (Lm, y0)), angle=90.0, print=True))
    # long oval display window in the lid
    holes = [{"points": _ellipse(Lm / 2.0, (y0 + y1) / 2.0, 0.34 * Lm, 0.27 * Wm, n=24),
              "face": "lid", "kind": "window"}]
    # front tuck flap hangs outside the (notched) front wall and reaches 5 mm past its lock slit
    # (the old 0.34·Hm tuck stopped 7 mm short of the slit -> orphan slit, 2026-12-25)
    tw = 0.46 * Lm
    tx0 = (Lm - tw) / 2.0
    td = min(0.62 * Hm, 0.72 * Wm)
    faces.append(_tuck_face("lid", tx0, tx0 + tw, y1, td, t, fid="tuck", label="TUCK FLAP",
                            inset_x=min(6.0, tw * 0.08)))
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 4. double-lid mailer

def _build_double_lid_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    faces = _base_walls("", Lm, Wm, Hm, t=t)
    y0 = -Hm
    y1 = y0 - Wm
    faces.append(_f("lid", "LID", _rect(0, y1, Lm, y0), parent="back",
                    hinge=((0, y0), (Lm, y0)), angle=90.0, print=True))
    # twin front tuck flaps (outbound + return) side by side with a central finger gap
    gap_w = max(16.0, 0.09 * Lm)
    tuck_w = (Lm - gap_w) / 2.0 - 0.04 * Lm
    td = min(0.42 * Hm, 0.70 * Wm)
    x_l = 0.04 * Lm
    x_r = Lm - 0.04 * Lm - tuck_w
    faces.append(_tuck_face("lid", x_l, x_l + tuck_w, y1, td, t, fid="tuck_a", label="TUCK A",
                            inset_x=min(4.0, tuck_w * 0.08)))
    faces.append(_tuck_face("lid", x_r, x_r + tuck_w, y1, td, t, fid="tuck_b", label="TUCK B",
                            inset_x=min(4.0, tuck_w * 0.08)))
    # twin peel-seal tear strips across the lid (two parallel pairs of perforations)
    perf = []
    for fr in (0.30, 0.56):
        ya = y1 + Wm * fr
        yb = ya + min(14.0, 0.09 * Wm)
        perf.append({"points": [[3.0, ya], [Lm - 3.0, ya]], "face": "lid"})
        perf.append({"points": [[3.0, yb], [Lm - 3.0, yb]], "face": "lid"})
    # return tear line across the front wall
    fy = Wm + 0.36 * Hm
    fyb = fy + min(12.0, 0.10 * Hm)
    perf.append({"points": [[4.0, fy], [Lm - 4.0, fy]], "face": "front"})
    perf.append({"points": [[4.0, fyb], [Lm - 4.0, fyb]], "face": "front"})
    return {"faces": faces, "holes": [], "extra_folds": [], "perf": perf}


# =========================================================================== 5. cube gift box

def _build_cube_gift_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    clr = 1.0
    base = _open_tray(Lm, Wm, Hm, 90.0, "base", "b_", t)
    for fc in base:
        if fc["id"] == "b_front":
            fc["print"] = True
    # fitted lid: inverted tray a hair larger than the base walls
    hl = max(8.0, 0.42 * Hm)
    Ll = Lm + 2 * t + clr
    Wl = Wm + 2 * t + clr
    lid = _open_tray(Ll, Wl, hl, -90.0, "lid", "l_", t)
    for fc in lid:
        if fc["id"] == "l_base":
            fc["print"] = True
    _tile_after(lid, base)
    # ribbon slots: vertical stadium slots on each base wall near the corners
    sw = max(2.6, min(6.0, 0.05 * min(Lm, Wm)))
    sh = min(0.44 * Hm, 46.0)
    holes = []
    for fid in ("b_front", "b_back"):
        x0, y0, x1, y1 = _face_bbox(base, fid)
        cy = (y0 + y1) / 2.0
        for fx in (0.11, 0.89):
            holes.append({"points": _stadium(x0 + (x1 - x0) * fx, cy, sw, sh, n=8), "face": fid, "kind": "ribbon"})
    for fid, faces_ref in (("b_left", base), ("b_right", base)):
        x0, y0, x1, y1 = _face_bbox(faces_ref, fid)
        cx = (x0 + x1) / 2.0
        for fy in (0.13, 0.87):
            holes.append({"points": _stadium(cx, y0 + (y1 - y0) * fy, sw, min(0.30 * (y1 - y0), sh), n=8),
                          "face": fid, "kind": "ribbon"})
    # lid top ribbon cross creases + centre bow slot
    lx0, ly0, lx1, ly1 = _face_bbox(lid, "l_base")
    extra_folds = [
        {"points": [[lx0 + 2.0, (ly0 + ly1) / 2.0], [lx1 - 2.0, (ly0 + ly1) / 2.0]], "kind": "crease"},
        {"points": [[(lx0 + lx1) / 2.0, ly0 + 2.0], [(lx0 + lx1) / 2.0, ly1 - 2.0]], "kind": "crease"},
    ]
    holes.append({"points": _stadium((lx0 + lx1) / 2.0, (ly0 + ly1) / 2.0, min(0.20 * (lx1 - lx0), 30.0),
                                     min(6.0, 0.05 * (ly1 - ly0)), n=8),
                  "face": "l_base", "kind": "ribbon"})
    parts = [
        {"id": "base", "root": "b_base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "lid", "root": "l_base", "assembled": None, "z_lift": Hm + gap},
    ]
    return {"faces": base + lid, "holes": holes, "extra_folds": extra_folds, "model_parts": parts}


# =========================================================================== 6. frame window box

def _build_frame_window_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    main = []
    main.append(_f("base", "BACK PANEL", _rect(0, 0, Lm, Wm)))
    main.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                   hinge=((0, 0), (Lm, 0)), angle=90.0))
    main.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + Hm), parent="base",
                   hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    main.append(_f("left", "SIDE WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                   hinge=((0, 0), (0, Wm)), angle=90.0))
    main.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                   hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # corner glue tabs bond the frame-box walls at all four corners
    main += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, Hm, Hm, 90.0, t)
    y0 = -Hm
    y1 = y0 - Wm
    main.append(_f("lid", "FRAME BEZEL", _rect(0, y1, Lm, y0), parent="back",
                   hinge=((0, y0), (Lm, y0)), angle=90.0, print=True))
    holes = [{"points": _rrect(0.15 * Lm, y1 + 0.15 * Wm, 0.85 * Lm, y0 - 0.15 * Wm,
                               min(10.0, 0.04 * min(Lm, Wm)), n=4),
              "face": "lid", "kind": "window"}]
    # second (inset) frame ring: separate part stacked just above the lid frame = double-wall bezel
    bw, bh = 0.90 * Lm, 0.90 * Wm
    bezel = [_f("bezel", "INNER BEZEL", _rect(0, 0, bw, bh), part="bezel", print=True)]
    _tile_after(bezel, main)
    bx0, by0, bx1, by1 = _face_bbox(bezel, "bezel")
    holes.append({"points": _rrect(bx0 + 0.075 * bw, by0 + 0.075 * bh, bx1 - 0.075 * bw, by1 - 0.075 * bh,
                                   min(9.0, 0.035 * min(bw, bh)), n=4),
                  "face": "bezel", "kind": "window"})
    faces = main + bezel
    cen, _raw = _raw_centroids(faces)
    bc = cen["base"]
    zc = cen["bezel"]
    off = (bc[0] - zc[0], bc[1] - zc[1], Hm + 2.0 * gap)
    parts = [
        {"id": "main", "root": "base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "bezel", "root": "bezel", "assembled": list(off)},
    ]
    return {"faces": faces, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 7. cake carrier tall


def _rim_with_thumb(x0, y0, x1, y1, outer_side, dip, span, n=12):
    """Tray rim rectangle with a shallow smooth thumb scoop on its outer vertical edge.

    outer_side = -1: outer (top) edge is x = x0 — scoop dips toward +x (left rim)
    outer_side = +1: outer (top) edge is x = x1 — scoop dips toward -x (right rim)
    Folded 90° up, the scoop becomes a finger notch in the top edge so a baker can lift the cake board.
    """
    xe = x0 if outer_side < 0 else x1
    ymid = (y0 + y1) / 2.0
    span = min(span, (y1 - y0) * 0.8)
    ya, yb = ymid - span / 2.0, ymid + span / 2.0
    sgn = 1.0 if outer_side < 0 else -1.0
    if outer_side < 0:
        pts = [(x1, y0), (x1, y1), (xe, y1), (xe, yb)]
        for k in range(1, n):
            u = k / float(n)
            pts.append((xe + sgn * dip * math.sin(math.pi * u), yb + (ya - yb) * u))
        pts += [(xe, ya), (xe, y0)]
    else:
        pts = [(x0, y0), (x0, y1), (xe, y1), (xe, yb)]
        for k in range(1, n):
            u = k / float(n)
            pts.append((xe + sgn * dip * math.sin(math.pi * u), yb + (ya - yb) * u))
        pts += [(xe, ya), (xe, y0)]
    return _p(pts)


def _build_cake_carrier_tall(L, W, H, t):
    """Tall bakery cake box — 2-piece: lift-off hood (top carry handle) + separate cake tray.

    2026-12-25 2-piece rebuild (Twosome Place / Paris Baguette style):
      * TRAY (part "tray"): flat base (L + t) × (W + t) + low upturned rim (16..28 mm) on all four
        sides, two shallow thumb scoops on the left / right rim, 4 corner glue tabs;
      * HOOD (part "hood"): roof panel (L + t + 2·clr) × (W + t + 2·clr) with 4 full-height walls
        (H + t) folding DOWN from the roof edges + 4 corner glue tabs — a one-piece glued hood —
        and a centred dog-bone carry-handle opening cut in the roof;
      * HANDLE (part "handle"): separate arch band blank (foot strip + arch) standing upright on
        the roof, centred over the dog-bone opening.
    Clearance clr = 1.5·t (clamped 2..3 mm) per side between the hood inner wall and the tray
    outer wall, so the hood drops straight down over the tray without touching it.
    3D choreography: rims / walls / handle fold in place -> the hood (with the handle riding on
    its roof) rises straight up from its own blank, glides across at hover height directly above
    the tray, then settles straight down over the tray.
    """
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    clr = max(2.0, min(3.0, 1.5 * t))            # hood-to-tray clearance per side (2.25 mm e-flute)
    Lh, Wh = Lm + 2.0 * clr, Wm + 2.0 * clr      # hood roof panel = hood inner footprint
    Hh = Hm                                       # hood wall height: table (z=0) up to the roof
    rh = min(28.0, max(16.0, 0.16 * H))          # tray rim height
    hover = 72.0                                  # hood hover height above its seated position
    lift_handle = 25.0                            # handle floats this much higher than the hood roof

    # ---------------------------------------------------------------- Part 1: bottom cake tray
    # the tray tile IS the assembly frame (its assembled offset is zero)
    tfaces = []
    tfaces.append(_f("t_base", "TRAY BASE", _rect(0, 0, Lm, Wm), part="tray", print=True))
    tfaces.append(_f("t_back", "BACK RIM", _rect(0, -rh, Lm, 0), parent="t_base",
                     hinge=((0, 0), (Lm, 0)), angle=90.0, part="tray"))
    tfaces.append(_f("t_front", "FRONT RIM", _rect(0, Wm, Lm, Wm + rh), parent="t_base",
                     hinge=((0, Wm), (Lm, Wm)), angle=90.0, part="tray"))
    thumb_dip = min(0.55 * rh, 10.0)
    thumb_span = min(90.0, 0.40 * Wm)
    tfaces.append(_f("t_left", "SIDE RIM", _rim_with_thumb(-rh, 0, 0, Wm, -1, thumb_dip, thumb_span),
                     parent="t_base", hinge=((0, 0), (0, Wm)), angle=90.0, part="tray",
                     label_pos=(-rh / 2.0, Wm * 0.25)))
    tfaces.append(_f("t_right", "SIDE RIM", _rim_with_thumb(Lm, 0, Lm + rh, Wm, +1, thumb_dip, thumb_span),
                     parent="t_base", hinge=((Lm, 0), (Lm, Wm)), angle=90.0, part="tray",
                     label_pos=(Lm + rh / 2.0, Wm * 0.25)))
    tfaces += w1._corner_glue_tabs("t_", 0.0, 0.0, Lm, Wm, rh, rh, 90.0, t, part="tray")

    # ---------------------------------------------------------------- Part 2: lift-off hood
    # roof in the middle, 4 walls folding DOWN (-90°) around its edges -> inverted tray
    hfaces = []
    hfaces.append(_f("roof", "ROOF / TOP", _rect(0, 0, Lh, Wh), part="hood", print=True,
                     label_pos=(Lh / 2.0, Wh * 0.22)))
    hfaces.append(_f("h_back", "BACK WALL", _rect(0, -Hh, Lh, 0), parent="roof",
                     hinge=((0, 0), (Lh, 0)), angle=-90.0, part="hood"))
    hfaces.append(_f("h_front", "FRONT WALL", _rect(0, Wh, Lh, Wh + Hh), parent="roof",
                     hinge=((0, Wh), (Lh, Wh)), angle=-90.0, part="hood", print=True))
    hfaces.append(_f("h_left", "SIDE WALL", _rect(-Hh, 0, 0, Wh), parent="roof",
                     hinge=((0, 0), (0, Wh)), angle=-90.0, part="hood"))
    hfaces.append(_f("h_right", "SIDE WALL", _rect(Lh, 0, Lh + Hh, Wh), parent="roof",
                     hinge=((Lh, 0), (Lh, Wh)), angle=-90.0, part="hood"))
    hfaces += w1._corner_glue_tabs("h_", 0.0, 0.0, Lh, Wh, Hh, Hh, -90.0, t, part="hood")
    # centred dog-bone carry-handle opening in the roof
    slot_w = min(122.0, 0.50 * Lh)
    slot_h = min(26.0, 0.14 * Wh)
    holes = [{"points": g.bone_loop(Lh / 2.0, Wh / 2.0, slot_w, slot_h, n=8, arc=10, bar=0.62),
              "face": "roof", "kind": "handle"}]

    # ---------------------------------------------------------------- Part 3: upright carry handle
    h_out_w = min(110.0, 0.5 * Lh)
    h_strap = max(10.0, min(16.0, 0.15 * h_out_w))
    h_h = min(70.0, 0.5 * Hh)
    rd = min(14.0, h_strap * 0.85)
    ri = min(6.0, rd * 0.5)
    hp = [(0.0, 0.0), (0.0, -h_h + rd)]
    for k in range(1, 7):              # outer top-left round corner (left side -> top)
        th = math.pi + (math.pi / 2.0) * k / 6.0
        hp.append((rd + rd * math.cos(th), -h_h + rd + rd * math.sin(th)))
    hp.append((h_out_w - rd, -h_h))
    for k in range(1, 7):              # outer top-right round corner (top -> right side)
        th = -math.pi / 2.0 + (math.pi / 2.0) * k / 6.0
        hp.append((h_out_w - rd + rd * math.cos(th), -h_h + rd + rd * math.sin(th)))
    hp += [(h_out_w, 0.0), (h_out_w - h_strap, 0.0),
           (h_out_w - h_strap, -h_h + h_strap + ri)]
    for k in range(1, 5):              # inner top-right corner (right leg -> inner top)
        th = -(math.pi / 2.0) * k / 4.0
        hp.append((h_out_w - h_strap - ri + ri * math.cos(th), -h_h + h_strap + ri + ri * math.sin(th)))
    hp.append((h_strap + ri, -h_h + h_strap))
    for k in range(1, 5):              # inner top-left corner (inner top -> left leg)
        th = -math.pi / 2.0 - (math.pi / 2.0) * k / 4.0
        hp.append((h_strap + ri + ri * math.cos(th), -h_h + h_strap + ri + ri * math.sin(th)))
    hp.append((h_strap, 0.0))
    foot_d = 7.0
    h_foot = _f("h_foot", "HANDLE FOOT", _rect(0.0, 0.0, h_strap, foot_d), part="handle", small=True,
                nudge=(0.0, 0.0, gap * 1.5))
    h_handle = _f("handle", "CARRY HANDLE", _p(hp), parent="h_foot",
                  hinge=((0.0, 0.0), (h_strap, 0.0)), angle=90.0, part="handle",
                  label_pos=(h_out_w / 2.0, -h_h * 0.64))
    kfaces = [h_foot, h_handle]

    # ---------------------------------------------------------------- flat sheet: HOOD | TRAY | HANDLE
    hb = _bbox(hfaces)
    tb = _bbox(tfaces)
    kb = _bbox(kfaces)
    gap_tile = max(30.0, min(50.0, 0.055 * Lm))
    hy_mid = (hb[1] + hb[3]) / 2.0
    tx = hb[2] + gap_tile - tb[0]
    ty = hy_mid - (tb[1] + tb[3]) / 2.0
    _shift_faces(tfaces, tx, ty)
    tb = _bbox(tfaces)
    kx = tb[2] + gap_tile - kb[0]
    ky = hy_mid - (kb[1] + kb[3]) / 2.0
    _shift_faces(kfaces, kx, ky)

    # ---------------------------------------------------------------- assembled offsets (model y-up)
    Cx = tx + Lm / 2.0                       # tray (assembly) centre
    Cy = -(ty + Wm / 2.0)
    h_off = [Cx - Lh / 2.0, Cy + Wh / 2.0, Hh]       # hood roof lands centred over the tray, z = Hh
    kraw = w1._fold_raw(kfaces)
    ap = kraw["handle"]
    ax0, ax1 = min(p[0] for p in ap), max(p[0] for p in ap)
    ay0, ay1 = min(p[1] for p in ap), max(p[1] for p in ap)
    az0 = min(p[2] for p in ap)
    k_off = [Cx - (ax0 + ax1) / 2.0, Cy - (ay0 + ay1) / 2.0, Hh - az0]

    faces = tfaces + hfaces + kfaces
    parts = [
        {"id": "tray", "root": "t_base", "assembled": [0.0, 0.0, 0.0]},
        # hood: stand up on the table in its own blank -> rise to hover height -> glide across above
        # the tray -> settle straight down over the tray (4 eased stages inside [0.30, 0.98])
        {"id": "hood", "root": "roof", "assembled": h_off, "fs": 0.30, "fe": 0.98,
         "waypoints": [[0.0, 0.0, Hh], [0.0, 0.0, Hh + hover], [h_off[0], h_off[1], Hh + hover]]},
        # handle: folds in place on the table -> rises with the hood, floating `lift_handle` higher
        # so it passes above the roof -> glides over the roof centre -> lands on the roof
        {"id": "handle", "root": "h_foot", "assembled": k_off, "fs": 0.30, "fe": 0.98,
         "waypoints": [[0.0, 0.0, 0.0], [0.0, 0.0, k_off[2] + hover + lift_handle],
                       [k_off[0], k_off[1], k_off[2] + hover + lift_handle]]},
    ]

    # ---------------------------------------------------------------- handcrafted fold choreography
    wins = {"h_back": (0.08, 0.30), "h_front": (0.08, 0.30), "h_left": (0.08, 0.30),
            "h_right": (0.08, 0.30), "handle": (0.04, 0.24)}
    for fc in faces:
        fid = fc["id"]
        if fid in wins:
            fc["fold_s"], fc["fold_e"] = wins[fid]
        elif fid.startswith("t_tab") or fid.startswith("h_tab"):
            fc["fold_s"], fc["fold_e"] = (0.02, 0.14)
        elif fid.startswith("t_") and fc.get("parent") == "t_base":
            fc["fold_s"], fc["fold_e"] = (0.06, 0.26)
    return {"faces": faces, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 8. bento lunch box

def _build_bento_lunch_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    faces = _base_walls("", Lm, Wm, Hm, t=t)
    y1 = -Hm
    y0 = y1 - Wm
    faces.append(_f("lid", "LID", _rect(0, y0, Lm, y1), parent="back",
                    hinge=((0, y1), (Lm, y1)), angle=90.0, print=True))
    # front tuck
    tw = 0.58 * Lm
    tx0 = (Lm - tw) / 2.0
    td = min(0.40 * Hm, 0.66 * Wm)
    faces.append(_tuck_face("lid", tx0, tx0 + tw, y0, td, t, fid="tuck", label="TUCK FLAP",
                            inset_x=min(5.0, tw * 0.08)))
    # side locking wings: tapered tabs fold down outside the left / right walls
    w = min(0.42 * Hm, 0.62 * Wm)
    ins = min(0.12 * Wm, 18.0)
    c = min(10.0, w * 0.42)
    wing_l = _p([(0.0, y0 + ins), (-w + c, y0 + ins), (-w, y0 + ins + c), (-w, y1 - ins - c),
                 (-w + c, y1 - ins), (0.0, y1 - ins)])
    wing_r = _p([(Lm, y0 + ins), (Lm + w - c, y0 + ins), (Lm + w, y0 + ins + c), (Lm + w, y1 - ins - c),
                 (Lm + w - c, y1 - ins), (Lm, y1 - ins)])
    faces.append(_f("wing_l", "LOCK WING", wing_l, parent="lid", hinge=((0.0, y0 + ins), (0.0, y1 - ins)),
                    angle=90.0, nudge=(-gap * 1.6, 0.0, 0.0)))
    faces.append(_f("wing_r", "LOCK WING", wing_r, parent="lid", hinge=((Lm, y0 + ins), (Lm, y1 - ins)),
                    angle=90.0, nudge=(gap * 1.6, 0.0, 0.0)))
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 9. pizza slice tray

def _build_pizza_slice_tray(L, W, H, t):
    Wm, Lm, Hm = W + t, L + t, H + t
    ax, ay = Wm / 2.0, Lm
    faces = []
    base = [(0.0, 0.0), (Wm, 0.0), (ax, ay)]
    faces.append(_f("base", "BASE", base))
    faces.append(_f("back", "CRUST RIM", _rect(0, -Hm, Wm, 0), parent="base",
                    hinge=((0, 0), (Wm, 0)), angle=90.0, print=True))
    c = (Wm / 3.0, Lm / 3.0)
    for side, a, b in (("left", (0.0, 0.0), (ax, ay)), ("right", (Wm, 0.0), (ax, ay))):
        dx, dy = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(dx, dy) or 1.0
        nx, ny = dy / ln, -dx / ln
        mx, my = (a[0] + b[0]) / 2.0, (a[1] + b[1]) / 2.0
        if (mx - c[0]) * nx + (my - c[1]) * ny < 0:
            nx, ny = -nx, -ny
        # rim tapers slightly toward the tip for a folded look
        h0 = Hm
        h1 = 0.72 * Hm
        poly = _p([a, b, (b[0] + nx * h1, b[1] + ny * h1), (a[0] + nx * h0, a[1] + ny * h0)])
        faces.append(_f("rim_" + side, "SIDE RIM", poly, parent="base", hinge=(a, b), angle=90.0))
    # small finger tab notch on the crust rim (thin slot)
    holes = [{"points": _stadium(Wm / 2.0, -Hm * 0.5, min(0.34 * Wm, 46.0), max(4.0, min(8.0, 0.10 * Hm)), n=8),
              "face": "back", "kind": "handle"}]
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 10. cookie window carton

def _build_cookie_window_carton(L, W, H, t):
    b = g._tuck_body(L, W, H, t)
    faces = b["faces"]
    x, Lm, Wm, Hm = b["x"], b["Lm"], b["Wm"], b["Hm"]
    closure_d, tuck_d, tuck_w, dust_d = b["closure_d"], b["tuck_d"], b["tuck_w"], b["dust_d"]
    _add_bottom_tuck(faces, Lm, Wm, Hm, x, t, closure_d, tuck_d, tuck_w, dust_d, on="back")
    # wide panoramic arched window on the front panel (0.80·L x 0.70·H, 8 mm-ish solid bridge
    # top and bottom: clear of the top fold by 0.14·H and of the bottom edge by 0.16·H)
    hw = 0.40 * Lm
    y_bot = 0.84 * Hm
    y_top = 0.14 * Hm
    holes = [{"points": _arch_window(x[0] + Lm / 2.0, y_bot, y_top, hw, min(0.08 * Lm, 16.0), n=20),
              "face": "front", "kind": "window"}]
    # arched top window on the top closure too (so the cookies show from above).  2026-12-28
    # promotion audit: the old 0.72·L top window (144 mm on the 200 mm preset) was WIDER than the
    # clear opening between the two top dust flaps (dust_d = 0.6·W = 45 mm each side -> 110 mm
    # clear), so in the closed box the dust flaps sat behind 17 mm of the window on each side.
    # The window is now sized to the clear span between the dust flaps with a 3 mm solid bridge
    # each side (and the dust flaps keep their full 0.6·W depth for top-closure strength).
    bridge = 3.0
    clear_half = Lm / 2.0 - dust_d - bridge
    cw = min(0.36 * Lm, clear_half)
    if cw >= max(8.0, 0.06 * Lm):
        holes.append({"points": _arch_window(x[0] + Lm / 2.0, -closure_d * 0.20, -closure_d * 0.82, cw,
                                             min(0.08 * Lm, 16.0), n=16),
                      "face": "top_closure", "kind": "window"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 11. ice cream cone holder

def _build_ice_cream_cone_holder(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    faces = []
    faces.append(_f("base", "CARRIER SHEET", _rect(0, 0, Lm, Wm), print=True))
    # crisp upright back wall: a clean 90° fold rising H + t at the rear edge (the old 105°
    # lean read as an open, floating flap against the flat carrier sheet)
    ang = 90.0
    skirt_len = Hm
    faces.append(_f("skirt", "BACK WALL", _rect(0, -skirt_len, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=ang))
    # low front retainer lip
    lip = max(6.0, min(0.18 * Hm, 16.0))
    faces.append(_f("lip", "FRONT LIP", _rect(0, Wm, Lm, Wm + lip), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    # 4 circular cone drop-in cut-outs in a row
    r = min(0.26 * Wm, 0.105 * Lm)
    cy = Wm / 2.0
    holes = []
    for i in range(4):
        cx = Lm * (i + 0.5) / 4.0
        holes.append({"points": _ellipse(cx, cy, r, r, n=22), "face": "base", "kind": "cone"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 12. juice tetra gable

def _build_juice_tetra_gable(L, W, H, t):
    Lf, Wf, Hf = L + t, W + t, H + t
    h = Hf / 2.0
    z0, z1 = -h, h
    A = (-Lf / 2.0, -Wf / 2.0, z0)
    B = (Lf / 2.0, -Wf / 2.0, z0)
    C = (Lf / 2.0, Wf / 2.0, z0)
    D = (-Lf / 2.0, Wf / 2.0, z0)
    A1 = (-Lf / 2.0, -Wf / 2.0, z1)
    B1 = (Lf / 2.0, -Wf / 2.0, z1)
    C1 = (Lf / 2.0, Wf / 2.0, z1)
    D1 = (-Lf / 2.0, Wf / 2.0, z1)
    bot = [A, B, C, D]
    top = [A1, B1, C1, D1]
    ring = _ring_specs(top, bot, "", start_label="WALL", small=False)
    ring[0]["label"] = "FRONT"
    ring[1]["label"] = "SIDE"
    ring[2]["label"] = "BACK"
    ring[3]["label"] = "SIDE"
    ring[0]["print"] = True
    rise = max(6.0, 0.30 * Wf)
    R1 = (-Lf / 2.0, 0.0, z1 + rise)
    R2 = (Lf / 2.0, 0.0, z1 + rise)
    extras = []
    # base flap on the front wall bottom edge
    base_pts = [bot[0], bot[3], bot[2], bot[1]]
    extras.append({"id": "base", "label": "BASE", "pts": base_pts, "parent": "wall0",
                   "shared": (bot[0], bot[1]), "small": False})
    # two roof slopes from the front / back wall top edges meeting at the ridge
    extras.append({"id": "roof_f", "label": "ROOF", "pts": [top[0], top[1], R2, R1], "parent": "wall0",
                   "shared": (top[0], top[1]), "small": False})
    extras.append({"id": "roof_b", "label": "ROOF", "pts": [top[2], top[3], R1, R2], "parent": "wall2",
                   "shared": (top[2], top[3]), "small": False})
    # triangular gable end walls continuing the left / right walls upward (fold 0)
    extras.append({"id": "gable_l", "label": "GABLE END", "pts": [top[3], top[0], R1], "parent": "wall3",
                   "shared": (top[3], top[0]), "small": False})
    extras.append({"id": "gable_r", "label": "GABLE END", "pts": [top[1], top[2], R2], "parent": "wall1",
                   "shared": (top[1], top[2]), "small": False})
    # sealed ridge fin standing on top of the front roof
    fh = max(8.0, 0.16 * Wf)
    fin = [R1, R2, (Lf / 2.0, 0.0, z1 + rise + fh), (-Lf / 2.0, 0.0, z1 + rise + fh)]
    extras.append({"id": "fin", "label": "SEAL FIN", "pts": fin, "parent": "roof_f",
                   "shared": (R1, R2), "small": False})
    faces, _folded, _by_id, _flat = w1._net_faces(ring + extras)
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 13. dropper serum box

def _build_dropper_serum_box(L, W, H, t):
    b = g._tuck_body(L, W, H, t)
    faces = b["faces"]
    # the neck-lock cradle flap folds in under the top panels from the back top edge: put the top
    # dust flaps one gap ABOVE the top plane so the cradle passes below them cleanly (they used
    # to sit gap BELOW and the cradle grazed them over 8 mm each side)
    g_t = _gap(t)
    for fc in faces:
        if fc["id"].startswith("top_dust_"):
            fc["nudge"] = (0.0, g_t, 0.0)
    x, Lm, Wm, Hm = b["x"], b["Lm"], b["Wm"], b["Hm"]
    tuck_d, tuck_w, dust_d = b["tuck_d"], b["tuck_w"], b["dust_d"]
    # straight-tuck bottom on the back panel
    _add_bottom_tuck(faces, Lm, Wm, Hm, x, t, W, tuck_d, tuck_w, dust_d, on="back")
    # built-in neck-lock inner flap: hinged at the back panel top edge, folds inward and slightly
    # downward (96 deg) so the bottle neck is cradled and the flap never sits coplanar with the top
    bx0, bx1 = x[2], x[3]
    nx0, nx1 = bx0 + t + 1.5, bx1 - t - 1.5
    cx = (nx0 + nx1) / 2.0
    d = max(12.0, min(0.82 * Wm, 0.60 * Lm))
    r = min(0.24 * (nx1 - nx0), 0.42 * d)
    pts = [(nx0, 0.0), (nx0, -d), (cx - r, -d)]
    n = 12
    for k in range(1, n):
        a = math.pi - math.pi * k / n
        pts.append((cx + r * math.cos(a), -d + r * math.sin(a)))
    pts += [(cx + r, -d), (nx1, -d), (nx1, 0.0)]
    faces.append(_f("neck_lock", "NECK LOCK", _p(pts), parent="back",
                    hinge=((nx0, 0.0), (nx1, 0.0)), angle=96.0))
    # slim vertical product window on the front panel
    holes = [{"points": _stadium(x[0] + Lm / 2.0, Hm * 0.52, min(0.42 * Lm, 22.0), 0.42 * Hm, n=10),
              "face": "front", "kind": "window"}]
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 14. lipstick slim carton

def _build_lipstick_slim_carton(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    faces = g._build_tuck(L, W, H, t, reverse=False)["faces"]
    cx = Lm / 2.0
    # thumb notch (oval scoop) near the top of the front panel
    holes = [{"points": _ellipse(cx, 0.135 * Hm, min(0.32 * Lm, 12.0), min(0.050 * Hm, 6.0), n=18),
              "face": "front", "kind": "thumb"}]
    # two safety-tuck lock slits just below the top edge, either side of the thumb notch
    sw = min(0.16 * Lm, 6.0)
    sh = max(2.6, min(5.0, 0.030 * Hm))
    for fx in (0.18, 0.82):
        holes.append({"points": _stadium(Lm * fx, 0.045 * Hm, sw, sh, n=8), "face": "front", "kind": "slot"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 15. soap band belly

def _build_soap_band_belly(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    gwidth = min(16.0, max(10.0, 0.16 * Wm))
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    x5 = x[4] + gwidth
    faces = []
    # front panel with a semicircular finger notch in its bottom edge
    cx = Lm / 2.0
    r = min(0.20 * Lm, 0.34 * Hm)
    pts = [(0.0, 0.0), (Lm, 0.0), (Lm, Hm), (cx + r, Hm)]
    n = 12
    for k in range(1, n):
        a = math.pi * k / float(n)
        pts.append((cx + r * math.cos(a), Hm - r * math.sin(a)))
    pts += [(cx - r, Hm), (0.0, Hm)]
    faces.append(_f("front", "FRONT BAND", _p(pts), print=True))
    faces.append(_f("side_l", "SIDE BAND", _rect(x[1], 0, x[2], Hm), parent="front",
                    hinge=((x[1], 0), (x[1], Hm)), angle=90.0))
    faces.append(_f("back", "BACK BAND", _rect(x[2], 0, x[3], Hm), parent="side_l",
                    hinge=((x[2], 0), (x[2], Hm)), angle=90.0))
    faces.append(_f("side_r", "SIDE BAND", _rect(x[3], 0, x[4], Hm), parent="back",
                    hinge=((x[3], 0), (x[3], Hm)), angle=90.0))
    tp = min(4.0, Hm * 0.10)
    faces.append(_f("glue", "GLUE", [(x[4], 0), (x5, tp), (x5 - 3.0, Hm - tp), (x[4], Hm)],
                    parent="side_r", hinge=((x[4], 0), (x[4], Hm)), angle=90.0, small=True,
                    nudge=(0.0, 0.0, gap)))
    # die-cut front window showing the soap bar — its bottom edge stops clear of the finger notch
    notch_top = Hm - r
    wy1 = min(0.70 * Hm, notch_top - max(2.5, 0.05 * Hm))
    wy0 = min(0.18 * Hm, wy1 - 0.25 * Hm)
    holes = [{"points": _rrect(0.16 * Lm, wy0, 0.84 * Lm, wy1, min(9.0, 0.10 * Lm, 0.22 * Hm), n=4),
              "face": "front", "kind": "window"}]
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 16. blister pharma carton

def _build_blister_pharma_carton(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    faces = g._build_tuck(L, W, H, t, reverse=True)["faces"]
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    perf = []
    # tamper-evident tear strip running up each side panel near the front edge
    for xa in (x[1], x[3]):
        for fr in (0.20, 0.36):
            xp = xa + Wm * fr
            perf.append({"points": [[xp, 2.0], [xp, Hm - 2.0]], "face": "side_l" if xa == x[1] else "side_r"})
    # tamper line across the front panel near the top closure
    for fr in (0.16, 0.27):
        yp = Hm * fr
        perf.append({"points": [[3.0, yp], [Lm - 3.0, yp]], "face": "front"})
    return {"faces": faces, "holes": [], "extra_folds": [], "perf": perf}


# =========================================================================== 17. gift set duo tray

def _build_gift_set_duo_tray(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    clr = 1.1
    tray = _open_tray(Lm, Wm, Hm, 90.0, "tray", "t_", t)
    for fc in tray:
        if fc["id"] == "t_front":
            fc["print"] = True
    # centre bridge divider (separate part): wall running across the depth at mid length
    div = _divider_y("d_", max(12.0, Wm - 2 * t - 1.0), max(10.0, 0.88 * Hm), "div")
    _tile_after(div, tray)
    # outer lid: inverted tray with two round display windows over the two compartments
    hl = max(8.0, 0.40 * Hm)
    Ll = Lm + 2 * t + clr
    Wl = Wm + 2 * t + clr
    lid = _open_tray(Ll, Wl, hl, -90.0, "lid", "l_", t)
    for fc in lid:
        if fc["id"] == "l_base":
            fc["print"] = True
    _tile_after(lid, tray + div)
    lx0, ly0, lx1, ly1 = _face_bbox(lid, "l_base")
    r = min(0.155 * (lx1 - lx0), 0.30 * (ly1 - ly0))
    cy = (ly0 + ly1) / 2.0
    holes = []
    for fx in (0.27, 0.73):
        holes.append({"points": _ellipse(lx0 + (lx1 - lx0) * fx, cy, r, r, n=22),
                      "face": "l_base", "kind": "window"})
    faces = tray + div + lid
    cen, _raw = _raw_centroids(faces)
    bc = cen["t_base"]
    dc = cen["d_wall"]
    div_off = (bc[0] - dc[0], bc[1] - dc[1], gap)
    parts = [
        {"id": "tray", "root": "t_base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "lid", "root": "l_base", "assembled": None, "z_lift": Hm + gap},
        {"id": "div", "root": "d_foot", "assembled": list(div_off)},
    ]
    return {"faces": faces, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 18. shoe box hinged

def _build_shoe_box_hinged(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    faces = _base_walls("", Lm, Wm, Hm, t=t)
    y0 = -Hm
    y1 = y0 - Wm
    faces.append(_f("lid", "LID", _rect(0, y1, Lm, y0), parent="back",
                    hinge=((0, y0), (Lm, y0)), angle=90.0, print=True))
    tw = 0.74 * Lm
    tx0 = (Lm - tw) / 2.0
    td = min(0.38 * Hm, 0.66 * Wm)
    faces.append(_tuck_face("lid", tx0, tx0 + tw, y1, td, t, fid="tuck", label="TUCK FLAP",
                            inset_x=min(6.0, tw * 0.05)))
    # finger / vent holes near the top of both end walls
    holes = []
    for fid in ("left", "right"):
        x0, y0b, x1, y1b = _face_bbox(faces, fid)
        cx = (x0 + x1) / 2.0
        rx = min(0.17 * Hm, 20.0)
        ry = rx * 0.82
        for fy in (0.30, 0.70):
            holes.append({"points": _ellipse(cx, y0b + (y1b - y0b) * fy, rx, ry, n=18),
                          "face": fid, "kind": "vent"})
    # small vent slots low on the back wall
    for fx in (0.24, 0.50, 0.76):
        holes.append({"points": _stadium(Lm * fx, -Hm * 0.16, min(0.10 * Lm, 36.0), max(3.0, min(6.0, 0.04 * Hm)), n=8),
                      "face": "back", "kind": "vent"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 19. tie belt sleeve

def _build_tie_belt_sleeve(L, W, H, t):
    clr = max(1.2, 0.8 * t + 0.6)
    gap = _gap(t)
    # The outer sleeve is a tube whose axis runs along the flat sheet's y (the L side), so the
    # inner tray is built with its length on y as well — both share one axis and the tray slides
    # straight out of the sleeve's open ends instead of crossing it at 90 degrees.
    bfaces, _bgeo = g._tray_faces(0.0, 0.0, W, L, H, t, "base", 90.0, "b_")
    bminx, bminy, bmaxx, bmaxy = g._faces_bbox(bfaces)
    for fc in bfaces:
        if fc["id"] == "b_front":
            fc["print"] = True
    Ls = L + t + 2 * clr
    Ws = W + t + 2 * clr
    Hs = H + t + 2 * clr
    sfaces = g._tube_faces(Ls, Ws, Hs, t, "lid", "l_",
                           labels=("SLEEVE BOTTOM", "SLEEVE SIDE", "SLEEVE TOP", "SLEEVE SIDE"))
    sminx, sminy, smaxx, smaxy = g._faces_bbox(sfaces)
    gx = max(22.0, min(46.0, 0.06 * (bmaxx - bminx)))
    dx = bmaxx + gx - sminx
    dy = bminy - sminy
    for f in sfaces:
        f["poly"] = [(px + dx, py + dy) for px, py in f["poly"]]
        if f.get("hinge"):
            (ax, ay), (bx, by) = f["hinge"]
            f["hinge"] = ((ax + dx, ay + dy), (bx + dx, by + dy))
    # large clear window on the sleeve top panel
    tx0, ty0, tx1, ty1 = _face_bbox(sfaces, "l_top")
    holes = [{"points": _rrect(tx0 + 0.13 * (tx1 - tx0), ty0 + 0.11 * (ty1 - ty0),
                               tx1 - 0.13 * (tx1 - tx0), ty1 - 0.11 * (ty1 - ty0),
                               min(12.0, 0.14 * (tx1 - tx0), 0.12 * (ty1 - ty0)), n=5),
              "face": "l_top", "kind": "window"}]
    parts = [
        {"id": "base", "root": "b_base", "assembled": [0.0, 0.0, round(gap + 0.5, 3)]},
        {"id": "lid", "root": "l_bottom", "assembled": None, "z_lift": 0.0},
    ]
    return {"faces": bfaces + sfaces, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 20. business card box

def _build_business_card_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    hf = 0.86 * Hm
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    span = 0.52 * Lm
    dip = 0.24 * hf
    faces.append(_f("front", "FRONT WALL + SCOOP", _top_dip_wall(0.0, Lm, Wm, Wm + hf, dip, span),
                    parent="base", hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    faces.append(_f("left", "SIDE WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    y0 = -Hm
    y1 = y0 - Wm
    faces.append(_f("lid", "LID", _rect(0, y1, Lm, y0), parent="back",
                    hinge=((0, y0), (Lm, y0)), angle=90.0, print=True))
    tw = 0.56 * Lm
    tx0 = (Lm - tw) / 2.0
    td = min(0.62 * Hm, 0.72 * Wm)      # reaches 5 mm past the lock slit (was 2.8 mm short)
    faces.append(_tuck_face("lid", tx0, tx0 + tw, y1, td, t, fid="tuck", label="TUCK FLAP",
                            inset_x=min(4.0, tw * 0.07)))
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 21. envelope clasp mailer

def _build_envelope_clasp_mailer(L, W, H, t):
    Lm, Wm = L + t, W + t
    gap = _gap(t)
    faces = []
    faces.append(_f("back", "BACK PANEL", _rect(0, 0, Lm, Wm)))
    # side flaps folded 180 in, chamfered outer corners
    fl_s = min(0.36 * Wm, 0.52 * Lm)
    cs = min(fl_s * 0.35, 0.12 * Wm)
    faces.append(_f("flap_l", "SIDE FLAP", _p([(0.0, 0.0), (0.0, Wm), (-fl_s, Wm - cs), (-fl_s, cs)]),
                    parent="back", hinge=((0, 0), (0, Wm)), angle=180.0, nudge=(0.0, 0.0, 1.2 * gap)))
    faces.append(_f("flap_r", "SIDE FLAP", _p([(Lm, 0.0), (Lm, Wm), (Lm + fl_s, Wm - cs), (Lm + fl_s, cs)]),
                    parent="back", hinge=((Lm, 0), (Lm, Wm)), angle=180.0, nudge=(0.0, 0.0, 1.2 * gap)))
    # bottom flap
    fl_b = 0.42 * Wm
    cb = min(0.14 * Wm, fl_b * 0.35)
    faces.append(_f("flap_b", "BOTTOM FLAP", _p([(0.0, Wm), (0.0, Wm + fl_b - cb), (cb, Wm + fl_b),
                                                  (Lm - cb, Wm + fl_b), (Lm, Wm + fl_b - cb), (Lm, Wm)]),
                    parent="back", hinge=((0, Wm), (Lm, Wm)), angle=180.0, nudge=(0.0, 0.0, 2.0 * gap)))
    # pointed top flap
    fl_t = min(0.72 * Wm, 0.86 * Lm)
    tip0, tip1 = 0.36 * Lm, 0.64 * Lm
    top_pts = _p([(0.0, 0.0), (Lm, 0.0), (Lm, -0.48 * fl_t), (0.72 * Lm, -0.84 * fl_t),
                  (tip1, -fl_t), (tip0, -fl_t), (0.28 * Lm, -0.84 * fl_t), (0.0, -0.48 * fl_t)])
    faces.append(_f("flap", "POINTED FLAP", top_pts, parent="back", hinge=((0, 0), (Lm, 0)),
                    angle=180.0, nudge=(0.0, 0.0, 3.0 * gap), print=True))
    # rounded tuck clasp tongue on the flap tip
    cw = tip1 - tip0
    ch = min(0.17 * Wm, 0.26 * fl_t)
    rc = min(cw * 0.42, ch * 0.80)
    clasp = _r_outer(tip0, tip1, -fl_t, -fl_t - ch, rc, n=5)
    faces.append(_f("clasp", "TUCK CLASP", clasp, parent="flap", hinge=((tip0, -fl_t), (tip1, -fl_t)),
                    angle=180.0, nudge=(0.0, 0.0, 4.0 * gap)))
    # peel strip perforations across the pointed flap
    perf = []
    for fr in (0.26, 0.38):
        yp = -fl_t * fr
        perf.append({"points": [[4.0, yp], [Lm - 4.0, yp]], "face": "flap"})
    return {"faces": faces, "holes": [], "extra_folds": [], "perf": perf}


# =========================================================================== 22. pallet tray collar

def _build_pallet_tray_collar(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    faces = _base_walls("", Lm, Wm, Hm, t=t)
    d = min(0.24 * Hm, 55.0)
    d2 = 0.80 * d
    eps = 1.2
    # left / right rim ledges (full depth) and their inner down-folded lips
    faces.append(_f("rim_l", "RIM LEDGE", _rect(-Hm - d, 0.0, -Hm, Wm), parent="left",
                    hinge=((-Hm, 0), (-Hm, Wm)), angle=90.0))
    faces.append(_f("lip_l", "INNER LIP", _rect(-Hm - d - d2, 0.0, -Hm - d, Wm), parent="rim_l",
                    hinge=((-Hm - d, 0), (-Hm - d, Wm)), angle=90.0, small=True))
    faces.append(_f("rim_r", "RIM LEDGE", _rect(Lm + Hm, 0.0, Lm + Hm + d, Wm), parent="right",
                    hinge=((Lm + Hm, 0), (Lm + Hm, Wm)), angle=90.0))
    faces.append(_f("lip_r", "INNER LIP", _rect(Lm + Hm + d, 0.0, Lm + Hm + d + d2, Wm), parent="rim_r",
                    hinge=((Lm + Hm + d, 0), (Lm + Hm + d, Wm)), angle=90.0, small=True))
    # front / back rim ledges trimmed short of the corners + their inner lips
    faces.append(_f("rim_b", "RIM LEDGE", _rect(d + eps, -Hm - d, Lm - d - eps, -Hm), parent="back",
                    hinge=((d + eps, -Hm), (Lm - d - eps, -Hm)), angle=90.0))
    faces.append(_f("lip_b", "INNER LIP", _rect(d + eps, -Hm - d - d2, Lm - d - eps, -Hm - d), parent="rim_b",
                    hinge=((d + eps, -Hm - d), (Lm - d - eps, -Hm - d)), angle=90.0, small=True))
    faces.append(_f("rim_f", "RIM LEDGE", _rect(d + eps, Wm + Hm, Lm - d - eps, Wm + Hm + d), parent="front",
                    hinge=((d + eps, Wm + Hm), (Lm - d - eps, Wm + Hm)), angle=90.0))
    faces.append(_f("lip_f", "INNER LIP", _rect(d + eps, Wm + Hm + d, Lm - d - eps, Wm + Hm + d + d2), parent="rim_f",
                    hinge=((d + eps, Wm + Hm + d), (Lm - d - eps, Wm + Hm + d)), angle=90.0, small=True))
    # oval hand-holds in the short end walls
    holes = []
    for fid in ("left", "right"):
        x0, y0, x1, y1 = _face_bbox(faces, fid)
        holes.append({"points": _ellipse((x0 + x1) / 2.0, (y0 + y1) / 2.0, min(0.20 * (x1 - x0), 26.0),
                                         min(0.10 * (y1 - y0), 42.0), n=20),
                      "face": fid, "kind": "handle"})
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== 23. shipping divider box

def _build_shipping_divider_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    faces = _base_walls("", Lm, Wm, Hm, t=t)
    fd = max(12.0, 0.5 * Wm - 1.0)
    md = max(12.0, 0.5 * Lm - 1.0)
    zsep = 2.0 * gap + 0.4
    faces.append(_f("flap_b", "MAJOR FLAP", _rect(0, -Hm - fd, Lm, -Hm), parent="back",
                    hinge=((0, -Hm), (Lm, -Hm)), angle=90.0))
    faces.append(_f("flap_f", "MAJOR FLAP", _rect(0, Wm + Hm, Lm, Wm + Hm + fd), parent="front",
                    hinge=((0, Wm + Hm), (Lm, Wm + Hm)), angle=90.0))
    faces.append(_f("flap_l", "MINOR FLAP", _rect(-Hm - md, 0, -Hm, Wm), parent="left",
                    hinge=((-Hm, 0), (-Hm, Wm)), angle=90.0, nudge=(0.0, 0.0, zsep)))
    faces.append(_f("flap_r", "MINOR FLAP", _rect(Lm + Hm, 0, Lm + Hm + md, Wm), parent="right",
                    hinge=((Lm + Hm, 0), (Lm + Hm, Wm)), angle=90.0, nudge=(0.0, 0.0, zsep)))
    # two crossing partition walls (separate parts) making a 4-cell interior
    Ld = max(12.0, L - 2 * t - 1.0)
    Wd = max(12.0, W - 2 * t - 1.0)
    Hd = 0.94 * Hm
    dx = _divider_x("dx_", Ld, Hd, "divx")
    _tile_after(dx, faces)
    dy = _divider_y("dy_", Wd, Hd, "divy")
    _tile_after(dy, dx)
    allf = faces + dx + dy
    cen, _raw = _raw_centroids(allf)
    bc = cen["base"]
    c1 = cen["dx_wall"]
    c2 = cen["dy_wall"]
    off1 = (bc[0] - c1[0], bc[1] - c1[1], gap)
    off2 = (bc[0] - c2[0], bc[1] - c2[1], gap + 0.45)
    parts = [
        {"id": "main", "root": "base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "divx", "root": "dx_foot", "assembled": list(off1)},
        {"id": "divy", "root": "dy_foot", "assembled": list(off2)},
    ]
    # hand-hold slots on the front & back walls
    holes = []
    rx = min(0.10 * Lm, 55.0)
    ry = min(0.05 * Hm, 16.0)
    for fid in ("front", "back"):
        x0, y0, x1, y1 = _face_bbox(faces, fid)
        cy = y0 + (y1 - y0) * (0.72 if fid == "front" else 0.28)
        holes.append({"points": _ellipse((x0 + x1) / 2.0, cy, rx, ry, n=20), "face": fid, "kind": "handle"})
    return {"faces": allf, "holes": holes, "extra_folds": [], "model_parts": parts}


# =========================================================================== 24. tier step display

def _build_tier_step_display(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    h1 = 0.42 * Hm
    d2 = 0.48 * Wm
    d1 = Wm - d2
    faces = []
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + h1), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, print=True))
    left = _p([(-Hm, 0.0), (0.0, 0.0), (0.0, Wm), (-h1, Wm), (-h1, d2), (-Hm, d2)])
    right = _p([(Lm, 0.0), (Lm + Hm, 0.0), (Lm + Hm, d2), (Lm + h1, d2), (Lm + h1, Wm), (Lm, Wm)])
    faces.append(_f("left", "STEPPED SIDE", left, parent="base", hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "STEPPED SIDE", right, parent="base", hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    # corner glue tabs bond the stepped side walls to the back / low front walls
    faces += w1._corner_glue_tabs("", 0.0, 0.0, Lm, Wm, Hm, h1, 90.0, t)
    faces.append(_f("shelf1", "LOWER SHELF", _rect(0, Wm + h1, Lm, Wm + h1 + d1), parent="front",
                    hinge=((0, Wm + h1), (Lm, Wm + h1)), angle=90.0, print=True))
    faces.append(_f("shelf2", "TOP SHELF", _rect(0, -Hm - d2, Lm, -Hm), parent="back",
                    hinge=((0, -Hm), (Lm, -Hm)), angle=90.0, print=True))
    faces.append(_f("riser", "STEP RISER", _rect(0, -Hm - d2 - (Hm - h1), Lm, -Hm - d2), parent="shelf2",
                    hinge=((0, -Hm - d2), (Lm, -Hm - d2)), angle=90.0))
    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== 25. hang tab sleeve

def _build_hang_tab_sleeve(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    hdr = max(34.0, min(0.52 * Hm, 72.0))
    gwidth = min(16.0, max(10.0, 0.16 * Wm))
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    x5 = x[4] + gwidth
    rc = min(10.0, hdr * 0.24, Lm * 0.10)
    faces = []
    faces.append(_f("p1", "FRONT", _rect(x[0], 0, x[1], Hm), print=True))
    faces.append(_f("p2", "SIDE", _rect(x[1], 0, x[2], Hm), parent="p1",
                    hinge=((x[1], 0), (x[1], Hm)), angle=90.0))
    back = [(x[2], 0.0), (x[2], -hdr + rc)]
    for k in range(1, 5):
        ang = math.pi + (math.pi / 2.0) * k / 4.0
        back.append((x[2] + rc + rc * math.cos(ang), -hdr + rc + rc * math.sin(ang)))
    back.append((x[3] - rc, -hdr))
    for k in range(1, 5):
        ang = 1.5 * math.pi + (math.pi / 2.0) * k / 4.0
        back.append((x[3] - rc + rc * math.cos(ang), -hdr + rc + rc * math.sin(ang)))
    back += [(x[3], 0.0), (x[3], Hm), (x[2], Hm)]
    faces.append(_f("p3", "BACK + HEADER", _p(back), parent="p2",
                    hinge=((x[2], 0), (x[2], Hm)), angle=90.0))
    faces.append(_f("p4", "SIDE", _rect(x[3], 0, x[4], Hm), parent="p3",
                    hinge=((x[3], 0), (x[3], Hm)), angle=90.0))
    tp = min(4.0, Hm * 0.06)
    faces.append(_f("glue", "GLUE", [(x[4], 0), (x5, tp), (x5 - 3.0, Hm - tp), (x[4], Hm)],
                    parent="p4", hinge=((x[4], 0), (x[4], Hm)), angle=90.0, small=True,
                    nudge=(0.0, 0.0, gap)))
    # closed bottom, open top
    faces.append(_f("bottom", "BOTTOM", _rect(x[0], Hm, x[1], Hm + Wm), parent="p1",
                    hinge=((x[0], Hm), (x[1], Hm)), angle=90.0))
    # folded hook tab on the header top edge (hooks onto a pegboard rail)
    cxh = (x[2] + x[3]) / 2.0
    tw = min(0.40 * Lm, (x[3] - x[2]) - 2 * rc - 4.0)
    hh = max(8.0, min(0.24 * hdr, 20.0))
    tx0, tx1 = cxh - tw / 2.0, cxh + tw / 2.0
    tab = _r_outer(tx0, tx1, -hdr, -hdr - hh, min(6.0, tw * 0.20, hh * 0.5), n=4)
    faces.append(_f("hook", "HOOK TAB", tab, parent="p3", hinge=((tx0, -hdr), (tx1, -hdr)),
                    angle=90.0))
    holes = [{"points": _stadium(cxh, -hdr * 0.50, min(0.36 * Lm, 42.0), min(9.0, hdr * 0.20), n=8),
              "face": "p3", "kind": "hang"}]
    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== metadata

SPECS = {
    "phone-box-telescope": _mk(
        "Phone Box Telescope", "Rigid telescope box", "ecommerce",
        "Tall tight-fit phone box · deep-skirt lid + inner cradle tray",
        "Tall tight-fit smartphone rigid telescope box: a slim open body, a deep-skirted cover lid that slides over the top and a shallow inner cradle tray that lifts the phone off the floor.",
        L3(95, 40, 180), "fc350",
        {"L": "Length (phone width)", "W": "Width (phone depth)", "H": "Height"},
        [(95, 40, 180), (105, 45, 190), (88, 36, 165), (120, 50, 200)],
        [("Body tray", "(L + t) × (W + t), walls H + t"), ("Cradle tray", "(L − 2t − 1.4) × (W − 2t − 1.4), walls 0.20·H"),
         ("Cover lid", "(L + 2t + 2·clr) × (W + 2t + 2·clr), skirt 0.34·H"), ("Layers", "cradle sits gap above the floor, lid gap above wall top")],
        "Smartphones, phone accessories, earbuds, small electronics, retail phone boxes."),
    "watch-pillow-box": _mk(
        "Watch Pillow Box", "Hinged rigid box", "gift",
        "Square hinged watch box · lid window + raised inner plinth",
        "Square luxury hinged watch or jewellery box with a rounded display window in the lid, a front clasp tab and a separate raised inner plinth that holds a watch or bracelet at eye level.",
        L3(110, 110, 55), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(110, 110, 55), (120, 120, 60), (95, 95, 48), (140, 100, 65)],
        [("Base", "(L + t) × (W + t), walls H + t"), ("Lid + window", "(L + t) × (W + t), window 0.68·L × 0.68·W"),
         ("Clasp", "0.34·L tab, hangs outside the front wall"), ("Inner plinth", "0.56·L × 0.56·W tray, walls 0.44·H")],
        "Watches, bracelets, rings, earrings, pendants, luxury jewellery sets."),
    "eyeglasses-case-box": _mk(
        "Eyeglasses Case Box", "Clamshell rigid box", "apparel",
        "Long slim hinged clamshell · lid window + pinch-notch front",
        "Long slim hinged eyewear rigid box: a hinged lid with a long oval display window, a front tuck flap and a scooped pinch notch in the front wall top edge for easy opening.",
        L3(165, 62, 42), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(165, 62, 42), (180, 70, 46), (150, 55, 38), (200, 78, 52)],
        [("Base", "(L + t) × (W + t), walls H + t"), ("Front wall", "0.84·(H + t) with scoop pinch notch"),
         ("Lid", "(L + t) × (W + t) hinged on the back wall, oval window 0.68·L × 0.54·W"), ("Tuck", "0.46·L, slides inside the front wall")],
        "Eyeglasses, sunglasses, reading glasses, slim pens, watch straps, cosmetic brushes."),
    "double-lid-mailer": _mk(
        "Double-Lid Mailer", "Peel-seal mailer", "ecommerce",
        "Heavy mailer · twin tuck flaps + twin peel-seal tear strips",
        "Heavy-duty return-friendly e-commerce mailer with two side-by-side front tuck flaps, twin peel-seal tear strips perforated across the lid and a return tear line across the front wall.",
        L3(260, 180, 60), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(260, 180, 60), (300, 220, 70), (220, 150, 52), (350, 240, 80)],
        [("Base & walls", "(L + t) × (W + t), walls H + t"), ("Lid", "(L + t) × (W + t), hinged on the back wall"),
         ("Twin tucks", "two 0.45·L flaps with a centred finger gap"), ("Peel strips", "2 pairs of perforations on the lid + 1 pair on the front")],
        "D2C returns, subscription boxes, apparel and accessory mailers, heavy e-commerce sends."),
    "cube-gift-box": _mk(
        "Cube Gift Box", "Fitted-lid cube box", "gift",
        "Exact cube rigid box · ribbon-slot side walls + cross creases",
        "Exact cube two-piece rigid box: an open base tray and a fitted inverted lid, with vertical ribbon slots on every side wall, a centre bow slot and cross creases on the lid top.",
        L3(120, 120, 120), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(120, 120, 120), (100, 100, 100), (140, 140, 140), (90, 90, 90)],
        [("Base tray", "(L + t) × (W + t), walls H + t"), ("Fitted lid", "(L + 2t + clr) square, skirt 0.42·H"),
         ("Ribbon slots", "vertical stadium slots near every corner of all four base walls"), ("Top", "centre bow slot + cross ribbon creases")],
        "Gift sets, candles, cosmetics sets, jewellery, event favours, ribbon-tied retail boxes."),
    "frame-window-box": _mk(
        "Frame Window Box", "Double-wall bezel box", "gift",
        "Picture-frame bezel box · double-wall ring + clear hero window",
        "Shadow-box style frame carton: a deep tray with a hinged frame lid cut with a large clear window, topped by a second inset bezel ring so the double-wall frame shows the product hero clearly.",
        L3(220, 160, 45), "eflute",
        {"L": "Length", "W": "Width", "H": "Depth"},
        [(220, 160, 45), (250, 180, 55), (180, 130, 38), (300, 220, 60)],
        [("Tray", "(L + t) × (W + t), walls H + t"), ("Frame lid", "(L + t) × (W + t), window 0.70·L × 0.70·W"),
         ("Inner bezel", "0.90·L × 0.90·W ring, window 0.75 of the ring"), ("Layers", "bezel sits 2 gap above the lid frame")],
        "Collectibles, framed art, watches, cosmetics hero gifts, electronics kits, retail display packs."),
    "cake-carrier-tall": _mk(
        "Tall Cake Carrier", "2-piece lift-off hood", "food",
        "Lift-off hood + top carry handle · separate cake tray",
        "Twosome / Paris Baguette style two-piece bakery cake box: a bottom cake tray with a low upturned rim (thumb scoops on the side rims, 4 corner glue tabs) and a separate lift-off outer hood — a glued one-piece shell whose four full-height walls fold down from the roof and whose centred roof carries a dog-bone opening with an upright arch carry handle standing on it. The hood is a few millimetres larger than the tray, so it lifts straight off and drops straight back down over the cake without touching it.",
        L3(260, 260, 170), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(260, 260, 170), (300, 300, 200), (220, 220, 140), (340, 340, 230)],
        [("Bottom tray", "(L + t) × (W + t) base + rim min(28, max(16, 0.16·H)) + 4 corner glue tabs"),
         ("Lift-off hood", "(L + t + 2·clr) × (W + t + 2·clr) roof + 4 walls H + t + 4 corner glue tabs"),
         ("Hood clearance", "clr = 1.5·t per side (clamped 2–3 mm) — hood slides straight down over the tray"),
         ("Roof handle opening", "dog-bone min(122, 0.50·Lh) × min(26, 0.14·Wh), centred"),
         ("Carry handle", "arch min(110, 0.5·Lh) × min(70, 0.5·Hh), strap 16, separate blank standing on the roof")],
        "Whole cakes, tiered tortes, cupcake towers, pies, catering and bakery takeaway."),
    "bento-lunch-box": _mk(
        "Bento Lunch Box", "Hinged bento box", "food",
        "Flat rectangular hinged meal box · side locking wings",
        "Flat rectangular hinged bento or salad meal box: a low tray with four walls, a hinged lid with a front tuck and two tapered side locking wings that fold down over the side walls.",
        L3(210, 150, 55), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(210, 150, 55), (240, 170, 62), (180, 130, 48), (280, 200, 70)],
        [("Base & walls", "(L + t) × (W + t), walls H + t"), ("Lid", "(L + t) × (W + t), hinged on the back wall"),
         ("Front tuck", "0.58·L, slides inside the front wall"), ("Lock wings ×2", "0.42·H tapered tabs fold outside the side walls")],
        "Bento and salad boxes, poke bowls, meal prep, catering trays, takeaway food kits."),
    "pizza-slice-tray": _mk(
        "Pizza Slice Tray", "Triangular tray", "food",
        "Individual triangular slice tray · folded tapered rim",
        "Individual triangular pizza-slice takeout tray: a flat triangle base with a folded crust rim and two tapered side rims that all stand up at 90 degrees, plus a finger slot in the crust rim.",
        L3(260, 120, 24), "eflute",
        {"L": "Slice length", "W": "Crust width", "H": "Rim height"},
        [(260, 120, 24), (290, 135, 28), (230, 105, 20), (330, 150, 32)],
        [("Base", "(W + t) × (L + t) triangle"), ("Crust rim", "(W + t) × (H + t)"),
         ("Side rims ×2", "taper from H + t at the crust to 0.72·(H + t) at the tip"), ("Finger slot", "stadium cut in the crust rim")],
        "Pizza by the slice, flatbreads, quiche slices, cake slices, street food portions."),
    "cookie-window-carton": _mk(
        "Cookie Window Carton", "ECMA A20.20.03.01", "food",
        "Reverse tuck end carton (ECMA A20.20.03.01) · two-sided bakery window",
        "ECMA A20.20.03.01 reverse tuck end carton for bakery: a wide panoramic arched window across the front panel plus a matching arched window in the top closure, tuck closures on opposite panels (top on the front, bottom on the back) and four dust flaps. The top window is sized to the clear span between the top dust flaps so the closed flaps never show behind it; clear PET/OPP film patch windows.",
        L3(200, 75, 55), "fc350",
        {"L": "Length", "W": "Depth", "H": "Height"},
        [(200, 75, 55), (230, 85, 62), (180, 68, 48), (260, 95, 70)],
        [("Panels ×4", "(L + t), (W + t), (L + t), (W + t), height H + t"),
         ("Closures", "reverse tuck end (ECMA A20.20.03.01): tuck top (front) + tuck bottom (back) + 4 dust flaps"),
         ("Front window", "0.80·L × 0.70·H arched top, 0.10·L side margin, 0.14·H top / 0.16·H bottom bridge"),
         ("Top window", "0.72·L × 0.62·W arched window in the top closure, width capped to L − 2·dust_d − 6 (clear of the top dust flaps, 3 mm bridge each side)"),
         ("Dust flaps ×4", "(W + t) × 0.6·W (capped 0.48·L), 45° corner chamfers against the glue tab")],
        "Cookies, brownies, macarons, pastries, donuts, candy, bakery retail cartons."),
    "ice-cream-cone-holder": _mk(
        "Ice Cream Cone Holder", "Counter carrier", "food",
        "Flat 4-hole cone carrier sheet · upright back wall",
        "Flat countertop cone carrier: a rectangular sheet punched with four circular cone drop-in cut-outs, a full-height upright back wall and a low front retainer lip.",
        L3(260, 150, 55), "eflute",
        {"L": "Length", "W": "Depth", "H": "Skirt height"},
        [(260, 150, 55), (300, 170, 62), (220, 130, 46), (340, 190, 70)],
        [("Carrier sheet", "(L + t) × (W + t)"), ("Cone cut-outs ×4", "circles r = min(0.26·W, 0.105·L) in a row"),
         ("Back wall", "full-height H + t panel folded 90° at the rear edge"), ("Front lip", "0.18·H retainer folded 90°")],
        "Ice cream cone service, gelato counters, waffle cones, crepe cones, point-of-sale carriers."),
    "juice-tetra-gable": _mk(
        "Gable-Top Juice Carton", "Gable-top carton", "food",
        "Square-base tall carton · roof ridge fold + sealed fin",
        "Tall square-base gable-top milk or juice carton: four prism walls unfolded from a real facet model with two roof slopes meeting at a ridge, triangular gable ends and a sealed ridge fin.",
        L3(70, 70, 190), "fc350",
        {"L": "Base length", "W": "Base width", "H": "Wall height"},
        [(70, 70, 190), (60, 60, 165), (80, 80, 220), (95, 95, 245)],
        [("Base", "(L + t) × (W + t) rectangle"), ("Walls ×4", "height H + t prism panels + glue seam"),
         ("Roof", "two slopes rising 0.30·W to a centre ridge"), ("Gable ends ×2", "triangles continuing the side walls"),
         ("Seal fin", "0.16·W tall fin standing on the ridge")],
        "Milk, juice, plant milks, cream, broth, beverage cartons, school milk packs."),
    "dropper-serum-box": _mk(
        "Dropper Serum Box", "Neck-lock carton", "beauty",
        "Tall slim bottle carton · built-in neck-lock flap + window",
        "Tall slim dropper-bottle carton: a straight-tuck tube with a slim front window and a built-in neck-lock inner flap whose U-notch folds inward just under the top to cradle the bottle neck and stop it rattling.",
        L3(45, 45, 125), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(45, 45, 125), (50, 50, 140), (40, 40, 110), (55, 55, 160)],
        [("Panels ×4", "(L + t), (W + t), (L + t), (W + t), height H + t"), ("Neck-lock flap", "0.82·W deep, folds 96° inward, U-notch r = 0.24·L"),
         ("Front window", "0.42·L × 0.42·H stadium cut-out"), ("Closures", "tuck top (front) + tuck bottom (back) + 4 dust flaps")],
        "Serums, facial oils, essences, dropper bottles, e-liquid, tinctures, small supplements."),
    "lipstick-slim-carton": _mk(
        "Lipstick Slim Carton", "Slim tuck carton", "beauty",
        "Narrow tall lipstick carton · thumb scoop + safety-tuck slits",
        "Narrow tall vertical lipstick or mascara carton: a straight-tuck tube with an oval thumb notch near the top of the front panel and two safety-tuck lock slits either side.",
        L3(30, 30, 95), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(30, 30, 95), (34, 34, 105), (26, 26, 85), (38, 38, 120)],
        [("Panels ×4", "(L + t), (W + t), (L + t), (W + t), height H + t"), ("Thumb notch", "oval scoop 0.64·L × 0.10·H near the top"),
         ("Safety-tuck slits ×2", "small stadium slots at 0.18·L and 0.82·L"), ("Closures", "straight tuck top + bottom on the front panel")],
        "Lipsticks, mascara, eyeliners, serums, vape pens, slim cosmetic sticks."),
    "soap-band-belly": _mk(
        "Soap Belly Band", "Belly band", "beauty",
        "Open-ended wrap-around band sleeve · front window + finger notch",
        "Open-ended wrap-around kraft belly-band sleeve for soap bars: four panels with a glue seam, a rounded front window showing the bar and a semicircular finger notch in the bottom edge.",
        L3(95, 55, 42), "fc350",
        {"L": "Length", "W": "Width", "H": "Band height"},
        [(95, 55, 42), (105, 60, 46), (85, 50, 36), (120, 68, 52)],
        [("Panels ×4", "(L + t), (W + t), (L + t), (W + t), height H + t"), ("Window", "0.68·L × 0.52·H rounded rectangle"),
         ("Finger notch", "r = 0.20·L semicircle cut into the front bottom edge"), ("Glue tab", "clamp(0.16·W, 10, 16)")],
        "Bar soap, shampoo bars, bath bombs, artisan soap sleeves, tea and chocolate bands."),
    "blister-pharma-carton": _mk(
        "Blister Pharma Carton", "Tamper-evident carton", "beauty",
        "Wide flat tuck box · side tamper-evident tear perforations",
        "Wide flat pill and supplement tuck carton with vertical tamper-evident tear perforations up both side panels and a tamper line across the front panel near the top closure.",
        L3(110, 80, 22), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(110, 80, 22), (125, 90, 25), (95, 70, 18), (140, 100, 30)],
        [("Panels ×4", "(L + t), (W + t), (L + t), (W + t), height H + t"), ("Side perforations", "2 vertical tear lines per side at 0.20·W and 0.36·W"),
         ("Front perforations", "2 horizontal tamper lines at 0.16·H and 0.27·H"), ("Closures", "reverse tuck top (front) + bottom (back) + 4 dust flaps")],
        "Blister packs, tablets, capsules, sachets, supplements, vitamin cartons, pharmacy cartons."),
    "gift-set-duo-tray": _mk(
        "Gift Set Duo Tray", "Duo gift tray", "beauty",
        "Two-compartment gift set tray · centre bridge divider + windowed lid",
        "Two-bottle or jar cosmetic gift set: an open tray split in two by a centre bridge divider, under a fitted outer lid cut with two round display windows over the compartments.",
        L3(200, 110, 70), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(200, 110, 70), (220, 120, 76), (180, 100, 62), (250, 135, 88)],
        [("Tray", "(L + t) × (W + t), walls H + t"), ("Bridge divider", "(W − 2t − 1) × 0.88·H wall across the middle"),
         ("Lid", "(L + 2t + 2·clr) × (W + 2t + 2·clr), skirt 0.40·H"), ("Windows ×2", "circles r = 0.155·L over each compartment")],
        "Serum duos, lotion + cream sets, essential oil pairs, perfume gift sets, mini jar duos."),
    "shoe-box-hinged": _mk(
        "Hinged Shoe Box", "Hinged shoe box", "apparel",
        "Classic footwear box · attached flip lid + side finger holes",
        "Classic large footwear box: a hinged flip lid with a wide front tuck, two oval finger holes in each end wall near the top and small vent slots low on the back wall.",
        L3(330, 220, 120), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(330, 220, 120), (360, 240, 130), (290, 195, 105), (400, 270, 150)],
        [("Base & walls", "(L + t) × (W + t), walls H + t"), ("Flip lid", "(L + t) × (W + t), hinged on the back wall"),
         ("Tuck", "0.74·L, slides inside the front wall"), ("Finger holes ×4", "ovals r = 0.17·H in both end walls + vent slots on the back")],
        "Shoes, boots, sneakers, apparel stock, boxed fashion goods, storage cartons."),
    "tie-belt-sleeve": _mk(
        "Tie & Belt Sleeve", "Drawer + window sleeve", "apparel",
        "Long slim drawer box · clear window sleeve",
        "Long slim apparel drawer box: a shallow inner tray that slides into a wrap-around outer sleeve with a large clear window on the top panel.",
        L3(400, 90, 40), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(400, 90, 40), (430, 100, 44), (360, 82, 36), (480, 110, 50)],
        [("Tray", "(L + t) × (W + t), walls H + t, corner tabs"), ("Sleeve", "wrap tube clr each side, length L + 2·clr"),
         ("Top window", "0.74 × 0.78 of the sleeve top panel"), ("Layers", "tray rests gap + 0.5 inside the sleeve")],
        "Ties, belts, scarves, socks, ribbons, pens, watch straps, long slim accessories."),
    "business-card-box": _mk(
        "Business Card Box", "Flip-top card box", "apparel",
        "Small hinged card box · scooped front wall + front tuck",
        "Small hinged stationery box for business cards: a compact flip-top with a front tuck and a rounded thumb scoop cut into the front wall top edge so cards lift out easily.",
        L3(95, 62, 38), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(95, 62, 38), (105, 68, 42), (85, 56, 34), (120, 78, 48)],
        [("Base & walls", "(L + t) × (W + t), front wall 0.86·H"), ("Front scoop", "0.52·L wide dip, 0.24·0.86·H deep"),
         ("Lid", "(L + t) × (W + t), hinged on the back wall"), ("Tuck", "0.56·L, slides inside the front wall")],
        "Business cards, playing cards, gift cards, small stationery, badges, pins."),
    "envelope-clasp-mailer": _mk(
        "Clasp Envelope Mailer", "Clasp envelope", "ecommerce",
        "Heavy flat mailing envelope · pointed flap + rounded tuck clasp",
        "Heavy flat mailing envelope: a rigid back panel with folded side flaps, a bottom flap, a pointed top flap with a peel strip and a rounded tuck clasp tongue folded over the tip.",
        L3(250, 180, 40), "eflute",
        {"L": "Length", "W": "Width", "H": "Fold allowance"},
        [(250, 180, 40), (280, 200, 44), (230, 165, 36), (320, 230, 50)],
        [("Back panel", "(L + t) × (W + t)"), ("Side flaps ×2", "0.36·W chamfered flaps"),
         ("Bottom flap", "0.42·W chamfered flap"), ("Pointed flap", "0.72·W with rounded tuck clasp 0.17·W")],
        "Documents, contracts, certificates, photos, apparel flat packs, heavy mailing envelopes."),
    "pallet-tray-collar": _mk(
        "Pallet Tray Collar", "Double-rim tray", "shipping",
        "Shallow industrial stacking tray · double-folded rims + hand holds",
        "Shallow reinforced pallet tray or collar: four tall walls, double-folded rims that fold inward and then down as inner lips on every side, and oval hand-holds in both end walls.",
        L3(800, 600, 150), "bflute",
        {"L": "Length", "W": "Width", "H": "Wall height"},
        [(800, 600, 150), (1000, 800, 200), (600, 400, 120), (1200, 800, 250)],
        [("Base & walls", "(L + t) × (W + t), walls H + t"), ("Rim ledges", "depth clamp(0.24·H, 0, 55) folded 90° inward"),
         ("Inner lips", "0.80 × rim depth folded 90° down inside"), ("Hand holds", "oval cut-outs in both end walls")],
        "Pallet stacking trays, produce and parts trays, warehouse collars, bulk retail display trays."),
    "shipping-divider-box": _mk(
        "Shipping Box + Partition", "RSC + partition", "shipping",
        "Standard shipping carton · 4-cell crossing partition walls",
        "Standard shipping carton with four top flaps and two crossing drop-in partition walls that divide the interior into four cells for bottles, jars or boxed goods.",
        L3(400, 300, 250), "bflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(400, 300, 250), (500, 400, 300), (300, 220, 200), (600, 400, 350)],
        [("Base & walls", "(L + t) × (W + t), walls H + t"), ("Top flaps", "2 major 0.5·W + 2 minor 0.5·L, layered 2 gap apart"),
         ("Partition walls ×2", "0.94·H tall crossing strips at the centre"), ("Hand holds", "oval slots on the front and back walls")],
        "Bottled goods, jars, e-commerce multi-packs, warehouse picking, shipping with separators."),
    "tier-step-display": _mk(
        "2-Tier Step Display", "Stepped counter display", "display",
        "Stepped countertop riser · two shelves + step riser + stepped sides",
        "Two-tier stepped retail countertop riser display: a high back tier and a low front tier with two shelves, a vertical step riser joining them and stepped side walls.",
        L3(300, 200, 180), "eflute",
        {"L": "Length", "W": "Depth", "H": "Back height"},
        [(300, 200, 180), (340, 220, 200), (260, 180, 160), (400, 260, 240)],
        [("Base", "(L + t) × (W + t)"), ("Back wall", "H + t; front wall 0.42·(H + t)"),
         ("Top shelf", "0.48·W deep at H + t"), ("Lower shelf", "0.52·W deep at 0.42·(H + t)"), ("Step riser", "0.58·(H + t) tall joining the shelves")],
        "Countertop product display, cosmetics risers, bakery and candy steps, retail impulse stands."),
    "hang-tab-sleeve": _mk(
        "Hang-Tab Sleeve", "Header sleeve", "display",
        "Open-top retail sleeve carton · traced header + folded pegboard hook",
        "Open-top retail sleeve carton: a four-panel wrap with a closed bottom, an extended rear header with a euro peg slot and a rounded die-cut hook tab folded out from the header top edge.",
        L3(85, 40, 150), "fc350",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(85, 40, 150), (95, 45, 165), (75, 36, 130), (110, 50, 185)],
        [("Panels ×4", "(L + t), (W + t), (L + t), (W + t), height H + t"), ("Header", "clamp(0.52·H, 34, 72) tall above the back panel"),
         ("Euro slot", "min(0.36·L, 42) × 9 stadium in the header"), ("Hook tab", "0.40·L wide rounded tab folded 90° from the header")],
        "Retail pegboard hanging, phone accessories, stationery, small toys, blister-free hanging packs."),
}

BUILDERS = {
    "phone-box-telescope": _build_phone_box_telescope,
    "watch-pillow-box": _build_watch_pillow_box,
    "eyeglasses-case-box": _build_eyeglasses_case_box,
    "double-lid-mailer": _build_double_lid_mailer,
    "cube-gift-box": _build_cube_gift_box,
    "frame-window-box": _build_frame_window_box,
    "cake-carrier-tall": _build_cake_carrier_tall,
    "bento-lunch-box": _build_bento_lunch_box,
    "pizza-slice-tray": _build_pizza_slice_tray,
    "cookie-window-carton": _build_cookie_window_carton,
    "ice-cream-cone-holder": _build_ice_cream_cone_holder,
    "juice-tetra-gable": _build_juice_tetra_gable,
    "dropper-serum-box": _build_dropper_serum_box,
    "lipstick-slim-carton": _build_lipstick_slim_carton,
    "soap-band-belly": _build_soap_band_belly,
    "blister-pharma-carton": _build_blister_pharma_carton,
    "gift-set-duo-tray": _build_gift_set_duo_tray,
    "shoe-box-hinged": _build_shoe_box_hinged,
    "tie-belt-sleeve": _build_tie_belt_sleeve,
    "business-card-box": _build_business_card_box,
    "envelope-clasp-mailer": _build_envelope_clasp_mailer,
    "pallet-tray-collar": _build_pallet_tray_collar,
    "shipping-divider-box": _build_shipping_divider_box,
    "tier-step-display": _build_tier_step_display,
    "hang-tab-sleeve": _build_hang_tab_sleeve,
}

# Structures whose height runs along the flat sheet's y axis (3D viewer turns them upright)
TUBE = {
    "cookie-window-carton", "juice-tetra-gable", "dropper-serum-box", "lipstick-slim-carton",
    "soap-band-belly", "blister-pharma-carton", "hang-tab-sleeve",
}

# Flat-folded structures (stay flat at 100%, like an envelope)
FLAT = {"envelope-clasp-mailer"}


def register():
    """Merge the Wave 3 structures into the geometry engine (idempotent)."""
    g.STRUCTURES.update(SPECS)
    g.STRUCTURE_ORDER[:] = list(g.STRUCTURES.keys())
    g._BUILDERS.update(BUILDERS)
    if hasattr(g, "_TUBE_STRUCTURES"):
        g._TUBE_STRUCTURES |= set(TUBE)


register()
