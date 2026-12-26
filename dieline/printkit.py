"""ParcelDie print kit — 1:1 print PDFs for the $5 pass (Launch Event, normally $7).

Two print products, both sharing the exact same millimetre geometry as the dieline exporters:

  * Single-sheet 1:1 print page (``sheet="single"``)
      - mode ``dieline``  : cut / crease / perf / bleed layers + a header band with a 50 mm test
                            ruler and "Check scale = 100% (Actual Size)".
      - mode ``artwork``  : the Panel Editor design (outside finish colour, per-panel background
                            colour, 1–2 lines of text, an uploaded logo, surface gloss) rendered
                            in true millimetres underneath the same cut / crease / perf layers,
                            followed (only when the inside differs) by an inside/reverse-side
                            artwork page, then the A4 spec sheet.

  * Print-at-home tiled PDF (``sheet="a4"`` or ``"letter"``)
      The big flat sheet split over A4 / US Letter pages with a 10 mm overlap, "Row r / Col c"
      grid labels, cut frame lines, registration crosshairs in the overlap band and a 50 mm
      ruler on every page.

Security / privacy rules implemented here:
  * uploaded logos arrive as data URLs in the POST body, are decoded with PIL only after strict
    format / size checks, re-encoded to a clean PNG and used in memory — never stored anywhere;
  * every user supplied value (colours, text, numbers, frame matrices) is validated and clamped;
  * text is drawn with ReportLab vector fonts (no markup, nothing executable).
"""
from __future__ import annotations

import base64
import binascii
import hashlib
import io
import math
import os
import re
import threading
from xml.sax.saxutils import escape

from reportlab.lib.units import mm as RL_MM
from reportlab.lib.utils import ImageReader
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas as rl_canvas

from dieline import exporters as ex
from dieline import barcode as bcmod

# --------------------------------------------------------------------------- constants

HEX_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
DEFAULT_OUTER = "#ba8c62"
DEFAULT_INNER = "#ba8c62"

HEADER_H = 18.0          # top header band on the single-sheet print page (mm)
HEADER_MIN_W = 150.0     # page is widened to this when the sheet page is narrower (fits the ruler)
RULER_MM = 50.0

TILE_SPECS = {"a4": (210.0, 297.0), "letter": (215.9, 279.4)}
TILE_NAMES = {"a4": "A4", "letter": "US Letter"}
TILE_MARGIN = 8.0
TILE_LABEL_H = 16.0
TILE_OVERLAP = 10.0
MAX_TILES = 64

MAX_TEXT = 40
MAX_PANELS = 128
MAX_LOGOS = 12
MAX_LOGO_CHARS = 2_600_000        # data-URL characters per logo
MAX_LOGO_BYTES = 1_900_000        # decoded bytes per logo
MAX_LOGO_PIXELS = 16_000_000
MAX_TOTAL_LOGO_BYTES = 7_000_000
MAX_BARCODES = 24            # vector EAN-13 / QR symbols in one artwork proof

_DATA_URL_RE = re.compile(r"^data:image/(png|jpeg|jpg|webp);base64,([A-Za-z0-9+/=\s]+)$", re.I)

INK = (0.12, 0.16, 0.2)
GREY = (0.45, 0.5, 0.55)
LINE = (0.62, 0.64, 0.66)


class PrintError(ValueError):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


# --------------------------------------------------------------------------- fonts

_FONT_FILES = [
    "/usr/share/fonts/pickle-hwp/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSansCJKkr-Regular.ttf",
    "/usr/share/fonts/opentype/noto/NotoSansCJKjp-Regular.otf",
]
_font_state = {"checked": False, "ttf": None, "cid": None}
_font_lock = threading.Lock()


def _setup_fonts():
    if _font_state["checked"]:
        return
    with _font_lock:
        if _font_state["checked"]:
            return
        for path in _FONT_FILES:
            if os.path.exists(path):
                try:
                    pdfmetrics.registerFont(TTFont("PDCJK", path))
                    _font_state["ttf"] = "PDCJK"
                    break
                except Exception:
                    continue
        if not _font_state["ttf"]:
            try:
                from reportlab.pdfbase.cidfonts import UnicodeCIDFont
                pdfmetrics.registerFont(UnicodeCIDFont("HYGothic-Medium"))
                _font_state["cid"] = "HYGothic-Medium"
            except Exception:
                _font_state["cid"] = None
        _font_state["checked"] = True


def _is_latin(s):
    return all(ord(ch) < 256 for ch in s)


def _font_for(text, bold):
    """Return a registered font name able to draw *text* (Helvetica for Latin, CJK fallback)."""
    if _is_latin(text):
        return "Helvetica-Bold" if bold else "Helvetica"
    _setup_fonts()
    if _font_state["ttf"]:
        return _font_state["ttf"]
    if _font_state["cid"]:
        return _font_state["cid"]
    return "Helvetica-Bold" if bold else "Helvetica"


def _pt(mm_val):
    return mm_val * RL_MM


def _hex_rgb(hexstr):
    h = hexstr.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _fit_text(s, font, size_mm, max_w_mm):
    """Cut a header string down so it never runs into the ruler."""
    if not s:
        return ""
    try:
        if pdfmetrics.stringWidth(s, font, _pt(size_mm)) <= max_w_mm * RL_MM:
            return s
    except Exception:
        return s
    s2 = s
    while len(s2) > 4 and pdfmetrics.stringWidth(s2 + "...", font, _pt(size_mm)) > max_w_mm * RL_MM:
        s2 = s2[:-1]
    return s2 + "..."


# --------------------------------------------------------------------------- design payload validation


def _clean_color(v, default):
    if isinstance(v, str) and HEX_RE.match(v.strip()):
        return v.strip().lower()
    return default


def _num(v, lo, hi, default):
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(f):
        return default
    return max(lo, min(hi, f))


def _clean_text(v, max_len=MAX_TEXT):
    if not isinstance(v, str):
        return ""
    s = "".join(ch for ch in v if ch >= " " and ch != "\x7f")
    return s.strip()[:max_len]


