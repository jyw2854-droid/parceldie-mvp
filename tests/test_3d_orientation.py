"""Regression tests for the 3D fold preview orientation / overlap fixes (2026-12-23).

Guards:
  * the boxes stand the right way up: base on the floor (z = 0), lid/top up, FRONT panel facing -y
  * tube structures (box height along the flat sheet's y axis) are flagged upAxis 'y'; mailer-box
    and sleeve-box fold with z already = box height, so they must NOT be turned on their side
  * no two faces stay coplanar & overlapping at the closed state (double walls, ears, flap stacks)
  * nothing pokes through the floor when the box is closed
"""
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dieline import geometry as g  # noqa: E402

_RIG = [s for s in g.STRUCTURE_ORDER if s != "pillow-box"]
_TUBE = ["rsc-shipping-box", "tuck-end-carton", "straight-tuck-end",
         "auto-lock-bottom", "snap-lock-bottom", "gable-box", "suitcase-box", "hsc-box",
         "cup-sleeve", "noodle-takeout", "paper-bag", "tote-box", "stand-up-pouch",
         "triangular-mailer", "five-panel-folder", "full-overlap-rsc", "dispenser-box",
         "hex-tube-tall", "cone-box",
         "popcorn-box", "sushi-boat-tray", "coffee-bag-gusset", "round-cylinder-tube", "oval-tube-box",
         "euro-hang-box", "trapezoid-cosmetic-box", "star-box", "lantern-gable-box",
         "cookie-window-carton", "juice-tetra-gable", "dropper-serum-box", "lipstick-slim-carton",
         "soap-band-belly", "blister-pharma-carton", "hang-tab-sleeve", "heart-box"]
# flat folded structures (their thickness is the board stack, not the H dimension)
_FLAT = {"rigid-envelope", "cd-sleeve", "hang-card-blister", "header-bag-card", "folder-pocket-a4",
         "envelope-clasp-mailer"}
_FRONT_FACE = {
    "mailer-box": "front", "rsc-shipping-box": "p1", "tuck-end-carton": "front",
    "straight-tuck-end": "front", "auto-lock-bottom": "front", "snap-lock-bottom": "front",
    "gable-box": "front", "two-piece-box": "b_front", "display-tray": "front",
    "flip-top-box": "front", "drawer-box": "b_front", "hsc-box": "p1", "suitcase-box": "front",
}
_TOP_FACE = {
    "mailer-box": "lid", "rsc-shipping-box": "tf1", "tuck-end-carton": "top_closure",
    "straight-tuck-end": "top_closure", "auto-lock-bottom": "top_closure",
    "snap-lock-bottom": "top_closure", "gable-box": "handle_front", "two-piece-box": "l_base",
    "hexagon-box": "l_base", "octagon-box": "l_base",
    "flip-top-box": "lid", "drawer-box": "l_top", "hsc-box": "tf1", "suitcase-box": "handle_front",
}


def _newell(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return [nx / ln, ny / ln, nz / ln]


def _world_faces(doc, s=1.0):
    """Folded faces with lift + nudge + the upright presentation turn (mirrors three-lite.js)."""
    model = doc["model"]
    folded = g.fold_check(doc, s)
    tube = model.get("upAxis") == "y"
    out = {}
    for f in model["faces"]:
        pts = [[p[0], p[1], p[2]] for p in folded[f["id"]]]
        n = _newell(pts)
        if f.get("lift"):
            pts = [[p[i] + n[i] * f["lift"] * s for i in range(3)] for p in pts]
        if f.get("nudge"):
            pts = [[p[i] + f["nudge"][i] * s for i in range(3)] for p in pts]
        tilt = model.get("tiltX") or 0.0
        if tilt:
            th = math.radians(tilt)
            ct, st = math.cos(th), math.sin(th)
            pts = [[p[0], p[1] * ct - p[2] * st, p[1] * st + p[2] * ct] for p in pts]
        if tube:
            # R_x(90°) then R_z(180°): (-x, z, y)
            pts = [[-p[0], p[2], p[1]] for p in pts]
        out[f["id"]] = pts
    return out


def _area2d(poly):
    a = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def _clip(subject, clip):
    def inside(p, a, b):
        return (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0]) >= -1e-9

    def inter(p, q, a, b):
        x1, y1 = p
        x2, y2 = q
        x3, y3 = a
        x4, y4 = b
        den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        if abs(den) < 1e-12:
            return q
        t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))

    out = list(subject)
    for i in range(len(clip)):
        a, b = clip[i], clip[(i + 1) % len(clip)]
        inp = out
        out = []
        if not inp:
            break
        s = inp[-1]
        for e in inp:
            if inside(e, a, b):
                if not inside(s, a, b):
                    out.append(inter(s, e, a, b))
                out.append(e)
            elif inside(s, a, b):
                out.append(inter(s, e, a, b))
            s = e
    return out


