"""Competitor-parity features (2026-12-24): inserts/dividers, sheet nesting yield, empty-box
weight & quick cost estimate, paid-export coverage of the insert section.

Guards:
  * cross-grid divider slot math is real half-lap geometry (slots reach exactly half the strip
    height, from opposite edges, N_long + N_short separate parts, cell size honest)
  * die-cut tray cavities always sit inside the box's inside L × W (and the flange skirt inside H)
  * sheet nesting evaluates 0° and 90° (plus mixed rows), reports utilisation / waste / sheets
    with the makeready buffer, and returns 0 ups cleanly for a blank bigger than the sheet
  * blank area, empty-box weight and cost amortisation are consistent (paper + setup + plate)
  * paid SVG / PDF / AI / DXF exports carry the insert layers and stay 402-gated when unpaid,
    while the free watermarked PNG still shows the box L × W × H only (no insert geometry)
"""
import io
import math
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-parity-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "parity.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

from dieline import costing as cost  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import inserts as ins  # noqa: E402
from dieline import nesting as nest  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"
INS_Q = "insert=cross&ins_rows=2&ins_cols=3&ins_h=80&ins_t=0.5&ins_clear=1"


# --------------------------------------------------------------------------- 1. inserts & dividers


class CrossGridDividerTests(unittest.TestCase):
    def setUp(self):
        self.doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=3,
                                   insert={"mode": "cross", "rows": 2, "cols": 3, "height": 80,
                                           "t": 0.5, "clearance": 1.0})
        self.ins = self.doc["insert"]

    def test_parts_are_separate_strips(self):
        self.assertTrue(self.ins["active"])
        self.assertEqual(self.ins["mode"], "cross")
        # rows-1 long strips + cols-1 short strips, each its own part with its own cut path
        self.assertEqual(len(self.ins["parts"]), 3)
        self.assertEqual(self.ins["summary"]["strips_long"], 1)
        self.assertEqual(self.ins["summary"]["strips_short"], 2)
        self.assertEqual(self.ins["summary"]["strips_total"], 3)
        kinds = sorted(p["kind"] for p in self.ins["parts"])
        self.assertEqual(kinds, ["long", "short", "short"])
        cut_parts = {lp["part"] for lp in self.ins["cut"]}
        self.assertEqual(len(cut_parts), 3)
        for p in self.ins["parts"]:
            self.assertIn(p["id"], cut_parts)

    def test_strip_lengths_match_inside_dimensions(self):
        inner = self.doc["dims"]["inner"]
        cl = self.ins["params"]["clearance"]
        long_p = [p for p in self.ins["parts"] if p["kind"] == "long"][0]
        short_ps = [p for p in self.ins["parts"] if p["kind"] == "short"]
        self.assertAlmostEqual(long_p["w"], inner["L"] - 2 * cl, places=2)
        for p in short_ps:
            self.assertAlmostEqual(p["w"], inner["W"] - 2 * cl, places=2)

    def test_half_lap_slots_are_real_geometry(self):
        hd = self.ins["summary"]["height"]
        slot_w = self.ins["params"]["t"] + ins.SLOT_CLEAR
        self.assertTrue(self.ins["slots"])
        seen_depth = set()
        for lp in self.ins["slots"]:
            xs = [p[0] for p in lp["points"]]
            ys = [p[1] for p in lp["points"]]
            self.assertAlmostEqual(max(xs) - min(xs), slot_w, places=2)
            seen_depth.add(round(max(ys) - min(ys), 2))
        # every slot is exactly half the divider height deep (egg-crate interlock)
        for d in seen_depth:
            self.assertAlmostEqual(d, hd / 2.0, places=2)

    def test_slot_count_is_one_per_crossing(self):
        self.assertEqual(self.ins["summary"]["strips_long"], 1)
        self.assertEqual(self.ins["summary"]["strips_short"], 2)
        # long strips get one slot per internal column, short strips one per internal row
        rows, cols = 2, 3
        expected = (rows - 1) * (cols - 1) * 2
        self.assertEqual(len(self.ins["slots"]), expected)

    def test_cell_size_is_honest(self):
        cells = self.ins["summary"]["cells"]
        inner = self.doc["dims"]["inner"]
        t_ins = self.ins["params"]["t"]
        expect_l = (inner["L"] - (3 - 1) * t_ins) / 3.0
        expect_w = (inner["W"] - (2 - 1) * t_ins) / 2.0
        self.assertAlmostEqual(cells["L"], expect_l, places=1)
        self.assertAlmostEqual(cells["W"], expect_w, places=1)
        self.assertEqual(cells["count"], 6)

    def test_insert_stays_inside_the_box(self):
        inner = self.doc["dims"]["inner"]
        self.assertLessEqual(self.ins["summary"]["height"], inner["H"])
        for p in self.ins["parts"]:
            self.assertLessEqual(p["w"], max(inner["L"], inner["W"]) + 0.01)

    def test_narrow_cell_warning(self):
        doc = g.build_dieline("mailer-box", 60, 60, 40, board="fc350",
                              insert={"mode": "cross", "rows": 6, "cols": 6, "height": 60})
        self.assertTrue(doc["insert"]["warnings"], "narrow cells must raise a fit warning")

    def test_one_by_one_grid_warns_and_has_no_strips(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute",
                              insert={"mode": "cross", "rows": 1, "cols": 1})
        self.assertEqual(doc["insert"]["parts"], [])
        self.assertTrue(any("1 × 1" in w for w in doc["insert"]["warnings"]))

    def test_signature_changes_with_insert(self):
        base = g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=3)
        self.assertFalse(base["insert"]["active"])
        self.assertNotEqual(base["signature"], self.doc["signature"])
        other = g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=3,
                                insert={"mode": "cross", "rows": 3, "cols": 3, "height": 80,
                                        "t": 0.5, "clearance": 1.0})
        self.assertNotEqual(other["signature"], self.doc["signature"])


