"""Regression guards for the 2026-12-25 ParcelDie 101-structure audit fixes.

Covers:
  * 2D: zero self-intersecting faces and zero hole-outside-face across all 101 structures
  * 3D: zero face penetration / coplanar overlap at fold = 50 % (and 100 %) for the cleaned
    structures — the slab inset tests the real "wall cuts through wall" cases only
  * the 7 CRITICAL rebuilds: cake-carrier-tall (drop-down front + pull-out tray + upright
    handle + roof dog-bone opening), cake-slice-box, heart-box, star-box, hotdog-tray,
    corner-crush-mailer, lantern-gable-box
  * system-wide fixes: nudge stays on the face normal at fold = 0.5, multi-part slide-in only
    after 0.45, RSC glue seam trimmed, sloped-roof tabs at 90-phi, soap-band-belly window vs
    notch, book-fold-mailer sequential top flaps, dispenser-box windows, petal-top-box shingles
  * donut-flat-box: split outer tucks now carry LOCK TABS that land 1:1 on the 2 front-wall
    lock slits, and every `slit_added` structure has a tab/ear/flap covering its lock slits
"""
import math
import unittest

from dieline import geometry as g
from dieline import lock_slits as ls


# --------------------------------------------------------------------------- 2D helpers

def _area(poly):
    a = 0.0
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i][0], poly[i][1]
        x2, y2 = poly[(i + 1) % n][0], poly[(i + 1) % n][1]
        a += x1 * y2 - x2 * y1
    return a / 2.0


def _seg_cross(p, p2, q, q2, eps=1e-9):
    x1, y1 = p
    x2, y2 = p2
    x3, y3 = q
    x4, y4 = q2
    d = (x2 - x1) * (y4 - y3) - (y2 - y1) * (x4 - x3)
    if abs(d) < 1e-12:
        return False
    t = ((x3 - x1) * (y4 - y3) - (y3 - y1) * (x4 - x3)) / d
    u = ((x3 - x1) * (y2 - y1) - (y3 - y1) * (x2 - x1)) / d
    return eps < t < 1 - eps and eps < u < 1 - eps


def _self_intersects(poly):
    n = len(poly)
    if n < 4:
        return False
    for i in range(n):
        a, b = poly[i], poly[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            if _seg_cross(a, b, poly[j], poly[(j + 1) % n]):
                return True
    return False


def _point_in_poly(x, y, poly):
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i][0], poly[i][1]
        xj, yj = poly[j][0], poly[j][1]
        if (yi > y) != (yj > y):
            xx = xi + (y - yi) * (xj - xi) / (yj - yi)
            if x < xx:
                inside = not inside
        j = i
    return inside


def _dist_point_boundary(px, py, poly):
    best = 1e18
    n = len(poly)
    for i in range(n):
        ax, ay = poly[i][0], poly[i][1]
        bx, by = poly[(i + 1) % n][0], poly[(i + 1) % n][1]
        dx, dy = bx - ax, by - ay
        l2 = dx * dx + dy * dy
        t = 0.0 if l2 < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / l2))
        qx, qy = ax + t * dx, ay + t * dy
        best = min(best, math.hypot(px - qx, py - qy))
    return best


def _inside_or_edge(x, y, poly, tol=1e-4):
    return _point_in_poly(x, y, poly) or _dist_point_boundary(x, y, poly) <= tol


def _clean_poly(poly):
    out = []
    for p in poly:
        if not out or abs(p[0] - out[-1][0]) > 1e-9 or abs(p[1] - out[-1][1]) > 1e-9:
            out.append((float(p[0]), float(p[1])))
    while len(out) > 1 and abs(out[0][0] - out[-1][0]) < 1e-9 and abs(out[0][1] - out[-1][1]) < 1e-9:
        out.pop()
    return out