def _coplanar_overlaps(faces, eps=0.05, min_area=4.0):
    ids = list(faces)
    hits = []
    cache = {i: (_newell(faces[i]), [sum(p[k] for p in faces[i]) / len(faces[i]) for k in range(3)]) for i in ids}
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            ia, ib = ids[a], ids[b]
            na, ca = cache[ia]
            nb, cb = cache[ib]
            if abs(sum(na[k] * nb[k] for k in range(3))) < 0.999:
                continue
            dist = abs(sum((cb[k] - ca[k]) * na[k] for k in range(3)))
            if dist > eps:
                continue
            ax = [1, 0, 0] if abs(na[0]) < 0.9 else [0, 1, 0]
            u = [ax[1] * na[2] - ax[2] * na[1], ax[2] * na[0] - ax[0] * na[2], ax[0] * na[1] - ax[1] * na[0]]
            ln = math.sqrt(sum(v * v for v in u)) or 1.0
            u = [v / ln for v in u]
            v = [na[1] * u[2] - na[2] * u[1], na[2] * u[0] - na[0] * u[2], na[0] * u[1] - na[1] * u[0]]
            pa = [(sum(p[k] * u[k] for k in range(3)), sum(p[k] * v[k] for k in range(3))) for p in faces[ia]]
            pb = [(sum(p[k] * u[k] for k in range(3)), sum(p[k] * v[k] for k in range(3))) for p in faces[ib]]
            if _area2d(pa) < 0:
                pa = pa[::-1]
            if _area2d(pb) < 0:
                pb = pb[::-1]
            inter = _clip(pb, pa)
            if len(inter) >= 3 and abs(_area2d(inter)) > min_area:
                hits.append((ia, ib, round(dist, 2), round(abs(_area2d(inter)), 1)))
    return hits


class OrientationTests(unittest.TestCase):
    def test_up_axis_flags(self):
        for slug in g.STRUCTURE_ORDER:
            doc = g.build_dieline(slug, 100, 80, 60)
            m = doc["model"]
            if m["type"] != "rig":
                continue
            if slug in _TUBE:
                self.assertEqual(m["upAxis"], "y", slug)
            else:
                self.assertEqual(m["upAxis"], "z", slug + " must already fold with base on the floor")

    def test_mailer_and_sleeve_fold_upright_without_extra_turn(self):
        for slug in ("mailer-box", "sleeve-box"):
            doc = g.build_dieline(slug, 100, 80, 60)
            faces = _world_faces(doc)
            zs = [p[2] for pts in faces.values() for p in pts]
            t = doc["params"]["t"]
            # 2026-12-28 FEFCO 0503 promotion: the sleeve glue seam is factory-glued flat and
            # seats on the OUTER face of the bottom panel (mid-surface convention: the base
            # mid-surface is z = 0, its outer face is z = −t/2).  Every other face keeps the
            # base on the z = 0 floor.
            glue_ids = {f["id"] for f in doc["model"]["faces"] if f.get("is_glue")}
            zs_ng = [p[2] for fid, pts in faces.items() if fid not in glue_ids for p in pts]
            self.assertAlmostEqual(min(zs_ng), 0.0, delta=0.05, msg=slug)  # base on the floor
            self.assertGreaterEqual(min(zs), -t / 2.0 - 0.05, slug)
            self.assertGreater(max(zs), 60.0, slug)                      # walls / lid rise above
            self.assertLess(max(zs), 60.0 + t + 3.0, slug)

    def test_closed_boxes_rest_on_the_floor(self):
        for slug in _RIG:
            if slug in _FLAT:
                doc = g.build_dieline(slug, 100, 80, 60)
                zs = [p[2] for pts in _world_faces(doc).values() for p in pts]
                self.assertGreaterEqual(min(zs), -0.05, slug)
                self.assertLess(min(zs), 0.5, slug)
                continue
            doc = g.build_dieline(slug, 100, 80, 60)
            faces = _world_faces(doc)
            zs = [p[2] for pts in faces.values() for p in pts]
            zmin, zmax = min(zs), max(zs)
            H = doc["dims"]["inner"]["H"]
            t = doc["params"]["t"]
            if slug in _TUBE:
                # tube boxes stand with their base plane at z = -Hm (camera auto-centres the model);
                # the score panel height is H + t (or H for the FEFCO 0201 RSC, whose outer
                # height adds the flap stack instead of the panel itself)
                self.assertGreaterEqual(zmin, -(H + t) - 2.5, slug)
                self.assertLessEqual(zmin, -H + 0.6, slug)
                self.assertGreaterEqual(zmax, 0.0, slug)   # lids/closures reach the top
            else:
                glue_ids = {f["id"] for f in doc["model"]["faces"] if f.get("is_glue")}
                zs_ng = [p[2] for fid, pts in faces.items() if fid not in glue_ids for p in pts]
                zs_g = [p[2] for fid, pts in faces.items() if fid in glue_ids for p in pts]
                self.assertGreaterEqual(min(zs_ng), -0.05, "%s: something pokes through the floor (z=%.2f)" % (slug, min(zs_ng)))
                if zs_g:
                    # a glue seam may seat on the outer face of the base (mid-surface at −t/2)
                    self.assertGreaterEqual(min(zs_g), -(t / 2.0) - 0.05,
                                            "%s: glue seam below the outer base face (z=%.2f)" % (slug, min(zs_g)))
                self.assertLess(zmin, 0.5, "%s: base must sit on the z=0 floor" % slug)
                self.assertGreater(zmax, H, slug)

    def test_front_panel_faces_front_camera(self):
        for slug, fid in _FRONT_FACE.items():
            doc = g.build_dieline(slug, 100, 80, 60)
            faces = _world_faces(doc)
            allp = [p for pts in faces.values() for p in pts]
            cy = (min(p[1] for p in allp) + max(p[1] for p in allp)) / 2
            fy = sum(p[1] for p in faces[fid]) / len(faces[fid])
            self.assertLess(fy, cy, "%s: %s must face -y (Front)" % (slug, fid))

    def test_top_face_is_up(self):
        for slug, fid in _TOP_FACE.items():
            doc = g.build_dieline(slug, 100, 80, 60)
            faces = _world_faces(doc)
            allp = [p for pts in faces.values() for p in pts]
            lo, hi = min(p[2] for p in allp), max(p[2] for p in allp)
            cz = sum(p[2] for p in faces[fid]) / len(faces[fid])
            self.assertGreater(cz, lo + 0.7 * (hi - lo), "%s: %s must be the top face" % (slug, fid))


