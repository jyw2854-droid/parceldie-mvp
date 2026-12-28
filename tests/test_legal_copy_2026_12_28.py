"""Regression tests for the ParcelDie legal / policy copy fixes of 2026-12-28.

From products/legal-tax-audit-2026-12-28/LEGAL_AUDIT.md (ParcelDie items P-02, P-03, P-04, P-05,
P-09, P-10), limited to non-identity fixes — no operator name, street address, phone number or
Korean business registration number is added (the owner deferred identity disclosure).

1. Paddle Merchant-of-Record sentence on Terms and Refund; no \"Stripe\" anywhere (privacy).
2. Privacy: Paddle.js / Paddle Retain (ProfitWell: pw_user, pw_session) disclosed next to
   pd_pass (365 days, HttpOnly) and pd_lang (30 days); the day counts are printed from the same
   constants app.py uses to set the cookies. Processor list (Render, Neon, Paddle) + deletion
   email patandmat2854@gmail.com.
3. Refund: statutory withdrawal rights (KR 7-day, EU/EEA/UK 14-day with immediate-access consent
   note) preserved instead of a bare \"at our discretion\" / \"재량\" rule; Korean summary says
   $4 (VAT 포함), not 단건($5).
4. Launch Event end date (24 January 2027) on Terms / Refund / Pricing; Terms has a governing-law
   and statutory-consumer-rights clause.
5. Old \"No tracking cookies\" / \"추적 쿠키 없음\" absolute claims are gone.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_legal_copy_2026_12_28 -v
"""
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-legal-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "patandmat2854@gmail.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

MOR_SENTENCE = ("Our order process is conducted by our online reseller Paddle.com. "
                "Paddle.com is the Merchant of Record for all our orders. "
                "Paddle provides all customer service inquiries and handles returns.")
MOR_KO = "Paddle.com이 모든 주문의 판매자(Merchant of Record)이며"
SUPPORT_EMAIL = "patandmat2854@gmail.com"


def get(path):
    """Fresh client per call: a ?lang=ko request stores pd_lang=ko for 30 days."""
    return APP.test_client().get(path)


def read_tpl(name):
    with open(os.path.join(ROOT, "templates", name), encoding="utf-8") as fh:
        return fh.read()



def text(path):
    r = get(path)
    assert r.status_code == 200, (path, r.status_code)
    return r.get_data(as_text=True)


class PaddleMerchantOfRecordTests(unittest.TestCase):
    def test_mor_sentence_on_terms_and_refund(self):
        for path in ("/terms", "/refund"):
            html = text(path)
            self.assertIn(MOR_SENTENCE, html, path)
            # the Korean summary on the Korean views also names Paddle.com as Merchant of Record
            self.assertIn(MOR_KO, text(path + "?lang=ko"), path + "?lang=ko")

    def test_privacy_has_no_stripe_and_names_paddle_only(self):
        tpl = read_tpl("privacy.html")
        self.assertNotIn("Stripe", tpl)
        self.assertNotIn("stripe", tpl.lower())
        for path in ("/privacy", "/privacy?lang=ko"):
            html = text(path)
            self.assertNotIn("Stripe", html, path)
            self.assertIn("Paddle.com", html, path)
            self.assertIn("Merchant of Record", html, path)

    def test_privacy_discloses_profitwell_cookies_alongside_first_party_cookies(self):
        for path in ("/privacy", "/privacy?lang=ko"):
            html = text(path)
            for needle in ("Paddle.js", "ProfitWell", "public.profitwell.com", "pw_user", "pw_session",
                           "pd_pass", "pd_lang", "HttpOnly", "SameSite=Lax"):
                self.assertIn(needle, html, "%s missing %s" % (path, needle))

    def test_privacy_names_processors_and_deletion_email(self):
        for path in ("/privacy", "/privacy?lang=ko"):
            html = text(path)
            for needle in ("Render", "Neon", "Paddle.com", "PostgreSQL",
                           "mailto:%s" % SUPPORT_EMAIL, "30 days", "5 years", "3 years"):
                self.assertIn(needle, html, "%s missing %s" % (path, needle))


class CookieDurationTests(unittest.TestCase):
    def test_cookie_day_counts_come_from_the_same_constants_as_set_cookie(self):
        # The constants used by set_cookie() ...
        self.assertEqual(A.PASS_COOKIE_AGE, 365 * 86400)
        self.assertEqual(A.LANG_COOKIE_AGE, 30 * 86400)
        self.assertEqual(A.PASS_COOKIE_DAYS, 365)
        self.assertEqual(A.LANG_COOKIE_DAYS, 30)
        # ... are exactly the numbers the privacy policy prints.
        en = text("/privacy")
        ko = text("/privacy?lang=ko")
        self.assertIn("up to <strong>365 days</strong>", en)
        self.assertIn("<strong>30 days</strong>", en)
        self.assertIn("최대 365일", ko)
        self.assertIn("30일", ko)

    def test_real_cookie_max_age_matches_the_policy(self):
        c = APP.test_client()
        # pd_lang: 30 days
        r = c.get("/ko")
        sc = r.headers.get("Set-Cookie", "")
        self.assertIn("pd_lang=ko", sc)
        self.assertIn("Max-Age=%d" % (30 * 86400), sc)
        # pd_pass: 365 days, HttpOnly
        c2 = APP.test_client()
        j = c2.post("/api/checkout", json={"tier": "single", "sandbox": True}).get_json()
        r2 = c2.post("/api/checkout/sandbox-complete", json={"order_id": j["order_id"]})
        sc2 = r2.headers.get("Set-Cookie", "")
        self.assertIn("pd_pass=", sc2)
        self.assertIn("HttpOnly", sc2)
        self.assertIn("Max-Age=%d" % (365 * 86400), sc2)

    def test_app_source_uses_the_pass_cookie_constant_not_a_stray_literal(self):
        with open(os.path.join(ROOT, "app.py"), encoding="utf-8") as fh:
            src = fh.read()
        self.assertNotIn("max_age=60 * 60 * 24 * 365", src)
        self.assertGreaterEqual(src.count("max_age=PASS_COOKIE_AGE"), 3)


