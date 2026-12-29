"""ParcelDie 2026-12-26 batch: public-catalog cleanup + 5 paid-launch blocker fixes + wedge honesty.

Covers (each with a regression test):
  * Catalog cleanup — 12 public structures (11 verified + cake-popup-handle-box), 90 hidden
    (HIDDEN_SLUGS keeps the code), 58 public templates, sitemap + counts match, hidden pages
    stay reachable by direct URL with noindex + Beta.
  * Real 3D design-preset cards — the 4 AI mockups are gone; the 4 new cards are screenshots of
    the generator's own 3D view at `?example=<id>` and link to that exact preset.
  * D1 — DIM optimal outside uses the FEFCO 0427 mailer double-rolled wall (production_spec
    inner_to_outer) and equals the mailer generator's outer dims.
  * D2 — gable-box Inside ↔ Outside round trip (no error, exact dims).
  * D3 — Paddle overlay is never covered by the "Waiting for checkout…" dialog (JS wiring).
  * D4 — honest regional-pricing notice next to every $5 buy surface (KR stays single $4).
  * D5 — factory-confirmation / oversized sizes lock Buy + paid export API (400) both sides.
  * Wedge honesty — no dollar without a rate, monthly only when entered, "no current box",
    already right-sized wording, "Based on:" basis line, CTA carries the computed outside size.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_cleanup_and_five_fixes -v
"""
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-cleanup-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import dimweight as dw  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import production_spec as spec  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

NOTICE = "$5 Launch Event price — a regional discount is applied automatically at checkout by billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay."


def payload(**over):
    p = {
        "unit": "in",
        "product": {"L": 7, "W": 5, "H": 2.5, "unit": "in"},
        "weight": {"value": 0.8, "unit": "lb"},
        "current_box": {"L": 10, "W": 8, "H": 5},
        "divisor_preset": "us_domestic",
        "clearance_in": 0.25,
        "box_style": "mailer-box",
        "monthly_shipments": 500,
        "rate_per_unit": 2.0,
    }
    p.update(over)
    return p


class CatalogCleanupTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_public_catalog_is_16_verified_plus_13_beta(self):
        # 2026-12-27 reopen batch 2: 11 verified + 17 Beta preview; 2026-12-28 promotion wave:
        # gable-box / two-piece-box / sleeve-box gain official codes; 2026-12-28 workhorse wave:
        # drawer-box (FEFCO 0502) + cookie-window-carton (ECMA A20.20.03.01) → 16 verified + 13 Beta
        verified = [s for s in g.STRUCTURE_ORDER if spec.is_verified(g.STRUCTURES[s].get("code"))]
        self.assertEqual(len(verified), 16)
        extra = set(spec.CATALOG_EXTRA_VISIBLE)
        self.assertEqual(len(extra), 17)
        self.assertEqual(len([s for s in extra if not spec.is_verified(g.STRUCTURES[s].get("code"))]), 13)
        self.assertEqual(set(A.VISIBLE_SLUGS), set(verified) | extra)
        self.assertEqual(len(A.VISIBLE_SLUGS), 29)
        self.assertEqual(len(A.HIDDEN_SLUGS), 73)
        self.assertIn("cake-carrier-tall", A.HIDDEN_SLUGS)
        self.assertIn("magnetic-book-box", A.HIDDEN_SLUGS)
        # code kept, builder still works for every hidden slug
        for slug in ("cake-carrier-tall", "long-carry-mailer", "heart-box", "gable-box"):
            d0 = g.STRUCTURES[slug]["default"]
            doc = g.build_dieline(slug, d0["L"], d0["W"], d0["H"], board=g.STRUCTURES[slug]["board"])
            self.assertTrue(doc["ok"], slug)

    def test_tall_cake_carrier_and_unfinished_beta_hidden_everywhere_public(self):
        home = self.c.get("/").data.decode()
        ko = self.c.get("/ko").data.decode()
        cat = self.c.get("/dielines").data.decode()
        tpl = self.c.get("/dielines?view=templates").data.decode()
        sm = self.c.get("/sitemap.xml").data.decode()
        for slug in ("cake-carrier-tall", "magnetic-book-box", "long-carry-mailer", "heart-box"):
            self.assertNotIn("/dieline/%s" % slug, home, slug)
            self.assertNotIn("/dieline/%s" % slug, ko, slug)
            self.assertNotIn('data-slug="%s"' % slug, cat, slug)
            self.assertNotIn("/dieline/%s<" % slug, sm, slug)
        self.assertNotIn("Tall Cake Carrier", cat)
        self.assertNotIn("Tall Cake Carrier", home)
        for html, name in ((home, "/"), (ko, "/ko"), (cat, "/dielines"), (tpl, "templates")):
            for stale in ("102", "100종", "100 templates", "100 ready", "100 sizes"):
                self.assertNotIn(stale, html, "%s still shows %r" % (name, stale))
        self.assertEqual(cat.count('class="struct-card"'), len(A.VISIBLE_SLUGS))
        self.assertEqual(tpl.count('class="struct-card tpl-card"'), len(A.VISIBLE_PRESETS))
        self.assertIn("<strong>%d</strong>" % len(A.VISIBLE_SLUGS), cat)
        self.assertIn("<strong>%d</strong>" % len(A.VISIBLE_PRESETS), tpl)

    def test_counts_agree_between_home_ko_and_catalog(self):
        home = self.c.get("/").data.decode()
        ko = self.c.get("/ko").data.decode()
        self.assertIn("Browse all %d structures" % len(A.VISIBLE_SLUGS), home)
        self.assertIn("the %d ready-size templates" % len(A.VISIBLE_PRESETS), home)
        self.assertIn("%d종" % len(A.VISIBLE_SLUGS), ko)
        self.assertIn("%d종" % len(A.VISIBLE_PRESETS), ko)

    def test_hidden_structure_direct_page_is_noindex_beta_and_unbuyable(self):
        r = self.c.get("/dieline/cake-carrier-tall")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        self.assertIn('<meta name="robots" content="noindex, nofollow">', html)
        self.assertIn("Beta / preview only", html)
        q = "L=%s&W=%s&H=%s&board=%s" % (g.STRUCTURES["cake-carrier-tall"]["default"]["L"],
                                           g.STRUCTURES["cake-carrier-tall"]["default"]["W"],
                                           g.STRUCTURES["cake-carrier-tall"]["default"]["H"],
                                           g.STRUCTURES["cake-carrier-tall"]["board"])
        self.assertEqual(self.c.get("/api/export/cake-carrier-tall/svg?" + q).status_code, 403)
        # a PUBLIC structure page has no noindex
        self.assertNotIn('name="robots" content="noindex', self.c.get("/dieline/mailer-box").data.decode())

    def test_real_3d_mockup_cards_replace_ai_images(self):
        home = self.c.get("/").data.decode()
        ko = self.c.get("/ko").data.decode()
        for card in A.MOCKUP_CARDS:
            p = os.path.join(ROOT, "static", "mockups", card["file"])
            self.assertTrue(os.path.exists(p), card["file"])
            self.assertEqual(self.c.get("/static/mockups/" + card["file"]).mimetype, "image/webp")
            href = "/dieline/%s?example=%s" % (card["slug"], card["example"])
            self.assertIn('href="%s"' % href, home)
            self.assertIn("/static/mockups/" + card["file"], home)
            self.assertIn('href="%s&amp;lang=ko"' % href, ko)
            self.assertIn("/static/mockups/" + card["file"], ko)
            # the example the card opens really exists in the generator's EXAMPLES table
            self.assertIn(card["example"] + ":", self.c.get("/static/js/generator.js").data.decode())
        for old in ("mailer-box-kraft.webp", "gable-box-bakery.webp",
                    "magnetic-book-box-luxury.webp", "tuck-end-skincare.webp"):
            self.assertFalse(os.path.exists(os.path.join(ROOT, "static", "mockups", old)), old)
            self.assertNotIn(old, home)
        self.assertNotIn("Studio Render · Not a customer review", home)
        self.assertIn("Real 3D engine render · opens this exact box", home)


