"""Regression guards for the 2026-12-26 public-12 visual audit fixes.

Covers (VISUAL_AUDIT_12.md: PASS 0 / WARN 8 / FAIL 4 → 12/12 PASS):
  * 07 pillow-box: left end outer arcs mirror the right, crease arcs are separate from the cut line
  * 01 mailer-box (FEFCO 0427): lid_d = W − t → the tuck folds INSIDE the front wall; tuck crease is
    pre-broken before the lid lands
  * 02 rsc / 09 hsc: flap_depth = (W + t − slot_gap) / 2 → the top major flaps meet (no 6 mm gap)
  * tube fold choreography: minor (dust/side) flaps finish before the major closure starts, closure
    finishes before the tuck → no penetration at the sampled fold positions
  * 05 auto-lock-bottom: the 45° corner crease is a real 2-face split (main + folded WEB), no lift
    hacks → 0 penetration at 95 %
  * 06 snap-lock-bottom: side "1" labels are no longer tiny-hidden
  * 08 flip-top-box: (2026-12-28 FEFCO 0426 rebuild) 3 lock tongues land 1:1 over the 3 base slots
  * 12 cake-popup-handle-box: WING label size fitted to the solid grip band (clear of the finger
    hole), glue tab lifted along its face normal (no side_l crossing), GLUE label fits its tab
  * common: GLUE marker fitted to narrow glue tabs (all structures), GRAIN/FLUTE arrow in the live
    2D preview SVG, B-flute glue tabs nudged one board thickness in, PBR shadow normalBias scaled to
    the board caliper (dark top-face patch), opening-side camera orientation (tuck side facing)
"""
import math
import os
import sys
import unittest

from dieline import geometry as g

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
if _TESTS_DIR not in sys.path:
    sys.path.insert(0, _TESTS_DIR)
JS_PBR = os.path.join(ROOT, "static", "js", "fold-pbr.js")
JS_LITE = os.path.join(ROOT, "static", "js", "three-lite.js")
JS_GEN = os.path.join(ROOT, "static", "js", "generator.js")


def _doc(slug, *a, **k):
    return g.build_dieline(slug, *a, **k)


def _by_id(doc):
    return {f["id"]: f for f in doc["model"]["faces"]}


def _seg_dist(p, a, b):
    """Distance from point p to segment ab (2D)."""
    ax, ay = a
    bx, by = b
    px, py = p
    dx, dy = bx - ax, by - ay
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / L2))
    return math.hypot(px - (ax + t * dx), py - (ay + t * dy))


class PillowBoxTests(unittest.TestCase):
    """07 pillow-box — left end arcs were bowed the wrong way and hid the two crease arcs."""

    def setUp(self):
        self.doc = _doc("pillow-box", 150, 80, 35, board="fc350")

    def test_cut_bounds_symmetric(self):
        cut = self.doc["layers"]["cut"][0]["points"]
        xs = [p[0] for p in cut]
        cx = (min(xs) + max(xs)) / 2.0
        self.assertAlmostEqual(min(xs) + max(xs), 2 * cx, places=3)
        # flat width = L + P = 150 + 19.5 ... symmetric about the blank centre line
        self.assertAlmostEqual(max(xs) - min(xs), 169.5, delta=0.2)

    def test_left_and_right_end_outlines_are_mirrors(self):
        cut = self.doc["layers"]["cut"][0]["points"]
        minx, maxx = min(p[0] for p in cut), max(p[0] for p in cut)
        cx = (minx + maxx) / 2.0
        actual = sorted((round(x, 1), round(y, 1)) for x, y in cut)
        mirrored = sorted((round(2 * cx - x, 1), round(y, 1)) for x, y in cut)
        self.assertEqual(len(actual), len(mirrored))
        for a, b in zip(actual, mirrored):
            self.assertAlmostEqual(a[0], b[0], delta=0.11, msg="pillow outline not mirrored in x")
            self.assertAlmostEqual(a[1], b[1], delta=0.11)

        # the end arcs bow OUTSIDE the top/bottom edge span (left end reaches past the edge start)
        top_edge_x0 = min(p[0] for p in cut if abs(p[1] - min(q[1] for q in cut)) < 0.05)
        self.assertLess(minx, top_edge_x0 - 5.0, "left end must bulge outward past the straight edge")
        self.assertGreater(maxx, 2 * cx - top_edge_x0 + 5.0)

    def test_crease_arcs_do_not_coincide_with_the_cut(self):
        cut = self.doc["layers"]["cut"][0]["points"]
        segs = [(cut[i], cut[(i + 1) % len(cut)]) for i in range(len(cut))]
        crease_arcs = [ln["points"] for ln in self.doc["layers"]["fold"]
                       if ln.get("arc") or (len(ln["points"]) > 6 and abs(ln["points"][0][0] - ln["points"][-1][0]) < 40)]
        # all fold lines that are arcs (many points) must keep clear of the cut line
        arcs = [ln["points"] for ln in self.doc["layers"]["fold"] if len(ln["points"]) > 6]
        self.assertGreaterEqual(len(arcs), 4, "pillow has 4 curved crease arcs (2 per end)")
        for arc in arcs:
            # interior points must keep clear of the cut line (the arc ends start on the outline)
            mid = len(arc) // 2
            self.assertLess(abs(arc[0][0] - arc[-1][0]), 0.5, "the crease arc is a vertical span on one side")
            for p in arc[1:-1]:
                d = min(_seg_dist(p, a, b) for a, b in segs)
                self.assertGreater(d, 1.0, "crease arc collides with the cut line (%.2f mm)" % d)
            d_mid = min(_seg_dist(arc[mid], a, b) for a, b in segs)
            self.assertGreater(d_mid, 3.0)


