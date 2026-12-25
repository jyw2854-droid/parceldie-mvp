"""ParcelDie inserts & dividers generator.

Pure geometry helpers for two insert families that live *inside* the box and are cut from
their own board:

  * ``cross`` — an interlocking half-lap cross-grid divider.  A grid of ``rows × cols`` cells
    is made from ``rows - 1`` long strips (spanning the inside length) and ``cols - 1`` short
    strips (spanning the inside width).  Each long strip gets slots cut from its TOP edge down
    to half height and each short strip gets slots cut from its BOTTOM edge up to half height,
    so the two families interlock egg-crate style.
  * ``tray``  — a die-cut tray insert: a base panel (inside L × W minus clearance) carrying
    1–12 circular or rectangular product cavities, with a folded flange skirt on all four
    sides that stands up inside the box.

Every coordinate is millimetres in the same y-down sheet space as ``geometry.build_dieline``.
The main box blank stays untouched in ``doc["sheet"]`` / ``doc["layers"]``; the insert lives in
``doc["insert"]`` and is placed in its own labelled section below the main blank.  Paid exports
read that section, the free watermarked PNG ignores it (so internal slot / cavity dimensions
never leak into the free preview).
"""
from __future__ import annotations

import math

SLOT_CLEAR = 0.15          # slot is this much wider than the insert board thickness
MIN_CELL_WARN = 12.0       # warn when a grid cell gets narrower than this
TRAY_EDGE = 3.0            # tray base margin around the cavity grid
CAVITY_WEB = 3.0           # total web between cavity and cell edge (1.5 mm per side)
SECTION_GAP = 20.0         # gap below the main blank (room for the FLAT dimension arrow)


class InsertError(ValueError):
    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code
        self.message = message


def _num(raw, key, default, lo, hi):
    try:
        v = float(raw.get(key, default))
    except (TypeError, ValueError):
        v = default
    if not math.isfinite(v):
        v = default
    return max(lo, min(hi, v))


def _int(raw, key, default, lo, hi):
    try:
        v = int(round(float(raw.get(key, default))))
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def _bool(raw, key, default=False):
    v = raw.get(key, default)
    if isinstance(v, str):
        return v.strip().lower() in ("1", "true", "on", "yes")
    return bool(v)


def normalize(raw, box_t=0.5):
    """Normalise raw insert parameters (query string / JSON) into a clean dict.

    Returns ``{"mode": "none"}`` when inserts are disabled.  Never raises: bad numbers fall
    back to sensible defaults and are clamped to safe ranges.
    """
    raw = raw or {}
    if not isinstance(raw, dict):
        raw = {}
    mode = str(raw.get("mode") or raw.get("insert") or "none").strip().lower()
    if mode in ("divider", "cross-grid", "crossgrid", "grid", "cross_grid"):
        mode = "cross"
    if mode in ("tray", "diecut", "die-cut", "die_cut", "cavity", "insert"):
        mode = "tray"
    if mode not in ("cross", "tray"):
        return {"mode": "none"}
    default_h = 80.0 if mode == "cross" else 50.0
    p = {
        "mode": mode,
        "rows": _int(raw, "rows", 2, 1, 6),
        "cols": _int(raw, "cols", 2, 1, 6),
        "height_pct": _num(raw, "height", raw.get("height_pct", default_h), 20.0, 100.0),
        "t": _num(raw, "t", 0.5, 0.2, 6.0),
        "clearance": _num(raw, "clearance", 1.0, 0.0, 10.0),
        "shape": "rect" if str(raw.get("shape") or "circle").strip().lower() in ("rect", "rectangle", "square", "box") else "circle",
        "diameter": _num(raw, "diameter", 40.0, 3.0, 1000.0),
        "cw": _num(raw, "cw", 50.0, 3.0, 1000.0),
        "ch": _num(raw, "ch", 40.0, 3.0, 1000.0),
        "count": _int(raw, "count", 4, 1, 12),
    }
    if box_t and box_t > 0.2:
        p["box_t"] = round(float(box_t), 3)
    return p


