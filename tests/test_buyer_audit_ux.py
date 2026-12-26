"""Second ruthless live-buyer audit (2026-12-25): 4 critical UX & trust fixes.

1. Full Korean localization of the generator when `?lang=ko` (tabs, dimension labels,
   board/flute selector, handle/window/carry-handle options, export buttons, pay dialog,
   guarantee line) + syncUrl keeps lang=ko.
2. One price per locale: English views show only $5 one-time (+ muted "Regional pricing
   auto-applied at checkout"); Korean views show only $4 (약 5,500원) (+ muted
   "한국 자동 할인 적용 · 해외결제 수수료 별도 가능"). No $4 / ₩7,000 / ₩5,500 pileup.
3. Mobile (<=768px): dimension inputs (L/W/H) + preview come BEFORE the paid export block.
4. Live debounced (~250ms) input listeners on L/W/H, thickness and cutout numeric fields —
   no Enter key needed; empty / partial invalid values are ignored cleanly.
"""
import os
import re
import sys
import tempfile
import unittest
from html.parser import HTMLParser

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-audit2-test-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "audit2.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "patandmat2854@gmail.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402

APP = A.app
APP.config["TESTING"] = True
KO_PRICE = "$4 (VAT 포함)"
KO_NOTE = "한국 자동 할인 적용(VAT 포함) · 결제창에서 최종 금액 확인"
EN_NOTE = "$5 Launch Event price — a regional discount is applied automatically at checkout by billing country"


