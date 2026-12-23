# ParcelDie — packaging dieline generator + 3D fold preview + DIM weight optimizer

**Brand:** **ParcelDie** · *"Fit the parcel. Get the die."* — tagline: *"Right-sized boxes, folded in your browser, owned for $7 once."*
A standalone, **no-subscription** global SaaS MVP for e-commerce sellers (Shopify / Etsy / Amazon FBA) and small brands:
a free DIM-weight & box-size optimizer (SEO magnet) → parametric 2D dieline preview + interactive 3D fold preview (no login) → **one-time $7** print-ready SVG + vector PDF + DXF export with commercial-use rights.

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

**12 parametric structures** (all real parametric geometry from exact L × W × H + board thickness `t`, all with 2D dieline + 3D preview + SVG/PDF/DXF + unit tests):

| Slug | Structure | Code | Category | Default (mm) |
|---|---|---|---|---|
| `mailer-box` | Mailer Box / Roll-End Front Tuck (double rolled side walls, hinged lid, tuck + lock slots) | FEFCO 0427 | E-commerce & Shipping | 200×150×50 E-flute |
| `rsc-shipping-box` | Regular Slotted Carton (RSC) | FEFCO 0201 | E-commerce & Shipping | 300×200×150 B-flute |
| `sleeve-box` | Sleeve / Slipcase tube | — | E-commerce & Shipping | 160×100×40 |
| `tuck-end-carton` | Reverse Tuck End carton (top tuck front, bottom tuck back + dust flaps) | ECMA A20.20.03.01 | Retail & Cosmetics | 60×40×120 |
| `straight-tuck-end` | Straight Tuck End carton | ECMA A20.20.03.03 | Retail & Cosmetics | 70×50×130 |
| `auto-lock-bottom` | Auto-lock / crash-lock bottom carton | ECMA A60.20 | Retail & Cosmetics | 90×70×120 |
| `snap-lock-bottom` | Snap-lock 1-2-3 bottom carton | ECMA A55.20 | Retail & Cosmetics | 70×70×90 |
| `display-tray` | Open-top display tray (full back wall, low front lip, sloped sides, glued corner tabs) | counter tray | Retail & Cosmetics | 200×150×90 |
| `two-piece-box` | Two-piece lid & base (telescope) — separate tray + lid nets on one sheet | — | Gift & Bakery | 180×120×60 |
| `pillow-box` | Pillow box (curved folds, lens profile, tuck + glue seam) | ECMA F10.10 | Gift & Bakery | 150×80×35 |
| `gable-box` | Gable carry box (pitched roof, back-to-back handle, gable ends, 1-2-3 bottom) | — | Gift & Bakery | 160×90×100 |
| `hexagon-box` | Hexagon gift box (hex tray + lid; W derived = √3/2 · L across corners; tabs on all six edges) | — | Gift & Bakery | 150×90×70 |

**Board presets:** Folding carton 300 gsm `t = 0.4 mm` · Folding carton 350 gsm `t = 0.5 mm` · E-Flute `1.5 mm` · B-Flute `3.0 mm` · C-Flute `4.0 mm` (+ custom `t`).

**Dimensions:** inner vs outer mode · mm / cm / inch · bleed configurable (0–20 mm, default 3).

**Layers:** Cut `#E11D48` solid · Fold/crease `#2563EB` dashed · Bleed `#10B981` dotted · Annotations `#334155` — separate in the UI, and separate `<g id="cut|fold|bleed|annotations">` in SVG, separate colour/stroke in PDF, separate `CUT`/`FOLD`/`BLEED`/`ANNOTATIONS` layers in DXF.

**Box design studio (free, 100% browser-local):**

- **Outside / inside finish** — independent colours for the outside and inside of the board (Kraft / White / Matte Black presets + custom hex picker) and a Matte / Gloss surface switch (gloss adds specular highlights in the 3D renderer).
- **Panel Editor** — every structure exposes its real editable faces from the geometry engine as chips (e.g. Mailer: Bottom, Back, Lid / Top, Front, Left, Right; Tuck carton: Front, Left, Back, Right, Lid / Top, Bottom) and clicking a face on the 2D dieline selects it too. Per face and per side (Outside / Inside) you can set a custom background colour (or inherit the finish), two lines of text (colour, size, bold, left/centre/right) and a local logo/image (scale, X, Y, rotate). Text is laid out upright on the folded box; the 2D dieline shows how it sits on the flat sheet. `Inside Lid` shows through when the box is opened 50 %.
- **Full Sheet tab** — the original whole-sheet artwork upload + 2D overlay / 3D wrap, kept as a separate tab so the two design modes never collide.
- **Save 3D PNG** — free 2× PNG mockup of the current angle, fold amount, finish and panel design, rendered in the browser and downloaded straight away.
- Uploads never leave the device (FileReader / object URLs); the paid SVG / PDF / DXF export stays the clean engineering dieline behind the $7 pass.

