"""Playwright verification + proof screenshots for the ParcelDie DIM SEO blog (2026-12-28).

Checks, on desktop 1440×1000 and mobile 390×844, for `/blog` and article #1:
  * both pages load with HTTP 200 and the expected <h1>
  * every article link carries the calculator UTM link
  * Article JSON-LD (article) / Blog JSON-LD (index) parses, FAQ JSON-LD present on the article
  * no console errors / page errors and no horizontal overflow (document.scrollWidth <= innerWidth)
  * the forbidden stale strings (102, 100+, normally $7) are absent from the rendered page text
  * screenshots saved under downloads/parceldie-seo-blog-2026-12-28/

Run from products/dieline-mvp (live):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      PARCELDIE_LIVE_BASE=https://parceldie.com python3 tests/capture_blog_seo.py
Local (Flask dev server on 127.0.0.1:5099):
  PARCELDIE_LIVE_BASE=http://127.0.0.1:5099 python3 tests/capture_blog_seo.py
"""
import json
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-seo-blog-2026-12-28")
os.makedirs(OUT_DIR, exist_ok=True)

BASE = os.environ.get("PARCELDIE_LIVE_BASE", "https://parceldie.com").rstrip("/")

PAGES = [
    {"key": "blog", "path": "/blog",
     "h1": "DIM weight & right-sized box guides",
     "ld_types": ["Blog", "BreadcrumbList"]},
    {"key": "article-1", "path": "/blog/dimensional-weight-calculator-right-size-box",
     "h1": "Dimensional weight calculator: find the box size that drops your billable weight",
     "ld_types": ["Article", "BreadcrumbList", "FAQPage"]},
]

UTM_HREF = ("https://parceldie.com/dim-weight-calculator"
            "?utm_source=blog&utm_medium=seo&utm_campaign=dim-wedge")

JS_PAGE = """() => {
  const ld = [];
  for (const s of document.querySelectorAll('script[type="application/ld+json"]')) {
    try { ld.push(JSON.parse(s.textContent)['@type']); } catch (e) { ld.push('INVALID_JSON'); }
  }
  const utm = [...document.querySelectorAll('a[href]')]
    .filter(a => a.getAttribute('href') === %s).length;
  const text = document.body.innerText;
  return {
    title: document.title,
    h1: document.querySelector('h1') ? document.querySelector('h1').textContent.trim() : null,
    lang: document.documentElement.getAttribute('lang'),
    canonical: (document.querySelector('link[rel="canonical"]') || {}).href || null,
    ogType: (document.querySelector('meta[property="og:type"]') || {}).content || null,
    ldTypes: ld,
    utmCalculatorLinks: utm,
    exampleLabels: (text.match(/Example with made-up inputs/g) || []).length,
    stale102: text.includes('102'),
    stale100plus: text.includes('100+'),
    staleNormally7: text.includes('normally $7'),
    scrollW: document.documentElement.scrollWidth,
    innerW: innerWidth,
    overflowX: document.documentElement.scrollWidth > innerWidth + 1,
    docHeight: document.documentElement.scrollHeight,
    footerBlogLink: !!document.querySelector('footer a[href="/blog"]'),
  };
}""" % json.dumps(UTM_HREF)

JS_TABLES = """() => {
  const out = [];
  for (const el of document.querySelectorAll('.blog-body .table-scroll, .blog-body pre')) {
    out.push({tag: el.tagName, scrollW: el.scrollWidth, clientW: el.clientWidth,
              pageOverflow: el.getBoundingClientRect().right > innerWidth + 1});
  }
  return out;
}"""


def run_viewport(browser, name, width, height, mobile, report):
    for pg_def in PAGES:
        errors = []
        failed = []
        ctx_args = {"viewport": {"width": width, "height": height}}
        if mobile:
            ctx_args.update({"device_scale_factor": 2, "is_mobile": True, "has_touch": True})
        ctx = browser.new_context(**ctx_args)
        page = ctx.new_page()
        page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: errors.append("pageerror: %s" % e))
        page.on("requestfailed", lambda r: failed.append("%s %s" % (r.url, r.failure)))
        resp = page.goto(BASE + pg_def["path"], wait_until="networkidle", timeout=60000)
        page.wait_for_timeout(300)
        st = page.evaluate(JS_PAGE)
        st["status"] = resp.status if resp else None
        st["tables"] = page.evaluate(JS_TABLES)
        st["consoleErrors"] = list(errors)
        st["failedRequests"] = list(failed)
        st["url"] = BASE + pg_def["path"]
        report["%s_%s" % (name, pg_def["key"])] = st

        base_name = "%s-%d-%s" % (name, width, pg_def["key"])
        page.screenshot(path=os.path.join(OUT_DIR, base_name + "-top.png"))
        page.screenshot(path=os.path.join(OUT_DIR, base_name + "-full.png"), full_page=True)
        ctx.close()


def main():
    from playwright.sync_api import sync_playwright

    report = {"base": BASE, "out_dir": OUT_DIR}
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        run_viewport(b, "desktop", 1440, 1000, False, report)
        run_viewport(b, "mobile", 390, 844, True, report)
        b.close()

    checks = []

    def check(name, cond, detail=""):
        checks.append({"check": name, "ok": bool(cond), "detail": detail})

    for rk, r in report.items():
        if not isinstance(r, dict):
            continue
        pg_def = next((d for d in PAGES if rk.endswith(d["key"])), None)
        if pg_def is None:
            continue
        check("%s status 200" % rk, r["status"] == 200, str(r["status"]))
        check("%s h1" % rk, r["h1"] == pg_def["h1"], str(r["h1"]))
        check("%s lang=en" % rk, r["lang"] == "en", str(r["lang"]))
        check("%s canonical" % rk, (r["canonical"] or "").endswith(pg_def["path"]), str(r["canonical"]))
        check("%s og:type" % rk, r["ogType"] == ("article" if pg_def["key"].startswith("article") else "website"),
              str(r["ogType"]))
        check("%s json-ld types" % rk, r["ldTypes"] == pg_def["ld_types"], str(r["ldTypes"]))
        check("%s UTM calculator link" % rk, r["utmCalculatorLinks"] >= (1 if pg_def["key"] == "blog" else 2),
              str(r["utmCalculatorLinks"]))
        check("%s no console errors" % rk, r["consoleErrors"] == [], str(r["consoleErrors"]))
        check("%s no failed requests" % rk, r["failedRequests"] == [], str(r["failedRequests"]))
        check("%s no horizontal overflow" % rk, not r["overflowX"], "%s vs %s" % (r["scrollW"], r["innerW"]))
        check("%s tables/pre stay inside viewport" % rk,
              all(not t["pageOverflow"] for t in r["tables"]), str(r["tables"]))
        check("%s no stale strings" % rk,
              not (r["stale102"] or r["stale100plus"] or r["staleNormally7"]),
              "%s/%s/%s" % (r["stale102"], r["stale100plus"], r["staleNormally7"]))
        check("%s footer /blog link" % rk, r["footerBlogLink"], str(r["footerBlogLink"]))
        if pg_def["key"].startswith("article"):
            check("%s Example with made-up inputs labels" % rk, r["exampleLabels"] >= 2, str(r["exampleLabels"]))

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
