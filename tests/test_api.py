import hashlib
import hmac
import json
import os
import re
import sys
import tempfile
import time
import unittest
from datetime import datetime, timedelta, timezone

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-test-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import geometry as g  # noqa: E402

APP = A.app
APP.config["TESTING"] = True


def mailer_qs(L=200, W=150, H=50):
    return "L=%s&W=%s&H=%s&units=mm&mode=inner&board=eflute&bleed=3" % (L, W, H)


class PageTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_all_pages_ok(self):
        paths = ["/", "/dim-weight-calculator", "/dielines", "/pricing", "/terms", "/privacy", "/thanks", "/robots.txt", "/sitemap.xml"]
        paths += ["/dieline/%s" % s for s in g.STRUCTURE_ORDER]
        for p in paths:
            r = self.c.get(p)
            self.assertEqual(r.status_code, 200, p)
            self.assertGreater(len(r.data), 40 if p.endswith(".txt") else 500, p)

    def test_seo_size_pages(self):
        for slug in g.STRUCTURE_ORDER:
            L, W, H = g.STRUCTURES[slug]["presets"][0]
            for path in ("/dieline/%s/%sx%sx%smm" % (slug, L, W, H), "/dieline/%s/%sx%sx%s-mm" % (slug, L, W, H)):
                r = self.c.get(path)
                self.assertEqual(r.status_code, 200, path)
                self.assertIn(b"pageData", r.data)
        self.assertEqual(self.c.get("/dieline/mailer-box/not-a-size").status_code, 404)
        self.assertEqual(self.c.get("/dieline/unknown-box").status_code, 404)

    def test_sitemap_and_robots(self):
        r = self.c.get("/sitemap.xml")
        xml = r.data.decode()
        self.assertIn("<urlset", xml)
        import app as _A
        for slug in _A.VISIBLE_SLUGS:   # 2026-12-26: public catalog only (hidden slugs are not indexed)
            self.assertIn("/dieline/%s<" % slug, xml)
            L, W, H = g.STRUCTURES[slug]["presets"][0]
            self.assertIn("/dieline/%s/%sx%sx%smm" % (slug, L, W, H), xml)
        for slug in _A.HIDDEN_SLUGS:
            self.assertNotIn("/dieline/%s<" % slug, xml)
        self.assertNotIn("cake-carrier-tall", xml)
        self.assertIn("/dim-weight-calculator", xml)
        self.assertIn("/pricing", xml)
        rb = self.c.get("/robots.txt").data.decode()
        self.assertIn("Disallow: /api/", rb)
        self.assertIn("Sitemap:", rb)

    def test_home_has_structures_and_category_tabs(self):
        # v2 Phase 1: the home hero showcases the Best-8 best sellers (not all 101) with direct links.
        import app as _A
        visible_top8 = [s["slug"] for s in _A._structures_public() if s["tier"] == "top"][:8]
        html = self.c.get("/").data.decode()
        home_best = re.findall(r'class="struct-card" data-cat="[^"]+" data-slug="([^"]+)"', html)
        self.assertEqual(home_best, visible_top8)
        for slug in visible_top8:
            self.assertIn('href="/dieline/%s"' % slug, html)
        self.assertIn('href="/dielines"', html)
        self.assertNotIn('data-slug="octagon-box"', html)  # specialty shapes demoted from home
        cat_html = self.c.get("/dielines").data.decode()
        for cat in ("E-Commerce Mailers", "Food &amp; Bakery", "Cosmetics &amp; Wellness", "Apparel &amp; Retail",
                    "Gifting &amp; Events", "Shipping &amp; Heavy-Duty", "Display &amp; Counter"):
            self.assertIn(cat, cat_html)
        self.assertIn('data-cat="all"', cat_html)
        self.assertIn("DEMO / SANDBOX CHECKOUT", html)

    def test_pricing_shows_tiers_and_no_auto_renewal(self):
        html = self.c.get("/pricing").data.decode()
        for s in ("$5", "$19", "$29", "Single Dieline Pass", "5-Dieline Pack", "30-Day Unlimited Pass", "auto-renew"):
            self.assertIn(s, html)

    def test_single_price_is_5_usd_one_visible_price(self):
        """2026-12-26 (#13070): Single Dieline Pass is $5 (500 cents); no $7 regular-price strikethrough,
        no won conversion — regional pricing is auto-applied at checkout and shown before payment."""
        from dieline import store as st
        single = st.TIERS["single"]
        self.assertEqual(single["price_cents"], 500)
        self.assertEqual(single["price"], "$5")
        self.assertEqual(single["regular_price"], "")
        self.assertFalse(single["launch_event"])
        # the other two tiers are untouched
        self.assertEqual(st.TIERS["pack5"]["price_cents"], 1900)
        self.assertEqual(st.TIERS["day30"]["price_cents"], 2900)
        j = self.c.get("/api/pricing").get_json()
        by_id = {t["id"]: t for t in j["tiers"]}
        self.assertEqual(by_id["single"]["price_cents"], 500)
        self.assertEqual(by_id["single"]["launch_badge"], "$5 one-time")
        html = self.c.get("/pricing").data.decode()
        self.assertIn("Sandbox checkout · $5", html)
        self.assertIn("Sandbox checkout · $19", html)
        self.assertIn("Sandbox checkout · $29", html)
        for page in ("/pricing", "/", "/dieline/mailer-box"):
            h = self.c.get(page).data.decode()
            self.assertNotIn("$7", h, page)
            self.assertNotIn("was-price", h, page)
            self.assertNotIn("Launch rate", h, page)
            self.assertNotIn("5,500", h, page)
            self.assertIn("$5 Launch Event price — a regional discount is applied automatically at checkout by billing country", h, page)
        home = self.c.get("/").data.decode()
        self.assertIn("$5 once", home)
        gen = self.c.get("/dieline/mailer-box").data.decode()
        self.assertIn("$5 pass", gen)
        self.assertIn("$5 one-time", gen)

    def test_terms_and_privacy_content(self):
        terms = self.c.get("/terms").data.decode()
        self.assertIn("auto-renewal", terms)
        self.assertIn("Commercial-use licence", terms)
        self.assertIn("white dummy", terms)
        privacy = self.c.get("/privacy").data.decode()
        # 2026-12-28 legal audit P-04: the old "No tracking cookies" claim was replaced by an accurate
        # cookie disclosure (pd_pass / pd_lang plus Paddle's pw_user / pw_session).
        self.assertIn("pd_pass", privacy)
        self.assertIn("pw_user", privacy)
        self.assertNotIn("No tracking cookies", privacy)
        self.assertIn("SHA-256", privacy)

    def test_no_personal_information_anywhere(self):
        blob = []
        for p in ["/", "/dim-weight-calculator", "/dielines", "/pricing", "/terms", "/privacy", "/sitemap.xml"] + \
                 ["/dieline/%s" % s for s in g.STRUCTURE_ORDER]:
            blob.append(self.c.get(p).data.decode("utf-8", "ignore"))
        text = "\n".join(blob).lower()
        # owner name / handle / phone as fragments (kept split so this guard file holds no plaintext PII)
        needles = ("\uc804\uc591\uc6d0", "yang" + "won", "jyw" + "2854", "jeon" + "yangwon", "9480" + "-" + "2854")
        for needle in needles:
            self.assertNotIn(needle.lower(), text)
        self.assertIn("support@parceldie.com", text)
        self.assertNotIn("support@example.com", text)

    def test_security_headers(self):
        r = self.c.get("/")
        self.assertEqual(r.headers.get("X-Content-Type-Options"), "nosniff")
        self.assertIn("Content-Security-Policy", r.headers)
        self.assertEqual(r.headers.get("X-Frame-Options"), "SAMEORIGIN")
        r2 = self.c.get("/api/health")
        self.assertIn("no-store", r2.headers.get("Cache-Control", ""))

    def test_api_health(self):
        j = self.c.get("/api/health").get_json()
        self.assertTrue(j["ok"])
        self.assertEqual(j["structures"], len(g.STRUCTURES))
        self.assertGreaterEqual(j["structures"], 16)
        self.assertEqual(j["templates"], 100)
        self.assertEqual(j["payment_provider"], None)
        self.assertTrue(j["demo_mode"])


class DielineApiTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_geometry_json_ok(self):
        r = self.c.get("/api/dieline/mailer-box?" + mailer_qs())
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        for k in ("layers", "stats", "model", "signature", "dims", "sheet"):
            self.assertIn(k, j)
        self.assertEqual(j["structure"], "mailer-box")
        self.assertEqual(len(j["layers"]["cut"]), 1)
        self.assertEqual(j["model"]["type"], "rig")

    def test_geometry_json_all_structures(self):
        for slug in g.STRUCTURE_ORDER:
            d0 = g.STRUCTURES[slug]["default"]
            r = self.c.get("/api/dieline/%s?L=%s&W=%s&H=%s&units=mm&mode=inner&board=%s&bleed=3" % (
                slug, d0["L"], d0["W"], d0["H"], g.STRUCTURES[slug]["board"]))
            self.assertEqual(r.status_code, 200, slug)
            j = r.get_json()
            self.assertEqual(j["structure"], slug)
            self.assertGreater(j["stats"]["flat_w"], 0)

    def test_bad_inputs(self):
        for qs, code in (("L=abc&W=10&H=10", "bad_number"), ("L=0&W=10&H=10", "bad_dimension"),
                         ("L=10&W=10&H=10&units=yd", "bad_unit"), ("L=10&W=10&H=10&mode=side", "bad_mode"),
                         ("L=10&W=10&H=10&bleed=99", "bad_bleed"), ("L=10&W=10&H=10&t=99", "bad_thickness")):
            r = self.c.get("/api/dieline/mailer-box?" + qs)
            self.assertEqual(r.status_code, 400, qs)
            self.assertEqual(r.get_json()["error"], code)
        self.assertEqual(self.c.get("/api/dieline/nope?L=1&W=1&H=1").status_code, 404)

    def test_preview_png_free(self):
        r = self.c.get("/api/preview/mailer-box.png?" + mailer_qs())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "image/png")
        self.assertTrue(r.data.startswith(b"\x89PNG"))
        self.assertEqual(r.headers.get("X-ParcelDie-Preview"), "watermarked-low-res")
        self.assertNotIn("attachment", r.headers.get("Content-Disposition", ""))
        # the free PNG shows the structure name and box L×W×H only
        from dieline import exporters as ex
        doc = g.build_dieline("mailer-box", 200, 150, 50, units="mm", mode="inner", board="eflute", bleed=3)
        title = ex.free_png_title(doc)
        self.assertIn("200 × 150 × 50 mm", title)
        for bad in ("t=", "bleed", "1:1", "FLAT"):
            self.assertNotIn(bad, title)
        self.assertFalse(any(a["kind"] == "dim" or a.get("sub") for a in ex.preview_annotations(doc)))

    def test_dim_calculate_api(self):
        r = self.c.post("/api/dim/calculate", json={
            "product": {"L": 11, "W": 9, "H": 7, "unit": "in"}, "weight": {"value": 1, "unit": "lb"},
            "padding_mm": 0, "carrier": "ups_daily", "board_t": 1.5})
        self.assertEqual(r.status_code, 200)
        j = r.get_json()
        self.assertEqual(j["snug"]["billable_weight"], 7)
        self.assertEqual(j["oversize"]["billable_weight"], 11)
        # 2026-12-29 lock: free response lists structure slugs only (links_plain), no L/W/H links
        self.assertIn("mailer-box", j["links_plain"])
        self.assertNotIn("links", j)
        self.assertTrue(j["dims_locked"])
        r = self.c.post("/api/dim/calculate", json={"product": {"L": -1, "W": 9, "H": 7, "unit": "in"},
                                                   "weight": {"value": 1, "unit": "lb"}, "carrier": "ups_daily"})
        self.assertEqual(r.status_code, 400)
        r = self.c.post("/api/dim/calculate", data="notjson", content_type="application/json")
        self.assertEqual(r.status_code, 400)


class PaywallTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def _buy(self, tier, client=None):
        c = client or self.c
        r = c.post("/api/checkout", json={"tier": tier, "sandbox": True})
        self.assertEqual(r.status_code, 200, r.data)
        j = r.get_json()
        self.assertEqual(j["mode"], "sandbox")
        r2 = c.post("/api/checkout/sandbox-complete", json={"order_id": j["order_id"]})
        self.assertEqual(r2.status_code, 200, r2.data)
        return r2.get_json()

    def test_unpaid_exports_blocked(self):
        from dieline import production_spec as _spec
        for slug in g.STRUCTURE_ORDER:
            d0 = g.STRUCTURES[slug]["default"]
            qs = "L=%s&W=%s&H=%s&units=mm&mode=inner&board=%s&bleed=3" % (
                d0["L"], d0["W"], d0["H"], g.STRUCTURES[slug]["board"])
            beta = _spec.gate_for(slug, g.STRUCTURES)["beta"]
            for fmt in ("svg", "pdf", "ai", "dxf"):
                r = self.c.get("/api/export/%s/%s?%s" % (slug, fmt, qs))
                if beta:
                    # Phase 0 sales gate: unverified structures can never be exported
                    self.assertEqual(r.status_code, 403, (slug, fmt))
                    self.assertEqual(r.get_json()["error"], "beta_preview_only")
                else:
                    self.assertEqual(r.status_code, 402, (slug, fmt))
                    self.assertEqual(r.get_json()["error"], "no_pass")
                self.assertNotIn(b"%PDF", r.data)
                self.assertNotIn(b"<svg", r.data)

    def test_forged_and_garbage_tokens_blocked(self):
        for tok in ("pd_forged_token", "", "x" * 200):
            r = self.c.get("/api/export/mailer-box/svg?" + mailer_qs(), headers={"X-Pass-Token": tok})
            self.assertEqual(r.status_code, 402)
            self.assertEqual(r.get_json()["error"], "no_pass")

    def test_bad_format_and_unknown_structure_export(self):
        self.assertEqual(self.c.get("/api/export/mailer-box/zip?" + mailer_qs()).status_code, 400)
        rb = self.c.get("/api/export/mailer-box/zip?" + mailer_qs())
        self.assertIn("ai", rb.get_json()["message"])
        self.assertEqual(self.c.get("/api/export/nope/svg?L=1&W=1&H=1").status_code, 404)
        self.assertEqual(self.c.get("/api/export/mailer-box/svg?L=0&W=1&H=1").status_code, 400)

    def test_ai_export_paid_single_credit(self):
        c = APP.test_client()
        self._buy("single", c)
        # unpaid other client still blocked
        self.assertEqual(APP.test_client().get("/api/export/mailer-box/ai?" + mailer_qs()).status_code, 402)
        r = c.get("/api/export/mailer-box/ai?" + mailer_qs())
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.mimetype, "application/pdf")
        cd = r.headers.get("Content-Disposition", "")
        self.assertIn("attachment", cd)
        self.assertIn(".ai", cd)
        self.assertEqual(r.headers.get("X-ParcelDie-Pass"), "credit_spent")
        self.assertTrue(r.data.startswith(b"%PDF-1."))
        self.assertIn(b"%%EOF", r.data)
        # the .ai download spent the credit for the design; SVG/PDF/DXF stay unlocked
        for fmt in ("svg", "pdf", "dxf"):
            r2 = c.get("/api/export/mailer-box/%s?" % fmt + mailer_qs())
            self.assertEqual(r2.status_code, 200, fmt)
            self.assertEqual(r2.headers.get("X-ParcelDie-Pass"), "already_unlocked")

    def test_checkout_requires_explicit_sandbox_flag(self):
        r = self.c.post("/api/checkout", json={"tier": "single"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.get_json()["error"], "sandbox_flag_required")
        r = self.c.post("/api/checkout", json={"tier": "single", "sandbox": "yes"})
        self.assertEqual(r.status_code, 400)
        r = self.c.post("/api/checkout", json={"tier": "gold", "sandbox": True})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.get_json()["error"], "bad_tier")

    def test_single_pass_full_flow(self):
        c = APP.test_client()
        r = c.post("/api/checkout", json={"tier": "single", "sandbox": True})
        j = r.get_json()
        self.assertIn("DEMO / SANDBOX CHECKOUT", j["notice"])
        self.assertEqual(j["amount_cents"], 500)
        oid = j["order_id"]
        self.assertEqual(c.post("/api/checkout/sandbox-complete", json={"order_id": "ord_nope"}).status_code, 404)
        r2 = c.post("/api/checkout/sandbox-complete", json={"order_id": oid})
        self.assertEqual(r2.status_code, 200)
        sc = r2.headers.get("Set-Cookie", "")
        self.assertIn("pd_pass=", sc)
        self.assertIn("HttpOnly", sc)
        j2 = r2.get_json()
        self.assertEqual(j2["pass"]["credits_remaining"], 1)
        self.assertTrue(j2["pass"]["active"])
        # re-completing the same sandbox order is rejected (no double pass)
        self.assertEqual(c.post("/api/checkout/sandbox-complete", json={"order_id": oid}).status_code, 409)
        # first export spends the single credit
        r3 = c.get("/api/export/mailer-box/svg?" + mailer_qs())
        self.assertEqual(r3.status_code, 200)
        self.assertEqual(r3.headers.get("X-ParcelDie-Pass"), "credit_spent")
        self.assertIn("attachment", r3.headers.get("Content-Disposition", ""))
        self.assertTrue(r3.data.startswith(b"<?xml"))
        self.assertEqual(r3.headers.get("X-ParcelDie-Credits"), "0")
        # other formats for the same design are free
        r4 = c.get("/api/export/mailer-box/pdf?" + mailer_qs())
        self.assertEqual(r4.status_code, 200)
        self.assertEqual(r4.headers.get("X-ParcelDie-Pass"), "already_unlocked")
        self.assertTrue(r4.data.startswith(b"%PDF-"))
        r5 = c.get("/api/export/mailer-box/dxf?" + mailer_qs())
        self.assertEqual(r5.status_code, 200)
        self.assertEqual(r5.headers.get("X-ParcelDie-Pass"), "already_unlocked")
        # AI (Illustrator-compatible PDF) shares the exact same single design credit
        r5b = c.get("/api/export/mailer-box/ai?" + mailer_qs())
        self.assertEqual(r5b.status_code, 200)
        self.assertEqual(r5b.headers.get("X-ParcelDie-Pass"), "already_unlocked")
        self.assertEqual(r5b.mimetype, "application/pdf")
        self.assertIn('.ai"', r5b.headers.get("Content-Disposition", ""))
        self.assertEqual(r5b.headers.get("X-ParcelDie-Format"), "ai-illustrator-compatible-pdf")
        self.assertTrue(r5b.data.startswith(b"%PDF-1."))
        self.assertIn(b"Illustrator-compatible PDF", r5b.data)
        # a different design now needs another credit
        r6 = c.get("/api/export/mailer-box/svg?" + mailer_qs(L=250))
        self.assertEqual(r6.status_code, 402)
        self.assertEqual(r6.get_json()["error"], "no_credits")
        # pass status endpoint
        p = c.get("/api/pass").get_json()["pass"]
        self.assertFalse(p["active"])
        self.assertEqual(p["status"], "used")

    def test_pack5_credits(self):
        c = APP.test_client()
        self._buy("pack5", c)
        p = c.get("/api/pass").get_json()["pass"]
        self.assertEqual(p["credits_remaining"], 5)
        sig_ok = []
        for i in range(5):
            L = 150 + i * 10
            r = c.get("/api/export/mailer-box/svg?" + mailer_qs(L=L))
            self.assertEqual(r.status_code, 200, i)
            self.assertEqual(r.headers.get("X-ParcelDie-Pass"), "credit_spent")
            sig_ok.append(L)
        r = c.get("/api/export/mailer-box/svg?" + mailer_qs(L=400))
        self.assertEqual(r.status_code, 402)
        # re-download of an already purchased design still works
        r = c.get("/api/export/mailer-box/pdf?" + mailer_qs(L=150))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.headers.get("X-ParcelDie-Pass"), "already_unlocked")
        self.assertEqual(c.get("/api/pass").get_json()["pass"]["credits_remaining"], 0)

    def test_day30_unlimited_and_expiry(self):
        c = APP.test_client()
        res = self._buy("day30", c)
        p = c.get("/api/pass").get_json()["pass"]
        self.assertTrue(p["unlimited"])
        self.assertTrue(p["active"])
        exp = datetime.fromisoformat(p["expires_at"].replace("Z", "+00:00"))
        self.assertGreater(exp, datetime.now(timezone.utc) + timedelta(days=29))
        for i in range(8):
            r = c.get("/api/export/tuck-end-carton/pdf?L=%d&W=40&H=120&units=mm&mode=inner&board=fc350&bleed=3" % (60 + i))
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.headers.get("X-ParcelDie-Pass"), "unlimited")
        # force expiry in the DB and confirm the gate closes
        tok = res["pass_token"]
        with A.STORE._conn() as conn:
            conn.execute("UPDATE passes SET expires_at=? WHERE token_hash=?", (
                (datetime.now(timezone.utc) - timedelta(minutes=1)).isoformat().replace("+00:00", "Z"),
                hashlib.sha256(tok.encode()).hexdigest()))
        r = c.get("/api/export/tuck-end-carton/pdf?L=60&W=40&H=120&units=mm&mode=inner&board=fc350&bleed=3")
        self.assertEqual(r.status_code, 402)
        self.assertEqual(r.get_json()["error"], "pass_expired")

    def test_token_header_works_without_cookie(self):
        c1 = APP.test_client()
        res = self._buy("single", c1)
        tok = res["pass_token"]
        c2 = APP.test_client()
        r = c2.get("/api/export/mailer-box/svg?" + mailer_qs(), headers={"X-Pass-Token": tok})
        self.assertEqual(r.status_code, 200)


class WebhookTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()
        self._paddle_secret = A.CFG.paddle_webhook_secret
        self._stripe_secret = A.CFG.stripe_webhook_secret

    def tearDown(self):
        A.CFG.paddle_webhook_secret = self._paddle_secret
        A.CFG.stripe_webhook_secret = self._stripe_secret

    def _paddle_sig(self, secret, body, ts=None):
        ts = str(int(ts or time.time()))
        h1 = hmac.new(secret.encode(), (ts + ":").encode() + body, hashlib.sha256).hexdigest()
        return "ts=%s;h1=%s" % (ts, h1)

    def test_paddle_webhook_issues_pass(self):
        A.CFG.paddle_webhook_secret = "test_paddle_secret"
        order = A.STORE.create_order("single", "paddle")
        body = json.dumps({"event_type": "transaction.completed",
                           "data": {"id": "txn_test_1", "custom_data": {"order_id": order["id"]}}}).encode()
        # bad signature
        r = self.c.post("/webhooks/paddle", data=body, headers={"Paddle-Signature": "ts=1;h1=deadbeef",
                                                                 "Content-Type": "application/json"})
        self.assertEqual(r.status_code, 400)
        self.assertEqual(A.STORE.get_order(order["id"])["status"], "pending")
        # stale timestamp
        r = self.c.post("/webhooks/paddle", data=body, headers={"Paddle-Signature": self._paddle_sig("test_paddle_secret", body, time.time() - 9999)})
        self.assertEqual(r.status_code, 400)
        # valid
        r = self.c.post("/webhooks/paddle", data=body, headers={"Paddle-Signature": self._paddle_sig("test_paddle_secret", body)})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(A.STORE.get_order(order["id"])["status"], "paid")
        with A.STORE._conn() as conn:
            row = conn.execute("SELECT * FROM passes WHERE order_id=?", (order["id"],)).fetchone()
        self.assertIsNotNone(row)
        self.assertEqual(row["credits"], 1)
        # duplicate webhook is idempotent (still one pass)
        r = self.c.post("/webhooks/paddle", data=body, headers={"Paddle-Signature": self._paddle_sig("test_paddle_secret", body)})
        self.assertEqual(r.status_code, 200)
        with A.STORE._conn() as conn:
            rows = conn.execute("SELECT * FROM passes WHERE order_id=?", (order["id"],)).fetchall()
        self.assertEqual(len(rows), 1)

    def test_paddle_webhook_not_configured(self):
        A.CFG.paddle_webhook_secret = ""
        r = self.c.post("/webhooks/paddle", data=b"{}", headers={"Paddle-Signature": "ts=1;h1=x"})
        self.assertEqual(r.status_code, 503)

    def test_stripe_webhook_issues_pass(self):
        A.CFG.stripe_webhook_secret = "whsec_test"
        order = A.STORE.create_order("pack5", "stripe")
        body = json.dumps({"type": "checkout.session.completed",
                           "data": {"object": {"id": "cs_test_1", "client_reference_id": order["id"]}}}).encode()
        ts = str(int(time.time()))
        sig = hmac.new(b"whsec_test", ts.encode() + b"." + body, hashlib.sha256).hexdigest()
        r = self.c.post("/webhooks/stripe", data=body, headers={"Stripe-Signature": "t=%s,v1=%s" % (ts, sig)})
        self.assertEqual(r.status_code, 200)
        self.assertEqual(A.STORE.get_order(order["id"])["status"], "paid")
        with A.STORE._conn() as conn:
            row = conn.execute("SELECT * FROM passes WHERE order_id=?", (order["id"],)).fetchone()
        self.assertEqual(row["credits"], 5)
        # invalid signature
        r = self.c.post("/webhooks/stripe", data=body, headers={"Stripe-Signature": "t=%s,v1=%s" % (ts, "0" * 64)})
        self.assertEqual(r.status_code, 400)


if __name__ == "__main__":
    unittest.main()
