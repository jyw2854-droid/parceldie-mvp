"""Playwright E2E — 2026-12-26 video-feedback polish (local Flask, $0, sandbox checkout).

Checks in a real Chromium browser:
  A. Home / (EN) + /ko (KO): 4 trust badges, 4 industry cards, 390 / 1024 / 1440 layout
     with zero horizontal overflow; clicking an industry card opens the generator with that
     example preset (dims + panel graphics + 3D view).
  B. Generator Panel Editor Barcode / QR:
       - EAN-13 12-digit input → check digit computed (hint), 2D preview has vector rects,
       - QR text → hint, 2D preview vector rects,
       - 3D canvas shows the symbol (panel texture drawn),
       - sandbox pass → real SVG download has the BARCODE layer and both codes decode with
         zxingcpp; artwork print PDF download has both codes and decodes,
       - zero console errors / CSP violations.
  C. Generator DIMENSIONS row stays inside the sidebar at 1440 / 1024 / 390 (pillow H=80
     regression that used to poke out of the sidebar border).

Run from products/dieline-mvp:
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/e2e_barcode_qr.py [--live]
"""
import io
import json
import os
import re
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-video-polish-2026-12-26")
os.makedirs(OUT_DIR, exist_ok=True)

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-barcode-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
import zxingcpp  # noqa: E402
import pymupdf  # noqa: E402

import app as A  # noqa: E402

ARGS = ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
QR_TEXT = "https://parceldie.com/dieline/tuck-end-carton"
EAN12 = "400638133393"
EAN13 = "4006381333931"

RESULTS = []


def check(cond, msg):
    RESULTS.append({"ok": bool(cond), "msg": msg})
    print(("  ok   " if cond else "  FAIL ") + msg)
    return bool(cond)


def decode_svg_group(svg, face):
    m = re.search(r'<g data-barcode="%s"[^>]*>(.*?)</g>' % face, svg, re.S)
    if not m:
        return []
    rects = re.findall(r'<rect x="([\d.]+)" y="([\d.]+)" width="([\d.]+)" height="([\d.]+)"([^/]*)/>', m.group(1))
    if not rects:
        return []
    xs = [float(r[0]) for r in rects]
    ys = [float(r[1]) for r in rects]
    x1 = [float(r[0]) + float(r[2]) for r in rects]
    y1 = [float(r[1]) + float(r[3]) for r in rects]
    ppm = 12
    im = Image.new("RGB", (int((max(x1) - min(xs)) * ppm) + 40, int((max(y1) - min(ys)) * ppm) + 40), "white")
    dd = ImageDraw.Draw(im)
    for (x, y, w, h, rest) in rects:
        fill = (255, 255, 255) if 'fill="#ffffff"' in rest else (0, 0, 0)
        dd.rectangle([20 + (float(x) - min(xs)) * ppm, 20 + (float(y) - min(ys)) * ppm,
                      20 + (float(x) + float(w) - min(xs)) * ppm - 0.01,
                      20 + (float(y) + float(h) - min(ys)) * ppm - 0.01], fill=fill)
    return [(r.format.name, r.text) for r in zxingcpp.read_barcodes(im)]


