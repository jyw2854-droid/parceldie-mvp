"""PostgreSQL (DATABASE_URL) persistence tests for ParcelDie's Store.

The production app runs on Render's free plan; its local disk is wiped on every
restart/redeploy. When `DATABASE_URL` points at PostgreSQL (Neon free tier), the
same Store API runs on PostgreSQL instead of SQLite. These tests verify that
code path without needing a PostgreSQL server:

  · postgres:// / postgresql:// URL normalisation, backend detection, SQLite fallback
  · SQL translation: ? → %s (quote-aware), % escaping, INSERT OR IGNORE →
    ON CONFLICT DO NOTHING, INSERT INTO passes ... RETURNING id
  · PG_SCHEMA (SERIAL PRIMARY KEY, 5 tables + 1 index) and psycopg client-side
    placeholder binding of every statement the Store executes
  · every translated statement + the whole PG_SCHEMA parses with the real
    PostgreSQL grammar through pglast when available
  · PGConnection wrapper: lastrowid via RETURNING id, rowcount for
    ON CONFLICT DO NOTHING, dict rows, executescript, with-block commit/rollback,
    stale-connection detection and one-shot reconnect
  · Store on the PostgreSQL backend: per-thread connection reuse, close_conn(),
    init() migration, and the full order→pass→claim→export→metrics flow against a
    fake psycopg driver

A live round-trip against a real PostgreSQL server (e.g. a Neon test database)
is in test_postgres_integration.py and runs when PARCELDIE_TEST_DATABASE_URL is set.

Run from products/dieline-mvp:
    python3 -m unittest tests.test_postgres_support -v
"""
from __future__ import annotations

import hashlib
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

os.environ.pop("DATABASE_URL", None)
os.environ["PARCELDIE_DB"] = os.path.join(tempfile.mkdtemp(prefix="parceldie-pgtest-"), "test.db")

from dieline import store as st  # noqa: E402

try:  # optional: real PostgreSQL parser (Postgres grammar)
    import pglast
except Exception:  # pragma: no cover
    pglast = None

HAVE_PGLAST = pglast is not None


def _to_server_placeholders(sql: str) -> str:
    """Convert psycopg ``%s`` / ``%%`` into PostgreSQL ``$n`` / ``%`` for pglast."""
    out: list[str] = []
    n = 0
    quote: str | None = None
    i = 0
    while i < len(sql):
        ch = sql[i]
        if quote:
            out.append(ch)
            if ch == quote:
                if i + 1 < len(sql) and sql[i + 1] == quote:
                    out.append(sql[i + 1])
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            out.append(ch)
            i += 1
            continue
        if ch == "%" and i + 1 < len(sql):
            nxt = sql[i + 1]
            if nxt == "s":
                n += 1
                out.append(f"${n}")
                i += 2
                continue
            if nxt == "%":
                out.append("%")
                i += 2
                continue
        out.append(ch)
        i += 1
    return "".join(out)


# Every SQL statement the Store executes (representative set covering placeholders,
# ON CONFLICT, RETURNING id, aggregates and the claim/unlock flows).
STORE_STATEMENTS = [
    "INSERT INTO orders (id, tier, amount_cents, currency, provider, status, created_at, claim_hash) "
    "VALUES (?,?,?,?,?,?,?,?)",
    "SELECT * FROM orders WHERE id=?",
    "SELECT id FROM orders WHERE provider_ref=? AND provider=?",
    "UPDATE orders SET status=? WHERE id=?",
    "UPDATE orders SET status=?, paid_at=?, provider_ref=COALESCE(?, provider_ref) WHERE id=?",
    "UPDATE orders SET claim_hash=NULL WHERE id=?",
    "SELECT * FROM passes WHERE order_id=?",
    "SELECT * FROM passes WHERE id=?",
    "INSERT INTO passes (token_hash, tier, credits, unlimited, expires_at, order_id, created_at) "
    "VALUES (?,?,?,?,?,?,?)",
    "UPDATE passes SET token_hash=? WHERE id=?",
    "UPDATE passes SET credits = credits - 1 WHERE id=? AND credits > 0",
    "SELECT * FROM passes WHERE token_hash=?",
    "SELECT 1 FROM unlocks WHERE pass_id=? AND design_sig=?",
    "INSERT OR IGNORE INTO unlocks (pass_id, design_sig, created_at) VALUES (?,?,?)",
    "INSERT INTO daily_metrics (day, event, source, count) VALUES (?,?,?,?)\n"
    "               ON CONFLICT (day, event, source)\n"
    "               DO UPDATE SET count = daily_metrics.count + ?",
    "INSERT INTO daily_visitors (day, visitor_hash, source, first_seen_at) VALUES (?,?,?,?)\n"
    "               ON CONFLICT (day, visitor_hash) DO NOTHING",
    "SELECT day, event, SUM(count) AS c FROM daily_metrics WHERE day >= ? GROUP BY day, event",
    "SELECT event, SUM(count) AS c FROM daily_metrics GROUP BY event",
    "SELECT source, SUM(count) AS c FROM daily_metrics WHERE event = ? "
    "GROUP BY source ORDER BY SUM(count) DESC, source ASC",
    "SELECT day, COUNT(*) AS c FROM daily_visitors WHERE day >= ? GROUP BY day",
    "SELECT COUNT(*) AS c FROM daily_visitors",
    "SELECT source, COUNT(*) AS c FROM daily_visitors GROUP BY source "
    "ORDER BY COUNT(*) DESC, source ASC",
    "SELECT COUNT(*) AS c FROM orders WHERE status='paid'",
    "SELECT COUNT(*) AS c FROM orders WHERE status='paid' AND paid_at >= ?",
    "SELECT tier, COUNT(*) AS c FROM orders WHERE status='paid' GROUP BY tier ORDER BY tier ASC",
    "SELECT COALESCE(SUM(amount_cents), 0) AS s FROM orders WHERE status='paid'",
    "ALTER TABLE orders ADD COLUMN IF NOT EXISTS claim_hash TEXT",
]


