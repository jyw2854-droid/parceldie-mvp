"""ParcelDie export engine: true-scale SVG, vector PDF (ReportLab), DXF (R12 ASCII) and a
watermarked low-resolution PNG preview.

All exporters read the same geometry document produced by geometry.build_dieline() and place
the flat blank on a page of (flat sheet + 2 × margin) at 1:1 in millimetres.
"""
from __future__ import annotations

import io
import math
import re
from xml.sax.saxutils import escape

from reportlab.lib.units import mm as RL_MM
from reportlab.pdfgen import canvas as rl_canvas

from dieline import barcode as bcmod

CUT_COLOR = "#E11D48"
FOLD_COLOR = "#2563EB"
BLEED_COLOR = "#10B981"
PERF_COLOR = "#7C3AED"
ANN_COLOR = "#334155"
SLOT_COLOR = "#B45309"
GLUE_COLOR = "#B45309"
FILM_COLOR = "#0891B2"
FILM_FILL_RGB = (0.882, 0.957, 0.980)
GLUE_HATCH_COLOR = "#D99A4E"
GLUE_FILL_RGB = (0.988, 0.953, 0.886)
GLUE_HATCH_RGB = (0.851, 0.604, 0.306)
SAFE_COLOR = "#64748B"
DIM_COLOR = ANN_COLOR
NOTES_COLOR = "#1E293B"
GRAIN_COLOR = "#B45309"

# Phase 4 §6.1 — the unified layer table shared by SVG / PDF / AI / DXF (names verbatim).
LAYER_TABLE = ("CUT", "CREASE", "GLUE", "BLEED", "SAFE", "DIMENSIONS", "NOTES", "GRAIN", "PERF")
LAYER_LEGEND = [
    ("CUT", CUT_COLOR, "Cut — solid, 0.25 pt (closed paths)"),
    ("CREASE", FOLD_COLOR, "Crease — dashed, 0.25 pt"),
    ("GLUE", GLUE_COLOR, "Glue / adhesive bond area — hatch fill (not a cut)"),
    ("BLEED", BLEED_COLOR, "Bleed boundary — dotted"),
    ("SAFE", SAFE_COLOR, "Safe margin — 3 mm inside the cut"),
    ("PERF", PERF_COLOR, "Perforation / tear strip — dashed (structures that use it)"),
    ("DIMENSIONS", DIM_COLOR, "Dimensions & panel labels (non-printing)"),
    ("NOTES", NOTES_COLOR, "Structure, code, board, tolerance, view, grain, version (non-printing)"),
    ("GRAIN", GRAIN_COLOR, "Grain / flute direction arrow (non-printing)"),
]

# Free 2D preview watermark (diagonal repeating text on the raster preview PNG — and, in the
# browser, the live 2D dieline view). Subtle by design: ~10% opacity so fold lines and the GLUE
# hatch stay readable. Paid exports (SVG / PDF / DXF / AI / tiled print PDFs) NEVER carry it.
PREVIEW_WATERMARK_TEXT = "PARCELDIE PREVIEW"
PREVIEW_WATERMARK_ALPHA = 26  # 26/255 ≈ 0.10 opacity


def glue_faces(doc):
    """Adhesive / glue-tab faces of the blank (non-cutting annotation layer)."""
    return (doc.get("layers") or {}).get("glue") or []


def hatch_segments(poly, spacing=3.0, angle_deg=45.0):
    """Clip parallel 45° hatch lines to a simple polygon (flat sheet coords).

    Returns a list of ((x1, y1), (x2, y2)) segments that lie inside the polygon.
    Used for vector PDF / DXF / raster PNG glue-area hatching (never on the CUT layer).
    """
    pts = [(float(x), float(y)) for x, y in poly]
    n = len(pts)
    if n < 3:
        return []
    th = math.radians(angle_deg)
    ux, uy = math.cos(th), math.sin(th)   # direction along the hatch line
    nx, ny = -uy, ux                      # normal used to space the lines
    ds = [p[0] * nx + p[1] * ny for p in pts]
    d0, d1 = min(ds), max(ds)
    out = []
    d = math.ceil(d0 / spacing) * spacing
    guard = 0
    while d <= d1 + 1e-9 and guard < 4000:
        guard += 1
        hits = []
        for i in range(n):
            a, b = pts[i], pts[(i + 1) % n]
            da = a[0] * nx + a[1] * ny
            db = b[0] * nx + b[1] * ny
            if (da - d) * (db - d) < 0:
                t = (d - da) / (db - da)
                x = a[0] + (b[0] - a[0]) * t
                y = a[1] + (b[1] - a[1]) * t
                hits.append(x * ux + y * uy)
        hits.sort()
        for k in range(0, len(hits) - 1, 2):
            s, e = hits[k], hits[k + 1]
            if e - s > 1e-6:
                out.append(((nx * d + ux * s, ny * d + uy * s), (nx * d + ux * e, ny * d + uy * e)))
        d += spacing
    return out


def film_patches(doc):
    """PET window film guide patches on the lid underside (non-cutting annotation layer)."""
    return (doc.get("layers") or {}).get("film") or []


def glue_legend_text(doc):
    n = len(glue_faces(doc))
    if not n:
        return ""
    return "GLUE hatch = adhesive bonding area — fold & bond (not a cut line) · %d glue face(s)" % n

FOLD_DASH_MM = (3.0, 1.5)
BLEED_DASH_MM = (1.2, 1.6)
PERF_DASH_MM = (4.0, 1.5)
FILM_DASH_MM = (2.4, 1.5)

DISCLAIMER = (
    "Tolerance note: cut a physical sample (white dummy) before ordering dies or a production run. "
    "Flute compression, crease take-up and board caliper vary by mill and grain direction. "
    "All dimensions are in millimetres at 1:1 scale."
)


# 2026-12-26 (#13070 3단계): print-scale check square — 10 × 10 mm drawn at true 1:1 on every paid
# dieline page (SVG / PDF / .ai). Print at 100% and measure it with a ruler: it must be 10 mm.
SCALE_CHECK_MM = 10.0
SCALE_CHECK_LABEL = "SCALE CHECK 10 x 10 mm — print at 100%"


def scale_check_square(doc):
    """10 × 10 mm scale-check square in the bottom-right margin of the page frame (1:1 mm).

    Returns sheet/page-frame coordinates (same frame as the SVG/PDF drawing) or None when the
    page is too small for the margin to hold it.
    """
    x, y, pw, ph = _tx(doc)
    sh = export_page(doc)
    m = float(sh.get("margin") or 0.0)
    side = SCALE_CHECK_MM
    if pw < side + m or ph < side + m:
        return None
    # bottom margin strip: page y in [ph - m, ph]; place the square in its right corner
    x0 = pw - m + max(0.0, (m - side) / 2.0) if m >= side else pw - side - 0.5
    y0 = ph - m + max(0.0, (m - side) / 2.0) if m >= side else ph - side - 0.5
    return {
        "x": x0, "y": y0, "side": side, "label": SCALE_CHECK_LABEL,
        # caption sits to the left of the square inside the bottom margin strip (right-aligned)
        "label_x": x0 - 1.6, "label_y": y0 + side - 0.6,
    }


def export_page(doc):
    """Page frame for paid exports: the main blank sheet, expanded to include the insert section."""
    sh = doc["sheet"]
    ins = doc.get("insert") or {}
    pg = ins.get("page") if ins.get("active") else None
    if pg:
        return {"minx": pg["minx"], "miny": pg["miny"], "maxx": pg["maxx"], "maxy": pg["maxy"],
                "margin": pg["margin"], "page_w": pg["page_w"], "page_h": pg["page_h"],
                "w": round(pg["maxx"] - pg["minx"], 3), "h": round(pg["maxy"] - pg["miny"], 3)}
    return {"minx": sh["minx"], "miny": sh["miny"], "maxx": sh["maxx"], "maxy": sh["maxy"],
            "margin": sh["margin"], "page_w": sh["page_w"], "page_h": sh["page_h"],
            "w": sh["w"], "h": sh["h"]}


def _tx(doc):
    sh = export_page(doc)
    m = sh["margin"]
    minx, miny = sh["minx"], sh["miny"]
    page_w, page_h = sh["page_w"], sh["page_h"]

    def x(px):
        return m + (px - minx)

    def y(py):
        return m + (py - miny)

    return x, y, page_w, page_h


def _fmt(v, nd=3):
    s = ("%." + str(nd) + "f") % float(v)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def doc_notes(doc):
    """Phase 4 §6.2 notebook lines (tolerance / view / grain / sheet size / version …)."""
    return [str(x) for x in (doc.get("notes") or []) if str(x).strip()]


def _wrap_words(text, cpl):
    words = str(text).split(" ")
    lines, cur = [], ""
    for w in words:
        cand = (cur + " " + w).strip()
        if len(cand) <= cpl or not cur:
            cur = cand
        else:
            lines.append(cur)
            cur = w
    if cur:
        lines.append(cur)
    return lines


def notes_layout(doc, max_width_mm=None, max_height_mm=None):
    """Fit the NOTES block into the top margin. Returns (font_size_mm, [line, ...]).

    Each note is wrapped on its own (so e.g. the full tolerance line stays intact whenever it
    fits) instead of joining everything into one paragraph.
    """
    sh = doc["sheet"]
    notes = doc_notes(doc)
    if not notes:
        return 0.0, []
    max_w = max(40.0, float(max_width_mm if max_width_mm is not None else sh.get("w", 100.0)))
    max_h = max(1.5, float(max_height_mm if max_height_mm is not None else sh.get("margin", 10.0) - 1.6))
    fs = 2.6
    while fs >= 0.55:
        cpl = max(12, int(max_w / (fs * 0.52)))
        lines = []
        for n in notes:
            lines.extend(_wrap_words(n, cpl))
        if len(lines) * fs * 1.18 <= max_h + 1e-6:
            return fs, lines
        fs = round(fs - 0.1, 2)
    cpl = max(12, int(max_w / (0.55 * 0.52)))
    lines = []
    for n in notes:
        lines.extend(_wrap_words(n, cpl))
    return 0.55, lines


def grain_arrow(doc):
    """GRAIN layer arrow geometry in sheet coordinates (vertical, double-headed)."""
    gr = doc.get("grain") or {}
    x = gr.get("x")
    if x is None:
        sh = doc["sheet"]
        x = sh["minx"] - sh.get("margin", 10.0) * 0.45
    y1 = gr.get("y1", doc["sheet"]["maxy"])
    y2 = gr.get("y2", doc["sheet"]["miny"])
    h = 1.7
    return {
        "x": x, "y1": y1, "y2": y2, "head": h,
        "lines": [((x, y1), (x, y2)),
                  ((x, y1), (x - h * 0.55, y1 + h)), ((x, y1), (x + h * 0.55, y1 + h)),
                  ((x, y2), (x - h * 0.55, y2 - h)), ((x, y2), (x + h * 0.55, y2 - h))],
        "label": gr.get("label") or "GRAIN / FLUTE ↕",
        "label_x": x, "label_y": y2 + 2.0,
    }


