"""ParcelDie Wave 4 structural expansion: the long carry mailer (#101).

Rebuilt 2026-12-24 to match the user's exact 5-panel double-lid carry box CAD drawing
("PET COOL MAT 전개도 도면", reference 720 × 250 × 250 mm). The blank is FIVE panels stacked
vertically (y down):

  [ top tuck tab 120 × 39.5 — corner R≈12, 59 mm fold slit, 16 × 10.5 mm thumb notch ]
  Panel 1  OUTER LID   L × W   centred euro dog-bone cutout (121 × 22, centre boss Ø42)
  Panel 2  BACK WALL   L × H   + dust flaps left / right (57 × 246, 2 mm clearance)
  Panel 3  BASE        L × W   + full side closure flaps left / right (250 × 250) with a
                                  9 × 67 mm centre finger tab
  Panel 4  FRONT WALL  L × H   + dust flaps left / right (57 × 246)
  Panel 5  INNER LID   L × W   free edge tapered (720 → 713); 2 small vertical pill pin slots
                                  (13 × 22.5, 111 mm centres) on its centre line — the two locking
                                  feet of the snap-in plastic carry handle snap in here

A "hidden lock tab" (62 × 86, bottom R≈8, 42 mm on the front wall / 44 mm on the inner lid, with
a 121 mm fold slit along the front-wall / inner-lid fold) straddles the fold between Panel 4 and
Panel 5.

Fold order (staggered fold windows): side closure + dust flaps -> back & front walls -> inner lid
first -> outer lid second (its euro cutout lands directly over the inner-lid pin slots) -> top
tuck tab folds down over the front wall.

Every builder returns the same result dict the geometry engine expects:
    {"faces": [...], "holes": [...], "extra_folds": [...], "cut_extra": [...]}
"""
from __future__ import annotations

import math

from . import geometry as g
from . import structures_wave1 as w1

_f = w1._f
_rect = w1._rect
_mk = w1._mk
L3 = w1.L3

# sequential fold windows (start, end as fractions of the 0..1 fold slider)
_FLAP = (0.00, 0.24)     # side closure flaps + 4 dust flaps
_WALL = (0.12, 0.44)     # back & front walls
_INNER = (0.36, 0.70)    # inner lid (Panel 5) + lock-tab lower half
_OUTER = (0.76, 0.92)    # outer lid (Panel 1) — still upright at 75% so the inner lid + pin slots show
_TUCK = (0.88, 1.00)     # top tuck tab


def _arc(cx, cy, r, a0, a1, n=6):
    return [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n))
            for k in range(n + 1)]


