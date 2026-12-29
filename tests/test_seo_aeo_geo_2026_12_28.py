"""ParcelDie SEO + AEO + GEO essentials (2026-12-28).

Verifies:
  * /llms.txt (HTTP 200, text/plain; charset=utf-8): accurate facts only (29 public structures =
    16 verified sellable + 13 Beta preview, 86 templates, $5 Launch Event), no stale counts
    (no "100+", no "102", no "normally $7"), divisor formula, links to the calculator, sheet
    calculator, /blog + all 11 guides and /templates; every internal link resolves.
  * /robots.txt: explicit Allow groups for Googlebot, Bingbot, GPTBot, OAI-SearchBot,
    ChatGPT-User, PerplexityBot, ClaudeBot, Google-Extended; /api/admin stays disallowed;
    Sitemap line present.
  * JSON-LD: WebApplication + FAQPage on /dim-weight-calculator and /sheet-calculator (EN + KO)
    with the FAQ text matching the visible FAQ, and the quick-answer worked examples matching
    the live calculator API output. Blog Article + BreadcrumbList + FAQPage stay valid.
  * Technical SEO: self-referencing canonical + reciprocal hreflang (en/ko/x-default) on the
    bilingual calculator pages, static sitemap lastmod (never today's date), sitemap alternates,
    og:image + twitter:card summary_large_image pointing at a real 1200×630 PNG.
  * Measurement: dim_calc_completed is wired on calculator.js with page='calculator' (never on
    the initial render, deduped by payload), home wedge sends page='home', and the server
    records the page breakdown in /api/admin/metrics dim_funnel.calc_by_page.
"""
import html as html_mod
import inspect
import json
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-seo-test-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "seo.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "support@parceldie.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import blog_posts as blog  # noqa: E402
from dieline import dimweight as dw  # noqa: E402
from dieline import seo_structured as seo_struct  # noqa: E402

APP = A.app
APP.config["TESTING"] = True
SITE = "https://parceldie.com"
AI_AGENTS = ("Googlebot", "Bingbot", "GPTBot", "OAI-SearchBot", "ChatGPT-User",
             "PerplexityBot", "ClaudeBot", "Google-Extended")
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
CHROME_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/131.0.0.0 Safari/537.36")
BOT_UA = "Googlebot/2.1 (+http://www.google.com/bot.html)"


def _jsonld(html):
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>',
                                               html, re.S)]


def _groups(robots_text):
    """Parse robots.txt into [(user_agent, [rules])] blocks."""
    out = []
    ua = None
    rules = []
    for raw in robots_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        k = k.strip().lower()
        v = v.strip()
        if k == "user-agent":
            if ua is not None:
                out.append((ua, rules))
            ua, rules = v, []
        elif ua is not None:
            rules.append((k, v))
    if ua is not None:
        out.append((ua, rules))
    return out


class LlmsAndRobotsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        r = cls.c.get("/llms.txt")
        cls.r = r
        cls.txt = r.data.decode("utf-8")
        cls.robots = cls.c.get("/robots.txt").data.decode("utf-8")

    def test_llms_txt_status_and_content_type(self):
        self.assertEqual(self.r.status_code, 200)
        self.assertEqual(self.r.headers.get("Content-Type"), "text/plain; charset=utf-8")
        self.assertTrue(self.txt.startswith("# ParcelDie\n"))
        self.assertGreater(len(self.txt), 1500)

    def test_llms_txt_facts_are_accurate_and_no_stale_counts(self):
        n_total = len(A.VISIBLE_SLUGS)
        n_verified = sum(1 for s in A._structures_public() if s.get("sellable"))
        n_beta = n_total - n_verified
        self.assertEqual((n_total, n_verified, n_beta), (29, 16, 13))
        self.assertIn("Public box structures: 29 (16 verified sellable + 13 Beta preview).", self.txt)
        self.assertIn("Ready-size box templates: %d." % len(A.VISIBLE_PRESETS), self.txt)
        self.assertIn("$5 Launch Event", self.txt)
        for bad in ("100+", "102", "normally $7", "normally"):
            self.assertNotIn(bad, self.txt, bad)

    def test_llms_txt_has_formula_divisors_and_workded_example(self):
        for needle in ("DIM weight = box volume", "139 in³/lb", "166 in³/lb", "5,000 cm³/kg",
                       "1,728 in³", "Billable weight = the greater of actual weight and DIM weight",
                       "7.0 lb", "2.64 lb", "9.0 lb", "22.2%"):
            self.assertIn(needle, self.txt, needle)
        # 2026-12-29 chairman: example ANSWER volumes and the division chains are gone
        for leak in ("840", "1,155", "6.04", "8.31"):
            self.assertNotIn(leak, self.txt, leak)
        for d in dw.divisors_table():
            self.assertIn(d["name"], self.txt, d["name"])

    def test_llms_txt_links_resolve(self):
        links = re.findall(r"\]\((https://parceldie\.com[^)]*)\)", self.txt)
        self.assertTrue(links)
        for must in ("%s/dim-weight-calculator" % SITE, "%s/sheet-calculator" % SITE,
                     "%s/blog" % SITE, "%s/templates" % SITE):
            self.assertIn(must, links, must)
        for slug in BLOG_SLUGS:
            self.assertIn("%s/blog/%s" % (SITE, slug), links, slug)
        for url in sorted(set(links)):
            path = url[len(SITE):] or "/"
            resp = self.c.get(path)
            self.assertIn(resp.status_code, (200, 301), (path, resp.status_code))
            if resp.status_code == 301:
                target = resp.headers.get("Location", "")
                self.assertTrue(target.startswith("/dielines?view=templates"), target)
                self.assertEqual(self.c.get(target).status_code, 200)

    def test_templates_alias_redirects_to_catalog_templates_view(self):
        r = self.c.get("/templates")
        self.assertEqual(r.status_code, 301)
        self.assertEqual(r.headers.get("Location"), "/dielines?view=templates")
        self.assertEqual(self.c.get("/dielines?view=templates").status_code, 200)

    def test_robots_allows_named_search_and_ai_crawlers(self):
        groups = _groups(self.robots)
        by_ua = {}
        for ua, rules in groups:
            by_ua.setdefault(ua, []).extend(rules)
        self.assertIn("*", by_ua)
        for ua in AI_AGENTS:
            with self.subTest(agent=ua):
                self.assertIn(ua, by_ua)
                rules = by_ua[ua]
                self.assertIn(("allow", "/"), rules)
                self.assertIn(("disallow", "/api/"), rules)
                self.assertIn(("disallow", "/api/admin"), rules)
                self.assertIn(("disallow", "/redownload"), rules)
                self.assertIn(("disallow", "/thanks"), rules)
        self.assertIn("Sitemap: %s/sitemap.xml" % SITE, self.robots)
        self.assertEqual(self.robots.count("Sitemap:"), 1)
        self.assertEqual(self.c.get("/robots.txt").headers.get("Content-Type"),
                         "text/plain; charset=utf-8")


class CalculatorStructuredDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        # one fresh client per URL so the pd_lang cookie set by a ?lang=ko request never leaks
        # into the next page fetch (the real site persists that cookie on purpose).
        cls.pages = {
            "/dim-weight-calculator": APP.test_client().get("/dim-weight-calculator").data.decode(),
            "/dim-weight-calculator?lang=ko": APP.test_client().get("/dim-weight-calculator?lang=ko").data.decode(),
            "/sheet-calculator": APP.test_client().get("/sheet-calculator").data.decode(),
            "/sheet-calculator?lang=ko": APP.test_client().get("/sheet-calculator?lang=ko").data.decode(),
        }
        # Verified API outputs the quick-answer numbers must match. 2026-12-29: the optimal box
        # dims are a paid (pass) view, so read the full math with an active pass token.
        uc = APP.test_client()
        order = A.STORE.create_order("day30", "demo")
        _, _, tok = A.STORE.complete_order(order["id"], provider_ref="test-unlock", paid=False)
        uc.set_cookie("pd_pass", tok)
        cls.dim_api = uc.post("/api/dim/calculate", json={
            "product": {"L": 330, "W": 220, "H": 120, "unit": "mm"},
            "weight": {"value": 900, "unit": "g"},
            "padding_mm": 5, "carrier": "ups_daily", "board_t": 1.5, "box_style": "mailer-box",
        }).get_json()
        cls.sheet_api = cls.c.get(
            "/api/nesting?blank_w=200&blank_h=140&sheet=sra3&margin=10&gripper=12&gap=4"
            "&qty=1000&makeready=5").get_json()

    def test_webapplication_and_faqpage_jsonld_on_both_calculators(self):
        expect = [
            ("/dim-weight-calculator", "en", "/dim-weight-calculator"),
            ("/dim-weight-calculator?lang=ko", "ko", "/dim-weight-calculator?lang=ko"),
            ("/sheet-calculator", "en", "/sheet-calculator"),
            ("/sheet-calculator?lang=ko", "ko", "/sheet-calculator?lang=ko"),
        ]
        for path, lang, url_path in expect:
            with self.subTest(path=path):
                blocks = _jsonld(self.pages[path])
                self.assertEqual([b["@type"] for b in blocks], ["WebApplication", "FAQPage"])
                wa, faq = blocks
                self.assertEqual(wa["@context"], "https://schema.org")
                self.assertEqual(wa["url"], SITE + url_path)
                self.assertEqual(wa["inLanguage"], lang)
                self.assertTrue(wa["isAccessibleForFree"])
                self.assertEqual(wa["operatingSystem"], "Web")
                self.assertEqual(wa["offers"]["price"], "0")
                self.assertEqual(wa["offers"]["priceCurrency"], "USD")
                self.assertTrue(wa["name"])
                self.assertTrue(wa["description"])
                self.assertEqual(faq["@context"], "https://schema.org")
                self.assertGreaterEqual(len(faq["mainEntity"]), 4)
                for q in faq["mainEntity"]:
                    self.assertEqual(q["@type"], "Question")
                    self.assertEqual(q["acceptedAnswer"]["@type"], "Answer")
                    self.assertTrue(q["acceptedAnswer"]["text"])

    def test_faq_jsonld_matches_visible_faq_text(self):
        for path in self.pages:
            with self.subTest(path=path):
                html = self.pages[path]
                faq = _jsonld(html)[1]
                visible_summaries = [html_mod.unescape(s) for s in
                                     re.findall(r"<summary>(.*?)</summary>", html, re.S)]
                for q in faq["mainEntity"]:
                    self.assertIn(q["name"], visible_summaries, q["name"])
                    # answer text is rendered visibly (Jinja escapes quotes / < > only)
                    self.assertIn(html_mod.escape(q["acceptedAnswer"]["text"], quote=False), html)

    def test_dim_quick_answer_matches_api_output(self):
        j = self.dim_api
        self.assertEqual((j["snug"]["inner"]["L"], j["snug"]["inner"]["W"], j["snug"]["inner"]["H"]),
                         (342.0, 232.0, 132.0))
        self.assertEqual((j["snug"]["outer"]["L"], j["snug"]["outer"]["W"], j["snug"]["outer"]["H"]),
                         (355.5, 235.0, 135.0))
        self.assertEqual(j["snug"]["volumes"]["carrier_rounded"]["value"], 840.0)
        self.assertEqual(j["snug"]["dim_raw"], 6.04)
        self.assertEqual(j["snug"]["dim_weight"], 7.0)
        self.assertEqual(j["snug"]["actual_weight"], 2.64)
        self.assertEqual(j["oversize"]["billable_weight"], 9.0)
        self.assertEqual(j["oversize"]["volumes"]["carrier_rounded"]["value"], 1155.0)
        self.assertEqual(j["savings"]["billable_pct_saved"], 22.2)

        en = self.pages["/dim-weight-calculator"]
        block = en.split('id="quick-answer"')[1].split("</div>")[0]
        block_text = html_mod.unescape(re.sub(r"<[^>]+>", "", block))
        for needle in ("Quick answer", "139 in³/lb", "166 in³/lb", "5,000 cm³/kg", "1,728 in³",
                       "7.0 lb", "2.64 lb", "9.0 lb", "22.2%",
                       "Exact right-sized dimensions and the 1:1 print-ready dieline are unlocked with "
                       "the $5 one-time pass (launch price through Jan 24, 2027 UTC)."):
            self.assertIn(needle, block_text, needle)
        # 2026-12-29 boundary + chairman: no recommended box L×W×H, no answer volume, no division chain
        for leak in ("342", "232", "132", "355.5", "235", "135", "14 × 10 × 6", "15 × 11 × 7",
                     "840 in³", "1,155 in³", "6.04", "8.31", "840 ÷", "1,155 ÷", "22.2% more"):
            self.assertNotIn(leak, block_text, leak)
        self.assertIn("the next stock box bills 9.0 lb; the snug right-sized box bills 7.0 lb (actual 2.64 lb) — 22.2% less per parcel", block_text)
        # the quick answer sits near the top, before the calculator card
        self.assertLess(en.index('id="quick-answer"'), en.index('class="calc-card"'))

        ko = self.pages["/dim-weight-calculator?lang=ko"]
        kblock = html_mod.unescape(re.sub(r"<[^>]+>", "", ko.split('id="quick-answer"')[1].split("</div>")[0]))
        for needle in ("한 줄 답", "7.0 lb", "2.64 lb", "9.0 lb", "22.2%",
                       "정확한 추천 치수와 1:1 인쇄용 도면은 $4 (VAT 포함) 1회권(런칭가 2027년 1월 24일 UTC까지)으로 열립니다."):
            self.assertIn(needle, kblock, needle)
        for leak in ("342", "232", "132", "355.5", "235", "135", "14 × 10 × 6", "15 × 11 × 7",
                     "840 in³", "1,155 in³", "6.04", "8.31", "840 ÷"):
            self.assertNotIn(leak, kblock, leak)
        self.assertNotIn("Quick answer:", kblock)

    def test_sheet_quick_answer_matches_api_output(self):
        j = self.sheet_api
        self.assertEqual((j["usable"]["w"], j["usable"]["h"]), (430.0, 288.0))
        self.assertEqual((j["ups"], j["cols"], j["rows"]), (4, 2, 2))
        self.assertEqual(j["utilization_pct"], 77.78)
        self.assertEqual(j["waste_pct"], 22.22)
        self.assertEqual((j["sheets"], j["sheets_no_buffer"]), (263, 250))

        en = self.pages["/sheet-calculator"]
        block = html_mod.unescape(re.sub(r"<[^>]+>", "", en.split('id="quick-answer"')[1].split("</div>")[0]))
        for needle in ("Quick answer", "430 × 288 mm", "4 up (2 × 2 at 0°)", "77.78%", "22.22%",
                       "1,050 ÷ 4) = 263 sheets", "250 sheets without the buffer"):
            self.assertIn(needle, block, needle)
        self.assertLess(en.index('id="quick-answer"'), en.index('id="scForm"'))

        ko = self.pages["/sheet-calculator?lang=ko"]
        kblock = html_mod.unescape(re.sub(r"<[^>]+>", "", ko.split('id="quick-answer"')[1].split("</div>")[0]))
        for needle in ("한 줄 답", "430 × 288 mm", "4업", "77.78%", "22.22%", "263장", "250장"):
            self.assertIn(needle, kblock, needle)
        self.assertNotIn("Quick answer:", kblock)

    def test_no_double_period_typos_on_calculator_pages(self):
        for path, html in self.pages.items():
            self.assertIsNone(re.search(r"\.\.", html), path)


class BlogStructuredDataRegressionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.index = cls.c.get("/blog").data.decode()
        cls.pages = {s: cls.c.get("/blog/%s" % s).data.decode() for s in BLOG_SLUGS}

    def test_article_breadcrumb_faq_jsonld_valid(self):
        for slug in BLOG_SLUGS:
            with self.subTest(slug=slug):
                blocks = _jsonld(self.pages[slug])
                self.assertEqual([b["@type"] for b in blocks], ["Article", "BreadcrumbList", "FAQPage"])
                art, bc, faq = blocks
                for key in ("headline", "description", "datePublished", "dateModified",
                            "author", "publisher", "mainEntityOfPage", "inLanguage"):
                    self.assertTrue(art.get(key), (slug, key))
                self.assertEqual(art["mainEntityOfPage"]["@id"], "%s/blog/%s" % (SITE, slug))
                self.assertEqual([i["position"] for i in bc["itemListElement"]], [1, 2, 3])
                self.assertGreaterEqual(len(faq["mainEntity"]), 4)
                visible = [html_mod.unescape(s) for s in
                           re.findall(r"<summary>(.*?)</summary>", self.pages[slug], re.S)]
                for q in faq["mainEntity"]:
                    self.assertIn(q["name"], visible)

    def test_blog_index_jsonld_valid(self):
        blocks = _jsonld(self.index)
        self.assertEqual([b["@type"] for b in blocks], ["Blog", "BreadcrumbList"])
        self.assertEqual(len(blocks[0]["blogPost"]), 11)


