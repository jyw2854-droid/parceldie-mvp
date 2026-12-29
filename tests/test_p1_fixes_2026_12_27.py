"""Regression tests for the ParcelDie P1 batch of 2026-12-27 (5 items).

1. Home FAQ no longer claims a default $2.00/lb rate assumption; without a rate no dollar figure.
2. DIM wedge rate unit follows the divisor profile (lb / kg) in both mm and in dimension modes.
3. Invalid geometry (pillow H > W, L = 10000 / 0 / -10) clears the weight & cost estimator output.
4. \"Checkout closed\" toast auto-dismisses with clean cleanup; /pricing has no \"..\" double period.
5. Discount naming: \"Launch Event\" price named as in the Paddle checkout + honest regional
   discount line, no \"$7\" / \"normally\" / \"list price\" leftovers.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_p1_fixes_2026_12_27 -v
"""
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-p1-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import dimweight as dw  # noqa: E402
from dieline import store as st  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

PRICE_NOTE_EN = ("$5 Launch Event price — a regional discount is applied automatically at checkout by billing country "
                 "(e.g. Korea $4 incl. VAT); your exact price is shown before you pay.")
PRICE_NOTE_KO = "런치 이벤트 가격 · 한국 자동 할인 적용(VAT 포함) · 결제창에서 최종 금액 확인"
DOUBLE_PERIOD = re.compile(r"(?<!\.)\.\.(?!\.)")


def get(path):
    return APP.test_client().get(path)


def savings(**over):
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


# --------------------------------------------------------------------------- 1. FAQ default rate
class FaqDefaultRateTests(unittest.TestCase):
    def test_faq_no_default_2_dollar_rate_assumption(self):
        home = get("/").data.decode()
        self.assertEqual(get("/").status_code, 200)
        for bad in ("$2.00/lb", "$2.00", "only an assumption", "default $2.00",
                    "editable; the default", "(editable assumption)"):
            self.assertNotIn(bad, home, bad)
        # the honest statement replaces it: no rate → billable-weight difference only, no dollar
        self.assertIn("Without a rate, only the billable-weight difference is shown — no dollar amount", home)
        self.assertIn("rate per billable lb or kg", home)
        self.assertIn("that rate you entered", home)
        # JSON-LD matches too
        ld = home.split('<script type="application/ld+json">')[1].split("</script>")[0]
        self.assertNotIn("$2.00", ld)
        self.assertNotIn("editable assumption", ld)
        self.assertIn("without a rate", ld.lower())

    def test_ko_home_has_no_default_rate_text_either(self):
        ko = get("/ko").data.decode()
        self.assertEqual(get("/ko").status_code, 200)
        for bad in ("$2.00", "2.00/lb", "기본 요율"):
            self.assertNotIn(bad, ko, bad)

    def test_rate_input_carries_labelled_example_and_without_rate_no_dollar_is_returned(self):
        # 2026-12-29 chairman savings-first hero: the rate input carries a labelled example value
        # ("example — edit to yours") so the $/order · $/month saving is the top number. The API
        # rule is unchanged: a request with no rate still returns no dollar amount.
        home = get("/").data.decode()
        self.assertRegex(home, r'<input id="wRate"[^>]*value="2"')
        self.assertIn("example — edit to yours", home)
        r = dw.calculate_savings(savings(rate_per_unit=None))
        self.assertIsNone(r["display"]["est_per_order"])
        self.assertIsNone(r["display"]["est_per_month"])
        self.assertNotIn("$", r["display"]["savings_line"])
        self.assertIsNone(r["savings"]["est_savings_per_order"])
        self.assertIn("no dollar figure", r["basis"]["basis_line"])


