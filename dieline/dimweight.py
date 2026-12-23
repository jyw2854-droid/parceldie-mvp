"""Dimensional (DIM) weight & box-size optimizer.

Divisors and rounding rules reflect published 2026 carrier guides (verified Dec 2026):
  UPS Daily Rates (US) ......... 139 in3/lb · 5,000 cm3/kg
  UPS Retail Rates (US dom.) ... 166 in3/lb · 6,000 cm3/kg
  FedEx Express & Ground (US) .. 139 in3/lb · 5,000 cm3/kg
  USPS (from 12 Jul 2026) ...... 139 in3/lb, only for parcels over 1,728 in3 (1 ft3)
  DHL Express (US origin) ...... 139 in3/lb · 5,000 cm3/kg, no dimension rounding
  Amazon FBA (US fee basis) .... 139 in3/lb; small standard = unit weight only

Every number is an ESTIMATE from the published list-rate formula. Negotiated contracts
can use a different divisor; the carrier's own rate guide / contract always wins.
"""
from __future__ import annotations

import math

IN_PER_MM = 1.0 / 25.4
LB_PER_G = 1.0 / 453.59237
OZ_PER_LB = 16.0

CARRIERS = [
    {
        "id": "ups_daily", "name": "UPS · Daily Rates (US)", "short": "UPS Daily",
        "div_in": 139, "div_cm": 5000, "dim_round": "ceil", "no_dim_round": False,
        "step_lb": 1.0, "step_kg": 0.5, "notes": "139 in³/lb · 5,000 cm³/kg · each side rounded up to the next inch",
    },
    {
        "id": "ups_retail", "name": "UPS · Retail Rates (US domestic)", "short": "UPS Retail",
        "div_in": 166, "div_cm": 6000, "dim_round": "ceil", "no_dim_round": False,
        "step_lb": 1.0, "step_kg": 0.5, "notes": "166 in³/lb · 6,000 cm³/kg · retail (counter) rates",
    },
    {
        "id": "fedex", "name": "FedEx · Express & Ground (US)", "short": "FedEx",
        "div_in": 139, "div_cm": 5000, "dim_round": "ceil", "no_dim_round": False,
        "step_lb": 1.0, "step_kg": 0.5, "notes": "139 in³/lb · 5,000 cm³/kg · each side rounded up to the next inch",
    },
    {
        "id": "usps", "name": "USPS · Priority Mail / Ground Advantage", "short": "USPS",
        "div_in": 139, "div_cm": None, "dim_round": "ceil", "no_dim_round": False,
        "step_lb": 1.0, "step_kg": None, "threshold_in3": 1728.0,
        "notes": "139 in³/lb since 12 Jul 2026 · DIM weight only over 1,728 in³ (1 ft³) · rounded to next whole lb",
    },
    {
        "id": "dhl", "name": "DHL Express · international", "short": "DHL Express",
        "div_in": 139, "div_cm": 5000, "dim_round": "none", "no_dim_round": True,
        "step_lb": 0.5, "step_kg": 0.5, "notes": "5,000 cm³/kg · 139 in³/lb · no dimension rounding · billable in 0.5 kg steps",
    },
    {
        "id": "amazon_fba", "name": "Amazon FBA · US fee basis", "short": "Amazon FBA",
        "div_in": 139, "div_cm": 5000, "dim_round": "none", "no_dim_round": True,
        "step_lb": 1.0, "step_kg": 1.0, "notes": "139 in³/lb · small standard uses unit weight only · bulky tiers assume at least 2 in width and height",
    },
]
CARRIER_BY_ID = {c["id"]: c for c in CARRIERS}

# Inner dimensions (mm) of common stock shipping boxes — used as the "next size up" comparison.
STANDARD_BOXES_IN = [
    (6, 4, 2), (8, 6, 4), (10, 8, 4), (12, 8, 4), (12, 9, 6), (14, 10, 6), (14, 10, 8),
    (16, 12, 8), (16, 12, 10), (18, 12, 10), (18, 14, 12), (20, 16, 12), (22, 16, 14),
    (24, 18, 16), (24, 18, 18), (28, 20, 18), (30, 20, 20),
]
STANDARD_BOXES = [
    {"l_in": a, "w_in": b, "h_in": c, "l": a * 25.4, "w": b * 25.4, "h": c * 25.4,
     "label": "%d × %d × %d in" % (a, b, c)}
    for a, b, c in STANDARD_BOXES_IN
]


