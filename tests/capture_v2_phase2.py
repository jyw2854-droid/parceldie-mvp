"""Capture BEFORE / AFTER proof screenshots for ParcelDie v2 Phase 2 (Three.js PBR 3D + studio WebP thumbs).

Usage (from products/dieline-mvp):
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
        python3 tests/capture_v2_phase2.py baseline     # live Phase 1 site -> before-*.png
    ... python3 tests/capture_v2_phase2.py after        # live Phase 2 site -> after-*.png + before-after-*.png
    ... python3 tests/capture_v2_phase2.py local        # local Flask test server (PARCELDIE_BASE) -> local-*.png

Set PARCELDIE_LIVE_BASE to override https://parceldie.com.
"""
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-v2-phase2-2026-12-25")
os.makedirs(OUT_DIR, exist_ok=True)

LIVE = os.environ.get("PARCELDIE_LIVE_BASE", "https://parceldie.com").rstrip("/")
ARGS = ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]

READY_CANVAS = ("() => { const c = document.getElementById('fold3d');"
                " const v = document.getElementById('view3d');"
                " return c && v && !v.hidden && c.width > 100 && window.PDFoldView; }")


def _wait_3d(pg, ms=2200):
    pg.wait_for_function(READY_CANVAS, timeout=30000)
    pg.wait_for_timeout(ms)


def _catalog_ready(pg):
    pg.wait_for_load_state("networkidle")
    pg.wait_for_timeout(900)
    try:
        pg.wait_for_function("() => Array.from(document.querySelectorAll('#structGrid img')).slice(0, 8).every(i => i.complete)", timeout=15000)
    except Exception:
        pass
    pg.wait_for_timeout(600)


def capture(base, prefix, viewport_shots=True):
    from playwright.sync_api import sync_playwright
    report = {"base": base, "prefix": prefix}
    with sync_playwright() as p:
        b = p.chromium.launch(args=ARGS)

        # ---- /dielines desktop 1440
        pg = b.new_page(viewport={"width": 1440, "height": 1000})
        pg.goto(base + "/dielines", wait_until="networkidle")
        _catalog_ready(pg)
        report["dielines_desktop_imgs"] = pg.evaluate("""() => Array.from(document.querySelectorAll('#structGrid img')).slice(0,6).map(i => i.currentSrc || i.src)""")
        pg.screenshot(path=os.path.join(OUT_DIR, prefix + "-dielines-desktop.png"), full_page=False)
        pg.close()

        # ---- /dielines mobile 390
        pm = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pm.goto(base + "/dielines", wait_until="networkidle")
        _catalog_ready(pm)
        pm.screenshot(path=os.path.join(OUT_DIR, prefix + "-dielines-mobile-390.png"), full_page=False)
        pm.close()

        # ---- /dieline/gable-box mobile 390
        pm = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pm.goto(base + "/dieline/gable-box", wait_until="networkidle")
        _wait_3d(pm, 2600)
        pm.screenshot(path=os.path.join(OUT_DIR, prefix + "-gable-box-mobile-390.png"), full_page=False)
        report["gable_stats"] = pm.evaluate("() => (document.getElementById('statsRow')||{}).innerText || ''")
        report["gable_renderer"] = pm.evaluate("() => (window.PDFoldView && (window.PDFoldView.rendererName || window.PDFoldView._rendererName)) || 'unknown'")
        pm.close()

        # ---- /dieline/mailer-box desktop 3D closed + 50%
        pg = b.new_page(viewport={"width": 1440, "height": 1000})
        pg.goto(base + "/dieline/mailer-box", wait_until="networkidle")
        _wait_3d(pg, 2600)
        pg.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, prefix + "-mailer-box-3d-closed.png"))
        pg.evaluate("() => { const b = document.querySelector('#view3d [data-fold=\\\"50\\\"]'); if (b) b.click(); }")
        pg.wait_for_timeout(1200)
        pg.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, prefix + "-mailer-box-3d-half.png"))
        report["mailer_renderer"] = pg.evaluate("() => (window.PDFoldView && (window.PDFoldView.rendererName || window.PDFoldView._rendererName)) || 'unknown'")
        pg.close()

        # ---- /dieline/long-carry-mailer desktop 3D (5-panel double lid + plastic carry handle)
        pg = b.new_page(viewport={"width": 1440, "height": 1000})
        pg.goto(base + "/dieline/long-carry-mailer?carry_handle=white", wait_until="networkidle")
        _wait_3d(pg, 2600)
        pg.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, prefix + "-long-carry-mailer.png"))
        pg.close()
        b.close()
    return report


def compose_before_after():
    """Stack the Phase 1 'before' /dielines desktop shot above the Phase 2 'after' shot with labels."""
    from PIL import Image, ImageDraw, ImageFont
    before = os.path.join(OUT_DIR, "before-dielines-desktop.png")
    after = os.path.join(OUT_DIR, "after-dielines-desktop.png")
    if not (os.path.exists(before) and os.path.exists(after)):
        return None
    a = Image.open(before).convert("RGB")
    b = Image.open(after).convert("RGB")
    W = max(a.width, b.width)
    H = a.height + b.height + 96
    out = Image.new("RGB", (W, H), "#1b2a33")
    d = ImageDraw.Draw(out)
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 30)
        small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 20)
    except Exception:
        font = small = ImageFont.load_default()
    d.text((24, 10), "BEFORE — ParcelDie v2 Phase 1: server SVG 'brown brick' tiles", fill="#ffffff", font=font)
    d.text((W - 360, 18), "parceldie.com/dielines · 1440px", fill="#9fb1bd", font=small)
    out.paste(a, (0, 58))
    y2 = 58 + a.height
    d.rectangle([0, y2, W, y2 + 58], fill="#1b2a33")
    d.text((24, y2 + 6), "AFTER — ParcelDie v2 Phase 2: self-hosted Three.js PBR studio-lit WebP thumbnails", fill="#ffffff", font=font)
    out.paste(b, (0, y2 + 58))
    path = os.path.join(OUT_DIR, "before-after-dielines-desktop.png")
    out.save(path)
    return path


def main():
    mode = sys.argv[1] if len(sys.argv) > 1 else "baseline"
    if mode == "baseline":
        base, prefix = LIVE, "before"
    elif mode == "after":
        base, prefix = LIVE, "after"
    elif mode == "local":
        base, prefix = os.environ.get("PARCELDIE_BASE", "http://127.0.0.1:5077"), os.environ.get("PREFIX", "local")
    else:
        raise SystemExit("mode must be baseline | after | local")
    rep = capture(base, prefix)
    if mode == "after":
        rep["before_after"] = compose_before_after()
    print(rep)


if __name__ == "__main__":
    main()
