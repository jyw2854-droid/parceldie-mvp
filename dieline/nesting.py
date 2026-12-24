"""ParcelDie sheet nesting / imposition yield calculator.

Evaluates both 0° and 90° orientations of a blank bounding box on a press sheet (plus a
guillotine "mixed rows" check that stacks rows of 0° blanks and rows of 90° blanks when the
leftover strip is large enough to hold a rotated row) and returns ups, utilisation, waste,
sheets needed (with an optional makeready buffer) and a clean box layout for the SVG diagram.
"""
from __future__ import annotations

import math

SHEET_PRESETS = [
    {"key": "sra3", "label": "SRA3 450 × 320", "w": 450.0, "h": 320.0},
    {"key": "a2", "label": "A2 594 × 420", "w": 594.0, "h": 420.0},
    {"key": "a1", "label": "A1 841 × 594", "w": 841.0, "h": 594.0},
    {"key": "b2", "label": "B2 707 × 500", "w": 707.0, "h": 500.0},
    {"key": "b1", "label": "B1 1000 × 707", "w": 1000.0, "h": 707.0},
    {"key": "mm700x1000", "label": "700 × 1000 mm", "w": 700.0, "h": 1000.0},
    {"key": "in28x40", "label": "28 × 40 in (711 × 1016 mm)", "w": 711.2, "h": 1016.0},
    {"key": "custom", "label": "Custom sheet…", "w": 0.0, "h": 0.0},
]
PRESET_BY_KEY = {p["key"]: p for p in SHEET_PRESETS}


class NestError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _r(v, nd=2):
    return round(float(v) + 0.0, nd)


def _num(v, name, lo, hi, default=None, required=True):
    if v is None or v == "":
        if default is not None:
            return float(default)
        if required:
            raise NestError("bad_" + name, "%s is required." % name.replace("_", " "))
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        if default is not None:
            return float(default)
        raise NestError("bad_" + name, "%s must be a number." % name.replace("_", " "))
    if not math.isfinite(f):
        if default is not None:
            return float(default)
        raise NestError("bad_" + name, "%s must be a finite number." % name.replace("_", " "))
    return max(lo, min(hi, f))


def _pack_grid(usable_w, usable_h, bw, bh, gap):
    cols = int(math.floor((usable_w + gap + 1e-9) / (bw + gap)))
    rows = int(math.floor((usable_h + gap + 1e-9) / (bh + gap)))
    cols = max(0, cols)
    rows = max(0, rows)
    return cols, rows, cols * rows


def _pack_mixed(usable_w, usable_h, bw, bh, gap, first_rot):
    """Guillotine row split: `first_rot` rows on top, the other orientation below them."""
    d1 = (bh, bw) if first_rot else (bw, bh)
    d2 = (bw, bh) if first_rot else (bh, bw)
    cols1 = int(math.floor((usable_w + gap + 1e-9) / (d1[0] + gap)))
    cols2 = int(math.floor((usable_w + gap + 1e-9) / (d2[0] + gap)))
    if cols1 <= 0 and cols2 <= 0:
        return {"ups": 0, "rows": []}
    max_r1 = int(math.floor((usable_h + gap + 1e-9) / (d1[1] + gap))) if cols1 > 0 else 0
    best = {"ups": 0, "rows": []}
    for r1 in range(0, max_r1 + 1):
        used = r1 * (d1[1] + gap)
        rem = usable_h - used
        r2 = 0
        if cols2 > 0 and rem > 0:
            r2 = int(math.floor((rem + gap + 1e-9) / (d2[1] + gap)))
        ups = r1 * cols1 + r2 * cols2
        if ups > best["ups"]:
            rows = []
            for i in range(r1):
                rows.append({"rot": 90 if first_rot else 0, "w": d1[0], "h": d1[1], "count": cols1,
                             "y": i * (d1[1] + gap)})
            y2 = r1 * (d1[1] + gap)
            for j in range(r2):
                rows.append({"rot": 0 if first_rot else 90, "w": d2[0], "h": d2[1], "count": cols2,
                             "y": y2 + j * (d2[1] + gap)})
            best = {"ups": ups, "rows": rows}
    return best


def _layout_boxes(rows, usable_x, usable_y, gap):
    boxes = []
    for ri, row in enumerate(rows):
        for c in range(row["count"]):
            boxes.append({
                "x": _r(usable_x + c * (row["w"] + gap), 2), "y": _r(usable_y + row["y"], 2),
                "w": _r(row["w"], 2), "h": _r(row["h"], 2), "rot": row["rot"], "row": ri, "col": c,
            })
    return boxes