def safe_loops(doc):
    return (doc.get("layers") or {}).get("safe") or []


# --------------------------------------------------------------------------- optional barcode / QR


def _barcode_placements(doc, barcodes):
    """Validated (spec, placement) pairs for the optional `?bc=` vector barcode/QR specs."""
    if not barcodes:
        return []
    out = []
    try:
        bboxes = bcmod.face_bboxes(doc)
        for spec in bcmod.normalize_specs(barcodes, bboxes):
            pl = bcmod.place_in_face(bboxes[spec["face"]], spec)
            if pl:
                out.append((spec, pl))
    except Exception:
        return []
    return out


def _svg_barcode_group(out, doc, barcodes, x, y):
    """Append the BARCODE layer (vector white quiet-zone + black bars/modules + digits)."""
    pls = _barcode_placements(doc, barcodes)
    if not pls:
        return
    out.append('  <g id="barcode" data-layer="BARCODE" inkscape:groupmode="layer" inkscape:label="BARCODE" fill="#000000">')
    for spec, pl in pls:
        lay = pl["layout"]
        pad = max(0.6, lay["module"] * 1.2)
        bx, by, bw, bh = pl["x"], pl["y"], pl["w"], pl["h"]
        out.append('    <g data-barcode="%s" data-barcode-type="%s" data-barcode-data="%s" data-barcode-size="%s">' % (
            escape(spec["face"]), lay["kind"], escape(str(lay["data"])), _fmt(bw, 2)))
        out.append('      <rect x="%s" y="%s" width="%s" height="%s" fill="#ffffff"/>' % (
            _fmt(x(bx - pad), 3), _fmt(y(by - pad), 3), _fmt(bw + 2 * pad, 3), _fmt(bh + 2 * pad, 3)))
        for (rx, ry, rw, rh) in lay["rects"]:
            out.append('      <rect x="%s" y="%s" width="%s" height="%s"/>' % (
                _fmt(x(bx + rx), 3), _fmt(y(by + ry), 3), _fmt(rw, 3), _fmt(rh, 3)))
        for dg in lay.get("digits") or []:
            out.append('      <text x="%s" y="%s" font-size="%s" text-anchor="middle" font-family="Helvetica, Arial, sans-serif">%s</text>' % (
                _fmt(x(bx + dg["x"]), 3), _fmt(y(by + dg["y"]), 3), _fmt(dg["size"], 3), escape(dg["ch"])))
        out.append("    </g>")
    out.append("  </g>")


def _pdf_draw_barcodes(c, doc, barcodes):
    """Draw the optional vector barcode/QR layer onto the 1:1 PDF page (sheet mm, y-down)."""
    pls = _barcode_placements(doc, barcodes)
    if not pls:
        return
    x, y, pw, ph = _tx(doc)
    ph_pt = ph * RL_MM

    def P(px, py):
        return x(px) * RL_MM, ph_pt - y(py) * RL_MM

    c.saveState()
    for spec, pl in pls:
        lay = pl["layout"]
        pad = max(0.6, lay["module"] * 1.2)
        bx, by, bw, bh = pl["x"], pl["y"], pl["w"], pl["h"]
        c.setFillColorRGB(1, 1, 1)
        X, Y = P(bx - pad, by + bh + pad)
        c.rect(X, Y, (bw + 2 * pad) * RL_MM, (bh + 2 * pad) * RL_MM, stroke=0, fill=1)
        c.setFillColorRGB(0, 0, 0)
        for (rx, ry, rw, rh) in lay["rects"]:
            X2, Y2 = P(bx + rx, by + ry + rh)
            c.rect(X2, Y2, rw * RL_MM, rh * RL_MM, stroke=0, fill=1)
        for dg in lay.get("digits") or []:
            try:
                c.setFont("Helvetica", max(0.5, float(dg["size"])) * RL_MM)
                cx, cy = P(bx + dg["x"], by + dg["y"])
                c.drawCentredString(cx, cy, dg["ch"])
            except Exception:
                pass
    c.restoreState()


# --------------------------------------------------------------------------- SVG


