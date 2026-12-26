"""Playwright E2E (stubbed Paddle.js) — 2026-12-26 P0: after a checkout ends, the Buy and paid
export buttons must be enabled again and a second checkout must start.

Covers every way the Paddle overlay can end:
  A. generator: export -> dialog -> pay tier -> overlay opens -> X close (checkout.closed)
     -> buttons enabled -> export again re-opens the dialog -> second checkout opens
  B. pricing: .js-buy -> overlay -> checkout.closed -> enabled -> click again -> overlay opens
  C. overlay iframe disappears WITHOUT any checkout.closed event -> watchdog recovers
  D. checkout.payment.failed / checkout.error -> enabled
  E. overlay never appears (blocked Paddle.js) -> OVERLAY_WAIT_MS timeout recovers
  F. our dialog is closed while /api/checkout is still in flight -> late answer ignored
  G. generator still locks its buttons for a production-blocked size after checkout-end

Usage (local):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/e2e_paddle_close.py --out ../../downloads/parceldie-reaudit-p0-2026-12-26

No real payment is ever made: /api/checkout is intercepted and Paddle.js is a local stub.
"""
import argparse
import json
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

from playwright.sync_api import sync_playwright  # noqa: E402

ARGS = ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
RESULTS = []


def chk(name, cond, detail=""):
    ok = bool(cond)
    RESULTS.append({"check": name, "ok": ok, "detail": str(detail)[:400]})
    print(("PASS  " if ok else "FAIL  ") + name + (("  — " + str(detail)[:240]) if detail else ""))
    return ok


PADDLE_STUB = r"""
(function () {
  // optional client-side delay for /api/checkout responses (scenario F: close the dialog while in flight)
  window.__checkoutDelay = 0;
  var _fetch = window.fetch;
  window.fetch = function (u, o) {
    var p = _fetch.apply(this, arguments);
    if (window.__checkoutDelay && String(u).indexOf('/api/checkout') >= 0 && String(u).indexOf('/api/checkout/claim') < 0) {
      return p.then(function (r) {
        return new Promise(function (res) { setTimeout(function () { res(r); }, window.__checkoutDelay); });
      });
    }
    return p;
  };
  window.__paddleStub = { initialized: false, opened: [], mode: 'normal' };
  window.Paddle = {
    Environment: { set: function () {} },
    Initialize: function (cfg) { window.__paddleStub.initialized = true; window.__paddleCfg = cfg; },
    Checkout: {
      open: function (opts) {
        window.__paddleStub.opened.push(opts && opts.transactionId);
        if ((window.__paddleStub.mode || 'normal') === 'noop') return;   // overlay never materialises
        var d = document.getElementById('paddle-overlay');
        if (!d) {
          d = document.createElement('div');
          d.id = 'paddle-overlay';
          d.setAttribute('data-testid', 'paddle-overlay');
          d.style.cssText = 'position:fixed;inset:0;z-index:2147483647;background:rgba(15,23,42,0.82);' +
            'display:flex;align-items:center;justify-content:center;color:#fff;font:600 20px system-ui';
          document.body.appendChild(d);
        }
        var f = document.getElementById('paddle-frame');
        if (!f) {
          f = document.createElement('iframe');
          f.id = 'paddle-frame';
          f.src = 'https://buy.paddle.com/checkout/stub-' + (opts && opts.transactionId);
          f.style.cssText = 'width:420px;height:520px;background:#fff;border:0';
          d.appendChild(f);
        }
        window.__paddleStub.frameMounted = true;
        if (window.__paddleCfg && window.__paddleCfg.eventCallback) {
          setTimeout(function () { window.__paddleCfg.eventCallback({ name: 'checkout.loaded', data: { status: 'draft' } }); }, 40);
        }
      }
    }
  };
  function removeOverlay() {
    var d = document.getElementById('paddle-overlay');
    if (d) d.remove();
  }
  window.__paddleClose = function (fireEvent) {
    removeOverlay();
    if (fireEvent !== false && window.__paddleCfg) {
      window.__paddleCfg.eventCallback({ name: 'checkout.closed', data: { status: 'draft' } });
    }
  };
  window.__paddleEvent = function (name, data) {
    removeOverlay();
    if (window.__paddleCfg) window.__paddleCfg.eventCallback({ name: name, data: data || {} });
  };
  window.__paddleState = function () {
    return {
      openedCount: window.__paddleStub.opened.length,
      checkout: JSON.parse(JSON.stringify(window.PD._checkout)),
      buttons: Array.from(document.querySelectorAll('.pay-tier, .js-buy, [data-export]')).map(function (b) {
        return { tier: b.dataset.tier || b.dataset.export || '', disabled: b.disabled,
                 busy: b.getAttribute('aria-busy'), was: b.dataset.pdBusyWas === undefined ? null : b.dataset.pdBusyWas };
      }),
      dialogOpen: !!(document.getElementById('payDialog') && document.getElementById('payDialog').open),
      overlay: !!document.getElementById('paddle-overlay'),
      msg: (document.getElementById('payMessage') || {}).textContent || ''
    };
  };
})();
"""

