"""ParcelDie Phase 0 + Phase 1 production spec — single source of truth.

Phase 0 (sales gate)
    Only structures whose ``code`` is an official FEFCO / ECMA code are verified and
    sellable. Everything else is ``Beta / preview only`` (free preview + watermarked PNG,
    paid download disabled).

Phase 1 (core 4 single-source formulas)
    ``mailer-box`` (FEFCO 0427), ``rsc-shipping-box`` (FEFCO 0201),
    ``straight-tuck-end`` (ECMA A20.20.03.03) and ``gable-box`` each get an explicit
    per-axis build-up. The numbers below are consumed by the geometry builders, the
    formula table UI, the sample files / exports and the tests — never duplicated.

All dimensions are millimetres.  ``t`` is the measured caliper of the board.
"""
from __future__ import annotations

import math

# --------------------------------------------------------------------------- Phase 0 gate

OFFICIAL_CODE_PREFIXES = ("FEFCO", "ECMA")
PHASE1_CORE = ("mailer-box", "rsc-shipping-box", "straight-tuck-end", "gable-box")
BETA_BADGE = "Beta / preview only"
BETA_BADGE_KO = "Beta / 미리보기 전용"

CUSTOM_T_MIN = 0.3
CUSTOM_T_MAX = 8.0

LARGE_DIE_W = 1600.0
LARGE_DIE_H = 1200.0

# --------------------------------------------------------------------------- catalog gate (2026-12-26 cleanup)
# Public catalog = structures whose spec is signed off (verified FEFCO/ECMA code) plus the
# reworked #102 cake-popup-handle-box (Beta notice kept). Every other structure is hidden from
# the default public catalog (home, /ko, /dielines, sitemap.xml); its builder code is kept
# intact and the page stays reachable only by direct URL (noindex, Beta / preview only).
# 2026-12-27: 1st reopen batch (8 reworked structures, eye-audited + geometry-audited) joins
# cake-popup-handle-box as Beta / preview only — none of them carries an official FEFCO/ECMA
# code, so the paid-download gate stays closed until an official code + spec is signed off.
# 2026-12-27: 2nd reopen batch (bakery / takeaway line, 8 structures, eye-audited + fine-grid
# geometry audit) joins the Beta / preview-only list the same way.
# 2026-12-28 promotion wave: gable-box (FEFCO 0217), two-piece-box (FEFCO 0300) and sleeve-box
# (FEFCO 0503) carry official codes now and are verified/sellable; the slugs stay listed here so
# the catalog keeps the same 29 public structures (16 verified + 13 Beta preview).
CATALOG_EXTRA_VISIBLE = (
    "cake-popup-handle-box",
    "gable-box",
    "two-piece-box",
    "sleeve-box",
    "drawer-box",
    "display-tray",
    "bottle-carrier-4",
    "burger-clamshell",
    "cupcake-carrier-4",
    "donut-flat-box",
    "egg-carton-6",
    "macaron-sleeve-tray",
    "sandwich-wedge",
    "hotdog-tray",
    "sushi-boat-tray",
    "noodle-takeout",
    "cake-slice-box",
)


def catalog_visible(slug, code=None) -> bool:
    return is_verified(code) or str(slug) in CATALOG_EXTRA_VISIBLE


def catalog_partition(structures) -> dict:
    """Split the registry (slug -> meta) into public-visible and hidden slug lists."""
    keys = list(structures.keys())
    visible = [s for s in keys if catalog_visible(s, structures[s].get("code"))]
    vis = set(visible)
    hidden = [s for s in keys if s not in vis]
    return {"visible": visible, "hidden": hidden, "visible_set": vis, "hidden_set": set(hidden)}


def production_block(structure, L, W, H, t, board_key, flat_w, flat_h):
    """Paid-download lock for sizes that require factory confirmation or exceed the standard die.

    Returns ``{"required": True, "code": ..., "message": ...}`` or ``None``. Used by the
    generator (Buy / paid export buttons disabled) and the export API (HTTP 400).
    """
    mn = min(L, W, H)
    mx = max(L, W, H)
    ratio = (mx / mn) if mn > 0 else 0.0
    # 2026-12-26 P0: a pillow box folds from two arcs of chord W and sagitta H/2. Once the
    # centre thickness H passes the face width W the sagitta exceeds the half-chord, the arc
    # stops being an arc (R < W/2) and no pillow closes — so H > W is not a sellable shape.
    if structure == "pillow-box" and float(H) > float(W) + 1e-9:
        return {
            "required": True, "code": "pillow_geometry_invalid",
            "H": _r(H), "W": _r(W),
            "message": ("Pillow box thickness H = %s mm is larger than the face width W = %s mm — a pillow "
                        "box needs H ≤ W (the two curved panels only close when the centre thickness is "
                        "smaller than the face width). Paid download is locked for this shape; free preview "
                        "stays free.") % (_fmt_mm(H), _fmt_mm(W)),
        }
    if ratio > ASPECT_CONFIRM_RATIO + 1e-9:
        return {
            "required": True, "code": "factory_confirmation_required", "ratio": _r(ratio, 1),
            "message": ("Aspect ratio 1:%.1f exceeds 1:10 — mandatory factory confirmation is required "
                        "before ordering, so the paid download is locked for this size. Free preview stays free." % ratio),
        }
    if float(flat_w) > LARGE_DIE_W + 1e-9 or float(flat_h) > LARGE_DIE_H + 1e-9:
        return {
            "required": True, "code": "large_die",
            "blank_w": _r(flat_w, 1), "blank_h": _r(flat_h, 1),
            "message": ("Blank %s × %s mm exceeds the standard %d × %d mm die sheet — split production / "
                        "factory confirmation is required, so the paid download is locked for this size. "
                        "Free preview stays free.") % (
                _fmt_mm(flat_w), _fmt_mm(flat_h), int(LARGE_DIE_W), int(LARGE_DIE_H)),
        }
    return None

