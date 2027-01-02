"""Footer link columns: every heading is filled, every dieline link is a verified sellable page.

2027-01-02: the EN footer had an empty "Retail & Cosmetics" heading and a single link under
"Dielines — E-commerce" because the template filtered on category names that do not exist in
production catalog ('retail'). These tests guard the balanced four-column footer.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_footer_columns_2027_01_02 -v
"""
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-footer-cols-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402

APP = A.app
APP.config["TESTING"] = True


def _footer_columns(html):
    """Return [(heading, [href, ...]), ...] for every <h4> + <ul class=\"footer-links\"> in the footer."""
    footer = re.search(r"<footer[\s\S]*?</footer>", html).group(0)
    return [(m.group(1).strip(), re.findall(r'href="([^"]+)"', m.group(2)))
            for m in re.finditer(r"<h4>(.*?)</h4>\s*<ul class=\"footer-links\">([\s\S]*?)</ul>", footer)]


class FooterColumnBalanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verified = {s["slug"] for s in A._structures_public() if s.get("sellable")}
        cls.beta = {s["slug"] for s in A._structures_public() if not s.get("sellable")}

    def _get(self, path):
        # fresh client per request: a ?lang=ko cookie from another test must not leak in
        return APP.test_client().get(path).data.decode("utf-8")

    def _check(self, path, expect_lang_ko=False):
        html = self._get(path)
        cols = _footer_columns(html)
        headings = [h for h, _ in cols]
        for heading, links in cols:
            self.assertTrue(links, "%s footer heading %r has no links" % (path, heading))
        # the four dieline/tools headings kept on every shared footer
        if expect_lang_ko:
            for must in ("박스 도면 — 이커머스", "리테일 &amp; 화장품", "선물 &amp; 베이커리", "도구 &amp; 안내"):
                self.assertIn(must, headings, path)
        else:
            for must in ("Dielines — E-commerce", "Retail &amp; Cosmetics", "Gift &amp; Bakery", "Tools &amp; Legal"):
                self.assertIn(must, headings, path)
        dieline_links = [h for _, links in cols for h in links if h.startswith("/dieline/")]
        slugs = [h.split("/dieline/", 1)[1].split("?", 1)[0] for h in dieline_links]
        # every footer dieline link is a verified sellable structure (never Beta / 404)
        self.assertEqual(set(slugs), self.verified, path)
        self.assertFalse(set(slugs) & self.beta, path)
        self.assertEqual(len(slugs), len(set(slugs)), "%s duplicate footer dieline link" % path)
        for h in dieline_links:
            if expect_lang_ko:
                self.assertIn("lang=ko", h, "%s: %s lost lang=ko" % (path, h))
        return cols

    def test_english_footer_columns_are_filled_and_only_sellable(self):
        cols = self._check("/")
        # balanced: no column is a stub — each of the three link columns carries real links
        by_heading = dict(cols)
        ecom = by_heading["Dielines — E-commerce"]
        retail = by_heading["Retail &amp; Cosmetics"]
        gift = by_heading["Gift &amp; Bakery"]
        tools = by_heading["Tools &amp; Legal"]
        self.assertEqual(len(ecom), 5)
        self.assertEqual(len(retail), 5)
        self.assertEqual(len(gift), 6)
        self.assertGreaterEqual(len(tools), 10)

    def test_korean_shared_footer_columns_are_filled_and_only_sellable(self):
        self._check("/pricing?lang=ko", expect_lang_ko=True)

    def test_page_metadata_footer_still_shares_the_same_columns(self):
        for path in ("/dieline/mailer-box", "/pricing", "/terms"):
            self._check(path)

    def test_verified_footer_links_all_resolve(self):
        html = self._get("/")
        for href in sorted({h for _, links in _footer_columns(html) for h in links if h.startswith("/dieline/")}):
            r = APP.test_client().get(href)
            self.assertEqual(r.status_code, 200, href)

    def test_badge_strip_css_unifies_chip_height_without_touching_badges(self):
        css = APP.test_client().get("/static/css/app.css").data.decode("utf-8")
        self.assertIn(".footer-featured > a { display: inline-flex;", css)
        self.assertIn("height: 36px;", css)
        self.assertIn(".footer-featured img { height: 22px; width: auto;", css)
        # badge anchor/img markup remains the directory-issued snippet (no classes/attributes added)
        html = self._get("/")
        self.assertIn('<a href="https://saaslineup.com/product/parceldie?ref=badge" rel="dofollow"><img src="https://saaslineup.com/badge/parceldie.svg" alt="Featured on SaaSLineup" width="160" height="44"></a>', html)


if __name__ == "__main__":
    unittest.main()
