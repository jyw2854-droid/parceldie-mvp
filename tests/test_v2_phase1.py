"""ParcelDie v2 Phase 1 regression tests (2026-12-25).

Covers:
  * dieline/popularity.py — Top-24 Best-Sellers ordering (6×4), 54 Standard, 23 Specialty, 101 total,
    zero duplicates, exact match with STRUCTURES; Specialty demoted from default views
  * catalog_presets — burger-clamshell-120 points at burger-clamshell, first 24 templates follow the
    Top-24 order 1:1, no structure repeats 3× in a row after that, all 100 presets build
  * staggered fold choreography — every structure has valid fold_s / fold_e (0 <= s < e <= 1), the
    long-carry-mailer handcrafted windows are preserved, fold=0 is flat and fold=1 closes cleanly
  * generator / catalog / home layout — default 3D tab above the fold, studio & cost controls in
    <details>, /dielines cards before SEO prose, home Best-8 showcase, /ko Top-6 featured
  * rounded carry-handle / tuck-tab / lid-skirt fillets (gable-box + systematic 101-structure pass)
  * mobile mockup-example pill bar CSS (wrap, no overlap) and formatted stat readout
  * free 2D preview watermark intact on /dieline/mailer-box
"""
import math
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-v2p1-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "v2p1.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402
from dieline import fold_choreo as fc  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import popularity as pop  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

FIL = os.path.join(ROOT, "static", "css", "app.css")
JS = os.path.join(ROOT, "static", "js", "generator.js")


def _doc(slug):
    d0 = g.STRUCTURES[slug]["default"]
    return g.build_dieline(slug, d0["L"], d0["W"], d0["H"])


class PopularityTests(unittest.TestCase):
    def test_counts_and_invariants(self):
        self.assertEqual(len(pop.TOP24), 24)
        self.assertEqual(len(pop.STANDARD), 55)
        self.assertEqual(len(pop.SPECIALTY), 23)
        self.assertEqual(len(pop.ALL_ORDER), 102)
        self.assertEqual(len(set(pop.ALL_ORDER)), 102, "zero duplicate slugs")
        self.assertEqual(set(pop.ALL_ORDER), set(g.STRUCTURES))
        self.assertEqual(pop.validate(g.STRUCTURES), [])
        self.assertEqual(len(pop.TOP24), len(set(pop.TOP24)))
        self.assertEqual(len(pop.STANDARD), len(set(pop.STANDARD)))
        self.assertEqual(len(pop.SPECIALTY), len(set(pop.SPECIALTY)))

    def test_top24_first_and_specialty_demoted(self):
        self.assertEqual(pop.ALL_ORDER[:24], pop.TOP24)
        self.assertEqual(pop.ALL_ORDER[24:79], pop.STANDARD)
        self.assertEqual(pop.ALL_ORDER[79:], pop.SPECIALTY)
        # the 6×4 grid's first two rows (the "above the fold" best sellers)
        self.assertEqual(pop.BEST8, ["mailer-box", "tuck-end-carton", "rsc-shipping-box", "straight-tuck-end",
                                     "auto-lock-bottom", "snap-lock-bottom", "flip-top-box", "gable-box"])
        for slug in pop.SPECIALTY:
            self.assertEqual(pop.tier(slug), "specialty")
            self.assertGreater(pop.rank(slug), 79)
        for i, slug in enumerate(pop.TOP24, start=1):
            self.assertEqual(pop.rank(slug), i)
            self.assertEqual(pop.tier(slug), "top")

    def test_structures_public_order_and_fields(self):
        # 2026-12-26 cleanup: the public list is the 12 visible structures in popularity order
        pub = A._structures_public()
        self.assertEqual([s["slug"] for s in pub], [s for s in pop.ALL_ORDER if s in A.CATALOG_VISIBLE])
        self.assertEqual(len(pub), len(A.VISIBLE_SLUGS))
        by = {s["slug"]: s for s in pub}
        self.assertEqual(by["mailer-box"]["rank"], 1)
        self.assertEqual(by["mailer-box"]["tier"], "top")
        self.assertIn("cake-popup-handle-box", by)
        self.assertTrue(by["cake-popup-handle-box"]["beta"])
        self.assertNotIn("hexagon-box", by)
        self.assertNotIn("cake-carrier-tall", by)


