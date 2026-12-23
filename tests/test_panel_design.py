"""Static / contract tests for the per-panel custom editor + outside/inside finish (2026-12-23).

Guards:
  * the generator page exposes the finish groups, panel editor controls, Full Sheet tab and the
    free Save 3D PNG button
  * every one of the 12 structures has a panel-name map whose face IDs really exist in the
    geometry model (so the chips never point at imaginary faces)
  * three-lite.js keeps the outside/inside detection, gloss lighting, upright design basis,
    panel texture mapping and the PNG mockup exporter
  * mobile CSS keeps 16px inputs and 40px+ touch targets for the new controls
"""
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dieline import geometry as g  # noqa: E402

# Expected editable faces per structure (face IDs from geometry.py)
EXPECTED = {
    "mailer-box": ["base", "back", "lid", "front", "wl_outer", "wr_outer"],
    "rsc-shipping-box": ["p1", "p2", "p3", "p4", "tf1", "tf2", "tf3", "tf4", "bf1", "bf2", "bf3", "bf4"],
    "tuck-end-carton": ["front", "side_l", "back", "side_r", "top_closure", "bot_closure"],
    "straight-tuck-end": ["front", "side_l", "back", "side_r", "top_closure", "bot_closure"],
    "sleeve-box": ["bottom", "side_a", "top", "side_b"],
    "two-piece-box": ["b_base", "b_front", "b_back", "b_left", "b_right",
                      "l_base", "l_front", "l_back", "l_left", "l_right"],
    "auto-lock-bottom": ["front", "side_l", "back", "side_r", "top_closure", "bot_back", "bot_front"],
    "snap-lock-bottom": ["front", "side_l", "back", "side_r", "top_closure",
                         "bot_side_side_l", "bot_side_side_r", "bot_back", "bot_front"],
    "gable-box": ["front", "side_l", "back", "side_r", "roof_front", "roof_back",
                  "handle_front", "handle_back", "gable_end_side_l", "gable_end_side_r",
                  "bot_side_side_l", "bot_side_side_r", "bot_back", "bot_front"],
    "display-tray": ["base", "back", "front", "left", "right"],
    "hexagon-box": ["b_base"] + ["b_wall%d" % i for i in range(6)] + ["l_base"] + ["l_wall%d" % i for i in range(6)],
    "pillow-box": ["front", "back"],
}


class PanelDesignMarkupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as A
        cls.A = A
        cls.c = A.app.test_client()
        cls.html = cls.c.get("/dieline/mailer-box").data.decode()
        cls.js = cls.c.get("/static/js/three-lite.js").data.decode()
        cls.gen = cls.c.get("/static/js/generator.js").data.decode()
        cls.css = cls.c.get("/static/css/app.css").data.decode()

    def test_finish_controls_present(self):
        for needle in ('id="finishGroup"', 'id="outerFinishRow"', 'id="innerFinishRow"',
                       'id="outerColor"', 'id="innerColor"', 'id="glossSeg"',
                       'data-side="outer" data-material="kraft"', 'data-side="outer" data-material="white"',
                       'data-side="outer" data-material="charcoal"',
                       'data-side="inner" data-finish="kraft"', 'data-side="inner" data-finish="white"'):
            self.assertIn(needle, self.html)
        self.assertIn("Matte Black", self.html)
        self.assertIn(">Matte</button>", self.html)
        self.assertIn(">Gloss</button>", self.html)
        # the old single-material swatch group is replaced
        self.assertNotIn("Print tint", self.html)

    def test_panel_editor_controls_present(self):
        for needle in ('id="designModeSeg"', 'data-designmode="panel"', 'data-designmode="full"',
                       'id="panelEditor"', 'id="fullSheetPanel"', 'id="editSideSeg"',
                       'id="panelChips"', 'id="panelEditHead"', 'id="ppBgCustom"', 'id="ppBgColor"',
                       'id="ppBgSwatches"', 'id="ppText1"', 'id="ppText2"', 'id="ppTextColor"',
                       'id="ppBold"', 'id="ppTextSize"', 'id="ppAlignSeg"', 'data-align="left"',
                       'data-align="center"', 'data-align="right"', 'id="ppLogoUpload"',
                       'id="ppLogoScale"', 'id="ppLogoX"', 'id="ppLogoY"', 'id="ppLogoRot"',
                       'id="ppLogoReset"', 'id="ppLogoRemove"', 'id="ppResetPanel"'):
            self.assertIn(needle, self.html)
        self.assertIn('maxlength="40"', self.html)
        # Full Sheet artwork controls still exist and the local-only note is outside the tab panels
        for needle in ('id="artworkUpload"', 'id="artModeSeg"', 'id="artControls"', 'id="artOpacity"',
                       'id="artScale"', 'id="artOffX"', 'id="artOffY"', 'id="artFit"', 'id="artFlip"',
                       'id="artClear"'):
            self.assertIn(needle, self.html)
        note_pos = self.html.index("never leaves your device")
        self.assertGreater(note_pos, self.html.index('id="fullSheetPanel"'))

    def test_save_3d_png_button_near_viewer_controls(self):
        self.assertIn('id="save3dPng"', self.html)
        self.assertIn("Save 3D PNG", self.html)
        cam_bar = self.html[self.html.index('class="zoom-group"'):self.html.index("</div>", self.html.index('class="zoom-group"'))]
        self.assertIn('id="save3dPng"', cam_bar)

    def test_panel_names_cover_all_12_structures_with_real_face_ids(self):
        for slug, faces in EXPECTED.items():
            self.assertIn("'%s': {" % slug, self.gen, "generator.js is missing the panel map for %s" % slug)
            doc = g.build_dieline(slug, 100, 60, 40)
            if doc["model"]["type"] == "rig":
                model_ids = {f["id"] for f in doc["model"]["faces"]}
                for fid in faces:
                    self.assertIn(fid, model_ids, "%s: unknown face id %s" % (slug, fid))
            else:
                labels = {f["id"] for f in doc["face_labels"]}
                for fid in faces:
                    self.assertIn(fid, labels, "%s: unknown pillow label %s" % (slug, fid))
            block_start = self.gen.index("'%s': {" % slug)
            block = self.gen[block_start:self.gen.index("}", block_start)]
            for fid in faces:
                self.assertRegex(block, r"\b%s:\s*'" % re.escape(fid), "%s: panel map missing %s" % (slug, fid))

    def test_three_lite_finish_gloss_and_export_features(self):
        js = self.js
        for needle in ("FoldView.prototype.setFinish", "FoldView.prototype.setPanelDesign",
                       "FoldView.prototype._buildPanelBasis", "FoldView.prototype._drawPanelTexture",
                       "FoldView.prototype._drawPillowTexture", "FoldView.prototype.exportPNG",
                       "this.outerColor", "this.innerColor", "this.gloss", "panelBasis",
                       "faceOuterSign", "destination-over", "toBlob"):
            self.assertIn(needle, js)
        # existing orientation / nudge / sorting safety lines untouched
        with open(os.path.join(ROOT, "dieline", "geometry.py"), encoding="utf-8") as fh:
            self.assertIn("_TUBE_STRUCTURES", fh.read())
        self.assertIn("FoldView.prototype._sortDrawList", js)
        self.assertIn("f.nudge", js)
        self.assertIn("sideKey", js)

    def test_generator_wires_panel_editor_and_save_png(self):
        for needle in ("function buildPanelDefs", "function panelTexture", "function renderPanels2D",
                       "function selectFace", "function syncDesignTo3D", "function setDesignMode",
                       "function setFinishColor", "function bindPanelEditor", "function saveMockupPng",
                       "data-face-id", "data-panel-tex", "image`", "ppLogoUpload", "exportPNG",
                       "state.finish", "state.design"):
            if needle == "image`":
                self.assertIn("'image'", self.gen)
            else:
                self.assertIn(needle, self.gen)
        # default: Panel Editor mode; artwork upload switches to Full Sheet
        self.assertIn("setDesignMode('full')", self.gen)
        # 2D preview never mirrors lettering: reflection bases are converted to rotations
        self.assertIn("detM < 0", self.gen)
        # panel defs fall back / hole clipping / hole-aware clip paths
        self.assertIn("clipPath", self.gen)
        self.assertIn("isPrint", self.gen)

    def test_mobile_css_for_new_controls(self):
        css = self.css
        self.assertIn("#ppText1, #ppText2 { font-size: 16px; }", css)
        self.assertIn(".panel-chip { min-height: 42px;", css)
        self.assertIn(".cam-save { min-height: 40px;", css)
        self.assertIn(".swatch { min-height: 40px; }", css)
        self.assertIn('g[data-layer="panels"] path[data-face-id]', css)

    def test_generator_page_serves_with_200(self):
        for slug in g.STRUCTURE_ORDER:
            r = self.c.get("/dieline/" + slug)
            self.assertEqual(r.status_code, 200, slug)
            body = r.data.decode()
            self.assertIn('id="panelChips"', body)
            self.assertIn('id="save3dPng"', body)
            self.assertIn('id="outerFinishRow"', body)


if __name__ == "__main__":
    unittest.main()
