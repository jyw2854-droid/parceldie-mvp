"""Wave 2 visual QA: contact sheets of all 30 new structures (thumbnail, 2D dieline, 3D closed /
50%) + the 75-structure catalog sheet + the two studio-bar / flute-clip blemish checks.

Run (from products/dieline-mvp):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/qa_wave2_sheets.py
Outputs to downloads/parceldie-wave2-75-2026-12-24/.
"""
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-wave2-75-2026-12-24")

_TMP = tempfile.mkdtemp(prefix="parceldie-wave1-qa-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "qa.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402

PORT = 5298
BASE = "http://127.0.0.1:%d" % PORT

WAVE2_30 = [
    "macaron-sleeve-tray", "cupcake-carrier-4", "donut-flat-box", "popcorn-box", "sushi-boat-tray",
    "hotdog-tray", "sandwich-wedge", "egg-carton-6", "wine-neck-carrier", "beer-can-wrap-4",
    "round-cylinder-tube", "oval-tube-box", "coffee-bag-gusset", "angled-tuck-box", "steep-collar-jar-box",
    "header-bag-card", "euro-hang-box", "tear-away-display-box", "trapezoid-cosmetic-box", "garment-flat-box",
    "bowtie-mailer", "petal-top-box", "treasure-chest-box", "star-box", "lantern-gable-box",
    "corner-crush-mailer", "folder-pocket-a4", "magazine-file-holder", "counter-easel-stand", "bin-divider-tote",
]


def wait_dieline(page):
    page.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }",
        timeout=15000)
    page.wait_for_timeout(150)


