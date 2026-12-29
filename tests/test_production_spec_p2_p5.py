"""ParcelDie spec Phase 2–5 acceptance tests (T13–T28, T30–T31).

Phase 2 — input & ratio validation (§3.2, §4, T13–T17)
Phase 3 — unified canonical DIM core (§5, T18–T25)
Phase 4 — export layer unity / bleed / grain / tolerance (§6, T26–T28)
Phase 5 — UX state fixes (§7, T30–T31)
"""
import io
import json
import math
import os
import re
import sys
import tempfile
import unittest
from xml.etree import ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-specp25-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import dimweight as dw  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import payments as pay  # noqa: E402
from dieline import production_spec as spec  # noqa: E402

APP = A.app
APP.config["TESTING"] = True
NS = "{http://www.w3.org/2000/svg}"
PT_PER_MM = 72.0 / 25.4


def _page_data(html: str) -> dict:
    m = re.search(r'<script id="pageData" type="application/json">(.*?)</script>', html, re.S)
    assert m, "pageData block missing"
    return json.loads(m.group(1))


def _js(name: str) -> str:
    with open(os.path.join(ROOT, "static", "js", name), encoding="utf-8") as f:
        return f.read()


def _unlocked_client():
    """2026-12-29 lock: an active pass gives the full DIM math (optimal dims); free stays locked."""
    order = A.STORE.create_order("day30", "demo")
    _, _, tok = A.STORE.complete_order(order["id"], provider_ref="test-unlock", paid=False)
    c = APP.test_client()
    c.set_cookie("pd_pass", tok)
    return c


