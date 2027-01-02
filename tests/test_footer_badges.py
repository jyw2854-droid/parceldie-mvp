"""Footer "Featured on" badge strip: exact directory badge snippets on every page.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_footer_badges -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-badges-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

# Exact snippets issued by each directory's badge box (2026-12-24).
BADGES = [
    # (name, anchor opening tag fragment, img src, img alt)
    ("saaslineup",
     '<a href="https://saaslineup.com/product/parceldie?ref=badge" rel="dofollow">',
     "https://saaslineup.com/badge/parceldie.svg",
     'alt="Featured on SaaSLineup"'),
    ("huzzler",
     '<a href="https://huzzler.so/products/dgV8rA3A4J/parceldie-com?utm_source=huzzler_product_website&utm_medium=badge&utm_campaign=free_listing" target="_blank" rel="noopener noreferrer">',
     "https://huzzler.so/assets/images/embeddable-badges/featured.png",
     'alt="Huzzler Embed Badge"'),
    ("startupinspire",
     '<a href="https://www.startupinspire.com" target="_blank">',
     "https://www.startupinspire.com/images/badge_2.svg",
     'alt="Featured on Startup Inspire"'),
    # 2027-01-02: Product Hunt official "Find us on Product Hunt" embed (post_id 1380135)
    # and LaunchNest "Listed on" embed (badge required for the free listing).
    ("producthunt",
     '<a href="https://www.producthunt.com/products/parceldie?embed=true&utm_source=badge-featured&utm_medium=badge&utm_campaign=badge-parceldie" target="_blank" rel="noopener noreferrer">',
     "https://api.producthunt.com/widgets/embed-image/v1/featured.svg?post_id=1380135&theme=dark",
     'alt="ParcelDie - Free DIM weight calculator + 29 box dielines in 3D | Product Hunt"'),
    ("indiehustles",
     '<a href="https://indiehustles.com" target="_blank" title="Featured on Indie Hustles">',
     "https://indiehustles.com/badge/featured-dark.svg",
     'alt="Featured on Indie Hustles"'),
    ("fazier",
     '<a href="https://fazier.com/launches/parceldie.com" target="_blank">',
     "https://fazier.com/api/v1//public/badges/launch_badges.svg?badge_type=launched&theme=light",
     'alt="Fazier badge"'),
    ("launchnest",
     '<a href="https://launchnest.io/p/parceldie" target="_blank">',
     "https://launchnest.io/badge/parceldie.svg?variant=listed",
     'alt="ParcelDie on LaunchNest"'),
]

IMG_HOSTS = (
    "https://saaslineup.com",
    "https://huzzler.so",
    "https://www.startupinspire.com",
    "https://api.producthunt.com",
    "https://indiehustles.com",
    "https://fazier.com",
    "https://launchnest.io",
)


class FooterBadgeTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_home_has_exactly_one_clean_badge_strip(self):
        html = self.c.get("/").data.decode("utf-8")
        self.assertEqual(html.count('class="wrap footer-featured"'), 1)
        self.assertIn(">Featured on<", html)
        # The strip sits after the link columns and before the legal line.
        self.assertLess(html.index('class="wrap footer-grid"'), html.index('class="wrap footer-featured"'))
        self.assertLess(html.index('class="wrap footer-featured"'), html.index('class="wrap footer-bottom"'))

    def test_strip_carries_exactly_seven_badges(self):
        html = self.c.get("/").data.decode("utf-8")
        strip = html.split('class="wrap footer-featured"', 1)[1].split('class="wrap footer-bottom"', 1)[0]
        self.assertEqual(len(BADGES), 7)
        self.assertEqual(strip.count("<a "), 7)

    def test_dead_startups_lab_badge_is_removed(self):
        html = self.c.get("/").data.decode("utf-8")
        self.assertNotIn("startupslab", html.lower())

    def test_launchnest_badge_link_is_followable(self):
        # LaunchNest only verifies the free listing when the badge link is not
        # marked nofollow / sponsored / ugc, so the anchor must stay plain.
        html = self.c.get("/").data.decode("utf-8")
        self.assertIn('<a href="https://launchnest.io/p/parceldie" target="_blank"><img src="https://launchnest.io/badge/parceldie.svg?variant=listed"', html)

    def test_each_badge_keeps_exact_href_src_and_alt(self):
        html = self.c.get("/").data.decode("utf-8")
        for name, anchor, src, alt in BADGES:
            with self.subTest(name=name):
                self.assertIn(anchor, html)
                self.assertIn('src="%s"' % src, html)
                self.assertIn(alt, html)
                self.assertEqual(html.count('src="%s"' % src), 1, name)

    def test_badges_render_on_shared_english_pages(self):
        for path in ("/pricing", "/dieline/mailer-box", "/terms", "/privacy"):
            html = self.c.get(path).data.decode("utf-8")
            self.assertIn("https://saaslineup.com/badge/parceldie.svg", html, path)

    def test_korean_standalone_page_keeps_its_own_footer(self):
        html = self.c.get("/ko").data.decode("utf-8")
        self.assertNotIn("footer-featured", html)
        self.assertIn("mailto:support@parceldie.com", html)

    def test_footer_links_and_support_email_still_intact(self):
        html = self.c.get("/").data.decode("utf-8")
        self.assertIn('<a href="/ko" hreflang="ko" lang="ko">한국어</a>', html)
        self.assertIn('<a href="/terms">Terms of use</a>', html)
        self.assertIn('<a href="/privacy">Privacy</a>', html)
        self.assertIn('<a href="/pricing">Pricing</a>', html)
        self.assertIn("mailto:support@parceldie.com", html)
        self.assertIn("Tolerance disclaimer", html)
        self.assertIn("No auto-renewal. No advertising or own analytics cookies.", html)

    def test_csp_allows_badge_image_hosts(self):
        r = self.c.get("/")
        csp = r.headers.get("Content-Security-Policy", "")
        self.assertIn("img-src 'self' data: blob:", csp)
        for host in IMG_HOSTS:
            self.assertIn(host, csp, host)


if __name__ == "__main__":
    unittest.main()
