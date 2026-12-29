"""2026-12-29 chairman legal cleanup #2, #3, #5 (ParcelDie).

#2 File format / dimension units / licence scope / 14-day defect fix-or-refund procedure
   written explicitly on /terms, /refund, /pricing and the footer (EN + KO):
     - SVG, vector PDF, DXF, Illustrator-compatible layered PDF (.ai), 1:1 true scale,
       separate CUT / CREASE / GLUE / BLEED layers;
     - dimensions entered in mm or inches (in), files always export at 1:1 (25.4 mm = 1 in);
     - licence covers your own or your clients' packaging and your print shop, forbids
       reselling / redistributing the dieline template files or building a competing service;
     - file defect (wrong geometry, missing layer, scale error, broken lines, unopenable file,
       panel mismatch) or print-shop file-defect rejection -> fix or full refund within 14 days
       of purchase; email support@parceldie.com with order/receipt number, defect description or
       screenshot and the print-shop rejection; buyer input mistakes excluded; statutory
       withdrawal rights (KR 7-day, EU/EEA/UK 14-day) are never excluded.

#3 Seller contact (support@parceldie.com) consistency, privacy collection / purpose /
   retention / deletion, Paddle (Merchant of Record) payment + tax + card handling (our
   server never stores a card number), statutory consumer rights cross-reference.

#5 No residual answer-dimension / volume / double-wall / clearance formulas on the free pages
   (/, /ko, /dim-weight-calculator EN+KO, /pricing, /dielines, footer, FAQ, FAQPage JSON-LD,
   /llms.txt); carrier divisors and before/after billable weight stay.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_legal_directive_2026_12_29 -v
"""
import html as html_mod
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-legal-directive-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402

APP = A.app
APP.config["TESTING"] = True


def text(path):
    """Fresh client per call so a ?lang=ko cookie never leaks into the next fetch."""
    r = APP.test_client().get(path)
    assert r.status_code == 200, (path, r.status_code)
    return r.get_data(as_text=True)


def plain(html):
    return html_mod.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)))


class FileFormatUnitsLicenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.terms = text("/terms")
        cls.terms_ko = text("/terms?lang=ko")
        cls.refund = text("/refund")
        cls.refund_ko = text("/refund?lang=ko")
        cls.pricing = text("/pricing")
        cls.pricing_ko = text("/pricing?lang=ko")

    def test_terms_file_formats_layers_and_units(self):
        for html, path in ((self.terms, "/terms"), (self.terms_ko, "/terms?lang=ko")):
            for needle in ("SVG, vector PDF, DXF and AI", "CUT, CREASE, GLUE and BLEED layers",
                           "millimetres (mm) or inches (in)", "25.4 mm = 1 in"):
                self.assertIn(needle, html, "%s missing %s" % (path, needle))
        ko = plain(self.terms_ko)
        for needle in ("CUT / CREASE / GLUE / BLEED 레이어 분리", "mm 또는 in", "25.4 mm = 1 in"):
            self.assertIn(needle, ko, needle)

    def test_terms_licence_scope_includes_clients_and_bans_competing_service(self):
        for needle in ("for you or for your clients", "send the files to your printer or die maker",
                       "build or supply a competing dieline or packaging-template service",
                       "sublicense or redistribute"):
            self.assertIn(needle, self.terms, needle)
        ko = plain(self.terms_ko)
        for needle in ("자사·고객사", "인쇄소에 전달", "경쟁 도면·템플릿 서비스", "재판매·재배포"):
            self.assertIn(needle, ko, needle)

    def test_terms_14_day_procedure_details(self):
        for needle in ("wrong geometry", "order or receipt number", "description or screenshot of the defect",
                       "14 days of your claim", "refund you in full within 14 days"):
            self.assertIn(needle, self.terms, needle)
        ko = plain(self.terms_ko)
        for needle in ("잘못된 도면 기하", "주문·영수증 번호", "결함 설명·스크린샷", "접수일로부터 14일 이내"):
            self.assertIn(needle, ko, needle)

    def test_refund_page_carries_format_licence_and_claim_evidence(self):
        for needle in ("Wrong geometry", "order or receipt number", "description or screenshot of the defect",
                       "SVG, vector PDF, DXF and an Illustrator-compatible layered PDF (.ai)",
                       "CUT / CREASE / GLUE / BLEED layers", "mm or inches (in)",
                       "build a competing service", "resell or redistribute"):
            self.assertIn(needle, self.refund, needle)
        ko = plain(self.refund_ko)
        for needle in ("잘못된 도면 기하", "주문번호(또는 영수증 번호)", "결함 설명 또는 스크린샷",
                       "CUT / CREASE / GLUE / BLEED 레이어", "mm 또는 in", "경쟁 서비스 구축", "재판매·재배포"):
            self.assertIn(needle, ko, needle)

    def test_pricing_states_formats_units_licence_and_claim_step(self):
        for needle in ("Every file is 1:1 true scale with separate CUT / CREASE / GLUE / BLEED layers",
                       "enter dimensions in mm or inches (in)", "25.4 mm = 1 in",
                       "for your own or your clients", "building a competing service",
                       "wrong geometry", "order or receipt number", "support@parceldie.com"):
            self.assertIn(needle, self.pricing, needle)
        ko = plain(self.pricing_ko)
        for needle in ("CUT / CREASE / GLUE / BLEED 레이어", "mm 또는 in", "자사·고객사의 실제 박스·패키징",
                       "경쟁 서비스 구축", "잘못된 도면 기하", "주문·영수증 번호", "support@parceldie.com"):
            self.assertIn(needle, ko, needle)

    def test_footer_carries_compact_legal_summary_on_every_page(self):
        for path in ("/", "/ko", "/pricing", "/dim-weight-calculator"):
            html = text(path)
            self.assertIn("footer-legal", html, path)
        home = text("/")
        for needle in ("Paid files: 1:1 true-scale SVG", "CUT / CREASE / GLUE / BLEED layers",
                       "reselling, redistributing or building a competing service", "within 14 days",
                       "Statutory consumer rights", "support@parceldie.com"):
            self.assertIn(needle, home, needle)
        ko = plain(text("/ko"))
        for needle in ("유료 파일: 1:1 실척 SVG", "CUT / CREASE / GLUE / BLEED 레이어",
                       "경쟁 서비스 구축은 금지", "14일 이내 수정 또는 전액 환불",
                       "법정 소비자 권리", "support@parceldie.com"):
            self.assertIn(needle, ko, needle)


class PrivacyPaddleStatutoryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.en = text("/privacy")
        cls.ko = text("/privacy?lang=ko")
        cls.terms = text("/terms")
        cls.refund = text("/refund")

    def test_privacy_collection_purpose_retention_deletion_summary(self):
        for needle in ("In short — what, why and how long", "to deliver your pass and handle refunds",
                       "5 years for payment and supply records", "3 years for withdrawal and dispute records",
                       "To request deletion, access or correction", "we respond within 30 days"):
            self.assertIn(needle, self.en, needle)
        ko = plain(self.ko)
        for needle in ("수집 항목 · 이용 목적 · 보관 기간", "이용권 제공과 환불·문의 처리 목적",
                       "5년", "3년", "삭제 요청", "30일 이내에 처리합니다"):
            self.assertIn(needle, ko, needle)

    def test_privacy_paddle_merchant_of_record_payment_tax_card(self):
        for needle in ("Paddle.com (Paddle.com Market Ltd.)", "Merchant of Record",
                       "handles payment, tax, invoicing and refunds",
                       "our server never sees or stores your card number"):
            self.assertIn(needle, self.en, needle)

    def test_statutory_withdrawal_rights_never_excluded(self):
        for html, path in ((self.terms, "/terms"), (self.refund, "/refund"), (self.en, "/privacy")):
            self.assertIn("mandatory consumer-protection law", html, path)
            self.assertIn("7-day", html, path)
            self.assertIn("14-day", html, path)
        for path in ("/terms?lang=ko", "/refund?lang=ko", "/privacy?lang=ko"):
            ko = plain(text(path))
            self.assertIn("소비자보호법", ko, path)
            self.assertIn("7일", ko, path)
            self.assertIn("14일", ko, path)

    def test_support_email_single_source_of_truth(self):
        # Only support@parceldie.com exists anywhere in the templates / app.
        blob = ""
        for root, _dirs, files in os.walk(os.path.join(ROOT, "templates")):
            for fn in files:
                with open(os.path.join(root, fn), encoding="utf-8") as fh:
                    blob += fh.read()
        with open(os.path.join(ROOT, "app.py"), encoding="utf-8") as fh:
            blob += fh.read()
        emails = set(re.findall(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}", blob))
        self.assertEqual(emails, {"support@parceldie.com"})
        self.assertEqual(A.DEFAULT_SUPPORT_EMAIL, "support@parceldie.com")
        for path in ("/terms", "/refund", "/privacy", "/", "/ko"):
            self.assertIn("support@parceldie.com", text(path), path)


class FormulaResidueRemovedTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pages = {
            "/": text("/"), "/ko": text("/ko"),
            "/dim-weight-calculator": text("/dim-weight-calculator"),
            "/dim-weight-calculator?lang=ko": text("/dim-weight-calculator?lang=ko"),
            "/pricing": text("/pricing"), "/pricing?lang=ko": text("/pricing?lang=ko"),
            "/dielines": text("/dielines"), "/dielines?lang=ko": text("/dielines?lang=ko"),
            "/llms.txt": text("/llms.txt"),
        }

    def test_no_answer_formula_strings_on_free_pages(self):
        leaks = ("0.25–0.5 in", "FEFCO 0427 build-up", "adds it to both sides",
                 "양쪽에 더합니다", "2t + 2.5t", "13.5 mm", "10.5 mm",
                 "outer_L = cavity_L", "840 in³", "1,155 in³", "840 ÷", "6.04", "8.31")
        for path, html in self.pages.items():
            for leak in leaks:
                self.assertNotIn(leak, html, "%s still has %s" % (path, leak))

    def test_stock_chip_coinciding_with_worked_example_is_hidden(self):
        for path in ("/dim-weight-calculator", "/dim-weight-calculator?lang=ko"):
            html = self.pages[path]
            self.assertEqual(html.count("14 × 10 × 6"), 0, path)
            self.assertIn("12 × 9 × 6 in", html, path)      # the rest of the stock chip list stays
            self.assertIn("14 × 10 × 8 in", html, path)

    def test_allowed_carrier_facts_and_savings_stay(self):
        calc = plain(self.pages["/dim-weight-calculator"])
        for needle in ("139 in³/lb", "166 in³/lb", "5,000 cm³/kg", "1,728 in³",
                       "9.0 lb", "7.0 lb", "2.64 lb", "22.2%"):
            self.assertIn(needle, calc, needle)
        home = plain(self.pages["/"])
        for needle in ("139 in³/lb", "166 in³/lb", "5,000 cm³/kg", "1,728 in³"):
            self.assertIn(needle, home, needle)
        llms = self.pages["/llms.txt"]
        for needle in ("139 in³/lb", "166 in³/lb", "5,000 cm³/kg", "1,728 in³", "7.0 lb", "9.0 lb"):
            self.assertIn(needle, llms, needle)


if __name__ == "__main__":
    unittest.main()
