"""Playwright E2E: 3D realism upgrade smoke test + visual proof sheet.

Run (from products/dieline-mvp):
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu python3 tests/e2e_3d_realism.py

Starts the Flask app on a local port with a throw-away SQLite DB (never touches the live site),
checks zero JS/console errors, real pierced holes + interior visible through the opening, board
thickness toggle (paperboard / E / B / BC flute), the optional snap-in plastic carry handle
(none / white / black / clear) on top-slot boxes, share-link + project round trip, mobile 390
layout, and composes the before/after proof images under
downloads/parceldie-3d-realism-2026-12-24/.
"""
import json
import os
import sys
import tempfile
import threading

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-3d-realism-2026-12-24")
WIP_DIR = os.path.join(OUT_DIR, "wip")
os.makedirs(WIP_DIR, exist_ok=True)

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-realism-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e-realism.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402

import app as A  # noqa: E402

PORT = 5193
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


def to_3d(page):
    page.evaluate("() => { document.querySelector('.stage-tabs [data-view=\"3d\"]').click(); }")
    page.wait_for_timeout(500)


def shot3d(page, name):
    path = os.path.join(WIP_DIR, name + ".png")
    page.locator("#fold3d").screenshot(path=path)
    return path


def no_overflow(page, label):
    m = page.evaluate("() => ({sw: document.documentElement.scrollWidth, cw: document.documentElement.clientWidth})")
    check(m["sw"] <= m["cw"] + 1, "%s: no horizontal overflow (scrollWidth %d <= clientWidth %d)" % (label, m["sw"], m["cw"]))


def hole_vs_lid_luma(page):
    """Luma of the pierced lid slot centre vs a point on the lid outside the hole."""
    return page.evaluate("""() => {
        const fv = PDFoldView;
        const polys = fv._buildPolys();
        const cam = fv._camera(polys);
        const fi = fv.model.faces.findIndex(f => f.id === 'lid');
        const face = fv.model.faces[fi];
        const hole = face.holes[0];
        let cx = 0, cy = 0, hw = 0, hh = 0;
        const xs = hole.points.map(p => p[0]), ys = hole.points.map(p => p[1]);
        cx = xs.reduce((a, b) => a + b, 0) / xs.length;
        cy = ys.reduce((a, b) => a + b, 0) / ys.length;
        const fp = fv._faceProjector(fi);
        const hq = cam.project(fp([cx, cy]));
        const lq = cam.project(fp([cx, cy + 32]));
        const c = document.getElementById('fold3d');
        const g = c.getContext('2d');
        const rx = c.width / fv._w, ry = c.height / fv._h;
        function luma(q) {
            const d = g.getImageData(Math.round(q[0] * rx), Math.round(q[1] * ry), 1, 1).data;
            return {r: d[0], g: d[1], b: d[2], a: d[3], l: 0.299 * d[0] + 0.587 * d[1] + 0.114 * d[2]};
        }
        return {hole: luma(hq), lid: luma(lq), hq: hq, lq: lq};
    }""")