def insert_from_query(args, box_t=0.5):
    """Read insert parameters from a Flask ``request.args`` mapping (short query keys)."""
    if args is None:
        return {"mode": "none"}
    raw = {
        "mode": args.get("insert") or args.get("ins_mode") or "none",
        "rows": args.get("ins_rows", 2), "cols": args.get("ins_cols", 2),
        "height": args.get("ins_h", 80 if (args.get("insert") or "") != "tray" else 50),
        "t": args.get("ins_t", 0.5), "clearance": args.get("ins_clear", 1.0),
        "shape": args.get("ins_shape", "circle"),
        "diameter": args.get("ins_diam", 40), "cw": args.get("ins_cw", 50), "ch": args.get("ins_ch", 40),
        "count": args.get("ins_count", 4),
    }
    return normalize(raw, box_t)


def query_string(params):
    """Serialise normalised insert params back to the generator's short query keys."""
    if not params or params.get("mode") in (None, "none"):
        return ""
    p = params
    parts = ["insert=%s" % p["mode"], "ins_t=%g" % p["t"], "ins_clear=%g" % p["clearance"],
             "ins_h=%g" % p["height_pct"]]
    if p["mode"] == "cross":
        parts += ["ins_rows=%d" % p["rows"], "ins_cols=%d" % p["cols"]]
    else:
        parts += ["ins_shape=%s" % p["shape"], "ins_count=%d" % p["count"],
                  "ins_diam=%g" % p["diameter"], "ins_cw=%g" % p["cw"], "ins_ch=%g" % p["ch"]]
    return "&".join(parts)


# --------------------------------------------------------------------------- small geometry helpers


def _poly_area(pts):
    a = 0.0
    n = len(pts)
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        a += x1 * y2 - x2 * y1
    return abs(a) * 0.5


def _poly_len(pts, closed=True):
    tot = 0.0
    n = len(pts)
    rng = range(n) if closed else range(n - 1)
    for i in rng:
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        tot += math.hypot(x2 - x1, y2 - y1)
    return tot


def _circle_loop(cx, cy, r, n=36):
    return [[round(cx + r * math.cos(2 * math.pi * i / n), 3), round(cy + r * math.sin(2 * math.pi * i / n), 3)]
            for i in range(n)]


def _rounded_rect(x0, y0, x1, y1, r, seg=4):
    r = max(0.01, min(r, (x1 - x0) / 2.0 - 0.01, (y1 - y0) / 2.0 - 0.01))
    corners = [((x1 - r, y0 + r), -math.pi / 2), ((x1 - r, y1 - r), 0.0),
               ((x0 + r, y1 - r), math.pi / 2), ((x0 + r, y0 + r), math.pi)]
    out = []
    for (cx, cy), a0 in corners:
        for i in range(seg + 1):
            a = a0 + (math.pi / 2.0) * i / seg
            out.append([round(cx + r * math.cos(a), 3), round(cy + r * math.sin(a), 3)])
    return out


def strip_polygon(length, height, slot_centers, slot_w, edge):
    """Closed outline of a divider strip in local coords (0..length × 0..height).

    ``edge`` = 'top' (slot notch opens at y = 0 down to height/2) or 'bottom'
    (notch opens at y = height up to height/2).  Returns ``(outline, slot_paths)``.
    """
    depth = height / 2.0
    sw = slot_w
    centers = []
    for c in sorted(slot_centers):
        c = max(sw / 2.0 + 0.4, min(length - sw / 2.0 - 0.4, c))
        centers.append(c)
    pts = [(0.0, 0.0)]
    paths = []
    if edge == "top":
        for c in centers:
            pts += [(c - sw / 2.0, 0.0), (c - sw / 2.0, depth), (c + sw / 2.0, depth), (c + sw / 2.0, 0.0)]
            paths.append([[c - sw / 2.0, 0.0], [c - sw / 2.0, depth], [c + sw / 2.0, depth], [c + sw / 2.0, 0.0]])
        pts += [(length, 0.0), (length, height), (0.0, height)]
    else:
        pts += [(length, 0.0), (length, height)]
        for c in reversed(centers):
            pts += [(c + sw / 2.0, height), (c + sw / 2.0, height - depth),
                    (c - sw / 2.0, height - depth), (c - sw / 2.0, height)]
            paths.append([[c + sw / 2.0, height], [c + sw / 2.0, height - depth],
                          [c - sw / 2.0, height - depth], [c - sw / 2.0, height]])
        pts += [(0.0, 0.0)]
    return pts, paths


# --------------------------------------------------------------------------- builders


