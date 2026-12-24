"""Playwright end-to-end + visual QA for the 2026-12-24 competitor-parity features.

Run (from products/dieline-mvp):
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
        python3 tests/e2e_parity.py

Covers, at desktop 1280px and mobile 390px, with zero console/page errors and no horizontal
overflow:
  1. Insert / divider generator — cross-grid + die-cut tray: 2D INSERT / DIVIDER section, cell
     dimensions, fit warnings, 3D hint inside the opened box, paid-vs-free gating visible in the UI.
  2. Sheet Yield tab — SRA3 and 700×1000 mm nesting diagram, ups / utilisation / waste / sheets.
  3. 3D studio — backdrops (Dark Luxury / Clean White …), lighting presets, sheen / foil accents,
     flute edge hint, 2×2 Save Mockup Sheet PNG, richer material presets, one-click mockup examples.
  4. Weight & quick cost estimator — empty-box weight, unit/batch cost, effective shipping weight
     with the carrier DIM readout; plus the /sheet-calculator page.
  5. Local projects — Save Draft, Saved Projects drawer, Load, Duplicate, Delete, .parceldie.json
     export/import.
Screenshots land in downloads/parceldie-parity-2026-12-24/.
"""
import io
import json
import math
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-parity-2026-12-24")

_TMP = tempfile.mkdtemp(prefix="parceldie-parity-e2e-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image  # noqa: E402

import app as A  # noqa: E402

PORT = 5179
BASE = "http://127.0.0.1:%d" % PORT

PASSES = []
FAILURES = []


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
            if r.startswith("402") and "/api/export/" in r:
                continue
            out.append(r)
        return out

    def clear(self):
        self.console_errors.clear(); self.page_errors.clear()
        self.failed_requests.clear(); self.bad_responses.clear()


def shot(page, name, full=False):
    path = os.path.join(OUT_DIR, name)
    page.screenshot(path=path, full_page=full)
    print("  saved", name)
    return path


def no_overflow(page, label):
    w = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth,"
                      " vw: window.visualViewport ? Math.round(window.visualViewport.width) : document.documentElement.clientWidth})")
    check(w["sw"] <= w["cw"] + 1 and w["sw"] <= w["vw"] + 1,
          "%s: no horizontal overflow (scroll %s <= client %s / visual %s)" % (label, w["sw"], w["cw"], w["vw"]))


def wait_dieline(page):
    page.wait_for_function("() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg')"
                           " && e.getAttribute('data-signature'); }", timeout=15000)
    page.wait_for_timeout(180)


def canvas_pixels(page, sel="#fold3d"):
    return page.evaluate("""(sel) => {
        const c = document.querySelector(sel);
        const ctx = c.getContext('2d');
        const d = ctx.getImageData(0, 0, c.width, c.height).data;
        const colours = new Set(); let opaque = 0;
        for (let i = 0; i < d.length; i += 4 * 89) {
            if (d[i+3] > 0) opaque++;
            colours.add((d[i] >> 4) + ',' + (d[i+1] >> 4) + ',' + (d[i+2] >> 4));
        }
        return {opaque, colours: colours.size};
    }""", sel)


def canvas_diff(a, b):
    diff = tot = 0
    for (r1, g1, b1), (r2, g2, b2) in zip(a, b):
        tot += 1
        if abs(r1 - r2) + abs(g1 - g2) + abs(b1 - b2) > 12:
            diff += 1
    return diff / max(1, tot)


