"""Tiny SQLite / PostgreSQL store for ParcelDie orders, passes and metrics.

Privacy: design inputs are never stored — only a one-way SHA-256 design signature is kept so a
purchased dieline can be re-downloaded in its other formats without spending a second credit.

Backend selection:
  * `DATABASE_URL` unset (or not postgres:// / postgresql://) → SQLite file at the path passed
    to Store (PARCELDIE_DB, default ./instance/parceldie.db) — used by local tests and dev.
  * `DATABASE_URL` set (e.g. Neon free-tier PostgreSQL on Render) → PostgreSQL through psycopg 3.
    `postgres://` URLs are normalised to `postgresql://`. The rest of this module keeps writing
    SQLite-style SQL (`?` placeholders, `INSERT OR IGNORE`, `cur.lastrowid`); `PGConnection`
    translates it for PostgreSQL. Render free-plan restarts/redeploys then keep visitor counters,
    orders, passes and unlocks.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import re
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

try:  # PostgreSQL is optional at import time; SQLite remains the default backend.
    import psycopg
    from psycopg.rows import dict_row as _pg_dict_row
    _PSYCOPG_AVAILABLE = True
except Exception:  # pragma: no cover - psycopg not installed
    psycopg = None
    _pg_dict_row = None
    _PSYCOPG_AVAILABLE = False

TIERS = {
    "single": {
        "id": "single", "name": "Single Dieline Pass", "price": "$5", "price_cents": 500,
        # 2026-12-26 (#13070): the "$7 regular price" strikethrough is no longer shown — one visible
        # price per locale. The $5 Launch Event price stays (the same name Paddle's price
        # carries); Paddle applies regional discounts at checkout and the exact amount is shown
        # before payment. (Preserved $7 Paddle price object if ever needed:
        # pri_01mak925vys8r1ywvyvd4wng6x.)
        "regular_price": "", "regular_price_cents": 0,
        "launch_event": False, "launch_ends": "2027-01-24", "launch_ends_label": "Jan 24, 2027",
        "launch_badge": "$5 one-time",
        "credits": 1, "unlimited": False, "valid_days": None,
        "tagline": "SVG + PDF + DXF + AI (.ai) · 1 dieline", "per": "one box design, all formats (SVG, PDF, DXF, AI)",
        "note": "One-time payment. No auto-renewal. $5 Launch Event price — a regional discount applies automatically at checkout by billing country.",
    },
    "pack5": {
        "id": "pack5", "name": "5-Dieline Pack", "price": "$19", "price_cents": 1900,
        "credits": 5, "unlimited": False, "valid_days": None,
        "tagline": "5 dielines · $3.80 each", "per": "credits never expire",
        "note": "One-time payment. No auto-renewal.",
    },
    "day30": {
        "id": "day30", "name": "30-Day Unlimited Pass", "price": "$29", "price_cents": 2900,
        "credits": None, "unlimited": True, "valid_days": 30,
        "tagline": "Unlimited dielines for 30 days", "per": "one-time · does NOT auto-renew",
        "note": "One-time payment. Does NOT auto-renew.",
    },
}
TIER_ORDER = ["single", "pack5", "day30"]


def _now():
    return datetime.now(timezone.utc)


def _iso(dt):
    return dt.replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _parse(iso):
    if not iso:
        return None
    return datetime.fromisoformat(iso.replace("Z", "+00:00"))


def database_url() -> str:
    """Raw DATABASE_URL environment value (empty when unset)."""
    return (os.environ.get("DATABASE_URL") or "").strip()


def normalize_pg_url(url: str) -> str:
    """Normalise Neon/Heroku-style ``postgres://`` to ``postgresql://``."""
    url = (url or "").strip()
    if url.startswith("postgres://"):
        return "postgresql://" + url[len("postgres://"):]
    return url


def is_postgres(url: str | None = None) -> bool:
    """True when DATABASE_URL (or the given URL) points at PostgreSQL."""
    value = database_url() if url is None else (url or "").strip()
    return value.startswith(("postgres://", "postgresql://"))


# ---------------------------------------------------------------------------
# SQLite → PostgreSQL SQL translation
# ---------------------------------------------------------------------------

_ID_TABLES = {"passes", "reviews"}
_INSERT_RE = re.compile(
    r"^\s*INSERT\s+(OR\s+IGNORE\s+)?INTO\s+([A-Za-z_][A-Za-z0-9_]*)",
    re.IGNORECASE | re.DOTALL,
)
_RETURNING_ID_RE = re.compile(r"\bRETURNING\s+id\b", re.IGNORECASE)


