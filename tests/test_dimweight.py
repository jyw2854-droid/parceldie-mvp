import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dieline import dimweight as dw  # noqa: E402

IN = 25.4


def box(l_in, w_in, h_in):
    return {"L": l_in * IN, "W": w_in * IN, "H": h_in * IN}


class DividerTableTests(unittest.TestCase):
    def test_2026_divisors_present(self):
        rows = {r["id"]: r for r in dw.divisors_table()}
        self.assertEqual(rows["ups_daily"]["imperial"], "139 in³/lb")
        self.assertEqual(rows["ups_daily"]["metric"], "5,000 cm³/kg")
        self.assertEqual(rows["ups_retail"]["imperial"], "166 in³/lb")
        self.assertEqual(rows["ups_retail"]["metric"], "6,000 cm³/kg")
        self.assertEqual(rows["fedex"]["imperial"], "139 in³/lb")
        self.assertEqual(rows["usps"]["imperial"], "139 in³/lb")
        self.assertEqual(rows["dhl"]["metric"], "5,000 cm³/kg")
        self.assertEqual(rows["amazon_fba"]["imperial"], "139 in³/lb")


class CarrierFormulaTests(unittest.TestCase):
    def test_ups_daily_imperial(self):
        r = dw.calc_box(box(12, 10, 8), 2 * 453.59237, "ups_daily", "imperial")
        self.assertEqual(r["dim_lb"], 7)          # 960 / 139 = 6.91 -> 7
        self.assertEqual(r["billable_lb"], 7)
        self.assertEqual(r["actual_lb"], 2)

    def test_ups_daily_metric_rounds_cm_and_half_kg(self):
        r = dw.calc_box({"L": 304.8, "W": 254.0, "H": 203.2}, 1000, "ups_daily", "metric")
        # ceil cm: 31 x 26 x 21 = 16,926 cm3 / 5000 = 3.385 kg -> 3.5 kg
        self.assertEqual(r["dim_kg"], 3.5)
        self.assertEqual(r["billable_kg"], 3.5)

    def test_ups_retail_divisor_166(self):
        r = dw.calc_box(box(12, 10, 8), 2 * 453.59237, "ups_retail", "imperial")
        self.assertEqual(r["dim_lb"], 6)          # 960 / 166 = 5.78 -> 6
        self.assertEqual(r["billable_lb"], 6)

    def test_fedex_divisor_139(self):
        r = dw.calc_box(box(12, 10, 8), 2 * 453.59237, "fedex", "imperial")
        self.assertEqual(r["dim_lb"], 7)

    def test_fedex_rounds_each_side_up(self):
        r = dw.calc_box(box(12.1, 10, 8), 2 * 453.59237, "fedex", "imperial")
        # 13 x 10 x 8 = 1040 in3 / 139 = 7.48 -> 8 lb
        self.assertEqual(r["dim_lb"], 8)

    def test_usps_under_one_cubic_foot_actual_only(self):
        r = dw.calc_box(box(12, 10, 8), 2 * 453.59237, "usps", "imperial")
        self.assertFalse(r["dim_applied"])
        self.assertIsNone(r["dim_lb"])
        self.assertEqual(r["billable_lb"], 2)
        # Priority Mail Cubic tier is still reported for eligible boxes
        self.assertIsNone(r["cubic_tier"])  # 960 in3 = 0.556 ft3 > 0.5

    def test_usps_cubic_tier(self):
        r = dw.calc_box(box(10, 8, 6), 1 * 453.59237, "usps", "imperial")
        self.assertFalse(r["dim_applied"])          # 480 in3 < 1728
        self.assertEqual(r["cubic_tier"], "0.3 ft³")  # 0.278 ft3 -> next tier

    def test_usps_over_one_cubic_foot_uses_139(self):
        r = dw.calc_box(box(20, 16, 12), 5 * 453.59237, "usps", "imperial")
        self.assertTrue(r["dim_applied"])
        self.assertEqual(r["dim_lb"], 28)            # 3840 / 139 = 27.63 -> 28
        self.assertEqual(r["billable_lb"], 28)

    def test_dhl_metric_no_dimension_rounding(self):
        r = dw.calc_box({"L": 304.0, "W": 254.0, "H": 204.0}, 1000, "dhl", "metric")
        # 30.4 * 25.4 * 20.4 = 15,751 cm3 / 5000 = 3.15 kg -> 3.5 kg (0.5 step)
        self.assertEqual(r["dim_kg"], 3.5)
        self.assertEqual(r["billable_kg"], 3.5)
        r_exact = dw.calc_box({"L": 300.0, "W": 250.0, "H": 200.0}, 1000, "dhl", "metric")
        self.assertEqual(r_exact["dim_kg"], 3.0)
        self.assertEqual(r_exact["billable_kg"], 3.0)

    def test_actual_weight_wins_when_heavier(self):
        r = dw.calc_box(box(12, 10, 8), 10 * 453.59237, "ups_daily", "imperial")
        self.assertEqual(r["dim_lb"], 7)
        self.assertEqual(r["billable_lb"], 10)

    def test_amazon_small_standard_unit_weight_only(self):
        r = dw.calc_box({"L": 10 * IN, "W": 8 * IN, "H": 0.5 * IN}, 12 * 28.349523125, "amazon_fba", "imperial")
        self.assertEqual(r["tier"], "Small standard")
        self.assertFalse(r["dim_applied"])
        self.assertIsNone(r["dim_lb"])
        self.assertEqual(r["billable_lb"], 1)

    def test_amazon_large_standard(self):
        r = dw.calc_box(box(14, 10, 6), 5 * 453.59237, "amazon_fba", "imperial")
        self.assertEqual(r["tier"], "Large standard")
        self.assertTrue(r["dim_applied"])
        self.assertEqual(r["dim_lb"], 7)             # 840 / 139 = 6.04 -> 7
        self.assertEqual(r["billable_lb"], 7)

    def test_amazon_bulky_minimum_2_in(self):
        r = dw.calc_box(box(20, 16, 1), 2 * 453.59237, "amazon_fba", "imperial")
        self.assertEqual(r["tier"], "Small oversize")
        # bulky tiers measure at least 2 in on the two shorter sides: 20 x 16 x 2 = 640 -> 5 lb
        self.assertEqual(r["dim_lb"], 5)
        self.assertEqual(r["billable_lb"], 5)

    def test_unknown_carrier(self):
        with self.assertRaises(dw.DimError):
            dw.calc_box(box(12, 10, 8), 100, "carrier-pigeon", "imperial")


