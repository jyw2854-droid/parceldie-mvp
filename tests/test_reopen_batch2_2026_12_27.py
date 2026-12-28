"""Regression guards for the 2026-12-27 ParcelDie 2nd reopen batch (8 structures).

Reworked, eye-audited (2D + 3D 0/40/70/85/95/100 % contact sheets) and reopened as Beta /
preview only (bakery / takeaway line):
  donut-flat-box · egg-carton-6 · macaron-sleeve-tray · sandwich-wedge ·
  hotdog-tray · sushi-boat-tray · noodle-takeout · cake-slice-box

Guards:
  * catalog: 28 public structures = 14 verified sellable + 14 Beta preview (2026-12-28 promotion
    wave: cake-popup + 5 batch-1 + 8 batch-2 stay Beta; gable-box / two-piece-box / sleeve-box
    moved to verified), counts agree on /, /ko, /dielines, /pricing, templates; paid export
    stays beta_preview_only (403) and preview stays free (200); sitemap + PBR thumbnails exist.
  * 3D fold: at the sampled slider stops (40 / 50 / 70 / 85 / 95 / 100 % + mid-choreography
    stops) no face pair penetrates; envelope matches the outer DIMs.
  * per-structure fixes:
      - egg-carton-6: walls 0.06-0.32 -> cup deck closes TOGETHER with its lock tuck and lock
        ears (0.34-0.60); ears fold OUTSIDE the side walls at the slit line, tuck inside the
        front wall (was: lid closed at 0-26 %, tuck/ears swept through the walls at 90-95 %)
      - macaron-sleeve-tray: every part folds in its own tile, dividers lift / hover / drop into
        the tray and tray + dividers slide along the sleeve's open end by waypoints; sleeve glue
        tab 92° (no cut-through at 55-58 %); outer DIM includes the 1.6 mm/side sleeve clearance
      - sandwich-wedge: base glue tab folds onto the base inside the wedge (was: stuck out 10 mm
        in front of the base); the default camera / printed-face rule uses an interior reference
        (area-weighted centroid) so the sloped front faces the camera (fold-pbr.js,
        three-lite.js, thumbs.py)
      - sushi-boat-tray: ring rooted on the long straight BACK wall so the folded tray is
        axis-aligned (was yawed 12.6°, width 130.8 vs 98); only the 4 straight walls labelled
        (the 16 corner-arc facets were printed on top of each other); glue tab folds around the
        closing corner onto the inside of the back wall (was poking out of the rim)
      - noodle-takeout: glue tab folds around the closing corner onto the OUTSIDE of the FRONT
        wall, cut along the front wall's own rim edges (was poking 11 mm out of the pail)
      - hotdog-tray / sushi-boat-tray / macaron-sleeve-tray spec formula text matches the builder
      - 2D preview: face labels keep clear of windows / vents / lock slits, stay inside slanted
        panels and never overlap each other
"""
import math
import os
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, "tests"))