def _clean_frame(fr, bb):
    """Validate a panel design frame (design mm -> flat sheet mm); fall back to the face bbox."""
    x0, y0, x1, y1 = bb
    w = max(1e-3, x1 - x0)
    h = max(1e-3, y1 - y0)
    fb = {"m": [1.0, 0.0, 0.0, 1.0], "tx": x0, "ty": y0, "dw": w, "dh": h}
    if not isinstance(fr, dict):
        return fb
    try:
        m = fr.get("m")
        if not isinstance(m, (list, tuple)) or len(m) != 4:
            return fb
        m = [float(v) for v in m]
        tx = float(fr.get("tx"))
        ty = float(fr.get("ty"))
        dw = float(fr.get("dw"))
        dh = float(fr.get("dh"))
    except (TypeError, ValueError):
        return fb
    if not all(math.isfinite(v) for v in m + [tx, ty, dw, dh]):
        return fb
    a, b, c, d = m
    # must be a proper rotation (orthonormal 2x2, det +1) — never a reflection: text stays unmirrored
    if abs(a * a + b * b - 1.0) > 0.02 or abs(c * c + d * d - 1.0) > 0.02 or abs(a * c + b * d) > 0.02:
        return fb
    if a * d - b * c < 0.98:
        return fb
    if not (0.5 <= dw <= 3000.0 and 0.5 <= dh <= 3000.0):
        return fb
    # the frame box centre must sit close to the real face (a forged frame cannot teleport)
    cx = tx + a * dw / 2.0 + c * dh / 2.0
    cy = ty + b * dw / 2.0 + d * dh / 2.0
    fcx = (x0 + x1) / 2.0
    fcy = (y0 + y1) / 2.0
    lim = max(w, h) * 1.5 + 20.0
    if abs(cx - fcx) > lim or abs(cy - fcy) > lim:
        return fb
    return {"m": m, "tx": tx, "ty": ty, "dw": dw, "dh": dh}


def _decode_logo(s):
    """Decode one data-URL logo to clean PNG bytes + dimensions. Returns (png, w, h, alpha) or None."""
    if not isinstance(s, str) or len(s) > MAX_LOGO_CHARS:
        return None
    m = _DATA_URL_RE.match(s.strip())
    if not m:
        return None
    try:
        raw = base64.b64decode(m.group(2), validate=False)
    except (binascii.Error, ValueError):
        return None
    if not raw or len(raw) > MAX_LOGO_BYTES:
        return None
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = max(Image.MAX_IMAGE_PIXELS or 0, MAX_LOGO_PIXELS)
        probe = Image.open(io.BytesIO(raw))
        if probe.format not in ("PNG", "JPEG", "WEBP"):
            return None
        w, h = probe.size
        if w <= 0 or h <= 0 or w * h > MAX_LOGO_PIXELS:
            return None
        probe.verify()
    except Exception:
        return None
    try:
        from PIL import Image
        img = Image.open(io.BytesIO(raw))
        img.load()
        alpha = img.mode in ("RGBA", "LA") or (img.mode == "P" and "transparency" in img.info)
        img = img.convert("RGBA" if alpha else "RGB")
        buf = io.BytesIO()
        img.save(buf, format="PNG", optimize=True)
        return buf.getvalue(), w, h, alpha
    except Exception:
        return None


