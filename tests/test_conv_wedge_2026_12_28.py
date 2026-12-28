"""Conversion wedge + clean paid-file preview + expanded /llms.txt (2026-12-28).

From the 49-competitor benchmark Top 1 & 3 items for ParcelDie:
  1. Right above the $5 buy/export buttons on verified structure pages and on /pricing:
     a 3-line "what $5 adds over free" comparison + a 3-line reassurance block.
  2. Next to it, ONE low-resolution preview of the clean (watermark-free) paid layout for the
     Mailer Box 200 x 150 x 50 mm E-flute preset — a raster preview only; the production vector
     download stays locked (no <a download> / no vector endpoint for the clean preset).
  3. /llms.txt expanded from ~7.1 KB to a full guide: all 29 structure URLs with their
     FEFCO/ECMA codes, the 16 verified sellable vs 13 Beta preview-only split (2026-12-28 wave), the 11 /blog posts,
     /dim-weight-calculator and the exact $5 Single Dieline Pass rules.

Legal guard: no exaggerated claims (no "guaranteed"/"certified"), no forbidden strings
("$19", "normally $7", "100+", "102"), honesty line "Always cut a physical dummy before a
production run." kept, $5 = ONE design + 2027-01-24 UTC stated, EN stays English, KO uses $4.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_conv_wedge_2026_12_28 -v
"""
import io
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-conv-wedge-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import blog_posts as blog  # noqa: E402

APP = A.app
APP.config["TESTING"] = True
SITE = "https://parceldie.com"
SAMPLE_PATH = "/static/samples/paid-sample-mailer-box-200x150x50-preview.webp"
BLOG_SLUGS = [
    "dimensional-weight-calculator-right-size-box",
    "mailer-box-1-inch-too-big-ceiling-rounding",
    "ups-vs-fedex-vs-usps-dimensional-weight-same-box",
    "right-size-amazon-fba-box-product-size-cushion",
    "mailer-box-outside-dimensions-double-wall-dim-weight",
    "how-to-stop-paying-for-air-in-shipping-boxes",
    "fedex-dim-divisor-calculation-examples-ecommerce",
    "ups-retail-vs-daily-rate-dim-divisor-139-vs-166",
    "ecommerce-box-sizing-guide-right-size-shopify-amazon",
    "cosmetic-serum-dropper-box-dieline-guide",
    "bakery-window-cookie-treat-box-dieline-guide",
]
FORBIDDEN = ("$19", "normally $7", "100+", "102", "guaranteed", "certified")


def get(path):
    """Fresh client per call: a ?lang=ko request stores pd_lang=ko for 30 days."""
    return APP.test_client().get(path)


def text(path):
    r = get(path)
    assert r.status_code == 200, (path, r.status_code)
    return r.get_data(as_text=True)


def wedge_block(html):
    assert 'id="convWedge"' in html, "convWedge missing"
    start = html.index('id="convWedge"')
    end = html.index("<!-- /convWedge -->", start)
    return html[start:end]


class PricingWedgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = text("/pricing")
        cls.ko = text("/pricing?lang=ko")
        cls.en_w = wedge_block(cls.en)
        cls.ko_w = wedge_block(cls.ko)

    def test_pricing_has_wedge_once_below_the_tier_grid_and_single_buy_button(self):
        # 2026-12-29 UX diet: on /pricing the wedge moved from above the price cards into a
        # collapsed <details> BELOW the tier grid, so the $5 card + Buy button own the first screen.
        self.assertEqual(self.en.count('id="convWedge"'), 1)
        self.assertEqual(self.ko.count('id="convWedge"'), 1)
        self.assertLess(self.en.index('class="tier-grid tier-grid-4"'), self.en.index('id="convWedge"'))
        self.assertLess(self.en.index('data-tier="single"'), self.en.index('id="convWedge"'))
        self.assertLess(self.ko.index('class="tier-grid tier-grid-4"'), self.ko.index('id="convWedge"'))
        self.assertLess(self.ko.index('data-tier="single"'), self.ko.index('id="convWedge"'))
        for html in (self.en, self.ko):
            details = html.index('id="pricingWedge"')
            self.assertLess(details, html.index('id="convWedge"'))
            self.assertIn('<summary>', html[details:html.index('id="convWedge"')])

    def test_en_wedge_three_line_comparison_and_reassurance(self):
        for needle in (
            "$5 Single Dieline Pass", "one design, one-time",
            "16 verified FEFCO/ECMA-coded designs", "13 Beta preview-only excluded from paid pass",
            "±1 mm tolerance", "grain direction", "CUT / CREASE / GLUE layers", "PDF · SVG · DXF · AI",
            "A4 tiled print", "exact DIM-matched outer box dimensions",
            "No subscription / no auto-renewal", "Commercial use included",
            "$5 launch pass for one design until 2027-01-24 UTC",
            "Always cut a physical dummy before a production run.",
        ):
            self.assertIn(needle, self.en_w, needle)

    def test_ko_wedge_is_korean_uses_actual_kr_price_and_never_quotes_5(self):
        for needle in (
            "무료와 무엇이 다른가", "단건 칼선 1회권", "디자인 1개, 1회 결제",
            "검증된 FEFCO/ECMA 코드 구조 16종", "Beta 미리보기 전용 13종은 유료 이용권에서 제외",
            "±1 mm 공차", "결 방향", "CUT / CREASE / GLUE 레이어", "PDF · SVG · DXF · AI",
            "A4 분할 인쇄", "DIM 최적 외형 치수와 같은 치수",
            "구독·자동 갱신 없음", "상업용 이용 포함", "2027-01-24 UTC",
            "양산 발주 전에 반드시 실제 보드로 가접기 더미를 먼저 접어 보세요.",
        ):
            self.assertIn(needle, self.ko_w, needle)
        self.assertNotIn("$5", self.ko_w)
        self.assertIn("$4", self.ko_w)
        # 2026-12-28: ko_price_display already carries "(VAT 포함)" — the fine print must not
        # repeat it ("$4 (VAT 포함) VAT 포함").
        self.assertNotIn("VAT 포함)", self.ko_w.replace("$4 (VAT 포함)", ""))
        self.assertIn("(한국 $4 (VAT 포함))", self.ko_w)

    def test_no_forbidden_or_exaggerated_words_in_wedge(self):
        for block, path in ((self.en_w, "/pricing"), (self.ko_w, "/pricing?lang=ko")):
            low = block.lower()
            for bad in FORBIDDEN:
                self.assertNotIn(bad.lower(), low, (path, bad))

    def test_clean_paid_sample_preview_image_markup(self):
        for block, label in ((self.en_w, "en"), (self.ko_w, "ko")):
            self.assertIn("Example clean layout preview (low-res)", block, label)
            self.assertIn(SAMPLE_PATH, block, label)
            # an image only — never a link / download control to the clean sample or a vector file
            self.assertIn("<img", block, label)
            fig = block[block.index("<figure"):]
            self.assertNotIn("<a", fig, label)
            self.assertNotIn("href=", fig, label)
            self.assertNotIn("download=", fig, label)

    def test_sample_preview_asset_is_low_res_raster_webp(self):
        r = get(SAMPLE_PATH)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/webp")
        from PIL import Image
        img = Image.open(io.BytesIO(r.data))
        self.assertEqual(img.format, "WEBP")
        self.assertLessEqual(img.width, 1000)   # low-res preview only, not a production file
        self.assertGreaterEqual(img.width, 600)
        self.assertLess(len(r.data), 120000)    # small web image
        # generator script kept in the repo for reproducibility
        self.assertTrue(os.path.exists(os.path.join(ROOT, "scripts", "make_conv_preview.py")))