class DimError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _ceil_step(x: float, step: float) -> float:
    if x <= 0:
        return 0.0
    q = x / step
    if abs(q - round(q)) < 1e-9:
        q = float(round(q))
    return math.ceil(q - 1e-12) * step


def _ceil(x: float) -> float:
    if abs(x - round(x)) < 1e-9:
        return float(round(x))
    return float(math.ceil(x))


def _r(x, nd=2):
    return round(float(x) + 0.0, nd)


def _girth(d1, d2, d3):
    return d1 + 2.0 * (d2 + d3)


def amazon_tier(outer_mm, actual_g):
    """Classify into the Amazon FBA (US) size tiers using inches and pounds."""
    L, W, H = sorted([outer_mm["L"] * IN_PER_MM, outer_mm["W"] * IN_PER_MM, outer_mm["H"] * IN_PER_MM], reverse=True)
    lb = actual_g * LB_PER_G
    oz = lb * OZ_PER_LB
    lg = _girth(L, W, H)
    if L <= 15.0 and W <= 12.0 and H <= 0.75 and oz <= 16.0:
        return {"tier": "Small standard", "dim_applied": False,
                "rule": "≤15 × 12 × 0.75 in and ≤16 oz — fees use unit weight only"}
    if L <= 18.0 and W <= 14.0 and H <= 8.0 and lb <= 20.0:
        return {"tier": "Large standard", "dim_applied": True, "rule": "≤18 × 14 × 8 in and ≤20 lb — greater of unit and DIM weight"}
    if L <= 60.0 and lg <= 130.0 and lb <= 70.0:
        return {"tier": "Small oversize", "dim_applied": True, "rule": "longest ≤60 in, length + girth ≤130 in, ≤70 lb"}
    if L <= 108.0 and lg <= 130.0 and lb <= 150.0:
        return {"tier": "Large oversize", "dim_applied": True, "rule": "longest ≤108 in, length + girth ≤130 in, ≤150 lb"}
    return {"tier": "Special oversize", "dim_applied": True, "rule": "above large oversize limits"}


