"""2026-12-29 "diagnosis free, cure paid" — optimal box size paywall lock.

Run from products/dieline-mvp:
  python3 -m unittest tests.test_dim_size_lock_2026_12_29 -v

Guards the chairman directive (2026-12-29) + sales-master boundary review §2:
  * free /api/dim/calculate and /api/dim/savings keep the DIAGNOSIS (billable weight,
    weight saved, $ at the visitor's own rate, volume reduction %) and never carry the
    optimal box L×W×H (or absolute volumes / deep-link query strings) in JSON, DOM or URL;
  * an active paid pass (pd_pass cookie / X-Pass-Token) gets the full unlocked view;
  * the free CTA is the existing $5 Single Dieline Pass ("Unlock optimal box size &
    1:1 dieline — $5 one-time"), not a pre-filled generator link;
  * legal notices (14-day file-defect guarantee, physical dummy, 24 Jan 2027 UTC deadline)
    and the support@parceldie.com default stay intact.
"""
import json
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-dimlock-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PARCELDIE_ADMIN_TOKEN"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

UNLOCK_LABEL = "Unlock optimal box size & 1:1 dieline — $5 one-time"
UNLOCK_LABEL_KO = "최적 박스 치수 & 1:1 도면 잠금 해제 — $4 (VAT 포함) 1회 결제"


def _new_pass(tier="day30"):
    order = A.STORE.create_order(tier, "demo")
    _, _, tok = A.STORE.complete_order(order["id"], provider_ref="test-unlock", paid=False)
    return tok


def _unlocked_client(tier="day30"):
    c = APP.test_client()
    c.set_cookie("pd_pass", _new_pass(tier))
    return c


def _calc_payload(L=330, W=220, H=120, unit="mm", weight=900, wunit="g", padding=5, carrier="ups_daily",
                  board_t=1.5, box_style="mailer-box"):
    return {"product": {"L": L, "W": W, "H": H, "unit": unit}, "weight": {"value": weight, "unit": wunit},
            "padding_mm": padding, "carrier": carrier, "board_t": board_t, "box_style": box_style}


def _wedge_payload(**over):
    p = {"unit": "in", "product": {"L": 7, "W": 5, "H": 2.5, "unit": "in"},
         "weight": {"value": 0.8, "unit": "lb"}, "current_box": {"L": 10, "W": 8, "H": 5},
         "divisor_preset": "us_domestic", "clearance_in": 0.25, "box_style": "mailer-box",
         "monthly_shipments": 500, "rate_per_unit": 2.0}
    p.update(over)
    return p


class CalcLockTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_free_calculate_hides_every_optimal_size_field(self):
        j = self.c.post("/api/dim/calculate", json=_calc_payload()).get_json()
        self.assertTrue(j["ok"])
        self.assertTrue(j["dims_locked"])
        self.assertEqual(j["pass_price"], "$5")
        self.assertEqual(j["unlock"]["label"], UNLOCK_LABEL)
        self.assertEqual(j["unlock"]["tier"], "single")
        # diagnosis stays free
        self.assertEqual(j["snug"]["billable_weight"], 7.0)
        self.assertEqual(j["snug"]["dim_weight"], 7.0)
        self.assertEqual(j["oversize"]["billable_weight"], 9.0)
        self.assertEqual(j["savings"]["billable_weight_saved"], 2.0)
        self.assertEqual(j["savings"]["billable_pct_saved"], 22.2)
        # 2026-12-29: the volume-reduction % is a back-solve route (current volume × (1 − pct)
        # = the snug volume → its rounded sides) — not part of the free view either
        self.assertNotIn("volume_pct_saved", j["savings"])
        self.assertEqual(j["carrier"]["divisor"], 139)
        # optimal size fields removed (review §2-3(b))
        for blk in ("snug", "oversize"):
            for k in ("inner", "outer", "label", "volumes", "volume_m3", "fill_pct", "detail", "dim_raw"):
                self.assertNotIn(k, j[blk], (blk, k))
        self.assertNotIn("volumes", j)
        self.assertNotIn("links", j)
        self.assertEqual(j["links_plain"][0], "mailer-box")
        self.assertTrue(all("?" not in s and "L=" not in s for s in j["links_plain"]))
        self.assertNotIn("oversize", j["box_tare"])
        self.assertIsNone(j["box_tare"]["snug"]["formula"])
        self.assertNotIn("blank_area_m2", j["box_tare"]["snug"])

    def test_free_calculate_json_grep_zero_optimal_dims(self):
        # default 330×220×120 mm → snug inner 342×232×132, outer 355.5×235×135
        blob = json.dumps(self.c.post("/api/dim/calculate", json=_calc_payload()).get_json(), ensure_ascii=False)
        for needle in ("342", "232", "132", "355.5", "235", "135", "L=3", "W=2", "H=1", "inner", "outer"):
            self.assertNotIn(needle, blob.replace('"inner"', "").replace('"outer"', ""), needle)
        # every box style / metric carrier: no dims in the free JSON
        for style, dims in (("mailer-box", ("342", "232", "132")),
                            ("rsc-shipping-box", ("344", "234", "134")),
                            ("tuck-end-carton", ("342", "232", "132"))):
            with self.subTest(style=style):
                b = json.dumps(self.c.post("/api/dim/calculate", json=_calc_payload(box_style=style)).get_json(),
                               ensure_ascii=False)
                for nd in dims:
                    self.assertNotIn(nd, b, nd)
                self.assertNotIn('"links"', b)
                self.assertNotIn("L=", b)

    def test_paid_pass_unlocks_full_calculate_view(self):
        uc = _unlocked_client()
        j = uc.post("/api/dim/calculate", json=_calc_payload()).get_json()
        self.assertFalse(j["dims_locked"])
        self.assertEqual(j["snug"]["inner"], {"L": 342.0, "W": 232.0, "H": 132.0})
        self.assertEqual(j["snug"]["outer"], {"L": 355.5, "W": 235.0, "H": 135.0})
        self.assertIn("L=342&W=232&H=132", j["links"]["mailer-box"])
        # X-Pass-Token header works too (no cookie)
        tok = _new_pass()
        jh = self.c.post("/api/dim/calculate", json=_calc_payload(), headers={"X-Pass-Token": tok}).get_json()
        self.assertFalse(jh["dims_locked"])
        self.assertEqual(jh["snug"]["inner"]["L"], 342.0)

    def test_spent_single_pass_locks_again(self):
        c = APP.test_client()
        c.set_cookie("pd_pass", _new_pass("single"))
        before = c.post("/api/dim/calculate", json=_calc_payload()).get_json()
        self.assertFalse(before["dims_locked"])
        # spend the single credit on a real export (the paid dieline)
        r = c.get("/api/export/mailer-box/svg?L=342&W=232&H=132&units=mm&mode=inner&board=eflute&bleed=3")
        self.assertEqual(r.status_code, 200)
        after = c.post("/api/dim/calculate", json=_calc_payload()).get_json()
        self.assertTrue(after["dims_locked"])
        self.assertNotIn("inner", after["snug"])

    def test_korean_label_uses_ko_price(self):
        c = APP.test_client()
        j = c.post("/api/dim/calculate?lang=ko", json=_calc_payload()).get_json()
        self.assertEqual(j["unlock"]["label"], UNLOCK_LABEL_KO)
        self.assertEqual(j["pass_price"], "$4 (VAT 포함)")


class SavingsLockTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()
        self.wedge_src = self.c.get("/static/js/wedge.js").data.decode()

    def test_free_savings_hides_optimal_dims_and_deep_link(self):
        j = self.c.post("/api/dim/savings", json=_wedge_payload()).get_json()
        self.assertTrue(j["ok"] and j["dims_locked"])
        # diagnosis free: 3 lb → 2 lb, 1 lb saved (33.3%), $2.00/order, $1,000/month, volume −46%
        self.assertEqual(j["current"]["billable_weight"], 3.0)
        self.assertEqual(j["optimal"]["billable_weight"], 2.0)
        self.assertEqual(j["savings"]["billable_weight_saved"], 1.0)
        self.assertEqual(j["savings"]["billable_pct_saved"], 33.3)
        self.assertEqual(j["savings"]["est_savings_per_order"], 2.0)
        self.assertEqual(j["savings"]["est_savings_per_month"], 1000.0)
        self.assertNotIn("volume_pct_saved", j["savings"])
        self.assertEqual(j["display"]["saved_weight"], "1 lb")
        self.assertEqual(j["display"]["est_per_month"], "$1,000.00")
        self.assertEqual(j["display"]["current_size"], "10 × 8 × 5 in")
        self.assertEqual(j["display"]["optimal_billable"], "2 lb")
        # optimal size gone (keys + values)
        for k in ("inside", "inside_mm", "outside", "outside_mm", "outside_text", "inside_text",
                  "outer_used", "volume", "vol_text", "detail", "formula", "dim_raw", "volumes"):
            self.assertNotIn(k, j["optimal"], k)
        for k in ("optimal_title", "optimal_inside", "optimal_outside", "optimal_volume", "formula_optimal"):
            self.assertNotIn(k, j["display"], k)
        self.assertNotIn("optimal", j["display"].get("volume_lines") or {})
        self.assertNotIn("optimal", j.get("volumes") or {})
        self.assertNotIn("snapped_inside_mm", j["clearance_snap"])
        self.assertNotIn("raw_inside_mm", j["clearance_snap"])
        # CTA: unlock label + safe href, never dims
        self.assertEqual(j["cta"]["href"], "/pricing")
        self.assertEqual(j["cta"]["label"], UNLOCK_LABEL)
        self.assertTrue(j["cta"]["locked"])
        for k in ("inside", "outside", "outside_text"):
            self.assertNotIn(k, j["cta"], k)
        self.assertNotIn("?", j["cta"]["href"])
        # legal notices intact (guarantee line is rendered by wedge.js next to cta.formats)
        self.assertIn("physical dummy", j["cta"]["dummy_line"].lower())
        self.assertIn("$5 Launch Event price", j["cta"]["price_notice"])
        self.assertIn("Fold-checked spec", j["cta"]["fold_check"])
        self.assertIn("refund", j["cta"]["refund_line"].lower())
        self.assertIn("14-day file-defect guarantee", self.wedge_src)
        self.assertIsNone(j["box_tare"]["optimal"]["formula"])
        self.assertNotIn("blank_area_m2", j["box_tare"]["optimal"])

    def test_free_savings_json_grep_zero_optimal_dims(self):
        blob = json.dumps(self.c.post("/api/dim/savings", json=_wedge_payload()).get_json(), ensure_ascii=False)
        for needle in ("7.5", "5.5", "190.5", "139.7", "76.2", "204.0", "142.7", "79.2",
                       "8.03", "5.62", "3.12", "216", "× 6", "9×6", "l=7.5", "w=5.5", "h=3", "/dieline/"):
            self.assertNotIn(needle, blob, needle)
        # metric / RSC / tuck-end payloads too
        for over in ({"unit": "mm", "product": {"L": 178, "W": 127, "H": 64}, "weight": {"value": 363, "unit": "g"},
                      "current_box": {"L": 254, "W": 203, "H": 127}, "divisor_preset": "metric_intl"},
                     {"box_style": "rsc-shipping-box"},
                     {"box_style": "tuck-end-carton"}):
            with self.subTest(over=list(over)):
                b = json.dumps(self.c.post("/api/dim/savings", json=_wedge_payload(**over)).get_json(),
                               ensure_ascii=False)
                self.assertNotIn("/dieline/", b)
                self.assertNotIn("optimal_inside", b)
                self.assertNotIn("snapped_inside_mm", b)

    def test_paid_pass_unlocks_savings_full_view(self):
        uc = _unlocked_client()
        j = uc.post("/api/dim/savings", json=_wedge_payload()).get_json()
        self.assertFalse(j["dims_locked"])
        self.assertEqual(j["optimal"]["inside_text"], "7.5 × 5.5 × 3 in")
        self.assertEqual(j["display"]["optimal_outside"], "8.03 × 5.62 × 3.12 in")
        self.assertEqual(j["cta"]["href"],
                         "/dieline/mailer-box?l=7.5&w=5.5&h=3&unit=in&mode=inner&board=eflute&bleed=3")
        self.assertEqual(j["cta"]["label"], "Open your 1:1 dieline in the generator →")

    def test_korean_free_savings_cta_label(self):
        j = self.c.post("/api/dim/savings?lang=ko", json=_wedge_payload()).get_json()
        self.assertEqual(j["cta"]["label"], UNLOCK_LABEL_KO)


class FrontEndWiringTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()
        self.calc_js = self.c.get("/static/js/calculator.js").data.decode()
        self.wedge_js = self.c.get("/static/js/wedge.js").data.decode()
        self.css = self.c.get("/static/css/app.css").data.decode()

    def test_calculator_js_locked_ui_and_unlock_flow(self):
        js = self.calc_js
        # locked branch never renders dimsTxt(snug.inner)/dimsTxt(snug.outer)
        locked_head = js.split("if (locked) {")[1].split("} else {")[0]
        self.assertNotIn("dimsTxt(snug.inner)", locked_head)
        self.assertNotIn("dimsTxt(snug.outer)", locked_head)
        self.assertIn("dimLockedSize", locked_head)
        self.assertIn("dimLockedCell", js)
        # free CTA = unlock button -> existing payDialog('single'); no generator href in free view
        self.assertIn('id="dimUnlockBtn"', js)
        self.assertIn("window.PD.openDialog('single')", js)
        self.assertIn("data-tier=\"single\"", js)
        self.assertIn("dim_open_optimal_dieline", js)
        # pass change re-runs the calculation to reveal the unlocked result
        self.assertIn("window.PD.onPassChange", js)
        self.assertIn("lastRes.dims_locked", js)
        # share link stays inputs-only (never adds optimal dims / result params)
        m = re.search(r"function resultParams\(\) \{(.*?)\n  \}", js, re.S)
        self.assertIsNotNone(m)
        body = m.group(1)
        for forbidden in ("snug", "optimal", "inside", "outside", "inner", "outer", "dims"):
            self.assertNotIn(forbidden, body, forbidden)
        for allowed in ("'L'", "'W'", "'H'", "'unit'", "'weight'", "'wunit'", "'padding'", "'carrier'",
                        "'board'", "'box'", "'tare'", "'padw'", "'tape'", "'lang'"):
            self.assertIn(allowed, body, allowed)
        # locked micro-copy + legal lines
        self.assertIn(UNLOCK_LABEL, js)
        self.assertIn("14-day file-defect guarantee", js)
        self.assertIn("24 January 2027 (UTC)", js)
        self.assertIn("Always cut a physical dummy", js)
        self.assertIn("14일 파일 결함 보장", js)

    def test_korean_lock_cell_uses_ko_price_not_hardcoded_5(self):
        # 2026-12-29: the locked size-table cells show "치수는 $5 이용권" ($5 is the global price;
        # Korea pays $4 incl. VAT). The Korean text must come from KO_PRICE (data-ko-price).
        js = self.calc_js
        self.assertNotIn("치수는 $5", js)
        self.assertEqual(js.count("'치수는 ' + KO_PRICE + ' 이용권'"), 2)
        self.assertIn('T(\'Size in the $5 pass\', \'치수는 \' + KO_PRICE + \' 이용권\')', js)
        # the seller-rendered Korean page carries the $4 price the script reads
        ko = self.c.get("/dim-weight-calculator?lang=ko").data.decode()
        self.assertIn('data-ko-price="$4 (VAT 포함)"', ko)
        # no Korean string literal in the calculator script hardcodes the global $5 price
        for m in re.finditer(r"'([^'\\]*(?:\\.[^'\\]*)*)'", js):
            lit = m.group(1)
            if "$5" in lit and any("\uac00" <= ch <= "\ud7a3" for ch in lit):
                self.fail("hardcoded $5 in Korean string literal: " + lit)

    def test_wedge_js_locked_ui_and_unlock_flow(self):
        js = self.wedge_js
        self.assertIn("r.dims_locked", js)
        # the optimal size fields are rendered ONLY in the unlocked (paid pass) branch
        locked_tbl = js.split("if (locked) {")[1].split("} else {")[0] + js.split("} else {")[1].split("\n    html += '</tbody></table>';")[0]
        unlocked_tbl = js.split("if (locked) {")[1].split("} else {")[1].split("\n    html += '</tbody></table>';")[0]
        self.assertNotIn("optimal_inside", locked_tbl)
        self.assertNotIn("optimal_outside", locked_tbl)
        self.assertIn("optimal_inside", unlocked_tbl)
        # locked row shows a lock, not the optimal dims
        self.assertIn("🔒 Locked", js)
        self.assertIn("window.PD.openDialog('single')", js)
        self.assertIn("window.PD.onPassChange", js)
        self.assertIn("closest('#wedgeCta')", js)
        self.assertIn("dim_open_optimal_dieline", js)
        # legal micro lines kept in the locked render
        self.assertIn("14-day file-defect guarantee", js)
        self.assertIn("cta.dummy_line", js)
        self.assertIn("cta.price_notice", js)

    def test_css_has_lock_styles(self):
        for needle in (".res-locked-cell", ".wedge-locked", ".res-head.is-locked"):
            self.assertIn(needle, self.css, needle)

    def test_first_screen_copy_matches_the_boundary(self):
        home = self.c.get("/").data.decode()
        self.assertIn("Enter your product size and the box you ship today. <strong>Free:</strong> your current billable weight, the weight a right-sized box cuts, and your <strong>dollar saving — $ per order and $ per month</strong> at your rate. <strong>The exact right-sized size and its production dieline are one $5 pass.</strong>", home)
        self.assertNotIn("See the right-sized box and your billable-weight savings — free", home)
        self.assertNotIn("see the right-sized box free", home)
        self.assertNotIn("show the right-sized box only", home)
        self.assertIn("Enter product → see the billable weight you can cut, free → unlock the exact size + dieline for $5", home)
        self.assertIn("See the billable-weight difference — free", home)
        self.assertIn("Unlock the exact size + dieline — $5", home)
        self.assertIn("The exact size is the paid part:", home)
        # og:image:alt no longer names the optimal dims
        self.assertNotIn("7.5 × 5.5 × 3 in", home)
        self.assertIn("billable weight 3 lb to 2 lb", home)
        for path in ("/dim-weight-calculator", "/dim-weight-calculator?lang=ko"):
            calc = self.c.get(path).data.decode()
            self.assertNotIn("then show the box size that actually protects it", calc)
            self.assertNotIn("제품을 제대로 보호하는 박스 크기를 찾아 드립니다", calc)
        en = APP.test_client().get("/dim-weight-calculator").data.decode()
        self.assertIn("then show your current billable weight, what a right-sized box saves, and the one $5 pass that reveals the exact size and its production dieline.", en)
        ko = APP.test_client().get("/dim-weight-calculator?lang=ko").data.decode()
        self.assertIn("정확한 치수와 1:1 도면을 여는 $4 (VAT 포함) 1회권을 안내합니다.", ko)
        pricing = APP.test_client().get("/pricing").data.decode()
        self.assertNotIn("DIM weight calculator &amp; box-size optimizer", pricing)
        self.assertIn("DIM weight &amp; billable-weight savings calculator (the exact right-sized size + dieline come with a $5 pass)", pricing)

    def test_legal_and_support_defaults_untouched(self):
        # b2ff8bd + b3598f3 guards: support email default, 14-day guarantee, dummy, launch deadline
        self.assertEqual(A.SUPPORT_EMAIL, "support@parceldie.com")
        self.assertIn("14 days", A.GUARANTEE_LINE_EN)
        self.assertIn("dummy", A.GUARANTEE_LINE_EN.lower())
        for path in ("/pricing", "/refund", "/terms"):
            html = APP.test_client().get(path).data.decode()
            self.assertIn("24 January 2027 (UTC)", html, path)
        home = APP.test_client().get("/").data.decode()
        self.assertIn("14-day file-defect guarantee", home)
        self.assertIn("Always cut a physical dummy", home)


if __name__ == "__main__":
    unittest.main()