class StructurePageWedgeTests(unittest.TestCase):
    def test_verified_structure_page_has_wedge_right_above_paid_buttons(self):
        for path in ("/dieline/mailer-box", "/template/mailer-classic-200"):
            html = text(path)
            blk = wedge_block(html)
            self.assertEqual(html.count('id="convWedge"'), 1, path)
            free_share = html.index('id="btnShare3d"')
            wedge = html.index('id="convWedge"')
            paid_svg = html.index('data-export="svg"')
            paid_dxf = html.index('data-export="dxf"')
            self.assertLess(free_share, wedge, path)   # free buttons, then wedge, then paid buttons
            self.assertLess(wedge, paid_svg, path)
            self.assertLess(paid_svg, paid_dxf, path)
            for needle in ("16 verified FEFCO/ECMA-coded designs", "±1 mm tolerance",
                           "No subscription / no auto-renewal", "Commercial use included",
                           "$5 launch pass for one design until 2027-01-24 UTC",
                           "Example clean layout preview (low-res)"):
                self.assertIn(needle, blk, (path, needle))
            # the structure page still shows the plain paid export buttons after the wedge
            self.assertIn('data-export="pdf"', html)
            self.assertIn('data-export="ai"', html)

    def test_ko_structure_page_wedge_is_korean(self):
        html = text("/dieline/mailer-box?lang=ko")
        blk = wedge_block(html)
        for needle in ("무료와 무엇이 다른가", "단건 칼선 1회권", "구독·자동 갱신 없음", "상업용 이용 포함"):
            self.assertIn(needle, blk, needle)
        self.assertNotIn("$5", blk)
        self.assertIn("$4", blk)

    def test_beta_structure_page_has_no_paid_wedge(self):
        beta = [s for s in A._structures_public() if not s.get("sellable")]
        self.assertTrue(beta)
        slug = beta[0]["slug"]
        html = text("/dieline/%s" % slug)
        self.assertNotIn('id="convWedge"', html)
        self.assertNotIn("paid-sample-mailer-box", html)
        self.assertIn("disabled", html)

    def test_all_verified_structures_and_no_beta_show_the_wedge(self):
        verified = [s["slug"] for s in A._structures_public() if s.get("sellable")]
        beta = [s["slug"] for s in A._structures_public() if not s.get("sellable")]
        self.assertEqual((len(verified), len(beta)), (16, 13))
        for slug in verified:
            self.assertIn('id="convWedge"', text("/dieline/%s" % slug), slug)
        for slug in beta:
            self.assertNotIn('id="convWedge"', text("/dieline/%s" % slug), slug)


class LlmsTxtExpandedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        r = get("/llms.txt")
        cls.r = r
        cls.txt = r.data.decode("utf-8")

    def test_llms_txt_grew_with_all_28_structure_urls_and_codes(self):
        self.assertEqual(self.r.status_code, 200)
        self.assertGreater(len(self.txt.encode("utf-8")), 12000)   # was ~7,091 bytes
        vis = A._structures_public()
        self.assertEqual(len(vis), 29)
        for s in vis:
            url = "%s/dieline/%s" % (SITE, s["slug"])
            self.assertIn(url, self.txt, s["slug"])
            # the code appears on the same line as the structure link
            line = [ln for ln in self.txt.splitlines() if url in ln][0]
            self.assertIn(s["code"], line, s["slug"])
            if s.get("sellable"):
                self.assertIn("verified sellable", line, s["slug"])
            else:
                self.assertIn("Beta preview only", line, s["slug"])
                self.assertIn("excluded from the paid pass", line, s["slug"])

    def test_llms_txt_verified_beta_split_and_rules(self):
        for needle in (
            "Public box structures: 29 (16 verified sellable + 13 Beta preview).",
            "## Box structures — all 29 public (16 verified sellable + 13 Beta preview)",
            "### Verified sellable (16)",
            "### Beta preview-only (13)",
            "## $5 Single Dieline Pass — exact rules",
            "ONE design (one structure at one size and board setting)",
            "Available only on the 16 verified FEFCO/ECMA-coded structures",
            "13 Beta preview-only structures are excluded from paid passes",
            "24 January 2027 (UTC)",
            "regional discount is applied automatically at checkout by billing country",
            "no subscription, no auto-renewal",
            "commercial use is included",
            "14-day file-defect guarantee",
            "±1 mm tolerance",
            "Always cut a physical dummy before a production run.",
        ):
            self.assertIn(needle, self.txt, needle)

    def test_llms_txt_lists_all_11_guides_and_calculator(self):
        self.assertIn("%s/dim-weight-calculator" % SITE, self.txt)
        self.assertIn("%s/blog" % SITE, self.txt)
        self.assertEqual(len(blog.POSTS), 11)
        for slug in BLOG_SLUGS:
            self.assertIn("%s/blog/%s" % (SITE, slug), self.txt, slug)

    def test_llms_txt_no_forbidden_strings_and_every_link_resolves(self):
        low = self.txt.lower()
        for bad in FORBIDDEN:
            self.assertNotIn(bad.lower(), low, bad)
        links = re.findall(r"\]\((https://parceldie\.com[^)]*)\)", self.txt)
        self.assertTrue(links)
        for url in sorted(set(links)):
            path = url[len(SITE):] or "/"
            resp = get(path)
            self.assertIn(resp.status_code, (200, 301), (path, resp.status_code))


if __name__ == "__main__":
    unittest.main()