def compose(out_path, title, panels, cols=2, tile_w=620, bg="#f6f2e9"):
    """Compose labelled tiles into one proof sheet (PIL only)."""
    tiles = []
    for src, label in panels:
        if not os.path.exists(src):
            print("  skip compose (missing %s)" % src)
            return None
        im = Image.open(src).convert("RGB")
        h = int(round(im.height * tile_w / im.width))
        im = im.resize((tile_w, h), Image.LANCZOS)
        tiles.append((im, label))
    if not tiles:
        return None
    pad, gap, head, lab_h = 20, 16, 56, 34
    rows = (len(tiles) + cols - 1) // cols
    th = max(t[0].height for t in tiles)
    W = pad * 2 + cols * tile_w + (cols - 1) * gap
    H = pad + head + rows * (th + lab_h) + (rows - 1) * gap + pad
    out = Image.new("RGB", (W, H), bg)
    dr = ImageDraw.Draw(out)
    try:
        f_title = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf", 24)
        f_lab = ImageFont.truetype("/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", 16)
    except Exception:
        f_title = f_lab = ImageFont.load_default()
    dr.text((pad, pad + 12), title, fill="#1b2a33", font=f_title)
    for i, (im, label) in enumerate(tiles):
        r, c = divmod(i, cols)
        x = pad + c * (tile_w + gap)
        y = pad + head + r * (th + lab_h + gap)
        out.paste(im, (x, y))
        dr.rectangle([x, y, x + tile_w - 1, y + th - 1], outline="#d8d2c4")
        dr.text((x + 4, y + th + 8), label, fill="#334155", font=f_lab)
    out.save(out_path)
    print("  composed", out_path, out.size)
    return out_path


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

            page.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(page)
            sig0 = sig(page)
            to_3d(page)
            check(page.evaluate("() => PDFoldView.boardT") == 3, "long-carry-mailer defaults to B-Flute 3.0 mm board thickness")
            check(page.evaluate("() => !PDFoldView.model.carryHandle && PDFoldView.carryHandle === 'none'"),
                  "plastic carry handle defaults to none (backwards compatible)")
            check(page.is_visible("#optFieldCarryHandle") and page.input_value("#optCarryHandle") == "none",
                  "Plastic carry handle selector is visible on top-slot boxes, default none")
            opt_vals = page.evaluate("() => [...document.querySelectorAll('#optCarryHandle option')].map(o => [o.value, o.disabled])")
            check([v for v, d in opt_vals if not d] == ["none", "white", "black", "clear"],
                  "selector offers none / white / black / clear (%s)" % opt_vals)

            # pierced hole: the euro dog-bone slot centre shows the inner lid through the board tunnel
            # (slightly shaded vs the outer lid face, so the cutout reads as a real opening)
            lu = hole_vs_lid_luma(page)
            check(lu["hole"]["a"] > 200 and lu["lid"]["a"] > 200 and lu["lid"]["l"] - lu["hole"]["l"] > 8,
                  "outer-lid euro dog-bone slot is a real opening showing the shaded inner lid (hole luma %.0f vs lid %.0f)" % (lu["hole"]["l"], lu["lid"]["l"]))

            # slightly angled closed shot for the before/after sheet
            page.evaluate("() => { PDFoldView.yaw = -0.58; PDFoldView.pitch = 0.46; PDFoldView.draw(); }")
            page.wait_for_timeout(250)
            shot3d(page, "after-lcm")

            # ---- board thickness toggle (paperboard / E / B / BC flute)
            expect_t = [("eflute", 1.5), ("bcflute", 6.0), ("fc350", 0.5), ("bflute", 3.0)]
            for bkey, tv in expect_t:
                page.select_option("#boardSelect", bkey)
                page.wait_for_timeout(900)
                got = page.evaluate("() => PDFoldView.boardT")
                check(abs(got - tv) < 1e-6, "board %s sets renderer thickness to %.1f mm (got %.2f)" % (bkey, tv, got))

            # ---- plastic carry handle colours
            page.select_option("#optCarryHandle", "white")
            page.wait_for_timeout(1000)
            ch = page.evaluate("() => PDFoldView.model.carryHandle")
            check(bool(ch) and ch.get("style") == "white" and ch.get("face") == "inner_lid"
                  and ch.get("mount") == "pin_slots" and ch.get("exit_face") == "lid",
                  "white snap-in handle anchors its feet in the inner-lid pin slots and exits the outer-lid dog-bone (face=%s, exit=%s)" % ((ch or {}).get("face"), (ch or {}).get("exit_face")))
            check(page.evaluate("() => PDFoldView.carryHandle") == "white", "renderer switches to the white plastic handle")
            sig_white = sig(page)
            check(sig_white != sig0, "mounting a plastic handle changes the design signature")
            page.wait_for_timeout(200)
            shot3d(page, "after-lcm-white")

            base_cx = ch["cx"]
            page.fill("#optHandleX", "40")
            page.dispatch_event("#optHandleX", "change")
            page.wait_for_timeout(950)
            ch2 = page.evaluate("() => PDFoldView.model.carryHandle")
            check(ch2 and abs((ch2["cx"] - base_cx) - 40.0) < 0.6,
                  "plastic handle follows handle_x offset (+40 mm -> %.1f mm)" % ((ch2 or {}).get("cx", 0) - base_cx))
            page.click("#optHandleReset")
            page.wait_for_timeout(950)

            page.select_option("#optCarryHandle", "black")
            page.wait_for_timeout(950)
            check(page.evaluate("() => PDFoldView.carryHandle") == "black", "black snap-in handle renders")
            shot3d(page, "after-lcm-black")

            page.select_option("#optCarryHandle", "clear")
            page.wait_for_timeout(950)
            check(page.evaluate("() => PDFoldView.carryHandle") == "clear", "clear snap-in handle renders")
            shot3d(page, "after-lcm-clear")

            page.select_option("#optCarryHandle", "none")
            page.wait_for_timeout(950)
            check(sig(page) == sig0 and not page.evaluate("() => !!PDFoldView.model.carryHandle"),
                  "choosing none restores the plain card slot and original signature")

            # ---- share link round trip with plastic handle
            page.select_option("#optCarryHandle", "white")
            page.wait_for_timeout(950)
            sig_share = sig(page)
            page.evaluate("() => { window.PD_SHARE_URL = null; document.getElementById('share3dBtn').click(); }")
            page.wait_for_timeout(600)
            share_url = page.evaluate("() => window.PD_SHARE_URL")
            check(bool(share_url) and "carry_handle=white" in share_url, "3D share link carries carry_handle=white")
            page2 = ctx.new_page()
            rec2 = Recorder(page2)
            page2.goto(share_url, wait_until="networkidle")
            wait_dieline(page2)
            to_3d(page2)
            check(sig(page2) == sig_share and page2.input_value("#optCarryHandle") == "white"
                  and page2.evaluate("() => PDFoldView.carryHandle") == "white",
                  "shared link restores the white plastic handle and matching signature")
            page2.close()

            # ---- local project save / load round trip with plastic handle
            page.select_option("#optCarryHandle", "black")
            page.wait_for_timeout(950)
            sig_proj = sig(page)
            page.fill("#projectName", "LCM black handle")
            page.click("#saveDraftBtn")
            page.wait_for_timeout(400)
            stored = page.evaluate("() => JSON.parse(localStorage.getItem('parceldie.projects.v1') || '[]')")
            check(len(stored) == 1 and stored[0]["config"]["options"].get("carry_handle") == "black",
                  "saved project stores carry_handle=black")
            page.select_option("#optCarryHandle", "none")
            page.wait_for_timeout(950)
            page.click("#openProjectsBtn")
            page.wait_for_timeout(300)
            page.click("#projectsList .project-load, #projectsList [data-project-action=\"load\"]")
            page.wait_for_timeout(1500)
            check(sig(page) == sig_proj and page.input_value("#optCarryHandle") == "black"
                  and page.evaluate("() => PDFoldView.carryHandle") == "black",
                  "loading the project restores the black plastic handle")

            # ---- gable-box: top carry slot pierced + snap-in handle
            page.goto(BASE + "/dieline/gable-box", wait_until="networkidle")
            wait_dieline(page)
            to_3d(page)
            gh = page.evaluate("() => (PDFoldView.model.faces.find(f => f.id === 'handle_front').holes || []).length")
            check(gh >= 1, "gable-box top carry slot is a pierced hole on the handle flap (%d)" % gh)
            shot3d(page, "after-gable-none")
            page.select_option("#optCarryHandle", "white")
            page.wait_for_timeout(1000)
            gch = page.evaluate("() => PDFoldView.model.carryHandle")
            check(bool(gch) and gch.get("face") == "handle_front" and gch.get("style") == "white",
                  "gable-box mounts the white plastic handle on its handle flap")
            shot3d(page, "after-gable-white")

            # ---- mailer-box: window + B-flute thickness + visible interior
            page.goto(BASE + "/dieline/mailer-box?window_style=rect&window_size=medium&board=bflute", wait_until="networkidle")
            wait_dieline(page)
            to_3d(page)
            wkind = page.evaluate("() => { const f = PDFoldView.model.faces.find(f => f.id === 'lid'); return f.holes && f.holes[0] && f.holes[0].kind; }")
            check(wkind == "window" and page.evaluate("() => PDFoldView.boardT") == 3,
                  "mailer-box window is pierced on the lid with 3 mm B-Flute board")
            shot3d(page, "after-mailer-window")

            # ---- LCM fold strip 0% / 50% / 100% (clean, no exploding edges)
            page.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(page)
            to_3d(page)
            for v in (0, 50, 100):
                page.evaluate("""(v) => { const s = document.getElementById('foldSlider'); s.value = String(v); s.dispatchEvent(new Event('input', {bubbles:true})); }""", v)
                page.wait_for_timeout(400)
                check(abs(page.evaluate("() => PDFoldView.fold") - v / 100.0) < 0.02, "fold slider drives %d%% cleanly with thickness on" % v)
                shot3d(page, "after-fold%d" % v)

            # ---- flute-thickness comparison tiles (LCM default iso)
            page.goto(BASE + "/dieline/long-carry-mailer", wait_until="networkidle")
            wait_dieline(page)
            to_3d(page)
            for bkey in ("fc350", "eflute", "bflute", "bcflute"):
                page.select_option("#boardSelect", bkey)
                page.wait_for_timeout(950)
                shot3d(page, "after-lcm-%s" % bkey)

            check(not rec.errors() and not rec2.errors(), "desktop: zero console/page errors (%s)" % (rec.errors() + rec2.errors())[:3])
            no_overflow(page, "desktop 1280")
            ctx.close()

            # ============================================================ MOBILE 390
            mctx = browser.new_context(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
            mp = mctx.new_page()
            mrec = Recorder(mp)
            mp.goto(BASE + "/dieline/long-carry-mailer?carry_handle=white", wait_until="networkidle")
            wait_dieline(mp)
            to_3d(mp)
            mp.wait_for_timeout(600)
            no_overflow(mp, "mobile 390 LCM")
            check(mp.evaluate("() => PDFoldView.carryHandle") == "white", "mobile 390: white plastic handle renders")
            check(mp.is_visible("#optFieldCarryHandle"), "mobile 390: Plastic carry handle selector is reachable")
            ch_h = mp.evaluate("() => document.getElementById('fold3d').getBoundingClientRect().height")
            check(ch_h >= 280, "mobile 390: 3D canvas stays >= 280 px tall (%.0f)" % ch_h)
            mp.screenshot(path=os.path.join(OUT_DIR, "mobile-390-lcm.png"))
            print("  saved", os.path.join(OUT_DIR, "mobile-390-lcm.png"))
            check(not mrec.errors(), "mobile 390: zero console/page errors (%s)" % mrec.errors()[:3])
            mctx.close()
            browser.close()
    finally:
        server.shutdown()

    # ============================================================ PROOF SHEETS
    wip = WIP_DIR
    compose(os.path.join(OUT_DIR, "before-after-lcm.png"),
            "Long Carry Mailer \u00b7 3D realism upgrade (closed, slightly angled)",
            [(os.path.join(wip, "before-lcm.png"), "BEFORE \u00b7 flat thin card, painted slot, floating shadow"),
             (os.path.join(wip, "after-lcm.png"), "AFTER \u00b7 pierced slot + rim, 3 mm fluted edge, crease AO, grain"),
             (os.path.join(wip, "after-lcm-white.png"), "AFTER \u00b7 + snap-in white plastic carry handle")],
            cols=3, tile_w=600)
    compose(os.path.join(OUT_DIR, "before-after-mailer-window.png"),
            "Mailer Box \u00b7 rectangular window, B-Flute 3 mm",
            [(os.path.join(wip, "before-mailer-window.png"), "BEFORE \u00b7 opaque grey patch on a thin card"),
             (os.path.join(wip, "after-mailer-window.png"), "AFTER \u00b7 pierced window, cut rims, interior visible, acetate film glint, 3 mm fluted edge")],
            cols=2, tile_w=640)
    compose(os.path.join(OUT_DIR, "before-after-gable.png"),
            "Gable Box \u00b7 pierced top carry slot + optional snap-in plastic handle",
            [(os.path.join(wip, "before-gable.png"), "BEFORE \u00b7 flat card slot"),
             (os.path.join(wip, "after-gable-none.png"), "AFTER \u00b7 pierced slot with cut rims + board thickness"),
             (os.path.join(wip, "after-gable-white.png"), "AFTER \u00b7 + white snap-in plastic carry handle")],
            cols=3, tile_w=600)
    compose(os.path.join(OUT_DIR, "lcm-open-half-closed.png"),
            "Long Carry Mailer \u00b7 Open 0% / 50% / Closed 100% with extruded board thickness (no z-fighting)",
            [(os.path.join(wip, "after-fold0.png"), "Open 0%"),
             (os.path.join(wip, "after-fold50.png"), "Fold 50%"),
             (os.path.join(wip, "after-fold100.png"), "Closed 100%")],
            cols=3, tile_w=600)
    compose(os.path.join(OUT_DIR, "flute-thickness-compare.png"),
            "Board thickness comparison \u00b7 Long Carry Mailer (same camera)",
            [(os.path.join(wip, "after-lcm-fc350.png"), "Folding carton 350 gsm \u00b7 0.5 mm (clean paper-core edge)"),
             (os.path.join(wip, "after-lcm-eflute.png"), "E-Flute \u00b7 1.5 mm (fluted edge)"),
             (os.path.join(wip, "after-lcm-bflute.png"), "B-Flute \u00b7 3.0 mm (fluted edge)"),
             (os.path.join(wip, "after-lcm-bcflute.png"), "BC-Flute double wall \u00b7 6.0 mm (fluted edge)")],
            cols=2, tile_w=680)
    compose(os.path.join(OUT_DIR, "lcm-plastic-handle-compare.png"),
            "Long Carry Mailer \u00b7 snap-in plastic carry handles (pierced slot + B-Flute 3 mm)",
            [(os.path.join(wip, "after-lcm-white.png"), "White snap-in plastic handle"),
             (os.path.join(wip, "after-lcm-black.png"), "Black snap-in plastic handle"),
             (os.path.join(wip, "after-lcm-clear.png"), "Clear snap-in plastic handle")],
            cols=3, tile_w=600)

    for fn in ("before-after-lcm.png", "before-after-mailer-window.png", "before-after-gable.png",
               "lcm-open-half-closed.png", "flute-thickness-compare.png", "mobile-390-lcm.png",
               "lcm-plastic-handle-compare.png"):
        p = os.path.join(OUT_DIR, fn)
        check(os.path.exists(p) and os.path.getsize(p) > 8000, "deliverable saved: %s" % fn)

    print("\n%d passed, %d failed" % (len(PASSES), len(FAILURES)))
    if FAILURES:
        for f in FAILURES:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    main()
