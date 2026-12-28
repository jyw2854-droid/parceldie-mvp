"""Trust · guarantee · free samples · A4 test-fold · checkouts-closed · mockups (2026-12-25).

Covers the 7 must-ship items of the ParcelDie Trust / Checkout-Bug / Guarantee overhaul:
  1. Paddle overlay `checkout.closed` must reset the waiting state (no stuck "Checking payment").
  2. Guarantee 1-liner above Buy buttons + full Refund Policy page at /refund.
  3. Public real layered sample download: /api/sample/mailer-box-layered.svg|pdf
     (200×150×50 mm, E-flute; CUT / CREASE / BLEED layers; glued companion sample has GLUE).
  4. Free watermarked preview-resolution A4 test-fold PDF: /api/testfold/<slug>.pdf
     (no vector dieline layers; folding test only).
  5. Honest .ai labelling, instant download + 90-day re-download link, KR price note,
     and a Korean helper bar when coming from /ko (`?lang=ko`).
  6. Studio Design Mockups strip (Studio Render · Not a customer review) + $0 real-photo
     reward banner on / and /thanks.
  7. Business-style support label "ParcelDie Support" (never a raw personal name).
"""
import io
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-trust-test-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "trust.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "support@parceldie.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import printkit as pk  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

GUARANTEE = "File defective or your print shop rejects it for a file defect? We fix it or refund you within 14 days. Wrong size or board choices are not covered — always cut a physical dummy with your actual board first."
KR_NOTE = "한국 자동 할인 적용(VAT 포함) · 결제창에서 최종 금액 확인"
EN_PRICE_NOTE = "$5 Launch Event price — a regional discount is applied automatically at checkout by billing country"
KO_PRICE = "$4 (VAT 포함)"


class GuaranteeAndRefundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.refund = cls.c.get("/refund").data.decode()
        cls.pricing = cls.c.get("/pricing").data.decode()
        cls.home = cls.c.get("/").data.decode()
        cls.ko = cls.c.get("/ko").data.decode()
        # Fresh cookie jar: visiting /ko now stores pd_lang=ko for 30 days, so the English page
        # must be requested like a first-time visitor (no Korean preference cookie).
        cls.gen = APP.test_client().get("/dieline/mailer-box").data.decode()
        cls.js = cls.c.get("/static/js/main.js").data.decode()

    def test_refund_page_scope(self):
        r = self.c.get("/refund")
        self.assertEqual(r.status_code, 200)
        html = self.refund
        self.assertIn(GUARANTEE, html)
        # covered defects
        for s in ("Missing layer", "1:1 scale error", "Broken or missing lines", "File will not open",
                  "Dimension mismatch"):
            self.assertIn(s, html)
        # exclusions
        for s in ("dimension input mistakes", "Wrong board thickness", "equipment or finishing limits",
                  "Artwork / design issues"):
            self.assertIn(s, html)
        # procedure and termination (2026-12-26 #13070: fix or refund within 14 days)
        self.assertIn("14 days", html)
        self.assertIn("screenshot or email", html)
        self.assertNotIn("24 hours", html)
        self.assertIn("100% of the pass price", html)
        self.assertIn("ends the commercial-use licence", html)
        self.assertIn("Single ($5 Launch Event price)", html)
        self.assertIn("$5 Launch Event price — a regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay.", html)
        self.assertIn("5-Pack ($19)", html)
        self.assertIn("30-Day ($29)", html)
        self.assertIn("ParcelDie Support", html)

    def test_guarantee_line_above_buy_buttons(self):
        # pay dialog (every page, right above the tier buttons)
        self.assertIn('id="payGuarantee"', self.gen)
        self.assertIn(GUARANTEE, self.gen)
        # 2026-12-29 UX diet: /pricing shows the guarantee sentence ONCE, in one visible box right
        # below the price cards (id="refundScope"); it is no longer copied into every card.
        self.assertEqual(self.pricing.count(GUARANTEE), 3)   # the visible box + the folded 'Simple, fair rules' + the pay dialog
        i = self.pricing.index('id="refundScope"')
        box = self.pricing[i - 120:i + 400]
        self.assertIn('class="guarantee-line pricing-guarantee"', box)
        self.assertIn(GUARANTEE, box)
        wrap_start = self.pricing.index('<section class="wrap pricing-wrap">')
        self.assertNotIn("<details", self.pricing[wrap_start:i])   # the visible box is not inside a <details>
        # each paid card carries only the short link to the full refund policy
        starts = {t: self.pricing.index('id="%s"' % t) for t in ("single", "pack5", "day30")}
        grid_end = self.pricing.index('id="regionalPricingNote"')
        for tier in ("single", "pack5", "day30"):
            later = [v for v in starts.values() if v > starts[tier]]
            block = self.pricing[starts[tier]:min(later) if later else grid_end]
            with self.subTest(tier=tier):
                self.assertNotIn(GUARANTEE, block)
                self.assertIn('card-guarantee-link', block)
                self.assertIn('href="/refund"', block)
        # generator export bar
        self.assertIn('id="genGuarantee"', self.gen)
        # Korean landing guarantee
        self.assertIn("파일 결함 또는 인쇄소 파일 결함 거부 시 14일 이내 수정 또는 환불합니다. 치수·보드 선택 실수는 제외 — 생산 전에 반드시 실제 보드로 더미를 떠 보세요.", self.ko)
        self.assertIn('/refund', self.ko)

    def test_refund_links_and_sitemap(self):
        self.assertIn('href="/refund"', self.pricing)
        self.assertIn('href="/refund"', self.gen)
        self.assertIn('href="/refund"', self.home)
        sitemap = self.c.get("/sitemap.xml").data.decode()
        self.assertIn("<loc>https://parceldie.com/refund</loc>", sitemap)
        # terms align with the 14-day guarantee (no stale 30-day window)
        terms = self.c.get("/terms").data.decode()
        self.assertIn("14 days", terms)
        self.assertIn("File-defect guarantee &amp; refund policy", terms)

    def test_launch_rate_copy_is_clean_not_urgent(self):
        # 2026-12-26 (#13070): the regular-price / launch-rate copy is gone — one visible price only.
        for html in (self.pricing, self.gen, self.home):
            self.assertNotIn("LAUNCH EVENT", html)
            self.assertNotIn("Ends Jan 24, 2027", html)
            self.assertNotIn("Launch rate", html)
            self.assertNotIn("$7", html)
            self.assertNotIn("was-price", html)
        self.assertIn("$5 one-time", self.pricing)
        self.assertIn("$5 one-time", self.gen)
        self.assertIn("$5 Launch Event price — a regional discount is applied automatically at checkout by billing country", self.pricing)

    def test_instant_download_redownload_and_kr_note(self):
        for html in (self.pricing, self.gen):
            self.assertIn("Instant download", html)
            self.assertIn("90-day re-download link", html)
            self.assertIn("no account", html)
        # English views: one price only ($5 one-time) + a single muted regional note.
        self.assertIn(EN_PRICE_NOTE, self.pricing)
        self.assertIn(EN_PRICE_NOTE, self.gen)
        notice = "$5 Launch Event price — a regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay."
        for html in (self.pricing, self.gen, self.home):
            self.assertNotIn("₩7,000", html)
            self.assertNotIn("₩5,500", html)
            self.assertNotIn(KR_NOTE, html)
            # 2026-12-26: "$4" may appear ONLY inside the honest regional notice
            self.assertIn(notice, html)
            self.assertNotIn("$4", html.replace(notice, ""), "unexpected $4 outside the notice")
        # Korean view: one price only — the verified live KR $4 override.
        self.assertIn(KR_NOTE, self.ko)
        self.assertIn(KO_PRICE, self.ko)
        self.assertIn('href="/redownload"', self.pricing)
        # honest .ai label
        self.assertIn("Illustrator-compatible layered PDF (.ai)", self.pricing)
        self.assertIn("editable CUT / CREASE / GLUE", self.pricing)
        self.assertIn("AI (.ai) layered PDF", self.gen)

    def test_support_labeled_as_parcelledie_support(self):
        for html in (self.pricing, self.refund, self.ko, self.gen):
            self.assertIn("ParcelDie Support", html)
        self.assertIn('mailto:support@parceldie.com', self.pricing)
        # never a raw personal name
        for html in (self.pricing, self.refund, self.gen):
            self.assertNotIn("전양원", html)
            self.assertNotIn("양원", html)


class CheckoutClosedOverlayTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        c = APP.test_client()
        cls.js = c.get("/static/js/main.js").data.decode()
        cls.thanks = c.get("/thanks?order=ord_x").data.decode()

    def test_main_js_handles_checkout_closed(self):
        for needle in ("eventCallback", "checkout.closed", "onCheckoutClosed", "resetCheckoutState",
                       "stopCheckoutWatch", "setBusy(false)", "no payment was taken",
                       "Checkout window closed", "PD.handlePaddleEvent", "confirmOnce"):
            self.assertIn(needle, self.js, needle)
        # Paddle.Initialize must register the event callback
        self.assertIn("eventCallback: function (evt)", self.js)
        # old "Complete the payment in the Paddle window" wording must be gone
        self.assertNotIn("Complete the payment in the Paddle window", self.js)
        # existing Paddle wiring needles kept
        for needle in ("/api/checkout/claim", "P.Initialize", "Environment.set('sandbox')",
                       "Checkout.open", "try { ensurePaddle(); }"):
            self.assertIn(needle, self.js)
        # closing our dialog while waiting also cancels the waiter (2026-12-26 P0: active OR starting OR busy)
        self.assertIn("if (PD._checkout && (PD._checkout.active || PD._checkout.starting || PD._checkout.busy)) resetCheckoutState('')", self.js)

    def test_thanks_page_handles_paddle_events(self):
        for needle in ("pd:paddle-event", "checkout.closed", "showClosedNoPay",
                       "Checkout closed — no payment was taken", "thanksRetry", "poll(12)",
                       "pd_claim_", "redownload_url"):
            self.assertIn(needle, self.thanks, needle)


class SampleDownloadTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()

    def test_mailer_box_layered_svg(self):
        r = self.c.get("/api/sample/mailer-box-layered.svg")
        self.assertEqual(r.status_code, 200)
        self.assertIn("image/svg+xml", r.headers["Content-Type"])
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertIn("mailer-box-200x150x50mm-eflute", r.headers["X-ParcelDie-Sample"])
        svg = r.data.decode()
        for layer in ('data-layer="CUT"', 'data-layer="CREASE"', 'data-layer="BLEED"', 'data-layer="ANNOTATIONS"'):
            self.assertIn(layer, svg)
        self.assertIn('inkscape:groupmode="layer"', svg)
        self.assertIn("Mailer Box", svg)
        self.assertIn("200.0 × 150.0 × 50.0 mm", svg)
        self.assertIn("E-Flute", svg)
        self.assertIn("1:1 mm", svg)
        # genuine geometry: cut outline + crease lines present
        self.assertGreater(svg.count("<path"), 10)
        # mailer-box is snap-lock (glue-free by design) — say so honestly in the SVG desc
        self.assertNotIn('data-layer="GLUE"', svg)
        self.assertNotIn("glueHatch", svg)

    def test_glued_companion_sample_has_glue_layer(self):
        r = self.c.get("/api/sample/tuck-end-carton-layered.svg")
        self.assertEqual(r.status_code, 200)
        svg = r.data.decode()
        self.assertIn('data-layer="GLUE"', svg)
        self.assertIn("glueHatch", svg)
        self.assertIn("GLUE", svg)
        self.assertIn("Reverse Tuck End Carton", svg)

    def test_layered_pdf_sample(self):
        r = self.c.get("/api/sample/mailer-box-layered.pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data[:5], b"%PDF-")
        self.assertIn("application/pdf", r.headers["Content-Type"])
        self.assertIn("attachment", r.headers["Content-Disposition"])

    def test_samples_linked_on_pricing_home_and_ko(self):
        fresh = APP.test_client()
        pricing = fresh.get("/pricing").data.decode()
        home = fresh.get("/").data.decode()
        ko = self.c.get("/ko").data.decode()
        for html in (pricing, home, ko):
            self.assertIn("/api/sample/mailer-box-layered.svg", html)
            self.assertIn("/api/sample/mailer-box-layered.pdf", html)
            self.assertIn("/api/testfold/mailer-box.pdf", html)
        self.assertIn("/api/sample/tuck-end-carton-layered.svg", pricing)
        self.assertIn("Inspect the real file", pricing)

    def test_unknown_sample_404(self):
        self.assertEqual(self.c.get("/api/sample/nope-layered.svg").status_code, 404)
        self.assertEqual(self.c.get("/api/sample/mailer-box-layered.dxf").status_code, 404)


class FreeTestFoldTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.doc = g.build_dieline("mailer-box", "200", "150", "50", units="mm", mode="inner", board="eflute", bleed="3")
        cls.plan = pk.tile_plan(cls.doc, "a4")

    def test_testfold_endpoint(self):
        r = self.c.get("/api/testfold/mailer-box.pdf")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data[:5], b"%PDF-")
        self.assertIn("application/pdf", r.headers["Content-Type"])
        self.assertIn("attachment", r.headers["Content-Disposition"])
        self.assertIn("testfold-a4-mailer-box-200x150x50mm", r.headers["Content-Disposition"])
        self.assertIn("watermarked", r.headers["X-ParcelDie-Preview"])
        self.assertIn("no-vector-layers", r.headers["X-ParcelDie-Preview"])

    def test_testfold_defaults_to_structure_dims_and_honours_query(self):
        r = self.c.get("/api/testfold/gable-box.pdf")
        self.assertEqual(r.status_code, 200)
        r2 = self.c.get("/api/testfold/gable-box.pdf?L=200&W=150&H=80&board=eflute")
        self.assertEqual(r2.status_code, 200)
        self.assertIn("200x150x80mm", r2.headers["Content-Disposition"])
        self.assertEqual(self.c.get("/api/testfold/nope.pdf").status_code, 404)

    def test_testfold_is_raster_only_and_has_no_crease_dash_vector_layers(self):
        try:
            from pypdf import PdfReader
        except Exception:  # pragma: no cover
            self.skipTest("pypdf not installed")
        import io as _io
        r = self.c.get("/api/testfold/mailer-box.pdf")
        reader = PdfReader(_io.BytesIO(r.data))
        self.assertEqual(len(reader.pages), self.plan["pages"])
        text = ""
        for page in reader.pages:
            self.assertGreaterEqual(len(page.images), 1, "each tile must embed the preview raster")
            content = page.get_contents().get_data()
            # no dashed crease lines (the paid vector tiled PDF uses [3 1.5] 0 d)
            self.assertNotIn(b"[3 1.5] 0 d", content)
            self.assertNotIn(b"[1.2 1.6] 0 d", content)
            # the only image on the page is the watermarked preview raster (low-res: 1000 px max)
            im = page.images[0]
            self.assertLessEqual(max(im.image.size), 1001)
            text += page.extract_text() or ""
        self.assertIn("FREE A4 TEST-FOLD COPY", text)
        self.assertIn("preview resolution", text)
        self.assertIn("NO vector layers", text)
        self.assertIn("FOLDING TEST ONLY", text)
        self.assertIn("Not for print production", text)

    def test_free_testfold_does_not_bypass_paid_export(self):
        # the clean vector export stays behind the pass (402)
        r = self.c.get("/api/export/mailer-box/svg?L=200&W=150&H=50")
        self.assertEqual(r.status_code, 402)

    def test_testfold_button_and_pricing_links(self):
        gen = APP.test_client().get("/dieline/mailer-box").data.decode()
        self.assertIn('id="btnTestFold"', gen)
        self.assertIn("Free A4 test-fold PDF", gen)
        js = self.c.get("/static/js/generator.js").data.decode()
        self.assertIn("downloadTestFold", js)
        self.assertIn("'/api/testfold/' + state.slug + '.pdf?' + qs()", js)


class KoreanHelperTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()

    def test_lang_ko_generator_full_korean_ui(self):
        html = self.c.get("/dieline/mailer-box?lang=ko").data.decode()
        self.assertIn('<html lang="ko">', html)
        self.assertIn('id="koHelper"', html)
        self.assertIn("한국어 모드", html)
        # Every key tool label is Korean — no jarring switch back to English.
        for s in ("3D 접힘 미리보기", "2D 전개도", "원지 수율", "내경 길이 L", "폭 W", "높이 H",
                  "외경", "전개 원지", "도련", "E-플루트 골판지", "손잡이 컷아웃", "창 컷아웃",
                  "플라스틱 손잡이", "무료 A4 가접기 PDF", "무료 2D PNG", "3D 공유 링크",
                  "인쇄용 파일 구매", "파일 결함 또는 인쇄소 파일 결함 거부 시 14일 이내 수정 또는 환불합니다. 치수·보드 선택 실수는 제외 — 생산 전에 반드시 실제 보드로 더미를 떠 보세요.", KO_PRICE, KR_NOTE):
            self.assertIn(s, html, s)
        self.assertIn('href="/refund?lang=ko"', html)
        self.assertIn('"langKo": true', html)
        for bad in ("3D Fold Preview", "Free A4 test-fold PDF", "Watermarked PNG",
                    "화면은 영어로 표시되지만", "$5", "$7", "₩7,000", "₩5,500"):
            self.assertNotIn(bad, html, bad)
        # without ?lang=ko the page stays English and the helper bar is absent
        plain = APP.test_client().get("/dieline/mailer-box").data.decode()
        self.assertNotIn('id="koHelper"', plain)
        self.assertIn('"langKo": false', plain)
        self.assertIn("3D Fold Preview", plain)
        self.assertIn("Free A4 test-fold PDF", plain)
        self.assertIn("$5 one-time", plain)
        self.assertIn("$5 Launch Event price — a regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay.", plain)
        self.assertNotIn("₩5,500", plain)
        self.assertNotIn(KR_NOTE, plain)

    def test_ko_landing_links_carry_lang_ko(self):
        ko = self.c.get("/ko").data.decode()
        self.assertIn("/dielines?layout=3d&lang=ko", ko)
        self.assertIn("/dieline/mailer-box?lang=ko", ko)
        self.assertIn("/dieline/flip-top-box?lang=ko", ko)
        self.assertNotIn("long-carry-mailer", ko)

    def test_generator_js_keeps_lang_ko_in_url(self):
        js = self.c.get("/static/js/generator.js").data.decode()
        self.assertIn("PAGE.langKo ? '&lang=ko' : ''", js)


class StudioMockupAndRewardTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.home = cls.c.get("/").data.decode()
        cls.ko = cls.c.get("/ko").data.decode()
        cls.thanks = APP.test_client().get("/thanks").data.decode()

    def test_mockup_files_exist(self):
        # 2026-12-26: the 4 AI mockups are gone — replaced by real generator 3D renders
        # (same engine, same structure/colour preset as the card link opens).
        for fn in ("example-coffee-kraft.webp", "example-bakery-window.webp",
                   "example-pastel-skincare.webp", "example-black-gold-candle.webp"):
            self.assertTrue(os.path.exists(os.path.join(ROOT, "static", "mockups", fn)), fn)
            r = self.c.get("/static/mockups/" + fn)
            self.assertEqual(r.status_code, 200, fn)
            self.assertEqual(r.mimetype, "image/webp")
        for old in ("mailer-box-kraft.webp", "gable-box-bakery.webp",
                    "magnetic-book-box-luxury.webp", "tuck-end-skincare.webp"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, "static", "mockups", old)), old)
            self.assertEqual(self.c.get("/static/mockups/" + old).status_code, 404)
            self.assertNotIn("/static/mockups/" + old, self.home)
            self.assertNotIn("/static/mockups/" + old, self.ko)
        self.assertIn("image/webp", r.headers["Content-Type"])

    def test_home_studio_mockups_strip_honest_label(self):
        # 2026-12-26: real 3D-engine design preset cards — clicking one opens that exact box
        self.assertIn("Real 3D renders — click a box and that exact box opens", self.home)
        self.assertIn("Real 3D engine render · opens this exact box", self.home)
        for fn in ("example-coffee-kraft.webp", "example-bakery-window.webp",
                   "example-pastel-skincare.webp", "example-black-gold-candle.webp"):
            self.assertIn("/static/mockups/" + fn, self.home)
        # every card links to the generator with the SAME preset that rendered the picture
        for href in ("/dieline/mailer-box?example=coffee_kraft",
                     "/dieline/flip-top-box?example=bakery_window",
                     "/dieline/tuck-end-carton?example=pastel_skincare",
                     "/dieline/straight-tuck-end?example=black_gold_candle"):
            self.assertIn('href="%s"' % href, self.home)
        self.assertEqual(self.home.count("Real 3D engine render · opens this exact box"), 4)
        self.assertNotIn("Studio Render · Not a customer review", self.home)
        # zero fake reviews
        for bad in ("verified buyer", "5-star review", "customers love", "★★★★★"):
            self.assertNotIn(bad.lower(), self.home.lower())

    def test_ko_studio_mockups_strip(self):
        self.assertIn("실제 3D 렌더 — 누르면 그 박스가 그대로 열립니다", self.ko)
        self.assertIn("실제 3D 엔진 렌더 · 이 박스가 그대로 열림", self.ko)
        for fn in ("example-coffee-kraft.webp", "example-bakery-window.webp",
                   "example-pastel-skincare.webp", "example-black-gold-candle.webp"):
            self.assertIn("/static/mockups/" + fn, self.ko)
        self.assertIn("/dieline/mailer-box?example=coffee_kraft&amp;lang=ko", self.ko)
        self.assertNotIn("스튜디오 디자인 목업", self.ko)

    def test_photo_reward_banner_home_and_thanks(self):
        for html in (self.home, self.thanks):
            self.assertIn("Test-printed your box? Send 1 real photo", html)
            self.assertIn("FREE 5-Pack ($19 value)!", html)
            self.assertIn("$0 to enter", html)
        self.assertIn("실제 사진 1장 보내면", self.ko)
        self.assertIn("5건 팩($19 상당) 무료", self.ko)


class RedownloadFlowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()

    def _paid_order(self, tier="single"):
        order = A.STORE.create_order(tier, "paddle")
        A.STORE.complete_order(order["id"], provider_ref="txn_" + order["id"], paid=True)
        return order

    def test_claim_returns_90_day_redownload_link_that_restores_pass(self):
        order = self._paid_order()
        r = self.c.post("/api/checkout/claim", json={"order_id": order["id"], "claim_code": order["claim_code"]})
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertTrue(j["ready"])
        self.assertEqual(j["redownload_days"], 90)
        url = j.get("redownload_url", "")
        self.assertIn("/redownload/rdl_", url)
        self.assertNotIn("redownload_token", j)
        path = url.split("parceldie.com")[-1] if "parceldie.com" in url else url

        fresh = APP.test_client()   # another device / browser: no pass cookie
        self.assertFalse(fresh.get("/api/pass").get_json()["pass"].get("active"))
        got = fresh.get(path)
        self.assertEqual(got.status_code, 302)
        self.assertIn("/thanks?order=" + order["id"], got.headers["Location"])
        self.assertIn("redownload=1", got.headers["Location"])
        self.assertIn("pd_pass=", got.headers.get("Set-Cookie", ""))
        p = fresh.get("/api/pass").get_json()["pass"]
        self.assertTrue(p["active"])
        self.assertEqual(p["credits_remaining"], 1)
        # the thank-you page for a re-download load renders the restore wording
        t = fresh.get(got.headers["Location"]).data.decode()
        self.assertIn("Restoring your pass", t)

    def test_expired_and_bogus_links(self):
        order = self._paid_order()
        r = self.c.post("/api/checkout/claim", json={"order_id": order["id"], "claim_code": order["claim_code"]})
        path = r.get_json()["redownload_url"].split("parceldie.com")[-1]
        A.STORE.update_order(order["id"], redownload_expires_at="2000-01-01T00:00:00Z")
        gone = APP.test_client().get(path)
        self.assertEqual(gone.status_code, 410)
        self.assertIn("expired", gone.data.decode().lower())
        self.assertEqual(APP.test_client().get("/redownload/rdl_not_a_real_token").status_code, 404)
        self.assertEqual(APP.test_client().get("/redownload").status_code, 200)

    def test_redownload_does_not_issue_for_unpaid_order(self):
        order = A.STORE.create_order("single", "paddle")   # pending, not paid
        self.assertIsNone(A.STORE.issue_redownload_token(order["id"]))

    def test_redownload_page_explains_90_days(self):
        html = APP.test_client().get("/redownload").data.decode()
        self.assertIn("90 days", html)
        self.assertIn("no account", html)
        self.assertIn("ParcelDie Support", html)


if __name__ == "__main__":
    unittest.main()