def _wedge_payload(**over):
    p = {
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
    p.update(over)
    return p


# =============================================================================================
# Phase 2 — Input & Ratio Validation (T13–T17)
# =============================================================================================

class Phase2ValidationTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()
        self.js = _js("generator.js")

    # ---- T13: L=10000mm → immediate error, invalidated summary, disabled exports/Buy
    def test_t13_length_10000_api_error(self):
        r = self.c.get("/api/dieline/mailer-box?L=10000&W=150&H=50&board=eflute&bleed=3")
        self.assertEqual(r.status_code, 400)
        j = r.get_json()
        self.assertEqual(j["error"], "bad_dimension")
        self.assertIn("10000", j["message"])
        self.assertIn("20", j["message"])
        self.assertIn("2500", j["message"])
        # exports refused too (same validation runs first)
        for fmt in ("svg", "pdf", "ai", "dxf"):
            r2 = self.c.get("/api/export/mailer-box/%s?L=10000&W=150&H=50&board=eflute" % fmt)
            self.assertEqual(r2.status_code, 400, fmt)

    def test_t13_page_invalidates_summary_and_disables_buttons(self):
        r = self.c.get("/dieline/mailer-box?L=10000&W=150&H=50&board=eflute")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        pd = _page_data(html)
        self.assertIsNone(pd["doc"])
        self.assertIn("allowed range", pd["preError"])
        # error banner is visible (no `hidden` attr) and carries the message
        m = re.search(r'<div id="genError"[^>]*>(.*?)</div>', html, re.S)
        self.assertIsNotNone(m)
        self.assertNotIn("hidden", m.group(0).split(">")[0])
        self.assertIn("outside the allowed range", m.group(1))
        # export / Buy buttons are disabled server-side
        for fmt in ("svg", "pdf", "ai", "dxf"):
            b = re.search(r'<button[^>]*data-export="%s"[^>]*>' % fmt, html)
            self.assertIsNotNone(b)
            self.assertIn("disabled", b.group(0), fmt)
        # JS invalidates the old summary & disables exports on any error path
        for needle in ("function invalidateSummary", "invalidateSummary(bad)", "invalidateSummary(emsg)",
                       "setExportsEnabled(false)", "Summary invalidated", "DIM_MIN_MM = 20", "DIM_MAX_MM = 2500",
                       "function setBuyEnabled", "setBuyEnabled(false)"):
            self.assertIn(needle, self.js, needle)

    # ---- T14: L=0 / L=-10 → immediate error, no stale specs
    def test_t14_zero_and_negative_rejected_immediately(self):
        for bad in ("0", "-10"):
            r = self.c.get("/api/dieline/mailer-box?L=%s&W=150&H=50&board=eflute" % bad)
            self.assertEqual(r.status_code, 400, bad)
            self.assertEqual(r.get_json()["error"], "bad_dimension")
        # client-side: invalid input is caught on the input event (no debounce round trip),
        # the old "if (!(v > 0)) return;" silent no-op is gone, and the summary is cleared.
        self.assertNotIn("if (!(v > 0)) return;", self.js)
        self.assertIn("els[k].addEventListener('input', function () {\n        var raw = String(els[k].value", self.js)
        self.assertIn("state[k] = displayToMm(v);\n        // Immediate validation (no debounce)", self.js)
        self.assertIn("invalidateSummary(bad); return;", self.js)
        self.assertIn("doc = null;", self.js)

    def test_minimum_panel_width_blocks(self):
        # 4 × t minimum panel width: 6 mm BC board needs panels ≥ 24 mm
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("mailer-box", 100, 100, 22, board="bcflute")
        # BC mailer itself is blocked by the board matrix first — use a generic structure
        with self.assertRaises(g.GeometryError) as cm2:
            g.build_dieline("tuck-end-carton", 120, 90, 22, t=6.0)
        self.assertEqual(cm2.exception.code, "panel_too_narrow")
        self.assertIn("max(10 mm, 4 × t)", cm2.exception.message)
        # E-flute 1.5 mm: 4t = 6 → minimum is the 10 mm floor
        ok = g.build_dieline("mailer-box", 200, 150, 20, board="eflute")
        self.assertEqual(ok["dims"]["inner"]["H"], 20.0)
        with self.assertRaises(g.GeometryError) as cm3:
            g.build_dieline("mailer-box", 200, 150, 9.5, board="eflute")
        self.assertIn(cm3.exception.code, ("bad_dimension", "panel_too_narrow"))

    # ---- T15: aspect ratio > 1:6 warning, > 1:10 mandatory factory confirmation
    def test_t15_aspect_ratio_warn_and_confirm(self):
        warn = g.build_dieline("mailer-box", 1200, 200, 150, board="eflute")
        self.assertTrue(any("1:6" in w and "Aspect ratio" in w for w in warn["warnings"]), warn["warnings"])
        hard = g.build_dieline("mailer-box", 1200, 150, 100, board="eflute")
        joined = " ".join(hard["warnings"])
        self.assertIn("1:10", joined)
        self.assertIn("FACTORY CONFIRMATION REQUIRED", joined)
        # API exposes the same warning
        j = self.c.get("/api/dieline/mailer-box?L=1200&W=150&H=100&board=eflute").get_json()
        self.assertTrue(any("FACTORY CONFIRMATION REQUIRED" in w for w in j["warnings"]))

    # ---- T16: blank > 1600×1200mm → prominent large-die / split-production warning
    def test_t16_large_die_warning(self):
        doc = g.build_dieline("rsc-shipping-box", 1200, 900, 600, board="bcflute")
        self.assertGreater(doc["stats"]["flat_w"], 1600)
        self.assertTrue(any("Large die / split production required" in w for w in doc["warnings"]))
        j = self.c.get("/api/dieline/rsc-shipping-box?L=1200&W=900&H=600&board=bcflute").get_json()
        self.assertTrue(any("Large die / split production required" in w for w in j["warnings"]))
        js = self.js
        self.assertIn("is-critical", js)   # prominent styling class for critical warnings

    # ---- T17: product-mode clearance snapping always rounds UP (7.51 → 7.75, never 7.50)
    def test_t17_clearance_snap_never_undershoots(self):
        r = dw.calculate_savings(_wedge_payload(product={"L": 7.01, "W": 5, "H": 2.5, "unit": "in"}))
        inside_in = r["optimal"]["inside"]["L"]
        self.assertGreaterEqual(inside_in + 1e-6, 7.51)
        self.assertNotAlmostEqual(inside_in, 7.50, places=3)
        self.assertAlmostEqual(inside_in, 7.75, places=2)
        self.assertGreaterEqual(r["achieved_clearance_in"] + 1e-9, 0.25)
        snap = r["clearance_snap"]
        self.assertGreaterEqual(snap["snapped_inside_mm"]["L"], snap["raw_inside_mm"]["L"])
        # API
        j = _unlocked_client().post("/api/dim/savings", json=_wedge_payload(product={"L": 7.01, "W": 5, "H": 2.5, "unit": "in"})).get_json()
        self.assertGreaterEqual(j["optimal"]["inside"]["L"], 7.51)
        # core helper property check
        self.assertGreaterEqual(dw._ceil_snap(7.51, 0.25), 7.51)
        self.assertEqual(dw._ceil_snap(7.50, 0.25), 7.50)

    # ---- §3.2 size-linked board warnings
    def test_size_linked_board_warnings(self):
        # E-Flute RSC > 600 mm → warning
        a = g.build_dieline("rsc-shipping-box", 700, 400, 300, board="eflute")
        self.assertTrue(any("E-Flute RSC over 600 mm" in w for w in a["warnings"]), a["warnings"])
        # E-Flute RSC > 900 mm → blocked (B/C recommended)
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("rsc-shipping-box", 950, 400, 300, board="eflute")
        self.assertEqual(cm.exception.code, "board_size_blocked")
        self.assertIn("B-Flute", cm.exception.message)
        # BC-Flute RSC with a side under 200 mm → warning
        b = g.build_dieline("rsc-shipping-box", 300, 180, 150, board="bcflute")
        self.assertTrue(any("BC-Flute RSC with a side under 200 mm" in w for w in b["warnings"]), b["warnings"])
        # Paperboard STE L>150 or H>250 → stiffness warning
        c = g.build_dieline("straight-tuck-end", 160, 60, 120, board="fc350")
        self.assertTrue(any("stiffness warning" in w for w in c["warnings"]), c["warnings"])
        d = g.build_dieline("straight-tuck-end", 80, 60, 260, board="fc350")
        self.assertTrue(any("stiffness warning" in w for w in d["warnings"]), d["warnings"])
        # 900 mm is NOT over the 900 limit
        ok = g.build_dieline("rsc-shipping-box", 900, 700, 500, board="eflute")
        self.assertTrue(ok["ok"])


# =============================================================================================
# Phase 3 — Unified DIM Core (T18–T25)
# =============================================================================================

class Phase3UnifiedDimCoreTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    # ---- T18: same box in mm vs in → identical billable weight & savings
    def test_t18_mm_vs_inch_identical_savings(self):
        in_payload = _wedge_payload()
        mm_payload = {
            "unit": "mm",
            "product": {"L": 7 * 25.4, "W": 5 * 25.4, "H": 2.5 * 25.4, "unit": "mm"},
            "weight": {"value": 0.8 * 453.59237, "unit": "g"},
            "current_box": {"L": 10 * 25.4, "W": 8 * 25.4, "H": 5 * 25.4},
            "divisor_preset": "us_domestic", "clearance_in": 0.25, "box_style": "mailer-box",
            "monthly_shipments": 500, "rate_per_unit": 2.0,
        }
        a = dw.calculate_savings(in_payload)
        b = dw.calculate_savings(mm_payload)
        self.assertEqual(a["system"], "imperial")   # profile-driven, NOT unit-driven
        self.assertEqual(b["system"], "imperial")
        self.assertEqual(a["current"]["billable_weight"], b["current"]["billable_weight"])
        self.assertEqual(a["optimal"]["billable_weight"], b["optimal"]["billable_weight"])
        self.assertEqual(a["savings"]["billable_weight_saved"], b["savings"]["billable_weight_saved"])
        self.assertEqual(a["savings"]["est_savings_per_order"], b["savings"]["est_savings_per_order"])
        self.assertEqual(a["savings"]["est_savings_per_month"], b["savings"]["est_savings_per_month"])
        # endpoints agree too
        ja = self.c.post("/api/dim/savings", json=in_payload).get_json()
        jb = self.c.post("/api/dim/savings", json=mm_payload).get_json()
        self.assertEqual(ja["savings"]["est_savings_per_month"], jb["savings"]["est_savings_per_month"])
        self.assertEqual(ja["current"]["billable_weight"], jb["current"]["billable_weight"])

    def test_t18_full_calculator_mm_vs_inch_identical(self):
        base_in = {
            "product": {"L": 11, "W": 9, "H": 7, "unit": "in"},
            "weight": {"value": 1, "unit": "lb"},
            "padding_mm": 0, "carrier": "ups_daily", "board_t": 1.5,
        }
        base_mm = {
            "product": {"L": 11 * 25.4, "W": 9 * 25.4, "H": 7 * 25.4, "unit": "mm"},
            "weight": {"value": 453.59237, "unit": "g"},
            "padding_mm": 0, "carrier": "ups_daily", "board_t": 1.5,
        }
        a = dw.calculate(base_in)
        b = dw.calculate(base_mm)
        self.assertEqual(a["unit_label"], "lb")
        self.assertEqual(b["unit_label"], "lb")   # ups_daily profile is imperial in both cases
        for k in ("dim_weight", "billable_weight"):
            self.assertEqual(a["snug"][k], b["snug"][k], k)
            self.assertEqual(a["oversize"][k], b["oversize"][k], k)
        self.assertEqual(a["savings"]["billable_weight_saved"], b["savings"]["billable_weight_saved"])
        ja = self.c.post("/api/dim/calculate", json=base_in).get_json()
        jb = self.c.post("/api/dim/calculate", json=base_mm).get_json()
        self.assertEqual(ja["snug"]["billable_weight"], jb["snug"]["billable_weight"])
        self.assertEqual(ja["savings"]["billable_weight_saved"], jb["savings"]["billable_weight_saved"])

    # ---- T19: DHL profile ÷5000, no dim rounding, 0.5 kg step → DIM 0.48 → billable 0.5 kg
    def test_t19_dhl_profile(self):
        prof = dw.make_profile("dhl", "DHL Express · international", "metric", 5000,
                               dim_round="none", step=0.5)
        r = dw.dim_core({"L": 198, "W": 146, "H": 83}, 120.0, prof)
        self.assertAlmostEqual(r["dim_raw"], 0.48, delta=0.005)
        self.assertAlmostEqual(r["dim_weight"], 0.5, delta=1e-9)
        self.assertAlmostEqual(r["billable"], 0.5, delta=1e-9)
        rule = r["rule_line"]
        self.assertIn("5,000 cm³/kg", rule)
        self.assertIn("no dimension rounding", rule)
        self.assertIn("0.5 kg", rule)
        # legacy calc_box agrees
        cb = dw.calc_box({"L": 198, "W": 146, "H": 83}, 120.0, "dhl", "metric")
        self.assertAlmostEqual(cb["billable_kg"], 0.5, delta=1e-9)
        self.assertIn("5,000 cm³/kg", cb["rule_line"])
        # API surface (rule line present on the DIM calculator response)
        j = self.c.post("/api/dim/calculate", json={
            "product": {"L": 180, "W": 130, "H": 70, "unit": "mm"},
            "weight": {"value": 120, "unit": "g"}, "padding_mm": 0, "carrier": "dhl", "board_t": 1.5,
        }).get_json()
        self.assertIn("5,000 cm³/kg", j["rule_line"])
        self.assertIn("no dimension rounding", j["rule_line"])

    # ---- T20: three separately labelled volumes
    def test_t20_three_labelled_volumes(self):
        prof = dw.make_profile("ups_daily", "UPS · Daily Rates (US)", "imperial", 139,
                               dim_round="ceil_in", step=1.0)
        outer = {"L": 7.99 * 25.4, "W": 5.74 * 25.4, "H": 3.24 * 25.4}
        inner = {k: outer[k] - 6.0 for k in ("L", "W", "H")}   # 3 mm board each side (B-Flute)
        r = dw.dim_core(outer, 500.0, prof, inner_mm=inner)
        v = r["volumes"]
        self.assertEqual(v["inner"]["line"], "Internal cavity volume (127.9 in³)")
        self.assertEqual(v["outer_actual"]["line"], "Actual outer volume (148.6 in³)")
        self.assertIn("Carrier rounded volume (192 in³ — 8×6×4", v["carrier_rounded"]["line"])
        self.assertEqual(v["inner"]["value"], 127.9)
        self.assertEqual(v["outer_actual"]["value"], 148.6)
        self.assertEqual(v["carrier_rounded"]["value"], 192)
        # same three lines surface on the home wedge API for the RSC 3 mm board
        w = dw.calculate_savings(_wedge_payload(current_box={"L": 7.99, "W": 5.74, "H": 3.24},
                                                box_style="rsc-shipping-box"))
        cur_lines = [v["line"] for v in w["current"]["volumes"].values() if isinstance(v, dict) and v.get("line")]
        self.assertIn("Internal cavity volume (127.9 in³)", cur_lines)
        self.assertIn("Actual outer volume (148.6 in³)", cur_lines)
        self.assertTrue(any("Carrier rounded volume (192 in³ — 8×6×4" in s for s in cur_lines))
        # full calculator response carries the three labelled volumes too
        j = _unlocked_client().post("/api/dim/calculate", json={
            "product": {"L": 180, "W": 130, "H": 70, "unit": "mm"},
            "weight": {"value": 500, "unit": "g"}, "padding_mm": 0, "carrier": "ups_daily", "board_t": 3,
        }).get_json()
        sv = j["snug"]["volumes"]
        self.assertIsNotNone(sv["inner"]["line"])
        self.assertIn("Actual outer volume", sv["outer_actual"]["line"])
        self.assertIn("Carrier rounded volume", sv["carrier_rounded"]["line"])
        # JS surfaces the labelled lines
        self.assertIn("wedge-volumes", _js("wedge.js"))
        self.assertIn("dimVolumes", _js("calculator.js"))

    # ---- T21: actual weight is rounded UP too (10.2 lb → 11 lb)
    def test_t21_actual_weight_rounds_up(self):
        prof = dw.make_profile("ups_daily", "UPS · Daily Rates (US)", "imperial", 139,
                               dim_round="ceil_in", step=1.0)
        r = dw.dim_core({"L": 10 * 25.4, "W": 8 * 25.4, "H": 5 * 25.4}, 10.2 * 453.59237, prof)
        self.assertAlmostEqual(r["dim_weight"], 3.0, delta=0.01)     # 400 ÷ 139 = 2.88 → 3 lb
        self.assertAlmostEqual(r["actual_raw"], 10.2, delta=0.01)
        self.assertAlmostEqual(r["actual_billed"], 11.0, delta=1e-9)  # 10.2 → 11
        self.assertAlmostEqual(r["billable"], 11.0, delta=1e-9)

    # ---- T22: divisor 139 → 166 updates rule caption & results instantly, no stale "÷139"
    def test_t22_divisor_switch_updates_everything(self):
        a = dw.calculate_savings(_wedge_payload(divisor_preset="us_domestic"))
        b = dw.calculate_savings(_wedge_payload(divisor_preset="us_retail"))
        self.assertEqual(a["divisor"], 139.0)
        self.assertEqual(b["divisor"], 166.0)
        self.assertIn("139", a["display"]["rule_line"])
        self.assertIn("166", b["display"]["rule_line"])
        blob = json.dumps(b, ensure_ascii=False)
        self.assertNotIn("÷ 139", blob)          # zero stale ÷139 rule text anywhere in the 166 result
        self.assertNotIn("÷139", blob)
        self.assertNotIn("139 in³/lb", blob)
        self.assertIn("166", b["display"]["formula_current"])
        self.assertIn("166", b["basis"]["dim_rule"])
        self.assertNotEqual(a["current"]["dim_raw"], b["current"]["dim_raw"])
        # API endpoints
        jb = self.c.post("/api/dim/savings", json=_wedge_payload(divisor_preset="us_retail")).get_json()
        self.assertEqual(jb["divisor"], 166.0)
        jblob = json.dumps(jb, ensure_ascii=False)
        self.assertNotIn("÷ 139", jblob)
        self.assertIn("÷ 166", jb["display"]["rule_line"])
        jc = self.c.post("/api/dim/calculate", json={
            "product": {"L": 10, "W": 8, "H": 5, "unit": "in"}, "weight": {"value": 2, "unit": "lb"},
            "padding_mm": 0, "carrier": "ups_retail", "board_t": 1.5,
        }).get_json()
        self.assertEqual(jc["carrier"]["divisor"], 166)
        self.assertIn("166", jc["rule_line"])
        self.assertNotIn("139", jc["rule_line"])
        # UI: 166 preset option + render driven by the server rule line
        html = self.c.get("/").data.decode()
        self.assertIn('value="us_retail"', html)
        self.assertIn("US Retail · 166 in³/lb", html)
        self.assertIn("r.rule_line", _js("wedge.js"))
        self.assertIn("r.rule_line", _js("calculator.js"))
        self.assertIn("[els.unit, els.weightUnit, els.carrier, els.boardT, els.boxStyle].forEach(function (el) {\n    if (el) el.addEventListener('change', run);", _js("calculator.js"))

    # ---- T23: actual weight change updates on input events (no blur)
    def test_t23_weight_input_event(self):
        wjs = _js("wedge.js")
        cjs = _js("calculator.js")
        self.assertIn("[els.prodL, els.prodW, els.prodH, els.weight, els.monthly, els.curL, els.curW, els.curH, els.rate, els.customDivisor,\n    els.tare, els.paddingW, els.tapeW, els.customDivisor]", wjs)
        self.assertIn(".forEach(function (el) { if (el) el.addEventListener('input', function () { if (el === els.customDivisor) syncDivisor(); schedule(); }); });", wjs)
        self.assertIn("[els.L, els.W, els.H, els.weightValue, els.boxTare, els.padWeight, els.tapeAllow].forEach(function (el) {\n    if (el) el.addEventListener('input', schedule);", cjs)
        self.assertNotIn("weight.addEventListener('blur'", wjs)
        self.assertNotIn("weightValue.addEventListener('blur'", cjs)
        # the API itself applies the new weight immediately
        a = dw.calculate_savings(_wedge_payload())
        b = dw.calculate_savings(_wedge_payload(weight={"value": 2.4, "unit": "lb"}))
        self.assertNotEqual(a["current"]["actual_weight"], b["current"]["actual_weight"])

    # ---- T24: blank monthly volume → no monthly savings
    def test_t24_blank_monthly_hides_monthly_savings(self):
        for monthly in (None, ""):
            r = dw.calculate_savings(_wedge_payload(monthly_shipments=monthly))
            self.assertIsNone(r["display"]["est_per_month"])
            self.assertIsNone(r["savings"]["est_savings_per_month"])
            self.assertIsNone(r["monthly_shipments"])
            self.assertFalse(r["savings"]["monthly_shown"])
        j = self.c.post("/api/dim/savings", json=_wedge_payload(monthly_shipments=None)).get_json()
        self.assertIsNone(j["display"]["est_per_month"])
        self.assertIsNone(j["savings"]["est_savings_per_month"])
        # with a volume it still shows
        r2 = dw.calculate_savings(_wedge_payload())
        self.assertEqual(r2["display"]["est_per_month"], "$1,000.00")
        wjs = _js("wedge.js")
        self.assertIn("mraw === '' ? null", wjs)
        self.assertIn("if (d.est_per_month)", wjs)
        # 2026-12-26: no server-rendered result before input — the hero template shows a placeholder
        # and wedge.js renders the monthly line only when d.est_per_month exists.
        tpl = open(os.path.join(ROOT, "templates", "_dim_wedge.html"), encoding="utf-8").read()
        self.assertIn("{{ wedge_placeholder }}", tpl)
        self.assertIn("Your estimate appears here", dw.WEDGE_PLACEHOLDER)
        self.assertNotIn("est_per_month", tpl)

    # ---- T25: box tare estimate = blank area × board gsm (manual override allowed)
    def test_t25_box_tare_estimate_and_override(self):
        inner = {"L": 190.5, "W": 139.7, "H": 76.2}
        tare = dw.estimate_box_tare_g("mailer-box", inner, 1.5, board_key="eflute")
        self.assertIsNotNone(tare)
        self.assertEqual(tare["source"], "estimated")
        self.assertEqual(tare["board_gsm"], 390.0)
        doc = g.build_dieline("mailer-box", inner["L"], inner["W"], inner["H"], board="eflute")
        self.assertAlmostEqual(tare["grams"], doc["stats"]["blank_area_m2"] * 390.0, delta=0.15)
        self.assertIn("blank area", tare["formula"])
        self.assertIn("390 g/m²", tare["formula"])
        # wedge: auto tare in the response + actual weight includes it
        r = dw.calculate_savings(_wedge_payload())
        self.assertEqual(r["box_tare"]["optimal"]["source"], "estimated")
        self.assertGreater(r["box_tare"]["optimal"]["grams"], 0)
        self.assertAlmostEqual(r["actual_breakdown"]["optimal_total_g"],
                               0.8 * 453.59237 + r["box_tare"]["optimal"]["grams"], delta=0.5)
        # manual override wins
        ov = dw.calculate_savings(_wedge_payload(box_tare_g=120))
        self.assertEqual(ov["box_tare"]["optimal"]["source"], "manual")
        self.assertEqual(ov["box_tare"]["optimal"]["grams"], 120.0)
        # full calculator: estimate + override via API (pass view — the 2026-12-29 free view hides it)
        base = {"product": {"L": 200, "W": 150, "H": 100, "unit": "mm"},
                "weight": {"value": 500, "unit": "g"}, "padding_mm": 0, "carrier": "ups_daily", "board_t": 1.5}
        uc = _unlocked_client()
        j = uc.post("/api/dim/calculate", json=base).get_json()
        ts = j["box_tare"]["snug"]
        self.assertEqual(ts["source"], "estimated")
        self.assertIn("blank area", ts["formula"])
        self.assertIn("390 g/m²", ts["formula"])
        self.assertAlmostEqual(j["actual_breakdown"]["snug_total_g"], 500 + ts["grams"], delta=0.6)
        jo = uc.post("/api/dim/calculate", json=dict(base, box_tare_g=90)).get_json()
        self.assertEqual(jo["box_tare"]["snug"]["source"], "manual")
        self.assertEqual(jo["box_tare"]["snug"]["grams"], 90.0)
        self.assertAlmostEqual(jo["actual_breakdown"]["snug_total_g"], 590.0, delta=0.01)
        # free view: grams only (blank area / formula removed), dims locked
        jf = self.c.post("/api/dim/calculate", json=base).get_json()
        self.assertTrue(jf["dims_locked"])
        self.assertEqual(jf["box_tare"]["snug"]["source"], "estimated")
        self.assertIsNone(jf["box_tare"]["snug"].get("formula"))
        self.assertNotIn("oversize", jf["box_tare"])
        # UI inputs exist
        html = self.c.get("/dim-weight-calculator").data.decode()
        for needle in ('id="boxTare"', 'id="boxStyle"', 'id="padWeight"', 'id="tapeAllow"'):
            self.assertIn(needle, html)
        home = self.c.get("/").data.decode()
        for needle in ('id="wTare"', 'id="wPaddingW"', 'id="wTapeW"'):
            self.assertIn(needle, home)


# =============================================================================================
# Phase 4 — Export Layer Unity, Bleed, Grain, Tolerance (T26–T28)
# =============================================================================================

class Phase4ExportTests(unittest.TestCase):
    UNIFIED = ("CUT", "CREASE", "GLUE", "BLEED", "SAFE", "DIMENSIONS", "NOTES", "GRAIN", "PERF")

    def setUp(self):
        self.c = APP.test_client()

    def test_t26_unified_layers_and_notes_in_all_formats(self):
        # mailer with tear strip (PERF) + tuck-end-carton (GLUE) + rsc
        docs = [
            g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=3, options={"tear_strip": "on"}),
            g.build_dieline("tuck-end-carton", 100, 60, 140, board="fc350", bleed=3),
            g.build_dieline("rsc-shipping-box", 300, 200, 150, board="bflute", bleed=3),
        ]
        for doc in docs:
            with self.subTest(slug=doc["structure"]):
                svg = ex.to_svg(doc).decode("utf-8")
                root = ET.fromstring(svg)
                layers = {c.get("data-layer") for c in root.iter() if c.get("data-layer")}
                for lname in ("CUT", "CREASE", "BLEED", "SAFE", "DIMENSIONS", "NOTES", "GRAIN"):
                    self.assertIn(lname, layers, "%s missing in SVG" % lname)
                if doc["layers"].get("perf"):
                    self.assertIn("PERF", layers)
                if doc["glue"]["count"]:
                    self.assertIn("GLUE", layers)
                # grain arrow exists as a GRAIN group with lines
                gid = {c.get("id"): c for c in root.findall(NS + "g")}
                self.assertIn("grain", gid)
                self.assertGreaterEqual(len(gid["grain"].findall(NS + "line")), 3)
                self.assertIn("grain", svg.lower())
                # §1.2 tolerance + inside/outside + grain direction printed in NOTES
                self.assertIn("±1.0 mm carton / ±1.5 mm E·B flute / ±2.0 mm C·BC flute", svg)
                self.assertIn("INSIDE face up", svg)
                self.assertIn("Grain / flute direction", svg)
                self.assertIn("Tolerance:", svg)
                self.assertIn(doc["name"], svg)
                self.assertIn(doc["code"], svg)
                self.assertIn("ParcelDie dieline v2.5", svg)
                # DXF: unified layer names + notes/grain content
                dxf = ex.to_dxf(doc).decode("ascii")
                for lname in ("CUT", "CREASE", "BLEED", "SAFE", "DIMENSIONS", "NOTES", "GRAIN", "PERF"):
                    self.assertIn("\n2\n%s\n" % lname, dxf, "DXF layer %s" % lname)
                if doc["glue"]["count"]:
                    self.assertIn("\n2\nGLUE\n", dxf)
                self.assertIn("+/-1.0 mm carton / +/-1.5 mm E-B flute / +/-2.0 mm C-BC flute", dxf)
                self.assertIn("INSIDE face up", dxf)
                self.assertIn("Grain / flute direction", dxf)
                self.assertIn("0\nTEXT\n8\nNOTES\n", dxf)
                self.assertIn("0\nLINE\n8\nGRAIN\n", dxf)
                self.assertIn("0\nLINE\n8\nSAFE\n", dxf)
                # PDF: unified layer key + notes + TrimBox/BleedBox
                pdf = ex.to_pdf(doc)
                ptxt = pdf.decode("latin-1")
                for lname in self.UNIFIED:
                    self.assertIn(lname, ptxt, "PDF layer key %s" % lname)
                self.assertIn("1.0 mm carton", ptxt)
                self.assertIn("INSIDE face up", ptxt)
                self.assertIn("Grain / flute direction", ptxt)
                self.assertIn("/TrimBox", ptxt)
                self.assertIn("/BleedBox", ptxt)
                # AI: honest label + notes (tolerance / view / grain) on the single page
                ai = ex.to_ai(doc)
                atxt = ai.decode("latin-1")
                self.assertIn("Illustrator-compatible PDF", atxt)
                self.assertIn("1.0 mm carton", atxt)
                self.assertIn("INSIDE face up", atxt)
                self.assertIn("Grain / flute direction", atxt)
                self.assertIn("/TrimBox", atxt)
                self.assertIn("/BleedBox", atxt)

    def test_t26_er_export_label_and_layer_names_api(self):
        # sample download endpoint also carries the unified layers
        r = self.c.get("/api/sample/mailer-box-layered.svg")
        self.assertEqual(r.status_code, 200)
        svg = r.data.decode("utf-8")
        for layer in ("CUT", "CREASE", "BLEED", "SAFE", "DIMENSIONS", "NOTES", "GRAIN"):
            self.assertIn('data-layer="%s"' % layer, svg)
        self.assertIn("±1.0 mm carton", svg)
        # generator template tooltips mention the unified layer table + honest .ai label
        gen = self.c.get("/dieline/mailer-box").data.decode()
        self.assertIn("SAFE", gen)
        self.assertIn("NOTES", gen)
        self.assertIn("GRAIN", gen)
        self.assertIn("Illustrator-compatible", gen)

    def test_t27_sheet_size_is_blank_plus_2x_bleed(self):
        for bleed in (0, 3, 5):
            doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=bleed)
            sh = doc["sheet"]
            self.assertAlmostEqual(sh["sheet_w"], sh["w"] + 2 * bleed, places=2)
            self.assertAlmostEqual(sh["sheet_h"], sh["h"] + 2 * bleed, places=2)
        d3 = g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=3)
        self.assertAlmostEqual(d3["sheet"]["sheet_w"] - d3["stats"]["flat_w"], 6.0, places=2)
        self.assertAlmostEqual(d3["sheet"]["sheet_h"] - d3["stats"]["flat_h"], 6.0, places=2)
        self.assertEqual(d3["sheet"]["trim_box"], [d3["sheet"]["margin"], d3["sheet"]["margin"],
                                                  round(d3["sheet"]["margin"] + d3["stats"]["flat_w"], 3),
                                                  round(d3["sheet"]["margin"] + d3["stats"]["flat_h"], 3)])
        # NOTES + spec sheet print the sheet size; PDF BleedBox width == sheet_w
        svg = ex.to_svg(d3).decode("utf-8")
        self.assertIn("Sheet size (blank + 2 × bleed)", svg)
        self.assertIn("%.1f × %.1f mm" % (d3["sheet"]["sheet_w"], d3["sheet"]["sheet_h"]), svg)
        pdf = ex.to_pdf(d3)
        m = re.search(rb"/BleedBox\s*\[([^\]]+)\]", pdf)
        self.assertIsNotNone(m)
        vals = [float(v) for v in m.group(1).split()]
        self.assertAlmostEqual((vals[2] - vals[0]) / PT_PER_MM, d3["sheet"]["sheet_w"], delta=0.05)
        self.assertAlmostEqual((vals[3] - vals[1]) / PT_PER_MM, d3["sheet"]["sheet_h"], delta=0.05)
        mt = re.search(rb"/TrimBox\s*\[([^\]]+)\]", pdf)
        tv = [float(v) for v in mt.group(1).split()]
        self.assertAlmostEqual((tv[2] - tv[0]) / PT_PER_MM, d3["sheet"]["w"], delta=0.05)
        # UI stats show the sheet size row
        js = _js("generator.js")
        self.assertIn("Sheet size (blank + 2 × bleed)", js)
        self.assertIn("d.sheet.sheet_w", js)

    def test_t28_bleed_100_rejected_not_silently_reset(self):
        # API rejects with explicit allowed range
        r = self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&board=eflute&bleed=100")
        self.assertEqual(r.status_code, 400)
        j = r.get_json()
        self.assertEqual(j["error"], "bad_bleed")
        self.assertIn("0 and 10", j["message"])
        self.assertIn("100", j["message"])
        # page via URL: pre.bleed stays 100 (NOT silently reset to 3), doc invalid, error shown
        r2 = self.c.get("/dieline/mailer-box?L=200&W=150&H=50&board=eflute&bleed=100")
        self.assertEqual(r2.status_code, 200)
        html = r2.data.decode()
        pd = _page_data(html)
        self.assertEqual(str(pd["pre"]["bleed"]), "100")
        self.assertIsNone(pd["doc"])
        self.assertIn("Bleed must be between 0 and 10 mm", pd["preError"])
        self.assertIn("Bleed must be between 0 and 10 mm", html)
        for fmt in ("svg", "pdf", "ai", "dxf"):
            b = re.search(r'<button[^>]*data-export="%s"[^>]*>' % fmt, html)
            self.assertIn("disabled", b.group(0), fmt)
        # boundaries: 0 and 10 allowed, 10.5 rejected
        self.assertEqual(self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&board=eflute&bleed=0").status_code, 200)
        self.assertEqual(self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&board=eflute&bleed=10").status_code, 200)
        self.assertEqual(self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&board=eflute&bleed=10.5").status_code, 400)
        # JS enforces the same 0–10 range before any request
        js = _js("generator.js")
        self.assertIn("BLEED_MIN_MM = 0, BLEED_MAX_MM = 10", js)

    def test_display_precision_mm_and_inch(self):
        # mm 0.1 mm / inch 0.001 in (never 0.01 in)
        js = _js("generator.js")
        self.assertIn("fmtNum(mm / MM_PER_IN, 3)", js)
        self.assertNotIn("fmtNum(mm / MM_PER_IN, 2)", js)
        self.assertIn("isInch() ? 3 : 1", js)
        pre = A._display_pre({"L": "200", "W": "150", "H": "50", "unit": "in", "t": "1.5"})
        self.assertEqual(pre["L_disp"], "7.874")     # 200 / 25.4 = 7.874015…
        self.assertEqual(pre["H_disp"], "1.969")
        self.assertNotEqual(pre["L_disp"], "7.87")


# =============================================================================================
# Phase 5 — UX State Fixes (T30–T31)
# =============================================================================================

class Phase5UxStateTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()
        self.main_js = _js("main.js")
        self.gen_js = _js("generator.js")

    # ---- T30: closing Paddle without paying keeps the generator intact, modal closes, no /thanks
    def test_t30_paddle_always_returns_overlay_token(self):
        class _Resp:
            status_code = 200

            def json(self):
                return {"data": {"id": "txn_live_123",
                                 "checkout": {"url": "https://parceldie.com/thanks?order=ord_x"}}}

        orig = pay.requests.post
        pay.requests.post = lambda *a, **k: _Resp()
        try:
            order = A.STORE.create_order("single", "paddle")
            url = pay._paddle_create_transaction(A.CFG, order, "https://parceldie.com")
        finally:
            pay.requests.post = orig
        self.assertEqual(url, "paddle-overlay:txn_live_123")
        self.assertNotIn("/thanks", url)

    def test_t30_close_event_closes_modal_and_never_redirects(self):
        js = self.main_js
        i = js.index("function onCheckoutClosed()")
        block = js[i:i + 1400]
        self.assertIn("PD.closeDialog()", block)
        self.assertIn("PD._after = null", block)
        self.assertIn("no payment was taken", block)
        self.assertNotIn("location", block)
        self.assertNotIn("/thanks", block)
        # buy(): overlay token path opens Paddle.Checkout.open and returns (no redirect)
        b = js.index("if (String(j.checkout_url).indexOf('paddle-overlay:') === 0)")
        bblock = js[b:b + 900]
        self.assertIn("P.Checkout.open({ transactionId: txn })", bblock)
        self.assertNotIn("location.href", bblock)
        # only a payment-complete callback can finish the checkout (finishPaid)
        self.assertIn("if (name === 'checkout.completed'", js)
        self.assertIn("confirmOnce(PD._checkout.orderId, PD._checkout.claimCode)", js)

    # ---- T31: board switch (E-Flute → B-Flute) updates summary / preview / formula / exports in one cycle
    def test_t31_board_switch_updates_everything_in_same_cycle(self):
        a = g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=3)
        b = g.build_dieline("mailer-box", 200, 150, 50, board="bflute", bleed=3)
        self.assertAlmostEqual(a["dims"]["outer"]["L"], 213.5, delta=0.1)
        self.assertAlmostEqual(b["dims"]["outer"]["L"], 227.0, delta=0.1)
        rows_a = {r["label"]: r for r in a["formula_table"]["rows"]}
        rows_b = {r["label"]: r for r in b["formula_table"]["rows"]}
        self.assertAlmostEqual(rows_a["Roll ×2"]["w"], 3.75, delta=0.01)
        self.assertAlmostEqual(rows_b["Roll ×2"]["w"], 7.5, delta=0.01)
        self.assertTrue(any("B-Flute" in w for w in b["warnings"]))
        self.assertFalse(any("B-Flute" in w for w in a["warnings"]))
        # exports follow the new board in the same request
        svg_a = ex.to_svg(a).decode()
        svg_b = ex.to_svg(b).decode()
        self.assertNotEqual(svg_a, svg_b)
        self.assertIn("B-Flute", svg_b)
        self.assertIn("227.0", svg_b)
        # API reflects the switch immediately
        ja = self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&board=eflute&bleed=3").get_json()
        jb = self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&board=bflute&bleed=3").get_json()
        self.assertAlmostEqual(ja["dims"]["outer"]["L"], 213.5, delta=0.1)
        self.assertAlmostEqual(jb["dims"]["outer"]["L"], 227.0, delta=0.1)
        self.assertNotEqual(ja["formula_table"]["rows"], jb["formula_table"]["rows"])
        # JS: board change → fetchDoc() → renderAll() (stats + formula + warnings + 2D) in the same then()
        i = self.gen_js.index("els.board.addEventListener('change', function () {")
        block = self.gen_js[i:i + 600]
        self.assertIn("fetchDoc();", block)
        f = self.gen_js.index("function fetchDoc(after) {")
        fblock = self.gen_js[f:f + 2200]
        self.assertIn("doc = res.body;", fblock)
        self.assertIn("setExportsEnabled(!BETA && !blockedNow);", fblock)
        self.assertIn("renderAll();", fblock)
        r = self.gen_js.index("function renderAll() {")
        rblock = self.gen_js[r:r + 900]
        for call in ("render2D(doc)", "renderStats(doc)", "renderFormula(doc)", "renderWarnings(doc)"):
            self.assertIn(call, rblock)
        # export URL is built at click time from the current state (boardParam)
        e = self.gen_js.index("function exportFile(fmt, isRetry) {")
        eblock = self.gen_js[e:e + 700]
        self.assertIn("'/api/export/' + state.slug + '/' + fmt + '?' + qs()", eblock)
        self.assertIn("return 'board=' + encodeURIComponent(state.board);", self.gen_js)


if __name__ == "__main__":
    unittest.main()