class TechnicalSeoTests(unittest.TestCase):
    def test_canonical_and_hreflang_en_ko_calculator_pages(self):
        cases = [
            ("/dim-weight-calculator", "en", SITE + "/dim-weight-calculator"),
            ("/dim-weight-calculator?lang=ko", "ko", SITE + "/dim-weight-calculator?lang=ko"),
            ("/sheet-calculator", "en", SITE + "/sheet-calculator"),
            ("/sheet-calculator?lang=ko", "ko", SITE + "/sheet-calculator?lang=ko"),
        ]
        for path, lang, canonical in cases:
            with self.subTest(path=path):
                c = APP.test_client()        # fresh client: no pd_lang cookie
                html = c.get(path).data.decode()
                self.assertIn('<html lang="%s">' % lang, html)
                self.assertIn('<link rel="canonical" href="%s">' % canonical, html)
                self.assertIn('<meta property="og:url" content="%s">' % canonical, html)
                if path.startswith("/dim-weight-calculator"):
                    en_url, ko_url = SITE + "/dim-weight-calculator", SITE + "/dim-weight-calculator?lang=ko"
                else:
                    en_url, ko_url = SITE + "/sheet-calculator", SITE + "/sheet-calculator?lang=ko"
                self.assertIn('<link rel="alternate" hreflang="en" href="%s">' % en_url, html)
                self.assertIn('<link rel="alternate" hreflang="ko" href="%s">' % ko_url, html)
                self.assertIn('<link rel="alternate" hreflang="x-default" href="%s">' % en_url, html)
        # the cookie-driven Korean view is also self-canonical to the ?lang=ko URL
        c = APP.test_client()
        c.set_cookie("pd_lang", "ko")
        html = c.get("/dim-weight-calculator").data.decode()
        self.assertIn('<link rel="canonical" href="%s/dim-weight-calculator?lang=ko">' % SITE, html)

    def test_og_image_and_twitter_card(self):
        img_url = SITE + "/static/og/parceldie-og.png"
        c = APP.test_client()
        for path in ("/", "/dim-weight-calculator", "/blog", "/blog/%s" % BLOG_SLUGS[0]):
            with self.subTest(path=path):
                html = c.get(path).data.decode()
                self.assertIn('<meta property="og:image" content="%s">' % img_url, html)
                self.assertIn('<meta property="og:image:width" content="1200">', html)
                self.assertIn('<meta property="og:image:height" content="630">', html)
                self.assertIn('<meta name="twitter:card" content="summary_large_image">', html)
                self.assertIn('<meta name="twitter:image" content="%s">' % img_url, html)
        r = c.get("/static/og/parceldie-og.png")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/png")
        from PIL import Image
        import io as _io
        img = Image.open(_io.BytesIO(r.data))
        self.assertEqual(img.size, (1200, 630))
        self.assertEqual(img.format, "PNG")

    def test_sitemap_lastmod_is_static_and_includes_key_pages(self):
        c = APP.test_client()
        xml1 = c.get("/sitemap.xml").data.decode()
        xml2 = c.get("/sitemap.xml").data.decode()
        self.assertEqual(xml1, xml2)
        root = ET.fromstring(xml1)
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9",
              "xhtml": "http://www.w3.org/1999/xhtml"}
        urls = root.findall("sm:url", ns)
        locs = [u.find("sm:loc", ns).text for u in urls]
        self.assertEqual(len(locs), len(set(locs)))
        # lastmod comes from _sitemap_lastmod (git/content date), never datetime.now()
        src = inspect.getsource(A.sitemap)
        self.assertNotIn("datetime.now", src)
        for u in urls:
            loc = u.find("sm:loc", ns).text
            lm = u.find("sm:lastmod", ns).text
            path = loc[len(SITE):]
            self.assertRegex(lm, r"^\d{4}-\d{2}-\d{2}$", loc)
            self.assertLessEqual(lm, "2026-12-28", loc)
            self.assertEqual(lm, A._sitemap_lastmod(path), loc)
        # key pages present
        for path in ("/", "/ko", "/dim-weight-calculator", "/dim-weight-calculator?lang=ko",
                     "/sheet-calculator", "/sheet-calculator?lang=ko", "/dielines", "/pricing",
                     "/reviews", "/blog", "/terms", "/privacy", "/refund"):
            self.assertIn(SITE + path, locs, path)
        # calculator alternates
        for loc in (SITE + "/dim-weight-calculator", SITE + "/dim-weight-calculator?lang=ko"):
            u = [x for x in urls if x.find("sm:loc", ns).text == loc][0]
            alts = {(l.get("hreflang"), l.get("href")) for l in u.findall("xhtml:link", ns)}
            self.assertEqual(alts, {("en", SITE + "/dim-weight-calculator"),
                                    ("ko", SITE + "/dim-weight-calculator?lang=ko"),
                                    ("x-default", SITE + "/dim-weight-calculator")})
        for loc in (SITE + "/sheet-calculator", SITE + "/sheet-calculator?lang=ko"):
            u = [x for x in urls if x.find("sm:loc", ns).text == loc][0]
            alts = {(l.get("hreflang"), l.get("href")) for l in u.findall("xhtml:link", ns)}
            self.assertEqual(alts, {("en", SITE + "/sheet-calculator"),
                                    ("ko", SITE + "/sheet-calculator?lang=ko"),
                                    ("x-default", SITE + "/sheet-calculator")})
        # lastmod actually varies by content date (not one global constant for every URL)
        self.assertGreaterEqual(len({u.find("sm:lastmod", ns).text for u in urls}), 2)


