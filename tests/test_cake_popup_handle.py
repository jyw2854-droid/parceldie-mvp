"""Regression tests for #102 cake-popup-handle-box — the 1-piece pop-up handle cake box.

2026-12-26 rebuild v2 (user feedback: "박스 손잡이가 왜 없냐 케이크 형상은 저게 맞는데 앞뒤가
열리는 형상이여야지"): the blank wraps into a tube (base | side wall R | lid | side wall L
+ ONE seam glue tab), the front and back walls are unglued DROP-DOWN end flaps hinged on the
base so the cake slides in from either end, the lid's end lock flaps drop down outside them
with lock tongues on die-cut slits, dust flaps ×4 fold in behind the end walls.

2026-12-26 handle rebuild v3 (user feedback: "손잡이 구멍도 없도 손잡이 형상은 왜 그래요?",
reference photos attachments/2026-12-25): the notched wings + grip bar + hook tab are replaced by
a clean mirror-symmetric PAIR of arched wings (wing_l / wing_r) hinged on the narrow lid strip
between them (gap g ≈ 2 mm), standing 90° face-to-face; each wing carries a real pill / stadium
FINGER HOLE (kind='handle', pierced in 2D CUT layer + 3D geometry) and the two holes coincide
1:1 at 100 % fold.  The front / back opening, lock flaps/slits, dust flaps and the single seam
glue tab are UNCHANGED from v2.  The 2-piece `cake-carrier-tall` stays as its own structure.
"""
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dieline import geometry as g  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import glue_audit as ga  # noqa: E402
from dieline import lock_slits as ls  # noqa: E402
from dieline import popularity as pop  # noqa: E402
from dieline import production_spec as spec  # noqa: E402
from dieline import structures_wave5 as w5  # noqa: E402

SLUG = "cake-popup-handle-box"
PRESETS = ((240, 200, 120), (220, 220, 130), (280, 240, 140), (200, 170, 100))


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


def _chain(by, f):
    chain = []
    cur = f
    guard = 0
    while cur is not None and cur.get("hinge") and cur.get("parent") in by and guard < 64:
        h = cur["hinge"]
        chain.append((h["a"], h["b"], math.radians(h["angle"]), cur.get("fold_s"), cur.get("fold_e")))
        cur = by[cur["parent"]]
        guard += 1
    return chain


def _world_pts(doc, fid, pts, s):
    """Folded world coordinates of arbitrary flat points on face `fid` (hinge chain + fold windows)."""
    faces = doc["model"]["faces"]
    by = {f["id"]: f for f in faces}
    chain = _chain(by, by[fid])
    out = []
    for pt in pts:
        p = (pt[0], pt[1], 0.0)
        for (a, b, ang, fs, fe) in chain:
            p = g.rot_about_axis(p, (a[0], a[1], 0.0), (b[0], b[1], 0.0), ang * _local_of(fs, fe, s))
        out.append(p)
    return out


def _world(doc, s):
    """Folded face vertices like the 3D viewer: hinge chain + fold windows + layer nudge."""
    faces = doc["model"]["faces"]
    by = {f["id"]: f for f in faces}
    out = {}
    for f in faces:
        chain = _chain(by, f)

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
        self.assertTrue(any("Finger hole" in k for k in labels))


