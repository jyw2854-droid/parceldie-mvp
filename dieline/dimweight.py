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

import copy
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


# ============================================================================================
# Phase 3 (§5) — unified canonical DIM core.  All inputs are canonical (mm, g).
# Unit switches only change presentation; the same physical box in mm or in gives the SAME
# DIM weight, billable weight and savings because nothing here reads the input unit.
# ============================================================================================

DEFAULT_SYSTEM_BY_CARRIER = {
    "ups_daily": "imperial", "ups_retail": "imperial", "fedex": "imperial",
    "usps": "imperial", "amazon_fba": "imperial", "dhl": "metric",
}


def make_profile(pid, label, system, divisor, dim_round=None, step=None, note=""):
    """Build a normalised carrier/divisor profile (data, never hidden hard-coding)."""
    system = "metric" if str(system).lower() == "metric" else "imperial"
    unit = "cm³/kg" if system == "metric" else "in³/lb"
    if dim_round is None:
        dim_round = "ceil_cm" if system == "metric" else "ceil_in"
    if step is None:
        step = 0.5 if system == "metric" else 1.0
    return {"id": pid, "label": label, "system": system, "divisor": float(divisor),
            "divisor_unit": unit, "dim_round": dim_round, "step": float(step),
            "step_unit": "kg" if system == "metric" else "lb", "note": note or ""}


def carrier_profile(carrier_id, system=None):
    """Carrier profile from CARRIERS.  The system comes from the carrier profile, NOT the input unit."""
    if carrier_id not in CARRIER_BY_ID:
        raise DimError("bad_carrier", "Unknown carrier.")
    c = CARRIER_BY_ID[carrier_id]
    if system not in ("imperial", "metric"):
        system = DEFAULT_SYSTEM_BY_CARRIER.get(carrier_id, "imperial")
    if system == "metric" and not c.get("div_cm"):
        system = "imperial"
    divisor = c["div_cm"] if system == "metric" else c["div_in"]
    step = (c["step_kg"] if system == "metric" else c["step_lb"]) or (0.5 if system == "metric" else 1.0)
    dim_round = "none" if c.get("no_dim_round") else ("ceil_cm" if system == "metric" else "ceil_in")
    prof = make_profile(carrier_id, c["name"], system, divisor, dim_round, step, c.get("notes", ""))
    prof["short"] = c["short"]
    if c.get("threshold_in3"):
        prof["threshold_volume"] = float(c["threshold_in3"])
    return prof


def profile_rule_line(profile):
    """One-line rule string shown with every result (profile-driven, never stale)."""
    system = profile["system"]
    d = profile["divisor"]
    d_txt = ("%s" % format(int(d), ",")) if float(d).is_integer() else _fmt_num(d, 2)
    step_txt = _fmt_num(profile["step"], 2)
    if system == "imperial":
        rnd = ("each side rounded UP to the next whole inch" if profile["dim_round"] == "ceil_in"
               else "no dimension rounding")
        return ("DIM = rounded volume ÷ %s in³/lb · %s · weight rounded UP to %s lb steps · "
                "billable = max(actual, DIM)") % (d_txt, rnd, step_txt)
    rnd = ("each side rounded UP to the next whole cm" if profile["dim_round"] == "ceil_cm"
           else "no dimension rounding")
    return ("DIM = volume ÷ %s cm³/kg · %s · weight rounded UP to %s kg steps · "
            "billable = max(actual, DIM)") % (d_txt, rnd, step_txt)


def _ceil_snap(x: float, step: float) -> float:
    """Round UP to the next snap step and NEVER fall below x (T17: achieved >= requested)."""
    x = float(x)
    if not step or step <= 0:
        return x
    n = math.ceil(x / step - 1e-9)
    v = n * step
    guard = 0
    while v + 1e-9 < x and guard < 8:
        v += step
        guard += 1
    return v


def _fmt_vol(v):
    if v is None:
        return None
    s = "%.1f" % float(v)
    if s.endswith(".0"):
        s = s[:-2]
    return s


def _dims_meas_text(vals, system):
    unit = "in" if system == "imperial" else "cm"
    return " × ".join(_fmt_num(v, 2) for v in vals) + " " + unit


def _dims_compact_text(vals, system):
    unit = "in" if system == "imperial" else "cm"
    return "×".join(_fmt_num(v, 2) for v in vals) + " " + unit


def dim_core(outer_mm: dict, actual_g: float, profile: dict, inner_mm: dict | None = None) -> dict:
    """Canonical DIM core (inputs mm & g; profile decides divisor / rounding / steps).

    Returns DIM raw + billed, actual raw + billed, billable weight, the one-line rule string and
    THREE separately labelled volumes: internal cavity, actual outer, carrier rounded (§5.2 / T20).
    """
    system = profile["system"]
    divisor = float(profile["divisor"])
    dim_round = profile.get("dim_round") or ("ceil_cm" if system == "metric" else "ceil_in")
    step = float(profile.get("step") or (0.5 if system == "metric" else 1.0))
    vol_unit = "in³" if system == "imperial" else "cm³"
    w_unit = "lb" if system == "imperial" else "kg"
    o_vals = [float(outer_mm["L"]), float(outer_mm["W"]), float(outer_mm["H"])]
    f_meas = 1.0 / 25.4 if system == "imperial" else 1.0 / 10.0
    outer_meas = [v * f_meas for v in o_vals]
    if dim_round in ("ceil_in", "ceil_cm"):
        carrier_dims = [_ceil(v) for v in outer_meas]
    else:
        carrier_dims = list(outer_meas)
    outer_vol = _volume_disp(o_vals[0] * o_vals[1] * o_vals[2], system)
    carrier_vol = carrier_dims[0] * carrier_dims[1] * carrier_dims[2]
    outer_meas_r = [round(v, 2) for v in outer_meas]
    carrier_meas_r = [round(v, 2) for v in carrier_dims]

    inner_vol = None
    inner_dims_txt = None
    if inner_mm:
        i_vals = [float(inner_mm["L"]), float(inner_mm["W"]), float(inner_mm["H"])]
        if dim_round == "none":
            # no dimension rounding: the carrier uses the exact outer volume
            inner_meas_r = [round(v * f_meas, 2) for v in i_vals]
        else:
            inner_meas_r = [round(v * f_meas, 2) for v in i_vals]
        inner_vol = inner_meas_r[0] * inner_meas_r[1] * inner_meas_r[2]
        inner_dims_txt = _dims_meas_text(inner_meas_r, system)

    dim_raw = carrier_vol / divisor
    dim_billed = _ceil_step(dim_raw, step)
    actual_raw = actual_g * LB_PER_G if system == "imperial" else actual_g / 1000.0
    actual_billed = _ceil_step(actual_raw, step)
    billable = max(actual_billed, dim_billed)

    if system == "imperial":
        detail = "%s in³ ÷ %s = %s lb" % (_fmt_num(carrier_vol, 0),
                                          ("%s" % format(int(divisor), ",")) if divisor.is_integer() else _fmt_num(divisor),
                                          _fmt_num(dim_billed, 2))
    else:
        detail = "%s cm³ ÷ %s = %s kg" % (_fmt_num(carrier_vol, 0),
                                          ("%s" % format(int(divisor), ",")) if divisor.is_integer() else _fmt_num(divisor),
                                          _fmt_num(dim_billed, 2))

    volumes = {
        "unit": vol_unit,
        "inner": ({"key": "inner", "label": "Internal cavity volume", "value": round(inner_vol, 1),
                   "value_text": _fmt_vol(inner_vol), "dims_text": inner_dims_txt,
                   "line": "Internal cavity volume (%s %s)" % (_fmt_vol(inner_vol), vol_unit)}
                  if inner_vol is not None else None),
        "outer_actual": {"key": "outer_actual", "label": "Actual outer volume", "value": round(outer_vol, 1),
                         "value_text": _fmt_vol(outer_vol), "dims_text": _dims_meas_text(outer_meas_r, system),
                         "line": "Actual outer volume (%s %s)" % (_fmt_vol(outer_vol), vol_unit)},
        "carrier_rounded": {"key": "carrier_rounded", "label": "Carrier rounded volume",
                            "value": round(carrier_vol, 1), "value_text": _fmt_vol(carrier_vol),
                            "dims_text": _dims_compact_text(carrier_meas_r, system),
                            "rounded": bool(dim_round != "none"),
                            "line": "Carrier rounded volume (%s %s — %s)" % (
                                _fmt_vol(carrier_vol), vol_unit, _dims_compact_text(carrier_meas_r, system))},
    }
    return {
        "system": system, "divisor": divisor, "divisor_unit": profile.get("divisor_unit"),
        "weight_unit": w_unit, "step": step, "dim_round": dim_round,
        "outer_dims": {"L": round(o_vals[0], 2), "W": round(o_vals[1], 2), "H": round(o_vals[2], 2)},
        "carrier_dims": {"L": carrier_dims[0], "W": carrier_dims[1], "H": carrier_dims[2]},
        "carrier_dims_text": _dims_compact_text(carrier_meas_r, system),
        "dim_raw": _r(dim_raw, 2), "dim_weight": _r(dim_billed, 2),
        "actual_raw": _r(actual_raw, 2), "actual_billed": _r(actual_billed, 2),
        "billable": _r(billable, 2), "dim_applied": True,
        "rule_line": profile_rule_line(profile), "detail": detail,
        "volumes": volumes,
    }


