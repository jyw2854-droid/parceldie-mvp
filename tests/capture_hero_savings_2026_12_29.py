"""Playwright verification + proof screenshots — 2026-12-29 chairman directive #3.

  * home hero: the $ saving ($/order · $/month) is the top number right after "Calculate my
    savings — free" — the result sits ABOVE the form and the page scrolls it into view;
  * free result still shows current billable weight + weight saved + $ saved and keeps the
    exact right-sized dimensions locked (🔒, no optimal dims in the DOM);
  * no example-answer volume / division chain / build-up formula on the page (840 in³, 1,155 in³,
    840 ÷ 139, 13.5 mm, 2t + 2.5t …);
  * /dim-weight-calculator (EN + KO) free result: billable weight + savings, locked size,
    no answer volumes; no console / page errors.

Screenshots -> downloads/parceldie-hero-formula-clean-2026-12-29/
  hero-desktop.png  hero-mobile.png

Run from products/dieline-mvp:
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/capture_hero_savings_2026_12_29.py
Against live:  PARCELDIE_LIVE_BASE=https://parceldie.com python3 tests/capture_hero_savings_2026_12_29.py
"""
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-hero-formula-clean-2026-12-29")
os.makedirs(OUT_DIR, exist_ok=True)

LIVE = (os.environ.get("PARCELDIE_LIVE_BASE") or "").strip().rstrip("/")
PORT = 5196
LOCAL_BASE = "http://127.0.0.1:%d" % PORT

TMP = tempfile.mkdtemp(prefix="parceldie-hero-capture-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(TMP, "capture.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "support@parceldie.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)
sys.path.insert(0, ROOT)

from playwright.sync_api import sync_playwright  # noqa: E402

ANSWER_LEAKS = ("840 in³", "1,155 in³", "216 in³", "211.6", "840 ÷", "6.04", "8.31",
                "13.5 mm", "2t + 2.5t")
WEDGE_DIM_LEAKS = ("7.5 × 5.5 × 3", "8.03 × 5.62 × 3.12", "204.0", "142.7", "79.2",
                   "9 × 6 × 4", "216", "/dieline/mailer-box?")
CALC_DIM_LEAKS = ("343", "233", "132", "356.5", "236", "135", "L=343", "/dieline/")
RESULTS = []


def check(cond, msg):
    RESULTS.append((bool(cond), msg))
    print(("PASS " if cond else "FAIL ") + msg)


def run_local():
    import app as A
    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def capture_home(browser, base, viewport, shot_name, mobile=False):
    ctx = browser.new_context(viewport=viewport, locale="en-US")
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/", wait_until="domcontentloaded")
    page.wait_for_timeout(300)
    # The example rate + monthly volume are pre-filled (labelled example inputs)
    check(page.input_value("#wRate") == "2", "%s: example rate pre-filled (2 per billable lb)" % shot_name)
    check(page.input_value("#wMonthly") == "500", "%s: example monthly shipments pre-filled (500)" % shot_name)
    page.click("#heroCalcBtn")
    page.wait_for_selector("#wedgeVerdict", timeout=10000)
    page.wait_for_timeout(900)
    res = page.evaluate("""() => {
      const v = document.getElementById('wedgeVerdict');
      const r = document.getElementById('wedgeResults');
      const m = document.getElementById('wedgeMoneyRow');
      const rect = v.getBoundingClientRect();
      return {text: v.innerText, allText: r.innerText, html: r.innerHTML,
              order: (document.getElementById('wedgeMoneyOrder') || {}).textContent || null,
              month: (document.getElementById('wedgeMoneyMonth') || {}).textContent || null,
              moneyTop: m ? Math.round(m.getBoundingClientRect().top) : null,
              verdictTop: Math.round(rect.top), vh: window.innerHeight,
              formTop: Math.round(document.getElementById('wedgeForm').getBoundingClientRect().top),
              resultsFirst: !!(r.compareDocumentPosition(document.getElementById('wedgeForm')) &
                               Node.DOCUMENT_POSITION_FOLLOWING)};
    }""")
    check(res["order"] == "$2.00" and res["month"] == "$1,000.00",
          "%s: $ saving is the top number ($2.00/order · $1,000.00/month) — got %r %r" % (shot_name, res["order"], res["month"]))
    check(res["resultsFirst"], "%s: the result sits above the form (top of the card)" % shot_name)
    check(res["verdictTop"] >= 0 and res["verdictTop"] < res["vh"] and res["moneyTop"] < res["vh"],
          "%s: the $ saving is in view without scrolling (verdict top %d px, viewport %d)" % (shot_name, res["verdictTop"], res["vh"]))
    check("3 lb → 2 lb" in res["text"] and "33.3%" in res["text"], "%s: billable weight 3 lb → 2 lb · 33.3%% shown" % shot_name)
    check("🔒" in res["allText"] and "Locked" in res["allText"], "%s: right-sized size stays locked" % shot_name)
    leaks = [n for n in WEDGE_DIM_LEAKS if n in res["html"]]
    check(not leaks, "%s: no optimal dims / answer volume in the free result DOM (%s)" % (shot_name, leaks))
    page.screenshot(path=os.path.join(OUT_DIR, shot_name))
    check(True, "%s saved" % shot_name)
    # the page itself carries no answer volume / division chain / build-up formula
    page_html = page.content()
    page_leaks = [n for n in ANSWER_LEAKS if n in page_html]
    check(not page_leaks, "%s: no answer volume / formula on the page (%s)" % (shot_name, page_leaks))
    check(not errs, "%s: no console/page errors (%s)" % (shot_name, errs[:2]))
    ctx.close()


def capture_calc(browser, base, path, shot_name):
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US")
    page = ctx.new_page()
    errs = []
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + path, wait_until="domcontentloaded")
    page.wait_for_selector("#dimResults .res-head", timeout=15000)
    page.wait_for_timeout(400)
    res = page.evaluate("""() => { const r = document.getElementById('dimResults');
      return {text: r.innerText, html: r.innerHTML}; }""")
    check("🔒" in res["text"] and ("Exact inside & outside size" in res["text"] or "정확한 안치수" in res["text"]),
          "%s: calculator free result keeps the size lock" % shot_name)
    check(("saved per parcel" in res["text"] and "% less" in res["text"])
          or ("절감" in res["text"] and "절약" in res["text"]),
          "%s: billable weight + %% saved kept free" % shot_name)
    check("Box volume" not in res["text"] and "박스 부피" not in res["text"],
          "%s: volume %% (back-solve route) no longer in the free result" % shot_name)
    leaks = [n for n in CALC_DIM_LEAKS if n in res["html"]]
    check(not leaks, "%s: no optimal dims in the free calculator DOM (%s)" % (shot_name, leaks))
    page_html = page.content()
    page_leaks = [n for n in ANSWER_LEAKS if n in page_html]
    check(not page_leaks, "%s: no answer volume / formula on the calculator page (%s)" % (shot_name, page_leaks))
    check(not errs, "%s: no page errors (%s)" % (shot_name, errs[:2]))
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
            capture_home(browser, base, {"width": 1440, "height": 900}, "hero-desktop.png")
            capture_home(browser, base, {"width": 390, "height": 844}, "hero-mobile.png", mobile=True)
            capture_calc(browser, base, "/dim-weight-calculator", "calc-en")
            capture_calc(browser, base, "/dim-weight-calculator?lang=ko", "calc-ko")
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
