"""Playwright verification + proof screenshots — 2026-12-29 mobile (390px) label overlap fix.

Checks on /dim-weight-calculator at 390x844 (en + ko) and 1440x900:
  * no label text rect overlaps inside #dimForm .field-label (padding "5 mm", tare hint, etc.);
  * no label / input overflows its column (scrollWidth <= clientWidth) and nothing crosses the viewport;
  * result table header words are never split mid-word (BILLABLE, INSIDE, WEIGHT...);
  * table fits its 324px container, zero horizontal page overflow;
  * desktop keeps the 2-column .dim-grid (mobile stacks to 1 column);
  * free API smoke: /api/dim/calculate returns dims_locked=true and no inner/outer/volume keys;
  * zero console / page errors.

Run local (serves the app on 127.0.0.1:5193):
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/capture_mobile_css_fix_2026_12_29.py
Run against the live site (screenshots + checks only):
  ... PARCELDIE_LIVE_BASE=https://parceldie.com python3 tests/capture_mobile_css_fix_2026_12_29.py
"""
import json
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-mobile-css-fix-2026-12-29")
os.makedirs(OUT_DIR, exist_ok=True)

LIVE = (os.environ.get("PARCELDIE_LIVE_BASE") or "").strip().rstrip("/")
PORT = 5193
LOCAL_BASE = "http://127.0.0.1:%d" % PORT

