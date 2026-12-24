"""Playwright E2E + visual QA for the /dielines "2D + 3D" / "3D Grid" toggle (2026-12-24).

Local run (Flask on a throw-away DB, port 5192):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/e2e_3d_grid.py

Live check (after pushing to origin/main and waiting for Render):
  LD_LIBRARY_PATH=... python3 tests/e2e_3d_grid.py --live https://parceldie-mvp.onrender.com

Screenshots go to downloads/parceldie-3d-grid-toggle-2026-12-24/.
"""
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-3d-grid-toggle-2026-12-24")

sys.path.insert(0, ROOT)

from playwright.sync_api import sync_playwright  # noqa: E402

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

    def clear(self):
        self.console_errors.clear(); self.page_errors.clear(); self.failed_requests.clear(); self.bad_responses.clear()

    def unexpected_console(self):
        return [e for e in self.console_errors if "402" not in e]

    def unexpected_http(self):
        return [r for r in self.bad_responses if not (r.startswith("402") and "/api/export/" in r)]

    def unexpected_failed(self):
        # ERR_ABORTED = the browser cancelled a pending lazy image when scrolled away / navigating;
        # that is normal lazy-loading behaviour, not a broken request.
        return [r for r in self.failed_requests if "net::ERR_ABORTED" not in r]


def shot(page, name, full=False):
    path = os.path.join(OUT_DIR, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    page.screenshot(path=path, full_page=full)
    return path


def no_overflow(page, label):
    w = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
    check(w["sw"] <= w["cw"] + 1, "%s: no horizontal overflow (%s)" % (label, w))


def col_count(page):
    return page.evaluate("() => getComputedStyle(document.getElementById('structGrid')).gridTemplateColumns.split(' ').length")


def load_lazy_thumbs(page, timeout=60000):
    page.evaluate("""async () => {
        const step = Math.max(300, Math.floor(window.innerHeight * 0.8));
        for (let y = 0; y <= document.documentElement.scrollHeight; y += step) {
            window.scrollTo(0, y);
            await new Promise(r => requestAnimationFrame(() => setTimeout(r, 45)));
        }
        window.scrollTo(0, 0);
        document.querySelectorAll('img.thumb-img').forEach(i => {
            if (!i.complete || !i.naturalWidth) { i.loading = 'eager'; const s = i.getAttribute('src'); i.setAttribute('src', s); }
        });
    }""")
    page.wait_for_function("() => Array.from(document.querySelectorAll('img.thumb-img')).every(i => i.complete && i.naturalWidth > 0)", timeout=timeout)


def visible_cards(page):
    return page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.length")


def visible_slugs(page):
    return page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden)", "els => els.map(e => e.dataset.slug)")


def scroll_catalog(page, extra=0):
    """Scroll the page so the catalog toolbar + grid top sit just under the (sticky) header."""
    page.evaluate("""(extra) => {
        const tb = document.querySelector('.catalog-toolbar');
        const hd = document.querySelector('.site-header');
        const cs = hd ? getComputedStyle(hd) : null;
        const sticky = cs && (cs.position === 'sticky' || cs.position === 'fixed');
        const off = (sticky ? hd.getBoundingClientRect().height : 0) + 10;
        const y = tb.getBoundingClientRect().top + window.scrollY - off + extra;
        window.scrollTo(0, Math.max(0, y));
    }""", extra)
    page.wait_for_timeout(280)


def wait_dieline(page):
    page.wait_for_function("() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }", timeout=15000 if "127.0.0.1" in page.url else 45000)
    page.wait_for_timeout(150)


def img_stats(page):
    return page.eval_on_selector_all("img.thumb-img", """els => els.map(e => {
        const r = e.getBoundingClientRect();
        return {src: e.getAttribute('src'), nw: e.naturalWidth, nh: e.naturalHeight, w: Math.round(r.width), h: Math.round(r.height), loading: e.getAttribute('loading')};
    })""")


