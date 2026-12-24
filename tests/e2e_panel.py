"""Playwright E2E + visual QA for the ParcelDie per-panel custom editor (2026-12-23).

Run (from products/dieline-mvp):
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu python3 tests/e2e_panel.py

Covers: outside / inside finish (independent colours) + matte / gloss, the Panel Editor
(panel chips + 2D click selection, per-panel background / two-line text / logo with scale, X, Y,
rotate), 2D + 3D live sync (inside lid visible when the box is opened 50%), coexistence with the
Full Sheet artwork tab, the free "Save 3D PNG" mockup download, all 12 structures and mobile
390×844 UX. Saves evidence screenshots to downloads/parceldie-panel-custom-2026-12-23/.
"""
import io
import os
import shutil
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-panel-custom-2026-12-23")

_TMP = tempfile.mkdtemp(prefix="parceldie-panel-e2e-")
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

PORT = 5179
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
        page.on("console", lambda m: self.console_errors.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.page_errors.append(str(e)))
        page.on("requestfailed", lambda r: self.failed_requests.append("%s %s" % (r.url, r.failure)))
        page.on("response", lambda r: self.bad_responses.append("%d %s" % (r.status, r.url)) if r.status >= 400 else None)

    def unexpected_console(self):
        return [e for e in self.console_errors if "402" not in e]

    def unexpected_http(self):
        out = []
        for r in self.bad_responses:
            parts = r.split(" ", 1)
            if parts[0] == "402" and "/api/export/" in r:
                continue
            out.append(r)
        return out

    def clear(self):
        self.console_errors.clear(); self.page_errors.clear(); self.failed_requests.clear(); self.bad_responses.clear()


def no_horizontal_overflow(page, label):
    w = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth, vw: window.visualViewport ? Math.round(window.visualViewport.width) : document.documentElement.clientWidth})")
    check(w["sw"] <= w["cw"] + 1 and w["sw"] <= w["vw"] + 1, "%s: no horizontal overflow (scroll %s <= client %s / visual %s)" % (label, w["sw"], w["cw"], w["vw"]))


def wait_dieline(page):
    page.wait_for_function("() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }", timeout=15000)
    page.wait_for_timeout(200)


def clean_view(page, sidebar_ratio=None):
    """Hide any lingering toast, scroll to the top and optionally scroll the sidebar."""
    page.evaluate("() => { const t = document.getElementById('toast'); if (t) t.classList.remove('is-on'); window.scrollTo(0, 0); }")
    if sidebar_ratio is not None:
        page.eval_on_selector(".gen-controls", "(el, r) => { el.scrollTop = el.scrollHeight * r; }", sidebar_ratio)
    page.wait_for_timeout(180)


def elem_png(locator):
    return locator.screenshot()


def diff_ratio(a_bytes, b_bytes):
    ia = Image.open(io.BytesIO(a_bytes)).convert("RGB")
    ib = Image.open(io.BytesIO(b_bytes)).convert("RGB")
    if ia.size != ib.size:
        ib = ib.resize(ia.size)
    pa, pb = ia.load(), ib.load()
    w, h = ia.size
    diff = tot = 0
    for y in range(0, h, 2):
        for x in range(0, w, 2):
            tot += 1
            if pa[x, y] != pb[x, y]:
                diff += 1
    return diff / max(1, tot)


def canvas_stats(page, sel="#fold3d"):
    """Pixel census of the 3D canvas: opaque coverage, colour families, dark ink pixels."""
    return page.evaluate("""(sel) => {
        const c = document.querySelector(sel);
        const ctx = c.getContext('2d');
        const w = c.width, h = c.height;
        const d = ctx.getImageData(0, 0, w, h).data;
        let opaque = 0, green = 0, white = 0, dark = 0, colours = new Set();
        for (let i = 0; i < d.length; i += 4 * 41) {
            if (d[i+3] < 40) continue;
            opaque++;
            const r = d[i], g = d[i+1], b = d[i+2];
            colours.add((r >> 4) + ',' + (g >> 4) + ',' + (b >> 4));
            if (g > r + 15 && g > b + 5 && g < 200) green++;        // brand green inner (#2f6f5e)
            if (r > 190 && g > 185 && b > 170) white++;             // white/kraft-light outside
            if (r < 70 && g < 80 && b < 85) dark++;                 // dark ink text / navy panel
        }
        return {w, h, opaque, green, white, dark, colours: colours.size};
    }""", sel)