class RefundStatutoryRightsTests(unittest.TestCase):
    def test_refund_preserves_statutory_rights_in_both_languages(self):
        en = text("/refund")
        ko = text("/refund?lang=ko")
        # no bare discretionary rule
        self.assertNotIn("refunds are at our discretion", en)
        self.assertNotIn("재량으로 처리합니다", ko)
        for needle in ("Nothing in this policy limits any right you have under mandatory consumer-protection law",
                       "7-day unconditional withdrawal right for consumers in South Korea",
                       "14-day right of withdrawal for consumers in the EU/EEA/UK",
                       "consent to immediate access",
                       "paddle.net",
                       "within 14 days of the transaction"):
            self.assertIn(needle, en, "EN /refund missing %s" % needle)
        for needle in ("소비자보호법상 강행 규정에 따른 권리를 제한하지 않습니다",
                       "7일 무조건 청약철회권",
                       "14일 철회권",
                       "즉시 제공에 동의하고 철회권을 상실",
                       "paddle.net"):
            self.assertIn(needle, ko, "KO /refund missing %s" % needle)
        # Terms section 8 carries the same preservation rule
        terms = text("/terms")
        self.assertIn("7-day unconditional withdrawal right for consumers in South Korea", terms)
        self.assertIn("14-day right of withdrawal for consumers in the EU/EEA/UK", terms)

    def test_refund_korean_summary_uses_the_actual_kr_price(self):
        for path in ("/refund", "/refund?lang=ko"):
            html = text(path)
            self.assertIn("$4 (VAT 포함)", html, path)
            self.assertNotIn("단건($5)", html, path)
            self.assertNotIn("$5)", html, path)  # no Single($5) Korean summary
        # KO view itself never quotes the US $5 price
        self.assertNotIn("$5", text("/refund?lang=ko"))


class LaunchDateAndGoverningLawTests(unittest.TestCase):
    def test_launch_event_end_date_on_terms_refund_pricing(self):
        for path in ("/terms", "/refund", "/pricing"):
            self.assertIn("24 January 2027", text(path), path)
        for path in ("/terms?lang=ko", "/refund?lang=ko", "/pricing?lang=ko"):
            self.assertIn("2027년 1월 24일", text(path), path)
        # the old price is never shown as a strikethrough / regular price
        for path in ("/terms", "/refund", "/pricing"):
            html = text(path)
            self.assertNotIn("$7", html, path)
            self.assertNotIn("normally", html.lower(), path)

    def test_terms_has_governing_law_and_statutory_consumer_rights_clause(self):
        en = text("/terms")
        self.assertIn("Governing law and statutory consumer rights", en)
        self.assertIn("These Terms are governed by the laws of the Republic of Korea", en)
        self.assertIn("Mandatory consumer-protection laws in your country of residence continue to apply", en)
        ko = text("/terms?lang=ko")
        self.assertIn("법정 소비자 권리", ko)
        self.assertIn("7일 무조건 청약철회권", ko)


class NoIdentityAndNoStaleTrackingClaimTests(unittest.TestCase):
    def test_no_identity_fields_were_added(self):
        blob = " ".join(text(p) for p in ("/terms", "/privacy", "/refund", "/pricing")).lower()
        # same PII guard needles as tests/test_api.py (split so this file holds no plaintext PII)
        for needle in ("\uc804\uc591\uc6d0", "yang" + "won", "jyw" + "2854", "jeon" + "yangwon",
                       "9480" + "-" + "2854"):
            self.assertNotIn(needle.lower(), blob)
        for forbidden in ("사업자등록", "business registration number", "통신판매업"):
            self.assertNotIn(forbidden, blob)

    def test_old_absolute_no_tracking_cookie_claim_is_gone(self):
        for path in ("/", "/ko", "/pricing", "/terms", "/privacy", "/refund", "/terms?lang=ko",
                     "/privacy?lang=ko", "/refund?lang=ko", "/pricing?lang=ko"):
            html = text(path)
            self.assertNotIn("No tracking cookies", html, path)
            self.assertNotIn("추적 쿠키 없음", html, path)
        home = text("/")
        self.assertIn("No auto-renewal. No advertising or own analytics cookies.", home)
        self.assertIn("자체 광고·분석 쿠키 없음", text("/ko"))

    def test_template_sources_carry_no_stale_claim(self):
        for name in ("terms.html", "privacy.html", "refund.html", "pricing.html", "base.html", "ko.html"):
            tpl = read_tpl(name)
            self.assertNotIn("No tracking cookies", tpl, name)
            self.assertNotIn("추적 쿠키 없음", tpl, name)
            self.assertNotIn("Paddle or Stripe", tpl, name)


if __name__ == "__main__":
    unittest.main()
