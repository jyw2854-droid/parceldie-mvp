"""ParcelDie Wave 5 structural expansion: #102 — cake-popup-handle-box.

Reference: the user's two photos (attachments/2026-12-25) — a one-piece bakery cake box whose
lid carries two arched "wing" flaps cut from the lid centre; the wings pop up together and
interlock into a tall carry handle, with no separate handle piece.  The 2-piece Twosome-style
``cake-carrier-tall`` stays untouched as its own structure.

User feedback (2026-12-26): "박스 손잡이가 왜 없냐 케이크 형상은 저게 맞는데 앞뒤가 열리는
형상이여야지" — the first cut glued all four walls into a top-opening tray and its handle only
peeked ~20 mm above the lid.  Rebuilt to the real bakery box the photos show:

Construction (z-up, single part "main", 1 blank, 1 seam glue tab):

  * TUBE WRAP around the W × H cross-section — four panels strung along the flat sheet's x:
        base (W) | side wall R (H) | LID (W) | side wall L (H) | glue tab
    The three creases are parallel to the box length (L); the glue tab folds under and bonds to
    the base's inner face (the only glue joint on the box — front / back walls are NOT glued).
  * DROP-DOWN FRONT + BACK WALLS — each is an end flap hinged on the base's short edge, standing
    H + t tall at 90°.  With no glue they fold down flat outside the box, so the cake slides in
    and out from the front or the back.
  * LID END LOCK FLAPS — the lid's front / back end flaps fold down OUTSIDE the two drop-down
    walls, and each carries a centred lock tongue that lands 1:1 on a die-cut receiving slit in
    its wall (dieline/lock_slits.py -> _slits_cake_popup_handle_box: 1 slit on "front", 1 on "back").
    Unlocking the two tongues lets both walls drop open.
  * DUST FLAPS — a rounded dust flap on each side wall's end edge folds in 90° behind the end
    wall (nudged one board thickness inside so it never z-fights the wall).
  * POP-UP HANDLE (cut from the lid centre, hinged on lines parallel to the box length):
      - wing_l / wing_r — two arched wings hinged on the lid strip between them (gap g);
        they fold up 90° and stand facing each other, g apart (the tunnel a hand grips);
      - grip — the crown band of wing L, hinged at hc above the lid; it folds 90° across the
        gap and bridges over wing R's recessed crown (clearance z_clr);
      - hook — the tongue at the end of the grip bar; it folds 90° down and locks BEHIND wing R
        (outside its face, o_clr clear) so the two wings interlock.
    The arch is sized for a real adult hand: the clear height under the grip is hc ≈ 37 mm and
    the wings stand hl ≈ 66 mm above the lid on the default 240 × 200 × 120 box.

Fold order (handcrafted fold windows, 0..1 slider):
    0.00–0.10  glue tab folds under onto the base
    0.04–0.22  side wall R stands up
    0.16–0.40  lid folds over the tube
    0.22–0.36  dust flaps of side wall R fold in
    0.30–0.50  side wall L folds down to close the tube
    0.42–0.56  dust flaps of side wall L fold in
    0.40–0.62  wings pop up from the lid centre
    0.54–0.72  FRONT + BACK WALLS fold up 90°  (flat / OPEN until here -> 50 % = front & back open)
    0.62–0.80  grip bar folds 90° across the gap, over wing R's crown
    0.72–0.86  lid end lock flaps drop down outside the walls, tongues onto the slits
    0.80–0.94  hook tab folds 90° down behind wing R -> interlocked handle

NOTE: there is no FEFCO/ECMA code for this structure, so production_spec.gate_for() keeps it
``Beta / preview only`` (paid export locked, free 2D preview / watermarked PNG / A4 test-fold
PDF allowed) until a mock-up record is signed off.
"""
from __future__ import annotations

import math

from . import geometry as g
from . import structures_wave1 as w1
from . import structures_wave3 as w3

_f = w1._f
_rect = w1._rect
_p = w3._p
_mk = w1._mk
L3 = w1.L3


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _r4(pts):
    """Snap flat coordinates to 0.01 mm so faces that share an edge carry identical vertices
    (union_outline splits segments by 1e-3-rounded keys; 2-decimal coordinates never straddle)."""
    return [(round(float(x), 2), round(float(y), 2)) for x, y in pts]