class CakePopupHandleGeometryTests(unittest.TestCase):
    def setUp(self):
        self.doc = _doc()
        self.faces = {f["id"]: f for f in self.doc["model"]["faces"]}
        t = self.doc["params"]["t"]
        d = self.doc["dims"]["inner"]
        self.t = t
        self.Lm, self.Wm, self.Hm = d["L"] + t, d["W"] + t, d["H"] + t
        self.hd = {k: (round(v, 2) if isinstance(v, float) else v)
                   for k, v in w5.handle_dims(self.Wm, self.Lm, t).items()}
        self.ld = {k: round(v, 2) for k, v in w5.lip_dims(self.Wm, self.Hm).items()}
        self.hole_by_face = {h["face"]: h for h in self.doc["layers"]["holes"] if h.get("kind") == "handle"}

    # ---------------------------------------------------------------- structure
    def test_one_piece_tube_wrap_with_single_seam_glue_tab(self):
        m = self.doc["model"]
        self.assertEqual(len(m["parts"]), 1)                        # one blank, one part
        self.assertEqual(m["upAxis"], "z")
        for fid in ("base", "side_r", "glue", "lid_left", "lid_top", "lid_right", "lid_bot", "lid_mid",
                    "wing_l", "wing_r", "back", "front", "lid_back_flap", "lid_front_flap",
                    "dust_rb", "dust_rf", "dust_lb", "dust_lf", "side_l"):
            self.assertIn(fid, self.faces, fid)
        self.assertEqual(len(self.faces), 19)
        # the old bent grip bar / hook tab handle is gone
        for gone in ("grip", "hook"):
            self.assertNotIn(gone, self.faces)
        # tube chain: base -> side wall R -> lid -> side wall L -> glue tab (single seam)
        self.assertEqual(self.faces["side_r"]["parent"], "base")
        self.assertEqual(self.faces["lid_left"]["parent"], "side_r")
        self.assertEqual(self.faces["lid_right"]["parent"], "lid_top")
        self.assertEqual(self.faces["side_l"]["parent"], "lid_right")
        self.assertEqual(self.faces["glue"]["parent"], "side_l")
        # handle: the two arch wings are hinged directly on the lid centre strip (lid_mid)
        self.assertEqual(self.faces["wing_l"]["parent"], "lid_mid")
        self.assertEqual(self.faces["wing_r"]["parent"], "lid_mid")
        self.assertEqual([f["id"] for f in m["faces"] if f["id"] in ("wing_l", "wing_r")], ["wing_l", "wing_r"])
        # ONE glue face — the seam tab only (no corner glue tabs, no glued walls)
        self.assertEqual(self.doc["glue"]["count"], 1)
        self.assertEqual(self.doc["glue"]["faces"], ["glue"])
        self.assertTrue(self.faces["glue"].get("is_glue"))
        for fid in ("base", "side_r", "side_l", "lid_top", "back", "front", "dust_rb", "dust_rf", "wing_l", "wing_r"):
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
        holes = [h for h in self.doc["layers"]["holes"] if h.get("kind") == "lock_slit"]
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

    # ---------------------------------------------------------------- finger holes (v3)
    def test_both_wings_have_a_real_pill_finger_hole_mirrored_1to1(self):
        self.assertEqual(sorted(self.hole_by_face), ["wing_l", "wing_r"])
        hl, eh, ew, h_top, h_bot, g0 = (self.hd["hl"], self.hd["eh"], self.hd["ew"], self.hd["h_top"],
                                        self.hd["h_bot"], self.hd["g"])
        self.assertTrue(self.hd["hole"])
        # hand-sized pill on the default box
        self.assertGreaterEqual(eh, 22.0)
        self.assertGreaterEqual(ew, 70.0)
        self.assertGreater(ew, eh)
        hx0, hx1, hy0, hy1 = None, None, [], []
        for fid in ("wing_l", "wing_r"):
            h = self.hole_by_face[fid]
            self.assertEqual(h["kind"], "handle")
            self.assertTrue(h["closed"])
            self.assertGreaterEqual(len(h["points"]), 12)
            xs, ys = _rng(h["points"], 0), _rng(h["points"], 1)
            self.assertAlmostEqual(xs[1] - xs[0], eh, delta=0.05, msg=fid)      # hole height across the wing
            self.assertAlmostEqual(ys[1] - ys[0], ew, delta=0.05, msg=fid)      # hole length along the box
            hy0.append(ys[0]); hy1.append(ys[1])
            # the hole sits inside the wing face polygon (every vertex + edge midpoint inside)
            poly = [(p[0], -p[1]) for p in self.faces[fid]["poly"]]             # model poly is y-up
            for (x, y) in h["points"]:
                self.assertTrue(g.point_in_poly((x, y), poly), (fid, x, y))
                self.assertGreater(g._min_edge_dist((x, y), poly), 5.0, (fid, x, y))
        # same span along the box (y) on both wings → one hand passes straight through
        self.assertAlmostEqual(hy0[0], hy0[1], delta=0.01)
        self.assertAlmostEqual(hy1[0], hy1[1], delta=0.01)
        # mirrored about the lid centre line: equal hinge distance, g apart
        hL = _rng(self.hole_by_face["wing_l"]["points"], 0)
        hR = _rng(self.hole_by_face["wing_r"]["points"], 0)
        xL = self.faces["wing_l"]["hinge"]["a"][0]
        xR = self.faces["wing_r"]["hinge"]["a"][0]
        self.assertAlmostEqual(xR - xL, g0, delta=0.01)
        self.assertGreaterEqual(g0, 2.0)                                   # narrow slit between the wings
        self.assertLessEqual(g0, 4.0)
        self.assertAlmostEqual(xL - hL[1], hR[0] - xR, delta=0.01)        # same h_bot on both wings
        self.assertAlmostEqual(xL - hL[0], hR[1] - xR, delta=0.01)
        self.assertAlmostEqual(xL - hL[1], h_bot, delta=0.02)
        # solid bands: top grip band (wing top → hole top) and bottom band (hinge → hole bottom)
        xa, xb = _rng(self.faces["wing_l"]["poly"], 0)[0], _rng(self.faces["wing_r"]["poly"], 0)[1]
        self.assertAlmostEqual(hL[0] - xa, h_top, delta=0.02)             # wing-L top band
        self.assertAlmostEqual(xb - hR[1], h_top, delta=0.02)             # wing-R top band
        self.assertAlmostEqual(xL - xa, hl, delta=0.02)
        self.assertGreaterEqual(h_top, 18.0)                               # does not tear when carried
        self.assertLessEqual(h_top, 28.05)
        self.assertGreaterEqual(h_bot, 12.0)
        # side margins solid too (compare in the flat y-down frame of the hole layer)
        wly = sorted(-p[1] for p in self.faces["wing_l"]["poly"])
        self.assertGreaterEqual(hy0[0] - wly[0], 10.0)
        self.assertGreaterEqual(wly[-1] - hy1[0], 10.0)

    def test_2d_cut_layer_shows_both_finger_holes_as_closed_red_cuts(self):
        layer_holes = self.doc["layers"]["holes"]
        finger = [h for h in layer_holes if h.get("kind") == "handle"]
        self.assertEqual(len(finger), 2)
        self.assertEqual(sorted(h["face"] for h in finger), ["wing_l", "wing_r"])
        for h in finger:
            self.assertTrue(h["closed"])
            self.assertTrue(h["hole"])
            self.assertEqual(h["part"], "main")
            self.assertGreater(abs(g.poly_area([tuple(p) for p in h["points"]])), 500.0)   # real opening
        # the cut layer also carries the two wing outlines; the closed blank outline stays 1 loop
        cut = self.doc["layers"]["cut"]
        self.assertEqual(len([c for c in cut if c.get("closed", True)]), 1)
        self.assertEqual(len([c for c in cut if not c.get("closed", True)]), 2)
        # holes are mirrored in 2D about the lid centre line
        fa = [h for h in finger if h["face"] == "wing_l"][0]
        fb = [h for h in finger if h["face"] == "wing_r"][0]
        ax, ay = _rng(fa["points"], 0), _rng(fa["points"], 1)
        bx, by = _rng(fb["points"], 0), _rng(fb["points"], 1)
        self.assertAlmostEqual(ax[0] + bx[1], ax[1] + bx[0], delta=0.05)   # same mirror axis
        self.assertAlmostEqual(ay[0], by[0], delta=0.01)
        self.assertAlmostEqual(ay[1], by[1], delta=0.01)

    def test_3d_full_fold_finger_holes_line_up_1to1_through_both_wings(self):
        w = _world(self.doc, 1.0)
        Hm, g0 = self.Hm, self.hd["g"]
        hl, eh, h_top, h_bot = self.hd["hl"], self.hd["eh"], self.hd["h_top"], self.hd["h_bot"]
        # both wings stand vertical, hl tall, g apart, facing each other across the lid centre
        wl = _world_pts(self.doc, "wing_l", [(p[0], -p[1]) for p in self.faces["wing_l"]["poly"]], 1.0)
        wr = _world_pts(self.doc, "wing_r", [(p[0], -p[1]) for p in self.faces["wing_r"]["poly"]], 1.0)
        self.assertAlmostEqual(_rng(wl, 0)[0], _rng(wl, 0)[1], delta=0.01)     # vertical plane
        self.assertAlmostEqual(_rng(wr, 0)[0], _rng(wr, 0)[1], delta=0.01)
        px_l = _rng(wl, 0)[0]
        px_r = _rng(wr, 0)[0]
        self.assertAlmostEqual(abs(px_l - px_r), g0, delta=0.01)               # standing g apart
        for pts, name in ((wl, "wing_l"), (wr, "wing_r")):
            self.assertAlmostEqual(_rng(pts, 2)[0], Hm, delta=0.01, msg=name)  # hinged on the lid
            self.assertAlmostEqual(_rng(pts, 2)[1], Hm + hl, delta=0.01, msg=name)
        # world hole outlines: identical (y, z) rectangle on both wings, 1:1
        hole_w = {}
        for fid in ("wing_l", "wing_r"):
            pts = [(p[0], -p[1]) for p in self.hole_by_face[fid]["points"]]      # model holes are y-up
            hole_w[fid] = _world_pts(self.doc, fid, pts, 1.0)
        self.assertAlmostEqual(_rng(hole_w["wing_l"], 0)[0], px_l, delta=0.01)
        self.assertAlmostEqual(_rng(hole_w["wing_r"], 0)[0], px_r, delta=0.01)
        for k, nm in ((1, "y"), (2, "z")):
            a = _rng(hole_w["wing_l"], k)
            b = _rng(hole_w["wing_r"], k)
            self.assertAlmostEqual(a[0], b[0], delta=0.01, msg=nm)
            self.assertAlmostEqual(a[1], b[1], delta=0.01, msg=nm)
        # height span = h_bot above the lid → h_bot + eh, top band h_top to the wing top
        zlo, zhi = _rng(hole_w["wing_l"], 2)
        self.assertAlmostEqual(zlo, Hm + h_bot, delta=0.02)
        self.assertAlmostEqual(zhi, Hm + h_bot + eh, delta=0.02)
        self.assertAlmostEqual(Hm + hl - zhi, h_top, delta=0.02)
        self.assertGreaterEqual(Hm + hl - zhi, 18.0)
        ylo, yhi = _rng(hole_w["wing_l"], 1)
        self.assertAlmostEqual(yhi - ylo, self.hd["ew"], delta=0.02)
        # the handle is the tallest point of the folded box
        allz = [p[2] for pts in w.values() for p in pts]
        self.assertAlmostEqual(max(allz), Hm + hl, delta=0.02)

    def test_3d_mid_fold_shows_clean_arch_wings_rising_with_holes(self):
        # at s = 0.5 wings are part-way up (both symmetric), at 0.85 fully standing with both holes
        w50 = _world(self.doc, 0.5)
        Hm = self.Hm
        for fid in ("wing_l", "wing_r"):
            z0, z1 = _rng(w50[fid], 2)
            self.assertAlmostEqual(z0, Hm, delta=0.05)
            self.assertGreater(z1, Hm + 20.0, fid)
            self.assertLess(z1, Hm + self.hd["hl"] - 5.0, fid)
        h50 = {fid: _world_pts(self.doc, fid, [(p[0], -p[1]) for p in self.hole_by_face[fid]["points"]], 0.5)
               for fid in ("wing_l", "wing_r")}
        for k in (1, 2):
            self.assertAlmostEqual(_rng(h50["wing_l"], k)[0], _rng(h50["wing_r"], k)[0], delta=0.02)
            self.assertAlmostEqual(_rng(h50["wing_l"], k)[1], _rng(h50["wing_r"], k)[1], delta=0.02)
        w85 = _world(self.doc, 0.85)
        for fid in ("wing_l", "wing_r"):
            z0, z1 = _rng(w85[fid], 2)
            self.assertAlmostEqual(z0, Hm, delta=0.01, msg=fid)
            self.assertAlmostEqual(z1, Hm + self.hd["hl"], delta=0.01, msg=fid)

    def test_handle_height_and_grip_band_hold_on_every_preset(self):
        peaks = []
        for (L, W, H) in PRESETS:
            d = _doc(L, W, H)
            t = d["params"]["t"]
            Wm, Lm, Hm = W + t, L + t, H + t
            hd = w5.handle_dims(Wm, Lm, t)
            self.assertTrue(hd["hole"], (L, W, H))
            self.assertGreaterEqual(hd["hl"], 60.0, (L, W, H))           # tall carry arch
            self.assertGreaterEqual(hd["h_top"], 18.0, (L, W, H))        # solid grip band
            self.assertGreaterEqual(hd["h_bot"], 14.0, (L, W, H))
            self.assertGreaterEqual(hd["eh"], 22.0, (L, W, H))
            self.assertGreaterEqual(hd["ew"], 75.0, (L, W, H))
            # the handle fits inside the lid panel: 2·hl + g + 2·side margin <= Wm
            self.assertLessEqual(2.0 * hd["hl"] + hd["g"] + 2.0 * hd["side_m"], Wm + 0.01, (L, W, H))
            # the wing fits inside the lid length
            self.assertLessEqual(hd["Lw"] + 8.0, Lm + 0.01, (L, W, H))
            w = _world(d, 1.0)
            zmax = max(p[2] for pts in w.values() for p in pts)
            peaks.append(round(zmax - Hm, 2))
            self.assertAlmostEqual(zmax - Hm, round(hd["hl"], 2), delta=0.02)
            # both finger holes exist and line up in 3D on every preset
            hol = [h for h in d["layers"]["holes"] if h.get("kind") == "handle"]
            self.assertEqual(sorted(h["face"] for h in hol), ["wing_l", "wing_r"])
            wz = []
            for h in hol:
                hp = _world_pts(d, h["face"], [(p[0], -p[1]) for p in h["points"]], 1.0)
                wz.append((_rng(hp, 1), _rng(hp, 2)))
            self.assertAlmostEqual(wz[0][0][0], wz[1][0][0], delta=0.01)
            self.assertAlmostEqual(wz[0][1][1], wz[1][1][1], delta=0.01)
        self.assertGreater(peaks[2], peaks[1])                     # 280×240×140 > 220×220×130
        self.assertGreater(peaks[1], peaks[0])                     # 220×220×130 > 240×200×120 (handle spans W)
        self.assertGreater(peaks[0], peaks[3])                     # 240×200×120 > 200×170×100

    def test_finger_holes_stay_inside_wings_across_many_sizes(self):
        sizes = [(60, 60, 60), (100, 80, 60), (240, 200, 120), (300, 300, 160), (150, 150, 230),
                 (170, 170, 90), (400, 250, 120), (120, 320, 80), (40, 40, 40), (2500, 500, 200),
                 (500, 120, 120), (80, 400, 100)]
        for (L, W, H) in sizes:
            with self.subTest(size=(L, W, H)):
                doc = _doc(L, W, H)
                self.assertTrue(doc.get("ok"))
                fs = {f["id"]: f for f in doc["model"]["faces"]}
                hs = [h for h in doc["layers"]["holes"] if h.get("kind") == "handle"]
                for h in hs:
                    poly = [(p[0], -p[1]) for p in fs[h["face"]]["poly"]]   # model poly y-up
                    for x, y in h["points"]:
                        self.assertTrue(g.point_in_poly((x, y), poly), (h["face"], L, W, H, x, y))
                        self.assertGreater(g._min_edge_dist((x, y), poly), 1.0, (h["face"], L, W, H, x, y))

    # ---------------------------------------------------------------- 2D cut lines & labels
    def test_cut_layers_carry_the_two_wing_cut_outs(self):
        cut = self.doc["layers"]["cut"]
        opens = [c for c in cut if not c.get("closed", True)]
        self.assertEqual(len(opens), 2)                             # wing-L cut + wing-R cut
        xL = self.faces["wing_l"]["hinge"]["a"][0]
        xR = self.faces["wing_r"]["hinge"]["a"][0]
        for c, fid, xh in zip(opens, ("wing_l", "wing_r"), (xL, xR)):
            self.assertEqual(c["kind"], "cut")
            self.assertGreaterEqual(len(c["points"]), 12)
            cut_pts = set((round(p[0], 2), round(-p[1], 2)) for p in c["points"])   # model faces are y-up
            self.assertEqual(len(c["points"]), len(cut_pts))                         # no duplicate vertices
            self.assertAlmostEqual(c["points"][0][0], xh, delta=0.01)                # starts at hinge top
            self.assertAlmostEqual(c["points"][-1][0], xh, delta=0.01)               # ends at hinge bottom
            face_pts = set((round(p[0], 2), round(p[1], 2)) for p in self.faces[fid]["poly"])
            self.assertEqual(cut_pts, face_pts)                    # cut line = exact wing outline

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
        # no label box sits on top of a finger hole (flat y-down layer coords)
        for h in [x for x in self.doc["layers"]["holes"] if x.get("kind") == "handle"]:
            hx0, hx1 = _rng(h["points"], 0)
            hy0, hy1 = _rng(h["points"], 1)
            for (txt, x0, y0, x1, y1) in boxes:
                self.assertFalse(not (x1 <= hx0 or hx1 <= x0 or y1 <= hy0 or hy1 <= y0), (txt, h["face"]))
        texts = [a["text"] for a in ann]
        for need in ("LID", "WING", "LID FLAP", "FRONT WALL", "BACK WALL", "SIDE WALL",
                     "DUST FLAP", "GLUE"):
            self.assertIn(need, texts)
        self.assertEqual(texts.count("WING"), 2)

    # ---------------------------------------------------------------- fold order & 3D states
    def test_fold_order_opens_front_back_at_half_and_closes_walls_last(self):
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
        # lock flaps drop after the walls stand, and they close last (end at 1.0)
        for fid in ("lid_back_flap", "lid_front_flap"):
            self.assertGreaterEqual(win(fid)[0], max(win("back")[1], win("front")[1]) - 1e-9, fid)
        self.assertEqual(max(win("lid_back_flap")[1], win("lid_front_flap")[1]),
                         max(win(k)[1] for k in f if f[k].get("hinge")))
        # the wings rise together and finish before the end walls stand
        self.assertEqual(win("wing_l"), win("wing_r"))
        self.assertGreaterEqual(win("wing_l")[0], win("lid_left")[1] - 0.05)
        self.assertLessEqual(win("wing_l")[1], win("front")[1] + 1e-9)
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
        # at 85 %: walls stand, lock flaps are coming down, wings fully standing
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

    def test_all_presets_build_clean_geometry(self):
        for (L, W, H) in PRESETS:
            with self.subTest(size=(L, W, H)):
                doc = _doc(L, W, H)
                self.assertTrue(doc.get("ok"))
                fs = {f["id"]: f for f in doc["model"]["faces"]}
                holes = doc["layers"]["holes"]
                self.assertEqual(len(holes), 4)              # 2 finger holes + 2 lock slits
                for h in holes:
                    poly = [(p[0], -p[1]) for p in fs[h["face"]]["poly"]]     # model poly is y-up
                    for x, y in h["points"]:
                        self.assertTrue(g.point_in_poly((x, y), poly) or
                                        g._min_edge_dist((x, y), poly) < 0.05, (h["face"], x, y))