# Phase 2 (§4) dimension validation defaults: every axis 20–2500 mm unless a structure sets
# a tighter floor / documented override below.
DIM_MIN_MM = 20.0
DIM_MAX_MM = 2500.0
ASPECT_WARN_RATIO = 6.0
ASPECT_CONFIRM_RATIO = 10.0
# Structure-specific floors (§4.1).
#   mailer-box H: §4.1 example floor is 15 mm (warned below it); the hard floor stays 10 mm so
#     the thin-mailer tuck clamp (T10, H=10) remains reachable and is reported as a warning.
#   straight-tuck-end W: 25 mm (§4.1 example).
STRUCTURE_MIN = {
    "mailer-box": {"H": 10.0},
    "straight-tuck-end": {"W": 25.0},
    # pharma blister carton: catalog preset 95 × 70 × 18 mm is a legitimate flat carton
    "blister-pharma-carton": {"H": 18.0},
    # 2026-12-28 FEFCO 0426 rebuild: 3 lock tongues at 0.25/0.50/0.75 L need L >= 60 mm so the
    # 12 mm minimum tongues and their base slots never overlap; the double front wall + corner
    # ears need W >= 50 and H >= 25.
    "flip-top-box": {"L": 60.0, "W": 50.0, "H": 25.0},
}
STRUCTURE_WARN_MIN = {
    "mailer-box": {"H": 15.0},
}

_AXIS_NAMES = {"L": "Length L", "W": "Width W", "H": "Height H"}


def _axis_floor(structure, axis):
    return float(STRUCTURE_MIN.get(structure, {}).get(axis, DIM_MIN_MM))


def dimension_range_errors(structure, L, W, H):
    """Phase 2 §4.1 — immediate input validation: 20–2500 mm default, structure floors tighter."""
    errs = []
    for axis, v in (("L", L), ("W", W), ("H", H)):
        lo = _axis_floor(structure, axis)
        if v > DIM_MAX_MM + 1e-9 or v < lo - 1e-9:
            errs.append({
                "code": "dimension_out_of_range", "axis": axis, "value": _r(v),
                "min": _r(lo), "max": DIM_MAX_MM,
                "message": ("%s = %s mm is outside the allowed range (%s–%d mm). "
                            "Enter a value between %s and %d mm.") % (
                    _AXIS_NAMES[axis], _fmt_mm(v), _fmt_mm(lo), int(DIM_MAX_MM),
                    _fmt_mm(lo), int(DIM_MAX_MM)),
            })
    return errs


def min_panel_width(structure, L, W, H, t):
    """Smallest load-bearing panel span (crease-to-crease / flap depth) in mm (§4.1).

    Tiny features such as the roll gap or a clamped tuck lip are NOT panels; the check protects
    wall / lid / flap panels that cannot be creased below max(10 mm, 4 × t).
    """
    if structure == "mailer-box":
        return min(W, H)
    if structure == "rsc-shipping-box":
        d = rsc_dims(L, W, H, t)
        return min(d["flap_depth"], H, d["long_panel"], d["short_panel"])
    return min(L, W, H)


def panel_width_error(structure, L, W, H, t):
    req = max(10.0, 4.0 * t)
    mp = min_panel_width(structure, L, W, H, t)
    if mp + 1e-9 < req:
        return {"min_panel": _r(mp), "required": _r(req),
                "message": ("A panel is %s mm wide — below the minimum max(10 mm, 4 × t) = %s mm "
                            "for %.2f mm board. Increase the box dimensions or choose a thinner board.") % (
                    _fmt_mm(mp), _fmt_mm(req), float(t))}
    return None


def rsc_eflute_size_block(structure, L, W, H, board_key, t):
    """§3.2 — E-Flute RSC over 900 mm is blocked (B/C-Flute recommended)."""
    is_eflute = board_key == "eflute" or (board_key is None and 1.2 <= float(t) < 2.5)
    if structure == "rsc-shipping-box" and is_eflute:
        mx = max(L, W, H)
        if mx > 900.0 + 1e-9:
            return ("E-Flute RSC over 900 mm (largest side %s mm) is blocked — use B-Flute (3.0 mm) "
                    "or C-Flute (4.0 mm) for a box this size.") % _fmt_mm(mx)
    return None


