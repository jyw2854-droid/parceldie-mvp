"""Playwright E2E + visual QA for the generator's visual 3D-thumbnail structure picker (2026-12-24).

Local run (Flask on a throw-away DB, port 5193):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/e2e_structure_picker.py

Live check (after pushing to origin/main and waiting for Render):
  LD_LIBRARY_PATH=... python3 tests/e2e_structure_picker.py --live https://parceldie.com

Screenshots go to downloads/parceldie-visual-picker-2026-12-24/.
"""
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-visual-picker-2026-12-24")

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
        # 402 export-gate noise and Paddle.js third-party CSP blocks (pre-existing live Paddle wiring) are not ours.
        out = []
        for e in self.console_errors:
            if "402" in e:
                continue
            if "Content Security Policy" in e and ("cdn.paddle.com" in e or "profitwell.com" in e):
                continue
            out.append(e)
        return out

    def unexpected_http(self):
        return [r for r in self.bad_responses if not (r.startswith("402") and "/api/export/" in r)]

    def unexpected_failed(self):
        # ERR_ABORTED: browser cancels pending lazy images on filter/navigation — normal.
        # Paddle.js third-party CSP blocks (paddle.css / profitwell.js) are pre-existing live Paddle wiring.
        return [r for r in self.failed_requests
                if "net::ERR_ABORTED" not in r and "cdn.paddle.com" not in r and "profitwell.com" not in r]


def shot(page, name, full=False):
    path = os.path.join(OUT_DIR, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    page.screenshot(path=path, full_page=full)
    print("  saved", path)
    return path


def no_overflow(page, label):
    w = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
    check(w["sw"] <= w["cw"] + 1, "%s: no horizontal overflow (%s)" % (label, w))


def wait_dieline(page):
    page.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }",
        timeout=15000 if "127.0.0.1" in page.url else 45000)
    page.wait_for_timeout(150)


def visible_cards(page, sel="#structurePickerGrid .sp-card:not([hidden])"):
    return page.eval_on_selector_all(sel, "els => els.map(e => e.dataset.slug)")


def wait_visible_thumbs(page, n=6, timeout=30000):
    page.wait_for_function(
        """(n) => {
            const imgs = Array.from(document.querySelectorAll('#structurePickerGrid .sp-card:not([hidden]) img'));
            return imgs.slice(0, n).every(i => i.complete && i.naturalWidth > 0);
        }""", arg=n, timeout=timeout)


def visible_thumb_stats(page, n=8):
    return page.evaluate(
        """(n) => Array.from(document.querySelectorAll('#structurePickerGrid .sp-card:not([hidden]) img')).slice(0, n).map(i => {
            const r = i.getBoundingClientRect();
            return {src: i.getAttribute('src'), nw: i.naturalWidth, nh: i.naturalHeight, w: Math.round(r.width), h: Math.round(r.height), loading: i.getAttribute('loading')};
        })""", n)


def open_picker(page):
    page.click("#structurePickerBtn")
    page.wait_for_function("() => { const d = document.getElementById('structurePicker'); return d && d.open; }", timeout=5000)
    page.wait_for_timeout(250)


def dialog_state(page):
    return page.evaluate("""() => {
        const d = document.getElementById('structurePicker');
        const b = document.getElementById('structurePickerBtn');
        const body = document.getElementById('structurePickerBody');
        const r = d.getBoundingClientRect();
        const cs = getComputedStyle(d);
        return {
            open: d.open, expanded: b.getAttribute('aria-expanded'),
            x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height),
            display: cs.display,
            bodyScrollW: body.scrollWidth, bodyClientW: body.clientWidth,
            dlgScrollW: d.scrollWidth, dlgClientW: d.clientWidth,
            activeId: document.activeElement ? document.activeElement.id : '',
            activeTag: document.activeElement ? document.activeElement.tagName : ''
        };
    }""")


