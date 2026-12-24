"""Comprehensive real-file download integrity test (local Flask + Playwright browser downloads, $0).

Runs the local Flask app in demo/sandbox checkout mode with a throw-away SQLite DB (no real card,
no live charge), obtains a valid sandbox Dieline Pass, and drives the real generator UI in
Chromium to download every export format for:
  * long-carry-mailer  (carry_handle=white + custom handle_w/h/x/y, B-Flute)
  * mailer-box         (custom window 70x36 @ +20 mm, cross-grid divider insert, B-Flute)

Paid formats (6): SVG, DXF, 1:1 PDF (single sheet dieline), A4 tiled PDF, Artwork PDF (custom
colour + logo + text), AI (.ai PDF-compatible).
Free formats (3): 2D Preview PNG (L x W x H only), 3D PNG (canvas export), Project JSON backup.

Every downloaded file is inspected on disk: HTTP status + Content-Disposition attachment filename +
extension, non-empty size, and real format parsing (SVG XML parse, DXF SECTION/EOF structure + line
count, PyMuPDF open/page count/page size/text + rendered PNG preview, PIL open for PNGs, JSON parse
for the project backup). Also verifies the live site: /api/health 200, the paid endpoints return
402 unpaid, and the free preview PNG returns 200.

Run (from products/dieline-mvp):
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu python3 tests/e2e_download_integrity.py
"""
import io
import json
import os
import re
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-download-integrity-2026-12-24")
os.makedirs(OUT_DIR, exist_ok=True)

_TMP = tempfile.mkdtemp(prefix="parceldie-e2e-dl-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "e2e-dl.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)
sys.path.insert(0, ROOT)

from werkzeug.serving import make_server  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402
from PIL import Image, ImageDraw  # noqa: E402
import pymupdf  # noqa: E402

import app as A  # noqa: E402

PORT = 5195
BASE = "http://127.0.0.1:%d" % PORT
LIVE = "https://parceldie.com"

FAILURES = []
PASSES = []
MATRIX = []


def check(cond, msg):
    if cond:
        PASSES.append(msg)
        print("  ok  ", msg)
    else:
        FAILURES.append(msg)
        print("  FAIL", msg)
    return bool(cond)


def row(slug, fmt, fname, size, http, content_check, ok):
    MATRIX.append({"structure": slug, "format": fmt, "filename": fname, "bytes": size,
                   "http": http, "check": content_check, "status": "PASS" if ok else "FAIL"})


def wait_dieline(page):
    page.wait_for_function(
        "() => { const e = document.getElementById('dielineSvg'); return e && e.querySelector('svg') && e.getAttribute('data-signature'); }",
        timeout=15000)


