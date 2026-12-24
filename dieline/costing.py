"""ParcelDie empty-box weight & quick cost estimator.

Everything here is an **estimate** — paper price, print setup, die plate and freight vary by
mill, region and quantity.  Numbers are labelled as estimates in the UI and API response.

Weight: net board area (the actual die-cut box shape) × board grammage (gsm) plus a small glue
allowance; an optional insert adds its own board area × gsm.  Cost: editable paper $/m² (or a
flat $/box override), print $/box, print setup and die-cut plate amortised across the order
quantity, and a shipping factor.  Effective shipping weight (product + empty box) is fed into
the same verified 2026 carrier DIM formulas as the DIM calculator for a quick billable-weight
comparison.
"""
from __future__ import annotations

import math

from . import dimweight as dw

OZ_PER_G = 1.0 / 28.349523125

# Grammage (g/m²) of each board preset in geometry.BOARDS
BOARD_GSM = {
    "fc300": 300.0, "fc350": 350.0, "fc400": 400.0,
    "eflute": 390.0, "bflute": 480.0, "cflute": 560.0, "bcflute": 820.0,
}
DEFAULT_PAPER_USD_M2 = {
    "fc300": 0.55, "fc350": 0.62, "fc400": 0.70,
    "eflute": 0.85, "bflute": 1.05, "cflute": 1.25, "bcflute": 1.65,
}
SHIP_CARRIERS = ("ups_daily", "fedex", "usps", "dhl")

DISCLAIMER = ("Estimates only — not a factory quote. Paper price, print setup, die plate and freight "
              "vary by mill, region, ink coverage and order quantity. Confirm final pricing with your printer.")


def board_gsm(board_key=None, board_t=None, family=None, gsm=None):
    """Look up (or estimate) board grammage g/m²."""
    try:
        if gsm not in (None, ""):
            g = float(gsm)
            if math.isfinite(g) and 40.0 <= g <= 2500.0:
                return g
    except (TypeError, ValueError):
        pass
    if board_key in BOARD_GSM:
        return BOARD_GSM[board_key]
    t = 0.5
    try:
        if board_t not in (None, ""):
            t = float(board_t)
    except (TypeError, ValueError):
        t = 0.5
    if not math.isfinite(t) or t <= 0:
        t = 0.5
    if family == "corrugated" or t >= 1.2:
        # single-wall flute liner + medium approximation
        return round(300.0 + 105.0 * t, 1)
    return round(t * 750.0, 1)


def empty_box_weight(blank_area_m2, net_area_m2, gsm, glue_pct=1.5, insert_area_m2=0.0, insert_gsm=0.0):
    """Estimate the empty box weight in grams from net board area and board gsm."""
    net = max(0.0, float(net_area_m2 or 0.0))
    blank = max(0.0, float(blank_area_m2 or 0.0))
    g = max(0.0, float(gsm or 0.0))
    glue = max(0.0, min(10.0, float(glue_pct or 0.0)))
    base_g = net * g * (1.0 + glue / 100.0)
    ins_g = max(0.0, float(insert_area_m2 or 0.0)) * max(0.0, float(insert_gsm or 0.0))
    return {"empty_g": base_g + ins_g, "box_g": base_g, "insert_g": ins_g, "blank_area_m2": blank,
            "net_area_m2": net, "gsm": g, "glue_pct": glue}


def _num(v, default, lo, hi):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return float(default)
    if not math.isfinite(f):
        return float(default)
    return max(lo, min(hi, f))


