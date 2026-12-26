"""Real-browser (Playwright) verification for the 2026-12-27 ParcelDie P1 batch (5 items).

Usage (local, demo checkout + Paddle stub):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 scripts/verify_p1_2026_12_27.py --out ../../downloads/parceldie-p1-2026-12-27

Usage (live):
  LD_LIBRARY_PATH=... python3 scripts/verify_p1_2026_12_27.py --base https://parceldie.com \
      --out ../../downloads/parceldie-p1-2026-12-27

Checks:
 1. Home FAQ has no default $2.00/lb assumption (EN + KO); without a rate no dollar is shown.
 2. DIM wedge rate label / helper / formula unit match in both mm and in modes and across divisors.
 3. Invalid geometry (pillow H>W, L=10000 / 0 / -10) clears the weight & cost estimator output.
 4. "Checkout closed" toast auto-dismisses and cleans up; /pricing has no ".." double period.
 5. Launch Event + regional discount naming everywhere; no $7 / normally / list price.
Plus 390 / 1024 / 1440 viewport checks and console/CSP error capture.

No real payment is ever made (local: /api/checkout is stubbed; live: no checkout is opened).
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
RESULTS = []
DOUBLE_PERIOD = re.compile(r"(?<!\.)\.\.(?!\.)")
PRICE_NOTE_EN = ("$5 Launch Event price — a regional discount is applied automatically at checkout by billing country "
                 "(e.g. Korea $4 incl. VAT); your exact price is shown before you pay.")
PRICE_NOTE_KO = "런치 이벤트 가격 · 한국 자동 할인 적용(VAT 포함) · 결제창에서 최종 금액 확인"

PADDLE_STUB = r"""
(function () {
  window.__paddleStub = { initialized: false, opened: null, overlay: false };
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
          d.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:rgba(15,23,42,0.82);display:flex;align-items:center;justify-content:center;color:#fff';
          document.body.appendChild(d);
        }
        d.textContent = 'Paddle Checkout overlay (test stub)';
        window.__paddleStub.overlay = true;
        if (window.__paddleCfg && window.__paddleCfg.eventCallback) {
          setTimeout(function () { window.__paddleCfg.eventCallback({ name: 'checkout.loaded', data: {} }); }, 60);
        }
      }
    }
  };
  window.__closePaddleStub = function () {
    var d = document.getElementById('paddle-overlay');
    if (d && d.parentNode) d.parentNode.removeChild(d);
    window.__paddleStub.overlay = false;
    if (window.__paddleCfg && window.__paddleCfg.eventCallback) {
      window.__paddleCfg.eventCallback({ name: 'checkout.closed', data: {} });
    }
  };
})();
"""


def chk(name, cond, detail=""):
    ok = bool(cond)
    RESULTS.append({"check": name, "ok": ok, "detail": str(detail)[:500]})
    print(("PASS  " if ok else "FAIL  ") + name + (("  — " + str(detail)[:260]) if detail else ""))
    return ok


def start_local():
    os.environ["PARCELDIE_DB"] = os.path.join(tempfile.mkdtemp(prefix="pd-p1-e2e-"), "e2e.db")
    os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
    os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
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
    def __init__(self, browser, base, out, paddle=False, width=1440, height=1000):
        self.base = base
        self.out = out
        self.ctx = browser.new_context(viewport={"width": width, "height": height}, locale="en-US")
        self.console = []
        self.net_console = []
        self.pageerrors = []
        if paddle:
            self.ctx.add_init_script(PADDLE_STUB)
            self.ctx.route("https://cdn.paddle.com/**", lambda route: route.abort())
            self.ctx.route("https://*.paddle.com/**", lambda route: route.abort())
            self.ctx.route("**/api/checkout", self._checkout_route)
        self.page = self.ctx.new_page()
        self.page.on("console", self._on_console)
        self.page.on("pageerror", lambda e: self.pageerrors.append(str(e)))
        self.page.on("requestfailed", lambda r: self.net_console.append("requestfailed " + r.url))

    def _on_console(self, m):
        if m.type != "error":
            return
        txt = m.text or ""
        if txt.startswith("Failed to load resource") and ("net::ERR_" in txt or "status of 403" in txt):
            self.net_console.append(txt)
        else:
            self.console.append(txt)

    @staticmethod
    def _checkout_route(route):
        if route.request.method != "POST":
            route.continue_()
            return
        route.fulfill(status=200, content_type="application/json", body=json.dumps({
            "ok": True, "mode": "live", "provider": "paddle", "order_id": "ord_p1_test",
            "checkout_url": "paddle-overlay:txn_p1_test", "tier": "single",
            "amount_cents": 500, "claim_code": "claim_p1_test"}))

    def goto(self, path, wait="load"):
        return self.page.goto(self.base + path, wait_until=wait)

    def shot(self, name, full=False):
        path = os.path.join(self.out, name)
        self.page.screenshot(path=path, full_page=full)
        return path

    def close(self):
        self.ctx.close()


def overflow(page):
    return page.evaluate("() => document.documentElement.scrollWidth - window.innerWidth")


def wait_wedge(page, timeout=15000):
    page.wait_for_function(
        "() => { var b = document.getElementById('wedgeBasisLine'); return !!b; }", timeout=timeout)


def verify_home_and_dim(browser, base, out, live):
    c = Ctx(browser, base, out)
    p = c.page
    c.goto("/?lang=en", wait="load")
    p.wait_for_timeout(500)
    html = p.content()
    chk("EN home FAQ: no default $2.00/lb assumption sentence",
        ("$2.00" not in html and "only an assumption" not in html and "default $2.00" not in html))
    chk("EN home FAQ: no-rate rule stated honestly",
        "Without a rate, only the billable-weight difference is shown" in html)
    chk("EN home: Launch Event + regional note present; no $7 / normally / list price",
        (PRICE_NOTE_EN in html and "Launch Event" in html and "$7" not in html
         and "normally" not in html.lower() and "list price" not in html))
    c.shot("01-home-faq-clean-1440.png", full=False)

    # ---- DIM wedge: rate unit consistency (in / lb preset → mm / lb preset → mm / kg preset)
    chk("DIM default (in + US Domestic): rate label = lb", p.inner_text("#dim-calculator .wu-rate").strip() == "lb",
        p.inner_text("#dim-calculator .wu-rate"))
    p.fill("#wRate", "2")
    p.click("#wedgeCalcBtn")
    wait_wedge(p)
    p.wait_for_timeout(300)
    res_in = p.inner_text("#wedgeResults")
    chk("DIM in/us_domestic result helper is $/lb (matches label)", "$/lb" in res_in or "per billable lb" in res_in,
        res_in[:200])
    c.shot("02-dim-in-usd-lb.png", full=False)

    # switch dimension unit to mm — divisor still US Domestic → billable unit stays lb
    p.click('#dim-calculator .seg-btn[data-wunit="mm"]')
    wait_wedge(p)
    p.wait_for_timeout(400)
    lab_mm = p.inner_text("#dim-calculator .wu-rate").strip()
    rate_val = p.input_value("#wRate")
    res_mm = p.inner_text("#wedgeResults")
    chk("DIM mm + US Domestic: label stays lb (not kg)", lab_mm == "lb", lab_mm)
    chk("DIM mm + US Domestic: rate value not silently converted (same $/lb)", rate_val in ("2", "2.0", "2.00"),
        rate_val)
    chk("DIM mm + US Domestic: result helper is $/lb and label matches",
        ("$/lb" in res_mm or "per billable lb" in res_mm) and "per billable kg" not in res_mm, res_mm[:200])
    c.shot("03-dim-mm-usd-lb-match.png", full=False)

    # change divisor to metric_intl → billable unit changes to kg → rate converts, label + result = kg
    p.select_option("#wDivisor", "metric_intl")
    wait_wedge(p)
    p.wait_for_timeout(500)
    lab_kg = p.inner_text("#dim-calculator .wu-rate").strip()
    rate_kg = p.input_value("#wRate")
    res_kg = p.inner_text("#wedgeResults")
    chk("DIM mm + Metric divider: label = kg", lab_kg == "kg", lab_kg)
    chk("DIM mm + Metric divider: rate converted $/lb → $/kg (~4.41)", rate_kg.startswith("4.4"), rate_kg)
    chk("DIM mm + Metric divider: result helper is $/kg and matches label",
        ("$/kg" in res_kg or "per billable kg" in res_kg) and "per billable lb" not in res_kg, res_kg[:200])
    c.shot("04-dim-mm-metric-kg-match.png", full=False)

    # switch back to in with metric divisor → label stays kg (profile decides, not the dimension toggle)
    p.click('#dim-calculator .seg-btn[data-wunit="in"]')
    wait_wedge(p)
    p.wait_for_timeout(400)
    chk("DIM in + Metric divider: label stays kg", p.inner_text("#dim-calculator .wu-rate").strip() == "kg",
        p.inner_text("#dim-calculator .wu-rate"))

    # US Retail → lb again, and the rate converts back
    p.select_option("#wDivisor", "us_retail")
    wait_wedge(p)
    p.wait_for_timeout(400)
    chk("DIM in + US Retail: label = lb", p.inner_text("#dim-calculator .wu-rate").strip() == "lb")
    res_ret = p.inner_text("#wedgeResults")
    chk("DIM in + US Retail: result helper $/lb matches label", "$/lb" in res_ret or "per billable lb" in res_ret)

    # Without a rate: no dollar figure in the result
    p.fill("#wRate", "")
    p.click("#wedgeCalcBtn")
    wait_wedge(p)
    p.wait_for_timeout(400)
    res_norate = p.inner_text("#wedgeResults")
    chk("DIM blank rate: no dollar amount / no $ estimate",
        "$/order" not in res_norate and "Estimated savings: $" not in res_norate, res_norate[:200])

    chk("home: no console/CSP errors", not c.console and not c.pageerrors, (c.console[:3], c.pageerrors[:3]))
    c.close()

    # ---- KO home
    c = Ctx(browser, base, out)
    p = c.page
    c.goto("/ko", wait="load")
    p.wait_for_timeout(400)
    ko = p.content()
    chk("KO home: no $2.00 default rate text", "$2.00" not in ko and "2.00/lb" not in ko)
    chk("KO home: Launch Event Korean note + $4 (VAT 포함), no $5 / $7",
        (PRICE_NOTE_KO in ko and "런치 이벤트" in ko and "$4 (VAT 포함)" in ko and "$5" not in ko and "$7" not in ko))
    chk("KO home: no '..' double-period typo", DOUBLE_PERIOD.search(ko) is None)
    c.shot("05-ko-home.png", full=False)
    c.close()


def verify_pricing(browser, base, out, live):
    c = Ctx(browser, base, out)
    p = c.page
    c.goto("/pricing", wait="load")
    p.wait_for_timeout(300)
    en = p.content()
    chk("pricing EN: zero '..' double-period typos", DOUBLE_PERIOD.search(en) is None,
        DOUBLE_PERIOD.search(en).group(0) if DOUBLE_PERIOD.search(en) else "")
    chk("pricing EN: Launch Event price + regional discount note", PRICE_NOTE_EN in en)
    chk("pricing EN: no $7 / normally / list price", "$7" not in en and "normally" not in en.lower() and "list price" not in en)
    c.shot("06-pricing-en-clean.png", full=True)
    c.goto("/pricing?lang=ko", wait="load")
    p.wait_for_timeout(300)
    ko = p.content()
    chk("pricing KO: zero '..' double-period typos", DOUBLE_PERIOD.search(ko) is None)
    chk("pricing KO: Korean Launch Event note + $4 (VAT 포함), no $5 / $7",
        PRICE_NOTE_KO in ko and "$4 (VAT 포함)" in ko and "$5" not in ko and "$7" not in ko)
    c.shot("07-pricing-ko-clean.png", full=True)
    chk("pricing: no console/CSP errors", not c.console and not c.pageerrors, (c.console[:3], c.pageerrors[:3]))
    c.close()


def verify_generator_cost(browser, base, out, live):
    c = Ctx(browser, base, out)
    p = c.page
    # 1) invalid pillow shape (H > W): cost panel must show NO dollar / number
    c.goto("/dieline/pillow-box?L=150&W=50&H=80&board=fc350&units=mm&mode=inner&bleed=3", wait="load")
    p.wait_for_timeout(1200)
    p.locator("#costPanel").scroll_into_view_if_needed()
    p.wait_for_timeout(600)
    try:
        if not p.locator(".cost-details").evaluate("el => el.open"):
            p.click(".cost-summary")
    except Exception:
        pass
    p.wait_for_timeout(900)
    cost_txt = (p.inner_text("#costReadout") or "").strip()
    ship_txt = (p.inner_text("#costShipReadout") or "").strip()
    note = (p.inner_text("#productionBlockNote") or "").strip() if p.locator("#productionBlockNote").count() else ""
    chk("pillow H>W: error note shown", "Invalid pillow-box shape" in note or "pillow" in note.lower(), note[:160])
    chk("pillow H>W: weight/cost readout has no $ or digit amount",
        ("$" not in cost_txt and not re.search(r"\d", cost_txt) and ship_txt == ""), (cost_txt[:160], ship_txt[:80]))
    chk("pillow H>W: no console/CSP errors", not c.console and not c.pageerrors, (c.console[:3], c.pageerrors[:3]))
    c.shot("08-pillow-invalid-cost-hidden.png", full=False)

    # 2) valid pillow then type L = 10000 → immediate error clears the cost numbers
    c.goto("/dieline/pillow-box?L=150&W=80&H=40&board=fc350&units=mm&mode=inner&bleed=3", wait="load")
    p.wait_for_timeout(1200)
    p.locator("#costPanel").scroll_into_view_if_needed()
    p.wait_for_timeout(400)
    try:
        if not p.locator(".cost-details").evaluate("el => el.open"):
            p.click(".cost-summary")
    except Exception:
        pass
    p.wait_for_timeout(1200)
    base_cost = (p.inner_text("#costReadout") or "").strip()
    chk("valid pillow: cost estimate visible (baseline with $)", "$" in base_cost, base_cost[:160])
    p.fill("#inputL", "10000")
    p.dispatch_event("#inputL", "input")
    p.wait_for_timeout(700)
    err = (p.inner_text("#genError") or "").strip() if p.locator("#genError").count() else ""
    cost_bad = (p.inner_text("#costReadout") or "").strip()
    ship_bad = (p.inner_text("#costShipReadout") or "").strip()
    chk("L=10000: input error shown", bool(err) and "10000" in err or "2500" in err, err[:160])
    chk("L=10000: cost readout cleared (no $ / no digits)", ("$" not in cost_bad and not re.search(r"\d", cost_bad) and ship_bad == ""),
        (cost_bad[:160], ship_bad[:80]))
    c.shot("09-mailer-L10000-cost-cleared.png", full=False)

    for bad_val in ("0", "-10"):
        p.fill("#inputL", bad_val)
        p.dispatch_event("#inputL", "input")
        p.wait_for_timeout(500)
        cb = (p.inner_text("#costReadout") or "").strip()
        chk("L=%s: cost readout cleared (no $ / no digits)" % bad_val,
            ("$" not in cb and not re.search(r"\d", cb)), cb[:160])

    # restore a valid L → estimate comes back
    p.fill("#inputL", "200")
    p.dispatch_event("#inputL", "input")
    p.wait_for_timeout(2000)
    ok_cost = (p.inner_text("#costReadout") or "").strip()
    chk("valid L restored: cost estimate returns", "$" in ok_cost, ok_cost[:160])
    chk("generator: no console/CSP errors", not c.console and not c.pageerrors, (c.console[:3], c.pageerrors[:3]))
    c.shot("10-mailer-valid-cost-back.png", full=False)
    c.close()


def verify_toast_local(browser, base, out):
    """Local (Paddle stub): full close-overlay flow → toast auto-dismiss + cleanup on reopen."""
    c = Ctx(browser, base, out, paddle=True)
    p = c.page
    c.goto("/pricing", wait="load")
    p.wait_for_timeout(400)
    p.click('.js-buy[data-tier="single"]')
    p.wait_for_timeout(700)
    chk("stub: Paddle overlay opened", p.evaluate("() => !!window.__paddleStub.overlay"))
    p.evaluate("() => window.__closePaddleStub()")
    p.wait_for_timeout(900)
    on = p.evaluate("() => { var t = document.getElementById('toast'); return t.classList.contains('is-on') && t.textContent; }")
    chk("toast: 'Checkout closed' toast appears after overlay close", bool(on) and "Checkout closed" in str(on), on)
    c.shot("11-toast-checkout-closed.png", full=False)
    p.wait_for_timeout(3600)   # total ~4.5 s since shown
    p.wait_for_timeout(500)
    st = p.evaluate("() => { var t = document.getElementById('toast'); return {on: t.classList.contains('is-on'), text: t.textContent}; }")
    chk("toast: auto-dismissed within ~4.5s and text cleared", (not st["on"]) and st["text"] == "", st)

    # repeated close / reopen: toast is cleared immediately when the next checkout starts
    p.click('.js-buy[data-tier="single"]')
    p.wait_for_timeout(700)
    p.evaluate("() => window.__closePaddleStub()")
    p.wait_for_timeout(700)
    on2 = p.evaluate("() => document.getElementById('toast').classList.contains('is-on')")
    chk("toast: second close shows toast again", bool(on2))
    p.click('.js-buy[data-tier="single"]')   # reopen dialog while toast is showing
    p.wait_for_timeout(300)
    st2 = p.evaluate("() => { var t = document.getElementById('toast'); return {on: t.classList.contains('is-on'), text: t.textContent}; }")
    chk("toast: reopening checkout clears the old toast immediately", (not st2["on"]) and st2["text"] == "", st2)
    c.close()


def verify_live_toast(browser, base, out):
    """Live: call PD.toast with the same message (no real checkout is opened)."""
    c = Ctx(browser, base, out)
    p = c.page
    c.goto("/pricing", wait="load")
    p.wait_for_timeout(400)
    p.evaluate("() => PD.toast('Checkout closed — no payment was taken.')")
    p.wait_for_timeout(200)
    on = p.evaluate("() => document.getElementById('toast').classList.contains('is-on')")
    chk("live toast: shows", bool(on))
    c.shot("11-live-toast-shown.png", full=False)
    p.wait_for_timeout(4800)
    st = p.evaluate("() => { var t = document.getElementById('toast'); return {on: t.classList.contains('is-on'), text: t.textContent}; }")
    chk("live toast: auto-dismissed ~4.5s and text cleared", (not st["on"]) and st["text"] == "", st)
    p.evaluate("() => PD.toast('Checkout closed — no payment was taken.')")
    p.wait_for_timeout(200)
    p.evaluate("() => PD.hideToast()")
    p.wait_for_timeout(400)
    st2 = p.evaluate("() => { var t = document.getElementById('toast'); return {on: t.classList.contains('is-on'), text: t.textContent}; }")
    chk("live toast: hideToast (cleanup on reopen) clears immediately", (not st2["on"]) and st2["text"] == "", st2)
    c.close()


def verify_viewports(browser, base, out, live):
    for w, h in ((390, 844), (1024, 768), (1440, 1000)):
        c = Ctx(browser, base, out, width=w, height=h)
        p = c.page
        for path in ("/?lang=en", "/pricing", "/dieline/mailer-box"):
            c.goto(path, wait="load")
            p.wait_for_timeout(700)
            ov = overflow(p)
            chk("%dx%d %s: no horizontal overflow" % (w, h, path), ov <= 1, "overflow=%s" % ov)
        chk("%dx%d: no console/CSP errors" % (w, h), not c.console and not c.pageerrors, (c.console[:2], c.pageerrors[:2]))
        c.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="")
    ap.add_argument("--out", default=os.path.join(ROOT, "..", "..", "downloads", "parceldie-p1-2026-12-27"))
    ap.add_argument("--local-only", action="store_true")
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
            verify_home_and_dim(browser, base, out, live)
            verify_pricing(browser, base, out, live)
            verify_generator_cost(browser, base, out, live)
            if live:
                verify_live_toast(browser, base, out)
            else:
                verify_toast_local(browser, base, out)
            verify_viewports(browser, base, out, live)
        finally:
            browser.close()
    if srv:
        srv.shutdown()

    passed = sum(1 for r in RESULTS if r["ok"])
    print("\n==== %d / %d checks passed ====" % (passed, len(RESULTS)))
    with open(os.path.join(out, "verify_results_%s.json" % ("live" if live else "local")), "w", encoding="utf-8") as fh:
        json.dump({"base": base, "when": time.strftime("%Y-%m-%d %H:%M:%S"), "results": RESULTS}, fh,
                  ensure_ascii=False, indent=1)
    sys.exit(0 if passed == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
