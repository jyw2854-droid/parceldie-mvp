"""Numeric cutout controls (mm): handle / window / hang-tab size + centre offset.

Covers resize, X/Y offsets, panel-bound clamping (a hole never crosses a fold / panel edge),
preset override, the long-carry-mailer structure, API + share-link round-trip and export parity
(SVG / PDF / DXF / AI + the free preview PNG).
"""
import base64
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

_TMP = tempfile.mkdtemp(prefix="parceldie-cutout-test-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "test-cutout.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "patandmat2854@gmail.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"


def build(slug, **opts):
    d0 = g.STRUCTURES[slug]["default"]
    return g.build_dieline(slug, d0["L"], d0["W"], d0["H"], units="mm", mode="inner",
                           board=g.STRUCTURES[slug]["board"], bleed=3.0, options=opts)


def _dxf_cut_count(doc):
    """One LINE per edge: closed loops emit n segments, open CUT polylines emit n-1."""
    return sum((len(lp["points"]) if lp.get("closed", True) else len(lp["points"]) - 1)
               for lp in doc["layers"]["cut"] + doc["layers"]["holes"])


def holes_of(doc, kind):
    return [h for h in doc["layers"]["holes"] if h.get("hole") and h.get("kind") == kind]


def loop_bbox(pts):
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def loop_size(pts):
    x0, y0, x1, y1 = loop_bbox(pts)
    return x1 - x0, y1 - y0


def loop_center(pts):
    x0, y0, x1, y1 = loop_bbox(pts)
    return (x0 + x1) / 2.0, (y0 + y1) / 2.0


def face_poly(doc, fid):
    for f in doc["model"]["faces"]:
        if f["id"] == fid:
            return [(p[0], -p[1]) for p in f["poly"]]
    raise KeyError(fid)


def assert_safe(tc, loop, poly, label=""):
    """Every vertex is inside the panel, at least 0.5 mm clear of any fold / edge."""
    pts = [tuple(p) for p in loop]
    tc.assertGreaterEqual(len(pts), 3, label)
    for p in pts:
        tc.assertTrue(g.point_in_poly(p, poly), "%s hole point %s outside panel" % (label, p))
        tc.assertGreaterEqual(g._min_edge_dist(p, poly), 0.5, "%s hole point %s too close to edge" % (label, p))


class HandleCutoutControlTests(unittest.TestCase):
    def test_top_slot_resize_and_offset(self):
        for slug in ("gable-box", "long-carry-mailer"):
            with self.subTest(slug=slug):
                base = build(slug)
                base_h = holes_of(base, "handle")
                self.assertEqual(len(base_h), 1 if slug == "long-carry-mailer" else 2)
                fid = base_h[0]["face"]
                base_c = {h["face"]: loop_center(h["points"]) for h in base_h}
                doc = build(slug, handle_w=70, handle_h=14, handle_x=20, handle_y=0)
                hs = holes_of(doc, "handle")
                self.assertEqual(len(hs), len(base_h))
                for h in hs:
                    w, hh = loop_size(h["points"])
                    self.assertAlmostEqual(w, 70.0, places=1)
                    self.assertAlmostEqual(hh, 14.0, places=1)
                    cx, cy = loop_center(h["points"])
                    cx0, cy0 = base_c[h["face"]]
                    self.assertAlmostEqual(cx - cx0, 20.0, places=1)
                    self.assertAlmostEqual(cy - cy0, 0.0, places=1)
                    assert_safe(self, h["points"], face_poly(doc, h["face"]), slug)
                info = doc["cutouts"]["handle"]
                self.assertTrue(info["custom"])
                self.assertFalse(info["clamped"])
                self.assertEqual(info["w"], 70.0)
                self.assertEqual(info["h"], 14.0)
                self.assertEqual(info["faces"], [h["face"] for h in base_h])
                # the 3D cutout preview carries the resized hole
                mf = {f["id"]: f for f in doc["model"]["faces"]}
                self.assertEqual(len(mf[fid]["holes"]), 1)
                mw, mh = loop_size(mf[fid]["holes"][0]["points"])
                self.assertAlmostEqual(mw, 70.0, places=1)
                self.assertAlmostEqual(mh, 14.0, places=1)
                self.assertNotEqual(doc["signature"], base["signature"])

    def test_offset_y_positive_is_up_on_the_dieline(self):
        a = build("gable-box", handle_w=60, handle_h=12, handle_x=0, handle_y=0)
        b = build("gable-box", handle_w=60, handle_h=12, handle_x=0, handle_y=6)
        ha = holes_of(a, "handle")[0]["points"]
        hb = holes_of(b, "handle")[0]["points"]
        _, ya = loop_center(ha)
        _, yb = loop_center(hb)
        # flat sheet y grows down -> +Y offset moves the hole UP (smaller y)
        self.assertAlmostEqual(ya - yb, 6.0, places=1)

    def test_side_oval_resize_and_offset(self):
        for slug in ("mailer-box", "rsc-shipping-box", "display-tray"):
            with self.subTest(slug=slug):
                base = build(slug, handle_style="side_oval")
                base_c = {h["face"]: loop_center(h["points"]) for h in holes_of(base, "handle")}
                doc = build(slug, handle_style="side_oval", handle_w=30, handle_h=20, handle_x=2, handle_y=-8)
                hs = holes_of(doc, "handle")
                self.assertEqual(len(hs), 2)
                for h in hs:
                    w, hh = loop_size(h["points"])
                    self.assertAlmostEqual(w, 30.0, places=1)
                    self.assertAlmostEqual(hh, 20.0, places=1)
                    cx, cy = loop_center(h["points"])
                    cx0, cy0 = base_c[h["face"]]
                    self.assertAlmostEqual(cx - cx0, 2.0, places=1)
                    self.assertAlmostEqual(cy - cy0, 8.0, places=1)  # -8 offset -> down (+y flat)
                    assert_safe(self, h["points"], face_poly(doc, h["face"]), slug)
                self.assertTrue(doc["cutouts"]["handle"]["custom"])


class WindowCutoutControlTests(unittest.TestCase):
    def test_window_custom_w_h_x_y_all_structures(self):
        for slug in g._WINDOW_FACE:
            fid = g._WINDOW_FACE[slug]
            d0 = g.STRUCTURES[slug]["default"]
            with self.subTest(slug=slug):
                if d0["L"] < 120:
                    continue
                for style in ("rect", "oval", "circle"):
                    doc = build(slug, window_style=style, window_w=50, window_h=30, window_x=12, window_y=6)
                    hs = holes_of(doc, "window")
                    self.assertEqual(len(hs), 1, "%s %s" % (slug, style))
                    h = hs[0]
                    self.assertEqual(h["face"], fid)
                    w, hh = loop_size(h["points"])
                    if style == "circle":
                        self.assertAlmostEqual(w, hh, places=1)
                        self.assertAlmostEqual(w, 30.0, places=1)  # min(50, 30) diameter
                    else:
                        self.assertAlmostEqual(w, 50.0, places=1)
                        self.assertAlmostEqual(hh, 30.0, places=1)
                    assert_safe(self, h["points"], face_poly(doc, fid), "%s %s" % (slug, style))
                    info = doc["cutouts"]["window"]
                    self.assertTrue(info["custom"])
                    self.assertEqual(info["style"], style)
                    self.assertEqual(info["faces"], [fid])

    def test_custom_size_overrides_preset_and_preset_updates_again(self):
        a = build("mailer-box", window_style="rect", window_size="small", window_w=80, window_h=40)
        b = build("mailer-box", window_style="rect", window_size="large", window_w=80, window_h=40)
        wa, ha = loop_size(holes_of(a, "window")[0]["points"])
        wb, hb = loop_size(holes_of(b, "window")[0]["points"])
        self.assertAlmostEqual(wa, 80.0, places=1)
        self.assertAlmostEqual(wb, 80.0, places=1)
        self.assertAlmostEqual(ha, 40.0, places=1)
        self.assertAlmostEqual(hb, 40.0, places=1)
        self.assertEqual(a["layers"]["holes"], b["layers"]["holes"])  # effective geometry is identical
        self.assertNotEqual(a["signature"], build("mailer-box", window_style="rect", window_w=70, window_h=40)["signature"])
        # without custom W/H the preset drives the size again
        small = build("mailer-box", window_style="rect", window_size="small")
        large = build("mailer-box", window_style="rect", window_size="large")
        ws, _ = loop_size(holes_of(small, "window")[0]["points"])
        wl, _ = loop_size(holes_of(large, "window")[0]["points"])
        self.assertGreater(wl, ws + 10.0)
        self.assertNotEqual(small["signature"], large["signature"])

    def test_window_offset_sign_and_clamping(self):
        base = build("mailer-box", window_style="rect", window_w=60, window_h=30)
        cx0, cy0 = loop_center(holes_of(base, "window")[0]["points"])
        moved = build("mailer-box", window_style="rect", window_w=60, window_h=30, window_x=25, window_y=10)
        cx, cy = loop_center(holes_of(moved, "window")[0]["points"])
        self.assertAlmostEqual(cx - cx0, 25.0, places=1)
        self.assertAlmostEqual(cy0 - cy, 10.0, places=1)  # +Y is up
        clamped = build("mailer-box", window_style="rect", window_w=999, window_h=999, window_x=999, window_y=999)
        info = clamped["cutouts"]["window"]
        self.assertTrue(info["clamped"])
        self.assertTrue(clamped["cutouts"]["notes"])
        h = holes_of(clamped, "window")[0]
        poly = face_poly(clamped, "lid")
        assert_safe(self, h["points"], poly, "clamped window")
        w, hh = loop_size(h["points"])
        self.assertAlmostEqual(w, info["max_w"], delta=0.2)
        self.assertAlmostEqual(hh, info["max_h"], delta=0.2)
        # critical invariants: never spills into the bleed / fold edge
        x0, y0, x1, y1 = g.poly_bbox(poly)
        lx0, ly0, lx1, ly1 = loop_bbox(h["points"])
        self.assertGreater(lx0 - x0, 7.0)
        self.assertGreater(x1 - lx1, 7.0)
        self.assertGreater(ly0 - y0, 7.0)
        self.assertGreater(y1 - ly1, 7.0)


class HangHoleControlTests(unittest.TestCase):
    def test_hang_hole_width_and_offset(self):
        for kind in ("round", "euro"):
            with self.subTest(kind=kind):
                doc = build("tuck-end-carton", hang_tab=kind, hang_hole_w=8, hang_hole_x=5)
                h = holes_of(doc, "hang")[0]
                w, hh = loop_size(h["points"])
                self.assertAlmostEqual(w, 8.0, places=1)
                self.assertGreater(hh, 2.0)
                info = doc["cutouts"]["hang"]
                self.assertTrue(info["custom"])
                self.assertAlmostEqual(info["x"], 5.0, places=1)
                self.assertAlmostEqual(info["w"], 8.0, places=1)
                assert_safe(self, h["points"], face_poly(doc, "hang_tab"), kind)
                base = build("tuck-end-carton", hang_tab=kind)
                self.assertNotEqual(doc["signature"], base["signature"])

    def test_hang_hole_is_clamped_inside_the_tab(self):
        doc = build("tuck-end-carton", hang_tab="euro", hang_hole_w=999, hang_hole_x=999)
        h = holes_of(doc, "hang")[0]
        poly = face_poly(doc, "hang_tab")
        assert_safe(self, h["points"], poly, "clamped hang hole")
        info = doc["cutouts"]["hang"]
        self.assertTrue(info["clamped"])
        x0, y0, x1, y1 = g.poly_bbox(poly)
        lx0, ly0, lx1, ly1 = loop_bbox(h["points"])
        self.assertGreater(lx0 - x0, 0.5)
        self.assertGreater(x1 - lx1, 0.5)


class ClampingAndValidationTests(unittest.TestCase):
    def test_extreme_values_never_cross_a_panel_edge(self):
        cases = [
            ("gable-box", {"handle_w": 999, "handle_h": 999, "handle_x": 999, "handle_y": 999}),
            ("gable-box", {"handle_w": 999, "handle_h": 999, "handle_x": -999, "handle_y": -999}),
            ("long-carry-mailer", {"handle_w": 999, "handle_h": 999, "handle_x": -999, "handle_y": 999}),
            ("suitcase-box", {"handle_w": 999, "handle_h": 999}),
            ("mailer-box", {"handle_style": "side_oval", "handle_w": 999, "handle_h": 999, "handle_x": 999}),
            ("rsc-shipping-box", {"handle_style": "side_oval", "handle_w": 999, "handle_h": 999, "handle_y": 999}),
            ("mailer-box", {"window_style": "rect", "window_w": 999, "window_h": 999, "window_x": 999, "window_y": 999}),
            ("mailer-box", {"window_style": "circle", "window_w": 999, "window_w": 999, "window_x": -999}),
            ("mailer-box", {"window_style": "oval", "window_w": 999, "window_h": 999}),
            ("hexagon-box", {"window_style": "oval", "window_w": 999, "window_h": 999}),
            ("tuck-end-carton", {"hang_tab": "round", "hang_hole_w": 999, "hang_hole_x": -999}),
        ]
        for slug, opts in cases:
            with self.subTest(slug=slug, opts=opts):
                doc = build(slug, **opts)
                hs = [h for h in doc["layers"]["holes"] if h.get("hole")]
                self.assertGreaterEqual(len(hs), 1, "expected at least one hole")
                for h in hs:
                    poly = face_poly(doc, h["face"])
                    assert_safe(self, h["points"], poly, "%s %s" % (slug, h.get("kind")))
                kinds = [h.get("kind") for h in hs]
                info = None
                if "handle" in kinds:
                    info = doc["cutouts"]["handle"]
                elif "window" in kinds:
                    info = doc["cutouts"]["window"]
                elif "hang" in kinds:
                    info = doc["cutouts"]["hang"]
                self.assertIsNotNone(info)
                self.assertTrue(info["clamped"], "%s should report clamped" % slug)
                self.assertTrue(doc["cutouts"]["notes"])
                for lp in doc["layers"]["cut"]:
                    for x, y in lp["points"]:
                        self.assertTrue(math.isfinite(x) and math.isfinite(y))

    def test_tiny_box_clamps_gracefully(self):
        for slug in ("tuck-end-carton", "mailer-box"):
            doc = g.build_dieline(slug, 40, 30, 40, board="fc350",
                                  options={"window_style": "rect", "window_w": 999, "window_h": 999})
            for h in holes_of(doc, "window"):
                assert_safe(self, h["points"], face_poly(doc, h["face"]), slug)
            self.assertTrue(doc["cutouts"]["window"]["clamped"])

    def test_invalid_numeric_option_is_rejected(self):
        with self.assertRaises(g.GeometryError) as cm:
            build("gable-box", handle_w="abc")
        self.assertEqual(cm.exception.code, "bad_option")
        with self.assertRaises(g.GeometryError):
            build("mailer-box", window_x=float("nan"))

    def test_defaults_do_not_change_signature(self):
        a = build("mailer-box")
        b = build("mailer-box", handle_w=None, window_w="", handle_x="")
        self.assertEqual(a["signature"], b["signature"])
        self.assertIsNone(a["cutouts"]["handle"])
        self.assertIsNone(a["cutouts"]["window"])
        self.assertEqual(a["cutouts"]["notes"], [])


class CutoutApiAndShareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as A
        A.app.config["TESTING"] = True
        cls.A = A
        cls.c = A.app.test_client()

    def test_api_returns_cutout_geometry_and_clamp_info(self):
        q = ("L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3"
             "&window_style=rect&window_w=80&window_h=40&window_x=15&window_y=-5")
        r = self.c.get("/api/dieline/mailer-box?" + q)
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        info = j["cutouts"]["window"]
        self.assertEqual(info["w"], 80.0)
        self.assertEqual(info["h"], 40.0)
        self.assertEqual(info["x"], 15.0)
        self.assertEqual(info["y"], -5.0)
        self.assertFalse(info["clamped"])
        direct = g.build_dieline("mailer-box", 200, 150, 50, board="eflute",
                                 options={"window_style": "rect", "window_w": 80, "window_h": 40,
                                          "window_x": 15, "window_y": -5})
        self.assertEqual(j["signature"], direct["signature"])
        # invalid numeric query -> 400 bad_option
        r2 = self.c.get("/api/dieline/mailer-box?L=200&W=150&H=50&board=eflute&handle_w=abc")
        self.assertEqual(r2.status_code, 400)
        self.assertEqual(r2.get_json()["error"], "bad_option")

    def test_generator_page_and_meta_expose_cutout_controls(self):
        html = self.c.get("/dieline/long-carry-mailer").data.decode()
        for i in ("optHandleW", "optHandleH", "optHandleX", "optHandleY", "optHandleReset",
                  "optWindowW", "optWindowH", "optWindowX", "optWindowY", "optWindowReset",
                  "optHangW", "optHangX", "optHangReset",
                  "handleCutoutControls", "windowCutoutControls", "hangCutoutControls"):
            self.assertIn('id="%s"' % i, html)
        self.assertIn("handle_w", html)
        self.assertIn("window_w", html)
        # new structure is registered and defaults to the top carry slot
        m = re.search(r'<script id="pageData" type="application/json">(.*?)</script>', html, re.S)
        data = json.loads(m.group(1))
        self.assertEqual(data["slug"], "long-carry-mailer")
        self.assertEqual(data["meta"]["options"]["handle_style"]["default"], "top_slot")
        self.assertTrue(data["meta"]["cutouts"]["handle"]["available"])
        # video-matched CAD blank: euro dog-bone handle exit cutout on the outer lid +
        # two small vertical pill pin slots on the inner lid (the snap-in handle's two feet)
        holes = data["doc"]["layers"]["holes"]
        handle_holes = [h for h in holes if h.get("kind") == "handle"]
        self.assertEqual(len(handle_holes), 1)
        self.assertEqual(handle_holes[0]["face"], "lid")
        self.assertEqual(sorted((h["face"], h["kind"]) for h in holes if h.get("kind") != "handle"),
                         [("inner_lid", "handle_mount"), ("inner_lid", "handle_mount")])

    def test_share_link_payload_round_trip(self):
        # exactly what the browser's buildSharePayload -> b64url JSON -> query string does
        opts = {"handle_style": "top_slot", "handle_w": 90, "handle_h": 16, "handle_x": 30, "handle_y": 4}
        cfg = {"v": 1, "L": 300, "W": 110, "H": 80, "u": "mm", "m": "inner", "b": "bflute", "bl": 3, "o": opts}
        tok = base64.urlsafe_b64encode(json.dumps(cfg).encode()).decode().rstrip("=")
        # the link carries the same options in the query string as syncUrl() writes
        q = "L=300&W=110&H=80&units=mm&mode=inner&board=bflute&bleed=3&handle_w=90&handle_h=16&handle_x=30&handle_y=4"
        r = self.c.get("/api/dieline/long-carry-mailer?" + q)
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        info = j["cutouts"]["handle"]
        self.assertEqual((info["w"], info["h"], info["x"], info["y"]), (90.0, 16.0, 30.0, 4.0))
        # the server-built first paint for the same URL is identical
        page = self.c.get("/dieline/long-carry-mailer?" + q).data.decode()
        m = re.search(r'<script id="pageData" type="application/json">(.*?)</script>', page, re.S)
        data = json.loads(m.group(1))
        self.assertEqual(data["doc"]["signature"], j["signature"])
        self.assertEqual(data["doc"]["cutouts"]["handle"]["w"], 90.0)
        self.assertTrue(tok)
        # the browser code really persists / restores numeric cutouts (share + projects + URL)
        js = self.c.get("/static/js/generator.js").data.decode()
        for key in ("handle_w", "handle_h", "handle_x", "handle_y", "window_w", "window_h",
                    "window_x", "window_y", "hang_hole_x", "hang_hole_w"):
            self.assertIn("'%s'" % key, js)
        self.assertIn("NUM_KEYS.forEach(function (k) {\n      var v = numOpt(state.options[k]);\n      if (v !== null) cfg.o[k] = v;", js)
        self.assertIn("NUM_KEYS.forEach(function (k) {\n          var v = numOpt(cfg.options[k]);", js)

    def test_unpaid_export_with_custom_cutout_still_402(self):
        for fmt in ("svg", "pdf", "dxf", "ai"):
            r = self.c.get("/api/export/mailer-box/%s?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3"
                           "&window_style=rect&window_w=80&window_h=40&window_x=15" % fmt)
            self.assertEqual(r.status_code, 402, fmt)


class CutoutExportParityTests(unittest.TestCase):
    def test_svg_pdf_dxf_ai_parity_for_custom_cutouts(self):
        variants = [
            ("mailer-box", {"window_style": "rect", "window_w": 60, "window_h": 30, "window_x": 10, "window_y": 5}),
            ("mailer-box", {"window_style": "rect", "window_w": 110, "window_h": 55, "window_x": -15, "window_y": -5}),
        ]
        docs = [build(s, **o) for s, o in variants]
        out = {}
        for fmt, fn in (("svg", ex.to_svg), ("pdf", ex.to_pdf), ("dxf", ex.to_dxf), ("ai", ex.to_ai)):
            blobs = [fn(d) for d in docs]
            self.assertNotEqual(blobs[0], blobs[1], "%s must reflect the resized/offset cutout" % fmt)
            out[fmt] = blobs
        # SVG: the cut layer's hole path has exactly the resized + offset bbox for each variant
        for d, blob in zip(docs, out["svg"]):
            root = ET.fromstring(blob.decode("utf-8"))
            groups = {c.get("id"): c for c in root.findall(NS + "g")}
            paths = groups["cut"].findall(NS + "path")
            self.assertEqual(len(paths), len(d["layers"]["cut"]) + len(d["layers"]["holes"]))
            hole_path = paths[-1].get("d")
            nums = [float(x) for x in re.findall(r"-?\d+(?:\.\d+)?", hole_path)]
            xs, ys = nums[0::2], nums[1::2]
            sh = d["sheet"]
            tx, ty = sh["margin"] - sh["minx"], sh["margin"] - sh["miny"]
            hx0, hy0, hx1, hy1 = loop_bbox(d["layers"]["holes"][-1]["points"])
            self.assertAlmostEqual(min(xs), hx0 + tx, delta=0.05)
            self.assertAlmostEqual(max(xs), hx1 + tx, delta=0.05)
            self.assertAlmostEqual(min(ys), hy0 + ty, delta=0.05)
            self.assertAlmostEqual(max(ys), hy1 + ty, delta=0.05)
        # DXF: one LINE per cut + hole edge on the CUT layer
        for d, blob in zip(docs, out["dxf"]):
            txt = blob.decode("ascii")
            expected = sum(len(lp["points"]) for lp in d["layers"]["cut"] + d["layers"]["holes"])
            self.assertEqual(txt.count("0\nLINE\n8\nCUT\n"), expected)
            self.assertNotIn("nan", txt.lower())
        # PDF + AI (PDF-based) are valid
        for fmt in ("pdf", "ai"):
            for blob in out[fmt]:
                self.assertTrue(blob.startswith(b"%PDF-"))
                self.assertIn(b"%%EOF", blob)
        # Free preview PNG also reflects the change (still a watermarked low-res PNG)
        pngs = [ex.to_preview_png(d) for d in docs]
        self.assertTrue(all(p.startswith(b"\x89PNG") for p in pngs))
        self.assertNotEqual(pngs[0], pngs[1])

    def test_handle_and_hang_custom_cutouts_export_to_all_formats(self):
        cases = [
            ("long-carry-mailer", {"handle_w": 100, "handle_h": 18, "handle_x": 25, "handle_y": 0}),
            ("tuck-end-carton", {"hang_tab": "euro", "hang_hole_w": 22, "hang_hole_x": 4}),
        ]
        for slug, opts in cases:
            with self.subTest(slug=slug):
                doc = build(slug, **opts)
                svg = ex.to_svg(doc).decode("utf-8")
                ET.fromstring(svg)
                self.assertNotIn("nan", svg.lower())
                self.assertTrue(ex.to_pdf(doc).startswith(b"%PDF-"))
                self.assertTrue(ex.to_ai(doc).startswith(b"%PDF-"))
                dxf = ex.to_dxf(doc).decode("ascii")
                expected = _dxf_cut_count(doc)
                self.assertEqual(dxf.count("0\nLINE\n8\nCUT\n"), expected)
                self.assertTrue(ex.to_preview_png(doc).startswith(b"\x89PNG"))


class LongCarryMailerTests(unittest.TestCase):
    def test_structure_is_registered_as_101st(self):
        self.assertEqual(len(g.STRUCTURE_ORDER), 102)
        self.assertIn("long-carry-mailer", g.STRUCTURES)
        m = g.STRUCTURES["long-carry-mailer"]
        self.assertEqual(m["category"], "ecommerce")
        self.assertEqual(m["default"], {"L": 720, "W": 250, "H": 250})
        spec = g.structure_options("long-carry-mailer")
        self.assertEqual(spec["handle_style"]["default"], "top_slot")
        self.assertIn("top_slot", spec["handle_style"]["values"])
        self.assertIn("side_oval", spec["handle_style"]["values"])

    def test_sequential_fold_windows(self):
        doc = build("long-carry-mailer")
        mf = {f["id"]: f for f in doc["model"]["faces"]}
        for fid in ("left", "right", "dust_bl", "dust_br", "dust_fl", "dust_fr"):
            self.assertLessEqual(mf[fid]["fold_e"], mf["back"]["fold_e"] + 1e-9, fid)
        self.assertLess(mf["back"]["fold_e"], mf["inner_lid"]["fold_e"])
        self.assertLess(mf["inner_lid"]["fold_e"], mf["lid"]["fold_e"])
        self.assertLess(mf["lid"]["fold_e"], mf["tuck"]["fold_e"] + 1e-9)
        self.assertEqual(mf["tuck"]["fold_e"], 1.0)
        # inner lid + lock-tab lower half fold together in the same window
        self.assertEqual(mf["lock_b"]["fold_s"], mf["inner_lid"]["fold_s"])
        self.assertEqual(mf["lock_b"]["fold_e"], mf["inner_lid"]["fold_e"])
        # at 10% only the side closure / dust flaps have started to move; walls & lids stay flat
        flat = g.fold_check(doc, 0.0)
        early = g.fold_check(doc, 0.10)
        self.assertTrue(all(abs(p[2]) < 0.01 for p in flat["lid"]))
        self.assertTrue(all(abs(p[2]) < 0.01 for p in flat["dust_bl"]))
        self.assertGreater(max(p[2] for p in early["dust_bl"]), 5.0)
        self.assertGreater(max(p[2] for p in early["left"]), 5.0)
        self.assertTrue(all(abs(p[2]) < 0.01 for p in early["lid"]))
        self.assertTrue(all(abs(p[2]) < 0.01 for p in early["inner_lid"]))

    def test_box_folds_cleanly_at_100_percent(self):
        doc = build("long-carry-mailer")
        fc = g.fold_check(doc, 1.0)
        Hm = 250 + 3.0
        lid_z = [p[2] for p in fc["lid"]]
        self.assertAlmostEqual(max(lid_z) - min(lid_z), 0.0, places=2)
        self.assertAlmostEqual(min(lid_z), Hm, places=2)        # lands closed on the wall tops
        inner_z = [p[2] for p in fc["inner_lid"]]
        self.assertAlmostEqual(max(inner_z) - min(inner_z), 0.0, places=2)
        self.assertAlmostEqual(min(inner_z), Hm, places=2)
        for fid in ("back", "front", "left", "right", "tuck", "inner_lid", "lock_t", "lock_b",
                    "dust_bl", "dust_br", "dust_fl", "dust_fr"):
            for p in fc[fid]:
                self.assertTrue(all(math.isfinite(v) for v in p), fid)
        # no gusset wings / front lock hole in the 5-panel CAD layout
        self.assertNotIn("wing_l", fc)
        self.assertNotIn("front_tab", fc)
        # outer lid sits one board thickness above the inner lid (nudge), tuck folds down outside the front wall
        lm = {f["id"]: f for f in doc["model"]["faces"]}
        self.assertAlmostEqual(lm["lid"]["nudge"][2], 3.0, places=2)
        front_y = min(p[1] for p in fc["front"])
        self.assertAlmostEqual(max(p[1] for p in fc["tuck"]), front_y, places=2)
        self.assertLess(lm["tuck"]["nudge"][1], 0.0)   # nudged to the OUTSIDE of the front wall
        # dust flaps end up inside the side walls, clear of the floor / top edges
        for fid in ("dust_bl", "dust_br", "dust_fl", "dust_fr"):
            zs = [p[2] for p in fc[fid]]
            self.assertGreaterEqual(min(zs), 1.0, fid)
            self.assertLessEqual(max(zs), Hm - 1.0, fid)
        # hidden lock tab: upper half stays on the front wall plane, lower half lands in the inner-lid plane
        self.assertAlmostEqual(min(p[2] for p in fc["lock_t"]), Hm - 42.0, places=1)
        self.assertAlmostEqual(max(p[2] for p in fc["lock_b"]), Hm, places=2)

    def test_every_preset_builds_and_exports(self):
        m = g.STRUCTURES["long-carry-mailer"]
        for (L, W, H) in m["presets"]:
            with self.subTest(L=L, W=W, H=H):
                doc = g.build_dieline("long-carry-mailer", L, W, H, board=m["board"])
                self.assertGreater(doc["stats"]["flat_w"], 100)
                self.assertGreater(doc["stats"]["flat_h"], 100)
                self.assertEqual(len(holes_of(doc, "handle")), 1)
                assert_safe(self, holes_of(doc, "handle")[0]["points"],
                            face_poly(doc, "lid"), "preset handle")
                pins = holes_of(doc, "handle_mount")
                self.assertEqual(len(pins), 2)
                for h in pins:
                    assert_safe(self, h["points"], face_poly(doc, "inner_lid"), "preset pin slot")
                svg = ex.to_svg(doc).decode("utf-8")
                ET.fromstring(svg)
                self.assertTrue(ex.to_pdf(doc).startswith(b"%PDF-"))
                self.assertNotIn("nan", ex.to_dxf(doc).decode("ascii").lower())

    def test_new_structure_pages_and_thumbnails(self):
        import app as A
        A.app.config["TESTING"] = True
        c = A.app.test_client()
        for path in ("/dieline/long-carry-mailer", "/api/dieline/long-carry-mailer?L=720&W=250&H=250&board=bflute",
                     "/thumb/long-carry-mailer.svg", "/thumb3d/long-carry-mailer.svg"):
            self.assertEqual(c.get(path).status_code, 200, path)
        # 2026-12-26 cleanup: long-carry-mailer is hidden from the public catalog (code kept,
        # direct URL still works); the catalog shows the 12 public structures.
        cat = c.get("/dielines?view=all").data.decode()
        self.assertNotIn('href="/dieline/long-carry-mailer"', cat)
        self.assertIn("%d public box structures" % len(A.VISIBLE_SLUGS), cat)
        health = c.get("/api/health").get_json()
        self.assertEqual(health["structures"], 102)


if __name__ == "__main__":
    unittest.main()