def calc_box(outer_mm: dict, actual_g: float, carrier_id: str, system: str = "imperial"):
    """One box against one carrier. Returns DIM weight, billable weight and the rule applied."""
    if carrier_id not in CARRIER_BY_ID:
        raise DimError("bad_carrier", "Unknown carrier.")
    c = CARRIER_BY_ID[carrier_id]
    L, W, H = outer_mm["L"], outer_mm["W"], outer_mm["H"]
    actual_lb = actual_g * LB_PER_G
    actual_kg = actual_g / 1000.0
    out = {
        "carrier": carrier_id, "carrier_name": c["name"], "system": system,
        "actual_lb": _r(actual_lb, 2), "actual_kg": _r(actual_kg, 3),
        "dim_lb": None, "dim_kg": None, "billable_lb": _r(_ceil_step(actual_lb, 1.0) if False else _ceil(actual_lb), 2),
        "billable_kg": _r(_ceil_step(actual_kg, 0.5), 2),
        "dim_applied": True, "tier": None, "rule": c["notes"], "cubic_tier": None, "detail": "",
    }
    # Amazon FBA has its own tier logic (always in inches / lb)
    if carrier_id == "amazon_fba":
        t = amazon_tier(outer_mm, actual_g)
        out["tier"] = t["tier"]
        out["dim_applied"] = t["dim_applied"]
        out["detail"] = t["rule"]
        Li, Wi, Hi = L * IN_PER_MM, W * IN_PER_MM, H * IN_PER_MM
        if t["tier"] in ("Small standard",):
            out["dim_lb"] = None
            out["dim_kg"] = None
            out["billable_lb"] = _r(_ceil_step(actual_lb, 1.0), 2)
            out["billable_kg"] = _r(_ceil_step(actual_kg, 0.5), 2)
            return out
        if t["tier"] != "Large standard":
            sd = sorted([Li, Wi, Hi], reverse=True)
            Li, Wi, Hi = sd[0], max(sd[1], 2.0), max(sd[2], 2.0)
        vol = Li * Wi * Hi
        dim_lb = _ceil(vol / c["div_in"])
        bill_lb = max(_ceil_step(actual_lb, 1.0), dim_lb)
        out["dim_lb"] = _r(dim_lb, 2)
        out["dim_kg"] = _r(dim_lb * 0.45359237, 3)
        out["billable_lb"] = _r(bill_lb, 2)
        out["billable_kg"] = _r(bill_lb * 0.45359237, 3)
        return out

    # USPS is always imperial and has the 1 ft3 threshold
    if carrier_id == "usps":
        Li = _ceil(L * IN_PER_MM)
        Wi = _ceil(W * IN_PER_MM)
        Hi = _ceil(H * IN_PER_MM)
        vol = Li * Wi * Hi
        actual_lb_ceil = _ceil(actual_lb)
        out["billable_lb"] = _r(actual_lb_ceil, 2)
        out["billable_kg"] = _r(actual_lb_ceil * 0.45359237, 3)
        # Priority Mail Cubic indication (DMM 223.1.3, effective 7-12-2026): piece <= 0.5 ft3,
        # <= 20 lb, longest side <= 22 in; measurements rounded DOWN to the nearest 1/4 inch;
        # tiers 0.10 / 0.20 / 0.30 / 0.40 / 0.50 ft3 (commercial pricing only).
        def _quarter_in(mm):
            return math.floor(mm * IN_PER_MM * 4.0) / 4.0

        qd = sorted([_quarter_in(L), _quarter_in(W), _quarter_in(H)], reverse=True)
        vol_c = qd[0] * qd[1] * qd[2]
        vol_c_ft3 = vol_c / 1728.0
        if vol_c_ft3 <= 0.5 + 1e-9 and qd[0] <= 22.0 and actual_lb <= 20.0 and vol_c > 0:
            for tier in (0.1, 0.2, 0.3, 0.4, 0.5):
                if vol_c_ft3 <= tier + 1e-9:
                    out["cubic_tier"] = "%.1f ft³" % tier
                    break
        if vol <= c["threshold_in3"]:
            out["dim_applied"] = False
            out["detail"] = "Under 1 ft³ (%s in³) — USPS bills actual weight only" % ("%d" % vol)
            return out
        dim_lb = _ceil(vol / c["div_in"])
        bill = max(actual_lb_ceil, dim_lb)
        out["dim_lb"] = _r(dim_lb, 2)
        out["dim_kg"] = _r(dim_lb * 0.45359237, 3)
        out["billable_lb"] = _r(bill, 2)
        out["billable_kg"] = _r(bill * 0.45359237, 3)
        out["detail"] = "Over 1 ft³ — DIM %d in³ ÷ 139 = %d lb" % (vol, int(dim_lb))
        return out

    if system == "metric" and c["div_cm"]:
        vals = [L / 10.0, W / 10.0, H / 10.0]
        if not c["no_dim_round"]:
            vals = [_ceil(v) for v in vals]
        vol_cm3 = vals[0] * vals[1] * vals[2]
        dim_kg = _ceil_step(vol_cm3 / c["div_cm"], 0.5)
        bill_kg = max(_ceil_step(actual_kg, 0.5), dim_kg)
        out["dim_kg"] = _r(dim_kg, 2)
        out["dim_lb"] = _r(dim_kg / 0.45359237, 2)
        out["billable_kg"] = _r(bill_kg, 2)
        out["billable_lb"] = _r(bill_kg / 0.45359237, 2)
        out["detail"] = "%.0f cm³ ÷ %d = %.1f kg (rounded to 0.5 kg)" % (vol_cm3, c["div_cm"], dim_kg)
        return out

    # imperial path
    vals = [L * IN_PER_MM, W * IN_PER_MM, H * IN_PER_MM]
    if not c["no_dim_round"]:
        vals = [_ceil(v) for v in vals]
    vol_in3 = vals[0] * vals[1] * vals[2]
    dim_lb = _ceil_step(vol_in3 / c["div_in"], c["step_lb"])
    bill_lb = max(_ceil_step(actual_lb, c["step_lb"]), dim_lb)
    out["dim_lb"] = _r(dim_lb, 2)
    out["dim_kg"] = _r(dim_lb * 0.45359237, 3)
    out["billable_lb"] = _r(bill_lb, 2)
    out["billable_kg"] = _r(bill_lb * 0.45359237, 3)
    out["detail"] = "%.0f in³ ÷ %d = %.1f lb" % (vol_in3, c["div_in"], dim_lb)
    return out


