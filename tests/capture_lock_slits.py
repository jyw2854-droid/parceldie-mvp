"""Capture before/after proof screenshots for the 2026-12-24 receiving lock-slit audit.

Run from products/dieline-mvp:
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
        python3 tests/capture_lock_slits.py --before     # capture the pre-change blanks (HEAD before slits)
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
        python3 tests/capture_lock_slits.py              # capture after + compose the proof sheets

Starts the Flask app on a local port with a throw-away SQLite DB, drives local Chromium over the
key audited structures and saves:
  downloads/parceldie-lock-slits-2026-12-24/
    before-after-mailer-box-slots.png
    before-after-clamshell-bento-egg.png
    after-lock-slits-sheet.png
"""
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-lock-slits-2026-12-24")
WIP_BEFORE = os.path.join(OUT_DIR, "wip_before")
WIP_AFTER = os.path.join(OUT_DIR, "wip_after")
for d in (WIP_BEFORE, WIP_AFTER):
    os.makedirs(d, exist_ok=True)

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-lockslits-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e-lockslits.db")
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

# structures used in the proof sheets
SLUGS_2D = [
    "burger-clamshell", "bento-lunch-box", "egg-carton-6", "donut-flat-box",
    "shoe-box-hinged", "double-lid-mailer", "corner-crush-mailer", "bowtie-mailer",
    "eyeglasses-case-box", "business-card-box", "envelope-clasp-mailer", "watch-pillow-box",
    "flip-top-box", "vinyl-lp-mailer", "angled-tuck-box",
]
SLUGS_3D = ["burger-clamshell", "bento-lunch-box", "egg-carton-6", "envelope-clasp-mailer"]
SLUGS_BEFORE_AFTER = ["burger-clamshell", "bento-lunch-box", "egg-carton-6",
                      "envelope-clasp-mailer", "donut-flat-box", "watch-pillow-box"]
SLUGS_MAILER = ["mailer-box"]


def wait_dieline(page):
    page.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }",
        timeout=20000)
    page.wait_for_timeout(400)


def to_3d(page):
    page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
    page.wait_for_timeout(650)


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


def shot(page, selector, path):
    page.locator(selector).screenshot(path=path)
    return path


def capture(page, slug, out_dir, with_3d=False):
    page.goto(BASE + "/dieline/" + slug, wait_until="networkidle")
    wait_dieline(page)
    info = page.evaluate("""() => {
        const pd = JSON.parse(document.getElementById('pageData').textContent);
        const d = pd && pd.doc;
        const hs = ((d && d.layers && d.layers.holes) || []).filter(h => h.kind === 'lock_slit').map(h => h.face);
        return { lock_slits: hs, sig: document.getElementById('dielineSvg').getAttribute('data-signature') };
    }""")
    p2d = shot(page, "#dielineSvg", os.path.join(out_dir, slug + "_2d.png"))
    p3d = None
    if with_3d:
        to_3d(page)
        cam(page)
        set_fold(page, 100)
        p3d = shot(page, "#fold3d", os.path.join(out_dir, slug + "_3d.png"))
        to_2d(page)
    print(slug, info)
    return p2d, p3d


