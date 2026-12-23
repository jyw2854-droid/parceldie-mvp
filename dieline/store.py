"""Tiny SQLite store for ParcelDie orders and one-time passes.

Privacy: design inputs are never stored — only a one-way SHA-256 design signature is kept so a
purchased dieline can be re-downloaded in its other formats without spending a second credit.
"""
from __future__ import annotations

import hashlib
import os
import secrets
import sqlite3
import threading
from datetime import datetime, timedelta, timezone

TIERS = {
    "single": {
        "id": "single", "name": "Single Dieline Pass", "price": "$7", "price_cents": 700,
        "credits": 1, "unlimited": False, "valid_days": None,
        "tagline": "1 dieline · SVG + PDF + DXF + AI (PDF)", "per": "one box design, all formats (SVG, PDF, DXF, AI)",
        "note": "One-time payment. No auto-renewal.",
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
                """
            )

    # ------------------------------------------------------------------ orders

    def create_order(self, tier: str, provider: str) -> dict:
        t = TIERS[tier]
        oid = "ord_" + secrets.token_hex(8)
        with self.lock, self._conn() as c:
            c.execute(
                "INSERT INTO orders (id, tier, amount_cents, currency, provider, status, created_at) VALUES (?,?,?,?,?,?,?)",
                (oid, tier, t["price_cents"], "USD", provider, "pending", _iso(_now())),
            )
        return self.get_order(oid)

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
