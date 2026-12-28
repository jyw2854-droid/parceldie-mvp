# ParcelDie — packaging dieline generator + 3D fold preview + DIM weight optimizer

**Brand:** **ParcelDie** · *"Fit the parcel. Get the die."* — tagline: *"Right-sized boxes, folded in your browser, owned for $5 once (Launch Event — normally $7)."*
A standalone, **no-subscription** global SaaS MVP for e-commerce sellers (Shopify / Etsy / Amazon FBA) and small brands:
a free DIM-weight & box-size optimizer (SEO magnet) → parametric 2D dieline preview + interactive 3D fold preview (no login) → **one-time $5 Launch Event (normally $7, through Jan 24, 2027)** print-ready SVG + vector PDF + DXF + AI (Illustrator-compatible PDF, .ai) export with commercial-use rights.

> Folder isolation: everything lives in `products/dieline-mvp/`. Nothing here touches RantBrief (`products/reviewradar-mvp/`), the extension, existing scheduled actions, GitHub repos, Render services or Paddle live products.

---

## 1. Brand name — collision check notes

Candidates checked with web search against packaging / dieline SaaS products:

| Candidate | Finding |
|---|---|
| FoldPass | collides — `foldpass.app` and an existing "Foldpass" app |
| BoxDie | collides with BoxDiegen |
| DielinePass | collides with DielinePro |
| CutFold | collides with "Cutfold Pack" / CutFold Direct |
| DimToDie | dropped: "die" reads as "death" to English speakers |
| ParcelDie / FlatBoxPass | no direct packaging-SaaS collision found |
| **ParcelDie** ✅ | **chosen** — describes the two halves of the product (parcel + dieline), short, memorable |

**Domain / trademark were NOT purchased or verified** (no spending was allowed). Before going live, do a formal USPTO/EUIPO search and pick a domain (`parceldie.com` or a country/alternate TLD) — the brand string lives in one place (`APP_NAME` in `app.py`) plus templates.

---

## 2. Verified 2026 carrier DIM divisors (checked via web search, Dec 2026)