**Routes**

- `/` — landing: hero, trust strip, free DIM calculator, 12-structure catalog with category tabs (All / E-commerce & Shipping / Retail & Cosmetics / Gift & Bakery), pricing teaser, FAQ (+ FAQPage JSON-LD)
- `/dim-weight-calculator` — full calculator + 2026 divisor table + sources + FAQ
- `/dielines` — catalog (filter tabs; `?category=` deep link)
- `/dieline/<slug>` — generator (2D + 3D + stats + gated export)
- `/dieline/<slug>/<L>x<W>x<H>[mm|cm|in]` — SEO preset pages (3 per structure, in `sitemap.xml`)
- `/pricing`, `/terms`, `/privacy`, `/thanks`, `/robots.txt`, `/sitemap.xml`

**Pricing (transparent, shown above the fold and in the pay dialog before any download)**

| Tier | Price | What you get |
|---|---|---|
| Free preview | $0 · no account | full DIM calculator, 2D dieline preview, 3D fold preview, **watermarked low-res PNG** |
| Single Dieline Pass | **$7 one-time** | 1 design: 1:1 true-scale SVG + vector PDF + DXF (all formats for that design), dimensions sheet, commercial use |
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
                          AutoCAD R12 DXF (mm, layers), watermarked preview PNG (Pillow)
    store.py              SQLite: orders, passes (SHA-256 hashed tokens), unlocks (design signature per pass)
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
  tests/                  unittest suites + Playwright E2E (tests/e2e.py)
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

**Honest server-side paywall:** `/api/export/<slug>/<fmt>` checks the `pd_pass` HttpOnly cookie (or `X-Pass-Token` header) in the DB; without a valid pass it returns **402 JSON** (`no_pass` / `no_credits` / `pass_expired`) and **no clean file bytes**. The free preview endpoint returns only a watermarked, low-res PNG (with `X-ParcelDie-Preview: watermarked-low-res`); 3D and 2D previews are rendered client-side from the JSON geometry (not print-ready files: no physical dimensions SVG/PDF). Tokens are random `pd_…` strings stored only as SHA-256 hashes.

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

Env vars (see `.env.example`): `PARCELDIE_SITE_URL`, `PARCELDIE_SUPPORT_EMAIL` (**default `support@example.com` is a placeholder — set a real inbox before launch**), `PARCELDIE_DB`, `PARCELDIE_BEHIND_PROXY`, `PARCELDIE_COOKIE_SECURE`, `PARCELDIE_DEMO_CHECKOUT`, `PADDLE_*`, `STRIPE_*`.

## 6. Tests

```bash
# 69 unit tests (stdlib unittest — pytest is not installed in this environment)
python3 -m unittest discover -s tests -p "test_*.py" -v

# Playwright E2E + visual QA (starts the app on 127.0.0.1:5177 with a temp DB)
LD_LIBRARY_PATH=/workspace/local-libs/usr/lib/x86_64-linux-gnu:/workspace/local-libs/lib/x86_64-linux-gnu:$LD_LIBRARY_PATH \
  python3 tests/e2e.py
```

**Last run results**