def calculate(blank_w=None, blank_h=None, sheet=None, sheet_w=None, sheet_h=None,
              margin=10.0, gripper=12.0, gap=4.0, qty=1000, makeready_pct=5.0):
    """Compute the nesting yield. All lengths in mm; qty 1–50,000. Never raises for clampable values."""
    bw = _num(blank_w, "blank_w", 1.0, 5000.0)
    bh = _num(blank_h, "blank_h", 1.0, 5000.0)
    preset = PRESET_BY_KEY.get(str(sheet or "").strip().lower())
    if preset and preset["w"] > 0:
        sw, sh = preset["w"], preset["h"]
        sheet_key, sheet_label = preset["key"], preset["label"]
    else:
        sw = _num(sheet_w, "sheet_w", 50.0, 4000.0, default=450.0 if sheet in (None, "", "custom") else None,
                  required=(sheet not in (None, "", "custom")))
        sh = _num(sheet_h, "sheet_h", 50.0, 4000.0, default=320.0 if sheet in (None, "", "custom") else None,
                  required=(sheet not in (None, "", "custom")))
        sheet_key, sheet_label = "custom", "Custom %.0f × %.0f mm" % (sw, sh)
    margin_v = _num(margin, "margin", 0.0, 150.0, default=10.0)
    gripper_v = _num(gripper, "gripper", 0.0, 120.0, default=12.0)
    gap_v = _num(gap, "gap", 0.0, 80.0, default=4.0)
    try:
        qty_v = int(round(float(qty)))
    except (TypeError, ValueError):
        qty_v = 1000
    qty_v = max(1, min(50000, qty_v))
    try:
        mk_v = float(makeready_pct)
    except (TypeError, ValueError):
        mk_v = 5.0
    if not math.isfinite(mk_v):
        mk_v = 5.0
    mk_v = max(0.0, min(30.0, mk_v))

    usable_w = max(0.0, sw - 2.0 * margin_v)
    usable_h = max(0.0, sh - 2.0 * margin_v - gripper_v)
    ux, uy = margin_v, margin_v

    c0, r0, ups0 = _pack_grid(usable_w, usable_h, bw, bh, gap_v)
    c90, r90, ups90 = _pack_grid(usable_w, usable_h, bh, bw, gap_v)
    m_a = _pack_mixed(usable_w, usable_h, bw, bh, gap_v, first_rot=False)
    m_b = _pack_mixed(usable_w, usable_h, bw, bh, gap_v, first_rot=True)
    mixed = m_a if m_a["ups"] >= m_b["ups"] else m_b

    # pick the best packing: pure orientation wins ties (simpler to impose)
    best_kind, best_ups = "0", ups0
    if ups90 > best_ups:
        best_kind, best_ups = "90", ups90
    if mixed["ups"] > best_ups:
        best_kind, best_ups = "mixed", mixed["ups"]

    if best_kind == "0":
        rows = [{"rot": 0, "w": bw, "h": bh, "count": c0, "y": i * (bh + gap_v)} for i in range(r0)]
        cols_used, rows_used = c0, r0
    elif best_kind == "90":
        rows = [{"rot": 90, "w": bh, "h": bw, "count": c90, "y": i * (bw + gap_v)} for i in range(r90)]
        cols_used, rows_used = c90, r90
    else:
        rows = mixed["rows"]
        cols_used = max([r["count"] for r in rows] or [0])
        rows_used = len(rows)
    boxes = _layout_boxes(rows, ux, uy, gap_v) if best_ups > 0 else []

    blank_area = bw * bh
    sheet_area = sw * sh
    util = (best_ups * blank_area / sheet_area * 100.0) if sheet_area > 0 else 0.0
    usable_util = (best_ups * blank_area / (usable_w * usable_h) * 100.0) if (usable_w * usable_h) > 0 else 0.0
    waste = max(0.0, 100.0 - util)

    feasible = best_ups > 0
    if feasible:
        base_sheets = int(math.ceil(qty_v / float(best_ups)))
        sheets = int(math.ceil(qty_v * (1.0 + mk_v / 100.0) / float(best_ups)))
        overage = sheets * best_ups - qty_v
        message = ("%d up per sheet · %d sheet%s for %d pcs (+%g%% makeready)"
                   % (best_ups, sheets, "" if sheets == 1 else "s", qty_v, mk_v))
    else:
        base_sheets = 0
        sheets = 0
        overage = 0
        message = ("Blank %.1f × %.1f mm does not fit the %.1f × %.1f mm usable sheet area even "
                   "rotated — pick a larger press sheet or reduce the margins." % (bw, bh, usable_w, usable_h))

    orient_label = {"0": "0° (as drawn)", "90": "90° (rotated)", "mixed": "Mixed rows (0° + 90°)"}[best_kind]
    return {
        "ok": True,
        "feasible": feasible,
        "message": message,
        "sheet": {"key": sheet_key, "label": sheet_label, "w": _r(sw, 2), "h": _r(sh, 2)},
        "blank": {"w": _r(bw, 2), "h": _r(bh, 2), "area_m2": round(blank_area / 1e6, 5)},
        "margin": _r(margin_v, 2), "gripper": _r(gripper_v, 2), "gap": _r(gap_v, 2),
        "usable": {"x": _r(ux, 2), "y": _r(uy, 2), "w": _r(usable_w, 2), "h": _r(usable_h, 2)},
        "gripper_band": {"x": _r(ux, 2), "y": _r(sh - margin_v - gripper_v, 2),
                         "w": _r(usable_w, 2), "h": _r(gripper_v, 2)},
        "orientation": best_kind,
        "orientation_label": orient_label,
        "ups": best_ups,
        "cols": cols_used, "rows": rows_used,
        "utilization_pct": _r(util, 2),
        "usable_utilization_pct": _r(usable_util, 2),
        "waste_pct": _r(waste, 2),
        "qty": qty_v, "makeready_pct": _r(mk_v, 2),
        "sheets": sheets, "sheets_no_buffer": base_sheets,
        "overage": overage,
        "boxes": boxes,
        "orientations": {
            "0": {"cols": c0, "rows": r0, "ups": ups0},
            "90": {"cols": c90, "rows": r90, "ups": ups90},
            "mixed": {"ups": mixed["ups"],
                      "cols": max([r["count"] for r in mixed["rows"]] or [0]),
                      "rows": len(mixed["rows"])},
        },
        "presets": SHEET_PRESETS,
    }
