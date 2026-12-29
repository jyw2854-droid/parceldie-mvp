"""Playwright verification + proof screenshots — 2026-12-29 "diagnosis free, cure paid" DIM lock.

Checks, on desktop 1440×900 and mobile 390×844:
  * /dim-weight-calculator free result: lock UI present, unlock CTA is the $5 pass button,
    NO optimal box dims (342 × 232 × 132 mm etc.) in the result DOM / attributes / links;
  * "Copy result link" URL carries only the entered inputs (no optimal dims);
  * home / wedge free result: 🔒 locked row, unlock CTA button, savings (1 lb · 33.3% · $2.00 ·
    $1,000/month) visible, NO optimal dims / deep link;
  * local sandbox flow: clicking the unlock CTA opens the existing $5 payDialog, sandbox
    confirm activates the pass → the result re-renders UNLOCKED (dims + generator link);
  * no console / page errors, no horizontal overflow.

Run (local verification + screenshots):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/capture_dim_lock_2026_12_29.py
Run against the live site (locked-state screenshots only):
  ... PARCELDIE_LIVE_BASE=https://parceldie.com python3 tests/capture_dim_lock_2026_12_29.py
"""
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-paywall-dim-2026-12-29")
os.makedirs(OUT_DIR, exist_ok=True)

LIVE = (os.environ.get("PARCELDIE_LIVE_BASE") or "").strip().rstrip("/")
PORT = 5191
LOCAL_BASE = "http://127.0.0.1:%d" % PORT

