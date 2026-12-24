"""ParcelDie Wave 4 structural expansion: the long carry mailer (#101).

Inspired by a long horizontal kraft carry box: one long corrugated blank whose lid carries a
centred (resizable) stadium carry slot, two tapered side gusset wings folded inside the side
walls, a full-width rounded front tuck flap and a centred front tuck tab that folds over the
front wall. Its hinges carry staggered fold windows so the 3D Fold slider reads
side flaps -> walls -> lid -> tuck like a real hand-fold.

Every builder returns the same result dict the geometry engine expects:
    {"faces": [...], "holes": [...], "extra_folds": [...]}
"""
from __future__ import annotations

import math

from . import geometry as g
from . import structures_wave1 as w1
from . import structures_wave3 as w3

_f = w1._f
_rect = w1._rect
_r_outer = w3._r_outer
_mk = w1._mk
L3 = w1.L3

# sequential fold windows (start, end as fractions of the 0..1 fold slider)
_WING = (0.00, 0.30)     # side gusset wings
_WALL = (0.16, 0.55)     # base walls
_LIDW = (0.45, 0.82)     # lid
_TUCKW = (0.72, 1.00)    # front tuck flap + front centre tuck tab


def _build_long_carry_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = g._layer_gap(t)
    faces = []

    # --- flat layout (y down): tuck + lid + back wall sit above the base; front wall + tab below
    faces.append(_f("base", "BASE", _rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", _rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0, fold_s=_WALL[0], fold_e=_WALL[1]))
    faces.append(_f("front", "FRONT WALL", _rect(0, Wm, Lm, Wm + Hm), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0, fold_s=_WALL[0], fold_e=_WALL[1]))
    faces.append(_f("left", "SIDE WALL", _rect(-Hm, 0, 0, Wm), parent="base",
                    hinge=((0, 0), (0, Wm)), angle=90.0, small=True, fold_s=_WALL[0], fold_e=_WALL[1]))
    faces.append(_f("right", "SIDE WALL", _rect(Lm, 0, Lm + Hm, Wm), parent="base",
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0, small=True, fold_s=_WALL[0], fold_e=_WALL[1]))

    y_lid_bot = -Hm
    y_lid_top = -Hm - Wm
    faces.append(_f("lid", "LID / CARRY TOP", _rect(0, y_lid_top, Lm, y_lid_bot), parent="back",
                    hinge=((0, y_lid_bot), (Lm, y_lid_bot)), angle=90.0, print=True,
                    fold_s=_LIDW[0], fold_e=_LIDW[1]))

    # front tuck flap: full-width tongue on the lid front edge that slides inside the front wall
    tuck_d = max(10.0, min(W * 0.55, H * 0.80, 46.0))
    tuck_w = max(20.0, Lm - 2 * t - 6.0)
    tx0 = (Lm - tuck_w) / 2.0
    tx1 = tx0 + tuck_w
    tr = min(10.0, tuck_w * 0.12, tuck_d * 0.45)
    faces.append(_f("tuck", "TUCK FLAP", _r_outer(tx0, tx1, y_lid_top, y_lid_top - tuck_d, tr, n=6),
                    parent="lid", hinge=((tx0 + tr, y_lid_top), (tx1 - tr, y_lid_top)),
                    angle=90.0, nudge=(0.0, gap * 1.5, 0.0), fold_s=_TUCKW[0], fold_e=_TUCKW[1]))

    # side gusset wings on the lid left / right edges: tapered (taller at the back) so they fold
    # down inside the side walls before the lid closes
    wb = min(Hm * 0.90, Wm * 0.92)
    wf = wb * 0.70
    wing_l = _f("wing_l", "GUSSET WING",
                [(0.0, y_lid_bot), (-wb, y_lid_bot), (-wf, y_lid_top), (0.0, y_lid_top)],
                parent="lid", hinge=((0.0, y_lid_top), (0.0, y_lid_bot)), angle=90.0, small=True,
                nudge=(gap * 1.2, 0.0, 0.0), fold_s=_WING[0], fold_e=_WING[1])
    faces.append(wing_l)
    faces += g._mirror_faces([wing_l], Lm / 2.0, "wing_l", "wing_r")

    # front centre tuck tab: folds down over the outside of the front wall (the small tab visible
    # on the front face of the closed box)
    y_front_top = Wm + Hm
    tab_len = max(10.0, min(Hm * 0.34, 34.0))
    tab_w = max(16.0, min(0.20 * Lm, 52.0))
    bx0 = (Lm - tab_w) / 2.0
    bx1 = bx0 + tab_w
    br = min(8.0, tab_w * 0.30, tab_len * 0.42)
    faces.append(_f("front_tab", "FRONT TUCK TAB",
                    _r_outer(bx0, bx1, y_front_top, y_front_top + tab_len, br, n=4),
                    parent="front", hinge=((bx0 + br, y_front_top), (bx1 - br, y_front_top)),
                    angle=-180.0, small=True, nudge=(0.0, -gap, 0.0),
                    fold_s=_TUCKW[0], fold_e=_TUCKW[1]))

    return {"faces": faces, "holes": [], "extra_folds": []}


# =========================================================================== metadata

SPECS = {
    "long-carry-mailer": _mk(
        "Long Carry Mailer", "Carry mailer", "ecommerce",
        "Long kraft carry box · reinforced carry slot + side gusset wings + front tuck tab",
        "Long horizontal corrugated kraft carry box: the hinged lid carries a centred, resizable "
        "carry slot and two tapered side gusset wings that fold neatly inside the side walls, while a "
        "full-width front tuck flap and a centred front tuck tab lock the long front wall closed.",
        L3(300, 110, 80), "bflute",
        {"L": "Length", "W": "Width (depth)", "H": "Height"},
        [(300, 110, 80), (350, 120, 90), (260, 90, 70), (420, 140, 100)],
        [("Base", "(L + t) × (W + t)"),
         ("Back / front wall", "(L + t) × (H + t)"),
         ("Side walls", "(W + t) × (H + t)"),
         ("Lid", "(L + t) × (W + t) — centred stadium carry slot, adjustable W / H / X / Y"),
         ("Side gusset wings ×2", "tapered 0.90·(H + t) at the back → 0.70 of that at the front, fold inside the side walls"),
         ("Front tuck flap", "min(0.55·W, 0.80·H, 46) deep, rounded corners, slides inside the front wall"),
         ("Front centre tuck tab", "min(0.34·H, 34) deep × min(0.20·L, 52) wide, folds over the front wall"),
         ("Fold order", "side gusset wings → walls → lid → tuck flap / tab")],
        "Long product mailers (apparel, poster tubes, hooks, flat-pack parts), baguette & pastry carry boxes, retail carry packs, event kits.",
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
