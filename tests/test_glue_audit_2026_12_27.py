"""2026-12-27 glue-face audit — regression guards.

User feedback after the 2nd reopen batch: "접착면이 왜 없냐" (why is there no glue face?).

Root causes found by the audit:
  * common 2D-preview renderer (static/js/generator.js): the glue hatch (#FFE3B8, 0.55 stroke)
    and outline (#FFD699) were drawn straight over the kraft panel fill (#ba8c62) and the
    GLUE marker (#B45309, capped at 0.26·min(w,h)) was ~4 mm tall — on the default 2D tab the
    bond area was practically invisible on every structure.
  * the GLUE marker was fitted to the glue face bounding box only, so on tapered / slanted
    tabs (tuck-end seam, cake-slice tabs, sushi glue lap) the word crossed the real polygon.
  * three batch-2 structures had NO corner bond at all (blind butt joints that splay open on a
    real board): donut-flat-box, egg-carton-6, hotdog-tray -> added 4 corner glue tabs each.

Guards:
  * every glue face of the 28 public structures carries a GLUE marker whose rotated glyph box
    (preview scale ts = page_w / 300) sits inside the actual glue polygon, inside the sheet,
    clear of every other label and of the face's cut-outs;
  * the 2D preview paints glue with the high-contrast cream wash / dark amber hatch / haloed
    GLUE word and no longer contains the old invisible colours;
  * the export renderers honour arbitrary glue-marker rotation (SVG, PDF, DXF, free PNG);
  * the three repaired structures are classified 'glued' with 4 is_glue tabs, the tabs land
    against the inside of the back/front walls (donut, egg) or inside the end lip (hotdog) and
    the fold stays penetration-free at every sampled stop;
  * the structure page states "glued — N glue face(s)" or "No glue required" honestly.
"""
import math
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