# --------------------------------------------------------------------------- 2. DIM rate unit
class DimRateUnitTests(unittest.TestCase):
    def test_rate_unit_map_matches_divisor_profiles(self):
        self.assertEqual(dw.wedge_rate_units(),
                         {"us_domestic": "lb", "us_retail": "lb", "metric_intl": "kg", "custom": None})
        home = get("/").data.decode()
        self.assertIn('data-rate-units=', home)
        self.assertIn('"us_domestic": "lb"', home)
        self.assertIn('"metric_intl": "kg"', home)

    def test_api_result_unit_follows_divisor_profile_not_dimension_mode(self):
        # mm dimension input + US Domestic divisor → results are in lb, so the rate unit is $/lb
        mm_us = dw.calculate_savings(savings(
            unit="mm", product={"L": 178, "W": 127, "H": 64}, current_box={"L": 254, "W": 203, "H": 127},
            weight={"value": 363, "unit": "g"}, rate_per_unit=2.0))
        self.assertEqual(mm_us["weight_unit_label"], "lb")
        self.assertEqual(mm_us["rate_unit"], "$/lb")
        self.assertEqual(mm_us["display"]["rate"], "$2.00/lb")
        self.assertIn("per billable lb", mm_us["basis"]["basis_line"])
        self.assertIn("$2.00/lb", mm_us["basis"]["rate"])
        # imperial dimension input, same divisor → identical unit
        in_us = dw.calculate_savings(savings(rate_per_unit=2.0))
        self.assertEqual(in_us["rate_unit"], "$/lb")
        self.assertEqual(in_us["display"]["rate"], "$2.00/lb")
        # metric divisor → kg in both dimension modes
        mm_metric = dw.calculate_savings(savings(
            unit="mm", product={"L": 178, "W": 127, "H": 64}, current_box={"L": 254, "W": 203, "H": 127},
            weight={"value": 363, "unit": "g"}, divisor_preset="metric_intl", rate_per_unit=4.4))
        self.assertEqual(mm_metric["weight_unit_label"], "kg")
        self.assertEqual(mm_metric["rate_unit"], "$/kg")
        self.assertEqual(mm_metric["display"]["rate"], "$4.40/kg")
        self.assertIn("per billable kg", mm_metric["basis"]["basis_line"])
        in_metric = dw.calculate_savings(savings(
            divisor_preset="metric_intl", weight={"value": 363, "unit": "g"}, rate_per_unit=4.4))
        self.assertEqual(in_metric["rate_unit"], "$/kg")
        self.assertEqual(in_metric["display"]["rate"], "$4.40/kg")

    def test_wedge_js_labels_rate_by_divisor_profile_and_converts_only_when_unit_changes(self):
        js = get("/static/js/wedge.js").data.decode()
        # label comes from the server map, with mm/in only as the custom-divisor fallback
        self.assertIn("function rateUnit()", js)
        self.assertIn("form.getAttribute('data-rate-units')", js)
        self.assertIn("function syncRateUnit(convert)", js)
        self.assertIn("if (convert && rateUnitNow && next !== rateUnitNow)", js)
        self.assertIn("syncRateUnit(true)", js)
        self.assertIn("syncRateUnit(false)", js)
        # the old unconditional mm → kg relabel is gone
        self.assertNotIn("var rl = state.unit === 'in' ? 'lb' : 'kg';", js)
        # convertDims no longer converts the rate unconditionally — it goes through syncRateUnit
        block = js[js.index("function convertDims(from, to)"):js.index("function payload()")]
        self.assertNotIn("var rf = to === 'mm'", block)
        self.assertIn("syncRateUnit(true);", block)
        self.assertIn("state.unit = to;", block)
        # the divisor change listener converts the rate only when its billable unit changes
        self.assertIn("if (el === els.divisor) syncRateUnit(true);", js)