def _best_tray_grid(usable_l, usable_w, count):
    """Pick rows × cols (rows*cols >= count) that gives the largest minimum cell side."""
    best = None
    for rows in range(1, count + 1):
        cols = int(math.ceil(count / float(rows)))
        if cols > 12 or rows > 12:
            continue
        cw = usable_l / cols
        ch = usable_w / rows
        score = min(cw, ch) * 1000.0 + cw * ch / 1000.0
        if best is None or score > best[0]:
            best = (score, rows, cols)
    if best is None:
        return 1, count
    return best[1], best[2]


def _build_cross(Lin, Win, Hin, p):
    t_ins = p["t"]
    cl = p["clearance"]
    rows, cols = p["rows"], p["cols"]
    warnings = []
    # divider height: % of inside height, minus a small top clearance so the lid can close
    hd = (p["height_pct"] / 100.0) * Hin
    if hd > Hin - cl:
        hd = max(4.0, Hin - cl)
    hd = max(4.0, hd)
    long_len = max(5.0, Lin - 2.0 * cl)
    short_len = max(5.0, Win - 2.0 * cl)
    n_long = max(0, rows - 1)
    n_short = max(0, cols - 1)
    slot_w = t_ins + SLOT_CLEAR
    # cell size after accounting for the board thickness of the dividers between cells
    cell_l = (Lin - n_short * t_ins) / cols if cols else Lin
    cell_w = (Win - n_long * t_ins) / rows if rows else Win
    x_positions = [i * Lin / cols for i in range(1, cols)]
    y_positions = [j * Win / rows for j in range(1, rows)]

    parts = []
    cut = []
    slots = []
    ann = []
    # local strips list: (id, kind, index, length, height, slot_centers, edge, label)
    strips = []
    for j, yj in enumerate(y_positions):
        centers = [x - cl for x in x_positions]
        strips.append(("long_%d" % (j + 1), "long", j + 1, long_len, hd, centers, "top"))
    for i, xi in enumerate(x_positions):
        centers = [y - cl for y in y_positions]
        strips.append(("short_%d" % (i + 1), "short", i + 1, short_len, hd, centers, "bottom"))

    row_x = 0.0
    row_y = 0.0
    gap_x = 8.0
    gap_y = 12.0
    max_row_w = max(long_len, short_len, 180.0)
    for sid, kind, idx, length, height, centers, edge in strips:
        if row_x > 0 and row_x + length > max_row_w + 1e-6:
            row_x = 0.0
            row_y += hd + gap_y
        outline, paths = strip_polygon(length, height, centers, slot_w, edge)
        placed = [[x + row_x, y + row_y] for x, y in outline]
        part_id = "insert_%s" % sid
        cut.append({"points": [[round(x, 3), round(y, 3)] for x, y in placed], "closed": True, "part": part_id})
        for sp in paths:
            slots.append({"points": [[round(x + row_x, 3), round(y + row_y, 3)] for x, y in sp],
                          "closed": False, "part": part_id, "kind": "slot"})
        label = "%s strip %d" % ("Long" if kind == "long" else "Short", idx)
        parts.append({"id": part_id, "kind": kind, "label": label, "w": round(length, 2), "h": round(height, 2),
                      "slots": len(centers),
                      "area_mm2": round(length * height - len(centers) * slot_w * (height / 2.0), 1)})
        ann.append({"kind": "part", "x": round(row_x + length / 2.0, 2), "y": round(row_y - 2.0, 2),
                    "text": label, "sub": "%.1f × %.1f mm" % (length, height), "size": 2.6})
        row_x += length + gap_x

    if n_long == 0 and n_short == 0:
        warnings.append("A 1 × 1 grid has no divider strips — use at least 2 rows or 2 columns.")
    if min(cell_l, cell_w) < MIN_CELL_WARN:
        warnings.append("Cells are only %.1f × %.1f mm — check the product still fits." % (cell_l, cell_w))
    if Hin - hd < 0.5:
        warnings.append("Divider height %.1f mm is nearly the full inside height %.1f mm." % (hd, Hin))

    geoms = {"cut": cut, "slots": slots, "holes": [], "fold": []}
    local_bbox = (0.0, 0.0, max(row_x, max_row_w) if strips else 180.0, row_y + hd + 1.0 if strips else 36.0)
    summary = {
        "label": "Cross-grid divider · %d row%s × %d col%s" % (rows, "" if rows == 1 else "s", cols, "" if cols == 1 else "s"),
        "strips_long": n_long, "strips_short": n_short, "strips_total": n_long + n_short,
        "height": round(hd, 2),
        "cells": {"rows": rows, "cols": cols, "L": round(cell_l, 2), "W": round(cell_w, 2),
                  "count": rows * cols},
    }
    return geoms, parts, ann, warnings, local_bbox, summary