class RootLanguageConsistencyTests(unittest.TestCase):
    """2026-12-26 (#13070): pd_lang=ko on / must never show a Korean header over an English body."""

    def test_ko_cookie_on_root_redirects_to_the_full_korean_home(self):
        c = APP.test_client()
        c.set_cookie("pd_lang", "ko")
        r = c.get("/")
        self.assertIn(r.status_code, (301, 302, 303, 307, 308))
        self.assertTrue(r.headers["Location"].rstrip("/").endswith("/ko"), r.headers["Location"])
        ko = c.get("/ko").data.decode()
        self.assertIn('<html lang="ko">', ko)
        head, body = ko.split("</header>", 1)
        self.assertIn("박스 도면", head)          # Korean header
        self.assertIn("박스 도면", body[:8000])   # Korean body
        self.assertIn("치수만 넣으면", body)       # Korean hero headline
        self.assertNotIn("Your box might be 1 inch too big", ko)
        self.assertNotIn("DIM savings calculator", ko)

    def test_root_with_ko_cookie_never_returns_mixed_language(self):
        c = APP.test_client()
        c.set_cookie("pd_lang", "ko")
        r = c.get("/", follow_redirects=True)
        html = r.data.decode()
        self.assertIn('<html lang="ko">', html)
        self.assertNotIn("For Amazon &amp; Shopify sellers paying dimensional weight", html)

    def test_explicit_lang_en_on_root_sets_english_cookie_and_full_english_page(self):
        c = APP.test_client()
        c.set_cookie("pd_lang", "ko")
        r = c.get("/?lang=en")
        self.assertEqual(r.status_code, 200)
        self.assertIn("pd_lang=en", r.headers.get("Set-Cookie", ""))
        html = r.data.decode()
        self.assertIn('<html lang="en">', html)
        head, body = html.split("</header>", 1)
        self.assertIn("DIM Calculator", head)      # English header
        self.assertNotIn("부피무게 계산기", html)
        self.assertIn("Your box might be 1 inch too big. That's a charge on every shipment.", body)
        self.assertIn("Calculate my savings — free", body)
        # the cookie now remembers English → next plain / stays English (no redirect)
        r2 = c.get("/")
        self.assertEqual(r2.status_code, 200)
        self.assertIn('<html lang="en">', r2.data.decode())

    def test_first_visit_without_cookie_is_english_and_lang_ko_still_redirects(self):
        c = APP.test_client()
        r = c.get("/")
        self.assertEqual(r.status_code, 200)
        self.assertIn('<html lang="en">', r.data.decode())
        r2 = c.get("/?lang=ko")
        self.assertIn(r2.status_code, (301, 302))
        self.assertTrue(r2.headers["Location"].endswith("/ko"))
        self.assertIn("pd_lang=ko", r2.headers.get("Set-Cookie", ""))

    def test_no_other_page_with_ko_cookie_mixes_header_and_body_language(self):
        # With pd_lang=ko, every key page must be Korean in body as well (not just the header)
        c = APP.test_client()
        c.set_cookie("pd_lang", "ko")
        for path, ko_body in (("/pricing", "구독은 없습니다"), ("/dielines", "박스 구조"),
                              ("/dieline/mailer-box", "3D 접힘 미리보기"), ("/dim-weight-calculator", "부피무게"),
                              ("/sheet-calculator", "원지 수율"), ("/refund", "14일 이내 수정 또는 환불"),
                              ("/terms", "한국어 핵심 요약")):
            with self.subTest(path=path):
                html = c.get(path).data.decode()
                self.assertIn('<html lang="ko">', html, path)
                self.assertIn(ko_body, html, path)
                self.assertNotIn("Calculate my savings — free", html, path)


class DimOuterSingleSourceTests(unittest.TestCase):
    """D1 — the DIM optimal outside == mailer generator outside (FEFCO 0427 double-rolled wall)."""

    def _gen_outer(self, slug, item, wall_slug="mailer-box"):
        key = {"mailer-box": "eflute", "rsc-shipping-box": "bflute", "tuck-end-carton": "fc350"}[slug]
        doc = g.build_dieline(slug, item["L"], item["W"], item["H"], units="mm", mode="inner", board=key)
        return doc["dims"]["outer"]

    def test_default_payload_dim_outer_equals_mailer_generator_outer(self):
        r = dw.calculate_savings(dw.WEDGE_DEFAULT_PAYLOAD)
        outer = self._gen_outer("mailer-box", r["optimal"]["inside_mm"])
        self.assertAlmostEqual(outer["L"], 204.0, delta=0.1)
        for k in ("L", "W", "H"):
            self.assertAlmostEqual(r["optimal"]["outside_mm"][k], outer[k], delta=0.1, msg=k)
        # 8.03 in, not the old 7.62 in (+2t) value
        self.assertEqual(r["display"]["optimal_outside"], "8.03 × 5.62 × 3.12 in")
        self.assertEqual(r["optimal"]["outer_used"], {"L": 9, "W": 6, "H": 4})
        # L adds 2 × (2t + 2.5t) = 13.5 mm, W/H add 2t = 3 mm for 1.5 mm E-flute
        ins = r["optimal"]["inside_mm"]
        self.assertAlmostEqual(r["optimal"]["outside_mm"]["L"] - ins["L"], 13.5, delta=0.01)
        self.assertAlmostEqual(r["optimal"]["outside_mm"]["W"] - ins["W"], 3.0, delta=0.01)
        self.assertAlmostEqual(r["optimal"]["outside_mm"]["H"] - ins["H"], 3.0, delta=0.01)

    def test_every_wedge_style_dim_outer_equals_its_generator_outer(self):
        for style in ("mailer-box", "rsc-shipping-box", "tuck-end-carton"):
            with self.subTest(style=style):
                r = dw.calculate_savings(payload(box_style=style))
                outer = self._gen_outer(style, r["optimal"]["inside_mm"])
                for k in ("L", "W", "H"):
                    self.assertAlmostEqual(r["optimal"]["outside_mm"][k], outer[k], delta=0.1, msg=k)

    def test_full_dim_calculator_outer_equals_generator_outer(self):
        res = dw.calculate({
            "product": {"L": 180, "W": 120, "H": 60, "unit": "mm"}, "weight": {"value": 300, "unit": "g"},
            "padding_mm": 0, "carrier": "ups_daily", "board_t": 1.5, "box_style": "mailer-box"})
        outer = self._gen_outer("mailer-box", res["snug"]["inner"])
        for k in ("L", "W", "H"):
            self.assertAlmostEqual(res["snug"]["outer"][k], outer[k], delta=0.1, msg=k)
        self.assertAlmostEqual(res["snug"]["outer"]["L"] - res["snug"]["inner"]["L"], 13.5, delta=0.01)

    def test_mm_and_inch_inputs_give_identical_billable_and_savings(self):
        mm = dw.calculate_savings(payload(unit="mm", product={"L": 177.8, "W": 127, "H": 63.5},
                                          weight={"value": 362.87, "unit": "g"},
                                          current_box={"L": 254, "W": 203.2, "H": 127}))
        inch = dw.calculate_savings(payload())
        self.assertEqual(mm["optimal"]["billable_weight"], inch["optimal"]["billable_weight"])
        self.assertEqual(mm["savings"]["billable_weight_saved"], inch["savings"]["billable_weight_saved"])
        self.assertEqual(mm["savings"]["est_savings_per_month"], inch["savings"]["est_savings_per_month"])