_TMP = tempfile.mkdtemp(prefix="parceldie-glue-audit-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "ga.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import glue_audit as ga  # noqa: E402
from test_reopen_batch1_2026_12_27 import world_faces  # noqa: E402
from test_reopen_batch2_2026_12_27 import _pierce_pairs  # noqa: E402

FIXED = ("donut-flat-box", "egg-carton-6", "hotdog-tray")
STOPS = (0.0, 0.2, 0.35, 0.4, 0.45, 0.5, 0.55, 0.6, 0.65, 0.7, 0.75, 0.8, 0.85, 0.9, 0.95, 1.0)


def _doc(slug):
    m = g.STRUCTURES[slug]
    d = m["default"]
    return g.build_dieline(slug, d["L"], d["W"], d["H"], board=m["board"])


def _glue_glyph_corners(a, ts):
    """Preview-scale glyph box of a glue marker (same maths as generator.js)."""
    fs = max(1.2, a["size"] * ts * 0.82)
    w = len(a["text"]) * 0.74 * fs + max(0, len(a["text"]) - 1) * 0.25
    h = 0.72 * fs
    th = math.radians(a.get("rotate") or 0.0)
    x, y = a["x"], a["y"]
    return [(x + dx * math.cos(th) - dy * math.sin(th), y + dx * math.sin(th) + dy * math.cos(th))
            for dx, dy in ((-w / 2, -h), (w / 2, -h), (w / 2, 0.0), (-w / 2, 0.0))]


def _glue_glyph_box(a, ts):
    cs = _glue_glyph_corners(a, ts)
    return (min(c[0] for c in cs), min(c[1] for c in cs), max(c[0] for c in cs), max(c[1] for c in cs))


class GlueLabelPlacementTests(unittest.TestCase):
    def test_every_glue_face_has_a_glue_marker_inside_the_real_polygon(self):
        for slug in A.VISIBLE_SLUGS:
            doc = _doc(slug)
            ts = max(1.5, doc["sheet"]["page_w"] / 300.0)
            faces = doc["layers"]["glue"]
            labels = [a for a in doc["layers"]["annotations"] if a["kind"] == "glue_label"]
            self.assertEqual(len(labels), len(faces), "%s: glue face/label count" % slug)
            for gf in faces:
                poly = [(p[0], p[1]) for p in gf["points"]]
                cx, cy = g.poly_centroid(poly)
                lab = min(labels, key=lambda a: (a["x"] - cx) ** 2 + (a["y"] - cy) ** 2)
                self.assertEqual(lab["text"], "GLUE", slug)
                self.assertGreaterEqual(lab["size"], 1.2, slug)
                for c in _glue_glyph_corners(lab, ts):
                    self.assertTrue(g.point_in_poly(c, poly) or g._min_edge_dist(c, poly) < 0.05,
                                    "%s %s: GLUE box leaves the glue face at %s" % (slug, gf["face"], c))
                # the marker stays on the sheet (never clipped by the SVG viewBox)
                sh = doc["sheet"]
                bb = _glue_glyph_box(lab, ts)
                self.assertGreaterEqual(bb[0], sh["minx"] + 0.5, slug)
                self.assertGreaterEqual(bb[1], sh["miny"] + 0.5, slug)
                self.assertLessEqual(bb[2], sh["maxx"] - 0.5, slug)
                self.assertLessEqual(bb[3], sh["maxy"] - 0.5, slug)

    def test_glue_markers_clear_of_other_labels_and_cutouts(self):
        for slug in A.VISIBLE_SLUGS:
            doc = _doc(slug)
            ts = max(1.5, doc["sheet"]["page_w"] / 300.0)
            boxes = []
            for a in doc["layers"]["annotations"]:
                if a["kind"] == "text":
                    sub = a.get("sub") or ""
                    size = a.get("size", 3.0) * ts
                    w = len(a["text"]) * 0.625 * size
                    if sub:
                        w = max(w, len(sub) * 0.45 * size * 0.62)
                    h = size * 0.92 + (size * 0.95 if sub else 0)
                    boxes.append((a["text"], (a["x"] - w / 2, a["y"] - size * 0.82, a["x"] + w / 2,
                                              a["y"] + size * (0.95 if sub else 0.25))))
                elif a["kind"] == "glue_label":
                    boxes.append(("GLUE", _glue_glyph_box(a, ts)))
                elif a["kind"] == "film_label":
                    size = a.get("size", 2.4) * ts
                    boxes.append((a["text"], (a["x"] - len(a["text"]) * 0.45 * size / 2,
                                              a["y"] - size * 0.8,
                                              a["x"] + len(a["text"]) * 0.45 * size / 2,
                                              a["y"] + size * 0.3)))
            for i in range(len(boxes)):
                for j in range(i + 1, len(boxes)):
                    ta, ba = boxes[i]
                    tb, bb = boxes[j]
                    ox = min(ba[2], bb[2]) - max(ba[0], bb[0])
                    oy = min(ba[3], bb[3]) - max(ba[1], bb[1])
                    self.assertFalse(ox > 0.05 and oy > 0.05,
                                     "%s: %r overlaps %r" % (slug, ta, tb))
            holes_by_face = {}
            for h in doc["layers"]["holes"]:
                holes_by_face.setdefault(h.get("face"), []).append([(p[0], p[1]) for p in h["points"]])
            for a in (x for x in doc["layers"]["annotations"] if x["kind"] == "glue_label"):
                for gf in doc["layers"]["glue"]:
                    poly = [(p[0], p[1]) for p in gf["points"]]
                    if not g.point_in_poly((a["x"], a["y"]), poly):
                        continue
                    for hp in holes_by_face.get(gf["face"], []):
                        self.assertFalse(g._rect_hits_poly(_glue_glyph_box(a, ts), hp),
                                         "%s: GLUE marker covers a cut-out on %s" % (slug, gf["face"]))
                    break

    def test_glue_marker_is_centred_on_the_tab(self):
        # the glyph centre (0.36·cap above the baseline, rotated by `rotate`) sits on the tab
        # centroid — it used to hang above the anchor line and poked out of 8.8 mm tabs
        for slug in A.VISIBLE_SLUGS:
            doc = _doc(slug)
            ts = max(1.5, doc["sheet"]["page_w"] / 300.0)
            for a in (x for x in doc["layers"]["annotations"] if x["kind"] == "glue_label"):
                for gf in doc["layers"]["glue"]:
                    poly = [(p[0], p[1]) for p in gf["points"]]
                    cx, cy = g.poly_centroid(poly)
                    if abs(a["x"] - cx) > 5.0 or abs(a["y"] - cy) > 5.0:
                        continue
                    fs = max(1.2, a["size"] * ts * 0.82)
                    th = math.radians(a.get("rotate") or 0.0)
                    gcx = a["x"] + 0.36 * fs * math.sin(th)
                    gcy = a["y"] - 0.36 * fs * math.cos(th)
                    self.assertAlmostEqual(gcx, cx, delta=0.6, msg="%s x" % slug)
                    self.assertAlmostEqual(gcy, cy, delta=0.6, msg="%s y" % slug)


class GluePreviewRendererTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "static", "js", "generator.js"), encoding="utf-8") as fh:
            cls.gen = fh.read()
        with open(os.path.join(ROOT, "dieline", "exporters.py"), encoding="utf-8") as fh:
            cls.exp = fh.read()

    def test_2d_preview_glue_is_high_contrast_over_the_kraft_panel_fill(self):
        # cream bond-area wash + dark amber hatch + haloed dark-amber GLUE word
        self.assertIn("fill: '#FFF4DC', 'fill-opacity': 0.94", self.gen)
        self.assertIn("stroke: '#C2701A', 'stroke-width': 0.62", self.gen)
        self.assertIn("stroke: '#A85B0B'", self.gen)
        self.assertIn("fill: '#7C2D12'", self.gen)
        self.assertIn("'paint-order': 'stroke'", self.gen)
        # the old near-invisible preview colours are gone (export layers keep their own amber)
        self.assertNotIn("stroke: '#FFE3B8'", self.gen)
        self.assertNotIn("stroke: '#FFD699'", self.gen)
        self.assertNotIn("#FFE3B8", self.exp)

    def test_exports_honour_arbitrary_glue_marker_rotation(self):
        self.assertIn("c.rotate(-float(a[\"rotate\"]))", self.exp)
        self.assertIn("rot=(-float(a[\"rotate\"]) if a.get(\"rotate\") else 0)", self.exp)
        self.assertIn("_ti = _ti.rotate(-_rot, expand=True", self.exp)

    def test_glue_label_marker_size_was_raised(self):
        with open(os.path.join(ROOT, "dieline", "geometry.py"), encoding="utf-8") as fh:
            geo_src = fh.read()
        # the old 0.26·min(w,h) cap (4 mm glyph on a 22 mm tab) is gone; the word is fitted
        # to the real glue polygon (long-edge orientation + corner check)
        self.assertNotIn("min(w, h) * 0.26", geo_src)
        self.assertIn("def _fit_glue(_ang):", geo_src)
        # the batch-2 corner tabs carry a 3.0+ marker (was 2.28 on the macaron tabs)
        doc = _doc("macaron-sleeve-tray")
        sizes = sorted(a["size"] for a in doc["layers"]["annotations"] if a["kind"] == "glue_label")
        self.assertGreaterEqual(sizes[1], 3.0)


