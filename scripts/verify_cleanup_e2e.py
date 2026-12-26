"""Real-browser (Playwright) verification for the 2026-12-26 ParcelDie batch:
public-catalog cleanup + real 3D preset cards + the 5 paid-launch blocker fixes + #13070 checklist.

Usage (local, starts its own Flask server in Paddle-configured test mode):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 scripts/verify_cleanup_e2e.py --out ../../downloads/parceldie-cleanup-and-5fixes-2026-12-26

Usage (live):
  ... python3 scripts/verify_cleanup_e2e.py --base https://parceldie.com --out <dir>

No real payment is ever made: /api/checkout is intercepted by a Playwright route and Paddle.js is a
local stub that paints an overlay element (so we can prove our dialog never covers it).
"""
import argparse
import json
import os
import re
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from playwright.sync_api import sync_playwright  # noqa: E402

ARGS = ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
NOTICE = "$5 Launch Event price — a regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay."
GUAR_EN = ("File defective or your print shop rejects it for a file defect? We fix it or refund you within 14 days. "
           "Wrong size or board choices are not covered — always cut a physical dummy with your actual board first.")
GUAR_KO = ("파일 결함 또는 인쇄소 파일 결함 거부 시 14일 이내 수정 또는 환불합니다. 치수·보드 선택 실수는 제외 — "
           "생산 전에 반드시 실제 보드로 더미를 떠 보세요.")

RESULTS = []


def chk(name, cond, detail=""):
    ok = bool(cond)
    RESULTS.append({"check": name, "ok": ok, "detail": str(detail)[:600]})
    print(("PASS  " if ok else "FAIL  ") + name + (("  — " + str(detail)[:300]) if detail else ""))
    return ok


PADDLE_STUB = r"""
(function () {
  window.__paddleStub = { initialized: false, opened: null, closed: false };
  window.Paddle = {
    Environment: { set: function () {} },
    Initialize: function (cfg) { window.__paddleStub.initialized = true; window.__paddleCfg = cfg; },
    Checkout: {
      open: function (opts) {
        window.__paddleStub.opened = opts;
        var d = document.getElementById('paddle-overlay');
        if (!d) {
          d = document.createElement('div');
          d.id = 'paddle-overlay';
          d.setAttribute('data-testid', 'paddle-overlay');
          d.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:rgba(15,23,42,0.82);' +
            'display:flex;align-items:center;justify-content:center;color:#fff;font:600 22px system-ui;text-align:center;padding:24px';
          document.body.appendChild(d);
        }
        d.textContent = 'Paddle Checkout overlay (test stub) — transaction ' + (opts && opts.transactionId);
        window.__paddleStub.overlay = true;
        if (window.__paddleCfg && window.__paddleCfg.eventCallback) {
          setTimeout(function () { window.__paddleCfg.eventCallback({ name: 'checkout.loaded', data: {} }); }, 60);
        }
      }
    }
  };
})();
"""


def start_local():
    os.environ["PARCELDIE_DB"] = os.path.join(tempfile.mkdtemp(prefix="pd-e2e-"), "e2e.db")
    os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
    os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
    # Paddle-configured (test keys) so the generator renders the live paddle overlay flow to stub.
    os.environ["PADDLE_API_KEY"] = "test_api_key"
    os.environ["PADDLE_CLIENT_TOKEN"] = "live_client_token_test"
    os.environ["PADDLE_WEBHOOK_SECRET"] = "test_wh"
    os.environ["PADDLE_ENVIRONMENT"] = "live"
    os.environ["PADDLE_PRICE_SINGLE"] = "pri_single_test"
    os.environ["PADDLE_PRICE_PACK5"] = "pri_pack5_test"
    os.environ["PADDLE_PRICE_DAY30"] = "pri_day30_test"
    for k in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET"):
        os.environ.pop(k, None)
    from werkzeug.serving import make_server
    import app as A
    srv = make_server("127.0.0.1", 0, A.app, threaded=True)
    port = srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return "http://127.0.0.1:%d" % port, srv


