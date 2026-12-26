"""Structural options: handle cutouts, windows, thumb notches, hang tabs, tear strips —
plus real catalog thumbnail SVGs. Verifies geometry stays clean (inside panels, finite, no
overlaps), changes the design signature, and exports cleanly to SVG / PDF / DXF."""
import math
import os
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from collections import Counter

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-opt-test-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "test-options.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "patandmat2854@gmail.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import thumbs as th  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"


def build(slug, L=None, W=None, H=None, board=None, **opts):
    d0 = g.STRUCTURES[slug]["default"]
    return g.build_dieline(slug, d0["L"] if L is None else L, d0["W"] if W is None else W,
                           d0["H"] if H is None else H,
                           units="mm", mode="inner", board=board or g.STRUCTURES[slug]["board"], bleed=3.0,
                           options=opts)


def holes_of(doc, kind=None):
    return [h for h in doc["layers"]["holes"] if h.get("hole") and (kind is None or h.get("kind") == kind)]


def face_poly(doc, fid):
    for f in doc["model"]["faces"]:
        if f["id"] == fid:
            return [(p[0], -p[1]) for p in f["poly"]]  # back to flat y-down coords
    raise KeyError(fid)


def assert_loop_inside(tc, loop_pts, poly, margin=0.5, label=""):
    pts = [tuple(p) for p in loop_pts]
    tc.assertGreaterEqual(len(pts), 3, label)
    tc.assertGreater(abs(g.poly_area(pts)), 1.0, "degenerate hole %s" % label)
    for p in pts:
        tc.assertTrue(g.point_in_poly(p, poly), "%s hole point %s outside panel" % (label, p))
        tc.assertGreaterEqual(g._min_edge_dist(p, poly), margin, "%s hole point %s too close to panel edge" % (label, p))


def check_doc_clean(tc, doc):
    """Finite coords, closed cut loops, union outline area == sum of panel areas."""
    st = doc["stats"]
    for k in ("flat_w", "flat_h", "cut_length", "fold_length", "perf_length", "net_area_m2", "blank_area_m2"):
        tc.assertTrue(math.isfinite(st[k]), k)
    for layer in ("cut", "fold", "bleed", "holes", "perf"):
        for lp in doc["layers"].get(layer, []):
            for (x, y) in lp["points"]:
                tc.assertTrue(math.isfinite(x) and math.isfinite(y), layer)
    # only closed loops bound the blank; open CUT polylines (wing cut-outs, slits) lie inside it
    outline_area = sum(g.poly_area([tuple(p) for p in lp["points"]])
                       for lp in doc["layers"]["cut"] if lp.get("closed", True))
    face_area = st["net_area_mm2"]
    tc.assertLess(abs(outline_area - face_area) / max(face_area, 1.0), 0.005,
                  "outline %.1f vs face %.1f mismatch" % (outline_area, face_area))
    if doc["model"].get("type") == "rig":
        for m in doc["model"]["faces"]:
            for (x, y) in m["poly"]:
                tc.assertTrue(math.isfinite(x) and math.isfinite(y))
            for h in m.get("holes", []):
                tc.assertGreaterEqual(len(h["points"]), 3)


class GableHandleTests(unittest.TestCase):
    def test_gable_default_has_two_clear_handle_holes(self):
        for board in ("fc300", "fc350", "eflute"):
            for (L, W, H) in ((160, 90, 100), (200, 120, 90), (110, 60, 80), (260, 140, 140)):
                with self.subTest(board=board, L=L, W=W, H=H):
                    doc = build("gable-box", L, W, H, board=board)
                    hs = holes_of(doc, "handle")
                    self.assertEqual(len(hs), 2)
                    self.assertEqual(sorted(h["face"] for h in hs), ["handle_back", "handle_front"])
                    for h in hs:
                        poly = face_poly(doc, h["face"])
                        assert_loop_inside(self, h["points"], poly, margin=1.0, label="gable handle %s" % h["face"])
                        # the hole must be unmistakably large (stadium ~ 20 mm high)
                        ys = [p[1] for p in h["points"]]
                        xs = [p[0] for p in h["points"]]
                        self.assertGreater(max(xs) - min(xs), 18.0)
                        self.assertGreater(max(ys) - min(ys), 8.0)
                    # the 3D model carries the same holes on the handle faces
                    mf = {f["id"]: f for f in doc["model"]["faces"]}
                    self.assertEqual(len(mf["handle_front"]["holes"]), 1)
                    self.assertEqual(len(mf["handle_back"]["holes"]), 1)

    def test_gable_handle_none_removes_holes(self):
        a = build("gable-box")
        b = build("gable-box", handle_style="none")
        self.assertEqual(len(holes_of(a, "handle")), 2)
        self.assertEqual(len(holes_of(b, "handle")), 0)
        self.assertNotEqual(a["signature"], b["signature"])
        self.assertLess(b["stats"]["cut_length"], a["stats"]["cut_length"])
        self.assertEqual(b["options"]["handle_style"], "none")
        check_doc_clean(self, b)


