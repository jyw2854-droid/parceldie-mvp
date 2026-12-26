"""2026-12-26 video-feedback polish: home trust badges, industry 3D cards, Panel Editor
vector Barcode/QR (EAN-13 + QR Code), DIMENSIONS sidebar overflow fix and the 3D panel
texture UV fix.

Covers:
  1. First-screen 4-cell trust badges on / (EN) and /ko (KO) — exact labels + 4×1 → 2×2 CSS.
  2. Four industry 3D cards (E-commerce Mailer / Café & Bakery / Cosmetics & Skincare /
     Gift & Candle) on / and /ko — click → generator with that exact preset (real engine
     render, verified sellable structure), all 4 in the EXAMPLES table with panel graphics.
  3. dieline/barcode.py — EAN-13 check digit + 95-module encoding; QR Code byte mode EC-M
     versions 1–10; both decoded with zxingcpp when available (real scannability).
  4. Vector barcode/QR in exports — printkit artwork PDF (design.panels…barcode), SVG/PDF/AI
     export `?bc=` query layer; unchanged output when no barcode is set.
  5. Generator UI plumbing — barcode.js self-hosted (no CDN), Panel Editor controls,
     2D preview vector group, export query builder.
  6. DIMENSIONS overflow fix in app.css (minmax(0, 1fr) + min-width: 0).
  7. fold-pbr.js design-UV origin fix (u - basis.u0) and ?example= refetch.
"""
import base64
import io
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-video-polish-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import barcode as bc  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import printkit as pk  # noqa: E402
from dieline import production_spec as spec  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

try:
    from PIL import Image, ImageDraw  # noqa: E402
    import zxingcpp  # noqa: E402
except Exception:  # pragma: no cover
    Image = ImageDraw = zxingcpp = None

try:
    import pymupdf  # noqa: E402
except Exception:  # pragma: no cover
    try:
        import fitz as pymupdf  # noqa: E402
    except Exception:
        pymupdf = None


def _render_layout(layout, ppm=10):
    """Rasterise a barcode layout dict (mm) to a PIL image for real scanner decoding."""
    W = int(layout["width"] * ppm) + 40
    H = int(layout["height"] * ppm) + 40
    im = Image.new("RGB", (W, H), "white")
    d = ImageDraw.Draw(im)
    for (x, y, w, h) in layout["rects"]:
        d.rectangle([20 + x * ppm, 20 + y * ppm - 0.01,
                     20 + (x + w) * ppm - 0.01, 20 + (y + h) * ppm - 0.01], fill="black")
    return im


def _decode(img):
    res = zxingcpp.read_barcodes(img)
    return [(r.format, r.text) for r in res]


# =========================================================================== 1. trust badges


class TrustBadgeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = APP.test_client()
        cls.en = c.get("/").data.decode()
        cls.ko = c.get("/ko").data.decode()
        cls.css = c.get("/static/css/app.css").data.decode()

    def test_en_four_badges_hero(self):
        for label in ("Bleed &amp; safe zones", "FEFCO &amp; ECMA codes",
                      "DXF cutting tables", "1:1 Print PDF"):
            self.assertIn(label, self.en, label)
        # placed right after the hero and before the maker strip
        i_hero = self.en.index('class="hero hero-wedge"')
        i_badges = self.en.index('class="trust-badges"')
        i_maker = self.en.index('class="maker-strip-section"')
        self.assertLess(i_hero, i_badges)
        self.assertLess(i_badges, i_maker)
        self.assertEqual(self.en.count('class="trust-badge"'), 4)

    def test_ko_four_badges(self):
        for label in ("블리드 · 안전선", "FEFCO · ECMA 규격", "DXF 컷팅기 호환", "1:1 인쇄용 PDF"):
            self.assertIn(label, self.ko, label)
        self.assertEqual(self.ko.count('class="trust-badge"'), 4)
        self.assertLess(self.ko.index('class="trust-badges"'), self.ko.index('class="trust-strip"'))

    def test_badge_css_grid_4x1_and_2x2(self):
        self.assertIn(".trust-badge-grid { display: grid; grid-template-columns: repeat(4, minmax(0, 1fr)); gap: 12px; }", self.css)
        self.assertIn(".trust-badge-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; }", self.css)

    def test_no_english_badge_leak_on_ko(self):
        self.assertNotIn("Bleed &amp; safe zones", self.ko)
        self.assertNotIn("DXF cutting tables", self.ko)