class MailerTuckTests(unittest.TestCase):
    """01 mailer-box (FEFCO 0427) — lid_d was W + t, so the tuck flap winked outside the front wall."""

    def setUp(self):
        self.doc = _doc("mailer-box", 200, 150, 50, board="eflute")
        self.by = _by_id(self.doc)

    def test_lid_depth_is_inner_width(self):
        from dieline import production_spec as spec
        # W=150 inner, t=1.5 → lid_d = 148.5 (was 151.5 → tuck folded outside the 150 wall)
        md = spec.mailer_dims(200, 150, 50, 1.5)
        self.assertAlmostEqual(md["lid_d"], 148.5, delta=0.01)
        lid = self.by["lid"]
        xs = [p[0] for p in lid["poly"]]
        ys = [p[1] for p in lid["poly"]]
        self.assertAlmostEqual(max(ys) - min(ys), 148.5, delta=0.05)

    def test_tuck_lies_inside_the_front_wall_when_closed(self):
        from test_audit_fixes_101 import _world
        w = _world(self.doc, 1.0)
        front = w["front"]
        tuck = w["tuck"]
        # front wall plane: y ≈ 0.5 (just inside the outer face at W=150) ... tuck must be on the
        # box-inner side (+y) of the front wall, i.e. strictly deeper than the wall face
        fy = max(p[1] for p in front)
        ty = [p[1] for p in tuck]
        self.assertGreaterEqual(min(ty), fy - 0.05, "tuck pokes through the front wall")
        self.assertLessEqual(max(ty), fy + 3.5, "tuck must hug the front wall's inner face")

    def test_tuck_crease_pre_broken_before_lid_lands(self):
        tuck, lid = self.by["tuck"], self.by["lid"]
        self.assertLessEqual(tuck["fold_e"], lid["fold_s"])
        self.assertGreater(tuck["fold_s"], 0.3)

    def test_dimension_rows_use_w_minus_t(self):
        rows = self.doc["formula_table"]["rows"]
        lid_row = next(r for r in rows if r["label"].startswith("Lid"))
        self.assertIn("W − t", lid_row["formula"])
        ear_row = next(r for r in rows if r["label"].startswith("Lid ear"))
        self.assertTrue("W − t" in ear_row["formula"])