class SideHandleTests(unittest.TestCase):
    TARGETS = {
        "rsc-shipping-box": ["p2", "p4"],
        "mailer-box": ["wl_outer", "wr_outer"],
        "two-piece-box": ["b_left", "b_right"],
        "display-tray": ["left", "right"],
    }

    def test_side_oval_holes_fit_walls(self):
        for slug, faces in self.TARGETS.items():
            d0 = g.STRUCTURES[slug]["default"]
            variants = [(d0["L"], d0["W"], d0["H"]), tuple(g.STRUCTURES[slug]["presets"][0]),
                        tuple(g.STRUCTURES[slug]["presets"][-1])]
            for (L, W, H) in variants:
                for board in ("fc350", "eflute"):
                    from dieline import production_spec as _spec
                    if _spec.board_check(slug, board, g.BOARD_BY_KEY[board]["t"])["level"] == "block":
                        continue  # blocked by the Phase 2 board × structure matrix
                    with self.subTest(slug=slug, L=L, W=W, H=H, board=board):
                        doc = build(slug, L, W, H, board=board, handle_style="side_oval")
                        hs = holes_of(doc, "handle")
                        self.assertEqual(len(hs), 2)
                        self.assertEqual(sorted(h["face"] for h in hs), sorted(faces))
                        for h in hs:
                            poly = face_poly(doc, h["face"])
                            assert_loop_inside(self, h["points"], poly, margin=0.5, label="%s %s" % (slug, h["face"]))
                        base = build(slug, L, W, H, board=board)
                        self.assertEqual(len(holes_of(base, "handle")), 0)
                        self.assertNotEqual(doc["signature"], base["signature"])
                        check_doc_clean(self, doc)

    def test_invalid_handle_for_structure_is_ignored(self):
        doc = build("pillow-box", handle_style="side_oval", window_style="rect")
        self.assertEqual(doc["options"]["handle_style"], "none")
        self.assertEqual(doc["options"]["window_style"], "none")


class WindowTests(unittest.TestCase):
    def test_window_styles_all_structures(self):
        for slug in g._WINDOW_FACE:
            fid = g._WINDOW_FACE[slug]
            d0 = g.STRUCTURES[slug]["default"]
            for ws in ("rect", "circle", "oval"):
                for size in ("small", "medium", "large"):
                    with self.subTest(slug=slug, style=ws, size=size):
                        doc = build(slug, window_style=ws, window_size=size)
                        hs = holes_of(doc, "window")
                        self.assertEqual(len(hs), 1, "window hole missing")
                        h = hs[0]
                        self.assertEqual(h["face"], fid)
                        poly = face_poly(doc, fid)
                        assert_loop_inside(self, h["points"], poly, margin=0.5, label="%s %s %s" % (slug, ws, size))
                        mf = {f["id"]: f for f in doc["model"]["faces"]}
                        self.assertEqual(len(mf[fid]["holes"]), 1)
                        self.assertEqual(mf[fid]["holes"][0]["kind"], "window")
                        none_doc = build(slug)
                        self.assertNotEqual(doc["signature"], none_doc["signature"])
                        check_doc_clean(self, doc)

    def test_window_size_and_style_change_signature(self):
        a = build("mailer-box", window_style="rect", window_size="small")
        b = build("mailer-box", window_style="rect", window_size="large")
        c = build("mailer-box", window_style="circle", window_size="large")
        self.assertEqual(len({a["signature"], b["signature"], c["signature"]}), 3)

    def test_window_on_small_box_never_escapes_panel(self):
        for slug in ("tuck-end-carton", "snap-lock-bottom", "sleeve-box"):
            with self.subTest(slug=slug):
                doc = g.build_dieline(slug, 40, 30, 40, board="fc350",
                                      options={"window_style": "oval", "window_size": "large"})
                for h in holes_of(doc, "window"):
                    assert_loop_inside(self, h["points"], face_poly(doc, h["face"]), margin=0.5, label=slug)
                check_doc_clean(self, doc)


