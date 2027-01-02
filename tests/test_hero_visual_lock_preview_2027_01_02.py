"""2027-01-02 — ParcelDie first-screen imagery, locked result preview, free-scope wording fix.

Guards the three chairman-approved changes:
  1. home first screen shows a real 3D box render + flat 2D dieline (static example images,
     above the fold, CTA stays before them); /ko hero carries the 2D dieline mini tile too;
  2. both DIM results (home wedge + /dim-weight-calculator, EN + KO) show a blurred generic
     2D dieline + 3D box preview right above the $5 unlock button, and the home result adds a
     break-even payback line computed from the visitor's own rate only — the preview renders
     no computed optimal L×W×H, volume or generator link (static template images only);
  3. the Free preview list no longer says the optimal box size is free (home pricing teaser,
     generator free-vs-paid table EN + KO, /dielines note, KO calculator meta + JSON-LD).

Run from products/dieline-mvp:
  python3 -m unittest tests.test_hero_visual_lock_preview_2027_01_02 -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-hero-visual-test-")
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
    return APP.test_client().get(path)


def text(path):
    return get(path).data.decode("utf-8")


class HomeHeroVisualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = text("/")
        cls.hero = cls.html.split('<section class="hero hero-wedge">')[1].split("</section>")[0]
        cls.css = text("/static/css/app.css")

    def test_hero_shows_3d_render_and_flat_2d_dieline(self):
        self.assertIn('id="heroVisual"', self.hero)
        self.assertIn('class="hero-visual"', self.hero)
        # the real 3D engine render (cropped from the existing coffee-kraft mockup) + the flat 2D dieline
        self.assertIn('/static/mockups/hero-mailer-3d.webp', self.hero)
        self.assertIn('src="/thumb2d/mailer-box.svg"', self.hero)
        self.assertEqual(self.hero.count('class="hero-visual-tile"'), 2)
        # honest caption (real engine render, 2D dieline preview — not a stock photo claim)
        self.assertIn('<strong>Real 3D render · 2D dieline preview</strong>', self.hero)
        # both tiles open the mailer-box generator
        self.assertEqual(self.hero.count('href="/dieline/mailer-box"'), 2)

    def test_hero_visual_sits_after_the_cta_and_before_how_it_works(self):
        # order kept from the 2026-12-29 diet: lede < CTA < proof line < visual < How it works
        self.assertLess(self.hero.index("lede"), self.hero.index("hero-cta"))
        self.assertLess(self.hero.index("hero-cta"), self.hero.index("hero-proof-line"))
        self.assertLess(self.hero.index("hero-proof-line"), self.hero.index('id="heroVisual"'))
        self.assertLess(self.hero.index('id="heroVisual"'), self.hero.index('<details class="inline-details hero-how">'))

    def test_hero_images_and_css_exist(self):
        r = get("/static/mockups/hero-mailer-3d.webp")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/webp")
        self.assertGreater(len(r.data), 2000)
        self.assertEqual(get("/thumb2d/mailer-box.svg").status_code, 200)
        for needle in (".hero-visual {", ".hero-visual-tile {", ".hero-visual-cap {", "aspect-ratio: 264 / 168"):
            self.assertIn(needle, self.css, needle)


class KoHeroVisualTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ko = text("/ko")

    def test_ko_hero_includes_flat_2d_dieline_tile_in_korean(self):
        self.assertIn('class="ko-hero-mini-2d"', self.ko)
        self.assertIn('src="/thumb2d/mailer-box.svg"', self.ko)
        self.assertIn('aria-label="메일러 박스 2D 전개도 보기"', self.ko)
        self.assertIn('alt="메일러 박스 2D 전개도 — 빨간 재단선과 파란 접는선"', self.ko)
        self.assertIn("<strong>실제 3D 접기 미리보기 · 2D 전개도</strong>", self.ko)
        # no English-only hero caption and no global $5 on the Korean page
        self.assertNotIn("Real 3D render", self.ko)
        self.assertNotIn("$5", self.ko)

    def test_ko_hero_mini_grid_is_four_tiles(self):
        self.assertIn(".ko-hero-mini { display: grid; grid-template-columns: repeat(4, 1fr);", self.ko)
        block = self.ko.split('<div class="ko-hero-mini">')[1].split("</div>")[0]
        self.assertEqual(block.count("<a "), 4)


class WedgeLockPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = text("/static/js/wedge.js")
        cls.css = text("/static/css/app.css")

    def test_locked_preview_and_payback_render_before_the_unlock_button(self):
        js = self.js
        self.assertIn("function lockPreviewHtml()", js)
        self.assertIn("function paybackHtml(r)", js)
        self.assertIn('id="wedgeLockPreview"', js)
        self.assertIn('class="lock-preview-badge"', js)
        self.assertIn("Exact L×W×H &amp; 1:1 cut lines locked", js)
        self.assertIn('id="wedgePayback"', js)
        # the preview call sits in the locked CTA branch, after the CTA pre-line and before the button
        cta = js[js.index("paid CTA"):js.index("same-box carrier comparison")]
        self.assertIn("if (locked) {\n        html += lockPreviewHtml();\n        html += paybackHtml(r);\n      }", cta)
        self.assertLess(cta.index("html += lockPreviewHtml();"), cta.index('id="wedgeCta"'))
        self.assertLess(cta.index("html += paybackHtml(r);"), cta.index('id="wedgeCta"'))

    def test_preview_uses_static_thumbnails_only_no_answer_fields(self):
        body = self.js[self.js.index("function lockPreviewHtml() {"):self.js.index("function paybackHtml(r) {")]
        # static thumbnail paths for the chosen style; alt is empty (decorative, no text leak)
        self.assertIn("/static/thumbs_pbr/' + slug + '.webp", body)
        self.assertIn("/thumb2d/' + slug + '.svg", body)
        self.assertIn('alt=""', body)
        for forbidden in ("optimal_inside", "optimal_outside", "optimal_volume", "optimal_title", "d.optimal",
                          "cta.href", "/dieline/", "formula", "snug", "r.display"):
            self.assertNotIn(forbidden, body, forbidden)
        # payback is based on the visitor's own rate only (verdict savings + rate_provided + > 0)
        pay = self.js[self.js.index("function paybackHtml(r) {"):self.js.index("function render(r) {")]
        self.assertIn("s.rate_provided", pay)
        self.assertIn("s.est_savings_per_order", pay)
        self.assertIn("based on your rate", pay)
        for forbidden in ("optimal", "snug", "inside", "outside", "dieline"):
            self.assertNotIn(forbidden, pay.lower(), forbidden)

    def test_css_has_lock_preview_and_payback_styles(self):
        for needle in (".lock-preview {", ".lock-preview-tiles {", ".lock-tile {", ".lock-tile img {",
                       ".lock-preview-badge {", ".lock-preview-note {", ".wedge-payback {"):
            self.assertIn(needle, self.css, needle)
        # the preview images are visually blurred (locked) — not the crisp answer
        self.assertIn("filter: blur(3.4px)", self.css)


class CalculatorLockPreviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = text("/static/js/calculator.js")
        cls.css = text("/static/css/app.css")

    def test_locked_preview_sits_between_proof_and_unlock_button(self):
        js = self.js
        self.assertIn("function lockedPreviewHtml()", js)
        self.assertIn('id="dimLockPreview"', js)
        actions = js[js.index('id="dimActions"'):]
        locked = actions.split("if (locked) {", 1)[1]
        # proof -> locked preview -> res-cta (unlock button)
        self.assertIn("html += proofHtml(r);", locked)
        self.assertIn("html += lockedPreviewHtml();", locked)
        self.assertLess(locked.index("html += proofHtml(r);"), locked.index("html += lockedPreviewHtml();"))
        self.assertLess(locked.index("html += lockedPreviewHtml();"), locked.index('<div class="res-cta">'))
        # unlocked branch (pass active) does not get the locked preview
        unlocked = actions.split("} else {", 1)[1]
        self.assertNotIn("lockedPreviewHtml()", unlocked)

    def test_preview_has_english_and_korean_labels(self):
        js = self.js
        self.assertIn("Exact L×W×H &amp; 1:1 cut lines locked", js)
        self.assertIn("정확한 L×W×H · 1:1 칼선 잠금", js)
        self.assertIn("예시 미리보기 — 일반 ", js)
        # no Korean literal hardcodes the global $5 price
        fn = js[js.index("function lockedPreviewHtml() {"):js.index("function payload() {")]
        self.assertNotIn("$5", fn)

    def test_preview_reads_no_answer_fields(self):
        fn = self.js[self.js.index("function lockedPreviewHtml() {"):self.js.index("function payload() {")]
        self.assertIn("els.boxStyle", fn)
        self.assertIn("/static/thumbs_pbr/' + slug + '.webp", fn)
        self.assertIn("/thumb2d/' + slug + '.svg", fn)
        self.assertIn('alt=""', fn)
        for forbidden in ("snug", "optimal", "dimsTxt", "links", "r.", "/dieline/", "inner", "outer", "volume"):
            self.assertNotIn(forbidden, fn, forbidden)


class FreeScopeWordingTests(unittest.TestCase):
    def test_home_free_preview_list_matches_the_paid_boundary(self):
        home = text("/")
        self.assertNotIn("Full DIM weight calculator &amp; optimal box size", home)
        self.assertIn("DIM weight &amp; billable-weight savings calculator (the exact right-sized size + dieline come with a $5 pass)", home)

    def test_generator_free_vs_paid_row_en_and_ko(self):
        en = text("/dieline/mailer-box")
        self.assertNotIn("DIM calculator &amp; box optimizer", en)
        self.assertIn("DIM weight &amp; billable-weight savings calculator (exact right-sized size + dieline: $5 pass)", en)
        ko = text("/dieline/mailer-box?lang=ko")
        self.assertNotIn("부피무게(DIM) 계산기 & 박스 최적화", ko)
        self.assertIn("부피무게(DIM) 계산기 &amp; 과금 무게 절감 (정확한 최적 치수 + 도면: $4 (VAT 포함) 이용권)", ko)

    def test_catalog_dim_note_states_the_real_free_result(self):
        html = text("/dielines")
        self.assertNotIn("it recommends the inner size, then hands your numbers straight to the right generator", html)
        self.assertIn("the $5 pass reveals the exact right-sized size and opens it pre-filled in the right generator", html)

    def test_ko_calculator_meta_and_jsonld_keep_the_paid_boundary(self):
        ko = text("/dim-weight-calculator?lang=ko")
        self.assertNotIn("과금 무게를 줄이는 가장 작은 박스 크기를 찾고", ko)
        self.assertIn("현재 과금 무게·줄일 수 있는 무게·절감액을 무료로 확인하세요. 정확한 최적 박스 치수와 1:1 도면은 $4 (VAT 포함) 1회권으로 열립니다.", ko)
        en = text("/dim-weight-calculator")
        self.assertNotIn("Find the smallest box that cuts your billable weight", en)
        self.assertIn("the exact right-sized size and its 1:1 dieline come with a one-time $5 pass", en)


if __name__ == "__main__":
    unittest.main()