def dimension_warnings(structure, L, W, H, t, board_key=None):
    """§4.2 ratio warnings + §3.2 size-linked board warnings."""
    out = []
    mn = min(L, W, H)
    mx = max(L, W, H)
    ratio = (mx / mn) if mn > 0 else 0.0
    dims_txt = "%s × %s × %s mm" % (_fmt_mm(L), _fmt_mm(W), _fmt_mm(H))
    if ratio > ASPECT_CONFIRM_RATIO + 1e-9:
        out.append(
            "Aspect ratio 1:%.1f exceeds 1:10 (%s) — MANDATORY FACTORY CONFIRMATION REQUIRED before "
            "ordering: long thin panels bow and crease pull is uneven. Blocked unless the converter "
            "confirms the die in writing." % (ratio, dims_txt))
    elif ratio > ASPECT_WARN_RATIO + 1e-9:
        out.append(
            "Aspect ratio 1:%.1f exceeds 1:6 (%s) — long thin panels can bow or twist; confirm "
            "stiffness and sheet direction with your converter." % (ratio, dims_txt))
    is_eflute = board_key == "eflute" or (board_key is None and 1.2 <= float(t) < 2.5)
    is_bc = board_key == "bcflute" or (board_key is None and float(t) >= 5.0)
    is_paperboard = (board_key in ("fc300", "fc350", "fc400")) or (board_key is None and float(t) < 1.2)
    if structure == "rsc-shipping-box":
        if is_eflute and mx > 600.0 + 1e-9:
            out.append(
                "E-Flute RSC over 600 mm (largest side %s mm) — E-Flute RSC is rated for small, "
                "light cartons; confirm stiffness or move to B/C-Flute." % _fmt_mm(mx))
        if is_bc and mn < 200.0 - 1e-9:
            out.append(
                "BC-Flute RSC with a side under 200 mm (smallest %s mm) — 6 mm double-wall fold radius "
                "and slot gap are tight; test-fold first." % _fmt_mm(mn))
    if structure == "straight-tuck-end" and is_paperboard and (L > 150.0 + 1e-9 or H > 250.0 + 1e-9):
        out.append(
            "Paperboard Straight Tuck End stiffness warning: L %s mm / H %s mm — folding carton board "
            "over 150 mm length or 250 mm height can buckle; test-fit or use a thicker board." % (
                _fmt_mm(L), _fmt_mm(H)))
    if structure == "pillow-box" and H > W + 1e-9:
        out.append(
            "Pillow box thickness H = %s mm is larger than the face width W = %s mm — a pillow box requires "
            "H ≤ W (the two curved panels cannot close into a pillow above the face width). "
            "Paid download is locked for this shape." % (_fmt_mm(H), _fmt_mm(W)))
    if structure == "flip-top-box" and H > 0.85 * W + 1e-9:
        # 2026-12-28 FEFCO 0426 rebuild: the inner front panel folds down from the top hinge and
        # the lid closes over the top — the tray-style 0426 needs Height <= ~0.85 x Width.
        out.append(
            "FEFCO 0426 double self-locking front wall is a tray design: Height %s mm is more than "
            "0.85 × Width %s mm — the inner front panel is shortened so it clears the back wall and "
            "its lock tongues no longer reach the base slots. Use a Height ≤ %s mm, or switch to "
            "the FEFCO 0427 mailer / ECMA A20.20.03.03 straight tuck carton for tall boxes." % (
                _fmt_mm(H), _fmt_mm(W), _fmt_mm(0.85 * W)))
    if structure == "two-piece-box" and W > L + 1e-9:
        # 2026-12-28 FEFCO 0300 promotion: the official 0300 corner layout hangs the corner glue
        # panels on the SHORTER walls (B).  The base + lid builder always puts the four glue tabs
        # on the left / right walls (the W walls), so the layout only matches FEFCO 0300 when
        # Length ≥ Width — same rule and wording style as rsc_rows.
        out.append(
            "FEFCO 0300 places the corner glue panels on the shorter walls — Length must be ≥ Width "
            "(L %s mm < W %s mm). Swap L and W so the corner tabs sit on the short walls as the "
            "FEFCO 0300 drawing shows (otherwise the layout matches neither 0300 nor 0301)." % (
                _fmt_mm(L), _fmt_mm(W)))
    for axis, val in (("L", L), ("W", W), ("H", H)):
        wmin = STRUCTURE_WARN_MIN.get(structure, {}).get(axis)
        if wmin is not None and val < wmin - 1e-9:
            out.append(
                "%s = %s mm is below the %s mm production minimum for %s — %s." % (
                    _AXIS_NAMES[axis], _fmt_mm(val), _fmt_mm(wmin), structure,
                    "tuck clamp active" if structure == "mailer-box" else "confirm with the converter"))
    return out


# §1.2 cavity tolerance text — printed verbatim in the NOTES layer of every export.
TOLERANCE_TEXT = ("Tolerance: ±1.0 mm carton / ±1.5 mm E·B flute / ±2.0 mm C·BC flute "
                  "(cavity after assembly)")
FACE_VIEW_TEXT = ("View: INSIDE face up (printed outside face down) · all creases fold AWAY from the "
                  "viewer (mountain from inside / valley from printed side)")
GRAIN_TEXT = "Grain / flute direction: vertical ↕ (parallel to blank height / H panels)"
CREASE_RULE_TEXT = "Crease rule: factory standard applies (crease width/depth matched to board thickness)"
LAYER_TABLE = ("CUT", "CREASE", "GLUE", "BLEED", "SAFE", "DIMENSIONS", "NOTES", "GRAIN", "PERF")
LAYER_TABLE_TEXT = "Layers: CUT · CREASE · GLUE · BLEED · SAFE · DIMENSIONS · NOTES · GRAIN · PERF (when used)"

# verified spec definitions shipped in Phase 1 (still beta-gated unless FEFCO/ECMA-coded)
_SPEC_VERIFIED = set(PHASE1_CORE)


def official_code(code) -> str | None:
    c = str(code or "").strip()
    if c.startswith(OFFICIAL_CODE_PREFIXES):
        return c
    return None


def is_verified(code) -> bool:
    return official_code(code) is not None


def gate_for(code_or_slug: str, structures=None) -> dict:
    """Sales-gate descriptor for a structure code (or slug when ``structures`` is given)."""
    if structures is not None and code_or_slug in structures:
        code = structures[code_or_slug].get("code")
    else:
        code = code_or_slug
    verified = is_verified(code)
    return {
        "verified": bool(verified),
        "sellable": bool(verified),
        "beta": not verified,
        "badge": None if verified else BETA_BADGE,
        "badge_ko": None if verified else BETA_BADGE_KO,
        "reason": (None if verified
                   else "No verified FEFCO/ECMA code or signed-off mockup record yet — "
                        "free preview and watermarked PNG only."),
    }


def gate_summary(structures) -> dict:
    slugs = list(structures.keys())
    coded = [s for s in slugs if is_verified(structures[s].get("code"))]
    return {"total": len(slugs), "verified": len(coded), "beta": len(slugs) - len(coded),
            "coded": coded, "beta_slugs": [s for s in slugs if s not in set(coded)]}


# --------------------------------------------------------------------------- Phase 1 board matrix