class ThumbNotchTests(unittest.TestCase):
    def test_thumb_notch_changes_cut_and_is_clean(self):
        for slug in sorted(g._THUMB_STRUCTURES):
            with self.subTest(slug=slug):
                base = build(slug)
                doc = build(slug, thumb_notch="on")
                self.assertNotEqual(doc["signature"], base["signature"])
                # the notch removes a semicircle from a flap edge -> less panel area, longer cut
                self.assertLess(doc["stats"]["net_area_mm2"], base["stats"]["net_area_mm2"])
                self.assertGreater(doc["stats"]["cut_length"], base["stats"]["cut_length"])
                check_doc_clean(self, doc)
                fc = g.fold_check(doc, 1.0)
                for pts in fc.values():
                    for p in pts:
                        self.assertTrue(all(math.isfinite(v) for v in p))


class HangTabTests(unittest.TestCase):
    def test_hang_tab_round_and_euro(self):
        for slug in sorted(g._HANG_STRUCTURES):
            for kind in ("round", "euro"):
                with self.subTest(slug=slug, kind=kind):
                    doc = build(slug, hang_tab=kind)
                    self.assertNotEqual(doc["signature"], build(slug)["signature"])
                    mf = {f["id"]: f for f in doc["model"]["faces"]}
                    self.assertIn("hang_tab", mf)
                    tab = mf["hang_tab"]
                    self.assertEqual(tab["parent"], "back")
                    self.assertIsNotNone(tab["hinge"])
                    ts = [(p[0], -p[1]) for p in tab["poly"]]  # back to flat y-down coords
                    self.assertGreater(abs(g.poly_area(ts)), 200.0)
                    hs = holes_of(doc, "hang")
                    self.assertEqual(len(hs), 1)
                    self.assertEqual(hs[0]["face"], "hang_tab")
                    assert_loop_inside(self, hs[0]["points"], ts, margin=0.5, label="hang tab hole")
                    # folded: the tab lies in the top plane (same height as the back top edge) beyond the back wall
                    fc = g.fold_check(doc, 1.0)
                    back = fc["back"]
                    tpts = fc["hang_tab"]
                    back_z = max(p[2] for p in back)
                    back_y = max(p[1] for p in back)
                    self.assertLess(max(abs(p[1] - back_y) for p in tpts), 0.05, "hang tab must be in the top plane")
                    self.assertGreater(max(p[2] for p in tpts), back_z + 5.0, "hang tab must extend beyond the back wall")
                    check_doc_clean(self, doc)


