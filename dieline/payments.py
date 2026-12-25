"""One-time checkout adapter: Paddle Billing / Stripe Checkout + an explicit sandbox (demo) mode.

Nothing here auto-renews: every tier is a single payment.
When no live provider keys are configured the app runs in clearly labelled DEMO / SANDBOX mode
and never claims a real charge happened.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time

import requests

from . import store as st

TIER_PRICE_ENV = {
    "single": ("PADDLE_PRICE_SINGLE", "STRIPE_PRICE_SINGLE"),
    "pack5": ("PADDLE_PRICE_PACK5", "STRIPE_PRICE_PACK5"),
    "day30": ("PADDLE_PRICE_DAY30", "STRIPE_PRICE_DAY30"),
}


class PaymentConfig:
    def __init__(self, env=None):
        env = env or os.environ
        self.demo = env.get("PARCELDIE_DEMO_CHECKOUT", "1") != "0"
        self.paddle_key = env.get("PADDLE_API_KEY", "").strip()
        self.paddle_env = (env.get("PADDLE_ENVIRONMENT", "sandbox").strip().lower() or "sandbox")
        if self.paddle_env in ("production", "prod"):
            self.paddle_env = "live"
        self.paddle_client_token = env.get("PADDLE_CLIENT_TOKEN", "").strip()
        self.paddle_webhook_secret = env.get("PADDLE_WEBHOOK_SECRET", "").strip()
        self.stripe_key = env.get("STRIPE_SECRET_KEY", "").strip()
        self.stripe_webhook_secret = env.get("STRIPE_WEBHOOK_SECRET", "").strip()
        self.paddle_prices = {t: env.get(p, "").strip() for t, (p, _) in TIER_PRICE_ENV.items()}
        self.stripe_prices = {t: env.get(s, "").strip() for t, (_, s) in TIER_PRICE_ENV.items()}
        self.provider = None
        # Paddle goes live only when cart creation (API key + all three price IDs) AND pass
        # delivery (webhook signing secret) are configured. Anything less fails closed: the app
        # stays in labelled demo mode (or refuses checkout when PARCELDIE_DEMO_CHECKOUT=0)
        # rather than taking money it could not fulfil.
        if self.paddle_key and all(self.paddle_prices.values()) and self.paddle_webhook_secret:
            self.provider = "paddle"
        elif self.stripe_key and all(self.stripe_prices.values()) and self.stripe_webhook_secret:
            self.provider = "stripe"

    def paddle_status(self):
        """Boolean readiness flags only — never the secret values themselves."""
        return {
            "api_key": bool(self.paddle_key),
            "client_token": bool(self.paddle_client_token),
            "webhook_secret": bool(self.paddle_webhook_secret),
            "environment": self.paddle_env,
            "prices": {t: bool(self.paddle_prices.get(t)) for t in TIER_PRICE_ENV},
        }

    @property
    def mode_label(self):
        if self.provider == "paddle":
            return "Paddle Billing (%s)" % self.paddle_env
        if self.provider == "stripe":
            return "Stripe Checkout"
        return "Demo / Sandbox Checkout"

    def public_config(self):
        return {
            "provider": self.provider,
            "demo": self.demo and self.provider is None,
            "mode_label": self.mode_label,
            "paddle_client_token": self.paddle_client_token if self.provider == "paddle" else "",
            "paddle_environment": self.paddle_env if self.provider == "paddle" else "",
        }


class CheckoutError(Exception):
    def __init__(self, code, message, status=400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def start_checkout(cfg: PaymentConfig, store: st.Store, tier: str, base_url: str, sandbox_flag: bool):
    if tier not in st.TIERS:
        raise CheckoutError("bad_tier", "Unknown plan.")
    if cfg.provider == "paddle":
        order = store.create_order(tier, "paddle")
        url = _paddle_create_transaction(cfg, order, base_url)
        return {"mode": "live", "provider": "paddle", "order_id": order["id"], "checkout_url": url, "tier": tier,
                "amount_cents": order["amount_cents"], "claim_code": order.get("claim_code", "")}
    if cfg.provider == "stripe":
        order = store.create_order(tier, "stripe")
        url = _stripe_create_session(cfg, order, base_url)
        return {"mode": "live", "provider": "stripe", "order_id": order["id"], "checkout_url": url, "tier": tier,
                "amount_cents": order["amount_cents"], "claim_code": order.get("claim_code", "")}
    if not cfg.demo:
        raise CheckoutError("payments_not_configured", "Checkout is not configured on this deployment yet.", 503)
    if sandbox_flag is not True:
        raise CheckoutError("sandbox_flag_required",
                            "Demo mode requires an explicit sandbox flag (automated tests / local review only).", 400)
    order = store.create_order(tier, "demo")
    return {
        "mode": "sandbox", "provider": "demo", "order_id": order["id"], "tier": tier,
        "amount_cents": order["amount_cents"], "currency": "USD",
        "notice": "DEMO / SANDBOX CHECKOUT — no real payment is processed and no card is charged.",
    }


def claim_pass(cfg: PaymentConfig, store: st.Store, order_id: str, claim_code: str):
    """Deliver the pass for a live-paid order to the browser that paid, exactly once.

    The payment webhook creates the pass; this exchanges the one-time claim code returned by
    /api/checkout for a fresh pass token (and the route sets the pass cookie). Before the webhook
    arrives it answers ready=false so the page can keep polling.
    """
    order = store.get_order(order_id or "")
    if not order or not claim_code:
        raise CheckoutError("not_found", "Order not found.", 404)
    if order.get("provider") == "demo":
        raise CheckoutError("not_found", "Order not found.", 404)
    stored = order.get("claim_hash") or ""
    if stored and not hmac.compare_digest(stored, st.hash_token(claim_code)):
        raise CheckoutError("invalid_claim", "Invalid claim code for this order.", 403)
    status = order.get("status")
    if status == "pending":
        return {"ok": True, "ready": False, "order_id": order_id, "status": status}
    if status in ("paid", "sandbox_paid"):
        if not stored:
            # hash cleared by the first successful claim (single use)
            raise CheckoutError("already_claimed",
                                "This order's pass was already delivered to a browser. Contact support with your order ID.", 409)
        token = store.claim_pass_token(order_id, claim_code)
        if not token:
            raise CheckoutError("already_claimed",
                                "This order's pass was already delivered to a browser. Contact support with your order ID.", 409)
        out = {"ok": True, "ready": True, "order_id": order_id, "status": status,
               "pass_token": token, "pass": store.pass_info(token)}
        rdl = store.issue_redownload_token(order_id)
        if rdl:
            out["redownload_token"] = rdl
            out["redownload_days"] = store.REDOWNLOAD_DAYS
        return out
    raise CheckoutError("order_failed", "This order is not payable (status: %s)." % status, 409)


def complete_sandbox(cfg: PaymentConfig, store: st.Store, order_id: str):
    if cfg.provider is not None or not cfg.demo:
        raise CheckoutError("sandbox_disabled", "Sandbox checkout is not enabled on this deployment.", 403)
    order = store.get_order(order_id or "")
    if not order or order["provider"] != "demo":
        raise CheckoutError("not_found", "Sandbox order not found.", 404)
    if order["status"] != "pending":
        raise CheckoutError("already_completed", "This sandbox order was already completed.", 409)
    order, prow, token = store.complete_order(order_id, provider_ref="sandbox", paid=False)
    out = {"ok": True, "mode": "sandbox", "order_id": order_id, "status": order["status"],
           "pass_token": token, "pass": store.pass_info(token),
           "notice": "Sandbox payment simulated — no real charge was made."}
    rdl = store.issue_redownload_token(order_id)
    if rdl:
        out["redownload_token"] = rdl
        out["redownload_days"] = store.REDOWNLOAD_DAYS
    return out


# --------------------------------------------------------------------------- Paddle


def _paddle_base(cfg):
    return "https://sandbox-api.paddle.com" if cfg.paddle_env != "live" else "https://api.paddle.com"


def _paddle_create_transaction(cfg, order, base_url):
    price_id = cfg.paddle_prices.get(order["tier"])
    headers = {"Authorization": "Bearer %s" % cfg.paddle_key, "Content-Type": "application/json"}
    body = {
        "items": [{"price_id": price_id, "quantity": 1}],
        "custom_data": {"order_id": order["id"], "tier": order["tier"]},
        "checkout": {"url": base_url + "/thanks?order=" + order["id"]},
    }
    try:
        r = requests.post(_paddle_base(cfg) + "/transactions", headers=headers, json=body, timeout=20)
        data = r.json()
    except Exception as e:  # network / parse
        store_update_failed(order["id"])
        raise CheckoutError("provider_error", "Could not reach Paddle: %s" % str(e)[:120], 502)
    if r.status_code >= 400:
        store_update_failed(order["id"])
        raise CheckoutError("provider_error", "Paddle rejected the checkout: %s" % (data.get("error", {}).get("detail") or r.status_code), 502)
    d = data.get("data", {})
    txn_id = d.get("id")
    store_provider_ref(order["id"], txn_id)
    # Phase 5 / T30: always hand back the Paddle.js overlay token (transaction id) so checkout
    # opens OVER the generator page. Closing the Paddle window then stays on the page with the
    # exact dimensions/board intact and never redirects to /thanks before payment.
    return "paddle-overlay:" + str(txn_id)


def _stripe_create_session(cfg, order, base_url):
    price_id = cfg.stripe_prices.get(order["tier"])
    headers = {"Authorization": "Bearer %s" % cfg.stripe_key}
    form = {
        "mode": "payment",
        "line_items[0][price]": price_id,
        "line_items[0][quantity]": "1",
        "success_url": base_url + "/thanks?order=" + order["id"] + "&session_id={CHECKOUT_SESSION_ID}",
        "cancel_url": base_url + "/pricing?cancelled=1",
        "client_reference_id": order["id"],
        "metadata[order_id]": order["id"],
        "metadata[tier]": order["tier"],
    }
    try:
        r = requests.post("https://api.stripe.com/v1/checkout/sessions", headers=headers, data=form, timeout=20)
        data = r.json()
    except Exception as e:
        store_update_failed(order["id"])
        raise CheckoutError("provider_error", "Could not reach Stripe: %s" % str(e)[:120], 502)
    if r.status_code >= 400:
        store_update_failed(order["id"])
        raise CheckoutError("provider_error", "Stripe rejected the checkout: %s" % (data.get("error", {}).get("message") or r.status_code), 502)
    store_provider_ref(order["id"], data.get("id"))
    return data.get("url")


def store_update_failed(oid):
    # marked in the order row, never silently ignored
    try:
        from flask import current_app
        st_app = current_app
        store = st_app.config.get("_PARCELDIE_STORE")
        if store:
            store.update_order(oid, status="provider_failed")
    except Exception:
        pass


def store_provider_ref(oid, ref):
    try:
        from flask import current_app
        store = current_app.config.get("_PARCELDIE_STORE")
        if store:
            store.update_order(oid, provider_ref=ref)
    except Exception:
        pass


# --------------------------------------------------------------------------- webhooks


def verify_paddle_signature(secret: str, header: str, raw_body: bytes, tolerance_s: int = 300):
    if not secret or not header:
        return False
    parts = {}
    for kv in header.split(";"):
        if "=" in kv:
            k, v = kv.split("=", 1)
            parts.setdefault(k.strip(), v.strip())
    ts = parts.get("ts")
    h1 = parts.get("h1")
    if not ts or not h1:
        return False
    try:
        if abs(time.time() - int(ts)) > tolerance_s:
            return False
    except ValueError:
        return False
    signed = (ts + ":").encode("utf-8") + raw_body
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return hmac.compare_digest(digest, h1)


def verify_stripe_signature(secret: str, header: str, raw_body: bytes, tolerance_s: int = 300):
    if not secret or not header:
        return False
    ts = None
    sigs = []
    for kv in header.split(","):
        if "=" in kv:
            k, v = kv.split("=", 1)
            if k.strip() == "t":
                ts = v.strip()
            elif k.strip() == "v1":
                sigs.append(v.strip())
    if not ts or not sigs:
        return False
    try:
        if abs(time.time() - int(ts)) > tolerance_s:
            return False
    except ValueError:
        return False
    signed = ts.encode("utf-8") + b"." + raw_body
    digest = hmac.new(secret.encode("utf-8"), signed, hashlib.sha256).hexdigest()
    return any(hmac.compare_digest(digest, s) for s in sigs)


def handle_paddle_event(store: st.Store, event: dict):
    etype = str(event.get("event_type") or "").strip()
    data = event.get("data") if isinstance(event.get("data"), dict) else {}
    if etype in ("transaction.completed", "transaction.paid"):
        custom = data.get("custom_data") if isinstance(data.get("custom_data"), dict) else {}
        oid = custom.get("order_id")
        ref = data.get("id")
        if oid:
            order = store.get_order(oid)
            if order and order.get("provider") == "paddle":
                return store.complete_order(oid, provider_ref=ref, paid=True)
        if ref:
            # fallback: the transaction id was stored when the checkout was created
            return store.complete_order_by_provider_ref(ref, "paddle")
    return None, None, None


def handle_stripe_event(store: st.Store, event: dict):
    etype = event.get("type")
    obj = (event.get("data") or {}).get("object") or {}
    if etype in ("checkout.session.completed", "checkout.session.async_payment_succeeded"):
        oid = obj.get("client_reference_id") or (obj.get("metadata") or {}).get("order_id")
        if oid:
            return store.complete_order(oid, provider_ref=obj.get("id"), paid=True)
        if obj.get("id"):
            return store.complete_order_by_provider_ref(obj.get("id"), "stripe")
    return None, None, None