def estimate(doc_or_stats, payload=None):
    """Quick cost + shipping-weight estimate for a dieline document.

    ``doc_or_stats`` may be a full ``geometry.build_dieline`` document or a dict with the same
    keys (``stats``, ``board``, ``params``, ``dims``, ``insert``).  ``payload`` carries the
    editable estimator inputs; all are optional and clamped.
    """
    payload = payload if isinstance(payload, dict) else {}
    doc = doc_or_stats or {}
    stats = doc.get("stats") or {}
    board = doc.get("board") or {}
    params = doc.get("params") or {}
    dims = doc.get("dims") or {}
    ins = doc.get("insert") or {}

    net_m2 = float(stats.get("net_area_m2") or 0.0)
    blank_m2 = float(stats.get("blank_area_m2") or 0.0)
    if net_m2 <= 0 and blank_m2 <= 0:
        raise ValueError("No box geometry to estimate.")
    board_key = board.get("key")
    board_t = board.get("t") if board.get("t") is not None else params.get("t")
    family = board.get("family") or ("corrugated" if (board_t or 0) >= 1.2 else "folding")
    gsm = board_gsm(board_key, board_t, family, payload.get("gsm"))

    ins_active = bool(ins.get("active"))
    ins_net = float((ins.get("stats") or {}).get("net_area_m2") or 0.0) if ins_active else 0.0
    ins_gsm = board_gsm(None, (ins.get("params") or {}).get("t"), "folding", payload.get("insert_gsm")) \
        if (ins_active and payload.get("insert_gsm") not in (None, "")) else (350.0 if ins_active else 0.0)

    glue_pct = _num(payload.get("glue_pct", 1.5), 1.5, 0.0, 10.0)
    w = empty_box_weight(blank_m2, net_m2, gsm, glue_pct, ins_net, ins_gsm)

    # ---- cost estimator inputs
    default_paper = DEFAULT_PAPER_USD_M2.get(board_key)
    if default_paper is None:
        default_paper = 1.0 if family == "corrugated" else 0.65
    paper_usd_m2 = _num(payload.get("paper_usd_m2", default_paper), default_paper, 0.0, 100.0)
    per_box_override = payload.get("paper_usd_box")
    per_box_val = None
    if per_box_override not in (None, ""):
        try:
            f = float(per_box_override)
            if math.isfinite(f) and f >= 0:
                per_box_val = min(100.0, f)
        except (TypeError, ValueError):
            per_box_val = None
    paper_per_box = per_box_val if per_box_val is not None else net_m2 * paper_usd_m2
    print_per_box = _num(payload.get("print_usd_box", 0.10), 0.10, 0.0, 50.0)
    print_setup = _num(payload.get("print_setup_usd", 35.0), 35.0, 0.0, 100000.0)
    die_plate = _num(payload.get("die_plate_usd", 120.0), 120.0, 0.0, 100000.0)
    shipping_pct = _num(payload.get("shipping_pct", 8.0), 8.0, 0.0, 100.0)
    try:
        qty = int(round(float(payload.get("qty", 1000))))
    except (TypeError, ValueError):
        qty = 1000
    qty = max(1, min(100000, qty))
    product_g = _num(payload.get("product_weight_g", 250.0), 250.0, 0.0, 500000.0)

    die_per_box = die_plate / qty
    setup_per_box = print_setup / qty
    subtotal = paper_per_box + print_per_box + die_per_box + setup_per_box
    shipping_per_box = subtotal * shipping_pct / 100.0
    unit_cost = subtotal + shipping_per_box
    batch_cost = unit_cost * qty

    # ---- effective shipping weight -> quick carrier DIM comparison
    eff_g = product_g + w["empty_g"]
    outer = dims.get("outer") or {}
    outer_mm = {"L": float(outer.get("L") or 0.0), "W": float(outer.get("W") or 0.0), "H": float(outer.get("H") or 0.0)}
    carriers = []
    if outer_mm["L"] > 0 and outer_mm["W"] > 0 and outer_mm["H"] > 0 and eff_g > 0:
        for cid in SHIP_CARRIERS:
            try:
                res = dw.calc_box(outer_mm, eff_g, cid, "imperial")
                c = dw.CARRIER_BY_ID[cid]
                carriers.append({
                    "carrier": cid, "name": c["name"], "short": c["short"],
                    "actual_lb": res["actual_lb"], "dim_lb": res["dim_lb"],
                    "billable_lb": res["billable_lb"], "dim_kg": res["dim_kg"],
                    "billable_kg": res["billable_kg"], "dim_applied": res["dim_applied"],
                    "detail": res["detail"], "rule": res["rule"],
                })
            except Exception:
                continue

    return {
        "ok": True,
        "estimate": True,
        "disclaimer": DISCLAIMER,
        "board": {"key": board_key, "label": board.get("label"), "t": board_t, "gsm": gsm, "family": family},
        "area": {"net_m2": round(net_m2, 5), "blank_m2": round(blank_m2, 5),
                 "net_sqin": float(stats.get("net_area_sqin") or 0.0)},
        "weight": {
            "empty_g": round(w["empty_g"], 2), "empty_oz": round(w["empty_g"] * OZ_PER_G, 2),
            "box_g": round(w["box_g"], 2), "insert_g": round(w["insert_g"], 2),
            "glue_pct": glue_pct, "gsm": gsm,
        },
        "cost": {
            "qty": qty, "paper_usd_m2": round(paper_usd_m2, 3),
            "paper_usd_box_override": round(per_box_val, 4) if per_box_val is not None else None,
            "paper_per_box": round(paper_per_box, 4),
            "print_per_box": round(print_per_box, 4),
            "print_setup_usd": round(print_setup, 2), "setup_per_box": round(setup_per_box, 4),
            "die_plate_usd": round(die_plate, 2), "die_per_box": round(die_per_box, 4),
            "shipping_pct": shipping_pct, "shipping_per_box": round(shipping_per_box, 4),
            "unit_usd": round(unit_cost, 4), "batch_usd": round(batch_cost, 2),
        },
        "shipping": {
            "product_g": round(product_g, 2),
            "effective_g": round(eff_g, 2), "effective_oz": round(eff_g * OZ_PER_G, 2),
            "outer_mm": outer_mm,
            "carriers": carriers,
        },
    }
