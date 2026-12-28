"""ParcelDie parametric dieline geometry engine.

All dimensions are millimetres. 2D sheet coordinates use y pointing DOWN (SVG natural).
The 3D model handed to the browser uses y pointing UP (y_up = -y_down) with z up.

Every structure is built from a tree of flat panel "faces": each face is a polygon in the
flat sheet plus an optional hinge (crease segment shared with its parent) and a final fold
angle (degrees, positive = lifts toward the local +z of the parent's frame). The cut
outline is not typed by hand: it is the exact boundary of the union of all face polygons,
so the cut layer and the panels can never drift apart.

Structures (12):
  mailer-box        FEFCO 0427  roll-end front tuck mailer
  rsc-shipping-box  FEFCO 0201  regular slotted carton
  tuck-end-carton   ECMA A20.20.03.01 reverse tuck end
  straight-tuck-end ECMA A20.20.03.03 straight tuck end
  sleeve-box        open-ended slipcase / sleeve
  two-piece-box     FEFCO 0300  two-piece full telescope box (lid & base tray)
  auto-lock-bottom  ECMA A60.20.00.03  crash-lock / auto-lock bottom carton
  snap-lock-bottom  ECMA A55.20.01.03  1-2-3 snap-lock bottom carton
  pillow-box        ECMA F70.01.00.00  curved pillow box with covered end flap
  gable-box         FEFCO 0217  gable / handle carry box with 1-2-3 bottom
  display-tray      open-top counter display tray (sloped sides)
  hexagon-box       hexagonal gift box, lid & base
"""
from __future__ import annotations

import hashlib
import json
import math
from datetime import datetime, timezone
from typing import Optional

from . import inserts as _inserts
from . import fold_choreo as _fold_choreo
from . import production_spec as _spec

# --------------------------------------------------------------------------- constants

BOARDS = [
    {"key": "fc300", "label": "Folding carton 300 gsm", "short": "300 gsm board", "t": 0.4, "family": "folding", "gsm": 300},
    {"key": "fc350", "label": "Folding carton 350 gsm", "short": "350 gsm board", "t": 0.5, "family": "folding", "gsm": 350},
    {"key": "fc400", "label": "Folding carton 400 gsm", "short": "400 gsm board", "t": 0.55, "family": "folding", "gsm": 400},
    {"key": "eflute", "label": "E-Flute corrugated", "short": "E-Flute", "t": 1.5, "family": "corrugated", "gsm": 390},
    {"key": "bflute", "label": "B-Flute corrugated", "short": "B-Flute", "t": 3.0, "family": "corrugated", "gsm": 480},
    {"key": "cflute", "label": "C-Flute corrugated", "short": "C-Flute", "t": 4.0, "family": "corrugated", "gsm": 560},
    {"key": "bcflute", "label": "BC-Flute double wall", "short": "BC-Flute", "t": 6.0, "family": "corrugated", "gsm": 820},
]
BOARD_BY_KEY = {b["key"]: b for b in BOARDS}

CATEGORIES = [
    {"id": "all", "label": "All"},
    {"id": "ecommerce", "label": "E-Commerce Mailers"},
    {"id": "food", "label": "Food & Bakery"},
    {"id": "beauty", "label": "Cosmetics & Wellness"},
    {"id": "apparel", "label": "Apparel & Retail"},
    {"id": "gift", "label": "Gifting & Events"},
    {"id": "shipping", "label": "Shipping & Heavy-Duty"},
    {"id": "display", "label": "Display & Counter"},
]

UNITS = {"mm": 1.0, "cm": 10.0, "in": 25.4}

STRUCTURES = {
    "mailer-box": {
        "name": "Mailer Box",
        "code": "FEFCO 0427",
        "category": "ecommerce",
        "sub": "Roll-end front tuck · unboxing favourite",
        "blurb": "One-piece, glue-free e-commerce mailer with double rolled side walls, hinged lid and a front tuck flap with lock ears.",
        "default": {"L": 200, "W": 150, "H": 50},
        "board": "eflute",
        "labels": {"L": "Length (left–right)", "W": "Width (front–back)", "H": "Height (wall)"},
        "presets": [(200, 150, 50), (250, 200, 80), (300, 220, 80), (150, 120, 40)],
        "formulas": [
            ("Side double-roll wall (per side)", "s_side = 2t + g, g = 2.5t"),
            ("Outer length", "outer_L = L + 2·s_side"),
            ("Outer width / height", "outer_W = W + 2t · outer_H = H + 2t"),
            ("Base panel", "(L + 2(t + g)) × W"),
            ("Back wall / front wall", "(L + 2(t + g)) × (H + t)"),
            ("Lid", "(L + 2(t + g)) × (W − t) — lands on the front wall, tuck slides inside"),
            ("Front tuck flap", "max(20, L − 2t − 3) × clamp(H − 2t − 2, 8.0, max(8, H))"),
            ("Outer wall ×2", "(H + t) × W"),
            ("Roll ×2", "g = 2.5t × W"),
            ("Inner wall ×2", "(H + t) × W, lock tabs tab_l = clamp(0.4(H − t), 1, 5)"),
            ("Lid ear ×2", "H × (W − t − 3t), folds outside the rolled side wall"),
            ("Corner ear ×4", "(H − 2t) × H"),
        ],
        "uses": "D2C brands, subscription kits, candles, apparel, corporate gifting.",
    },
    "rsc-shipping-box": {
        "name": "RSC Shipping Box",
        "code": "FEFCO 0201",
        "category": "shipping",
        "sub": "Regular slotted carton · the world's shipping box",
        "blurb": "Standard slotted carton: four panels, glue tab and four top / bottom flaps from one corrugated blank.",
        "default": {"L": 300, "W": 200, "H": 150},
        "board": "bflute",
        "labels": {"L": "Length", "W": "Width", "H": "Height"},
        "presets": [(300, 200, 150), (400, 300, 250), (250, 180, 120), (600, 400, 400)],
        "formulas": [
            ("Panels ×4", "(L + t), (W + t), (L + t), (W + t)"),
            ("Body height", "H (score panel)"),
            ("Slot gap", "max(3.0, 1.0t)"),
            ("Flap depth (major = minor)", "(W + t) / 2 — hinge lines one outer width apart, flaps meet"),
            ("Glue tab", "clamp(8t, 30.0, 50.0)"),
            ("Blank height", "2 × flap_depth + H"),
            ("Blank width", "glue_tab + 2 × ((L + t) + (W + t))"),
            ("Outer", "cavity + 2t on every axis"),
        ],
        "uses": "Outbound shipping, subscription boxes, warehouse cartons, Amazon FBA sends.",
    },
    "tuck-end-carton": {
        "name": "Reverse Tuck End Carton",
        "code": "ECMA A20.20.03.01",
        "category": "beauty",
        "sub": "Top tuck on the front, bottom tuck on the back",
        "blurb": "The everyday retail carton: four pinstripe panels, tapered glue flap, dust flaps and tuck closures on opposite panels so blanks nest head-to-tail.",
        "default": {"L": 60, "W": 40, "H": 120},
        "board": "fc350",
        "labels": {"L": "Length (front face)", "W": "Width (side face)", "H": "Height"},
        "presets": [(60, 40, 120), (90, 60, 150), (100, 45, 160), (120, 70, 180)],
        "formulas": [
            ("Panels ×4", "(L + t), (W + t), (L + t), (W + t)"),
            ("Glue flap", "clamp(0.18·(W + t), 10, 16) with 4 mm taper"),
            ("Closure panel", "(L + t) × W"),
            ("Tuck flap", "max(12, (L + t) − 2t − 1.5) × clamp(0.25·H, 8, 15)"),
            ("Dust flap ×4", "(W + t) × min(0.6·W, 0.48·(L + t)) with tapered tip"),
        ],
        "uses": "Cosmetics, supplements, serums, tea, pharmaceuticals, small electronics.",
    },
    "straight-tuck-end": {
        "name": "Straight Tuck End Carton",
        "code": "ECMA A20.20.03.03",
        "category": "beauty",
        "sub": "Both tucks from the front · clean uninterrupted display face",
        "blurb": "Same glued tube as a reverse tuck but both closure panels hinge on the front panel, leaving the back face clean at top and bottom for retail.",
        "default": {"L": 70, "W": 50, "H": 130},
        "board": "fc350",
        "labels": {"L": "Length (front face)", "W": "Width (side face)", "H": "Height"},
        "presets": [(70, 50, 130), (90, 60, 150), (110, 50, 170), (80, 80, 80)],
        "formulas": [
            ("Panels ×4", "(L + t), (W + t), (L + t), (W + t)"),
            ("Glue tab", "clamp(0.18W, 10.0, 15.0) — included in blank width"),
            ("Closures ×2 (both on front)", "(L + t) × W"),
            ("Tuck flap ×2", "(L − 2·max(1, 1.5t)) × clamp(0.35H, 12.0, 25.0)"),
            ("Dust flap ×4", "(W + t) × min((W − slot_gap)/2 − t, (L − slot_gap)/2), slot_gap = max(2, 2t)"),
            ("Blank width", "glue_tab + 2 × ((L + t) + (W + t))"),
            ("Outer", "cavity + 2t on every axis"),
        ],
        "uses": "Premium retail cartons, skincare, boutique candles, gift set boxes.",
    },
    "sleeve-box": {
        "name": "Sleeve / Slipcase Box",
        "code": "FEFCO 0503",
        "category": "apparel",
        "sub": "Open-ended wrap with glue seam",
        "blurb": "Four-panel open-ended sleeve that slides over a tray or product. One glue seam, no flaps.",
        "default": {"L": 160, "W": 100, "H": 40},
        "board": "fc350",
        "labels": {"L": "Length (tube length)", "W": "Inner width", "H": "Inner height"},
        "presets": [(160, 100, 40), (220, 140, 60), (120, 80, 30), (300, 200, 80)],
        "formulas": [
            ("Panels ×4 (around the cross-section)", "(W + t), (H + t), (W + t), (H + t)"),
            ("Panel length", "L + t"),
            ("Glue flap", "clamp(0.12·(L + t), 10, 16)"),
        ],
        "uses": "Soap sleeves, pastry and bakery sleeves, tech accessories, sliding tray covers.",
    },
    "two-piece-box": {
        "name": "Two-Piece Lid & Base Box",
        "code": "FEFCO 0300",
        "category": "gift",
        "sub": "Full telescope lid over base · gift, candle, apparel",
        "blurb": "FEFCO 0300 two-piece telescope box: a glued-corner base tray and a matching lid with a calculated clearance, exported as two dielines on one sheet. The default lid is the full telescope (skirt covers the base down to its bottom edge); half and three-quarter skirt depths are available as options.",
        "default": {"L": 180, "W": 120, "H": 60},
        "board": "fc350",
        "labels": {"L": "Inner length (base)", "W": "Inner width (base)", "H": "Inner height (base)"},
        "presets": [(180, 120, 60), (220, 160, 80), (120, 90, 40), (300, 220, 100)],
        "formulas": [
            ("Base tray", "(L + t) × (W + t), wall height H + t"),
            ("Lid clearance", "lid inner = base outer + 0.8 mm"),
            ("Lid inner", "(L + 2t + 0.8) × (W + 2t + 0.8)"),
            ("Lid skirt depth — full (default)", "H + 0.8 (lid_mode=full, FEFCO 0300 full telescope: skirt edge lands level with the base bottom)"),
            ("Lid skirt depth — half / three-quarter", "clamp(0.5·H, 8, 60) / clamp(0.75·H, 8, 60) (lid_mode=half / three_quarter — partial skirt, not a full telescope)"),
            ("Corner glue tabs", "clamp(0.4·wall height, 8, 22) wide on all 4 wall ends"),
        ],
        "uses": "Candles, gift sets, apparel, cosmetics sets, bakery boxes.",
    },
    "auto-lock-bottom": {
        "name": "Auto-Lock Bottom Box",
        "code": "ECMA A60.20.00.03",
        "category": "beauty",
        "sub": "Crash-lock / auto bottom · tuck top",
        "blurb": "Fast-assembly retail carton: pre-glued crash-lock bottom springs open in one movement, with a tuck top and dust flaps.",
        "default": {"L": 90, "W": 70, "H": 120},
        "board": "fc350",
        "labels": {"L": "Length (front face)", "W": "Width (side face)", "H": "Height"},
        "presets": [(90, 70, 120), (100, 60, 150), (110, 80, 60), (120, 90, 180)],
        "formulas": [
            ("Panels ×4", "(L + t), (W + t), (L + t), (W + t)"),
            ("Top closure + tuck", "(L + t) × W, tuck 0.25·H"),
            ("Side lock flaps ×2", "(W + t) × 0.5·(W + t) with 45° glue-web crease"),
            ("Major lock flaps ×2", "(L + t) × (0.5·(W + t) + overlap), overlap = clamp(0.16·(W + t), 8, 18)"),
            ("Lock tongue / notch", "semicircle tongue on front flap Ø = notch Ø + 4 mm on back flap"),
        ],
        "uses": "Heavy jars, bottles, supplements, cosmetics, electronics filled from the top.",
    },
    "snap-lock-bottom": {
        "name": "Snap-Lock / 1-2-3 Bottom Box",
        "code": "ECMA A55.20.01.03",
        "category": "beauty",
        "sub": "Economical sturdy no-glue locking base",
        "blurb": "1-2-3 bottom: two tapered side flaps, a notched back flap and a front flap with a lock tongue that snaps under it. Tuck top.",
        "default": {"L": 70, "W": 70, "H": 90},
        "board": "fc350",
        "labels": {"L": "Length (front face)", "W": "Width (side face)", "H": "Height"},
        "presets": [(70, 70, 90), (100, 70, 140), (120, 60, 160), (89, 89, 102)],
        "formulas": [
            ("Panels ×4", "(L + t), (W + t), (L + t), (W + t)"),
            ("Side flaps (step 1) ×2", "(W + t) × 0.5·(W + t), tapered"),
            ("Back flap (step 2)", "(L + t) × 2/3·(W + t), half-moon notch"),
            ("Front flap (step 3)", "(L + t) × (2/3·(W + t) + overlap) with lock tongue"),
            ("Lock tongue", "width clamp(0.3·L, 16, 44), protrusion overlap + 3 mm"),
        ],
        "uses": "Candles, small electronics, cosmetics, supplements, kits — stronger than a tuck bottom.",
    },
    "pillow-box": {
        "name": "Pillow Box",
        "code": "ECMA F70.01.00.00",
        "category": "gift",
        "sub": "Curved folds · jewellery, scarves, party favours",
        "blurb": "Two arc-length panels joined along a ridge with mirrored circular end scores, an end flap tuck and a glue seam along the top ridge.",
        "default": {"L": 150, "W": 80, "H": 35},
        "board": "fc350",
        "labels": {"L": "Finished length (end to end)", "W": "Finished face width", "H": "Thickness at centre"},
        "presets": [(150, 80, 35), (200, 100, 50), (100, 50, 25), (250, 100, 50)],
        "formulas": [
            ("Panel flat width P", "arc length of chord W, sagitta H/2, + t: 2·R·asin((W/2)/R) + t, R = ((W/2)² + (H/2)²)/H"),
            ("End flap depth E", "H/2 + 2 mm — crease bows E/2 into the panel, cut outline bows E/2 out"),
            ("Blank", "(L + E) × (2P + 10) — E/2 extends past each panel end"),
            ("Glue seam", "10 mm strip on the back panel top ridge"),
        ],
        "uses": "Jewellery, scarves, socks, party favours, small gifts, samples.",
    },
    "gable-box": {
        "name": "Gable Box",
        "code": "FEFCO 0217",
        "category": "food",
        "sub": "Built-in handle · bakery, takeaway, gift sets",
        "blurb": "Carry box with pitched roof panels, a finger-hole handle formed by two back-to-back handle panels and triangular gable ends, on a locking 1-2-3 bottom.",
        "default": {"L": 160, "W": 90, "H": 100},
        "board": "fc350",
        "labels": {"L": "Length", "W": "Width", "H": "Body wall height"},
        "presets": [(160, 90, 100), (200, 120, 90), (110, 60, 80), (180, 90, 90)],
        "formulas": [
            ("Panels ×4", "(L + t), (W + t), (L + t), (W + t), wall height H + t"),
            ("Body height (outer, body only)", "body_H = H + 2t"),
            ("Roof rise", "roof_H = max(18, 0.5W)"),
            ("Handle height", "handle_H = clamp(0.55·(W + t), 25, 60)"),
            ("Total height (DIM)", "total_H = (H + 2t) + roof_H + handle_H (body outer + roof + handle, from geometry)"),
            ("Roof panel", "(L + t) × √(roof_H² + ((W + t)/2)²), folded 90° − roof pitch"),
            ("Handle panel ×2", "(L + t) × clamp(0.55·(W + t), 25, 60), reverse crease"),
            ("Finger hole ×2", "stadium slot, length clamp(L + t − 25, 24, 120), height 20"),
            ("Gable end ×2", "triangle, base W + t, height roof_H"),
            ("Bottom", "1-2-3 snap-lock base (ECMA A55.20.01.03 geometry — confirm on the converter dummy)"),
        ],
        "uses": "Bakery and cupcake boxes, takeaway meals, party favours, gift sets, meal kits.",
    },
    "display-tray": {
        "name": "Open-Top Display Tray",
        "code": "Counter tray",
        "category": "display",
        "sub": "Sloped sides, low front lip, glued corners",
        "blurb": "Open-top retail counter tray: full-height back wall, low front lip and sloped side walls that fall from back to front, with four glued corner tabs.",
        "default": {"L": 200, "W": 150, "H": 90},
        "board": "eflute",
        "labels": {"L": "Base length", "W": "Base width", "H": "Back wall height"},
        "presets": [(200, 150, 90), (300, 200, 120), (250, 200, 60), (150, 100, 70)],
        "formulas": [
            ("Base", "(L + t) × (W + t)"),
            ("Back wall", "(L + t) × (H + t)"),
            ("Front lip", "(L + t) × (min(0.45·H, H − 2) + t)"),
            ("Side walls ×2", "sloped trapezoid from H + t at the back to front lip at the front"),
            ("Corner tabs ×4", "clamp(0.5·(H + t), 6, 25) wide on each side-wall end"),
        ],
        "uses": "Countertop retail display, bakery and pastry trays, drawer inserts, market stalls.",
    },
    "hexagon-box": {
        "name": "Hexagon Gift Box",
        "code": "Hex tray + lid",
        "category": "gift",
        "sub": "Six-sided lid & base · premium gifting",
        "blurb": "Regular hexagonal tray and lid: six walls each, glue tabs on all six edges, lid clearance calculated. One diameter and one height — the across-flats size is derived.",
        "default": {"L": 150, "W": 130, "H": 70},
        "board": "fc350",
        "fields": ["L", "H"],
        "w_derived": "hex_flats",
        "labels": {"L": "Across corners (inner diameter)", "W": "Across flats (derived)", "H": "Inner height"},
        "presets": [(150, 130, 70), (200, 173, 80), (120, 104, 50), (250, 217, 100)],
        "formulas": [
            ("Side length", "across corners / 2 (+ t/2 at the crease line)"),
            ("Across flats", "√3 / 2 × across corners"),
            ("Base tray", "regular hexagon side L/2, six walls of height H + t"),
            ("Glue tabs ×6", "parallelogram in the 60° wedge beside each wall, fold 60°"),
            ("Lid clearances", "lid across corners = L + 2t + 0.8, skirt depth clamp(0.5·H, 8, 50)"),
        ],
        "uses": "Premium gift sets, candles, confectionery, wedding favours, tea gifts.",
    },
    "flip-top-box": {
        "name": "Flip-Top Bakery / Pizza Box",
        "code": "FEFCO 0426",
        "category": "food",
        "sub": "FEFCO 0426 tray · double self-locking front wall · hinged lid",
        "blurb": "FEFCO 0426 single-blank tray box, glue-free: a base with two end walls (each with two corner ears), a double front wall (outer wall + roll + inner front panel whose 3 lock tongues hook through 3 base slots), and a hinged lid with two lid ears that drop inside the end walls and a rounded front tuck that slides down behind the front wall — pizza, cake and pastry boxes.",
        "default": {"L": 330, "W": 330, "H": 45},
        "board": "eflute",
        "labels": {"L": "Length (left–right)", "W": "Depth (front–back)", "H": "Wall height"},
        "presets": [(330, 330, 45), (305, 305, 45), (260, 260, 35), (250, 180, 60)],
        "formulas": [
            ("Base", "(L + t) × (W + t)"),
            ("End walls ×2", "height H + t; each carries 2 corner ears: back ear min(H + t, L/2) folds inside the back wall, front ear min(1.5·(H + t), L/2) is trapped inside the double front wall"),
            ("Back wall", "(L + t) × (H + t), hinged on the base back edge"),
            ("Front wall (double)", "outer (L + t) × (H + t) + roll t + layer gap + inner front panel (L + t) × Hin, Hin = √((H + t − gap − 1)² − tongue²)"),
            ("Lock tongues ×3 + base slots ×3", "0.12·L (12–46 mm) wide × clamp(0.18·(H + t), 8, 16) long at 0.25·L / 0.50·L / 0.75·L; the tongues fold flat just above the 3 matching base slots near the front edge"),
            ("Lid", "(L + t) × lid depth, hinged on the back wall top edge; lid depth = √(D² − tuck²) with D = (W + t) − (t + layer gap) − 1 (closing-arc clearance to the inner front panel)"),
            ("Lid ears ×2", "depth min(H + t, 0.8·(W + t)), chamfered ends, drop inside the end walls"),
            ("Front tuck", "(L + t) × min(Hin − 1, 35, 0.9·D), rounded corners, slides down behind the front wall"),
        ],
        "uses": "Pizza boxes, cake and pastry boxes, donut boxes, bakery takeaway, counter service trays.",
    },
    "drawer-box": {
        "name": "Drawer / Matchbox Box",
        "code": "FEFCO 0502",
        "category": "gift",
        "sub": "FEFCO 0502 sleeve + glued-corner liner tray · slide-out drawer",
        "blurb": "Two-piece slide drawer: a glued-corner inner tray (liner) with a calculated 0.6 mm clearance per side and a FEFCO 0502 four-panel sleeve that wraps the tray's length and height and is open at the two width ends — the tray slides out like a matchbox. Ideal for watches, jewellery, cosmetics and sample kits.",
        "default": {"L": 150, "W": 100, "H": 35},
        "board": "fc350",
        "labels": {"L": "Inner length (tray)", "W": "Inner width (tray)", "H": "Inner height (tray)"},
        "presets": [(150, 100, 35), (180, 120, 40), (110, 80, 25), (220, 150, 50)],
        "formulas": [
            ("Inner tray (liner)", "(L + t) × (W + t), walls height H + t, corner tabs like the tray"),
            ("Sleeve clearance", "1.2 mm on every side (0.6 mm per side)"),
            ("Sleeve tube (FEFCO 0502 sleeve)", "panels L, H, L, H around: inner (L + t + 1.2) × (H + t + 1.2), tube length W + t + 2.4 — open at the two W ends"),
            ("Sleeve glue flap", "clamp(0.12·(L + t), 10, 16) — pre-broken inward seam seated on the sleeve bottom"),
            ("Thumb notch (option)", "semicircular finger notch r = min(9, 0.12·L, 0.35·W) centred on both open edges of the sleeve top panel"),
        ],
        "uses": "Watch and jewellery rigid drawers, matchbox-style samples, lipstick and cosmetic drawers, gift kits.",
    },
    "octagon-box": {
        "name": "Octagon Gift Box",
        "code": "Oct tray + lid",
        "category": "gift",
        "sub": "Eight-sided lid & base · luxury gifting",
        "blurb": "Regular octagonal tray and lid: eight walls each, 45° glue tabs on every edge, calculated lid clearance. One across-corners diameter and one height — the across-flats size is derived.",
        "default": {"L": 180, "W": 166, "H": 70},
        "board": "fc350",
        "fields": ["L", "H"],
        "w_derived": "oct_flats",
        "labels": {"L": "Across corners (inner diameter)", "W": "Across flats (derived)", "H": "Inner height"},
        "presets": [(180, 166, 70), (220, 203, 80), (150, 139, 55), (280, 259, 100)],
        "formulas": [
            ("Side length", "across corners / 2 (+ t/2 at the crease line)"),
            ("Across flats", "cos(22.5°) × across corners = 0.9239 · L"),
            ("Base tray", "regular octagon, eight walls of height H + t"),
            ("Glue tabs ×8", "parallelogram in the 45° wedge beside each wall, fold 45°"),
            ("Lid clearances", "lid across corners = L + 2t + 0.8, skirt depth clamp(0.5·H, 8, 50)"),
        ],
        "uses": "Luxury gift sets, mooncakes, candles, chocolates, wedding favours, hampers.",
    },
    "hsc-box": {
        "name": "Half-Slotted Carton (HSC)",
        "code": "FEFCO 0200",
        "category": "shipping",
        "sub": "RSC body with top flaps only · trays & wrap-around",
        "blurb": "Standard half-slotted carton: the four RSC panels, glue tab and top flaps with an open bottom — for wrap-around packs, shelf trays and inner cartons inside a master shipper.",
        "default": {"L": 300, "W": 200, "H": 120},
        "board": "bflute",
        "labels": {"L": "Length", "W": "Width", "H": "Height"},
        "presets": [(300, 200, 120), (250, 180, 100), (400, 300, 200), (200, 140, 80)],
        "formulas": [
            ("Panels ×4", "(L + t), (W + t), (L + t), (W + t)"),
            ("Body height", "H + t"),
            ("Major top flaps (on length panels)", "(W + t) / 2 each — meet across the top"),
            ("Minor flaps (on width panels)", "(W + t) / 2 each — same depth, covered by the majors"),
            ("Bottom", "open — no bottom flaps"),
            ("Glue tab", "clamp(0.35·(W + t), 18, 35)"),
        ],
        "uses": "Wrap-around packaging, shelf trays, inner cartons, books and catalogues, produce trays.",
    },
    "suitcase-box": {
        "name": "Suitcase Carry Box",
        "code": "Suitcase box",
        "category": "gift",
        "sub": "Flat top with die-cut hand slot · carry kits",
        "blurb": "One-piece carry box: four walls on a 1-2-3 snap-lock bottom and a flat top formed by two overlapping top halves, with a die-cut stadium hand slot through both layers.",
        "default": {"L": 240, "W": 160, "H": 110},
        "board": "fc350",
        "labels": {"L": "Length", "W": "Width", "H": "Body wall height"},
        "presets": [(240, 160, 110), (300, 200, 120), (180, 120, 90), (350, 220, 150)],
        "formulas": [
            ("Panels ×4", "(L + t), (W + t), (L + t), (W + t), wall height H + t"),
            ("Top halves ×2", "(L + t) × (W + t)/2, front half overlaps 4 mm and sits one layer higher"),
            ("Hand slot", "stadium cut through both top halves, length min(L − 25, 120), height 20"),
            ("Bottom", "1-2-3 snap-lock (same geometry as the snap-lock carton)"),
        ],
        "uses": "Cake and pastry carriers, meal kits, merch and event kits, DIY or paint sets, gift packs.",
    },
}

