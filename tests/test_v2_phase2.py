"""ParcelDie v2 Phase 2 regression tests (2026-12-25).

Covers:
  * self-hosted Three.js r170 vendor (MIT) — no external CDN, CSP 'self' stays clean
  * fold-pbr.js: same PDFold API parity, fold_s/fold_e choreography, PBR materials / studio
    lighting / extruded board thickness / shadow, graceful three-lite.js fallback when WebGL
    or the module is unavailable
  * opening-side camera orientation (Front / Iso anchored to the box's opening face)
  * subtle diagonal ParcelDie proof mark on blank 3D stock only (hidden under artwork/logo)
  * 2D live SVG + free 2D PNG PARCELDIE PREVIEW watermark untouched; paid exports 100% clean
  * studio-lit PBR WebP thumbnails baked for ALL 101 structures + ALL 100 presets (720×540)
  * catalog / home / /ko / structure-picker cards prefer /static/thumbs_pbr/<slug>.webp with
    an automatic /thumb3d/<slug>.svg fallback; /thumb2d 2D-dieline split card routes
"""
import os
import re
import struct
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-v2p2-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "v2p2.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import popularity as pop  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

VENDOR_DIR = os.path.join(ROOT, "static", "js", "vendor")
THREE_JS = os.path.join(VENDOR_DIR, "three.module.min.js")
FOLD_PBR = os.path.join(ROOT, "static", "js", "fold-pbr.js")
THREE_LITE = os.path.join(ROOT, "static", "js", "three-lite.js")
GENERATOR_JS = os.path.join(ROOT, "static", "js", "generator.js")
THUMBS_PBR = os.path.join(ROOT, "static", "thumbs_pbr")


def _read(path):
    return open(path, encoding="utf-8").read()


def _webp_ok(path):
    """True for a RIFF/WEBP file."""
    try:
        with open(path, "rb") as fh:
            head = fh.read(12)
    except OSError:
        return False
    return len(head) == 12 and head[:4] == b"RIFF" and head[8:12] == b"WEBP"


class VendorThreeTests(unittest.TestCase):
    def test_self_hosted_three_module_min_is_vendored(self):
        self.assertTrue(os.path.exists(THREE_JS), "static/js/vendor/three.module.min.js must be self-hosted")
        src = _read(THREE_JS)
        self.assertGreater(os.path.getsize(THREE_JS), 500_000)
        self.assertIn("MIT", src[:400])
        self.assertIn('const t="170"', src)  # three r170
        lic = os.path.join(VENDOR_DIR, "THREE_LICENSE.txt")
        self.assertTrue(os.path.exists(lic))
        self.assertIn("The MIT License", _read(lic))

    def test_no_external_cdn_for_three(self):
        for path in (FOLD_PBR, os.path.join(ROOT, "templates", "generator.html"), os.path.join(ROOT, "templates", "base.html")):
            src = _read(path)
            for bad in ("unpkg.com", "cdn.jsdelivr.net", "cdnjs.cloudflare.com", "esm.sh", "skypack.dev"):
                self.assertNotIn(bad, src, "%s must not reference %s" % (os.path.basename(path), bad))
        # the module is resolved relative to this same-origin script file
        fp = _read(FOLD_PBR)
        self.assertIn("new URL('vendor/three.module.min.js', baseUrl)", fp)

    def test_generator_loads_three_lite_then_fold_pbr_then_generator(self):
        html = _read(os.path.join(ROOT, "templates", "generator.html"))
        i_lite = html.index("js/three-lite.js")
        i_pbr = html.index("js/fold-pbr.js")
        i_gen = html.index("js/generator.js")
        self.assertLess(i_lite, i_pbr)
        self.assertLess(i_pbr, i_gen)

    def test_csp_stays_self_only(self):
        c = APP.test_client()
        r = c.get("/dieline/mailer-box")
        csp = r.headers.get("Content-Security-Policy", "")
        self.assertIn("script-src 'self'", csp)
        self.assertIn("default-src 'self'", csp)
        # only Paddle checkout (and the ProfitWell snippet its bundle loads) may come from outside
        m = re.search(r"script-src([^;]+);", csp)
        self.assertIsNotNone(m)
        hosts = [h for h in m.group(1).split() if h.startswith("http")]
        self.assertEqual(hosts, ["https://cdn.paddle.com", "https://public.profitwell.com"])


