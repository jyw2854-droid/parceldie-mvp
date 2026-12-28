"""Regression guards for the 2026-12-27 ParcelDie 1st reopen batch (8 structures).

Reworked, eye-audited (2D + 3D 0/40/70/100 % contact sheets) and reopened as Beta / preview only:
  gable-box · two-piece-box · sleeve-box · drawer-box · display-tray · bottle-carrier-4 ·
  burger-clamshell · cupcake-carrier-4

Guards:
  * catalog: 20 public structures = 11 verified sellable + 9 Beta preview (cake-popup + 8 batch),
    counts agree on /, /ko, /dielines, /pricing, templates; paid export stays beta_preview_only
    (403) and preview stays free (200); sitemap + PBR thumbnails exist for the batch.
  * 3D fold: at the sampled slider stops (40 / 50 / 70 / 85 / 95 / 100 %) no face pair
    penetrates or lies coincident (world fold port of fold-pbr.js: hinge windows, part
    waypoints + fs/fe, lift, nudge, tube/tilt).
  * per-structure fixes:
      - two-piece-box: lid faces relabelled LID …, lid folds first then lifts / hovers / drops
        (waypoints), outer DIM dims include the lid clearance (L+4t+clr)
      - drawer-box: sleeve folds first and parks behind the tray, slides along its tube axis
        (waypoints), outer dims include the sleeve clearance
      - cupcake-carrier-4: 4-cup insert drops straight down (waypoints) BEFORE the dome lid
        closes; lid/skirt windows 0.60-0.82 / 0.82-1.0; outer dims include the 3 mm/side lid overhang
      - bottle-carrier-4: handle wall total height H + t (no 68 mm overshoot), cross divider split
        into front/back halves at tray-wall height, each part drops in by waypoints
      - gable-box: HANDLE label sits on the solid grip band above the finger hole (not inside it),
        1-2-3 bottom windows staggered (side -> back -> front)
      - 2D preview: face labels fit the panel at preview scale; title baseline no longer clipped
        on wide blanks (generator.js).
"""
import math
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-reopen-b1-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "b1.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import production_spec as spec  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

BATCH = ("gable-box", "two-piece-box", "sleeve-box", "drawer-box", "display-tray",
         "bottle-carrier-4", "burger-clamshell", "cupcake-carrier-4")
# 2026-12-28 promotion wave: the audit (BETA_PROMOTION_AUDIT_2026-12-28.md) cleared these three
# with official FEFCO codes — gable-box FEFCO 0217, two-piece-box FEFCO 0300, sleeve-box
# FEFCO 0503.  They are verified / sellable now; the other five stay Beta preview-only.
PROMOTED = ("gable-box", "two-piece-box", "sleeve-box", "drawer-box")
PROMOTED_CODES = {"gable-box": "FEFCO 0217", "two-piece-box": "FEFCO 0300", "sleeve-box": "FEFCO 0503",
                  "drawer-box": "FEFCO 0502"}  # drawer-box: 2026-12-28 workhorse wave
BETA_ONLY = tuple(s for s in BATCH if s not in PROMOTED)
STOPS = (0.4, 0.5, 0.7, 0.85, 0.95, 1.0)