class CalculatorTrackingTests(unittest.TestCase):
    TOKEN = "test-seo-metrics-token"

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
        self.assertEqual(r.status_code, 200, r.data)
        return r.get_json()

    def test_calculator_js_wires_dim_calc_completed_for_real_user_actions_only(self):
        js = APP.test_client().get("/static/js/calculator.js").data.decode()
        self.assertIn("dim_calc_completed", js)
        self.assertIn("page: 'calculator'", js)
        self.assertIn("if (userTriggered && sig !== lastSig)", js)
        self.assertIn("run(false);", js)                     # initial render never counted
        self.assertIn("form.addEventListener('submit', function (e) { e.preventDefault(); run(true); });", js)
        self.assertIn("timer = setTimeout(function () { run(true); }, 260);", js)
        # existing listener contract asserted by test_production_spec_p2_p5 stays intact
        self.assertIn("[els.unit, els.weightUnit, els.carrier, els.boardT, els.boxStyle].forEach(function (el) {\n"
                      "    if (el) el.addEventListener('change', run);", js)
        # 2026-12-28: the result CTA (Generate dieline for this box) reports dim_open_optimal_dieline
        # with page='calculator' (delegated click so it survives each re-render).
        self.assertIn("dim_open_optimal_dieline", js)
        self.assertIn("closest('#dimGenLink')", js)
        self.assertIn("if (a) track('dim_open_optimal_dieline');", js)

    def test_home_wedge_and_shared_track_send_page_property(self):
        c = APP.test_client()
        wedge = c.get("/static/js/wedge.js").data.decode()
        main = c.get("/static/js/main.js").data.decode()
        self.assertIn("window.PD.track(ev, { page: 'home' })", wedge)
        self.assertIn("dim_calc_completed", wedge)
        self.assertIn("body.page = props.page", main)

    def test_server_records_calc_by_page_breakdown(self):
        before = self._snap()["dim_funnel"]
        self.assertIn("calc_by_page", before)
        for key in ("home", "calculator", "sheet", "other"):
            self.assertIn(key, before["calc_by_page"])
        cases = [
            ({"event": "dim_calc_completed", "page": "calculator"}, "calculator"),
            ({"event": "dim_calc_completed", "page": "home"}, "home"),
            ({"event": "dim_calc_completed"}, "other"),
            ({"event": "dim_calc_completed", "page": "not-a-page"}, "other"),
        ]
        for body, bucket in cases:
            r = self.c.post("/api/metrics/event", json=body, headers={"User-Agent": CHROME_UA})
            self.assertEqual(r.status_code, 200, body)
            self.assertTrue(r.get_json()["counted"], body)
        # alias key: source is accepted too
        r = self.c.post("/api/metrics/event", json={"event": "dim_open_optimal_dieline", "source": "calculator"},
                        headers={"User-Agent": CHROME_UA})
        self.assertEqual(r.status_code, 200)
        after = self._snap()["dim_funnel"]
        self.assertEqual(after["dim_calc_completed"] - before["dim_calc_completed"], 4)
        self.assertEqual(after["calc_by_page"]["calculator"] - before["calc_by_page"]["calculator"], 1)
        self.assertEqual(after["calc_by_page"]["home"] - before["calc_by_page"]["home"], 1)
        self.assertEqual(after["calc_by_page"]["other"] - before["calc_by_page"]["other"], 2)
        self.assertEqual(after["open_by_page"]["calculator"] - before["open_by_page"]["calculator"], 1)
        # bots still ignored, unlisted events still rejected
        r = self.c.post("/api/metrics/event", json={"event": "dim_calc_completed", "page": "calculator"},
                        headers={"User-Agent": BOT_UA})
        self.assertFalse(r.get_json()["counted"])
        r = self.c.post("/api/metrics/event", json={"event": "dim_buy_click", "page": "calculator"},
                        headers={"User-Agent": CHROME_UA})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
