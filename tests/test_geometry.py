import math
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dieline import geometry as g  # noqa: E402

SIZES = {
    "small": (60, 40, 25),
    "medium": (200, 150, 80),
    "large": (400, 300, 200),
}


def folded_bbox(doc):
    fc = g.fold_check(doc, 1.0)
    xs = [p[0] for v in fc.values() for p in v]
    ys = [p[1] for v in fc.values() for p in v]
    zs = [p[2] for v in fc.values() for p in v]
    return (min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))


class GeometryMatrixTests(unittest.TestCase):
    def test_all_structures_across_sizes_boards_modes(self):
        from dieline import production_spec as spec
        for slug, meta in g.STRUCTURES.items():
            d0 = meta["default"]
            dims_list = [(d0["L"], d0["W"], d0["H"])] + [tuple(p) for p in meta["presets"][:2]]
            dims_list.append((300, 220, 120) if slug != "hexagon-box" else (240, 208, 90))
            for (L, W, H) in dims_list:
                for board in g.BOARD_BY_KEY:
                    bt = g.BOARD_BY_KEY[board]["t"]
                    for mode in ("inner", "outer"):
                        with self.subTest(slug=slug, L=L, W=W, H=H, board=board, mode=mode):
                            if mode == "outer":
                                od = spec.inner_to_outer(slug, L, W, H, bt)
                                Lq, Wq, Hq = od["L"], od["W"], od["H"]
                            else:
                                Lq, Wq, Hq = L, W, H
                            try:
                                doc = g.build_dieline(slug, Lq, Wq, Hq, units="mm", mode=mode, board=board, bleed=3.0)
                            except g.GeometryError as e:
                                # Phase 2 board × structure matrix: blocked combinations must refuse to build
                                if e.code == "board_blocked":
                                    self.assertEqual(spec.board_check(slug, board, bt)["level"], "block")
                                    continue
                                # out-of-range outer sizes derived for tiny boxes are a legitimate refusal
                                # (Phase 2 §4 adds dimension range / minimum panel width / size-linked blocks)
                                self.assertIn(e.code, ("too_small", "bad_dimension", "panel_too_narrow", "board_size_blocked"),
                                              "%s %s: %s" % (slug, board, e.message))
                                continue
                            self.check_doc(doc)

    def check_doc(self, doc):
        st = doc["stats"]
        sh = doc["sheet"]
        for k in ("flat_w", "flat_h", "cut_length", "fold_length", "net_area_m2", "net_area_sqin", "blank_area_m2"):
            self.assertTrue(math.isfinite(st[k]), k)
        self.assertGreater(st["flat_w"], 0)
        self.assertGreater(st["flat_h"], 0)
        self.assertGreater(st["cut_length"], 0)
        self.assertGreater(st["fold_length"], 0)
        self.assertGreater(st["net_area_m2"], 0)
        self.assertAlmostEqual(sh["page_w"], sh["w"] + 2 * sh["margin"], places=2)
        self.assertAlmostEqual(sh["page_h"], sh["h"] + 2 * sh["margin"], places=2)
        # layers present
        self.assertGreaterEqual(len(doc["layers"]["cut"]), 1)
        self.assertGreaterEqual(len(doc["layers"]["fold"]), 1)
        self.assertGreaterEqual(len(doc["layers"]["bleed"]), 1)
        # every coordinate finite
        for layer in ("cut", "fold", "bleed", "holes"):
            for lp in doc["layers"].get(layer, []):
                for (x, y) in lp["points"]:
                    self.assertTrue(math.isfinite(x) and math.isfinite(y))
        # cut loops closed and non-degenerate; open CUT polylines (slits / internal cut boundaries) non-degenerate too
        closed_cut = []
        for lp in doc["layers"]["cut"]:
            pts = lp["points"]
            if lp.get("closed", True):
                self.assertGreaterEqual(len(pts), 3)
                self.assertGreater(abs(g.poly_area([tuple(p) for p in pts])), 1.0)
                closed_cut.append(lp)
            else:
                self.assertGreaterEqual(len(pts), 2)
                ln = sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))
                self.assertGreater(ln, 0.5)
        # outline area == sum of face areas (no overlapping or inverted panels)
        outline_area = sum(g.poly_area([tuple(p) for p in lp["points"]]) for lp in closed_cut)
        face_area = st.get("net_area_mm2", st["net_area_m2"] * 1e6)
        self.assertGreater(outline_area, 0)
        self.assertLess(abs(outline_area - face_area) / max(face_area, 1.0), 0.005, "outline vs face area mismatch")
        # bleed loops contain the cut
        bpts = [p for lp in doc["layers"]["bleed"] for p in lp["points"]]
        cut_pts = [p for lp in doc["layers"]["cut"] for p in lp["points"]]
        bx0 = min(p[0] for p in bpts); bx1 = max(p[0] for p in bpts)
        by0 = min(p[1] for p in bpts); by1 = max(p[1] for p in bpts)
        for (x, y) in cut_pts:
            self.assertGreaterEqual(x, bx0 - 0.05)
            self.assertLessEqual(x, bx1 + 0.05)
            self.assertGreaterEqual(y, by0 - 0.05)
            self.assertLessEqual(y, by1 + 0.05)
        # 3D model
        m = doc["model"]
        if m["type"] == "rig":
            ids = [f["id"] for f in m["faces"]]
            self.assertEqual(len(ids), len(set(ids)), "duplicate face ids")
            for f in m["faces"]:
                pts = f["poly"]
                for (x, y) in pts:
                    self.assertTrue(math.isfinite(x) and math.isfinite(y))
                self.assertGreaterEqual(len(pts), 3)
                self.assertGreater(abs(g.poly_area([tuple(p) for p in pts])), 1e-3)
                if f["hinge"]:
                    self.assertIn(f["parent"], ids)
                    a = tuple(f["hinge"]["a"]); b = tuple(f["hinge"]["b"])
                    self.assertTrue(self._on_boundary(a, pts), "hinge a not on face %s" % f["id"])
                    self.assertTrue(self._on_boundary(b, pts), "hinge b not on face %s" % f["id"])
                    self.assertLessEqual(abs(f["hinge"]["angle"]), 180.0)
            fc = g.fold_check(doc, 1.0)
            for fid, pts in fc.items():
                for p in pts:
                    self.assertTrue(all(math.isfinite(v) for v in p))
        else:
            self.assertEqual(m["type"], "pillow")
            self.assertGreater(m["P"], 0)
            self.assertGreater(m["L"], 0)
        self.assertRegex(doc["signature"], r"^[0-9a-f]{32}$")

    def _on_boundary(self, p, poly):
        n = len(poly)
        for i in range(n):
            if g._pt_on_seg(p, poly[i], poly[(i + 1) % n], eps=1e-2):
                return True
        return False