def _poly_bbox(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return (min(xs), min(ys), max(xs), max(ys))


def doc_faces(doc):
    """Flat-sheet faces in y-down sheet coordinates, mirroring generator.js buildPanelDefs."""
    out = []
    model = doc.get("model") or {}
    if model.get("type") == "rig":
        for f in model.get("faces") or []:
            poly = [(p[0], -p[1]) for p in f.get("poly") or []]
            if len(poly) < 3:
                continue
            holes = [[(p[0], -p[1]) for p in h.get("points") or []] for h in (f.get("holes") or [])]
            out.append({"id": f.get("id"), "label": f.get("label") or f.get("id"), "poly": poly,
                        "holes": [h for h in holes if len(h) >= 3], "print": bool(f.get("print")),
                        "bbox": _poly_bbox(poly)})
    elif model.get("type") == "pillow":
        loops = [lp for lp in (doc["layers"].get("cut") or [])
                 if lp.get("closed") and lp.get("points") and len(lp["points"]) > 8]
        mid_y = (doc["sheet"]["miny"] + doc["sheet"]["maxy"]) / 2.0
        front = back = None
        for lp in loops:
            cy = sum(p[1] for p in lp["points"]) / float(len(lp["points"]))
            if cy < mid_y:
                front = lp
            else:
                back = lp
        for fid, label, lp, is_print in (("front", "Front", front, True), ("back", "Back", back, False)):
            if not lp:
                continue
            poly = [(p[0], p[1]) for p in lp["points"]]
            out.append({"id": fid, "label": label, "poly": poly, "holes": [], "print": is_print,
                        "bbox": _poly_bbox(poly)})
    return out


def parse_design(payload, doc):
    """Validate + clamp a client design payload against the real geometry. Never raises on bad values."""
    faces = doc_faces(doc)
    by_id = {f["id"]: f for f in faces}
    if not isinstance(payload, dict):
        payload = {}
    fin_raw = payload.get("finish") if isinstance(payload.get("finish"), dict) else {}
    finish = {
        "outer": _clean_color(fin_raw.get("outer"), DEFAULT_OUTER),
        "inner": _clean_color(fin_raw.get("inner"), DEFAULT_INNER),
        "gloss": 1 if _num(fin_raw.get("gloss"), 0.0, 1.0, 0.0) >= 0.5 else 0,
    }
    panels_in = payload.get("panels") if isinstance(payload.get("panels"), dict) else {}
    logos = {}
    logo_dims = {}
    logo_alpha = {}
    logo_keys = {}
    total_logo_bytes = 0
    stats = {"panels": 0, "texts": 0, "logos": 0, "barcodes": 0, "frames_fallback": 0}
    panels = {}
    for fid, sides in list(panels_in.items())[:MAX_PANELS]:
        if fid not in by_id or not isinstance(sides, dict):
            continue
        face = by_id[fid]
        for side in ("outer", "inner"):
            raw = sides.get(side)
            if not isinstance(raw, dict):
                continue
            item = {
                "bg": _clean_color(raw.get("bg"), None) if raw.get("bg") else None,
                "text1": _clean_text(raw.get("text1")),
                "text2": _clean_text(raw.get("text2")),
                "textColor": _clean_color(raw.get("textColor"), "#1b2a33"),
                "size": _num(raw.get("size"), 6.0, 36.0, 16.0),
                "bold": bool(raw.get("bold", True)),
                "align": raw.get("align") if raw.get("align") in ("left", "center", "right") else "center",
                "logo_key": None, "logoScale": _num(raw.get("logoScale"), 10.0, 250.0, 100.0),
                "logoX": _num(raw.get("logoX"), -50.0, 50.0, 0.0),
                "logoY": _num(raw.get("logoY"), -50.0, 50.0, 0.0),
                "logoRot": _num(raw.get("logoRot"), -180.0, 180.0, 0.0),
                "frame": _clean_frame(raw.get("frame"), face["bbox"]),
            }
            if raw.get("frame") is not None:
                fr_in = raw.get("frame")
                if (not isinstance(fr_in, dict) or fr_in.get("m") != item["frame"]["m"]
                        or fr_in.get("tx") != item["frame"]["tx"] or fr_in.get("dw") != item["frame"]["dw"]):
                    stats["frames_fallback"] += 1
            logo_raw = raw.get("logo")
            if isinstance(logo_raw, str) and logo_raw and stats["logos"] < MAX_LOGOS:
                key = logo_keys.get(logo_raw)
                if key is None:
                    digest = hashlib.sha1(logo_raw.encode("utf-8", "ignore")).hexdigest()[:16]
                    decoded = _decode_logo(logo_raw)
                    if decoded is not None and total_logo_bytes + len(decoded[0]) <= MAX_TOTAL_LOGO_BYTES:
                        png, w, h, alpha = decoded
                        key = "L" + digest
                        logos[key] = png
                        logo_dims[key] = (w, h)
                        logo_alpha[key] = alpha
                        total_logo_bytes += len(png)
                        logo_keys[logo_raw] = key
                        stats["logos"] += 1
                if key is not None:
                    item["logo_key"] = key
            has_text = bool(item["text1"] or item["text2"])
            # 2026-12-26: vector EAN-13 / QR Code on this panel (validated; invalid payloads ignored)
            item["barcode"] = None
            bc_raw = raw.get("barcode")
            if isinstance(bc_raw, dict) and stats["barcodes"] < MAX_BARCODES:
                bc_spec = bcmod.make_spec(fid, bc_raw.get("type"), bc_raw.get("data"), bc_raw.get("size"))
                if bc_spec:
                    bc_spec.pop("face", None)
                    item["barcode"] = bc_spec
                    stats["barcodes"] += 1
            if not item["bg"] and not has_text and not item["logo_key"] and not item["barcode"]:
                continue
            panels.setdefault(fid, {})[side] = item
            stats["panels"] += 1
            if has_text:
                stats["texts"] += 1
    return {"finish": finish, "panels": panels, "logos": logos, "logo_dims": logo_dims,
            "logo_alpha": logo_alpha, "stats": stats, "faces": faces}


def inner_customised(design):
    if not design:
        return False
    fin = design["finish"]
    if fin["inner"].lower() != fin["outer"].lower():
        return True
    return any("inner" in sides for sides in design["panels"].values())


# --------------------------------------------------------------------------- drawing helpers


class _Sheet:
    """Maps flat-sheet mm (y down) to PDF points inside the sheet page."""

    def __init__(self, doc, x_off=0.0, y_off=0.0):
        self.doc = doc
        self.sh = ex.export_page(doc)
        self.x_off = x_off
        self.y_off = y_off

    def P(self, x, y):
        sh = self.sh
        px = (self.x_off + (x - sh["minx"] + sh["margin"])) * RL_MM
        py = (self.y_off + (sh["page_h"] - (y - sh["miny"] + sh["margin"]))) * RL_MM
        return px, py


def _loop_path(c, sh, loops):
    p = c.beginPath()
    for pts in loops:
        if len(pts) < 3:
            continue
        p.moveTo(*sh.P(*pts[0]))
        for q in pts[1:]:
            p.lineTo(*sh.P(*q))
        p.close()
    return p


def _fill_face(c, sh, poly, holes, color):
    p = _loop_path(c, sh, [poly] + list(holes or []))
    c.setFillColorRGB(*_hex_rgb(color))
    c.drawPath(p, stroke=0, fill=1, fillMode=0)  # even-odd so windows / handles stay open


def _draw_item(c, sh, face, item, design):
    """Draw one panel's logo + text inside the face polygon, using its design frame."""
    fr = item["frame"]
    a, b, cc, d = fr["m"]
    tx, ty, dw, dh = fr["tx"], fr["ty"], fr["dw"], fr["dh"]

    c.saveState()
    # clip to the panel polygon (holes punched out with even-odd)
    p = _loop_path(c, sh, [face["poly"]] + list(face.get("holes") or []))
    c.clipPath(p, stroke=0, fill=0, fillMode=0)

    # design frame: local x = u (mm, right), local y = -v (mm, up)  ->  text reads upright
    A = a * RL_MM
    B = -b * RL_MM
    C = cc * RL_MM
    D = -d * RL_MM
    E = sh.P(tx, ty)[0]
    F = sh.P(tx, ty)[1]
    c.transform(A, B, -C, -D, E, F)

    # ---- logo first (text sits on top)
    if item.get("logo_key"):
        png = design["logos"].get(item["logo_key"])
        if png:
            try:
                iw, ih = design["logo_dims"].get(item["logo_key"], (1, 1))
                iw = max(1.0, float(iw))
                ih = max(1.0, float(ih))
                fit = min(dw, dh) * 0.6
                if iw >= ih:
                    lw, lh = fit, fit * ih / iw
                else:
                    lw, lh = fit * iw / ih, fit
                k = item["logoScale"] / 100.0
                lw *= k
                lh *= k
                cx = dw / 2.0 + item["logoX"] / 100.0 * dw
                cy = -(dh / 2.0 + item["logoY"] / 100.0 * dh)
                c.saveState()
                c.translate(cx, cy)
                c.rotate(-item["logoRot"])
                img = ImageReader(io.BytesIO(png))
                mask = "auto" if design["logo_alpha"].get(item["logo_key"]) else None
                if mask:
                    c.drawImage(img, -lw / 2.0, -lh / 2.0, width=lw, height=lh, mask=mask)
                else:
                    c.drawImage(img, -lw / 2.0, -lh / 2.0, width=lw, height=lh)
                c.restoreState()
            except Exception:
                pass

    # ---- text (1–2 lines, same layout rules as the browser Panel Editor)
    # NOTE: inside this transform 1 local unit == 1 mm, so font sizes and coordinates are in mm.
    lines = [t for t in (item["text1"], item["text2"]) if t]
    if lines:
        base = max(4.0, min(60.0, item["size"])) / 100.0 * dh
        font = _font_for(" ".join(lines), item["bold"])
        try:
            widest = max(pdfmetrics.stringWidth(s, font, base) for s in lines)
        except Exception:
            widest = 0.0
        max_w = dw * 0.92
        if widest > max_w and widest > 0:
            base *= max_w / widest
        c.setFillColorRGB(*_hex_rgb(item["textColor"]))
        lh = base * 1.14
        y0v = dh / 2.0 - (lh * 0.5 if len(lines) > 1 else 0.0)
        align = item["align"]
        for idx, s in enumerate(lines):
            vc = y0v + idx * lh + base * 0.04
            yl = -vc - 0.346 * base      # baseline from the vertical centre
            try:
                c.setFont(font, base)
                if align == "left":
                    c.drawString(0.06 * dw, yl, s)
                elif align == "right":
                    c.drawRightString(0.94 * dw, yl, s)
                else:
                    c.drawCentredString(dw / 2.0, yl, s)
            except Exception:
                pass
    # ---- vector barcode / QR (bottom-centre of the panel, scannable black-on-white)
    if item.get("barcode"):
        _draw_barcode_in_frame(c, dw, dh, item["barcode"])
    c.restoreState()


def _draw_barcode_in_frame(c, dw, dh, spec):
    """Draw one vector EAN-13 / QR inside the current design frame (mm, origin top-left, y up).

    The design frame maps design x -> +x and design v (down) -> -y, so a design point (u, v)
    is drawn at (u, -v) in the current coordinate system — the same rule the Panel Editor
    text and logo follow.
    """
    try:
        pl = bcmod.place_in_face((0.0, 0.0, float(dw), float(dh)), spec)
        if not pl:
            return
        lay = pl["layout"]
        x0, y0, w, h = pl["x"], pl["y"], pl["w"], pl["h"]
        pad = max(0.6, lay["module"] * 1.2)
        c.saveState()
        # white quiet-zone backing so the symbol scans on any panel colour
        c.setFillColorRGB(1, 1, 1)
        c.rect(x0 - pad, -(y0 + h + pad), w + 2 * pad, h + 2 * pad, stroke=0, fill=1)
        c.setFillColorRGB(0, 0, 0)
        for (rx, ry, rw, rh) in lay["rects"]:
            c.rect(x0 + rx, -(y0 + ry + rh), rw, rh, stroke=0, fill=1)
        for dg in lay["digits"]:
            fs = max(0.5, float(dg["size"]))
            try:
                c.setFont("Helvetica", fs)
                c.drawCentredString(x0 + dg["x"], -(y0 + dg["y"]), dg["ch"])
            except Exception:
                pass
        c.restoreState()
    except Exception:
        pass


def _draw_artwork(c, sh, doc, design, side):
    faces = design["faces"]
    fin = design["finish"]
    base_col = fin["outer"] if side == "outer" else fin["inner"]
    # bleed area carries the finish colour
    for lp in doc["layers"].get("bleed") or []:
        pts = lp.get("points") or []
        if len(pts) < 3:
            continue
        p = _loop_path(c, sh, [pts])
        c.setFillColorRGB(*_hex_rgb(base_col))
        c.drawPath(p, stroke=0, fill=1)
    # panel backgrounds
    for f in faces:
        item = design["panels"].get(f["id"], {}).get(side) if design["panels"].get(f["id"]) else None
        bg = (item or {}).get("bg") or base_col
        _fill_face(c, sh, f["poly"], f.get("holes"), bg)
    # panel content (logo + text), clipped to each face
    for f in faces:
        sides = design["panels"].get(f["id"])
        item = sides.get(side) if sides else None
        if item:
            _draw_item(c, sh, f, item, design)


def _draw_full_sheet(c, doc, design, mode, side="outer"):
    """Draw one complete sheet page (page frame = doc sheet page, origin bottom-left)."""
    if mode == "artwork" and design:
        sh = _Sheet(doc)
        _draw_artwork(c, sh, doc, design, side)
        ex._pdf_draw_geometry(c, doc, labels=False)
    else:
        ex._pdf_draw_geometry(c, doc, labels=True)


# --------------------------------------------------------------------------- ruler + header band


def _draw_ruler(c, x_mm, y_mm, length=RULER_MM, small_label=None):
    """50 mm test ruler. x_mm = left end, y_mm = baseline of the ruler line (mm, PDF y up)."""
    c.saveState()
    c.setStrokeColorRGB(0.05, 0.05, 0.05)
    c.setFillColorRGB(0.05, 0.05, 0.05)
    c.setLineWidth(0.6)
    c.line(x_mm * RL_MM, y_mm * RL_MM, (x_mm + length) * RL_MM, y_mm * RL_MM)
    n = int(round(length / 5.0))
    for i in range(n + 1):
        x = x_mm + i * 5.0
        tall = (i % 2 == 0)
        th = 3.0 if tall else 1.7
        c.setLineWidth(0.6 if tall else 0.4)
        c.line(x * RL_MM, y_mm * RL_MM, x * RL_MM, (y_mm + th) * RL_MM)
    c.setFont("Helvetica-Bold", _pt(1.9))
    c.drawCentredString((x_mm + length) * RL_MM, (y_mm - 2.4) * RL_MM, "%d mm" % int(round(length)))
    try:
        c.setFont("Helvetica", _pt(1.9))
        c.drawCentredString(x_mm * RL_MM, (y_mm - 2.4) * RL_MM, "0")
    except Exception:
        pass
    if small_label:
        c.setFont("Helvetica", _pt(1.9))
        c.drawCentredString((x_mm + length / 2.0) * RL_MM, (y_mm + 3.6) * RL_MM, small_label)
    c.restoreState()


def _kind_label(doc, mode, side="outer"):
    if mode == "artwork":
        if side == "inner":
            return "INSIDE ARTWORK (reverse side) - 1:1 proof"
        return "WITH ARTWORK - 1:1 PROOF"
    return "DIELINE ONLY - cut / crease / perf"


def _dims_line(doc):
    inner = doc["dims"]["inner"]
    board = doc.get("board") or {}
    blabel = board.get("short") or "custom"
    ep = ex.export_page(doc)
    return "Inside %s × %s × %s mm · %s t %s mm · bleed %s mm · sheet page %s × %s mm" % (
        _fmt(inner["L"]), _fmt(inner["W"]), _fmt(inner["H"]), blabel, _fmt(doc["params"]["t"]),
        _fmt(doc["params"]["bleed"]), _fmt(ep["page_w"]), _fmt(ep["page_h"]))


def _fmt(v, nd=1):
    s = ("%." + str(nd) + "f") % float(v)
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _draw_header_band(c, doc, mode, side, page_w, page_h, hh):
    """Top band of the single-sheet 1:1 page: structure, dims, scale check note, 50 mm ruler."""
    top = page_h
    c.saveState()
    c.setFillColorRGB(1, 1, 1)
    c.rect(0, top * RL_MM, page_w * RL_MM, hh * RL_MM, stroke=0, fill=1)
    c.setStrokeColorRGB(*LINE)
    c.setLineWidth(0.5)
    c.line(4 * RL_MM, top * RL_MM, (page_w - 4) * RL_MM, top * RL_MM)

    text_w = page_w - 10.0 - 60.0
    c.setFillColorRGB(*INK)
    line1 = "%s (%s) - %s" % (doc["name"], doc["code"], _kind_label(doc, mode, side))
    f1 = _font_for(line1, True)
    c.setFont(f1, _pt(3.1))
    c.drawString(5 * RL_MM, (top + 13.6) * RL_MM, _fit_text(line1, f1, 3.1, text_w))
    line2 = _dims_line(doc)
    f2 = _font_for(line2, False)
    c.setFont(f2, _pt(2.4))
    c.drawString(5 * RL_MM, (top + 9.7) * RL_MM, _fit_text(line2, f2, 2.4, text_w))
    line3 = "PRINT 100% · Check scale = 100% (Actual Size) - measure the 50 mm ruler; never 'Fit to page'."
    f3 = _font_for(line3, True)
    c.setFont(f3, _pt(2.5))
    c.drawString(5 * RL_MM, (top + 5.2) * RL_MM, _fit_text(line3, f3, 2.5, text_w))

    _draw_ruler(c, page_w - 5.0 - RULER_MM, top + 9.0, RULER_MM, "50 mm test ruler · 1:1 mm")
    c.restoreState()


# --------------------------------------------------------------------------- single sheet 1:1 PDF


def _set_meta(c, doc, mode, sheet, tile=None):
    title = "%s (%s) — ParcelDie %s" % (doc["name"], doc["code"],
                                       "artwork + dieline 1:1 proof" if mode == "artwork" else "1:1 print dieline")
    if tile in TILE_NAMES:
        title += " · tiled %s" % TILE_NAMES[tile]
    c.setTitle(title)
    c.setAuthor("ParcelDie")
    c.setSubject("True-scale mm print file, signature %s" % doc["signature"])
    c.setCreator("ParcelDie print kit")
    c.setKeywords("dieline,%s,%s,%s" % (doc["structure"], doc["signature"], mode))


def _spec_rows(doc, mode, design, sheet, tile=None, tile_plan=None):
    fin = (design or {}).get("finish") or {"outer": DEFAULT_OUTER, "inner": DEFAULT_INNER, "gloss": 0}
    stats = (design or {}).get("stats") or {"panels": 0, "texts": 0, "logos": 0}
    if mode == "artwork":
        mode_txt = "With artwork - 1:1 proof" + (" (+ inside artwork page)" if inner_customised(design or {}) else "")
    else:
        mode_txt = "Dieline only (cut / crease / perf)"
    if sheet in TILE_NAMES and tile_plan:
        sheet_txt = "Tiled %s · %d × %d = %d pages · overlap %g mm" % (
            tile_plan["name"], tile_plan["cols"], tile_plan["rows"], tile_plan["pages"], tile_plan["overlap"])
    else:
        sheet_txt = "1:1 single sheet (print at 100% Actual Size)"
    rows = [
        ("Print file", mode_txt),
        ("Sheet", sheet_txt),
        ("Outside finish", "%s  %s" % (fin["outer"].upper(), "· surface GLOSS (laminate / spot UV on print)"
                                       if fin["gloss"] else "· surface MATTE")),
        ("Inside finish", "%s · %s" % (fin["inner"].upper(),
                                        "custom inside artwork page included" if inner_customised(design or {})
                                        else "same as outside (no separate inside page)")),
    ]
    ins = doc.get("insert") or {}
    if ins.get("active"):
        sm = ins.get("summary") or {}
        cells = sm.get("cells") or {}
        rows.append(("Insert / divider", "%s · cell %.1f × %.1f mm · board %.1f mm" % (
            sm.get("label", ins.get("mode", "insert")), cells.get("L", 0.0), cells.get("W", 0.0),
            (ins.get("params") or {}).get("t", 0.0))))
        rows.append(("Insert parts", "%d part(s) · %d slot(s) · %d cavity(ies)" % (
            (ins.get("stats") or {}).get("part_count", 0), (ins.get("stats") or {}).get("slot_count", 0),
            (ins.get("stats") or {}).get("cavity_count", 0))))
    if mode == "artwork":
        rows.append(("Artwork", "%d panel side(s) designed · %d text block(s) · %d logo(s) · %d barcode/QR · 1:1 mm true scale" % (
            stats["panels"], stats["texts"], stats["logos"], stats.get("barcodes", 0))))
    else:
        rows.append(("Printing", "100% Actual Size · check the 50 mm ruler with a real ruler"))
    return rows


def to_print_pdf(doc, design=None, mode="dieline", sheet="single"):
    """Build the gated print PDF. design=parsed design (or None for dieline only)."""
    mode = "artwork" if mode == "artwork" else "dieline"
    if mode == "artwork" and not design:
        design = parse_design({}, doc)
    sheet = sheet if sheet in ("single", "a4", "letter") else "single"
    if sheet == "single":
        return _single_pdf(doc, design if mode == "artwork" else None, mode)
    return _tiled_pdf(doc, design if mode == "artwork" else None, mode, sheet)


def _single_pdf(doc, design, mode):
    ep = ex.export_page(doc)
    page_w, page_h = ep["page_w"], ep["page_h"]
    pw = max(page_w, HEADER_MIN_W)
    ph = page_h + HEADER_H
    x_off = (pw - page_w) / 2.0
    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(pw * RL_MM, ph * RL_MM), pageCompression=1)
    _set_meta(c, doc, mode, "single")

    sides = ["outer"]
    if mode == "artwork" and design and inner_customised(design):
        sides.append("inner")
    for i, side in enumerate(sides):
        if i > 0:
            c.setPageSize((pw * RL_MM, ph * RL_MM))
        c.saveState()
        c.translate(x_off * RL_MM, 0)
        _draw_full_sheet(c, doc, design if mode == "artwork" else None, mode, side)
        c.restoreState()
        _draw_header_band(c, doc, mode, side, pw, page_h, HEADER_H)
        c.showPage()

    extra = _spec_rows(doc, mode, design, "single")
    ex._pdf_spec_page(c, doc, extra_rows=extra)
    c.save()
    return buf.getvalue()


