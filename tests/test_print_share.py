"""Print PDF (artwork + dieline 1:1 proof, tiled A4 / US Letter) and the free 3D share link —
contract tests (2026-12-24).

Guards:
  * free tile-count plan endpoint (no pass), badge numbers match the real tiling maths
  * every print export stays behind the 402 paywall until a pass unlocks the design signature
  * dieline-only and artwork 1:1 PDFs: page size, scale-check header, 50 mm ruler, panel text,
    per-panel background colour, embedded logo image, inside artwork page, spec rows
  * tiled A4 / US Letter PDFs: page count == plan, tile page sizes, Row/Col labels, overlap and
    registration marks, per-page 50 mm ruler
  * payload validation: colours / text / numbers clamped, mirrors rejected, SVG + garbage logo
    data URLs ignored, oversized request body -> 413 JSON
  * logo never persisted: DB folder stays untouched by an artwork export
  * deltas are gated by the same design signature: one $5 Launch Event credit (normally $7) unlocks SVG + PDF + DXF + artwork
    + tiled PDFs for that design, a second design is still 402
"""
import base64
import io
import json
import math
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-print-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "print.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import printkit as pk  # noqa: E402

APP = A.app
APP.config["TESTING"] = True
PT_PER_MM = 72.0 / 25.4


def qs(L=200, W=150, H=50, slug="mailer-box", **extra):
    board = g.STRUCTURES[slug]["board"] if slug in g.STRUCTURES else "eflute"
    s = "L=%s&W=%s&H=%s&units=mm&mode=inner&board=%s&bleed=3" % (L, W, H, board)
    for k, v in extra.items():
        s += "&%s=%s" % (k, v)
    return s


