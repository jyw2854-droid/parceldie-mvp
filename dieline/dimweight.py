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


# --------------------------------------------------------------------------- DIM savings wedge (home hero)
# "Your box is 1 inch too big" calculator: the visitor's CURRENT box vs an OPTIMAL snug box.
#
# Honesty rules baked into this function:
#   * DIM weight uses the published 2026 divisor + rounding rule and returns the formula text.
#   * Every dollar figure is an ESTIMATE built from the visitor's own editable per-lb/kg rate
#     assumption — never a live carrier quote, never a guaranteed saving.
#   * Clearance assumption (0.25–0.5 in per side) and box board are returned with every result.
WEDGE_BOX_STYLES = {
    "mailer-box": {"slug": "mailer-box", "label": "Mailer Box", "board": "eflute", "board_t": 1.5,
                   "board_label": "E-Flute corrugated 1.5 mm"},
    "rsc-shipping-box": {"slug": "rsc-shipping-box", "label": "RSC Shipping Box", "board": "bflute", "board_t": 3.0,
                         "board_label": "B-Flute corrugated 3.0 mm"},
    "tuck-end-carton": {"slug": "tuck-end-carton", "label": "Tuck-End Carton", "board": "fc350", "board_t": 0.5,
                        "board_label": "Folding carton 350 gsm, 0.5 mm"},
}

WEDGE_DIVISOR_PRESETS = {
    "us_domestic": {
        "id": "us_domestic", "label": "US Domestic — UPS Daily · FedEx · USPS retail",
        "imperial": 139, "metric": 5000,
        "note": ("Published 2026 US domestic divisor: 139 in³/lb for UPS Daily Rates, FedEx Express & Ground "
                 "and USPS retail (USPS applies DIM only above 1,728 in³ / 1 ft³)."),
    },
    "metric_intl": {
        "id": "metric_intl", "label": "Metric / International — DHL Express · Amazon FBA",
        "imperial": 139, "metric": 5000,
        "note": ("Published 2026 international / FBA divisor: 5,000 cm³/kg (DHL Express international, "
                 "Amazon FBA fee weight)."),
    },
    "custom": {
        "id": "custom", "label": "Custom divisor",
        "imperial": None, "metric": None,
        "note": "Custom divisor — use the factor from your own carrier contract or rate card.",
    },
}

WEDGE_CLEARANCE_CHOICES_IN = (0.25, 0.375, 0.5)

# Default example shown in the hero before a single character is typed:
# a 10 × 8 × 5 in box holding a 7 × 5 × 2.5 in product at 0.8 lb.
WEDGE_DEFAULT_PAYLOAD = {
    "unit": "in",
    "product": {"L": 7, "W": 5, "H": 2.5, "unit": "in"},
    "weight": {"value": 0.8, "unit": "lb"},
    "current_box": {"L": 10, "W": 8, "H": 5},
    "divisor_preset": "us_domestic",
    "clearance_in": 0.25,
    "box_style": "mailer-box",
    "monthly_shipments": 500,
    "rate_per_unit": 2.0,
}
WEDGE_DISCLAIMER = ("Estimated — verify with your carrier rate card. Actual carrier scans, negotiated "
                    "divisors, zone and service rates can differ.")


def _fmt_num(x, nd: int = 2) -> str:
    """Trim trailing zeros only after a decimal point: 10.0 -> '10', 7.50 -> '7.5', 7.62 -> '7.62'."""
    s = "%.*f" % (nd, float(x))
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s if s not in ("", "-0") else "0"


def _dim_ceil(x: float) -> float:
    return float(math.ceil(x - 1e-9))


def _money(x: float) -> str:
    return "$%s" % format(float(x), ",.2f")


