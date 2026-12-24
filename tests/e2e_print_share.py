"""Playwright E2E + visual QA for the print PDF (artwork 1:1 proof + tiled A4 / US Letter) and
the free 3D share link (2026-12-24).

Run (from products/dieline-mvp):
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu python3 tests/e2e_print_share.py

Covers: print options in the export bar (Dieline only / With artwork, 1:1 Single sheet / Tiled A4 /
Tiled US Letter), free tile-count badge matching the API plan, unpaid 402 -> paywall dialog ->
sandbox unlock -> artwork 1:1 proof download (3 pages incl. inside artwork), tiled A4 and US Letter
downloads, dieline-only download, Copy 3D share link (clipboard + URL hash), opening the share link
in a fresh logged-out context (3D view, same size / colours / text), damaged/malicious #cfg=
fallbacks, desktop 1280 and mobile 390 screenshots saved to
downloads/parceldie-print-share-2026-12-24/.
"""
import base64
import io
import json
import os
import re
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-print-share-2026-12-24")

_TMP = tempfile.mkdtemp(prefix="parceldie-print-e2e-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import printkit as pk  # noqa: E402

PORT = 5181
BASE = "http://127.0.0.1:%d" % PORT
FAILURES = []
PASSES = []


def check(cond, msg):
    if cond:
        PASSES.append(msg)
    else:
        FAILURES.append(msg)
        print("  FAIL:", msg)


class Recorder:
    def __init__(self, page):
        self.console_errors = []
        self.page_errors = []
        self.failed_requests = []
        self.bad_responses = []
        self.export_calls = []   # (method, url, status, post_data)
        page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.page_errors.append(str(e)))
        page.on("requestfailed", lambda r: self.failed_requests.append("%s %s" % (r.url, r.failure)))
        page.on("response", self._on_response)

    def _on_response(self, r):
        u = r.url
        if r.status >= 400:
            self.bad_responses.append("%d %s" % (r.status, u))
        if "/api/export/" in u and u.split("?")[0].endswith("/pdf"):
            try:
                body = r.request.post_data
            except Exception:
                body = None
            self.export_calls.append((r.request.method, u, r.status, body))

    def unexpected_console(self):
        return [e for e in self.console_errors if "402" not in e and "413" not in e]

    def unexpected_http(self):
        out = []
        for r in self.bad_responses:
            parts = r.split(" ", 1)
            if parts[0] in ("402", "413") and "/api/export/" in r:
                continue
            out.append(r)
        return out

    def clear(self):
        self.console_errors.clear(); self.page_errors.clear(); self.failed_requests.clear()
        self.bad_responses.clear(); self.export_calls.clear()


def no_horizontal_overflow(page, label):
    w = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, vw: window.visualViewport ? Math.round(window.visualViewport.width) : document.documentElement.clientWidth})")
    check(w["sw"] <= w["cw"] + 1 and w["sw"] <= w["vw"] + 1,
          "%s: no horizontal overflow (scroll %s <= client %s / visual %s)" % (label, w["sw"], w["cw"], w["vw"]))


def wait_dieline(page):
    page.wait_for_function("() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }", timeout=15000)
    page.wait_for_timeout(250)


def wait_badge(page):
    page.wait_for_function("() => { const e = document.getElementById('printPlanBadge'); return e && e.textContent.indexOf('A4 tile') >= 0; }", timeout=8000)
    page.wait_for_timeout(120)


def clean_view(page):
    page.evaluate("() => { const t = document.getElementById('toast'); if (t) t.classList.remove('is-on'); window.scrollTo(0, 0); }")
    page.wait_for_timeout(160)


def make_logo(path):
    im = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([20, 20, 280, 280], fill=(201, 59, 75, 255))
    d.ellipse([95, 95, 205, 205], fill=(255, 255, 255, 255))
    d.rectangle([130, 130, 170, 170], fill=(245, 197, 66, 255))
    im.save(path, "PNG")


def pdf_pages(data):
    try:
        from pypdf import PdfReader
        return len(PdfReader(io.BytesIO(data)).pages)
    except Exception:
        return None


def pdf_text(data, i=0):
    try:
        from pypdf import PdfReader
        return PdfReader(io.BytesIO(data)).pages[i].extract_text() or ""
    except Exception:
        return ""


def b64url_decode(s):
    s = s.replace("-", "+").replace("_", "/")
    while len(s) % 4:
        s += "="
    return base64.b64decode(s).decode("utf-8")


def b64url_encode(s):
    return base64.urlsafe_b64encode(s.encode("utf-8")).decode("ascii").rstrip("=")


def canvas_stats(page, sel="#fold3d"):
    return page.evaluate("""(sel) => {
        const c = document.querySelector(sel);
        const ctx = c.getContext('2d');
        const w = c.width, h = c.height;
        const d = ctx.getImageData(0, 0, w, h).data;
        let opaque = 0, dark = 0, white = 0, green = 0; const colours = new Set();
        for (let i = 0; i < d.length; i += 4 * 41) {
            if (d[i+3] < 40) continue;
            opaque++;
            const r = d[i], g = d[i+1], b = d[i+2];
            colours.add((r >> 4) + ',' + (g >> 4) + ',' + (b >> 4));
            if (r < 70 && g < 80 && b < 95) dark++;
            if (r > 190 && g > 185 && b > 170) white++;
            if (g > r + 15 && g > b + 5 && g < 200) green++;
        }
        return {w, h, opaque, dark, white, green, colours: colours.size};
    }""", sel)