def _volume_disp(mm3: float, system: str) -> float:
    return mm3 / (25.4 ** 3) if system == "imperial" else mm3 / 1000.0


def calc_box(outer_mm: dict, actual_g: float, carrier_id: str, system: str = "imperial"):
    """One box against one carrier. Returns DIM weight, billable weight and the rule applied.

    Thin compatibility wrapper over the unified canonical core dim_core() — legacy field names
    (dim_lb / dim_kg / billable_lb / billable_kg / detail) stay intact.
    """
    if carrier_id not in CARRIER_BY_ID:
        raise DimError("bad_carrier", "Unknown carrier.")
    c = CARRIER_BY_ID[carrier_id]
    L, W, H = outer_mm["L"], outer_mm["W"], outer_mm["H"]
    actual_lb = actual_g * LB_PER_G
    actual_kg = actual_g / 1000.0
    out = {
        "carrier": carrier_id, "carrier_name": c["name"], "system": system,
        "actual_lb": _r(actual_lb, 2), "actual_kg": _r(actual_kg, 3),
        "dim_lb": None, "dim_kg": None, "billable_lb": _r(_ceil(actual_lb), 2),
        "billable_kg": _r(_ceil_step(actual_kg, 0.5), 2),
        "dim_applied": True, "tier": None, "rule": c["notes"], "cubic_tier": None, "detail": "",
    }
    # Amazon FBA has its own tier logic (always in inches / lb)
    if carrier_id == "amazon_fba":
        t = amazon_tier(outer_mm, actual_g)
        core = dim_core(outer_mm, actual_g, carrier_profile("amazon_fba", "imperial"))
        out.update({"rule_line": core["rule_line"], "volumes": core["volumes"],
                    "dim_raw": core["dim_raw"], "actual_billed": core["actual_billed"]})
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
        core = dim_core(outer_mm, actual_g, carrier_profile("usps", "imperial"))
        vol = core["carrier_dims"]["L"] * core["carrier_dims"]["W"] * core["carrier_dims"]["H"]
        actual_lb_ceil = _ceil_step(actual_lb, 1.0)
        out.update({"rule_line": core["rule_line"], "volumes": core["volumes"],
                    "dim_raw": core["dim_raw"], "actual_billed": actual_lb_ceil})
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
        dim_lb = core["dim_weight"]
        bill = max(actual_lb_ceil, dim_lb)
        out["dim_lb"] = _r(dim_lb, 2)
        out["dim_kg"] = _r(dim_lb * 0.45359237, 3)
        out["billable_lb"] = _r(bill, 2)
        out["billable_kg"] = _r(bill * 0.45359237, 3)
        out["detail"] = "Over 1 ft³ — DIM %d in³ ÷ 139 = %d lb" % (vol, int(dim_lb))
        return out

    prof = carrier_profile(carrier_id, system)
    core = dim_core(outer_mm, actual_g, prof)
    out["system"] = prof["system"]
    out["rule"] = c["notes"]
    out["rule_line"] = core["rule_line"]
    out["volumes"] = core["volumes"]
    out["dim_raw"] = core["dim_raw"]
    out["actual_billed"] = core["actual_billed"]
    out["detail"] = core["detail"]
    if prof["system"] == "metric":
        dim_kg = core["dim_weight"]
        bill_kg = core["billable"]
        out["dim_kg"] = _r(dim_kg, 2)
        out["dim_lb"] = _r(dim_kg / 0.45359237, 2)
        out["billable_kg"] = _r(bill_kg, 2)
        out["billable_lb"] = _r(bill_kg / 0.45359237, 2)
    else:
        dim_lb = core["dim_weight"]
        bill_lb = core["billable"]
        out["dim_lb"] = _r(dim_lb, 2)
        out["dim_kg"] = _r(dim_lb * 0.45359237, 3)
        out["billable_lb"] = _r(bill_lb, 2)
        out["billable_kg"] = _r(bill_lb * 0.45359237, 3)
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
    # Phase 3 §5.1: the carrier profile decides the unit system & divisor — NOT the input unit.
    # The same physical box entered in mm, cm or in therefore gives identical DIM weight.
    system_in = payload.get("system")
    if system_in not in ("metric", "imperial"):
        system_in = None
    prof = carrier_profile(carrier, system_in)
    system = prof["system"]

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

    # Box style comes FIRST because the outside build-up depends on it (FEFCO 0427 mailer has a
    # rolled double side wall 2t + g per side — see dieline/production_spec.py, single source).
    style = str(payload.get("box_style") or "mailer-box")
    if style not in ("mailer-box", "rsc-shipping-box", "tuck-end-carton"):
        style = "mailer-box"

    from . import production_spec as _pspec

    def outer_of(inner):
        o = _pspec.inner_to_outer(style, inner["L"], inner["W"], inner["H"], board_t)
        return {k: round(o[k], 2) for k in ("L", "W", "H")}

    snug_outer = outer_of(snug_inner)
    big_outer = outer_of(big_inner)

    # ---- T25: box tare weight = blank area × board gsm (auto estimate, manual override allowed)

    def _opt_g(key):
        v = payload.get(key)
        if v in (None, ""):
            return None
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        return f if math.isfinite(f) and f >= 0 else None

    tare_override = _opt_g("box_tare_g")
    padding_w = _opt_g("padding_weight_g") or 0.0
    tape_w = _opt_g("tape_allowance_g") or 0.0
    snug_tare = estimate_box_tare_g(style, snug_inner, board_t)
    big_tare = estimate_box_tare_g(style, big_inner, board_t)
    if tare_override is not None:
        snug_tare = {"grams": round(tare_override, 1), "source": "manual", "formula": "manual override (user entered)"}
        big_tare = dict(snug_tare)
    snug_tare_g = (snug_tare or {}).get("grams") or 0.0
    big_tare_g = (big_tare or {}).get("grams") or 0.0
    snug_actual_g = weight_g + snug_tare_g + padding_w + tape_w
    big_actual_g = weight_g + big_tare_g + padding_w + tape_w

    snug_res = calc_box(snug_outer, snug_actual_g, carrier, system)
    big_res = calc_box(big_outer, big_actual_g, carrier, system)
    # Phase 3 §5.2 / T20: the THREE labelled volumes (internal cavity / actual outer / carrier rounded)
    core_snug = dim_core(snug_outer, snug_actual_g, prof, inner_mm=snug_inner)
    core_big = dim_core(big_outer, big_actual_g, prof, inner_mm=big_inner)

    # savings (use lb when the carrier profile bills in lb, otherwise kg)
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

    rule_line = snug_res.get("rule_line") or profile_rule_line(prof)
    result = {
        "ok": True,
        "carrier": {"id": carrier, "name": CARRIER_BY_ID[carrier]["name"], "short": CARRIER_BY_ID[carrier]["short"],
                    "divisor": prof["divisor"], "divisor_unit": prof["divisor_unit"],
                    "notes": CARRIER_BY_ID[carrier]["notes"] if carrier != "usps" else CARRIER_BY_ID[carrier]["notes"]},
        "system": system, "unit_label": unit_label, "rule_line": rule_line,
        "profile": {"id": prof["id"], "label": prof["label"], "system": prof["system"],
                    "divisor": prof["divisor"], "divisor_unit": prof["divisor_unit"],
                    "dim_round": prof["dim_round"], "step": prof["step"], "step_unit": prof["step_unit"]},
        "product": {"L": _r(dims_mm["L"], 1), "W": _r(dims_mm["W"], 1), "H": _r(dims_mm["H"], 1), "unit": unit,
                    "weight_g": _r(weight_g, 2), "padding_mm": _r(padding, 1), "board_t": _r(board_t, 2),
                    "volume_m3": round(prod_vol / 1e9, 5)},
        "box_tare": {
            "style": style,
            "snug": snug_tare, "oversize": big_tare,
            "manual_override": tare_override is not None,
            "formula": "Box tare = blank area × board gsm (manual override allowed)",
        },
        "actual_breakdown": {
            "product_g": _r(weight_g, 2), "box_tare_snug_g": _r(snug_tare_g, 1), "box_tare_oversize_g": _r(big_tare_g, 1),
            "padding_weight_g": _r(padding_w, 1), "tape_allowance_g": _r(tape_w, 1),
            "snug_total_g": _r(snug_actual_g, 1), "oversize_total_g": _r(big_actual_g, 1),
        },
        "volumes": {"snug": core_snug["volumes"], "oversize": core_big["volumes"]},
        "snug": {
            "label": "Recommended snug box", "inner": {k: _r(snug_inner[k], 1) for k in ("L", "W", "H")},
            "outer": {k: _r(snug_outer[k], 1) for k in ("L", "W", "H")},
            "volume_m3": round(_vol_m3(snug_inner), 5), "fill_pct": round(min(100.0, prod_vol / vol_snug * 100.0), 1),
            "dim_weight": _r(snug_dim, 2) if snug_dim is not None else None,
            "dim_raw": snug_res.get("dim_raw"),
            "billable_weight": _r(snug_bill, 2), "dim_applied": snug_res["dim_applied"],
            "tier": snug_res.get("tier"), "cubic_tier": snug_res.get("cubic_tier"),
            "detail": snug_res.get("detail", ""), "rule": snug_res.get("rule", ""),
            "actual_weight": _r(snug_res["actual_lb"] if unit_label == "lb" else snug_res["actual_kg"], 2),
            "actual_total_g": _r(snug_actual_g, 1),
            "volumes": core_snug["volumes"],
            "box_tare": snug_tare,
        },
        "oversize": {
            "label": big_inner.get("label", "next standard box"), "inner": {k: _r(big_inner[k], 1) for k in ("L", "W", "H")},
            "outer": {k: _r(big_outer[k], 1) for k in ("L", "W", "H")},
            "volume_m3": round(_vol_m3(big_inner), 5), "fill_pct": round(min(100.0, prod_vol / vol_big * 100.0), 1),
            "dim_weight": _r(big_dim, 2) if big_dim is not None else None,
            "dim_raw": big_res.get("dim_raw"),
            "billable_weight": _r(big_bill, 2), "dim_applied": big_res["dim_applied"],
            "tier": big_res.get("tier"), "cubic_tier": big_res.get("cubic_tier"),
            "detail": big_res.get("detail", ""), "rule": big_res.get("rule", ""),
            "actual_weight": _r(big_res["actual_lb"] if unit_label == "lb" else big_res["actual_kg"], 2),
            "actual_total_g": _r(big_actual_g, 1),
            "volumes": core_big["volumes"],
            "box_tare": big_tare,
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


_BOARD_KEY_BY_T = {0.4: "fc300", 0.5: "fc350", 0.55: "fc400", 1.5: "eflute", 3.0: "bflute",
                   4.0: "cflute", 6.0: "bcflute"}


def _board_key_for_t(t):
    try:
        tf = float(t)
    except (TypeError, ValueError):
        return None
    for k, v in _BOARD_KEY_BY_T.items():
        if abs(tf - k) < 0.02:
            return v
    return None


def estimate_box_tare_g(style_slug, inner_mm, board_t, board_key=None):
    """T25 — box tare weight estimate = blank area (m²) × board gsm (g/m²).

    Uses the real geometry engine's blank bounding area for the given box style + board. Returns
    None when that combo cannot be built (then the caller reports no estimate and the visitor can
    enter a measured tare override).
    """
    try:
        from . import geometry as _geo
        key = board_key or _board_key_for_t(board_t)
        if not key:
            return None
        board = _geo.BOARD_BY_KEY.get(key)
        if not board or not board.get("gsm"):
            return None
        doc = _geo.build_dieline(style_slug, inner_mm["L"], inner_mm["W"], inner_mm["H"],
                                 units="mm", mode="inner", board=key, bleed=3.0)
        blank_m2 = float(doc["stats"]["blank_area_m2"])
        gsm = float(board["gsm"])
        grams = blank_m2 * gsm
        return {"grams": round(grams, 1), "source": "estimated",
                "blank_area_m2": round(blank_m2, 5), "board_gsm": gsm, "board": key,
                "formula": "blank area %.4f m² × %g g/m² = %.1f g" % (blank_m2, gsm, grams)}
    except Exception:
        return None


def _dieline_links(inner):
    boards = {"mailer-box": "eflute", "rsc-shipping-box": "bflute", "tuck-end-carton": "fc350",
              "snap-lock-bottom": "fc350", "pillow-box": "fc350"}
    out = {}
    for slug, board in boards.items():
        out[slug] = "/dieline/%s?L=%g&W=%g&H=%g&units=mm&mode=inner&board=%s" % (
            slug, inner["L"], inner["W"], inner["H"], board)
    return out


CARRIER_NOTES_KO = {
    "ups_daily": "139 in³/lb · 5,000 cm³/kg · 각 변을 다음 1인치로 올림",
    "ups_retail": "166 in³/lb · 6,000 cm³/kg · 일반(카운터) 요율",
    "fedex": "139 in³/lb · 5,000 cm³/kg · 각 변을 다음 1인치로 올림",
    "usps": "2026-07-12부터 139 in³/lb · 1,728 in³(1 ft³) 초과분만 부피무게 적용 · 다음 정수 lb로 올림",
    "dhl": "5,000 cm³/kg · 139 in³/lb · 치수 반올림 없음 · 0.5 kg 단위 과금",
    "amazon_fba": "139 in³/lb · 소형 표준은 단품 무게만 · bulky 등급은 폭·높이 최소 2 in",
}


def divisors_table():
    """Public reference table (for the calculator page / README)."""
    rows = []
    for c in CARRIERS:
        rows.append({
            "id": c["id"], "name": c["name"], "short": c["short"],
            "imperial": "%d in³/lb" % c["div_in"],
            "metric": ("%s cm³/kg" % format(c["div_cm"], ",")) if c["div_cm"] else "— (imperial only)",
            "notes": c["notes"],
            "notes_ko": CARRIER_NOTES_KO.get(c["id"], c["notes"]),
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
    "mailer-box": {"slug": "mailer-box", "label": "Mailer Box", "noun": "mailer", "board": "eflute", "board_t": 1.5,
                   "board_label": "E-Flute corrugated 1.5 mm"},
    "rsc-shipping-box": {"slug": "rsc-shipping-box", "label": "RSC Shipping Box", "noun": "RSC box", "board": "bflute", "board_t": 3.0,
                         "board_label": "B-Flute corrugated 3.0 mm"},
    "tuck-end-carton": {"slug": "tuck-end-carton", "label": "Tuck-End Carton", "noun": "tuck-end carton", "board": "fc350", "board_t": 0.5,
                        "board_label": "Folding carton 350 gsm, 0.5 mm"},
}

# Price shown on the wedge's paid call-to-action (English home). The Korean page shows its own
# single KR price ($4) — the honest one-line notice explains the automatic regional discount
# at checkout and its reason (billing country), with one example instead of a price list.
# 2026-12-26 P0: the English $5 price vs the $4 actually charged in Korea was unexplained.
# 2026-12-27 P1 #5: name the price the way the Paddle checkout does — the Paddle price is
# "Single Dieline Pass — Launch Event" (base $5, with 17 country overrides $4 / $3).
PRICE_NOTE_EN = ("$5 Launch Event price — a regional discount is applied automatically at checkout by billing country "
                 "(e.g. Korea $4 incl. VAT); your exact price is shown before you pay.")
WEDGE_CTA_PRICE = "$5"
WEDGE_PRICE_NOTICE = PRICE_NOTE_EN + " No subscription."
WEDGE_TRUST_LINE = ("Free calculation · No account needed to calculate · File-defect refund "
                    "(see /refund terms)")
WEDGE_PLACEHOLDER = "Your estimate appears here — based only on the numbers you enter."
WEDGE_EXAMPLE_NOTE = ("Example with made-up inputs: product 7 × 5 × 2.5 in, 0.8 lb, current box "
                      "10 × 8 × 5 in, rate 2.00 per billable lb, 500 shipments/month — edit any field "
                      "to your numbers.")

WEDGE_DIVISOR_PRESETS = {
    "us_domestic": {
        "id": "us_domestic", "label": "US Domestic — UPS Daily · FedEx · USPS retail",
        "imperial": 139, "metric": 5000, "system": "imperial",
        "note": ("Published 2026 US domestic divisor: 139 in³/lb for UPS Daily Rates, FedEx Express & Ground "
                 "and USPS retail (USPS applies DIM only above 1,728 in³ / 1 ft³)."),
    },
    "us_retail": {
        "id": "us_retail", "label": "US Retail — UPS Retail · 166 in³/lb",
        "imperial": 166, "metric": 6000, "system": "imperial",
        "note": ("Published 2026 US retail divisor: 166 in³/lb for UPS Retail Rates (US domestic counter "
                 "rates) and 6,000 cm³/kg."),
    },
    "metric_intl": {
        "id": "metric_intl", "label": "Metric / International — DHL Express · Amazon FBA",
        "imperial": 139, "metric": 5000, "system": "metric",
        "note": ("Published 2026 international / FBA divisor: 5,000 cm³/kg (DHL Express international, "
                 "Amazon FBA fee weight)."),
    },
    "custom": {
        "id": "custom", "label": "Custom divisor",
        "imperial": None, "metric": None, "system": None,
        "note": "Custom divisor — use the factor from your own carrier contract or rate card.",
    },
}

def wedge_rate_units():
    """Billable weight unit of each wedge divisor preset ('lb' | 'kg' | None for custom).

    The rate input is $ per billable unit of the SELECTED divisor profile (the same unit the
    result table and basis line print) — not the mm/in dimension toggle. The client reads this
    map so the input label can never disagree with the calculated result (2026-12-27 P1 #2).
    """
    out = {}
    for key, pr in WEDGE_DIVISOR_PRESETS.items():
        sysname = pr.get("system")
        out[key] = ("kg" if sysname == "metric" else "lb") if sysname in ("metric", "imperial") else None
    return out


def wedge_divisor_rule_lines():
    """One-line carrier rule (divisor + rounding) for each wedge divisor preset — shown on screen
    in the hero before and after calculating (2026-12-26 #13070: carrier rules are public)."""
    out = {}
    for key, pr in WEDGE_DIVISOR_PRESETS.items():
        if key == "custom" or not pr.get("system"):
            out[key] = ("DIM = volume ÷ your own divisor · each side rounded UP to the next whole unit "
                        "· billable = max(actual, DIM)")
            continue
        metric = pr["system"] == "metric"
        prof = make_profile(key, pr["label"], pr["system"], pr["metric"] if metric else pr["imperial"],
                            "ceil_cm" if metric else "ceil_in", 0.5 if metric else 1.0, pr.get("note", ""))
        out[key] = profile_rule_line(prof)
    return out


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

    Honesty rules (2026-12-26 wedge spec §1.3 / §2.2):
      * No dollar figure exists without a visitor-entered rate — then only the billable-weight
        difference is reported (``Billable weight: 3 lb → 2 lb per shipment``).
      * Monthly savings are shown only when monthly shipments were entered (T24).
      * ``no_current_box: true`` → optimal size only; no savings at all.
      * Zero / negative savings are reported as "already right-sized", never turned positive.
      * Every result carries a one-line ``basis.basis_line`` with divisor, rounding rule, monthly
        volume and rate source.
      * The optimal OUTSIDE size uses dieline/production_spec.py ``inner_to_outer`` (FEFCO 0427
        mailer = cavity L + 2 × (2t + 2.5t), W/H + 2t) so the DIM screen matches the generator.

    payload = {
      "unit": "in"|"mm",
      "product": {"L":.., "W":.., "H":..},
      "weight": {"value":.., "unit": "lb"|"oz"|"kg"|"g"},
      "current_box": {"L":.., "W":.., "H":..},   # outside dims, as the carrier measures (or omit + no_current_box)
      "no_current_box": false,
      "divisor_preset": "us_domestic"|"us_retail"|"metric_intl"|"custom", "custom_divisor": ..,
      "clearance_in": 0.25|0.375|0.5 (per side), "box_style": "mailer-box"|"rsc-shipping-box"|"tuck-end-carton",
      "monthly_shipments": 500 (optional), "rate_per_unit": 2.00 (optional — your own rate)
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

    # Phase 3 §5.1: the divisor profile (not the input unit) decides the unit system below.
    wv = payload.get("weight") or {}
    if not isinstance(wv, dict):
        raise DimError("bad_weight", "Enter the product weight as a number.")
    wunit = str(wv.get("unit") or ("lb" if unit == "in" else "kg")).strip().lower()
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

    # The current box is optional: "I don't have a current box" → optimal size only, no savings.
    no_current_box = bool(payload.get("no_current_box"))
    has_current = not no_current_box
    cL = cW = cH = None
    cur_mm = None
    if has_current:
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
        # custom divisor: system comes from an explicit payload.system, else the input unit
        sys_in = str(payload.get("system") or ("imperial" if unit == "in" else "metric")).strip().lower()
        if sys_in not in ("imperial", "metric"):
            sys_in = "imperial" if unit == "in" else "metric"
        try:
            divisor = float(payload.get("custom_divisor"))
        except (TypeError, ValueError):
            raise DimError("bad_divisor", "Enter your custom DIM divisor.")
        if not math.isfinite(divisor) or divisor <= 0 or divisor > 1000000:
            raise DimError("bad_divisor", "Custom divisor must be a positive number.")
        system = sys_in
        profile = make_profile("custom", preset["label"], system, divisor, note=preset["note"])
    else:
        # Phase 3 §5.1 — the divisor profile fixes the unit system, NOT the input unit, so the
        # same physical box entered in mm vs in gives IDENTICAL DIM / billable / savings (T18).
        system = preset.get("system") or ("metric" if preset_key == "metric_intl" else "imperial")
        divisor = float(preset["metric" if system == "metric" else "imperial"])
        profile = make_profile(preset_key, preset["label"], system, divisor,
                               dim_round=("ceil_cm" if system == "metric" else "ceil_in"),
                               step=(0.5 if system == "metric" else 1.0), note=preset["note"])
    divisor_unit = profile["divisor_unit"]
    wl = profile["step_unit"]

    # Optimal box: inside = product + clearance per side, snapped UP to the next snap step.
    # T17 (§4.3): the achieved cavity is ALWAYS >= product + 2 × clearance — never rounds down.
    cl_mm = clearance_in * 25.4
    raw_inside = {k: prod_mm[k] + 2.0 * cl_mm for k in ("L", "W", "H")}
    snap_mm = 6.35 if system == "imperial" else 1.0
    inside_mm = {k: _ceil_snap(raw_inside[k], snap_mm) for k in ("L", "W", "H")}
    # 2026-12-26 (wedge §3.2): the optimal OUTSIDE size comes from the single-source build-up in
    # dieline/production_spec.py — FEFCO 0427 mailer = cavity L + 2 × (2t + 2.5t), W/H + 2t —
    # so the DIM screen and the mailer generator agree to the mm.
    from . import production_spec as _pspec
    _outer = _pspec.inner_to_outer(style["slug"], inside_mm["L"], inside_mm["W"], inside_mm["H"], board_t)
    outer_mm = {k: float(_outer[k]) for k in ("L", "W", "H")}
    achieved_clearance_mm = min((inside_mm[k] - prod_mm[k]) / 2.0 for k in ("L", "W", "H"))
    achieved_clearance_in = achieved_clearance_mm / 25.4

    # current-box cavity for the internal-volume breakdown (same box style build-up)
    cur_inner_mm = None
    if has_current:
        try:
            _ci = _pspec.outer_to_inner(style["slug"], cur_mm["L"], cur_mm["W"], cur_mm["H"], board_t)
            if min(_ci) > 0:
                cur_inner_mm = {"L": _ci[0], "W": _ci[1], "H": _ci[2]}
        except Exception:
            cur_inner_mm = None

    # ---- T25: box tare = blank area × board gsm (auto) with manual override
    def _opt_g(key):
        v = payload.get(key)
        if v in (None, ""):
            return None
        try:
            f = float(v)
        except (TypeError, ValueError):
            return None
        return f if math.isfinite(f) and f >= 0 else None

    padding_w = _opt_g("padding_weight_g") or 0.0
    tape_w = _opt_g("tape_allowance_g") or 0.0
    tare_cur = (estimate_box_tare_g(style["slug"], cur_inner_mm, board_t, board_key=style["board"])
                if cur_inner_mm else None)
    tare_opt = estimate_box_tare_g(style["slug"], inside_mm, board_t, board_key=style["board"])
    ov_cur = _opt_g("current_box_tare_g")
    ov_opt = _opt_g("optimal_box_tare_g")
    ov_both = _opt_g("box_tare_g")

    def _apply_tare(info, ov):
        if ov is None:
            return info
        return {"grams": round(ov, 1), "source": "manual", "formula": "manual override (user entered)"}

    tare_cur = _apply_tare(tare_cur, ov_cur if ov_cur is not None else ov_both)
    tare_opt = _apply_tare(tare_opt, ov_opt if ov_opt is not None else ov_both)
    tare_cur_g = (tare_cur or {}).get("grams") or 0.0
    tare_opt_g = (tare_opt or {}).get("grams") or 0.0
    actual_cur_g = (weight_g + tare_cur_g + padding_w + tape_w) if has_current else None
    actual_opt_g = weight_g + tare_opt_g + padding_w + tape_w

    def _measure(box_outer_mm, box_inner_mm, actual_total_g):
        core = dim_core(box_outer_mm, actual_total_g, profile, inner_mm=box_inner_mm)
        dims_txt = " × ".join(_fmt_num(core["carrier_dims"][k], 0) for k in ("L", "W", "H"))
        if system == "imperial":
            formula = "(%s in) ÷ %s = %s → %s lb DIM" % (
                dims_txt, _fmt_num(divisor), _fmt_num(core["dim_raw"]), _fmt_num(core["dim_weight"]))
        else:
            d_txt = format(int(divisor), ",") if divisor == int(divisor) else _fmt_num(divisor)
            formula = "(%s cm) ÷ %s = %s → %s kg DIM" % (
                dims_txt, d_txt, _fmt_num(core["dim_raw"]), _fmt_num(core["dim_weight"]))
        vol_v = core["volumes"]["carrier_rounded"]["value"]
        return {
            "outer_used": {k: int(round(core["carrier_dims"][k])) for k in ("L", "W", "H")},
            "volume": int(round(vol_v)), "volume_unit": core["volumes"]["unit"],
            "vol_text": "%s %s" % (format(int(round(vol_v)), ","), core["volumes"]["unit"]),
            "dim_raw": core["dim_raw"], "dim_weight": core["dim_weight"],
            "actual_weight": core["actual_raw"], "actual_billable": core["actual_billed"],
            "billable_weight": core["billable"], "formula": formula,
            "rule_line": core["rule_line"], "volumes": core["volumes"], "detail": core["detail"],
        }

    cur = _measure(cur_mm, cur_inner_mm, actual_cur_g) if has_current else None
    opt = _measure(outer_mm, inside_mm, actual_opt_g)

    # ---- rate: OPTIONAL. No rate → billable-weight difference only (never an invented dollar).
    rate_raw = payload.get("rate_per_unit")
    rate = None
    if rate_raw not in (None, ""):
        try:
            rate = float(rate_raw)
        except (TypeError, ValueError):
            raise DimError("bad_rate", "The estimated rate per billable %s must be a number." % wl)
        if not math.isfinite(rate) or rate < 0 or rate > 10000:
            raise DimError("bad_rate", "The estimated rate per billable %s must be between 0 and 10,000." % wl)
    rate_provided = rate is not None and rate > 0

    # T24 (§5.3): a blank monthly volume means NO monthly saving is shown (never invent 500).
    monthly_raw = payload.get("monthly_shipments", None)
    monthly = None
    if monthly_raw not in (None, ""):
        try:
            mv = int(float(monthly_raw))
            if mv > 0:
                monthly = min(mv, 10_000_000)
        except (TypeError, ValueError):
            monthly = None

    if has_current:
        delta = round(cur["billable_weight"] - opt["billable_weight"], 2)
        if delta > 0.001:
            verdict = "savings"
        elif delta < -0.001:
            verdict = "larger"
        else:
            verdict = "none"
        saved = max(0.0, delta)
        pct = round(saved / cur["billable_weight"] * 100.0, 1) if cur["billable_weight"] > 0 else 0.0
        vol_pct = round((cur["volume"] - opt["volume"]) / cur["volume"] * 100.0, 1) if cur["volume"] > 0 else 0.0
        cur_sorted = sorted([cL, cW, cH])
        prod_sorted = sorted([L, W, H])
        current_fits_product = all(prod_sorted[i] <= cur_sorted[i] + 1e-9 for i in range(3))
    else:
        delta = None
        verdict = "no_current"
        saved = None
        pct = None
        vol_pct = None
        current_fits_product = None

    est_order = round(saved * rate, 2) if (saved is not None and rate_provided) else None
    est_month = round(saved * rate * monthly, 2) if (saved is not None and rate_provided and monthly is not None) else None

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
    outside_text = _size_text(disp_outside)
    cta_label = "Get the dieline for %s %s — %s" % (outside_text, style["noun"], WEDGE_CTA_PRICE)

    div_text = ("%s %s" % (format(int(divisor), ",") if divisor == int(divisor) else _fmt_num(divisor), divisor_unit))
    rate_text = ("$%s/%s" % (format(rate, ",.2f"), wl)) if rate_provided else None
    d_txt = format(int(divisor), ",") if divisor == int(divisor) else _fmt_num(divisor)
    if system == "imperial":
        if profile["dim_round"] == "ceil_in":
            dim_rule = "Each outer side is rounded UP to the next whole inch, then volume ÷ %s." % d_txt
            round_phrase = "each outer side rounded UP to the next whole inch"
        else:
            dim_rule = "No dimension rounding — exact outer size, then volume ÷ %s." % d_txt
            round_phrase = "no dimension rounding"
        actual_rule = "Billable weight = greater of actual weight (rounded up to the next whole lb) and DIM weight."
        weight_round_phrase = "billable weight rounded UP to 1 lb"
        snap = "0.25 in"
    else:
        if profile["dim_round"] == "ceil_cm":
            dim_rule = ("Each outer side is rounded UP to the next whole cm, then volume ÷ %s; DIM is rounded up to the next 0.5 kg."
                        % d_txt)
            round_phrase = "each outer side rounded UP to the next whole cm"
        else:
            dim_rule = "No dimension rounding — exact outer size, then volume ÷ %s." % d_txt
            round_phrase = "no dimension rounding"
        actual_rule = "Billable weight = greater of actual weight (rounded up to the next 0.5 kg) and DIM weight."
        weight_round_phrase = "billable weight rounded UP to 0.5 kg"
        snap = "1 mm"

    if style["slug"] == "mailer-box":
        board_basis = ("Optimal outside uses the FEFCO 0427 rolled double side wall: outside L = inside L + "
                       "2 × (2t + 2.5t) = +%s mm, outside W/H = inside + 2t — the same formula as the mailer "
                       "generator (dieline/production_spec.py)." % _fmt_num(4.0 * board_t + 5.0 * board_t, 2))
    else:
        board_basis = "Optimal outside = inside + 2 × %s mm %s board on every axis." % (
            _fmt_num(board_t, 2), style["label"])

    basis_parts = ["%s divisor ÷%s %s" % (preset["label"], d_txt, divisor_unit), round_phrase, weight_round_phrase]
    if monthly is not None:
        basis_parts.append("%s shipments/month" % format(monthly, ",d"))
    if rate_provided:
        basis_parts.append("$%s per billable %s (using your rate)" % (format(rate, ",.2f"), wl))
    else:
        basis_parts.append("no rate entered — billable-weight difference only, no dollar figure")
    basis_line = "Based on: " + ", ".join(basis_parts) + "."

    basis = {
        "dim_rule": dim_rule,
        "rule_line": profile_rule_line(profile),
        "clearance": ("Optimal inside = product + %s in (%s mm) clearance per side, snapped UP to the next %s "
                      "— achieved clearance %s in (%s mm) per side, always ≥ requested." % (
                          _fmt_num(clearance_in, 3), _fmt_num(cl_mm, 2), snap,
                          _fmt_num(achieved_clearance_in, 3), _fmt_num(achieved_clearance_mm, 2))),
        "board": board_basis,
        "actual": actual_rule,
        "rate": (("The rate per billable %s (%s) is your own editable input — using your rate, not a live carrier quote."
                  % (wl, rate_text)) if rate_provided else
                 "No rate entered — the result shows the billable-weight difference only, not a dollar amount."),
        "carrier_note": preset["note"],
        "tare": ("Actual weight = product + box tare (blank area × board gsm, override allowed) + padding + "
                 "tape/label allowance."),
        "basis_line": basis_line,
    }

    # ---- why this size (only when a carrier rounding boundary is the deciding reason)
    why_line = None
    if profile.get("dim_round") in ("ceil_in", "ceil_cm") and has_current:
        step_mm = 25.4 if system == "imperial" else 10.0
        unit_n = "inch" if system == "imperial" else "cm"
        for axis, name in (("L", "length"), ("W", "width"), ("H", "height")):
            o2 = dict(outer_mm)
            o2[axis] = outer_mm[axis] - step_mm + 0.01
            if o2[axis] <= 0:
                continue
            c2 = dim_core(o2, actual_opt_g, profile)
            if c2["billable"] < opt["billable_weight"] - 1e-9:
                why_line = ("One %s smaller on %s drops you from %s to %s %s billable at ÷%s." % (
                    unit_n, name, _fmt_num(opt["billable_weight"]), _fmt_num(c2["billable"]), wl, d_txt))
                break

    # ---- same-box carrier comparison (billable weight only — no cross-carrier savings claims)
    carrier_compare = []
    for cid in ("ups_daily", "fedex", "usps", "dhl", "amazon_fba"):
        try:
            cprof = carrier_profile(cid)
            core_c = dim_core(outer_mm, actual_opt_g, cprof, inner_mm=inside_mm)
            bill_c = core_c["billable"]
            dim_c = core_c["dim_weight"]
            applied = True
            if cid == "usps":
                vol_c_in3 = (core_c["carrier_dims"]["L"] * core_c["carrier_dims"]["W"] * core_c["carrier_dims"]["H"])
                if vol_c_in3 <= 1728.0:
                    bill_c = core_c["actual_billed"]
                    dim_c = None
                    applied = False
            carrier_compare.append({
                "id": cid, "name": CARRIER_BY_ID[cid]["name"], "short": CARRIER_BY_ID[cid]["short"],
                "divisor": cprof["divisor"], "divisor_unit": cprof["divisor_unit"],
                "dim_weight": dim_c, "billable_weight": bill_c, "unit_label": cprof["step_unit"],
                "dim_applied": applied,
                "selected": cid == preset_key,
            })
        except Exception:
            continue

    # ---- verdict / savings copy (honest rules)
    if verdict == "no_current":
        verdict_text = "Optimal size only — no current box entered, so no savings are shown."
        savings_line = "Enter your current box to compare billable weight."
    elif verdict == "savings":
        if rate_provided:
            verdict_text = "Estimated savings"
            savings_line = "Estimated savings: %s per order using your rate" % _money(est_order)
        else:
            verdict_text = "Billable weight difference"
            savings_line = "Billable weight: %s %s → %s %s per shipment" % (
                _fmt_num(cur["billable_weight"]), wl, _fmt_num(opt["billable_weight"]), wl)
    else:
        verdict_text = "Already right-sized"
        savings_line = "Your current box is already right-sized for these inputs."

    optimal_title = "Right-sized %s (%s): inside %s · outside %s" % (
        style["noun"], style["board_label"], _size_text(disp_inside), outside_text)

    display = {
        "unit": unit,
        "weight_unit_label": wl,
        "product_size": "%s × %s × %s %s" % (_fmt_num(L), _fmt_num(W), _fmt_num(H), unit),
        "current_size": (_size_text({"L": cL, "W": cW, "H": cH}) if has_current else None),
        "optimal_title": optimal_title,
        "optimal_inside": _size_text(disp_inside),
        "optimal_outside": outside_text,
        "current_volume": (cur["vol_text"] if has_current else None),
        "optimal_volume": opt["vol_text"],
        "current_dim": ("%s %s" % (_fmt_num(cur["dim_weight"]), wl) if has_current else None),
        "optimal_dim": "%s %s" % (_fmt_num(opt["dim_weight"]), wl),
        "current_billable": ("%s %s" % (_fmt_num(cur["billable_weight"]), wl) if has_current else None),
        "optimal_billable": "%s %s" % (_fmt_num(opt["billable_weight"]), wl),
        "actual_weight": ("%s %s" % (_fmt_num(cur["actual_weight"], 2), wl) if has_current else None),
        "saved_weight": ("%s %s" % (_fmt_num(saved), wl) if saved is not None else None),
        "saved_pct": ("%s%%" % _fmt_num(pct, 1) if pct is not None else None),
        "est_per_order": (_money(est_order) if est_order is not None else None),
        "est_per_month": (_money(est_month) if est_month is not None else None),
        "rate": rate_text,
        "rate_plain": ("$%s" % format(rate, ",.2f")) if rate_provided else None,
        "rate_provided": bool(rate_provided),
        "clearance": "%s in (%s mm) per side" % (_fmt_num(clearance_in, 3), _fmt_num(cl_mm, 2)),
        "achieved_clearance": "%s in (%s mm) per side (≥ requested)" % (
            _fmt_num(achieved_clearance_in, 3), _fmt_num(achieved_clearance_mm, 2)),
        "board": "%s · %s" % (style["label"], style["board_label"]),
        "divisor": div_text,
        "rule_line": profile_rule_line(profile),
        "monthly_shipments": (format(monthly, ",d") if monthly is not None else None),
        "verdict_text": verdict_text,
        "savings_line": savings_line,
        "why_line": why_line,
        "basis_line": basis_line,
        "formula_current": (cur["formula"] if has_current else None),
        "formula_optimal": opt["formula"],
        "volume_lines": {
            "current": ([v["line"] for v in (cur["volumes"]["inner"], cur["volumes"]["outer_actual"],
                                              cur["volumes"]["carrier_rounded"]) if v] if has_current else []),
            "optimal": [v["line"] for v in (opt["volumes"]["inner"], opt["volumes"]["outer_actual"],
                                             opt["volumes"]["carrier_rounded"]) if v],
        },
        "disclaimer": WEDGE_DISCLAIMER,
    }

    current_block = None
    if has_current:
        current_block = {
            "size": {"L": cL, "W": cW, "H": cH, "unit": unit},
            "size_text": display["current_size"],
            "outer_mm": {k: _r(cur_mm[k], 1) for k in ("L", "W", "H")},
            **cur,
            "fits_product": current_fits_product,
        }

    return {
        "ok": True,
        "estimated": True,
        "no_current_box": not has_current,
        "system": system,
        "unit": unit,
        "weight_unit_label": wl,
        "divisor": divisor,
        "divisor_unit": divisor_unit,
        "divisor_preset": preset_key,
        "divisor_label": preset["label"],
        "divisor_text": div_text,
        "profile": {"id": profile["id"], "label": profile["label"], "system": profile["system"],
                    "divisor": profile["divisor"], "divisor_unit": profile["divisor_unit"],
                    "dim_round": profile["dim_round"], "step": profile["step"], "step_unit": profile["step_unit"]},
        "rule_line": profile_rule_line(profile),
        "clearance_in": clearance_in,
        "clearance_mm": _r(cl_mm, 2),
        "achieved_clearance_in": _r(achieved_clearance_in, 3),
        "achieved_clearance_mm": _r(achieved_clearance_mm, 2),
        "clearance_snap": {"snap_unit": ("0.25 in" if system == "imperial" else "1 mm"),
                           "snap_mm": snap_mm, "raw_inside_mm": {k: _r(raw_inside[k], 2) for k in ("L", "W", "H")},
                           "snapped_inside_mm": {k: _r(inside_mm[k], 2) for k in ("L", "W", "H")}},
        "box_style": style["slug"],
        "box_style_label": style["label"],
        "box_style_noun": style["noun"],
        "board": style["board"],
        "board_t": board_t,
        "board_label": style["board_label"],
        "product": {"L": L, "W": W, "H": H, "unit": unit},
        "actual_weight_input": {"value": weight_val, "unit": wunit},
        "box_tare": {
            "current": tare_cur, "optimal": tare_opt,
            "padding_weight_g": _r(padding_w, 1), "tape_allowance_g": _r(tape_w, 1),
            "formula": "Box tare = blank area × board gsm (manual override allowed)",
        },
        "actual_breakdown": {
            "product_g": _r(weight_g, 2), "box_tare_current_g": (_r(tare_cur_g, 1) if has_current else None),
            "box_tare_optimal_g": _r(tare_opt_g, 1), "padding_weight_g": _r(padding_w, 1),
            "tape_allowance_g": _r(tape_w, 1),
            "current_total_g": (_r(actual_cur_g, 1) if has_current else None),
            "optimal_total_g": _r(actual_opt_g, 1),
        },
        "volumes": {"current": (cur["volumes"] if has_current else None), "optimal": opt["volumes"]},
        "current": current_block,
        "optimal": {
            "inside": disp_inside,
            "inside_mm": {k: _r(inside_mm[k], 2) for k in ("L", "W", "H")},
            "outside": disp_outside,
            "outside_mm": {k: _r(outer_mm[k], 2) for k in ("L", "W", "H")},
            "outside_text": outside_text,
            "inside_text": display["optimal_inside"],
            **opt,
        },
        "carrier_compare": carrier_compare,
        "savings": {
            "verdict": verdict,
            "verdict_text": verdict_text,
            "savings_line": savings_line,
            "billable_weight_saved": saved,
            "billable_pct_saved": pct,
            "dim_weight_saved": (_r(max(0.0, (cur["dim_weight"] or 0) - (opt["dim_weight"] or 0)), 2)
                                 if has_current else None),
            "volume_pct_saved": vol_pct,
            "rate_provided": bool(rate_provided),
            "est_savings_per_order": est_order,
            "est_savings_per_month": est_month,
            "monthly_shipments": monthly,
            "monthly_shown": monthly is not None,
            "rate_per_unit": (rate if rate_provided else None),
            "rate_unit": "%s/%s" % ("$", wl),
        },
        "monthly_shipments": monthly,
        "rate_per_unit": (rate if rate_provided else None),
        "rate_unit": "$/" + wl,
        "cta": {
            "slug": style["slug"],
            "href": href,
            "label": cta_label,
            "inside": disp_inside,
            "outside": disp_outside,
            "outside_text": outside_text,
            "unit": unit,
            "board": style["board"],
            "price": WEDGE_CTA_PRICE,
            "price_notice": WEDGE_PRICE_NOTICE,
            "available": True,
            # All three wedge styles are FEFCO/ECMA-verified (sellable) structures.
            "fold_check": ("Fold-checked spec: panels fold to the inside size shown, tolerance "
                           "±1.0 mm carton / ±1.5 mm E·B flute / ±2.0 mm C·BC flute."),
            "formats": "SVG · PDF · DXF · Illustrator-compatible .ai, 1:1 scale, CUT / CREASE / GLUE / BLEED layers",
            "refund_line": ("If the file itself is defective (wrong geometry, missing layers, wrong scale) or your "
                            "print shop rejects it for a file defect, we fix it or refund you. Wrong size / board "
                            "choices are not covered — cut a dummy first."),
            "dummy_line": "Always cut a physical dummy with your actual board before production.",
        },
        "basis": basis,
        "display": display,
        "disclaimer": WEDGE_DISCLAIMER,
    }


# --------------------------------------------------------------------------- 2026-12-29 "diagnosis free, cure paid" lock
# Chairman directive (2026-12-29) + sales-master boundary review §2-3(b): DIM diagnosis stays free
# (current billable weight, weight saved, $ at the visitor's own rate, volume reduction %), while
# the OPTIMAL BOX SIZE (the "cure") is a paid unlock tied to the existing $5 Single Dieline Pass.
# The compute functions above still return the full math; the public HTTP API (app.py) runs every
# result through the redaction below unless the request carries an active paid pass, so free JSON
# responses / DOM / CTA URLs never carry optimal L×W×H (or absolute volumes that can back-solve it).
UNLOCK_LABEL_EN = "Unlock optimal box size & 1:1 dieline — $5 one-time"
UNLOCK_LABEL_KO = "최적 박스 치수 & 1:1 도면 잠금 해제 — $4 (VAT 포함) 1회 결제"
UNLOCK_OPEN_LABEL_EN = "Open your 1:1 dieline in the generator →"
UNLOCK_OPEN_LABEL_KO = "도면 생성기에서 1:1 도면 열기 →"
FREE_CTA_HREF = "/pricing"
PASS_PRICE_EN = "$5"
PASS_PRICE_KO = "$4 (VAT 포함)"


def _free_tare(info):
    """Box tare weight (g) stays; blank area / gsm formula (can be back-solved for the size) goes."""
    if not isinstance(info, dict):
        return info
    out = {k: info.get(k) for k in ("grams", "source") if k in info}
    out["formula"] = (info.get("formula") or "manual override (user entered)") if info.get("source") == "manual" else None
    return out


def redact_calculate_result(res: dict) -> dict:
    """Free view of /api/dim/calculate — billable weights & savings kept, box sizes locked.

    Removed (per sales-master review §2-3(b)): snug.inner/outer, oversize.inner/outer/label,
    links[*] L/W/H query strings, volumes (dims + absolute volumes), fill %, volume_m3, dim_raw,
    detail strings (they embed the rounded volume), box_tare.oversize and tare formulas.
    Added: dims_locked=True, links_plain=[slug…], pass_price.
    """
    out = copy.deepcopy(res)
    out["dims_locked"] = True
    out["pass_price"] = PASS_PRICE_EN
    for key in ("snug", "oversize"):
        blk = out.get(key)
        if not isinstance(blk, dict):
            continue
        for k in ("inner", "outer", "label", "volume_m3", "fill_pct", "volumes", "detail", "dim_raw"):
            blk.pop(k, None)
        if isinstance(blk.get("box_tare"), dict):
            blk["box_tare"] = _free_tare(blk["box_tare"])
    # the top-level volume breakdown is gone in the free view (absolute volumes back-solve the size)
    out.pop("volumes", None)
    bt = out.get("box_tare")
    if isinstance(bt, dict):
        bt.pop("oversize", None)
        if isinstance(bt.get("snug"), dict):
            bt["snug"] = _free_tare(bt["snug"])
    # generator deep links carry the optimal inside L×W×H in the query string — keep slug names only
    slugs = [str(k) for k in (res.get("links") or {}).keys()]
    out.pop("links", None)
    out["links_plain"] = slugs
    # 2026-12-29: the volume-reduction % is a back-solve route (current volume × (1 − pct) = the
    # snug volume → its rounded sides), so it is not part of the free diagnosis either.
    sav = out.get("savings")
    if isinstance(sav, dict):
        sav.pop("volume_pct_saved", None)
    return out


def redact_savings_result(res: dict) -> dict:
    """Free view of /api/dim/savings — savings diagnosis kept, optimal box size + CTA link locked.

    Removed (per sales-master review §2-3(b)): display.optimal_title / optimal_inside /
    optimal_outside / optimal_volume / formula_optimal, optimal.inside|outside|inside_mm|
    outside_mm|inside_text|outside_text|outer_used|volume|vol_text|dim_raw|detail|formula,
    clearance_snap.raw_inside_mm|snapped_inside_mm, volumes.optimal, box_tare.optimal formula,
    cta.inside|outside|outside_text (cta.label = unlock label, cta.href = /pricing — no dims).
    Added: dims_locked=True, pass_price.
    """
    out = copy.deepcopy(res)
    out["dims_locked"] = True
    out["pass_price"] = PASS_PRICE_EN
    snap = out.get("clearance_snap")
    if isinstance(snap, dict):
        out["clearance_snap"] = {k: snap.get(k) for k in ("snap_unit", "snap_mm") if k in snap}
    opt = out.get("optimal")
    if isinstance(opt, dict):
        for k in ("inside", "inside_mm", "outside", "outside_mm", "outside_text", "inside_text",
                  "outer_used", "volume", "vol_text", "volume_unit", "dim_raw", "detail", "formula", "volumes"):
            opt.pop(k, None)
    disp = out.get("display")
    if isinstance(disp, dict):
        for k in ("optimal_title", "optimal_inside", "optimal_outside", "optimal_volume", "formula_optimal"):
            disp.pop(k, None)
        vl = disp.get("volume_lines")
        if isinstance(vl, dict):
            vl.pop("optimal", None)
    bt = out.get("box_tare")
    if isinstance(bt, dict) and isinstance(bt.get("optimal"), dict):
        bt["optimal"] = _free_tare(bt["optimal"])
    vols = out.get("volumes")
    if isinstance(vols, dict):
        vols.pop("optimal", None)
    cta = out.get("cta")
    if isinstance(cta, dict):
        for k in ("inside", "outside", "outside_text"):
            cta.pop(k, None)
        cta["href"] = FREE_CTA_HREF
        cta["label"] = UNLOCK_LABEL_EN
        cta["locked"] = True
    # 2026-12-29: the volume-reduction % lets a visitor back-solve the snug volume (current box
    # volume × (1 − pct)) and therefore its rounded sides — drop it from the free view too.
    sav = out.get("savings")
    if isinstance(sav, dict):
        sav.pop("volume_pct_saved", None)
    # 2026-12-29: basis.board / basis.clearance spelled out the inside → outside build-up
    # (outside L = inside L + 2 × (2t + 2.5t) = +13.5 mm …) — the paid answer's formula.
    # The free basis keeps which carrier rule, rate and clearance choice were used, minus the formula.
    basis = out.get("basis")
    if isinstance(basis, dict):
        basis["board"] = ("The right-sized box uses the same structure build-up (board caliper, wall and "
                          "gap) as its dieline generator — the exact inside and outside dimensions are "
                          "unlocked with the $5 pass.")
        basis["clearance"] = ("The right-sized box fits your product with the clearance you chose per side "
                              "(achieved clearance is always ≥ requested) — the exact inside and outside "
                              "dimensions are unlocked with the $5 pass.")
    return out