class GableOutsideModeTests(unittest.TestCase):
    """D2 — gable-box Inside ↔ Outside conversion is exact and never errors."""

    def setUp(self):
        self.c = APP.test_client()

    def test_gable_inner_outer_round_trip(self):
        L, W, H = 160.0, 90.0, 100.0
        t = 0.5
        outer = spec.inner_to_outer("gable-box", L, W, H, t)
        back = spec.outer_to_inner("gable-box", outer["L"], outer["W"], outer["H"], t)
        self.assertAlmostEqual(back[0], L, delta=0.001)
        self.assertAlmostEqual(back[1], W, delta=0.001)
        self.assertAlmostEqual(back[2], H, delta=0.001)
        doc_in = g.build_dieline("gable-box", L, W, H, board="fc350")
        doc_out = g.build_dieline("gable-box", outer["L"], outer["W"], outer["H"], board="fc350", mode="outer")
        self.assertEqual(doc_in["dims"]["outer"], doc_out["dims"]["outer"])
        self.assertEqual(doc_in["dims"]["inner"], doc_out["dims"]["inner"])
        # total outer height includes wall + roof + handle (not wall + 2t)
        self.assertGreater(outer["H"], H + 50)
        self.assertEqual(doc_out["dims"]["gable"]["total_H"], round(outer["H"], 3))
        # API round trip too
        j_in = self.c.get("/api/dieline/gable-box?L=160&W=90&H=100&board=fc350").get_json()
        o = j_in["dims"]["outer"]
        j_out = self.c.get("/api/dieline/gable-box?L=%s&W=%s&H=%s&board=fc350&mode=outer"
                           % (o["L"], o["W"], o["H"])).get_json()
        self.assertTrue(j_out["ok"])
        self.assertEqual(j_out["dims"]["inner"], j_in["dims"]["inner"])
        self.assertEqual(j_out["dims"]["outer"], j_in["dims"]["outer"])

    def test_gable_outer_height_too_small_has_clear_message(self):
        r = self.c.get("/api/dieline/gable-box?L=161&W=91&H=100&mode=outer&board=fc350")
        self.assertEqual(r.status_code, 400)
        j = r.get_json()
        self.assertEqual(j["error"], "too_small")
        self.assertIn("outer height includes the wall, the roof rise and the handle", j["message"])

    def test_generator_mode_switch_converts_dims_with_doc_pair(self):
        js = self.c.get("/static/js/generator.js").data.decode()
        self.assertIn("var src = next === 'outer' ? doc.dims.outer : doc.dims.inner;", js)
        self.assertIn("state.L = Number(src.L); state.W = Number(src.W); state.H = Number(src.H);", js)
        # the old same-numbers flip is gone
        self.assertNotIn("state.mode = b.dataset.mode;", js)