# =========================================================================== 2. industry cards


class IndustryCardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = APP.test_client()
        cls.c = c
        cls.en = c.get("/").data.decode()
        cls.ko = c.get("/ko").data.decode()
        cls.js = c.get("/static/js/generator.js").data.decode()

    def test_four_industry_labels_en_and_ko(self):
        for label in ("E-commerce Mailer", "Café &amp; Bakery", "Cosmetics &amp; Skincare", "Gift &amp; Candle"):
            self.assertIn(label, self.en, label)
        for label in ("이커머스 메일러", "카페 · 베이커리", "화장품 · 스킨케어", "선물 · 캔들"):
            self.assertIn(label, self.ko, label)
        self.assertEqual(self.en.count("mockup-industry"), 4)
        self.assertEqual(self.ko.count("mockup-industry"), 4)

    def test_cards_link_to_verified_sellable_structures(self):
        self.assertEqual(len(A.MOCKUP_CARDS), 4)
        for card in A.MOCKUP_CARDS:
            self.assertIn(card["slug"], A.CATALOG_VISIBLE, card["slug"])
            self.assertTrue(spec.is_verified(g.STRUCTURES[card["slug"]]["code"]), card["slug"])
            href = "/dieline/%s?example=%s" % (card["slug"], card["example"])
            self.assertIn('href="%s"' % href, self.en)
            self.assertIn('href="%s&amp;lang=ko"' % href, self.ko)
            # the generator page for the card opens 200 with the same example in JS
            r = self.c.get(href)
            self.assertEqual(r.status_code, 200)
            self.assertIn(card["example"] + ":", self.js)

    def test_examples_have_panel_graphics(self):
        start = self.js.index("var EXAMPLES = {")
        end = self.js.index("function applyExampleInPlace", start)
        examples_js = self.js[start:end]
        for ex_id in ("coffee_kraft", "bakery_window", "pastel_skincare", "black_gold_candle"):
            i = examples_js.index(ex_id + ": {")
            block = examples_js[i:i + 1600]
            self.assertIn("text1:", block, ex_id)
            self.assertIn("structure:", block, ex_id)
        # bakery window example carries its own window geometry options
        bak = examples_js[examples_js.index("bakery_window: {"):]
        self.assertIn("window_style: 'rect'", bak[:900])
        self.assertIn("window_w:", bak[:900])

    def test_mockup_images_are_real_renders(self):
        for card in A.MOCKUP_CARDS:
            p = os.path.join(ROOT, "static", "mockups", card["file"])
            self.assertTrue(os.path.exists(p), card["file"])
            self.assertGreater(os.path.getsize(p), 3000, card["file"])
        # no AI stock image sources
        self.assertNotIn("unsplash", self.en.lower())
        self.assertNotIn("dall-e", self.en.lower())

    def test_example_load_refetches_doc(self):
        m = re.search(r"if \(fromLoad && doc\) \{(.*?)\} else \{", self.js, re.S)
        self.assertIsNotNone(m)
        self.assertIn("fetchDoc(", m.group(1))


# =========================================================================== 3. barcode core