# level: allow | warn | block.  message is shown to the user; block also disables export.
_BOARD_REASON_BC_MAILER = "BC-flute (6mm) double-wall mailer is not manufacturable."
_CORRUGATED_KEYS = {"eflute", "bflute", "cflute", "bcflute"}
_FOLDING_KEYS = {"fc300", "fc350", "fc400"}


def _board_family(board_key, t):
    if board_key in _CORRUGATED_KEYS:
        return "corrugated"
    if board_key in _FOLDING_KEYS:
        return "folding"
    return "corrugated" if t >= 1.2 else "folding"


def board_check(structure, board_key, t):
    """Return {"level": allow|warn|block, "message": str|None, "alternative": slug|None}."""
    fam = _board_family(board_key, t)
    tt = float(t)
    if structure == "mailer-box":
        if tt >= 4.0 or board_key in ("cflute", "bcflute"):
            if board_key == "bcflute" or abs(tt - 6.0) < 1e-6:
                return {"level": "block", "message": _BOARD_REASON_BC_MAILER, "alternative": "rsc-shipping-box"}
            return {"level": "block",
                    "message": "C-Flute (4mm) double-wall mailer is not a supported build — "
                               "the rolled side wall would add 18 mm per side.", "alternative": "rsc-shipping-box"}
        if fam == "folding":
            return {"level": "warn",
                    "message": "Folding board is light for the double-roll side wall — stiffness may be too low (E-Flute recommended).",
                    "alternative": None}
        if tt > 1.5:  # B-Flute and between
            g = 2.5 * tt
            s_side = 2 * tt + g
            return {"level": "warn",
                    "message": "B-Flute (%.1fmm) widens the double-roll side wall: s_side = 2t + 2.5t = %.2f mm per side "
                               "(+%.1f mm to outer length)." % (tt, s_side, 2 * s_side),
                    "alternative": None}
        return {"level": "allow", "message": None, "alternative": None}
    if structure == "rsc-shipping-box":
        if fam == "folding":
            return {"level": "block",
                    "message": "Folding carton board (%.2fmm) cannot be used for an RSC shipping carton — "
                               "RSC is a corrugated structure. Use the Straight Tuck End carton (straight-tuck-end) for small folding cartons."
                               % tt, "alternative": "straight-tuck-end"}
        return {"level": "allow", "message": None, "alternative": None}
    if structure == "straight-tuck-end":
        if fam == "corrugated" or tt >= 1.2:
            name = {"eflute": "E-Flute (1.5mm)", "bflute": "B-Flute (3mm)", "cflute": "C-Flute (4mm)",
                    "bcflute": "BC-Flute (6mm)"}.get(board_key, "Corrugated board (%.1fmm)" % tt)
            return {"level": "block",
                    "message": "%s cannot be used for a Straight Tuck End carton — the tuck-in closure is folding-carton only."
                               % name, "alternative": "tuck-end-carton"}
        return {"level": "allow", "message": None, "alternative": None}
    if structure == "gable-box":
        if fam == "corrugated" and (tt > 1.5 or board_key in ("bflute", "cflute", "bcflute")):
            name = {"bflute": "B-Flute (3mm)", "cflute": "C-Flute (4mm)", "bcflute": "BC-Flute (6mm)"}.get(
                board_key, "Corrugated board (%.1fmm)" % tt)
            return {"level": "block",
                    "message": "%s cannot fold the gable roof and handle — use folding board or E-Flute." % name,
                    "alternative": None}
        if fam == "corrugated":
            return {"level": "warn",
                    "message": "E-Flute (1.5mm) gable box: roof fold radius is tight — test-fold the gable ends before a run.",
                    "alternative": None}
        return {"level": "allow", "message": None, "alternative": None}
    if structure == "pillow-box":
        if fam == "corrugated" or tt >= 1.2:
            return {"level": "block",
                    "message": "Corrugated board cannot be curved into a pillow box — folding carton board only.",
                    "alternative": None}
        return {"level": "allow", "message": None, "alternative": None}
    return {"level": "allow", "message": None, "alternative": None}


# --------------------------------------------------------------------------- helpers

def _r(v, nd=2):
    return round(float(v) + 0.0, nd)


def clamp_info(name, expr, raw, lo, hi, value, note=""):
    active = abs(value - raw) > 1e-9
    return {"name": name, "expr": expr, "raw": _r(raw), "lo": _r(lo), "hi": _r(hi),
            "value": _r(value), "active": bool(active), "note": note}


def _clamp(v, lo, hi):
    return max(lo, min(v, hi))


# --------------------------------------------------------------------------- mailer-box (FEFCO 0427)

MAILER_ROLL_FACTOR = 2.5
MAILER_TUCK_MIN = 8.0
MAILER_TUCK_BACK = 2.0


