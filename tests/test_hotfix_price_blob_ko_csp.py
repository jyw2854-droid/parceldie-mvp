"""Emergency hotfix regression tests (2026-12-25).

1. `.buy-reassure` had `flex: 1 0 100%` globally — inside the flex-column `.tier-card` pricing
   cards that stretched its HEIGHT to the card height (an 896px mint blob covering the Buy
   buttons on /pricing, /ko and mobile). It must be a content-sized block everywhere, and only
   take a full row (width) inside the horizontal, wrapping `.export-actions` parent.
2. `PD.refreshPass()` replaced `PD.payment` with `/api/pass`'s shared config, wiping `lang_ko`
   and flipping the Korean price (`$4 · 약 5,500원`) back to `$5 pass`. The merge must keep the
   page locale, and `/api/pass` must not leak the internal `mode_label` ("Paddle Billing (live)").
3. Paddle's assets need `https://cdn.paddle.com` in style-src and `https://public.profitwell.com`
   in script-src / connect-src so live pages have zero CSP console errors.
"""
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-hotfix-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "hotfix.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "patandmat2854@gmail.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import payments as pay  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

LIVE_ENV = {
    "PARCELDIE_DEMO_CHECKOUT": "0",
    "PADDLE_API_KEY": "pdl_live_apikey_test",
    "PADDLE_ENVIRONMENT": "live",
    "PADDLE_CLIENT_TOKEN": "live_client_token_test",
    "PADDLE_PRICE_SINGLE": "pri_single_test",
    "PADDLE_PRICE_PACK5": "pri_pack5_test",
    "PADDLE_PRICE_DAY30": "pri_day30_test",
    "PADDLE_WEBHOOK_SECRET": "pdl_ntfset_test",
}


class BuyReassureLayoutTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.css = cls.c.get("/static/css/app.css").data.decode()
        cls.pricing = cls.c.get("/pricing").data.decode()
        cls.ko = cls.c.get("/ko").data.decode()
        cls.gen = cls.c.get("/dieline/mailer-box").data.decode()
        cls.gen_ko = cls.c.get("/dieline/mailer-box?lang=ko").data.decode()

    def _rule(self, sel):
        m = re.search(r"(?m)^" + re.escape(sel) + r"\s*\{([^}]*)\}", self.css)
        self.assertIsNotNone(m, sel)
        return m.group(1)

    def test_buy_reassure_never_stretches_vertically_in_flex_column_cards(self):
        self.assertIn("flex-direction: column", self._rule(".tier-card"))
        body = self._rule(".buy-reassure")
        self.assertNotIn("1 0 100%", body)
        self.assertNotIn("flex-basis: 100%", body)
        self.assertIn("flex: 0 0 auto", body)
        self.assertIn("width: 100%", body)
        self.assertIn("align-self: stretch", body)
        self.assertIn("height: auto", body)
        self.assertIn("min-height: 0", body)
        self.assertIn("line-height: 1.4", body)
        self.assertIn("border-radius: 10px", body)
        self.assertNotIn("99px", body)

    def test_full_row_basis_only_in_horizontal_export_actions(self):
        body = self._rule(".export-actions .buy-reassure")
        self.assertIn("flex: 0 0 100%", body)
        for m in re.finditer(r"(?m)^([^{}\n]*\.buy-reassure[^{\n]*)\{([^}]*)\}", self.css):
            sel, body = m.group(1).strip(), m.group(2)
            if ".export-actions" in sel:
                continue
            self.assertNotRegex(body, r"flex(?:-basis)?:\s*[^;]*100%", sel)

    def test_pricing_and_ko_cards_keep_reassure_line_above_buy_buttons(self):
        # 3 paid tier cards on /pricing (each line sits directly above its Buy button) + dialog line
        cards = re.findall(r'<p class="buy-reassure">[^<]*</p>', self.pricing)
        self.assertEqual(len(cards), 3)
        for tier in ("single", "pack5", "day30"):
            self.assertRegex(
                self.pricing,
                r'<p class="buy-reassure">[^<]*</p>\s*<button[^>]*js-buy"[^>]*data-tier="%s"' % tier,
                tier)
        # /ko pricing card (one paid tier card) and generator export panel
        self.assertEqual(len(re.findall(r'<p class="buy-reassure">[^<]*</p>', self.ko)), 1)
        self.assertIn('<p class="buy-reassure" id="buyReassure">', self.gen_ko)


class KoreanLocaleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.js = cls.c.get("/static/js/main.js").data.decode()
        cls.gen_js = cls.c.get("/static/js/generator.js").data.decode()
        cls.gen_ko = cls.c.get("/dieline/mailer-box?lang=ko").data.decode()
        # English views use a fresh cookie jar: ?lang=ko now sets the 30-day pd_lang=ko preference.
        cls.gen_en = APP.test_client().get("/dieline/mailer-box").data.decode()
        cls.thanks_ko = cls.c.get("/thanks?order=ord_x&lang=ko").data.decode()
        cls.thanks_en = APP.test_client().get("/thanks?order=ord_x").data.decode()

    def test_refresh_pass_merge_keeps_page_locale_fields(self):
        self.assertNotIn("if (d.payment) PD.payment = d.payment;", self.js)
        self.assertIn("'/api/pass' + (isKo() ? '?lang=ko' : '')", self.js)
        self.assertIn("['lang_ko', 'single_display']", self.js)
        self.assertIn("next[k] === undefined && prev[k] !== undefined", self.js)

    def test_api_pass_omits_internal_mode_label_and_echoes_lang(self):
        j = APP.test_client().get("/api/pass").get_json()
        self.assertNotIn("mode_label", j["payment"])
        self.assertNotIn("Paddle Billing", json.dumps(j))
        self.assertNotIn("lang_ko", j["payment"])
        self.assertIs(j["payment"].get("lang_ko"), None)
        jko = self.c.get("/api/pass?lang=ko").get_json()
        self.assertIs(jko["payment"].get("lang_ko"), True)
        jp = APP.test_client().get("/api/pricing").get_json()
        self.assertNotIn("mode_label", jp["payment"])

    def test_live_paddle_api_pass_stays_clean_and_marks_ko(self):
        prev = A.CFG
        A.CFG = pay.PaymentConfig(dict(LIVE_ENV))
        try:
            jko = self.c.get("/api/pass?lang=ko").get_json()
            self.assertEqual(jko["payment"]["provider"], "paddle")
            self.assertEqual(jko["payment"]["paddle_client_token"], "live_client_token_test")
            self.assertIs(jko["payment"].get("lang_ko"), True)
            self.assertNotIn("mode_label", jko["payment"])
            self.assertNotIn("Paddle Billing", json.dumps(jko))
            # the internal config object keeps its label for admin/diagnostics tests
            self.assertIn("Paddle Billing (live)", A.CFG.public_config()["mode_label"])
        finally:
            A.CFG = prev

    def test_ko_mode_price_strings_never_flip_back_to_english_pass(self):
        self.assertIn("$4 · 약 5,500원", self.gen_ko)
        self.assertIn("무료 미리보기 · 이용권 없음", self.gen_ko)
        self.assertNotIn("아직 이용권 없음", self.gen_ko)
        self.assertIn("'무료 미리보기 · 이용권 없음'", self.js)
        self.assertIn("'$4 · 약 5,500원'", self.js)

    def test_checkout_closed_localized_when_lang_ko(self):
        self.assertIn("결제 창이 닫혔어요 — 결제되지 않았습니다", self.js)
        self.assertIn("var KO = true;", self.thanks_ko)
        self.assertIn("결제 창 다시 열기", self.thanks_ko)
        self.assertIn("결제 창이 닫혔어요 — 결제되지 않았습니다", self.thanks_ko)
        # English stays intact (existing /thanks tests rely on it)
        self.assertIn("var KO = false;", self.thanks_en)
        self.assertIn("Reopen checkout", self.thanks_en)
        self.assertIn("Checkout closed — no payment was taken", self.thanks_en)

    def test_generator_ko_chip_labels_and_structure_count(self):
        for ko in ("선물 창", "캐리 손잡이", "매장 걸이", "뜯는 띠"):
            self.assertIn("ko: '%s'" % ko, self.gen_js, ko)
        self.assertIn("b.textContent = T(p.label, p.ko);", self.gen_js)
        self.assertIn("'전체 ' + total + '종 구조 표시 중'", self.gen_js)
        self.assertRegex(self.gen_ko, r"전체 \d+종 구조 표시 중")
        self.assertIn('"langKo": true', self.gen_ko)


class ThanksKoreanFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.ko = cls.c.get("/thanks?order=ord_x&lang=ko").data.decode()
        cls.en = APP.test_client().get("/thanks?order=ord_x").data.decode()
        cls.js = cls.c.get("/static/js/main.js").data.decode()

    def test_thanks_renders_in_korean_with_lang_ko(self):
        for needle in ("<html lang=\"ko\">", "var KO = true;", "결제 창 다시 열기", "박스 도면으로 돌아가기",
                       "요금", "주문:", "재다운로드 링크", "실제 사진 1장 보내면", "5건 팩($19 상당) 무료",
                       'href="/dielines?lang=ko"', 'href="/ko#pricing"'):
            self.assertIn(needle, self.ko, needle)
        for english in ("Back to dielines", "Reopen checkout", "Order:", "Test-printed your box?"):
            self.assertNotIn(english, self.ko, english)
        self.assertIn('"lang_ko": true', self.ko)
        # the English page is unchanged
        for needle in ("var KO = false;", "Reopen checkout", "Back to dielines", "Order:", "Test-printed your box?"):
            self.assertIn(needle, self.en, needle)

    def test_back_and_closed_checkout_preserve_korean_flow(self):
        self.assertIn('id="thanksBack"', self.ko)
        # generator / starting page is remembered, and a ?return= path is accepted too
        self.assertIn("sessionStorage.setItem('pd_return_url'", self.js)
        self.assertIn("sessionStorage.setItem('pd_lang'", self.js)
        self.assertIn("sessionStorage.getItem('pd_return_url')", self.ko)
        self.assertIn("get('return')", self.ko)
        self.assertIn("backLink.href = backUrl", self.ko)
        # reopening with no live transaction goes back to the Korean flow, not /pricing (EN)
        self.assertIn("retUrl || '/ko#pricing'", self.ko)
        # a Paddle redirect without ?lang=ko re-enters Korean from the stored preference
        self.assertIn("sessionStorage.getItem('pd_lang')", self.ko)
        self.assertIn("u.searchParams.set('lang', 'ko')", self.ko)
        self.assertIn("window.location.replace(u.toString())", self.ko)


class FooterEscapingTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.home = cls.c.get("/").data.decode()
        cls.pricing = cls.c.get("/pricing").data.decode()
        cls.gen_ko = cls.c.get("/dieline/mailer-box?lang=ko").data.decode()
        cls.thanks_ko = cls.c.get("/thanks?lang=ko").data.decode()

    def test_footer_ampersand_not_double_escaped(self):
        for html in (self.home, self.pricing):
            for text in ("Retail &amp; Cosmetics", "Gift &amp; Bakery", "Tools &amp; Legal",
                         "File-defect guarantee &amp; refunds"):
                self.assertIn(text, html, text)
            self.assertNotIn("&amp;amp;", html)
        for html in (self.gen_ko, self.thanks_ko):
            for text in ("리테일 &amp; 화장품", "선물 &amp; 베이커리", "도구 &amp; 안내", "파일 결함 보장 &amp; 환불"):
                self.assertIn(text, html, text)
            self.assertNotIn("&amp;amp;", html)
        with open(os.path.join(ROOT, "templates", "base.html"), encoding="utf-8") as f:
            base = f.read()
        for ledger in ("'Retail &amp; Cosmetics'", "'Gift &amp; Bakery'", "'Tools &amp; Legal'",
                       "'File-defect guarantee &amp; refunds'", "'파일 결함 보장 &amp; 환불'"):
            self.assertNotIn(ledger, base)


class CspHeaderTests(unittest.TestCase):
    def test_paddle_and_profitwell_hosts_allowed_without_console_errors(self):
        c = APP.test_client()
        for path in ("/pricing", "/ko", "/dieline/mailer-box?lang=ko"):
            csp = c.get(path).headers.get("Content-Security-Policy", "")
            with self.subTest(path=path):
                self.assertIn("style-src 'self' 'unsafe-inline' https://cdn.paddle.com", csp)
                self.assertIn("script-src 'self' 'unsafe-inline' https://cdn.paddle.com https://public.profitwell.com", csp)
                self.assertIn("connect-src 'self' https://*.paddle.com https://public.profitwell.com", csp)
                self.assertIn("frame-src https://*.paddle.com", csp)
                self.assertIn("default-src 'self'", csp)


if __name__ == "__main__":
    unittest.main()