# --------------------------------------------------------------------------- tiled print-at-home PDF


def tile_plan(doc, tile="a4"):
    tile = tile if tile in TILE_SPECS else "a4"
    ep = ex.export_page(doc)
    page_w = float(ep["page_w"])
    page_h = float(ep["page_h"])
    tw, th = TILE_SPECS[tile]
    orient = "landscape" if page_w > page_h else "portrait"
    if orient == "landscape":
        tw, th = th, tw
    cw = tw - 2 * TILE_MARGIN
    ch = th - TILE_LABEL_H - 2 * TILE_MARGIN
    step_x = cw - TILE_OVERLAP
    step_y = ch - TILE_OVERLAP
    cols = 1 if page_w <= cw else int(math.ceil((page_w - TILE_OVERLAP) / step_x))
    rows = 1 if page_h <= ch else int(math.ceil((page_h - TILE_OVERLAP) / step_y))
    return {
        "tile": tile, "name": TILE_NAMES[tile], "orientation": orient,
        "tile_w": round(tw, 1), "tile_h": round(th, 1),
        "content_w": round(cw, 1), "content_h": round(ch, 1),
        "overlap": TILE_OVERLAP, "cols": cols, "rows": rows, "pages": rows * cols,
        "page_w": page_w, "page_h": page_h,
    }


