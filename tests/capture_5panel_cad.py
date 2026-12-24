"""Capture the 2026-12-24 5-panel double-lid CAD rebuild proof screenshots (Long Carry Mailer #101).

Run from products/dieline-mvp:
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
        python3 tests/capture_5panel_cad.py

Starts the Flask app on a local port with a throw-away SQLite DB, drives local Chromium over the
rebuilt long-carry-mailer (5-panel CAD layout: outer lid euro dog-bone exit + inner-lid twin pin
slots + side closure flaps + dust flaps + hidden lock tab) and composes:
  downloads/parceldie-5panel-cad-2026-12-24/
    after-5panel-2d-vs-cad.png            our new 2D dieline next to the user's CAD drawing
    after-5panel-3d-fold-sequence.png     0% flat -> 50% closing -> 75% inner lid (2 pin slots) -> 100% closed + handle
    after-5panel-handle-colors.png        none vs white vs black snap-in plastic handle
"""
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-5panel-cad-2026-12-24")
WIP_DIR = os.path.join(OUT_DIR, "wip")
os.makedirs(WIP_DIR, exist_ok=True)
CAD_SRC = os.path.join(WORKSPACE, "attachments", "2026-12-24", "image-c8d96d2c430343629e14f8ce3c23bcb1.jpg")

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-5panel-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e-5panel.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import app as A  # noqa: E402

PORT = 5199
BASE = "http://127.0.0.1:%d" % PORT


def wait_dieline(page):
    page.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }",
        timeout=20000)
    page.wait_for_timeout(400)


def to_3d(page):
    page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
    page.wait_for_timeout(600)


def set_fold(page, pct):
    page.evaluate("""(v) => { const s = document.getElementById('foldSlider');
        if (s) { s.value = String(v); s.dispatchEvent(new Event('input', {bubbles: true})); }
        else if (window.PDFoldView) { PDFoldView.setFold(v / 100.0); } }""", pct)
    page.wait_for_timeout(500)


def cam(page, yaw=-0.80, pitch=0.36):
    page.evaluate("(a) => { PDFoldView.yaw = a[0]; PDFoldView.pitch = a[1]; PDFoldView.draw(); }", [yaw, pitch])
    page.wait_for_timeout(250)


def shot(page, selector, name):
    path = os.path.join(WIP_DIR, name + ".png")
    page.locator(selector).screenshot(path=path)
    return path


def compose(out_path, title, panels, cols=2, tile_w=680, bg="#f6f2e9"):
    tiles = []
    for src in panels:
        src_path = src[0]
        label = src[1]
        im = Image.open(src_path).convert("RGB")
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