class CheckoutOverlayTests(unittest.TestCase):
    """D3 — the Paddle overlay is never covered by our 'Waiting for checkout…' dialog."""

    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.js = cls.c.get("/static/js/main.js").data.decode()

    def test_js_hides_own_dialog_when_paddle_opens(self):
        self.assertIn("PD.hideDialogForPaddle = function ()", self.js)
        # called right after P.Checkout.open(...)
        open_at = self.js.index("P.Checkout.open({ transactionId: txn });")
        self.assertIn("PD.hideDialogForPaddle();", self.js[open_at:open_at + 600])
        # and again when Paddle reports checkout.loaded
        self.assertIn("name === 'checkout.loaded'", self.js)
        loaded_at = self.js.index("name === 'checkout.loaded'")
        self.assertIn("PD.hideDialogForPaddle();", self.js[loaded_at:loaded_at + 400])
        # hiding for Paddle must NOT cancel the checkout wait (state stays active, poll continues)
        hide_at = self.js.index("PD.hideDialogForPaddle = function ()")
        body = self.js[hide_at:hide_at + 260]
        self.assertNotIn("resetCheckoutState", body)
        self.assertNotIn("stopCheckoutWatch", body)

    def test_closing_paddle_keeps_page_and_state_not_thanks(self):
        closed_at = self.js.index("function onCheckoutClosed()")
        block = self.js[closed_at:closed_at + 1200]
        self.assertIn("PD.closeDialog();", block)
        self.assertIn("PD.toast(", block)
        self.assertNotIn("location.href", block)
        self.assertNotIn("/thanks", block)
        # the dialog is a top-layer modal — CSS z-index alone could never fix it
        html = self.c.get("/dieline/mailer-box").data.decode()
        self.assertIn('<dialog id="payDialog"', html)

    def test_payment_failed_also_clears_own_dialog(self):
        at = self.js.index("checkout.payment.failed")
        block = self.js[at:at + 1200]
        self.assertIn("PD.hideDialogForPaddle();", block)


class PriceNoticeTests(unittest.TestCase):
    """D4 — $5 list price is explained honestly next to every buy surface; KR stays single $4."""

    def setUp(self):
        self.c = APP.test_client()

    def test_english_buy_surfaces_carry_the_regional_notice(self):
        for path in ("/", "/pricing", "/dieline/mailer-box", "/dieline/rsc-shipping-box", "/dielines?view=templates"):
            html = self.c.get(path).data.decode()
            self.assertIn(NOTICE, html, path)
            # no competing $4 price outside the notice on EN pages
            self.assertNotIn("$4", html.replace(NOTICE, ""), path)
            self.assertNotIn("₩5,500", html, path)
        # the pay dialog itself (base.html) carries it too
        html = self.c.get("/pricing").data.decode()
        dlg = html[html.index('<dialog id="payDialog"'):]
        self.assertIn("$5 Launch Event price — a regional discount is applied automatically at checkout by billing country", dlg)

    def test_korean_pages_keep_one_price_only(self):
        for path in ("/ko", "/dieline/mailer-box?lang=ko"):
            html = self.c.get(path).data.decode()
            self.assertIn("$4 (VAT 포함)", html, path)
            self.assertNotIn("$5", html, path)
            self.assertNotIn("$7", html, path)

    def test_terms_and_refund_explain_regional_pricing(self):
        for path in ("/terms", "/refund"):
            html = self.c.get(path).data.decode()
            self.assertIn("regional discount is applied automatically at checkout", html, path)