class CakePopupPetFilmTests(unittest.TestCase):
    """2026-12-26 user feedback: "뚫린곳에 투명 비닐같은거 붙지 않냐" — clear PET window film patch
    on the lid underside backing the opening left when the two handle wings lift up."""

    def setUp(self):
        self.doc = _doc()
        self.fs = {f["id"]: f for f in self.doc["model"]["faces"]}
        self.fp = self.doc["model"]["filmPatches"][0]
        self.fl = self.doc["layers"]["film"][0]
        self.Hm = self.doc["dims"]["mfg"]["H"]

    @staticmethod
    def _flat(fs, fid):
        return [(p[0], -p[1]) for p in fs[fid]["poly"]]     # model poly y-up -> flat sheet y-down

    def _lid_bounds(self, doc):
        fs = {f["id"]: f for f in doc["model"]["faces"]}
        lx0 = min(p[0] for p in self._flat(fs, "lid_left"))
        lx1 = max(p[0] for p in self._flat(fs, "lid_right"))
        ly1 = max(p[1] for p in self._flat(fs, "lid_bot"))
        return lx0, 0.0, lx1, ly1

    def _opening_bbox(self, doc):
        fs = {f["id"]: f for f in doc["model"]["faces"]}
        pts = self._flat(fs, "wing_l") + self._flat(fs, "wing_r")
        return (min(p[0] for p in pts), min(p[1] for p in pts),
                max(p[0] for p in pts), max(p[1] for p in pts))

    # ---------------------------------------------------------------- 2D film dimensions
    def test_film_patch_covers_wing_opening_with_9mm_glue_border(self):
        self.assertEqual(self.fl["kind"], "pet_window_film")
        self.assertEqual(self.fl["label"], "PET WINDOW FILM")
        self.assertEqual(self.fl["face"], "lid_left")
        self.assertTrue(self.fl["closed"])
        ox0, oy0, ox1, oy1 = self._opening_bbox(self.doc)
        xs = [p[0] for p in self.fl["points"]]
        ys = [p[1] for p in self.fl["points"]]
        self.assertEqual(len(self.fl["points"]), 4)
        self.assertAlmostEqual(min(xs), ox0 - 9.0, delta=0.02)
        self.assertAlmostEqual(max(xs), ox1 + 9.0, delta=0.02)
        self.assertAlmostEqual(min(ys), oy0 - 9.0, delta=0.02)
        self.assertAlmostEqual(max(ys), oy1 + 9.0, delta=0.02)
        self.assertEqual(self.fl["margin"], 9.0)
        self.assertAlmostEqual(self.fl["w"], round(max(xs) - min(xs), 2), delta=0.011)
        self.assertAlmostEqual(self.fl["h"], round(max(ys) - min(ys), 2), delta=0.011)
        self.assertAlmostEqual(self.fl["w"], 165.08, delta=0.05)
        self.assertAlmostEqual(self.fl["h"], 177.38, delta=0.05)
        # the film sits on the lid panel only (never over a crease / onto another panel)
        lx0, ly0, lx1, ly1 = self._lid_bounds(self.doc)
        self.assertGreaterEqual(min(xs), lx0 - 1e-6)
        self.assertLessEqual(max(xs), lx1 + 1e-6)
        self.assertGreaterEqual(min(ys), ly0 - 1e-6)
        self.assertLessEqual(max(ys), ly1 + 1e-6)
        # the formula table documents the film
        self.assertTrue(any("PET window film" in k for k, _ in g.STRUCTURES[SLUG]["formulas"]))

    def test_film_border_clamps_to_lid_and_never_leaves_the_panel(self):
        cfgs = [(p, "eflute") for p in PRESETS] + [
            ((240, 200, 120), "bflute"), ((240, 200, 120), "cflute"), ((240, 200, 120), "fc350"),
            ((100, 80, 60), "eflute"), ((300, 300, 160), "eflute"), ((150, 150, 230), "eflute"),
            ((400, 250, 120), "eflute"), ((120, 320, 80), "eflute"), ((40, 40, 40), "eflute")]
        for (L, W, H), board in cfgs:
            with self.subTest(size=(L, W, H), board=board):
                doc = _doc(L, W, H, board=board)
                fl = doc["layers"]["film"][0]
                xs = [p[0] for p in fl["points"]]
                ys = [p[1] for p in fl["points"]]
                lx0, ly0, lx1, ly1 = self._lid_bounds(doc)
                self.assertGreaterEqual(min(xs), lx0 - 1e-6)
                self.assertLessEqual(max(xs), lx1 + 1e-6)
                self.assertGreaterEqual(min(ys), ly0 - 1e-6)
                self.assertLessEqual(max(ys), ly1 + 1e-6)
                ox0, oy0, ox1, oy1 = self._opening_bbox(doc)
                self.assertLessEqual(min(xs), ox0 - fl["margin"] + 0.02)
                self.assertGreaterEqual(max(xs), ox1 + fl["margin"] - 0.02)
                self.assertLessEqual(min(ys), oy0 - fl["margin"] + 0.02)
                self.assertGreaterEqual(max(ys), oy1 + fl["margin"] - 0.02)
                self.assertGreaterEqual(fl["margin"], 4.0)       # border never collapses to nothing
                self.assertLessEqual(fl["margin"], 9.0)
                self.assertAlmostEqual(fl["w"], round(max(xs) - min(xs), 2), delta=0.011)
                self.assertAlmostEqual(fl["h"], round(max(ys) - min(ys), 2), delta=0.011)

    def test_film_label_states_text_and_size_and_never_collides(self):
        ann = [a for a in self.doc["layers"]["annotations"] if a["kind"] == "film_label"]
        self.assertEqual(len(ann), 1)
        a = ann[0]
        self.assertEqual(a["text"], "PET WINDOW FILM")
        self.assertIn("165.1 × 177.4 mm", a["sub"])
        self.assertIn("glue 9.0 mm", a["sub"])
        self.assertGreaterEqual(a["size"], 1.1)
        # every size / board: the film label + its sub line stay clear of every other label box
        # and never sit on a pierced finger hole
        cfgs = [(p, "eflute") for p in PRESETS] + [
            ((240, 200, 120), "bflute"), ((240, 200, 120), "fc350"), ((100, 80, 60), "eflute"),
            ((300, 300, 160), "eflute"), ((170, 170, 90), "eflute"), ((40, 40, 40), "eflute")]
        for (L, W, H), board in cfgs:
            with self.subTest(size=(L, W, H), board=board):
                doc = _doc(L, W, H, board=board)
                boxes = []
                for an in doc["layers"]["annotations"]:
                    k = an["kind"]
                    if k == "text":
                        fs = an.get("size", 3.0) * 0.82
                        w = 0.62 * fs * len(an["text"])
                        boxes.append((an["text"], an["x"] - w / 2, an["y"] - fs * 0.74, an["x"] + w / 2, an["y"] + fs * 0.05))
                        if an.get("sub"):
                            fs2 = an.get("size", 3.0) * 0.6
                            w2 = 0.55 * fs2 * len(an["sub"])
                            boxes.append((an["sub"], an["x"] - w2 / 2, an["y"] + an.get("size", 3.0) * 0.9 - fs2 * 0.74,
                                          an["x"] + w2 / 2, an["y"] + an.get("size", 3.0) * 0.9 + fs2 * 0.05))
                    elif k == "glue_label":
                        fs = max(1.2, an.get("size", 2.2) * 0.82)
                        w = 0.62 * fs * len(an["text"])
                        boxes.append((an["text"], an["x"] - w / 2, an["y"] - fs * 0.74, an["x"] + w / 2, an["y"] + fs * 0.05))
                    elif k == "film_label":
                        fs = an.get("size", 2.4) * 0.82
                        w = 0.62 * fs * len(an["text"])
                        boxes.append((an["text"], an["x"] - w / 2, an["y"] - fs * 0.74, an["x"] + w / 2, an["y"] + fs * 0.05))
                        fs2 = an.get("size", 2.4) * 0.6
                        w2 = 0.55 * fs2 * len(an["sub"])
                        boxes.append((an["sub"], an["x"] - w2 / 2, an["y"] + an.get("size", 2.4) * 0.95 - fs2 * 0.74,
                                      an["x"] + w2 / 2, an["y"] + an.get("size", 2.4) * 0.95 + fs2 * 0.05))
                for i in range(len(boxes)):
                    for j in range(i + 1, len(boxes)):
                        x0, y0, x1, y1 = boxes[i][1:]
                        u0, v0, u1, v1 = boxes[j][1:]
                        self.assertTrue(x1 <= u0 or u1 <= x0 or y1 <= v0 or v1 <= y0,
                                        (L, W, H, boxes[i][0], boxes[j][0]))
                fl = doc["layers"]["film"][0]
                fx = [p[0] for p in fl["points"]]
                fy = [p[1] for p in fl["points"]]
                for txt, x0, y0, x1, y1 in boxes:
                    if txt == "PET WINDOW FILM" or "glue" in txt:
                        self.assertGreaterEqual(x0, min(fx))
                        self.assertLessEqual(x1, max(fx))
                        self.assertGreaterEqual(y0, min(fy))
                        self.assertLessEqual(y1, max(fy))
                for h in [x for x in doc["layers"]["holes"] if x.get("kind") == "handle"]:
                    hx0, hx1 = _rng(h["points"], 0)
                    hy0, hy1 = _rng(h["points"], 1)
                    for txt, x0, y0, x1, y1 in boxes:
                        if txt == "PET WINDOW FILM" or "glue" in txt:
                            self.assertTrue(x1 <= hx0 or hx1 <= x0 or y1 <= hy0 or hy1 <= y0, (L, W, H, txt))

    # ---------------------------------------------------------------- 2D exports
    def test_svg_pdf_dxf_show_dashed_film_guide_not_a_cut(self):
        # film rect is an annotation layer — never a cut or hole
        self.assertNotIn(self.fl["points"], [lp["points"] for lp in self.doc["layers"]["cut"]])
        self.assertNotIn(self.fl["points"], [lp["points"] for lp in self.doc["layers"]["holes"]])
        self.assertEqual(len([lp for lp in self.doc["layers"]["cut"] if lp.get("closed", True)]), 1)
        self.assertEqual(len([lp for lp in self.doc["layers"]["cut"] if not lp.get("closed", True)]), 2)
        self.assertEqual(len(self.doc["layers"]["holes"]), 4)
        svg = ex.to_svg(self.doc)
        self.assertIn(b'data-layer="FILM"', svg)
        self.assertIn(b'stroke-dasharray="2.4 1.5"', svg)
        self.assertIn(b"PET WINDOW FILM", svg)
        self.assertIn("165.1 × 177.4 mm".encode("utf-8"), svg)
        self.assertIn(b'id="film"', svg)
        svg_s = svg.decode("utf-8")
        # the FILM wash sits UNDER the CREASE / CUT layers so the wing cut-outs and finger holes
        # are never washed out by the film fill
        self.assertLess(svg_s.index('id="film"'), svg_s.index('id="fold"'))
        self.assertLess(svg_s.index('id="film"'), svg_s.index('id="cut"'))
        self.assertIn(b"PET WINDOW FILM", ex.to_pdf(self.doc))
        self.assertIn(b"PET WINDOW FILM", ex.to_ai(self.doc))
        dxf = ex.to_dxf(self.doc)
        self.assertIn(b"PET WINDOW FILM", dxf)
        self.assertIn(b"\nFILM\n", dxf)
        # the free preview PNG keeps the tag but drops the w × h subtitle (dimension-clean free PNG)
        pa = [a for a in ex.preview_annotations(self.doc) if a["kind"] == "film_label"]
        self.assertEqual(len(pa), 1)
        self.assertEqual(pa[0]["text"], "PET WINDOW FILM")
        self.assertFalse(pa[0].get("sub"))
        png = ex.to_preview_png(self.doc)
        self.assertTrue(png.startswith(b"\x89PNG"))
        # other structures carry no film layer / patch
        mailer = g.build_dieline("mailer-box", 200, 150, 50, board="eflute")
        self.assertEqual(mailer["layers"].get("film"), [])
        self.assertNotIn("filmPatches", mailer["model"])

    # ---------------------------------------------------------------- 3D film data
    def test_3d_film_patch_data_rides_the_lid_and_covers_the_opening(self):
        self.assertEqual(len(self.doc["model"]["filmPatches"]), 1)
        fp = self.fp
        self.assertEqual(fp["id"], "pet_window_film")
        self.assertEqual(fp["kind"], "pet")
        self.assertEqual(fp["face"], "lid_left")
        self.assertEqual(len(fp["points"]), 4)
        # same rectangle as the 2D guide (y flipped to the y-up model frame)
        self.assertEqual([[p[0], -p[1]] for p in fp["points"]], self.fl["points"])
        self.assertAlmostEqual(fp["w"], self.fl["w"], delta=0.011)
        self.assertAlmostEqual(fp["h"], self.fl["h"], delta=0.011)
        # the two wing cut-outs are the opening the film backs
        self.assertEqual(len(fp["openings"]), 2)
        for op, fid in zip(fp["openings"], ("wing_l", "wing_r")):
            self.assertEqual(op, self.fs[fid]["poly"])
        # hidden at the 0 % flat blank, fully in by 50 %, still on at 85 % / 100 %
        self.assertGreater(fp["show_s"], 0.0)
        self.assertLess(fp["show_s"], fp["full_s"])
        self.assertLessEqual(fp["full_s"], 0.5)
        self.assertGreaterEqual(fp["show_s"], 0.40 - 1e-9)     # wings start lifting at 0.40
        # on the lid plane: z = Hm once the tube has closed (50 %, 85 %, 100 %), flat z = 0 at 0 %
        for s in (0.5, 0.85, 1.0):
            wp = _world_pts(self.doc, fp["face"], fp["points"], s)
            for p in wp:
                self.assertAlmostEqual(p[2], self.Hm, delta=0.02, msg=(s, p))
        w0 = _world_pts(self.doc, fp["face"], fp["points"], 0.0)
        for p in w0:
            self.assertAlmostEqual(p[2], 0.0, delta=1e-6)
        # at 100 % the patch stays inside the lid footprint (the whole lid panel Wm × Lm)
        w1 = _world_pts(self.doc, fp["face"], fp["points"], 1.0)
        wm = self.doc["dims"]["mfg"]["W"]
        lm = self.doc["dims"]["mfg"]["L"]
        self.assertGreaterEqual(min(p[0] for p in w1), -0.02)
        self.assertLessEqual(max(p[0] for p in w1), wm + 0.02)
        self.assertGreaterEqual(min(p[1] for p in w1), -lm - 0.02)
        self.assertLessEqual(max(p[1] for p in w1), 0.02)
        # every preset carries the 3D patch too
        for (L, W, H) in PRESETS:
            d = _doc(L, W, H)
            self.assertEqual(len(d["model"]["filmPatches"]), 1)
            self.assertEqual(d["layers"]["film"][0]["kind"], "pet_window_film")

    def test_viewers_and_2d_renderer_handle_the_film(self):
        root = ROOT
        js = os.path.join(root, "static", "js")
        def _read(name):
            with open(os.path.join(js, name), encoding="utf-8") as fh:
                return fh.read()
        pbr = _read("fold-pbr.js")
        lite = _read("three-lite.js")
        gen = _read("generator.js")
        self.assertIn("filmPatches", pbr)
        self.assertIn("_petFilmMaterial", pbr)
        self.assertIn("_buildFilms", pbr)
        self.assertIn("filmPatches", lite)
        self.assertIn("_drawFilmPatches", lite)
        self.assertIn("film_label", gen)
        self.assertIn("data-layer': 'film'", gen)


if __name__ == "__main__":
    unittest.main()
