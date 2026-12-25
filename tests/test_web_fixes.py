"""Regression tests for the 2026-12-23 mobile / iOS Safari / load-speed fixes.

Covers:
  * the first dieline document is embedded in the generator HTML (no /api/dieline round trip)
  * shareable URLs never break the page (bad board key, ?t= custom thickness, bad unit/mode/bleed/L)
  * static assets carry a content version and a long cache lifetime
"""
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-webfix-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402

APP = A.app
APP.config["TESTING"] = True


def page_data(html: str) -> dict:
    m = re.search(r'<script id="pageData" type="application/json">(.*?)</script>', html, re.S)
    assert m, "pageData block missing"
    return json.loads(m.group(1))


class InitialDocumentTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_generator_embeds_initial_doc_for_every_structure(self):
        for slug in g.STRUCTURE_ORDER:
            r = self.c.get("/dieline/%s" % slug)
            self.assertEqual(r.status_code, 200, slug)
            pd = page_data(r.data.decode())
            doc = pd.get("doc")
            self.assertIsInstance(doc, dict, slug)
            self.assertIn("sheet", doc, slug)
            self.assertIn("layers", doc, slug)
            self.assertIn("model", doc, slug)
            self.assertTrue(doc["layers"]["cut"] or doc["layers"]["fold"], slug)

    def test_embedded_doc_matches_api(self):
        r = self.c.get("/dieline/mailer-box?L=260&W=180&H=60&mode=outer&board=bflute&bleed=5")
        doc = page_data(r.data.decode())["doc"]
        api = self.c.get("/api/dieline/mailer-box?L=260&W=180&H=60&units=mm&mode=outer&board=bflute&bleed=5").get_json()
        self.assertEqual(doc["signature"], api["signature"])
        self.assertEqual(doc["stats"], api["stats"])

    def test_seo_size_page_embeds_doc(self):
        r = self.c.get("/dieline/mailer-box/200x150x50mm")
        self.assertEqual(r.status_code, 200)
        pd = page_data(r.data.decode())
        self.assertEqual(pd["pre"]["L"], "200")
        self.assertIsNotNone(pd["doc"])
        self.assertEqual(pd["doc"]["dims"]["inner"]["L"], 200.0)


class ShareableUrlSanitisingTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def _pre_doc(self, qs):
        r = self.c.get("/dieline/mailer-box" + qs)
        self.assertEqual(r.status_code, 200, qs)
        pd = page_data(r.data.decode())
        return pd["pre"], pd["doc"]

    def test_bad_board_key_falls_back_to_structure_default(self):
        pre, doc = self._pre_doc("?board=bogus")
        self.assertEqual(pre["board"], "eflute")
        self.assertIsNotNone(doc, "a bad board key must not blank the generator")

    def test_custom_thickness_is_restored_from_url(self):
        pre, doc = self._pre_doc("?t=2.5")
        self.assertEqual(pre["board"], "custom")
        self.assertEqual(pre["t"], "2.5")
        self.assertIsNotNone(doc)
        self.assertAlmostEqual(doc["params"]["t"], 2.5, places=3)
        # FEFCO 0427 mailer: outer L grows by 2·s_side = 2(2t + 2.5t) = 9t = 22.5 mm
        self.assertAlmostEqual(doc["dims"]["outer"]["L"] - doc["dims"]["inner"]["L"], 22.5, places=2)
        self.assertAlmostEqual(doc["dims"]["outer"]["W"] - doc["dims"]["inner"]["W"], 5.0, places=2)

    def test_out_of_range_custom_thickness_is_ignored(self):
        pre, doc = self._pre_doc("?t=99")
        self.assertEqual(pre["board"], "eflute")
        self.assertNotIn("t", pre)
        self.assertIsNotNone(doc)

    def test_bad_units_mode_bleed_dimensions_fall_back(self):
        pre, doc = self._pre_doc("?units=inch&mode=sideways&bleed=abc&L=0&W=-5&H=nope")
        self.assertEqual(pre["units"], "mm")
        self.assertEqual(pre["mode"], "inner")
        self.assertEqual(pre["bleed"], "3")
        self.assertEqual(tuple(float(v) for v in (pre["L"], pre["W"], pre["H"])), (200.0, 150.0, 50.0))
        self.assertIsNotNone(doc)

    def test_valid_options_in_url_are_embedded(self):
        _pre, doc = self._pre_doc("?window_style=rect&tear_strip=on")
        self.assertIsNotNone(doc)
        self.assertTrue(len(doc["layers"].get("perf", [])) > 0, "tear strip perf line should be in the embedded doc")
        _pre2, plain = self._pre_doc("")
        self.assertNotEqual(doc["signature"], plain["signature"])
        self.assertEqual(len(plain["layers"].get("perf", [])), 0)

    def test_unknown_option_is_dropped_not_fatal(self):
        pre, doc = self._pre_doc("?window_style=banana")
        self.assertIsNotNone(doc)

    def test_too_small_box_renders_page_without_doc_and_api_still_validates(self):
        r = self.c.get("/dieline/mailer-box?L=1&W=1&H=1")
        self.assertEqual(r.status_code, 200)
        pd = page_data(r.data.decode())
        self.assertIsNone(pd["doc"])
        api = self.c.get("/api/dieline/mailer-box?L=1&W=1&H=1&units=mm&mode=inner&board=eflute&bleed=3")
        self.assertEqual(api.status_code, 400)
        self.assertFalse(api.get_json()["ok"])


class StaticAssetTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_assets_are_versioned_in_pages(self):
        html = self.c.get("/dieline/mailer-box").data.decode()
        self.assertRegex(html, r'/static/css/app\.css\?v=[0-9a-f]{8}')
        self.assertRegex(html, r'/static/js/main\.js\?v=[0-9a-f]{8}')
        self.assertRegex(html, r'/static/js/generator\.js\?v=[0-9a-f]{8}')
        self.assertRegex(html, r'/static/js/three-lite\.js\?v=[0-9a-f]{8}')
        home = self.c.get("/").data.decode()
        # 2026-12-25 DIM savings wedge pivot: the home hero calculator is wedge.js (versioned),
        # while the full /dim-weight-calculator page still loads the versioned classic calculator.
        self.assertRegex(home, r'/static/js/wedge\.js\?v=[0-9a-f]{8}')
        calc = self.c.get("/dim-weight-calculator").data.decode()
        self.assertRegex(calc, r'/static/js/calculator\.js\?v=[0-9a-f]{8}')

    def test_static_responses_are_cacheable(self):
        r = self.c.get("/static/js/generator.js?v=%s" % A.ASSET_V)
        self.assertEqual(r.status_code, 200)
        cc = r.headers.get("Cache-Control", "")
        m = re.search(r"max-age=(\d+)", cc)
        self.assertIsNotNone(m, cc)
        self.assertGreaterEqual(int(m.group(1)), 7 * 24 * 3600 - 1)

    def test_mobile_css_rules_present(self):
        css = self.c.get("/static/css/app.css").data.decode()
        self.assertIn(".gen-stage { order: -1; }", css)
        self.assertIn("font-size: 16px;", css)
        self.assertIn(".svg-loading", css)


class OrbitUxTests(unittest.TestCase):
    """2026-12-23: one-thumb mobile 3D controls (inertia, auto-spin, big touch targets)."""

    def setUp(self):
        self.c = APP.test_client()
        self.html = self.c.get("/dieline/mailer-box").data.decode()
        self.js = self.c.get("/static/js/three-lite.js").data.decode()
        self.gen = self.c.get("/static/js/generator.js").data.decode()
        self.css = self.c.get("/static/css/app.css").data.decode()

    def test_auto_spin_button_and_keyboard_canvas_markup(self):
        self.assertIn('id="autoSpinBtn"', self.html)
        self.assertIn('aria-pressed="false"', self.html)
        self.assertRegex(self.html, r'<canvas id="fold3d" tabindex="0"')
        for cam in ("iso", "front", "back", "top", "side", "reset"):
            self.assertIn('data-cam="%s"' % cam, self.html)
        for fold in ("0", "50", "100"):
            self.assertIn('data-fold="%s"' % fold, self.html)

    def test_three_lite_has_natural_orbit_inertia_and_autospin(self):
        self.assertIn("var dYaw = -dx * s.yaw;", self.js)
        self.assertIn("var dPitch = dy * s.pitch;", self.js)
        self.assertIn("FoldView.prototype._orbitSensitivity", self.js)
        self.assertIn("FoldView.prototype._requestDraw", self.js)
        self.assertIn("FoldView.prototype.setAutoSpin", self.js)
        self.assertIn("FoldView.prototype.toggleAutoSpin", self.js)
        self.assertIn("FoldView.prototype.animateFold", self.js)
        self.assertIn("INERTIA_TAU", self.js)
        self.assertIn("PITCH_MAX = 1.52", self.js)

    def test_generator_wires_auto_spin_and_fold_highlight(self):
        self.assertIn("els.autoSpinBtn.addEventListener('click', function () { foldView.toggleAutoSpin(); })", self.gen)
        self.assertIn("foldView.onAutoSpinChange", self.gen)
        self.assertIn("foldView.animateFold(state.fold, 200)", self.gen)
        self.assertIn("ResizeObserver", self.gen)

    def test_mobile_3d_css_one_hand_controls(self):
        self.assertIn(".fold-actions button { flex: 1 1 0; min-height: 44px;", self.css)
        self.assertIn(".cam-presets .cam-btn { flex: 1 1 auto; min-height: 44px;", self.css)
        self.assertIn(".cam-bar { order: 3;", self.css)
        self.assertIn(".fold-bar { order: 2;", self.css)
        self.assertIn("#fold3d { order: 1;", self.css)
        self.assertIn("touch-action: none;", self.css)


if __name__ == "__main__":
    unittest.main()
    unittest.main()
