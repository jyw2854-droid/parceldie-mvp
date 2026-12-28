"""Wave 3 structural expansion tests — the completed 100 genuinely distinct base structures (2026-12-24).

Guards:
  * exactly 100 base structures exist (17 core + 28 Wave 1 + 30 Wave 2 + 25 Wave 3) with unique slugs/names/codes
  * every structure builds cleanly across boards, inner/outer modes and sizes; Wave 3 extras
    include presets[1] and 300×220×120; closed cut loops, exact union-area match (no flat-blank
    overlap), hinge endpoints on panel boundaries
  * every structure renders a valid non-blank 2D+3D thumbnail and all 100 are unique
  * Wave 3 closed fold is upright / rests on the floor, flat pieces stay flat, tube pieces stand
    with upAxis 'y', no coplanar face overlaps
  * inner/outer roundtrip for Wave 3; unpaid export endpoints stay 402-gated for all 100
  * /dielines default catalog = honest 100-structure completed view; ?view=templates keeps 100;
    /api/health reports structures: 100; sitemap covers all 100; legacy URLs keep working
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

_TMP = tempfile.mkdtemp(prefix="parceldie-wave3-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "wave3.db")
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

WAVE2_30 = [
    "macaron-sleeve-tray", "cupcake-carrier-4", "donut-flat-box", "popcorn-box", "sushi-boat-tray",
    "hotdog-tray", "sandwich-wedge", "egg-carton-6", "wine-neck-carrier", "beer-can-wrap-4",
    "round-cylinder-tube", "oval-tube-box", "coffee-bag-gusset", "angled-tuck-box", "steep-collar-jar-box",
    "header-bag-card", "euro-hang-box", "tear-away-display-box", "trapezoid-cosmetic-box", "garment-flat-box",
    "bowtie-mailer", "petal-top-box", "treasure-chest-box", "star-box", "lantern-gable-box",
    "corner-crush-mailer", "folder-pocket-a4", "magazine-file-holder", "counter-easel-stand", "bin-divider-tote",
]

WAVE3_25 = [
    "phone-box-telescope", "watch-pillow-box", "eyeglasses-case-box", "double-lid-mailer",
    "cube-gift-box", "frame-window-box", "cake-carrier-tall", "bento-lunch-box",
    "pizza-slice-tray", "cookie-window-carton", "ice-cream-cone-holder", "juice-tetra-gable",
    "dropper-serum-box", "lipstick-slim-carton", "soap-band-belly", "blister-pharma-carton",
    "gift-set-duo-tray", "shoe-box-hinged", "tie-belt-sleeve", "business-card-box",
    "envelope-clasp-mailer", "pallet-tray-collar", "shipping-divider-box", "tier-step-display",
    "hang-tab-sleeve",
]

ALL_100 = CORE_17 + WAVE1_28 + WAVE2_30 + WAVE3_25

# Wave 3 presentation classes
FLAT_W3 = {"envelope-clasp-mailer"}
TUBE_W3 = {"cookie-window-carton", "juice-tetra-gable", "dropper-serum-box", "lipstick-slim-carton",
           "soap-band-belly", "blister-pharma-carton", "hang-tab-sleeve"}


class Wave3CatalogTests(unittest.TestCase):
    def test_100_unique_base_structures(self):
        self.assertEqual(len(g.STRUCTURES), 102)
        self.assertEqual(len(g.STRUCTURE_ORDER), 102)
        self.assertEqual(len(set(g.STRUCTURE_ORDER)), 102)
        # the historic 100 completed base structures keep their order; Wave 4 appends #101
        self.assertEqual(list(g.STRUCTURE_ORDER[:100]), ALL_100)
        self.assertEqual(list(g.STRUCTURE_ORDER[100:]), ["long-carry-mailer", "cake-popup-handle-box"])
        for slug in ALL_100:
            self.assertIn(slug, g.STRUCTURES, slug)
            m = g.STRUCTURES[slug]
            for key in ("name", "code", "category", "sub", "blurb", "default", "board", "labels",
                        "presets", "formulas", "uses"):
                self.assertIn(key, m, "%s missing %s" % (slug, key))
            self.assertIn(m["category"], [c["id"] for c in g.CATEGORIES if c["id"] != "all"], slug)
            self.assertGreaterEqual(len(m["presets"]), 4, slug)
            self.assertTrue(m["name"] and m["blurb"] and m["uses"], slug)
        names = [g.STRUCTURES[s]["name"] for s in g.STRUCTURE_ORDER]
        self.assertEqual(len(set(names)), 102, "two structures share a name")
        codes = [g.STRUCTURES[s]["code"] for s in WAVE3_25]
        self.assertEqual(len(set(codes)), 25, "two Wave 3 structures share a code")

    def test_all_100_thumbnails_non_blank_and_unique(self):
        svgs = {}
        for slug in ALL_100:
            svg = th.thumb_svg(slug)
            ET.fromstring(svg)
            self.assertIn("2D DIELINE", svg, slug)
            self.assertIn("3D FOLDED", svg, slug)
            self.assertNotIn("nan", svg.lower(), slug)
            self.assertGreater(svg.count("<path"), 5, "thumbnail looks blank: %s" % slug)
            self.assertIn("#e11d48", svg.lower(), slug)
            svgs[slug] = svg
        self.assertEqual(len(set(svgs.values())), 100, "two structures share an identical thumbnail")
        # every Wave 3 one specifically has real 3D folded geometry drawn
        for slug in WAVE3_25:
            self.assertGreater(svgs[slug].count("<path"), 6, slug)


class Wave3GeometryTests(unittest.TestCase):
    def _on_boundary(self, p, poly):
        n = len(poly)
        return any(g._pt_on_seg(p, poly[i], poly[(i + 1) % n], eps=1e-2) for i in range(n))

    def _check_build(self, slug, L, W, H, board, mode):
        from dieline import production_spec as _spec
        _bt = g.BOARD_BY_KEY[board]["t"]
        if _spec.board_check(slug, board, _bt)["level"] == "block":
            return  # blocked by the Phase 2 board × structure matrix
        if mode == "outer":
            od = _spec.inner_to_outer(slug, L, W, H, _bt)
            L, W, H = od["L"], od["W"], od["H"]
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
        model = doc["model"]
        if model["type"] == "rig":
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
        return doc

    def test_all_100_build_across_sizes_boards_modes(self):
        for slug in ALL_100:
            m = g.STRUCTURES[slug]
            d0 = m["default"]
            dims = [(d0["L"], d0["W"], d0["H"])]
            if slug in WAVE3_25:
                dims += [tuple(m["presets"][1]), (300, 220, 120)]
            for (L, W, H) in dims:
                for board in ("fc350", "eflute", "bflute"):
                    for mode in ("inner", "outer"):
                        with self.subTest(slug=slug, L=L, W=W, H=H, board=board, mode=mode):
                            self._check_build(slug, L, W, H, board, mode)

    def test_wave3_closed_fold_is_upright_and_clean(self):
        from test_3d_orientation import _world_faces, _coplanar_overlaps
        for slug in WAVE3_25:
            doc = g.build_dieline(slug, 100, 80, 60)
            model = doc["model"]
            t = doc["params"]["t"]
            H = doc["dims"]["inner"]["H"]
            self.assertEqual(model["upAxis"], "y" if slug in TUBE_W3 else "z", slug)
            w = _world_faces(doc)
            zs = [p[2] for pts in w.values() for p in pts]
            if slug in FLAT_W3:
                self.assertGreaterEqual(min(zs), -0.05, slug)
                self.assertLess(min(zs), 0.5, slug)
                self.assertLess(max(zs), 10.0, "flat structure %s should stay flat" % slug)
            elif slug in TUBE_W3:
                self.assertGreaterEqual(min(zs), -(H + t) - 2.5, slug)
                self.assertLessEqual(min(zs), -(H + t) + 1.0, slug)
                self.assertGreaterEqual(max(zs), -0.05, slug)
            else:
                # 2026-12-28 FEFCO 0503 promotion: the _tube_faces glue seam (tie-belt-sleeve's
                # outer sleeve) is pre-glued flat and seats on the OUTER face of its bottom panel
                # (mid-surface at −t/2); every other face keeps the base on the z = 0 floor.
                glue_ids = {f["id"] for f in model["faces"] if f.get("is_glue")}
                zs_ng = [p[2] for fid, pts in w.items() if fid not in glue_ids for p in pts]
                zs_g = [p[2] for fid, pts in w.items() if fid in glue_ids for p in pts]
                self.assertGreaterEqual(min(zs_ng), -0.05, "%s pokes through floor (%.2f)" % (slug, min(zs_ng)))
                if zs_g:
                    self.assertGreaterEqual(min(zs_g), -(t / 2.0) - 0.05,
                                            "%s glue seam below the outer base face (%.2f)" % (slug, min(zs_g)))
                self.assertLess(min(zs), 0.5, "%s must rest on the floor" % slug)
                self.assertGreater(max(zs), H, "%s closed height must exceed H" % slug)
            for board in ("fc350", "eflute", "bflute"):
                for (L, W, Hh) in ((100, 80, 60), (200, 150, 50)):
                    d2 = g.build_dieline(slug, L, W, Hh, board=board)
                    hits = _coplanar_overlaps(_world_faces(d2))
                    self.assertEqual(hits, [], "%s %s %s coplanar overlap %s" % (slug, board, (L, W, Hh), hits[:3]))

    def test_tie_belt_sleeve_tray_and_sleeve_are_coaxial(self):
        # Regression: the inner tray and the outer window sleeve must share one slide axis at the
        # closed state (the tray sits inside the sleeve), never cross each other at 90 degrees.
        for (L, W, H) in ((400, 90, 40), (430, 100, 44), (360, 82, 36), (480, 110, 50)):
            doc = g.build_dieline("tie-belt-sleeve", L, W, H)
            folded = g.fold_check(doc, 1.0)
            part_of = {f["id"]: f["part"] for f in doc["model"]["faces"]}
            boxes = {}
            for pid in ("base", "lid"):
                pts = [p for fid, ps in folded.items() if part_of[fid] == pid for p in ps]
                boxes[pid] = (min(p[0] for p in pts), max(p[0] for p in pts),
                              min(p[1] for p in pts), max(p[1] for p in pts))
            bx0, bx1, by0, by1 = boxes["base"]
            sx0, sx1, sy0, sy1 = boxes["lid"]
            # both run long along the sleeve tube axis (y here): L along y, W across x
            self.assertGreater(by1 - by0, (bx1 - bx0) * 1.5, (L, W, H))
            self.assertGreater(sy1 - sy0, (sx1 - sx0) * 1.5, (L, W, H))
            # sleeve wraps the tray on every side with clearance, centred on the same axis
            self.assertLess(sx0, bx0 + 0.01, (L, W, H))
            self.assertGreater(sx1, bx1 - 0.01, (L, W, H))
            self.assertLess(sy0, by0 + 0.01, (L, W, H))
            self.assertGreater(sy1, by1 - 0.01, (L, W, H))
            self.assertAlmostEqual((sx0 + sx1) / 2.0, (bx0 + bx1) / 2.0, delta=1.5, msg="%s" % ((L, W, H),))
            self.assertAlmostEqual((sy0 + sy1) / 2.0, (by0 + by1) / 2.0, delta=1.5, msg="%s" % ((L, W, H),))
            # clearance stays small (sleeve hugs the tray, not a loose box 90 degrees off)
            self.assertLess((sy1 - sy0) - (by1 - by0), 12.0, (L, W, H))
            self.assertLess((sx1 - sx0) - (bx1 - bx0), 12.0, (L, W, H))

    def test_ice_cream_cone_holder_back_wall_stands_upright(self):
        # Regression: the back skirt leaned 105° over the cone sheet and read as an open flap.
        # It now folds a clean 90° upright wall at the rear edge, full H + t tall.
        for dims in ((260, 150, 55), (300, 170, 62), (220, 130, 46), (340, 190, 70)):
            doc = g.build_dieline("ice-cream-cone-holder", *dims)
            t = doc["params"]["t"]
            Lm, Wm, Hm = dims[0] + t, dims[1] + t, dims[2] + t
            folded = g.fold_check(doc, 1.0)

            def bb(fid):
                pts = folded[fid]
                return (min(p[0] for p in pts), max(p[0] for p in pts),
                        min(p[1] for p in pts), max(p[1] for p in pts),
                        min(p[2] for p in pts), max(p[2] for p in pts))
            wall = bb("skirt")
            lip = bb("lip")
            self.assertAlmostEqual(wall[2], 0.0, delta=0.2, msg=dims)   # vertical plane at the rear edge
            self.assertAlmostEqual(wall[3], 0.0, delta=0.2, msg=dims)
            self.assertAlmostEqual(wall[0], 0.0, delta=0.2, msg=dims)
            self.assertAlmostEqual(wall[1], Lm, delta=0.2, msg=dims)
            self.assertAlmostEqual(wall[4], 0.0, delta=0.2, msg=dims)
            self.assertAlmostEqual(wall[5] - wall[4], Hm, delta=0.3, msg=dims)
            # front lip is upright at the front edge, so the U-channel never leans over the holes
            self.assertAlmostEqual(lip[2], -Wm, delta=0.2, msg=dims)
            self.assertAlmostEqual(lip[3], -Wm, delta=0.2, msg=dims)
            self.assertEqual(len([h for h in doc["layers"]["holes"] if h.get("face") == "base"]), 4, dims)

    def test_wave3_thumbs_accurate_for_presets_and_defaults(self):
        for slug in WAVE3_25:
            m = g.STRUCTURES[slug]
            svg = th.thumb_svg(slug)
            self.assertIn("3D FOLDED", svg)
            self.assertGreater(svg.count("<path"), 6, slug)
            d0 = m["default"]
            doc = g.build_dieline(slug, d0["L"], d0["W"], d0["H"], board=m["board"])
            self.assertGreater(doc["stats"]["flat_w"], 50, slug)
            self.assertGreater(doc["stats"]["flat_h"], 30, slug)
            for dims in m["presets"]:
                d = g.build_dieline(slug, dims[0], dims[1], dims[2], board=m["board"])
                self.assertGreater(d["stats"]["flat_w"], 30, slug)
            opts = g.structure_options(slug)
            for key, spec in opts.items():
                self.assertIn(spec["default"], spec["values"], slug)

    def test_inner_outer_roundtrip_wave3(self):
        for slug in WAVE3_25:
            a = g.build_dieline(slug, 120, 90, 60, t=1.5, mode="inner")
            b = g.build_dieline(slug, 120 + 3, 90 + 3, 60 + 3, t=1.5, mode="outer")
            for k in ("L", "W", "H"):
                self.assertAlmostEqual(a["dims"]["inner"][k], b["dims"]["inner"][k], places=2, msg=slug)
            self.assertAlmostEqual(a["stats"]["flat_w"], b["stats"]["flat_w"], places=1, msg=slug)
            self.assertAlmostEqual(a["stats"]["flat_h"], b["stats"]["flat_h"], places=1, msg=slug)


class Wave3WebTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_every_wave3_page_and_api_works(self):
        for slug in WAVE3_25:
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

    def test_unpaid_exports_still_402_for_all_100_structures(self):
        A._rl_hits.clear()  # shared per-process rate-limit bucket across test modules
        for slug in ALL_100:
            m = g.STRUCTURES[slug]
            qs = "L=%s&W=%s&H=%s&board=%s&bleed=3" % (
                m["default"]["L"], m["default"]["W"], m["default"]["H"], m["board"])
            from dieline import production_spec as _spec
            beta = _spec.gate_for(slug, g.STRUCTURES)["beta"]
            # Phase 0 sales gate: unverified (beta) structures are 403 preview-only; verified need a pass (402)
            want = 403 if beta else 402
            for fmt in ("svg", "pdf", "ai", "dxf"):
                r = self.c.get("/api/export/%s/%s?%s" % (slug, fmt, qs))
                self.assertEqual(r.status_code, want, "%s %s" % (slug, fmt))
            r = self.c.post("/api/export/%s/pdf?%s" % (slug, qs), json={"mode": "dieline", "sheet": "single"})
            self.assertEqual(r.status_code, want, "%s print pdf" % slug)

    def test_catalog_default_100_is_honest_final_view(self):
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

    def test_sitemap_covers_all_100_structures(self):
        xml = self.c.get("/sitemap.xml").data.decode()
        import app as _A
        for slug in _A.VISIBLE_SLUGS:
            self.assertIn("/dieline/%s<" % slug, xml, slug)
        for p in _A.VISIBLE_PRESETS:
            self.assertIn("/template/%s<" % p["slug"], xml, p["slug"])
        self.assertNotIn("/dieline/cake-carrier-tall<", xml)


if __name__ == "__main__":
    unittest.main()