def mailer_dims(L, W, H, t):
    """Per-axis build-up for FEFCO 0427.  L = left-right, W = front-back, H = wall height."""
    g = MAILER_ROLL_FACTOR * t
    s_side = 2.0 * t + g
    base_L = L + 2.0 * (t + g)
    base_W = W
    wall_H = H + t
    back_wall_H = H + t
    front_wall_H = H + t
    # FEFCO 0427: the lid lands on the front wall and its tuck flap slides down INSIDE it.
    # The front wall plane sits W from the back wall hinge, so the lid must stop one board
    # thickness short of it (W − t) — with W + t the tuck folded down on the OUTSIDE of the
    # front wall (audit 2026-12-26: tuck plane 1.5 mm outside the wall).
    lid_d = W - t
    tuck_w = max(20.0, L - 2.0 * t - 3.0)
    tuck_raw = H - 2.0 * t - MAILER_TUCK_BACK
    tuck_hi = max(MAILER_TUCK_MIN, H)
    tuck_d = _clamp(tuck_raw, MAILER_TUCK_MIN, tuck_hi)
    tabs = 0.0
    tab_l = min(5.0, max(1.0, 0.4 * (H - t)))
    inner_body = wall_H - tab_l
    tab_w = min(22.0, max(8.0, 0.16 * base_W))
    lid_ear_len = max(10.0, lid_d - 3.0 * t)      # along lid depth
    lid_ear_drop = max(8.0, H)                      # hang-down length outside the rolled wall
    ear_len = max(6.0, H - 2.0 * t)
    ear_out = max(6.0, H)
    return {
        "g": g, "s_side": s_side,
        "base_L": base_L, "base_W": base_W,
        "wall_H": wall_H, "back_wall_H": back_wall_H, "front_wall_H": front_wall_H,
        "inner_body": inner_body, "tab_l": tab_l, "tab_w": tab_w,
        "lid_d": lid_d, "tuck_w": tuck_w, "tuck_d": tuck_d,
        "tuck_raw": tuck_raw, "tuck_hi": tuck_hi,
        "lid_ear_len": lid_ear_len, "lid_ear_drop": lid_ear_drop,
        "ear_len": ear_len, "ear_out": ear_out,
        "outer_L": L + 2.0 * s_side, "outer_W": W + 2.0 * t, "outer_H": H + 2.0 * t,
        "clamps": [clamp_info("tuck_d", "clamp(H − 2t − 2, 8.0, max(8, H))", tuck_raw,
                              MAILER_TUCK_MIN, tuck_hi, tuck_d,
                              "Minimum tuck flap depth 8.0 mm keeps the tuck inside the front wall.")],
    }


# --------------------------------------------------------------------------- rsc-shipping-box (FEFCO 0201)

RSC_SLOT_GAP_MIN = 3.0
RSC_GLUE_MIN = 30.0
RSC_GLUE_MAX = 50.0


def rsc_dims(L, W, H, t):
    slot_gap = max(RSC_SLOT_GAP_MIN, 1.0 * t)
    # Flaps hinge on the OUTER panels (score-to-score width W + t), so their depth is measured
    # against the outer width: (W + t) / 2 → the opposing major flaps MEET on the top/bottom
    # centreline.  (W − slot_gap)/2 left a 6 mm open slot; (W + t − slot_gap)/2 still left a
    # 3 mm slit.  slot_gap trims the flap WIDTH (the corner slot), not the depth.
    flap_depth = (W + t) / 2.0
    glue_raw = 8.0 * t
    glue_tab = _clamp(glue_raw, RSC_GLUE_MIN, RSC_GLUE_MAX)
    long_panel = L + t
    short_panel = W + t
    blank_H = 2.0 * flap_depth + H
    blank_L = glue_tab + 2.0 * (long_panel + short_panel)
    return {
        "slot_gap": slot_gap, "flap_depth": flap_depth,
        "glue_tab": glue_tab, "glue_raw": glue_raw,
        "long_panel": long_panel, "short_panel": short_panel,
        "body_H": H, "blank_H": blank_H, "blank_L": blank_L,
        "major_w": long_panel - slot_gap, "minor_w": short_panel - slot_gap,
        "outer_L": L + 2.0 * t, "outer_W": W + 2.0 * t, "outer_H": H + 2.0 * t,
        "clamps": [clamp_info("glue_tab", "clamp(8t, 30.0, 50.0)", glue_raw,
                              RSC_GLUE_MIN, RSC_GLUE_MAX, glue_tab,
                              "Corrugated RSC glue tab range.")],
    }


# --------------------------------------------------------------------------- straight-tuck-end (ECMA A20.20.03.03)

STE_GLUE_MIN = 10.0
STE_GLUE_MAX = 15.0
STE_SLOT_MIN = 2.0
STE_TUCK_MIN = 12.0
STE_TUCK_MAX = 25.0


def ste_dims(L, W, H, t):
    glue_raw = 0.18 * W
    glue_tab = _clamp(glue_raw, STE_GLUE_MIN, STE_GLUE_MAX)
    score_L = L + t
    score_W = W + t
    body_H = H + t
    closure_d = W
    slot_gap = max(STE_SLOT_MIN, 2.0 * t)
    dust_raw = (W - slot_gap) / 2.0 - t
    dust_cap = (L - slot_gap) / 2.0
    dust_depth = max(1.0, min(dust_raw, dust_cap))
    edge_clear = max(1.0, 1.5 * t)
    tuck_w = max(10.0, L - 2.0 * edge_clear)
    tuck_raw = 0.35 * H
    tuck_d = _clamp(tuck_raw, STE_TUCK_MIN, STE_TUCK_MAX)
    blank_W = glue_tab + 2.0 * (score_L + score_W)
    return {
        "glue_tab": glue_tab, "glue_raw": glue_raw,
        "score_L": score_L, "score_W": score_W, "body_H": body_H,
        "closure_d": closure_d, "slot_gap": slot_gap,
        "dust_depth": dust_depth, "dust_raw": dust_raw, "dust_cap": dust_cap,
        "edge_clear": edge_clear, "tuck_w": tuck_w, "tuck_d": tuck_d, "tuck_raw": tuck_raw,
        "blank_W": blank_W,
        "outer_L": L + 2.0 * t, "outer_W": W + 2.0 * t, "outer_H": H + 2.0 * t,
        "clamps": [
            clamp_info("glue_tab", "clamp(0.18W, 10.0, 15.0)", glue_raw, STE_GLUE_MIN, STE_GLUE_MAX, glue_tab,
                       "Folding-carton glue tab range."),
            clamp_info("tuck_d", "clamp(0.35H, 12.0, 25.0)", tuck_raw, STE_TUCK_MIN, STE_TUCK_MAX, tuck_d,
                       "Tuck insertion depth."),
            clamp_info("dust_depth", "min((W − slot_gap)/2 − t, (L − slot_gap)/2)", dust_raw, 1.0, dust_cap,
                       dust_depth, "Opposing dust flaps must not overlap."),
        ],
    }


# --------------------------------------------------------------------------- gable-box

