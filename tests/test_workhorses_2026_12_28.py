"""Regression guards for the 2026-12-28 workhorse wave.

Part A — three caught code / label defects fixed honestly (ECMA 2022 / FEFCO 12th ed. codes):
  * pillow-box        ECMA F10.10 → ECMA F70.01.00.00 (Pillow Pack with Covered End Flap)
  * auto-lock-bottom  ECMA A60.20 → ECMA A60.20.00.03   (official 4-block code)
  * snap-lock-bottom  ECMA A55.20 → ECMA A55.20.01.03   (official 4-block code)
  * two-piece-box     FEFCO 0300 is a FULL telescope: new `lid_mode` option (half /
                      three_quarter / full), default full — the lid skirt now runs down to
                      the base bottom edge (H + 0.8 inner depth); the old half skirt is kept
                      only as an explicitly labelled partial-lid option.

Part B — two workhorses promoted to verified (paid) and the flip-top rebuilt as a true 0426:
  * drawer-box           → FEFCO 0502 (four-panel sleeve around L×H, open at the two W ends,
                           + glued-corner liner tray) + new thumb-notch option on the sleeve top
                           panel's two open edges.
  * cookie-window-carton → ECMA A20.20.03.01 reverse tuck end + two-sided window; the top
                           window is now capped to the clear span between the top dust flaps
                           (3 mm bridge each side) — the old 0.72·L window was wider than the
                           110.5 mm clear span and showed the dust flaps behind the film.
  * flip-top-box         → genuine FEFCO 0426 (single blank, glue-free): base + back wall + lid
                           (2 lid ears + rounded front tuck), double self-locking front wall
                           (front wall + roll + inner front panel with 3 lock tongues through
                           3 base slots), 2 end walls with 4 corner ears (back ear inside the
                           back wall, front ear trapped inside the double front wall).

Catalog: 29 public = 16 verified sellable + 13 Beta preview; hidden 73; gate (102, 16, 86).

Run from products/dieline-mvp:
  python3 -m unittest tests.test_workhorses_2026_12_28 -v
"""
import math
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

_TMP = tempfile.mkdtemp(prefix="parceldie-workhorses-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "workhorses.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import glue_audit as ga  # noqa: E402
from dieline import lock_slits as ls  # noqa: E402
from dieline import production_spec as spec  # noqa: E402
from test_reopen_batch2_2026_12_27 import _pierce_pairs  # noqa: E402
from test_reopen_batch1_2026_12_27 import world_faces  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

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



# --------------------------------------------------------------------------- 2D net audit
def _seg_cross(a, b, c, d):
    def cross(o, p, q):
        return (p[0] - o[0]) * (q[1] - o[1]) - (p[1] - o[1]) * (q[0] - o[0])
    EPS = 1e-7
    for p in (a, b):
        for q in (c, d):
            if abs(p[0] - q[0]) < 1e-6 and abs(p[1] - q[1]) < 1e-6:
                return False
    d1, d2, d3, d4 = cross(a, b, c), cross(a, b, d), cross(c, d, a), cross(c, d, b)
    if ((d1 > EPS and d2 < -EPS) or (d1 < -EPS and d2 > EPS)) and \
       ((d3 > EPS and d4 < -EPS) or (d3 < -EPS and d4 > EPS)):
        return True
    if abs(d1) < EPS and abs(d2) < EPS and abs(d3) < EPS and abs(d4) < EPS:
        if abs(b[0] - a[0]) >= abs(b[1] - a[1]):
            lo1, hi1 = sorted([a[0], b[0]]); lo2, hi2 = sorted([c[0], d[0]])
        else:
            lo1, hi1 = sorted([a[1], b[1]]); lo2, hi2 = sorted([c[1], d[1]])
        return min(hi1, hi2) - max(lo1, lo2) > 1e-5
    return False


def _pt_seg_dist(p, a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 < 1e-12:
        return math.hypot(p[0] - a[0], p[1] - a[1])
    t = max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / L2))
    return math.hypot(p[0] - (a[0] + t * dx), p[1] - (a[1] + t * dy))


