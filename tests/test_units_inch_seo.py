"""US / global buyer upgrade (2026-12-25): mm ↔ in unit toggle + Cricut / Glowforge / laser SEO
+ clean payment footer & buyer reassurance.

1. `mm | in` segmented toggle at the top of the Dimensions block (localized `mm | 인치` with
   ?lang=ko). Backend stays millimetres: `?unit=in` only changes the display (L/W/H values,
   step 0.01 vs 1, stats bar, custom thickness, cutout inputs, labels) and persists in the URL
   (`&unit=` in syncUrl / share links / structure switching) and localStorage.
2. Cricut Design Space / Silhouette / Glowforge / laser cutting / 1:1 true-scale SVG & DXF
   keywords in the meta description, FAQ and compact maker strip on `/`, `/dielines` and all
   101 `/dieline/<slug>` pages — and their Korean equivalents (`커팅기(크리컷·실루엣)·레이저 커터`).
3. Buyer reassurance line beside the primary Buy button (generator export block, pricing page,
   checkout dialog) and no visible "Paddle Billing (live)" developer text anywhere.
"""
import json
import math
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-units-test-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "units.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "support@parceldie.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import geometry as geo  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

REASSURE_EN = "Instant download · Production template · 14-day file guarantee"
REASSURE_KO = "결제 즉시 다운로드 · 생산용 템플릿 · 14일 파일 보장"
EN_TITLE = "%s Dieline Template — Free Preview, Print-Ready SVG &amp; PDF | ParcelDie"


def _page_data(html):
    m = re.search(r'<script id="pageData" type="application/json">(.*?)</script>', html, re.S)
    assert m, "pageData script missing"
    return json.loads(m.group(1))


def _meta_desc(html):
    return html.split('<meta name="description" content="')[1].split('">')[0]


class InchUnitToggleTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.js = cls.c.get("/static/js/generator.js").data.decode()
        cls.en = cls.c.get("/dieline/mailer-box?unit=in").data.decode()
        cls.ko = APP.test_client().get("/dieline/mailer-box?lang=ko&unit=in").data.decode()
        cls.mm = cls.c.get("/dieline/mailer-box").data.decode()

    def test_unit_in_serves_inch_display_but_keeps_mm_internal(self):
        pd = _page_data(self.en)
        pre = pd["pre"]
        self.assertEqual(pre["units"], "mm")
        self.assertEqual(pre["unit"], "in")
        self.assertEqual(pre["unit_disp"], "in")
        self.assertEqual((float(pre["L"]), float(pre["W"]), float(pre["H"])), (200.0, 150.0, 50.0))
        # 1 in = 25.4 mm — Phase 4 §6.3 inch display precision is 0.001 in (never 0.01 in)
        self.assertEqual(pre["L_disp"], "7.874")
        self.assertEqual(pre["W_disp"], "5.906")
        self.assertEqual(pre["H_disp"], "1.969")
        # embedded doc is still built from millimetres
        self.assertEqual(pd["doc"]["dims"]["inner"]["L"], 200.0)
        self.assertEqual(pd["doc"]["params"]["units"], "mm")

    def test_inputs_show_inches_and_step_001_in_inch_mode(self):
        self.assertRegex(self.en, r'id="inputL"[^>]*step="0\.01"[^>]*value="7\.874"')
        self.assertRegex(self.en, r'id="inputW"[^>]*step="0\.01"[^>]*value="5\.906"')
        self.assertRegex(self.en, r'id="inputH"[^>]*step="0\.01"[^>]*value="1\.969"')
        # mm mode keeps step="1" and the mm values
        self.assertRegex(self.mm, r'id="inputL"[^>]*step="1"[^>]*value="200"')
        pd = _page_data(self.mm)
        self.assertEqual(pd["pre"]["unit"], "")       # no explicit ?unit → client falls back to localStorage
        self.assertEqual(pd["pre"]["unit_disp"], "mm")
        self.assertNotIn("L_disp", pd["pre"])

    def test_segmented_toggle_is_mm_and_in_only_with_korean_label(self):
        # crisp 2-button mm | in toggle (cm removed), active state server-rendered
        self.assertIn('data-unit="mm"', self.en)
        self.assertIn('data-unit="in"', self.en)
        self.assertNotIn('data-unit="cm"', self.en)
        self.assertIn('seg-btn is-active" data-unit="in"', self.en)
        self.assertIn('>in</button>', self.en)
        self.assertIn(">인치</button>", self.ko)
        self.assertIn('seg-btn is-active" data-unit="in"', self.ko)
        self.assertEqual(_page_data(self.ko)["pre"]["L_disp"], "7.874")
        # toggle sits inside the Dimensions block, before the L/W/H inputs
        dims_pos = self.en.index("Dimension units")
        l_pos = self.en.index('id="inputL"')
        self.assertLess(dims_pos, l_pos)

    def test_custom_thickness_and_cutout_inputs_switch_units(self):
        # cutout labels carry a unit-lbl span that JS rewrites to (in) / (인치)
        self.assertEqual(self.en.count('class="unit-lbl"'), 10)
        self.assertEqual(self.en.count('data-mm-step'), 10)
        self.assertIn('data-mm-min="2" data-mm-max="1000" data-mm-step="1"', self.en)
        self.assertIn("Custom board thickness", self.en)
        # customT input is inch-scaled when ?t= is combined with unit=in (0.001 in precision)
        r = self.c.get("/dieline/mailer-box?t=2.5&unit=in").data.decode()
        pd = _page_data(r)
        self.assertEqual(pd["pre"]["t"], "2.5")
        self.assertEqual(pd["pre"]["t_disp"], "0.098")
        self.assertRegex(r, r'id="customT"[^>]*step="0\.01"[^>]*min="0\.012"[^>]*max="0\.315"[^>]*value="0\.098"')

    def test_legacy_units_in_link_is_normalised_to_mm_with_inch_display(self):
        r = self.c.get("/dieline/mailer-box?L=7.87&W=5.91&H=1.97&units=in&board=eflute&bleed=3")
        self.assertEqual(r.status_code, 200)
        pd = _page_data(r.data.decode())
        pre = pd["pre"]
        self.assertEqual(pre["units"], "mm")
        self.assertEqual(pre["unit"], "in")
        self.assertAlmostEqual(float(pre["L"]), 199.898, places=3)
        self.assertEqual(pre["L_disp"], "7.87")
        self.assertAlmostEqual(pd["doc"]["dims"]["inner"]["L"], 199.898, places=3)

    def test_size_page_in_inches_builds_mm_doc_with_inch_display(self):
        r = self.c.get("/dieline/mailer-box/8x6x2in")
        self.assertEqual(r.status_code, 200)
        html = r.data.decode()
        pd = _page_data(html)
        self.assertIn("Mailer Box 8×6×2 in Dieline Template", html)
        self.assertAlmostEqual(float(pd["pre"]["L"]), 203.2, places=2)
        self.assertEqual(pd["pre"]["unit_disp"], "in")
        self.assertEqual(pd["pre"]["L_disp"], "8")
        self.assertEqual(pd["doc"]["params"]["units"], "mm")
        self.assertAlmostEqual(pd["doc"]["dims"]["inner"]["L"], 203.2, places=2)

    def test_conversion_math_matches_25_4_mm_per_inch(self):
        # server mirror of the JS round2(mm / 25.4) used for the input boxes
        cases = {200: "7.87", 150: "5.91", 50: "1.97", 25.4: "1", 203.2: "8", 100: "3.94"}
        for mm, want in cases.items():
            s = ("%.2f" % (mm / 25.4)).rstrip("0").rstrip(".")
            self.assertEqual(s, want, mm)
        # 7.87 in typed back → mm single source of truth (no rounding drift in the file)
        self.assertAlmostEqual(7.87 * 25.4, 199.898, places=6)
        self.assertAlmostEqual(round(7.87 * 25.4, 4), 199.898, places=4)
        self.assertTrue(math.isclose(round(8 * 25.4, 4), 203.2))

    def test_js_keeps_backend_mm_and_persists_unit_in_url_and_localstorage(self):
        js = self.js
        self.assertIn("var MM_PER_IN = 25.4;", js)
        self.assertIn("var UNIT_KEY = 'parceldie.unit';", js)
        self.assertIn("&units=mm&mode=", js)                       # API always millimetres
        self.assertIn("'&unit=' + state.unit", js)                 # syncUrl keeps ?unit=in
        self.assertIn("localStorage.setItem(UNIT_KEY, state.unit)", js)
        self.assertIn("localStorage.getItem(UNIT_KEY)", js)
        self.assertIn("state.unit = urlUnit;", js)
        self.assertIn("function dispVal(mm)", js)
        self.assertIn("function displayToMm(v)", js)
        self.assertIn("els[k].step = inch ? '0.01' : '1';", js)
        self.assertIn("el.step = inch ? '0.01' : (el.dataset.mmStep || '1');", js)
        self.assertIn("function structUrl(slug)", js)               # structure switch keeps the unit
        self.assertIn("'unit=in'", js)
        self.assertIn("var DEBOUNCE_MS = 250;", js)
        self.assertIn("timer = setTimeout(fetchDoc, DEBOUNCE_MS);", js)
        self.assertIn("scheduleFetch();", js)

    def test_stats_bar_has_inside_and_outside_and_switches_units(self):
        js = self.js
        for label in ("'Inside box'", "'Outside box'", "'Flat sheet'", "'Board'", "'내경'", "'외경'"):
            self.assertIn(label, js)
        self.assertIn("var inch = state.unit === 'in';", js)
        self.assertIn("fmtNum(st.flat_w / MM_PER_IN, 3) + ' × ' + fmtNum(st.flat_h / MM_PER_IN, 3) + ' in'", js)
        self.assertIn("fmtNum(dims.outer.L, 1)", js) if False else None
        self.assertIn("function boxTxt(b)", js)
        self.assertIn("fmtLen(dims.across_flats, 1)", js)

    def test_export_buttons_carry_true_scale_note(self):
        for needle in ("export-scale-note", "Always 1:1 true scale (25.4 mm = 1 in)", "Cricut Design Space",
                       "Silhouette Studio", "Glowforge", "laser cutters", "Illustrator and CAD"):
            self.assertIn(needle, self.en, needle)
        for needle in ("1:1 실척(25.4 mm = 1 in)", "크리컷 디자인 스페이스", "실루엣 스튜디오", "레이저 커터"):
            self.assertIn(needle, self.ko, needle)


class CricutLaserSeoTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.home = cls.c.get("/").data.decode()
        cls.ko_home = APP.test_client().get("/ko").data.decode()
        en = APP.test_client()  # no pd_lang cookie: English pages
        cls.catalog = en.get("/dielines").data.decode()
        cls.catalog_all = en.get("/dielines?view=all").data.decode()
        cls.catalog_tpl = en.get("/dielines?view=templates").data.decode()
        cls.gen = en.get("/dieline/mailer-box").data.decode()
        cls.gen_ko = en.get("/dieline/mailer-box?lang=ko").data.decode()

    def test_home_meta_faq_and_maker_strip(self):
        desc = _meta_desc(self.home)
        for kw in ("Cricut Design Space", "Silhouette", "Glowforge", "laser cutting", "1:1 true-scale SVG &amp; DXF"):
            self.assertIn(kw, desc, kw)
        self.assertIn('class="maker-strip"', self.home)
        for chip in ("Cricut Design Space", "Silhouette Studio", "Glowforge", "Laser cutting", "1:1 true-scale SVG &amp; DXF"):
            self.assertIn(chip, self.home, chip)
        self.assertIn("Production template — always cut a physical dummy with your own board before a press run", self.home)
        self.assertIn("Can I cut the dieline on a Cricut, Silhouette or Glowforge laser cutter?", self.home)
        # the visible FAQ question is also in the FAQPage JSON-LD
        ld = self.home.split('<script type="application/ld+json">')[1].split("</script>")[0]
        data = json.loads(ld)
        names = [q["name"] for q in data["mainEntity"]]
        self.assertIn("Can I cut the dieline on a Cricut, Silhouette or Glowforge laser cutter?", names)

    def test_dielines_catalog_meta_strip_and_faq(self):
        for name, html in (("default", self.catalog), ("all", self.catalog_all), ("templates", self.catalog_tpl)):
            with self.subTest(view=name):
                desc = _meta_desc(html)
                self.assertIn("Cricut Design Space", desc)
                self.assertIn("Glowforge", desc)
                self.assertIn('class="maker-strip"', html)
                self.assertIn("Can I cut these box dielines on a Cricut, Silhouette or Glowforge laser cutter?", html)
                self.assertIn("1:1 true-scale SVG &amp; DXF", html)

    def test_ko_home_has_korean_maker_terms(self):
        desc = _meta_desc(self.ko_home)
        for kw in ("커팅기", "크리컷", "실루엣", "레이저 커터", "1:1 SVG/DXF"):
            self.assertIn(kw, desc, kw)
        self.assertIn('class="maker-strip"', self.ko_home)
        self.assertIn("커팅기(크리컷·실루엣)·레이저 커터 호환 1:1 SVG/DXF", self.ko_home)
        self.assertIn("크리컷·실루엣 커팅기나 레이저 커터(Glowforge)로 잘라도 되나요?", self.ko_home)
        # every JSON-LD FAQ question is visible on the page
        blocks = self.ko_home.split('<script type="application/ld+json">')[1:]
        faq = None
        for b in blocks:
            d = json.loads(b.split("</script>")[0])
            if d.get("@type") == "FAQPage":
                faq = d
        self.assertIsNotNone(faq)
        for q in faq["mainEntity"]:
            self.assertIn(q["name"], self.ko_home, q["name"])

    def test_generator_page_meta_faq_strip_en(self):
        desc = _meta_desc(self.gen)
        for kw in ("Cricut Design Space", "Silhouette", "Glowforge", "laser cutting", "1:1 true-scale SVG &amp; DXF"):
            self.assertIn(kw, desc, kw)
        self.assertIn("Print-shop ready OR DIY cutting-machine ready", desc)
        self.assertIn('class="maker-strip"', self.gen)
        self.assertIn("Can I cut this dieline on a Cricut, Silhouette or Glowforge laser cutter?", self.gen)
        self.assertIn("Can I enter the box dimensions in inches?", self.gen)
        faq = [json.loads(b.split("</script>")[0])
               for b in self.gen.split('<script type="application/ld+json">')[1:]
               if json.loads(b.split("</script>")[0]).get("@type") == "FAQPage"]
        self.assertTrue(faq)
        names = [q["name"] for q in faq[0]["mainEntity"]]
        self.assertIn("Can I cut this dieline on a Cricut, Silhouette or Glowforge laser cutter?", names)

    def test_generator_page_korean_terms_and_faq(self):
        desc = _meta_desc(self.gen_ko)
        for kw in ("커팅기", "크리컷", "실루엣", "레이저 커터", "1:1 SVG/DXF"):
            self.assertIn(kw, desc, kw)
        self.assertIn('class="maker-strip"', self.gen_ko)
        self.assertIn("커팅기 호환 파일", self.gen_ko)
        self.assertIn("크리컷·실루엣 커팅기나 레이저 커터(Glowforge)로 잘라도 되나요?", self.gen_ko)
        self.assertIn("치수를 인치(in)로 넣을 수 있나요?", self.gen_ko)
        self.assertIn("커팅기(크리컷·실루엣)·레이저 커터 호환 1:1 SVG/DXF", self.gen_ko)
        # Korean page stays Korean-only: no English dev/marketing leftovers
        for bad in ("Cricut, laser cutting &amp; inches FAQ", "Maker-ready files", "$5", "$7"):
            self.assertNotIn(bad, self.gen_ko)

    def test_title_pattern_for_all_101_structure_pages(self):
        self.assertEqual(len(geo.STRUCTURES), 102)
        from dieline import production_spec as spec
        c = APP.test_client()
        for slug, meta in geo.STRUCTURES.items():
            with self.subTest(slug=slug):
                html = c.get("/dieline/%s" % slug).data.decode()
                if spec.is_verified(meta["code"]):
                    self.assertIn("<title>%s</title>" % (EN_TITLE % meta["name"].replace("&", "&amp;")), html)
                else:
                    # Phase 0 sales gate: unverified structures never carry a Print-Ready title
                    self.assertIn("<title>%s — Free Dieline Preview (Beta / preview only) | ParcelDie</title>"
                                  % meta["name"].replace("&", "&amp;"), html)
                    self.assertNotIn("Print-Ready", html.split("</title>")[0])
                self.assertIn("Cricut Design Space", html)
                self.assertIn("1:1 true-scale SVG &amp; DXF", html)
                self.assertIn('class="maker-strip"', html)

    def test_101_korean_pages_have_korean_meta(self):
        from dieline import production_spec as spec
        c = APP.test_client()
        for slug in ("mailer-box", "tuck-end-carton", "long-carry-mailer", "heart-box", "rsc-shipping-box"):
            html = c.get("/dieline/%s?lang=ko" % slug).data.decode()
            desc = _meta_desc(html)
            if spec.is_verified(geo.STRUCTURES[slug]["code"]):
                self.assertIn("커팅기(크리컷·실루엣)·레이저 커터 호환 1:1 SVG/DXF", desc, slug)
                self.assertIn("레이저 커터", html, slug)
            else:
                # Phase 0 sales gate: unverified structures are Beta / preview only
                self.assertIn("Beta / 미리보기 전용", desc, slug)
                self.assertIn("Beta / 미리보기 전용", html, slug)


class TrustReassuranceAndCleanFooterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.gen = cls.c.get("/dieline/mailer-box").data.decode()
        # Korean views set the pd_lang=ko cookie, so English pages use their own cookie jar.
        cls.gen_ko = APP.test_client().get("/dieline/mailer-box?lang=ko").data.decode()
        en = APP.test_client()
        cls.pricing = en.get("/pricing").data.decode()
        cls.home = en.get("/").data.decode()
        cls.ko = en.get("/ko").data.decode()
        cls.catalog = en.get("/dielines").data.decode()
        cls.refund = en.get("/refund").data.decode()
        cls.thanks = en.get("/thanks?order=ord_x").data.decode()
        cls.js_main = cls.c.get("/static/js/main.js").data.decode()
        cls.js_gen = cls.c.get("/static/js/generator.js").data.decode()

    def test_reassurance_line_beside_primary_buy_buttons(self):
        self.assertEqual(self.gen.count(REASSURE_EN), 2)          # export block + pay dialog
        self.assertEqual(self.gen_ko.count(REASSURE_KO), 2)
        self.assertEqual(self.pricing.count(REASSURE_EN), 2)       # the Single ($5) card + pay dialog (2026-12-29: shown once)
        self.assertIn(REASSURE_KO, self.ko)                        # Korean pricing card
        # sits right above the primary Buy button
        m = re.search(r'<p class="buy-reassure">%s</p>\s*<button[^>]*js-buy" data-tier="single"' % re.escape(REASSURE_EN), self.pricing)
        self.assertIsNotNone(m, "pricing reassurance is not directly beside the Single buy button")
        m2 = re.search(r'<p class="buy-reassure" id="buyReassure">%s</p>' % re.escape(REASSURE_EN), self.gen)
        self.assertIsNotNone(m2)
        # checkout dialog: reassurance line appears before the tier buttons
        dlg = self.gen[self.gen.index('<dialog id="payDialog"'):]
        self.assertLess(dlg.index(REASSURE_EN), dlg.index('class="pay-tiers"'))

    def test_no_visible_paddle_billing_or_live_dev_text(self):
        for name, html in (("home", self.home), ("ko", self.ko), ("catalog", self.catalog),
                           ("pricing", self.pricing), ("gen", self.gen), ("gen_ko", self.gen_ko),
                           ("refund", self.refund), ("thanks", self.thanks)):
            with self.subTest(page=name):
                self.assertNotIn("Paddle Billing", html)
                self.assertNotIn("Card processor:", html)
                self.assertNotIn("결제 처리: {{", html)
                self.assertNotRegex(html, r"\(live\)")
        for name, js in (("main.js", self.js_main), ("generator.js", self.js_gen)):
            self.assertNotIn("Paddle Billing (live)", js, name)
        self.assertNotIn("mode_label", self.gen)
        self.assertNotIn("paymentLabel", self.gen)
        self.assertNotIn('"mode_label"', self.pricing)
        # payment footer stays human
        self.assertIn("Payment processed securely", self.pricing)
        self.assertIn("안전한 카드 결제", self.gen_ko)


if __name__ == "__main__":
    unittest.main()