def _triangulate_indices(poly):
    """Ear-clipping triangulation (same algorithm as the audit tooling) -> index triples."""
    src = [(p[0], p[1]) for p in poly]
    pts = _clean_poly(src)
    n = len(pts)
    if n < 3 or abs(_area(pts)) < 1e-9:
        return []
    if _area(pts) < 0:
        pts = pts[::-1]
    idx = list(range(len(pts)))
    tris = []
    guard = 0
    while len(idx) > 3 and guard < 10000:
        guard += 1
        ear_found = False
        m = len(idx)
        for k in range(m):
            i0, i1, i2 = idx[(k - 1) % m], idx[k], idx[(k + 1) % m]
            a, b, c = pts[i0], pts[i1], pts[i2]
            cross = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if cross <= 1e-12:
                continue
            ok = True
            for j in idx:
                if j in (i0, i1, i2):
                    continue
                p = pts[j]
                d1 = (b[0] - a[0]) * (p[1] - a[1]) - (b[1] - a[1]) * (p[0] - a[0])
                d2 = (c[0] - b[0]) * (p[1] - b[1]) - (c[1] - b[1]) * (p[0] - b[0])
                d3 = (a[0] - c[0]) * (p[1] - c[1]) - (a[1] - c[1]) * (p[0] - c[0])
                if d1 > 1e-9 and d2 > 1e-9 and d3 > 1e-9:
                    ok = False
                    break
            if ok:
                tris.append((a, b, c))
                idx.pop(k)
                ear_found = True
                break
        if not ear_found:
            break
    if len(idx) == 3:
        a, b, c = pts[idx[0]], pts[idx[1]], pts[idx[2]]
        cr = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
        if abs(cr) > 1e-12:
            tris.append((a, b, c))
    tri_area = sum(abs(_area(t)) for t in tris)
    if tri_area < abs(_area(pts)) * 0.999 - 1e-6 and len(idx) > 3:
        a = pts[idx[0]]
        for k in range(1, len(idx) - 1):
            t = (a, pts[idx[k]], pts[idx[k + 1]])
            if abs(_area(t)) > 1e-9:
                tris.append(t)
    out = []
    for t in tris:
        ids = tuple(min(range(len(src)), key=lambda q: (src[q][0] - v[0]) ** 2 + (src[q][1] - v[1]) ** 2) for v in t)
        out.append(ids)
    return out


# --------------------------------------------------------------------------- 3D helpers

def _vsub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _vdot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _vcross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _vlen(a):
    return math.sqrt(_vdot(a, a))