class CatalogPresetTests(unittest.TestCase):
    def test_burger_clamshell_maps_to_real_structure(self):
        p = cp.get_preset("burger-clamshell-120")
        self.assertIsNotNone(p)
        self.assertEqual(p["structure"], "burger-clamshell")
        doc = cp.build_preset_doc(p)
        self.assertEqual(doc["structure"], "burger-clamshell")

    def test_first_24_templates_follow_top24_order(self):
        self.assertEqual(len(cp.PRESETS), 100)
        first = [p["structure"] for p in cp.PRESETS[:24]]
        self.assertEqual(first, pop.TOP24, "first 24 templates must be one per Top-24 best seller, in order")
        # every Top-24 structure now has at least one template
        have = {p["structure"] for p in cp.PRESETS}
        for slug in pop.TOP24:
            self.assertIn(slug, have, slug)

    def test_no_structure_repeats_three_times_in_a_row(self):
        run, prev, maxrun = 0, None, 0
        for p in cp.PRESETS[24:]:
            if p["structure"] == prev:
                run += 1
            else:
                prev, run = p["structure"], 1
            maxrun = max(maxrun, run)
        self.assertLessEqual(maxrun, 2, "templates must be round-robin interleaved by structure")

    def test_all_presets_build(self):
        for p in cp.PRESETS:
            doc = cp.build_preset_doc(p)
            self.assertTrue(doc["ok"], p["slug"])
            self.assertEqual(doc["structure"], p["structure"], p["slug"])


