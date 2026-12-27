"""Korean SEO landing (/ko): tags, hreflang, JSON-LD, sitemap and English parity.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_ko_landing -v
"""
import os
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-ko-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402

APP = A.app
APP.config["TESTING"] = True
SITE = "https://parceldie.com"
FEATURED = ["mailer-box", "rsc-shipping-box", "tuck-end-carton", "straight-tuck-end", "flip-top-box", "pillow-box"]


class KoLandingTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def _ko(self):
        r = self.c.get("/ko")
        self.assertEqual(r.status_code, 200)
        return r.data.decode("utf-8")

    def test_ko_returns_200_and_korean_seo_tags(self):
        html = self._ko()
        self.assertIn('<html lang="ko">', html)
        self.assertIn("<title>ParcelDie — 무료 3D 박스 도면·패키지 전개도 생성기 (%d종 칼선)</title>" % len(A.VISIBLE_SLUGS), html)
        desc = html.split('<meta name="description" content="')[1].split('">')[0]
        for kw in ("박스 도면", "패키지 전개도", "박스 패키징", "칼선 제작", "택배 박스 도면",
                   "3D 박스 목업", "부피무게 계산기", "골판지 전개도", "1:1", "SVG", "PDF", "DXF", "AI"):
            self.assertIn(kw, desc, kw)
        kw_meta = html.split('<meta name="keywords" content="')[1].split('">')[0]
        for kw in ("박스 도면", "패키지 전개도", "박스 패키징", "칼선 제작", "택배 박스 도면 생성기",
                   "3D 박스 목업", "부피무게 계산기", "골판지 전개도"):
            self.assertIn(kw, kw_meta, kw)
        for word in ("박스 도면", "전개도", "패키징", "칼선", "택배 박스"):
            self.assertIn(word, html, word)

    def test_canonical_and_hreflang(self):
        html = self._ko()
        self.assertIn('<link rel="canonical" href="%s/ko">' % SITE, html)
        self.assertIn('<meta property="og:url" content="%s/ko">' % SITE, html)
        self.assertIn('<link rel="alternate" hreflang="ko" href="%s/ko">' % SITE, html)
        self.assertIn('<link rel="alternate" hreflang="en" href="%s/">' % SITE, html)
        self.assertIn('<link rel="alternate" hreflang="x-default" href="%s/">' % SITE, html)
        # The English home points back to /ko (reciprocal hreflang).
        # fresh client: self.c already has pd_lang=ko from the /ko call above → "/" redirects to /ko
        home = APP.test_client().get("/").data.decode("utf-8")
        self.assertIn('<link rel="alternate" hreflang="ko" href="%s/ko">' % SITE, home)
        self.assertIn('<link rel="alternate" hreflang="en" href="%s/">' % SITE, home)
        self.assertIn('<link rel="alternate" hreflang="x-default" href="%s/">' % SITE, home)

    def test_hero_ctas_and_tool_links(self):
        html = self._ko()
        for href in ("/dielines?layout=3d&lang=ko", "/dieline/mailer-box?lang=ko", "/dieline/flip-top-box?lang=ko",
                     "/dim-weight-calculator?lang=ko", "/sheet-calculator?lang=ko"):
            self.assertIn('href="%s"' % href, html, href)

    def test_featured_cards_use_real_live_thumbnails(self):
        html = self._ko()
        for slug in FEATURED:
            self.assertIn(slug, g.STRUCTURES, slug)
            self.assertIn('src="/static/thumbs_pbr/%s.webp"' % slug, html, slug)
            r = self.c.get("/thumb3d/%s.svg" % slug)
            self.assertEqual(r.status_code, 200, slug)
            self.assertIn(b"<svg", r.data[:400], slug)
            rp = self.c.get("/static/thumbs_pbr/%s.webp" % slug)
            self.assertEqual(rp.status_code, 200, slug)
            self.assertEqual(rp.mimetype, "image/webp", slug)
        # 2026-12-27: counts match the public catalog exactly
        for label in ("%d종" % len(A.VISIBLE_SLUGS), "%d종" % len(A.VISIBLE_PRESETS), "GLUE", "E/B/C/BC", "dual lock", "원지 수율", "A4"):
            self.assertIn(label, html, label)
        for stale in ("102종", "100종", "77종"):
            self.assertNotIn(stale, html, stale)
        for slug in FEATURED:
            self.assertIn(slug, A.CATALOG_VISIBLE)

    def test_pricing_facts_match_live_tiers(self):
        html = self._ko()
        # One price per locale (2026-12-25): the Korean view shows only the live KR $4 override.
        self.assertIn("$4", html)
        self.assertIn("VAT 포함", html)
        self.assertIn("한국 자동 할인", html)
        self.assertIn("$19", html)
        self.assertIn("$29", html)
        self.assertIn("자동 갱신 없", html)
        self.assertNotIn("$5", html)
        self.assertNotIn("$7", html)
        self.assertNotIn("₩7,000", html)

    def test_json_ld_software_application_and_faq(self):
        html = self._ko()
        blocks = html.split('<script type="application/ld+json">')[1:]
        self.assertGreaterEqual(len(blocks), 2)
        app_ld = None
        faq_ld = None
        for b in blocks:
            body = b.split("</script>")[0]
            import json
            data = json.loads(body)
            if data.get("@type") == "SoftwareApplication":
                app_ld = data
            elif data.get("@type") == "FAQPage":
                faq_ld = data
        self.assertIsNotNone(app_ld)
        self.assertEqual(app_ld["inLanguage"], "ko")
        self.assertEqual(app_ld["applicationCategory"], "DesignApplication")
        offers = {o["price"]: o for o in app_ld["offers"]}
        self.assertIn("4.00", offers)
        self.assertIn("19.00", offers)
        self.assertIn("29.00", offers)
        self.assertEqual(offers["4.00"]["priceCurrency"], "USD")
        self.assertIsNotNone(faq_ld)
        self.assertGreaterEqual(len(faq_ld["mainEntity"]), 5)
        # Every FAQ question in JSON-LD also appears visibly on the page.
        for q in faq_ld["mainEntity"]:
            self.assertIn(q["name"], html)

    def test_sitemap_includes_ko_with_hreflang_and_stays_valid_xml(self):
        r = self.c.get("/sitemap.xml")
        self.assertEqual(r.status_code, 200)
        xml = r.data.decode("utf-8")
        root = ET.fromstring(xml)  # raises if the XML is invalid
        ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9", "xhtml": "http://www.w3.org/1999/xhtml"}
        locs = [e.text for e in root.findall("sm:url/sm:loc", ns)]
        self.assertIn("%s/ko" % SITE, locs)
        self.assertIn("%s/" % SITE, locs)
        self.assertEqual(len(locs), len(set(locs)))
        for url in root.findall("sm:url", ns):
            loc = url.find("sm:loc", ns).text
            if loc in ("%s/" % SITE, "%s/ko" % SITE):
                alts = {(l.get("hreflang"), l.get("href")) for l in url.findall("xhtml:link", ns)}
                self.assertEqual(alts, {("en", "%s/" % SITE), ("ko", "%s/ko" % SITE), ("x-default", "%s/" % SITE)})
        # Existing entries keep working.
        for slug in ("mailer-box", "cake-popup-handle-box"):
            self.assertIn("%s/dieline/%s" % (SITE, slug), locs)
        self.assertNotIn("%s/dieline/long-carry-mailer" % SITE, locs)

    def test_english_home_unchanged_and_still_passes(self):
        r = self.c.get("/")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode("utf-8")
        self.assertIn('<html lang="en">', html)
        # 2026-12-25 DIM savings wedge pivot: the English hero leads with the DIM cost headline.
        # 2026-12-26 wedge honesty: "might" headline + "paying dimensional weight" eyebrow
        self.assertIn("Your box might be 1 inch too big. That's a charge on every shipment.", html)
        self.assertIn("For Amazon &amp; Shopify sellers paying dimensional weight", html)
        # Only the subtle footer language link added to English pages.
        self.assertIn('<a href="/ko" hreflang="ko" lang="ko">한국어</a>', html)
        for kw in ("박스 도면", "패키지 전개도"):
            self.assertNotIn(kw, html)

    def test_ko_page_has_no_personal_information(self):
        html = self._ko().lower()
        for needle in ("전양원", "yangwon", "jyw2854", "9480-2854"):
            self.assertNotIn(needle, html)
        self.assertIn("patandmat2854@gmail.com", html)


if __name__ == "__main__":
    unittest.main()