def calculate_savings(payload: dict) -> dict:
    """Free hero wedge: current box vs optimal (snug) box — DIM weights and ESTIMATED savings.

    payload = {
      "unit": "in"|"mm",
      "product": {"L":.., "W":.., "H":..},
      "weight": {"value":.., "unit": "lb"|"oz"|"kg"|"g"},
      "current_box": {"L":.., "W":.., "H":..},   # outside dims, as the carrier measures
      "divisor_preset": "us_domestic"|"metric_intl"|"custom", "custom_divisor": ..,
      "clearance_in": 0.25|0.375|0.5 (per side), "box_style": "mailer-box"|"rsc-shipping-box"|"tuck-end-carton",
      "monthly_shipments": 500, "rate_per_unit": 2.00  # the visitor's own editable estimate
    }
    """
    if not isinstance(payload, dict):
        raise DimError("bad_payload", "Send a JSON object.")
    p = payload.get("product") or {}
    if not isinstance(p, dict):
        raise DimError("bad_dimensions", "Enter your product length, width and height.")
    unit = str(payload.get("unit") or p.get("unit") or "in").strip().lower()
    if unit not in ("mm", "in"):
        raise DimError("bad_unit", "Unit must be mm or in.")
    factor = 25.4 if unit == "in" else 1.0
    try:
        L, W, H = float(p["L"]), float(p["W"]), float(p["H"])
    except Exception:
        raise DimError("bad_dimensions", "Enter your product length, width and height.")
    if not all(math.isfinite(v) and v > 0 for v in (L, W, H)):
        raise DimError("bad_dimensions", "Product dimensions must be positive numbers.")
    prod_mm = {"L": L * factor, "W": W * factor, "H": H * factor}
    if max(prod_mm.values()) > 3000:
        raise DimError("too_large", "Product dimensions are too large (max 3000 mm).")

    system = str(payload.get("system") or ("imperial" if unit == "in" else "metric")).strip().lower()
    if system not in ("imperial", "metric"):
        system = "imperial" if unit == "in" else "metric"

    wv = payload.get("weight") or {}
    if not isinstance(wv, dict):
        raise DimError("bad_weight", "Enter the product weight as a number.")
    wunit = str(wv.get("unit") or ("lb" if system == "imperial" else "kg")).strip().lower()
    wf = {"g": 1.0, "kg": 1000.0, "oz": 28.349523125, "lb": 453.59237}.get(wunit)
    if wf is None:
        raise DimError("bad_weight_unit", "Weight unit must be lb, oz, kg or g.")
    try:
        weight_val = float(wv.get("value"))
        weight_g = weight_val * wf
    except Exception:
        raise DimError("bad_weight", "Enter the product weight as a number.")
    if not math.isfinite(weight_g) or weight_g <= 0:
        raise DimError("bad_weight", "Weight must be positive.")
    if weight_g > 500000:
        raise DimError("bad_weight", "Weight is over 500 kg — check the unit.")

    cb = payload.get("current_box") or {}
    if not isinstance(cb, dict):
        raise DimError("bad_current_box", "Enter your current box length, width and height.")
    try:
        cL, cW, cH = float(cb["L"]), float(cb["W"]), float(cb["H"])
    except Exception:
        raise DimError("bad_current_box", "Enter your current box length, width and height.")
    if not all(math.isfinite(v) and v > 0 for v in (cL, cW, cH)):
        raise DimError("bad_current_box", "Current box dimensions must be positive numbers.")
    cur_mm = {"L": cL * factor, "W": cW * factor, "H": cH * factor}
    if max(cur_mm.values()) > 4000:
        raise DimError("too_large", "Current box dimensions are too large (max 4000 mm).")

    try:
        clearance_in = float(payload.get("clearance_in", 0.25))
    except (TypeError, ValueError):
        raise DimError("bad_clearance", "Clearance must be a number (0–1 in per side).")
    if not math.isfinite(clearance_in) or clearance_in < 0 or clearance_in > 1.0:
        raise DimError("bad_clearance", "Clearance per side must be between 0 and 1 in (0.25–0.5 in recommended).")

    style_key = str(payload.get("box_style") or "mailer-box").strip().lower()
    style = WEDGE_BOX_STYLES.get(style_key) or WEDGE_BOX_STYLES["mailer-box"]
    board_t = style["board_t"]

    preset_key = str(payload.get("divisor_preset") or "us_domestic").strip().lower()
    if preset_key not in WEDGE_DIVISOR_PRESETS:
        preset_key = "us_domestic"
    preset = WEDGE_DIVISOR_PRESETS[preset_key]
    if preset_key == "custom":
        try:
            divisor = float(payload.get("custom_divisor"))
        except (TypeError, ValueError):
            raise DimError("bad_divisor", "Enter your custom DIM divisor.")
        if not math.isfinite(divisor) or divisor <= 0 or divisor > 1000000:
            raise DimError("bad_divisor", "Custom divisor must be a positive number.")
    else:
        divisor = float(preset["metric" if system == "metric" else "imperial"])
    divisor_unit = "cm³/kg" if system == "metric" else "in³/lb"

    # Optimal box: inside = product + clearance per side, snapped up (0.25 in imperial / 1 mm metric);
    # outside = inside + 2 × board, because carriers measure the outside.
    cl_mm = clearance_in * 25.4
    raw_inside = {k: prod_mm[k] + 2.0 * cl_mm for k in ("L", "W", "H")}
    if system == "imperial":
        inside_mm = {k: _dim_ceil(raw_inside[k] / 6.35 - 1e-9) * 6.35 for k in ("L", "W", "H")}
    else:
        inside_mm = {k: _dim_ceil(raw_inside[k]) for k in ("L", "W", "H")}
    for k in ("L", "W", "H"):
        if inside_mm[k] + 1e-6 < raw_inside[k]:
            inside_mm[k] = raw_inside[k]
    outer_mm = {k: inside_mm[k] + 2.0 * board_t for k in ("L", "W", "H")}

    def _measure(box_outer_mm):
        if system == "imperial":
            dims = {k: _ceil(box_outer_mm[k] * IN_PER_MM) for k in ("L", "W", "H")}
            vol = dims["L"] * dims["W"] * dims["H"]
            dim_raw = vol / divisor
            dim_w = _ceil_step(dim_raw, 1.0)
            actual = weight_g * LB_PER_G
            actual_bill = _ceil_step(actual, 1.0)
            bill = max(actual_bill, dim_w)
            formula = "(%s × %s × %s in) ÷ %s = %s → %s lb DIM" % (
                _fmt_num(dims["L"], 0), _fmt_num(dims["W"], 0), _fmt_num(dims["H"], 0),
                _fmt_num(divisor), _fmt_num(dim_raw), _fmt_num(dim_w))
            return {
                "outer_used": {k: int(round(dims[k])) for k in ("L", "W", "H")},
                "volume": int(round(vol)), "volume_unit": "in³",
                "vol_text": "%s in³" % format(int(round(vol)), ","),
                "dim_raw": _r(dim_raw, 2), "dim_weight": _r(dim_w, 2),
                "actual_weight": _r(actual, 2), "actual_billable": _r(actual_bill, 2),
                "billable_weight": _r(bill, 2), "formula": formula,
            }
        dims = {k: _ceil(box_outer_mm[k] / 10.0) for k in ("L", "W", "H")}
        vol = dims["L"] * dims["W"] * dims["H"]
        dim_raw = vol / divisor
        dim_w = _ceil_step(dim_raw, 0.5)
        actual = weight_g / 1000.0
        actual_bill = _ceil_step(actual, 0.5)
        bill = max(actual_bill, dim_w)
        formula = "(%s × %s × %s cm) ÷ %s = %s → %s kg DIM" % (
            _fmt_num(dims["L"], 0), _fmt_num(dims["W"], 0), _fmt_num(dims["H"], 0),
            format(int(divisor), ",") if divisor == int(divisor) else _fmt_num(divisor),
            _fmt_num(dim_raw), _fmt_num(dim_w))
        return {
            "outer_used": {k: int(round(dims[k])) for k in ("L", "W", "H")},
            "volume": int(round(vol)), "volume_unit": "cm³",
            "vol_text": "%s cm³" % format(int(round(vol)), ","),
            "dim_raw": _r(dim_raw, 2), "dim_weight": _r(dim_w, 2),
            "actual_weight": _r(actual, 2), "actual_billable": _r(actual_bill, 2),
            "billable_weight": _r(bill, 2), "formula": formula,
        }

    cur = _measure(cur_mm)
    opt = _measure(outer_mm)
    wl = "lb" if system == "imperial" else "kg"

    default_rate = 2.0 if system == "imperial" else 4.4
    try:
        rate = float(payload.get("rate_per_unit", default_rate))
    except (TypeError, ValueError):
        rate = default_rate
    if not math.isfinite(rate) or rate < 0 or rate > 10000:
        raise DimError("bad_rate", "The estimated rate per billable %s must be between 0 and 10,000." % wl)

    try:
        monthly = int(float(payload.get("monthly_shipments", 500)))
    except (TypeError, ValueError):
        monthly = 500
    monthly = max(0, min(monthly, 10_000_000))

    delta = round(cur["billable_weight"] - opt["billable_weight"], 2)
    if delta > 0.001:
        verdict = "savings"
    elif delta < -0.001:
        verdict = "larger"
    else:
        verdict = "none"
    saved = max(0.0, delta)
    est_order = round(saved * rate, 2)
    est_month = round(saved * rate * monthly, 2)
    pct = round(saved / cur["billable_weight"] * 100.0, 1) if cur["billable_weight"] > 0 else 0.0
    vol_pct = round((cur["volume"] - opt["volume"]) / cur["volume"] * 100.0, 1) if cur["volume"] > 0 else 0.0

    cur_sorted = sorted([cL, cW, cH])
    prod_sorted = sorted([L, W, H])
    current_fits_product = all(prod_sorted[i] <= cur_sorted[i] + 1e-9 for i in range(3))

    def _disp(mm_val):
        v = mm_val / 25.4 if unit == "in" else mm_val
        return round(v + 1e-9, 2)

    disp_inside = {k: _disp(inside_mm[k]) for k in ("L", "W", "H")}
    disp_outside = {k: _disp(outer_mm[k]) for k in ("L", "W", "H")}

    def _size_text(d):
        return "%s × %s × %s %s" % (_fmt_num(d["L"]), _fmt_num(d["W"]), _fmt_num(d["H"]), unit)

    q = {k: _fmt_num(disp_inside[k]) for k in ("L", "W", "H")}
    href = "/dieline/%s?l=%s&w=%s&h=%s&unit=%s&mode=inner&board=%s&bleed=3" % (
        style["slug"], q["L"], q["W"], q["H"], unit, style["board"])
    cta_label = "Open Optimal Dieline (%s) — Free 3D Preview" % _size_text(disp_inside)

    div_text = ("%s %s" % (format(int(divisor), ",") if divisor == int(divisor) else _fmt_num(divisor), divisor_unit))
    rate_text = "$%s/%s" % (format(rate, ",.2f"), wl)
    if system == "imperial":
        dim_rule = ("Each outer side is rounded up to the next whole inch, then volume ÷ %s."
                    % _fmt_num(divisor))
        actual_rule = "Billable weight = greater of actual weight (rounded up to the next whole lb) and DIM weight."
        snap = "0.25 in"
    else:
        dim_rule = ("Each outer side is rounded up to the next whole cm, then volume ÷ %s; DIM is rounded up to the next 0.5 kg."
                    % (format(int(divisor), ",") if divisor == int(divisor) else _fmt_num(divisor)))
        actual_rule = "Billable weight = greater of actual weight (rounded up to the next 0.5 kg) and DIM weight."
        snap = "1 mm"

    basis = {
        "dim_rule": dim_rule,
        "clearance": ("Optimal inside = product + %s in (%s mm) clearance per side, snapped up to the next %s."
                      % (_fmt_num(clearance_in, 3), _fmt_num(cl_mm, 2), snap)),
        "board": "Optimal outside = inside + 2 × %s mm %s board." % (_fmt_num(board_t, 2), style["label"]),
        "actual": actual_rule,
        "rate": ("The rate per billable %s (%s) is your own editable assumption — not a live carrier quote."
                 % (wl, rate_text)),
        "carrier_note": preset["note"],
    }

    display = {
        "unit": unit,
        "weight_unit_label": wl,
        "product_size": "%s × %s × %s %s" % (_fmt_num(L), _fmt_num(W), _fmt_num(H), unit),
        "current_size": "%s × %s × %s %s" % (_fmt_num(cL), _fmt_num(cW), _fmt_num(cH), unit),
        "optimal_inside": _size_text(disp_inside),
        "optimal_outside": _size_text(disp_outside),
        "current_volume": cur["vol_text"],
        "optimal_volume": opt["vol_text"],
        "current_dim": "%s %s" % (_fmt_num(cur["dim_weight"]), wl),
        "optimal_dim": "%s %s" % (_fmt_num(opt["dim_weight"]), wl),
        "current_billable": "%s %s" % (_fmt_num(cur["billable_weight"]), wl),
        "optimal_billable": "%s %s" % (_fmt_num(opt["billable_weight"]), wl),
        "actual_weight": "%s %s" % (_fmt_num(cur["actual_weight"], 2), wl),
        "saved_weight": "%s %s" % (_fmt_num(saved), wl),
        "saved_pct": "%s%%" % _fmt_num(pct, 1),
        "est_per_order": _money(est_order),
        "est_per_month": _money(est_month),
        "rate": rate_text,
        "rate_plain": "$%s" % format(rate, ",.2f"),
        "clearance": "%s in (%s mm) per side" % (_fmt_num(clearance_in, 3), _fmt_num(cl_mm, 2)),
        "board": "%s · %s" % (style["label"], style["board_label"]),
        "divisor": div_text,
        "monthly_shipments": format(monthly, ",d"),
        "formula_current": cur["formula"],
        "formula_optimal": opt["formula"],
        "disclaimer": WEDGE_DISCLAIMER,
    }

    return {
        "ok": True,
        "estimated": True,
        "system": system,
        "unit": unit,
        "weight_unit_label": wl,
        "divisor": divisor,
        "divisor_unit": divisor_unit,
        "divisor_preset": preset_key,
        "divisor_label": preset["label"],
        "divisor_text": div_text,
        "clearance_in": clearance_in,
        "clearance_mm": _r(cl_mm, 2),
        "box_style": style["slug"],
        "box_style_label": style["label"],
        "board": style["board"],
        "board_t": board_t,
        "board_label": style["board_label"],
        "product": {"L": L, "W": W, "H": H, "unit": unit},
        "actual_weight_input": {"value": weight_val, "unit": wunit},
        "current": {
            "size": {"L": cL, "W": cW, "H": cH, "unit": unit},
            "size_text": display["current_size"],
            "outer_mm": {k: _r(cur_mm[k], 1) for k in ("L", "W", "H")},
            **cur,
            "fits_product": current_fits_product,
        },
        "optimal": {
            "inside": disp_inside,
            "inside_mm": {k: _r(inside_mm[k], 2) for k in ("L", "W", "H")},
            "outside": disp_outside,
            "outside_mm": {k: _r(outer_mm[k], 2) for k in ("L", "W", "H")},
            "inside_text": display["optimal_inside"],
            "outside_text": display["optimal_outside"],
            **opt,
        },
        "savings": {
            "billable_weight_saved": saved,
            "billable_pct_saved": pct,
            "dim_weight_saved": _r(max(0.0, (cur["dim_weight"] or 0) - (opt["dim_weight"] or 0)), 2),
            "volume_pct_saved": vol_pct,
            "verdict": verdict,
            "est_savings_per_order": est_order,
            "est_savings_per_month": est_month,
            "monthly_shipments": monthly,
            "rate_per_unit": rate,
            "rate_unit": "%s/%s" % ("$", wl),
        },
        "monthly_shipments": monthly,
        "rate_per_unit": rate,
        "rate_unit": "$/" + wl,
        "cta": {
            "slug": style["slug"],
            "href": href,
            "label": cta_label,
            "inside": disp_inside,
            "unit": unit,
            "board": style["board"],
        },
        "basis": basis,
        "display": display,
        "disclaimer": WEDGE_DISCLAIMER,
    }