class EnvMixin:
    """Save/restore DATABASE_URL and the psycopg module patch used by the fake driver."""

    def setUp(self):
        self._saved_env = {"DATABASE_URL": os.environ.get("DATABASE_URL")}
        self._saved_psycopg = (st.psycopg, st._PSYCOPG_AVAILABLE, st._pg_dict_row)

    def tearDown(self):
        (st.psycopg, st._PSYCOPG_AVAILABLE, st._pg_dict_row) = self._saved_psycopg
        for key, value in self._saved_env.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


# ===========================================================================
# URL / backend selection
# ===========================================================================

class BackendSelectionTests(EnvMixin, unittest.TestCase):
    def test_normalize_postgres_scheme(self):
        self.assertEqual(
            st.normalize_pg_url("postgres://user:pw@ep-cool.neon.tech/db?sslmode=require"),
            "postgresql://user:pw@ep-cool.neon.tech/db?sslmode=require",
        )
        self.assertEqual(st.normalize_pg_url("postgresql://u:p@h/db"), "postgresql://u:p@h/db")
        self.assertEqual(st.normalize_pg_url("  postgres://u:p@h/db  "), "postgresql://u:p@h/db")

    def test_is_postgres_detection(self):
        os.environ.pop("DATABASE_URL", None)
        self.assertFalse(st.is_postgres())
        os.environ["DATABASE_URL"] = "postgres://u:p@host/db"
        self.assertTrue(st.is_postgres())
        os.environ["DATABASE_URL"] = "postgresql://u:p@host/db"
        self.assertTrue(st.is_postgres())
        os.environ["DATABASE_URL"] = "mysql://u:p@host/db"
        self.assertFalse(st.is_postgres())
        os.environ["DATABASE_URL"] = "   "
        self.assertFalse(st.is_postgres())

    def test_store_uses_sqlite_when_database_url_unset(self):
        os.environ.pop("DATABASE_URL", None)
        path = os.path.join(tempfile.mkdtemp(prefix="pd-sqlite-"), "p.db")
        s = st.Store(path)
        self.assertEqual(s.backend, "sqlite")
        self.assertEqual(s.dsn, "")
        self.assertEqual(s.path, path)

    def test_store_selects_postgres_when_database_url_set(self):
        os.environ["DATABASE_URL"] = "postgres://u:p@ep-test.neon.tech/neondb?sslmode=require"
        s = st.Store("/tmp/ignored.db")
        self.assertEqual(s.backend, "postgresql")
        self.assertEqual(s.dsn, "postgresql://u:p@ep-test.neon.tech/neondb?sslmode=require")

    def test_dsn_argument_overrides_environment(self):
        os.environ.pop("DATABASE_URL", None)
        s = st.Store("/tmp/ignored.db", dsn="postgresql://u:p@h/db")
        self.assertEqual(s.backend, "postgresql")

    def test_sqlite_full_flow_still_works(self):
        os.environ.pop("DATABASE_URL", None)
        path = os.path.join(tempfile.mkdtemp(prefix="pd-sqlite-flow-"), "p.db")
        s = st.Store(path)
        s.init()
        o = s.create_order("single", "paddle")
        self.assertTrue(o["claim_code"].startswith("clm_"))
        order, prow, token = s.complete_order(o["id"], provider_ref="txn_1", paid=True)
        self.assertEqual(order["status"], "paid")
        self.assertEqual(prow["id"], 1)
        raw = s.claim_pass_token(o["id"], o["claim_code"])
        self.assertTrue(raw.startswith("pd_"))
        self.assertIsNone(s.claim_pass_token(o["id"], o["claim_code"]))  # single use
        self.assertTrue(s.pass_info(raw)["active"])
        ok, code, info = s.authorize_export(raw, "sig-1")
        self.assertTrue(ok)
        self.assertEqual(code, "credit_spent")
        self.assertEqual(info["credits_remaining"], 0)
        self.assertTrue(s.bump_metric("dieline_view", "x", day="2026-12-24", amount=2))
        self.assertTrue(s.record_visitor("a" * 64, "x", day="2026-12-24"))
        self.assertFalse(s.record_visitor("a" * 64, "x", day="2026-12-24"))
        snap = s.metrics_snapshot(days=7)
        self.assertEqual(snap["totals"]["dieline_views"], 2)
        self.assertEqual(snap["unique_visitors"]["total"], 1)
        self.assertEqual(snap["paid_orders"]["total"], 1)
        self.assertEqual(snap["paid_orders"]["revenue_usd_cents"], 500)


