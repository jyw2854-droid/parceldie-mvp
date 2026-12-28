"""Regression tests for the 2026-12-26 expert re-audit P0 blockers (ParcelDie).

  1. pillow-box: H > W is an invalid shape → explicit warning + paid export API 400 + not
     purchasable; the formula table and the generated flat blank agree exactly
     (blank = (L + E) × (2P + 10) — the old "(L + 2E)" line was off by E = 19.5 mm at the
     default 150×80×35 box).
  2. Honest structure counts everywhere: 11 verified sellable structures + 1 Beta preview —
     no page may sell "all 12" as paid/verified.
  3. English $5 price carries the reason for the checkout difference (automatic regional
     discount by billing country, e.g. Korea $4 incl. VAT) on one line; Korean views keep the
     single "$4 (VAT 포함)" price.
  4. Paddle/checkout close recovery in the frontend: the lock is released on every terminal
     path (checkout.closed, payment failed, error, overlay iframe gone without an event,
     overlay timeout, dialog closed in flight, bfcache/pageshow, visibility/focus return) and
     the generator re-asserts its own rules via the pd:checkout-end event.
  5. ECMA codes: straight-tuck-end = A20.20.03.03 (STE), tuck-end-carton = A20.20.03.01 (RTE)
     across API, catalog, search index, spec-sheet rows and generator pages.
"""
import html as _html
import os
import re
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import production_spec as spec  # noqa: E402
from dieline import dimweight as dw  # noqa: E402
from dieline import exporters as ex  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

PRICE_NOTE_EN = ("$5 Launch Event price — a regional discount is applied automatically at checkout by "
                 "billing country (e.g. Korea $4 incl. VAT); your exact price is shown before you pay.")


def _strip(html):
    txt = re.sub(r"<script.*?</script>", " ", html, flags=re.S)
    txt = re.sub(r"<style.*?</style>", " ", txt, flags=re.S)
    txt = re.sub(r"<[^>]+>", " ", txt)
    txt = _html.unescape(txt)
    return re.sub(r"\s+", " ", txt)


