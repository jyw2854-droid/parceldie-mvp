"""ParcelDie DIM SEO blog (2026-12-28) — 9 guides published at /blog and /blog/<slug>.

Source drafts: products/distribution-sprint-2026-12-26/PARCELDIE_DIM_SEO_5_POSTS.md
(guides 1–5), products/marketing-content-2026-12-28/SEO_DRAFTS_2_LEGAL_VERIFIED.md
(guides 6–7) and products/marketing-content-2026-12-28/SEO_DRAFTS_8_9_LEGAL_VERIFIED.md
(guides 8–9) — legal + number pre-check PASS.

Verifies:
  * /blog and all 9 article routes return 200 and contain the calculator UTM link
  * no forbidden stale pricing strings (102 / 100+ / normally $7) anywhere in the new pages
  * 2026 divisor + rounding rules, disclaimer, "made-up inputs" labels (and the mailer
    double-wall formula outer_L = cavity_L + 2 × (2t + 2.5t) where the guide uses it) appear
  * meta description, canonical, OpenGraph, Article / BreadcrumbList / FAQPage JSON-LD
  * visible FAQ questions == FAQPage JSON-LD questions
  * /blog is English-only even with the pd_lang=ko cookie (no Korean chrome, cookie untouched)
  * /blog + 9 article URLs are in sitemap.xml; the calculator page and footer link to /blog
  * worked-example numbers match the calculator code (dieline/dimweight.py · production_spec.py)
  * guides 6–7 (how-to-stop-paying-for-air / fedex-dim-divisor-calculation-examples) carry
    the verified legal text: non-affiliation trademark notice, $5 Single Dieline Pass, physical
    dummy warning, and the worked numbers 512÷139 = 3.68 → 4 lb, 72÷139 = 0.52 → 1 lb,
    1,680÷139 = 12.09 → 13 lb, 216÷139 = 1.55 → 5 lb actual
  * guides 8–9 (ups-retail-vs-daily-rate-dim-divisor-139-vs-166 / ecommerce-box-sizing-guide-
    right-size-shopify-amazon) carry the verified numbers 1,050÷166 = 6.33 → 7 lb,
    1,050÷139 = 7.55 → 8 lb, 1,144÷139 = 8.23 → 9 lb, 1,001÷139 = 7.20 → 8 lb,
    858÷139 = 6.17 → 7 lb, 495÷139 = 3.56 → 4 lb, 495÷166 = 2.98 → 3 lb and the legal text
    (non-affiliation trademark notice incl. Shopify/Amazon, $5 one-time pass, dummy warning).
"""
import html as html_mod
import json
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-blog-test-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "blog.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "patandmat2854@gmail.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import blog_posts as blog  # noqa: E402
from dieline import dimweight as dw  # noqa: E402
from dieline import production_spec as spec  # noqa: E402

APP = A.app
APP.config["TESTING"] = True
SITE = "https://parceldie.com"

SLUGS = [
    "dimensional-weight-calculator-right-size-box",
    "mailer-box-1-inch-too-big-ceiling-rounding",
    "ups-vs-fedex-vs-usps-dimensional-weight-same-box",
    "right-size-amazon-fba-box-product-size-cushion",
    "mailer-box-outside-dimensions-double-wall-dim-weight",
    "how-to-stop-paying-for-air-in-shipping-boxes",
    "fedex-dim-divisor-calculation-examples-ecommerce",
    "ups-retail-vs-daily-rate-dim-divisor-139-vs-166",
    "ecommerce-box-sizing-guide-right-size-shopify-amazon",
]
UTM_URL = ("https://parceldie.com/dim-weight-calculator"
           "?utm_source=blog&utm_medium=seo&utm_campaign=dim-wedge")
UTM_HTML = UTM_URL.replace("&", "&amp;")
DISCLAIMER = ("Estimates use the published 2026 carrier divisor and rounding rules shown with each "
              "result. Your actual rate depends on your carrier contract, zone and service. "
              "The carrier's own rate guide always wins.")
FORMULA = "outer_L = cavity_L + 2 × (2t + 2.5t)"
NEW_SLUGS = (
    "how-to-stop-paying-for-air-in-shipping-boxes",
    "fedex-dim-divisor-calculation-examples-ecommerce",
)
# Guides 6–9 use the legal-verified draft's own wording (and Guides 8–9 carry their own
# non-affiliation notice naming the carriers they compare).
DRAFT_WORDED_SLUGS = NEW_SLUGS + (
    "ups-retail-vs-daily-rate-dim-divisor-139-vs-166",
    "ecommerce-box-sizing-guide-right-size-shopify-amazon",
)


def _jsonld(html):
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>',
                                               html, re.S)]


def _meta_desc(html):
    return html_mod.unescape(html.split('<meta name="description" content="')[1].split('">')[0])


def _title(html):
    return html_mod.unescape(html.split("<title>")[1].split("</title>")[0])


