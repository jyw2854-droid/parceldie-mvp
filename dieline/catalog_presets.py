"""ParcelDie 100-template catalog: real, ready-to-customize packaging presets.

Every entry pins one of the parametric base geometries (dieline.geometry.STRUCTURES) with
realistic industry dimensions (mm), a board, and active structural options (window, handle,
hang tab, thumb notch, tear strip), so each template looks and folds differently.

Each preset has a unique slug that also serves as its SEO URL: /template/<slug>
(the generator page pre-loaded with this exact structure, size, board and options).
"""
from __future__ import annotations

import os

from . import geometry as geo

CATEGORY_LABELS = {c["id"]: c["label"] for c in geo.CATEGORIES}

_RAW = []


def _add(slug, title, structure, category, L, W, H, board, use, **opts):
    _RAW.append({
        "slug": slug, "title": title, "structure": structure, "category": category,
        "L": L, "W": W, "H": H, "board": board, "use": use, "options": opts,
    })


# ---------------------------------------------------------------- E-Commerce Mailers (16)
_add("mailer-classic-200", "Classic Mailer Box 200×150×50mm", "mailer-box", "ecommerce", 200, 150, 50, "eflute",
     "Everyday D2C unboxing box for apparel, candles and accessories.")
_add("mailer-small-150", "Small Subscription Mailer 150×120×40mm", "mailer-box", "ecommerce", 150, 120, 40, "eflute",
     "Compact mailer for beauty samples, phone accessories and monthly drops.")
_add("mailer-medium-250", "Medium Mailer Box 250×200×80mm", "mailer-box", "ecommerce", 250, 200, 80, "eflute",
     "Bestselling e-commerce mailer for shoes, bags and boxed gift sets.")
_add("mailer-window-220", "Mailer Box with Window 220×160×60mm", "mailer-box", "ecommerce", 220, 160, 60, "eflute",
     "Show-off unboxing mailer with a rounded display window on the lid.", window_style="rect", window_size="medium")
_add("mailer-window-circle-250", "Mailer Box w/ Circle Window 250×180×70mm", "mailer-box", "ecommerce", 250, 180, 70, "eflute",
     "Round window mailer that reveals the product before the lid opens.", window_style="circle", window_size="large")
_add("mailer-side-handle-260", "Mailer Box with Side Handles 260×180×90mm", "mailer-box", "ecommerce", 260, 180, 90, "eflute",
     "Pick-up ready mailer with die-cut oval hand holes on both sides.", handle_style="side_oval")
_add("mailer-tear-strip-280", "Zipper Tear-Strip Mailer 280×200×70mm", "mailer-box", "ecommerce", 280, 200, 70, "eflute",
     "Easy-open mailer with a perforated tear strip across the lid.", tear_strip="on")
_add("mailer-thumb-notch-230", "Thumb-Notch Mailer 230×170×60mm", "mailer-box", "ecommerce", 230, 170, 60, "eflute",
     "Finger-notch mailer for quick one-hand opening at the packing bench.", thumb_notch="on", tear_strip="on")
_add("mailer-gift-set-240", "Gift Set Mailer 240×180×55mm", "mailer-box", "ecommerce", 240, 180, 55, "fc350",
     "Rigid folding-carton mailer for curated gift sets and press kits.", window_style="rect", window_size="small")
_add("mailer-candle-170", "Candle Mailer Box 170×120×95mm", "mailer-box", "ecommerce", 170, 120, 95, "eflute",
     "Deep single-jar candle mailer with a finger notch lid.", thumb_notch="on")
_add("mailer-apparel-300", "Apparel Mailer 300×230×45mm", "mailer-box", "ecommerce", 300, 230, 45, "eflute",
     "Flat apparel mailer for folded tees and knitwear, with tear strip.", tear_strip="on")
_add("mailer-bundle-340", "Bundle Mailer w/ Handles & Tear Strip 340×240×100mm", "mailer-box", "ecommerce", 340, 240, 100, "eflute",
     "Extra-deep mailer with side handles, tear strip and thumb notch for heavy bundles.", handle_style="side_oval", tear_strip="on", thumb_notch="on")