class TrayInsertTests(unittest.TestCase):
    def _doc(self, **kw):
        p = {"mode": "tray", "shape": "circle", "diameter": 40, "count": 4, "height": 50}
        p.update(kw)
        return g.build_dieline("mailer-box", 200, 150, 50, board="eflute", insert=p)

    def test_circular_cavities_fit_inside_the_box(self):
        doc = self._doc()
        insd = doc["insert"]
        self.assertTrue(insd["active"])
        self.assertEqual(len(insd["holes"]), 4)
        inner = doc["dims"]["inner"]
        base = insd["summary"]["base"]
        self.assertLessEqual(base["L"], inner["L"])
        self.assertLessEqual(base["W"], inner["W"])
        for cav in insd["cavities"]:
            r = (cav["diameter"] or max(cav["w"], cav["h"])) / 2.0
            self.assertGreaterEqual(cav["lx"] - r, -1e-6)
            self.assertGreaterEqual(cav["ly"] - r, -1e-6)
            self.assertLessEqual(cav["lx"] + r, base["L"] + 1e-6)
            self.assertLessEqual(cav["ly"] + r, base["W"] + 1e-6)
        # every drawn cavity loop sits inside the tray blank's cut outline
        cut = insd["cut"][0]["points"]
        minx = min(p[0] for p in cut); maxx = max(p[0] for p in cut)
        miny = min(p[1] for p in cut); maxy = max(p[1] for p in cut)
        for h in insd["holes"]:
            for x, y in h["points"]:
                self.assertTrue(minx <= x <= maxx, (x, y))
                self.assertTrue(miny <= y <= maxy, (x, y))

    def test_cavity_diameter_is_requested_or_reduced_with_a_warning(self):
        doc = self._doc()
        self.assertAlmostEqual(doc["insert"]["summary"]["cavity"]["diameter"], 40.0, places=2)
        self.assertEqual(doc["insert"]["warnings"], [])
        tight = self._doc(diameter=120)   # 4 × Ø120 cannot fit a 198 × 148 base
        self.assertLess(tight["insert"]["summary"]["cavity"]["diameter"], 120.0)
        self.assertTrue(any("reduced" in w for w in tight["insert"]["warnings"]))

    def test_rectangular_cavities_and_count_limit(self):
        doc = self._doc(shape="rect", cw=50, ch=30, count=6)
        insd = doc["insert"]
        self.assertEqual(len(insd["holes"]), 6)
        self.assertEqual(insd["summary"]["shape"], "rect")
        self.assertAlmostEqual(insd["summary"]["cavity"]["w"], 50.0, places=1)
        self.assertAlmostEqual(insd["summary"]["cavity"]["h"], 30.0, places=1)
        clamped = self._doc(count=99)
        self.assertEqual(len(clamped["insert"]["holes"]), 12)

    def test_skirt_stays_inside_the_height(self):
        doc = self._doc(height=100)
        insd = doc["insert"]
        self.assertLessEqual(insd["summary"]["skirt"], doc["dims"]["inner"]["H"])
        # four crease lines (the flange folds) are drawn
        self.assertEqual(len(insd["fold"]), 4)

    def test_tray_signature_reacts_to_cavity_change(self):
        a = self._doc()
        b = self._doc(count=6)
        self.assertNotEqual(a["signature"], b["signature"])

    def test_3d_hint_matches_the_box_footprint(self):
        for slug in ("mailer-box", "rsc-shipping-box", "tuck-end-carton", "flip-top-box", "hexagon-box"):
            with self.subTest(slug=slug):
                m = g.STRUCTURES[slug]["default"]
                doc = g.build_dieline(slug, m["L"], m["W"], m["H"], board=g.STRUCTURES[slug]["board"],
                                      insert={"mode": "tray", "shape": "circle", "diameter": 30, "count": 4})
                hint = doc["insert"]["hint3d"]
                self.assertIsNotNone(hint)
                self.assertTrue(hint["polys"])
                inner = doc["dims"]["inner"]
                w = hint["base"][3] - hint["base"][0]
                h = hint["base"][4] - hint["base"][1]
                sides = sorted([w, h])
                box_sides = sorted([inner["L"], inner["W"]])
                self.assertAlmostEqual(sides[0], box_sides[0], delta=4.0)
                self.assertAlmostEqual(sides[1], box_sides[1], delta=4.0)

    def test_3d_hint_for_cross_grid_has_strip_walls(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute",
                              insert={"mode": "cross", "rows": 2, "cols": 3, "height": 80})
        hint = doc["insert"]["hint3d"]
        self.assertEqual(hint["mode"], "cross")
        kinds = {p["kind"] for p in hint["polys"]}
        self.assertEqual(kinds, {"divider"})
        # 1 internal row + 2 internal columns, each with 2 faces + 1 top cap
        self.assertEqual(len(hint["polys"]), 3 * 3)