def make_sheet(items, cols, cell_w, cell_h, out_path, title=None, label_h=20):
    """items: list of (label, PIL.Image) -> labelled grid sheet."""
    rows = (len(items) + cols - 1) // cols
    pad = 10
    top = 34 if title else pad
    W = pad + cols * (cell_w + pad)
    H = top + rows * (cell_h + label_h + pad) + pad
    sheet = Image.new("RGB", (W, H), (255, 252, 246))
    d = ImageDraw.Draw(sheet)
    if title:
        d.rectangle([0, 0, W, 30], fill=(27, 42, 51))
        d.text((12, 9), title, fill=(255, 255, 255))
    for i, (label, im) in enumerate(items):
        r, c = divmod(i, cols)
        x = pad + c * (cell_w + pad)
        y = top + r * (cell_h + label_h + pad)
        if im is not None:
            im2 = im.convert("RGB")
            im2.thumbnail((cell_w, cell_h), Image.LANCZOS)
            sheet.paste(im2, (x + (cell_w - im2.width) // 2, y + (cell_h - im2.height) // 2))
        d.text((x + 2, y + cell_h + 4), label, fill=(30, 40, 50))
    os.makedirs(os.path.dirname(out_path), exist_ok=True)
    sheet.save(out_path)
    print("  sheet", out_path, sheet.size)


def run():
    os.makedirs(OUT_DIR, exist_ok=True)
    tmp = os.path.join(OUT_DIR, "_parts")
    os.makedirs(tmp, exist_ok=True)
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.4)

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport={"width": 1200, "height": 900}, device_scale_factor=1)
        page = ctx.new_page()
        errors = []
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)

        # ---- 28 thumbnails straight from /thumb/<slug>.svg
        thumb_items = []
        for slug in WAVE2_30:
            page.goto(BASE + "/dieline/" + slug, wait_until="networkidle")
            wait_dieline(page)
            # element screenshot of the 2D dieline stage
            p2 = os.path.join(tmp, "2d-" + slug + ".png")
            page.locator("#view2d").screenshot(path=p2)
            # thumbnail (img element inside the generator page if present, else open the svg)
            thumb_path = os.path.join(tmp, "th-" + slug + ".png")
            page.goto(BASE + "/thumb/" + slug + ".svg", wait_until="load")
            page.set_viewport_size({"width": 264, "height": 168})
            page.screenshot(path=thumb_path)
            page.set_viewport_size({"width": 1200, "height": 900})
            thumb_items.append((slug, Image.open(thumb_path).copy()))

            # 3D closed and half
            page.goto(BASE + "/dieline/" + slug, wait_until="networkidle")
            wait_dieline(page)
            page.click('.stage-tab[data-view="3d"]')
            page.wait_for_timeout(450)
            p3 = os.path.join(tmp, "3d100-" + slug + ".png")
            page.locator("#view3d").screenshot(path=p3)
            page.eval_on_selector("#foldSlider", "el => { el.value = 50; el.dispatchEvent(new Event('input', {bubbles: true})); }")
            page.wait_for_timeout(300)
            p5 = os.path.join(tmp, "3d50-" + slug + ".png")
            page.locator("#view3d").screenshot(path=p5)
            print("  captured", slug)

        make_sheet(thumb_items, 4, 264, 168, os.path.join(OUT_DIR, "01-wave2-30-thumbnails.png"),
                   "Wave 2 · 30 new structures — catalog thumbnails (2D dieline + 3D folded)")
        dieline_items = [(s, Image.open(os.path.join(tmp, "2d-" + s + ".png")).copy()) for s in WAVE2_30]
        make_sheet(dieline_items, 4, 300, 230, os.path.join(OUT_DIR, "02-wave2-30-dielines-2d.png"),
                   "Wave 2 · 30 new structures — 2D dieline (generator)")
        closed_items = [(s, Image.open(os.path.join(tmp, "3d100-" + s + ".png")).copy()) for s in WAVE2_30]
        make_sheet(closed_items, 4, 300, 330, os.path.join(OUT_DIR, "03-wave2-30-3d-closed.png"),
                   "Wave 2 · 30 new structures — 3D folded closed (100%)")
        half_items = [(s, Image.open(os.path.join(tmp, "3d50-" + s + ".png")).copy()) for s in WAVE2_30]
        make_sheet(half_items, 4, 300, 330, os.path.join(OUT_DIR, "04-wave2-30-3d-half.png"),
                   "Wave 2 · 30 new structures — 3D half folded (50%)")

        # ---- 45-structure catalog contact sheet (real /thumb/<slug>.svg endpoints)
        page.goto(BASE + "/dielines", wait_until="networkidle")
        page.wait_for_timeout(500)
        page.evaluate("""async () => {
            document.querySelectorAll('img.thumb-img').forEach(i => { i.loading = 'eager'; });
        }""")
        page.wait_for_function("() => Array.from(document.querySelectorAll('img.thumb-img')).every(i => i.complete && i.naturalWidth > 0)", timeout=30000)
        page.screenshot(path=os.path.join(OUT_DIR, "05-catalog-75-desktop-top.png"))
        page.screenshot(path=os.path.join(OUT_DIR, "05b-catalog-75-desktop-full.png"), full_page=True)
        # thumbnail grid sheet of all 45 via a standalone page
        sp = ctx.new_page()
        sp.set_viewport_size({"width": 2660, "height": 3400})
        html = "<html><body style='margin:0;background:#fff;font:11px sans-serif'><div style='display:grid;grid-template-columns:repeat(9,296px)'>"
        for slug in g.STRUCTURE_ORDER:
            html += "<div style='padding:4px'><img src='%s/thumb/%s.svg' width='264' height='168' style='display:block'><div>%s</div></div>" % (BASE, slug, slug)
        html += "</div></body></html>"
        sp.set_content(html, wait_until="networkidle")
        sp.wait_for_timeout(500)
        sp.screenshot(path=os.path.join(OUT_DIR, "06-catalog-75-thumbnails-sheet.png"), full_page=True)
        sp.close()

        # ---- templates view still fine
        page.goto(BASE + "/dielines?view=templates", wait_until="networkidle")
        page.wait_for_timeout(300)
        page.screenshot(path=os.path.join(OUT_DIR, "07-templates-view-100-top.png"))

        # ---- blemish check 1 & 2: coffee_kraft mockup example at 1200 wide (studio bar wraps)
        page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(page)
        page.click('.example-chip[data-example="coffee_kraft"]')
        page.wait_for_timeout(500)
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(700)
        page.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, "08-example-coffee-kraft-fixed.png"))
        # geometric check: hint bottom must be above the 3D canvas top (no overlap with studio bar), and compare rects
        info = page.evaluate("""() => {
            const hint = document.querySelector('.canvas-hint');
            const bar = document.getElementById('studioBar');
            const cv = document.getElementById('fold3d');
            const hr = hint.getBoundingClientRect(), br = bar.getBoundingClientRect(), cr = cv.getBoundingClientRect();
            const labels = [...document.querySelectorAll('.studio-field label')].map(e => e.getBoundingClientRect());
            const overlap = labels.some(l => !(l.right <= hr.left || l.left >= hr.right || l.bottom <= hr.top || l.top >= hr.bottom));
            return {hint: [hr.top, hr.bottom], bar: [br.top, br.bottom], canvas: cr.top, labelOverlap: overlap,
                    hintVisible: getComputedStyle(hint).display !== 'none'};
        }""")
        print("  studio hint layout:", info)

        # ---- divider hint 3D screenshot (mailer box with cross divider)
        page.goto(BASE + "/dieline/mailer-box?L=280&W=200&H=80&board=eflute&mode=inner&bleed=3", wait_until="networkidle")
        wait_dieline(page)
        try:
            page.select_option("#insertMode", "cross")
            page.wait_for_timeout(500)
        except Exception as e:
            print("  insert select:", e)
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(600)
        page.eval_on_selector("#foldSlider", "el => { el.value = 55; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.wait_for_timeout(500)
        page.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, "09-divider-hint-3d-fixed.png"))
        print("  page errors:", errors[:5])
        browser.close()
    server.shutdown()
    print("QA sheets done ->", OUT_DIR)


if __name__ == "__main__":
    run()