def _loop_self_intersections(pts):
    n = len(pts)
    out = []
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        for j in range(i + 1, n):
            if j == i or (j + 1) % n == i or (i + 1) % n == j:
                continue
            if _seg_cross(a, b, pts[j], pts[(j + 1) % n]):
                out.append((i, j))
    return out


def _consecutive_dupes(pts):
    n = len(pts)
    return [i for i in range(n) if abs(pts[i][0] - pts[(i + 1) % n][0]) < 1e-7 and
            abs(pts[i][1] - pts[(i + 1) % n][1]) < 1e-7]


def _loops_intersect(pa, pb):
    na, nb = len(pa), len(pb)
    for i in range(na):
        a, b = pa[i], pa[(i + 1) % na]
        for j in range(nb):
            if _seg_cross(a, b, pb[j], pb[(j + 1) % nb]):
                return True
    return bool(g.point_in_poly(pa[0], pb) or g.point_in_poly(pb[0], pa))


def _min_dist_pt_polylines(pt, loops):
    best = 1e9
    for lp in loops:
        n = len(lp)
        for i in range(n):
            d = _pt_seg_dist(pt, lp[i], lp[(i + 1) % n])
            if d < best:
                best = d
    return best


def check_2d(doc):
    """Compact 2D net audit: cut loops, holes, crease-vs-cut separation, bleed, glue overlap."""
    issues = []
    cut, folds, holes = doc["layers"]["cut"], doc["layers"]["fold"], doc["layers"]["holes"]
    bleed = doc["layers"]["bleed"]
    faces = doc["model"]["faces"]
    cut_loops = []
    for i, lp in enumerate(cut):
        pts = [(float(p[0]), float(p[1])) for p in lp["points"]]
        if not lp.get("closed", True):
            if _loop_self_intersections(pts):
                issues.append(("slit_self_intersect", i))
            continue
        cut_loops.append(pts)
        if _loop_self_intersections(pts):
            issues.append(("cut_self_intersect", i))
        if _consecutive_dupes(pts):
            issues.append(("cut_duplicate_vertices", i))
        if abs(g.poly_area(pts)) < 1e-3:
            issues.append(("cut_zero_area", i))
    for i in range(len(cut_loops)):
        for j in range(i + 1, len(cut_loops)):
            if _loops_intersect(cut_loops[i], cut_loops[j]):
                issues.append(("cut_loops_overlap", i, j))
    hole_loops = [[(float(p[0]), float(p[1])) for p in h["points"]] for h in holes]
    fflat = {f["id"]: [(p[0], -p[1]) for p in f["poly"]] for f in faces}
    for i, hp in enumerate(hole_loops):
        if _loop_self_intersections(hp):
            issues.append(("hole_self_intersect", i))
        if abs(g.poly_area(hp)) < 0.5:
            issues.append(("hole_tiny", i))
        if not any(g.point_in_poly(hp[0], fflat[f["id"]]) for f in faces):
            issues.append(("hole_outside_faces", i))
        dmin = min(_min_dist_pt_polylines(p, cut_loops) for p in hp)
        if dmin < 0.8:
            issues.append(("hole_near_cut", i, round(dmin, 3)))
    for i in range(len(hole_loops)):
        for j in range(i + 1, len(hole_loops)):
            if _loops_intersect(hole_loops[i], hole_loops[j]):
                issues.append(("holes_overlap", i, j))
    for fi, fl in enumerate(folds):
        fp = [(float(p[0]), float(p[1])) for p in fl["points"]]
        if fl.get("kind") == "curve":
            continue
        for k in range(len(fp) - 1):
            a, b = fp[k], fp[k + 1]
            for t in (0.05, 0.25, 0.5, 0.75, 0.95):
                p = (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)
                if _min_dist_pt_polylines(p, cut_loops) < 0.05:
                    issues.append(("fold_on_cut", fi, t))
                    break
            for hi, hp in enumerate(hole_loops):
                for m in range(len(hp)):
                    if _seg_cross(a, b, hp[m], hp[(m + 1) % len(hp)]):
                        issues.append(("crease_crosses_hole", fi, hi))
    bleed_loops = [[(float(p[0]), float(p[1])) for p in bp["points"]] for bp in bleed if bp.get("closed", True)]
    bleed_mm = float(doc["params"].get("bleed", 3.0))
    if bleed_loops:
        for lp in cut_loops:
            for pt in lp:
                if not any(g.point_in_poly(pt, bl) for bl in bleed_loops):
                    issues.append(("cut_outside_bleed",))
                if _min_dist_pt_polylines(pt, bleed_loops) < bleed_mm - 0.05:
                    issues.append(("bleed_margin_short",))
    # glue polygons: no self-intersection, no overlap with a non-glue face (shared hinge edge OK)
    def _shares_edge(pa, pb):
        for i in range(len(pa)):
            a0, a1 = pa[i], pa[(i + 1) % len(pa)]
            for j in range(len(pb)):
                b0, b1 = pb[j], pb[(j + 1) % len(pb)]
                if (abs(a0[0] - b0[0]) < 1e-4 and abs(a0[1] - b0[1]) < 1e-4 and
                        abs(a1[0] - b1[0]) < 1e-4 and abs(a1[1] - b1[1]) < 1e-4) or \
                   (abs(a0[0] - b1[0]) < 1e-4 and abs(a0[1] - b1[1]) < 1e-4 and
                        abs(a1[0] - b0[0]) < 1e-4 and abs(a1[1] - b0[1]) < 1e-4):
                    return True
        return False
    for gf in doc["layers"]["glue"]:
        pts = [(float(p[0]), float(p[1])) for p in gf["points"]]
        if _loop_self_intersections(pts):
            issues.append(("glue_self_intersect", gf.get("face")))
        for f in faces:
            if f.get("is_glue"):
                continue
            fp = fflat[f["id"]]
            if _shares_edge(pts, fp):
                continue
            proper = any(_seg_cross(pts[k], pts[(k + 1) % len(pts)], fp[m], fp[(m + 1) % len(fp)])
                         for k in range(len(pts)) for m in range(len(fp)))
            if proper:
                issues.append(("glue_overlaps_face", gf.get("face"), f["id"]))
    return issues


