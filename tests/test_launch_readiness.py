"""Launch-readiness guards: support email, SITE_URL/SEO, anonymous metrics, Paddle wiring."""
import hashlib
import hmac
import json
import os
import sys
import tempfile
import time
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-launch-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "test.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
os.environ["PARCELDIE_SUPPORT_EMAIL"] = "support@parceldie.com"
for _k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET",
           "PADDLE_CLIENT_TOKEN", "PADDLE_PRICE_SINGLE", "PADDLE_PRICE_PACK5", "PADDLE_PRICE_DAY30",
           "STRIPE_PRICE_SINGLE", "STRIPE_PRICE_PACK5", "STRIPE_PRICE_DAY30", "PARCELDIE_ADMIN_TOKEN",
           "PARCELDIE_SITE_URL"):
    os.environ.pop(_k, None)

import app as A  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402
from dieline import geometry as g  # noqa: E402
from dieline import payments as pay  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

CHROME_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
             "Chrome/131.0.0.0 Safari/537.36")
FIREFOX_UA = "Mozilla/5.0 (X11; Linux x86_64; rv:133.0) Gecko/20100101 Firefox/133.0"
BOT_UA = "Googlebot/2.1 (+http://www.google.com/bot.html)"
SITE = "https://parceldie.com"
SUPPORT = "support@parceldie.com"
DEFAULT_SUPPORT = "support@parceldie.com"


class SupportEmailTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_default_support_email_used_when_unset(self):
        self.assertEqual(A._resolve_support_email({}), DEFAULT_SUPPORT)
        self.assertEqual(A._resolve_support_email({"PARCELDIE_SUPPORT_EMAIL": "  "}), DEFAULT_SUPPORT)
        self.assertEqual(A._resolve_support_email({"PARCELDIE_SUPPORT_EMAIL": "help@parceldie.com"}),
                         "help@parceldie.com")
        self.assertEqual(A.SUPPORT_EMAIL, SUPPORT)
        self.assertEqual(A.DEFAULT_SUPPORT_EMAIL, DEFAULT_SUPPORT)

    def test_support_email_on_pricing_terms_privacy_and_paywall(self):
        for path in ("/pricing", "/terms", "/privacy"):
            html = self.c.get(path).data.decode()
            self.assertIn("mailto:%s" % SUPPORT, html, path)
            self.assertNotIn("support@example.com", html, path)
        # The paywall modal lives in base.html and is rendered on every page.
        for path in ("/", "/dieline/mailer-box", "/pricing"):
            html = self.c.get(path).data.decode()
            self.assertIn('id="payDialog"', html, path)
            self.assertIn("mailto:%s" % SUPPORT, html, path)
            self.assertNotIn("support@example.com", html, path)

    def test_no_placeholder_support_email_in_shipped_files(self):
        files = ["app.py", ".env.example", "render.yaml"]
        for sub in ("templates", "dieline", "static/js"):
            base = os.path.join(ROOT, sub)
            for root, _dirs, names in os.walk(base):
                for n in names:
                    if n.endswith((".py", ".html", ".js")):
                        files.append(os.path.relpath(os.path.join(root, n), ROOT))
        for rel in files:
            with open(os.path.join(ROOT, rel), encoding="utf-8") as f:
                text = f.read()
            self.assertNotIn("support@example.com", text, rel)
            self.assertNotIn("your-domain.example", text, rel)
            self.assertNotIn("patandmat2854@gmail.com", text, rel)


class SeoTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_default_site_url(self):
        self.assertEqual(A._resolve_site_url({}), SITE)
        self.assertEqual(A._resolve_site_url({"PARCELDIE_SITE_URL": ""}), SITE)
        self.assertEqual(A._resolve_site_url({"PARCELDIE_SITE_URL": "https://www.parceldie.com/"}),
                         "https://www.parceldie.com")
        self.assertEqual(A.SITE_URL, SITE)

    def _assert_canonical(self, path, expected_path, html):
        self.assertIn('<link rel="canonical" href="%s%s">' % (SITE, expected_path), html, path)
        self.assertIn('<meta property="og:url" content="%s%s">' % (SITE, expected_path), html, path)

    def test_canonical_and_og_url_on_every_page_type(self):
        slug = g.STRUCTURE_ORDER[0]
        L, W, H = g.STRUCTURES[slug]["presets"][0]
        pslug = cp.PRESETS[0]["slug"]
        cases = [
            ("/", "/"),
            ("/dim-weight-calculator", "/dim-weight-calculator"),
            ("/sheet-calculator", "/sheet-calculator"),
            ("/dielines", "/dielines"),
            ("/dielines?view=templates&category=gift", "/dielines"),
            ("/pricing", "/pricing"),
            ("/terms", "/terms"),
            ("/privacy", "/privacy"),
            ("/dieline/%s" % slug, "/dieline/%s" % slug),
            ("/dieline/%s?L=123&W=99&H=40" % slug, "/dieline/%s" % slug),
            ("/dieline/%s/%sx%sx%smm" % (slug, L, W, H), "/dieline/%s/%sx%sx%smm" % (slug, L, W, H)),
            ("/template/%s" % pslug, "/template/%s" % pslug),
        ]
        for path, expected in cases:
            r = self.c.get(path)
            self.assertEqual(r.status_code, 200, path)
            self._assert_canonical(path, expected, r.data.decode())

    def test_robots_and_sitemap_use_site_url(self):
        rb = self.c.get("/robots.txt").data.decode()
        self.assertIn("Sitemap: %s/sitemap.xml" % SITE, rb)
        xml = self.c.get("/sitemap.xml").data.decode()
        self.assertTrue(xml.startswith('<?xml'))
        locs = [line.split("<loc>")[1].split("</loc>")[0] for line in xml.splitlines() if "<loc>" in line]
        self.assertTrue(locs)
        self.assertTrue(all(loc.startswith(SITE + "/") for loc in locs))
        self.assertEqual(len(set(locs)), len(locs))
        loc_set = set(locs)
        import app as _A
        for slug in _A.VISIBLE_SLUGS:
            self.assertIn("%s/dieline/%s" % (SITE, slug), loc_set)
        for p in _A.VISIBLE_PRESETS:
            self.assertIn("%s/template/%s" % (SITE, p["slug"]), loc_set)
        for path in ("/dim-weight-calculator", "/sheet-calculator", "/pricing", "/terms", "/privacy"):
            self.assertIn(SITE + path, loc_set)
        self.assertEqual(sum(1 for l in locs if "/template/" in l), len(_A.VISIBLE_PRESETS))
        self.assertEqual(sum(1 for l in locs if l.count("/dieline/") == 1 and l.rsplit("/", 1)[1] in g.STRUCTURES),
                         len(_A.VISIBLE_SLUGS))
        for slug in ("cake-carrier-tall", "heart-box", "vinyl-lp-mailer"):
            self.assertNotIn("%s/dieline/%s" % (SITE, slug), loc_set)
        # 2026-12-27 reopen batch 1: the 8 reworked Beta structures are now in the sitemap
        for slug in ("gable-box", "two-piece-box", "sleeve-box", "drawer-box", "display-tray",
                     "bottle-carrier-4", "burger-clamshell", "cupcake-carrier-4"):
            self.assertIn("%s/dieline/%s" % (SITE, slug), loc_set)


