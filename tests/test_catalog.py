"""Unit tests for the 100-template catalog, the preview fixes and the new base structures (2026-12-24)."""
import json
import math
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

_TMP = tempfile.mkdtemp(prefix="parceldie-cat-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "cat.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import thumbs as th  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

LEGACY_12 = ["mailer-box", "rsc-shipping-box", "tuck-end-carton", "straight-tuck-end", "sleeve-box",
             "two-piece-box", "auto-lock-bottom", "snap-lock-bottom", "pillow-box", "gable-box",
             "display-tray", "hexagon-box"]
NEW_BASES = ["flip-top-box", "drawer-box", "octagon-box", "hsc-box", "suitcase-box"]


class CatalogDataTests(unittest.TestCase):
    def test_exactly_100_unique_templates(self):
        self.assertEqual(len(cp.PRESETS), 100)
        slugs = [p["slug"] for p in cp.PRESETS]
        self.assertEqual(len(set(slugs)), 100, "preset slugs must be unique")
        self.assertEqual(len(cp.PRESET_BY_SLUG), 100)

    def test_seven_categories_all_populated(self):
        cats = [c["id"] for c in g.CATEGORIES if c["id"] != "all"]
        self.assertEqual(len(cats), 7)
        counts = cp.category_counts()
        self.assertEqual(counts["all"], 100)
        self.assertEqual(sum(counts[c] for c in cats), 100)
        for c in cats:
            self.assertGreaterEqual(counts[c], 8, "category %s too thin (%d)" % (c, counts[c]))
        for p in cp.PRESETS:
            self.assertIn(p["category"], cats)

    def test_templates_are_distinct_and_realistic(self):
        sizes = set((p["L"], p["W"], p["H"]) for p in cp.PRESETS)
        self.assertGreaterEqual(len(sizes), 80, "dimensions should differ across templates (%d)" % len(sizes))
        titles = set(p["title"] for p in cp.PRESETS)
        self.assertEqual(len(titles), 100)
        for p in cp.PRESETS:
            self.assertIn(p["board"], g.BOARD_BY_KEY)
            self.assertTrue(p["use"] and len(p["use"]) > 20, p["slug"])
            self.assertTrue(p["title"].strip(), p["slug"])
            # realistic packaging sizes
            self.assertTrue(10 <= p["L"] <= 2000 and 10 <= p["W"] <= 2000 and 10 <= p["H"] <= 2000, p["slug"])

    def test_features_are_spread_across_templates(self):
        feats = {}
        for p in cp.PRESETS:
            for f in p["features"]:
                feats[f] = feats.get(f, 0) + 1
        for f in ("window", "handle", "hang tab", "thumb notch", "tear strip"):
            self.assertGreaterEqual(feats.get(f, 0), 6, "feature %s used by only %d templates" % (f, feats.get(f, 0)))
        no_feat = [p["slug"] for p in cp.PRESETS if not p["features"]]
        self.assertGreater(len(no_feat), 10, "some templates should stay plain")

    def test_every_preset_builds_with_its_options(self):
        for p in cp.PRESETS:
            doc = cp.build_preset_doc(p)
            self.assertTrue(doc["ok"], p["slug"])
            self.assertEqual(doc["structure"], p["structure"])
            self.assertEqual(doc["options"], p["options"], "option dropped for %s" % p["slug"])
            self.assertGreater(doc["stats"]["flat_w"], 20, p["slug"])
            self.assertGreater(doc["stats"]["flat_h"], 20, p["slug"])
            self.assertGreater(len(doc["layers"]["cut"]), 0, p["slug"])
            self.assertIn("model", doc)
            if p["options"]["window_style"] != "none":
                kinds = [h.get("kind") for h in doc["layers"]["holes"]]
                self.assertIn("window", kinds, "window option made no hole: %s" % p["slug"])
            if p["options"]["handle_style"] != "none":
                kinds = [h.get("kind") for h in doc["layers"]["holes"]]
                self.assertIn("handle", kinds, "handle option made no hole: %s" % p["slug"])
            if p["options"]["hang_tab"] != "none":
                kinds = [h.get("kind") for h in doc["layers"]["holes"]]
                self.assertIn("hang", kinds, "hang tab made no hole: %s" % p["slug"])
            if p["options"]["tear_strip"] == "on":
                self.assertGreaterEqual(len(doc["layers"]["perf"]), 1, "tear strip made no perforation: %s" % p["slug"])

    def test_legacy_12_and_new_bases_exist(self):
        for slug in LEGACY_12 + NEW_BASES:
            self.assertIn(slug, g.STRUCTURES, slug)
        self.assertGreaterEqual(len(g.STRUCTURES), 16)
        for slug in NEW_BASES:
            d = cp  # noqa
            m = g.STRUCTURES[slug]
            doc = g.build_dieline(slug, m["default"]["L"], m["default"]["W"], m["default"]["H"])
            self.assertTrue(doc["ok"], slug)
            self.assertGreater(doc["stats"]["flat_w"], 50, slug)
            self.assertGreater(doc["stats"]["flat_h"], 50, slug)

    def test_octagon_derives_across_flats(self):
        doc = g.build_dieline("octagon-box", 180, 166, 70)
        self.assertAlmostEqual(doc["dims"]["across_flats"], 180 * math.cos(math.pi / 8), places=1)
        doc2 = g.build_dieline("hexagon-box", 150, 130, 70)
        self.assertAlmostEqual(doc2["dims"]["across_flats"], 150 * math.sqrt(3) / 2, places=1)

    def test_new_bases_fold_closed_to_expected_size(self):
        tube = {"rsc-shipping-box", "gable-box", "display-tray", "tuck-end-carton", "straight-tuck-end",
                "auto-lock-bottom", "snap-lock-bottom", "suitcase-box", "hsc-box"}
        for slug in NEW_BASES:
            for board in ("fc350", "eflute", "bflute"):
                doc = g.build_dieline(slug, 120, 90, 60, board=board)
                if doc["model"]["type"] != "rig":
                    continue
                from test_3d_orientation import _world_faces, _coplanar_overlaps
                w = _world_faces(doc)
                self.assertEqual(_coplanar_overlaps(w), [], "%s %s coplanar overlap" % (slug, board))
                pts = [p for pts_ in w.values() for p in pts_]
                t = doc["params"]["t"]
                span_x = max(p[0] for p in pts) - min(p[0] for p in pts)
                span_y = max(p[1] for p in pts) - min(p[1] for p in pts)
                if slug == "drawer-box":
                    self.assertLess(abs(span_x - (120 + 2 * t + 1.5)), 6, "drawer sleeve outer L")
                    self.assertLess(abs(span_y - (90 + 2 * t + 1.5)), 6, "drawer sleeve outer W")
                elif slug == "octagon-box":
                    self.assertLess(abs(span_x - (120 + t)), 8, "octagon closed X %.1f" % span_x)
                    self.assertLess(abs(span_y - (120 + t)), 8, "octagon closed Y %.1f" % span_y)
                else:
                    self.assertLess(abs(span_x - (120 + t)), 8, "%s closed X %.1f" % (slug, span_x))
                    self.assertLess(abs(span_y - (90 + t)), 8, "%s closed Y %.1f" % (slug, span_y))


class PreviewFixTests(unittest.TestCase):
    def test_pillow_outline_is_one_clean_loop_without_slit(self):
        """Root-cause guard: the old pillow polygon dropped arc endpoints and left a V-shaped slit."""
        res = g._build_pillow(150, 80, 35, 0.5)
        front = next(f for f in res["faces"] if f["id"] == "front")
        back = next(f for f in res["faces"] if f["id"] == "back")
        # right and left ridge corners are present in both panels
        for poly in (front["poly"], back["poly"]):
            pts = set((round(x, 3), round(y, 3)) for x, y in poly)
            self.assertIn((19.5, 90.347), pts)
            self.assertIn((169.5, 90.347), pts)
        # the shared ridge edge is straight: consecutive points at y = P span the whole width
        doc = g.build_dieline("pillow-box", 150, 80, 35)
        self.assertEqual(len(doc["layers"]["cut"]), 1, "pillow outline must be a single closed loop")
        self.assertGreater(len(doc["layers"]["cut"][0]["points"]), 50)

    def test_pillow_thumbnail_has_folded_3d(self):
        svg = th.thumb_svg("pillow-box")
        self.assertIn("3D FOLDED", svg)
        self.assertGreater(svg.count("<path"), 60, "pillow 3D mesh missing from thumbnail")
        self.assertNotIn("<path d=\"\"", svg)

    def test_every_thumbnail_has_2d_and_3d_and_is_valid_xml(self):
        import xml.etree.ElementTree as ET
        for slug in g.STRUCTURE_ORDER:
            svg = th.thumb_svg(slug)
            ET.fromstring(svg)  # raises if malformed
            self.assertIn("2D DIELINE", svg, slug)
            self.assertIn("3D FOLDED", svg, slug)
            paths = svg.count("<path")
            self.assertGreater(paths, 5, slug)
        for p in cp.PRESETS:
            svg = th.thumb_preset_svg(p["slug"])
            ET.fromstring(svg)
            self.assertIn("3D FOLDED", svg, p["slug"])
            self.assertGreater(svg.count("<path"), 5, p["slug"])
            if "window" in p["features"]:
                # windows on the visible face are glazed in the 3D thumbnail
                self.assertIn("#9fc9d8", svg, "window not visible in thumbnail: %s" % p["slug"])

    def test_thumbnail_markup_escapes_quotes(self):
        svg = th.thumb_preset_svg("pizza-box-12")
        self.assertIn("&quot;", svg)
        import xml.etree.ElementTree as ET
        ET.fromstring(svg)

    def test_large_blank_margin_scales_for_dimension_text(self):
        rsc = g.build_dieline("rsc-shipping-box", 300, 200, 150)
        small = g.build_dieline("tuck-end-carton", 60, 40, 120)
        self.assertGreater(rsc["sheet"]["margin"], 20)
        self.assertLessEqual(rsc["sheet"]["margin"], 30)
        self.assertGreaterEqual(small["sheet"]["margin"], 10)

    def test_multi_part_blank_has_part_labels_and_gap(self):
        doc = g.build_dieline("two-piece-box", 180, 120, 60)
        labels = [a["text"] for a in doc["layers"]["annotations"] if a["kind"] == "text"]
        self.assertIn("BASE / TRAY", labels)
        self.assertIn("LID", labels)
        # the base and lid tiles must not touch or overlap
        parts = {}
        for lp in doc["layers"]["cut"]:
            xs = [p[0] for p in lp["points"]]
            parts.setdefault(lp["part"], []).extend(xs)
        self.assertLess(max(parts["base"]), min(parts["lid"]))
        self.assertGreaterEqual(min(parts["lid"]) - max(parts["base"]), 20.0)

    def test_snap_lock_dust_flaps_never_overlap(self):
        from test_3d_orientation import _world_faces, _coplanar_overlaps
        for dims in ((70, 70, 90), (100, 80, 60), (120, 120, 200)):
            doc = g.build_dieline("snap-lock-bottom", *dims)
            self.assertEqual(_coplanar_overlaps(_world_faces(doc)), [], str(dims))


class CatalogPageTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_default_catalog_shows_public_structures(self):
        # 2026-12-26 cleanup + 2026-12-27 reopen batch 1: /dielines default = ALL public
        # structures (11 verified + 9 Beta / preview only), income order — hidden structures gone.
        import app as _A
        html = self.c.get("/dielines").data.decode()
        self.assertEqual(html.count('class="struct-card"'), len(_A.VISIBLE_SLUGS))
        self.assertEqual(html.count('class="struct-card tpl-card"'), 0)
        self.assertEqual([m for m in re.findall(r'data-slug="([^"]+)"', html)], [x["slug"] for x in _A._structures_public()])
        self.assertEqual(html.count('role="tab" class="cat-tab'), 8)  # All + 7 categories
        self.assertIn("All structures", html)
        self.assertIn("Best Sellers", html)
        self.assertIn("Templates", html)
        self.assertIn(">%d<" % len(_A.VISIBLE_SLUGS), html)
        self.assertIn(">%d<" % len(_A.VISIBLE_PRESETS), html)
        for cat in [c["id"] for c in g.CATEGORIES]:
            self.assertIn('data-cat="%s"' % cat, html)
        for slug in _A.VISIBLE_SLUGS:
            self.assertIn('href="/dieline/%s"' % slug, html)
            self.assertIn('src="/thumb2d/%s.svg"' % slug, html)
            self.assertIn('src="/static/thumbs_pbr/%s.webp"' % slug, html)
            self.assertIn(g.STRUCTURES[slug]["name"].replace("&", "&amp;"), html)
        # hidden / unfinished structures (Tall Cake Carrier, ...) never show up
        for slug in ("cake-carrier-tall", "magnetic-book-box", "heart-box", "vinyl-lp-mailer"):
            self.assertNotIn('data-slug="%s"' % slug, html)
        self.assertNotIn("cake-carrier-tall", html)
        for bad in ("102", "100 templates", "100 ready"):
            self.assertNotIn(bad, html)

    def test_all_view_matches_the_public_catalog(self):
        html = self.c.get("/dielines?view=all").data.decode()
        import app as _A
        self.assertEqual(html.count('class="struct-card"'), len(_A.VISIBLE_SLUGS))
        self.assertIn("<strong>%d</strong>" % len(_A.VISIBLE_SLUGS), html)
        slugs = re.findall(r'data-slug="([^"]+)"', html)
        self.assertEqual(slugs, [x["slug"] for x in _A._structures_public()])
        for slug in _A.VISIBLE_SLUGS:
            self.assertIn('href="/dieline/%s"' % slug, html)
            self.assertIn('src="/thumb2d/%s.svg"' % slug, html)
        # legacy ?view=structures alias still works
        legacy = self.c.get("/dielines?view=structures").data.decode()
        self.assertEqual(legacy.count('class="struct-card"'), len(_A.VISIBLE_SLUGS))
        # best-sellers tab = visible top tier only
        pop_html = self.c.get("/dielines?view=popular").data.decode()
        self.assertEqual(pop_html.count('class="struct-card"'), _A._visible_tab_counts()["popular"])
        self.assertNotIn('data-slug="cake-popup-handle-box"', pop_html)

    def test_templates_view_keeps_public_ready_size_templates(self):
        # 2026-12-27: templates built on the public structures (verified + Beta preview) are listed.
        import app as _A
        html = self.c.get("/dielines?view=templates").data.decode()
        self.assertIn("ready-to-customize size templates", html)
        self.assertIn("<strong>%d</strong>" % len(_A.VISIBLE_PRESETS), html)
        self.assertEqual(html.count('class="struct-card tpl-card"'), len(_A.VISIBLE_PRESETS))
        for p in _A.VISIBLE_PRESETS:
            self.assertIn('href="/template/%s"' % p["slug"], html)
            self.assertIn('src="/thumb2d/p/%s.svg"' % p["slug"], html)
            self.assertIn(p["title"].replace("&", "&amp;").replace('"', "&#34;"), html)
        hidden_presets = [p["slug"] for p in cp.PRESETS if p["structure"] not in _A.CATALOG_VISIBLE]
        self.assertTrue(hidden_presets)
        for slug in hidden_presets[:10]:
            self.assertNotIn('href="/template/%s"' % slug, html)
        self.assertNotIn("100 sizes", html)

    def test_search_attributes_cover_name_code_use_feature(self):
        html = self.c.get("/dielines?view=all").data.decode()
        m = re.search(r'data-slug="mailer-box"[^>]*data-search="([^"]+)"', html)
        self.assertTrue(m)
        hay = m.group(1).lower()
        for kw in ("mailer", "roll-end", "ecommerce", "200 x 150 x 50", "fefco 0427"):
            self.assertIn(kw, hay)
        m1 = re.search(r'data-slug="full-overlap-rsc"[^>]*data-search="([^"]+)"', html)
        self.assertTrue(m1)
        for kw in ("fefco 0203", "shipping", "overlap"):
            self.assertIn(kw, m1.group(1).lower())
        html2 = self.c.get("/dielines?view=templates").data.decode()
        m = re.search(r'data-slug="pizza-box-12"[^>]*data-search="([^"]+)"', html2)
        self.assertTrue(m)
        for kw in ("pizza", "flip-top", "fefco", "food", "305 x 305 x 45"):
            self.assertIn(kw, m.group(1).lower())
        m2 = re.search(r'data-slug="mailer-window-220"[^>]*data-search="([^"]+)"', html2)
        self.assertTrue(m2)
        for kw in ("window", "mailer", "ecommerce"):
            self.assertIn(kw, m2.group(1).lower())

    def test_all_template_pages_open_preloaded(self):
        for p in cp.PRESETS:
            r = self.c.get("/template/%s" % p["slug"])
            self.assertEqual(r.status_code, 200, p["slug"])
            html = r.data.decode()
            m = re.search(r'<script id="pageData" type="application/json">(.*?)</script>', html, re.S)
            self.assertIsNotNone(m, p["slug"])
            data = json.loads(m.group(1))
            self.assertEqual(data["slug"], p["structure"], p["slug"])
            self.assertEqual(data["preset"], p["slug"])
            self.assertEqual(data["pre"]["opt"], p["options"], p["slug"])
            self.assertEqual(data["doc"]["options"], p["options"], p["slug"])
            inner = data["doc"]["dims"]["inner"]
            self.assertEqual((inner["L"], inner["H"]), (p["L"], p["H"]), p["slug"])
            if p["structure"] not in ("hexagon-box", "octagon-box"):
                self.assertEqual(inner["W"], p["W"], p["slug"])
            self.assertIn(p["board"], html)
            # alias URL /dieline/<preset-slug> works too
            self.assertEqual(self.c.get("/dieline/%s" % p["slug"]).status_code, 200, p["slug"])
        self.assertEqual(self.c.get("/template/does-not-exist").status_code, 404)

    def test_legacy_12_urls_still_work(self):
        for slug in LEGACY_12:
            r = self.c.get("/dieline/%s" % slug)
            self.assertEqual(r.status_code, 200, slug)
            html = r.data.decode()
            self.assertNotIn('"preset": "', html)
        self.assertEqual(self.c.get("/dieline/unknown-box").status_code, 404)

    def test_sitemap_lists_all_templates(self):
        import app as _A
        xml = self.c.get("/sitemap.xml").data.decode()
        for p in _A.VISIBLE_PRESETS:
            self.assertIn("/template/%s<" % p["slug"], xml, p["slug"])
        for slug in _A.VISIBLE_SLUGS:
            self.assertIn("/dieline/%s<" % slug, xml)
        hidden = [p["slug"] for p in cp.PRESETS if p["structure"] not in _A.CATALOG_VISIBLE]
        for slug in hidden[:5]:
            self.assertNotIn("/template/%s<" % slug, xml)

    def test_unpaid_exports_still_402_for_new_bases(self):
        from dieline import production_spec as _spec
        for slug in ("flip-top-box", "drawer-box", "octagon-box", "hsc-box", "suitcase-box"):
            m = g.STRUCTURES[slug]
            qs = "L=%s&W=%s&H=%s&board=%s&bleed=3" % (m["default"]["L"], m["default"]["W"], m["default"]["H"], m["board"])
            beta = _spec.gate_for(slug, g.STRUCTURES)["beta"]
            for fmt in ("svg", "pdf", "ai", "dxf"):
                r = self.c.get("/api/export/%s/%s?%s" % (slug, fmt, qs))
                # Phase 0 sales gate: unverified (beta) structures are 403, verified need a pass (402)
                self.assertEqual(r.status_code, 403 if beta else 402, "%s %s" % (slug, fmt))
            r = self.c.post("/api/export/%s/pdf?%s" % (slug, qs), json={"mode": "dieline", "sheet": "single"})
            self.assertEqual(r.status_code, 403 if beta else 402, "%s print pdf" % slug)

    def test_health_reports_catalog(self):
        j = self.c.get("/api/health").get_json()
        self.assertEqual(j["templates"], 100)
        self.assertEqual(j["structures"], 102)
        self.assertEqual(j["structures"], len(g.STRUCTURES))


if __name__ == "__main__":
    unittest.main()