# ===========================================================================
# SQL translation
# ===========================================================================

class TranslateSqlTests(unittest.TestCase):
    def test_placeholders_converted(self):
        self.assertEqual(
            st.translate_sql("SELECT * FROM orders WHERE id=?", has_params=True),
            "SELECT * FROM orders WHERE id=%s",
        )

    def test_question_mark_inside_quotes_untouched(self):
        sql = "UPDATE t SET a = 'really? yes' WHERE b = ? AND c = \"weird?col\""
        self.assertEqual(
            st.translate_sql(sql, has_params=True),
            "UPDATE t SET a = 'really? yes' WHERE b = %s AND c = \"weird?col\"",
        )

    def test_escaped_quotes_handled(self):
        sql = "SELECT 'it''s ? fine' AS x FROM t WHERE id = ?"
        self.assertEqual(
            st.translate_sql(sql, has_params=True),
            "SELECT 'it''s ? fine' AS x FROM t WHERE id = %s",
        )

    def test_percent_escaped_only_when_params_bound(self):
        self.assertEqual(
            st.translate_sql("SELECT '100%' AS p FROM t WHERE id = ?", has_params=True),
            "SELECT '100%%' AS p FROM t WHERE id = %s",
        )
        self.assertEqual(
            st.translate_sql("SELECT '100%' AS p FROM t", has_params=False),
            "SELECT '100%' AS p FROM t",
        )

    def test_daily_metrics_upsert_statement(self):
        sql = ("INSERT INTO daily_metrics (day, event, source, count) VALUES (?,?,?,?)\n"
               "               ON CONFLICT (day, event, source)\n"
               "               DO UPDATE SET count = daily_metrics.count + ?")
        out = st.translate_sql(sql, has_params=True)
        self.assertIn("VALUES (%s,%s,%s,%s)", out)
        self.assertIn("daily_metrics.count + %s", out)
        self.assertNotIn("?", out)

    def test_daily_visitors_on_conflict_do_nothing(self):
        sql = ("INSERT INTO daily_visitors (day, visitor_hash, source, first_seen_at) "
               "VALUES (?,?,?,?)\n               ON CONFLICT (day, visitor_hash) DO NOTHING")
        out = st.translate_sql(sql, has_params=True)
        self.assertEqual(out.count("ON CONFLICT"), 1)
        self.assertNotIn("?", out)

    def test_insert_into_passes_gets_returning_id(self):
        sql = ("INSERT INTO passes (token_hash, tier, credits, unlimited, expires_at, order_id, created_at) "
               "VALUES (?,?,?,?,?,?,?)")
        self.assertEqual(
            st.translate_sql(sql),
            "INSERT INTO passes (token_hash, tier, credits, unlimited, expires_at, order_id, created_at) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id",
        )

    def test_insert_into_orders_has_no_returning(self):
        sql = ("INSERT INTO orders (id, tier, amount_cents, currency, provider, status, created_at, claim_hash) "
               "VALUES (?,?,?,?,?,?,?,?)")
        self.assertEqual(
            st.translate_sql(sql),
            "INSERT INTO orders (id, tier, amount_cents, currency, provider, status, created_at, claim_hash) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s,%s)",
        )

    def test_insert_or_ignore_unlocks_becomes_on_conflict_do_nothing(self):
        sql = "INSERT OR IGNORE INTO unlocks (pass_id, design_sig, created_at) VALUES (?,?,?)"
        self.assertEqual(
            st.translate_sql(sql),
            "INSERT INTO unlocks (pass_id, design_sig, created_at) "
            "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
        )

    def test_non_insert_untouched_and_semicolon_stripped(self):
        self.assertEqual(
            st.translate_sql("SELECT * FROM orders WHERE id=?;"),
            "SELECT * FROM orders WHERE id=%s",
        )
        self.assertEqual(
            st.translate_sql("UPDATE orders SET claim_hash=NULL WHERE id=?"),
            "UPDATE orders SET claim_hash=NULL WHERE id=%s",
        )

    def test_existing_returning_not_duplicated(self):
        sql = "INSERT INTO passes (token_hash) VALUES (?) RETURNING id"
        self.assertEqual(
            st.translate_sql(sql),
            "INSERT INTO passes (token_hash) VALUES (%s) RETURNING id",
        )

    def test_alter_column_if_not_exists_unchanged(self):
        sql = "ALTER TABLE orders ADD COLUMN IF NOT EXISTS claim_hash TEXT"
        self.assertEqual(st.translate_sql(sql, has_params=False), sql)


