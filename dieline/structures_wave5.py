"""ParcelDie Wave 5 structural expansion: #102 — cake-popup-handle-box.

Reference: the user's two photos (attachments/2026-12-25) — a one-piece bakery cake box whose
lid carries two arched "wing" flaps cut from the lid centre; the wings pop up together and stand
face-to-face as a tall carry handle with a real finger hole, with no separate handle piece.  The
2-piece Twosome-style ``cake-carrier-tall`` stays untouched as its own structure.

User feedback (2026-12-26): "박스 손잡이가 왜 없냐 케이크 형상은 저게 맞는데 앞뒤가 열리는
형상이여야지" — rebuilt to the real bakery box the photos show (v2).  Direct feedback after v2:
"앞뒤 개폐는 잘 했어요 근데 손잡이 구멍도 없도 손잡이 형상은 왜 그래요?" — the front / back
opening stays exactly as built in v2; ONLY the handle is rebuilt (v3):

  * the old notched wings + bent grip bar + hook tab are gone;
  * the handle is now a clean, tall, mirror-symmetric PAIR of arched wings (wing_l / wing_r),
    cut from the lid centre, hinged on lines parallel to the box length, standing 90° up a
    narrow slit g (~2 mm) apart, face-to-face;
  * each wing carries a real pill / stadium FINGER HOLE (pierced cut-out, kind='handle') at the
    same height and the same span along the box, so at 100 % fold both holes line up 1:1 as one
    clean hand hole (red cut lines in 2D, a real through-hole in the 3D viewer);
  * the solid grip band above the hole is kept thick (≈ 23 mm on the default box, cap 28 mm) so
    the corrugated board does not tear when the cake is carried.

Construction (z-up, single part "main", 1 blank, 1 seam glue tab) — unchanged from v2:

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
      - wing_l / wing_r — two identical mirror-symmetric arch wings (rounded shoulder corners at
        the top, hinge at the bottom) hinged on the lid strip (lid_mid) between them (gap g);
        both fold up 90° and stand facing each other, g apart;
      - one pill / stadium finger hole through each wing (hole height eh across the wing, length
        ew along the box), placed h_bot above the hinge with a solid grip band h_top below the
        wing top; the two holes are mirror images about the lid centre line, so once standing
        they coincide exactly (same height z, same span y) — one hand passes through both.
    The arch is sized for a real adult hand: the wings stand hl ≈ 72.5 mm above the lid on the
    default 240 × 200 × 120 box, hole ≈ 98.8 × 26.1 mm, grip band ≈ 23.2 mm.

PET WINDOW FILM PATCH (user feedback 2026-12-26: "뚫린곳에 투명 비닐같은거 붙지 않냐" — the two
    wing cut-outs leave an opening in the lid centre, and real bakery pop-up-handle boxes glue a
    clear PET / PVC film sheet over that opening on the lid underside so dust and chill air stay
    out).  The patch is a plain rectangle: the wing cut-out bounding box plus an adhesive border
    (nominal 9 mm on every side, clamped to the lid panel so it never crosses a crease).  2D shows
    it as a dashed FILM guide + 'PET WINDOW FILM' dimension label (non-cutting); 3D lays it on the
    lid underside as a translucent glossy film that fades in as the wings lift off the lid (hidden
    on the 0 % flat blank).  See film_dims().

Fold order (handcrafted fold windows, 0..1 slider):
    0.00–0.10  glue tab folds under onto the base
    0.04–0.22  side wall R stands up
    0.16–0.40  lid folds over the tube
    0.22–0.36  dust flaps of side wall R fold in
    0.30–0.50  side wall L folds down to close the tube
    0.42–0.56  dust flaps of side wall L fold in
    0.40–0.62  wings pop up from the lid centre (finger holes rise with them)
    0.54–0.72  FRONT + BACK WALLS fold up 90°  (flat / OPEN until here -> 50 % = front & back open)
    0.72–0.86  lid end lock flaps drop down outside the walls, tongues onto the slits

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


def _arc(cx, cy, r, a0, a1, n=8):
    return [(cx + r * math.cos(a0 + (a1 - a0) * k / float(n)),
             cy + r * math.sin(a0 + (a1 - a0) * k / float(n))) for k in range(n + 1)]


def handle_dims(Wm, Lm, t=1.5):
    """Derived pop-up handle dimensions (mm) — single source for the builder, the finger-hole
    cut-outs, the formulas and the tests.

    Wm = lid width across the tunnel (box width + t): the wings stand across this span.
    Lm = lid length along the hinge lines (box length + t): wing length along the box.

    The handle is a mirror-symmetric PAIR of arch wings hinged on the narrow lid strip between
    them (gap g).  Each wing carries one pill finger hole: hole height eh (across the wing, i.e.
    the standing height span), hole length ew (along the box), solid grip band h_top above the
    hole (to the wing top) and solid band h_bot between the hinge and the hole.  The two holes
    are mirror images about the lid centre line, so at 100 % fold their (y, z) outlines coincide
    1:1 and one hand passes through both.
    """
    g_ = max(2.0, round(t + 0.5, 2))                 # slit between the two hinges (board + 0.5 mm)
    side_m = max(4.0, 0.05 * Wm)                     # solid lid margin outside each wing
    hl_fit = (Wm - g_) / 2.0 - side_m                # largest wing height that stays on the lid
    hl = max(2.0, min(_clamp(0.36 * Wm, 40.0, 96.0), hl_fit))     # wing height above the lid
    Lw_max = Lm - 2.0 * max(4.0, 0.04 * Lm)
    Lw = max(8.0, min(_clamp(0.66 * Lm, 40.0, 220.0), Lw_max))    # wing length along the box
    Lw = max(min(Lw, Lm), 4.0)
    rs = min(0.24 * Lw, 0.45 * hl)                   # arch shoulder radius (the two top corners)
    h_top = min(0.32 * hl, 28.0)                     # solid grip band above the hole
    eh = min(0.36 * hl, 32.0)                        # finger hole height (across the wing)
    ew = min(0.62 * Lw, 110.0, Lw - 2.0 * max(3.0, 0.08 * Lw))    # hole length along the box
    ew = max(ew, 0.0)
    if eh > 0.9 * ew:                                # very narrow lid: keep a real pill, not a slit
        eh = max(0.0, 0.9 * ew)
    h_bot = max(0.0, hl - h_top - eh)                # solid band between hinge and hole
    hole = bool(eh >= 8.0 and ew >= 16.0)            # a real finger hole only when it is hand-sized
    if hole:
        eh = round(eh, 2)
        ew = round(ew, 2)
        h_top = round(h_top, 2)
        hl = round(hl, 2)
        h_bot = round(max(0.0, hl - h_top - eh), 2)
    return {"g": g_, "hl": hl, "Lw": Lw, "rs": rs, "h_top": h_top, "h_bot": h_bot,
            "eh": eh, "ew": ew, "hole": hole, "side_m": side_m}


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


FILM_MARGIN_MM = 9.0        # PET window film adhesive border past the wing cut-outs (each side)


def film_dims(lid_x0, lid_x1, lid_y0, lid_y1, open_x0, open_y0, open_x1, open_y1,
              band_bottom=None, nominal=FILM_MARGIN_MM):
    """PET window-film patch over the lid opening left when the two handle wings lift up (mm,
    flat sheet coordinates, y down — lid panel spans x lid_x0..lid_x1, y lid_y0..lid_y1).

    A plain rectangle: the wing cut-out bounding box (open_x0, open_y0)-(open_x1, open_y1) grown
    by an adhesive border of `nominal` mm on every side.  Each side is clamped to the lid panel
    edge so the film never runs over a crease.  The 'PET WINDOW FILM' label sits centred on the
    left wing face in the solid band above the finger holes (band_bottom = finger-hole top edge,
    or the wing centre when the lid is too small for a pierced hole), clear of the hinge slit; its
    size shrinks with the band and the opening so neighbouring panel labels never collide.
    """
    ml = round(min(nominal, max(0.0, open_x0 - lid_x0)), 2)
    mr = round(min(nominal, max(0.0, lid_x1 - open_x1)), 2)
    mt = round(min(nominal, max(0.0, open_y0 - lid_y0)), 2)
    mb = round(min(nominal, max(0.0, lid_y1 - open_y1)), 2)
    x0 = round(open_x0 - ml, 2); x1 = round(open_x1 + mr, 2)
    y0 = round(open_y0 - mt, 2); y1 = round(open_y1 + mb, 2)
    w = round(x1 - x0, 2); h = round(y1 - y0, 2)
    open_w = open_x1 - open_x0
    bb = band_bottom if (band_bottom is not None and band_bottom > open_y0 + 1.0) else open_y0 + 0.25 * (open_y1 - open_y0)
    band = bb - open_y0
    # two-line label block height ≈ 2.0 × size (cap 0.74 + line step 0.95 + sub 0.44 × 2)
    size = min(2.4, max(1.1, 0.40 * band), max(1.1, 0.085 * open_w))
    size = round(size, 2)
    fs = size * 0.82
    subfs = size * 0.6
    block = fs * 0.74 + size * 0.95 + subfs * 0.74
    centre = 0.5 * (open_y0 + bb)
    label_y = round(centre - block / 2.0 + fs * 0.74, 2)     # main text baseline
    label_x = round(open_x0 + 0.25 * open_w, 2)              # left wing centre — clear of the hinge slit
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1, "w": w, "h": h,
            "margin_nominal": nominal, "margin_min": min(ml, mr, mt, mb),
            "margins": {"left": ml, "right": mr, "top": mt, "bottom": mb},
            "opening": [open_x0, open_y0, open_x1, open_y1],
            "label": "PET WINDOW FILM", "label_x": label_x, "label_y": label_y,
            "label_size": size, "face": "lid_left"}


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
    "lid_back_flap": (0.72, 0.86), "lid_front_flap": (0.72, 0.86),
}


def _pill(cx, cy, width_x, length_y, n=8):
    """Pill / stadium finger-hole loop centred at (cx, cy): short axis `width_x` along flat x
    (the wing's height direction once it stands up), long axis `length_y` along flat y."""
    return g.pill_loop_v(cx, cy, width_x, length_y, n=n)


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
                    lift=-t))   # lies on the base's inner face: one board thickness up, along the
    # face normal (a fixed z nudge let the tab cross side_l while the tube wraps at ~40 %) 

    # ---------------------------------------------------------------- handle layout on the lid (flat y down)
    LX0, LX1 = x2, x3
    cx = round((LX0 + LX1) / 2.0, 2)
    cy = round(Lm / 2.0, 2)
    d = {k: (round(v, 2) if isinstance(v, float) else v) for k, v in handle_dims(Wm, Lm, t).items()}
    g_, hl, Lw, rs, h_top, eh, ew = (d["g"], d["hl"], d["Lw"], d["rs"], d["h_top"], d["eh"], d["ew"])
    # bottom band derived from the 0.01-mm primaries so wing top − hole top = h_top exactly
    h_bot = round(max(0.0, hl - h_top - eh), 2)
    xL = round(cx - g_ / 2.0, 2)             # wing-L hinge line (lid_mid left edge)
    xR = round(cx + g_ / 2.0, 2)             # wing-R hinge line (lid_mid right edge)
    xa = round(xL - hl, 2)                   # wing-L outer edge = top of the standing wing L
    xb = round(xR + hl, 2)                   # wing-R outer edge = top of the standing wing R
    ya = round(cy - Lw / 2.0, 2)
    yb = round(cy + Lw / 2.0, 2)

    # shared corner arcs (same point lists for the wing face, the lid piece and the cut line)
    LcTop = _arc(xa + rs, ya + rs, rs, -math.pi / 2.0, -math.pi, n=8)     # (xa+rs, ya) -> (xa, ya+rs)
    LcTop[0], LcTop[-1] = (round(xa + rs, 2), ya), (xa, round(ya + rs, 2))
    LcBot = _arc(xa + rs, yb - rs, rs, math.pi, math.pi / 2.0, n=8)       # (xa, yb-rs) -> (xa+rs, yb)
    LcBot[0], LcBot[-1] = (xa, round(yb - rs, 2)), (round(xa + rs, 2), yb)
    RcTop = _arc(xb - rs, ya + rs, rs, -math.pi / 2.0, 0.0, n=8)          # (xb-rs, ya) -> (xb, ya+rs)
    RcTop[0], RcTop[-1] = (round(xb - rs, 2), ya), (xb, round(ya + rs, 2))
    RcBot = _arc(xb - rs, yb - rs, rs, 0.0, math.pi / 2.0, n=8)           # (xb, yb-rs) -> (xb-rs, yb)
    RcBot[0], RcBot[-1] = (xb, round(yb - rs, 2)), (round(xb - rs, 2), yb)

    # wing outlines: hinge edge + top edge + rounded shoulders + outer edge + bottom edge
    wing_l = [(xL, ya)] + LcTop + [(xa, round(yb - rs, 2))] + LcBot + [(xL, yb)]
    wing_r = [(xR, ya)] + RcTop + [(xb, round(yb - rs, 2))] + RcBot + [(xR, yb)]
    # identity of shared anchors (rounded lists are reused verbatim as the cut lines)
    wing_l_cut = list(wing_l)
    wing_r_cut = list(wing_r)

    # ---------------------------------------------------------------- lid pieces (one continuous lid panel)
    # lid_left: lid left of the wing + the two corner slivers outside wing L's rounded shoulders
    pl = ([(LX0, 0.0), (xa, 0.0), (xa, ya)] + LcTop + [(xa, round(yb - rs, 2))] + LcBot
          + [(xa, yb), (xa, Lm), (LX0, Lm)])
    faces.append(_f("lid_left", "LID", _p(pl), parent="side_r", hinge=((LX0, 0.0), (LX0, Lm)),
                    angle=90.0, small=True))
    faces.append(_f("lid_top", "LID", _rect(xa, 0.0, xb, ya), parent="lid_left",
                    hinge=((xa, 0.0), (xa, ya)), angle=0.0, print=True,
                    label_pos=(round((xa + xb) / 2.0, 2), round(ya / 2.0, 2))))
    # lid_right: lid right of the wing + the two corner slivers outside wing R's rounded shoulders
    pR = ([(xb, 0.0), (LX1, 0.0), (LX1, Lm), (xb, Lm), (xb, yb)]
          + list(reversed(RcBot)) + list(reversed(RcTop)) + [(xb, ya)])
    faces.append(_f("lid_right", "LID", _p(pR), parent="lid_top", hinge=((xb, 0.0), (xb, ya)),
                    angle=0.0, small=True))
    faces.append(_f("lid_bot", "LID", _rect(xa, yb, xb, Lm), parent="lid_left",
                    hinge=((xa, yb), (xa, Lm)), angle=0.0,
                    label_pos=(round((xa + xb) / 2.0, 2), round((yb + Lm) / 2.0, 2))))
    # lid_mid: the narrow strip between the two wing hinges (floor of the handle slit)
    faces.append(_f("lid_mid", "LID", _rect(xL, ya, xR, yb), parent="lid_top",
                    hinge=((xL, ya), (xR, ya)), angle=0.0, small=True))

    # ---------------------------------------------------------------- pop-up wings (hinged on lid_mid)
    # the label sits in the solid grip band above the finger hole (so it never crosses the hole)
    lx_l = round(xa + 0.5 * h_top, 2) if d["hole"] else round(xa + 0.5 * hl, 2)
    lx_r = round(xb - 0.5 * h_top, 2) if d["hole"] else round(xb - 0.5 * hl, 2)
    faces.append(_f("wing_l", "WING", _p(wing_l), parent="lid_mid",
                    hinge=((xL, ya), (xL, yb)), angle=-90.0, label_pos=(lx_l, cy),
                    label_band_w=round(h_top, 2)))
    faces.append(_f("wing_r", "WING", _p(wing_r), parent="lid_mid",
                    hinge=((xR, ya), (xR, yb)), angle=-90.0, label_pos=(lx_r, cy),
                    label_band_w=round(h_top, 2)))

    # ---------------------------------------------------------------- finger holes (real pierced cut-outs)
    holes = []
    if d["hole"]:
        # mirror images about the lid centre line: same distance from the hinge, same y span
        hcx_l = round(xL - (h_bot + eh / 2.0), 2)
        hcx_r = round(xR + (h_bot + eh / 2.0), 2)
        holes.append({"points": _dedupe(_r4(_pill(hcx_l, cy, eh, ew)), closed=True),
                      "face": "wing_l", "kind": "handle"})
        holes.append({"points": _dedupe(_r4(_pill(hcx_r, cy, eh, ew)), closed=True),
                      "face": "wing_r", "kind": "handle"})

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

    # ---------------------------------------------------------------- PET window film patch
    # clear film glued to the lid underside over the wing opening: bounding box of both wing
    # cut-outs + 9 mm (clamped) adhesive border; label centred in the solid band above the holes
    _band_bottom = (cy - ew / 2.0) if d["hole"] else cy
    film = film_dims(LX0, LX1, 0.0, Lm, xa, ya, xb, yb, band_bottom=_band_bottom)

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

    # wing cut-out outlines (rounded faces = the real opening left in the lid once the wings
    # stand up) — the 3D film patch is clipped / laid over exactly these two openings
    _fby = {fc["id"]: fc for fc in faces}
    film["openings"] = [list(_fby["wing_l"]["poly"]), list(_fby["wing_r"]["poly"])]

    # the receiving lock slits on the front / back walls are added by dieline/lock_slits.py
    # (_slits_cake_popup_handle_box -> kind='lock_slit'), sharing lip_dims() with this builder.
    return {"faces": faces, "holes": holes, "extra_folds": extra_folds, "cut_extra": cut_extra,
            "pet_film": film}