def main():
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    errors = []
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            page = ctx.new_page()
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errors.append(str(e)))

            # ---------- 1. 2D dieline vs the user's CAD drawing
            page.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(page)
            info = page.evaluate("""() => {
                const d = window.PAGE_DATA && window.PAGE_DATA.doc;
                const hs = (d ? d.layers.holes : []).map(h => [h.face, h.kind]);
                const cs = (d ? d.layers.cut : []).map(c => [c.kind || 'outline', !!c.closed]);
                return { holes: hs, cut: cs, sig: document.getElementById('dielineSvg').getAttribute('data-signature') };
            }""")
            print("default holes:", info["holes"])
            print("default cut:", info["cut"])
            p2d = shot(page, "#dielineSvg", "2d_default")

            # CAD reference: crop the drawing area of the user's image (drop the big margins)
            if os.path.exists(CAD_SRC):
                cad = Image.open(CAD_SRC).convert("RGB")
                w, h = cad.size
                cad_crop = cad.crop((int(w * 0.015), int(h * 0.02), int(w * 0.985), int(h * 0.97)))
                cad_path = os.path.join(WIP_DIR, "cad_ref.png")
                cad_crop.save(cad_path)
            else:
                cad_path = p2d
            compose(os.path.join(OUT_DIR, "after-5panel-2d-vs-cad.png"),
                    "Long Carry Mailer (#101) — rebuilt to the user's 5-panel double-lid CAD (720 × 250 × 250)",
                    [(p2d, "OUR 2D DIELINE — 5 panels · euro dog-bone · 2 pin slots · lock tab · 4 dust + 2 side flaps"),
                     (cad_path, "USER CAD — PET COOL MAT drawing: 121×22 Ø42 euro, 120×39.5 tab, 62×86 lock tab, 13×22.5 slots")],
                    cols=2, tile_w=820)

            # ---------- 2. 3D fold sequence (plain card for 0/50/75 so the 2 pin slots show; white handle at 100%)
            page.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(page)
            to_3d(page)
            cam(page, yaw=-0.80, pitch=0.36)
            seq = {}
            for pct in (0, 50, 75):
                set_fold(page, pct)
                seq[pct] = shot(page, "#fold3d", "fold_%d" % pct)
            # 75% from a top view: inner lid closed, the 2 vertical pin slots clearly exposed
            set_fold(page, 75)
            cam(page, yaw=-0.55, pitch=0.78)
            seq["inner_top"] = shot(page, "#fold3d", "inner_top")

            page.goto(BASE + "/dieline/long-carry-mailer?carry_handle=white", wait_until="networkidle")
            wait_dieline(page)
            to_3d(page)
            cam(page, yaw=-0.80, pitch=0.36)
            ch = page.evaluate("() => PDFoldView.model.carryHandle")
            print("carryHandle:", ch)
            set_fold(page, 100)
            seq[100] = shot(page, "#fold3d", "fold_100")
            cam(page, yaw=-1.05, pitch=0.46)
            seq["closed_iso"] = shot(page, "#fold3d", "closed_iso")
            set_fold(page, 75)
            cam(page, yaw=-0.70, pitch=0.58)
            seq["inner_iso"] = shot(page, "#fold3d", "inner_iso")

            compose(os.path.join(OUT_DIR, "after-5panel-3d-fold-sequence.png"),
                    "Long Carry Mailer — 5-panel fold sequence (0% → 50% → 75% inner lid + 2 pin slots → 100% closed + handle)",
                    [(seq[0], "0% — flat blank: 5 panels, side closure + dust flaps, outer-lid euro cutout"),
                     (seq[50], "50% — flaps + walls folding, inner lid mid-swing"),
                     (seq[75], "75% — inner lid closed: 2 pin slots exposed, outer lid still upright"),
                     (seq[100], "100% — outer lid closed: euro dog-bone over the slots, handle emerges UP")],
                    cols=2, tile_w=680)

            compose(os.path.join(OUT_DIR, "after-5panel-3d-fold-inner-and-closed-iso.png"),
                    "Long Carry Mailer — 3D detail: 75% inner-lid pin slots (plain + handle) and 100% closed iso",
                    [(seq["inner_top"], "75% top view — 2 vertical pin slots on the inner-lid centre line"),
                     (seq["inner_iso"], "75% with white handle — feet snapped into the 2 pin slots"),
                     (seq["closed_iso"], "100% closed — euro dog-bone over the pin slots, strap through it")],
                    cols=2, tile_w=680)

            # ---------- 3. handle colours: none vs white vs black
            tiles = []
            for hnd, label in (("none", "none — card euro dog-bone + 2 pin slots only"),
                               ("white", "white — feet in inner-lid pin slots, arch through euro hole"),
                               ("black", "black — snap-in plastic handle")):
                page.goto(BASE + "/dieline/long-carry-mailer?carry_handle=" + hnd, wait_until="networkidle")
                wait_dieline(page)
                to_3d(page)
                cam(page, yaw=-0.80, pitch=0.40)
                set_fold(page, 100)
                tiles.append((shot(page, "#fold3d", "handle_%s" % hnd), label))
            compose(os.path.join(OUT_DIR, "after-5panel-handle-colors.png"),
                    "Long Carry Mailer — snap-in plastic carry handle colours on the rebuilt 5-panel CAD blank",
                    tiles, cols=3, tile_w=560)

            browser.close()
    finally:
        server.shutdown()
    bad = [e for e in errors if "402" not in e]
    print("console/page errors:", bad[:5])
    if bad:
        sys.exit(2)


if __name__ == "__main__":
    main()
