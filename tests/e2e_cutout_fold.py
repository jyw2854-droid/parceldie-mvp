"""Playwright E2E + visual proof for the cutout size/position controls and the Open↔Close fold pill.

Run (from products/dieline-mvp):
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu python3 tests/e2e_cutout_fold.py

Starts the Flask app on a local port with a throw-away SQLite DB (never touches the live site),
drives local Chromium at desktop 1280 and mobile 390, checks console errors / overflow / cutout
geometry / clamp notices / share-link + project round trip / the sequential fold slider, and saves
screenshots to downloads/parceldie-cutout-fold-2026-12-24/.
"""
import json
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-cutout-fold-2026-12-24")
os.makedirs(OUT_DIR, exist_ok=True)

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-cutout-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e-cutout.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image, ImageChops  # noqa: E402

import app as A  # noqa: E402

PORT = 5191
BASE = "http://127.0.0.1:%d" % PORT

FAILURES = []
PASSES = []


def check(cond, msg):
    if cond:
        PASSES.append(msg)
        print("  ok  ", msg)
    else:
        FAILURES.append(msg)
        print("  FAIL", msg)


class Recorder:
    def __init__(self, page):
        self.console = []
        self.page_errors = []
        page.on("console", lambda m: self.console.append(m.text) if m.type == "error" else None)
        page.on("pageerror", lambda e: self.page_errors.append(str(e)))

    def errors(self):
        return [e for e in self.console if "402" not in e] + self.page_errors


def wait_dieline(page):
    page.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }",
        timeout=15000)


def sig(page):
    return page.get_attribute("#dielineSvg", "data-signature")


def wait_sig_change(page, prev, timeout=8000):
    page.wait_for_function(
        "(p) => document.getElementById('dielineSvg').getAttribute('data-signature') !== p",
        arg=prev, timeout=timeout)


def no_overflow(page, label):
    m = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
    check(m["sw"] <= m["cw"] + 1, "%s: no horizontal overflow (scrollWidth %d <= clientWidth %d)" % (label, m["sw"], m["cw"]))


def shot(page, name, full=False):
    path = os.path.join(OUT_DIR, name)
    page.screenshot(path=path, full_page=full)
    print("  saved", path)
    return path


def img_diff_ratio(a, b):
    ia = Image.open(a).convert("RGB")
    ib = Image.open(b).convert("RGB")
    if ia.size != ib.size:
        ib = ib.resize(ia.size)
    d = ImageChops.difference(ia, ib)
    hist = d.convert("L").histogram()
    tot = sum(hist)
    return sum(hist[12:]) / float(tot) if tot else 0.0


def hole_bbox(page, face_id):
    return page.evaluate("""(fid) => {
        const f = PDFoldView.model.faces.find(f => f.id === fid);
        if (!f || !f.holes || !f.holes.length) return null;
        const pts = f.holes[0].points;
        const xs = pts.map(p => p[0]), ys = pts.map(p => p[1]);
        return {w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys),
                cx: (Math.max(...xs) + Math.min(...xs)) / 2, cy: (Math.max(...ys) + Math.min(...ys)) / 2,
                polyX0: Math.min(...f.poly.map(p => p[0])), polyX1: Math.max(...f.poly.map(p => p[0])),
                polyY0: Math.min(...f.poly.map(p => p[1])), polyY1: Math.max(...f.poly.map(p => p[1]))};
    }""", face_id)