CHECKOUT = {"ok": True, "mode": "live", "provider": "paddle", "order_id": "ord_e2e_test",
            "checkout_url": "paddle-overlay:txn_e2e_test", "tier": "single",
            "amount_cents": 500, "claim_code": "claim_e2e_test"}


def start_local():
    os.environ["PARCELDIE_DB"] = os.path.join(tempfile.mkdtemp(prefix="pd-e2e-"), "e2e.db")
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
    def __init__(self, browser, base, out, checkout_delay=0.0):
        self.out = out
        self.ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US")
        self.ctx.add_init_script(PADDLE_STUB)
        self.ctx.route("https://cdn.paddle.com/**", lambda route: route.abort())
        self.ctx.route("https://buy.paddle.com/**", lambda route: route.fulfill(
            status=200, content_type="text/html", body="<html><body>paddle stub iframe</body></html>"))
        self.ctx.route("https://*.paddle.com/**", lambda route: route.abort())
        self._delay = checkout_delay

        def _checkout(route):
            if route.request.method != "POST":
                return route.continue_()
            route.fulfill(status=200, content_type="application/json", body=json.dumps(CHECKOUT))
        self.ctx.route("**/api/checkout", _checkout)
        self.ctx.route("**/api/checkout/claim", lambda route: route.fulfill(
            status=200, content_type="application/json", body=json.dumps({"ok": False, "pending": True})))
        self.page = self.ctx.new_page()
        self.pageerrors = []
        self.console = []
        self.page.on("pageerror", lambda e: self.pageerrors.append(str(e)))
        self.page.on("console", lambda m: self.console.append(m.text) if m.type == "error" else None)

    def close(self):
        self.ctx.close()


def all_enabled(st):
    return all((not b["disabled"]) and (b["busy"] is None) and (b["was"] is None) for b in st["buttons"])


def scenario_a_generator_closed(browser, base, out):
    c = Ctx(browser, base, out)
    p = c.page
    p.goto(base + "/dieline/mailer-box", wait_until="load")
    p.wait_for_function("() => window.PD && window.PD._checkout && document.querySelectorAll('.pay-tier').length >= 3", timeout=15000)
    p.wait_for_timeout(800)
    p.locator('button[data-export="svg"]').click()
    p.wait_for_function("() => { var d = document.getElementById('payDialog'); return !!(d && d.open); }", timeout=8000)
    p.wait_for_timeout(150)
    p.locator('#payDialog .pay-tier[data-tier="single"]').click()
    p.wait_for_selector("#paddle-overlay", timeout=8000)
    p.wait_for_timeout(500)
    st_open = p.evaluate("() => window.__paddleState()")
    chk("A: overlay open — pay tiers + exports locked (busy)", st_open["checkout"]["active"] is True and any(b["disabled"] for b in st_open["buttons"]), st_open["buttons"][:3])
    # X close: iframe removed + checkout.closed
    p.evaluate("() => window.__paddleClose(true)")
    p.wait_for_timeout(900)
    st_closed = p.evaluate("() => window.__paddleState()")
    chk("A: after checkout.closed — dialog closed, no overlay", st_closed["dialogOpen"] is False and st_closed["overlay"] is False, st_closed)
    chk("A: after checkout.closed — ALL Buy / pay-tier / paid export buttons enabled", all_enabled(st_closed), st_closed["buttons"])
    chk("A: after checkout.closed — checkout state cleared (active/busy false)",
        st_closed["checkout"]["active"] is False and st_closed["checkout"]["busy"] is False, st_closed["checkout"])
    # re-click: the paid export opens the pay dialog again and a SECOND checkout opens
    p.locator('button[data-export="svg"]').click()
    p.wait_for_function("() => { var d = document.getElementById('payDialog'); return !!(d && d.open); }", timeout=8000)
    p.wait_for_timeout(150)
    p.locator('#payDialog .pay-tier[data-tier="single"]').click()
    p.wait_for_selector("#paddle-overlay", timeout=8000)
    p.wait_for_timeout(400)
    st_again = p.evaluate("() => window.__paddleState()")
    chk("A: re-click — pay dialog reopened, 2nd Paddle overlay opened", st_again["checkout"]["active"] is True and st_again["openedCount"] >= 2, st_again["openedCount"])
    p.evaluate("() => window.__paddleClose(true)")
    p.wait_for_timeout(700)
    st_end = p.evaluate("() => window.__paddleState()")
    chk("A: 2nd close — everything enabled again", all_enabled(st_end), st_end["buttons"])
    chk("A: no page errors", not c.pageerrors, c.pageerrors[:3])
    if out:
        p.screenshot(path=os.path.join(out, "paddle-close-generator-recovered.png"))
    c.close()