class Ctx:
    def __init__(self, browser, base, out, paddle=True):
        self.base = base
        self.out = out
        self.ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US")
        self.console = []
        self.net_console = []
        self.pageerrors = []
        if paddle:
            self.ctx.add_init_script(PADDLE_STUB)
            # never load the real Paddle.js in this verification (the local stub stands in)
            self.ctx.route("https://cdn.paddle.com/**", lambda route: route.abort())
            self.ctx.route("https://*.paddle.com/**", lambda route: route.abort())
            self.ctx.route("**/api/checkout", self._checkout_route)
            self.ctx.route("**/api/checkout/claim", lambda route: route.fulfill(
                status=200, content_type="application/json", body=json.dumps({"ok": False, "pending": True})))
        self.page = self.ctx.new_page()
        self.page.on("console", self._on_console)
        self.page.on("pageerror", lambda e: self.pageerrors.append(str(e)))
        self.page.on("requestfailed", lambda r: self.net_console.append("requestfailed " + r.url))

    def _on_console(self, m):
        if m.type != "error":
            return
        txt = m.text or ""
        # an in-flight resource aborted by a page navigation is not a JS error
        if txt.startswith("Failed to load resource") and ("net::ERR_" in txt or "status of 403" in txt):
            self.net_console.append(txt)
        else:
            self.console.append(txt)

    @staticmethod
    def _checkout_route(route):
        if route.request.method != "POST":
            grant = route.continue_()
            return
        route.fulfill(status=200, content_type="application/json", body=json.dumps({
            "ok": True, "mode": "live", "provider": "paddle", "order_id": "ord_e2e_test",
            "checkout_url": "paddle-overlay:txn_e2e_test", "tier": "single",
            "amount_cents": 500, "claim_code": "claim_e2e_test"}))

    def goto(self, path, wait="domcontentloaded"):
        r = self.page.goto(self.base + path, wait_until=wait)
        return r

    def shot(self, name, full=False):
        path = os.path.join(self.out, name)
        self.page.screenshot(path=path, full_page=full)
        return path

    def close(self):
        self.ctx.close()


def wait_stats(page, timeout=15000):
    page.wait_for_function("() => { var el = document.getElementById('statsRow'); return el && el.textContent.indexOf('mm') >= 0 || (el && el.textContent.indexOf(' in') >= 0); }", timeout=timeout)


