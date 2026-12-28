"""Structured data (JSON-LD) + FAQ copy for the free calculator pages (2026-12-28 SEO/AEO/GEO).

One source of truth per page: the FAQ list here is BOTH rendered visibly on the page
(calculator.html / sheet_calculator.html loop over ``faq_items``) and emitted as FAQPage
JSON-LD, so the structured data can never drift from what a visitor reads.

Every number quoted in the FAQ and quick-answer blocks is the exact output of the live
calculator code (``/api/dim/calculate`` default payload and ``/api/nesting`` worked example),
verified on 2026-12-28. No prices, no business identity, no invented ratings.
"""
from __future__ import annotations

import json

# --------------------------------------------------------------------------- /dim-weight-calculator
DIM_CALC_FAQS = {
    "en": [
        ("Why is my DIM weight different from the carrier's invoice?",
         "Carriers round each measured side up, scan packages automatically and may apply your "
         "negotiated divisor (often 139 or a custom factor). Our number is the published list-rate "
         "formula — a reliable estimate, not an invoice."),
        ("What is the USPS 1 cubic foot rule?",
         "USPS applies DIM weight only to parcels larger than 1,728 in³ (1 ft³) for Priority Mail, "
         "Priority Mail Express, Ground Advantage and Parcel Select. Below that threshold you pay "
         "actual weight. Priority Mail Cubic prices by volume tier (0.1–0.5 ft³) instead of a "
         "divisor — we show the tier when it applies."),
        ("How does Amazon FBA treat dimensional weight?",
         "Small standard items (≤ 15 × 12 × 0.75 in and ≤ 16 oz) use unit weight only. Larger tiers "
         "use the greater of unit weight and DIM weight at 139, and bulky/oversize tiers measure at "
         "least 2 in for width and height."),
        ("How much padding should I enter?",
         "0 mm for a bare box, 2–5 mm for tissue or a poly mailer, 5–10 mm for bubble wrap or paper "
         "void fill, and 25–50 mm for foam inserts or fragile glassware. Padding is per side — the "
         "calculator adds it to both sides of every axis."),
    ],
    "ko": [
        ("제 부피무게가 택배사 청구서와 다른 이유는 무엇인가요?",
         "택배사는 실측한 각 변을 올림하고, 자동 스캔으로 측정하며, 협의 배수(흔히 139 또는 별도 계수)를 "
         "적용할 수 있습니다. 저희 숫자는 공개된 정가 계산식 기준 — 믿을 만한 추정치이지 청구서가 아닙니다."),
        ("USPS 1 입방피트(ft³) 규칙이 무엇인가요?",
         "USPS는 Priority Mail, Priority Mail Express, Ground Advantage, Parcel Select에서 부피가 "
         "1,728 in³(1 ft³)를 넘는 소포에만 부피무게를 적용합니다. 그보다 작으면 실제 무게만 냅니다. "
         "Priority Mail Cubic은 배수 대신 부피 구간(0.1~0.5 ft³)으로 가격을 매기며, 해당되면 그 구간을 함께 보여 드립니다."),
        ("Amazon FBA는 부피무게를 어떻게 처리하나요?",
         "소형 표준 상품(≤ 15 × 12 × 0.75 in, ≤ 16 oz)은 단품 무게만 씁니다. 더 큰 등급은 단품 무게와 "
         "139 기준 부피무게 중 큰 값을 쓰고, bulky/oversize 등급은 폭과 높이를 최소 2 in로 측정합니다."),
        ("완충재는 얼마나 넣어야 하나요?",
         "맨박스 0 mm, 얇은 티슈·폴리메일러 2~5 mm, 에어캡·종이 완충재 5~10 mm, 폼 인서트·깨지기 쉬운 "
         "유리제품 25~50 mm입니다. 완충재는 면당 기준이며 계산기는 모든 축의 양쪽에 더합니다."),
    ],
}