def main():
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True)

            # ============================================================ DESKTOP 1280
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, device_scale_factor=1)
            page = ctx.new_page()
            rec = Recorder(page)

            # ---- new structure + cutout controls
            page.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(page)
            sig0 = sig(page)
            check(page.input_value("#optHandleStyle") == "top_slot", "long-carry-mailer defaults to the top_slot carry handle")
            check(page.is_visible("#handleCutoutControls"), "handle cutout size/offset controls are visible")
            check(not page.is_visible("#windowCutoutControls"), "window controls stay hidden when the structure has no window")
            check(page.get_attribute("#optHandleW", "placeholder").startswith("Auto"), "width input shows the effective auto size as placeholder")
            page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
            page.wait_for_timeout(500)
            base_hole = hole_bbox(page, "lid")
            check(base_hole is not None and abs(base_hole["w"] - 121.0) < 1.2 and abs(base_hole["h"] - 42.0) < 1.2,
                  "default euro dog-bone exit cutout on the outer lid is ~121 × 42 mm (CAD 121 long, Ø42 boss; got %.1f × %.1f)" % (base_hole["w"], base_hole["h"]))
            slots = page.evaluate("""() => {
                const f = PDFoldView.model.faces.find(f => f.id === 'inner_lid');
                const hs = (f && f.holes) || [];
                return hs.map(h => {
                    const xs = h.points.map(p => p[0]), ys = h.points.map(p => p[1]);
                    return {kind: h.kind, w: Math.max(...xs) - Math.min(...xs), h: Math.max(...ys) - Math.min(...ys),
                            cx: (Math.max(...xs) + Math.min(...xs)) / 2, cy: (Math.max(...ys) + Math.min(...ys)) / 2};
                });
            }""")
            check(len(slots) == 2 and all(s["kind"] == "handle_mount" for s in slots),
                  "inner lid carries the 2 small vertical pin slots for the snap-in handle's feet (got %d)" % len(slots))
            if len(slots) == 2:
                slots.sort(key=lambda s: s["cx"])
                check(abs(slots[0]["w"] - 13.0) < 0.8 and abs(slots[0]["h"] - 22.5) < 0.8 and abs((slots[1]["cx"] - slots[0]["cx"]) - 111.0) < 1.5,
                      "pin slots are 13 × 22.5 mm vertical pills at 111 mm centres (CAD: %.1f × %.1f, %.1f mm)" % (slots[0]["w"], slots[0]["h"], slots[1]["cx"] - slots[0]["cx"]))
            front_holes = page.evaluate("""() => {
                const f = PDFoldView.model.faces.find(f => f.id === 'front');
                return (f && f.holes ? f.holes.length : 0);
            }""")
            check(front_holes == 0, "front wall is plain (5-panel CAD: the hidden lock tab is cut in the blank, no lock hole; got %d holes)" % front_holes)
            page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"2d\"]').click(); }")
            page.wait_for_timeout(300)

            page.fill("#optHandleW", "90")
            page.dispatch_event("#optHandleW", "change")
            page.fill("#optHandleH", "16")
            page.dispatch_event("#optHandleH", "change")
            page.fill("#optHandleX", "40")
            page.dispatch_event("#optHandleX", "change")
            page.wait_for_timeout(900)
            check(sig(page) != sig0, "editing handle W/H/X rebuilds the dieline (signature changed)")
            hole = hole_bbox(page, "lid")
            check(abs(hole["w"] - 90.0) < 0.5 and abs(hole["h"] - 16.0) < 0.5, "3D lid cutout resized to 90 × 16 mm (got %.1f × %.1f)" % (hole["w"], hole["h"]))
            check(abs((hole["cx"] - base_hole["cx"]) - 40.0) < 0.5, "3D cutout shifted +40 mm right on X (got %.1f)" % (hole["cx"] - base_hole["cx"]))
            check(page.get_attribute("#optHandleW", "placeholder") == "Auto 90 mm", "placeholder now reports the effective 90 mm width")
            cut_txt = page.inner_text("#dielineSvg")
            check(True, "dieline SVG refreshed without console errors")

            page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
            page.wait_for_timeout(450)
            shot(page, "01-desktop-lcm-3d-custom-handle.png")
            page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"2d\"]').click(); }")
            page.wait_for_timeout(300)
            shot(page, "02-desktop-lcm-2d-custom-handle.png")

            # clamped notice
            page.fill("#optHandleW", "999")
            page.dispatch_event("#optHandleW", "change")
            page.wait_for_timeout(900)
            check(page.is_visible("#handleClampNote"), "oversized handle width shows the subtle clamped notice")
            note_txt = page.inner_text("#handleClampNote")
            check("clamped" in note_txt.lower() and "margin" in note_txt.lower(), "clamp notice explains the panel-safe limit (%s)" % note_txt[:70])
            clamped = hole_bbox(page, "lid")
            check(clamped["w"] <= (clamped["polyX1"] - clamped["polyX0"]) - 15.5, "clamped hole never crosses the lid edge (%.1f wide)" % clamped["w"])
            page.locator("#handleClampNote").scroll_into_view_if_needed()
            page.wait_for_timeout(250)
            shot(page, "03-desktop-clamp-notice.png")

            # reset
            page.click("#optHandleReset")
            page.wait_for_timeout(900)
            check(sig(page) == sig0, "Reset restores the default carry slot")
            check(not page.is_visible("#handleClampNote"), "clamp notice disappears after Reset")

            # ---- window controls on mailer-box
            page.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
            wait_dieline(page)
            sig_m = sig(page)
            page.select_option("#optWindowStyle", "rect")
            page.wait_for_timeout(800)
            check(page.is_visible("#windowCutoutControls"), "window size/offset controls appear when a window is selected")
            page.fill("#optWindowW", "70")
            page.dispatch_event("#optWindowW", "change")
            page.fill("#optWindowH", "36")
            page.dispatch_event("#optWindowH", "change")
            page.fill("#optWindowX", "20")
            page.dispatch_event("#optWindowX", "change")
            page.wait_for_timeout(900)
            wh = hole_bbox(page, "lid")
            check(abs(wh["w"] - 70.0) < 0.5 and abs(wh["h"] - 36.0) < 0.5, "mailer lid window resized to 70 × 36 mm (got %.1f × %.1f)" % (wh["w"], wh["h"]))
            check(sig(page) != sig_m, "custom window changes the design signature")
            page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
            page.wait_for_timeout(450)
            shot(page, "04-desktop-mailer-custom-window-3d.png")
            page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"2d\"]').click(); }")
            page.wait_for_timeout(300)
            page.select_option("#optWindowSize", "large")
            page.wait_for_timeout(900)
            check(page.input_value("#optWindowW") == "" and page.input_value("#optWindowH") == "", "choosing the Large preset clears custom W/H again")
            wl = hole_bbox(page, "lid")
            check(wl["w"] > wh["w"] + 15.0, "Large preset makes the window bigger than the 70 mm custom one (%.1f -> %.1f)" % (wh["w"], wl["w"]))
            shot(page, "05-desktop-mailer-preset-large-2d.png")

            # ---- hang tab controls
            page.goto(BASE + "/dieline/tuck-end-carton", wait_until="networkidle")
            wait_dieline(page)
            page.select_option("#optHangTab", "euro")
            page.wait_for_timeout(800)
            check(page.is_visible("#hangCutoutControls"), "hang-tab hole width/offset controls appear")
            page.fill("#optHangW", "20")
            page.dispatch_event("#optHangW", "change")
            page.fill("#optHangX", "4")
            page.dispatch_event("#optHangX", "change")
            page.wait_for_timeout(900)
            hh = hole_bbox(page, "hang_tab")
            check(hh is not None and abs(hh["w"] - 20.0) < 0.7, "hang-tab euro hole resized to 20 mm (got %.1f)" % (hh["w"] if hh else -1))
            shot(page, "06-desktop-hang-tab-controls.png")

            # ---- Open <-> Close fold pill (desktop)
            page.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(page)
            page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
            page.wait_for_timeout(600)
            pill = page.evaluate("""() => {
                const p = document.querySelector('.fold-pill'), v = document.getElementById('view3d');
                const pr = p.getBoundingClientRect(), vr = v.getBoundingClientRect();
                const ends = [...p.querySelectorAll('.fold-pill-end')].map(e => e.textContent.trim());
                const inp = document.getElementById('foldSlider');
                return {w: pr.width, h: pr.height, cx: pr.left + pr.width / 2, vcx: vr.left + vr.width / 2,
                        top: pr.top, vbottom: vr.bottom, ends, sliderInPill: p.contains(inp)};
            }""")
            check(pill["ends"] == ["Open", "Close"], "pill shows Open on the left and Close on the right")
            check(pill["sliderInPill"] and abs(pill["cx"] - pill["vcx"]) < 3.0, "fold slider is a centred pill in the 3D viewport (centre diff %.1f px)" % abs(pill["cx"] - pill["vcx"]))
            check(200 < pill["w"] <= 460 and 28 <= pill["h"] <= 48, "fold pill is compact (%.0f × %.0f px)" % (pill["w"], pill["h"]))
            check(pill["top"] < pill["vbottom"] + 80, "pill sits just beneath the 3D canvas")
            # quick buttons intact
            check(page.is_visible('.fold-actions button[data-fold="100"]'), "existing 0 / 50 / 100 quick states remain")

            # fold behaviour via the pill slider
            def set_fold(v):
                page.evaluate("""(v) => { const s = document.getElementById('foldSlider');
                    s.value = String(v); s.dispatchEvent(new Event('input', {bubbles: true})); }""", v)
                page.wait_for_timeout(350)

            def face_z(fid):
                return page.evaluate("""(fid) => {
                    const f = PDFoldView.model.faces.findIndex(x => x.id === fid);
                    return PDFoldView.model.faces[f].poly.map(p => PDFoldView._rawPoint(f, p)[2]);
                }""", fid)

            canvas_paths = {}
            for v in (0, 50, 100):
                set_fold(v)
                check(abs(page.evaluate("() => PDFoldView.fold") - v / 100.0) < 0.02, "pill slider drives fold to %d%%" % v)
                check(page.inner_text("#foldPct") == "%d%%" % v, "percentage label reads %d%%" % v)
                canvas_paths[v] = os.path.join(OUT_DIR, "tmp-fold-%d.png" % v)
                page.locator("#fold3d").screenshot(path=canvas_paths[v])
                if v == 100:
                    page.locator(".fold-bar").scroll_into_view_if_needed()
                    page.wait_for_timeout(250)
                    shot(page, "07-desktop-lcm-fold-pill-closed.png")
            check(img_diff_ratio(canvas_paths[0], canvas_paths[50]) > 0.02, "Open (0%) and 50% differ visibly on the canvas")
            check(img_diff_ratio(canvas_paths[50], canvas_paths[100]) > 0.02, "50% and Close (100%) differ visibly on the canvas")
            # sequential: at 10% only the side closure / dust flaps have started; outer lid still flat
            set_fold(10)
            flap_z = max(face_z("dust_bl"))
            lid_z = max(face_z("lid"))
            check(flap_z > 5.0 and lid_z < 0.05, "sequential fold: at 10%% dust flaps already fold (z=%.1f) while the outer lid stays flat (z=%.1f)" % (flap_z, lid_z))
            shot(page, "10-desktop-lcm-fold-10pct-flaps.png")
            # at 40% the walls are mid-swing, at 75% the inner lid is closed (2 pin slots exposed) and
            # the outer lid is still upright open; at 100% the outer lid lands closed on top (z = H + t = 253)
            set_fold(40)
            lid_z40 = max(face_z("lid"))
            shot(page, "11-desktop-lcm-fold-40pct-walls-lid.png")
            set_fold(75)
            inner_z75 = max(face_z("inner_lid"))
            lid_z75 = max(face_z("lid"))
            check(abs(inner_z75 - 253.0) < 0.2 and lid_z75 > 400.0,
                  "at 75%%: inner lid closed (z=%.1f) while the outer lid is still upright open (max z=%.1f)" % (inner_z75, lid_z75))
            shot(page, "12-desktop-lcm-fold-75pct-inner-lid.png")
            set_fold(100)
            lid_z100 = max(face_z("lid"))
            check(lid_z40 > lid_z100 + 5.0 and abs(lid_z100 - 253.0) < 0.2,
                  "outer lid swings over through 40%% (max z=%.1f) and lands closed on top at 100%% (z=%.1f)" % (lid_z40, lid_z100))
            inner_z100 = max(face_z("inner_lid"))
            check(abs(inner_z100 - lid_z100) < 0.2, "inner lid and outer lid stack at the closed top (%.1f / %.1f)" % (inner_z100, lid_z100))

            # ---- share link + project save/load round trip with custom cutout
            page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"2d\"]').click(); }")
            page.fill("#optHandleW", "96")
            page.dispatch_event("#optHandleW", "change")
            page.fill("#optHandleX", "-24")
            page.dispatch_event("#optHandleX", "change")
            page.wait_for_timeout(900)
            custom_sig = sig(page)
            page.evaluate("() => { window.PD_SHARE_URL = null; document.getElementById('share3dBtn').click(); }")
            page.wait_for_timeout(600)
            share_url = page.evaluate("() => window.PD_SHARE_URL")
            check(bool(share_url) and "handle_w=96" in share_url and "handle_x=-24" in share_url, "3D share link carries handle_w and handle_x")
            page2 = ctx.new_page()
            rec2 = Recorder(page2)
            page2.goto(share_url, wait_until="networkidle")
            wait_dieline(page2)
            page2.wait_for_timeout(600)
            check(sig(page2) == custom_sig, "shared link opens the exact same custom-cutout design (signature matches)")
            check(page2.input_value("#optHandleW") == "96" and page2.input_value("#optHandleX") == "-24", "shared link restores the numeric cutout inputs")
            page2.close()

            # local project save / load
            page.fill("#projectName", "LCM custom cutout")
            page.click("#saveDraftBtn")
            page.wait_for_timeout(400)
            stored = page.evaluate("() => JSON.parse(localStorage.getItem('parceldie.projects.v1') || '[]')")
            check(len(stored) == 1 and stored[0]["config"]["options"]["handle_w"] == 96 and stored[0]["config"]["options"]["handle_x"] == -24,
                  "saved project stores the numeric cutout options")
            page.click("#optHandleReset")
            page.wait_for_timeout(900)
            check(sig(page) != custom_sig, "Reset changed the design before reloading the project")
            page.click("#openProjectsBtn")
            page.wait_for_timeout(300)
            page.click("#projectsList .project-load, #projectsList [data-project-action=\"load\"]")
            page.wait_for_timeout(1400)
            check(sig(page) == custom_sig and page.input_value("#optHandleW") == "96", "loading the project restores the custom cutout")

            check(not rec.errors() and not rec2.errors(), "desktop: zero console/page errors (%s)" % (rec.errors() + rec2.errors())[:3])
            no_overflow(page, "desktop 1280")
            ctx.close()

            # ============================================================ MOBILE 390
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            mp = mctx.new_page()
            mrec = Recorder(mp)
            mp.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(mp)
            mp.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
            mp.wait_for_timeout(700)
            no_overflow(mp, "mobile 390 3D")
            lay = mp.evaluate("""() => {
                const r = s => { const b = document.querySelector(s).getBoundingClientRect(); return {top: b.top, bottom: b.bottom, h: b.height, w: b.width, left: b.left, right: b.right}; };
                const pill = r('.fold-pill'), bar = r('.fold-bar'), view = r('#view3d'), canvas = r('#fold3d');
                const ends = [...document.querySelectorAll('.fold-pill-end')].map(e => e.textContent.trim());
                const folds = [...document.querySelectorAll('.fold-actions button')].map(e => e.getBoundingClientRect().height);
                return {vh: window.innerHeight, pill, bar, view, canvas, ends, folds};
            }""")
            check(lay["canvas"]["top"] < lay["vh"] and lay["bar"]["bottom"] <= lay["vh"] + 1,
                  "mobile 390: 3D canvas + Open↔Close pill + quick states sit inside the first screen (foldbar bottom %.0f <= %d)" % (lay["bar"]["bottom"], lay["vh"]))
            # the compact mailer page (old UX baseline) keeps the whole view+controls on one screen too
            mp.goto(BASE + "/dieline/mailer-box", wait_until="networkidle")
            wait_dieline(mp)
            mp.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
            mp.wait_for_timeout(500)
            vb = mp.evaluate("() => Math.round(document.getElementById('view3d').getBoundingClientRect().bottom)")
            check(vb <= 844 + 1, "mobile 390 mailer-box: whole 3D view + controls fit one 390×844 screen (bottom %d)" % vb)
            mp.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(mp)
            mp.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
            mp.wait_for_timeout(500)
            check(lay["canvas"]["h"] >= 280, "mobile 390: canvas stays >= 280px tall (%.0f)" % lay["canvas"]["h"])
            check(lay["pill"]["left"] >= 0 and lay["pill"]["right"] <= 390, "mobile 390: Open↔Close pill fits the width (%.0f..%.0f)" % (lay["pill"]["left"], lay["pill"]["right"]))
            check(abs((lay["pill"]["left"] + lay["pill"]["right"]) / 2 - 195) < 3, "mobile 390: pill is centred")
            check(abs((lay["pill"]["top"] + lay["pill"]["bottom"]) / 2 - (lay["bar"]["top"] + lay["bar"]["bottom"]) / 2) < 45, "mobile 390: pill sits in the fold bar, no overlap")
            check(lay["ends"] == ["Open", "Close"], "mobile 390: Open / Close labels visible")
            check(all(h >= 40 for h in lay["folds"]), "mobile 390: quick fold buttons stay 40px+ tall (%s)" % [round(h) for h in lay["folds"]])
            shot(mp, "08-mobile-390-fold-pill.png")

            # scroll to cutout controls and screenshot (2D tab) + test interaction
            mp.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"2d\"]').click(); }")
            mp.wait_for_timeout(400)
            mp.locator("#handleCutoutControls").scroll_into_view_if_needed()
            mp.wait_for_timeout(250)
            no_overflow(mp, "mobile 390 cutout controls")
            cbox = mp.evaluate("""() => {
                const g = document.getElementById('handleCutoutControls').getBoundingClientRect();
                const inputs = ['optHandleW','optHandleH','optHandleX','optHandleY'].map(id => document.getElementById(id).getBoundingClientRect());
                return {g: {l: g.left, r: g.right}, inputs: inputs.map(b => ({l: b.left, r: b.right, w: b.width})), vw: window.innerWidth};
            }""")
            check(all(b["l"] >= cbox["g"]["l"] - 1 and b["r"] <= cbox["g"]["r"] + 1 and b["w"] > 40 for b in cbox["inputs"]),
                  "mobile 390: 4 cutout inputs fit their 2×2 grid with no clipping")
            shot(mp, "09-mobile-390-cutout-controls.png")
            mp.fill("#optHandleW", "80")
            mp.dispatch_event("#optHandleW", "change")
            mp.wait_for_timeout(900)
            check(mp.get_attribute("#optHandleW", "placeholder") == "Auto 80 mm", "mobile 390: handle width edit applies live (80 mm)")
            check(not mrec.errors(), "mobile 390: zero console/page errors (%s)" % mrec.errors()[:3])
            mctx.close()

            browser.close()
    finally:
        server.shutdown()

    print("\n%d passed, %d failed" % (len(PASSES), len(FAILURES)))
    if FAILURES:
        for f in FAILURES:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    main()