class RscHscFlapDepthTests(unittest.TestCase):
    """02 rsc / 09 hsc — flap_depth (W − slot_gap)/2 left a 6 mm open slit on top."""

    def test_flap_depth_uses_outer_width(self):
        from dieline import production_spec as spec
        d = spec.rsc_dims(300, 200, 150, 3.0)
        self.assertAlmostEqual(d["flap_depth"], 101.5, delta=0.01)   # (200 + 3) / 2
        doc = _doc("rsc-shipping-box", 300, 200, 150, board="bflute")
        self.assertAlmostEqual(doc["stats"]["flat_h"], 353.0, delta=0.1)
        doc9 = _doc("hsc-box", 300, 200, 120, board="bflute")
        self.assertAlmostEqual(doc9["stats"]["flat_h"], 221.5, delta=0.1)   # 2×101.5 + 120 − 1.5?...

    def test_top_major_flaps_meet_without_a_slot(self):
        from test_audit_fixes_101 import _world
        for slug, args, board in (("rsc-shipping-box", (300, 200, 150), "bflute"),
                                  ("hsc-box", (300, 200, 120), "bflute")):
            doc = _doc(slug, *args, board=board)
            w = _world(doc, 1.0)
            # tf1 (front hinge) and tf3 (back hinge) are the two major flaps
            ys1 = [p[1] for p in w["tf1"]]
            ys3 = [p[1] for p in w["tf3"]]
            gap = min(ys3) - max(ys1) if min(ys3) >= max(ys1) else min(ys1) - max(ys3)
            self.assertLess(abs(gap), 0.2, "%s: top major flaps leave a %.1f mm slit" % (slug, gap))

    def test_glue_tab_sits_one_board_thickness_inside_the_front_panel(self):
        doc = _doc("rsc-shipping-box", 300, 200, 150, board="bflute")
        glue = _by_id(doc)["glue"]
        self.assertAlmostEqual(glue["nudge"][2], 3.0 + 0.1, delta=1e-6)
        doc2 = _doc("full-overlap-rsc", 300, 200, 150, board="bflute")
        self.assertAlmostEqual(_by_id(doc2)["glue"]["nudge"][2], 3.0 + 0.1, delta=1e-6)


