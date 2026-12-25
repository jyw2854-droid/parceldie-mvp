"""Regression tests for #102 cake-popup-handle-box — the 1-piece pop-up handle cake box.

Reference: user photos (2026-12-25) of a one-piece bakery cake box whose lid carries two
arched wings cut out of the lid centre; the wings stand up and interlock through a folding
grip bar + hook tab (no separate handle piece).  The 2-piece Twosome-style
`cake-carrier-tall` stays as its own structure beside it.
"""
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dieline import geometry as g  # noqa: E402
from dieline import glue_audit as ga  # noqa: E402
from dieline import lock_slits as ls  # noqa: E402
from dieline import popularity as pop  # noqa: E402
from dieline import production_spec as spec  # noqa: E402

SLUG = "cake-popup-handle-box"


def _doc(L=None, W=None, H=None, board=None, **opts):
    m = g.STRUCTURES[SLUG]
    d = m["default"]
    return g.build_dieline(SLUG, d["L"] if L is None else L, d["W"] if W is None else W,
                           d["H"] if H is None else H, units="mm", mode="inner",
                           board=board or m["board"], bleed=3.0, options=opts)


def _rng(pts, k):
    v = [p[k] for p in pts]
    return min(v), max(v)


class CakePopupHandleRegistrationTests(unittest.TestCase):
    def test_registered_as_new_102nd_structure(self):
        self.assertIn(SLUG, g.STRUCTURES)
        self.assertEqual(g.STRUCTURE_ORDER[-1], SLUG)
        self.assertEqual(len(g.STRUCTURE_ORDER), 102)
        self.assertEqual(len(g.STRUCTURES), 102)
        m = g.STRUCTURES[SLUG]
        self.assertEqual(m["name"], "Pop-Up Handle Cake Box")
        self.assertEqual(m["category"], "food")
        self.assertEqual(m["board"], "eflute")
        self.assertEqual((m["default"]["L"], m["default"]["W"], m["default"]["H"]), (240, 200, 120))
        self.assertEqual([tuple(p) for p in m["presets"]], [(240, 200, 120), (220, 220, 130), (280, 240, 140), (200, 170, 100)])

    def test_existing_two_piece_cake_carrier_is_untouched(self):
        self.assertIn("cake-carrier-tall", g.STRUCTURES)
        old = g.build_dieline("cake-carrier-tall", 240, 200, 120)
        # 2-piece lift-off hood + tray rebuild: multi-part, independent of the new 1-piece structure
        self.assertGreaterEqual(len(old["model"]["parts"]), 2)
        self.assertNotEqual(g.STRUCTURES["cake-carrier-tall"]["code"], g.STRUCTURES[SLUG]["code"])

    def test_beta_preview_only_gate(self):
        code = g.STRUCTURES[SLUG]["code"]
        self.assertFalse(code.upper().startswith("FEFCO"))
        self.assertFalse(code.upper().startswith("ECMA"))
        self.assertFalse(spec.is_verified(code))
        gate = spec.gate_for(SLUG)
        self.assertTrue(gate["beta"])
        self.assertFalse(gate["sellable"])
        self.assertEqual(gate["badge"], "Beta / preview only")
        doc = _doc()
        self.assertTrue(doc["gate"]["beta"])
        self.assertFalse(doc["gate"]["sellable"])
        sm = spec.gate_summary(g.STRUCTURES)
        self.assertEqual((sm["total"], sm["verified"], sm["beta"]), (102, 11, 91))

    def test_catalog_registries(self):
        self.assertIn(SLUG, pop.STANDARD)
        self.assertIn(SLUG, pop.ALL_ORDER)
        self.assertGreater(pop.rank(SLUG), 24)          # stays out of the Top-24 best sellers
        self.assertEqual(ga.GLUE_AUDIT[SLUG]["type"], "glued")
        self.assertEqual(ga.GLUE_AUDIT[SLUG]["glue_faces"], 4)
        row = ls.LOCK_SLIT_AUDIT[SLUG]
        self.assertEqual(row["status"], "slit_added")
        self.assertEqual(row["slit_count"], 1)
        self.assertEqual(row["target_faces"], ["front"])
        labels = [k for k, _ in g.STRUCTURES[SLUG]["formulas"]]
        self.assertIn("Receiving slit (front wall)", labels)