def _dedupe(pts, closed=True):
    """Drop consecutive duplicate vertices (arc endpoints that coincide with explicit anchors)."""
    out = []
    for p in pts:
        if not out or abs(p[0] - out[-1][0]) > 1e-9 or abs(p[1] - out[-1][1]) > 1e-9:
            out.append(p)
    if closed and len(out) > 1 and abs(out[0][0] - out[-1][0]) <= 1e-9 and abs(out[0][1] - out[-1][1]) <= 1e-9:
        out.pop()
    return out


def _arc(cx, cy, r, a0, a1, n=6):
    return [(cx + r * math.cos(a0 + (a1 - a0) * k / float(n)),
             cy + r * math.sin(a0 + (a1 - a0) * k / float(n))) for k in range(n + 1)]


def handle_dims(Wm, Lm):
    """Derived pop-up handle dimensions (mm) — single source for the builder and the formulas.

    Wm = lid width across the tunnel (box width + t): the wings stand across this span.
    Lm = lid length along the hinge lines (box length + t): wing / grip-bar length.
    """
    o_clr = 1.2                                     # grip bar passes 1.2 mm past wing R's plane
    cy_clr = 0.7                                    # side clearance inside wing R's crown pocket
    z_clr = 0.8                                     # grip bar clearance above wing R's recessed crown
    g_ = min(_clamp(0.14 * Wm, 8.0, 40.0), 0.30 * Wm)   # hinge gap = tunnel width of the handle
    hh = _clamp(0.05 * Wm, 4.0, 12.0)               # hook tab drop (behind wing R)
    side_m = max(5.0, 0.04 * Wm)                    # solid lid margin outside each wing
    b = g_ + o_clr                                  # grip bar depth
    hl_want = _clamp(0.33 * Wm, 28.0, 84.0)         # tall carry arch (adult fingers pass)
    hl = min(hl_want, (Wm - g_ - hh - 2.0 * side_m) / 2.0)
    hl = max(hl, 16.0)
    if hl < b + 8.0:                                # tiny lids: narrow the tunnel to keep an arch
        g_ = max(4.0, hl - o_clr - 8.0)
        b = g_ + o_clr
    hc = hl - b                                     # clear finger height under the grip bar
    if hc < 8.0:
        hc = 8.0
        hl = b + hc
    Lw = min(0.60 * Lm, Lm - 2.0 * max(6.0, 0.04 * Lm))   # wing length along the lid's length
    Lw = max(Lw, 2.0 * (b + 12.0))
    Lw = min(Lw, Lm - 4.0)
    rs = min(0.24 * hl, 0.11 * Lw)                  # shoulder corner radius
    rf = min(b, 0.15 * Lw)                          # concave fillet into the crown recess
    bw = min(0.34 * Lw, Lw - 2.0 * rf - 2.0 * rs - 2.0 * cy_clr - 1.0)
    bw = max(bw, 8.0)
    hw = _clamp(0.56 * bw, 8.0, 34.0)               # hook tab width
    hw = min(hw, bw - 2.0)
    return {"o_clr": o_clr, "cy_clr": cy_clr, "z_clr": z_clr, "g": g_, "hl": hl, "b": b, "hc": hc,
            "Lw": Lw, "rs": rs, "rf": rf, "bw": bw, "hh": hh, "hw": hw}


def lip_dims(Wm, Hm):
    """Lid end lock-flap + lock tongue dimensions (mm) — single source for the builder and
    the receiving-slit plan in dieline/lock_slits.py."""
    lf = _clamp(0.42 * Hm, 26.0, 62.0)              # flap drop outside the drop-down end wall
    lf = min(lf, Hm - 24.0)                         # keep the lock line well above the base
    rc = min(6.0, lf * 0.3, Wm * 0.04)
    inset = _clamp(0.05 * Wm, 3.0, 12.0)            # flap inset from both lid side edges
    x0, x1 = inset, Wm - inset
    tab_w = _clamp(0.42 * Wm, 30.0, 110.0)
    tab_w = min(tab_w, (x1 - x0) - 2.0 * rc - 12.0)
    tab_h = _clamp(0.075 * Wm, 8.0, 14.0)
    tab_h = min(tab_h, lf * 0.55)
    return {"lf": lf, "rc": rc, "inset": inset, "x0": x0, "x1": x1, "tab_w": tab_w, "tab_h": tab_h}