| Carrier mode | Imperial | Metric | Rounding | Applied when | Source |
|---|---|---|---|---|---|
| UPS Daily Rates | 139 in³/lb | 5,000 cm³/kg | each side rounded **up** to next inch; DIM up to next whole lb | all packages | UPS 2026 Rate & Service Guide — Daily; [ups.com package dimensions & weight](https://www.ups.com/us/en/support/shipping-support/shipping-costs-rates/shipping-dimensions-weight.page) |
| UPS Retail Rates | 166 in³/lb | 6,000 cm³/kg | same | retail / counter (domestic) | UPS 2026 Rate & Service Guide — Retail |
| FedEx (US, PR, intl) | 139 in³/lb | 5,000 cm³/kg | each side up; DIM up to next lb | all customer-packaged shipments | [FedEx — what is dimensional weight](https://www.fedex.com/en-us/shipping/packaging/what-is-dimensional-weight.html); FedEx Service Guide 2026 |
| USPS Priority Mail / Express / Ground Advantage / Parcel Select | 139 in³/lb (since **12 Jul 2026**) | — | sides up to next inch; result up to next lb | **only above 1,728 in³ (1 ft³)** | [USPS DMM 123](https://pe.usps.com/text/dmm300/123.htm) (7-12-26 revision), DMM 223.1.4, Postal Bulletin 22705 |
| DHL Express | 139 in³/lb | 5,000 cm³/kg | **no** dimension rounding; billable in 0.5 kg steps | international express | [DHL — weight & dimensions](https://www.dhl.com/discover/en-gb/ship-with-dhl/products-and-services/weight-and-dimensions) |
| Amazon FBA (US fee basis) | 139 in³/lb | 5,000 cm³/kg | size tiers + 139 | small standard → **unit weight only** (≤ 15×12×0.75 in, ≤ 16 oz); large standard ≤ 18×14×8 in, ≤ 20 lb → greater of unit/DIM; bulky/oversize → width & height count **≥ 2 in** | Amazon Seller Central — Product size tiers / Dimensional weight (US tiers effective 15 Jan 2026) |
| USPS Priority Mail Cubic (indicator) | volume tier | — | sides rounded **down** to ¼ in | ≤ 0.5 ft³, ≤ 20 lb, longest side ≤ 22 in (commercial) | DMM 223.1.3 (7-12-26) |

Assumptions the UI states plainly: **list-rate formulas** (negotiated contracts, retail vs daily, economy/regional services and actual carrier scans can differ); jumps over 1 ft³ / tier boundaries are labelled as estimates; a public disclaimer is rendered under every result.

> Note: from 15 Jan 2027 Amazon splits bulky tiers into four and replaces extra-large tiers with six oversize tiers — re-check the tier table then.

---

## 3. Product surface

**100 genuinely distinct parametric base structures — the complete 100-structure collection** (all real parametric geometry from exact L × W × H + board thickness `t`, all with 2D dieline + 3D preview + SVG/PDF/DXF + unit tests) and a **100-template ready-size catalog** (`dieline/catalog_presets.py`, `/dielines?view=templates`, SEO pages `/template/<slug>`):

> **2026-12-24 update 5 — "2D + 3D" / "3D Grid" gallery view toggle + crisp 3D-only thumbnails**
> * `/dielines` (and `?view=templates`) now has a segmented toggle in the toolbar **right beside the search bar**: **2D + 3D** (default, unchanged) and **3D Grid** — large clean 3D-only folded-preview cards, 4 columns ≥1100 px, 3 columns tablet, 2 columns mobile 390 px, no horizontal overflow. Cards show just the box name + subtle category label and the whole card clicks through to `/dieline/<slug>` (templates → `/template/<slug>`).
> * **Crisp 3D-only images**: new `GET /thumb3d/<slug>.svg` (360×270, 100 structures) and `GET /thumb3d/p/<slug>.svg` (100 presets) reuse the real folded-3D renderer (`dieline/thumbs.py` `_folded_svg` with `STYLE_3D` heavier lines, translucent window glazing, perforations, warm studio radial backdrop + soft floor shadow, no toolbar chrome / no 2D dieline). `Cache-Control` 24 h (structures) / 7 days (presets), `lru_cache` per slug. Images stay `loading="lazy"` and existing 2D+3D cards are untouched.
> * **State + filters**: layout persists via URL `?layout=3d` / `?layout=both` (server-rendered, shareable + survives refresh) and `localStorage` (`parceldie.catalogLayout`, applies only when the URL has no `layout` param — explicit URL wins). Category tabs, instant search, empty state and counts work identically in both layouts; the layout swaps each card's `src` between `/thumb/<slug>.svg` and `/thumb3d/<slug>.svg` in place.
> * Tests: **276 unit tests** (incl. new `tests/test_3d_grid.py` — 12 tests: all 100 structure + 100 preset 3D-only SVGs 200/XML-valid/unique/non-empty/no red 2D cut lines/cache headers, pillow mesh, 404s, default `layout=both` unchanged, `?layout=3d`, bad value fallback, search+category+layout query kept, templates 3D grid, JS/CSS wiring), `tests/e2e_3d_grid.py` Playwright suite (76 checks local desktop 1280×800 / tablet 768 / mobile 390×844: toggle both ways, 4/3/2 columns, all 100 images swapped + 4:3 intrinsic 360×270 + ≥250×185 px desktop cards, search & category in 3D Grid, click-through to generator, back keeps 3D, `?layout=3d` refresh, localStorage returning-visitor, explicit URL override, templates 3D grid, zero console/page/request/HTTP errors, zero horizontal overflow; plus `--live <url>` mode). Screenshots (inspected): `downloads/parceldie-3d-grid-toggle-2026-12-24/` (`01-desktop-3d-grid-top.png`, `02-desktop-3d-grid-mid.png`, `03-mobile-390-3d-grid.png`, `04-desktop-2d-3d-default.png`, `05-live-desktop-3d-grid.png`, `05b-live-mobile-390-3d-grid.png`, `06`–`08`).
>
> **2026-12-24 update 4 — Wave 3 FINAL (75 → 100 unique structures — collection complete)**
> * `/dielines` now defaults to **100 unmistakably different base structures** — **100 distinct structures · the complete 100-structure collection** — one card = one silhouette, fold mechanism and dieline (unique thumbnail per card, zero size-variation padding). The 100 ready-size templates stay at `/dielines?view=templates`; every legacy `/template/<slug>` and `/dieline/<slug>` URL keeps working. `/api/health` reports `structures: 100`, `templates: 100`.
> * **25 new high-demand commercial structures** in `dieline/structures_wave3.py` (wired into `geometry.py`, `thumbs.py`, `/dielines`): phone-box-telescope (body + deep-skirt cover lid + inner cradle tray), watch-pillow-box (hinged lid window + clasp + raised inner plinth), eyeglasses-case-box (long slim clamshell, oval lid window + pinch-notch front), double-lid-mailer (twin front tucks + twin peel-seal tear strips + return tear line), cube-gift-box (base tray + fitted lid, ribbon slots on every wall, centre bow slot + cross creases), frame-window-box (frame lid + separate inset bezel ring = double-wall bezel), cake-carrier-tall (tall hinged box + hanging carry flap with hand slot + front lock slots), bento-lunch-box (hinged lid + front tuck + two tapered side lock wings), pizza-slice-tray (triangular tray with tapered folded rims), cookie-window-carton (low tuck carton, arched front window + arched top window), ice-cream-cone-holder (4-hole carrier sheet with 105° angled back skirt + front lip), juice-tetra-gable (facet-model gable-top carton: roof slopes + gable ends + ridge seal fin), dropper-serum-box (straight-tuck carton + built-in 96° neck-lock flap + slim window), lipstick-slim-carton (slim straight-tuck carton + oval thumb notch + safety-tuck slits), soap-band-belly (open-ended wrap band + front window + finger notch), blister-pharma-carton (wide flat reverse-tuck + side/front tamper perforations), gift-set-duo-tray (tray + centre bridge divider + twin-window fitted lid), shoe-box-hinged (large flip lid + wide tuck + 4 end finger holes + back vents), tie-belt-sleeve (long slim tray + windowed wrap sleeve), business-card-box (small flip-top + scooped front wall), envelope-clasp-mailer (flat envelope: side/bottom/pointed flap + rounded tuck clasp + peel strip), pallet-tray-collar (tall walls + double-folded inward rims + down-folded inner lips + end hand-holds), shipping-divider-box (4-flap carton + two crossing partition walls → 4 cells + hand-holds), tier-step-display (two shelves + step riser + stepped side walls), hang-tab-sleeve (open-top sleeve + extended header + euro slot + folded pegboard hook tab). Tube pieces join `_TUBE_STRUCTURES` (`upAxis: "y"`); the flat envelope is classified flat; multi-part boxes (telescope body/lid/cradle, watch box + plinth, frame + bezel, duo tray + divider + lid, carton + crossing dividers) are assembled with part offsets.
> * Tests: **263 unit tests** (incl. new `tests/test_wave3_structures.py` — all 100 build across boards/sizes/inner+outer modes, flat-area == outline equality, hinge-on-boundary, unique thumbnails for all 100, Wave 3 upright/floor/flat/tube & coplanar-overlap checks, inner/outer roundtrip, unpaid 402 for all 100, honest 100 catalog + sitemap + legacy URLs), `tests/e2e_catalog.py` (884 checks: 100-structure catalog, 100-template view, all 83 Wave 1+2+3 structures 2D + 3D 0/50/100 %, 402 gating, mobile), `tests/e2e.py` (789), `tests/e2e_panel.py` (567), `tests/e2e_print_share.py` (143), `tests/e2e_parity.py` (85). Visual QA contact sheets (visually inspected): `downloads/parceldie-wave3-100-2026-12-24/` (`01`–`04` 25-structure thumbnails / 2D / 3D closed / 50 %, `05`–`06` 100-structure catalog, `07` templates view, `e2e/wave3-25/*` per-structure screenshots incl. `wave3-25-3d-closed-contact.png`). A pre-existing rounded-tuck helper blemish (`_rounded_outer` negative-direction arcs) was fixed for all Wave 3 tucks/flaps with a new `_r_outer`.
>
> **2026-12-24 update 3 — Wave 2 genuine structural expansion (45 → 75 unique structures)**
> * The 100-structure goal continues: `/dielines` now defaults to **75 unmistakably different base structures** — **75 distinct structures · Wave 2 of our 100** — with one card = one silhouette, fold mechanism and dieline (unique thumbnail per card). The 100 ready-size templates stay at `/dielines?view=templates`; every legacy `/template/<slug>` and `/dieline/<slug>` URL keeps working.
> * **30 new structures** in `dieline/structures_wave2.py` (modular, wired into `geometry.py`, `thumbs.py`, `/dielines`): macaron-sleeve-tray, cupcake-carrier-4, donut-flat-box, popcorn-box (scalloped rim frustum), sushi-boat-tray, hotdog-tray, sandwich-wedge, egg-carton-6, wine-neck-carrier, beer-can-wrap-4, round-cylinder-tube, oval-tube-box, coffee-bag-gusset, angled-tuck-box, steep-collar-jar-box, header-bag-card, euro-hang-box, tear-away-display-box, trapezoid-cosmetic-box, garment-flat-box, bowtie-mailer, petal-top-box, treasure-chest-box, star-box (2-piece star prism with separate cross-section end caps), lantern-gable-box (hex prism + crowned roof + carry handle), corner-crush-mailer, folder-pocket-a4, magazine-file-holder, counter-easel-stand, bin-divider-tote. Tube/tapered pieces use the existing ring/facet unfolding and `tiltX` upright correction; multi-part boxes (sleeve+tray+dividers, dome lid + cup insert shelf, double-wall collar, tube + slip lid, star box tray + lid, bin dividers) are assembled with part offsets.
> * Tests: **253 unit tests** (incl. new `tests/test_wave2_structures.py` — all 75 build across boards/sizes/inner+outer modes, flat-area == outline equality, hinge-on-boundary, unique thumbnails for all 75, Wave 2 upright/floor & coplanar-overlap checks, inner/outer roundtrip, unpaid 402 for all 75, honest 75 catalog + sitemap + legacy URLs), `tests/e2e_catalog.py` (634 checks: 75-structure catalog, 100-template view, all 58 Wave 1+2 structures 2D + 3D 0/50/100 %, 402 gating, mobile), `tests/e2e.py` (639), `tests/e2e_panel.py` (442), `tests/e2e_print_share.py` (143), `tests/e2e_parity.py` (85). Visual QA contact sheets (visually inspected): `downloads/parceldie-wave2-75-2026-12-24/` (`01`–`04` 30-structure thumbnails / 2D / 3D closed / 50 %, `05`–`06` 75-structure catalog, `07` templates view, `e2e/wave2-30/*` per-structure screenshots).
>
> **2026-12-24 update 2 — Wave 1 genuine structural expansion (17 → 45 unique structures)**
> * User rejected size-variation padding ("유사해 보이는건 갯수 채우기 바께 안돼" / "다른거 100로 채워"), so `/dielines` now defaults to **45 unmistakably different base structures** (one card = one silhouette, fold mechanism and dieline; unique thumbnail per card) — Wave 1 of the 100 unique-structure plan. The 100 ready-size templates stay available at `/dielines?view=templates`; every legacy `/template/<slug>` and `/dieline/<slug>` URL keeps working.
> * **28 new structures** in `dieline/structures_wave1.py`: burger-clamshell, fries-scoop, cup-sleeve, noodle-takeout, cake-slice-box, bottle-carrier-4, bottle-carrier-6, paper-bag, tote-box, pyramid-box, stand-up-pouch, rigid-envelope, vinyl-lp-mailer, cd-sleeve, book-fold-mailer, triangular-mailer, magnetic-book-box, shoulder-neck-box, heart-box, pentagon-box, cone-box, pdq-display, hang-card-blister, five-panel-folder, full-overlap-rsc (`FEFCO 0203`), octabin-bin, dispenser-box, hex-tube-tall. Tapered / wrapped shapes (frustum rings, pails, totes, cones, hex & triangular tubes) are built from a real 3D facet model and unfolded into exact fan-shaped flat blanks via a small rigid-unfold engine (`_net_faces`) with `tiltX` upright correction in the 3D viewer, thumbnails and insert hints.
> * Visual blemish fixes from parity QA: the 3D canvas hint now sits on its own row below the studio bar (never over the `MATERIAL / FINISH BOOST` label) and procedural corrugated flute-edge ticks are clipped inside each face polygon (no hairy spikes outside the box silhouette).
> * Tests: **243 unit tests** (incl. new `tests/test_wave1_structures.py` — 45-structure build matrix across sizes × 7 boards × inner/outer modes, flat-area/outline equality, hinge-on-boundary, closed-state coplanar-overlap & upright-floor checks, thumbnail validity/uniqueness, unpaid 402 gating, honest catalog + legacy URL checks), `tests/e2e_catalog.py` (334 checks: 45-structure catalog, 100-template view, all 28 Wave 1 structures 2D + 3D 0/50/100 %, 402 gating, mobile), `tests/e2e.py` (459), `tests/e2e_panel.py` (292), `tests/e2e_print_share.py` (143), `tests/e2e_parity.py` (85). Visual QA contact sheets: `downloads/parceldie-wave1-45-2026-12-24/` (`01`–`04` 28-structure thumbnails/2D/3D closed/50 %, `05`–`06` catalog, `08`–`09` blemish fixes).
>
> **2026-12-24 update — preview audit + 100-template catalog**
> * **5 new base geometries** (12 → 17): `flip-top-box` (FEFCO 0426 tray: double self-locking front wall with 3 lock tongues + base slots, 4 corner ears, hinged lid with lid ears + front tuck), `drawer-box` (matchbox tray in an outer sleeve, 2 parts assembled in 3D), `octagon-box` (8-walled tray + lid, across-flats derived), `hsc-box` (FEFCO 0200 half-slotted carton), `suitcase-box` (flat-top carry box with die-cut hand slot on two overlapping top halves). All pass flat-overlap, closed-state coplanar-overlap and orientation checks on 5 boards.
> * **Preview root-cause fixes**: pillow-box cut outline dropped its arc endpoints → V-shaped slit between the front/back panels and a detached glue seam (now one clean closed loop); pillow-box had **no 3D in catalog thumbnails** (curved mesh renderer added); snap-lock dust flaps overlapped mid-air on square boxes (`dust_d ≤ 0.48·L`); two-piece / hexagon / octagon tiles were cramped with no part tags (wider gap + `BASE / TRAY` / `LID` labels); sheet margin now scales with blank size so dimension text never sits on the cut line; thumbnails glaze windows / handles / hang slots so cut-outs read at 264 px, and titles with quotes no longer break the SVG.
> * **100 templates** across 7 categories (E-Commerce Mailers 16 · Food & Bakery 16 · Cosmetics & Wellness 16 · Apparel & Retail 12 · Gifting & Events 16 · Shipping & Heavy-Duty 12 · Display & Counter 12) with unique slugs, realistic L×W×H + board + active options (window / handle / hang tab / thumb notch / tear strip), per-preset verified 2D+3D thumbnails (`/thumb/p/<slug>.svg`), count badge, category tabs, instant search (name, industry, FEFCO/ECMA code, feature) and pre-loaded generator pages `/template/<slug>` (aliases `/dieline/<slug>` also work; all 12 legacy URLs unchanged). Sitemap now lists all 100 template URLs.
> * Tests: 182 unit tests (`tests/test_catalog.py` +22), `tests/e2e_catalog.py` (99 checks), `tests/e2e.py` (290), `tests/e2e_panel.py` (152), `tests/e2e_print_share.py` (143). Evidence: `downloads/parceldie-catalog-100-2026-12-24/`.

**The original 12 parametric structures** (all still at `/dieline/<slug>`):

| Slug | Structure | Code | Category | Default (mm) |
|---|---|---|---|---|
| `mailer-box` | Mailer Box / Roll-End Front Tuck (double rolled side walls, hinged lid, tuck + lock slots) | FEFCO 0427 | E-commerce & Shipping | 200×150×50 E-flute |
| `rsc-shipping-box` | Regular Slotted Carton (RSC) | FEFCO 0201 | E-commerce & Shipping | 300×200×150 B-flute |
| `sleeve-box` | Sleeve / Slipcase tube | — | E-commerce & Shipping | 160×100×40 |
| `tuck-end-carton` | Reverse Tuck End carton (top tuck front, bottom tuck back + dust flaps) | ECMA A20.20.03.01 | Retail & Cosmetics | 60×40×120 |
| `straight-tuck-end` | Straight Tuck End carton | ECMA A20.20.03.03 | Retail & Cosmetics | 70×50×130 |
| `auto-lock-bottom` | Auto-lock / crash-lock bottom carton | ECMA A60.20.00.03 | Retail & Cosmetics | 90×70×120 |
| `snap-lock-bottom` | Snap-lock 1-2-3 bottom carton | ECMA A55.20.01.03 | Retail & Cosmetics | 70×70×90 |
| `display-tray` | Open-top display tray (full back wall, low front lip, sloped sides, glued corner tabs) | counter tray | Retail & Cosmetics | 200×150×90 |
| `two-piece-box` | Two-piece lid & base (telescope) — separate tray + lid nets on one sheet | — | Gift & Bakery | 180×120×60 |
| `pillow-box` | Pillow box (curved folds, lens profile, covered end flap + glue seam) | ECMA F70.01.00.00 | Gift & Bakery | 150×80×35 |
| `gable-box` | Gable carry box (pitched roof, back-to-back handle, gable ends, 1-2-3 bottom) | — | Gift & Bakery | 160×90×100 |
| `hexagon-box` | Hexagon gift box (hex tray + lid; W derived = √3/2 · L across corners; tabs on all six edges) | — | Gift & Bakery | 150×90×70 |
| `flip-top-box` | Flip-top pizza / bakery box (FEFCO 0426 tray with double self-locking front wall, corner ears, hinged lid with lid ears + front tuck) | FEFCO 0426 | Food & Bakery | 330×330×45 E-flute |
| `drawer-box` | Drawer / matchbox box (glued-corner liner tray + FEFCO 0502 four-panel sleeve, 2 parts) | FEFCO 0502 | Gifting & Events | 150×100×35 |
| `octagon-box` | Octagon gift box (oct tray + lid; W derived = cos 22.5° · L) | — | Gifting & Events | 180×166×70 |
| `hsc-box` | Half-slotted carton (RSC body, top flaps only) | FEFCO 0200 | Shipping & Heavy-Duty | 300×200×120 B-flute |
| `suitcase-box` | Suitcase carry box (flat top, die-cut hand slot, 1-2-3 bottom) | — | Gifting & Events | 240×160×110 |

**Board presets:** Folding carton 300 gsm `t = 0.4 mm` · Folding carton 350 gsm `t = 0.5 mm` · E-Flute `1.5 mm` · B-Flute `3.0 mm` · C-Flute `4.0 mm` (+ custom `t`).

**Dimensions:** inner vs outer mode · mm / cm / inch · bleed configurable (0–20 mm, default 3).

**Layers:** Cut `#E11D48` solid · Fold/crease `#2563EB` dashed · Bleed `#10B981` dotted · Annotations `#334155` — separate in the UI, and separate `<g id="cut|fold|bleed|annotations">` in SVG, separate colour/stroke in PDF, separate `CUT`/`FOLD`/`BLEED`/`ANNOTATIONS` layers in DXF.

**Box design studio (free, 100% browser-local):**

- **Outside / inside finish** — independent colours for the outside and inside of the board (Kraft / White / Matte Black presets + custom hex picker) and a Matte / Gloss surface switch (gloss adds specular highlights in the 3D renderer).
- **Panel Editor** — every structure exposes its real editable faces from the geometry engine as chips (e.g. Mailer: Bottom, Back, Lid / Top, Front, Left, Right; Tuck carton: Front, Left, Back, Right, Lid / Top, Bottom) and clicking a face on the 2D dieline selects it too. Per face and per side (Outside / Inside) you can set a custom background colour (or inherit the finish), two lines of text (colour, size, bold, left/centre/right) and a local logo/image (scale, X, Y, rotate). Text is laid out upright on the folded box; the 2D dieline shows how it sits on the flat sheet. `Inside Lid` shows through when the box is opened 50 %.
- **Full Sheet tab** — the original whole-sheet artwork upload + 2D overlay / 3D wrap, kept as a separate tab so the two design modes never collide.
- **Save 3D PNG** — free 2× PNG mockup of the current angle, fold amount, finish and panel design, rendered in the browser and downloaded straight away. Caption is only `ParcelDie · 3D mockup` — no dimensions are drawn.
- **Free watermarked PNG** (`GET /api/preview/<slug>.png`) — the 2D preview PNG shows only the structure name + code and the box **L × W × H** (Inside or Outside per the dimension mode, e.g. `Inside L × W × H · 200 × 150 × 50 mm`). All per-panel size subtitles and the FLAT dimension lines/arrows are dropped; board `t=…`, bleed, 1:1 scale, cut/crease length, net/blank area and panel counts never appear on it (`free_png_title()` / `preview_annotations()` in `dieline/exporters.py`).
- **Inline format badges** — every export-bar download button carries a small inline SVG / typographic badge: photo icon (PNG), 3D cube (share link), `SVG` indigo, `PDF` muted red, `Ai` dark `#330000` with `#FF9A00` border/text (generic typographic badge, not a bitmap trademark), `DXF` muted teal.
- Uploads never leave the device for previews (FileReader / object URLs). The only exception is the paid *artwork print PDF*: the final logo image is sent once in the POST body to render the PDF and is discarded immediately (never stored).

**Print PDF — artwork + dieline 1:1 proof, and tiled A4 / US Letter (paid, $5 Launch Event pass, same design credit):**

- **Print PDF mode** — `Dieline only` (clean cut/crease/perf drawing) or `With artwork · 1:1 proof` (outside/inside finish colours, per-panel background colours, 1–2 lines of text, uploaded logo, surface gloss note — printed at true 1:1 mm *under* the CUT / FOLD / PERF / BLEED layers). If the inside differs from the outside an extra **INSIDE artwork (reverse side)** page is added. Followed by the A4 spec sheet (incl. print-file rows).
- **Sheet** — `1:1 Single sheet` (page widened to at least 150 mm so the header fits; top header band = structure, dims, board `t`, bleed, `PRINT 100% · Check scale = 100% (Actual Size)` and a **50 mm test ruler**) or `Tiled A4` / `Tiled US Letter` (portrait/landscape auto; 8 mm margins, 16 mm label band, **10 mm overlap**, `Row r/n · Col c/n · Page i of N`, join hints, solid cut frame + corner crop ticks, **+ registration crosshairs** in the overlap bands, 50 mm ruler on every page; max 64 tiles).
- **Free preview** — `GET /api/print-plan/<slug>?…` returns the tile plan (rows × cols = pages for A4 and US Letter); the export bar badge shows e.g. `A4 tile: 3×2 = 6 A4 pages · US Letter tile: 3×2 = 6 US Letter pages` and the selected option without any pass.
- **AI · Illustrator (paid, $5 Launch Event pass, same design credit)** — `GET /api/export/<slug>/ai` returns an **Illustrator-compatible PDF (.ai)**: a single 1:1 mm vector page (same CUT red solid / CREASE blue dashed / PERF purple dashed / BLEED green dotted strokes as the paid PDF, no raster, title + panel labels + dim lines, a small honest “Illustrator-compatible PDF (.ai) · 1:1 mm vector” note and matching PDF metadata). It is a PDF with an `.ai` extension (modern Illustrator opens it directly), **not** a proprietary native Illustrator CS/CC binary — the button tooltip, pricing FAQ, pay dialog and README say so honestly. MIME `application/pdf`, filename `parceldie-<slug>-<L>x<W>x<H>mm-t<t>.ai`, header `X-ParcelDie-Format: ai-illustrator-compatible-pdf`. Same **402 paywall** and one-design credit as SVG/PDF/DXF.
- **Server guards** — `POST /api/export/<slug>/pdf` is rate limited (90 / 10 min), keeps the **402 paywall** before any bytes, allows a 6 MB body only on that route (global 256 KB cap stays), validates/clamps every colour, text (40 chars), number, frame matrix (proper rotation only — mirrors rejected, fallback = face bbox frame), decodes logos with PIL only for PNG/JPEG/WebP ≤ 16 MP and ≤ 1.9 MB, re-encodes to a clean PNG in memory (SVG data URLs and garbage are ignored), dedupes identical logos and caps 12 logos / 7 MB total.
- **Limitations** — gloss is described on the proof (a PDF cannot carry a physical gloss coat); inside artwork is only on the 1:1 single-sheet proof (tiled pages print the outside sheet); Korean/Unicode panel text embeds Noto Sans CJK when present on the server, otherwise falls back to Adobe's non-embedded Korean CID font (`HYGothic-Medium`).

**3D share link (free):**

- `Copy 3D share link` (export bar) and `Copy 3D link` (3D view bar) build `/dieline/<slug>?<geometry>#cfg=<base64url JSON>` and copy it to the clipboard (async clipboard → `execCommand` fallback; `window.PD_SHARE_URL` is exposed for tests).
- The payload carries L/W/H, units, inner/outer mode, board key + custom `t`, bleed, structure options, outside/inside finish colours, gloss and per-panel background colour + text (colour, size, bold, align). **Logo images are never put in a URL** (size + privacy) — the payload only carries a `ni: 1` hint; the viewer is told logos are not included.
- Opening the link (no login, no cookie) applies the config, jumps straight to the **3D Fold Preview** with the same box, colours and text, and shows a short notice. Any damaged/garbage `#cfg=` (bad base64, bad JSON, wrong types, unknown version, huge string) falls back to the default box with an error toast and never throws; partly valid payloads apply only the valid fields.

**Routes**

- `/` — landing: hero, trust strip, free DIM calculator, 12-structure catalog with category tabs (All / E-commerce & Shipping / Retail & Cosmetics / Gift & Bakery), pricing teaser, FAQ (+ FAQPage JSON-LD)
- `/dim-weight-calculator` — full calculator + 2026 divisor table + sources + FAQ
- `/dielines` — catalog (filter tabs; `?category=` deep link)
- `/dieline/<slug>` — generator (2D + 3D + stats + gated export)
- `/dieline/<slug>/<L>x<W>x<H>[mm|cm|in]` — SEO preset pages (3 per structure, in `sitemap.xml`)
- `/api/dieline/<slug>` — geometry JSON · `/api/preview/<slug>.png` — watermarked preview PNG (free; structure name + box L×W×H only)
- `/api/print-plan/<slug>` — free tile plan for A4 / US Letter (rows, cols, pages, orientation, overlap, max pages)
- `/api/export/<slug>/svg|ai|dxf` (GET, 402 paywall) · `/api/export/<slug>/pdf` GET = legacy 2-page clean dieline PDF; **POST** = print PDF (`{mode: dieline|artwork, sheet: single|a4|letter, design: {…}?}` + geometry query, 402 paywall). `ai` = Illustrator-compatible PDF (.ai), single 1:1 vector page, same paywall/credit
- `/api/checkout`, `/api/checkout/sandbox-complete`, `/api/pass`, `/api/pricing`, `/api/health` (see `app.py`)
- `/pricing`, `/terms`, `/privacy`, `/thanks`, `/robots.txt`, `/sitemap.xml`

**Pricing (transparent, shown above the fold and in the pay dialog before any download)**

| Tier | Price | What you get |
|---|---|---|
| Free preview | $0 · no account | full DIM calculator, 2D dieline preview, 3D fold preview, **watermarked low-res PNG (box L×W×H only)** |
| Single Dieline Pass | **$5 one-time Launch Event** (normally $7, through Jan 24, 2027) | 1 design: 1:1 true-scale SVG + vector PDF + DXF + AI (Illustrator-compatible PDF, .ai) (all formats for that design), dimensions sheet, commercial use |
| 5-Dieline Pack | **$19 one-time** ($3.80 / box) | 5 design credits, never expire |
| 30-Day Unlimited Pass | **$29 one-time** | unlimited designs for 30 days — **does NOT auto-renew** |

No auto-renewal, no stored card, no recurring charge. One credit = one design signature (structure + inner L×W×H + mode + thickness + bleed); every format for that same design is then free forever.

---

## 4. Architecture

```
products/dieline-mvp/
  app.py                  Flask app: pages, JSON API, preview PNG, gated exports, checkout, webhooks, security headers, rate limit
  dieline/
    geometry.py           parametric dieline engine: 12 builders → faces (panels + hinge tree), union-outline CUT layer,
                          FOLD/BLEED layers, panel labels, dim lines, flat-sheet stats, 3D rig model, design signature
    dimweight.py          2026 DIM formulas (UPS daily/retail, FedEx, USPS, DHL, Amazon FBA), snug-box optimizer,
                          next-stock-box comparison, savings/tier change, deep links to the generator
    exporters.py          SVG (mm viewBox + physical mm), vector PDF (ReportLab, 1:1 mm page + A4 spec sheet),
                          Illustrator-compatible PDF (.ai) (single 1:1 mm vector page), AutoCAD R12 DXF (mm, layers),
                          free watermarked preview PNG (Pillow; structure name + box L×W×H only)
    printkit.py           print PDF kit: Panel-Editor design validation (colours/text/frames/logos in memory only),
                          1:1 artwork + dieline proof PDF (outside / inside artwork pages, header band + 50 mm ruler),
                          tiled A4 / US Letter PDF (10 mm overlap, Row/Col labels, cut frame, registration marks, 64-page cap)
    store.py              SQLite or PostgreSQL (DATABASE_URL): orders, passes (SHA-256 hashed tokens), unlocks
                          (design signature per pass), daily_metrics / daily_visitors (cookie-free traffic counters)
    payments.py           Paddle Billing / Stripe one-time checkout adapters + webhook signature verification,
                          explicit sandbox checkout (only with {"sandbox": true})
  templates/              Jinja2 pages (base, index, calculator, catalog, generator, pricing, terms, privacy, thanks, 404)
  static/css/app.css      packaging-engineering aesthetic (warm off-white / kraft accent / ink slate), responsive
  static/js/main.js       pass badge, toast, pay dialog + sandbox checkout
  static/js/catalog.js    category filter tabs
  static/js/calculator.js DIM calculator UI (live results, comparison, “Generate dieline for this box →”)
  static/js/three-lite.js dependency-free 3D fold renderer (canvas 2D, perspective orbit, painter sort, materials,
                          label artwork, radius/centre interpolation while folding) — no WebGL → never a blank canvas
  static/js/generator.js  generator page controller (2D SVG, 3D controls, stats, exports, layer toggles, presets)
  tests/                  unittest suites + Playwright E2E (tests/e2e.py, e2e_panel.py, e2e_print_share.py)
  scripts/make_samples.py builds the sample export pack
  render.yaml · Dockerfile · Procfile · gunicorn.conf.py · .env.example
```

**How the geometry engine works (deterministic, pure vector math, no external geometry libs):**

1. Every builder returns ordered **faces**: closed polygons in flat-sheet coordinates with `parent`, `hinge` (axis segment in flat coords + fold angle), `lift` (optional thickness offset), `nudge` (optional tiny 3D layer gap so coplanar overlapping panels — double walls, ears, stacked flaps — never z-fight), `print` flag, label and per‑face dimensions. Inner dims → manufacturing (crease-to-crease) dims add `t`; outer dims add `2t` (with box-specific lid clearance).
2. **CUT layer** = true union outline of the faces (sweep-crossing split → duplicate/shared-edge cancellation → direction-continuity chaining → endpoint clustering). Internal shared edges disappear; slots (mailer lock slots) are separate hole loops. Self-checked: outline area == Σ face areas (see tests).
3. **FOLD layer** = hinge lines (plus extra creases: crash-lock diagonals, pillow arcs, hexagon wall base).
4. **BLEED layer** = union of faces offset outward by the bleed value (exact Minkowski rounding is approximated with a configurable outward offset union — stated in the UI/README).
5. **3D** = the same hinge tree rotated by `fold ∈ [0,1]` (Rodrigues rotations up the parent chain). Every box rests on its base (z = 0) with its lid/top facing up and its printed FRONT panel toward the Front camera; structures flagged `upAxis: "y"` (box height along the flat sheet's y axis) are stood upright as folding starts, while mailer-box and sleeve-box already fold with z = box height. The viewer sorts faces far→near with pairwise plane tests (not centroid depth) so layered panels never bleed through; pillow box is a procedural lens-profile mesh (`L, W, H, P, E`).
6. **Design signature** = `sha256("v1|structure|L|W|H|mode|t|bleed")[:32]` — the paywall key (one credit per design).

**Honest server-side paywall:** `/api/export/<slug>/<fmt>` checks the `pd_pass` HttpOnly cookie (or `X-Pass-Token` header) in the DB; without a valid pass it returns **402 JSON** (`no_pass` / `no_credits` / `pass_expired`) and **no clean file bytes** (formats: `svg`, `pdf`, `ai`, `dxf`). The free preview endpoint returns only a watermarked, low-res PNG (with `X-ParcelDie-Preview: watermarked-low-res`) whose title is the structure name + box L×W×H only — no flat/cut/crease/bleed/board/area dimensions; 3D and 2D previews are rendered client-side from the JSON geometry (not print-ready files: no physical dimensions SVG/PDF). The **Save 3D PNG** caption is only `ParcelDie · 3D mockup` (no dimensions). Tokens are random `pd_…` strings stored only as SHA-256 hashes.

**Checkout adapter:** env-driven. With no provider keys it runs **Demo / Sandbox Checkout** — a clearly labelled banner on every page, the pay dialog says "no real payment is processed and no card is charged", and `POST /api/checkout` **requires** an explicit `{"sandbox": true}` flag. Never pretends a charge happened.

---

## 5. Run locally

```bash
cd products/dieline-mvp
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env    # optional; defaults work for local demo
flask --app app run --port 5000     # or: python3 -c "import app; app.app.run(port=5000)"
# production-style:
gunicorn -c gunicorn.conf.py app:app
```

Env vars (see `.env.example`): `PARCELDIE_SITE_URL` (default `https://parceldie.com`), `PARCELDIE_SUPPORT_EMAIL` (default `patandmat2854@gmail.com`), `PARCELDIE_DB`, `DATABASE_URL` (optional PostgreSQL — overrides `PARCELDIE_DB` when set), `PARCELDIE_BEHIND_PROXY`, `PARCELDIE_COOKIE_SECURE`, `PARCELDIE_DEMO_CHECKOUT`, `PARCELDIE_ADMIN_TOKEN` (protects `GET /api/admin/metrics`), `PARCELDIE_METRICS_SALT`, `PADDLE_*`, `STRIPE_*`.

**Persistent storage (`DATABASE_URL`):** by default the store is the SQLite file at `PARCELDIE_DB`. When `DATABASE_URL` starts with `postgres://` or `postgresql://` (e.g. Neon free tier), the same Store API runs on PostgreSQL via `psycopg` (`psycopg[binary]` in `requirements.txt`) — orders, passes, unlock hashes and both metrics tables survive Render free-plan restarts/redeploys. `GET /api/health` reports `"storage": "postgresql"` or `"sqlite"`. SQLite stays the default for local tests/Playwright (no `DATABASE_URL` → identical behaviour to before).

## 6. Tests

```bash
# 426 unit tests (stdlib unittest — pytest is not installed in this environment; 3 live-PostgreSQL tests
# in tests/test_postgres_integration.py skip unless PARCELDIE_TEST_DATABASE_URL is set)
python3 -m unittest discover -s tests -p "test_*.py" -v

# Playwright E2E + visual QA (each script starts its own app with a temp DB)
export LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH
python3 tests/e2e.py              # core flows, port 5177
python3 tests/e2e_panel.py        # panel editor, port 5179
python3 tests/e2e_print_share.py  # print PDF + 3D share link, port 5181
python3 tests/e2e_catalog.py      # 100-structure catalog (default) + 100-template view + all 83 Wave 1+2+3 structures, port 5188
python3 tests/e2e_parity.py       # insert/divider, sheet yield, 3D studio, weight/cost, saved projects
python3 tests/qa_wave1_sheets.py  # Wave 1 contact sheets (28 structures: thumbnail / 2D / 3D closed / 50 %)
python3 tests/qa_wave2_sheets.py  # Wave 2 contact sheets (30 structures: thumbnail / 2D / 3D closed / 50 % + 75 catalog)
python3 tests/qa_wave3_sheets.py  # Wave 3 contact sheets (25 structures: thumbnail / 2D / 3D closed / 50 % + 100 catalog)
```

**Last run results**

- `tests/test_geometry.py` (17 tests): 12 structures × 3–4 sizes × 5 boards × inner/outer modes (≈ 600 builds) — finite/positive values, closed cut loops, outline area == Σ face area (±0.5 %), bleed contains cut, hinge endpoints on face boundaries, unique ids, no NaN; inner↔outer round-trip; unit conversion mm/cm/in; thickness effects; hexagon across-flats derivation; validation errors; signature stability; **folded-box bounding-box checks** per structure (closed box = inside + board on every axis, gable roof/handle/gable-end positions, hexagon tabs flush in neighbour wall planes and inside wall height, two-piece lid seated outside base walls, pillow mesh params, mailer slots inside base).
- `tests/test_dimweight.py` (21 tests): every carrier formula incl. rounding rules, USPS 1 ft³ threshold, USPS cubic tiers, Amazon small-standard unit-weight-only, large standard, bulky 2-in minimum, optimizer padding/units/oversize override/validation.
- `tests/test_exports.py` (10 tests): SVG parses as XML with exact mm `width/height` + `viewBox`, layer groups ids/colours, dash patterns on fold/bleed only, path counts; PDF starts `%PDF-`, page 1 MediaBox == flat sheet + 2×margin in mm, page 2 A4, **no raster images embedded**; DXF `HEADER/TABLES/ENTITIES/EOF`, `$INSUNITS=4`, layers CUT/FOLD/BLEED/ANNOTATIONS, every CUT vertex even degree (closed loops), TEXT on annotations; preview PNG valid; **free PNG shows only structure name + box L×W×H** (Inner / Outer / hexagon; no `dim` lines, no per-panel size subtitles, no flat/cut/crease/bleed/board/area values); **AI (Illustrator-compatible PDF) for all 12 structures** (`%PDF-1.`, single 1:1 mm page, no raster, CUT/FOLD/BLEED stroke colours, honest note, no NaN); bleed 0/5 mm; inch input still outputs mm.
- `tests/test_export_ui.py` (5 tests): every export-bar button has its inline SVG / typographic badge (PNG photo, share cube, SVG indigo, PDF red, Ai `#330000`/`#FF9A00`, DXF teal), AI button text/tooltip is honest about “Illustrator-compatible PDF (.ai)”, CSS badge + mobile sizing contract, pricing/paywall/generator copy mentions AI + free PNG L×W×H only, JS wiring.
- `tests/test_launch_readiness.py` (18 tests): support email default `patandmat2854@gmail.com` (unset/blank/env override) on `/pricing` `/terms` `/privacy` + paywall modal, no `support@example.com` / `your-domain.example` in shipped files; `SITE_URL` default `https://parceldie.com` (env override), canonical + `og:url` on every page type (query stripped, size URLs), robots Sitemap line, sitemap = 100 structures + 100 templates + size URLs + calculator/sheet/pricing/terms/privacy (all absolute, unique, no duplicates); `/api/admin/metrics` fail-closed 503 / 401 / Bearer + `X-Admin-Token`, snapshot shape, landing/dieline counts, daily unique dedup by browser family, bot + internal filtering, referrer source labels, `paywall_open` allow-list, `checkout_starts`, `paid_exports`; Paddle: complete env → live (`paddle_client_token`/`paddle_environment` public, demo flag off, no secrets leaked), incomplete env fails closed 503, sandbox mode, `/api/webhooks/paddle` alias, signed webhook → one-time claim → `pd_pass` cookie → export works → second claim refused, webhook provider-ref fallback, Paddle.js + CSP wiring in rendered HTML, JS/template wiring strings.
- `tests/test_postgres_support.py` (38 tests): `DATABASE_URL` backend selection + SQLite fallback, quote-aware `?` → `%s` translation, `INSERT OR IGNORE` → `ON CONFLICT DO NOTHING`, `INSERT INTO passes … RETURNING id`, `PG_SCHEMA` + every Store statement parsed as PostgreSQL (pglast) and bound with psycopg's real client-side converter, `PGConnection` wrapper (with-block commit/rollback, rowcount, dict rows, executescript, stale detection, one-shot reconnect on `OperationalError`), and the full order → paid → claim → export → metrics flow against a fake psycopg driver. `tests/test_postgres_integration.py` holds 3 live round-trip tests (incl. restart persistence across a fresh Store instance) that run only when `PARCELDIE_TEST_DATABASE_URL` is set.
- `tests/test_api.py` (26 tests): all pages 200, 12 SEO structure pages + 36 preset size URLs, sitemap/robots, 12 structures & category tabs on landing, pricing/terms/privacy copy, **no personal info** in any page (owner name/handle/phone fragments asserted absent — the words are split in the test file so it holds no plaintext PII), security headers, API validation errors, free preview header + L×W×H-only title, **unpaid export → 402 for all 12 structures × 4 formats (svg, pdf, ai, dxf)**, forged tokens → 402, bad format/structure, sandbox flag required, single-pass flow (1 credit → all 4 formats unlocked incl. `.ai` → second design 402), standalone paid `.ai` flow (mimetype `application/pdf`, `.ai` filename, `X-ParcelDie-Format`, credit spent once → svg/pdf/dxf already unlocked), pack5 (5 credits → 6th design 402), day30 unlimited + expiry forced in DB → 402 `pass_expired`, token header without cookie, Paddle + Stripe webhook signature verification, idempotency, unconfigured 503.
- `tests/test_panel_design.py` (8 tests): finish / panel-editor / Save 3D PNG markup, panel name maps cover all 12 structures with real geometry face IDs, three-lite keeps outside-inside detection + gloss + upright design basis + PNG exporter, mobile CSS rules.
- `tests/e2e_panel.py` (127 checks, Playwright/Chromium): outside white + inside brand colour, 2D click-to-select, Lid two-line text + logo sliders, Front custom background + text, Inside Lid "Thank you!", 3D 50 % open (inside colour + message, verified by pixel census and a text on/off diff), 3D 100 % closed, gloss highlight diff, Full Sheet tab round trip, free Save 3D PNG download (signature + size + ink pixels), all 12 structures, mobile 390×844 touch targets / 16px inputs / no overflow. Evidence screenshots: `downloads/parceldie-panel-custom-2026-12-23/`.
- `tests/e2e.py` (257 checks, Playwright/Chromium): desktop 1280×800, tablet 768×1024, mobile 390×844 (real mobile emulation): zero console errors, zero page errors, zero failed requests, zero unexpected HTTP errors, no horizontal overflow (checked against `clientWidth` **and** `visualViewport`); DIM calculator live recalculation + deep link into the generator; catalog filters (5/4/3/12); 2D SVG renders, dimension change rebuilds signature, layer toggle hides the CUT group, preset chip resets; 3D canvas non-blank & distinct at 0 % / 50 % / 100 % fold, slider, drag-orbit, materials; **all 12 structures** 3D closed + 2D screens each; hexagon hides W and shows across-flats; unpaid export opens pay dialog → sandbox tier → sandbox confirm → pass badge updates → SVG auto-downloads; PDF, DXF & AI downloads without a second dialog; free watermarked PNG downloads (saved for visual check); pricing sandbox buy; mobile slider + structure select.
- `tests/test_print_share.py` (29 tests): free tile-plan maths + endpoint (A4 / US Letter cols × rows, page coverage, orientation, grows with box size, bad geometry 400); print export 402 paywall on all mode/sheet combinations + forged token + bad mode/sheet/structure; 6 MB body limit (413 JSON) only on the print route while the global 256 KB cap stays; dieline-only 1:1 PDF (page = max(page_w,150) × page_h+18, `Check scale = 100%`, `50 mm`, `PRINT 100%`, structure/board text); legacy GET PDF unchanged; artwork proof (3 pages outside/inside/spec, panel text, finish colour painted `.184314 .207843 .231373 rg`, embedded RGBA logo = image + soft mask, inside page only when inside differs, spec rows with GLOSS / inside artwork / panels); tiled A4 / US Letter page count = plan + spec, tile page sizes, Row/Col/Page, overlap, joins, 50 mm, artwork tiles carry the design; >64 tiles → 400 `too_many_pages`; all 12 structures render single + tiled; second design still 402 `no_credits`; payload clamps (colours, text 40 chars, control chars, size/scale/rot, align, mirror frame rejected → bbox fallback, unknown faces ignored, SVG/garbage/oversize logos dropped, PNG/JPEG/WebP accepted, 90° rotated frame accepted); logo never written to disk; share/print markup + JS wiring + CSS contract.
- `tests/e2e_print_share.py` (143 checks, Playwright/Chromium): desktop 1280×800 + mobile 390×844: print options block (Dieline only / With artwork, Single sheet / Tiled A4 / Tiled US Letter) and state; free tile-count badge equals the API plan and the selected option; inline format badges on all 6 export-bar buttons + AI button honest tooltip + no clipping at 1280 / 390; unpaid Print PDF → POST 402 (body carries mode/sheet, Lid text, PNG logo data URL, frame matrix, finish + gloss) + unpaid GET `/api/export/mailer-box/ai` → 402 with no PDF bytes → paywall dialog → sandbox unlock → auto-retry downloads the artwork 1:1 proof (3 pages) → Tiled A4 (plan+1 pages, Row/Col/Page, overlap, joins) → Tiled US Letter → dieline-only 1:1 (2 pages) → **AI · Illustrator `.ai` download with the same credit** (`%PDF-1.`, 1 page, honest note, no raster); Copy 3D share link (clipboard + `#cfg=` payload decoded: L/W/H, finish, gloss, Lid text, `ni: 1`, no logo, < 2500 chars) from both buttons; opening the link in a fresh logged-out context lands on the 3D view with the same size, finish colours, gloss, Lid/Front design textures and 2D panel editor values, and no logo; 7 damaged/malicious hashes (bad base64, bad JSON, wrong types, bad containers, version 9, control bytes, partial) fall back safely without console/page errors; mobile print options, badge update, 40px+ share button unclipped, shared link on mobile. Evidence: `downloads/parceldie-print-share-2026-12-24/` (sample PDFs + `.ai`, desktop/mobile screenshots incl. export bar, a live Render shared-link shot).

## 7. Verification artefacts

- Screenshots: `/workspace/downloads/dieline-mvp-verify/` — `01-desktop-hero-calculator.png`, `02-desktop-mailer-3d-half.png`, `02b-…-3d-flat.png`, `03-desktop-mailer-3d-closed.png`, `04-desktop-dieline-2d.png`, `05-mobile-390.png`, `05b–05e` mobile views, `06-mobile-390-generator.png`, `06b-mobile-390-generator-3d.png`, `07-tablet-768-generator.png`, `07b-tablet-768-landing.png`, `08-desktop-rsc-shipping-2d.png`, `08b-desktop-rsc-shipping-3d.png`, `09-desktop-paywall-sandbox.png`, `10-desktop-pricing.png`, `11-desktop-dim-calculator.png`, `12-desktop-catalog-filter.png`, and `structures/2d-*.png` + `structures/3d-*.png` for all 12 structures.
- Sample export pack: `/workspace/downloads/dieline-mvp-samples/` — `parceldie-mailer-box-200x150x50mm-t1.5.svg|pdf|ai|dxf`, `parceldie-mailer-box-200x150x50mm-PREVIEW-watermarked.png`, `SPEC.txt` (regenerate with `python3 scripts/make_samples.py`).
- PNG fix + AI export pack: `/workspace/downloads/parceldie-png-fix-2026-12-24/` — before/after free PNGs (`before-live-mailer-box-free.png`, `live-mailer-box-free.png`, local inner/outer/hex renders) proving only structure name + box L×W×H; live unpaid 402 proof and export-bar screenshots.
- Wave 1 (45 structures) pack: `/workspace/downloads/parceldie-wave1-45-2026-12-24/` — `01-wave1-28-thumbnails.png` (all 28 new structures: 2D dieline + 3D folded thumbnail), `02-wave1-28-dielines-2d.png`, `03-wave1-28-3d-closed.png`, `04-wave1-28-3d-half.png`, `05-catalog-45-desktop-top.png`, `05b-catalog-45-desktop-full.png`, `06-catalog-45-thumbnails-sheet.png`, `07-templates-view-100-top.png`, `08-example-coffee-kraft-fixed.png` (hint no longer overlaps the studio bar), `09-divider-hint-3d-fixed.png` (flute ticks clipped inside faces), plus `e2e/wave1-28/*` per-structure screenshots.
- Wave 2 (75 structures) pack: `/workspace/downloads/parceldie-wave2-75-2026-12-24/` — `01-wave2-30-thumbnails.png` (all 30 new structures: 2D dieline + 3D folded thumbnail), `02-wave2-30-dielines-2d.png`, `03-wave2-30-3d-closed.png`, `04-wave2-30-3d-half.png`, `05-catalog-75-desktop-top.png`, `05b-catalog-75-desktop-full.png`, `06-catalog-75-thumbnails-sheet.png` (all 75 thumbnails), `07-templates-view-100-top.png`, plus `e2e/wave2-30/*` per-structure screenshots and `zoom/` close-ups.
- Wave 3 (100 structures — final) pack: `/workspace/downloads/parceldie-wave3-100-2026-12-24/` — `01-wave3-25-thumbnails.png` (all 25 new structures: 2D dieline + 3D folded thumbnail), `02-wave3-25-dielines-2d.png`, `03-wave3-25-3d-closed.png`, `04-wave3-25-3d-half.png`, `05-catalog-100-desktop-top.png`, `05b-catalog-100-desktop-full.png`, `06-catalog-100-thumbnails-sheet.png` (all 100 thumbnails), `07-templates-view-100-top.png`, plus `e2e/wave3-25/*` per-structure screenshots and `e2e/wave3-25-3d-closed-contact.png`.
- Print + share pack: `/workspace/downloads/parceldie-print-share-2026-12-24/` — `01-mailer-box-artwork-1to1-proof.pdf` (outside artwork + inside artwork + spec), `02-mailer-box-artwork-tiled-A4.pdf` (6 tiles + spec), `03-mailer-box-artwork-tiled-USLetter.pdf` (9 tiles + spec), `04-mailer-box-dieline-only-1to1.pdf`, plus desktop / mobile screenshots and the shared-link 3D shot.

## 8. Deploy (when approved)

- **Render Blueprint:** `render.yaml` (plan free, `pip install -r requirements.txt`, `gunicorn -c gunicorn.conf.py app:app`, health check `/api/health`, 1 GB disk mounted at `/var/data` for SQLite, `PARCELDIE_BEHIND_PROXY=1`, `PARCELDIE_COOKIE_SECURE=1`).
- **Docker:** `Dockerfile` (python:3.12-slim, gunicorn, `PARCELDIE_DB=/data/parceldie.db`).
- **Persistent DB on Render free plan:** set `DATABASE_URL` in the Render dashboard (secret) to the Neon PostgreSQL connection string (`postgresql://…@…neon.tech/neondb?sslmode=require`). With `DATABASE_URL` set, `PARCELDIE_DB` is ignored and a restart/redeploy no longer resets the visitor counters, orders, passes or unlocks. Without it the app falls back to the `/var/data` SQLite file (which is wiped on free-plan restarts).
- Single worker + threads is intentional (SQLite default). Fine for launch traffic; with `DATABASE_URL` the PostgreSQL connection is reused per request thread and closed at Flask teardown.

### First-party, cookie-free metrics

`GET /api/admin/metrics` (header `X-Admin-Token: <PARCELDIE_ADMIN_TOKEN>` or `Authorization: Bearer …`; **503 when `PARCELDIE_ADMIN_TOKEN` is unset**, 401 on a bad token) returns a read-only JSON snapshot for morning briefings / checks. `?days=N` (1–90, default 14) sets the daily window.

Counters (tables `daily_metrics` + `daily_visitors`, on PostgreSQL when `DATABASE_URL` is set, else the SQLite `PARCELDIE_DB` file): `landing_views` (non-bot `GET /`), `unique_visitors` (one-way salted SHA-256 of UTC day + salt + IP + coarse browser family — no cookie, no raw IP/UA stored), `referrer_sources` (`?utm_source=` / `?ref=` / `Referer` host, e.g. `producthunt`, `reddit`, `direct`), `dieline_views` (generator/template page loads), `paywall_opens` (pay dialog opened; `POST /api/metrics/event {"event":"paywall_open"}` — allow-listed, bot-filtered), `checkout_starts` (orders created at `/api/checkout`, sandbox included), `paid_exports` (clean gated downloads by an active pass). The snapshot also reports `paid_orders` (status `paid` only) with `by_tier` and `revenue_usd_cents`, plus the per-day `daily` array. Bot user agents and same-site referrers are never counted. Privacy policy text discloses these counters.

### Connecting real one-time payments (Paddle Billing — recommended for a merchant-of-record global SaaS)

1. Create Paddle Billing (sandbox first) → 3 **one-time** products/prices: `PADDLE_PRICE_SINGLE` ($5 Launch Event; rollback to the preserved $7 price `pri_01mak925vys8r1ywvyvd4wng6x` on 2027-01-24), `PADDLE_PRICE_PACK5` ($19), `PADDLE_PRICE_DAY30` ($29). No subscription price!
2. Set env on Render: `PADDLE_API_KEY`, `PADDLE_ENVIRONMENT=sandbox|live`, `PADDLE_CLIENT_TOKEN`, the three price IDs, `PADDLE_WEBHOOK_SECRET`; then set `PARCELDIE_DEMO_CHECKOUT=0` and `PARCELDIE_SITE_URL=https://parceldie.com`.
3. Webhook destination (Paddle → Notification destinations): `https://parceldie.com/webhooks/paddle` (alias `/api/webhooks/paddle`) subscribed to `transaction.completed` (and optionally `transaction.paid`). Signature verified with `Paddle-Signature: ts=…;h1=…`, 5-minute tolerance, constant-time compare.
4. **Provider turns live only when `PADDLE_API_KEY` + all three price IDs + `PADDLE_WEBHOOK_SECRET` are set** (fail-closed: anything missing → labelled demo mode, or 503 `payments_not_configured` when `PARCELDIE_DEMO_CHECKOUT=0`, so the app never takes money it cannot fulfil). `GET /api/health` exposes boolean `paddle.{api_key,client_token,webhook_secret,prices}` readiness flags (never values).
5. `PADDLE_CLIENT_TOKEN` + Paddle.js overlay: `base.html` loads `https://cdn.paddle.com/paddle/v2/paddle.js` when live (CSP allows `script-src https://cdn.paddle.com`, `connect-src https://*.paddle.com`, `frame-src https://*.paddle.com`); `main.js` calls `Paddle.Initialize({token})`, sets `Paddle.Environment.set('sandbox')` only in sandbox, and opens `Paddle.Checkout.open({transactionId})`. When Paddle returns a real `checkout.url` (default payment link) the browser is redirected there instead.
6. **Pass delivery after payment (no email needed):** `/api/checkout` returns a one-time `claim_code` (only its SHA-256 is stored on the order). After the overlay completes (or on `/thanks?order=…` after a redirect), the browser polls `POST /api/checkout/claim {order_id, claim_code}` until the signed webhook has marked the order `paid`, then receives the pass token and `pd_pass` cookie exactly once (the claim hash is cleared; a second claim is refused). Webhook lookup falls back to the stored transaction id if `custom_data.order_id` is absent.
7. Stripe alternative: `STRIPE_SECRET_KEY`, `STRIPE_PRICE_*`, `STRIPE_WEBHOOK_SECRET` (Checkout `mode=payment`, webhook `checkout.session.completed`, same claim flow via `/thanks`).
8. Re-run the test suite with keys removed for the demo path and once in Paddle sandbox end-to-end.

## 9. Honest limitations (do not oversell)

- **Payment gateway keys are not connected.** All checkout flows in this build are the labelled Demo / Sandbox mode; no money moves. Paddle.js overlay, CSP allowances, webhook completion and the one-time pass claim flow are wired and unit-tested (`tests/test_launch_readiness.py`), but no transaction has been run against a live/sandbox Paddle account yet.
- **Analytics storage follows the same backend as orders/passes:** SQLite (`PARCELDIE_DB`) by default; with `DATABASE_URL` set both orders/passes/unlocks and the anonymous counters live in PostgreSQL (Neon free tier) so they survive Render restarts. There is no multi-worker sharding beyond a per-thread PostgreSQL connection.
- **Print PDF artwork is a design proof, not a rip file:** vector text + embedded logo image at 1:1 mm under the Cut/Fold/Perf layers; gloss is only described in the spec rows (no spot-UV / lamination separation), inside artwork exists only on the 1:1 single-sheet proof (tiled pages print the outside sheet), pillow-box design uses a simple bbox frame, and Unicode panel text relies on a CJK font on the server (Noto Sans CJK if installed, else Adobe `HYGothic-Medium` CID fallback without embedding).
- **Share link holds no logo images and is not a short link** — the whole config travels in the URL hash (`#cfg=…`, typically 300–900 chars); very old browsers without `TextEncoder`/`navigator.clipboard` use the `execCommand` copy fallback.
- **Real physical cut-test still required before commercial mass-production guarantees.** Every export carries the tolerance disclaimer ("always cut a physical white dummy on the production board; flute compression, crease take-up and caliper vary by mill and grain direction"). The 3D previews are kinematic guides.
- Simplified kinematics/approximations (documented in UI copy): auto-lock "crash-lock" bottom diagonals are crease lines only (web panels not animated in 3D); snap-lock locking tabs are approximated; pillow box is a lens-profile approximation of ECMA F70.01.00.00 whose blank follows the same geometry the formula table shows — P = 2·R·asin((W/2)/R) + t with R = ((W/2)² + (H/2)²)/H, end flap depth E = H/2 + 2, blank = (L + E) × (2P + 10); H > W is blocked (pillow_geometry_invalid: no pillow closes above the face width); bleed outline is an offset union approximation (not exact Minkowski rounding); hexagon glue tabs fold flat into the neighbouring wall plane and are trimmed to fit the wall height.
- No accounts, no design cloud storage (by design — "no login wall"); unlocks are tied to the pass token/cookie, so on another device the user re-enters the pass (the `/thanks` page reads the pass from the cookie; the token is delivered as `pass_token` in the sandbox-complete response for tests — a production build should email the pass link or let the user copy it from `/thanks`).
- No email delivery is wired (support address is `patandmat2854@gmail.com` by default; no transactional mail).
- SEO: client-rendered previews (crawlers see content + FAQ JSON-LD); no server-rendered SVG per SEO URL (deliberate — free clean vectors are not shipped).
- Local DIM numbers are list-rate estimates; USPS cubic tier is an indication only (commercial pricing eligibility differs).
- 100 structures (the complete collection, Wave 3 final) cover the highest-demand commercial box types; simplified kinematics are documented per structure (e.g. heart-box walls follow the convex hull edges of the parametric heart curve, cone/cup-sleeve/tote/pail are 12- or 4-facet tapered rings unfolded from the cone development, pyramid-box folds at 180° − atan(H/(L/2)), juice-tetra-gable roof/gable facets are unfolded from a real facet model, crossing partition walls in shipping-divider-box interpenetrate (not half-slotted)). Not included yet: mailer with magnetic closure, custom DXF importing.

## 10. Launch checklist

- [ ] Approve deploy → Render Blueprint (`render.yaml`) or Docker; `PARCELDIE_SITE_URL` / `PARCELDIE_SUPPORT_EMAIL` are already defaulted in `render.yaml`; set `PARCELDIE_COOKIE_SECURE=1` (already in blueprint) and `PARCELDIE_ADMIN_TOKEN` for metrics.
- [ ] Check brand/domain availability (USPTO/EUIPO + domain registration) — not done in this run (no spending allowed).
- [ ] Paddle Billing sandbox → create 3 one-time prices → set env → webhook destination `https://parceldie.com/webhooks/paddle` → test one sandbox transaction end-to-end (including pass claim) → switch to live keys and `PARCELDIE_DEMO_CHECKOUT=0`.
- [ ] Order one physical sample (mailer 200×150×50 E-flute) from a local print shop to sanity-check knife/crease dimensions.
- [ ] Submit `sitemap.xml`, add `robots.txt` Sitemap URL, Google Search Console.
- [ ] Optional: add Pass link email on `/thanks`.