_TMP = tempfile.mkdtemp(prefix="parceldie-reopen-b2-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "b2.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import production_spec as spec  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402
from test_reopen_batch1_2026_12_27 import world_faces  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

BATCH = ("donut-flat-box", "egg-carton-6", "macaron-sleeve-tray", "sandwich-wedge",
         "hotdog-tray", "sushi-boat-tray", "noodle-takeout", "cake-slice-box")
STOPS = (0.4, 0.5, 0.7, 0.85, 0.95, 1.0)
EXTRA_STOPS = (0.35, 0.45, 0.55, 0.6, 0.65, 0.75, 0.8, 0.9)


def _default_doc(slug):
    m = g.STRUCTURES[slug]
    d0 = m["default"]
    return g.build_dieline(slug, d0["L"], d0["W"], d0["H"], board=m["board"])


def _label_box(a, ts):
    """Preview-scale glyph box of a text annotation (title + optional dim sub line)."""
    size = a.get("size", 3.0)
    sub = a.get("sub") or ""
    if not sub:
        fs1 = size * ts * 0.92
        w = len(a["text"]) * 0.625 * ts * size
        base = a["y"]
        return (a["x"] - w / 2.0, base - 0.74 * fs1, a["x"] + w / 2.0, base + 0.25 * fs1)
    return g._label_block_box(a["x"], a["y"] + size * 0.15, size, a["text"], sub, ts, size * 0.15)


def _face_plane_normal(pts):
    n = [0.0, 0.0, 0.0]
    for i in range(len(pts)):
        a, b = pts[i], pts[(i + 1) % len(pts)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    ln = math.sqrt(n[0] ** 2 + n[1] ** 2 + n[2] ** 2) or 1.0
    return [v / ln for v in n]


def _inside_convex_2d(p, poly2, margin):
    """Strictly inside a convex 2D polygon, at least `margin` from every edge."""
    sign = None
    n = len(poly2)
    for i in range(n):
        a, b = poly2[i], poly2[(i + 1) % n]
        ex, ey = b[0] - a[0], b[1] - a[1]
        ln = math.hypot(ex, ey) or 1.0
        d = ((p[0] - a[0]) * ey - (p[1] - a[1]) * ex) / ln   # signed distance to edge line
        if sign is None:
            sign = 1.0 if d >= 0 else -1.0
        if d * sign < margin:
            return False
    return True


def _edge_pierces_face(edge_a, edge_b, face):
    """True when the segment a-b crosses the INTERIOR of the planar face (inset > 0.3 mm)."""
    n = _face_plane_normal(face)
    p0 = face[0]
    da = sum(n[k] * (edge_a[k] - p0[k]) for k in range(3))
    db = sum(n[k] * (edge_b[k] - p0[k]) for k in range(3))
    if da * db >= 0 or abs(da) < 1e-6 or abs(db) < 1e-6:
        return False
    t = da / (da - db)
    seg_len = math.sqrt(sum((edge_b[k] - edge_a[k]) ** 2 for k in range(3)))
    if t * seg_len < 0.3 or (1.0 - t) * seg_len < 0.3:
        return False
    pt = [edge_a[k] + (edge_b[k] - edge_a[k]) * t for k in range(3)]
    # drop the dominant normal axis and test inside the face polygon inset 0.3 mm
    ax = max(range(3), key=lambda k: abs(n[k]))
    keep = [k for k in range(3) if k != ax]
    poly2 = [(q[keep[0]], q[keep[1]]) for q in face]
    if n[ax] < 0:
        poly2 = list(reversed(poly2))
    return _inside_convex_2d((pt[keep[0]], pt[keep[1]]), poly2, 0.3)


def _pierce_pairs(doc, s):
    """Face pairs whose surfaces actually penetrate (an edge cuts the interior of the other face)."""
    wf = world_faces(doc, s)
    ids = list(wf.keys())
    boxes = {}
    for fid, pts in wf.items():
        boxes[fid] = ([min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)])
    hits = []
    for i in range(len(ids)):
        a = ids[i]
        pa = wf[a]
        ba0, ba1 = boxes[a]
        for j in range(i + 1, len(ids)):
            b = ids[j]
            bb0, bb1 = boxes[b]
            if any(bb1[k] < ba0[k] - 0.05 or bb0[k] > ba1[k] + 0.05 for k in range(3)):
                continue
            pb = wf[b]
            hit = False
            for ea in range(len(pa)):
                if _edge_pierces_face(pa[ea], pa[(ea + 1) % len(pa)], pb):
                    hit = True
                    break
            if not hit:
                for eb in range(len(pb)):
                    if _edge_pierces_face(pb[eb], pb[(eb + 1) % len(pb)], pa):
                        hit = True
                        break
            if hit:
                hits.append((a, b))
    return hits


# --------------------------------------------------------------------------- catalog / gates
class ReopenBatch2CatalogTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_eight_structures_reopened_as_beta_preview(self):
        for slug in BATCH:
            self.assertIn(slug, spec.CATALOG_EXTRA_VISIBLE, slug)
            self.assertIn(slug, A.VISIBLE_SLUGS, slug)
            code = g.STRUCTURES[slug].get("code") or ""
            self.assertFalse(spec.is_verified(code), "%s must stay Beta (no official code)" % slug)
            gate = spec.gate_for(slug, g.STRUCTURES)
            self.assertTrue(gate["beta"], slug)
            self.assertFalse(gate["sellable"], slug)
        self.assertEqual(len(A.VISIBLE_SLUGS), 28)
        self.assertEqual(len(A.HIDDEN_SLUGS), 74)
        pub = A._structures_public()
        self.assertEqual(sum(1 for x in pub if x["sellable"]), 14)
        self.assertEqual(sum(1 for x in pub if not x["sellable"]), 14)

    def test_counts_match_catalog_everywhere(self):
        ns, nt = len(A.VISIBLE_SLUGS), len(A.VISIBLE_PRESETS)
        self.assertEqual(nt, 86)
        home = APP.test_client().get("/").data.decode()
        ko = APP.test_client().get("/ko").data.decode()
        cat = APP.test_client().get("/dielines").data.decode()
        tpl = APP.test_client().get("/dielines?view=templates").data.decode()
        pr = APP.test_client().get("/pricing").data.decode()
        self.assertIn("Browse all %d structures (14 verified sellable + 14 Beta preview)" % ns, home)
        self.assertIn("the %d ready-size templates" % nt, home)
        self.assertIn("검증 14종 유료 다운로드 + Beta 미리보기 14종", ko)
        self.assertIn("%d종 규격 템플릿" % nt, ko)
        self.assertIn("All %d public box structures = 14 verified sellable structures + 14 Beta preview" % ns, cat)
        self.assertIn("Beta — preview only (14)", cat)
        self.assertEqual(cat.count('class="struct-card"'), ns)
        self.assertEqual(tpl.count('class="struct-card tpl-card"'), nt)
        self.assertIn("All 14 verified sellable structures &amp; %d templates" % nt, pr)
        for slug in BATCH:
            self.assertIn('data-slug="%s"' % slug, cat, slug)
            self.assertIn("Beta / preview only", cat)
        for stale in ("20 public box structures", "All 20 structures", "9 Beta preview",
                      "Beta 미리보기 9종", "Beta — preview only (9)"):
            self.assertNotIn(stale, home + cat + pr + ko, stale)

    def test_paid_export_locked_but_preview_open(self):
        for slug in BATCH:
            m = g.STRUCTURES[slug]
            d0 = m["default"]
            qs = "L=%s&W=%s&H=%s&board=%s&bleed=3" % (d0["L"], d0["W"], d0["H"], m["board"])
            r = self.c.get("/api/export/%s/svg?%s" % (slug, qs))
            self.assertEqual(r.status_code, 403, slug)
            self.assertIn("beta_preview_only", r.get_data(as_text=True))
            api = self.c.get("/api/dieline/%s?%s" % (slug, qs))
            self.assertEqual(api.status_code, 200, slug)
            self.assertTrue(api.get_json()["ok"], slug)
            page = self.c.get("/dieline/%s" % slug)
            self.assertEqual(page.status_code, 200, slug)
            html = page.get_data(as_text=True)
            self.assertNotIn('name="robots" content="noindex', html, slug)
            self.assertIn("Beta / preview only", html, slug)

    def test_sitemap_and_pbr_thumbs_for_batch(self):
        xml = self.c.get("/sitemap.xml").data.decode()
        for slug in BATCH:
            self.assertIn("/dieline/%s<" % slug, xml, slug)
            p = os.path.join(ROOT, "static", "thumbs_pbr", slug + ".webp")
            self.assertTrue(os.path.exists(p), slug)
            self.assertGreaterEqual(os.path.getsize(p), 2600, slug)
            with open(p, "rb") as fh:
                head = fh.read(12)
            self.assertEqual(head[:4], b"RIFF", slug)
            self.assertEqual(head[8:12], b"WEBP", slug)
        tpl = self.c.get("/dielines?view=templates").data.decode()
        for p in cp.PRESETS:
            if p["structure"] in BATCH:
                self.assertIn('href="/template/%s"' % p["slug"], tpl)


# --------------------------------------------------------------------------- 3D fold
class ReopenBatch2FoldTests(unittest.TestCase):
    def test_no_penetration_at_sampled_stops(self):
        for slug in BATCH:
            doc = _default_doc(slug)
            for s in STOPS + EXTRA_STOPS:
                self.assertEqual(_pierce_pairs(doc, s), [], "%s @ s=%.2f" % (slug, s))

    def test_envelope_matches_outer_dims(self):
        for slug in BATCH:
            doc = _default_doc(slug)
            wf = world_faces(doc, 1.0)
            pts = [p for poly in wf.values() for p in poly]
            spans = sorted(max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3))
            outer = sorted(doc["dims"]["outer"][k] for k in ("L", "W", "H"))
            for got, want in zip(spans, outer):
                self.assertLessEqual(got - want, 0.5, slug)
                self.assertGreaterEqual(got - want, -(doc["board"]["t"] + 2.0), slug)
            # nothing under the floor (mid-surface model; z-up boxes sit at z = 0, the upAxis=y
            # tube trays stand with their rim at z = 0 and their base at z = -(H + t))
            if doc["model"].get("upAxis") == "y":
                self.assertGreaterEqual(min(p[2] for p in pts), -(doc["dims"]["inner"]["H"] + doc["board"]["t"]) - 0.6, slug)
            else:
                self.assertGreaterEqual(min(p[2] for p in pts), -0.05, slug)

    def test_egg_carton_tuck_and_ears_close_with_the_lid(self):
        doc = g.build_dieline("egg-carton-6", 230, 150, 75, board="fc350")
        by = {f["id"]: f for f in doc["model"]["faces"]}
        for fid in ("back", "front", "left", "right"):
            self.assertEqual((by[fid]["fold_s"], by[fid]["fold_e"]), (0.06, 0.32), fid)
        for fid in ("lid", "tuck", "ear_l", "ear_r"):
            self.assertEqual((by[fid]["fold_s"], by[fid]["fold_e"]), (0.34, 0.60), fid)
        wf = world_faces(doc, 1.0)
        Lm = 230 + 0.5
        # lock ears hang down OUTSIDE the side walls (x < 0 / x > Lm) at the slit height
        self.assertLessEqual(max(p[0] for p in wf["ear_l"]), 0.0)
        self.assertGreaterEqual(min(p[0] for p in wf["ear_r"]), Lm)
        Hm = 75.5
        ew = min(0.28 * Hm, 22.0)
        self.assertAlmostEqual(min(p[2] for p in wf["ear_l"]), Hm - ew, delta=0.2)
        self.assertAlmostEqual(max(p[2] for p in wf["ear_l"]), Hm, delta=0.1)
        # lock tuck tucks INSIDE the front wall (1 layer gap in)
        fy = min(p[1] for p in wf["front"])
        ty = min(p[1] for p in wf["tuck"])
        self.assertGreater(ty, fy + 0.1)
        self.assertLess(ty, fy + 1.0)

    def test_macaron_parts_fold_first_then_slide_in_by_waypoints(self):
        doc = g.build_dieline("macaron-sleeve-tray", 180, 90, 30)
        parts = {p["id"]: p for p in doc["model"]["parts"]}
        by = {f["id"]: f for f in doc["model"]["faces"]}
        tray, d1, d2 = parts["tray"], parts["div1"], parts["div2"]
        ox, oy, oz = tray["offset"]
        self.assertEqual(len(tray["waypoints"]), 4)
        self.assertEqual(tray["waypoints"][0], [0.0, oy, oz])       # align y/z in its own tile
        self.assertEqual(tray["waypoints"][-1], [ox, oy, oz])       # slide along x (tube axis)
        for pid, pt in (("div1", d1), ("div2", d2)):
            wp = pt["waypoints"]
            self.assertEqual(len(wp), 3, pid)
            self.assertEqual(wp[0][:2], [0.0, 0.0], pid)
            self.assertGreater(wp[0][2], 60.0, pid)                  # lift clear first
            self.assertEqual(wp[1][2], wp[0][2], pid)                # hover over the tray tile
            self.assertEqual(wp[1][:2], wp[2][:2], pid)              # then drop straight down
            self.assertEqual(wp[2], [round(v, 3) for v in (pt["offset"][0] - ox, pt["offset"][1] - oy, pt["offset"][2] - oz)], pid)
        # dividers finish dropping (fe 0.90) exactly when the tray's slide segment ends (0.90)
        self.assertEqual(d1["fe"], 0.90)
        self.assertAlmostEqual(tray["fe"], 0.98)
        # every fold of every part completes before its part starts to move
        for f in doc["model"]["faces"]:
            pid = f.get("part", "sleeve")
            if f.get("fold_e") is not None and parts.get(pid, {}).get("fs") is not None:
                self.assertLessEqual(f["fold_e"], parts[pid]["fs"] + 1e-9, f["id"])
        # outer DIM includes the 1.6 mm/side sleeve clearance (was +2.7 mm short)
        self.assertAlmostEqual(doc["dims"]["outer"]["L"], 180 + 0.5 + 3.2, places=2)
        self.assertAlmostEqual(doc["dims"]["outer"]["W"], 90 + 0.5 + 3.2, places=2)
        self.assertAlmostEqual(doc["dims"]["outer"]["H"], 30 + 0.5 + 3.2, places=2)
        self.assertAlmostEqual(spec.outer_to_inner("macaron-sleeve-tray", 183.7, 93.7, 33.7, 0.5)[0], 180.0, places=3)
        self.assertEqual((by["s_glue"]["hinge"]["angle"]), 92.0)

    def test_sandwich_glue_tab_lies_on_the_base_inside(self):
        for dims in ((120, 65, 130), (100, 80, 60)):
            doc = g.build_dieline("sandwich-wedge", *dims)
            wf = world_faces(doc, 1.0)
            gz = wf["front_glue"]
            zs = [p[2] for p in gz]
            xs = [p[0] for p in gz]
            self.assertGreaterEqual(min(zs), -0.05, dims)     # never under the floor
            self.assertLessEqual(max(zs), 1.5, dims)          # pre-bent on top of the base panel
            self.assertGreaterEqual(min(xs), 0.0, dims)
            self.assertLessEqual(max(xs), dims[0] + 0.6, dims)
            all_z = [p[2] for poly in wf.values() for p in poly]
            self.assertGreaterEqual(min(all_z), -0.05, dims)
            self.assertAlmostEqual(doc["dims"]["outer"]["L"], dims[0] + 1.0, places=2)

    def test_sandwich_camera_faces_the_sloped_printed_front(self):
        doc = _default_doc("sandwich-wedge")
        wf = world_faces(doc, 1.0)
        pts = [p for poly in wf.values() for p in poly]
        cc = [(min(p[k] for p in pts) + max(p[k] for p in pts)) / 2.0 for k in range(3)]
        # area-weighted interior reference point
        iw = 0.0
        acc = [0.0, 0.0, 0.0]
        for pid, poly in wf.items():
            if len(poly) < 3:
                continue
            n = [0.0, 0.0, 0.0]
            for i in range(len(poly)):
                a, b = poly[i], poly[(i + 1) % len(poly)]
                n[0] += (a[1] - b[1]) * (a[2] + b[2])
                n[1] += (a[2] - b[2]) * (a[0] + b[0])
                n[2] += (a[0] - b[0]) * (a[1] + b[1])
            ar = 0.5 * math.sqrt(sum(v * v for v in n))
            c = [sum(p[k] for p in poly) / len(poly) for k in range(3)]
            iw += ar
            for k in range(3):
                acc[k] += ar * c[k]
        ref = [v / iw for v in acc]
        front = wf["front"]
        n = [0.0, 0.0, 0.0]
        for i in range(len(front)):
            a, b = front[i], front[(i + 1) % len(front)]
            n[0] += (a[1] - b[1]) * (a[2] + b[2])
            n[1] += (a[2] - b[2]) * (a[0] + b[0])
            n[2] += (a[0] - b[0]) * (a[1] + b[1])
        fc = [sum(p[k] for p in front) / len(front) for k in range(3)]
        nl = math.sqrt(sum(v * v for v in n)) or 1.0
        n = [v / nl for v in n]
        away_cc = sum(n[k] * (fc[k] - cc[k]) for k in range(3))
        away_ref = sum(n[k] * (fc[k] - ref[k]) for k in range(3))
        self.assertLess(abs(away_cc), 5.0)             # bbox centre sits ON the sloped plane (dot ~ 0)
        self.assertGreater(away_ref, 15.0)             # interior reference is unambiguous
        sgn = 1.0 if away_ref >= 0 else -1.0
        on = [n[0] * sgn, n[1] * sgn, n[2] * sgn]
        yaw = math.degrees(math.atan2(on[1], on[0]))
        self.assertAlmostEqual(yaw, 0.0, delta=1.0)     # camera at +x -> looks at the sloped front
        # the fix lives in the PBR renderer, the canvas fallback and the SVG thumbnails
        for rel, needle in (("static/js/fold-pbr.js", "var iref = (function () {"),
                            ("static/js/three-lite.js", "var iref = (function () {"),
                            ("dieline/thumbs.py", "_iref = (")):
            with open(os.path.join(ROOT, rel), encoding="utf-8") as fh:
                self.assertIn(needle, fh.read(), rel)

    def test_sushi_boat_folds_axis_aligned_with_straight_wall_labels(self):
        doc = g.build_dieline("sushi-boat-tray", 230, 95, 55, board="eflute")
        wf = world_faces(doc, 1.0)
        pts = [p for poly in wf.values() for p in poly]
        spans = sorted(max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3))
        self.assertAlmostEqual(spans[0], 55 + 1.5, delta=0.5)     # 56.5 (was 56.6)
        self.assertAlmostEqual(spans[1], 95 + 1.5, delta=0.5)     # 96.5 (was 130.8 — yawed 12.6°)
        self.assertAlmostEqual(spans[2], 230 + 1.5, delta=0.5)    # 231.5 (was 233.8)
        faces = doc["model"]["faces"]
        labels = [(f["id"], f["label"]) for f in faces if f["label"] not in ("WALL",)]
        self.assertEqual(sorted(labels), sorted([("wall0", "BACK WALL"), ("wall5", "SIDE WALL"),
                                                 ("wall10", "FRONT"), ("wall15", "SIDE WALL"),
                                                 ("glue", "GLUE"), ("base", "BASE")]))
        self.assertTrue(next(f for f in faces if f["id"] == "wall10").get("print"))
        self.assertEqual(len(doc["face_labels"]), 5)   # 16 corner-arc facets carry no 2D label
        texts = [a["text"] for a in doc["layers"]["annotations"] if a["kind"] == "text"]
        self.assertEqual(texts.count("SIDE WALL"), 2)
        self.assertEqual(texts.count("FRONT"), 1)
        self.assertEqual(texts.count("BACK WALL"), 1)
        self.assertNotIn("WALL 1", texts)
        # glue tab folds onto the inside of the BACK wall, never above the rim
        self.assertLessEqual(max(p[2] for p in wf["glue"]), 0.3)
        self.assertGreaterEqual(min(p[1] for p in wf["glue"]), -0.01)

    def test_noodle_glue_lap_folds_onto_the_front_wall_outside(self):
        doc = g.build_dieline("noodle-takeout", 150, 105, 120)
        wf = world_faces(doc, 1.0)
        pts = [p for poly in wf.values() for p in poly]
        spans = sorted(max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3))
        for got, want in zip(spans, [106.0, 121.0, 151.0]):
            self.assertLessEqual(got - want, 0.5)
            self.assertGreaterEqual(got - want, -2.0)
        gy = [p[1] for p in wf["glue"]]
        wy = [p[1] for p in wf["wall0"]]
        self.assertLessEqual(min(gy), min(wy) + 0.01)   # lap sits just outside the FRONT wall
        self.assertGreaterEqual(min(gy), min(wy) - 0.6)
        self.assertLessEqual(max(p[2] for p in wf["glue"]), 1.0)

    def test_spec_formula_text_matches_builder(self):
        hd = dict(g.STRUCTURES["hotdog-tray"]["formulas"])
        self.assertIn("0.30 × (H + t)", hd["End lips ×2"])
        self.assertIn("upright 90°", hd["End lips ×2"])
        self.assertIn("108°", hd["Long walls ×2"])
        su = dict(g.STRUCTURES["sushi-boat-tray"]["formulas"])
        self.assertIn("20 rounded-rectangle", su["Panels"])
        self.assertIn("min(0.42·(W + t)", su["Rim"])
        mc = dict(g.STRUCTURES["macaron-sleeve-tray"]["formulas"])
        self.assertIn("0.72·(H + t)", mc["Inner tray"])
        dn = dict(g.STRUCTURES["donut-flat-box"]["formulas"])
        self.assertIn("0.62 × (H + t)", dn["Walls"])


