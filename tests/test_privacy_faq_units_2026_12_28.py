"""Regression tests for the 2026-12-28 ParcelDie release:
1. /privacy §5 B2B outreach emails (legal blocker for Round 2 B2B outreach) — EN + KO summary parity.
2. Objection-busting FAQ & microcopy P1-P3 (pricing, home EN/KO, structure page, calculator result).
3. FAQPage JSON-LD matches the visible FAQ 1:1 (pricing, home EN/KO, structure page, calculator).
4. Locale/country-aware default units on /dim-weight-calculator:
   - US English (en-US / CF-IPCountry=US / plain en) -> in + lb
   - Korean UI + metric locales (en-GB, en-AU, en-CA, de, fr, ja) -> mm + g
   - explicit ?unit= / ?wunit= overrides win; API contract & dimweight.py formulas unchanged.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_privacy_faq_units_2026_12_28 -v
"""
import html as html_mod
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-privacy-faq-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402

APP = A.app
APP.config["TESTING"] = True


def get(path, headers=None):
    """Fresh client per call so a ?lang=ko cookie never leaks into the next page fetch."""
    return APP.test_client().get(path, headers=headers or {})


def text(path, headers=None):
    r = get(path, headers)
    assert r.status_code == 200, (path, r.status_code)
    return r.get_data(as_text=True)


def ld_blocks(html):
    out = []
    for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>', html, re.S):
        out.append(json.loads(b))
    return out


def faq_ld(html):
    for b in ld_blocks(html):
        if b.get("@type") == "FAQPage":
            return b
    return None


def _norm(s):
    return re.sub(r"\s+", " ", html_mod.unescape(re.sub(r"<[^>]+>", "", s or ""))).strip()


def visible_faq_pairs(section_html):
    pairs = []
    for m in re.finditer(r"<details[^>]*>\s*<summary>(.*?)</summary>\s*<p>(.*?)</p>\s*</details>",
                         section_html, re.S):
        pairs.append((_norm(m.group(1)), _norm(m.group(2))))
    return pairs


def section(html, start_marker):
    i = html.index(start_marker)
    return html[i:html.index("</section>", i)]


# --------------------------------------------------------------------------- 1. /privacy §5
class PrivacyB2BOutreachTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = text("/privacy")
        cls.ko = text("/privacy?lang=ko")

    def test_section5_exists_with_all_required_elements(self):
        for html, path in ((self.en, "/privacy"), (self.ko, "/privacy?lang=ko")):
            self.assertIn("5. B2B outreach emails", html, path)
            for needle in ("B2B", "legitimate interest", "Art. 21", "right to object",
                           "10 business days", "5 working days", "suppression list",
                           "unsubscribe", "tracking pixels", "open tracking", "click tracking",
                           "Data controller", "ParcelDie (Republic of Korea)",
                           "support@parceldie.com", "mailto:support@parceldie.com",
                           "public company registries", "opt-out", "Spam Act 2003",
                           "ICO", "Art. 6(1)(f)"):
                self.assertIn(needle, html, "%s missing %r" % (path, needle))

    def test_section5_is_after_what_we_do_not_do_and_before_payments(self):
        h = self.en
        order = [h.index("4. What we do not do"), h.index("5. B2B outreach emails"),
                 h.index("6. Payments"), h.index("7. Who processes your data"),
                 h.index("8. Data retention"), h.index("9. Security"), h.index("10. Contact")]
        self.assertEqual(order, sorted(order))

    def test_privacy_last_updated_date(self):
        self.assertIn("Last updated: December 28, 2026.", self.en)
        self.assertIn("최종 갱신: 2026년 12월 28일.", self.ko)

    def test_korean_summary_has_b2b_parity(self):
        i = self.ko.index('id="koSummary"')
        summary = self.ko[i:i + self.ko.index("</div>", i)]
        self.assertIn("B2B 영업 메일", summary)
        self.assertIn("support@parceldie.com", summary)
        self.assertIn("10영업일", summary)
        self.assertIn("5영업일", summary)
        self.assertIn("억제목록", summary)
        self.assertIn("추적 픽셀", summary)

    def test_no_personal_phone_home_address_or_name_exposed(self):
        blob = (self.en + " " + self.ko).lower()
        for needle in ("9480-2854", "9480", "010-", "+82", "운양", "gimpo", "양원",
                       "yangwon", "jeon", "jyw2854", "patandmat2854@gmail.com"):
            # patandmat2854@gmail.com is the existing site-wide support mailbox (footer/other
            # sections) — §5 itself must use support@parceldie.com, never the personal mailbox.
            if needle == "patandmat2854@gmail.com":
                sec = self.en[self.en.index("5. B2B outreach emails"):self.en.index("6. Payments")]
                self.assertNotIn(needle, sec, "personal gmail inside §5")
                continue
            self.assertNotIn(needle, blob, needle)

    def test_existing_privacy_guards_still_hold(self):
        self.assertNotIn("Stripe", self.en)
        for needle in ("pd_pass", "pd_lang", "pw_user", "pw_session", "Render", "Neon", "Paddle.com"):
            self.assertIn(needle, self.en, needle)


