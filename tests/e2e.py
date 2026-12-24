"""Playwright end-to-end + visual QA for ParcelDie.

Run (from products/dieline-mvp):
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu python3 tests/e2e.py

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
UX_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-3d-ux-2026-12-23")

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402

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


def elem_png(locator):
    return locator.screenshot()


def diff_ratio(a_bytes, b_bytes):
    """Fraction of sampled pixels that differ between two PNG screenshots."""
    ia = Image.open(io.BytesIO(a_bytes)).convert("RGB")
    ib = Image.open(io.BytesIO(b_bytes)).convert("RGB")
    if ia.size != ib.size:
        ib = ib.resize(ia.size)
    pa, pb = ia.load(), ib.load()
    w, h = ia.size
    diff = tot = 0
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            tot += 1
            if pa[x, y] != pb[x, y]:
                diff += 1
    return diff / max(1, tot)


def load_lazy_thumbs(page, timeout=20000):
    """Scroll through the page so loading='lazy' thumbnail images all fetch, then wait for them."""
    page.evaluate("""async () => {
        const step = Math.max(200, Math.floor(window.innerHeight * 0.7));
        for (let y = 0; y <= document.documentElement.scrollHeight; y += step) {
            window.scrollTo(0, y);
            await new Promise(r => requestAnimationFrame(() => setTimeout(r, 90)));
        }
        window.scrollTo(0, 0);
        document.querySelectorAll('img.thumb-img').forEach(i => {
            if (!i.complete || !i.naturalWidth) {
                i.loading = 'eager';
                const s = i.getAttribute('src');
                i.setAttribute('src', s);
            }
        });
    }""")
    page.wait_for_function("() => Array.from(document.querySelectorAll('img.thumb-img')).every(i => i.complete && i.naturalWidth > 0)", timeout=timeout)


def make_artwork_fixture(path):
    """Colourful mock designer dieline artwork (PNG): panels + big brand blocks + a red stripe."""
    from PIL import ImageDraw
    W, H = 800, 500
    im = Image.new("RGB", (W, H), (255, 246, 222))
    d = ImageDraw.Draw(im)
    # 4 vertical panels + lid strip bands so wrapping is obvious on every face
    for i, col in enumerate([(255, 120, 60), (60, 170, 240), (255, 210, 60), (120, 200, 120)]):
        x0 = int(W * i / 4)
        d.rectangle([x0, 0, int(W * (i + 1) / 4) - 1, H], fill=col)
    d.rectangle([0, 150, W, 230], fill=(20, 30, 60))
    d.rectangle([0, 230, W, 250], fill=(235, 30, 80))
    d.ellipse([W // 2 - 70, H // 2 - 70, W // 2 + 70, H // 2 + 70], fill=(255, 255, 255), outline=(20, 30, 60), width=6)
    for i in range(0, W, 40):
        d.line([i, 0, i + 40, 60], fill=(20, 30, 60), width=4)
    im.save(path, "PNG")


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
        # catalog filter tabs on landing (base structures, 7 industry categories)
        for cat in ("food", "beauty", "gift", "ecommerce", "shipping", "display"):
            page.click('.cat-tab[data-cat="%s"]' % cat)
            visible = page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.length")
            want = sum(1 for x in g.STRUCTURES.values() if x["category"] == cat)
            check(visible == want, "landing catalog filter %s shows %d structures (got %d)" % (cat, want, visible))
        page.click('.cat-tab[data-cat="all"]')
        visible = page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.length")
        check(visible == len(g.STRUCTURE_ORDER), "landing catalog filter All shows %d structures (got %d)" % (len(g.STRUCTURE_ORDER), visible))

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
        check("ord_" in detail and "$5.00" in detail, "sandbox checkout shows order + price: %s" % detail)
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
        page.click('[data-export="ai"]')
        page.wait_for_timeout(1200)
        check(len(downloads) == n_dl + 3 and downloads[-1].suggested_filename.endswith(".ai"), "AI · Illustrator downloads .ai for same design")
        # save the downloaded files as the sample pack (mailer 200x150x50 e-flute)
        for d in downloads:
            fn = d.suggested_filename
            if fn.endswith((".svg", ".pdf", ".dxf", ".ai")):
                try:
                    d.save_as(os.path.join(SAMPLES_DIR, fn))
                except Exception as e:
                    print("  could not save download", fn, e)
        # free watermarked PNG preview
        n_dl = len(downloads)
        page.click("#btnPreviewPng")
        page.wait_for_timeout(1200)
        check(len(downloads) == n_dl + 1 and downloads[-1].suggested_filename.endswith(".png"), "watermarked preview PNG downloads (free)")
        if len(downloads) == n_dl + 1:
            try:
                png_path = os.path.join(WORKSPACE, "downloads", "parceldie-png-fix-2026-12-24", "e2e-mailer-box-free.png")
                downloads[-1].save_as(png_path)
                raw = open(png_path, "rb").read()
                check(raw.startswith(b"\x89PNG") and len(raw) > 50000, "free preview PNG saved for visual check (%d bytes)" % len(raw))
            except Exception as e:
                check(False, "could not save free preview PNG: %s" % e)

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
        for s in ("Single Dieline Pass", "5-Dieline Pack", "30-Day Unlimited Pass", "Launch Event", "$5", "$7", "$19", "$29"):
            check(s.lower() in ptxt.lower(), "pricing page mentions %s" % s)
        # buy via the pricing page button (sandbox) → badge updates; exactly ONE checkout request per click
        buy_posts = []
        page.on("request", lambda r: buy_posts.append(r.url) if "/api/checkout" in r.url else None)
        page.click('.js-buy[data-tier="pack5"]')
        page.wait_for_selector("#sandboxPanel:not([hidden])", timeout=6000)
        page.wait_for_timeout(250)
        check(len(buy_posts) == 1, "pricing: one .js-buy click sends exactly one /api/checkout POST (got %d)" % len(buy_posts))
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
        page.click('.cat-tab[data-cat="food"]')
        visible = page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.length")
        want_food = sum(1 for x in g.STRUCTURES.values() if x["category"] == "food")
        check(visible == want_food, "/dielines (unique structures) filter Food & Bakery shows %d (got %d)" % (want_food, visible))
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

        # ------------------------------------------------------------------ 10. v2 desktop: real catalog thumbnails
        rec.console_errors.clear(); rec.page_errors.clear(); rec.failed_requests.clear(); rec.bad_responses.clear()
        page.goto(BASE + "/dielines", wait_until="networkidle")
        load_lazy_thumbs(page)
        thumbs = page.eval_on_selector_all("img.thumb-img", "els => els.map(e => ({src: e.getAttribute('src'), w: e.naturalWidth, h: e.naturalHeight}))")
        n_struct = len(g.STRUCTURE_ORDER)
        check(len(thumbs) == n_struct, "catalog desktop: %d unique-structure thumbnail images (got %d)" % (n_struct, len(thumbs)))
        check(all(t["src"] == "/thumb/%s.svg" % s for t, s in zip(thumbs, g.STRUCTURE_ORDER)), "catalog desktop: each structure card uses its own /thumb/<slug>.svg")
        check(all(t["w"] > 100 and t["h"] > 60 for t in thumbs), "catalog desktop: all %d thumbnails loaded with intrinsic size" % n_struct)
        check(len(set(t["src"] for t in thumbs)) == n_struct, "catalog desktop: all %d structure thumbnails are unique" % n_struct)
        no_horizontal_overflow(page, "catalog v2 desktop 1280")
        shot = screenshot(page, "v2-desktop-catalog.png", full=True)
        print("  saved", shot)
        page.goto(BASE + "/", wait_until="networkidle")
        load_lazy_thumbs(page)
        page.locator("#structures").scroll_into_view_if_needed()
        page.wait_for_timeout(250)
        shot = screenshot(page, "v2-desktop-landing-catalog.png")
        print("  saved", shot)
        no_horizontal_overflow(page, "landing v2 desktop 1280")

        # ------------------------------------------------------------------ 11. v2 desktop: structural options
        rec.console_errors.clear(); rec.page_errors.clear(); rec.failed_requests.clear(); rec.bad_responses.clear()
        page.goto(BASE + "/dieline/gable-box", wait_until="networkidle")
        wait_dieline(page)
        check(page.is_visible("#optFieldHandle"), "gable-box: handle option field visible")
        check(page.is_visible("#optFieldWindow"), "gable-box: window option field available")
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(350)
        gable3d_holes = page.evaluate("() => (PDFoldView.model.faces.filter(f => f.holes && f.holes.length).map(f => f.id + ':' + f.holes.length))")
        check("handle_front:1" in gable3d_holes and "handle_back:1" in gable3d_holes, "gable-box 3D model carries handle holes: %s" % gable3d_holes)
        shot = screenshot(page, "v2-desktop-gable-3d-handle.png")
        print("  saved", shot)
        # hole visibly punched: compare 3D canvas with handle_style top_slot vs none
        before_hole = elem_png(page.locator("#fold3d"))
        sig0 = page.get_attribute("#dielineSvg", "data-signature")
        page.select_option("#optHandleStyle", "none")
        page.wait_for_function("(prev) => document.getElementById('dielineSvg').getAttribute('data-signature') !== prev", arg=sig0, timeout=8000)
        page.wait_for_timeout(250)
        after_hole = elem_png(page.locator("#fold3d"))
        check(diff_ratio(before_hole, after_hole) > 0.01, "gable-box: removing the handle hole changes the 3D pixels (diff %.3f)" % diff_ratio(before_hole, after_hole))
        check(page.evaluate("() => PDFoldView.model.faces.filter(f => f.holes && f.holes.length).length") == 0, "gable-box: handle_style=none removes 3D holes")
        page.click('#optPresetChips .chip-btn[data-opt-preset="handle"]')
        page.wait_for_function("() => document.getElementById('optHandleStyle').value === 'top_slot'", timeout=5000)
        page.wait_for_timeout(300)
        check(page.get_attribute("#dielineSvg", "data-signature") == sig0, "gable-box: Carry Handles chip restores the top slot handle")

        # mailer box: window + thumb notch + tear strip
        page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(page)
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(300)
        base_canvas = elem_png(page.locator("#fold3d"))
        sig_m0 = page.get_attribute("#dielineSvg", "data-signature")
        page.click('#optPresetChips .chip-btn[data-opt-preset="gift"]')
        page.wait_for_function("(prev) => document.getElementById('dielineSvg').getAttribute('data-signature') !== prev", arg=sig_m0, timeout=8000)
        check(page.input_value("#optWindowStyle") == "rect", "mailer: Gift Window chip sets window_style=rect")
        page.wait_for_timeout(250)
        check(len(page.evaluate("() => PDFoldView.model.faces.find(f => f.id === 'lid').holes")) == 1, "mailer: 3D lid has the window hole")
        page.click("#optThumbNotch")
        page.wait_for_timeout(450)
        page.check("#optTearStrip")
        page.wait_for_timeout(550)
        perf_visible = page.is_visible("#legendPerf")
        check(perf_visible, "mailer: tear strip shows the perforation legend")
        model_perf = page.evaluate("() => { const f = PDFoldView.model.faces.find(f => f.id === 'lid'); return (f.perf || []).length; }")
        check(model_perf == 1, "mailer: 3D lid carries the tear perforation line")
        page.wait_for_timeout(200)
        opt_canvas = elem_png(page.locator("#fold3d"))
        check(diff_ratio(base_canvas, opt_canvas) > 0.015, "mailer: window+notch+tear visibly change the 3D render (diff %.3f)" % diff_ratio(base_canvas, opt_canvas))
        shot = screenshot(page, "v2-desktop-mailer-options-3d.png")
        print("  saved", shot)
        page.click('.stage-tab[data-view="2d"]')
        page.wait_for_timeout(250)
        perf_paths = page.eval_on_selector_all('#dielineSvg svg g[data-layer="perf"] path', "els => els.length")
        check(perf_paths == 1, "mailer: 2D dieline draws the perforation line (got %d)" % perf_paths)
        hole_paths = page.eval_on_selector_all('#dielineSvg svg g[data-layer="cut"] path', "els => els.length")
        # outer outline + notch void loop + 4 base lock slots + window cutout = 7 cut paths
        check(hole_paths == 7, "mailer: 2D cut layer has outline + notch void + 4 base slots + window hole (got %d)" % hole_paths)
        shot = screenshot(page, "v2-desktop-mailer-options-2d.png")
        print("  saved", shot)

        # Reverse tuck carton: hang tab + circle window
        page.goto(BASE + "/dieline/tuck-end-carton", wait_until="networkidle")
        wait_dieline(page)
        page.select_option("#optHangTab", "euro")
        page.wait_for_timeout(450)
        page.select_option("#optWindowStyle", "circle")
        page.wait_for_timeout(450)
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(350)
        tab_faces = page.evaluate("() => PDFoldView.model.faces.filter(f => f.id === 'hang_tab').length")
        check(tab_faces == 1, "tuck carton: euro hang tab face added to the 3D model")
        shot = screenshot(page, "v2-desktop-tuck-hangtab-3d.png")
        print("  saved", shot)

        # ------------------------------------------------------------------ 12. v2 desktop: client-side artwork upload & wrap
        rec.console_errors.clear(); rec.page_errors.clear(); rec.failed_requests.clear(); rec.bad_responses.clear()
        fix_path = os.path.join(VERIFY_DIR, "fixture-artwork.png")
        make_artwork_fixture(fix_path)
        page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(page)
        check(not page.is_visible("#artControls"), "artwork: controls hidden before upload")
        txt_upload = page.inner_text("#artGroup")
        check("never leaves your device" in txt_upload, "artwork: privacy note shown (processed locally)")
        page.click('.stage-tab[data-view="2d"]')
        page.wait_for_timeout(200)
        svg_box = page.locator("#dielineSvg")
        before2d = elem_png(svg_box)
        req_count_before = len(rec.failed_requests)
        page.set_input_files("#artworkUpload", fix_path)
        page.wait_for_selector("#artControls:not([hidden])", timeout=6000)
        page.wait_for_function("() => { const i = document.querySelector('#dielineSvg image[data-art-img]'); return i && i.getAttribute('href') && parseFloat(i.getAttribute('opacity')) > 0.5; }", timeout=6000)
        page.wait_for_timeout(250)
        after2d = elem_png(svg_box)
        r2d = diff_ratio(before2d, after2d)
        check(r2d > 0.05, "artwork 2D: uploaded full dieline artwork overlays the flat sheet (pixel diff %.3f)" % r2d)
        check("Loaded: fixture-artwork.png" in page.inner_text("#artFileName"), "artwork: filename shown in controls")
        shot = screenshot(page, "v2-desktop-artwork-2d-overlay.png")
        print("  saved", shot)
        # opacity / scale / offset / flip / fit controls
        page.eval_on_selector("#artOpacity", "el => { el.value = 40; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.wait_for_timeout(120)
        op = page.eval_on_selector('#dielineSvg image[data-art-img]', "i => parseFloat(i.getAttribute('opacity'))")
        check(abs(op - 0.4) < 0.02, "artwork: opacity slider updates the 2D overlay opacity (%.2f)" % op)
        page.eval_on_selector("#artScale", "el => { el.value = 70; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.fill("#artOffX", "25")
        page.fill("#artOffY", "-10")
        page.wait_for_timeout(120)
        tr = page.eval_on_selector('#dielineSvg image[data-art-img]', "i => i.getAttribute('transform')")
        check("scale(0.7000 0.7000)" in tr and "translate(" in tr, "artwork: scale + X/Y offset update the transform: %s" % tr)
        page.click("#artFlip")
        page.wait_for_timeout(120)
        tr2 = page.eval_on_selector('#dielineSvg image[data-art-img]', "i => i.getAttribute('transform')")
        check("scale(-0.7000 0.7000)" in tr2, "artwork: Flip H mirrors horizontally: %s" % tr2)
        page.click("#artFit")
        page.wait_for_timeout(120)
        tr3 = page.eval_on_selector('#dielineSvg image[data-art-img]', "i => i.getAttribute('transform')")
        check("scale(1.0000 1.0000)" in tr3 and "scale(-" not in tr3, "artwork: Fit to sheet resets scale/offset/flip: %s" % tr3)
        # wrap onto 3D box
        page.eval_on_selector("#artOpacity", "el => { el.value = 90; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(350)
        before3d = elem_png(page.locator("#fold3d"))
        page.click('#artModeSeg .seg-btn[data-artmode="3d"]')
        page.wait_for_timeout(450)
        after3d = elem_png(page.locator("#fold3d"))
        r3d = diff_ratio(before3d, after3d)
        check(r3d > 0.12, "artwork 3D: uploaded artwork visibly wraps onto the folded box (pixel diff %.3f)" % r3d)
        art_pixels = page.evaluate("""() => {
            const c = document.getElementById('fold3d'); const ctx = c.getContext('2d');
            const d = ctx.getImageData(0, 0, c.width, c.height).data;
            let colourful = 0, opaque = 0;
            for (let i = 0; i < d.length; i += 4 * 53) {
                if (d[i+3] > 0) opaque++;
                const r = d[i], g = d[i+1], b = d[i+2];
                if (Math.max(r,g,b) - Math.min(r,g,b) > 45) colourful++;
            }
            return {opaque, colourful};
        }""")
        check(art_pixels["colourful"] > 15, "artwork 3D: wrapped faces show the artwork colours: %s" % art_pixels)
        shot = screenshot(page, "v2-desktop-artwork-wrapped-3d.png")
        print("  saved", shot)
        # flip the box so the lid artwork faces us too and capture another view
        page.click('.cam-btn[data-cam="top"]')
        page.wait_for_timeout(450)
        shot = screenshot(page, "v2-desktop-artwork-wrapped-3d-top.png")
        print("  saved", shot)
        # clear artwork
        page.click("#artClear")
        page.wait_for_timeout(350)
        cleared = elem_png(page.locator("#fold3d"))
        check(diff_ratio(after3d, cleared) > 0.10, "artwork: Clear artwork removes the 3D wrap")
        check(page.is_hidden("#artControls"), "artwork: Clear artwork hides the controls")
        check(len(rec.failed_requests) == req_count_before, "artwork: zero failed requests during local upload")
        check(not rec.unexpected_console(), "v2 desktop: zero console errors %s" % rec.unexpected_console()[:2])
        check(not rec.page_errors, "v2 desktop: zero page errors %s" % rec.page_errors[:2])
        check(not rec.unexpected_http(), "v2 desktop: zero unexpected HTTP errors %s" % rec.unexpected_http()[:2])

        # ------------------------------------------------------------------ 13. v2 mobile 390: camera presets + zoom + pinch + options
        mctx2 = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mpage = mctx2.new_page()
        mrec = Recorder(mpage)
        # mobile layout fixes: live preview above settings, nav row visible, 16px inputs (no iOS auto-zoom)
        mreqs = []
        mpage.on("request", lambda r: mreqs.append(r.url) if "/api/dieline" in r.url else None)
        mpage.goto(BASE + "/dieline/mailer-box", wait_until="load")
        wait_dieline(mpage)
        mob = mpage.evaluate("""() => ({
            stageTop: Math.round(document.querySelector('.gen-stage').getBoundingClientRect().top + scrollY),
            navVisible: (() => { const n = document.querySelector('.site-nav'); const r = n.getBoundingClientRect(); return getComputedStyle(n).display !== 'none' && r.width > 0 && r.height > 0; })(),
            inputFont: getComputedStyle(document.getElementById('inputL')).fontSize,
            headerPos: getComputedStyle(document.querySelector('.site-header')).position,
            toastY: parseFloat(getComputedStyle(document.getElementById('toast')).top || '0')
        })""")
        check(mob["stageTop"] < 700, "mobile: dieline preview sits above the settings form (stageTop=%s)" % mob["stageTop"])
        check(mob["navVisible"], "mobile: header navigation (DIM Calculator / Dielines / Pricing) is visible")
        check(mob["inputFont"] == "16px", "mobile: form inputs use 16px so iOS Safari never auto-zooms (%s)" % mob["inputFont"])
        check(mob["headerPos"] == "static", "mobile: header scrolls away instead of covering half the screen (%s)" % mob["headerPos"])
        check(mob["toastY"] < 100, "mobile: toast is anchored at the top and no longer covers the stats row (top=%s px)" % mob["toastY"])
        check(len(mreqs) == 0, "mobile: first dieline paint uses the embedded document (no /api/dieline call), got %s" % mreqs[:2])
        no_horizontal_overflow(mpage, "mobile mailer after layout fix")
        screenshot(mpage, "v3-mobile-390-generator-top.png", full=False)

        # iPad-ish 375×812 also keeps the preview on the first screen
        sctx = browser.new_context(viewport={"width": 375, "height": 812}, device_scale_factor=2, is_mobile=True, has_touch=True)
        spage = sctx.new_page()
        spage.goto(BASE + "/dieline/gable-box", wait_until="load")
        wait_dieline(spage)
        no_horizontal_overflow(spage, "generator 375")
        st375 = spage.evaluate("() => Math.round(document.querySelector('.gen-stage').getBoundingClientRect().top + scrollY)")
        check(st375 < 700, "375×812: dieline preview above the fold area (stageTop=%s)" % st375)
        screenshot(spage, "v3-mobile-375-generator-top.png", full=False)
        sctx.close()

        mpage.goto(BASE + "/dielines", wait_until="networkidle")
        load_lazy_thumbs(mpage)
        mpage.wait_for_function("() => Array.from(document.querySelectorAll('img.thumb-img')).every(i => i.complete && i.naturalWidth > 0)", timeout=15000)
        no_horizontal_overflow(mpage, "catalog v2 mobile 390")
        mpage.locator(".cat-tabs").scroll_into_view_if_needed()
        mpage.wait_for_timeout(200)
        shot = screenshot(mpage, "v2-mobile-catalog.png", full=False)
        print("  saved", shot)

        mpage.goto(BASE + "/dieline/gable-box", wait_until="networkidle")
        wait_dieline(mpage)
        no_horizontal_overflow(mpage, "gable v2 mobile 390")
        mpage.click('.stage-tab[data-view="3d"]')
        mpage.wait_for_timeout(350)
        check(mpage.eval_on_selector("#fold3d", "c => getComputedStyle(c).touchAction") == "none", "mobile: 3D canvas touch-action is none (drag never scrolls the page)")
        for b in ("iso", "front", "back", "top", "side", "reset"):
            check(mpage.is_visible('.cam-btn[data-cam="%s"]' % b), "mobile: camera preset %s visible" % b)
        check(mpage.is_visible("#zoomIn") and mpage.is_visible("#zoomOut"), "mobile: + and − zoom buttons visible")
        # preset camera views change orientation + pixels
        mpage.click('.cam-btn[data-cam="front"]')
        mpage.wait_for_timeout(420)
        yaw_front = mpage.evaluate("() => PDFoldView.yaw")
        pitch_front = mpage.evaluate("() => PDFoldView.pitch")
        check(abs(yaw_front + math.pi / 2) < 0.05 and abs(pitch_front - 0.10) < 0.05, "mobile: Front preset lands at yaw -90°, pitch 0.10 (%.2f, %.2f)" % (yaw_front, pitch_front))
        shot_front = elem_png(mpage.locator("#fold3d"))
        mpage.click('.cam-btn[data-cam="top"]')
        mpage.wait_for_timeout(420)
        pitch_top = mpage.evaluate("() => PDFoldView.pitch")
        check(abs(pitch_top - 1.45) < 0.05, "mobile: Top preset lands at pitch 1.45 (%.2f)" % pitch_top)
        shot_top = elem_png(mpage.locator("#fold3d"))
        check(diff_ratio(shot_front, shot_top) > 0.05, "mobile: Front vs Top preset visibly changes the render (diff %.3f)" % diff_ratio(shot_front, shot_top))
        mpage.click('.cam-btn[data-cam="side"]')
        mpage.wait_for_timeout(420)
        check(abs(mpage.evaluate("() => PDFoldView.yaw")) < 0.05, "mobile: Side preset lands at yaw 0")
        mpage.click('.cam-btn[data-cam="reset"]')
        mpage.wait_for_timeout(420)
        z_after_reset = mpage.evaluate("() => PDFoldView.zoom")
        check(abs(z_after_reset - 1.0) < 0.02, "mobile: Reset restores iso view + 100%% zoom (%.2f)" % z_after_reset)
        # one-tap zoom buttons
        mpage.click("#zoomIn")
        mpage.wait_for_timeout(120)
        z_in = mpage.evaluate("() => PDFoldView.zoom")
        check(z_in > 1.1 and ("%d%%" % round(z_in * 100)) == mpage.inner_text("#zoomPct"), "mobile: + button zooms in and updates label (%s, %.2f)" % (mpage.inner_text("#zoomPct"), z_in))
        mpage.click("#zoomOut")
        mpage.wait_for_timeout(120)
        z_out = mpage.evaluate("() => PDFoldView.zoom")
        check(z_out < z_in, "mobile: − button zooms out (%.2f -> %.2f)" % (z_in, z_out))
        # synthetic 2-finger pinch: zoom must grow
        mpage.evaluate("""() => {
            const c = document.getElementById('fold3d');
            const r = c.getBoundingClientRect();
            const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            const fire = (type, id, x, y) => c.dispatchEvent(new PointerEvent(type, {pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: id === 11}));
            fire('pointerdown', 11, cx - 40, cy);
            fire('pointerdown', 12, cx + 40, cy);
            fire('pointermove', 11, cx - 80, cy);
            fire('pointermove', 12, cx + 80, cy);
            fire('pointerup', 11, cx - 80, cy);
            fire('pointerup', 12, cx + 80, cy);
        }""")
        mpage.wait_for_timeout(150)
        z_pinch = mpage.evaluate("() => PDFoldView.zoom")
        check(z_pinch > z_out * 1.2, "mobile: 2-finger pinch zoom increases zoom (%.2f -> %.2f)" % (z_out, z_pinch))
        # synthetic 1-finger orbit drag
        yaw0 = mpage.evaluate("() => PDFoldView.yaw")
        mpage.evaluate("""() => {
            const c = document.getElementById('fold3d');
            const r = c.getBoundingClientRect();
            const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            const fire = (type, id, x, y) => c.dispatchEvent(new PointerEvent(type, {pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: true}));
            fire('pointerdown', 21, cx, cy);
            fire('pointermove', 21, cx + 70, cy - 20);
            fire('pointerup', 21, cx + 70, cy - 20);
        }""")
        mpage.wait_for_timeout(120)
        yaw1 = mpage.evaluate("() => PDFoldView.yaw")
        check(abs(yaw1 - yaw0) > 0.3, "mobile: 1-finger drag orbits the box (yaw %.2f -> %.2f)" % (yaw0, yaw1))
        mpage.click('.cam-btn[data-cam="reset"]')
        mpage.wait_for_timeout(420)
        shot = screenshot(mpage, "v2-mobile-generator-3d-controls.png", full=False)
        print("  saved", shot)
        # mobile option controls usable (window on mailer)
        mpage.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(mpage)
        no_horizontal_overflow(mpage, "mailer v2 mobile 390")
        mpage.select_option("#optWindowStyle", "oval")
        mpage.wait_for_timeout(500)
        check(mpage.input_value("#optWindowStyle") == "oval", "mobile: window option selectable")
        mpage.click("#optTearStrip")
        mpage.wait_for_timeout(500)
        check(mpage.is_checked("#optTearStrip"), "mobile: tear strip toggled")
        check(mpage.eval_on_selector_all('#dielineSvg svg g[data-layer="perf"] path', "els => els.length") == 1, "mobile: tear strip perforation line drawn in 2D")
        no_horizontal_overflow(mpage, "mailer options v2 mobile 390")
        shot = screenshot(mpage, "v2-mobile-mailer-options.png", full=False)
        print("  saved", shot)
        check(not mrec.unexpected_console(), "v2 mobile: zero console errors %s" % mrec.unexpected_console()[:2])
        check(not mrec.page_errors, "v2 mobile: zero page errors %s" % mrec.page_errors[:2])
        check(not mrec.failed_requests, "v2 mobile: zero failed requests")
        mrec.console_errors.clear()
        mctx2.close()

        # ------------------------------------------------------------------ 14. v3 3D UX: one-thumb mobile orbiting, inertia, auto-spin
        os.makedirs(UX_DIR, exist_ok=True)
        uctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        upage = uctx.new_page()
        urec = Recorder(upage)
        upage.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(upage)
        upage.click('.stage-tab[data-view="3d"]')
        upage.wait_for_timeout(400)
        no_horizontal_overflow(upage, "3D UX mobile 390")
        lay = upage.evaluate("""() => {
            const r = s => { const b = document.querySelector(s).getBoundingClientRect(); return {top: b.top, bottom: b.bottom, h: b.height, w: b.width}; };
            const cams = [...document.querySelectorAll('.cam-presets .cam-btn')].map(e => { const b = e.getBoundingClientRect(); return {h: b.height, w: b.width, top: Math.round(b.top)}; });
            const folds = [...document.querySelectorAll('.fold-actions button')].map(e => e.getBoundingClientRect().height);
            const zooms = [...document.querySelectorAll('.zoom-group .cam-btn')].map(e => e.getBoundingClientRect().height);
            return { vh: window.innerHeight, view: r('#view3d'), canvas: r('#fold3d'), cam: r('.cam-bar'), fold: r('.fold-bar'), cams, folds, zooms };
        }""")
        check(lay["view"]["bottom"] <= lay["vh"] + 1, "3D UX mobile: header + tabs + 3D + controls all fit one 390×844 screen (bottom %.0f <= %d)" % (lay["view"]["bottom"], lay["vh"]))
        check(lay["canvas"]["h"] >= 280, "3D UX mobile: canvas stays generously tall (%.0fpx)" % lay["canvas"]["h"])
        check(len({c["top"] for c in lay["cams"]}) == 1, "3D UX mobile: all 7 camera buttons sit on one row: %s" % [c["top"] for c in lay["cams"]])
        check(all(c["h"] >= 44 for c in lay["cams"]), "3D UX mobile: camera buttons are 44px+ tall (%s)" % [round(c["h"]) for c in lay["cams"]])
        check(all(c["w"] >= 41 for c in lay["cams"]), "3D UX mobile: camera buttons are 42px+ wide (%s)" % [round(c["w"]) for c in lay["cams"]])
        check(all(h >= 44 for h in lay["folds"]), "3D UX mobile: fold buttons are 44px+ tall (%s)" % [round(h) for h in lay["folds"]])
        check(all(h >= 40 for h in lay["zooms"]), "3D UX mobile: zoom buttons are 40px+ tall (%s)" % [round(h) for h in lay["zooms"]])
        check(lay["cam"]["top"] >= lay["fold"]["top"] >= lay["canvas"]["bottom"] - 1, "3D UX mobile: fold + camera controls sit below the canvas, under the thumb")
        upage.screenshot(path=os.path.join(UX_DIR, "mobile-390-3d-controls.png"))

        # natural drag: box follows the finger, and a ~220px swipe turns ~180°
        upage.click('.cam-btn[data-cam="reset"]')
        upage.wait_for_timeout(420)
        y0 = upage.evaluate("() => ({yaw: PDFoldView.yaw, pitch: PDFoldView.pitch})")
        upage.evaluate("""() => {
            const c = document.getElementById('fold3d'); const r = c.getBoundingClientRect(); const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            const fire = (t, id, x, y) => c.dispatchEvent(new PointerEvent(t, {pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: true}));
            fire('pointerdown', 51, cx, cy);
            fire('pointermove', 51, cx + 220, cy);
        }""")
        y_move = upage.evaluate("() => ({yaw: PDFoldView.yaw, pitch: PDFoldView.pitch})")
        d_yaw = y_move["yaw"] - y0["yaw"]
        check(d_yaw < 0, "3D UX mobile: swiping right turns the box right (follows the finger; yaw %.2f -> %.2f)" % (y0["yaw"], y_move["yaw"]))
        check(2.3 < abs(d_yaw) < 3.8, "3D UX mobile: one ~220px thumb swipe turns ~180° (%.0f°)" % math.degrees(abs(d_yaw)))
        upage.evaluate("""() => {
            const c = document.getElementById('fold3d'); const r = c.getBoundingClientRect(); const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            c.dispatchEvent(new PointerEvent('pointerup', {pointerId: 51, clientX: cx + 220, clientY: cy, bubbles: true, pointerType: 'touch', isPrimary: true}));
        }""")
        y_up = upage.evaluate("() => PDFoldView.yaw")
        upage.wait_for_timeout(350)
        y_glide = upage.evaluate("() => PDFoldView.yaw")
        check((y_glide - y_up) < -0.05, "3D UX mobile: releasing a flick lets it glide on with inertia (%.2f -> %.2f)" % (y_up, y_glide))
        check(abs(y_glide - y_up) < 1.2, "3D UX mobile: inertia is a gentle coast, not a wild spin (%.2f rad in 350ms)" % abs(y_glide - y_up))
        upage.wait_for_timeout(1700)
        check(upage.evaluate("() => PDFoldView._inertia === null"), "3D UX mobile: inertia settles to a full stop within 2s")

        # vertical drag: dragging down tilts toward the top (follows the finger), never flips
        upage.click('.cam-btn[data-cam="reset"]')
        upage.wait_for_timeout(420)
        p0 = upage.evaluate("() => PDFoldView.pitch")
        upage.evaluate("""() => {
            const c = document.getElementById('fold3d'); const r = c.getBoundingClientRect(); const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            const fire = (t, id, x, y) => c.dispatchEvent(new PointerEvent(t, {pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: true}));
            fire('pointerdown', 52, cx, cy); fire('pointermove', 52, cx, cy + 60); fire('pointerup', 52, cx, cy + 60);
        }""")
        upage.wait_for_timeout(80)
        p1 = upage.evaluate("() => PDFoldView.pitch")
        check(p1 > p0 + 0.2, "3D UX mobile: dragging down tilts toward the top (pitch %.2f -> %.2f)" % (p0, p1))
        # pitch is clamped so the box can never flip upside down
        upage.evaluate("""() => {
            const c = document.getElementById('fold3d'); const r = c.getBoundingClientRect(); const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            const fire = (t, id, x, y) => c.dispatchEvent(new PointerEvent(t, {pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: true}));
            fire('pointerdown', 53, cx, cy); fire('pointermove', 53, cx, cy + 600); fire('pointermove', 53, cx, cy + 1200); fire('pointerup', 53, cx, cy + 1200);
        }""")
        p2 = upage.evaluate("() => PDFoldView.pitch")
        check(p2 <= 1.521, "3D UX mobile: pitch clamps at the top limit (no upside-down flip, pitch %.2f)" % p2)

        # many pointermoves inside one frame are coalesced into a single canvas draw
        upage.click('.cam-btn[data-cam="reset"]')
        upage.wait_for_timeout(420)
        draws = upage.evaluate("""async () => {
            const v = PDFoldView; let n = 0; const orig = v.draw.bind(v);
            v.draw = function () { n++; return orig(); };
            const c = document.getElementById('fold3d'); const r = c.getBoundingClientRect(); const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            const fire = (t, id, x, y) => c.dispatchEvent(new PointerEvent(t, {pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: true}));
            fire('pointerdown', 61, cx, cy);
            for (let i = 1; i <= 20; i++) fire('pointermove', 61, cx + i * 3, cy);
            await new Promise(res => requestAnimationFrame(() => requestAnimationFrame(res)));
            const out = n;
            delete v.draw;
            fire('pointerup', 61, cx + 60, cy);
            return out;
        }""")
        check(1 <= draws <= 2, "3D UX mobile: 20 pointermoves in one frame coalesce into %d canvas draw(s)" % draws)

        # auto-spin: one tap rotates 360°, touching the box stops it, button state follows
        upage.click('.cam-btn[data-cam="reset"]')
        upage.wait_for_timeout(500)
        check(upage.evaluate("() => PDFoldView._inertia === null"), "3D UX mobile: reset stops any leftover glide")
        upage.click("#autoSpinBtn")
        upage.wait_for_timeout(120)
        ast = upage.evaluate("() => ({on: PDFoldView.autoSpin, pressed: document.getElementById('autoSpinBtn').getAttribute('aria-pressed'), cls: document.getElementById('autoSpinBtn').classList.contains('is-active')})")
        check(ast["on"] and ast["pressed"] == "true" and ast["cls"], "3D UX mobile: Auto button starts auto-spin and shows pressed state: %s" % ast)
        yaw_a = upage.evaluate("() => PDFoldView.yaw")
        upage.wait_for_timeout(1000)
        yaw_b = upage.evaluate("() => PDFoldView.yaw")
        check(0.35 < abs(yaw_b - yaw_a) < 1.0, "3D UX mobile: auto-spin turns slowly (~0.6 rad in 1s, got %.2f)" % abs(yaw_b - yaw_a))
        upage.screenshot(path=os.path.join(UX_DIR, "mobile-390-3d-autospin.png"))
        # a touch on the canvas stops auto-spin
        upage.evaluate("""() => {
            const c = document.getElementById('fold3d'); const r = c.getBoundingClientRect(); const cx = r.left + r.width / 2, cy = r.top + r.height / 2;
            const fire = (t, id, x, y) => c.dispatchEvent(new PointerEvent(t, {pointerId: id, clientX: x, clientY: y, bubbles: true, pointerType: 'touch', isPrimary: true}));
            fire('pointerdown', 71, cx, cy); fire('pointerup', 71, cx, cy);
        }""")
        upage.wait_for_timeout(120)
        st_stop = upage.evaluate("() => ({on: PDFoldView.autoSpin, pressed: document.getElementById('autoSpinBtn').getAttribute('aria-pressed')})")
        y_s1 = upage.evaluate("() => PDFoldView.yaw")
        upage.wait_for_timeout(300)
        y_s2 = upage.evaluate("() => PDFoldView.yaw")
        check((not st_stop["on"]) and st_stop["pressed"] == "false" and abs(y_s2 - y_s1) < 0.01, "3D UX mobile: touching the box stops auto-spin and resets the button: %s" % st_stop)
        # a camera preset also stops auto-spin; switching tab stops it too
        upage.click("#autoSpinBtn")
        upage.wait_for_timeout(200)
        upage.click('.cam-btn[data-cam="front"]')
        upage.wait_for_timeout(420)
        front_off = ((upage.evaluate("() => PDFoldView.yaw") + math.pi / 2 + math.pi) % (2 * math.pi)) - math.pi
        check((not upage.evaluate("() => PDFoldView.autoSpin")) and abs(front_off) < 0.05, "3D UX mobile: Front preset stops auto-spin and lands on the front view (off by %.3f rad)" % front_off)
        upage.screenshot(path=os.path.join(UX_DIR, "mobile-390-3d-front.png"))
        upage.click("#autoSpinBtn")
        upage.wait_for_timeout(200)
        upage.click('.stage-tab[data-view="2d"]')
        upage.wait_for_timeout(150)
        check(not upage.evaluate("() => PDFoldView.autoSpin"), "3D UX mobile: switching to the 2D tab stops auto-spin")
        upage.click('.stage-tab[data-view="3d"]')
        upage.wait_for_timeout(250)
        upage.click('.fold-actions button[data-fold="50"]')
        upage.wait_for_timeout(320)
        check(abs(upage.evaluate("() => PDFoldView.fold") - 0.5) < 0.02 and "is-active" in upage.get_attribute('.fold-actions button[data-fold="50"]', "class"), "3D UX mobile: Half 50% animates to 50% and highlights the active button")
        upage.screenshot(path=os.path.join(UX_DIR, "mobile-390-3d-half.png"))
        check(not urec.unexpected_console(), "3D UX mobile: zero console errors %s" % urec.unexpected_console()[:2])
        check(not urec.page_errors, "3D UX mobile: zero page errors %s" % urec.page_errors[:2])
        check(not urec.failed_requests, "3D UX mobile: zero failed requests")
        uctx.close()

        # desktop: auto button + keyboard orbit + tidy one-row camera bar
        rec.console_errors.clear(); rec.page_errors.clear(); rec.failed_requests.clear(); rec.bad_responses.clear()
        page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(page)
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(350)
        check(page.is_visible("#autoSpinBtn"), "3D UX desktop: Auto-spin button visible")
        dlay = page.evaluate("() => { const b = document.querySelector('.cam-bar').getBoundingClientRect(); const rows = new Set([...document.querySelectorAll('.cam-btn')].map(e => Math.round(e.getBoundingClientRect().top))); return {h: b.height, rows: rows.size}; }")
        check(dlay["rows"] == 1, "3D UX desktop: camera presets + zoom share one compact row (%s)" % dlay)
        page.focus("#fold3d")
        ky0 = page.evaluate("() => PDFoldView.yaw")
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(120)
        ky1 = page.evaluate("() => PDFoldView.yaw")
        check(ky1 < ky0 - 0.1, "3D UX desktop: ArrowRight orbits via keyboard (%.2f -> %.2f)" % (ky0, ky1))
        page.keyboard.press("Space")
        page.wait_for_timeout(120)
        check(page.evaluate("() => PDFoldView.autoSpin"), "3D UX desktop: Space toggles auto-spin")
        page.wait_for_timeout(500)
        page.screenshot(path=os.path.join(UX_DIR, "desktop-1280-3d-autospin.png"))
        page.click('.cam-btn[data-cam="reset"]')
        page.wait_for_timeout(420)
        check(not page.evaluate("() => PDFoldView.autoSpin"), "3D UX desktop: Reset stops auto-spin")
        check(not rec.unexpected_console(), "3D UX desktop: zero console errors %s" % rec.unexpected_console()[:2])
        check(not rec.page_errors, "3D UX desktop: zero page errors %s" % rec.page_errors[:2])
        check(not rec.unexpected_http(), "3D UX desktop: zero unexpected HTTP errors %s" % rec.unexpected_http()[:2])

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