def _build_long_carry_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = g._layer_gap(t)
    cx = Lm / 2.0
    faces = []

    # ---- feature sizes scaled proportionally from the 720 × 250 × 250 CAD reference
    tab_w = max(20.0, 0.1667 * Lm)              # 120
    tab_h = max(8.0, 0.158 * Wm)                # 39.5
    tab_r = max(1.5, min(tab_h * 0.45, 0.100 * tab_w))   # 12
    tab_slit = 0.0817 * Lm                      # 59
    notch_w = max(5.0, 0.0221 * Lm)             # 16
    notch_d = max(3.0, 0.0145 * Lm)             # 10.5
    dust_w = max(10.0, 0.225 * Hm)              # 57
    dust_clr = max(1.2, 0.008 * Hm)             # 2 mm top / bottom clearance
    finger_d = max(2.0, 0.0356 * Hm)            # 9
    finger_h = max(12.0, 0.265 * Hm)            # 67
    finger_c = min(finger_h * 0.20, finger_d * 1.6)
    lock_w = max(14.0, 0.0858 * Lm)             # 62
    lock_above = max(8.0, 0.166 * Hm)           # 42 (front-wall side)
    lock_below = max(8.0, 0.174 * Hm)           # 44 (inner-lid side)
    lock_r = max(1.5, min(0.129 * lock_w, lock_below * 0.45, lock_w * 0.45))   # 8
    lock_slit = max(lock_w + 4.0, 0.1674 * Lm)  # 121
    taper = 0.00485 * Lm                        # 3.5 each side (720 -> 713)

    # ---- panel strips (y down): [tab] P1 | P2 | P3 | P4 | P5
    y_p2_top = -Hm                # fold P2 back wall / P1 outer lid
    y_p1_top = -Hm - Wm           # P1 outer lid free edge (fold to the top tuck tab)
    y_p5_top = Wm + Hm            # fold P4 front wall / P5 inner lid
    y_p5_bot = Wm + Hm + Wm       # P5 inner lid free edge (tapered)

    # Panel 3 — base (root)
    faces.append(_f("base", "BASE", _rect(0.0, 0.0, Lm, Wm)))

    # Panel 2 — back wall
    faces.append(_f("back", "BACK WALL", _rect(0.0, y_p2_top, Lm, 0.0), parent="base",
                    hinge=((0.0, 0.0), (Lm, 0.0)), angle=90.0,
                    fold_s=_WALL[0], fold_e=_WALL[1]))

    # Panel 4 — front wall with the hidden-lock-tab notch open at its top (fold) edge
    lx0 = cx - lock_w / 2.0
    lx1 = cx + lock_w / 2.0
    ltab_top = y_p5_top - lock_above
    front_poly = [(0.0, Wm), (Lm, Wm), (Lm, y_p5_top), (lx1, y_p5_top), (lx1, ltab_top),
                  (lx0, ltab_top), (lx0, y_p5_top), (0.0, y_p5_top)]
    faces.append(_f("front", "FRONT WALL", front_poly, parent="base",
                    hinge=((0.0, Wm), (Lm, Wm)), angle=90.0,
                    fold_s=_WALL[0], fold_e=_WALL[1]))

    # side closure flaps (base left / right edges) = the box side walls + centre finger tab
    yc_side = Wm / 2.0
    side_l_pts = [(0.0, 0.0), (0.0, Wm), (-Hm, Wm), (-Hm, yc_side + finger_h / 2.0),
                  (-Hm - finger_d, yc_side + finger_h / 2.0 - finger_c),
                  (-Hm - finger_d, yc_side - finger_h / 2.0 + finger_c),
                  (-Hm, yc_side - finger_h / 2.0), (-Hm, 0.0)]
    side_l = _f("left", "SIDE CLOSURE", side_l_pts, parent="base",
                hinge=((0.0, 0.0), (0.0, Wm)), angle=90.0,
                fold_s=_FLAP[0], fold_e=_FLAP[1])
    faces.append(side_l)
    faces += g._mirror_faces([side_l], Lm / 2.0, "left", "right")

    # Panel 1 — outer lid, thumb notch carved into its top (fold) edge
    nw2 = notch_w / 2.0
    n_str = max(0.5, notch_d - nw2)
    lid_poly = [(0.0, y_p1_top), (cx - nw2, y_p1_top), (cx - nw2, y_p1_top + n_str)]
    lid_poly += _arc(cx, y_p1_top + n_str, nw2, math.pi, 0.0, n=12)[1:]
    lid_poly += [(cx + nw2, y_p1_top), (Lm, y_p1_top), (Lm, y_p2_top), (0.0, y_p2_top)]
    faces.append(_f("lid", "OUTER LID", lid_poly, parent="back",
                    hinge=((0.0, y_p2_top), (Lm, y_p2_top)), angle=90.0,
                    fold_s=_OUTER[0], fold_e=_OUTER[1], nudge=(0.0, 0.0, t), print=True,
                    label_pos=(Lm * 0.15, y_p1_top + Wm * 0.15)))

    # top tuck tab above Panel 1 (rounded top corners, corners R≈12)
    tx0, tx1 = cx - tab_w / 2.0, cx + tab_w / 2.0
    ty = y_p1_top - tab_h
    tp = [(tx0, y_p1_top), (tx0, ty + tab_r)]
    tp += _arc(tx0 + tab_r, ty + tab_r, tab_r, math.pi, 1.5 * math.pi)[1:]
    tp.append((tx1 - tab_r, ty))
    tp += _arc(tx1 - tab_r, ty + tab_r, tab_r, 1.5 * math.pi, 2.0 * math.pi)[1:]
    tp.append((tx1, y_p1_top))
    faces.append(_f("tuck", "TOP TUCK TAB", tp, parent="lid",
                    hinge=((tx0, y_p1_top), (tx1, y_p1_top)), angle=90.0,
                    nudge=(0.0, -t, 0.0), fold_s=_TUCK[0], fold_e=_TUCK[1]))

    # Panel 5 — inner lid: lock-tab notch at its top edge + tapered free edge
    cy_l = y_p5_top + lock_below - lock_r
    pts5 = [(0.0, y_p5_top), (lx0, y_p5_top), (lx0, cy_l)]
    pts5 += _arc(lx0 + lock_r, cy_l, lock_r, math.pi, 0.5 * math.pi)[1:]
    pts5.append((lx1 - lock_r, y_p5_top + lock_below))
    pts5 += _arc(lx1 - lock_r, cy_l, lock_r, 0.5 * math.pi, 0.0)[1:]
    pts5 += [(lx1, y_p5_top), (Lm, y_p5_top), (Lm - taper, y_p5_bot), (taper, y_p5_bot)]
    faces.append(_f("inner_lid", "INNER LID", pts5, parent="front",
                    hinge=((0.0, y_p5_top), (Lm, y_p5_top)), angle=90.0,
                    fold_s=_INNER[0], fold_e=_INNER[1],
                    label_pos=(Lm * 0.15, y_p5_top + Wm * 0.15)))

    # hidden lock tab: 42 mm on the front wall (hinged at its top crease) + 44 mm on the inner lid
    faces.append(_f("lock_t", "LOCK TAB", _rect(lx0, ltab_top, lx1, y_p5_top), parent="front",
                    hinge=((lx0, ltab_top), (lx1, ltab_top)), angle=0.0, small=True))
    lb = [(lx0, y_p5_top), (lx1, y_p5_top), (lx1, cy_l)]
    lb += _arc(lx1 - lock_r, cy_l, lock_r, 0.0, 0.5 * math.pi)[1:]
    lb.append((lx0 + lock_r, y_p5_top + lock_below))
    lb += _arc(lx0 + lock_r, cy_l, lock_r, 0.5 * math.pi, math.pi)[1:]
    faces.append(_f("lock_b", "LOCK TAB", lb, parent="lock_t",
                    hinge=((lx0, y_p5_top), (lx1, y_p5_top)), angle=90.0,
                    fold_s=_INNER[0], fold_e=_INNER[1], small=True))

    # 4 dust flaps (57 × 246, 2 mm clear of the panel folds top & bottom) — fold inside the side walls
    db_l = _f("dust_bl", "DUST FLAP", _rect(-dust_w, y_p2_top + dust_clr, 0.0, -dust_clr),
              parent="back", hinge=((0.0, y_p2_top + dust_clr), (0.0, -dust_clr)), angle=90.0,
              nudge=(t, 0.0, 0.0), fold_s=_FLAP[0], fold_e=_FLAP[1])
    faces.append(db_l)
    faces += g._mirror_faces([db_l], Lm / 2.0, "dust_bl", "dust_br")
    df_l = _f("dust_fl", "DUST FLAP", _rect(-dust_w, Wm + dust_clr, 0.0, y_p5_top - dust_clr),
              parent="front", hinge=((0.0, Wm + dust_clr), (0.0, y_p5_top - dust_clr)), angle=90.0,
              nudge=(t, 0.0, 0.0), fold_s=_FLAP[0], fold_e=_FLAP[1])
    faces.append(df_l)
    faces += g._mirror_faces([df_l], Lm / 2.0, "dust_fl", "dust_fr")

    # ---- explicit open CUT lines (the union of faces hides internal cut boundaries):
    #   * top tuck tab fold slits either side of the thumb notch (59 mm total)
    #   * the hidden lock tab outline + its 121 mm fold slits along the front-wall / inner-lid fold
    cut_extra = []
    s_half = tab_slit / 2.0
    cut_extra.append({"points": [[cx - s_half, y_p1_top], [cx - nw2, y_p1_top]], "kind": "slit"})
    cut_extra.append({"points": [[cx + nw2, y_p1_top], [cx + s_half, y_p1_top]], "kind": "slit"})
    ls_half = lock_slit / 2.0
    ltab_path = [(cx - ls_half, y_p5_top), (lx0, y_p5_top), (lx0, cy_l)]
    ltab_path += _arc(lx0 + lock_r, cy_l, lock_r, math.pi, 0.5 * math.pi)[1:]
    ltab_path.append((lx1 - lock_r, y_p5_top + lock_below))
    ltab_path += _arc(lx1 - lock_r, cy_l, lock_r, 0.5 * math.pi, 0.0)[1:]
    ltab_path += [(lx1, y_p5_top), (cx + ls_half, y_p5_top)]
    cut_extra.append({"points": ltab_path, "kind": "lock_tab"})

    return {"faces": faces, "holes": [], "extra_folds": [], "cut_extra": cut_extra}


