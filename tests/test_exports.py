import io
import math
import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET
from collections import Counter

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"
PT_PER_MM = 72.0 / 25.4


class ExportMatrixTests(unittest.TestCase):
    def _doc(self, slug, **kw):
        d0 = g.STRUCTURES[slug]["default"]
        return g.build_dieline(slug, kw.get("L", d0["L"]), kw.get("W", d0["W"]), kw.get("H", d0["H"]),
                               units=kw.get("units", "mm"), mode=kw.get("mode", "inner"),
                               board=kw.get("board", g.STRUCTURES[slug]["board"]), bleed=kw.get("bleed", 3.0))

    def test_svg_all_structures(self):
        for slug in g.STRUCTURE_ORDER:
            with self.subTest(slug=slug):
                doc = self._doc(slug)
                svg = ex.to_svg(doc)
                text = svg.decode("utf-8")
                self.assertNotIn("nan", text.lower().replace("nan", "nan").replace("annotations", ""))
                self.assertNotIn("inf", text.lower().replace("info", ""))
                root = ET.fromstring(svg)
                self.assertTrue(root.tag.endswith("svg"))
                self.assertEqual(root.get("width"), ("%.2f" % doc["sheet"]["page_w"]).rstrip("0").rstrip(".") + "mm")
                self.assertEqual(root.get("height"), ("%.2f" % doc["sheet"]["page_h"]).rstrip("0").rstrip(".") + "mm")
                vb = [float(v) for v in root.get("viewBox").split()]
                self.assertAlmostEqual(vb[2], doc["sheet"]["page_w"], places=2)
                self.assertAlmostEqual(vb[3], doc["sheet"]["page_h"], places=2)
                groups = {c.get("id"): c for c in root.findall(NS + "g")}
                for gid in ("cut", "fold", "bleed", "annotations"):
                    self.assertIn(gid, groups)
                self.assertEqual(len(groups["cut"].findall(NS + "path")), len(doc["layers"]["cut"]) + len(doc["layers"]["holes"]))
                self.assertEqual(len(groups["fold"].findall(NS + "path")), len(doc["layers"]["fold"]))
                self.assertEqual(len(groups["bleed"].findall(NS + "path")), len(doc["layers"]["bleed"]))
                self.assertEqual(groups["cut"].get("stroke"), "#E11D48")
                self.assertEqual(groups["fold"].get("stroke"), "#2563EB")
                self.assertEqual(groups["bleed"].get("stroke"), "#10B981")
                self.assertIn("stroke-dasharray", groups["fold"].attrib)
                self.assertIn("stroke-dasharray", groups["bleed"].attrib)
                self.assertNotIn("stroke-dasharray", groups["cut"].attrib)

    def test_pdf_all_structures(self):
        for slug in g.STRUCTURE_ORDER:
            with self.subTest(slug=slug):
                doc = self._doc(slug)
                pdf = ex.to_pdf(doc)
                self.assertTrue(pdf.startswith(b"%PDF-"))
                self.assertIn(b"%%EOF", pdf)
                boxes = re.findall(rb"/MediaBox \[([^\]]+)\]", pdf)
                self.assertEqual(len(boxes), 2, "geometry page + spec sheet page")
                vals = [float(v) for v in boxes[0].split()]
                self.assertAlmostEqual((vals[2] - vals[0]) / PT_PER_MM, doc["sheet"]["page_w"], delta=0.05)
                self.assertAlmostEqual((vals[3] - vals[1]) / PT_PER_MM, doc["sheet"]["page_h"], delta=0.05)
                # second page is A4
                v2 = [float(v) for v in boxes[1].split()]
                self.assertAlmostEqual(v2[2] / PT_PER_MM, 210.0, delta=0.5)
                self.assertAlmostEqual(v2[3] / PT_PER_MM, 297.0, delta=0.5)
                # genuine vector output: no raster images embedded
                self.assertNotIn(b"/Subtype /Image", pdf)
                self.assertNotIn(b"/Subtype/Image", pdf)
                self.assertIn(b"ParcelDie", pdf)
                # the cut colour is present in page content (stroke colour 0.88 0.11 0.28)
                self.assertIn(b"RG", pdf)

    def test_dxf_all_structures(self):
        for slug in g.STRUCTURE_ORDER:
            with self.subTest(slug=slug):
                doc = self._doc(slug)
                dxf = ex.to_dxf(doc).decode("ascii")
                self.assertTrue(dxf.startswith("0\nSECTION") or dxf.startswith("999\n"))
                for sec in ("HEADER", "TABLES", "ENTITIES"):
                    self.assertIn("2\n%s\n" % sec, dxf)
                self.assertTrue(dxf.rstrip().endswith("0\nEOF"))
                for layer in ("CUT", "CREASE", "BLEED", "SAFE", "DIMENSIONS", "NOTES", "GRAIN"):
                    self.assertIn("\n2\n%s\n" % layer, dxf)
                self.assertIn("$INSUNITS", dxf)
                m = re.search(r"\$INSUNITS\n70\n(\d+)", dxf)
                self.assertEqual(m.group(1), "4")  # millimetres
                # LINE entities on each layer (Phase 4 §6.1 unified layer table)
                layers = re.findall(r"0\nLINE\n8\n(\w+)\n", dxf)
                cnt = Counter(layers)
                self.assertGreater(cnt["CUT"], 0)
                self.assertGreater(cnt["CREASE"], 0)
                self.assertGreater(cnt["BLEED"], 0)
                # every CUT vertex has even degree (closed loops)
                lines = re.findall(
                    r"0\nLINE\n8\nCUT\n10\n([-\d.]+)\n20\n([-\d.]+)\n30\n0\n11\n([-\d.]+)\n21\n([-\d.]+)\n31\n0\n", dxf)
                self.assertGreater(len(lines), 0)
                deg = Counter()
                for x1, y1, x2, y2 in lines:
                    a = (round(float(x1), 2), round(float(y1), 2))
                    b = (round(float(x2), 2), round(float(y2), 2))
                    deg[a] += 1
                    deg[b] += 1
                odd = [k for k, v in deg.items() if v % 2 != 0]
                n_open = sum(1 for lp in doc["layers"]["cut"] if not lp.get("closed", True))
                if n_open == 0:
                    self.assertEqual(odd, [], "open CUT endpoints: %s" % odd[:5])
                else:
                    # intentional open CUT polylines (slits / internal cut boundaries such as the
                    # long-carry-mailer lock-tab outline) each contribute their two end points
                    self.assertLessEqual(len(odd), 2 * n_open, "open CUT endpoints: %s" % odd[:8])
                self.assertIn("0\nTEXT\n8\nDIMENSIONS\n", dxf)
                self.assertIn("0\nTEXT\n8\nNOTES\n", dxf)
                self.assertNotIn("nan", dxf.lower())

    def test_preview_png(self):
        from PIL import Image
        doc = self._doc("mailer-box")
        png = ex.to_preview_png(doc)
        self.assertTrue(png.startswith(b"\x89PNG\r\n\x1a\n"))
        im = Image.open(io.BytesIO(png))
        self.assertLessEqual(max(im.size), 1500)  # drawing capped at 1400 px + watermark banner
        self.assertGreater(min(im.size), 300)
        colors = im.convert("RGB").resize((120, 120)).getcolors(maxcolors=100000)
        self.assertGreater(len(colors), 30, "preview should not be blank")

    def test_preview_png_free_shows_only_box_dims(self):
        from PIL import Image
        doc = self._doc("mailer-box", L=200, W=150, H=50, mode="inner")
        # the title line carries structure name + box L×W×H only
        self.assertEqual(ex.free_png_title(doc),
                         "Mailer Box · FEFCO 0427 — Inside L × W × H · 200 × 150 × 50 mm")
        ann = ex.preview_annotations(doc)
        titles = [a for a in ann if a["kind"] == "title"]
        self.assertEqual(len(titles), 1)
        title = titles[0]["text"]
        for bad in ("t=", "bleed", "1:1", "FLAT", "E-Flute", "board", "cut", "crease", "area", "panel"):
            self.assertNotIn(bad.lower(), title.lower())
        # no FLAT dimension lines / arrows and no per-panel size subtitles
        self.assertFalse(any(a["kind"] == "dim" for a in ann))
        self.assertFalse(any(a.get("sub") for a in ann))
        texts = " ".join(a["text"] for a in ann)
        # panel names stay (no numbers); no flat/panel/board values leak
        for good in ("LID", "BASE", "FRONT WALL"):
            self.assertIn(good, texts)
        for bad in ("201.5", "151.5", "148.5", "195.5", "45.0", "409.0", "449.5", "50.8", "51.5"):
            self.assertNotIn(bad, texts)
        png = ex.to_preview_png(doc)
        im = Image.open(io.BytesIO(png))
        self.assertGreater(min(im.size), 300)
        self.assertNotIn(b"FLAT", png)
        self.assertNotIn(b"bleed", png)

    def test_preview_png_outer_mode_uses_outside_dims_only(self):
        doc = self._doc("mailer-box", L=200, W=150, H=50, mode="outer")
        title = ex.free_png_title(doc)
        self.assertIn("Outside L × W × H · 200 × 150 × 50 mm", title)
        for bad in ("197", "147", "203", "153", "Outside L × W × H · 197", "Inside", "INSIDE", "t=", "bleed"):
            self.assertNotIn(bad, title)

    def test_preview_png_hexagon_shows_box_dims_only(self):
        doc = self._doc("hexagon-box", L=150, W=90, H=70, mode="inner")
        title = ex.free_png_title(doc)
        self.assertIn("Hexagon Gift Box", title)
        self.assertIn("Inside L × W × H · 150 × 129.9 × 70 mm", title)
        self.assertNotIn("t=", title)
        self.assertNotIn("bleed", title)
        self.assertFalse(any(a["kind"] == "dim" for a in ex.preview_annotations(doc)))

    def test_ai_export_all_structures(self):
        for slug in g.STRUCTURE_ORDER:
            with self.subTest(slug=slug):
                doc = self._doc(slug)
                ai = ex.to_ai(doc)
                self.assertTrue(ai.startswith(b"%PDF-1."))
                self.assertIn(b"%%EOF", ai)
                boxes = re.findall(rb"/MediaBox \[([^\]]+)\]", ai)
                self.assertEqual(len(boxes), 1, "AI = single 1:1 sheet page")
                vals = [float(v) for v in boxes[0].split()]
                self.assertAlmostEqual((vals[2] - vals[0]) / PT_PER_MM, doc["sheet"]["page_w"], delta=0.05)
                self.assertAlmostEqual((vals[3] - vals[1]) / PT_PER_MM, doc["sheet"]["page_h"], delta=0.05)
                # vector only: no raster images embedded
                self.assertNotIn(b"/Subtype /Image", ai)
                self.assertNotIn(b"/Subtype/Image", ai)
                self.assertIn(b"Illustrator-compatible PDF", ai)
                self.assertIn(b"ReportLab Generated PDF document", ai)
                self.assertIsNone(re.search(rb"(?<![a-z])nan(?![a-z])", ai.lower()), "no NaN numbers in the PDF")
                # CUT (red solid) + FOLD (blue dashed) + BLEED (green dotted) strokes are present
                self.assertIn(b".882353 .113725 .282353 RG", ai)   # #E11D48 cut
                self.assertIn(b".145098 .388235 .921569 RG", ai)   # #2563EB fold
                self.assertIn(b".062745 .72549 .505882 RG", ai)    # #10B981 bleed
                self.assertIn(b" d\n", ai)                         # dash pattern operator

    def test_bleed_can_be_disabled_and_changed(self):
        d0 = self._doc("tuck-end-carton", bleed=0)
        self.assertEqual(len(d0["layers"]["bleed"]), 0)
        d5 = self._doc("tuck-end-carton", bleed=5)
        bpts = [p for lp in d5["layers"]["bleed"] for p in lp["points"]]
        cpts = [p for lp in d5["layers"]["cut"] for p in lp["points"]]
        self.assertLessEqual(min(p[0] for p in bpts), min(p[0] for p in cpts) - 4.9)
        self.assertGreaterEqual(max(p[0] for p in bpts), max(p[0] for p in cpts) + 4.9)
        svg = ex.to_svg(d5).decode()
        self.assertIn('id="bleed"', svg)

    def test_inch_input_generates_mm_true_scale(self):
        doc = g.build_dieline("tuck-end-carton", 2.362, 1.575, 4.724, units="in", mode="inner", board="fc350")
        svg = ex.to_svg(doc)
        root = ET.fromstring(svg)
        self.assertTrue(root.get("width").endswith("mm"))
        vb = [float(v) for v in root.get("viewBox").split()]
        self.assertAlmostEqual(vb[2], doc["sheet"]["page_w"], places=2)


if __name__ == "__main__":
    unittest.main()
