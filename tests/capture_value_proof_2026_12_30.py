"""Playwright verification + proof screenshots — 2026-12-30 Chairman Directive #2.

"Prove the value right before the ParcelDie pay button: show the concrete saving amount and
print-shop readiness immediately above/beside the pay button."

Checks, on desktop 1440x900 and mobile 390x844 (EN + KO):
  * /dim-weight-calculator locked paywall card (#dimResults .res-actions):
      - #dimProof sits directly ABOVE the #dimUnlockBtn pay button inside the same action block;
      - shows the visitor's own $/order · $/month (rate x weight saved x monthly volume) and
        re-computes live when #dimRate / #dimMonthly change; with no rate it falls back to the
        clearly labelled example "$2/order · $1,000/mo @ 500 orders";
      - shows the print-shop / CAD readiness line (1:1 real-scale SVG · PDF · DXF · .ai,
        separate CUT / CREASE / BLEED layers, print-shop & CAD ready — cut a physical dummy first);
      - zero optimal-dim leak / no /dieline/ link in the free result; CTA label unchanged
        ($5 EN / $4 KO); no 390px horizontal overflow or label overlap.
  * /pricing (EN + KO) single $5 checkout card:
      - #buyProof with the labelled example saving + print-shop readiness directly above the
        Buy button (buy-reassure line still immediately beside the button);
      - no "$4" on EN pricing page, no "$5"/"$7" on KO pricing page.
  * payDialog (EN + KO): #payProof directly above the pay-tier buttons.

Run local verification + screenshots:
  LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
      python3 tests/capture_value_proof_2026_12_30.py
Run against the live site (screenshots + checks only, does not click Buy):
  ... PARCELDIE_LIVE_BASE=https://parceldie.com python3 tests/capture_value_proof_2026_12_30.py
"""
import json
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-dir1230-proof")
os.makedirs(OUT_DIR, exist_ok=True)

LIVE = (os.environ.get("PARCELDIE_LIVE_BASE") or "").strip().rstrip("/")
PORT = 5195
LOCAL_BASE = "http://127.0.0.1:%d" % PORT

