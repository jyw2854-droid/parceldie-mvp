"""Bake studio-lit Three.js PBR WebP thumbnails for the ParcelDie catalog (v2 Phase 2).

Uses the SAME self-hosted PBR renderer as the live generator (static/js/three-lite.js +
static/js/fold-pbr.js + static/js/vendor/three.module.min.js). A headless Chromium (Playwright)
loads a tiny local-only harness page (registered only inside this script's Flask process) that
mounts the exact PDFold facade with the structure's real model JSON, waits for the Three.js
WebGL upgrade, then screenshots the #fold3d canvas at 360×270 CSS / DPR 2 = 720×540 px and
encodes it as WebP.

Outputs (committed, served at /static/thumbs_pbr/<slug>.webp):
  * static/thumbs_pbr/<slug>.webp        — all 101 box structures
  * static/thumbs_pbr/p/<preset>.webp    — all 100 ready-size templates (with --presets)

Run from products/dieline-mvp:
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
        python3 scripts/render_thumbs_pbr.py [--presets] [--only slug1,slug2] [--limit N]
"""
import argparse
import io
import json
import os
import sys
import tempfile
import threading
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

ARGS = ["--no-sandbox", "--use-gl=angle", "--use-angle=swiftshader", "--enable-webgl", "--ignore-gpu-blocklist"]
OUT_STRUCT = os.path.join(ROOT, "static", "thumbs_pbr")
OUT_PRESET = os.path.join(OUT_STRUCT, "p")

HARNESS_HTML = """<!doctype html>
<html><head><meta charset="utf-8">
<style>
html, body { margin: 0; padding: 0; background: transparent; }
#fold3d { display: block; width: 360px; height: 270px;
  background: radial-gradient(120% 120% at 50% 32%, #fffdf9 0%, #f5efe4 55%, #e7dcc8 100%); }
</style></head>
<body>
<canvas id="fold3d"></canvas>
<script src="/static/js/three-lite.js?v=%(v)s"></script>
<script src="/static/js/fold-pbr.js?v=%(v)s"></script>
<script>
(function () {
  var fv = window.PDFold.create(document.getElementById('fold3d'));
  window.__fv = fv;
  window.__applyDoc = function (DOC, fold) {
    fv.setModel(DOC.model);
    fv.setBoard({ t: DOC.board && DOC.board.t, family: DOC.board && DOC.board.family });
    fv.setCarryHandle(DOC.model && DOC.model.carryHandle ? DOC.model.carryHandle.style : 'none');
    fv.setFinish({ outer: '#ba8c62', inner: '#ba8c62', gloss: 0 });
    fv.setStudio({ backdrop: 'warm', lighting: 'softbox', sheen: 'matte', foil: null, texture: 'kraft',
                   corrugated: !!(DOC.board && DOC.board.family === 'corrugated'), fluteEdge: true });
    fv.setFold(fold);
    try { fv.resize(); fv.draw(); } catch (e) {}
  };
  window.PDFoldPBR.ready.then(function (st) {
    window.__thumbStatus = st;
    window.__thumbReady = true;
  });
})();
</script>
</body></html>
"""


def start_server():
    tmp = tempfile.mkdtemp(prefix="parceldie-thumbs-")
    os.environ["PARCELDIE_DB"] = os.path.join(tmp, "thumbs.db")
    os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
    os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
    for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
        os.environ.pop(k, None)
    import app as A
    from dieline import catalog_presets as cp
    from flask import Response, abort
    from werkzeug.serving import make_server

    def harness_doc(kind, slug):
        if kind == "s":
            if slug not in A.geo.STRUCTURES:
                abort(404)
            m = A.geo.STRUCTURES[slug]
            d0 = m["default"]
            pre = {"L": d0["L"], "W": d0["W"], "H": d0["H"], "units": "mm", "mode": "inner",
                   "board": m["board"], "bleed": "3"}
            doc = A._initial_doc(slug, pre)
        else:
            p = cp.get_preset(slug)
            if p is None:
                abort(404)
            doc = A._initial_doc(p["structure"], A._preset_pre(p), options=p["options"])
        if not doc or not doc.get("ok"):
            abort(500)
        return Response(json.dumps(doc), mimetype="application/json")

    def harness_shell():
        return Response(HARNESS_HTML.replace("%(v)s", "pbr"), mimetype="text/html")

    A.app.add_url_rule("/__pbr_thumb/doc/<kind>/<slug>", "pbr_thumb_doc", harness_doc)
    A.app.add_url_rule("/__pbr_thumb/shell", "pbr_thumb_shell", harness_shell)
    srv = make_server("127.0.0.1", 0, A.app, threaded=True)
    port = srv.server_port
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, "http://127.0.0.1:%d" % port


SNAP_JS = """async (u) => {
  const r = await fetch(u); const doc = await r.json();
  const q = new URL(u).searchParams.get('fold'); window.__applyDoc(doc, q ? parseFloat(q) : 1);
  const b = window.__fv.__backend; const w = 720, h = 540;
  b._w = w; b._h = h; b.renderer.setPixelRatio(1); b.renderer.setSize(w, h, false);
  b.camera.aspect = w / h; b.camera.updateProjectionMatrix(); b.draw();
  const c = document.createElement('canvas'); c.width = w; c.height = h; const x = c.getContext('2d');
  b._drawBackdrop2D(x, w, h); x.drawImage(b.renderer.domElement, 0, 0, w, h);
  const url = c.toDataURL('image/png');
  b._w = 360; b._h = 270; b.renderer.setPixelRatio(2); b.renderer.setSize(360, 270, false);
  b.camera.aspect = 360 / 270; b.camera.updateProjectionMatrix(); b.draw();
  return { url: url, lost: !!(b.renderer.getContext() && b.renderer.getContext().isContextLost()) };
}"""