def to_svg(doc, barcodes=None) -> bytes:
    x, y, pw, ph = _tx(doc)
    out = []
    out.append('<?xml version="1.0" encoding="UTF-8"?>')
    out.append(
        '<svg xmlns="http://www.w3.org/2000/svg" xmlns:inkscape="http://www.inkscape.org/namespaces/inkscape" '
        'version="1.1" width="%smm" height="%smm" '
        'viewBox="0 0 %s %s">' % (_fmt(pw, 2), _fmt(ph, 2), _fmt(pw, 2), _fmt(ph, 2))
    )
    title = "%s (%s) — %s" % (doc["name"], doc["code"], "dieline 1:1 mm")
    out.append("  <title>%s</title>" % escape(title))
    desc = (
        "ParcelDie dieline. Blank %.1f × %.1f mm. Sheet size (blank + 2 × bleed) %.1f × %.1f mm. "
        "Board %.2f mm. Bleed %.1f mm. "
        "Layers: CUT, CREASE, GLUE (adhesive area when the structure has a glued seam), BLEED, SAFE, "
        "DIMENSIONS, NOTES (incl. 10 × 10 mm print scale-check square, bottom right), GRAIN, PERF (perforation)%s." % (
            doc["sheet"]["w"], doc["sheet"]["h"], doc["sheet"].get("sheet_w", doc["sheet"]["w"]),
            doc["sheet"].get("sheet_h", doc["sheet"]["h"]), doc["params"]["t"], doc["params"]["bleed"],
            ", insert-cut, insert-slots, insert-fold, insert-annotations"
            if (doc.get("insert") or {}).get("active") else "")
    )
    out.append("  <desc>%s</desc>" % escape(desc))
    out.append("  <metadata>%s</metadata>" % escape(
        "ParcelDie dieline signature %s — one-time pass, commercial use allowed" % doc["signature"]))

    # bleed layer
    out.append('  <g id="bleed" data-layer="BLEED" inkscape:groupmode="layer" inkscape:label="BLEED" fill="none" stroke="%s" stroke-width="0.25" stroke-dasharray="1.2 1.6" stroke-linecap="butt">' % BLEED_COLOR)
    for lp in doc["layers"]["bleed"]:
        pts = lp["points"]
        d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts) + " Z"
        out.append('    <path d="%s"/>' % d)
    out.append("  </g>")

    # glue / adhesive area layer (annotation only — never cut)
    glues = glue_faces(doc)
    if glues:
        out.insert(2, '  <defs><pattern id="glueHatch" patternUnits="userSpaceOnUse" width="3.2" height="3.2" patternTransform="rotate(45)"><line x1="0" y1="0" x2="0" y2="3.2" stroke="%s" stroke-width="0.45" stroke-opacity="0.8"/></pattern></defs>' % GLUE_HATCH_COLOR)
        out.append('  <g id="glue-area" data-layer="GLUE" inkscape:groupmode="layer" inkscape:label="GLUE">')
        for gf in glues:
            pts = gf["points"]
            d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts) + " Z"
            out.append('    <path d="%s" fill="url(#glueHatch)" stroke="%s" stroke-width="0.22" stroke-dasharray="1.2 1.0" stroke-opacity="0.75"/>' % (d, GLUE_COLOR))
        out.append("  </g>")

    # PET window film guide layer (non-cutting annotation: dashed sheet on the lid underside,
    # drawn under the CREASE / CUT layers so the wing hinge and cut lines stay crisp on top)
    films = film_patches(doc)
    if films:
        out.append('  <g id="film" data-layer="FILM" inkscape:groupmode="layer" inkscape:label="FILM" fill="%s" fill-opacity="0.32" stroke="%s" stroke-width="0.28" stroke-dasharray="2.4 1.5" stroke-linejoin="round">' % (FILM_COLOR, FILM_COLOR))
        for fp in films:
            pts = fp["points"]
            d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts) + " Z"
            out.append('    <path d="%s"/>' % d)
        out.append("  </g>")

    # fold layer
    out.append('  <g id="fold" data-layer="CREASE" inkscape:groupmode="layer" inkscape:label="CREASE" fill="none" stroke="%s" stroke-width="0.25" stroke-dasharray="3 1.5" stroke-linecap="butt" stroke-linejoin="round">' % FOLD_COLOR)
    for lp in doc["layers"]["fold"]:
        pts = lp["points"]
        d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts)
        if lp.get("closed"):
            d += " Z"
        out.append('    <path d="%s"/>' % d)
    out.append("  </g>")

    # perforation / tear strip layer
    perf_lines = doc["layers"].get("perf", [])
    if perf_lines:
        out.append('  <g id="perf" data-layer="PERF" inkscape:groupmode="layer" inkscape:label="PERF" fill="none" stroke="%s" stroke-width="0.28" stroke-dasharray="4 1.5" stroke-linecap="butt">' % PERF_COLOR)
        for lp in perf_lines:
            pts = lp["points"]
            d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts)
            out.append('    <path d="%s"/>' % d)
        out.append("  </g>")

    # cut layer (outline + holes)
    out.append('  <g id="cut" data-layer="CUT" inkscape:groupmode="layer" inkscape:label="CUT" fill="none" stroke="%s" stroke-width="0.3" stroke-linejoin="round" stroke-linecap="round">' % CUT_COLOR)
    for lp in doc["layers"]["cut"] + doc["layers"].get("holes", []):
        pts = lp["points"]
        d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts) + (" Z" if lp.get("closed", True) else "")
        out.append('    <path d="%s"/>' % d)
    out.append("  </g>")

    # optional vector barcode / QR layer (only present when the generator sent ?bc=...)
    _svg_barcode_group(out, doc, barcodes, x, y)

    # Phase 4 §6.1 unified layers — SAFE (3 mm inside the cut) and GRAIN (flute/grain arrow)
    safe_lps = safe_loops(doc)
    if safe_lps:
        out.append('  <g id="safe" data-layer="SAFE" inkscape:groupmode="layer" inkscape:label="SAFE" fill="none" stroke="%s" stroke-width="0.2" stroke-dasharray="0.8 1.2" stroke-linecap="butt">' % SAFE_COLOR)
        for lp in safe_lps:
            pts = lp["points"]
            d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts) + " Z"
            out.append('    <path d="%s"/>' % d)
        out.append("  </g>")
    ga = grain_arrow(doc)
    if ga:
        out.append('  <g id="grain" data-layer="GRAIN" inkscape:groupmode="layer" inkscape:label="GRAIN" fill="none" stroke="%s" stroke-width="0.3" stroke-linecap="round">' % GRAIN_COLOR)
        for (ax, ay), (bx, by) in ga["lines"]:
            out.append('    <line x1="%s" y1="%s" x2="%s" y2="%s"/>' % (
                _fmt(x(ax), 2), _fmt(y(ay), 2), _fmt(x(bx), 2), _fmt(y(by), 2)))
        out.append('    <text x="%s" y="%s" font-size="2" text-anchor="middle" fill="%s" stroke="none" font-weight="bold" transform="rotate(-90 %s %s)">%s</text>' % (
            _fmt(x(ga["x"]), 2), _fmt(y((ga["y1"] + ga["y2"]) / 2.0), 2), GRAIN_COLOR,
            _fmt(x(ga["x"]), 2), _fmt(y((ga["y1"] + ga["y2"]) / 2.0), 2), escape(ga["label"])))
        out.append("  </g>")

    # DIMENSIONS layer: dimension lines / FLAT arrows (non-printing)
    out.append('  <g id="dimensions" data-layer="DIMENSIONS" inkscape:groupmode="layer" inkscape:label="DIMENSIONS" fill="%s" stroke="none" font-family="Helvetica, Arial, sans-serif">' % DIM_COLOR)
    for a in doc["layers"]["annotations"]:
        if a["kind"] != "dim":
            continue
        x1, y1, x2, y2 = x(a["x1"]), y(a["y1"]), x(a["x2"]), y(a["y2"])
        out.append('    <line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="0.18"/>' % (
            _fmt(x1, 2), _fmt(y1, 2), _fmt(x2, 2), _fmt(y2, 2), DIM_COLOR))
        if a.get("vertical"):
            for yy in (y1, y2):
                out.append('    <line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="0.18"/>' % (
                    _fmt(x1 - 1.5, 2), _fmt(yy, 2), _fmt(x1 + 1.5, 2), _fmt(yy, 2), DIM_COLOR))
            mx, my = x1, (y1 + y2) / 2.0
            out.append('    <text x="%s" y="%s" font-size="2.6" text-anchor="middle" transform="rotate(-90 %s %s)">%s</text>' % (
                _fmt(mx, 2), _fmt(my, 2), _fmt(mx, 2), _fmt(my, 2), escape(a["text"])))
        else:
            for xx in (x1, x2):
                out.append('    <line x1="%s" y1="%s" x2="%s" y2="%s" stroke="%s" stroke-width="0.18"/>' % (
                    _fmt(xx, 2), _fmt(y1 - 1.5, 2), _fmt(xx, 2), _fmt(y1 + 1.5, 2), DIM_COLOR))
            out.append('    <text x="%s" y="%s" font-size="2.6" text-anchor="middle" stroke="#FFFFFF" stroke-width="0.8" paint-order="stroke">%s</text>' % (
                _fmt((x1 + x2) / 2.0, 2), _fmt(y1 - 1.0, 2), escape(a["text"])))
    out.append("  </g>")

    # annotations layer (legacy alias id) — panel-name labels & GLUE markers
    out.append('  <g id="annotations" data-layer="ANNOTATIONS" inkscape:groupmode="layer" inkscape:label="ANNOTATIONS" fill="%s" stroke="none" font-family="Helvetica, Arial, sans-serif">' % ANN_COLOR)
    for a in doc["layers"]["annotations"]:
        if a["kind"] == "text":
            size = a.get("size", 3.0)
            out.append('    <text x="%s" y="%s" font-size="%s" text-anchor="middle" font-weight="bold">%s</text>' % (
                _fmt(x(a["x"]), 2), _fmt(y(a["y"]), 2), _fmt(size * 0.82, 2), escape(a["text"])))
            if a.get("sub"):
                out.append('    <text x="%s" y="%s" font-size="%s" text-anchor="middle" fill-opacity="0.8">%s</text>' % (
                    _fmt(x(a["x"]), 2), _fmt(y(a["y"] + size * 0.9), 2), _fmt(size * 0.6, 2), escape(a["sub"])))
        elif a["kind"] == "glue_label":
            _gr = ' transform="rotate(%s %s %s)"' % (a["rotate"], _fmt(x(a["x"]), 2), _fmt(y(a["y"]), 2)) if a.get("rotate") else ""
            out.append('    <text x="%s" y="%s" font-size="%s" text-anchor="middle" fill="%s" font-weight="bold" letter-spacing="0.2"%s>%s</text>' % (
                _fmt(x(a["x"]), 2), _fmt(y(a["y"]), 2), _fmt(max(1.2, a.get("size", 2.2) * 0.82), 2), GLUE_COLOR, _gr, escape(a["text"])))
        elif a["kind"] == "film_label":
            size = a.get("size", 2.4)
            out.append('    <text x="%s" y="%s" font-size="%s" text-anchor="middle" fill="%s" font-weight="bold">%s</text>' % (
                _fmt(x(a["x"]), 2), _fmt(y(a["y"]), 2), _fmt(max(1.1, size * 0.82), 2), FILM_COLOR, escape(a["text"])))
            if a.get("sub"):
                out.append('    <text x="%s" y="%s" font-size="%s" text-anchor="middle" fill="%s" fill-opacity="0.9">%s</text>' % (
                    _fmt(x(a["x"]), 2), _fmt(y(a["y"] + size * 0.95), 2), _fmt(max(1.0, size * 0.6), 2), FILM_COLOR, escape(a["sub"])))
    out.append("  </g>")

    # NOTES layer: title + tolerance / view / grain / sheet size / version block
    n_fs, n_lines = notes_layout(doc)
    out.append('  <g id="notes" data-layer="NOTES" inkscape:groupmode="layer" inkscape:label="NOTES" fill="%s" stroke="none" font-family="Helvetica, Arial, sans-serif">' % NOTES_COLOR)
    nx = x(doc["sheet"]["minx"])
    ny0 = y(doc["sheet"]["miny"] - doc["sheet"]["margin"] + 1.0) + n_fs
    for i, ln in enumerate(n_lines):
        out.append('    <text x="%s" y="%s" font-size="%s">%s</text>' % (
            _fmt(nx, 2), _fmt(ny0 + i * n_fs * 1.18, 2), _fmt(n_fs, 2), escape(ln)))
    out.append("  </g>")
    sc = scale_check_square(doc)
    if sc:
        out.append('  <g id="scale-check" data-layer="NOTES" fill="none" stroke="%s" stroke-width="0.3">' % NOTES_COLOR)
        out.append('    <rect id="scaleCheckSquare" x="%s" y="%s" width="%s" height="%s" />' % (
            _fmt(sc["x"], 3), _fmt(sc["y"], 3), _fmt(sc["side"], 3), _fmt(sc["side"], 3)))
        out.append('    <text id="scaleCheckLabel" x="%s" y="%s" font-size="2.2" text-anchor="end" fill="%s" stroke="none" font-family="Helvetica, Arial, sans-serif">%s</text>' % (
            _fmt(sc["label_x"], 3), _fmt(sc["label_y"], 3), NOTES_COLOR, escape(sc["label"])))
        out.append("  </g>")
    legend = glue_legend_text(doc)
    if legend:
        lx = x(doc["sheet"]["minx"])
        ly = y(doc["sheet"]["maxy"] + doc["sheet"]["margin"] - 1.6)
        out.append('  <text id="glue-legend" x="%s" y="%s" font-size="2.3" fill="%s" font-family="Helvetica, Arial, sans-serif">%s</text>' % (
            _fmt(lx, 2), _fmt(ly, 2), GLUE_COLOR, escape(legend)))

    # insert / divider section (paid exports only — the free PNG ignores doc["insert"])
    ins = doc.get("insert") or {}
    if ins.get("active"):
        out.append('  <g id="insert-cut" data-layer="INSERT_CUT" inkscape:groupmode="layer" inkscape:label="INSERT_CUT" fill="none" stroke="%s" stroke-width="0.3" stroke-linejoin="round" stroke-linecap="round">' % CUT_COLOR)
        for lp in ins.get("cut", []) + ins.get("holes", []):
            pts = lp["points"]
            d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts) + " Z"
            out.append('    <path d="%s"/>' % d)
        out.append("  </g>")
        if ins.get("slots"):
            out.append('  <g id="insert-slots" fill="none" stroke="%s" stroke-width="0.32" stroke-linejoin="round" stroke-linecap="round">' % SLOT_COLOR)
            for lp in ins["slots"]:
                pts = lp["points"]
                d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts)
                if lp.get("closed"):
                    d += " Z"
                out.append('    <path d="%s"/>' % d)
            out.append("  </g>")
        if ins.get("fold"):
            out.append('  <g id="insert-fold" fill="none" stroke="%s" stroke-width="0.25" stroke-dasharray="3 1.5" stroke-linecap="butt">' % FOLD_COLOR)
            for lp in ins["fold"]:
                pts = lp["points"]
                d = "M " + " L ".join("%s %s" % (_fmt(x(px), 3), _fmt(y(py), 3)) for px, py in pts)
                out.append('    <path d="%s"/>' % d)
            out.append("  </g>")
        out.append('  <g id="insert-annotations" fill="%s" stroke="none" font-family="Helvetica, Arial, sans-serif">' % ANN_COLOR)
        for a in ins.get("annotations", []):
            if a["kind"] == "section":
                out.append('    <text x="%s" y="%s" font-size="3.4" font-weight="bold">%s</text>' % (
                    _fmt(x(a["x"]), 2), _fmt(y(a["y"]), 2), escape(a["text"])))
                if a.get("sub"):
                    out.append('    <text x="%s" y="%s" font-size="2.3">%s</text>' % (
                        _fmt(x(a["x"]), 2), _fmt(y(a["y"] + 3.4), 2), escape(a["sub"])))
            else:
                size = a.get("size", 2.6)
                out.append('    <text x="%s" y="%s" font-size="%s" text-anchor="middle" font-weight="600">%s</text>' % (
                    _fmt(x(a["x"]), 2), _fmt(y(a["y"]), 2), _fmt(size * 0.82, 2), escape(a["text"])))
                if a.get("sub"):
                    out.append('    <text x="%s" y="%s" font-size="%s" text-anchor="middle" fill-opacity="0.8">%s</text>' % (
                        _fmt(x(a["x"]), 2), _fmt(y(a["y"] + size * 0.95), 2), _fmt(size * 0.6, 2), escape(a["sub"])))
        out.append("  </g>")
    out.append("</svg>")
    return ("\n".join(out) + "\n").encode("utf-8")


# --------------------------------------------------------------------------- PDF