def _reg_mark(c, x, y, r=1.5):
    """Registration crosshair at tile-local mm (PDF y up). White halo so it reads on any artwork."""
    c.saveState()
    c.setLineCap(0)
    for col, w in (((1, 1, 1), 2.6), ((0.02, 0.02, 0.02), 0.9)):
        c.setStrokeColorRGB(*col)
        c.setLineWidth(w)
        c.line((x - 3.6) * RL_MM, y * RL_MM, (x + 3.6) * RL_MM, y * RL_MM)
        c.line(x * RL_MM, (y - 3.6) * RL_MM, x * RL_MM, (y + 3.6) * RL_MM)
        c.circle(x * RL_MM, y * RL_MM, r * RL_MM, stroke=1, fill=0)
    c.restoreState()


def _tiled_pdf(doc, design, mode, tile):
    plan = tile_plan(doc, tile)
    if plan["pages"] > MAX_TILES:
        raise PrintError("too_many_pages",
                         "This box needs %d %s pages — more than the %d page limit. Use the 1:1 single-sheet PDF or a smaller size."
                         % (plan["pages"], plan["name"], MAX_TILES), 400)
    tw, th = plan["tile_w"], plan["tile_h"]
    cw, ch = plan["content_w"], plan["content_h"]
    step_x = cw - TILE_OVERLAP
    step_y = ch - TILE_OVERLAP
    page_w, page_h = plan["page_w"], plan["page_h"]
    rows, cols, pages = plan["rows"], plan["cols"], plan["pages"]

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(tw * RL_MM, th * RL_MM), pageCompression=1)
    _set_meta(c, doc, mode, tile, tile)

    def Y(sy):
        """Tile-local y-down (from page top, mm) -> PDF mm."""
        return th - sy

    idx = 0
    for r in range(rows):
        for col in range(cols):
            idx += 1
            ox, oy = col * step_x, r * step_y
            x1 = min(ox + cw, page_w)
            y1 = min(oy + ch, page_h)
            rw, rh = x1 - ox, y1 - oy

            # ---- sheet content (clipped to this tile's content rect)
            c.saveState()
            p = c.beginPath()
            p.rect(TILE_MARGIN * RL_MM, Y(TILE_LABEL_H + rh) * RL_MM, rw * RL_MM, rh * RL_MM)
            c.clipPath(p, stroke=0, fill=0)
            c.translate((TILE_MARGIN - ox) * RL_MM, (th - page_h - TILE_LABEL_H + oy) * RL_MM)
            _draw_full_sheet(c, doc, design if mode == "artwork" else None, mode, "outer")
            c.restoreState()

            # ---- cut frame around the content rect
            c.saveState()
            c.setStrokeColorRGB(0.08, 0.08, 0.08)
            c.setLineWidth(0.9)
            fx0, fx1 = TILE_MARGIN, TILE_MARGIN + rw
            fy_bottom, fy_top = Y(TILE_LABEL_H + rh), Y(TILE_LABEL_H)
            c.rect(fx0 * RL_MM, fy_bottom * RL_MM, rw * RL_MM, rh * RL_MM, stroke=1, fill=0)
            # corner crop ticks (extend 4 mm outwards into the margins)
            c.setLineWidth(0.6)
            for (cx, cy, dx, dy) in ((fx0, fy_bottom, -1, -1), (fx1, fy_bottom, 1, -1),
                                     (fx0, fy_top, -1, 1), (fx1, fy_top, 1, 1)):
                c.line(cx * RL_MM, cy * RL_MM, (cx + dx * 4.0) * RL_MM, cy * RL_MM)
                c.line(cx * RL_MM, cy * RL_MM, cx * RL_MM, (cy + dy * 4.0) * RL_MM)
            c.restoreState()

            # ---- registration crosshairs inside the shared 10 mm overlap bands
            marks = []
            if col + 1 < cols:
                xb = (col + 1) * step_x
                if xb < page_w:
                    xc = (xb + min(xb + TILE_OVERLAP, page_w)) / 2.0
                    if min(xb + TILE_OVERLAP, page_w) - xb >= 4.0:
                        lx = TILE_MARGIN + (xc - ox)
                        for f in (0.2, 0.5, 0.8):
                            marks.append((lx, Y(TILE_LABEL_H + rh * f)))
            if col > 0:
                xc = ox + min(TILE_OVERLAP, page_w - ox) / 2.0
                lx = TILE_MARGIN + (xc - ox)
                for f in (0.2, 0.5, 0.8):
                    marks.append((lx, Y(TILE_LABEL_H + rh * f)))
            if r + 1 < rows:
                yb = (r + 1) * step_y
                if yb < page_h:
                    yc = (yb + min(yb + TILE_OVERLAP, page_h)) / 2.0
                    if min(yb + TILE_OVERLAP, page_h) - yb >= 4.0:
                        ly = Y(TILE_LABEL_H + (yc - oy))
                        for f in (0.2, 0.5, 0.8):
                            marks.append((TILE_MARGIN + rw * f, ly))
            if r > 0:
                yc = oy + min(TILE_OVERLAP, page_h - oy) / 2.0
                ly = Y(TILE_LABEL_H + (yc - oy))
                for f in (0.2, 0.5, 0.8):
                    marks.append((TILE_MARGIN + rw * f, ly))
            for (mx, my) in marks:
                _reg_mark(c, mx, my)

            # ---- label band (top of the tile)
            c.saveState()
            c.setFillColorRGB(1, 1, 1)
            c.rect(0, Y(TILE_LABEL_H) * RL_MM, tw * RL_MM, TILE_LABEL_H * RL_MM, stroke=0, fill=1)
            c.setStrokeColorRGB(*LINE)
            c.setLineWidth(0.5)
            c.line(4 * RL_MM, Y(TILE_LABEL_H) * RL_MM, (tw - 4) * RL_MM, Y(TILE_LABEL_H) * RL_MM)
            text_w = tw - 10.0 - 60.0
            c.setFillColorRGB(*INK)
            l1 = "%s (%s) - %s" % (doc["name"], doc["code"], _kind_label(doc, mode, "outer"))
            f1 = _font_for(l1, True)
            c.setFont(f1, _pt(2.9))
            c.drawString(5 * RL_MM, Y(5.6) * RL_MM, _fit_text(l1, f1, 2.9, text_w))
            joins = []
            if col + 1 < cols:
                joins.append("right → Col %d" % (col + 2))
            if col > 0:
                joins.append("left → Col %d" % col)
            if r + 1 < rows:
                joins.append("below → Row %d" % (r + 2))
            if r > 0:
                joins.append("above → Row %d" % r)
            l2 = "Row %d/%d · Col %d/%d · Page %d of %d · %s tile · overlap %g mm" % (
                r + 1, rows, col + 1, cols, idx, pages, plan["name"], TILE_OVERLAP)
            if joins:
                l2 += " · joins: " + ", ".join(joins)
            f2 = _font_for(l2, False)
            c.setFont(f2, _pt(2.25))
            c.drawString(5 * RL_MM, Y(9.4) * RL_MM, _fit_text(l2, f2, 2.25, text_w))
            l3 = "PRINT 100% (Actual Size) · Cut on the frame line · align + marks in the overlap band and tape."
            f3 = _font_for(l3, False)
            c.setFont(f3, _pt(2.25))
            c.drawString(5 * RL_MM, Y(13.2) * RL_MM, _fit_text(l3, f3, 2.25, text_w))
            _draw_ruler(c, tw - 5.0 - RULER_MM, Y(12.6), RULER_MM, "50 mm test ruler · 1:1")
            c.restoreState()
            c.showPage()
    extra = _spec_rows(doc, mode, design, tile, tile_plan=plan)
    ex._pdf_spec_page(c, doc, extra_rows=extra)
    c.save()
    return buf.getvalue()