class OverlapTests(unittest.TestCase):
    def test_no_coplanar_overlaps_closed(self):
        from dieline import production_spec as spec
        for slug in _RIG:
            for board in ("fc350", "eflute", "bflute"):
                if spec.board_check(slug, board, g.BOARD_BY_KEY[board]["t"])["level"] == "block":
                    continue  # blocked by the Phase 2 board × structure matrix
                for (L, W, H) in ((100, 80, 60), (200, 150, 50)):
                    doc = g.build_dieline(slug, L, W, H, board=board)
                    hits = _coplanar_overlaps(_world_faces(doc))
                    self.assertEqual(hits, [], "%s %s %s: %s" % (slug, board, (L, W, H), hits[:4]))

    def test_mailer_ears_hide_between_outer_and_inner_wall(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50)
        faces = _world_faces(doc)
        outer = [p[0] for p in faces["wl_outer"]]
        inner = [p[0] for p in faces["wl_inner"]]
        x_out, x_in = max(outer), min(inner)
        self.assertGreater(x_in, x_out)
        # the corner ears (front / back walls) tuck into the rolled double-wall channel
        for ear in ("front_ear_l", "back_ear_l"):
            xs = [p[0] for p in faces[ear]]
            self.assertGreater(min(xs), x_out + 0.05, ear)
            self.assertLess(max(xs), x_in, ear)
        # 2026-12-25: the lid ears fold down OUTSIDE the outer wall (lid skirt) — inside the
        # channel they pierced the roll cap along 101 mm
        xs = [p[0] for p in faces["lid_ear_l"]]
        self.assertLess(max(xs), x_out - 0.05, "lid_ear_l")
        x_out_r = min(p[0] for p in faces["wr_outer"])
        xs = [p[0] for p in faces["lid_ear_r"]]
        self.assertGreater(min(xs), x_out_r + 0.05, "lid_ear_r")

    def test_mailer_lock_tabs_end_on_floor(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50)
        zs = [p[2] for p in _world_faces(doc)["wl_inner"]]
        self.assertGreaterEqual(min(zs), -0.05)
        self.assertLess(min(zs), 1.0)


if __name__ == "__main__":
    unittest.main()