class DimensionMathTests(unittest.TestCase):
    def test_inner_outer_roundtrip(self):
        from dieline import production_spec as spec
        for slug in g.STRUCTURE_ORDER:
            board = g.STRUCTURES[slug]["board"]
            t = g.BOARD_BY_KEY[board]["t"]
            with self.subTest(slug=slug):
                a = g.build_dieline(slug, 120, 90, 60, units="mm", mode="inner", board=board)
                od = spec.inner_to_outer(slug, 120, 90, 60, t)
                b = g.build_dieline(slug, od["L"], od["W"], od["H"], units="mm", mode="outer", board=board)
                for k in ("L", "W", "H"):
                    self.assertAlmostEqual(a["dims"]["inner"][k], b["dims"]["inner"][k], places=2)
                    self.assertAlmostEqual(a["dims"]["outer"][k], b["dims"]["outer"][k], places=2)
                    self.assertAlmostEqual(a["dims"]["mfg"][k], a["dims"]["inner"][k] + t, places=2)
                self.assertAlmostEqual(a["stats"]["flat_w"], b["stats"]["flat_w"], places=1)
                self.assertAlmostEqual(a["stats"]["flat_h"], b["stats"]["flat_h"], places=1)

    def test_units_convert(self):
        a = g.build_dieline("tuck-end-carton", 60, 40, 120, units="mm", mode="inner", board="fc350")
        b = g.build_dieline("tuck-end-carton", 6, 4, 12, units="cm", mode="inner", board="fc350")
        c = g.build_dieline("tuck-end-carton", 60 / 25.4, 40 / 25.4, 120 / 25.4, units="in", mode="inner", board="fc350")
        for other in (b, c):
            for k in ("L", "W", "H"):
                self.assertAlmostEqual(a["dims"]["inner"][k], other["dims"]["inner"][k], places=2)
            self.assertAlmostEqual(a["stats"]["flat_w"], other["stats"]["flat_w"], places=1)

    def test_thickness_affects_panel_sizes(self):
        a = g.build_dieline("rsc-shipping-box", 300, 200, 150, mode="inner", t=1.5)
        b = g.build_dieline("rsc-shipping-box", 300, 200, 150, mode="inner", t=4.0)
        self.assertAlmostEqual(b["dims"]["mfg"]["L"] - a["dims"]["mfg"]["L"], 2.5, places=2)
        self.assertAlmostEqual(b["dims"]["outer"]["L"] - a["dims"]["outer"]["L"], 5.0, places=2)
        self.assertGreater(b["stats"]["cut_length"], a["stats"]["cut_length"])

    def test_hexagon_derives_across_flats(self):
        d = g.build_dieline("hexagon-box", 150, 999, 70, board="fc350")
        self.assertAlmostEqual(d["dims"]["inner"]["W"], 150 * math.sqrt(3) / 2, places=2)
        self.assertAlmostEqual(d["dims"]["across_flats"], 150 * math.sqrt(3) / 2, places=2)

    def test_validation_errors(self):
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("nope", 100, 100, 100)
        self.assertEqual(cm.exception.code, "unknown_structure")
        for bad in (0, -5, float("nan"), float("inf")):
            with self.assertRaises(g.GeometryError):
                g.build_dieline("mailer-box", bad, 100, 100)
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("mailer-box", 100, 100, 100, units="furlong")
        self.assertEqual(cm.exception.code, "bad_unit")
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("mailer-box", 100, 100, 100, mode="sideways")
        self.assertEqual(cm.exception.code, "bad_mode")
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("mailer-box", 100, 100, 100, t=50)
        self.assertEqual(cm.exception.code, "bad_thickness")
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("mailer-box", 100, 100, 100, bleed=-1)
        self.assertEqual(cm.exception.code, "bad_bleed")
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("mailer-box", 4, 4, 4, board="fc350")
        self.assertEqual(cm.exception.code, "too_small")

    def test_signature_stable_and_sensitive(self):
        a = g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=3)
        b = g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=3)
        c = g.build_dieline("mailer-box", 201, 150, 50, board="eflute", bleed=3)
        d = g.build_dieline("mailer-box", 200, 150, 50, board="bflute", bleed=3)
        self.assertEqual(a["signature"], b["signature"])
        self.assertNotEqual(a["signature"], c["signature"])
        self.assertNotEqual(a["signature"], d["signature"])