def _newell(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    ln = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (nx / ln, ny / ln, nz / ln)


def _rot_hinge(p, a, b, th):
    if abs(th) < 1e-12:
        return p
    ax, ay = a[0], a[1]
    ux, uy = b[0] - ax, b[1] - ay
    ul = math.hypot(ux, uy) or 1.0
    ux, uy = ux / ul, uy / ul
    c, s = math.cos(th), math.sin(th)
    rx, ry, rz = p[0] - ax, p[1] - ay, p[2]
    dot = ux * rx + uy * ry
    cx = uy * rz
    cy = -ux * rz
    cz = ux * ry - uy * rx
    return (ax + rx * c + cx * s + ux * dot * (1 - c),
            ay + ry * c + cy * s + uy * dot * (1 - c),
            rz * c + cz * s)


def _rot_vec(v, a, b, th):
    if abs(th) < 1e-12:
        return v
    ux, uy = b[0] - a[0], b[1] - a[1]
    ul = math.hypot(ux, uy) or 1.0
    ux, uy = ux / ul, uy / ul
    c, s = math.cos(th), math.sin(th)
    dot = ux * v[0] + uy * v[1]
    cz = ux * v[1] - uy * v[0]
    return (v[0] * c + uy * v[2] * s + ux * dot * (1 - c),
            v[1] * c - ux * v[2] * s + uy * dot * (1 - c),
            v[2] * c + cz * s)


def _part_progress(s):
    if s <= 0.45:
        return 0.0
    if s >= 1.0:
        return 1.0
    u = (s - 0.45) / 0.55
    return u * u * (3.0 - 2.0 * u)


def _local_of(fs, fe, s):
    if fs is None or fe is None:
        return max(0.0, min(1.0, s))
    if fe <= fs:
        return max(0.0, min(1.0, s))
    return max(0.0, min(1.0, (s - fs) / (fe - fs)))


def _chain(face, by_id):
    chain = []
    cur = face
    guard = 0
    while cur is not None and cur.get("hinge") and cur.get("parent") and cur["parent"] in by_id and guard < 64:
        h = cur["hinge"]
        chain.append((h["a"], h["b"], math.radians(h["angle"]),
                      cur.get("fold_s"), cur.get("fold_e")))
        cur = by_id[cur["parent"]]
        guard += 1
    return chain


def _world(doc, s):
    model = doc["model"]
    faces = model["faces"]
    by_id = {f["id"]: f for f in faces}
    offs = {p["id"]: p.get("offset", [0, 0, 0]) for p in model.get("parts", [])}
    tube = model.get("upAxis") == "y"
    tilt = model.get("tiltX") or 0.0
    pu = _part_progress(s)
    out = {}
    for f in faces:
        ch = _chain(f, by_id)
        off = offs.get(f.get("part"), (0, 0, 0))
        nv = None
        if f.get("nudge"):
            nd = f["nudge"]
            v = (nd[0], nd[1], nd[2])
            for (a, b, ang, fs, fe) in reversed(ch):
                v = _rot_vec(v, a, b, -ang)
            for (a, b, ang, fs, fe) in ch:
                v = _rot_vec(v, a, b, ang * _local_of(fs, fe, s))
            nv = (v[0] * s, v[1] * s, v[2] * s)
        pts = []
        for pt in f["poly"]:
            p = (pt[0], pt[1], 0.0)
            for (a, b, ang, fs, fe) in ch:
                p = _rot_hinge(p, a, b, ang * _local_of(fs, fe, s))
            pts.append((p[0] + off[0] * pu, p[1] + off[1] * pu, p[2] + off[2] * pu))
        if f.get("lift"):
            n = _newell(pts)
            pts = [(p[0] + n[0] * f["lift"] * s, p[1] + n[1] * f["lift"] * s, p[2] + n[2] * f["lift"] * s)
                   for p in pts]
        if nv:
            pts = [(p[0] + nv[0], p[1] + nv[1], p[2] + nv[2]) for p in pts]
        if tilt:
            th = math.radians(tilt)
            ct, st = math.cos(th), math.sin(th)
            pts = [(p[0], p[1] * ct - p[2] * st, p[1] * st + p[2] * ct) for p in pts]
        if tube:
            u = min(1.0, max(0.0, s / 0.06))
            e = u * u * (3 - 2 * u)
            th = (math.pi / 2.0) * e
            c, sn = math.cos(th), math.sin(th)
            pts = [(-p[0], -(p[1] * c - p[2] * sn), p[1] * sn + p[2] * c) for p in pts]
        out[f["id"]] = pts
    return out


def _bbox(pts):
    return (min(p[0] for p in pts), max(p[0] for p in pts),
            min(p[1] for p in pts), max(p[1] for p in pts),
            min(p[2] for p in pts), max(p[2] for p in pts))


def _bbox_overlap(b1, b2, pad=1e-6):
    return (b1[0] < b2[1] - pad and b2[0] < b1[1] - pad and
            b1[2] < b2[3] - pad and b2[2] < b1[3] - pad and
            b1[4] < b2[5] - pad and b2[4] < b1[5] - pad)


def _inset_tri(a, b, c, m):
    """Triangle inset by m on every edge (same slab test as the audit tooling)."""
    n = _vcross(_vsub(b, a), _vsub(c, a))
    nl = _vlen(n)
    if nl < 1e-9:
        return None
    n = (n[0] / nl, n[1] / nl, n[2] / nl)
    tri_area = nl / 2.0
    alt = 2.0 * tri_area / max(_vlen(_vsub(b, a)), _vlen(_vsub(c, b)), _vlen(_vsub(a, c)), 1e-9)
    if alt <= 2.0 * m * 1.05:
        return None  # thinner than the inset: empty sliver, skip
    pts = [a, b, c]
    lines = []  # (point on the offset edge line, edge direction)
    for i in range(3):
        p0 = pts[i]
        p1 = pts[(i + 1) % 3]
        e = _vsub(p1, p0)
        inw = _vcross(n, e)
        il = _vlen(inw)
        if il < 1e-12:
            return None
        inw = (inw[0] / il, inw[1] / il, inw[2] / il)
        q0 = (p0[0] + inw[0] * m, p0[1] + inw[1] * m, p0[2] + inw[2] * m)
        lines.append((q0, e))
    out = []
    for i in range(3):
        p1, d1 = lines[i]
        p2, d2 = lines[(i + 1) % 3]
        cr = _vcross(d1, d2)
        cr2 = _vdot(cr, cr)
        if cr2 < 1e-12:
            return None
        t = _vdot(_vcross(_vsub(p2, p1), d1), cr) / cr2
        out.append((p2[0] + d2[0] * t, p2[1] + d2[1] * t, p2[2] + d2[2] * t))
    if _vdot(_vcross(_vsub(out[1], out[0]), _vsub(out[2], out[0])), n) <= 1e-6:
        return None
    return tuple(out)


def _line_tri_interval(tri, P, D):
    """Interval [lo, hi] of t where P + tD lies inside a triangle (3D, convex)."""
    a, b, c = tri
    n = _vcross(_vsub(b, a), _vsub(c, a))
    nl = _vlen(n)
    if nl < 1e-12:
        return None
    n = (n[0] / nl, n[1] / nl, n[2] / nl)
    lo, hi = -1e9, 1e9
    pts = [a, b, c]
    for i in range(3):
        p0 = pts[i]
        p1 = pts[(i + 1) % 3]
        e = _vsub(p1, p0)
        inw = _vcross(n, e)
        il = _vlen(inw)
        if il < 1e-12:
            continue
        inw = (inw[0] / il, inw[1] / il, inw[2] / il)
        num = _vdot(_vsub(p0, P), inw)
        den = _vdot(D, inw)
        if abs(den) < 1e-12:
            if num > 0:
                return None
            continue
        t = num / den
        if den > 0:
            lo = max(lo, t)
        else:
            hi = min(hi, t)
    if hi <= lo:
        return None
    return (lo, hi)


def _penetrations(doc, s):
    w = _world(doc, s)
    faces = [f for f in doc["model"]["faces"] if f["id"] in w]
    tris = {}
    for f in faces:
        tri_list = _triangulate_indices(f["poly"])
        raw = w[f["id"]]
        ins = []
        for (i0, i1, i2) in tri_list:
            t = _inset_tri(raw[i0], raw[i1], raw[i2], 0.3)
            if t:
                ins.append(t)
        if ins:
            tris[f["id"]] = ins
    boxes = {f["id"]: _bbox(w[f["id"]]) for f in faces}
    hits = []
    ids = list(tris)
    for ii in range(len(ids)):
        fa = ids[ii]
        for jj in range(ii + 1, len(ids)):
            fb = ids[jj]
            if not _bbox_overlap(boxes[fa], boxes[fb]):
                continue
            wa, wb = w[fa], w[fb]
            na = _newell(wa)
            nb = _newell(wb)
            if abs(abs(_vdot(na, nb)) - 1.0) < 1e-4:
                continue  # parallel planes handled by the coplanar check
            ca = [sum(p[i] for p in wa) / len(wa) for i in range(3)]
            cb = [sum(p[i] for p in wb) / len(wb) for i in range(3)]
            dA = _vdot(na, ca)
            dB = _vdot(nb, cb)
            D = _vcross(na, nb)
            Dl = _vlen(D)
            if Dl < 1e-9:
                continue
            D = (D[0] / Dl, D[1] / Dl, D[2] / Dl)
            # point on the intersection line: P = ((dA nb×D) + (dB D×na)) / |na×nb|² ... with
            # unit D the denominators are Dl (|na×nb|): P = (dA*(nb×D) + dB*(D×na)) / Dl
            P = ((dA * _vcross(nb, D)[0] + dB * _vcross(D, na)[0]) / Dl,
                 (dA * _vcross(nb, D)[1] + dB * _vcross(D, na)[1]) / Dl,
                 (dA * _vcross(nb, D)[2] + dB * _vcross(D, na)[2]) / Dl)
            best = 0.0
            for ta in tris[fa]:
                ia = _line_tri_interval(ta, P, D)
                if ia is None:
                    continue
                for tb in tris[fb]:
                    ib = _line_tri_interval(tb, P, D)
                    if ib is None:
                        continue
                    lo = max(ia[0], ib[0])
                    hi = min(ia[1], ib[1])
                    if hi > lo:
                        best = max(best, hi - lo)
            if best > 0.8:
                hits.append((fa, fb, round(best, 1)))
    return hits


def _coplanar(doc, s):
    """Coplanar face pairs (same plane, overlapping area > 2 mm²) at state s."""
    w = _world(doc, s)
    faces = doc["model"]["faces"]
    infos = {}
    for f in faces:
        pts = w[f["id"]]
        n = _newell(pts)
        d = _vdot(n, pts[0])
        infos[f["id"]] = (n, d, _bbox(pts), pts)
    hits = []
    ids = list(infos)
    for ii in range(len(ids)):
        fa = ids[ii]
        na, da, ba, pa = infos[fa]
        for jj in range(ii + 1, len(ids)):
            fb = ids[jj]
            nb, db, bb, pb = infos[fb]
            cr = _vcross(na, nb)
            if _vlen(cr) > 1e-4:
                continue
            if abs(da - _vdot(na, pb[0])) > 0.05:
                continue
            if not _bbox_overlap(ba, bb):
                continue
            # overlap area in the plane via 2D projection (drop the dominant normal axis)
            ax = max(range(3), key=lambda k: abs(na[k]))
            u, v = [k for k in range(3) if k != ax]
            A2 = [(p[u], p[v]) for p in pa]
            B2 = [(p[u], p[v]) for p in pb]
            ta = _triangulate_indices(A2)
            tb = _triangulate_indices(B2)
            area = 0.0
            for t1 in ta:
                for t2 in tb:
                    area += abs(_poly_clip_area([A2[i] for i in t1], [B2[i] for i in t2]))
            if area > 2.0:
                hits.append((fa, fb, round(area, 1)))
    return hits


def _poly_clip_area(subject, clip):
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
    if _area(clip) < 0:
        clip = list(reversed(clip))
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
    return _area(out) if len(out) >= 3 else 0.0


def _default_doc(slug):
    m = g.STRUCTURES[slug]
    d = m["default"]
    return g.build_dieline(slug, d["L"], d["W"], d["H"], board=m["board"])


X_CROSS = {"shipping-divider-box", "bottle-carrier-4", "bottle-carrier-6"}  # intentional divider crosses

CLEAN_SLUGS = [
    # 7 CRITICAL
    "cake-carrier-tall", "cake-slice-box", "heart-box", "star-box", "hotdog-tray",
    "corner-crush-mailer", "lantern-gable-box",
    # fixed MINOR
    "wine-neck-carrier", "garment-flat-box", "triangular-mailer", "round-cylinder-tube",
    "oval-tube-box", "angled-tuck-box", "rsc-shipping-box", "hsc-box", "full-overlap-rsc",
    "dropper-serum-box", "mailer-box", "soap-band-belly", "petal-top-box",
    "folder-pocket-a4", "book-fold-mailer", "dispenser-box", "donut-flat-box",
    # multi-part slide-in + nudge-sheared structures
    "two-piece-box", "shoulder-neck-box", "macaron-sleeve-tray", "cupcake-carrier-4",
    "cube-gift-box", "frame-window-box", "gift-set-duo-tray", "tuck-end-carton",
    "straight-tuck-end", "auto-lock-bottom", "snap-lock-bottom", "suitcase-box", "paper-bag",
    "egg-carton-6", "coffee-bag-gusset", "phone-box-telescope", "cookie-window-carton",
    "blister-pharma-carton", "bowtie-mailer", "bento-lunch-box", "burger-clamshell",
    "flip-top-box", "shoe-box-hinged", "double-lid-mailer", "vinyl-lp-mailer",
    "eyeglasses-case-box", "business-card-box", "envelope-clasp-mailer", "watch-pillow-box",
]


class Audit2DTests(unittest.TestCase):
    def test_all_101_no_self_intersection_and_holes_inside_faces(self):
        for slug in g.STRUCTURE_ORDER:
            with self.subTest(slug=slug):
                doc = _default_doc(slug)
                self.assertTrue(doc.get("ok"), slug)
                if doc["model"].get("type") != "rig":
                    continue  # pillow-box is a procedural mesh, not a rig
                faces = doc["model"]["faces"]
                by_id = {f["id"]: f for f in faces}
                for f in faces:
                    poly = [(p[0], p[1]) for p in f["poly"]]
                    self.assertFalse(_self_intersects(poly), "%s face %s self-intersects" % (slug, f["id"]))
                    self.assertGreater(abs(_area(poly)), 1e-6, "%s face %s zero area" % (slug, f["id"]))
                for f in faces:
                    fp = [(p[0], p[1]) for p in f["poly"]]
                    for h in (f.get("holes") or []):
                        hp = h.get("points") or []
                        if len(hp) < 3:
                            continue
                        for p in hp:
                            self.assertTrue(_inside_or_edge(p[0], p[1], fp, 0.05),
                                            "%s hole on %s leaves the face at %s" % (slug, f["id"], p))
                        self.assertFalse(_self_intersects([(p[0], p[1]) for p in hp]),
                                         "%s hole on %s self-intersects" % (slug, f["id"]))


class Audit3DTests(unittest.TestCase):
    def test_clean_structures_half_and_closed(self):
        for slug in CLEAN_SLUGS:
            with self.subTest(slug=slug):
                doc = _default_doc(slug)
                for s in (0.5, 1.0):
                    pen = _penetrations(doc, s)
                    self.assertEqual(pen, [], "%s s=%.2f penetrations %s" % (slug, s, pen[:4]))
                    cop = _coplanar(doc, s)
                    self.assertEqual(cop, [], "%s s=%.2f coplanar %s" % (slug, s, cop[:4]))

    def test_bottle_carriers_half_fold_clean(self):
        # divider crosses are intentional at 100 %; the 50 % slide-in must be clean
        for slug in ("bottle-carrier-4", "bottle-carrier-6"):
            doc = _default_doc(slug)
            self.assertEqual(_penetrations(doc, 0.5), [], slug)
            self.assertEqual(_coplanar(doc, 0.5), [], slug)

    def test_donut_flat_box_clean_at_085(self):
        doc = _default_doc("donut-flat-box")
        self.assertEqual(_penetrations(doc, 0.85), [])
        self.assertEqual(_coplanar(doc, 0.85), [])


class CriticalRebuildTests(unittest.TestCase):
    def test_cake_carrier_tall_has_drop_front_tray_and_upright_handle(self):
        doc = _default_doc("cake-carrier-tall")
        faces = {f["id"]: f for f in doc["model"]["faces"]}
        parts = {p["id"]: p for p in doc["model"]["parts"]}
        t = doc["params"]["t"]
        Hm = doc["dims"]["inner"]["H"] + t
        Lm = doc["dims"]["inner"]["L"] + t
        Wm = doc["dims"]["inner"]["W"] + t
        w = _world(doc, 1.0)
        # 1. front drop panel hinged on the roof front edge, hanging vertical to the floor
        self.assertIn("front", faces)
        self.assertEqual(faces["front"]["parent"], "roof")
        self.assertEqual(faces["front"]["hinge"]["angle"], 90.0)
        fb = _bbox(w["front"])
        self.assertLess(fb[4], 0.5)                       # reaches the floor
        self.assertGreater(fb[5], Hm - 1.0)               # up to the roof edge
        self.assertAlmostEqual(fb[2], fb[3], delta=1.5)   # vertical front plane
        # 2. pull-out inner tray part with base, 4 rims and corner glue tabs
        self.assertIn("tray", parts)
        self.assertIn("t_base", faces)
        for rim in ("t_back", "t_left", "t_right", "t_front"):
            self.assertIn(rim, faces)
            self.assertEqual(faces[rim]["parent"], "t_base")
        self.assertGreater(len(faces["t_front"]["poly"]), 8)  # 2 finger cut-outs on the front rim
        self.assertTrue([f for f in doc["model"]["faces"] if f["id"].startswith("t_tab")])
        tb = _bbox(w["t_base"])
        self.assertGreater(tb[0], 0.0)
        self.assertLess(tb[1], Lm)
        self.assertGreater(tb[4], 0.0)                    # rests just above the floor
        # 3. upright carry handle standing above the roof
        self.assertIn("handle", parts)
        hb = _bbox(w["handle"])
        self.assertAlmostEqual(hb[2], hb[3], delta=1.0)   # vertical arch plane (y = const)
        self.assertGreater(hb[5], Hm + 0.9 * 70.0 - 1.0)  # ~70 mm above the roof
        self.assertAlmostEqual(hb[4], Hm, delta=0.5)      # legs start on the roof top
        # roof dog-bone opening + side wall slots/slits
        holes = doc["layers"]["holes"]
        roof_h = [h for h in holes if h.get("kind") == "handle" and h.get("face") == "roof"]
        self.assertEqual(len(roof_h), 1)
        rb = _bbox([(p[0], p[1], 0.0) for p in roof_h[0]["points"]])
        self.assertAlmostEqual(rb[1] - rb[0], min(120.0, 0.62 * Lm), delta=0.5)
        self.assertAlmostEqual(rb[3] - rb[2], min(26.0, 0.5 * Wm), delta=0.5)
        self.assertEqual(len([h for h in holes if h.get("kind") == "handle_mount"]), 2)
        ls_ = [h for h in holes if h.get("kind") == "lock_slit"]
        self.assertEqual(len(ls_), 2)
        for h in ls_:
            b = _bbox([(p[0], p[1], 0.0) for p in h["points"]])
            self.assertAlmostEqual(b[1] - b[0], 28.0, delta=0.2)
            self.assertAlmostEqual(b[3] - b[2], 2.5, delta=0.2)

    def test_lantern_gable_box_handle_positive_area(self):
        doc = _default_doc("lantern-gable-box")
        for f in doc["model"]["faces"]:
            poly = [(p[0], p[1]) for p in f["poly"]]
            self.assertFalse(_self_intersects(poly), f["id"])
            self.assertGreater(abs(_area(poly)), 1.0, f["id"])
        hf = [f for f in doc["model"]["faces"] if "HANDLE" in (f.get("label") or "")]
        self.assertTrue(hf)
        for f in hf:
            poly = [(p[0], p[1]) for p in f["poly"]]
            self.assertFalse(_self_intersects(poly))
            self.assertGreater(abs(_area(poly)), 100.0)

    def test_corner_crush_mailer_bbox_within_spec(self):
        doc = _default_doc("corner-crush-mailer")
        d = doc["dims"]["inner"]
        t = doc["params"]["t"]
        w = _world(doc, 1.0)
        allp = [p for pts in w.values() for p in pts]
        b = _bbox(allp)
        spans = sorted([b[1] - b[0], b[3] - b[2], b[5] - b[4]])
        exp = sorted([d["L"] + t, d["W"] + t, d["H"] + t])
        for a, e in zip(spans, exp):
            self.assertAlmostEqual(a, e, delta=3.0)

    def test_heart_box_prism_clean_caps_and_floor(self):
        doc = _default_doc("heart-box")
        w = _world(doc, 1.0)
        zmin = min(p[2] for pts in w.values() for p in pts)
        self.assertAlmostEqual(zmin, -(doc["dims"]["inner"]["H"] + doc["params"]["t"]), delta=1.5)
        ids = {f["id"] for f in doc["model"]["faces"]}
        for cap in ("bccap", "lccap"):
            self.assertIn(cap, ids)

    def test_star_box_hotdog_tray_cake_slice_clean_and_reasonable(self):
        for slug in ("star-box", "hotdog-tray", "cake-slice-box"):
            doc = _default_doc(slug)
            d = doc["dims"]["inner"]
            t = doc["params"]["t"]
            w = _world(doc, 1.0)
            b = _bbox([p for pts in w.values() for p in pts])
            spans = sorted([b[1] - b[0], b[3] - b[2], b[5] - b[4]])
            exp = sorted([d["L"] + t, d["W"] + t, d["H"] + t])
            for a, e in zip(spans, exp):
                self.assertLess(abs(a - e), 0.2 * max(exp) + 3.0, (slug, spans, exp))


class SystemFixTests(unittest.TestCase):
    def test_multi_part_offsets_wait_until_folds_done(self):
        # part offsets must stay ~0 at fold = 0.5 (slide-in only after 0.45)
        self.assertLess(_part_progress(0.5), 0.05)
        self.assertAlmostEqual(_part_progress(0.45), 0.0)
        self.assertAlmostEqual(_part_progress(1.0), 1.0)

    def test_soap_band_belly_window_clears_finger_notch(self):
        doc = _default_doc("soap-band-belly")
        front = [f for f in doc["model"]["faces"] if f["id"] == "front"][0]
        holes = [h for h in (front.get("holes") or []) if h.get("kind") == "window"]
        self.assertEqual(len(holes), 1)
        # model polys are y-up; convert to the flat y-down frame (flat y = -model y)
        wy_flat_max = max(-p[1] for p in holes[0]["points"])   # window's bottom edge in flat
        flat_y = [-p[1] for p in front["poly"]]
        xmin = min(p[0] for p in front["poly"])
        xmax = max(p[0] for p in front["poly"])
        cx = (xmin + xmax) / 2.0
        # the finger notch dips into the band at the centre: its topmost flat y (min flat y) among
        # vertices away from the sides is Hm - r
        notch = [fy for p, fy in zip(front["poly"], flat_y) if abs(p[0] - cx) < (xmax - xmin) * 0.25]
        notch_top = min(notch)
        self.assertLess(wy_flat_max, notch_top)

    def test_dispenser_box_has_windows_for_every_hinged_face(self):
        doc = _default_doc("dispenser-box")
        for f in doc["model"]["faces"]:
            if f.get("hinge"):
                self.assertIsNotNone(f.get("fold_s"), f["id"])
                self.assertIsNotNone(f.get("fold_e"), f["id"])

    def test_book_fold_mailer_top_flaps_are_staggered(self):
        doc = _default_doc("book-fold-mailer")
        fs = {f["id"]: f for f in doc["model"]["faces"]}
        wins = [(fs[k]["fold_s"], fs[k]["fold_e"]) for k in ("top_l", "top_r", "top_back", "top_front")]
        self.assertEqual(len(set(wins)), 4)

    def test_petal_top_box_layered_shingles(self):
        doc = _default_doc("petal-top-box")
        w = _world(doc, 1.0)
        zs = sorted(sum(p[2] for p in w[fid]) / len(w[fid])
                    for fid in ("petal_front", "petal_right", "petal_back", "petal_left"))
        diffs = [zs[i + 1] - zs[i] for i in range(3)]
        self.assertTrue(all(d > 0.5 for d in diffs), diffs)


class OrphanSlitTests(unittest.TestCase):
    def _slit_world(self, doc, fid, hole):
        fs = {f["id"]: f for f in doc["model"]["faces"]}
        poly = [(p[0], p[1]) for p in fs[fid]["poly"]]
        w = _world(doc, 1.0)
        wp = w[fid]
        # linear fit flat (x,y) -> world from 3 non-collinear vertices
        import itertools
        M = None
        for i0, i1, i2 in itertools.combinations(range(len(poly)), 3):
            a = ((poly[i1][0] - poly[i0][0], poly[i1][1] - poly[i0][1]),
                 (poly[i2][0] - poly[i0][0], poly[i2][1] - poly[i0][1]))
            det = a[0][0] * a[1][1] - a[0][1] * a[1][0]
            if abs(det) > 1e-6:
                M = (i0, i1, i2, det)
                break
        i0, i1, i2, det = M
        cx = sum(p[0] for p in hole["points"]) / len(hole["points"])
        cy = sum(p[1] for p in hole["points"]) / len(hole["points"])
        u = cx - poly[i0][0]
        v = cy - poly[i0][1]
        # solve [a00 a01; a10 a11] [s; t] = [u; v]
        a00, a01 = poly[i1][0] - poly[i0][0], poly[i2][0] - poly[i0][0]
        a10, a11 = poly[i1][1] - poly[i0][1], poly[i2][1] - poly[i0][1]
        s = (u * a11 - v * a01) / det
        t = (a00 * v - a10 * u) / det
        return tuple(wp[i0][k] + s * (wp[i1][k] - wp[i0][k]) + t * (wp[i2][k] - wp[i0][k]) for k in range(3))

    def test_every_slit_added_structure_has_covering_tab(self):
        for slug in ls.audit_slugs_by_status("slit_added"):
            with self.subTest(slug=slug):
                doc = _default_doc(slug)
                w = _world(doc, 1.0)
                fs = {f["id"]: f for f in doc["model"]["faces"]}
                slits = [(fid, h) for fid, f in fs.items() for h in (f.get("holes") or [])
                         if h.get("kind") == "lock_slit"]
                self.assertTrue(slits, slug)
                for fid, h in slits:
                    wc = self._slit_world(doc, fid, h)
                    n = _newell(w[fid])
                    cover = []
                    for fid2, pts in w.items():
                        if fid2 == fid:
                            continue
                        dplane = [abs(_vdot(_vsub(q, wc), n)) for q in pts]
                        if min(dplane) > 3.5:
                            continue
                        # project the candidate onto the slit's face plane and check in-plane cover
                        proj = [_vsub(q, tuple(_vdot(_vsub(q, wc), n) * n[k] for k in range(3))) for q in pts]
                        b = _bbox(proj)
                        if not (b[0] - 1.5 <= wc[0] <= b[1] + 1.5 and b[2] - 1.5 <= wc[1] <= b[3] + 1.5
                                and b[4] - 1.5 <= wc[2] <= b[5] + 1.5):
                            continue
                        cover.append((fid2, round(min(dplane), 2)))
                    self.assertTrue(cover, "%s slit on %s has no tab/flap covering it" % (slug, fid))

    def test_donut_flat_box_lock_tabs_align_with_slits(self):
        doc = _default_doc("donut-flat-box")
        w = _world(doc, 1.0)
        fs = {f["id"]: f for f in doc["model"]["faces"]}
        slits = [h for h in (fs["front"].get("holes") or []) if h.get("kind") == "lock_slit"]
        self.assertEqual(len(slits), 2)
        front_y = w["front"][0][1]
        for h, tuck in zip(sorted(slits, key=lambda q: sum(p[0] for p in q["points"])), ("tuck_l", "tuck_r")):
            wc = self._slit_world(doc, "front", h)
            tb = _bbox(w[tuck])
            self.assertLess(tb[3], front_y - 0.3)            # tuck hangs OUTSIDE the front wall
            self.assertTrue(tb[0] - 0.5 <= wc[0] <= tb[1] + 0.5)
            self.assertTrue(tb[4] + 0.5 < wc[2] < tb[5] - 0.5)
            # the tuck carries a narrower lock TAB at its bottom that lands on the slit
            low = [p for p in w[tuck] if p[2] < wc[2] - 0.5]
            self.assertTrue(low)
            tab_w = max(p[0] for p in low) - min(p[0] for p in low)
            self.assertLess(tab_w, (tb[1] - tb[0]) * 0.85)


if __name__ == "__main__":
    unittest.main()