def run_local():
    global PORT, BASE
    PORT = 5192
    BASE = "http://127.0.0.1:%d" % PORT
    _TMP = tempfile.mkdtemp(prefix="parceldie-grid-e2e-")
    os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e.db")
    os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
    os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
    for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
        os.environ.pop(k, None)
    from werkzeug.serving import make_server
    import app as A
    from dieline import geometry as g

    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.4)
    os.makedirs(OUT_DIR, exist_ok=True)

    struct_counts = {"all": len(g.STRUCTURE_ORDER)}
    for c in g.CATEGORIES:
        if c["id"] != "all":
            struct_counts[c["id"]] = sum(1 for sl in g.STRUCTURE_ORDER if g.STRUCTURES[sl]["category"] == c["id"])
    food_slugs = [sl for sl in g.STRUCTURE_ORDER if g.STRUCTURES[sl]["category"] == "food"]

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])

        # ---------------------------------------------------------------- 1. desktop 1280×800 default 2D+3D
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        rec = Recorder(page)
        page.goto(BASE + "/dielines", wait_until="networkidle")
        no_overflow(page, "desktop default 1280")
        check(page.get_attribute("#catalog", "data-layout") == "both", "default layout is 2D + 3D ('both')")
        check(page.is_visible("#layoutToggle"), "layout toggle visible in toolbar")
        check(page.eval_on_selector_all(".layout-btn", "els => els.map(e => e.textContent.trim())") == ["2D + 3D", "3D Grid"], "toggle buttons read '2D + 3D' and '3D Grid'")
        check(page.get_attribute('.layout-btn[data-layout="both"]', "aria-pressed") == "true", "2D + 3D is pressed by default")
        check(page.get_attribute('.layout-btn[data-layout="3d"]', "aria-pressed") == "false", "3D Grid is not pressed by default")
        check(page.eval_on_selector_all("#structGrid .struct-card", "els => els.length") == 100, "default view renders 100 structure cards")
        check(page.eval_on_selector_all("img.thumb-img", "els => els.every(e => e.getAttribute('src').startsWith('/thumb/') && !e.getAttribute('src').startsWith('/thumb3d/'))"), "default view uses 2D+3D thumbnails (/thumb/<slug>.svg)")
        check(page.eval_on_selector_all("img.thumb-img", "els => els.every(e => e.getAttribute('data-src-3d').startsWith('/thumb3d/'))"), "every card carries its 3D-only URL for the toggle")
        scroll_catalog(page)
        shot(page, "04-desktop-2d-3d-default.png")

        # ---------------------------------------------------------------- 2. toggle → 3D Grid
        page.click('.layout-btn[data-layout="3d"]')
        page.wait_for_function("() => document.getElementById('catalog').dataset.layout === '3d'")
        check(page.get_attribute("#catalog", "data-layout") == "3d", "clicking 3D Grid switches catalog to data-layout=3d")
        check("layout=3d" in page.url, "URL updated with ?layout=3d: %s" % page.url)
        check(page.get_attribute('.layout-btn[data-layout="3d"]', "aria-pressed") == "true", "3D Grid button now pressed")
        check(page.get_attribute('.layout-btn[data-layout="both"]', "aria-pressed") == "false", "2D + 3D button released")
        srcs = page.eval_on_selector_all("img.thumb-img", "els => els.map(e => e.getAttribute('src'))")
        check(len(srcs) == 100 and all(s == "/thumb3d/%s.svg" % sl for s, sl in zip(srcs, g.STRUCTURE_ORDER)), "all 100 card images swap to /thumb3d/<slug>.svg")
        check(page.eval_on_selector_all("img.thumb-img", "els => els.every(e => e.getAttribute('loading') === 'lazy')"), "3D grid images stay loading=lazy")
        check(col_count(page) == 4, "desktop 1280: 3D grid has 4 columns (got %s)" % col_count(page))
        hidden_meta = page.evaluate("""() => ['.struct-sub', '.struct-uses', '.struct-foot', '.struct-code'].map(s => {
            const el = document.querySelector('#structGrid .struct-card ' + s);
            return el ? getComputedStyle(el).display : 'missing';
        })""")
        check(all(v == "none" for v in hidden_meta), "3D grid hides small print (sub/uses/foot/code): %s" % hidden_meta)
        check(page.eval_on_selector("#structGrid .struct-card .tpl-cat", "el => getComputedStyle(el).display !== 'none' && el.textContent.trim().length > 0"), "category label stays visible under each 3D card")

        page.wait_for_timeout(500)
        scroll_catalog(page)
        load_lazy_thumbs(page)
        stats = img_stats(page)
        check(len(stats) == 100 and all(s["nw"] > 0 and s["nh"] > 0 for s in stats), "all 100 3D-only images loaded")
        check(all(abs(s["nw"] / float(s["nh"]) - 360.0 / 270.0) < 0.02 for s in stats), "3D-only images have 4:3 intrinsic ratio (360×270 viewBox)")
        check(all(s["w"] >= 250 and s["h"] >= 185 for s in stats), "3D cards render big on desktop (min %dx%d px, expected ≥250×185)" % (min(s["w"] for s in stats), min(s["h"] for s in stats)))
        check(all(abs(s["w"] / float(s["h"]) - 4.0 / 3.0) < 0.03 for s in stats), "3D image box is 4:3 (no letterboxing/cropping)")
        check(len(set(s["src"] for s in stats)) == 100, "100 unique 3D-only image URLs")
        # confirm the served SVG really is 3D-only
        svg_txt = page.request.get(BASE + "/thumb3d/mailer-box.svg").text()
        check("pd-studio" in svg_txt and "2D DIELINE" not in svg_txt and "#e11d48" not in svg_txt.lower(), "served 3D-only SVG has studio backdrop and no 2D dieline")

        scroll_catalog(page)
        shot(page, "01-desktop-3d-grid-top.png")
        scroll_catalog(page, 1420)
        shot(page, "02-desktop-3d-grid-mid.png")
        page.evaluate("() => window.scrollTo(0, 0)")
        page.wait_for_timeout(200)

        # ---------------------------------------------------------------- 3. search + category filter inside 3D Grid
        page.fill("#catalogSearch", "clamshell")
        page.wait_for_timeout(250)
        got = visible_slugs(page)
        check("burger-clamshell" in got and "eyeglasses-case-box" in got and len(got) == 2, "3D Grid search 'clamshell' → 2 clamshell structures (%s)" % got)
        check(page.get_attribute("#catalog", "data-layout") == "3d", "layout stays 3D after searching")
        check(page.eval_on_selector_all("#structGrid .struct-card:not(.is-hidden) img.thumb-img", "els => els.every(e => e.getAttribute('src').startsWith('/thumb3d/'))"), "filtered 3D results keep 3D-only images")
        shot(page, "06-desktop-3d-grid-search.png")
        page.fill("#catalogSearch", "")
        page.wait_for_timeout(150)
        check(visible_cards(page) == 100, "clearing search restores 100 cards in 3D Grid")

        page.click('.cat-tab[data-cat="food"]')
        page.wait_for_timeout(200)
        got = visible_slugs(page)
        check(len(got) == struct_counts["food"] and set(got) == set(food_slugs), "3D Grid category filter 'food' shows %d structures" % struct_counts["food"])
        check("category=food" in page.url and "layout=3d" in page.url, "URL carries both category and layout: %s" % page.url)
        shot(page, "06b-desktop-3d-grid-food.png")
        page.click('.cat-tab[data-cat="all"]')
        page.wait_for_timeout(150)
        check(visible_cards(page) == 100, "resetting category restores 100 cards in 3D Grid")

        # ---------------------------------------------------------------- 4. click into a structure from 3D Grid
        page.click('.struct-card[data-slug="burger-clamshell"] h3 a')
        page.wait_for_load_state("networkidle")
        wait_dieline(page)
        check("/dieline/burger-clamshell" in page.url, "clicking a 3D card opens /dieline/burger-clamshell: %s" % page.url)
        check("Burger Clamshell" in page.inner_text("h1"), "generator page loads the structure")
        no_overflow(page, "desktop generator from 3D grid")
        page.go_back(wait_until="networkidle")
        page.wait_for_timeout(300)
        check(page.get_attribute("#catalog", "data-layout") == "3d", "going back keeps the 3D Grid view")
        check(not rec.unexpected_console(), "desktop default/3D grid: zero console errors %s" % rec.unexpected_console()[:2])
        check(not rec.page_errors, "desktop: zero page errors %s" % rec.page_errors[:2])
        check(not rec.unexpected_failed(), "desktop: zero failed requests %s" % rec.unexpected_failed()[:2])
        check(not rec.unexpected_http(), "desktop: zero unexpected HTTP errors %s" % rec.unexpected_http()[:2])

        # ---------------------------------------------------------------- 5. refresh / shared URL persistence
        rec.clear()
        page.goto(BASE + "/dielines?layout=3d", wait_until="networkidle")
        check(page.get_attribute("#catalog", "data-layout") == "3d", "?layout=3d is server-rendered as 3D Grid on refresh")
        check(page.eval_on_selector_all("img.thumb-img", "els => els.slice(0, 10).every(e => e.getAttribute('src').startsWith('/thumb3d/'))"), "?layout=3d refresh serves 3D-only image URLs immediately")
        page.goto(BASE + "/dielines?layout=both", wait_until="networkidle")
        check(page.get_attribute("#catalog", "data-layout") == "both", "?layout=both renders the default 2D + 3D view")
        check(page.eval_on_selector_all("img.thumb-img", "els => els.slice(0, 10).every(e => e.getAttribute('src').startsWith('/thumb/'))"), "?layout=both uses 2D+3D thumbnails")

        # fresh context: localStorage remembers the last choice when the URL has no ?layout=
        ctx2 = browser.new_context(viewport={"width": 1280, "height": 800})
        p2 = ctx2.new_page()
        rec2 = Recorder(p2)
        p2.goto(BASE + "/dielines", wait_until="networkidle")
        check(p2.get_attribute("#catalog", "data-layout") == "both", "fresh visitor starts on 2D + 3D")
        p2.click('.layout-btn[data-layout="3d"]')
        p2.wait_for_function("() => document.getElementById('catalog').dataset.layout === '3d'")
        check(p2.evaluate("() => localStorage.getItem('parceldie.catalogLayout')") == "3d", "choice saved to localStorage")
        p3 = ctx2.new_page()
        p3.goto(BASE + "/dielines", wait_until="networkidle")
        p3.wait_for_function("() => document.getElementById('catalog').dataset.layout === '3d'", timeout=5000)
        check(p3.eval_on_selector("img.thumb-img", "el => el.getAttribute('src').startsWith('/thumb3d/')"), "returning visitor (localStorage) gets 3D Grid with 3D-only images")
        # explicit URL wins over localStorage
        p3.goto(BASE + "/dielines?layout=both", wait_until="networkidle")
        p3.wait_for_timeout(200)
        check(p3.get_attribute("#catalog", "data-layout") == "both", "explicit ?layout=both overrides the remembered 3D choice")

        # ---------------------------------------------------------------- 6. templates view shares the toggle
        rec2.clear()
        p2.goto(BASE + "/dielines?view=templates&layout=both", wait_until="networkidle")
        check(p2.is_visible("#layoutToggle"), "templates view shows the layout toggle")
        check(p2.get_attribute("#catalog", "data-layout") == "both", "templates view with ?layout=both starts as 2D + 3D")
        p2.click('.layout-btn[data-layout="3d"]')
        p2.wait_for_function("() => document.getElementById('catalog').dataset.layout === '3d'")
        tsrcs = p2.eval_on_selector_all("img.thumb-img", "els => els.map(e => e.getAttribute('src'))")
        check(len(tsrcs) == 100 and all(s.startswith("/thumb3d/p/") for s in tsrcs), "templates 3D Grid uses preset 3D-only thumbnails (/thumb3d/p/<slug>.svg)")
        check(col_count(p2) == 4, "templates 3D grid has 4 columns at 1280")
        load_lazy_thumbs(p2, timeout=60000)
        tstats = img_stats(p2)
        check(all(s["nw"] > 0 and s["w"] >= 250 for s in tstats), "templates 3D-only images load at full card size")
        p2.evaluate("() => window.scrollTo(0, 0)")
        p2.wait_for_timeout(250)
        scroll_catalog(p2)
        shot(p2, "07-desktop-templates-3d-grid.png")
        p2.fill("#catalogSearch", "window")
        p2.wait_for_timeout(250)
        check(visible_cards(p2) >= 20, "templates 3D Grid search 'window' works (%d)" % visible_cards(p2))
        check(not rec2.unexpected_console(), "templates/persistence pages: zero console errors %s" % rec2.unexpected_console()[:2])
        check(not rec2.page_errors, "templates/persistence pages: zero page errors %s" % rec2.page_errors[:2])
        check(not rec2.unexpected_http(), "templates/persistence pages: zero unexpected HTTP errors %s" % rec2.unexpected_http()[:2])
        ctx2.close()
        ctx.close()

        # ---------------------------------------------------------------- 7. tablet 768×1024 → 3 columns
        tctx = browser.new_context(viewport={"width": 768, "height": 1024})
        tp = tctx.new_page()
        trec = Recorder(tp)
        tp.goto(BASE + "/dielines?layout=3d", wait_until="networkidle")
        tp.wait_for_timeout(350)
        no_overflow(tp, "tablet 768 3D grid")
        check(col_count(tp) == 3, "tablet 768: 3D grid has 3 columns (got %s)" % col_count(tp))
        check(tp.is_visible("#layoutToggle"), "tablet: toggle visible")
        scroll_catalog(tp)
        shot(tp, "08-tablet-768-3d-grid.png")
        check(not trec.unexpected_console() and not trec.page_errors, "tablet: zero console/page errors")
        tctx.close()

        # ---------------------------------------------------------------- 8. mobile 390×844 → 2 columns
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mp = mctx.new_page()
        mrec = Recorder(mp)
        mp.goto(BASE + "/dielines?layout=3d", wait_until="networkidle")
        mp.wait_for_timeout(450)
        no_overflow(mp, "mobile 390 3D grid")
        check(mp.get_attribute("#catalog", "data-layout") == "3d", "mobile: ?layout=3d renders 3D Grid")
        check(col_count(mp) == 2, "mobile 390: 3D grid has 2 columns (got %s)" % col_count(mp))
        check(mp.is_visible("#layoutToggle"), "mobile: toggle visible")
        check(mp.eval_on_selector_all("#structGrid .struct-card", "els => els.length") == 100, "mobile: 100 cards in 3D Grid")
        load_lazy_thumbs(mp, timeout=60000)
        mstats = img_stats(mp)
        check(all(s["nw"] > 0 for s in mstats), "mobile: all 3D-only images loaded")
        check(all(s["w"] >= 150 and s["h"] >= 112 for s in mstats), "mobile: 3D cards are big two-up tiles (min %dx%d px)" % (min(s["w"] for s in mstats), min(s["h"] for s in mstats)))
        scroll_catalog(mp)
        shot(mp, "03-mobile-390-3d-grid.png")
        shot(mp, "03b-mobile-390-3d-grid-full.png", full=True)
        mp.evaluate("() => window.scrollTo(0, document.getElementById('structGrid').getBoundingClientRect().top + window.scrollY - 70)")
        mp.wait_for_timeout(250)
        shot(mp, "03d-mobile-390-3d-grid-cards.png")

        mp.fill("#catalogSearch", "clamshell")
        mp.wait_for_timeout(250)
        check(visible_cards(mp) == 2, "mobile 3D Grid search works (clamshell: %d)" % visible_cards(mp))
        mp.fill("#catalogSearch", "")
        mp.click('.cat-tab[data-cat="food"]')
        mp.wait_for_timeout(250)
        check(visible_cards(mp) == struct_counts["food"], "mobile 3D Grid category filter works (%d)" % visible_cards(mp))
        shot(mp, "03c-mobile-390-3d-grid-food.png")
        no_overflow(mp, "mobile 390 3D grid filtered")
        mp.click('.struct-card[data-slug="burger-clamshell"] h3 a')
        mp.wait_for_load_state("networkidle")
        wait_dieline(mp)
        check("/dieline/burger-clamshell" in mp.url, "mobile: tapping a 3D card opens the generator")
        no_overflow(mp, "mobile 390 generator")
        check(not mrec.unexpected_console(), "mobile: zero console errors %s" % mrec.unexpected_console()[:2])
        check(not mrec.page_errors, "mobile: zero page errors %s" % mrec.page_errors[:2])
        check(not mrec.unexpected_failed(), "mobile: zero failed requests %s" % mrec.unexpected_failed()[:2])
        check(not mrec.unexpected_http(), "mobile: zero unexpected HTTP errors %s" % mrec.unexpected_http()[:2])
        mctx.close()

        browser.close()
    server.shutdown()