# --------------------------------------------------------------------------- world fold (port)
def _newell(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        a = pts[i]; b = pts[(i + 1) % n]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (nx / ln, ny / ln, nz / ln)


def _rot(p, a, b, th):
    ux = b[0] - a[0]; uy = b[1] - a[1]
    L = math.hypot(ux, uy) or 1.0
    Ux, Uy = ux / L, uy / L
    rx = p[0] - a[0]; ry = p[1] - a[1]; rz = p[2]
    c, s = math.cos(th), math.sin(th)
    return (a[0] + rx * c + Uy * rz * s + Ux * (Ux * rx + Uy * ry) * (1 - c),
            a[1] + ry * c - Ux * rz * s + Uy * (Ux * rx + Uy * ry) * (1 - c),
            rz * c + (Ux * ry - Uy * rx) * s)


def _part_offset(p, s):
    off = (p or {}).get("offset") or [0, 0, 0]
    wps = (p or {}).get("waypoints")
    if not wps:
        a = 0.45
        pu = 0.0 if s <= a else min(1.0, (s - a) / (1 - a))
        pu = pu * pu * (3 - 2 * pu)
        return [off[0] * pu, off[1] * pu, off[2] * pu]
    fs = p.get("fs", 0.45); fe = p.get("fe", 1.0)
    u = (0.0 if s <= fs else 1.0) if fe <= fs else max(0.0, min(1.0, (s - fs) / (fe - fs)))
    nseg = len(wps) + 1
    t = u * nseg
    i = min(nseg - 1, int(math.floor(t)))
    l = max(0.0, min(1.0, t - i))
    e = l * l * (3 - 2 * l)
    a = [0, 0, 0] if i == 0 else wps[i - 1]
    b = off if i == nseg - 1 else wps[i]
    return [a[0] + (b[0] - a[0]) * e, a[1] + (b[1] - a[1]) * e, a[2] + (b[2] - a[2]) * e]


def world_faces(doc, s):
    model = doc["model"]
    faces = model["faces"]
    by_id = {f["id"]: f for f in faces}
    parts = {p["id"]: p for p in model.get("parts", [])}
    tube = model.get("upAxis") == "y"
    tilt = math.radians(model.get("tiltX") or 0.0)
    out = {}
    for f in faces:
        chain = []
        cur = f
        guard = 0
        while cur is not None and cur.get("hinge") and cur.get("parent") in by_id and guard < 64:
            h = cur["hinge"]
            chain.append((h["a"], h["b"], math.radians(h["angle"]), cur.get("fold_s"), cur.get("fold_e")))
            cur = by_id[cur["parent"]]
            guard += 1
        off = _part_offset(parts.get(f.get("part")), s)

        def raw(pt):
            p = (pt[0], pt[1], 0.0)
            for (a, b, ang, fs, fe) in chain:
                if fs is None and fe is None:
                    local = s
                elif fe is not None and fs is not None and fe <= fs:
                    local = s
                else:
                    a0 = 0.0 if fs is None else fs
                    a1 = 1.0 if fe is None else fe
                    local = max(0.0, min(1.0, (s - a0) / (a1 - a0))) if a1 > a0 else 1.0
                p = _rot(p, a, b, ang * local)
            return (p[0] + off[0], p[1] + off[1], p[2] + off[2])

        pts = [raw(pt) for pt in f["poly"]]
        n = _newell(pts)
        if f.get("lift"):
            pts = [(p[0] + n[0] * f["lift"] * s, p[1] + n[1] * f["lift"] * s, p[2] + n[2] * f["lift"] * s)
                   for p in pts]
        if f.get("nudge"):
            v = list(f["nudge"])
            for (a, b, ang, fs, fe) in reversed(chain):
                v = _rot((v[0], v[1], v[2]), (0.0, 0.0), (b[0] - a[0], b[1] - a[1]), -ang)
            for (a, b, ang, fs, fe) in chain:
                if fs is None and fe is None:
                    local = s
                elif fe is not None and fs is not None and fe <= fs:
                    local = s
                else:
                    a0 = 0.0 if fs is None else fs
                    a1 = 1.0 if fe is None else fe
                    local = max(0.0, min(1.0, (s - a0) / (a1 - a0))) if a1 > a0 else 1.0
                v = _rot((v[0], v[1], v[2]), (0.0, 0.0), (b[0] - a[0], b[1] - a[1]), ang * local)
            pts = [(p[0] + v[0] * s, p[1] + v[1] * s, p[2] + v[2] * s) for p in pts]
        if tilt:
            ct, st = math.cos(tilt), math.sin(tilt)
            pts = [(p[0], p[1] * ct - p[2] * st, p[1] * st + p[2] * ct) for p in pts]
        if tube:
            u = min(1.0, max(0.0, s / 0.06))
            e = u * u * (3 - 2 * u)
            th = (math.pi / 2.0) * e
            c, sn = math.cos(th), math.sin(th)
            pts = [(-p[0], -(p[1] * c - p[2] * sn), p[1] * sn + p[2] * c) for p in pts]
        out[f["id"]] = pts
    return out


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _seg_seg_closest(p1, p2, q1, q2):
    """Closest approach of two 3D segments → (dist, t, u)."""
    d1 = _sub(p2, p1); d2 = _sub(q2, q1); r = _sub(p1, q1)
    a = _dot(d1, d1); e = _dot(d2, d2); f = _dot(d2, r)
    if a <= 1e-12 and e <= 1e-12:
        return math.sqrt(_dot(r, r)), 0.0, 0.0
    if a <= 1e-12:
        s = 0.0; t = max(0.0, min(1.0, f / e))
    else:
        c = _dot(d1, r)
        if e <= 1e-12:
            t = 0.0; s = max(0.0, min(1.0, -c / a))
        else:
            b = _dot(d1, d2); den = a * e - b * b
            s = max(0.0, min(1.0, (b * f - c * e) / den)) if abs(den) > 1e-12 else 0.0
            t = (b * s + f) / e
            if t < 0.0:
                t = 0.0; s = max(0.0, min(1.0, -c / a))
            elif t > 1.0:
                t = 1.0; s = max(0.0, min(1.0, (b - c) / a))
    c1 = (p1[0] + d1[0] * s, p1[1] + d1[1] * s, p1[2] + d1[2] * s)
    c2 = (q1[0] + d2[0] * t, q1[1] + d2[1] * t, q1[2] + d2[2] * t)
    return math.sqrt(_dot(_sub(c1, c2), _sub(c1, c2))), s, t


def _pen_pairs(doc, s):
    """Face pairs that penetrate (non-adjacent edges crossing) at fold s."""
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
            if any(bb1[k] < ba0[k] - 0.3 or bb0[k] > ba1[k] + 0.3 for k in range(3)):
                continue
            pb = wf[b]
            # non-adjacent polygon edges crossing in 3D
            for ea in range(len(pa)):
                p1, p2 = pa[ea], pa[(ea + 1) % len(pa)]
                for eb in range(len(pb)):
                    q1, q2 = pb[eb], pb[(eb + 1) % len(pb)]
                    dist, t, u = _seg_seg_closest(p1, p2, q1, q2)
                    if dist < 0.12 and 0.02 < t < 0.98 and 0.02 < u < 0.98:
                        hits.append((a, b, round(dist, 2)))
                        break
                else:
                    continue
                break
    return hits


# --------------------------------------------------------------------------- catalog / gates
class ReopenBatch1CatalogTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_eight_structures_reopened_and_three_promoted_verified(self):
        # 2026-12-28 promotion wave: three of the batch-1 structures carry official FEFCO codes
        for slug in PROMOTED:
            self.assertIn(slug, spec.CATALOG_EXTRA_VISIBLE, slug)
            self.assertIn(slug, A.VISIBLE_SLUGS, slug)
            code = g.STRUCTURES[slug].get("code") or ""
            self.assertEqual(code, PROMOTED_CODES[slug], slug)
            self.assertTrue(spec.is_verified(code), "%s carries an official FEFCO code" % slug)
            gate = spec.gate_for(slug, g.STRUCTURES)
            self.assertTrue(gate["sellable"], slug)
            self.assertFalse(gate["beta"], slug)
        for slug in BETA_ONLY:
            self.assertIn(slug, spec.CATALOG_EXTRA_VISIBLE, slug)
            self.assertIn(slug, A.VISIBLE_SLUGS, slug)
            code = g.STRUCTURES[slug].get("code") or ""
            self.assertFalse(spec.is_verified(code), "%s must stay Beta (no official code)" % slug)
            gate = spec.gate_for(slug, g.STRUCTURES)
            self.assertTrue(gate["beta"], slug)
            self.assertFalse(gate["sellable"], slug)
        # 2026-12-28 workhorse wave: drawer-box (FEFCO 0502) + cookie-window-carton promoted →
        # public catalog 29 = 16 verified + 13 Beta preview, hidden 73
        self.assertEqual(len(A.VISIBLE_SLUGS), 29)
        self.assertEqual(len(A.HIDDEN_SLUGS), 73)
        pub = A._structures_public()
        self.assertEqual(sum(1 for x in pub if x["sellable"]), 16)
        self.assertEqual(sum(1 for x in pub if not x["sellable"]), 13)

    def test_counts_match_catalog_everywhere(self):
        ns, nt = len(A.VISIBLE_SLUGS), len(A.VISIBLE_PRESETS)
        home = APP.test_client().get("/").data.decode()
        ko = APP.test_client().get("/ko").data.decode()
        cat = APP.test_client().get("/dielines").data.decode()
        tpl = APP.test_client().get("/dielines?view=templates").data.decode()
        pr = APP.test_client().get("/pricing").data.decode()
        self.assertIn("Browse all %d structures (16 verified sellable + 13 Beta preview)" % ns, home)
        self.assertIn("the %d ready-size templates" % nt, home)
        self.assertIn("검증 16종 유료 다운로드 + Beta 미리보기 13종", ko)
        self.assertIn("%d종 규격 템플릿" % nt, ko)
        self.assertIn("All %d public box structures = 16 verified sellable structures + 13 Beta preview" % ns, cat)
        self.assertIn("Beta — preview only (13)", cat)
        self.assertEqual(cat.count('class="struct-card"'), ns)
        self.assertEqual(tpl.count('class="struct-card tpl-card"'), nt)
        self.assertIn("All 16 verified sellable structures &amp; %d templates" % nt, pr)
        for stale in ("All 12 public box structures", "All 12 structures", " 58 templates", "58종 템플릿",
                      "1 Beta preview", "Beta 미리보기 1종", "11 verified sellable", "17 Beta preview",
                      "검증 11종", "Beta 미리보기 17종"):
            self.assertNotIn(stale, home + cat + pr + ko, stale)

    def test_paid_export_locked_but_preview_open(self):
        for slug in BETA_ONLY:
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
        # 2026-12-28: promoted structures are sellable — the export gate is the pass gate (402
        # "A one-time Dieline Pass is required"), never the Beta lock (403 beta_preview_only)
        for slug in PROMOTED:
            m = g.STRUCTURES[slug]
            d0 = m["default"]
            qs = "L=%s&W=%s&H=%s&board=%s&bleed=3" % (d0["L"], d0["W"], d0["H"], m["board"])
            r = self.c.get("/api/export/%s/svg?%s" % (slug, qs))
            self.assertEqual(r.status_code, 402, slug)
            self.assertNotIn("beta_preview_only", r.get_data(as_text=True), slug)
            api = self.c.get("/api/dieline/%s?%s" % (slug, qs))
            self.assertEqual(api.status_code, 200, slug)
            self.assertTrue(api.get_json()["ok"], slug)
            page = self.c.get("/dieline/%s" % slug)
            self.assertEqual(page.status_code, 200, slug)
            html = page.get_data(as_text=True)
            self.assertNotIn('name="robots" content="noindex', html, slug)
            self.assertNotIn("Beta / preview only", html, slug)
            self.assertIn('data-export="svg"', html, slug)
            self.assertIn('id="convWedge"', html, slug)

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
                pp = os.path.join(ROOT, "static", "thumbs_pbr", "p", p["slug"] + ".webp")
                self.assertGreaterEqual(os.path.getsize(pp), 2600, p["slug"])


# --------------------------------------------------------------------------- 3D fold
class ReopenBatch1FoldTests(unittest.TestCase):
    def test_no_penetration_at_sampled_stops(self):
        for slug in BATCH:
            m = g.STRUCTURES[slug]
            d0 = m["default"]
            doc = g.build_dieline(slug, d0["L"], d0["W"], d0["H"], board=m["board"])
            for s in STOPS:
                self.assertEqual(_pen_pairs(doc, s), [], "%s @ s=%.2f" % (slug, s))

    def test_envelope_matches_outer_dims(self):
        for slug in BATCH:
            m = g.STRUCTURES[slug]
            d0 = m["default"]
            doc = g.build_dieline(slug, d0["L"], d0["W"], d0["H"], board=m["board"])
            wf = world_faces(doc, 1.0)
            pts = [p for poly in wf.values() for p in poly]
            spans = sorted(max(p[k] for p in pts) - min(p[k] for p in pts) for k in range(3))
            outer = sorted(doc["dims"]["outer"][k] for k in ("L", "W", "H"))
            for got, want in zip(spans, outer):
                # mid-surface model span sits inside the exterior outer dims by <= board thickness
                self.assertLessEqual(got - want, 0.5, slug)
                self.assertGreaterEqual(got - want, -(doc["board"]["t"] + 2.0), slug)

    def test_two_piece_lid_labels_waypoints_and_outer(self):
        doc = g.build_dieline("two-piece-box", 180, 120, 60)
        labels = {f["id"]: f["label"] for f in doc["model"]["faces"]}
        self.assertEqual(labels["l_base"], "LID PANEL")
        self.assertEqual(labels["l_front"], "LID FRONT WALL")
        self.assertEqual(labels["l_back"], "LID BACK WALL")
        self.assertEqual(labels["l_left"], "LID SIDE WALL")
        self.assertEqual(labels["b_base"], "BASE PANEL")
        lid = next(p for p in doc["model"]["parts"] if p["id"] == "lid")
        self.assertEqual(len(lid["waypoints"]), 2)
        self.assertEqual(lid["waypoints"][0][:2], [0.0, 0.0])       # lift straight up at the tile
        self.assertEqual(lid["waypoints"][1][:2], lid["offset"][:2])  # hover above the base
        self.assertGreater(lid["waypoints"][0][2], lid["offset"][2] + 60.0)
        # both trays finish folding before the lid starts its waypointed move
        for f in doc["model"]["faces"]:
            if f["id"].startswith("l_") and f.get("fold_e") is not None:
                self.assertLessEqual(f["fold_e"], lid["fs"] + 1e-9, f["id"])
        self.assertAlmostEqual(doc["dims"]["outer"]["L"], 180 + 4 * 0.5 + 0.8, places=2)
        self.assertAlmostEqual(doc["dims"]["outer"]["H"], 60 + 2 * 0.5 + 0.8, places=2)

    def test_drawer_sleeve_slides_along_tube_axis(self):
        doc = g.build_dieline("drawer-box", 150, 100, 35)
        sleeve = next(p for p in doc["model"]["parts"] if p["id"] == "lid")
        ox, oy, _ = sleeve["offset"]
        wp0, wp1 = sleeve["waypoints"]
        self.assertEqual(wp0[0], 0.0)          # park: move straight behind the tray first
        self.assertEqual(wp1[0], ox)
        self.assertEqual(wp0[1], wp1[1])
        self.assertGreater(wp1[1], 0.0)        # parked clear behind the tray
        self.assertEqual(wp1[1], wp0[1])       # then slide along the tube axis (y) to the final oy
        for f in doc["model"]["faces"]:
            if f["id"].startswith("l_") and f.get("fold_e") is not None and f["id"] != "l_glue":
                self.assertLessEqual(f["fold_e"], sleeve["fs"] + 1e-9, f["id"])
        self.assertAlmostEqual(doc["dims"]["outer"]["L"], 150 + 3 * 0.5 + 2.4, places=2)
        self.assertAlmostEqual(doc["dims"]["outer"]["W"], 100 + 3 * 0.5 + 2.4, places=2)
        self.assertIn("SLEEVE", [a["text"] for a in doc["layers"]["annotations"] if a["kind"] == "text"])

    def test_cupcake_insert_drops_before_lid_closes(self):
        doc = g.build_dieline("cupcake-carrier-4", 280, 200, 95, board="eflute")
        ins = next(p for p in doc["model"]["parts"] if p["id"] == "insert")
        self.assertEqual(len(ins["waypoints"]), 2)
        self.assertEqual(ins["waypoints"][0][:2], [0.0, 0.0])
        self.assertEqual(ins["waypoints"][1][:2], ins["offset"][:2])
        self.assertGreater(ins["waypoints"][0][2], 300.0)
        by = {f["id"]: f for f in doc["model"]["faces"]}
        self.assertLessEqual(ins["fe"], by["lid"]["fold_s"] + 1e-9)
        self.assertEqual((by["lid"]["fold_s"], by["lid"]["fold_e"]), (0.60, 0.82))
        self.assertEqual((by["sk_front"]["fold_s"], by["sk_front"]["fold_e"]), (0.82, 1.0))
        self.assertAlmostEqual(doc["dims"]["outer"]["L"], 280 + 2 * 1.5 + 6.0, places=2)
        self.assertAlmostEqual(doc["dims"]["outer"]["W"], 200 + 2 * 1.5 + 6.0, places=2)

    def test_bottle_carrier_heights_and_split_cross_dividers(self):
        doc = g.build_dieline("bottle-carrier-4", 130, 110, 190, board="eflute")
        wf = world_faces(doc, 1.0)
        H_t = 190 + 1.5
        top = max(p[2] for p in wf["dl_wall"])
        self.assertAlmostEqual(top, H_t + 0.75, delta=0.5)        # was 261.2 (68 mm overshoot)
        self.assertAlmostEqual(max(p[2] for p in wf["dc1f_wall"]), 0.46 * H_t + 2.25, delta=0.5)
        self.assertAlmostEqual(max(p[2] for p in wf["dc1b_wall"]), 0.46 * H_t + 2.25, delta=0.5)
        # split cross divider: front + back half, both tray-wall height, no overlap with DL wall
        xs = [p[0] for p in wf["dc1f_wall"]]
        self.assertAlmostEqual(min(xs), max(xs), places=1)  # vertical sheet across x
        ys_f = sorted(round(p[1], 1) for p in wf["dc1f_wall"])
        ys_b = sorted(round(p[1], 1) for p in wf["dc1b_wall"])
        self.assertLess(max(ys_f), min(ys_b))               # 1.5 mm gap around the DL wall plane
        self.assertGreater(min(ys_f), -110.75 - 0.1)        # stops inside the tray walls
        self.assertLess(max(ys_b), -0.75 + 0.1)
        for pid in ("dl", "dc1f", "dc1b"):
            part = next(p for p in doc["model"]["parts"] if p["id"] == pid)
            self.assertEqual(len(part["waypoints"]), 2, pid)
            self.assertEqual(part["waypoints"][0][:2], [0.0, 0.0], pid)
        texts = [a["text"] for a in doc["layers"]["annotations"] if a["kind"] == "text"]
        self.assertIn("HANDLE DIVIDER", texts)
        self.assertIn("CROSS DIVIDER", texts)
        self.assertNotIn("DL", texts)
        self.assertNotIn("DC1", texts)
        self.assertAlmostEqual(doc["dims"]["outer"]["H"], 193.0, places=2)

    def test_gable_handle_label_on_grip_band_and_bottom_order(self):
        doc = g.build_dieline("gable-box", 160, 90, 100)
        faces = doc["model"]["faces"]
        by = {f["id"]: f for f in faces}
        anns = [a for a in doc["layers"]["annotations"] if a["kind"] == "text" and a["text"] == "HANDLE"]
        self.assertEqual(len(anns), 2)
        for fid, a in zip(("handle_front", "handle_back"), anns):
            # annotations are in flat sheet coords; model polys have y negated
            ys = [-p[1] for p in by[fid]["poly"]]
            hole = next(h for h in doc["layers"]["holes"] if h.get("face") == fid)
            hys = [p[1] for p in hole["points"]]
            band_tip = min(hys) - min(ys)
            band_hinge = max(ys) - max(hys)
            # annotation baseline sits inside the solid grip band, never inside the finger hole
            self.assertLess(a["y"], min(hys) - 1.0)
            self.assertGreater(a["y"], min(ys))
            self.assertGreaterEqual(min(band_tip, band_hinge), 5.0)
        # 1-2-3 bottom staggered: side tabs (1) -> back flap (2) -> front flap (3), the front flap
        # only starts once the side tabs are seated
        side, back, front = by["bot_side_side_l"], by["bot_back"], by["bot_front"]
        self.assertLess(side["fold_s"], back["fold_s"])
        self.assertLess(back["fold_s"], front["fold_s"])
        self.assertLessEqual(side["fold_e"], front["fold_s"] + 1e-9)
        self.assertGreaterEqual(front["fold_e"], 0.78)
        # B-flute is refused honestly (roof + handle cannot fold in 3 mm board)
        with self.assertRaises(g.GeometryError):
            g.build_dieline("gable-box", 160, 90, 100, board="bflute")

    def test_preview_label_and_title_fit(self):
        # cupcake side LID SKIRT (32.8 mm panel on a 780 mm blank) shrinks to fit the panel in the
        # live preview scale (was 60 mm wide and spilled across the dome lid)
        doc = g.build_dieline("cupcake-carrier-4", 280, 200, 95, board="eflute")
        skirts = [a for a in doc["layers"]["annotations"]
                  if a["kind"] == "text" and a["text"] == "LID SKIRT"]
        self.assertEqual(len(skirts), 3)
        narrow = sorted(a["size"] for a in skirts)[:2]
        for sz in narrow:
            self.assertLess(sz, 2.4)
        # title clipping fix lives in the preview renderer
        with open(os.path.join(ROOT, "static", "js", "generator.js"), encoding="utf-8") as fh:
            js = fh.read()
        self.assertIn("var tfs = 3.2 * ts;", js)
        self.assertIn("var tdy = Math.max(0, tfs * 0.82 - 3.2);", js)


if __name__ == "__main__":
    unittest.main()
