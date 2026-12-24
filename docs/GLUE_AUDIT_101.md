# ParcelDie — 101-structure glue / assembly-seam audit (2026-12-24)

Goal: every one of the 101 structures is genuinely print-shop ready — either it carries explicit
adhesive faces (`is_glue: True`) rendered as a crisp amber 45° **GLUE hatch + `GLUE` marker** on
2D / SVG / PDF / AI / DXF (non-cutting annotation layer) and the free preview PNG (hatch + `GLUE`
only, no extra dimensions), or it is explicitly documented as glue-free by design.

## Summary

| Metric | Count |
|---|---:|
| Total structures | 101 |
| Previously had explicit GLUE face(s) → now flagged `is_glue` + hatched/labelled | 41 |
| Newly given real glue tabs / seams | 35 |
| **Total `glued`** | **76** |
| `interlock` (tuck flaps, lock tabs, magnets — glue-free) | 14 |
| `heat_seal` (pouch / gable-top carton) | 2 |
| `fold_only` (open tray / easel / folder / wedge) | 9 |

### Visual guide (all glued structures)
- **2D generator (SVG)**: `data-layer="glueArea"` — 45° amber `<pattern id="glueHatch2d">` fill, dashed amber outline, `GLUE` marker text, bottom-margin legend.
- **Paid SVG**: `<g id="glue-area" data-layer="GLUE_AREA">` filled with `<pattern id="glueHatch">` + `glue-legend` text. Never in the `cut` group.
- **Paid PDF / AI**: soft amber fill + clipped 45° hatch lines (RGB .851 .604 .306) + dashed outline + legend text; spec sheet lists `Handle mount` when 2-hole lock is chosen.
- **DXF**: dedicated non-cutting `GLUE` layer (color 30, dashed) with hatch + outline segments + `GLUE` TEXT on `ANNOTATIONS`; `CUT` layer untouched.
- **Free preview PNG**: faint amber fill + 45° hatch + tiny `GLUE` text only — title stays `L × W × H` with **no numeric dimensions added**.
- **3D model**: glue faces carry `is_glue` metadata; folding stays clean (zero coplanar overlap / floor poke verified by the full structure matrix test).

### What was added where
- **Tray family corner glue tabs** (chamfered tabs on side walls folding 90° inside back/front walls, nudge one layer gap): `_open_tray` → `phone-box-telescope`, `shoulder-neck-box`, `steep-collar-jar-box`, `cube-gift-box`, `gift-set-duo-tray`, `watch-pillow-box` (plinth); `_tray_walls` → `bottle-carrier-4`, `bottle-carrier-6`; `_base_walls` → `watch-pillow-box`, `double-lid-mailer`, `cake-carrier-tall`, `bento-lunch-box`, `shoe-box-hinged`, `pallet-tray-collar`, `shipping-divider-box` (RSC-style body seam); plus `cupcake-carrier-4`, `eyeglasses-case-box`, `frame-window-box`, `petal-top-box`, `treasure-chest-box`, `magazine-file-holder`, `bin-divider-tote`, `tier-step-display`, `pdq-display`.
- **Existing TAB faces promoted to `GLUE TAB` + `is_glue`**: `two-piece-box`, `display-tray`, `flip-top-box`, `hexagon-box`, `octagon-box`, `pentagon-box`, `octabin-bin` (ngon side glue tabs fold onto the next wall).
- **Hull-corner glue tabs** (computed turning angle + nudge): `heart-box`, `garment-flat-box`.
- **Sloped / wedge glue seams**: `cake-slice-box` (2 side-wall top tabs bonding under the lid), `sandwich-wedge` (front-panel bottom glue tab to the base), `wine-neck-carrier` (corner tabs + roof glue tab inside the front wall).
- **No glue needed (kept clean)**: tuck / lock / magnet closures (`mailer-box`, `burger-clamshell`, `donut-flat-box`, `egg-carton-6`, `vinyl-lp-mailer`, `book-fold-mailer`, `magnetic-book-box`, `angled-tuck-box`, `tear-away-display-box`, `bowtie-mailer`, `corner-crush-mailer`, `business-card-box`, `envelope-clasp-mailer`, `long-carry-mailer`), heat-sealed flexible/gable packs (`stand-up-pouch`, `juice-tetra-gable`), and fold-only trays / easels / sleeves (`fries-scoop`, `pyramid-box`, `hang-card-blister`, `hotdog-tray`, `header-bag-card`, `folder-pocket-a4`, `counter-easel-stand`, `pizza-slice-tray`, `ice-cream-cone-holder`).

## Full table (before → after)