def _hex_rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _pdf_draw_geometry(c, doc, labels=True):
    """Draw the dieline layers (bleed, fold, perf, cut, annotations) at 1:1 in the sheet page frame.

    labels=False keeps only the title + dimension arrows (used for the artwork proof so printed
    panel text is never covered by the centred panel-name labels).
    """
    x, y, pw, ph = _tx(doc)
    ph_pt = ph * RL_MM

    def P(px, py):
        return x(px) * RL_MM, ph_pt - y(py) * RL_MM

    # glue / adhesive area layer: soft amber fill + 45° hatch (annotation only, never cut)
    glues = glue_faces(doc)
    if glues:
        for gf in glues:
            pts = gf["points"]
            if len(pts) < 3:
                continue
            c.saveState()
            c.setFillColorRGB(*GLUE_FILL_RGB)
            c.setStrokeColorRGB(*GLUE_HATCH_RGB)
            p = c.beginPath()
            p.moveTo(*P(*pts[0]))
            for q in pts[1:]:
                p.lineTo(*P(*q))
            p.close()
            c.drawPath(p, stroke=0, fill=1)
            c.clipPath(p, stroke=0, fill=0)
            c.setLineWidth(0.5)
            for (ax, ay), (bx, by) in hatch_segments(pts, 3.2, 45.0):
                c.line(*P(ax, ay), *P(bx, by))
            c.restoreState()
            c.saveState()
            c.setStrokeColorRGB(*GLUE_HATCH_RGB)
            c.setLineWidth(0.5)
            c.setDash([1.2 * RL_MM, 1.0 * RL_MM])
            p2 = c.beginPath()
            p2.moveTo(*P(*pts[0]))
            for q in pts[1:]:
                p2.lineTo(*P(*q))
            p2.close()
            c.drawPath(p2, stroke=1, fill=0)
            c.restoreState()

    # PET window film guide (non-cutting): soft cyan fill + dashed outline on the lid underside,
    # drawn UNDER the bleed / fold / cut lines so the wing hinge and cut lines stay crisp on top
    films = film_patches(doc)
    if films:
        c.saveState()
        r, g, b = _hex_rgb(FILM_COLOR)
        c.setFillColorRGB(*FILM_FILL_RGB)
        c.setStrokeColorRGB(r, g, b)
        c.setLineWidth(0.6)
        c.setLineJoin(1)
        c.setDash([FILM_DASH_MM[0] * RL_MM, FILM_DASH_MM[1] * RL_MM])
        for fp in films:
            pts = fp["points"]
            if len(pts) < 3:
                continue
            p = c.beginPath()
            p.moveTo(*P(*pts[0]))
            for q in pts[1:]:
                p.lineTo(*P(*q))
            p.close()
            c.drawPath(p, stroke=1, fill=1)
        c.restoreState()

    # bleed
    c.saveState()
    r, g, b = _hex_rgb(BLEED_COLOR)
    c.setStrokeColorRGB(r, g, b)
    c.setLineWidth(0.7)
    c.setDash([BLEED_DASH_MM[0] * RL_MM, BLEED_DASH_MM[1] * RL_MM])
    for lp in doc["layers"]["bleed"]:
        p = c.beginPath()
        pts = lp["points"]
        p.moveTo(*P(*pts[0]))
        for q in pts[1:]:
            p.lineTo(*P(*q))
        p.close()
        c.drawPath(p, stroke=1, fill=0)
    c.restoreState()

    # fold
    c.saveState()
    r, g, b = _hex_rgb(FOLD_COLOR)
    c.setStrokeColorRGB(r, g, b)
    c.setLineWidth(0.7)
    c.setDash([FOLD_DASH_MM[0] * RL_MM, FOLD_DASH_MM[1] * RL_MM])
    for lp in doc["layers"]["fold"]:
        p = c.beginPath()
        pts = lp["points"]
        p.moveTo(*P(*pts[0]))
        for q in pts[1:]:
            p.lineTo(*P(*q))
        if lp.get("closed"):
            p.close()
        c.drawPath(p, stroke=1, fill=0)
    c.restoreState()

    # perforation / tear strip
    perf_lines = doc["layers"].get("perf", [])
    if perf_lines:
        c.saveState()
        r, g, b = _hex_rgb(PERF_COLOR)
        c.setStrokeColorRGB(r, g, b)
        c.setLineWidth(0.7)
        c.setDash([PERF_DASH_MM[0] * RL_MM, PERF_DASH_MM[1] * RL_MM])
        for lp in perf_lines:
            p = c.beginPath()
            pts = lp["points"]
            p.moveTo(*P(*pts[0]))
            for q in pts[1:]:
                p.lineTo(*P(*q))
            c.drawPath(p, stroke=1, fill=0)
        c.restoreState()

    # cut
    c.saveState()
    r, g, b = _hex_rgb(CUT_COLOR)
    c.setStrokeColorRGB(r, g, b)
    c.setLineWidth(0.85)
    c.setLineJoin(1)
    c.setLineCap(1)
    for lp in doc["layers"]["cut"] + doc["layers"].get("holes", []):
        p = c.beginPath()
        pts = lp["points"]
        p.moveTo(*P(*pts[0]))
        for q in pts[1:]:
            p.lineTo(*P(*q))
        if lp.get("closed", True):
            p.close()
        c.drawPath(p, stroke=1, fill=0)
    c.restoreState()

    # annotations
    c.saveState()
    r, g, b = _hex_rgb(ANN_COLOR)
    c.setFillColorRGB(r, g, b)
    c.setStrokeColorRGB(r, g, b)
    for a in doc["layers"]["annotations"]:
        if a["kind"] == "text" and not labels:
            continue
        if a["kind"] == "title":
            continue  # Phase 4: title is drawn once inside the NOTES block below
        if a["kind"] == "text":
            size = a.get("size", 3.0)
            c.setFont("Helvetica-Bold", max(4.0, size * 0.82 * RL_MM))
            px, py = P(a["x"], a["y"])
            c.drawCentredString(px, py, a["text"])
            if a.get("sub"):
                c.setFont("Helvetica", max(3.5, size * 0.6 * RL_MM))
                px2, py2 = P(a["x"], a["y"] + size * 0.9)
                c.drawCentredString(px2, py2, a["sub"])
        elif a["kind"] == "glue_label":
            c.setFillColorRGB(0.71, 0.33, 0.04)
            c.setFont("Helvetica-Bold", max(4.2, a.get("size", 2.2) * 0.82 * RL_MM))
            px, py = P(a["x"], a["y"])
            if a.get("rotate"):
                c.saveState()
                c.translate(px, py)
                c.rotate(-float(a["rotate"]))
                c.drawCentredString(0, 0, a["text"])
                c.restoreState()
            else:
                c.drawCentredString(px, py, a["text"])
            c.setFillColorRGB(r, g, b)
        elif a["kind"] == "film_label":
            if not labels:
                continue
            size = a.get("size", 2.4)
            fr, fg, fb = _hex_rgb(FILM_COLOR)
            c.setFillColorRGB(fr, fg, fb)
            c.setFont("Helvetica-Bold", max(3.6, size * 0.82 * RL_MM))
            px, py = P(a["x"], a["y"])
            c.drawCentredString(px, py, a["text"])
            if a.get("sub"):
                c.setFont("Helvetica", max(3.0, size * 0.6 * RL_MM))
                px2, py2 = P(a["x"], a["y"] + size * 0.95)
                c.drawCentredString(px2, py2, a["sub"])
            c.setFillColorRGB(r, g, b)
        elif a["kind"] == "dim":
            c.setLineWidth(0.5)
            px1, py1 = P(a["x1"], a["y1"])
            px2, py2 = P(a["x2"], a["y2"])
            c.line(px1, py1, px2, py2)
            if a.get("vertical"):
                for yy in (py1, py2):
                    c.line(px1 - 1.5 * RL_MM, yy, px1 + 1.5 * RL_MM, yy)
                c.saveState()
                c.setFont("Helvetica", 7.0)
                c.translate(px1, (py1 + py2) / 2.0)
                c.rotate(90)
                c.drawCentredString(0, 1.0, a["text"])
                c.restoreState()
            else:
                for xx in (px1, px2):
                    c.line(xx, py1 - 1.5 * RL_MM, xx, py1 + 1.5 * RL_MM)
                c.setFont("Helvetica", 7.0)
                c.drawCentredString((px1 + px2) / 2.0, py1 - 2.8 * RL_MM - 2, a["text"])
    c.restoreState()

    # ---- Phase 4 §6: SAFE boundary, GRAIN arrow, NOTES block (tolerance / view / grain / size)
    safe_lps = safe_loops(doc)
    if safe_lps:
        try:
            c.saveState()
            r, g, b = _hex_rgb(SAFE_COLOR)
            c.setStrokeColorRGB(r, g, b)
            c.setLineWidth(0.55)
            c.setDash([0.8 * RL_MM, 1.2 * RL_MM])
            for lp in safe_lps:
                p = c.beginPath()
                pts = lp["points"]
                p.moveTo(*P(*pts[0]))
                for q in pts[1:]:
                    p.lineTo(*P(*q))
                p.close()
                c.drawPath(p, stroke=1, fill=0)
            c.restoreState()
        except Exception:
            pass
    try:
        ga = grain_arrow(doc)
        if ga:
            c.saveState()
            r, g, b = _hex_rgb(GRAIN_COLOR)
            c.setStrokeColorRGB(r, g, b)
            c.setFillColorRGB(r, g, b)
            c.setLineWidth(0.7)
            c.setLineCap(1)
            for (ax, ay), (bx, by) in ga["lines"]:
                c.line(*P(ax, ay), *P(bx, by))
            c.setFont("Helvetica-Bold", 5.4)
            lx, ly = P(ga["x"], (ga["y1"] + ga["y2"]) / 2.0)
            c.saveState()
            c.translate(lx, ly)
            c.rotate(90)
            c.drawCentredString(0, 1.2, ga["label"])
            c.restoreState()
            c.restoreState()
    except Exception:
        pass
    try:
        n_fs, n_lines = notes_layout(doc)
        if n_lines:
            c.saveState()
            r, g, b = _hex_rgb(NOTES_COLOR)
            c.setFillColorRGB(r, g, b)
            sh = doc["sheet"]
            nx, ny = P(sh["minx"], sh["miny"] - sh["margin"] + 1.0)
            fs_pt = max(1.4, n_fs * RL_MM * 0.86)
            step_pt = max(fs_pt * 1.05, n_fs * 1.18 * RL_MM)
            c.setFont("Helvetica", fs_pt)
            for i, ln in enumerate(n_lines):
                c.drawString(nx, ny - fs_pt - i * step_pt, ln)
            c.restoreState()
    except Exception:
        pass

    legend = glue_legend_text(doc)
    if legend:
        try:
            c.saveState()
            c.setFillColorRGB(0.71, 0.33, 0.04)
            c.setFont("Helvetica", 6.4)
            lx, ly = P(doc["sheet"]["minx"], doc["sheet"]["maxy"] + doc["sheet"]["margin"] - 1.6)
            c.drawString(lx, ly, legend)
            c.restoreState()
        except Exception:
            pass
    # 2026-12-26 (#13070): 10 × 10 mm print-scale check square (bottom-right margin, true 1:1)
    try:
        sc = scale_check_square(doc)
        if sc:
            c.saveState()
            r, g, b = _hex_rgb(NOTES_COLOR)
            c.setStrokeColorRGB(r, g, b)
            c.setFillColorRGB(r, g, b)
            c.setLineWidth(0.6)
            bx, by = P(sc["x"], sc["y"] + sc["side"])
            c.rect(bx, by, sc["side"] * RL_MM, sc["side"] * RL_MM, stroke=1, fill=0)
            c.setFont("Helvetica", 6.0)
            lx, ly = P(sc["label_x"], sc["label_y"])
            c.drawRightString(lx, ly, sc["label"].replace("x", "×", 1))
            c.restoreState()
    except Exception:
        pass

    # ---- insert / divider section (cuts, interlocking slots, folds, labels)
    ins = doc.get("insert") or {}
    if ins.get("active"):
        c.saveState()
        r, g, b = _hex_rgb(CUT_COLOR)
        c.setStrokeColorRGB(r, g, b)
        c.setLineWidth(0.85)
        c.setLineJoin(1)
        c.setLineCap(1)
        for lp in ins.get("cut", []) + ins.get("holes", []):
            p = c.beginPath()
            pts = lp["points"]
            p.moveTo(*P(*pts[0]))
            for q in pts[1:]:
                p.lineTo(*P(*q))
            p.close()
            c.drawPath(p, stroke=1, fill=0)
        c.restoreState()
        if ins.get("slots"):
            c.saveState()
            r, g, b = _hex_rgb(SLOT_COLOR)
            c.setStrokeColorRGB(r, g, b)
            c.setLineWidth(0.8)
            c.setLineJoin(1)
            for lp in ins["slots"]:
                p = c.beginPath()
                pts = lp["points"]
                p.moveTo(*P(*pts[0]))
                for q in pts[1:]:
                    p.lineTo(*P(*q))
                c.drawPath(p, stroke=1, fill=0)
            c.restoreState()
        if ins.get("fold"):
            c.saveState()
            r, g, b = _hex_rgb(FOLD_COLOR)
            c.setStrokeColorRGB(r, g, b)
            c.setLineWidth(0.7)
            c.setDash([FOLD_DASH_MM[0] * RL_MM, FOLD_DASH_MM[1] * RL_MM])
            for lp in ins["fold"]:
                p = c.beginPath()
                pts = lp["points"]
                p.moveTo(*P(*pts[0]))
                for q in pts[1:]:
                    p.lineTo(*P(*q))
                c.drawPath(p, stroke=1, fill=0)
            c.restoreState()
        c.saveState()
        r, g, b = _hex_rgb(ANN_COLOR)
        c.setFillColorRGB(r, g, b)
        for a in ins.get("annotations", []):
            if a["kind"] == "section":
                c.setFont("Helvetica-Bold", 8.0)
                c.drawString(*P(a["x"], a["y"]), a["text"])
                if a.get("sub"):
                    c.setFont("Helvetica", 6.2)
                    c.drawString(*P(a["x"], a["y"] + 3.4), a["sub"])
            else:
                size = a.get("size", 2.6)
                c.setFont("Helvetica-Bold" if a["kind"] == "part" else "Helvetica", max(4.2, size * 0.82 * RL_MM))
                c.drawCentredString(*P(a["x"], a["y"]), a["text"])
                if a.get("sub"):
                    c.setFont("Helvetica", max(3.6, size * 0.6 * RL_MM))
                    c.drawCentredString(*P(a["x"], a["y"] + size * 0.95), a["sub"])
        c.restoreState()


