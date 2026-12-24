"""Capture live proof screenshots for the free 2D preview watermark (2026-12-25).

Runs Playwright against the live site (default https://parceldie.com, override with
PARCELDIE_LIVE_BASE) and writes proof images to
downloads/parceldie-watermark-2026-12-25/:

  * after-2d-desktop.png / before-2d-desktop.png   (2D dieline, watermark shown / hidden)
  * after-2d-mobile-390.png / before-2d-mobile-390.png
  * after-3d-desktop.png                          (3D view — clean, no watermark)
  * live-preview-mailer-box.png                   (GET /api/preview/mailer-box.png)

Run from products/dieline-mvp:
    LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu \
        python3 tests/capture_watermark.py
"""
import json
import os
import sys
import urllib.parse
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT_DIR = os.path.join(WORKSPACE, "downloads", "parceldie-watermark-2026-12-25")
os.makedirs(OUT_DIR, exist_ok=True)

BASE = os.environ.get("PARCELDIE_LIVE_BASE", "https://parceldie.com").rstrip("/")
PAGE_URL = BASE + "/dieline/mailer-box"
PREVIEW_QS = "L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3"
PREVIEW_URL = BASE + "/api/preview/mailer-box.png?" + PREVIEW_QS

READY = ("() => { const e = document.getElementById('dielineSvg');"
         " return e && e.querySelector('svg') && e.getAttribute('data-signature'); }")


def _wait_2d(page):
    page.wait_for_function(READY, timeout=30000)
    page.wait_for_timeout(1200)


def _wm_state(page):
    return page.evaluate("""() => {
      const host = document.getElementById('dielineSvg');
      const svg = host.querySelector('svg');
      const g = svg.querySelector('g[data-layer="watermark"]');
      const pat = svg.querySelector('pattern#pdPreviewWatermarkPat');
      const t = pat && pat.querySelector('text');
      const r = g && g.querySelector('rect');
      const cs = g ? getComputedStyle(g) : null;
      // what receives a real click at the centre of the drawing (must NOT be the watermark)?
      const box = svg.getBoundingClientRect();
      const hit = document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2);
      const hl = hit && hit.closest('[data-layer]');
      const hitLayer = hl ? hl.getAttribute('data-layer') : null;
      const stroke = svg.querySelector('g[data-layer="cut"] path');
      return {
        hostAttr: host.getAttribute('data-watermark'),
        hasGroup: !!g, groupLayer: g && g.getAttribute('data-layer'),
        ariaHidden: g && g.getAttribute('aria-hidden'),
        pointerEvents: cs && cs.pointerEvents,
        patternId: pat && pat.id,
        patternTransform: pat && pat.getAttribute('patternTransform'),
        text: t && t.textContent,
        fillOpacity: t && t.getAttribute('fill-opacity'),
        fontSize: t && t.getAttribute('font-size'),
        rectFill: r && r.getAttribute('fill'),
        lastChildLayer: svg.lastElementChild && svg.lastElementChild.getAttribute('data-layer'),
        cutStroke: stroke && stroke.getAttribute('stroke'),
        hitLayer: hitLayer,
        wm3d: document.querySelectorAll('#view3d [data-layer="watermark"]').length,
        svgDraggable: svg.getAttribute('draggable'),
      };
    }""")


def _hide_watermark(page):
    page.evaluate("() => { const g = document.querySelector('#dielineSvg g[data-layer=\\\"watermark\\\"]'); if (g) g.style.display = 'none'; }")
    page.wait_for_timeout(200)


def main():
    from playwright.sync_api import sync_playwright
    report = {"base": BASE, "page": PAGE_URL}
    with sync_playwright() as p:
        b = p.chromium.launch(args=["--no-sandbox"])
        # ---- desktop 2D
        pg = b.new_page(viewport={"width": 1440, "height": 1000})
        pg.goto(PAGE_URL, wait_until="networkidle")
        _wait_2d(pg)
        report["desktop_2d"] = _wm_state(pg)
        pg.locator("#dielineSvg").screenshot(path=os.path.join(OUT_DIR, "after-2d-desktop.png"))
        pg.screenshot(path=os.path.join(OUT_DIR, "after-2d-desktop-page.png"))
        _hide_watermark(pg)
        pg.locator("#dielineSvg").screenshot(path=os.path.join(OUT_DIR, "before-2d-desktop.png"))
        # restore + desktop 3D (must be clean)
        pg.evaluate("() => { const g = document.querySelector('#dielineSvg g[data-layer=\\\"watermark\\\"]'); if (g) g.style.display = ''; }")
        pg.evaluate("() => document.querySelector('.stage-tabs [data-view=\"3d\"]').click()")
        pg.wait_for_timeout(1500)
        report["desktop_3d"] = pg.evaluate("""() => ({
          view3dVisible: !document.getElementById('view3d').hidden,
          watermarkIn3d: Array.from(document.querySelectorAll('#view3d [data-layer]'))
            .filter(e => e.getAttribute('data-layer') === 'watermark').length,
          canvas: !!document.getElementById('fold3d'),
        })""")
        pg.locator("#view3d").screenshot(path=os.path.join(OUT_DIR, "after-3d-desktop.png"))
        pg.close()

        # ---- mobile 390px 2D
        pm = b.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
        pm.goto(PAGE_URL, wait_until="networkidle")
        _wait_2d(pm)
        report["mobile_2d"] = _wm_state(pm)
        pm.locator("#dielineSvg").screenshot(path=os.path.join(OUT_DIR, "after-2d-mobile-390.png"))
        pm.screenshot(path=os.path.join(OUT_DIR, "after-2d-mobile-390-page.png"))
        _hide_watermark(pm)
        pm.locator("#dielineSvg").screenshot(path=os.path.join(OUT_DIR, "before-2d-mobile-390.png"))
        pm.close()
        b.close()

    # ---- free preview PNG straight from the live endpoint
    req = urllib.request.Request(PREVIEW_URL, headers={"User-Agent": "ParcelDie-proof/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        png = r.read()
        headers = {k.lower(): v for k, v in r.headers.items()}
    with open(os.path.join(OUT_DIR, "live-preview-mailer-box.png"), "wb") as f:
        f.write(png)
    report["live_png"] = {"status": 200, "bytes": len(png), "preview_header": headers.get("x-parceldie-preview")}

    with open(os.path.join(OUT_DIR, "capture-report.json"), "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(json.dumps(report, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
