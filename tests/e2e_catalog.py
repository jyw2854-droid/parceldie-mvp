"""Playwright E2E + visual QA for the completed 100-unique-structure catalog (Wave 3 final, 2026-12-24).

Starts the Flask app on a local port with a throw-away DB, drives Chromium through:
  * /dielines default = 100 genuinely distinct base structures (one card per structure, unique
    thumbnail per card, lazy loading, category filters by structure count, instant search,
    empty state, zero console errors, no horizontal overflow)
  * 5×20 thumbnail contact sheet for all 100 structures
  * clicking a structure opens the generator pre-loaded (/dieline/<slug>)
  * /dielines?view=templates still lists all 100 ready-size templates (preset thumbnails)
  * legacy /template/<slug> SEO URLs and /dieline/<slug> URLs keep working
  * all 83 Wave 1 + Wave 2 + Wave 3 structures: 2D + 3D at 0 % / 50 % / 100 % (screenshots + canvas / bbox checks)
  * unpaid 402 on /api/export/<slug>/{svg,pdf,ai,dxf} for every Wave 1 structure
  * mobile 390×844 catalog
Screenshots go to downloads/parceldie-wave3-100-2026-12-24/e2e/.

Run (from products/dieline-mvp):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu python3 tests/e2e_catalog.py
"""
import json
import os
import sys
import tempfile
import threading
import time
import urllib.request
import urllib.error

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-wave3-100-2026-12-24", "e2e")

_TMP = tempfile.mkdtemp(prefix="parceldie-cat-e2e-")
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

PORT = 5188
BASE = "http://127.0.0.1:%d" % PORT
FAILURES = []
PASSES = []

WAVE1_28 = [
    "burger-clamshell", "fries-scoop", "cup-sleeve", "noodle-takeout", "cake-slice-box",
    "bottle-carrier-4", "bottle-carrier-6", "paper-bag", "tote-box", "pyramid-box",
    "stand-up-pouch", "rigid-envelope", "vinyl-lp-mailer", "cd-sleeve", "book-fold-mailer",
    "triangular-mailer", "magnetic-book-box", "shoulder-neck-box", "heart-box", "pentagon-box",
    "cone-box", "pdq-display", "hang-card-blister", "five-panel-folder", "full-overlap-rsc",
    "octabin-bin", "dispenser-box", "hex-tube-tall",
]
WAVE2_30 = [
    "macaron-sleeve-tray", "cupcake-carrier-4", "donut-flat-box", "popcorn-box", "sushi-boat-tray",
    "hotdog-tray", "sandwich-wedge", "egg-carton-6", "wine-neck-carrier", "beer-can-wrap-4",
    "round-cylinder-tube", "oval-tube-box", "coffee-bag-gusset", "angled-tuck-box", "steep-collar-jar-box",
    "header-bag-card", "euro-hang-box", "tear-away-display-box", "trapezoid-cosmetic-box", "garment-flat-box",
    "bowtie-mailer", "petal-top-box", "treasure-chest-box", "star-box", "lantern-gable-box",
    "corner-crush-mailer", "folder-pocket-a4", "magazine-file-holder", "counter-easel-stand", "bin-divider-tote",
]
WAVE3_25 = [
    "phone-box-telescope", "watch-pillow-box", "eyeglasses-case-box", "double-lid-mailer",
    "cube-gift-box", "frame-window-box", "cake-carrier-tall", "bento-lunch-box",
    "pizza-slice-tray", "cookie-window-carton", "ice-cream-cone-holder", "juice-tetra-gable",
    "dropper-serum-box", "lipstick-slim-carton", "soap-band-belly", "blister-pharma-carton",
    "gift-set-duo-tray", "shoe-box-hinged", "tie-belt-sleeve", "business-card-box",
    "envelope-clasp-mailer", "pallet-tray-collar", "shipping-divider-box", "tier-step-display",
    "hang-tab-sleeve",
]
NEW_58 = WAVE1_28 + WAVE2_30
NEW_83 = WAVE1_28 + WAVE2_30 + WAVE3_25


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
        out = []
        for r in self.bad_responses:
            if r.startswith("402") and "/api/export/" in r:
                continue
            out.append(r)
        return out