def dust_dims(Wm, Hm):
    """Dust flap (side-wall end flap) depth and corner radius (mm)."""
    dd = _clamp(0.32 * Hm, 24.0, 80.0)
    dd = min(dd, Wm / 2.0 - 6.0)
    dd = max(dd, 10.0)
    ins = _clamp(0.05 * Hm, 2.5, 6.0)               # clear of the side wall's top / bottom edge
    rc = min(0.30 * dd, 8.0, 0.25 * (Hm - 2.0 * ins))
    return {"dd": dd, "ins": ins, "rc": rc}


def _end_flap_poly(x0, x1, y0, lf, tab_w, tab_h, rc, dirn):
    """Lid end lock flap hanging from the edge y = y0 with a centred lock tongue and rounded
    free corners.  dirn = -1 -> flat y decreases (back end), +1 -> flat y increases (front end)."""
    cx = (x0 + x1) / 2.0
    tx0, tx1 = cx - tab_w / 2.0, cx + tab_w / 2.0
    y_edge = -lf
    y_tip = y_edge - tab_h
    ct = min(3.0, tab_h * 0.32)
    ch = min(2.0, tab_h * 0.25)
    pts = [(x0, 0.0), (x0, y_edge + rc)]
    pts += _arc(x0 + rc, y_edge + rc, rc, math.pi, 1.5 * math.pi)[1:]
    pts += [(tx0 - ch, y_edge), (tx0, y_edge - ch), (tx0, y_tip + ct)]
    pts += _arc(tx0 + ct, y_tip + ct, ct, math.pi, 1.5 * math.pi)[1:]
    pts += [(tx1 - ct, y_tip)]
    pts += _arc(tx1 - ct, y_tip + ct, ct, 1.5 * math.pi, 2.0 * math.pi)[1:]
    pts += [(tx1, y_edge - ch), (tx1 + ch, y_edge), (x1 - rc, y_edge)]
    pts += _arc(x1 - rc, y_edge + rc, rc, 1.5 * math.pi, 2.0 * math.pi)[1:]
    pts += [(x1, 0.0)]
    # local yl is negative outward; map outward distance s = -yl to y = y0 + dirn * s
    out = [(x, y0 + dirn * (-yl)) for x, yl in pts]
    if dirn > 0:
        out = list(reversed(out))                    # keep the same winding direction
    return _p(out)


def _dust_poly(xa, xb, y0, dd, rc, dirn):
    """Rounded dust flap hinged on the side wall's end edge y = y0 (outward = dirn)."""
    pts = [(xa, 0.0), (xa, dd - rc)]
    n = 6
    # left free corner: centre (xa + rc, dd - rc), 180° -> 90° in the outward-distance frame
    for k in range(1, n + 1):
        a = math.pi - (math.pi / 2.0) * (k / float(n))
        pts.append((xa + rc + rc * math.cos(a), dd - rc + rc * math.sin(a)))
    # right free corner: centre (xb - rc, dd - rc), 90° -> 0°
    for k in range(0, n + 1):
        a = (math.pi / 2.0) * (1.0 - k / float(n))
        pts.append((xb - rc + rc * math.cos(a), dd - rc + rc * math.sin(a)))
    pts.append((xb, 0.0))
    out = [(x, y0 + dirn * s) for x, s in pts]
    if dirn > 0:
        out = list(reversed(out))
    return _p(out)


# handcrafted fold windows (start, end) as fractions of the 0..1 fold slider
_WIN = {
    "glue": (0.00, 0.10),
    "side_r": (0.04, 0.22),
    "lid_left": (0.16, 0.40), "lid_top": (0.16, 0.40), "lid_mid": (0.16, 0.40),
    "lid_right": (0.16, 0.40), "lid_bot": (0.16, 0.40),   # co-planar lid partitions (angle 0)
    "dust_rb": (0.22, 0.36), "dust_rf": (0.22, 0.36),
    "side_l": (0.30, 0.50),
    "dust_lb": (0.42, 0.56), "dust_lf": (0.42, 0.56),
    "wing_l": (0.40, 0.62), "wing_r": (0.40, 0.62),
    "back": (0.54, 0.72), "front": (0.54, 0.72),           # drop-down walls: OPEN until here
    "grip": (0.62, 0.80),
    "lid_back_flap": (0.72, 0.86), "lid_front_flap": (0.72, 0.86),
    "hook": (0.80, 0.94),
}