class OptimizerTests(unittest.TestCase):
    def test_snug_vs_next_stock_box(self):
        payload = {
            "product": {"L": 11, "W": 9, "H": 7, "unit": "in"},
            "weight": {"value": 1, "unit": "lb"},
            "padding_mm": 0,
            "carrier": "ups_daily",
            "board_t": 1.5,
        }
        r = dw.calculate(payload)
        self.assertEqual(r["unit_label"], "lb")
        snug = r["snug"]
        self.assertEqual(snug["inner"], {"L": 282.0, "W": 231.0, "H": 180.0})
        # 2026-12-26: the mailer outside uses the FEFCO 0427 double-rolled side wall (L + 2 × (2t + 2.5t)
        # = +13.5 mm), W/H + 2t = +3 mm — the same formula as the mailer generator.
        self.assertEqual(snug["outer"], {"L": 295.5, "W": 234.0, "H": 183.0})
        from dieline import geometry as _g
        _doc = _g.build_dieline("mailer-box", snug["inner"]["L"], snug["inner"]["W"], snug["inner"]["H"], board="eflute")
        self.assertEqual(snug["outer"], _doc["dims"]["outer"])
        self.assertEqual(snug["dim_weight"], 7)
        self.assertEqual(snug["billable_weight"], 7)
        big = r["oversize"]
        self.assertEqual(big["label"], "14 × 10 × 8 in")
        self.assertEqual(big["inner"], {"L": 355.6, "W": 254.0, "H": 203.2})
        self.assertEqual(big["dim_weight"], 11)   # 15 x 11 x 9 = 1485 / 139 = 10.68 -> 11
        self.assertEqual(big["billable_weight"], 11)
        s = r["savings"]
        self.assertEqual(s["billable_weight_saved"], 4)
        self.assertAlmostEqual(s["billable_pct_saved"], 36.4, delta=0.1)
        self.assertGreater(s["volume_pct_saved"], 20)
        # deep links for the dieline generator
        self.assertIn("mailer-box", r["links"])
        self.assertIn("L=282&W=231&H=180", r["links"]["mailer-box"])
        self.assertTrue(r["disclaimer"])
        self.assertEqual(r["carrier"]["divisor"], 139)

    def test_padding_changes_recommendation(self):
        base = {"product": {"L": 100, "W": 80, "H": 50, "unit": "mm"}, "weight": {"value": 300, "unit": "g"}, "carrier": "ups_daily"}
        a = dw.calculate(dict(base, padding_mm=0))
        b = dw.calculate(dict(base, padding_mm=10))
        self.assertEqual(a["snug"]["inner"]["L"], 102.0)
        self.assertEqual(b["snug"]["inner"]["L"], 122.0)
        self.assertEqual(b["snug"]["inner"]["H"], 72.0)
        self.assertGreater(b["snug"]["volume_m3"], a["snug"]["volume_m3"])

    def test_weight_units_equivalent(self):
        base = {"product": {"L": 200, "W": 150, "H": 100, "unit": "mm"}, "padding_mm": 5, "carrier": "ups_daily"}
        a = dw.calculate(dict(base, weight={"value": 500, "unit": "g"}))
        b = dw.calculate(dict(base, weight={"value": 0.5, "unit": "kg"}))
        c = dw.calculate(dict(base, weight={"value": 17.637, "unit": "oz"}))
        d = dw.calculate(dict(base, weight={"value": 1.10231, "unit": "lb"}))
        for other in (b, c, d):
            self.assertAlmostEqual(a["product"]["weight_g"], other["product"]["weight_g"], delta=0.5)

    def test_amazon_tier_change_reported(self):
        # a box just over the large-standard limit vs the snug one that stays inside it
        payload = {"product": {"L": 17, "W": 13, "H": 7, "unit": "in"}, "weight": {"value": 3, "unit": "lb"},
                   "padding_mm": 0, "carrier": "amazon_fba", "board_t": 1.5}
        r = dw.calculate(payload)
        self.assertEqual(r["snug"]["tier"], "Large standard")
        self.assertTrue(r["oversize"]["tier"] in ("Small oversize", "Large standard"))

    def test_oversize_preset(self):
        payload = {"product": {"L": 100, "W": 80, "H": 50, "unit": "mm"}, "weight": {"value": 300, "unit": "g"},
                   "padding_mm": 2, "carrier": "fedex", "oversize": {"L": 300, "W": 200, "H": 150},
                   "oversize_label": "My 300×200×150 stock box"}
        r = dw.calculate(payload)
        self.assertEqual(r["oversize"]["label"], "My 300×200×150 stock box")
        self.assertEqual(r["oversize"]["inner"], {"L": 300.0, "W": 200.0, "H": 150.0})
        self.assertGreaterEqual(r["savings"]["billable_weight_saved"], 0)

    def test_validation(self):
        good = {"product": {"L": 100, "W": 80, "H": 50, "unit": "mm"}, "weight": {"value": 300, "unit": "g"}, "carrier": "ups_daily"}
        bad_cases = [
            dict(good, product={"L": 0, "W": 80, "H": 50, "unit": "mm"}),
            dict(good, product={"L": 100, "W": 80, "H": 50, "unit": "km"}),
            dict(good, weight={"value": -1, "unit": "g"}),
            dict(good, weight={"value": 1, "unit": "stone"}),
            dict(good, padding_mm=60),
            dict(good, carrier="nope"),
        ]
        for case in bad_cases:
            with self.assertRaises(dw.DimError):
                dw.calculate(case)


if __name__ == "__main__":
    unittest.main()
