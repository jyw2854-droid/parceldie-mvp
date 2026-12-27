"""Crisp mini SVG thumbnails for the catalog: the real flat 2D dieline (red cut + blue fold)
next to the folded 3D isometric box, both computed from dieline.geometry for every structure
and every catalog preset (proportions, windows, handles, hang tabs and cutouts included).
"""
from __future__ import annotations

import functools
import math
from xml.sax.saxutils import escape

from . import geometry as geo

CUT = "#E11D48"
FOLD = "#2563EB"
PERF = "#7C3AED"
INK = "#3b2f24"
PAPER = "#fbf7ef"

VB_W, VB_H = 264, 168


def _fmt(v, nd=1):
    s = ("%." + str(nd) + "f") % float(v)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _path(points, closed=True):
    d = "M" + " ".join("%s %s" % (_fmt(x), _fmt(y)) for x, y in points[:1])
    d += "".join(" L%s %s" % (_fmt(x), _fmt(y)) for x, y in points[1:])
    return d + (" Z" if closed else "")


def _fit(pts, box):
    """Map 2D points into box=(x, y, w, h) preserving aspect; returns (xfn, yfn)."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    w = max(1e-6, maxx - minx)
    h = max(1e-6, maxy - miny)
    bx, by, bw, bh = box
    s = min(bw / w, bh / h)
    ox = bx + (bw - w * s) / 2.0 - minx * s
    oy = by + (bh - h * s) / 2.0 - miny * s
    return (lambda x: ox + x * s), (lambda y: oy + y * s)


def _newell(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        a = pts[i]
        b = pts[(i + 1) % n]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return (nx / l, ny / l, nz / l)


def _fold_face_points(model, face, pts_yup, by_id=None, offs=None):
    by_id = by_id or {f["id"]: f for f in model["faces"]}
    offs = offs or {p["id"]: p["offset"] for p in model["parts"]}
    ox, oy, oz = offs.get(face["part"], (0.0, 0.0, 0.0))
    cur = face
    chain = []
    guard = 0
    while cur is not None and cur.get("hinge") and cur.get("parent") and by_id.get(cur["parent"]) and guard < 64:
        chain.append(cur["hinge"])
        cur = by_id.get(cur["parent"])
        guard += 1
    tube = model.get("upAxis") == "y"

    def fold(pts):
        out = []
        for (x, y) in pts:
            p = (x, y, 0.0)
            for h in chain:
                p = geo.rot_about_axis(p, (h["a"][0], h["a"][1], 0.0), (h["b"][0], h["b"][1], 0.0), math.radians(h["angle"]))
            out.append((p[0] + ox, p[1] + oy, p[2] + oz))
        return out

    base = fold([(pt[0], pt[1]) for pt in face["poly"]])
    lift = face.get("lift") or 0.0
    nd = face.get("nudge") or (0.0, 0.0, 0.0)
    shift = (0.0, 0.0, 0.0)
    if lift or any(abs(v) > 1e-9 for v in nd):
        n = _newell(base)
        shift = (n[0] * lift + nd[0], n[1] * lift + nd[1], n[2] * lift + nd[2])
    out = [(q[0] + shift[0], q[1] + shift[1], q[2] + shift[2]) for q in fold(pts_yup)]
    tilt = model.get("tiltX") or 0.0
    if tilt:
        th = math.radians(tilt)
        ct, st = math.cos(th), math.sin(th)
        out = [(q[0], q[1] * ct - q[2] * st, q[1] * st + q[2] * ct) for q in out]
    if tube:
        # same upright turn the 3D viewer applies: box height (flat y) up, front panel facing -y
        out = [(-q[0], q[2], q[1]) for q in out]
    return out


def _plane_order(faces, d, proj):
    """Painter order far -> near from pairwise plane tests (same idea as three-lite.js)."""
    n = len(faces)
    if n < 2:
        return list(faces)
    normals = [_newell(f["wp"]) for f in faces]
    boxes = []
    for f in faces:
        pts = [proj(p) for p in f["wp"]]
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        boxes.append((min(xs), max(xs), min(ys), max(ys)))
    cam = (d[0] * 1e7, d[1] * 1e7, d[2] * 1e7)

    def in_front(i, j):
        na = normals[i]
        if abs(na[0] * d[0] + na[1] * d[1] + na[2] * d[2]) < 0.03:
            return 0
        a0 = faces[i]["wp"][0]
        sc = sum((cam[k] - a0[k]) * na[k] for k in range(3))
        pos = neg = 0
        for p in faces[j]["wp"]:
            s = sum((p[k] - a0[k]) * na[k] for k in range(3))
            if s > 1e-4:
                pos += 1
            elif s < -1e-4:
                neg += 1
        if (pos and neg) or (not pos and not neg):
            return 0
        return 1 if ((pos > 0) == (sc > 0)) else -1

    adj = [[] for _ in range(n)]
    indeg = [0] * n
    for i in range(n):
        for j in range(i + 1, n):
            bi, bj = boxes[i], boxes[j]
            if bi[1] < bj[0] or bj[1] < bi[0] or bi[3] < bj[2] or bj[3] < bi[2]:
                continue
            r = in_front(i, j)
            if r == 0:
                r = -in_front(j, i)
            if r == 0:
                r = 1 if (faces[j]["depth"] - faces[i]["depth"]) > 0 else -1
            if r > 0:
                adj[i].append(j)
                indeg[j] += 1
            else:
                adj[j].append(i)
                indeg[i] += 1
    out = []
    done = [False] * n
    for _ in range(n):
        pick = -1
        for i in range(n):
            if done[i] or indeg[i] > 0:
                continue
            if pick < 0 or faces[i]["depth"] < faces[pick]["depth"]:
                pick = i
        if pick < 0:
            for i in range(n):
                if done[i]:
                    continue
                if pick < 0 or faces[i]["depth"] < faces[pick]["depth"]:
                    pick = i
        done[pick] = True
        out.append(faces[pick])
        for j in adj[pick]:
            indeg[j] -= 1
    return out


def _projector(all_xy, box, yaw=-0.72, pitch=0.52):
    cy, sy = math.cos(yaw), math.sin(yaw)
    cp, sp = math.cos(pitch), math.sin(pitch)
    d = (cp * cy, cp * sy, sp)
    r = (-sy, cy, 0.0)
    u = (-sp * cy, -sp * sy, cp)
    xs = [p[0] * r[0] + p[1] * r[1] + p[2] * r[2] for p in all_xy]
    ys = [p[0] * u[0] + p[1] * u[1] + p[2] * u[2] for p in all_xy]
    minx, maxx, miny, maxy = min(xs), max(xs), min(ys), max(ys)
    bx, by, bw, bh = box
    s = min(bw / max(1e-6, maxx - minx), bh / max(1e-6, maxy - miny))
    ox = bx + (bw - (maxx - minx) * s) / 2.0 - minx * s
    oy = by + (bh - (maxy - miny) * s) / 2.0 + maxy * s

    def proj(p):
        X = p[0] * r[0] + p[1] * r[1] + p[2] * r[2]
        Y = p[0] * u[0] + p[1] * u[1] + p[2] * u[2]
        return [ox + X * s, oy - Y * s]

    return d, proj


def _shade(n, d, light=( -0.38, -0.52, 0.76), base=(196, 152, 108)):
    ll = math.sqrt(sum(v * v for v in light)) or 1.0
    light = tuple(v / ll for v in light)
    facing = n[0] * d[0] + n[1] * d[1] + n[2] * d[2]
    sn = (-n[0], -n[1], -n[2]) if facing < 0 else n
    sh = 0.5 + 0.5 * max(0.0, sn[0] * light[0] + sn[1] * light[1] + sn[2] * light[2])
    sh = max(0.46, min(1.06, sh))
    return int(base[0] * sh), int(base[1] * sh), int(base[2] * sh)


def _pillow_svg(doc, box, seam=0.25, shadow=False):
    """Curved pillow box thumbnail (the folded 3D preview uses a separate smooth mesh)."""
    m = doc["model"]
    L, W, H = m["L"], m["W"], m["H"]
    halfW = W / 2.0
    nX, nU = 12, 8
    faces = []

    def vert(u, xi, sign):
        x = (xi / nX - 0.5) * L
        y = halfW * u
        prof = math.pow(max(0.0, 1.0 - u * u), 0.72)
        taper = math.sqrt(max(0.0, 1.0 - math.pow(abs(x) / (L / 2.0), 6)))
        z = (H / 2.0) * prof * taper * sign
        return (x, y, z)

    for side in range(2):
        sign = 1.0 if side == 0 else -1.0
        for i in range(nX):
            for j in range(nU):
                u0 = -1.0 + 2.0 * j / nU
                u1 = -1.0 + 2.0 * (j + 1) / nU
                quad = [vert(u0, i, sign), vert(u1, i, sign), vert(u1, i + 1, sign), vert(u0, i + 1, sign)]
                if sign < 0:
                    quad = quad[::-1]
                n = _newell(quad)
                depth = sum(p[0] * 0.5 + p[1] * 0.3 + p[2] * 0.8 for p in quad) / 4.0
                faces.append({"wp": quad, "n": n, "depth": depth})
    all_xy = [p for f in faces for p in f["wp"]]
    d, proj = _projector(all_xy, box)
    faces.sort(key=lambda f: sum(p[0] * d[0] + p[1] * d[1] + p[2] * d[2] for p in f["wp"]) / 4.0)
    out = []
    if shadow:
        out.append(_shadow_ellipse([proj(p) for p in all_xy]))
    for f in faces:
        if f["n"][0] * d[0] + f["n"][1] * d[1] + f["n"][2] * d[2] < -1e-6:
            continue  # back-facing
        pp = [proj(p) for p in f["wp"]]
        col = _shade(f["n"], d)
        out.append('<path d="%s" fill="rgb(%d,%d,%d)" stroke="rgb(%d,%d,%d)" stroke-width="%s" stroke-linejoin="round"/>'
                   % (_path(pp, True), col[0], col[1], col[2], col[0], col[1], col[2], _fmt(seam, 2)))
    return "\n".join(out)


WINDOW_FILL = "#9fc9d8"
WINDOW_EDGE = "#3b6f86"

# Line weights / glazing for the small 2D+3D catalog thumbnail and the hero 3D-only card.
STYLE_THUMB = {"outline": 0.45, "hole": 0.6, "perf": 0.6, "dash": "2.2 1.4",
               "window_op": "0.62", "cutout_op": "0.38", "seam": 0.25}
STYLE_3D = {"outline": 1.05, "hole": 1.25, "perf": 1.15, "dash": "4.4 2.8",
            "window_op": "0.72", "cutout_op": "0.46", "seam": 0.5}


def _shadow_ellipse(pts2d):
    """Soft studio floor shadow that sits under the projected box."""
    if not pts2d:
        return ""
    xs = [p[0] for p in pts2d]
    ys = [p[1] for p in pts2d]
    x0, x1 = min(xs), max(xs)
    y1 = max(ys)
    cx = (x0 + x1) / 2.0
    rx = max(8.0, (x1 - x0) * 0.46)
    ry = max(3.0, rx * 0.13)
    return '<ellipse cx="%s" cy="%s" rx="%s" ry="%s" fill="url(#pd-shadow)"/>' % (
        _fmt(cx), _fmt(y1 - ry * 0.25), _fmt(rx), _fmt(ry))


def _folded_svg(doc, box, style=None, shadow=False):
    """Painter-sorted isometric box silhouette (shaded kraft faces, punched holes, dashed perf)."""
    st = dict(STYLE_THUMB)
    if style:
        st.update(style)
    model = doc["model"]
    if model.get("type") == "pillow":
        return _pillow_svg(doc, box, st["seam"], shadow)
    if model.get("type") != "rig":
        return ""
    base = (196, 152, 108)
    by_id = {f["id"]: f for f in model["faces"]}
    offs = {p["id"]: p["offset"] for p in model["parts"]}

    faces = []
    all_xy = []
    for f in model["faces"]:
        wp = _fold_face_points(model, f, [(pt[0], pt[1]) for pt in f["poly"]], by_id, offs)
        n = _newell(wp)
        holes = []
        for h in f.get("holes") or []:
            holes.append((_fold_face_points(model, f, [(pt[0], pt[1]) for pt in h["points"]], by_id, offs),
                          h.get("kind", "")))
        perf = []
        for ln in f.get("perf") or []:
            perf.append(_fold_face_points(model, f, [(pt[0], pt[1]) for pt in ln], by_id, offs))
        faces.append({"wp": wp, "n": n, "holes": holes, "perf": perf, "face": f})
        all_xy.extend(wp)
    if not faces:
        return ""

    # opening side (same rule as fold-pbr.js _computeOpenYaw): a TUCK flap lying against a wall
    # marks the side the box opens from; else the printed wall; else the front panel (-90°).
    _cx = (min(p[0] for p in all_xy) + max(p[0] for p in all_xy)) / 2.0
    _cyy = (min(p[1] for p in all_xy) + max(p[1] for p in all_xy)) / 2.0
    _cz = (min(p[2] for p in all_xy) + max(p[2] for p in all_xy)) / 2.0
    # interior reference (area-weighted centroid): the bbox centre lies ON the sloped panel of a
    # wedge box (sandwich-wedge), so the printed face's outward sign is taken from here instead
    # (same fix as fold-pbr.js _computeOpenYaw / three-lite.js, 2026-12-27 batch-2 audit)
    _iw, _ix, _iy, _iz = 0.0, 0.0, 0.0, 0.0
    for f in faces:
        wp = f["wp"]
        if len(wp) < 3:
            continue
        nx = ny = nz = 0.0
        for _q in range(len(wp)):
            _a = wp[_q]
            _b = wp[(_q + 1) % len(wp)]
            nx += (_a[1] - _b[1]) * (_a[2] + _b[2])
            ny += (_a[2] - _b[2]) * (_a[0] + _b[0])
            nz += (_a[0] - _b[0]) * (_a[1] + _b[1])
        _ar = 0.5 * math.sqrt(nx * nx + ny * ny + nz * nz)
        if _ar <= 0:
            continue
        _c = [sum(p[k] for p in wp) / len(wp) for k in range(3)]
        _iw += _ar
        _ix += _ar * _c[0]
        _iy += _ar * _c[1]
        _iz += _ar * _c[2]
    _iref = (_ix / _iw, _iy / _iw, _iz / _iw) if _iw > 0 else (_cx, _cyy, _cz)
    _tucks, _printed = [], []
    for f in faces:
        fc = f["face"]
        n = f["n"]
        c = [sum(p[k] for p in f["wp"]) / max(1, len(f["wp"])) for k in range(3)]
        dot = n[0] * (c[0] - _cx) + n[1] * (c[1] - _cyy) + n[2] * (c[2] - _cz)
        sgn = 1.0 if dot >= 0 else -1.0
        on = (n[0] * sgn, n[1] * sgn, n[2] * sgn)
        if math.hypot(on[0], on[1]) <= 0.5:
            continue
        fid = str(fc.get("id") or "").lower()
        lab = str(fc.get("label") or "").lower()
        if "tuck" in fid or "tuck" in lab:
            _tucks.append((c[2], on))
        if fc.get("print"):
            _away = n[0] * (c[0] - _iref[0]) + n[1] * (c[1] - _iref[1]) + n[2] * (c[2] - _iref[2])
            _printed.append((-on[0], -on[1], -on[2]) if _away < 0 else on)
    open_yaw = -math.pi / 2.0
    if _tucks:
        _tucks.sort(key=lambda t: -t[0])
        open_yaw = math.atan2(_tucks[0][1][1], _tucks[0][1][0])
    elif _printed:
        open_yaw = math.atan2(_printed[0][1], _printed[0][0])
    d, proj = _projector(all_xy, box, yaw=open_yaw + 0.62)
    for f in faces:
        f["depth"] = sum(p[0] * d[0] + p[1] * d[1] + p[2] * d[2] for p in f["wp"]) / max(1, len(f["wp"]))
    order = _plane_order(faces, d, proj)
    out = []
    if shadow:
        out.append(_shadow_ellipse([proj(p) for p in all_xy]))
    for f in order:
        pp = [proj(p) for p in f["wp"]]
        dpath = _path(pp, True)
        for h, _kind in f["holes"]:
            dpath += " " + _path([proj(p) for p in h], True)
        col = _shade(f["n"], d, base=base)
        out.append('<path d="%s" fill="rgb(%d,%d,%d)" fill-rule="evenodd" stroke="%s" stroke-width="%s" stroke-linejoin="round"/>'
                   % (dpath, col[0], col[1], col[2], INK, _fmt(st["outline"], 2)))
        facing = f["n"][0] * d[0] + f["n"][1] * d[1] + f["n"][2] * d[2]
        if True:
            for h, kind in f["holes"]:
                hp = [proj(p) for p in h]
                if kind in ("window", "handle", "hang"):
                    # translucent glazing so windows and cut-outs read clearly at thumbnail size
                    out.append('<path d="%s" fill="%s" fill-opacity="%s" stroke="%s" stroke-width="%s"/>'
                               % (_path(hp, True), WINDOW_FILL, st["window_op"] if kind == "window" else st["cutout_op"],
                                  WINDOW_EDGE, _fmt(st["hole"], 2)))
        for ln in f["perf"]:
            lp = [proj(p) for p in ln]
            out.append('<path d="%s" fill="none" stroke="%s" stroke-width="%s" stroke-dasharray="%s"/>'
                       % (_path(lp, False), PERF, _fmt(st["perf"], 2), st["dash"]))
    return "\n".join(out)


def _svg_shell(doc, label):
    parts = []
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" role="img" aria-label="%s dieline thumbnail">'
                 % (VB_W, VB_H, escape(label, {'"': '&quot;'})))
    parts.append('<rect x="0.5" y="0.5" width="%d" height="%d" rx="10" fill="%s" stroke="#e6dcc9"/>' % (VB_W - 1, VB_H - 1, PAPER))

    # ---- left: flat 2D dieline silhouette
    flat_box = (10, 26, 140, 130)
    all_pts = []
    for layer in ("cut", "holes", "fold", "perf"):
        for lp in doc["layers"].get(layer, []):
            for p in lp["points"]:
                all_pts.append(tuple(p))
    fx, fy = _fit(all_pts, flat_box)
    parts.append('<g fill="none" stroke-linejoin="round" stroke-linecap="round">')
    for lp in doc["layers"].get("fold", []):
        pts = [(fx(p[0]), fy(p[1])) for p in lp["points"]]
        parts.append('<path d="%s" stroke="%s" stroke-width="0.6" stroke-dasharray="2.2 1.5"/>' % (_path(pts, False), FOLD))
    for lp in doc["layers"].get("perf", []):
        pts = [(fx(p[0]), fy(p[1])) for p in lp["points"]]
        parts.append('<path d="%s" stroke="%s" stroke-width="0.75" stroke-dasharray="2.4 1.3"/>' % (_path(pts, False), PERF))
    for lp in doc["layers"].get("cut", []) + doc["layers"].get("holes", []):
        pts = [(fx(p[0]), fy(p[1])) for p in lp["points"]]
        sw = 0.75 if lp.get("kind") in ("handle", "window", "hang") else 1.0
        parts.append('<path d="%s" stroke="%s" stroke-width="%s"/>' % (_path(pts, lp.get("closed", True)), CUT, _fmt(sw, 2)))
    parts.append("</g>")

    # ---- right: folded 3D box silhouette
    parts.append(_folded_svg(doc, (158, 26, 96, 130)))

    # ---- captions
    parts.append('<g font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Arial, sans-serif" font-size="7.4" '
                 'font-weight="700" letter-spacing="0.9" fill="#8a7a63">')
    parts.append('<text x="12" y="18">2D DIELINE</text>')
    parts.append('<text x="158" y="18">3D FOLDED</text>')
    parts.append("</g>")
    parts.append("</svg>")
    return "\n".join(parts)


@functools.lru_cache(maxsize=256)
def thumb_svg(slug: str) -> str:
    """Standalone mini SVG (flat dieline + folded 3D box) for one base structure (its default size)."""
    meta = geo.STRUCTURES[slug]
    d0 = meta["default"]
    doc = geo.build_dieline(slug, d0["L"], d0["W"], d0["H"], units="mm", mode="inner",
                            board=meta["board"], bleed=0.0)
    return _svg_shell(doc, meta["name"])


@functools.lru_cache(maxsize=256)
def thumb_preset_svg(preset_slug: str) -> str:
    """Standalone mini SVG for one catalog preset (its exact size, board and active options)."""
    from . import catalog_presets as cp
    p = cp.get_preset(preset_slug)
    if p is None:
        raise KeyError(preset_slug)
    doc = cp.build_preset_doc(p, bleed=0.0)
    return _svg_shell(doc, p["title"])


# --------------------------------------------------------------------------- 3D-only hero card

VB3_W, VB3_H = 360, 270


def _svg_3d_shell(doc, label):
    """Large, clean 3D-only card: warm studio backdrop + centred folded box, no toolbar chrome."""
    parts = []
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d" role="img" aria-label="%s folded 3D box preview">'
                 % (VB3_W, VB3_H, VB3_W, VB3_H, escape(label, {'"': '&quot;'})))
    parts.append('<defs>'
                 '<radialGradient id="pd-studio" cx="50%" cy="40%" r="80%">'
                 '<stop offset="0" stop-color="#fdfaf3"/><stop offset="0.58" stop-color="#f7f0e3"/>'
                 '<stop offset="1" stop-color="#ece0cc"/></radialGradient>'
                 '<radialGradient id="pd-shadow" cx="50%" cy="50%" r="50%">'
                 '<stop offset="0" stop-color="#5a3d20" stop-opacity="0.30"/>'
                 '<stop offset="0.55" stop-color="#5a3d20" stop-opacity="0.13"/>'
                 '<stop offset="1" stop-color="#5a3d20" stop-opacity="0"/></radialGradient>'
                 '</defs>')
    parts.append('<rect x="0" y="0" width="%d" height="%d" fill="url(#pd-studio)"/>'
                 % (VB3_W, VB3_H))
    parts.append(_folded_svg(doc, (26, 18, 308, 228), style=STYLE_3D, shadow=True))
    parts.append("</svg>")
    return "\n".join(parts)


@functools.lru_cache(maxsize=256)
def thumb3d_svg(slug: str) -> str:
    """Crisp 3D-only folded preview for one base structure (its default size)."""
    meta = geo.STRUCTURES[slug]
    d0 = meta["default"]
    doc = geo.build_dieline(slug, d0["L"], d0["W"], d0["H"], units="mm", mode="inner",
                            board=meta["board"], bleed=0.0)
    return _svg_3d_shell(doc, meta["name"])


# --------------------------------------------------------------------------- 2D-only dieline card

def _svg_2d_shell(doc, label):
    """Clean 2D-only dieline card (red cut / blue fold on paper) for the 2D + 3D split catalog card."""
    parts = []
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 %d %d" role="img" aria-label="%s 2D dieline preview">'
                 % (VB_W, VB_H, escape(label, {'"': '&quot;'})))
    parts.append('<rect x="0.5" y="0.5" width="%d" height="%d" rx="10" fill="%s" stroke="#e6dcc9"/>' % (VB_W - 1, VB_H - 1, PAPER))
    flat_box = (12, 24, VB_W - 24, VB_H - 36)
    all_pts = []
    for layer in ("cut", "holes", "fold", "perf"):
        for lp in doc["layers"].get(layer, []):
            for p in lp["points"]:
                all_pts.append(tuple(p))
    fx, fy = _fit(all_pts, flat_box)
    parts.append('<g fill="none" stroke-linejoin="round" stroke-linecap="round">')
    for lp in doc["layers"].get("fold", []):
        pts = [(fx(p[0]), fy(p[1])) for p in lp["points"]]
        parts.append('<path d="%s" stroke="%s" stroke-width="0.9" stroke-dasharray="2.6 1.7"/>' % (_path(pts, False), FOLD))
    for lp in doc["layers"].get("perf", []):
        pts = [(fx(p[0]), fy(p[1])) for p in lp["points"]]
        parts.append('<path d="%s" stroke="%s" stroke-width="1.0" stroke-dasharray="2.8 1.5"/>' % (_path(pts, False), PERF))
    for lp in doc["layers"].get("cut", []) + doc["layers"].get("holes", []):
        pts = [(fx(p[0]), fy(p[1])) for p in lp["points"]]
        sw = 1.1 if lp.get("kind") in ("handle", "window", "hang") else 1.4
        parts.append('<path d="%s" stroke="%s" stroke-width="%s"/>' % (_path(pts, lp.get("closed", True)), CUT, _fmt(sw, 2)))
    parts.append("</g>")
    parts.append('<g font-family="-apple-system, BlinkMacSystemFont, Segoe UI, Arial, sans-serif" font-size="8" '
                 'font-weight="700" letter-spacing="0.9" fill="#8a7a63"><text x="12" y="17">2D DIELINE</text></g>')
    parts.append("</svg>")
    return "\n".join(parts)


@functools.lru_cache(maxsize=256)
def thumb2d_svg(slug: str) -> str:
    """2D-only dieline thumbnail for one base structure (its default size)."""
    meta = geo.STRUCTURES[slug]
    d0 = meta["default"]
    doc = geo.build_dieline(slug, d0["L"], d0["W"], d0["H"], units="mm", mode="inner",
                            board=meta["board"], bleed=0.0)
    return _svg_2d_shell(doc, meta["name"])


@functools.lru_cache(maxsize=256)
def thumb2d_preset_svg(preset_slug: str) -> str:
    """2D-only dieline thumbnail for one catalog preset (its exact size and options)."""
    from . import catalog_presets as cp
    p = cp.get_preset(preset_slug)
    if p is None:
        raise KeyError(preset_slug)
    doc = cp.build_preset_doc(p, bleed=0.0)
    return _svg_2d_shell(doc, p["title"])


@functools.lru_cache(maxsize=256)
def thumb3d_preset_svg(preset_slug: str) -> str:
    """Crisp 3D-only folded preview for one catalog preset (its exact size and options)."""
    from . import catalog_presets as cp
    p = cp.get_preset(preset_slug)
    if p is None:
        raise KeyError(preset_slug)
    doc = cp.build_preset_doc(p, bleed=0.0)
    return _svg_3d_shell(doc, p["title"])