def compose(out_path, title, panels, cols=2, tile_w=680, bg="#f6f2e9"):
    tiles = []
    for src, label in panels:
        im = Image.open(src).convert("RGB")
        h = int(round(im.height * tile_w / im.width))
        im = im.resize((tile_w, h), Image.LANCZOS)
        tiles.append((im, label))
    pad, gap, head, lab_h = 22, 18, 64, 62
    rows = (len(tiles) + cols - 1) // cols
    th = max(t[0].height for t in tiles)
    W = pad * 2 + cols * tile_w + (cols - 1) * gap
    H = pad + head + rows * (th + lab_h) + (rows - 1) * gap + pad
    out = Image.new("RGB", (W, H), bg)
    dr = ImageDraw.Draw(out)
    try:
        f_path = "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"
        f_l_path = "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf"
        f_title = ImageFont.truetype(f_path, 26)
        f_lab = ImageFont.truetype(f_l_path, 17)
    except Exception:
        f_title = f_lab = ImageFont.load_default()
    # shrink the title until it fits the sheet width
    tsize = 26
    while tsize > 12 and dr.textlength(title, font=ImageFont.truetype(f_path, tsize)) > W - 2 * pad:
        tsize -= 1
    try:
        f_title = ImageFont.truetype(f_path, tsize)
    except Exception:
        pass
    dr.text((pad, pad + 14), title, fill="#1b2a33", font=f_title)

    def wrap(text, font, max_w):
        words = text.split(" ")
        lines, cur = [], ""
        for wd in words:
            trial = (cur + " " + wd).strip()
            if dr.textlength(trial, font=font) <= max_w or not cur:
                cur = trial
            else:
                lines.append(cur)
                cur = wd
        if cur:
            lines.append(cur)
        return lines

    for i, (im, label) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = pad + c * (tile_w + gap)
        y = pad + head + r * (th + lab_h + gap)
        out.paste(im, (x, y))
        dr.rectangle([x, y, x + tile_w - 1, y + th - 1], outline="#d8d2c4")
        for li, line in enumerate(wrap(label, f_lab, tile_w - 8)[:3]):
            dr.text((x + 4, y + th + 6 + li * 18), line, fill="#334155", font=f_lab)
    out.save(out_path)
    print("saved", out_path, out.size)
    return out_path


def main():
    before = "--before" in sys.argv
    out_dir = WIP_BEFORE if before else WIP_AFTER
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

            for slug in SLUGS_MAILER + SLUGS_2D + [s for s in SLUGS_BEFORE_AFTER if s not in SLUGS_2D]:
                capture(page, slug, out_dir, with_3d=(slug in SLUGS_3D or slug in SLUGS_MAILER))
            browser.close()
    finally:
        server.shutdown()
    bad = [e for e in errors if "402" not in e]
    print("console/page errors:", bad[:5])
    if bad:
        sys.exit(2)

    if before:
        print("before captures saved to", WIP_BEFORE)
        return

    # ---------- compose proof sheets
    def bp(slug, which):
        return os.path.join(WIP_BEFORE, slug + "_" + which + ".png")

    def ap(slug, which):
        return os.path.join(WIP_AFTER, slug + "_" + which + ".png")

    compose(os.path.join(OUT_DIR, "before-after-mailer-box-slots.png"),
            "Mailer Box — 4 base lock slots ALREADY receive the rolled inner-wall tabs (verified, no change)",
            [(bp("mailer-box", "2d"), "BEFORE 2D (live 33746f9) — 4 base lock slots at the foot of the rolled side walls"),
             (ap("mailer-box", "2d"), "AFTER 2D — unchanged: the 4 base slots ALREADY receive the inner-wall locking tabs"),
             (bp("mailer-box", "3d"), "BEFORE 3D closed — rolled double side walls fold down with their lock tabs seated in the 4 base slots"),
             (ap("mailer-box", "3d"), "AFTER 3D closed — unchanged; front tuck flap is a friction tuck inside the front wall")],
            cols=2)

    panels = []
    for slug in ("burger-clamshell", "bento-lunch-box", "egg-carton-6"):
        panels.append((bp(slug, "2d"), "%s — BEFORE 2D: tuck/lock tab present, no receiving slit on the wall" % slug))
        panels.append((ap(slug, "2d"), "%s — AFTER 2D: die-cut CUT receiving slit(s) cut in the wall opposite the tab tip" % slug))
    compose(os.path.join(OUT_DIR, "before-after-clamshell-bento-egg.png"),
            "Receiving lock slits added — Burger Clamshell · Bento Lunch Box · Egg Carton 6",
            panels, cols=2, tile_w=620)

    sheet = []
    for slug in SLUGS_2D:
        sheet.append((ap(slug, "2d"), "%s — 2D dieline with new CUT lock_slit hole(s)" % slug))
    for slug in SLUGS_3D:
        sheet.append((ap(slug, "3d"), "%s — 3D closed with the receiving slit pierced through the wall" % slug))
    compose(os.path.join(OUT_DIR, "after-lock-slits-sheet.png"),
            "After — receiving lock slits (CUT layer, kind=lock_slit) on 15 audited structures",
            sheet, cols=3, tile_w=520)


if __name__ == "__main__":
    main()