# ---------------------------------------------------------------- Food & Bakery (17)
_add("pizza-box-12", "Pizza Box 12\" (305×305×45mm)", "flip-top-box", "food", 305, 305, 45, "eflute",
     "The classic 12-inch FEFCO 0426 pizza box: hinged lid, double self-locking front wall, corner ears.")
_add("pizza-box-14", "Pizza Box 14\" (355×355×45mm)", "flip-top-box", "food", 355, 355, 45, "eflute",
     "14-inch pizza box for family-size pies and flatbreads.")
_add("pizza-white-12", "White Pizza Box 12\" (305×305×45mm)", "flip-top-box", "food", 305, 305, 45, "eflute",
     "White-board 12-inch FEFCO 0426 pizza box with the double self-locking front wall.")
_add("cake-box-window-250", "Cake Box with Window 250×250×120mm", "flip-top-box", "food", 250, 250, 120, "eflute",
     "Tall cake box with a large display window in the hinged lid.", window_style="rect", window_size="large")
_add("pastry-window-box-260", "Pastry Box w/ Window & Handles 260×180×80mm", "flip-top-box", "food", 260, 180, 80, "eflute",
     "Pastry and danish box with oval window and side carry holes.", window_style="oval", window_size="medium", handle_style="side_oval")
_add("donut-box-12", "Donut Box 12-Pack 330×250×70mm", "flip-top-box", "food", 330, 250, 70, "eflute",
     "Wide 12-pack donut box with a full-lid viewing window.", window_style="rect", window_size="large")
_add("cookie-mailer-200", "Cookie Gift Mailer 200×150×60mm", "mailer-box", "food", 200, 150, 60, "eflute",
     "Roll-end cookie mailer with a round window on the lid.", window_style="circle", window_size="medium")
_add("cupcake-2-window", "Cupcake 2-Pack Window Box 120×80×95mm", "tuck-end-carton", "food", 120, 80, 95, "fc350",
     "Two-cupcake carton with a window on the front face.", window_style="rect", window_size="medium")
_add("gable-bakery-180", "Gable Bakery Box 180×100×110mm", "gable-box", "food", 180, 100, 110, "fc350",
     "Bakery carry box with pitched roof and built-in finger handle.")
_add("gable-cupcake-4", "Gable Cupcake Box 4-Pack 160×120×100mm", "gable-box", "food", 160, 120, 100, "fc350",
     "Four-cupcake gable box with a die-cut carry slot.", handle_style="top_slot")
_add("gable-window-160", "Gable Box w/ Window 160×90×100mm", "gable-box", "food", 160, 90, 100, "fc350",
     "Gable carry box with a small front window for pastries.", window_style="rect", window_size="small")
_add("gable-takeaway-220", "Takeaway Meal Gable Box 220×120×130mm", "gable-box", "food", 220, 120, 130, "eflute",
     "Large takeaway gable box in corrugated board for burger or rice meals.", handle_style="top_slot")
_add("burger-clamshell-120", "Burger Clamshell Box 120×110×40mm", "burger-clamshell", "food", 120, 110, 40, "fc350",
     "Classic hinged burger clamshell with a locking front tab — single burger takeout in folding board.")
_add("sandwich-box-140", "Sandwich / Toastie Box 140×110×75mm", "flip-top-box", "food", 140, 110, 75, "fc350",
     "Sandwich and toastie box with a thumb notch on the front wall.", thumb_notch="on")

# ---------------------------------------------------------------- Cosmetics & Wellness (18)
_add("serum-tuck-40", "Serum Tuck Box 40×40×110mm", "tuck-end-carton", "beauty", 40, 40, 110, "fc350",
     "Slim reverse-tuck carton for 30 ml serum bottles.", hang_tab="euro")
_add("perfume-tuck-hang-55", "Perfume Tuck Box w/ Hang Tab 55×40×130mm", "tuck-end-carton", "beauty", 55, 40, 130, "fc350",
     "Perfume carton with a printed euro hang tab and thumb notch.", hang_tab="euro", thumb_notch="on")