def _pdf_spec_page(c, doc, extra_rows=None, extra_note=None):
    """Page 2: dimensions & spec sheet (A4 portrait)."""
    A4W, A4H = 210 * RL_MM, 297 * RL_MM
    c.setPageSize((A4W, A4H))
    c.setFillColorRGB(0.12, 0.16, 0.2)
    c.setFont("Helvetica-Bold", 16)
    c.drawString(18 * RL_MM, A4H - 24 * RL_MM, "ParcelDie — Dieline specification sheet")
    c.setFont("Helvetica", 9)
    c.drawString(18 * RL_MM, A4H - 31 * RL_MM, "Generated by ParcelDie · one-time pass export · commercial use allowed")
    rows = [
        ("Structure", "%s (%s)" % (doc["name"], doc["code"])),
        ("Board", "%s · t = %.2f mm" % (doc.get("board", {}).get("label") or "custom", doc["params"]["t"])),
        ("Dimension mode", doc["params"]["mode"] + " (input unit: %s)" % doc["params"]["units"]),
        ("Inside L × W × H", "%.1f × %.1f × %.1f mm" % (doc["dims"]["inner"]["L"], doc["dims"]["inner"]["W"], doc["dims"]["inner"]["H"])),
        ("Crease-to-crease", "%.1f × %.1f × %.1f mm" % (doc["dims"]["mfg"]["L"], doc["dims"]["mfg"]["W"], doc["dims"]["mfg"]["H"])),
        ("Outside L × W × H", "%.1f × %.1f × %.1f mm" % (doc["dims"]["outer"]["L"], doc["dims"]["outer"]["W"], doc["dims"]["outer"]["H"])),
        ("Flat sheet (cut extent)", "%.1f × %.1f mm" % (doc["sheet"]["w"], doc["sheet"]["h"])),
        ("Sheet size (blank + 2 × bleed)", "%.1f × %.1f mm (blank %.1f × %.1f mm + %.1f mm bleed each side)" % (
            doc["sheet"].get("sheet_w", doc["sheet"]["w"]), doc["sheet"].get("sheet_h", doc["sheet"]["h"]),
            doc["sheet"]["w"], doc["sheet"]["h"], doc["params"]["bleed"])),
        ("Print page (with margin)", "%.1f × %.1f mm (margin %.1f mm)" % (doc["sheet"]["page_w"], doc["sheet"]["page_h"], doc["sheet"]["margin"])),
        ("Bleed", "%.1f mm" % doc["params"]["bleed"]),
        ("TrimBox / BleedBox", "%.1f × %.1f mm / %.1f × %.1f mm" % (
            doc["sheet"]["w"], doc["sheet"]["h"],
            doc["sheet"].get("sheet_w", doc["sheet"]["w"]), doc["sheet"].get("sheet_h", doc["sheet"]["h"]))),
        ("Cut line length", "%.1f mm" % doc["stats"]["cut_length"]),
        ("Crease line length", "%.1f mm" % doc["stats"]["fold_length"]),
        ("Board area (net)", "%.4f m² · %.1f sq in" % (doc["stats"]["net_area_m2"], doc["stats"]["net_area_sqin"])),
        ("Blank bounding area", "%.4f m²" % doc["stats"]["blank_area_m2"]),
        ("Panels / parts", "%d panels · %d part(s)" % (doc["stats"]["face_count"], doc["stats"]["parts"])),
        ("Options", ", ".join("%s=%s" % (k, v) for k, v in (doc.get("options") or {}).items()) or "default"),
        ("Signature", doc["signature"]),
    ]
    ch = (doc.get("options") or {}).get("carry_handle") or "none"
    hm = (doc.get("options") or {}).get("handle_mount") or "slot"
    hcut = (doc.get("cutouts") or {}).get("handle") or {}
    if ch != "none":
        ch_label = {"white": "White", "black": "Black", "clear": "Clear"}.get(ch, ch.title())
        if hcut.get("mount_style") == "pin_slots":
            rows.append(("Plastic carry handle", "%s snap-in carry handle in the 3D mockup — its two feet snap into the inner-lid pin slots and the strap rises straight up through the outer-lid euro dog-bone cutout (handle piece not cut)" % ch_label))
        elif hm == "dual_lock" and hcut.get("pair") == "vertical":
            rows.append(("Plastic carry handle", "%s snap-in carry handle in the 3D mockup — seats into the top-and-bottom lock pair (lid slot + front-wall lock hole; handle piece not cut)" % ch_label))
        elif hm == "dual_lock":
            rows.append(("Plastic carry handle", "%s snap-in carry handle in the 3D mockup — seats into the two 2-hole lock cutouts (handle piece not cut; use the holes as drawn)" % ch_label))
        else:
            rows.append(("Plastic carry handle", "%s snap-in carry handle in the 3D mockup — mounts through the top slot cutout (handle piece not cut; use the slot as drawn)" % ch_label))
    if hcut.get("mount_style") == "pin_slots":
        rows.append(("Handle mount", "2-pin-slot snap-in: two %.1f × %.1f mm vertical pin slots on the inner lid, %.1f mm centres + %.1f × %.1f mm euro dog-bone exit cutout on the outer lid" % (
            hcut.get("slot_w", 0.0), hcut.get("slot_h", 0.0), hcut.get("slot_span", 0.0),
            hcut.get("w", 0.0), hcut.get("h", 0.0))))
    if hm == "dual_lock" and hcut and hcut.get("mount_style") != "pin_slots":
        if hcut.get("pair") == "vertical":
            rows.append(("Handle mount", "2-hole snap-in lock — top-and-bottom pair: %.1f × %.1f mm dog-bone slot on the lid + %.1f × %.1f mm lock hole directly below on the front wall" % (
                hcut.get("hole_w", 0.0), hcut.get("hole_h", 0.0), hcut.get("hole2_w", 0.0), hcut.get("hole2_h", 0.0))))
        else:
            rows.append(("Handle mount", "2-hole snap-in lock — two %.1f × %.1f mm lock holes, %.1f mm centre span" % (
                hcut.get("hole_w", 0.0), hcut.get("hole_h", 0.0), float(hcut.get("span", 0.0)) * 2.0)))
    ins = doc.get("insert") or {}
    if ins.get("active"):
        sm = ins.get("summary") or {}
        cells = sm.get("cells") or {}
        rows.append(("Insert / divider", "%s · cell %.1f × %.1f mm · board %.1f mm" % (
            sm.get("label", ins.get("mode", "insert")), cells.get("L", 0.0), cells.get("W", 0.0),
            (ins.get("params") or {}).get("t", 0.0))))
        rows.append(("Insert parts", "%d part(s) · %d slot(s) · %d cavity(ies) · net %.4f m²" % (
            (ins.get("stats") or {}).get("part_count", 0), (ins.get("stats") or {}).get("slot_count", 0),
            (ins.get("stats") or {}).get("cavity_count", 0), (ins.get("stats") or {}).get("net_area_m2", 0.0))))
    if extra_rows:
        rows.extend(extra_rows)
    y = A4H - 44 * RL_MM
    c.setFont("Helvetica", 9.5)
    from reportlab.pdfbase import pdfmetrics
    for k, v in rows:
        # wrap long values (e.g. many structure options) so nothing runs off the A4 page
        text = str(v)
        lines = []
        cur = ""
        for word in text.split(" "):
            cand = (cur + " " + word).strip()
            try:
                fits = pdfmetrics.stringWidth(cand, "Helvetica", 9.5) <= 121 * RL_MM
            except Exception:
                fits = len(cand) <= 84
            if not fits and cur:
                lines.append(cur)
                cur = word
            else:
                cur = cand
        if cur:
            lines.append(cur)
        if not lines:
            lines = [""]
        c.setFont("Helvetica-Bold", 9.5)
        c.drawString(18 * RL_MM, y, k)
        c.setFont("Helvetica", 9.5)
        for li, line in enumerate(lines):
            c.drawString(70 * RL_MM, y - li * 4.6 * RL_MM, line)
        y -= 4.6 * RL_MM * (len(lines) - 1)
        c.setStrokeColorRGB(0.85, 0.85, 0.82)
        c.setLineWidth(0.4)
        c.line(18 * RL_MM, y - 2.2 * RL_MM, 192 * RL_MM, y - 2.2 * RL_MM)
        y -= 7.0 * RL_MM

    if extra_note:
        y -= 3.0 * RL_MM
        c.setFont("Helvetica-Bold", 9.6)
        c.setFillColorRGB(0.12, 0.16, 0.2)
        c.drawString(18 * RL_MM, y, extra_note)
        y -= 6.0 * RL_MM
    else:
        y -= 4 * RL_MM
    c.setFont("Helvetica-Bold", 11)
    c.drawString(18 * RL_MM, y, "Layers / line key (unified table — SVG / PDF / AI / DXF)")
    y -= 5.8 * RL_MM
    from reportlab.pdfbase import pdfmetrics as _pm
    for name, col, label in LAYER_LEGEND:
        r, g, b = _hex_rgb(col)
        c.setStrokeColorRGB(r, g, b)
        c.setLineWidth(1.1)
        if name in ("CREASE", "PERF"):
            c.setDash([2.2 * RL_MM, 1.2 * RL_MM])
        elif name == "BLEED":
            c.setDash([0.9 * RL_MM, 1.2 * RL_MM])
        elif name == "SAFE":
            c.setDash([0.6 * RL_MM, 0.9 * RL_MM])
        else:
            c.setDash([])
        c.line(18 * RL_MM, y + 1.0 * RL_MM, 28 * RL_MM, y + 1.0 * RL_MM)
        c.setDash([])
        c.setFillColorRGB(0.12, 0.16, 0.2)
        c.setFont("Helvetica-Bold", 7.6)
        c.drawString(31 * RL_MM, y, name)
        c.setFont("Helvetica", 7.6)
        c.drawString(52 * RL_MM, y, "— " + label)
        y -= 4.4 * RL_MM

    y -= 2.4 * RL_MM
    c.setFillColorRGB(0.12, 0.16, 0.2)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(18 * RL_MM, y, "NOTES (printed in the NOTES layer of the drawing)")
    y -= 5.0 * RL_MM
    c.setFont("Helvetica", 7.4)
    import textwrap as _tw
    for ln in doc_notes(doc):
        for part in (_tw.wrap(ln, 128) or [""]):
            c.drawString(18 * RL_MM, y, part)
            y -= 4.0 * RL_MM

    y -= 2.2 * RL_MM
    c.setFillColorRGB(0.12, 0.16, 0.2)
    c.setFont("Helvetica-Bold", 10.5)
    c.drawString(18 * RL_MM, y, "Before you cut")
    y -= 5.2 * RL_MM
    c.setFont("Helvetica", 7.8)
    lines = [
        "1. Print / open at 100% scale. Measure the 10 × 10 mm SCALE CHECK square (bottom-right of page 1) with a ruler — it must be exactly 10 mm.",
        "2. Cut a physical white dummy on the production board and test-fold it with the real product.",
        "3. Flute compression, caliper and grain direction vary by mill — confirm with your printer.",
        "4. Mass production: ask the die maker to confirm knife height (cut) and crease rule height. Snap-lock / auto-lock bottoms: sample-fold first.",
        DISCLAIMER,
    ]
    for ln in lines:
        for part in (_tw.wrap(ln, 118) or [""]):
            c.drawString(18 * RL_MM, y, part)
            y -= 4.6 * RL_MM
        y -= 0.8 * RL_MM
    c.showPage()