TMP = tempfile.mkdtemp(prefix="parceldie-mobilecss-capture-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(TMP, "capture.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "support@parceldie.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)
sys.path.insert(0, ROOT)

from playwright.sync_api import sync_playwright  # noqa: E402

UNLOCK_LABEL = "Unlock optimal box size & 1:1 dieline — $5 one-time"
UNLOCK_LABEL_KO = "최적 박스 치수 & 1:1 도면 잠금 해제 — $4 (VAT 포함) 1회 결제"
# optimal dims for the default /dim-weight-calculator payload — must never reach the free page
CALC_LEAK = ("343", "233", "132", "356.5", "236", "135", "13.5 × 9.17", "14.04 × 9.29",
             "L=343", "W=233", "H=132", "/dieline/")

RESULTS = []


def check(cond, msg):
    RESULTS.append((bool(cond), msg))
    print(("PASS " if cond else "FAIL ") + msg)


MEASURE_JS = r"""
() => {
  const doc = document.documentElement;
  const out = {};
  out.viewport = window.innerWidth;
  out.overflowX = Math.max(0, doc.scrollWidth - doc.clientWidth);
  const r = (e) => { const b = e.getBoundingClientRect(); return {x:+b.x.toFixed(1), y:+b.y.toFixed(1), w:+b.width.toFixed(1), h:+b.height.toFixed(1), r:+b.right.toFixed(1), b:+b.bottom.toFixed(1)}; };

  // 1. every .field-label: text-rect overlap pairs, overflow, containment
  out.labels = [];
  document.querySelectorAll('#dimForm .field-label').forEach((el, i) => {
    const texts = [];
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let tn;
    while ((tn = walker.nextNode())) {
      if (!tn.textContent.trim()) continue;
      const rg = document.createRange(); rg.selectNodeContents(tn);
      Array.from(rg.getClientRects()).forEach(rc => { if (rc.width > 0.2) texts.push({text: tn.textContent.trim().slice(0,40), x:+rc.x.toFixed(1), y:+rc.y.toFixed(1), r:+rc.right.toFixed(1), b:+rc.bottom.toFixed(1)}); });
    }
    const overlaps = [];
    for (let a = 0; a < texts.length; a++) for (let b = a+1; b < texts.length; b++) {
      const A = texts[a], B = texts[b];
      if (A.text === B.text) continue;
      const ox = Math.min(A.r, B.r) - Math.max(A.x, B.x);
      const oy = Math.min(A.b, B.b) - Math.max(A.y, B.y);
      if (ox > 0.5 && oy > 0.5) overlaps.push({a:A.text, b:B.text, ox:+ox.toFixed(1), oy:+oy.toFixed(1)});
    }
    const elb = el.getBoundingClientRect();
    const pb = el.parentElement.getBoundingClientRect();
    out.labels.push({i, text: el.textContent.trim().replace(/\s+/g,' '), h:+elb.height.toFixed(1),
      scrollW: el.scrollWidth, clientW: el.clientWidth,
      insideParent: elb.right <= pb.right + 0.5 && elb.left >= pb.left - 0.5, overlaps});
  });

  // 2. any form control or its field overflowing its column / the viewport
  out.fieldOverflow = [];
  document.querySelectorAll('#dimForm .dim-field, #dimForm input, #dimForm select').forEach(el => {
    const p = el.parentElement.getBoundingClientRect();
    const b = el.getBoundingClientRect();
    if (b.right > p.right + 0.5 || el.scrollWidth > el.clientWidth + 1) out.fieldOverflow.push({tag: el.tagName, id: el.id, cls: String(el.className).slice(0,30), right:+b.right.toFixed(1), pright:+p.right.toFixed(1), sw: el.scrollWidth, cw: el.clientWidth});
  });

  // 3. result table headers: any word broken across two lines?
  out.headers = [];
  document.querySelectorAll('#dimResults .res-cmp th').forEach(th => {
    const splits = [];
    const walker = document.createTreeWalker(th, NodeFilter.SHOW_TEXT);
    let tn;
    while ((tn = walker.nextNode())) {
      const txt = tn.textContent; const re = /\S+/g; let m;
      while ((m = re.exec(txt))) {
        const rg = document.createRange(); rg.setStart(tn, m.index); rg.setEnd(tn, m.index + m[0].length);
        const rects = Array.from(rg.getClientRects()).filter(x => x.width > 0.5);
        const ys = new Set(rects.map(x => Math.round(x.top)));
        if (ys.size > 1) splits.push({word: m[0], lines: ys.size});
      }
    }
    out.headers.push({text: th.textContent.trim(), w:+th.getBoundingClientRect().width.toFixed(1), scrollW: th.scrollWidth, clientW: th.clientWidth, splits});
  });
  out.cellOverflow = [];
  document.querySelectorAll('#dimResults .res-cmp td, #dimResults .res-cmp th').forEach(td => {
    if (td.scrollWidth > td.clientWidth + 1) out.cellOverflow.push({text: td.textContent.trim().slice(0,40), sw: td.scrollWidth, cw: td.clientWidth});
  });
  const tbl = document.querySelector('#dimResults .res-cmp');
  out.table = tbl ? {w:+tbl.getBoundingClientRect().width.toFixed(1), sw: tbl.scrollWidth, parentW:+tbl.parentElement.getBoundingClientRect().width.toFixed(1)} : null;

  // 4. anything painted past the viewport right edge inside the calculator card / results
  out.pastViewport = [];
  document.querySelectorAll('.calc-card *, #dimResults *').forEach(el => {
    const b = el.getBoundingClientRect();
    if (b.width > 0 && b.right > window.innerWidth + 0.5) out.pastViewport.push({tag: el.tagName, id: el.id, cls: String(el.className).slice(0,40), right:+b.right.toFixed(1)});
  });
  out.pastViewport = out.pastViewport.slice(0, 10);

  // 5. form columns (mobile 1, desktop 2)
  const grid = document.querySelector('#dimForm .dim-grid');
  out.dimGridCols = grid ? getComputedStyle(grid).gridTemplateColumns.split(' ').length : null;
  out.results = {
    btnText: (document.getElementById('dimUnlockBtn') || {}).textContent || null,
    hasTable: !!document.querySelector('#dimResults .res-cmp'),
    html: (document.getElementById('dimResults') || {}).innerHTML || '',
    links: Array.from(document.querySelectorAll('#dimResults a[href]')).map(a => a.getAttribute('href')),
  };
  return out;
}
"""


def run_local():
    import app as A
    from werkzeug.serving import make_server
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def wait_result(page):
    page.wait_for_selector("#dimResults .res-head", timeout=20000)
    page.wait_for_timeout(450)


def check_measure(m, tag, expect_cols, unlock_label=UNLOCK_LABEL):
    check(m["overflowX"] == 0, "%s: no horizontal overflow (overflowX=%spx)" % (tag, m["overflowX"]))
    bad_labels = [l for l in m["labels"] if l["overlaps"] or not l["insideParent"] or l["scrollW"] > l["clientW"] + 1]
    check(len(m["labels"]) >= 7 and not bad_labels, "%s: all %d field labels clean — no text overlap, no overflow (%s)"
          % (tag, len(m["labels"]), json.dumps(bad_labels, ensure_ascii=False)[:220]))
    check(not m["fieldOverflow"], "%s: no input/select overflows its column (%s)" % (tag, json.dumps(m["fieldOverflow"])[:220]))
    split_headers = [h for h in m["headers"] if h["splits"] or h["scrollW"] > h["clientW"] + 1]
    check(len(m["headers"]) == 4 and not split_headers, "%s: table headers intact, no mid-word breaks (%s)"
          % (tag, json.dumps(split_headers)[:220]))
    check(not m["cellOverflow"], "%s: no result table cell overflow (%s)" % (tag, json.dumps(m["cellOverflow"])[:200]))
    check(bool(m["table"]) and m["table"]["w"] <= m["table"]["parentW"] + 0.5 and m["table"]["sw"] <= m["table"]["parentW"] + 0.5,
          "%s: result table fits its container (%s)" % (tag, m["table"]))
    check(not m["pastViewport"], "%s: nothing painted past the viewport right edge (%s)" % (tag, json.dumps(m["pastViewport"])[:220]))
    check(m["dimGridCols"] == expect_cols, "%s: #dimForm .dim-grid has %s column(s)" % (tag, m["dimGridCols"]))
    res = m["results"]
    check(res["btnText"] and res["btnText"].strip() == unlock_label, "%s: free CTA is the unlock button (%r)" % (tag, (res["btnText"] or "").strip()))
    blob = res["html"] + " " + " ".join([h for h in res["links"] if h])
    leaks = [n for n in CALC_LEAK if n in blob]
    check(not leaks, "%s: no optimal dims / dieline link in the free result DOM (leaks=%s)" % (tag, leaks))


def capture(browser, base):
    # ---------- mobile 390 ----------
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="en-US", device_scale_factor=2, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m_: errs.append(m_.text) if m_.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/dim-weight-calculator", wait_until="domcontentloaded")
    wait_result(page)
    m = page.evaluate(MEASURE_JS)
    check_measure(m, "mobile 390 en", 1)
    check(not errs, "mobile 390 en: zero console/page errors (%s)" % errs[:2])

    # screenshot 1: the input card (all form fields)
    page.evaluate("() => { const e = document.querySelector('.calc-card'); window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 10); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, "calc-mobile-inputs-after.png"))
    # screenshot 2: the locked result
    page.evaluate("() => { const e = document.getElementById('dimResults'); window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 10); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, "calc-mobile-result-after.png"))

    # free API smoke — the same request the page sends, checked straight from the browser
    api = page.evaluate("""async () => {
      const p = {product:{L:330,W:220,H:120,unit:'mm'},weight:{value:900,unit:'g'},padding_mm:5,carrier:'ups_daily',board_t:1.5,box_style:'mailer-box'};
      const r = await fetch('/api/dim/calculate',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(p)});
      const j = await r.json();
      return {status: r.status, locked: j.dims_locked, snugKeys: Object.keys(j.snug || {}), body: JSON.stringify(j)};
    }""")
    bad_keys = [k for k in api["snugKeys"] if k in ("inner", "outer", "volumes", "inside", "outside", "dims")]
    leak_body = [n for n in CALC_LEAK if n in api["body"]]
    check(api["status"] == 200 and api["locked"] is True and not bad_keys and not leak_body,
          "free API smoke: 200, dims_locked=true, no inner/outer/volume keys, no optimal dims (keys=%s leak=%s)" % (api["snugKeys"], leak_body))
    ctx.close()

    # ---------- mobile 390 Korean ----------
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR", device_scale_factor=2, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m_: errs.append(m_.text) if m_.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/dim-weight-calculator?lang=ko", wait_until="domcontentloaded")
    wait_result(page)
    m = page.evaluate(MEASURE_JS)
    check_measure(m, "mobile 390 ko", 1, UNLOCK_LABEL_KO)
    check(not errs, "mobile 390 ko: zero console/page errors (%s)" % errs[:2])
    ctx.close()

    # ---------- desktop 1440 ----------
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US")
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m_: errs.append(m_.text) if m_.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/dim-weight-calculator", wait_until="domcontentloaded")
    wait_result(page)
    m = page.evaluate(MEASURE_JS)
    check_measure(m, "desktop 1440 en", 2)
    check(not errs, "desktop 1440 en: zero console/page errors (%s)" % errs[:2])
    page.evaluate("() => { const e = document.getElementById('dimResults'); window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - 70); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, "calc-desktop-after.png"))
    ctx.close()

    # ---------- home mobile 390 regression (untouched template, shared CSS) ----------
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="en-US", device_scale_factor=2, is_mobile=True, has_touch=True)
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m_: errs.append(m_.text) if m_.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/", wait_until="domcontentloaded")
    page.wait_for_timeout(800)
    ov = page.evaluate("() => Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth)")
    check(ov == 0 and not errs, "home mobile 390: no horizontal overflow (%spx), no console errors" % ov)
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
            capture(browser, base)
            browser.close()
    finally:
        if server is not None:
            server.shutdown()
    bad = [msg for ok, msg in RESULTS if not ok]
    print("\n%d checks, %d failed" % (len(RESULTS), len(bad)))
    report = {"base": base, "checks": len(RESULTS), "failed": bad, "screenshots": sorted(f for f in os.listdir(OUT_DIR) if f.endswith(".png"))}
    with open(os.path.join(OUT_DIR, "verification.json"), "w", encoding="utf-8") as fh:
        json.dump(report, fh, ensure_ascii=False, indent=1)
    if bad:
        for b in bad:
            print("  FAIL:", b)
        sys.exit(1)


if __name__ == "__main__":
    main()