class FoldConsistencyTests(unittest.TestCase):
    """At 100% fold the closed box must measure `inside + board` on every axis (crease-to-crease)."""

    def _check(self, slug, L, W, H, board, expect):
        doc = g.build_dieline(slug, L, W, H, mode="inner", board=board)
        t = doc["params"]["t"]
        Lm, Wm, Hm = L + t, W + t, H + t
        x0, x1, y0, y1, z0, z1 = folded_bbox(doc)
        ex, ey, ez = expect(L, W, H, t, Lm, Wm, Hm)
        self.assertAlmostEqual(x1 - x0, ex, delta=max(1.0, 0.02 * ex))
        self.assertAlmostEqual(y1 - y0, ey, delta=max(1.0, 0.02 * ey))
        self.assertAlmostEqual(z1 - z0, ez, delta=max(1.0, 0.02 * ez))
        # everything stays above the base plane (small tolerance for lock tabs)
        self.assertGreaterEqual(z0, -6.0)
        self.assertLessEqual(z1, max(Hm, Wm) + 2.0)

    def test_tuck_end_cartons(self):
        # tube: x = L + t, y = H + t, z = W + t
        for slug in ("tuck-end-carton", "straight-tuck-end"):
            with self.subTest(slug=slug):
                self._check(slug, 60, 40, 120, "fc350", lambda L, W, H, t, Lm, Wm, Hm: (Lm, Hm, Wm))
                self._check(slug, 100, 60, 150, "fc350", lambda L, W, H, t, Lm, Wm, Hm: (Lm, Hm, Wm))

    def test_sleeve(self):
        self._check("sleeve-box", 160, 100, 40, "fc350", lambda L, W, H, t, Lm, Wm, Hm: (Wm, Lm, Hm))

    def test_rsc(self):
        self._check("rsc-shipping-box", 300, 200, 150, "bflute", lambda L, W, H, t, Lm, Wm, Hm: (Lm, Hm, Wm))
        self._check("rsc-shipping-box", 250, 180, 120, "eflute", lambda L, W, H, t, Lm, Wm, Hm: (Lm, Hm, Wm))

    def test_mailer(self):
        # FEFCO 0427 double-roll side wall: the base spans L + 2(t + g) and the exterior is
        # cavity_L + 2·s_side (s_side = 2t + g, g = 2.5t).  Model height = wall panel H + t.
        doc = g.build_dieline("mailer-box", 200, 150, 50, mode="inner", board="eflute")
        t = doc["params"]["t"]
        groll = 2.5 * t
        s_side = 2 * t + groll
        x0, x1, y0, y1, z0, z1 = folded_bbox(doc)
        self.assertAlmostEqual(x1 - x0, 200 + 2 * (t + groll), delta=1.0)
        self.assertAlmostEqual(y1 - y0, 150 + t, delta=1.5)
        self.assertAlmostEqual(z1 - 0.0, 50 + t, delta=1.0)
        self.assertEqual(doc["dims"]["outer"], {"L": 213.5, "W": 153.0, "H": 53.0})
        self.assertAlmostEqual(200 + 2 * (t + groll), 210.5, places=2)
        self.assertAlmostEqual(200 + 2 * s_side, 213.5, places=2)
        self.assertGreaterEqual(z0, -6.0)

    def test_auto_lock_and_snap_lock_bottom(self):
        self._check("snap-lock-bottom", 70, 70, 90, "fc350", lambda L, W, H, t, Lm, Wm, Hm: (Lm, Hm, Wm))
        self._check("auto-lock-bottom", 90, 70, 120, "fc350", lambda L, W, H, t, Lm, Wm, Hm: (Lm, Hm, Wm))
        # bottom flaps lie inside the bottom plane (constant y = -Hm)
        doc = g.build_dieline("snap-lock-bottom", 70, 70, 90, mode="inner", board="fc350")
        fc = g.fold_check(doc, 1.0)
        Hm = 90 + doc["params"]["t"]
        for k in ("bot_side_side_l", "bot_side_side_r", "bot_back", "bot_front"):
            ys = [p[1] for p in fc[k]]
            zs = [p[2] for p in fc[k]]
            self.assertLess(max(ys) - min(ys), 0.01, "bottom flap must be planar")
            self.assertAlmostEqual(ys[0], -Hm, delta=0.01)
            self.assertGreaterEqual(min(zs), -0.01)
            self.assertLessEqual(max(zs), 70 + doc["params"]["t"] + 0.01)

    def test_gable(self):
        doc = g.build_dieline("gable-box", 160, 90, 100, mode="inner", board="fc350")
        t = doc["params"]["t"]
        x0, x1, y0, y1, z0, z1 = folded_bbox(doc)
        rise = max(18.0, 0.5 * 90)
        handle = min(60.0, max(25.0, 0.55 * (90 + t)))
        self.assertAlmostEqual(x1 - x0, 160 + t, delta=1.0)
        self.assertAlmostEqual(z1 - z0, 90 + t, delta=1.0)
        self.assertAlmostEqual(y1 - y0, (100 + t) + rise + handle, delta=2.5)
        fc = g.fold_check(doc, 1.0)
        # both handles stand back-to-back over the centre of the box
        for k in ("handle_front", "handle_back"):
            xs = [p[0] for p in fc[k]]; zs = [p[2] for p in fc[k]]
            self.assertAlmostEqual(sum(xs) / len(xs), 80 + t / 2, delta=1.0)
            self.assertAlmostEqual(sum(zs) / len(zs), (90 + t) / 2, delta=1.5)

    def test_display_tray(self):
        doc = g.build_dieline("display-tray", 200, 150, 90, mode="inner", board="eflute")
        t = doc["params"]["t"]
        x0, x1, y0, y1, z0, z1 = folded_bbox(doc)
        self.assertAlmostEqual(x1 - x0, 200 + t, delta=1.0)
        self.assertAlmostEqual(y1 - y0, 150 + t, delta=1.0)
        self.assertAlmostEqual(z1, 90 + t, delta=1.0)
        # front lip is lower than the back wall
        fc = g.fold_check(doc, 1.0)
        front_z = max(p[2] for p in fc["front"])
        back_z = max(p[2] for p in fc["back"])
        self.assertLess(front_z, back_z * 0.6)

    def test_two_piece_and_hexagon_assembly(self):
        doc = g.build_dieline("two-piece-box", 180, 120, 60, mode="inner", board="fc350")
        t = doc["params"]["t"]
        fc = g.fold_check(doc, 1.0)
        base_z = max(p[2] for p in fc["b_base"])
        lid_z = max(p[2] for p in fc["l_base"])
        self.assertAlmostEqual(base_z, 0.0, places=3)
        self.assertAlmostEqual(lid_z, 60 + t + 0.8, delta=0.2)
        # lid walls hang down from its cap and overlap the base walls outside them
        lid_wall_min = min(p[2] for p in fc["l_left"])
        self.assertLess(lid_wall_min, lid_z - 10)
        lid_x = [p[0] for p in fc["l_left"]]
        base_x = [p[0] for p in fc["b_left"]]
        self.assertLess(min(lid_x), min(base_x))  # lid sits outside the base wall
        # hexagon: tabs fold flush into neighbouring wall planes and stay inside the wall height
        hx = g.build_dieline("hexagon-box", 150, 130, 70, mode="inner", board="fc350")
        hfc = g.fold_check(hx, 1.0)
        h_b = 70 + hx["params"]["t"]
        for k in range(6):
            tab = hfc["b_tab%d" % k]
            wall = hfc["b_wall%d" % ((k + 1) % 6)]
            # distance of tab points to the neighbour wall plane == 0
            p0, p1, p2 = wall[0], wall[1], wall[2]
            ux, uy, uz = p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2]
            vx, vy, vz = p2[0] - p0[0], p2[1] - p0[1], p2[2] - p0[2]
            nx, ny, nz = uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx
            nl = math.sqrt(nx * nx + ny * ny + nz * nz)
            for p in tab:
                d = abs((p[0] - p0[0]) * nx + (p[1] - p0[1]) * ny + (p[2] - p0[2]) * nz) / nl
                self.assertLess(d, 0.05)
                self.assertLessEqual(p[2], h_b + 0.05)
                self.assertGreaterEqual(p[2], -0.05)

    def test_pillow_model(self):
        doc = g.build_dieline("pillow-box", 150, 80, 35, board="fc350")
        m = doc["model"]
        self.assertEqual(m["type"], "pillow")
        self.assertAlmostEqual(m["L"], 150, places=2)
        self.assertAlmostEqual(m["W"], 80, places=2)
        self.assertAlmostEqual(m["H"], 35, places=2)
        self.assertGreater(m["P"], 40)
        # the end creases are curved: fold layer contains multi-point arcs
        curved = [lp for lp in doc["layers"]["fold"] if len(lp["points"]) > 2]
        self.assertGreaterEqual(len(curved), 4)

    def test_mailer_slots_inside_base(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute")
        self.assertEqual(len(doc["layers"]["holes"]), 4)
        base_loop = max(doc["layers"]["cut"], key=lambda lp: abs(g.poly_area([tuple(p) for p in lp["points"]])))
        base_pts = [tuple(p) for p in base_loop["points"]]
        for hole in doc["layers"]["holes"]:
            c = g.poly_centroid([tuple(p) for p in hole["points"]])
            self.assertTrue(g.point_in_poly(c, base_pts))


if __name__ == "__main__":
    unittest.main()