def _ceil_mm(x: float) -> float:
    return float(math.ceil(x - 1e-9))


def recommend_inner(product_mm, padding_mm, clearance_mm=1.0):
    """Snug inner box size: product + padding on both sides + 1 mm clearance per side."""
    return {
        "L": _ceil_mm(product_mm["L"] + 2.0 * padding_mm + 2.0 * clearance_mm),
        "W": _ceil_mm(product_mm["W"] + 2.0 * padding_mm + 2.0 * clearance_mm),
        "H": _ceil_mm(product_mm["H"] + 2.0 * padding_mm + 2.0 * clearance_mm),
    }


def pick_oversize_inner(snug_inner, preset=None):
    """Choose the next stock box size up (or use the preset inner size)."""
    if preset:
        return {"L": float(preset["L"]), "W": float(preset["W"]), "H": float(preset["H"]),
                "label": preset.get("label", "custom box")}
    vol = snug_inner["L"] * snug_inner["W"] * snug_inner["H"]
    candidates = sorted(STANDARD_BOXES, key=lambda b: b["l"] * b["w"] * b["h"])
    for b in candidates:
        if b["l"] >= snug_inner["L"] and b["w"] >= snug_inner["W"] and b["h"] >= snug_inner["H"] \
                and (b["l"] * b["w"] * b["h"]) >= vol * 1.15:
            return {"L": b["l"], "W": b["w"], "H": b["h"], "label": b["label"]}
    # fallback: round each side up to the next 50 mm
    return {"L": math.ceil(snug_inner["L"] / 50.0) * 50.0 + 50.0,
            "W": math.ceil(snug_inner["W"] / 50.0) * 50.0 + 50.0,
            "H": math.ceil(snug_inner["H"] / 50.0) * 50.0 + 50.0,
            "label": "next 50 mm size"}