class ProductionBlockTests(unittest.TestCase):
    """D5 — factory-confirmation / oversized sizes lock Buy + the paid export API (400)."""

    BIG = "L=2000&W=1500&H=1000&units=mm&mode=inner&board=eflute&bleed=3"

    def setUp(self):
        self.c = APP.test_client()

    def test_giant_mailer_is_flagged_production_blocked(self):
        doc = g.build_dieline("mailer-box", 2000, 1500, 1000, board="eflute")
        pb = doc["production_block"]
        self.assertTrue(pb and pb["required"])
        self.assertEqual(pb["code"], "large_die")
        self.assertFalse(doc["purchasable"])
        # the warning is still shown, plus the explicit lock message
        self.assertTrue(any("Large die" in w for w in doc["warnings"]))

    def test_aspect_over_1_to_10_is_factory_confirmation_required(self):
        doc = g.build_dieline("mailer-box", 600, 150, 50, board="eflute")
        self.assertEqual(doc["production_block"]["code"], "factory_confirmation_required")
        self.assertFalse(doc["purchasable"])

    def test_normal_size_stays_purchasable(self):
        doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute")
        self.assertIsNone(doc["production_block"])
        self.assertTrue(doc["purchasable"])

    def test_paid_export_api_rejects_blocked_sizes_with_400(self):
        # even WITH a valid paid pass, a blocked size is refused with 400 (not 402/200)
        c = APP.test_client()
        r0 = c.post("/api/checkout", json={"tier": "single", "sandbox": True})
        self.assertEqual(r0.status_code, 200, r0.data)
        j0 = r0.get_json()
        r1 = c.post("/api/checkout/sandbox-complete", json={"order_id": j0["order_id"]})
        self.assertEqual(r1.status_code, 200, r1.data)
        # confirm the pass cookie really grants paid access on a normal size
        ok = c.get("/api/export/mailer-box/svg?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3")
        self.assertEqual(ok.status_code, 200)
        for fmt in ("svg", "pdf", "ai", "dxf"):
            r = c.get("/api/export/mailer-box/%s?%s" % (fmt, self.BIG))
            self.assertEqual(r.status_code, 400, fmt)
            j = r.get_json()
            self.assertEqual(j["error"], "large_die")
            self.assertIn("factory confirmation", j["message"].lower())
            self.assertFalse(j["ok"])
        r = c.post("/api/export/mailer-box/pdf?" + self.BIG, json={"mode": "dieline", "sheet": "single"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.get_json()["error"], "large_die")


    def test_generator_disables_buy_when_production_blocked(self):
        js = self.c.get("/static/js/generator.js").data.decode()
        self.assertIn("function productionBlocked(d)", js)
        self.assertIn("function applyProductionBlockUI(d)", js)
        self.assertIn("setExportsEnabled(!BETA && !blockedNow);", js)
        self.assertIn("setBuyEnabled(!blockedNow);", js)
        html = self.c.get("/dieline/mailer-box").data.decode()
        self.assertIn('id="productionBlockNote"', html)
        # the blocked page state renders disabled export buttons from the first paint
        html_big = self.c.get("/dieline/mailer-box?" + self.BIG).data.decode()
        self.assertIn('id="productionBlockNote"', html_big)


class WedgeHonestyTests(unittest.TestCase):
    """Wedge spec 2026-12-26 §1.3 / §2.2 / §5.2."""

    def setUp(self):
        self.c = APP.test_client()

    def test_no_rate_means_no_dollar_figure(self):
        r = dw.calculate_savings(payload(rate_per_unit=None))
        self.assertIsNone(r["savings"]["est_savings_per_order"])
        self.assertIsNone(r["savings"]["est_savings_per_month"])
        self.assertIsNone(r["display"]["est_per_order"])
        self.assertEqual(r["display"]["savings_line"], "Billable weight: 3 lb → 2 lb per shipment")
        self.assertFalse(r["savings"]["rate_provided"])
        self.assertIn("no rate entered", r["basis"]["basis_line"])

    def test_rate_given_marks_using_your_rate(self):
        r = dw.calculate_savings(payload(rate_per_unit=2.0, monthly_shipments=500))
        self.assertEqual(r["display"]["savings_line"], "Estimated savings: $2.00 per order using your rate")
        self.assertEqual(r["display"]["est_per_month"], "$1,000.00")
        self.assertIn("using your rate", r["basis"]["basis_line"])

    def test_monthly_blank_hides_monthly_saving(self):
        r = dw.calculate_savings(payload(monthly_shipments=None))
        self.assertIsNone(r["display"]["est_per_month"])
        self.assertIsNone(r["savings"]["est_savings_per_month"])
        self.assertNotIn("shipments/month", r["basis"]["basis_line"])
        self.assertEqual(r["display"]["est_per_order"], "$2.00")

    def test_no_current_box_shows_optimal_only_no_savings(self):
        r = dw.calculate_savings(payload(no_current_box=True, current_box=None))
        self.assertEqual(r["savings"]["verdict"], "no_current")
        self.assertIsNone(r["current"])
        self.assertIsNone(r["savings"]["est_savings_per_order"])
        self.assertIsNone(r["savings"]["est_savings_per_month"])
        self.assertIsNone(r["display"]["saved_weight"])
        self.assertEqual(r["display"]["savings_line"], "Enter your current box to compare billable weight.")
        self.assertEqual(r["display"]["optimal_outside"], "8.03 × 5.62 × 3.12 in")
        self.assertIn("Get the dieline for 8.03 × 5.62 × 3.12 in mailer — $5", r["cta"]["label"])

    def test_zero_or_negative_savings_says_already_right_sized(self):
        r = dw.calculate_savings(payload(current_box={"L": 8.03, "W": 5.62, "H": 3.12}))
        self.assertIn(r["savings"]["verdict"], ("none", "larger"))
        self.assertEqual(r["display"]["savings_line"], "Your current box is already right-sized for these inputs.")
        self.assertEqual(r["savings"]["est_savings_per_order"], 0.0)

    def test_same_box_carrier_comparison_never_creates_cross_carrier_savings(self):
        r = dw.calculate_savings(dw.WEDGE_DEFAULT_PAYLOAD)
        cc = r["carrier_compare"]
        ids = [c["id"] for c in cc]
        self.assertEqual(ids, ["ups_daily", "fedex", "usps", "dhl", "amazon_fba"])
        for c in cc:
            self.assertIn("billable_weight", c)
            self.assertNotIn("savings", c)
            self.assertNotIn("est_savings", c)
        # USPS under 1 ft³ bills actual weight only (dim not applied) — no fake savings
        usps = next(c for c in cc if c["id"] == "usps")
        self.assertFalse(usps["dim_applied"])
        self.assertIsNone(usps["dim_weight"])
        # the headline savings always use the visitor's selected carrier for BOTH boxes
        self.assertEqual(r["savings"]["verdict"], "savings")
        self.assertEqual(r["current"]["rule_line"], r["optimal"]["rule_line"])

    def test_home_page_has_no_result_before_input_and_no_guaranteed_claims(self):
        html = self.c.get("/").data.decode()
        self.assertIn("Your estimate appears here — based only on the numbers you enter.", html)
        self.assertIn("Example with made-up inputs", html)
        self.assertNotIn("Estimated savings", html)
        self.assertNotIn('id="wedgeCta"', html)
        low = html.lower()
        for bad in ("guaranteed savings", "guarantee savings", "save up to $"):
            self.assertNotIn(bad, low)
        # 2026-12-29 chairman: the example rate (2 per billable lb) and 500 shipments/month are
        # pre-filled as labelled example inputs so the $/order and $/month saving is the first number
        self.assertIn('value="500" placeholder="e.g. 500"', html)
        self.assertIn('value="2" placeholder="blank = weight only"', html)
        self.assertIn('id="wNoCurrent"', html)

    def test_api_contract_for_no_rate_and_no_current(self):
        r = self.c.post("/api/dim/savings", json=payload(rate_per_unit=None, monthly_shipments=None))
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertIsNone(j["savings"]["est_savings_per_order"])
        self.assertEqual(j["display"]["savings_line"], "Billable weight: 3 lb → 2 lb per shipment")
        r2 = self.c.post("/api/dim/savings", json=payload(no_current_box=True, current_box=None))
        self.assertEqual(r2.status_code, 200)
        self.assertEqual(r2.get_json()["savings"]["verdict"], "no_current")


class Command13070ChecklistTests(unittest.TestCase):
    """ParcelDie 수정 명령 (#13070) — final checklist additions (2026-12-26)."""

    def setUp(self):
        self.c = APP.test_client()

    def test_scale_check_square_10mm_in_svg_pdf_and_ai(self):
        from dieline import exporters as ex
        doc = g.build_dieline("mailer-box", 200, 150, 50, board="eflute")
        sc = ex.scale_check_square(doc)
        self.assertEqual(sc["side"], 10.0)
        svg = ex.to_svg(doc).decode()
        m = re.search(r'<rect id="scaleCheckSquare" x="([0-9.]+)" y="([0-9.]+)" width="([0-9.]+)" height="([0-9.]+)"', svg)
        self.assertIsNotNone(m)
        self.assertEqual(float(m.group(3)), 10.0)
        self.assertEqual(float(m.group(4)), 10.0)
        self.assertIn("SCALE CHECK 10 x 10 mm", svg)
        self.assertIn("scaleCheckLabel", svg)
        self.assertIn("SCALE CHECK", ex.to_pdf(doc).decode("latin-1"))
        self.assertIn("SCALE CHECK", ex.to_ai(doc).decode("latin-1"))
        # the specification sheet tells the buyer how to use it
        self.assertIn("10 \\327 10 mm SCALE CHECK square", ex.to_pdf(doc).decode("latin-1"))
        # it sits inside the page frame (bottom-right margin, never off-page)
        self.assertLessEqual(sc["x"] + sc["side"], doc["sheet"]["page_w"] + 0.01)
        self.assertLessEqual(sc["y"] + sc["side"], doc["sheet"]["page_h"] + 0.01)

    def test_verified_structures_show_official_fefco_ecma_codes_and_beta_never_fakes_one(self):
        cat = self.c.get("/dielines").data.decode()
        for slug in A.VISIBLE_SLUGS:
            code = g.STRUCTURES[slug].get("code") or ""
            self.assertIn(code, cat, slug)
            if spec.is_verified(code):
                self.assertTrue(code.upper().startswith(("FEFCO", "ECMA")), slug)
            else:
                # Beta / preview only structures never fake an official code
                self.assertFalse(code.upper().startswith("FEFCO"), slug)
                self.assertFalse(code.upper().startswith("ECMA"), slug)
        # every Beta preview card carries the Beta pill in the catalog
        beta_n = sum(1 for s in A.VISIBLE_SLUGS if not spec.is_verified(g.STRUCTURES[s].get("code")))
        self.assertEqual(cat.count("pill pill-beta"), beta_n)
        for slug in spec.CATALOG_EXTRA_VISIBLE:
            self.assertIn('data-slug="%s"' % slug, cat)
        # no hidden structure has a made-up verified code
        for slug in A.HIDDEN_SLUGS:
            self.assertFalse(spec.is_verified(g.STRUCTURES[slug].get("code")), slug)

    def test_carrier_rules_divisor_and_rounding_are_public_on_screen(self):
        home = self.c.get("/").data.decode()
        self.assertIn('id="wRuleHint"', home)
        self.assertIn("÷ 139 in³/lb", home)
        self.assertIn("rounded UP to the next whole inch", home)
        self.assertIn("weight rounded UP to 1 lb steps", home)
        self.assertIn("data-divisor-rules=", home)
        for key in ("us_domestic", "us_retail", "metric_intl", "custom"):
            self.assertIn(key, home)
        # the metric preset states cm / 0.5 kg rounding
        self.assertIn("5,000 cm³/kg", home)
        # full calculator page also publishes the carrier table
        calc = self.c.get("/dim-weight-calculator").data.decode()
        self.assertIn("139", calc)
        self.assertIn("rounded", calc.lower())

    def test_single_visible_price_no_regular_price_no_won_conversion_and_no_software_needed(self):
        for path in ("/", "/pricing", "/dielines", "/dieline/mailer-box", "/terms", "/refund"):
            html = self.c.get(path).data.decode()
            self.assertNotIn("$7", html, path)
            self.assertNotIn("5,500", html, path)
            self.assertNotIn("₩", html, path)
            self.assertNotIn("was-price", html, path)
            self.assertNotIn("normally", html.lower(), path)
        home = self.c.get("/").data.decode()
        # 2026-12-29 "diagnosis free, cure paid" + chairman savings-first hero
        self.assertIn("Enter your product size and the box you ship today. <strong>Free:</strong> your current billable weight, the weight a right-sized box cuts, and your <strong>dollar saving — $ per order and $ per month</strong> at your rate. <strong>The exact right-sized size and its production dieline are one $5 pass.</strong>", home)
        ko = self.c.get("/ko").data.decode()
        self.assertNotIn("$5", ko)
        self.assertNotIn("5,500", ko)
        self.assertIn("$4 (VAT 포함)", ko)
        gen_ko = self.c.get("/dieline/mailer-box?lang=ko").data.decode()
        self.assertNotIn("$5", gen_ko)
        self.assertNotIn("5,500", gen_ko)
        self.assertIn("$4 (VAT 포함)", gen_ko)

    def test_no_free_unlimited_download_or_invented_guarantee_claims(self):
        for path in ("/", "/pricing", "/dielines", "/ko", "/dieline/mailer-box"):
            low = self.c.get(path).data.decode().lower()
            for bad in ("free unlimited download", "unlimited free download", "guaranteed savings",
                        "guarantee savings", "save up to $", "5-star review"):
                self.assertNotIn(bad, low, "%s: %s" % (path, bad))

    def test_one_refund_sentence_everywhere(self):
        from app import GUARANTEE_LINE_EN, GUARANTEE_LINE_KO
        self.assertIn("14 days", GUARANTEE_LINE_EN)
        self.assertIn("dummy", GUARANTEE_LINE_EN.lower())
        self.assertIn("14일 이내 수정 또는 환불", GUARANTEE_LINE_KO)
        self.assertIn("더미", GUARANTEE_LINE_KO)
        for path in ("/", "/pricing", "/dieline/mailer-box", "/terms", "/refund"):
            html = self.c.get(path).data.decode()
            self.assertIn(GUARANTEE_LINE_EN, html, path)
        for path in ("/ko", "/pricing?lang=ko", "/dieline/mailer-box?lang=ko", "/refund?lang=ko", "/terms?lang=ko"):
            html = self.c.get(path).data.decode()
            self.assertIn(GUARANTEE_LINE_KO, html, path)
        # the pay dialog on every page carries the same sentence (fresh clients: the ko loop above
        # stored pd_lang=ko on self.c)
        c_en = APP.test_client()
        dlg = c_en.get("/pricing").data.decode()
        dlg = dlg[dlg.index('<dialog id="payDialog"'):]
        self.assertIn(GUARANTEE_LINE_EN, dlg)
        c_ko = APP.test_client()
        dlg_ko = c_ko.get("/pricing?lang=ko").data.decode()
        dlg_ko = dlg_ko[dlg_ko.index('<dialog id="payDialog"'):]
        self.assertIn(GUARANTEE_LINE_KO, dlg_ko)


if __name__ == "__main__":
    unittest.main()