# ===========================================================================
# Schema
# ===========================================================================

class PgSchemaTests(unittest.TestCase):
    def test_pg_schema_removes_sqlite_only_types(self):
        self.assertNotIn("AUTOINCREMENT", st.PG_SCHEMA)
        self.assertNotIn("INTEGER PRIMARY KEY AUTOINCREMENT", st.PG_SCHEMA)
        self.assertNotIn("?", st.PG_SCHEMA)

    def test_pg_schema_uses_pg_types(self):
        self.assertEqual(st.PG_SCHEMA.count("SERIAL PRIMARY KEY"), 2)  # passes + reviews
        for table in ("orders", "passes", "unlocks", "daily_metrics", "daily_visitors", "reviews"):
            self.assertIn(f"CREATE TABLE IF NOT EXISTS {table}", st.PG_SCHEMA)
        self.assertIn("CREATE INDEX IF NOT EXISTS idx_unlocks_sig ON unlocks(design_sig)", st.PG_SCHEMA)
        self.assertIn("PRIMARY KEY (day, event, source)", st.PG_SCHEMA)
        self.assertIn("PRIMARY KEY (day, visitor_hash)", st.PG_SCHEMA)
        self.assertIn("token_hash TEXT UNIQUE NOT NULL", st.PG_SCHEMA)
        self.assertIn("claim_hash TEXT", st.PG_SCHEMA)

    def test_split_sql_statements(self):
        stmts = st.split_sql_statements(st.PG_SCHEMA)
        self.assertEqual(len(stmts), 8)  # 6 tables + 2 indexes
        self.assertTrue(stmts[0].startswith("CREATE TABLE IF NOT EXISTS orders"))
        self.assertTrue(all(s.count("(") == s.count(")") for s in stmts))
        self.assertEqual(
            st.split_sql_statements("SELECT ';' AS semi; SELECT 2"),
            ["SELECT ';' AS semi", "SELECT 2"],
        )
        self.assertEqual(len(st.split_sql_statements(st.SCHEMA)), 8)

    def test_schema_and_statements_parse_as_postgresql(self):
        if not HAVE_PGLAST:
            self.skipTest("pglast not installed")
        for stmt in st.split_sql_statements(st.PG_SCHEMA):
            pglast.parse_sql(stmt)
        for sql in STORE_STATEMENTS:
            translated = st.translate_sql(sql, has_params="?" in sql)
            pglast.parse_sql(_to_server_placeholders(translated))

    def test_placeholder_count_matches_question_marks(self):
        for sql in STORE_STATEMENTS:
            if "?" not in sql:
                continue
            translated = st.translate_sql(sql)
            server = _to_server_placeholders(translated)
            n_placeholders = len(set(re.findall(r"\$\d+", server)))
            self.assertEqual(n_placeholders, sql.count("?"), sql[:80])


# ===========================================================================
# Real psycopg client-side binding (no server needed)
# ===========================================================================