def run_live(base):
    os.makedirs(OUT_DIR, exist_ok=True)
    from dieline import geometry as g  # only for slug order
    import json
    import urllib.request
    with urllib.request.urlopen(base + "/api/health", timeout=60) as r:
        health = json.loads(r.read().decode())
    check(health.get("structures") == 100 and health.get("templates") == 100, "live /api/health reports structures: 100, templates: 100 (%s)" % health)
    with urllib.request.urlopen(base + "/thumb3d/mailer-box.svg", timeout=60) as r:
        code = r.status
        body = r.read().decode()
    check(code == 200 and "pd-studio" in body and "2D DIELINE" not in body, "live /thumb3d/mailer-box.svg → 200, 3D-only SVG")
    with urllib.request.urlopen(base + "/thumb3d/p/mailer-window-220.svg", timeout=60) as r:
        check(r.status == 200 and "pd-studio" in r.read().decode(), "live /thumb3d/p/mailer-window-220.svg → 200")

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        rec = Recorder(page)
        page.goto(base + "/dielines", wait_until="networkidle", timeout=90000)
        page.wait_for_timeout(500)
        check(page.get_attribute("#catalog", "data-layout") == "both", "live: default is 2D + 3D")
        check(page.eval_on_selector_all("#structGrid .struct-card", "els => els.length") == 100, "live: 100 structure cards")
        check(page.is_visible("#layoutToggle"), "live: toggle visible")
        no_overflow(page, "live desktop default")
        page.click('.layout-btn[data-layout="3d"]')
        page.wait_for_function("() => document.getElementById('catalog').dataset.layout === '3d'")
        check("layout=3d" in page.url, "live: URL gets ?layout=3d")
        check(col_count(page) == 4, "live: 4 columns at 1280")
        srcs = page.eval_on_selector_all("img.thumb-img", "els => els.map(e => e.getAttribute('src'))")
        check(len(srcs) == 100 and all(s.startswith("/thumb3d/") for s in srcs), "live: all 100 images swapped to /thumb3d/<slug>.svg")
        page.evaluate("""async () => {
            const step = 600;
            for (let y = 0; y <= 3200; y += step) { window.scrollTo(0, y); await new Promise(r => setTimeout(r, 120)); }
            window.scrollTo(0, 0);
        }""")
        page.wait_for_function("() => Array.from(document.querySelectorAll('img.thumb-img')).slice(0, 24).every(i => i.complete && i.naturalWidth > 0)", timeout=60000)
        page.wait_for_timeout(500)
        scroll_catalog(page)
        shot(page, "05-live-desktop-3d-grid.png")
        st = img_stats(page)
        check(all(s["nw"] > 0 for s in st[:24]), "live: first 24 3D-only images loaded")
        check(min(s["w"] for s in st) >= 250, "live: 3D cards big at 1280 (min width %d px)" % min(s["w"] for s in st))
        page.fill("#catalogSearch", "clamshell")
        page.wait_for_timeout(300)
        got = visible_slugs(page)
        check(len(got) == 2 and "burger-clamshell" in got, "live: search inside 3D Grid works (%s)" % got)
        page.fill("#catalogSearch", "")
        page.wait_for_timeout(200)
        page.click('.struct-card[data-slug="burger-clamshell"] h3 a')
        page.wait_for_load_state("networkidle", timeout=90000)
        wait_dieline(page)
        check("/dieline/burger-clamshell" in page.url, "live: clicking a 3D card opens the generator")
        check(not rec.unexpected_console(), "live: zero console errors %s" % rec.unexpected_console()[:2])
        check(not rec.page_errors, "live: zero page errors %s" % rec.page_errors[:2])
        check(not rec.unexpected_failed(), "live: zero failed requests %s" % rec.unexpected_failed()[:2])
        check(not rec.unexpected_http(), "live: zero unexpected HTTP errors %s" % rec.unexpected_http()[:2])

        # live mobile spot check
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mp = mctx.new_page()
        mrec = Recorder(mp)
        mp.goto(base + "/dielines?layout=3d", wait_until="networkidle", timeout=90000)
        mp.wait_for_timeout(800)
        no_overflow(mp, "live mobile 390 3D grid")
        check(col_count(mp) == 2, "live mobile: 2 columns in 3D Grid (got %s)" % col_count(mp))
        mp.wait_for_function("() => Array.from(document.querySelectorAll('img.thumb-img')).slice(0, 6).every(i => i.complete && i.naturalWidth > 0)", timeout=60000)
        scroll_catalog(mp)
        shot(mp, "05b-live-mobile-390-3d-grid.png")
        check(not mrec.unexpected_console() and not mrec.page_errors and not mrec.unexpected_http(), "live mobile: zero console/page/HTTP errors")
        mctx.close()
        ctx.close()
        browser.close()


def main():
    live = None
    if "--live" in sys.argv:
        live = sys.argv[sys.argv.index("--live") + 1]
    if live:
        run_live(live.rstrip("/"))
    else:
        run_local()
    print("\n== e2e_3d_grid: %d passed, %d failed ==" % (len(PASSES), len(FAILURES)))
    for f in FAILURES:
        print("  FAILED:", f)
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