def gable_dims(L, W, H, t):
    Wm = W + t
    Lm = L + t
    rise = max(18.0, 0.5 * W)
    half = Wm / 2.0
    roof_len = math.hypot(rise, half)
    alpha = math.atan2(rise, half)
    roof_ang = 90.0 - math.degrees(alpha)
    handle_raw = 0.55 * Wm
    handle_h = min(60.0, max(25.0, handle_raw))
    body_H = H + t                    # wall panel height (folded wall rise from the base)
    roof_H = rise                     # folded roof vertical rise above the wall top
    handle_H = handle_h               # folded handle height above the ridge
    total_H = body_H + roof_H + handle_H
    return {
        "Lm": Lm, "Wm": Wm, "body_H": body_H, "roof_H": roof_H, "handle_H": handle_H,
        "total_H": total_H, "rise": rise, "half": half, "roof_len": roof_len,
        "alpha": alpha, "roof_ang": roof_ang, "handle_h": handle_h,
        "outer_body_H": H + 2.0 * t,
        "outer_L": L + 2.0 * t, "outer_W": W + 2.0 * t,
        "clamps": [clamp_info("handle_h", "clamp(0.55·(W + t), 25.0, 60.0)", handle_raw, 25.0, 60.0, handle_h,
                              "Handle panel height above the roof ridge.")],
    }


# --------------------------------------------------------------------------- outer <-> inner conversion

def inner_to_outer(structure, L, W, H, t):
    """Outer (max assembled) dimensions from cavity dimensions."""
    if structure == "mailer-box":
        g = MAILER_ROLL_FACTOR * t
        s_side = 2.0 * t + g
        return {"L": L + 2.0 * s_side, "W": W + 2.0 * t, "H": H + 2.0 * t}
    if structure == "gable-box":
        gd = gable_dims(L, W, H, t)
        return {"L": gd["outer_L"], "W": gd["outer_W"], "H": gd["total_H"]}
    if structure == "two-piece-box":
        # 2026-12-27 audit: the lid (inner = base outer + 0.8 clr, own wall t each side) is the
        # outermost part — the generic L+2t understated the assembled DIM box by t + 0.8 mm/axis.
        clr = 0.8
        return {"L": L + 4.0 * t + clr, "W": W + 4.0 * t + clr, "H": H + 2.0 * t + clr}
    if structure == "drawer-box":
        # sleeve wraps the tray with 1.2 mm clearance per axis and adds its own wall t.
        clr = 1.2
        return {"L": L + 3.0 * t + 2.0 * clr, "W": W + 3.0 * t + 2.0 * clr, "H": H + 3.0 * t + 2.0 * clr}
    if structure == "cupcake-carrier-4":
        # dome lid overhangs the base walls by 3 mm per side (clr = 3.0 in the builder).
        clr = 3.0
        return {"L": L + 2.0 * t + 2.0 * clr, "W": W + 2.0 * t + 2.0 * clr, "H": H + 2.0 * t}
    if structure == "macaron-sleeve-tray":
        # 2026-12-27 batch-2 audit: the outer sleeve wraps the tray with 1.6 mm clearance per
        # side (clr = 1.6 in the builder) and is the outermost part — the generic L+2t understated
        # the assembled sleeve by 2.7 mm per axis.
        clr = 1.6
        return {"L": L + 1.0 * t + 2.0 * clr, "W": W + 1.0 * t + 2.0 * clr, "H": H + 1.0 * t + 2.0 * clr}
    return {"L": L + 2.0 * t, "W": W + 2.0 * t, "H": H + 2.0 * t}


def outer_to_inner(structure, Lv, Wv, Hv, t):
    """Cavity dimensions from outer dimensions (the inverse of inner_to_outer)."""
    if structure == "mailer-box":
        # FEFCO 0427: the rolled double side wall is 2t + g (g = 2.5t) per side, not 2t.
        g = MAILER_ROLL_FACTOR * t
        s_side = 2.0 * t + g
        return Lv - 2.0 * s_side, Wv - 2.0 * t, Hv - 2.0 * t
    if structure == "gable-box":
        Lin = Lv - 2.0 * t
        Win = Wv - 2.0 * t
        # roof rise and handle height depend on cavity W only
        Wm = Win + t
        rise = max(18.0, 0.5 * Win)
        handle_h = min(60.0, max(25.0, 0.55 * Wm))
        body_H = Hv - rise - handle_h
        return Lin, Win, body_H - t
    if structure == "two-piece-box":
        clr = 0.8
        return Lv - 4.0 * t - clr, Wv - 4.0 * t - clr, Hv - 2.0 * t - clr
    if structure == "drawer-box":
        clr = 1.2
        return Lv - 3.0 * t - 2.0 * clr, Wv - 3.0 * t - 2.0 * clr, Hv - 3.0 * t - 2.0 * clr
    if structure == "cupcake-carrier-4":
        clr = 3.0
        return Lv - 2.0 * t - 2.0 * clr, Wv - 2.0 * t - 2.0 * clr, Hv - 2.0 * t
    if structure == "macaron-sleeve-tray":
        clr = 1.6
        return Lv - t - 2.0 * clr, Wv - t - 2.0 * clr, Hv - t - 2.0 * clr
    return Lv - 2.0 * t, Wv - 2.0 * t, Hv - 2.0 * t


# --------------------------------------------------------------------------- formula table rows

def _row(label, formula, value=None, face=None, w=None, h=None, clamp=None):
    r = {"label": label, "formula": formula}
    if value is not None:
        r["value"] = value
    if face:
        r["face"] = face
    if w is not None:
        r["w"] = _r(w)
    if h is not None:
        r["h"] = _r(h)
    if clamp is not None:
        r["clamp"] = clamp
    return r


def _fmt_mm(v):
    s = ("%.2f" % float(v)).rstrip("0").rstrip(".")
    return s or "0"