def shot(page, name, full=False):
    path = os.path.join(OUT_DIR, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    page.screenshot(path=path, full_page=full)
    return path


def no_overflow(page, label):
    w = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
    check(w["sw"] <= w["cw"] + 1, "%s: no horizontal overflow (%s)" % (label, w))


def wait_dieline(page):
    page.wait_for_function("() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }", timeout=15000)
    page.wait_for_timeout(150)


def canvas_info(page, sel="#fold3d"):
    return page.evaluate("""(sel) => {
        const c = document.querySelector(sel);
        const ctx = c.getContext('2d');
        const w = c.width, h = c.height;
        const data = ctx.getImageData(0, 0, w, h).data;
        const colors = new Set();
        let opaque = 0;
        let minX = w, maxX = -1, minY = h, maxY = -1;
        for (let y = 0; y < h; y += 3) for (let x = 0; x < w; x += 3) {
            const i = (y * w + x) * 4;
            if (data[i + 3] > 0) { opaque++; if (x < minX) minX = x; if (x > maxX) maxX = x; if (y < minY) minY = y; if (y > maxY) maxY = y; }
            colors.add((data[i] >> 4) + ',' + (data[i + 1] >> 4) + ',' + (data[i + 2] >> 4));
        }
        return {w, h, opaque, colors: colors.size, bbox: [minX, minY, maxX, maxY]};
    }""", sel)


def load_lazy_thumbs(page, timeout=30000):
    page.evaluate("""async () => {
        const step = Math.max(300, Math.floor(window.innerHeight * 0.8));
        for (let y = 0; y <= document.documentElement.scrollHeight; y += step) {
            window.scrollTo(0, y);
            await new Promise(r => requestAnimationFrame(() => setTimeout(r, 60)));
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


def run():
    os.makedirs(OUT_DIR, exist_ok=True)
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.4)

    struct_counts = {"all": len(g.STRUCTURE_ORDER)}
    for c in g.CATEGORIES:
        if c["id"] != "all":
            struct_counts[c["id"]] = sum(1 for sl in g.STRUCTURE_ORDER if g.STRUCTURES[sl]["category"] == c["id"])

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])

        # ------------------------------------------------------------ 1. desktop structures catalog 1280
        ctx = browser.new_context(viewport={"width": 1280, "height": 900})
        page = ctx.new_page()
        rec = Recorder(page)
        page.goto(BASE + "/dielines", wait_until="networkidle")
        no_overflow(page, "catalog desktop 1280")
        count_txt = page.inner_text("#catalogCount")
        check("100" in count_txt and "distinct" in count_txt.lower(), "catalog count badge: %r" % count_txt.strip())
        check(page.eval_on_selector_all("#structGrid .struct-card", "els => els.length") == 100, "catalog renders 100 unique structure cards")
        check(page.eval_on_selector_all("#structGrid .tpl-card", "els => els.length") == 0, "default catalog has no padded template cards")
        check(page.eval_on_selector_all(".cat-tab", "els => els.length") == 8, "catalog has All + 7 category tabs")
        check(page.is_visible("#catalogSearch"), "search box visible")
        shot(page, "01-catalog-100-desktop-top.png")
        lazy_attrs = page.eval_on_selector_all("img.thumb-img", "els => els.map(e => e.getAttribute('loading'))")
        check(len(lazy_attrs) == 100 and all(v == "lazy" for v in lazy_attrs), "all 100 catalog thumbnails use loading=lazy")

        load_lazy_thumbs(page)
        thumbs = page.eval_on_selector_all("img.thumb-img", "els => els.map(e => ({src: e.getAttribute('src'), w: e.naturalWidth, h: e.naturalHeight}))")
        check(len(thumbs) == 100, "100 thumbnail images in the catalog (got %d)" % len(thumbs))
        check(all(t["w"] > 100 and t["h"] > 60 for t in thumbs), "all 100 thumbnails loaded with intrinsic size")
        check(all(t["src"] == "/thumb/%s.svg" % s for t, s in zip(thumbs, g.STRUCTURE_ORDER)), "each card uses its own structure thumbnail")
        check(len(set(t["src"] for t in thumbs)) == 100, "all 100 structure thumbnails are unique")
        page.wait_for_timeout(300)
        shot(page, "02-catalog-100-desktop-full.png", full=True)

        # contact sheet: 5 columns × 9 rows of the real thumbnail endpoints
        sheet = browser.new_context(viewport={"width": 1400, "height": 1800})
        sp = sheet.new_page()
        html = "<html><body style='margin:0;background:#fff'><div style='display:grid;grid-template-columns:repeat(5,274px)'>"
        html += "".join("<img src='%s/thumb/%s.svg' width='264' height='168'>" % (BASE, s) for s in g.STRUCTURE_ORDER)
        html += "</div></body></html>"
        sp.set_content(html, wait_until="networkidle")
        sp.wait_for_timeout(400)
        sp.screenshot(path=os.path.join(OUT_DIR, "03-catalog-100-thumbnails-sheet.png"), full_page=True)
        broken = sp.evaluate("() => Array.from(document.images).filter(i => !i.complete || !i.naturalWidth).map(i => i.getAttribute('src'))")
        check(broken == [], "thumbnail contact sheet: no broken images %s" % broken[:4])
        sheet.close()

        # ------------------------------------------------------------ 2. category filter + search + URL state
        for cat in ("ecommerce", "food", "beauty", "apparel", "gift", "shipping", "display"):
            page.click('.cat-tab[data-cat="%s"]' % cat)
            page.wait_for_timeout(80)
            check(visible_cards(page) == struct_counts[cat], "filter %s shows %d structures (got %d)" % (cat, struct_counts[cat], visible_cards(page)))
        page.click('.cat-tab[data-cat="all"]')
        page.wait_for_timeout(80)

        def search(q):
            page.fill("#catalogSearch", q)
            page.wait_for_timeout(150)
            return visible_slugs(page)

        got = search("clamshell")
        check("burger-clamshell" in got and "eyeglasses-case-box" in got, "search 'clamshell' → clamshell structures (burger + eyeglasses) (%s)" % got)
        got = search("FEFCO 0203")
        check("full-overlap-rsc" in got and all("rsc" in s or "full-overlap" in s for s in got), "search 'FEFCO 0203' → full-overlap-rsc (%s)" % got)
        got = search("cone")
        check("cone-box" in got and len(got) >= 1, "search 'cone' → cone-box (%s)" % got)
        got = search("heart")
        check(got == ["heart-box"], "search 'heart' → heart-box only (%s)" % got)
        got = search("zzzz-no-such-box")
        check(len(got) == 0 and page.is_visible("#catalogEmpty"), "no-results search shows the empty message")
        shot(page, "04-catalog-100-desktop-search-empty.png")
        search("")
        check(visible_cards(page) == 100, "clearing the search restores all 100 structures")

        page.goto(BASE + "/dielines?category=food&q=clamshell", wait_until="networkidle")
        page.wait_for_timeout(200)
        got = visible_slugs(page)
        check(got == ["burger-clamshell"], "pre-filtered URL (food + clamshell) shows matching structure (%s)" % got)

        check(not rec.unexpected_console(), "catalog desktop: zero console errors %s" % rec.unexpected_console()[:2])
        check(not rec.page_errors, "catalog desktop: zero page errors %s" % rec.page_errors[:2])
        check(not rec.failed_requests, "catalog desktop: zero failed requests %s" % rec.failed_requests[:2])
        check(not rec.unexpected_http(), "catalog desktop: zero unexpected HTTP errors %s" % rec.unexpected_http()[:2])

        # ------------------------------------------------------------ 2b. templates view (100) still available
        rec.clear()
        page.goto(BASE + "/dielines?view=templates", wait_until="networkidle")
        check(page.eval_on_selector_all("#structGrid .struct-card", "els => els.length") == 100, "templates view renders 100 ready-size templates")
        check(page.eval_on_selector_all("#structGrid .tpl-card", "els => els.length") == 100, "templates view cards are template cards")
        load_lazy_thumbs(page)
        tthumbs = page.eval_on_selector_all("img.thumb-img", "els => els.map(e => e.getAttribute('src'))")
        check(len(tthumbs) == 100 and all(t["src"] == "/thumb/p/%s.svg" % pp["slug"] for t, pp in zip([{"src": s} for s in tthumbs], cp.PRESETS)), "templates view uses per-preset thumbnails")
        shot(page, "05-templates-view-100-top.png")
        page.fill("#catalogSearch", "window")
        page.wait_for_timeout(200)
        check(visible_cards(page) >= 20, "templates view search 'window' works (%d)" % visible_cards(page))
        page.fill("#catalogSearch", "")
        check(not rec.unexpected_console(), "templates view: zero console errors %s" % rec.unexpected_console()[:2])
        check(not rec.page_errors, "templates view: zero page errors %s" % rec.page_errors[:2])

        # ------------------------------------------------------------ 3. structure → generator preload + legacy URLs
        rec.clear()
        page.goto(BASE + "/dielines", wait_until="networkidle")
        page.click('a[href="/dieline/burger-clamshell"]')
        page.wait_for_load_state("networkidle")
        wait_dieline(page)
        check("/dieline/burger-clamshell" in page.url, "clicking a structure card opens /dieline/<slug>: %s" % page.url)
        check("Burger Clamshell" in page.inner_text("h1"), "generator h1 shows the structure name")
        check(page.input_value("#inputL") == "120" and page.input_value("#inputW") == "110" and page.input_value("#inputH") == "40", "generator pre-loads the structure default size (120×110×40)")
        check(page.eval_on_selector("#dielineSvg svg", "el => el.querySelectorAll('[data-layer]').length") >= 4, "pre-loaded 2D dieline renders")
        shot(page, "06-structure-generator-2d.png")
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(500)
        ci = canvas_info(page)
        check(ci["opaque"] > 15 and ci["colors"] > 6, "structure 3D preview renders: %s" % {k: ci[k] for k in ("opaque", "colors")})
        shot(page, "07-structure-generator-3d.png")

        # legacy SEO /template/<slug> URL still opens the pre-loaded generator
        page.goto(BASE + "/template/mailer-window-220", wait_until="networkidle")
        wait_dieline(page)
        check("/template/mailer-window-220" in page.url, "legacy /template/<slug> URL still works: %s" % page.url)
        check("Mailer Box with Window" in page.inner_text("h1"), "legacy template page h1 shows template title")
        check(page.input_value("#optWindowStyle") == "rect", "legacy template page pre-loads its window option")
        # alias /dieline/<preset-slug> still works
        page.goto(BASE + "/dieline/soap-sleeve-window-110", wait_until="networkidle")
        wait_dieline(page)
        check(page.input_value("#optWindowStyle") == "oval", "alias /dieline/<preset-slug> still pre-loads the preset")
        check(not rec.unexpected_console(), "generator pages: zero console errors %s" % rec.unexpected_console()[:2])
        check(not rec.page_errors, "generator pages: zero page errors %s" % rec.page_errors[:2])

        # ------------------------------------------------------------ 4. all 83 new structures (Wave 1 + Wave 2 + Wave 3) 2D + 3D 0/50/100
        rec.clear()
        for slug in NEW_83:
            folder = "wave1-28" if slug in WAVE1_28 else ("wave2-30" if slug in WAVE2_30 else "wave3-25")
            page.goto(BASE + "/dieline/" + slug, wait_until="networkidle")
            wait_dieline(page)
            shot(page, "%s/%s-2d.png" % (folder, slug))
            page.click('.stage-tab[data-view="3d"]')
            page.wait_for_timeout(380)
            bboxes = {}
            for v in (0, 50, 100):
                page.evaluate("""(v) => { const s = document.getElementById('foldSlider'); s.value = String(v); s.dispatchEvent(new Event('input', {bubbles: true})); }""", v)
                page.wait_for_timeout(380)
                ci = canvas_info(page)
                bboxes[v] = ci["bbox"]
                check(ci["opaque"] > 15 and ci["colors"] > 6, "%s 3D %d%% renders (%s)" % (slug, v, {k: ci[k] for k in ("opaque", "colors")}))
                shot(page, "%s/%s-3d-%03d.png" % (folder, slug, v))
            check(bboxes[0] != bboxes[100] and bboxes[50] != bboxes[100], "%s 3D fold animates 0%% → 50%% → 100%%" % slug)
            check(not rec.unexpected_console(), "%s: zero console errors %s" % (slug, rec.unexpected_console()[:2]))
            check(not rec.page_errors, "%s: zero page errors %s" % (slug, rec.page_errors[:2]))
        ctx.close()

        # ------------------------------------------------------------ 5. unpaid 402 on every new structure
        for slug in NEW_83:
            m = g.STRUCTURES[slug]
            qs = "L=%s&W=%s&H=%s&board=%s&bleed=3" % (m["default"]["L"], m["default"]["W"], m["default"]["H"], m["board"])
            for fmt in ("svg", "pdf", "ai", "dxf"):
                try:
                    urllib.request.urlopen(BASE + "/api/export/%s/%s?%s" % (slug, fmt, qs), timeout=10)
                    code = 200
                except urllib.error.HTTPError as e:
                    code = e.code
                check(code == 402, "unpaid %s/%s → 402 (got %s)" % (slug, fmt, code))

        # ------------------------------------------------------------ 6. mobile 390×844
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mp = mctx.new_page()
        mrec = Recorder(mp)
        mp.goto(BASE + "/dielines", wait_until="networkidle")
        mp.wait_for_timeout(400)
        no_overflow(mp, "catalog mobile 390")
        check(mp.eval_on_selector_all("#structGrid .struct-card", "els => els.length") == 100, "mobile catalog renders 100 structure cards")
        shot(mp, "08-catalog-mobile-390-top.png")
        mp.fill("#catalogSearch", "clamshell")
        mp.wait_for_timeout(200)
        check(visible_cards(mp) == 2, "mobile search works (clamshell: %d)" % visible_cards(mp))
        shot(mp, "09-catalog-mobile-390-search.png")
        mp.fill("#catalogSearch", "")
        mp.click('.cat-tab[data-cat="food"]')
        mp.wait_for_timeout(200)
        check(visible_cards(mp) == struct_counts["food"], "mobile category filter works (%d)" % visible_cards(mp))
        shot(mp, "10-catalog-mobile-390-food.png", full=False)
        mp.click('a[href="/dieline/burger-clamshell"]')
        mp.wait_for_load_state("networkidle")
        wait_dieline(mp)
        no_overflow(mp, "structure mobile 390")
        shot(mp, "11-structure-mobile-390-clamshell.png")
        check(not mrec.unexpected_console(), "mobile: zero console errors %s" % mrec.unexpected_console()[:2])
        check(not mrec.page_errors, "mobile: zero page errors %s" % mrec.page_errors[:2])
        mctx.close()

        browser.close()

    server.shutdown()
    print("\n== e2e_catalog: %d passed, %d failed ==" % (len(PASSES), len(FAILURES)))
    for f in FAILURES:
        print("  FAILED:", f)
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(run())