class FoldChoreographyTests(unittest.TestCase):
    def test_all_101_structures_have_valid_windows(self):
        for slug in pop.ALL_ORDER:
            doc = _doc(slug)
            m = doc["model"]
            if m["type"] == "pillow":
                self.assertEqual((m.get("fold_s"), m.get("fold_e")), (0.0, 1.0), slug)
                continue
            hinged = [f for f in m["faces"] if f.get("hinge")]
            windowed = [f for f in hinged if f.get("fold_s") is not None or f.get("fold_e") is not None]
            self.assertGreater(len(windowed), 0, slug)
            for f in windowed:
                s, e = f.get("fold_s"), f.get("fold_e")
                self.assertFalse(s is None or e is None, "%s %s missing window edge" % (slug, f["id"]))
                self.assertTrue(0.0 <= s < e <= 1.0, "%s %s window %r-%r" % (slug, f["id"], s, e))
            if slug == "long-carry-mailer":
                # handcrafted choreography: one hidden lock-face intentionally has no window
                self.assertEqual(len(windowed), 12)
            else:
                self.assertEqual(len(windowed), len(hinged), "%s: every hinged face needs a window" % slug)

    def test_long_carry_mailer_handcrafted_windows_preserved(self):
        m = _doc("long-carry-mailer")["model"]
        by = {f["id"]: f for f in m["faces"]}
        self.assertEqual((by["back"]["fold_s"], by["back"]["fold_e"]), (0.12, 0.44))
        self.assertEqual((by["left"]["fold_s"], by["left"]["fold_e"]), (0.0, 0.24))
        self.assertEqual((by["inner_lid"]["fold_s"], by["inner_lid"]["fold_e"]), (0.36, 0.7))
        self.assertEqual((by["lid"]["fold_s"], by["lid"]["fold_e"]), (0.76, 0.92))
        self.assertEqual((by["tuck"]["fold_s"], by["tuck"]["fold_e"]), (0.88, 1.0))
        self.assertEqual((by["dust_bl"]["fold_s"], by["dust_bl"]["fold_e"]), (0.0, 0.24))

    def test_mailer_box_sequence_dust_walls_lid_tuck(self):
        m = _doc("mailer-box")["model"]
        by = {f["id"]: f for f in m["faces"]}
        # dust / corner ears fold first, walls next, the lid's side lock ears turn inward 90°
        # FIRST, the tuck crease is pre-broken (tuck folds 90° relative to the lid), then the lid
        # closes down with the tuck already square — it slides inside the front wall
        # (2026-12-26: lid_d = W − t; a tuck folded after the lid landed swept through the wall)
        self.assertLess(by["front_ear_l"]["fold_e"], by["back"]["fold_e"])
        self.assertLessEqual(by["lid_ear_l"]["fold_e"], by["lid"]["fold_s"])
        self.assertLessEqual(by["lid_ear_r"]["fold_e"], by["lid"]["fold_s"])
        self.assertLess(by["back"]["fold_e"], by["lid"]["fold_e"])
        self.assertLessEqual(by["back"]["fold_s"], by["lid"]["fold_s"])
        self.assertLessEqual(by["tuck"]["fold_e"], by["lid"]["fold_s"])
        self.assertEqual(by["lid"]["fold_s"], 0.54)
        self.assertEqual(by["lid"]["fold_e"], 0.8)
        self.assertEqual((by["lid_ear_l"]["fold_s"], by["lid_ear_l"]["fold_e"]), (0.4, 0.52))
        self.assertEqual((by["tuck"]["fold_s"], by["tuck"]["fold_e"]), (0.44, 0.54))
        # at 50% the box is caught mid-assembly: walls are up, the ears are turning in,
        # the tuck crease is folding, the lid has not started
        self.assertEqual(fc.local_progress(by["back"], 0.5), 1.0)
        self.assertGreater(fc.local_progress(by["tuck"], 0.5), 0.0)
        self.assertEqual(fc.local_progress(by["lid"], 0.5), 0.0)
        self.assertGreater(fc.local_progress(by["lid_ear_l"], 0.5), 0.0)
        self.assertLessEqual(fc.local_progress(by["lid_ear_l"], 0.5), 1.0)
        # the ears and the tuck have finished folding before the lid starts closing
        self.assertEqual(fc.local_progress(by["lid_ear_l"], by["lid"]["fold_s"]), 1.0)
        self.assertEqual(fc.local_progress(by["tuck"], by["lid"]["fold_s"]), 1.0)
        # at 0.5 the back wall is already upright (z spans the wall height) while the lid is still open
        f05 = g.fold_transforms(m["faces"], 0.5)
        wall_h = max(p[2] for p in f05["back"]) - min(p[2] for p in f05["back"])
        self.assertAlmostEqual(wall_h, 51.5, places=1)
        self.assertGreater(max(p[2] for p in f05["lid"]), 150.0)
        # at 1.0 every window is complete -> closed box (FEFCO 0427: base spans L + 2(t + g) = 210.5)
        f1 = g.fold_transforms(m["faces"], 1.0)
        xs = [p[0] for pts in f1.values() for p in pts]
        ys = [p[1] for pts in f1.values() for p in pts]
        zs = [p[2] for pts in f1.values() for p in pts]
        self.assertLess(abs((max(xs) - min(xs)) - 210.5), 1.5)
        # lid_d = W − t = 148.5 → closed planes span exactly W = 150 (the tuck sits inside the front wall)
        self.assertLess(abs((max(ys) - min(ys)) - 150.0), 1.5)
        self.assertLess(abs((max(zs) - min(zs)) - 51.5), 1.5)

    def test_fold_zero_lies_flat_for_every_rig_structure(self):
        for slug in pop.ALL_ORDER:
            m = _doc(slug)["model"]
            if m["type"] != "rig":
                continue
            f0 = g.fold_transforms(m["faces"], 0.0)
            zmax = max(abs(p[2]) for pts in f0.values() for p in pts)
            self.assertLess(zmax, 1e-6, "%s is not flat at fold=0" % slug)

    def test_tube_chain_folds_after_standing_up(self):
        m = _doc("rsc-shipping-box")["model"]
        by = {f["id"]: f for f in m["faces"]}
        # side panels fold in a chain (p2 -> p3 -> p4 -> glue) starting after the 6% stand-up
        starts = [by[k]["fold_s"] for k in ("p2", "p3", "p4", "glue")]
        self.assertEqual(starts, sorted(starts))
        self.assertGreaterEqual(starts[0], 0.06)
        # flaps fold after the wall chain has closed
        chain_end = max(by[k]["fold_e"] for k in ("p2", "p3", "p4", "glue"))
        self.assertGreaterEqual(min(by[k]["fold_s"] for k in ("tf1", "bf1", "tf2", "bf2")), chain_end)

    def test_three_lite_honours_windows_for_every_face(self):
        src = open(os.path.join(ROOT, "static", "js", "three-lite.js"), encoding="utf-8").read()
        # chain built from each face's own fold_s / fold_e
        self.assertIn("fs: (cur.fold_s != null ? cur.fold_s : 0), fe: (cur.fold_e != null ? cur.fold_e : 1)", src)
        # _rawPoint applies the window per hinge in the chain
        self.assertIn("(s - hg.fs) / (hg.fe - hg.fs)", src)