_add("lipstick-carton-25", "Lipstick Carton 25×25×80mm", "straight-tuck-end", "beauty", 25, 25, 80, "fc300",
     "Small straight-tuck lipstick carton with a round hang hole.", hang_tab="round")
_add("cream-jar-auto-70", "Cream Jar Auto-Lock Box 70×70×65mm", "auto-lock-bottom", "beauty", 70, 70, 65, "fc350",
     "Crash-lock cream jar carton with a small round window.", window_style="circle", window_size="small")
_add("supplement-auto-90", "Supplement Auto-Lock Box 90×60×130mm", "auto-lock-bottom", "beauty", 90, 60, 130, "fc350",
     "Auto-lock supplement carton with a euro slot for peg display.", hang_tab="euro")
_add("vitamin-snap-75", "Vitamin Snap-Lock Box 75×50×120mm", "snap-lock-bottom", "beauty", 75, 50, 120, "fc350",
     "1-2-3 snap-lock vitamin carton with a window and round hang hole.", window_style="rect", window_size="small", hang_tab="round")
_add("dropper-snap-45", "Dropper Bottle Snap-Lock 45×45×120mm", "snap-lock-bottom", "beauty", 45, 45, 120, "fc350",
     "Dropper bottle carton with a thumb notch top closure.", thumb_notch="on")
_add("soap-sleeve-window-110", "Soap Sleeve Box w/ Window 110×65×30mm", "sleeve-box", "beauty", 110, 65, 30, "fc350",
     "Open-ended soap sleeve with an oval window and thumb notches.", window_style="oval", window_size="large", thumb_notch="on")
_add("soap-kraft-cutout-95", "Soap Kraft Box w/ Cutout 95×60×28mm", "sleeve-box", "beauty", 95, 60, 28, "fc300",
     "Kraft soap sleeve with a round cut-out window.", window_style="circle", window_size="medium")
_add("soap-tuck-100", "Soap Tuck Box 100×65×30mm", "tuck-end-carton", "beauty", 100, 65, 30, "fc350",
     "Glued soap carton with a thumb notch on the top closure.", thumb_notch="on")
_add("candle-auto-85", "Candle Auto-Lock Box 85×85×110mm", "auto-lock-bottom", "beauty", 85, 85, 110, "fc350",
     "Square candle carton with a crash-lock base and front window.", window_style="rect", window_size="medium")
_add("candle-snap-95", "Candle Snap-Lock Box 95×95×125mm", "snap-lock-bottom", "beauty", 95, 95, 125, "fc350",
     "No-glue 1-2-3 bottom candle carton with a thumb notch.", thumb_notch="on")
_add("candle-two-piece-100", "Candle Two-Piece Gift Box 100×100×110mm", "two-piece-box", "beauty", 100, 100, 110, "fc350",
     "Lid-and-base candle box with a round window in the lid.", window_style="circle", window_size="medium")
_add("skincare-straight-65", "Skincare Straight Tuck Box 65×65×150mm", "straight-tuck-end", "beauty", 65, 65, 150, "fc350",
     "Tall skincare carton with a clean back face and a front window.", window_style="rect", window_size="medium")
_add("sheet-mask-box-160", "Sheet Mask Box 160×110×35mm", "flip-top-box", "beauty", 160, 110, 35, "fc350",
     "Flat sheet-mask box with an oval window in the lid.", window_style="oval", window_size="medium")
_add("bath-bomb-drawer-120", "Bath Bomb Drawer Box 120×90×50mm", "drawer-box", "beauty", 120, 90, 50, "fc350",
     "Slide-out drawer box with a window in the sleeve top.", window_style="rect", window_size="medium")

# ---------------------------------------------------------------- Apparel & Retail (12)
_add("shirt-mailer-320", "Shirt Mailer 320×240×45mm", "mailer-box", "apparel", 320, 240, 45, "eflute",
     "Flat corrugated mailer for folded shirts and tees.")