STRUCTURE_ORDER = list(STRUCTURES.keys())

# Tube-folded structures whose panels are strung along the flat sheet's x axis, so the box
# HEIGHT runs along the flat sheet's y axis: the 3D viewer rotates these 90° as they close so the
# box stands upright (its lid/tuck/handle at the top, base on the floor).
# mailer-box and sleeve-box fold on hinges parallel to the flat x axis: their folded z is already
# the box height (base/bottom at z=0, lid/top above), so they need no extra rotation.
_TUBE_STRUCTURES = {
    "rsc-shipping-box", "tuck-end-carton", "straight-tuck-end",
    "auto-lock-bottom", "snap-lock-bottom", "gable-box", "suitcase-box", "hsc-box",
}


def _layer_gap(t):
    """Tiny board-direction separation (mm) so coplanar overlapping panels never z-fight.

    Kept at half the board thickness (floored at 0.15 mm, capped at 1.2 mm) so it always stays
    clearly below the 1 x t natural offsets (tuck flaps sit 1 x t inside the wall).
    """
    return max(0.15, min(1.2, 0.5 * float(t)))


class GeometryError(ValueError):
    def __init__(self, code: str, message: str, extra: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.extra = dict(extra or {})


# --------------------------------------------------------------------------- small vector helpers


def r3(v: float) -> float:
    return round(float(v) + 0.0, 3)


def rect(x0, y0, x1, y1):
    if x1 < x0:
        x0, x1 = x1, x0
    if y1 < y0:
        y0, y1 = y1, y0
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def poly_area(poly):
    s = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        s += x1 * y2 - x2 * y1
    return s / 2.0


def poly_centroid(poly):
    a = poly_area(poly)
    if abs(a) < 1e-12:
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        return (sum(xs) / len(xs), sum(ys) / len(ys))
    cx = cy = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        cr = x1 * y2 - x2 * y1
        cx += (x1 + x2) * cr
        cy += (y1 + y2) * cr
    return (cx / (6 * a), cy / (6 * a))


def poly_bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return min(xs), min(ys), max(xs), max(ys)


def _pt_on_seg(p, a, b, eps=1e-6):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 < 1e-18:
        return (p[0] - a[0]) ** 2 + (p[1] - a[1]) ** 2 <= eps * eps
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2
    if t < -1e-9 or t > 1 + 1e-9:
        return False
    px, py = a[0] + t * dx, a[1] + t * dy
    return (px - p[0]) ** 2 + (py - p[1]) ** 2 <= eps * eps


def point_in_poly(p, poly):
    """Strict-ish ray casting (boundary counts separately via _pt_on_seg)."""
    x, y = p
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > y) != (y2 > y):
            xi = x1 + (y - y1) * (x2 - x1) / (y2 - y1)
            if xi > x:
                inside = not inside
    return inside


def _param_on_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 < 1e-18:
        return None
    t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2
    if t <= 1e-9 or t >= 1 - 1e-9:
        return None
    px, py = a[0] + t * dx, a[1] + t * dy
    if (px - p[0]) ** 2 + (py - p[1]) ** 2 <= 1e-6:
        return t
    return None


def _proper_intersection(a, b, c, d):
    r = (b[0] - a[0], b[1] - a[1])
    s = (d[0] - c[0], d[1] - c[1])
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-12:
        return None
    qp = (c[0] - a[0], c[1] - a[1])
    t = (qp[0] * s[1] - qp[1] * s[0]) / den
    u = (qp[0] * r[1] - qp[1] * r[0]) / den
    if 1e-9 < t < 1 - 1e-9 and 1e-9 < u < 1 - 1e-9:
        return t, u
    return None