class CakePopupHandleGeometryTests(unittest.TestCase):
    def setUp(self):
        self.doc = _doc()
        self.faces = {f["id"]: f for f in self.doc["model"]["faces"]}
        t = self.doc["params"]["t"]
        d = self.doc["dims"]["inner"]
        self.t = t
        self.Lm, self.Wm, self.Hm = d["L"] + t, d["W"] + t, d["H"] + t

    def test_one_piece_lid_with_wings_cut_from_the_lid_centre(self):
        m = self.doc["model"]
        self.assertEqual(len(m["parts"]), 1)                        # one blank, one part
        self.assertEqual(m["upAxis"], "z")
        for fid in ("base", "back", "front", "left", "right", "tab_lt", "tab_lb", "tab_rt", "tab_rb",
                    "lid_left", "lid_top", "lid_right", "lid_bot", "lid_mid",
                    "wing_l", "wing_r", "grip", "hook", "front_lip", "dust_l", "dust_r"):
            self.assertIn(fid, self.faces, fid)
        self.assertEqual(len(self.faces), 21)
        # hinge chain: lid on back wall, wings on the lid centre strip, grip on wing L, hook on the grip
        self.assertEqual(self.faces["lid_left"]["parent"], "back")
        self.assertEqual(self.faces["wing_l"]["parent"], "lid_mid")
        self.assertEqual(self.faces["wing_r"]["parent"], "lid_mid")
        self.assertEqual(self.faces["grip"]["parent"], "wing_l")
        self.assertEqual(self.faces["hook"]["parent"], "grip")
        self.assertEqual(self.faces["front_lip"]["parent"], "lid_top")
        self.assertEqual(self.faces["dust_l"]["parent"], "left")
        self.assertEqual(self.faces["dust_r"]["parent"], "right")
        # fold directions: lid + lip + dust fold in (+90), wings / grip / hook fold up & over (-90)
        for fid, ang in (("lid_left", 90.0), ("lid_right", 90.0), ("lid_bot", 90.0),
                         ("front_lip", 90.0), ("dust_l", 90.0), ("dust_r", 90.0),
                         ("wing_l", -90.0), ("wing_r", -90.0), ("grip", -90.0), ("hook", -90.0)):
            self.assertAlmostEqual(self.faces[fid]["hinge"]["angle"], ang, places=6, msg=fid)
        # 4 corner glue tabs are the glued faces
        self.assertEqual(self.doc["glue"]["count"], 4)
        self.assertEqual(sorted(self.doc["glue"]["faces"]), ["tab_lb", "tab_lt", "tab_rb", "tab_rt"])

    def test_cut_layers_carry_the_two_wing_cut_outs(self):
        cut = self.doc["layers"]["cut"]
        closed = [c for c in cut if c.get("closed", True)]
        opens = [c for c in cut if not c.get("closed", True)]
        self.assertEqual(len(closed), 1)                            # one continuous blank outline
        self.assertEqual(len(opens), 2)                             # wing-L flap cut + wing-R flap cut
        for c in opens:
            self.assertEqual(c["kind"], "cut")
            self.assertGreaterEqual(len(c["points"]), 20)
        # each wing face's outline (except its hinge edge and its crown crease) is 1:1 on the cut line
        xL = self.faces["wing_l"]["hinge"]["a"][0]
        xR = self.faces["wing_r"]["hinge"]["a"][0]
        x_cre = self.faces["grip"]["hinge"]["a"][0]
        for c, fid, xh, xcre in zip(opens, ("wing_l", "wing_r"), (xL, xR), (x_cre, None)):
            cut_pts = set((round(p[0], 2), round(-p[1], 2)) for p in c["points"])   # model faces are y-up
            self.assertEqual(len(c["points"]), len(cut_pts))                         # no duplicate vertices
            self.assertAlmostEqual(c["points"][0][0], xh, delta=0.01)               # starts at the hinge-top corner
            self.assertAlmostEqual(c["points"][-1][0], xh, delta=0.01)              # ends at the hinge-bottom corner
            for p in self.faces[fid]["poly"]:
                px, py = round(p[0], 2), round(p[1], 2)
                if abs(px - xh) < 0.011:            # hinge edge
                    continue
                if xcre is not None and abs(px - xcre) < 0.011:   # crown crease (fold line, not a cut)
                    continue
                self.assertIn((px, py), cut_pts, (fid, px, py))
        # no zero-area sliver loops left by the union (hairline chain artifacts)
        for c in closed:
            self.assertGreater(abs(g.poly_area([tuple(p) for p in c["points"]])), 1000.0)

    def test_front_lock_slit_matches_front_lip_tongue_1to1(self):
        holes = self.doc["layers"]["holes"]
        self.assertEqual(len(holes), 1)
        h = holes[0]
        self.assertEqual(h["kind"], "lock_slit")
        self.assertEqual(h["face"], "front")
        from dieline import structures_wave5 as w5
        ld = w5.lip_dims(self.Lm, self.Hm)
        xs, ys = _rng(h["points"], 0), _rng(h["points"], 1)
        self.assertAlmostEqual((xs[0] + xs[1]) / 2.0, self.Lm / 2.0, delta=0.05)   # centred on the tongue
        self.assertAlmostEqual(xs[1] - xs[0], ld["tab_w"] - 6.0, delta=0.1)         # slit = tongue − 6 mm
        self.assertLessEqual(ys[1] - ys[0], 3.1)                                   # 1.8–3.0 mm cut height
        # one hole in the model on the front face as well
        self.assertEqual(len(self.faces["front"].get("holes", [])), 1)
        # tongue tip line: lip folds down outside the front wall -> tongue tip at z = Hm - lf - tab_h
        self.assertGreater(self.Hm - ld["lf"] - ld["tab_h"], 20.0)
        self.assertLess(ld["lf"] + ld["tab_h"], self.Hm)                            # tongue stays on the front wall

    def test_flat_labels_do_not_overlap(self):
        ann = [a for a in self.doc["layers"]["annotations"] if a["kind"] in ("text", "glue_label")]
        boxes = []
        for a in ann:
            size = a.get("size", 3.0)
            fs = size * 0.82 if a["kind"] == "text" else max(1.2, size * 0.82)
            w = 0.62 * fs * len(a.get("text", ""))
            boxes.append((a["text"], a["x"] - w / 2.0, a["y"] - fs * 0.74, a["x"] + w / 2.0, a["y"] + fs * 0.05))
        hits = []
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                x0, y0, x1, y1 = boxes[i][1:]
                u0, v0, u1, v1 = boxes[j][1:]
                if not (x1 <= u0 or u1 <= x0 or y1 <= v0 or v1 <= y0):
                    hits.append((boxes[i][0], boxes[j][0]))
        self.assertEqual(hits, [])
        texts = [a["text"] for a in ann]
        for need in ("LID", "WING", "GRIP BAR", "FRONT LIP", "DUST FLAP", "GLUE"):
            self.assertIn(need, texts)

    def test_fold_order_walls_then_lid_then_popup_handle(self):
        f = self.faces

        def win(fid):
            return (f[fid]["fold_s"], f[fid]["fold_e"])
        # every hinged face has an explicit window and 0 <= s < e <= 1
        for fid, fc in f.items():
            if fc.get("hinge"):
                s, e = win(fid)
                self.assertIsNotNone(s, fid)
                self.assertIsNotNone(e, fid)
                self.assertTrue(0.0 <= s < e <= 1.0, (fid, s, e))
        walls_end = max(win(x)[1] for x in ("back", "front", "left", "right"))
        dust_end = max(win(x)[1] for x in ("dust_l", "dust_r"))
        lid_s, lid_e = win("lid_left")
        wing_s, wing_e = win("wing_l")
        grip_s, grip_e = win("grip")
        hook_s, hook_e = win("hook")
        lip_s, lip_e = win("front_lip")
        # inner dust flaps close before the lid finishes; lid closes before the front lip ends
        self.assertLessEqual(dust_end, lid_e)
        self.assertGreater(lid_s, min(win(x)[0] for x in ("back", "front", "left", "right")))
        # strict order of the pop-up handle: wings up -> grip bar over -> hook locks behind
        self.assertGreaterEqual(wing_s, dust_end)
        self.assertGreaterEqual(grip_s, wing_e)
        self.assertGreaterEqual(hook_s, grip_e)
        self.assertAlmostEqual(hook_e, 1.0, places=6)
        self.assertLessEqual(lip_e, wing_e)
        self.assertLess(walls_end, wing_e)

    def test_3d_full_fold_popup_handle_interlocks(self):
        w = g.fold_transforms(self.doc["model"]["faces"], 1.0)
        Hm, t = self.Hm, self.t
        xL = self.faces["wing_l"]["hinge"]["a"][0]
        xR = self.faces["wing_r"]["hinge"]["a"][0]
        x_cre = self.faces["grip"]["hinge"]["a"][0]
        # box body: base on the floor, walls to Hm
        self.assertAlmostEqual(_rng(w["base"], 2)[1], 0.0, delta=0.01)
        for fid in ("back", "front", "left", "right"):
            z0, z1 = _rng(w[fid], 2)
            self.assertAlmostEqual(z0, 0.0, delta=0.01, msg=fid)
            self.assertAlmostEqual(z1, Hm, delta=0.01, msg=fid)
        # lid sits flat on the wall tops
        for fid in ("lid_left", "lid_right", "lid_top", "lid_bot", "lid_mid"):
            z0, z1 = _rng(w[fid], 2)
            self.assertAlmostEqual(z0, Hm, delta=0.01, msg=fid)
            self.assertAlmostEqual(z1, Hm, delta=0.01, msg=fid)
        # wings stand vertical on the two hinge lines, rising hl above the lid
        wz0, wz1 = _rng(w["wing_l"], 2)
        self.assertAlmostEqual(wz0, Hm, delta=0.01)
        hl = wz1 - Hm
        self.assertGreater(hl, 28.0)
        self.assertLess(hl, 56.01)
        for fid, xh in (("wing_l", xL), ("wing_r", xR)):
            x0, x1 = _rng(w[fid], 0)
            self.assertAlmostEqual(x0, xh, delta=0.01, msg=fid)
            self.assertAlmostEqual(x1, xh, delta=0.01, msg=fid)
            self.assertAlmostEqual(_rng(w[fid], 2)[1], Hm + hl, delta=0.01, msg=fid)
        # grip bar: horizontal bridge at z = Hm + hc, from wing L's crease across the gap to past wing R
        gz0, gz1 = _rng(w["grip"], 2)
        hc = gz0 - Hm
        self.assertAlmostEqual(gz0, gz1, delta=0.01)
        self.assertGreater(hc, 8.0)
        gx0, gx1 = _rng(w["grip"], 0)
        self.assertAlmostEqual(gx0, xL, delta=0.01)     # grip crease sits on the upright wing L plane
        o_clr = gx1 - xR
        self.assertGreater(o_clr, 0.8)                 # passes clearly past wing R's plane
        self.assertLess(o_clr, 2.0)
        # hook tab: vertical at x = xR + o_clr (behind wing R), hanging hh down from the grip bar
        hx0, hx1 = _rng(w["hook"], 0)
        self.assertAlmostEqual(hx0, hx1, delta=0.01)
        self.assertAlmostEqual(hx1, gx1, delta=0.01)   # hook is the far end of the grip bar
        self.assertGreater(hx1, xR + 0.8)              # locked BEHIND wing R -> the wings cannot separate
        hz0, hz1 = _rng(w["hook"], 2)
        self.assertAlmostEqual(hz1, Hm + hc, delta=0.01)
        hh = (Hm + hc) - hz0
        self.assertGreater(hh, 5.0)
        # the handle rises hl above the lid and is the tallest point of the box
        allz = [p[2] for pts in w.values() for p in pts]
        self.assertAlmostEqual(max(allz), Hm + hl, delta=0.01)
        # front lip hangs down OUTSIDE the front wall (fold_transforms ignores the nudge; the modelled
        # nudge offsets the lip 1.5 layer gaps outwards, so the lip plane starts on the front wall line)
        ly0 = _rng(w["front_lip"], 1)[0]
        fy0 = _rng(w["front"], 1)[0]
        self.assertAlmostEqual(ly0, fy0, delta=0.01)
        nudge = self.faces["front_lip"]["nudge"]
        self.assertLessEqual(nudge[1], -1.0)            # nudged outward (flat +y is toward the front)
        lz0, lz1 = _rng(w["front_lip"], 2)
        self.assertAlmostEqual(lz1, Hm, delta=0.01)
        self.assertGreater(lz0, 0.0)
        # dust flaps fold in flat under the lid and are nudged one layer gap (0.5 t) below it
        gap = max(0.15, min(1.2, 0.5 * t))
        for fid in ("dust_l", "dust_r"):
            dz0, dz1 = _rng(w[fid], 2)
            self.assertAlmostEqual(dz0, Hm, delta=0.01, msg=fid)
            self.assertAlmostEqual(dz1, Hm, delta=0.01, msg=fid)
            self.assertAlmostEqual(self.faces[fid]["nudge"][2], -gap, delta=0.01, msg=fid)

    def test_handle_height_scales_with_size(self):
        peaks = []
        for (L, W, H) in ((240, 200, 120), (280, 240, 140), (200, 170, 100)):
            d = _doc(L, W, H)
            w = g.fold_transforms(d["model"]["faces"], 1.0)
            Hm = H + d["params"]["t"]
            zmax = max(p[2] for pts in w.values() for p in pts)
            peaks.append(zmax - Hm)
            self.assertGreater(zmax - Hm, 28.0, (L, W, H))
            self.assertLessEqual(zmax - Hm, 56.01, (L, W, H))
        self.assertGreaterEqual(peaks[1], peaks[2])


if __name__ == "__main__":
    unittest.main()