_add("apparel-sleeve-280", "Apparel Sleeve Box 280×200×50mm", "sleeve-box", "apparel", 280, 200, 50, "fc350",
     "Slipcase sleeve that slides over a folded garment tray.", thumb_notch="on")
_add("sock-sleeve-200", "Sock / Underwear Sleeve 200×120×60mm", "sleeve-box", "apparel", 200, 120, 60, "fc350",
     "Two-pair sock sleeve with finger notches on both open ends.", thumb_notch="on")
_add("tee-two-piece-260", "T-Shirt Two-Piece Box 260×200×70mm", "two-piece-box", "apparel", 260, 200, 70, "eflute",
     "Lid-and-base retail box for tees and sweatshirts.", handle_style="side_oval")
_add("hat-two-piece-320", "Hat / Cap Box 320×320×140mm", "two-piece-box", "apparel", 320, 320, 140, "eflute",
     "Wide two-piece box for caps and bucket hats with side handles.", handle_style="side_oval")
_add("scarf-pillow-220", "Scarf Pillow Box 220×110×45mm", "pillow-box", "apparel", 220, 110, 45, "fc350",
     "Curved pillow box for scarves, sarongs and tights.")
_add("tie-pillow-200", "Tie Pillow Box 200×80×35mm", "pillow-box", "apparel", 200, 80, 35, "fc350",
     "Slim pillow box for ties, belts and silk accessories.")
_add("accessory-drawer-180", "Accessory Drawer Box 180×120×40mm", "drawer-box", "apparel", 180, 120, 40, "fc350",
     "Slide drawer box for sunglasses, belts and leather goods.")
_add("jersey-flip-300", "Jersey Flip-Top Box 300×220×60mm", "flip-top-box", "apparel", 300, 220, 60, "eflute",
     "Flip-top box for jerseys and knitwear with a thumb notch.", thumb_notch="on")
_add("lingerie-pillow-250", "Lingerie Pillow Box 250×120×45mm", "pillow-box", "apparel", 250, 120, 45, "fc350",
     "Long pillow box for lingerie and swimwear.")
_add("denim-mailer-350", "Denim Shipping Mailer 350×260×70mm", "mailer-box", "apparel", 350, 260, 70, "eflute",
     "Deep mailer for jeans and jackets with tear strip and side handles.", tear_strip="on", handle_style="side_oval")

# ---------------------------------------------------------------- Gifting & Events (17)
_add("classic-gift-box-180", "Classic Gift Box 180×120×60mm", "two-piece-box", "gift", 180, 120, 60, "fc350",
     "Lid-and-base gift box for candles, soaps and small sets.")
_add("window-gift-box-200", "Window Gift Box 200×150×80mm", "two-piece-box", "gift", 200, 150, 80, "fc350",
     "Telescope gift box with a large round window in the lid.", window_style="circle", window_size="large")
_add("jewelry-drawer-120", "Jewelry Rigid Drawer 120×80×35mm", "drawer-box", "gift", 120, 80, 35, "fc350",
     "Watch and jewelry slide drawer with a snug clear sleeve.")
_add("watch-drawer-150", "Watch Rigid Drawer w/ Window 150×110×45mm", "drawer-box", "gift", 150, 110, 45, "fc350",
     "Watch drawer box with a lid window in the outer sleeve.", window_style="rect", window_size="medium")
_add("wedding-favour-pillow-90", "Wedding Favour Pillow Box 90×50×22mm", "pillow-box", "gift", 90, 50, 22, "fc300",
     "Small pillow favour box for sweets and keepsakes.")
_add("party-favour-hex-100", "Hexagon Party Favour Box 100×87×50mm", "hexagon-box", "gift", 100, 87, 50, "fc350",
     "Six-sided favour box with a lift-off lid.")
_add("hexagon-premium-180", "Hexagon Premium Gift Box 180×156×80mm", "hexagon-box", "gift", 180, 156, 80, "fc350",
     "Hexagon lid-and-base gift box with a round lid window.", window_style="circle", window_size="medium")