SPECS = {
    "cake-popup-handle-box": _mk(
        "Pop-Up Handle Cake Box", "1-piece pop-up handle", "food",
        "1-piece tube · drop-down front/back walls · twin arch-wing pop-up handle with pill finger holes",
        "One-piece bakery cake box: the blank wraps into a tube (base, two side walls, lid) held by one "
        "seam glue tab — the front and back walls are unglued drop-down flaps hinged on the base, so they "
        "fold flat open to slide the cake in and out. The lid's end lock flaps drop down outside those "
        "walls and their lock tongues catch in die-cut slits. Two identical arch wings cut from the lid "
        "centre pop up 90° and stand side by side as the carry handle; each wing has a pierced pill "
        "finger hole and the two holes line up 1:1 when the handle stands (no separate handle piece). "
        "The lid opening left by the lifted wings is backed by a clear PET window film patch glued to "
        "the lid underside (dashed FILM guide in 2D, translucent film in 3D).",
        L3(240, 200, 120), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(240, 200, 120), (220, 220, 130), (280, 240, 140), (200, 170, 100)],
        [("PET window film", "clear PET film patch glued to the lid underside: wing cut-out opening + "
                              "9 mm adhesive border all round (clamped to the lid panel); w × h shown in 2D, "
                              "translucent film in 3D once the wings lift"),
         ("Tube wrap (flat x)", "(W+t) base + (H+t) side + (W+t) lid + (H+t) side + seam glue tab"),
         ("Drop-down front / back walls", "(W+t) × (H+t), hinged on the base's short edges — no glue, fold flat open"),
         ("Lid end lock flaps ×2", "depth lf = clamp(0.42·H, 26, 62) mm + centred lock tongue tab_w = 0.42·W × tab_h = clamp(0.075·W, 8, 14) mm"),
         ("Handle hinge slit", "g = t + 0.5 mm (≥ 2 mm) = narrow gap between the two standing wings"),
         ("Wing height", "hl = min(clamp(0.36·W, 40, 96), (W − g)/2 − side_m) mm ≈ 0.36·W (72.5 mm default)"),
         ("Wing length", "Lw = min(clamp(0.66·L, 40, 220), L − 2·max(4, 0.04·L)) mm (159.4 mm default)"),
         ("Arch shoulders", "r_s = min(0.24·Lw, 0.45·hl) mm — rounded top corners of both wings"),
         ("Finger hole ×2", "pill cut-out: height eh = min(0.36·hl, 32) mm, length ew = min(0.62·Lw, 110) mm, 1:1 mirrored on wing L / wing R"),
         ("Grip band", "h_top = min(0.32·hl, 28) mm solid board above the hole (≈ 23.2 mm default); bottom band h_bot = hl − h_top − eh"),
         ("Dust flaps ×4", "depth dd = clamp(0.32·H, 24, 80) mm on each side wall end edge, one layer gap behind the wall"),
         ("Fold order", "glue tab → side wall R → lid → dust R → side wall L → dust L → wings up → front/back walls up → "
                        "lid lock flaps")],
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