# --------------------------------------------------------------------------- 3. Invalid geometry cost
class InvalidGeometryCostTests(unittest.TestCase):
    def test_costing_api_rejects_invalid_pillow_geometry_without_cost(self):
        q = "L=150&W=50&H=80&board=fc350&units=mm&mode=inner&bleed=3"
        r = get("/api/costing/pillow-box?" + q)
        self.assertEqual(r.status_code, 400)
        j = r.get_json()
        self.assertFalse(j["ok"])
        self.assertEqual(j["error"], "pillow_geometry_invalid")
        self.assertNotIn("cost", j)
        self.assertNotIn("weight", j)
        # a valid pillow box (H <= W) still gets an estimate
        ok = get("/api/costing/pillow-box?L=150&W=80&H=40&board=fc350&units=mm&mode=inner&bleed=3")
        self.assertEqual(ok.status_code, 200)
        self.assertIn("cost", ok.get_json())
        # out-of-range / zero / negative dimensions are 400s with no cost either
        for bad in ("L=10000", "L=0", "L=-10"):
            rr = get("/api/costing/mailer-box?%s&W=200&H=80&units=mm&mode=inner&board=eflute&bleed=3" % bad)
            self.assertEqual(rr.status_code, 400, bad)
            self.assertNotIn("cost", rr.get_json() or {}, bad)

    def test_generator_js_clears_cost_readout_when_geometry_is_invalid(self):
        js = get("/static/js/generator.js").data.decode()
        self.assertIn("function invalidGeometry(d)", js)
        self.assertIn("dd.production_block.code === 'pillow_geometry_invalid'", js)
        self.assertIn("function clearCostReadout(msg)", js)
        # every invalid path clears: client validation error, server error, pillow invalid shape
        inv = js[js.index("function invalidateSummary(msg)"):js.index("function hideWarnings()")]
        self.assertIn("clearCostReadout();", inv)
        sched = js[js.index("function scheduleCostRefresh()"):js.index("function bindCost()")]
        self.assertIn("if (INVALID || !doc || invalidGeometry(doc)) { clearCostReadout(); return; }", sched)
        cr = js[js.index("function costRefresh()"):js.index("function scheduleCostRefresh()")]
        self.assertIn("if (!doc || INVALID || invalidGeometry(doc) || !els.costReadout) { clearCostReadout(); return; }", cr)
        self.assertIn("if (!res || !res.ok) {", cr)
        self.assertIn("clearCostReadout(", cr)
        ra = js[js.index("function renderAll()"):js.index("// ------------------------------------------------------------------ 2D SVG")]
        self.assertIn("if (invalidGeometry(doc)) {", ra)
        self.assertIn("scheduleCostRefresh();", ra)
        # the clear removes both the cost numbers and the shipping readout
        clr = js[js.index("function clearCostReadout(msg)"):js.index("function collectCost()")]
        self.assertIn("els.costReadout.innerHTML", clr)
        self.assertIn("els.costShipReadout.innerHTML = ''", clr)

    def test_costing_readout_messages_contain_no_digits(self):
        js = get("/static/js/generator.js").data.decode()
        for phrase in ("No weight or cost estimate for these dimensions — fix the error above.",
                       "이 치수로는 무게·원가 추정을 표시하지 않습니다 — 위 오류를 고치세요.",
                       "No weight or cost estimate for an invalid pillow-box shape (H > W) — fix the error above.",
                       "성립하지 않는 필로우 박스 형상(H > W)이라 무게·원가 추정을 표시하지 않습니다 — 위 오류를 고치세요."):
            self.assertIn(phrase, js)
            # H > W is text, but no currency / dollar amount is part of the empty-state copy
            self.assertNotIn("$", phrase)
            self.assertNotIn("usd", phrase.lower())


# --------------------------------------------------------------------------- 4. Toast + ".."
class CheckoutToastAndPricingTypoTests(unittest.TestCase):
    def test_checkout_closed_toast_autodismisses_and_cleans_up(self):
        js = get("/static/js/main.js").data.decode()
        self.assertIn("var TOAST_MS = 4500;", js)
        self.assertIn("PD.hideToast = function ()", js)
        self.assertIn("toastTimer = setTimeout(function ()", js)
        self.assertIn("el.classList.remove('is-on');", js)
        self.assertIn("if (!el.classList.contains('is-on')) el.textContent = '';", js)
        # repeated close / reopen: timers cleared and toast cleared when a dialog or checkout starts
        toast_fn = js[js.index("PD.toast = function (msg, isErr)"):js.index("PD.formatPass = function")]
        self.assertIn("clearTimeout(toastTimer); clearTimeout(toastClearTimer);", toast_fn)
        clear_fn = js[js.index("var clear = function () {"):js.index("if (orderId && claimCode) {")]
        self.assertIn("PD.hideToast();", clear_fn)
        self.assertIn("PD.toast(M('Checkout closed — no payment was taken.'", clear_fn)
        opn = js[js.index("PD.openDialog = function (tier, opts)"):js.index("function setMsg(t)")]
        self.assertIn("PD.hideToast();", opn)
        buy = js[js.index("PD.buy = function (tier)"):js.index("PD.buy = function (tier)") + 500]
        self.assertIn("PD.hideToast();", buy)

    def test_pricing_page_has_no_double_period_typo(self):
        for path in ("/pricing", "/pricing?lang=ko", "/?lang=en", "/ko", "/terms", "/refund",
                     "/dieline/mailer-box", "/dieline/mailer-box?lang=ko", "/dielines",
                     "/dim-weight-calculator", "/sheet-calculator", "/reviews"):
            html = get(path).data.decode()
            self.assertIsNone(DOUBLE_PERIOD.search(html), "%s has a '..' typo: %r" % (
                path, DOUBLE_PERIOD.search(html).group(0) if DOUBLE_PERIOD.search(html) else ""))
        tpl = open(os.path.join(ROOT, "templates", "pricing.html"), encoding="utf-8").read()
        self.assertNotIn("{{ kr_price_note_en }}.", tpl)


