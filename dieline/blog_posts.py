"""ParcelDie DIM SEO blog — 11 decision-grade guides (published 2026-12-28).

Source drafts: products/distribution-sprint-2026-12-26/PARCELDIE_DIM_SEO_5_POSTS.md
(guides 1–5), products/marketing-content-2026-12-28/SEO_DRAFTS_2_LEGAL_VERIFIED.md
(guides 6–7), products/marketing-content-2026-12-28/SEO_DRAFTS_8_9_LEGAL_VERIFIED.md
(guides 8–9) and products/marketing-content-2026-12-28/SEO_DRAFTS_10_11_COSMETICS_BAKERY.md
(guides 10–11: cosmetic serum & dropper boxes / bakery window & cookie boxes —
LEGAL_CHECK_REPORT_10_11.md 170 PASS / 0 FAIL) — legal + number pre-check PASS,
body text copied as verified. Guide 10's Dropper Serum Box is Beta / preview only
(hidden, noindex, paid export disabled) — named in the text, never linked or sold.
(양원님 「ParcelDie 쐐기 적용 설계서」 §4.1 합격 조건 — 계산 전제 명시, 입력값 공개 예시만,
계산기 UTM 링크. 가이드 1~5는 메일러 이중벽 공식 outer_L = cavity_L + 2 × (2t + 2.5t) 적용,
지어낸 절감 사례 금지.)

Every worked example number in the article bodies was checked against the live calculator code
(`dieline/dimweight.py` · `dieline/production_spec.py`) on 2026-12-28. Two draft typos were
corrected against that code:
  * post 3, second example: the box is stated as actual 3 lb, so USPS bills the 3 lb actual weight
    (the draft said "2 lb").
  * post 4, worked example: current-box actual weight is 0.6 lb + 205.8 g estimated tare
    = 1.05 lb (the draft said 1.06 lb).

The pages are English-only SEO content: `/blog` and `/blog/<slug>` ignore the `pd_lang` cookie
(app._want_ko) so a Korean visitor never gets Korean chrome around an English article.
"""
from __future__ import annotations

import json

CALC_UTM = ("https://parceldie.com/dim-weight-calculator"
            "?utm_source=blog&utm_medium=seo&utm_campaign=dim-wedge")
# Templates print calc_utm with Jinja autoescape (raw "&" here becomes "&amp;" in the HTML).

DISCLAIMER = ("Estimates use the published 2026 carrier divisor and rounding rules shown with each "
              "result. Your actual rate depends on your carrier contract, zone and service. "
              "The carrier's own rate guide always wins.")

INDEX_TITLE = "ParcelDie Guides — DIM Weight, Rounding & Packaging Dieline Sizing (2026)"
INDEX_DESC = ("Eleven worked guides to 2026 dimensional weight and packaging: carrier divisors and "
              "rounding rules, ceiling-rounding thresholds, UPS vs FedEx vs USPS vs DHL vs Amazon FBA, "
              "UPS Retail vs Daily rate divisors (166 vs 139), FedEx divisor calculation examples, "
              "e-commerce box sizing for Shopify and Amazon FBA, how to stop paying for air in "
              "shipping boxes, the FEFCO 0427 mailer double-wall outside formula, cosmetic serum "
              "carton sizing (tuck-end clearances, board grades, neck inserts) and bakery window box "
              "geometry (Cookie Window Carton windows, bridge margins, grease-resistant board notes).")
INDEX_HEADLINE = "DIM weight & right-sized box guides"
INDEX_LEDE = ("Eleven worked guides to dimensional weight and packaging in 2026: the divisor and "
              "rounding rules for UPS, FedEx, USPS, DHL Express and Amazon FBA, the inch thresholds "
              "that change the bill, UPS Retail vs Daily rate divisors, FedEx divisor calculation "
              "examples, Shopify and Amazon FBA box sizing, how to stop paying for air in shipping "
              "boxes, the FEFCO 0427 mailer double-wall formula, cosmetic serum carton sizing with "
              "tuck-end clearances and neck inserts, and bakery window box geometry and bridge notes. "
              "Every worked example is labelled Example with made-up inputs — no invented case studies.")

# Verified, sellable structures cross-linked from every guide (mailer-box FEFCO 0427 and
# rsc-shipping-box FEFCO 0201 — both verified in production_spec).
STRUCTURE_LINKS = [
    {"slug": "mailer-box", "label": "Mailer Box · FEFCO 0427", "code": "FEFCO 0427"},
    {"slug": "rsc-shipping-box", "label": "RSC Shipping Box · FEFCO 0201", "code": "FEFCO 0201"},
]

# Primary sources — the same five links as the calculator page's "Primary sources" row.
SOURCES = [
    {"label": "UPS 2026 Rate &amp; Service Guide — package dimensions &amp; weight",
     "href": "https://www.ups.com/us/en/support/shipping-support/shipping-costs-rates/shipping-dimensions-weight.page"},
    {"label": "FedEx Service Guide 2026 — what is dimensional weight",
     "href": "https://www.fedex.com/en-us/shipping/packaging/what-is-dimensional-weight.html"},
    {"label": "USPS DMM 123 / Postal Bulletin 22705 (effective 12 Jul 2026)",
     "href": "https://pe.usps.com/text/dmm300/123.htm"},
    {"label": "DHL Express US Service &amp; Rate Guide 2026 — weight &amp; dimensions",
     "href": "https://www.dhl.com/discover/en-gb/ship-with-dhl/products-and-services/weight-and-dimensions"},
    {"label": "Amazon Seller Central — product size tiers",
     "href": "https://sellercentral.amazon.com/help/hub/reference/G53Z9R753GDCS7MS"},
]

