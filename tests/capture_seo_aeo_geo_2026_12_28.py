"""Playwright verification + proof screenshots for the SEO/AEO/GEO release (2026-12-28).

Local run (starts Flask on 127.0.0.1:5097):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/capture_seo_aeo_geo_2026_12_28.py

Live run (no local server — pass the deployed base):
  LD_LIBRARY_PATH=... PARCELDIE_LIVE_BASE=https://parceldie.com python3 tests/capture_seo_aeo_geo_2026_12_28.py --live

Checks:
  * /dim-weight-calculator: loads clean, quick answer visible near the top, WebApplication + FAQPage
    JSON-LD parse, canonical/hreflang, NO event on passive load, one dim_calc_completed with
    page='calculator' on a real edit, no duplicate on re-submit, another on carrier change,
    zero console errors / horizontal overflow on desktop 1440×1000 and mobile 390×844.
  * /sheet-calculator: quick answer + FAQ + WebApplication/FAQPage JSON-LD parse, no errors/overflow.
  * /: passive load fires nothing; an edit fires dim_calc_completed with page='home' (home wedge intact).
  * /robots.txt and /llms.txt return 200 text/plain.
  * screenshots saved under downloads/parceldie-seo-aeo-geo-2026-12-28/.
"""
import json
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-seo-aeo-geo-2026-12-28")
os.makedirs(OUT_DIR, exist_ok=True)
sys.path.insert(0, ROOT)

LIVE = "--live" in sys.argv or bool(os.environ.get("PARCELDIE_LIVE_BASE"))
PORT = 5097
if LIVE:
    BASE = (os.environ.get("PARCELDIE_LIVE_BASE") or "https://parceldie.com").rstrip("/")
else:
    os.environ.setdefault("PARCELDIE_DB", os.path.join(tempfile.mkdtemp(prefix="pd-seo-e2e-"), "e2e.db"))
    os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
    for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
               "PARCELDIE_ADMIN_TOKEN"):
        os.environ.pop(_k, None)
    BASE = "http://127.0.0.1:%d" % PORT

CHECKS = []
REPORT = {"base": BASE, "live": LIVE}


def check(name, ok, detail=""):
    CHECKS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:400]})
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)[:200]) if (not ok and detail) else ""))


def watch_events(page, sink):
    def on_req(req):
        if "/api/metrics/event" in req.url and req.method == "POST":
            try:
                sink.append(json.loads(req.post_data or "{}"))
            except Exception:
                sink.append({"event": "<unparsed>"})
    page.on("request", on_req)


JS_STATE = """() => {
  const ld = [];
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    try { ld.push(JSON.parse(s.textContent)['@type']); } catch (e) { ld.push('INVALID_JSON'); }
  }
  const qa = document.getElementById('quick-answer');
  const qaRect = qa ? qa.getBoundingClientRect() : null;
  return {
    lang: document.documentElement.getAttribute('lang'),
    canonical: (document.querySelector('link[rel="canonical"]') || {}).href || null,
    hreflangs: [...document.querySelectorAll('link[rel="alternate"][hreflang]')].map(l => l.hreflang + '=' + l.href),
    ogImage: (document.querySelector('meta[property="og:image"]') || {}).content || null,
    twitterCard: (document.querySelector('meta[name="twitter:card"]') || {}).content || null,
    ldTypes: ld,
    quickAnswerText: qa ? qa.innerText.replace(/\\s+/g, ' ').trim().slice(0, 1400) : null,
    quickAnswerTop: qaRect ? Math.round(qaRect.top + window.scrollY) : null,
    faqVisible: document.querySelectorAll('.faq details').length,
    resultsText: (document.getElementById('dimResults') || {}).innerText || '',
    scrollW: document.documentElement.scrollWidth, innerW: innerWidth,
    overflowX: document.documentElement.scrollWidth > innerWidth + 1,
  };
}"""


def run_local_server():
    from werkzeug.serving import make_server
    import app as A
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    return server