# --------------------------------------------------------------------------- 5. Discount naming
class DiscountNamingTests(unittest.TestCase):
    def test_english_price_note_names_launch_event_and_regional_discount(self):
        self.assertEqual(A.REGIONAL_NOTE_EN, PRICE_NOTE_EN)
        self.assertEqual(dw.PRICE_NOTE_EN, PRICE_NOTE_EN)
        self.assertTrue(dw.WEDGE_PRICE_NOTICE.startswith(PRICE_NOTE_EN))
        for path in ("/?lang=en", "/pricing", "/dieline/mailer-box", "/dielines"):
            html = get(path).data.decode()
            self.assertIn(PRICE_NOTE_EN, html, path)
            self.assertIn("Launch Event", html, path)
            self.assertIn("regional discount is applied automatically at checkout by billing country", html, path)
            self.assertIn("Korea $4 incl. VAT", html, path)
            # no fake original price / old naming
            self.assertNotIn("$7", html, path)
            self.assertNotIn("normally", html.lower(), path)
            self.assertNotIn("list price", html, path)
            self.assertNotIn("$4", html.replace(PRICE_NOTE_EN, ""), path)

    def test_korean_price_note_names_launch_event_and_keeps_single_4_dollar_price(self):
        self.assertEqual(A.REGIONAL_NOTE_KO, PRICE_NOTE_KO)
        for path in ("/ko", "/pricing?lang=ko", "/dieline/mailer-box?lang=ko"):
            html = get(path).data.decode()
            self.assertIn(PRICE_NOTE_KO, html, path)
            self.assertIn("런치 이벤트", html, path)
            self.assertIn("$4 (VAT 포함)", html, path)
            self.assertNotIn("$5", html, path)
            self.assertNotIn("$7", html, path)
            self.assertNotIn("list price", html, path)

    def test_terms_refund_store_and_preview_banner_use_the_same_naming(self):
        for path in ("/terms", "/refund"):
            html = get(path).data.decode()
            self.assertIn("Launch Event price", html, path)
            self.assertIn("regional discount is applied automatically at checkout", html, path)
        single = st.TIERS["single"]
        self.assertIn("$5 Launch Event price", single["note"])
        self.assertFalse(single["launch_event"])
        self.assertEqual(single["regular_price"], "")
        exp = open(os.path.join(ROOT, "dieline", "exporters.py"), encoding="utf-8").read()
        self.assertIn("$5 Launch Event pass", exp)
        self.assertNotIn("normally $7", exp)
        pk = open(os.path.join(ROOT, "dieline", "printkit.py"), encoding="utf-8").read()
        self.assertNotIn("normally $7", pk)

    def test_paddle_price_name_reference_documented(self):
        # The Paddle price object (pri_01makbeev9anwayex9d6yky2yd) is named
        # "Single Dieline Pass — Launch Event" (base $5, 17 country overrides $4 / $3).
        src = get("/static/js/main.js").status_code
        self.assertEqual(src, 200)
        home = get("/?lang=en").data.decode()
        ld = json.loads(home.split('<script type="application/ld+json">')[1].split("</script>")[0])
        offer_texts = json.dumps(ld, ensure_ascii=False)
        self.assertNotIn("$7", offer_texts)


if __name__ == "__main__":
    unittest.main()