def _build_tray(Lin, Win, Hin, p):
    t_ins = p["t"]
    cl = p["clearance"]
    warnings = []
    base_l = max(8.0, Lin - 2.0 * cl)
    base_w = max(8.0, Win - 2.0 * cl)
    skirt = (p["height_pct"] / 100.0) * Hin
    if skirt > Hin - cl:
        skirt = max(3.0, Hin - cl)
    skirt = max(3.0, skirt)

    count = p["count"]
    usable_l = max(4.0, base_l - 2.0 * TRAY_EDGE)
    usable_w = max(4.0, base_w - 2.0 * TRAY_EDGE)
    rows, cols = _best_tray_grid(usable_l, usable_w, count)
    cell_l = usable_l / cols
    cell_w = usable_w / rows
    cavities = []
    holes = []
    warnings_out = []

    shape = p["shape"]
    if shape == "circle":
        req_d = p["diameter"]
        max_d = max(2.0, min(cell_l, cell_w) - CAVITY_WEB)
        d = min(req_d, max_d)
        if d < req_d - 0.05:
            warnings.append("Circle Ø%.1f mm reduced to Ø%.1f mm to fit a %d × %d grid inside the %.1f × %.1f mm base."
                            % (req_d, d, rows, cols, base_l, base_w))
        cav_l, cav_w = d, d
    else:
        req_w, req_h = p["cw"], p["ch"]
        max_w = max(2.0, cell_l - CAVITY_WEB)
        max_h = max(2.0, cell_w - CAVITY_WEB)
        cav_w, cav_h = min(req_w, max_w), min(req_h, max_h)
        if cav_w < req_w - 0.05 or cav_h < req_h - 0.05:
            warnings.append("Cavity %.1f × %.1f mm reduced to %.1f × %.1f mm to fit a %d × %d grid inside the %.1f × %.1f mm base."
                            % (req_w, req_h, cav_w, cav_h, rows, cols, base_l, base_w))
        cav_l, cav_w = cav_w, cav_h

    for idx in range(count):
        r = idx // cols
        c = idx % cols
        cx = TRAY_EDGE + (c + 0.5) * cell_l
        cy = TRAY_EDGE + (r + 0.5) * cell_w
        if shape == "circle":
            loop = _circle_loop(cx, cy, cav_l / 2.0)
            cw_, ch_ = cav_l, cav_l
        else:
            rad = min(4.0, 0.18 * min(cav_l, cav_w))
            loop = _rounded_rect(cx - cav_l / 2.0, cy - cav_w / 2.0, cx + cav_l / 2.0, cy + cav_w / 2.0, rad)
            cw_, ch_ = cav_l, cav_w
        # hard guarantee: every cavity vertex is inside the tray base
        eps = 0.05
        loop = [[round(max(eps, min(base_l - eps, x)), 3), round(max(eps, min(base_w - eps, y)), 3)] for x, y in loop]
        holes.append({"points": loop, "closed": True, "part": "insert_tray", "kind": "cavity"})
        cavities.append({"index": idx + 1, "shape": shape, "cx": round(cx, 2), "cy": round(cy, 2),
                         "w": round(cw_, 2), "h": round(ch_, 2),
                         "diameter": round(cav_l, 2) if shape == "circle" else None,
                         "area_mm2": round(_poly_area(loop), 1)})

    # outer blank outline: base + four flange skirts (cross shape), local origin at base top-left
    sk = skirt
    Lb, Wb = base_l, base_w
    outer = [(-sk, 0.0), (0.0, 0.0), (0.0, -sk), (Lb, -sk), (Lb, 0.0), (Lb + sk, 0.0),
             (Lb + sk, Wb), (Lb, Wb), (Lb, Wb + sk), (0.0, Wb + sk), (0.0, Wb), (-sk, Wb)]
    outer = [[round(x, 3), round(y, 3)] for x, y in outer]
    folds = [
        [[0.0, 0.0], [Lb, 0.0]], [[Lb, 0.0], [Lb, Wb]],
        [[Lb, Wb], [0.0, Wb]], [[0.0, Wb], [0.0, 0.0]],
    ]
    folds = [[[round(x, 3), round(y, 3)] for x, y in f] for f in folds]
    net_area = _poly_area(outer) - sum(_poly_area(h["points"]) for h in holes)
    part = {"id": "insert_tray", "kind": "tray", "label": "Tray insert",
            "w": round(Lb + 2 * sk, 2), "h": round(Wb + 2 * sk, 2), "skirt": round(sk, 2),
            "cavities": count, "area_mm2": round(net_area, 1)}
    ann = [{"kind": "part", "x": round(Lb / 2.0, 2), "y": round(-sk - 2.2, 2),
            "text": "Tray insert · %d cavit%s" % (count, "y" if count == 1 else "ies"),
            "sub": "base %.1f × %.1f mm · skirt %.1f mm" % (Lb, Wb, sk), "size": 2.6}]
    for cav in cavities:
        if cav["shape"] == "circle":
            txt = "Ø%.1f" % cav["diameter"]
        else:
            txt = "%.1f×%.1f" % (cav["w"], cav["h"])
        if cav["w"] >= 14:
            ann.append({"kind": "cavity", "x": cav["cx"], "y": cav["cy"], "text": txt, "size": 2.3})

    if min(cell_l, cell_w) < MIN_CELL_WARN:
        warnings.append("Cavity cells are only %.1f × %.1f mm — check the product still fits." % (cell_l, cell_w))

    geoms = {"cut": [{"points": outer, "closed": True, "part": "insert_tray"}],
             "slots": [], "holes": holes,
             "fold": [{"points": f, "closed": False, "part": "insert_tray"} for f in folds]}
    local_bbox = (-sk, -sk, Lb + sk, Wb + sk)
    cav_desc = ("Ø%.1f mm" % cav_l) if shape == "circle" else ("%.1f × %.1f mm" % (cav_l, cav_w))
    summary = {
        "label": "Die-cut tray insert · %d × %s cavit%s" % (count, cav_desc, "y" if count == 1 else "ies"),
        "cavities": count, "shape": shape, "grid": {"rows": rows, "cols": cols},
        "cells": {"rows": rows, "cols": cols, "L": round(cell_l, 2), "W": round(cell_w, 2), "count": count},
        "cavity": {"w": round(cav_l, 2), "h": round(cav_w, 2), "diameter": round(cav_l, 2) if shape == "circle" else None},
        "skirt": round(skirt, 2), "base": {"L": round(base_l, 2), "W": round(base_w, 2)},
    }
    return geoms, [part], ann, warnings, local_bbox, summary


