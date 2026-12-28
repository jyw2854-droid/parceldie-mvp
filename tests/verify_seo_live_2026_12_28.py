"""Live verification of the 2026-12-28 SEO/AEO/GEO release on https://parceldie.com.

Read-only GET checks; saves raw evidence + a JSON report under
downloads/parceldie-seo-aeo-geo-2026-12-28/.

Run: python3 tests/verify_seo_live_2026_12_28.py
"""
import html as html_mod
import io
import json
import os
import re
import sys
import time
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT = os.path.join(WORKSPACE, "downloads", "parceldie-seo-aeo-geo-2026-12-28")
os.makedirs(OUT, exist_ok=True)
BASE = "https://parceldie.com"
BLOG_SLUGS = [
    "dimensional-weight-calculator-right-size-box",
    "mailer-box-1-inch-too-big-ceiling-rounding",
    "ups-vs-fedex-vs-usps-dimensional-weight-same-box",
    "right-size-amazon-fba-box-product-size-cushion",
    "mailer-box-outside-dimensions-double-wall-dim-weight",
    "how-to-stop-paying-for-air-in-shipping-boxes",
    "fedex-dim-divisor-calculation-examples-ecommerce",
    "ups-retail-vs-daily-rate-dim-divisor-139-vs-166",
    "ecommerce-box-sizing-guide-right-size-shopify-amazon",
    "cosmetic-serum-dropper-box-dieline-guide",
    "bakery-window-cookie-treat-box-dieline-guide",
]
AI_AGENTS = ("Googlebot", "Bingbot", "GPTBot", "OAI-SearchBot", "ChatGPT-User",
             "PerplexityBot", "ClaudeBot", "Google-Extended")
RESULTS = []


def check(name, ok, detail=""):
    RESULTS.append({"name": name, "ok": bool(ok), "detail": str(detail)[:500]})
    print(("PASS " if ok else "FAIL ") + name + ((" :: " + str(detail)[:200]) if (not ok and detail) else ""))


def fetch(path, save=None, timeout=40):
    req = urllib.request.Request(BASE + path, headers={"User-Agent": "Mozilla/5.0 (compatible; ParcelDieSeoVerify/1.0)"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read()
        hdrs = dict(r.headers)
        if save:
            with open(os.path.join(OUT, save), "wb") as f:
                f.write(data)
        return r.status, hdrs, data


def jsonld(html):
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S)]


