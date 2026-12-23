"""Generate a real, print-ready sample export pack (SVG + PDF + AI + DXF + watermarked PNG preview + SPEC).

Run from products/dieline-mvp:
    python3 scripts/make_samples.py
Writes to <workspace>/downloads/dieline-mvp-samples/.
"""
import os
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WORKSPACE = os.path.dirname(os.path.dirname(ROOT))
OUT = os.path.join(WORKSPACE, "downloads", "dieline-mvp-samples")
sys.path.insert(0, ROOT)

from dieline import exporters as ex  # noqa: E402
from dieline import geometry as g  # noqa: E402

SAMPLES = [
    ("mailer-box", 200, 150, 50, "mm", "inner", "eflute", 3.0),
]


def main():
    os.makedirs(OUT, exist_ok=True)
    for slug, L, W, H, units, mode, board, bleed in SAMPLES:
        doc = g.build_dieline(slug, L, W, H, units=units, mode=mode, board=board, bleed=bleed)
        inner = doc["dims"]["inner"]
        base = "parceldie-%s-%gx%gx%gmm-t%g" % (slug, inner["L"], inner["W"], inner["H"], doc["params"]["t"])
        files = {
            base + ".svg": ex.to_svg(doc),
            base + ".pdf": ex.to_pdf(doc),
            base + ".ai": ex.to_ai(doc),
            base + ".dxf": ex.to_dxf(doc),
            "parceldie-%s-%gx%gx%gmm-PREVIEW-watermarked.png" % (slug, L, W, H): ex.to_preview_png(doc),
        }
        for name, data in files.items():
            with open(os.path.join(OUT, name), "wb") as fh:
                fh.write(data)
        st = doc["stats"]
        lines = [
            "ParcelDie sample export pack — %s (%s)" % (doc["name"], doc["code"]),
            "=" * 64,
            "Design signature : %s" % doc["signature"],
            "Board            : %s (t = %.2f mm)" % (doc["board"]["label"], doc["params"]["t"]),
            "Inside L x W x H : %.1f x %.1f x %.1f mm" % (inner["L"], inner["W"], inner["H"]),
            "Outside          : %.1f x %.1f x %.1f mm" % (doc["dims"]["outer"]["L"], doc["dims"]["outer"]["W"], doc["dims"]["outer"]["H"]),
            "Flat sheet       : %.1f x %.1f mm (cut extent)" % (st["flat_w"], st["flat_h"]),
            "Print page       : %.1f x %.1f mm (margin %.1f mm)" % (doc["sheet"]["page_w"], doc["sheet"]["page_h"], doc["sheet"]["margin"]),
            "Cut line length  : %.1f mm" % st["cut_length"],
            "Crease length    : %.1f mm" % st["fold_length"],
            "Net board area   : %.5f m2 (%.1f sq in)" % (st["net_area_m2"], st["net_area_sqin"]),
            "",
            "Files:",
            "  %s.svg  — true-scale SVG, mm viewBox, <g id=\"cut|fold|bleed|annotations\"> layers" % base,
            "  %s.pdf  — vector PDF page 1 at 1:1 mm (cut #E11D48, fold #2563EB dashed, bleed #10B981 dotted) + page 2 spec sheet" % base,
            "  %s.ai   — Illustrator-compatible PDF (.ai), single 1:1 mm vector page (opens directly in Adobe Illustrator)" % base,
            "  %s.dxf  — AutoCAD R12 ASCII DXF, millimetres ($INSUNITS 4), layers CUT, FOLD, BLEED, ANNOTATIONS" % base,
            "  parceldie-%s-%gx%gx%gmm-PREVIEW-watermarked.png — free watermarked low-res preview (shows structure name + box L x W x H only)" % (slug, L, W, H),
            "",
            "Layers: CUT = solid #E11D48 | FOLD = dashed #2563EB | BLEED = dotted #10B981 (%.1f mm outward) | ANNOTATIONS = #334155" % bleed,
            "",
            "TOLERANCE NOTE: cut a physical white dummy on the production board before ordering dies or a print run.",
            "Flute compression, crease take-up and caliper vary by mill and grain direction. 3D previews are kinematic guides.",
        ]
        with open(os.path.join(OUT, "SPEC.txt"), "w", encoding="utf-8") as fh:
            fh.write("\n".join(lines) + "\n")
        print("wrote", list(files), "to", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