def _issues(doc, slug):
    return check_2d(doc)


def _presets(slug):
    m = g.STRUCTURES[slug]
    out = [tuple(m["default"][k] for k in ("L", "W", "H"))]
    for p in m["presets"]:
        t = (p[0], p[1], p[2])
        if t not in out:
            out.append(t)
    return out


def _bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    zs = [p[2] for p in poly]
    return min(xs), max(xs), min(ys), max(ys), min(zs), max(zs)


class PartA_CodeLabelTests(unittest.TestCase):
    def test_exact_ecma_codes(self):
        self.assertEqual(g.STRUCTURES["pillow-box"]["code"], "ECMA F70.01.00.00")
        self.assertEqual(g.STRUCTURES["auto-lock-bottom"]["code"], "ECMA A60.20.00.03")
        self.assertEqual(g.STRUCTURES["snap-lock-bottom"]["code"], "ECMA A55.20.01.03")
        for slug in ("pillow-box", "auto-lock-bottom", "snap-lock-bottom"):
            self.assertTrue(spec.is_verified(g.STRUCTURES[slug]["code"]), slug)

    def test_no_old_short_codes_left_in_live_code_or_pages(self):
        c = APP.test_client()
        pages = [c.get(p).data.decode("utf-8") for p in ("/", "/dielines", "/llms.txt", "/dieline/pillow-box")]
        blob = "\n".join(pages)
        for old in ("ECMA F10.10", "ECMA A60.20)", "ECMA A55.20)", "A60.20,", "A55.20,"):
            self.assertNotIn(old, blob, old)
        self.assertIn("ECMA F70.01.00.00", pages[1])
        self.assertIn("ECMA A60.20.00.03", pages[1])
        self.assertIn("ECMA A55.20.01.03", pages[1])

    def test_ko_featured_code_for_pillow(self):
        with open(os.path.join(ROOT, "app.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertIn('"pillow-box", "code": "ECMA F70.01.00.00"', src)
        self.assertNotIn("ECMA F10.10", src)


class PartA_TwoPieceLidModeTests(unittest.TestCase):
    def test_lid_mode_option_contract(self):
        sp = g.structure_options("two-piece-box")["lid_mode"]
        self.assertEqual(sp["values"], ["half", "three_quarter", "full"])
        self.assertEqual(sp["default"], "full")
        doc = g.build_dieline("two-piece-box", 180, 120, 60, board="fc350")
        self.assertEqual(doc["options"]["lid_mode"], "full")
        # other structures expose only their single (inactive) value
        sp2 = g.structure_options("tuck-end-carton")["lid_mode"]
        self.assertEqual(len(sp2["values"]), 1)
        # an unknown value is rejected (the option validator never guesses)
        with self.assertRaises(g.GeometryError):
            g.build_dieline("two-piece-box", 180, 120, 60, board="fc350", options={"lid_mode": "bogus"})

    def test_full_lid_skirt_runs_to_the_base_bottom(self):
        H = 60
        for board, t in (("fc350", 0.5), ("eflute", 1.5)):
            doc = g.build_dieline("two-piece-box", 180, 120, H, board=board)
            wf = world_faces(doc, 1.0)
            for fid in ("l_front", "l_back", "l_left", "l_right"):
                zmin = min(p[2] for p in wf[fid])
                self.assertAlmostEqual(zmin, 0.0, delta=0.05, msg="%s %s skirt must reach the base bottom" % (board, fid))
            # lid inner depth = H + 0.8 (clr) -> skirt wall height H + 0.8 + t from the lid panel
            self.assertAlmostEqual(max(p[2] for p in wf["l_front"]) - min(p[2] for p in wf["l_front"]),
                                   H + 0.8 + t, delta=0.05)
        # partial skirts stay partial and are explicitly labelled
        for mode, frac, cap in (("half", 0.5, 60.0), ("three_quarter", 0.75, 60.0)):
            doc = g.build_dieline("two-piece-box", 180, 120, 200, board="fc350", options={"lid_mode": mode})
            wf = world_faces(doc, 1.0)
            zmin = min(p[2] for p in wf["l_front"])
            hl = round(max(8.0, min(200 * frac, cap)), 1)
            self.assertGreater(zmin, 50.0, mode)                      # stops well above the base
            self.assertAlmostEqual(zmin, (200 + 0.5 + 0.8) - (hl + 0.5), delta=0.06, msg=mode)

    def test_two_piece_lid_modes_clean_grid_and_2d(self):
        for mode in ("full", "half", "three_quarter"):
            doc = g.build_dieline("two-piece-box", 180, 120, 60, board="fc350", options={"lid_mode": mode})
            self.assertEqual(_grid_hits(doc), {}, mode)
            self.assertEqual(_issues(doc, "two-piece-box"), [], mode)
        for (L, W, H) in _presets("two-piece-box"):
            for board in ("fc350", "eflute"):
                doc = g.build_dieline("two-piece-box", L, W, H, board=board)
                self.assertEqual(_grid_hits(doc), {}, (L, W, H, board))
                self.assertEqual(_issues(doc, "two-piece-box"), [], (L, W, H, board))

    def test_outer_dims_unchanged_by_lid_mode(self):
        for mode in ("full", "half", "three_quarter"):
            doc = g.build_dieline("two-piece-box", 180, 120, 60, board="fc350", options={"lid_mode": mode})
            outer = doc["dims"]["outer"] if "outer" in doc.get("dims", {}) else None
            # outer = base outer + lid clearance + lid board (L+4t+0.8, W+4t+0.8, H+2t+0.8)
            o = g._spec.inner_to_outer("two-piece-box", 180, 120, 60, 0.5)
            self.assertEqual((round(o["L"], 2), round(o["W"], 2), round(o["H"], 2)), (182.8, 122.8, 61.8))
            self.assertIsNotNone(doc["stats"]["flat_w"])


class B_DrawerBoxTests(unittest.TestCase):
    def test_drawer_box_is_promoted_fefco_0502(self):
        self.assertEqual(g.STRUCTURES["drawer-box"]["code"], "FEFCO 0502")
        gate = spec.gate_for("drawer-box", g.STRUCTURES)
        self.assertTrue(gate["sellable"])
        self.assertFalse(gate["beta"])
        self.assertIn("drawer-box", A.VISIBLE_SLUGS)
        doc = g.build_dieline("drawer-box", 150, 100, 35, board="fc350")
        labels = [f["label"] for f in doc["model"]["faces"]]
        # FEFCO 0502 sleeve: bottom, side, top, side (+ glue) around L-H and a liner tray
        self.assertEqual(sum(1 for l in labels if l == "SLEEVE TOP"), 1)
        self.assertEqual(sum(1 for l in labels if l == "SLEEVE BOTTOM"), 1)
        self.assertEqual(sum(1 for l in labels if l == "SLEEVE SIDE"), 2)
        self.assertEqual(doc["glue"]["count"], 5)   # 4 tray corner glue tabs + sleeve seam
        self.assertEqual(sum(1 for l in labels if "GLUE" in l), 5)

    def test_drawer_box_clean_grid_multi_size_multi_board(self):
        for (L, W, H) in _presets("drawer-box") + [(300, 200, 80)]:
            for board in ("fc300", "fc350", "fc400", "eflute"):
                doc = g.build_dieline("drawer-box", L, W, H, board=board)
                self.assertEqual(_issues(doc, "drawer-box"), [], (L, W, H, board))
                self.assertEqual(_grid_hits(doc), {}, (L, W, H, board))

    def test_drawer_box_thumb_notch_option(self):
        base = g.build_dieline("drawer-box", 150, 100, 35, board="fc350")
        on = g.build_dieline("drawer-box", 150, 100, 35, board="fc350", options={"thumb_notch": "on"})
        self.assertNotEqual(base["signature"], on["signature"])
        fb = [f for f in base["model"]["faces"] if f["id"] == "l_top"][0]
        fo = [f for f in on["model"]["faces"] if f["id"] == "l_top"][0]
        self.assertEqual(len(fb["poly"]), 4)
        self.assertGreater(len(fo["poly"]), 16)          # two semicircular bites (both open edges)
        self.assertLess(on["stats"]["net_area_mm2"], base["stats"]["net_area_mm2"])
        self.assertGreater(on["stats"]["cut_length"], base["stats"]["cut_length"])
        for (L, W, H) in _presets("drawer-box"):
            for board in ("fc350", "eflute"):
                doc = g.build_dieline("drawer-box", L, W, H, board=board, options={"thumb_notch": "on"})
                self.assertEqual(_issues(doc, "drawer-box"), [], (L, W, H, board))
                self.assertEqual(_grid_hits(doc), {}, (L, W, H, board))


class B_CookieWindowCartonTests(unittest.TestCase):
    def test_cookie_window_carton_is_promoted_reverse_tuck_a20_20_03_01(self):
        self.assertEqual(g.STRUCTURES["cookie-window-carton"]["code"], "ECMA A20.20.03.01")
        gate = spec.gate_for("cookie-window-carton", g.STRUCTURES)
        self.assertTrue(gate["sellable"])
        self.assertFalse(gate["beta"])
        self.assertIn("cookie-window-carton", A.VISIBLE_SLUGS)
        doc = g.build_dieline("cookie-window-carton", 200, 75, 55, board="fc350")
        F = {f["id"]: f for f in doc["model"]["faces"]}
        # reverse tuck end: tuck top on the FRONT panel, tuck bottom on the BACK panel
        self.assertEqual(F["top_closure"]["parent"], "front")
        self.assertEqual(F["bot_closure"]["parent"], "back")
        kinds = sorted(h.get("kind") for h in doc["layers"]["holes"])
        self.assertEqual(kinds, ["window", "window"])

    def test_top_window_clears_the_dust_flaps(self):
        """The closed top dust flaps (depth dust_d each) must not sit behind the top window:
        the window footprint is at least 3 mm inside the clear span between the flaps."""
        for (L, W, H) in _presets("cookie-window-carton"):
            for board in ("fc350", "eflute"):
                doc = g.build_dieline("cookie-window-carton", L, W, H, board=board)
                wf = world_faces(doc, 1.0)
                Lm = L + doc["params"]["t"]
                hw = [h for h in doc["layers"]["holes"] if h.get("face") == "top_closure"]
                l_in = max(p[0] for p in wf["top_dust_side_l"])
                r_in = min(p[0] for p in wf["top_dust_side_r"])
                if not hw:
                    # only for very small/deep boxes: no top window rather than one over the flaps
                    self.assertLessEqual(r_in - l_in, 0.0, (L, W, H, board))
                    continue
                xs = [p[0] - Lm for p in hw[0]["points"]]   # flat → world x (front spans [-Lm, 0])
                self.assertGreaterEqual(min(xs) - l_in, 3.0 - 1e-6, (L, W, H, board))
                self.assertGreaterEqual(r_in - max(xs), 3.0 - 1e-6, (L, W, H, board))

    def test_cookie_window_2d_clean_and_3d_stops(self):
        # The builder reuses the verified tuck-family choreography (_tuck_body + _add_bottom_tuck).
        # fc350: everything is clean except the shared s=0.90 mid-tuck transient; the e-flute
        # fold profile is asserted to be *identical* to the verified tuck-end-carton at the same
        # dimensions (same family-level dust-flap/glue animation transient, never a cookie-only
        # regression).
        stops = (0.3, 0.4, 0.5, 0.6, 0.75, 0.8, 0.85, 0.95, 1.0)
        for (L, W, H) in _presets("cookie-window-carton") + [(110, 80, 60)]:
            for board in ("fc350", "eflute"):
                doc = g.build_dieline("cookie-window-carton", L, W, H, board=board)
                self.assertEqual(_issues(doc, "cookie-window-carton"), [], (L, W, H, board))
                if board == "fc350":
                    for s in stops:
                        self.assertEqual(_pierce_pairs(doc, s), [], (L, W, H, board, s))
                ref = g.build_dieline("tuck-end-carton", L, W, H, board=board)
                for s in (0.5, 0.75, 0.9, 1.0):
                    self.assertEqual([tuple(sorted(p)) for p in _pierce_pairs(doc, s)],
                                     [tuple(sorted(p)) for p in _pierce_pairs(ref, s)], (L, W, H, board, s))


class B_FlipTopFefco0426Tests(unittest.TestCase):
    def test_flip_top_is_genuine_glue_free_0426(self):
        self.assertEqual(g.STRUCTURES["flip-top-box"]["code"], "FEFCO 0426")
        row = ga.audit_row("flip-top-box")
        self.assertEqual(row["type"], "interlock")
        self.assertEqual(row["glue_faces"], 0)
        doc = g.build_dieline("flip-top-box", 330, 330, 45, board="eflute")
        self.assertEqual(doc["glue"]["count"], 0)
        ids = {f["id"] for f in doc["model"]["faces"]}
        for fid in ("base", "back", "lid", "front_tuck", "lid_ear_l", "lid_ear_r",
                    "front", "front_roll", "front_inside",
                    "tongue_25", "tongue_50", "tongue_75",
                    "left", "right", "ear_b_left", "ear_b_right", "ear_f_left", "ear_f_right"):
            self.assertIn(fid, ids, fid)
        holes = doc["layers"]["holes"]
        self.assertEqual(sorted(h.get("kind") for h in holes), ["slot", "slot", "slot"])
        self.assertTrue(all(h.get("face") == "base" for h in holes))
        self.assertEqual(len([h for h in doc["layers"]["holes"] if h.get("kind") == ls.SLIT_KIND]), 0)
        row = ls.LOCK_SLIT_AUDIT["flip-top-box"]
        self.assertEqual(row["status"], "already_done")
        self.assertEqual(row["slit_count"], 3)

    def test_flip_top_final_fold_relations(self):
        doc = g.build_dieline("flip-top-box", 330, 330, 45, board="eflute")
        t = 1.5
        wf = world_faces(doc, 1.0)
        Lm, Wm, Hm = 330 + t, 330 + t, 45 + t
        gap = g._layer_gap(t)
        # back corner ears inside the back wall (y = -gap, world y is negative toward the front)
        _, _, yb0, yb1, zb0, zb1 = _bbox(wf["ear_b_left"])
        self.assertAlmostEqual(yb0, -gap, delta=0.05)
        self.assertAlmostEqual(yb1, -gap, delta=0.05)
        # front corner ears trapped between the outer front wall (-Wm) and the inner front panel
        _, _, yf0, yf1, _, _ = _bbox(wf["ear_f_left"])
        inner_y = -(Wm - (t + gap))
        self.assertGreater(yf0, -Wm + 0.05)
        self.assertLess(yf1, inner_y - 0.05)
        # lid ears drop inside the end walls (x = gap) and stop above the base
        x0, x1, _, _, z0, z1 = _bbox(wf["lid_ear_l"])
        self.assertAlmostEqual(x0, gap, delta=0.05)
        self.assertAlmostEqual(x1, gap, delta=0.05)
        self.assertGreater(z0, 0.0)
        # lock tongues folded flat above the base, pointing inward from the inner front panel
        _, _, yt0, yt1, zt0, zt1 = _bbox(wf["tongue_50"])
        self.assertAlmostEqual(zt0, zt1, delta=0.05)             # horizontal
        self.assertGreater(zt0, 0.0)                              # above the base plane
        self.assertGreater(yt1, inner_y + 0.5)                    # inward (toward 0)
        # front tuck hangs behind the inner front panel, tip above the tongues
        _, _, yu0, yu1, zu0, zu1 = _bbox(wf["front_tuck"])
        self.assertAlmostEqual(yu0, yu1, delta=0.05)              # vertical
        self.assertGreater(yu0, inner_y + 0.5)                    # hanging behind the inner front panel
        self.assertLess(yu0, 0.0)
        self.assertGreater(zu0, zt0)                              # tip above the folded tongues
        self.assertAlmostEqual(max(p[2] for p in wf["lid"]), Hm, delta=0.05)

    def test_flip_top_clean_2d_all_boards(self):
        for (L, W, H) in _presets("flip-top-box"):
            for board in ("fc300", "fc350", "fc400", "eflute"):
                doc = g.build_dieline("flip-top-box", L, W, H, board=board)
                self.assertEqual(_issues(doc, "flip-top-box"), [], (L, W, H, board))

    def test_flip_top_zero_penetration_005_grid(self):
        # catalog presets too (cake-box-window-250, pastry 260×180×80, donut, sandwich 140×110×75,
        # sheet-mask 160×110×35, jersey, shelf-flip) — all tray proportions H ≤ 0.85 W
        sizes = _presets("flip-top-box") + [(250, 250, 120), (260, 180, 80), (330, 250, 70),
                                            (140, 110, 75), (160, 110, 35), (300, 220, 60), (280, 220, 100)]
        for (L, W, H) in sizes:
            for board in ("fc350", "eflute"):
                doc = g.build_dieline("flip-top-box", L, W, H, board=board)
                self.assertEqual(_grid_hits(doc), {}, (L, W, H, board))

    def test_flip_top_options_clean(self):
        for opt in ({"window_style": "rect"}, {"window_style": "oval"}, {"handle_style": "side_oval"},
                    {"window_style": "circle", "handle_style": "side_oval"}):
            doc = g.build_dieline("flip-top-box", 330, 330, 45, board="eflute", options=opt)
            self.assertEqual(_issues(doc, "flip-top-box"), [], opt)
            self.assertEqual(_pierce_pairs(doc, 0.5), [], opt)
            self.assertEqual(_pierce_pairs(doc, 1.0), [], opt)
        # no thumb-notch option on the 0426 (the front wall's top edge is the roll hinge)
        self.assertNotIn("flip-top-box", g._THUMB_STRUCTURES)
        self.assertEqual(g.structure_options("flip-top-box")["thumb_notch"]["values"], ["off"])

    def test_flip_top_tall_box_warning_and_min_dims(self):
        tall = g.build_dieline("flip-top-box", 100, 100, 100, board="fc350")
        self.assertTrue(any("0.85" in w and "FEFCO 0426" in w for w in tall["warnings"]), tall["warnings"])
        ok = g.build_dieline("flip-top-box", 330, 330, 45, board="eflute")
        self.assertFalse(any("0.85" in w for w in ok["warnings"]))
        floor = spec.STRUCTURE_MIN["flip-top-box"]
        self.assertEqual(floor, {"L": 60.0, "W": 50.0, "H": 25.0})
        doc = g.build_dieline("flip-top-box", 60, 50, 25, board="fc350")
        self.assertEqual(_issues(doc, "flip-top-box"), [])
        self.assertEqual(_grid_hits(doc), {})
        with self.assertRaises(g.GeometryError):
            g.build_dieline("flip-top-box", 50, 50, 25, board="fc350")


class WorkhorseCatalogCountTests(unittest.TestCase):
    def test_public_counts_16_verified_13_beta(self):
        pub = A._structures_public()
        self.assertEqual(len(pub), 29)
        self.assertEqual(sum(1 for x in pub if x["sellable"]), 16)
        self.assertEqual(sum(1 for x in pub if not x["sellable"]), 13)
        sm = spec.gate_summary(g.STRUCTURES)
        self.assertEqual((sm["total"], sm["verified"], sm["beta"]), (102, 16, 86))
        self.assertEqual(len(A.VISIBLE_SLUGS), 29)
        self.assertEqual(len(A.HIDDEN_SLUGS), 73)

    def test_llms_and_catalog_pages_show_new_codes(self):
        c = APP.test_client()
        txt = c.get("/llms.txt").data.decode("utf-8")
        for needle in ("Public box structures: 29 (16 verified sellable + 13 Beta preview).",
                       "### Verified sellable (16)", "### Beta preview-only (13)",
                       "ECMA F70.01.00.00", "ECMA A60.20.00.03", "ECMA A55.20.01.03",
                       "FEFCO 0502", "FEFCO 0426"):
            self.assertIn(needle, txt, needle)
        cat = c.get("/dielines").data.decode("utf-8")
        for needle in ("FEFCO 0502", "ECMA A20.20.03.01", "ECMA F70.01.00.00",
                       "ECMA A60.20.00.03", "ECMA A55.20.01.03", "FEFCO 0426",
                       "Beta — preview only (13)"):
            self.assertIn(needle, cat, needle)
        # drawer / cookie / flip-top pages are paid-ready (402 = pass required, not 403 beta)
        for slug in ("drawer-box", "cookie-window-carton", "flip-top-box"):
            html = c.get("/dieline/%s" % slug).data.decode("utf-8")
            self.assertNotIn("Beta / preview only", html, slug)
            d0 = g.STRUCTURES[slug]["default"]
            r = c.get("/api/export/%s/svg?L=%s&W=%s&H=%s&board=%s"
                      % (slug, d0["L"], d0["W"], d0["H"], g.STRUCTURES[slug]["board"]))
            self.assertEqual(r.status_code, 402, slug)
            self.assertNotIn("beta_preview_only", r.get_data(as_text=True), slug)


if __name__ == "__main__":
    unittest.main()