- `tests/test_geometry.py` (17 tests): 12 structures × 3–4 sizes × 5 boards × inner/outer modes (≈ 600 builds) — finite/positive values, closed cut loops, outline area == Σ face area (±0.5 %), bleed contains cut, hinge endpoints on face boundaries, unique ids, no NaN; inner↔outer round-trip; unit conversion mm/cm/in; thickness effects; hexagon across-flats derivation; validation errors; signature stability; **folded-box bounding-box checks** per structure (closed box = inside + board on every axis, gable roof/handle/gable-end positions, hexagon tabs flush in neighbour wall planes and inside wall height, two-piece lid seated outside base walls, pillow mesh params, mailer slots inside base).
- `tests/test_dimweight.py` (21 tests): every carrier formula incl. rounding rules, USPS 1 ft³ threshold, USPS cubic tiers, Amazon small-standard unit-weight-only, large standard, bulky 2-in minimum, optimizer padding/units/oversize override/validation.
- `tests/test_exports.py` (6 tests): SVG parses as XML with exact mm `width/height` + `viewBox`, layer groups ids/colours, dash patterns on fold/bleed only, path counts; PDF starts `%PDF-`, page 1 MediaBox == flat sheet + 2×margin in mm, page 2 A4, **no raster images embedded**; DXF `HEADER/TABLES/ENTITIES/EOF`, `$INSUNITS=4`, layers CUT/FOLD/BLEED/ANNOTATIONS, every CUT vertex even degree (closed loops), TEXT on annotations; preview PNG valid; bleed 0/5 mm; inch input still outputs mm.
- `tests/test_api.py` (25 tests): all pages 200, 12 SEO structure pages + 36 preset size URLs, sitemap/robots, 12 structures & category tabs on landing, pricing/terms/privacy copy, **no personal info** in any page (owner name/handle/phone fragments asserted absent — the words are split in the test file so it holds no plaintext PII), security headers, API validation errors, free preview header, **unpaid export → 402 for all 12 structures × 3 formats**, forged tokens → 402, bad format/structure, sandbox flag required, single-pass flow (1 credit → 3 formats unlocked → second design 402), pack5 (5 credits → 6th design 402), day30 unlimited + expiry forced in DB → 402 `pass_expired`, token header without cookie, Paddle + Stripe webhook signature verification, idempotency, unconfigured 503.
- `tests/test_panel_design.py` (8 tests): finish / panel-editor / Save 3D PNG markup, panel name maps cover all 12 structures with real geometry face IDs, three-lite keeps outside-inside detection + gloss + upright design basis + PNG exporter, mobile CSS rules.
- `tests/e2e_panel.py` (127 checks, Playwright/Chromium): outside white + inside brand colour, 2D click-to-select, Lid two-line text + logo sliders, Front custom background + text, Inside Lid "Thank you!", 3D 50 % open (inside colour + message, verified by pixel census and a text on/off diff), 3D 100 % closed, gloss highlight diff, Full Sheet tab round trip, free Save 3D PNG download (signature + size + ink pixels), all 12 structures, mobile 390×844 touch targets / 16px inputs / no overflow. Evidence screenshots: `downloads/parceldie-panel-custom-2026-12-23/`.
- `tests/e2e.py` (255 checks, Playwright/Chromium): desktop 1280×800, tablet 768×1024, mobile 390×844 (real mobile emulation): zero console errors, zero page errors, zero failed requests, zero unexpected HTTP errors, no horizontal overflow (checked against `clientWidth` **and** `visualViewport`); DIM calculator live recalculation + deep link into the generator; catalog filters (5/4/3/12); 2D SVG renders, dimension change rebuilds signature, layer toggle hides the CUT group, preset chip resets; 3D canvas non-blank & distinct at 0 % / 50 % / 100 % fold, slider, drag-orbit, materials; **all 12 structures** 3D closed + 2D screens each; hexagon hides W and shows across-flats; unpaid export opens pay dialog → sandbox tier → sandbox confirm → pass badge updates → SVG auto-downloads; PDF & DXF download without a second dialog; free watermarked PNG downloads; pricing sandbox buy; mobile slider + structure select.

## 7. Verification artefacts

- Screenshots: `/workspace/downloads/dieline-mvp-verify/` — `01-desktop-hero-calculator.png`, `02-desktop-mailer-3d-half.png`, `02b-…-3d-flat.png`, `03-desktop-mailer-3d-closed.png`, `04-desktop-dieline-2d.png`, `05-mobile-390.png`, `05b–05e` mobile views, `06-mobile-390-generator.png`, `06b-mobile-390-generator-3d.png`, `07-tablet-768-generator.png`, `07b-tablet-768-landing.png`, `08-desktop-rsc-shipping-2d.png`, `08b-desktop-rsc-shipping-3d.png`, `09-desktop-paywall-sandbox.png`, `10-desktop-pricing.png`, `11-desktop-dim-calculator.png`, `12-desktop-catalog-filter.png`, and `structures/2d-*.png` + `structures/3d-*.png` for all 12 structures.
- Sample export pack: `/workspace/downloads/dieline-mvp-samples/` — `parceldie-mailer-box-200x150x50mm-t1.5.svg|pdf|dxf`, `parceldie-mailer-box-200x150x50mm-PREVIEW-watermarked.png`, `SPEC.txt` (regenerate with `python3 scripts/make_samples.py`).

## 8. Deploy (when approved)

- **Render Blueprint:** `render.yaml` (plan free, `pip install -r requirements.txt`, `gunicorn -c gunicorn.conf.py app:app`, health check `/api/health`, 1 GB disk mounted at `/var/data` for SQLite, `PARCELDIE_BEHIND_PROXY=1`, `PARCELDIE_COOKIE_SECURE=1`).
- **Docker:** `Dockerfile` (python:3.12-slim, gunicorn, `PARCELDIE_DB=/data/parceldie.db`).
- Single worker + threads is intentional (SQLite). Fine for launch traffic; move to Postgres before scaling.