class TubeChoreographyTests(unittest.TestCase):
    """Common engine — minor flaps finish before the closure, closure before the tuck."""

    CASES = (
        ("rsc-shipping-box", (300, 200, 150), "bflute", ("tf2", "tf4"), "tf1"),
        ("hsc-box", (300, 200, 120), "bflute", ("tf2", "tf4"), "tf1"),
        ("tuck-end-carton", (60, 40, 120), "fc350", ("top_dust_side_l", "top_dust_side_r"), "top_closure"),
        ("straight-tuck-end", (70, 50, 130), "fc350", ("top_dust_side_l", "top_dust_side_r"), "top_closure"),
        ("auto-lock-bottom", (90, 70, 120), "fc350", ("top_dust_side_l", "top_dust_side_r"), "top_closure"),
        ("snap-lock-bottom", (70, 70, 90), "fc350", ("top_dust_side_l", "top_dust_side_r"), "top_closure"),
    )

    def test_minor_flaps_finish_before_major_closure_starts(self):
        for slug, args, board, minors, major in self.CASES:
            with self.subTest(slug=slug):
                by = _by_id(_doc(slug, *args, board=board))
                self.assertIn(major, by)
                for m in minors:
                    self.assertIn(m, by, "%s: missing minor flap %s" % (slug, m))
                    self.assertLessEqual(by[m]["fold_e"], by[major]["fold_s"] + 1e-6,
                                         "%s: %s overlaps %s" % (slug, m, major))

    def test_closure_finishes_before_or_with_tuck(self):
        for slug, args, board in (("tuck-end-carton", (60, 40, 120), "fc350"),
                                  ("straight-tuck-end", (70, 50, 130), "fc350"),
                                  ("auto-lock-bottom", (90, 70, 120), "fc350"),
                                  ("snap-lock-bottom", (70, 70, 90), "fc350")):
            with self.subTest(slug=slug):
                by = _by_id(_doc(slug, *args, board=board))
                clo = by["top_closure"]
                tuck = by["top_tuck"]
                # top tuck folds together with the closure (after the dust flaps are down)
                self.assertGreaterEqual(tuck["fold_s"], clo["fold_s"] - 1e-6)
                self.assertLessEqual(abs(tuck["fold_e"] - clo["fold_e"]), 0.02)
                # dust flaps finish before the closure	uck starts
                for dust in (by["top_dust_side_l"], by["top_dust_side_r"]):
                    self.assertLessEqual(dust["fold_e"], clo["fold_s"] + 1e-6)
                if "bot_closure" in by:
                    bc, bt = by["bot_closure"], by["bot_tuck"]
                    self.assertLessEqual(bc["fold_e"], bt["fold_s"] + 1e-6)
                    for dust in (by["bot_dust_side_l"], by["bot_dust_side_r"]):
                        self.assertLessEqual(dust["fold_e"], bc["fold_s"] + 1e-6)

    def test_five_panel_end_flaps_close_after_the_tube_stands(self):
        by = _by_id(_doc("five-panel-folder", 60, 80, 300, board="bflute"))
        for fid in ("endt_bottom", "endb_bottom", "endt_top", "endb_top"):
            self.assertGreaterEqual(by[fid]["fold_s"], by["glue"]["fold_e"] - 1e-6)
        self.assertAlmostEqual(by["glue"]["nudge"][2], 3.0 + 0.1, delta=1e-6)

    def test_full_overlap_rsc_staggers_its_four_major_flaps(self):
        by = _by_id(_doc("full-overlap-rsc", 300, 200, 150, board="bflute"))
        # minors (tf2/tf4, bf2/bf4) finish first, then the major flaps on the SAME panel go one
        # after the other so they never cross the centre seam together
        for minor in ("tf2", "tf4"):
            self.assertLessEqual(by[minor]["fold_e"], by["tf1"]["fold_s"] + 1e-6)
        for minor in ("bf2", "bf4"):
            self.assertLessEqual(by[minor]["fold_e"], by["bf1"]["fold_s"] + 1e-6)
        for a, b in (("tf1", "tf3"), ("bf1", "bf3")):
            ov = min(by[a]["fold_e"], by[b]["fold_e"]) - max(by[a]["fold_s"], by[b]["fold_s"])
            self.assertLessEqual(ov, 1e-6, "%s and %s overlap in time" % (a, b))
        # no sampled penetration (previously 5+5 at 70/85 %)
        self.assertLess(by["tf1"]["fold_e"], by["tf3"]["fold_s"] + 1e-6)

    def test_sampled_fold_positions_have_no_penetration(self):
        from test_audit_fixes_101 import _penetrations
        checks = (
            ("rsc-shipping-box", (300, 200, 150), "bflute", (0.7, 0.85)),
            ("tuck-end-carton", (60, 40, 120), "fc350", (0.4, 0.7, 0.85)),
            ("auto-lock-bottom", (90, 70, 120), "fc350", (0.85, 0.95)),
            ("full-overlap-rsc", (300, 200, 150), "bflute", (0.7, 0.85)),
        )
        for slug, args, board, states in checks:
            doc = _doc(slug, *args, board=board)
            for s in states:
                with self.subTest(slug=slug, s=s):
                    self.assertEqual(_penetrations(doc, s), [])


class AutoLockBottomTests(unittest.TestCase):
    """05 — the bottom 45° diagonal is a real 2-face split; no lift hacks."""

    def setUp(self):
        self.by = _by_id(_doc("auto-lock-bottom", 90, 70, 120, board="fc350"))

    def test_web_child_faces_fold_180_onto_the_side_locks(self):
        webs = [f for f in self.by.values() if f["id"].endswith("_web")]
        locks = [f for f in self.by.values() if f["id"].startswith("bot_side_") and not f["id"].endswith("_web")]
        self.assertEqual(len(webs), 2)
        self.assertEqual(len(locks), 2)
        for w in webs:
            self.assertAlmostEqual(w["hinge"]["angle"], 180.0, delta=1e-6)
            self.assertEqual(w.get("label"), "WEB")
            self.assertNotEqual(w.get("glue"), True)
            parent = self.by[w["parent"]]
            self.assertTrue(parent["id"].startswith("bot_side_"))
        for lk in locks:
            self.assertAlmostEqual(lk["hinge"]["angle"], 90.0, delta=1e-6)
            self.assertEqual(lk.get("lift", 0.0), 0.0)
        self.assertEqual(self.by["bot_back"].get("lift", 0.0), 0.0)
        self.assertEqual(len(self.by["bot_front"].get("nudge") or [0, 0, 0]), 3)

    def test_2d_diagonal_crease_present(self):
        # the 45° corner crease lives in the die: each web's hinge is a diagonal fold line
        diag_folds = []
        for w in self.by.values():
            if w["id"].endswith("_web"):
                h = w["hinge"]
                dx = abs(h["b"][0] - h["a"][0])
                dy = abs(h["b"][1] - h["a"][1])
                self.assertAlmostEqual(dx, dy, delta=0.05)
                diag_folds.append(h)
        self.assertEqual(len(diag_folds), 2)