def _dims_row(label, formula, w, h, face):
    return _row(label, formula, "%s × %s mm" % (_fmt_mm(w), _fmt_mm(h)), face=face, w=w, h=h)


def mailer_rows(L, W, H, t):
    d = mailer_dims(L, W, H, t)
    rows = [
        _row("Side double-roll wall (per side)", "s_side = 2t + g · g = 2.5t",
             "s_side %s mm · g %s mm" % (_fmt_mm(d["s_side"]), _fmt_mm(d["g"]))),
        _dims_row("Base panel", "L + 2(t + g) × W", d["base_L"], d["base_W"], "base"),
        _dims_row("Back wall", "base_L × (H + t)", d["base_L"], d["back_wall_H"], "back"),
        _dims_row("Lid", "base_L × (W − t)", d["base_L"], d["lid_d"], "lid"),
        _dims_row("Front tuck flap", "max(20, L − 2t − 3) × clamp(H − 2t − 2, 8.0, max(8, H))",
                  d["tuck_w"], d["tuck_d"], "tuck"),
        _dims_row("Front wall", "base_L × (H + t)", d["base_L"], d["front_wall_H"], "front"),
        _dims_row("Outer wall ×2", "(H + t) × W", d["wall_H"], d["base_W"], "wl_outer"),
        _dims_row("Roll ×2", "g = 2.5t × W", d["g"], d["base_W"], "wl_roll"),
        _dims_row("Inner wall ×2 (incl. lock tabs)", "(H + t) × W", d["wall_H"], d["base_W"], "wl_inner"),
        _row("Lock tab ×4", "tab_l = clamp(0.4(H − t), 1, 5) × tab_w = clamp(0.16W, 8, 22)",
             "tab_l %s mm · tab_w %s mm" % (_fmt_mm(d["tab_l"]), _fmt_mm(d["tab_w"]))),
        _dims_row("Lid ear ×2 (outside the roll wall)", "H × (W − t − 3t)",
                  d["lid_ear_drop"], d["lid_ear_len"], "lid_ear_l"),
        _dims_row("Corner ear ×4", "H outward × (H − 2t)",
                  d["ear_out"], d["ear_len"], "front_ear_l"),
        _row("Intrusion: front tuck into cavity H", "tuck_d = clamp(H − 2t − 2, 8.0, max(8, H))",
             "%s mm" % _fmt_mm(d["tuck_d"])),
        _row("Intrusion: lid ears into cavity W", "0 mm — ears fold outside the rolled side wall", "0 mm"),
    ]
    clamps = d["clamps"]
    warnings = []
    for c in clamps:
        if c["active"]:
            warnings.append(
                "Thin mailer: %s clamp active — raw %s mm raised to %s mm ([%s, %s]). "
                "The tuck flap is deeper than the H − 2t − 2 allowance." % (
                    c["name"], _fmt_mm(c["raw"]), _fmt_mm(c["value"]), _fmt_mm(c["lo"]), _fmt_mm(c["hi"])))
    return rows, clamps, warnings


def rsc_rows(L, W, H, t):
    d = rsc_dims(L, W, H, t)
    rows = [
        _row("Slot gap (all flaps)", "max(3.0, 1.0t)", "%s mm" % _fmt_mm(d["slot_gap"])),
        _row("Flap depth (major = minor)", "(W + t) / 2", "%s mm" % _fmt_mm(d["flap_depth"])),
        _dims_row("Major flap (front) — top", "(L + t − slot_gap) × (W + t)/2",
                  d["major_w"], d["flap_depth"], "tf1"),
        _dims_row("Minor flap (side) — top", "(W + t − slot_gap) × (W + t)/2",
                  d["minor_w"], d["flap_depth"], "tf2"),
        _dims_row("Body panel — front", "(L + t) × H", d["long_panel"], d["body_H"], "p1"),
        _dims_row("Body panel — side", "(W + t) × H", d["short_panel"], d["body_H"], "p2"),
        _row("Glue tab", "clamp(8t, 30.0, 50.0)",
             "%s mm wide × %s mm tall" % (_fmt_mm(d["glue_tab"]), _fmt_mm(d["body_H"]))),
        _row("Blank height", "2 × flap_depth + H", "%s mm" % _fmt_mm(d["blank_H"])),
        _row("Blank width", "glue_tab + 2 × ((L + t) + (W + t))", "%s mm" % _fmt_mm(d["blank_L"])),
        _row("Outer", "cavity + 2t on every axis (incl. flap stack)",
             "%s × %s × %s mm" % (_fmt_mm(d["outer_L"]), _fmt_mm(d["outer_W"]), _fmt_mm(d["outer_H"]))),
    ]
    clamps = d["clamps"]
    warnings = []
    if W > L:
        warnings.append("RSC flap design assumes Length ≥ Width — swap L and W so the flaps meet cleanly.")
    return rows, clamps, warnings


def ste_rows(L, W, H, t):
    d = ste_dims(L, W, H, t)
    rows = [
        _row("Glue tab", "clamp(0.18W, 10.0, 15.0)", "%s mm" % _fmt_mm(d["glue_tab"])),
        _dims_row("Glue tab panel", "clamp(0.18W, 10.0, 15.0) × (H + t)",
                  d["glue_tab"], d["body_H"], "glue"),
        _dims_row("Front panel", "(L + t) × (H + t)", d["score_L"], d["body_H"], "front"),
        _dims_row("Side panel", "(W + t) × (H + t)", d["score_W"], d["body_H"], "side_l"),
        _dims_row("Top closure", "(L + t) × W", d["score_L"], d["closure_d"], "top_closure"),
        _dims_row("Top tuck flap", "(L − 2·max(1, 1.5t)) × clamp(0.35H, 12, 25)",
                  d["tuck_w"], d["tuck_d"], "top_tuck"),
        _dims_row("Dust flap ×4", "(W + t) × min((W − slot_gap)/2 − t, (L − slot_gap)/2)",
                  d["score_W"], d["dust_depth"], "top_dust_side_l"),
        _row("Slot gap", "max(2.0, 2t)", "%s mm" % _fmt_mm(d["slot_gap"])),
        _row("Dust depth", "min((W − slot_gap)/2 − t, (L − slot_gap)/2)", "%s mm" % _fmt_mm(d["dust_depth"])),
        _row("Blank width", "glue_tab + 2 × ((L + t) + (W + t))", "%s mm" % _fmt_mm(d["blank_W"])),
        _dims_row("Bottom tuck flap", "(L − 2·max(1, 1.5t)) × clamp(0.35H, 12, 25)",
                  d["tuck_w"], d["tuck_d"], "bot_tuck"),
    ]
    return rows, d["clamps"], []