def _build_cake_popup_handle_box(L, W, H, t):
    """1-piece pop-up handle cake box with drop-down front / back walls — see module docstring."""
    Lm, Wm, Hm = L + t, W + t, H + t
    faces = []

    # ---------------------------------------------------------------- flat sheet stations (x across, y down)
    x1 = round(Wm, 2)                        # base | side wall R
    x2 = round(Wm + Hm, 2)                   # side wall R | lid (lid hinge line)
    x3 = round(2.0 * Wm + Hm, 2)             # lid | side wall L
    x4 = round(2.0 * Wm + 2.0 * Hm, 2)       # side wall L far edge
    g_tab = round(min(16.0, max(8.0, 0.09 * Lm), 0.30 * Hm), 2)
    x5 = round(x4 + g_tab, 2)
    Lm = round(Lm, 2)
    Wm = round(Wm, 2)
    Hm = round(Hm, 2)

    # ---------------------------------------------------------------- tube wrap: base | side R | lid | side L | glue
    faces.append(_f("base", "BASE", _rect(0.0, 0.0, x1, Lm)))
    faces.append(_f("side_r", "SIDE WALL", _rect(x1, 0.0, x2, Lm), parent="base",
                    hinge=((x1, 0.0), (x1, Lm)), angle=90.0))
    # glue tab: folds under side wall L and bonds to the base's inner face (the only glue joint)
    tp = min(4.0, Lm * 0.06)
    faces.append(_f("glue", "GLUE", [(x4, 0.0), (x5, tp), (round(x5 - min(3.0, g_tab * 0.25), 2), round(Lm - tp, 2)), (x4, Lm)],
                    parent="side_l", hinge=((x4, 0.0), (x4, Lm)), angle=90.0, small=True, is_glue=True,
                    nudge=(0.0, 0.0, t)))

    # ---------------------------------------------------------------- handle layout on the lid (flat y down)
    LX0, LX1 = x2, x3
    cx = round((LX0 + LX1) / 2.0, 2)
    cy = round(Lm / 2.0, 2)
    d = {k: round(v, 2) for k, v in handle_dims(Wm, Lm).items()}   # 0.01 mm primaries
    hl, g_, b, hc, Lw, bw, hh, hw, rs, rf = (d["hl"], d["g"], d["b"], d["hc"], d["Lw"], d["bw"], d["hh"],
                                             d["hw"], d["rs"], d["rf"])
    xh = round(cx + hh / 2.0, 2)             # centre the whole handle (wings + hook) on the lid
    xL = round(xh - g_ / 2.0, 2)
    xR = round(xL + g_, 2)
    xa = round(xL - hl, 2)
    xb = round(xR + hl, 2)
    ya = round(cy - Lw / 2.0, 2)
    yb = round(cy + Lw / 2.0, 2)
    hw2 = round(bw / 2.0 + d["cy_clr"], 2)
    hc2 = round(hc - d["z_clr"], 2)
    x_cre = round(xL - hc, 2)                # grip crease on wing L (u = hc)
    x_floor = round(xR + hc2, 2)             # recess floor of wing R (u = hc2)

    def _aR(cx_, cy_, r_, a0, a1, n=6):
        """Arc with x = cx + r cos a (wing-R side / pocket)."""
        return [(cx_ + r_ * math.cos(a0 + (a1 - a0) * k / float(n)),
                 cy_ + r_ * math.sin(a0 + (a1 - a0) * k / float(n))) for k in range(n + 1)]

    def _aL(cx_, cy_, r_, a0, a1, n=6):
        """Arc with x = cx - r cos a (wing-L side, mirrored in x)."""
        return [(cx_ - r_ * math.cos(a0 + (a1 - a0) * k / float(n)),
                 cy_ + r_ * math.sin(a0 + (a1 - a0) * k / float(n))) for k in range(n + 1)]

    # shared absolute arcs (same point lists for the wing face, the lid piece and the cut line) —
    # endpoints forced to the exact 0.01 mm anchor points so every shared vertex is bit-identical
    def _end(pts, p0, p1):
        pts = list(pts)
        pts[0], pts[-1] = p0, p1
        return pts

    y_up_in = round(cy - (bw / 2.0 + rf), 2)        # wing L outer edge above the upper fillet
    y_up_inR = round(cy - (hw2 + rf), 2)            # wing R outer edge above the upper fillet
    y_lo_in = round(cy + bw / 2.0 + rf, 2)
    y_lo_inR = round(cy + hw2 + rf, 2)
    y_bw_t, y_bw_b = round(cy - bw / 2.0, 2), round(cy + bw / 2.0, 2)
    y_hw_t, y_hw_b = round(cy - hw / 2.0, 2), round(cy + hw / 2.0, 2)
    y_hw2_t, y_hw2_b = round(cy - hw2, 2), round(cy + hw2, 2)
    Lc_u = _end(_aL(xa + rs, ya + rs, rs, -math.pi / 2.0, 0.0), (round(xa + rs, 2), ya), (xa, round(ya + rs, 2)))
    Lf_u = _end(_aL(xa + rf, y_up_in, rf, 0.0, math.pi / 2.0), (xa, y_up_in), (round(xa + rf, 2), y_bw_t))
    Lf_l = _end(_aL(xa + rf, y_lo_in, rf, -math.pi / 2.0, 0.0), (round(xa + rf, 2), y_bw_b), (xa, y_lo_in))
    Lc_l = _end(_aL(xa + rs, yb - rs, rs, 0.0, math.pi / 2.0), (xa, round(yb - rs, 2)), (round(xa + rs, 2), yb))
    Rc_u = _end(_aR(xb - rs, ya + rs, rs, -math.pi / 2.0, 0.0), (round(xb - rs, 2), ya), (xb, round(ya + rs, 2)))
    Rf_u = _end(_aR(xb - rf, y_up_inR, rf, 0.0, math.pi / 2.0), (xb, y_up_inR), (round(xb - rf, 2), y_hw2_t))
    Rf_l = _end(_aR(xb - rf, y_lo_inR, rf, -math.pi / 2.0, 0.0), (round(xb - rf, 2), y_hw2_b), (xb, y_lo_inR))
    Rc_l = _end(_aR(xb - rs, yb - rs, rs, 0.0, math.pi / 2.0), (xb, round(yb - rs, 2)), (round(xb - rs, 2), yb))

    # wing-L face: wing only (hinge edge + rounded outline + crown crease at x_cre)
    wing_l_face = ([(xL, ya)] + Lc_u + [(xa, y_up_in)] + Lf_u + [(x_cre, y_bw_t), (x_cre, y_bw_b)] + Lf_l
                   + [(xa, round(yb - rs, 2))] + Lc_l + [(xL, yb)])
    # wing-L flap cut outline: wing + grip bar + hook tab (hinge-top corner round to hinge-bottom)
    xh_t = round(xa - hh, 2)
    wing_l_cut = ([(xL, ya)] + Lc_u + [(xa, y_up_in)] + Lf_u
                  + [(xa, y_bw_t), (xa, y_hw_t), (xh_t, y_hw_t), (xh_t, y_hw_b), (xa, y_hw_b), (xa, y_bw_b)] + Lf_l
                  + [(xa, round(yb - rs, 2))] + Lc_l + [(xL, yb)])
    # wing-R flap cut outline (with its recessed crown)
    wing_r_cut = ([(xR, ya)] + Rc_u + [(xb, y_up_inR)] + Rf_u + [(x_floor, y_hw2_t), (x_floor, y_hw2_b)] + Rf_l
                  + [(xb, round(yb - rs, 2))] + Rc_l + [(xR, yb)])

    # ---------------------------------------------------------------- lid pieces (one continuous lid panel)
    # lid_left: left lid part + wing-L corner/fillet margins + hook notch (hinged on side wall R)
    pl = ([(LX0, 0.0), (xa, 0.0), (xa, ya)] + Lc_u + [(xa, y_up_in)] + Lf_u
          + [(xa, y_bw_t), (xa, y_hw_t), (xh_t, y_hw_t), (xh_t, y_hw_b), (xa, y_hw_b), (xa, y_bw_b)] + Lf_l
          + [(xa, round(yb - rs, 2))] + Lc_l + [(xa, yb), (xa, Lm), (LX0, Lm)])
    faces.append(_f("lid_left", "LID", _p(pl), parent="side_r", hinge=((LX0, 0.0), (LX0, Lm)),
                    angle=90.0, small=True))
    faces.append(_f("lid_top", "LID", _rect(xa, 0.0, xb, ya), parent="lid_left",
                    hinge=((xa, 0.0), (xa, ya)), angle=0.0, print=True,
                    label_pos=(round((xa + xb) / 2.0, 2), round(ya / 2.0, 2))))
    # lid_right: right lid part + wing-R corner slivers + the crown pocket under the grip bar
    pR = ([(xb, 0.0), (LX1, 0.0), (LX1, Lm), (xb, Lm), (xb, yb)]
          + list(reversed(Rc_l)) + [(xb, y_lo_inR)]
          + list(reversed(Rf_l)) + [(x_floor, y_hw2_b), (x_floor, y_hw2_t)]
          + list(reversed(Rf_u)) + [(xb, y_up_inR)]
          + list(reversed(Rc_u)) + [(xb, ya)])
    faces.append(_f("lid_right", "LID", _p(pR), parent="lid_top", hinge=((xb, 0.0), (xb, ya)),
                    angle=0.0, small=True))
    faces.append(_f("lid_bot", "LID", _rect(xa, yb, xb, Lm), parent="lid_left",
                    hinge=((xa, yb), (xa, Lm)), angle=0.0,
                    label_pos=(round((xa + xb) / 2.0, 2), round((yb + Lm) / 2.0, 2))))
    # lid_mid: the strip between the two wing hinges (tunnel floor under the grip bar)
    faces.append(_f("lid_mid", "LID", _rect(xL, ya, xR, yb), parent="lid_top",
                    hinge=((xL, ya), (xR, ya)), angle=0.0, small=True))

    # ---------------------------------------------------------------- pop-up wings (hinged on lid_mid)
    faces.append(_f("wing_l", "WING", _p(wing_l_face), parent="lid_mid",
                    hinge=((xL, ya), (xL, yb)), angle=-90.0,
                    label_pos=(round(xL - 0.50 * hl, 2), round(cy - 0.38 * Lw, 2))))
    faces.append(_f("wing_r", "WING", _p(wing_r_cut), parent="lid_mid",
                    hinge=((xR, ya), (xR, yb)), angle=-90.0,
                    label_pos=(round(xR + 0.50 * hl, 2), round(cy - 0.38 * Lw, 2))))
    # grip bar: hinged on wing L's crown crease (u = hc), folds 90° across the hinge gap
    faces.append(_f("grip", "GRIP BAR", _rect(xa, y_bw_t, x_cre, y_bw_b),
                    parent="wing_l", hinge=((x_cre, y_bw_t), (x_cre, y_bw_b)),
                    angle=-90.0, label_pos=(round((xa + x_cre) / 2.0, 2), cy)))
    # hook tab: hinged on the grip bar's outer edge (u = hl), folds 90° down behind wing R
    faces.append(_f("hook", "HOOK", _rect(xh_t, y_hw_t, xa, y_hw_b),
                    parent="grip", hinge=((xa, y_hw_t), (xa, y_hw_b)),
                    angle=-90.0, small=True))

    # ---------------------------------------------------------------- drop-down front / back walls (hinged on the base)
    faces.append(_f("back", "BACK WALL", _rect(0.0, -Hm, x1, 0.0), parent="base",
                    hinge=((0.0, 0.0), (x1, 0.0)), angle=90.0))
    faces.append(_f("front", "FRONT WALL", _rect(0.0, Lm, x1, round(Lm + Hm, 2)), parent="base",
                    hinge=((0.0, Lm), (x1, Lm)), angle=90.0))

    # ---------------------------------------------------------------- lid end lock flaps (drop outside the walls)
    ld = {k: round(v, 2) for k, v in lip_dims(Wm, Hm).items()}
    fx0, fx1 = round(LX0 + ld["x0"], 2), round(LX0 + ld["x1"], 2)
    back_lip = _end_flap_poly(fx0, fx1, 0.0, ld["lf"], ld["tab_w"], ld["tab_h"], ld["rc"], -1.0)
    front_lip = _end_flap_poly(fx0, fx1, Lm, ld["lf"], ld["tab_w"], ld["tab_h"], ld["rc"], 1.0)
    faces.append(_f("lid_back_flap", "LID FLAP", back_lip, parent="lid_top",
                    hinge=((xa, 0.0), (xb, 0.0)), angle=90.0, nudge=(0.0, t, 0.0)))
    faces.append(_f("lid_front_flap", "LID FLAP", front_lip, parent="lid_bot",
                    hinge=((xa, Lm), (xb, Lm)), angle=90.0, nudge=(0.0, -t, 0.0)))

    # ---------------------------------------------------------------- dust flaps on both side walls' end edges
    du = {k: round(v, 2) for k, v in dust_dims(Wm, Hm).items()}
    dd, ins, rcd = du["dd"], du["ins"], du["rc"]
    faces.append(_f("dust_rb", "DUST FLAP", _dust_poly(round(x1 + ins, 2), round(x2 - ins, 2), 0.0, dd, rcd, -1.0),
                    parent="side_r", hinge=((round(x1 + ins, 2), 0.0), (round(x2 - ins, 2), 0.0)), angle=90.0,
                    nudge=(0.0, -t, 0.0)))
    faces.append(_f("dust_rf", "DUST FLAP", _dust_poly(round(x1 + ins, 2), round(x2 - ins, 2), Lm, dd, rcd, 1.0),
                    parent="side_r", hinge=((round(x1 + ins, 2), Lm), (round(x2 - ins, 2), Lm)), angle=90.0,
                    nudge=(0.0, t, 0.0)))
    faces.append(_f("dust_lb", "DUST FLAP", _dust_poly(round(x3 + ins, 2), round(x4 - ins, 2), 0.0, dd, rcd, -1.0),
                    parent="side_l", hinge=((round(x3 + ins, 2), 0.0), (round(x4 - ins, 2), 0.0)), angle=90.0,
                    nudge=(0.0, -t, 0.0)))
    faces.append(_f("dust_lf", "DUST FLAP", _dust_poly(round(x3 + ins, 2), round(x4 - ins, 2), Lm, dd, rcd, 1.0),
                    parent="side_l", hinge=((round(x3 + ins, 2), Lm), (round(x4 - ins, 2), Lm)), angle=90.0,
                    nudge=(0.0, t, 0.0)))

    # ---------------------------------------------------------------- tube closing panel: side wall L
    faces.append(_f("side_l", "SIDE WALL", _rect(x3, 0.0, x4, Lm), parent="lid_right",
                    hinge=((x3, 0.0), (x3, Lm)), angle=90.0))

    # ---------------------------------------------------------------- handcrafted fold choreography
    for fc in faces:
        fid = fc["id"]
        if fid in _WIN:
            fc["fold_s"], fc["fold_e"] = _WIN[fid]

    # ---------------------------------------------------------------- extra cut lines (wing cut-outs in the lid)
    cut_extra = [
        {"points": list(wing_l_cut), "kind": "cut", "part": "main"},
        {"points": list(wing_r_cut), "kind": "cut", "part": "main"},
    ]
    # creases along the rest of the lid end-flap hinges (the hinge face covers only xa..xb)
    extra_folds = []
    if fx0 < xa - 1e-6:
        extra_folds.append({"points": [(fx0, 0.0), (xa, 0.0)], "kind": "crease"})
        extra_folds.append({"points": [(fx0, Lm), (xa, Lm)], "kind": "crease"})
    if fx1 > xb + 1e-6:
        extra_folds.append({"points": [(xb, 0.0), (fx1, 0.0)], "kind": "crease"})
        extra_folds.append({"points": [(xb, Lm), (fx1, Lm)], "kind": "crease"})

    # snap every coordinate to 0.01 mm so faces that share an edge (lid pieces <-> wing outlines)
    # carry bit-identical vertices and the union outline never leaves a hairline chain artifact
    for fc in faces:
        fc["poly"] = _dedupe(_r4(fc["poly"]), closed=True)
        if fc.get("hinge"):
            fc["hinge"] = (_r4([fc["hinge"][0]])[0], _r4([fc["hinge"][1]])[0])
        if fc.get("label_pos"):
            fc["label_pos"] = _r4([fc["label_pos"]])[0]
    for ce in cut_extra:
        ce["points"] = _dedupe(_r4(ce["points"]), closed=False)
    for ef in extra_folds:
        ef["points"] = _dedupe(_r4(ef["points"]), closed=False)

    # the receiving lock slits on the front / back walls are added by dieline/lock_slits.py
    # (_slits_cake_popup_handle_box -> kind='lock_slit'), sharing lip_dims() with this builder.
    return {"faces": faces, "holes": [], "extra_folds": extra_folds, "cut_extra": cut_extra}