def _inject_boxes(pdf_bytes, doc):
    """Phase 4 §6.3: set TrimBox (= cut bbox) and BleedBox (= blank + bleed) on page 1."""
    sh = doc["sheet"]
    tb, bb = sh.get("trim_box"), sh.get("bleed_box")
    if not tb or not bb:
        return pdf_bytes
    ph_pt = sh["page_h"] * RL_MM

    def _rect(box):
        x0, y0, x1, y1 = box  # sheet coords (mm, y down from the page top)
        return "[%.3f %.3f %.3f %.3f]" % (x0 * RL_MM, ph_pt - y1 * RL_MM, x1 * RL_MM, ph_pt - y0 * RL_MM)

    trim = _rect(tb).encode("ascii")
    bleed = _rect(bb).encode("ascii")
    m = re.search(rb"/MediaBox\s*\[[^\]]*\]", pdf_bytes)
    if not m:
        return pdf_bytes
    ins = m.group(0) + b" /TrimBox " + trim + b" /BleedBox " + bleed
    return pdf_bytes[:m.start()] + ins + pdf_bytes[m.end():]


def to_pdf(doc, barcodes=None) -> bytes:
    x, y, pw, ph = _tx(doc)
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(pw * RL_MM, ph * RL_MM), pageCompression=0)
    c.setTitle("%s (%s) — ParcelDie 1:1 dieline" % (doc["name"], doc["code"]))
    c.setAuthor("ParcelDie")
    c.setSubject("True-scale vector dieline, mm, %.1f × %.1f mm page" % (pw, ph))
    c.setCreator("ParcelDie export engine")
    c.setKeywords("dieline,%s,%s" % (doc["structure"], doc["signature"]))
    _pdf_draw_geometry(c, doc)
    _pdf_draw_barcodes(c, doc, barcodes)
    c.showPage()
    _pdf_spec_page(c, doc)
    c.save()
    return _inject_boxes(buf.getvalue(), doc)


def to_ai(doc, barcodes=None) -> bytes:
    """Illustrator-compatible PDF (.ai) — one 1:1 mm vector page, no raster.

    Modern Adobe Illustrator opens PDF-based .ai files directly, so this is a genuine
    PDF with an .ai extension: the same CUT (red solid), CREASE (blue dashed), PERF
    (purple dashed) and BLEED (green dotted) vector strokes as the paid PDF, on a page
    sized to the flat sheet + margin at 1:1 mm. It is honestly an *Illustrator-compatible
    PDF (.ai)*, not a proprietary native Illustrator CS/CC binary.
    """
    x, y, pw, ph = _tx(doc)
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(pw * RL_MM, ph * RL_MM), pageCompression=0)
    c.setTitle("%s (%s) — ParcelDie 1:1 dieline (Illustrator-compatible PDF)" % (doc["name"], doc["code"]))
    c.setAuthor("ParcelDie")
    c.setSubject("Illustrator-compatible PDF (.ai), true-scale vector dieline, mm, %.1f × %.1f mm page" % (pw, ph))
    c.setCreator("ParcelDie export engine")
    c.setKeywords("dieline,%s,%s,ai,illustrator-compatible pdf" % (doc["structure"], doc["signature"]))
    _pdf_draw_geometry(c, doc)
    _pdf_draw_barcodes(c, doc, barcodes)
    # Honest format note in the bottom margin, only when it fits beside the title line.
    try:
        from reportlab.pdfbase import pdfmetrics
        title_txt = ""
        for a in doc["layers"]["annotations"]:
            if a["kind"] == "title":
                title_txt = a["text"]
                break
        note = "Illustrator-compatible PDF (.ai) · 1:1 mm vector · unified layers"
        tw = pdfmetrics.stringWidth(title_txt, "Helvetica-Bold", 7.5) if title_txt else 0.0
        nw = pdfmetrics.stringWidth(note, "Helvetica", 6.0)
        if tw + nw + 60 * RL_MM <= pw * RL_MM:
            c.saveState()
            c.setFillColorRGB(0.39, 0.45, 0.55)
            c.setFont("Helvetica", 6.0)
            c.drawRightString(pw * RL_MM - 54 * RL_MM, 4 * RL_MM, note)
            c.restoreState()
    except Exception:
        pass
    c.showPage()
    c.save()
    return _inject_boxes(buf.getvalue(), doc)


# --------------------------------------------------------------------------- DXF (R12 ASCII)


def _dxf_pair(code, value):
    return "%s\n%s\n" % (str(code), value)