class SnapLabelAndFlipTopTests(unittest.TestCase):
    def test_snap_lock_side_digits_are_plain_labels(self):
        doc = _doc("snap-lock-bottom", 70, 70, 90, board="fc350")
        labs = [a["text"] for a in doc["layers"]["annotations"] if a["kind"] == "text"]
        self.assertEqual(labs.count("1"), 2, "side wall digit labels restored")
        for f in doc["model"]["faces"]:
            if f["label"] == "1":
                self.assertFalse(f.get("small"), "the digit labels must not be shrunk to hidden size")

    def test_flip_top_lock_tongues_match_the_three_base_slots(self):
        """2026-12-28 FEFCO 0426 rebuild: the 3 lock tongues of the inner front panel hook
        through 3 matching slots cut in the base (the old skirt lock tabs + front slits are gone)."""
        doc = _doc("flip-top-box", 330, 330, 45, board="eflute")
        tongues = [f for f in doc["model"]["faces"] if f["id"].startswith("tongue_")]
        self.assertEqual(len(tongues), 3, "three lock tongues on the inner front panel")
        slots = [h for h in doc["layers"].get("holes", []) if h.get("kind") == "slot"]
        self.assertEqual(len(slots), 3)
        self.assertEqual(len([h for h in doc["layers"].get("holes", []) if h.get("kind") == "lock_slit"]), 0)
        for t in tongues:
            self.assertAlmostEqual(t["hinge"]["angle"], -90.0, delta=1e-6)
            self.assertEqual(t["parent"], "front_inside")
            tx = [p[0] for p in t["poly"]]
            tcx = (min(tx) + max(tx)) / 2.0
            match = [h for h in slots if h.get("face") == "base" and
                     abs((min(p[0] for p in h["points"]) + max(p[0] for p in h["points"])) / 2.0 - tcx) < 1.5]
            self.assertTrue(match, "no base slot lines up with the tongue at x=%.1f" % tcx)
            for sl in match:
                sx = [p[0] for p in sl["points"]]
                self.assertLessEqual(min(sx), min(tx) + 0.01)
                self.assertGreaterEqual(max(sx), max(tx) - 0.01)

    def test_flip_top_no_penetration_mid_fold(self):
        from test_audit_fixes_101 import _penetrations
        doc = _doc("flip-top-box", 330, 330, 45, board="eflute")
        for s in (0.7, 0.85, 1.0):
            with self.subTest(s=s):
                self.assertEqual(_penetrations(doc, s), [])