class MetricsTests(unittest.TestCase):
    TOKEN = "test-parceldie-admin-token"

    def setUp(self):
        self.c = APP.test_client()
        self._old_token = os.environ.get("PARCELDIE_ADMIN_TOKEN")
        os.environ["PARCELDIE_ADMIN_TOKEN"] = self.TOKEN

    def tearDown(self):
        if self._old_token is None:
            os.environ.pop("PARCELDIE_ADMIN_TOKEN", None)
        else:
            os.environ["PARCELDIE_ADMIN_TOKEN"] = self._old_token

    def _snap(self, token=TOKEN):
        r = self.c.get("/api/admin/metrics", headers={"X-Admin-Token": token})
        self.assertEqual(r.status_code, 200, r.data)
        return r.get_json()

    def test_admin_metrics_fail_closed_and_token_required(self):
        os.environ.pop("PARCELDIE_ADMIN_TOKEN", None)
        self.assertEqual(self.c.get("/api/admin/metrics").status_code, 503)
        os.environ["PARCELDIE_ADMIN_TOKEN"] = self.TOKEN
        self.assertEqual(self.c.get("/api/admin/metrics").status_code, 401)
        self.assertEqual(self.c.get("/api/admin/metrics", headers={"X-Admin-Token": "nope"}).status_code, 401)
        self.assertEqual(self.c.get("/api/admin/metrics",
                                    headers={"Authorization": "Bearer %s" % self.TOKEN}).status_code, 200)
        self.assertEqual(self.c.get("/api/admin/metrics", headers={"X-Admin-Token": self.TOKEN}).status_code, 200)

    def test_admin_metrics_shape(self):
        j = self._snap()
        self.assertTrue(j["ok"])
        for key in ("today", "generated_at", "days", "totals", "today_counts", "unique_visitors",
                    "referrer_sources", "dieline_sources", "paid_orders", "daily", "note"):
            self.assertIn(key, j)
        for field in ("landing_views", "dieline_views", "paywall_opens", "checkout_starts", "paid_exports"):
            self.assertIn(field, j["totals"])
            self.assertIn(field, j["today_counts"])
        for field in ("landing_views", "unique_visitors", "dieline_views", "paywall_opens",
                      "checkout_starts", "paid_exports"):
            self.assertIn(field, j["daily"][-1])
        for key in ("today", "total", "by_source"):
            self.assertIn(key, j["unique_visitors"])
        for key in ("total", "in_window", "by_tier", "revenue_usd_cents"):
            self.assertIn(key, j["paid_orders"])
        self.assertEqual(len(j["daily"]), j["days"])
        self.assertEqual(self.c.get("/api/admin/metrics?days=3",
                                    headers={"X-Admin-Token": self.TOKEN}).get_json()["days"], 3)
        self.assertNotIn(self.TOKEN, json.dumps(j))

    def test_landing_views_unique_visitors_referrers_and_dielines(self):
        before = self._snap()
        self.c.get("/", headers={"User-Agent": CHROME_UA, "Referer": "https://www.producthunt.com/posts/parceldie"})
        self.c.get("/", headers={"User-Agent": CHROME_UA, "Referer": "https://www.producthunt.com/posts/parceldie"})
        self.c.get("/", headers={"User-Agent": FIREFOX_UA})
        self.c.get("/", headers={"User-Agent": BOT_UA, "Referer": "https://www.reddit.com/r/parceldie"})
        self.c.get("/dieline/mailer-box", headers={"User-Agent": CHROME_UA,
                                                   "Referer": "https://www.producthunt.com/posts/parceldie"})
        self.c.get("/template/%s" % cp.PRESETS[0]["slug"], headers={"User-Agent": CHROME_UA})
        after = self._snap()

        self.assertEqual(after["totals"]["landing_views"] - before["totals"]["landing_views"], 3)
        self.assertEqual(after["today_counts"]["landing_views"] - before["today_counts"]["landing_views"], 3)
        # Chrome+IP digest counted once per UTC day, Firefox family adds one more visitor.
        self.assertEqual(after["unique_visitors"]["total"] - before["unique_visitors"]["total"], 2)
        self.assertEqual(after["unique_visitors"]["today"] - before["unique_visitors"]["today"], 2)
        self.assertGreaterEqual(after["referrer_sources"].get("producthunt", 0)
                                - before["referrer_sources"].get("producthunt", 0), 2)
        self.assertEqual(after["referrer_sources"].get("reddit", 0), before["referrer_sources"].get("reddit", 0))
        self.assertEqual(after["totals"]["dieline_views"] - before["totals"]["dieline_views"], 2)
        self.assertGreaterEqual(after["dieline_sources"].get("producthunt", 0)
                                - before["dieline_sources"].get("producthunt", 0), 1)
        self.assertGreaterEqual(after["unique_visitors"]["by_source"].get("producthunt", 0)
                                - before["unique_visitors"]["by_source"].get("producthunt", 0), 1)

    def test_paywall_open_event_allowlist(self):
        before = self._snap()
        r = self.c.post("/api/metrics/event", json={"event": "paywall_open"},
                        headers={"User-Agent": CHROME_UA, "Referer": "https://www.reddit.com/r/smallbusiness"})
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.get_json()["counted"])
        r = self.c.post("/api/metrics/event", json={"event": "paywall_open"}, headers={"User-Agent": BOT_UA})
        self.assertFalse(r.get_json()["counted"])
        self.assertEqual(self.c.post("/api/metrics/event", json={"event": "evil"}, headers={"User-Agent": CHROME_UA}).status_code, 400)
        self.assertEqual(self.c.post("/api/metrics/event", data="not json", headers={"User-Agent": CHROME_UA}).status_code, 400)
        after = self._snap()
        self.assertEqual(after["totals"]["paywall_opens"] - before["totals"]["paywall_opens"], 1)

    def test_checkout_starts_and_paid_exports(self):
        before = self._snap()
        c = APP.test_client()
        r = c.post("/api/checkout", json={"tier": "single", "sandbox": True})
        self.assertEqual(r.status_code, 200)
        oid = r.get_json()["order_id"]
        mid = self._snap()
        self.assertEqual(mid["totals"]["checkout_starts"] - before["totals"]["checkout_starts"], 1)
        self.assertEqual(mid["totals"]["paid_exports"], before["totals"]["paid_exports"])
        # unpaid export stays gated and is not a paid export
        c2 = APP.test_client()
        self.assertEqual(c2.get("/api/export/mailer-box/svg?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3").status_code, 402)
        self.assertEqual(self._snap()["totals"]["paid_exports"], before["totals"]["paid_exports"])
        self.assertEqual(c.post("/api/checkout/sandbox-complete", json={"order_id": oid}).status_code, 200)
        r = c.get("/api/export/mailer-box/svg?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3")
        self.assertEqual(r.status_code, 200)
        after = self._snap()
        self.assertEqual(after["totals"]["paid_exports"] - before["totals"]["paid_exports"], 1)


