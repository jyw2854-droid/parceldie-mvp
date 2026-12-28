"""Generate the low-res CLEAN paid-file layout preview used in the conversion wedge.

This is the real engine output (the same clean 1:1 SVG a Single Dieline Pass unlocks) for
the Mailer Box 200 x 150 x 50 mm E-flute preset (FEFCO 0427, no watermark), rendered to a
low-resolution raster image (900 px wide WebP) so visitors can see the clean layout next to
the $5 buy button without receiving any production vector file.

Run from products/dieline-mvp (on headless Linux set LD_LIBRARY_PATH for Chromium):

    python3 scripts/make_conv_preview.py

Writes: static/samples/paid-sample-mailer-box-200x150x50-preview.webp (900 px wide).
"""
import io
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402

OUT_DIR = os.path.join(ROOT, "static", "samples")
OUT_FILE = os.path.join(OUT_DIR, "paid-sample-mailer-box-200x150x50-preview.webp")
PREVIEW_WIDTH = 900  # low-res raster preview only — never a production vector


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", mode="inner", board="eflute", bleed=3.0)
    svg = ex.to_svg(doc).decode("utf-8")
    html = ("<!doctype html><html><head><meta charset='utf-8'></head>"
            "<body style='margin:0;background:#ffffff'>" + svg + "</body></html>")

    from playwright.sync_api import sync_playwright
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox"])
        page = browser.new_page(viewport={"width": 1200, "height": 1400}, device_scale_factor=1)
        page.set_content(html)
        raw = page.locator("svg").first.screenshot()
        browser.close()

    from PIL import Image
    img = Image.open(io.BytesIO(raw)).convert("RGB")
    w = PREVIEW_WIDTH
    h = round(img.height * w / img.width)
    img = img.resize((w, h), Image.LANCZOS)
    img.save(OUT_FILE, "WEBP", quality=82, method=6)
    print("wrote %s (%dx%d, %d bytes)" % (OUT_FILE, w, h, os.path.getsize(OUT_FILE)))


if __name__ == "__main__":
    main()
