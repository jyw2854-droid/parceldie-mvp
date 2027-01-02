"""DIM savings wedge (2026-12-25 home pivot): hero, honest math, deep link, funnel telemetry.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_dim_wedge -v
"""
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-wedge-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import dimweight as dw  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

CHROME_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/131.0.0.0 Safari/537.36")
BOT_UA = "Googlebot/2.1 (+http://www.google.com/bot.html)"
HEADLINE = "Your box might be 1 inch too big. That's a charge on every shipment."
DEFAULT_CTA = "/dieline/mailer-box?l=7.5&w=5.5&h=3&unit=in&mode=inner&board=eflute&bleed=3"
UNLOCK_LABEL = "Unlock optimal box size & 1:1 dieline — $5 one-time"


def _unlocked_client():
    """Test client with an active paid pass (2026-12-29 lock): the DIM API returns the full view."""
    order = A.STORE.create_order("day30", "demo")
    _, _, tok = A.STORE.complete_order(order["id"], provider_ref="test-unlock", paid=False)
    c = APP.test_client()
    c.set_cookie("pd_pass", tok)
    return c


def payload(**over):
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


class DimSavingsMathTests(unittest.TestCase):
    def test_default_example_matches_hand_math(self):
        r = dw.calculate_savings(dw.WEDGE_DEFAULT_PAYLOAD)
        self.assertTrue(r["ok"])
        self.assertTrue(r["estimated"])
        self.assertEqual(r["system"], "imperial")
        self.assertEqual(r["divisor"], 139.0)
        self.assertEqual(r["divisor_unit"], "in³/lb")
        # Current box 10 × 8 × 5 in = 400 in³; 400 ÷ 139 = 2.88 → 3 lb DIM; actual 0.8 → 1 lb → billable 3 lb.
        cur = r["current"]
        self.assertEqual(cur["volume"], 400)
        self.assertEqual(cur["dim_raw"], 2.88)
        self.assertEqual(cur["dim_weight"], 3.0)
        self.assertEqual(cur["billable_weight"], 3.0)
        # Optimal inside = 7 × 5 × 2.5 + 2 × 0.25 in = 7.5 × 5.5 × 3 in.
        # 2026-12-26 (wedge §3.2): FEFCO 0427 mailer outside = inside L + 2 × (2t + 2.5t) = +13.5 mm,
        # W/H + 2t = +3 mm → 204.0 × 142.7 × 79.2 mm = 8.03 × 5.62 × 3.12 in → ceil 9 × 6 × 4 in = 216 in³.
        self.assertEqual(r["optimal"]["inside_text"], "7.5 × 5.5 × 3 in")
        self.assertEqual(r["optimal"]["inside_mm"], {"L": 190.5, "W": 139.7, "H": 76.2})
        self.assertEqual(r["optimal"]["outside_mm"], {"L": 204.0, "W": 142.7, "H": 79.2})
        self.assertEqual(r["display"]["optimal_outside"], "8.03 × 5.62 × 3.12 in")
        self.assertEqual(r["optimal"]["outer_used"], {"L": 9, "W": 6, "H": 4})
        self.assertEqual(r["optimal"]["volume"], 216)
        self.assertEqual(r["optimal"]["dim_raw"], 1.55)
        self.assertEqual(r["optimal"]["dim_weight"], 2.0)
        self.assertEqual(r["optimal"]["billable_weight"], 2.0)
        # The DIM outside MUST equal the mailer generator's own outer dims (single source of truth)
        from dieline import geometry as _g
        doc = _g.build_dieline("mailer-box", 190.5, 139.7, 76.2, units="mm", mode="inner", board="eflute")
        for k in ("L", "W", "H"):
            self.assertAlmostEqual(r["optimal"]["outside_mm"][k], doc["dims"]["outer"][k], delta=0.1, msg=k)
        # Estimated savings: 1 lb × $2.00/lb = $2.00/order → $1,000.00/month at 500 orders.
        s = r["savings"]
        self.assertEqual(s["verdict"], "savings")
        self.assertEqual(s["billable_weight_saved"], 1.0)
        self.assertEqual(s["billable_pct_saved"], 33.3)
        self.assertEqual(s["est_savings_per_order"], 2.0)
        self.assertEqual(s["est_savings_per_month"], 1000.0)
        self.assertEqual(r["display"]["saved_weight"], "1 lb")
        self.assertEqual(r["display"]["est_per_order"], "$2.00")
        self.assertEqual(r["display"]["est_per_month"], "$1,000.00")
        self.assertEqual(r["display"]["savings_line"], "Estimated savings: $2.00 per order using your rate")

    def test_cta_carries_exact_optimal_inside_dims(self):
        r = dw.calculate_savings(dw.WEDGE_DEFAULT_PAYLOAD)
        self.assertEqual(r["cta"]["href"], DEFAULT_CTA)
        # 2026-12-26: the paid CTA names the ACTUAL computed outside size and the price
        self.assertEqual(r["cta"]["label"], "Get the dieline for 8.03 × 5.62 × 3.12 in mailer — $5")
        self.assertEqual(r["cta"]["slug"], "mailer-box")
        self.assertEqual(r["cta"]["board"], "eflute")
        self.assertEqual(r["cta"]["outside_text"], "8.03 × 5.62 × 3.12 in")
        self.assertIn("$5 Launch Event price — a regional discount is applied automatically at checkout by billing country", r["cta"]["price_notice"])
        self.assertIn("Fold-checked spec", r["cta"]["fold_check"])
        self.assertIn("refund", r["cta"]["refund_line"].lower())
        self.assertIn("physical dummy", r["cta"]["dummy_line"].lower())

    def test_honesty_basis_and_rate_are_shown_and_flags_estimated(self):
        r = dw.calculate_savings(dw.WEDGE_DEFAULT_PAYLOAD)
        self.assertIn("Estimated", r["disclaimer"])
        self.assertIn("verify with your carrier rate card", r["disclaimer"])
        self.assertIn("139 in³/lb", r["basis"]["carrier_note"])
        self.assertIn("1,728 in³", r["basis"]["carrier_note"])
        self.assertIn("not a live carrier quote", r["basis"]["rate"])
        self.assertIn("using your rate", r["basis"]["rate"])
        self.assertIn("0.25", r["basis"]["clearance"])
        self.assertIn("6.35 mm", r["basis"]["clearance"])
        self.assertIn("139", r["basis"]["dim_rule"])
        self.assertEqual(r["basis"]["carrier_note"], dw.WEDGE_DIVISOR_PRESETS["us_domestic"]["note"])
        # 2026-12-26: the one-line "Based on:" basis (divisor, rounding, monthly volume, rate source)
        bl = r["basis"]["basis_line"]
        self.assertTrue(bl.startswith("Based on:"), bl)
        for needle in ("÷139 in³/lb", "rounded UP to the next whole inch", "500 shipments/month",
                       "$2.00 per billable lb (using your rate)"):
            self.assertIn(needle, bl)
        # the mailer outside build-up is named honestly (not a blanket +2t)
        self.assertIn("2t + 2.5t", r["basis"]["board"])
        self.assertIn("+13.5 mm", r["basis"]["board"])
        # formula strings expose the exact DIM math
        self.assertEqual(r["display"]["formula_current"], "(10 × 8 × 5 in) ÷ 139 = 2.88 → 3 lb DIM")
        self.assertEqual(r["display"]["formula_optimal"], "(9 × 6 × 4 in) ÷ 139 = 1.55 → 2 lb DIM")

    def test_rate_is_an_editable_assumption(self):
        r = dw.calculate_savings(payload(rate_per_unit=3.5, monthly_shipments=1000))
        self.assertEqual(r["savings"]["rate_per_unit"], 3.5)
        self.assertEqual(r["savings"]["est_savings_per_order"], 3.5)
        self.assertEqual(r["savings"]["est_savings_per_month"], 3500.0)
        self.assertIn("$3.50/lb", r["basis"]["rate"])
        self.assertEqual(r["display"]["est_per_order"], "$3.50")
        self.assertEqual(r["display"]["est_per_month"], "$3,500.00")

    def test_zero_or_negative_savings_never_faked(self):
        # 8 lb dense product: actual weight dominates both boxes → no savings, $0.
        heavy = dw.calculate_savings(payload(weight={"value": 8, "unit": "lb"}))
        self.assertEqual(heavy["savings"]["verdict"], "none")
        self.assertEqual(heavy["savings"]["billable_weight_saved"], 0.0)
        self.assertEqual(heavy["savings"]["est_savings_per_order"], 0.0)
        self.assertEqual(heavy["savings"]["est_savings_per_month"], 0.0)
        # A current box already at the optimal size → no savings.
        snug = dw.calculate_savings(payload(current_box={"L": 7.5, "W": 5.5, "H": 3}))
        self.assertIn(snug["savings"]["verdict"], ("none", "larger"))
        self.assertEqual(snug["savings"]["est_savings_per_order"], 0.0)

    def test_metric_uses_5000_divisor_and_kg(self):
        m = dw.calculate_savings({
            "unit": "mm",
            "product": {"L": 178, "W": 127, "H": 64},
            "weight": {"value": 363, "unit": "g"},
            "current_box": {"L": 254, "W": 203, "H": 127},
            "divisor_preset": "metric_intl",
            "clearance_in": 0.25,
            "box_style": "mailer-box",
            "monthly_shipments": 500,
            "rate_per_unit": 4.4,
        })
        self.assertEqual(m["system"], "metric")
        self.assertEqual(m["divisor"], 5000.0)
        self.assertEqual(m["divisor_unit"], "cm³/kg")
        self.assertEqual(m["weight_unit_label"], "kg")
        self.assertEqual(m["current"]["outer_used"], {"L": 26, "W": 21, "H": 13})
        self.assertEqual(m["current"]["volume"], 7098)
        self.assertEqual(m["current"]["dim_weight"], 1.5)
        # 2026-12-26: mailer double wall → outside 204.5 × 143 × 80 mm → 20.45/14.3/8 cm ceil to 21 × 15 × 8
        self.assertEqual(m["optimal"]["outside_mm"], {"L": 204.5, "W": 143.0, "H": 80.0})
        self.assertEqual(m["optimal"]["outer_used"], {"L": 21, "W": 15, "H": 8})
        self.assertEqual(m["optimal"]["volume"], 2520)
        self.assertEqual(m["optimal"]["dim_raw"], 0.5)
        self.assertEqual(m["optimal"]["dim_weight"], 1.0)
        self.assertEqual(m["optimal"]["billable_weight"], 1.0)
        self.assertIn("÷ 5,000", m["current"]["formula"])
        self.assertIn("cm³", m["display"]["current_volume"])
        self.assertTrue(m["cta"]["href"].startswith("/dieline/mailer-box?l=191&w=140&h=77&unit=mm"))
        self.assertEqual(m["savings"]["verdict"], "savings")
        self.assertEqual(m["savings"]["billable_weight_saved"], 0.5)
        self.assertEqual(m["savings"]["est_savings_per_month"], 1100.0)
        # mm vs in invariance (T18): the same physical box entered in inches gives the same billable weight
        inch = dw.calculate_savings({
            "unit": "in", "product": {"L": 178 / 25.4, "W": 127 / 25.4, "H": 64 / 25.4},
            "weight": {"value": 363, "unit": "g"}, "current_box": {"L": 254 / 25.4, "W": 203 / 25.4, "H": 127 / 25.4},
            "divisor_preset": "metric_intl", "clearance_in": 0.25, "box_style": "mailer-box",
            "monthly_shipments": 500, "rate_per_unit": 4.4})
        self.assertEqual(inch["optimal"]["dim_weight"], m["optimal"]["dim_weight"])
        self.assertEqual(inch["savings"]["billable_weight_saved"], m["savings"]["billable_weight_saved"])
        self.assertEqual(inch["savings"]["est_savings_per_month"], m["savings"]["est_savings_per_month"])

    def test_custom_divisor_and_box_style(self):
        r = dw.calculate_savings(payload(divisor_preset="custom", custom_divisor=100))
        self.assertEqual(r["divisor"], 100.0)
        self.assertEqual(r["current"]["dim_weight"], 4.0)        # 400 ÷ 100
        self.assertIn("÷ 100", r["current"]["formula"])
        self.assertEqual(r["basis"]["carrier_note"], dw.WEDGE_DIVISOR_PRESETS["custom"]["note"])
        r2 = dw.calculate_savings(payload(box_style="rsc-shipping-box", clearance_in=0.5))
        self.assertEqual(r2["box_style"], "rsc-shipping-box")
        self.assertEqual(r2["board"], "bflute")
        self.assertEqual(r2["board_t"], 3.0)
        # 7 + 2×0.5 = 8, 5 + 1 = 6, 2.5 + 1 = 3.5 → snapped 8 × 6 × 3.5 in inside
        self.assertEqual(r2["optimal"]["inside_text"], "8 × 6 × 3.5 in")
        self.assertTrue(r2["cta"]["href"].startswith("/dieline/rsc-shipping-box?l=8&w=6&h=3.5&unit=in"))
        self.assertIn("board=bflute", r2["cta"]["href"])

    def test_validation_errors(self):
        bad_cases = [
            ({}, "bad_dimensions"),
            (payload(product={"L": -1, "W": 5, "H": 2}), "bad_dimensions"),
            (payload(weight={"value": 0, "unit": "lb"}), "bad_weight"),
            (payload(current_box={"L": 0, "W": 8, "H": 5}), "bad_current_box"),
            (payload(clearance_in=5), "bad_clearance"),
            (payload(divisor_preset="custom", custom_divisor=0), "bad_divisor"),
            (payload(rate_per_unit=-1), "bad_rate"),
        ]
        for p, code in bad_cases:
            with self.subTest(code=code, payload=p):
                with self.assertRaises(dw.DimError) as cm:
                    dw.calculate_savings(p)
                self.assertEqual(cm.exception.code, code)


class WedgeHeroPageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.html = cls.c.get("/").data.decode("utf-8")
        cls.hero = cls.html.split('<section class="hero hero-wedge">')[1].split("</section>")[0]

    def test_new_hero_headline_and_subheadline(self):
        # 2026-12-26 wedge spec §1.1: "might" headline, honest eyebrow/sub, primary + secondary CTA
        self.assertIn("<h1>%s</h1>" % HEADLINE, self.html)
        self.assertIn("Your box might be 1 inch too big.", self.html)
        self.assertIn("For Amazon &amp; Shopify sellers paying dimensional weight", self.hero)
        # 2026-12-29 "diagnosis free, cure paid" + chairman savings-first hero: the lede leads with
        # the dollar saving per order and per month; the exact size is the paid part
        self.assertIn("Enter your product size and the box you ship today. <strong>Free:</strong> your current billable weight, the weight a right-sized box cuts, and your <strong>dollar saving — $ per order and $ per month</strong> at your rate. <strong>The exact right-sized size and its production dieline are one $5 pass.</strong>", self.hero)
        self.assertIn("Calculate my savings — free", self.hero)
        self.assertIn("Browse dieline structures", self.hero)
        self.assertIn("14-day file-defect refund", self.hero)
        self.assertIn('id="dim-calculator"', self.hero)
        self.assertIn("hero-card wedge-card", self.hero)
        # the three proof points stay in the page, folded under the CTA
        self.assertIn("<summary>How it works</summary>", self.hero)
        self.assertIn("Free calculation, no account:", self.hero)
        self.assertIn("Honest result:", self.hero)
        self.assertIn("The exact size is the paid part:", self.hero)
        # the DIM formula line is folded (How DIM is calculated), not a paragraph on the first screen
        self.assertIn("<summary>How DIM is calculated</summary>", self.hero)
        self.assertIn('id="wRuleHint"', self.hero)
        # forbidden copy
        low = self.html.lower()
        for bad in ("guaranteed savings", "guarantee savings", "guaranteed to save", "save up to $"):
            self.assertNotIn(bad, low)

    def test_hero_has_no_cricut_or_diy_focus(self):
        self.assertNotIn("Cricut", self.hero)
        self.assertNotIn("Glowforge", self.hero)
        self.assertNotIn("DIY", self.hero)
        # the compatibility strip is still below the hero (existing SEO kept intact)
        below = self.html.split('class="maker-strip-section"')[1]
        self.assertIn("Cricut Design Space", below)
        self.assertIn("1:1 true-scale SVG &amp; DXF", below)
        self.assertIn("Production template — always cut a physical dummy", below)

    def test_no_result_before_input_placeholder_and_example_inputs(self):
        # 2026-12-26 wedge spec §1.2 / §5.2: NOTHING is calculated before the visitor submits.
        for needle in ('id="wedgeForm"', 'id="wedgeResults"', 'id="wProdL"', 'id="wCurL"', 'id="wClearance"',
                       'id="wStyle"', 'id="wRate"', 'id="wDivisor"', 'id="wMonthly"', 'id="wNoCurrent"'):
            self.assertIn(needle, self.hero)
        # example inputs are prefilled and labelled as an example
        self.assertIn('value="7" aria-label="Product length"', self.hero)
        self.assertIn('value="10" aria-label="Current box length"', self.hero)
        self.assertIn('value="8" aria-label="Current box width"', self.hero)
        self.assertIn('value="5" aria-label="Current box height"', self.hero)
        self.assertIn('value="0.8" aria-label="Actual product weight"', self.hero)
        # 2026-12-29 chairman: the example rate + monthly volume are pre-filled (labelled example
        # inputs) so the $ saving is the top number; the terms stay editable
        self.assertIn('value="500" placeholder="e.g. 500" aria-label="Monthly shipments"', self.hero)
        self.assertIn('value="2" placeholder="blank = weight only" aria-label="Your rate per billable unit (optional)"', self.hero)
        self.assertIn("Example with made-up inputs", self.hero)
        # placeholder, no result, no dollar figure, no CTA before input
        self.assertIn("Your estimate appears here — based only on the numbers you enter.", self.hero)
        self.assertNotIn("wedgeVerdict", self.hero)
        self.assertNotIn("Estimated savings", self.hero)
        self.assertNotIn("$1,000", self.hero)
        self.assertNotIn("$2.00/order", self.hero)
        self.assertNotIn('id="wedgeCta"', self.hero)
        self.assertNotIn("wedge-cmp", self.hero)

    def test_calculator_exposes_assumptions_and_estimates(self):
        # divisor presets, clearance choices (0.25–0.5 in), box styles
        self.assertIn("US Domestic · 139 in³/lb", self.hero)
        self.assertIn("Metric / Intl · 5,000 cm³/kg", self.hero)
        self.assertIn("Custom divisor", self.hero)
        for c in ('value="0.25"', 'value="0.375"', 'value="0.5"'):
            self.assertIn(c, self.hero)
        self.assertIn("0.25 in · 6.4 mm", self.hero)
        self.assertIn("0.5 in · 12.7 mm", self.hero)
        for style in ("mailer-box", "rsc-shipping-box", "tuck-end-carton"):
            self.assertIn('value="%s"' % style, self.hero)
        # the honest estimator copy (result/basis lines) lives in the wedge.js renderer and API
        js = self.c.get("/static/js/wedge.js").data.decode()
        for needle in ("Based on:", "using your rate", "wedgeBasisLine", "wedgeOptimalLine",
                       "wedgeCarriers", "no_current_box", "rate_per_unit", "savings_line", "verdict_text"):
            self.assertIn(needle, js)
        # no rate → billable-weight difference only (never an invented dollar figure)
        no_rate = dw.calculate_savings(payload(rate_per_unit=None))
        self.assertEqual(no_rate["display"]["savings_line"], "Billable weight: 3 lb → 2 lb per shipment")
        self.assertIsNone(no_rate["savings"]["est_savings_per_order"])
        self.assertIsNone(no_rate["display"]["est_per_order"])
        self.assertTrue(no_rate["basis"]["basis_line"].endswith("no rate entered — billable-weight difference only, no dollar figure."))
        # zero savings → right-sized wording
        snug = dw.calculate_savings(payload(current_box={"L": 8.03, "W": 5.62, "H": 3.12}))
        self.assertIn("already right-sized", snug["display"]["savings_line"].lower())
        api = dw.calculate_savings(payload())
        self.assertIn("How this is estimated:", "How this is estimated:" + " " + api["display"]["formula_current"])
        self.assertEqual(api["display"]["formula_current"], "(10 × 8 × 5 in) ÷ 139 = 2.88 → 3 lb DIM")
        self.assertEqual(api["display"]["formula_optimal"], "(9 × 6 × 4 in) ÷ 139 = 1.55 → 2 lb DIM")
        self.assertIn("not a live carrier quote", api["basis"]["rate"])
        self.assertIn("Estimated — verify with your carrier rate card", api["display"]["disclaimer"])
        self.assertIn("0.25 in (6.35 mm) clearance per side", api["basis"]["clearance"])
        # never advertise a guaranteed dollar saving
        low = self.html.lower()
        for bad in ("guaranteed savings", "guarantee savings", "guaranteed to save", "save $100 guaranteed"):
            self.assertNotIn(bad, low)
        self.assertNotIn("guaranteed", self.hero.lower())

    def test_below_the_fold_sections_and_footer_intact(self):
        for needle in ("Enter product → see the billable weight you can cut, free → unlock the exact size + dieline for $5",
                       "See the billable-weight difference — free", "Unlock the exact size + dieline — $5",
                       "The 8 boxes packaging actually orders", "footer-featured",
                       "No auto-renewal. No advertising or own analytics cookies.", "$5 once"):
            self.assertIn(needle, self.html)
        # all 7 Featured-on badges remain (Startups Lab removed after its CDN went down;
        # Product Hunt + LaunchNest added 2027-01-02)
        for src in ("https://saaslineup.com/badge/parceldie.svg",
                    "https://huzzler.so/assets/images/embeddable-badges/featured.png",
                    "https://www.startupinspire.com/images/badge_2.svg",
                    "https://api.producthunt.com/widgets/embed-image/v1/featured.svg?post_id=1380135&theme=dark",
                    "https://indiehustles.com/badge/featured-dark.svg",
                    "https://fazier.com/api/v1//public/badges/launch_badges.svg?badge_type=launched&theme=light",
                    "https://launchnest.io/badge/parceldie.svg?variant=listed"):
            self.assertIn('src="%s"' % src, self.html)
        # scripts: wedge.js (not the old hero calculator.js)
        self.assertIn("/static/js/wedge.js", self.html)
        self.assertNotIn("/static/js/calculator.js", self.html)

    def test_home_faq_answers_dim_savings_honesty(self):
        self.assertIn("How is the DIM savings estimate calculated — and is it guaranteed?", self.html)
        self.assertIn("not a guarantee and not a carrier quote", self.html)
        self.assertIn("What does the optimal box assume?", self.html)
        ld = self.html.split('<script type="application/ld+json">')[1].split("</script>")[0]
        names = [q["name"] for q in json.loads(ld)["mainEntity"]]
        self.assertIn("How is the DIM savings estimate calculated — and is it guaranteed?", names)
        self.assertIn("What does the optimal box assume?", names)

    def test_other_routes_still_work(self):
        for path in ("/ko", "/pricing", "/dielines", "/dieline/mailer-box", "/dim-weight-calculator",
                     "/sheet-calculator", "/terms", "/privacy", "/refund", "/redownload"):
            r = self.c.get(path)
            self.assertEqual(r.status_code, 200, path)
        ko = self.c.get("/ko").data.decode()
        self.assertIn("$4 (VAT 포함)", ko)

    def test_wedge_js_wiring(self):
        js = self.c.get("/static/js/wedge.js").data.decode()
        self.assertIn("/api/dim/savings", js)
        self.assertIn("parceldie.unit", js)          # mm <-> in synced with the generator preference
        self.assertIn("dim_calc_completed", js)
        self.assertIn("dim_open_optimal_dieline", js)
        # the completion event is guarded by a real user calculation — and there is NO automatic
        # calculation on page load (the placeholder stays until the visitor submits / edits)
        self.assertIn("if (userTriggered)", js)
        self.assertNotIn("run(false)", js)
        self.assertNotIn("run(true);\n})();", js.replace(" }, 250);", ""))
        self.assertIn("setTimeout(function () { run(true); }, 250)", js)
        self.assertIn("closest('#wedgeCta')", js)
        self.assertIn("no_current_box", js)
        self.assertIn("rate_per_unit", js)
        # the template shows a placeholder and includes NO pre-rendered result partial
        self.assertIn("wedge-placeholder", self.hero)
        self.assertNotIn("_dim_wedge_result", self.html)


class WedgeDeepLinkTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def _inputs(self, html):
        return {k: v for k, v in re.findall(r'id="input([LWH])"[^>]*value="([^"]*)"', html)}

    def test_default_cta_deep_link_prefills_generator(self):
        r = self.c.get(DEFAULT_CTA)
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        self.assertEqual(self._inputs(html), {"L": "7.5", "W": "5.5", "H": "3"})
        self.assertIn('seg-btn is-active" data-unit="in"', html)
        self.assertIn('"L": "190.5"', html)   # internal mm
        self.assertIn('"H": "76.2"', html)
        self.assertIn('"board": "eflute"', html)
        self.assertIn('"mode": "inner"', html)
        self.assertIn('id="dielineSvg"', html)

    def test_metric_deep_link_prefills_mm(self):
        r = self.c.get("/dieline/mailer-box?l=191&w=140&h=77&unit=mm&mode=inner&board=eflute&bleed=3")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        self.assertEqual(self._inputs(html), {"L": "191", "W": "140", "H": "77"})
        self.assertIn('seg-btn is-active" data-unit="mm"', html)

    def test_every_style_cta_href_opens_the_generator_with_the_api_dims(self):
        # 2026-12-29: the deep link with dims is a PAID view (active pass); the free response is locked.
        unlocked = _unlocked_client()
        for style, slug, board in (("mailer-box", "mailer-box", "eflute"),
                                   ("rsc-shipping-box", "rsc-shipping-box", "bflute"),
                                   ("tuck-end-carton", "tuck-end-carton", "fc350")):
            with self.subTest(style=style):
                res = unlocked.post("/api/dim/savings", json=payload(box_style=style)).get_json()
                self.assertFalse(res["dims_locked"])
                href = res["cta"]["href"]
                self.assertTrue(href.startswith("/dieline/%s?" % slug), href)
                self.assertIn("board=%s" % board, href)
                r = self.c.get(href)
                self.assertEqual(r.status_code, 200, href)
                html = r.data.decode()
                want = {k: ("%g" % res["cta"]["inside"][k]) for k in ("L", "W", "H")}
                self.assertEqual(self._inputs(html), want)
                self.assertIn('"board": "%s"' % board, html)
                # the same request WITHOUT a pass never carries the dimensions
                fres = self.c.post("/api/dim/savings", json=payload(box_style=style)).get_json()
                self.assertTrue(fres["dims_locked"])
                self.assertEqual(fres["cta"]["href"], "/pricing")
                self.assertEqual(fres["cta"]["label"], UNLOCK_LABEL)
                self.assertNotIn("inside", fres["cta"])
                self.assertNotIn("outside", fres["cta"])
                self.assertNotIn("outside_text", fres["cta"])

    def test_bad_lowercase_values_fall_back_safely(self):
        r = self.c.get("/dieline/mailer-box?l=abc&w=-3&h=0&unit=in")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        # falls back to the structure defaults (mm) instead of crashing
        self.assertIn('id="dielineSvg"', html)

    def test_uppercase_legacy_link_still_works(self):
        r = self.c.get("/dieline/mailer-box?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(self._inputs(r.data.decode()), {"L": "200", "W": "150", "H": "50"})


class WedgeTelemetryTests(unittest.TestCase):
    TOKEN = "test-wedge-admin-token"
    EVENTS = ("dim_calc_completed", "dim_open_optimal_dieline")

    def setUp(self):
        self.c = APP.test_client()
        self._old = os.environ.get("PARCELDIE_ADMIN_TOKEN")
        os.environ["PARCELDIE_ADMIN_TOKEN"] = self.TOKEN

    def tearDown(self):
        if self._old is None:
            os.environ.pop("PARCELDIE_ADMIN_TOKEN", None)
        else:
            os.environ["PARCELDIE_ADMIN_TOKEN"] = self._old

    def _snap(self):
        r = self.c.get("/api/admin/metrics?days=14", headers={"X-Admin-Token": self.TOKEN})
        self.assertEqual(r.status_code, 200)
        return r.get_json()

    def test_admin_metrics_exposes_new_keys_and_dim_funnel(self):
        j = self._snap()
        for ev in self.EVENTS:
            self.assertIn(ev, j["totals"])
            self.assertIn(ev, j["today_counts"])
            self.assertIn(ev, j["window_totals"])
            self.assertIn(ev, j["daily"][-1])
        f = j["dim_funnel"]
        for key in ("window_days", "dim_calc_completed", "dim_open_optimal_dieline", "paid_orders_in_window",
                    "calc_to_open_pct", "open_to_paid_pct", "calc_to_paid_pct", "stop_go_rule"):
            self.assertIn(key, f)
        self.assertIn("100", f["stop_go_rule"])
        self.assertIn("3+", f["stop_go_rule"])
        self.assertNotIn(self.TOKEN, json.dumps(j))

    def test_events_are_allowlisted_and_counted(self):
        before = self._snap()
        for ev in self.EVENTS:
            r = self.c.post("/api/metrics/event", json={"event": ev}, headers={"User-Agent": CHROME_UA})
            self.assertEqual(r.status_code, 200, ev)
            self.assertTrue(r.get_json()["counted"], ev)
        # bots are not counted
        r = self.c.post("/api/metrics/event", json={"event": "dim_calc_completed"}, headers={"User-Agent": BOT_UA})
        self.assertFalse(r.get_json()["counted"])
        # unlisted events stay rejected
        for bad in ("dim_buy_click", "buy_click", "dim_calc_initial"):
            self.assertEqual(self.c.post("/api/metrics/event", json={"event": bad},
                                         headers={"User-Agent": CHROME_UA}).status_code, 400, bad)
        after = self._snap()
        for ev in self.EVENTS:
            self.assertEqual(after["totals"][ev] - before["totals"][ev], 1, ev)
            self.assertEqual(after["today_counts"][ev] - before["today_counts"][ev], 1, ev)
            self.assertEqual(after["window_totals"][ev] - before["window_totals"][ev], 1, ev)
        self.assertEqual(after["dim_funnel"]["dim_calc_completed"] - before["dim_funnel"]["dim_calc_completed"], 1)

    def test_passive_home_load_never_counts_a_calc_completion(self):
        before = self._snap()
        for _ in range(3):
            r = self.c.get("/", headers={"User-Agent": CHROME_UA})
            self.assertEqual(r.status_code, 200)
        after = self._snap()
        self.assertEqual(after["totals"]["dim_calc_completed"], before["totals"]["dim_calc_completed"])
        self.assertEqual(after["totals"]["dim_open_optimal_dieline"], before["totals"]["dim_open_optimal_dieline"])
        # landing views still counted by the ordinary page load
        self.assertEqual(after["totals"]["landing_views"] - before["totals"]["landing_views"], 3)

    def test_calc_to_open_rate_in_funnel(self):
        before = self._snap()
        fc0 = before["dim_funnel"]
        for _ in range(2):
            self.c.post("/api/metrics/event", json={"event": "dim_calc_completed"}, headers={"User-Agent": CHROME_UA})
        self.c.post("/api/metrics/event", json={"event": "dim_open_optimal_dieline"}, headers={"User-Agent": CHROME_UA})
        after = self._snap()
        fc = after["dim_funnel"]
        self.assertEqual(fc["dim_calc_completed"] - fc0["dim_calc_completed"], 2)
        self.assertEqual(fc["dim_open_optimal_dieline"] - fc0["dim_open_optimal_dieline"], 1)
        # with a non-zero denominator the rate is a real percentage (0–100 or capped by window paid orders)
        if fc["dim_calc_completed"]:
            self.assertIsNotNone(fc["calc_to_open_pct"])
            self.assertIsNotNone(fc["calc_to_paid_pct"])

    def test_savings_api_contract(self):
        r = self.c.post("/api/dim/savings", json=payload())
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["ok"])
        self.assertTrue(j["estimated"])
        # 2026-12-29: free response is locked (no optimal dims, CTA to /pricing + unlock label)
        self.assertTrue(j["dims_locked"])
        self.assertEqual(j["cta"]["href"], "/pricing")
        self.assertEqual(j["cta"]["label"], UNLOCK_LABEL)
        self.assertEqual(j["savings"]["est_savings_per_order"], 2.0)
        self.assertEqual(j["display"]["est_per_month"], "$1,000.00")
        # paid pass → the full pre-filled deep link
        ju = _unlocked_client().post("/api/dim/savings", json=payload()).get_json()
        self.assertFalse(ju["dims_locked"])
        self.assertEqual(ju["cta"]["href"], DEFAULT_CTA)
        # invalid input → 400 with a message, never a 500
        bad = self.c.post("/api/dim/savings", json={"unit": "in", "product": {"L": "x"}})
        self.assertEqual(bad.status_code, 400)
        self.assertFalse(bad.get_json()["ok"])
        self.assertTrue(bad.get_json()["message"])

    def test_metric_payload_from_api_uses_5000(self):
        r = self.c.post("/api/dim/savings", json={
            "unit": "mm", "product": {"L": 178, "W": 127, "H": 64},
            "weight": {"value": 363, "unit": "g"}, "current_box": {"L": 254, "W": 203, "H": 127},
            "divisor_preset": "metric_intl", "clearance_in": 0.25, "box_style": "mailer-box",
            "monthly_shipments": 500, "rate_per_unit": 4.4,
        })
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertEqual(j["divisor"], 5000.0)
        self.assertIn("÷ 5,000", j["basis"]["dim_rule"] if "÷" in j["basis"]["dim_rule"] else j["current"]["formula"])
        self.assertIn("5,000 cm³/kg", j["basis"]["carrier_note"])


if __name__ == "__main__":
    unittest.main()
