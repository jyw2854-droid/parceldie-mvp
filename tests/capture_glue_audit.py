"""Capture the 2026-12-24 glue-audit proof screenshots with Playwright + PIL.

Run from products/dieline-mvp:
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
        python3 tests/capture_glue_audit.py
"""
import os
import re
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-glue-audit-2026-12-24")
WIP_DIR = os.path.join(OUT_DIR, "wip")
OLD_SVG_DIR = os.path.join(WORKSPACE, "tmp")
os.makedirs(WIP_DIR, exist_ok=True)

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-glue-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e-glue.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import exporters as ex  # noqa: E402

PORT = 5197
BASE = "http://127.0.0.1:%d" % PORT


def wait_dieline(page):
    page.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }",
        timeout=20000)
    page.wait_for_timeout(500)


def shot(page, selector, name):
    path = os.path.join(WIP_DIR, name + ".png")
    page.locator(selector).screenshot(path=path)
    return path


def to_3d(page):
    page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\\\"3d\\\"]').click(); }")
    page.wait_for_timeout(700)
    try:
        page.evaluate("() => { if (window.PDFoldView) { PDFoldView.yaw = -0.62; PDFoldView.pitch = 0.46; PDFoldView.draw(); } }")
        page.wait_for_timeout(300)
    except Exception:
        pass


def render_old_svg(page, slug, name):
    """Render the pre-audit (HEAD) paid SVG through Chromium to a PNG tile."""
    svg_path = os.path.join(OLD_SVG_DIR, "old_svg_%s.svg" % slug)
    svg = open(svg_path, "r", encoding="utf-8").read()
    svg = re.sub(r"<svg([^>]*?)width=\"[^\"]*mm\"\s+height=\"[^\"]*mm\"",
                 '<svg\\1width="1200" height="820" preserveAspectRatio="xMidYMid meet"', svg, count=1)
    page.set_content('<!doctype html><html><body style="margin:0;background:#fffdf8;display:flex;align-items:center;justify-content:center;width:1200px;height:820px">%s</body></html>' % svg)
    page.wait_for_timeout(300)
    path = os.path.join(WIP_DIR, name + ".png")
    page.screenshot(path=path, clip={"x": 0, "y": 0, "width": 1200, "height": 820})
    return path


def compose(out_path, title, panels, cols=2, tile_w=640, bg="#f6f2e9"):
    tiles = []
    for src, label in panels:
        im = Image.open(src).convert("RGB")
        h = int(round(im.height * tile_w / im.width))
        im = im.resize((tile_w, h), Image.LANCZOS)
        tiles.append((im, label))
    pad, gap, head, lab_h = 22, 18, 64, 36
    rows = (len(tiles) + cols - 1) // cols
    th = max(t[0].height for t in tiles)
    W = pad * 2 + cols * tile_w + (cols - 1) * gap
    H = pad + head + rows * (th + lab_h) + (rows - 1) * gap + pad
    out = Image.new("RGB", (W, H), bg)
    dr = ImageDraw.Draw(out)
    try:
        f_title = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 26)
        f_lab = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 17)
    except Exception:
        f_title = f_lab = ImageFont.load_default()
    dr.text((pad, pad + 14), title, fill="#1b2a33", font=f_title)
    for i, (im, label) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = pad + c * (tile_w + gap)
        y = pad + head + r * (th + lab_h + gap)
        out.paste(im, (x, y))
        dr.rectangle([x, y, x + tile_w - 1, y + th - 1], outline="#d8d2c4")
        dr.text((x + 4, y + th + 8), label, fill="#334155", font=f_lab)
    out.save(out_path)
    print("saved", out_path, out.size)
    return out_path


def render_pdf_preview():
    """Render page 1 of the paid PDF (display-tray, with GLUE hatch + legend) via PyMuPDF."""
    import fitz
    m = g.STRUCTURES["display-tray"]["default"]
    doc = g.build_dieline("display-tray", m["L"], m["W"], m["H"], units="mm", mode="inner",
                          board="eflute", bleed=3.0)
    pdf = ex.to_pdf(doc)
    d = fitz.open(stream=pdf, filetype="pdf")
    pg = d[0]
    rect = pg.rect
    zoom = min(2200.0 / rect.width, 1700.0 / rect.height)
    pix = pg.get_pixmap(matrix=fitz.Matrix(zoom, zoom), alpha=False)
    full = os.path.join(WIP_DIR, "pdf_full.png")
    pix.save(full)
    # zoom crop around a GLUE tab (bottom-left corner of the tray) + bottom legend strip
    w = pix.width
    h = pix.height
    crop_path = os.path.join(WIP_DIR, "pdf_crop.png")
    # bottom-left region contains a corner glue tab and the legend line
    clip = fitz.Rect(rect.x0, rect.y1 - rect.height * 0.34, rect.x0 + rect.width * 0.42, rect.y1)
    pix2 = pg.get_pixmap(matrix=fitz.Matrix(min(3.0, zoom * 3.2), min(3.0, zoom * 3.2)), clip=clip, alpha=False)
    pix2.save(crop_path)
    d.close()
    return full, crop_path


