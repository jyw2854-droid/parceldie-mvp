"""Playwright verification + proof screenshots — 2026-12-30 Chairman Directive #3.

"Irresistible payback + zero-risk proof" at every ParcelDie pay button:
  * break-even payback line inside #dimProof / #buyProof / #payProof
    (ceil(pass price / $ saved per order) parcels; EN $5, KR $4 incl. VAT);
  * zero-risk guarantee line (same scope as the existing /refund 14-day file-defect
    guarantee) linked to /refund;
  * direct links to the EXISTING free fixed-size layered sample file
    (/api/sample/mailer-box-layered.svg | .pdf — 200 × 150 × 50 mm mailer box).

Screenshots written to downloads/parceldie-payback-2026-12-30/:
  calc-paywall-mobile.png · pricing-buy-desktop.png (+ KO / dialog / mobile extras)

Run local:
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \\
      python3 tests/capture_payback_2026_12_30.py
Run against the live site (read-only, no Buy click):
  ... PARCELDIE_LIVE_BASE=https://parceldie.com python3 tests/capture_payback_2026_12_30.py
"""
import json
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-payback-2026-12-30")
os.makedirs(OUT_DIR, exist_ok=True)

LIVE = (os.environ.get("PARCELDIE_LIVE_BASE") or "").strip().rstrip("/")
PORT = 5196
LOCAL_BASE = "http://127.0.0.1:%d" % PORT