def _translate_placeholders(sql: str, escape_percent: bool = False) -> str:
    """Convert SQLite ``?`` placeholders to psycopg ``%s`` (skipping quoted text)."""
    out: list[str] = []
    quote: str | None = None
    i = 0
    n = len(sql)
    while i < n:
        ch = sql[i]
        if quote:
            out.append("%%" if (escape_percent and ch == "%") else ch)
            if ch == quote:
                if i + 1 < n and sql[i + 1] == quote:  # escaped quote ('' / "")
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
        if ch == "?":
            out.append("%s")
            i += 1
            continue
        if escape_percent and ch == "%":
            out.append("%%")
            i += 1
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def translate_sql(sql: str, has_params: bool = True) -> str:
    """Translate a SQLite-dialect statement from this module into PostgreSQL SQL.

    * ``?`` → ``%s`` (``%%`` escaping when params are bound)
    * ``INSERT OR IGNORE INTO t ...`` → ``INSERT INTO t ... ON CONFLICT DO NOTHING``
    * ``INSERT INTO t ...`` where t has an ``id`` → appends ``RETURNING id`` so
      the cursor wrapper can expose ``lastrowid``.
    """
    stmt = _translate_placeholders(sql.strip(), escape_percent=has_params).rstrip()
    if stmt.endswith(";"):
        stmt = stmt[:-1].rstrip()
    m = _INSERT_RE.match(stmt)
    if not m:
        return stmt
    or_ignore = bool(m.group(1))
    table = m.group(2).lower()
    needs_returning = table in _ID_TABLES and not _RETURNING_ID_RE.search(stmt)
    if or_ignore:
        stmt = re.sub(
            r"^\s*INSERT\s+OR\s+IGNORE\s+INTO", "INSERT INTO", stmt, count=1, flags=re.IGNORECASE,
        )
        if needs_returning:
            stmt += " ON CONFLICT DO NOTHING RETURNING id"
        else:
            stmt += " ON CONFLICT DO NOTHING"
    elif needs_returning:
        stmt += " RETURNING id"
    return stmt


def split_sql_statements(script: str) -> list[str]:
    """Split a schema script into individual statements (ignoring quoted text)."""
    statements: list[str] = []
    buf: list[str] = []
    quote: str | None = None
    i = 0
    n = len(script)
    while i < n:
        ch = script[i]
        if quote:
            buf.append(ch)
            if ch == quote:
                if i + 1 < n and script[i + 1] == quote:
                    buf.append(script[i + 1])
                    i += 2
                    continue
                quote = None
            i += 1
            continue
        if ch in ("'", '"'):
            quote = ch
            buf.append(ch)
            i += 1
            continue
        if ch == ";":
            stmt = "".join(buf).strip()
            if stmt:
                statements.append(stmt)
            buf = []
            i += 1
            continue
        buf.append(ch)
        i += 1
    tail = "".join(buf).strip()
    if tail:
        statements.append(tail)
    return statements


class PGCursor:
    """Cursor wrapper exposing the sqlite3.Cursor surface used by this module."""

    def __init__(self, cursor, lastrowid=None):
        self._cursor = cursor
        self._lastrowid = lastrowid

    @property
    def lastrowid(self):
        return self._lastrowid

    @property
    def rowcount(self):
        return self._cursor.rowcount

    def fetchone(self):
        row = self._cursor.fetchone()
        return dict(row) if row is not None else None

    def fetchall(self):
        return [dict(row) for row in self._cursor.fetchall()]

    def __iter__(self):
        return iter(self.fetchall())

    def close(self):
        try:
            self._cursor.close()
        except Exception:
            pass


class PGConnection:
    """sqlite3.Connection-compatible wrapper around a psycopg connection.

    Supports ``with conn as c:`` (commit on success, rollback on error) exactly like a
    sqlite3 connection so Store methods stay written in one dialect.
    """

    backend = "postgresql"

    def __init__(self, dsn: str):
        if not _PSYCOPG_AVAILABLE:
            raise RuntimeError(
                "DATABASE_URL is set but psycopg is not installed — "
                "pip install 'psycopg[binary]>=3.1,<4'"
            )
        self.dsn = normalize_pg_url(dsn)
        self.closed = False
        self._ops = 0
        self._raw = self._connect()

    def _connect(self):
        return psycopg.connect(self.dsn, row_factory=_pg_dict_row, connect_timeout=10)

    def _reconnect(self):
        try:
            self._raw.close()
        except Exception:
            pass
        self._raw = self._connect()
        self.closed = False
        self._ops = 0

    def _run(self, stmt: str, params, has_params: bool):
        cur = self._raw.cursor()
        try:
            if has_params:
                cur.execute(stmt, tuple(params))
            else:
                cur.execute(stmt)
        except Exception:
            try:
                cur.close()
            except Exception:
                pass
            raise
        lastrowid = None
        if _RETURNING_ID_RE.search(stmt):
            row = cur.fetchone()
            if row is not None:
                lastrowid = row["id"] if isinstance(row, dict) else row[0]
        self._ops += 1
        return PGCursor(cur, lastrowid)

    def execute(self, sql: str, params=()):
        params = () if params is None else params
        has_params = len(params) > 0
        stmt = translate_sql(sql, has_params=has_params)
        try:
            return self._run(stmt, params, has_params)
        except Exception as e:
            # A Neon compute suspended after idle can close the pooled socket between
            # requests. Reconnect once, but only when this is the first statement of the
            # transaction so a partially applied block is never replayed.
            if (self._ops == 0 and _PSYCOPG_AVAILABLE
                    and isinstance(e, (psycopg.OperationalError, psycopg.InterfaceError))):
                self._reconnect()
                return self._run(stmt, params, has_params)
            raise

    def executescript(self, script: str) -> None:
        cur = self._raw.cursor()
        try:
            for stmt in split_sql_statements(script):
                cur.execute(stmt)
        except Exception:
            try:
                self._raw.rollback()
            except Exception:
                pass
            raise
        finally:
            try:
                cur.close()
            except Exception:
                pass
        self._raw.commit()
        self._ops = 0

    def commit(self) -> None:
        self._raw.commit()
        self._ops = 0

    def rollback(self) -> None:
        try:
            self._raw.rollback()
        except Exception:
            pass
        self._ops = 0

    def close(self) -> None:
        self.force_close()

    def force_close(self) -> None:
        if self.closed:
            return
        self.closed = True
        try:
            self._raw.close()
        except Exception:
            pass

    def is_alive(self) -> bool:
        if self.closed:
            return False
        try:
            return not (self._raw.closed or self._raw.broken)
        except Exception:
            return False

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        if exc_type is not None:
            self.rollback()
        else:
            try:
                self.commit()
            except Exception:
                self.rollback()
                raise
        return False


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def utc_day(now: datetime | None = None) -> str:
    """UTC calendar day as YYYY-MM-DD."""
    dt = now or _now()
    return dt.astimezone(timezone.utc).strftime("%Y-%m-%d")


