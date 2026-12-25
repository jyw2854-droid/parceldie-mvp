"""ParcelDie popularity ordering — the single source of truth for catalog order, tiers,
home-page best-sellers and the template column order.

Source: docs/V2_QUALITY_AUDIT_2026-12-25.md §1.5-1.7 (Pacdora/Packly demand ranking).

  TOP24     (24)  best-selling commercial structures — shown first, 6 rows × 4 cards
  STANDARD  (55)  the rest of the practical library ("All Practical" = TOP24 + STANDARD = 79)
  SPECIALTY (23)  novelty / shape boxes — demoted behind their own tab and the bottom of All 101

ALL_ORDER = TOP24 + STANDARD + SPECIALTY (102) must equal set(geometry.STRUCTURES).
"""
from __future__ import annotations

TOP24 = [
    # 1 row 1 — Pacdora #1/#2/#6 best sellers
    "mailer-box",            # 1  FEFCO 0427 — Pacdora #2 (960,810)
    "tuck-end-carton",       # 2  Reverse Tuck End — Pacdora #1 (1,582,123)
    "rsc-shipping-box",      # 3  FEFCO 0201 — Pacdora #6 (277,815); world's most-made box
    "straight-tuck-end",     # 4  Straight Tuck End — Pacdora #1
    # 2 row 2
    "auto-lock-bottom",      # 5  Crash-lock bottom — Pacdora #1
    "snap-lock-bottom",      # 6  1-2-3 snap bottom — Pacdora #1 / Packly top
    "flip-top-box",          # 7  FEFCO 0426 pizza/bakery — Pacdora #7 (214,492)
    "gable-box",             # 8  Handle/specialty — Pacdora #3 (561,375)
    # 3 row 3
    "two-piece-box",         # 9  Lid & base — Pacdora #8 (203,438)
    "magnetic-book-box",     # 10 Rigid #1 "flip top magnetic gift box" — Pacdora #4 (328,849)
    "drawer-box",            # 11 Drawer/sleeve — Pacdora #5 (296,553)
    "sleeve-box",            # 12 Sleeve — Pacdora #5
    # 4 row 4
    "display-tray",          # 13 Display & counter — Pacdora #9 (164,752)
    "pdq-display",           # 14 PDQ header display — Pacdora #9
    "paper-bag",             # 15 Paper bag — Pacdora top category (28 styles)
    "burger-clamshell",      # 16 Food-service flip — Pacdora #7
    # 5 row 5
    "pillow-box",            # 17 Small gift standard
    "cake-carrier-tall",     # 18 "Cake box with handle" — Pacdora home feature
    "cookie-window-carton",  # 19 Bakery window box — Pacdora home feature
    "full-overlap-rsc",      # 20 FEFCO 0203 — Pacdora #6 (0201/0203)
    # 6 row 6
    "hsc-box",               # 21 FEFCO 0200 — shelf tray / cushioning standard
    "rigid-envelope",        # 22 Envelope — Pacdora top category / Packly mailer envelopes
    "euro-hang-box",         # 23 Hanging display box — Packly Hanging box
    "stand-up-pouch",        # 24 Pouch — Pacdora top mockup category
]

# 54 "Commercial Library" — everything practical that is not in Top 24 (registry order kept)
STANDARD = [
    "suitcase-box", "fries-scoop", "cup-sleeve", "noodle-takeout", "cake-slice-box",
    "bottle-carrier-4", "bottle-carrier-6", "vinyl-lp-mailer", "book-fold-mailer", "triangular-mailer",
    "shoulder-neck-box", "hang-card-blister", "five-panel-folder", "dispenser-box", "macaron-sleeve-tray",
    "cupcake-carrier-4", "donut-flat-box", "sandwich-wedge", "egg-carton-6", "wine-neck-carrier",
    "beer-can-wrap-4", "round-cylinder-tube", "coffee-bag-gusset", "angled-tuck-box", "steep-collar-jar-box",
    "header-bag-card", "tear-away-display-box", "trapezoid-cosmetic-box", "garment-flat-box", "corner-crush-mailer",
    "folder-pocket-a4", "bin-divider-tote", "phone-box-telescope", "watch-pillow-box", "eyeglasses-case-box",
    "double-lid-mailer", "cube-gift-box", "frame-window-box", "bento-lunch-box", "juice-tetra-gable",
    "dropper-serum-box", "lipstick-slim-carton", "soap-band-belly", "blister-pharma-carton", "gift-set-duo-tray",
    "shoe-box-hinged", "tie-belt-sleeve", "business-card-box", "envelope-clasp-mailer", "pallet-tray-collar",
    "shipping-divider-box", "tier-step-display", "hang-tab-sleeve", "long-carry-mailer",
    "cake-popup-handle-box",
]

# 23 "Specialty & Shapes" — demoted from every default view; own tab / bottom of All 101 only
SPECIALTY = [
    "hexagon-box", "octagon-box", "pentagon-box", "heart-box", "star-box",
    "pyramid-box", "cone-box", "bowtie-mailer", "petal-top-box", "treasure-chest-box",
    "lantern-gable-box", "hex-tube-tall", "oval-tube-box", "tote-box", "cd-sleeve",
    "magazine-file-holder", "counter-easel-stand", "popcorn-box", "sushi-boat-tray",
    "hotdog-tray", "pizza-slice-tray", "ice-cream-cone-holder", "octabin-bin",
]

ALL_ORDER = TOP24 + STANDARD + SPECIALTY

TIER_OF = {}
RANK_OF = {}
for _i, _slug in enumerate(ALL_ORDER, start=1):
    RANK_OF[_slug] = _i
    TIER_OF[_slug] = "top" if _i <= len(TOP24) else ("standard" if _i <= len(TOP24) + len(STANDARD) else "specialty")

BEST_SELLER_COUNT = len(TOP24)
PRACTICAL_COUNT = len(TOP24) + len(STANDARD)
SPECIALTY_COUNT = len(SPECIALTY)
ALL_COUNT = len(ALL_ORDER)

PRACTICAL = TOP24 + STANDARD
BEST8 = TOP24[:8]
BEST6 = TOP24[:6]

# Category tab order for the catalog (Specialty is a tier filter, not a category)
CATEGORY_TAB_ORDER = ["ecommerce", "food", "beauty", "apparel", "gift", "shipping", "display"]


def tier(slug: str) -> str:
    return TIER_OF.get(slug, "standard")


def rank(slug: str) -> int:
    return RANK_OF.get(slug, 999)


def ordered(slugs) -> list:
    """Sort any iterable of slugs into the popularity order."""
    return sorted(slugs, key=lambda s: RANK_OF.get(s, 999))


def validate(structure_keys):
    """Return a list of integrity problems (empty when all invariants hold)."""
    problems = []
    keys = set(structure_keys)
    if len(ALL_ORDER) != len(set(ALL_ORDER)):
        dupes = sorted({s for s in ALL_ORDER if ALL_ORDER.count(s) > 1})
        problems.append("duplicate slugs: %s" % dupes)
    if len(ALL_ORDER) != len(keys):
        problems.append("ALL_ORDER has %d entries, registry has %d" % (len(ALL_ORDER), len(keys)))
    missing = sorted(keys - set(ALL_ORDER))
    extra = sorted(set(ALL_ORDER) - keys)
    if missing:
        problems.append("missing from ALL_ORDER: %s" % missing)
    if extra:
        problems.append("not in registry: %s" % extra)
    return problems
