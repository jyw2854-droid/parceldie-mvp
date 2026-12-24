"""3D realism upgrade (2026-12-24): snap-in plastic carry handle option, board thickness meta.

Covers the optional snap-in plastic carry handle (`carry_handle`: none / white / black / clear) on
top-slot structures (long-carry-mailer, gable-box, suitcase-box): defaults, signature stability when
none, die-cut holes untouched, model anchor following custom handle_w/h/x/y, side-oval clearing,
API round trip and the renderer / selector hooks.
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-realism-test-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "test-realism.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "patandmat2854@gmail.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402

APP = A.app
APP.config["TESTING"] = True


def build(slug, **opts):
    d0 = g.STRUCTURES[slug]["default"]
    return g.build_dieline(slug, d0["L"], d0["W"], d0["H"], units="mm", mode="inner",
                           board=g.STRUCTURES[slug]["board"], bleed=3.0, options=opts)


class CarryHandleOptionTests(unittest.TestCase):
    def test_defaults_and_allowed_values(self):
        for slug in ("long-carry-mailer", "gable-box", "suitcase-box"):
            with self.subTest(slug=slug):
                spec = g.structure_options(slug)["carry_handle"]
                self.assertEqual(spec["default"], "none")
                self.assertEqual(spec["values"], ["none", "white", "black", "clear"])
                doc = build(slug)
                self.assertEqual(doc["options"]["carry_handle"], "none")
                self.assertNotIn("carryHandle", doc["model"])
        # structures without a top carry slot never take a plastic handle
        self.assertEqual(g.structure_options("mailer-box")["carry_handle"]["values"], ["none"])
        doc = build("mailer-box", carry_handle="white")
        self.assertEqual(doc["options"]["carry_handle"], "none")
        self.assertNotIn("carryHandle", doc["model"])

    def test_signature_and_diecut_unchanged_when_none(self):
        a = build("long-carry-mailer")
        b = build("long-carry-mailer", carry_handle="none")
        self.assertEqual(a["signature"], b["signature"])
        w = build("long-carry-mailer", carry_handle="white")
        self.assertNotEqual(a["signature"], w["signature"])
        # the plastic handle is a 3D accessory only: cut holes / cut lines stay identical
        self.assertEqual(a["layers"]["holes"], w["layers"]["holes"])
        self.assertEqual(a["layers"]["cut"], w["layers"]["cut"])
        self.assertEqual(a["stats"]["cut_length"], w["stats"]["cut_length"])

    def test_model_anchor_and_side_oval_clears(self):
        for slug in ("long-carry-mailer", "gable-box", "suitcase-box"):
            with self.subTest(slug=slug):
                for style in ("white", "black", "clear"):
                    doc = build(slug, carry_handle=style)
                    ch = doc["model"]["carryHandle"]
                    self.assertEqual(ch["style"], style)
                    handle_faces = [h["face"] for h in doc["layers"]["holes"] if h.get("kind") == "handle"]
                    if slug == "long-carry-mailer":
                        # 5-panel CAD: feet anchor in the inner-lid pin slots, strap exits the outer-lid dog-bone
                        self.assertEqual(ch["face"], "inner_lid")
                        self.assertEqual(ch.get("mount"), "pin_slots")
                        self.assertEqual(ch.get("exit_face"), "lid")
                        self.assertIn("lid", handle_faces)
                    else:
                        self.assertIn(ch["face"], handle_faces)
                    self.assertGreater(ch["w"], 10)
                    self.assertGreater(ch["h"], 4)
                spec = g.structure_options(slug)["handle_style"]["values"]
                if "side_oval" in spec:
                    d2 = build(slug, carry_handle="white", handle_style="side_oval")
                    self.assertEqual(d2["options"]["carry_handle"], "none")
                    self.assertNotIn("carryHandle", d2["model"])

    def test_anchor_follows_custom_cutout_size_and_offset(self):
        d0 = build("long-carry-mailer", carry_handle="white")
        d1 = build("long-carry-mailer", carry_handle="white", handle_w=90, handle_h=16, handle_x=40, handle_y=5)
        c0, c1 = d0["model"]["carryHandle"], d1["model"]["carryHandle"]
        hc = d1["cutouts"]["handle"]
        self.assertAlmostEqual(hc["w"], 90.0, delta=0.6)
        self.assertAlmostEqual(hc["h"], 16.0, delta=0.6)
        # the outer-lid euro exit cutout AND the inner-lid pin slots follow the offset together
        self.assertAlmostEqual(c1["exit_w"], 90.0, delta=0.6)
        self.assertAlmostEqual(c1["exit_h"], 16.0, delta=0.6)
        self.assertAlmostEqual(c1["exit_cx"] - c0["exit_cx"], 40.0, delta=0.6)
        self.assertAlmostEqual(c1["exit_cy"] - c0["exit_cy"], 5.0, delta=0.6)
        self.assertAlmostEqual(c1["cx"] - c0["cx"], 40.0, delta=0.6)
        self.assertAlmostEqual(c1["cy"] - c0["cy"], 5.0, delta=0.6)
        self.assertAlmostEqual(c1["span"], c0["span"], delta=0.01)   # pin slot spacing stays the CAD value

    def test_exports_and_api_roundtrip(self):
        d = build("long-carry-mailer", carry_handle="clear")
        pdf = ex.to_pdf(d)
        self.assertTrue(pdf.startswith(b"%PDF-"))
        self.assertTrue(ex.to_preview_png(d).startswith(b"\x89PNG"))
        svg = ex.to_svg(d).decode("utf-8")
        self.assertIn("<svg", svg)
        c = APP.test_client()
        r = c.get("/api/dieline/long-carry-mailer?L=300&W=110&H=80&units=mm&mode=inner&board=bflute&bleed=3&carry_handle=white")
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertEqual(j["options"]["carry_handle"], "white")
        self.assertEqual(j["model"]["carryHandle"]["style"], "white")
        # invalid value is rejected cleanly (same bad_option handling as every other option)
        r2 = c.get("/api/dieline/long-carry-mailer?L=300&W=110&H=80&units=mm&mode=inner&board=bflute&bleed=3&carry_handle=pink")
        self.assertEqual(r2.status_code, 400)
        self.assertFalse(r2.get_json()["ok"])

    def test_board_thickness_metadata_for_flutes(self):
        expects = {"fc350": (0.5, "folding"), "eflute": (1.5, "corrugated"), "bflute": (3.0, "corrugated"),
                   "cflute": (4.0, "corrugated"), "bcflute": (6.0, "corrugated")}
        for key, (tv, fam) in expects.items():
            with self.subTest(board=key):
                m = g.STRUCTURES["long-carry-mailer"]["default"]
                doc = g.build_dieline("long-carry-mailer", m["L"], m["W"], m["H"], board=key)
                self.assertAlmostEqual(doc["board"]["t"], tv, places=2)
                self.assertEqual(doc["board"]["family"], fam)

    def test_ui_and_renderer_hooks(self):
        html = APP.test_client().get("/dieline/long-carry-mailer").data.decode()
        self.assertIn('id="optCarryHandle"', html)
        self.assertIn('id="optFieldCarryHandle"', html)
        for val in ("none", "white", "black", "clear"):
            self.assertIn('<option value="%s">' % val, html)
        js = APP.test_client().get("/static/js/three-lite.js").data.decode()
        for token in ("_drawCarryHandle", "_drawSlabEdges", "_drawCreaseShade", "setCarryHandle", "setBoard",
                      "carryHandle", "_carryHandleFrame", "flute"):
            self.assertIn(token, js)
        gen = APP.test_client().get("/static/js/generator.js").data.decode()
        self.assertIn("'carry_handle'", gen)
        self.assertIn("optCarryHandle", gen)
        self.assertIn("foldView.setCarryHandle", gen)


if __name__ == "__main__":
    unittest.main()