def main():
    # ---------- /llms.txt
    st, h, d = fetch("/llms.txt", "live-llms.txt")
    txt = d.decode("utf-8")
    check("live /llms.txt 200 + text/plain; charset=utf-8",
          st == 200 and "text/plain" in h.get("Content-Type", "") and "charset=utf-8" in h.get("Content-Type", ""),
          h.get("Content-Type"))
    check("live llms.txt facts (28 = 11+17, 86 templates, $5 Launch Event)",
          all(x in txt for x in ("29 (16 verified sellable + 13 Beta preview)", "86", "$5 Launch Event")))
    check("live llms.txt no stale strings", not any(x in txt for x in ("100+", "102", "normally $7")))
    for link in ("https://parceldie.com/dim-weight-calculator", "https://parceldie.com/sheet-calculator",
                 "https://parceldie.com/blog", "https://parceldie.com/templates"):
        check("live llms link %s" % link, link in txt)
    check("live llms links all 11 blog posts", all(("%s/blog/%s" % (BASE, s)) in txt for s in BLOG_SLUGS))

    # ---------- /robots.txt
    st, h, d = fetch("/robots.txt", "live-robots.txt")
    rb = d.decode("utf-8")
    check("live /robots.txt 200", st == 200)
    for ua in AI_AGENTS:
        check("live robots group %s" % ua, ("User-agent: %s" % ua) in rb)
    check("live robots Sitemap + /api/admin disallowed",
          ("Sitemap: %s/sitemap.xml" % BASE) in rb and "Disallow: /api/admin" in rb)

    # ---------- sitemap
    st, h, d = fetch("/sitemap.xml", "live-sitemap.xml")
    sm = d.decode("utf-8")
    root = ET.fromstring(sm)
    ns = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9", "xhtml": "http://www.w3.org/1999/xhtml"}
    urls = root.findall("sm:url", ns)
    locs = [u.find("sm:loc", ns).text for u in urls]
    lastmods = sorted({u.find("sm:lastmod", ns).text for u in urls})
    check("live sitemap valid XML, %d URLs, unique" % len(locs), len(locs) == len(set(locs)) and len(locs) > 200, len(locs))
    check("live sitemap lastmod not dynamic today (multiple real dates, none after 2026-12-28)",
          len(lastmods) >= 2 and all(x <= "2026-12-28" for x in lastmods), lastmods)
    for p in ("/dim-weight-calculator", "/dim-weight-calculator?lang=ko", "/sheet-calculator",
              "/sheet-calculator?lang=ko", "/blog", "/dielines", "/pricing", "/reviews"):
        check("live sitemap includes %s" % p, BASE + p in locs)
    calc_u = [u for u in urls if u.find("sm:loc", ns).text == BASE + "/dim-weight-calculator?lang=ko"][0]
    alts = {(l.get("hreflang"), l.get("href")) for l in calc_u.findall("xhtml:link", ns)}
    check("live sitemap ko calculator alternates",
          alts == {("en", BASE + "/dim-weight-calculator"), ("ko", BASE + "/dim-weight-calculator?lang=ko"),
                   ("x-default", BASE + "/dim-weight-calculator")}, alts)

    # ---------- calculator pages (EN + KO) and sheet pages
    for path, key, lang, url_path in (
            ("/dim-weight-calculator", "calc", "en", "/dim-weight-calculator"),
            ("/dim-weight-calculator?lang=ko", "calc-ko", "ko", "/dim-weight-calculator?lang=ko"),
            ("/sheet-calculator", "sheet", "en", "/sheet-calculator"),
            ("/sheet-calculator?lang=ko", "sheet-ko", "ko", "/sheet-calculator?lang=ko")):
        st, h, d = fetch(path, "live-%s.html" % key)
        html = d.decode("utf-8")
        blocks = jsonld(html)
        types = [b.get("@type") for b in blocks]
        check("live %s 200 jsonld=%s" % (path, types), st == 200 and types == ["WebApplication", "FAQPage"], types)
        wa, faq = blocks
        check("live %s WebApplication url/lang/offers" % path,
              wa.get("url") == BASE + url_path and wa.get("inLanguage") == lang
              and wa.get("offers", {}).get("price") == "0" and wa.get("isAccessibleForFree") is True)
        visible = [html_mod.unescape(s) for s in re.findall(r"<summary>(.*?)</summary>", html, re.S)]
        check("live %s FAQ questions match visible FAQ (%d)" % (path, len(faq["mainEntity"])),
              all(q["name"] in visible for q in faq["mainEntity"]) and len(visible) >= 4)
        check("live %s canonical self" % path, ('<link rel="canonical" href="%s%s">' % (BASE, url_path)) in html)
        check("live %s hreflang en/ko/x-default" % path,
              len(re.findall(r'<link rel="alternate" hreflang="(?:en|ko|x-default)"', html)) == 3)
        check("live %s quick-answer block" % path, 'id="quick-answer"' in html)
        check("live %s og:image + twitter summary_large_image" % path,
              '<meta property="og:image" content="%s/static/og/parceldie-og.png">' % BASE in html
              and '<meta name="twitter:card" content="summary_large_image">' in html)

    # ---------- blog JSON-LD
    st, h, d = fetch("/blog", "live-blog.html")
    btypes = [b.get("@type") for b in jsonld(d.decode("utf-8"))]
    check("live /blog jsonld %s" % btypes, st == 200 and btypes == ["Blog", "BreadcrumbList"])
    for slug in BLOG_SLUGS:
        st, h, d = fetch("/blog/%s" % slug, "live-blog-%s.html" % slug)
        blocks = jsonld(d.decode("utf-8"))
        check("live /blog/%s JSON-LD Article+Breadcrumb+FAQ" % slug,
              [b.get("@type") for b in blocks] == ["Article", "BreadcrumbList", "FAQPage"]
              and blocks[0].get("datePublished") == "2026-12-28")
        check("live /blog/%s og image" % slug,
              '%s/static/og/parceldie-og.png' % BASE in d.decode("utf-8"))

    # ---------- OG image
    st, h, d = fetch("/static/og/parceldie-og.png", "live-og-image.png")
    from PIL import Image
    img = Image.open(io.BytesIO(d))
    check("live og:image 200 image/png 1200x630",
          st == 200 and h.get("Content-Type", "").startswith("image/png") and img.size == (1200, 630), (st, img.size))

    # ---------- /templates alias
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *a, **k):
            return None
    try:
        op = urllib.request.build_opener(NoRedirect)
        op.open(BASE + "/templates", timeout=30)
        check("live /templates 301", False, "no redirect")
    except urllib.error.HTTPError as e:
        check("live /templates 301 to /dielines?view=templates",
              e.code == 301 and e.headers.get("Location") == "/dielines?view=templates",
              (e.code, e.headers.get("Location")))

    # ---------- JS assets contain the tracking wiring
    st, h, d = fetch("/static/js/calculator.js")
    cjs = d.decode("utf-8")
    check("live calculator.js has dim_calc_completed + page: 'calculator' + run(false)",
          "dim_calc_completed" in cjs and "page: 'calculator'" in cjs and "run(false);" in cjs)
    st, h, d = fetch("/static/js/wedge.js")
    check("live wedge.js has page: 'home'", "page: 'home'" in d.decode("utf-8"))

    failed = [r for r in RESULTS if not r["ok"]]
    report = {"verified_at": time.strftime("%Y-%m-%d %H:%M:%S %Z"), "base": BASE,
              "passed": len(RESULTS) - len(failed), "failed": len(failed), "results": RESULTS}
    with open(os.path.join(OUT, "live-verify-report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=1)
    print("\n%d/%d live checks passed — report: %s" % (len(RESULTS) - len(failed), len(RESULTS),
                                                         os.path.join(OUT, "live-verify-report.json")))
    sys.exit(0 if not failed else 1)


if __name__ == "__main__":
    main()