TMP = tempfile.mkdtemp(prefix="parceldie-payback-capture-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(TMP, "capture.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "support@parceldie.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)
sys.path.insert(0, ROOT)

from playwright.sync_api import sync_playwright  # noqa: E402

GUARANTEE_EN = "File won't open at your print shop? Full refund or free fix within 14 days."
GUARANTEE_KO = "인쇄소에서 파일 안 열리면 14일 안에 무료 수정 또는 전액 환불."
SAMPLE_SVG = "/api/sample/mailer-box-layered.svg"
SAMPLE_PDF = "/api/sample/mailer-box-layered.pdf"
EXAMPLE_EN = "$2/order · $1,000/mo @ 500 orders"
EXAMPLE_KO = "$2/주문 · $1,000/월 @ 500건"
# optimal dims for the default /dim-weight-calculator payload — must never reach the free page
CALC_LEAK = ("343", "233", "132", "356.5", "236", "135", "13.5 × 9.17", "14.04 × 9.29",
             "L=343", "W=233", "H=132", "/dieline/")
NOTICE_EN = ("$5 Launch Event price — a regional discount is applied automatically at checkout by "
             "billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay.")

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


LAYOUT_JS = r"""
() => {
  const doc = document.documentElement;
  const out = { overflowX: Math.max(0, doc.scrollWidth - doc.clientWidth), vw: window.innerWidth };
  const box = (e) => { if (!e) return null; const b = e.getBoundingClientRect(); return {top:+b.top.toFixed(1), bottom:+b.bottom.toFixed(1), left:+b.left.toFixed(1), right:+b.right.toFixed(1), w:+b.width.toFixed(1), h:+b.height.toFixed(1)}; };
  const txt = (id) => { const e = document.getElementById(id); return e ? (e.innerText || e.textContent || '') : null; };
  const links = (root) => root ? Array.from(root.querySelectorAll('a[href]')).map(a => a.getAttribute('href')) : [];
  const proof = document.getElementById('dimProof');
  const btn = document.getElementById('dimUnlockBtn');
  const actions = document.getElementById('dimActions');
  out.calc = proof ? {
    proofText: proof.innerText || proof.textContent || '',
    paybackText: txt('dimProofPayback'),
    guaranteeText: txt('dimProofGuarantee'),
    sampleText: txt('dimProofSample'),
    savingsText: txt('dimProofSavings'),
    formatText: txt('dimProofFormat'),
    proofLinks: links(proof),
    proof: box(proof), btn: box(btn), actions: box(actions),
    proofInActions: !!(actions && proof && actions.contains(proof)),
    btnText: btn ? btn.textContent.trim() : null,
    resultHtml: (document.getElementById('dimResults') || {}).innerHTML || '',
    resultLinks: Array.from(document.querySelectorAll('#dimResults a[href]')).map(a => a.getAttribute('href')),
    savingsBox: box(document.querySelector('#dimResults .res-savings')),
  } : null;
  out.pastViewport = [];
  document.querySelectorAll('#dimResults *, #dimForm *, .buy-proof *, .tier-card *').forEach(el => {
    const b = el.getBoundingClientRect();
    if (b.width > 0 && b.right > window.innerWidth + 0.5) out.pastViewport.push({tag: el.tagName, id: el.id, cls: String(el.className).slice(0,40), right:+b.right.toFixed(1)});
  });
  out.pastViewport = out.pastViewport.slice(0, 8);
  const bp = document.getElementById('buyProof');
  const buy = document.querySelector('.js-buy[data-tier="single"]');
  out.pricing = bp ? {
    text: bp.innerText || bp.textContent || '',
    paybackText: txt('buyProofPayback'), guaranteeText: txt('buyProofGuarantee'), sampleText: txt('buyProofSample'),
    links: links(bp), box: box(bp), buyBox: box(buy),
    proofBeforeBuy: !!(bp && buy && (bp.compareDocumentPosition(buy) & Node.DOCUMENT_POSITION_FOLLOWING)),
    reassureBeforeBuy: !!document.querySelector('.tier-card .buy-reassure + .js-buy[data-tier="single"]'),
    html: bp.innerHTML,
  } : null;
  const pp = document.getElementById('payProof');
  const tiers = document.querySelector('.pay-tiers');
  out.dialog = pp ? {
    text: (pp.innerText || pp.textContent || ''),
    paybackText: txt('payProofPayback'), guaranteeText: txt('payProofGuarantee'), sampleText: txt('payProofSample'),
    links: links(pp),
    beforeTiers: !!(pp && tiers && (pp.compareDocumentPosition(tiers) & Node.DOCUMENT_POSITION_FOLLOWING)),
    box: box(pp),
  } : null;
  return out;
}
"""


def check_common(m, tag):
    check(m["overflowX"] == 0, "%s: no horizontal page overflow (overflowX=%spx)" % (tag, m["overflowX"]))
    check(not m["pastViewport"], "%s: nothing painted past the viewport right edge (%s)" % (tag, json.dumps(m["pastViewport"])[:220]))


def check_calc_new(m, tag, ko=False):
    c = m["calc"]
    check(c is not None, "%s: #dimProof block exists in the locked card" % tag)
    if not c:
        return
    g = GUARANTEE_KO if ko else GUARANTEE_EN
    check(g in (c["guaranteeText"] or ""), "%s: zero-risk guarantee line shown in the proof (%r)" % (tag, (c["guaranteeText"] or "")[:90]))
    check(("/refund?lang=ko" if ko else "/refund") in c["proofLinks"], "%s: guarantee links to /refund (%s)" % (tag, c["proofLinks"]))
    check(SAMPLE_SVG in c["proofLinks"] and SAMPLE_PDF in c["proofLinks"],
          "%s: direct links to the existing free layered sample SVG + PDF (%s)" % (tag, c["proofLinks"]))
    check(c["proof"]["bottom"] <= c["btn"]["top"] + 1, "%s: proof still sits ABOVE the pay button" % tag)
    check(c["btnText"] in ("Unlock optimal box size & 1:1 dieline — $5 one-time",
                           "최적 박스 치수 & 1:1 도면 잠금 해제 — $4 (VAT 포함) 1회 결제"),
          "%s: pay button label unchanged (%r)" % (tag, c["btnText"]))
    blob = c["resultHtml"] + " " + " ".join([h for h in c["resultLinks"] if h])
    leaks = [n for n in CALC_LEAK if n in blob]
    check(not leaks, "%s: zero optimal dim / dieline link leak in the free card (leaks=%s)" % (tag, leaks))


def check_pricing_new(m, tag, ko=False):
    p = m["pricing"]
    check(p is not None, "%s: #buyProof exists on the Single card" % tag)
    if not p:
        return
    g = GUARANTEE_KO if ko else GUARANTEE_EN
    pay = "딱 2건만 줄여도 바로 본전" if ko else "Pays for itself in 3 parcels"
    payb = "예시: 주문당 $2 → 2건 · 이용권 $4 (VAT 포함)" if ko else "example: $2/order → 3 parcels · $5 pass"
    check(pay in (p["paybackText"] or "") and payb in (p["paybackText"] or ""),
          "%s: payback line at the Buy button (%r)" % (tag, (p["paybackText"] or "")[:100]))
    check(g in (p["guaranteeText"] or ""), "%s: guarantee line at the Buy button (%r)" % (tag, (p["guaranteeText"] or "")[:90]))
    check(SAMPLE_SVG in p["links"] and SAMPLE_PDF in p["links"], "%s: free layered sample links at the Buy button (%s)" % (tag, p["links"]))
    check(p["proofBeforeBuy"] and p["reassureBeforeBuy"], "%s: proof + reassure line still before the Buy button" % tag)
    d = m["dialog"]
    check(d is not None and d["beforeTiers"], "%s: #payProof still above the pay-tier buttons" % tag)
    if d:
        check(pay in (d["paybackText"] or ""), "%s: payDialog carries the payback line" % tag)
        check(g in (d["guaranteeText"] or ""), "%s: payDialog carries the guarantee line" % tag)
        check(SAMPLE_SVG in d["links"] and SAMPLE_PDF in d["links"], "%s: payDialog carries the sample links" % tag)


def new_ctx(browser, w, h, lang, mobile=False):
    return browser.new_context(
        viewport={"width": w, "height": h}, locale=("ko-KR" if lang == "ko" else "en-US"),
        device_scale_factor=(2 if mobile else 1), is_mobile=mobile, has_touch=mobile,
        extra_http_headers={"Accept-Language": ("ko-KR,ko;q=0.9" if lang == "ko" else "en-US,en;q=0.9")})


def shot_fit_calc(page, path, vh):
    """Scroll so the savings banner, the whole proof box and the pay button are in one shot."""
    page.evaluate("""(vh) => {
      const s = document.querySelector('#dimResults .res-savings');
      const p = document.getElementById('dimProof');
      const b = document.getElementById('dimUnlockBtn');
      const top = s ? s.getBoundingClientRect().top : p.getBoundingClientRect().top;
      const bottom = b.getBoundingClientRect().bottom;
      let y = window.scrollY + top - 12;
      if (bottom - top > vh - 24) y = window.scrollY + bottom - vh + 16;
      window.scrollTo({top: Math.max(0, y), behavior: 'instant'});
    }""", vh)
    page.wait_for_timeout(250)
    page.screenshot(path=path)
    return page.evaluate("""() => {
      const p = document.getElementById('dimProof').getBoundingClientRect();
      const b = document.getElementById('dimUnlockBtn').getBoundingClientRect();
      return {proofTop:p.top, proofBottom:p.bottom, btnTop:b.top, btnBottom:b.bottom, vh: window.innerHeight};
    }""")


def capture(browser, base, live):
    # ---------------- mobile 390 EN — /dim-weight-calculator locked card ----------------
    ctx = new_ctx(browser, 390, 844, "en", mobile=True)
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m_: errs.append(m_.text) if m_.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/dim-weight-calculator", wait_until="domcontentloaded")
    page.wait_for_selector("#dimResults .res-head", timeout=20000)
    page.wait_for_selector("#dimProof", timeout=8000)
    page.wait_for_timeout(400)
    m = page.evaluate(LAYOUT_JS)
    check_calc_new(m, "mobile 390 en calc", ko=False)
    check_common(m, "mobile 390 en calc")
    check(not errs, "mobile 390 en calc: zero console/page errors (%s)" % errs[:2])
    c = m["calc"]
    # default: 2 lb saved x $2 = $4/order -> ceil($5 / $4) = 2 parcels
    check("Pays for itself in 2 parcels" in (c["paybackText"] or "") and "$5 pass ÷ $4/order saved" in (c["paybackText"] or ""),
          "default ($4/order, $5 pass): 'Pays for itself in 2 parcels' (%r)" % (c["paybackText"] or "")[:120])
    check("CUT / CREASE layers" in (c["sampleText"] or "") and "not your size" in (c["sampleText"] or ""),
          "sample line states fixed size + not your size (%r)" % (c["sampleText"] or "")[:140])

    shot = os.path.join(OUT_DIR, "calc-paywall-mobile.png")
    geo = shot_fit_calc(page, shot, 844)
    check(os.path.getsize(shot) > 10000, "saved %s (%d bytes)" % (shot, os.path.getsize(shot)))
    check(geo["proofTop"] >= 0 and geo["btnBottom"] <= geo["vh"] + 0.5,
          "calc-paywall-mobile.png frames the whole proof + pay button (%s)" % geo)

    if not live:
        # rate 3 -> $6/order -> ceil(5/6) = 1 parcel
        page.fill("#dimRate", "3")
        page.wait_for_function("() => (document.getElementById('dimProofPayback').innerText || '').indexOf('$6/order saved') >= 0", timeout=8000)
        t = page.inner_text("#dimProofPayback")
        check("Pays for itself in 1 parcel" in t and "$5 pass ÷ $6/order saved" in t, "rate 3 ($6/order): 'Pays for itself in 1 parcel' (%r)" % t[:120])
        # rate 1 -> $2/order -> ceil(5/2) = 3 parcels
        page.fill("#dimRate", "1")
        page.wait_for_function("() => (document.getElementById('dimProofPayback').innerText || '').indexOf('$2/order saved') >= 0", timeout=8000)
        t = page.inner_text("#dimProofPayback")
        check("Pays for itself in 3 parcels" in t and "$5 pass ÷ $2/order saved" in t, "rate 1 ($2/order): ceil(5/2)=3 parcels (%r)" % t[:120])
        # blank rate -> labelled $2/order example -> 3 parcels
        page.fill("#dimRate", "")
        page.wait_for_function("() => (document.getElementById('dimProofPayback').innerText || '').indexOf('example: $2/order') >= 0", timeout=8000)
        t = page.inner_text("#dimProofPayback")
        check("Pays for itself in 3 parcels" in t and "example: $2/order → 3 parcels" in t, "blank rate -> labelled example $2/order → 3 parcels (%r)" % t[:120])
        t = page.inner_text("#dimProofSavings")
        check("example saving" in t.lower() and EXAMPLE_EN in t, "blank rate: savings example line intact (%r)" % t[:120])
        m2 = page.evaluate(LAYOUT_JS)
        check(m2["calc"]["proof"]["bottom"] <= m2["calc"]["btn"]["top"] + 1, "fallback state: proof still above the pay button")
        blob2 = m2["calc"]["resultHtml"] + " " + " ".join([h for h in m2["calc"]["resultLinks"] if h])
        check(not [n for n in CALC_LEAK if n in blob2], "fallback state: zero optimal dim leak")
    ctx.close()

    # ---------------- mobile 390 KO — /dim-weight-calculator?lang=ko ----------------
    ctx = new_ctx(browser, 390, 844, "ko", mobile=True)
    page = ctx.new_page()
    page.goto(base + "/dim-weight-calculator?lang=ko", wait_until="domcontentloaded")
    page.wait_for_selector("#dimResults .res-head", timeout=20000)
    page.wait_for_selector("#dimProof", timeout=8000)
    page.wait_for_timeout(400)
    m = page.evaluate(LAYOUT_JS)
    check_calc_new(m, "mobile 390 ko calc", ko=True)
    check_common(m, "mobile 390 ko calc")
    c = m["calc"]
    # default: $4 saved x rate 2 = $8? -> 2 lb x $2 = $4/order; KR pass $4 -> ceil(4/4) = 1 parcel
    check("딱 1건만 줄여도 바로 본전" in (c["paybackText"] or "") and "이용권 $4 (VAT 포함) ÷ 주문당 $4 절감" in (c["paybackText"] or ""),
          "KO default ($4/order, $4 pass): '딱 1건만 줄여도 바로 본전' (%r)" % (c["paybackText"] or "")[:140])
    shot = os.path.join(OUT_DIR, "calc-paywall-mobile-ko.png")
    shot_fit_calc(page, shot, 844)
    check(os.path.getsize(shot) > 10000, "saved %s (%d bytes)" % (shot, os.path.getsize(shot)))
    if not live:
        page.fill("#dimRate", "")
        page.wait_for_function("() => (document.getElementById('dimProofPayback').innerText || '').indexOf('예시: 주문당 $2') >= 0", timeout=8000)
        t = page.inner_text("#dimProofPayback")
        check("딱 2건만 줄여도 바로 본전" in t and "예시: 주문당 $2 → 2건" in t,
              "KO blank rate -> example $2/order -> 2 parcels (KR $4 pass) (%r)" % t[:140])
        check("$5" not in page.content() and "$7" not in page.content(), "KO calc: no $5 / $7 anywhere")
    ctx.close()

    # ---------------- desktop 1440 — /pricing EN ----------------
    ctx = new_ctx(browser, 1440, 900, "en")
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m_: errs.append(m_.text) if m_.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/pricing", wait_until="domcontentloaded")
    page.wait_for_selector("#buyProof", timeout=8000)
    page.wait_for_timeout(200)
    m = page.evaluate(LAYOUT_JS)
    check_pricing_new(m, "desktop 1440 en pricing", ko=False)
    check_common(m, "desktop 1440 en pricing")
    check("$4" not in page.content().replace(NOTICE_EN, ""), "desktop 1440 en pricing: no competing $4 outside the notice")
    check(not errs, "desktop 1440 en pricing: zero console/page errors (%s)" % errs[:2])
    page.evaluate("() => { const e = document.getElementById('single'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 80, behavior: 'instant'}); }")
    page.wait_for_timeout(250)
    shot = os.path.join(OUT_DIR, "pricing-buy-desktop.png")
    page.screenshot(path=shot)
    check(os.path.getsize(shot) > 10000, "saved %s (%d bytes)" % (shot, os.path.getsize(shot)))
    vis = page.evaluate("""() => {
      const p = document.getElementById('buyProof').getBoundingClientRect();
      const b = document.querySelector('.js-buy[data-tier="single"]').getBoundingClientRect();
      return {proofTop:p.top, proofBottom:p.bottom, btnBottom:b.bottom, vh: window.innerHeight};
    }""")
    check(vis["proofTop"] >= 0 and vis["btnBottom"] <= vis["vh"] + 0.5,
          "pricing-buy-desktop.png frames proof + Buy button (%s)" % vis)

    if not live:
        page.click('.js-buy[data-tier="single"]')
        page.wait_for_selector("#payDialog[open]", timeout=8000)
        page.wait_for_timeout(300)
        dlg = page.evaluate("""() => {
          const d = document.getElementById('payDialog');
          const p = document.getElementById('payProof');
          const t = d.querySelector('.pay-tiers');
          const a = p.getBoundingClientRect(), b = t.getBoundingClientRect();
          const links = Array.from(p.querySelectorAll('a[href]')).map(x => x.getAttribute('href'));
          return {open: d.open, visible: !!(p.offsetWidth), text: p.innerText, above: a.bottom <= b.top + 1, links: links,
                  overflow: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth)};
        }""")
        check(dlg["open"] and dlg["visible"], "payDialog opened from the Buy button with #payProof visible")
        check(dlg["above"], "payDialog: #payProof sits directly above the pay-tier buttons")
        check("Pays for itself in 3 parcels" in dlg["text"] and GUARANTEE_EN in dlg["text"].replace("\n", " "),
              "payDialog: payback + guarantee shown at the pay buttons")
        check(SAMPLE_SVG in dlg["links"] and SAMPLE_PDF in dlg["links"], "payDialog: sample links visible")
        page.screenshot(path=os.path.join(OUT_DIR, "pay-dialog-desktop.png"))
        page.click("#payDialog [data-close-dialog]")
        page.wait_for_timeout(200)
    ctx.close()

    # ---------------- desktop 1440 — /pricing?lang=ko ----------------
    ctx = new_ctx(browser, 1440, 900, "ko")
    page = ctx.new_page()
    page.goto(base + "/pricing?lang=ko", wait_until="domcontentloaded")
    page.wait_for_selector("#buyProof", timeout=8000)
    page.wait_for_timeout(200)
    m = page.evaluate(LAYOUT_JS)
    check_pricing_new(m, "desktop 1440 ko pricing", ko=True)
    check_common(m, "desktop 1440 ko pricing")
    html = page.content()
    check("$5" not in html and "$7" not in html, "ko pricing: no $5 / $7 (uses $4 (VAT 포함))")
    page.evaluate("() => { const e = document.querySelector('.tier-card.is-featured'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 80, behavior: 'instant'}); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, "pricing-buy-desktop-ko.png"))
    ctx.close()

    # ---------------- mobile 390 — /pricing EN ----------------
    ctx = new_ctx(browser, 390, 844, "en", mobile=True)
    page = ctx.new_page()
    page.goto(base + "/pricing", wait_until="domcontentloaded")
    page.wait_for_selector("#buyProof", timeout=8000)
    page.wait_for_timeout(200)
    m = page.evaluate(LAYOUT_JS)
    check_pricing_new(m, "mobile 390 en pricing", ko=False)
    check_common(m, "mobile 390 en pricing")
    geo = page.evaluate("""() => {
      const p = document.getElementById('buyProof');
      const c = p.closest('.tier-card');
      const pb = p.getBoundingClientRect(), cb = c.getBoundingClientRect();
      return {inside: pb.left >= cb.left - 0.5 && pb.right <= cb.right + 0.5, sw: p.scrollWidth, cw: p.clientWidth};
    }""")
    check(geo["inside"] and geo["sw"] <= geo["cw"] + 1, "mobile 390 en pricing: proof fits inside the card (%s)" % geo)
    page.evaluate("() => { const e = document.getElementById('buyProof'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 60, behavior: 'instant'}); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, "pricing-buy-mobile.png"))
    ctx.close()

    # ---------------- desktop 1440 — /dim-weight-calculator EN ----------------
    ctx = new_ctx(browser, 1440, 900, "en")
    page = ctx.new_page()
    page.goto(base + "/dim-weight-calculator", wait_until="domcontentloaded")
    page.wait_for_selector("#dimResults .res-head", timeout=20000)
    page.wait_for_selector("#dimProof", timeout=8000)
    page.wait_for_timeout(400)
    m = page.evaluate(LAYOUT_JS)
    check_calc_new(m, "desktop 1440 en calc", ko=False)
    check_common(m, "desktop 1440 en calc")
    page.evaluate("() => { const e = document.getElementById('dimActions'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 300, behavior: 'instant'}); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, "calc-paywall-desktop.png"))
    ctx.close()

    # ---------------- sample link reachable (both endpoints, public, no pass) ----------------
    ctx = new_ctx(browser, 800, 600, "en")
    r1 = ctx.request.get(base + SAMPLE_SVG)
    r2 = ctx.request.get(base + SAMPLE_PDF)
    check(r1.status == 200 and "image/svg+xml" in (r1.headers.get("content-type") or ""),
          "sample SVG reachable for a buyer before paying (%s %s)" % (r1.status, r1.headers.get("content-type")))
    check(r2.status == 200 and "application/pdf" in (r2.headers.get("content-type") or ""),
          "sample PDF reachable for a buyer before paying (%s %s)" % (r2.status, r2.headers.get("content-type")))
    sbody = r1.text()
    check('data-layer="CUT"' in sbody and 'data-layer="CREASE"' in sbody, "sample SVG really carries CUT + CREASE layers")
    ctx.close()


def main():
    live = bool(LIVE)
    base = LIVE or LOCAL_BASE
    server = None
    if not live:
        server = run_local()
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch()
            capture(browser, base, live)
            browser.close()
    finally:
        if server:
            server.shutdown()
    passed = sum(1 for ok, _ in RESULTS if ok)
    print("\n==== %d/%d checks passed (%s) ====" % (passed, len(RESULTS), "LIVE " + LIVE if live else "LOCAL"))
    with open(os.path.join(OUT_DIR, "verification.json"), "w") as fh:
        json.dump({"target": base, "passed": passed, "total": len(RESULTS),
                   "results": [{"ok": ok, "msg": msg} for ok, msg in RESULTS]}, fh, ensure_ascii=False, indent=2)
    sys.exit(0 if passed == len(RESULTS) else 1)


if __name__ == "__main__":
    main()
