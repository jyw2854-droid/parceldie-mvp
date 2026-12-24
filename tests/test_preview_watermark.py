"""Free 2D preview watermark contract (2026-12-25).

The FREE 2D preview carries a subtle diagonal ``PARCELDIE PREVIEW`` watermark so a plain
screenshot cannot be passed off as a clean dieline:

  * live interactive 2D dieline SVG on ``/dieline/<slug>`` and ``/template/<slug>``
    (tiled SVG ``<pattern>`` overlay, opacity 0.08–0.12, ``pointer-events: none``),
  * the free raster preview ``GET /api/preview/<slug>.png`` (diagonal repeated text — still
    showing the structure name and box L × W × H only, never panel / flat / board numbers).

Everything else stays 100% CLEAN: the 3D folding viewport (and its Save 3D PNG / share link),
the paid SVG / PDF / DXF / AI exporters, the 1:1 print PDF, tiled A4 / US Letter PDFs and the
artwork proof PDF must never contain the watermark.
"""
import io
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-watermark-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "watermark.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import printkit as pk  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

WM = "PARCELDIE PREVIEW"


def _doc(slug="mailer-box", L=200, W=150, H=50, **kw):
    return g.build_dieline(slug, L, W, H, units=kw.get("units", "mm"), mode=kw.get("mode", "inner"),
                           board=kw.get("board", g.STRUCTURES[slug]["board"]), bleed=kw.get("bleed", 3.0))


def _pdf_text(data):
    """All extractable text of a PDF-ish byte string (paid PDF + Illustrator-compatible AI)."""
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data))
    return "\n".join((p.extract_text() or "") for p in r.pages)


def _pdf_content_streams(data):
    """Decompressed page content streams (catches text that extract_text might miss)."""
    from pypdf import PdfReader
    r = PdfReader(io.BytesIO(data))
    out = []
    for p in r.pages:
        try:
            out.append(p.get_contents().get_data())
        except Exception:
            pass
    return b"\n".join(out)


class WatermarkConstantsTests(unittest.TestCase):
    def test_exporter_watermark_constants(self):
        self.assertEqual(ex.PREVIEW_WATERMARK_TEXT, WM)
        opacity = ex.PREVIEW_WATERMARK_ALPHA / 255.0
        self.assertGreaterEqual(opacity, 0.08)
        self.assertLessEqual(opacity, 0.12)