# --------------------------------------------------------------------------- 2. FAQ P1-P3
class ObjectionFaqP1P3Tests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pricing_en = text("/pricing")
        cls.pricing_ko = text("/pricing?lang=ko")
        cls.home_en = text("/")
        cls.home_ko = text("/ko")
        cls.gen_en = text("/dieline/mailer-box")
        cls.gen_ko = text("/dieline/mailer-box?lang=ko")
        cls.calc_en = text("/dim-weight-calculator")

    def test_p1_on_pricing_first_and_home_en_ko(self):
        q_en = "Why pay for a dieline when some sites offer free templates?"
        q_ko = "무료 도면 템플릿도 있는데 왜 돈을 내나요?"
        # pricing: first FAQ question
        pairs_en = visible_faq_pairs(section(self.pricing_en, '<section class="section faq">'))
        self.assertEqual(pairs_en[0][0], q_en)
        pairs_ko = visible_faq_pairs(section(self.pricing_ko, '<section class="section faq">'))
        self.assertEqual(pairs_ko[0][0], q_ko)
        # home EN: follows "What do I get for $5?"
        home_pairs = visible_faq_pairs(section(self.home_en, '<section class="section faq">'))
        names = [q for q, _ in home_pairs]
        self.assertIn(q_en, names)
        self.assertEqual(names[names.index(q_en) - 1], "What do I get for $5?")
        # home KO
        ko_pairs = visible_faq_pairs(section(self.home_ko, '<section class="section ko-faq" id="faq">'))
        self.assertIn(q_ko, [q for q, _ in ko_pairs])
        # the answer carries the current 14 + 14 split and honest wording
        p1_en = dict(pairs_en)[q_en]
        p1_ko = dict(pairs_ko)[q_ko]
        for needle in ("14 verified sellable structures", "14 Beta structures are preview-only",
                       "$5 Single Dieline Pass", "±1 mm tolerance by board",
                       "CUT / CREASE / GLUE", "Illustrator-compatible layered PDF (.ai)",
                       "commercial use", "14-day file-defect guarantee",
                       "Always cut a physical dummy on your production board before ordering a production run."):
            self.assertIn(needle, p1_en, needle)
        for needle in ("14종 판매 가능", "Beta 미리보기 14종은 미리보기 전용", "$4 (VAT 포함)",
                       "±1 mm 공차", "CUT / CREASE / GLUE", "일러스트레이터 호환 레이어드 PDF(.ai)",
                       "상업 이용", "14일 파일 결함 보장", "실물 더미를 잘라 접어 확인하세요"):
            self.assertIn(needle, p1_ko, needle)
        self.assertNotIn("$5", p1_ko)

    def test_no_stale_counts_or_money_back_wording(self):
        for name, html in (("pricing_en", self.pricing_en), ("pricing_ko", self.pricing_ko),
                           ("home_en", self.home_en), ("home_ko", self.home_ko),
                           ("gen_en", self.gen_en), ("gen_ko", self.gen_ko)):
            low = html.lower()
            for bad in ("100+", "11 verified", "11 sellable", "11종", "17 beta", "17종",
                        "14-day money-back", "14일 환불 보장", "money-back"):
                self.assertNotIn(bad, low, (name, bad))
        # the approved guarantee wording is used on pricing + home (EN), Korean pricing uses the KR price
        self.assertIn("14-day file-defect guarantee", self.pricing_en)
        self.assertIn("14-day file-defect guarantee", self.home_en)
        self.assertIn("14일 파일 결함 보장", self.pricing_ko)
        self.assertIn("14일 파일 결함 보장", self.home_ko)

    def test_p2_on_structure_page_first_faq_and_pricing_expansion(self):
        q_en = "Does one $5 pass cover a different size, board or format?"
        q_ko = "$4 (VAT 포함) 이용권 1장으로 다른 치수·원지·형식도 되나요?"
        gen_block = section(self.gen_en, '<section class="section gen-maker-section"')
        g_en = visible_faq_pairs(gen_block)
        self.assertEqual(g_en[0][0], q_en)
        self.assertIn("90-day re-download link on the thank-you page", g_en[0][1])
        self.assertIn("Illustrator-compatible layered PDF (.ai)", g_en[0][1])
        self.assertIn("A different size or board is a new design.", g_en[0][1])

        gen_ko_block = section(self.gen_ko, '<section class="section gen-maker-section"')
        g_ko = visible_faq_pairs(gen_ko_block)
        self.assertEqual(g_ko[0][0], q_ko)
        self.assertNotIn("$5", g_ko[0][1])
        self.assertIn("90일 재다운로드 링크", g_ko[0][1])

        # /pricing "What counts as one dieline?" is expanded with the same rule
        pe = dict(visible_faq_pairs(section(self.pricing_en, '<section class="section faq">')))
        pk = dict(visible_faq_pairs(section(self.pricing_ko, '<section class="section faq">')))
        self.assertIn("90-day re-download link on the thank-you page", pe["What counts as one dieline?"])
        self.assertIn("90일 재다운로드 링크", pk["도면 1개는 어떻게 세나요?"])

    def test_p3_microcopy_in_calculator_and_home_js(self):
        js = get("/static/js/calculator.js").data.decode()
        wedge = get("/static/js/wedge.js").data.decode()
        css = get("/static/css/app.css").data.decode()
        for needle in ("Stock sizes jump to the next inch — in our worked example, the next stock box bills 22.2% more per parcel.",
                       "open pre-filled in the dieline generator: 2D, 3D fold preview and fit check are free; the clean 1:1 file is a one-time $5 pass when the fit is right.",
                       "규격 박스는 다음 인치 단위로 커져서 더 비쌉니다",
                       "위에서 고른 여유(clearance)와 원지 두께로 계산된 정확한 추천 내경이 도면 생성기에 미리 채워져 열립니다",
                       "1:1 깨끗한 파일만 ",
                       "dimCtaPre", "res-cta-pre", "data-ko-price", "KO_PRICE"):
            self.assertIn(needle, js, needle)
        self.assertNotIn("$5 pass when the fit is right.' + KO_PRICE", js)
        # home hero wedge: same micro-copy without the static worked-example 22.2% figure
        self.assertIn("Stock sizes jump to the next inch — and the next stock box up bills more per parcel.", wedge)
        self.assertIn("open pre-filled in the dieline generator: 2D, 3D fold preview and fit check are free; the clean 1:1 file is a one-time $5 pass when the fit is right.", wedge)
        self.assertIn("wedgeCtaPre", wedge)
        self.assertNotIn("22.2%", wedge.split("WEDGE_CTA_PRE = ")[1].split(";")[0])
        self.assertIn(".res-cta-pre", css)
        self.assertIn(".wedge-cta-pre", css)
        self.assertIn(".res-export-note", css)
        # the P3 paragraph sits before the CTA button in the rendered result code
        self.assertLess(js.index("dimCtaPre"), js.index('id="dimGenLink"'))

    def test_calculator_js_still_has_tracking_and_listener_contract(self):
        js = get("/static/js/calculator.js").data.decode()
        self.assertIn("dim_calc_completed", js)
        self.assertIn("page: 'calculator'", js)
        self.assertIn("if (userTriggered && sig !== lastSig)", js)
        self.assertIn("run(false);", js)
        self.assertIn("[els.unit, els.weightUnit, els.carrier, els.boardT, els.boxStyle].forEach(function (el) {\n    if (el) el.addEventListener('change', run);", js)
        self.assertIn("if (a) track('dim_open_optimal_dieline');", js)


