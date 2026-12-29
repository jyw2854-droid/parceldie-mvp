"""2026-12-29 free-guide boundary fix — recommended box L×W×H removed from free copy.

The "diagnosis free, cure paid" lock (781a0e0) hides the optimal box dimensions in the
free API / DOM of the calculators. Three free content spots still printed the exact
recommended box dimensions (same examples as the Day 1 saving case):

  * /dim-weight-calculator Quick answer worked example (EN and ?lang=ko);
  * Guide 1 (/blog/dimensional-weight-calculator-right-size-box) "Right-sized box" table;
  * Guide 4 (/blog/right-size-amazon-fba-box-product-size-cushion) "Right-sized box" table;
  * /llms.txt worked example (same default inputs as the calculator).

Guards:
  * no recommended box inside / outside / carrier-rounded L×W×H in the rendered HTML,
    JSON-LD (FAQPage / Article) or meta description of those pages;
  * the free diagnosis stays: billable weight, weight saved %, volume reduction %,
    $ saving at the made-up rate, user input examples, carrier divisor rules;
  * one lock line: "$5 one-time pass (launch price through Jan 24, 2027 UTC)";
  * other guides' generic input-box / rounding examples are NOT removed.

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
GUIDE2 = "mailer-box-1-inch-too-big-ceiling-rounding"

# Recommended-box dimensions of the three worked examples (the Day 1 / calculator default
# case, the Guide 1 case and the Guide 4 case) — none may appear in free HTML, JSON-LD or
# meta descriptions.
RECOMMENDED_DIMS = (
    "342", "355.5", "232 × 132", "235 × 135", "14 × 10 × 6", "15 × 11 × 7",
    "14 x 10 x 6", "15 x 11 x 7",
    "7.5 × 5.5", "8.03", "5.62", "3.12", "204.0", "142.7", "79.2", "190.5", "139.7", "76.2",
    "9 × 6 × 4", "9 × 7 × 3", "9.53", "7.12", "242.1", "180.8", "228.6", "177.8",
    "10 × 8 × 4", "320 in³",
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
        cls.guide2 = cls.c.get("/blog/%s" % GUIDE2).data.decode()
        cls.llms = cls.c.get("/llms.txt").data.decode()
        cls.index = cls.c.get("/blog").data.decode()
        cls.guides = {p["slug"]: cls.c.get("/blog/%s" % p["slug"]).data.decode() for p in blog.POSTS}

    # ---- /dim-weight-calculator quick answer (EN + KO) --------------------------------
    def test_calculator_quick_answer_en_locked_diagnosis_kept(self):
        block = self.calc_en.split('id="quick-answer"')[1].split("</div>")[0]
        text = _text(block)
        for keep in ("330 × 220 × 120 mm product", "900 g", "5 mm padding", "E-flute (1.5 mm)",
                     "UPS Daily", "840 in³", "840 ÷ 139 = 6.04", "7.0 lb", "2.64 lb",
                     "1,155 in³", "9.0 lb", "22.2%", "139 in³/lb", "166 in³/lb", "5,000 cm³/kg",
                     "1,728 in³", LOCK_LINE_EN):
            self.assertIn(keep, text, keep)
        for leak in ("342", "355.5", "232", "132", "235", "135", "14 × 10 × 6", "15 × 11 × 7"):
            self.assertNotIn(leak, text, leak)

    def test_calculator_quick_answer_ko_locked_diagnosis_kept(self):
        block = self.calc_ko.split('id="quick-answer"')[1].split("</div>")[0]
        text = _text(block)
        for keep in ("330 × 220 × 120 mm", "900 g", "5 mm", "E-플루트(1.5 mm)", "UPS Daily",
                     "840 in³", "6.04", "7.0 lb", "2.64 lb", "1,155 in³", "9.0 lb", "22.2%",
                     LOCK_LINE_KO):
            self.assertIn(keep, text, keep)
        for leak in ("342", "355.5", "232", "132", "235", "135", "14 × 10 × 6", "15 × 11 × 7"):
            self.assertNotIn(leak, text, leak)
        self.assertNotIn("Quick answer:", text)

    # ---- Guide 1 ------------------------------------------------------------------------
    def test_guide1_right_sized_table_locked_and_diagnosis_kept(self):
        html = self.guide1
        for keep in ("🔒 Locked", LOCK_LINE_EN,
                     "<tr><td>Rounded volume</td><td>400 in³</td><td>216 in³ (−46%)</td></tr>",
                     "400 ÷ 139 = 2.88 → <strong>3 lb</strong>",
                     "216 ÷ 139 = 1.55 → <strong>2 lb</strong>",
                     "1.30 lb → 2 lb", "1.03 lb → 2 lb",
                     "<strong>3 lb</strong></td><td><strong>2 lb</strong>",
                     "3 lb → 2 lb", "33.3%", "$2.00 per order", "$1,000/month",
                     "7 × 5 × 2.5 in, 0.8 lb", "current box 10 × 8 × 5 in"):
            self.assertIn(keep, html, keep)
        body = html.split('<article')[1] if '<article' in html else html
        for leak in RECOMMENDED_DIMS:
            self.assertNotIn(leak, body, leak)
        # the old "outside was built" and "carrier-rounded sides" rows are gone
        self.assertNotIn("How the outside was built", html)
        self.assertNotIn("9 × 6 × 4", html)
        # meta description no longer advertises the right-sized box as free
        self.assertNotIn("See the right-sized box", _meta_desc(html))
        self.assertIn("Exact right-sized size + 1:1 dieline: $5 pass", _meta_desc(html))

    def test_guide1_jsonld_article_and_faq_carry_no_dims(self):
        for ld in _jsonld(self.guide1):
            blob = json.dumps(ld, ensure_ascii=False)
            for needle in RECOMMENDED_DIMS:
                self.assertNotIn(needle, blob, (ld.get("@type"), needle))
        post = blog.POST_BY_SLUG[GUIDE1]
        self.assertIn("Exact right-sized size + 1:1 dieline: $5 pass", post["meta_desc"])
        self.assertLessEqual(len(post["meta_desc"]), 160)

    # ---- Guide 4 ------------------------------------------------------------------------
    def test_guide4_right_sized_table_locked_and_diagnosis_kept(self):
        html = self.guide4
        for keep in ("🔒 Locked", LOCK_LINE_EN,
                     "<tr><td>Volume (FBA: no dimension rounding)</td><td>432 in³</td><td>211.6 in³</td></tr>",
                     "3.11 → <strong>4 lb</strong>", "1.52 → <strong>2 lb</strong>",
                     "1.05 lb → 2 lb", "0.88 lb → 1 lb",
                     "4 lb → 2 lb", "50% of current", "$3.80 per order", "$3,800/month",
                     "product 8 × 6 × 2 in, 0.6 lb", "current box 12 × 9 × 4 in",
                     "would round each side up and bill <strong>3 lb</strong> instead of 2 lb"):
            self.assertIn(keep, html, keep)
        for leak in RECOMMENDED_DIMS:
            self.assertNotIn(leak, html, leak)
        self.assertNotIn("Outside math (mailer)", html)
        for ld in _jsonld(html):
            blob = json.dumps(ld, ensure_ascii=False)
            for needle in RECOMMENDED_DIMS:
                self.assertNotIn(needle, blob, (ld.get("@type"), needle))

    # ---- /llms.txt ----------------------------------------------------------------------
    def test_llms_txt_worked_example_locked(self):
        txt = self.llms
        for keep in ("product 330 x 220 x 120 mm, 900 g, 5 mm padding per side, E-flute (1.5 mm) mailer box",
                     "840 in³", "DIM weight: 840 / 139 = 6.04 -> 7.0 lb; actual weight 2.64 lb -> billable 7.0 lb.",
                     "1,155 in³", "9.0 lb billable (22.2% more per parcel)",
                      LOCK_LINE_EN):
            self.assertIn(keep, txt, keep)
        for leak in ("342 x 232 x 132", "355.5 x 235 x 135", "14 x 10 x 6", "15 x 11 x 7"):
            self.assertNotIn(leak, txt, leak)

    # ---- /blog whole check --------------------------------------------------------------
    def test_blog_index_and_all_guides_carry_no_recommended_dims(self):
        self.assertIn("right-sized box", self.index)  # index headline stays
        # Guide 2's whole-inch rounding table is a generic example that happens to list a
        # 14 × 10 × 6 in box (840 in³) — that one token is expected only there.
        shared = tuple(t for t in RECOMMENDED_DIMS if t != "14 × 10 × 6")
        for slug, html in self.guides.items():
            with self.subTest(slug=slug):
                leaks = RECOMMENDED_DIMS if slug != GUIDE2 else shared
                clean = re.sub(r"\?v=[0-9a-fA-F]+", "", html)  # ignore asset version hashes
                for leak in leaks:
                    self.assertNotIn(leak, clean, leak)
                self.assertEqual(_meta_desc(html), blog.POST_BY_SLUG[slug]["meta_desc"])
        # blog CTA no longer claims the free calculator shows the right-sized box
        for slug, html in self.guides.items():
            self.assertNotIn("shows the right-sized box", html, slug)
        self.assertIn("the calculator shows the divisor and rounding rule it applied and the billable "
                      "weight before and after, free.", self.guide1)

    def test_other_guides_generic_examples_untouched(self):
        # Guide 2's ceiling-rounding threshold table is a generic whole-inch box example, not
        # a recommended box from a product — it stays.
        for keep in ("<tr><td>14 × 10 × 6 in</td><td>840 in³</td><td>6.04</td><td><strong>7 lb</strong></td></tr>",
                     "13 × 10 × 6 in", "12 × 10 × 6 in", "14 × 10 × 7 in"):
            self.assertIn(keep, self.guide2, keep)
        # Guide 3/8 example input boxes stay
        for keep in ("12 × 10 × 8 = 960 in³", "13 × 11 × 8 in"):
            self.assertIn(keep, self.guides["ups-vs-fedex-vs-usps-dimensional-weight-same-box"]
                          + self.guides["ups-retail-vs-daily-rate-dim-divisor-139-vs-166"], keep)


if __name__ == "__main__":
    unittest.main()
