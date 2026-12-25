"""Playwright verification + proof screenshots for the DIM savings wedge home pivot (2026-12-25).

Checks, on desktop 1440×1000 and mobile 390×844:
  * new hero headline + subheadline are above the fold
  * the default example (10×8×5 box, 7×5×2.5 product, 0.8 lb) shows estimated savings with no typing
  * no console errors / page errors / horizontal overflow
  * no layout overlaps in the hero
  * changing an input recalculates live and fires dim_calc_completed (and nothing on passive load)
  * mm ↔ in toggle converts values
  * clicking the CTA fires dim_open_optimal_dieline and opens /dieline/mailer-box with the exact
    optimal inside dimensions pre-filled (7.5 × 5.5 × 3 in) and a rendered 2D dieline

Run from products/dieline-mvp:
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \\
      PARCELDIE_LIVE_BASE=https://parceldie.com python3 tests/capture_dim_wedge.py
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-dim-wedge-2026-12-25")
os.makedirs(OUT_DIR, exist_ok=True)

BASE = os.environ.get("PARCELDIE_LIVE_BASE", "https://parceldie.com").rstrip("/")
HOME = BASE + "/"

HEADLINE = "Your box is 1 inch too big. That's costing you on every shipment."

# Elements checked pairwise for overlaps inside the hero (visible ones only).
OVERLAP_SELECTORS = [
    ".hero-wedge h1", ".hero-wedge .lede", ".hero-wedge .hero-cta",
    "#wedgeForm .wedge-topline", "#wedgeForm fieldset:nth-of-type(1)",
    "#wedgeForm fieldset:nth-of-type(2)", "#wedgeForm fieldset:nth-of-type(3)",
    "#wedgeCta", ".wedge-cmp", ".wedge-verdict",
]

JS_OVERLAPS = """(sels) => {
  const boxes = [];
  for (const s of sels) {
    for (const el of document.querySelectorAll(s)) {
      const r = el.getBoundingClientRect();
      if (r.width < 2 || r.height < 2) continue;
      if (r.bottom < 0 || r.top > innerHeight * 12) continue; // far below viewport: skip
      boxes.push({sel: s, x: r.left, y: r.top + scrollY, w: r.width, h: r.height});
    }
  }
  const hits = [];
  for (let i = 0; i < boxes.length; i++) {
    for (let j = i + 1; j < boxes.length; j++) {
      const a = boxes[i], b = boxes[j];
      const ox = Math.min(a.x + a.w, b.x + b.w) - Math.max(a.x, b.x);
      const oy = Math.min(a.y + a.h, b.y + b.h) - Math.max(a.y, b.y);
      if (ox > 2 && oy > 2) hits.push([a.sel, b.sel, Math.round(ox), Math.round(oy)]);
    }
  }
  return hits;
}"""

JS_HERO = """() => {
  const q = (s) => document.querySelector(s);
  const rect = (el) => { if (!el) return null; const r = el.getBoundingClientRect(); return {top: Math.round(r.top), bottom: Math.round(r.bottom), left: Math.round(r.left), right: Math.round(r.right), width: Math.round(r.width), height: Math.round(r.height)}; };
  const h1 = q('.hero-wedge h1'), lede = q('.hero-wedge .lede'), card = q('#dim-calculator');
  const res = q('#wedgeResults');
  const cta = q('#wedgeCta');
  const val = (id) => { const e = document.getElementById(id); return e ? e.value : null; };
  return {
    viewport: {w: innerWidth, h: innerHeight},
    headline: h1 ? h1.textContent.trim() : null,
    headlineRect: rect(h1), ledeRect: rect(lede), cardRect: rect(card),
    headlineAboveFold: !!(h1 && h1.getBoundingClientRect().bottom <= innerHeight),
    ledeAboveFold: !!(lede && lede.getBoundingClientRect().bottom <= innerHeight),
    resultsText: res ? res.innerText.replace(/\\s+/g, ' ').trim().slice(0, 700) : null,
    resultsVisible: !!(res && res.getBoundingClientRect().height > 40),
    ctaText: cta ? cta.textContent.trim() : null,
    ctaHref: cta ? cta.getAttribute('href') : null,
    inputs: {wProdL: val('wProdL'), wProdW: val('wProdW'), wProdH: val('wProdH'), wWeight: val('wWeight'),
             wWeightUnit: val('wWeightUnit'),
             wCurL: val('wCurL'), wCurW: val('wCurW'), wCurH: val('wCurH'), wMonthly: val('wMonthly'),
             wRate: val('wRate'), wDivisor: val('wDivisor'), wClearance: val('wClearance'), wStyle: val('wStyle')},
    unitActive: (q('#dim-calculator .seg-btn.is-active') || {}).getAttribute ? q('#dim-calculator .seg-btn.is-active').getAttribute('data-wunit') : null,
    scrollW: document.documentElement.scrollWidth, innerW: innerWidth,
    overflowX: document.documentElement.scrollWidth > innerWidth + 1,
    docHeight: document.documentElement.scrollHeight,
    footerBadges: document.querySelectorAll('.footer-featured > a').length,
  };
}"""


def _watch_events(page, sink):
    def on_req(req):
        if "/api/metrics/event" in req.url and req.method == "POST":
            try:
                sink.append(json.loads(req.post_data or "{}").get("event"))
            except Exception:
                sink.append("<unparsed>")
    page.on("request", on_req)


def run_desktop(browser, report):
    sink = []
    errors = []
    pg = browser.new_page(viewport={"width": 1440, "height": 1000})
    pg.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pg.on("pageerror", lambda e: errors.append("pageerror: %s" % e))
    _watch_events(pg, sink)
    pg.goto(HOME, wait_until="networkidle", timeout=60000)
    pg.wait_for_selector("#wedgeResults .wedge-verdict", timeout=15000)
    pg.wait_for_timeout(600)
    st = pg.evaluate(JS_HERO)
    st["overlaps"] = pg.evaluate(JS_OVERLAPS, OVERLAP_SELECTORS)
    st["consoleErrors"] = list(errors)
    st["eventsOnPassiveLoad"] = list(sink)
    report["desktop_home"] = st
    pg.screenshot(path=os.path.join(OUT_DIR, "desktop-1440-hero.png"))
    pg.screenshot(path=os.path.join(OUT_DIR, "desktop-1440-full.png"), full_page=True)

    # ---- live recalculation on a real input change
    sink_before = len(sink)
    pg.fill("#wCurL", "12")
    pg.wait_for_function(
        "() => /\\$4\\.00\\/order|2 lb billable/.test(document.getElementById('wedgeResults').innerText)",
        timeout=10000)
    pg.wait_for_timeout(500)
    after = pg.evaluate(JS_HERO)
    report["desktop_after_edit"] = {
        "resultsText": after["resultsText"], "ctaText": after["ctaText"], "ctaHref": after["ctaHref"],
        "eventsAfterEdit": sink[sink_before:],
    }
    pg.screenshot(path=os.path.join(OUT_DIR, "desktop-1440-after-edit.png"))

    # ---- unit toggle mm ↔ in (converts fields + rate, recalculates)
    sink_before = len(sink)
    pg.click('#dim-calculator .seg-btn[data-wunit="mm"]')
    pg.wait_for_function("() => /\\d+ mm inside/.test(document.getElementById('wedgeResults').innerText)", timeout=10000)
    pg.wait_for_timeout(500)
    mm = pg.evaluate(JS_HERO)
    report["desktop_after_unit_mm"] = {
        "inputs": mm["inputs"], "unitActive": mm["unitActive"], "resultsText": mm["resultsText"][:400],
        "ctaHref": mm["ctaHref"], "events": sink[sink_before:],
    }
    pg.screenshot(path=os.path.join(OUT_DIR, "desktop-1440-unit-mm.png"))
    pg.close()

    # ---- fresh page: click CTA into the generator
    sink2 = []
    errors2 = []
    pg2 = browser.new_page(viewport={"width": 1440, "height": 1000})
    pg2.on("console", lambda m: errors2.append(m.text) if m.type == "error" else None)
    pg2.on("pageerror", lambda e: errors2.append("pageerror: %s" % e))
    _watch_events(pg2, sink2)
    pg2.goto(HOME, wait_until="networkidle", timeout=60000)
    pg2.wait_for_selector("#wedgeResults .wedge-verdict", timeout=15000)
    href = pg2.get_attribute("#wedgeCta", "href")
    pg2.click("#wedgeCta")
    pg2.wait_for_url("**/dieline/mailer-box?**", timeout=30000)
    pg2.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg'); }",
        timeout=40000)
    pg2.wait_for_timeout(800)
    gen = pg2.evaluate("""() => {
      const g = (id) => { const e = document.getElementById(id); return e ? e.value : null; };
      const act = document.querySelector('.seg-unit .seg-btn.is-active');
      return {
        url: location.pathname + location.search,
        inputL: g('inputL'), inputW: g('inputW'), inputH: g('inputH'),
        unitActive: act ? act.getAttribute('data-unit') : null,
        board: (document.getElementById('boardSelect') || {}).value || null,
        svgRendered: !!document.querySelector('#dielineSvg svg'),
        docSig: document.getElementById('dielineSvg').getAttribute('data-signature'),
        consoleErrors: 0,
      };
    }""")
    gen["consoleErrors"] = list(errors2)
    gen["ctaHrefClicked"] = href
    gen["events"] = list(sink2)
    report["desktop_generator"] = gen
    pg2.screenshot(path=os.path.join(OUT_DIR, "desktop-1440-generator-prefilled.png"))
    pg2.close()


def run_mobile(browser, report):
    errors = []
    sink = []
    pm = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                          is_mobile=True, has_touch=True)
    pm.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
    pm.on("pageerror", lambda e: errors.append("pageerror: %s" % e))
    _watch_events(pm, sink)
    pm.goto(HOME, wait_until="networkidle", timeout=60000)
    pm.wait_for_selector("#wedgeResults .wedge-verdict", timeout=15000)
    pm.wait_for_timeout(600)
    st = pm.evaluate(JS_HERO)
    st["overlaps"] = pm.evaluate(JS_OVERLAPS, OVERLAP_SELECTORS)
    st["consoleErrors"] = list(errors)
    st["eventsOnPassiveLoad"] = list(sink)
    report["mobile_home"] = st
    pm.screenshot(path=os.path.join(OUT_DIR, "mobile-390-hero.png"))
    pm.screenshot(path=os.path.join(OUT_DIR, "mobile-390-full.png"), full_page=True)

    pm.locator("#dim-calculator").scroll_into_view_if_needed()
    pm.wait_for_timeout(300)
    pm.locator("#dim-calculator").screenshot(path=os.path.join(OUT_DIR, "mobile-390-calculator.png"))

    pm.click("#wedgeCta")
    pm.wait_for_url("**/dieline/mailer-box?**", timeout=30000)
    pm.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg'); }",
        timeout=40000)
    pm.wait_for_timeout(800)
    gen = pm.evaluate("""() => {
      const g = (id) => { const e = document.getElementById(id); return e ? e.value : null; };
      const act = document.querySelector('.seg-unit .seg-btn.is-active');
      return {url: location.pathname + location.search, inputL: g('inputL'), inputW: g('inputW'), inputH: g('inputH'),
              unitActive: act ? act.getAttribute('data-unit') : null,
              svgRendered: !!document.querySelector('#dielineSvg svg'),
              overflowX: document.documentElement.scrollWidth > innerWidth + 1};
    }""")
    gen["consoleErrors"] = list(errors)
    gen["events"] = list(sink)
    report["mobile_generator"] = gen
    pm.screenshot(path=os.path.join(OUT_DIR, "mobile-390-generator-prefilled.png"))
    pm.close()


def main():
    from playwright.sync_api import sync_playwright
    report = {"base": BASE, "out_dir": OUT_DIR}
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        run_desktop(b, report)
        run_mobile(b, report)
        b.close()

    # ---- assertions (exit non-zero when a check fails)
    checks = []

    def check(name, cond, detail=""):
        checks.append({"check": name, "ok": bool(cond), "detail": detail})

    d = report["desktop_home"]
    check("desktop headline exact", d["headline"] == HEADLINE, d["headline"])
    check("desktop headline above fold", d["headlineAboveFold"], str(d["headlineRect"]))
    check("desktop subheadline above fold", d["ledeAboveFold"], str(d["ledeRect"]))
    check("desktop default savings visible without typing",
          "estimated savings" in (d["resultsText"] or "").lower()
          and "1 lb billable weight" in (d["resultsText"] or "")
          and "$2.00/order" in (d["resultsText"] or "")
          and "$1,000.00/month" in (d["resultsText"] or ""))
    check("desktop default inputs",
          d["inputs"]["wProdL"] == "7" and d["inputs"]["wCurL"] == "10" and d["inputs"]["wCurH"] == "5"
          and d["inputs"]["wWeight"] == "0.8" and d["inputs"]["wMonthly"] == "500", str(d["inputs"]))
    check("desktop CTA label + href",
          d["ctaText"] == "Open Optimal Dieline (7.5 × 5.5 × 3 in) — Free 3D Preview"
          and d["ctaHref"].startswith("/dieline/mailer-box?l=7.5&w=5.5&h=3&unit=in"), str(d["ctaHref"]))
    check("desktop no horizontal overflow", not d["overflowX"], "%s vs %s" % (d["scrollW"], d["innerW"]))
    check("desktop no hero overlaps", d["overlaps"] == [], str(d["overlaps"]))
    check("desktop 0 console errors", d["consoleErrors"] == [], str(d["consoleErrors"]))
    check("passive load fires no dim_calc_completed", d["eventsOnPassiveLoad"] == [], str(d["eventsOnPassiveLoad"]))
    check("desktop 6 footer badges", d["footerBadges"] == 6, str(d["footerBadges"]))

    e = report["desktop_after_edit"]
    check("edit recalculates live", "2 lb billable" in e["resultsText"] and "$4.00/order" in e["resultsText"])
    check("edit fires dim_calc_completed once", e["eventsAfterEdit"] == ["dim_calc_completed"], str(e["eventsAfterEdit"]))

    m = report["desktop_after_unit_mm"]
    check("mm toggle converts fields", m["unitActive"] == "mm" and m["inputs"]["wCurL"] == "304.8"
          and m["inputs"]["wWeightUnit"] == "kg" and m["inputs"]["wWeight"] == "0.363", str(m["inputs"]))
    check("mm toggle updates CTA", "unit=mm" in (m["ctaHref"] or ""), str(m["ctaHref"]))
    check("mm toggle fires a calc completion", "dim_calc_completed" in m["events"], str(m["events"]))

    g = report["desktop_generator"]
    check("CTA navigates to generator", "/dieline/mailer-box?" in g["url"], g["url"])
    check("generator pre-filled L/W/H inches", g["inputL"] == "7.5" and g["inputW"] == "5.5" and g["inputH"] == "3",
          "%s/%s/%s" % (g["inputL"], g["inputW"], g["inputH"]))
    check("generator unit toggle in", g["unitActive"] == "in", str(g["unitActive"]))
    check("generator 2D dieline rendered", g["svgRendered"], str(g["svgRendered"]))
    check("generator 0 console errors", g["consoleErrors"] == [], str(g["consoleErrors"]))
    check("CTA click fires dim_open_optimal_dieline", "dim_open_optimal_dieline" in g["events"], str(g["events"]))

    mo = report["mobile_home"]
    check("mobile headline exact", mo["headline"] == HEADLINE, mo["headline"])
    check("mobile headline above fold", mo["headlineAboveFold"], str(mo["headlineRect"]))
    check("mobile subheadline above fold", mo["ledeAboveFold"], str(mo["ledeRect"]))
    check("mobile default savings visible",
          "estimated savings" in (mo["resultsText"] or "").lower()
          and "$2.00/order" in (mo["resultsText"] or ""))
    check("mobile no horizontal overflow", not mo["overflowX"], "%s vs %s" % (mo["scrollW"], mo["innerW"]))
    check("mobile no hero overlaps", mo["overlaps"] == [], str(mo["overlaps"]))
    check("mobile 0 console errors", mo["consoleErrors"] == [], str(mo["consoleErrors"]))

    mg = report["mobile_generator"]
    check("mobile generator pre-filled", mg["inputL"] == "7.5" and mg["inputW"] == "5.5" and mg["inputH"] == "3",
          "%s/%s/%s" % (mg["inputL"], mg["inputW"], mg["inputH"]))
    check("mobile generator dieline rendered", mg["svgRendered"])
    check("mobile generator 0 console errors", mg["consoleErrors"] == [], str(mg["consoleErrors"]))
    check("mobile generator no overflow", not mg["overflowX"])
    check("mobile CTA click fires dim_open_optimal_dieline", "dim_open_optimal_dieline" in mg["events"], str(mg["events"]))

    report["checks"] = checks
    report["passed"] = sum(1 for c in checks if c["ok"])
    report["failed"] = [c for c in checks if not c["ok"]]
    with open(os.path.join(OUT_DIR, "capture-report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps({"passed": report["passed"], "total": len(checks), "failed": report["failed"],
                      "out_dir": OUT_DIR}, ensure_ascii=False, indent=2))
    if report["failed"]:
        sys.exit(1)


if __name__ == "__main__":
    main()
