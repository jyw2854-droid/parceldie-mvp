"""Regression guards for the 2026-12-28 Beta → Verified promotion wave (3 structures).

From products/dieline-mvp/BETA_PROMOTION_AUDIT_2026-12-28.md (audit @ 960d630):
  * gable-box      → FEFCO 0217 (gable handle box, 1-2-3 snap-lock base)
      - 2D preview HANDLE label: the WHOLE two-line block (title + dim sub) is centred in the
        solid grip band above the finger hole and never touches the hole cut line (all 4 presets
        × fc300/fc350/fc400/e-flute); the CUT loop has no zero-length duplicate vertices.
  * two-piece-box  → FEFCO 0300 (two-piece telescope box, glued-corner base + lid)
      - W > L warning (FEFCO 0300 hangs the corner panels on the SHORTER walls, same wording
        pattern as the RSC W > L warning); L ≥ W builds with no warning.
  * sleeve-box     → FEFCO 0503 (single-strip open-ended tube, glued seam)
      - the glue seam is pre-broken inward (fold 0.00–0.10) and seats on the bottom panel:
        0 face penetrations on the 0.005 fold grid (0.02 → 1.00) for every preset × fc350 / e-flute,
        and drawer-box (same _tube_faces sleeve) clears the same grid.
  * catalog (at this wave): 28 public = 14 verified sellable + 14 Beta preview; paid export of the three is
    behind the pass gate (402), never the Beta lock (403 beta_preview_only).

Run from products/dieline-mvp:
  python3 -m unittest tests.test_promotion_wave_2026_12_28 -v
"""
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