# First-party traffic metrics (daily_metrics — aggregate counts only)
METRIC_EVENT_FIELDS = {
    "landing_view": "landing_views",
    "dieline_view": "dieline_views",
    "paywall_open": "paywall_opens",
    "checkout_start": "checkout_starts",
    "paid_export": "paid_exports",
    # DIM wedge funnel (7-day validation): user-triggered calculator completions and CTA clicks.
    "dim_calc_completed": "dim_calc_completed",
    "dim_open_optimal_dieline": "dim_open_optimal_dieline",
}

# Client-facing engagement event names accepted by POST /api/metrics/event.
# dim_calc_completed fires only on a real user change (never on the initial demo render);
# dim_open_optimal_dieline fires when the DIM result CTA opens the generator — so
# calc_completed → buy_click stays honest.
CLIENT_EVENT_NAMES = ("paywall_open", "dim_calc_completed", "dim_open_optimal_dieline")

# Optional `page` property accepted with a client event (2026-12-28): lets the admin metrics tell
# the home hero wedge apart from /dim-weight-calculator and /sheet-calculator. Stored as a prefix
# on the aggregate source label, e.g. "calculator-direct". Unknown values are ignored.
CLIENT_EVENT_PAGES = {
    "home": "home", "wedge": "home", "home_wedge": "home", "home-wedge": "home",
    "calculator": "calculator", "dim_calculator": "calculator",
    "dim-weight-calculator": "calculator", "dim_weight_calculator": "calculator",
    "sheet": "sheet", "sheet_calculator": "sheet", "sheet-calculator": "sheet",
}
CLIENT_EVENT_PAGE_TAGS = ("home", "calculator", "sheet")

# Counter fields in response order.
METRIC_FIELDS = tuple(dict.fromkeys(METRIC_EVENT_FIELDS.values()))

UNIQUE_VISITORS_NOTE = (
    "unique_visitors is a privacy-preserving daily estimate: a visitor is a one-way salted "
    "SHA-256 digest of (UTC day, salt, client IP, coarse browser family), stored only as a hash "
    "with no cookies, no raw IP and no user-agent string. The same person reloading page counts "
    "once per UTC day (the digest resets at UTC midnight), and a visitor keeps the first source "
    "that brought them that day. landing_views counts every counted non-bot home-page load "
    "(reloads included); dieline_views counts generator/template page loads; paywall_opens counts "
    "pay-dialog opens reported by the page; checkout_starts counts orders created at /api/checkout "
    "(including sandbox); paid_exports counts clean gated file downloads by an active pass holder. "
    "dim_calc_completed counts user-triggered DIM savings calculator changes (never the initial demo "
    "render or a passive page load); dim_open_optimal_dieline counts clicks on the DIM result CTA "
    "that opens the optimal dieline; dim_funnel compares both with paid orders in the same window "
    "for the 7-day stop/go rule (100 calc completions → 0 payments = pivot the wedge; 3+ payments = scale)."
)


SCHEMA = """
CREATE TABLE IF NOT EXISTS orders (
    id TEXT PRIMARY KEY,
    tier TEXT NOT NULL,
    amount_cents INTEGER NOT NULL,
    currency TEXT NOT NULL DEFAULT 'USD',
    provider TEXT NOT NULL,
    provider_ref TEXT,
    status TEXT NOT NULL,
    created_at TEXT NOT NULL,
    paid_at TEXT,
    claim_hash TEXT,
    redownload_hash TEXT,
    redownload_expires_at TEXT
);
CREATE TABLE IF NOT EXISTS passes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    token_hash TEXT UNIQUE NOT NULL,
    tier TEXT NOT NULL,
    credits INTEGER,
    unlimited INTEGER NOT NULL DEFAULT 0,
    expires_at TEXT,
    order_id TEXT,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS unlocks (
    pass_id INTEGER NOT NULL,
    design_sig TEXT NOT NULL,
    created_at TEXT NOT NULL,
    PRIMARY KEY (pass_id, design_sig)
);
CREATE INDEX IF NOT EXISTS idx_unlocks_sig ON unlocks(design_sig);
CREATE TABLE IF NOT EXISTS daily_metrics (
    day TEXT NOT NULL,
    event TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'direct',
    count INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (day, event, source)
);
CREATE TABLE IF NOT EXISTS daily_visitors (
    day TEXT NOT NULL,
    visitor_hash TEXT NOT NULL,
    source TEXT NOT NULL DEFAULT 'direct',
    first_seen_at TEXT NOT NULL,
    PRIMARY KEY (day, visitor_hash)
);
CREATE TABLE IF NOT EXISTS reviews (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    created_at TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    lang TEXT NOT NULL DEFAULT 'en',
    box_slug TEXT,
    box_label TEXT,
    rating INTEGER,
    body TEXT NOT NULL DEFAULT '',
    display_name TEXT,
    email TEXT,
    photo_public INTEGER NOT NULL DEFAULT 0,
    photo_mime TEXT,
    photo_w INTEGER,
    photo_h INTEGER,
    photo_bytes BLOB,
    photo_sha256 TEXT,
    reviewed_at TEXT
);
CREATE INDEX IF NOT EXISTS idx_reviews_status ON reviews(status, created_at);
"""