def make_logo(path):
    im = Image.new("RGBA", (300, 300), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.ellipse([20, 20, 280, 280], fill=(201, 59, 75, 255))
    d.ellipse([95, 95, 205, 205], fill=(255, 255, 255, 255))
    d.rectangle([130, 130, 170, 170], fill=(245, 197, 66, 255))
    im.save(path, "PNG")


def acquire_sandbox_pass(page, tier="single"):
    order = page.evaluate("""async (tier) => {
        const r = await fetch('/api/checkout', {method: 'POST', credentials: 'same-origin',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify({tier: tier, sandbox: true})});
        return await r.json();
    }""", tier)
    assert order.get("ok") and order.get("mode") == "sandbox", order
    done = page.evaluate("""async (oid) => {
        const r = await fetch('/api/checkout/sandbox-complete', {method: 'POST', credentials: 'same-origin',
            headers: {'Content-Type': 'application/json'}, body: JSON.stringify({order_id: oid})});
        return await r.json();
    }""", order["order_id"])
    assert done.get("ok") and str(done.get("pass_token", "")).startswith("pd_"), done
    check(done.get("status") == "sandbox_paid" and "no real charge" in str(done.get("notice", "")).lower(),
          "sandbox pass issued ($0, no card charged): tier=%s status=%s" % (tier, done.get("status")))
    return done


def trigger_download(page, action, timeout=40000):
    with page.expect_download(timeout=timeout) as di:
        action()
    return di.value


def pdf_open(path):
    doc = pymupdf.open(path)
    return doc


class Downloader:
    def __init__(self, page, slug, files_dir):
        self.page = page
        self.slug = slug
        self.files_dir = files_dir
        self.responses = []
        self.used = set()
        page.on("response", self._on_resp)

    def _on_resp(self, r):
        if "/api/export/" in r.url or "/api/preview/" in r.url:
            try:
                h = r.headers
            except Exception:
                h = {}
            self.responses.append({"url": r.url, "status": r.status, "headers": h, "used": False})

    def last_unused_response(self, needle):
        for i in range(len(self.responses) - 1, -1, -1):
            r = self.responses[i]
            if not r["used"] and needle in r["url"]:
                r["used"] = True
                return r
        return None

    def save(self, dl, sub=None):
        name = dl.suggested_filename
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", name)
        path = os.path.join(self.files_dir, (sub + "-" if sub else "") + safe)
        dl.save_as(path)
        return name, path


def validate_svg(path, slug):
    data = open(path, "rb").read()
    ok = data.lstrip().startswith(b"<") and b"<svg" in data[:4000]
    try:
        root = ET.fromstring(data)
        tag_ok = root.tag.lower().endswith("svg")
        w = root.attrib.get("width") or root.attrib.get("viewBox")
        layers = set()
        for el in root.iter():
            tag = el.tag.lower().split("}")[-1]
            if tag in ("g", "svg") and el.attrib.get("id"):
                layers.add(el.attrib["id"])
        n_paths = sum(1 for el in root.iter() if el.tag.lower().split("}")[-1] in ("path", "line", "polyline", "polygon"))
        ok = ok and tag_ok and bool(w) and {"cut", "fold", "bleed"} <= layers and n_paths > 10
        desc = "XML parsed, %d paths, layers=%s, width=%s height=%s" % (n_paths, sorted(layers)[:10], root.attrib.get("width"), root.attrib.get("height"))
    except Exception as e:
        ok = False
        desc = "XML parse error: %s" % e
    return ok, len(data), desc


def validate_dxf(path, expected_cut_lines=None):
    raw = open(path, "rb").read()
    try:
        txt = raw.decode("ascii")
    except Exception as e:
        return False, len(raw), "not ascii: %s" % e
    s = txt.lstrip("\ufeff\r\n ")
    # DXF may open with a 999 comment header before the first 0/SECTION pair
    ok = (s.startswith("0\nSECTION") or ("\n0\nSECTION\n" in ("\n" + s))) and ("0\nSECTION" in txt) \
        and ("0\nENDSEC" in txt) and ("0\nEOF" in txt) and ("$ACADVER" in txt)
    layers = all(("8\n%s\n" % L) in txt for L in ("CUT", "FOLD", "BLEED", "ANNOTATIONS"))
    n_cut = txt.count("0\nLINE\n8\nCUT\n")
    n_all = txt.count("0\nLINE\n")
    ok = ok and layers and n_cut > 10 and n_all >= n_cut
    desc = "SECTION/ENDSEC/EOF ok, layers CUT/FOLD/BLEED/ANNOTATIONS ok, %d CUT lines (%d LINE total)" % (n_cut, n_all)
    if expected_cut_lines is not None:
        ok = ok and n_cut == expected_cut_lines
        desc += " (expected %d)" % expected_cut_lines
    return ok, len(raw), desc


def validate_pdf(path, kind, doc=None, preview_path=None):
    try:
        pdf = pdf_open(path)
    except Exception as e:
        return False, os.path.getsize(path), "PDF open failed: %s" % e, None
    raw = open(path, "rb").read(8)
    ok = raw.startswith(b"%PDF-")
    pages = pdf.page_count
    sizes = [(round(p.rect.width), round(p.rect.height)) for p in pdf]
    texts = []
    for i in range(min(pages, 12)):
        try:
            texts.append(pdf[i].get_text() or "")
        except Exception:
            texts.append("")
    if pages > 12:
        try:
            texts.append(pdf[pages - 1].get_text() or "")
        except Exception:
            texts.append("")
    all_text = "\n".join(texts)
    desc = ""
    if kind == "pdf_single":
        ok = ok and pages == 2 and sizes[0][0] > 900 and sizes[1] == (595, 842)
        ok = ok and "Long Carry Mailer" in texts[0] or "Mailer Box" in texts[0]
        ok = ok and "Dieline specification sheet" in texts[1] and "Signature" in texts[1]
        desc = "%d pages %s; p1 1:1 sheet; p2 spec sheet" % (pages, sizes)
        if doc and doc.get("options", {}).get("carry_handle") not in (None, "none"):
            ok = ok and ("Plastic carry handle" in texts[1]) and ("carry_handle=%s" % doc["options"]["carry_handle"] in texts[1])
            desc += "; spec notes plastic carry handle"
        if doc and (doc.get("insert") or {}).get("active"):
            ok = ok and "Insert / divider" in texts[1]
            desc += "; spec includes insert row"
    elif kind == "pdf_a4":
        from dieline import printkit as pk
        plan = pk.tile_plan(doc, "a4")
        ok = ok and pages == plan["pages"] + 1
        ok = ok and all(sorted(s) == [595, 842] for s in sizes[:-1]) and sizes[-1] == (595, 842)
        ok = ok and ("Row 1/" in all_text) and ("A4" in all_text)
        ok = ok and "Dieline specification sheet" in texts[-1]
        desc = "%d pages (A4 %dx%d tiles + spec), A4 pages, Row/Col labels present" % (pages, plan["cols"], plan["rows"])
    elif kind == "pdf_artwork":
        ok = ok and pages in (2, 3)
        ok = ok and "WITH ARTWORK" in texts[0] and ("AURORA" in texts[0]) and ("REFRESH" in texts[0])
        if pages == 3:
            ok = ok and "INSIDE ARTWORK" in texts[1] and "Dieline specification sheet" in texts[2]
            desc = "3 pages (outside artwork + inside artwork + spec)"
        else:
            ok = ok and "Dieline specification sheet" in texts[1]
            desc = "2 pages (artwork proof + spec; no inside-face design set)"
        desc += "; custom text AURORA/REFRESH present"
    elif kind == "ai":
        ok = ok and pages >= 1 and sizes[0][0] > 900
        ok = ok and ("Long Carry Mailer" in texts[0] or "Mailer Box" in texts[0])
        desc = "%d page(s) %s; PDF-compatible .ai content" % (pages, sizes)
    else:
        ok = ok and pages >= 1
        desc = "%d pages %s" % (pages, sizes)
    if preview_path:
        try:
            pix = pdf[0].get_pixmap(dpi=100)
            pix.save(preview_path)
            im = Image.open(preview_path)
            im.verify()
            desc += "; rendered preview %dx%d" % (pix.width, pix.height)
        except Exception as e:
            ok = False
            desc += "; render failed: %s" % e
    pdf.close()
    return ok, os.path.getsize(path), desc, pages


def render_svg_preview(browser, svg_path, out_png):
    try:
        svg = open(svg_path, "r", encoding="utf-8").read()
        ctx = browser.new_context(viewport={"width": 900, "height": 900}, device_scale_factor=1)
        p = ctx.new_page()
        p.set_content('<html><body style="margin:0;background:#fff;display:flex;align-items:center;justify-content:center;height:900px">'
                      '<div id="w" style="width:900px;height:900px">' + svg.replace("<svg ", '<svg style="width:100%;height:100%" ', 1) + '</div></body></html>')
        p.wait_for_timeout(300)
        p.screenshot(path=out_png)
        ctx.close()
        return os.path.exists(out_png) and os.path.getsize(out_png) > 5000
    except Exception as e:
        print("  svg preview failed:", e)
        return False


def run_structure(page, browser, slug, url, design_edits=True, exact_dxf=True):
    print("\n=== %s ===" % slug)
    files_dir = os.path.join(OUT_DIR, slug)
    os.makedirs(files_dir, exist_ok=True)
    page.goto(BASE + url, wait_until="networkidle")
    wait_dieline(page)
    page.wait_for_timeout(500)
    doc = page.evaluate("""async () => {
        const pd = JSON.parse(document.getElementById('pageData').textContent);
        const pre = pd.pre || {};
        const q = new URLSearchParams(location.search);
        const defs = {L: pre.L, W: pre.W, H: pre.H, units: pre.units || 'mm', mode: pre.mode || 'inner', board: pre.board, bleed: pre.bleed || '3'};
        for (const k in defs) { if (!q.get(k) && defs[k] != null) q.set(k, defs[k]); }
        const u = '/api/dieline/' + location.pathname.split('/').pop() + '?' + q.toString();
        const r = await fetch(u, {credentials: 'same-origin'});
        return await r.json();
    }""")
    sig = doc["signature"]
    dims = doc["dims"]["inner"]
    t = doc["params"]["t"]
    base_name = "parceldie-%s-%gx%gx%gmm" % (slug, dims["L"], dims["W"], dims["H"])

    # fresh sandbox pass (single credit: first paid download spends it, the rest are already_unlocked)
    pass_res = acquire_sandbox_pass(page, "single")
    check(bool(sig), "%s: dieline loaded (signature %s…)" % (slug, sig[:8]))

    dl = Downloader(page, slug, files_dir)

    def paid(fmt_label, action, ext, validator, expect_pdf_name=None):
        d = trigger_download(page, action)
        name, path = dl.save(d)
        resp = dl.last_unused_response("/api/export/")
        size = os.path.getsize(path)
        http = resp["status"] if resp else None
        h = {k.lower(): v for k, v in (resp or {}).get("headers", {}).items()}
        cd = h.get("content-disposition", "")
        ctype = h.get("content-type", "")
        disp_ok = cd.startswith("attachment;") and ('filename="%s"' % name) in cd and name.endswith("." + ext)
        sig_ok = h.get("x-parceldie-signature") == sig
        pass_hdr = h.get("x-parceldie-pass", "")
        ok_v, vbytes, desc = validator(path)
        ok = (http == 200) and disp_ok and sig_ok and ok_v and (size == vbytes) and size > 500
        if expect_pdf_name:
            ok = ok and (expect_pdf_name in name)
        check(ok, "%s: %s -> %s (%d bytes) HTTP %s %s | %s" % (slug, fmt_label, name, size, http, pass_hdr, desc))
        row(slug, fmt_label, name, size, http, desc + " | CD attachment ok | pass=" + str(pass_hdr), ok)
        return {"name": name, "path": path, "headers": h, "size": size, "http": http, "pass": pass_hdr}

    # ---- 1. SVG (paid GET)
    r_svg = paid("SVG", lambda: page.click('[data-export="svg"]'), "svg", lambda p: validate_svg(p, slug))
    check(r_svg["pass"] == "credit_spent", "%s: first paid export spends the single pass credit (X-ParcelDie-Pass=%s)" % (slug, r_svg["pass"]))
    # ---- 2. DXF (paid GET)
    exp_lines = None
    if exact_dxf and not (doc.get("insert") or {}).get("active"):
        exp_lines = sum((len(lp["points"]) if lp.get("closed", True) else len(lp["points"]) - 1)
                        for lp in doc["layers"]["cut"] + doc["layers"]["holes"])
    r_dxf = paid("DXF", lambda: page.click('[data-export="dxf"]'), "dxf", lambda p: validate_dxf(p, exp_lines))
    check(r_dxf["pass"] == "already_unlocked", "%s: same design signature reuses the unlock (X-ParcelDie-Pass=%s)" % (slug, r_dxf["pass"]))

    # ---- 3. 1:1 PDF (Print PDF, dieline only, single sheet)
    page.click('#printModeSeg .seg-btn[data-printmode="dieline"]')
    page.click('#printSheetSeg .seg-btn[data-sheet="single"]')
    page.wait_for_timeout(200)
    prev_1to1 = os.path.join(OUT_DIR, "preview-%s-1to1-pdf.png" % slug)
    r_pdf1 = paid("1:1 PDF", lambda: page.click('[data-export="pdf"]'), "pdf",
                  lambda p: validate_pdf(p, "pdf_single", doc=doc, preview_path=prev_1to1)[:3], expect_pdf_name="-t%g.pdf" % t)

    # ---- 4. A4 tiled PDF
    page.click('#printSheetSeg .seg-btn[data-sheet="a4"]')
    page.wait_for_timeout(200)
    prev_a4 = os.path.join(OUT_DIR, "preview-%s-a4-tiled-pdf.png" % slug)
    r_a4 = paid("A4 tiled PDF", lambda: page.click('[data-export="pdf"]'), "pdf",
                lambda p: validate_pdf(p, "pdf_a4", doc=doc, preview_path=prev_a4)[:3], expect_pdf_name="-a4-tiles-")

    # ---- 5. Artwork PDF (custom colour + logo + text via Panel Editor)
    if design_edits:
        page.click('.stage-tabs [data-view="2d"]')
        page.wait_for_timeout(300)
        logo_path = os.path.join(OUT_DIR, "fixture-logo.png")
        if not os.path.exists(logo_path):
            make_logo(logo_path)
        page.click('#panelChips .panel-chip[data-face-id="lid"]')
        page.wait_for_timeout(150)
        page.fill("#ppText1", "AURORA")
        page.fill("#ppText2", "Small batch · 250 g")
        page.set_input_files("#ppLogoUpload", logo_path)
        page.wait_for_selector("#ppLogoControls:not([hidden])", timeout=8000)
        page.wait_for_timeout(500)
        front_chip = '#panelChips .panel-chip[data-face-id="front"]'
        if page.locator(front_chip).count() > 0:
            page.click(front_chip)
        else:
            page.click('#panelChips .panel-chip[data-face-id="lid"]')
        page.wait_for_timeout(150)
        page.check("#ppBgCustom")
        sw = '#ppBgSwatches .pp-sw[data-color="#1b2a33"]'
        if page.locator(sw).count() > 0:
            page.click(sw)
        else:
            page.eval_on_selector("#ppBgColor", "el => { el.value = '#1b2a33'; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.fill("#ppText1", "REFRESH")
        page.fill("#ppText2", "250 ml")
        page.eval_on_selector("#ppTextColor", "el => { el.value = '#f5c542'; el.dispatchEvent(new Event('input', {bubbles:true})); }")
        page.wait_for_timeout(300)
    page.click('#printModeSeg .seg-btn[data-printmode="artwork"]')
    page.click('#printSheetSeg .seg-btn[data-sheet="single"]')
    page.wait_for_timeout(250)
    prev_art = os.path.join(OUT_DIR, "preview-%s-artwork-pdf.png" % slug)
    r_art = paid("Artwork PDF", lambda: page.click('[data-export="pdf"]'), "pdf",
                 lambda p: validate_pdf(p, "pdf_artwork", doc=doc, preview_path=prev_art)[:3], expect_pdf_name="-artwork-proof")
    check(int(r_art["headers"].get("x-parceldie-artwork-panels") or 0) >= 1 and int(r_art["headers"].get("x-parceldie-artwork-logos") or 0) >= 1,
          "%s: artwork PDF carries custom design (panels=%s, logos=%s)" % (slug, r_art["headers"].get("x-parceldie-artwork-panels"), r_art["headers"].get("x-parceldie-artwork-logos")))
    page.click('#printModeSeg .seg-btn[data-printmode="dieline"]')
    page.click('#printSheetSeg .seg-btn[data-sheet="single"]')

    # ---- 6. AI (PDF-compatible .ai)
    prev_ai = os.path.join(OUT_DIR, "preview-%s-ai.png" % slug)
    r_ai = paid("AI", lambda: page.click('[data-export="ai"]'), "ai",
                lambda p: validate_pdf(p, "ai", doc=None, preview_path=prev_ai)[:3])
    check(r_ai["headers"].get("x-parceldie-format") == "ai-illustrator-compatible-pdf",
          "%s: .ai response is honestly labelled ai-illustrator-compatible-pdf" % slug)

    # ---- FREE 1: 2D Preview PNG (free, watermarked, L×W×H only)
    page.wait_for_timeout(200)
    dpr = trigger_download(page, lambda: page.click("#btnPreviewPng"))
    prev_name, prev_path = dl.save(dpr)
    prev_resp = dl.last_unused_response("/api/preview/")
    prev_h = {k.lower(): v for k, v in (prev_resp or {}).get("headers", {}).items()}
    prev_http = (prev_resp or {}).get("status")
    try:
        im = Image.open(prev_path)
        im.verify()
        im2 = Image.open(prev_path)
        pw, ph = im2.size
        png_ok = im2.format == "PNG" and pw >= 200 and ph >= 200 and os.path.getsize(prev_path) > 5000
    except Exception as e:
        png_ok = False
        pw = ph = 0
    # L×W×H only: sanitised preview annotations = title (the inside L×W×H) + plain panel names, zero digits elsewhere
    from dieline import exporters as ex_dl
    anns = ex_dl.preview_annotations(doc)
    kinds = sorted(set(a["kind"] for a in anns))
    title_ann = [a for a in anns if a["kind"] == "title"]
    plain_texts = [a["text"] for a in anns if a["kind"] == "text"]
    title_txt = title_ann[0]["text"] if title_ann else ""
    dims_txt = "%g × %g × %g mm" % (dims["L"], dims["W"], dims["H"])
    leaks = [t for t in plain_texts if re.search(r"\d", t)]
    raw_has_dim = any(a["kind"] == "dim" for a in doc["layers"]["annotations"])
    only_dims = kinds == ["text", "title"] and (dims_txt in title_txt) and (not leaks) and ("FLAT" not in title_txt) and ("t=" not in title_txt) and raw_has_dim
    prev_hdrs = {k.lower(): v for k, v in prev_h.items()}
    p_ok = prev_http == 200 and prev_hdrs.get("x-parceldie-preview") == "watermarked-low-res" and png_ok and only_dims \
        and prev_name == "parceldie-preview-%s.png" % slug
    if not p_ok:
        print("   preview debug:", prev_http, prev_h, png_ok, only_dims, kinds, title_txt, leaks)
    check(p_ok, "%s: 2D Preview PNG -> %s (%dx%d, %d bytes) HTTP %s watermarked | title has L×W×H only (%s), 0 extra dims/numbers" % (
        slug, prev_name, pw, ph, os.path.getsize(prev_path), prev_http, dims_txt))
    row(slug, "2D Preview PNG (free)", prev_name, os.path.getsize(prev_path), prev_http,
        "PNG %dx%d; title '%s'; no dim lines, no digits in panel labels" % (pw, ph, dims_txt), p_ok)

    # ---- FREE 2: 3D PNG (client-side canvas export)
    page.click('.stage-tabs [data-view="3d"]')
    page.wait_for_timeout(700)
    d3 = trigger_download(page, lambda: page.click("#save3dPng"))
    n3, p3 = dl.save(d3)
    try:
        im3 = Image.open(p3)
        im3.verify()
        im3 = Image.open(p3).convert("RGBA")
        ex3 = im3.getextrema()
        w3, h3 = im3.size
        # canvas export is mostly transparent outside the box; make sure actual box pixels exist
        alpha = im3.getchannel("A")
        ahist = alpha.histogram()
        opaque = sum(ahist[128:])
        p3_ok = im3.format is None and os.path.getsize(p3) > 8000 and w3 >= 480 and h3 >= 360 and opaque > 3000
        desc3 = "PNG %dx%d, %d opaque px (box + handle rendered)" % (w3, h3, opaque)
    except Exception as e:
        p3_ok = False
        desc3 = "PNG open failed: %s" % e
        w3 = h3 = 0
    p3_ok = p3_ok and n3 == "parceldie-%s-3d-mockup.png" % slug
    check(p3_ok, "%s: 3D PNG -> %s (%d bytes) | %s" % (slug, n3, os.path.getsize(p3), desc3))
    row(slug, "3D PNG (free)", n3, os.path.getsize(p3), "client canvas", desc3, p3_ok)

    # ---- FREE 3: Project JSON backup (export .parceldie.json)
    page.click('.stage-tabs [data-view="2d"]')
    page.wait_for_timeout(300)
    page.fill("#projectName", "%s integrity project" % slug)
    page.click("#saveDraftBtn")
    page.wait_for_timeout(500)
    page.click("#openProjectsBtn")
    page.wait_for_timeout(500)
    dj = trigger_download(page, lambda: page.click("#exportProjectsBtn"))
    nj, pj = dl.save(dj)
    try:
        proj = json.load(open(pj, encoding="utf-8"))
        items = proj if isinstance(proj, list) else (proj.get("projects") if isinstance(proj, dict) else None)
        if items is None and isinstance(proj, dict):
            items = [proj]
        pick = None
        for it in (items or []):
            c0 = it.get("config", it)
            if abs(float(c0.get("L", 0)) - dims["L"]) < 1e-6 and abs(float(c0.get("W", 0)) - dims["W"]) < 1e-6 and abs(float(c0.get("H", 0)) - dims["H"]) < 1e-6:
                pick = it
                break
        cfg = (pick or (items[0] if items else {})).get("config", (pick or {}))
        opts = cfg.get("options") or {}
        cfg_ok = nj.endswith(".parceldie.json") and os.path.getsize(pj) > 200
        cfg_ok = cfg_ok and abs(float(cfg.get("L", 0)) - dims["L"]) < 1e-6 and abs(float(cfg.get("W", 0)) - dims["W"]) < 1e-6 and abs(float(cfg.get("H", 0)) - dims["H"]) < 1e-6
        if slug == "long-carry-mailer":
            cfg_ok = cfg_ok and opts.get("carry_handle") == "white" and float(opts.get("handle_w")) == 90 and float(opts.get("handle_x")) == 40
        else:
            cfg_ok = cfg_ok and opts.get("window_style") == "rect" and float(opts.get("window_w")) == 70
        descj = "JSON parsed, %d project(s), dims %gx%gx%g, options=%s" % (
            len(items or []), float(cfg.get("L", 0)), float(cfg.get("W", 0)), float(cfg.get("H", 0)),
            {k: opts.get(k) for k in ("carry_handle", "handle_w", "handle_x", "window_style", "window_w") if opts.get(k) is not None})
    except Exception as e:
        cfg_ok = False
        descj = "JSON parse error: %s" % e
    check(cfg_ok, "%s: Project JSON backup -> %s (%d bytes) | %s" % (slug, nj, os.path.getsize(pj), descj))
    row(slug, "Project JSON (free)", nj, os.path.getsize(pj), "client blob", descj, cfg_ok)
    page.click("#projectsDoneBtn")
    page.wait_for_timeout(300)

    # render the downloaded SVG to a preview PNG (quick visual proof)
    svg_prev = os.path.join(OUT_DIR, "preview-%s-svg.png" % slug)
    svg_render_ok = render_svg_preview(browser, r_svg["path"], svg_prev)
    check(svg_render_ok, "%s: downloaded SVG renders to a preview PNG (%s)" % (slug, os.path.basename(svg_prev)))

    # screenshot the generator UI showing the plastic carry handle selector (LCM only)
    if slug == "long-carry-mailer":
        try:
            page.locator("#optFieldCarryHandle").scroll_into_view_if_needed()
            page.wait_for_timeout(250)
        except Exception:
            pass
        page.screenshot(path=os.path.join(OUT_DIR, "lcm-generator-carry-handle-ui.png"))
    return doc


def live_checks():
    print("\n=== LIVE https://parceldie.com ===")

    def req(method, path, body=None, timeout=30):
        url = LIVE + path
        data = json.dumps(body).encode("utf-8") if body is not None else None
        r = urllib.request.Request(url, data=data, method=method)
        if data is not None:
            r.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(r, timeout=timeout) as resp:
                return resp.status, dict(resp.headers), resp.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()
        except Exception as e:
            return None, {}, str(e).encode()

    st, hdr, body = req("GET", "/api/health")
    ok_health = st == 200
    try:
        hj = json.loads(body.decode())
        ok_health = ok_health and hj.get("ok") is True and hj.get("structures", 0) >= 101
    except Exception:
        hj = {}
    check(ok_health, "live /api/health -> HTTP %s ok=%s structures=%s" % (st, hj.get("ok"), hj.get("structures")))

    q = "L=300&W=110&H=80&units=mm&mode=inner&board=bflute&bleed=3&carry_handle=white&handle_w=90&handle_h=16&handle_x=40"
    paid_calls = [
        ("SVG", "GET", "/api/export/long-carry-mailer/svg?" + q, None),
        ("DXF", "GET", "/api/export/long-carry-mailer/dxf?" + q, None),
        ("AI", "GET", "/api/export/long-carry-mailer/ai?" + q, None),
        ("1:1 PDF (single dieline)", "POST", "/api/export/long-carry-mailer/pdf?" + q, {"mode": "dieline", "sheet": "single"}),
        ("A4 tiled PDF", "POST", "/api/export/long-carry-mailer/pdf?" + q, {"mode": "dieline", "sheet": "a4"}),
        ("Artwork PDF", "POST", "/api/export/long-carry-mailer/pdf?" + q, {"mode": "artwork", "sheet": "single", "design": {}}),
        ("vector GET pdf", "GET", "/api/export/long-carry-mailer/pdf?" + q, None),
    ]
    live_rows = []
    for label, method, path, body in paid_calls:
        st, hdr, b = req(method, path, body)
        try:
            j = json.loads(b.decode())
        except Exception:
            j = {}
        ok = st == 402 and j.get("ok") is False and j.get("error") == "no_pass"
        check(ok, "live unpaid %s -> HTTP %s error=%s" % (label, st, j.get("error")))
        live_rows.append((label, method, st, j.get("error"), ok))

    st, hdr, body = req("GET", "/api/preview/long-carry-mailer.png?" + q)
    live_prev = os.path.join(OUT_DIR, "live-preview-lcm.png")
    png_ok = st == 200 and body[:8] == b"\x89PNG\r\n\x1a\n"
    try:
        open(live_prev, "wb").write(body)
        im = Image.open(live_prev)
        im.verify()
        im2 = Image.open(live_prev)
        png_ok = png_ok and im2.format == "PNG" and im2.size[0] >= 200
        psz = im2.size
    except Exception as e:
        png_ok = False
        psz = (0, 0)
    cd = hdr.get("Content-Disposition") or hdr.get("content-disposition") or ""
    check(png_ok, "live /api/preview/long-carry-mailer.png -> HTTP %s PNG %s (%d bytes) CD=%s" % (st, psz, len(body), cd))
    row("long-carry-mailer", "LIVE preview PNG (free)", "live-preview-lcm.png", len(body), st, "PNG %s watermarked %s" % (psz, cd), png_ok)
    for label, method, st, err, ok in live_rows:
        row("long-carry-mailer", "LIVE unpaid " + label, "-", 0, st, "clean 402 error=%s" % err, ok)


def write_matrix():
    lines = ["| Structure | Format | Filename | Size (bytes) | HTTP | Verification check | Status |",
             "|---|---|---|---:|---:|---|---|"]
    for r in MATRIX:
        lines.append("| %s | %s | `%s` | %d | %s | %s | %s |" % (
            r["structure"], r["format"], r["filename"], r["bytes"], r["http"], str(r["check"]).replace("|", "/"), r["status"]))
    md = "\n".join(lines) + "\n"
    p = os.path.join(OUT_DIR, "download-integrity-matrix.md")
    open(p, "w", encoding="utf-8").write(md)
    print("\nSaved matrix:", p)
    print(md)


def main():
    server = make_server("127.0.0.1", PORT, A.app, threaded=True)
    th = threading.Thread(target=server.serve_forever, daemon=True)
    th.start()
    try:
        with sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=["--no-sandbox", "--disable-dev-shm-usage"])
            ctx = browser.new_context(viewport={"width": 1280, "height": 900}, accept_downloads=True, device_scale_factor=1)
            page = ctx.new_page()
            errs = []
            page.on("console", lambda m: errs.append(m.text) if m.type == "error" else None)
            page.on("pageerror", lambda e: errs.append("PAGEERR " + str(e)))

            # long-carry-mailer: carry_handle=white + custom handle slot 90x16 @ +40 mm, B-Flute 3 mm
            run_structure(page, browser, "long-carry-mailer",
                          "/dieline/long-carry-mailer?carry_handle=white&handle_w=90&handle_h=16&handle_x=40&handle_y=0&board=bflute")
            check(not [e for e in errs if "402" not in e], "long-carry-mailer: zero console/page errors during all downloads (%s)" % [e for e in errs if "402" not in e][:2])
            errs.clear()

            # mailer-box: custom window 70x36 @ +20 mm + cross-grid divider insert + B-Flute 3 mm
            modal = page.locator("#insertGroup")
            run_structure(page, browser, "mailer-box",
                          "/dieline/mailer-box?window_style=rect&window_w=70&window_h=36&window_x=20&window_y=0&insert=cross&ins_rows=2&ins_cols=2&ins_h=70&ins_t=0.5&ins_clear=1&board=bflute")
            check(not [e for e in errs if "402" not in e], "mailer-box: zero console/page errors during all downloads (%s)" % [e for e in errs if "402" not in e][:2])
            ctx.close()
            browser.close()
    finally:
        server.shutdown()

    live_checks()
    write_matrix()
    print("\n%d passed, %d failed" % (len(PASSES), len(FAILURES)))
    if FAILURES:
        for f in FAILURES:
            print("  FAILED:", f)
        sys.exit(1)


if __name__ == "__main__":
    main()