# --------------------------------------------------------------------------- free A4 test-fold PDF (watermarked, preview resolution, no vector layers)

FREE_TESTFOLD_MAX_PX = 1000   # deliberately preview-resolution raster (~2.3 px/mm on A4)


def free_testfold_plan(doc, tile="a4"):
    """Tile plan for the free A4 / Letter test-fold PDF (same grid as the paid tiled PDF)."""
    return tile_plan(doc, tile)


def to_free_test_fold_pdf(doc, tile="a4"):
    """FREE watermarked preview-resolution A4 test-fold PDF — for folding a paper dummy at home.

    Built ONLY from the free low-resolution preview raster (the same watermarked PNG served at
    /api/preview/<slug>.png, max 1000 px) cropped over A4 / US Letter tiles at 1:1 mm. The file
    carries the diagonal PARCELDIE PREVIEW watermark, a hard "TEST-FOLD COPY" header band and a
    large translucent "NOT FOR PRODUCTION" stamp on every page.

    It contains NO vector CUT / CREASE / GLUE layers — the dieline is a preview-resolution
    bitmap only, so it cannot be sent to a print shop as production artwork. The paid one-time
    pass unlocks the clean 1:1 vector SVG / PDF / DXF / AI files.
    """
    from PIL import Image

    tile = tile if tile in TILE_SPECS else "a4"
    plan = tile_plan(doc, tile)
    if plan["pages"] > MAX_TILES:
        raise PrintError("too_many_pages",
                         "This box needs %d %s pages — more than the %d page limit. Use a smaller size or the paid 1:1 single-sheet PDF."
                         % (plan["pages"], plan["name"], MAX_TILES), 400)
    tw, th = plan["tile_w"], plan["tile_h"]
    cw, ch = plan["content_w"], plan["content_h"]
    step_x = cw - TILE_OVERLAP
    step_y = ch - TILE_OVERLAP
    page_w, page_h = plan["page_w"], plan["page_h"]
    rows, cols, pages = plan["rows"], plan["cols"], plan["pages"]

    # Preview-resolution raster only: exactly what the free watermarked preview shows.
    png = ex.to_preview_png(doc, max_px=FREE_TESTFOLD_MAX_PX)
    img = Image.open(io.BytesIO(png)).convert("RGB")
    scale = min(FREE_TESTFOLD_MAX_PX / page_w, FREE_TESTFOLD_MAX_PX / page_h)
    W = max(200, int(page_w * scale))
    H = max(200, int(page_h * scale))
    sheet_img = img.crop((0, 0, min(W, img.width), min(H, img.height)))
    reader = ImageReader(sheet_img)

    buf = io.BytesIO()
    c = rl_canvas.Canvas(buf, pagesize=(tw * RL_MM, th * RL_MM), pageCompression=1)
    try:
        c.setTitle("%s (%s) - FREE A4 test-fold copy (watermarked preview, no vector layers)"
                   % (doc["name"], doc["code"]))
        c.setAuthor("ParcelDie")
        c.setSubject("Free watermarked preview-resolution A4 test-fold PDF - for folding test only, not for production")
        c.setCreator("ParcelDie free test-fold")
    except Exception:
        pass

    def Y(sy):
        """Tile-local y-down (from page top, mm) -> PDF mm."""
        return th - sy

    idx = 0
    for r in range(rows):
        for col in range(cols):
            idx += 1
            ox, oy = col * step_x, r * step_y
            x1 = min(ox + cw, page_w)
            y1 = min(oy + ch, page_h)
            rw, rh = x1 - ox, y1 - oy

            # ---- the watermarked preview raster, placed at 1:1 mm and clipped to this tile
            c.saveState()
            p = c.beginPath()
            p.rect(TILE_MARGIN * RL_MM, Y(TILE_LABEL_H + rh) * RL_MM, rw * RL_MM, rh * RL_MM)
            c.clipPath(p, stroke=0, fill=0)
            c.translate((TILE_MARGIN - ox) * RL_MM, (th - page_h - TILE_LABEL_H + oy) * RL_MM)
            c.drawImage(reader, 0, 0, page_w * RL_MM, page_h * RL_MM)
            c.restoreState()

            # ---- big translucent stamp over the whole tile (never a dieline layer)
            c.saveState()
            try:
                c.setFillColorRGB(0.45, 0.08, 0.16)
                c.setFillAlpha(0.11)
            except Exception:
                c.setFillColorRGB(0.85, 0.55, 0.6)
            c.translate((tw / 2.0) * RL_MM, (th / 2.0) * RL_MM)
            c.rotate(-28)
            stamp = "TEST-FOLD COPY - NOT FOR PRODUCTION"
            fs = _pt(7.0)
            try:
                sw = pdfmetrics.stringWidth(stamp, "Helvetica-Bold", fs)
            except Exception:
                sw = 120 * RL_MM
            c.setFont("Helvetica-Bold", fs)
            c.drawCentredString(0, 16 * RL_MM, stamp)
            c.drawCentredString(0, -22 * RL_MM, stamp)
            c.restoreState()

            # ---- cut frame around the content rect + corner crop ticks
            c.saveState()
            c.setStrokeColorRGB(0.08, 0.08, 0.08)
            c.setLineWidth(0.9)
            fx0, fx1 = TILE_MARGIN, TILE_MARGIN + rw
            fy_bottom, fy_top = Y(TILE_LABEL_H + rh), Y(TILE_LABEL_H)
            c.rect(fx0 * RL_MM, fy_bottom * RL_MM, rw * RL_MM, rh * RL_MM, stroke=1, fill=0)
            c.setLineWidth(0.6)
            for (cx, cy, dx, dy) in ((fx0, fy_bottom, -1, -1), (fx1, fy_bottom, 1, -1),
                                     (fx0, fy_top, -1, 1), (fx1, fy_top, 1, 1)):
                c.line(cx * RL_MM, cy * RL_MM, (cx + dx * 4.0) * RL_MM, cy * RL_MM)
                c.line(cx * RL_MM, cy * RL_MM, cx * RL_MM, (cy + dy * 4.0) * RL_MM)
            c.restoreState()

            # ---- label band (top of the tile)
            c.saveState()
            c.setFillColorRGB(1, 1, 1)
            c.rect(0, Y(TILE_LABEL_H) * RL_MM, tw * RL_MM, TILE_LABEL_H * RL_MM, stroke=0, fill=1)
            c.setStrokeColorRGB(*LINE)
            c.setLineWidth(0.5)
            c.line(4 * RL_MM, Y(TILE_LABEL_H) * RL_MM, (tw - 4) * RL_MM, Y(TILE_LABEL_H) * RL_MM)
            text_w = tw - 10.0 - 60.0
            c.setFillColorRGB(0.55, 0.08, 0.16)
            l1 = "FREE A4 TEST-FOLD COPY - watermarked, preview resolution, NO vector layers - FOLDING TEST ONLY"
            f1 = _font_for(l1, True)
            c.setFont(f1, _pt(2.75))
            c.drawString(5 * RL_MM, Y(5.4) * RL_MM, _fit_text(l1, f1, 2.75, text_w))
            c.setFillColorRGB(*INK)
            l2 = "Row %d/%d · Col %d/%d · Page %d of %d · %s tile · overlap %g mm · Not for print production or print-shop delivery" % (
                r + 1, rows, col + 1, cols, idx, pages, plan["name"], TILE_OVERLAP)
            f2 = _font_for(l2, False)
            c.setFont(f2, _pt(2.2))
            c.drawString(5 * RL_MM, Y(9.2) * RL_MM, _fit_text(l2, f2, 2.2, text_w))
            l3 = "PRINT 100% (Actual Size) · Cut on the frame line and tape the overlap · Clean 1:1 vector CUT / CREASE / GLUE = $5 one-time pass"
            f3 = _font_for(l3, False)
            c.setFont(f3, _pt(2.2))
            c.drawString(5 * RL_MM, Y(12.9) * RL_MM, _fit_text(l3, f3, 2.2, text_w))
            c.restoreState()
            c.showPage()
    c.save()
    return buf.getvalue()