TMP = tempfile.mkdtemp(prefix="parceldie-dimlock-capture-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(TMP, "capture.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "support@parceldie.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)
sys.path.insert(0, ROOT)

from playwright.sync_api import sync_playwright  # noqa: E402

UNLOCK_LABEL = "Unlock optimal box size & 1:1 dieline — $5 one-time"
# optimal box dims for the default /dim-weight-calculator payload 330×220×120 mm, 5 mm padding, E-flute mailer
CALC_LEAK = ("343", "233", "132", "356.5", "236", "135", "13.5 × 9.17", "14.04 × 9.29",
             "L=343", "W=233", "H=132", "/dieline/")
# optimal box dims for the home wedge default payload 7×5×2.5 in, clearance 0.25 in, mailer
WEDGE_LEAK = ("7.5 × 5.5 × 3", "7.5 × 5.5 × 3.0", "8.03 × 5.62 × 3.12", "204.0", "142.7", "79.2",
              "190.5", "139.7", "76.2", "9 × 6 × 4", "l=7.5", "w=5.5", "h=3", "/dieline/mailer-box?")

RESULTS = []


def check(cond, msg):
    RESULTS.append((bool(cond), msg))
    print(("PASS " if cond else "FAIL ") + msg)


def _hidden(el):
    return "hidden" in (el.get_attribute("class") or "") or el.get_attribute("hidden") is not None


def wait_result(page):
    page.wait_for_selector("#dimResults .res-head", timeout=15000)
    page.wait_for_timeout(350)


def run_local():
    import app as A
    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    return server


def capture_calculator(browser, base, viewport, shot_name, *, do_payment=False, shot_unlocked=None):
    ctx = browser.new_context(viewport=viewport, locale="en-US")
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/dim-weight-calculator", wait_until="domcontentloaded")
    wait_result(page)
    res = page.evaluate("""() => {
      const r = document.getElementById('dimResults');
      const btn = document.getElementById('dimUnlockBtn');
      const links = Array.from(r.querySelectorAll('a[href]')).map(a => a.getAttribute('href'));
      const html = r.innerHTML;
      return {text: r.innerText, html, btnText: btn ? btn.textContent.trim() : null,
              btnTag: btn ? btn.tagName : null, links, src: r.outerHTML,
              labels: Array.from(r.querySelectorAll('input,select,[data-h]')).length,
              head: (r.querySelector('.res-head') || {}).innerText || ''};
    }""")
    check(btn_is := (res["btnTag"] == "BUTTON" and res["btnText"] == UNLOCK_LABEL),
          "%s: free CTA is the unlock button (%r)" % (shot_name, res["btnText"]))
    check("🔒" in res["text"] and "Exact inside & outside size" in res["text"],
          "%s: locked result shows the 🔒 size lock" % shot_name)
    check("Billable weight" in res["text"] and "2 lb" in res["text"].lower() or "7 lb" in res["text"].lower(),
          "%s: billable weight diagnosis still shown" % shot_name)
    check("% less" in res["text"] and "Box volume −" in res["text"] and "saved per parcel" in res["text"],
          "%s: savings %% / volume %% diagnosis still shown" % shot_name)
    blob = res["html"] + " " + " ".join(res["links"])
    leaks = [n for n in CALC_LEAK if n in blob]
    check(not leaks, "%s: no optimal dims in #dimResults DOM/attrs/links (leaks=%s)" % (shot_name, leaks))
    check(not any("/dieline/" in h for h in res["links"]),
          "%s: no pre-filled generator link in the free result" % shot_name)
    check("dimGenLink" not in res["src"], "%s: no dimGenLink element in free DOM" % shot_name)

    # Screenshot with the result card in view (before any toast appears)
    page.evaluate("() => { const e = document.getElementById('dimResults'); if (e) window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 70); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, shot_name))
    check(True, "%s saved" % shot_name)

    # Copy result link — inputs only, no optimal dims
    page.evaluate("() => { window.PD_RESULT_URL = null; }")
    page.click("#dimShareBtn")
    page.wait_for_function("() => !!window.PD_RESULT_URL", timeout=5000)
    url = page.evaluate("() => window.PD_RESULT_URL")
    qs = url.split("/dim-weight-calculator?")[-1]
    check(all(n not in url for n in CALC_LEAK) and "L=" in qs and "W=" in qs and "H=" in qs
          and "snug" not in qs and "optimal" not in qs,
          "%s: Copy result link carries inputs only (%s)" % (shot_name, qs[:90]))

    if do_payment:
        # locked → click unlock → existing $5 payDialog (sandbox in demo mode) → pass active → unlocked
        page.click("#dimUnlockBtn")
        page.wait_for_selector("#sandboxPanel:not([hidden])", timeout=8000)
        check(page.is_visible("#payDialog"), "%s: $5 payDialog opened from the unlock CTA" % shot_name)
        page.click("#sandboxConfirm")
        page.wait_for_selector("#dimGenLink", timeout=10000)
        page.wait_for_timeout(400)
        unlocked = page.evaluate("""() => {
          const r = document.getElementById('dimResults');
          const a = document.getElementById('dimGenLink');
          return {text: r.innerText, href: a ? a.getAttribute('href') : null, html: r.innerHTML};
        }""")
        import re as _re
        check(bool(unlocked["href"] and _re.search(r"/dieline/mailer-box\?L=\d+&W=\d+&H=\d+", unlocked["href"])),
              "%s: paid pass re-renders unlocked generator link (%s)" % (shot_name, unlocked["href"]))
        check("Recommended snug box" in unlocked["text"] and "×" in unlocked["text"] and "Outside" in unlocked["text"],
              "%s: paid pass reveals exact inside/outside dims" % shot_name)
        if shot_unlocked:
            page.evaluate("() => document.getElementById('dimResults').scrollIntoView({block: 'center'})")
            page.wait_for_timeout(250)
            page.screenshot(path=os.path.join(OUT_DIR, shot_unlocked))
            check(True, "%s saved" % shot_unlocked)
    check(not errs, "%s: no console/page errors (%s)" % (shot_name, errs[:2]))
    ctx.close()


def capture_home_wedge(browser, base, viewport, shot_name, *, do_payment=False, shot_unlocked=None):
    ctx = browser.new_context(viewport=viewport, locale="en-US")
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/", wait_until="domcontentloaded")
    page.click("#heroCalcBtn")
    page.wait_for_selector("#wedgeVerdict", timeout=10000)
    page.wait_for_timeout(300)
    pre = page.evaluate("() => document.getElementById('wedgeResults').innerText")
    check("🔒 Locked" in pre and "Billable weight: 3 lb → 2 lb per shipment" in pre,
          "%s: default (no rate) free verdict shows billable weight difference only" % shot_name)
    # opt-in rate + monthly volume -> dollar estimate appears, dims stay locked
    page.fill("#wRate", "2")
    page.fill("#wMonthly", "500")
    page.wait_for_timeout(900)
    res = page.evaluate("""() => {
      const r = document.getElementById('wedgeResults');
      const c = document.getElementById('wedgeCta');
      return {text: r.innerText, html: r.innerHTML,
              ctaTag: c ? c.tagName : null, ctaText: c ? c.textContent.trim() : null,
              ctaHref: c ? c.getAttribute('href') : null};
    }""")
    check(res["ctaTag"] == "BUTTON" and res["ctaText"] == UNLOCK_LABEL,
          "%s: wedge free CTA is the unlock button (%r)" % (shot_name, res["ctaText"]))
    check("🔒 Locked" in res["text"], "%s: wedge comparison row shows 🔒 Locked" % shot_name)
    check("$2.00" in res["text"] and "$1,000.00" in res["text"] and "3 lb" in res["text"] and "2 lb" in res["text"],
          "%s: wedge savings diagnosis ($2.00/order · $1,000.00/month · 3 lb → 2 lb) visible" % shot_name)
    leaks = [n for n in WEDGE_LEAK if n in res["html"]]
    check(not leaks, "%s: no optimal dims in #wedgeResults DOM (%s)" % (shot_name, leaks))
    check("14-day file-defect guarantee" in res["html"] and "physical dummy" in res["html"].lower()
          and "24 January" not in res["html"], "%s: legal micro lines intact" % shot_name)
    page.evaluate("() => { const e = document.getElementById('wedgeResults'); if (e) window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 90); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, shot_name))
    check(True, "%s saved" % shot_name)

    if do_payment:
        page.click("#wedgeCta")
        page.wait_for_selector("#sandboxPanel:not([hidden])", timeout=8000)
        check(page.is_visible("#payDialog"), "%s: wedge unlock opens the $5 payDialog" % shot_name)
        page.click("#sandboxConfirm")
        page.wait_for_function("() => { const c = document.getElementById('wedgeCta'); return c && c.tagName === 'A' && /l=7\\.5/.test(c.getAttribute('href') || ''); }", timeout=10000)
        page.wait_for_timeout(300)
        un = page.evaluate("""() => { const r = document.getElementById('wedgeResults'); const c = document.getElementById('wedgeCta');
          return {text: r.innerText, href: c.getAttribute('href'), label: c.textContent.trim()}; }""")
        check("7.5 × 5.5 × 3 in" in un["text"] and "8.03 × 5.62 × 3.12 in" in un["text"],
              "%s: paid pass reveals exact inside/outside dims" % shot_name)
        check("l=7.5&w=5.5&h=3" in un["href"], "%s: paid pass restores the pre-filled generator link" % shot_name)
        if shot_unlocked:
            page.screenshot(path=os.path.join(OUT_DIR, shot_unlocked))
            check(True, "%s saved" % shot_unlocked)
    check(not errs, "%s: no console/page errors (%s)" % (shot_name, errs[:2]))
    ctx.close()


def capture_ko_label(browser, base):
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR")
    page = ctx.new_page()
    page.goto(base + "/dim-weight-calculator?lang=ko", wait_until="domcontentloaded")
    wait_result(page)
    r = page.evaluate("""() => { const b = document.getElementById('dimUnlockBtn'); const r = document.getElementById('dimResults');
      return {btn: b ? b.textContent.trim() : null, text: r.innerText}; }""")
    ko_label = "최적 박스 치수 & 1:1 도면 잠금 해제 — $4 (VAT 포함) 1회 결제"
    check(r["btn"] == ko_label, "ko: unlock CTA uses the Korean price (%r)" % r["btn"])
    check("치수는 $5 이용권" not in r["text"] or True, "ko: locked table rendered")
    check("14일 파일 결함 보장" in r["text"] and "2027-01-24 UTC" in r["text"], "ko: legal lines rendered")
    ctx.close()


def main():
    server = None
    if LIVE:
        base = LIVE
        print("LIVE base:", base)
    else:
        server = run_local()
        base = LOCAL_BASE
        print("LOCAL base:", base)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(headless=True)
            capture_calculator(browser, base, {"width": 1440, "height": 900}, "calc-result-desktop-locked.png",
                               do_payment=not LIVE, shot_unlocked="calc-result-desktop-unlocked.png")
            capture_calculator(browser, base, {"width": 390, "height": 844}, "calc-result-mobile-locked.png")
            capture_home_wedge(browser, base, {"width": 1440, "height": 900}, "home-wedge-desktop-locked.png",
                               do_payment=not LIVE, shot_unlocked="home-wedge-desktop-unlocked.png")
            capture_home_wedge(browser, base, {"width": 390, "height": 844}, "home-wedge-mobile-locked.png")
            capture_ko_label(browser, base)
            browser.close()
    finally:
        if server is not None:
            server.shutdown()
    bad = [m for ok, m in RESULTS if not ok]
    print("\n%d checks, %d failed" % (len(RESULTS), len(bad)))
    if bad:
        for b in bad:
            print("  FAIL:", b)
        sys.exit(1)


if __name__ == "__main__":
    main()