def active_slug_in_view(page):
    return page.evaluate("""() => {
        const a = document.querySelector('#structurePickerGrid .sp-card.is-active');
        if (!a) return null;
        const r = a.getBoundingClientRect();
        const b = document.getElementById('structurePickerBody').getBoundingClientRect();
        return {slug: a.dataset.slug, inView: r.top >= b.top - 1 && r.bottom <= b.bottom + 1};
    }""")


def run_local():
    global PORT, BASE
    PORT = 5193
    BASE = "http://127.0.0.1:%d" % PORT
    _TMP = tempfile.mkdtemp(prefix="parceldie-picker-e2e-")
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

        # ---------------------------------------------------------------- 1. desktop 1280×800
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        rec = Recorder(page)
        page.goto(BASE + "/dieline/vinyl-lp-mailer", wait_until="networkidle")
        wait_dieline(page)
        page.wait_for_timeout(350)

        check(page.is_visible("#structurePickerBtn"), "desktop: visual structure trigger visible")
        trig = page.evaluate("""() => {
            const b = document.getElementById('structurePickerBtn');
            const r = b.getBoundingClientRect();
            const img = document.getElementById('structureTriggerThumb');
            const sel = document.getElementById('structureSelect');
            const sr = sel.getBoundingClientRect();
            return {w: Math.round(r.width), h: Math.round(r.height), name: document.getElementById('structureTriggerName').textContent.trim(),
                    sub: b.querySelector('.struct-trigger-sub').textContent.trim(),
                    thumbSrc: img.getAttribute('src'), thumbOk: img.complete && img.naturalWidth > 0,
                    thumbW: Math.round(img.getBoundingClientRect().width), thumbH: Math.round(img.getBoundingClientRect().height),
                    chev: b.querySelector('.struct-trigger-chev').textContent.trim(),
                    selW: Math.round(sr.width), selH: Math.round(sr.height), selVal: sel.value, selOpts: sel.options.length};
        }""")
        check(trig["name"] == "Vinyl LP Mailer", "desktop: trigger shows current box name (%s)" % trig["name"])
        check("E-Commerce Mailers" in trig["sub"] and "Wrap mailer" in trig["sub"], "desktop: trigger shows code + category (%s)" % trig["sub"])
        check(trig["thumbSrc"] == "/thumb3d/vinyl-lp-mailer.svg" and trig["thumbOk"], "desktop: trigger shows crisp /thumb3d/<slug>.svg thumbnail (%s ok=%s)" % (trig["thumbSrc"], trig["thumbOk"]))
        check(trig["thumbW"] >= 50 and trig["thumbH"] >= 36, "desktop: trigger thumbnail rendered %dx%d px" % (trig["thumbW"], trig["thumbH"]))
        check(trig["chev"] == "▾", "desktop: trigger has chevron")
        check(trig["h"] >= 44, "desktop: trigger height %dpx >= 44px touch target" % trig["h"])
        check(trig["selW"] <= 2 and trig["selH"] <= 2 and trig["selOpts"] == 101 and trig["selVal"] == "vinyl-lp-mailer",
              "desktop: native select is hidden (sr-only %dx%d) but kept synced (%d options, value %s)" % (trig["selW"], trig["selH"], trig["selOpts"], trig["selVal"]))
        no_overflow(page, "desktop generator")
        shot(page, "01-desktop-sidebar-trigger.png")

        # open picker
        open_picker(page)
        st = dialog_state(page)
        check(st["open"] and st["expanded"] == "true", "desktop: picker opens as modal dialog (aria-expanded=true)")
        check(st["w"] >= 900 and st["h"] >= 600, "desktop: dialog sized %dx%d px" % (st["w"], st["h"]))
        check(st["x"] >= 0 and st["x"] + st["w"] <= 1280 and st["y"] >= 0 and st["y"] + st["h"] <= 800, "desktop: dialog fits viewport (%d,%d %dx%d)" % (st["x"], st["y"], st["w"], st["h"]))
        check(st["activeId"] == "structurePickerSearch", "desktop: focus lands in live search input (%s)" % st["activeId"])
        check(st["bodyScrollW"] <= st["bodyClientW"] + 1, "desktop: dialog body has no horizontal overflow")
        check(page.eval_on_selector_all("#structurePickerGrid .sp-card", "els => els.length") == 101, "desktop: 101 structure cards rendered")

        vis = visible_cards(page)
        check(len(vis) == 101, "desktop: all 101 cards visible before filtering (%d)" % len(vis))
        act = active_slug_in_view(page)
        check(act and act["slug"] == "vinyl-lp-mailer" and act["inView"], "desktop: active card highlighted and scrolled into view (%s)" % act)
        check(page.eval_on_selector(".sp-card.is-active", "el => el.getAttribute('aria-current')") == "page", "desktop: active card has aria-current=page")
        check(page.eval_on_selector_all("#structurePickerGrid .sp-card img", "els => els.every(e => e.getAttribute('loading') === 'lazy' && e.getAttribute('src').startsWith('/thumb3d/'))"), "desktop: every picker card lazy-loads /thumb3d/<slug>.svg")
        wait_visible_thumbs(page, 8)
        ts = visible_thumb_stats(page, 8)
        check(all(s["nw"] > 0 for s in ts), "desktop: visible picker thumbnails loaded (naturalWidth > 0)")
        check(all(s["w"] >= 150 and s["h"] >= 110 for s in ts), "desktop: picker thumbnails crisp/large (min %dx%d px)" % (min(s["w"] for s in ts), min(s["h"] for s in ts)))
        shot(page, "02-desktop-picker-open.png")

        # live search
        page.fill("#structurePickerSearch", "mailer")
        page.wait_for_timeout(250)
        vis = visible_cards(page)
        hay_ok = page.eval_on_selector_all("#structurePickerGrid .sp-card:not([hidden])", "els => els.every(e => e.dataset.search.includes('mailer'))")
        check(len(vis) >= 5 and hay_ok, "desktop: search 'mailer' filters live (%d results, all match)" % len(vis))
        check("vinyl-lp-mailer" in vis, "desktop: search 'mailer' keeps current Vinyl LP Mailer")
        cnt = page.inner_text("#structurePickerCount")
        check(cnt == "Showing %d of 101 structures for “mailer”" % len(vis), "desktop: live count text updates (%s)" % cnt)
        wait_visible_thumbs(page, 4)
        ts = visible_thumb_stats(page, 4)
        check(all(s["nw"] > 0 and s["w"] >= 150 for s in ts), "desktop: filtered result thumbnails load sharply")
        shot(page, "04-desktop-picker-search-mailer.png")

        page.fill("#structurePickerSearch", "zzzz")
        page.wait_for_timeout(200)
        check(len(visible_cards(page)) == 0 and page.is_visible("#structurePickerEmpty"), "desktop: no-match search shows empty state")
        page.fill("#structurePickerSearch", "")
        page.wait_for_timeout(200)
        check(len(visible_cards(page)) == 101, "desktop: clearing search restores all 101 cards")

        # category filter
        page.click('.sp-tab[data-cat="food"]')
        page.wait_for_timeout(250)
        vis = visible_cards(page)
        check(len(vis) == struct_counts["food"] and set(vis) == set(food_slugs), "desktop: category tab 'Food & Bakery' filters to %d structures (%d)" % (struct_counts["food"], len(vis)))
        check(page.eval_on_selector('.sp-tab[data-cat="food"]', "el => el.classList.contains('is-active') && el.getAttribute('aria-pressed') === 'true'"), "desktop: active category tab highlighted + aria-pressed")
        check(page.eval_on_selector('.sp-tab[data-cat="all"]', "el => !el.classList.contains('is-active') && el.getAttribute('aria-pressed') === 'false'"), "desktop: All tab deactivated")
        wait_visible_thumbs(page, 4)
        shot(page, "05-desktop-picker-category-food.png")

        # search inside category
        page.fill("#structurePickerSearch", "pizza")
        page.wait_for_timeout(250)
        vis2 = visible_cards(page)

        def _blob(slug):
            m = g.STRUCTURES[slug]
            return " ".join([m["name"], slug.replace("-", " "), m["code"], m["sub"], m["blurb"], m["uses"]]).lower()

        check(1 <= len(vis2) < struct_counts["food"] and all("pizza" in _blob(s) for s in vis2), "desktop: search 'pizza' inside category narrows (%s)" % vis2)
        check(all(s in food_slugs for s in vis2), "desktop: category + search combine correctly")

        # FEFCO code search + click another structure
        page.click('.sp-tab[data-cat="all"]')
        page.fill("#structurePickerSearch", "fefco 0201")
        page.wait_for_timeout(250)
        vis3 = visible_cards(page)
        check("rsc-shipping-box" in vis3, "desktop: FEFCO code search finds RSC 0201 (%s)" % vis3)
        page.fill("#structurePickerSearch", "mailer-box")
        page.wait_for_timeout(250)
        vis4 = visible_cards(page)
        check("mailer-box" in vis4, "desktop: search by slug 'mailer-box' finds Mailer Box (%s)" % vis4)
        page.click('#structurePickerGrid .sp-card[data-slug="mailer-box"]')
        page.wait_for_url("**/dieline/mailer-box", timeout=8000)
        wait_dieline(page)
        page.wait_for_timeout(250)
        check("/dieline/mailer-box" in page.url, "desktop: clicking a card navigates to /dieline/mailer-box")
        check(page.inner_text("#structureTriggerName").strip() == "Mailer Box", "desktop: trigger updates to new structure after navigation")
        check(page.get_attribute("#structureTriggerThumb", "src") == "/thumb3d/mailer-box.svg", "desktop: trigger thumbnail updates to new slug")
        no_overflow(page, "desktop generator after switch")

        # Escape closes + focus returns
        open_picker(page)
        page.wait_for_timeout(200)
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.getElementById('structurePicker').open", timeout=4000)
        page.wait_for_timeout(150)
        st = dialog_state(page)
        check(not st["open"] and st["expanded"] == "false", "desktop: Escape closes the picker (aria-expanded=false)")
        check(st["activeId"] == "structurePickerBtn", "desktop: focus returns to trigger after Escape (%s)" % st["activeId"])

        # Escape clears non-empty search first
        open_picker(page)
        page.fill("#structurePickerSearch", "window")
        page.wait_for_timeout(150)
        page.keyboard.press("Escape")
        page.wait_for_timeout(200)
        check(page.evaluate("() => document.getElementById('structurePicker').open"), "desktop: Escape in non-empty search clears the query first")
        check(page.input_value("#structurePickerSearch") == "", "desktop: search box cleared by Escape")
        page.keyboard.press("Escape")
        page.wait_for_function("() => !document.getElementById('structurePicker').open", timeout=4000)
        page.wait_for_timeout(150)
        check(dialog_state(page)["activeId"] == "structurePickerBtn", "desktop: second Escape closes and returns focus")

        # backdrop click closes + focus returns
        open_picker(page)
        page.mouse.click(6, 6)
        page.wait_for_function("() => !document.getElementById('structurePicker').open", timeout=4000)
        page.wait_for_timeout(150)
        st = dialog_state(page)
        check(not st["open"] and st["expanded"] == "false", "desktop: backdrop click closes the picker")
        check(st["activeId"] == "structurePickerBtn", "desktop: focus returns to trigger after backdrop close (%s)" % st["activeId"])

        # close button closes
        open_picker(page)
        page.click("#structurePickerClose")
        page.wait_for_function("() => !document.getElementById('structurePicker').open", timeout=4000)
        page.wait_for_timeout(150)
        check(dialog_state(page)["activeId"] == "structurePickerBtn", "desktop: close button closes and returns focus")

        # scroll lock released
        check(page.evaluate("() => !document.documentElement.classList.contains('sp-open')"), "desktop: page scroll lock released after close")

        check(not rec.unexpected_console(), "desktop: zero console errors %s" % rec.unexpected_console()[:2])
        check(not rec.page_errors, "desktop: zero page errors %s" % rec.page_errors[:2])
        check(not rec.unexpected_failed(), "desktop: zero failed requests %s" % rec.unexpected_failed()[:2])
        check(not rec.unexpected_http(), "desktop: zero unexpected HTTP errors %s" % rec.unexpected_http()[:2])
        ctx.close()

        # ---------------------------------------------------------------- 2. mobile 390×844
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mp = mctx.new_page()
        mrec = Recorder(mp)
        mp.goto(BASE + "/dieline/vinyl-lp-mailer", wait_until="networkidle")
        wait_dieline(mp)
        mp.wait_for_timeout(400)
        no_overflow(mp, "mobile 390 generator")
        mtrig = mp.evaluate("""() => {
            const b = document.getElementById('structurePickerBtn'); const r = b.getBoundingClientRect();
            const img = document.getElementById('structureTriggerThumb');
            return {w: Math.round(r.width), h: Math.round(r.height), thumbOk: img.complete && img.naturalWidth > 0,
                    name: document.getElementById('structureTriggerName').textContent.trim(),
                    sub: b.querySelector('.struct-trigger-sub').textContent.trim()};
        }""")
        check(mp.is_visible("#structurePickerBtn") and mtrig["h"] >= 44, "mobile: trigger visible, %dpx tall (>= 44px touch)" % mtrig["h"])
        check(mtrig["thumbOk"] and mtrig["name"] == "Vinyl LP Mailer" and "E-Commerce Mailers" in mtrig["sub"], "mobile: trigger shows 3D thumb + name + category (%s | %s)" % (mtrig["name"], mtrig["sub"]))
        check(mtrig["w"] >= 300, "mobile: trigger spans sidebar width (%dpx)" % mtrig["w"])
        shot(mp, "06-mobile-390-sidebar-trigger.png")

        mp.click("#structurePickerBtn")
        mp.wait_for_function("() => { const d = document.getElementById('structurePicker'); return d && d.open; }", timeout=5000)
        mp.wait_for_timeout(300)
        st = dialog_state(mp)
        check(st["open"] and st["expanded"] == "true", "mobile: picker opens as modal")
        check(st["w"] >= 388 and st["h"] >= 840, "mobile: full-width sheet %dx%d px" % (st["w"], st["h"]))
        check(st["x"] == 0 and st["y"] == 0, "mobile: sheet anchored at 0,0 (%d,%d)" % (st["x"], st["y"]))
        cols = mp.evaluate("() => getComputedStyle(document.getElementById('structurePickerGrid')).gridTemplateColumns.split(' ').length")
        check(cols == 2, "mobile: 2-column thumbnail grid (%d)" % cols)
        no_overflow(mp, "mobile 390 picker open")
        check(st["dlgScrollW"] <= st["dlgClientW"] + 1 and st["bodyScrollW"] <= st["bodyClientW"] + 1, "mobile: dialog + body have zero horizontal overflow (%s)" % st)
        card_box = mp.eval_on_selector("#structurePickerGrid .sp-card:not([hidden])", "el => { const r = el.getBoundingClientRect(); return {w: Math.round(r.width), h: Math.round(r.height)}; }")
        tab_heights = mp.eval_on_selector_all(".sp-tab", "els => els.map(e => Math.round(e.getBoundingClientRect().height))")
        close_h = mp.eval_on_selector("#structurePickerClose", "el => Math.round(el.getBoundingClientRect().height)")
        check(card_box["h"] >= 44, "mobile: card touch target %dx%d px (>= 44px)" % (card_box["w"], card_box["h"]))
        check(min(tab_heights) >= 44, "mobile: category tabs >= 44px touch (min %d)" % min(tab_heights))
        check(close_h >= 44, "mobile: close button >= 44px (%d)" % close_h)
        wait_visible_thumbs(mp, 6)
        mts = visible_thumb_stats(mp, 6)
        check(all(s["nw"] > 0 for s in mts), "mobile: visible thumbnails loaded")
        check(all(s["w"] >= 140 and s["h"] >= 105 for s in mts), "mobile: 2-up thumbnails crisp/large (min %dx%d px)" % (min(s["w"] for s in mts), min(s["h"] for s in mts)))
        shot(mp, "03-mobile-390-picker-open.png")

        mp.fill("#structurePickerSearch", "mailer")
        mp.wait_for_timeout(300)
        mvis = visible_cards(mp)
        check(len(mvis) >= 5 and "vinyl-lp-mailer" in mvis, "mobile: search 'mailer' filters live (%d results)" % len(mvis))
        no_overflow(mp, "mobile 390 picker search")
        wait_visible_thumbs(mp, 4)
        shot(mp, "07-mobile-390-picker-search-mailer.png")

        mp.fill("#structurePickerSearch", "")
        mp.wait_for_timeout(200)
        mp.click('.sp-tab[data-cat="food"]')
        mp.wait_for_timeout(250)
        mvis = visible_cards(mp)
        check(len(mvis) == struct_counts["food"] and set(mvis) == set(food_slugs), "mobile: category filter 'Food & Bakery' → %d structures (%d)" % (struct_counts["food"], len(mvis)))
        no_overflow(mp, "mobile 390 picker category")
        shot(mp, "08-mobile-390-picker-category-food.png")

        # tap a card → navigates
        mp.click('#structurePickerGrid .sp-card[data-slug="burger-clamshell"]')
        mp.wait_for_url("**/dieline/burger-clamshell", timeout=8000)
        wait_dieline(mp)
        mp.wait_for_timeout(250)
        check("/dieline/burger-clamshell" in mp.url, "mobile: tapping a card opens its generator")
        check(mp.inner_text("#structureTriggerName").strip() == "Burger Clamshell", "mobile: trigger updates after navigation")
        no_overflow(mp, "mobile 390 generator after switch")

        # close button on mobile + focus return
        mp.click("#structurePickerBtn")
        mp.wait_for_function("() => document.getElementById('structurePicker').open", timeout=4000)
        mp.wait_for_timeout(200)
        mp.click("#structurePickerClose")
        mp.wait_for_function("() => !document.getElementById('structurePicker').open", timeout=4000)
        mp.wait_for_timeout(150)
        check(dialog_state(mp)["activeId"] == "structurePickerBtn", "mobile: close button returns focus to trigger")

        # legacy hidden <select id="structureSelect"> still navigates (keeps tests/e2e.py mobile flow green)
        mp.select_option("#structureSelect", "pillow-box")
        mp.wait_for_url("**/dieline/pillow-box", timeout=8000)
        wait_dieline(mp)
        mp.wait_for_timeout(200)
        check("/dieline/pillow-box" in mp.url, "mobile: hidden synced #structureSelect still navigates (legacy select_option)")
        check(mp.inner_text("#structureTriggerName").strip().startswith("Pillow"), "mobile: trigger shows Pillow Box after select_option (%s)" % mp.inner_text("#structureTriggerName").strip())

        check(not mrec.unexpected_console(), "mobile: zero console errors %s" % mrec.unexpected_console()[:2])
        check(not mrec.page_errors, "mobile: zero page errors %s" % mrec.page_errors[:2])
        check(not mrec.unexpected_failed(), "mobile: zero failed requests %s" % mrec.unexpected_failed()[:2])
        check(not mrec.unexpected_http(), "mobile: zero unexpected HTTP errors %s" % mrec.unexpected_http()[:2])
        mctx.close()

        browser.close()
    server.shutdown()