# --------------------------------------------------------------------------- 3. FAQPage JSON-LD 1:1 parity
class FaqJsonLdParityTests(unittest.TestCase):
    CASES = [
        ("/pricing", '<section class="section faq">'),
        ("/pricing?lang=ko", '<section class="section faq">'),
        ("/", '<section class="section faq">'),
        ("/ko", '<section class="section ko-faq" id="faq">'),
        ("/dieline/mailer-box", '<div class="faq gen-faq">'),
        ("/dieline/mailer-box?lang=ko", '<div class="faq gen-faq">'),
        ("/dim-weight-calculator", '<section class="section faq">'),
        ("/dim-weight-calculator?lang=ko", '<section class="section faq">'),
        ("/sheet-calculator", '<section class="section faq">'),
        ("/sheet-calculator?lang=ko", '<section class="section faq">'),
    ]

    def _extract(self, html, marker):
        i = html.index(marker)
        if marker.startswith('<div'):
            end = "</div>"
            # the FAQ div contains nested <p> only (no nested div) -> first </div> closes it
            return html[i:html.index(end, i)]
        return html[i:html.index("</section>", i)]

    def test_jsonld_matches_visible_faq_one_to_one(self):
        for path, marker in self.CASES:
            with self.subTest(path=path):
                html = text(path)
                faq = faq_ld(html)
                self.assertIsNotNone(faq, path)
                visible = visible_faq_pairs(self._extract(html, marker))
                ld_pairs = [(q["name"], q["acceptedAnswer"]["text"]) for q in faq["mainEntity"]]
                self.assertEqual(len(ld_pairs), len(visible), path)
                for (lq, la), (vq, va) in zip(ld_pairs, visible):
                    self.assertEqual(lq, vq, path)
                    self.assertEqual(la, va, path)

    def test_pricing_and_home_jsonld_contain_p1(self):
        pe = faq_ld(text("/pricing"))
        pk = faq_ld(text("/pricing?lang=ko"))
        self.assertEqual(pe["mainEntity"][0]["name"],
                         "Why pay for a dieline when some sites offer free templates?")
        self.assertEqual(pk["mainEntity"][0]["name"], "무료 도면 템플릿도 있는데 왜 돈을 내나요?")
        for path, needle in (("/", "Why pay for a dieline when some sites offer free templates?"),
                             ("/ko", "무료 도면 템플릿도 있는데 왜 돈을 내나요?")):
            names = [q["name"] for q in faq_ld(text(path))["mainEntity"]]
            self.assertIn(needle, names, path)
        # every FAQPage JSON-LD on these pages parses as valid JSON
        for path in ("/", "/ko", "/pricing", "/pricing?lang=ko", "/dieline/mailer-box", "/dim-weight-calculator"):
            self.assertTrue(ld_blocks(text(path)), path)