def to_dxf(doc) -> bytes:
    x, y, pw, ph = _tx(doc)
    out = []
    out.append(_dxf_pair(999, "ParcelDie dieline — %s (%s) — units: mm — 1:1" % (doc["name"], doc["code"])))
    # HEADER
    out.append("0\nSECTION\n2\nHEADER\n")
    out.append(_dxf_pair(9, "$ACADVER") + _dxf_pair(1, "AC1009"))
    out.append(_dxf_pair(9, "$INSUNITS") + _dxf_pair(70, 4))
    out.append(_dxf_pair(9, "$MEASUREMENT") + _dxf_pair(70, 1))
    out.append(_dxf_pair(9, "$EXTMIN") + _dxf_pair(10, _fmt(0, 3)) + _dxf_pair(20, _fmt(0, 3)) + _dxf_pair(30, "0"))
    out.append(_dxf_pair(9, "$EXTMAX") + _dxf_pair(10, _fmt(pw, 3)) + _dxf_pair(20, _fmt(ph, 3)) + _dxf_pair(30, "0"))
    out.append(_dxf_pair(9, "$LIMMIN") + _dxf_pair(10, "0") + _dxf_pair(20, "0"))
    out.append(_dxf_pair(9, "$LIMMAX") + _dxf_pair(10, _fmt(pw, 3)) + _dxf_pair(20, _fmt(ph, 3)))
    out.append("0\nENDSEC\n")
    # TABLES: LTYPE + LAYER
    out.append("0\nSECTION\n2\nTABLES\n")
    out.append("0\nTABLE\n2\nLTYPE\n70\n4\n")
    for name, desc, pattern in (("CONTINUOUS", "Solid line", []), ("DASHED", "Crease __ __ __", [4.0, -2.0]), ("DOTTED", "Bleed . . . .", [1.0, -1.5]), ("PERFO", "Perforation ___ ___", [4.0, -1.5])):
        out.append("0\nLTYPE\n2\n%s\n70\n0\n3\n%s\n72\n65\n73\n%d\n40\n%s\n" % (
            name, desc, len(pattern), _fmt(abs(pattern[0]) if pattern else 0.0, 2)))
        for p in pattern:
            out.append(_dxf_pair(49, _fmt(p, 2)))
        out.append(_dxf_pair(73, 0))
    out.append("0\nENDTAB\n")
    ins_dxf = doc.get("insert") or {}
    # Phase 4 §6.1 — unified layer table (same names as SVG / PDF / AI)
    dxf_layers = [("CUT", 1, "CONTINUOUS"), ("CREASE", 5, "DASHED"), ("BLEED", 3, "DOTTED"),
                  ("SAFE", 9, "DASHED"), ("PERF", 6, "PERFO"), ("DIMENSIONS", 8, "CONTINUOUS"),
                  ("NOTES", 7, "CONTINUOUS"), ("GRAIN", 4, "CONTINUOUS")]
    if glue_faces(doc):
        # GLUE is an informative annotation layer: hatch reads as bond area, never a cut contour
        dxf_layers += [("GLUE", 30, "DASHED")]
    if film_patches(doc):
        # FILM is an informative annotation layer (PET window film guide), never a cut contour
        dxf_layers += [("FILM", 4, "DASHED")]
    if ins_dxf.get("active"):
        dxf_layers += [("INSERT_CUT", 1, "CONTINUOUS"), ("INSERT_SLOT", 30, "CONTINUOUS"),
                       ("INSERT_FOLD", 5, "DASHED")]
    out.append("0\nTABLE\n2\nLAYER\n70\n%d\n" % len(dxf_layers))
    for name, color, ltype in dxf_layers:
        out.append("0\nLAYER\n2\n%s\n70\n0\n62\n%d\n6\n%s\n" % (name, color, ltype))
    out.append("0\nENDTAB\n")
    out.append("0\nTABLE\n2\nSTYLE\n70\n1\n0\nSTYLE\n2\nSTANDARD\n70\n0\n40\n0\n41\n1\n50\n0\n71\n0\n42\n2.5\n3\ntxt\n4\n\n0\nENDTAB\n")
    out.append("0\nENDSEC\n")
    out.append("0\nSECTION\n2\nBLOCKS\n0\nENDSEC\n")
    # ENTITIES
    out.append("0\nSECTION\n2\nENTITIES\n")
    n = 0

    def seg(layer, ax, ay, bx, by):
        nonlocal n
        out.append("0\nLINE\n8\n%s\n10\n%s\n20\n%s\n30\n0\n11\n%s\n21\n%s\n31\n0\n" % (
            layer, _fmt(ax, 3), _fmt(ay, 3), _fmt(bx, 3), _fmt(by, 3)))
        n += 1

    def dx(px):
        return x(px)

    def dy(py):
        return ph - y(py)

    for lp in doc["layers"]["bleed"]:
        pts = lp["points"]
        for i in range(len(pts)):
            a = pts[i]; b = pts[(i + 1) % len(pts)]
            seg("BLEED", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))
    for lp in doc["layers"]["fold"]:
        pts = lp["points"]
        rng = range(len(pts) - 1) if not lp.get("closed") else range(len(pts))
        for i in rng:
            a = pts[i]; b = pts[(i + 1) % len(pts)]
            seg("CREASE", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))
    for lp in safe_loops(doc):
        pts = lp["points"]
        for i in range(len(pts)):
            a = pts[i]; b = pts[(i + 1) % len(pts)]
            seg("SAFE", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))
    gdxf = grain_arrow(doc)
    if gdxf:
        for (ax, ay), (bx, by) in gdxf["lines"]:
            seg("GRAIN", dx(ax), dy(ay), dx(bx), dy(by))
    for lp in doc["layers"].get("perf", []):
        pts = lp["points"]
        for i in range(len(pts) - 1):
            a = pts[i]; b = pts[i + 1]
            seg("PERF", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))
    for lp in doc["layers"]["cut"] + doc["layers"].get("holes", []):
        pts = lp["points"]
        rng_cl = range(len(pts)) if lp.get("closed", True) else range(len(pts) - 1)
        for i in rng_cl:
            a = pts[i]; b = pts[(i + 1) % len(pts)]
            seg("CUT", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))
    for gf in glue_faces(doc):
        pts = gf["points"]
        if len(pts) < 3:
            continue
        # dashed bond-area boundary on its own GLUE layer (kept off CUT/FOLD)
        for i in range(len(pts)):
            a = pts[i]; b = pts[(i + 1) % len(pts)]
            seg("GLUE", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))
        for (ax, ay), (bx, by) in hatch_segments(pts, 3.2, 45.0):
            seg("GLUE", dx(ax), dy(ay), dx(bx), dy(by))
    for fp in film_patches(doc):
        pts = fp["points"]
        if len(pts) < 3:
            continue
        for i in range(len(pts)):
            a = pts[i]; b = pts[(i + 1) % len(pts)]
            seg("FILM", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))
    if ins_dxf.get("active"):
        for lp in ins_dxf.get("cut", []) + ins_dxf.get("holes", []):
            pts = lp["points"]
            for i in range(len(pts)):
                a = pts[i]; b = pts[(i + 1) % len(pts)]
                seg("INSERT_CUT", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))
        for lp in ins_dxf.get("slots", []):
            pts = lp["points"]
            for i in range(len(pts) - 1):
                a = pts[i]; b = pts[i + 1]
                seg("INSERT_SLOT", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))
        for lp in ins_dxf.get("fold", []):
            pts = lp["points"]
            for i in range(len(pts) - 1):
                a = pts[i]; b = pts[i + 1]
                seg("INSERT_FOLD", dx(a[0]), dy(a[1]), dx(b[0]), dy(b[1]))

    _dxf_map = (("±", "+/-"), ("×", "x"), ("·", "-"), ("—", "-"), ("–", "-"), ("↕", "V"), ("↔", "H"),
                ("°", " deg"), ("²", "2"), ("³", "3"))

    def _dxf_clean(s):
        s = str(s).replace("\n", " ")
        for a, b in _dxf_map:
            s = s.replace(a, b)
        return s

    def text(tx, ty, height, s, layer="DIMENSIONS", rot=0):
        nonlocal n
        out.append("0\nTEXT\n8\n%s\n10\n%s\n20\n%s\n30\n0\n40\n%s\n1\n%s\n50\n%s\n7\nSTANDARD\n" % (
            layer, _fmt(tx, 2), _fmt(ty, 2), _fmt(height, 2), _dxf_clean(s), _fmt(rot, 1)))
        n += 1

    for a in doc["layers"]["annotations"]:
        if a["kind"] == "title":
            continue  # title is carried by the NOTES layer block below
        elif a["kind"] == "text":
            text(dx(a["x"]) - 1.5, dy(a["y"]), max(1.8, a.get("size", 3.0) * 0.8), a["text"])
            if a.get("sub"):
                text(dx(a["x"]) - 1.5, dy(a["y"] + a.get("size", 3.0) * 0.9), 1.6, a["sub"])
        elif a["kind"] == "glue_label":
            text(dx(a["x"]) - (0.0 if a.get("rotate") else 2.5), dy(a["y"]), max(1.4, a.get("size", 2.2) * 0.75), "GLUE",
                 rot=(-float(a["rotate"]) if a.get("rotate") else 0))
        elif a["kind"] == "film_label":
            text(dx(a["x"]) - 7.0, dy(a["y"]), max(1.4, a.get("size", 2.4) * 0.8), a["text"], layer="FILM")
            if a.get("sub"):
                text(dx(a["x"]) - 7.0, dy(a["y"] + a.get("size", 2.4) * 0.95), max(1.1, a.get("size", 2.4) * 0.6), a["sub"], layer="FILM")
        elif a["kind"] == "dim":
            seg("DIMENSIONS", dx(a["x1"]), dy(a["y1"]), dx(a["x2"]), dy(a["y2"]))
            text((dx(a["x1"]) + dx(a["x2"])) / 2.0 - 8, dy(a["y1"]) + 1.5, 2.2, a["text"])
    # GRAIN label
    if gdxf:
        text(dx(gdxf["x"]) - 1.0, dy((gdxf["y1"] + gdxf["y2"]) / 2.0), 1.8, gdxf["label"],
             layer="GRAIN", rot=90)
    # NOTES layer block: title + tolerance / view / grain / sheet size / version
    ndx_fs, ndx_lines = notes_layout(doc)
    sh_dxf = doc["sheet"]
    for i, ln in enumerate(ndx_lines):
        text(dx(sh_dxf["minx"]), dy(sh_dxf["miny"] - sh_dxf["margin"] + 1.0) - (i + 1) * ndx_fs * 1.18,
             max(1.2, ndx_fs), ln, layer="NOTES")
    if ins_dxf.get("active"):
        for a in ins_dxf.get("annotations", []):
            if a["kind"] == "section":
                text(dx(a["x"]), dy(a["y"]), 3.0, a["text"], layer="DIMENSIONS")
                if a.get("sub"):
                    text(dx(a["x"]), dy(a["y"] + 3.4), 1.9, a["sub"], layer="DIMENSIONS")
            else:
                text(dx(a["x"]) - 2.0, dy(a["y"]), max(1.6, a.get("size", 2.6) * 0.8), a["text"], layer="DIMENSIONS")
                if a.get("sub"):
                    text(dx(a["x"]) - 2.0, dy(a["y"] + a.get("size", 2.6) * 0.95), 1.5, a["sub"], layer="DIMENSIONS")
    out.append("0\nENDSEC\n")
    out.append("0\nEOF\n")
    return "".join(out).encode("ascii", "replace")


# --------------------------------------------------------------------------- watermarked PNG preview


_FONT_CANDIDATES = [
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "/System/Library/Fonts/Supplemental/Arial.ttf",
    "C:/Windows/Fonts/arial.ttf",
]


def _font(size):
    from PIL import ImageFont
    for path in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(path, int(size))
        except Exception:
            continue
    try:
        return ImageFont.load_default()
    except Exception:
        return None


def _dash_line(draw, pts, fill, width, dash=None):
    if not dash:
        draw.line(pts, fill=fill, width=width, joint="curve")
        return
    on, off = dash
    carry = 0.0
    drawing = True
    for i in range(len(pts) - 1):
        x1, y1 = pts[i]
        x2, y2 = pts[i + 1]
        seg_len = math.hypot(x2 - x1, y2 - y1)
        if seg_len < 1e-9:
            continue
        pos = 0.0
        while pos < seg_len:
            step = (on if drawing else off) - carry
            if pos + step >= seg_len:
                if drawing:
                    a = (x1 + (x2 - x1) * pos / seg_len, y1 + (y2 - y1) * pos / seg_len)
                    b = (x2, y2)
                    draw.line([a, b], fill=fill, width=width)
                carry += seg_len - pos
                break
            a = (x1 + (x2 - x1) * pos / seg_len, y1 + (y2 - y1) * pos / seg_len)
            e = pos + step
            b = (x1 + (x2 - x1) * e / seg_len, y1 + (y2 - y1) * e / seg_len)
            if drawing:
                draw.line([a, b], fill=fill, width=width)
            pos = e
            if drawing == (carry + 0 >= 0):
                pass
            drawing = not drawing
            carry = 0.0