MIN_BYTES = 2600   # a real 720x540 studio box WebP is 4-10 KB; backdrop-only blank is ~1.6 KB

# per-structure thumbnail fold override: folder-pocket-a4 is a flat folder whose front cover at
# fold=1 hides the inside document pocket -> bake it with the cover open ~110 deg (s=0.64)
THUMB_FOLD = {"folder-pocket-a4": 0.64}


def _fold_q(slug, structure=None):
    f = THUMB_FOLD.get(structure or slug)
    return ("?fold=%s" % f) if f is not None else ""


def shoot(page, url, out_path):
    """Render one doc; returns (bytes, context_lost). Caller reloads the page on blank or lost context."""
    import base64
    from PIL import Image
    res = page.evaluate(SNAP_JS, url)
    data_url = res["url"] if isinstance(res, dict) else res
    lost = bool(res.get("lost")) if isinstance(res, dict) else False
    raw = base64.b64decode(data_url.split(",", 1)[1])
    im = Image.open(io.BytesIO(raw)).convert("RGB")
    if im.size != (720, 540):
        im = im.resize((720, 540), Image.LANCZOS)
    im.save(out_path, "WEBP", quality=86, method=4)
    return os.path.getsize(out_path), lost


def new_shell(ctx, base):
    page = ctx.new_page()
    page.goto(base + "/__pbr_thumb/shell", wait_until="domcontentloaded", timeout=45000)
    page.wait_for_function("() => window.__thumbReady === true", timeout=30000)
    return page


def render_retry(ctx, base, page, url, out_path):
    """Bake one thumbnail, recovering from WebGL context loss by recycling the page."""
    for attempt in range(5):
        sz, lost = shoot(page, url, out_path)
        if sz >= MIN_BYTES and not lost:
            return sz, page
        try: page.close()
        except Exception: pass
        page = new_shell(ctx, base)
    return sz, page


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--presets", action="store_true", help="also bake the 100 ready-size template thumbnails")
    ap.add_argument("--only", default="", help="comma-separated slugs / preset slugs")
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--presets-only", action="store_true", help="skip structures, bake presets only")
    args = ap.parse_args()

    from dieline import popularity as pop
    from dieline import catalog_presets as cp

    os.makedirs(OUT_STRUCT, exist_ok=True)
    if args.presets:
        os.makedirs(OUT_PRESET, exist_ok=True)

    slugs = list(pop.ALL_ORDER)
    if args.only:
        want = [s.strip() for s in args.only.split(",") if s.strip()]
        slugs = [s for s in slugs if s in want]
    if args.presets and args.presets_only:
        slugs = []
    if args.start:
        slugs = slugs[args.start:]
    if args.limit and slugs:
        slugs = slugs[:args.limit]

    srv, base = start_server()
    t0 = time.time()
    done = 0
    total_bytes = 0
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            b = p.chromium.launch(args=ARGS)
            ctx = b.new_context(viewport={"width": 420, "height": 320}, device_scale_factor=2)
            page = ctx.new_page()
            page = new_shell(ctx, base)
            for i, slug in enumerate(slugs, start=1):
                out = os.path.join(OUT_STRUCT, slug + ".webp")
                try:
                    sz, page = render_retry(ctx, base, page, base + "/__pbr_thumb/doc/s/" + slug + _fold_q(slug), out)
                    total_bytes += sz; done += 1
                    if i % 10 == 0 or i == len(slugs):
                        print("[struct %d/%d] %s %.1f KB  (%.1fs)" % (i, len(slugs), slug, sz / 1024.0, time.time() - t0), flush=True)
                except Exception as e:
                    print("FAIL struct %s: %s" % (slug, str(e)[:200]), flush=True)
            if args.presets:
                presets = list(cp.PRESETS)
                if args.only:
                    want = [s.strip() for s in args.only.split(",") if s.strip()]
                    presets = [q for q in presets if q["slug"] in want]
                elif args.start or args.limit:
                    pstart = args.start if args.presets_only else 0
                    presets = presets[pstart:]
                    if args.limit:
                        presets = presets[:args.limit]
                for i, pr in enumerate(presets, start=1):
                    out = os.path.join(OUT_PRESET, pr["slug"] + ".webp")
                    try:
                        sz, page = render_retry(ctx, base, page, base + "/__pbr_thumb/doc/p/" + pr["slug"]
                                                + _fold_q(pr["slug"], pr.get("structure")), out)
                        total_bytes += sz; done += 1
                        if i % 10 == 0 or i == len(presets):
                            print("[preset %d/%d] %s %.1f KB  (%.1fs)" % (i, len(presets), pr["slug"], sz / 1024.0, time.time() - t0), flush=True)
                    except Exception as e:
                        print("FAIL preset %s: %s" % (pr["slug"], str(e)[:200]), flush=True)
            b.close()
    finally:
        srv.shutdown()
    print("DONE: %d thumbnails, %.2f MB, %.1fs" % (done, total_bytes / 1048576.0, time.time() - t0))


if __name__ == "__main__":
    main()
