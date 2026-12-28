#!/usr/bin/env python3
"""Generate the static Open Graph / Twitter card image (1200×630 PNG) for ParcelDie.

Run from products/dieline-mvp:  python3 scripts/make_og_image.py
Output: static/og/parceldie-og.png

Copy and numbers are the verified defaults: the hero example (10 × 8 × 5 in → 7.5 × 5.5 × 3 in,
3 lb → 2 lb billable) is the exact output of dieline.dimweight.calculate_savings(WEDGE_DEFAULT_PAYLOAD)
for the 2026-12-28 audit. No stale prices (no "$7", no "normally").
"""
import os

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "static", "og", "parceldie-og.png")

W, H = 1200, 630
INK = (27, 42, 51)
INK_2 = (44, 58, 68)
PAPER = (246, 242, 233)
KRAFT = (200, 150, 96)
KRAFT_2 = (176, 122, 72)
KRAFT_SOFT = (241, 227, 208)
CUT = (225, 29, 72)
MUTED = (170, 184, 192)

FONT_CANDIDATES = {
    "bold": [
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSansBold.ttf",
    ],
    "regular": [
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
    ],
}


def font(kind, size):
    for p in FONT_CANDIDATES[kind]:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def draw_dieline(d, ox, oy):
    """A small mailer-box dieline: cut outline (red), crease lines (dashed kraft)."""
    bw, bh, fl = 150, 118, 34          # body + flap depth
    x0, y0 = ox, oy
    # faint card behind the drawing
    card = [x0 - 42, y0 - 48, x0 + bw + 42, y0 + bh + fl + 52]
    d.rounded_rectangle(card, radius=22, fill=INK_2, outline=(60, 78, 90), width=2)
    cut = 4
    # body plus four flaps so the outline reads cleanly
    d.rectangle([x0, y0, x0 + bw, y0 + bh], outline=CUT, width=cut)
    d.rectangle([x0, y0 - fl, x0 + bw, y0], outline=CUT, width=cut)
    d.rectangle([x0, y0 + bh, x0 + bw, y0 + bh + fl], outline=CUT, width=cut)
    d.rectangle([x0 - fl, y0, x0, y0 + bh], outline=CUT, width=cut)
    d.rectangle([x0 + bw, y0, x0 + bw + fl, y0 + bh], outline=CUT, width=cut)
    # dashed crease lines on the body edges
    def dashed(a, b):
        (x1, y1), (x2, y2) = a, b
        steps = 8
        for i in range(steps):
            if i % 2 == 0:
                t1, t2 = i / steps, (i + 0.72) / steps
                d.line([(x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1),
                        (x1 + (x2 - x1) * t2, y1 + (y2 - y1) * t2)], fill=KRAFT, width=3)
    dashed((x0, y0), (x0 + bw, y0))
    dashed((x0, y0 + bh), (x0 + bw, y0 + bh))
    dashed((x0, y0), (x0, y0 + bh))
    dashed((x0 + bw, y0), (x0 + bw, y0 + bh))
    # legend inside the card bottom
    fb = font("bold", 17)
    ly = y0 + bh + fl + 16
    lx = x0 - 14
    d.ellipse([lx, ly + 4, lx + 12, ly + 16], fill=CUT)
    d.text((lx + 18, ly), "cut line", font=fb, fill=PAPER)
    d.line([(lx + 98, ly + 10), (lx + 128, ly + 10)], fill=KRAFT, width=4)
    d.text((lx + 136, ly), "fold", font=fb, fill=PAPER)


def main():
    img = Image.new("RGB", (W, H), INK)
    d = ImageDraw.Draw(img)
    # soft top-right glow block
    d.ellipse([820, -240, 1500, 420], fill=(32, 49, 60))

    x = 66
    # brand
    f_brand = font("bold", 54)
    d.text((x, 56), "Parcel", font=f_brand, fill=PAPER)
    w1 = d.textlength("Parcel", font=f_brand)
    d.text((x + w1, 56), "Die", font=f_brand, fill=KRAFT)

    # headline
    f_h1 = font("bold", 46)
    d.text((x, 142), "DIM Weight Calculator &", font=f_h1, fill=PAPER)
    d.text((x, 200), "Box Dieline Generator", font=f_h1, fill=PAPER)

    # sub copy
    f_sub = font("regular", 25)
    d.text((x, 274), "Free · no account · 2026 published carrier divisors", font=f_sub, fill=KRAFT_SOFT)

    # bullet lines
    f_b = font("bold", 23)
    f_r = font("regular", 21)
    bullets = [
        ("Divisors: UPS 139 / 166 · FedEx 139 · USPS 139 · DHL 5,000 cm³/kg · FBA 139", f_r),
        ("Right-sized box, DIM weight and billable weight in one calculation", f_r),
        ("1:1 SVG · PDF · DXF · AI dieline — $5 Launch Event, one-time", f_r),
    ]
    by = 330
    for text, ff in bullets:
        d.rectangle([x, by + 9, x + 10, by + 19], fill=KRAFT)
        d.text((x + 24, by), text, font=ff, fill=PAPER)
        by += 42

    # worked-example card (made-up inputs, verified default numbers)
    d.rounded_rectangle([x, 462, 862, 560], radius=16, fill=KRAFT_SOFT)
    f_eye = font("bold", 16)
    f_ex = font("bold", 25)
    d.text((x + 22, 476), "EXAMPLE · MADE-UP INPUTS · SAME MATH AS THE CALCULATOR", font=f_eye, fill=KRAFT_2)
    d.text((x + 22, 508), "10 × 8 × 5 in → 7.5 × 5.5 × 3 in · 3 lb → 2 lb billable", font=f_ex, fill=INK)

    # footer url
    f_url = font("bold", 24)
    d.text((x, 580), "parceldie.com/dim-weight-calculator", font=f_url, fill=KRAFT)

    # right-side dieline drawing (kept clear of the left text column)
    draw_dieline(d, 958, 248)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    img.save(OUT, "PNG", optimize=True)
    print("wrote", OUT, img.size, os.path.getsize(OUT), "bytes")


if __name__ == "__main__":
    main()