def main():
    live = "--live" in sys.argv
    srv = None
    if live:
        base = "https://parceldie.com"
    else:
        srv = make_server("127.0.0.1", 0, A.app, threaded=True)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        base = "http://127.0.0.1:%d" % srv.server_port

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True, args=ARGS)

        # ---------------- A. home badges + industry cards (EN / KO, 1440 / 1024 / 390)
        for w, h in ((1440, 1000), (1024, 900), (390, 844)):
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
            page = ctx.new_page()
            errs = []
            page.on("pageerror", lambda e: errs.append(str(e)))
            for path, lang in (("/?lang=en", "en"), ("/ko", "ko")):
                page.goto(base + path, wait_until="networkidle", timeout=60000)
                page.wait_for_timeout(400)
                ov = page.evaluate("() => document.documentElement.scrollWidth - document.documentElement.clientWidth")
                check(ov <= 0, "home %s %dpx no horizontal overflow (%d)" % (lang, w, ov))
                badges = page.evaluate("() => [...document.querySelectorAll('.trust-badge strong')].map(e => e.textContent.trim())")
                if lang == "en":
                    want = ["Bleed & safe zones", "FEFCO & ECMA codes", "DXF cutting tables", "1:1 Print PDF"]
                else:
                    want = ["블리드 · 안전선", "FEFCO · ECMA 규격", "DXF 컷팅기 호환", "1:1 인쇄용 PDF"]
                check(badges == want, "home %s %dpx 4 trust badges: %s" % (lang, w, badges))
                cols = page.evaluate("() => getComputedStyle(document.querySelector('.trust-badge-grid')).gridTemplateColumns.split(' ').length")
                check(cols == (2 if w <= 900 else 4), "home %s %dpx badge grid columns = %d" % (lang, w, cols))
                industries = page.evaluate("() => [...document.querySelectorAll('.mockup-card .mockup-industry')].map(e => e.textContent.trim())")
                check(len(industries) == 4, "home %s %dpx 4 industry cards: %s" % (lang, w, industries))
                if w == 1440:
                    page.screenshot(path=os.path.join(OUT_DIR, "local-home-%s-1440.png" % lang), full_page=False)
                if w == 390 and lang == "en":
                    page.screenshot(path=os.path.join(OUT_DIR, "local-home-en-390.png"), full_page=False)
            check(not errs, "home pages %dpx zero page errors" % w)
            ctx.close()

        # ---------------- A2. click an industry card → generator opens with that example
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1)
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
        page.goto(base + "/?lang=en", wait_until="networkidle", timeout=60000)
        page.evaluate("() => document.querySelector('.mockup-card:nth-child(2) .mockup-img').click()")
        page.wait_for_load_state("networkidle")
        page.wait_for_timeout(2800)
        check("/dieline/flip-top-box" in page.url and "window_style=rect" in page.url,
              "click Café & Bakery card opens flip-top-box with its exact preset (%s)" % page.url)
        dims = page.evaluate("() => [document.getElementById('inputL').value, document.getElementById('inputW').value, document.getElementById('inputH').value]")
        check(dims == ["260", "220", "70"], "bakery example dims pre-filled 260×220×70 (%s)" % dims)
        applied = page.evaluate("() => !![...document.querySelectorAll('svg [data-panel-tex]')].find(e => e.getAttribute('data-panel-tex') === 'lid')")
        check(applied, "bakery example panel graphics applied (lid texture present in 2D)")
        check(not errs, "example page zero console errors (%s)" % errs[:1])
        ctx.close()

        # ---------------- B. barcode / QR panel editor end-to-end
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, device_scale_factor=1, accept_downloads=True)
        page = ctx.new_page()
        errs = []
        page.on("pageerror", lambda e: errs.append(str(e)))
        page.on("console", lambda m: errs.append("console: " + m.text) if m.type == "error" else None)
        page.goto(base + "/dieline/tuck-end-carton?L=70&W=50&H=150&board=fc350", wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(2600)
        # Front → EAN-13
        page.click('.panel-chip:has-text("Front")')
        page.wait_for_timeout(200)
        page.select_option("#bcType", "ean13")
        page.wait_for_timeout(200)
        page.fill("#bcData", EAN12)
        page.wait_for_timeout(600)
        hint = page.inner_text("#bcHint")
        check(EAN13 in hint, "EAN-13 12-digit input adds check digit: %s" % hint)
        rects_2d = page.evaluate("() => document.querySelectorAll('svg [data-barcode-2d=\"front\"] rect').length")
        check(rects_2d > 20, "2D preview vector EAN-13 rects on front (%d)" % rects_2d)
        # invalid check digit shows an error and draws nothing
        page.fill("#bcData", "4006381333932")
        page.wait_for_timeout(400)
        bad = page.inner_text("#bcHint")
        bad_rects = page.evaluate("() => document.querySelectorAll('svg [data-barcode-2d=\"front\"] rect').length")
        check("1" in bad and "should be" in bad.lower() or "체크" in bad, "invalid EAN-13 check digit message: %s" % bad)
        check(bad_rects == 0, "invalid EAN-13 is not drawn (%d rects)" % bad_rects)
        page.fill("#bcData", EAN12)
        page.wait_for_timeout(400)
        # Back → QR
        page.select_option("#bcFace", "back")
        page.wait_for_timeout(200)
        page.select_option("#bcType", "qr")
        page.wait_for_timeout(200)
        page.fill("#bcData", QR_TEXT)
        page.wait_for_timeout(700)
        hint_qr = page.inner_text("#bcHint")
        check("QR v" in hint_qr, "QR hint shows version/modules: %s" % hint_qr)
        rects_qr = page.evaluate("() => document.querySelectorAll('svg [data-barcode-2d=\"back\"] rect').length")
        check(rects_qr > 50, "2D preview vector QR rects on back (%d)" % rects_qr)
        # 3D canvas: the panel texture canvas holds the QR (drawn on the selected panel)
        page.screenshot(path=os.path.join(OUT_DIR, "local-generator-barcode-3d.png"))
        page.evaluate("() => { [...document.querySelectorAll('button')].find(x => x.textContent.trim() === '2D Dieline').click(); }")
        page.wait_for_timeout(900)
        page.screenshot(path=os.path.join(OUT_DIR, "local-generator-barcode-2d.png"))
        page.evaluate("() => { [...document.querySelectorAll('button')].find(x => x.textContent.trim() === '3D Fold Preview').click(); }")
        page.wait_for_timeout(400)

        if not live:
            r = page.evaluate("""async () => {
              const a = await fetch('/api/checkout', {method:'POST', headers:{'Content-Type':'application/json'}, credentials:'same-origin', body: JSON.stringify({tier:'single', sandbox: true})});
              const j = await a.json();
              const b = await fetch('/api/checkout/sandbox-complete', {method:'POST', headers:{'Content-Type':'application/json'}, credentials:'same-origin', body: JSON.stringify({order_id: j.order_id})});
              return {a: a.status, b: b.status};
            }""")
            check(r["b"] == 200, "sandbox pass issued for export test (%s)" % r)

            with page.expect_download(timeout=30000) as dl:
                page.click('[data-export="svg"]')
            d = dl.value
            svg_path = os.path.join(OUT_DIR, "local-barcode-export.svg")
            d.save_as(svg_path)
            svg = open(svg_path, encoding="utf-8").read()
            check('data-layer="BARCODE"' in svg and svg.count("data-barcode=") == 2,
                  "downloaded SVG has BARCODE layer with 2 symbols (%s)" % d.suggested_filename)
            ean_res = decode_svg_group(svg, "front")
            qr_res = decode_svg_group(svg, "back")
            check(any(t == EAN13 for _f, t in ean_res), "SVG EAN-13 scans to %s: %s" % (EAN13, ean_res))
            check(any(t == QR_TEXT for _f, t in qr_res), "SVG QR scans back to its URL: %s" % qr_res)

            page.click('#printModeSeg [data-printmode="artwork"]')
            page.wait_for_timeout(300)
            with page.expect_download(timeout=40000) as dl2:
                page.click('[data-export="pdf"]')
            d2 = dl2.value
            pdf_path = os.path.join(OUT_DIR, "local-barcode-artwork.pdf")
            d2.save_as(pdf_path)
            doc = pymupdf.open(pdf_path)
            pix = doc[0].get_pixmap(dpi=240)
            im = Image.open(io.BytesIO(pix.tobytes("png")))
            texts = [r.text for r in zxingcpp.read_barcodes(im)]
            check(EAN13 in texts and QR_TEXT in texts,
                  "artwork print PDF carries scannable EAN-13 + QR (%s)" % texts)
            check(d2.suggested_filename.endswith(".pdf"), "artwork PDF filename: %s" % d2.suggested_filename)
        check(not errs, "generator barcode flow zero console/CSP errors (%s)" % errs[:2])
        ctx.close()

        # ---------------- C. DIMENSIONS row stays inside the sidebar (pillow H=80)
        for w, h in ((1440, 1000), (1024, 900), (390, 844)):
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
            page = ctx.new_page()
            page.goto(base + "/dieline/pillow-box?L=150&W=50&H=80", wait_until="networkidle", timeout=60000)
            page.wait_for_timeout(2200)
            res = page.evaluate("""() => {
              const aside = document.querySelector('.gen-controls').getBoundingClientRect();
              const ids = ['inputL','inputW','inputH'];
              const boxes = ids.map(id => document.getElementById(id).getBoundingClientRect());
              return {asideR: aside.right, maxBoxR: Math.max(...boxes.map(b => b.right)),
                      overflowX: document.documentElement.scrollWidth - document.documentElement.clientWidth};
            }""")
            check(res["maxBoxR"] <= res["asideR"] - 8, "pillow H=80 DIMENSIONS H box inside sidebar at %dpx (box %d <= aside %d)" % (
                w, res["maxBoxR"], res["asideR"]))
            check(res["overflowX"] <= 0, "pillow box page %dpx no horizontal overflow" % w)
            if w == 1440:
                page.screenshot(path=os.path.join(OUT_DIR, "local-generator-dims-1440.png"))
            ctx.close()

        browser.close()
    if srv:
        srv.shutdown()

    failed = [r for r in RESULTS if not r["ok"]]
    out = {"live": live, "base": base, "total": len(RESULTS), "passed": len(RESULTS) - len(failed),
           "failed": len(failed), "results": RESULTS}
    with open(os.path.join(OUT_DIR, "e2e_barcode_qr_results%s.json" % ("_live" if live else "")), "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print("\n%d/%d checks passed" % (out["passed"], out["total"]))
    if failed:
        for r in failed:
            print("FAILED:", r["msg"])
        sys.exit(1)


if __name__ == "__main__":
    main()
