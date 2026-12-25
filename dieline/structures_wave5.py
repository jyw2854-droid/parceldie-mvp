"""ParcelDie Wave 5 structural expansion: #102 — cake-popup-handle-box (1-piece pop-up handle cake box).

Reference: the user's two photos (attachments/2026-12-25) — a one-piece bakery cake box whose
lid carries two arched "wing" flaps cut from the lid centre; the wings pop up together and
interlock into a carry handle, with no separate handle piece.  The 2-piece Twosome-style
``cake-carrier-tall`` stays untouched as its own structure.

Construction (z-up, single part "main", 1 blank):
  * base (L + t) × (W + t) + four walls H + t + 4 corner glue tabs (glued one-piece tube);
  * LID hinged on the back-wall top edge — the lid panel is one continuous piece built from
    five co-planar faces (lid_left / lid_top / lid_right / lid_bot / lid_mid) so the two pop-up
    wings can be cut out of the lid centre (the engine requires every face polygon to be a
    separate, non-overlapping region; the wing outlines are CUT polylines in ``cut_extra``);
  * POP-UP HANDLE (cut from the lid centre):
      - wing_l / wing_r — two arched wings hinged on the lid strip between them (hinge gap g);
        they fold up 90° and stand facing each other, g apart (the tunnel a hand grips);
      - grip — the crown band of wing L, hinged at hc above the lid; it folds 90° across the
        hinge gap and bridges over wing R's recessed crown (clearance z_clr);
      - hook — the tongue at the end of the grip bar; it folds 90° down and locks BEHIND wing R
        (outside its face, o_clr clear) so the two wings interlock;
  * front lip hinged on the lid's front edge, folding 90° down OUTSIDE the front wall and carrying
    a centred lock tongue that lands 1:1 on a die-cut receiving slit in the front wall
    (dieline/lock_slits.py -> _slits_cake_popup_handle_box);
  * two dust flaps on the side-wall top edges (inset clear of the corner glue tabs), nudged one
    layer gap under the lid.

Fold order (handcrafted fold windows, 0..1 slider):
    0.00–0.12  corner glue tabs
    0.04–0.26  walls
    0.24–0.38  dust flaps (under the lid)
    0.36–0.58  lid closes over the box
    0.46–0.70  wings pop up from the lid centre (start lifting as the lid swings shut)
    0.58–0.70  front lip drops outside the front wall (lock tongue onto the slit)
    0.74–0.88  grip bar folds 90° across the gap, over wing R's crown
    0.88–1.00  hook tab folds 90° down behind wing R -> interlocked handle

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
_gap = w1._gap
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


def handle_dims(Lm, Wm):
    """Derived pop-up handle dimensions (mm) — single source for the builder and the formulas."""
    o_clr = 1.2                                     # grip bar passes 1.2 mm past wing R's plane
    cy_clr = 0.7                                    # side clearance inside wing R's crown pocket
    z_clr = 0.8                                     # grip bar clearance above wing R's recessed crown
    g_ = _clamp(0.12 * Lm, 16.0, 36.0)              # hinge gap = tunnel width of the carry handle
    hl = _clamp(0.21 * Lm, 28.0, 56.0)              # wing shoulder height
    b = g_ + o_clr                                  # grip bar depth
    hc = hl - b                                     # grip bar height = clear height under the grip
    if hc < 8.0:
        hl = b + 8.0
        hc = 8.0
    Lw = min(0.62 * Wm, Wm - 16.0)                  # wing length along the lid's depth
    Lw = max(Lw, 2.0 * (b + 12.0))
    Lw = min(Lw, Wm - 6.0)
    rs = min(0.24 * hl, 0.11 * Lw)                  # shoulder corner radius
    rf = min(b, 0.15 * Lw)                          # concave fillet into the crown recess
    bw = min(0.34 * Lw, Lw - 2.0 * rf - 2.0 * rs - 2.0 * cy_clr - 1.0)
    bw = max(bw, 8.0)
    hh = _clamp(0.22 * hl, 5.0, 12.0)               # hook tab drop (behind wing R)
    hw = _clamp(0.56 * bw, 8.0, 34.0)               # hook tab width
    hw = min(hw, bw - 2.0)
    return {"o_clr": o_clr, "cy_clr": cy_clr, "z_clr": z_clr, "g": g_, "hl": hl, "b": b, "hc": hc,
            "Lw": Lw, "rs": rs, "rf": rf, "bw": bw, "hh": hh, "hw": hw}


def lip_dims(Lm, Hm):
    """Front lip + lock tongue dimensions (mm) — single source for the builder and the slit plan."""
    lf = _clamp(0.34 * Hm, 26.0, 46.0)
    lf = min(lf, Hm - 12.0)
    rc = min(6.0, lf * 0.3, Lm * 0.04)
    inset = _clamp(0.02 * Lm, 1.5, 5.0)
    x0, x1 = inset, Lm - inset
    tab_w = _clamp(0.42 * Lm, 30.0, 110.0)
    tab_w = min(tab_w, (x1 - x0) - 2.0 * rc - 12.0)
    tab_h = _clamp(0.075 * Lm, 8.0, 14.0)
    tab_h = min(tab_h, lf * 0.55)
    return {"lf": lf, "rc": rc, "inset": inset, "x0": x0, "x1": x1, "tab_w": tab_w, "tab_h": tab_h}


def _wing_uv_L(d):
    """Wing L boundary (u = distance from the hinge, v = along the hinge) from the hinge-top
    corner round to the hinge-bottom corner.  Includes the crown crease at u = hc."""
    hl, Lw, rs, rf, bw, hc = d["hl"], d["Lw"], d["rs"], d["rf"], d["bw"], d["hc"]
    uv = [(0.0, -Lw / 2.0), (hl - rs, -Lw / 2.0)]
    uv += _arc(hl - rs, -Lw / 2.0 + rs, rs, -math.pi / 2.0, 0.0)[1:]
    uv.append((hl, -(bw / 2.0 + rf)))
    uv += _arc(hl - rf, -(bw / 2.0 + rf), rf, 0.0, math.pi / 2.0)[1:]
    uv.append((hc, -bw / 2.0))
    uv.append((hc, bw / 2.0))
    uv.append((hl - rf, bw / 2.0))
    uv += _arc(hl - rf, bw / 2.0 + rf, rf, -math.pi / 2.0, 0.0)[1:]
    uv.append((hl, Lw / 2.0 - rs))
    uv += _arc(hl - rs, Lw / 2.0 - rs, rs, 0.0, math.pi / 2.0)[1:]
    uv.append((0.0, Lw / 2.0))
    return uv


def _assembly_uv_L(d):
    """Cut outline of the whole wing-L flap (wing + grip bar + hook tab) from the hinge-top
    corner round to the hinge-bottom corner — the part that is cut out of the lid."""
    hl, Lw, rs, rf, bw, hc, hh, hw = (d["hl"], d["Lw"], d["rs"], d["rf"], d["bw"], d["hc"], d["hh"], d["hw"])
    uv = [(0.0, -Lw / 2.0), (hl - rs, -Lw / 2.0)]
    uv += _arc(hl - rs, -Lw / 2.0 + rs, rs, -math.pi / 2.0, 0.0)[1:]
    uv.append((hl, -(bw / 2.0 + rf)))
    uv += _arc(hl - rf, -(bw / 2.0 + rf), rf, 0.0, math.pi / 2.0)[1:]
    uv += [(hl, -bw / 2.0), (hl, -hw / 2.0), (hl + hh, -hw / 2.0), (hl + hh, hw / 2.0),
           (hl, hw / 2.0), (hl, bw / 2.0), (hl - rf, bw / 2.0)]
    uv += _arc(hl - rf, bw / 2.0 + rf, rf, -math.pi / 2.0, 0.0)[1:]
    uv.append((hl, Lw / 2.0 - rs))
    uv += _arc(hl - rs, Lw / 2.0 - rs, rs, 0.0, math.pi / 2.0)[1:]
    uv.append((0.0, Lw / 2.0))
    return uv


def _wing_uv_R(d):
    """Wing R boundary (u = distance from the hinge, v = along the hinge), crown recessed to
    hc - z_clr and widened by cy_clr so the grip bar passes over it with clearance."""
    hl, Lw, rs, rf, bw = d["hl"], d["Lw"], d["rs"], d["rf"], d["bw"]
    hc2 = d["hc"] - d["z_clr"]
    hw2 = bw / 2.0 + d["cy_clr"]
    uv = [(0.0, -Lw / 2.0), (hl - rs, -Lw / 2.0)]
    uv += _arc(hl - rs, -Lw / 2.0 + rs, rs, -math.pi / 2.0, 0.0)[1:]
    uv.append((hl, -(hw2 + rf)))
    uv += _arc(hl - rf, -(hw2 + rf), rf, 0.0, math.pi / 2.0)[1:]
    uv.append((hc2, -hw2))
    uv.append((hc2, hw2))
    uv.append((hl - rf, hw2))
    uv += _arc(hl - rf, hw2 + rf, rf, -math.pi / 2.0, 0.0)[1:]
    uv.append((hl, Lw / 2.0 - rs))
    uv += _arc(hl - rs, Lw / 2.0 - rs, rs, 0.0, math.pi / 2.0)[1:]
    uv.append((0.0, Lw / 2.0))
    return uv


def _front_lip_poly(x0, x1, y0, lf, tab_w, tab_h, rc):
    """Lid front lip hanging below y0 with a centred lock tongue (rounded lip corners)."""
    cx = (x0 + x1) / 2.0
    tx0, tx1 = cx - tab_w / 2.0, cx + tab_w / 2.0
    y_edge = y0 - lf
    y_tip = y_edge - tab_h
    ct = min(3.0, tab_h * 0.32)
    ch = min(2.0, tab_h * 0.25)
    pts = [(x0, y0), (x0, y_edge + rc)]
    pts += _arc(x0 + rc, y_edge + rc, rc, math.pi, 1.5 * math.pi)[1:]
    pts += [(tx0 - ch, y_edge), (tx0, y_edge - ch), (tx0, y_tip + ct)]
    pts += _arc(tx0 + ct, y_tip + ct, ct, math.pi, 0.5 * math.pi)[1:]
    pts += [(tx1 - ct, y_tip)]
    pts += _arc(tx1 - ct, y_tip + ct, ct, 1.5 * math.pi, 2.0 * math.pi)[1:]
    pts += [(tx1, y_edge - ch), (tx1 + ch, y_edge), (x1 - rc, y_edge)]
    pts += _arc(x1 - rc, y_edge + rc, rc, 1.5 * math.pi, 2.0 * math.pi)[1:]
    pts += [(x1, y0)]
    return _p(pts)


# handcrafted fold windows (start, end) as fractions of the 0..1 fold slider
_WIN = {
    "back": (0.04, 0.26), "front": (0.04, 0.26), "left": (0.04, 0.26), "right": (0.04, 0.26),
    "dust_l": (0.24, 0.38), "dust_r": (0.24, 0.38),
    "lid_left": (0.36, 0.58), "lid_bot": (0.36, 0.58), "lid_right": (0.36, 0.58),
    "lid_top": (0.36, 0.58), "lid_mid": (0.36, 0.58),   # co-planar lid partitions (angle 0)
    "front_lip": (0.58, 0.70),
    "wing_l": (0.46, 0.70), "wing_r": (0.46, 0.70),
    "grip": (0.74, 0.88),
    "hook": (0.88, 1.00),
}


def _build_cake_popup_handle_box(L, W, H, t):
    """1-piece pop-up handle cake box — see module docstring."""
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _gap(t)
    faces = []

    # ---------------------------------------------------------------- base + 4 walls + corner glue tabs
    faces += w3._base_walls("", Lm, Wm, Hm, t=t)

    # ---------------------------------------------------------------- handle layout on the lid (flat y down)
    y1 = -Hm
    y0 = y1 - Wm
    cx = Lm / 2.0
    cy = (y0 + y1) / 2.0
    d = {k: round(v, 2) for k, v in handle_dims(Lm, Wm).items()}   # 0.01 mm primaries
    hl, g_, b, hc, Lw, bw, hh, hw, rs, rf = (d["hl"], d["g"], d["b"], d["hc"], d["Lw"], d["bw"], d["hh"],
                                             d["hw"], d["rs"], d["rf"])
    cy = round(cy, 2)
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
    # lid_left: left lid part + wing-L corner/fillet margins + hook notch
    xh_t = round(xa - hh, 2)
    pl = ([(0.0, y0), (xa, y0), (xa, ya)] + Lc_u + [(xa, y_up_in)] + Lf_u
          + [(xa, y_bw_t), (xa, y_hw_t), (xh_t, y_hw_t), (xh_t, y_hw_b), (xa, y_hw_b), (xa, y_bw_b)] + Lf_l
          + [(xa, round(yb - rs, 2))] + Lc_l + [(xa, yb), (xa, y1), (0.0, y1)])
    faces.append(_f("lid_left", "LID", _p(pl), parent="back", hinge=((0.0, y1), (xa, y1)),
                    angle=90.0, print=True, label_pos=(xa * 0.5, (y0 + y1) / 2.0)))
    faces.append(_f("lid_top", "LID", _rect(xa, y0, xb, ya), parent="lid_left",
                    hinge=((xa, y0), (xa, ya)), angle=0.0, small=True))
    # lid_right: right lid part + wing-R corner slivers + the crown pocket under the grip bar
    pR = ([(xb, y0), (Lm, y0), (Lm, y1), (xb, y1), (xb, yb)]
          + list(reversed(Rc_l)) + [(xb, y_lo_inR)]
          + list(reversed(Rf_l)) + [(x_floor, y_hw2_b), (x_floor, y_hw2_t)]
          + list(reversed(Rf_u)) + [(xb, y_up_inR)]
          + list(reversed(Rc_u)) + [(xb, ya)])
    faces.append(_f("lid_right", "LID", _p(pR), parent="back", hinge=((xb, y1), (Lm, y1)),
                    angle=90.0, print=True, label_pos=((xb + Lm) / 2.0, (y0 + y1) / 2.0)))
    faces.append(_f("lid_bot", "LID", _rect(xa, yb, xb, y1), parent="back",
                    hinge=((xa, y1), (xb, y1)), angle=90.0, small=True))
    # lid_mid: the strip between the two wing hinges (tunnel floor under the grip bar)
    faces.append(_f("lid_mid", "LID", _rect(xL, ya, xR, yb), parent="lid_top",
                    hinge=((xL, ya), (xR, ya)), angle=0.0, small=True))

    # ---------------------------------------------------------------- pop-up wings (hinged on lid_mid)
    faces.append(_f("wing_l", "WING", _p(wing_l_face), parent="lid_mid",
                    hinge=((xL, ya), (xL, yb)), angle=-90.0,
                    label_pos=(round(xL - 0.52 * hl, 2), round(cy - 0.40 * Lw, 2))))
    faces.append(_f("wing_r", "WING", _p(wing_r_cut), parent="lid_mid",
                    hinge=((xR, ya), (xR, yb)), angle=-90.0,
                    label_pos=(round(xR + 0.52 * hl, 2), round(cy - 0.40 * Lw, 2))))
    # grip bar: hinged on wing L's crown crease (u = hc), folds 90° across the hinge gap
    faces.append(_f("grip", "GRIP BAR", _rect(xa, y_bw_t, x_cre, y_bw_b),
                    parent="wing_l", hinge=((x_cre, y_bw_t), (x_cre, y_bw_b)),
                    angle=-90.0, label_pos=(round((xa + x_cre) / 2.0, 2), cy)))
    # hook tab: hinged on the grip bar's outer edge (u = hl), folds 90° down behind wing R
    faces.append(_f("hook", "HOOK", _rect(xh_t, y_hw_t, xa, y_hw_b),
                    parent="grip", hinge=((xa, y_hw_t), (xa, y_hw_b)),
                    angle=-90.0, small=True))

    # ---------------------------------------------------------------- front lip + lock tongue (lid front edge)
    ld = {k: round(v, 2) for k, v in lip_dims(Lm, Hm).items()}
    lip = _front_lip_poly(ld["x0"], ld["x1"], y0, ld["lf"], ld["tab_w"], ld["tab_h"], ld["rc"])
    faces.append(_f("front_lip", "FRONT LIP", lip, parent="lid_top",
                    hinge=((xa, y0), (xb, y0)), angle=90.0,
                    nudge=(0.0, -gap * 1.5, 0.0)))

    # ---------------------------------------------------------------- dust flaps on the side walls' top edges
    dd = _clamp(0.30 * Lm, 22.0, 70.0)
    dd = min(dd, Lm / 2.0 - gap - 2.0)
    c = min(dd * 0.28, 0.2 * Wm)
    tw_tab = max(3.0, min(22.0, 0.4 * Hm, 0.45 * Lm, 0.45 * Wm))   # corner glue tab reach (matches _corner_glue_tabs)
    dy = tw_tab + 2.0                                               # clear of the back / front corner glue tabs
    dy = min(dy, Wm / 2.0 - 6.0)
    pl2 = [(-Hm, dy), (-Hm - dd + c, dy), (-Hm - dd, dy + c), (-Hm - dd, Wm - dy - c), (-Hm - dd + c, Wm - dy), (-Hm, Wm - dy)]
    faces.append(_f("dust_l", "DUST FLAP", _p(pl2), parent="left", hinge=((-Hm, dy), (-Hm, Wm - dy)),
                    angle=90.0, nudge=(0.0, 0.0, -gap)))
    pr2 = [(Lm + Hm, dy), (Lm + Hm + dd - c, dy), (Lm + Hm + dd, dy + c), (Lm + Hm + dd, Wm - dy - c),
           (Lm + Hm + dd - c, Wm - dy), (Lm + Hm, Wm - dy)]
    faces.append(_f("dust_r", "DUST FLAP", _p(pr2), parent="right", hinge=((Lm + Hm, dy), (Lm + Hm, Wm - dy)),
                    angle=90.0, nudge=(0.0, 0.0, -gap)))

    # ---------------------------------------------------------------- handcrafted fold choreography
    for fc in faces:
        fid = fc["id"]
        if fid.startswith("tab_"):
            fc["fold_s"], fc["fold_e"] = (0.00, 0.12)
        elif fid in _WIN:
            fc["fold_s"], fc["fold_e"] = _WIN[fid]

    # ---------------------------------------------------------------- extra cut lines (wing cut-outs in the lid)
    cut_extra = [
        {"points": list(wing_l_cut), "kind": "cut", "part": "main"},
        {"points": list(wing_r_cut), "kind": "cut", "part": "main"},
    ]
    # crease along the rest of the front-lip hinge (the hinge face covers only xa..xb)
    extra_folds = []
    if ld["x0"] < xa - 1e-6:
        extra_folds.append({"points": [(ld["x0"], y0), (xa, y0)], "kind": "crease"})
    if ld["x1"] > xb + 1e-6:
        extra_folds.append({"points": [(xb, y0), (ld["x1"], y0)], "kind": "crease"})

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

    # the receiving lock slit on the front wall is added by dieline/lock_slits.py
    # (_slits_cake_popup_handle_box -> kind='lock_slit'), sharing lip_dims() with this builder.
    return {"faces": faces, "holes": [], "extra_folds": extra_folds, "cut_extra": cut_extra}


SPECS = {
    "cake-popup-handle-box": _mk(
        "Pop-Up Handle Cake Box", "1-piece pop-up handle", "food",
        "1-piece lid · interlocking twin-wing pop-up handle",
        "One-piece bakery cake box: four walls fold up from the base and lock with corner glue tabs, and the "
        "hinged lid carries two arched wings cut from the lid centre. The wings pop up together and interlock — "
        "one wing's grip bar folds across the gap and its hook tab locks behind the other wing — forming a carry "
        "handle with no separate handle piece. A front lip with a lock tongue closes the lid onto a receiving slit.",
        L3(240, 200, 120), "eflute",
        {"L": "Length", "W": "Width", "H": "Height"},
        [(240, 200, 120), (220, 220, 130), (280, 240, 140), (200, 170, 100)],
        [("Base & walls", "(L + t) × (W + t) base, walls H + t, 4 corner glue tabs"),
         ("Handle hinge gap", "g = clamp(0.12·L, 16, 36) mm"),
         ("Wing height", "hl = clamp(0.21·L, 28, 56) mm"),
         ("Grip bridge", "b = g + 1.2 mm, grip height hc = hl − b (min 8 mm)"),
         ("Wing length", "Lw = min(0.62·W, W − 16) mm"),
         ("Grip bar & hook", "bw = min(0.34·Lw, Lw − 2·rf − 2·rs − 2.4 − 1); hook hh = clamp(0.22·hl, 5, 12) mm"),
         ("Front lip", "lf = clamp(0.34·H, 26, 46) mm + lock tongue 0.42·L × clamp(0.075·L, 8, 14) mm"),
         ("Dust flaps ×2", "min(0.30·L, 70) mm deep on the side-wall top edges, clear of the corner glue tabs"),
         ("Fold order", "glue tabs → walls → dust flaps → lid → wings up → front lip → grip bar → hook lock")],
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
