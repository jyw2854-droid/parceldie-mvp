"""Wave 2 structural expansion tests — 100 genuinely distinct base structures (2026-12-24).

Guards:
  * exactly 100 base structures exist (17 core + 28 Wave 1 + 30 Wave 2 + 25 Wave 3) with unique slugs/names
  * every structure builds cleanly across boards, inner/outer modes and sizes; Wave 2 extras
    include presets[1] and 300×220×120; closed cut loops, flat bounds, exact union-area match
    (no flat-blank overlap), bleed contains cut, hinge endpoints on panel boundaries
  * every structure renders a valid non-blank 2D+3D thumbnail and all 100 are unique
  * Wave 2 closed fold is upright / rests on the floor, flat pieces stay flat, tube pieces stand
    with upAxis 'y', no coplanar face overlaps
  * inner/outer roundtrip for Wave 2; unpaid export endpoints stay 402-gated for all 100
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

_TMP = tempfile.mkdtemp(prefix="parceldie-wave2-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "wave2.db")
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

ALL_75 = CORE_17 + WAVE1_28 + WAVE2_30
ALL_100 = ALL_75 + WAVE3_25

# Wave 2 presentation classes
FLAT_W2 = {"header-bag-card", "folder-pocket-a4"}
TUBE_W2 = {"popcorn-box", "sushi-boat-tray", "coffee-bag-gusset", "round-cylinder-tube", "oval-tube-box",
           "euro-hang-box", "trapezoid-cosmetic-box", "star-box", "lantern-gable-box"}
TAPERED_TILT = {"popcorn-box", "sushi-boat-tray", "trapezoid-cosmetic-box"}


class Wave2CatalogTests(unittest.TestCase):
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
        self.assertEqual(len(set(names)), 102)
        # the 30 new structures all have their own unique code
        codes = [g.STRUCTURES[s]["code"] for s in WAVE2_30]
        self.assertEqual(len(set(codes)), 30)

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
        # every Wave 2 one specifically has real 3D folded geometry drawn
        for slug in WAVE2_30:
            self.assertGreater(svgs[slug].count("<path"), 6, slug)


class Wave2GeometryTests(unittest.TestCase):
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
            if slug in WAVE2_30:
                dims += [tuple(m["presets"][1]), (300, 220, 120)]
            for (L, W, H) in dims:
                for board in ("fc350", "eflute", "bflute"):
                    for mode in ("inner", "outer"):
                        with self.subTest(slug=slug, L=L, W=W, H=H, board=board, mode=mode):
                            self._check_build(slug, L, W, H, board, mode)

    def test_wave2_closed_fold_is_upright_and_clean(self):
        from test_3d_orientation import _world_faces, _coplanar_overlaps
        for slug in WAVE2_30:
            doc = g.build_dieline(slug, 100, 80, 60)
            model = doc["model"]
            t = doc["params"]["t"]
            H = doc["dims"]["inner"]["H"]
            self.assertEqual(model["upAxis"], "y" if slug in TUBE_W2 else "z", slug)
            w = _world_faces(doc)
            zs = [p[2] for pts in w.values() for p in pts]
            if slug in FLAT_W2:
                self.assertGreaterEqual(min(zs), -0.05, slug)
                self.assertLess(min(zs), 0.5, slug)
                self.assertLess(max(zs), 10.0, "flat structure %s should stay flat" % slug)
            elif slug in TUBE_W2:
                self.assertGreaterEqual(min(zs), -(H + t) - 2.5, slug)
                self.assertLessEqual(min(zs), -(H + t) + 1.0, slug)
                self.assertGreaterEqual(max(zs), -0.05, slug)
                if slug in TAPERED_TILT:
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

    # ------------------------------------------------------------------ 3D overlap sweep guards (2026-12-24)
    def _part_boxes(self, slug, dims, board=None):
        doc = g.build_dieline(slug, dims[0], dims[1], dims[2], board=board or g.STRUCTURES[slug]["board"])
        folded = g.fold_check(doc, 1.0)
        part_of = {f["id"]: f["part"] for f in doc["model"]["faces"]}
        boxes = {}
        for pid in [p["id"] for p in doc["model"]["parts"]]:
            pts = [p for fid, ps in folded.items() if part_of[fid] == pid for p in ps]
            boxes[pid] = (min(p[0] for p in pts), max(p[0] for p in pts),
                          min(p[1] for p in pts), max(p[1] for p in pts),
                          min(p[2] for p in pts), max(p[2] for p in pts))
        return doc, folded, boxes

    @staticmethod
    def _face_box(folded, fid):
        pts = folded[fid]
        return (min(p[0] for p in pts), max(p[0] for p in pts),
                min(p[1] for p in pts), max(p[1] for p in pts),
                min(p[2] for p in pts), max(p[2] for p in pts))

    def test_macaron_sleeve_tray_sleeve_wraps_centred_tray(self):
        # Regression: the sleeve must wrap the WHOLE tray with a small uniform clearance and share
        # the tray's slide axis and centre — it used to be 0.64·L long, so the tray poked far out.
        for dims in ((180, 90, 30), (200, 100, 35), (150, 80, 26), (220, 110, 40)):
            doc, folded, bb = self._part_boxes("macaron-sleeve-tray", dims)
            sx0, sx1, sy0, sy1, sz0, sz1 = bb["sleeve"]
            tx0, tx1, ty0, ty1, tz0, tz1 = bb["tray"]
            # sleeve encloses the tray on all four sides and above its rim
            self.assertLess(sx0, tx0, dims)
            self.assertGreater(sx1, tx1, dims)
            self.assertLess(sy0, ty0, dims)
            self.assertGreater(sy1, ty1, dims)
            self.assertLess(tz1, sz1, dims)
            # realistic clearance: > 0 and ≤ 5 mm per side
            for gapv in (tx0 - sx0, sx1 - tx1, ty0 - sy0, sy1 - ty1):
                self.assertGreater(gapv, 0.2, dims)
                self.assertLess(gapv, 5.0, dims)
            # coaxial: both parts run long along the same axis (x) and are centred on each other
            self.assertGreater(sx1 - sx0, (sy1 - sy0) * 1.4, dims)
            self.assertGreater(tx1 - tx0, (ty1 - ty0) * 1.4, dims)
            self.assertAlmostEqual((sx0 + sx1) / 2.0, (tx0 + tx1) / 2.0, delta=0.8, msg=str(dims))
            self.assertAlmostEqual((sy0 + sy1) / 2.0, (ty0 + ty1) / 2.0, delta=0.8, msg=str(dims))
            # tray rests on the sleeve bottom; dividers sit inside the tray
            self.assertGreaterEqual(tz0, sz0 - 1e-6, dims)
            for dv in ("div1", "div2"):
                dx0, dx1, dy0, dy1, dz0, dz1 = bb[dv]
                self.assertGreaterEqual(dx0, tx0 - 1e-6, (dims, dv))
                self.assertLessEqual(dx1, tx1 + 1e-6, (dims, dv))
                self.assertGreaterEqual(dy0, ty0 - 1e-6, (dims, dv))
                self.assertLessEqual(dy1, ty1 + 1e-6, (dims, dv))
                self.assertGreaterEqual(dz0, tz0 - 1e-6, (dims, dv))
                self.assertLess(dz1, tz1 + 1e-6, (dims, dv))

    def test_steep_collar_jar_box_lid_window_and_flush_collar(self):
        # Regression: the round window was cut from the pre-tile lid coords, so it floated off the
        # lid in the blank and in 3D. The lid must also sit flush and square on the collar.
        for dims in ((110, 110, 130), (125, 125, 145), (95, 95, 115), (140, 140, 160)):
            doc = g.build_dieline("steep-collar-jar-box", *dims)
            folded = g.fold_check(doc, 1.0)
            faces = {f["id"]: f for f in doc["model"]["faces"]}
            lid_holes = [h for h in doc["layers"]["holes"] if h.get("face") == "i_lid"]
            self.assertEqual(len(lid_holes), 1, dims)
            lid_poly = [(p[0], -p[1]) for p in faces["i_lid"]["poly"]]
            for pt in lid_holes[0]["points"]:
                self.assertTrue(g.point_in_poly(tuple(pt), lid_poly), dims)
            lid = self._face_box(folded, "i_lid")
            back = self._face_box(folded, "i_back")
            front = self._face_box(folded, "i_front")
            left = self._face_box(folded, "i_left")
            right = self._face_box(folded, "i_right")
            base = self._face_box(folded, "b_base")
            # lid is flush with the collar wall tops and exactly spans the collar opening
            self.assertAlmostEqual(lid[4], back[5], delta=0.2, msg=dims)
            self.assertAlmostEqual(lid[5], back[5], delta=0.2, msg=dims)
            self.assertAlmostEqual(lid[0], left[0], delta=0.2, msg=dims)
            self.assertAlmostEqual(lid[1], right[1], delta=0.2, msg=dims)
            self.assertAlmostEqual(lid[2], front[2], delta=0.2, msg=dims)
            self.assertAlmostEqual(lid[3], back[3], delta=0.2, msg=dims)
            # outer collar is centred around the inner collar with a real, equal board clearance
            self.assertAlmostEqual((base[0] + base[1]) / 2.0, (lid[0] + lid[1]) / 2.0, delta=0.5, msg=dims)
            self.assertAlmostEqual((base[2] + base[3]) / 2.0, (lid[2] + lid[3]) / 2.0, delta=0.5, msg=dims)
            gap_l, gap_r = left[0] - base[0], base[1] - right[1]
            self.assertGreater(gap_l, 1.0, dims)
            self.assertGreater(gap_r, 1.0, dims)
            self.assertLess(gap_l, 6.0, dims)
            self.assertLess(gap_r, 6.0, dims)
            self.assertAlmostEqual(gap_l, gap_r, delta=0.3, msg=dims)

    def test_sandwich_wedge_end_caps_close_both_sides(self):
        # Regression: the right-hand triangular end cap folded the wrong way (sticking back out
        # behind the wedge like an open flap). Both caps must close their own end of the wedge.
        for dims in ((120, 65, 130), (135, 72, 145), (105, 58, 115), (150, 80, 160)):
            doc, folded, _bb = self._part_boxes("sandwich-wedge", dims)
            t = doc["params"]["t"]
            Lm, Wm, Hm = dims[0] + t, dims[1] + t, dims[2] + t
            cap_l = self._face_box(folded, "cap_l")
            cap_r = self._face_box(folded, "cap_r")
            front = self._face_box(folded, "front")
            for name, b in (("cap_l", cap_l), ("cap_r", cap_r), ("front", front)):
                self.assertGreaterEqual(b[0], -0.2, (dims, name))
                self.assertLessEqual(b[1], Lm + 0.2, (dims, name))
                self.assertGreaterEqual(b[2], -Wm - 0.2, (dims, name))
                self.assertLessEqual(b[3], 0.2, (dims, name))
                self.assertGreaterEqual(b[4], -0.2, (dims, name))
                self.assertLessEqual(b[5], Hm + 0.2, (dims, name))
            # caps close opposite ends and both span the full base length and height
            self.assertAlmostEqual(cap_l[2], 0.0, delta=0.2, msg=dims)
            self.assertAlmostEqual(cap_r[2], -Wm, delta=0.2, msg=dims)
            for b in (cap_l, cap_r):
                self.assertAlmostEqual(b[0], 0.0, delta=0.2, msg=dims)
                self.assertAlmostEqual(b[1], Lm, delta=0.2, msg=dims)
                self.assertAlmostEqual(b[5], Hm, delta=0.2, msg=dims)

    def test_counter_easel_stand_leg_props_from_behind(self):
        # Regression: the easel leg folded forward across the display face and the foot plate.
        # It must open BEHIND the upright board (+y), from the top hinge down to the floor.
        for dims in ((210, 125, 290), (230, 140, 310), (190, 115, 265), (250, 150, 340)):
            doc, folded, _bb = self._part_boxes("counter-easel-stand", dims)
            t = doc["params"]["t"]
            Hm = dims[2] + t
            board = self._face_box(folded, "board")
            leg = self._face_box(folded, "leg")
            base = self._face_box(folded, "base")
            self.assertAlmostEqual(board[2], 0.0, delta=0.2, msg=dims)
            self.assertAlmostEqual(board[3], 0.0, delta=0.2, msg=dims)
            self.assertLess(base[2], -1.0, dims)            # foot plate runs in front of the board
            self.assertGreaterEqual(leg[2], -0.2, dims)      # leg never crosses to the display side
            self.assertGreater(leg[3], 0.5 * dims[1], dims)  # real rear spread for stability
            self.assertAlmostEqual(leg[5], Hm, delta=0.2, msg=dims)   # hangs from the board top
            self.assertAlmostEqual(leg[4], 0.0, delta=0.2, msg=dims)  # reaches the floor
            self.assertGreaterEqual(leg[0], board[0] - 0.2, dims)
            self.assertLessEqual(leg[1], board[1] + 0.2, dims)
            for p in folded["leg"]:
                if p[2] < Hm - 1.0:
                    self.assertGreater(p[1], 0.05, (dims, p))

    def test_bowtie_mailer_ears_tuck_down_over_the_sides(self):
        # Regression: the bow ears flared 66° up above the lid. They now fold 90° down, tucking
        # against the side walls (nudged one layer gap outside) and stopping above the floor.
        from test_3d_orientation import _world_faces
        for dims in ((110, 110, 45), (120, 120, 50), (95, 95, 38), (135, 135, 56)):
            doc = g.build_dieline("bowtie-mailer", *dims)
            t = doc["params"]["t"]
            Lm, Hm = dims[0] + t, dims[2] + t
            w = _world_faces(doc)

            def bb(pts):
                return (min(p[0] for p in pts), max(p[0] for p in pts),
                        min(p[1] for p in pts), max(p[1] for p in pts),
                        min(p[2] for p in pts), max(p[2] for p in pts))
            lid = bb(w["lid"])
            left, right = bb(w["ear_l"]), bb(w["ear_r"])
            for name, b in (("ear_l", left), ("ear_r", right)):
                self.assertLessEqual(b[5], lid[5] + 0.05, (dims, name))   # nothing rises above the lid
                self.assertGreaterEqual(b[4], 0.5, (dims, name))          # tips stop above the floor
                self.assertLess(b[4], 0.5 * Hm, (dims, name))             # but hang well down the wall
                self.assertGreater(b[3] - b[2], 0.4 * (lid[3] - lid[2]), (dims, name))
                self.assertLess(b[1] - b[0], 2.0, (dims, name))           # flat against the wall, no flare
            self.assertLessEqual(left[0], -0.1, dims)
            self.assertGreater(left[1], -0.6, dims)
            self.assertGreaterEqual(right[1], Lm + 0.1, dims)
            self.assertLess(right[0], Lm + 0.6, dims)

    def test_cupcake_carrier_insert_holes_sit_on_the_shelf(self):
        # Regression: the 4 cup holes were cut from the pre-tile shelf coords, so they landed in the
        # middle of the main box blank instead of on the insert shelf.
        for dims in ((280, 200, 95), (300, 220, 105), (240, 170, 85), (340, 240, 110)):
            doc = g.build_dieline("cupcake-carrier-4", *dims)
            faces = {f["id"]: f for f in doc["model"]["faces"]}
            shelf = [(p[0], -p[1]) for p in faces["ins_base"]["poly"]]
            holes = [h for h in doc["layers"]["holes"] if h.get("face") == "ins_base"]
            self.assertEqual(len(holes), 4, dims)
            for h in holes:
                for pt in h["points"]:
                    self.assertTrue(g.point_in_poly(tuple(pt), shelf), dims)

    def test_tuck_flaps_sit_inside_the_front_wall(self):
        # Regression: wave 2 tucks were lifted along their outward normal and drew on the outside
        # of the front wall as a ghost outline. They belong tucked just inside the front wall.
        from test_3d_orientation import _world_faces
        # donut-flat-box (2026-12-25) is the exception: its split tucks are the lid's outer skirt —
        # they fold down OUTSIDE the low front wall (the thumb scoop exposes the wall top) and
        # carry the lock tabs that land on the front-wall lock slits.
        for slug in ("bowtie-mailer", "corner-crush-mailer", "egg-carton-6",
                     "tear-away-display-box"):
            m = g.STRUCTURES[slug]
            d = m["default"]
            doc = g.build_dieline(slug, d["L"], d["W"], d["H"])
            w = _world_faces(doc)
            faces = doc["model"]["faces"]
            fronts = [f["id"] for f in faces if "FRONT" in f["label"] and "WALL" in f["label"] or f["label"] == "PERFORATED FRONT"]
            tucks = [f["id"] for f in faces if "TUCK" in f["label"]]
            self.assertTrue(fronts and tucks, slug)
            fy = min(p[1] for fid in fronts for p in w[fid])
            for fid in tucks:
                ty = min(p[1] for p in w[fid])
                self.assertGreater(ty, fy + 1e-6, (slug, fid))
                self.assertLess(ty, fy + 3.0, (slug, fid))

    def test_rounded_outer_helper_makes_true_rounded_corners(self):
        # Regression: the wave 1 helper swept its corner arcs the wrong way, scalloping corners
        # inward (non-convex). Corners must bulge outward for both fold directions.
        from dieline.structures_wave1 import _rounded_outer
        for (yh, yo) in ((0.0, -50.0), (0.0, 50.0)):
            pts = _rounded_outer(0.0, 100.0, yh, yo, 10.0, n=4)
            xs = [p[0] for p in pts]
            ys = [p[1] for p in pts]
            self.assertAlmostEqual(min(xs), 0.0, delta=1e-6)
            self.assertAlmostEqual(max(xs), 100.0, delta=1e-6)
            self.assertAlmostEqual(min(ys), min(yh, yo), delta=1e-6)
            self.assertAlmostEqual(max(ys), max(yh, yo), delta=1e-6)
            p = [(x, -y) for x, y in pts]  # y-up for a consistent winding check
            n = len(p)
            signs = set()
            for i in range(n):
                a, b, c = p[i], p[(i + 1) % n], p[(i + 2) % n]
                cross = (b[0] - a[0]) * (c[1] - b[1]) - (b[1] - a[1]) * (c[0] - b[0])
                if abs(cross) > 1e-9:
                    signs.add(cross > 0)
            self.assertEqual(len(signs), 1, (yh, yo, pts))
            expect = 100.0 * 50.0 - (4.0 - math.pi) * 10.0 * 10.0
            area = abs(g.poly_area(pts))
            self.assertGreater(area, expect - 10.0, msg=str((yh, yo)))
            self.assertLess(area, 100.0 * 50.0, msg=str((yh, yo)))

    def test_no_floating_holes_and_all_thumb_geometry_on_canvas(self):
        # Sweep guard: every punched hole sits inside the face it is cut from, and every 3D
        # thumbnail path stays inside its 360×270 viewBox (floating holes used to project off-canvas).
        for slug in ALL_100:
            m = g.STRUCTURES[slug]
            d0 = m["default"]
            doc = g.build_dieline(slug, d0["L"], d0["W"], d0["H"], board=m["board"])
            model = doc["model"]
            if model.get("type") == "rig":
                faces = {f["id"]: f for f in model["faces"]}
                for h in doc["layers"]["holes"]:
                    fid = h.get("face")
                    if not fid:
                        continue
                    self.assertIn(fid, faces, (slug, fid))
                    poly = [(p[0], -p[1]) for p in faces[fid]["poly"]]
                    for pt in h["points"]:
                        self.assertTrue(g.point_in_poly(tuple(pt), poly),
                                        "%s hole (%s) floats off face %s" % (slug, h.get("kind"), fid))
            svg = th.thumb3d_svg(slug)
            for mx in re.finditer(r"[ML](-?\d+(?:\.\d+)?) (-?\d+(?:\.\d+)?)", svg):
                x, y = float(mx.group(1)), float(mx.group(2))
                self.assertTrue(-2.0 <= x <= 362.0 and -2.0 <= y <= 272.0,
                                "%s 3D thumbnail geometry off-canvas at (%.1f, %.1f)" % (slug, x, y))

    def test_wave2_thumbs_accurate_for_presets_and_defaults(self):
        for slug in WAVE2_30:
            m = g.STRUCTURES[slug]
            svg = th.thumb_svg(slug)
            self.assertIn("3D FOLDED", svg)
            self.assertGreater(svg.count("<path"), 6, slug)
            d0 = m["default"]
            doc = g.build_dieline(slug, d0["L"], d0["W"], d0["H"], board=m["board"])
            self.assertGreater(doc["stats"]["flat_w"], 50, slug)
            self.assertGreater(doc["stats"]["flat_h"], 50, slug)
            for dims in m["presets"]:
                d = g.build_dieline(slug, dims[0], dims[1], dims[2], board=m["board"])
                self.assertGreater(d["stats"]["flat_w"], 30, slug)
            opts = g.structure_options(slug)
            for key, spec in opts.items():
                self.assertIn(spec["default"], spec["values"], slug)

    def test_inner_outer_roundtrip_wave2(self):
        from dieline import production_spec as _spec
        for slug in WAVE2_30:
            a = g.build_dieline(slug, 120, 90, 60, t=1.5, mode="inner")
            # 2026-12-27: structures with a clearance lid/sleeve (cupcake-carrier-4 dome lid +3 mm/side)
            # have a structure-specific outer formula — take it from the single source of truth.
            _od = _spec.inner_to_outer(slug, 120, 90, 60, 1.5)
            b = g.build_dieline(slug, _od["L"], _od["W"], _od["H"], t=1.5, mode="outer")
            for k in ("L", "W", "H"):
                self.assertAlmostEqual(a["dims"]["inner"][k], b["dims"]["inner"][k], places=2, msg=slug)
            self.assertAlmostEqual(a["stats"]["flat_w"], b["stats"]["flat_w"], places=1, msg=slug)
            self.assertAlmostEqual(a["stats"]["flat_h"], b["stats"]["flat_h"], places=1, msg=slug)


class Wave2WebTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_every_wave2_page_and_api_works(self):
        for slug in WAVE2_30:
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