SPECS = {
    "cake-popup-handle-box": _mk(
        "Pop-Up Handle Cake Box", "1-piece pop-up handle", "food",
        "1-piece tube · drop-down front/back walls · interlocking twin-wing pop-up handle",
        "One-piece bakery cake box: the blank wraps into a tube (base, two side walls, lid) held by one "
        "seam glue tab — the front and back walls are unglued drop-down flaps hinged on the base, so they "
        "fold flat open to slide the cake in and out. The lid's end lock flaps drop down outside those "
        "walls and their lock tongues catch in die-cut slits. Two arched wings cut from the lid centre "
        "pop up and interlock into a tall carry handle (no separate handle piece): wing L's grip bar "
        "bridges the gap and its hook tab locks behind wing R.",
        L3(240, 200, 120), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(240, 200, 120), (220, 220, 130), (280, 240, 140), (200, 170, 100)],
        [("Tube wrap (flat x)", "(W+t) base + (H+t) side + (W+t) lid + (H+t) side + seam glue tab"),
         ("Drop-down front / back walls", "(W+t) × (H+t), hinged on the base's short edges — no glue, fold flat open"),
         ("Lid end lock flaps ×2", "depth lf = clamp(0.42·H, 26, 62) mm + centred lock tongue tab_w = 0.42·W × tab_h = clamp(0.075·W, 8, 14) mm"),
         ("Handle hinge gap", "g = clamp(0.14·W, 8, 40) mm (capped 0.30·W) = tunnel width"),
         ("Wing height", "hl = min(clamp(0.33·W, 28, 84), (W − g − hh − 2·side)/2) mm ≈ 0.33·W"),
         ("Grip bridge", "b = g + 1.2 mm, clear finger height hc = hl − b (≥ 8 mm, ≈ 37 mm on 240×200×120)"),
         ("Wing length", "Lw = min(0.60·L, L − 2·max(6, 0.04·L)) mm"),
         ("Grip bar & hook", "bw = min(0.34·Lw, Lw − 2·rf − 2·rs − 1.4 − 1); hook hh = clamp(0.05·W, 4, 12) mm"),
         ("Dust flaps ×4", "depth dd = clamp(0.32·H, 24, 80) mm on each side wall end edge, one layer gap behind the wall"),
         ("Fold order", "glue tab → side wall R → lid → dust R → side wall L → dust L → wings up → front/back walls up → "
                        "grip bar → lid lock flaps → hook lock")],
        "Whole cakes (1–2호), sheet cakes, pies, cupcakes, pastries and bakery takeaway boxes.",
    ),
}

BUILDERS = {
    "cake-popup-handle-box": _build_cake_popup_handle_box,
}

# Structures whose height runs along the flat sheet's y axis (this box folds z-up)
TUBE = set()
FLAT = set()


def register():
    """Merge the Wave 5 structure into the geometry engine (idempotent)."""
    g.STRUCTURES.update(SPECS)
    g.STRUCTURE_ORDER[:] = list(g.STRUCTURES.keys())
    g._BUILDERS.update(BUILDERS)
    if hasattr(g, "_TUBE_STRUCTURES"):
        g._TUBE_STRUCTURES |= set(TUBE)


register()
