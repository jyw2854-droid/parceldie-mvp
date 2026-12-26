"""Bake the home-page design-preset cards from the REAL generator 3D engine (2026-12-26).

For each preset in app.MOCKUP_CARDS it opens the live generator page at `?example=<id>`, waits
for the fold-pbr.js WebGL render, and screenshots the #fold3d canvas (the exact box the card
links to — same structure, size, colours and text). Output: static/mockups/example-*.webp at
960×720 (2x from a 480×360 canvas box).

Run from products/dieline-mvp:
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 scripts/capture_mockup_examples.py
"""
import io
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

TMP = tempfile.mkdtemp(prefix="parceldie-mockup-")
os.environ["PARCELDIE_DB"] = os.path.join(TMP, "mockup.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

import app as A  # noqa: E402

ARGS = ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]

try:
    import numpy as np  # noqa: E402
except Exception:  # pragma: no cover
    np = None


def frame_to_4x3(im, size=(960, 720), pad_frac=0.10):
    """Crop the render to the box itself and letterbox it into 960×720 (no squashing)."""
    W, H = im.size
    if np is not None:
        arr = np.asarray(im).astype("float32")
        bg = arr[:12, :12].reshape(-1, 3).mean(axis=0)
        diff = np.abs(arr - bg).sum(axis=2)
        ys, xs = np.where(diff > 26)
        if len(xs) > 100:
            x0, x1 = int(xs.min()), int(xs.max())
            y0, y1 = int(ys.min()), int(ys.max())
            mx = int((x1 - x0) * pad_frac) + 24
            my = int((y1 - y0) * pad_frac) + 24
            x0, y0 = max(0, x0 - mx), max(0, y0 - my)
            x1, y1 = min(W, x1 + mx), min(H, y1 + my)
            im = im.crop((x0, y0, x1, y1))
    cw, ch = im.size
    scale = min(size[0] / cw, size[1] / ch)
    nw, nh = max(1, int(cw * scale)), max(1, int(ch * scale))
    im = im.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGB", size, im.getpixel((2, 2)))
    canvas.paste(im, ((size[0] - nw) // 2, (size[1] - nh) // 2))
    return canvas


def main():
    out_dir = os.path.join(ROOT, "static", "mockups")
    os.makedirs(out_dir, exist_ok=True)
    srv = make_server("127.0.0.1", 0, A.app, threaded=True)
    port = srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    base = "http://127.0.0.1:%d" % port
    failures = []
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=ARGS)
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=2)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append("pageerror: %s" % e))
        page.on("console", lambda m: errors.append("console: %s" % m.text) if m.type == "error" else None)
        for card in A.MOCKUP_CARDS:
            url = "%s/dieline/%s?example=%s" % (base, card["slug"], card["example"])
            page.goto(url, wait_until="networkidle", timeout=60000)
            # wait for the PBR WebGL backend and a rendered 3D canvas
            page.wait_for_function(
                "() => !!(window.PDFoldView && window.PDFoldView.__backend && window.PDFoldView.__backend.renderer)",
                timeout=60000)
            page.wait_for_timeout(1200)
            page.evaluate("() => { try { window.PDFoldView.setFold(1); window.PDFoldView.resize(); window.PDFoldView.draw(); } catch(e){} }")
            page.wait_for_timeout(400)
            dims = page.evaluate("() => { const c = document.getElementById('fold3d'); const r = c.getBoundingClientRect(); return {w: Math.round(r.width), h: Math.round(r.height)}; }")
            el = page.query_selector("#fold3d")
            im = None
            for z in (1.0, 0.86, 0.74, 0.64, 0.55):
                page.evaluate("() => { window.PDFoldView.setZoom(%s); window.PDFoldView.draw(); }" % z)
                page.wait_for_timeout(300)
                cand = Image.open(io.BytesIO(el.screenshot(type="png"))).convert("RGB")
                W, H = cand.size
                touches = False
                if np is not None:
                    arr = np.asarray(cand).astype("float32")
                    bg = arr[:12, :12].reshape(-1, 3).mean(axis=0)
                    ys, xs = np.where(np.abs(arr - bg).sum(axis=2) > 30)
                    if len(xs):
                        touches = (xs.min() <= W * 0.03 or xs.max() >= W * 0.97 or
                                   ys.min() <= H * 0.05 or ys.max() >= H * 0.95)
                im = cand
                if not touches:
                    break
            im = frame_to_4x3(im, (960, 720))
            outp = os.path.join(out_dir, card["file"])
            im.save(outp, "WEBP", quality=88, method=6)
            print("saved", outp, im.size, "canvas css", dims, "bytes", os.path.getsize(outp))
        if errors:
            failures.extend(errors[:10])
        browser.close()
    srv.shutdown()
    if failures:
        print("ERRORS:", failures)
        sys.exit(1)
    print("OK — %d mockup renders" % len(A.MOCKUP_CARDS))


if __name__ == "__main__":
    main()