class Ean13Tests(unittest.TestCase):
    def test_check_digit_and_normalisation(self):
        self.assertEqual(bc.ean13_check_digit("400638133393"), 1)
        self.assertEqual(bc.normalize_ean13("400638133393"), "4006381333931")
        self.assertEqual(bc.normalize_ean13("400 6381 33393"), "4006381333931")
        self.assertEqual(bc.normalize_ean13("4006381333931"), "4006381333931")
        with self.assertRaises(bc.BarcodeError):
            bc.normalize_ean13("4006381333932")     # wrong check digit
        with self.assertRaises(bc.BarcodeError):
            bc.normalize_ean13("12345")
        with self.assertRaises(bc.BarcodeError):
            bc.ean13_check_digit("123")

    def test_95_module_encoding(self):
        bits = bc.ean13_modules("4006381333931")
        self.assertEqual(len(bits), 95)
        self.assertEqual(bits[:3], [1, 0, 1])
        self.assertEqual(bits[45:50], [0, 1, 0, 1, 0])
        self.assertEqual(bits[92:95], [1, 0, 1])
        # every digit contributes 7 modules → total ones differ per digit but never 0
        self.assertGreater(sum(bits), 30)
        # parity pattern: first digit 4 → LGLLGG for the left 6 digits
        # (checked implicitly by the decoder round-trip below)

    def test_layout_geometry(self):
        lay = bc.ean13_layout("400638133393", 37.29)
        self.assertEqual(lay["kind"], "ean13")
        self.assertEqual(lay["data"], "4006381333931")
        self.assertAlmostEqual(lay["width"], 37.29, places=3)
        self.assertAlmostEqual(lay["module"], 37.29 / 113.0, places=6)
        self.assertAlmostEqual(lay["height"], 37.29 * bc.EAN13_HEIGHT_RATIO, places=3)
        self.assertEqual(len(lay["digits"]), 13)
        # quiet zones: nothing drawn in the left 11 modules / right 7 modules
        x_off = 11 * lay["module"]
        for (x, _y, w, _h) in lay["rects"]:
            self.assertGreaterEqual(x, x_off - 1e-9)
            self.assertLessEqual(x + w, x_off + 95 * lay["module"] + 1e-9)
        # guard bars are taller than data bars
        heights = sorted(set(round(r[3], 4) for r in lay["rects"]))
        self.assertEqual(len(heights), 2)

    @unittest.skipUnless(zxingcpp is not None, "zxingcpp not installed")
    def test_scans_with_real_decoder(self):
        for data in ("400638133393", "880123456789", "123456789012"):
            lay = bc.ean13_layout(data, 37.29)
            res = _decode(_render_layout(lay, 10))
            self.assertTrue(any(fmt.name == "EAN13" and txt == bc.normalize_ean13(data) for fmt, txt in res), res)

    def test_make_spec_validation(self):
        s = bc.make_spec("front", "ean13", "400638133393", 30)
        self.assertEqual(s["data"], "4006381333931")
        self.assertEqual(s["face"], "front")
        self.assertIsNone(bc.make_spec("front", "ean13", "4006381333932", 30))
        self.assertIsNone(bc.make_spec("front", "none", "", 30))
        self.assertIsNone(bc.make_spec("front", "qr", "", 30))


