"""Playwright end-to-end + visual QA for ParcelDie.

Run (from products/dieline-mvp):
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu python3 tests/e2e.py

Starts the Flask app on a local port with a throw-away SQLite DB, drives Chromium at desktop /
tablet / mobile sizes, checks console errors, failed requests, horizontal overflow, geometry
rendering, 3D fold preview, gated export flow (sandbox checkout) and saves screenshots to
downloads/dieline-mvp-verify/.
"""
import io
import json
import math
import os
import shutil
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
VERIFY_DIR = os.path.join(WORKSPACE, "downloads", "dieline-mvp-verify")
SAMPLES_DIR = os.path.join(WORKSPACE, "downloads", "dieline-mvp-samples")

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@example.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402

PORT = 5177
BASE = "http://127.0.0.1:%d" % PORT

FAILURES = []
PASSES = []


def check(cond, msg):
    if cond:
        PASSES.append(msg)
    else:
        FAILURES.append(msg)
        print("  FAIL:", msg)


class Recorder:
    def __init__(self, page):
        self.console_errors = []
        self.page_errors = []
        self.failed_requests = []
        self.bad_responses = []
        page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.page_errors.append(str(e)))
        page.on("requestfailed", lambda r: self.failed_requests.append("%s %s" % (r.url, r.failure)))
        page.on("response", lambda r: self.bad_responses.append("%d %s" % (r.status, r.url)) if r.status >= 400 else None)

    def unexpected_console(self):
        out = []
        for e in self.console_errors:
            if "status of 402" in e or "402 (Payment Required)" in e:
                continue  # expected paywall probe
            out.append(e)
        return out

    def unexpected_http(self):
        out = []
        for r in self.bad_responses:
            parts = r.split(" ", 1)
            if parts[0] == "402" and "/api/export/" in r:
                continue
            out.append(r)
        return out


def screenshot(page, name, full=False):
    path = os.path.join(VERIFY_DIR, name)
    page.screenshot(path=path, full_page=full)
    return path


def no_horizontal_overflow(page, label):
    w = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, vw: window.visualViewport ? Math.round(window.visualViewport.width) : document.documentElement.clientWidth})")
    check(w["sw"] <= w["cw"] + 1 and w["sw"] <= w["vw"] + 1, "%s: no horizontal overflow (scroll %s <= client %s / visual %s)" % (label, w["sw"], w["cw"], w["vw"]))


def wait_dieline(page):
    page.wait_for_function("() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }", timeout=15000)
    page.wait_for_timeout(150)


def canvas_nonblank(page, sel="#fold3d"):
    """Return the fraction of non-background pixels / distinct colors in the 3D canvas."""
    return page.evaluate("""(sel) => {
        const c = document.querySelector(sel);
        const ctx = c.getContext('2d');
        const w = c.width, h = c.height;
        const data = ctx.getImageData(0, 0, w, h).data;
        const colors = new Set();
        let opaque = 0;
        for (let i = 0; i < data.length; i += 4 * 97) {
            if (data[i+3] > 0) opaque++;
            colors.add((data[i] >> 4) + ',' + (data[i+1] >> 4) + ',' + (data[i+2] >> 4));
        }
        // bounding box of drawn (non-transparent) pixels
        let minX = w, maxX = -1, minY = h, maxY = -1;
        for (let y = 0; y < h; y += 3) for (let x = 0; x < w; x += 3) {
            const a = data[(y * w + x) * 4 + 3];
            if (a > 0) { if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y; }
        }
        return {w, h, opaque, colors: colors.size, bbox: [minX, minY, maxX, maxY]};
    }""", sel)


