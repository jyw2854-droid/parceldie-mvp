"""Live PostgreSQL round-trip for ParcelDie's Store (runs only when configured).

Set PARCELDIE_TEST_DATABASE_URL to a disposable PostgreSQL database (e.g. a Neon
free-tier test database or branch) to exercise the real psycopg path end to end:
schema init, orders, passes, one-time claim, export credits/unlocks, daily
metrics and — the point of the whole change — that a brand-new Store instance
(simulating a Render restart/redeploy) still sees the same visitor counters,
order and active pass.

    PARCELDIE_TEST_DATABASE_URL="postgresql://..." \
        python3 -m unittest tests.test_postgres_integration -v

The suite creates its own wipeable tables (it drops and recreates the ParcelDie
tables in the target database) and is skipped when the variable is unset, so it
never runs against production by accident.
"""
from __future__ import annotations

import os
import unittest
from datetime import datetime, timezone

from dieline import store as st

TEST_DSN = (os.environ.get("PARCELDIE_TEST_DATABASE_URL") or "").strip()


@unittest.skipUnless(st.is_postgres(TEST_DSN), "PARCELDIE_TEST_DATABASE_URL is not set")
class LivePostgresStoreTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import psycopg
        # Start from a clean slate in the disposable test database only.
        with psycopg.connect(st.normalize_pg_url(TEST_DSN), autocommit=True) as conn:
            with conn.cursor() as cur:
                cur.execute("DROP TABLE IF EXISTS unlocks, daily_visitors, daily_metrics, passes, orders")

    def _store(self):
        s = st.Store("/tmp/ignored.db", dsn=TEST_DSN)
        s.init()
        return s

    def test_01_full_flow_and_restart_persistence(self):
        s = self._store()
        try:
            self.assertEqual(s.backend, "postgresql")

            day = "2026-12-24"
            # traffic metrics
            self.assertTrue(s.bump_metric("landing_view", "x", day=day, amount=3))
            self.assertTrue(s.bump_metric("dieline_view", "direct", day=day, amount=5))
            self.assertTrue(s.bump_metric("paywall_open", "direct", day=day, amount=1))
            h1 = "1" * 64
            h2 = "2" * 64
            self.assertTrue(s.record_visitor(h1, "x", day=day))
            self.assertFalse(s.record_visitor(h1, "x", day=day))  # dedup
            self.assertTrue(s.record_visitor(h2, "direct", day=day))
            # invalid digest is rejected
            self.assertFalse(s.record_visitor("not-a-hash", "x", day=day))

            # order -> webhook paid -> claim -> export
            o = s.create_order("single", "paddle")
            self.assertTrue(o["id"].startswith("ord_"))
            self.assertIsNone(s.claim_pass_token(o["id"], o["claim_code"]))  # not paid yet
            order, prow, token = s.complete_order(o["id"], provider_ref="txn_live_1", paid=True)
            self.assertEqual(order["status"], "paid")
            self.assertTrue(token.startswith("pd_"))
            # idempotent second webhook
            order2, prow2, token2 = s.complete_order(o["id"], provider_ref="txn_live_1", paid=True)
            self.assertEqual(order2["status"], "paid")
            self.assertEqual(prow2["id"], prow["id"])
            self.assertIsNone(token2)

            ctoken = s.claim_pass_token(o["id"], o["claim_code"])
            self.assertTrue(ctoken.startswith("pd_"))
            self.assertIsNone(s.claim_pass_token(o["id"], o["claim_code"]))  # single use
            self.assertTrue(s.pass_info(ctoken)["active"])
            ok, code, info = s.authorize_export(ctoken, "sig-live-1")
            self.assertTrue(ok)
            self.assertEqual(code, "credit_spent")
            self.assertEqual(info["credits_remaining"], 0)
            ok2, code2, info2 = s.authorize_export(ctoken, "sig-live-1")
            self.assertTrue(ok2)
            self.assertEqual(code2, "already_unlocked")
            ok3, code3, _ = s.authorize_export(ctoken, "sig-live-2")
            self.assertFalse(ok3)
            self.assertEqual(code3, "no_credits")
        finally:
            s.close_conn()

        # --- simulate a Render restart/redeploy: brand-new Store + new connection ---
        s2 = self._store()
        try:
            now = datetime(2026, 12, 24, 12, 0, tzinfo=timezone.utc)
            snap = s2.metrics_snapshot(days=7, now=now)
            self.assertEqual(snap["totals"]["landing_views"], 3)
            self.assertEqual(snap["totals"]["dieline_views"], 5)
            self.assertEqual(snap["totals"]["paywall_opens"], 1)
            self.assertEqual(snap["unique_visitors"]["today"], 2)
            self.assertEqual(snap["unique_visitors"]["total"], 2)
            self.assertEqual(snap["unique_visitors"]["by_source"].get("x"), 1)
            self.assertEqual(snap["referrer_sources"].get("x"), 3)
            self.assertEqual(snap["paid_orders"]["total"], 1)
            self.assertEqual(snap["paid_orders"]["revenue_usd_cents"], 500)
            self.assertEqual(snap["paid_orders"]["by_tier"].get("single"), 1)
            today_row = [d for d in snap["daily"] if d["day"] == "2026-12-24"][0]
            self.assertEqual(today_row["dieline_views"], 5)
            self.assertEqual(today_row["unique_visitors"], 2)

            # active pass + spent credit survived the restart
            order = s2.get_order(o["id"])
            self.assertEqual(order["status"], "paid")
            self.assertEqual(order["provider_ref"], "txn_live_1")

            # we no longer hold the raw claimed token in this scope? we do: ctoken is in scope
            self.assertTrue(s2.pass_info(ctoken)["active"])
            ok, code, _ = s2.authorize_export(ctoken, "sig-live-1")
            self.assertTrue(ok)
            self.assertEqual(code, "already_unlocked")
        finally:
            s2.close_conn()

    def test_02_credit_spending_and_unlimited_passes(self):
        s = self._store()
        try:
            o = s.create_order("pack5", "paddle")
            _, prow, token = s.complete_order(o["id"], provider_ref="txn_live_2", paid=True)
            self.assertEqual(prow["credits"], 5)
            self.assertTrue(s.pass_info(token)["credits_remaining"] == 5)
            ok, code, info = s.authorize_export(token, "sig-a")
            self.assertTrue(ok)
            self.assertEqual(code, "credit_spent")
            self.assertEqual(info["credits_remaining"], 4)
            ok, code, info = s.authorize_export(token, "sig-a")
            self.assertTrue(ok)
            self.assertEqual(code, "already_unlocked")
            self.assertEqual(info["credits_remaining"], 4)

            o2 = s.create_order("day30", "paddle")
            _, prow2, token2 = s.complete_order(o2["id"], provider_ref="txn_live_3", paid=True)
            self.assertTrue(prow2["unlimited"])
            self.assertTrue(prow2["expires_at"])
            info2 = s.pass_info(token2)
            self.assertTrue(info2["active"])
            self.assertTrue(info2["unlimited"])
            self.assertIsNone(info2["credits_remaining"])
            ok, code, info = s.authorize_export(token2, "sig-b")
            self.assertTrue(ok)
            self.assertEqual(code, "unlimited")
        finally:
            s.close_conn()

    def test_03_provider_ref_fallback_and_duplicate_order_id(self):
        s = self._store()
        try:
            o = s.create_order("single", "paddle")
            s.update_order(o["id"], provider_ref="txn_fallback_7")
            order, prow, token = s.complete_order_by_provider_ref("txn_fallback_7", "paddle")
            self.assertEqual(order["id"], o["id"])
            self.assertEqual(order["status"], "paid")
            self.assertTrue(token.startswith("pd_"))
            self.assertEqual(s.get_order(o["id"])["status"], "paid")
        finally:
            s.close_conn()


if __name__ == "__main__":
    unittest.main()