def _strip_asset_hash(html):
    return re.sub(r"\?v=[0-9a-fA-F]+", "?v=HASH", html)


class BlogRouteTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.index = cls.c.get("/blog").data.decode()
        cls.pages = {}
        for slug in SLUGS:
            r = cls.c.get("/blog/%s" % slug)
            assert r.status_code == 200, (slug, r.status_code)
            cls.pages[slug] = r.data.decode()

    def test_slugs_match_the_draft(self):
        self.assertEqual(list(blog.SLUGS), SLUGS)

    def test_index_and_all_nine_articles_render(self):
        self.assertIn("<h1>DIM weight &amp; right-sized box guides</h1>", self.index)
        for slug in SLUGS:
            with self.subTest(slug=slug):
                self.assertIn('<html lang="en">', self.pages[slug])
                self.assertIn('href="/blog/%s"' % slug, self.index)
                self.assertIn('href="/blog"', self.pages[slug])

    def test_unknown_slug_is_404(self):
        self.assertEqual(self.c.get("/blog/no-such-guide").status_code, 404)

    def test_every_article_has_the_utm_calculator_link(self):
        self.assertGreaterEqual(self.index.count(UTM_HTML), 1)
        for slug in SLUGS:
            with self.subTest(slug=slug):
                html = self.pages[slug]
                # top CTA (post 1 / post 5 inline) + shared CTA box after the FAQ
                self.assertGreaterEqual(html.count(UTM_HTML), 2)
                self.assertIn('href="%s"' % UTM_HTML, html)

    def test_no_forbidden_stale_strings_on_any_new_page(self):
        for name, html in [("index", self.index)] + list(self.pages.items()):
            with self.subTest(page=name):
                clean = _strip_asset_hash(html)
                self.assertNotIn("102", clean)
                self.assertNotIn("100+", clean)
                self.assertNotIn("normally $7", clean)

    def test_disclaimer_made_up_input_labels_and_formula_per_article(self):
        for slug in SLUGS:
            with self.subTest(slug=slug):
                html = html_mod.unescape(self.pages[slug])
                self.assertIn(DISCLAIMER, html)
                if slug in DRAFT_WORDED_SLUGS:
                    # guides 6–9 label their examples in the verified draft's own wording
                    need = {SLUGS[5]: 2, SLUGS[6]: 1, SLUGS[7]: 2, SLUGS[8]: 1}[slug]
                    self.assertGreaterEqual(html.count("made-up inputs"), need)
                    self.assertIn("trademarks of their respective owners", html)
                    self.assertIn("not affiliated with, endorsed by, or sponsored by any", html)
                else:
                    self.assertIn("Example with made-up inputs", html)
                    self.assertGreaterEqual(html.count("Example with made-up inputs"), 2)
                    self.assertIn(FORMULA, html)

    def test_2026_divisor_and_rounding_rules_in_every_article(self):
        # Each article carries the 2026 divisor + rounding rules its examples run on (draft self-check):
        # post 1 full table · post 2 139/166 + ceil · post 3 six-profile table · post 4 FBA 139 /
        # no rounding / 1 lb · post 5 139 + 5,000 cm³/kg + ceil · post 6 the 3-line DIM/packing
        # rules (139, 166, 1,728 in³, 1 lb / 0.5 kg) · post 7 FedEx 139 + 166 + inch/lb rounding.
        common = ("139", "divisor", "rounded up")
        per_post = {
            SLUGS[0]: ("166", "1,728", "5,000 cm³/kg", "12 Jul 2026", "0.5 kg", "1 lb for UPS/FedEx/USPS/FBA",
                       "no dimension rounding"),
            SLUGS[1]: ("166", "1,728", "1 lb", "0.5 kg", "rounds each side up", "no dimension rounding"),
            SLUGS[2]: ("166", "1,728", "5,000 cm³/kg", "12 July 2026", "0.5 kg", "6,000 cm³/kg",
                       "no dimension rounding"),
            SLUGS[3]: ("rounded up to the next whole lb", "1 lb", "round each side up", "0.5 in",
                       "no dimension rounding"),
            SLUGS[4]: ("5,000 cm³/kg", "next whole inch", "0.5 kg", "round each side up", "no dimension rounding"),
            SLUGS[5]: ("166", "1,728 in³ / 1 ft³", "0.5 kg", "1 lb steps for UPS, FedEx, USPS and Amazon FBA",
                       "up to the next whole inch", "do not round dimensions"),
            SLUGS[6]: ("166", "up to the next whole inch", "next whole pound", "rounded up to the next whole pound",
                       "greater of actual weight and DIM weight", "12.09", "1.55"),
            SLUGS[7]: ("166", "up to the next whole inch", "next whole pound", "rounded up", "1 lb steps",
                       "greater of actual weight", "6.33", "7.55"),
            SLUGS[8]: ("166", "1,728 in³", "up to the next whole inch", "rounded up", "next whole pound",
                       "do not round dimensions", "1 ft³", "3.56", "2.98"),
        }
        for slug in SLUGS:
            with self.subTest(slug=slug):
                low = self.pages[slug].lower()
                for needle in common + per_post[slug]:
                    self.assertIn(needle.lower(), low, (slug, needle))

    def test_sources_listed_on_every_article(self):
        for slug in SLUGS:
            with self.subTest(slug=slug):
                html = self.pages[slug]
                for href in ("ups.com", "fedex.com", "pe.usps.com/text/dmm300/123.htm",
                             "dhl.com", "sellercentral.amazon.com"):
                    self.assertIn(href, html, (slug, href))

    def test_verified_structure_and_related_links(self):
        for slug in SLUGS:
            with self.subTest(slug=slug):
                html = self.pages[slug]
                self.assertIn('href="/dieline/mailer-box"', html)
                self.assertIn('href="/dieline/rsc-shipping-box"', html)
                post = blog.get_post(slug)
                for rel in post["related"]:
                    self.assertIn(rel, SLUGS)
                    self.assertIn('href="/blog/%s"' % rel, html)
                # every internal /blog/ link points to a real article
                for link in set(re.findall(r'href="/blog/([a-z0-9-]+)"', html)):
                    self.assertIn(link, SLUGS, (slug, link))


class BlogSeoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.index = cls.c.get("/blog").data.decode()
        cls.pages = {s: cls.c.get("/blog/%s" % s).data.decode() for s in SLUGS}

    def test_meta_canonical_and_open_graph_per_article(self):
        for slug in SLUGS:
            with self.subTest(slug=slug):
                post = blog.get_post(slug)
                html = self.pages[slug]
                canonical = "%s/blog/%s" % (SITE, slug)
                self.assertEqual(_title(html), post["meta_title"])
                self.assertEqual(_meta_desc(html), post["meta_desc"])
                self.assertIn('<link rel="canonical" href="%s">' % canonical, html)
                self.assertIn('<meta property="og:type" content="article">', html)
                self.assertIn('<meta property="og:title" content="%s">'
                              % html_mod.escape(post["meta_title"], quote=True), html)
                self.assertIn('<meta property="og:url" content="%s">' % canonical, html)
                self.assertIn('<meta property="og:site_name" content="ParcelDie">', html)
                self.assertIn('<h1>%s</h1>' % post["title"].replace("&", "&amp;"), html)

    def test_article_breadcrumb_and_faq_jsonld(self):
        for slug in SLUGS:
            with self.subTest(slug=slug):
                post = blog.get_post(slug)
                blocks = _jsonld(self.pages[slug])
                types = [b.get("@type") for b in blocks]
                self.assertEqual(types, ["Article", "BreadcrumbList", "FAQPage"])
                art, bc, faq = blocks
                canonical = "%s/blog/%s" % (SITE, slug)
                self.assertEqual(art["headline"], post["title"])
                self.assertEqual(art["description"], post["meta_desc"])
                self.assertEqual(art["mainEntityOfPage"]["@id"], canonical)
                self.assertEqual(art["datePublished"], "2026-12-28")
                self.assertEqual(art["inLanguage"], "en")
                items = bc["itemListElement"]
                self.assertEqual([i["position"] for i in items], [1, 2, 3])
                self.assertEqual(items[1]["item"], SITE + "/blog")
                self.assertEqual(items[2]["item"], canonical)
                self.assertEqual(items[2]["name"], post["title"])
                self.assertGreaterEqual(len(faq["mainEntity"]), 4)
                # every JSON-LD FAQ question is visibly rendered as an FAQ <summary>
                visible = [html_mod.unescape(s) for s in
                           re.findall(r"<summary>(.*?)</summary>", self.pages[slug], re.S)]
                for q in faq["mainEntity"]:
                    self.assertIn(q["name"], visible)
                    self.assertIn(html_mod.escape(q["acceptedAnswer"]["text"], quote=False), self.pages[slug])

    def test_index_jsonld(self):
        blocks = _jsonld(self.index)
        self.assertEqual([b.get("@type") for b in blocks], ["Blog", "BreadcrumbList"])
        blog_ld = blocks[0]
        self.assertEqual(blog_ld["url"], SITE + "/blog")
        self.assertEqual(len(blog_ld["blogPost"]), 9)
        self.assertEqual([p["url"] for p in blog_ld["blogPost"]],
                         ["%s/blog/%s" % (SITE, s) for s in SLUGS])
        self.assertIn('<link rel="canonical" href="%s/blog">' % SITE, self.index)
        self.assertIn('<meta property="og:type" content="website">', self.index)

    def test_blog_stays_english_under_pd_lang_ko_cookie(self):
        c = APP.test_client()
        c.set_cookie("pd_lang", "ko")
        for path in ("/blog", "/blog/%s" % SLUGS[0], "/blog?lang=ko"):
            with self.subTest(path=path):
                r = c.get(path)
                html = r.data.decode()
                self.assertEqual(r.status_code, 200)
                self.assertIn('<html lang="en">', html)
                self.assertNotIn("본문으로 건너뛰기", html)        # no Korean chrome
                self.assertIn('<a class="lang-switch" href="/ko"', html)
                self.assertNotIn("Set-Cookie", r.headers)
        # the cookie is untouched: other pages still open in Korean for that visitor
        ko_calc = c.get("/dim-weight-calculator").data.decode()
        self.assertIn('<html lang="ko">', ko_calc)
        # an English visitor is unaffected (no cookie written on /blog)
        fresh = APP.test_client()
        r = fresh.get("/blog")
        self.assertNotIn("Set-Cookie", r.headers)


class BlogPlumbingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.sitemap = cls.c.get("/sitemap.xml").data.decode()
        cls.calc = cls.c.get("/dim-weight-calculator").data.decode()
        cls.home = cls.c.get("/").data.decode()
        cls.ko = cls.c.get("/ko").data.decode()
        cls.ko_calc = cls.c.get("/dim-weight-calculator?lang=ko").data.decode()

    def test_sitemap_lists_blog_and_all_nine_articles(self):
        root = ET.fromstring(self.sitemap)
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        locs = [e.text for e in root.findall("sm:url/sm:loc", ns)]
        self.assertEqual(len(locs), len(set(locs)))
        self.assertIn(SITE + "/blog", locs)
        for slug in SLUGS:
            self.assertIn("%s/blog/%s" % (SITE, slug), locs)

    def test_calculator_page_links_blog_and_guides_without_touching_the_hero(self):
        self.assertIn('href="/blog"', self.calc)
        for slug in SLUGS:
            self.assertIn('href="/blog/%s"' % slug, self.calc)
        # the teaser sits below the calculator card, not in the hero section
        self.assertLess(self.calc.index('class="calc-card"'), self.calc.index('id="guides"'))
        # Korean calculator page keeps the teaser as English guides, no broken mix
        self.assertIn("부피무게·박스 크기 가이드 9편", self.ko_calc)
        self.assertIn("Read guide (EN)", self.ko_calc)

    def test_footer_links_to_blog_on_en_and_ko(self):
        self.assertIn('href="/blog"', self.home)
        self.assertIn("DIM weight &amp; box sizing guides", self.home)
        self.assertIn('href="/blog"', self.ko)
        self.assertIn("부피무게 가이드 (English)", self.ko)


