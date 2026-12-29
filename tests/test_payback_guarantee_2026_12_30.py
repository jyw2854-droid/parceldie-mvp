"""2026-12-30 Chairman Directive #3 — irresistible payback + zero-risk proof at every pay button.

Guards the three additions inside the value-proof block (#dimProof / #buyProof / #payProof):
  * break-even payback line — ceil(pass price / $ saved per order) parcels:
      EN $5 pass:  $2/order example -> 3 parcels  ("Pays for itself in 3 parcels")
      KR $4 pass:  $2/order example -> 2 parcels  ("딱 2건만 줄여도 바로 본전")
    dynamic in calculator.js when the visitor's own $/order is known; labelled $2/order
    fallback otherwise;
  * zero-risk guarantee line, scoped exactly like the existing /refund 14-day file-defect
    guarantee (no wider unconditional promise) and linked to /refund;
  * direct links to the EXISTING free fixed-size layered sample file
    (/api/sample/mailer-box-layered.svg / .pdf — 200 × 150 × 50 mm mailer box): no new
    user-custom free dieline, no optimal box dims;
  * live prices untouched ($5 US / $4 (VAT 포함) KR), no $4 on EN pricing, no $5/$7 on KO.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_payback_guarantee_2026_12_30 -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-payback-test-")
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

GUARANTEE_EN = "File won't open at your print shop? Full refund or free fix within 14 days."
GUARANTEE_KO = "인쇄소에서 파일 안 열리면 14일 안에 무료 수정 또는 전액 환불."
PAYBACK_EN_EXAMPLE = "Pays for itself in 3 parcels"
PAYBACK_KO_EXAMPLE = "딱 2건만 줄여도 바로 본전"
SAMPLE_SVG = "/api/sample/mailer-box-layered.svg"
SAMPLE_PDF = "/api/sample/mailer-box-layered.pdf"


def get(path):
    return APP.test_client().get(path).data.decode("utf-8")


def block(html, start_marker, end_marker):
    i = html.index(start_marker)
    j = html.index(end_marker, i)
    return html[i:j]


class CalculatorPaybackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = get("/static/js/calculator.js")
        cls.css = get("/static/css/app.css")
        cls.body = cls.js[cls.js.index("function proofHtml(r) {"):cls.js.index("function fmtInput(v) {")]

    def test_payback_is_ceil_of_pass_price_over_dollar_saved_per_order(self):
        self.assertIn("Math.ceil(PROOF_PASS_PRICE /", self.body)
        self.assertIn("if (saved > 0.001 && rate !== null && rate > 0) perOrderSaved = saved * rate;", self.body)
        self.assertIn("PROOF_EXAMPLE_RATE", self.body)
        self.assertIn("'Pays for itself in '", self.body)
        self.assertIn("' parcel' : ' parcels'", self.body)
        self.assertIn("'딱 ' + paybackN + '건만 줄여도 바로 본전'", self.body)
        # dynamic basis uses the visitor's $/order; fallback is the labelled $2/order example
        self.assertIn("'/order saved'", self.body)
        self.assertIn("'example: $2/order → ' + paybackN + ' parcels'", self.body)
        self.assertIn("'예시: 주문당 $2 → ' + paybackN + '건'", self.body)

    def test_pass_price_is_display_only_5_en_4_ko(self):
        # EN $5 Launch Event price; KR parsed from the server-rendered ko_price_display
        seg = self.js[self.js.index("var PROOF_PASS_PRICE"):self.js.index("var PROOF_EXAMPLE_RATE")]
        self.assertIn("String(KO ? KO_PRICE : '$5')", seg)
        self.assertIn("parseFloat(m[0])", seg)
        self.assertEqual(dw.PASS_PRICE_EN, "$5")
        self.assertEqual(dw.PASS_PRICE_KO, "$4 (VAT 포함)")
        # the Chinese-Korean display string carries the 4
        self.assertTrue(dw.PASS_PRICE_KO.startswith("$4 "))
        single = [t for t in APP.test_client().get("/api/pricing").get_json()["tiers"] if t["id"] == "single"][0]
        self.assertEqual(single["price"], "$5")

    def test_zero_risk_guarantee_line_matches_refund_scope(self):
        self.assertIn("var PROOF_GUARANTEE_EN = 'File won\\'t open at your print shop? Full refund or free fix within 14 days.';", self.js)
        self.assertIn("var PROOF_GUARANTEE_KO = '%s';" % GUARANTEE_KO, self.js)
        self.assertIn("esc(T(PROOF_GUARANTEE_EN, PROOF_GUARANTEE_KO))", self.body)
        # linked to the existing /refund page (KO keeps the language)
        self.assertIn("withLang('/refund')", self.body)
        # the guarantee repeats the existing 14-day file-defect guarantee, not a wider promise
        self.assertIn("14 days", GUARANTEE_EN)
        self.assertIn("14일", GUARANTEE_KO)
        refund = get("/refund")
        self.assertIn("we fix it or refund you within 14 days", refund)
        self.assertIn("파일 열림 불가", refund)  # "file won't open" is a covered defect

    def test_free_fixed_size_layered_sample_link_no_new_dieline(self):
        self.assertIn("var PROOF_SAMPLE_SVG = '/api/sample/mailer-box-layered.svg';", self.js)
        self.assertIn("var PROOF_SAMPLE_PDF = '/api/sample/mailer-box-layered.pdf';", self.js)
        # the sample is fixed-size (200 × 150 × 50 mm) and explicitly says it is not the visitor's size
        self.assertIn("fixed 200 × 150 × 50 mm mailer box (not your size)", self.js)
        self.assertIn("고정 200 × 150 × 50 mm 메일러 박스(내 치수 아님)", self.js)
        self.assertIn("PROOF_SAMPLE_SVG", self.body)
        self.assertIn("PROOF_SAMPLE_PDF", self.body)
        c = APP.test_client()
        svg = c.get(SAMPLE_SVG)
        self.assertEqual(svg.status_code, 200)
        for layer in ('data-layer="CUT"', 'data-layer="CREASE"'):
            self.assertIn(layer, svg.data.decode("utf-8", "ignore"))
        self.assertEqual(c.get(SAMPLE_PDF).status_code, 200)
        # no custom/user dieline endpoint or optimal-size link sneaks into the proof block
        for forbidden in ("/dieline/", "snug", "inner", "outer", "links", "dimsTxt"):
            self.assertNotIn(forbidden, self.body, forbidden)

    def test_proof_block_order_payback_then_guarantee_then_format_then_sample(self):
        for marker in ('id="dimProofPayback"', 'id="dimProofGuarantee"', 'id="dimProofFormat"', 'id="dimProofSample"'):
            self.assertIn(marker, self.body, marker)
        order = [self.body.index('id="dimProofPayback"'), self.body.index('id="dimProofGuarantee"'),
                 self.body.index('id="dimProofFormat"'), self.body.index('id="dimProofSample"')]
        self.assertEqual(order, sorted(order))
        self.assertLess(self.body.index('id="dimProofSample"'), self.body.index("return html;"))

    def test_css_has_payback_guarantee_sample_styles(self):
        for needle in (".res-proof-payback {", ".res-proof-payback strong {", ".res-proof-guarantee {",
                       ".res-proof-sample {", ".buy-proof-payback {", ".buy-proof-payback strong {",
                       ".buy-proof-guarantee {", ".buy-proof-sample {"):
            self.assertIn(needle, self.css, needle)


class PricingAndPayDialogPaybackTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = get("/pricing")
        cls.ko = get("/pricing?lang=ko")
        cls.notice_en = ("$5 Launch Event price — a regional discount is applied automatically at checkout by "
                         "billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay.")

    def _check_block(self, html, ko):
        start = 'id="buyProof"'
        blk = block(html, start, '<p class="buy-reassure')
        own, own2 = ("딱 2건만 줄여도 바로 본전", "예시: 주문당 $2 → 2건 · 이용권 $4 (VAT 포함)") if ko else \
                    (PAYBACK_EN_EXAMPLE, "example: $2/order → 3 parcels · $5 pass")
        self.assertIn(own, blk)
        self.assertIn(own2, blk)
        self.assertIn(GUARANTEE_KO if ko else GUARANTEE_EN, blk)
        self.assertIn("/refund?lang=ko" if ko else 'href="/refund"', blk)
        self.assertIn(SAMPLE_SVG, blk)
        self.assertIn(SAMPLE_PDF, blk)
        self.assertIn('download', blk)

    def test_en_pricing_buy_proof_has_payback_guarantee_and_sample(self):
        self._check_block(self.en, ko=False)
        # the payback sits after the saving and before the format line
        blk = block(self.en, 'id="buyProof"', '<p class="buy-reassure')
        self.assertLess(blk.index("buy-proof-savings"), blk.index("buyProofPayback"))
        self.assertLess(blk.index("buyProofPayback"), blk.index("buy-proof-format"))
        self.assertLess(blk.index("buy-proof-format"), blk.index("buyProofSample"))

    def test_ko_pricing_buy_proof_has_payback_guarantee_and_sample(self):
        self._check_block(self.ko, ko=True)
        self.assertNotIn("$5", self.ko.replace("$4 (VAT 포함)", ""))
        self.assertNotIn("$7", self.ko.replace("$4 (VAT 포함)", ""))

    def test_en_pricing_still_has_no_competing_four_dollar_price(self):
        self.assertNotIn("$4", self.en.replace(self.notice_en, ""))

    def test_pay_dialog_proof_carries_payback_guarantee_and_sample_en_and_ko(self):
        for html, ko in ((self.en, False), (self.ko, True)):
            dlg = html[html.index('<dialog id="payDialog"'):]
            blk = block(dlg, 'id="payProof"', '<div class="pay-tiers"')
            self.assertNotIn("<div", blk)
            self.assertIn(PAYBACK_KO_EXAMPLE if ko else PAYBACK_EN_EXAMPLE, blk)
            self.assertIn(GUARANTEE_KO if ko else GUARANTEE_EN, blk)
            self.assertIn(SAMPLE_SVG, blk)
            self.assertIn(SAMPLE_PDF, blk)
            self.assertIn("/refund?lang=ko" if ko else 'href="/refund"', blk)
            # nested <p> only — no extra <div> inside #payProof (keeps the block slice-able)
            self.assertLess(dlg.index('id="payProof"'), dlg.index('<div class="pay-tiers"'))

    def test_unconditional_guarantee_wording_not_widened(self):
        # we do not promise a no-questions-asked money-back guarantee
        for html in (self.en, self.ko):
            low = html.lower()
            for bad in ("money-back guarantee, no questions", "no questions asked", "100% money back",
                        "무조건 환불", "이유 불문"):
                self.assertNotIn(bad, low)

    def test_buy_proof_blocks_have_no_nested_div(self):
        for html in (self.en, self.ko):
            i = html.index('id="buyProof"')
            blk = html[i:html.index('<p class="buy-reassure', i)]
            self.assertNotIn("<div", blk)


if __name__ == "__main__":
    unittest.main()