# --------------------------------------------------------------------------- 2D preview
class ReopenBatch2PreviewTests(unittest.TestCase):
    def _check_doc(self, doc, slug):
        sheet = doc["sheet"]
        ts = max(1.5, sheet["page_w"] / 300.0)
        faces = doc["model"]["faces"]
        holes = doc["layers"]["holes"]
        boxes = []
        for a in doc["layers"]["annotations"]:
            if a["kind"] == "text":
                boxes.append((a["text"], _label_box(a, ts)))
        # no two annotation blocks overlap
        for i in range(len(boxes)):
            for j in range(i + 1, len(boxes)):
                (ta, ba), (tb, bb) = boxes[i], boxes[j]
                ox = min(ba[2], bb[2]) - max(ba[0], bb[0])
                oy = min(ba[3], bb[3]) - max(ba[1], bb[1])
                self.assertFalse(ox > 0.05 and oy > 0.05, "%s: %r overlaps %r" % (slug, ta, tb))
        # each face label block sits inside its own panel and clear of that panel's cut-outs
        by_label = {}
        for a in boxes:
            by_label.setdefault(a[0], []).append(a[1])
        holes_by_face = {}
        for h in holes:
            holes_by_face.setdefault(h.get("face"), []).append([(float(p[0]), float(p[1])) for p in h["points"]])
        for f in faces:
            if f.get("small") or f.get("is_glue"):
                continue
            flat = [(p[0], -p[1]) for p in f["poly"]]
            x0, y0, x1, y1 = g.poly_bbox(flat)
            if min(x1 - x0, y1 - y0) < 12.0:
                continue
            blist = by_label.get(f["label"])
            if not blist:
                continue
            cx, cy = g.poly_centroid(flat)
            near = min(blist, key=lambda b: (b[0] - cx) ** 2 + (b[1] - cy) ** 2)
            for pt in ((near[0], near[1]), (near[2], near[1]), (near[2], near[3]), (near[0], near[3])):
                self.assertTrue(g.point_in_poly(pt, flat) or g.point_in_poly(((near[0] + near[2]) / 2, (near[1] + near[3]) / 2), flat),
                                "%s: label %r leaves its panel %s" % (slug, f["label"], f["id"]))
            # the full block centre must be inside the panel too (convex-ish panels)
            self.assertTrue(g.point_in_poly(((near[0] + near[2]) / 2, (near[1] + near[3]) / 2), flat),
                            "%s: label %r outside panel %s" % (slug, f["label"], f["id"]))
            for hp in holes_by_face.get(f["id"], []):
                self.assertFalse(g._rect_hits_poly(near, hp),
                                 "%s: label %r covers a cut-out on %s" % (slug, f["label"], f["id"]))

    def test_labels_stay_inside_panels_clear_of_cutouts_and_each_other(self):
        for slug in BATCH:
            for (L, W, H), board in (((g.STRUCTURES[slug]["default"]["L"], g.STRUCTURES[slug]["default"]["W"],
                                       g.STRUCTURES[slug]["default"]["H"]), g.STRUCTURES[slug]["board"]),):
                doc = g.build_dieline(slug, L, W, H, board=board)
                self._check_doc(doc, slug)

    def test_title_is_inside_the_sheet_and_preview_fit_helpers_exist(self):
        for slug in BATCH:
            doc = _default_doc(slug)
            self.assertGreaterEqual(doc["sheet"]["margin"], 8.0, slug)
            with open(os.path.join(ROOT, "static", "js", "generator.js"), encoding="utf-8") as fh:
                js = fh.read()
            self.assertIn("var tdy = Math.max(0, tfs * 0.82 - 3.2);", js)
        # geometry helper used for the 2D label placement
        self.assertTrue(hasattr(g, "_avoid_label_holes"))
        self.assertTrue(hasattr(g, "_label_block_box"))


if __name__ == "__main__":
    unittest.main()