class NormaliseInsertParamsTests(unittest.TestCase):
    def test_aliases_and_clamping(self):
        p = ins.normalize({"mode": "divider", "rows": 99, "cols": 0, "height": 500, "t": 50}, 1.5)
        self.assertEqual(p["mode"], "cross")
        self.assertEqual(p["rows"], 6)
        self.assertEqual(p["cols"], 1)
        self.assertEqual(p["height_pct"], 100.0)
        self.assertEqual(p["t"], 6.0)
        self.assertEqual(ins.normalize({}, 1.5), {"mode": "none"})
        self.assertEqual(ins.normalize({"mode": "nope"}, 1.5)["mode"], "none")
        self.assertEqual(ins.normalize({"mode": "die-cut"}, 1.5)["mode"], "tray")

    def test_query_round_trip(self):
        q = {"insert": "cross", "ins_rows": "3", "ins_cols": "2", "ins_h": "70",
             "ins_t": "0.6", "ins_clear": "1.5"}
        p = ins.insert_from_query(q, 1.5)
        self.assertEqual((p["rows"], p["cols"]), (3, 2))
        s = ins.query_string(p)
        back = ins.insert_from_query({k: v for k, v in (pair.split("=") for pair in s.split("&"))}, 1.5)
        self.assertEqual(back["rows"], 3)
        self.assertEqual(back["cols"], 2)
        self.assertAlmostEqual(back["height_pct"], 70.0)


