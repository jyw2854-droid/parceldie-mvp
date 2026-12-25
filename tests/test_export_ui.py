"""Static contract tests for the export-bar format badges + AI (Illustrator) export entry (2026-12-24).

Guards:
  * every export-bar button carries an inline SVG / typographic format badge (PNG, share, SVG,
    PDF, AI, DXF) and the AI button exists with the honest "Illustrator-compatible PDF (.ai)" note
  * the pricing page / paywall dialog / generator copy mention AI (PDF-compatible) honestly and
    the free PNG is described as box L×W×H only
  * the CSS defines the badge sizes/colours (incl. #330000 / #FF9A00 for Ai) and mobile sizing
"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)


class ExportUiContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as A
        cls.A = A
        cls.c = A.app.test_client()
        cls.html = cls.c.get("/dieline/mailer-box").data.decode()
        cls.pricing = cls.c.get("/pricing").data.decode()
        cls.index = cls.c.get("/").data.decode()
        cls.css = cls.c.get("/static/css/app.css").data.decode()

    def _button(self, attr):
        m = re.search(r"<button[^>]*%s[^>]*>.*?</button>" % re.escape(attr), self.html, re.S)
        self.assertIsNotNone(m, "button not found: %s" % attr)
        return m.group(0)

    def test_ai_button_present_and_honest(self):
        b = self._button('data-export="ai"')
        self.assertIn('AI (.ai) layered PDF', b)
        self.assertIn('$5 pass', b)
        self.assertIn('Illustrator-compatible layered PDF', b)
        self.assertIn('editable vector CUT / CREASE / GLUE', b)
        self.assertIn('not a native Illustrator binary', b)
        self.assertIn('fmt-badge fmt-ai', b)
        self.assertIn('>Ai<', b)

    def test_every_export_button_has_a_badge(self):
        cases = [
            ('id="btnPreviewPng"', "fmt-png", "<svg"),
            ('id="btnShare3d"', "fmt-share", "<svg"),
            ('data-export="svg"', "fmt-svg", ">SVG<"),
            ('data-export="pdf"', "fmt-pdf", ">PDF<"),
            ('data-export="ai"', "fmt-ai", ">Ai<"),
            ('data-export="dxf"', "fmt-dxf", ">DXF<"),
        ]
        for attr, cls, glyph in cases:
            with self.subTest(attr=attr):
                b = self._button(attr)
                self.assertIn("btn-export", b)
                self.assertIn(cls, b)
                self.assertIn(glyph, b)
                self.assertIn("btn-txt", b)
        # free PNG button tooltip says L×W×H only
        self.assertIn("box L × W × H only", self._button('id="btnPreviewPng"'))

    def test_css_badge_contract(self):
        for needle in (".fmt-badge", ".fmt-png", ".fmt-share", ".fmt-svg", ".fmt-pdf", ".fmt-ai", ".fmt-dxf",
                       "background: #330000", "color: #FF9A00", "border-color: #FF9A00",
                       "background: #4338ca", "background: #b42318", "background: #2f6f73",
                       ".export-actions .btn-txt small", "min-height: 44px"):
            self.assertIn(needle, self.css)
        # mobile: badge shrinks inside the 2-column 390px export grid
        m = re.search(r"@media \(max-width: 640px\) \{.*?\n\}", self.css, re.S)
        self.assertIsNotNone(m)
        # check the mobile block that holds .export-actions .fmt-badge
        idx = self.css.find(".export-actions .fmt-badge")
        self.assertGreater(idx, 0)
        tail = self.css[idx:idx + 400]
        self.assertIn("width: 20px", tail)
        self.assertIn("height: 20px", tail)

    def test_ai_copy_on_pricing_paywall_and_generator(self):
        self.assertIn("Illustrator-compatible layered PDF", self.pricing)
        self.assertIn(".ai", self.pricing)
        self.assertIn("Is the AI file a native Adobe Illustrator file?", self.pricing)
        self.assertIn("not a proprietary native Illustrator CS/CC binary", self.pricing)
        # paywall dialog (base.html) mentions the AI export
        self.assertIn("Illustrator-compatible layered PDF (.ai) — editable CUT / CREASE / GLUE", self.html)
        # generator export copy and compare table mention AI + free PNG L×W×H only
        self.assertIn("Illustrator-compatible layered PDF (.ai)", self.html)
        self.assertIn("Illustrator-compatible layered PDF (.ai) — editable CUT / CREASE / GLUE", self.html)
        self.assertIn("Watermarked PNG preview (box L × W × H only)", self.html)
        self.assertIn("Illustrator-compatible layered PDF", self.index)

    def test_ai_route_wired_in_js(self):
        js = self.c.get("/static/js/generator.js").data.decode()
        self.assertIn("document.querySelectorAll('[data-export]')", js)
        self.assertIn("'/api/export/' + state.slug + '/' + fmt", js)


if __name__ == "__main__":
    unittest.main()