def main():
    import urllib.request
    server = None if LIVE else run_local_server()
    from playwright.sync_api import sync_playwright

    # plain HTTP checks for text endpoints
    for path, ct in (("/robots.txt", "text/plain"), ("/llms.txt", "text/plain")):
        with urllib.request.urlopen(BASE + path, timeout=30) as r:
            body = r.read().decode("utf-8")
            check("%s 200 text/plain" % path, r.status == 200 and ct in (r.headers.get("Content-Type") or ""),
                  r.headers.get("Content-Type"))
            if path == "/llms.txt":
                check("llms.txt has 29 structures / 16 verified / 13 Beta / $5 Launch Event",
                      all(s in body for s in ("29 (16 verified sellable + 13 Beta preview)", "$5 Launch Event")))
                check("llms.txt has no stale counts",
                      not any(s in body for s in ("100+", "102", "normally $7")))

    with sync_playwright() as p:
        browser = p.chromium.launch()

        # ---------------------------------------------------------- /dim-weight-calculator desktop
        errors, sink = [], []
        pg = browser.new_page(viewport={"width": 1440, "height": 1000})
        pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        pg.on("pageerror", lambda e: errors.append("pageerror: %s" % e))
        watch_events(pg, sink)
        resp = pg.goto(BASE + "/dim-weight-calculator", wait_until="networkidle", timeout=60000)
        pg.wait_for_selector("#dimResults .res-head", timeout=15000)
        pg.wait_for_timeout(700)
        st = pg.evaluate(JS_STATE)
        REPORT["calc_desktop"] = {"status": resp.status, **st, "events_on_load": list(sink), "errors": list(errors)}
        check("calc desktop 200", resp.status == 200, resp.status)
        check("calc jsonld WebApplication+FAQPage", st["ldTypes"] == ["WebApplication", "FAQPage"], st["ldTypes"])
        check("calc quick answer visible near top", bool(st["quickAnswerText"]) and st["quickAnswerTop"] < 900,
              st["quickAnswerTop"])
        check("calc quick answer has worked example", "840 ÷ 139 = 6.04" in (st["quickAnswerText"] or ""),
              st["quickAnswerText"])
        check("calc faq visible count >= 4", st["faqVisible"] >= 4, st["faqVisible"])
        check("calc hreflang 3 + canonical self",
              len(st["hreflangs"]) == 3 and st["canonical"] == "https://parceldie.com/dim-weight-calculator",
              st["canonical"])
        check("calc og:image + twitter summary_large_image",
              st["ogImage"] == "https://parceldie.com/static/og/parceldie-og.png"
              and st["twitterCard"] == "summary_large_image")
        check("calc passive load fires NO metrics event", errors == [] and sink == [], sink)
        check("calc no overflow / no console errors", not st["overflowX"] and not errors, errors)
        pg.screenshot(path=os.path.join(OUT_DIR, "01-calc-desktop-top.png"))
        pg.screenshot(path=os.path.join(OUT_DIR, "01-calc-desktop-full.png"), full_page=True)

        # real edit -> exactly one event with page=calculator
        sink_before = len(sink)
        pg.fill("#dimL", "340")
        pg.wait_for_timeout(1100)
        ev1 = sink[sink_before:]
        REPORT["calc_after_edit"] = {"events": ev1}
        check("calc edit fires dim_calc_completed once with page=calculator",
              len(ev1) == 1 and ev1[0].get("event") == "dim_calc_completed" and ev1[0].get("page") == "calculator",
              ev1)

        # resubmit same values -> dedupe (no new event)
        sink_before = len(sink)
        pg.click("#dimForm button[type=submit]")
        pg.wait_for_timeout(800)
        ev2 = sink[sink_before:]
        REPORT["calc_after_resubmit"] = {"events": ev2}
        check("calc identical resubmit does not double count", ev2 == [], ev2)

        # carrier select change -> another event
        sink_before = len(sink)
        pg.select_option("#carrier", "fedex")
        pg.wait_for_timeout(900)
        ev3 = sink[sink_before:]
        REPORT["calc_after_carrier"] = {"events": ev3}
        check("calc carrier change fires dim_calc_completed again",
              len(ev3) == 1 and ev3[0].get("page") == "calculator", ev3)

        # ---------------------------------------------------------- /dim-weight-calculator Korean
        errors_ko, sink_ko = [], []
        pk = browser.new_page(viewport={"width": 1440, "height": 1000})
        pk.on("console", lambda m: errors_ko.append(m.text) if m.type == "error" else None)
        pk.on("pageerror", lambda e: errors_ko.append("pageerror: %s" % e))
        watch_events(pk, sink_ko)
        rk = pk.goto(BASE + "/dim-weight-calculator?lang=ko", wait_until="networkidle", timeout=60000)
        pk.wait_for_selector("#dimResults .res-head", timeout=15000)
        pk.wait_for_timeout(600)
        stk = pk.evaluate(JS_STATE)
        REPORT["calc_ko_desktop"] = {"status": rk.status, **stk, "events_on_load": list(sink_ko), "errors": list(errors_ko)}
        check("calc ko 200 + lang ko + canonical ?lang=ko",
              rk.status == 200 and stk["lang"] == "ko"
              and stk["canonical"] == "https://parceldie.com/dim-weight-calculator?lang=ko", stk["canonical"])
        check("calc ko quick answer in Korean + no passive event + no errors",
              "한 줄 답" in (stk["quickAnswerText"] or "") and not sink_ko and not errors_ko
              and not stk["overflowX"], (sink_ko, errors_ko, stk["overflowX"]))
        pk.screenshot(path=os.path.join(OUT_DIR, "02-calc-ko-desktop-top.png"))

        # ---------------------------------------------------------- /sheet-calculator desktop
        errors_s, sink_s = [], []
        ps = browser.new_page(viewport={"width": 1440, "height": 1000})
        ps.on("console", lambda m: errors_s.append(m.text) if m.type == "error" else None)
        ps.on("pageerror", lambda e: errors_s.append("pageerror: %s" % e))
        watch_events(ps, sink_s)
        rs = ps.goto(BASE + "/sheet-calculator", wait_until="networkidle", timeout=60000)
        ps.wait_for_selector("#scStats", timeout=15000)
        ps.wait_for_timeout(700)
        sts = ps.evaluate(JS_STATE)
        REPORT["sheet_desktop"] = {"status": rs.status, **sts, "events_on_load": list(sink_s), "errors": list(errors_s)}
        check("sheet 200 + jsonld WebApplication+FAQPage", rs.status == 200 and sts["ldTypes"] == ["WebApplication", "FAQPage"], sts["ldTypes"])
        check("sheet quick answer visible with worked example",
              "77.78%" in (sts["quickAnswerText"] or "") and (sts["quickAnswerTop"] or 9999) < 700, sts["quickAnswerTop"])
        check("sheet faq visible count >= 4", sts["faqVisible"] >= 4, sts["faqVisible"])
        check("sheet no overflow / no console errors", not sts["overflowX"] and not errors_s, errors_s)
        ps.screenshot(path=os.path.join(OUT_DIR, "03-sheet-desktop-top.png"))
        ps.screenshot(path=os.path.join(OUT_DIR, "03-sheet-desktop-full.png"), full_page=True)

        # ---------------------------------------------------------- home wedge still intact
        errors_h, sink_h = [], []
        ph = browser.new_page(viewport={"width": 1440, "height": 1000})
        ph.on("console", lambda m: errors_h.append(m.text) if m.type == "error" else None)
        ph.on("pageerror", lambda e: errors_h.append("pageerror: %s" % e))
        watch_events(ph, sink_h)
        rh = ph.goto(BASE + "/", wait_until="networkidle", timeout=60000)
        ph.wait_for_timeout(1200)
        check("home passive load fires NO event", rh.status == 200 and sink_h == [], sink_h)
        ph.fill("#wCurL", "12")
        ph.wait_for_timeout(1300)
        REPORT["home_after_edit"] = {"events": list(sink_h), "errors": list(errors_h)}
        check("home wedge edit fires dim_calc_completed with page=home",
              len(sink_h) >= 1 and sink_h[-1].get("event") == "dim_calc_completed"
              and sink_h[-1].get("page") == "home", sink_h)
        check("home no console errors", not errors_h, errors_h)

        # ---------------------------------------------------------- mobile 390×844
        for label, path, sel in (("calc", "/dim-weight-calculator", "#dimResults .res-head"),
                                 ("sheet", "/sheet-calculator", "#scStats")):
            errors_m = []
            pm = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                  is_mobile=True, has_touch=True)
            pm.on("console", lambda m: errors_m.append(m.text) if m.type == "error" else None)
            pm.on("pageerror", lambda e: errors_m.append("pageerror: %s" % e))
            rm = pm.goto(BASE + path, wait_until="networkidle", timeout=60000)
            pm.wait_for_selector(sel, timeout=15000)
            pm.wait_for_timeout(600)
            stm = pm.evaluate(JS_STATE)
            REPORT["%s_mobile" % label] = {"status": rm.status, **stm, "errors": list(errors_m)}
            check("%s mobile 390 no overflow / no errors / quick answer" % label,
                  rm.status == 200 and not stm["overflowX"] and not errors_m and bool(stm["quickAnswerText"]),
                  (stm["overflowX"], errors_m, stm["quickAnswerText"]))
            pm.screenshot(path=os.path.join(OUT_DIR, "04-%s-mobile-390-top.png" % label))

        browser.close()

    failed = [c for c in CHECKS if not c["ok"]]
    REPORT["checks"] = CHECKS
    REPORT["passed"] = len(CHECKS) - len(failed)
    REPORT["failed"] = len(failed)
    out_json = os.path.join(OUT_DIR, "e2e-report-%s.json" % ("live" if LIVE else "local"))
    with open(out_json, "w", encoding="utf-8") as f:
        json.dump(REPORT, f, ensure_ascii=False, indent=1)
    print("\n%d/%d checks passed — report: %s" % (len(CHECKS) - len(failed), len(CHECKS), out_json))
    if server is not None:
        server.shutdown()
    sys.exit(0 if not failed else 1)


if __name__ == "__main__":
    main()