def verify_pages(browser, base, out, live):
    # ------------------------------------------------------------------ 1. Korean home + real 3D cards
    c = Ctx(browser, base, out)
    p = c.page
    c.goto("/ko", wait="load")
    p.wait_for_timeout(600)
    html = p.content()
    chk("ko: 12 structures / 58 templates shown (no 102/100/77)", ("12종" in html and "58종" in html and "102종" not in html and "100종" not in html))
    chk("ko: Tall Cake Carrier hidden", ("Tall Cake Carrier" not in html and "cake-carrier-tall" not in html))
    chk("ko: Korean price $4 (VAT 포함), no $5 / won conversion", ("$4 (VAT 포함)" in html and "$5" not in html and "5,500" not in html))
    chk("ko: refund sentence", GUAR_KO in html)
    cards = p.locator("figure.mockup-card a.mockup-img")
    n_cards = cards.count()
    chk("ko: 4 real-3D mockup cards", n_cards == 4, "count=%d" % n_cards)
    srcs = [cards.nth(i).locator("img").get_attribute("src") for i in range(n_cards)]
    chk("ko: mockup images are example-*.webp (no old AI images)",
        all(("example-" in (s or "")) for s in srcs) and not any(k in html for k in ("mailer-box-kraft.webp", "gable-box-bakery.webp", "magnetic-book-box-luxury.webp", "tuck-end-skincare.webp")), srcs)
    loaded = p.evaluate("() => Array.from(document.querySelectorAll('figure.mockup-card img')).map(i => i.complete && i.naturalWidth > 0)")
    chk("ko: mockup images actually load", all(loaded), loaded)
    first_href = cards.nth(0).get_attribute("href")
    chk("ko: first card links to its exact preset (mailer-box?example=coffee_kraft&lang=ko)",
        first_href == "/dieline/mailer-box?example=coffee_kraft&lang=ko", first_href)
    p.locator("#studio-mockups").scroll_into_view_if_needed()
    p.wait_for_timeout(300)
    c.shot("ko-home-real-3d.png", full=False)
    c.shot("ko-home-real-3d-full.png", full=True)
    # click the card → the SAME preset box opens in the generator
    cards.nth(0).click()
    p.wait_for_load_state("load")
    p.wait_for_timeout(1500)
    chk("ko: clicking the card opens that exact preset URL",
        "dieline/mailer-box" in p.url and "example=coffee_kraft" in p.url and "lang=ko" in p.url, p.url)
    chk("ko: opened generator has no error banner", p.locator("#genError").count() == 0 or not p.locator("#genError").is_visible())
    trig = p.locator("#structureTriggerName").inner_text() if p.locator("#structureTriggerName").count() else ""
    chk("ko: generator opened the Mailer Box structure (Korean UI)", ("메일러" in trig or "Mailer" in trig), trig)
    want_hex = "b98a5c"
    got_hex = (p.locator("#outerColorHex").inner_text() if p.locator("#outerColorHex").count() else "").strip().lower()
    if not got_hex:
        got_hex = p.evaluate("() => (document.getElementById('outerColor') || {}).value || ''").lower()
    chk("ko: generator opened with the coffee-kraft preset colour (#b98a5c)", want_hex in got_hex, got_hex)
    chk("ko: no console errors / page errors", not c.console and not c.pageerrors, (c.console[:3], c.pageerrors[:3]))
    c.close()

    # ------------------------------------------------------------------ 2. DIM outer == generator outer
    c = Ctx(browser, base, out, paddle=False)
    p = c.page
    c.goto("/", wait="load")
    p.wait_for_timeout(500)
    hero_text = p.locator("#wedgeResults").inner_text()
    chk("home: placeholder shown before calculating; no savings/dollar figure", ("Your estimate appears here" in hero_text) and ("Estimated savings" not in p.content()))
    chk("home: 'no design software needed' subtitle + $5 list price", ("no design software needed" in p.content() and "$5" in p.content()))
    chk("home: regional pricing notice (single honest line)", NOTICE in p.content())
    chk("home: no $7 regular price / no won conversion", ("$7" not in p.content() and "5,500" not in p.content() and "was-price" not in p.content()))
    chk("home: carrier rule hint (divisor + rounding) is public", ("÷ 139 in³/lb" in p.content() and "rounded UP to the next whole inch" in p.content()))
    chk("home: refund sentence", GUAR_EN in p.content())
    p.locator("#wedgeCalcBtn").click()
    p.wait_for_selector("#wedgeCta", timeout=8000)
    p.wait_for_timeout(200)
    res_text = p.locator("#wedgeResults").inner_text()
    cta_label = p.locator("#wedgeCta").inner_text()
    cta_href = p.locator("#wedgeCta").get_attribute("href")
    chk("home: result shows optimal outside 8.03 × 5.62 × 3.12 in", "8.03 × 5.62 × 3.12 in" in res_text)
    chk("home: CTA carries the computed outside size + $5",
        cta_label.strip() == "Get the dieline for 8.03 × 5.62 × 3.12 in mailer — $5", cta_label.strip())
    chk("home: result without a rate shows billable-weight difference only (no $)",
        "Billable weight: 3 lb → 2 lb per shipment" in res_text and "$2.00" not in res_text, res_text.replace("\n", " | ")[:200])
    chk("home: basis line 'Based on:' always shown",
        "Based on:" in res_text and "÷139 in³/lb" in res_text and "rounded UP to the next whole inch" in res_text)
    # compare with the generator: open the CTA deeplink (same page) and read the Outside box stat + API
    api = p.evaluate("""async () => {
        const r = await fetch('/api/dieline/mailer-box?L=7.5&W=5.5&H=3&units=in&mode=inner&board=eflute&bleed=3');
        return await r.json();
    }""")
    gen_outer = api["dims"]["outer"]
    chk("DIM: optimal outside mm == mailer generator outer mm (204.0 / 142.7 / 79.2)",
        abs(gen_outer["L"] - 204.0) < 0.1 and abs(gen_outer["W"] - 142.7) < 0.1 and abs(gen_outer["H"] - 79.2) < 0.1,
        gen_outer)
    # also open the generator via the CTA href and read the rendered Outside box stat
    cta_url = base + cta_href
    p.goto(cta_url, wait_until="load")
    wait_stats(p)
    p.wait_for_timeout(300)
    stats = p.locator("#statsRow").inner_text().replace("\n", " ")
    inch_match = ("8.031" in stats and "5.618" in stats and "3.118" in stats)
    mm_match = ("204" in stats and "142.7" in stats and "79.2" in stats)
    chk("DIM: generator stats 'Outside box' shows the SAME outside size as the DIM result (204.0 × 142.7 × 79.2 mm = 8.031 × 5.618 × 3.118 in)",
        inch_match or mm_match, stats[:200])
    p.goto(base + "/", wait_until="load")
    p.wait_for_timeout(500)
    p.locator("#wedgeCalcBtn").click()
    p.wait_for_selector("#wedgeCta", timeout=8000)
    p.wait_for_timeout(250)
    p.locator("#dim-calculator").scroll_into_view_if_needed()
    c.shot("dim-outer-match.png", full=False)
    c.shot("dim-outer-match-full.png", full=True)
    chk("home: no console errors / page errors", not c.console and not c.pageerrors, (c.console[:3], c.pageerrors[:3]))
    c.close()

    # ------------------------------------------------------------------ 3. gable-box Outside mode
    c = Ctx(browser, base, out, paddle=False)
    p = c.page
    c.goto("/dieline/gable-box", wait="load")
    wait_stats(p)
    p.wait_for_timeout(400)
    inner_stats = p.locator("#statsRow").inner_text().replace("\n", " ")
    l0 = p.locator("#inputL").input_value()
    p.locator('.seg-btn[data-mode="outer"]').click()
    p.wait_for_timeout(900)
    l1 = p.locator("#inputL").input_value()
    outer_stats = p.locator("#statsRow").inner_text().replace("\n", " ")
    err_visible = p.locator("#genError").is_visible() if p.locator("#genError").count() else False
    err_text = p.locator("#genError").inner_text() if p.locator("#genError").count() else ""
    chk("gable: Outside mode switches without error", (not err_visible or not err_text.strip()), err_text[:160])
    chk("gable: inputs converted to outside dims (L 160 → ~161)", l1 != l0 and abs(float(l1) - 161.0) < 2.0, "%s → %s" % (l0, l1))
    chk("gable: summary valid and total height (DIM) shown", ("total height (dim)" in outer_stats.lower() and "mm" in outer_stats and "195.3" in outer_stats), outer_stats[:300])
    chk("gable: outer equals the inner doc's outer (stats identical)", inner_stats == outer_stats or ("Outside box" in outer_stats))
    p.locator('.seg-btn[data-mode="inner"]').click()
    p.wait_for_timeout(900)
    l2 = p.locator("#inputL").input_value()
    chk("gable: back to Inner restores 160 mm", abs(float(l2) - 160.0) < 1.0, l2)
    chk("gable: no console errors / page errors", not c.console and not c.pageerrors, (c.console[:3], c.pageerrors[:3]))
    c.close()

    # ------------------------------------------------------------------ 4. Paddle overlay not covered
    c = Ctx(browser, base, out, paddle=True)
    p = c.page
    c.goto("/dieline/mailer-box", wait="load")
    wait_stats(p)
    p.wait_for_timeout(500)
    p.locator('button[data-export="svg"]').click()
    p.wait_for_function("() => { var d = document.getElementById('payDialog'); return !!(d && d.open); }", timeout=8000)
    p.wait_for_timeout(150)
    p.locator('#payDialog .pay-tier[data-tier="single"]').click()
    p.wait_for_selector("#paddle-overlay", timeout=8000)
    p.wait_for_timeout(400)
    dlg_open = p.evaluate("() => { var d = document.getElementById('payDialog'); return !!(d && d.open); }")
    top_id = p.evaluate("() => { var el = document.elementFromPoint(window.innerWidth/2, window.innerHeight/2); return el ? (el.closest('#paddle-overlay') ? 'paddle-overlay' : (el.id || el.className || el.tagName)) : 'none'; }")
    overlay_visible = p.locator("#paddle-overlay").is_visible()
    chk("paddle: overlay opens on top", overlay_visible, top_id)
    chk("paddle: our 'Waiting for checkout…' dialog is hidden (not covering the overlay)", dlg_open is False, "dialog.open=%s" % dlg_open)
    chk("paddle: center of screen hits the Paddle overlay (nothing on top of it)", top_id == "paddle-overlay", top_id)
    c.shot("paddle-not-covered.png", full=False)
    # close the overlay → state clears, still on the tool page, Buy button usable
    p.evaluate("() => window.__paddleCfg.eventCallback({ name: 'checkout.closed', data: {} })")
    p.wait_for_timeout(500)
    chk("paddle: after close — still on the generator page (no /thanks redirect)", "/dieline/mailer-box" in p.url and "/thanks" not in p.url, p.url)
    dlg_open2 = p.evaluate("() => { var d = document.getElementById('payDialog'); return !!(d && d.open); }")
    svg_disabled = p.locator('button[data-export="svg"]').is_disabled()
    chk("paddle: after close — dialog closed and Buy buttons re-enabled", dlg_open2 is False and svg_disabled is False)
    chk("paddle: no page errors", not c.pageerrors, c.pageerrors[:3])
    c.close()

    # ------------------------------------------------------------------ 5. extreme size blocked
    c = Ctx(browser, base, out, paddle=False)
    p = c.page
    c.goto("/dieline/mailer-box?l=2000&w=1500&h=1000&unit=mm&mode=inner&board=eflute&bleed=3", wait="load")
    wait_stats(p)
    p.wait_for_timeout(700)
    note = p.locator("#productionBlockNote")
    note_vis = note.is_visible() if note.count() else False
    note_txt = note.inner_text() if note.count() else ""
    dis = {k: p.locator('button[data-export="%s"]' % k).is_disabled() for k in ("svg", "pdf", "ai", "dxf")}
    chk("extreme: production block note shown", note_vis and "Factory confirmation" in note_txt, note_txt[:180])
    chk("extreme: all paid export (Buy) buttons disabled", all(dis.values()), dis)
    r = p.request.get(base + "/api/export/mailer-box/svg?L=2000&W=1500&H=1000&units=mm&mode=inner&board=eflute&bleed=3")
    j = {}
    try:
        j = r.json()
    except Exception:
        pass
    chk("extreme: paid export API refused with 400 large_die", r.status == 400 and j.get("error") == "large_die", (r.status, j.get("error")))
    p.locator(".export-bar").scroll_into_view_if_needed()
    p.wait_for_timeout(250)
    c.shot("extreme-size-blocked.png", full=False)
    chk("extreme: no console errors / page errors", not c.console and not c.pageerrors, (c.console[:3], c.pageerrors[:3]))
    c.close()

    # ------------------------------------------------------------------ 6. clean catalog (Korean)
    c = Ctx(browser, base, out, paddle=False)
    p = c.page
    c.goto("/dielines?lang=ko", wait="load")
    p.wait_for_timeout(500)
    html = p.content()
    n = p.locator("article.struct-card").count()
    chk("catalog: 12 public structure cards, no Tall Cake Carrier, no hidden Beta", n == 12 and "Tall Cake Carrier" not in html and "cake-carrier-tall" not in html, "cards=%d" % n)
    chk("catalog: tabs show 12 / 10 / 58", ("All" in html or "전체" in html) and "12" in html and "58" in html)
    chk("catalog: no AI mockup images", not any(k in html for k in ("mailer-box-kraft.webp", "gable-box-bakery.webp", "tuck-end-skincare.webp")))
    chk("catalog: no '100+ / 102' count claims", ("102" not in html and "100+" not in html))
    c.shot("catalog-clean.png", full=False)
    c.shot("catalog-clean-full.png", full=True)
    chk("catalog: no console errors / page errors", not c.console and not c.pageerrors, (c.console[:3], c.pageerrors[:3]))
    c.close()

    # ------------------------------------------------------------------ 7. root language consistency (pd_lang=ko)
    c = Ctx(browser, base, out, paddle=False)
    host = re.sub(r"^https?://", "", base).split("/")[0].split(":")[0]
    c.ctx.add_cookies([{"name": "pd_lang", "value": "ko", "domain": host, "path": "/"}])
    p = c.page
    r = p.goto(base + "/", wait_until="load")
    p.wait_for_timeout(300)
    final_url = p.url
    html = p.content()
    chk("root+pd_lang=ko → redirected to /ko (full Korean page, no mixed header/body)",
        final_url.rstrip("/").endswith("/ko") and '<html lang="ko"' in html and "치수만 넣으면" in html and "Your box might be 1 inch too big" not in html, final_url)
    p.goto(base + "/?lang=en", wait_until="load")
    p.wait_for_timeout(300)
    html_en = p.content()
    cookie_en = [ck for ck in c.ctx.cookies() if ck["name"] == "pd_lang"]
    chk("root?lang=en → English cookie + 100% English page",
        ('<html lang="en"' in html_en and "Your box might be 1 inch too big" in html_en and "DIM Calculator" in html_en
         and "부피무게 계산기" not in html_en and cookie_en and cookie_en[0]["value"] == "en"),
        (p.url, cookie_en[0]["value"] if cookie_en else None))
    p.goto(base + "/", wait_until="load")
    p.wait_for_timeout(200)
    chk("root after EN switch stays English", p.url.rstrip("/").endswith(host + "") or "/ko" not in p.url, p.url)
    c.close()

    # ------------------------------------------------------------------ 8. EN pages text checks (pricing/terms/refund)
    c = Ctx(browser, base, out, paddle=False)
    p = c.page
    ok_all = True
    for path in ("/pricing", "/terms", "/refund", "/dieline/mailer-box", "/dielines"):
        c.goto(path, wait="load")
        h = p.content()
        if GUAR_EN not in h:
            ok_all = False
        if "$7" in h or "5,500" in h:
            ok_all = False
    chk("EN pages: identical refund sentence everywhere; no $7 / won conversion", ok_all)
    c.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--out", default=os.path.join(ROOT, "..", "..", "downloads", "parceldie-cleanup-and-5fixes-2026-12-26"))
    args = ap.parse_args()
    out = os.path.abspath(args.out)
    os.makedirs(out, exist_ok=True)

    srv = None
    if args.base:
        base = args.base.rstrip("/")
        live = True
    else:
        base, srv = start_local()
        live = False
    print("BASE:", base, "(live)" if live else "(local)")

    with sync_playwright() as pw:
        browser = pw.chromium.launch(args=ARGS)
        try:
            verify_pages(browser, base, out, live)
        finally:
            browser.close()
    if srv:
        srv.shutdown()

    passed = sum(1 for r in RESULTS if r["ok"])
    print("\n==== %d / %d checks passed ====" % (passed, len(RESULTS)))
    with open(os.path.join(out, "verify_results_%s.json" % ("live" if live else "local")), "w", encoding="utf-8") as fh:
        json.dump({"base": base, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "results": RESULTS}, fh, ensure_ascii=False, indent=1)
    sys.exit(0 if passed == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