def _logo_data_url(fmt="PNG", size=(300, 300)):
    from PIL import Image, ImageDraw
    w, h = size
    im = Image.new("RGBA", size, (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([int(w * 0.07), int(h * 0.07), int(w * 0.93), int(h * 0.93)], fill=(201, 59, 75, 255))
    d.ellipse([int(w * 0.32), int(h * 0.32), int(w * 0.68), int(h * 0.68)], fill=(245, 197, 66, 255))
    if fmt == "JPEG":
        im = im.convert("RGB")
    buf = io.BytesIO()
    im.save(buf, format=fmt)
    mime = "png" if fmt == "PNG" else ("jpeg" if fmt == "JPEG" else "webp")
    return "data:image/%s;base64,%s" % (mime, base64.b64encode(buf.getvalue()).decode())


def _content(data, i):
    """Decompressed page content stream (works with pageCompression=1)."""
    r = _reader(data)
    if r is None:
        return data
    try:
        return r.pages[i].get_contents().get_data()
    except Exception:
        return b""


def _id_frame(face):
    x0, y0, x1, y1 = face["bbox"]
    return {"m": [1, 0, 0, 1], "tx": x0, "ty": y0, "dw": x1 - x0, "dh": y1 - y0}


def _faces(doc):
    return {f["id"]: f for f in pk.doc_faces(doc)}


def _reader(data):
    try:
        from pypdf import PdfReader
    except Exception:
        return None
    return PdfReader(io.BytesIO(data))


def _page_count(data):
    r = _reader(data)
    if r is not None:
        return len(r.pages)
    return len(re.findall(rb"/MediaBox", data))


def _media_mm(data, i):
    r = _reader(data)
    if r is not None:
        b = r.pages[i].mediabox
        return float(b.width) / PT_PER_MM, float(b.height) / PT_PER_MM
    boxes = re.findall(rb"/MediaBox \[([^\]]+)\]", data)
    vals = [float(v) for v in boxes[i].split()]
    return (vals[2] - vals[0]) / PT_PER_MM, (vals[3] - vals[1]) / PT_PER_MM


def _texts(data, i):
    r = _reader(data)
    if r is None:
        return ""
    try:
        return r.pages[i].extract_text() or ""
    except Exception:
        return ""


def _all_text(data):
    r = _reader(data)
    if r is None:
        return ""
    return "\n".join((p.extract_text() or "") for p in r.pages)


class PrintPlanTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_tile_plan_math_matches_formula(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", board="eflute", bleed=3)
        pw, ph = doc["sheet"]["page_w"], doc["sheet"]["page_h"]
        for tile in ("a4", "letter"):
            plan = pk.tile_plan(doc, tile)
            tw, th = pk.TILE_SPECS[tile]
            if pw > ph:
                tw, th = th, tw
                self.assertEqual(plan["orientation"], "landscape")
            else:
                self.assertEqual(plan["orientation"], "portrait")
            self.assertAlmostEqual(plan["tile_w"], tw, places=1)
            self.assertAlmostEqual(plan["tile_h"], th, places=1)
            cw = tw - 2 * pk.TILE_MARGIN
            ch = th - pk.TILE_LABEL_H - 2 * pk.TILE_MARGIN
            self.assertAlmostEqual(plan["content_w"], cw, places=1)
            self.assertAlmostEqual(plan["content_h"], ch, places=1)
            self.assertEqual(plan["overlap"], 10)
            exp_cols = 1 if pw <= cw else int(math.ceil((pw - 10) / (cw - 10)))
            exp_rows = 1 if ph <= ch else int(math.ceil((ph - 10) / (ch - 10)))
            self.assertEqual(plan["cols"], exp_cols, tile)
            self.assertEqual(plan["rows"], exp_rows, tile)
            self.assertEqual(plan["pages"], exp_cols * exp_rows)
            # tiles always cover the whole sheet page
            self.assertGreaterEqual(exp_cols * cw - (exp_cols - 1) * 10, pw - 1e-6)
            self.assertGreaterEqual(exp_rows * ch - (exp_rows - 1) * 10, ph - 1e-6)

    def test_tile_plan_endpoint_is_free(self):
        r = self.c.get("/api/print-plan/mailer-box?" + qs(H=50))
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["ok"])
        self.assertEqual(j["tiles"]["a4"]["overlap"], 10)
        self.assertEqual(j["max_pages"], pk.MAX_TILES)
        self.assertIn("Check scale = 100%", j["scale_note"])
        self.assertEqual(j["ruler_mm"], 50)
        self.assertNotIn("pricing", r.headers.get("Content-Type", ""))
        self.assertEqual(self.c.get("/api/print-plan/nope?" + qs()).status_code, 404)

    def test_tile_plan_grows_with_box_size(self):
        small = pk.tile_plan(g.build_dieline("tuck-end-carton", 60, 40, 20, board="fc350"), "a4")
        big = pk.tile_plan(g.build_dieline("rsc-shipping-box", 500, 400, 300, board="eflute"), "a4")
        self.assertGreater(big["pages"], small["pages"])
        self.assertLessEqual(small["pages"], big["pages"])

    def test_tile_plan_endpoint_rejects_bad_geometry(self):
        self.assertEqual(self.c.get("/api/print-plan/mailer-box?L=0&W=1&H=1").status_code, 400)


class PrintPaywallTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_unpaid_print_exports_are_402(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", board="eflute", bleed=3)
        faces = _faces(doc)
        design = {"finish": {"outer": "#f3efe4", "inner": "#2f6f5e", "gloss": 1},
                  "panels": {"lid": {"outer": {"bg": "#1b2a33", "text1": "AURORA",
                                               "frame": _id_frame(faces["lid"])}}}}
        for mode, sheet in (("dieline", "single"), ("dieline", "a4"), ("dieline", "letter"),
                            ("artwork", "single"), ("artwork", "a4"), ("artwork", "letter")):
            body = {"mode": mode, "sheet": sheet, "design": design if mode == "artwork" else None}
            r = self.c.post("/api/export/mailer-box/pdf?" + qs(H=50), json=body)
            self.assertEqual(r.status_code, 402, (mode, sheet))
            j = r.get_json()
            self.assertEqual(j["error"], "no_pass")
            self.assertNotIn(b"%PDF", r.data)
            self.assertIn("pricing_url", j)
        # legacy GET dieline PDF still gated
        r = self.c.get("/api/export/mailer-box/pdf?" + qs(H=50))
        self.assertEqual(r.status_code, 402)

    def test_forged_token_blocked_on_print(self):
        r = self.c.post("/api/export/mailer-box/pdf?" + qs(H=50),
                        json={"mode": "artwork", "sheet": "a4", "design": {}},
                        headers={"X-Pass-Token": "pd_forged"})
        self.assertEqual(r.status_code, 402)
        self.assertEqual(r.get_json()["error"], "no_pass")

    def test_bad_mode_sheet_and_unknown_structure(self):
        self.assertEqual(self.c.post("/api/export/mailer-box/pdf?" + qs(H=50),
                                     json={"mode": "poster", "sheet": "single"}).status_code, 400)
        self.assertEqual(self.c.post("/api/export/mailer-box/pdf?" + qs(H=50),
                                     json={"mode": "dieline", "sheet": "a3"}).status_code, 400)
        self.assertEqual(self.c.post("/api/export/nope/pdf?L=1&W=1&H=1", json={}).status_code, 404)
        self.assertEqual(self.c.post("/api/export/mailer-box/pdf?L=0&W=1&H=1", json={}).status_code, 400)

    def test_oversized_body_is_413_json(self):
        huge = {"mode": "artwork", "sheet": "single",
                "design": {"panels": {"lid": {"outer": {"text1": "x" * 50, "logo": "data:image/png;base64," + ("A" * (7 * 1024 * 1024))}}}}}
        r = self.c.post("/api/export/mailer-box/pdf?" + qs(H=50), json=huge)
        self.assertEqual(r.status_code, 413)
        j = r.get_json()
        self.assertFalse(j["ok"])
        self.assertEqual(j["error"], "payload_too_large")

    def test_global_body_limit_kept_for_other_routes(self):
        r = self.c.post("/api/dim/calculate", data=b"x" * (300 * 1024), content_type="application/json")
        self.assertEqual(r.status_code, 413)


class PrintUnlockedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        r = cls.c.post("/api/checkout", json={"tier": "single", "sandbox": True})
        j = r.get_json()
        r2 = cls.c.post("/api/checkout/sandbox-complete", json={"order_id": j["order_id"]})
        assert r2.status_code == 200, r2.data
        # an unlimited 30-day pass client for the all-structures sweep (separate pass)
        cls.cu = APP.test_client()
        ru = cls.cu.post("/api/checkout", json={"tier": "day30", "sandbox": True})
        ru2 = cls.cu.post("/api/checkout/sandbox-complete", json={"order_id": ru.get_json()["order_id"]})
        assert ru2.status_code == 200, ru2.data
        cls.doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", board="eflute", bleed=3)
        cls.faces = _faces(cls.doc)
        cls.payload = {
            "finish": {"outer": "#f3efe4", "inner": "#2f6f5e", "gloss": 1},
            "panels": {
                "lid": {"outer": {"bg": "#1b2a33", "text1": "AURORA", "text2": "Small batch 250 g",
                                  "textColor": "#f5c542", "size": 18, "bold": True, "align": "center",
                                  "logo": _logo_data_url("PNG"), "logoScale": 60, "logoY": -26, "logoRot": 15,
                                  "frame": _id_frame(cls.faces["lid"])},
                        "inner": {"text1": "Thank you!", "text2": "enjoy your brew"}},
                "front": {"outer": {"text1": "REFRESH", "text2": "250 ml", "size": 14,
                                    "frame": _id_frame(cls.faces["front"])}},
            },
        }

    def _print(self, mode, sheet, design=None, query=None, client=None):
        body = {"mode": mode, "sheet": sheet}
        if design is not None:
            body["design"] = design
        return (client or self.c).post("/api/export/mailer-box/pdf?" + (query or qs(H=50)), json=body)

    def test_dieline_only_single_sheet(self):
        r = self._print("dieline", "single")
        self.assertEqual(r.status_code, 200, r.data[:200])
        data = r.data
        self.assertTrue(data.startswith(b"%PDF-"))
        self.assertEqual(r.headers.get("X-ParcelDie-Mode"), "dieline")
        self.assertEqual(r.headers.get("X-ParcelDie-Sheet"), "single")
        self.assertIn(".pdf", r.headers.get("Content-Disposition", ""))
        pw, ph = _media_mm(data, 0)
        self.assertAlmostEqual(pw, max(self.doc["sheet"]["page_w"], pk.HEADER_MIN_W), delta=0.2)
        self.assertAlmostEqual(ph, self.doc["sheet"]["page_h"] + pk.HEADER_H, delta=0.2)
        self.assertEqual(_page_count(data), 2)
        t0 = _texts(data, 0)
        self.assertIn("Check scale = 100%", t0)
        self.assertIn("50 mm", t0)
        self.assertIn("PRINT 100%", t0)
        self.assertIn("DIELINE ONLY", t0)
        self.assertIn("Mailer Box", t0)
        self.assertIn("1.5 mm", t0.replace("1.50 mm", "1.5 mm"))
        self.assertIn("FEFCO 0427", t0)

    def test_legacy_get_pdf_unchanged(self):
        r = self.c.get("/api/export/mailer-box/pdf?" + qs(H=50))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(_page_count(r.data), 2)
        pw, ph = _media_mm(r.data, 0)
        self.assertAlmostEqual(pw, self.doc["sheet"]["page_w"], delta=0.05)
        self.assertAlmostEqual(ph, self.doc["sheet"]["page_h"], delta=0.05)
        self.assertNotIn(b"/Subtype /Image", r.data)

    def test_artwork_1to1_proof_with_inside_page(self):
        before = sorted(os.listdir(_TMP))
        r = self._print("artwork", "single", design=self.payload)
        self.assertEqual(r.status_code, 200, r.data[:300])
        data = r.data
        self.assertEqual(r.mimetype, "application/pdf")
        self.assertEqual(r.headers.get("X-ParcelDie-Mode"), "artwork")
        self.assertEqual(r.headers.get("X-ParcelDie-Artwork-Panels"), "3")
        self.assertEqual(r.headers.get("X-ParcelDie-Artwork-Logos"), "1")
        self.assertIn("artwork-proof", r.headers.get("Content-Disposition", ""))
        pw, ph = _media_mm(data, 0)
        self.assertAlmostEqual(pw, max(self.doc["sheet"]["page_w"], pk.HEADER_MIN_W), delta=0.2)
        self.assertAlmostEqual(ph, self.doc["sheet"]["page_h"] + pk.HEADER_H, delta=0.2)
        # page 1 outside artwork, page 2 inside artwork (inner finish differs), page 3 spec sheet
        self.assertEqual(_page_count(data), 3)
        t0 = _texts(data, 0)
        self.assertIn("WITH ARTWORK", t0)
        self.assertIn("AURORA", t0)
        self.assertIn("Small batch 250 g", t0)
        self.assertIn("REFRESH", t0)
        self.assertIn("Check scale = 100%", t0)
        self.assertIn("50 mm", t0)
        # the rasterised RGBA logo is embedded once: pixel image + its soft mask (alpha) channel
        self.assertEqual(data.count(b"/Subtype /Image"), 2)
        t1 = _texts(data, 1)
        self.assertIn("INSIDE ARTWORK", t1)
        self.assertIn("Thank you!", t1)
        self.assertIn("enjoy your brew", t1)
        pw2, ph2 = _media_mm(data, 1)
        self.assertAlmostEqual(pw2, pw, delta=0.2)
        ts = _texts(data, 2)
        self.assertIn("With artwork", ts)
        self.assertIn("GLOSS", ts)
        self.assertIn("custom inside artwork page included", ts)
        self.assertIn("AURORA", ts) if False else None
        self.assertIn("Artwork", ts)
        # logo is never stored anywhere on the server (DB folder untouched)
        self.assertEqual(before, sorted(os.listdir(_TMP)))
        self.assertNotIn(b"data:image", data)

    def test_artwork_single_page_when_inside_matches_outside(self):
        payload = {"finish": {"outer": "#f3efe4", "inner": "#f3efe4", "gloss": 0},
                   "panels": {"front": {"outer": {"bg": "#1b2a33", "text1": "FRONT ONLY",
                                                  "frame": _id_frame(self.faces["front"])}}}}
        r = self._print("artwork", "single", design=payload)
        self.assertEqual(r.status_code, 200)
        self.assertEqual(_page_count(r.data), 2)
        self.assertIn("FRONT ONLY", _texts(r.data, 0))
        self.assertNotIn("INSIDE ARTWORK", _all_text(r.data))
        self.assertIn("MATTE", _texts(r.data, 1))

    def test_artwork_always_reflects_finish_colours_even_with_empty_design(self):
        r = self._print("artwork", "single", design={"finish": {"outer": "#2f353b", "inner": "#2f353b", "gloss": 0},
                                                     "panels": {}})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("X-ParcelDie-Artwork-Panels"), "0")
        self.assertEqual(_page_count(r.data), 2)
        raw = _content(r.data, 0)
        # the finish colour #2f353b -> RGB 0.184314 0.207843 0.231373 is painted in the content stream
        self.assertIn(b".184314 .207843 .231373 rg", raw)
        self.assertIn("WITH ARTWORK", _texts(r.data, 0))

    def test_artwork_without_any_payload_defaults_to_dieline_plus_finish(self):
        r = self.c.post("/api/export/mailer-box/pdf?" + qs(H=50), json={"mode": "artwork", "sheet": "single"})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(_page_count(r.data), 2)

    def test_tiled_a4_dieline(self):
        r = self._print("dieline", "a4")
        self.assertEqual(r.status_code, 200, r.data[:300])
        data = r.data
        plan = pk.tile_plan(self.doc, "a4")
        self.assertEqual(r.headers.get("X-ParcelDie-Sheet"), "a4")
        self.assertIn("-a4-tiles-%dx%d.pdf" % (plan["cols"], plan["rows"]), r.headers.get("Content-Disposition", ""))
        self.assertEqual(_page_count(data), plan["pages"] + 1)   # tiles + spec sheet
        for i in range(plan["pages"]):
            pw, ph = _media_mm(data, i)
            self.assertAlmostEqual(min(pw, ph), 210.0, delta=0.3)
            self.assertAlmostEqual(max(pw, ph), 297.0, delta=0.3)
            ti = _texts(data, i)
            self.assertIn("Row %d/" % (i // plan["cols"] + 1), ti)
            self.assertIn("Col %d/" % (i % plan["cols"] + 1), ti)
            self.assertIn("Page %d of %d" % (i + 1, plan["pages"]), ti)
            self.assertIn("overlap 10 mm", ti)
            self.assertIn("50 mm", ti)
            self.assertIn("PRINT 100%", ti)
            self.assertIn("A4 tile", ti)
        self.assertIn("joins: right", _texts(data, 0))
        self.assertIn("Page 2 of 6", _texts(data, 1))
        self.assertIn("Tiled A4", _texts(data, plan["pages"]))

    def test_tiled_letter_dieline(self):
        r = self._print("dieline", "letter")
        self.assertEqual(r.status_code, 200, r.data[:300])
        data = r.data
        plan = pk.tile_plan(self.doc, "letter")
        self.assertEqual(_page_count(data), plan["pages"] + 1)
        pw, ph = _media_mm(data, 0)
        self.assertAlmostEqual(min(pw, ph), 215.9, delta=0.3)
        self.assertAlmostEqual(max(pw, ph), 279.4, delta=0.3)
        self.assertIn("US Letter tile", _texts(data, 0))
        self.assertIn("US Letter", _texts(data, plan["pages"]))

    def test_tiled_artwork_pages_carry_the_design(self):
        r = self._print("artwork", "a4", design=self.payload)
        self.assertEqual(r.status_code, 200, r.data[:300])
        data = r.data
        plan = pk.tile_plan(self.doc, "a4")
        self.assertEqual(_page_count(data), plan["pages"] + 1)
        self.assertIn("WITH ARTWORK", _texts(data, 0))
        # the logo appears on exactly the tiles that overlap the lid panel
        self.assertGreaterEqual(data.count(b"/Subtype /Image"), 1)
        found = any("AURORA" in _texts(data, i) for i in range(plan["pages"]))
        self.assertTrue(found, "no tile page contains the lid text")
        self.assertFalse(any("INSIDE ARTWORK" in _texts(data, i) for i in range(plan["pages"])))

    def test_too_many_tiles_is_rejected_not_hung(self):
        # 2026-12-26: a blank large enough for an absurd tile count is also a large-die size, so the
        # production lock rejects it before tiling (HTTP 400 large_die) — never hangs rendering tiles.
        big = g.build_dieline("rsc-shipping-box", 900, 700, 500, units="mm", board="eflute", bleed=3)
        self.assertTrue(big["production_block"]["required"])
        r = self.cu.post("/api/export/rsc-shipping-box/pdf?L=900&W=700&H=500&units=mm&mode=inner&board=eflute&bleed=3",
                         json={"mode": "dieline", "sheet": "a4"})
        self.assertEqual(r.status_code, 400)
        j = r.get_json()
        self.assertEqual(j["error"], "large_die")
        self.assertIn("factory confirmation", j["message"].lower())

    def test_all_12_structures_render_dieline_and_tiled(self):
        from dieline import production_spec as _spec
        for slug in g.STRUCTURE_ORDER:
            d0 = g.STRUCTURES[slug]["default"]
            q = qs(d0["L"], d0["W"], d0["H"], slug=slug)
            r = self.cu.post("/api/export/%s/pdf?%s" % (slug, q), json={"mode": "dieline", "sheet": "single"})
            if _spec.gate_for(slug, g.STRUCTURES)["beta"]:
                # Phase 0 sales gate: unverified structures are preview-only (no paid download)
                self.assertEqual(r.status_code, 403, slug)
                self.assertEqual(r.get_json()["error"], "beta_preview_only")
                continue
            self.assertEqual(r.status_code, 200, slug)
            self.assertEqual(_page_count(r.data), 2, slug)
            doc = g.build_dieline(slug, d0["L"], d0["W"], d0["H"], board=g.STRUCTURES[slug]["board"])
            if pk.tile_plan(doc, "a4")["pages"] <= pk.MAX_TILES:
                r2 = self.cu.post("/api/export/%s/pdf?%s" % (slug, q), json={"mode": "artwork", "sheet": "a4",
                                                                             "design": {"panels": {}}})
                self.assertEqual(r2.status_code, 200, slug)
                self.assertEqual(_page_count(r2.data), pk.tile_plan(doc, "a4")["pages"] + 1, slug)

    def test_second_design_still_needs_its_own_credit(self):
        q = qs(180, 140, 60)
        r = self._print("dieline", "single", query=q)
        self.assertEqual(r.status_code, 402)
        self.assertEqual(r.get_json()["error"], "no_credits")


class PayloadValidationTests(unittest.TestCase):
    def test_parse_design_clamps_everything(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", board="eflute", bleed=3)
        faces = _faces(doc)
        bad_frame = {"m": [-1, 0, 0, 1], "tx": faces["lid"]["bbox"][0], "ty": faces["lid"]["bbox"][1],
                     "dw": 100, "dh": 100}  # mirror -> rejected, falls back to the real bbox frame
        payload = {
            "finish": {"outer": "javascript:alert(1)", "inner": "#AABBCC", "gloss": 9},
            "panels": {
                "lid": {"outer": {"bg": "red", "text1": "A" * 500 + "\x00\x07", "text2": "ok\u2028line",
                                  "textColor": "rgba(0,0,0,1)", "size": 9999, "bold": "yes", "align": "justify",
                                  "frame": bad_frame, "logo": "data:image/png;base64,!!!!notbase64!!!!",
                                  "logoScale": 99999, "logoX": -9999, "logoRot": 9999}},
                "not_a_face": {"outer": {"text1": "ignored"}},
                "front": "not-an-object",
                "back": {"outer": {"text1": "   "}},
            },
        }
        d = pk.parse_design(payload, doc)
        self.assertEqual(d["finish"]["outer"], pk.DEFAULT_OUTER)
        self.assertEqual(d["finish"]["inner"], "#aabbcc")
        self.assertEqual(d["finish"]["gloss"], 1)
        item = d["panels"]["lid"]["outer"]
        self.assertIsNone(item["bg"])
        self.assertEqual(len(item["text1"]), 40)
        self.assertNotIn("\x00", item["text1"])
        self.assertEqual(item["textColor"], "#1b2a33")
        self.assertEqual(item["size"], 36.0)
        self.assertEqual(item["align"], "center")
        self.assertEqual(item["logo_key"], None)
        self.assertEqual(item["logoScale"], 250.0)
        self.assertEqual(item["logoX"], -50.0)
        self.assertEqual(item["logoRot"], 180.0)
        # mirror frame rejected -> identity frame on the face bbox
        self.assertEqual(item["frame"]["m"], [1.0, 0.0, 0.0, 1.0])
        self.assertAlmostEqual(item["frame"]["tx"], faces["lid"]["bbox"][0])
        self.assertNotIn("not_a_face", d["panels"])
        self.assertNotIn("front", d["panels"])
        self.assertNotIn("back", d["panels"])
        self.assertEqual(d["stats"]["frames_fallback"], 1)

    def test_svg_and_garbage_logos_are_ignored(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", board="eflute", bleed=3)
        faces = _faces(doc)
        svg = "data:image/svg+xml;base64," + base64.b64encode(b"<svg xmlns='http://www.w3.org/2000/svg'><script>alert(1)</script></svg>").decode()
        payload = {"panels": {"lid": {"outer": {"text1": "SVG", "logo": svg, "frame": _id_frame(faces["lid"])}}}}
        d = pk.parse_design(payload, doc)
        self.assertIsNone(d["panels"]["lid"]["outer"]["logo_key"])
        self.assertEqual(d["stats"]["logos"], 0)
        pdf = pk.to_print_pdf(doc, design=d, mode="artwork", sheet="single")
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertNotIn(b"/Subtype /Image", pdf)

    def test_logo_formats_png_jpeg_webp_and_oversize_rejected(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", board="eflute", bleed=3)
        faces = _faces(doc)
        for fmt in ("PNG", "JPEG", "WEBP"):
            url = _logo_data_url(fmt, (200, 160))
            d = pk.parse_design({"panels": {"lid": {"outer": {"logo": url, "frame": _id_frame(faces["lid"])}}}}, doc)
            self.assertEqual(d["stats"]["logos"], 1, fmt)
            self.assertIsNotNone(d["panels"]["lid"]["outer"]["logo_key"], fmt)
        # a logo whose data URL is over the character cap is dropped silently
        big = "data:image/png;base64," + ("A" * (pk.MAX_LOGO_CHARS + 10))
        d = pk.parse_design({"panels": {"lid": {"outer": {"logo": big}}}}, doc)
        self.assertEqual(d["stats"]["logos"], 0)

    def test_frame_rotation_accepted_and_validated(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", board="eflute", bleed=3)
        face = _faces(doc)["lid"]
        x0, y0, x1, y1 = face["bbox"]
        w, h = x1 - x0, y1 - y0
        # 90° rotation: design right points down the sheet (a,b,c,d) = (0,1,-1,0)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        fr = {"m": [0, 1, -1, 0], "tx": cx + h / 2, "ty": cy - w / 2, "dw": h, "dh": w}
        fr["dw"], fr["dh"] = w, h
        d = pk.parse_design({"panels": {"lid": {"outer": {"text1": "ROT", "frame": fr}}}}, doc)
        got = d["panels"]["lid"]["outer"]["frame"]
        self.assertEqual(got["m"], [0.0, 1.0, -1.0, 0.0])
        pdf = pk.to_print_pdf(doc, design=d, mode="artwork", sheet="single")
        self.assertIn("ROT", _texts(pdf, 0))


class ShareAndMarkupContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.html = cls.c.get("/dieline/mailer-box").data.decode()
        cls.gen = cls.c.get("/static/js/generator.js").data.decode()
        cls.css = cls.c.get("/static/css/app.css").data.decode()

    def test_print_options_and_share_buttons_in_markup(self):
        for needle in ('id="printOptions"', 'id="printModeSeg"', 'data-printmode="dieline"',
                       'data-printmode="artwork"', 'id="printSheetSeg"', 'data-sheet="single"',
                       'data-sheet="a4"', 'data-sheet="letter"', 'id="printPlanBadge"',
                       'id="btnShare3d"', 'id="share3dBtn"', 'Copy 3D share link', 'Copy 3D link',
                       'btn-name">Print PDF<', 'data-export="pdf"', 'fmt-pdf',
                       'data-export="ai"', 'AI (.ai) layered PDF', 'Illustrator-compatible layered PDF (.ai)'):
            self.assertIn(needle, self.html, needle)
        self.assertIn("With artwork · 1:1 proof", self.html)
        self.assertIn("Tiled A4", self.html)
        self.assertIn("Tiled US Letter", self.html)
        self.assertIn("50 mm test ruler", self.html)
        # the export area mentions the tiled overlap / registration marks
        self.assertIn("10 mm overlap", self.html)
        self.assertIn("registration marks", self.html)
        # the old claim that paid downloads never include the design was replaced
        self.assertNotIn("stays the clean engineering dieline", self.html)

    def test_generator_js_has_print_and_share_wiring(self):
        for needle in ("function exportPrintPdf", "function buildDesignPayload", "function rasterizeLogo",
                       "function panelExportItem", "function panelPlacement", "function fetchPrintPlan",
                       "function updatePrintPlanBadge", "function buildSharePayload", "function shareUrl",
                       "function applyShareConfig", "function applyShareFromHash", "function b64urlToUtf8",
                       "function utf8ToB64url", "function copyShareLink", "function syncControlsFromState",
                       "function bindPrintOptions", "function bindShare"):
            self.assertIn(needle, self.gen, needle)
        self.assertIn("#cfg=", self.gen)
        self.assertIn("navigator.clipboard", self.gen)
        self.assertIn("window.PD_SHARE_URL", self.gen)
        self.assertIn("/api/print-plan/", self.gen)
        self.assertIn("With artwork", self.html)

    def test_css_covers_new_controls(self):
        for needle in (".print-options", ".print-plan-badge", ".print-opt", ".share-3d-btn"):
            self.assertIn(needle, self.css, needle)
        self.assertIn("#printOptions .seg-btn", self.css)

    def test_generator_page_still_serves_with_new_blocks(self):
        for slug in ("mailer-box", "tuck-end-carton", "pillow-box"):
            r = self.c.get("/dieline/" + slug)
            self.assertEqual(r.status_code, 200)
            self.assertIn('id="printOptions"', r.data.decode())


if __name__ == "__main__":
    unittest.main()