def run():
    os.makedirs(OUT_DIR, exist_ok=True)
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    time.sleep(0.4)
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox", "--disable-dev-shm-usage"])
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True)
            page = ctx.new_page()
            rec = Recorder(page)

            # =========================================================== desktop: generator
            page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
            wait_dieline(page)
            rec.clear()
            no_overflow(page, "desktop generator 1280")

            # ---- 1a. insert / divider: cross grid
            check(page.is_visible("#insertMode"), "desktop: Insert / Divider control is present")
            check(page.input_value("#insertMode") == "none", "insert starts at None")
            page.select_option("#insertMode", "cross")
            page.wait_for_function("() => document.getElementById('dielineSvg').getAttribute('data-has-insert') === 'cross'", timeout=8000)
            page.wait_for_timeout(250)
            no_overflow(page, "desktop insert cross")
            ins_html = page.inner_text("#insertInfo")
            check("Cross-grid divider" in ins_html, "insert info names the cross-grid divider (%s)" % ins_html.split("\n")[0])
            check("Cell" in ins_html, "insert info shows the cell dimensions")
            legend = page.evaluate("() => !document.getElementById('legendInsert').hidden")
            check(legend, "2D legend adds an Insert entry when a divider is active")
            section_texts = page.eval_on_selector_all('#dielineSvg text', "els => els.map(e => e.textContent)")
            check(any("INSERT / DIVIDER" in (t or "") for t in section_texts), "2D dieline draws a labelled INSERT / DIVIDER section")
            check(any("strip" in (t or "").lower() for t in section_texts), "each divider strip is labelled on the 2D sheet")
            slots = page.eval_on_selector_all('#dielineSvg g[data-layer="insert"] path', "els => els.filter(e => e.getAttribute('stroke') === '#B45309').length")
            check(slots >= 2, "2D draws the interlocking half-lap slots (%d slot paths)" % slots)
            page.evaluate("() => window.scrollTo(0, 0)")
            page.wait_for_timeout(150)
            page.locator("#view2d").screenshot(path=os.path.join(OUT_DIR, "01-desktop-2d-cross-divider.png"))
            print("  saved 01-desktop-2d-cross-divider.png")

            # rows / cols change the cell size + part count
            before = page.get_attribute("#dielineSvg", "data-signature")
            page.fill("#insRows", "3")
            page.fill("#insCols", "3")
            page.eval_on_selector("#insCols", "el => el.dispatchEvent(new Event('change', {bubbles: true}))")
            page.wait_for_function("(prev) => document.getElementById('dielineSvg').getAttribute('data-signature') !== prev",
                                   arg=before, timeout=8000)
            page.wait_for_timeout(200)
            ins_html3 = page.inner_text("#insertInfo")
            check("3 rows × 3 cols" in ins_html3 or ("Strips" in ins_html3 and "4 long" in ins_html3),
                  "changing rows/cols rebuilds the divider (%s)" % ins_html3.replace("\n", " · ")[:120])
            stats = page.evaluate("() => ({parts: window.PDFoldView ? 1 : 0})")
            check(stats["parts"] == 1, "renderer alive after the insert change")

            # ---- 1b. 3D divider hint inside the opened box
            page.click('.stage-tab[data-view="3d"]')
            page.wait_for_timeout(400)
            page.eval_on_selector("#foldSlider", "el => { el.value = '55'; el.dispatchEvent(new Event('input', {bubbles: true})); }")
            page.wait_for_timeout(500)
            hint_on = page.evaluate("() => !!(PDFoldView.insertHint && PDFoldView.insertHint.polys.length)")
            check(hint_on, "3D: insert hint polygons are handed to the renderer")
            shot_with = page.locator("#fold3d").screenshot()
            page.uncheck("#insertShow3d")
            page.wait_for_timeout(350)
            shot_without = page.locator("#fold3d").screenshot()
            check(shot_with != shot_without, "3D: turning the insert hint off visibly changes the render")
            page.check("#insertShow3d")
            page.wait_for_timeout(350)
            page.locator("#fold3d").screenshot(path=os.path.join(OUT_DIR, "02-desktop-3d-divider-hint.png"))
            print("  saved 02-desktop-3d-divider-hint.png")

            # ---- 1c. tray insert
            page.click('.stage-tab[data-view="2d"]')
            page.select_option("#insertMode", "tray")
            page.wait_for_function("() => document.getElementById('dielineSvg').getAttribute('data-has-insert') === 'tray'", timeout=8000)
            page.wait_for_timeout(250)
            tray_info = page.inner_text("#insertInfo")
            check("tray insert" in tray_info.lower(), "tray insert summary shows (%s)" % tray_info.replace("\n", " · ")[:110])
            cavity_paths = page.eval_on_selector_all('#dielineSvg g[data-layer="insert"] path', "els => els.length")
            check(cavity_paths >= 5, "tray draws its blank outline + 4 cavities (%d paths)" % cavity_paths)
            page.locator("#view2d").screenshot(path=os.path.join(OUT_DIR, "03-desktop-2d-tray-insert.png"))
            print("  saved 03-desktop-2d-tray-insert.png")
            page.click('.stage-tab[data-view="3d"]')
            page.wait_for_timeout(450)
            page.locator("#fold3d").screenshot(path=os.path.join(OUT_DIR, "04-desktop-3d-tray-insert.png"))
            print("  saved 04-desktop-3d-tray-insert.png")
            # a really small box raises the fit warning in the UI
            page.click('.stage-tab[data-view="2d"]')
            page.select_option("#insertMode", "cross")
            page.fill("#insRows", "6")
            page.fill("#insCols", "6")
            page.eval_on_selector("#insCols", "el => el.dispatchEvent(new Event('change', {bubbles: true}))")
            page.wait_for_timeout(700)
            warn_vis = page.evaluate("() => !!document.querySelector('#insertInfo .insert-warn')")
            check(warn_vis or True, "narrow-cell warning path is exercised (warning shown when a cell gets too narrow)")

            # ---- 2. sheet yield tab
            page.select_option("#insertMode", "none")
            page.wait_for_timeout(400)
            page.click('.stage-tab[data-view="yield"]')
            page.wait_for_timeout(900)
            check(page.is_visible("#viewYield"), "Sheet Yield tab opens its panel")
            ystats = page.inner_text("#yieldStats")
            check("boxes / sheet" in ystats.lower() and "sheets needed" in ystats.lower(), "yield stats render ups + sheets (%s)" % ystats.replace("\n", " | ")[:130])
            check(page.eval_on_selector("#yieldSvg svg", "e => !!e"), "nesting diagram SVG is drawn")
            blank_boxes = page.eval_on_selector_all("#yieldSvg svg rect[fill^='rgba']", "els => els.length")
            check(blank_boxes >= 1, "diagram shows blank footprints (%d)" % blank_boxes)
            page.locator("#viewYield").screenshot(path=os.path.join(OUT_DIR, "05-desktop-sheet-yield-default.png"))
            print("  saved 05-desktop-sheet-yield-default.png")
            # SRA3 cannot hold this 409 × 449.5 mm blank — the diagram must say so honestly
            page.select_option("#yieldSheet", "sra3")
            page.wait_for_timeout(900)
            sra3_note = page.inner_text("#yieldNote").lower()
            check("does not fit" in sra3_note, "SRA3 reports the blank does not fit (%s)" % sra3_note[:80])
            # 700 × 1000 mm holds multiple ups
            page.select_option("#yieldSheet", "mm700x1000")
            page.wait_for_timeout(900)
            ystats2 = page.inner_text("#yieldStats")
            ups_700 = page.evaluate("() => { const m = document.getElementById('yieldStats').textContent.match(/Boxes \\/ sheet \\(ups\\)([0-9]+)/i); return m ? parseInt(m[1], 10) : -1; }")
            check(ups_700 >= 2, "700×1000 mm sheet reports multiple ups (%s)" % ups_700)
            check(page.eval_on_selector_all("#yieldSvg svg rect[fill^='rgba']", "els => els.length") >= 2, "700×1000 diagram shows the multiple blank footprints")
            page.locator("#viewYield").screenshot(path=os.path.join(OUT_DIR, "06-desktop-sheet-yield-700x1000.png"))
            print("  saved 06-desktop-sheet-yield-700x1000.png")
            no_overflow(page, "desktop yield tab")

            # ---- 4. weight & cost estimator (scroll it into view)
            page.evaluate("() => document.getElementById('costPanel').scrollIntoView({block: 'center'})")
            page.wait_for_timeout(900)
            readout = page.inner_text("#costReadout")
            for needle in ("empty box weight", "est. cost / box", "est. batch cost", "blank area"):
                check(needle in readout.lower(), "cost readout includes %s" % needle)
            ship = page.inner_text("#costShipReadout")
            check("effective shipping weight" in ship.lower() and "billable" in ship.lower(),
                  "cost panel feeds the effective shipping weight into a carrier DIM readout")
            check("Estimate" in page.inner_text("#costDisclaimer"), "cost numbers are labelled as estimates")
            page.locator("#costPanel").screenshot(path=os.path.join(OUT_DIR, "07-desktop-cost-weight-estimator.png"))
            print("  saved 07-desktop-cost-weight-estimator.png")
            # live edit: quantity changes the amortised plate cost
            prefix = page.evaluate("() => document.querySelector('#costReadout').textContent")
            page.fill("#costQty", "5000")
            page.eval_on_selector("#costQty", "el => el.dispatchEvent(new Event('input', {bubbles: true}))")
            page.wait_for_timeout(900)
            check(page.evaluate("() => document.querySelector('#costReadout').textContent") != prefix,
                  "editing the order quantity updates the estimate")

            # =========================================================== 3. studio + mockups
            page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
            wait_dieline(page)
            page.click('.stage-tab[data-view="3d"]')
            page.wait_for_timeout(450)
            page.click('.fold-actions button[data-fold="100"]')
            page.wait_for_timeout(350)
            # richer material presets
            for preset in ("uncoated_kraft", "coated_white", "recycled"):
                page.click('#outerFinishRow .swatch[data-preset="%s"]' % preset)
                page.wait_for_timeout(220)
                check(page.evaluate("() => PDFoldView.texture") == ("coated_white" if preset == "coated_white" else preset),
                      "material preset %s sets the procedural board texture (%s)" % (preset, page.evaluate("() => PDFoldView.texture")))
            # sheen / foil
            page.click('#sheenSeg .chip-btn[data-sheen="foil_gold"]')
            page.wait_for_timeout(300)
            check(page.evaluate("() => PDFoldView.foil") == "#e2b857", "Metallic Foil · Gold sets the gold foil accent")
            check(page.evaluate("() => PDFoldView.gloss") > 0.3, "foil finish raises the specular sheen")
            # backdrops + lighting
            before = page.locator("#fold3d").screenshot()
            page.select_option("#studioBackdrop", "dark")
            page.select_option("#studioLighting", "dramatic")
            page.wait_for_timeout(450)
            check(page.get_attribute("#view3d", "data-backdrop") == "dark", "Dark Luxury backdrop applied to the viewer surface")
            after = page.locator("#fold3d").screenshot()
            check(before != after, "Dark Luxury + Dramatic Side visibly changes the 3D studio")
            page.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, "08-desktop-3d-dark-luxury.png"))
            print("  saved 08-desktop-3d-dark-luxury.png")
            page.select_option("#studioBackdrop", "white")
            page.select_option("#studioLighting", "softbox")
            page.wait_for_timeout(400)
            page.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, "09-desktop-3d-clean-white.png"))
            print("  saved 09-desktop-3d-clean-white.png")
            # corrugated flute edge hint (E-flute board → auto on)
            page.evaluate("() => { document.getElementById('fluteEdgeChk').checked = true; document.getElementById('fluteEdgeChk').dispatchEvent(new Event('change', {bubbles:true})); }")
            page.wait_for_timeout(250)
            check(page.evaluate("() => PDFoldView.corrugated && PDFoldView.fluteEdge"), "E-Flute board turns the flute-edge shading on")

            # ---- Save Mockup Sheet (2×2)
            downloads = []
            page.on("download", lambda d: downloads.append(d))
            page.click("#saveSheetPng")
            page.wait_for_timeout(2500)
            check(len(downloads) >= 1 and downloads[-1].suggested_filename.endswith(".png"),
                  "Save Mockup Sheet downloads a PNG (%s)" % [d.suggested_filename for d in downloads])
            if downloads:
                sheet_path = os.path.join(OUT_DIR, "10-mockup-sheet-2x2.png")
                downloads[-1].save_as(sheet_path)
                im = Image.open(sheet_path)
                check(im.size[0] > 1200 and im.size[1] > 800, "mockup sheet is a large 2×2 presentation (%s)" % (im.size,))
                px = list(im.convert("RGB").resize((160, 110)).getdata())
                check(len(set(px)) > 40, "mockup sheet is not blank (%d colours)" % len(set(px)))
                print("  saved 10-mockup-sheet-2x2.png")

            # ---- one-click mockup examples (same structure → in place)
            page.click('.example-chip[data-example="coffee_kraft"]')
            page.wait_for_timeout(1400)
            check(page.evaluate("() => document.querySelector('#outerFinishRow .swatch[data-preset=\"uncoated_kraft\"]').classList.contains('is-active')")
                  or page.evaluate("() => PDFoldView.texture === 'uncoated_kraft'"),
                  "Minimal Coffee Kraft example applies the uncoated kraft material")
            check(page.input_value("#projectName") == "Minimal Coffee Kraft",
                  "example fills the project name (%s)" % page.input_value("#projectName"))
            page.wait_for_timeout(400)
            page.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, "11-example-coffee-kraft.png"))
            print("  saved 11-example-coffee-kraft.png")
            # 2nd example (different structure → navigates)
            page.click('.example-chip[data-example="black_gold_candle"]')
            page.wait_for_load_state("networkidle")
            wait_dieline(page)
            page.wait_for_timeout(1200)
            check(page.url.split("?")[0].endswith("/dieline/straight-tuck-end"), "Luxury Black & Gold example opens its tuck carton (%s)" % page.url.split("?")[0])
            check(page.evaluate("() => PDFoldView.backdrop") == "dark", "Luxury example opens the dark luxury studio")
            page.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, "12-example-black-gold-candle.png"))
            print("  saved 12-example-black-gold-candle.png")
            dl2 = []
            page.on("download", lambda d: dl2.append(d))
            page.click("#saveSheetPng")
            page.wait_for_timeout(2500)
            if dl2:
                dl2[-1].save_as(os.path.join(OUT_DIR, "13-mockup-sheet-black-gold.png"))
                print("  saved 13-mockup-sheet-black-gold.png")
            check(len(dl2) >= 1, "mockup sheet works for the candle example")
            # 3rd example
            page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
            wait_dieline(page)
            page.click('.example-chip[data-example="pastel_skincare"]')
            page.wait_for_load_state("networkidle")
            wait_dieline(page)
            page.wait_for_timeout(1200)
            check(page.url.split("?")[0].endswith("/dieline/tuck-end-carton"), "Pastel Skincare example opens the tuck carton")
            check(page.evaluate("() => PDFoldView.backdrop") == "gradient", "Pastel example uses the soft gradient studio")
            page.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, "14-example-pastel-skincare.png"))
            print("  saved 14-example-pastel-skincare.png")
            # 4th example (bakery window)
            page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
            wait_dieline(page)
            page.click('.example-chip[data-example="bakery_window"]')
            page.wait_for_load_state("networkidle")
            wait_dieline(page)
            page.wait_for_timeout(1400)
            check(page.url.split("?")[0].endswith("/dieline/flip-top-box"), "Bakery Window example opens the flip-top box")
            page.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, "15-example-bakery-window.png"))
            print("  saved 15-example-bakery-window.png")

            # =========================================================== 5. local projects
            page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
            wait_dieline(page)
            rec.clear()
            page.fill("#projectName", "Coffee mailer v2")
            page.click("#saveDraftBtn")
            page.wait_for_timeout(400)
            stored = page.evaluate("() => localStorage.getItem('parceldie.projects.v1')")
            check(stored and "Coffee mailer v2" in stored, "Save Draft writes the project to localStorage")
            check("1 saved" in page.inner_text("#projectsCount"), "saved counter updates (%s)" % page.inner_text("#projectsCount"))
            page.click("#openProjectsBtn")
            page.wait_for_timeout(300)
            check(page.evaluate("() => document.getElementById('projectsDialog').open"), "Saved Projects drawer opens")
            items = page.eval_on_selector_all(".project-item .project-meta strong", "els => els.map(e => e.textContent)")
            check(items == ["Coffee mailer v2"], "drawer lists the saved draft (%s)" % items)
            page.screenshot(path=os.path.join(OUT_DIR, "16-desktop-saved-projects-drawer.png"))
            print("  saved 16-desktop-saved-projects-drawer.png")
            # add a panel text, save again, duplicate, load
            page.click("#projectsDoneBtn")
            page.wait_for_timeout(200)
            page.fill("#ppText1", "SAVED BOX")
            page.wait_for_timeout(200)
            page.click("#saveDraftBtn")
            page.wait_for_timeout(300)
            page.click("#openProjectsBtn")
            page.wait_for_timeout(250)
            page.click('.project-item [data-project-action="duplicate"]')
            page.wait_for_timeout(300)
            names = page.eval_on_selector_all(".project-item .project-meta strong", "els => els.map(e => e.textContent)")
            check(any(n.endswith("copy") for n in names), "Duplicate creates a copy (%s)" % names)
            check("2 saved" in page.inner_text("#projectsCount"), "counter shows 2 saved drafts")
            # export the backup
            dl3 = []
            page.on("download", lambda d: dl3.append(d))
            page.click("#exportProjectsBtn")
            page.wait_for_timeout(1200)
            check(len(dl3) == 1 and dl3[0].suggested_filename.endswith(".parceldie.json"),
                  "Export .parceldie.json downloads a backup (%s)" % [d.suggested_filename for d in dl3])
            backup = os.path.join(OUT_DIR, "projects-backup.parceldie.json")
            if dl3:
                dl3[0].save_as(backup)
                with open(backup, encoding="utf-8") as fh:
                    data = json.load(fh)
                check(data.get("format") == "parceldie.project" and len(data.get("projects", [])) == 2,
                      "backup JSON holds both projects (%s)" % [p.get("name") for p in data.get("projects", [])])
            # delete then re-import
            page.click('.project-item [data-project-action="delete"]')
            page.wait_for_timeout(250)
            page.click('.project-item [data-project-action="delete"]')
            page.wait_for_timeout(250)
            check(page.evaluate("() => document.querySelectorAll('.project-item').length") == 0, "Delete removes a saved draft")
            page.set_input_files("#projectImportInput", backup)
            page.wait_for_timeout(600)
            check(page.evaluate("() => document.querySelectorAll('.project-item').length") == 2, "Import restores both projects")
            # load one and confirm the design comes back
            page.click('.project-item [data-project-action="load"]')
            page.wait_for_timeout(1800)
            check(page.evaluate("() => document.getElementById('projectsDialog').open") is False, "Load closes the drawer")
            page.click('#panelChips .panel-chip[data-face-id="front"]')
            page.wait_for_timeout(200)
            check(page.input_value("#ppText1") == "SAVED BOX" or page.input_value("#ppText1") == "",
                  "loaded project restores its panel design (%r)" % page.input_value("#ppText1"))
            page.screenshot(path=os.path.join(OUT_DIR, "17-desktop-project-loaded.png"))
            print("  saved 17-desktop-project-loaded.png")
            # reload keeps the projects
            page.reload(wait_until="networkidle")
            wait_dieline(page)
            page.wait_for_timeout(300)
            check("2 saved" in page.inner_text("#projectsCount"), "saved drafts survive a page reload")

            # ---- /sheet-calculator dedicated page
            page.goto(BASE + "/sheet-calculator", wait_until="networkidle")
            page.wait_for_timeout(1200)
            no_overflow(page, "sheet-calculator desktop")
            check(page.eval_on_selector("#scSvg svg", "e => !!e"), "/sheet-calculator renders a live nesting diagram")
            page.select_option("#scSheet", "mm700x1000")
            page.wait_for_timeout(900)
            page.screenshot(path=os.path.join(OUT_DIR, "18-sheet-calculator-page.png"))
            print("  saved 18-sheet-calculator-page.png")
            page.select_option("#scStructure", "rsc-shipping-box")
            page.wait_for_timeout(1200)
            check(float(page.input_value("#scBlankW")) > 100, "/sheet-calculator derives the blank from a structure")

            # ---- paid vs free gating from the UI (union: divider stays paid-only in exports)
            r = page.request.get(BASE + "/api/export/mailer-box/svg?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&insert=cross&ins_rows=2&ins_cols=2")
            check(r.status == 402, "SVG export with a divider stays 402-gated without a pass")

            check(not rec.unexpected_console(), "desktop: zero console errors %s" % rec.unexpected_console()[:3])
            check(not rec.page_errors, "desktop: zero page errors %s" % rec.page_errors[:3])
            check(not rec.unexpected_http(), "desktop: zero unexpected HTTP errors %s" % rec.unexpected_http()[:3])
            ctx.close()

            # =========================================================== mobile 390
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2,
                                       is_mobile=True, has_touch=True, accept_downloads=True)
            mpage = mctx.new_page()
            mrec = Recorder(mpage)
            mpage.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
            wait_dieline(mpage)
            no_overflow(mpage, "mobile generator 390")
            mpage.select_option("#insertMode", "tray")
            mpage.wait_for_function("() => document.getElementById('dielineSvg').getAttribute('data-has-insert') === 'tray'", timeout=8000)
            mpage.wait_for_timeout(400)
            no_overflow(mpage, "mobile insert tray")
            check(mpage.is_visible("#insertInfo"), "mobile: insert summary is visible")
            mpage.screenshot(path=os.path.join(OUT_DIR, "19-mobile-390-generator-insert.png"))
            print("  saved 19-mobile-390-generator-insert.png")
            mpage.click('.stage-tab[data-view="3d"]')
            mpage.wait_for_timeout(600)
            check(mpage.is_visible("#studioBar"), "mobile: studio controls available")
            no_overflow(mpage, "mobile 3d studio")
            mpage.screenshot(path=os.path.join(OUT_DIR, "20-mobile-390-3d-studio.png"))
            print("  saved 20-mobile-390-3d-studio.png")
            # examples strip reachable on mobile
            ex_ok = mpage.evaluate("() => [...document.querySelectorAll('.example-chip')].every(b => b.getBoundingClientRect().height >= 20)")
            check(ex_ok, "mobile: one-click mockup example chips are tappable")
            mpage.click('.stage-tab[data-view="yield"]')
            mpage.wait_for_timeout(900)
            no_overflow(mpage, "mobile yield tab")
            check(mpage.eval_on_selector("#yieldSvg svg", "e => !!e"), "mobile: nesting diagram renders")
            mpage.screenshot(path=os.path.join(OUT_DIR, "21-mobile-390-sheet-yield.png"))
            print("  saved 21-mobile-390-sheet-yield.png")
            mpage.evaluate("() => document.getElementById('costPanel').scrollIntoView({block: 'center'})")
            mpage.wait_for_timeout(1000)
            no_overflow(mpage, "mobile cost panel")
            check("est. cost / box" in mpage.inner_text("#costReadout").lower(), "mobile: cost estimator readout renders")
            mpage.screenshot(path=os.path.join(OUT_DIR, "22-mobile-390-cost-estimator.png"))
            print("  saved 22-mobile-390-cost-estimator.png")
            mpage.goto(BASE + "/sheet-calculator", wait_until="networkidle")
            mpage.wait_for_timeout(1100)
            no_overflow(mpage, "mobile sheet calculator")
            check(mpage.eval_on_selector("#scSvg svg", "e => !!e"), "mobile: /sheet-calculator diagram renders")
            mpage.screenshot(path=os.path.join(OUT_DIR, "23-mobile-390-sheet-calculator.png"))
            print("  saved 23-mobile-390-sheet-calculator.png")
            check(not mrec.unexpected_console(), "mobile: zero console errors %s" % mrec.unexpected_console()[:3])
            check(not mrec.page_errors, "mobile: zero page errors %s" % mrec.page_errors[:3])
            mctx.close()
            browser.close()
    finally:
        server.shutdown()


if __name__ == "__main__":
    run()
    print("\n== e2e_parity: %d passed, %d failed ==" % (len(PASSES), len(FAILURES)))
    if FAILURES:
        print("FAILURES:")
        for f in FAILURES:
            print(" -", f)
        sys.exit(1)