class PillowShapeAndFormulaTests(unittest.TestCase):
    """Item 1 — H > W block + the 19.5 mm formula ↔ blank mismatch."""

    def setUp(self):
        self.c = APP.test_client()

    def test_blank_equals_formula_for_several_sizes_and_boards(self):
        cases = [("pillow-box", 150, 80, 35, "fc350"), ("pillow-box", 200, 100, 50, "fc350"),
                 ("pillow-box", 100, 50, 25, "fc300"), ("pillow-box", 250, 100, 50, "fc400"),
                 ("pillow-box", 150, 80, 80, "fc350")]   # H == W is the boundary (full circle) — still allowed
        for slug, L, W, H, board in cases:
            with self.subTest(L=L, W=W, H=H, board=board):
                doc = g.build_dieline(slug, L, W, H, board=board)
                self.assertIsNone(doc["production_block"], (L, W, H))
                self.assertTrue(doc["purchasable"])
                pv = doc["model"]
                P, E = pv["P"], pv["E"]
                self.assertAlmostEqual(E, H / 2.0 + 2.0, places=6)
                blank = doc["dims"]["blank"]["excl_bleed"]
                # geometry ↔ formula: blank width L + E, padding: E/2 past each panel end
                self.assertAlmostEqual(blank["L"], L + E, delta=0.02)
                self.assertAlmostEqual(blank["W"], 2.0 * P + 10.0, delta=0.02)
                self.assertAlmostEqual(doc["sheet"]["w"], L + E, delta=0.02)
                self.assertAlmostEqual(doc["sheet"]["h"], 2.0 * P + 10.0, delta=0.02)

    def test_default_19_5mm_mismatch_is_gone(self):
        doc = g.build_dieline("pillow-box", 150, 80, 35, board="fc350")
        E = doc["model"]["E"]
        blank_w = doc["dims"]["blank"]["excl_bleed"]["L"]
        self.assertAlmostEqual(E, 19.5, places=3)
        self.assertAlmostEqual(blank_w, 169.5, delta=0.01)
        # the old formula "(L + 2E)" = 189 would be one E (19.5 mm) wider than the cut outline
        self.assertAlmostEqual((150.0 + 2.0 * E) - blank_w, E, places=3)
        # the live formula table (what the page shows) carries computed values equal to the dims
        ft = doc["formula_table"]
        rows = {r["label"]: r for r in ft["rows"]}
        self.assertIn("L + E", rows["Blank width"]["formula"])
        self.assertNotIn("2E", rows["Blank width"]["formula"])
        self.assertEqual(rows["Blank width"]["value"], "169.5 mm")
        self.assertEqual(rows["Blank height"]["value"], "190.69 mm")
        self.assertEqual(rows["End flap depth E"]["value"], "19.5 mm")
        dims = {d["key"]: d for d in ft["dims"]}
        self.assertTrue(dims["blank"]["value"].startswith("169.5 × 190.69"))
        self.assertEqual(dims["blank"]["dims"], {"L": 169.5, "W": 190.69})
        # static fallback metadata (no-JS / SEO) states the same formula
        meta_f = dict(g.STRUCTURES["pillow-box"]["formulas"])
        self.assertIn("(L + E) × (2P + 10)", meta_f["Blank"])
        self.assertNotIn("L + 2E", meta_f["Blank"])

    def test_formula_table_matches_geometry_for_another_size(self):
        doc = g.build_dieline("pillow-box", 200, 100, 50, board="fc350")
        ft = {r["label"]: r["value"] for r in doc["formula_table"]["rows"]}
        blank = doc["dims"]["blank"]["excl_bleed"]
        self.assertAlmostEqual(float(ft["Blank width"].split()[0]), blank["L"], delta=0.01)
        self.assertAlmostEqual(float(ft["Blank height"].split()[0]), blank["W"], delta=0.01)

    def test_h_greater_than_w_is_blocked_everywhere(self):
        q = "L=150&W=50&H=80&board=fc350&units=mm&mode=inner&bleed=3"
        doc = g.build_dieline("pillow-box", 150, 50, 80, board="fc350")
        pb = doc["production_block"]
        self.assertTrue(pb and pb["required"])
        self.assertEqual(pb["code"], "pillow_geometry_invalid")
        self.assertFalse(doc["purchasable"])
        self.assertTrue(any("H" in w and "W" in w and "pillow" in w.lower() for w in doc["warnings"]), doc["warnings"])
        # API doc: still 200 for the free preview, but not purchasable + explicit warning
        r = self.c.get("/api/dieline/pillow-box?" + q)
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertFalse(j["purchasable"])
        self.assertEqual(j["production_block"]["code"], "pillow_geometry_invalid")
        self.assertTrue(any("larger than the face width" in w for w in j["warnings"]), j["warnings"])
        # every paid export answers 400 (no pass can bypass it)
        for fmt in ("svg", "pdf", "ai", "dxf"):
            rr = self.c.get("/api/export/pillow-box/%s?%s" % (fmt, q))
            self.assertEqual(rr.status_code, 400, fmt)
            self.assertEqual(rr.get_json().get("error"), "pillow_geometry_invalid", fmt)
        rr = self.c.post("/api/export/pillow-box/pdf?" + q, json={})
        self.assertEqual(rr.status_code, 400)
        self.assertEqual(rr.get_json().get("error"), "pillow_geometry_invalid")
        # free preview paths stay free
        self.assertEqual(self.c.get("/api/testfold/pillow-box.pdf?" + q).status_code, 200)
        self.assertEqual(self.c.get("/api/preview/pillow-box.png?" + q).status_code, 200)

    def test_h_equals_w_and_normal_pillow_are_not_blocked(self):
        for (L, W, H) in ((150, 80, 35), (150, 80, 80), (150, 80, 79)):
            doc = g.build_dieline("pillow-box", L, W, H, board="fc350")
            self.assertIsNone(doc["production_block"], (L, W, H))
            self.assertTrue(doc["purchasable"])

    def test_other_structures_untouched_by_the_pillow_rule(self):
        doc = g.build_dieline("mailer-box", 150, 80, 35, board="eflute")
        self.assertIsNone(doc["production_block"])

    def test_generator_ui_names_the_invalid_pillow_shape(self):
        js = open(os.path.join(ROOT, "static", "js", "generator.js"), encoding="utf-8").read()
        self.assertIn("pillow_geometry_invalid", js)
        self.assertIn("Invalid pillow-box shape", js)
        # server renders the doc + note for the blocked size
        html = self.c.get("/dieline/pillow-box?L=150&W=50&H=80&board=fc350").data.decode()
        self.assertIn("productionBlockNote", html)
        self.assertIn("pillow_geometry_invalid", html)