_add("octagon-luxury-200", "Octagon Luxury Gift Box 200×185×80mm", "octagon-box", "gift", 200, 185, 80, "fc350",
     "Eight-sided luxury gift box, lid and base from one blank pair.")
_add("octagon-mooncake-220", "Mooncake Octagon Box 220×203×60mm", "octagon-box", "gift", 220, 203, 60, "fc350",
     "Shallow octagon box for mooncakes and confectionery with a small window.", window_style="circle", window_size="small")
_add("gift-suitcase-240", "Gift Suitcase Carry Box 240×160×110mm", "suitcase-box", "gift", 240, 160, 110, "fc350",
     "Flat-top carry box with die-cut hand slot for gift sets.", handle_style="top_slot")
_add("cake-suitcase-window-260", "Celebration Suitcase Box w/ Window 260×200×140mm", "suitcase-box", "gift", 260, 200, 140, "fc350",
     "Deep carry box with window and hand slot for celebration cakes and hampers.", window_style="rect", window_size="medium", handle_style="top_slot")
_add("gift-card-mailer-180", "Gift Card Mailer 180×120×25mm", "mailer-box", "gift", 180, 120, 25, "fc350",
     "Slim roll-end mailer for gift cards and vouchers.", thumb_notch="on")
_add("corporate-gift-260", "Corporate Gift Box w/ Handle 260×180×80mm", "two-piece-box", "gift", 260, 180, 80, "fc350",
     "Lid-and-base brand gift box with side carry ovals.", handle_style="side_oval")
_add("event-kit-box-220", "Event Kit Box w/ Window 220×160×70mm", "mailer-box", "gift", 220, 160, 70, "eflute",
     "Event and welcome kit mailer with a lid window.", window_style="rect", window_size="medium")
_add("ring-drawer-80", "Ring / Earring Drawer Box 80×60×30mm", "drawer-box", "gift", 80, 60, 30, "fc350",
     "Petite drawer box for rings, earrings and studs.")
_add("tea-gift-160", "Tea Collection Gift Box 160×110×90mm", "two-piece-box", "gift", 160, 110, 90, "fc300",
     "Two-piece tea gift box for tins and sachets.", window_style="rect", window_size="medium")

# ---------------------------------------------------------------- Shipping & Heavy-Duty (12)
_add("rsc-small-250", "RSC Shipping Box Small 250×180×120mm", "rsc-shipping-box", "shipping", 250, 180, 120, "bflute",
     "Everyday B-flute outbound carton for small parcels.")
_add("rsc-medium-300", "RSC Shipping Box Medium 300×200×150mm", "rsc-shipping-box", "shipping", 300, 200, 150, "bflute",
     "The standard medium shipping carton for D2C and FBA sends.")
_add("rsc-large-400", "RSC Heavy-Duty Shipping Box 400×300×250mm", "rsc-shipping-box", "shipping", 400, 300, 250, "bflute",
     "Large double-wall-ready carton for bulky goods.")
_add("rsc-xl-600", "RSC Pallet-Size Carton 600×400×400mm", "rsc-shipping-box", "shipping", 600, 400, 400, "cflute",
     "C-flute master carton for pallet building and wholesale shipments.")
_add("rsc-tear-350", "RSC Easy-Open Tear-Strip Box 350×250×200mm", "rsc-shipping-box", "shipping", 350, 250, 200, "bflute",
     "Customer-friendly shipper with a perforated tear strip on the front.", tear_strip="on")
_add("rsc-handles-350", "RSC Shipping Box w/ Handles 350×250×200mm", "rsc-shipping-box", "shipping", 350, 250, 200, "bflute",
     "B-flute shipper with die-cut side carry handles.", handle_style="side_oval")
_add("rsc-window-300", "Retail-Ready Window Shipper 300×200×150mm", "rsc-shipping-box", "shipping", 300, 200, 150, "eflute",
     "E-flute shipper with a front window for shelf-ready retail.", window_style="rect", window_size="large")
_add("rsc-eflute-280", "E-Flute Light Shipper 280×180×60mm", "rsc-shipping-box", "shipping", 280, 180, 60, "eflute",
     "Flat E-flute shipper for e-commerce orders that stay in DIM limits.", tear_strip="on")