def calculate(payload: dict) -> dict:
    """Main DIM optimizer entry point.

    payload = {
      "product": {"L":..,"W":..,"H":..,"unit":"mm"|"cm"|"in"},
      "weight": {"value":..,"unit":"g"|"kg"|"oz"|"lb"},
      "padding_mm": 0..50,
      "carrier": "ups_daily",
      "system": "metric"|"imperial" (optional — defaults to the product unit system),
      "board_t": 1.5,
      "oversize": {"L":..,"W":..,"H":..} (optional inner mm), "oversize_label": str
    }
    """
    try:
        p = payload.get("product") or {}
        unit = (p.get("unit") or "mm").lower()
        f = {"mm": 1.0, "cm": 10.0, "in": 25.4}.get(unit)
        if f is None:
            raise DimError("bad_unit", "Product unit must be mm, cm or in.")
        L, W, H = float(p["L"]), float(p["W"]), float(p["H"])
    except DimError:
        raise
    except Exception:
        raise DimError("bad_dimensions", "Enter product length, width and height as numbers.")
    if not all(math.isfinite(v) and v > 0 for v in (L, W, H)):
        raise DimError("bad_dimensions", "Product dimensions must be positive numbers.")
    dims_mm = {"L": L * f, "W": W * f, "H": H * f}
    if max(dims_mm.values()) > 3000:
        raise DimError("too_large", "Product dimensions are too large (max 3000 mm).")

    try:
        wv = payload.get("weight") or {}
        wunit = (wv.get("unit") or "g").lower()
        wf = {"g": 1.0, "kg": 1000.0, "oz": 28.349523125, "lb": 453.59237}.get(wunit)
        if wf is None:
            raise DimError("bad_weight_unit", "Weight unit must be g, kg, oz or lb.")
        weight_g = float(wv["value"]) * wf
    except DimError:
        raise
    except Exception:
        raise DimError("bad_weight", "Enter the product weight as a number.")
    if not math.isfinite(weight_g) or weight_g <= 0:
        raise DimError("bad_weight", "Weight must be positive.")
    if weight_g > 500000:
        raise DimError("bad_weight", "Weight is over 500 kg — check the unit.")

    try:
        padding = float(payload.get("padding_mm", 0) or 0)
    except (TypeError, ValueError):
        raise DimError("bad_padding", "Padding must be a number 0–50 mm.")
    if not math.isfinite(padding) or padding < 0 or padding > 50:
        raise DimError("bad_padding", "Padding per side must be between 0 and 50 mm.")

    carrier = payload.get("carrier") or "ups_daily"
    if carrier not in CARRIER_BY_ID:
        raise DimError("bad_carrier", "Choose a supported carrier.")
    system = (payload.get("system") or ("imperial" if unit == "in" else "metric")).lower()
    if system not in ("metric", "imperial"):
        system = "metric"

    try:
        board_t = float(payload.get("board_t", 1.5) or 1.5)
    except (TypeError, ValueError):
        board_t = 1.5
    board_t = min(6.0, max(0.4, board_t))

    snug_inner = recommend_inner(dims_mm, padding)
    oversize_preset = payload.get("oversize")
    ov = None
    if isinstance(oversize_preset, dict) and all(k in oversize_preset for k in ("L", "W", "H")):
        try:
            ov = {"L": float(oversize_preset["L"]), "W": float(oversize_preset["W"]), "H": float(oversize_preset["H"]),
                  "label": payload.get("oversize_label") or "custom box"}
            if not all(math.isfinite(v) and v > 0 for v in (ov["L"], ov["W"], ov["H"])):
                ov = None
        except (TypeError, ValueError):
            ov = None
    big_inner = pick_oversize_inner(snug_inner, ov)
    # make sure the comparison box really is bigger
    for k in ("L", "W", "H"):
        if big_inner[k] < snug_inner[k]:
            big_inner[k] = snug_inner[k]
    if big_inner["L"] * big_inner["W"] * big_inner["H"] <= snug_inner["L"] * snug_inner["W"] * snug_inner["H"] * 1.001:
        big_inner["L"] += 25.0
        big_inner["H"] += 25.0
        big_inner["W"] += 25.0
        big_inner["label"] = big_inner.get("label", "next size") + " + 25 mm"

    def outer_of(inner):
        return {k: round(inner[k] + 2.0 * board_t, 2) for k in ("L", "W", "H")}

    snug_outer = outer_of(snug_inner)
    big_outer = outer_of(big_inner)

    snug_res = calc_box(snug_outer, weight_g, carrier, system)
    big_res = calc_box(big_outer, weight_g, carrier, system)

    # savings (use lb when DIM applies in imperial, otherwise kg metric)
    def _w(r):
        return r["billable_lb"] if system == "imperial" or carrier in ("usps", "amazon_fba") else r["billable_kg"]

    unit_label = "lb" if (system == "imperial" or carrier in ("usps", "amazon_fba")) else "kg"
    snug_bill = _w(snug_res)
    big_bill = _w(big_res)

    def _dimw(r):
        if r["dim_lb"] is None:
            return None
        return r["dim_lb"] if unit_label == "lb" else r["dim_kg"]

    snug_dim = _dimw(snug_res)
    big_dim = _dimw(big_res)
    vol_snug = snug_inner["L"] * snug_inner["W"] * snug_inner["H"]
    vol_big = big_inner["L"] * big_inner["W"] * big_inner["H"]
    prod_vol = dims_mm["L"] * dims_mm["W"] * dims_mm["H"]

    def _vol_m3(inner):
        return inner["L"] * inner["W"] * inner["H"] / 1e9

    result = {
        "ok": True,
        "carrier": {"id": carrier, "name": CARRIER_BY_ID[carrier]["name"], "short": CARRIER_BY_ID[carrier]["short"],
                    "divisor": (CARRIER_BY_ID[carrier]["div_cm"] if (system == "metric" and CARRIER_BY_ID[carrier]["div_cm"]) else CARRIER_BY_ID[carrier]["div_in"]),
                    "divisor_unit": ("cm³/kg" if (system == "metric" and CARRIER_BY_ID[carrier]["div_cm"]) else "in³/lb") if carrier != "usps" else "in³/lb",
                    "notes": CARRIER_BY_ID[carrier]["notes"]},
        "system": system, "unit_label": unit_label,
        "product": {"L": _r(dims_mm["L"], 1), "W": _r(dims_mm["W"], 1), "H": _r(dims_mm["H"], 1), "unit": unit,
                    "weight_g": _r(weight_g, 2), "padding_mm": _r(padding, 1), "board_t": _r(board_t, 2),
                    "volume_m3": round(prod_vol / 1e9, 5)},
        "snug": {
            "label": "Recommended snug box", "inner": {k: _r(snug_inner[k], 1) for k in ("L", "W", "H")},
            "outer": {k: _r(snug_outer[k], 1) for k in ("L", "W", "H")},
            "volume_m3": round(_vol_m3(snug_inner), 5), "fill_pct": round(min(100.0, prod_vol / vol_snug * 100.0), 1),
            "dim_weight": _r(snug_dim, 2) if snug_dim is not None else None,
            "billable_weight": _r(snug_bill, 2), "dim_applied": snug_res["dim_applied"],
            "tier": snug_res.get("tier"), "cubic_tier": snug_res.get("cubic_tier"),
            "detail": snug_res.get("detail", ""), "rule": snug_res.get("rule", ""),
            "actual_weight": _r(snug_res["actual_lb"] if unit_label == "lb" else snug_res["actual_kg"], 2),
        },
        "oversize": {
            "label": big_inner.get("label", "next standard box"), "inner": {k: _r(big_inner[k], 1) for k in ("L", "W", "H")},
            "outer": {k: _r(big_outer[k], 1) for k in ("L", "W", "H")},
            "volume_m3": round(_vol_m3(big_inner), 5), "fill_pct": round(min(100.0, prod_vol / vol_big * 100.0), 1),
            "dim_weight": _r(big_dim, 2) if big_dim is not None else None,
            "billable_weight": _r(big_bill, 2), "dim_applied": big_res["dim_applied"],
            "tier": big_res.get("tier"), "cubic_tier": big_res.get("cubic_tier"),
            "detail": big_res.get("detail", ""), "rule": big_res.get("rule", ""),
            "actual_weight": _r(big_res["actual_lb"] if unit_label == "lb" else big_res["actual_kg"], 2),
        },
        "savings": {
            "billable_weight_saved": _r(max(0.0, big_bill - snug_bill), 2),
            "billable_pct_saved": round((big_bill - snug_bill) / big_bill * 100.0, 1) if big_bill > 0 else 0.0,
            "dim_weight_saved": _r(max(0.0, (big_dim or 0) - (snug_dim or 0)), 2) if (big_dim is not None and snug_dim is not None) else None,
            "dim_pct_saved": (round((big_dim - snug_dim) / big_dim * 100.0, 1) if (big_dim and snug_dim is not None) else None),
            "volume_pct_saved": round((vol_big - vol_snug) / vol_big * 100.0, 1) if vol_big > 0 else 0.0,
            "board_area_pct_saved": None,
            "tier_change": (big_res.get("tier") != snug_res.get("tier")),
            "tier_from": big_res.get("tier"), "tier_to": snug_res.get("tier"),
            "cubic_change": (big_res.get("cubic_tier") != snug_res.get("cubic_tier")),
        },
        "unit_label": unit_label,
        "links": _dieline_links(snug_inner),
        "disclaimer": ("Estimates use published 2026 carrier list-rate DIM formulas. Negotiated contracts, "
                       "retail vs daily rates and actual carrier scans can differ."),
    }
    return result


def _dieline_links(inner):
    boards = {"mailer-box": "eflute", "rsc-shipping-box": "bflute", "tuck-end-carton": "fc350",
              "snap-lock-bottom": "fc350", "pillow-box": "fc350"}
    out = {}
    for slug, board in boards.items():
        out[slug] = "/dieline/%s?L=%g&W=%g&H=%g&units=mm&mode=inner&board=%s" % (
            slug, inner["L"], inner["W"], inner["H"], board)
    return out


def divisors_table():
    """Public reference table (for the calculator page / README)."""
    rows = []
    for c in CARRIERS:
        rows.append({
            "id": c["id"], "name": c["name"], "short": c["short"],
            "imperial": "%d in³/lb" % c["div_in"],
            "metric": ("%s cm³/kg" % format(c["div_cm"], ",")) if c["div_cm"] else "— (imperial only)",
            "notes": c["notes"],
        })
    return rows