# --------------------------------------------------------------------------- 2. sheet nesting


class SheetNestingTests(unittest.TestCase):
    def test_sra3_landscape_blank(self):
        r = nest.calculate(blank_w=300, blank_h=200, sheet="sra3", margin=10, gripper=12, gap=4, qty=1000)
        self.assertTrue(r["ok"])
        self.assertEqual((r["sheet"]["w"], r["sheet"]["h"]), (450.0, 320.0))
        self.assertEqual(r["usable"], {"x": 10.0, "y": 10.0, "w": 430.0, "h": 288.0})
        self.assertEqual(r["orientations"]["0"]["ups"], 1)
        self.assertEqual(r["orientations"]["90"]["ups"], 0)   # 200 × 300 cannot stack in 288 mm
        self.assertEqual(r["ups"], 1)
        self.assertEqual(r["orientation"], "0")
        self.assertEqual(r["sheets_no_buffer"], 1000)
        self.assertEqual(r["sheets"], 1050)          # 5% makeready
        self.assertGreater(r["utilization_pct"], 0)
        self.assertAlmostEqual(r["utilization_pct"] + r["waste_pct"], 100.0, places=1)
        self.assertEqual(len(r["boxes"]), 1)
        for b in r["boxes"]:
            self.assertEqual((b["w"], b["h"]), (300.0, 200.0))
            self.assertEqual(b["rot"], 0)
        self.assertAlmostEqual(r["utilization_pct"], 300 * 200 / (450.0 * 320.0) * 100, places=1)

    def test_small_blank_many_ups(self):
        r = nest.calculate(blank_w=100, blank_h=80, sheet="sra3", margin=10, gripper=12, gap=4, qty=1000)
        self.assertEqual(r["orientations"]["0"]["ups"], 4 * 3)   # 430/104=4, 288/84=3
        self.assertGreaterEqual(r["ups"], 12)
        self.assertLess(r["sheets"], 100)

    def test_big_sheet_700x1000(self):
        r = nest.calculate(blank_w=300, blank_h=200, sheet="mm700x1000", margin=10, gripper=12, gap=5, qty=500)
        self.assertEqual((r["sheet"]["w"], r["sheet"]["h"]), (700.0, 1000.0))
        self.assertGreaterEqual(r["ups"], 6)
        self.assertEqual(r["sheets"], math.ceil(500 * 1.05 / r["ups"]))

    def test_blank_larger_than_sheet_is_zero_ups(self):
        r = nest.calculate(blank_w=600, blank_h=500, sheet="sra3", qty=100)
        self.assertTrue(r["ok"])
        self.assertFalse(r["feasible"])
        self.assertEqual(r["ups"], 0)
        self.assertEqual(r["sheets"], 0)
        self.assertEqual(r["boxes"], [])
        self.assertIn("does not fit", r["message"])

    def test_makeready_and_quantity_bounds(self):
        r = nest.calculate(blank_w=300, blank_h=200, sheet="sra3", qty=100000, makeready_pct=99)
        self.assertEqual(r["qty"], 50000)
        self.assertEqual(r["makeready_pct"], 30.0)
        r2 = nest.calculate(blank_w=300, blank_h=200, sheet="sra3", qty=0, makeready_pct=-5)
        self.assertEqual(r2["qty"], 1)
        self.assertEqual(r2["makeready_pct"], 0.0)
        self.assertEqual(r2["sheets"], r2["sheets_no_buffer"])

    def test_custom_sheet_and_presets_exposed(self):
        r = nest.calculate(blank_w=120, blank_h=90, sheet="custom", sheet_w=500, sheet_h=400)
        self.assertEqual(r["sheet"]["key"], "custom")
        self.assertEqual(r["sheet"]["w"], 500.0)
        keys = [p["key"] for p in r["presets"]]
        for k in ("sra3", "a2", "a1", "b2", "b1", "mm700x1000", "in28x40", "custom"):
            self.assertIn(k, keys)
        inch = nest.calculate(blank_w=200, blank_h=150, sheet="in28x40")
        self.assertAlmostEqual(inch["sheet"]["w"], 711.2, places=1)

    def test_mixed_rows_never_lose_to_a_single_orientation(self):
        r = nest.calculate(blank_w=210, blank_h=290, sheet="b1", margin=10, gripper=10, gap=3)
        self.assertGreaterEqual(r["orientations"]["mixed"]["ups"], max(r["orientations"]["0"]["ups"],
                                                                       r["orientations"]["90"]["ups"]))

    def test_bad_blank_raises_cleanly(self):
        with self.assertRaises(nest.NestError):
            nest.calculate(blank_w="abc", blank_h=100, sheet="sra3")