def run():
    os.makedirs(VERIFY_DIR, exist_ok=True)
    os.makedirs(SAMPLES_DIR, exist_ok=True)
    os.makedirs(os.path.join(VERIFY_DIR, "structures"), exist_ok=True)

    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    time.sleep(0.4)

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
        page = ctx.new_page()
        rec = Recorder(page)

        # ------------------------------------------------------------------ 1. desktop landing
        page.goto(BASE + "/", wait_until="networkidle")
        page.wait_for_selector("#dimResults .res-head", timeout=10000)
        no_horizontal_overflow(page, "landing 1280")
        h1 = page.inner_text("h1")
        check("empty air" in h1.lower() or "air" in h1.lower(), "landing h1 rendered")
        res_txt = page.inner_text("#dimResults")
        rl = res_txt.lower()
        check("recommended snug box" in rl and "billable weight" in rl, "hero DIM calculator shows results")
        shot = screenshot(page, "01-desktop-hero-calculator.png")
        print("  saved", shot)

        # calculator interaction: change carrier to Amazon FBA and confirm tier text appears
        page.select_option("#carrier", "amazon_fba")
        page.wait_for_function("() => /Amazon size tier|DIM weight/i.test(document.getElementById('dimResults').innerText)", timeout=8000)
        page.wait_for_timeout(300)
        res2 = page.inner_text("#dimResults")
        check("billable weight" in res2.lower(), "DIM calculator recalculates on carrier change")
        page.select_option("#carrier", "ups_daily")
        page.wait_for_timeout(400)

        # "Generate dieline for this box" navigates to generator with dims pre-filled
        href = page.get_attribute("#dimGenLink", "href")
        check(href and href.startswith("/dieline/mailer-box?L=") and "mode=inner" in href, "DIM result deep-links to mailer generator: %s" % href)
        # catalog filter tabs on landing
        page.click('.cat-tab[data-cat="retail"]')
        visible = page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.length")
        check(visible == 5, "landing catalog filter Retail shows 5 structures (got %d)" % visible)
        page.click('.cat-tab[data-cat="gift"]')
        visible = page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.length")
        check(visible == 4, "landing catalog filter Gift shows 4 structures (got %d)" % visible)
        page.click('.cat-tab[data-cat="ecommerce"]')
        visible = page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.length")
        check(visible == 3, "landing catalog filter E-commerce shows 3 structures (got %d)" % visible)
        page.click('.cat-tab[data-cat="all"]')
        visible = page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.length")
        check(visible == 12, "landing catalog filter All shows 12 structures (got %d)" % visible)

        # follow the deep link into the generator
        page.click("#dimGenLink")
        wait_dieline(page)
        check("/dieline/mailer-box?" in page.url and "L=" in page.url, "deep link opened generator: %s" % page.url)
        no_horizontal_overflow(page, "generator (from DIM link) 1280")
        page.wait_for_timeout(200)

        # ------------------------------------------------------------------ 2. mailer generator (default 200x150x50)
        page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(page)
        rec.console_errors.clear(); rec.page_errors.clear(); rec.failed_requests.clear(); rec.bad_responses.clear()
        stats = page.inner_text("#statsRow")
        sl = stats.lower()
        check("flat sheet" in sl and "net board area" in sl and "cut line" in sl, "stats row rendered")
        n_paths = page.eval_on_selector_all("#dielineSvg svg path", "els => els.length")
        check(n_paths > 10, "2D dieline SVG has %d paths" % n_paths)
        shot = screenshot(page, "04-desktop-dieline-2d.png")
        print("  saved", shot)

        # change dimensions -> signature changes
        sig0 = page.get_attribute("#dielineSvg", "data-signature")
        page.fill("#inputL", "260")
        page.wait_for_function("(prev) => { const e = document.getElementById('dielineSvg'); return e && e.getAttribute('data-signature') && e.getAttribute('data-signature') !== prev; }", arg=sig0, timeout=8000)
        sig1 = page.get_attribute("#dielineSvg", "data-signature")
        check(sig1 != sig0, "changing L rebuilds the dieline (signature changed)")
        # layer toggle
        page.click('.layer-toggles input[data-layer="cut"]')
        disp = page.eval_on_selector('#dielineSvg svg g[data-layer="cut"]', "e => e.style.display")
        check(disp == "none", "layer toggle hides cut layer")
        page.click('.layer-toggles input[data-layer="cut"]')
        # preset chip resets to 200x150x50
        page.click('#presetChips .chip-btn[data-preset="200,150,50"]')
        page.wait_for_function("() => document.getElementById('inputL').value === '200'", timeout=5000)
        page.wait_for_timeout(350)

        # 3D tab
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(300)
        check(page.is_visible("#fold3d"), "3D canvas visible after tab switch")
        c = canvas_nonblank(page)
        check(c["opaque"] > 20 and c["colors"] > 8 and c["bbox"][2] > c["bbox"][0], "3D canvas rendered closed box: %s" % c)
        shot = screenshot(page, "03-desktop-mailer-3d-closed.png")
        print("  saved", shot)

        # fold 0% flat, 50% half
        page.click('.fold-actions button[data-fold="0"]')
        page.wait_for_timeout(250)
        c0 = canvas_nonblank(page)
        check(c0["opaque"] > 20 and c0["bbox"] != c["bbox"], "3D fold 0%% draws flat net (bbox %s vs closed %s)" % (c0["bbox"], c["bbox"]))
        shot = screenshot(page, "02b-desktop-mailer-3d-flat.png")
        page.click('.fold-actions button[data-fold="50"]')
        page.wait_for_timeout(250)
        c50 = canvas_nonblank(page)
        check(c50["opaque"] > 20 and c50["bbox"] != c0["bbox"] and c50["bbox"] != c["bbox"], "3D fold 50%% is a distinct in-between state")
        shot = screenshot(page, "02-desktop-mailer-3d-half.png")
        print("  saved", shot)
        check(page.inner_text("#foldPct") == "50%", "fold percentage label updates")
        # slider interaction
        page.eval_on_selector("#foldSlider", "el => { el.value = 80; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.wait_for_timeout(150)
        check(page.inner_text("#foldPct") == "80%", "fold slider input updates percentage")
        # orbit drag
        box = page.locator("#fold3d").bounding_box()
        page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
        page.mouse.down()
        page.mouse.move(box["x"] + box["width"] / 2 + 120, box["y"] + box["height"] / 2 - 30, steps=6)
        page.mouse.up()
        page.wait_for_timeout(200)
        c_drag = canvas_nonblank(page)
        check(c_drag["bbox"] != c50["bbox"], "drag-orbit changes the 3D view")
        # materials
        page.click('.swatch[data-material="charcoal"]')
        page.wait_for_timeout(150)
        page.click('.swatch[data-material="kraft"]')
        # back to closed for the next screenshot
        page.click('.fold-actions button[data-fold="100"]')
        page.wait_for_timeout(200)

        # ------------------------------------------------------------------ 3. paywall + sandbox checkout + downloads
        downloads = []
        page.on("download", lambda d: downloads.append(d))

        page.click('[data-export="svg"]')
        page.wait_for_selector("#payDialog[open]", timeout=6000)
        check(page.is_visible("#payDialog"), "export without pass opens the paywall dialog")
        check(not page.is_visible("#sandboxPanel"), "sandbox panel hidden before choosing a tier")
        page.click('#payDialog .pay-tier[data-tier="single"]')
        page.wait_for_selector("#sandboxPanel:not([hidden])", timeout=6000)
        detail = page.inner_text("#sandboxDetail")
        check("ord_" in detail and "$7.00" in detail, "sandbox checkout shows order + price: %s" % detail)
        shot = screenshot(page, "09-desktop-paywall-sandbox.png")
        print("  saved", shot)
        page.click("#sandboxConfirm")
        page.wait_for_function("() => { const d = document.getElementById('payDialog'); return !d.open; }", timeout=8000)
        page.wait_for_timeout(1200)  # export auto-retry + download
        check(len(downloads) >= 1, "sandbox pass triggers the SVG download (downloads=%d)" % len(downloads))
        if downloads:
            fn = downloads[-1].suggested_filename
            check(fn.endswith(".svg"), "downloaded SVG filename: %s" % fn)
        # console message about sandbox/no charge? badge refreshed
        page.wait_for_function("() => document.getElementById('passBadge').textContent.indexOf('Free') === -1", timeout=6000)
        badge = page.inner_text("#passBadge")
        check("credit" in badge.lower(), "pass badge updates after sandbox pass: %s" % badge)
        # PDF (same design, already unlocked -> no dialog)
        n_dl = len(downloads)
        page.click('[data-export="pdf"]')
        page.wait_for_timeout(1200)
        check(len(downloads) == n_dl + 1 and downloads[-1].suggested_filename.endswith(".pdf"), "PDF downloads for same design without a new dialog")
        page.click('[data-export="dxf"]')
        page.wait_for_timeout(1200)
        check(len(downloads) == n_dl + 2 and downloads[-1].suggested_filename.endswith(".dxf"), "DXF downloads for same design")
        # save the downloaded files as the sample pack (mailer 200x150x50 e-flute)
        for d in downloads:
            fn = d.suggested_filename
            if fn.endswith((".svg", ".pdf", ".dxf")):
                try:
                    d.save_as(os.path.join(SAMPLES_DIR, fn))
                except Exception as e:
                    print("  could not save download", fn, e)
        # free watermarked PNG preview
        n_dl = len(downloads)
        page.click("#btnPreviewPng")
        page.wait_for_timeout(1200)
        check(len(downloads) == n_dl + 1 and downloads[-1].suggested_filename.endswith(".png"), "watermarked preview PNG downloads (free)")

        check(not rec.unexpected_console(), "generator (desktop): zero unexpected console errors %s" % rec.unexpected_console()[:3])
        check(not rec.page_errors, "generator (desktop): zero page errors %s" % rec.page_errors[:3])
        check(not rec.failed_requests, "generator (desktop): zero failed network requests %s" % rec.failed_requests[:3])
        check(not rec.unexpected_http(), "generator (desktop): zero unexpected HTTP errors %s" % rec.unexpected_http()[:3])

        # ------------------------------------------------------------------ 4. RSC shipping box (desktop)
        rec.console_errors.clear(); rec.bad_responses.clear()
        page.goto(BASE + "/dieline/rsc-shipping-box", wait_until="networkidle")
        wait_dieline(page)
        no_horizontal_overflow(page, "RSC generator 1280")
        st = page.inner_text("#statsRow")
        check("flat sheet" in st.lower(), "RSC stats render")
        shot = screenshot(page, "08-desktop-rsc-shipping-2d.png")
        print("  saved", shot)
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(300)
        cr = canvas_nonblank(page)
        check(cr["opaque"] > 20, "RSC 3D preview renders: %s" % cr)
        shot = screenshot(page, "08b-desktop-rsc-shipping-3d.png")
        print("  saved", shot)

        # ------------------------------------------------------------------ 5. all 12 structures 3D closed + 2D
        for slug in g.STRUCTURE_ORDER:
            rec.console_errors.clear(); rec.page_errors.clear(); rec.failed_requests.clear(); rec.bad_responses.clear()
            page.goto(BASE + "/dieline/" + slug, wait_until="networkidle")
            wait_dieline(page)
            page.click('.stage-tab[data-view="3d"]')
            page.wait_for_timeout(350)
            c3 = canvas_nonblank(page)
            check(c3["opaque"] > 15 and c3["colors"] > 6, "%s: 3D closed preview renders (%s)" % (slug, c3))
            page.screenshot(path=os.path.join(VERIFY_DIR, "structures", "3d-" + slug + ".png"))
            page.click('.fold-actions button[data-fold="0"]')
            page.wait_for_timeout(200)
            c0 = canvas_nonblank(page)
            check(c0["bbox"] != c3["bbox"], "%s: 3D fold 0%% differs from closed" % slug)
            page.click('.stage-tab[data-view="2d"]')
            page.wait_for_timeout(150)
            page.screenshot(path=os.path.join(VERIFY_DIR, "structures", "2d-" + slug + ".png"))
            check(not rec.unexpected_console(), "%s: zero console errors %s" % (slug, rec.unexpected_console()[:2]))
            check(not rec.page_errors, "%s: zero page errors" % slug)
            check(not rec.failed_requests, "%s: zero failed requests %s" % (slug, rec.failed_requests[:2]))
            check(not rec.unexpected_http(), "%s: zero unexpected HTTP errors %s" % (slug, rec.unexpected_http()[:2]))

        # hexagon hides the W input, figures W itself
        page.goto(BASE + "/dieline/hexagon-box", wait_until="networkidle")
        wait_dieline(page)
        check(not page.is_visible("#wrapW"), "hexagon hides the W input")
        check(page.is_visible("#hexNote"), "hexagon shows the derived across-flats note")
        stats_hex = page.inner_text("#statsRow")
        check("across flats" in stats_hex.lower(), "hexagon stats show across-flats")

        # ------------------------------------------------------------------ 6. pricing / calculator / catalog (desktop)
        rec.console_errors.clear(); rec.page_errors.clear(); rec.failed_requests.clear(); rec.bad_responses.clear()
        page.goto(BASE + "/pricing", wait_until="networkidle")
        no_horizontal_overflow(page, "pricing 1280")
        shot = screenshot(page, "10-desktop-pricing.png", full=True)
        print("  saved", shot)
        ptxt = page.inner_text("main")
        for s in ("Single Dieline Pass", "5-Dieline Pack", "30-Day Unlimited Pass", "Never", "$7", "$19", "$29"):
            check(s.lower() in ptxt.lower(), "pricing page mentions %s" % s)
        # buy via the pricing page button (sandbox) → badge updates
        page.click('.js-buy[data-tier="pack5"]')
        page.wait_for_selector("#sandboxPanel:not([hidden])", timeout=6000)
        page.click("#sandboxConfirm")
        page.wait_for_timeout(1200)
        badge = page.inner_text("#passBadge")
        check("credit" in badge.lower(), "pricing sandbox buy updates the pass badge: %s" % badge)

        page.goto(BASE + "/dim-weight-calculator", wait_until="networkidle")
        page.wait_for_selector("#dimResults .res-head", timeout=10000)
        no_horizontal_overflow(page, "calculator page 1280")
        shot = screenshot(page, "11-desktop-dim-calculator.png", full=True)
        print("  saved", shot)
        dtxt = page.inner_text("main")
        check("139" in dtxt and "166" in dtxt and "5,000" in dtxt, "calculator page lists 2026 divisors")
        check(page.eval_on_selector_all(".div-table tbody tr", "els => els.length") >= 6, "divisor table has 6 carrier rows")

        page.goto(BASE + "/dielines", wait_until="networkidle")
        no_horizontal_overflow(page, "catalog 1280")
        page.click('.cat-tab[data-cat="retail"]')
        visible = page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.length")
        check(visible == 5, "/dielines filter Retail shows 5 (got %d)" % visible)
        shot = screenshot(page, "12-desktop-catalog-filter.png")
        print("  saved", shot)

        check(not rec.unexpected_console(), "pages (desktop): zero console errors %s" % rec.unexpected_console()[:3])
        check(not rec.page_errors, "pages (desktop): zero page errors %s" % rec.page_errors[:3])
        check(not rec.failed_requests, "pages (desktop): zero failed requests %s" % rec.failed_requests[:3])
        check(not rec.unexpected_http(), "pages (desktop): zero unexpected HTTP errors %s" % rec.unexpected_http()[:3])

        # ------------------------------------------------------------------ 7. tablet 768×1024
        tctx = browser.new_context(viewport={"width": 768, "height": 1024})
        tpage = tctx.new_page()
        trec = Recorder(tpage)
        tpage.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(tpage)
        no_horizontal_overflow(tpage, "generator tablet 768")
        tshot = screenshot(tpage, "07-tablet-768-generator.png", full=True)
        print("  saved", tshot)
        tpage.click('.stage-tab[data-view="3d"]')
        tpage.wait_for_timeout(300)
        ct = canvas_nonblank(tpage, "#fold3d")
        check(ct["opaque"] > 15, "tablet: 3D canvas renders")
        tpage.goto(BASE + "/", wait_until="networkidle")
        tpage.wait_for_selector("#dimResults .res-head", timeout=10000)
        no_horizontal_overflow(tpage, "landing tablet 768")
        tshot = screenshot(tpage, "07b-tablet-768-landing.png", full=True)
        print("  saved", tshot)
        check(not trec.unexpected_console(), "tablet: zero console errors %s" % trec.unexpected_console()[:2])
        check(not trec.failed_requests, "tablet: zero failed requests")
        tctx.close()

        # ------------------------------------------------------------------ 8. mobile 390×844
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mpage = mctx.new_page()
        mrec = Recorder(mpage)
        mpage.goto(BASE + "/", wait_until="networkidle")
        mpage.wait_for_selector("#dimResults .res-head", timeout=10000)
        no_horizontal_overflow(mpage, "landing mobile 390")
        mshot = screenshot(mpage, "05-mobile-390.png", full=False)
        print("  saved", mshot)
        # scroll to calculator and capture
        mpage.click('.hero-cta a[href="#dim-calculator"]')
        mpage.wait_for_timeout(500)
        screenshot(mpage, "05b-mobile-390-calculator.png", full=False)
        mpage.goto(BASE + "/dieline/gable-box", wait_until="networkidle")
        wait_dieline(mpage)
        no_horizontal_overflow(mpage, "generator mobile 390")
        mshot = screenshot(mpage, "06-mobile-390-generator.png", full=False)
        print("  saved", mshot)
        mpage.click('.stage-tab[data-view="3d"]')
        mpage.wait_for_timeout(350)
        cm = canvas_nonblank(mpage, "#fold3d")
        check(cm["opaque"] > 15, "mobile: 3D canvas renders %s" % cm)
        screenshot(mpage, "06b-mobile-390-generator-3d.png", full=False)
        # mobile fold slider usability
        mpage.eval_on_selector("#foldSlider", "el => { el.value = 40; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        mpage.wait_for_timeout(150)
        check(mpage.inner_text("#foldPct") == "40%", "mobile: fold slider works")
        # mobile structure select still usable (navigates)
        mpage.select_option("#structureSelect", "pillow-box")
        mpage.wait_for_url("**/dieline/pillow-box", timeout=8000)
        wait_dieline(mpage)
        check("/dieline/pillow-box" in mpage.url, "mobile: structure selector navigates")
        no_horizontal_overflow(mpage, "generator pillow mobile 390")
        for path, name in (("/dielines", "05c-mobile-390-catalog.png"), ("/pricing", "05d-mobile-390-pricing.png"), ("/dim-weight-calculator", "05e-mobile-390-calculator-page.png")):
            mpage.goto(BASE + path, wait_until="networkidle")
            no_horizontal_overflow(mpage, "mobile " + path)
            screenshot(mpage, name, full=False)
        check(not mrec.unexpected_console(), "mobile: zero console errors %s" % mrec.unexpected_console()[:2])
        check(not mrec.page_errors, "mobile: zero page errors %s" % mrec.page_errors[:2])
        check(not mrec.failed_requests, "mobile: zero failed requests %s" % mrec.failed_requests[:2])
        mctx.close()

        # ------------------------------------------------------------------ 9. save a watermarked preview + spec for the sample pack
        import requests  # noqa: E402
        r = requests.get(BASE + "/api/preview/mailer-box.png?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3", timeout=20)
        if r.status_code == 200:
            with open(os.path.join(SAMPLES_DIR, "parceldie-mailer-box-200x150x50mm-PREVIEW-watermarked.png"), "wb") as fh:
                fh.write(r.content)
        browser.close()

    server.shutdown()
    print("\nE2E: %d passed, %d failed" % (len(PASSES), len(FAILURES)))
    if FAILURES:
        print("FAILURES:")
        for f in FAILURES:
            print(" -", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run())