def scenario_b_pricing_closed(browser, base, out):
    c = Ctx(browser, base, out)
    p = c.page
    p.goto(base + "/pricing", wait_until="load")
    p.wait_for_timeout(900)
    p.locator('.js-buy[data-tier="single"]').first.click()
    p.wait_for_selector("#paddle-overlay", timeout=8000)
    p.wait_for_timeout(400)
    p.evaluate("() => window.__paddleClose(true)")
    p.wait_for_timeout(900)
    st = p.evaluate("() => window.__paddleState()")
    chk("B: pricing after close — all .js-buy + pay tiers enabled", all_enabled(st), st["buttons"])
    # click again → overlay opens again
    p.locator('.js-buy[data-tier="single"]').first.click()
    p.wait_for_selector("#paddle-overlay", timeout=8000)
    p.wait_for_timeout(400)
    st2 = p.evaluate("() => window.__paddleState()")
    chk("B: pricing re-click — 2nd overlay opened", st2["checkout"]["active"] is True and st2["openedCount"] >= 2, st2["openedCount"])
    p.evaluate("() => window.__paddleClose(true)")
    p.wait_for_timeout(700)
    chk("B: pricing 2nd close — enabled", all_enabled(p.evaluate("() => window.__paddleState()")))
    chk("B: no page errors", not c.pageerrors, c.pageerrors[:3])
    c.close()


def scenario_c_overlay_gone_no_event(browser, base, out):
    c = Ctx(browser, base, out)
    p = c.page
    p.goto(base + "/dieline/mailer-box", wait_until="load")
    p.wait_for_function("() => window.PD && window.PD._checkout && document.querySelectorAll('.pay-tier').length >= 3", timeout=15000)
    p.wait_for_timeout(600)
    p.locator('button[data-export="svg"]').click()
    p.wait_for_function("() => { var d = document.getElementById('payDialog'); return !!(d && d.open); }", timeout=8000)
    p.wait_for_timeout(150)
    p.locator('#payDialog .pay-tier[data-tier="single"]').click()
    p.wait_for_selector("#paddle-overlay", timeout=8000)
    p.wait_for_timeout(600)
    # the overlay disappears but Paddle never sends checkout.closed
    p.evaluate("() => window.__paddleClose(false)")
    p.wait_for_timeout(2600)
    st = p.evaluate("() => window.__paddleState()")
    chk("C: overlay vanished w/o event — watchdog ended the wait & enabled all buttons", all_enabled(st) and st["checkout"]["active"] is False, st["checkout"])
    chk("C: no page errors", not c.pageerrors, c.pageerrors[:3])
    c.close()


def scenario_d_failed_and_error(browser, base, out):
    c = Ctx(browser, base, out)
    p = c.page
    p.goto(base + "/pricing", wait_until="load")
    p.wait_for_timeout(800)
    for evt, data in (("checkout.payment.failed", {"status": "failed"}), ("checkout.error", {"code": "x"})):
        p.locator('.js-buy[data-tier="single"]').first.click()
        p.wait_for_selector("#paddle-overlay", timeout=8000)
        p.wait_for_timeout(300)
        p.evaluate("(a) => window.__paddleEvent(a[0], a[1])", [evt, data])
        p.wait_for_timeout(700)
        st = p.evaluate("() => window.__paddleState()")
        chk("D: %s — all buttons enabled again" % evt, all_enabled(st), st["buttons"][:3])
    chk("D: no page errors", not c.pageerrors, c.pageerrors[:3])
    c.close()


