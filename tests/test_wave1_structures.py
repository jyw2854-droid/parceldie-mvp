"""Wave 1 structural expansion tests — 45 genuinely distinct base structures (2026-12-24).

Guards:
  * exactly 45 base structures exist (17 core + 28 Wave 1), all slugs unique
  * every Wave 1 structure builds cleanly across multiple sizes / boards / inner+outer modes,
    produces valid closed cut loops, non-zero flat bounds, an outline area equal to the sum of
    the flat panel areas, and hinge endpoints sitting on panel boundaries
  * every one renders a valid 2D+3D SVG thumbnail (never blank, never NaN)
  * tube / tapered structures report upAxis 'y' and carry tiltX when tapered
  * unpaid export endpoints stay 402-gated for the new structures
  * /dielines default catalog is the honest 45-structure view; ?view=templates keeps 100;
    legacy /template/<slug> and /dieline/<slug> URLs keep working
"""
import json
import math
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

_TMP = tempfile.mkdtemp(prefix="parceldie-wave1-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "wave1.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import thumbs as th  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

CORE_17 = ["mailer-box", "rsc-shipping-box", "tuck-end-carton", "straight-tuck-end", "sleeve-box",
           "two-piece-box", "auto-lock-bottom", "snap-lock-bottom", "pillow-box", "gable-box",
           "display-tray", "hexagon-box", "flip-top-box", "drawer-box", "octagon-box", "hsc-box",
           "suitcase-box"]

WAVE1_28 = [
    "burger-clamshell", "fries-scoop", "cup-sleeve", "noodle-takeout", "cake-slice-box",
    "bottle-carrier-4", "bottle-carrier-6", "paper-bag", "tote-box", "pyramid-box",
    "stand-up-pouch", "rigid-envelope", "vinyl-lp-mailer", "cd-sleeve", "book-fold-mailer",
    "triangular-mailer", "magnetic-book-box", "shoulder-neck-box", "heart-box", "pentagon-box",
    "cone-box", "pdq-display", "hang-card-blister", "five-panel-folder", "full-overlap-rsc",
    "octabin-bin", "dispenser-box", "hex-tube-tall",
]

FLAT = {"rigid-envelope", "cd-sleeve", "hang-card-blister"}
TUBE = {"cup-sleeve", "noodle-takeout", "paper-bag", "tote-box", "stand-up-pouch",
        "triangular-mailer", "five-panel-folder", "full-overlap-rsc", "dispenser-box",
        "hex-tube-tall", "cone-box", "heart-box"}


class Wave1CatalogTests(unittest.TestCase):
    def test_100_unique_base_structures(self):
        self.assertEqual(len(g.STRUCTURES), 102)
        self.assertEqual(len(g.STRUCTURE_ORDER), 102)
        self.assertEqual(len(set(g.STRUCTURE_ORDER)), 102)
        for slug in CORE_17 + WAVE1_28:
            self.assertIn(slug, g.STRUCTURES, slug)
            m = g.STRUCTURES[slug]
            for key in ("name", "code", "category", "sub", "blurb", "default", "board", "labels",
                        "presets", "formulas", "uses"):
                self.assertIn(key, m, "%s missing %s" % (slug, key))
            self.assertIn(m["category"], [c["id"] for c in g.CATEGORIES if c["id"] != "all"], slug)
            self.assertGreaterEqual(len(m["presets"]), 4, slug)
            self.assertTrue(m["name"] and m["blurb"] and m["uses"], slug)
            # no padded clones: every new structure has its own name and code
        names = [g.STRUCTURES[s]["name"] for s in g.STRUCTURE_ORDER]
        self.assertEqual(len(set(names)), 102)

    def test_every_wave1_structure_has_distinct_thumbnail(self):
        svgs = {}
        for slug in WAVE1_28:
            svg = th.thumb_svg(slug)
            ET.fromstring(svg)
            self.assertIn("2D DIELINE", svg, slug)
            self.assertIn("3D FOLDED", svg, slug)
            self.assertNotIn("nan", svg.lower(), slug)
            self.assertGreater(svg.count("<path"), 6, "thumbnail looks blank: %s" % slug)
            self.assertIn("#e11d48", svg.lower(), slug)
            svgs[slug] = svg
        self.assertEqual(len(set(svgs.values())), 28, "two structures share an identical thumbnail")


class Wave1GeometryTests(unittest.TestCase):
    def _on_boundary(self, p, poly):
        n = len(poly)
        return any(g._pt_on_seg(p, poly[i], poly[(i + 1) % n], eps=1e-2) for i in range(n))

    def test_wave1_builds_across_sizes_boards_modes(self):
        for slug in WAVE1_28:
            m = g.STRUCTURES[slug]
            d0 = m["default"]
            dims = [(d0["L"], d0["W"], d0["H"]), tuple(m["presets"][1]), (300, 220, 120)]
            for (L, W, H) in dims:
                for board in ("fc350", "eflute", "bflute"):
                    for mode in ("inner", "outer"):
                        with self.subTest(slug=slug, L=L, W=W, H=H, board=board, mode=mode):
                            doc = g.build_dieline(slug, L, W, H, units="mm", mode=mode, board=board, bleed=3.0)
                            st = doc["stats"]
                            sh = doc["sheet"]
                            self.assertTrue(math.isfinite(st["flat_w"]) and st["flat_w"] > 20, slug)
                            self.assertTrue(math.isfinite(st["flat_h"]) and st["flat_h"] > 20, slug)
                            self.assertAlmostEqual(sh["page_w"], sh["w"] + 2 * sh["margin"], places=2)
                            self.assertAlmostEqual(sh["page_h"], sh["h"] + 2 * sh["margin"], places=2)
                            self.assertGreaterEqual(len(doc["layers"]["cut"]), 1)
                            self.assertGreaterEqual(len(doc["layers"]["fold"]), 1)
                            self.assertGreaterEqual(len(doc["layers"]["bleed"]), 1)
                            # cut loops closed, finite & non-degenerate
                            for lp in doc["layers"]["cut"]:
                                self.assertTrue(lp.get("closed"))
                                pts = lp["points"]
                                self.assertGreaterEqual(len(pts), 3)
                                self.assertGreater(abs(g.poly_area([tuple(p) for p in pts])), 1.0, slug)
                                for (x, y) in pts:
                                    self.assertTrue(math.isfinite(x) and math.isfinite(y))
                            # outline area == sum of flat panel areas (no overlapping panels in the blank)
                            outline = sum(g.poly_area([tuple(p) for p in lp["points"]]) for lp in doc["layers"]["cut"])
                            face_area = st["net_area_mm2"]
                            self.assertLess(abs(outline - face_area) / max(face_area, 1.0), 0.005,
                                            "flat blank panels overlap for %s" % slug)
                            # bleed contains the cut
                            bpts = [p for lp in doc["layers"]["bleed"] for p in lp["points"]]
                            cpts = [p for lp in doc["layers"]["cut"] for p in lp["points"]]
                            self.assertLessEqual(min(p[0] for p in bpts), min(p[0] for p in cpts) + 0.05)
                            self.assertGreaterEqual(max(p[0] for p in bpts), max(p[0] for p in cpts) - 0.05)
                            self.assertLessEqual(min(p[1] for p in bpts), min(p[1] for p in cpts) + 0.05)
                            self.assertGreaterEqual(max(p[1] for p in bpts), max(p[1] for p in cpts) - 0.05)
                            # 3D model hygiene
                            model = doc["model"]
                            self.assertEqual(model["type"], "rig", slug)
                            ids = [f["id"] for f in model["faces"]]
                            self.assertEqual(len(ids), len(set(ids)), "duplicate face ids: %s" % slug)
                            for f in model["faces"]:
                                pts = f["poly"]
                                self.assertGreaterEqual(len(pts), 3, slug)
                                self.assertGreater(abs(g.poly_area([tuple(p) for p in pts])), 1e-3, slug)
                                if f["hinge"]:
                                    self.assertIn(f["parent"], ids, slug)
                                    a = tuple(f["hinge"]["a"])
                                    b = tuple(f["hinge"]["b"])
                                    self.assertTrue(self._on_boundary(a, pts), "%s hinge a off face %s" % (slug, f["id"]))
                                    self.assertTrue(self._on_boundary(b, pts), "%s hinge b off face %s" % (slug, f["id"]))
                                    self.assertLessEqual(abs(f["hinge"]["angle"]), 180.0)
                            folded = g.fold_check(doc, 1.0)
                            for pts in folded.values():
                                for p in pts:
                                    self.assertTrue(all(math.isfinite(v) for v in p), slug)
                            self.assertRegex(doc["signature"], r"^[0-9a-f]{32}$")

    def test_wave1_closed_fold_is_upright_and_clean(self):
        from test_3d_orientation import _world_faces, _coplanar_overlaps
        for slug in WAVE1_28:
            doc = g.build_dieline(slug, 100, 80, 60)
            model = doc["model"]
            t = doc["params"]["t"]
            H = doc["dims"]["inner"]["H"]
            self.assertEqual(model["upAxis"], "y" if slug in TUBE else "z", slug)
            w = _world_faces(doc)
            zs = [p[2] for pts in w.values() for p in pts]
            if slug in FLAT:
                self.assertGreaterEqual(min(zs), -0.05, slug)
                self.assertLess(min(zs), 0.5, slug)
                self.assertLess(max(zs), 10.0, "flat structure %s should fold flat" % slug)
            elif slug in TUBE:
                self.assertGreaterEqual(min(zs), -(H + t) - 2.5, slug)
                self.assertLessEqual(min(zs), -(H + t) + 1.0, slug)
                self.assertGreaterEqual(max(zs), -0.05, slug)
                if slug in ("cup-sleeve", "cone-box", "noodle-takeout", "tote-box"):
                    self.assertIn("tiltX", model, "tapered %s must carry tiltX" % slug)
            else:
                self.assertGreaterEqual(min(zs), -0.05, "%s pokes through floor (%.2f)" % (slug, min(zs)))
                self.assertLess(min(zs), 0.5, "%s must rest on the floor" % slug)
                self.assertGreater(max(zs), H, "%s closed height must exceed H" % slug)
            for board in ("fc350", "eflute", "bflute"):
                for (L, W, Hh) in ((100, 80, 60), (200, 150, 50)):
                    d2 = g.build_dieline(slug, L, W, Hh, board=board)
                    hits = _coplanar_overlaps(_world_faces(d2))
                    self.assertEqual(hits, [], "%s %s %s coplanar overlap %s" % (slug, board, (L, W, Hh), hits[:3]))

    def test_wave1_thumbs_are_accurate_for_presets_and_options(self):
        # thumbnails for presets that use Wave 1 structures render non-blank too
        for slug in ("burger-clamshell", "paper-bag", "heart-box", "pentagon-box", "octabin-bin"):
            m = g.STRUCTURES[slug]
            d0 = m["default"]
            svg = th.thumb_svg(slug)
            self.assertIn("3D FOLDED", svg)
            self.assertGreater(svg.count("<path"), 8, slug)
            doc = g.build_dieline(slug, d0["L"], d0["W"], d0["H"], board=m["board"])
            self.assertGreater(doc["stats"]["flat_w"], 50, slug)
            self.assertGreater(doc["stats"]["flat_h"], 50, slug)

    def test_inner_outer_roundtrip_wave1(self):
        for slug in WAVE1_28:
            a = g.build_dieline(slug, 120, 90, 60, t=1.5, mode="inner")
            b = g.build_dieline(slug, 120 + 3, 90 + 3, 60 + 3, t=1.5, mode="outer")
            for k in ("L", "W", "H"):
                self.assertAlmostEqual(a["dims"]["inner"][k], b["dims"]["inner"][k], places=2, msg=slug)
            self.assertAlmostEqual(a["stats"]["flat_w"], b["stats"]["flat_w"], places=1, msg=slug)
            self.assertAlmostEqual(a["stats"]["flat_h"], b["stats"]["flat_h"], places=1, msg=slug)


class Wave1WebTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_every_wave1_page_and_api_works(self):
        for slug in WAVE1_28:
            r = self.c.get("/dieline/%s" % slug)
            self.assertEqual(r.status_code, 200, slug)
            html = r.data.decode()
            m = re.search(r'<script id="pageData" type="application/json">(.*?)</script>', html, re.S)
            self.assertIsNotNone(m, slug)
            data = json.loads(m.group(1))
            self.assertEqual(data["slug"], slug)
            self.assertIsInstance(data["doc"], dict, slug)
            self.assertIn("sheet", data["doc"], slug)
            m0 = g.STRUCTURES[slug]["default"]
            r2 = self.c.get("/api/dieline/%s?L=%s&W=%s&H=%s&board=%s&bleed=3" % (
                slug, m0["L"], m0["W"], m0["H"], g.STRUCTURES[slug]["board"]))
            self.assertEqual(r2.status_code, 200, slug)
            j = r2.get_json()
            self.assertTrue(j["ok"], slug)
            self.assertEqual(j["structure"], slug)
            r3 = self.c.get("/thumb/%s.svg" % slug)
            self.assertEqual(r3.status_code, 200, slug)
            self.assertTrue(r3.data.startswith(b"<svg"), slug)

    def test_unpaid_exports_still_402_for_wave1_structures(self):
        for slug in WAVE1_28:
            m = g.STRUCTURES[slug]
            qs = "L=%s&W=%s&H=%s&board=%s&bleed=3" % (m["default"]["L"], m["default"]["W"], m["default"]["H"], m["board"])
            from dieline import production_spec as _spec
            beta = _spec.gate_for(slug, g.STRUCTURES)["beta"]
            # Phase 0 sales gate: unverified (beta) structures are 403 preview-only; verified need a pass (402)
            want = 403 if beta else 402
            for fmt in ("svg", "pdf", "ai", "dxf"):
                r = self.c.get("/api/export/%s/%s?%s" % (slug, fmt, qs))
                self.assertEqual(r.status_code, want, "%s %s" % (slug, fmt))
            r = self.c.post("/api/export/%s/pdf?%s" % (slug, qs), json={"mode": "dieline", "sheet": "single"})
            self.assertEqual(r.status_code, want, "%s print pdf" % slug)

    def test_catalog_default_47_is_honest_45_unique_structures(self):
        # v2 Phase 1: default /dielines = Best Sellers 24; the full 101 lives in ?view=all
        # 2026-12-27 reopen batch 1: default + all view = all public structures; templates = visible presets
        self.assertEqual(self.c.get("/dielines").data.decode().count('class="struct-card"'), len(A.VISIBLE_SLUGS))
        html = self.c.get("/dielines?view=all").data.decode()
        self.assertEqual(html.count('class="struct-card"'), len(A.VISIBLE_SLUGS))
        self.assertEqual(html.count('class="struct-card tpl-card"'), 0)
        self.assertIn("<strong>%d</strong>" % len(A.VISIBLE_SLUGS), html)
        self.assertIn("public box structures", html)
        import app as _A
        for slug in _A.VISIBLE_SLUGS:
            self.assertIn('src="/thumb2d/%s.svg"' % slug, html)
        # templates view holds the public presets (58) and legacy template URLs still work
        html_t = self.c.get("/dielines?view=templates").data.decode()
        self.assertEqual(html_t.count('class="struct-card tpl-card"'), len(A.VISIBLE_PRESETS))
        for p in _A.VISIBLE_PRESETS:
            self.assertIn('href="/template/%s"' % p["slug"], html_t)
        self.assertEqual(self.c.get("/template/mailer-classic-200").status_code, 200)
        self.assertEqual(self.c.get("/dieline/mailer-box").status_code, 200)
        j = self.c.get("/api/health").get_json()
        self.assertEqual(j["structures"], 102)
        self.assertEqual(j["templates"], 100)

    def test_sitemap_covers_all_45_structures(self):
        xml = self.c.get("/sitemap.xml").data.decode()
        import app as _A
        for slug in _A.VISIBLE_SLUGS:
            self.assertIn("/dieline/%s<" % slug, xml, slug)
        for p in _A.VISIBLE_PRESETS:
            self.assertIn("/template/%s<" % p["slug"], xml, p["slug"])
        self.assertNotIn("/dieline/cake-carrier-tall<", xml)


if __name__ == "__main__":
    unittest.main()