# PostgreSQL-compatible copy of SCHEMA: same tables, columns and indexes.
# (photo_bytes is a real BYTEA column so customer photos survive Render restarts with the
# Neon database — no ephemeral local disk is involved.)
PG_SCHEMA = (SCHEMA.replace("INTEGER PRIMARY KEY AUTOINCREMENT", "SERIAL PRIMARY KEY")
             .replace("photo_bytes BLOB", "photo_bytes BYTEA"))


class Store:
    def __init__(self, path: str | None = None, dsn: str | None = None):
        """Open the store on PostgreSQL when DATABASE_URL is set, else on a SQLite file.

        `dsn` overrides DATABASE_URL (tests); `path` is the SQLite file used when the
        backend is SQLite.
        """
        self.lock = threading.RLock()
        url = (dsn if dsn is not None else database_url()).strip()
        self.backend = "postgresql" if is_postgres(url) else "sqlite"
        self.dsn = normalize_pg_url(url) if self.backend == "postgresql" else ""
        self.path = path or os.path.join(os.getcwd(), "instance", "parceldie.db")
        self._local = threading.local()
        if self.backend == "sqlite":
            d = os.path.dirname(os.path.abspath(self.path))
            if d:
                os.makedirs(d, exist_ok=True)

    def _conn(self):
        if self.backend == "postgresql":
            # One PostgreSQL connection per thread, reused for the request; closed by
            # close_conn() on Flask teardown (app.py) so connections never leak.
            conn = getattr(self._local, "conn", None)
            if conn is not None and conn.is_alive() and conn.dsn == self.dsn:
                return conn
            if conn is not None:
                conn.force_close()
            conn = PGConnection(self.dsn)
            self._local.conn = conn
            return conn
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        return c

    def close_conn(self):
        """Close this thread's reused PostgreSQL connection (safe no-op on SQLite)."""
        conn = getattr(self._local, "conn", None)
        if conn is not None:
            try:
                conn.force_close()
            except Exception:
                pass
            self._local.conn = None

    def init(self):
        script = PG_SCHEMA if self.backend == "postgresql" else SCHEMA
        with self.lock, self._conn() as c:
            c.executescript(script)
            # Lightweight migration for databases created before the claim column existed.
            if self.backend == "postgresql":
                c.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS claim_hash TEXT")
                c.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS redownload_hash TEXT")
                c.execute("ALTER TABLE orders ADD COLUMN IF NOT EXISTS redownload_expires_at TEXT")
            else:
                cols = {r["name"] for r in c.execute("PRAGMA table_info(orders)").fetchall()}
                if "claim_hash" not in cols:
                    c.execute("ALTER TABLE orders ADD COLUMN claim_hash TEXT")
                if "redownload_hash" not in cols:
                    c.execute("ALTER TABLE orders ADD COLUMN redownload_hash TEXT")
                if "redownload_expires_at" not in cols:
                    c.execute("ALTER TABLE orders ADD COLUMN redownload_expires_at TEXT")

    # ------------------------------------------------------------------ orders

    def create_order(self, tier: str, provider: str) -> dict:
        t = TIERS[tier]
        oid = "ord_" + secrets.token_hex(8)
        # One-time claim code: the browser keeps it from /api/checkout and presents it to
        # /api/checkout/claim after a live payment so the pass token can be delivered to the
        # browser that paid (cookies cannot be set from a webhook). Only its hash is stored.
        claim_code = "clm_" + secrets.token_urlsafe(24)
        with self.lock, self._conn() as c:
            c.execute(
                "INSERT INTO orders (id, tier, amount_cents, currency, provider, status, created_at, claim_hash) "
                "VALUES (?,?,?,?,?,?,?,?)",
                (oid, tier, t["price_cents"], "USD", provider, "pending", _iso(_now()), hash_token(claim_code)),
            )
        order = self.get_order(oid)
        order["claim_code"] = claim_code
        return order

    def claim_pass_token(self, order_id: str, claim_code: str):
        """Exchange the browser's one-time claim code for a fresh pass token (single use).

        The webhook creates the pass row without a raw token (it has no browser context to hand
        it to), so the first successful claim rotates token_hash and returns the new raw token.
        """
        if not order_id or not claim_code:
            return None
        with self.lock, self._conn() as c:
            r = c.execute("SELECT * FROM orders WHERE id=?", (order_id,)).fetchone()
            if not r:
                return None
            order = dict(r)
            if order["status"] not in ("paid", "sandbox_paid"):
                return None
            if order["provider"] == "demo":
                return None
            stored = order.get("claim_hash") or ""
            if not stored or not hmac.compare_digest(stored, hash_token(claim_code)):
                return None
            p = c.execute("SELECT * FROM passes WHERE order_id=?", (order_id,)).fetchone()
            if not p:
                return None
            token = "pd_" + secrets.token_urlsafe(24)
            c.execute("UPDATE passes SET token_hash=? WHERE id=?", (hash_token(token), p["id"]))
            c.execute("UPDATE orders SET claim_hash=NULL WHERE id=?", (order_id,))
            return token

    REDOWNLOAD_DAYS = 90

    def issue_redownload_token(self, order_id: str, days: int = 90):
        """Create a 90-day re-download token for a paid order and return the raw token once.

        Only its SHA-256 hash and expiry are stored on the order. The link lets the buyer
        restore their pass cookie (same pass, same credits) on any device without an account.
        """
        if not order_id:
            return None
        token = "rdl_" + secrets.token_urlsafe(24)
        exp = _iso(_now() + timedelta(days=days or self.REDOWNLOAD_DAYS))
        with self.lock, self._conn() as c:
            r = c.execute("SELECT id, status FROM orders WHERE id=?", (order_id,)).fetchone()
            if not r or r["status"] not in ("paid", "sandbox_paid"):
                return None
            c.execute("UPDATE orders SET redownload_hash=?, redownload_expires_at=? WHERE id=?",
                      (hash_token(token), exp, order_id))
        return token

    def redownload_pass_token(self, token: str):
        """Exchange a valid 90-day re-download token for a fresh pass token on the same pass.

        Returns (status, payload): 'ok' (payload has order + pass_token), 'invalid',
        'expired' or 'not_paid'. Credits and expiry of the pass are untouched — only the
        browser cookie token is rotated to the new one.
        """
        if not token:
            return "invalid", None
        h = hash_token(token)
        with self.lock, self._conn() as c:
            r = c.execute("SELECT * FROM orders WHERE redownload_hash=?", (h,)).fetchone()
            if not r:
                return "invalid", None
            order = dict(r)
            if order["status"] not in ("paid", "sandbox_paid"):
                return "not_paid", order
            exp = _parse(order.get("redownload_expires_at") or "")
            if not exp or _now() >= exp:
                return "expired", order
            p = c.execute("SELECT * FROM passes WHERE order_id=?", (order["id"],)).fetchone()
            if not p:
                return "invalid", order
            new_token = "pd_" + secrets.token_urlsafe(24)
            c.execute("UPDATE passes SET token_hash=? WHERE id=?", (hash_token(new_token), p["id"]))
            return "ok", {"order": order, "pass_token": new_token, "expires_at": order.get("redownload_expires_at")}

    def get_order(self, oid: str):
        with self.lock, self._conn() as c:
            r = c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
            return dict(r) if r else None

    def update_order(self, oid: str, **fields):
        if not fields:
            return
        cols = ", ".join("%s=?" % k for k in fields)
        vals = list(fields.values()) + [oid]
        with self.lock, self._conn() as c:
            c.execute("UPDATE orders SET %s WHERE id=?" % cols, vals)

    def complete_order(self, oid: str, provider_ref: str | None = None, paid: bool = True):
        """Mark an order paid and issue its pass exactly once. Returns (order, pass_row, raw_token)."""
        with self.lock, self._conn() as c:
            r = c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone()
            if not r:
                return None, None, None
            order = dict(r)
            if order["status"] in ("paid", "sandbox_paid"):
                # idempotent: return the pass issued for this order with no new token
                p = c.execute("SELECT * FROM passes WHERE order_id=?", (oid,)).fetchone()
                return order, (dict(p) if p else None), None
            tier = TIERS.get(order["tier"])
            if not tier:
                return order, None, None
            now = _now()
            status = "paid" if paid else "pending"
            if order["provider"] == "demo":
                status = "sandbox_paid"
            c.execute("UPDATE orders SET status=?, paid_at=?, provider_ref=COALESCE(?, provider_ref) WHERE id=?",
                      (status, _iso(now), provider_ref, oid))
            token = "pd_" + secrets.token_urlsafe(24)
            expires = _iso(now + timedelta(days=tier["valid_days"])) if tier.get("valid_days") else None
            cur = c.execute(
                "INSERT INTO passes (token_hash, tier, credits, unlimited, expires_at, order_id, created_at) VALUES (?,?,?,?,?,?,?)",
                (hash_token(token), tier["id"], tier["credits"], 1 if tier["unlimited"] else 0, expires, oid, _iso(now)),
            )
            pid = cur.lastrowid
            order = dict(c.execute("SELECT * FROM orders WHERE id=?", (oid,)).fetchone())
            prow = dict(c.execute("SELECT * FROM passes WHERE id=?", (pid,)).fetchone())
            return order, prow, token

    def complete_order_by_provider_ref(self, provider_ref: str, provider: str):
        with self.lock, self._conn() as c:
            r = c.execute("SELECT id FROM orders WHERE provider_ref=? AND provider=?", (provider_ref, provider)).fetchone()
            if r:
                return self.complete_order(r["id"])
        return None, None, None

    # ------------------------------------------------------------------ passes

    def get_pass_by_token(self, token: str):
        if not token:
            return None
        with self.lock, self._conn() as c:
            r = c.execute("SELECT * FROM passes WHERE token_hash=?", (hash_token(token),)).fetchone()
            return dict(r) if r else None

    def pass_info(self, token: str | None):
        p = self.get_pass_by_token(token or "")
        if not p:
            return {"active": False}
        now = _now()
        exp = _parse(p["expires_at"])
        expired = bool(exp and now >= exp)
        unlimited = bool(p["unlimited"])
        active = (not expired) and (unlimited or (p["credits"] or 0) > 0)
        return {
            "active": active,
            "tier": p["tier"],
            "tier_name": TIERS.get(p["tier"], {}).get("name", p["tier"]),
            "unlimited": unlimited,
            "credits_remaining": None if unlimited else int(p["credits"] or 0),
            "expires_at": p["expires_at"],
            "expired": expired,
            "status": "active" if active else ("expired" if expired else "used"),
        }

    # ------------------------------------------------------------------ metrics

    def bump_metric(self, event: str, source: str = "direct", day: str | None = None,
                    amount: int = 1) -> bool:
        """Increment one (day, event, source) counter. Never raises.

        Only aggregate integers are stored — no IP, cookie, UA or fingerprint.
        """
        day = (day or utc_day()).strip()[:10]
        event = (event or "").strip().lower()[:32] or "unknown"
        source = (source or "direct").strip().lower()[:32] or "direct"
        try:
            amount = int(amount)
        except (TypeError, ValueError):
            amount = 1
        try:
            with self.lock, self._conn() as c:
                c.execute(
                    """INSERT INTO daily_metrics (day, event, source, count) VALUES (?,?,?,?)
                       ON CONFLICT (day, event, source)
                       DO UPDATE SET count = daily_metrics.count + ?""",
                    (day, event, source, amount, amount),
                )
            return True
        except Exception:
            return False

    def record_visitor(self, visitor_hash: str, source: str = "direct", day: str | None = None) -> bool:
        """Insert one (day, visitor_hash) row per UTC day. Returns True only when newly inserted.

        Only a 64-char hex digest is stored — never an IP address or user agent. The
        first source that brought that visitor that day wins (ON CONFLICT DO NOTHING).
        """
        day = (day or utc_day()).strip()[:10]
        digest = (visitor_hash or "").strip().lower()[:64]
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            return False
        source = (source or "direct").strip().lower()[:32] or "direct"
        try:
            with self.lock, self._conn() as c:
                cur = c.execute(
                    "INSERT INTO daily_visitors (day, visitor_hash, source, first_seen_at) VALUES (?,?,?,?)\n"
                    "               ON CONFLICT (day, visitor_hash) DO NOTHING",
                    (day, digest, source, _iso(_now())),
                )
                return int(getattr(cur, "rowcount", 0) or 0) == 1
        except Exception:
            return False

    def metrics_snapshot(self, days: int = 14, now: datetime | None = None) -> dict:
        """Aggregate traffic metrics for the admin API (UTC days, no personal data)."""
        now_dt = (now or _now()).astimezone(timezone.utc)
        today = now_dt.strftime("%Y-%m-%d")
        try:
            days = max(1, min(int(days), 90))
        except (TypeError, ValueError):
            days = 14
        day_keys = [(now_dt - timedelta(days=days - 1 - i)).strftime("%Y-%m-%d") for i in range(days)]
        start_day = day_keys[0]

        with self.lock, self._conn() as c:
            window_rows = c.execute(
                "SELECT day, event, SUM(count) AS c FROM daily_metrics WHERE day >= ? GROUP BY day, event",
                (start_day,),
            ).fetchall()
            total_rows = c.execute(
                "SELECT event, SUM(count) AS c FROM daily_metrics GROUP BY event"
            ).fetchall()
            source_rows = c.execute(
                "SELECT source, SUM(count) AS c FROM daily_metrics WHERE event = ? "
                "GROUP BY source ORDER BY SUM(count) DESC, source ASC",
                ("landing_view",),
            ).fetchall()
            dieline_source_rows = c.execute(
                "SELECT source, SUM(count) AS c FROM daily_metrics WHERE event = ? "
                "GROUP BY source ORDER BY SUM(count) DESC, source ASC",
                ("dieline_view",),
            ).fetchall()
            visitor_window_rows = c.execute(
                "SELECT day, COUNT(*) AS c FROM daily_visitors WHERE day >= ? GROUP BY day",
                (start_day,),
            ).fetchall()
            visitor_total = int(c.execute("SELECT COUNT(*) AS c FROM daily_visitors").fetchone()["c"] or 0)
            visitor_source_rows = c.execute(
                "SELECT source, COUNT(*) AS c FROM daily_visitors GROUP BY source "
                "ORDER BY COUNT(*) DESC, source ASC"
            ).fetchall()
            paid_total = int(c.execute("SELECT COUNT(*) AS c FROM orders WHERE status='paid'").fetchone()["c"] or 0)
            paid_window = int(c.execute(
                "SELECT COUNT(*) AS c FROM orders WHERE status='paid' AND paid_at >= ?", (start_day,)
            ).fetchone()["c"] or 0)
            paid_tier_rows = c.execute(
                "SELECT tier, COUNT(*) AS c FROM orders WHERE status='paid' GROUP BY tier ORDER BY tier ASC"
            ).fetchall()
            dim_page_rows = c.execute(
                "SELECT event, source, SUM(count) AS c FROM daily_metrics "
                "WHERE event IN ('dim_calc_completed', 'dim_open_optimal_dieline') GROUP BY event, source"
            ).fetchall()
            revenue_cents = int(c.execute(
                "SELECT COALESCE(SUM(amount_cents), 0) AS s FROM orders WHERE status='paid'"
            ).fetchone()["s"] or 0)

        daily = {
            d: {"day": d, "landing_views": 0, "unique_visitors": 0, "dieline_views": 0,
                "paywall_opens": 0, "checkout_starts": 0, "paid_exports": 0,
                "dim_calc_completed": 0, "dim_open_optimal_dieline": 0}
            for d in day_keys
        }
        today_counts = {field: 0 for field in METRIC_FIELDS}
        window_totals = {field: 0 for field in METRIC_FIELDS}
        for row in window_rows:
            field = METRIC_EVENT_FIELDS.get(row["event"])
            if not field:
                continue
            count = int(row["c"] or 0)
            day = row["day"]
            window_totals[field] += count
            if day in daily:
                daily[day][field] += count
            if day == today:
                today_counts[field] += count

        today_visitors = 0
        for row in visitor_window_rows:
            count = int(row["c"] or 0)
            day = row["day"]
            if day in daily:
                daily[day]["unique_visitors"] = count
            if day == today:
                today_visitors = count

        totals = {field: 0 for field in METRIC_FIELDS}
        for row in total_rows:
            field = METRIC_EVENT_FIELDS.get(row["event"])
            if field:
                totals[field] += int(row["c"] or 0)

        def _rate_pct(num: int, den: int):
            return round(num / den * 100.0, 1) if den else None

        dim_calc = window_totals["dim_calc_completed"]
        dim_open = window_totals["dim_open_optimal_dieline"]
        # Page breakdown (2026-12-28): source labels look like "calculator-direct" / "home-internal"
        # when the client sent a page tag; older rows (no tag) count under "other".
        dim_by_page = {ev: {tag: 0 for tag in CLIENT_EVENT_PAGE_TAGS + ("other",)}
                       for ev in ("dim_calc_completed", "dim_open_optimal_dieline")}
        for row in dim_page_rows:
            src = str(row["source"] or "")
            bucket = "other"
            if "-" in src:
                tag = src.split("-", 1)[0]
                if tag in CLIENT_EVENT_PAGE_TAGS:
                    bucket = tag
            dim_by_page[row["event"]][bucket] += int(row["c"] or 0)
        dim_funnel = {
            "window_days": days,
            "dim_calc_completed": dim_calc,
            "dim_open_optimal_dieline": dim_open,
            "calc_by_page": dim_by_page["dim_calc_completed"],
            "open_by_page": dim_by_page["dim_open_optimal_dieline"],
            "paid_orders_in_window": paid_window,
            "calc_to_open_pct": _rate_pct(dim_open, dim_calc),
            "open_to_paid_pct": _rate_pct(paid_window, dim_open),
            "calc_to_paid_pct": _rate_pct(paid_window, dim_calc),
            "stop_go_rule": ("7-day validation: at 100 user-triggered DIM calculations, 0 paid orders = "
                             "the wedge is wrong (rework price/target); 3+ paid orders = scale DIM SEO."),
        }

        return {
            "today": today,
            "generated_at": now_dt.isoformat(timespec="seconds"),
            "days": days,
            "totals": totals,
            "window_totals": window_totals,
            "today_counts": today_counts,
            "dim_funnel": dim_funnel,
            "unique_visitors": {
                "today": today_visitors,
                "total": visitor_total,
                "by_source": {row["source"]: int(row["c"] or 0) for row in visitor_source_rows},
            },
            "referrer_sources": {row["source"]: int(row["c"] or 0) for row in source_rows},
            "dieline_sources": {row["source"]: int(row["c"] or 0) for row in dieline_source_rows},
            "paid_orders": {
                "total": paid_total,
                "in_window": paid_window,
                "by_tier": {row["tier"]: int(row["c"] or 0) for row in paid_tier_rows},
                "revenue_usd_cents": revenue_cents,
            },
            "daily": [daily[d] for d in day_keys],
            "note": UNIQUE_VISITORS_NOTE,
        }

    def authorize_export(self, token: str | None, design_sig: str):
        """Check / spend one credit. Returns (ok, code, info)."""
        p = self.get_pass_by_token(token or "")
        if not p:
            return False, "no_pass", None
        now = _now()
        exp = _parse(p["expires_at"])
        if exp and now >= exp:
            return False, "pass_expired", self.pass_info(token)
        with self.lock, self._conn() as c:
            if p["unlimited"]:
                return True, "unlimited", self.pass_info(token)
            hit = c.execute("SELECT 1 FROM unlocks WHERE pass_id=? AND design_sig=?", (p["id"], design_sig)).fetchone()
            if hit:
                return True, "already_unlocked", self.pass_info(token)
            if (p["credits"] or 0) <= 0:
                return False, "no_credits", self.pass_info(token)
            c.execute("UPDATE passes SET credits = credits - 1 WHERE id=? AND credits > 0", (p["id"],))
            c.execute("INSERT OR IGNORE INTO unlocks (pass_id, design_sig, created_at) VALUES (?,?,?)",
                      (p["id"], design_sig, _iso(now)))
        return True, "credit_spent", self.pass_info(token)

    # ------------------------------------------------------------------ reviews
    # Customer-submitted reviews + real photos (POST /reviews → status='pending'). Nothing is
    # public until an admin approves it; the photo binary lives in the database (BLOB on SQLite,
    # BYTEA on PostgreSQL) so it survives Render restarts/redeploys.

    REVIEW_META_COLS = (
        "id, created_at, status, lang, box_slug, box_label, rating, body, display_name, email, "
        "photo_public, photo_mime, photo_w, photo_h, photo_sha256, reviewed_at, "
        "(photo_bytes IS NOT NULL) AS has_photo"
    )

    def create_review(self, *, lang: str = "en", box_slug: str = "", box_label: str = "",
                      rating=None, body: str = "", display_name: str = "", email: str = "",
                      photo_public: int = 0, photo: dict | None = None) -> int:
        """Insert a pending review. `photo` = {mime, bytes, w, h, sha256} or None."""
        ph = photo or {}
        with self.lock, self._conn() as c:
            cur = c.execute(
                "INSERT INTO reviews (created_at, status, lang, box_slug, box_label, rating, body, "
                "display_name, email, photo_public, photo_mime, photo_w, photo_h, photo_bytes, photo_sha256) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (_iso(_now()), "pending", lang, box_slug or None, box_label or None,
                 rating, body, display_name or None, email or None, 1 if photo_public else 0,
                 ph.get("mime"), ph.get("w"), ph.get("h"), ph.get("bytes"), ph.get("sha256")),
            )
            return int(cur.lastrowid)

    def list_reviews(self, status: str | None = None, limit: int = 100) -> list[dict]:
        """Admin list — metadata only (never the photo bytes), newest first."""
        limit = max(1, min(int(limit or 100), 500))
        sql = "SELECT " + self.REVIEW_META_COLS + " FROM reviews"
        params: tuple = ()
        if status:
            sql += " WHERE status = ?"
            params = (status,)
        sql += " ORDER BY id DESC LIMIT ?"
        with self.lock, self._conn() as c:
            rows = [dict(r) for r in c.execute(sql, params + (limit,)).fetchall()]
        for r in rows:
            r["has_photo"] = bool(r.get("has_photo"))
            r["photo_public"] = bool(r.get("photo_public"))
        return rows

    def get_review(self, rid: int, with_photo: bool = False) -> dict | None:
        cols = self.REVIEW_META_COLS + (", photo_bytes" if with_photo else "")
        with self.lock, self._conn() as c:
            row = c.execute("SELECT " + cols + " FROM reviews WHERE id = ?", (int(rid),)).fetchone()
        if row is None:
            return None
        r = dict(row)
        r["has_photo"] = bool(r.get("has_photo"))
        r["photo_public"] = bool(r.get("photo_public"))
        if with_photo and r.get("photo_bytes") is not None and not isinstance(r["photo_bytes"], (bytes, bytearray)):
            r["photo_bytes"] = bytes(r["photo_bytes"])
        return r

    def public_reviews(self, limit: int = 60) -> list[dict]:
        """Approved reviews for the public gallery — no email, no private (unconsented) photos."""
        limit = max(1, min(int(limit or 60), 200))
        sql = ("SELECT id, created_at, reviewed_at, lang, box_slug, box_label, rating, body, "
               "display_name, photo_public, photo_mime, photo_w, photo_h, "
               "(photo_bytes IS NOT NULL) AS has_photo "
               "FROM reviews WHERE status = 'approved' ORDER BY reviewed_at DESC, id DESC LIMIT ?")
        with self.lock, self._conn() as c:
            rows = [dict(r) for r in c.execute(sql, (limit,)).fetchall()]
        for r in rows:
            r["has_photo"] = bool(r.get("has_photo"))
            r["photo_public"] = bool(r.get("photo_public"))
        return rows

    def get_review_photo(self, rid: int) -> dict | None:
        """Photo bytes + visibility flags for one review (caller decides public vs admin)."""
        with self.lock, self._conn() as c:
            row = c.execute(
                "SELECT id, status, photo_public, photo_mime, photo_bytes FROM reviews WHERE id = ?",
                (int(rid),),
            ).fetchone()
        if row is None:
            return None
        r = dict(row)
        if r.get("photo_bytes") is not None and not isinstance(r["photo_bytes"], (bytes, bytearray)):
            r["photo_bytes"] = bytes(r["photo_bytes"])
        r["photo_public"] = bool(r.get("photo_public"))
        return r

    def set_review_status(self, rid: int, status: str) -> bool:
        """Approve or reject a pending review. Returns False when the id does not exist."""
        if status not in ("approved", "rejected", "pending"):
            raise ValueError("bad review status")
        with self.lock, self._conn() as c:
            cur = c.execute("UPDATE reviews SET status = ?, reviewed_at = ? WHERE id = ?",
                            (status, _iso(_now()) if status != "pending" else None, int(rid)))
            return (cur.rowcount or 0) > 0

    def delete_review(self, rid: int) -> bool:
        with self.lock, self._conn() as c:
            cur = c.execute("DELETE FROM reviews WHERE id = ?", (int(rid),))
            return (cur.rowcount or 0) > 0