class BlogWorkedExampleAccuracyTests(unittest.TestCase):
    """The worked-example numbers in the articles must match the calculator code."""

    def test_post6_stop_paying_for_air_numbers(self):
        # 8 × 8 × 8 in = 512 in³; 512 ÷ 139 = 3.68 → 4 lb (UPS Daily / FedEx, ceil inch)
        ups = dw.carrier_profile("ups_daily")
        big = dw.dim_core({"L": 8 * 25.4, "W": 8 * 25.4, "H": 8 * 25.4}, 453.6, ups)
        self.assertEqual(big["volumes"]["carrier_rounded"]["value"], 512.0)
        self.assertEqual((big["dim_raw"], big["dim_weight"]), (3.68, 4.0))
        small = dw.dim_core({"L": 6 * 25.4, "W": 4 * 25.4, "H": 3 * 25.4}, 453.6, ups)
        self.assertEqual(small["volumes"]["carrier_rounded"]["value"], 72.0)
        self.assertEqual((small["dim_raw"], small["dim_weight"]), (0.52, 1.0))
        html = APP.test_client().get("/blog/%s" % SLUGS[5]).data.decode()
        for needle in ("8 × 8 × 8 in = 512 in³", "512 ÷ 139 = 3.68, rounded up to 4 lb DIM",
                       "6 × 4 × 3 in = 72 in³", "72 ÷ 139 = 0.52, rounded up to 1 lb DIM",
                       "1,728 in³ / 1 ft³", "3.4 lb is billed at the 4 lb rate",
                       "28 box structures", "14 verified FEFCO/ECMA-coded designs",
                       "14 Beta preview-only structures", "$5 Launch Event one-time payment for one design",
                       "24 January 2027 (UTC)", "Always cut a physical dummy on your production board"):
            self.assertIn(needle, html, needle)

    def test_post7_fedex_dim_divisor_examples_numbers(self):
        fedex = dw.carrier_profile("fedex")
        self.assertEqual(fedex["divisor"], 139.0)
        self.assertEqual(fedex["dim_round"], "ceil_in")
        a = dw.dim_core({"L": 14 * 25.4, "W": 12 * 25.4, "H": 10 * 25.4}, 1.5 * 453.59237, fedex)
        self.assertEqual(a["volumes"]["carrier_rounded"]["value"], 1680.0)
        self.assertAlmostEqual(a["dim_raw"], 12.09, places=2)
        self.assertEqual(a["dim_weight"], 13.0)
        self.assertEqual(dw.calc_box({"L": 14 * 25.4, "W": 12 * 25.4, "H": 10 * 25.4},
                                     1.5 * 453.59237, "fedex", "imperial")["billable_lb"], 13.0)
        b = dw.dim_core({"L": 6 * 25.4, "W": 6 * 25.4, "H": 6 * 25.4}, 4.2 * 453.59237, fedex)
        self.assertEqual(b["volumes"]["carrier_rounded"]["value"], 216.0)
        self.assertAlmostEqual(b["dim_raw"], 1.55, places=2)
        self.assertEqual(b["dim_weight"], 2.0)
        self.assertEqual(dw.calc_box({"L": 6 * 25.4, "W": 6 * 25.4, "H": 6 * 25.4},
                                     4.2 * 453.59237, "fedex", "imperial")["billable_lb"], 5.0)
        html = APP.test_client().get("/blog/%s" % SLUGS[6]).data.decode()
        for needle in ("1,680 cubic inches", "1,680 ÷ 139 = 12.09 lbs (12.086 before rounding)",
                       "216 cubic inches", "216 ÷ 139 = 1.55 lbs (1.554 before rounding)",
                       "<strong>13 lbs</strong>", "<strong>5 lbs</strong>", "14” x 12” x 10”", "6” x 6” x 6”",
                       "UPS Retail counter rates use 166", "$5 (Launch Event price for purchases completed through 24 January 2027, UTC",
                       "28 box structures", "no subscriptions or recurring fees",
                       "Always cut a physical dummy on your production board"):
            self.assertIn(needle, html, needle)

    def test_post1_default_payload_numbers(self):
        r = dw.calculate_savings(dict(dw.WEDGE_DEFAULT_PAYLOAD))
        html = APP.test_client().get("/blog/%s" % SLUGS[0]).data.decode()
        opt, cur = r["optimal"], r["current"]
        self.assertEqual((opt["outside_mm"]["L"], opt["outside_mm"]["W"], opt["outside_mm"]["H"]),
                         (204.0, 142.7, 79.2))
        self.assertEqual(opt["outside_text"], "8.03 × 5.62 × 3.12 in")
        self.assertEqual((cur["volume"], cur["dim_raw"], cur["dim_weight"]), (400, 2.88, 3.0))
        self.assertEqual((opt["volume"], opt["dim_raw"], opt["dim_weight"]), (216, 1.55, 2.0))
        self.assertEqual((cur["actual_weight"], opt["actual_weight"]), (1.3, 1.03))
        for needle in ("8.03 × 5.62 × 3.12 in", "204.0 × 142.7 × 79.2 mm",
                       "400 ÷ 139 = 2.88 → <strong>3 lb</strong>",
                       "216 ÷ 139 = 1.55 → <strong>2 lb</strong>", "1.30 lb", "1.03 lb",
                       "33.3%", "$2.00 per order", "$1,000/month"):
            self.assertIn(needle, html, needle)

    def test_post4_fba_worked_example_numbers(self):
        payload = {"unit": "in", "product": {"L": 8, "W": 6, "H": 2, "unit": "in"},
                   "weight": {"value": 0.6, "unit": "lb"}, "current_box": {"L": 12, "W": 9, "H": 4},
                   "divisor_preset": "us_domestic", "clearance_in": 0.5, "box_style": "mailer-box",
                   "monthly_shipments": 1000, "rate_per_unit": 1.90}
        r = dw.calculate_savings(payload)
        opt = r["optimal"]
        self.assertEqual(opt["inside"], {"L": 9.0, "W": 7.0, "H": 3.0})
        self.assertEqual((opt["outside_mm"]["L"], opt["outside_mm"]["W"], opt["outside_mm"]["H"]),
                         (242.1, 180.8, 79.2))
        self.assertEqual(opt["outside_text"], "9.53 × 7.12 × 3.12 in")
        tare_cur = r["box_tare"]["current"]["grams"]
        tare_opt = r["box_tare"]["optimal"]["grams"]
        self.assertAlmostEqual(round((0.6 * 453.59237 + tare_cur) / 453.59237, 2), 1.05, places=2)
        self.assertAlmostEqual(round((0.6 * 453.59237 + tare_opt) / 453.59237, 2), 0.88, places=2)
        # FBA profile: 139, no dimension rounding, 1 lb steps
        fba = dw.carrier_profile("amazon_fba")
        outer_cur = {"L": 304.8, "W": 228.6, "H": 101.6}       # 12 × 9 × 4 in
        cur_fba = dw.dim_core(outer_cur, 0.6 * 453.59237 + tare_cur, fba)
        opt_fba = dw.dim_core(opt["outside_mm"], 0.6 * 453.59237 + tare_opt, fba)
        self.assertAlmostEqual(cur_fba["volumes"]["outer_actual"]["value"], 432.0, places=0)
        self.assertEqual((cur_fba["dim_raw"], cur_fba["dim_weight"], cur_fba["billable"]), (3.11, 4.0, 4.0))
        self.assertAlmostEqual(opt_fba["volumes"]["outer_actual"]["value"], 211.6, places=1)
        self.assertEqual((opt_fba["dim_raw"], opt_fba["dim_weight"], opt_fba["billable"]), (1.52, 2.0, 2.0))
        html = APP.test_client().get("/blog/%s" % SLUGS[3]).data.decode()
        for needle in ("9.53 × 7.12 × 3.12 in", "242.1 × 180.8 × 79.2 mm", "211.6 in³",
                       "3.11 → <strong>4 lb</strong>", "1.52 → <strong>2 lb</strong>",
                       "1.05 lb → 2 lb", "0.88 lb → 1 lb", "$3.80 per order", "$3,800/month"):
            self.assertIn(needle, html, needle)
        self.assertNotIn("1.06 lb", html)  # draft typo corrected against the calculator tare

    def test_post2_ceiling_rounding_numbers(self):
        ups = dw.carrier_profile("ups_daily")
        fba = dw.carrier_profile("amazon_fba")
        box_92 = {"L": 9.2 * 25.4, "W": 6.1 * 25.4, "H": 4.05 * 25.4}
        core = dw.dim_core(box_92, 1000.0, ups)
        self.assertEqual(core["carrier_dims"], {"L": 10.0, "W": 7.0, "H": 5.0})
        self.assertEqual(core["volumes"]["carrier_rounded"]["value"], 350.0)
        self.assertEqual((core["dim_raw"], core["dim_weight"]), (2.52, 3.0))
        exact = dw.dim_core(box_92, 1000.0, fba)
        self.assertEqual((exact["dim_raw"], exact["dim_weight"]), (1.64, 2.0))
        box_250 = spec.inner_to_outer("mailer-box", 250.0, 230.0, 90.0, 1.5)
        self.assertEqual((box_250["L"], box_250["W"], box_250["H"]), (263.5, 233.0, 93.0))
        right = dw.dim_core(box_250, 1000.0, ups)
        self.assertEqual(right["carrier_dims"], {"L": 11.0, "W": 10.0, "H": 4.0})
        self.assertEqual((right["volumes"]["carrier_rounded"]["value"], right["dim_raw"], right["dim_weight"]),
                         (440.0, 3.17, 4.0))
        wrong = dw.dim_core({"L": 253.0, "W": 233.0, "H": 93.0}, 1000.0, ups)
        self.assertEqual(wrong["carrier_dims"], {"L": 10.0, "W": 10.0, "H": 4.0})
        self.assertEqual((wrong["volumes"]["carrier_rounded"]["value"], wrong["dim_raw"], wrong["dim_weight"]),
                         (400.0, 2.88, 3.0))
        html = APP.test_client().get("/blog/%s" % SLUGS[1]).data.decode()
        for needle in ("10 × 7 × 5 in", "350 in³ (+54%)", "263.5 mm", "11 × 10 × 4 in = 440 in³ ÷ 139 = 3.17 → 4 lb",
                       "10 × 10 × 4 in = 400 in³ ÷ 139 = 2.88 → 3 lb"):
            self.assertIn(needle, html, needle)

    def test_post3_carrier_comparison_numbers(self):
        box = {"L": 12 * 25.4, "W": 10 * 25.4, "H": 8 * 25.4}
        g = 3 * 453.59237
        bills = {}
        for cid in ("ups_daily", "fedex", "ups_retail", "usps", "amazon_fba"):
            bills[cid] = dw.calc_box(box, g, cid, "imperial")
        self.assertEqual(bills["ups_daily"]["billable_lb"], 7.0)
        self.assertEqual(bills["fedex"]["billable_lb"], 7.0)
        self.assertEqual(bills["ups_retail"]["billable_lb"], 6.0)
        self.assertFalse(bills["usps"]["dim_applied"])          # under 1,728 in³ → actual only
        self.assertEqual(bills["usps"]["billable_lb"], 3.0)
        self.assertEqual(bills["amazon_fba"]["billable_lb"], 7.0)
        self.assertEqual(bills["ups_retail"]["dim_raw"], 5.78)
        self.assertEqual(dw.carrier_profile("usps")["dim_round"], "ceil_in")
        dhl = dw.calc_box(box, g, "dhl", "metric")
        self.assertEqual(dhl["system"], "metric")
        self.assertEqual(dhl["volumes"]["outer_actual"]["value"], 15731.6)
        self.assertEqual((dhl["dim_raw"], dhl["dim_kg"], dhl["billable_kg"]), (3.15, 3.5, 3.5))
        # over 1 cubic foot: USPS applies 139 like UPS/FedEx
        big = {"L": 14 * 25.4, "W": 12 * 25.4, "H": 11 * 25.4}
        usps_big = dw.calc_box(big, g, "usps", "imperial")
        self.assertTrue(usps_big["dim_applied"])
        self.assertEqual((usps_big["volumes"]["carrier_rounded"]["value"], usps_big["dim_raw"],
                          usps_big["dim_lb"], usps_big["billable_lb"]), (1848.0, 13.29, 14.0, 14.0))
        small = {"L": 10 * 25.4, "W": 8 * 25.4, "H": 6 * 25.4}
        self.assertEqual(dw.calc_box(small, g, "usps", "imperial")["billable_lb"], 3.0)
        self.assertEqual(dw.dim_core(small, g, dw.carrier_profile("ups_daily"))["billable"], 4.0)
        self.assertEqual(dw.dim_core(small, g, dw.carrier_profile("ups_retail"))["billable"], 3.0)
        html = APP.test_client().get("/blog/%s" % SLUGS[2]).data.decode()
        for needle in ("960 ÷ 139 = 6.91 → 7 lb", "960 ÷ 166 = 5.78 → 6 lb",
                       "15,732 ÷ 5,000 = 3.15 → 3.5 kg", "1,848 ÷ 139 = 13.29 → <strong>14 lb</strong>",
                       "USPS bills the 3 lb actual weight"):
            self.assertIn(needle, html, needle)
        self.assertNotIn("USPS bills the 2 lb actual weight", html)  # draft typo corrected

    def test_post5_double_wall_numbers(self):
        eflute = spec.inner_to_outer("mailer-box", 250.0, 230.0, 90.0, 1.5)
        self.assertEqual((eflute["L"], eflute["W"], eflute["H"]), (263.5, 233.0, 93.0))
        bflute = spec.inner_to_outer("mailer-box", 250.0, 230.0, 90.0, 3.0)
        self.assertEqual((bflute["L"], bflute["W"], bflute["H"]), (277.0, 236.0, 96.0))
        fc = spec.inner_to_outer("mailer-box", 250.0, 230.0, 90.0, 0.5)
        self.assertEqual((fc["L"], fc["W"], fc["H"]), (254.5, 231.0, 91.0))
        cflute = spec.inner_to_outer("mailer-box", 250.0, 230.0, 90.0, 4.0)
        self.assertEqual((cflute["L"], cflute["W"], cflute["H"]), (286.0, 238.0, 98.0))
        html = APP.test_client().get("/blog/%s" % SLUGS[4]).data.decode()
        for needle in ("250 + 13.5 = <strong>263.5 mm</strong>", "11 × 10 × 4 in", "440 in³",
                       "400 ÷ 139 = 2.88 → <strong>3 lb</strong>", "5,709.8 cm³", "1.14 → <strong>1.5 kg</strong>",
                       "±1.0 mm carton / ±1.5 mm E·B flute / ±2.0 mm C·BC flute"):
            self.assertIn(needle, html, needle)

    def test_post8_ups_retail_vs_daily_divisor_numbers(self):
        # Guide 8: UPS Retail 166 vs UPS Daily 139 — numbers from dieline/dimweight.py
        retail, daily = dw.carrier_profile("ups_retail"), dw.carrier_profile("ups_daily")
        self.assertEqual((retail["divisor"], retail["dim_round"]), (166.0, "ceil_in"))
        self.assertEqual((daily["divisor"], daily["dim_round"]), (139.0, "ceil_in"))
        box = {"L": 14.2 * 25.4, "W": 9.1 * 25.4, "H": 6.4 * 25.4}
        g = 2.1 * 453.59237
        r = dw.dim_core(box, g, retail)
        d = dw.dim_core(box, g, daily)
        self.assertEqual(r["carrier_dims"], {"L": 15.0, "W": 10.0, "H": 7.0})
        self.assertEqual(r["volumes"]["carrier_rounded"]["value"], 1050.0)
        self.assertEqual((r["dim_raw"], r["dim_weight"], r["actual_billed"], r["billable"]),
                         (6.33, 7.0, 3.0, 7.0))
        self.assertEqual((d["dim_raw"], d["dim_weight"], d["actual_billed"], d["billable"]),
                         (7.55, 8.0, 3.0, 8.0))
        for dims, vol, raw, billed in (((13, 11, 8), 1144.0, 8.23, 9.0),
                                       ((13, 11, 7), 1001.0, 7.20, 8.0),
                                       ((13, 11, 6), 858.0, 6.17, 7.0)):
            c = dw.dim_core({"L": dims[0] * 25.4, "W": dims[1] * 25.4, "H": dims[2] * 25.4}, g, daily)
            self.assertEqual((c["volumes"]["carrier_rounded"]["value"], c["dim_raw"], c["dim_weight"]),
                             (vol, raw, billed), dims)
        html = APP.test_client().get("/blog/%s" % SLUGS[7]).data.decode()
        plain = html_mod.unescape(html)
        for needle in ("15 × 10 × 7 = <strong>1,050 in³</strong>",
                       "1,050 ÷ 166 = <strong>6.33 lb</strong> (6.325 before rounding) → rounded up to <strong>7 lb</strong>",
                       "1,050 ÷ 139 = <strong>7.55 lb</strong> (7.554 before rounding) → rounded up to <strong>8 lb</strong>",
                       "13 × 11 × 8 = <strong>1,144 in³</strong>",
                       "1,144 ÷ 139 = <strong>8.23 lb</strong> → rounded up to <strong>9 lb</strong>",
                       "1,001 ÷ 139 = <strong>7.20 lb</strong> → <strong>8 lb</strong>",
                       "858 ÷ 139 = <strong>6.17 lb</strong> → <strong>7 lb</strong>",
                       "Example with made-up inputs", "28 box structures", "14 verified FEFCO/ECMA-coded designs",
                       "14 Beta preview-only structures", "$5 Launch Event one-time payment for one design",
                       "24 January 2027 (UTC)", "Always cut a physical dummy on your production board",
                       "UPS, The UPS Store, FedEx and other carrier names are trademarks of their respective owners",
                       "not affiliated with, endorsed by, or sponsored by any carrier",
                       "ups-vs-fedex-vs-usps-dimensional-weight-same-box",
                       "mailer-box-1-inch-too-big-ceiling-rounding"):
            self.assertIn(needle, plain, needle)
        low = plain.lower()
        for bad in ("$7", "normally", "100+", "102", "₩", "ecma a1010", "right right", "20%",
                    "0.75 in", "first-class", "wait—", "194/166", "surcharge", "guaranteed"):
            self.assertNotIn(bad, low, bad)

    def test_post9_ecommerce_box_sizing_numbers_and_codes(self):
        # Guide 9: 11 × 9 × 5 in mailer (495 in³), 1 lb actual weight
        ups_daily, ups_retail, usps = (dw.carrier_profile("ups_daily"), dw.carrier_profile("ups_retail"),
                                       dw.carrier_profile("usps"))
        box = {"L": 11 * 25.4, "W": 9 * 25.4, "H": 5 * 25.4}
        g = 1 * 453.59237
        a = dw.calc_box(box, g, "ups_daily", "imperial")
        b = dw.calc_box(box, g, "ups_retail", "imperial")
        c = dw.calc_box(box, g, "usps", "imperial")
        self.assertEqual(a["volumes"]["carrier_rounded"]["value"], 495.0)
        self.assertEqual((a["dim_raw"], a["billable_lb"]), (3.56, 4.0))
        self.assertEqual((b["dim_raw"], b["billable_lb"]), (2.98, 3.0))
        self.assertFalse(c["dim_applied"])                 # USPS DIM only above 1,728 in³
        self.assertEqual(c["billable_lb"], 1.0)
        self.assertEqual((ups_daily["divisor"], ups_retail["divisor"], usps["divisor"]), (139.0, 166.0, 139.0))
        html = APP.test_client().get("/blog/%s" % SLUGS[8]).data.decode()
        plain = html_mod.unescape(html)
        for needle in ("11 × 9 × 5 in mailer (495 in³)",
                       "495 ÷ 139 = 3.56 → <strong>4 lb</strong>",
                       "495 ÷ 166 = 2.98 → <strong>3 lb</strong>",
                       "USPS bills the <strong>1 lb actual weight</strong>",
                       "ECMA A20.20.03.01", "ECMA A20.20.03.03", "A60.20", "FEFCO 0201", "FEFCO 0427",
                       "13.5 mm", "25–50 mm", "1,728 in³", "Example with made-up inputs",
                       "28 box structures", "14 verified FEFCO/ECMA-coded designs",
                       "14 Beta preview-only structures", "$5 Launch Event one-time payment for one design",
                       "24 January 2027 (UTC)", "Always cut a physical dummy on your production board",
                       "UPS, FedEx, USPS, DHL, Shopify and Amazon (including Amazon FBA) are trademarks of their respective owners",
                       "not affiliated with, endorsed by, or sponsored by any carrier, Shopify or Amazon",
                       "https://parceldie.com/dielines?utm_source=blog&utm_medium=seo&utm_campaign=box-sizing",
                       "right-size-amazon-fba-box-product-size-cushion",
                       "mailer-box-outside-dimensions-double-wall-dim-weight"):
            self.assertIn(needle, plain, needle)
        low = plain.lower()
        for bad in ("$7", "normally", "100+", "102", "₩", "ecma a1010", "right right", "20%",
                    "0.75 in", "first-class", "wait—", "194/166", "surcharge", "guaranteed"):
            self.assertNotIn(bad, low, bad)


if __name__ == "__main__":
    unittest.main()