class HonestStructureCountTests(unittest.TestCase):
    """Item 2 — 16 verified sellable structures + 13 Beta preview (never "all sellable").

    2026-12-28 promotion wave: gable-box (FEFCO 0217), two-piece-box (FEFCO 0300) and sleeve-box
    (FEFCO 0503) moved from Beta preview to verified sellable (11 → 14 verified, 17 → 14 Beta; 2026-12-28 workhorse wave → 16 verified + 13 Beta)."""

    @classmethod
    def setUpClass(cls):
        # a fresh client per page so a Korean cookie from /ko never leaks into an English page
        cls.pages = {p: APP.test_client().get(p).data.decode() for p in
                     ("/", "/ko", "/dielines", "/dielines?view=templates", "/dielines?view=popular",
                      "/pricing", "/pricing?lang=ko", "/dieline/mailer-box", "/dieline/cake-popup-handle-box")}

    def test_public_counts_are_split(self):
        pub = A._structures_public()
        self.assertEqual(len(pub), len(A.VISIBLE_SLUGS))
        self.assertEqual(sum(1 for s in pub if s["sellable"]), 16)
        self.assertEqual(sum(1 for s in pub if not s["sellable"]), len(A.VISIBLE_SLUGS) - 16)
        self.assertEqual(sorted(s["slug"] for s in pub if not s["sellable"]),
                         sorted(s for s in spec.CATALOG_EXTRA_VISIBLE
                                if not spec.is_verified(g.STRUCTURES[s].get("code"))))

    def test_no_page_sells_all_12_as_verified_or_paid(self):
        banned = ["verified structures only", "Verified production structures only",
                  "검증 통과한 실전 구조만", "12종 검증 박스 구조", "12종 검증 구조",
                  "12종 박스 구조 · 검증", "종 공개 박스 구조 · 검증 통과 구조만"]
        for path, html in self.pages.items():
            for bad in banned:
                self.assertNotIn(bad, html, "%s still says %r" % (path, bad))

    def test_english_pages_state_16_verified_plus_13_beta(self):
        phrase = "16 verified sellable"
        nb = A._visible_tab_counts()["all"] - 16
        nt = len(A.VISIBLE_PRESETS)
        for path in ("/", "/dielines", "/dielines?view=templates"):
            self.assertIn(phrase, self.pages[path], path)
            self.assertIn("%d Beta preview" % nb, self.pages[path], path)
        home_txt = _strip(self.pages["/"])
        pricing_txt = _strip(self.pages["/pricing"])
        # 30-day pass must not promise the Beta structures
        self.assertIn("All 16 verified sellable structures & %d templates + all formats (%d Beta preview is free to preview only)" % (nt, nb), home_txt)
        self.assertIn("All 16 verified sellable structures & %d templates, all formats (%d Beta preview is not purchasable)" % (nt, nb), pricing_txt)
        self.assertNotIn("All %d structures & %d templates" % (nt, nt), pricing_txt)
        self.assertNotIn("All %d public structures & %d templates" % (nt, nt), home_txt)

    def test_korean_pages_state_16_verified_plus_beta_13(self):
        ns = len(A.VISIBLE_SLUGS)
        nb = ns - 16
        nt = len(A.VISIBLE_PRESETS)
        for path in ("/ko", "/pricing?lang=ko"):
            txt = _strip(APP.test_client().get(path).data.decode())
            self.assertIn("검증 16종", txt, path)
            self.assertIn("Beta 미리보기 %d종" % nb, txt, path)
        ko_txt = _strip(self.pages["/ko"])
        self.assertIn("공개 %d종 박스 구조" % ns, ko_txt)
        self.assertIn("검증 16종 구조 전부 + %d종 템플릿 · 모든 형식 (Beta 미리보기 %d종 제외)" % (nt, nb), ko_txt)
        self.assertNotIn("%d종 구조 · %d종 템플릿 · 모든 형식" % (ns, nt), ko_txt)
        self.assertNotIn("%d종 검증 박스 구조" % ns, ko_txt)

    def test_catalog_lede_and_guide_are_honest(self):
        en = APP.test_client()   # fresh client → English page (no pd_lang cookie)
        ns = len(A.VISIBLE_SLUGS)
        nb = ns - 16
        txt = _strip(en.get("/dielines").data.decode())
        self.assertIn("All %d public box structures = 16 verified sellable structures + %d Beta preview" % (ns, nb), txt)
        self.assertIn("Beta — preview only (%d)" % nb, txt)
        self.assertIn("Verified sellable (16, official FEFCO / ECMA code)", txt)
        ko = _strip(en.get("/dielines?lang=ko").data.decode())
        self.assertIn("공개 박스 구조 %d종 = 검증 통과한 유료 판매 구조 16종 + Beta 미리보기 %d종" % (ns, nb), ko)