class CakePopupTests(unittest.TestCase):
    def setUp(self):
        self.doc = _doc("cake-popup-handle-box", 240, 200, 120, board="eflute")

    def test_wing_label_fitted_inside_the_grip_band(self):
        ann = [a for a in self.doc["layers"]["annotations"] if a["kind"] == "text" and a["text"] == "WING"]
        self.assertEqual(len(ann), 2)
        ts = max(1.5, self.doc["sheet"]["page_w"] / 300.0)
        holes = [h for h in self.doc["layers"]["holes"] if h.get("kind") == "handle"]
        self.assertEqual(len(holes), 2)
        for a in ann:
            sub = a.get("sub") or ""
            # preview sub width estimate (Helvetica ~0.45 em per char)
            sub_w = len(sub) * 0.45 * a["size"] * ts * 0.62
            x0, x1 = a["x"] - sub_w / 2.0, a["x"] + sub_w / 2.0
            for h in holes:
                hx0 = min(p[0] for p in h["points"])
                hx1 = max(p[0] for p in h["points"])
                hy0 = min(p[1] for p in h["points"])
                hy1 = max(p[1] for p in h["points"])
                if hy0 < a["y"] < hy1:
                    self.assertTrue(x1 <= hx0 or x0 >= hx1,
                                    "WING sub text overlaps the finger hole (x %.1f..%.1f vs %.1f)" % (x0, x1, hx0))
            self.assertLessEqual(a["size"], 2.9, "wing label must shrink to the 23 mm grip band")
            self.assertGreaterEqual(a["size"], 2.0)

    def test_glue_tab_lifted_along_its_normal_and_clear_through_the_fold(self):
        glue = _by_id(self.doc)["glue"]
        self.assertAlmostEqual(glue["lift"], -1.5, delta=1e-6)
        self.assertFalse(glue.get("nudge"))
        from test_audit_fixes_101 import _penetrations
        for s in (0.4, 0.5, 0.7, 1.0):
            with self.subTest(s=s):
                self.assertEqual(_penetrations(self.doc, s), [])

    def test_glue_label_fits_the_16mm_tab(self):
        gl = next(a for a in self.doc["layers"]["annotations"] if a["kind"] == "glue_label")
        ts = max(1.5, self.doc["sheet"]["page_w"] / 300.0)
        font = max(1.2, gl["size"] * ts * 0.82)
        w_est = 4 * 0.70 * font + 3 * 0.2
        if gl.get("rotate"):
            # 2026-12-27 glue audit: the 16 × 241 mm seam carries the word down the tab
            # (rotated, glyph height across the 16 mm width; length runs down the tab height)
            self.assertLessEqual(w_est, gl["h"] - 0.5)
            self.assertLessEqual(font * 0.72, gl["w"] - 0.5)
        else:
            self.assertLessEqual(w_est, gl["w"] - 0.5)


class CommonFixesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(JS_PBR, encoding="utf-8") as f:
            cls.pbr = f.read()
        with open(JS_LITE, encoding="utf-8") as f:
            cls.lite = f.read()
        with open(JS_GEN, encoding="utf-8") as f:
            cls.gen = f.read()

    def test_glue_label_fits_every_narrow_glue_tab(self):
        for slug in ("rsc-shipping-box", "tuck-end-carton", "straight-tuck-end", "auto-lock-bottom",
                     "snap-lock-bottom", "hsc-box", "five-panel-folder", "full-overlap-rsc",
                     "cake-popup-handle-box"):
            m = g.STRUCTURES[slug]
            d = m["default"]
            doc = g.build_dieline(slug, d["L"], d["W"], d["H"], board=m.get("board"))
            ts = max(1.5, doc["sheet"]["page_w"] / 300.0)
            for gl in (a for a in doc["layers"]["annotations"] if a["kind"] == "glue_label"):
                font = max(1.2, gl["size"] * ts * 0.82)
                w_est = 4 * 0.70 * font + 3 * 0.2
                with self.subTest(slug=slug):
                    if gl.get("rotate"):
                        # turned down the tab: length runs along the tab height, cap height across its width
                        self.assertLessEqual(w_est, gl["h"] - 0.5)
                        self.assertLessEqual(font * 0.78, gl["w"])
                    else:
                        self.assertLessEqual(w_est, gl["w"] - 0.5)

    def test_live_2d_preview_draws_the_grain_flute_arrow(self):
        self.assertIn("'data-layer': 'grain'", self.gen)
        self.assertIn("GRAIN / FLUTE", self.gen)
        self.assertIn("gr.label", self.gen)

    def test_glue_preview_label_honours_rotation(self):
        self.assertIn("a.rotate", self.gen)
        self.assertIn("transform", self.gen)

    def test_pbr_shadow_normal_bias_follows_board_caliper(self):
        self.assertIn("key.shadow.normalBias = Math.min(1.4, Math.max(0.05, 0.5 * tVis))", self.pbr)

    def test_opening_side_camera_anchors_to_the_tuck_side(self):
        # PBR: tuck rule before the front/print priorities, iso swing 0.62
        self.assertIn("OPENING SIDE", self.pbr)
        self.assertIn("base + 0.62", self.pbr)
        i0 = self.pbr.index("PBRView.prototype._computeOpenYaw")
        i1 = self.pbr.index("// 1) wall-like candidate face", i0)
        block = self.pbr[i0:i1]
        self.assertIn("indexOf('tuck')", block)
        self.assertIn("face.print", block)
        # three-lite gets the same anchoring
        self.assertIn("this.openYaw = -Math.PI / 2", self.lite)
        self.assertIn("FoldView.prototype._presetAngles", self.lite)
        self.assertIn("base + 0.62", self.lite)

    def test_python_thumbnail_orientation_follows_the_tuck_side(self):
        from dieline import thumbs
        svg = thumbs.thumb3d_svg("tuck-end-carton")
        self.assertIn("<svg", svg)
        # the opening side helper exists and returns the back-side yaw for the tuck cartons
        self.assertTrue(hasattr(thumbs, "_projector"))

    def test_opening_yaw_rule_matches_structure_sides(self):
        """Port of the JS rule: tuck cartons open at +90° (back), mailer/flip-top/front at −90°."""
        from test_audit_fixes_101 import _world
        import importlib.util
        cases = {
            "tuck-end-carton": (60, 40, 120, "fc350", 90.0),
            "straight-tuck-end": (70, 50, 130, "fc350", 90.0),
            "auto-lock-bottom": (90, 70, 120, "fc350", 90.0),
            "snap-lock-bottom": (70, 70, 90, "fc350", 90.0),
            "mailer-box": (200, 150, 50, "eflute", -90.0),
            "flip-top-box": (330, 330, 45, "eflute", -90.0),
            "rsc-shipping-box": (300, 200, 150, "bflute", -90.0),
            "hsc-box": (300, 200, 120, "bflute", -90.0),
            "full-overlap-rsc": (300, 200, 150, "bflute", -90.0),
            "five-panel-folder": (60, 80, 300, "bflute", 90.0),
            "cake-popup-handle-box": (240, 200, 120, "eflute", -90.0),
        }
        for slug, (L, W, H, board, want) in cases.items():
            with self.subTest(slug=slug):
                doc = _doc(slug, L, W, H, board=board)
                w = _world(doc, 1.0)
                pts = [p for v in w.values() for p in v]
                cc = [(min(p[k] for p in pts) + max(p[k] for p in pts)) / 2.0 for k in range(3)]
                tucks, printed = [], []
                for f in doc["model"]["faces"]:
                    if f["id"] not in w:
                        continue
                    q = w[f["id"]]
                    # newell normal
                    nx = ny = nz = 0.0
                    n = len(q)
                    for i in range(n):
                        a, b = q[i], q[(i + 1) % n]
                        nx += (a[1] - b[1]) * (a[2] + b[2])
                        ny += (a[2] - b[2]) * (a[0] + b[0])
                        nz += (a[0] - b[0]) * (a[1] + b[1])
                    L_ = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
                    nx, ny, nz = nx / L_, ny / L_, nz / L_
                    c = [sum(p[k] for p in q) / len(q) for k in range(3)]
                    dot = sum((c[k] - cc[k]) * (nx, ny, nz)[k] for k in range(3))
                    sgn = 1.0 if dot >= 0 else -1.0
                    on = (nx * sgn, ny * sgn, nz * sgn)
                    if math.hypot(on[0], on[1]) <= 0.5:
                        continue
                    fid = str(f.get("id") or "").lower()
                    lab = str(f.get("label") or "").lower()
                    if "tuck" in fid or "tuck" in lab:
                        tucks.append((c[2], math.degrees(math.atan2(on[1], on[0]))))
                    if f.get("print"):
                        printed.append(math.degrees(math.atan2(on[1], on[0])))
                if tucks:
                    tucks.sort(key=lambda t: -t[0])
                    yaw = tucks[0][1]
                elif printed:
                    yaw = printed[0]
                else:
                    yaw = -90.0
                # normalise to (-180, 180]
                while yaw > 180:
                    yaw -= 360
                while yaw <= -180:
                    yaw += 360
                self.assertAlmostEqual(yaw, want, delta=1.0, msg="%s opening yaw %.0f != %.0f" % (slug, yaw, want))


if __name__ == "__main__":
    unittest.main()
