"""2026-12-29 mobile (390px) label overlap fix on /dim-weight-calculator — CSS guards.

Root cause: `.calc-card .dim-grid { grid-template-columns: 1fr 1fr; }` (specificity 0,2,0) beat the
phone rule `.dim-grid { grid-template-columns: 1fr; }` (0,1,0) inside @media (max-width:640px), so
the calculator form stayed two columns (~155px each) on a 390px screen:
  * "PROTECTIVE PADDING per side" collided with the "5 mm" output,
  * "BOX TARE OVERRIDE (G)" hint "blank = blank area × gsm" overflowed into the next column,
  * "BILLABLE (LB)" broke mid-word ("BILLAB / LE (LB)") because of overflow-wrap:anywhere.
Fix: drop the calc-card override (base .dim-grid is already 1fr 1fr), let labels wrap on phone,
keep table header words whole on phone, and remove the UA range-input margin.

Playwright measurement evidence: tests/capture_mobile_css_fix_2026_12_29.py ->
downloads/parceldie-mobile-css-fix-2026-12-29/verification.json
"""
import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


class MobileCssFixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(os.path.join(ROOT, "static", "css", "app.css"), encoding="utf-8") as fh:
            cls.css = fh.read()
        cls.phone = cls.css[cls.css.index("@media (max-width: 640px)"):]
        cls.phone = cls.phone[:cls.phone.index("/* ---------- mobile order guarantee")]

    def test_calc_card_no_longer_overrides_phone_stack(self):
        self.assertNotIn(".calc-card .dim-grid", self.css)
        self.assertIn(".dim-grid { display: grid; grid-template-columns: 1fr 1fr;", self.css)
        self.assertIn(".dim-grid { grid-template-columns: 1fr; }", self.phone)

    def test_phone_labels_wrap_instead_of_colliding(self):
        self.assertIn(".field-label { flex-wrap: wrap; row-gap: 1px; }", self.phone)
        self.assertIn(".field-label .label-main, .field-label small { white-space: normal; }", self.phone)

    def test_phone_header_words_stay_whole(self):
        m = re.search(r"\.res-cmp th \{ font-size: \.62rem;[^}]*\}", self.phone)
        self.assertIsNotNone(m)
        self.assertIn("overflow-wrap: normal", m.group(0))
        self.assertIn("word-break: normal", m.group(0))

    def test_range_input_has_no_default_margin(self):
        self.assertIn('.dim-field input[type="range"], .ctrl-group input[type="range"] { width: 100%; margin: 0;', self.css)

    def test_calculator_markup_labels_untouched(self):
        with open(os.path.join(ROOT, "templates", "_calculator.html"), encoding="utf-8") as fh:
            tpl = fh.read()
        for needle in ("Protective padding", "per side", "Box tare override (g)", "blank = blank area × gsm",
                       "Padding / tape weight (g)", "paddingOut", "dimResults"):
            self.assertIn(needle, tpl, needle)


if __name__ == "__main__":
    unittest.main()