class PriceNoteTests(unittest.TestCase):
    """Item 3 — $5 vs the $4 actually charged: the English note names the regional discount."""

    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()

    def test_english_note_explains_the_difference_in_one_line(self):
        self.assertEqual(A.REGIONAL_NOTE_EN, PRICE_NOTE_EN)
        self.assertNotIn("\n", PRICE_NOTE_EN)
        for path in ("/", "/pricing", "/dieline/mailer-box", "/dielines"):
            html = APP.test_client().get(path).data.decode()
            self.assertIn(PRICE_NOTE_EN, html, path)
            # the note names the reason (billing country) and exactly one example currency
            self.assertIn("regional discount is applied automatically at checkout by billing country", html, path)
            self.assertIn("Korea $4 incl. VAT", html, path)
            # no competing $4 outside that single sentence
            self.assertNotIn("$4", html.replace(PRICE_NOTE_EN, ""), path)
            self.assertNotIn("regional pricing is auto-applied", html.lower(), path)

    def test_korean_pages_keep_single_four_dollar_price(self):
        for path in ("/ko", "/dieline/mailer-box?lang=ko", "/pricing?lang=ko"):
            html = APP.test_client().get(path).data.decode()
            self.assertIn("$4 (VAT 포함)", html, path)
            self.assertNotIn("$5", html, path)
            self.assertNotIn("list price", html, path)

    def test_wedge_price_notice_uses_the_same_sentence(self):
        self.assertTrue(dw.WEDGE_PRICE_NOTICE.startswith(PRICE_NOTE_EN))
        self.assertIn("No subscription", dw.WEDGE_PRICE_NOTICE)
        r = dw.calculate_savings(dw.WEDGE_DEFAULT_PAYLOAD)
        self.assertIn(PRICE_NOTE_EN, r["cta"]["price_notice"])

    def test_terms_and_refund_use_the_same_reason(self):
        fresh = APP.test_client()   # English view (no pd_lang cookie)
        for path in ("/terms", "/refund"):
            html = fresh.get(path).data.decode()
            self.assertIn("regional discount is applied automatically at checkout", html, path)
            self.assertIn("billing country", html, path)