class Free2DPreviewWatermarkTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.html = cls.c.get("/dieline/mailer-box").data.decode("utf-8")
        m = re.search(r'/static/js/generator\.js\?v=[0-9a-f]{8}', cls.html)
        assert m, "generator.js script tag missing from /dieline/mailer-box"
        cls.gen_src = m.group(0)
        cls.js = cls.c.get(cls.gen_src).data.decode("utf-8")
        cls.css_src = re.search(r'/static/css/app\.css\?v=[0-9a-f]{8}', cls.html).group(0)
        cls.css = cls.c.get(cls.css_src).data.decode("utf-8")

    def test_dieline_and_template_pages_use_watermark_script(self):
        template_slug = cp.PRESETS[0]["slug"]
        for path in ("/dieline/mailer-box", "/template/%s" % template_slug):
            with self.subTest(path=path):
                html = self.c.get(path).data.decode("utf-8")
                self.assertEqual(html.count(self.gen_src), 1)

    def test_2d_preview_svg_builds_watermark_layer(self):
        js = self.js
        # the single watermark constant (text + subtle opacity + diagonal angle)
        m = re.search(r"PREVIEW_WATERMARK = \{ text: 'PARCELDIE PREVIEW', opacity: ([0-9.]+), angle: (-?[0-9]+) \}", js)
        self.assertIsNotNone(m, "PREVIEW_WATERMARK constant missing from generator.js")
        opacity = float(m.group(1))
        self.assertGreaterEqual(opacity, 0.08)
        self.assertLessEqual(opacity, 0.12)
        self.assertEqual(int(m.group(2)), -27)
        # tiled <pattern> + full-page overlay group, on top, click-through and aria-hidden
        self.assertIn("'data-layer': 'watermarkPattern'", js)
        self.assertIn("id: 'pdPreviewWatermarkPat'", js)
        self.assertIn("patternTransform: 'rotate(' + PREVIEW_WATERMARK.angle + ')'", js)
        self.assertIn("wmText.textContent = PREVIEW_WATERMARK.text", js)
        self.assertIn("'data-layer': 'watermark'", js)
        self.assertIn("'data-watermark': PREVIEW_WATERMARK.text", js)
        self.assertIn("'aria-hidden': 'true'", js)
        self.assertIn("'pointer-events': 'none'", js)
        self.assertIn("fill: 'url(#pdPreviewWatermarkPat)'", js)
        self.assertIn("'fill-opacity': PREVIEW_WATERMARK.opacity", js)
        self.assertIn("host.setAttribute('data-watermark', PREVIEW_WATERMARK.text)", js)
        # the watermark layer is appended AFTER the drawing (last child of the SVG) so it covers it
        self.assertLess(js.index("root.appendChild(gIns)"), js.index("svg.appendChild(gWatermark)"))
        self.assertLess(js.index("svg.appendChild(gWatermark)"), js.index("host.appendChild(svg)"))
        # separate <defs> so the panel editor's defs reset never wipes the pattern
        self.assertIn("'data-layer': 'watermarkDefs'", js)

    def test_watermark_text_only_exists_in_the_2d_preview_constant(self):
        # one and only one occurrence in generator.js: the 2D preview constant. Nothing in the
        # 3D viewer, Save 3D PNG, mockup sheet or share-link code mentions it.
        self.assertEqual(self.js.count(WM), 1)
        three = self.c.get("/static/js/three-lite.js").data.decode("utf-8")
        self.assertNotIn(WM, three)
        self.assertNotIn("watermark", three.lower())
        # 3D PNG export stays the clean canvas export
        self.assertIn("foldView.exportPNG()", self.js)
        self.assertNotIn("watermark", self.js[self.js.index("function saveMockupPng"):self.js.index("function applyArtwork2D")].lower())

    def test_2d_svg_blocks_image_drag_and_keeps_watermark_click_through(self):
        self.assertIn("-webkit-user-drag: none", self.css)
        self.assertIn('g[data-layer="watermark"]', self.css)
        self.assertIn("draggable: 'false'", self.js)
        self.assertIn("user-select: none", self.css)


class FreePreviewPngWatermarkTests(unittest.TestCase):
    QS = "L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3"

    def setUp(self):
        self.c = APP.test_client()

    def test_preview_endpoint_png_contains_subtle_diagonal_watermark(self):
        from PIL import Image
        r = self.c.get("/api/preview/mailer-box.png?" + self.QS)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/png")
        self.assertTrue(r.data.startswith(b"\x89PNG"))
        self.assertEqual(r.headers.get("X-ParcelDie-Preview"), "watermarked-low-res")
        self.assertNotIn("attachment", r.headers.get("Content-Disposition", ""))
        im = Image.open(io.BytesIO(r.data))
        # PNG metadata records the visible watermark (and nothing dimension-related)
        self.assertEqual(im.info.get("Watermark"), WM)
        self.assertIn(WM, im.info.get("Description", ""))
        for bad in ("t=", "bleed", "FLAT", "1:1"):
            self.assertNotIn(bad, im.info.get("Description", ""))
        # the pixels themselves carry the watermark: ~10% navy over white ≈ (230, 231, 233)
        rgb = im.convert("RGB")
        total = rgb.size[0] * rgb.size[1]
        px = rgb.load()
        wm_px = white_px = 0
        for yy in range(rgb.size[1]):
            for xx in range(rgb.size[0]):
                rr, gg, bb = px[xx, yy]
                if rr == 255 and gg == 255 and bb == 255:
                    white_px += 1
                elif 220 <= rr <= 243 and 221 <= gg <= 244 and 224 <= bb <= 247 and bb > rr:
                    wm_px += 1
        self.assertGreater(wm_px, total * 0.005, "watermark pixels missing from the free preview PNG")
        self.assertLess(wm_px, total * 0.15, "watermark must stay subtle, not a solid tint")
        self.assertGreater(white_px, total * 0.5, "drawing page should stay mostly clean white")

    def test_preview_endpoint_png_keeps_box_dims_only(self):
        doc = _doc()
        self.assertEqual(ex.free_png_title(doc), "Mailer Box · FEFCO 0427 — Inside L × W × H · 200 × 150 × 50 mm")
        ann = ex.preview_annotations(doc)
        self.assertEqual(len([a for a in ann if a["kind"] == "title"]), 1)
        self.assertFalse(any(a["kind"] == "dim" for a in ann))
        self.assertFalse(any(a.get("sub") for a in ann))
        texts = " ".join(a["text"] for a in ann)
        for good in ("LID", "BASE", "FRONT WALL"):
            self.assertIn(good, texts)
        for bad in ("201.5", "151.5", "148.5", "195.5", "45.0", "409.0", "449.5", "50.8", "51.5", "t=", "bleed"):
            self.assertNotIn(bad, texts)
            self.assertNotIn(bad, ex.free_png_title(doc))

    def test_every_structure_free_png_renders_with_watermark(self):
        from PIL import Image
        for slug in ("mailer-box", "long-carry-mailer", "hexagon-box"):
            with self.subTest(slug=slug):
                d0 = g.STRUCTURES[slug]["default"]
                png = ex.to_preview_png(g.build_dieline(slug, d0["L"], d0["W"], d0["H"], units="mm",
                                                          mode="inner", board=g.STRUCTURES[slug]["board"], bleed=3.0))
                im = Image.open(io.BytesIO(png))
                self.assertEqual(im.info.get("Watermark"), WM)
                self.assertTrue(png.startswith(b"\x89PNG"))


