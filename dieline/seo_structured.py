"""Structured data (JSON-LD) + FAQ copy for the free calculator pages (2026-12-28 SEO/AEO/GEO).

One source of truth per page: the FAQ list here is BOTH rendered visibly on the page
(calculator.html / sheet_calculator.html loop over ``faq_items``) and emitted as FAQPage
JSON-LD, so the structured data can never drift from what a visitor reads.

Every number quoted in the FAQ and quick-answer blocks is the exact output of the live
calculator code (``/api/dim/calculate`` default payload and ``/api/nesting`` worked example),
verified on 2026-12-28. No prices, no business identity, no invented ratings.
"""
from __future__ import annotations

import html as _html
import json
import re as _re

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
         "void fill, and 25–50 mm for foam inserts or fragile glassware. Padding is per side — enter the "
         "cushion you use on each face of the product."),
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
         "유리제품 25~50 mm입니다. 완충재는 면당 기준입니다 — 제품의 각 면에 넣는 완충 두께를 입력하세요."),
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
         "blank width and height in mm, or start from one of the 29 public box structures (16 "
         "verified sellable + 13 Beta preview)."),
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
         "직접 넣거나 공개 박스 구조 29종(검증 16종 + Beta 미리보기 13종)에서 시작하세요."),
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
                "현재 과금 무게·줄일 수 있는 무게·절감액을 무료로 확인하는 부피무게(DIM) 계산기. "
                "정확한 최적 박스 치수와 1:1 도면은 $4 (VAT 포함) 1회권으로 열립니다.")
    else:
        name = "ParcelDie DIM Weight Calculator & Box Size Optimizer"
        desc = ("Free 2026 dimensional weight calculator with verified carrier divisors (UPS 139/166, "
                "FedEx 139, USPS 139, DHL 5000, Amazon FBA 139). See your current billable weight, "
                "the weight you can cut and the dollar saving; the exact right-sized size and its "
                "1:1 dieline come with a one-time $5 pass.")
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


# --------------------------------------------------------------------------- /pricing (2026-12-28 P1-P3)
# Single source of truth for the visible /pricing FAQ and its FAQPage JSON-LD: pricing_faqs() returns
# (question, html_answer); plain_text() strips the inline markup for the JSON-LD answer text so the
# structured data matches what a visitor reads 1:1.

def plain_text(html_answer: str) -> str:
    """Visible HTML answer -> plain text for FAQPage JSON-LD (tags stripped, entities decoded)."""
    return _re.sub(r"\s+", " ", _html.unescape(_re.sub(r"<[^>]+>", "", html_answer or ""))).strip()


def faq_jsonld_block(faqs_html) -> str:
    """FAQPage JSON-LD string from (question, html_answer) pairs (answers converted to plain text)."""
    return _dumps(faq_jsonld([(q, plain_text(a)) for q, a in faqs_html]))