class CheckoutCloseRecoveryTests(unittest.TestCase):
    """Item 4 — the Buy / paid-export buttons must never stay disabled after a checkout ends.

    The behavioural proof is tests/e2e_paddle_close.py (Playwright, stubbed Paddle.js — 25 checks:
    open → close → re-click for generator + pricing, overlay-gone-without-event watchdog,
    payment.failed / checkout.error, overlay timeout, dialog closed in flight, and the
    production-block re-assert). These unit guards pin the root-cause fixes in the source.
    """

    @classmethod
    def setUpClass(cls):
        cls.main = open(os.path.join(ROOT, "static", "js", "main.js"), encoding="utf-8").read()
        cls.gen = open(os.path.join(ROOT, "static", "js", "generator.js"), encoding="utf-8").read()

    def test_busy_lock_covers_buy_pay_tier_and_paid_export_buttons(self):
        self.assertIn("var CHECKOUT_BUTTONS = '.pay-tier, .js-buy, [data-export]';", self.main)
        self.assertIn("b.dataset.pdBusyWas === undefined", self.main)
        # restore happens only for buttons that were actually locked; others untouched
        self.assertIn("if (b.dataset.pdBusyWas !== undefined)", self.main)

    def test_checkout_end_event_reasserts_generator_rules(self):
        self.assertIn("dispatchEvent(new CustomEvent('pd:checkout-end'))", self.main)
        self.assertIn("addEventListener('pd:checkout-end'", self.gen)
        block = self.gen[self.gen.index("addEventListener('pd:checkout-end'"):][:600]
        self.assertIn("setExportsEnabled(!BETA && !blockedNow)", block)
        self.assertIn("setBuyEnabled(!blockedNow)", block)

    def test_every_terminal_path_resets_state(self):
        # closed / failed / error all funnel into resetCheckoutState (directly or via onCheckoutClosed)
        self.assertIn("if (name === 'checkout.closed' || name === 'checkout.close'", self.main)
        self.assertIn("if (name === 'checkout.payment.failed' || name === 'checkout.payment.error' || name === 'checkout.error')", self.main)
        self.assertIn("function resetCheckoutState(msg)", self.main)
        self.assertIn("setBusy(false);", self.main)
        # the closed handler no longer bails out while the UI is still busy
        self.assertIn("if (!st.active && !st.busy && !st.starting && !orderId) return;", self.main)
        # payment failure path also clears the lock when the buyer closed the dialog mid-flight
        self.assertIn("if (PD._checkout.active || PD._checkout.starting || PD._checkout.busy)", self.main)

    def test_overlay_watchdog_and_lifecycle_recovery_exist(self):
        self.assertIn("function paddleFramePresent()", self.main)
        self.assertIn("iframe[src*=\"buy.paddle.com\"], iframe[src*=\"checkout.paddle.com\"]", self.main)
        self.assertIn("var OVERLAY_WAIT_MS = 12000;", self.main)
        self.assertIn("function startOverlayWatch()", self.main)
        self.assertIn("function checkOverlayGone()", self.main)
        self.assertIn("window.addEventListener('pageshow'", self.main)
        self.assertIn("e && e.persisted", self.main)
        self.assertIn("document.addEventListener('visibilitychange'", self.main)
        self.assertIn("window.addEventListener('focus', recheckOverlay)", self.main)

    def test_inflight_checkout_is_cancelled_by_generation_token(self):
        self.assertIn("st.starting = true;", self.main)
        self.assertIn("st.gen += 1;", self.main)
        self.assertIn("var myGen = st.gen;", self.main)
        self.assertIn("if (myGen !== st.gen) return;   // cancelled while in flight", self.main)
        self.assertIn("if (PD._checkout && (PD._checkout.active || PD._checkout.starting || PD._checkout.busy)) resetCheckoutState('');", self.main)

    def test_completed_payment_is_not_reported_as_unpaid_on_close(self):
        self.assertIn("PD._checkout.completed = true", self.main)
        self.assertIn("if (st.completed) {", self.main)


