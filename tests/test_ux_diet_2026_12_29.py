"""2026-12-29 UX / text diet: pricing, home, /dielines + calculator 'Copy result link'.

Guards the intentional design changes:
  * /pricing — one-line hero, $5 card first on phone (CSS order), guarantee once (visible box),
    Beta explanation + wedge + compare table + 'Simple, fair rules' folded in <details>.
  * home — 24-word hero value line, proof points folded under the CTA, DIM formula + optional
    tare/padding/tape fields folded, example note shown once.
  * /dielines — short lede (16 verified / 13 Beta), full name list folded, maker-ready strip
    moved below the card grid.
  * /dim-weight-calculator — 'Copy result link' button: URL query params + restore on load.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_ux_diet_2026_12_29 -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-ux-diet-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402

APP = A.app
APP.config["TESTING"] = True


def get(path):
    return APP.test_client().get(path).data.decode("utf-8")


class PricingDietTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = get("/pricing")
        cls.ko = get("/pricing?lang=ko")
        cls.css = get("/static/css/app.css")

    def test_hero_is_one_line_and_keeps_the_money_facts(self):
        for needle in (
            "Pay once for the file you need.",
            "Never a subscription.",
            "Preview and fold in 3D for free. A clean <strong>$5 one-time</strong> pass unlocks the production files — no subscription, no auto-renew.",
            # legal facts stay visible: Launch deadline + regional pricing + exact price before pay
            "$5 Launch Event price — a regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay.",
            "The Launch Event price applies to purchases completed through 24 January 2027 (UTC).",
        ):
            self.assertIn(needle, self.en, needle)
        self.assertNotIn("no card vault", self.en)
        self.assertNotIn("Preview, calculate and fold in 3D for free — no account.", self.en)

    def test_ko_hero_is_one_line(self):
        self.assertIn("미리보기·3D 접기는 무료. 깨끗한 <strong>1회 결제 $4 (VAT 포함)</strong>로 인쇄용 파일을 받습니다 — 구독 없음, 자동 갱신 없음.", self.ko)
        self.assertIn("2027년 1월 24일(UTC)", self.ko)
        self.assertNotIn("$5", self.ko)

    def test_buy_for_five_card_exists_and_is_the_primary_button(self):
        # live (Paddle configured) shows "Buy for $5"; the demo sandbox label is the only other option
        label = "Sandbox checkout · $5" if A.CFG.provider is None else "Buy for $5"
        self.assertIn(label, self.en)
        self.assertRegex(self.en, r'class="btn btn-kraft btn-primary js-buy" data-tier="single"')
        # phone: the $5 Single card is ordered first, the free card last
        self.assertIn(".tier-grid-4 > #single { order: 1; }", self.css)
        self.assertIn(".tier-grid-4 > .tier-card:not([id]) { order: 4; }", self.css)
        # primary CTA is a 44px+ touch target and clearly bigger than the other buttons
        self.assertIn(".tier-card .btn { min-height: 48px; }", self.css)
        self.assertIn(".tier-card.is-featured .btn.btn-primary { min-height: 56px;", self.css)

    def test_beta_explanation_is_folded_once(self):
        i = self.en.index('class="diet-details pricing-beta"')
        j = self.en.index("</details>", i)
        block = self.en[i:j]
        self.assertIn("<summary>Which structures can I buy?", block)
        self.assertIn("Beta / preview only", block)
        self.assertIn("Paid downloads are enabled for verified structures (FEFCO/ECMA-coded) only.", block)
        self.assertEqual(self.en.count("Paid downloads are enabled for verified structures"), 1)

    def test_long_blocks_are_accordions_not_walls(self):
        for summary in ("Simple, fair rules</summary>", "Why “no subscription”?</summary>",
                        "Compare all 4 options at a glance</summary>",
                        "See the clean paid layout — what $5 adds over free</summary>",
                        "Which structures can I buy?"):
            self.assertIn(summary, self.en, summary)
        # the long rule list keeps its original legal wording
        self.assertIn("Always cut a physical dummy first.", self.en)
        self.assertIn("Production template, not a press-ready guarantee.", self.en)
        self.assertIn("We keep a hash, not your design.", self.en)

    def test_no_repeated_auto_renew_or_launch_copy_wall(self):
        # the visible page no longer repeats the long auto-renew sentence per card
        self.assertNotIn("One-time payment. No auto-renewal. $5 Launch Event price", self.en)
        # regional note appears once as the shared footnote (FAQ answers excluded from this count)
        self.assertEqual(self.en.count('id="regionalPricingNote"'), 1)


class HomeDietTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = get("/")
        cls.hero = cls.en.split('<section class="hero hero-wedge">')[1].split("</section>")[0]

    def test_hero_value_line_is_short_and_points_to_the_cta(self):
        # 2026-12-29 "diagnosis free, cure paid" + chairman savings-first hero: $/order · $/month first
        self.assertIn("Enter your product size and the box you ship today. <strong>Free:</strong> your current billable weight, the weight a right-sized box cuts, and your <strong>dollar saving — $ per order and $ per month</strong> at your rate. <strong>The exact right-sized size and its production dieline are one $5 pass.</strong>", self.hero)
        self.assertNotIn("compare billable weight across carriers, and estimate your monthly savings", self.hero)
        # CTA comes right after the value line (before the proof line and the folded proof points)
        self.assertLess(self.hero.index("lede"), self.hero.index("hero-cta"))
        self.assertLess(self.hero.index("hero-cta"), self.hero.index("hero-proof-line"))
        self.assertLess(self.hero.index("hero-proof-line"), self.hero.index("<details class=\"inline-details hero-how\">"))

    def test_calculator_card_is_dieted(self):
        self.assertNotIn("Product + current box → right-sized box and billable-weight difference. Free, no account.", self.hero)
        self.assertIn("<summary>How DIM is calculated</summary>", self.hero)
        self.assertIn("<details class=\"wedge-adv\">", self.hero)
        self.assertIn("Optional: box tare, padding &amp; label weight", self.hero)
        for i in ('id="wTare"', 'id="wPaddingW"', 'id="wTapeW"'):
            self.assertIn(i, self.hero)   # fields kept, just folded
        # the made-up example note is shown once, in the placeholder only
        self.assertEqual(self.hero.count("Example with made-up inputs"), 1)
        self.assertNotIn('class="wedge-example-note"', self.hero)

    def test_price_section_says_it_in_one_line(self):
        self.assertIn("One price list. No login, no subscription.", self.en)
        self.assertNotIn("packaging tools love to lock a $29/month subscription", self.en)


class CatalogDietTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = get("/dielines")
        cls.ko = get("/dielines?lang=ko")

    def test_short_lede_and_folded_full_list(self):
        ns = len(A.VISIBLE_SLUGS)
        nb = ns - 16
        self.assertIn("%d box structures — 16 verified, print-ready · %d Beta preview. Pick one, set your size, fold it in 3D." % (ns, nb), self.en)
        self.assertIn("All %d structure names &amp; codes</summary>" % ns, self.en)
        # the full original list is still in the page (folded), not deleted
        self.assertIn("All %d public box structures = 16 verified sellable structures + %d Beta preview." % (ns, nb), self.en)
        self.assertIn("공개 박스 구조 %d종 — 검증 16종 인쇄용 · Beta 미리보기 %d종." % (ns, nb), self.ko)

    def test_maker_strip_moved_below_the_card_grid(self):
        self.assertLess(self.en.index('id="structGrid"'), self.en.index('class="maker-strip"'))
        self.assertIn("<summary>File formats &amp; cutting machines — maker-ready files</summary>", self.en)
        # chip names survive inside the folded strip (SEO kept)
        for chip in ("Cricut Design Space", "Silhouette Studio", "Glowforge", "Laser cutting", "1:1 true-scale SVG &amp; DXF"):
            self.assertIn(chip, self.en, chip)

    def test_structure_cards_drop_the_usage_sentence(self):
        card = self.en.split('<article class="struct-card" data-cat="ecommerce"')[1].split("</article>")[0]
        self.assertNotIn('class="struct-uses"', card)
        self.assertIn('class="struct-sub"', card)


class CalculatorShareLinkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = get("/static/js/calculator.js")
        cls.css = get("/static/css/app.css")
        cls.page = get("/dim-weight-calculator")
        cls.page_ko = get("/dim-weight-calculator?lang=ko")

    def test_share_button_is_rendered_in_the_result_area(self):
        for needle in ('id="dimShareBtn"', "Copy result link", "결과 링크 복사",
                       "res-share-btn", "res-actions", "res-primary-cta", "PD_RESULT_URL"):
            self.assertIn(needle, self.js, needle)
        for needle in (".res-actions", ".res-primary-cta", ".res-actions .res-share-btn"):
            self.assertIn(needle, self.css, needle)
        # ONE action block right under the savings banner: savings number -> primary CTA
        # (locked: "Unlock optimal box size & 1:1 dieline — $5 one-time"; pass active: generator
        # link) -> Copy result link
        self.assertLess(self.js.index("res-savings"), self.js.index('id="dimActions"'))
        self.assertLess(self.js.index('id="dimActions"'), self.js.index('id="dimUnlockBtn"'))
        self.assertIn('class="btn btn-kraft btn-lg res-primary-cta" id="dimUnlockBtn"', self.js)
        self.assertIn('class="btn btn-kraft btn-lg res-primary-cta" id="dimGenLink"', self.js)
        actions_src = self.js.split("id=\"dimActions\"")[1]
        locked_src = actions_src.split("if (locked) {")[1].split("} else {")[0]
        unlocked_src = actions_src.split("} else {")[1].split("\n    html += '</div>';")[0]
        self.assertLess(locked_src.index('id="dimUnlockBtn"'), locked_src.index("shareBtn"))
        self.assertLess(unlocked_src.index('id="dimGenLink"'), unlocked_src.index("shareBtn"))
        self.assertLess(self.js.index('id="dimShareBtn"'), self.js.index("id=\"dimExportNote\""))
        self.assertIn(".res-primary-cta { flex: 1 1 260px; min-height: 52px;", self.css)

    def test_share_url_carries_every_input_and_restores_it(self):
        for needle in ("function resultParams()", "function resultUrl()", "function applyShareParams()",
                       "function copyResultLink()", "var shareApplied = applyShareParams();",
                       "p.set('L'", "p.set('W'", "p.set('H'", "p.set('unit'", "p.set('weight'", "p.set('wunit'",
                       "p.set('padding'", "p.set('carrier'", "p.set('board'", "p.set('box'",
                       "if (KO) p.set('lang', 'ko')", "if (!shareApplied && !(urlUnit in DIM_MM))",
                       "if (!shareApplied && !(urlWUnit in WEIGHT_G))", "closest('#dimShareBtn')"):
            self.assertIn(needle, self.js, needle)
        # clipboard write with a legacy fallback, toast in both languages
        self.assertIn("navigator.clipboard.writeText", self.js)
        self.assertIn("document.execCommand('copy')", self.js)
        self.assertIn("Result link copied", self.js)

    def test_calculator_page_still_loads_the_script(self):
        self.assertIn("/static/js/calculator.js", self.page)
        self.assertIn("/static/js/calculator.js", self.page_ko)


if __name__ == "__main__":
    unittest.main()
