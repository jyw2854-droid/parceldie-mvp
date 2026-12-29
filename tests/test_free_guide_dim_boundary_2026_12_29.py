"""2026-12-29 free-guide boundary — example ANSWER dims, volumes and back-solve formulas removed.

Chairman directive (2026-12-29): "ParcelDie 첫 화면에 절감 금액을 앞세워라. 무료는 현재 청구무게+절감액까지만,
최적 치수·도면은 결제 후에만 보여라. 예시 정답 치수와 산식은 제거하라."

Following 1dfb953 (which removed the recommended box L×W×H), the remaining example-answer
residues were removed from the free funnel copy:

  * /dim-weight-calculator Quick answer (EN + ?lang=ko): 840 in³, 1,155 in³, 840 ÷ 139 = 6.04,
    8.31 — gone; billable 9.0 lb → 7.0 lb (actual 2.64 lb), 22.2% kept;
  * /dim-weight-calculator "What happens under the hood" / "계산 방식": the inside/outside
    build-up recipe (product + padding + clearance, outer = inner + 2 × board) — gone;
  * Guide 1: 216 in³, 400 ÷ 139 = 2.88, 216 ÷ 139 = 1.55, the Rounded-volume row and the
    double-wall formula (+13.5 mm, outer_L = cavity_L + 2 × (2t + 2.5t)) — gone;
  * Guide 4: 432 in³, 211.6 in³, 3.11 → 4 lb, 1.52 → 2 lb, the Volume row and the same
    build-up formula — gone;
  * /llms.txt: 840 in³, 1,155 in³, 840 / 139 = 6.04, 8.31 — gone;
  * home FAQ ("What does the optimal box assume?", visible + FAQPage JSON-LD): the inside /
    outside formula and the 2 × (2t + 2.5t) build-up — gone;
  * every guide (blog index + all 11 posts + blog_posts meta/FAQ): the mailer build-up formula
    and its constants (+13.5 mm, 2t + 2.5t, 263.5 mm, 440 in³) — gone.

Kept (by directive): general carrier specs (139, 166, 5,000, 1,728 in³), before/after billable
weight (3 lb → 2 lb, 7.0 lb ↔ 9.0 lb), % saved and $ saved; generic DIM arithmetic on a GIVEN
box in the non-right-sizing guides (e.g. 8 × 8 × 8 in = 512 in³ → 4 lb).

Run from products/dieline-mvp:
  python3 -m unittest tests.test_free_guide_dim_boundary_2026_12_29 -v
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

_TMP = tempfile.mkdtemp(prefix="parceldie-guide-boundary-test-")
os.environ.setdefault("PARCELDIE_DB", os.path.join(_TMP, "test.db"))
os.environ.setdefault("PARCELDIE_DEMO_CHECKOUT", "1")
os.environ.setdefault("PARCELDIE_SUPPORT_EMAIL", "support@parceldie.com")
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import blog_posts as blog  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

LOCK_LINE_EN = ("Exact right-sized dimensions and the 1:1 print-ready dieline are unlocked with the "
                "$5 one-time pass (launch price through Jan 24, 2027 UTC).")
LOCK_LINE_KO = ("정확한 추천 치수와 1:1 인쇄용 도면은 $4 (VAT 포함) 1회권"
                "(런칭가 2027년 1월 24일 UTC까지)으로 열립니다.")

GUIDE1 = "dimensional-weight-calculator-right-size-box"
GUIDE4 = "right-size-amazon-fba-box-product-size-cushion"

# Example-answer tokens that must not appear in the funnel copy any more.
ANSWER_LEAKS = (
    "840 in³", "1,155 in³", "216 in³", "211.6 in³", "432 in³", "400 in³", "440 in³", "350 in³ (+54%)",
    "840 ÷", "216 ÷", "211.6 ÷", "400 ÷", "6.04", "8.31", "1.55", "1.52", "2.88", "3.11",
    "13.5 mm", "10.5 mm", "2t + 2.5t", "2.5t", "263.5", "9 × 6 × 4", "14 × 10 × 6",
    "342", "355.5", "14 × 10 × 6", "15 × 11 × 7",
)


def _jsonld(html):
    return [json.loads(b) for b in re.findall(r'<script type="application/ld\+json">(.*?)</script>',
                                               html, re.S)]


def _meta_desc(html):
    return html_mod.unescape(html.split('<meta name="description" content="')[1].split('">')[0])


def _text(html):
    return html_mod.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", html)))


class FreeGuideBoundaryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.c = APP.test_client()
        cls.calc_en = APP.test_client().get("/dim-weight-calculator").data.decode()
        cls.calc_ko = APP.test_client().get("/dim-weight-calculator?lang=ko").data.decode()
        cls.guide1 = cls.c.get("/blog/%s" % GUIDE1).data.decode()
        cls.guide4 = cls.c.get("/blog/%s" % GUIDE4).data.decode()
        cls.llms = cls.c.get("/llms.txt").data.decode()
        cls.index = cls.c.get("/blog").data.decode()
        cls.home = cls.c.get("/").data.decode()
        cls.ko_home = cls.c.get("/ko").data.decode()
        cls.guides = {p["slug"]: cls.c.get("/blog/%s" % p["slug"]).data.decode() for p in blog.POSTS}

    # ---- /dim-weight-calculator quick answer (EN + KO) --------------------------------
    def test_calculator_quick_answer_en_answer_free_diagnosis_kept(self):
        block = self.calc_en.split('id="quick-answer"')[1].split("</div>")[0]
        text = _text(block)
        for keep in ("330 × 220 × 120 mm product", "900 g", "5 mm padding", "E-flute (1.5 mm)",
                     "UPS Daily", "9.0 lb", "7.0 lb", "2.64 lb", "22.2%", "139 in³/lb", "166 in³/lb",
                     "5,000 cm³/kg", "1,728 in³", LOCK_LINE_EN):
            self.assertIn(keep, text, keep)
        for leak in ANSWER_LEAKS:
            self.assertNotIn(leak, text, leak)

    def test_calculator_quick_answer_ko_answer_free_diagnosis_kept(self):
        block = self.calc_ko.split('id="quick-answer"')[1].split("</div>")[0]
        text = _text(block)
        for keep in ("330 × 220 × 120 mm", "900 g", "5 mm", "E-플루트(1.5 mm)", "UPS Daily",
                     "9.0 lb", "7.0 lb", "2.64 lb", "22.2%", LOCK_LINE_KO):
            self.assertIn(keep, text, keep)
        for leak in ANSWER_LEAKS:
            self.assertNotIn(leak, text, leak)
        self.assertNotIn("Quick answer:", text)

    def test_calculator_page_has_no_answer_numbers_or_build_recipe(self):
        for html in (self.calc_en, self.calc_ko):
            text = _text(html)
            for leak in ("840 in³", "1,155 in³", "6.04", "8.31", "products + padding on both sides",
                         "product + padding on both sides", "inner + 2 × board thickness",
                         "Snug inner box = product", "제품 + 양쪽 완충재", "안치수 + 2 × 원지 두께"):
                self.assertNotIn(leak, text, leak)

    # ---- Guide 1 ------------------------------------------------------------------------
    def test_guide1_right_sized_table_locked_and_diagnosis_kept(self):
        html = self.guide1
        for keep in ("🔒 Locked", LOCK_LINE_EN,
                     "<tr><td>DIM weight</td><td><strong>3 lb</strong></td><td>🔒 Locked</td></tr>",
                     "1.30 lb → 2 lb", "1.03 lb → 2 lb",
                     "<strong>3 lb</strong></td><td><strong>2 lb</strong>",
                     "3 lb → 2 lb", "33.3%", "$2.00 per order", "$1,000/month",
                     "7 × 5 × 2.5 in, 0.8 lb", "current box 10 × 8 × 5 in"):
            self.assertIn(keep, html, keep)
        for leak in ANSWER_LEAKS + ("outer_L = cavity_L", "s_side"):
            self.assertNotIn(leak, html, leak)
        self.assertNotIn("Rounded volume", html)
        self.assertNotIn("How the outside was built", html)
        # meta description no longer advertises the right-sized box as free
        self.assertNotIn("See the right-sized box", _meta_desc(html))
        self.assertIn("Exact right-sized size + 1:1 dieline: $5 pass", _meta_desc(html))

    # ---- Guide 4 ------------------------------------------------------------------------
    def test_guide4_right_sized_table_locked_and_diagnosis_kept(self):
        html = self.guide4
        for keep in ("🔒 Locked", LOCK_LINE_EN,
                     "<tr><td>DIM weight (÷139)</td><td><strong>4 lb</strong></td><td>🔒 Locked</td></tr>",
                     "1.05 lb → 2 lb", "0.88 lb → 1 lb",
                     "4 lb → 2 lb", "50% of current", "$3.80 per order", "$3,800/month",
                     "product 8 × 6 × 2 in, 0.6 lb", "current box 12 × 9 × 4 in",
                     "would round each side up and bill <strong>3 lb</strong> instead of 2 lb"):
            self.assertIn(keep, html, keep)
        for leak in ANSWER_LEAKS:
            self.assertNotIn(leak, html, leak)
        for ld in _jsonld(html):
            blob = json.dumps(ld, ensure_ascii=False)
            for needle in ANSWER_LEAKS:
                self.assertNotIn(needle, blob, (ld.get("@type"), needle))

    # ---- /llms.txt ----------------------------------------------------------------------
    def test_llms_txt_worked_example_answer_free(self):
        txt = self.llms
        for keep in ("product 330 x 220 x 120 mm, 900 g, 5 mm padding per side, E-flute (1.5 mm) mailer box",
                     "7.0 lb", "2.64 lb", "9.0 lb", "22.2%", LOCK_LINE_EN):
            self.assertIn(keep, txt, keep)
        for leak in ANSWER_LEAKS:
            self.assertNotIn(leak, txt, leak)

    # ---- home FAQ (visible + JSON-LD) ---------------------------------------------------
    def test_free_savings_api_basis_drops_the_build_up_formula(self):
        # 2026-12-29: the free /api/dim/savings response (and the DOM that renders it) used to
        # spell out the paid answer's formula in basis.board / basis.clearance.
        payload = {"unit": "in", "product": {"L": 7, "W": 5, "H": 2.5, "unit": "in"},
                   "weight": {"value": 0.8, "unit": "lb"}, "current_box": {"L": 10, "W": 8, "H": 5},
                   "divisor_preset": "us_domestic", "clearance_in": 0.25, "box_style": "mailer-box",
                   "monthly_shipments": 500, "rate_per_unit": 2.0}
        j = self.c.post("/api/dim/savings", json=payload).get_json()
        self.assertTrue(j["dims_locked"])
        basis = json.dumps(j["basis"], ensure_ascii=False)
        for leak in ("2t + 2.5t", "13.5", "2 ×", "snapped UP to the next", "clearance per side, snapped"):
            self.assertNotIn(leak, basis, leak)
        for leak in ("2t + 2.5t", "13.5", "product + "):
            self.assertNotIn(leak, j["basis"]["board"] + " " + j["basis"]["clearance"], leak)
        self.assertIn("$5 pass", j["basis"]["board"])
        self.assertIn("$5 pass", j["basis"]["clearance"])
        # the free diagnosis in the same response is intact
        self.assertEqual(j["display"]["est_per_order"], "$2.00")
        self.assertEqual(j["display"]["est_per_month"], "$1,000.00")
        self.assertEqual(j["display"]["current_billable"], "3 lb")
        self.assertEqual(j["display"]["optimal_billable"], "2 lb")

    def test_home_faq_formula_removed(self):
        for html in (self.home, self.ko_home):
            for leak in ("2t + 2.5t", "2.5t", "10.5 mm", "13.5 mm", "snapped up to the next 0.25 in",
                         "Optimal inside size = product size", "cavity + 2t"):
                self.assertNotIn(leak, html, leak)
        # the "optimal box" FAQ answer still exists, now without the build-up recipe
        self.assertIn("What does the optimal box assume?", self.home)
        self.assertIn("the exact inside and outside dimensions are unlocked with the $5 pass",
                      self.home.lower())
        self.assertIn("the exact inside and outside dimensions are unlocked with the $5 pass",
                      json.dumps(_jsonld(self.home), ensure_ascii=False).lower())

    # ---- /blog whole check --------------------------------------------------------------
    def test_blog_index_and_all_guides_answer_free(self):
        self.assertIn("right-sized box", self.index)
        for slug, html in self.guides.items():
            with self.subTest(slug=slug):
                clean = re.sub(r"\?v=[0-9a-fA-F]+", "", html)  # ignore asset version hashes
                for leak in ("840 in³", "1,155", "216 in³", "211.6", "2t + 2.5t",
                             "263.5", "440 in³", "432 in³"):
                    self.assertNotIn(leak, clean, leak)
                # the bakery guide's "13.5 mm" is the Cookie Window Carton top-window bridge,
                # not the mailer build-up
                if slug != "bakery-window-cookie-treat-box-dieline-guide":
                    self.assertNotIn("13.5 mm", clean, "13.5 mm")
                self.assertEqual(_meta_desc(html), blog.POST_BY_SLUG[slug]["meta_desc"])
        for slug, html in self.guides.items():
            self.assertNotIn("shows the right-sized box", html, slug)
        self.assertIn("the calculator shows the divisor and rounding rule it applied and the billable "
                      "weight before and after, free.", self.guide1)
        for leak in ("outer_L = cavity_L", "2t + 2.5t", "13.5 mm"):
            self.assertNotIn(leak, self.index, leak)

    def test_generic_dim_arithmetic_on_given_boxes_untouched(self):
        # Generic DIM arithmetic on a GIVEN box (not the right-size answer) stays in the
        # explainer guides.
        for keep in ("8 × 8 × 8 in = 512 in³", "512 ÷ 139 = 3.68, rounded up to 4 lb DIM",
                     "6 × 4 × 3 in = 72 in³"):
            self.assertIn(keep, self.guides["how-to-stop-paying-for-air-in-shipping-boxes"], keep)
        for keep in ("12 × 10 × 8 = 960 in³", "960 ÷ 139 = 6.91 → 7 lb"):
            self.assertIn(keep, self.guides["ups-vs-fedex-vs-usps-dimensional-weight-same-box"], keep)
        for keep in ("1,680 cubic inches", "1,680 ÷ 139 = 12.09 lbs (12.086 before rounding)"):
            self.assertIn(keep, self.guides["fedex-dim-divisor-calculation-examples-ecommerce"], keep)
        # generic carrier specs & the ceiling-rounding threshold table stay
        for keep in ("139 in³/lb", "166 divisor", "5,000 cm³/kg", "1,728 in³"):
            self.assertIn(keep, self.guides["mailer-box-1-inch-too-big-ceiling-rounding"], keep)
        self.assertIn("≤ 556", self.guides["mailer-box-1-inch-too-big-ceiling-rounding"])


if __name__ == "__main__":
    unittest.main()