### Connecting real one-time payments (Paddle Billing — recommended for a merchant-of-record global SaaS)

1. Create Paddle Billing (sandbox first) → 3 **one-time** products/prices: `PADDLE_PRICE_SINGLE` ($7), `PADDLE_PRICE_PACK5` ($19), `PADDLE_PRICE_DAY30` ($29). No subscription price!
2. Set env: `PADDLE_API_KEY`, `PADDLE_ENVIRONMENT=sandbox|live`, `PADDLE_CLIENT_TOKEN`, the three price IDs, `PADDLE_WEBHOOK_SECRET`; then set `PARCELDIE_DEMO_CHECKOUT=0`.
3. Webhook destination: `https://<your-domain>/webhooks/paddle` subscribed to `transaction.completed` (signature verified with `Paddle-Signature: ts=…;h1=…`, 5-minute tolerance).
4. `PADDLE_CLIENT_TOKEN` + `Paddle.js` overlay: the server returns `checkout_url = "paddle-overlay:<transaction_id>"` for overlay checkout; the current CSP (`script-src 'self'`) blocks `cdn.paddle.com` — either allow `https://cdn.paddle.com` in the CSP in `app.py` and load Paddle.js, or switch the adapter to `checkout.url` redirect (already supported: pass `checkout_url` in the adapter response).
5. Stripe alternative: `STRIPE_SECRET_KEY`, `STRIPE_PRICE_*`, `STRIPE_WEBHOOK_SECRET` (Checkout `mode=payment`, webhook `checkout.session.completed`).
6. Set `PARCELDIE_SITE_URL` and a real `PARCELDIE_SUPPORT_EMAIL`; re-run the test suite with keys removed for the demo path and once in Paddle sandbox end-to-end.

## 9. Honest limitations (do not oversell)

- **Payment gateway keys are not connected.** All checkout flows in this build are the labelled Demo / Sandbox mode; no money moves. Paddle/Stripe adapter code exists and its webhook verification is unit-tested, but it has never been exercised against a live Paddle/Stripe account.
- **Real physical cut-test still required before commercial mass-production guarantees.** Every export carries the tolerance disclaimer ("always cut a physical white dummy on the production board; flute compression, crease take-up and caliper vary by mill and grain direction"). The 3D previews are kinematic guides.
- Simplified kinematics/approximations (documented in UI copy): auto-lock "crash-lock" bottom diagonals are crease lines only (web panels not animated in 3D); snap-lock locking tabs are approximated; pillow box is a lens-profile approximation of ECMA F10.10 (not the exact arc-length formula); bleed outline is an offset union approximation (not exact Minkowski rounding); hexagon glue tabs fold flat into the neighbouring wall plane and are trimmed to fit the wall height.
- No accounts, no design cloud storage (by design — "no login wall"); unlocks are tied to the pass token/cookie, so on another device the user re-enters the pass (the `/thanks` page reads the pass from the cookie; the token is delivered as `pass_token` in the sandbox-complete response for tests — a production build should email the pass link or let the user copy it from `/thanks`).
- No email delivery is wired (support address is a placeholder; no transactional mail).
- SEO: client-rendered previews (crawlers see content + FAQ JSON-LD); no server-rendered SVG per SEO URL (deliberate — free clean vectors are not shipped).
- Local DIM numbers are list-rate estimates; USPS cubic tier is an indication only (commercial pricing eligibility differs).
- 12 structures cover the highest-demand box types; not included yet: tray with lid window, mailer with magnetic closure, corrugated tray with rolled edges, booklet/hanger cartons, custom DXF importing.

## 10. Launch checklist

- [ ] Approve deploy → Render Blueprint (`render.yaml`) or Docker; set `PARCELDIE_SITE_URL`, real `PARCELDIE_SUPPORT_EMAIL`, `PARCELDIE_COOKIE_SECURE=1`.
- [ ] Check brand/domain availability (USPTO/EUIPO + domain registration) — not done in this run (no spending allowed).
- [ ] Paddle Billing sandbox → create 3 one-time prices → set env → webhook → Paddle.js CSP → test one live-sandbox transaction end-to-end → switch to live keys and `PARCELDIE_DEMO_CHECKOUT=0`.
- [ ] Order one physical sample (mailer 200×150×50 E-flute) from a local print shop to sanity-check knife/crease dimensions.
- [ ] Submit `sitemap.xml`, add `robots.txt` Sitemap URL, Google Search Console.
- [ ] Optional: replace SQLite with Postgres before scaling; add Pass link email on `/thanks`.