DATE = "2026-12-28"

POSTS = [
    {
        "slug": "dimensional-weight-calculator-right-size-box",
        "number": 1,
        "eyebrow": "Guide 1 of 11 · DIM weight calculator",
        "crumb": "Dimensional weight calculator",
        "card_title": "Dimensional weight calculator: find the box size that drops your billable weight",
        "title": "Dimensional weight calculator: find the box size that drops your billable weight",
        "meta_title": "DIM Weight Calculator: Find the Box That Drops Your Bill",
        "meta_desc": ("Enter product size, current box and carrier. Free: billable weight before and "
                      "after and weight saved. Exact right-sized size + 1:1 dieline: $5 pass."),
        "keywords": ["dimensional weight calculator", "dim weight calculator 2026", "box size calculator shipping",
                     "billable weight calculator", "right-size shipping box"],
        "date": DATE, "reading_time": "6 min read",
        "related": ["mailer-box-1-inch-too-big-ceiling-rounding",
                    "ups-vs-fedex-vs-usps-dimensional-weight-same-box",
                    "mailer-box-outside-dimensions-double-wall-dim-weight"],
        "faqs": [
            ("What is the difference between DIM weight and billable weight?",
             "DIM weight is volume ÷ divisor. Billable weight is the greater of DIM weight and actual "
             "(rounded) weight. A 0.8 lb product in a big box is billed at the DIM weight."),
            ("Which divisor should I use?",
             "Use the published one for your service from the table above (139 in³/lb for UPS Daily, "
             "FedEx and USPS; 166 for UPS Retail; 5,000 cm³/kg for DHL Express and Amazon FBA), or "
             "enter your contract divisor as a custom value."),
            ("Why does the calculator use outside dimensions?",
             "Because carriers measure the outside of the parcel, tape included. Entering inside "
             "dimensions understates volume and billable weight."),
            ("Why is my invoice different from the estimate?",
             "Carrier scans, negotiated divisors, zone and service can all differ. The estimate is the "
             "published list-rate formula; your rate card wins."),
            ("Is the saving guaranteed?",
             "No. It is an estimate built from the numbers you entered and your own rate. Verify with "
             "your carrier rate card before relying on it."),
        ],
    },
    {
        "slug": "mailer-box-1-inch-too-big-ceiling-rounding",
        "number": 2,
        "eyebrow": "Guide 2 of 11 · Ceiling rounding",
        "crumb": "Mailer box 1 inch too big",
        "card_title": "Your mailer box is 1 inch too big: how ceiling rounding raises your shipping bill",
        "title": "Your mailer box is 1 inch too big: how ceiling rounding raises your shipping bill",
        "meta_title": "Mailer Box 1 Inch Too Big? How Ceiling Rounding Adds a Pound",
        "meta_desc": ("Each outer side is rounded UP to the next whole inch before DIM weight is "
                      "calculated. A 9.2 in side becomes 10 in. See the math and how to drop a pound."),
        "keywords": ["mailer box too big", "dimensional weight rounding", "ceiling rounding shipping",
                     "139 divisor thresholds", "box size shipping cost"],
        "date": DATE, "reading_time": "5 min read",
        "related": ["dimensional-weight-calculator-right-size-box",
                    "mailer-box-outside-dimensions-double-wall-dim-weight"],
        "faqs": [
            ("Is ceiling rounding really \"up to the next inch\" on every side?",
             "For UPS Daily/Retail, FedEx and USPS (above 1 ft³), yes — each side is rounded up before "
             "the volume is multiplied. DHL Express and Amazon FBA do not round dimensions."),
            ("My box is 13.2 in long. Is it billed as 14 in?",
             "Yes, under a carrier that rounds dimensions. 13.2 in → 14 in."),
            ("Do I round the weight too?",
             "Yes — billable weight is rounded up to the next whole lb (UPS/FedEx/USPS/FBA) or the next "
             "0.5 kg (DHL Express)."),
            ("Does the inside size matter at all?",
             "Only to make sure the product and cushion fit. The carrier bills the outside."),
            ("Is the saving guaranteed?",
             "No. Estimates use the published divisor and rounding rule; your contract, zone and "
             "service can differ."),
        ],
    },
    {
        "slug": "ups-vs-fedex-vs-usps-dimensional-weight-same-box",
        "number": 3,
        "eyebrow": "Guide 3 of 11 · Carrier comparison",
        "crumb": "UPS vs FedEx vs USPS DIM weight",
        "card_title": "UPS vs FedEx vs USPS dimensional weight: same box, different billable weight",
        "title": "UPS vs FedEx vs USPS dimensional weight: same box, different billable weight",
        "meta_title": "UPS vs FedEx vs USPS DIM Weight: Same Box, Different Bill",
        "meta_desc": ("A 12×10×8 in box with 3 lb actual weight: UPS Daily and FedEx bill 7 lb, UPS "
                      "Retail 6 lb, USPS bills actual weight under 1 ft³. 2026 divisors and rounding."),
        "keywords": ["ups vs fedex vs usps dimensional weight", "dimensional weight comparison",
                     "usps dim weight 2026", "ups retail 166", "carrier divisor comparison"],
        "date": DATE, "reading_time": "6 min read",
        "related": ["dimensional-weight-calculator-right-size-box",
                    "right-size-amazon-fba-box-product-size-cushion"],
        "faqs": [
            ("Does USPS use dimensional weight?",
             "Yes — since 12 July 2026 USPS uses a 139 divisor for Priority Mail, Priority Mail Express, "
             "Ground Advantage and Parcel Select, but only for parcels larger than 1,728 in³ (1 ft³). "
             "Below that you pay actual weight."),
            ("What is UPS Retail's 166 divisor?",
             "The published divisor for UPS Retail Rates (US domestic counter rates): 166 in³/lb "
             "(6,000 cm³/kg). UPS Daily Rates use 139."),
            ("Does FedEx use the same divisor as UPS?",
             "For US Express & Ground, yes: 139 in³/lb with each side rounded up to the next whole inch."),
            ("How is Amazon FBA different?",
             "FBA uses 139 in³/lb with no dimension rounding and 1 lb steps; small standard items "
             "(≤15 × 12 × 0.75 in and ≤16 oz) use unit weight only, and larger tiers use the greater of "
             "unit and DIM weight."),
            ("Why does my invoice not match any of these?",
             "Carrier scans, negotiated divisors, zone and service can differ. The estimate is the "
             "published list-rate formula; the carrier's own guide wins."),
        ],
    },
    {
        "slug": "right-size-amazon-fba-box-product-size-cushion",
        "number": 4,
        "eyebrow": "Guide 4 of 11 · Amazon FBA",
        "crumb": "Right-size your Amazon FBA box",
        "card_title": "Right-size your Amazon FBA box: product size + cushion → smallest box that fits",
        "title": "Right-size your Amazon FBA box: product size + cushion → smallest box that fits",
        "meta_title": "Right-Size Your Amazon FBA Box: Product + Cushion → Smallest",
        "meta_desc": ("FBA bills the greater of unit weight and DIM weight at ÷139 with no dimension "
                      "rounding. Product size + cushion per side → the smallest box that fits."),
        "keywords": ["amazon fba box size calculator", "fba dimensional weight", "fba box size tiers",
                     "smallest box for fba", "cushion per side"],
        "date": DATE, "reading_time": "6 min read",
        "related": ["dimensional-weight-calculator-right-size-box",
                    "mailer-box-outside-dimensions-double-wall-dim-weight"],
        "faqs": [
            ("Does Amazon FBA round box dimensions?",
             "No. The FBA profile uses the exact outside size (139 in³/lb) and rounds the weight up to "
             "the next whole lb."),
            ("What is the smallest FBA box size?",
             "There is no fixed minimum size — the smallest box is the tightest box of the structure you "
             "pick that holds your product plus the cushion you need per side, measured on the outside. "
             "The exact size is unlocked with the $5 pass."),
            ("When does DIM weight not apply on FBA?",
             "For small standard items (≤15 × 12 × 0.75 in and ≤16 oz), fees use unit weight only."),
            ("What cushion should I enter?",
             "0 mm bare · 2–5 mm tissue/poly mailer · 5–10 mm bubble wrap or paper fill · 25–50 mm foam "
             "or fragile glassware. Per side."),
            ("Is the savings estimate guaranteed?",
             "No. It is an estimate from the numbers you entered and your own rate. Check the current "
             "FBA fee schedule and your product size tier."),
        ],
    },
    {
        "slug": "mailer-box-outside-dimensions-double-wall-dim-weight",
        "number": 5,
        "eyebrow": "Guide 5 of 11 · Mailer outside dimensions",
        "crumb": "Mailer box outside dimensions",
        "card_title": "Mailer box outside dimensions: why double walls change your DIM weight",
        "title": "Mailer box outside dimensions: why double walls change your DIM weight",
        "meta_title": "Mailer Box Outside Size: Why Double Walls Change DIM Weight",
        "meta_desc": ("A FEFCO 0427 mailer has a rolled double side wall, so its outside length grows "
                      "more than the width and height — and can round up into the next billed pound."),
        "keywords": ["mailer box outside dimensions", "mailer box dimensional weight",
                     "fefco 0427 dimensions", "double wall mailer box", "dieline outside size"],
        "date": DATE, "reading_time": "6 min read",
        "related": ["dimensional-weight-calculator-right-size-box",
                    "right-size-amazon-fba-box-product-size-cushion"],
        "faqs": [
            ("Why is a mailer's outside longer than the inside plus two board thicknesses?",
             "Because the side wall is rolled double — the outer liner, a roll gap and the inner liner "
             "stack across the length, so the outside length grows by more than twice the board "
             "thickness."),
            ("What is the roll gap in the FEFCO 0427 mailer?",
             "The allowance built into the rolled side wall between the inner and outer liner that the "
             "fold needs. It scales with the board thickness."),
            ("Can I use B-flute or C-flute for a mailer?",
             "B-flute (3 mm) is allowed with a warning — the thicker rolled wall adds more to the outer "
             "length. C-flute (4 mm) double-wall mailers are not a supported build; use an RSC box."),
            ("Does this affect DHL Express or Amazon FBA the same way?",
             "Yes for the outside size — both measure the outer volume and use 5,000 cm³/kg "
             "(139 in³/lb). They just don't round dimensions, so the effect appears at weight steps "
             "rather than inch boundaries."),
            ("Do I need a dummy?",
             "Yes. Cut a physical dummy with your actual board and tolerance before ordering a run."),
        ],
    },
    {
        "slug": "how-to-stop-paying-for-air-in-shipping-boxes",
        "number": 6,
        "eyebrow": "Guide 6 of 11 · Stop paying for air",
        "crumb": "Stop paying for air",
        "card_title": "How to Stop Paying for Air in Shipping Boxes",
        "title": "How to Stop Paying for Air in Shipping Boxes",
        "meta_title": "How to Stop Paying for Air in Shipping Boxes",
        "meta_desc": ("Paying carriers to ship empty space? Learn how DIM weight works (139 divisor, "
                      "round-up rules) and how to audit your box sizes to cut billable weight."),
        "keywords": ["how to stop paying for air in shipping boxes", "dimensional weight",
                     "dim weight divisor 139", "shipping box too big", "reduce billable weight"],
        "date": DATE, "reading_time": "5 min read",
        "related": ["mailer-box-1-inch-too-big-ceiling-rounding",
                    "dimensional-weight-calculator-right-size-box",
                    "fedex-dim-divisor-calculation-examples-ecommerce"],
        "faqs": [
            ("What is the 2026 DIM divisor for UPS and FedEx?",
             "For US domestic shipments, UPS Daily Rates and FedEx Express & Ground use a standard "
             "commercial DIM divisor of 139 when measuring in inches (UPS Retail counter rates use 166)."),
            ("Do carriers round box dimensions before calculating DIM weight?",
             "UPS Daily, UPS Retail and FedEx round each outside measurement up to the next whole inch "
             "before multiplying. USPS applies DIM weight and the same inch rounding only above "
             "1,728 in³ / 1 ft³; DHL Express and Amazon FBA do not round dimensions."),
            ("How is billable weight decided?",
             "Billable weight is the greater of actual weight (also rounded up) and DIM weight. A 1 lb "
             "item in a box whose DIM weight works out to 3.4 lb is billed at the 4 lb rate."),
            ("Does shrinking a box by one inch always lower the DIM charge?",
             "No. Dropping even one inch reduces the box's cubic volume, but it lowers your billable "
             "DIM weight only when that inch crosses a carrier rounding threshold — an inch that stays "
             "inside the same threshold saves nothing."),
            ("How many box structures does ParcelDie show, and how much is a Single Dieline Pass?",
             "ParcelDie's public catalog shows 29 box structures with free 2D/3D previews: 16 verified "
             "FEFCO/ECMA-coded designs available for a paid export, and 13 Beta preview-only structures. "
             "The Single Dieline Pass is a $5 Launch Event one-time payment for one design (SVG, PDF, DXF "
             "and AI, 1:1 scale) — no subscription."),
        ],
    },
    {
        "slug": "fedex-dim-divisor-calculation-examples-ecommerce",
        "number": 7,
        "eyebrow": "Guide 7 of 11 · FedEx DIM examples",
        "crumb": "FedEx DIM divisor examples",
        "card_title": "FedEx DIM Divisor Calculation Examples for E-Commerce Sellers",
        "title": "FedEx DIM Divisor Calculation Examples for E-Commerce Sellers",
        "meta_title": "FedEx DIM Divisor Calculation Examples for E-Commerce Sellers",
        "meta_desc": ("Worked FedEx DIM divisor examples (139 in³/lb, each side rounded up to the next "
                      "whole inch): a 14×12×10 in box bills 13 lb; a tight 6×6×6 in box bills 5 lb."),
        "keywords": ["fedex dim divisor calculation examples ecommerce", "fedex dim weight",
                     "139 divisor", "fedex dimensional weight example", "billable weight calculation"],
        "date": DATE, "reading_time": "5 min read",
        "related": ["ups-vs-fedex-vs-usps-dimensional-weight-same-box",
                    "dimensional-weight-calculator-right-size-box",
                    "how-to-stop-paying-for-air-in-shipping-boxes"],
        "faqs": [
            ("What DIM divisor does FedEx use for US domestic shipments?",
             "For US domestic shipments, FedEx Express & Ground uses a standard commercial DIM divisor "
             "of 139 when measurements are taken in inches. (UPS Daily Rates use 139 as well; UPS Retail "
             "counter rates use 166.)"),
            ("How does FedEx round box dimensions and weight?",
             "FedEx rounds each outside measurement up to the next whole inch before multiplying, then "
             "rounds the weight up: fractions of a pound are rounded up to the next whole pound. "
             "Billable weight is the greater of actual weight and DIM weight."),
            ("What is the billable weight for a 14 × 12 × 10 in box weighing 1.5 lbs?",
             "14 × 12 × 10 = 1,680 cubic inches; 1,680 ÷ 139 = 12.09 lbs (12.086 before rounding). The "
             "DIM result rounds up to 13 lbs; actual weight 1.5 lbs rounds to 2 lbs; the greater is 13 lbs."),
            ("What is the billable weight for a 6 × 6 × 6 in box weighing 4.2 lbs?",
             "6 × 6 × 6 = 216 cubic inches; 216 ÷ 139 = 1.55 lbs (1.554 before rounding). DIM weight "
             "1.55 lbs rounds to 2 lbs; actual weight 4.2 lbs rounds up to 5 lbs; the greater is 5 lbs."),
            ("How can I reduce DIM weight under the 139 divisor?",
             "Measure your products with interior void fill included, then select the tightest possible "
             "box, and never order bulk structural cartons without testing the dimensional impact first."),
            ("What does the $5 Single Dieline Pass include?",
             "The Single Dieline Pass costs $5 (Launch Event price for purchases completed through "
             "24 January 2027, UTC; a regional discount is applied automatically at checkout by billing "
             "country, and the exact price is shown before you pay), unlocks one design in SVG, PDF, "
             "DXF and AI at 1:1 scale, and there are no subscriptions or recurring fees."),
        ],
    },
    {
        "slug": "ups-retail-vs-daily-rate-dim-divisor-139-vs-166",
        "number": 8,
        "eyebrow": "Guide 8 of 11 · UPS Retail vs Daily divisor",
        "crumb": "UPS Retail vs Daily divisor",
        "card_title": "UPS Retail vs Daily Rate DIM Weight Divisor (Daily 139 vs Retail 166): Which One Are You Actually Paying?",
        "title": "UPS Retail vs Daily Rate DIM Weight Divisor (Daily 139 vs Retail 166): Which One Are You Actually Paying?",
        "meta_title": "UPS Retail vs Daily Rate DIM Weight Divisor (Daily 139 vs Retail 166): Which One Are You Actually Paying?",
        "meta_desc": ("UPS Retail Rates use a 166 DIM divisor; UPS Daily Rates use 139. See the same "
                      "15×10×7 in box billed at 7 lb vs 8 lb, plus the rounding rules."),
        "keywords": ["ups retail vs daily rate dim divisor 139 vs 166", "ups dim divisor", "ups retail 166",
                     "ups daily 139", "dimensional weight ups retail vs daily"],
        "date": DATE, "reading_time": "5 min read",
        "related": ["ups-vs-fedex-vs-usps-dimensional-weight-same-box",
                    "mailer-box-1-inch-too-big-ceiling-rounding",
                    "fedex-dim-divisor-calculation-examples-ecommerce"],
        "faqs": [
            ("What DIM divisor does UPS Retail use vs UPS Daily Rates?",
             "UPS Retail Rates (US domestic counter rates) use a 166 divisor; UPS Daily Rates use 139. "
             "Because 166 divides the same volume into fewer pounds, the same box gets a lower DIM "
             "weight under the Retail divisor — but the two are separate rate schedules, so compare "
             "the full rate in the current UPS rate guide."),
            ("Which divisor gives the higher DIM weight, 139 or 166?",
             "139 does. A 15 × 10 × 7 in box (1,050 in³) works out to 6.33 lb under 166, which rounds "
             "up to 7 lb, and 7.55 lb under 139, which rounds up to 8 lb."),
            ("How does UPS round box dimensions and weight for DIM weight?",
             "Under UPS Daily and Retail rules, each outside measurement is rounded up to the next "
             "whole inch before multiplying, the DIM result is rounded up to the next whole pound, "
             "and billable weight is the greater of actual weight (also rounded up) and DIM weight."),
            ("Does shaving an inch off a box always lower my UPS bill?",
             "No. Removing an inch lowers the billable weight only when the smaller volume crosses a "
             "weight threshold. A 13 × 11 × 8 in box bills 9 lb at the 139 divisor; trimming to "
             "13 × 11 × 7 in bills 8 lb, and 13 × 11 × 6 in bills 7 lb. The dollar saving depends on "
             "your rate, zone and service."),
            ("Are the worked examples a quote from UPS?",
             "No. The examples use made-up inputs and the published 2026 divisor and rounding rules. "
             "Your actual rate depends on your carrier contract, zone and service, and the carrier's "
             "own rate guide always wins."),
            ("What does the $5 Single Dieline Pass include?",
             "The Single Dieline Pass is a $5 Launch Event one-time payment for one design (SVG, PDF, "
             "DXF and AI at 1:1 scale; commercial use licence included) — no subscription. It applies "
             "to purchases completed through 24 January 2027 (UTC); a regional discount is applied "
             "automatically at checkout by billing country, and your exact price is shown before you pay."),
        ],
    },
    {
        "slug": "ecommerce-box-sizing-guide-right-size-shopify-amazon",
        "number": 9,
        "eyebrow": "Guide 9 of 11 · E-commerce box sizing",
        "crumb": "E-commerce box sizing",
        "card_title": "E-Commerce Box Sizing Guide: How to Pick the Right-Sized Box for Shopify & Amazon FBA",
        "title": "E-Commerce Box Sizing Guide: How to Pick the Right-Sized Box for Shopify & Amazon FBA",
        "meta_title": "E-Commerce Box Sizing Guide: How to Pick the Right-Sized Box for Shopify & Amazon FBA",
        "meta_desc": ("How to right-size boxes for Shopify D2C and Amazon FBA: DIM breakpoints, void "
                      "fill, cushioning rules of thumb and FEFCO 0201 vs 0427 vs ECMA folding cartons."),
        "keywords": ["ecommerce box sizing guide right size shopify amazon", "shopify box size",
                     "amazon fba box sizing", "fefco 0201 vs 0427", "box size for ecommerce shipping"],
        "date": DATE, "reading_time": "6 min read",
        "related": ["right-size-amazon-fba-box-product-size-cushion",
                    "mailer-box-outside-dimensions-double-wall-dim-weight",
                    "dimensional-weight-calculator-right-size-box"],
        "faqs": [
            ("What box sizes trigger DIM weight for Shopify and Amazon FBA orders?",
             "It depends on the carrier. UPS Daily and FedEx use 139 in³/lb and round each outer side "
             "up to the next whole inch; UPS Retail uses 166; USPS applies DIM (139) only above "
             "1,728 in³ (1 ft³); DHL Express and Amazon FBA do not round dimensions. Billable weight "
             "is the greater of actual weight (rounded up) and DIM weight — fractional pounds are "
             "rounded up to the next whole pound."),
            ("How much cushion should I leave around a product?",
             "As a rule of thumb — not a carrier or FEFCO standard — many packers use 25–50 mm "
             "(about 1–2 in) of foam or equivalent per side for fragile glassware. The smallest box "
             "still has to fit the product with its cushioning."),
            ("Is there an official void fill percentage rule?",
             "No. There is no official carrier void fill percentage rule — a snug fit is the "
             "practical target. If every order needs a thick layer of void fill just to stop the "
             "product moving, the carton is probably too large."),
            ("What is the difference between FEFCO 0201 and FEFCO 0427?",
             "FEFCO 0201 is the regular slotted container (RSC): one blank with top and bottom flaps "
             "that usually needs tape to seal. FEFCO 0427 is a one-piece, glue-free die-cut mailer "
             "with rolled double side walls, a hinged lid and a front tuck flap with lock ears; it "
             "generally uses more board per box and may cost more — ask your converter."),
            ("Can a folding carton ship on its own?",
             "Usually not. Folding cartons (ECMA styles such as the Reverse Tuck End Carton, "
             "ECMA A20.20.03.01) have less drop protection than corrugated and most are not designed "
             "to ship alone as a parcel. Test before relying on one as the only shipper, or place it "
             "in an outer corrugated box such as an RSC."),
            ("Does right-sizing a box guarantee lower shipping costs?",
             "No. Right-sizing can lower billable weight, cut void fill and reduce waste, but the "
             "dollar saving depends on your carrier rate, zone and service. Estimates use the "
             "published 2026 carrier divisor and rounding rules shown with each result, and the "
             "carrier's own rate guide always wins."),
            ("What does the $5 Single Dieline Pass include?",
             "The Single Dieline Pass is a $5 Launch Event one-time payment for one design (SVG, PDF, "
             "DXF and AI at 1:1 scale; commercial use licence included) — no subscription. It applies "
             "to purchases completed through 24 January 2027 (UTC); a regional discount is applied "
             "automatically at checkout by billing country, and your exact price is shown before you pay."),
        ],
    },
    {
        "slug": "cosmetic-serum-dropper-box-dieline-guide",
        "number": 10,
        "eyebrow": "Guide 10 of 11 · Cosmetic serum & dropper boxes",
        "crumb": "Cosmetic serum box dieline guide",
        "card_title": "Cosmetic Serum & Dropper Box Dieline Guide: Sizing Neck Inserts, Board Grades, and Tuck-End Clearances",
        "title": "Cosmetic Serum & Dropper Box Dieline Guide: Sizing Neck Inserts, Board Grades, and Tuck-End Clearances",
        "meta_title": "Cosmetic Serum & Dropper Box Dieline Guide: Sizing Neck Inserts, Board Grades, and Tuck-End Clearances",
        "meta_desc": ("How to size a cosmetic serum or dropper box: reverse vs straight tuck end, neck-lock "
                      "and tray insert math, 300–400 gsm board calipers and a worked DIM example."),
        "keywords": ["cosmetic serum box dieline guide", "dropper box dieline", "serum carton dimensions",
                     "tuck end carton clearance", "neck lock insert", "folding carton board grades"],
        "date": DATE, "reading_time": "7 min read",
        "related": ["ecommerce-box-sizing-guide-right-size-shopify-amazon",
                    "mailer-box-outside-dimensions-double-wall-dim-weight",
                    "dimensional-weight-calculator-right-size-box"],
        "faqs": [
            ("What size is a cosmetic serum box?",
             "There is no single standard size. ParcelDie's Reverse Tuck End Carton presets start at "
             "60 × 40 × 120 mm (cavity) and run to 120 × 70 × 180 mm; the Straight Tuck End Carton "
             "presets run 70 × 50 × 130 mm to 110 × 50 × 170 mm. Size the cavity from your bottle: "
             "widest point × height with cap, plus the clearance you want per side."),
            ("What is the difference between a reverse tuck end and a straight tuck end carton?",
             "Both are glued four-panel folding cartons. On a reverse tuck end (ECMA A20.20.03.01) the "
             "top tuck is on the front panel and the bottom tuck is on the back, so blanks nest "
             "head-to-tail. On a straight tuck end (ECMA A20.20.03.03) both tucks hinge on the front "
             "panel, leaving a clean uninterrupted back face."),
            ("Does ParcelDie have a dropper bottle box with a neck-lock insert?",
             "ParcelDie has a Dropper Serum Box structure with a built-in neck-lock flap, but it is "
             "Beta / preview only: it has no verified FEFCO/ECMA code, is hidden from the public "
             "catalog (direct URL only, noindex), and its paid export is disabled. Free 2D/3D preview "
             "only. For a paid, verified serum carton use the Reverse Tuck End Carton "
             "(ECMA A20.20.03.01) or the Straight Tuck End Carton (ECMA A20.20.03.03)."),
            ("How do I size a neck insert for a serum bottle?",
             "Measure the bottle where the insert will hold it and choose your own play, then check it "
             "on a dummy. In ParcelDie's insert engine, a tray insert's base is the box cavity minus "
             "2 × clearance (default 1.0 mm per side), with a 3.0 mm edge margin and a 3.0 mm web "
             "between cavities — on a 60 × 40 mm carton that leaves a single circular cavity up to "
             "Ø 29 mm."),
            ("What board grade should I use for a serum carton?",
             "ParcelDie's folding-carton presets are 300 gsm (0.40 mm), 350 gsm (0.50 mm) and 400 gsm "
             "(0.55 mm); 350 gsm is the default board for the tuck cartons. Caliper varies by mill, so "
             "measure your production board and enter its measured thickness. Heavier glass bottles "
             "usually go in an Auto-Lock Bottom Box (ECMA A60.20.00.03) or Snap-Lock / 1-2-3 Bottom "
             "Box (ECMA A55.20.01.03)."),
            ("What does the $5 Single Dieline Pass include?",
             "The Single Dieline Pass is a $5 Launch Event one-time payment for one design (SVG, PDF, "
             "DXF and AI at 1:1 scale; commercial use licence included) — no subscription. It applies "
             "to purchases completed through 24 January 2027 (UTC); a regional discount is applied "
             "automatically at checkout by billing country, and your exact price is shown before you "
             "pay. Always cut a physical dummy on your production board before ordering a production run."),
        ],
    },
    {
        "slug": "bakery-window-cookie-treat-box-dieline-guide",
        "number": 11,
        "eyebrow": "Guide 11 of 11 · Bakery window & cookie boxes",
        "crumb": "Bakery window box dieline guide",
        "card_title": "Bakery Window Cookie & Treat Box Dieline Guide: Right-Sizing, Window Bridge Strength, and Grease-Resistant Board Notes",
        "title": "Bakery Window Cookie & Treat Box Dieline Guide: Right-Sizing, Window Bridge Strength, and Grease-Resistant Board Notes",
        "meta_title": "Bakery Window Cookie & Treat Box Dieline Guide: Right-Sizing, Window Bridge Strength, and Grease-Resistant Board Notes",
        "meta_desc": ("How to size bakery window boxes: Cookie Window Carton window geometry, bridge "
                      "margins, board calipers and worked DIM examples for cookie, flip-top and gable boxes."),
        "keywords": ["bakery window box dieline guide", "cookie box dieline", "cookie window carton",
                     "window bakery box", "bakery box sizing", "grease resistant board bakery"],
        "date": DATE, "reading_time": "7 min read",
        "related": ["mailer-box-outside-dimensions-double-wall-dim-weight",
                    "mailer-box-1-inch-too-big-ceiling-rounding",
                    "ecommerce-box-sizing-guide-right-size-shopify-amazon"],
        "faqs": [
            ("What is the Cookie Window Carton, and is it verified?",
             "Cookie Window Carton (ECMA A20.20.03.01) is a verified ParcelDie structure: a reverse "
             "tuck end bakery carton with a built-in arched window on the front panel and a second "
             "arched window on the top closure. Default cavity 200 × 75 × 55 mm in 350 gsm board; "
             "presets run from 180 × 68 × 48 mm to 260 × 95 × 70 mm. Its paid 1:1 export is enabled "
             "because its FEFCO/ECMA code is verified."),
            ("How big are the windows on the Cookie Window Carton?",
             "Front window: 0.80 × (L + t) wide by 0.70 × (H + t) tall — 160.4 × 38.85 mm on the "
             "200 × 75 × 55 mm default at 350 gsm. Top window: at most 0.72 × (L + t) wide, capped to "
             "(L + t) − 2 × dust-flap depth − 6 mm, and 0.62 × W tall — 104.5 × 46.5 mm on the same "
             "default. The top window stops 3.0 mm short of each top dust flap so the flaps never show "
             "behind it."),
            ("Which bakery boxes can take a window?",
             "Eleven verified ParcelDie structures offer the window option (rect, circle or oval; "
             "small, medium or large): mailer box, reverse tuck end carton, straight tuck end carton, "
             "RSC shipping box, auto-lock bottom box, snap-lock bottom box, flip-top box (FEFCO 0426), "
             "gable box (FEFCO 0217), two-piece box, drawer box and sleeve box. The Cookie Window "
             "Carton has its two arched windows built in."),
            ("What is a window bridge?",
             "The bridge is the solid board left between the window cut and the panel edge, crease or "
             "another cut-out. ParcelDie keeps a 3.0 mm minimum margin for preset option windows and "
             "builds the Cookie Window Carton's bridges into the formula: 0.14 × (H + t) top, "
             "0.16 × (H + t) bottom and 0.10 × (L + t) per side. The generator is a geometry check, "
             "not a strength test — cut a physical dummy with your production board."),
            ("Does ParcelDie have a grease-resistant board option?",
             "No. ParcelDie's board presets are caliper choices for drawing the dieline (folding "
             "carton 300 / 350 / 400 gsm and E / B / C / BC flute). For greasy cookies or pastries, ask "
             "your converter about a grease-resistant board, barrier coating or liner sheet, and the "
             "food-contact declaration for your market."),
            ("What does the $5 Single Dieline Pass include?",
             "The Single Dieline Pass is a $5 Launch Event one-time payment for one design (SVG, PDF, "
             "DXF and AI at 1:1 scale; commercial use licence included) — no subscription. It applies "
             "to purchases completed through 24 January 2027 (UTC); a regional discount is applied "
             "automatically at checkout by billing country, and your exact price is shown before you "
             "pay. Always cut a physical dummy on your production board before ordering a production run."),
        ],
    },
]