_add("hsc-shelf-tray-400", "Half-Slotted Shelf Tray 400×300×150mm", "hsc-box", "shipping", 400, 300, 150, "bflute",
     "Half-slotted carton with top flaps only, for shelf trays and wrap-around packs.")
_add("hsc-wrap-300", "HSC Wrap-Around Carton 300×200×120mm", "hsc-box", "shipping", 300, 200, 120, "bflute",
     "Open-bottom wrap-around carton that closes over a product tray.")
_add("hsc-inner-350", "HSC Inner Carton 350×250×100mm", "hsc-box", "shipping", 350, 250, 100, "eflute",
     "E-flute inner carton with top flaps only, nested inside a master shipper.")

# ---------------------------------------------------------------- Display & Counter (12)
_add("counter-tray-200", "Counter Display Tray 200×150×90mm", "display-tray", "display", 200, 150, 90, "eflute",
     "Sloped-open counter tray with a tall back wall and low front lip.")
_add("counter-tray-wide-300", "Wide Counter Display Tray 300×200×120mm", "display-tray", "display", 300, 200, 120, "eflute",
     "Wide E-flute display tray for counter bundles and multipacks.")
_add("counter-tray-low-250", "Low-Profile Display Tray 250×200×60mm", "display-tray", "display", 250, 200, 60, "eflute",
     "Low-front display tray for sachets, coffee capsules and cosmetics.")
_add("counter-tray-handle-300", "Display Tray w/ Carry Handles 300×200×120mm", "display-tray", "display", 300, 200, 120, "eflute",
     "Counter tray with oval side handles for market stalls and trade shows.", handle_style="side_oval")
_add("counter-tray-cosmetics-220", "Cosmetics Counter Tray 220×120×70mm", "display-tray", "display", 220, 120, 70, "eflute",
     "Slim counter tray for lip products and serums with a thumb notch.", thumb_notch="on")
_add("counter-tray-bakery-250", "Bakery Display Tray 250×200×60mm", "display-tray", "display", 250, 200, 60, "fc350",
     "Folding-board bakery tray for pastries and cookies on the counter.")
_add("counter-tray-sachet-180", "Sachet Counter Tray 180×120×60mm", "display-tray", "display", 180, 120, 60, "eflute",
     "Sachet-sized counter tray with carry handles.", handle_style="side_oval")
_add("peg-window-carton-90", "Pegboard Window Box 90×60×150mm", "straight-tuck-end", "display", 90, 60, 150, "fc350",
     "Retail pegboard carton with window and euro hang slot.", window_style="rect", window_size="medium", hang_tab="euro")
_add("peg-carton-80", "Retail Peg Display Carton 80×50×140mm", "tuck-end-carton", "display", 80, 50, 140, "fc350",
     "Tall peg carton with a euro slot and thumb notch top.", hang_tab="euro", thumb_notch="on")
_add("counter-window-auto-110", "Counter Window Carton 110×80×140mm", "auto-lock-bottom", "display", 110, 80, 140, "fc350",
     "Crash-lock counter carton with a large window and round hang hole.", window_style="rect", window_size="large", hang_tab="round")
_add("shelf-flip-display-280", "Shelf-Ready Flip-Top Display 280×220×100mm", "flip-top-box", "display", 280, 220, 100, "eflute",
     "Flip-top shelf display with a large lid window.", window_style="rect", window_size="large")

# ---------------------------------------------------------------- v2 Top-24 missing structures (9 new)
# One representative template for every Top-24 best seller that had 0 templates (v2 Phase 1).
_add("magnetic-gift-200", "Magnetic Gift Book Box 200×150×45mm", "magnetic-book-box", "gift", 200, 150, 45, "fc350",
     "Book-style flip-top gift box with magnetic front flap for luxury retail and corporate gifting.")
_add("pdq-counter-160", "PDQ Counter Display 160×120×220mm", "pdq-display", "display", 160, 120, 220, "eflute",
     "Shelf-ready PDQ counter display with printed header for POS multipacks and impulse buys.")