# --------------------------------------------------------------------------- 4. locale-aware default units
class CalculatorDefaultUnitsTests(unittest.TestCase):
    @staticmethod
    def _selection(html):
        du = re.search(r'<select id="dimUnit".*?</select>', html, re.S).group(0)
        wu = re.search(r'<select id="weightUnit".*?</select>', html, re.S).group(0)
        def chosen(s):
            m = re.search(r'<option value="([^"]+)" selected>', s)
            return m.group(1) if m else None
        vals = dict(re.findall(r'id="(dimL|dimW|dimH|weightValue)"[^>]*value="([^"]*)"', html))
        return chosen(du), chosen(wu), vals

    def test_us_english_defaults_to_in_and_lb(self):
        for headers in ({}, {"Accept-Language": "en-US,en;q=0.9"}, {"CF-IPCountry": "US"},
                        {"CF-IPCountry": "US", "Accept-Language": "en-GB"}):
            du, wu, vals = self._selection(text("/dim-weight-calculator", headers))
            self.assertEqual((du, wu), ("in", "lb"), headers)
            self.assertEqual((vals["dimL"], vals["dimW"], vals["dimH"], vals["weightValue"]),
                             ("13", "8.7", "4.7", "1.98"), headers)

    def test_metric_locales_and_korean_default_to_mm_and_g(self):
        for headers in ({"Accept-Language": "en-GB,en;q=0.9"}, {"Accept-Language": "en-AU"},
                        {"Accept-Language": "en-CA"}, {"Accept-Language": "de-DE,de;q=0.9"},
                        {"Accept-Language": "fr-FR"}, {"Accept-Language": "ja-JP"},
                        {"CF-IPCountry": "GB"}, {"CF-IPCountry": "AU"}, {"CF-IPCountry": "DE"}):
            du, wu, vals = self._selection(text("/dim-weight-calculator", headers))
            self.assertEqual((du, wu), ("mm", "g"), headers)
            self.assertEqual((vals["dimL"], vals["dimW"], vals["dimH"], vals["weightValue"]),
                             ("330", "220", "120", "900"), headers)
        # Korean UI is always metric, even from a US browser/IP
        du, wu, vals = self._selection(text("/dim-weight-calculator?lang=ko",
                                            {"Accept-Language": "en-US", "CF-IPCountry": "US"}))
        self.assertEqual((du, wu), ("mm", "g"))
        # Korean text present, English default label absent
        ko = text("/dim-weight-calculator?lang=ko")
        self.assertIn("내 박스 계산하기", ko)
        self.assertNotIn("Calculate my box", ko)

    def test_explicit_query_param_overrides_locale_default(self):
        # US English + ?unit=mm -> metric input
        du, wu, vals = self._selection(text("/dim-weight-calculator?unit=mm",
                                             {"Accept-Language": "en-US", "CF-IPCountry": "US"}))
        self.assertEqual((du, wu), ("mm", "g"))
        self.assertEqual(vals["dimL"], "330")
        # metric browser + ?unit=in -> in + lb
        du, wu, vals = self._selection(text("/dim-weight-calculator?unit=in",
                                             {"Accept-Language": "en-GB", "CF-IPCountry": "GB"}))
        self.assertEqual((du, wu), ("in", "lb"))
        self.assertEqual(vals["dimL"], "13")
        # cm + explicit wunit
        du, wu, vals = self._selection(text("/dim-weight-calculator?unit=cm&wunit=kg",
                                             {"Accept-Language": "en-US"}))
        self.assertEqual((du, wu), ("cm", "kg"))
        self.assertEqual((vals["dimL"], vals["weightValue"]), ("33", "0.9"))
        # ?weight_unit= alias works and leaves dimension default alone
        du, wu, _ = self._selection(text("/dim-weight-calculator?weight_unit=oz",
                                         {"Accept-Language": "en-US"}))
        self.assertEqual((du, wu), ("in", "oz"))

    def test_default_payloads_give_the_same_worked_example_answer(self):
        c = APP.test_client()
        mm = c.post("/api/dim/calculate", json={
            "product": {"L": 330, "W": 220, "H": 120, "unit": "mm"},
            "weight": {"value": 900, "unit": "g"}, "padding_mm": 5,
            "carrier": "ups_daily", "board_t": 1.5, "box_style": "mailer-box"}).get_json()
        inch = c.post("/api/dim/calculate", json={
            "product": {"L": 13, "W": 8.7, "H": 4.7, "unit": "in"},
            "weight": {"value": 1.98, "unit": "lb"}, "padding_mm": 5,
            "carrier": "ups_daily", "board_t": 1.5, "box_style": "mailer-box"}).get_json()
        self.assertTrue(mm["ok"] and inch["ok"])
        self.assertEqual((mm["snug"]["billable_weight"], mm["oversize"]["billable_weight"]), (7.0, 9.0))
        self.assertEqual((inch["snug"]["billable_weight"], inch["oversize"]["billable_weight"]), (7.0, 9.0))
        self.assertEqual(mm["savings"]["billable_pct_saved"], 22.2)
        self.assertEqual(inch["savings"]["billable_pct_saved"], 22.2)
        self.assertEqual(mm["unit_label"], inch["unit_label"])
        # API contract intact: unit label, divisor & rounding stay carrier-driven
        self.assertEqual(inch["carrier"]["divisor"], 139)
        self.assertAlmostEqual(inch["snug"]["inner"]["L"], 343.0, delta=1.0)
        self.assertEqual(inch["product"]["unit"], "in")

    def test_carrier_formulas_unchanged_for_metric_and_imperial_submissions(self):
        c = APP.test_client()
        for carrier, exp in (("ups_daily", 139), ("ups_retail", 166), ("fedex", 139),
                             ("usps", 139), ("dhl", 5000), ("amazon_fba", 139)):
            with self.subTest(carrier=carrier):
                j = c.post("/api/dim/calculate", json={
                    "product": {"L": 13, "W": 8.7, "H": 4.7, "unit": "in"},
                    "weight": {"value": 2, "unit": "lb"}, "padding_mm": 5,
                    "carrier": carrier, "board_t": 1.5, "box_style": "mailer-box"}).get_json()
                self.assertTrue(j["ok"], carrier)
                self.assertEqual(j["carrier"]["divisor"], exp, carrier)

    def test_calculator_js_renders_result_dims_in_selected_unit_and_exports_note(self):
        js = get("/static/js/calculator.js").data.decode()
        for needle in ("var du = String((r.product && r.product.unit) || els.unit.value || 'mm').toLowerCase();",
                       "Inside (' + du + ')", "안치수 (' + du + ')",
                       "Dieline files export at exact 1:1 true scale in mm (25.4 mm = 1 in)",
                       "도면 파일은 위에서 고른 단위와 관계없이 항상 정확한 1:1 실척 mm(25.4 mm = 1 in)로 내보내집니다.",
                       "dimExportNote", "convertDimInputs", "convertWeightInput",
                       "localStorage.getItem(UNIT_KEY)", "localStorage.setItem(UNIT_KEY",
                       "urlUnit in DIM_MM", "urlWUnit in WEIGHT_G"):
            self.assertIn(needle, js, needle)
        # res-cta did not keep the old hard-coded mm-only table header
        self.assertNotIn("T('Inside (mm)'", js)
        self.assertNotIn("mm(snug.inner.L) + ' × '", js)

    def test_calculator_aside_has_mm_export_note(self):
        for path, needle in (("/dim-weight-calculator", "always export at exact 1:1 true scale in mm"),
                             ("/dim-weight-calculator?lang=ko", "정확한 1:1 실척 mm")):
            self.assertIn(needle, text(path), path)

    def test_accept_language_helper_unit_cases(self):
        self.assertTrue(A._accept_language_imperial("en-US,en;q=0.9"))
        self.assertTrue(A._accept_language_imperial("en"))
        self.assertFalse(A._accept_language_imperial("en-GB,en;q=0.9"))
        self.assertFalse(A._accept_language_imperial("en-AU"))
        self.assertFalse(A._accept_language_imperial("en-CA"))
        self.assertFalse(A._accept_language_imperial("de-DE"))
        self.assertFalse(A._accept_language_imperial("fr-FR,fr;q=0.9"))
        self.assertFalse(A._accept_language_imperial("ja-JP"))
        self.assertIsNone(A._accept_language_imperial(""))
        self.assertIsNone(A._accept_language_imperial("*"))
        self.assertTrue(A._accept_language_imperial("es-US,es;q=0.9"))


if __name__ == "__main__":
    unittest.main()