TMP = tempfile.mkdtemp(prefix="parceldie-valueproof-capture-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(TMP, "capture.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "support@parceldie.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)
sys.path.insert(0, ROOT)

from playwright.sync_api import sync_playwright  # noqa: E402

UNLOCK_EN = "Unlock optimal box size & 1:1 dieline — $5 one-time"
UNLOCK_KO = "최적 박스 치수 & 1:1 도면 잠금 해제 — $4 (VAT 포함) 1회 결제"
PROOF_FORMAT_EN = ("1:1 real-scale SVG · PDF · DXF · .ai (separate CUT / CREASE / BLEED layers, "
                   "print-shop & CAD ready — cut a physical dummy first)")
PROOF_FORMAT_KO = "1:1 실척 SVG · PDF · DXF · .ai (CUT / CREASE / BLEED 레이어 분리, 인쇄소·CAD 바로 사용 — 실제 더미 먼저 접어 확인)"
EXAMPLE_EN = "$2/order · $1,000/mo @ 500 orders"
EXAMPLE_KO = "$2/주문 · $1,000/월 @ 500건"
# optimal dims for the default /dim-weight-calculator payload — must never reach the free page
CALC_LEAK = ("343", "233", "132", "356.5", "236", "135", "13.5 × 9.17", "14.04 × 9.29",
             "L=343", "W=233", "H=132", "/dieline/")

RESULTS = []


def check(cond, msg):
    RESULTS.append((bool(cond), msg))
    print(("PASS " if cond else "FAIL ") + msg)


def wait_result(page):
    page.wait_for_selector("#dimResults .res-head", timeout=20000)
    page.wait_for_timeout(400)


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
  // calc paywall card
  const proof = document.getElementById('dimProof');
  const btn = document.getElementById('dimUnlockBtn');
  const actions = document.getElementById('dimActions');
  out.calc = proof ? {
    proofText: proof.innerText,
    savingsText: (document.getElementById('dimProofSavings') || {}).innerText || '',
    formatText: (document.getElementById('dimProofFormat') || {}).innerText || '',
    proof: box(proof), btn: box(btn), actions: box(actions),
    proofInActions: !!(actions && proof && actions.contains(proof)),
    btnInActions: !!(actions && btn && actions.contains(btn)),
    btnText: btn ? btn.textContent.trim() : null,
    resultText: (document.getElementById('dimResults') || {}).innerText || '',
    resultHtml: (document.getElementById('dimResults') || {}).innerHTML || '',
    links: Array.from(document.querySelectorAll('#dimResults a[href]')).map(a => a.getAttribute('href')),
  } : null;
  // field labels (mobile overlap / overflow check)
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
      if (ox > 0.5 && oy > 0.5) overlaps.push({a:A.text, b:B.text});
    }
    out.labels.push({i, text: el.textContent.trim().replace(/\s+/g,' '), scrollW: el.scrollWidth, clientW: el.clientWidth, overlaps});
  });
  out.fieldOverflow = [];
  document.querySelectorAll('#dimForm .dim-field, #dimForm input, #dimForm select').forEach(el => {
    const p = el.parentElement.getBoundingClientRect();
    const b = el.getBoundingClientRect();
    if (b.right > p.right + 0.5 || el.scrollWidth > el.clientWidth + 1) out.fieldOverflow.push({tag: el.tagName, id: el.id});
  });
  out.pastViewport = [];
  document.querySelectorAll('#dimResults *, #dimForm *, .buy-proof *, .tier-card *').forEach(el => {
    const b = el.getBoundingClientRect();
    if (b.width > 0 && b.right > window.innerWidth + 0.5) out.pastViewport.push({tag: el.tagName, id: el.id, cls: String(el.className).slice(0,40), right:+b.right.toFixed(1)});
  });
  out.pastViewport = out.pastViewport.slice(0, 8);
  // pricing card + pay dialog proof (in DOM even when the dialog is closed)
  const bp = document.getElementById('buyProof');
  const buy = document.querySelector('.js-buy[data-tier="single"]');
  out.pricing = bp ? {
    text: bp.innerText, box: box(bp), buyBox: box(buy), buyText: buy ? buy.textContent.trim() : null,
    proofBeforeBuy: !!(bp && buy && (bp.compareDocumentPosition(buy) & Node.DOCUMENT_POSITION_FOLLOWING)),
    reassureBeforeBuy: !!document.querySelector('.tier-card .buy-reassure + .js-buy[data-tier="single"]'),
  } : null;
  const pp = document.getElementById('payProof');
  const tiers = document.querySelector('.pay-tiers');
  out.dialog = pp ? {
    text: (pp.innerText || pp.textContent || ''),
    beforeTiers: !!(pp && tiers && (pp.compareDocumentPosition(tiers) & Node.DOCUMENT_POSITION_FOLLOWING)),
    box: box(pp),
  } : null;
  return out;
}
"""


def check_common(m, tag):
    check(m["overflowX"] == 0, "%s: no horizontal page overflow (overflowX=%spx)" % (tag, m["overflowX"]))
    check(not m["pastViewport"], "%s: nothing painted past the viewport right edge (%s)" % (tag, json.dumps(m["pastViewport"])[:220]))


def check_calc(m, tag, lang="en", unlock=UNLOCK_EN, dest="mobile"):
    calc = m["calc"]
    check(calc is not None, "%s: #dimProof value-proof block exists in the locked card" % tag)
    if not calc:
        return
    check(calc["proofInActions"] and calc["btnInActions"], "%s: proof and pay button share the #dimActions block" % tag)
    check(calc["proof"]["bottom"] <= calc["btn"]["top"] + 1,
          "%s: #dimProof sits ABOVE the pay button (proof bottom %.1f <= btn top %.1f)" % (tag, calc["proof"]["bottom"], calc["btn"]["top"]))
    gap = calc["btn"]["top"] - calc["proof"]["bottom"]
    check(0 <= gap <= 40, "%s: proof is directly beside the button (gap %.1fpx)" % (tag, gap))
    check(calc["btnText"] == unlock, "%s: pay button label unchanged (%r)" % (tag, calc["btnText"]))
    check(calc["formatText"] == (PROOF_FORMAT_KO if lang == "ko" else PROOF_FORMAT_EN),
          "%s: print-shop / CAD readiness line shown right at the button" % tag)
    if lang == "en":
        check("$4/order" in calc["savingsText"] and "$2,000/mo @ 500 orders" in calc["savingsText"],
              "%s: visitor's own saving shown (default 2 lb x $2 = $4/order, $2,000/mo @ 500 orders) -> %r" % (tag, calc["savingsText"][:120]))
    else:
        check("$4/주문" in calc["savingsText"] and "$2,000/월 @ 500건" in calc["savingsText"],
              "%s: KO visitor's own saving shown -> %r" % (tag, calc["savingsText"][:120]))
    blob = calc["resultHtml"] + " " + " ".join([h for h in calc["links"] if h])
    leaks = [n for n in CALC_LEAK if n in blob]
    check(not leaks, "%s: zero optimal box dim / dieline link leak in the free card (leaks=%s)" % (tag, leaks))
    check(not any("/dieline/" in h for h in calc["links"]), "%s: no /dieline/ link in the free result" % tag)
    bad_labels = [l for l in m["labels"] if l["overlaps"] or l["scrollW"] > l["clientW"] + 1]
    check(len(m["labels"]) >= 8 and not bad_labels, "%s: all %d form field labels clean — no overlap/overflow (%s)"
          % (tag, len(m["labels"]), json.dumps(bad_labels, ensure_ascii=False)[:200]))
    check(not m["fieldOverflow"], "%s: no input/select overflows its column (%s)" % (tag, json.dumps(m["fieldOverflow"])[:200]))


def check_pricing(m, tag, lang="en"):
    p = m["pricing"]
    check(p is not None, "%s: #buyProof value-proof block exists on the Single checkout card" % tag)
    if not p:
        return
    check(p["proofBeforeBuy"], "%s: #buyProof comes BEFORE the Buy button" % tag)
    check(p["reassureBeforeBuy"], "%s: buy-reassure line still sits immediately beside the Buy button" % tag)
    check((EXAMPLE_KO if lang == "ko" else EXAMPLE_EN) in p["text"],
          "%s: labelled example saving $2/order · $1,000/mo @ 500 orders is shown" % tag)
    check((PROOF_FORMAT_KO if lang == "ko" else PROOF_FORMAT_EN) in p["text"].replace("\n", " "),
          "%s: print-shop / CAD readiness line shown at the Buy button" % tag)
    check("example" in p["text"].lower() or "예시" in p["text"], "%s: example saving is clearly labelled as an example" % tag)
    d = m["dialog"]
    check(d is not None and d["beforeTiers"], "%s: #payProof sits above the pay-tier buttons in the payDialog" % tag)
    if d:
        check((EXAMPLE_KO if lang == "ko" else EXAMPLE_EN) in d["text"], "%s: payDialog carries the saving example" % tag)
        check((PROOF_FORMAT_KO if lang == "ko" else PROOF_FORMAT_EN) in d["text"].replace("\n", " "),
              "%s: payDialog carries the print-shop / CAD readiness line" % tag)


def capture(browser, base, live):
    # ---------------- mobile 390 EN — /dim-weight-calculator locked card ----------------
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="en-US",
                              device_scale_factor=2, is_mobile=True, has_touch=True,
                              extra_http_headers={"Accept-Language": "en-US,en;q=0.9"})
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m_: errs.append(m_.text) if m_.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/dim-weight-calculator", wait_until="domcontentloaded")
    wait_result(page)
    page.wait_for_selector("#dimProof", timeout=8000)
    m = page.evaluate(LAYOUT_JS)
    check_calc(m, "mobile 390 en calc", "en", dest="mobile")
    check_common(m, "mobile 390 en calc")
    check(not errs, "mobile 390 en calc: zero console/page errors (%s)" % errs[:2])

    # proof screenshot (savings banner + value proof + pay button in one phone screen)
    page.evaluate("() => { const e = document.getElementById('dimActions'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 330, behavior: 'instant'}); }")
    page.wait_for_timeout(250)
    shot = os.path.join(OUT_DIR, "calc-paywall-mobile.png")
    page.screenshot(path=shot)
    check(os.path.getsize(shot) > 10000, "saved %s (%d bytes)" % (shot, os.path.getsize(shot)))

    if not live:
        # dynamic: rate 3 -> $6/order · $3,000/mo
        page.fill("#dimRate", "3")
        page.wait_for_function("() => (document.getElementById('dimProofSavings').innerText || '').indexOf('$6/order') >= 0", timeout=8000)
        t = page.inner_text("#dimProofSavings")
        check("$6/order" in t and "$3,000/mo @ 500 orders" in t, "dynamic rate change -> visitor's own $6/order · $3,000/mo (%r)" % t[:120])
        # monthly 200 -> $1,200/mo @ 200 orders
        page.fill("#dimMonthly", "200")
        page.wait_for_function("() => (document.getElementById('dimProofSavings').innerText || '').indexOf('@ 200 orders') >= 0", timeout=8000)
        t = page.inner_text("#dimProofSavings")
        check("$6/order" in t and "$1,200/mo @ 200 orders" in t, "dynamic monthly change -> $1,200/mo @ 200 orders (%r)" % t[:120])
        # blank rate -> clearly labelled example fallback
        page.fill("#dimRate", "")
        page.wait_for_function("() => (document.getElementById('dimProofSavings').innerText || '').indexOf('$2/order · $1,000/mo @ 500 orders') >= 0", timeout=8000)
        t = page.inner_text("#dimProofSavings")
        check("example" in t.lower() and "$2/order · $1,000/mo @ 500 orders" in t, "blank rate -> labelled example $2/order · $1,000/mo @ 500 orders (%r)" % t[:140])
        m2 = page.evaluate(LAYOUT_JS)
        blob2 = m2["calc"]["resultHtml"] + " " + " ".join([h for h in m2["calc"]["links"] if h])
        check(not [n for n in CALC_LEAK if n in blob2], "fallback state: zero optimal dim leak")
        check(m2["calc"]["proof"]["bottom"] <= m2["calc"]["btn"]["top"] + 1, "fallback state: proof still above the pay button")
    ctx.close()

    # ---------------- mobile 390 KO — /dim-weight-calculator?lang=ko ----------------
    ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale="ko-KR",
                              device_scale_factor=2, is_mobile=True, has_touch=True,
                              extra_http_headers={"Accept-Language": "ko-KR,ko;q=0.9"})
    page = ctx.new_page()
    page.goto(base + "/dim-weight-calculator?lang=ko", wait_until="domcontentloaded")
    wait_result(page)
    page.wait_for_selector("#dimProof", timeout=8000)
    m = page.evaluate(LAYOUT_JS)
    check_calc(m, "mobile 390 ko calc", "ko", UNLOCK_KO)
    check_common(m, "mobile 390 ko calc")
    page.evaluate("() => { const e = document.getElementById('dimActions'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 330, behavior: 'instant'}); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, "calc-paywall-mobile-ko.png"))
    ctx.close()

    # ---------------- desktop 1440 — /pricing EN ----------------
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US",
                              extra_http_headers={"Accept-Language": "en-US,en;q=0.9"})
    page = ctx.new_page()
    errs = []
    page.on("console", lambda m_: errs.append(m_.text) if m_.type == "error" else None)
    page.on("pageerror", lambda e: errs.append(str(e)))
    page.goto(base + "/pricing", wait_until="domcontentloaded")
    page.wait_for_selector("#buyProof", timeout=8000)
    page.wait_for_timeout(200)
    m = page.evaluate(LAYOUT_JS)
    check_pricing(m, "desktop 1440 en pricing", "en")
    check_common(m, "desktop 1440 en pricing")
    check("$4" not in page.content().replace("a regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay", ""),
          "desktop 1440 en pricing: no competing $4 outside the notice")
    check(not errs, "desktop 1440 en pricing: zero console/page errors (%s)" % errs[:2])
    # proof screenshot: Single card incl. value proof + Buy button
    page.evaluate("() => { const e = document.getElementById('single'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 80, behavior: 'instant'}); }")
    page.wait_for_timeout(250)
    shot = os.path.join(OUT_DIR, "pricing-buy-desktop.png")
    page.screenshot(path=shot)
    check(os.path.getsize(shot) > 10000, "saved %s (%d bytes)" % (shot, os.path.getsize(shot)))

    if not live:
        # payDialog opened from the Single Buy button carries the proof above the pay tiers
        page.click('.js-buy[data-tier="single"]')
        page.wait_for_selector("#payDialog[open]", timeout=8000)
        page.wait_for_timeout(300)
        dlg = page.evaluate("""() => {
          const d = document.getElementById('payDialog');
          const p = document.getElementById('payProof');
          const t = d.querySelector('.pay-tiers');
          const a = p.getBoundingClientRect(), b = t.getBoundingClientRect();
          return {open: d.open, visible: !!(p.offsetWidth), text: p.innerText, above: a.bottom <= b.top + 1,
                  overflow: Math.max(0, document.documentElement.scrollWidth - document.documentElement.clientWidth)};
        }""")
        check(dlg["open"] and dlg["visible"], "payDialog opened from the Buy button with #payProof visible")
        check(dlg["above"], "payDialog: #payProof sits directly above the pay-tier buttons")
        check(EXAMPLE_EN in dlg["text"] and PROOF_FORMAT_EN in dlg["text"].replace("\n", " "),
              "payDialog: saving example + print-shop readiness shown at the pay buttons")
        page.screenshot(path=os.path.join(OUT_DIR, "pay-dialog-desktop.png"))
        # close dialog without paying
        page.click("#payDialog [data-close-dialog]")
        page.wait_for_timeout(200)
    ctx.close()

    # ---------------- desktop 1440 — /pricing?lang=ko ----------------
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="ko-KR",
                              extra_http_headers={"Accept-Language": "ko-KR,ko;q=0.9"})
    page = ctx.new_page()
    page.goto(base + "/pricing?lang=ko", wait_until="domcontentloaded")
    page.wait_for_selector("#buyProof", timeout=8000)
    page.wait_for_timeout(200)
    m = page.evaluate(LAYOUT_JS)
    check_pricing(m, "desktop 1440 ko pricing", "ko")
    check_common(m, "desktop 1440 ko pricing")
    html = page.content()
    check("$5" not in html and "$7" not in html, "ko pricing: no $5 / $7 (uses $4 (VAT 포함))")
    page.evaluate("() => { const e = document.querySelector('.tier-card.is-featured'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 80, behavior: 'instant'}); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, "pricing-buy-desktop-ko.png"))
    ctx.close()

    # ---------------- mobile 390 — /pricing EN + KO ----------------
    for lang, url, unlock_tag in (("en", "/pricing", "mobile 390 en pricing"),
                                  ("ko", "/pricing?lang=ko", "mobile 390 ko pricing")):
        ctx = browser.new_context(viewport={"width": 390, "height": 844}, locale=("ko-KR" if lang == "ko" else "en-US"),
                                  device_scale_factor=2, is_mobile=True, has_touch=True,
                                  extra_http_headers={"Accept-Language": ("ko-KR,ko;q=0.9" if lang == "ko" else "en-US,en;q=0.9")})
        page = ctx.new_page()
        page.goto(base + url, wait_until="domcontentloaded")
        page.wait_for_selector("#buyProof", timeout=8000)
        page.wait_for_timeout(200)
        m = page.evaluate(LAYOUT_JS)
        check_pricing(m, unlock_tag, lang)
        check_common(m, unlock_tag)
        # overlap: proof text inside its box, box inside card
        geo = page.evaluate("""() => {
          const p = document.getElementById('buyProof');
          const c = p.closest('.tier-card');
          const pb = p.getBoundingClientRect(), cb = c.getBoundingClientRect();
          return {inside: pb.left >= cb.left - 0.5 && pb.right <= cb.right + 0.5, sw: p.scrollWidth, cw: p.clientWidth};
        }""")
        check(geo["inside"] and geo["sw"] <= geo["cw"] + 1, "%s: value proof fits inside the card, no overflow (%s)" % (unlock_tag, geo))
        if lang == "en":
            page.evaluate("() => { const e = document.getElementById('buyProof'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 60, behavior: 'instant'}); }")
            page.wait_for_timeout(250)
            page.screenshot(path=os.path.join(OUT_DIR, "pricing-buy-mobile.png"))
        ctx.close()

    # ---------------- desktop 1440 — /dim-weight-calculator locked card ----------------
    ctx = browser.new_context(viewport={"width": 1440, "height": 900}, locale="en-US",
                              extra_http_headers={"Accept-Language": "en-US,en;q=0.9"})
    page = ctx.new_page()
    page.goto(base + "/dim-weight-calculator", wait_until="domcontentloaded")
    wait_result(page)
    page.wait_for_selector("#dimProof", timeout=8000)
    m = page.evaluate(LAYOUT_JS)
    check_calc(m, "desktop 1440 en calc", "en")
    check_common(m, "desktop 1440 en calc")
    page.evaluate("() => { const e = document.getElementById('dimActions'); window.scrollTo({top: e.getBoundingClientRect().top + window.scrollY - 420, behavior: 'instant'}); }")
    page.wait_for_timeout(250)
    page.screenshot(path=os.path.join(OUT_DIR, "calc-paywall-desktop.png"))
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