| Structure | Name | Before glue faces | After `is_glue` faces | Type | Reason / change |
|---|---|---:|---:|---|---|
| `mailer-box` | Mailer Box | 0 (glue-free) | 0 | interlock | Roll-end folding mailer: corner ears and lid ears lock inside the rolled side walls; no adhesive seam. |
| `rsc-shipping-box` | RSC Shipping Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `tuck-end-carton` | Reverse Tuck End Carton | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `straight-tuck-end` | Straight Tuck End Carton | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `sleeve-box` | Sleeve / Slipcase Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `two-piece-box` | Two-Piece Lid & Base Box | 0 (missing) | 8 | glued | added tray-style corner glue tabs on lid & base (8) (GLUE TAB, is_glue=True) |
| `auto-lock-bottom` | Auto-Lock Bottom Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `snap-lock-bottom` | Snap-Lock / 1-2-3 Bottom Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `pillow-box` | Pillow Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `gable-box` | Gable Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `display-tray` | Open-Top Display Tray | 0 (missing) | 4 | glued | added 4 corner glue tabs on the side walls bond to back/front (GLUE TAB, is_glue=True) |
| `hexagon-box` | Hexagon Gift Box | 0 (missing) | 12 | glued | added 12 side glue tabs (6 base + 6 lid) fold onto the next wall's inner face (GLUE TAB, is_glue=True) |
| `flip-top-box` | Flip-Top Bakery / Pizza Box | 0 (missing) | 4 | glued | added 4 corner glue tabs on the side walls (GLUE TAB, is_glue=True) |
| `drawer-box` | Drawer / Matchbox Box | 1 | 5 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `octagon-box` | Octagon Gift Box | 0 (missing) | 16 | glued | added 16 side glue tabs (8 base + 8 lid) (GLUE TAB, is_glue=True) |
| `hsc-box` | Half-Slotted Carton (HSC) | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `suitcase-box` | Suitcase Carry Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `burger-clamshell` | Burger Clamshell | 0 (glue-free) | 0 | interlock | One-piece clamshell with a front lock tab; folds and locks without glue. |
| `fries-scoop` | French Fry Scoop | 0 (glue-free) | 0 | fold_only | Open scoop tray: side walls and front lip fold up as a friction-fit serving tray. |
| `cup-sleeve` | Takeaway Cup Sleeve | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `noodle-takeout` | Noodle Takeout Pail | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `cake-slice-box` | Cake Slice Wedge Box | 0 (missing) | 2 | glued | added 2 glue tabs along the slanted side walls' top edges bond under the lid (GLUE TAB, is_glue=True) |
| `bottle-carrier-4` | 4-Pack Bottle Carrier | 0 (missing) | 4 | glued | added 4 corner glue tabs on the tray walls (GLUE TAB, is_glue=True) |
| `bottle-carrier-6` | 6-Pack Bottle Carrier | 0 (missing) | 4 | glued | added 4 corner glue tabs on the tray walls (GLUE TAB, is_glue=True) |
| `paper-bag` | Gusseted Paper Bag | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `tote-box` | Carry Tote Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `pyramid-box` | Pyramid Favour Box | 0 (glue-free) | 0 | fold_only | Four triangular walls meet at the apex (tape/insert closure); no orthogonal glue seam. |
| `stand-up-pouch` | Stand-Up Pouch | 0 (glue-free) | 0 | heat_seal | Flexible stand-up pouch: top/bottom seals are heat-sealed, not glued board tabs. |
| `rigid-envelope` | Rigid Document Mailer | 2 | 2 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `vinyl-lp-mailer` | Vinyl LP Mailer | 0 (glue-free) | 0 | interlock | Tuck-front mailer with bumper wings that lock outside the side walls. |
| `cd-sleeve` | CD Pocket Sleeve | 2 | 2 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `book-fold-mailer` | Book-Fold Cross Mailer | 0 (glue-free) | 0 | interlock | Four top flaps fold in and interlock over the book; no glue seam. |
| `triangular-mailer` | Triangular Poster Tube Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `magnetic-book-box` | Magnetic Book Box | 0 (glue-free) | 0 | interlock | Magnetic flap closure folds over the front wall and holds with magnets, not glue. |
| `shoulder-neck-box` | Shoulder Neck Rigid Box | 0 (missing) | 12 | glued | added 12 corner glue tabs across base, collar and lid trays (GLUE TAB, is_glue=True) |
| `heart-box` | Heart Gift Box | 0 (missing) | 18 | glued | added hull-corner glue tabs (base + lid) bond adjacent angled walls (GLUE TAB, is_glue=True) |
| `pentagon-box` | Pentagon Gift Box | 0 (missing) | 10 | glued | added 10 side glue tabs (5 base + 5 lid) (GLUE TAB, is_glue=True) |
| `cone-box` | Cone Treat Wrap | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `pdq-display` | PDQ Counter Display | 0 (missing) | 4 | glued | added 4 corner glue tabs bond side walls to back wall / front lip (GLUE TAB, is_glue=True) |
| `hang-card-blister` | Hang Card Blister Pack | 0 (glue-free) | 0 | fold_only | Folded hang card with fold-over flap for a blister; no adhesive tab. |
| `five-panel-folder` | Five-Panel Folder | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `full-overlap-rsc` | Full-Overlap RSC | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `octabin-bin` | Octagonal Bulk Bin | 0 (missing) | 8 | glued | added 8 side glue tabs fold onto the next wall (GLUE TAB, is_glue=True) |
| `dispenser-box` | Gravity Dispenser Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `hex-tube-tall` | Tall Hex Gift Tube | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `macaron-sleeve-tray` | Macaron Sleeve Tray | 1 | 5 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `cupcake-carrier-4` | 4-Cupcake Dome Carrier | 0 (missing) | 4 | glued | added 4 corner glue tabs on the base walls (GLUE TAB, is_glue=True) |
| `donut-flat-box` | Donut Flat Bakery Box | 0 (glue-free) | 0 | interlock | Split front tuck flaps lock into the windowed lid; no glue seam. |
| `popcorn-box` | Scalloped Popcorn Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `sushi-boat-tray` | Sushi Boat Tray | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `hotdog-tray` | Hotdog Scoop Tray | 0 (glue-free) | 0 | fold_only | Open serving tray with long back/front walls and end lips; no glue seam. |
| `sandwich-wedge` | Sandwich Wedge Box | 0 (missing) | 1 | glued | added 1 glue tab along the sloped front's bottom edge bonds to the base (GLUE TAB, is_glue=True) |
| `egg-carton-6` | 6-Cup Egg Carrier | 0 (glue-free) | 0 | interlock | Flat cup deck with front lock tuck and side lock ears; no glue seam. |
| `wine-neck-carrier` | Wine Bottle Carrier | 0 (missing) | 5 | glued | added 4 corner glue tabs + 1 roof glue tab inside the front wall (GLUE TAB, is_glue=True) |
| `beer-can-wrap-4` | 4-Can Wrap Sleeve | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `round-cylinder-tube` | Round Paper Tube | 2 | 2 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `oval-tube-box` | Oval Gift Tube | 2 | 2 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `coffee-bag-gusset` | Gusseted Coffee Bag | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `angled-tuck-box` | Diagonal Lid Tuck Box | 0 (glue-free) | 0 | interlock | Diagonal lid with tuck flap locks into the low side wall; no glue seam. |
| `steep-collar-jar-box` | Double-Wall Jar Carton | 0 (missing) | 8 | glued | added 8 corner glue tabs across outer base & inner collar trays (GLUE TAB, is_glue=True) |
| `header-bag-card` | Saddle Header Card | 0 (glue-free) | 0 | fold_only | Saddle-fold header card holds a bag; one fold, intentionally glue-free. |
| `euro-hang-box` | Euro Hang Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `tear-away-display-box` | Tear-Away Shelf Display | 0 (glue-free) | 0 | interlock | Perforated tear-away front with tuck lid; no glue seam. |
| `trapezoid-cosmetic-box` | Trapezoid Skincare Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `garment-flat-box` | Rounded Shirt Box | 0 (missing) | 24 | glued | added hull-corner glue tabs on base & lid walls (GLUE TAB, is_glue=True) |
| `bowtie-mailer` | Bow-Tie Favour Box | 0 (glue-free) | 0 | interlock | Tuck lid with decorative bow ears that fold down over the side walls. |
| `petal-top-box` | Petal-Top Flower Box | 0 (missing) | 4 | glued | added 4 corner glue tabs on the box walls (under the interlocking petals) (GLUE TAB, is_glue=True) |
| `treasure-chest-box` | Treasure Chest Box | 0 (missing) | 4 | glued | added 4 corner glue tabs on the base walls (GLUE TAB, is_glue=True) |
| `star-box` | Star Gift Box | 2 | 2 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `lantern-gable-box` | Hex Lantern Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `corner-crush-mailer` | Corner-Crush Mailer | 0 (glue-free) | 0 | interlock | Tuck lid with crush-proof corner bumpers; no glue seam. |
| `folder-pocket-a4` | Presentation Folder + Pocket | 0 (glue-free) | 0 | fold_only | Presentation folder with diagonal pocket and lip; folded panels only. |
| `magazine-file-holder` | Magazine File Holder | 0 (missing) | 4 | glued | added 4 corner glue tabs on the sloped side walls (GLUE TAB, is_glue=True) |
| `counter-easel-stand` | Counter Easel Stand | 0 (glue-free) | 0 | fold_only | Counter easel: display board folds up from the foot and the rear leg props it; no glue seam. |
| `bin-divider-tote` | Parts Bin Divider Tote | 0 (missing) | 4 | glued | added 4 corner glue tabs on the sloped side walls (GLUE TAB, is_glue=True) |
| `phone-box-telescope` | Phone Box Telescope | 0 (missing) | 12 | glued | added 12 corner glue tabs across body, cradle and lid trays (GLUE TAB, is_glue=True) |
| `watch-pillow-box` | Watch Pillow Box | 0 (missing) | 8 | glued | added 4 corner glue tabs on the main walls + 4 on the inner plinth tray (GLUE TAB, is_glue=True) |
| `eyeglasses-case-box` | Eyeglasses Case Box | 0 (missing) | 4 | glued | added 4 corner glue tabs on the box walls (GLUE TAB, is_glue=True) |
| `double-lid-mailer` | Double-Lid Mailer | 0 (missing) | 4 | glued | added 4 corner glue tabs on the box walls (GLUE TAB, is_glue=True) |
| `cube-gift-box` | Cube Gift Box | 0 (missing) | 8 | glued | added 8 corner glue tabs across base & lid trays (GLUE TAB, is_glue=True) |
| `frame-window-box` | Frame Window Box | 0 (missing) | 4 | glued | added 4 corner glue tabs on the box walls (GLUE TAB, is_glue=True) |
| `cake-carrier-tall` | Tall Cake Carrier | 0 (missing) | 4 | glued | added 4 corner glue tabs on the box walls (GLUE TAB, is_glue=True) |
| `bento-lunch-box` | Bento Lunch Box | 0 (missing) | 4 | glued | added 4 corner glue tabs on the box walls (GLUE TAB, is_glue=True) |
| `pizza-slice-tray` | Pizza Slice Tray | 0 (glue-free) | 0 | fold_only | Open wedge tray with tapered side rims; rims butt at the tip, no glue tab. |
| `cookie-window-carton` | Cookie Window Carton | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `ice-cream-cone-holder` | Ice Cream Cone Holder | 0 (glue-free) | 0 | fold_only | Carrier sheet with folding back wall and front lip; no glue seam. |
| `juice-tetra-gable` | Gable-Top Juice Carton | 0 (glue-free) | 0 | heat_seal | Gable-top carton: ridge is heat-sealed along the seal fin; aseptic carton seam, not glue. |
| `dropper-serum-box` | Dropper Serum Box | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `lipstick-slim-carton` | Lipstick Slim Carton | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `soap-band-belly` | Soap Belly Band | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `blister-pharma-carton` | Blister Pharma Carton | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `gift-set-duo-tray` | Gift Set Duo Tray | 0 (missing) | 8 | glued | added 8 corner glue tabs across tray & lid (GLUE TAB, is_glue=True) |
| `shoe-box-hinged` | Hinged Shoe Box | 0 (missing) | 4 | glued | added 4 corner glue tabs on the box walls (GLUE TAB, is_glue=True) |
| `tie-belt-sleeve` | Tie & Belt Sleeve | 1 | 5 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `business-card-box` | Business Card Box | 0 (glue-free) | 0 | interlock | Scoop-front box with tuck lid; no glue seam. |
| `envelope-clasp-mailer` | Clasp Envelope Mailer | 0 (glue-free) | 0 | interlock | Side/bottom flaps fold over the back panel and close with a pointed tuck clasp. |
| `pallet-tray-collar` | Pallet Tray Collar | 0 (missing) | 4 | glued | added 4 corner glue tabs on the collar walls (GLUE TAB, is_glue=True) |
| `shipping-divider-box` | Shipping Box + Partition | 0 (missing) | 4 | glued | added 4 corner glue tabs (RSC-style body seam) on the base walls (GLUE TAB, is_glue=True) |
| `tier-step-display` | 2-Tier Step Display | 0 (missing) | 4 | glued | added 4 corner glue tabs on the stepped side walls (GLUE TAB, is_glue=True) |
| `hang-tab-sleeve` | Hang-Tab Sleeve | 1 | 1 | glued | existing GLUE/SEAM face(s) flagged is_glue=True + 45° GLUE hatch & marker |
| `long-carry-mailer` | Long Carry Mailer | 0 (glue-free) | 0 | interlock | 5-panel carry box: top tuck tab + hidden lock tab fold closed; no glue seam. |

## Tests
- `tests/test_glue_audit.py` — registry completeness (101/101), classification ↔ built `is_glue` faces match, hatch non-empty on every glue polygon, SVG/PDF/AI/DXF/PNG glue guides, free PNG no numeric dimensions, and `handle_mount=dual_lock` (2 symmetric lock holes per handle face on CUT layer, clamped inside panel, 3D anchor span).
- Full unit suite and Playwright E2E suites must remain green (0 failed).
