"""Unit tests for the 3D Grid catalogue toggle and the crisp 3D-only thumbnails (2026-12-24).

Covers:
  * GET /thumb3d/<slug>.svg for all 100 structures (200, valid XML, unique, non-empty, no 2D cut lines)
  * GET /thumb3d/p/<slug>.svg for all 100 presets (200, valid XML, unique, non-empty)
  * toggle markup + URL state on /dielines (default 2D + 3D, ?layout=3d, ?layout=both, bad value fallback)
  * ?view=templates&layout=3d swaps to preset 3D-only thumbnails
  * search / category query params are preserved alongside layout
"""
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

_TMP = tempfile.mkdtemp(prefix="parceldie-3dgrid-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "grid.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import thumbs as th  # noqa: E402

APP = A.app
APP.config["TESTING"] = True


class Thumb3dEndpointTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_all_100_structures_return_valid_unique_3d_thumbnails(self):
        svgs = []
        for slug in g.STRUCTURE_ORDER:
            r = self.c.get("/thumb3d/%s.svg" % slug)
            self.assertEqual(r.status_code, 200, slug)
            self.assertEqual(r.mimetype, "image/svg+xml", slug)
            body = r.data.decode("utf-8")
            self.assertTrue(body.startswith("<svg"), slug)
            ET.fromstring(body)  # raises on malformed XML
            self.assertIn('viewBox="0 0 360 270"', body, slug)
            self.assertIn("pd-studio", body, slug)
            self.assertGreater(body.count("<path"), 2, slug)
            self.assertNotIn('<path d=""', body, slug)
            # 3D-only card: no 2D dieline drawing (red cut lines) or caption chrome inside the image
            self.assertNotIn("#e11d48", body.lower(), slug)
            self.assertNotIn("2D DIELINE", body, slug)
            self.assertNotIn("3D FOLDED", body, slug)
            self.assertIn("max-age", r.headers.get("Cache-Control", ""), slug)
            svgs.append(body)
        self.assertEqual(len(svgs), 102)
        self.assertEqual(len(set(svgs)), 102, "3D thumbnails must be unique per structure")

    def test_pillow_box_has_smooth_3d_mesh_and_shadow(self):
        svg = th.thumb3d_svg("pillow-box")
        self.assertGreater(svg.count("<path"), 60)
        self.assertIn("<ellipse", svg)  # studio floor shadow
        self.assertNotIn("<path d=\"\"", svg)

    def test_all_100_presets_return_valid_unique_3d_thumbnails(self):
        svgs = []
        for p in cp.PRESETS:
            r = self.c.get("/thumb3d/p/%s.svg" % p["slug"])
            self.assertEqual(r.status_code, 200, p["slug"])
            self.assertEqual(r.mimetype, "image/svg+xml", p["slug"])
            body = r.data.decode("utf-8")
            ET.fromstring(body)
            self.assertIn("pd-studio", body, p["slug"])
            self.assertGreater(body.count("<path"), 2, p["slug"])
            self.assertNotIn("#e11d48", body.lower(), p["slug"])
            self.assertIn("max-age", r.headers.get("Cache-Control", ""), p["slug"])
            svgs.append(body)
        self.assertEqual(len(svgs), 100)
        self.assertEqual(len(set(svgs)), 100, "3D preset thumbnails must be unique")

    def test_unknown_slugs_404(self):
        self.assertEqual(self.c.get("/thumb3d/not-a-box.svg").status_code, 404)
        self.assertEqual(self.c.get("/thumb3d/p/not-a-preset.svg").status_code, 404)

    def test_preset_3d_thumbnail_reflects_preset_options(self):
        # a windowed preset glazes its window in the 3D-only render
        win = [p for p in cp.PRESETS if "window" in p["features"]][0]
        svg = th.thumb3d_preset_svg(win["slug"])
        self.assertIn(th.WINDOW_FILL, svg, win["slug"])


class CatalogToggleTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_default_catalog_is_still_2d_plus_3d(self):
        html = self.c.get("/dielines").data.decode()
        self.assertIn('data-layout="both"', html)
        self.assertIn('id="layoutToggle"', html)
        self.assertIn('data-layout="both" aria-pressed="true"', html)
        self.assertIn('data-layout="3d" aria-pressed="false"', html)
        self.assertIn("2D + 3D", html)
        self.assertIn("3D Grid", html)
        # 2026-12-27: default view = the public structures (20 = 11 verified + 9 Beta)
        import app as _A
        vis = [x["slug"] for x in _A._structures_public()]
        self.assertEqual(html.count('class="struct-card"'), len(vis))
        self.assertEqual(html.count('loading="lazy"'), 2 * len(vis))  # 2D dieline + PBR 3D per card
        for slug in vis:
            self.assertIn('src="/thumb2d/%s.svg"' % slug, html)
            self.assertIn('src="/static/thumbs_pbr/%s.webp"' % slug, html)
            self.assertIn('data-src-3d="/static/thumbs_pbr/%s.webp"' % slug, html)
        self.assertEqual(len(re.findall(r'src="/thumb2d/[^"]+\.svg"', html)), len(vis))
        self.assertIn("Best Sellers", html)

    def test_layout_3d_renders_big_3d_only_thumbnails(self):
        html = self.c.get("/dielines?view=all&layout=3d").data.decode()
        self.assertIn('data-layout="3d"', html)
        self.assertIn('data-layout="3d" aria-pressed="true"', html)
        self.assertIn('data-layout="both" aria-pressed="false"', html)
        import app as _A
        vis = [x["slug"] for x in _A._structures_public()]
        self.assertEqual(html.count('class="struct-card"'), len(vis))
        self.assertEqual(html.count('loading="lazy"'), len(vis))
        self.assertEqual(len(re.findall(r'src="/static/thumbs_pbr/[^"]+\.webp"', html)), len(vis))
        self.assertEqual(len(re.findall(r'src="/thumb2d/[^"]+\.svg"', html)), 0)
        for slug in vis:
            self.assertIn('src="/static/thumbs_pbr/%s.webp"' % slug, html)
            self.assertIn('data-src-both="/static/thumbs_pbr/%s.webp"' % slug, html)
            self.assertIn('href="/dieline/%s"' % slug, html)
        # search + category tabs still on the page
        self.assertIn('id="catalogSearch"', html)
        self.assertEqual(html.count('role="tab" class="cat-tab'), 8)
        # popular tab also supports the 3D-only grid (visible best sellers count from tab_counts)
        pop3d = self.c.get("/dielines?view=popular&layout=3d").data.decode()
        _popn = _A._visible_tab_counts()["popular"]
        self.assertEqual(pop3d.count('class="struct-card"'), _popn)
        self.assertEqual(len(re.findall(r'src="/static/thumbs_pbr/[^"]+\.webp"', pop3d)), _popn)

    def test_layout_both_explicit_and_bad_value_fallback(self):
        html = self.c.get("/dielines?layout=both").data.decode()
        self.assertIn('data-layout="both"', html)
        self.assertIn('src="/thumb2d/mailer-box.svg"', html)
        self.assertIn('src="/static/thumbs_pbr/mailer-box.webp"', html)
        html2 = self.c.get("/dielines?layout=junk").data.decode()
        self.assertIn('data-layout="both"', html2)
        self.assertIn('src="/thumb2d/mailer-box.svg"', html2)

    def test_layout_3d_keeps_search_and_category_query(self):
        html = self.c.get("/dielines?view=all&layout=3d&category=food&q=clamshell").data.decode()
        self.assertIn('data-layout="3d"', html)
        self.assertIn('class="cat-tab is-active" data-cat="food"', html)
        self.assertEqual(html.count('class="struct-card"'), len(A.VISIBLE_SLUGS))
        m = re.search(r'id="catalogSearch"[^>]*value="([^"]*)"', html)
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), "clamshell")

    def test_templates_view_supports_3d_grid_with_preset_thumbs(self):
        import app as _A
        html = self.c.get("/dielines?view=templates").data.decode()
        self.assertIn('data-layout="both"', html)
        self.assertEqual(html.count('class="struct-card tpl-card"'), len(_A.VISIBLE_PRESETS))
        for p in _A.VISIBLE_PRESETS:
            self.assertIn('src="/thumb2d/p/%s.svg"' % p["slug"], html)
            self.assertIn('data-src-3d="/static/thumbs_pbr/p/%s.webp"' % p["slug"], html)
        html3 = self.c.get("/dielines?view=templates&layout=3d").data.decode()
        self.assertIn('data-layout="3d"', html3)
        self.assertEqual(html3.count('class="struct-card tpl-card"'), len(_A.VISIBLE_PRESETS))
        self.assertEqual(len(re.findall(r'src="/static/thumbs_pbr/p/[^"]+\.webp"', html3)), len(_A.VISIBLE_PRESETS))
        for p in _A.VISIBLE_PRESETS:
            self.assertIn('src="/static/thumbs_pbr/p/%s.webp"' % p["slug"], html3)
            self.assertIn('data-src-both="/static/thumbs_pbr/p/%s.webp"' % p["slug"], html3)

    def test_catalog_js_wires_layout_toggle(self):
        js = self.c.get("/static/js/catalog.js").data.decode()
        self.assertIn(".layout-btn", js)
        self.assertIn("parceldie.catalogLayout", js)
        self.assertIn("data-src-3d", js)  # img.getAttribute('data-src-3d')
        self.assertIn("data-src-both", js)  # img.getAttribute('data-src-both')
        self.assertIn("searchParams.set('layout'", js)
        css = self.c.get("/static/css/app.css").data.decode()
        self.assertIn('.catalog[data-layout="3d"] .struct-grid', css)
        self.assertIn("repeat(4, minmax(0, 1fr))", css)
        self.assertIn(".layout-toggle", css)

    def test_health_still_100_after_change(self):
        j = self.c.get("/api/health").get_json()
        self.assertEqual(j["structures"], 102)
        self.assertEqual(j["templates"], 100)


if __name__ == "__main__":
    unittest.main()