@unittest.skipUnless(st._PSYCOPG_AVAILABLE, "psycopg not installed")
class PsycopgBindingTests(unittest.TestCase):
    """Runs the translated SQL through psycopg's real ClientCursor query converter."""

    @staticmethod
    def _convert(sql: str, params):
        from psycopg import adapt
        from psycopg._queries import PostgresClientQuery
        q = PostgresClientQuery(adapt.Transformer(None))
        q.convert(sql, params)
        return q.query.decode("utf-8"), q.params

    def test_every_store_statement_binds_with_real_psycopg(self):
        for sql in STORE_STATEMENTS:
            if sql.startswith("ALTER "):
                continue  # no params
            n = sql.count("?")
            translated = st.translate_sql(sql, has_params=n > 0)
            params = tuple([1] * n) if n else None
            query, bound = self._convert(translated, params)
            self.assertNotIn("%s", query, translated[:80])
            if n:
                self.assertEqual(len(bound), n, translated[:80])

    def test_percent_literal_and_question_mark_in_string_survive_binding(self):
        translated = st.translate_sql(
            "SELECT '100% done ?' AS note FROM orders WHERE id=?", has_params=True,
        )
        self.assertEqual(translated, "SELECT '100%% done ?' AS note FROM orders WHERE id=%s")
        query, bound = self._convert(translated, ("ord_1",))
        self.assertEqual(query, "SELECT '100% done ?' AS note FROM orders WHERE id='ord_1'")
        self.assertEqual(len(bound), 1)

    def test_placeholder_mismatch_is_detected_by_psycopg(self):
        from psycopg import ProgrammingError
        with self.assertRaises(ProgrammingError):
            self._convert("SELECT %s, %s", (1,))


# ===========================================================================
# psycopg connection / cursor wrapper (fake psycopg driver)
# ===========================================================================

class FakeOperationalError(Exception):
    pass


class FakeInterfaceError(Exception):
    pass


class FakeError(Exception):
    pass


class FakeRawCursor:
    def __init__(self, raw):
        self.raw = raw
        self._rows: list = []
        self._pos = 0
        self.rowcount = -1
        self.closed = False

    def execute(self, sql, params=None):
        if self.raw.raise_on_execute is not None and self.raw.executed_count == 0:
            self.raw.executed_count += 1
            raise self.raw.raise_on_execute
        self.raw.executed_count += 1
        self.raw.executed.append((sql, params))
        rows, rowcount = self.raw.handler(sql, params)
        self._rows = list(rows)
        self._pos = 0
        self.rowcount = rowcount

    def fetchone(self):
        if self._pos < len(self._rows):
            row = self._rows[self._pos]
            self._pos += 1
            return row
        return None

    def fetchall(self):
        out = self._rows[self._pos:]
        self._pos = len(self._rows)
        return out

    def close(self):
        self.closed = True


class FakeRawConnection:
    def __init__(self, handler, dsn, log):
        self.handler = handler
        self.dsn = dsn
        self.executed: list = []
        self.executed_count = 0
        self.raw_log = log
        self.closed = False
        self.broken = False
        self.commits = 0
        self.rollbacks = 0
        self.close_calls = 0
        self.raise_on_execute = None

    def cursor(self):
        return FakeRawCursor(self)

    def commit(self):
        self.commits += 1

    def rollback(self):
        self.rollbacks += 1

    def close(self):
        self.closed = True
        self.close_calls += 1


class FakePsycopg:
    Error = FakeError
    OperationalError = FakeOperationalError
    InterfaceError = FakeInterfaceError

    def __init__(self, handler=None):
        self.handler = handler or (lambda sql, params: ([], 0))
        self.connections: list[FakeRawConnection] = []
        self.connect_calls: list[dict] = []
        self.log: list = []

    def connect(self, dsn, row_factory=None, connect_timeout=None, **kw):
        self.connect_calls.append({"dsn": dsn, "row_factory": row_factory,
                                   "connect_timeout": connect_timeout})
        raw = FakeRawConnection(self.handler, dsn, self.log)
        self.connections.append(raw)
        return raw