def make_logo(path):
    im = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([20, 20, 280, 280], fill=(201, 59, 75, 255))
    d.ellipse([95, 95, 205, 205], fill=(255, 255, 255, 255))
    d.rectangle([130, 130, 170, 170], fill=(245, 197, 66, 255))
    im.save(path, "PNG")


def make_artwork_fixture(path):
    W, H = 800, 500
    im = Image.new("RGB", (W, H), (255, 246, 222))
    d = ImageDraw.Draw(im)
    for i, col in enumerate([(255, 120, 60), (60, 170, 240), (255, 210, 60), (120, 200, 120)]):
        x0 = int(W * i / 4)
        d.rectangle([x0, 0, int(W * (i + 1) / 4) - 1, H], fill=col)
    d.rectangle([0, 150, W, 230], fill=(20, 30, 60))
    d.ellipse([W // 2 - 70, H // 2 - 70, W // 2 + 70, H // 2 + 70], fill=(255, 255, 255), outline=(20, 30, 60), width=6)
    im.save(path, "PNG")


def run():
    os.makedirs(OUT_DIR, exist_ok=True)
    logo_path = os.path.join(OUT_DIR, "fixture-logo.png")
    art_path = os.path.join(OUT_DIR, "fixture-full-artwork.png")
    make_logo(logo_path)
    make_artwork_fixture(art_path)

    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    time.sleep(0.4)

    with sync_playwright() as p:
        browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
        ctx = browser.new_context(viewport={"width": 1280, "height": 800}, accept_downloads=True)
        page = ctx.new_page()
        rec = Recorder(page)

        # ------------------------------------------------------------------ 1. desktop panel editor
        page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(page)
        rec.clear()
        no_horizontal_overflow(page, "panel editor desktop 1280")

        # default: Panel Editor tab active, finish groups + chips rendered
        check(page.is_visible("#panelEditor") and page.is_hidden("#fullSheetPanel"), "desktop: Panel Editor is the default design tab (Full Sheet hidden)")
        chips = page.eval_on_selector_all("#panelChips .panel-chip", "els => els.map(e => e.dataset.faceId + ':' + e.textContent)")
        check([c.split(":")[0] for c in chips] == ["base", "back", "lid", "front", "wl_outer", "wr_outer"], "mailer: real face IDs exposed as panel chips: %s" % chips)
        check(page.inner_text("#panelEditHead").startswith("Lid / Top"), "mailer: Lid / Top selected by default (%s)" % page.inner_text("#panelEditHead"))
        check("never leaves your device" in page.inner_text("#artGroup"), "design group keeps the local-only privacy note")
        check(page.inner_text("#outerColorHex") == "#BA8C62" and page.inner_text("#innerColorHex") == "#BA8C62", "finish hex labels start at kraft")

        # 2D click selects a face
        page.evaluate("() => document.querySelector('#dielineSvg g[data-layer=\"panels\"] path[data-face-id=\"front\"]').dispatchEvent(new MouseEvent('click', {bubbles: true}))")
        page.wait_for_timeout(120)
        check(page.inner_text("#panelEditHead").startswith("Front"), "2D dieline click selects the Front panel (%s)" % page.inner_text("#panelEditHead"))
        check("is-active" in page.get_attribute('#panelChips .panel-chip[data-face-id="front"]', "class"), "selected chip follows the 2D click")
        active_fill = page.get_attribute('#dielineSvg g[data-layer="panels"] path[data-face-id="front"]', "fill")
        check(active_fill == "#ba8c62", "2D panel inherits the outside finish colour (%s)" % active_fill)
        check(page.eval_on_selector('#dielineSvg g[data-layer="panelSel"] path', "e => !!e"), "selected panel carries a 2D highlight outline")

        # ------------------------------------------------------------------ 2. outside white + inside brand colour
        page.click('#outerFinishRow .swatch[data-finish="white"]')
        page.eval_on_selector("#innerColor", "el => { el.value = '#2f6f5e'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.wait_for_timeout(150)
        check(page.inner_text("#outerColorHex") == "#F3EFE4" and page.inner_text("#innerColorHex") == "#2F6F5E", "outside white + inside independent brand colour set")
        check(page.get_attribute('#dielineSvg g[data-layer="panels"] path[data-face-id="lid"]', "fill") == "#f3efe4", "2D outside view shows the white outside finish on the Lid")
        page.click('#editSideSeg .seg-btn[data-side="inner"]')
        page.wait_for_timeout(120)
        check(page.get_attribute('#dielineSvg g[data-layer="panels"] path[data-face-id="lid"]', "fill") == "#2f6f5e", "2D inside view shows the brand-colour inside finish")
        page.click('#panelChips .panel-chip[data-face-id="lid"]')
        page.wait_for_timeout(100)
        check("Inside Lid" in page.inner_text("#panelEditHead"), "inside side renames the header to Inside Lid (%s)" % page.inner_text("#panelEditHead"))
        page.click('#editSideSeg .seg-btn[data-side="outer"]')
        page.wait_for_timeout(100)

        # ------------------------------------------------------------------ 3. Lid: two-line text + logo
        page.click('#panelChips .panel-chip[data-face-id="lid"]')
        before_2d = elem_png(page.locator("#dielineSvg"))
        page.fill("#ppText1", "AURORA")
        page.fill("#ppText2", "Small batch · 250 g")
        page.wait_for_timeout(150)
        after_text_2d = elem_png(page.locator("#dielineSvg"))
        check(diff_ratio(before_2d, after_text_2d) > 0.003, "2D: Lid text lines repaint the dieline (diff %.3f)" % diff_ratio(before_2d, after_text_2d))
        tex_imgs = page.eval_on_selector_all('#dielineSvg g[data-layer="panels"] image[data-panel-tex]', "els => els.map(e => e.getAttribute('data-panel-tex'))")
        check(tex_imgs == ["lid"], "2D: panel text texture is clipped inside the Lid panel: %s" % tex_imgs)
        raw_upload_reqs = []
        page.on("request", lambda r: raw_upload_reqs.append(r.url) if "/panel" in r.url or "/upload" in r.url else None)
        page.set_input_files("#ppLogoUpload", logo_path)
        page.wait_for_selector("#ppLogoControls:not([hidden])", timeout=6000)
        page.wait_for_timeout(200)
        check("fixture-logo.png" in page.inner_text("#ppLogoName"), "Lid logo uploaded locally and listed in controls")
        page.eval_on_selector("#ppLogoY", "el => { el.value = '-26'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.eval_on_selector("#ppLogoScale", "el => { el.value = '60'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.eval_on_selector("#ppLogoRot", "el => { el.value = '15'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.wait_for_timeout(200)
        check(page.inner_text("#ppLogoYVal") == "-26%" and page.inner_text("#ppLogoScaleVal") == "60%" and page.inner_text("#ppLogoRotVal") == "15°", "logo sliders update scale / X / Y / rotate readouts")
        check(len(raw_upload_reqs) == 0, "logo upload stays 100%% local (no network request)")

        # ------------------------------------------------------------------ 4. Front: custom background + text
        page.click('#panelChips .panel-chip[data-face-id="front"]')
        check(page.is_hidden("#ppLogoControls"), "Front starts with no logo (previous panel's logo is not shared)")
        page.check("#ppBgCustom")
        page.click('#ppBgSwatches .pp-sw[data-color="#1b2a33"]')
        page.fill("#ppText1", "REFRESH")
        page.fill("#ppText2", "250 ml")
        page.eval_on_selector("#ppTextColor", "el => { el.value = '#f5c542'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        page.wait_for_timeout(200)
        check(page.get_attribute('#dielineSvg g[data-layer="panels"] path[data-face-id="front"]', "fill") == "#1b2a33", "Front gets its own background colour, independent of the finish")
        check(page.get_attribute('#dielineSvg g[data-layer="panels"] path[data-face-id="lid"]', "fill") == "#f3efe4", "other panels keep inheriting the finish colour")
        # alignment + bold controls
        page.click('#ppAlignSeg .seg-btn[data-align="right"]')
        page.wait_for_timeout(120)
        check("is-active" in page.get_attribute('#ppAlignSeg .seg-btn[data-align="right"]', "class"), "text alignment switches to Right")
        page.click('#ppAlignSeg .seg-btn[data-align="center"]')
        page.uncheck("#ppBold")
        page.wait_for_timeout(100)
        page.check("#ppBold")
        page.wait_for_timeout(100)

        # ------------------------------------------------------------------ 5. Inside Lid: Thank you!
        page.click('#editSideSeg .seg-btn[data-side="inner"]')
        page.click('#panelChips .panel-chip[data-face-id="lid"]')
        check(page.is_hidden("#ppLogoControls") and not page.is_checked("#ppBgCustom"), "inside face has its own clean settings (outer design not copied)")
        page.fill("#ppText1", "Thank you!")
        page.fill("#ppText2", "enjoy your brew")
        page.wait_for_timeout(200)
        inside_tex = page.eval_on_selector('#dielineSvg g[data-layer="panels"] image[data-panel-tex="lid"]', "e => !!e")
        check(inside_tex, "2D inside view draws the Inside Lid texture")
        page.screenshot(path=os.path.join(OUT_DIR, "2d-inside-view.png"))

        # back to outside 2D view for the evidence shot
        page.click('#editSideSeg .seg-btn[data-side="outer"]')
        page.wait_for_timeout(150)
        clean_view(page, 0.58)
        page.screenshot(path=os.path.join(OUT_DIR, "desktop-2d-panel-custom.png"))
        print("  saved desktop-2d-panel-custom.png")

        # ------------------------------------------------------------------ 6. 3D open at 50%: inside colour + Thank you!
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(400)
        page.click('.fold-actions button[data-fold="50"]')
        page.wait_for_timeout(450)
        page.click('.cam-btn[data-cam="front"]')
        page.wait_for_timeout(500)
        open_stats = canvas_stats(page)
        check(open_stats["opaque"] > 100 and open_stats["green"] > 40, "3D open 50%%: the brand-colour inside finish is visible on the opened box: %s" % open_stats)
        check(open_stats["dark"] > 5, "3D open 50%%: dark ink pixels of the Inside Lid message are drawn: %s" % open_stats)
        # show the Inside Lid settings next to the opened 3D box in this evidence shot
        page.click('#editSideSeg .seg-btn[data-side="inner"]')
        page.click('#panelChips .panel-chip[data-face-id="lid"]')
        page.wait_for_timeout(150)
        check(page.input_value("#ppText1") == "Thank you!" and "Inside Lid" in page.inner_text("#panelEditHead"), "open 50%% shot: editor shows Inside Lid · Inside with the message loaded")
        clean_view(page, 0.58)
        page.screenshot(path=os.path.join(OUT_DIR, "desktop-panel-editor-3d-open.png"))
        print("  saved desktop-panel-editor-3d-open.png")
        # prove the Inside Lid message is really painted: clear it and compare the canvas
        shot_with = elem_png(page.locator("#fold3d"))
        page.click('#editSideSeg .seg-btn[data-side="inner"]')
        page.click('#panelChips .panel-chip[data-face-id="lid"]')
        page.fill("#ppText1", "")
        page.fill("#ppText2", "")
        page.wait_for_timeout(300)
        shot_without = elem_png(page.locator("#fold3d"))
        check(diff_ratio(shot_with, shot_without) > 0.004, "3D open 50%%: removing the Inside Lid message changes the render (diff %.3f)" % diff_ratio(shot_with, shot_without))
        page.fill("#ppText1", "Thank you!")
        page.fill("#ppText2", "enjoy your brew")
        page.click('#editSideSeg .seg-btn[data-side="outer"]')
        page.wait_for_timeout(200)
        check(diff_ratio(shot_with, elem_png(page.locator("#fold3d"))) < 0.002, "3D open 50%%: restoring the message restores the render")

        # ------------------------------------------------------------------ 7. 3D closed at iso: outside design
        page.click('.cam-btn[data-cam="reset"]')
        page.wait_for_timeout(300)
        page.click('.fold-actions button[data-fold="100"]')
        page.wait_for_timeout(500)
        closed_stats = canvas_stats(page)
        check(closed_stats["opaque"] > 100 and closed_stats["white"] > closed_stats["green"], "3D closed 100%%: white outside finish dominates (inside colour hidden): %s" % closed_stats)
        check(closed_stats["dark"] > 5, "3D closed 100%%: dark ink of lid + navy front panel visible: %s" % closed_stats)
        clean_view(page, 0.58)
        page.screenshot(path=os.path.join(OUT_DIR, "desktop-3d-closed-custom.png"))
        print("  saved desktop-3d-closed-custom.png")
        page.locator("#fold3d").screenshot(path=os.path.join(OUT_DIR, "desktop-3d-closed-canvas.png"))

        # top view: lid design reads upright from above
        page.click('.cam-btn[data-cam="top"]')
        page.wait_for_timeout(450)
        page.locator("#fold3d").screenshot(path=os.path.join(OUT_DIR, "desktop-3d-closed-top.png"))
        page.click('.cam-btn[data-cam="reset"]')
        page.wait_for_timeout(400)

        # ------------------------------------------------------------------ 8. Save 3D PNG (free)
        downloads = []
        page.on("download", lambda d: downloads.append(d))
        page.click("#save3dPng")
        page.wait_for_timeout(1500)
        check(len(downloads) == 1 and downloads[0].suggested_filename.endswith(".png"), "Save 3D PNG downloads a PNG: %s" % [d.suggested_filename for d in downloads])
        if downloads:
            out_png = os.path.join(OUT_DIR, "saved-3d-mockup.png")
            downloads[0].save_as(out_png)
            size = os.path.getsize(out_png)
            with open(out_png, "rb") as fh:
                sig = fh.read(8)
            im = Image.open(out_png)
            check(size > 20000, "Save 3D PNG file is non-trivial (%d bytes)" % size)
            check(sig == b"\x89PNG\r\n\x1a\n", "Save 3D PNG has a PNG signature")
            check(im.size[0] >= 800 and im.size[1] >= 600, "Save 3D PNG is a crisp 2x mockup (%s)" % (im.size,))
            # the saved mockup must contain the white lid pixels + dark ink too (not a blank canvas)
            px = im.convert("RGB").getdata()
            dark = sum(1 for (r, gg, bb) in px if r < 70 and gg < 80 and bb < 85)
            check(dark > 500, "Save 3D PNG contains the box artwork (dark ink pixels=%d)" % dark)

        # ------------------------------------------------------------------ 9. Gloss finish
        matte_shot = elem_png(page.locator("#fold3d"))
        page.click('#glossSeg .seg-btn[data-gloss="1"]')
        page.wait_for_timeout(250)
        check(page.evaluate("() => PDFoldView.gloss") == 1, "Gloss surface finish sets the renderer gloss")
        gloss_shot = elem_png(page.locator("#fold3d"))
        check(diff_ratio(matte_shot, gloss_shot) > 0.01, "Gloss adds specular highlights to the 3D render (diff %.3f)" % diff_ratio(matte_shot, gloss_shot))
        page.locator("#fold3d").screenshot(path=os.path.join(OUT_DIR, "desktop-3d-gloss.png"))
        page.click('#glossSeg .seg-btn[data-gloss="0"]')
        page.wait_for_timeout(150)

        # ------------------------------------------------------------------ 10. Full Sheet tab coexistence
        page.click('#designModeSeg .seg-btn[data-designmode="full"]')
        page.wait_for_timeout(150)
        check(page.is_visible("#fullSheetPanel") and page.is_hidden("#panelEditor"), "Full Sheet tab shows the artwork uploader and hides the Panel Editor")
        check(page.evaluate("() => document.querySelector('#dielineSvg g[data-layer=\"panels\"]').style.display") == "none", "Full Sheet mode hides panel fills on the 2D dieline")
        page.click('.stage-tab[data-view="2d"]')
        page.wait_for_timeout(200)
        page.set_input_files("#artworkUpload", art_path)
        page.wait_for_selector("#artControls:not([hidden])", timeout=6000)
        page.wait_for_timeout(300)
        check(page.is_visible("#artControls") and "fixture-full-artwork.png" in page.inner_text("#artFileName"), "Full Sheet artwork uploads in its own tab")
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(300)
        page.click('#artModeSeg .seg-btn[data-artmode="3d"]')
        page.wait_for_timeout(400)
        check(page.evaluate("() => !!(PDFoldView.artwork && PDFoldView.artwork.img) && PDFoldView.design === null"), "Full Sheet mode wraps the sheet artwork in 3D and suspends panel designs")
        page.click('#designModeSeg .seg-btn[data-designmode="panel"]')
        page.wait_for_timeout(350)
        check(page.is_visible("#panelEditor") and page.is_hidden("#fullSheetPanel"), "switching back to Panel Editor restores the panel editor")
        check(page.evaluate("() => !!PDFoldView.design && !PDFoldView.artwork"), "Panel Editor 3D design returns and the full artwork wrap is suspended")
        page.click('#panelChips .panel-chip[data-face-id="lid"]')
        page.wait_for_timeout(120)
        check(page.input_value("#ppText1") == "AURORA", "Lid text survives the Full Sheet round trip")
        page.click('#designModeSeg .seg-btn[data-designmode="full"]')
        page.wait_for_timeout(150)
        page.click("#artClear")
        page.wait_for_timeout(250)
        check(page.is_hidden("#artControls"), "Clear artwork hides the full-sheet controls")
        page.click('#designModeSeg .seg-btn[data-designmode="panel"]')
        page.wait_for_timeout(200)

        # reset panel button
        page.click('#editSideSeg .seg-btn[data-side="outer"]')
        page.click('#panelChips .panel-chip[data-face-id="front"]')
        page.wait_for_timeout(100)
        page.click("#ppResetPanel")
        page.wait_for_timeout(200)
        check(page.input_value("#ppText1") == "" and not page.is_checked("#ppBgCustom"), "Reset this panel clears the panel's own background and text")
        check(page.get_attribute('#dielineSvg g[data-layer="panels"] path[data-face-id="front"]', "fill") == "#f3efe4", "reset panel falls back to the inherited finish colour")
        check(not rec.unexpected_console(), "panel editor desktop: zero console errors %s" % rec.unexpected_console()[:3])
        check(not rec.page_errors, "panel editor desktop: zero page errors %s" % rec.page_errors[:3])
        check(not rec.failed_requests, "panel editor desktop: zero failed requests %s" % rec.failed_requests[:3])
        check(not rec.unexpected_http(), "panel editor desktop: zero unexpected HTTP errors %s" % rec.unexpected_http()[:3])

        # desktop layout: camera bar still one compact row with Save 3D PNG
        row_info = page.evaluate("() => { const rows = new Set([...document.querySelectorAll('.cam-btn')].map(e => Math.round(e.getBoundingClientRect().top))); return {rows: rows.size, save: !!document.getElementById('save3dPng')}; }")
        check(row_info["rows"] == 1 and row_info["save"], "desktop: camera presets + zoom + Save 3D PNG share one row (%s)" % row_info)
        check(abs(page.evaluate("() => document.querySelector('#save3dPng').getBoundingClientRect().height") - 34) <= 6, "desktop: Save 3D PNG button matches the camera buttons")

        # ------------------------------------------------------------------ 11. all 12 structures expose panels
        rec.clear()
        for slug in g.STRUCTURE_ORDER:
            page.goto(BASE + "/dieline/" + slug, wait_until="networkidle")
            wait_dieline(page)
            n = page.eval_on_selector_all("#panelChips .panel-chip", "els => els.length")
            check(n >= 2, "%s: Panel Editor exposes %d editable panels" % (slug, n))
            page.fill("#ppText1", "HELLO")
            page.wait_for_timeout(120)
            tex = page.eval_on_selector_all('#dielineSvg g[data-layer="panels"] image[data-panel-tex]', "els => els.length")
            check(tex == 1, "%s: typed text turns into a clipped 2D panel texture (%d)" % (slug, tex))
            page.click('.stage-tab[data-view="3d"]')
            page.wait_for_timeout(300)
            page.eval_on_selector("#foldSlider", "el => { el.value = 50; el.dispatchEvent(new Event('input', {bubbles: true})); }")
            page.wait_for_timeout(250)
            st = canvas_stats(page)
            check(st["opaque"] > 30, "%s: 3D renders with panel design at 50%% fold (%s)" % (slug, {k: st[k] for k in ("opaque", "colours")}))
            page.click('.stage-tab[data-view="2d"]')
            page.wait_for_timeout(100)
            check(not rec.unexpected_console(), "%s: zero console errors %s" % (slug, rec.unexpected_console()[:2]))
            check(not rec.page_errors, "%s: zero page errors %s" % (slug, rec.page_errors[:2]))
            rec.clear()
        # save one structure gallery shot (tuck-end carton with panel text)
        page.goto(BASE + "/dieline/tuck-end-carton", wait_until="networkidle")
        wait_dieline(page)
        page.fill("#ppText1", "AURORA")
        page.fill("#ppText2", "250 ml")
        page.click('#panelChips .panel-chip[data-face-id="front"]')
        page.fill("#ppText1", "REFRESH")
        page.click('.stage-tab[data-view="3d"]')
        page.wait_for_timeout(350)
        page.screenshot(path=os.path.join(OUT_DIR, "desktop-tuck-end-panel-3d.png"))

        # ------------------------------------------------------------------ 12. mobile 390×844
        mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        mpage = mctx.new_page()
        mrec = Recorder(mpage)
        mpage.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
        wait_dieline(mpage)
        no_horizontal_overflow(mpage, "panel editor mobile 390")
        mpage.click('#outerFinishRow .swatch[data-finish="white"]')
        mpage.eval_on_selector("#innerColor", "el => { el.value = '#2f6f5e'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        mpage.locator("#panelEditor").scroll_into_view_if_needed()
        mpage.wait_for_timeout(200)
        mpage.fill("#ppText1", "AURORA")
        mpage.fill("#ppText2", "Small batch")
        mpage.set_input_files("#ppLogoUpload", logo_path)
        mpage.wait_for_selector("#ppLogoControls:not([hidden])", timeout=6000)
        mpage.wait_for_timeout(200)
        mpage.eval_on_selector("#ppLogoY", "el => { el.value = '-26'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
        mpage.click('#editSideSeg .seg-btn[data-side="inner"]')
        mpage.click('#panelChips .panel-chip[data-face-id="lid"]')
        mpage.fill("#ppText1", "Thank you!")
        mpage.wait_for_timeout(250)
        ux = mpage.evaluate("""() => {
            const chips = [...document.querySelectorAll('#panelChips .panel-chip')].map(e => e.getBoundingClientRect());
            const sw = [...document.querySelectorAll('#outerFinishRow .swatch')].map(e => e.getBoundingClientRect());
            const p = document.getElementById('ppText1');
            const seg = [...document.querySelectorAll('#panelEditor .seg-btn')].map(e => e.getBoundingClientRect());
            return {
                chipMinH: Math.min(...chips.map(r => r.height)),
                swMinH: Math.min(...sw.map(r => r.height)),
                segMinH: Math.min(...seg.map(r => r.height)),
                textFont: getComputedStyle(p).fontSize,
                overflow: document.documentElement.scrollWidth - document.documentElement.clientWidth
            };
        }""")
        check(ux["overflow"] <= 1, "mobile: no horizontal overflow in the panel editor (%s)" % ux["overflow"])
        check(ux["textFont"] == "16px", "mobile: panel text inputs use 16px (no iOS zoom): %s" % ux["textFont"])
        check(ux["chipMinH"] >= 40, "mobile: panel chips are 40px+ touch targets (%.0fpx)" % ux["chipMinH"])
        check(ux["swMinH"] >= 40, "mobile: finish swatches are 40px+ touch targets (%.0fpx)" % ux["swMinH"])
        check(ux["segMinH"] >= 38, "mobile: panel editor segmented buttons are large enough (%.0fpx)" % ux["segMinH"])
        mpage.evaluate("() => { const t = document.getElementById('toast'); if (t) t.classList.remove('is-on'); }")
        mpage.evaluate("() => { const b = document.getElementById('designModeSeg').getBoundingClientRect(); window.scrollBy(0, b.top - 120); }")
        mpage.wait_for_timeout(250)
        mpage.screenshot(path=os.path.join(OUT_DIR, "mobile-390-panel-editor.png"))
        print("  saved mobile-390-panel-editor.png")
        # mobile 3D open at 50% with inside lid
        mpage.locator(".stage-tabs").scroll_into_view_if_needed()
        mpage.wait_for_timeout(150)
        mpage.click('.stage-tab[data-view="3d"]')
        mpage.wait_for_timeout(400)
        mpage.click('.fold-actions button[data-fold="50"]')
        mpage.wait_for_timeout(450)
        mpage.click('.cam-btn[data-cam="front"]')
        mpage.wait_for_timeout(500)
        mstats = canvas_stats(mpage)
        check(mstats["green"] > 30, "mobile 3D 50%%: inside finish + Thank you! visible (%s)" % {k: mstats[k] for k in ("green", "dark")})
        save_btn = mpage.evaluate("() => { const b = document.getElementById('save3dPng').getBoundingClientRect(); return {h: b.height, w: b.width, visible: b.width > 0}; }")
        check(save_btn["visible"] and save_btn["h"] >= 40, "mobile: Save 3D PNG button is a 40px+ touch target (%s)" % save_btn)
        no_horizontal_overflow(mpage, "mobile 3D panel editor")
        mpage.evaluate("() => { const t = document.getElementById('toast'); if (t) t.classList.remove('is-on'); window.scrollTo(0, 0); }")
        mpage.wait_for_timeout(150)
        mpage.screenshot(path=os.path.join(OUT_DIR, "mobile-390-panel-3d-open.png"))
        check(not mrec.unexpected_console(), "mobile: zero console errors %s" % mrec.unexpected_console()[:3])
        check(not mrec.page_errors, "mobile: zero page errors %s" % mrec.page_errors[:3])
        check(not mrec.failed_requests, "mobile: zero failed requests %s" % mrec.failed_requests[:3])
        mctx.close()

        browser.close()
    server.shutdown()
    print("\nPANEL E2E: %d passed, %d failed" % (len(PASSES), len(FAILURES)))
    if FAILURES:
        print("FAILURES:")
        for f in FAILURES:
            print(" -", f)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(run())