class FoldPBRParityTests(unittest.TestCase):
    def setUp(self):
        self.src = _read(FOLD_PBR)

    def test_same_pdfold_api_surface(self):
        for name in ("FoldView", "setModel", "setFold", "setPreset", "setCamera", "setBoard", "setFinish",
                     "setStudio", "setMaterial", "setArtwork", "setPanelDesign", "setAccent", "setLabel",
                     "setCarryHandle", "setInsertHint", "setShowInsertHint", "setZoom", "zoomBy",
                     "setAutoSpin", "toggleAutoSpin", "animateFold", "resize", "exportPNG", "renderMockupSheet",
                     "toPNG", "toMockupSheet", "panelBasis", "draw"):
            self.assertIn(name, self.src, "fold-pbr.js missing PDFold API member: %s" % name)
        # exported as window.PDFold.create(canvas) like three-lite.js
        self.assertIn("window.PDFold = wrapped", self.src)
        self.assertIn("wrapped.create = function (canvas)", self.src)

    def test_fold_choreography_windows_honoured(self):
        self.assertIn("(s - hg.fs) / (hg.fe - hg.fs)", self.src)
        self.assertIn("fs: (cur.fold_s != null ? cur.fold_s : 0), fe: (cur.fold_e != null ? cur.fold_e : 1)", self.src)

    def test_pbr_pipeline_markers(self):
        for marker in ("MeshPhysicalMaterial", "MeshStandardMaterial", "PMREMGenerator", "ACESFilmicToneMapping",
                       "ExtrudeGeometry", "ShapeGeometry", "PerspectiveCamera", "DirectionalLight",
                       "HemisphereLight", "ShadowMaterial", "VSMShadowMap", "antialias: true",
                       "preserveDrawingBuffer: true", "Math.min(2, window.devicePixelRatio",
                       "SRGBColorSpace", "toneMapping", "shadowMap.enabled = true"):
            self.assertIn(marker, self.src, "missing PBR marker: %s" % marker)

    def test_board_thickness_and_cut_holes_are_real_geometry(self):
        # Shape holes for windows / handle / lock slits, extruded slab with compensated bevel depth
        self.assertIn("shape.holes.push(path)", self.src)
        self.assertIn("exDepth = Math.max(0.05, tVis - 2 * bt)", self.src)
        self.assertIn("kind !== 'window'", self.src)  # acetate film only on window cutouts
        self.assertNotIn("capGeoO.scale(1, 1, -1)", self.src)  # no negative-scale normal double-flip

    def test_carry_handle_geometry_present(self):
        for marker in ("_carryHandleInfo", "_carryHandleFrame", "_rebuildHandle", "pin_slots", "dual_lock",
                       "extrudeArch", "cross"):
            self.assertIn(marker, self.src)

    def test_graceful_three_lite_fallback_preserved(self):
        self.assertIn("window.PDFoldLite = LITE", self.src)
        self.assertIn(".catch(function (err)", self.src)
        self.assertIn("three-lite fallback", self.src)
        self.assertIn("supported()", self.src)
        self.assertIn("webgl2", self.src)
        # three-lite.js stays untouched & still the synchronous base renderer
        lite = _read(THREE_LITE)
        self.assertIn("window.PDFold = {", lite)
        self.assertIn("getContext('2d')", lite)

    def test_opening_side_camera_orientation(self):
        # opening / front face detection + Front/Iso presets anchored to it
        for marker in ("_computeOpenYaw", "_presetAngles", "openYaw", "this.yaw += (this.openYaw - prevOpen)",
                       "priOf", "base + 0.62", "return { yaw: base, pitch: 0.10 }", "base + Math.PI"):
            self.assertIn(marker, self.src, "missing opening-side orientation marker: %s" % marker)

    def test_subtle_3d_proof_mark_only_on_blank_stock(self):
        self.assertIn("function drawProofMark", self.src)
        self.assertIn("rgba(92,62,34,0.085)", self.src)   # ~0.06 visible contrast tone-on-tone
        self.assertIn("fillText('ParcelDie'", self.src)
        self.assertIn("Math.PI / 6", self.src)             # diagonal repeating
        # blank stock uses map (with mark); custom artwork switches to the clean map
        self.assertIn("(this.artwork && this.artwork.img) ? ft.mapClean : ft.map", self.src)
        # proof mark only lives inside fiberTextures/drawFiber — panel-text composite maps never get it
        self.assertEqual(self.src.count("drawProofMark("), 2)

    def test_export_and_mockup_sheet_paths_stay_clean_of_2d_watermark(self):
        # 3D PNG export + mockup sheet carry only the subtle stock proof mark, never the 2D overlay
        self.assertNotIn("PARCELDIE PREVIEW", self.src)
        self.assertNotIn("data-layer", self.src)


class WatermarkPreservationTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()
        self.doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", mode="inner", board="eflute", bleed=3)

    def test_2d_live_svg_watermark_untouched(self):
        js = _read(GENERATOR_JS)
        self.assertIn("text: 'PARCELDIE PREVIEW'", js)
        self.assertIn("opacity: 0.10", js)
        self.assertIn("data-layer", js)

    def test_free_2d_preview_png_still_watermarked(self):
        r = self.c.get("/api/preview/mailer-box.png?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("X-ParcelDie-Preview"), "watermarked-low-res")
        self.assertIn(b"PARCELDIE PREVIEW", r.data)

    def test_paid_exports_have_zero_watermark(self):
        svg = ex.to_svg(self.doc).decode("utf-8")
        self.assertNotIn("PARCELDIE PREVIEW", svg)
        pdf = ex.to_pdf(self.doc)
        self.assertNotIn(b"PARCELDIE PREVIEW", pdf)
        ai = ex.to_ai(self.doc)
        self.assertNotIn(b"PARCELDIE PREVIEW", ai)
        dxf = ex.to_dxf(self.doc).decode("ascii", "ignore")
        self.assertNotIn("PARCELDIE PREVIEW", dxf)


class PBRThumbnailTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_all_101_structure_webp_thumbnails_valid(self):
        from PIL import Image
        missing = [s for s in pop.ALL_ORDER if not os.path.exists(os.path.join(THUMBS_PBR, s + ".webp"))]
        self.assertEqual(missing, [], "missing PBR structure thumbnails")
        for slug in pop.ALL_ORDER:
            p = os.path.join(THUMBS_PBR, slug + ".webp")
            self.assertTrue(_webp_ok(p), slug)
            self.assertGreaterEqual(os.path.getsize(p), 2600, "%s looks blank" % slug)
        # Top-24 Best Sellers are all baked & are 720×540 (360×270 @2x)
        for slug in pop.TOP24:
            with Image.open(os.path.join(THUMBS_PBR, slug + ".webp")) as im:
                self.assertEqual(im.size, (720, 540), slug)

    def test_all_100_preset_webp_thumbnails_valid(self):
        missing = [p["slug"] for p in cp.PRESETS if not os.path.exists(os.path.join(THUMBS_PBR, "p", p["slug"] + ".webp"))]
        self.assertEqual(missing, [], "missing PBR preset thumbnails")
        for p in cp.PRESETS:
            path = os.path.join(THUMBS_PBR, "p", p["slug"] + ".webp")
            self.assertTrue(_webp_ok(path), p["slug"])
            self.assertGreaterEqual(os.path.getsize(path), 2600, "%s looks blank" % p["slug"])

    def test_catalog_home_ko_and_picker_prefer_pbr_webp(self):
        # 2026-12-26: public catalog = 12 visible structures (2D dieline SVG + PBR WebP per card)
        vis = [x["slug"] for x in A._structures_public()]
        html = self.c.get("/dielines").data.decode()
        for slug in vis:
            self.assertIn('src="/static/thumbs_pbr/%s.webp"' % slug, html)
            self.assertIn('src="/thumb2d/%s.svg"' % slug, html)
            self.assertNotIn('data-src-3d="/thumb3d/%s.svg"' % slug, html)
        self.assertIn('class="struct-thumb is-split"', html)
        # 3D Grid layout: PBR-only cards
        html3 = self.c.get("/dielines?layout=3d").data.decode()
        self.assertEqual(len(re.findall(r'src="/static/thumbs_pbr/[^"]+\.webp"', html3)), len(vis))
        self.assertNotIn('class="thumb-2d"', html3)
        # home Best-8 showcase
        home = self.c.get("/").data.decode()
        for slug in vis[:8]:
            self.assertIn('src="/static/thumbs_pbr/%s.webp"' % slug, home)
        # /ko hero + showcase
        ko = self.c.get("/ko").data.decode()
        for slug in ("mailer-box", "tuck-end-carton", "flip-top-box", "rsc-shipping-box", "straight-tuck-end", "pillow-box"):
            self.assertIn('src="/static/thumbs_pbr/%s.webp"' % slug, ko)
        # generator structure picker (public structures only) + sidebar trigger
        gen = self.c.get("/dieline/mailer-box").data.decode()
        self.assertIn('id="structureTriggerThumb" src="/static/thumbs_pbr/mailer-box.webp"', gen)
        picker_imgs = re.findall(r'<span class="sp-thumb"><img src="/static/thumbs_pbr/([^"]+)\.webp"', gen)
        self.assertEqual(picker_imgs, vis)

    def test_preset_templates_view_prefers_preset_pbr_webp(self):
        html = self.c.get("/dielines?view=templates").data.decode()
        for p in A.VISIBLE_PRESETS[:24]:
            self.assertIn('src="/static/thumbs_pbr/p/%s.webp"' % p["slug"], html)
            self.assertIn('src="/thumb2d/p/%s.svg"' % p["slug"], html)

    def test_svg_fallback_when_pbr_thumb_missing(self):
        empty = tempfile.mkdtemp(prefix="no-pbr-")
        old = A.THUMB_PBR_DIR
        try:
            A.THUMB_PBR_DIR = empty
            pub = A._structures_public()
            self.assertTrue(all(s["thumb_pbr"] is None for s in pub))
            self.assertEqual(A.pbr_thumb("mailer-box"), "/thumb3d/mailer-box.svg")
            html = self.c.get("/dielines").data.decode()
            self.assertIn('src="/thumb3d/mailer-box.svg"', html)
            self.assertIn('data-src-3d="/thumb3d/mailer-box.svg"', html)
            self.assertNotIn("/static/thumbs_pbr/mailer-box.webp", html)
            ko = self.c.get("/ko").data.decode()
            self.assertIn('src="/thumb3d/mailer-box.svg"', ko)
        finally:
            A.THUMB_PBR_DIR = old

    def test_every_catalog_img_url_resolves_200(self):
        pages = ["/dielines", "/dielines?view=all", "/dielines?view=templates", "/dielines?layout=3d", "/", "/ko", "/dieline/gable-box"]
        seen = set()
        for page in pages:
            html = self.c.get(page).data.decode()
            for url in re.findall(r'<img[^>]+src="(/[^"]+)"', html):
                if url in seen:
                    continue
                seen.add(url)
                r = self.c.get(url)
                self.assertEqual(r.status_code, 200, "%s -> %s" % (page, url))
                if url.endswith(".webp"):
                    self.assertEqual(r.mimetype, "image/webp", url)

    def test_thumb2d_routes(self):
        for slug in ("mailer-box", "gable-box", "long-carry-mailer", "pillow-box"):
            r = self.c.get("/thumb2d/%s.svg" % slug)
            self.assertEqual(r.status_code, 200, slug)
            self.assertEqual(r.mimetype, "image/svg+xml")
            body = r.data.decode()
            self.assertTrue(body.startswith("<svg"))
            self.assertIn("#e11d48", body.lower())   # cut lines
            self.assertIn("2D DIELINE", body)
        self.assertEqual(self.c.get("/thumb2d/nope.svg").status_code, 404)
        for p in cp.PRESETS[:10]:
            r = self.c.get("/thumb2d/p/%s.svg" % p["slug"])
            self.assertEqual(r.status_code, 200, p["slug"])
        self.assertEqual(self.c.get("/thumb2d/p/nope.svg").status_code, 404)
        # legacy combined 2D+3D SVG + 3D-only SVG routes stay alive as fallbacks
        self.assertEqual(self.c.get("/thumb/mailer-box.svg").status_code, 200)
        self.assertEqual(self.c.get("/thumb3d/mailer-box.svg").status_code, 200)

    def test_catalog_js_and_css_support_split_card(self):
        js = _read(os.path.join(ROOT, "static", "js", "catalog.js"))
        self.assertIn("classList.toggle('is-split'", js)
        css = _read(os.path.join(ROOT, "static", "css", "app.css"))
        self.assertIn(".struct-thumb.is-split", css)
        self.assertIn(".struct-thumb .thumb-2d", css)
        self.assertIn("flex: 0 0 43%", css)

    def test_bake_script_is_committed(self):
        script = os.path.join(ROOT, "scripts", "render_thumbs_pbr.py")
        self.assertTrue(os.path.exists(script))
        src = _read(script)
        self.assertIn("three-lite.js", src)
        self.assertIn("fold-pbr.js", src)
        self.assertIn("720", src)
        self.assertIn("WEBP", src)


if __name__ == "__main__":
    unittest.main()
