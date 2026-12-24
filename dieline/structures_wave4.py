"""ParcelDie Wave 4 structural expansion: the long carry mailer (#101).

Matched to the user's reference video (2026-12-24): a long horizontal kraft carry box whose

  * lid carries ONE centred euro "dog-bone" finger/handle slot (wide bar + round centre boss),
  * lid's free edge carries a rounded centre tuck tab with a half-round lock notch cut into the
    centre of its fold line — the tab folds down OVER the outside of the front wall,
  * front wall carries the matching centred rectangular lock hole directly BELOW the lid slot
    (top-and-bottom / 위아래 pair in the closed box view),
  * back wall carries two small lock slits near its top edge, right of centre,
  * two tapered side gusset wings on the lid fold inside the side walls.

Its hinges carry staggered fold windows so the 3D Fold slider reads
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
_mk = w1._mk
L3 = w1.L3

# sequential fold windows (start, end as fractions of the 0..1 fold slider)
_WING = (0.00, 0.30)     # side gusset wings
_WALL = (0.16, 0.55)     # base walls
_LIDW = (0.45, 0.82)     # lid
_TUCKW = (0.72, 1.00)    # front centre tuck tab


def _build_long_carry_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = g._layer_gap(t)
    faces = []

    # --- flat layout (y down): tuck tab + lid + back wall sit above the base; front wall below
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

    # centre tuck tab on the lid's free edge (video: rounded tab with a half-round lock notch cut
    # into the centre of its fold line). It folds down OVER the outside of the front wall
    # (nudged forward so it never z-fights with the front wall).
    tuck_w = max(18.0, min(0.16 * Lm, 0.42 * Lm))
    tuck_d = max(10.0, min(Wm * 0.25, 42.0))
    tx0 = (Lm - tuck_w) / 2.0
    tx1 = tx0 + tuck_w
    tr = min(8.0, tuck_w * 0.22, tuck_d * 0.40)
    nr = max(2.0, min(0.014 * Lm, tuck_w * 0.12, tuck_d * 0.28))
    ncx = Lm / 2.0
    nt = 8
    y_top_out = y_lid_top - tuck_d
    tp = [(tx0, y_lid_top), (tx0, y_top_out + tr)]
    for k in range(1, 7):              # top-left rounded corner
        a = math.pi - (math.pi / 2.0) * k / 6.0
        tp.append((tx0 + tr + tr * math.cos(a), (y_top_out + tr) + tr * math.sin(a)))
    for k in range(0, 7):              # top-right rounded corner
        a = 1.5 * math.pi + (math.pi / 2.0) * k / 6.0
        tp.append((tx1 - tr + tr * math.cos(a), (y_top_out + tr) + tr * math.sin(a)))
    tp.append((tx1, y_lid_top))
    tp.append((ncx + nr, y_lid_top))
    for k in range(1, nt):             # half-round lock notch cut up into the tab
        a = 2.0 * math.pi - math.pi * k / nt
        tp.append((ncx + nr * math.cos(a), y_lid_top + nr * math.sin(a)))
    tp.append((ncx - nr, y_lid_top))
    faces.append(_f("tuck", "TUCK TAB", tp, parent="lid",
                    hinge=((tx0 + tr, y_lid_top), (tx1 - tr, y_lid_top)),
                    angle=90.0, nudge=(0.0, -gap, 0.0), fold_s=_TUCKW[0], fold_e=_TUCKW[1]))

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

    # ---- structural cutouts seen in the reference video
    holes = []
    # 1) front wall centre lock hole — directly below the lid handle slot when closed
    fh_w = max(14.0, min(0.11 * Lm, Lm - 20.0))
    fh_h = max(6.0, min(0.19 * Hm, Hm - 16.0))
    fc_y = Wm + 0.54 * Hm            # 46% down from the front wall's top (free) edge
    holes.append({"points": g.rounded_rect(Lm / 2.0 - fh_w / 2.0, fc_y - fh_h / 2.0,
                                           Lm / 2.0 + fh_w / 2.0, fc_y + fh_h / 2.0,
                                           min(2.4, fh_h * 0.2), n=4),
                  "face": "front", "kind": "lock"})
    # 2) two small lock slits on the back wall near its top edge, right of centre
    sl = max(4.0, 0.032 * Lm)
    sh = max(1.2, 0.006 * Lm)
    for u in (0.56, 0.70):
        holes.append({"points": g.stadium_loop(u * Lm, -Hm + 0.14 * Hm, sl, sh, n=4),
                      "face": "back", "kind": "slot"})

    return {"faces": faces, "holes": holes, "extra_folds": []}


# =========================================================================== metadata

SPECS = {
    "long-carry-mailer": _mk(
        "Long Carry Mailer", "Carry mailer", "ecommerce",
        "Long kraft carry box · dog-bone carry slot + front lock hole + side gusset wings + tuck tab",
        "Long horizontal corrugated kraft carry box matched to the reference video: the hinged lid "
        "carries one centred euro dog-bone carry slot (wide bar + round centre boss) and a rounded "
        "centre tuck tab that folds down over the front wall, while two tapered side gusset wings "
        "fold inside the side walls. The front wall carries the centred rectangular lock hole "
        "directly below the lid slot and the back wall carries two small lock slits.",
        L3(300, 110, 80), "bflute",
        {"L": "Length", "W": "Width (depth)", "H": "Height"},
        [(300, 110, 80), (380, 120, 90), (260, 90, 70), (420, 140, 100)],
        [("Base", "(L + t) × (W + t)"),
         ("Back / front wall", "(L + t) × (H + t)"),
         ("Side walls", "(W + t) × (H + t)"),
         ("Lid", "(L + t) × (W + t) — centred euro dog-bone carry slot, adjustable W / H / X / Y"),
         ("Front lock hole", "0.11·L × 0.19·H, centred 46% down from the front wall's top edge"),
         ("Back lock slits ×2", "0.032·L × 0.006·L, 14% down from the back wall's top edge"),
         ("Side gusset wings ×2", "tapered 0.90·(H + t) at the back → 0.70 of that at the front, fold inside the side walls"),
         ("Centre tuck tab", "0.16·L wide × 0.30·W deep, rounded, half-round lock notch at the fold line, folds over the front wall"),
         ("Fold order", "side gusset wings → walls → lid → tuck tab")],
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