def build_insert(Lin, Win, Hin, box_t, raw, main):
    """Build the insert section for a box that already has its main blank extents.

    ``main`` = {"minx", "miny", "maxx", "maxy", "flat_w", "flat_h", "margin"}.
    Returns the ``doc["insert"]`` dict (``{"active": False, "mode": "none", ...}`` when off).
    """
    p = normalize(raw, box_t)
    if p["mode"] == "none":
        return {"active": False, "mode": "none", "params": p, "warnings": [], "summary": None}

    if p["mode"] == "cross":
        geoms, parts, ann, warnings, local_bbox, summary = _build_cross(Lin, Win, Hin, p)
    else:
        geoms, parts, ann, warnings, local_bbox, summary = _build_tray(Lin, Win, Hin, p)

    m0 = float(main.get("margin") or 10.0)
    main_minx, main_maxx = float(main["minx"]), float(main["maxx"])
    main_miny, main_maxy = float(main["miny"]), float(main["maxy"])
    sec_top = main_maxy + m0 + SECTION_GAP
    title_y = sec_top - 4.0
    body_top = sec_top + 8.0

    # ---- local -> sheet placement
    if p["mode"] == "cross":
        ox, oy = main_minx, body_top
    else:
        sk = float(local_bbox[0]) * -1.0  # skirt
        ox, oy = main_minx + sk, body_top + 13.0 + sk

    def tx(pts):
        return [[round(x + ox, 3), round(y + oy, 3)] for x, y in pts]

    for lp in geoms["cut"]:
        lp["points"] = tx(lp["points"])
    for lp in geoms["slots"]:
        lp["points"] = tx(lp["points"])
    for lp in geoms["holes"]:
        lp["points"] = tx(lp["points"])
    for lp in geoms["fold"]:
        lp["points"] = tx(lp["points"])
    for a in ann:
        a["x"] = round(a["x"] + ox, 2)
        a["y"] = round(a["y"] + oy, 2)

    # section title annotation
    sub_bits = [summary["label"]]
    cells = summary.get("cells") or {}
    if cells:
        sub_bits.append("cell %.1f × %.1f mm" % (cells["L"], cells["W"]))
    if p["mode"] == "cross":
        sub_bits.append("%d long + %d short strips" % (summary["strips_long"], summary["strips_short"]))
        sub_bits.append("H %.1f mm · board %.1f mm" % (summary["height"], p["t"]))
    else:
        sub_bits.append("base %.1f × %.1f mm · skirt %.1f mm · board %.1f mm"
                        % (summary["base"]["L"], summary["base"]["W"], summary["skirt"], p["t"]))
    sec_ann = [{"kind": "section", "x": round(main_minx, 2), "y": round(title_y, 2),
                "text": "INSERT / DIVIDER", "sub": " · ".join(sub_bits), "size": 3.6}]
    annotations = sec_ann + ann

    # ---- section bounds (everything drawn below the main blank)
    xs = [main_minx, main_maxx]
    ys = [main_miny, main_maxy]
    for key in ("cut", "slots", "holes", "fold"):
        for lp in geoms[key]:
            for x, y in lp["points"]:
                xs.append(x); ys.append(y)
    for a in annotations:
        xs.append(a["x"]); ys.append(a["y"])
    # reserve title width so the long section subtitle stays inside the page
    xs.append(main_minx + 190.0)
    ys.append(title_y - 6.0)
    maxx = max(xs) + 8.0
    maxy = max(ys) + 8.0
    minx = min(xs)
    miny = min(ys)
    margin = max(m0, 10.0)
    page = {
        "minx": round(minx, 2), "miny": round(miny, 2), "maxx": round(maxx, 2), "maxy": round(maxy, 2),
        "margin": round(margin, 2),
        "page_w": round(maxx - minx + 2 * margin, 2), "page_h": round(maxy - miny + 2 * margin, 2),
    }
    bbox = {"minx": round(minx, 2), "miny": round(miny, 2), "maxx": round(maxx, 2), "maxy": round(maxy, 2)}

    cut_len = sum(_poly_len(lp["points"], True) for lp in geoms["cut"]) + \
              sum(_poly_len(lp["points"], True) for lp in geoms["holes"])
    net_area = sum(abs(_poly_area(lp["points"])) for lp in geoms["cut"]) - \
               sum(abs(_poly_area(lp["points"])) for lp in geoms["holes"])
    out = {
        "active": True,
        "mode": p["mode"],
        "params": p,
        "summary": summary,
        "parts": parts,
        "cut": geoms["cut"],
        "slots": geoms["slots"],
        "holes": geoms["holes"],
        "fold": geoms["fold"],
        "annotations": annotations,
        "warnings": warnings,
        "stats": {
            "part_count": len(parts),
            "net_area_m2": round(net_area / 1e6, 5),
            "cut_length": round(cut_len, 1),
            "slot_count": len(geoms["slots"]),
            "cavity_count": len(geoms["holes"]),
        },
        "bbox": bbox,
        "page": page,
        "hint3d": None,
    }
    if p["mode"] == "tray":
        # SVG/PDF/DXF users want the cavity centres in the same sheet space as the drawing
        out["cavities"] = [{
            "index": c["index"], "shape": c["shape"],
            "cx": round(c["cx"] + ox, 2), "cy": round(c["cy"] + oy, 2),
            "lx": c["cx"], "ly": c["cy"],
            "w": c["w"], "h": c["h"], "diameter": c["diameter"],
        } for c in _last_cavities(geoms, ox, oy)]
    return out