for _p in POSTS:
    _p["body_template"] = "blog/%s.html" % _p["slug"]
    _p["url"] = "/blog/%s" % _p["slug"]

POST_BY_SLUG = {p["slug"]: p for p in POSTS}
SLUGS = tuple(p["slug"] for p in POSTS)


def get_post(slug: str):
    return POST_BY_SLUG.get(slug)


def card_list():
    """Compact cards for the /blog index and the /dim-weight-calculator teaser row."""
    return [{"slug": p["slug"], "url": p["url"], "number": p["number"], "eyebrow": p["eyebrow"],
             "card_title": p["card_title"], "title": p["title"], "meta_desc": p["meta_desc"],
             "reading_time": p["reading_time"]} for p in POSTS]


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2).replace("</", "<\\/")


def _breadcrumb(post, base: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": base + "/"},
            {"@type": "ListItem", "position": 2, "name": "Guides", "item": base + "/blog"},
            {"@type": "ListItem", "position": 3, "name": post["title"], "item": base + post["url"]},
        ],
    }


def post_jsonld(post, base: str) -> list[str]:
    """JSON-LD blocks for one article: Article + BreadcrumbList + FAQPage (when FAQs exist)."""
    base = base.rstrip("/")
    url = base + post["url"]
    article = {
        "@context": "https://schema.org",
        "@type": "Article",
        "headline": post["title"],
        "description": post["meta_desc"],
        "datePublished": post["date"],
        "dateModified": post["date"],
        "inLanguage": "en",
        "author": {"@type": "Organization", "name": "ParcelDie", "url": base + "/"},
        "publisher": {"@type": "Organization", "name": "ParcelDie", "url": base + "/"},
        "mainEntityOfPage": {"@type": "WebPage", "@id": url},
        "keywords": ", ".join(post["keywords"]),
        "isAccessibleForFree": True,
    }
    blocks = [_dumps(article), _dumps(_breadcrumb(post, base))]
    if post.get("faqs"):
        faq = {
            "@context": "https://schema.org",
            "@type": "FAQPage",
            "mainEntity": [
                {"@type": "Question", "name": q,
                 "acceptedAnswer": {"@type": "Answer", "text": a}}
                for q, a in post["faqs"]
            ],
        }
        blocks.append(_dumps(faq))
    return blocks


def index_jsonld(base: str) -> list[str]:
    base = base.rstrip("/")
    blog = {
        "@context": "https://schema.org",
        "@type": "Blog",
        "name": "ParcelDie Guides",
        "description": INDEX_DESC,
        "url": base + "/blog",
        "inLanguage": "en",
        "publisher": {"@type": "Organization", "name": "ParcelDie", "url": base + "/"},
        "blogPost": [
            {"@type": "BlogPosting", "headline": p["title"], "description": p["meta_desc"],
             "url": base + p["url"], "datePublished": p["date"], "dateModified": p["date"]}
            for p in POSTS
        ],
    }
    bc = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": 1, "name": "Home", "item": base + "/"},
            {"@type": "ListItem", "position": 2, "name": "Guides", "item": base + "/blog"},
        ],
    }
    return [_dumps(blog), _dumps(bc)]