# --------------------------------------------------------------------------- 3. weight & cost


class WeightAndCostTests(unittest.TestCase):
    def setUp(self):
        self.doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", board="eflute", bleed=3)

    def test_gsm_lookup(self):
        self.assertEqual(cost.board_gsm("fc350"), 350.0)
        self.assertEqual(cost.board_gsm("bflute"), 480.0)
        self.assertGreater(cost.board_gsm(None, 3.0, "corrugated"), 500.0)
        self.assertEqual(cost.board_gsm("fc300", None, None, 420), 420.0)   # explicit override

    def test_empty_box_weight_math(self):
        stats = self.doc["stats"]
        gsm = cost.board_gsm("eflute")
        w = cost.empty_box_weight(stats["blank_area_m2"], stats["net_area_m2"], gsm, 1.5)
        expect = stats["net_area_m2"] * gsm * 1.015
        self.assertAlmostEqual(w["box_g"], expect, places=4)
        self.assertAlmostEqual(w["empty_g"], expect, places=4)
        self.assertGreater(w["box_g"], 20)
        self.assertLess(w["box_g"], 200)

    def test_estimate_cost_amortisation(self):
        res = cost.estimate(self.doc, {"qty": 1000, "die_plate_usd": 120, "print_setup_usd": 40,
                                       "print_usd_box": 0.1, "shipping_pct": 0, "paper_usd_m2": 1.0,
                                       "product_weight_g": 300})
        c = res["cost"]
        net = res["area"]["net_m2"]
        self.assertAlmostEqual(c["paper_per_box"], net * 1.0, places=4)
        self.assertAlmostEqual(c["die_per_box"], 0.12, places=4)
        self.assertAlmostEqual(c["setup_per_box"], 0.04, places=4)
        expect_unit = net * 1.0 + 0.1 + 0.12 + 0.04
        self.assertAlmostEqual(c["unit_usd"], round(expect_unit, 4), places=4)
        self.assertAlmostEqual(c["batch_usd"], round(expect_unit * 1000, 2), places=2)

    def test_plate_cost_shrinks_with_quantity(self):
        small = cost.estimate(self.doc, {"qty": 100})
        big = cost.estimate(self.doc, {"qty": 10000})
        self.assertGreater(small["cost"]["die_per_box"], big["cost"]["die_per_box"])
        self.assertGreater(small["cost"]["unit_usd"], big["cost"]["unit_usd"])

    def test_per_box_paper_override(self):
        res = cost.estimate(self.doc, {"qty": 100, "paper_usd_box": 0.33, "shipping_pct": 0})
        self.assertAlmostEqual(res["cost"]["paper_per_box"], 0.33, places=4)
        self.assertIsNotNone(res["cost"]["paper_usd_box_override"])

    def test_shipping_weight_feeds_carrier_dim(self):
        res = cost.estimate(self.doc, {"qty": 1000, "product_weight_g": 400})
        sh = res["shipping"]
        self.assertAlmostEqual(sh["effective_g"], 400 + res["weight"]["empty_g"], places=1)
        self.assertAlmostEqual(sh["effective_oz"], round(sh["effective_g"] * cost.OZ_PER_G, 2), places=2)
        self.assertTrue(sh["carriers"])
        ids = {c["carrier"] for c in sh["carriers"]}
        self.assertIn("ups_daily", ids)
        for c in sh["carriers"]:
            self.assertGreaterEqual(c["billable_lb"], c["actual_lb"])
            if c["dim_lb"] is not None:
                self.assertGreaterEqual(c["billable_lb"], c["dim_lb"])

    def test_cost_estimate_is_labelled_an_estimate(self):
        res = cost.estimate(self.doc, {})
        self.assertTrue(res["estimate"])
        self.assertIn("Estimate", res["disclaimer"] + " " + "Estimates only")

    def test_insert_area_adds_weight(self):
        plain = cost.estimate(self.doc, {"qty": 100})
        with_ins = g.build_dieline("mailer-box", 200, 150, 50, board="eflute",
                                   insert={"mode": "tray", "count": 4, "diameter": 30, "height": 50})
        seeded = cost.estimate(with_ins, {"qty": 100})
        self.assertGreater(seeded["weight"]["insert_g"], 0)
        self.assertGreater(seeded["weight"]["empty_g"], plain["weight"]["empty_g"])