def pricing_faqs(ko: bool, *, verified: int = 14, beta: int = 14, redownload_days: int = 90,
                 support_email: str = "", ko_price_display: str = "$4 (VAT 포함)"):
    """Visible /pricing FAQ items in display order. P1 (why pay vs free templates) opens the list;
    the 'what counts as one dieline' answer carries the P2 format / re-download explanation."""
    if ko:
        return [
            ("무료 도면 템플릿도 있는데 왜 돈을 내나요?",
             "무료 미리보기(DIM 계산기·2D 전개도·3D 접기·워터마크 A4 가접기 PDF)는 계정 없이 그대로 무료입니다. "
             "%s 단건 칼선 1회권은 검증된 FEFCO/ECMA 코드 구조(%d종 판매 가능, Beta 미리보기 %d종은 미리보기 전용) "
             "1개의 워터마크 없는 1:1 파일을 여는 결제입니다 — 보드별 ±1 mm 공차(카톤 ±1.0 · E/B 플루트 ±1.5 · "
             "C/BC 플루트 ±2.0 mm), 결 방향, CUT / CREASE / GLUE 분리 레이어(SVG·벡터 PDF·DXF·일러스트레이터 "
             "호환 레이어드 PDF(.ai)), 상업 이용, 14일 파일 결함 보장 포함. 무료 레이어 샘플 파일로 먼저 비교해 "
             "보세요. 양산 발주 전에는 항상 실제 생산 원지로 실물 더미를 잘라 접어 확인하세요."
             % (ko_price_display, verified, beta)),
            ("다음 달에 또 청구되나요?",
             "아니요. 모든 이용권은 1회 결제입니다. 30일 무제한 이용권은 30일이 끝나면 그냥 종료되고, "
             "자동 갱신이나 카드 저장은 없습니다."),
            ("%s 결제에는 무엇이 포함되나요? 체험판인가요?" % ko_price_display,
             "아니요, 도면 1개에 대한 1회 결제입니다. 깨끗한 1:1 SVG, 벡터 PDF, DXF, 일러스트레이터 호환 "
             "레이어드 PDF(.ai), 아트워크 인쇄 PDF, 분할 A4 / US Letter 페이지, 스펙 시트, 상업 이용이 포함됩니다. "
             "단건은 <strong>%s</strong>이며 한국 자동 할인이 적용되고, 해외결제 수수료는 별도로 붙을 수 있습니다. "
             "자동 갱신은 없습니다." % ko_price_display),
            ("인쇄소가 파일을 거절하면 어떻게 되나요?",
             "인쇄소가 <strong>파일 자체의 결함</strong>(잘못된 도면 기하, 레이어 누락, 1:1 축척 오류, 선 끊김, 파일 열림 불가, "
             "입력한 치수와 다른 패널 치수)으로 거절하면 결제 후 <strong>14일 이내</strong> 주문·영수증 번호, 결함 설명 또는 "
             "스크린샷, 인쇄소 거절 사유(캡처 또는 메일)를 <a href=\"mailto:%s\">ParcelDie Support</a> (%s)에 보내 주세요. "
             "<strong>접수일로부터 14일 이내에 파일을 수정하거나 전액 환불</strong>해 드립니다. "
             "직접 입력한 치수·보드 선택 실수, 인쇄소 장비·후가공 한계, 아트워크 문제는 제외됩니다. "
             "<a href=\"/refund?lang=ko\">전체 조건 →</a>" % (support_email, support_email)),
            ("다른 기기에서 파일을 다시 받으려면?",
             "결제 직후 감사 페이지에 <strong>%d일 재다운로드 링크</strong>가 표시됩니다(계정 불필요). 링크를 "
             "저장해 두고 어떤 기기에서든 열면 같은 크레딧으로 이용권이 복원됩니다. 링크를 잃어버렸다면 "
             "%d일 이내 주문번호와 함께 <a href=\"mailto:%s\">ParcelDie Support</a>로 메일 주세요. "
             "<a href=\"/redownload?lang=ko\">안내 →</a>" % (redownload_days, redownload_days, support_email)),
            ("도면 1개는 어떻게 세나요?",
             "구조 1개를 한 치수·한 보드 설정으로 뽑은 것이 도면 1개입니다. 그 디자인의 모든 형식(1:1 SVG·"
             "벡터 PDF·DXF·일러스트레이터 호환 레이어드 PDF(.ai)·아트워크 인쇄 PDF·분할 A4/US Letter 페이지)이 "
             "같은 이용권 1개를 쓰고, 감사 페이지에서 %d일 재다운로드 링크를 받습니다. 치수나 원지를 바꾸면 "
             "새 디자인입니다." % redownload_days),
            ("AI 파일은 어도비 일러스트레이터 원본 파일인가요?",
             "<strong>일러스트레이터 호환 레이어드 PDF(.ai)</strong>입니다. 확장자가 .ai인 실제 벡터 PDF로, "
             "1:1 mm 크기에 CUT / CREASE / GLUE 선이 편집 가능한 상태로 들어 있습니다. 최신 Adobe Illustrator에서 "
             "편집 가능한 벡터 문서로 바로 열립니다. 사유 재산인 Illustrator CS/CC 원본 바이너리는 아니므로 "
             "“일러스트레이터 호환 레이어드 PDF(.ai)”라고 정확하게 표기합니다."),
            ("인쇄 PDF에 면별 편집기 디자인이 들어가나요?",
             "네 — 내보내기 바에서 “아트워크 포함 · 1:1 견본”을 고르면 바깥/안쪽 마감 색, 면별 배경색, 문구 "
             "1~2줄, 업로드한 로고가 1:1 mm 실척으로 들어가고 그 위에 재단·접기·절취선 레이어와 50 mm 눈금 자가 "
             "얹힙니다. 순수한 공학 도면만 필요하면 “도면만”을 고르세요."),
            ("파일을 상업적으로 써도 되나요?",
             "네. 유료 내보내기에는 자사·고객사의 실제 박스·패키징을 설계·제조·인쇄·판매하고 인쇄소에 전달할 수 있는 "
             "상업 이용 허가가 포함됩니다. 단, 전개도 파일 자체(또는 변형본)를 템플릿 모음으로 재판매·재배포하거나 "
             "경쟁 서비스를 구축하는 데 쓸 수는 없습니다. 환불하면 해당 파일의 상업 이용 허가도 종료됩니다."),
            ("무료 A4 가접기 PDF를 인쇄소에 넘겨도 되나요?",
             "아니요. 무료 A4 가접기 PDF는 <strong>접어보기 전용</strong>으로 워터마크가 있고 미리보기 "
             "해상도(비트맵)이며 벡터 레이어가 없습니다. A4에 100%로 출력해 겹침을 테이프로 붙이고 집에서 "
             "더미를 접어 보는 용도이며, 인쇄소 납품에는 유료 깨끗한 1:1 벡터 파일이 필요합니다."),
        ]
    return [
        ("Why pay for a dieline when some sites offer free templates?",
         "Free previews stay free — the DIM calculator, 2D dieline, 3D fold preview and watermarked A4 "
         "test-fold PDF need no account. The $5 Single Dieline Pass is the clean 1:1 file for one verified "
         "FEFCO/ECMA-coded design (%d verified sellable structures; %d Beta structures are preview-only), "
         "with ±1 mm tolerance by board (carton ±1.0 · E/B flute ±1.5 · C/BC flute ±2.0 mm), grain "
         "direction, separate CUT / CREASE / GLUE layers in SVG, vector PDF, DXF and Illustrator-compatible "
         "layered PDF (.ai), plus commercial use and a 14-day file-defect guarantee. Compare the free "
         "layered sample first. Always cut a physical dummy on your production board before ordering a "
         "production run." % (verified, beta)),
        ("Will I be charged again next month?",
         "No. Every pass is a single payment. The 30-Day Unlimited Pass simply stops at the end of 30 days; "
         "nothing renews and no card is kept."),
        ("What does the $5 price include? Is it a trial?",
         "No, it is a one-time payment for one dieline. Clean 1:1 SVG, vector PDF, DXF and the "
         "Illustrator-compatible layered PDF (.ai), the artwork print PDF, the tiled A4 / US Letter pages, "
         "the spec sheet and commercial use. One-time price: <strong>$5</strong>. $5 Launch Event price — a "
         "regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. "
         "VAT); your exact price is shown before you pay. It does not renew and nothing is charged again."),
        ("What if a print shop rejects the file?",
         "If the print shop rejects the file because of a file defect on our side — wrong geometry, a missing "
         "layer, a 1:1 scale error, a broken or missing line, an unopenable file, or panel dimensions that "
         "don’t match what you entered — email <strong>ParcelDie Support</strong> (%s) within "
         "<strong>14 days</strong> of purchase with your order or receipt number, a description or screenshot "
         "of the defect, and the print shop’s rejection screenshot or email. We fix the file or refund you in "
         "full within 14 days of your claim. Not covered: wrong dimensions you entered, wrong board thickness "
         "choice, print-shop equipment limits and artwork/design issues. <a href=\"/refund\">Full scope →</a>"
         % support_email),
        ("How do I get my files back on another device?",
         "Right after payment the thank-you page shows your <strong>%d-day re-download link</strong> (no "
         "account required). Save it and open it on any device — your pass comes back on the same credit. "
         "Lost the link? Email <a href=\"mailto:%s\">ParcelDie Support</a> with your order ID within %d days. "
         "<a href=\"/redownload\">More →</a>" % (redownload_days, support_email, redownload_days)),
        ("What counts as one dieline?",
         "One structure at one size and board setting. Every format for that design — clean 1:1 SVG, vector "
         "PDF, DXF, Illustrator-compatible layered PDF (.ai), the artwork print PDF and tiled A4 / US Letter "
         "pages — shares the same pass, with a %d-day re-download link on the thank-you page. A different "
         "size or board is a new design." % redownload_days),
        ("Is the AI file a native Adobe Illustrator file?",
         "It is an <strong>Illustrator-compatible layered PDF (.ai)</strong>: a true vector PDF with an .ai "
         "extension, saved at 1:1 mm with editable CUT / CREASE / GLUE strokes. Modern Adobe Illustrator opens "
         "it directly as an editable vector document. It is not a proprietary native Illustrator CS/CC "
         "binary file, so “Illustrator-compatible layered PDF (.ai)” is the honest description."),
        ("Does the print PDF include my Panel Editor design?",
         "Yes — choose “With artwork · 1:1 proof” in the export bar and the PDF carries your outside/inside "
         "finish colours, per-panel background colours, 1–2 lines of text and an uploaded logo at true 1:1 mm, "
         "with the cut, crease and perforation layers on top and a 50 mm test ruler. Choose “Dieline only” for "
         "the clean engineering drawing."),
        ("Can I use the files commercially?",
         "Yes. Purchased exports come with a commercial-use licence to design, manufacture, print and sell "
         "packaging made from them for yourself or your clients, and to send the files to your print shop. "
         "You may not resell, redistribute or sublicense the dieline files themselves (or a modified version) "
         "as a template library, or use them to build a competing service. A refund ends the commercial-use "
         "licence for that file."),
        ("What is the free A4 test-fold PDF — can I send it to a print shop?",
         "No. The free A4 test-fold PDF is <strong>for folding test only</strong>: watermarked, preview "
         "resolution (bitmap), and it contains no vector layers. Print it at 100% on A4, tape the overlap and "
         "fold a dummy at home. For print-shop delivery you need the paid clean 1:1 vector files."),
    ]