class RoundingTests(unittest.TestCase):
    def test_gable_handle_top_corners_rounded(self):
        doc = _doc("gable-box")
        m = doc["model"]
        by = {f["id"]: f for f in m["faces"]}
        for fid in ("handle_front", "handle_back"):
            f = by[fid]
            self.assertAlmostEqual(f["fillet_r"], 12.84, places=1)  # clamp(min(49.8*0.35, 160.5*0.08), 8, 18)
            self.assertGreater(len(f["poly"]), 8, "handle outline must carry arc points")
            ys = [p[1] for p in f["poly"]]
            xs = [p[0] for p in f["poly"]]
            top, left, right = max(ys), min(xs), max(xs)
            # the two sharp top outer corners must be GONE (no vertex at the exact corner)
            for cx, cy in ((left, top), (right, top)):
                self.assertNotIn((round(cx, 3), round(cy, 3)),
                                 {(round(x, 3), round(y, 3)) for x, y in f["poly"]})
                # an arc point sits just inside the corner, exactly r from the arc centre
                near = [p for p in f["poly"] if abs(p[0] - cx) < f["fillet_r"] and abs(p[1] - cy) < f["fillet_r"]]
                self.assertTrue(near, "no rounded shoulder near corner (%s,%s)" % (cx, cy))
            # the hinge edge stays a straight full-width line
            hinge = f["hinge"]
            self.assertAlmostEqual(hinge["a"][1], 63.817, places=2)

    def test_cut_outline_and_3d_face_share_the_same_rounded_shoulder(self):
        doc = _doc("gable-box")
        m = doc["model"]
        face = next(f for f in m["faces"] if f["id"] == "handle_front")
        cut_pts = {(round(p[0], 1), round(p[1], 1)) for lp in doc["layers"]["cut"] for p in lp["points"]}
        # every 3D face vertex of the rounded handle exists verbatim in the CUT outline
        matched = sum(1 for p in face["poly"] if (round(p[0], 1), round(-p[1], 1)) in cut_pts)
        self.assertGreaterEqual(matched, len(face["poly"]) - 2,
                                "3D handle outline and CUT layer must both carry the rounded corners")

    def test_systematic_fillet_pass_across_all_101_structures(self):
        expected = {
            "tuck-end-carton", "straight-tuck-end", "auto-lock-bottom", "snap-lock-bottom",
            "gable-box", "flip-top-box", "suitcase-box", "vinyl-lp-mailer", "cupcake-carrier-4",
            "angled-tuck-box", "euro-hang-box", "treasure-chest-box", "cookie-window-carton",
            "dropper-serum-box", "lipstick-slim-carton", "blister-pharma-carton",
        }
        found = set()
        for slug in pop.ALL_ORDER:
            doc = _doc(slug)
            m = doc["model"]
            filed = [f for f in m.get("faces", []) if f.get("fillet_r")]
            if filed:
                found.add(slug)
            for f in filed:
                self.assertGreater(f["fillet_r"], 2.0, "%s %s" % (slug, f["id"]))
                lab = (f.get("label") or "").upper()
                self.assertTrue(any(k in lab for k in ("HANDLE", "CARRY", "TUCK", "SKIRT")), lab)
                self.assertGreater(len(f["poly"]), 4, "filleted face must be an arc outline: %s %s" % (slug, f["id"]))
        self.assertEqual(found, expected)
        # gable-box / suitcase-box handles are rounded; already-curved carriers stay intact
        self.assertGreaterEqual(next(f for f in _doc("suitcase-box")["model"]["faces"] if f["id"] == "handle_front")["fillet_r"], 18.0)
        for slug, fid in (("cake-carrier-tall", "handle"), ("hang-tab-sleeve", "hook"), ("mailer-box", "tuck")):
            f = next(x for x in _doc(slug)["model"]["faces"] if x["id"] == fid)
            self.assertGreater(len(f["poly"]), 8, "%s %s keeps its existing curved outline" % (slug, fid))
            self.assertNotIn("fillet_r", f)

    def test_tote_box_handles_have_angled_shoulders(self):
        m = _doc("tote-box")["model"]
        h = next(f for f in m["faces"] if f["id"] == "handle0")
        # slanted shoulders + chamfered top bar — no sharp 90° rectangle corners
        self.assertGreaterEqual(len(h["poly"]), 6)
        xs = sorted({p[0] for p in h["poly"]})
        ys = sorted({p[1] for p in h["poly"]})
        self.assertGreater(len(ys), 2, "handle top bar must not be an axis-aligned rectangle")


class PageLayoutTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_home_has_best8_showcase_and_dim_calculator(self):
        html = self.c.get("/").data.decode()
        visible_top8 = [x["slug"] for x in A._structures_public() if x["tier"] == "top"][:8]
        slugs = re.findall(r'class="struct-card" data-cat="[^"]+" data-slug="([^"]+)"', html)
        self.assertEqual(slugs, visible_top8)
        for slug in visible_top8:
            self.assertIn('href="/dieline/%s"' % slug, html)
        self.assertIn('id="dim-calculator"', html)
        self.assertIn("hero-card", html)
        self.assertIn('href="/dielines"', html)
        # the old 101-card grid is gone from the home page
        self.assertEqual(html.count('class="struct-card"'), 8)

    def test_dielines_default_is_best_sellers_and_cards_precede_seo(self):
        html = self.c.get("/dielines").data.decode()
        self.assertEqual(html.count('class="struct-card"'), len(A.VISIBLE_SLUGS))
        self.assertIn('data-tab="all"', html)
        self.assertIn("All structures", html)
        self.assertIn("Best Sellers", html)
        self.assertIn("/dielines?view=templates", html)
        # cards (above the fold) must come before the verbose SEO prose block
        grid_at = html.index('id="structGrid"')
        prose_at = html.index("About our %d box structures" % len(A.VISIBLE_SLUGS))
        self.assertLess(grid_at, prose_at)
        # hidden / specialty shapes are not mixed into the public grid
        for slug in ("hexagon-box", "heart-box", "magnetic-book-box", "cake-carrier-tall"):
            self.assertNotIn('data-slug="%s"' % slug, html)

    def test_dielines_tabs(self):
        prac = self.c.get("/dielines?view=practical").data.decode()
        self.assertEqual(prac.count('class="struct-card"'), A._visible_tab_counts()["practical"])
        spec = self.c.get("/dielines?view=specialty").data.decode()
        self.assertEqual(spec.count('class="struct-card"'), A._visible_tab_counts()["specialty"])
        allv = self.c.get("/dielines?view=all").data.decode()
        self.assertEqual(allv.count('class="struct-card"'), len(A.VISIBLE_SLUGS))
        # 2026-12-27 batch 2 put two Specialty-tier boats (hotdog-tray, sushi-boat-tray) into the
        # public list, so the All view now carries the one specialty divider right before them.
        if A._visible_tab_counts()["specialty"]:
            self.assertEqual(allv.count('class="tier-divider"'), 1)
        else:
            self.assertNotIn("tier-divider", allv)

    def test_ko_featured_is_top6_practical_best_sellers(self):
        html = self.c.get("/ko").data.decode()
        expected = ["mailer-box", "rsc-shipping-box", "tuck-end-carton", "straight-tuck-end", "flip-top-box", "pillow-box"]
        self.assertEqual([f["slug"] for f in A.KO_FEATURED], expected)
        for f in A.KO_FEATURED:
            self.assertIn(f["slug"], A.CATALOG_VISIBLE)
        for slug in expected:
            self.assertIn('src="/static/thumbs_pbr/%s.webp"' % slug, html)
        for old in ("phone-box-telescope",):
            self.assertNotIn('ko-card" href="/dieline/%s"' % old, html)

    def test_generator_3d_first_above_the_fold(self):
        html = self.c.get("/dieline/gable-box").data.decode()
        self.assertIn('class="stage-tab is-active" data-view="3d" aria-selected="true"', html)
        self.assertIn('class="stage-tab" data-view="2d" aria-selected="false"', html)
        self.assertRegex(html, r'<div id="view3d" class="view view-3d">')
        self.assertRegex(html, r'<div id="view2d" class="view view-2d" hidden>')
        # canvas comes before the camera/studio controls in the 3D stage
        v3 = html[html.index('id="view3d"'):html.index('id="viewYield"')]
        self.assertLess(v3.index('id="fold3d"'), v3.index('class="cam-bar"'))
        self.assertLess(v3.index('id="fold3d"'), v3.index('class="studio-details"'))
        # secondary controls are collapsible
        self.assertIn('<details class="studio-details">', html)
        self.assertIn('<details class="example-details">', html)
        self.assertIn('<details class="cost-details">', html)
        # My projects moved to the bottom of the sidebar
        self.assertGreater(html.index('id="projectsGroup"'), html.index('id="structureGroup"'))
        js = open(JS, encoding="utf-8").read()
        self.assertIn("view: '3d'", js)

    def test_mailer_box_keeps_free_2d_preview_watermark(self):
        html = self.c.get("/dieline/mailer-box").data.decode()
        # the 2D dieline SVG is drawn client-side from pageData with the diagonal PARCELDIE PREVIEW tiled overlay
        js = open(JS, encoding="utf-8").read()
        self.assertIn("text: 'PARCELDIE PREVIEW'", js)
        self.assertIn("data-layer", js)
        self.assertIn('id="dielineSvg"', html)
        self.assertIn('id="view2d"', html)
        # and the free raster preview PNG still carries the watermark header
        r = self.c.get("/api/preview/mailer-box.png?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("X-ParcelDie-Preview"), "watermarked-low-res")
        self.assertIn(b"PARCELDIE PREVIEW", r.data)


class SteeringFixTests(unittest.TestCase):
    def test_mockup_example_bar_wraps_without_overlap_on_mobile(self):
        css = open(FIL, encoding="utf-8").read()
        chip = re.search(r"\.example-chip\s*\{([^}]*)\}", css).group(1)
        self.assertIn("flex: 0 0 auto", chip)
        self.assertIn("white-space: nowrap", chip)
        # no nowrap/overflow-x clipping strip left for the example bar
        self.assertNotIn(".example-strip { flex-wrap: nowrap", css)
        self.assertNotIn(".example-strip::-webkit-scrollbar", css)
        self.assertRegex(css, r"\.example-chips\s*\{[^}]*flex-wrap:\s*wrap")
        # inside the 640px phone media query the chips wrap (multi-row, never overlapping)
        mobile = css[css.index("@media (max-width: 640px)"):]
        m = re.search(r"\.example-chips\s*\{([^}]*)\}", mobile)
        self.assertIsNotNone(m)
        self.assertIn("flex-wrap: wrap", m.group(1))
        self.assertNotIn("nowrap", m.group(1))

    def test_stat_readout_formats_flat_sheet_to_one_decimal(self):
        js = open(JS, encoding="utf-8").read()
        self.assertIn("function fmtNum(v, dp)", js)
        self.assertIn("fmtNum(st.flat_w, 1) + ' × ' + fmtNum(st.flat_h, 1) + ' mm'", js)
        self.assertIn("fmtNum(st.net_area_m2, 2)", js)
        # regression: the old raw float template is gone
        self.assertNotIn("st.flat_w + ' × ' + st.flat_h", js)
        # emulate fmtNum for the screenshot value (296.288 -> 296.3, 518 -> 518)
        def fmt(v, dp=1):
            s = ("%." + str(dp) + "f") % float(v)
            if "." in s:
                s = re.sub(r"0+$", "", s).rstrip(".")
            return s
        self.assertEqual(fmt(296.288, 1), "296.3")
        self.assertEqual(fmt(518.0, 1), "518")
        self.assertEqual(fmt(0.12016, 2), "0.12")


if __name__ == "__main__":
    unittest.main()