class QrCodeTests(unittest.TestCase):
    def test_versions_and_sizes(self):
        cases = [("1", 1, 21), ("A" * 14, 1, 21), ("A" * 20, 2, 25), ("A" * 50, 4, 33),
                 ("A" * 100, 6, 41), ("A" * 150, 8, 49), ("A" * 213, 10, 57)]
        for text, ver, size in cases:
            q = bc.qr_matrix(text)
            self.assertEqual(q["version"], ver, len(text))
            self.assertEqual(q["size"], size)
            self.assertEqual(len(q["modules"]), size)
            self.assertTrue(all(len(row) == size for row in q["modules"]))
            self.assertIn(q["mask"], range(8))

    def test_errors(self):
        with self.assertRaises(bc.BarcodeError):
            bc.qr_matrix("")
        with self.assertRaises(bc.BarcodeError):
            bc.qr_matrix("x" * 214)
        with self.assertRaises(bc.BarcodeError):
            bc.qr_matrix("x", ecl="H")

    def test_finder_patterns(self):
        q = bc.qr_matrix("https://parceldie.com")
        m, n = q["modules"], q["size"]
        for (r0, c0) in ((0, 0), (0, n - 7), (n - 7, 0)):
            for dr in range(7):
                for dc in range(7):
                    ring = dr in (0, 6) or dc in (0, 6)
                    core = 2 <= dr <= 4 and 2 <= dc <= 4
                    self.assertEqual(m[r0 + dr][c0 + dc], ring or core, (r0, c0, dr, dc))
        # dark module at (4v+9, 8)
        self.assertTrue(m[4 * q["version"] + 9][8])

    def test_layout_quiet_zone(self):
        lay = bc.qr_layout("https://parceldie.com", 25)
        self.assertEqual(lay["kind"], "qr")
        self.assertEqual(lay["width"], 25)
        self.assertEqual(lay["height"], 25)
        qz = 4 * lay["module"] - 1e-9
        for (x, y, w, h) in lay["rects"]:
            self.assertGreaterEqual(x, qz)
            self.assertGreaterEqual(y, qz)
            self.assertLessEqual(x + w, 25 - qz)
            self.assertLessEqual(y + h, 25 - qz)

    @unittest.skipUnless(zxingcpp is not None, "zxingcpp not installed")
    def test_scans_with_real_decoder_across_versions(self):
        for text in ("https://parceldie.com/dieline/mailer-box?L=220&W=160&H=70",
                     "PARCELDIE-2026-12-26-ORDER-000123",
                     "안녕하세요 ParcelDie QR 테스트 1234567890",
                     "A" * 120, "x" * 213):
            lay = bc.qr_layout(text, 30)
            res = _decode(_render_layout(lay, 12))
            self.assertTrue(any(fmt.name == "QRCode" and txt == text for fmt, txt in res),
                            (len(text), res))

    def test_specs_normalise_against_doc_faces(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute")
        bboxes = bc.face_bboxes(doc)
        self.assertIn("lid", bboxes)
        self.assertIn("front", bboxes)
        specs = bc.normalize_specs([
            {"f": "lid", "t": "qr", "d": "https://parceldie.com", "s": 30},
            {"f": "front", "t": "ean13", "d": "400638133393", "s": 40},
            {"f": "nope", "t": "qr", "d": "x", "s": 20},
            {"f": "lid", "t": "ean13", "d": "bad", "s": 20},
            "garbage",
        ], bboxes)
        self.assertEqual([s["face"] for s in specs], ["lid", "front"])
        self.assertEqual(specs[1]["data"], "4006381333931")

    def test_place_in_face_bottom_centre(self):
        doc = g.build_dieline("tuck-end-carton", 70, 50, 150, board="fc350")
        bboxes = bc.face_bboxes(doc)
        x0, y0, x1, y1 = bboxes["front"]
        spec = bc.make_spec("front", "qr", "https://parceldie.com", 30)
        pl = bc.place_in_face(bboxes["front"], spec)
        self.assertIsNotNone(pl)
        cx = pl["x"] + pl["w"] / 2
        self.assertAlmostEqual(cx, (x0 + x1) / 2, places=3)
        self.assertLessEqual(pl["x"] + pl["w"], x1)
        self.assertLessEqual(pl["y"] + pl["h"], y1)
        self.assertGreaterEqual(pl["y"], y0)


# =========================================================================== 4. vector exports


class VectorExportTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute")
        cls.specs = [
            {"f": "lid", "t": "qr", "d": "https://parceldie.com/dieline/mailer-box", "s": 30},
            {"f": "front", "t": "ean13", "d": "400638133393", "s": 40},
        ]

    def test_svg_barcode_layer_and_default_unchanged(self):
        plain = ex.to_svg(self.doc)
        self.assertNotIn(b'data-layer="BARCODE"', plain)
        self.assertNotIn(b'id="barcode"', plain)
        svg = ex.to_svg(self.doc, barcodes=self.specs).decode("utf-8")
        self.assertIn('data-layer="BARCODE"', svg)
        self.assertIn('data-barcode="lid"', svg)
        self.assertIn('data-barcode="front"', svg)
        self.assertIn('data-barcode-type="qr"', svg)
        self.assertIn('data-barcode-type="ean13"', svg)
        self.assertEqual(svg.count("<text "), svg.count("<text ") )   # sanity
        # every barcode rect sits inside the page viewBox
        vb = re.search(r'viewBox="0 0 ([\d.]+) ([\d.]+)"', svg)
        pw, ph = float(vb.group(1)), float(vb.group(2))
        grp = re.search(r'<g id="barcode".*?</g>\s*(?=<g id="safe"|<g id="grain"|<g id="dimensions")', svg, re.S)
        self.assertIsNotNone(grp)
        for m in re.finditer(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"', grp.group(0)):
            x, y, w, h = map(float, m.groups())
            self.assertGreaterEqual(x, 0)
            self.assertGreaterEqual(y, 0)
            self.assertLessEqual(x + w, pw + 0.01)
            self.assertLessEqual(y + h, ph + 0.01)

    def test_svg_empty_or_bad_barcodes_is_identical(self):
        plain = ex.to_svg(self.doc)
        self.assertEqual(plain, ex.to_svg(self.doc, barcodes=[]))
        self.assertEqual(plain, ex.to_svg(self.doc, barcodes=[{"f": "nope", "t": "qr", "d": "x", "s": 20}]))
        self.assertEqual(plain, ex.to_svg(self.doc, barcodes=[{"f": "lid", "t": "ean13", "d": "123", "s": 20}]))

    def test_pdf_and_ai_barcode_layer(self):
        plain_pdf = ex.to_pdf(self.doc)
        bc_pdf = ex.to_pdf(self.doc, barcodes=self.specs)
        self.assertNotEqual(plain_pdf, bc_pdf)
        self.assertGreater(len(bc_pdf), len(plain_pdf))
        bc_ai = ex.to_ai(self.doc, barcodes=self.specs)
        self.assertNotEqual(ex.to_ai(self.doc), bc_ai)

    @unittest.skipUnless(zxingcpp is not None, "zxingcpp not installed")
    def test_svg_rects_scan(self):
        svg = ex.to_svg(self.doc, barcodes=self.specs).decode("utf-8")
        for face, want in (("lid", "https://parceldie.com/dieline/mailer-box"), ("front", "4006381333931")):
            m = re.search(r'<g data-barcode="%s"[^>]*>(.*?)</g>' % face, svg, re.S)
            self.assertIsNotNone(m, face)
            rects = re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"([^/]*)/>', m.group(1))
            xs = [float(r[0]) for r in rects]
            ys = [float(r[1]) for r in rects]
            x1 = [float(r[0]) + float(r[2]) for r in rects]
            y1 = [float(r[1]) + float(r[3]) for r in rects]
            ppm = 12
            im = Image.new("RGB", (int((max(x1) - min(xs)) * ppm) + 40, int((max(y1) - min(ys)) * ppm) + 40), "white")
            dd = ImageDraw.Draw(im)
            for (x, y, w, h, rest) in rects:
                fill = (255, 255, 255) if 'fill="#ffffff"' in rest else (0, 0, 0)
                dd.rectangle([20 + (float(x) - min(xs)) * ppm, 20 + (float(y) - min(ys)) * ppm,
                              20 + (float(x) + float(w) - min(xs)) * ppm - 0.01,
                              20 + (float(y) + float(h) - min(ys)) * ppm - 0.01], fill=fill)
            res = _decode(im)
            self.assertTrue(any(txt == want for _fmt, txt in res), (face, res))

    @unittest.skipUnless(zxingcpp is not None and pymupdf is not None, "zxingcpp/pymupdf missing")
    def test_pdf_barcodes_scan(self):
        pdf = ex.to_pdf(self.doc, barcodes=self.specs)
        doc = pymupdf.open(stream=pdf, filetype="pdf")
        pix = doc[0].get_pixmap(dpi=200)
        im = Image.open(io.BytesIO(pix.tobytes("png")))
        res = _decode(im)
        texts = [t for _f, t in res]
        self.assertIn("https://parceldie.com/dieline/mailer-box", texts)
        self.assertIn("4006381333931", texts)


class ArtworkPdfBarcodeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.doc = g.build_dieline("tuck-end-carton", 70, 50, 150, board="fc350")
        cls.payload = {
            "v": 1, "finish": {"outer": "#f3efe4", "inner": "#f3efe4", "gloss": 0},
            "panels": {
                "front": {"outer": {"bg": "#f7e8e2", "text1": "LUNE", "text2": "daily barrier serum",
                                    "textColor": "#4a5a52", "size": 16, "bold": True, "align": "center",
                                    "barcode": {"type": "ean13", "data": "400638133393", "size": 34}}},
                "back": {"outer": {"bg": None, "text1": "", "text2": "",
                                   "barcode": {"type": "qr", "data": "https://parceldie.com/dieline/tuck-end-carton",
                                               "size": 30}}},
                "side_l": {"outer": {"text1": "X", "barcode": {"type": "ean13", "data": "4006381333932", "size": 30}}},
            },
        }

    def test_parse_design_barcode_validation(self):
        design = pk.parse_design(self.payload, self.doc)
        self.assertEqual(design["stats"]["barcodes"], 2)
        front = design["panels"]["front"]["outer"]["barcode"]
        self.assertEqual(front["type"], "ean13")
        self.assertEqual(front["data"], "4006381333931")
        self.assertEqual(front["size"], 34.0)
        back = design["panels"]["back"]["outer"]["barcode"]
        self.assertEqual(back["type"], "qr")
        # invalid 13-digit EAN check digit is ignored, the rest of the panel still renders
        self.assertIsNone(design["panels"]["side_l"]["outer"]["barcode"])
        self.assertEqual(design["panels"]["side_l"]["outer"]["text1"], "X")

    def test_barcode_only_panel_is_kept(self):
        design = pk.parse_design({"panels": {"back": {"outer": {
            "barcode": {"type": "qr", "data": "https://parceldie.com", "size": 25}}}}}, self.doc)
        self.assertIn("back", design["panels"])
        self.assertEqual(design["stats"]["panels"], 1)

    def test_design_without_barcode_unchanged(self):
        p2 = json.loads(json.dumps(self.payload))
        for sides in p2["panels"].values():
            for side in sides.values():
                side.pop("barcode", None)
        d_plain = pk.parse_design(p2, self.doc)
        self.assertEqual(d_plain["stats"]["barcodes"], 0)
        d_bc = pk.parse_design(self.payload, self.doc)
        a = pk.to_print_pdf(self.doc, design=d_plain, mode="artwork", sheet="single")
        b = pk.to_print_pdf(self.doc, design=d_bc, mode="artwork", sheet="single")
        self.assertNotEqual(a, b)

    @unittest.skipUnless(zxingcpp is not None and pymupdf is not None, "zxingcpp/pymupdf missing")
    def test_artwork_pdf_barcodes_scan(self):
        design = pk.parse_design(self.payload, self.doc)
        pdf = pk.to_print_pdf(self.doc, design=design, mode="artwork", sheet="single")
        d = pymupdf.open(stream=pdf, filetype="pdf")
        pix = d[0].get_pixmap(dpi=240)
        im = Image.open(io.BytesIO(pix.tobytes("png")))
        res = _decode(im)
        texts = [t for _f, t in res]
        self.assertIn("4006381333931", texts)
        self.assertIn("https://parceldie.com/dieline/tuck-end-carton", texts)


# =========================================================================== 5. API + generator UI


class BarcodeApiAndUiTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def _pass(self):
        r = self.c.post("/api/checkout", json={"tier": "single", "sandbox": True})
        j = r.get_json()
        r2 = self.c.post("/api/checkout/sandbox-complete", json={"order_id": j["order_id"]})
        self.assertEqual(r2.status_code, 200)

    def _qs(self):
        return "L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3"

    def _bc_param(self):
        raw = json.dumps([{"f": "lid", "t": "qr", "d": "https://parceldie.com", "s": 30}]).encode("utf-8")
        return base64.urlsafe_b64encode(raw).decode("ascii").rstrip("=")

    def test_svg_export_with_bc_requires_pass_and_adds_layer(self):
        url = "/api/export/mailer-box/svg?%s&bc=%s" % (self._qs(), self._bc_param())
        self.assertEqual(self.c.get(url).status_code, 402)
        self._pass()
        r = self.c.get(url)
        self.assertEqual(r.status_code, 200)
        svg = r.data.decode()
        self.assertIn('data-layer="BARCODE"', svg)
        self.assertIn('data-barcode="lid"', svg)
        # no bc param → plain dieline
        r_plain = self.c.get("/api/export/mailer-box/svg?%s" % self._qs())
        self.assertEqual(r_plain.status_code, 200)
        self.assertNotIn("BARCODE", r_plain.data.decode())

    def test_garbage_bc_param_does_not_break_export(self):
        self._pass()
        r = self.c.get("/api/export/mailer-box/svg?%s&bc=!!!notbase64" % self._qs())
        self.assertEqual(r.status_code, 200)
        self.assertNotIn("BARCODE", r.data.decode())

    def test_artwork_print_pdf_barcode_header(self):
        self._pass()
        payload = {"mode": "artwork", "sheet": "single", "design": {"v": 1, "finish": {"outer": "#ba8c62", "inner": "#ba8c62", "gloss": 0},
                   "panels": {"lid": {"outer": {"text1": "ROAST", "barcode": {"type": "qr", "data": "https://parceldie.com", "size": 25}}}}}}
        r = self.c.post("/api/export/mailer-box/pdf?%s" % self._qs(), json=payload)
        self.assertEqual(r.status_code, 200, r.data[:200])
        self.assertEqual(r.headers.get("X-ParcelDie-Artwork-Barcodes"), "1")
        self.assertEqual(r.mimetype, "application/pdf")

    def test_generator_page_has_barcode_controls(self):
        html = self.c.get("/dieline/tuck-end-carton").data.decode()
        for token in ('id="bcType"', 'id="bcData"', 'id="bcFace"', 'id="bcSize"', 'id="bcHint"',
                      'value="ean13"', 'value="qr"', "js/barcode.js"):
            self.assertIn(token, html, token)
        # self-hosted, CSP-safe: no external CDN / eval in barcode.js
        js = self.c.get("/static/js/barcode.js").data.decode()
        self.assertIn("window.PDBarcode", js)
        for bad in ("https://cdn", "http://", "eval(", "new Function"):
            self.assertNotIn(bad, js)

    def test_generator_js_barcode_plumbing(self):
        js = self.c.get("/static/js/generator.js").data.decode()
        for token in ("panelBcSpec", "appendBarcodeSvg", "barcodesQuery", "data-barcode-2d",
                      "item.barcode =", "'&bc='", "updateBcHint", "PDBarcode.drawCanvas"):
            self.assertIn(token, js, token)


# =========================================================================== 6/7. CSS + renderer fixes


class LayoutAndRendererFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = APP.test_client()
        cls.css = c.get("/static/css/app.css").data.decode()
        cls.pbr = c.get("/static/js/fold-pbr.js").data.decode()

    def test_dimensions_grid_cannot_overflow_sidebar(self):
        self.assertIn(".dims-inputs { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 7px; }", self.css)
        self.assertIn(".dims-inputs.two { grid-template-columns: repeat(2, minmax(0, 1fr)); }", self.css)
        mrow = re.search(r"\.dims-inputs \{[^}]*\}", self.css)
        self.assertIsNotNone(mrow)
        self.assertNotIn("repeat(3, 1fr)", mrow.group(0))
        m = re.search(r"\.dim-input \{[^}]*\}", self.css)
        self.assertIsNotNone(m)
        self.assertIn("min-width: 0", m.group(0))
        m2 = re.search(r"\.dim-input input \{[^}]*\}", self.css)
        self.assertIsNotNone(m2)
        self.assertIn("min-width: 0", m2.group(0))
        self.assertIn("width: 100%", m2.group(0))

    def test_pbr_design_uv_uses_basis_origin(self):
        self.assertIn("arr[vi * 2] = (u - basis.u0) / basis.dw;", self.pbr)
        self.assertIn("arr[vi * 2 + 1] = 1 - (v - basis.v0) / basis.dh;", self.pbr)
        self.assertNotIn("arr[vi * 2] = u / basis.dw;", self.pbr)

    def test_pbr_panel_texture_composite_multiplies_fibre(self):
        self.assertIn("c2.globalCompositeOperation = 'multiply';", self.pbr)


if __name__ == "__main__":
    unittest.main()
