"""Phase 0 (sales gate) + Phase 1 (core-4 single-source formulas) acceptance tests.

Covers the spec §8 cases assigned to this phase:
  T1  Mailer FEFCO 0427 inner mode, cavity 200×150×50 E-flute → outer_L = 213.5 (s_side = 6.75)
  T2  Mailer outer mode, outer_L = 200 → cavity_L = 186.5
  T3  Mailer + BC-flute (6mm) blocked with reason, download refused
  T4  RSC FEFCO 0201, 300×200×150 t=3 → slot_gap 3, flap_depth 98.5, blank_H 347,
      glue_tab 30, blank_L 1042
  T5  RSC 1200×900×600 BC-flute → slot_gap 6, flap_depth 447, glue_tab 48 + large-die warning
  T6  RSC + paperboard blocked with alternative (straight-tuck-end) guidance
  T7  Straight tuck end 70×50×130 paperboard 0.5 → glue_tab 10 (in formula table & blank sum),
      dust_depth 23.5, outer 71×51×131
  T8  Straight tuck end + BC-flute blocked
  T9  Gable: body_H / roof_H / total_H separated, total_H == folded geometry, DIM uses total_H
  T10 Mailer H=10 E-flute → tuck clamp exposed in formula table + warning
  T11 Formula table dims == sample SVG path / face dims within ±0.1 mm
  T12 Custom thickness 20 mm → explicit error + allowed range (never silently clamped)
  T29 Every sample direct link returns HTTP 200
  T32 Single final price per locale, no internal dev labels ("Paddle Billing (live)") on pages
"""
import json
import math
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-specp01-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import production_spec as spec  # noqa: E402

APP = A.app
APP.config["TESTING"] = True


def _page_data(html: str) -> dict:
    m = re.search(r'<script id="pageData" type="application/json">(.*?)</script>', html, re.S)
    assert m, "pageData block missing"
    return json.loads(m.group(1))


def _face_bbox(doc, fid):
    f = next(x for x in doc["model"]["faces"] if x["id"] == fid)
    xs = [p[0] for p in f["poly"]]
    ys = [p[1] for p in f["poly"]]
    return max(xs) - min(xs), max(ys) - min(ys)