class TearStripTests(unittest.TestCase):
    def test_tear_strip_layer_in_all_exports(self):
        for slug in sorted(g._TEAR_STRUCTURES):
            with self.subTest(slug=slug):
                base = build(slug)
                doc = build(slug, tear_strip="on")
                self.assertNotEqual(doc["signature"], base["signature"])
                perf = doc["layers"]["perf"]
                self.assertEqual(len(perf), 1)
                self.assertEqual(perf[0]["kind"], "tear")
                self.assertGreater(doc["stats"]["perf_length"], 10.0)
                self.assertEqual(len(base["layers"]["perf"]), 0)
                mf = {f["id"]: f for f in doc["model"]["faces"]}
                self.assertTrue(any(f.get("perf") for f in mf.values()), "3D model should carry the tear line")
                # SVG: dedicated PERF group with dashed violet path
                svg = ex.to_svg(doc).decode("utf-8")
                root = ET.fromstring(svg)
                groups = {c.get("id"): c for c in root.findall(NS + "g")}
                self.assertIn("perf", groups)
                self.assertEqual(groups["perf"].get("stroke"), "#7C3AED")
                self.assertIn("stroke-dasharray", groups["perf"].attrib)
                self.assertEqual(len(groups["perf"].findall(NS + "path")), 1)
                # base variant has no PERF group
                self.assertNotIn('id="perf"', ex.to_svg(base).decode("utf-8"))
                # PDF: perforation colour + legend entry
                pdf = ex.to_pdf(doc).decode("latin1")
                self.assertIn("Perforation / tear strip", pdf)
                # DXF: PERF layer + PERFO linetype + LINE on PERF
                dxf = ex.to_dxf(doc).decode("ascii")
                self.assertIn("\n2\nPERF\n", dxf)
                self.assertIn("PERFO", dxf)
                self.assertGreater(dxf.count("0\nLINE\n8\nPERF\n"), 0)
                check_doc_clean(self, doc)

    def test_tear_strip_and_window_export_valid_across_formats(self):
        doc = build("mailer-box", tear_strip="on", window_style="rect", window_size="large",
                    handle_style="side_oval", thumb_notch="on")
        svg = ex.to_svg(doc).decode("utf-8")
        ET.fromstring(svg)
        self.assertNotIn("nan", svg.lower())
        pdf = ex.to_pdf(doc)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertIn(b"%%EOF", pdf)
        dxf = ex.to_dxf(doc).decode("ascii")
        self.assertNotIn("nan", dxf.lower())
        lines = re.findall(
            r"0\nLINE\n8\nCUT\n10\n([-\d.]+)\n20\n([-\d.]+)\n30\n0\n11\n([-\d.]+)\n21\n([-\d.]+)\n31\n0\n", dxf)
        deg = Counter()
        for x1, y1, x2, y2 in lines:
            deg[(round(float(x1), 2), round(float(y1), 2))] += 1
            deg[(round(float(x2), 2), round(float(y2), 2))] += 1
        self.assertEqual([k for k, v in deg.items() if v % 2], [])
        png = ex.to_preview_png(doc)
        self.assertTrue(png.startswith(b"\x89PNG"))


class OptionExportMatrixTests(unittest.TestCase):
    def test_every_option_value_exports_cleanly(self):
        variants = {
            "handle_style": ["top_slot", "side_oval"],
            "window_style": ["rect", "circle", "oval"],
            "window_size": ["small", "medium", "large"],
            "thumb_notch": ["on"],
            "hang_tab": ["round", "euro"],
            "tear_strip": ["on"],
        }
        for slug in g.STRUCTURE_ORDER:
            spec = g.structure_options(slug)
            for key, values in variants.items():
                for val in values:
                    if val not in spec[key]["values"]:
                        continue
                    with self.subTest(slug=slug, key=key, val=val):
                        opts = {key: val}
                        if key == "window_style":
                            opts["window_size"] = "large"
                        doc = build(slug, **opts)
                        self.assertEqual(doc["options"][key], val)
                        svg = ex.to_svg(doc).decode("utf-8")
                        ET.fromstring(svg)
                        self.assertNotIn("nan", svg.lower())
                        self.assertTrue(ex.to_pdf(doc).startswith(b"%PDF-"))
                        dxf = ex.to_dxf(doc).decode("ascii")
                        self.assertNotIn("nan", dxf.lower())
                        check_doc_clean(self, doc)


class ThumbnailTests(unittest.TestCase):
    def test_all_thumbnails_valid_and_accurate(self):
        for slug in g.STRUCTURE_ORDER:
            with self.subTest(slug=slug):
                svg = th.thumb_svg(slug)
                root = ET.fromstring(svg)
                self.assertTrue(root.tag.endswith("svg"))
                self.assertEqual(root.get("viewBox"), "0 0 264 168")
                paths = root.findall(".//" + NS + "path")
                self.assertGreater(len(paths), 3)
                text = svg.lower()
                self.assertNotIn("nan", text)
                self.assertIn("#e11d48", text)   # red cut lines
                self.assertIn("#2563eb", text)   # blue fold lines
                self.assertIn("2d dieline", text)
                self.assertIn("3d folded", text)

    def test_gable_thumbnail_punches_the_handle_hole(self):
        svg = th.thumb_svg("gable-box")
        # 3D faces are filled with evenodd so the handle slots show as real holes
        self.assertGreaterEqual(svg.count('fill-rule="evenodd"'), 10)
        self.assertIn("gable", svg.lower())
        root = ET.fromstring(svg)
        # some 3D face path has 2+ sub paths (panel + punched hole)
        multi = [p for p in root.findall(".//" + NS + "path") if p.get("fill-rule") == "evenodd" and (p.get("d") or "").count("M") >= 2]
        self.assertGreaterEqual(len(multi), 2, "gable handle hole should be punched on front + back handle panels")

    def test_thumbnails_are_cached(self):
        a = th.thumb_svg("mailer-box")
        b = th.thumb_svg("mailer-box")
        self.assertIs(a, b)


class OptionApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as A
        A.app.config["TESTING"] = True
        cls.A = A
        cls.c = A.app.test_client()

    def test_api_options_and_invalid(self):
        r = self.c.get("/api/dieline/gable-box?L=160&W=90&H=100&units=mm&mode=inner&board=fc350&bleed=3&handle_style=none")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertEqual(j["options"]["handle_style"], "none")
        self.assertEqual(len(j["layers"]["holes"]), 0)
        r2 = self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3&window_style=star")
        self.assertEqual(r2.status_code, 400)
        self.assertEqual(r2.get_json()["error"], "bad_option")
        # generator page exposes the option spec for its structure
        html = self.c.get("/dieline/mailer-box").data.decode()
        self.assertIn("window_style", html)
        self.assertIn("never leaves your device", html)
        self.assertIn("/thumb/", html)

    def test_unpaid_export_with_options_still_402(self):
        for qs in ("handle_style=side_oval", "window_style=rect&window_size=large", "tear_strip=on"):
            for fmt in ("svg", "pdf", "dxf"):
                r = self.c.get("/api/export/mailer-box/%s?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3&%s" % (fmt, qs))
                self.assertEqual(r.status_code, 402, (qs, fmt))

    def test_options_change_signature_so_new_credit_is_needed(self):
        c = self.A.app.test_client()
        r = c.post("/api/checkout", json={"tier": "single", "sandbox": True})
        oid = r.get_json()["order_id"]
        c.post("/api/checkout/sandbox-complete", json={"order_id": oid})
        base = "L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3"
        r1 = c.get("/api/export/mailer-box/svg?" + base)
        self.assertEqual(r1.status_code, 200)
        # same size, but with a window option -> different design signature -> needs a new credit
        r2 = c.get("/api/export/mailer-box/svg?" + base + "&window_style=rect")
        self.assertEqual(r2.status_code, 402)
        self.assertEqual(r2.get_json()["error"], "no_credits")

    def test_thumbnail_route(self):
        for slug in g.STRUCTURE_ORDER:
            r = self.c.get("/thumb/%s.svg" % slug)
            self.assertEqual(r.status_code, 200, slug)
            self.assertEqual(r.mimetype, "image/svg+xml")
            self.assertIn("max-age", r.headers.get("Cache-Control", ""))
            self.assertTrue(r.data.startswith(b"<svg"))
        self.assertEqual(self.c.get("/thumb/nope.svg").status_code, 404)
        gable = self.c.get("/thumb/gable-box.svg").data.decode()
        self.assertIn("#e11d48", gable.lower())
        self.assertGreater(gable.lower().count("#2563eb"), 0)  # blue fold lines present
        # /dielines?view=all embeds every unique structure thumbnail;
        # the +view=templates catalog embeds every preset thumbnail
        import app as _A
        html = self.c.get("/dielines?view=all").data.decode()
        for slug in _A.VISIBLE_SLUGS:
            self.assertIn('src="/thumb2d/%s.svg"' % slug, html)
        # every structure keeps its 2D thumbnail route (hidden structures too)
        for slug in g.STRUCTURE_ORDER:
            self.assertEqual(self.c.get("/thumb2d/%s.svg" % slug).status_code, 200, slug)
        cat = self.c.get("/dielines").data.decode()
        for slug in _A.VISIBLE_SLUGS:
            self.assertIn('src="/thumb2d/%s.svg"' % slug, cat)
        from dieline import catalog_presets as cp
        cat_t = self.c.get("/dielines?view=templates").data.decode()
        for p in _A.VISIBLE_PRESETS:
            self.assertIn('src="/thumb2d/p/%s.svg"' % p["slug"], cat_t)
        for p in cp.PRESETS:
            r = self.c.get("/thumb/p/%s.svg" % p["slug"])
            self.assertEqual(r.status_code, 200, p["slug"])
            self.assertTrue(r.data.startswith(b"<svg"), p["slug"])
        self.assertEqual(self.c.get("/thumb/p/nope.svg").status_code, 404)


if __name__ == "__main__":
    unittest.main()