_TMP = tempfile.mkdtemp(prefix="parceldie-promo-wave-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "promo.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import production_spec as spec  # noqa: E402
from dieline import fold_choreo as fc  # noqa: E402
from test_reopen_batch2_2026_12_27 import _pierce_pairs  # noqa: E402
from test_reopen_batch1_2026_12_27 import world_faces  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

PROMOTED = {"gable-box": "FEFCO 0217", "two-piece-box": "FEFCO 0300", "sleeve-box": "FEFCO 0503"}
GRID = 0.005
GRID_LO = 0.02


def _grid_hits(doc, step=GRID, lo=GRID_LO):
    hits = {}
    n = int(round((1.0 - lo) / step))
    for i in range(n + 1):
        s = round(lo + i * step, 5)
        if s > 1.0 + 1e-9:
            break
        for pair in _pierce_pairs(doc, s):
            hits.setdefault(tuple(sorted(pair)), []).append(s)
    return hits


class PromotionGateTests(unittest.TestCase):
    def test_three_structures_carry_official_fefco_codes_and_are_sellable(self):
        for slug, code in PROMOTED.items():
            self.assertEqual(g.STRUCTURES[slug]["code"], code, slug)
            self.assertTrue(spec.is_verified(code), slug)
            gate = spec.gate_for(slug, g.STRUCTURES)
            self.assertTrue(gate["sellable"], slug)
            self.assertFalse(gate["beta"], slug)
        # hotdog-tray and the rest of the Beta line stay Beta (drawer-box was promoted in the
        # 2026-12-28 workhorse wave: FEFCO 0502 sleeve + liner tray — see test_workhorses_2026_12_28)
        self.assertFalse(spec.is_verified(g.STRUCTURES["hotdog-tray"]["code"]))
        self.assertFalse(spec.is_verified(g.STRUCTURES["display-tray"]["code"]))

    def test_public_catalog_is_16_verified_and_13_beta(self):
        # 2026-12-28 workhorse wave: drawer-box (FEFCO 0502) + cookie-window-carton
        # (ECMA A20.20.03.01) promoted → 29 public = 16 verified + 13 Beta preview
        pub = A._structures_public()
        self.assertEqual(len(pub), 29)
        self.assertEqual(sum(1 for x in pub if x["sellable"]), 16)
        self.assertEqual(sum(1 for x in pub if not x["sellable"]), 13)
        sm = spec.gate_summary(g.STRUCTURES)
        self.assertEqual((sm["total"], sm["verified"], sm["beta"]), (102, 16, 86))
        c = APP.test_client()
        txt = c.get("/llms.txt").data.decode("utf-8")
        self.assertIn("Public box structures: 29 (16 verified sellable + 13 Beta preview).", txt)
        self.assertIn("### Verified sellable (16)", txt)
        self.assertIn("### Beta preview-only (13)", txt)
        for slug, code in PROMOTED.items():
            line = [ln for ln in txt.splitlines() if "/dieline/%s)" % slug in ln][0]
            self.assertIn("verified sellable", line, slug)
            self.assertIn(code, line, slug)

    def test_promoted_pages_are_paid_ready_not_beta(self):
        c = APP.test_client()
        for slug in PROMOTED:
            html = c.get("/dieline/%s" % slug).data.decode()
            self.assertNotIn("Beta / preview only", html, slug)
            self.assertNotIn('id="betaBadge"', html, slug)
            self.assertIn('id="convWedge"', html, slug)
            d0 = g.STRUCTURES[slug]["default"]
            r = c.get("/api/export/%s/svg?L=%s&W=%s&H=%s&board=%s"
                      % (slug, d0["L"], d0["W"], d0["H"], g.STRUCTURES[slug]["board"]))
            self.assertEqual(r.status_code, 402, slug)   # pass required, not the Beta lock
            self.assertNotIn("beta_preview_only", r.get_data(as_text=True), slug)


class GableLabelBlockTests(unittest.TestCase):
    """Defect 1 (gable-box): the full HANDLE label block must clear the finger-hole cut line."""

    def test_handle_block_clears_finger_hole_all_presets_and_boards(self):
        m = g.STRUCTURES["gable-box"]
        presets = [tuple(m["default"][k] for k in ("L", "W", "H"))] + list(m["presets"])
        for (L, W, H) in presets:
            for board in ("fc300", "fc350", "fc400", "eflute"):
                doc = g.build_dieline("gable-box", L, W, H, board=board)
                ts = max(1.5, doc["sheet"]["page_w"] / 300.0)
                faces = {f["id"]: f for f in doc["model"]["faces"]}
                holes = [h for h in doc["layers"]["holes"] if h.get("kind") == "handle"]
                self.assertEqual(len(holes), 2, (L, W, H, board))
                anns = [a for a in doc["layers"]["annotations"]
                        if a.get("kind") == "text" and a.get("text") == "HANDLE"]
                self.assertEqual(len(anns), 2, (L, W, H, board))
                for a in anns:
                    size = a["size"]
                    # glyph block of the two-line label (title baseline at a["y"])
                    bb = g._label_block_box(a["x"], a["y"], size, a["text"], a.get("sub") or "", ts, 0.0)
                    hole = min(holes, key=lambda h: abs(
                        (min(p[0] for p in h["points"]) + max(p[0] for p in h["points"])) / 2.0 - a["x"]))
                    self.assertFalse(g._rect_hits_poly(bb, hole["points"]),
                                     "HANDLE block touches the finger hole: %s %s bb=%s" % ((L, W, H), board, bb))
                    hy = [p[1] for p in hole["points"]]
                    # whole block (not just the baseline) clears the hole by >= 0.3 mm
                    self.assertLessEqual(bb[3], min(hy) - 0.3, (L, W, H, board, bb, min(hy)))
                    # and sits on the solid grip band: above the hole, inside the handle panel
                    fid = [fid for fid, f in faces.items()
                           if fid.startswith("handle") and abs(
                               (min(p[0] for p in f["poly"]) + max(p[0] for p in f["poly"])) / 2.0 - a["x"]) < 1.0][0]
                    panel_y = [-p[1] for p in faces[fid]["poly"]]
                    self.assertGreaterEqual(bb[1], min(panel_y) - 1e-6, (L, W, H, board))
                    # symmetric-ish centring: clearance above the hole and to the panel tip agree
                    gap_hole = min(hy) - bb[3]
                    gap_tip = bb[1] - min(panel_y)
                    self.assertLess(abs(gap_hole - gap_tip), 0.25, (L, W, H, board, gap_hole, gap_tip))
                    self.assertGreater(gap_hole, 0.3, (L, W, H, board, gap_hole))

    def test_gable_cut_outline_has_no_duplicate_vertices(self):
        for (L, W, H) in ((160, 90, 100), (200, 120, 90), (110, 60, 80)):
            doc = g.build_dieline("gable-box", L, W, H)
            for lp in doc["layers"]["cut"]:
                pts = lp["points"]
                n = len(pts)
                for i in range(n):
                    a, b = pts[i], pts[(i + 1) % n]
                    self.assertFalse(abs(a[0] - b[0]) < 1e-7 and abs(a[1] - b[1]) < 1e-7,
                                     "duplicate CUT vertex at %d: %s" % (i, a))


class TwoPieceGuardTests(unittest.TestCase):
    """Defect 2 (two-piece-box): FEFCO 0300 needs Length ≥ Width (short-wall corner panels)."""

    def _warn(self, doc):
        return [w for w in doc["warnings"] if "FEFCO 0300" in w and "Length" in w]

    def test_w_gt_l_warns_and_l_ge_w_is_clean(self):
        bad = g.build_dieline("two-piece-box", 120, 180, 60)
        w = self._warn(bad)
        self.assertEqual(len(w), 1)
        self.assertIn("Length must be ≥ Width", w[0])
        self.assertIn("swap", w[0].lower().replace("swap l and w", "swap"))
        for (L, W, H) in ((180, 120, 60), (220, 160, 80), (120, 90, 40), (300, 220, 100), (120, 120, 60)):
            doc = g.build_dieline("two-piece-box", L, W, H)
            self.assertEqual(self._warn(doc), [], (L, W, H))

    def test_other_structures_do_not_get_the_two_piece_warning(self):
        for slug in ("rsc-shipping-box", "gable-box", "sleeve-box", "drawer-box"):
            doc = g.build_dieline(slug, 120, 180, 60) if slug != "sleeve-box" else \
                g.build_dieline("sleeve-box", 160, 100, 40)
            self.assertEqual(self._warn(doc), [], slug)

    def test_fefco_0300_label_on_page(self):
        html = APP.test_client().get("/dieline/two-piece-box").data.decode()
        self.assertIn("FEFCO 0300", html)


class SleeveGlueFoldTests(unittest.TestCase):
    """Defect 3 (sleeve-box / drawer-box): the _tube_faces glue seam never cuts the bottom."""

    def test_glue_seam_is_pre_broken_early(self):
        doc = g.build_dieline("sleeve-box", 160, 100, 40)
        glue = {f["id"]: f for f in doc["model"]["faces"]}["glue"]
        self.assertEqual((glue["fold_s"], glue["fold_e"]), (0.0, 0.1))
        self.assertGreater(glue["lift"], 0.0)
        self.assertAlmostEqual(glue["lift"], doc["params"]["t"], places=3)
        d2 = g.build_dieline("drawer-box", 150, 100, 35)
        lg = {f["id"]: f for f in d2["model"]["faces"]}["l_glue"]
        self.assertEqual((lg["fold_s"], lg["fold_e"]), (0.0, 0.1))
        self.assertAlmostEqual(lg["lift"], d2["params"]["t"], places=3)

    def test_sleeve_box_fine_grid_zero_penetration_all_presets(self):
        m = g.STRUCTURES["sleeve-box"]
        presets = [tuple(m["default"][k] for k in ("L", "W", "H"))] + list(m["presets"])
        for (L, W, H) in presets:
            for board in ("fc350", "eflute"):
                doc = g.build_dieline("sleeve-box", L, W, H, board=board)
                hits = _grid_hits(doc)
                self.assertEqual(hits, {}, "sleeve-box %s %s @ 0.005: %s" % ((L, W, H), board, hits))

    def test_drawer_box_fine_grid_zero_penetration_all_presets(self):
        m = g.STRUCTURES["drawer-box"]
        presets = [tuple(m["default"][k] for k in ("L", "W", "H"))] + list(m["presets"])
        for (L, W, H) in presets:
            for board in ("fc350", "eflute"):
                doc = g.build_dieline("drawer-box", L, W, H, board=board)
                hits = _grid_hits(doc)
                self.assertEqual(hits, {}, "drawer-box %s %s @ 0.005: %s" % ((L, W, H), board, hits))

    def test_sleeve_envelope_and_closed_position(self):
        doc = g.build_dieline("sleeve-box", 160, 100, 40)
        wf = world_faces(doc, 1.0)
        pts = [p for poly in wf.values() for p in poly]
        spans = sorted(max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3))
        outer = sorted(doc["dims"]["outer"][k] for k in ("L", "W", "H"))
        for got, want in zip(spans, outer):
            self.assertLessEqual(got - want, 0.5)
            self.assertGreaterEqual(got - want, -(doc["board"]["t"] + 2.0))
        # the seam tab rests on the outer face of the bottom panel (mid-surface at -t/2)
        t = doc["params"]["t"]
        gz = [p[2] for p in wf["glue"]]
        self.assertAlmostEqual(min(gz), -t / 2.0, delta=0.01)
        self.assertAlmostEqual(max(gz), -t / 2.0, delta=0.01)


if __name__ == "__main__":
    unittest.main()
