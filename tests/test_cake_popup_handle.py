"""Regression tests for #102 cake-popup-handle-box — the 1-piece pop-up handle cake box.

2026-12-26 rebuild (user feedback: "박스 손잡이가 왜 없냐 케이크 형상은 저게 맞는데 앞뒤가
열리는 형상이여야지"): the blank now wraps into a tube (base | side wall R | lid | side wall L
+ ONE seam glue tab), the front and back walls are unglued DROP-DOWN end flaps hinged on the
base so the cake slides in from either end, the lid's end lock flaps drop down outside them
with lock tongues on die-cut slits, and the pop-up handle arch is tall enough for an adult
hand (default hc ≈ 37 mm clear under the grip bar, wings hl ≈ 66 mm above the lid).

The 2-piece Twosome-style `cake-carrier-tall` stays as its own structure beside it.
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
from dieline import structures_wave5 as w5  # noqa: E402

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


def _local_of(fs, fe, s):
    if fs is None and fe is None:
        return s
    a0 = 0.0 if fs is None else fs
    a1 = 1.0 if fe is None else fe
    return max(0.0, min(1.0, (s - a0) / (a1 - a0))) if a1 > a0 else 1.0


def _rotv(v, a, b, ang):
    q = g.rot_about_axis((a[0] + v[0], a[1] + v[1], v[2]), (a[0], a[1], 0.0), (b[0], b[1], 0.0), ang)
    return (q[0] - a[0], q[1] - a[1], q[2])


def _world(doc, s):
    """Folded face vertices like the 3D viewer: hinge chain + fold windows + layer nudge."""
    faces = doc["model"]["faces"]
    by = {f["id"]: f for f in faces}
    out = {}
    for f in faces:
        chain = []
        cur = f
        guard = 0
        while cur is not None and cur.get("hinge") and cur.get("parent") in by and guard < 64:
            h = cur["hinge"]
            chain.append((h["a"], h["b"], math.radians(h["angle"]), cur.get("fold_s"), cur.get("fold_e")))
            cur = by[cur["parent"]]
            guard += 1

        def raw(pt):
            p = (pt[0], pt[1], 0.0)
            for (a, b, ang, fs, fe) in chain:
                p = g.rot_about_axis(p, (a[0], a[1], 0.0), (b[0], b[1], 0.0), ang * _local_of(fs, fe, s))
            return p

        pts = [raw(p) for p in f["poly"]]
        if f.get("nudge"):
            nd = f["nudge"]
            v = (nd[0], nd[1], nd[2])
            for (a, b, ang, fs, fe) in reversed(chain):
                v = _rotv(v, a, b, -ang)
            for (a, b, ang, fs, fe) in chain:
                v = _rotv(v, a, b, ang * _local_of(fs, fe, s))
            nv = (v[0] * s, v[1] * s, v[2] * s)
            pts = [(p[0] + nv[0], p[1] + nv[1], p[2] + nv[2]) for p in pts]
        out[f["id"]] = pts
    return out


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
        # ONE seam glue tab (tube wrap) — the drop-down front / back walls are NOT glued
        self.assertEqual(ga.GLUE_AUDIT[SLUG]["type"], "glued")
        self.assertEqual(ga.GLUE_AUDIT[SLUG]["glue_faces"], 1)
        row = ls.LOCK_SLIT_AUDIT[SLUG]
        self.assertEqual(row["status"], "slit_added")
        self.assertEqual(row["slit_count"], 2)
        self.assertEqual(row["target_faces"], ["front", "back"])
        labels = [k for k, _ in g.STRUCTURES[SLUG]["formulas"]]
        self.assertTrue(any("Receiving slit" in k for k in labels))


class CakePopupHandleGeometryTests(unittest.TestCase):
    def setUp(self):
        self.doc = _doc()
        self.faces = {f["id"]: f for f in self.doc["model"]["faces"]}
        t = self.doc["params"]["t"]
        d = self.doc["dims"]["inner"]
        self.t = t
        self.Lm, self.Wm, self.Hm = d["L"] + t, d["W"] + t, d["H"] + t
        self.hd = {k: round(v, 2) for k, v in w5.handle_dims(self.Wm, self.Lm).items()}
        self.ld = {k: round(v, 2) for k, v in w5.lip_dims(self.Wm, self.Hm).items()}

    # ---------------------------------------------------------------- structure
    def test_one_piece_tube_wrap_with_single_seam_glue_tab(self):
        m = self.doc["model"]
        self.assertEqual(len(m["parts"]), 1)                        # one blank, one part
        self.assertEqual(m["upAxis"], "z")
        for fid in ("base", "side_r", "glue", "lid_left", "lid_top", "lid_right", "lid_bot", "lid_mid",
                    "wing_l", "wing_r", "grip", "hook", "back", "front", "lid_back_flap", "lid_front_flap",
                    "dust_rb", "dust_rf", "dust_lb", "dust_lf", "side_l"):
            self.assertIn(fid, self.faces, fid)
        self.assertEqual(len(self.faces), 21)
        # tube chain: base -> side wall R -> lid -> side wall L -> glue tab (single seam)
        self.assertEqual(self.faces["side_r"]["parent"], "base")
        self.assertEqual(self.faces["lid_left"]["parent"], "side_r")
        self.assertEqual(self.faces["lid_right"]["parent"], "lid_top")
        self.assertEqual(self.faces["side_l"]["parent"], "lid_right")
        self.assertEqual(self.faces["glue"]["parent"], "side_l")
        # handle chain: wings on the lid centre strip, grip on wing L, hook on the grip
        self.assertEqual(self.faces["wing_l"]["parent"], "lid_mid")
        self.assertEqual(self.faces["wing_r"]["parent"], "lid_mid")
        self.assertEqual(self.faces["grip"]["parent"], "wing_l")
        self.assertEqual(self.faces["hook"]["parent"], "grip")
        # ONE glue face — the seam tab only (no corner glue tabs, no glued walls)
        self.assertEqual(self.doc["glue"]["count"], 1)
        self.assertEqual(self.doc["glue"]["faces"], ["glue"])
        self.assertTrue(self.faces["glue"].get("is_glue"))
        for fid in ("base", "side_r", "side_l", "lid_top", "back", "front", "dust_rb", "dust_rf"):
            self.assertFalse(self.faces[fid].get("is_glue"), fid)

    def test_front_and_back_walls_are_unglued_drop_down_flaps_on_the_base(self):
        f = self.faces
        # both end walls hinge directly on the base's short edges and fold +90 to stand up
        for fid, ang in (("back", 90.0), ("front", 90.0)):
            self.assertEqual(f[fid]["parent"], "base")
            self.assertAlmostEqual(f[fid]["hinge"]["angle"], ang, places=6)
            self.assertEqual(f[fid]["label"], "%s WALL" % ("BACK" if fid == "back" else "FRONT"))
        # no glue face is attached to either wall, and neither wall carries a glue tab child
        kids = {}
        for fc in f.values():
            if fc.get("parent"):
                kids.setdefault(fc["parent"], []).append(fc["id"])
        self.assertEqual(kids.get("back", []), [])
        self.assertEqual(kids.get("front", []), [])
        # at 100 % the walls stand vertical at the two ends of the base (y = 0 and y = -Lm)
        w = _world(self.doc, 1.0)
        for fid, yedge in (("back", 0.0), ("front", -self.Lm)):
            y0, y1 = _rng(w[fid], 1)
            z0, z1 = _rng(w[fid], 2)
            x0, x1 = _rng(w[fid], 0)
            self.assertAlmostEqual(y0, yedge, delta=0.01, msg=fid)
            self.assertAlmostEqual(y1, yedge, delta=0.01, msg=fid)
            self.assertAlmostEqual(z0, 0.0, delta=0.01, msg=fid)
            self.assertAlmostEqual(z1, self.Hm, delta=0.01, msg=fid)
            self.assertAlmostEqual(x0, 0.0, delta=0.01, msg=fid)
            self.assertAlmostEqual(x1, self.Wm, delta=0.01, msg=fid)
            # at 50 % the same wall is still lying flat OPEN, outside the base
            w5h = _world(self.doc, 0.5)
            zz0, zz1 = _rng(w5h[fid], 2)
            self.assertAlmostEqual(zz0, 0.0, delta=0.01, msg=fid)
            self.assertAlmostEqual(zz1, 0.0, delta=0.01, msg=fid)
            yy0, yy1 = _rng(w5h[fid], 1)
            if fid == "back":
                self.assertAlmostEqual(yy0, 0.0, delta=0.01)            # hinged at the base back edge
                self.assertAlmostEqual(yy1, self.Hm, delta=0.01)        # folded flat outward (+y)
            else:
                self.assertAlmostEqual(yy1, -self.Lm, delta=0.01)       # hinged at the base front edge
                self.assertAlmostEqual(yy0, -self.Lm - self.Hm, delta=0.01)

    def test_dust_flaps_fold_in_behind_both_end_walls(self):
        f = self.faces
        for fid, par in (("dust_rb", "side_r"), ("dust_rf", "side_r"), ("dust_lb", "side_l"), ("dust_lf", "side_l")):
            self.assertEqual(f[fid]["parent"], par)
            self.assertAlmostEqual(f[fid]["hinge"]["angle"], 90.0, places=6)
        w = _world(self.doc, 1.0)
        # back dust flaps sit one board thickness INSIDE the back wall, front ones inside the front wall
        for fid, yexp in (("dust_rb", -self.t), ("dust_lb", -self.t),
                          ("dust_rf", -self.Lm + self.t), ("dust_lf", -self.Lm + self.t)):
            y0, y1 = _rng(w[fid], 1)
            self.assertAlmostEqual(y0, yexp, delta=0.02, msg=fid)
            self.assertAlmostEqual(y1, yexp, delta=0.02, msg=fid)
            z0, z1 = _rng(w[fid], 2)
            self.assertAlmostEqual(z0, w5.dust_dims(self.Wm, self.Hm)["ins"], delta=0.02, msg=fid)
            self.assertAlmostEqual(z1, self.Hm - w5.dust_dims(self.Wm, self.Hm)["ins"], delta=0.02, msg=fid)
        # the two sides do not collide: dd < Wm/2
        self.assertLess(w5.dust_dims(self.Wm, self.Hm)["dd"], self.Wm / 2.0 - 4.0)

    # ---------------------------------------------------------------- lock: tongue <-> slit 1:1
    def test_lid_end_lock_flaps_drop_outside_the_walls_onto_two_slits(self):
        f = self.faces
        for fid, par in (("lid_back_flap", "lid_top"), ("lid_front_flap", "lid_bot")):
            self.assertEqual(f[fid]["parent"], par)
            self.assertAlmostEqual(f[fid]["hinge"]["angle"], 90.0, places=6)
        holes = self.doc["layers"]["holes"]
        self.assertEqual(len(holes), 2)
        self.assertEqual(sorted(h["face"] for h in holes), ["back", "front"])
        for h in holes:
            self.assertEqual(h["kind"], "lock_slit")
            xs, ys = _rng(h["points"], 0), _rng(h["points"], 1)
            self.assertAlmostEqual((xs[0] + xs[1]) / 2.0, self.Wm / 2.0, delta=0.05)   # centred on the tongue
            self.assertAlmostEqual(xs[1] - xs[0], self.ld["tab_w"] - 6.0, delta=0.1)    # slit = tongue − 6 mm
            self.assertLessEqual(ys[1] - ys[0], 3.1)                                    # 1.8–3.0 mm cut height
        # the slit sits at the tongue tip line on each wall (front wall z = y − Lm, back wall z = −y)
        z_tip = self.Hm - self.ld["lf"] - self.ld["tab_h"]
        th = _rng(holes[0]["points"], 1)[1] - _rng(holes[0]["points"], 1)[0]
        for h in holes:
            z0, z1 = _rng(h["points"], 1)
            if h["face"] == "front":
                zlo, zhi = z0 - self.Lm, z1 - self.Lm
            else:
                zlo, zhi = -z1, -z0
            self.assertAlmostEqual(zlo, z_tip + 0.5, delta=0.05, msg=h["face"])
            self.assertAlmostEqual(zhi, z_tip + 0.5 + th, delta=0.05, msg=h["face"])
        # 3D: the lid flap hangs one board thickness OUTSIDE the wall and its tongue overlaps the slit
        w = _world(self.doc, 1.0)
        for fid, yexp, wall in (("lid_back_flap", self.t, "back"), ("lid_front_flap", -self.Lm - self.t, "front")):
            y0, y1 = _rng(w[fid], 1)
            self.assertAlmostEqual(y0, yexp, delta=0.02, msg=fid)
            self.assertAlmostEqual(y1, yexp, delta=0.02, msg=fid)
            z0, z1 = _rng(w[fid], 2)
            self.assertAlmostEqual(z1, self.Hm, delta=0.01, msg=fid)                    # hinged at the lid edge
            self.assertAlmostEqual(z0, z_tip, delta=0.02, msg=fid)                      # tongue tip line
        # tongue width/centre in 3D matches the slit on each wall (1:1)
        for fid, wall in (("lid_back_flap", "back"), ("lid_front_flap", "front")):
            h = [hh for hh in holes if hh["face"] == wall][0]
            hx0, hx1 = _rng(h["points"], 0)
            tx0, tx1 = _rng(w[fid], 0)
            self.assertLessEqual(tx0, hx0 + 0.05, fid)          # tongue wider than the slit by 3 mm/side
            self.assertGreaterEqual(tx1, hx1 - 0.05, fid)
            self.assertAlmostEqual((tx0 + tx1) / 2.0, (hx0 + hx1) / 2.0, delta=0.05, msg=fid)

    # ---------------------------------------------------------------- pop-up handle size
    def test_popup_handle_is_tall_enough_for_an_adult_hand(self):
        hd = self.hd
        Lm = self.Lm
        g0, hl, b, hc = hd["g"], hd["hl"], hd["b"], hd["hc"]
        # clear finger height under the grip bar: >= 35 mm on the default 240 × 200 × 120 box
        self.assertGreaterEqual(hc, 35.0)
        self.assertAlmostEqual(hc, hl - b, places=2)
        self.assertAlmostEqual(b, g0 + hd["o_clr"], places=2)
        # the arch also rises well above the old ~20 mm stub (wing height hl)
        self.assertGreaterEqual(hl, 60.0)
        w = _world(self.doc, 1.0)
        wz0, wz1 = _rng(w["wing_l"], 2)
        self.assertAlmostEqual(wz0, self.Hm, delta=0.01)
        self.assertAlmostEqual(wz1, self.Hm + hl, delta=0.01)
        gz0, gz1 = _rng(w["grip"], 2)
        self.assertAlmostEqual(gz0, gz1, delta=0.01)
        self.assertAlmostEqual(gz0, self.Hm + hc, delta=0.01)       # clear height under the grip = hc
        self.assertGreater(gz0 - self.Hm, 35.0)
        # the handle is the tallest point of the folded box
        allz = [p[2] for pts in w.values() for p in pts]
        self.assertAlmostEqual(max(allz), self.Hm + hl, delta=0.01)
        # wings + hook stay inside the lid width (no cut-out touches the lid edge)
        tx0, tx1 = _rng(w["wing_l"], 0), _rng(w["wing_r"], 0)
        hx0, hx1 = _rng(w["hook"], 0)
        self.assertGreaterEqual(min(tx0[0], tx1[0], hx0) - 1.0, 0.0)
        self.assertLessEqual(max(tx0[1], tx1[1]) + 1.0, self.Wm)
        # wing length along the box length stays inside the lid
        wy0, wy1 = _rng(w["wing_l"], 1)
        self.assertGreaterEqual(wy0, -Lm + 1.0)
        self.assertLessEqual(wy1, -1.0)
        self.assertAlmostEqual(wy1 - wy0, hd["Lw"], delta=0.05)

    def test_3d_full_fold_popup_handle_interlocks(self):
        w = _world(self.doc, 1.0)
        Hm = self.Hm
        # box body: base on the floor, tube walls stand to Hm, lid lies flat on top at Hm
        self.assertAlmostEqual(_rng(w["base"], 2)[1], 0.0, delta=0.01)
        for fid in ("side_r", "side_l"):
            z0, z1 = _rng(w[fid], 2)
            self.assertAlmostEqual(z0, 0.0, delta=0.01, msg=fid)
            self.assertAlmostEqual(z1, Hm, delta=0.01, msg=fid)
            x0, x1 = _rng(w[fid], 0)
            self.assertAlmostEqual(x0, x1, delta=0.01, msg=fid)     # vertical plane
        for fid in ("lid_top", "lid_bot", "lid_mid"):
            z0, z1 = _rng(w[fid], 2)
            self.assertAlmostEqual(z0, Hm, delta=0.01, msg=fid)
            self.assertAlmostEqual(z1, Hm, delta=0.01, msg=fid)
        # wings stand vertical at the two ends of the lid centre strip (lid_mid), g apart
        mx0, mx1 = _rng(w["lid_mid"], 0)
        wlx0, wlx1 = _rng(w["wing_l"], 0)
        wrx0, wrx1 = _rng(w["wing_r"], 0)
        self.assertAlmostEqual(wlx0, wlx1, delta=0.01)             # vertical plane
        self.assertAlmostEqual(wrx0, wrx1, delta=0.01)
        self.assertAlmostEqual(min(wlx0, wrx0), mx0, delta=0.02)
        self.assertAlmostEqual(max(wlx0, wrx0), mx1, delta=0.02)
        self.assertGreater(abs(wlx0 - wrx0), 16.0)                 # tunnel width (hinge gap g)
        xL, xR = wlx0, wrx0
        # grip bar: horizontal bridge at z = Hm + hc from wing L's crease across the gap to past wing R
        gx0, gx1 = _rng(w["grip"], 0)
        self.assertAlmostEqual(max(gx0, gx1), max(xL, xR), delta=0.01)          # crease on wing L's plane
        self.assertAlmostEqual(min(gx0, gx1), min(xL, xR) - self.hd["o_clr"], delta=0.02)  # 1.2 mm past wing R
        # hook tab: vertical beyond wing R, hanging hh down from the grip bar (locked BEHIND wing R)
        hx0, hx1 = _rng(w["hook"], 0)
        self.assertAlmostEqual(hx0, hx1, delta=0.01)
        self.assertAlmostEqual(max(hx0, hx1), min(gx0, gx1), delta=0.01)   # far end of the grip bar
        self.assertLess(max(hx0, hx1), min(xL, xR) - 0.8)                  # 1.2 mm beyond wing R's plane
        hz0, hz1 = _rng(w["hook"], 2)
        self.assertAlmostEqual(hz1, Hm + self.hd["hc"], delta=0.01)
        self.assertGreater(Hm + self.hd["hc"] - hz0, 5.0)
        # the seam glue tab is bonded flat on the base's inner face, one board thickness up
        gz0, gz1 = _rng(w["glue"], 2)
        self.assertAlmostEqual(gz0, self.t, delta=0.02)
        self.assertAlmostEqual(gz1, self.t, delta=0.02)

    def test_handle_height_scales_with_size(self):
        peaks, clears = [], []
        for (L, W, H) in ((240, 200, 120), (220, 220, 130), (280, 240, 140), (200, 170, 100)):
            d = _doc(L, W, H)
            t = d["params"]["t"]
            Wm, Lm, Hm = W + t, L + t, H + t
            hd = w5.handle_dims(Wm, Lm)
            w = _world(d, 1.0)
            zmax = max(p[2] for pts in w.values() for p in pts)
            peaks.append(zmax - Hm)
            clears.append(hd["hc"])
            self.assertGreaterEqual(hd["hc"], 30.0, (L, W, H))       # comfortable finger clearance on every preset
            self.assertAlmostEqual(zmax - Hm, round(hd["hl"], 2), delta=0.02)
            # the handle fits inside the lid panel: 2·hl + g + hh + 2·margin <= Wm
            self.assertLessEqual(2.0 * hd["hl"] + hd["g"] + hd["hh"] + 10.0, Wm + 0.01, (L, W, H))
        self.assertGreater(peaks[2], peaks[1])                     # 280×240×140 > 220×220×130
        self.assertGreater(peaks[1], peaks[0])                     # 220×220×130 > 240×200×120 (handle spans W)
        self.assertGreater(peaks[0], peaks[3])                     # 240×200×120 > 200×170×100
        self.assertGreater(clears[0], clears[3])

    # ---------------------------------------------------------------- 2D cut lines & labels
    def test_cut_layers_carry_the_two_wing_cut_outs(self):
        cut = self.doc["layers"]["cut"]
        closed = [c for c in cut if c.get("closed", True)]
        opens = [c for c in cut if not c.get("closed", True)]
        self.assertEqual(len(closed), 1)                            # one continuous blank outline
        self.assertEqual(len(opens), 2)                             # wing-L flap cut + wing-R flap cut
        for c in opens:
            self.assertEqual(c["kind"], "cut")
            self.assertGreaterEqual(len(c["points"]), 20)
        xL = self.faces["wing_l"]["hinge"]["a"][0]
        xR = self.faces["wing_r"]["hinge"]["a"][0]
        x_cre = self.faces["grip"]["hinge"]["a"][0]
        for c, fid, xh, xcre in zip(opens, ("wing_l", "wing_r"), (xL, xR), (x_cre, None)):
            cut_pts = set((round(p[0], 2), round(-p[1], 2)) for p in c["points"])   # model faces are y-up
            self.assertEqual(len(c["points"]), len(cut_pts))                         # no duplicate vertices
            self.assertAlmostEqual(c["points"][0][0], xh, delta=0.01)
            self.assertAlmostEqual(c["points"][-1][0], xh, delta=0.01)
            for p in self.faces[fid]["poly"]:
                px, py = round(p[0], 2), round(p[1], 2)
                if abs(px - xh) < 0.011:            # hinge edge
                    continue
                if xcre is not None and abs(px - xcre) < 0.011:   # crown crease (fold line, not a cut)
                    continue
                self.assertIn((px, py), cut_pts, (fid, px, py))
        for c in closed:
            self.assertGreater(abs(g.poly_area([tuple(p) for p in c["points"]])), 1000.0)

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
        for need in ("LID", "WING", "GRIP BAR", "LID FLAP", "FRONT WALL", "BACK WALL", "SIDE WALL",
                     "DUST FLAP", "GLUE"):
            self.assertIn(need, texts)

    # ---------------------------------------------------------------- fold order & 3D states
    def test_fold_order_opens_front_back_at_half_and_closes_handle_last(self):
        f = self.faces

        def win(fid):
            return (f[fid]["fold_s"], f[fid]["fold_e"])
        for fid, fc in f.items():
            if fc.get("hinge"):
                s, e = win(fid)
                self.assertIsNotNone(s, fid)
                self.assertIsNotNone(e, fid)
                self.assertTrue(0.0 <= s < e <= 1.0, (fid, s, e))
        # tube closes first: side R -> lid -> side L
        self.assertLessEqual(win("side_r")[1], win("lid_left")[1])
        self.assertLessEqual(win("lid_left")[1], win("side_l")[1])
        # the drop-down walls are still OPEN at 50 %: their window starts after the half-way point
        for fid in ("back", "front"):
            self.assertGreaterEqual(win(fid)[0], 0.50, fid)
        # lock flaps drop after the walls stand, and the handle locks last (hook ends at 1.0)
        for fid in ("lid_back_flap", "lid_front_flap"):
            self.assertGreaterEqual(win(fid)[0], max(win("back")[1], win("front")[1]) - 1e-9, fid)
        self.assertGreaterEqual(win("wing_l")[0], win("lid_left")[1] - 0.05)
        self.assertGreaterEqual(win("grip")[0], win("wing_l")[1] - 1e-9)
        self.assertGreaterEqual(win("hook")[0], win("grip")[1] - 1e-9)
        self.assertEqual(win("hook")[1], max(win(k)[1] for k in f if f[k].get("hinge")))  # handle locks last
        # dust flaps fold after their own side wall is standing
        self.assertGreaterEqual(win("dust_rb")[0], win("side_r")[0])
        self.assertGreaterEqual(win("dust_lb")[0], win("side_l")[0])

    def test_3d_half_fold_shows_open_front_and_back(self):
        w = _world(self.doc, 0.5)
        Hm = self.Hm
        # body tube is closed: side walls up, lid flat on top at Hm
        for fid in ("side_r", "side_l"):
            z0, z1 = _rng(w[fid], 2)
            self.assertAlmostEqual(z0, 0.0, delta=0.01, msg=fid)
            self.assertAlmostEqual(z1, Hm, delta=0.01, msg=fid)
        lz0, lz1 = _rng(w["lid_top"], 2)
        self.assertAlmostEqual(lz0, Hm, delta=0.01)
        self.assertAlmostEqual(lz1, Hm, delta=0.01)
        # BOTH end walls are still flat on the floor, folded OPEN outside the box
        for fid in ("back", "front"):
            z0, z1 = _rng(w[fid], 2)
            self.assertAlmostEqual(z0, 0.0, delta=0.01, msg=fid)
            self.assertAlmostEqual(z1, 0.0, delta=0.01, msg=fid)
        # the lid end lock flaps are not yet folded down (flat, sticking out at lid height)
        for fid in ("lid_back_flap", "lid_front_flap"):
            z0, z1 = _rng(w[fid], 2)
            self.assertAlmostEqual(z0, Hm, delta=1.5, msg=fid)     # nudge is mid-interpolation at s=0.5
            self.assertAlmostEqual(z1, Hm, delta=1.5, msg=fid)
            self.assertGreater(_rng(w[fid], 1)[1] - _rng(w[fid], 1)[0], self.ld["lf"])   # still sticking out
        # wings are mid-rise: taller than the lid but below full height
        wz0, wz1 = _rng(w["wing_l"], 2)
        self.assertGreater(wz1, Hm + 5.0)
        self.assertLess(wz1, Hm + self.hd["hl"] - 5.0)
        # at 85 %: walls stand, lock flaps are coming down, grip done, hook still folding
        w85 = _world(self.doc, 0.85)
        for fid in ("back", "front"):
            z0, z1 = _rng(w85[fid], 2)
            self.assertAlmostEqual(z0, 0.0, delta=0.01, msg=fid)
            self.assertAlmostEqual(z1, Hm, delta=0.01, msg=fid)
        for fid in ("lid_back_flap", "lid_front_flap"):
            z0, z1 = _rng(w85[fid], 2)
            self.assertAlmostEqual(z1, Hm, delta=0.3, msg=fid)         # hinged at the lid edge (nudge mid-way)
            self.assertLess(z0, Hm - 30.0, fid)                      # mostly down
            self.assertGreater(z0, Hm - self.ld["lf"] - self.ld["tab_h"] - 1.0, fid)
        gz0, gz1 = _rng(w85["grip"], 2)
        self.assertAlmostEqual(gz0, Hm + self.hd["hc"], delta=0.01)
        # hook is still swinging down behind wing R (beyond its plane)
        hx0, hx1 = _rng(w85["hook"], 0)
        wxs = [_rng(w85["wing_l"], 0)[0], _rng(w85["wing_r"], 0)[0]]
        self.assertLess(max(hx0, hx1), min(wxs) - 0.8)

    def test_all_presets_build_clean_geometry(self):
        for (L, W, H) in ((240, 200, 120), (220, 220, 130), (280, 240, 140), (200, 170, 100)):
            with self.subTest(size=(L, W, H)):
                doc = _doc(L, W, H)
                self.assertTrue(doc.get("ok"))
                fs = {f["id"]: f for f in doc["model"]["faces"]}
                holes = doc["layers"]["holes"]
                self.assertEqual(len(holes), 2)
                for h in holes:
                    poly = [(p[0], -p[1]) for p in fs[h["face"]]["poly"]]     # model poly is y-up
                    for x, y in h["points"]:
                        self.assertTrue(g.point_in_poly((x, y), poly) or
                                        g._min_edge_dist((x, y), poly) < 0.05, (h["face"], x, y))


if __name__ == "__main__":
    unittest.main()