def _last_cavities(geoms, ox, oy):
    """Reconstruct cavity records from the tray hole loops (circle bbox / rect bbox)."""
    out = []
    for i, h in enumerate(geoms["holes"]):
        pts = h["points"]
        xs = [p[0] for p in pts]; ys = [p[1] for p in pts]
        w = max(xs) - min(xs); hh = max(ys) - min(ys)
        cx = (max(xs) + min(xs)) / 2.0 - ox
        cy = (max(ys) + min(ys)) / 2.0 - oy
        shape = "circle" if len(pts) >= 24 else "rect"
        out.append({"index": i + 1, "shape": shape, "cx": round(cx, 2), "cy": round(cy, 2),
                    "w": round(w, 2), "h": round(hh, 2),
                    "diameter": round((w + hh) / 2.0, 2) if shape == "circle" else None})
    return out


# --------------------------------------------------------------------------- 3D hint


def _newell(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        a = pts[i]; b = pts[(i + 1) % n]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    l = math.sqrt(nx * nx + ny * ny + nz * nz) or 1.0
    return [nx / l, ny / l, nz / l]


def build_hint3d(insert_doc, world_faces, Lin, Win, Hin, box_t):
    """Simple 3D hint polygons (final folded world coords, y-up / z-up) for the 3D viewer.

    ``world_faces`` is a list of (face_id, [[x,y,z],...]) polygons in the closed-box world
    frame.  The largest horizontal face near the floor is used as the interior footprint.
    Returns ``{"mode": ..., "base": [...], "polys": [{"pts": [[x,y,z],...], "kind": ...}]}``
    or ``None`` when no footprint can be found.
    """
    if not insert_doc or not insert_doc.get("active"):
        return None
    p = insert_doc.get("params") or {}
    floor_z = None
    for fid, pts in world_faces or []:
        for q in pts:
            if floor_z is None or q[2] < floor_z:
                floor_z = q[2]
    if floor_z is None:
        return None
    best = None
    floor_xs, floor_ys = [], []
    for fid, pts in world_faces or []:
        if len(pts) < 3:
            continue
        n = _newell(pts)
        zs = [q[2] for q in pts]
        if abs(n[2]) > 0.9 and min(zs) <= floor_z + max(2.2, box_t + 1.2):
            floor_xs += [q[0] for q in pts]
            floor_ys += [q[1] for q in pts]
        if abs(n[2]) > 0.9:
            xs = [q[0] for q in pts]; ys = [q[1] for q in pts]
            area = (max(xs) - min(xs)) * (max(ys) - min(ys))
            zmean = sum(zs) / len(zs)
            cand = (area, zmean, min(xs), max(xs), min(ys), max(ys), min(zs), max(zs))
            if best is None or area > best[0] * 1.01:
                best = cand
    if floor_xs and floor_ys:
        # union bounding box of every horizontal face resting on the box floor (RSC flaps, base, ...)
        best = (float("inf"), floor_z, min(floor_xs), max(floor_xs), min(floor_ys), max(floor_ys), floor_z, floor_z)
    elif best is None:
        # fallback: use the assembled bounding box (treated as a z-up box centred on the origin)
        best = (0.0, floor_z, -Lin / 2.0, Lin / 2.0, -Win / 2.0, Win / 2.0, floor_z, floor_z + box_t)
    area, zmean, x0, x1, y0, y1, zmin, zmax = best
    z_floor = min(floor_z, zmin)
    z_base = z_floor + box_t * 0.5
    cl = float(p.get("clearance") or 1.0)
    ix0, ix1 = min(x0, x1) + cl, max(x0, x1) - cl
    iy0, iy1 = min(y0, y1) + cl, max(y0, y1) - cl
    # The insert lives inside the usable CAVITY: when the floor face spans the outer footprint
    # (e.g. the FEFCO 0427 mailer base runs under the double-roll side wall), clamp the hint to
    # the cavity size centred on the floor footprint.
    if ix1 - ix0 > Lin:
        cxm = (ix0 + ix1) / 2.0
        ix0, ix1 = cxm - Lin / 2.0, cxm + Lin / 2.0
    if iy1 - iy0 > Win:
        cym = (iy0 + iy1) / 2.0
        iy0, iy1 = cym - Win / 2.0, cym + Win / 2.0
    if ix1 - ix0 < 4.0 or iy1 - iy0 < 4.0:
        return None
    polys = []
    mode = insert_doc.get("mode")
    if mode == "cross":
        rows = int(p.get("rows") or 1)
        cols = int(p.get("cols") or 1)
        t_ins = float(p.get("t") or 0.5)
        hd = float((insert_doc.get("summary") or {}).get("height") or 0.0)
        if hd <= 0:
            hd = min(Hin - cl, (p.get("height_pct", 80) / 100.0) * Hin)
        span_x = ix1 - ix0
        span_y = iy1 - iy0
        half = max(0.25, t_ins / 2.0)
        # long strips run along x at each internal row boundary (y = const)
        for j in range(1, rows):
            yb = iy0 + span_y * j / rows
            for dy in (yb - half, yb + half):
                polys.append({"kind": "divider", "pts": [
                    [ix0, dy, z_base], [ix1, dy, z_base], [ix1, dy, z_base + hd], [ix0, dy, z_base + hd]]})
            polys.append({"kind": "divider", "pts": [
                [ix0, yb - half, z_base + hd], [ix1, yb - half, z_base + hd],
                [ix1, yb + half, z_base + hd], [ix0, yb + half, z_base + hd]]})
        # short strips run along y at each internal column boundary (x = const)
        for i in range(1, cols):
            xb = ix0 + span_x * i / cols
            for dx in (xb - half, xb + half):
                polys.append({"kind": "divider", "pts": [
                    [dx, iy0, z_base], [dx, iy1, z_base], [dx, iy1, z_base + hd], [dx, iy0, z_base + hd]]})
            polys.append({"kind": "divider", "pts": [
                [xb - half, iy0, z_base + hd], [xb + half, iy0, z_base + hd],
                [xb + half, iy1, z_base + hd], [xb - half, iy1, z_base + hd]]})
        base = [ix0, iy0, z_base, ix1, iy1]
    else:
        # tray: horizontal slab + raised flange skirt + darker cavity markers
        zb = z_base + box_t * 0.5
        slab = [[ix0, iy0, zb], [ix1, iy0, zb], [ix1, iy1, zb], [ix0, iy1, zb]]
        polys.append({"kind": "tray", "pts": slab})
        sk = float((insert_doc.get("summary") or {}).get("skirt") or min(8.0, Hin * 0.3))
        sk = min(sk, max(2.0, Hin - cl - box_t))
        polys.append({"kind": "tray", "pts": [[ix0, iy0, zb], [ix1, iy0, zb], [ix1, iy0, zb + sk], [ix0, iy0, zb + sk]]})
        polys.append({"kind": "tray", "pts": [[ix1, iy0, zb], [ix1, iy1, zb], [ix1, iy1, zb + sk], [ix1, iy0, zb + sk]]})
        polys.append({"kind": "tray", "pts": [[ix1, iy1, zb], [ix0, iy1, zb], [ix0, iy1, zb + sk], [ix1, iy1, zb + sk]]})
        polys.append({"kind": "tray", "pts": [[ix0, iy1, zb], [ix0, iy0, zb], [ix0, iy0, zb + sk], [ix0, iy1, zb + sk]]})
        base_l = max(4.0, Lin - 2 * cl)
        base_w = max(4.0, Win - 2 * cl)
        cavities = insert_doc.get("cavities") or []
        zc = zb + 0.35
        for cav in cavities:
            lx = float(cav.get("lx", 0.0)); ly = float(cav.get("ly", 0.0))
            cx = ix0 + (lx / base_l) * (ix1 - ix0)
            cy = iy0 + (ly / base_w) * (iy1 - iy0)
            w = float(cav.get("w") or 0.0) * (ix1 - ix0) / base_l
            h = float(cav.get("h") or 0.0) * (iy1 - iy0) / base_w
            if w <= 0 or h <= 0:
                continue
            if cav.get("shape") == "circle":
                r = min(w, h) / 2.0
                loop = [[cx + r * math.cos(2 * math.pi * k / 20), cy + r * math.sin(2 * math.pi * k / 20), zc] for k in range(20)]
            else:
                loop = [[cx - w / 2, cy - h / 2, zc], [cx + w / 2, cy - h / 2, zc],
                        [cx + w / 2, cy + h / 2, zc], [cx - w / 2, cy + h / 2, zc]]
            polys.append({"kind": "cavity", "pts": loop})
        base = [ix0, iy0, zb, ix1, iy1]
    return {"mode": mode, "base": [round(v, 3) for v in base],
            "polys": [{"kind": q["kind"], "pts": [[round(v, 3) for v in pt] for pt in q["pts"]]} for q in polys]}