def gable_rows(L, W, H, t):
    d = gable_dims(L, W, H, t)
    rows = [
        _row("Body height (outer, body walls only)", "body_H(outer) = H + 2t", "%s mm" % _fmt_mm(d["outer_body_H"])),
        _row("Body wall panel (folded wall rise)", "H + t", "%s mm" % _fmt_mm(d["body_H"])),
        _row("Roof rise", "roof_H = max(18, 0.5W)", "%s mm" % _fmt_mm(d["roof_H"])),
        _row("Handle height", "handle_H = clamp(0.55·(W + t), 25, 60)", "%s mm" % _fmt_mm(d["handle_H"])),
        _row("Total height (DIM)", "total_H = (H + t) + roof_H + handle_H (folded geometry)", "%s mm" % _fmt_mm(d["total_H"])),
        _dims_row("Front / back wall", "(L + t) × (H + t)", d["Lm"], d["body_H"], "front"),
        _dims_row("Roof panel ×2", "(L + t) × √(roof_H² + ((W + t)/2)²)",
                  d["Lm"], d["roof_len"], "roof_front"),
        _dims_row("Handle panel ×2", "(L + t) × clamp(0.55·(W + t), 25, 60)",
                  d["Lm"], d["handle_h"], "handle_front"),
        _dims_row("Gable end ×2", "(W + t) × roof_H", d["Wm"], d["roof_H"], "gable_end_side_l"),
        _row("Roof fold angle", "90° − atan(roof_H / ((W + t)/2))", "%.2f°" % d["roof_ang"]),
    ]
    return rows, d["clamps"], []


_ROW_BUILDERS = {
    "mailer-box": mailer_rows,
    "rsc-shipping-box": rsc_rows,
    "straight-tuck-end": ste_rows,
    "gable-box": gable_rows,
}


def formula_rows(structure, L, W, H, t):
    fn = _ROW_BUILDERS.get(structure)
    if fn is None:
        return None, [], []
    return fn(L, W, H, t)


def score_dims(structure, L, W, H, t):
    """Crease-to-crease panel span (2D) for the formula table's dimension-type block."""
    if structure == "mailer-box":
        d = mailer_dims(L, W, H, t)
        return {"L": _r(d["base_L"]), "W": _r(d["base_W"])}
    if structure == "rsc-shipping-box":
        d = rsc_dims(L, W, H, t)
        return {"L": _r(d["blank_L"] - d["glue_tab"]), "W": _r(d["body_H"])}
    if structure == "straight-tuck-end":
        d = ste_dims(L, W, H, t)
        return {"L": _r(d["blank_W"] - d["glue_tab"]), "W": _r(d["body_H"])}
    if structure == "gable-box":
        d = gable_dims(L, W, H, t)
        # panel chain width = blank width − glue tab (glue = clamp(0.18·(W+t)...) from the builder)
        glue = min(16.0, max(10.0, 0.18 * (W + t)))
        return {"L": _r(2.0 * (d["Lm"] + d["Wm"])), "W": _r(d["body_H"]), "glue_tab": _r(glue)}
    return None


def dimension_types(structure, cavity, outer, score, flat_w, flat_h, bleed):
    out = [
        {"key": "cavity", "label": "Cavity (inside usable)",
         "value": "%s × %s × %s mm" % (_fmt_mm(cavity["L"]), _fmt_mm(cavity["W"]), _fmt_mm(cavity["H"])),
         "dims": cavity},
    ]
    if score is not None:
        out.append({"key": "score", "label": "Score (crease-to-crease)",
                    "value": "%s × %s mm" % (_fmt_mm(score["L"]), _fmt_mm(score["W"])), "dims": score})
    out += [
        {"key": "blank", "label": "Blank (excl. bleed)",
         "value": "%s × %s mm" % (_fmt_mm(flat_w), _fmt_mm(flat_h)),
         "dims": {"L": _r(flat_w), "W": _r(flat_h)}},
        {"key": "blank_bleed", "label": "Blank (incl. bleed)",
         "value": "%s × %s mm" % (_fmt_mm(flat_w + 2 * bleed), _fmt_mm(flat_h + 2 * bleed)),
         "dims": {"L": _r(flat_w + 2 * bleed), "W": _r(flat_h + 2 * bleed)}},
        {"key": "outer", "label": "Outer (max assembled, DIM)",
         "value": "%s × %s × %s mm" % (_fmt_mm(outer["L"]), _fmt_mm(outer["W"]), _fmt_mm(outer["H"])),
         "dims": outer},
    ]
    return out


def blank_warnings(flat_w, flat_h):
    out = []
    if flat_w > LARGE_DIE_W or flat_h > LARGE_DIE_H:
        out.append(
            "Large die / split production required: blank %s × %s mm exceeds the standard %d × %d mm sheet — "
            "confirm die size and sheet format with the converter before ordering." % (
                _fmt_mm(flat_w), _fmt_mm(flat_h), int(LARGE_DIE_W), int(LARGE_DIE_H)))
    return out