class PaidExportsStayCleanTests(unittest.TestCase):
    def _slugs(self):
        return ("mailer-box", "long-carry-mailer", "rsc-shipping-box")

    def test_paid_svg_pdf_dxf_ai_are_watermark_free(self):
        for slug in self._slugs():
            with self.subTest(slug=slug):
                d0 = g.STRUCTURES[slug]["default"]
                doc = g.build_dieline(slug, d0["L"], d0["W"], d0["H"], units="mm", mode="inner",
                                      board=g.STRUCTURES[slug]["board"], bleed=3.0)
                svg = ex.to_svg(doc).decode("utf-8")
                self.assertNotIn(WM, svg.upper())
                self.assertNotIn("watermark", svg.lower())
                self.assertNotIn("pdPreviewWatermarkPat", svg)
                dxf = ex.to_dxf(doc).decode("ascii", "replace")
                self.assertNotIn(WM, dxf.upper())
                self.assertNotIn("WATERMARK", dxf.upper())
                for name, fn in (("pdf", ex.to_pdf), ("ai", ex.to_ai)):
                    data = fn(doc)
                    self.assertNotIn(WM.encode(), data.upper())
                    txt = _pdf_text(data)
                    self.assertNotIn(WM, txt.upper(), "%s %s text carries watermark" % (slug, name))
                    self.assertNotIn("WATERMARK", txt.upper())
                    self.assertNotIn(WM.encode(), _pdf_content_streams(data).upper())

    def test_print_pdfs_and_artwork_proof_are_watermark_free(self):
        doc = _doc()
        design = pk.parse_design({}, doc)
        variants = (
            ("single-dieline", dict(design=None, mode="dieline", sheet="single")),
            ("a4-dieline", dict(design=None, mode="dieline", sheet="a4")),
            ("letter-dieline", dict(design=None, mode="dieline", sheet="letter")),
            ("single-artwork", dict(design=design, mode="artwork", sheet="single")),
        )
        for name, kw in variants:
            with self.subTest(variant=name):
                pdf = pk.to_print_pdf(doc, **kw)
                self.assertTrue(pdf.startswith(b"%PDF-"))
                txt = _pdf_text(pdf)
                self.assertNotIn(WM, txt.upper())
                self.assertNotIn("WATERMARK", txt.upper())
                self.assertNotIn(WM.encode(), _pdf_content_streams(pdf).upper())


if __name__ == "__main__":
    unittest.main()