def main():
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    try:
        pdf_full, pdf_crop = render_pdf_preview()
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1360, "height": 940}, device_scale_factor=1)
            page = ctx.new_page()
            old_page = ctx.new_page()

            # ---------- display-tray
            page.goto(BASE + "/dieline/display-tray", wait_until="networkidle")
            wait_dieline(page)
            a2 = shot(page, "#dielineSvg", "after2d_display-tray")
            to_3d(page)
            a3 = shot(page, "#fold3d", "after3d_display-tray")
            b2 = render_old_svg(old_page, "display-tray", "before2d_display-tray")
            compose(os.path.join(OUT_DIR, "before-after-display-tray.png"),
                    "Display Tray — before vs after: GLUE hatch + GLUE markers on corner glue tabs",
                    [(b2, "BEFORE (HEAD) — plain TAB faces, no glue guide"),
                     (a2, "AFTER — 45° amber GLUE hatch + GLUE markers on 4 corner glue tabs"),
                     (a3, "AFTER 3D — tabs fold cleanly inside the front/back walls")], cols=2)

            # ---------- phone-box-telescope
            page.goto(BASE + "/dieline/phone-box-telescope", wait_until="networkidle")
            wait_dieline(page)
            a2 = shot(page, "#dielineSvg", "after2d_phone-box-telescope")
            to_3d(page)
            a3 = shot(page, "#fold3d", "after3d_phone-box-telescope")
            b2 = render_old_svg(old_page, "phone-box-telescope", "before2d_phone-box-telescope")
            compose(os.path.join(OUT_DIR, "before-after-phone-box-telescope.png"),
                    "Phone Box Telescope — newly added corner glue tabs (body · cradle · lid)",
                    [(b2, "BEFORE (HEAD) — walls with no glue tabs"),
                     (a2, "AFTER — 12 corner glue tabs labelled GLUE with hatch"),
                     (a3, "AFTER 3D — clean telescope fold, zero clipping")], cols=2)

            # ---------- shipping-divider-box
            page.goto(BASE + "/dieline/shipping-divider-box", wait_until="networkidle")
            wait_dieline(page)
            a2 = shot(page, "#dielineSvg", "after2d_shipping-divider-box")
            to_3d(page)
            a3 = shot(page, "#fold3d", "after3d_shipping-divider-box")
            b2 = render_old_svg(old_page, "shipping-divider-box", "before2d_shipping-divider-box")
            compose(os.path.join(OUT_DIR, "before-after-shipping-divider-box.png"),
                    "Shipping Box + Partition — added RSC-style body glue seams (4 corner glue tabs)",
                    [(b2, "BEFORE (HEAD) — base walls had no glue tab"),
                     (a2, "AFTER — corner GLUE tabs with hatch on the body walls"),
                     (a3, "AFTER 3D — glue tabs tuck inside the back/front walls")], cols=2)

            # ---------- pillow-box
            page.goto(BASE + "/dieline/pillow-box", wait_until="networkidle")
            wait_dieline(page)
            p2 = shot(page, "#dielineSvg", "after2d_pillow-box")
            to_3d(page)
            p3 = shot(page, "#fold3d", "after3d_pillow-box")
            compose(os.path.join(OUT_DIR, "pillow-box-glue-seam.png"),
                    "Pillow Box — side GLUE SEAM hatch + 3D",
                    [(p2, "2D — GLUE SEAM hatch + GLUE marker on the side glue flap"),
                     (p3, "3D — curved pillow fold stays clean")], cols=2)

            # ---------- long-carry-mailer dual-lock plastic handle
            page.goto(BASE + "/dieline/long-carry-mailer?handle_mount=dual_lock&carry_handle=white",
                      wait_until="networkidle")
            wait_dieline(page)
            opts = page.evaluate("() => ({ mount: document.getElementById('optHandleMount') && document.getElementById('optHandleMount').value, carry: document.getElementById('optCarryHandle') && document.getElementById('optCarryHandle').value })")
            print("dual-lock page options:", opts)
            page.wait_for_timeout(500)
            d2 = shot(page, "#dielineSvg", "dual2d_long-carry-mailer")
            to_3d(page)
            page.wait_for_timeout(500)
            d3 = shot(page, "#fold3d", "dual3d_long-carry-mailer")
            compose(os.path.join(OUT_DIR, "plastic-handle-dual-lock.png"),
                    "Long Carry Mailer — handle_mount=dual_lock + white snap-in plastic handle",
                    [(d2, "2D — single slot replaced by 2 symmetric snap-in lock cutouts (CUT layer)"),
                     (d3, "3D — plastic handle's two locking feet seated into the two real holes")], cols=2)

            # ---------- paid PDF preview page (display tray, glue layer + legend)
            compose(os.path.join(OUT_DIR, "paid-pdf-glue-layer-preview.png"),
                    "Paid PDF — geometry page with GLUE hatch layer + legend (display tray, E-Flute)",
                    [(pdf_full, "Paid PDF page 1 — amber 45° GLUE hatch layer (non-cutting) + bottom legend"),
                     (pdf_crop, "Zoom — corner glue tabs: hatch, dashed outline, GLUE marker & legend line")], cols=2)

            browser.close()
    finally:
        server.shutdown()


if __name__ == "__main__":
    main()