class _Dom(HTMLParser):
    """Tiny parent-chain tracker: records (tag, id, classes, ancestors) for every start tag."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.stack = []
        self.nodes = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        node = {"tag": tag, "id": a.get("id", ""), "class": a.get("class", ""),
                "ancestors": list(self.stack), "pos": self.getpos()}
        self.nodes.append(node)
        if tag not in ("input", "img", "br", "hr", "meta", "link", "path", "circle", "rect", "source"):
            self.stack.append(node)

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i]["tag"] == tag:
                del self.stack[i:]
                break


class FullKoreanLocalizationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.ko = cls.c.get("/dieline/mailer-box?lang=ko").data.decode()
        cls.en = APP.test_client().get("/dieline/mailer-box").data.decode()
        cls.js = cls.c.get("/static/js/generator.js").data.decode()
        cls.main = cls.c.get("/static/js/main.js").data.decode()

    def test_korean_tabs_dims_and_board_labels(self):
        for s in ("3D 접힘 미리보기", "2D 전개도", "원지 수율",
                  "내경 길이 L", "폭 W", "높이 H", "내경", "외경",
                  "원지 / 골판지", "E-플루트 골판지", "B-플루트 골판지", "BC-플루트 양면 골판지",
                  "직접 두께 입력", "도련", "자주 쓰는 규격"):
            self.assertIn(s, self.ko, s)

    def test_korean_options_and_actions(self):
        for s in ("구조 옵션", "손잡이 컷아웃", "상단 손잡이 슬롯", "측면 타원 손잡이 구멍",
                  "2구 스냅락", "플라스틱 손잡이", "화이트 스냅인 손잡이",
                  "창 컷아웃", "둥근 사각형", "창 크기", "진열 행잉 탭", "유로 슬롯",
                  "무료 2D PNG", "무료 A4 가접기 PDF", "3D 공유 링크", "인쇄용 파일 구매",
                  "인쇄용 PDF", "AI (.ai) 레이어드 PDF", "SVG", "DXF",
                  "인쇄 PDF 모드", "도면만", "아트워크 포함", "1:1 한 장", "A4 분할"):
            self.assertIn(s, self.ko, s)

    def test_korean_guarantee_pay_dialog_and_price(self):
        self.assertIn("파일 결함 또는 인쇄소 파일 결함 거부 시 14일 이내 수정 또는 환불합니다. 치수·보드 선택 실수는 제외 — 생산 전에 반드시 실제 보드로 더미를 떠 보세요.", self.ko)
        self.assertIn("깨끗한 1:1 파일 받기", self.ko)
        self.assertIn("단건 칼선 1회권", self.ko)
        self.assertIn("한국 자동 할인 적용", self.ko)
        self.assertIn(KO_PRICE, self.ko)
        self.assertIn(KO_NOTE, self.ko)
        self.assertIn('<html lang="ko">', self.ko)
        self.assertIn('"langKo": true', self.ko)
        for bad in ("One-time payment", "Unlock clean 1:1 files", "Structure options",
                    "Handle cutout", "Free A4 test-fold PDF", "Watermarked PNG",
                    "3D Fold Preview", "$5", "$7", "₩7,000", "₩5,500"):
            self.assertNotIn(bad, self.ko, bad)

    def test_english_page_untouched(self):
        for s in ("3D Fold Preview", "2D Dieline", "Sheet Yield", "Free A4 test-fold PDF",
                  "Watermarked PNG", "Copy 3D share link", "Handle cutout", "Window cutout",
                  "$5 one-time", EN_NOTE):
            self.assertIn(s, self.en, s)
        self.assertIn('"langKo": false', self.en)
        self.assertNotIn('id="koHelper"', self.en)

    def test_js_dynamic_labels_are_korean(self):
        # stats row: Flat sheet → 전개 원지, Outside box → 외경 (JS-rendered)
        for s in ("'전개 원지'", "'외경'", "'재단선'", "'접는선'", "panelNameKo",
                  "'3D 공유 링크를 복사했습니다", "'무료 A4 가접기 PDF를 받았습니다",
                  "LANG_KO = !!PAGE.langKo"):
            self.assertIn(s, self.js, s)
        self.assertIn("'덮개 / 윗면'", self.js)
        # main.js must not overwrite Korean price labels with '$5 pass' in lang_ko mode
        self.assertIn("PD.payment && PD.payment.lang_ko", self.main)
        self.assertIn("'$4 (VAT 포함)'", self.main)
        self.assertIn("'무료 미리보기'", self.main)
        self.assertIn('"lang_ko": false', APP.test_client().get("/dieline/mailer-box").data.decode())
        self.assertIn('"lang_ko": true', self.ko)

    def test_sync_url_keeps_lang_ko(self):
        self.assertIn("PAGE.langKo ? '&lang=ko' : ''", self.js)
        self.assertIn("(LANG_KO ? '?lang=ko' : '')", self.js)
        # structure picker cards keep Korean mode when switching structure
        tpl = open(os.path.join(ROOT, "templates", "generator.html"), encoding="utf-8").read()
        self.assertIn('/dieline/{{ s.slug }}{% if lang_ko %}?lang=ko{% endif %}', tpl)
        self.assertIn('/dieline/mailer-box?lang=ko', self.ko)


class PriceUnificationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.home = cls.c.get("/").data.decode()
        cls.pricing = cls.c.get("/pricing").data.decode()
        cls.gen = cls.c.get("/dieline/mailer-box").data.decode()
        cls.ko = cls.c.get("/ko").data.decode()
        cls.gen_ko = cls.c.get("/dieline/mailer-box?lang=ko").data.decode()

    def test_english_views_single_price_and_one_muted_note(self):
        full_note = "$5 Launch Event price — a regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay."
        for name, html in (("home", self.home), ("pricing", self.pricing), ("generator", self.gen)):
            with self.subTest(view=name):
                self.assertIn(EN_NOTE, html)
                # 2026-12-26: the honest one-line regional notice is the ONLY place "$4" may appear
                self.assertIn(full_note, html)
                self.assertNotIn("$4", html.replace(full_note, ""))
                self.assertNotIn("₩7,000", html)
                self.assertNotIn("₩5,500", html)
                self.assertNotIn("7,000원", html)
                self.assertNotIn("5,500원", html)
                self.assertNotIn("Korea reference", html)
                self.assertNotIn(KO_NOTE, html)
        # $5 one-time stays the single headline price
        self.assertIn("$5 one-time", self.pricing)
        self.assertIn("$5 one-time", self.gen)
        self.assertIn("$5 once", self.home)

    def test_korean_views_single_price_and_one_muted_note(self):
        for name, html in (("ko", self.ko), ("generator-ko", self.gen_ko)):
            with self.subTest(view=name):
                self.assertIn(KO_PRICE, html)
                self.assertIn(KO_NOTE, html)
                self.assertNotIn("$5", html)
                self.assertNotIn("$7", html)
                self.assertNotIn("₩7,000", html)
                self.assertNotIn("₩5,500", html)
                self.assertNotIn(EN_NOTE, html)

    def test_ko_json_ld_offer_matches_live_kr_price(self):
        blocks = self.ko.split('<script type="application/ld+json">')[1:]
        app_ld = None
        import json
        for b in blocks:
            data = json.loads(b.split("</script>")[0])
            if data.get("@type") == "SoftwareApplication":
                app_ld = data
        self.assertIsNotNone(app_ld)
        offers = {o["price"]: o for o in app_ld["offers"]}
        self.assertIn("4.00", offers)
        self.assertNotIn("5.00", offers)


class MobileOrderTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.html = cls.c.get("/dieline/mailer-box").data.decode()
        cls.css = cls.c.get("/static/css/app.css").data.decode()
        dom = _Dom()
        dom.feed(cls.html)
        cls.dom = dom

    def _by_class(self, cls_name):
        return [n for n in self.dom.nodes if cls_name in (n["class"] or "").split()]

    def _by_id(self, el_id):
        return [n for n in self.dom.nodes if n["id"] == el_id][0]

    def test_export_bar_is_sibling_of_stage_not_inside_it(self):
        exp = self._by_class("export-bar")[0]
        ancestors = " ".join(a.get("class", "") for a in exp["ancestors"])
        self.assertNotIn("gen-stage", ancestors)
        self.assertIn("gen-layout", ancestors)

    def test_dom_order_dimensions_before_export_block(self):
        dims = self._by_id("dimsInputs")
        exp = self._by_class("export-bar")[0]
        self.assertLess(dims["pos"], exp["pos"])
        # the buy buttons (paid exports) all live inside export-bar, after the inputs
        self.assertLess(self._by_id("inputL")["pos"], exp["pos"])

    def test_desktop_grid_areas_and_mobile_order(self):
        self.assertIn('grid-template-areas: "controls stage" "controls export"', self.css)
        m = re.search(r"@media \(max-width: 768px\) \{(.*?)\n\}", self.css, re.S)
        self.assertIsNotNone(m, "missing 768px mobile block")
        block = m.group(1)
        self.assertIn('grid-template-areas: "stage" "controls" "export"', block)
        # the 1080px block that lays out the generator also stacks preview → controls → export
        idx = self.css.find(".gen-layout { grid-template-columns: 1fr; grid-template-areas: \"stage\" \"controls\" \"export\"")
        self.assertGreater(idx, 0)
        self.assertIn(".export-bar { border-radius: 16px; }", self.css[idx:idx + 1500])


class LiveDebouncedUpdatesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.js = APP.test_client().get("/static/js/generator.js").data.decode()

    def test_debounce_constant_is_250ms(self):
        self.assertIn("var DEBOUNCE_MS = 250;", self.js)
        self.assertIn("timer = setTimeout(fetchDoc, DEBOUNCE_MS);", self.js)

    def test_dimension_inputs_have_input_listeners(self):
        m = re.search(r"\['L', 'W', 'H'\]\.forEach\(function \(k\) \{\s*els\[k\]\.addEventListener\('input', function \(\) \{(.*?)\}\);\n    \}\);", self.js, re.S)
        self.assertIsNotNone(m, "L/W/H input listener block not found")
        body = m.group(1)
        self.assertIn("parseFloat(raw)", body)
        # Phase 2 (T14): 0 / negative / empty is an IMMEDIATE error with an invalidated summary
        # (the old silent `if (!(v > 0)) return;` no-op is gone).
        self.assertIn("validateInputsClient()", body)
        self.assertIn("invalidateSummary(bad)", body)
        self.assertNotIn("if (!(v > 0)) return;", body)
        self.assertIn("scheduleFetch();", body)

    def test_thickness_input_is_live_and_guards_invalid(self):
        m = re.search(r"els\.customT\.addEventListener\('input', function \(\) \{(.*?)\}\);", self.js, re.S)
        self.assertIsNotNone(m)
        body = m.group(1)
        self.assertIn("if (v < CUSTOM_T_MIN || v > CUSTOM_T_MAX) {", body)
        self.assertIn("scheduleFetch();", body)
        self.assertIn("els.customT.addEventListener('change'", self.js)

    def test_cutout_numeric_fields_have_debounced_input_listeners(self):
        m = re.search(r"function bindCutoutNum\(el, key\) \{(.*?)\n    \}\n", self.js, re.S)
        self.assertIsNotNone(m, "bindCutoutNum not found")
        body = m.group(1)
        self.assertIn("el.addEventListener('input', function () {", body)
        self.assertIn("setTimeout(function () { apply(false); }, DEBOUNCE_MS);", body)
        self.assertIn("el.addEventListener('change', function () {", body)
        self.assertIn("if (raw === '') {", body)
        self.assertIn("if (!isFinite(n))", body)
        self.assertIn("if (n <= 0 && !isOffset)", body)  # 0 / negative size ignored cleanly
        # all 10 cutout numeric inputs are wired through bindCutoutNum
        for key in ("handle_w", "handle_h", "handle_x", "handle_y", "window_w", "window_h",
                    "window_x", "window_y", "hang_hole_w", "hang_hole_x"):
            self.assertIn("'%s'" % key, self.js, key)
        for pair in ("els.optHandleW", "els.optHandleH", "els.optWindowW", "els.optWindowH",
                     "els.optHangW", "els.optHandleX", "els.optWindowX", "els.optHangX"):
            self.assertIn("bindCutoutNum(%s," % pair, self.js)


if __name__ == "__main__":
    unittest.main()
