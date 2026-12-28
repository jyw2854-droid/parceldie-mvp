"""ParcelDie DIM SEO blog — 7 decision-grade guides (published 2026-12-28).

Source drafts: products/distribution-sprint-2026-12-26/PARCELDIE_DIM_SEO_5_POSTS.md
(guides 1–5) and products/marketing-content-2026-12-28/SEO_DRAFTS_2_LEGAL_VERIFIED.md
(guides 6–7, legal + number pre-check PASS — body text copied as verified).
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

INDEX_TITLE = "ParcelDie Guides — DIM Weight, Rounding & Mailer Box Sizing (2026)"
INDEX_DESC = ("Seven worked guides to 2026 dimensional weight: carrier divisors and rounding rules, "
              "ceiling-rounding thresholds, UPS vs FedEx vs USPS vs DHL vs Amazon FBA, FedEx divisor "
              "calculation examples, how to stop paying for air in shipping boxes, and the "
              "FEFCO 0427 mailer double-wall outside formula.")
INDEX_HEADLINE = "DIM weight & right-sized box guides"
INDEX_LEDE = ("Seven worked guides to dimensional weight in 2026: the divisor and rounding rules for "
              "UPS, FedEx, USPS, DHL Express and Amazon FBA, the inch thresholds that change the bill, "
              "FedEx divisor calculation examples, how to stop paying for air in shipping boxes, and the "
              "FEFCO 0427 mailer double-wall formula. Every worked example is labelled "
              "Example with made-up inputs — no invented case studies.")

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
        "eyebrow": "Guide 1 of 7 · DIM weight calculator",
        "crumb": "Dimensional weight calculator",
        "card_title": "Dimensional weight calculator: find the box size that drops your billable weight",
        "title": "Dimensional weight calculator: find the box size that drops your billable weight",
        "meta_title": "DIM Weight Calculator: Find the Box That Drops Your Bill",
        "meta_desc": ("Enter product size, current box and carrier. See the right-sized box, the DIM "
                      "math (divisor + rounding) and billable weight before and after — free."),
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
        "eyebrow": "Guide 2 of 7 · Ceiling rounding",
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
        "eyebrow": "Guide 3 of 7 · Carrier comparison",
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
        "eyebrow": "Guide 4 of 7 · Amazon FBA",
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
             "There is no fixed minimum size — the smallest box is your product plus the cushion you "
             "need per side, snapped up to the next 0.25 in, plus the board build-up for the outside."),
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
        "eyebrow": "Guide 5 of 7 · Mailer outside dimensions",
        "crumb": "Mailer box outside dimensions",
        "card_title": "Mailer box outside dimensions: why double walls change your DIM weight",
        "title": "Mailer box outside dimensions: why double walls change your DIM weight",
        "meta_title": "Mailer Box Outside Size: Why Double Walls Change DIM Weight",
        "meta_desc": ("A FEFCO 0427 mailer has a rolled double side wall: outside L = cavity L + "
                      "2×(2t + 2.5t). On a 250×230×90 mm cavity that's 13.5 mm more — one more billed pound."),
        "keywords": ["mailer box outside dimensions", "mailer box dimensional weight",
                     "fefco 0427 dimensions", "double wall mailer box", "dieline outside size"],
        "date": DATE, "reading_time": "6 min read",
        "related": ["dimensional-weight-calculator-right-size-box",
                    "right-size-amazon-fba-box-product-size-cushion"],
        "faqs": [
            ("Why is a mailer's outside longer than the inside plus two board thicknesses?",
             "Because the side wall is rolled double: outer liner + roll gap (2.5t) + inner liner = "
             "4.5t per side, so the length grows by 9t in total."),
            ("What is g = 2.5t?",
             "The roll allowance of the rolled side wall in the FEFCO 0427 mailer structure, expressed "
             "as a multiple of the board thickness."),
            ("Can I use B-flute or C-flute for a mailer?",
             "B-flute (3 mm) is allowed with a warning — the rolled wall adds 27 mm to the outer length. "
             "C-flute (4 mm) double-wall mailers are not a supported build; use an RSC box."),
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
        "eyebrow": "Guide 6 of 7 · Stop paying for air",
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
             "ParcelDie's public catalog shows 28 box structures with free 2D/3D previews: 11 verified "
             "FEFCO/ECMA-coded designs available for a paid export, and 17 Beta preview-only structures. "
             "The Single Dieline Pass is a $5 Launch Event one-time payment for one design (SVG, PDF, DXF "
             "and AI, 1:1 scale) — no subscription."),
        ],
    },
    {
        "slug": "fedex-dim-divisor-calculation-examples-ecommerce",
        "number": 7,
        "eyebrow": "Guide 7 of 7 · FedEx DIM examples",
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