class GlueFreeStructuresFixedTests(unittest.TestCase):
    def test_three_structures_are_now_glued_with_four_corner_tabs(self):
        for slug in FIXED:
            self.assertEqual(ga.GLUE_AUDIT[slug]["type"], "glued", slug)
            self.assertEqual(ga.GLUE_AUDIT[slug]["glue_faces"], 4, slug)
            doc = _doc(slug)
            flagged = [f["id"] for f in doc["model"]["faces"] if f.get("is_glue")]
            self.assertEqual(len(flagged), 4, slug)
            self.assertEqual(len(doc["layers"]["glue"]), 4, slug)
            labels = [a for a in doc["layers"]["annotations"] if a["kind"] == "glue_label"]
            self.assertEqual(len(labels), 4, slug)

    def test_donut_and_egg_tabs_bond_inside_the_back_and_front_walls(self):
        for slug in ("donut-flat-box", "egg-carton-6"):
            doc = _doc(slug)
            wf = world_faces(doc, 1.0)
            t = doc["params"]["t"]
            gap = g._layer_gap(t)
            back = wf["back"]
            front = wf["front"]
            yb = min(p[1] for p in back)          # back wall plane (model y, box spans -W..0)
            yf = max(p[1] for p in front)         # front wall plane
            self.assertAlmostEqual(yb, 0.0, delta=1e-6, msg=slug)
            for fid in ("tab_lt", "tab_rt"):
                for p in wf[fid]:
                    self.assertAlmostEqual(p[1], yb - gap, delta=0.05, msg="%s %s back" % (slug, fid))
                    self.assertTrue(-1e-6 <= p[0] <= doc["dims"]["mfg"]["L"], slug)
                    self.assertGreater(p[2], -0.05, slug)
            for fid in ("tab_lb", "tab_rb"):
                for p in wf[fid]:
                    self.assertAlmostEqual(p[1], yf + gap, delta=0.05, msg="%s %s front" % (slug, fid))
                    self.assertTrue(-1e-6 <= p[0] <= doc["dims"]["mfg"]["L"], slug)
                    self.assertGreater(p[2], -0.05, slug)
        # donut: the front corner tabs stop at the lower 0.62·H front wall
        doc = _doc("donut-flat-box")
        wf = world_faces(doc, 1.0)
        hf = 0.62 * (doc["dims"]["inner"]["H"] + doc["params"]["t"])
        self.assertLessEqual(max(p[2] for p in wf["tab_lb"]), hf + 0.1)

    def test_hotdog_tabs_fold_into_the_upright_end_lip_plane(self):
        for dims in ((220, 80, 55), (240, 90, 60), (190, 70, 48), (260, 100, 68)):
            doc = g.build_dieline("hotdog-tray", *dims, board="eflute")
            wf = world_faces(doc, 1.0)
            t = doc["params"]["t"]
            gap = g._layer_gap(t)
            Lm = dims[0] + t
            Wm = dims[1] + t
            hf = 0.30 * (dims[2] + t)
            for fid in ("glue_b_l", "glue_f_l"):
                for p in wf[fid]:
                    self.assertAlmostEqual(p[0], gap, delta=0.05, msg="%s %s" % (dims, fid))
                    self.assertGreaterEqual(p[2], -1e-6, dims)
                    self.assertLessEqual(p[2], hf - 0.5, dims)
                    self.assertLessEqual(p[1], 0.0, dims)      # inside the lip span -Wm..0
                    self.assertGreaterEqual(p[1], -Wm, dims)
            for fid in ("glue_b_r", "glue_f_r"):
                for p in wf[fid]:
                    self.assertAlmostEqual(p[0], Lm - gap, delta=0.05, msg="%s %s" % (dims, fid))
                    self.assertGreaterEqual(p[2], -1e-6, dims)
                    self.assertLessEqual(p[2], hf - 0.5, dims)
                    self.assertLessEqual(p[1], 0.0, dims)
                    self.assertGreaterEqual(p[1], -Wm, dims)

    def test_repaired_structures_stay_penetration_free_through_the_fold(self):
        for slug in FIXED:
            doc = _doc(slug)
            for s in STOPS:
                self.assertEqual(_pierce_pairs(doc, s), [], "%s @ s=%.2f" % (slug, s))

    def test_hotdog_envelope_still_matches_outer_dims(self):
        for dims in ((220, 80, 55), (240, 90, 60), (190, 70, 48), (260, 100, 68)):
            doc = g.build_dieline("hotdog-tray", *dims, board="eflute")
            wf = world_faces(doc, 1.0)
            pts = [p for poly in wf.values() for p in poly]
            spans = sorted(max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3))
            outer = sorted(doc["dims"]["outer"][k] for k in ("L", "W", "H"))
            for got, want in zip(spans, outer):
                self.assertLessEqual(got - want, 0.5, dims)
                self.assertGreaterEqual(got - want, -(doc["board"]["t"] + 2.0), dims)


class GlueNoteOnStructurePageTests(unittest.TestCase):
    def test_structure_page_states_glued_or_no_glue(self):
        c = A.app.test_client()
        for slug in FIXED:
            html = c.get("/dieline/%s" % slug).get_data(as_text=True)
            self.assertIn("glued — 4 glue face(s)", html, slug)
            self.assertIn('id="glueNote"', html, slug)
        for slug in ("mailer-box", "burger-clamshell"):
            html = c.get("/dieline/%s" % slug).get_data(as_text=True)
            self.assertIn("No glue required", html, slug)
        ko = A.app.test_client()
        ko.set_cookie("pd_lang", "ko")
        html = ko.get("/dieline/egg-carton-6").get_data(as_text=True)
        self.assertIn("접착 조립: 접착면 4곳", html)
        html = ko.get("/dieline/mailer-box").get_data(as_text=True)
        self.assertIn("접착 없음", html)


if __name__ == "__main__":
    unittest.main()