class PaddleReadinessTests(unittest.TestCase):
    LIVE_ENV = {
        "PARCELDIE_DEMO_CHECKOUT": "0",
        "PADDLE_API_KEY": "pdl_live_apikey_test",
        "PADDLE_ENVIRONMENT": "live",
        "PADDLE_CLIENT_TOKEN": "live_client_token_test",
        "PADDLE_PRICE_SINGLE": "pri_single_test",
        "PADDLE_PRICE_PACK5": "pri_pack5_test",
        "PADDLE_PRICE_DAY30": "pri_day30_test",
        "PADDLE_WEBHOOK_SECRET": "pdl_ntfset_test",
    }

    def test_complete_env_goes_live_with_client_token_and_environment(self):
        cfg = pay.PaymentConfig(dict(self.LIVE_ENV))
        self.assertEqual(cfg.provider, "paddle")
        pub = cfg.public_config()
        self.assertEqual(pub["provider"], "paddle")
        self.assertEqual(pub["paddle_client_token"], "live_client_token_test")
        self.assertEqual(pub["paddle_environment"], "live")
        self.assertFalse(pub["demo"])
        self.assertIn("Paddle Billing (live)", pub["mode_label"])
        st = cfg.paddle_status()
        self.assertTrue(st["api_key"] and st["client_token"] and st["webhook_secret"])
        self.assertEqual(st["prices"], {"single": True, "pack5": True, "day30": True})
        self.assertNotIn("pdl_live_apikey_test", json.dumps(st))
        self.assertNotIn("pdl_ntfset_test", json.dumps(pub))

    def test_incomplete_env_fails_closed(self):
        for missing in ("PADDLE_API_KEY", "PADDLE_PRICE_SINGLE", "PADDLE_PRICE_PACK5", "PADDLE_PRICE_DAY30",
                        "PADDLE_WEBHOOK_SECRET"):
            env = dict(self.LIVE_ENV)
            env.pop(missing)
            cfg = pay.PaymentConfig(env)
            self.assertIsNone(cfg.provider, missing)
            with self.assertRaises(pay.CheckoutError) as ctx:
                pay.start_checkout(cfg, A.STORE, "single", "https://parceldie.com", True)
            self.assertEqual(ctx.exception.code, "payments_not_configured", missing)
            self.assertEqual(ctx.exception.status, 503, missing)
        # demo flag left at default keeps the labelled sandbox mode
        env = dict(self.LIVE_ENV)
        env.pop("PADDLE_WEBHOOK_SECRET")
        env["PARCELDIE_DEMO_CHECKOUT"] = "1"
        self.assertTrue(pay.PaymentConfig(env).public_config()["demo"])

    def test_sandbox_environment_and_token_hidden_without_paddle(self):
        cfg = pay.PaymentConfig({"PADDLE_ENVIRONMENT": "sandbox"})
        self.assertIsNone(cfg.provider)
        pub = cfg.public_config()
        self.assertEqual(pub["paddle_client_token"], "")
        self.assertEqual(pub["paddle_environment"], "")
        self.assertTrue(pub["demo"])
        self.assertEqual(pay.PaymentConfig({"PADDLE_ENVIRONMENT": "production"}).paddle_env, "live")

    def test_paddle_webhook_alias_and_one_time_claim(self):
        c = APP.test_client()
        order = A.STORE.create_order("single", "paddle")
        claim = order["claim_code"]
        self.assertTrue(claim.startswith("clm_"))
        stored_hash = A.STORE.get_order(order["id"])["claim_hash"]
        self.assertEqual(len(stored_hash), 64)
        self.assertNotEqual(stored_hash, claim)
        self.assertNotIn("claim_code", A.STORE.get_order(order["id"]))
        # before the webhook: claim answers ready=false so the page can keep polling
        r = c.post("/api/checkout/claim", json={"order_id": order["id"], "claim_code": claim})
        self.assertEqual(r.status_code, 200)
        self.assertFalse(r.get_json()["ready"])
        # wrong code never works
        self.assertEqual(c.post("/api/checkout/claim",
                                json={"order_id": order["id"], "claim_code": "clm_wrong"}).status_code, 403)
        # signed webhook on the /api alias completes the order
        prev_secret = A.CFG.paddle_webhook_secret
        A.CFG.paddle_webhook_secret = "test_paddle_secret"
        try:
            body = json.dumps({"event_type": "transaction.completed",
                               "data": {"id": "txn_claim_1", "status": "completed",
                                        "custom_data": {"order_id": order["id"]}}}).encode()
            ts = str(int(time.time()))
            sig = hmac.new(b"test_paddle_secret", (ts + ":").encode() + body, hashlib.sha256).hexdigest()
            r = c.post("/api/webhooks/paddle", data=body,
                       headers={"Paddle-Signature": "ts=%s;h1=%s" % (ts, sig), "Content-Type": "application/json"})
            self.assertEqual(r.status_code, 200)
        finally:
            A.CFG.paddle_webhook_secret = prev_secret
        self.assertEqual(A.STORE.get_order(order["id"])["status"], "paid")
        # claim delivers the pass cookie once
        r = c.post("/api/checkout/claim", json={"order_id": order["id"], "claim_code": claim})
        self.assertEqual(r.status_code, 200, r.data)
        j = r.get_json()
        self.assertTrue(j["ready"])
        self.assertTrue(j["pass_token"].startswith("pd_"))
        self.assertEqual(j["pass"]["credits_remaining"], 1)
        self.assertIn("pd_pass=", r.headers.get("Set-Cookie", ""))
        # the delivered cookie unlocks a clean export
        r = c.get("/api/export/mailer-box/svg?L=200&W=150&H=50&units=mm&mode=inner&board=eflute&bleed=3")
        self.assertEqual(r.status_code, 200)
        # a second claim with the same code is refused (single use)
        r2 = APP.test_client().post("/api/checkout/claim", json={"order_id": order["id"], "claim_code": claim})
        self.assertIn(r2.status_code, (403, 409))
        self.assertNotIn("pass_token", r2.get_json())

    def test_paddle_webhook_falls_back_to_stored_transaction_ref(self):
        c = APP.test_client()
        order = A.STORE.create_order("pack5", "paddle")
        A.STORE.update_order(order["id"], provider_ref="txn_ref_only_1")
        prev_secret = A.CFG.paddle_webhook_secret
        A.CFG.paddle_webhook_secret = "test_paddle_secret"
        try:
            body = json.dumps({"event_type": "transaction.paid", "data": {"id": "txn_ref_only_1"}}).encode()
            ts = str(int(time.time()))
            sig = hmac.new(b"test_paddle_secret", (ts + ":").encode() + body, hashlib.sha256).hexdigest()
            r = c.post("/webhooks/paddle", data=body, headers={"Paddle-Signature": "ts=%s;h1=%s" % (ts, sig)})
            self.assertEqual(r.status_code, 200)
        finally:
            A.CFG.paddle_webhook_secret = prev_secret
        self.assertEqual(A.STORE.get_order(order["id"])["status"], "paid")
        with A.STORE._conn() as conn:
            row = conn.execute("SELECT credits FROM passes WHERE order_id=?", (order["id"],)).fetchone()
        self.assertEqual(row["credits"], 5)

    def test_paddle_ui_wiring_when_configured(self):
        prev_cfg = A.CFG
        A.CFG = pay.PaymentConfig(dict(self.LIVE_ENV))
        try:
            c = APP.test_client()
            r = c.get("/pricing")
            html = r.data.decode()
            self.assertIn("https://cdn.paddle.com/paddle/v2/paddle.js", html)
            self.assertIn("live_client_token_test", html)
            self.assertIn('"paddle_environment": "live"', html)
            self.assertNotIn('<div class="demo-banner"', html)
            self.assertNotIn("is-demo", html)
            self.assertIn("Payment processed securely", html)
            self.assertNotIn("Paddle Billing", html)
            self.assertIn("Instant download · Production template · 14-day file guarantee", html)
            self.assertIn("Buy for $5", html)
            self.assertNotIn("Payment keys are not connected", c.get("/").data.decode())
            csp = r.headers.get("Content-Security-Policy", "")
            self.assertIn("script-src 'self' 'unsafe-inline' https://cdn.paddle.com", csp)
            self.assertIn("frame-src https://*.paddle.com", csp)
            self.assertIn("connect-src 'self' https://*.paddle.com", csp)
            j = c.get("/api/pricing").get_json()
            self.assertEqual(j["payment"]["provider"], "paddle")
            self.assertEqual(j["payment"]["paddle_client_token"], "live_client_token_test")
            h = c.get("/api/health").get_json()
            self.assertEqual(h["payment_provider"], "paddle")
            self.assertFalse(h["demo_mode"])
            self.assertTrue(h["paddle"]["webhook_secret"])
        finally:
            A.CFG = prev_cfg

    def test_js_and_route_wiring(self):
        with open(os.path.join(ROOT, "static/js/main.js"), encoding="utf-8") as f:
            js = f.read()
        for needle in ("/api/checkout/claim", "P.Initialize", "Environment.set('sandbox')",
                       "Checkout.open", "paywall_open", "/api/metrics/event",
                       "try { ensurePaddle(); }"):
            self.assertIn(needle, js)
        with open(os.path.join(ROOT, "templates", "base.html"), encoding="utf-8") as f:
            base = f.read()
        self.assertIn('property="og:url"', base)
        self.assertIn("cdn.paddle.com", base)
        with open(os.path.join(ROOT, "templates", "thanks.html"), encoding="utf-8") as f:
            thanks = f.read()
        self.assertIn("pd_claim_", thanks)
        # /thanks is the Paddle checkout payment link page (…?_ptxn=txn_…): Paddle.js must be
        # initialised on load (main.js) so the overlay auto-opens, and the claim poll must keep
        # checking while the customer is paying.
        self.assertIn("poll(12)", thanks)
        rules = {r.rule for r in APP.url_map.iter_rules()}
        for rule in ("/api/admin/metrics", "/api/metrics/event", "/api/checkout/claim",
                     "/webhooks/paddle", "/api/webhooks/paddle", "/robots.txt", "/sitemap.xml"):
            self.assertIn(rule, rules)


if __name__ == "__main__":
    unittest.main()