def free_png_title(doc) -> str:
    """Title drawn on the free watermarked PNG: structure name + box L×W×H only.

    Shows the customer's chosen dimensions (Inside or Outside per the dimension mode) and
    nothing else — no flat-sheet size, cut/crease length, net/blank area, bleed value,
    board thickness (t=…), 1:1 scale or panel counts.
    """
    mode = (doc.get("params") or {}).get("mode", "inner")
    key = "outer" if mode == "outer" else "inner"
    d = doc["dims"][key]
    label = "Outside" if key == "outer" else "Inside"
    dims = "%s × %s × %s mm" % (_fmt(d["L"], 1), _fmt(d["W"], 1), _fmt(d["H"], 1))
    return "%s · %s — %s L × W × H · %s" % (doc["name"], doc["code"], label, dims)


def preview_annotations(doc):
    """Sanitised annotations for the free watermarked PNG.

    Keeps the structure title (rewritten to L×W×H only) and the panel names (no numbers);
    drops every per-panel size subtitle and every FLAT dimension line / arrow.
    """
    out = []
    for a in doc["layers"]["annotations"]:
        if a["kind"] == "title":
            out.append({"kind": "title", "x": a["x"], "y": a["y"], "text": free_png_title(doc)})
        elif a["kind"] == "text":
            out.append({"kind": "text", "x": a["x"], "y": a["y"], "text": a["text"],
                        "size": a.get("size", 3.0)})
        elif a["kind"] == "glue_label":
            # crisp GLUE marker only — no numbers, so the free PNG stays dimension-clean
            out.append({"kind": "glue_label", "x": a["x"], "y": a["y"], "text": "GLUE",
                        "size": a.get("size", 2.0), "rotate": a.get("rotate", 0)} if a.get("rotate") else
                       {"kind": "glue_label", "x": a["x"], "y": a["y"], "text": "GLUE", "size": a.get("size", 2.0)})
        elif a["kind"] == "film_label":
            # PET window film tag only — its w × h subtitle is dropped so the free PNG stays dimension-clean
            out.append({"kind": "film_label", "x": a["x"], "y": a["y"], "text": a["text"],
                        "size": a.get("size", 2.4)})
        # "dim" annotations (FLAT width / height lines, arrows and labels) are intentionally skipped
    return out


def to_preview_png(doc, max_px=1400) -> bytes:
    from PIL import Image, ImageDraw
    # Free preview: the box blank only. The insert section never appears on (or resizes) the free PNG.
    sh = doc["sheet"]
    m0 = sh["margin"]
    def x(px):
        return m0 + (px - sh["minx"])

    def y(py):
        return m0 + (py - sh["miny"])
    pw, ph = sh["page_w"], sh["page_h"]
    scale = min(max_px / pw, max_px / ph)
    W, H = max(200, int(pw * scale)), max(200, int(ph * scale))
    img = Image.new("RGB", (W, H), (255, 255, 255))
    d = ImageDraw.Draw(img)

    def P(px, py):
        return (x(px) * scale, y(py) * scale)

    # glue / adhesive areas: soft amber fill + faint 45° hatch (no dimensions added)
    for gf in glue_faces(doc):
        pts = [P(px, py) for px, py in gf["points"]]
        if len(pts) < 3:
            continue
        d.polygon(pts, fill=(252, 245, 231))
        for (ax, ay), (bx, by) in hatch_segments(gf["points"], 3.6, 45.0):
            d.line([P(ax, ay), P(bx, by)], fill=(226, 178, 118), width=1)
        d.line(pts + [pts[0]], fill=(200, 140, 70), width=1)

    # PET window film guide wash (non-cutting): drawn UNDER the fold / cut lines so the wing
    # cut-out and finger holes stay crisp; the dashed cyan outline comes back on top after cut.
    for fp in film_patches(doc):
        pts = [P(px, py) for px, py in fp["points"]]
        if len(pts) >= 3:
            d.polygon(pts, fill=(226, 243, 253))

    for lp in doc["layers"]["bleed"]:
        pts = [P(px, py) for px, py in lp["points"]]
        _dash_line(d, pts + [pts[0]], (16, 185, 129), 1, dash=(3, 4))
    for lp in doc["layers"]["fold"]:
        pts = [P(px, py) for px, py in lp["points"]]
        if lp.get("closed"):
            pts.append(pts[0])
        _dash_line(d, pts, (37, 99, 235), 1, dash=(7, 4))
    for lp in doc["layers"].get("perf", []):
        pts = [P(px, py) for px, py in lp["points"]]
        _dash_line(d, pts, (124, 58, 237), 2, dash=(9, 5))
    for lp in doc["layers"]["cut"] + doc["layers"].get("holes", []):
        pts = [P(px, py) for px, py in lp["points"]]
        if lp.get("closed", True):
            pts.append(pts[0])
        d.line(pts, fill=(225, 29, 72), width=2, joint="curve")
    # PET window film guide outline: dashed cyan rectangle on top of the cut lines
    for fp in film_patches(doc):
        pts = [P(px, py) for px, py in fp["points"]]
        if len(pts) < 3:
            continue
        _dash_line(d, pts + [pts[0]], (8, 145, 178), 2, dash=(5, 3))

    f_title = _font(max(10, min(18, W / 60)))
    f_small = _font(max(9, min(15, W / 80)))
    # Free PNG: only the structure title (L×W×H box dims) and plain panel names. No per-panel
    # sizes, no FLAT dimension lines/arrows, no board t / bleed / scale text.
    for a in preview_annotations(doc):
        if a["kind"] == "title":
            d.text(P(a["x"], a["y"] - 3.5), a["text"], fill=(51, 65, 85), font=f_title)
        elif a["kind"] == "text":
            f = _font(max(9, a.get("size", 3.0) * scale * 0.85))
            px, py = P(a["x"], a["y"])
            tw = d.textlength(a["text"], font=f) if f else 0
            d.text((px - tw / 2, py - 8), a["text"], fill=(71, 85, 105), font=f)
        elif a["kind"] == "glue_label":
            f = _font(max(7, a.get("size", 1.8) * scale * 0.85))
            if f:
                _rot = float(a.get("rotate") or 0.0)
                _th = math.radians(_rot)
                _gts = max(1.5, pw / 300.0)
                _gh = 0.72 * a.get("size", 2.0) * _gts * 0.82
                # glyph centre — the same point the live SVG preview centres on the tab
                _gcx = a["x"] + 0.5 * _gh * math.sin(_th)
                _gcy = a["y"] - 0.5 * _gh * math.cos(_th)
                px, py = P(_gcx, _gcy)
                _tb = f.getbbox(a["text"])
                _tw, _th3 = max(1, _tb[2] - _tb[0]), max(1, _tb[3] - _tb[1])
                _pad = 4
                _ti = Image.new("RGBA", (_tw + 2 * _pad, _th3 + 2 * _pad), (0, 0, 0, 0))
                ImageDraw.Draw(_ti).text((_pad - _tb[0], _pad - _tb[1]), a["text"], fill=(124, 45, 18), font=f)
                if abs(_rot) >= 1.0:
                    # SVG rotate(+a) turns clockwise -> PIL rotate(-a) (CCW positive)
                    _ti = _ti.rotate(-_rot, expand=True, resample=Image.BICUBIC)
                img.paste(_ti, (int(round(px - _ti.size[0] / 2)), int(round(py - _ti.size[1] / 2))), _ti)
        elif a["kind"] == "film_label":
            f = _font(max(7, a.get("size", 2.4) * scale * 0.82))
            px, py = P(a["x"], a["y"])
            tw = d.textlength(a["text"], font=f) if f else 0
            d.text((px - tw / 2, py - 8), a["text"], fill=(8, 145, 178), font=f)

    # ---- watermark: subtle diagonal repeated "PARCELDIE PREVIEW" + bottom banner
    wm = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    wd = ImageDraw.Draw(wm)
    f_wm = _font(max(14, min(30, W / 34)))
    text = PREVIEW_WATERMARK_TEXT
    wm_step_x = max(420, f_wm.size * 22) if hasattr(f_wm, "size") else 620
    wm_step_y = max(150, f_wm.size * 7) if hasattr(f_wm, "size") else 190
    for row in range(-1, int(H / wm_step_y) + 3):
        for col in range(-1, int(W / wm_step_x) + 3):
            x0 = col * wm_step_x + (row % 2) * (wm_step_x / 2)
            y0 = row * wm_step_y
            try:
                wd.text((x0, y0), text, fill=(15, 23, 42, PREVIEW_WATERMARK_ALPHA), font=f_wm)
            except Exception:
                pass
    try:
        wm = wm.rotate(-27, resample=Image.BICUBIC)
    except Exception:
        pass
    # crop centre back to size
    cx0 = (wm.width - W) // 2
    cy0 = (wm.height - H) // 2
    wm = wm.crop((cx0, cy0, cx0 + W, cy0 + H))
    img = Image.alpha_composite(img.convert("RGBA"), wm)
    # append the banner BELOW the drawing so the dieline is never covered
    banner_h = int(max(34, H * 0.055))
    full = Image.new("RGB", (W, H + banner_h), (255, 255, 255))
    full.paste(img.convert("RGB"), (0, 0))
    d = ImageDraw.Draw(full)
    d.rectangle([0, H, W, H + banner_h], fill=(31, 41, 55))
    msg = "FREE PREVIEW (watermarked, low-res) · Clean 1:1 SVG + PDF + DXF + AI (PDF) = $5 Launch Event pass · no subscription"
    f_b = _font(max(11, min(16, W / 70)))
    try:
        tw = d.textlength(msg, font=f_b)
        d.text(((W - tw) / 2, H + (banner_h - 16) / 2), msg, fill=(248, 250, 252), font=f_b)
    except Exception:
        pass
    stamp = "parceldie · watermarked preview"
    try:
        tw = d.textlength(stamp, font=f_small)
    except Exception:
        tw = 140
    d.rectangle([W - tw - 18, 0, W, 24], fill=(31, 41, 55))
    d.text((W - tw - 9, 5), stamp, fill=(248, 250, 252), font=f_small)
    buf = io.BytesIO()
    from PIL import PngImagePlugin
    png_meta = PngImagePlugin.PngInfo()
    png_meta.add_text("Watermark", PREVIEW_WATERMARK_TEXT)
    png_meta.add_text("Description", "PARCELDIE PREVIEW — free watermarked preview, not for production")
    full.save(buf, format="PNG", optimize=True, pnginfo=png_meta)
    return buf.getvalue()
