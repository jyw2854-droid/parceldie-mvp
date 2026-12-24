"""Tiny SQLite store for ParcelDie orders and one-time passes.

Privacy: design inputs are never stored — only a one-way SHA-256 design signature is kept so a
purchased dieline can be re-downloaded in its other formats without spending a second credit.
"""
from __future__ import annotations

import hashlib
import hmac
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

TIERS = {
    "single": {
        "id": "single", "name": "Single Dieline Pass", "price": "$5", "price_cents": 500,
        # Launch Event (2026-12-24 through 2027-01-24): $5 instead of the regular $7.
        # On 2027-01-24 switch PADDLE_PRICE_SINGLE back to the preserved $7 price
        # (pri_01mak925vys8r1ywvyvd4wng6x) and restore price/price_cents to $7 / 700 here.
        "regular_price": "$7", "regular_price_cents": 700,
        "launch_event": True, "launch_ends": "2027-01-24", "launch_ends_label": "Jan 24, 2027",
        "launch_badge": "Launch Event · Ends Jan 24, 2027",
        "credits": 1, "unlimited": False, "valid_days": None,
        "tagline": "Launch Event $5 (normally $7) · SVG + PDF + DXF + AI (PDF)", "per": "one box design, all formats (SVG, PDF, DXF, AI)",
        "note": "Launch Event price through Jan 24, 2027. One-time payment. No auto-renewal.",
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
}

# Client-facing engagement event names accepted by POST /api/metrics/event.
CLIENT_EVENT_NAMES = ("paywall_open",)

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
    "(including sandbox); paid_exports counts clean gated file downloads by an active pass holder."
)


class Store:
    def __init__(self, path: str):
        self.path = path
        self.lock = threading.RLock()
        d = os.path.dirname(os.path.abspath(path))
        if d:
            os.makedirs(d, exist_ok=True)

    def _conn(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        return c

    def init(self):
        with self.lock, self._conn() as c:
            c.executescript(
                """
                CREATE TABLE IF NOT EXISTS orders (
                    id TEXT PRIMARY KEY,
                    tier TEXT NOT NULL,
                    amount_cents INTEGER NOT NULL,
                    currency TEXT NOT NULL DEFAULT 'USD',
                    provider TEXT NOT NULL,
                    provider_ref TEXT,
                    status TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    paid_at TEXT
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
                """
            )
            # Lightweight migration for databases created before the claim column existed.
            cols = {r["name"] for r in c.execute("PRAGMA table_info(orders)").fetchall()}
            if "claim_hash" not in cols:
                c.execute("ALTER TABLE orders ADD COLUMN claim_hash TEXT")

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
            revenue_cents = int(c.execute(
                "SELECT COALESCE(SUM(amount_cents), 0) AS s FROM orders WHERE status='paid'"
            ).fetchone()["s"] or 0)

        daily = {
            d: {"day": d, "landing_views": 0, "unique_visitors": 0, "dieline_views": 0,
                "paywall_opens": 0, "checkout_starts": 0, "paid_exports": 0}
            for d in day_keys
        }
        today_counts = {field: 0 for field in METRIC_FIELDS}
        for row in window_rows:
            field = METRIC_EVENT_FIELDS.get(row["event"])
            if not field:
                continue
            count = int(row["c"] or 0)
            day = row["day"]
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

        return {
            "today": today,
            "generated_at": now_dt.isoformat(timespec="seconds"),
            "days": days,
            "totals": totals,
            "today_counts": today_counts,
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