class TuckEndEcmaCodeTests(unittest.TestCase):
    """Item 5 — STE = ECMA A20.20.03.03, RTE = ECMA A20.20.03.01 everywhere."""

    RTE = "ECMA A20.20.03.01"
    STE = "ECMA A20.20.03.03"

    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()

    def test_registry_codes(self):
        self.assertEqual(g.STRUCTURES["tuck-end-carton"]["code"], self.RTE)
        self.assertEqual(g.STRUCTURES["straight-tuck-end"]["code"], self.STE)
        # 6-digit/8-digit code uniqueness across the whole registry
        self.assertNotEqual(g.STRUCTURES["straight-tuck-end"]["code"], g.STRUCTURES["tuck-end-carton"]["code"])

    def test_api_and_generator_page_codes(self):
        for slug, want in (("straight-tuck-end", self.STE), ("tuck-end-carton", self.RTE)):
            doc = self.c.get("/api/dieline/%s?L=70&W=50&H=130&board=fc350" % slug).get_json()
            self.assertEqual(doc["code"], want, slug)
            self.assertIn("%s · %s" % (doc["name"], want), " ".join(doc["notes"]), slug)
            html = self.c.get("/dieline/%s" % slug).data.decode()
            self.assertIn('<span class="h1-code">%s</span>' % want, html, slug)
            # the structure picker option for this slug carries the right code
            self.assertRegex(html, r'<option value="%s"[^>]*>[^<]*%s</option>' % (slug, re.escape(want)))

    def test_catalog_cards_and_search_index(self):
        html = self.c.get("/dielines").data.decode()
        # straight-tuck-end card: its data-search + card code carry .03, never .01
        card = html[html.index('data-slug="straight-tuck-end"'):]
        card = card[:card.index("</article>")]
        self.assertIn("ecma a20.20.03.03", card.lower())
        self.assertNotIn("a20.20.03.01", card.lower())
        self.assertIn('<span class="struct-code">%s</span>' % self.STE, card)
        rte_card = html[html.index('data-slug="tuck-end-carton"'):]
        rte_card = rte_card[:rte_card.index("</article>")]
        self.assertIn('<span class="struct-code">%s</span>' % self.RTE, rte_card)
        self.assertIn("reverse tuck end carton (%s)" % self.RTE, html)
        self.assertIn("straight tuck end (%s)" % self.STE, html)
        # the templates view search index agrees
        tpl = self.c.get("/dielines?view=templates").data.decode()
        for blk in re.findall(r'<article class="struct-card tpl-card"[^>]*data-slug="([^"]+)"[^>]*data-search="([^"]+)"', tpl):
            slug, search = blk
            if "straight-tuck-end carton" in search:
                self.assertIn("ecma a20.20.03.03", search.lower(), slug)
                self.assertNotIn("a20.20.03.01", search.lower(), slug)

    def test_spec_sheet_rows_use_the_doc_code(self):
        doc = g.build_dieline("straight-tuck-end", 70, 50, 130, board="fc350")
        self.assertEqual(doc["code"], self.STE)
        # exporters only ever print doc["code"] (no hard-coded ECMA string)
        src = open(os.path.join(ROOT, "dieline", "exporters.py"), encoding="utf-8").read()
        self.assertNotIn("A20.20.03.01", src)
        self.assertNotIn("A20.20.03.03", src)
        self.assertIn('("Structure", "%s (%s)" % (doc["name"], doc["code"]))', src)
        # the 1:1 PDF is generated with the STE code in its title (doc name + code)
        self.assertEqual(doc["name"], "Straight Tuck End Carton")
        self.assertIn(self.STE, " ".join(doc["notes"]))

    def test_no_source_line_pairs_straight_tuck_with_the_rte_code(self):
        files = ["app.py", "README.md", "templates/catalog.html", "dieline/lock_slits.py",
                 "dieline/production_spec.py", "dieline/geometry.py", "docs/LOCK_SLIT_AUDIT_29.md",
                 "docs/V2_QUALITY_AUDIT_2026-12-25.md"]
        import html as _h
        for rel in files:
            path = os.path.join(ROOT, rel)
            text = _h.unescape(open(path, encoding="utf-8").read())
            low = text.lower()
            for m in re.finditer(r"A20\.20\.03\.01", text):
                # look at the line plus the ~600 chars of context before it (a dict entry or table row)
                seg = low[max(0, m.start() - 600):m.end() + 120]
                ok = any(k in seg for k in ("reverse", "tuck-end-carton", "rte", "리버스", "reverse tuck"))
                self.assertTrue(ok, "%s: A20.20.03.01 appears without a Reverse Tuck End context: %r"
                                % (rel, text[max(0, m.start() - 120):m.end() + 60]))

    def test_ko_landing_codes(self):
        ko = self.c.get("/ko").data.decode()
        seg = ko[ko.index('href="/dieline/straight-tuck-end'):][:400]
        self.assertIn(self.STE, seg)
        self.assertNotIn(self.RTE, seg)


if __name__ == "__main__":
    unittest.main()