# =========================================================================== metadata

SPECS = {
    "long-carry-mailer": _mk(
        "Long Carry Mailer", "Carry mailer", "ecommerce",
        "5-panel double-lid carry box · euro handle slot · twin pin slots · side closure flaps",
        "5-panel double-lid kraft carry box per the user's CAD: outer lid with a centred euro dog-bone "
        "cutout and top tuck tab, back/front walls with 4 dust flaps, base with 2 side closure finger "
        "flaps, inner lid with 2 pin slots for the snap-in plastic handle, hidden lock tab on the fold.",
        L3(720, 250, 250), "bflute",
        {"L": "Length", "W": "Width (depth)", "H": "Height"},
        [(720, 250, 250), (600, 220, 200), (500, 180, 160), (420, 150, 120)],
        [("Panels ×5", "outer lid L × W · back wall L × H · base L × W · front wall L × H · inner lid L × W (free edge tapered)"),
         ("Top tuck tab", "0.167·L × 0.158·W, corner R≈12 mm, 59 mm fold slit + 16 × 10.5 mm thumb notch"),
         ("Euro dog-bone cutout", "0.167·L wide, centre boss Ø 0.166·W, bar height 0.087·W — centred on the outer lid"),
         ("Handle pin slots ×2", "0.051·W × 0.089·W vertical pills on the inner-lid centre line, 0.154·L centres"),
         ("Dust flaps ×4", "0.225·H wide × (H + t − 4 mm) tall, 2 mm clearance top & bottom (back + front walls)"),
         ("Side closure flaps ×2", "(H + t) × (W + t) on the base left / right edges + 9 × 67 mm finger tab"),
         ("Hidden lock tab", "0.086·L × 0.34·H straddling the front-wall / inner-lid fold, bottom R≈8, 121 mm fold slit"),
         ("Fold order", "side closure + dust flaps → walls → inner lid → outer lid → top tuck tab")],
        "Long product mailers (PET mats, apparel, poster tubes, hooks, flat-pack parts), baguette & pastry carry boxes, retail carry packs, event kits.",
    ),
}

BUILDERS = {
    "long-carry-mailer": _build_long_carry_mailer,
}

# Structures whose height runs along the flat sheet's y axis (not used here: this box folds z-up)
TUBE = set()
FLAT = set()


def register():
    """Merge the Wave 4 structures into the geometry engine (idempotent)."""
    g.STRUCTURES.update(SPECS)
    g.STRUCTURE_ORDER[:] = list(g.STRUCTURES.keys())
    g._BUILDERS.update(BUILDERS)
    if hasattr(g, "_TUBE_STRUCTURES"):
        g._TUBE_STRUCTURES |= set(TUBE)


register()
