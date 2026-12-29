"""2026-12-30 Chairman Directive #2 — prove the value right before the pay button.

Guards:
  * /dim-weight-calculator locked paywall card (calculator.js): a #dimProof block sits directly
    above #dimUnlockBtn with the visitor's own $/order · $/month (rate x weight saved x monthly
    volume), a clearly labelled example "$2/order · $1,000/mo @ 500 orders" fallback when no
    rate is entered, and the print-shop / CAD readiness line (1:1 real-scale SVG · PDF · DXF · .ai,
    separate CUT / CREASE / BLEED layers, print-shop & CAD ready — cut a physical dummy first).
  * /pricing (EN + KO) Single checkout card: #buyProof above the Buy button with the labelled
    example saving + readiness line; payDialog carries the same proof above the pay tiers.
  * zero optimal-dim / /dieline/ leak in the free calculator proof block.
  * live price untouched: $5 US / $4 (VAT 포함) KR, unlock labels unchanged, no competing $4 on EN
    pricing, no $5/$7 on KO pricing.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_value_proof_2026_12_30 -v
"""
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-valueproof-test-")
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

EX_EN = "$2/order · $1,000/mo @ 500 orders"
EX_KO = "$2/주문 · $1,000/월 @ 500건"
FORMAT_EN = ("1:1 real-scale SVG · PDF · DXF · .ai (separate CUT / CREASE / BLEED layers, "
             "print-shop & CAD ready — cut a physical dummy first)")
FORMAT_KO = "1:1 실척 SVG · PDF · DXF · .ai (CUT / CREASE / BLEED 레이어 분리, 인쇄소·CAD 바로 사용 — 실제 더미 먼저 접어 확인)"
NOTICE_EN = ("$5 Launch Event price — a regional discount is applied automatically at checkout by "
             "billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay.")


def get(path):
    return APP.test_client().get(path).data.decode("utf-8")


class PricingValueProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = APP.test_client().get("/pricing").data.decode("utf-8")
        cls.ko = APP.test_client().get("/pricing?lang=ko").data.decode("utf-8")

    def test_en_pricing_card_shows_example_saving_and_print_shop_readiness_above_buy_button(self):
        self.assertIn('class="buy-proof" id="buyProof"', self.en)
        self.assertIn(EX_EN, self.en)
        self.assertIn(FORMAT_EN.replace("&", "&amp;"), self.en)
        i_proof = self.en.index('id="buyProof"')
        i_reassure = self.en.index('<p class="buy-reassure">Instant download · Production template · 14-day file guarantee</p>')
        i_buy = self.en.index('js-buy" data-tier="single"')
        self.assertLess(i_proof, i_reassure, "value proof must sit above the reassure line")
        self.assertLess(i_reassure, i_buy, "reassure line stays immediately beside the Buy button")
        # the example is clearly labelled, and links to the free calculator for the visitor's own numbers
        block = self.en[i_proof:self.en.index("</div>", i_proof)]
        self.assertIn("Example saving", block)
        self.assertIn("/dim-weight-calculator", block)

    def test_ko_pricing_card_shows_example_saving_and_readiness_without_global_price(self):
        self.assertIn('class="buy-proof" id="buyProof"', self.ko)
        self.assertIn(EX_KO, self.ko)
        self.assertIn(FORMAT_KO, self.ko)
        self.assertIn("예시 절감액", self.ko)
        self.assertIn("/dim-weight-calculator?lang=ko", self.ko)
        self.not_in_ko = self.ko.replace("$4 (VAT 포함)", "")
        self.assertNotIn("$5", self.not_in_ko)
        self.assertNotIn("$7", self.not_in_ko)
        self.assertLess(self.ko.index('id="buyProof"'), self.ko.index('js-buy" data-tier="single"'))

    def test_en_pricing_has_no_competing_four_dollar_price(self):
        self.assertIn(NOTICE_EN, self.en)
        self.assertNotIn("$4", self.en.replace(NOTICE_EN, ""))

    def test_pay_dialog_carries_proof_above_pay_tiers_en_and_ko(self):
        for html, example, fmt in ((self.en, EX_EN, FORMAT_EN.replace("&", "&amp;")),
                                   (self.ko, EX_KO, FORMAT_KO)):
            dlg = html[html.index('<dialog id="payDialog"'):]
            self.assertIn('id="payProof"', dlg)
            self.assertLess(dlg.index('id="payProof"'), dlg.index('class="pay-tiers"'))
            block = dlg[dlg.index('id="payProof"'):dlg.index('class="pay-tiers"')]
            self.assertIn(example, block)
            self.assertIn(fmt, block)

    def test_live_price_and_unlock_labels_untouched(self):
        self.assertEqual(dw.PASS_PRICE_EN, "$5")
        self.assertEqual(dw.PASS_PRICE_KO, "$4 (VAT 포함)")
        self.assertEqual(dw.UNLOCK_LABEL_EN, "Unlock optimal box size & 1:1 dieline — $5 one-time")
        self.assertEqual(dw.UNLOCK_LABEL_KO, "최적 박스 치수 & 1:1 도면 잠금 해제 — $4 (VAT 포함) 1회 결제")
        tiers = APP.test_client().get("/api/pricing").get_json()["tiers"]
        single = [t for t in tiers if t["id"] == "single"][0]
        self.assertEqual(single["price"], "$5")
        # the buy label is either the live or the sandbox one — never another price
        label = "Sandbox checkout · $5" if A.CFG.provider is None else "Buy for $5"
        self.assertIn(label, self.en)
        self.assertIn("$4 (VAT 포함) 구매", self.ko)


class CalculatorValueProofTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = get("/static/js/calculator.js")
        cls.page_en = get("/dim-weight-calculator")
        cls.page_ko = get("/dim-weight-calculator?lang=ko")
        cls.css = get("/static/css/app.css")

    def test_proof_constants_and_readiness_copy_exist(self):
        self.assertIn(FORMAT_EN.replace("'", "\\'"), self.js)
        self.assertIn(FORMAT_KO, self.js)
        self.assertIn(EX_EN, self.js)
        self.assertIn(EX_KO, self.js)
        for needle in ("id=\"dimProof\"", "res-proof-savings", "res-proof-format", "dimProofSavings", "dimProofFormat"):
            self.assertIn(needle, self.js, needle)

    def test_proof_is_dynamic_and_falls_back_to_labelled_example(self):
        body = self.js[self.js.index("function proofHtml(r) {"):self.js.index("function fmtInput(v) {")]
        self.assertIn("sav.billable_weight_saved", body)
        self.assertIn("moneyFmt(perOrder)", body)
        self.assertIn("moneyFmt(perOrder * monthly)", body)
        self.assertIn("optNum(els.rate)", body)
        self.assertIn("optNum(els.monthly)", body)
        self.assertIn("PROOF_EXAMPLE_EN", body)
        self.assertIn("Example saving", body)
        self.assertIn("예시 절감액", body)
        self.assertIn("function moneyFmt(v)", self.js)
        self.assertIn("function intFmt(v)", self.js)

    def test_proof_sits_directly_above_the_unlock_button_in_the_locked_branch(self):
        actions = self.js[self.js.index('id="dimActions"'):]
        locked = actions.split("if (locked) {")[1].split("} else {")[0]
        self.assertIn("html += proofHtml(r);", locked)
        self.assertLess(locked.index("proofHtml(r)"), locked.index('id="dimUnlockBtn"'))
        # the unlock (paid) branch does not get the free-view proof block
        unlocked = actions.split("} else {")[1]
        self.assertNotIn("proofHtml(r)", unlocked)

    def test_proof_block_leaks_no_optimal_size_or_dieline_link(self):
        body = self.js[self.js.index("function proofHtml(r) {"):self.js.index("function fmtInput(v) {")]
        for forbidden in ("snug.inner", "snug.outer", "dimsTxt", "dimLocked", "/dieline/", "links", "inner", "outer"):
            self.assertNotIn(forbidden, body, forbidden)

    def test_calculator_form_has_optional_rate_and_monthly_inputs(self):
        for page in (self.page_en, self.page_ko):
            self.assertIn('id="dimRate"', page)
            self.assertIn('id="dimMonthly"', page)
            self.assertRegex(page, r'id="dimRate"[^>]*value="2"')
            self.assertRegex(page, r'id="dimMonthly"[^>]*value="500"')
        self.assertIn("Your shipping rate ($/billable unit)", self.page_en)
        self.assertIn("Monthly shipments", self.page_en)
        self.assertIn("운임 요율", self.page_ko)
        self.assertIn("월 발송량", self.page_ko)
        # share link carries the rate / monthly volume too (inputs only — no dims)
        params = self.js[self.js.index("function resultParams() {"):self.js.index("function resultUrl() {")]
        self.assertIn("p.set('rate'", params)
        self.assertIn("p.set('monthly'", params)
        for forbidden in ("snug", "optimal", "inside", "outside", "inner", "outer", "dims"):
            self.assertNotIn(forbidden, params, forbidden)

    def test_css_has_value_proof_styles(self):
        for needle in (".res-proof {", ".res-proof-savings strong", ".res-proof-format", ".buy-proof {",
                       ".buy-proof-savings strong", ".buy-proof-format"):
            self.assertIn(needle, self.css, needle)
        # the readiness line must be allowed to wrap inside the narrow 390px card
        self.assertIn("overflow-wrap: anywhere", self.css)

    def test_free_calculate_api_unchanged_no_dollar_or_dim_leak(self):
        j = APP.test_client().post("/api/dim/calculate", json={
            "product": {"L": 330, "W": 220, "H": 120, "unit": "mm"},
            "weight": {"value": 900, "unit": "g"}, "padding_mm": 5,
            "carrier": "ups_daily", "board_t": 1.5, "box_style": "mailer-box"}).get_json()
        self.assertTrue(j["dims_locked"])
        self.assertEqual(j["savings"]["billable_weight_saved"], 2.0)
        self.assertNotIn("links", j)
        blob = str(j)
        for needle in ("/dieline/", "L=343", "343", "233", "132"):
            self.assertNotIn(needle, blob, needle)


if __name__ == "__main__":
    unittest.main()