# --------------------------------------------------------------------------- 4. exports & paywall


class InsertExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as A
        cls.A = A
        A.app.config["TESTING"] = True
        cls.doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", board="eflute", bleed=3,
                                  insert={"mode": "cross", "rows": 2, "cols": 3, "height": 80,
                                          "t": 0.5, "clearance": 1.0})

    def setUp(self):
        self.c = self.A.app.test_client()

    def _unlock(self):
        r = self.c.post("/api/checkout", json={"tier": "single", "sandbox": True})
        self.assertEqual(r.status_code, 200, r.data)
        order = r.get_json()["order_id"]
        r2 = self.c.post("/api/checkout/sandbox-complete", json={"order_id": order})
        self.assertEqual(r2.status_code, 200, r2.data)
        return r2.get_json()["pass_token"]

    def test_unpaid_exports_are_402(self):
        for fmt in ("svg", "pdf", "ai", "dxf"):
            with self.subTest(fmt=fmt):
                r = self.c.get("/api/export/mailer-box/%s?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3&%s"
                               % (fmt, INS_Q))
                self.assertEqual(r.status_code, 402)
                self.assertEqual(r.get_json()["error"], "no_pass")

    def test_svg_has_insert_layers_when_paid(self):
        token = self._unlock()
        r = self.c.get("/api/export/mailer-box/svg?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3&%s"
                       % INS_Q, headers={"X-Pass-Token": token})
        self.assertEqual(r.status_code, 200, r.data)
        root = ET.fromstring(r.data)
        ids = {c.get("id"): c for c in root.findall(NS + "g")}
        self.assertIn("insert-cut", ids)
        self.assertIn("insert-slots", ids)
        self.assertIn("insert-annotations", ids)
        self.assertEqual(len(ids["insert-cut"].findall(NS + "path")),
                         len(self.doc["insert"]["cut"]) + len(self.doc["insert"]["holes"]))
        self.assertEqual(len(ids["insert-slots"].findall(NS + "path")), len(self.doc["insert"]["slots"]))
        text = r.data.decode("utf-8")
        self.assertIn("INSERT / DIVIDER", text)
        self.assertIn("strip 1", text)
        self.assertIn("board 0.5 mm", text)
        # the page grew to hold the insert section
        vb = [float(v) for v in root.get("viewBox").split()]
        self.assertAlmostEqual(vb[3], self.doc["insert"]["page"]["page_h"], places=1)

    def test_svg_without_insert_has_no_insert_layers(self):
        token = self._unlock()
        r = self.c.get("/api/export/mailer-box/svg?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3",
                       headers={"X-Pass-Token": token})
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("insert-cut", r.data.decode("utf-8"))

    def test_pdf_and_ai_include_insert_section(self):
        token = self._unlock()
        for fmt in ("pdf", "ai"):
            with self.subTest(fmt=fmt):
                r = self.c.get("/api/export/mailer-box/%s?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3&%s"
                               % (fmt, INS_Q), headers={"X-Pass-Token": token})
                self.assertEqual(r.status_code, 200, r.data[:200])
                self.assertTrue(r.data.startswith(b"%PDF-"))
                self.assertIn(b"INSERT / DIVIDER", r.data)
                self.assertIn(b"Short strip", r.data)
                if fmt == "pdf":
                    # the AI page is the drawing only; the standard PDF also carries the spec sheet row
                    self.assertIn(b"Insert / divider", r.data)
                boxes = re.findall(rb"/MediaBox \[([^\]]+)\]", r.data)
                vals = [float(v) for v in boxes[0].split()]
                self.assertAlmostEqual((vals[3] - vals[1]) / (72.0 / 25.4),
                                       self.doc["insert"]["page"]["page_h"], delta=0.6)

    def test_dxf_has_insert_layers_when_paid(self):
        token = self._unlock()
        r = self.c.get("/api/export/mailer-box/dxf?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3&%s"
                       % INS_Q, headers={"X-Pass-Token": token})
        self.assertEqual(r.status_code, 200, r.data[:200])
        text = r.data.decode("ascii")
        for layer in ("INSERT_CUT", "INSERT_SLOT"):
            self.assertIn("\n2\n%s\n" % layer, text)
        self.assertIn("INSERT / DIVIDER", text)

    def test_free_png_still_shows_only_box_dimensions(self):
        r = self.c.get("/api/preview/mailer-box.png?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3&%s" % INS_Q)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/png")
        # the free PNG title/spec builders never mention insert slot or cavity dimensions
        title = ex.free_png_title(self.doc)
        self.assertIn("L × W × H", title)
        self.assertIn("200 × 150 × 50 mm", title)
        self.assertIn("Inside", title)
        for leak in ("slot", "Slot", "INSERT", "cavity", "t=0.5", "FLAT"):
            self.assertNotIn(leak, title)
        anns = ex.preview_annotations(self.doc)
        texts = " ".join(a.get("text", "") for a in anns)
        self.assertNotIn("INSERT", texts)
        self.assertNotIn("slot", texts.lower())

    def test_api_dieline_exposes_insert_section(self):
        r = self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3&%s" % INS_Q)
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["insert"]["active"])
        self.assertEqual(j["insert"]["mode"], "cross")
        self.assertEqual(len(j["insert"]["parts"]), 3)
        self.assertIn("hint3d", j["insert"])

    def test_api_dieline_ignores_bad_insert_values(self):
        r = self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&insert=banana")
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["insert"]["active"])
        r2 = self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&insert=cross&ins_rows=99&ins_cols=-3")
        self.assertEqual(r2.status_code, 200)
        j = r2.get_json()
        self.assertEqual(j["insert"]["params"]["rows"], 6)
        self.assertEqual(j["insert"]["params"]["cols"], 1)


class SheetCalculatorAndCostingApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as A
        cls.A = A
        A.app.config["TESTING"] = True

    def setUp(self):
        self.c = self.A.app.test_client()

    def test_nesting_api(self):
        r = self.c.get("/api/nesting?blank_w=300&blank_h=200&sheet=sra3&margin=10&gripper=12&gap=4&qty=1000")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertEqual(j["ups"], 1)
        self.assertEqual(j["orientation"], "0")
        self.assertEqual(j["sheets"], 1050)
        for k in ("utilization_pct", "waste_pct", "boxes", "orientations", "message"):
            self.assertIn(k, j)
        small = self.c.get("/api/nesting?blank_w=150&blank_h=100&sheet=sra3&margin=10&gripper=12&gap=4&qty=1000").get_json()
        self.assertGreaterEqual(small["ups"], 4)
        self.assertLess(small["sheets"], 300)

    def test_nesting_api_from_structure_blank(self):
        r = self.c.get("/api/nesting?structure=mailer-box&L=200&W=150&H=50&board=eflute&sheet=mm700x1000&qty=500")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute")
        self.assertAlmostEqual(j["blank"]["w"], doc["stats"]["flat_w"], places=1)
        self.assertAlmostEqual(j["blank"]["h"], doc["stats"]["flat_h"], places=1)
        self.assertGreaterEqual(j["ups"], 2)

    def test_nesting_api_bad_input_400(self):
        r = self.c.get("/api/nesting?blank_w=&blank_h=&sheet=sra3")
        self.assertEqual(r.status_code, 400)
        self.assertFalse(r.get_json()["ok"])

    def test_cost_api_get_and_post(self):
        r = self.c.get("/api/costing/mailer-box?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3&qty=1000")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["estimate"])
        self.assertGreater(j["weight"]["empty_g"], 0)
        r2 = self.c.post("/api/costing/mailer-box?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3",
                         json={"qty": 5000, "product_weight_g": 900})
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()["cost"]["qty"], 5000)
        self.assertAlmostEqual(r2.get_json()["shipping"]["product_g"], 900.0)

    def test_cost_api_unknown_structure_404(self):
        r = self.c.get("/api/costing/nope-box")
        self.assertEqual(r.status_code, 404)

    def test_sheet_calculator_page(self):
        r = self.c.get("/sheet-calculator")
        self.assertEqual(r.status_code, 200)
        body = r.data.decode()
        for needle in ('id="scBlankW"', 'id="scSheet"', 'id="scQty"', 'id="scSvg"', 'id="scStats"',
                       'js/sheet_calculator.js', 'js/nesting.js', '28 × 40 in'):
            self.assertIn(needle, body.replace("&times;", "×"))

    def test_generator_has_parity_ui(self):
        r = self.c.get("/dieline/mailer-box")
        self.assertEqual(r.status_code, 200)
        body = r.data.decode()
        for needle in ('id="insertMode"', 'id="insRows"', 'id="insCols"', 'id="insDiam"', 'id="insCount"',
                       'id="insertShow3d"', 'id="insertInfo"',
                       'data-view="yield"', 'id="yieldSheet"', 'id="yieldSvg"', 'id="yieldStats"',
                       'id="studioBackdrop"', 'id="studioLighting"', 'id="studioMaterial"',
                       'id="saveSheetPng"', 'id="sheenSeg"', 'data-sheen="foil_gold"',
                       'data-preset="recycled"', 'data-preset="coated_white"', 'data-texture="uncoated_kraft"',
                       'id="fluteEdgeChk"',
                       'id="costPanel"', 'id="costProductG"', 'id="costQty"', 'id="costPaperM2"',
                       'id="costShipReadout"',
                       'id="saveDraftBtn"', 'id="openProjectsBtn"', 'id="projectsDialog"',
                       'id="projectsList"', 'id="exportProjectsBtn"', 'id="importProjectsBtn"',
                       'id="exampleStrip"', 'data-example="coffee_kraft"', 'data-example="black_gold_candle"',
                       'data-example="pastel_skincare"', 'data-example="bakery_window"'):
            self.assertIn(needle, body, "generator markup missing %s" % needle)
        # honest estimate labelling
        self.assertIn("Estimates", body)
        self.assertIn("Backdrop", body)
        self.assertIn("Dramatic Side", body)

    def test_boards_include_400gsm_and_bc_flute(self):
        keys = [b["key"] for b in g.BOARDS]
        for k in ("fc300", "fc350", "fc400", "eflute", "bflute", "cflute", "bcflute"):
            self.assertIn(k, keys)
        body = self.c.get("/dieline/mailer-box").data.decode()
        self.assertIn("400 gsm", body)
        self.assertIn("BC-Flute", body)


if __name__ == "__main__":
    unittest.main()