# --------------------------------------------------------------------------- /sheet-calculator
# Visible FAQ (new 2026-12-28) — every answer restates the page's own rule table only.
SHEET_FAQS = {
    "en": [
        ("How many boxes fit on one press sheet (ups)?",
         "Ups = floor((usable width + gap) ÷ (blank width + gap)) × floor((usable height + gap) ÷ "
         "(blank height + gap)), evaluated at 0° and rotated 90°, plus a mixed-row layout; the "
         "largest result wins. Usable width = sheet width − 2 × margin and usable height = sheet "
         "height − 2 × margin − gripper."),
        ("How much waste does the sheet layout leave?",
         "Utilisation = ups × blank area ÷ full sheet area × 100, and waste = 100 − utilisation. "
         "A 200 × 140 mm blank, 4 up on a 450 × 320 mm SRA3 sheet, uses 77.78% of the sheet "
         "(22.22% waste)."),
        ("How many press sheets do I need for my order?",
         "Sheets needed = ceil(quantity × (1 + makeready %) ÷ ups). 1,000 pieces of a 4-up blank "
         "with a 5% makeready buffer needs ceil(1,050 ÷ 4) = 263 sheets (250 sheets with no buffer)."),
        ("Which press sheets and box blanks can I enter?",
         "Presets are SRA3 450 × 320, A2 594 × 420, A1 841 × 594, B2 707 × 500, B1 1000 × 707, "
         "700 × 1000 mm and 28 × 40 in (711 × 1016 mm), or a custom sheet size. You can type any "
         "blank width and height in mm, or start from one of the 28 public box structures (14 "
         "verified sellable + 14 Beta preview)."),
    ],
    "ko": [
        ("원지 한 장에 박스가 몇 개(업수) 들어가나요?",
         "업수 = floor((사용 가능한 가로 + 간격) ÷ (전개 가로 + 간격)) × floor((사용 가능한 세로 + 간격) ÷ "
         "(전개 세로 + 간격))을 0°와 90° 회전, 혼합 행 배치까지 각각 계산해 가장 큰 값을 씁니다. "
         "사용 가능한 가로 = 원지 가로 − 2 × 여백, 사용 가능한 세로 = 원지 세로 − 2 × 여백 − 물림 여유입니다."),
        ("원지 폐지율은 어떻게 계산하나요?",
         "활용률 = 업수 × 전개 면적 ÷ 원지 전체 면적 × 100이고, 폐지율 = 100 − 활용률입니다. "
         "200 × 140 mm 전개를 450 × 320 mm SRA3 원지에 4업으로 놓으면 활용률 77.78%(폐지율 22.22%)입니다."),
        ("주문 수량에 원지가 몇 장 필요한가요?",
         "필요 원지 수 = ceil(수량 × (1 + 준비 손실 %) ÷ 업수)입니다. 4업 전개의 1,000개 주문에 "
         "준비 손실 5%를 더하면 ceil(1,050 ÷ 4) = 263장(여유 없이 250장)입니다."),
        ("어떤 인쇄 원지와 박스 전개를 입력할 수 있나요?",
         "SRA3 450 × 320, A2 594 × 420, A1 841 × 594, B2 707 × 500, B1 1000 × 707, 700 × 1000 mm, "
         "28 × 40 in(711 × 1016 mm) 프리셋이나 직접 입력 원지를 쓸 수 있습니다. 전개 가로·세로(mm)를 "
         "직접 넣거나 공개 박스 구조 28종(검증 14종 + Beta 미리보기 14종)에서 시작하세요."),
    ],
}


def _dumps(obj) -> str:
    return json.dumps(obj, ensure_ascii=False, indent=2).replace("</", "<\\/")


def faq_jsonld(faqs) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "FAQPage",
        "mainEntity": [
            {"@type": "Question", "name": q,
             "acceptedAnswer": {"@type": "Answer", "text": a}}
            for q, a in faqs
        ],
    }


def _web_app(base: str, url_path: str, name: str, description: str, language: str,
             category: str = "BusinessApplication") -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "WebApplication",
        "name": name,
        "url": base + url_path,
        "description": description,
        "applicationCategory": category,
        "operatingSystem": "Web",
        "browserRequirements": "Requires JavaScript",
        "inLanguage": language,
        "isAccessibleForFree": True,
        "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"},
        "isPartOf": {"@type": "WebSite", "name": "ParcelDie", "url": base + "/"},
    }


def calculator_jsonld(base: str, ko: bool = False) -> list[str]:
    """WebApplication + FAQPage JSON-LD for /dim-weight-calculator (EN or ?lang=ko)."""
    base = base.rstrip("/")
    lang = "ko" if ko else "en"
    url_path = "/dim-weight-calculator?lang=ko" if ko else "/dim-weight-calculator"
    if ko:
        name = "ParcelDie 부피무게(DIM) 계산기 · 박스 크기 최적화"
        desc = ("2026년 확인된 택배사 배수(UPS 139/166, FedEx 139, USPS 139, DHL 5000, Amazon FBA 139)로 "
                "과금 무게를 줄이는 가장 작은 박스 크기를 찾는 무료 부피무게(DIM) 계산기.")
    else:
        name = "ParcelDie DIM Weight Calculator & Box Size Optimizer"
        desc = ("Free 2026 dimensional weight calculator with verified carrier divisors (UPS 139/166, "
                "FedEx 139, USPS 139, DHL 5000, Amazon FBA 139). Find the smallest box that cuts "
                "your billable weight.")
    app_ld = _web_app(base, url_path, name, desc, lang)
    return [_dumps(app_ld), _dumps(faq_jsonld(DIM_CALC_FAQS[lang]))]


def sheet_calculator_jsonld(base: str, ko: bool = False) -> list[str]:
    """WebApplication + FAQPage JSON-LD for /sheet-calculator (EN or ?lang=ko)."""
    base = base.rstrip("/")
    lang = "ko" if ko else "en"
    url_path = "/sheet-calculator?lang=ko" if ko else "/sheet-calculator"
    if ko:
        name = "ParcelDie 원지 수율 & 박스 네스팅 계산기"
        desc = ("무료 인쇄 원지 수율 계산기: 전개 치수로 업수, 활용률, 폐지율, 준비 손실을 포함한 필요 원지 수를 "
                "SRA3, A2, A1, B2, B1, 700 × 1000 mm 원지에서 계산합니다.")
    else:
        name = "ParcelDie Sheet Yield & Box Nesting Calculator"
        desc = ("Free press-sheet nesting calculator: ups, utilisation, waste and sheets needed with "
                "makeready for SRA3, A2, A1, B2, B1 and 700 × 1000 mm sheets.")
    app_ld = _web_app(base, url_path, name, desc, lang, category="DesignApplication")
    return [_dumps(app_ld), _dumps(faq_jsonld(SHEET_FAQS[lang]))]