class FakeDriverTests(EnvMixin, unittest.TestCase):
    DSN = "postgres://pd:secret@ep-test.neon.tech/neondb?sslmode=require"

    def _install_fake(self, handler=None):
        fake = FakePsycopg(handler)
        st.psycopg = fake
        st._PSYCOPG_AVAILABLE = True
        st._pg_dict_row = object()  # opaque row factory passed to fake connect
        os.environ["DATABASE_URL"] = self.DSN
        return fake

    def test_pgconnection_execute_returning_id_and_param_conversion(self):
        def handler(sql, params):
            if "INSERT INTO passes" in sql:
                return ([{"id": 42}], 1)
            return ([], 0)

        fake = self._install_fake(handler)
        conn = st.PGConnection(self.DSN)
        try:
            cur = conn.execute(
                "INSERT INTO passes (token_hash, tier, credits, unlimited, expires_at, order_id, created_at) "
                "VALUES (?,?,?,?,?,?,?)",
                ("h", "single", 1, 0, None, "ord_1", "2026-12-24T00:00:00Z"),
            )
            self.assertEqual(cur.lastrowid, 42)
            sql, params = fake.connections[0].executed[0]
            self.assertTrue(sql.endswith("VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id"))
            self.assertEqual(params, ("h", "single", 1, 0, None, "ord_1", "2026-12-24T00:00:00Z"))
            self.assertEqual(conn.dsn, "postgresql://pd:secret@ep-test.neon.tech/neondb?sslmode=require")
            self.assertEqual(fake.connect_calls[0]["dsn"], conn.dsn)
            self.assertEqual(fake.connect_calls[0]["connect_timeout"], 10)
            self.assertIs(fake.connect_calls[0]["row_factory"], st._pg_dict_row)
        finally:
            conn.close()
        self.assertTrue(fake.connections[0].closed)

    def test_on_conflict_do_nothing_rowcount(self):
        def handler(sql, params):
            return ([], 0)  # duplicate -> ignored

        fake = self._install_fake(handler)
        conn = st.PGConnection(self.DSN)
        try:
            cur = conn.execute(
                "INSERT OR IGNORE INTO unlocks (pass_id, design_sig, created_at) VALUES (?,?,?)",
                (1, "sig", "2026-12-24T00:00:00Z"),
            )
            self.assertEqual(cur.rowcount, 0)
            self.assertIsNone(cur.lastrowid)
            sql, params = fake.connections[0].executed[0]
            self.assertEqual(
                sql,
                "INSERT INTO unlocks (pass_id, design_sig, created_at) "
                "VALUES (%s,%s,%s) ON CONFLICT DO NOTHING",
            )
            self.assertEqual(len(params), 3)
        finally:
            conn.close()

    def test_fetch_returns_dict_rows(self):
        def handler(sql, params):
            if "COUNT" in sql:
                return ([{"c": 7}], 1)
            return ([], 0)

        self._install_fake(handler)
        conn = st.PGConnection(self.DSN)
        try:
            cur = conn.execute("SELECT COUNT(*) AS c FROM daily_visitors")
            row = cur.fetchone()
            self.assertIsInstance(row, dict)
            self.assertEqual(row["c"], 7)
            self.assertEqual(dict(row), {"c": 7})
        finally:
            conn.close()

    def test_executescript_splits_each_statement_and_commits(self):
        self._install_fake()
        conn = st.PGConnection(self.DSN)
        try:
            conn.executescript(st.PG_SCHEMA)
            executed = [s for s, _ in conn._raw.executed]
            self.assertEqual(len(executed), 8)
            self.assertTrue(executed[0].startswith("CREATE TABLE IF NOT EXISTS orders"))
            self.assertEqual(conn._raw.commits, 1)
        finally:
            conn.close()

    def test_with_block_commits_and_rolls_back_on_error(self):
        self._install_fake()
        conn = st.PGConnection(self.DSN)
        try:
            with conn as c:
                c.execute("UPDATE orders SET status=? WHERE id=?", ("paid", "ord_1"))
            self.assertEqual(conn._raw.commits, 1)
            self.assertEqual(conn._raw.rollbacks, 0)
            try:
                with conn as c:
                    c.execute("UPDATE orders SET status=? WHERE id=?", ("paid", "ord_1"))
                    raise RuntimeError("boom")
            except RuntimeError:
                pass
            self.assertEqual(conn._raw.commits, 1)
            self.assertEqual(conn._raw.rollbacks, 1)
        finally:
            conn.close()

    def test_stale_or_broken_connection_detected(self):
        self._install_fake()
        conn = st.PGConnection(self.DSN)
        self.assertTrue(conn.is_alive())
        conn._raw.broken = True
        self.assertFalse(conn.is_alive())
        conn._raw.broken = False
        conn._raw.closed = True
        self.assertFalse(conn.is_alive())
        conn.close()

    def test_execute_reconnects_once_on_operational_error(self):
        fake = self._install_fake(lambda sql, params: ([{"one": 1}], 1))
        conn = st.PGConnection(self.DSN)
        conn._raw.raise_on_execute = FakeOperationalError("server closed the connection")
        cur = conn.execute("SELECT 1 AS one")
        self.assertEqual(cur.fetchone(), {"one": 1})
        self.assertEqual(len(fake.connections), 2)
        self.assertTrue(fake.connections[0].closed)
        conn.close()

    def test_store_reuses_thread_connection_and_close_conn_closes(self):
        fake = self._install_fake()
        s = st.Store("/tmp/ignored.db")
        self.assertEqual(s.backend, "postgresql")
        c1 = s._conn()
        c2 = s._conn()
        self.assertIs(c1, c2)
        self.assertEqual(len(fake.connections), 1)
        s.close_conn()
        self.assertTrue(fake.connections[0].closed)
        c3 = s._conn()
        self.assertIsNot(c3, c1)
        self.assertEqual(len(fake.connections), 2)
        s.close_conn()

    def test_store_reconnects_when_connection_stale(self):
        fake = self._install_fake()
        s = st.Store("/tmp/ignored.db")
        c1 = s._conn()
        c1._raw.broken = True
        c2 = s._conn()
        self.assertIsNot(c1, c2)
        self.assertEqual(len(fake.connections), 2)
        self.assertTrue(c1._raw.closed)
        s.close_conn()

    def test_store_init_runs_pg_schema_and_migration(self):
        fake = self._install_fake()
        s = st.Store("/tmp/ignored.db")
        s.init()
        executed = [sql for sql, _ in fake.connections[0].executed]
        schema_stmts = [x for x in executed if x.startswith("CREATE ")]
        self.assertEqual(len(schema_stmts), 8)
        self.assertTrue(any("ALTER TABLE orders ADD COLUMN IF NOT EXISTS claim_hash TEXT" in x
                            for x in executed))
        self.assertEqual(fake.connections[0].commits, 2)  # executescript commit + ALTER block commit
        s.close_conn()

    def test_store_pg_metrics_and_order_sql_sequence(self):
        """Drive Store methods against a fake PG driver and check the SQL they send."""
        state = {"order": None, "pass": None, "unlocks": set(), "metrics": {}, "visitors": set()}

        def handler(sql, params):
            if sql.startswith("INSERT INTO orders"):
                oid = params[0]
                state["order"] = {
                    "id": oid, "tier": params[1], "amount_cents": params[2], "currency": params[3],
                    "provider": params[4], "provider_ref": None, "status": params[5],
                    "created_at": params[6], "paid_at": None, "claim_hash": params[7],
                }
                return ([], 1)
            if sql.startswith("SELECT * FROM orders WHERE id="):
                o = state["order"]
                ok = bool(o and o["id"] == params[0])
                return ([dict(o)] if ok else [], 1 if ok else 0)
            if sql.startswith("UPDATE orders SET status=%s, paid_at=%s, provider_ref="):
                o = state["order"]
                o["status"], o["paid_at"] = params[0], params[1]
                if params[2] is not None:
                    o["provider_ref"] = params[2]
                return ([], 1)
            if sql.startswith("UPDATE orders SET claim_hash=NULL WHERE id="):
                state["order"]["claim_hash"] = None
                return ([], 1)
            if sql.startswith("INSERT INTO passes"):
                state["pass"] = {
                    "id": 1, "token_hash": params[0], "tier": params[1], "credits": params[2],
                    "unlimited": params[3], "expires_at": params[4], "order_id": params[5],
                    "created_at": params[6],
                }
                return ([{"id": 1}], 1)
            if sql.startswith("SELECT * FROM passes WHERE order_id="):
                p = state["pass"]
                ok = bool(p and p["order_id"] == params[0])
                return ([dict(p)] if ok else [], 1 if ok else 0)
            if sql.startswith("SELECT * FROM passes WHERE id="):
                return ([dict(state["pass"])], 1)
            if sql.startswith("SELECT * FROM passes WHERE token_hash="):
                p = state["pass"]
                ok = bool(p and p["token_hash"] == params[0])
                return ([dict(p)] if ok else [], 1 if ok else 0)
            if sql.startswith("UPDATE passes SET token_hash="):
                state["pass"]["token_hash"] = params[0]
                return ([], 1)
            if sql.startswith("SELECT 1 FROM unlocks"):
                key = (params[0], params[1])
                return ([{"1": 1}] if key in state["unlocks"] else [], 1 if key in state["unlocks"] else 0)
            if sql.startswith("INSERT INTO unlocks"):
                key = (params[0], params[1])
                newly = key not in state["unlocks"]
                state["unlocks"].add(key)
                return ([], 1 if newly else 0)
            if sql.startswith("UPDATE passes SET credits = credits - 1"):
                p = state["pass"]
                p["credits"] = max(0, (p["credits"] or 0) - 1)
                return ([], 1)
            if sql.startswith("INSERT INTO daily_metrics"):
                day, event, source, amount = params[0], params[1], params[2], params[3]
                key = (day, event, source)
                state["metrics"][key] = state["metrics"].get(key, 0) + amount
                return ([], 1)
            if sql.startswith("INSERT INTO daily_visitors"):
                key = (params[0], params[1])
                newly = key not in state["visitors"]
                state["visitors"].add(key)
                return ([], 1 if newly else 0)
            if sql.startswith("SELECT day, event, SUM(count) AS c FROM daily_metrics WHERE day >= "):
                rows = [{"day": d, "event": e, "c": c} for (d, e, s), c in state["metrics"].items()
                        if d >= params[0]]
                return (rows, len(rows))
            if sql.startswith("SELECT event, SUM(count) AS c FROM daily_metrics GROUP BY event"):
                totals: dict = {}
                for (d, e, s), c in state["metrics"].items():
                    totals[e] = totals.get(e, 0) + c
                return ([{"event": e, "c": c} for e, c in totals.items()], len(totals))
            if "FROM daily_metrics WHERE event = " in sql:
                agg: dict = {}
                for (d, e, s), c in state["metrics"].items():
                    if e == params[0]:
                        agg[s] = agg.get(s, 0) + c
                return ([{"source": s, "c": c} for s, c in agg.items()], len(agg))
            if sql.startswith("SELECT day, COUNT(*) AS c FROM daily_visitors"):
                agg2: dict = {}
                for (d, h) in state["visitors"]:
                    if d >= params[0]:
                        agg2[d] = agg2.get(d, 0) + 1
                return ([{"day": d, "c": c} for d, c in agg2.items()], len(agg2))
            if sql == "SELECT COUNT(*) AS c FROM daily_visitors":
                return ([{"c": len(state["visitors"])}], 1)
            if sql.startswith("SELECT source, COUNT(*) AS c FROM daily_visitors"):
                return ([], 0)
            if sql.startswith("SELECT COUNT(*) AS c FROM orders WHERE status='paid' AND paid_at >="):
                return ([{"c": 1}], 1)
            if sql.startswith("SELECT COUNT(*) AS c FROM orders WHERE status='paid'"):
                return ([{"c": 1}], 1)
            if sql.startswith("SELECT tier, COUNT(*) AS c FROM orders WHERE status='paid'"):
                return ([{"tier": "single", "c": 1}], 1)
            if sql.startswith("SELECT COALESCE(SUM(amount_cents), 0) AS s FROM orders"):
                return ([{"s": 500}], 1)
            return ([], 0)

        fake = self._install_fake(handler)
        s = st.Store("/tmp/ignored.db")
        try:
            order = s.create_order("single", "paddle")
            self.assertTrue(order["id"].startswith("ord_"))
            self.assertTrue(order["claim_code"].startswith("clm_"))
            self.assertEqual(order["status"], "pending")

            # payment webhook completes the order -> pass issued
            paid, prow, token = s.complete_order(order["id"], provider_ref="txn_99", paid=True)
            self.assertEqual(paid["status"], "paid")
            self.assertEqual(prow["id"], 1)
            self.assertTrue(token.startswith("pd_"))
            self.assertIsNotNone(prow["credits"])

            # browser claim -> fresh pass token (single use)
            ctoken = s.claim_pass_token(order["id"], order["claim_code"])
            self.assertTrue(ctoken.startswith("pd_"))
            self.assertEqual(s.pass_info(ctoken)["active"], True)

            ok, code, info = s.authorize_export(ctoken, "design-sig-1")
            self.assertTrue(ok)
            self.assertEqual(code, "credit_spent")
            self.assertEqual(info["credits_remaining"], 0)
            ok2, code2, _ = s.authorize_export(ctoken, "design-sig-1")
            self.assertTrue(ok2)  # already unlocked -> no extra credit needed

            self.assertTrue(s.bump_metric("dieline_view", "x", day="2026-12-24"))
            self.assertTrue(s.record_visitor("b" * 64, "x", day="2026-12-24"))
            self.assertFalse(s.record_visitor("b" * 64, "x", day="2026-12-24"))
            snap = s.metrics_snapshot(days=3, now=__import__("datetime").datetime(
                2026, 12, 24, 12, 0, tzinfo=__import__("datetime").timezone.utc))
            self.assertEqual(snap["totals"]["dieline_views"], 1)
            self.assertEqual(snap["unique_visitors"]["total"], 1)
            self.assertEqual(snap["paid_orders"]["total"], 1)

            # confirm placeholders were converted on the wire
            for sql, _params in fake.connections[0].executed:
                self.assertNotIn("?", sql)
                self.assertNotIn("INSERT OR IGNORE", sql)
        finally:
            s.close_conn()

    def test_store_pg_rolls_back_failed_transaction_block(self):
        pending_order = {
            "id": "ord_x", "tier": "single", "amount_cents": 500, "currency": "USD",
            "provider": "paddle", "provider_ref": None, "status": "pending",
            "created_at": "2026-12-24T00:00:00Z", "paid_at": None, "claim_hash": None,
        }

        def handler(sql, params):
            if sql.startswith("SELECT * FROM orders WHERE id="):
                return ([dict(pending_order)], 1)
            if "INSERT INTO passes" in sql:
                raise FakeError("unique violation")
            return ([], 1)

        fake = self._install_fake(handler)
        s = st.Store("/tmp/ignored.db")
        try:
            with self.assertRaises(FakeError):
                s.complete_order("ord_x", provider_ref="txn", paid=True)
            self.assertGreaterEqual(fake.connections[0].rollbacks, 1)
        finally:
            s.close_conn()


if __name__ == "__main__":
    unittest.main()