_add("paper-bag-kraft-220", "Kraft Paper Shopping Bag 220×100×300mm", "paper-bag", "apparel", 220, 100, 300, "fc350",
     "Gusseted kraft retail shopping bag with die-cut carry handles for boutiques and pop-ups.")
_add("cake-carrier-250", "Tall Cake Carrier Box w/ Handle 250×250×150mm", "cake-carrier-tall", "food", 250, 250, 150, "eflute",
     "Two-piece bakery cake box: lift-off hood with a top carry handle and a separate cake tray.")
_add("cookie-window-110", "Cookie Window Carton 110×80×60mm", "cookie-window-carton", "food", 110, 80, 60, "fc350",
     "Tuck-end bakery carton with a clear display window for cookies and pastries.")
_add("rsc-full-overlap-400", "Full-Overlap RSC Shipping Box 400×300×250mm", "full-overlap-rsc", "shipping", 400, 300, 250, "bflute",
     "FEFCO 0203 full-overlap shipper for heavy goods with full top and bottom flap coverage.")
_add("rigid-mailer-a4", "Rigid Document Mailer A4 320×240×45mm", "rigid-envelope", "ecommerce", 320, 240, 45, "eflute",
     "Flat rigid document mailer with peel-seal flap for certificates, apparel and print.")
_add("euro-hang-60", "Euro Hang Box 60×40×120mm", "euro-hang-box", "display", 60, 40, 120, "fc350",
     "Pegboard euro-slot hanging carton for cosmetics, accessories and small retail items.")
_add("stand-up-pouch-150", "Stand-Up Pouch 150×40×220mm", "stand-up-pouch", "food", 150, 40, 220, "fc350",
     "Doyen stand-up pouch with bottom gusset for coffee, snacks and supplements.")

# ---------------------------------------------------------------- popularity ordering (v2 Phase 1)
# First 24 = one representative template per Top-24 best seller, in TOP24 order.
_TOP24_PRESET = {
    "mailer-box": "mailer-classic-200",
    "tuck-end-carton": "serum-tuck-40",
    "rsc-shipping-box": "rsc-medium-300",
    "straight-tuck-end": "skincare-straight-65",
    "auto-lock-bottom": "supplement-auto-90",
    "snap-lock-bottom": "vitamin-snap-75",
    "flip-top-box": "pizza-box-12",
    "gable-box": "gable-bakery-180",
    "two-piece-box": "classic-gift-box-180",
    "magnetic-book-box": "magnetic-gift-200",
    "drawer-box": "jewelry-drawer-120",
    "sleeve-box": "soap-sleeve-window-110",
    "display-tray": "counter-tray-200",
    "pdq-display": "pdq-counter-160",
    "paper-bag": "paper-bag-kraft-220",
    "burger-clamshell": "burger-clamshell-120",
    "pillow-box": "scarf-pillow-220",
    "cake-carrier-tall": "cake-carrier-250",
    "cookie-window-carton": "cookie-window-110",
    "full-overlap-rsc": "rsc-full-overlap-400",
    "hsc-box": "hsc-shelf-tray-400",
    "rigid-envelope": "rigid-mailer-a4",
    "euro-hang-box": "euro-hang-60",
    "stand-up-pouch": "stand-up-pouch-150",
}


def _round_robin(rest):
    """Interleave the remaining templates by structure so no structure repeats 3+ times in a row."""
    buckets = {}
    for p in rest:
        buckets.setdefault(p["structure"], []).append(p)
    out = []
    last = None
    run = 0
    while any(buckets.values()):
        cands = [s for s, v in buckets.items() if v and not (s == last and run >= 2)]
        if not cands:  # allow a single repeat pair
            cands = [s for s, v in buckets.items() if v]
        # pick the deepest bucket first (ties keep registry order)
        pick = max(cands, key=lambda s: (len(buckets[s]),))
        out.append(buckets[pick].pop(0))
        if pick == last:
            run += 1
        else:
            last, run = pick, 1
    return out