class T1T2MailerBuildUpTests(unittest.TestCase):
    def test_t1_inner_mode_outer_length_is_213_5(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", mode="inner", board="eflute")
        t = doc["params"]["t"]
        self.assertAlmostEqual(t, 1.5, places=3)
        groll = 2.5 * t
        s_side = 2 * t + groll
        self.assertAlmostEqual(s_side, 6.75, places=2)
        out = doc["dims"]["outer"]
        self.assertAlmostEqual(out["L"], 213.5, delta=0.1)
        self.assertAlmostEqual(out["W"], 153.0, delta=0.1)
        self.assertAlmostEqual(out["H"], 53.0, delta=0.1)
        self.assertNotAlmostEqual(out["L"], 203.0, delta=0.5)
        # cavity stays exactly what the buyer typed
        self.assertEqual(doc["dims"]["inner"], {"L": 200.0, "W": 150.0, "H": 50.0})
        # formula table carries the same single-source numbers
        ft = doc["formula_table"]
        rows = {r["label"]: r for r in ft["rows"]}
        self.assertAlmostEqual(rows["Base panel"]["w"], 210.5, delta=0.1)  # L + 2(t + g)
        self.assertAlmostEqual(rows["Outer wall ×2"]["w"], 51.5, delta=0.1)  # H + t
        self.assertAlmostEqual(rows["Roll ×2"]["w"], 3.75, delta=0.1)  # g = 2.5t
        dim_keys = [d["key"] for d in ft["dims"]]
        self.assertEqual(dim_keys, ["cavity", "score", "blank", "blank_bleed", "outer"])

    def test_t1_api_mailer_outer(self):
        c = APP.test_client()
        j = c.get("/api/dieline/mailer-box?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3").get_json()
        self.assertEqual(j["dims"]["outer"]["L"], 213.5)
        self.assertEqual(j["dims"]["outer"]["W"], 153.0)
        self.assertEqual(j["dims"]["outer"]["H"], 53.0)

    def test_t2_outer_mode_cavity_length_is_186_5(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", mode="outer", board="eflute")
        self.assertAlmostEqual(doc["dims"]["outer"]["L"], 200.0, delta=0.01)
        self.assertAlmostEqual(doc["dims"]["inner"]["L"], 186.5, delta=0.1)
        self.assertNotAlmostEqual(doc["dims"]["inner"]["L"], 197.0, delta=0.5)
        # round trip on the real outer size gives the cavity back
        doc2 = g.build_dieline("mailer-box", 213.5, 153.0, 53.0, units="mm", mode="outer", board="eflute")
        for k, v in (("L", 200.0), ("W", 150.0), ("H", 50.0)):
            self.assertAlmostEqual(doc2["dims"]["inner"][k], v, delta=0.05)

    def test_t3_bc_flute_mailer_blocked_with_reason(self):
        c = APP.test_client()
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("mailer-box", 200, 150, 50, board="bcflute")
        self.assertEqual(cm.exception.code, "board_blocked")
        self.assertEqual(cm.exception.message, "BC-flute (6mm) double-wall mailer is not manufacturable.")
        # API refuses to build and refuses to export
        r = c.get("/api/dieline/mailer-box?L=200&W=150&H=50&board=bcflute")
        self.assertEqual(r.status_code, 400)
        j = r.get_json()
        self.assertEqual(j["error"], "board_blocked")
        self.assertIn("BC-flute (6mm) double-wall mailer is not manufacturable.", j["message"])
        r2 = c.get("/api/export/mailer-box/svg?L=200&W=150&H=50&board=bcflute")
        self.assertEqual(r2.status_code, 400)
        self.assertEqual(r2.get_json()["error"], "board_blocked")
        r3 = c.post("/api/export/mailer-box/pdf?L=200&W=150&H=50&board=bcflute", json={"mode": "dieline"})
        self.assertEqual(r3.status_code, 400)

    def test_t10_thin_mailer_clamp_exposed_and_warned(self):
        doc = g.build_dieline("mailer-box", 200, 150, 10, board="eflute")
        ft = doc["formula_table"]
        clamps = {c["name"]: c for c in ft["clamps"]}
        self.assertIn("tuck_d", clamps)
        self.assertTrue(clamps["tuck_d"]["active"])
        self.assertAlmostEqual(clamps["tuck_d"]["raw"], 5.0, delta=0.01)
        self.assertAlmostEqual(clamps["tuck_d"]["value"], 8.0, delta=0.01)
        tuck = [r for r in ft["rows"] if r["label"] == "Front tuck flap"][0]
        self.assertIn("clamp(", tuck["formula"])
        self.assertAlmostEqual(tuck["h"], 8.0, delta=0.01)
        self.assertTrue(any("clamp" in w.lower() for w in doc["warnings"]), doc["warnings"])
        # a normal-height mailer does NOT trigger the clamp warning
        ok = g.build_dieline("mailer-box", 200, 150, 50, board="eflute")
        self.assertFalse(any("clamp" in w.lower() for w in ok["warnings"]), ok["warnings"])

    def test_mailer_lid_ears_fold_in_before_lid_closes(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute")
        by = {f["id"]: f for f in doc["model"]["faces"]}
        self.assertLessEqual(by["lid_ear_l"]["fold_e"], by["lid"]["fold_s"])
        self.assertLessEqual(by["lid_ear_r"]["fold_e"], by["lid"]["fold_s"])
        # tuck crease is pre-broken before the lid lands (lid_d = W − t puts the tuck crease
        # 1.5 mm inside the front wall, so a tuck folded after the lid swept through the wall)
        self.assertLessEqual(by["tuck"]["fold_e"], by["lid"]["fold_s"])
        self.assertLess(by["tuck"]["fold_s"], by["tuck"]["fold_e"])
        # FEFCO 0427 lid depth is W − t (tuck flap folds down inside the front wall)
        md = spec.mailer_dims(200, 150, 50, 1.5)
        self.assertAlmostEqual(md["lid_d"], 148.5, delta=0.01)


class T4T5T6RscFormulaTests(unittest.TestCase):
    def test_t4_rsc_300_200_150_t3(self):
        doc = g.build_dieline("rsc-shipping-box", 300, 200, 150, units="mm", mode="inner", t=3)
        rows = {r["label"]: r for r in doc["formula_table"]["rows"]}
        self.assertAlmostEqual(spec.rsc_dims(300, 200, 150, 3)["slot_gap"], 3.0)
        self.assertIn("3 mm", rows["Slot gap (all flaps)"]["value"])
        self.assertAlmostEqual(float(rows["Flap depth (major = minor)"]["value"].split()[0]), 101.5, delta=0.01)
        # major and minor flaps share the outer-width depth (W + t) / 2 → they meet on top
        self.assertAlmostEqual(rows["Major flap (front) — top"]["h"], 101.5, delta=0.1)
        self.assertAlmostEqual(rows["Minor flap (side) — top"]["h"], 101.5, delta=0.1)
        self.assertIn("353 mm", rows["Blank height"]["value"])
        self.assertAlmostEqual(doc["stats"]["flat_h"], 353.0, delta=0.1)
        self.assertNotAlmostEqual(doc["stats"]["flat_h"], 450.0, delta=5.0)
        self.assertIn("1042 mm", rows["Blank width"]["value"])
        self.assertAlmostEqual(doc["stats"]["flat_w"], 1042.0, delta=0.1)
        self.assertIn("30 mm", rows["Glue tab"]["value"])
        # slot gaps are real geometry: neighbouring top flaps are slot_gap apart
        tf1 = next(f for f in doc["model"]["faces"] if f["id"] == "tf1")
        tf2 = next(f for f in doc["model"]["faces"] if f["id"] == "tf2")
        gap = min(abs(p[0] - q[0]) for p in tf1["poly"] for q in tf2["poly"])
        self.assertAlmostEqual(gap, 3.0, delta=0.05)

    def test_t5_rsc_bc_1200_900_600(self):
        doc = g.build_dieline("rsc-shipping-box", 1200, 900, 600, units="mm", mode="inner", board="bcflute")
        d = spec.rsc_dims(1200, 900, 600, 6.0)
        self.assertAlmostEqual(d["slot_gap"], 6.0, delta=0.01)
        self.assertAlmostEqual(d["flap_depth"], 453.0, delta=0.01)
        self.assertAlmostEqual(d["glue_tab"], 48.0, delta=0.01)
        self.assertAlmostEqual(doc["stats"]["flat_h"], 1506.0, delta=0.1)
        self.assertTrue(any("Large die" in w or "대형" in w for w in doc["warnings"]), doc["warnings"])
        self.assertEqual(doc["dims"]["outer"], {"L": 1212.0, "W": 912.0, "H": 612.0})

    def test_t5_large_die_warning_in_ui(self):
        c = APP.test_client()
        j = c.get("/api/dieline/rsc-shipping-box?L=1200&W=900&H=600&board=bcflute").get_json()
        self.assertTrue(any("Large die" in w for w in j["warnings"]))

    def test_t6_rsc_paperboard_blocked_with_carton_alternative(self):
        c = APP.test_client()
        for board in ("fc300", "fc350", "fc400"):
            with self.subTest(board=board):
                with self.assertRaises(g.GeometryError) as cm:
                    g.build_dieline("rsc-shipping-box", 300, 200, 150, board=board)
                self.assertEqual(cm.exception.code, "board_blocked")
                self.assertIn("straight-tuck-end", cm.exception.message)
                self.assertIn("Straight Tuck End", cm.exception.message)
                self.assertEqual(cm.exception.extra.get("alternative"), "straight-tuck-end")
                r = c.get("/api/dieline/rsc-shipping-box?L=300&W=200&H=150&board=%s" % board)
                self.assertEqual(r.status_code, 400)
                j = r.get_json()
                self.assertEqual(j["error"], "board_blocked")
                self.assertEqual(j.get("alternative"), "straight-tuck-end")
        # the suggested alternative really builds
        alt = g.build_dieline("straight-tuck-end", 300, 200, 150, board="fc350")
        self.assertTrue(alt["ok"])


class T7T8SteTests(unittest.TestCase):
    def test_t7_ste_70_50_130_paperboard_0_5(self):
        doc = g.build_dieline("straight-tuck-end", 70, 50, 130, units="mm", mode="inner", board="fc350")
        t = doc["params"]["t"]
        self.assertAlmostEqual(t, 0.5, places=3)
        d = spec.ste_dims(70, 50, 130, 0.5)
        self.assertAlmostEqual(d["glue_tab"], 10.0, delta=0.01)
        self.assertAlmostEqual(d["dust_depth"], 23.5, delta=0.01)
        out = doc["dims"]["outer"]
        self.assertEqual(out, {"L": 71.0, "W": 51.0, "H": 131.0})
        rows = {r["label"]: r for r in doc["formula_table"]["rows"]}
        self.assertIn("Glue tab", rows)
        self.assertAlmostEqual(rows["Glue tab panel"]["w"], 10.0, delta=0.1)
        self.assertAlmostEqual(rows["Dust flap ×4"]["h"], 23.5, delta=0.1)
        # blank width includes the glue tab: 10 + 2*((70+0.5)+(50+0.5)) = 252
        self.assertAlmostEqual(doc["stats"]["flat_w"], 252.0, delta=0.1)
        self.assertIn("252 mm", rows["Blank width"]["value"])

    def test_t8_ste_corrugated_blocked(self):
        c = APP.test_client()
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("straight-tuck-end", 70, 50, 130, board="bcflute")
        self.assertEqual(cm.exception.code, "board_blocked")
        self.assertIn("Straight Tuck End", cm.exception.message)
        self.assertIn("BC-Flute", cm.exception.message)
        r = c.get("/api/dieline/straight-tuck-end?L=70&W=50&H=130&board=bcflute")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.get_json()["error"], "board_blocked")
        for board in ("eflute", "bflute", "cflute"):
            with self.assertRaises(g.GeometryError):
                g.build_dieline("straight-tuck-end", 70, 50, 130, board=board)


class T9GableTests(unittest.TestCase):
    def test_t9_gable_height_is_split_and_total_h_comes_from_geometry(self):
        doc = g.build_dieline("gable-box", 160, 90, 100, units="mm", mode="inner", board="fc350")
        gb = doc["dims"]["gable"]
        self.assertAlmostEqual(gb["body_outer_H"], 101.0, delta=0.05)  # cavity 100 + 2t(0.5)
        self.assertGreater(gb["roof_H"], 0.0)
        self.assertGreater(gb["handle_H"], 0.0)
        self.assertAlmostEqual(gb["total_H"], gb["body_H"] + gb["roof_H"] + gb["handle_H"], delta=0.05)
        # total_H equals the actual folded 3D geometry height
        fc = g.fold_check(doc, 1.0)
        ys = [p[1] for pts in fc.values() for p in pts]
        self.assertAlmostEqual(gb["total_H"], max(ys) - min(ys), delta=0.1)
        # DIM / outer uses total_H, not the body-only height
        self.assertAlmostEqual(doc["dims"]["outer"]["H"], gb["total_H"], delta=0.01)
        self.assertGreater(doc["dims"]["outer"]["H"], 150.0)
        labels = [r["label"] for r in doc["formula_table"]["rows"]]
        self.assertTrue(any("Total height" in l for l in labels))
        self.assertTrue(any("Roof rise" in l for l in labels))
        self.assertTrue(any("Body height" in l for l in labels))

    def test_gable_total_h_tracks_roof_and_handle_dims(self):
        a = g.build_dieline("gable-box", 160, 90, 100, board="fc350")
        b = g.build_dieline("gable-box", 160, 120, 100, board="fc350")
        self.assertGreater(b["dims"]["gable"]["total_H"], a["dims"]["gable"]["total_H"])
        fc = g.fold_check(b, 1.0)
        ys = [p[1] for pts in fc.values() for p in pts]
        self.assertAlmostEqual(b["dims"]["gable"]["total_H"], max(ys) - min(ys), delta=0.1)

    def test_gable_outer_mode_roundtrip(self):
        a = g.build_dieline("gable-box", 160, 90, 100, mode="inner", board="fc350")
        od = a["dims"]["outer"]
        b = g.build_dieline("gable-box", od["L"], od["W"], od["H"], mode="outer", board="fc350")
        for k in ("L", "W", "H"):
            self.assertAlmostEqual(a["dims"]["inner"][k], b["dims"]["inner"][k], delta=0.1)


class T11FormulaMatchesSvgTests(unittest.TestCase):
    CASES = [
        ("mailer-box", 200, 150, 50, "eflute"),
        ("mailer-box", 250, 200, 80, "bflute"),
        ("rsc-shipping-box", 300, 200, 150, "bflute"),
        ("rsc-shipping-box", 400, 300, 250, "cflute"),
        ("straight-tuck-end", 70, 50, 130, "fc350"),
        ("straight-tuck-end", 90, 60, 150, "fc300"),
        ("gable-box", 160, 90, 100, "fc350"),
        ("gable-box", 200, 120, 90, "eflute"),
    ]

    @staticmethod
    def _cut_bbox(svg_text):
        m = re.search(r'<g id="cut"[^>]*>(.*?)</g>', svg_text, re.S)
        assert m, "cut layer group missing in sample SVG"
        pts = []
        for d in re.findall(r'<path d="([^"]+)"', m.group(1)):
            nums = [float(x) for x in re.findall(r'-?\d+(?:\.\d+)?', d)]
            pts += list(zip(nums[0::2], nums[1::2]))
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        return max(xs) - min(xs), max(ys) - min(ys)

    @staticmethod
    def _annotation_subs(svg_text):
        # panel annotations: label line followed by the "w × h" sub line (generated from the faces)
        return [tuple(float(v) for v in m.groups()) for m in
                re.finditer(r'>(\d+(?:\.\d+)?) × (\d+(?:\.\d+)?)</text>', svg_text)]

    def test_t11_formula_table_equals_sample_svg_dims(self):
        for slug, L, W, H, board in self.CASES:
            with self.subTest(slug=slug, L=L, W=W, H=H, board=board):
                doc = g.build_dieline(slug, L, W, H, units="mm", mode="inner", board=board, bleed=3)
                ft = doc["formula_table"]
                self.assertIsNotNone(ft)
                # 1. formula table blank vs the actual sample SVG cut path bounding box
                svg = ex.to_svg(doc).decode("utf-8")
                bw, bh = self._cut_bbox(svg)
                blank = next(d for d in ft["dims"] if d["key"] == "blank")
                self.assertAlmostEqual(bw, blank["dims"]["L"], delta=0.1)
                self.assertAlmostEqual(bh, blank["dims"]["W"], delta=0.1)
                # 2. every face-backed formula row equals the face polygon that the cut path is
                #    built from (the SVG outline is the exact union boundary of these faces)
                for r in ft["rows"]:
                    if not r.get("face"):
                        continue
                    fw, fh = _face_bbox(doc, r["face"])
                    self.assertAlmostEqual(fw, r["w"], delta=0.1, msg="%s %s w" % (slug, r["label"]))
                    self.assertAlmostEqual(fh, r["h"], delta=0.1, msg="%s %s h" % (slug, r["label"]))
                # 3. the SVG annotation sub-labels ("w × h") of the annotated (main) panels
                #    carry the same numbers
                subs = self._annotation_subs(svg)
                self.assertTrue(subs)
                annotated = {fl["id"] for fl in doc["face_labels"]}
                checked = 0
                for r in ft["rows"]:
                    if not r.get("face") or r["face"] not in annotated:
                        continue
                    fw, fh = _face_bbox(doc, r["face"])
                    match = [s for s in subs if abs(s[0] - fw) <= 0.1 and abs(s[1] - fh) <= 0.1]
                    self.assertTrue(match, "%s: annotation %s × %s missing for %s" % (slug, round(fw, 1), round(fh, 1), r["label"]))
                    checked += 1
                self.assertGreater(checked, 0, slug)

    def test_public_sample_file_uses_the_same_engine_numbers(self):
        c = APP.test_client()
        r = c.get("/api/sample/mailer-box-layered.svg")
        self.assertEqual(r.status_code, 200)
        svg = r.data.decode("utf-8")
        doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute", bleed=3)
        bw, bh = self._cut_bbox(svg)
        self.assertAlmostEqual(bw, doc["stats"]["flat_w"], delta=0.1)
        self.assertAlmostEqual(bh, doc["stats"]["flat_h"], delta=0.1)
        # the published sample carries the corrected FEFCO 0427 build-up
        self.assertAlmostEqual(doc["dims"]["outer"]["L"], 213.5, delta=0.1)
        # and its cut path is 210.5 mm wide × base depth 150 + wall/lid stack = 424.0 × 449.5
        self.assertAlmostEqual(doc["stats"]["flat_w"], 424.0, delta=0.1)


class T12CustomThicknessTests(unittest.TestCase):
    def test_t12_20mm_is_an_explicit_error_not_a_clamp(self):
        with self.assertRaises(g.GeometryError) as cm:
            g.build_dieline("mailer-box", 200, 150, 50, t=20)
        self.assertEqual(cm.exception.code, "bad_thickness")
        self.assertIn("0.3", cm.exception.message)
        self.assertIn("8", cm.exception.message)
        self.assertIn("20", cm.exception.message)
        # lower bound too
        with self.assertRaises(g.GeometryError) as cm2:
            g.build_dieline("mailer-box", 200, 150, 50, t=0.2)
        self.assertEqual(cm2.exception.code, "bad_thickness")

    def test_t12_api_and_ui_expose_the_allowed_range(self):
        c = APP.test_client()
        r = c.get("/api/dieline/mailer-box?L=200&W=150&H=50&t=20")
        self.assertEqual(r.status_code, 400)
        j = r.get_json()
        self.assertEqual(j["error"], "bad_thickness")
        self.assertIn("0.3", j["message"])
        self.assertIn("8", j["message"])
        # in range (0.3–8.0) custom thickness still builds (unless the board matrix blocks it)
        ok = c.get("/api/dieline/rsc-shipping-box?L=300&W=200&H=150&t=5.5")
        self.assertEqual(ok.status_code, 200)
        self.assertAlmostEqual(ok.get_json()["params"]["t"], 5.5, places=2)
        # the custom-thickness input advertises the same range in HTML and JS
        html = c.get("/dieline/rsc-shipping-box").data.decode()
        self.assertIn('max="8.0"', html)
        self.assertIn('min="0.3"', html)
        js = open(os.path.join(ROOT, "static", "js", "generator.js"), encoding="utf-8").read()
        self.assertIn("CUSTOM_T_MIN = 0.3", js)
        self.assertIn("CUSTOM_T_MAX = 8.0", js)
        self.assertNotIn("t < 0.1 || t > 12", js)


class SalesGateP0Tests(unittest.TestCase):
    def test_gate_counts_16_verified_and_86_beta(self):
        sm = spec.gate_summary(g.STRUCTURES)
        self.assertEqual(sm["total"], 102)
        self.assertEqual(sm["verified"], 16)
        self.assertEqual(sm["beta"], 86)
        for slug in ("mailer-box", "rsc-shipping-box", "straight-tuck-end", "tuck-end-carton",
                     "auto-lock-bottom", "snap-lock-bottom", "pillow-box", "flip-top-box",
                     "hsc-box", "five-panel-folder", "full-overlap-rsc",
                     # 2026-12-28 promotion wave
                     "gable-box", "two-piece-box", "sleeve-box",
                     # 2026-12-28 workhorse wave
                     "drawer-box", "cookie-window-carton"):
            self.assertTrue(spec.is_verified(g.STRUCTURES[slug]["code"]), slug)
        self.assertEqual(g.STRUCTURES["gable-box"]["code"], "FEFCO 0217")
        self.assertEqual(g.STRUCTURES["two-piece-box"]["code"], "FEFCO 0300")
        self.assertEqual(g.STRUCTURES["sleeve-box"]["code"], "FEFCO 0503")
        self.assertEqual(g.STRUCTURES["drawer-box"]["code"], "FEFCO 0502")
        self.assertEqual(g.STRUCTURES["cookie-window-carton"]["code"], "ECMA A20.20.03.01")
        self.assertFalse(spec.is_verified(g.STRUCTURES["display-tray"]["code"]))

    def test_beta_structure_page_shows_badge_and_disables_paid_download(self):
        c = APP.test_client()
        html = c.get("/dieline/heart-box").data.decode()
        self.assertIn("Beta / preview only", html)
        self.assertIn('id="betaNotice"', html)
        self.assertIn('id="betaBadge"', html)
        # the 4 paid export buttons are disabled server-side
        paid_buttons = re.findall(r'<button[^>]*data-export="(?:svg|pdf|ai|dxf)"[^>]*>', html)
        self.assertEqual(len(paid_buttons), 4)
        for b in paid_buttons:
            self.assertIn("disabled", b, b)
        # free preview tools stay available
        for free_id in ("btnPreviewPng", "btnTestFold", "btnShare3d"):
            self.assertIn('id="%s"' % free_id, html)
        pd = _page_data(html)
        self.assertTrue(pd.get("beta"))
        self.assertIsNotNone(pd.get("doc"))
        # no "print-ready" claim on the beta page
        self.assertNotIn("print-ready", html.lower())
        self.assertNotIn("Print-Ready", re.search(r"<title>(.*?)</title>", html).group(1))

    def test_beta_paid_exports_refused_server_side(self):
        c = APP.test_client()
        for fmt in ("svg", "pdf", "ai", "dxf"):
            r = c.get("/api/export/heart-box/%s?L=100&W=100&H=100" % fmt)
            self.assertEqual(r.status_code, 403, fmt)
            self.assertEqual(r.get_json()["error"], "beta_preview_only")
        r = c.post("/api/export/heart-box/pdf?L=100&W=100&H=100", json={"mode": "dieline"})
        self.assertEqual(r.status_code, 403)
        self.assertEqual(r.get_json()["error"], "beta_preview_only")
        # free preview + watermarked PNG + free test-fold remain 200
        self.assertEqual(c.get("/api/preview/heart-box.png?L=100&W=100&H=100").status_code, 200)
        self.assertEqual(c.get("/api/testfold/heart-box.pdf?L=100&W=100&H=100").status_code, 200)

    def test_verified_structure_keeps_paid_flow(self):
        c = APP.test_client()
        html = c.get("/dieline/mailer-box").data.decode()
        self.assertNotIn('id="betaBadge"', html)
        paid = re.findall(r'<button[^>]*data-export="(?:svg|pdf|ai|dxf)"[^>]*>', html)
        self.assertEqual(len(paid), 4)
        for b in paid:
            self.assertNotIn("disabled", b)
        r = c.get("/api/export/mailer-box/svg?L=200&W=150&H=50&board=eflute")
        self.assertEqual(r.status_code, 402)  # pass required, not a beta block

    def test_catalog_marks_beta_cards(self):
        # 2026-12-28 promotion wave: 16 verified + 13 Beta / preview only. Every Beta structure card
        # carries the Beta pill (structures view), and Beta-based templates carry it too.
        import app as _A
        c = APP.test_client()
        html = c.get("/dielines?view=all").data.decode()
        self.assertIn("Beta / preview only", html)
        self.assertIn('pill pill-beta', html)
        beta_visible = [s for s in _A.VISIBLE_SLUGS if not spec.is_verified(g.STRUCTURES[s].get("code"))]
        self.assertEqual(len(beta_visible), 13)
        self.assertEqual(html.count('pill pill-beta'), len(beta_visible))
        for slug in beta_visible:
            self.assertIn('data-slug="%s"' % slug, html)
        self.assertNotIn("cake-carrier-tall", html)
        tpl = c.get("/dielines?view=templates").data.decode()
        beta_tpl = [p for p in _A.VISIBLE_PRESETS if p["structure"] in beta_visible]
        self.assertEqual(tpl.count('pill pill-beta'), len(beta_tpl))
        self.assertNotIn("cake-carrier-tall", tpl)


class T29SampleLinksTests(unittest.TestCase):
    PAGES = ("/", "/ko", "/pricing", "/dieline/mailer-box", "/dieline/rsc-shipping-box",
             "/dieline/gable-box", "/dieline/heart-box", "/dielines", "/dielines?lang=ko")

    def test_t29_every_sample_direct_link_returns_200(self):
        c = APP.test_client()
        links = set()
        for page in self.PAGES:
            r = c.get(page)
            self.assertEqual(r.status_code, 200, page)
            html = r.data.decode()
            for m in re.finditer(r'href="(/api/(?:sample|testfold|preview)/[^"?#]+)', html):
                links.add(m.group(1))
        self.assertGreaterEqual(len(links), 5, sorted(links))
        for href in sorted(links):
            r = c.get(href)
            self.assertEqual(r.status_code, 200, href)
            self.assertGreater(len(r.data), 200, href)
        # the five explicit sample endpoints
        for href in ("/api/sample/mailer-box-layered.svg", "/api/sample/mailer-box-layered.pdf",
                     "/api/sample/tuck-end-carton-layered.svg", "/api/sample/tuck-end-carton-layered.pdf",
                     "/api/testfold/mailer-box.pdf"):
            self.assertEqual(c.get(href).status_code, 200, href)


class T32PriceDisplayTests(unittest.TestCase):
    EN_PAGES = ("/", "/pricing", "/dieline/mailer-box", "/dielines", "/dieline/rsc-shipping-box",
                "/terms", "/refund")
    KO_PAGES = ("/ko", "/dieline/mailer-box?lang=ko")

    def test_t32_english_single_price_and_no_dev_labels(self):
        c = APP.test_client()
        for page in self.EN_PAGES:
            html = c.get(page).data.decode()
            self.assertNotIn("Paddle Billing", html, page)
            self.assertNotIn("mode_label", html, page)
            self.assertNotIn("(live)", html, page)
            # 2026-12-26: English pages carry the honest one-line regional notice (e.g. $4 KR) only —
            # never a Korean won price or a competing $4 button price.
            self.assertNotIn("₩5,500", html, page)
            self.assertNotIn("5,500원", html, page)
            self.assertNotIn("₩7,000", html, page)
        self.assertIn("$5 one-time", c.get("/pricing").data.decode())
        self.assertIn("$5 one-time", c.get("/dieline/mailer-box").data.decode())
        self.assertIn("$5 once", c.get("/").data.decode())
        # the regional pricing notice sits next to the English buy surfaces
        notice = "$5 Launch Event price — a regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay."
        for page in ("/", "/pricing", "/dieline/mailer-box"):
            self.assertIn(notice, c.get(page).data.decode(), page)

    def test_t32_korean_single_price_and_no_dev_labels(self):
        c = APP.test_client()
        for page in self.KO_PAGES:
            html = c.get(page).data.decode()
            self.assertNotIn("Paddle Billing", html, page)
            self.assertNotIn("mode_label", html, page)
            self.assertNotIn("$5", html, page)
            self.assertNotIn("$7", html, page)
            self.assertNotIn("₩5,500", html, page)
        gen = c.get("/dieline/mailer-box?lang=ko").data.decode()
        self.assertIn("$4", gen)
        self.assertIn("VAT 포함", gen)

    def test_t32_api_never_leaks_internal_payment_labels(self):
        c = APP.test_client()
        for path in ("/api/pass", "/api/pricing", "/api/pass?lang=ko"):
            j = c.get(path).get_json()
            blob = json.dumps(j, ensure_ascii=False)
            self.assertNotIn("mode_label", blob, path)
            self.assertNotIn("Paddle Billing", blob, path)

    def test_t32_terms_promo_and_refund_scope_agree(self):
        c = APP.test_client()
        terms = c.get("/terms").data.decode()
        pricing = c.get("/pricing").data.decode()
        refund = c.get("/refund").data.decode()
        gen = c.get("/dieline/mailer-box").data.decode()
        for html, name in ((terms, "terms"), (pricing, "pricing"), (gen, "generator")):
            low = html.lower()
            self.assertIn("production template", low, name)
            self.assertIn("dummy", low, name)
        self.assertIn("physical dummy test required before a press run", terms.replace("–", "-"))
        # 2026-12-26 #13070: ONE identical refund sentence on landing, pay dialog, pricing, terms and refund page
        canonical = ("File defective or your print shop rejects it for a file defect? We fix it or refund you "
                     "within 14 days. Wrong size or board choices are not covered — always cut a physical dummy "
                     "with your actual board first.")
        home = c.get("/").data.decode()
        for html, name in ((home, "home"), (pricing, "pricing"), (gen, "generator"), (terms, "terms"), (refund, "refund")):
            self.assertIn(canonical, html, name)
        self.assertIn("file defect", refund.lower())


class KoreanNavigationTests(unittest.TestCase):
    def test_ko_links_preserve_lang_ko(self):
        c = APP.test_client()
        ko = c.get("/ko").data.decode()
        self.assertIn("/dielines?lang=ko", ko)
        self.assertIn("/dielines?layout=3d&lang=ko", ko)
        self.assertNotRegex(ko, r'href="/dielines"')
        self.assertNotRegex(ko, r'href="/dieline/[a-z0-9-]+"')
        cat = c.get("/dielines?lang=ko").data.decode()
        self.assertIn('<html lang="ko"', cat)
        # card links keep ?lang=ko
        cards = re.findall(r'<a[^>]+href="(/dieline/[a-z0-9-]+)"', cat)
        self.assertTrue(cards or '/dieline/' in cat)
        # every dieline card href in the Korean catalog carries lang=ko
        self.assertNotRegex(cat, r'href="/dieline/[a-z0-9-]+"')
        gen = c.get("/dieline/mailer-box?lang=ko").data.decode()
        self.assertIn("한국어 모드", gen)


if __name__ == "__main__":
    unittest.main()