def scenario_e_timeout_no_overlay(browser, base, out):
    c = Ctx(browser, base, out)
    p = c.page
    p.goto(base + "/dieline/mailer-box", wait_until="load")
    p.wait_for_function("() => window.PD && window.PD._checkout && document.querySelectorAll('.pay-tier').length >= 3", timeout=15000)
    p.wait_for_timeout(600)
    p.evaluate("() => { window.__paddleStub.mode = 'noop'; }")
    p.locator('button[data-export="svg"]').click()
    p.wait_for_function("() => { var d = document.getElementById('payDialog'); return !!(d && d.open); }", timeout=8000)
    p.wait_for_timeout(150)
    p.locator('#payDialog .pay-tier[data-tier="single"]').click()
    p.wait_for_timeout(1500)
    st_mid = p.evaluate("() => window.__paddleState()")
    chk("E: overlay never appeared — still waiting shortly after open (busy)", st_mid["checkout"]["active"] is True, st_mid["checkout"]["active"])
    # wait for the 12 s overlay timeout + settle
    p.wait_for_function("() => !window.PD._checkout.active && !window.PD._checkout.busy", timeout=20000)
    p.wait_for_timeout(300)
    st = p.evaluate("() => window.__paddleState()")
    chk("E: overlay timeout — all buttons enabled again", all_enabled(st), st["buttons"])
    chk("E: no page errors", not c.pageerrors, c.pageerrors[:3])
    c.close()


def scenario_f_dialog_closed_inflight(browser, base, out):
    c = Ctx(browser, base, out)
    p = c.page
    p.goto(base + "/pricing", wait_until="load")
    p.wait_for_timeout(800)
    p.evaluate("() => { window.__checkoutDelay = 1200; }")
    p.locator('.js-buy[data-tier="single"]').first.click()
    p.wait_for_timeout(250)          # /api/checkout answer is held back 1.2 s in the page
    p.evaluate("() => window.PD.closeDialog()")
    p.wait_for_timeout(2200)         # let the late /api/checkout answer arrive
    st = p.evaluate("() => window.__paddleState()")
    chk("F: dialog closed in flight — late answer ignored, no overlay opened", st["overlay"] is False and st["checkout"]["active"] is False, st["checkout"])
    chk("F: dialog closed in flight — buttons enabled", all_enabled(st), st["buttons"])
    chk("F: no page errors", not c.pageerrors, c.pageerrors[:3])
    c.close()


def scenario_g_production_block_reassert(browser, base, out):
    c = Ctx(browser, base, out)
    p = c.page
    # huge RSC -> production_block → export buttons disabled by the generator's own rule
    p.goto(base + "/dieline/mailer-box?L=2000&W=1500&H=1000&units=mm&mode=inner&board=eflute&bleed=3", wait_until="load")
    p.wait_for_function("() => window.PD && window.PD._checkout && document.getElementById('productionBlockNote') && !document.getElementById('productionBlockNote').hidden", timeout=15000)
    p.wait_for_timeout(600)
    dis_before = [b for b in p.evaluate("() => window.__paddleState()")["buttons"] if b["tier"] in ("svg", "pdf", "ai", "dxf")]
    chk("G: blocked size — paid export buttons disabled", all(b["disabled"] for b in dis_before), dis_before)
    # simulate a checkout-end release event: the generator must keep the blocked size locked
    p.evaluate("() => document.dispatchEvent(new CustomEvent('pd:checkout-end'))")
    p.wait_for_timeout(200)
    dis_after = [b for b in p.evaluate("() => window.__paddleState()")["buttons"] if b["tier"] in ("svg", "pdf", "ai", "dxf")]
    chk("G: after checkout-end — blocked size stays locked", all(b["disabled"] for b in dis_after), dis_after)
    chk("G: no page errors", not c.pageerrors, c.pageerrors[:3])
    c.close()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    args = ap.parse_args()
    if args.out:
        os.makedirs(args.out, exist_ok=True)
    base, srv = start_local()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(args=ARGS)
            scenario_a_generator_closed(browser, base, args.out)
            scenario_b_pricing_closed(browser, base, args.out)
            scenario_c_overlay_gone_no_event(browser, base, args.out)
            scenario_d_failed_and_error(browser, base, args.out)
            scenario_e_timeout_no_overlay(browser, base, args.out)
            scenario_f_dialog_closed_inflight(browser, base, args.out)
            scenario_g_production_block_reassert(browser, base, args.out)
            browser.close()
    finally:
        srv.shutdown()
    failed = [r for r in RESULTS if not r["ok"]]
    print("\nE2E PADDLE-CLOSE: %d passed, %d failed" % (len(RESULTS) - len(failed), len(failed)))
    if args.out:
        with open(os.path.join(args.out, "e2e_paddle_close_results.json"), "w", encoding="utf-8") as fh:
            json.dump(RESULTS, fh, ensure_ascii=False, indent=1)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