def _popular_order(presets):
    by_slug = {p["slug"]: p for p in presets}
    top = [by_slug[s] for s in _TOP24_PRESET.values() if s in by_slug]
    used = {p["slug"] for p in top}
    rest = [p for p in presets if p["slug"] not in used]
    return top + _round_robin(rest)



def _normalise(raw):
    """Fill defaults and drop option values the structure does not support."""
    spec = geo.structure_options(raw["structure"])
    opts = geo.default_options(raw["structure"])
    for k, v in (raw.get("options") or {}).items():
        if k in spec and v in spec[k]["values"]:
            opts[k] = v
    feats = []
    if opts["window_style"] != "none":
        feats.append("window")
    if opts["handle_style"] != "none":
        feats.append("handle")
    if opts["hang_tab"] != "none":
        feats.append("hang tab")
    if opts["thumb_notch"] == "on":
        feats.append("thumb notch")
    if opts["tear_strip"] == "on":
        feats.append("tear strip")
    meta = geo.STRUCTURES[raw["structure"]]
    out = dict(raw)
    out["options"] = opts
    out["features"] = feats
    out["board_label"] = geo.BOARD_BY_KEY[raw["board"]]["short"]
    out["code"] = meta["code"]
    out["structure_name"] = meta["name"]
    out["category_label"] = CATEGORY_LABELS.get(raw["category"], raw["category"])
    out["href"] = "/template/%s" % raw["slug"]
    out["thumb"] = "/thumb/p/%s.svg" % raw["slug"]
    out["thumb2d"] = "/thumb2d/p/%s.svg" % raw["slug"]
    out["thumb3d"] = "/thumb3d/p/%s.svg" % raw["slug"]
    _pbr = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "static", "thumbs_pbr", "p", raw["slug"] + ".webp")
    out["thumb_pbr"] = ("/static/thumbs_pbr/p/%s.webp" % raw["slug"]) if os.path.exists(_pbr) else None
    out["search"] = " ".join([
        raw["title"], raw["slug"].replace("-", " "), meta["name"], meta["code"],
        raw["category"], out["category_label"], raw["use"], " ".join(feats),
        "%d x %d x %d mm" % (raw["L"], raw["W"], raw["H"]), out["board_label"],
    ]).lower()
    return out


PRESETS = _popular_order([_normalise(r) for r in _RAW])
PRESET_BY_SLUG = {p["slug"]: p for p in PRESETS}
assert len(PRESETS) == 100, "catalog must hold exactly 100 templates (got %d)" % len(PRESETS)
assert len(PRESET_BY_SLUG) == 100, "duplicate preset slug in catalog"
# first 24 templates = Top-24 best-selling structures, one each, in popularity order
assert [p["structure"] for p in PRESETS[:24]] == list(_TOP24_PRESET.keys()), "first 24 templates must follow Top-24 order"


def get_preset(slug):
    return PRESET_BY_SLUG.get(slug)


def presets_by_category(cat):
    if not cat or cat == "all":
        return list(PRESETS)
    return [p for p in PRESETS if p["category"] == cat]


def category_counts():
    out = {"all": len(PRESETS)}
    for c in geo.CATEGORIES:
        if c["id"] != "all":
            out[c["id"]] = sum(1 for p in PRESETS if p["category"] == c["id"])
    return out


def build_preset_doc(preset, bleed=3.0, units="mm", mode="inner"):
    """Build the dieline document for a catalog preset."""
    return geo.build_dieline(preset["structure"], preset["L"], preset["W"], preset["H"], units=units, mode=mode,
                             board=preset["board"], bleed=bleed, options=preset["options"])


def query_for(preset):
    """Query-string parameters that open the generator pre-loaded with this preset."""
    q = ["L=%g" % preset["L"], "W=%g" % preset["W"], "H=%g" % preset["H"], "units=mm", "mode=inner",
         "board=%s" % preset["board"], "bleed=3"]
    for k in ("handle_style", "window_style", "window_size", "thumb_notch", "hang_tab", "tear_strip"):
        q.append("%s=%s" % (k, preset["options"][k]))
    return "&".join(q)