def run_live(base):
    os.makedirs(OUT_DIR, exist_ok=True)
    from dieline import geometry as g
    food_count = sum(1 for sl in g.STRUCTURE_ORDER if g.STRUCTURES[sl]["category"] == "food")
    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport={"width": 1280, "height": 800})
        page = ctx.new_page()
        rec = Recorder(page)
        page.goto(base + "/dieline/vinyl-lp-mailer", wait_until="networkidle", timeout=90000)
        wait_dieline(page)
        page.wait_for_timeout(400)
        check(page.is_visible("#structurePickerBtn"), "live: visual structure trigger visible")
        check(page.get_attribute("#structureTriggerThumb", "src") == "/thumb3d/vinyl-lp-mailer.svg", "live: trigger shows 3D thumb for current structure")
        page.wait_for_function("() => { const i = document.getElementById('structureTriggerThumb'); return i && i.complete && i.naturalWidth > 0; }", timeout=30000)
        check(True, "live: trigger 3D thumb loaded")
        shot(page, "09-live-desktop-sidebar-trigger.png")
        open_picker(page)
        check(page.eval_on_selector_all("#structurePickerGrid .sp-card", "els => els.length") == 101, "live: 101 picker cards")
        wait_visible_thumbs(page, 6, timeout=40000)
        ts = visible_thumb_stats(page, 6)
        check(all(s["nw"] > 0 for s in ts), "live: picker 3D thumbnails load")
        shot(page, "10-live-desktop-picker-open.png")
        page.fill("#structurePickerSearch", "mailer")
        page.wait_for_timeout(300)
        vis = visible_cards(page)
        check(len(vis) >= 5 and "vinyl-lp-mailer" in vis, "live: search 'mailer' filters (%d)" % len(vis))
        page.fill("#structurePickerSearch", "")
        page.wait_for_timeout(200)
        page.click('.sp-tab[data-cat="food"]')
        page.wait_for_timeout(300)
        vis = visible_cards(page)
        check(len(vis) == food_count and "burger-clamshell" in vis, "live: food category filters (%d)" % len(vis))
        page.click('#structurePickerGrid .sp-card[data-slug="burger-clamshell"]')
        page.wait_for_url("**/dieline/burger-clamshell", timeout=60000)
        wait_dieline(page)
        check("/dieline/burger-clamshell" in page.url, "live: card click navigates to /dieline/burger-clamshell")
        check(not rec.unexpected_console(), "live: zero console errors %s" % rec.unexpected_console()[:2])
        check(not rec.page_errors, "live: zero page errors %s" % rec.page_errors[:2])
        check(not rec.unexpected_failed(), "live: zero failed requests %s" % rec.unexpected_failed()[:2])
        check(not rec.unexpected_http(), "live: zero unexpected HTTP errors %s" % rec.unexpected_http()[:2])
        ctx.close()

        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mp = mctx.new_page()
        mrec = Recorder(mp)
        mp.goto(base + "/dieline/vinyl-lp-mailer", wait_until="networkidle", timeout=90000)
        wait_dieline(mp)
        mp.wait_for_timeout(400)
        no_overflow(mp, "live mobile generator")
        mp.click("#structurePickerBtn")
        mp.wait_for_function("() => document.getElementById('structurePicker').open", timeout=5000)
        mp.wait_for_timeout(400)
        no_overflow(mp, "live mobile picker open")
        cols = mp.evaluate("() => getComputedStyle(document.getElementById('structurePickerGrid')).gridTemplateColumns.split(' ').length")
        check(cols == 2, "live mobile: 2-column grid (%d)" % cols)
        wait_visible_thumbs(mp, 4, timeout=40000)
        shot(mp, "11-live-mobile-390-picker-open.png")
        mp.fill("#structurePickerSearch", "mailer")
        mp.wait_for_timeout(300)
        mvis = visible_cards(mp)
        check(len(mvis) >= 5, "live mobile: search filters (%d)" % len(mvis))
        check(not mrec.unexpected_console(), "live mobile: zero console errors %s" % mrec.unexpected_console()[:2])
        check(not mrec.page_errors, "live mobile: zero page errors %s" % mrec.page_errors[:2])
        mctx.close()
        browser.close()


def main():
    live = None
    if "--live" in sys.argv:
        live = sys.argv[sys.argv.index("--live") + 1]
    if live:
        run_live(live.rstrip("/"))
    else:
        run_local()
    print("\n== e2e_structure_picker: %d passed, %d failed ==" % (len(PASSES), len(FAILURES)))
    for f in FAILURES:
        print("  FAILED:", f)
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    sys.exit(main())