def union_outline(polys):
    """Boundary of the union of polygons (list of closed loops, each a list of (x, y)).

    Works for polygons that touch / share edges, as our panels do. Returns loops oriented
    with positive signed area (same convention as rect()).
    """
    loop_areas = []
    segs = []  # [poly_idx, a, b] oriented positive
    for pi, poly in enumerate(polys):
        n = len(poly)
        if n < 3:
            continue
        a_signed = poly_area(poly)
        loop_areas.append(a_signed)
        for i in range(n):
            a = poly[i]
            b = poly[(i + 1) % n]
            if abs(a[0] - b[0]) < 1e-9 and abs(a[1] - b[1]) < 1e-9:
                continue
            if a_signed < 0:
                a, b = b, a
            segs.append((pi, a, b))
    n = len(segs)
    splits = [[0.0, 1.0] for _ in range(n)]
    for i in range(n):
        _, ai, bi = segs[i]
        for j in range(i + 1, n):
            _, aj, bj = segs[j]
            for p in (aj, bj):
                t = _param_on_seg(p, ai, bi)
                if t is not None:
                    splits[i].append(t)
            for p in (ai, bi):
                t = _param_on_seg(p, aj, bj)
                if t is not None:
                    splits[j].append(t)
            hit = _proper_intersection(ai, bi, aj, bj)
            if hit is not None:
                splits[i].append(hit[0])
                splits[j].append(hit[1])
    subs = []
    for i in range(n):
        pi, a, b = segs[i]
        ts = sorted(set(round(t, 9) for t in splits[i] if 0.0 <= t <= 1.0))
        for k in range(len(ts) - 1):
            t0, t1 = ts[k], ts[k + 1]
            if t1 - t0 < 1e-9:
                continue
            p = a if t0 <= 1e-9 else (a[0] + (b[0] - a[0]) * t0, a[1] + (b[1] - a[1]) * t0)
            q = b if t1 >= 1 - 1e-9 else (a[0] + (b[0] - a[0]) * t1, a[1] + (b[1] - a[1]) * t1)
            m = ((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0)
            keep = True
            for pj, poly in enumerate(polys):
                if pj == pi:
                    continue
                # boundary of another polygon? handled later by duplicate / cancel logic
                on_b = False
                nn = len(poly)
                for u in range(nn):
                    if _pt_on_seg(m, poly[u], poly[(u + 1) % nn]):
                        on_b = True
                        break
                if on_b:
                    continue
                if point_in_poly(m, poly):
                    keep = False
                    break
            if keep:
                subs.append((p, q))
    # coincident sub-segments: same direction = duplicate boundary (keep one),
    # opposite direction = shared internal edge (drop both)
    def _key(pt):
        return (round(pt[0], 3), round(pt[1], 3))

    groups = {}
    for idx, (p, q) in enumerate(subs):
        kp, kq = _key(p), _key(q)
        gk = (kp, kq) if kp <= kq else (kq, kp)
        groups.setdefault(gk, []).append(idx)
    keep_flags = [True] * len(subs)
    for gk, idxs in groups.items():
        if len(idxs) < 2:
            continue
        fwd = [i for i in idxs if _key(subs[i][0]) == gk[0]]
        rev = [i for i in idxs if _key(subs[i][0]) != gk[0]]
        cancel = min(len(fwd), len(rev))
        for i in fwd[:cancel]:
            keep_flags[i] = False
        for i in rev[:cancel]:
            keep_flags[i] = False
        for i in fwd[cancel:][1:]:
            keep_flags[i] = False
        for i in rev[cancel:][1:]:
            keep_flags[i] = False
    subs = [s for s, kf in zip(subs, keep_flags) if kf]
    # chain sub-segments into loops (endpoint clustering so tiny float differences never break a chain)
    raw_pts = []
    for p, q in subs:
        raw_pts.append(p)
        raw_pts.append(q)
    ids = _cluster_points(raw_pts, tol=0.002)
    starts = {}
    ends = {}
    for idx in range(len(subs)):
        starts.setdefault(ids[2 * idx], []).append(idx)
        ends.setdefault(ids[2 * idx + 1], []).append(idx)
    used = [False] * len(subs)
    loops = []
    for idx in range(len(subs)):
        if used[idx]:
            continue
        cur = idx
        pts = []
        guard = 0
        while cur is not None and not used[cur] and guard < len(subs) + 5:
            used[cur] = True
            p, q = subs[cur]
            pts.append(p)
            guard += 1
            nxt = None
            cands = [c for c in starts.get(ids[2 * cur + 1], ()) if not used[c]]
            if len(cands) == 1:
                nxt = cands[0]
            elif len(cands) > 1:
                # pinch vertex: continue as straight as possible
                dx, dy = q[0] - p[0], q[1] - p[1]
                dl = math.hypot(dx, dy) or 1.0
                best = -2.0
                for c in cands:
                    cp, cq = subs[c]
                    ex_, ey_ = cq[0] - cp[0], cq[1] - cp[1]
                    el = math.hypot(ex_, ey_) or 1.0
                    score = (dx * ex_ + dy * ey_) / (dl * el)
                    if score > best:
                        best = score
                        nxt = c
            if nxt is None:
                break
            cur = nxt
        if len(pts) >= 3:
            # 2026-12-28: drop consecutive duplicate vertices (collinear sub-segment junctions
            # kept the same point twice — gable-box roof/handle seam had 4 zero-length segments)
            ded = []
            for pt in pts:
                if ded and abs(pt[0] - ded[-1][0]) < 1e-3 and abs(pt[1] - ded[-1][1]) < 1e-3:
                    continue
                ded.append(pt)
            while len(ded) > 1 and abs(ded[0][0] - ded[-1][0]) < 1e-3 and abs(ded[0][1] - ded[-1][1]) < 1e-3:
                ded.pop()
            if len(ded) >= 3:
                loops.append(ded)
    return loops


def _cluster_points(points, tol=0.002):
    cell = tol * 2.0
    grid = {}
    reps = []
    out = []
    for (x, y) in points:
        gx, gy = int(math.floor(x / cell)), int(math.floor(y / cell))
        found = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for cid in grid.get((gx + dx, gy + dy), ()):
                    rx, ry = reps[cid]
                    if (rx - x) ** 2 + (ry - y) ** 2 <= tol * tol:
                        found = cid
                        break
                if found is not None:
                    break
            if found is not None:
                break
        if found is None:
            found = len(reps)
            reps.append((x, y))
            grid.setdefault((gx, gy), []).append(found)
        out.append(found)
    return out


# --------------------------------------------------------------------------- arcs


def arc_points(p1, p2, sag, side=1, n=16):
    """Circular arc from p1 to p2 bowing by `sag` toward the left of p1->p2 (side=+1) or right (-1)."""
    x1, y1 = p1
    x2, y2 = p2
    dx, dy = x2 - x1, y2 - y1
    c = math.hypot(dx, dy)
    if abs(sag) < 1e-9 or c < 1e-9:
        return [p1, p2]
    sag = min(abs(sag), c / 2.0 - 1e-6) if abs(sag) >= c / 2.0 else sag
    nx, ny = -dy / c, dx / c
    mx, my = (x1 + x2) / 2.0, (y1 + y2) / 2.0
    R = (c * c / 4.0 + sag * sag) / (2.0 * abs(sag))
    sgn = 1.0 if sag > 0 else -1.0
    # center lies on the opposite side of the bulge
    cx = mx - nx * side * sgn * (R - abs(sag))
    cy = my - ny * side * sgn * (R - abs(sag))
    a1 = math.atan2(y1 - cy, x1 - cx)
    a2 = math.atan2(y2 - cy, x2 - cx)
    da = a2 - a1
    while da > math.pi:
        da -= 2 * math.pi
    while da < -math.pi:
        da += 2 * math.pi
    pts = []
    for i in range(n + 1):
        a = a1 + da * i / n
        pts.append((cx + R * math.cos(a), cy + R * math.sin(a)))
    return pts


def ridge_arc(p1, p2, sag, side, n=14):
    """Arc whose bulge points to the chosen side; flip arc direction if needed."""
    pts = arc_points(p1, p2, abs(sag), side=side, n=n)
    # verify the bulge is toward `side`; if not, reverse input order and retry
    m = pts[len(pts) // 2]
    mx, my = (p1[0] + p2[0]) / 2.0, (p1[1] + p2[1]) / 2.0
    dx, dy = p2[0] - p1[0], p2[1] - p1[1]
    c = math.hypot(dx, dy) or 1.0
    nx, ny = -dy / c, dx / c
    proj = (m[0] - mx) * nx + (m[1] - my) * ny
    if proj * side < 0:
        rev = arc_points(p2, p1, abs(sag), side=-side, n=n)
        return rev[::-1]
    return pts


def rounded_rect(x0, y0, x1, y1, r, n=6):
    """Rounded rectangle polygon (clockwise from the top edge, y-down)."""
    r = max(0.0, min(r, (x1 - x0) / 2.0, (y1 - y0) / 2.0))
    if r < 1e-6:
        return rect(x0, y0, x1, y1)
    pts = []
    corners = [(x1 - r, y0 + r, -90, 0), (x1 - r, y1 - r, 0, 90), (x0 + r, y1 - r, 90, 180), (x0 + r, y0 + r, 180, 270)]
    for cx, cy, a0, a1 in corners:
        for k in range(n + 1):
            a = math.radians(a0 + (a1 - a0) * k / n)
            pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def stadium_loop(cx, cy, w, h, n=8):
    """Stadium (rounded slot) outline, horizontal, width w height h."""
    r = min(h / 2.0, w / 2.0)
    pts = []
    # right cap
    for i in range(n + 1):
        a = -math.pi / 2 + math.pi * i / n
        pts.append((cx + (w / 2 - r) + r * math.cos(a), cy + r * math.sin(a)))
    for i in range(n + 1):
        a = math.pi / 2 + math.pi * i / n
        pts.append((cx - (w / 2 - r) + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def pill_loop_v(cx, cy, w, h, n=6):
    """Vertical stadium (pill slot) outline, width w (x) and height h (y), caps top / bottom."""
    r = min(w / 2.0, h / 2.0)
    pts = []
    yct = cy - (h / 2.0 - r)
    for i in range(n + 1):               # top cap: right -> top -> left
        a = math.pi * i / n
        pts.append((cx + r * math.cos(a), yct - r * math.sin(a)))
    ycb = cy + (h / 2.0 - r)
    for i in range(n + 1):               # bottom cap: left -> bottom -> right
        a = math.pi + math.pi * i / n
        pts.append((cx + r * math.cos(a), ycb - r * math.sin(a)))
    return pts


def bone_loop(cx, cy, w, h, n=8, arc=10, bar=0.62):
    """Euro carry-handle (dog-bone) slot: a wide bar with a round centre boss.

    The bounding box is exactly w × h (h = the centre boss diameter) so the cutout
    resize / offset controls keep reporting the true outer size.
    """
    R = max(0.5, h / 2.0)
    half = max(R, w / 2.0)
    r = max(0.3, min(R * 0.98, half * 0.98, R * bar))
    q = math.sqrt(max(0.0, R * R - r * r))
    cxl, cxr = cx - (half - r), cx + (half - r)
    pts = []
    for i in range(n + 1):            # left cap (through the far-left point)
        a = math.radians(270.0 - 180.0 * i / n)
        pts.append((cxl + r * math.cos(a), cy + r * math.sin(a)))
    tb = math.atan2(r, -q)            # lower boss join angle (y-down coords)
    for i in range(arc + 1):          # lower centre-boss arc (bottom-left -> bottom -> bottom-right)
        a = tb + ((math.pi - tb) - tb) * i / arc
        pts.append((cx + R * math.cos(a), cy + R * math.sin(a)))
    for i in range(n + 1):            # right cap (through the far-right point)
        a = math.radians(90.0 - 180.0 * i / n)
        pts.append((cxr + r * math.cos(a), cy + r * math.sin(a)))
    a0, a1 = -(math.pi - tb), -tb
    for i in range(arc + 1):          # upper centre-boss arc (top-right -> top -> top-left)
        a = a0 + (a1 - a0) * i / arc
        pts.append((cx + R * math.cos(a), cy + R * math.sin(a)))
    return pts


def ellipse_loop(cx, cy, rx, ry, n=20):
    """Closed ellipse loop (rx along x, ry along y)."""
    return [(cx + rx * math.cos(2 * math.pi * i / n), cy + ry * math.sin(2 * math.pi * i / n)) for i in range(n)]


def _dist_point_seg(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    l2 = dx * dx + dy * dy
    if l2 < 1e-18:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / l2))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def _min_edge_dist(p, poly):
    n = len(poly)
    return min(_dist_point_seg(p, poly[i], poly[(i + 1) % n]) for i in range(n))


def _loop_clear(loop, poly, margin=1.5):
    """True when every loop vertex is inside poly and at least `margin` mm from its edges."""
    for p in loop:
        if not point_in_poly(p, poly):
            return False
        if _min_edge_dist(p, poly) < margin:
            return False
    return True


def _fit_loop_in_poly(make_loop, poly, margin=1.5, min_scale=0.32):
    """Scale a centred loop (make_loop(k) -> points) about its centre until it sits inside poly."""
    k = 1.0
    while k >= min_scale - 1e-9:
        loop = make_loop(k)
        if _loop_clear(loop, poly, margin):
            return loop
        k -= 0.06
    return None


def _rect_with_notches(x0, y0, x1, y1, notches, n=8):
    """Rectangle polygon (positive winding) with inward semicircular notches.

    notches: list of (side, center_coord, radius) with side in top/bottom/left/right.
    """
    by_side = {}
    for side, c, r in notches:
        by_side.setdefault(side, []).append((c, r))
    for lst in by_side.values():
        lst.sort()

    def arc(cx, cy, r, a0, a1):
        return [(cx + r * math.cos(a0 + (a1 - a0) * k / n), cy + r * math.sin(a0 + (a1 - a0) * k / n))
                for k in range(n + 1)]

    pts = [(x0, y0)]
    for c, r in by_side.get("top", []):
        pts += arc(c, y0, r, math.pi, 0.0)            # bulge +y (into the panel)
    pts.append((x1, y0))
    for c, r in by_side.get("right", []):
        pts += arc(x1, c, r, 1.5 * math.pi, 0.5 * math.pi)  # bulge -x
    pts.append((x1, y1))
    for c, r in reversed(by_side.get("bottom", [])):
        pts += arc(c, y1, r, 0.0, -math.pi)           # bulge -y
    pts.append((x0, y1))
    for c, r in reversed(by_side.get("left", [])):
        pts += arc(x0, c, r, 0.5 * math.pi, -0.5 * math.pi)  # bulge +x
    return pts


def _notch_radius(edge_len, depth):
    return min(9.0, edge_len * 0.12, depth * 0.35)


# --------------------------------------------------------------------------- structural options

OPTION_VALUES = {
    "handle_style": ["none", "top_slot", "side_oval"],
    "window_style": ["none", "rect", "circle", "oval"],
    "window_size": ["small", "medium", "large"],
    "thumb_notch": ["off", "on"],
    "hang_tab": ["none", "round", "euro"],
    "tear_strip": ["off", "on"],
    # Snap-in plastic carry handle rendered in the 3D preview on top-slot boxes (none = card slot only)
    "carry_handle": ["none", "white", "black", "clear"],
    # Top carry cutout mounting style: single long slot (default) or two snap-in lock holes
    "handle_mount": ["slot", "dual_lock"],
    # Two-piece lid skirt depth (FEFCO 0300 full telescope = full default; partial skirts are
    # explicit options and are labelled as partial, never as the full 0300 lid).
    "lid_mode": ["half", "three_quarter", "full"],
}

# Numeric cutout controls (mm): size and centre offset of handle / window / hang-tab holes.
# They override the preset sizes when supplied and are clamped to the safe panel area.
NUMERIC_OPTION_KEYS = ("handle_w", "handle_h", "handle_x", "handle_y",
                       "window_w", "window_h", "window_x", "window_y",
                       "hang_hole_x", "hang_hole_w")
NUMERIC_OPTION_LIMITS = {
    "handle_w": (2.0, 1000.0), "handle_h": (2.0, 1000.0),
    "handle_x": (-1000.0, 1000.0), "handle_y": (-1000.0, 1000.0),
    "window_w": (2.0, 1000.0), "window_h": (2.0, 1000.0),
    "window_x": (-1000.0, 1000.0), "window_y": (-1000.0, 1000.0),
    "hang_hole_x": (-500.0, 500.0), "hang_hole_w": (1.0, 500.0),
}

_WINDOW_FACE = {
    "mailer-box": "lid",
    "rsc-shipping-box": "p1",
    "tuck-end-carton": "front",
    "straight-tuck-end": "front",
    "auto-lock-bottom": "front",
    "snap-lock-bottom": "front",
    "gable-box": "front",
    "sleeve-box": "top",
    "two-piece-box": "l_base",
    "hexagon-box": "l_base",
    "octagon-box": "l_base",
    "flip-top-box": "lid",
    "drawer-box": "l_top",
    "suitcase-box": "front",
}
_HANDLE_TOP = {"gable-box", "suitcase-box", "long-carry-mailer"}
_HANDLE_TOP_FACES = {
    "gable-box": ("handle_front", "handle_back"),
    "suitcase-box": ("handle_front", "handle_back"),
    "long-carry-mailer": ("lid",),
}
_HANDLE_SIDE = {"rsc-shipping-box", "mailer-box", "two-piece-box", "display-tray", "flip-top-box", "long-carry-mailer"}
_THUMB_STRUCTURES = {"tuck-end-carton", "straight-tuck-end", "auto-lock-bottom", "snap-lock-bottom",
                     "mailer-box", "sleeve-box", "two-piece-box", "display-tray", "suitcase-box",
                     "drawer-box"}
_HANG_STRUCTURES = {"tuck-end-carton", "straight-tuck-end", "auto-lock-bottom", "snap-lock-bottom"}
_TEAR_STRUCTURES = {"mailer-box", "rsc-shipping-box", "sleeve-box", "tuck-end-carton", "straight-tuck-end"}


def default_options(structure):
    return {
        "handle_style": "top_slot" if structure in _HANDLE_TOP else "none",
        "window_style": "none",
        "window_size": "medium",
        "thumb_notch": "off",
        "hang_tab": "none",
        "tear_strip": "off",
        "carry_handle": "none",
        "handle_mount": "slot",
        "lid_mode": "full" if structure == "two-piece-box" else "half",
    }


def structure_options(structure):
    """Option values valid for a structure (drives the generator's option controls)."""
    d = default_options(structure)
    h_vals = ["none"] + (["top_slot"] if structure in _HANDLE_TOP else []) + (["side_oval"] if structure in _HANDLE_SIDE else [])
    w_vals = ["none", "rect", "circle", "oval"] if structure in _WINDOW_FACE else ["none"]
    return {
        "handle_style": {"values": h_vals, "default": d["handle_style"]},
        "window_style": {"values": w_vals, "default": d["window_style"]},
        "window_size": {"values": ["small", "medium", "large"], "default": d["window_size"]},
        "thumb_notch": {"values": ["off", "on"] if structure in _THUMB_STRUCTURES else ["off"], "default": d["thumb_notch"]},
        "hang_tab": {"values": ["none", "round", "euro"] if structure in _HANG_STRUCTURES else ["none"], "default": d["hang_tab"]},
        "tear_strip": {"values": ["off", "on"] if structure in _TEAR_STRUCTURES else ["off"], "default": d["tear_strip"]},
        "carry_handle": {"values": ["none", "white", "black", "clear"] if structure in _HANDLE_TOP else ["none"], "default": d["carry_handle"]},
        "handle_mount": {"values": ["slot", "dual_lock"] if structure in _HANDLE_TOP else ["slot"], "default": d["handle_mount"]},
        "lid_mode": {"values": ["half", "three_quarter", "full"] if structure == "two-piece-box" else [d["lid_mode"]],
                     "default": d["lid_mode"]},
    }


def cutout_options(structure):
    """Which cutouts accept numeric size / position controls (mm) on this structure."""
    return {
        "handle": {"available": bool(structure in _HANDLE_TOP or structure in _HANDLE_SIDE),
                   "keys": ["handle_w", "handle_h", "handle_x", "handle_y"]},
        "window": {"available": bool(structure in _WINDOW_FACE),
                   "keys": ["window_w", "window_h", "window_x", "window_y"]},
        "hang": {"available": bool(structure in _HANG_STRUCTURES),
                 "keys": ["hang_hole_x", "hang_hole_w"]},
    }


def _parse_num_option(key, value):
    if value is None:
        return None
    if isinstance(value, str) and value.strip() == "":
        return None
    if isinstance(value, bool):
        raise GeometryError("bad_option", "Option '%s' must be a number in mm." % key)
    try:
        v = float(value)
    except (TypeError, ValueError):
        raise GeometryError("bad_option", "Option '%s' must be a number in mm." % key)
    if not math.isfinite(v):
        raise GeometryError("bad_option", "Option '%s' must be a finite number in mm." % key)
    lo, hi = NUMERIC_OPTION_LIMITS[key]
    return max(lo, min(hi, v))


def _resolve_options(structure, raw):
    spec = structure_options(structure)
    raw = raw or {}
    out = {}
    for k, sp in spec.items():
        v = raw.get(k)
        if v is None or v == "":
            out[k] = sp["default"]
            continue
        if isinstance(v, bool):
            v = "on" if v else "off"
        v = str(v).strip().lower()
        if k in ("thumb_notch", "tear_strip"):
            v = {"1": "on", "true": "on", "yes": "on", "0": "off", "false": "off", "no": "off"}.get(v, v)
        if v not in OPTION_VALUES[k]:
            raise GeometryError("bad_option", "Unknown value for option '%s'." % k)
        out[k] = v if v in sp["values"] else sp["default"]
    for k in NUMERIC_OPTION_KEYS:
        out[k] = _parse_num_option(k, raw.get(k))
    # A snap-in plastic handle only exists on a top carry slot: clear it otherwise so links,
    # signatures and the 3D model stay consistent.
    if out.get("carry_handle", "none") != "none" and out.get("handle_style") != "top_slot":
        out["carry_handle"] = "none"
    if out.get("handle_mount", "slot") != "slot" and out.get("handle_style") != "top_slot":
        out["handle_mount"] = "slot"
    return out


def _cut_margin(w, h):
    """Clear edge margin (mm): 8 mm on normal panels, shrinking proportionally on tiny ones."""
    return max(1.0, min(8.0, 0.12 * min(w, h)))


def _clamp_axis(c_base, half, lo_edge, hi_edge, m, offset):
    """Clamp a centre offset so a hole of half-size `half` keeps margin `m` from both edges."""
    lo = (lo_edge + m + half) - c_base
    hi = (hi_edge - m - half) - c_base
    if lo > hi:
        return c_base, 0.0, True
    v = max(lo, min(hi, offset))
    return c_base + v, v, abs(v - offset) > 1e-6


def _measure_loop(loop, base_c):
    lx0, ly0, lx1, ly1 = poly_bbox(loop)
    return {"w": lx1 - lx0, "h": ly1 - ly0,
            "x": (lx0 + lx1) / 2.0 - base_c[0],
            "y": -((ly0 + ly1) / 2.0 - base_c[1])}   # reported +Y is up on the dieline view


def _fit_box_loop(poly, base_c, req_hw, req_hh, dx, dy, make, margin):
    """Clamp a symmetric loop (half-sizes + centre offset) inside the panel bbox, then fit.

    make(cx, cy, hw, hh) -> closed point loop.  dx / dy are flat-sheet offsets (y grows down).
    Returns (loop, effective dict) or (None, None).
    """
    x0, y0, x1, y1 = poly_bbox(poly)
    w, h = x1 - x0, y1 - y0
    m = min(margin, max(0.5, 0.45 * w), max(0.5, 0.45 * h))
    max_hw = max(0.5, w / 2.0 - m)
    max_hh = max(0.5, h / 2.0 - m)
    hw = max(0.5, min(req_hw, max_hw))
    hh = max(0.5, min(req_hh, max_hh))
    size_clamped = (hw < req_hw - 1e-6) or (hh < req_hh - 1e-6)
    cx, ex, ox = _clamp_axis(base_c[0], hw, x0, x1, m, dx)
    cy, ey, oy = _clamp_axis(base_c[1], hh, y0, y1, m, dy)
    loop = _fit_loop_in_poly(lambda k: make(cx, cy, hw * k, hh * k), poly, margin=min(m, 3.0), min_scale=0.12)
    if loop is None:
        return None, None
    lx0, ly0, lx1, ly1 = poly_bbox(loop)
    shrunk = abs((lx1 - lx0) - 2.0 * hw) > 0.05 or abs((ly1 - ly0) - 2.0 * hh) > 0.05
    eff = {
        "w": lx1 - lx0, "h": ly1 - ly0,
        "x": ((lx0 + lx1) / 2.0) - base_c[0],
        "y": -(((ly0 + ly1) / 2.0) - base_c[1]),
        "clamped": bool(size_clamped or ox or oy or shrunk),
        "margin": m, "max_w": 2.0 * max_hw, "max_h": 2.0 * max_hh,
    }
    return loop, eff


def _flag_request_clamps(eff, req_w, req_h, req_x, req_y):
    """Mark clamped=True when an explicitly requested size / offset was not met exactly."""
    if req_w is not None and abs(eff["w"] - req_w) > 0.05:
        eff["clamped"] = True
    if req_h is not None and abs(eff["h"] - req_h) > 0.05:
        eff["clamped"] = True
    if req_x is not None and abs(eff["x"] - req_x) > 0.05:
        eff["clamped"] = True
    if req_y is not None and abs(eff["y"] - req_y) > 0.05:
        eff["clamped"] = True
    return eff


def _apply_options(structure, opts, res, L, W, H, t):
    """Carve real cut holes, notches, hang tabs and perforation lines into the builder result."""
    faces = res["faces"]
    by_id = {f["id"]: f for f in faces}
    res.setdefault("holes", [])
    res.setdefault("perf", [])
    cut = {"handle": None, "window": None, "hang": None, "notes": []}

    def add_hole(face_id, loop, kind):
        res["holes"].append({"points": loop, "face": face_id, "kind": kind})

    def note(text):
        if text and text not in cut["notes"]:
            cut["notes"].append(text)

    def summarize(kind, entries, requested, label, style_value):
        if not entries:
            return
        primary = entries[0][1]
        clamped = any(e.get("clamped") for _, e in entries)
        info = {
            "style": style_value, "faces": [fid for fid, _ in entries],
            "w": r3(primary["w"]), "h": r3(primary["h"]),
            "x": r3(primary["x"]), "y": r3(primary["y"]),
            "clamped": bool(clamped), "custom": requested is not None,
            "requested": requested or {},
            "max_w": r3(min(e.get("max_w", 0.0) for _, e in entries)),
            "max_h": r3(min(e.get("max_h", 0.0) for _, e in entries)),
            "margin": r3(primary.get("margin", 0.0)),
        }
        cut[kind] = info
        if clamped:
            note("%s clamped to fit the panel: %.1f × %.1f mm at offset (%.1f, %.1f) mm — panel-safe max %.1f × %.1f mm with %.1f mm edge margin."
                 % (label, info["w"], info["h"], info["x"], info["y"], info["max_w"], info["max_h"], info["margin"]))

    # ---- handle_style -------------------------------------------------------
    hs = opts["handle_style"]
    h_req = {"handle_w": opts.get("handle_w"), "handle_h": opts.get("handle_h"),
             "handle_x": opts.get("handle_x"), "handle_y": opts.get("handle_y")}
    h_custom = any(v is not None for v in h_req.values())
    h_entries = []
    dual_info = None
    long_pin = None
    if structure in _HANDLE_TOP and hs == "top_slot":
        target_ids = _HANDLE_TOP_FACES.get(structure, ("handle_front", "handle_back"))
        for fid in target_ids:
            f = by_id.get(fid)
            if not f:
                continue
            poly = f["poly"]
            x0, y0, x1, y1 = poly_bbox(poly)
            w, h = x1 - x0, y1 - y0
            bc = ((x0 + x1) / 2.0, (y0 + y1) / 2.0)
            def_w = max(12.0, min(max(24.0, min(w - 25.0, 120.0)), w - 16.0))
            def_h = max(6.0, min(20.0, h - 8.0, def_w * 0.6))
            if structure == "long-carry-mailer":
                # 5-panel double-lid carry box (user CAD 2026-12-24):
                #   * outer lid (face "lid") — centred euro dog-bone exit cutout
                #   * inner lid (face "inner_lid") — TWO small vertical pill pin slots on its centre
                #     line; the snap-in plastic handle's two feet lock there and the strap rises
                #     straight up through the outer-lid dog-bone cutout.
                m = _cut_margin(w, h)
                boss = max(10.0, min(0.166 * h, h - 2.0 * m))
                bar_h_def = max(5.0, min(0.087 * h, boss * 0.9))
                b_w = max(20.0, min(0.1674 * w, w - 2.0 * m - 2.0))
                base_c = (bc[0], bc[1])
                req_w = h_req["handle_w"] if h_req["handle_w"] is not None else b_w
                req_h = h_req["handle_h"] if h_req["handle_h"] is not None else boss
                dx = h_req["handle_x"] or 0.0
                dy = -(h_req["handle_y"] or 0.0)
                bar_frac = max(0.30, min(0.80, bar_h_def / max(req_h, 1e-6)))
                loop, eff = _fit_box_loop(
                    poly, base_c, req_w / 2.0, req_h / 2.0, dx, dy,
                    lambda cx_, cy_, hw, hh: bone_loop(cx_, cy_, 2.0 * hw, 2.0 * hh, n=8, bar=bar_frac), m)
                if loop is not None:
                    if h_custom:
                        _flag_request_clamps(eff, h_req["handle_w"], h_req["handle_h"], h_req["handle_x"], h_req["handle_y"])
                    add_hole(fid, loop, "handle")
                    h_entries.append((fid, eff))
                il = by_id.get("inner_lid")
                if il is not None:
                    ipoly = il["poly"]
                    ix0, iy0, ix1, iy1 = poly_bbox(ipoly)
                    iw, ih = ix1 - ix0, iy1 - iy0
                    icx, icy = (ix0 + ix1) / 2.0, (iy0 + iy1) / 2.0
                    mu = 1.25 if opts.get("handle_mount") == "dual_lock" else 1.0
                    sw = max(4.0, min(0.0514 * ih * mu, iw * 0.08))
                    sh = max(6.0, min(0.089 * ih * mu, ih * 0.35))
                    im = _cut_margin(iw, ih)
                    span = max(sw * 1.6, min(0.1535 * iw, iw - 2.0 * im - sw))
                    max_dx = max(0.0, iw / 2.0 - im - span / 2.0 - sw / 2.0)
                    max_dy = max(0.0, ih / 2.0 - im - sh / 2.0)
                    dx_s = max(-max_dx, min(max_dx, dx))
                    dy_s = max(-max_dy, min(max_dy, dy))
                    scx, scy = icx + dx_s, icy + dy_s
                    for sgn in (-1.0, 1.0):
                        add_hole("inner_lid", pill_loop_v(scx + sgn * span / 2.0, scy, sw, sh, n=6), "handle_mount")
                    long_pin = {"slot_w": sw, "slot_h": sh, "span": span, "cx": scx, "cy": scy,
                                "bar_h": (eff["h"] * bar_frac) if loop is not None else bar_h_def}
                continue
            if opts.get("handle_mount") == "dual_lock":
                # Two symmetric snap-in lock holes: each one receives a plastic handle foot.
                # The pair spans the requested handle width (outer edge to outer edge).
                req_w = h_req["handle_w"] if h_req["handle_w"] is not None else def_w
                req_h = h_req["handle_h"] if h_req["handle_h"] is not None else def_h
                m = _cut_margin(w, h)
                max_group_w = max(4.0, w - 2.0 * m)
                g_w = max(2.0, min(req_w, max_group_w))
                hole_h = max(2.0, min(req_h, h - 2.0 * m, g_w * 0.9))
                hole_w = max(3.0, min(max(hole_h * 1.35, 5.0), g_w * 0.44))
                if g_w < hole_w * 2.05:
                    g_w = min(max_group_w, max(g_w, hole_w * 2.05))
                    hole_w = min(hole_w, g_w * 0.44)
                span = (g_w - hole_w) / 2.0
                dx_req = h_req["handle_x"] or 0.0
                dy_req = -(h_req["handle_y"] or 0.0)
                lo = (m + g_w / 2.0) - w / 2.0
                hi = (w / 2.0 - m - g_w / 2.0)
                dx = max(lo, min(hi, dx_req)) if lo <= hi else 0.0
                my = max(1.0, m) + hole_h / 2.0
                dlo = my - h / 2.0
                dhi = (h / 2.0) - my
                dy = max(dlo, min(dhi, dy_req)) if dlo <= dhi else 0.0
                clamped = (abs(dx - dx_req) > 1e-6 or abs(dy - dy_req) > 1e-6 or
                           abs(g_w - req_w) > 1e-6 or abs(hole_h - req_h) > 1e-6)
                cxg, cyg = bc[0] + dx, bc[1] + dy
                for sgn in (-1.0, 1.0):
                    loop = stadium_loop(cxg + sgn * span, cyg, hole_w, hole_h, n=10)
                    add_hole(fid, loop, "handle_mount")
                eff = {"w": g_w, "h": hole_h, "x": dx, "y": -dy,
                       "clamped": clamped, "margin": m, "max_w": w, "max_h": h}
                h_entries.append((fid, eff))
                dual_info = {"hole_w": hole_w, "hole_h": hole_h, "span": span,
                             "clamped": clamped, "req": {"w": req_w, "h": req_h, "x": dx_req, "y": -dy_req}}
                if clamped:
                    note("Handle mount holes clamped to fit the panel: span %.1f mm, hole %.1f × %.1f mm at offset (%.1f, %.1f) mm — panel-safe with %.1f mm edge margin."
                         % (g_w, hole_w, hole_h, dx, -dy, m))
                continue
            if not h_custom:
                cx, cy = bc
                loop = _fit_loop_in_poly(lambda k, cx=cx, cy=cy, hw=def_w, hh=def_h: stadium_loop(cx, cy, hw * k, hh * k, n=10),
                                         poly, margin=1.5)
                if loop is not None:
                    add_hole(fid, loop, "handle")
                    eff = _measure_loop(loop, bc)
                    eff.update({"clamped": False, "margin": 1.5, "max_w": w, "max_h": h})
                    h_entries.append((fid, eff))
                    if structure == "gable-box":
                        # 2026-12-27 audit: the face label sat at the panel centre = inside the
                        # die-cut finger hole. Move it onto the solid grip band (upper band toward
                        # the handle tip when it is tall enough) and fit the size to that band.
                        _hy = [q[1] for q in loop]
                        _hlo, _hhi = min(_hy), max(_hy)
                        _b_tip, _b_hinge = _hlo - y0, y1 - _hhi
                        if _b_tip >= 6.0 or _b_tip >= _b_hinge:
                            f["label_pos"] = [bc[0], (y0 + _hlo) / 2.0]
                            f["label_band_h"] = _b_tip
                        else:
                            f["label_pos"] = [bc[0], (_hhi + y1) / 2.0]
                            f["label_band_h"] = _b_hinge
            else:
                req_w = h_req["handle_w"] if h_req["handle_w"] is not None else def_w
                req_h = h_req["handle_h"] if h_req["handle_h"] is not None else def_h
                dx = h_req["handle_x"] or 0.0
                dy = -(h_req["handle_y"] or 0.0)
                m = _cut_margin(w, h)
                loop, eff = _fit_box_loop(
                    poly, bc, req_w / 2.0, req_h / 2.0, dx, dy,
                    lambda cx, cy, hw, hh: stadium_loop(cx, cy, 2.0 * hw, 2.0 * hh, n=10), m)
                if loop is not None:
                    add_hole(fid, loop, "handle")
                    _flag_request_clamps(eff, h_req["handle_w"], h_req["handle_h"], h_req["handle_x"], h_req["handle_y"])
                    h_entries.append((fid, eff))
    elif hs == "side_oval":
        targets = []
        if structure == "rsc-shipping-box":
            targets = [("p2", "x"), ("p4", "x")]
        elif structure == "mailer-box":
            targets = [("wl_outer", "y"), ("wr_outer", "y")]
        elif structure == "two-piece-box":
            targets = [("b_left", "y"), ("b_right", "y")]
        elif structure == "display-tray":
            targets = [("left", "y"), ("right", "y")]
        elif structure == "flip-top-box":
            targets = [("left", "y"), ("right", "y")]
        elif structure == "long-carry-mailer":
            targets = [("left", "y"), ("right", "y")]
        for fid, axis in targets:
            f = by_id.get(fid)
            if not f:
                continue
            poly = f["poly"]
            x0, y0, x1, y1 = poly_bbox(poly)
            w, h = x1 - x0, y1 - y0
            cx, cy = poly_centroid(poly)
            bc = (cx, cy)
            if axis == "x":
                rx = max(10.0, min(45.0, w * 0.30))
                ry = max(6.0, min(14.0, h * 0.14))
            else:
                rx = max(6.0, min(14.0, w * 0.30))
                ry = max(10.0, min(45.0, h * 0.30))
            rx = min(rx, w / 2.0 - 5.0)
            ry = min(ry, h / 2.0 - 5.0)
            if rx < 4.0 or ry < 4.0:
                continue
            if not h_custom:
                loop = _fit_loop_in_poly(lambda k, cx=cx, cy=cy, rx=rx, ry=ry: ellipse_loop(cx, cy, rx * k, ry * k, n=20),
                                         poly, margin=2.0)
                if loop is not None:
                    add_hole(fid, loop, "handle")
                    eff = _measure_loop(loop, bc)
                    eff.update({"clamped": False, "margin": 2.0, "max_w": w, "max_h": h})
                    h_entries.append((fid, eff))
            else:
                req_rx = (h_req["handle_w"] / 2.0) if h_req["handle_w"] is not None else rx
                req_ry = (h_req["handle_h"] / 2.0) if h_req["handle_h"] is not None else ry
                dx = h_req["handle_x"] or 0.0
                dy = -(h_req["handle_y"] or 0.0)
                m = _cut_margin(w, h)
                loop, eff = _fit_box_loop(
                    poly, bc, req_rx, req_ry, dx, dy,
                    lambda cx, cy, hw, hh: ellipse_loop(cx, cy, hw, hh, n=24), m)
                if loop is not None:
                    add_hole(fid, loop, "handle")
                    _flag_request_clamps(eff, h_req["handle_w"], h_req["handle_h"], h_req["handle_x"], h_req["handle_y"])
                    h_entries.append((fid, eff))
    if h_entries:
        summarize("handle", h_entries, h_req if h_custom else None, "Handle cutout", hs)
        if structure == "long-carry-mailer" and cut.get("handle"):
            cut["handle"]["mount"] = opts.get("handle_mount") or "slot"
            cut["handle"]["mount_style"] = "pin_slots"
            cut["handle"]["slots"] = 2
            cut["handle"]["slot_face"] = "inner_lid"
            if long_pin is not None:
                cut["handle"]["slot_w"] = r3(long_pin["slot_w"])
                cut["handle"]["slot_h"] = r3(long_pin["slot_h"])
                cut["handle"]["slot_span"] = r3(long_pin["span"])
                cut["handle"]["bar_h"] = r3(long_pin["bar_h"])
                note("Handle mount: 2 small vertical pin slots (%.1f × %.1f mm, %.1f mm centres) on the inner lid — the snap-in handle's two feet lock there and its strap rises up through the outer-lid euro dog-bone cutout (%.1f × %.1f mm)."
                     % (long_pin["slot_w"], long_pin["slot_h"], long_pin["span"], cut["handle"]["w"], cut["handle"]["h"]))
        if dual_info is not None and cut.get("handle"):
            cut["handle"]["mount"] = "dual_lock"
            cut["handle"]["holes"] = len(h_entries) * 2
            cut["handle"]["hole_w"] = r3(dual_info["hole_w"])
            cut["handle"]["hole_h"] = r3(dual_info["hole_h"])
            cut["handle"]["span"] = r3(dual_info["span"])
            note("Handle mount: 2-hole snap-in lock (two %.1f × %.1f mm lock holes, %.1f mm centre span)."
                 % (dual_info["hole_w"], dual_info["hole_h"], dual_info["span"] * 2.0))

    # ---- window_style -------------------------------------------------------
    ws = opts["window_style"]
    w_req = {"window_w": opts.get("window_w"), "window_h": opts.get("window_h"),
             "window_x": opts.get("window_x"), "window_y": opts.get("window_y")}
    w_custom = any(v is not None for v in w_req.values())
    w_entries = []
    if ws != "none" and structure in _WINDOW_FACE:
        fid = _WINDOW_FACE[structure]
        f = by_id.get(fid)
        if f:
            poly = f["poly"]
            x0, y0, x1, y1 = poly_bbox(poly)
            w, h = x1 - x0, y1 - y0
            cx, cy = poly_centroid(poly)
            bc = (cx, cy)
            frac = {"small": 0.36, "medium": 0.5, "large": 0.64}[opts["window_size"]]
            base = frac * min(w, h)
            if not w_custom:
                m0 = max(4.0, min(w, h) * 0.08)
                if ws == "rect":
                    rw = max(16.0, min(w - 2 * m0, base * 1.25))
                    rh = max(12.0, min(h - 2 * m0, base * 0.82))
                    rad = min(rw, rh) * 0.14
                    make = lambda k, cx=cx, cy=cy, rw=rw, rh=rh, rad=rad: rounded_rect(
                        cx - rw * k / 2.0, cy - rh * k / 2.0, cx + rw * k / 2.0, cy + rh * k / 2.0, rad * k, n=5)
                elif ws == "circle":
                    r = max(6.0, base * 0.5)
                    make = lambda k, cx=cx, cy=cy, r=r: ellipse_loop(cx, cy, r * k, r * k, n=24)
                else:  # oval
                    rx = max(8.0, base * 0.62)
                    ry = max(6.0, base * 0.42)
                    make = lambda k, cx=cx, cy=cy, rx=rx, ry=ry: ellipse_loop(cx, cy, rx * k, ry * k, n=24)
                loop = _fit_loop_in_poly(make, poly, margin=3.0)
                if loop is not None:
                    add_hole(fid, loop, "window")
                    eff = _measure_loop(loop, bc)
                    eff.update({"clamped": False, "margin": 3.0, "max_w": w, "max_h": h})
                    w_entries.append((fid, eff))
            else:
                m = _cut_margin(w, h)
                dx = w_req["window_x"] or 0.0
                dy = -(w_req["window_y"] or 0.0)
                if ws == "rect":
                    def_w = max(16.0, min(w - 2 * m, base * 1.25))
                    def_h = max(12.0, min(h - 2 * m, base * 0.82))
                    rw = w_req["window_w"] if w_req["window_w"] is not None else def_w
                    rh = w_req["window_h"] if w_req["window_h"] is not None else def_h
                    loop, eff = _fit_box_loop(
                        poly, bc, rw / 2.0, rh / 2.0, dx, dy,
                        lambda cx, cy, hw, hh: rounded_rect(cx - hw, cy - hh, cx + hw, cy + hh,
                                                            min(hw, hh) * 0.28, n=5), m)
                elif ws == "circle":
                    def_d = 2.0 * max(6.0, base * 0.5)
                    given = [v for v in (w_req["window_w"], w_req["window_h"]) if v is not None]
                    d_req = min(given) if given else def_d
                    max_half = max(0.5, min(w, h) / 2.0 - m)
                    half = max(0.5, min(d_req / 2.0, max_half))
                    loop, eff = _fit_box_loop(
                        poly, bc, half, half, dx, dy,
                        lambda cx, cy, hw, hh: ellipse_loop(cx, cy, hw, hh, n=24), m)
                    if loop is not None:
                        eff["w"] = min(eff["w"], eff["h"])
                        eff["h"] = eff["w"]
                else:  # oval
                    def_rx = max(8.0, base * 0.62)
                    def_ry = max(6.0, base * 0.42)
                    rx = (w_req["window_w"] / 2.0) if w_req["window_w"] is not None else def_rx
                    ry = (w_req["window_h"] / 2.0) if w_req["window_h"] is not None else def_ry
                    loop, eff = _fit_box_loop(
                        poly, bc, rx, ry, dx, dy,
                        lambda cx, cy, hw, hh: ellipse_loop(cx, cy, hw, hh, n=24), m)
                if loop is not None:
                    add_hole(fid, loop, "window")
                    _flag_request_clamps(eff, w_req["window_w"], w_req["window_h"], w_req["window_x"], w_req["window_y"])
                    w_entries.append((fid, eff))
    if w_entries:
        summarize("window", w_entries, w_req if w_custom else None, "Window", ws)

    # ---- thumb_notch --------------------------------------------------------
    if opts["thumb_notch"] == "on":
        def _notch_rect(face, sides):
            x0, y0, x1, y1 = poly_bbox(face["poly"])
            w, h = x1 - x0, y1 - y0
            notches = []
            for side in sides:
                if side in ("top", "bottom"):
                    edge_len, depth, c = w, h, (x0 + x1) / 2.0
                else:
                    edge_len, depth, c = h, w, (y0 + y1) / 2.0
                r = _notch_radius(edge_len, depth)
                if r >= 2.0:
                    notches.append((side, c, r))
            if notches:
                face["poly"] = _rect_with_notches(x0, y0, x1, y1, notches)

        if structure in ("tuck-end-carton", "straight-tuck-end", "auto-lock-bottom", "snap-lock-bottom"):
            if "top_closure" in by_id:
                _notch_rect(by_id["top_closure"], ["top"])
            if "bot_closure" in by_id:
                _notch_rect(by_id["bot_closure"], ["bottom"])
        elif structure == "mailer-box":
            if "lid" in by_id:
                _notch_rect(by_id["lid"], ["top"])
        elif structure == "sleeve-box":
            if "top" in by_id:
                _notch_rect(by_id["top"], ["top", "bottom"])
        elif structure == "drawer-box":
            # finger notch on both open edges of the sleeve top panel (drawer pulled out either way)
            if "l_top" in by_id:
                _notch_rect(by_id["l_top"], ["top", "bottom"])
        elif structure == "two-piece-box":
            for fid, side in (("l_front", "bottom"), ("l_back", "top"), ("l_left", "left"), ("l_right", "right")):
                if fid in by_id:
                    _notch_rect(by_id[fid], [side])
        elif structure == "display-tray":
            if "front" in by_id:
                _notch_rect(by_id["front"], ["bottom"])
        elif structure == "suitcase-box":
            if "front" in by_id:
                _notch_rect(by_id["front"], ["top"])

    # ---- hang_tab -----------------------------------------------------------
    ht = opts["hang_tab"]
    hang_req = {"hang_hole_x": opts.get("hang_hole_x"), "hang_hole_w": opts.get("hang_hole_w")}
    hang_custom = any(v is not None for v in hang_req.values())
    if ht != "none" and structure in _HANG_STRUCTURES and "back" in by_id:
        back = by_id["back"]
        x0, y0, x1, y1 = poly_bbox(back["poly"])
        Lm = x1 - x0
        hw = max(12.0, min(Lm * 0.22, 24.0))
        cx = (x0 + x1) / 2.0
        tab_h = 20.0
        rc = min(5.0, hw * 0.4, tab_h * 0.3)
        pts = [(cx - hw, y0)]
        for k in range(1, 7):
            a = math.pi + (math.pi / 2.0) * k / 6.0
            pts.append((cx - hw + rc + rc * math.cos(a), y0 - tab_h + rc + rc * math.sin(a)))
        for k in range(0, 7):
            a = 1.5 * math.pi + (math.pi / 2.0) * k / 6.0
            pts.append((cx + hw - rc + rc * math.cos(a), y0 - tab_h + rc + rc * math.sin(a)))
        pts.append((cx + hw, y0))
        tab = _f("hang_tab", "HANG TAB", pts, parent="back", hinge=((cx - hw, y0), (cx + hw, y0)), angle=-90.0)
        faces.append(tab)
        by_id["hang_tab"] = tab
        hcy = y0 - tab_h * 0.58
        tbb = poly_bbox(pts)
        tab_cx = (tbb[0] + tbb[2]) / 2.0
        tab_w = tbb[2] - tbb[0]
        loop = None
        eff = None
        if not hang_custom:
            if ht == "round":
                r = max(2.0, min(3.5, tab_h * 0.2, hw * 0.45))
                loop = _fit_loop_in_poly(lambda k: ellipse_loop(cx, hcy, r * k, r * k, n=20), pts, margin=1.5)
            else:  # euro slot
                sw = max(12.0, min(hw * 2.0 - 10.0, 26.0))
                sh = max(5.0, min(8.0, tab_h * 0.36))
                loop = _fit_loop_in_poly(lambda k: stadium_loop(cx, hcy, sw * k, sh * k, n=8), pts, margin=1.5)
            if loop is not None:
                lx0, ly0, lx1, ly1 = poly_bbox(loop)
                eff = {"w": lx1 - lx0, "h": ly1 - ly0, "x": (lx0 + lx1) / 2.0 - tab_cx,
                       "y": -((ly0 + ly1) / 2.0 - hcy), "clamped": False, "margin": 1.5,
                       "max_w": tab_w, "max_h": tab_h}
        else:
            m = _cut_margin(tab_w, tab_h)
            xoff = hang_req["hang_hole_x"] or 0.0
            if ht == "round":
                def_d = 2.0 * max(2.0, min(3.5, tab_h * 0.2, hw * 0.45))
                d_req = hang_req["hang_hole_w"] if hang_req["hang_hole_w"] is not None else def_d
                max_half = max(0.5, min(tab_w, tab_h) / 2.0 - m)
                half = max(0.5, min(d_req / 2.0, max_half))
                cxc, _, ox = _clamp_axis(tab_cx, half, tbb[0], tbb[2], m, xoff)
                cyc, _, oy = _clamp_axis(hcy, half, tbb[1], tbb[3], m, 0.0)
                loop = _fit_loop_in_poly(lambda k: ellipse_loop(cxc, cyc, half * k, half * k, n=20),
                                         pts, margin=min(m, 3.0), min_scale=0.12)
                if loop is not None:
                    lx0, ly0, lx1, ly1 = poly_bbox(loop)
                    eff = {"w": lx1 - lx0, "h": ly1 - ly0, "x": (lx0 + lx1) / 2.0 - tab_cx,
                           "y": -((ly0 + ly1) / 2.0 - hcy),
                           "clamped": bool(ox or oy or abs(d_req / 2.0 - half) > 1e-6 or abs((lx1 - lx0) - 2.0 * half) > 0.05),
                           "margin": m, "max_w": 2.0 * max_half, "max_h": 2.0 * max_half}
                    if hang_req["hang_hole_w"] is not None and abs(eff["w"] - d_req) > 0.05:
                        eff["clamped"] = True
                    if hang_req["hang_hole_x"] is not None and abs(eff["x"] - xoff) > 0.05:
                        eff["clamped"] = True
            else:  # euro slot
                def_sw = max(12.0, min(hw * 2.0 - 10.0, 26.0))
                sw_req = hang_req["hang_hole_w"] if hang_req["hang_hole_w"] is not None else def_sw
                sh = max(2.0, min(8.0, tab_h * 0.36))
                max_sw = max(2.0, tab_w - 2.0 * m)
                sw = max(2.0, min(sw_req, max_sw))
                max_sh = max(1.0, tab_h - 2.0 * m)
                sh = max(1.0, min(sh, max_sh))
                half_w, half_h = sw / 2.0, sh / 2.0
                cxc, _, ox = _clamp_axis(tab_cx, half_w, tbb[0], tbb[2], m, xoff)
                cyc, _, oy = _clamp_axis(hcy, half_h, tbb[1], tbb[3], m, 0.0)
                loop = _fit_loop_in_poly(lambda k: stadium_loop(cxc, cyc, sw * k, sh * k, n=8),
                                         pts, margin=min(m, 3.0), min_scale=0.12)
                if loop is not None:
                    lx0, ly0, lx1, ly1 = poly_bbox(loop)
                    eff = {"w": lx1 - lx0, "h": ly1 - ly0, "x": (lx0 + lx1) / 2.0 - tab_cx,
                           "y": -((ly0 + ly1) / 2.0 - hcy),
                           "clamped": bool(ox or oy or abs(sw - sw_req) > 0.05 or abs((lx1 - lx0) - sw) > 0.05),
                           "margin": m, "max_w": max_sw, "max_h": max_sh}
                    if hang_req["hang_hole_w"] is not None and abs(eff["w"] - sw_req) > 0.05:
                        eff["clamped"] = True
                    if hang_req["hang_hole_x"] is not None and abs(eff["x"] - xoff) > 0.05:
                        eff["clamped"] = True
        if loop is not None:
            add_hole("hang_tab", loop, "hang")
            if eff is not None:
                summarize("hang", [("hang_tab", eff)], hang_req if hang_custom else None,
                          "Hang-tab hole", ht)

    # ---- tear_strip ---------------------------------------------------------
    if opts["tear_strip"] == "on" and structure in _TEAR_STRUCTURES:
        def add_perf(fid, yy, inset=2.5):
            f = by_id.get(fid)
            if not f:
                return
            x0, y0, x1, y1 = poly_bbox(f["poly"])
            if x1 - x0 <= 2 * inset + 2.0:
                return
            res["perf"].append({"points": [[x0 + inset, yy], [x1 - inset, yy]], "face": fid})

        if structure == "mailer-box" and "lid" in by_id:
            x0, y0, x1, y1 = poly_bbox(by_id["lid"]["poly"])
            add_perf("lid", y0 + min(25.0, (y1 - y0) * 0.22))
        elif structure == "rsc-shipping-box" and "p1" in by_id:
            x0, y0, x1, y1 = poly_bbox(by_id["p1"]["poly"])
            add_perf("p1", y0 + (y1 - y0) * 0.20, inset=3.0)
        elif structure == "sleeve-box" and "top" in by_id:
            x0, y0, x1, y1 = poly_bbox(by_id["top"]["poly"])
            add_perf("top", y0 + (y1 - y0) * 0.32)
        elif structure in ("tuck-end-carton", "straight-tuck-end") and "front" in by_id:
            x0, y0, x1, y1 = poly_bbox(by_id["front"]["poly"])
            add_perf("front", y0 + (y1 - y0) * 0.18)

    res["cutouts"] = cut


# --------------------------------------------------------------------------- builders


# --------------------------------------------------------------------------- flap fillets
# Real commercial carry handles, tuck tabs and lid skirts are die-cut with rounded free corners.
# A hinge-attached axis-aligned rectangle gets its two FREE corners (the edge opposite the hinge)
# filleted directly in the face polygon, so the CUT outline (union of face polygons) and the 3D
# face outline share the exact same rounded shoulder.
_FILLET_KW = ("HANDLE", "CARRY", "TUCK", "SKIRT")


def _signed_area2(poly):
    a = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def _round_rect_poly(x0, y0, x1, y1, corners, r, segs=6):
    """Rectangle with selected corners ('tl','tr','br','bl') rounded, clockwise in y-down sheet coords."""
    pts = []

    def arc(cx, cy, a0, a1):
        for i in range(segs + 1):
            a = a0 + (a1 - a0) * i / segs
            pts.append((round(cx + r * math.cos(a), 3), round(cy + r * math.sin(a), 3)))

    # TL
    if "tl" in corners:
        arc(x0 + r, y0 + r, math.pi, 1.5 * math.pi)
    else:
        pts.append((x0, y0))
    # TR
    if "tr" in corners:
        arc(x1 - r, y0 + r, 1.5 * math.pi, 2.0 * math.pi)
    else:
        pts.append((x1, y0))
    # BR
    if "br" in corners:
        arc(x1 - r, y1 - r, 0.0, 0.5 * math.pi)
    else:
        pts.append((x1, y1))
    # BL
    if "bl" in corners:
        arc(x0 + r, y1 - r, 0.5 * math.pi, math.pi)
    else:
        pts.append((x0, y1))
    return pts


def _fillet_hinged_flap(fc):
    """Round the two free corners of a hinge-attached rectangular handle / tuck / skirt flap.

    Returns True when the face was filleted. Only axis-aligned 4-point rectangles qualify, so
    handcrafted curved flaps (mailer tuck, cake carrier handle, hang-tab hook) are left alone.
    """
    poly = fc.get("poly") or []
    hinge = fc.get("hinge")
    if not hinge or len(poly) != 4:
        return False
    lab = (fc.get("label") or "").upper()
    if not any(k in lab for k in _FILLET_KW):
        return False
    xs = sorted({round(p[0], 4) for p in poly})
    ys = sorted({round(p[1], 4) for p in poly})
    if len(xs) != 2 or len(ys) != 2:
        return False
    x0, x1 = xs
    y0, y1 = ys
    (ax, ay), (bx, by) = hinge
    eps = 1e-3
    edges = []
    if abs(ay - y0) < eps and abs(by - y0) < eps:
        edges.append("top")
    if abs(ay - y1) < eps and abs(by - y1) < eps:
        edges.append("bottom")
    if abs(ax - x0) < eps and abs(bx - x0) < eps:
        edges.append("left")
    if abs(ax - x1) < eps and abs(bx - x1) < eps:
        edges.append("right")
    if len(edges) != 1:
        return False
    edge = edges[0]
    if edge in ("top", "bottom"):
        w, h = x1 - x0, y1 - y0
    else:
        w, h = y1 - y0, x1 - x0
    if min(w, h) < 4.0:
        return False
    if "HANDLE" in lab or "CARRY" in lab:
        # carry-handle shoulders: r = clamp(min(h * 0.35, w * 0.08), 8, 18)
        r = max(8.0, min(18.0, min(h * 0.35, w * 0.08)))
    else:
        # tuck tabs / lid skirts: gentler fillet so the tuck still slides inside the wall
        r = max(2.5, min(10.0, min(h * 0.34, w * 0.06)))
    r = min(r, min(w, h) * 0.45)
    if r < 1.0:
        return False
    if edge == "top":
        corners = {"br", "bl"}
    elif edge == "bottom":
        corners = {"tl", "tr"}
    elif edge == "left":
        corners = {"tr", "br"}
    else:
        corners = {"tl", "bl"}
    new_poly = _round_rect_poly(x0, y0, x1, y1, corners, r)
    if (_signed_area2(new_poly) > 0) != (_signed_area2(poly) > 0):
        new_poly.reverse()
    fc["poly"] = new_poly
    fc["fillet_r"] = round(r, 2)
    return True


def _f(fid, label, poly, parent=None, hinge=None, angle=90.0, part="main", **kw):
    d = {
        "id": fid,
        "label": label,
        "poly": [(float(x), float(y)) for x, y in poly],
        "parent": parent,
        "hinge": hinge,
        "angle": float(angle),
        "part": part,
        "print": False,
        "lift": 0.0,
        "small": False,
    }
    d.update(kw)
    return d


def _mirror_faces(faces, cx, prefix_from, prefix_to):
    out = []
    for f in faces:
        g = dict(f)
        g["id"] = prefix_to + f["id"][len(prefix_from):] if f["id"].startswith(prefix_from) else prefix_to + f["id"]
        if f["parent"] and f["parent"].startswith(prefix_from):
            g["parent"] = prefix_to + f["parent"][len(prefix_from):]
        g["poly"] = [(2 * cx - x, y) for x, y in f["poly"]]
        if f["hinge"]:
            (ax, ay), (bx, by) = f["hinge"]
            g["hinge"] = ((2 * cx - ax, ay), (2 * cx - bx, by))
        if f.get("nudge"):
            n = f["nudge"]
            g["nudge"] = (-n[0], n[1], n[2])
        out.append(g)
    return out


def _build_rsc(L, W, H, t, bottom=True):
    sd = _spec.rsc_dims(L, W, H, t)
    Lm, Wm, Hm = sd["long_panel"], sd["short_panel"], sd["body_H"]
    g = sd["glue_tab"]
    fd = sd["flap_depth"]
    half_slot = sd["slot_gap"] / 2.0
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    x5 = x[4] + g
    ch = min(6.0, g * 0.3, Hm * 0.1)
    ids = ["p1", "p2", "p3", "p4"]
    labels = ["FRONT (L)", "SIDE (W)", "BACK (L)", "SIDE (W)"]
    faces = []
    for i in range(4):
        faces.append(_f(ids[i], labels[i], rect(x[i], 0, x[i + 1], Hm), parent=ids[i - 1] if i else None,
                        hinge=((x[i], 0), (x[i], Hm)) if i else None, angle=90.0))
    gap = _layer_gap(t)
    # the glue seam stops 1.5 g short of the wall top/bottom so it never cuts into the folded
    # top/bottom flaps at the corner (they sit 1-2 g inside the wall line)
    tr = max(1.2, gap * 2.0)
    faces.append(_f("glue", "GLUE", [(x[4], tr), (x5, tr + ch), (x5, Hm - ch - tr), (x[4], Hm - tr)],
                    parent="p4", hinge=((x[4], tr), (x[4], Hm - tr)), angle=90.0, small=True,
                    nudge=(0.0, 0.0, t + 0.1)))   # one board thickness inside the front wall
    for i in range(4):
        # FEFCO 0201: every flap is based on W (major = minor = (W − slot_gap) / 2) and real
        # slot gaps (width slot_gap, depth flap_depth) are drawn between neighbouring flaps.
        side_flap = (i % 2 == 1)
        xa = x[i] + half_slot
        xb = x[i + 1] - half_slot
        if xb - xa < 2.0:
            xa, xb = x[i], x[i + 1]
        faces.append(_f("tf%d" % (i + 1), "TOP FLAP", rect(xa, -fd, xb, 0), parent=ids[i],
                        hinge=((xa, 0), (xb, 0)), angle=90.0, small=True,
                        nudge=(0.0, -gap if side_flap else gap, 0.0)))
        if bottom:
            faces.append(_f("bf%d" % (i + 1), "BOTTOM FLAP", rect(xa, Hm, xb, Hm + fd), parent=ids[i],
                            hinge=((xa, Hm), (xb, Hm)), angle=90.0, small=True,
                            nudge=(0.0, gap if side_flap else -gap, 0.0)))
    faces[0]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": []}


def _build_hsc(L, W, H, t):
    """Half-slotted carton (FEFCO 0200): RSC side walls + top flaps only, open bottom."""
    return _build_rsc(L, W, H, t, bottom=False)


def _build_suitcase(L, W, H, t):
    """Carry box with a flat top and a die-cut hand slot formed by two overlapping top halves."""
    Lm, Wm, Hm = L + t, W + t, H + t
    g = min(16.0, max(10.0, 0.18 * Wm))
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    x5 = x[4] + g
    ids = ["front", "side_l", "back", "side_r"]
    labels = ["FRONT", "SIDE", "BACK", "SIDE"]
    faces = []
    for i in range(4):
        faces.append(_f(ids[i], labels[i], rect(x[i], 0, x[i + 1], Hm), parent=ids[i - 1] if i else None,
                        hinge=((x[i], 0), (x[i], Hm)) if i else None, angle=90.0))
    tp = min(4.0, Hm * 0.1)
    faces.append(_f("glue", "GLUE", [(x[4], 0), (x5, tp), (x5 - 3.0, Hm - tp), (x[4], Hm)],
                    parent="side_r", hinge=((x[4], 0), (x[4], Hm)), angle=90.0, small=True,
                    nudge=(0.0, 0.0, _layer_gap(t))))
    gap = _layer_gap(t)
    half = Wm / 2.0
    # top halves: the front one overlaps the back one by 4 mm and sits one layer higher
    faces.append(_f("handle_front", "TOP / HANDLE", rect(x[0], -half - 4.0, x[1], 0), parent="front",
                    hinge=((x[0], 0), (x[1], 0)), angle=90.0, nudge=(0.0, -gap, 0.0)))
    faces.append(_f("handle_back", "TOP / HANDLE", rect(x[2], -half, x[3], 0), parent="back",
                    hinge=((x[2], 0), (x[3], 0)), angle=90.0))
    _add_snap_bottom(faces, x, Hm, Lm, Wm, t)
    faces[0]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": []}


def _tuck_body(L, W, H, t, top_on_front=True):
    """Shared 4-panel glued tube with dust flaps + tuck closure on the front panel top."""
    Lm, Wm, Hm = L + t, W + t, H + t
    g = min(16.0, max(10.0, 0.18 * Wm))
    closure_d = W
    tuck_d = min(15.0, max(8.0, 0.25 * H))
    tuck_w = max(12.0, Lm - 2 * t - 1.5)
    dust_d = min(0.6 * closure_d, 0.48 * Lm)   # opposing dust flaps must never overlap mid-air
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    x5 = x[4] + g
    ids = ["front", "side_l", "back", "side_r"]
    labels = ["FRONT", "SIDE", "BACK", "SIDE"]
    faces = []
    for i in range(4):
        faces.append(_f(ids[i], labels[i], rect(x[i], 0, x[i + 1], Hm), parent=ids[i - 1] if i else None,
                        hinge=((x[i], 0), (x[i], Hm)) if i else None, angle=90.0))
    tp = min(4.0, Hm * 0.1)
    faces.append(_f("glue", "GLUE", [(x[4], 0), (x5, tp), (x5 - 3.0, Hm - tp), (x[4], Hm)],
                    parent="side_r", hinge=((x[4], 0), (x[4], Hm)), angle=90.0, small=True,
                    nudge=(0.0, 0.0, _layer_gap(t))))
    # top closure on front panel
    faces.append(_f("top_closure", "TOP", rect(x[0], -closure_d, x[1], 0), parent="front",
                    hinge=((x[0], 0), (x[1], 0)), angle=90.0))
    tcx0 = x[0] + (Lm - tuck_w) / 2.0
    faces.append(_f("top_tuck", "TUCK", rect(tcx0, -closure_d - tuck_d, tcx0 + tuck_w, -closure_d),
                    parent="top_closure", hinge=((tcx0, -closure_d), (tcx0 + tuck_w, -closure_d)), angle=90.0, small=True))
    # dust flaps on the side panels, top and bottom (tuck just under the top closure)
    gap = _layer_gap(t)
    for pid, xa, xb in (("side_l", x[1], x[2]), ("side_r", x[3], x[4])):
        c = min(dust_d * 0.3, 0.2 * (xb - xa))
        poly = [(xa, 0), (xa, -(dust_d - c)), (xa + c, -dust_d), (xb - c, -dust_d), (xb, -(dust_d - c)), (xb, 0)]
        faces.append(_f("top_dust_" + pid, "DUST", poly, parent=pid, hinge=((xa, 0), (xb, 0)), angle=90.0, small=True,
                        nudge=(0.0, -gap, 0.0)))
    faces[0]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": [], "x": x, "x5": x5, "Lm": Lm, "Wm": Wm, "Hm": Hm,
            "closure_d": closure_d, "tuck_d": tuck_d, "tuck_w": tuck_w, "dust_d": dust_d, "g": g}


def _add_bottom_dust(faces, Wm, Hm, dust_d, x1, x2, x3, x4, gap=0.4):
    for pid, xa, xb in (("side_l", x1, x2), ("side_r", x3, x4)):
        c = min(dust_d * 0.3, 0.2 * (xb - xa))
        poly = [(xa, Hm), (xa, Hm + dust_d - c), (xa + c, Hm + dust_d), (xb - c, Hm + dust_d), (xb, Hm + dust_d - c), (xb, Hm)]
        faces.append(_f("bot_dust_" + pid, "DUST", poly, parent=pid, hinge=((xa, Hm), (xb, Hm)), angle=90.0, small=True,
                        nudge=(0.0, gap, 0.0)))


def _add_top_dust(faces, Hm, dust_d, x1, x2, x3, x4, gap=0.4):
    for pid, xa, xb in (("side_l", x1, x2), ("side_r", x3, x4)):
        c = min(dust_d * 0.3, 0.2 * (xb - xa))
        poly = [(xa, 0), (xa, -(dust_d - c)), (xa + c, -dust_d), (xb - c, -dust_d), (xb, -(dust_d - c)), (xb, 0)]
        faces.append(_f("top_dust_" + pid, "DUST", poly, parent=pid, hinge=((xa, 0), (xb, 0)), angle=90.0, small=True,
                        nudge=(0.0, -gap, 0.0)))


def _build_ste(L, W, H, t):
    """ECMA A20.20.03.03 straight tuck end — spec §2.3 single-source geometry."""
    sd = _spec.ste_dims(L, W, H, t)
    Lm, Wm, Hm = sd["score_L"], sd["score_W"], sd["body_H"]
    g = sd["glue_tab"]
    closure_d, tuck_w, tuck_d, dust_d = sd["closure_d"], sd["tuck_w"], sd["tuck_d"], sd["dust_depth"]
    x = [0.0, Lm, Lm + Wm, 2 * Lm + Wm, 2 * Lm + 2 * Wm]
    x5 = x[4] + g
    ids = ["front", "side_l", "back", "side_r"]
    labels = ["FRONT", "SIDE", "BACK", "SIDE"]
    faces = []
    for i in range(4):
        faces.append(_f(ids[i], labels[i], rect(x[i], 0, x[i + 1], Hm), parent=ids[i - 1] if i else None,
                        hinge=((x[i], 0), (x[i], Hm)) if i else None, angle=90.0))
    tp = min(4.0, Hm * 0.1)
    faces.append(_f("glue", "GLUE", [(x[4], 0), (x5, tp), (x5 - 3.0, Hm - tp), (x[4], Hm)],
                    parent="side_r", hinge=((x[4], 0), (x[4], Hm)), angle=90.0, small=True,
                    nudge=(0.0, 0.0, _layer_gap(t))))
    # both closures hinge on the front panel (top and bottom tucks from the front)
    faces.append(_f("top_closure", "TOP", rect(x[0], -closure_d, x[1], 0), parent="front",
                    hinge=((x[0], 0), (x[1], 0)), angle=90.0))
    tcx0 = x[0] + (Lm - tuck_w) / 2.0
    faces.append(_f("top_tuck", "TUCK", rect(tcx0, -closure_d - tuck_d, tcx0 + tuck_w, -closure_d),
                    parent="top_closure", hinge=((tcx0, -closure_d), (tcx0 + tuck_w, -closure_d)), angle=90.0, small=True))
    faces.append(_f("bot_closure", "BOTTOM", rect(x[0], Hm, x[1], Hm + closure_d), parent="front",
                    hinge=((x[0], Hm), (x[1], Hm)), angle=90.0))
    btx0 = x[0] + (Lm - tuck_w) / 2.0
    faces.append(_f("bot_tuck", "TUCK", rect(btx0, Hm + closure_d, btx0 + tuck_w, Hm + closure_d + tuck_d),
                    parent="bot_closure", hinge=((btx0, Hm + closure_d), (btx0 + tuck_w, Hm + closure_d)), angle=90.0, small=True))
    gap = _layer_gap(t)
    _add_top_dust(faces, Hm, dust_d, x[1], x[2], x[3], x[4], gap=gap)
    _add_bottom_dust(faces, Wm, Hm, dust_d, x[1], x[2], x[3], x[4], gap=gap)
    faces[0]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": []}


def _notch_poly(xa, xb, y0, depth, rn, chm, y_edge):
    """Major flap with a half-moon notch cut into its outer edge."""
    cx = (xa + xb) / 2.0
    pts = [(xa, y0), (xa, y_edge - chm), (xa + chm, y_edge)]
    for k in range(1, 9):
        a = math.pi - math.pi * k / 9.0 * 1.0
        # from left (180deg) to right (0deg) through the top (90deg): y decreases
        pts.append((cx + rn * math.cos(a), y_edge - rn * math.sin(a)))
    pts += [(xb - chm, y_edge), (xb, y_edge - chm), (xb, y0)]
    return pts


def _tongue_poly(xa, xb, y0, depth, cx, tw, th, r, y_edge):
    """Major flap with a rounded locking tongue protruding from its outer edge."""
    t0 = cx - tw / 2.0
    t1 = cx + tw / 2.0
    pts = [(xa, y0), (xa, y_edge - min(4.0, depth * 0.12)), (xa + min(4.0, depth * 0.12), y_edge)]
    pts += [(t0, y_edge), (t0, y_edge + th - r)]
    for k in range(1, 5):
        a = math.pi + (math.pi / 2.0) * k / 4.0
        pts.append((t0 + r + r * math.cos(a), y_edge + th - r + r * math.sin(a)))
    for k in range(0, 5):
        a = -math.pi / 2.0 + (math.pi / 2.0) * k / 4.0
        pts.append((t1 - r + r * math.cos(a), y_edge + th - r + r * math.sin(a)))
    pts += [(t1, y_edge), (xb - min(4.0, depth * 0.12), y_edge), (xb, y_edge - min(4.0, depth * 0.12)), (xb, y0)]
    return pts


def _build_tuck(L, W, H, t, reverse=True):
    b = _tuck_body(L, W, H, t)
    faces = b["faces"]
    x, Hm, Lm, Wm, closure_d, tuck_d, tuck_w = b["x"], b["Hm"], b["Lm"], b["Wm"], b["closure_d"], b["tuck_d"], b["tuck_w"]
    dust_d = b["dust_d"]
    # bottom closure: reverse -> on back panel, straight -> on front panel
    if reverse:
        bpid, bxa = "back", x[2]
    else:
        bpid, bxa = "front", x[0]
    faces.append(_f("bot_closure", "BOTTOM", rect(bxa, Hm, bxa + Lm, Hm + closure_d), parent=bpid,
                    hinge=((bxa, Hm), (bxa + Lm, Hm)), angle=90.0))
    btx0 = bxa + (Lm - tuck_w) / 2.0
    faces.append(_f("bot_tuck", "TUCK", rect(btx0, Hm + closure_d, btx0 + tuck_w, Hm + closure_d + tuck_d),
                    parent="bot_closure", hinge=((btx0, Hm + closure_d), (btx0 + tuck_w, Hm + closure_d)), angle=90.0, small=True))
    _add_bottom_dust(faces, Wm, Hm, dust_d, x[1], x[2], x[3], x[4], gap=_layer_gap(t))
    return {"faces": faces, "holes": [], "extra_folds": []}


def _add_snap_bottom(faces, x, Hm, Lm, Wm, t, lift_base=0.0):
    """1-2-3 snap-lock bottom: tapered side flaps, notched back flap, tongued front flap."""
    ds = 0.5 * Wm
    taper = min(0.18 * Wm, ds * 0.5)
    overlap = min(16.0, max(8.0, 0.15 * Wm))
    d2 = (2.0 / 3.0) * Wm
    d3 = (2.0 / 3.0) * Wm + overlap
    rn = min(12.0, max(5.0, 0.12 * Lm))
    chm = min(4.0, 0.1 * Wm)
    cx_f = (x[0] + x[1]) / 2.0
    cx_b = (x[2] + x[3]) / 2.0
    # side flaps (step 1) — labelled "1" like steps 2 and 3 (2026-12-26 audit: the "1" label
    # was suppressed by small=True while "2" and "3" were printed)
    for pid, xa, xb in (("side_l", x[1], x[2]), ("side_r", x[3], x[4])):
        poly = [(xa, Hm), (xa + taper, Hm + ds), (xb - taper, Hm + ds), (xb, Hm)]
        faces.append(_f("bot_side_" + pid, "1", poly, parent=pid, hinge=((xa, Hm), (xb, Hm)), angle=90.0,
                        lift=lift_base + 0.3))
    # back flap (step 2)
    bpoly = _notch_poly(x[2], x[3], Hm, d2, rn, chm, Hm + d2)
    faces.append(_f("bot_back", "2", bpoly, parent="back", hinge=((x[2], Hm), (x[3], Hm)), angle=90.0, lift=lift_base + 0.6))
    # front flap (step 3)
    tw = min(44.0, max(16.0, 0.3 * Lm))
    th = overlap + 3.0
    r = min(th, tw / 2.0) * 0.5
    fpoly = _tongue_poly(x[0], x[1], Hm, d3, cx_f, tw, th, r, Hm + d3)
    faces.append(_f("bot_front", "3", fpoly, parent="front", hinge=((x[0], Hm), (x[1], Hm)), angle=90.0, lift=lift_base + 0.9))


def _build_snap_lock(L, W, H, t):
    b = _tuck_body(L, W, H, t)
    faces = b["faces"]
    _add_snap_bottom(faces, b["x"], b["Hm"], b["Lm"], b["Wm"], t)
    return {"faces": faces, "holes": [], "extra_folds": []}


def _build_auto_lock(L, W, H, t):
    b = _tuck_body(L, W, H, t)
    faces = b["faces"]
    x, Hm, Lm, Wm = b["x"], b["Hm"], b["Lm"], b["Wm"]
    ds = 0.5 * Wm
    overlap = min(18.0, max(8.0, 0.16 * Wm))
    dm = ds + overlap
    chm = min(4.0, dm * 0.12)
    rn = min(12.0, max(5.0, 0.14 * Lm))
    rt = rn + 2.0
    gap = _layer_gap(t)
    # ECMA A60.20.00.03 crash-lock (auto-lock) bottom.  Each side flap is split by the 45° diagonal
    # crease into two hinged faces (2026-12-26 audit: the crease used to be a 2D-only line, so
    # 2D and 3D disagreed):
    #   * SIDE LOCK — the lock panel (trapezoid hinged on the panel's bottom edge, folds 90°),
    #   * WEB — the corner triangle beyond the diagonal, hinged on the diagonal crease and
    #     folded 180° back onto the lock panel (the crash-lock glue web that is bonded under
    #     the adjacent major flap at the factory).
    for pid, xa, xb, corner in (("side_l", x[1], x[2], x[1]), ("side_r", x[3], x[4], x[3])):
        main_poly = [(corner, Hm), (xb, Hm), (xb, Hm + ds), (corner + ds, Hm + ds)]
        faces.append(_f("bot_side_" + pid, "SIDE LOCK", main_poly, parent=pid,
                        hinge=((corner, Hm), (xb, Hm)), angle=90.0, small=True,
                        nudge=(0.0, 2.0 * gap, 0.0)))
        web_poly = [(corner, Hm), (corner, Hm + ds), (corner + ds, Hm + ds)]
        faces.append(_f("bot_side_" + pid + "_web", "WEB", web_poly, parent="bot_side_" + pid,
                        hinge=((corner, Hm), (corner + ds, Hm + ds)), angle=180.0, small=True,
                        lift=0.0, nudge=(0.0, 3.0 * gap, 0.0)))
    # back major lock flap with half-moon notch
    bpoly = _notch_poly(x[2], x[3], Hm, dm, rn, chm, Hm + dm)
    faces.append(_f("bot_back", "LOCK (BACK)", bpoly, parent="back", hinge=((x[2], Hm), (x[3], Hm)), angle=90.0))
    # front major lock flap with semicircular tongue
    cx = (x[0] + x[1]) / 2.0
    yedge = Hm + dm
    fpoly = [(x[0], Hm), (x[0], yedge - chm), (x[0] + chm, yedge)]
    for k in range(1, 12):
        a = math.pi - math.pi * k / 12.0
        fpoly.append((cx + rt * math.cos(a), yedge + rt * math.sin(a)))
    fpoly += [(x[1] - chm, yedge), (x[1], yedge - chm), (x[1], Hm)]
    faces.append(_f("bot_front", "LOCK (FRONT)", fpoly, parent="front", hinge=((x[0], Hm), (x[1], Hm)), angle=90.0,
                    nudge=(0.0, gap, 0.0)))
    return {"faces": faces, "holes": [], "extra_folds": []}


def _flip_top_dims(L, W, H, t):
    """FEFCO 0426 single-blank dimensions (mid-surface, mm).

    Closing-arc rule: the lid, its lid ears and the front tuck all rotate about the back-wall
    top hinge line, so every point of them sweeps a circle of radius r about that line.  The
    inner front panel sits D = Wm - roll_w - 1 mm from the hinge; keeping every sweep radius
    <= D means the closing lid never cuts the front wall or the inner front panel.
    """
    Lm, Wm, Hm = L + t, W + t, H + t
    gap = _layer_gap(t)
    roll_w = t + gap                       # double front wall: outer wall plane -> inner panel plane
    D = Wm - roll_w - 1.0                  # max closing-arc radius (1 mm inside the inner front panel)
    tl = max(8.0, min(16.0, 0.18 * Hm))    # lock tongue length
    # inner front panel height: its folded tongue sweeps a quarter arc of radius
    # sqrt(Hin^2 + tl^2) about the panel hinge, so keep that radius <= Hm - gap - 1 (the
    # tongue tip never dips into the base plane); the tongue then rests just above the base
    # over its slot at z = Hm - Hin.
    Hin = max(8.0, math.sqrt(max(0.0, (Hm - gap - 1.0) ** 2 - tl ** 2)))
    # the inner front panel folds down from the top hinge; while it swings horizontal it must
    # not reach past the back wall: Hin <= Wm - roll_w - tl - 1.5 (only binds for tall boxes,
    # H > ~0.85 W — flagged in production_spec.dimension_warnings)
    Hin = max(8.0, min(Hin, Wm - roll_w - tl - 1.5))
    # the closed tuck tip (z = Hm - tuck_d) must stay above the folded lock tongues (z = Hm - Hin)
    tuck_d = max(6.0, min(Hin - 1.0, 35.0, 0.90 * D))
    lid_d = math.sqrt(max(0.0, D * D - tuck_d * tuck_d))
    return {"Lm": Lm, "Wm": Wm, "Hm": Hm, "gap": gap, "roll_w": roll_w, "D": D,
            "lid_d": lid_d, "tuck_d": tuck_d, "tongue_len": tl, "Hin": Hin}


def _build_flip_top(L, W, H, t):
    """FEFCO 0426 — tray with double self-locking front wall and hinged lid (no glue).

    Single blank (FEFCO 12th ed. plate 0426 / boxblanks-checked 0426 construction):
      * base + back wall + lid hinged on the back wall, with two LID EARS on the lid sides
        (rounded/chamfered, drop inside the end walls) and a rounded FRONT TUCK on the lid's
        front edge that slides down behind the front wall.
      * FRONT WALL hinged on the base front edge, then a ROLL strip and an INNER FRONT panel
        that folds back down inside it — the double front wall — whose bottom edge carries 3
        LOCK TONGUES that lock through 3 slots cut in the base near the front edge.
      * LEFT / RIGHT end walls hinged on the base sides, each with two CORNER EARS: the back ear
        folds inside the back wall, the front ear is trapped inside the double front wall.
    Nothing is glued: every joint is a fold / tuck / lock.
    """
    fd = _flip_top_dims(L, W, H, t)
    Lm, Wm, Hm, gap = fd["Lm"], fd["Wm"], fd["Hm"], fd["gap"]
    roll_w, lid_d, tuck_d, Hin = fd["roll_w"], fd["lid_d"], fd["tuck_d"], fd["Hin"]
    tl, D = fd["tongue_len"], fd["D"]
    faces = []
    # ---- base / back wall / lid / front tuck -------------------------------------------
    faces.append(_f("base", "BASE", rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", rect(0, -Hm, Lm, 0), parent="base",
                    hinge=((0, 0), (Lm, 0)), angle=90.0))
    y_lid_bot = -Hm                    # hinge line back wall -> lid (flat y)
    y_lid_top = -Hm - lid_d            # lid front edge (hinge to the front tuck)
    faces.append(_f("lid", "LID", rect(0, y_lid_top, Lm, y_lid_bot), parent="back",
                    hinge=((0, y_lid_bot), (Lm, y_lid_bot)), angle=90.0, print=True))
    faces.append(_f("front_tuck", "FRONT TUCK", rect(0, y_lid_top - tuck_d, Lm, y_lid_top),
                    parent="lid", hinge=((0, y_lid_top), (Lm, y_lid_top)), angle=90.0, small=True))
    # ---- lid ears: drop inside the end walls (hinged on the lid's left / right edges) ----
    el = min(Hm - gap, 0.8 * Wm)
    ch = 0.0
    y_a = gap + 1.5                                   # distance from the lid hinge (back) edge
    y_b = min(lid_d - 1.0, 0.0)
    for _ in range(8):
        el = max(6.0, el)
        ch = min(el * 0.25, 10.0)
        y_b = min(lid_d - 1.0, ch + math.sqrt(max(0.0, D * D - el ** 2)))
        if y_b - y_a >= 12.0 or el <= 6.0:
            break
        el = el * 0.8
    if y_b - y_a > 2.0:
        Ya = -Hm - y_a
        Yb = -Hm - y_b
        faces.append(_f("lid_ear_l", "LID EAR",
                        [(0, Yb), (-el, Yb + ch), (-el, Ya - ch), (0, Ya)], parent="lid",
                        hinge=((0, Yb), (0, Ya)), angle=90.0, small=True, nudge=(gap, 0.0, 0.0)))
        faces.append(_f("lid_ear_r", "LID EAR",
                        [(Lm, Yb), (Lm + el, Yb + ch), (Lm + el, Ya - ch), (Lm, Ya)], parent="lid",
                        hinge=((Lm, Yb), (Lm, Ya)), angle=90.0, small=True, nudge=(-gap, 0.0, 0.0)))
    # ---- front wall + roll + inner front panel (double wall) + lock tongues -------------
    y_fw_top = Wm + Hm
    faces.append(_f("front", "FRONT WALL", rect(0, Wm, Lm, y_fw_top), parent="base",
                    hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("front_roll", "ROLL", rect(0, y_fw_top, Lm, y_fw_top + roll_w), parent="front",
                    hinge=((0, y_fw_top), (Lm, y_fw_top)), angle=90.0, small=True))
    y_in_top = y_fw_top + roll_w
    y_in_bot = y_in_top + Hin
    faces.append(_f("front_inside", "INNER FRONT", rect(0, y_in_top, Lm, y_in_bot),
                    parent="front_roll", hinge=((0, y_in_top), (Lm, y_in_top)), angle=90.0))
    # 3 lock tongues on the inner panel bottom edge + 3 matching slots in the base
    tw = max(12.0, min(0.12 * Lm, 46.0))
    holes = []
    for fx in (0.25, 0.50, 0.75):
        txc = fx * Lm
        # 0.01 mm rounding keeps tongue-edge coordinates off the 0.0005 rounding ties that the
        # union-outline endpoint keys (round to 3 decimals) can disagree on
        tx0, tx1 = round(txc - tw / 2.0, 2), round(txc + tw / 2.0, 2)
        tx0 = max(2.0, tx0)
        tx1 = min(Lm - 2.0, tx1)
        _r = min(3.0, tl * 0.35)
        _tp = [(tx0, y_in_bot), (tx1, y_in_bot), (tx1, y_in_bot + tl - _r)]
        for _k in range(1, 4):
            _a = (math.pi / 2.0) * _k / 3.0
            _tp.append((tx1 - _r + _r * math.cos(_a), y_in_bot + tl - _r + _r * math.sin(_a)))
        _tp.append((tx0 + _r, y_in_bot + tl))
        for _k in range(1, 4):
            _a = math.pi / 2.0 + (math.pi / 2.0) * _k / 3.0
            _tp.append((tx0 + _r + _r * math.cos(_a), y_in_bot + tl - _r + _r * math.sin(_a)))
        faces.append(_f("tongue_%d" % int(fx * 100), "LOCK TONGUE", _tp,
                        parent="front_inside", hinge=((tx0, y_in_bot), (tx1, y_in_bot)),
                        angle=-90.0, small=True))
        # slot cut in the base under the folded tongue footprint (the tongue folds flat just
        # above the base, pointing inward from the inner-front-panel plane y = Wm - roll_w)
        hx0, hx1 = max(1.0, tx0 - 0.75), min(Lm - 1.0, tx1 + 0.75)
        hy0, hy1 = Wm - roll_w - tl + 0.75, Wm - roll_w - 0.75
        if hy1 - hy0 >= 2.0:
            holes.append({"points": rounded_rect(hx0, hy0, hx1, hy1, 0.8, n=2),
                          "face": "base", "kind": "slot"})
    # ---- end walls + corner ears ---------------------------------------------------------
    be_len = max(8.0, min(Hm, Lm / 2.0 - 3.0 * gap))
    fe_len = max(8.0, min(1.5 * Hm, Lm / 2.0 - 3.0))
    fe_short = max(6.0, fe_len - 0.5 * Hm)
    chf = min(0.15 * Hm, max(3.0, fe_len - fe_short))
    for side, xa, xb, sgn, hx in (("left", -Hm, 0.0, 1.0, 0.0), ("right", Lm, Lm + Hm, -1.0, Lm)):
        faces.append(_f(side, "SIDE WALL", rect(xa, 0, xb, Wm), parent="base",
                        hinge=((hx, 0), (hx, Wm)), angle=90.0))
        # back ear (folds inside the back wall, plane y = +gap)
        faces.append(_f("ear_b_" + side, "CORNER EAR",
                        [(xa, 0), (xb, 0), (xb, -be_len), (xa, -be_len)], parent=side,
                        hinge=((xa, 0), (xb, 0)), angle=90.0, small=True, nudge=(0.0, -gap, 0.0)))
        # front ear (trapped inside the double front wall, plane y = Wm - roll_w / 2);
        # chamfered at the bottom-far corner: shorter near the base, full length toward the rim
        if side == "left":
            poly = [(xa, Wm), (xb, Wm), (xb, Wm + fe_short),
                    (xb - chf, Wm + fe_len), (xa, Wm + fe_len)]
        else:
            poly = [(xa, Wm), (xb, Wm), (xb, Wm + fe_len),
                    (xa + chf, Wm + fe_len), (xa, Wm + fe_short)]
        faces.append(_f("ear_f_" + side, "CORNER EAR", poly, parent=side,
                        hinge=((xa, Wm), (xb, Wm)), angle=90.0, small=True,
                        nudge=(0.0, roll_w / 2.0, 0.0)))
    return {"faces": faces, "holes": holes, "extra_folds": [], "flip_top": fd}


def _tube_faces(L, W, H, t, part, prefix, labels=("BOTTOM", "SIDE", "TOP", "SIDE")):
    """Open-ended 4-panel sleeve tube (panels strung along flat x, tube axis along flat y)."""
    Wm, Hm, Lm = W + t, H + t, L + t
    g = min(16.0, max(10.0, 0.12 * Lm))
    x = [0.0, Wm, Wm + Hm, 2 * Wm + Hm, 2 * Wm + 2 * Hm]
    x5 = x[4] + g
    ids = [prefix + "bottom", prefix + "side_a", prefix + "top", prefix + "side_b"]
    faces = []
    for i in range(4):
        faces.append(_f(ids[i], labels[i], rect(x[i], 0, x[i + 1], Lm), parent=ids[i - 1] if i else None,
                        hinge=((x[i], 0), (x[i], Lm)) if i else None, angle=90.0, part=part))
    tp = min(4.0, Lm * 0.06)
    # 2026-12-28 promotion audit (FEFCO 0503 sleeve-box / FEFCO 0300 drawer-box sleeve): the glue
    # seam used to fold LAST (0.90–1.00), hanging below the bottom panel and swinging up through
    # it at 96–99.8 %.  It is now a pre-broken seam (fold_choreo: sleeve glue 0.00–0.10, drawer
    # l_glue 0.00–0.10) that folds inward while the tube is still flat and is carried round by
    # the closing wall; the board-thickness lift (along −normal, i.e. outward) lets the tab slip
    # under the bottom edge and seat flush on the outer face of the bottom panel (mid-surface at
    # −t/2) instead of cutting through it — 0 penetrations on the 0.005 fold grid for all presets
    # × fc300/fc350/fc400/e-flute (0.001 grid also clean).
    faces.append(_f(prefix + "glue", "GLUE", [(x[4], 0), (x5, tp), (x5 - 3.0, Lm - tp), (x[4], Lm)],
                    parent=ids[3], hinge=((x[4], 0), (x[4], Lm)), angle=90.0, small=True, part=part,
                    nudge=(0.0, 0.0, _layer_gap(t)), lift=t))
    faces[2]["print"] = True
    return faces


def _build_sleeve(L, W, H, t):
    faces = _tube_faces(L, W, H, t, "main", "")
    return {"faces": faces, "holes": [], "extra_folds": []}


def _build_drawer(L, W, H, t):
    """Matchbox / slide drawer: inner tray + outer sleeve, assembled one inside the other."""
    clr = 1.2
    wb = H + t
    bfaces, bgeo = _tray_faces(wb, wb, L, W, H, t, "base", 90.0, "b_")
    bminx, bminy, bmaxx, bmaxy = _faces_bbox(bfaces)
    Ls = W + t + 2 * clr      # sleeve tube axis (flat y) wraps the tray's W side
    Ws = L + t + 2 * clr      # sleeve inner width (flat x) wraps the tray's L side
    Hs = H + t + 2 * clr      # sleeve inner height wraps the tray walls
    sfaces = _tube_faces(Ls, Ws, Hs, t, "lid", "l_", labels=("SLEEVE BOTTOM", "SLEEVE SIDE", "SLEEVE TOP", "SLEEVE SIDE"))
    sminx, sminy, smaxx, smaxy = _faces_bbox(sfaces)
    gap = max(22.0, min(46.0, 0.08 * (bmaxx - bminx)))
    dx = bmaxx + gap - sminx
    dy = bminy - sminy
    for f in sfaces:
        f["poly"] = [(x + dx, y + dy) for x, y in f["poly"]]
        if f["hinge"]:
            (ax, ay), (bx, by) = f["hinge"]
            f["hinge"] = ((ax + dx, ay + dy), (bx + dx, by + dy))
    for f in bfaces:
        if f["id"] == "b_front":
            f["print"] = True
    # 2026-12-27 audit: the sleeve used to slide diagonally in from its flat tile and clipped the
    # tray walls at 90-95 % (55-86 mm). A tube sleeve can only take the tray through its OPEN END,
    # so the finished sleeve now backs off behind the tray (+y), shifts over in x, then slides
    # straight along its tube axis over the tray (inner clearance 0.75 mm/side, 1.45 mm on top).
    _bx, _by = poly_centroid(bfaces[0]["poly"])
    _sx, _sy = poly_centroid(sfaces[0]["poly"])
    _ox, _oy = _bx - _sx, (-_by) - (-_sy)
    _ypark = round(max(0.0, -_oy) + 0.55 * (W + t + 2 * clr) + 12.0, 3)
    parts_meta = [
        {"id": "base", "root": "b_base", "assembled": [0.0, 0.0, round(_layer_gap(t) + 0.5, 3)]},
        {"id": "lid", "root": "l_bottom", "assembled": None, "z_lift": 0.0,
         "waypoints": [[0.0, _ypark, 0.0], [round(_ox, 3), _ypark, 0.0]],
         "fs": 0.58, "fe": 0.96},
    ]
    return {"faces": bfaces + sfaces, "holes": [], "extra_folds": [], "model_parts": parts_meta,
            "part_labels": {"lid": "SLEEVE"}}



def _tray_faces(x0, y0, Li, Wi, h_in, t, part, sign, prefix):
    Lm, Wm, wall_h = Li + t, Wi + t, h_in + t
    faces = []
    base_id = prefix + "base"
    faces.append(_f(base_id, "BASE PANEL", rect(x0, y0, x0 + Lm, y0 + Wm), part=part, angle=sign))
    faces.append(_f(prefix + "back", "BACK WALL", rect(x0, y0 - wall_h, x0 + Lm, y0), parent=base_id, part=part,
                    hinge=((x0, y0), (x0 + Lm, y0)), angle=sign))
    faces.append(_f(prefix + "front", "FRONT WALL", rect(x0, y0 + Wm, x0 + Lm, y0 + Wm + wall_h), parent=base_id,
                    part=part, hinge=((x0, y0 + Wm), (x0 + Lm, y0 + Wm)), angle=sign))
    faces.append(_f(prefix + "left", "SIDE WALL", rect(x0 - wall_h, y0, x0, y0 + Wm), parent=base_id, part=part,
                    hinge=((x0, y0), (x0, y0 + Wm)), angle=sign))
    faces.append(_f(prefix + "right", "SIDE WALL", rect(x0 + Lm, y0, x0 + Lm + wall_h, y0 + Wm), parent=base_id,
                    part=part, hinge=((x0 + Lm, y0), (x0 + Lm, y0 + Wm)), angle=sign))
    tw = min(22.0, max(8.0, 0.4 * wall_h))
    ch = min(4.0, tw * 0.3)
    gap = _layer_gap(t)
    # tabs on left wall top/bottom ends (locked just inside the front/back walls)
    faces.append(_f(prefix + "tab_lt", "GLUE TAB", [(x0 - wall_h, y0), (x0 - wall_h, y0 - tw + ch), (x0 - wall_h + ch, y0 - tw),
                                                 (x0 - ch, y0 - tw), (x0, y0)], parent=prefix + "left", part=part,
                    hinge=((x0 - wall_h, y0), (x0, y0)), angle=sign, small=True, nudge=(0.0, -gap, 0.0)))
    faces.append(_f(prefix + "tab_lb", "GLUE TAB", [(x0 - wall_h, y0 + Wm), (x0 - wall_h, y0 + Wm + tw - ch),
                                                 (x0 - wall_h + ch, y0 + Wm + tw), (x0 - ch, y0 + Wm + tw), (x0, y0 + Wm)],
                    parent=prefix + "left", part=part, hinge=((x0 - wall_h, y0 + Wm), (x0, y0 + Wm)), angle=sign, small=True,
                    nudge=(0.0, gap, 0.0)))
    faces.append(_f(prefix + "tab_rt", "GLUE TAB", [(x0 + Lm + wall_h, y0), (x0 + Lm + wall_h, y0 - tw + ch),
                                                 (x0 + Lm + wall_h - ch, y0 - tw), (x0 + Lm + ch, y0 - tw), (x0 + Lm, y0)],
                    parent=prefix + "right", part=part, hinge=((x0 + Lm, y0), (x0 + Lm + wall_h, y0)), angle=sign, small=True,
                    nudge=(0.0, -gap, 0.0)))
    faces.append(_f(prefix + "tab_rb", "GLUE TAB", [(x0 + Lm + wall_h, y0 + Wm), (x0 + Lm + wall_h, y0 + Wm + tw - ch),
                                                 (x0 + Lm + wall_h - ch, y0 + Wm + tw), (x0 + Lm + ch, y0 + Wm + tw), (x0 + Lm, y0 + Wm)],
                    parent=prefix + "right", part=part, hinge=((x0 + Lm, y0 + Wm), (x0 + Lm + wall_h, y0 + Wm)), angle=sign, small=True,
                    nudge=(0.0, gap, 0.0)))
    return faces, (x0, y0, Lm, Wm, wall_h)


def _build_two_piece(L, W, H, t, lid_mode="full"):
    clr = 0.8
    # FEFCO 0300 is a FULL telescope box: the lid skirt runs the whole base height and its edge
    # lands level with the base bottom (Hl = H + clr -> skirt depth H + clr + t from the lid panel
    # down to z = 0).  The old builder always used a half-depth skirt, which is NOT a 0300 full
    # telescope lid.  lid_mode="half" / "three_quarter" keep the partial skirt as an explicit,
    # honestly-labelled option.
    if lid_mode == "full":
        Hl = round(max(8.0, H + clr), 1)
    elif lid_mode == "three_quarter":
        Hl = round(max(8.0, min(H * 0.75, 60.0)), 1)
    else:
        lid_mode = "half"
        Hl = round(max(8.0, min(H * 0.5, 60.0)), 1)
    # base tray in local coords (x0 = wall_h so minx = 0)
    wb = H + t
    bfaces, bgeo = _tray_faces(wb, wb, L, W, H, t, "base", 90.0, "b_")
    bminx, bminy, bmaxx, bmaxy = _faces_bbox(bfaces)
    # lid
    Li = L + 2 * t + clr
    Wi = W + 2 * t + clr
    wl = Hl + t
    lfaces, lgeo = _tray_faces(wl, wl, Li, Wi, Hl, t, "lid", -90.0, "l_")
    lminx, lminy, lmaxx, lmaxy = _faces_bbox(lfaces)
    dx = (bmaxx - bminx) + max(22.0, min(46.0, 0.08 * (bmaxx - bminx))) - lminx
    dy = bminy - lminy
    for f in lfaces:
        f["poly"] = [(x + dx, y + dy) for x, y in f["poly"]]
        if f["hinge"]:
            (ax, ay), (bx, by) = f["hinge"]
            f["hinge"] = ((ax + dx, ay + dy), (bx + dx, by + dy))
    _lid_lab = {"BASE PANEL": "LID PANEL", "BACK WALL": "LID BACK WALL",
                "FRONT WALL": "LID FRONT WALL", "SIDE WALL": "LID SIDE WALL"}
    for f in lfaces:
        f["label"] = _lid_lab.get(f["label"], f["label"])
        if f["id"] == "l_base":
            f["print"] = True
    for f in bfaces:
        if f["id"] == "b_front":
            f["print"] = True
    faces = bfaces + lfaces
    # 2026-12-27 audit: the lid used to slide diagonally in from the side while its own walls
    # were still folding (13 penetrations at 70 %, 5 at 85 %). Both trays now fold first, then
    # the folded lid lifts straight up at its flat tile, hovers over the base and drops straight
    # down (multi-stage waypoints): no sweep through a wall at any slider position.
    bx, by = poly_centroid(bfaces[0]["poly"])
    lx, ly = poly_centroid(lfaces[0]["poly"])
    ox, oy = bx - lx, (-by) - (-ly)
    oz = H + t + 0.8
    z_hi = round(oz + max(70.0, 0.85 * wl + 40.0), 3)
    meta = {
        "parts": [
            {"id": "base", "root": "b_base", "assembled": [0.0, 0.0, 0.0]},
            {"id": "lid", "root": "l_base", "assembled": None, "z_lift": oz,
             "waypoints": [[0.0, 0.0, z_hi], [round(ox, 3), round(oy, 3), z_hi]],
             "fs": 0.50, "fe": 0.92},
        ]
    }
    return {"faces": faces, "holes": [], "extra_folds": [], "model_parts": meta["parts"],
            "two_piece": {"lid_mode": lid_mode, "skirt_h": Hl, "clr": clr}}


def _faces_bbox(faces):
    xs = []
    ys = []
    for f in faces:
        for x, y in f["poly"]:
            xs.append(x)
            ys.append(y)
    return min(xs), min(ys), max(xs), max(ys)


def _build_display_tray(L, W, H, t):
    Lm, Wm = L + t, W + t
    hb = H + t
    hf_in = max(6.0, min(0.45 * H, H - 2.0))
    hf = hf_in + t
    faces = []
    base_id = "base"
    faces.append(_f(base_id, "BASE PANEL", rect(0, 0, Lm, Wm)))
    faces.append(_f("back", "BACK WALL", rect(0, -hb, Lm, 0), parent=base_id, hinge=((0, 0), (Lm, 0)), angle=90.0))
    faces.append(_f("front", "FRONT LIP", rect(0, Wm, Lm, Wm + hf), parent=base_id, hinge=((0, Wm), (Lm, Wm)), angle=90.0))
    faces.append(_f("left", "SIDE WALL", [(0, 0), (-hb, 0), (-hf, Wm), (0, Wm)], parent=base_id,
                    hinge=((0, 0), (0, Wm)), angle=90.0))
    faces.append(_f("right", "SIDE WALL", [(Lm, 0), (Lm + hb, 0), (Lm + hf, Wm), (Lm, Wm)], parent=base_id,
                    hinge=((Lm, 0), (Lm, Wm)), angle=90.0))
    tw = min(25.0, max(8.0, 0.3 * hf + 6))
    ch = min(4.0, tw * 0.3)
    gap = _layer_gap(t)
    # left wall tabs (back edge & front edge) fold just inside the back/front walls
    faces.append(_f("tab_lb", "GLUE TAB", [(-hb, 0), (-hb, -tw + ch), (-hb + ch, -tw), (-ch, -tw), (0, 0)], parent="left",
                    hinge=((-hb, 0), (0, 0)), angle=90.0, small=True, nudge=(0.0, -gap, 0.0)))
    faces.append(_f("tab_lf", "GLUE TAB", [(-hf, Wm), (-hf, Wm + tw - ch), (-hf + ch, Wm + tw), (-ch, Wm + tw), (0, Wm)],
                    parent="left", hinge=((-hf, Wm), (0, Wm)), angle=90.0, small=True, nudge=(0.0, gap, 0.0)))
    faces.append(_f("tab_rb", "GLUE TAB", [(Lm + hb, 0), (Lm + hb, -tw + ch), (Lm + hb - ch, -tw), (Lm + ch, -tw), (Lm, 0)],
                    parent="right", hinge=((Lm, 0), (Lm + hb, 0)), angle=90.0, small=True, nudge=(0.0, -gap, 0.0)))
    faces.append(_f("tab_rf", "GLUE TAB", [(Lm + hf, Wm), (Lm + hf, Wm + tw - ch), (Lm + hf - ch, Wm + tw), (Lm + ch, Wm + tw), (Lm, Wm)],
                    parent="right", hinge=((Lm, Wm), (Lm + hf, Wm)), angle=90.0, small=True, nudge=(0.0, gap, 0.0)))
    faces[2]["print"] = True
    return {"faces": faces, "holes": [], "extra_folds": []}


def _build_gable(L, W, H, t):
    b = _tuck_body(L, W, H, t)  # reuse body (we will strip its top closure/tuck/dust and rebuild the gable top)
    gd = _spec.gable_dims(L, W, H, t)
    x, Hm, Lm, Wm, g = b["x"], b["Hm"], b["Lm"], b["Wm"], b["g"]
    faces = [f for f in b["faces"] if f["id"] in ("front", "side_l", "back", "side_r", "glue")]
    holes = []
    extra_folds = []
    rise = gd["rise"]
    roof_len = gd["roof_len"]
    handle_h = gd["handle_h"]
    roof_ang = gd["roof_ang"]
    hole_w = max(24.0, min(Lm - 25.0, 120.0))
    hole_h = 20.0
    for pid, xa, xb in (("front", x[0], x[1]), ("back", x[2], x[3])):
        rid = "roof_" + pid
        faces.append(_f(rid, "ROOF", rect(xa, -roof_len, xb, 0), parent=pid, hinge=((xa, 0), (xb, 0)), angle=roof_ang))
        hid = "handle_" + pid
        faces.append(_f(hid, "HANDLE", rect(xa, -roof_len - handle_h, xb, -roof_len), parent=rid,
                        hinge=((xa, -roof_len), (xb, -roof_len)), angle=-roof_ang, lift=0.5))
    # gable end triangles on the side panels (coplanar with the wall — they rise with it)
    for pid, xa, xb in (("side_l", x[1], x[2]), ("side_r", x[3], x[4])):
        apex = ((xa + xb) / 2.0, -rise)
        faces.append(_f("gable_end_" + pid, "GABLE END", [(xa, 0), apex, (xb, 0)], parent=pid,
                        hinge=((xa, 0), (xb, 0)), angle=0.0))
    # 1-2-3 bottom
    _add_snap_bottom(faces, x, Hm, Lm, Wm, t)
    return {"faces": faces, "holes": holes, "extra_folds": extra_folds, "gable": gd}


def _build_pillow(L, W, H, t):
    sag = H / 2.0
    # arc length for chord W, sagitta H/2
    c = W
    R = (c * c / 4.0 + sag * sag) / (2.0 * sag) if sag > 1e-9 else float("inf")
    theta = math.asin(min(1.0, (c / 2.0) / R)) if sag > 1e-9 else 0.0
    arc_len = 2.0 * R * theta if sag > 1e-9 else c
    P = arc_len + t
    g = 10.0
    E = H / 2.0 + 2.0
    s = E / 2.0
    xL, xR = E, E + L
    n = 16
    # front panel: top edge y=0, bottom ridge y=P
    # Outer end cuts bow OUTWARD on both sides (mirror image): right to +x, left to -x.
    # (2026-12-26 audit: the left cut arc used side=+1 and bowed INWARD, landing on the same
    # curve as the left crease arc so the left end flap vanished from the 2D dieline.)
    right_arc_f = ridge_arc((xR, 0), (xR, P), s, side=-1, n=n)      # bulge to +x
    left_arc_f = ridge_arc((xL, P), (xL, 0), s, side=-1, n=n)        # bulge to -x (mirror of the right end)
    # Keep every arc endpoint: the old polygon dropped the last point of each bowed side, so the
    # straight ridge edge jumped to the bow's inner point and a V-shaped slit opened between the
    # front and back panels (and the glue seam looked detached).
    front_poly = ([(xL, 0), (xR, 0)] + right_arc_f[1:] + [(xL, P)] + left_arc_f[1:-1])
    # back panel shifted by P
    right_arc_b = ridge_arc((xR, P), (xR, 2 * P), s, side=-1, n=n)
    left_arc_b = ridge_arc((xL, 2 * P), (xL, P), s, side=-1, n=n)
    back_poly = ([(xL, P), (xR, P)] + right_arc_b[1:] + [(xL, 2 * P)] + left_arc_b[1:-1])
    faces = []
    faces.append(_f("front", "FRONT PANEL", front_poly, angle=0))
    faces.append(_f("back", "BACK PANEL", back_poly, parent="front", hinge=((xL, P), (xR, P)), angle=180.0, lift=0.8))
    faces.append(_f("glue", "GLUE SEAM", [(xL, 2 * P), (xR, 2 * P), (xR - 3.0, 2 * P + g), (xL + 3.0, 2 * P + g)],
                    parent="back", hinge=((xL, 2 * P), (xR, 2 * P)), angle=180.0, small=True, lift=1.6))
    faces[0]["print"] = True
    # crease arcs (fold layer)
    extra_folds = [
        {"points": [[px, py] for px, py in ridge_arc((xL, 0), (xL, P), s, side=-1, n=n)], "kind": "curve"},
        {"points": [[px, py] for px, py in ridge_arc((xR, 0), (xR, P), s, side=+1, n=n)], "kind": "curve"},
        {"points": [[px, py] for px, py in ridge_arc((xL, P), (xL, 2 * P), s, side=-1, n=n)], "kind": "curve"},
        {"points": [[px, py] for px, py in ridge_arc((xR, P), (xR, 2 * P), s, side=+1, n=n)], "kind": "curve"},
    ]
    pillow = {"type": "pillow", "L": L, "W": W, "H": H, "P": P, "E": E, "glue": g}
    return {"faces": faces, "holes": [], "extra_folds": extra_folds, "pillow": pillow}


def _hex_vertices(cx, cy, R):
    v = []
    for k in range(6):
        a = math.radians(60 * k)
        v.append((cx + R * math.cos(a), cy - R * math.sin(a)))
    return v


def _hex_normals():
    out = []
    for k in range(6):
        a = math.radians(60 * k + 30)
        out.append((math.cos(a), -math.sin(a)))
    return out


def _hex_part(cx, cy, R, h, t, sign, tab_sign, part, prefix):
    v = _hex_vertices(cx, cy, R)
    nrm = _hex_normals()
    faces = []
    gap = _layer_gap(t)
    faces.append(_f(prefix + "base", "LID BASE" if part == "lid" else "HEX BASE", v, part=part, angle=sign))
    tw = min(14.0, max(5.0, 0.3 * R))
    h_t = max(h * 0.5, h - 0.7 * tw)
    for k in range(6):
        a = v[k]
        b = v[(k + 1) % 6]
        n = nrm[k]
        n2 = nrm[(k + 1) % 6]
        wall_id = prefix + "wall%d" % k
        poly = [a, b, (b[0] + n[0] * h, b[1] + n[1] * h), (a[0] + n[0] * h, a[1] + n[1] * h)]
        faces.append(_f(wall_id, "WALL %d" % (k + 1), poly, parent=prefix + "base", part=part,
                        hinge=(a, b), angle=sign))
        # glue tab in the 60 degree wedge on the right side edge of this wall; it folds onto the
        # NEXT wall's inside face, so nudge it toward the hexagon centre along that wall's normal
        hinge_a = b
        hinge_b = (b[0] + n[0] * h_t, b[1] + n[1] * h_t)
        tab_poly = [b, (b[0] + n2[0] * tw, b[1] + n2[1] * tw),
                    (b[0] + n2[0] * tw + n[0] * h_t, b[1] + n2[1] * tw + n[1] * h_t), hinge_b]
        faces.append(_f(prefix + "tab%d" % k, "GLUE TAB", tab_poly, parent=wall_id, part=part,
                        hinge=(hinge_a, hinge_b), angle=tab_sign, small=True,
                        nudge=(-n2[0] * gap, n2[1] * gap, 0.0)))
    return faces


def _ngon_part(cx, cy, R, h, t, sign, tab_sign, part, prefix, n=6):
    step = 360.0 / n
    v = [(cx + R * math.cos(math.radians(step * k)), cy - R * math.sin(math.radians(step * k))) for k in range(n)]
    nrm = [(math.cos(math.radians(step * k + step / 2.0)), -math.sin(math.radians(step * k + step / 2.0))) for k in range(n)]
    faces = []
    gap = _layer_gap(t)
    faces.append(_f(prefix + "base", "LID BASE" if part == "lid" else ("HEX BASE" if n == 6 else "OCT BASE"), v, part=part, angle=sign))
    tw = min(14.0, max(4.0, 0.30 * R))
    h_t = max(h * 0.5, h - 0.7 * tw)
    for k in range(n):
        a = v[k]
        b = v[(k + 1) % n]
        nn = nrm[k]
        n2 = nrm[(k + 1) % n]
        wall_id = prefix + "wall%d" % k
        poly = [a, b, (b[0] + nn[0] * h, b[1] + nn[1] * h), (a[0] + nn[0] * h, a[1] + nn[1] * h)]
        faces.append(_f(wall_id, "WALL %d" % (k + 1), poly, parent=prefix + "base", part=part,
                        hinge=(a, b), angle=sign))
        # glue tab in the wedge beyond the wall's right edge, folding onto the NEXT wall's inside face
        hinge_a = b
        hinge_b = (b[0] + nn[0] * h_t, b[1] + nn[1] * h_t)
        tab_poly = [b, (b[0] + n2[0] * tw, b[1] + n2[1] * tw),
                    (b[0] + n2[0] * tw + nn[0] * h_t, b[1] + n2[1] * tw + nn[1] * h_t), hinge_b]
        faces.append(_f(prefix + "tab%d" % k, "GLUE TAB", tab_poly, parent=wall_id, part=part,
                        hinge=(hinge_a, hinge_b), angle=tab_sign, small=True,
                        nudge=(-n2[0] * gap, n2[1] * gap, 0.0)))
    return faces


def _hex_part(cx, cy, R, h, t, sign, tab_sign, part, prefix):
    return _ngon_part(cx, cy, R, h, t, sign, tab_sign, part, prefix, n=6)


def _build_ngon(L, W, H, t, n, flats_factor):
    clr = 0.8
    Rm = (L + t) / 2.0
    h_b = H + t
    Hl = round(max(8.0, min(H * 0.5, 50.0)), 1)
    Ll = L + 2 * t + clr
    Rm_l = (Ll + t) / 2.0
    h_l = Hl + t
    tab_ang = 360.0 / n
    bfaces = _ngon_part(0.0, 0.0, Rm, h_b, t, 90.0, tab_ang, "base", "b_", n)
    lfaces = _ngon_part(0.0, 0.0, Rm_l, h_l, t, -90.0, -tab_ang, "lid", "l_", n)
    bminx, bminy, bmaxx, bmaxy = _faces_bbox(bfaces)
    lminx, lminy, lmaxx, lmaxy = _faces_bbox(lfaces)
    dx = (bmaxx - bminx) + max(22.0, min(46.0, 0.08 * (bmaxx - bminx))) - lminx
    dy = bminy - lminy
    for f in lfaces:
        f["poly"] = [(x + dx, y + dy) for x, y in f["poly"]]
        if f["hinge"]:
            (ax, ay), (bx, by) = f["hinge"]
            f["hinge"] = ((ax + dx, ay + dy), (bx + dx, by + dy))
    for f in lfaces:
        if f["id"] == "l_base":
            f["print"] = True
    parts_meta = [
        {"id": "base", "root": "b_base", "assembled": [0.0, 0.0, 0.0]},
        {"id": "lid", "root": "l_base", "assembled": None, "z_lift": h_b + 0.8},
    ]
    return {"faces": bfaces + lfaces, "holes": [], "extra_folds": [], "model_parts": parts_meta,
            "derived": {"across_flats": L * flats_factor}}



_BUILDERS = {
    "mailer-box": None,  # assigned below
}


def _build_mailer(L, W, H, t):
    """FEFCO 0427 roll-end mailer — spec §2.1 single-source build-up.

    Side (left-right) wall is a rolled double wall: s_side = 2t + g (g = 2.5t).  The base panel
    spans L + 2(t + g) so the exterior is cavity_L + 2·s_side; front / back walls are single
    walls (outer_W = cavity_W + 2t).
    """
    md = _spec.mailer_dims(L, W, H, t)
    g = md["g"]
    wall_H = md["wall_H"]
    back_H = md["back_wall_H"]
    front_H = md["front_wall_H"]
    base_L = md["base_L"]
    base_W = md["base_W"]
    lid_d = md["lid_d"]
    tuck_w = md["tuck_w"]
    tuck_d = md["tuck_d"]
    tab_l = md["tab_l"]
    inner_body = md["inner_body"]
    tab_w = md["tab_w"]
    lel = md["lid_ear_len"]
    lew = md["lid_ear_drop"]
    ear_len = md["ear_len"]
    ear_out = md["ear_out"]
    gap = _layer_gap(t)
    wing = inner_body + tab_l + g + wall_H
    bx0 = wing
    bx1 = bx0 + base_L
    y_tuck_top = 0.0
    y_lid_top = tuck_d
    y_lid_bot = y_lid_top + lid_d
    by0 = y_lid_bot + back_H
    y_base_bot = by0 + base_W
    faces = []
    faces.append(_f("base", "BASE", rect(bx0, by0, bx1, y_base_bot)))
    faces.append(_f("back", "BACK WALL", rect(bx0, by0 - back_H, bx1, by0), parent="base",
                    hinge=((bx0, by0), (bx1, by0)), angle=90.0))
    faces.append(_f("lid", "LID", rect(bx0, y_lid_top, bx1, y_lid_bot), parent="back",
                    hinge=((bx0, y_lid_bot), (bx1, y_lid_bot)), angle=90.0, print=True, nudge=(0.0, 0.0, gap)))
    # tuck flap (slides inside the front wall) with rounded outer corners
    tx0 = bx0 + (base_L - tuck_w) / 2.0
    tx1 = tx0 + tuck_w
    tr = min(9.0, tuck_w * 0.2, tuck_d * 0.45)
    pts = rounded_rect(tx0, y_tuck_top, tx1, y_lid_top, tr, n=6)
    faces.append(_f("tuck", "TUCK FLAP", pts, parent="lid", hinge=((tx0 + tr, y_lid_top), (tx1 - tr, y_lid_top)), angle=90.0, nudge=(0.0, 0.0, gap)))
    # lid dust ears hang down OUTSIDE the rolled side wall (nudged outward)
    ch = min(8.0, lew * 0.3, lel * 0.2)
    ya = y_lid_top + (lid_d - lel) / 2.0
    yb = ya + lel
    faces.append(_f("lid_ear_l", "LID EAR", [(bx0, ya), (bx0 - lew, ya + ch), (bx0 - lew, yb - ch), (bx0, yb)],
                    parent="lid", hinge=((bx0, ya), (bx0, yb)), angle=90.0, small=True, nudge=(-gap, 0.0, gap)))
    faces.append(_f("lid_ear_r", "LID EAR", [(bx1, ya), (bx1 + lew, ya + ch), (bx1 + lew, yb - ch), (bx1, yb)],
                    parent="lid", hinge=((bx1, ya), (bx1, yb)), angle=90.0, small=True, nudge=(gap, 0.0, gap)))
    # front wall
    faces.append(_f("front", "FRONT WALL", rect(bx0, y_base_bot, bx1, y_base_bot + front_H), parent="base",
                    hinge=((bx0, y_base_bot), (bx1, y_base_bot)), angle=90.0))
    ech = min(ear_out * 0.22, ear_len * 0.25)
    ya = y_base_bot + (front_H - ear_len) / 2.0
    yb = ya + ear_len
    faces.append(_f("front_ear_l", "CORNER EAR", [(bx0, ya), (bx0 - ear_out, ya + ech), (bx0 - ear_out, yb - ech), (bx0, yb)],
                    parent="front", hinge=((bx0, ya), (bx0, yb)), angle=90.0, small=True, nudge=(2 * gap, 0.0, 0.0)))
    faces.append(_f("front_ear_r", "CORNER EAR", [(bx1, ya), (bx1 + ear_out, ya + ech), (bx1 + ear_out, yb - ech), (bx1, yb)],
                    parent="front", hinge=((bx1, ya), (bx1, yb)), angle=90.0, small=True, nudge=(-2 * gap, 0.0, 0.0)))
    ya = (by0 - back_H) + (back_H - ear_len) / 2.0
    yb = ya + ear_len
    faces.append(_f("back_ear_l", "CORNER EAR", [(bx0, ya), (bx0 - ear_out, ya + ech), (bx0 - ear_out, yb - ech), (bx0, yb)],
                    parent="back", hinge=((bx0, ya), (bx0, yb)), angle=90.0, small=True, nudge=(3 * gap, 0.0, 0.0)))
    faces.append(_f("back_ear_r", "CORNER EAR", [(bx1, ya), (bx1 + ear_out, ya + ech), (bx1 + ear_out, yb - ech), (bx1, yb)],
                    parent="back", hinge=((bx1, ya), (bx1, yb)), angle=90.0, small=True, nudge=(-3 * gap, 0.0, 0.0)))
    # left wing: outer wall + roll + inner wall with locking tabs
    lw = []
    lw.append(_f("wl_outer", "SIDE WALL", rect(bx0 - wall_H, by0, bx0, by0 + base_W), parent="base",
                 hinge=((bx0, by0), (bx0, by0 + base_W)), angle=90.0))
    xr = bx0 - wall_H - g
    lw.append(_f("wl_roll", "ROLL", rect(xr, by0, bx0 - wall_H, by0 + base_W), parent="wl_outer",
                 hinge=((bx0 - wall_H, by0), (bx0 - wall_H, by0 + base_W)), angle=90.0, small=True))
    xf = xr - inner_body
    t1 = by0 + 0.25 * base_W
    t2 = by0 + 0.75 * base_W
    poly = [(xf, by0), (xr, by0), (xr, by0 + base_W), (xf, by0 + base_W),
            (xf, t2 + tab_w / 2.0), (xf - tab_l, t2 + tab_w / 2.0), (xf - tab_l, t2 - tab_w / 2.0), (xf, t2 - tab_w / 2.0),
            (xf, t1 + tab_w / 2.0), (xf - tab_l, t1 + tab_w / 2.0), (xf - tab_l, t1 - tab_w / 2.0), (xf, t1 - tab_w / 2.0)]
    lw.append(_f("wl_inner", "INNER WALL", poly, parent="wl_roll", hinge=((xr, by0), (xr, by0 + base_W)), angle=90.0))
    faces += lw
    faces += _mirror_faces(lw, bx0 + base_L / 2.0, "wl_", "wr_")
    # base lock slots
    holes = []
    sw = tab_w + 1.0
    sd = 2.5
    for ty in (t1, t2):
        holes.append({"points": rect(bx0 + 1.2, ty - sw / 2.0, bx0 + 1.2 + sd, ty + sw / 2.0), "face": "base", "kind": "slot"})
        holes.append({"points": rect(bx1 - 1.2 - sd, ty - sw / 2.0, bx1 - 1.2, ty + sw / 2.0), "face": "base", "kind": "slot"})
    return {"faces": faces, "holes": holes, "extra_folds": [], "mailer": md}


_ACROSS_FLATS_FACTOR = {"hexagon-box": math.sqrt(3) / 2.0, "octagon-box": math.cos(math.pi / 8.0)}

_BUILDERS = {
    "mailer-box": _build_mailer,
    "rsc-shipping-box": _build_rsc,
    "hsc-box": _build_hsc,
    "tuck-end-carton": lambda L, W, H, t: _build_tuck(L, W, H, t, reverse=True),
    "straight-tuck-end": _build_ste,
    "sleeve-box": _build_sleeve,
    "two-piece-box": _build_two_piece,
    "auto-lock-bottom": _build_auto_lock,
    "snap-lock-bottom": _build_snap_lock,
    "pillow-box": _build_pillow,
    "gable-box": _build_gable,
    "display-tray": _build_display_tray,
    "hexagon-box": lambda L, W, H, t: _build_ngon(L, W, H, t, 6, _ACROSS_FLATS_FACTOR["hexagon-box"]),
    "octagon-box": lambda L, W, H, t: _build_ngon(L, W, H, t, 8, _ACROSS_FLATS_FACTOR["octagon-box"]),
    "flip-top-box": _build_flip_top,
    "drawer-box": _build_drawer,
    "suitcase-box": _build_suitcase,
}


# --------------------------------------------------------------------------- 3D fold helpers


def rot_about_axis(p, a, b, theta):
    """Rodrigues rotation of 3D point p about the line through a,b (a,b in the xy plane, z=0)."""
    ux, uy = b[0] - a[0], b[1] - a[1]
    L = math.hypot(ux, uy)
    if L < 1e-12:
        return p
    ux /= L
    uy /= L
    rx, ry, rz = p[0] - a[0], p[1] - a[1], p[2] - a[2]
    cx = uy * rz
    cy = -ux * rz
    cz = ux * ry - uy * rx
    dot = ux * rx + uy * ry
    c, s = math.cos(theta), math.sin(theta)
    return (
        a[0] + rx * c + cx * s + ux * dot * (1 - c),
        a[1] + ry * c + cy * s + uy * dot * (1 - c),
        a[2] + rz * c + cz * s,
    )


def _orient_hinge(poly_yup, a, b):
    """Return hinge endpoints ordered so the child (poly) lies on the left of a->b."""
    c = poly_centroid(poly_yup)
    cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
    if cross < 0:
        return (b, a)
    return (a, b)


def fold_transforms(model_faces, s=1.0):
    """Compute folded 3D vertices for every face of a model3d face list (y-up coords)."""
    by_id = {f["id"]: f for f in model_faces}

    def tf(fid, pt):
        f = by_id[fid]
        p = (pt[0], pt[1], 0.0)
        cur = f
        guard = 0
        while cur is not None and cur.get("hinge") and cur.get("parent") and guard < 64:
            h = cur["hinge"]
            fs = cur.get("fold_s")
            fe = cur.get("fold_e")
            local = s
            if fs is not None or fe is not None:
                a0 = 0.0 if fs is None else float(fs)
                a1 = 1.0 if fe is None else float(fe)
                local = 1.0 if a1 <= a0 else max(0.0, min(1.0, (s - a0) / (a1 - a0)))
            p = rot_about_axis(p, (h["a"][0], h["a"][1], 0.0), (h["b"][0], h["b"][1], 0.0), math.radians(h["angle"]) * local)
            cur = by_id.get(cur["parent"])
            guard += 1
        return p

    out = {}
    for f in model_faces:
        out[f["id"]] = [tf(f["id"], (x, y)) for x, y in f["poly"]]
    return out


# --------------------------------------------------------------------------- 2D label placement off cut-outs (2026-12-27 batch-2 audit)

def _rect_hits_poly(rect, poly):
    """True when an axis-aligned rect (x0, y0, x1, y1) overlaps a polygon (flat sheet coords)."""
    x0, y0, x1, y1 = rect
    n = len(poly)
    if n < 3:
        return False
    px0, py0, px1, py1 = poly_bbox(poly)
    if px1 <= x0 or px0 >= x1 or py1 <= y0 or py0 >= y1:
        return False
    for (x, y) in poly:
        if x0 <= x <= x1 and y0 <= y <= y1:
            return True
    for (x, y) in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        if point_in_poly((x, y), poly):
            return True

    def _cr(u, v, w):
        return (v[0] - u[0]) * (w[1] - u[1]) - (v[1] - u[1]) * (w[0] - u[0])

    edges = [((x0, y0), (x1, y0)), ((x1, y0), (x1, y1)), ((x1, y1), (x0, y1)), ((x0, y1), (x0, y0))]
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for e0, e1 in edges:
            d1, d2 = _cr(e0, e1, a), _cr(e0, e1, b)
            d3, d4 = _cr(a, b, e0), _cr(a, b, e1)
            if d1 * d2 < 0 and d3 * d4 < 0:
                return True
    return False


def _label_block_box(cx, cy, size, label, sub, ts, y_off=0.0):
    """Preview-scale glyph box of a two-line face label (title baseline at cy - y_off)."""
    fs1 = size * ts * 0.92
    fs2 = size * ts * 0.62
    w = max(len(label) * 0.625 * ts, len(sub) * 0.279 * ts) * size
    base = cy - y_off
    return (cx - w / 2.0, base - 0.74 * fs1, cx + w / 2.0, base + size * ts * 0.95 + 0.16 * fs2)


def _avoid_label_holes(poly, loops, cx, cy, size, label, sub, ts, y_off=0.0):
    """Move a face label off cut-outs (window / vent / lock slit) on its own panel.

    The 2D preview draws face labels at `size × ts` (ts = max(1.5, page_w / 300)); a label centred
    on the panel centroid used to be printed right on top of a window / vent / lock slit
    (2026-12-27 batch-2 audit: donut-flat-box side vents, egg-carton-6 ear slits,
    macaron-sleeve-tray sleeve window, sandwich-wedge display window).  The label is re-seated in
    the closest free band of the panel (above/below or left/right of the cut-outs), shrinking a
    little when the band is tight.  Returns (cx, cy, size).
    """
    if not loops:
        return cx, cy, size
    if not any(_rect_hits_poly(_label_block_box(cx, cy, size, label, sub, ts, y_off), lp) for lp in loops):
        return cx, cy, size
    fx0, fy0, fx1, fy1 = poly_bbox(poly)
    hb = [poly_bbox(lp) for lp in loops]

    def _bands(intervals, lo, hi):
        out = []
        prev = lo
        for a0, a1 in sorted(intervals):
            if a0 > prev + 0.5:
                out.append((prev, a0))
            prev = max(prev, a1)
        if hi > prev + 0.5:
            out.append((prev, hi))
        return out

    cands = [(cx, (b0 + b1) / 2.0) for (b0, b1) in _bands([(h[1], h[3]) for h in hb], fy0, fy1)]
    cands += [((b0 + b1) / 2.0, cy) for (b0, b1) in _bands([(h[0], h[2]) for h in hb], fx0, fx1)]
    for shrink in (1.0, 0.93, 0.86, 0.79, 0.72, 0.65, 0.58):
        s2 = max(1.6, size * shrink)
        best = None
        for (nx, ny) in cands:
            nb = _label_block_box(nx, ny, s2, label, sub, ts, y_off)
            if nb[0] < fx0 + 0.8 or nb[2] > fx1 - 0.8 or nb[1] < fy0 + 0.8 or nb[3] > fy1 - 0.8:
                continue
            if not all(point_in_poly(pt, poly) for pt in ((nb[0], nb[1]), (nb[2], nb[1]), (nb[2], nb[3]), (nb[0], nb[3]))):
                continue
            if any(_rect_hits_poly(nb, lp) for lp in loops):
                continue
            grown = (nb[0] - 0.8, nb[1] - 0.8, nb[2] + 0.8, nb[3] + 0.8)
            if any(_rect_hits_poly(grown, lp) for lp in loops):
                continue
            shift = math.hypot(nx - cx, ny - cy)
            if best is None or shift < best[0]:
                best = (shift, nx, ny)
        if best is not None:
            return best[1], best[2], s2
    return cx, cy, size


# --------------------------------------------------------------------------- main entry


def build_dieline(structure, L, W, H, units="mm", mode="inner", t=None, board=None, bleed=3.0, options=None, insert=None):
    if structure not in STRUCTURES:
        raise GeometryError("unknown_structure", "Unknown box structure.")
    meta = STRUCTURES[structure]
    units = (units or "mm").lower()
    if units not in UNITS:
        raise GeometryError("bad_unit", "Unit must be mm, cm or in.")
    mode = (mode or "inner").lower()
    if mode not in ("inner", "outer"):
        raise GeometryError("bad_mode", "Dimension mode must be inner or outer.")
    try:
        L = float(L); W = float(W); H = float(H)
        bleed = float(bleed if bleed is not None else 3.0)
    except (TypeError, ValueError):
        raise GeometryError("bad_number", "Dimensions must be numbers.")
    for v in (L, W, H):
        if not math.isfinite(v) or v <= 0:
            raise GeometryError("bad_dimension", "Dimensions must be positive, finite numbers.")
    if t is None:
        t = BOARD_BY_KEY[board]["t"] if board in BOARD_BY_KEY else BOARD_BY_KEY[meta["board"]]["t"]
        board_key = board if board in BOARD_BY_KEY else meta["board"]
    else:
        try:
            t = float(t)
        except (TypeError, ValueError):
            raise GeometryError("bad_thickness", "Board thickness must be a number.")
        board_key = board if board in BOARD_BY_KEY else None
    if not math.isfinite(t) or t < _spec.CUSTOM_T_MIN or t > _spec.CUSTOM_T_MAX:
        raise GeometryError("bad_thickness",
                            "Board thickness must be between %g and %g mm (you entered %s mm)."
                            % (_spec.CUSTOM_T_MIN, _spec.CUSTOM_T_MAX, ("%g" % t) if math.isfinite(t) else t))
    # Phase 4 §6.3 / T28: bleed is 0–10 mm only. Out-of-range values (URL params included) are
    # rejected with an explicit message — never silently reset to 3 mm.
    if not math.isfinite(bleed) or bleed < 0 or bleed > 10:
        raise GeometryError("bad_bleed", "Bleed must be between 0 and 10 mm (you entered %s mm)." % (
            (("%g" % bleed) if math.isfinite(bleed) else str(bleed))), {"min": 0.0, "max": 10.0})

    # Phase 2 board × structure matrix — blocked combinations never build or export.
    bchk = _spec.board_check(structure, board_key or "", t)
    if bchk["level"] == "block":
        raise GeometryError("board_blocked", bchk["message"],
                            {"level": "block", "alternative": bchk.get("alternative"), "board": board_key, "t": t})

    f = UNITS[units]
    Lv, Wv, Hv = L * f, W * f, H * f
    if mode == "outer":
        Lin, Win, Hin = _spec.outer_to_inner(structure, Lv, Wv, Hv, t)
        if structure == "gable-box" and Hin < 6.0:
            # The gable outer height is the wall + roof rise + handle height, not wall + 2t.
            gm = _spec.gable_dims(1.0, max(1.0, Win), 100.0, t)
            min_outer_h = (6.0 + t) + gm["roof_H"] + gm["handle_h"]
            raise GeometryError(
                "too_small",
                "Gable box outer height %.1f mm is too small — the outer height includes the wall, "
                "the roof rise and the handle, so it must be at least %.1f mm for a %.1f mm wide box."
                % (Hv, min_outer_h, Win))
    else:
        Lin, Win, Hin = Lv, Wv, Hv
    hex_derived = None
    if structure in _ACROSS_FLATS_FACTOR:
        Win = Lin * _ACROSS_FLATS_FACTOR[structure]
        hex_derived = {"across_flats": Win}
    if min(Lin, Win, Hin) < 6.0:
        raise GeometryError("too_small", "Box is too small for this board thickness (minimum inside dimension 6 mm).")
    # Phase 2 §4.1 — immediate dimension range validation on the ENTERED dimensions
    # (20–2500 mm default; structure floors tighter). In outer mode the entered outer dims are
    # validated (a 20 mm outer shell with a 3 mm board is valid); in inner mode the cavity dims.
    if mode == "outer":
        _val_dims = (Lv, (Win if structure in _ACROSS_FLATS_FACTOR else Wv), Hv)
    else:
        _val_dims = (Lin, Win, Hin)
    _range_errs = _spec.dimension_range_errors(structure, *_val_dims)
    if _range_errs:
        raise GeometryError("bad_dimension", _range_errs[0]["message"], {"details": _range_errs, **{
            k: _range_errs[0][k] for k in ("axis", "min", "max")}})
    # §4.1 minimum panel width max(10 mm, 4 × t)
    _panel_err = _spec.panel_width_error(structure, Lin, Win, Hin, t)
    if _panel_err is not None:
        raise GeometryError("panel_too_narrow", _panel_err["message"],
                            {"required": _panel_err["required"], "min_panel": _panel_err["min_panel"]})
    # §3.2 E-Flute RSC over 900 mm is blocked (B/C-Flute recommended)
    _size_block = _spec.rsc_eflute_size_block(structure, Lin, Win, Hin, board_key, t)
    if _size_block:
        raise GeometryError("board_size_blocked", _size_block, {"alternative": "bflute"})

    opts = _resolve_options(structure, options)
    if structure == "two-piece-box":
        res = _build_two_piece(Lin, Win, Hin, t, lid_mode=opts["lid_mode"])
    else:
        res = _BUILDERS[structure](Lin, Win, Hin, t)
    res.setdefault("holes", [])
    res.setdefault("extra_folds", [])
    res.setdefault("perf", [])
    _apply_options(structure, opts, res, Lin, Win, Hin, t)
    # receiving lock slits (CUT layer, kind='lock_slit') for lock tabs/wings/ears/clasps that fold
    # over a wall — see dieline/lock_slits.py LOCK_SLIT_AUDIT for the 29-structure classification
    _lock_slits.add_receiving_slits(structure, res, Lin, Win, Hin, t)
    faces = res["faces"]
    # ---- realistic rounded corners on carry handles / tuck tabs / lid skirts (v2 Phase 1)
    # Applied to the face polygons themselves, so the CUT outline and the 3D face match exactly.
    for _fc in faces:
        _fillet_hinged_flap(_fc)
    # ---- staggered fold choreography (fold_s / fold_e) for every structure (v2 Phase 1)
    # Handcrafted choreographies (long-carry-mailer) are preserved untouched by the helper.
    if not res.get("pillow"):
        _fold_choreo.assign_fold_windows(faces, up_axis="y" if structure in _TUBE_STRUCTURES else "z",
                                         structure=structure)
    # ---- glue metadata: every adhesive / bond face carries is_glue=True (explicit kw or GLUE/SEAM/PASTE label)
    for _fc in faces:
        _lb = (_fc.get("label") or "").upper()
        if _fc.get("is_glue") or ("GLUE" in _lb) or ("PASTE" in _lb) or ("SEAM" in _lb):
            _fc["is_glue"] = True
    holes = res.get("holes", [])
    extra_folds = res.get("extra_folds", [])
    perf = res.get("perf", [])
    hole_loops = [h["points"] if isinstance(h, dict) else h for h in holes]

    # ---- cut outline per part = boundary of union of the part's face polygons
    parts = []
    seen = set()
    for fc in faces:
        if fc["part"] not in seen:
            seen.add(fc["part"])
            parts.append(fc["part"])
    cut_lines = []
    bleed_lines = []
    fold_lines = []
    for part in parts:
        pf = [fc for fc in faces if fc["part"] == part]
        loops = union_outline([fc["poly"] for fc in pf])
        for lp in loops:
            cut_lines.append({"points": [[r3(x), r3(y)] for x, y in lp], "closed": True, "part": part})
        if bleed > 0:
            exp = []
            for fc in pf:
                x0, y0, x1, y1 = poly_bbox(fc["poly"])
                exp.append(rect(x0 - bleed, y0 - bleed, x1 + bleed, y1 + bleed))
            for lp in union_outline(exp):
                bleed_lines.append({"points": [[r3(x), r3(y)] for x, y in lp], "closed": True, "part": part})
    # explicit open CUT lines (slits / cut boundaries inside the part, e.g. lock-tab outline)
    for ce in res.get("cut_extra", []) or []:
        cut_lines.append({"points": [[r3(x), r3(y)] for x, y in ce["points"]], "closed": False,
                          "part": ce.get("part", "main"), "kind": ce.get("kind", "slit")})
    for fc in faces:
        if fc.get("hinge"):
            (ax, ay), (bx, by) = fc["hinge"]
            fold_lines.append({"points": [[r3(ax), r3(ay)], [r3(bx), r3(by)]], "part": fc["part"]})
    for ef in extra_folds:
        fold_lines.append({"points": [[r3(x), r3(y)] for x, y in ef["points"]], "part": "main", "kind": ef.get("kind", "crease")})
    hole_lines = []
    for h in holes:
        if isinstance(h, dict):
            hole_lines.append({"points": [[r3(x), r3(y)] for x, y in h["points"]], "closed": True, "hole": True,
                               "part": "main", "kind": h.get("kind", ""), "face": h.get("face")})
        else:
            hole_lines.append({"points": [[r3(x), r3(y)] for x, y in h], "closed": True, "hole": True, "part": "main"})
    perf_lines = [{"points": [[r3(x), r3(y)] for x, y in ln["points"]], "part": "main", "kind": "tear"} for ln in perf]

    # ---- bounds & stats
    all_pts = [pt for lp in cut_lines for pt in lp["points"]]
    xs = [p[0] for p in all_pts]
    ys = [p[1] for p in all_pts]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    flat_w = maxx - minx
    flat_h = maxy - miny

    def _line_len(points, closed):
        tot = 0.0
        n = len(points)
        rng = range(n) if closed else range(n - 1)
        for i in rng:
            x1, y1 = points[i]
            x2, y2 = points[(i + 1) % n]
            tot += math.hypot(x2 - x1, y2 - y1)
        return tot

    cut_len = sum(_line_len(lp["points"], lp.get("closed", True)) for lp in cut_lines) + sum(_line_len(lp["points"], True) for lp in hole_lines)
    fold_len = sum(_line_len(lp["points"], lp.get("closed", False) and len(lp["points"]) > 2 and lp.get("kind") == "curve") for lp in fold_lines)
    perf_len = sum(_line_len(lp["points"], False) for lp in perf_lines)
    net_area = sum(abs(poly_area(fc["poly"])) for fc in faces)

    margin = max(10.0, bleed + 7.0, min(30.0, 0.028 * max(flat_w, flat_h)))
    page_w = flat_w + 2 * margin
    page_h = flat_h + 2 * margin

    # ---- annotations
    ann = []
    title = "%s · %s · INSIDE %.1f × %.1f × %.1f mm · t=%.2f mm · %s · 1:1 mm · bleed %.1f mm" % (
        meta["name"], meta["code"], Lin, (Win if structure not in _ACROSS_FLATS_FACTOR else L * 1.0), Hin, t,
        BOARD_BY_KEY[board_key]["short"] if board_key else ("%.2f mm board" % t), bleed)
    if structure in _ACROSS_FLATS_FACTOR:
        title = "%s · %s · %s %.1f mm · H %.1f mm · t=%.2f mm · %s · 1:1 mm · bleed %.1f mm" % (
            meta["name"], meta["code"], meta.get("derived_label", "ACROSS CORNERS"), Lin, Hin, t,
            BOARD_BY_KEY[board_key]["short"] if board_key else ("%.2f mm board" % t), bleed)
    ann.append({"kind": "title", "x": r3(minx), "y": r3(miny - margin + 4.0), "text": title})
    # cut-outs per face (windows, vents, cup holes, lock slits): used below so panel labels never
    # sit on top of a cut-out line (2026-12-27 batch-2 audit)
    _holes_by_face = {}
    for _h in res.get("holes", []):
        if isinstance(_h, dict) and _h.get("face") and _h.get("points"):
            _holes_by_face.setdefault(_h["face"], []).append([(float(p[0]), float(p[1])) for p in _h["points"]])
    glue_layer = []
    for fc in faces:
        if fc.get("is_glue"):
            glue_layer.append({"face": fc["id"], "label": fc["label"], "part": fc["part"],
                               "points": [[r3(x), r3(y)] for x, y in fc["poly"]],
                               "area_mm2": round(abs(poly_area(fc["poly"])), 1)})
    for fc in faces:
        if fc.get("is_glue"):
            # dedicated crisp GLUE marker (amber, no numbers so free PNG stays dimension-clean)
            x0, y0, x1, y1 = poly_bbox(fc["poly"])
            w, h = x1 - x0, y1 - y0
            if min(w, h) >= 4.0:
                cx, cy = poly_centroid(fc["poly"])
                _poly = fc["poly"]
                # 2026-12-27 glue audit: the marker was capped at 0.26·min(w,h) (a 4 mm glyph on
                # a 22 mm tab — invisible in the zoomed-out 2D preview) and was fitted to the
                # bounding box only, so on tapered / slanted tabs the word poked past the real
                # glue polygon.  Now the word is fitted to the polygon along its own long axis
                # (horizontal, slanted or vertical — whichever gives the readable size) and is
                # anchored by its glyph centre (preview scale ts = page_w / 300).
                _gts = max(1.5, page_w / 300.0)
                # long-edge orientation of the glue tab (flat sheet y-down; SVG rotate() = +CW)
                _tilt = 0.0
                _long = -1.0
                _pn = len(_poly)
                for _i in range(_pn):
                    _ax, _ay = _poly[_i]
                    _bx, _by = _poly[(_i + 1) % _pn]
                    _dx, _dy = _bx - _ax, _by - _ay
                    _L = math.hypot(_dx, _dy)
                    if _L > _long:
                        _long = _L
                        if _dx < 0:
                            _dx, _dy = -_dx, -_dy
                        _tilt = math.degrees(math.atan2(_dy, _dx))
                if _tilt > 90.0:
                    _tilt -= 180.0
                if _tilt < -83.0:
                    _tilt += 180.0

                def _extent_c(_ux, _uy):
                    # centred extent of the polygon about (cx, cy) along direction (ux, uy)
                    _ts = []
                    for _i in range(_pn):
                        _ax, _ay = _poly[_i]
                        _bx, _by = _poly[(_i + 1) % _pn]
                        _ex, _ey = _bx - _ax, _by - _ay
                        _den = _ux * _ey - _uy * _ex
                        if abs(_den) < 1e-12:
                            continue
                        _t = ((_ax - cx) * _ey - (_ay - cy) * _ex) / _den
                        _s = ((_ax - cx) * _uy - (_ay - cy) * _ux) / _den
                        if -1e-9 <= _s <= 1.0 + 1e-9:
                            _ts.append(_t)
                    if not _ts:
                        return 0.0
                    return max(0.0, min(-min(_ts), max(_ts))) * 2.0

                def _fit_glue(_ang):
                    _r = math.radians(_ang)
                    _u = (math.cos(_r), math.sin(_r))
                    _v = (-_u[1], _u[0])
                    _au = _extent_c(_u[0], _u[1])
                    _av = _extent_c(_v[0], _v[1])
                    _gl = (_au - 1.3) / (4.0 * 0.74 * 0.82 * _gts)       # length-limited
                    _gt = (_av - 1.3) / (0.72 * 0.82 * _gts)             # thickness-limited
                    _g = min(4.0, _gl, _gt)
                    for _k in range(10):                                # corner check, then shrink
                        if _g < 1.0:
                            break
                        _fs = _g * _gts * 0.82
                        _hw = (4.0 * 0.74 * _fs + 3 * 0.25) / 2.0
                        _hh = 0.72 * _fs / 2.0
                        _ok = True
                        for _sx in (-1, 1):
                            for _sy in (-1, 1):
                                _px = cx + _sx * _hw * _u[0] + _sy * _hh * _v[0]
                                _py = cy + _sx * _hw * _u[1] + _sy * _hh * _v[1]
                                if not (point_in_poly((_px, _py), _poly) or _min_edge_dist((_px, _py), _poly) < 0.05):
                                    _ok = False
                        if _ok:
                            break
                        _g *= 0.9
                    return max(0.0, _g)

                _cands = [(0.0, _fit_glue(0.0))]
                if 4.0 <= abs(_tilt) <= 80.0:
                    _cands.append((_tilt, _fit_glue(_tilt)))
                _cands.append((-90.0, _fit_glue(-90.0)))
                _ang, gsize = _cands[0]
                for _a, _g in _cands[1:]:
                    if _g > gsize * 1.10:        # turn only when it clearly reads better
                        _ang, gsize = _a, _g
                gsize = max(1.2, gsize)
                _fs = gsize * _gts * 0.82
                _gh = 0.72 * _fs
                # anchor so the glyph CENTRE lands on the tab centroid: the glyph hangs
                # 0.36·fs above its baseline, rotated by _ang around the anchor
                _rad = math.radians(_ang)
                _rec = {"kind": "glue_label", "x": r3(cx - _gh * 0.5 * math.sin(_rad)),
                        "y": r3(cy + _gh * 0.5 * math.cos(_rad)), "text": "GLUE",
                        "size": r3(gsize), "w": r3(w), "h": r3(h), "glue": True}
                if abs(_ang) >= 1.0:
                    _rec["rotate"] = round(_ang, 1)
                ann.append(_rec)
            continue
        if fc.get("small"):
            continue
        x0, y0, x1, y1 = poly_bbox(fc["poly"])
        w, h = x1 - x0, y1 - y0
        if min(w, h) < 12.0:
            continue
        cx, cy = poly_centroid(fc["poly"])
        size = max(2.0, min(4.2, min(w, h) * 0.12))
        # 2026-12-27 audit: the live 2D preview draws face labels at `size × ts` (ts = page_w/300)
        # while the panel is fixed in mm, so on wide blanks (page_w > 640 mm) a label that fit
        # the 1:1 export spilled over its narrow panel (e.g. 32.8 mm LID SKIRT on the cupcake
        # carrier, "LID SKIRT" ran 60 mm across the dome lid). Fit the word + dim sub against
        # the panel width/height at preview scale; a `label_band_w` / `label_band_h` narrows the
        # box further (e.g. the solid grip band above the gable-box finger hole).
        _lts = max(1.5, page_w / 300.0)
        _lw = len(fc["label"]) * 0.68 * 0.92 * _lts
        _sw = len("%.1f × %.1f" % (w, h)) * 0.45 * 0.62 * _lts
        _per = max(_lw, _sw)
        _av_w = w - 2.4
        if fc.get("label_band_w"):
            _av_w = min(_av_w, max(4.0, float(fc["label_band_w"]) - 2.0))
        if _per * size > _av_w and _per > 0:
            size = max(1.6, _av_w / _per)
        _av_h = h - 1.5
        if fc.get("label_band_h"):
            _av_h = min(_av_h, max(3.0, float(fc["label_band_h"]) - 1.0))
        _per_h = 1.736 * _lts
        if _per_h * size > _av_h and _per_h > 0:
            size = max(1.4, _av_h / _per_h)
        # 2026-12-27 batch-2 audit: on a slanted / trapezoid panel the bbox fit above let the
        # block corners cross the slanted sides (sushi-boat-tray corner-arc SIDE WALL label ran
        # out of its 27 mm foot).  Shrink the block until all four corners sit inside the panel.
        if not fc.get("label_pos") and not fc.get("label_band_h"):
            _sub0 = "%.1f × %.1f" % (w, h)
            for _k in range(8):
                _bb = _label_block_box(cx, cy, size, fc["label"], _sub0, _lts, 0.0)
                if all(point_in_poly(pt, fc["poly"]) for pt in ((_bb[0], _bb[1]), (_bb[2], _bb[1]), (_bb[2], _bb[3]), (_bb[0], _bb[3]))):
                    break
                if size <= 1.6:
                    break
                size = max(1.6, size * 0.9)
        _y_off = size * 0.15
        if fc.get("label_pos"):
            cx, cy = fc["label_pos"]
            if fc.get("label_band_h"):
                # 2026-12-28 promotion audit: the preview draws a two-line block (title baseline at
                # y, dim sub baseline at y + 0.95·size·ts). _label_block_box spans
                # base − 0.74·0.92·size·ts … base + (0.95 + 0.16·0.62)·size·ts, so its centre sits
                # at base + 0.1842·size·ts. Anchor the baseline there so the whole block (not just
                # the title) is centred in the label band and the dim sub clears the finger hole.
                _y_off = 0.1842 * size * _lts
        _fhl = _holes_by_face.get(fc["id"])
        if _fhl:
            _slit_boxes = []
            for _hh in res.get("holes", []):
                if isinstance(_hh, dict) and _hh.get("kind") == _lock_slits.SLIT_KIND and _hh.get("face") == fc["id"]:
                    _hx = [p[0] for p in _hh["points"]]
                    _hy = [p[1] for p in _hh["points"]]
                    _slit_boxes.append((min(_hx), min(_hy), max(_hx), max(_hy)))
            if _slit_boxes:
                cx, cy, size = _lock_slits.clear_label_position(fc["poly"], fc["label"], size, cx, cy, _slit_boxes)
            if not fc.get("label_pos") and not fc.get("label_band_h"):
                cx, cy, size = _avoid_label_holes(fc["poly"], _fhl, cx, cy, size, fc["label"],
                                                  "%.1f × %.1f" % (w, h), _lts, _y_off)
        ann.append({"kind": "text", "x": r3(cx), "y": r3(cy - _y_off), "text": fc["label"],
                    "sub": "%.1f × %.1f" % (w, h), "size": r3(size)})
    # PET window film patch (cake-popup-handle-box): dashed FILM guide rectangle over the wing
    # opening on the lid + a 'PET WINDOW FILM' w × h label — a non-cutting guide, never a cut line.
    film_layer = []
    _pf = res.get("pet_film")
    if _pf:
        _fx0, _fy0, _fx1, _fy1 = _pf["x0"], _pf["y0"], _pf["x1"], _pf["y1"]
        film_layer.append({
            "points": [[r3(_fx0), r3(_fy0)], [r3(_fx1), r3(_fy0)], [r3(_fx1), r3(_fy1)], [r3(_fx0), r3(_fy1)]],
            "closed": True, "part": "main", "kind": "pet_window_film",
            "label": _pf.get("label", "PET WINDOW FILM"), "face": _pf.get("face", "lid_left"),
            "w": r3(_pf["w"]), "h": r3(_pf["h"]), "margin": r3(_pf["margin_min"]),
            "margin_nominal": r3(_pf["margin_nominal"]),
            "area_mm2": round(_pf["w"] * _pf["h"], 1),
        })
        ann.append({"kind": "film_label", "x": r3(_pf["label_x"]), "y": r3(_pf["label_y"]),
                    "text": _pf.get("label", "PET WINDOW FILM"),
                    "sub": "%.1f × %.1f mm · glue %.1f mm" % (_pf["w"], _pf["h"], _pf["margin_min"]),
                    "size": r3(_pf["label_size"])})
    ann.append({"kind": "dim", "x1": r3(minx), "y1": r3(maxy + margin * 0.60), "x2": r3(maxx), "y2": r3(maxy + margin * 0.60),
                "text": "FLAT %.1f mm" % flat_w})
    ann.append({"kind": "dim", "x1": r3(maxx + margin * 0.60), "y1": r3(miny), "x2": r3(maxx + margin * 0.60), "y2": r3(maxy),
                "text": "FLAT %.1f mm" % flat_h, "vertical": True})
    # multi-part blanks (tray + lid, tray + sleeve): tag each part so the two tiles never look merged
    if len(parts) > 1:
        part_names = {"base": "BASE / TRAY", "lid": "LID", "sleeve": "SLEEVE", "collar": "NECK COLLAR",
                      "dl": "HANDLE DIVIDER", "dc1": "CROSS DIVIDER", "insert": "CUP INSERT", "main": ""}
        part_names.update(res.get("part_labels") or {})
        for part in parts:
            _pname = part_names.get(part, part.upper())
            if not _pname:
                continue
            ppts = [p for fc in faces if fc["part"] == part for p in fc["poly"]]
            pminx = min(p[0] for p in ppts)
            pmaxx = max(p[0] for p in ppts)
            pminy = min(p[1] for p in ppts)
            ann.append({"kind": "text", "x": r3((pminx + pmaxx) / 2.0), "y": r3(pminy - 2.2),
                        "text": _pname, "size": 3.4})

    # ---- 3D model
    pillow = res.get("pillow")
    model = None
    center = [0.0, 0.0, 0.0]
    if pillow:
        # Pillow boxes fold along continuous curved ridges (no hinged faces) — the whole curve
        # runs across the slider, so the model carries the default window (0 -> 1).
        model = {"type": "pillow", "L": r3(Lin), "W": r3(Win), "H": r3(Hin), "P": r3(pillow["P"]), "E": r3(pillow["E"]),
                 "fold_s": 0.0, "fold_e": 1.0}
        # flat panel polygons for the panel editor (the pillow outline is a single curved loop now)
        model["panels"] = {fc["id"]: [[r3(x), r3(y)] for x, y in fc["poly"]]
                           for fc in faces if fc["id"] in ("front", "back")}
        model["glue_faces"] = [fc["id"] for fc in faces if fc.get("is_glue")]
        center = [r3(Lin / 2.0 + pillow["E"]), r3(-pillow["P"]), r3(Hin / 4.0)]
        model["sheet"] = {"minx": r3(minx), "miny": r3(miny), "maxx": r3(maxx), "maxy": r3(maxy)}
    else:
        mfaces = []
        face_holes = {}
        for h in holes:
            if isinstance(h, dict) and h.get("face"):
                face_holes.setdefault(h["face"], []).append(h)
        face_perf = {}
        for ln in perf:
            face_perf.setdefault(ln.get("face"), []).append(ln)
        for fc in faces:
            poly_yu = [(r3(x), r3(-y)) for x, y in fc["poly"]]
            hinge = None
            if fc.get("hinge"):
                a = (r3(fc["hinge"][0][0]), r3(-fc["hinge"][0][1]))
                b = (r3(fc["hinge"][1][0]), r3(-fc["hinge"][1][1]))
                a, b = _orient_hinge(fc["poly"] and [(x, -y) for x, y in fc["poly"]] or poly_yu, a, b)
                hinge = {"a": [a[0], a[1]], "b": [b[0], b[1]], "angle": r3(fc["angle"])}
            mf = {
                "id": fc["id"], "label": fc["label"], "poly": [[p[0], p[1]] for p in poly_yu],
                "parent": fc["parent"], "hinge": hinge, "part": fc["part"], "print": bool(fc.get("print")),
                "lift": r3(fc.get("lift", 0.0)),
                "hinge2d": fc["hinge"],
            }
            if fc.get("is_glue"):
                mf["is_glue"] = True
            if fc.get("fillet_r"):
                mf["fillet_r"] = fc["fillet_r"]
            if fc.get("nudge") and any(abs(v) > 1e-9 for v in fc["nudge"]):
                nd = fc["nudge"]
                mf["nudge"] = [r3(nd[0]), r3(nd[1]), r3(nd[2])]
            if fc.get("fold_s") is not None or fc.get("fold_e") is not None:
                mf["fold_s"] = r3(fc.get("fold_s", 0.0) or 0.0)
                mf["fold_e"] = r3(fc.get("fold_e", 1.0))
            fh = face_holes.get(fc["id"])
            if fh:
                mf["holes"] = [{"points": [[r3(x), r3(-y)] for x, y in h["points"]], "kind": h.get("kind", "")} for h in fh]
            fp = face_perf.get(fc["id"])
            if fp:
                mf["perf"] = [[[r3(x), r3(-y)] for x, y in ln["points"]] for ln in fp]
            mfaces.append(mf)
        # strip helper field
        for mf in mfaces:
            mf.pop("hinge2d", None)
        parts_meta = res.get("model_parts") or [{"id": parts[0], "root": None, "assembled": [0.0, 0.0, 0.0]}]
        mf_by_id = {m["id"]: m for m in mfaces}
        offs = {}
        root_of = {p["id"]: p.get("root") for p in parts_meta}
        for p in parts_meta:
            if p.get("assembled") is not None:
                offs[p["id"]] = tuple(p["assembled"])
        # compute assembled offsets for lid-style parts relative to base root centroid (y-up)
        base_part = parts_meta[0]["id"]
        base_root = root_of.get(base_part)
        if not base_root:
            for m in mfaces:
                if m["part"] == base_part and m["parent"] is None:
                    base_root = m["id"]; break
        bx, by = poly_centroid([tuple(pt) for pt in mf_by_id[base_root]["poly"]])
        for p in parts_meta:
            if p.get("assembled") is None:
                lid_root = p.get("root")
                if not lid_root:
                    for m in mfaces:
                        if m["part"] == p["id"] and m["parent"] is None:
                            lid_root = m["id"]; break
                lx, ly = poly_centroid([tuple(pt) for pt in mf_by_id[lid_root]["poly"]])
                offs[p["id"]] = (bx - lx, by - ly, p.get("z_lift", 0.0))
        # folded bbox center at s=1
        folded = fold_transforms(mfaces, 1.0)
        fxs, fys, fzs = [], [], []
        for m in mfaces:
            ox, oy, oz = offs.get(m["part"], (0.0, 0.0, 0.0))
            for (x, y, z) in folded[m["id"]]:
                fxs.append(x + ox); fys.append(y + oy); fzs.append(z + oz)
        center = [(min(fxs) + max(fxs)) / 2.0, (min(fys) + max(fys)) / 2.0, (min(fzs) + max(fzs)) / 2.0]
        # optional multi-stage part motion: a part may follow `waypoints` (absolute offset vectors)
        # inside its [fs, fe] fold window (e.g. lift straight up -> hover -> settle straight down)
        pmeta_by_id = {p["id"]: p for p in parts_meta}
        part_recs = []
        for pid in parts:
            o = offs.get(pid, (0, 0, 0))
            rec = {"id": pid, "offset": [r3(o[0]), r3(o[1]), r3(o[2])]}
            pm = pmeta_by_id.get(pid) or {}
            if pm.get("waypoints"):
                rec["waypoints"] = [[r3(float(q[0])), r3(float(q[1])), r3(float(q[2]))] for q in pm["waypoints"]]
                if pm.get("fs") is not None:
                    rec["fs"] = r3(float(pm["fs"]))
                if pm.get("fe") is not None:
                    rec["fe"] = r3(float(pm["fe"]))
            part_recs.append(rec)
        model = {
            "type": "rig",
            "faces": mfaces,
            "parts": part_recs,
            "center": [r3(center[0]), r3(center[1]), r3(center[2])],
            "upAxis": "y" if structure in _TUBE_STRUCTURES else "z",
            "sheet": {"minx": r3(minx), "miny": r3(miny), "maxx": r3(maxx), "maxy": r3(maxy)},
        }
        # PET window film patch (cake-popup-handle-box): rectangle on the lid underside that backs
        # the opening left when the wings lift.  It rides rigidly on the lid plane via face
        # `lid_left` (all lid pieces are 0° children of it); the viewer fades it in as the wings
        # rise (show_s -> full_s) and keeps it hidden on the 0 % flat blank.
        _pfm = res.get("pet_film")
        if _pfm:
            _op = []
            for _fid in ("wing_l", "wing_r"):
                _mf = next((m for m in mfaces if m["id"] == _fid), None)
                if _mf:
                    _op.append([[r3(_px), r3(_py)] for _px, _py in _mf["poly"]])
            model["filmPatches"] = [{
                "id": "pet_window_film", "kind": "pet", "label": _pfm.get("label", "PET WINDOW FILM"),
                "face": _pfm.get("face", "lid_left"),
                "points": [[r3(_pfm["x0"]), r3(-_pfm["y0"])], [r3(_pfm["x1"]), r3(-_pfm["y0"])],
                           [r3(_pfm["x1"]), r3(-_pfm["y1"])], [r3(_pfm["x0"]), r3(-_pfm["y1"])]],
                "openings": _op,
                "w": r3(_pfm["w"]), "h": r3(_pfm["h"]), "margin": r3(_pfm["margin_min"]),
                "show_s": 0.40, "full_s": 0.50,
            }]
        if res.get("tilt_x"):
            model["tiltX"] = r3(res["tilt_x"])
        # Snap-in plastic carry handle anchor: the first pierced top handle slot (face + hole box,
        # face-local y-up mm). Only present when the user picked a plastic handle.
        if opts.get("carry_handle", "none") != "none" and opts.get("handle_style") == "top_slot":
            mount_style = opts.get("handle_mount") or "slot"
            if structure == "long-carry-mailer":
                # 5-panel double-lid carry box: the handle's two feet snap into the two small
                # vertical pin slots on the INNER lid (Panel 5) and the strap rises straight up
                # through the euro dog-bone cutout on the OUTER lid (Panel 1).
                il_m = next((f for f in mfaces if f["id"] == "inner_lid"), None)
                ld_m = next((f for f in mfaces if f["id"] == "lid"), None)
                sh_list = [hh for hh in ((il_m or {}).get("holes") or []) if hh.get("kind") == "handle_mount"]
                lh_list = [hh for hh in ((ld_m or {}).get("holes") or []) if hh.get("kind") == "handle"]
                if il_m and ld_m and len(sh_list) >= 2 and len(lh_list) >= 1:
                    bxs = []
                    for hh in sh_list:
                        hpts = hh.get("points") or []
                        if len(hpts) < 3:
                            continue
                        bxs.append((min(p[0] for p in hpts), max(p[0] for p in hpts),
                                    min(p[1] for p in hpts), max(p[1] for p in hpts)))
                    if len(bxs) >= 2:
                        bxs.sort(key=lambda b: (b[0] + b[1]) / 2.0)
                        c0 = (bxs[0][0] + bxs[0][1]) / 2.0
                        c1 = (bxs[-1][0] + bxs[-1][1]) / 2.0
                        scx = (c0 + c1) / 2.0
                        scy = sum((b[2] + b[3]) / 2.0 for b in bxs) / len(bxs)
                        lpts = lh_list[0]["points"]
                        lx0m = min(p[0] for p in lpts); lx1m = max(p[0] for p in lpts)
                        ly0m = min(p[1] for p in lpts); ly1m = max(p[1] for p in lpts)
                        ci = (res.get("cutouts") or {}).get("handle") or {}
                        model["carryHandle"] = {
                            "face": "inner_lid", "style": opts["carry_handle"],
                            "mount": "pin_slots", "handle_mount": mount_style,
                            "cx": r3(scx), "cy": r3(scy),
                            "w": r3(abs(c1 - c0)), "h": r3(abs(bxs[0][3] - bxs[0][2])),
                            "span": r3(abs(c1 - c0) / 2.0),
                            "slot_w": r3(abs(bxs[0][1] - bxs[0][0])),
                            "slot_h": r3(abs(bxs[0][3] - bxs[0][2])),
                            "hole_w": r3(abs(bxs[0][1] - bxs[0][0])),
                            "hole_h": r3(abs(bxs[0][3] - bxs[0][2])),
                            "bar_h": ci.get("bar_h") or r3((ly1m - ly0m) * 0.52),
                            "exit_face": "lid",
                            "exit_cx": r3((lx0m + lx1m) / 2.0), "exit_cy": r3((ly0m + ly1m) / 2.0),
                            "exit_w": r3(lx1m - lx0m), "exit_h": r3(ly1m - ly0m),
                            "drop": r3(t), "bone": True,
                        }
            else:
                for mf in mfaces:
                    mh = [hh for hh in (mf.get("holes") or []) if hh.get("kind") == ("handle_mount" if mount_style == "dual_lock" else "handle")]
                    if not mh:
                        continue
                    if mount_style == "dual_lock" and len(mh) >= 2:
                        boxes = []
                        for hh in mh:
                            hpts = hh.get("points") or []
                            if len(hpts) < 3:
                                continue
                            boxes.append((min(p[0] for p in hpts), max(p[0] for p in hpts),
                                          min(p[1] for p in hpts), max(p[1] for p in hpts)))
                        if len(boxes) >= 2:
                            boxes.sort(key=lambda b: (b[0] + b[1]) / 2.0)
                            lx = (boxes[0][0] + boxes[0][1]) / 2.0
                            rx = (boxes[-1][0] + boxes[-1][1]) / 2.0
                            hcx = (lx + rx) / 2.0
                            all_x0 = min(b[0] for b in boxes); all_x1 = max(b[1] for b in boxes)
                            all_y0 = min(b[2] for b in boxes); all_y1 = max(b[3] for b in boxes)
                            model["carryHandle"] = {
                                "face": mf["id"], "style": opts["carry_handle"],
                                "cx": r3(hcx), "cy": r3((all_y0 + all_y1) / 2.0),
                                "w": r3(all_x1 - all_x0), "h": r3(all_y1 - all_y0),
                                "mount": "dual_lock", "span": r3(abs(rx - lx) / 2.0),
                                "hole_w": r3(abs(boxes[0][1] - boxes[0][0])),
                                "hole_h": r3(abs(boxes[0][3] - boxes[0][2])),
                            }
                            break
                    hpts = mh[0].get("points") or []
                    if len(hpts) < 3:
                        continue
                    hx0 = min(p[0] for p in hpts); hx1 = max(p[0] for p in hpts)
                    hy0 = min(p[1] for p in hpts); hy1 = max(p[1] for p in hpts)
                    model["carryHandle"] = {
                        "face": mf["id"], "style": opts["carry_handle"],
                        "cx": r3((hx0 + hx1) / 2.0), "cy": r3((hy0 + hy1) / 2.0),
                        "w": r3(hx1 - hx0), "h": r3(hy1 - hy0),
                    }
                    break

    # ---- insert / divider section (own board, labelled section below the main blank)
    insert_doc = _inserts.build_insert(
        Lin, Win, Hin, t, insert,
        {"minx": minx, "miny": miny, "maxx": maxx, "maxy": maxy,
         "flat_w": flat_w, "flat_h": flat_h, "margin": margin},
    )
    if insert_doc.get("active"):
        world_faces = []
        tube = structure in _TUBE_STRUCTURES
        tilt_deg = (model or {}).get("tiltX") or 0.0
        if model and model.get("type") == "rig":
            for mf in model["faces"]:
                ox, oy, oz = offs.get(mf["part"], (0.0, 0.0, 0.0))
                wpts = []
                for x, y, z in folded[mf["id"]]:
                    wx, wy, wz = x + ox, y + oy, z + oz
                    if tilt_deg:
                        th = math.radians(tilt_deg)
                        wy, wz = wy * math.cos(th) - wz * math.sin(th), wy * math.sin(th) + wz * math.cos(th)
                    if tube:
                        # same presentation transform as three-lite.js _toWorld at fold = 1 (tube -> box upright)
                        wx, wy, wz = -wx, wz, wy
                    wpts.append((wx, wy, wz))
                world_faces.append((mf["id"], wpts))
        elif model and model.get("type") == "pillow":
            # pillow model has no rigid faces: give the hint a z-up floor from the pillow profile
            world_faces.append(("pillow_floor", [[-Lin / 2, -Win / 2, -Hin / 2], [Lin / 2, -Win / 2, -Hin / 2],
                                                  [Lin / 2, Win / 2, -Hin / 2], [-Lin / 2, Win / 2, -Hin / 2]]))
        try:
            insert_doc["hint3d"] = _inserts.build_hint3d(insert_doc, world_faces, Lin, Win, Hin, t)
        except Exception:
            insert_doc["hint3d"] = None

    # ---- signature (stable across formats; drives export unlocks)
    cut_info = res.get("cutouts") or {}
    sig_obj = {
        "v": 2, "s": structure, "L": round(Lin, 2), "W": round(Win, 2), "H": round(Hin, 2),
        "m": mode, "t": round(t, 3), "b": round(bleed, 2),
        "o": [opts[k] for k in ("handle_style", "window_style", "window_size", "thumb_notch", "hang_tab", "tear_strip")],
    }
    cut_sig = []
    for kind in ("handle", "window", "hang"):
        inf = cut_info.get(kind)
        if inf and inf.get("custom"):
            cut_sig.extend([kind, round(inf["w"], 2), round(inf["h"], 2),
                            round(inf.get("x", 0.0), 2), round(inf.get("y", 0.0), 2)])
    if cut_sig:
        sig_obj["cut"] = cut_sig
    if opts.get("carry_handle", "none") != "none":
        # Plastic handle is a 3D mockup accessory only: keep the die-cut signature unchanged
        # when carry_handle == none, and tag the chosen handle colour when one is mounted.
        sig_obj["ch"] = opts["carry_handle"]
    if opts.get("handle_mount") == "dual_lock" and opts.get("handle_style") == "top_slot":
        # 2-hole snap-in lock changes the die-cut holes themselves (slot default keeps old signatures)
        sig_obj["hm"] = "dual_lock"
    if insert_doc.get("active"):
        ip = insert_doc["params"]
        if ip["mode"] == "cross":
            sig_obj["ins"] = ["cross", ip["rows"], ip["cols"], round(ip["height_pct"], 2),
                              round(ip["t"], 3), round(ip["clearance"], 2)]
        else:
            sig_obj["ins"] = ["tray", ip["shape"], round(ip["diameter"], 2), round(ip["cw"], 2),
                              round(ip["ch"], 2), ip["count"], round(ip["height_pct"], 2),
                              round(ip["t"], 3), round(ip["clearance"], 2)]
    sig_src = json.dumps(sig_obj, sort_keys=True)
    signature = hashlib.sha256(sig_src.encode("utf-8")).hexdigest()[:32]

    # ---- Phase 1: separated dimension types (cavity / score / blank / outer) + formula table
    outer_d = _spec.inner_to_outer(structure, Lin, Win, Hin, t)
    score_d = _spec.score_dims(structure, Lin, Win, Hin, t)
    gate = _spec.gate_for(structure, STRUCTURES)
    warnings = []
    board_warning = None
    if bchk.get("level") == "warn" and bchk.get("message"):
        board_warning = bchk["message"]
        warnings.append(board_warning)
    warnings.extend(_spec.blank_warnings(flat_w, flat_h))
    warnings.extend(_spec.dimension_warnings(structure, Lin, Win, Hin, t, board_key))
    # 2026-12-26: factory-confirmation / oversized states lock the paid download (Buy + API).
    production_block = _spec.production_block(structure, Lin, Win, Hin, t, board_key, flat_w, flat_h)
    formula_table = None
    if structure in _spec.PHASE1_CORE:
        rows, clamps, fwarn = _spec.formula_rows(structure, Lin, Win, Hin, t)
        warnings.extend(fwarn)
        cavity = {"L": r3(Lin), "W": r3(Win), "H": r3(Hin)}
        outer_t = {"L": r3(outer_d["L"]), "W": r3(outer_d["W"]), "H": r3(outer_d["H"])}
        dim_types = _spec.dimension_types(structure, cavity, outer_t, score_d, flat_w, flat_h, bleed)
        formula_table = {
            "single_source": "dieline/production_spec.py",
            "rows": rows,
            "clamps": clamps,
            "dims": dim_types,
            "warnings": list(warnings),
            "cores": [[r3(minx), r3(miny)], [r3(maxx), r3(maxy)]],
        }
    elif structure == "pillow-box" and res.get("pillow"):
        # 2026-12-26 P0: the static formula list said "Blank (L + 2E)" while the real blank is
        # L + E (the cut arc bows E/2 past each panel end) — a 19.5 mm mismatch at the default
        # 150×80×35. The table now carries the live values computed from the same pillow dict
        # the geometry uses, so the formula, the printed dims and the cut outline agree.
        pv = res["pillow"]
        cavity = {"L": r3(Lin), "W": r3(Win), "H": r3(Hin)}
        outer_t = {"L": r3(outer_d["L"]), "W": r3(outer_d["W"]), "H": r3(outer_d["H"])}
        p_rows = [
            {"label": "Panel flat width P", "formula": "2·R·asin((W/2)/R) + t, R = ((W/2)² + (H/2)²)/H",
             "value": "%s mm" % _spec._fmt_mm(pv["P"])},
            {"label": "End flap depth E", "formula": "H/2 + 2 (crease bows E/2 into the panel, cut outline bows E/2 out)",
             "value": "%s mm" % _spec._fmt_mm(pv["E"])},
            {"label": "Blank width", "formula": "L + E (one E/2 bow past each panel end)",
             "value": "%s mm" % _spec._fmt_mm(flat_w)},
            {"label": "Blank height", "formula": "2P + 10 (front + back panel + glue seam)",
             "value": "%s mm" % _spec._fmt_mm(flat_h)},
            {"label": "Glue seam", "formula": "10 mm strip along the back-panel top ridge",
             "value": "%s mm" % _spec._fmt_mm(pv["glue"])},
        ]
        formula_table = {
            "single_source": "dieline/geometry.py::_build_pillow",
            "rows": p_rows,
            "clamps": [],
            "dims": _spec.dimension_types(structure, cavity, outer_t, None, flat_w, flat_h, bleed),
            "warnings": list(warnings),
            "cores": [[r3(minx), r3(miny)], [r3(maxx), r3(maxy)]],
        }
    extra_dims = {}
    gd = res.get("gable")
    if gd:
        extra_dims["gable"] = {
            "body_H": r3(gd["body_H"]), "roof_H": r3(gd["roof_H"]), "handle_H": r3(gd["handle_H"]),
            "total_H": r3(gd["total_H"]), "body_outer_H": r3(gd["outer_body_H"]),
        }

    # ---- Phase 4 §6: unified NOTE block, SAFE boundary (3 mm inside the cut) and GRAIN arrow
    _sheet_w = flat_w + 2.0 * bleed
    _sheet_h = flat_h + 2.0 * bleed
    _board_short = BOARD_BY_KEY[board_key]["short"] if board_key else ("%.2f mm board" % t)
    _board_label = BOARD_BY_KEY[board_key]["label"] if board_key else ("custom board")
    _gen_date = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    _notes = [
        title,
        "Outer (max, DIM) %.1f × %.1f × %.1f mm · Blank %.1f × %.1f mm · Sheet size (blank + 2 × bleed) "
        "%.1f × %.1f mm · ParcelDie dieline v2.5 · %s" % (
            outer_d["L"], outer_d["W"], outer_d["H"], flat_w, flat_h, _sheet_w, _sheet_h, _gen_date),
        _spec.TOLERANCE_TEXT,
        _spec.FACE_VIEW_TEXT,
        _spec.GRAIN_TEXT + " — see GRAIN arrow · " + _spec.CREASE_RULE_TEXT,
        _spec.LAYER_TABLE_TEXT,
    ]
    _safe = []
    for part in parts:
        ppts = []
        for lp in cut_lines:
            if lp.get("part") == part:
                ppts.extend(lp["points"])
        if not ppts:
            continue
        sx0 = min(p[0] for p in ppts)
        sx1 = max(p[0] for p in ppts)
        sy0 = min(p[1] for p in ppts)
        sy1 = max(p[1] for p in ppts)
        inset = 3.0
        if sx1 - sx0 > 2.0 * inset + 1.0 and sy1 - sy0 > 2.0 * inset + 1.0:
            _safe.append({"points": [[r3(sx0 + inset), r3(sy0 + inset)], [r3(sx1 - inset), r3(sy0 + inset)],
                                     [r3(sx1 - inset), r3(sy1 - inset)], [r3(sx0 + inset), r3(sy1 - inset)]],
                          "closed": True, "part": part})
    _grain = {"x": r3(minx - margin * 0.45), "y1": r3(maxy), "y2": r3(miny),
              "label": "GRAIN / FLUTE ↕", "direction": "vertical", "reference": "parallel to H panels"}

    doc = {
        "ok": True,
        "structure": structure,
        "name": meta["name"],
        "code": meta["code"],
        "category": meta["category"],
        "params": {
            "L_in": r3(L), "W_in": r3(W), "H_in": r3(H), "units": units, "mode": mode,
            "t": r3(t), "board": board_key, "bleed": r3(bleed),
        },
        "dims": {
            "inner": {"L": r3(Lin), "W": r3(Win), "H": r3(Hin)},
            "cavity": {"L": r3(Lin), "W": r3(Win), "H": r3(Hin)},
            "score": ({"L": r3(score_d["L"]), "W": r3(score_d["W"])} if score_d else None),
            "blank": {"excl_bleed": {"L": r3(flat_w), "W": r3(flat_h)},
                      "incl_bleed": {"L": r3(flat_w + 2 * bleed), "W": r3(flat_h + 2 * bleed)}},
            "mfg": {"L": r3(Lin + t), "W": r3(Win + t), "H": r3(Hin + t)},
            "outer": {"L": r3(outer_d["L"]), "W": r3(outer_d["W"]), "H": r3(outer_d["H"])},
            "across_flats": r3(Win) if structure in _ACROSS_FLATS_FACTOR else None,
            **extra_dims,
        },
        "gate": gate,
        "production_block": production_block,
        "purchasable": bool(gate["sellable"] and production_block is None),
        "warnings": warnings,
        "board_check": {"level": bchk["level"], "message": bchk.get("message"),
                        "alternative": bchk.get("alternative")},
        "formula_table": formula_table,
        "sheet": {
            "w": r3(flat_w), "h": r3(flat_h), "minx": r3(minx), "miny": r3(miny), "maxx": r3(maxx), "maxy": r3(maxy),
            "margin": r3(margin), "page_w": r3(page_w), "page_h": r3(page_h),
            # Phase 4 §6.3 / T27: sheet size = blank bounding box + 2 × bleed (each axis)
            "blank_w": r3(flat_w), "blank_h": r3(flat_h),
            "sheet_w": r3(_sheet_w), "sheet_h": r3(_sheet_h),
            "bleed": r3(bleed), "trim_box": [r3(margin), r3(margin), r3(margin + flat_w), r3(margin + flat_h)],
            "bleed_box": [r3(margin - bleed), r3(margin - bleed), r3(margin + flat_w + bleed), r3(margin + flat_h + bleed)],
        },
        "notes": _notes,
        "grain": _grain,
        "version": "2.5",
        "generated": _gen_date,
        "options": {k: opts[k] for k in OPTION_VALUES},
        "cutouts": cut_info,
        "layers": {
            "cut": cut_lines,
            "holes": hole_lines,
            "fold": fold_lines,
            "bleed": bleed_lines,
            "perf": perf_lines,
            "film": film_layer,
            "glue": glue_layer,
            "safe": _safe,
            "annotations": ann,
        },
        "glue": {
            "count": len(glue_layer),
            "faces": [g_f["face"] for g_f in glue_layer],
            "area_mm2": round(sum(g_f["area_mm2"] for g_f in glue_layer), 1),
        },
        "face_labels": [
            {"id": fc["id"], "label": fc["label"], "part": fc["part"],
             "cx": r3(poly_centroid(fc["poly"])[0]), "cy": r3(poly_centroid(fc["poly"])[1])}
            for fc in faces if not fc.get("small")
        ],
        "stats": {
            "flat_w": r3(flat_w), "flat_h": r3(flat_h),
            "cut_length": r3(cut_len), "fold_length": r3(fold_len), "perf_length": r3(perf_len),
            "net_area_mm2": round(net_area, 1),
            "net_area_m2": round(net_area / 1e6, 5), "net_area_sqin": round(net_area / 645.16, 1),
            "blank_area_m2": round(flat_w * flat_h / 1e6, 4),
            "face_count": len(faces), "parts": len(parts),
        },
        "insert": insert_doc,
        "model": model,
        "signature": signature,
        "board": {"key": board_key, "label": BOARD_BY_KEY[board_key]["label"] if board_key else None,
                  "short": BOARD_BY_KEY[board_key]["short"] if board_key else None, "t": r3(t),
                  "family": BOARD_BY_KEY[board_key]["family"] if board_key else ("corrugated" if t >= 1.2 else "folding"),
                  "gsm": BOARD_BY_KEY[board_key].get("gsm") if board_key else None},
    }
    return doc


def build_dieline_model(layer_doc):
    """Return a fresh geometry doc for the given layer document (used by exporters)."""
    return layer_doc


def fold_check(doc, s=1.0):
    """Return per-face folded 3D vertices and the overall z range (y-up model coords)."""
    model = doc["model"]
    if model["type"] != "rig":
        return None
    folded = fold_transforms(model["faces"], s)
    offs = {p["id"]: p["offset"] for p in model["parts"]}
    out = {}
    for f in model["faces"]:
        ox, oy, oz = offs.get(f["part"], (0.0, 0.0, 0.0))
        out[f["id"]] = [(x + ox, y + oy, z + oz) for x, y, z in folded[f["id"]]]
    return out


# --------------------------------------------------------------------------- wave 1 expansion

from . import structures_wave1 as _wave1  # noqa: E402

if hasattr(_wave1, "SPECS"):
    _wave1.register()

# --------------------------------------------------------------------------- wave 2 expansion

from . import structures_wave2 as _wave2  # noqa: E402

if hasattr(_wave2, "SPECS"):
    _wave2.register()

# --------------------------------------------------------------------------- wave 3 expansion (final 100)

from . import structures_wave3 as _wave3  # noqa: E402

if hasattr(_wave3, "SPECS"):
    _wave3.register()

# --------------------------------------------------------------------------- wave 4 expansion (#101)

from . import structures_wave4 as _wave4  # noqa: E402

if hasattr(_wave4, "SPECS"):
    _wave4.register()

# --------------------------------------------------------------------------- wave 5 expansion (#102)

from . import structures_wave5 as _wave5  # noqa: E402

if hasattr(_wave5, "SPECS"):
    _wave5.register()

# --------------------------------------------------------------------------- receiving lock slits (29-box audit)

from . import lock_slits as _lock_slits  # noqa: E402