def run():
    os.makedirs(OUT_DIR, exist_ok=True)
    logo_path = os.path.join(OUT_DIR, "fixture-logo.png")
    make_logo(logo_path)

    doc0 = g.build_dieline("mailer-box", 200, 150, 50, units="mm", mode="inner", board="eflute", bleed=3)
    plan_a4 = pk.tile_plan(doc0, "a4")
    plan_lt = pk.tile_plan(doc0, "letter")

    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    time.sleep(0.4)

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
        try:
            ctx.grant_permissions(["clipboard-read", "clipboard-write"])
        except Exception:
            pass
        page = ctx.new_page()
        rec = Recorder(page)

        # ------------------------------------------------------------------ 1. print options in the export bar
        page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(page)
        wait_badge(page)
        rec.clear()
        no_horizontal_overflow(page, "desktop 1280 generator")
        check(page.is_visible("#printOptions"), "export bar shows the print PDF options block")
        for sel in ('#printModeSeg .seg-btn[data-printmode="dieline"]', '#printModeSeg .seg-btn[data-printmode="artwork"]',
                    '#printSheetSeg .seg-btn[data-sheet="single"]', '#printSheetSeg .seg-btn[data-sheet="a4"]',
                    '#printSheetSeg .seg-btn[data-sheet="letter"]'):
            check(page.is_visible(sel), "print option visible: %s" % sel)
        check("is-active" in page.get_attribute('#printModeSeg .seg-btn[data-printmode="dieline"]', "class"), "default print mode: Dieline only")
        check("is-active" in page.get_attribute('#printSheetSeg .seg-btn[data-sheet="single"]', "class"), "default sheet: 1:1 Single sheet")
        check("Print PDF" in page.inner_text('[data-export="pdf"]'), "PDF button is labelled Print PDF")
        # inline SVG / typographic format badges on every export-bar button (2026-12-24)
        for sel in ('#btnPreviewPng .fmt-badge.fmt-png', '#btnShare3d .fmt-badge.fmt-share',
                    '[data-export="svg"] .fmt-badge.fmt-svg', '[data-export="pdf"] .fmt-badge.fmt-pdf',
                    '[data-export="ai"] .fmt-badge.fmt-ai', '[data-export="dxf"] .fmt-badge.fmt-dxf'):
            check(page.locator(sel).count() == 1, "export badge present: %s" % sel)
        ai_txt = page.inner_text('[data-export="ai"]')
        check("AI · Illustrator" in ai_txt and "$7 pass" in ai_txt, "AI button text: %s" % ai_txt.replace("\n", " "))
        check("Illustrator-compatible PDF (.ai)" in (page.get_attribute('[data-export="ai"]', "title") or ""),
              "AI tooltip honestly says Illustrator-compatible PDF (.ai)")
        bar_fit = page.evaluate("""() => [...document.querySelectorAll('.export-actions .btn')].map(b => {
            const r = b.getBoundingClientRect();
            return {t: b.innerText.trim().replace(/\\s+/g, ' '), clip: b.scrollWidth > b.clientWidth + 1,
                    right: r.right, w: r.width, h: r.height, badges: b.querySelectorAll('.fmt-badge').length};
        })""")
        check(len(bar_fit) == 6 and all(x["badges"] == 1 for x in bar_fit),
              "desktop: all 6 export buttons carry one badge: %s" % [(x["t"], x["badges"]) for x in bar_fit])
        check(not any(x["clip"] for x in bar_fit), "desktop: no export button text is clipped: %s" % [(x["t"], x["clip"]) for x in bar_fit if x["clip"]])
        check(all(x["right"] <= 1281 for x in bar_fit), "desktop: export buttons stay inside 1280px")
        badge = page.inner_text("#printPlanBadge")
        exp = "A4 tile: %d×%d = %d A4 pages" % (plan_a4["cols"], plan_a4["rows"], plan_a4["pages"])
        exp2 = "US Letter tile: %d×%d = %d US Letter pages" % (plan_lt["cols"], plan_lt["rows"], plan_lt["pages"])
        check(exp in badge, "free tile-count badge shows the A4 plan (%s) | badge=%s" % (exp, badge))
        check(exp2 in badge, "free tile-count badge shows the US Letter plan (%s)" % exp2)
        check("50 mm ruler" in badge and "10 mm overlap" in badge, "badge mentions the 10 mm overlap and the 50 mm ruler")
        check("print-plan" in badge.lower() or "Free preview" in badge, "tile plan is marked as free")

        # ------------------------------------------------------------------ 2. design the box (Panel Editor)
        page.click('#outerFinishRow .swatch[data-finish="white"]')
        page.eval_on_selector("#innerColor", "el => { el.value = '#2f6f5e'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.click('#glossSeg .seg-btn[data-gloss="1"]')
        page.click('#panelChips .panel-chip[data-face-id="lid"]')
        page.fill("#ppText1", "AURORA")
        page.fill("#ppText2", "Small batch · 250 g")
        page.set_input_files("#ppLogoUpload", logo_path)
        page.wait_for_selector("#ppLogoControls:not([hidden])", timeout=6000)
        page.wait_for_timeout(200)
        page.eval_on_selector("#ppLogoScale", "el => { el.value = '60'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.eval_on_selector("#ppLogoY", "el => { el.value = '-26'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.eval_on_selector("#ppLogoRot", "el => { el.value = '15'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.click('#panelChips .panel-chip[data-face-id="front"]')
        page.check("#ppBgCustom")
        page.click('#ppBgSwatches .pp-sw[data-color="#1b2a33"]')
        page.fill("#ppText1", "REFRESH")
        page.fill("#ppText2", "250 ml")
        page.eval_on_selector("#ppTextColor", "el => { el.value = '#f5c542'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.click('#editSideSeg .seg-btn[data-side="inner"]')
        page.click('#panelChips .panel-chip[data-face-id="lid"]')
        page.fill("#ppText1", "Thank you!")
        page.fill("#ppText2", "enjoy your brew")
        page.click('#editSideSeg .seg-btn[data-side="outer"]')
        page.wait_for_timeout(250)
        check(page.inner_text("#outerColorHex") == "#F3EFE4" and page.inner_text("#innerColorHex") == "#2F6F5E", "finish colours set (white outside, brand green inside)")
        check(page.evaluate("() => PDFoldView.gloss") == 1, "gloss surface set for the proof")

        # ------------------------------------------------------------------ 3. choose print options
        page.click('#printModeSeg .seg-btn[data-printmode="artwork"]')
        page.click('#printSheetSeg .seg-btn[data-sheet="a4"]')
        page.wait_for_timeout(150)
        badge = page.inner_text("#printPlanBadge")
        check("selected: %d A4 pages (%d×%d" % (plan_a4["pages"], plan_a4["cols"], plan_a4["rows"]) in badge,
              "badge confirms the selected tiled A4 plan: %s" % badge)
        check("is-active" in page.get_attribute('#printModeSeg .seg-btn[data-printmode="artwork"]', "class"), "artwork mode selected")
        check("is-active" in page.get_attribute('#printSheetSeg .seg-btn[data-sheet="a4"]', "class"), "Tiled A4 selected")
        page.locator("#printOptions").scroll_into_view_if_needed()
        page.wait_for_timeout(150)
        page.screenshot(path=os.path.join(OUT_DIR, "desktop-print-options-artwork-a4.png"))
        page.locator(".export-bar").screenshot(path=os.path.join(OUT_DIR, "desktop-export-bar.png"))
        # back to the 1:1 single sheet for the first paid download
        page.click('#printSheetSeg .seg-btn[data-sheet="single"]')
        page.wait_for_timeout(150)

        # ------------------------------------------------------------------ 4. unpaid -> 402 -> paywall dialog
        downloads = []
        page.on("download", lambda d: downloads.append(d))
        page.click('[data-export="pdf"]')
        page.wait_for_selector("#payDialog[open]", timeout=6000)
        page.wait_for_timeout(250)
        check(page.is_visible("#payDialog"), "unpaid Print PDF opens the $7 paywall dialog")
        unpaid = [c for c in rec.export_calls if c[2] == 402]
        check(len(unpaid) == 1 and unpaid[0][0] == "POST", "unpaid print PDF hits POST /api/export/<slug>/pdf and gets 402: %s" % [(c[0], c[2]) for c in rec.export_calls])
        if unpaid and unpaid[0][3]:
            try:
                sent = json.loads(unpaid[0][3])
            except Exception:
                sent = {}
            check(sent.get("mode") == "artwork" and sent.get("sheet") == "single", "the 402 request carried the selected mode/sheet (%s / %s)" % (sent.get("mode"), sent.get("sheet")))
            des = sent.get("design") or {}
            lid = ((des.get("panels") or {}).get("lid") or {}).get("outer") or {}
            check(lid.get("text1") == "AURORA" and lid.get("text2") == "Small batch · 250 g", "the 402 request carried the Lid text")
            check(isinstance(lid.get("logo"), str) and lid["logo"].startswith("data:image/png;base64,"), "the logo travels as a raster PNG data URL (SVG never sent)")
            check(isinstance(lid.get("frame"), dict) and len(lid["frame"].get("m") or []) == 4, "the panel frame matrix is included")
            check((des.get("finish") or {}).get("outer") == "#f3efe4" and (des.get("finish") or {}).get("gloss") == 1, "finish colours + gloss travel with the design")
        check(len(downloads) == 0, "nothing downloads before payment")
        r402 = page.request.get(BASE + "/api/export/mailer-box/ai?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3")
        check(r402.status == 402, "unpaid GET /api/export/mailer-box/ai returns 402 (%s)" % r402.status)
        check(b"%PDF" not in r402.body(), "unpaid AI response carries no PDF bytes")
        page.screenshot(path=os.path.join(OUT_DIR, "desktop-paywall-dialog.png"))

        # ------------------------------------------------------------------ 5. sandbox unlock -> artwork single sheet auto-retry
        page.click('#payDialog .pay-tier[data-tier="single"]')
        page.wait_for_selector("#sandboxPanel:not([hidden])", timeout=6000)
        page.click("#sandboxConfirm")
        page.wait_for_function("() => { const d = document.getElementById('payDialog'); return !d.open; }", timeout=8000)
        page.wait_for_timeout(2500)
        check(len(downloads) == 1 and downloads[0].suggested_filename.endswith(".pdf"), "sandbox pass auto-retries and downloads the print PDF: %s" % [d.suggested_filename for d in downloads])
        ok_calls = [c for c in rec.export_calls if c[2] == 200]
        check(len(ok_calls) == 1 and "artwork-proof" in downloads[0].suggested_filename, "auto-retry downloaded the artwork proof (%s)" % (downloads[0].suggested_filename if downloads else None))
        if downloads:
            f1 = os.path.join(OUT_DIR, "01-mailer-box-artwork-1to1-proof.pdf")
            downloads[0].save_as(f1)
            data = open(f1, "rb").read()
            check(data.startswith(b"%PDF-") and len(data) > 15000, "artwork proof PDF is a real file (%d bytes)" % len(data))
            n = pdf_pages(data)
            check(n == 3, "artwork proof has 3 pages: outside artwork, inside artwork, spec sheet (%s)" % n)
            t0 = pdf_text(data, 0)
            check("WITH ARTWORK" in t0 and "AURORA" in t0 and "Check scale = 100%" in t0, "page 1 carries the artwork + scale check header")
            check("INSIDE ARTWORK" in pdf_text(data, 1) and "Thank you!" in pdf_text(data, 1), "page 2 is the inside artwork with the Thank you! message")
        page.wait_for_function("() => document.getElementById('passBadge').textContent.indexOf('Free') === -1", timeout=6000)
        check("credit" in page.inner_text("#passBadge").lower() or "pass" in page.inner_text("#passBadge").lower(), "pass badge updates after sandbox unlock: %s" % page.inner_text("#passBadge"))

        # ------------------------------------------------------------------ 6. tiled A4 artwork PDF
        page.click('#printSheetSeg .seg-btn[data-sheet="a4"]')
        page.wait_for_timeout(150)
        page.click('[data-export="pdf"]')
        page.wait_for_timeout(2500)
        check(len(downloads) == 2 and "-a4-tiles-%dx%d" % (plan_a4["cols"], plan_a4["rows"]) in downloads[-1].suggested_filename,
              "Tiled A4 download: %s" % [d.suggested_filename for d in downloads])
        if len(downloads) >= 2:
            f2 = os.path.join(OUT_DIR, "02-mailer-box-artwork-tiled-A4.pdf")
            downloads[-1].save_as(f2)
            data = open(f2, "rb").read()
            n = pdf_pages(data)
            check(n == plan_a4["pages"] + 1, "tiled A4 PDF has %d tile pages + spec sheet (%s)" % (plan_a4["pages"], n))
            t0 = pdf_text(data, 0)
            check("Row 1/" in t0 and "Col 1/" in t0 and "Page 1 of %d" % plan_a4["pages"] in t0, "tile 1 carries Row/Col/Page labels")
            check("overlap 10 mm" in t0 and "50 mm" in t0 and "PRINT 100%" in t0, "tile label band has overlap, 50 mm ruler and PRINT 100%")
            check("joins: right" in t0, "tile shows the join hints")

        # ------------------------------------------------------------------ 7. tiled US Letter + dieline only single
        page.click('#printSheetSeg .seg-btn[data-sheet="letter"]')
        page.wait_for_timeout(150)
        badge = page.inner_text("#printPlanBadge")
        check("selected: %d US Letter pages" % plan_lt["pages"] in badge, "badge confirms the selected US Letter plan: %s" % badge)
        page.click('[data-export="pdf"]')
        page.wait_for_timeout(2500)
        check(len(downloads) == 3 and "-letter-tiles-%dx%d" % (plan_lt["cols"], plan_lt["rows"]) in downloads[-1].suggested_filename,
              "Tiled US Letter download: %s" % [d.suggested_filename for d in downloads])
        if len(downloads) >= 3:
            f3 = os.path.join(OUT_DIR, "03-mailer-box-artwork-tiled-USLetter.pdf")
            downloads[-1].save_as(f3)
            n = pdf_pages(open(f3, "rb").read())
            check(n == plan_lt["pages"] + 1, "tiled US Letter PDF page count (%s)" % n)
        page.click('#printModeSeg .seg-btn[data-printmode="dieline"]')
        page.click('#printSheetSeg .seg-btn[data-sheet="single"]')
        page.wait_for_timeout(150)
        page.click('[data-export="pdf"]')
        page.wait_for_timeout(2000)
        check(len(downloads) == 4 and downloads[-1].suggested_filename.endswith("-t1.5.pdf"), "dieline-only single-sheet download: %s" % downloads[-1].suggested_filename)
        if len(downloads) >= 4:
            f4 = os.path.join(OUT_DIR, "04-mailer-box-dieline-only-1to1.pdf")
            downloads[-1].save_as(f4)
            data = open(f4, "rb").read()
            check(pdf_pages(data) == 2, "dieline-only single-sheet PDF has 2 pages (%s)" % pdf_pages(data))
            check("DIELINE ONLY" in pdf_text(data, 0) and "Check scale = 100%" in pdf_text(data, 0), "dieline-only header shows mode + scale check")

        # ------------------------------------------------------------------ 7b. AI · Illustrator (paid, same design credit)
        n_before = len(downloads)
        page.click('[data-export="ai"]')
        page.wait_for_timeout(1800)
        check(len(downloads) == n_before + 1 and downloads[-1].suggested_filename.endswith(".ai"),
              "AI · Illustrator downloads a .ai file for the unlocked design: %s" % [d.suggested_filename for d in downloads])
        ai_ok = len(downloads) == n_before + 1 and not page.is_visible("#payDialog")
        check(ai_ok, "unlocked AI download needs no second paywall dialog")
        if len(downloads) == n_before + 1:
            f5 = os.path.join(OUT_DIR, "05-mailer-box-illustrator-compatible.ai")
            downloads[-1].save_as(f5)
            data = open(f5, "rb").read()
            check(data.startswith(b"%PDF-1.") and len(data) > 4000, "AI file is a real PDF-based vector file (%d bytes)" % len(data))
            check(pdf_pages(data) == 1, "AI file is a single 1:1 sheet page (%s)" % pdf_pages(data))
            check("Illustrator-compatible PDF" in pdf_text(data, 0), "AI page carries the honest Illustrator-compatible PDF (.ai) note")
            check("200x150x50mm" in downloads[-1].suggested_filename, "AI filename names the design: %s" % downloads[-1].suggested_filename)
            check(b"/Subtype /Image" not in data and b"/Subtype/Image" not in data, "AI file embeds no raster images (pure vector)")

        # ------------------------------------------------------------------ 8. Copy 3D share link
        page.click('#printModeSeg .seg-btn[data-printmode="artwork"]')
        page.evaluate("() => { window.PD_SHARE_URL = null; }")
        page.locator("#printOptions").scroll_into_view_if_needed()
        page.wait_for_timeout(120)
        page.click("#btnShare3d")
        page.wait_for_timeout(400)
        share_url = page.evaluate("() => window.PD_SHARE_URL")
        check(bool(share_url) and "#cfg=" in share_url, "Copy 3D share link builds a #cfg= URL")
        toast_txt = page.inner_text("#toast")
        check("share link copied" in toast_txt.lower() or share_url in toast_txt, "toast confirms the link copy: %s" % toast_txt[:80])
        clip = None
        try:
            clip = page.evaluate("() => navigator.clipboard.readText()")
        except Exception:
            clip = None
        if clip:
            check(clip == share_url, "clipboard holds the exact share link")
        if share_url and "#cfg=" in share_url:
            cfg = json.loads(b64url_decode(share_url.split("#cfg=", 1)[1]))
            check(cfg.get("L") == 200 and cfg.get("W") == 150 and cfg.get("H") == 50, "share payload carries L/W/H: %s" % [cfg.get("L"), cfg.get("W"), cfg.get("H")])
            check(cfg.get("f", {}).get("o") == "#f3efe4" and cfg.get("f", {}).get("i") == "#2f6f5e" and cfg.get("f", {}).get("g") == 1, "share payload carries finish + gloss")
            lid_x = cfg.get("p", {}).get("lid", {}).get("o", {})
            check(lid_x.get("a") == "AURORA" and lid_x.get("c") == "Small batch · 250 g", "share payload carries the Lid text")
            check("logo" not in lid_x and lid_x.get("ni") == 1, "share payload leaves the logo image out (ni flag only)")
            check(len(share_url) < 2500, "share URL stays short (%d chars)" % len(share_url))
        # the 3D view button copies the same link
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(350)
        page.evaluate("() => { window.PD_SHARE_URL = null; }")
        page.click("#share3dBtn")
        page.wait_for_timeout(300)
        share_url2 = page.evaluate("() => window.PD_SHARE_URL")
        check(bool(share_url2) and "#cfg=" in share_url2, "Copy 3D link in the 3D view bar also copies a #cfg= link")
        clean_view(page)
        page.screenshot(path=os.path.join(OUT_DIR, "desktop-generator-1280.png"))
        page.wait_for_timeout(200)

        check(not rec.unexpected_console(), "desktop: zero console errors %s" % rec.unexpected_console()[:3])
        check(not rec.page_errors, "desktop: zero page errors %s" % rec.page_errors[:3])
        check(not rec.failed_requests, "desktop: zero failed requests %s" % rec.failed_requests[:3])
        check(not rec.unexpected_http(), "desktop: zero unexpected HTTP errors %s" % rec.unexpected_http()[:3])

        # ------------------------------------------------------------------ 9. open the share link logged-out
        sctx = browser.new_context(viewport={"width": 1280, "height": 800})
        spage = sctx.new_page()
        srec = Recorder(spage)
        spage.goto(share_url, wait_until="networkidle")
        wait_dieline(spage)
        spage.wait_for_timeout(600)
        check(spage.is_visible("#view3d") and spage.is_hidden("#view2d"), "share link opens straight in the 3D view")
        check("is-active" in spage.get_attribute('.stage-tab[data-view="3d"]', "class"), "3D tab is active on the shared link")
        check(spage.input_value("#inputL") == "200" and spage.input_value("#inputW") == "150" and spage.input_value("#inputH") == "50", "shared link restores L/W/H")
        check(spage.inner_text("#outerColorHex") == "#F3EFE4" and spage.inner_text("#innerColorHex") == "#2F6F5E", "shared link restores outside/inside finish colours")
        check("is-active" in spage.get_attribute('#glossSeg .seg-btn[data-gloss="1"]', "class"), "shared link restores the gloss surface")
        # 3D renderer state (same box + design)
        dstate = spage.evaluate("""() => {
            const d = PDFoldView.design;
            const lid = d && d.panels && d.panels.lid && d.panels.lid.outer;
            const front = d && d.panels && d.panels.front && d.panels.front.outer;
            return {
                hasDesign: !!d, lidBg: lid ? lid.bg : null, hasLidTex: !!(lid && lid.tex),
                frontBg: front ? front.bg : null, hasFrontTex: !!(front && front.tex),
                outer: PDFoldView.outerColor, inner: PDFoldView.innerColor, gloss: PDFoldView.gloss,
                fold: PDFoldView.fold
            };
        }""")
        check(dstate["hasDesign"] and dstate["hasLidTex"], "shared 3D: Lid panel text texture restored (%s)" % dstate)
        check(dstate["frontBg"] == "#1b2a33" and dstate["hasFrontTex"], "shared 3D: Front panel background + text restored")
        check(dstate["outer"] == [243, 239, 228] and dstate["inner"] == [47, 111, 94] and dstate["gloss"] == 1, "shared 3D renderer has the same finish colours + gloss (%s)" % [dstate["outer"], dstate["inner"]])
        st = canvas_stats(spage)
        check(st["opaque"] > 80 and st["colours"] > 8, "shared 3D canvas renders the box (%s)" % {k: st[k] for k in ("opaque", "colours")})
        check(st["dark"] > 5, "shared 3D canvas shows the dark panel design pixels (%d)" % st["dark"])
        check("share" in spage.inner_text("#toast").lower() or "shared" in spage.inner_text("#toast").lower(), "shared link shows a short notice toast: %s" % spage.inner_text("#toast")[:90])
        # Panel editor reflects the shared text
        spage.click(".stage-tab[data-view='2d']")
        spage.wait_for_timeout(300)
        spage.click('#panelChips .panel-chip[data-face-id="lid"]')
        spage.wait_for_timeout(150)
        check(spage.input_value("#ppText1") == "AURORA" and spage.input_value("#ppText2") == "Small batch · 250 g", "Panel Editor shows the shared Lid text")
        check(spage.get_attribute('#dielineSvg g[data-layer="panels"] path[data-face-id="front"]', "fill") == "#1b2a33", "2D dieline shows the shared Front background colour")
        check(spage.get_attribute('#dielineSvg g[data-layer="panels"] path[data-face-id="lid"]', "fill") == "#f3efe4", "2D dieline shows the shared inside/outside finish colour on the Lid")
        check(spage.evaluate("() => { const p = document.querySelector('#ppLogoControls'); return p && p.hidden; }"), "shared link has no logo image (logo stays private)")
        spage.click(".stage-tab[data-view='3d']")
        spage.wait_for_timeout(450)
        no_horizontal_overflow(spage, "shared link desktop")
        spage.screenshot(path=os.path.join(OUT_DIR, "desktop-shared-3d-link.png"))
        check(not srec.unexpected_console(), "shared link: zero console errors %s" % srec.unexpected_console()[:3])
        check(not srec.page_errors, "shared link: zero page errors %s" % srec.page_errors[:3])
        check(not srec.failed_requests, "shared link: zero failed requests %s" % srec.failed_requests[:3])

        # ------------------------------------------------------------------ 10. damaged / malicious share hashes fall back safely
        bad_hashes = [
            ("%%%not-base64%%%", "garbage"),
            (b64url_encode("this is not json"), "not json"),
            (b64url_encode('{"v":1,"L":-5,"W":"x","H":null,"u":"km","m":"sideways","b":"nope","bl":999,"f":{"o":"red","i":123,"g":"yes"},"o":{"window_style":"<script>"},"p":{"nope":{"o":{"a":123}},"lid":"bad"},"t":"x"}'), "wrong types"),
            (b64url_encode('{"v":1,"p":"not-an-object","f":[],"o":[]}'), "bad containers"),
            (b64url_encode('{"v":9,"L":300}'), "unsupported version"),
            (b64url_encode("\u0000\u0001\u0002"), "control bytes"),
        ]
        for raw, label in bad_hashes:
            srec.clear()
            spage.goto(BASE + "/dieline/mailer-box?L=200&W=150&H=50#cfg=" + raw, wait_until="networkidle")
            wait_dieline(spage)
            spage.wait_for_timeout(350)
            check(not srec.page_errors and not srec.unexpected_console(), "broken share (%s): no page/console errors %s" % (label, (srec.page_errors + srec.unexpected_console())[:2]))
            vals = spage.evaluate("() => ({L: document.getElementById('inputL').value, W: document.getElementById('inputW').value, H: document.getElementById('inputH').value, out: document.getElementById('outerColorHex').textContent, err: !document.getElementById('genError').hidden})")
            check(vals["L"] == "200" and vals["W"] == "150" and vals["H"] == "50" and not vals["err"], "broken share (%s): falls back to the default 200×150×50 box safely (%s)" % (label, vals))
            check(spage.is_visible("#view2d"), "broken share (%s): stays on the normal 2D view" % label)
        # a partly-valid payload applies the valid fields and ignores the rest
        srec.clear()
        partial = b64url_encode('{"v":1,"L":123,"W":45,"H":67,"f":{"o":"#112233"},"p":"bad","o":{"window_style":"bogus"}}')
        spage.goto(BASE + "/dieline/mailer-box#cfg=" + partial, wait_until="networkidle")
        wait_dieline(spage)
        spage.wait_for_timeout(500)
        vals = spage.evaluate("() => ({L: document.getElementById('inputL').value, W: document.getElementById('inputW').value, out: document.getElementById('outerColorHex').textContent})")
        check(vals["L"] == "123" and vals["W"] == "45" and vals["out"] == "#112233", "partial share: valid fields applied, invalid panel block ignored (%s)" % vals)
        check(not srec.page_errors and not srec.unexpected_console(), "partial share: no page/console errors %s" % (srec.page_errors + srec.unexpected_console())[:2])
        sctx.close()

        # ------------------------------------------------------------------ 11. another structure exposes the same UI
        rec.clear()
        page.goto(BASE + "/dieline/tuck-end-carton", wait_until="networkidle")
        wait_dieline(page)
        wait_badge(page)
        badge = page.inner_text("#printPlanBadge")
        doc_t = g.build_dieline("tuck-end-carton", 60, 40, 20, units="mm", mode="inner", board="gsm300_400", bleed=3) if "gsm300_400" in g.BOARD_BY_KEY else None
        check("A4 tile" in badge and "US Letter tile" in badge, "tuck-end-carton: tile badge loads with its own plan (%s)" % badge[:90])
        check(page.is_visible("#printOptions") and page.is_visible("#btnShare3d"), "tuck-end-carton: print options + share button present")
        check(not rec.unexpected_console() and not rec.page_errors, "tuck-end-carton: zero console/page errors")

        # ------------------------------------------------------------------ 12. mobile 390×844
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        try:
            mctx.grant_permissions(["clipboard-read", "clipboard-write"])
        except Exception:
            pass
        mpage = mctx.new_page()
        mrec = Recorder(mpage)
        mpage.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(mpage)
        wait_badge(mpage)
        no_horizontal_overflow(mpage, "mobile 390 generator")
        check(mpage.is_visible("#printOptions"), "mobile: print options visible in the export bar")
        mpage.locator("#printOptions").scroll_into_view_if_needed()
        mpage.wait_for_timeout(200)
        mseg = mpage.evaluate("""() => {
            const segs = [...document.querySelectorAll('#printOptions .seg-btn')].map(e => e.getBoundingClientRect());
            const badge = document.getElementById('printPlanBadge').getBoundingClientRect();
            const bar = document.querySelector('.export-bar').getBoundingClientRect();
            return {segMinH: Math.min(...segs.map(r => r.height)), segMaxRight: Math.max(...segs.map(r => r.right)), barRight: bar.right, badgeW: badge.width, vw: window.innerWidth};
        }""")
        check(mseg["segMinH"] >= 36, "mobile: print option buttons are tappable (%.0fpx high)" % mseg["segMinH"])
        check(mseg["segMaxRight"] <= mseg["vw"] + 1, "mobile: print option buttons stay inside the viewport (%s)" % mseg)
        mbar = mpage.evaluate("""() => [...document.querySelectorAll('.export-actions .btn')].map(b => {
            const r = b.getBoundingClientRect();
            return {t: b.innerText.trim().replace(/\\s+/g, ' '), clip: b.scrollWidth > b.clientWidth + 1,
                    right: r.right, w: r.width, h: r.height, badges: b.querySelectorAll('.fmt-badge').length};
        })""")
        check(len(mbar) == 6 and all(x["badges"] == 1 for x in mbar),
              "mobile: all 6 export buttons carry one badge: %s" % [(x["t"], x["badges"]) for x in mbar])
        check(all(x["right"] <= 391 for x in mbar), "mobile: export buttons stay inside 390px: %s" % [(x["t"], round(x["right"])) for x in mbar])
        check(not any(x["clip"] for x in mbar), "mobile: no export button text is clipped: %s" % [(x["t"], x["clip"]) for x in mbar if x["clip"]])
        check(all(x["h"] >= 44 for x in mbar), "mobile: export buttons are 44px+ tall: %s" % [round(x["h"]) for x in mbar])
        mpage.click('#printModeSeg .seg-btn[data-printmode="artwork"]')
        mpage.click('#printSheetSeg .seg-btn[data-sheet="a4"]')
        mpage.wait_for_timeout(150)
        check("selected:" in mpage.inner_text("#printPlanBadge"), "mobile: tapping Artwork + Tiled A4 updates the badge")
        mpage.evaluate("() => { const t = document.getElementById('toast'); if (t) t.classList.remove('is-on'); }")
        mpage.wait_for_timeout(120)
        mpage.screenshot(path=os.path.join(OUT_DIR, "mobile-390-print-options.png"))
        mpage.locator(".export-bar").screenshot(path=os.path.join(OUT_DIR, "mobile-390-export-bar.png"))
        # share link on mobile (with a small design so the restored 3D can be checked)
        mpage.click('#outerFinishRow .swatch[data-finish="white"]')
        mpage.click('#panelChips .panel-chip[data-face-id="lid"]')
        mpage.fill("#ppText1", "MOBILE")
        mpage.wait_for_timeout(200)
        mpage.evaluate("() => { window.PD_SHARE_URL = null; }")
        mpage.locator("#btnShare3d").scroll_into_view_if_needed()
        mpage.click("#btnShare3d")
        mpage.wait_for_timeout(350)
        mshare = mpage.evaluate("() => window.PD_SHARE_URL")
        check(bool(mshare) and "#cfg=" in mshare, "mobile: Copy 3D share link builds a link")
        # 3D view share button touch target
        mpage.locator(".stage-tabs").scroll_into_view_if_needed()
        mpage.click('.stage-tab[data-view="3d"]')
        mpage.wait_for_timeout(400)
        sb = mpage.evaluate("() => { const e = document.getElementById('share3dBtn'); const b = e.getBoundingClientRect(); const bar = document.querySelector('.fold-actions').getBoundingClientRect(); return {h: b.height, w: b.width, right: b.right, barRight: bar.right, vw: window.innerWidth, clipped: e.scrollWidth > e.clientWidth + 1}; }")
        check(sb["w"] > 0 and sb["h"] >= 40, "mobile: Copy 3D link in the 3D bar is a 40px+ touch target (%s)" % sb)
        check(sb["right"] <= sb["vw"] + 1 and not sb["clipped"], "mobile: 3D share button stays inside the viewport and its label is not clipped (%s)" % sb)
        fb = mpage.evaluate("() => [...document.querySelectorAll('.fold-actions button')].map(e => ({t: e.textContent.trim(), clipped: e.scrollWidth > e.clientWidth + 1, h: e.getBoundingClientRect().height}))")
        check(all(not x["clipped"] for x in fb) and all(x["h"] >= 40 for x in fb), "mobile: no fold-bar button is clipped and all are 40px+ (%s)" % fb)
        no_horizontal_overflow(mpage, "mobile 390 3D view")
        mpage.screenshot(path=os.path.join(OUT_DIR, "mobile-390-3d-share-button.png"))
        # open the shared link on mobile
        if mshare:
            mpage.goto(mshare, wait_until="networkidle")
            wait_dieline(mpage)
            mpage.wait_for_timeout(600)
            check(mpage.is_visible("#view3d"), "mobile: shared link opens in the 3D view")
            no_horizontal_overflow(mpage, "mobile 390 shared 3D")
            st = canvas_stats(mpage)
            check(st["opaque"] > 60, "mobile: shared 3D canvas renders (%s)" % {k: st[k] for k in ("opaque", "colours")})
            check(mpage.input_value("#inputL") == "200", "mobile: shared link keeps the size")
            check(mpage.inner_text("#outerColorHex") == "#F3EFE4", "mobile: shared link restores the white outside finish")
            mst = mpage.evaluate("() => { const d = PDFoldView.design; const lid = d && d.panels && d.panels.lid && d.panels.lid.outer; return {tex: !!(lid && lid.tex)}; }")
            check(mst["tex"], "mobile: shared 3D shows the Lid text texture (%s)" % mst)
            mpage.evaluate("() => { const t = document.getElementById('toast'); if (t) t.classList.remove('is-on'); }")
            mpage.wait_for_timeout(150)
            mpage.screenshot(path=os.path.join(OUT_DIR, "mobile-390-shared-3d.png"))
        check(not mrec.unexpected_console(), "mobile: zero console errors %s" % mrec.unexpected_console()[:3])
        check(not mrec.page_errors, "mobile: zero page errors %s" % mrec.page_errors[:3])
        check(not mrec.failed_requests, "mobile: zero failed requests %s" % mrec.failed_requests[:3])
        mctx.close()
        ctx.close()
        browser.close()
    server.shutdown()
    print("\nPRINT/SHARE E2E: %d passed, %d failed" % (len(PASSES), len(FAILURES)))
    if FAILURES:
        print("FAILURES:")
        for f in FAILURES:
            print(" -", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run())
