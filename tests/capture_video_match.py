"""Capture the 2026-12-24 video-match proof screenshots for the Long Carry Mailer (#101).

Run from products/dieline-mvp:
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
        python3 tests/capture_video_match.py

Starts the Flask app on a local port with a throw-away SQLite DB, drives local Chromium over the
video-matched long-carry-mailer (default dog-bone lid slot + front lock hole + back lock slits)
and its vertical (위아래) dual_lock plastic handle, saves frame captures and composes:
  downloads/parceldie-video-match-2026-12-24/
    after-lcm-2d-3d.png        2D dieline + 3D closed (default) + 3D open ~40%
    after-lcm-open-50-100.png  3D fold 0% / 50% / 100%
    after-lcm-dual-lock.png    2D + 3D closed with handle_mount=dual_lock&carry_handle=white
"""
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-video-match-2026-12-24")
WIP_DIR = os.path.join(OUT_DIR, "wip")
os.makedirs(WIP_DIR, exist_ok=True)

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-videomatch-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e-videomatch.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import app as A  # noqa: E402

PORT = 5198
BASE = "http://127.0.0.1:%d" % PORT


def wait_dieline(page):
    page.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }",
        timeout=20000)
    page.wait_for_timeout(400)


def to_3d(page):
    page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
    page.wait_for_timeout(600)


def to_2d(page):
    page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"2d\"]').click(); }")
    page.wait_for_timeout(350)


def set_fold(page, pct):
    page.evaluate("""(v) => { const s = document.getElementById('foldSlider');
        if (s) { s.value = String(v); s.dispatchEvent(new Event('input', {bubbles: true})); }
        else if (window.PDFoldView) { PDFoldView.setFold(v / 100.0); } }""", pct)
    page.wait_for_timeout(450)


def cam(page, yaw=-0.95, pitch=0.32):
    page.evaluate("(a) => { PDFoldView.yaw = a[0]; PDFoldView.pitch = a[1]; PDFoldView.draw(); }", [yaw, pitch])
    page.wait_for_timeout(250)


def shot(page, selector, name):
    path = os.path.join(WIP_DIR, name + ".png")
    page.locator(selector).screenshot(path=path)
    return path


def compose(out_path, title, panels, cols=2, tile_w=680, bg="#f6f2e9"):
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

            # ---------- default (slot) LCM
            page.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(page)
            info = page.evaluate("""() => {
                const d = window.PAGE_DATA && window.PAGE_DATA.doc;
                const hs = (d ? d.layers.holes : []).map(h => [h.face, h.kind]);
                return { holes: hs, sig: document.getElementById('dielineSvg').getAttribute('data-signature') };
            }""")
            print("default holes:", info["holes"])
            p2d = shot(page, "#dielineSvg", "2d_default")
            to_3d(page)
            cam(page)
            set_fold(page, 100)
            p3d_closed = shot(page, "#fold3d", "3d_closed")
            set_fold(page, 60)
            p3d_open = shot(page, "#fold3d", "3d_open60")
            # 0 / 50 / 100 for the open sheet
            o_paths = {}
            for pct in (0, 50, 100):
                set_fold(page, pct)
                o_paths[pct] = shot(page, "#fold3d", "fold_%d" % pct)

            compose(os.path.join(OUT_DIR, "after-lcm-2d-3d.png"),
                    "Long Carry Mailer (#101) — video-matched blank: dog-bone lid slot + front lock hole + back lock slits",
                    [(p2d, "2D dieline — lid dog-bone slot (top), front lock hole (below), 2 back lock slits, centre tuck tab with notch"),
                     (p3d_closed, "3D closed — dog-bone handle slot on the lid + lock hole directly BELOW on the front wall (top/bottom pair)"),
                     (p3d_open, "3D open ~60% — lid + centre tuck tab lifted, front lock hole revealed")], cols=2)
            compose(os.path.join(OUT_DIR, "after-lcm-open-50-100.png"),
                    "Long Carry Mailer — 3D fold 0% / 50% / 100%",
                    [(o_paths[0], "0% — flat blank: lid slot, front lock hole, back slits, wings, tuck tab"),
                     (o_paths[50], "50% — wings + walls folding"),
                     (o_paths[100], "100% — closed box: tuck tab over the front wall, lock hole below the slot")], cols=3)

            # ---------- vertical dual_lock + white snap-in handle
            page.goto(BASE + "/dieline/long-carry-mailer?handle_mount=dual_lock&carry_handle=white",
                      wait_until="networkidle")
            wait_dieline(page)
            opt = page.evaluate("() => ({ mount: document.getElementById('optHandleMount').value, carry: document.getElementById('optCarryHandle').value })")
            print("dual-lock options:", opt)
            d2d = shot(page, "#dielineSvg", "2d_dual")
            to_3d(page)
            cam(page)
            set_fold(page, 100)
            ch = page.evaluate("() => PDFoldView.model.carryHandle")
            print("carryHandle:", ch)
            d3d = shot(page, "#fold3d", "3d_dual_closed")
            cam(page, yaw=-1.25, pitch=0.20)
            d3d_front = shot(page, "#fold3d", "3d_dual_front")
            compose(os.path.join(OUT_DIR, "after-lcm-dual-lock.png"),
                    "Long Carry Mailer — handle_mount=dual_lock (top + bottom pair) + white snap-in plastic handle",
                    [(d2d, "2D — two lock cutouts: dog-bone slot on the lid (top) + lock hole on the front wall (below)"),
                     (d3d, "3D closed — one foot in the lid slot, one in the front lock hole, strap arches over the edge"),
                     (d3d_front, "3D front view — top-and-bottom lock pair")], cols=2)

            browser.close()
    finally:
        server.shutdown()
    bad = [e for e in errors if "402" not in e]
    print("console/page errors:", bad[:5])
    if bad:
        sys.exit(2)


if __name__ == "__main__":
    main()
