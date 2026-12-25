"""ParcelDie — Flask app: SEO pages, dieline JSON API, DIM optimizer API, exports and checkout."""
from __future__ import annotations

import hashlib
import hmac
import io
import json
import math
import mimetypes
import os
import re
import threading
import time
from datetime import datetime, timezone
from urllib.parse import urlencode

from flask import (Flask, Response, abort, g, jsonify, make_response, redirect, render_template,
                   request, url_for)

from dieline import dimweight as dw
from dieline import catalog_presets as cp
from dieline import costing as cost
from dieline import exporters as ex
from dieline import geometry as geo
from dieline import inserts as ins_mod
from dieline import metrics as mx
from dieline import nesting as nest
from dieline import payments as pay
from dieline import popularity as pop
from dieline import printkit as pk
from dieline import production_spec as spec
from dieline import reviews as rv
from dieline import store as st
from dieline import thumbs as th

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

BRAND = "ParcelDie"
TAGLINE = "Right-sized boxes, folded in your browser, owned for $5 once (Launch Event — normally $7)."

mimetypes.add_type("image/webp", ".webp")

app = Flask(__name__, template_folder="templates", static_folder="static")
app.config["MAX_CONTENT_LENGTH"] = 256 * 1024
app.config["JSON_SORT_KEYS"] = False
# Static files are requested with a content version (?v=...) so the browser can cache them
# for a week without ever serving stale CSS/JS after a deploy.
app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 7 * 24 * 3600


def _asset_version() -> str:
    """Short fingerprint of everything under static/ (file names + sizes + mtimes)."""
    h = hashlib.md5()
    root_dir = os.path.join(BASE_DIR, "static")
    for root, _dirs, files in os.walk(root_dir):
        for fn in sorted(files):
            p = os.path.join(root, fn)
            try:
                s = os.stat(p)
                h.update(os.path.relpath(p, root_dir).encode("utf-8"))
                h.update(str(int(s.st_mtime)).encode("ascii"))
                h.update(str(s.st_size).encode("ascii"))
            except OSError:
                continue
    return h.hexdigest()[:8]


ASSET_V = _asset_version()

# Studio-lit Three.js PBR WebP thumbnails baked offline (scripts/render_thumbs_pbr.py).
# Optional at runtime: when a file is missing the templates fall back to /thumb3d/<slug>.svg.
THUMB_PBR_DIR = os.path.join(BASE_DIR, "static", "thumbs_pbr")


def _pbr_thumb_url(rel):
    try:
        if os.path.exists(os.path.join(THUMB_PBR_DIR, rel + ".webp")):
            return "/static/thumbs_pbr/%s.webp" % rel
    except OSError:
        pass
    return None


def pbr_thumb(slug):
    """Best available 3D preview for a structure slug: PBR WebP if baked, else the SVG preview."""
    return _pbr_thumb_url(str(slug)) or ("/thumb3d/%s.svg" % slug)


def pbr_thumb_preset(slug):
    return _pbr_thumb_url("p/" + str(slug)) or ("/thumb3d/p/%s.svg" % slug)


DEFAULT_SUPPORT_EMAIL = "patandmat2854@gmail.com"
DEFAULT_SITE_URL = "https://parceldie.com"


def _resolve_support_email(env=None) -> str:
    env = os.environ if env is None else env
    return (env.get("PARCELDIE_SUPPORT_EMAIL") or "").strip() or DEFAULT_SUPPORT_EMAIL


def _resolve_site_url(env=None) -> str:
    env = os.environ if env is None else env
    return ((env.get("PARCELDIE_SITE_URL") or "").strip() or DEFAULT_SITE_URL).rstrip("/") or DEFAULT_SITE_URL


SUPPORT_EMAIL = _resolve_support_email()
SITE_URL = _resolve_site_url()

# Honest studio-rendered design mockups (static/mockups/*.webp). Shown with the label
# "Studio Render · Not a customer review" — never presented as customer photos or reviews.
STUDIO_MOCKUPS = [
    {"file": "mailer-box-kraft.webp", "slug": "mailer-box", "title": "Mailer Box · kraft botanical",
     "title_ko": "메일러 박스 · 크라프트 보태니컬", "note": "Corrugated mailer, botanical line art",
     "note_ko": "골판지 메일러 박스 · 보태니컬 라인 아트"},
    {"file": "gable-box-bakery.webp", "slug": "gable-box", "title": "Gable Box · bakery",
     "title_ko": "게이블 손잡이 박스 · 베이커리", "note": "Gable carry box with die-cut handle",
     "note_ko": "손잡이 일체형 베이커리 박스"},
    {"file": "magnetic-book-box-luxury.webp", "slug": "magnetic-book-box", "title": "Magnetic Book Box · luxury",
     "title_ko": "자석 책형 선물 박스 · 럭셔리", "note": "Magnetic flap rigid gift box",
     "note_ko": "자석 앞날개 선물 박스"},
    {"file": "tuck-end-skincare.webp", "slug": "tuck-end-carton", "title": "Reverse Tuck End · skincare",
     "title_ko": "리버스 텍 단상자 · 스킨케어", "note": "Skincare folding carton",
     "note_ko": "화장품 단상자"},
]

# Public layered sample downloads (/api/sample/<slug>-layered.svg|pdf). Genuine engine output.
# mailer-box is a snap-lock structure (no glue seam by design); tuck-end-carton is the glued
# companion sample so print shops can inspect the GLUE hatch layer too.
_SAMPLE_SPECS = {
    "mailer-box": {"L": "200", "W": "150", "H": "50", "board": "eflute", "bleed": "3"},
    "tuck-end-carton": {"L": "100", "W": "60", "H": "140", "board": "eflute", "bleed": "3"},
}
DB_PATH = os.environ.get("PARCELDIE_DB", os.path.join(BASE_DIR, "instance", "parceldie.db"))
COOKIE_SECURE = os.environ.get("PARCELDIE_COOKIE_SECURE", "0") == "1"
BEHIND_PROXY = os.environ.get("PARCELDIE_BEHIND_PROXY", "0") == "1"
COOKIE_NAME = "pd_pass"
# Language preference: ?lang=ko|en wins, otherwise this cookie decides. Set when the visitor opens
# /ko or any ?lang=ko link; cleared only by the EN switch / ?lang=en (30 days, SameSite=Lax).
LANG_COOKIE = "pd_lang"
LANG_COOKIE_AGE = 30 * 24 * 3600

STORE = st.Store(DB_PATH)
STORE.init()
app.config["_PARCELDIE_STORE"] = STORE
CFG = pay.PaymentConfig()


@app.teardown_appcontext
def _close_store_conn(_exc=None):
    """Release this request's reused PostgreSQL connection (no-op on SQLite)."""
    try:
        STORE.close_conn()
    except Exception:
        pass


# --------------------------------------------------------------------------- helpers

def _base_url() -> str:
    if SITE_URL:
        return SITE_URL
    return request.url_root.rstrip("/")


def _canonical_for_request() -> str:
    """Canonical URL for the current page: SITE_URL + path (query string stripped)."""
    path = request.path or "/"
    if path != "/" and path.endswith("/"):
        path = path.rstrip("/")
    return _base_url() + path


def _pass_token() -> str | None:
    tok = request.cookies.get(COOKIE_NAME)
    if not tok:
        tok = request.headers.get("X-Pass-Token")
    if not tok:
        tok = request.args.get("pass")
    return tok


def _lang_arg() -> str:
    """Explicit language switch from the URL: 'ko' | 'en' | '' (absent or invalid)."""
    a = (request.args.get("lang") or "").strip().lower()
    return a if a in ("ko", "en") else ""


def _want_ko() -> bool:
    """Resolve the display language for this request.

    Priority: ?lang=ko|en → the Korean landing path /ko → pd_lang cookie → English.
    """
    a = _lang_arg()
    if a:
        return a == "ko"
    if (request.path or "").rstrip("/") == "/ko":
        return True
    return (request.cookies.get(LANG_COOKIE) or "").strip().lower() == "ko"


def _lang_query(ko: bool) -> str:
    """`?lang=ko` appended to same-site links while in Korean mode."""
    return "?lang=ko" if ko else ""


def _lang_switch_url(ko_now: bool) -> str:
    """Current URL with the language switch flipped (keeps dimensions / filters in the query)."""
    args = request.args.to_dict(flat=True)
    args["lang"] = "en" if ko_now else "ko"
    return "%s?%s" % (request.path or "/", urlencode(args))


def _client_ip() -> str:
    if BEHIND_PROXY:
        fwd = request.headers.get("X-Forwarded-For", "")
        if fwd:
            return fwd.split(",")[0].strip()
    return request.remote_addr or "unknown"


# --------------------------------------------------------------------------- first-party metrics
# Cookie-free aggregate counter: only (UTC day, event, source, count) rows.
# Daily unique visitors use a salted SHA-256 digest of (day, IP, coarse browser family) — the
# raw IP is never written to the database or logs, and no cookie or third-party script is used.

def _self_hosts() -> list:
    hosts = [request.host]
    if SITE_URL:
        hosts.append(SITE_URL)
    hosts.extend(["parceldie.com", "www.parceldie.com"])
    return hosts


def _track_event(event: str) -> None:
    """Best-effort counter bump — analytics must never break a request."""
    try:
        source = mx.classify_request(request.args, request.headers, _self_hosts())
        STORE.bump_metric(event, source or "direct")
    except Exception:
        app.logger.warning("metrics: could not record %s", event, exc_info=False)


def _track_landing() -> None:
    """Count one non-bot home-page view and at most one unique visitor per UTC day."""
    try:
        ua = request.headers.get("User-Agent")
        if mx.is_bot_user_agent(ua):
            return
        source = mx.classify_request(request.args, request.headers, _self_hosts()) or "direct"
        if source == "internal":
            return
        STORE.bump_metric("landing_view", source)
        day = st.utc_day()
        digest = mx.visitor_hash(day, _client_ip(), ua)
        STORE.record_visitor(digest, source, day=day)
    except Exception:
        app.logger.warning("metrics: could not record landing view", exc_info=False)


_rl_lock = threading.Lock()
_rl_hits: dict = {}


def _rate_limit(bucket: str, limit: int, window_s: int) -> bool:
    now = time.time()
    key = (bucket, _client_ip())
    with _rl_lock:
        arr = _rl_hits.setdefault(key, [])
        arr[:] = [t for t in arr if now - t < window_s]
        if len(arr) >= limit:
            return False
        arr.append(now)
        return True


def _structures_public():
    cat_labels = {c["id"]: c["label"] for c in geo.CATEGORIES}
    out = []
    for slug in pop.ALL_ORDER:
        m = geo.STRUCTURES[slug]
        d0 = m["default"]
        board_label = geo.BOARD_BY_KEY[m["board"]]["short"] if m["board"] in geo.BOARD_BY_KEY else m["board"]
        search = " ".join([
            m["name"], slug, slug.replace("-", " "), m["code"], m["sub"], m["blurb"], m["uses"],
            m["category"], cat_labels.get(m["category"], m["category"]), board_label,
            "%g x %g x %g mm" % (d0["L"], d0["W"], d0["H"]),
        ]).lower()
        gate = spec.gate_for(slug, geo.STRUCTURES)
        out.append({
            "slug": slug, "name": m["name"], "code": m["code"], "category": m["category"], "sub": m["sub"],
            "blurb": m["blurb"], "uses": m["uses"], "default": m["default"], "board": m["board"],
            "board_label": board_label, "category_label": cat_labels.get(m["category"], m["category"]),
            "fields": m.get("fields", ["L", "W", "H"]), "labels": m["labels"], "presets": m["presets"],
            "formulas": m["formulas"], "options": geo.structure_options(slug), "cutouts": geo.cutout_options(slug),
            "href": "/dieline/%s" % slug, "thumb": "/thumb/%s.svg" % slug,
            "thumb2d": "/thumb2d/%s.svg" % slug,
            "thumb3d": "/thumb3d/%s.svg" % slug, "thumb_pbr": _pbr_thumb_url(slug), "search": search,
            "tier": pop.tier(slug), "rank": pop.rank(slug),
            "verified": gate["verified"], "beta": gate["beta"], "sellable": gate["sellable"],
            "badge": gate["badge"], "badge_ko": gate["badge_ko"],
        })
    return out


def _structure_meta(slug):
    m = geo.STRUCTURES[slug]
    gate = spec.gate_for(slug, geo.STRUCTURES)
    return {
        "slug": slug, "name": m["name"], "code": m["code"], "category": m["category"], "sub": m["sub"],
        "blurb": m["blurb"], "uses": m["uses"], "default": m["default"], "board": m["board"],
        "fields": m.get("fields", ["L", "W", "H"]), "labels": m["labels"], "presets": m["presets"],
        "formulas": m["formulas"], "w_derived": m.get("w_derived"), "options": geo.structure_options(slug),
        "cutouts": geo.cutout_options(slug),
        "verified": gate["verified"], "beta": gate["beta"], "sellable": gate["sellable"],
        "badge": gate["badge"], "badge_ko": gate["badge_ko"], "gate_reason": gate["reason"],
    }


def _gen_params_from_request():
    args = request.args
    slug = args.get("structure")
    return {
        "L": args.get("L"), "W": args.get("W"), "H": args.get("H"),
        "units": args.get("units", "mm"), "mode": args.get("mode", "inner"),
        "board": args.get("board"), "t": args.get("t"), "bleed": args.get("bleed", "3"),
    }


def _doc_from_query(slug: str, default_dims: bool = False):
    args = request.args
    L, W, H = args.get("L"), args.get("W"), args.get("H")
    if default_dims and any(v in (None, "") for v in (L, W, H)):
        d = geo.STRUCTURES[slug]["default"]
        L = L if L not in (None, "") else str(d["L"])
        W = W if W not in (None, "") else str(d["W"])
        H = H if H not in (None, "") else str(d["H"])
    board = args.get("board") or None
    t = args.get("t")
    if t not in (None, ""):
        try:
            t = float(t)
        except ValueError:
            raise geo.GeometryError("bad_thickness", "Board thickness must be a number.")
        if board not in geo.BOARD_BY_KEY:
            board = None
    else:
        t = None
    bleed = args.get("bleed", "3")
    options = {k: args.get(k) for k in OPTION_KEYS}
    for k in geo.NUMERIC_OPTION_KEYS:
        if args.get(k) not in (None, ""):
            options[k] = args.get(k)
    insert_params = ins_mod.insert_from_query(args)
    doc = geo.build_dieline(
        slug, L, W, H,
        units=args.get("units", "mm"), mode=args.get("mode", "inner"),
        t=t, board=board, bleed=bleed, options=options,
        insert=insert_params if insert_params.get("mode") != "none" else None,
    )
    return doc


@app.context_processor
def inject_globals():
    tok = None
    try:
        tok = request.cookies.get(COOKIE_NAME)
    except Exception:
        pass
    ko_now = _want_ko()
    return {
        "lang_ko": ko_now,
        "lang": "ko" if ko_now else "en",
        "lang_q": "?lang=ko" if ko_now else "",
        "lang_switch_url": _lang_switch_url(ko_now),
        "brand": BRAND,
        "tagline": TAGLINE,
        "support_email": SUPPORT_EMAIL,
        "demo_mode": (CFG.provider is None and CFG.demo),
        "payment_provider": CFG.provider,
        "payment_label": CFG.mode_label,
        "paddle_client_token": CFG.paddle_client_token if CFG.provider == "paddle" else "",
        "paddle_environment": CFG.paddle_env if CFG.provider == "paddle" else "",
        "tiers": [st.TIERS[k] for k in st.TIER_ORDER],
        "categories": geo.CATEGORIES,
        "structures": _structures_public(),
        "tab_counts": {"popular": pop.BEST_SELLER_COUNT, "practical": pop.PRACTICAL_COUNT,
                        "specialty": pop.SPECIALTY_COUNT, "all": pop.ALL_COUNT},
        "boards": geo.BOARDS,
        "year": datetime.now(timezone.utc).year,
        "pass_info": STORE.pass_info(tok),
        "canonical": _canonical_for_request(),
        "canonical_base": SITE_URL or "",
        "asset_v": ASSET_V,
        "template_count": len(cp.PRESETS),
        "pbr_thumb": pbr_thumb,
        "pbr_thumb_preset": pbr_thumb_preset,
        "studio_mockups": [m for m in STUDIO_MOCKUPS
                           if os.path.exists(os.path.join(BASE_DIR, "static", "mockups", m["file"]))],
        "redownload_days": STORE.REDOWNLOAD_DAYS,
        "guarantee_line": "Print-shop rejects this file due to a file defect? 1 free fix within 24h — or 100% refund.",
        "gate_summary": spec.gate_summary(geo.STRUCTURES),
        "beta_slugs": [sl for sl, mm in geo.STRUCTURES.items() if not spec.is_verified(mm.get("code"))],
        "beta_badge": spec.BETA_BADGE,
        "beta_badge_ko": spec.BETA_BADGE_KO,
        "verified_count": sum(1 for s in geo.STRUCTURES.values() if spec.is_verified(s.get("code"))),
        "beta_count": sum(1 for s in geo.STRUCTURES.values() if not spec.is_verified(s.get("code"))),
        # One clean price per locale: English views show $5 one-time only; Korean views show the
        # verified live KR Paddle override $4 (≈₩5,500) only. No competing numbers on one screen.
        "kr_price_note_en": "Regional pricing auto-applied at checkout",
        "kr_price_note_ko": "한국 자동 할인 적용 · 해외결제 수수료 별도 가능",
        "ko_price_display": "$4 (약 5,500원)",
    }


@app.before_request
def _per_request_body_limit():
    """Only the artwork PDF export may send a bigger body (rasterised logos, data URLs).

    Every other route keeps the global 256 KB cap; the artwork request is capped at 6 MB and is
    rate limited, and every logo is validated + re-encoded in memory (never stored).
    The /reviews upload accepts one photo (max 5 MB) plus form fields, so it gets 8 MB.
    """
    if request.method == "POST" and request.path.startswith("/api/export/") and request.path.endswith("/pdf"):
        request.max_content_length = 6 * 1024 * 1024
    elif request.method == "POST" and request.path.rstrip("/") == "/reviews":
        request.max_content_length = 8 * 1024 * 1024


@app.after_request
def _persist_language_choice(resp):
    """Remember the visitor's language: /ko or ?lang=ko sets pd_lang=ko; ?lang=en clears it.

    This is what keeps a Korean visitor in Korean when they follow a link that lost the query
    string (e.g. a redirect back from a payment provider).
    """
    want = _lang_arg()
    if not want and request.method == "GET" and (request.path or "").rstrip("/") == "/ko":
        want = "ko"
    if want and (request.cookies.get(LANG_COOKIE) or "").strip().lower() != want:
        resp.set_cookie(LANG_COOKIE, want, max_age=LANG_COOKIE_AGE, samesite="Lax",
                        secure=COOKIE_SECURE, path="/")
    return resp


@app.after_request
def security_headers(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    resp.headers.setdefault(
        "Content-Security-Policy",
        "default-src 'self'; img-src 'self' data: blob: https://saaslineup.com https://huzzler.so "
        "https://www.startupinspire.com https://cdn.startupslab.site https://indiehustles.com https://fazier.com; "
        "style-src 'self' 'unsafe-inline' https://cdn.paddle.com; "
        "script-src 'self' 'unsafe-inline' https://cdn.paddle.com https://public.profitwell.com; "
        "connect-src 'self' https://*.paddle.com https://public.profitwell.com; frame-src https://*.paddle.com; "
        "frame-ancestors 'self'; base-uri 'self'",
    )
    if request.path.startswith("/api/"):
        resp.headers.setdefault("Cache-Control", "no-store")
    return resp


# --------------------------------------------------------------------------- pages


@app.route("/")
def home():
    if _lang_arg() == "ko":
        # The Korean home is /ko; flipping the language switch on / lands there.
        return redirect("/ko")
    _track_landing()
    best8 = [s for s in _structures_public() if s["rank"] <= len(pop.BEST8)]
    # Server-rendered default example for the hero DIM savings calculator, so the savings are
    # visible before the visitor types a single character (wedge.js recalculates live).
    try:
        dim_demo = dw.calculate_savings(dw.WEDGE_DEFAULT_PAYLOAD)
    except Exception:
        dim_demo = None
    return render_template("index.html", page="home",
                           title="%s — DIM Weight Savings Calculator & Optimal Box Dieline (Free)" % BRAND,
                           meta_desc="Your box is 1 inch too big. Free DIM weight calculator for Amazon FBA & Shopify sellers: enter your product dimensions, weight and current box — see the estimated DIM-weight savings free, then open the optimal print-ready dieline in one click ($5 one-time). No account. Paid exports include 1:1 true-scale SVG & DXF cut lines for Cricut Design Space, Silhouette, Glowforge and laser cutting, plus vector PDF and Illustrator-compatible layered PDF (.ai).",
                           preselect_cat=request.args.get("category", "all"),
                           featured_structures=best8, dim_demo=dim_demo)


# Korean SEO landing (/ko): curated examples — Top-6 practical best sellers (v2 Phase 1).
KO_FEATURED = [
    {"slug": "mailer-box", "code": "FEFCO 0427", "ko": "우체통형 메일러 박스",
     "desc": "앞면 텅크로 여닫는 쇼핑몰 택배·선물 포장용 박스. 접착 없이 조립됩니다."},
    {"slug": "rsc-shipping-box", "code": "FEFCO 0201", "ko": "RSC 택배 박스",
     "desc": "가장 흔한 일반 슬롯형 택배 상자. 출고·FBA 발송용."},
    {"slug": "tuck-end-carton", "code": "ECMA A20.20.03.01", "ko": "리버스 텍 끝단 카톤 (단상자)",
     "desc": "위는 앞면, 아래는 뒷면으로 여닫는 화장품·영양제·차 단상자."},
    {"slug": "flip-top-box", "code": "FEFCO 0426", "ko": "플립탑 피자·베이커리 박스",
     "desc": "경첩 덮개로 한 번에 여는 피자·케이크·베이커리 박스."},
    {"slug": "gable-box", "code": "Gable carry box", "ko": "게이블 손잡이 박스",
     "desc": "손잡이가 일체로 접히는 베이커리·컵케이크·답례품 박스."},
    {"slug": "magnetic-book-box", "code": "Book-style rigid box", "ko": "자석 여닫이 책형 선물 박스",
     "desc": "자석 앞날개로 책처럼 여닫는 럭셔리 선물·기업 답례품 박스."},
]


@app.route("/ko")
def home_ko():
    if _lang_arg() == "en":
        return redirect("/")
    _track_landing()
    return render_template(
        "ko.html", page="ko",
        title="ParcelDie — 무료 3D 박스 도면·패키지 전개도 생성기 (102종 칼선)",
        meta_desc="박스 패키징·칼선 제작을 위한 무료 박스 도면·패키지 전개도 생성기. 택배 박스 도면부터 화장품 단상자까지 102종 고유 구조와 100종 템플릿, 3D 박스 목업 접기 미리보기, E/B/C/BC 골판지 전개도 두께 반영, 부피무게 계산기까지. 커팅기(크리컷·실루엣)·레이저 커터 호환 1:1 SVG/DXF로 집에서 직접 재단하거나 인쇄소에 발주 — 1:1 SVG·PDF·DXF·AI 파일은 $4 (약 5,500원) 1회 결제 · 한국 자동 할인 적용.",
        meta_keywords="박스 도면, 패키지 전개도, 박스 패키징, 칼선 제작, 택배 박스 도면, 택배 박스 도면 생성기, 3D 박스 목업, 부피무게 계산기, 골판지 전개도, 박스 칼선, 패키징 박스, 인쇄소 1:1 PDF, SVG, DXF, AI, 커팅기 도면, 크리컷 도면, 실루엣 도면, 레이저 커터 도면, Glowforge",
        ko_featured=KO_FEATURED,
    )


@app.route("/dim-weight-calculator")
def calculator_page():
    ko = _want_ko()
    return render_template("calculator.html", page="calculator", lang_ko=ko,
                           title=("부피무게(DIM) 계산기 2026 — UPS·FedEx·USPS·DHL·Amazon FBA 배수 | %s" % BRAND) if ko else
                                 ("Dimensional Weight Calculator 2026 — UPS, FedEx, USPS, DHL & Amazon FBA | %s" % BRAND),
                           meta_desc=("2026년 확인된 택배사 배수(UPS 139/166, FedEx 139, USPS 139, DHL 5000, Amazon FBA 139)로 과금 무게를 줄이는 가장 작은 박스 크기를 찾고, 한 번에 박스 도면을 만들어 보세요. 무료, 계정 없음.") if ko else
                                     ("Free 2026 DIM weight calculator with verified carrier divisors (UPS 139/166, FedEx 139, USPS 139, DHL 5000, Amazon FBA 139). Find the smallest box that cuts your billable weight and generate its dieline in one click."),
                           divisors=dw.divisors_table(), standard_boxes=dw.STANDARD_BOXES)


@app.route("/sheet-calculator")
def sheet_calculator_page():
    q = request.args
    pre = {
        "blank_w": _num_text(q.get("blank_w"), "300"), "blank_h": _num_text(q.get("blank_h"), "200"),
        "sheet": (q.get("sheet") if q.get("sheet") in nest.PRESET_BY_KEY else "sra3"),
        "sheet_w": _num_text(q.get("sheet_w"), "450"), "sheet_h": _num_text(q.get("sheet_h"), "320"),
        "margin": _num_text(q.get("margin"), "10"), "gripper": _num_text(q.get("gripper"), "12"),
        "gap": _num_text(q.get("gap"), "4"), "qty": _num_text(q.get("qty"), "1000"),
        "makeready": _num_text(q.get("makeready"), "5"),
        "structure": q.get("structure") if q.get("structure") in geo.STRUCTURES else "",
    }
    ko = _want_ko()
    return render_template("sheet_calculator.html", page="sheet", pre=pre, presets=nest.SHEET_PRESETS,
                           structures=_structures_public(), lang_ko=ko,
                           title=("원지 수율 & 박스 네스팅 계산기 — 업수·폐지율·필요 원지 수 | %s" % BRAND) if ko else
                                 ("Sheet Yield & Box Nesting Calculator — Ups, Waste & Sheets Needed | %s" % BRAND),
                           meta_desc=("무료 인쇄 원지 수율 계산기: 전개 치수를 넣고 SRA3 / A2 / A1 / B2 / B1 / 700×1000 mm 원지, 물림 여유, 간격, 주문 수량을 고르세요. 원지 1장당 최대 박스 수(업수), 활용률, 폐지율, 준비 손실을 포함한 필요 원지 수와 실시간 배치도를 계산합니다.") if ko else
                                     ("Free press-sheet nesting calculator: enter a box blank, pick SRA3 / A2 / A1 / B2 / B1 / 700×1000 mm sheets, gripper, gap and order quantity. Get max boxes per sheet (ups), utilisation %, waste %, sheets needed with makeready and a live nesting diagram."))


@app.route("/dielines")
def catalog():
    cat = request.args.get("category", "all")
    if cat not in cp.CATEGORY_LABELS:
        cat = "all"
    raw_view = (request.args.get("view") or "").strip().lower()
    if raw_view in ("", "popular", "best", "bestsellers", "best-sellers"):
        tab = "popular"
    elif raw_view in ("practical", "all-practical"):
        tab = "practical"
    elif raw_view in ("specialty", "special", "shapes"):
        tab = "specialty"
    elif raw_view in ("all", "structures"):
        tab = "all"
    elif raw_view == "templates":
        tab = "templates"
    else:
        tab = "popular"
    layout = "3d" if request.args.get("layout") == "3d" else "both"
    q = request.args.get("q", "")[:120]
    # A search from the default view searches the whole 102 library (specialty shapes appear in search only)
    if q and tab == "popular":
        tab = "all"
    all_public = _structures_public()
    lang_ko = _want_ko()
    if tab == "templates":
        if lang_ko:
            t_title = "박스 도면 템플릿 — 바로 쓰는 100종 규격, 3D 미리보기 | %s" % BRAND
            t_desc = ("7개 카테고리의 바로 쓰는 박스 템플릿 100종 — 각각 102종 서로 다른 파라메트릭 구조 기반. "
                      "메일러 박스, 피자·케이크 박스, 텍 단상자, 서랍 박스, 다각형 선물 박스, 택배 상자, 진열대까지. "
                      "모든 템플릿을 크리컷 디자인 스페이스·실루엣·Glowforge·레이저 커터용 1:1 실척 SVG·DXF나 인쇄소용 PDF로 내보냅니다.")
        else:
            t_title = "Box Dieline Templates — 100 Ready-to-Customize Boxes with 3D Preview | %s" % BRAND
            t_desc = ("Browse 100 ready-to-customize box templates across 7 categories, each built on one of 102 distinct parametric structures — mailer boxes, pizza and cake boxes, tuck cartons, drawer boxes, polygon gift boxes, shipping cartons and counter displays. Every template exports 1:1 true-scale SVG & DXF for Cricut Design Space, Silhouette, Glowforge and laser cutting — or print-shop ready PDF.")
        return render_template("catalog.html", page="dielines", view="templates", catalog_tab="templates",
                               preselect_cat=cat, presets=cp.PRESETS,
                               cat_counts=cp.category_counts(), q=q, layout=layout,
                               all_count=len(all_public), lang_ko=lang_ko,
                               title=t_title, meta_desc=t_desc)
    if tab == "popular":
        shown = [s for s in all_public if s["tier"] == "top"]
        title = "24 Best-Selling Box Structures — Parametric Dielines with 3D Fold Preview | %s" % BRAND
        meta_desc = ("The 24 most-used commercial box structures first — mailer box, reverse tuck end, RSC shipping box, "
                     "gable box, pizza box, magnetic gift box, paper bag and more — each a parametric dieline with live "
                     "3D fold preview and print-shop ready OR DIY cutting-machine ready 1:1 SVG, vector PDF, DXF and AI export "
                     "(Cricut Design Space, Silhouette, Glowforge, laser cutting).")
    elif tab == "practical":
        shown = [s for s in all_public if s["tier"] in ("top", "standard")]
        title = "%d Practical Box Structures — Best Sellers First | %s" % (len(shown), BRAND)
        meta_desc = ("All %d practical box structures — the 24 best sellers plus the full commercial library of mailers, "
                     "cartons, trays, tubes and carriers — each with 2D dieline, 3D fold preview and 1:1 true-scale SVG & DXF "
                     "for Cricut Design Space, Silhouette, Glowforge, laser cutting or the print shop." % len(shown))
    elif tab == "specialty":
        shown = [s for s in all_public if s["tier"] == "specialty"]
        title = "%d Specialty &amp; Novelty Box Structures — Heart, Star, Polygon &amp; More | %s" % (len(shown), BRAND)
        meta_desc = ("%d specialty and novelty box structures — hexagon, octagon, heart, star, pyramid, petal-top, "
                     "treasure chest and more — parametric dielines with 3D preview and 1:1 true-scale SVG & DXF cut lines "
                     "for Cricut Design Space, Silhouette, Glowforge and laser cutting." % len(shown))
    else:
        shown = all_public
        title = "%d Unique Box Structures — Parametric Dielines with 3D Fold Preview | %s" % (len(shown), BRAND)
        meta_desc = ("Browse all %d box structures — best sellers first, then the commercial library, then specialty shapes — "
                     "every card is a different silhouette with 2D dieline, live 3D fold preview and print-shop or DIY "
                     "cutting-machine ready 1:1 true-scale SVG & DXF (Cricut Design Space, Silhouette, Glowforge, laser cutting)." % len(shown))
    if lang_ko:
        if tab == "popular":
            title = "인기 박스 도면 24종 — 3D 접힘 미리보기 파라메트릭 칼선 | %s" % BRAND
            meta_desc = ("가장 많이 쓰는 박스 구조 24종 — 메일러 박스, 리버스 텍 단상자, RSC 택배 박스, 게이블 박스, 피자 박스 등. "
                         "모두 실시간 3D 접힘 미리보기와 인쇄소용 또는 크리컷·실루엣·Glowforge·레이저 커터용 1:1 SVG·PDF·DXF·AI 내보내기를 갖춘 파라메트릭 도면입니다.")
        elif tab == "practical":
            title = "실용 박스 구조 %d종 — 인기 먼저 | %s" % (len(shown), BRAND)
            meta_desc = ("실용 박스 구조 %d종 전체 — 인기 24종과 메일러·단상자·트레이·튜브·캐리어 등 상용 라이브러리. "
                         "2D 전개도, 3D 접힘 미리보기, 1:1 실척 SVG·DXF를 제공합니다." % len(shown))
        elif tab == "specialty":
            title = "특별·노벨티 박스 구조 %d종 — 하트·별·다각형 | %s" % (len(shown), BRAND)
            meta_desc = ("특별·노벨티 박스 구조 %d종 — 육각형, 팔각형, 하트, 별, 피라미드, 꽃잎 덮개, 보물 상자 등. "
                         "파라메트릭 전개도, 3D 미리보기, 1:1 SVG·DXF 내보내기를 제공합니다." % len(shown))
        else:
            title = "박스 구조 전체 %d종 — 3D 접힘 미리보기 파라메트릭 칼선 | %s" % (len(shown), BRAND)
            meta_desc = ("박스 구조 %d종 전체 — 인기 먼저, 그다음 상용 라이브러리, 마지막에 특별 모양. "
                         "모든 구조가 2D 전개도, 실시간 3D 접힘 미리보기, 1:1 실척 SVG·DXF·PDF·AI 내보내기를 갖춘 파라메트릭 도면입니다." % len(shown))
    struct_counts = {"all": len(shown)}
    for c in geo.CATEGORIES:
        if c["id"] != "all":
            struct_counts[c["id"]] = sum(1 for s in shown if s["category"] == c["id"])
    return render_template("catalog.html", page="dielines", view="structures", catalog_tab=tab,
                           preselect_cat=cat, structures=shown, all_count=len(all_public),
                           presets=cp.PRESETS, cat_counts=struct_counts, q=q, layout=layout,
                           lang_ko=lang_ko,
                           tab_counts={"popular": pop.BEST_SELLER_COUNT, "practical": pop.PRACTICAL_COUNT,
                                       "specialty": pop.SPECIALTY_COUNT, "all": pop.ALL_COUNT},
                           title=title, meta_desc=meta_desc)


OPTION_KEYS = ("handle_style", "window_style", "window_size", "thumb_notch", "hang_tab", "tear_strip", "carry_handle", "handle_mount")


def _num_text(v, default):
    """Keep a positive finite number from the query string, otherwise use the default."""
    if v is None or v == "":
        return default
    try:
        f = float(v)
    except (TypeError, ValueError):
        return default
    if not math.isfinite(f) or f <= 0:
        return default
    return v


def _to_mm_text(v, factor):
    """Convert a positive dimension string from cm/in to an internal millimetre string."""
    try:
        f = float(v) * factor
    except (TypeError, ValueError):
        return v
    if not math.isfinite(f) or f <= 0:
        return v
    s = ("%.4f" % f).rstrip("0").rstrip(".")
    return s or "0"


def _trim2(v):
    s = ("%.2f" % float(v)).rstrip("0").rstrip(".")
    return s or "0"


def _trim3(v):
    """Phase 4 §6.3 — inch display precision is 0.001 in (never 0.01 in)."""
    s = ("%.3f" % float(v)).rstrip("0").rstrip(".")
    return s or "0"


def _display_pre(pre):
    """Mirror the internal mm values in the chosen display unit (mm | in) for the template.

    The backend always works in mm (single source of truth, zero rounding drift). `pre['unit']`
    is the URL's explicit unit choice ('' when absent, so the client can fall back to
    localStorage); `pre['unit_disp']` is the normalised unit used for the first HTML paint.
    """
    out = dict(pre)
    unit = out.get("unit") if out.get("unit") in ("mm", "in") else ""
    out["unit"] = unit
    du = unit or "mm"
    out["unit_disp"] = du
    if du == "in":
        for k in ("L", "W", "H"):
            if out.get(k) not in (None, ""):
                try:
                    out[k + "_disp"] = _trim3(float(out[k]) / 25.4)
                except (TypeError, ValueError):
                    pass
        if out.get("t") not in (None, ""):
            try:
                out["t_disp"] = _trim3(float(out["t"]) / 25.4)
            except (TypeError, ValueError):
                pass
    return out


def _clean_pre(slug, q):
    """Sanitise generator URL/prefs so a bad or partial link never breaks the page.

    Dimensions are normalised to millimetres. A modern `?unit=in` link only changes what the
    page displays (the internal values stay mm); legacy `?units=cm|in` links are converted once.
    """
    m = geo.STRUCTURES[slug]
    d0 = m["default"]
    units = (q.get("units") or "mm").lower()
    if units not in ("mm", "cm", "in"):
        units = "mm"
    unit_param = (q.get("unit") or "").strip().lower()
    if unit_param not in ("mm", "in"):
        unit_param = ""
    mode = (q.get("mode") or "inner").lower()
    if mode not in ("inner", "outer"):
        mode = "inner"
    bleed_raw = q.get("bleed", "3")
    try:
        bv = float(bleed_raw)
        if not math.isfinite(bv):
            raise ValueError("non-finite")
        # Phase 4 §6.3 / T28: a numeric bleed outside 0–10 mm is KEPT as entered so the
        # validator rejects it with an explicit message (never silently reset to 3 mm).
        # Only a non-numeric / missing value falls back to the default 3 mm.
    except (TypeError, ValueError):
        bleed_raw = "3"
    L = _num_text(q.get("L"), d0["L"])
    W = _num_text(q.get("W"), d0["W"])
    H = _num_text(q.get("H"), d0["H"])
    # DIM-wedge deep links use lowercase l/w/h with `unit=in|mm` naming the value unit too:
    # /dieline/mailer-box?l=7.5&w=5.5&h=3&unit=in&mode=inner&board=eflute → values in inches,
    # converted to the internal millimetres and displayed in inches.
    if all(q.get(k) in (None, "") for k in ("L", "W", "H")) and any(q.get(k) not in (None, "") for k in ("l", "w", "h")):
        if units == "mm" and unit_param in ("mm", "in"):
            units = unit_param
        L = _num_text(q.get("l"), d0["L"])
        W = _num_text(q.get("w"), d0["W"])
        H = _num_text(q.get("h"), d0["H"])
    if units != "mm":
        factor = 10.0 if units == "cm" else 25.4
        L, W, H = _to_mm_text(L, factor), _to_mm_text(W, factor), _to_mm_text(H, factor)
        if not unit_param and units == "in":
            unit_param = "in"
    pre = {
        "L": L, "W": W, "H": H,
        "units": "mm", "unit": unit_param, "mode": mode, "board": q.get("board") or m["board"], "bleed": bleed_raw,
    }
    # custom board thickness link: ?t=2.5 (with or without board=) — explicit allowed range 0.3–8.0 mm
    t_raw = q.get("t")
    if t_raw not in (None, ""):
        try:
            tv = float(t_raw)
            if math.isfinite(tv) and spec.CUSTOM_T_MIN <= tv <= spec.CUSTOM_T_MAX:
                pre["board"] = "custom"
                pre["t"] = "%g" % tv
        except (TypeError, ValueError):
            pass
    if pre["board"] != "custom" and pre["board"] not in geo.BOARD_BY_KEY:
        pre["board"] = m["board"]
    ins_p = ins_mod.insert_from_query(q)
    if ins_p.get("mode") != "none":
        pre["insert"] = ins_p
    return pre


def _initial_doc(slug, pre, options=None):
    """Build the first dieline on the server so the preview paints without a round trip.

    Returns None when the values cannot make a box; the browser then requests the API
    and shows the normal validation message.
    """
    return _initial_doc_with_error(slug, pre, options)[0]


def _initial_doc_with_error(slug, pre, options=None):
    """Return (doc|None, error_message|None) for the first paint (Phase 2 / T13–T16, T28)."""
    try:
        t = float(pre["t"]) if pre.get("t") else None
        board = None if pre.get("board") == "custom" else pre.get("board")
        doc = geo.build_dieline(slug, pre["L"], pre["W"], pre["H"], units=pre.get("units", "mm"),
                                mode=pre.get("mode", "inner"), t=t, board=board,
                                bleed=pre.get("bleed", "3"), options=options,
                                insert=pre.get("insert"))
        return doc, None
    except geo.GeometryError as e:
        return None, e.message
    except Exception:
        return None, None


def _preset_public(p):
    return {
        "slug": p["slug"], "title": p["title"], "structure": p["structure"], "structure_name": p["structure_name"],
        "category": p["category"], "category_label": p["category_label"], "code": p["code"],
        "board": p["board"], "board_label": p["board_label"], "L": p["L"], "W": p["W"], "H": p["H"],
        "options": p["options"], "features": p["features"], "use": p["use"], "href": p["href"],
        "thumb": p["thumb"], "search": p["search"],
    }


def _preset_pre(p):
    return {"L": p["L"], "W": p["W"], "H": p["H"], "units": "mm", "unit": "", "mode": "inner",
            "board": p["board"], "bleed": "3", "opt": p["options"]}


def _render_preset(slug, canonical_path=None):
    p = cp.get_preset(slug)
    if p is None:
        abort(404)
    structure = p["structure"]
    m = _structure_meta(structure)
    pre = _preset_pre(p)
    unit_q = (request.args.get("unit") or "").strip().lower()
    if unit_q in ("mm", "in"):
        pre["unit"] = unit_q
    doc, pre_error = _initial_doc_with_error(structure, pre, options=p["options"])
    pre = _display_pre(pre)
    if m.get("beta"):
        title = "%s — Free Dieline Preview (Beta / preview only) | %s" % (p["title"], BRAND)
        meta_desc = ("%s Free parametric %s dieline preset at %d × %d × %d mm in %s. Beta / preview only — "
                     "this structure has no verified FEFCO/ECMA code or signed-off mockup yet, so free 2D/3D "
                     "preview is available but the paid download is disabled.") % (
            p["use"], m["name"].lower(), p["L"], p["W"], p["H"], p["board_label"])
    else:
        title = "%s — Free Dieline Generator & 3D Fold Preview | %s" % (p["title"], BRAND)
        meta_desc = ("%s Free parametric %s dieline preset at %d × %d × %d mm in %s, with %s. "
                     "Tweak the size (mm or inches), preview 2D and 3D for free, then export print-shop ready OR DIY "
                     "cutting-machine ready 1:1 true-scale SVG, PDF, DXF and AI (PDF) for $5 once (Launch Event, normally $7) "
                     "— Cricut Design Space, Silhouette, Glowforge and laser-cutting compatible.") % (
            p["use"], m["name"].lower(), p["L"], p["W"], p["H"], p["board_label"],
            (" / ".join(p["features"]) if p["features"] else "all panels recalculated live"))
    related = []
    for q in cp.PRESETS:
        if q["slug"] != p["slug"] and (q["category"] == p["category"] or q["structure"] == structure):
            related.append({"href": q["href"], "thumb": q["thumb"], "code": q["code"], "title": q["title"],
                            "sub": q["use"], "slug": q["slug"]})
        if len(related) >= 6:
            break
    _track_event("dieline_view")
    return render_template("generator.html", page="generator", slug=structure, meta=m, pre=pre, preset=p,
                           meta_json=m, title=title, meta_desc=meta_desc,
                           canonical="%s%s" % (SITE_URL or "", canonical_path or ("/template/%s" % p["slug"])),
                           initial_doc=doc, pre_error=pre_error, related=related, lang_ko=_want_ko())


@app.route("/template/<slug>")
def template_page(slug):
    return _render_preset(slug)


@app.route("/dieline/<slug>")
def dieline_page(slug):
    if slug not in geo.STRUCTURES:
        if cp.get_preset(slug) is not None:
            return _render_preset(slug)
        abort(404)
    m = _structure_meta(slug)
    q = request.args
    pre = _clean_pre(slug, q)
    opt_spec = geo.structure_options(slug)
    options = {k: q.get(k) for k in OPTION_KEYS if q.get(k) in (opt_spec.get(k) or {}).get("values", [])}
    for k in geo.NUMERIC_OPTION_KEYS:
        if q.get(k) not in (None, ""):
            options[k] = q.get(k)
    canonical = "%s/dieline/%s" % (SITE_URL or "", slug)
    lang_ko = _want_ko()
    if m.get("beta"):
        # Phase 0 sales gate: unverified structures are preview-only — never claim print-ready.
        title = ("%s 박스 도면 — 무료 미리보기 (Beta / 미리보기 전용) | %s" % (m["name"], BRAND) if lang_ko
                 else "%s — Free Dieline Preview (Beta / preview only) | %s" % (m["name"], BRAND))
        meta_desc = ("%s 이 구조는 아직 FEFCO/ECMA 코드와 실물 목업 검증이 끝나지 않아 Beta / 미리보기 전용입니다 — 무료 2D·3D 미리보기와 워터마크 PNG만 제공되며 유료 다운로드는 비활성화됩니다." % m["blurb"] if lang_ko
                     else "%s Beta / preview only — this structure has no verified FEFCO/ECMA code and signed-off mockup yet, so free 2D/3D preview and a watermarked PNG are available but the paid download is disabled." % m["blurb"])
    else:
        title = "%s Dieline Template — Free Preview, Print-Ready SVG & PDF | %s" % (m["name"], BRAND)
        meta_desc = "%s Free parametric %s dieline template at your exact L×W×H (mm or inches) with board-thickness allowance, Cut/Fold/Bleed layers and live 3D fold preview. Print-shop ready OR DIY cutting-machine ready: 1:1 true-scale SVG & DXF cut lines for Cricut Design Space, Silhouette, Glowforge and laser cutting, plus vector PDF/AI." % (
            m["blurb"], m["name"].lower())
        if lang_ko:
            title = "%s 박스 도면 생성기 (%s) — 무료 3D 접힘 미리보기 & 1:1 내보내기 | %s" % (m["name"], m["code"], BRAND)
            meta_desc = "%s 박스 내경 L×W×H(mm·인치)와 원지 두께를 반영한 파라메트릭 칼선, 재단/접기/도련 레이어, 무료 2D 전개도와 3D 접힘 미리보기. 인쇄소 발주용이거나 커팅기(크리컷·실루엣)·레이저 커터 호환 1:1 SVG/DXF로 직접 재단 — 1:1 SVG·PDF·DXF·AI 파일은 $4 (약 5,500원) 1회 결제 · 한국 자동 할인 적용." % m["blurb"]
    related = [{"href": "/dieline/%s" % s["slug"], "thumb": "/thumb/%s.svg" % s["slug"], "code": s["code"],
                "title": s["name"], "sub": s["sub"], "slug": s["slug"]}
               for s in _structures_public() if s["slug"] != slug and s["category"] == m["category"]]
    for s in _structures_public():
        if len(related) >= 4:
            break
        if s["slug"] != slug and all(r["slug"] != s["slug"] for r in related):
            related.append({"href": "/dieline/%s" % s["slug"], "thumb": "/thumb/%s.svg" % s["slug"],
                            "code": s["code"], "title": s["name"], "sub": s["sub"], "slug": s["slug"]})
    _track_event("dieline_view")
    pre = _display_pre(pre)
    initial_doc, pre_error = _initial_doc_with_error(slug, pre, options or None)
    return render_template("generator.html", page="generator", slug=slug, meta=m, pre=pre, preset=None,
                           meta_json=_structure_meta(slug), title=title, meta_desc=meta_desc, canonical=canonical,
                           initial_doc=initial_doc, pre_error=pre_error, related=related,
                           lang_ko=lang_ko)


_SIZE_RE = re.compile(r"^(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)x(\d+(?:\.\d+)?)(?:-?(mm|cm|in))?$", re.I)


@app.route("/dieline/<slug>/<size>")
def dieline_size_page(slug, size):
    if slug not in geo.STRUCTURES:
        abort(404)
    m = _SIZE_RE.match(size)
    if not m:
        abort(404)
    L, W, H, unit = m.group(1), m.group(2), m.group(3), (m.group(4) or "mm").lower()
    args = {"L": L, "W": W, "H": H, "units": unit, "mode": "inner", "board": geo.STRUCTURES[slug]["board"], "bleed": "3"}
    # PROGMAMMATIC SEO view: same generator, pre-populated + canonical size URL
    return _render_generator(slug, args, canonical_path="/dieline/%s/%s" % (slug, size.lower()))


def _render_generator(slug, pre, canonical_path):
    m = _structure_meta(slug)
    _track_event("dieline_view")
    orig = dict(pre)
    ou = (orig.get("units") or "mm").lower()
    if ou not in ("mm", "cm", "in"):
        ou = "mm"
    if m.get("beta"):
        title = ("%s %s×%s×%s %s 박스 도면 — 무료 미리보기 (Beta / 미리보기 전용) | %s" % (m["name"], orig["L"], orig["W"], orig["H"], ou, BRAND)
                 if _want_ko() else
                 "%s %s×%s×%s %s — Free Dieline Preview (Beta / preview only) | %s" % (m["name"], orig["L"], orig["W"], orig["H"], ou, BRAND))
        meta_desc = ("Preview the %s dieline for a %s × %s × %s %s box free (2D + 3D). Beta / preview only — paid download is disabled until its formula and mockup are verified." % (
            m["name"].lower(), orig["L"], orig["W"], orig["H"], ou) if not _want_ko() else
            "%s × %s × %s %s %s 박스 미리보기(2D·3D) 무료 — Beta / 미리보기 전용이라 유료 다운로드는 아직 비활성화입니다." % (
                orig["L"], orig["W"], orig["H"], ou, m["name"]))
    else:
        title = "%s %s×%s×%s %s Dieline Template — Free Preview, Print-Ready SVG & PDF | %s" % (
            m["name"], orig["L"], orig["W"], orig["H"], ou, BRAND)
        meta_desc = "Generate the %s dieline template for a %s × %s × %s %s box: parametric panels, board allowance, Cut/Fold/Bleed layers and 3D fold preview. Clean 1:1 true-scale SVG, PDF, DXF and Illustrator-compatible AI (PDF) — print-shop ready or Cricut Design Space, Silhouette, Glowforge and laser-cutting ready — with a $5 one-time pass (Launch Event — normally $7)." % (
            m["name"].lower(), orig["L"], orig["W"], orig["H"], ou)
    work = dict(orig)
    if ou != "mm":
        factor = 10.0 if ou == "cm" else 25.4
        for k in ("L", "W", "H"):
            work[k] = _to_mm_text(work.get(k), factor)
    work["units"] = "mm"
    work["unit"] = (work.get("unit") if work.get("unit") in ("mm", "in") else ("in" if ou == "in" else ""))
    work = _display_pre(work)
    initial_doc, pre_error = _initial_doc_with_error(slug, work)
    return render_template("generator.html", page="generator", slug=slug, meta=m, pre=work,
                           meta_json=m, title=title, meta_desc=meta_desc,
                           canonical="%s%s" % (SITE_URL or "", canonical_path),
                           initial_doc=initial_doc, pre_error=pre_error,
                           related=[s for s in _structures_public() if s["slug"] != slug and s["category"] == m["category"]],
                           lang_ko=_want_ko())


@app.route("/pricing")
def pricing_page():
    ko = _want_ko()
    return render_template("pricing.html", page="pricing", lang_ko=ko,
                           title=("요금 — 1회 결제 %s, 구독 없음 | %s" % ("$4 (약 5,500원)", BRAND)) if ko else
                                 ("Pricing — $5 One-Time Dieline Pass (Launch Rate, Regular $7), No Subscription | %s" % BRAND),
                           meta_desc=("무료 미리보기, 무료 레이어 샘플 파일, 무료 워터마크 A4 가접기 PDF. 깨끗한 1:1 파일(SVG + 벡터 PDF + DXF + 일러스트레이터 호환 .ai PDF, 상업 이용)은 1회 결제 $4 (약 5,500원, 한국 자동 할인 적용). 14일 파일 결함 보장. 5건 팩 $19, 30일권 $29. 자동 갱신 없음.") if ko else
                                     ("Free preview, a free layered sample file and a free watermarked A4 test-fold PDF. $5 one-time Launch rate (regular $7 after Jan 24, 2027) for clean 1:1 files (SVG + vector PDF + DXF + Illustrator-compatible .ai PDF, commercial use). 14-day file-defect guarantee. $19 five-pack, $29 30-day pass. No auto-renewal, ever."))


@app.route("/refund")
def refund_page():
    ko = _want_ko()
    return render_template("refund.html", page="refund", lang_ko=ko,
                           title=("파일 결함 보장 & 환불 정책 | %s" % BRAND) if ko else ("File-Defect Guarantee & Refund Policy | %s" % BRAND),
                           meta_desc="ParcelDie 14-day file-defect guarantee: if a print shop rejects our file because of a defect (missing layer, 1:1 scale error, broken lines, unopenable file, panel size mismatch), we fix it once free within 24h or refund 100%. Covered / excluded scope, procedure and licence terms.")


@app.route("/redownload")
def redownload_page():
    ko = _want_ko()
    return render_template("redownload.html", page="redownload", expired=False, lang_ko=ko,
                           title=("파일 다시 받기 — 90일 링크, 계정 불필요 | %s" % BRAND) if ko else ("Re-download your files — 90-day link, no account | %s" % BRAND),
                           meta_desc="ParcelDie order files can be re-downloaded for 90 days with the link shown after payment — no account required. Lost the link? Email ParcelDie Support with your order ID.")


@app.route("/redownload/<token>")
def redownload_token_page(token):
    status, payload = STORE.redownload_pass_token(str(token or ""))
    if status == "ok":
        resp = make_response(redirect("/thanks?order=%s&redownload=1" % payload["order"]["id"]))
        resp.set_cookie(COOKIE_NAME, payload["pass_token"], max_age=60 * 60 * 24 * 365, httponly=True,
                        samesite="Lax", secure=COOKIE_SECURE)
        return resp
    if status == "expired":
        return render_template("redownload.html", page="redownload", expired=True,
                               title="Re-download link expired | %s" % BRAND,
                               meta_desc="This ParcelDie 90-day re-download link has expired."), 410
    abort(404)


@app.route("/terms")
def terms_page():
    ko = _want_ko()
    return render_template("terms.html", page="terms", lang_ko=ko,
                           title=("이용약관 | %s" % BRAND) if ko else ("Terms of Use | %s" % BRAND),
                           meta_desc="ParcelDie terms: one-time payments with no auto-renewal, commercial-use licence for purchased exports, tolerance disclaimer and limitation of liability.")


@app.route("/privacy")
def privacy_page():
    ko = _want_ko()
    return render_template("privacy.html", page="privacy", lang_ko=ko,
                           title=("개인정보 처리방침 | %s" % BRAND) if ko else ("Privacy Policy | %s" % BRAND),
                           meta_desc="ParcelDie privacy: no tracking or advertising cookies, no third-party analytics. Only an essential pass cookie (pd_pass), a language-preference cookie (pd_lang), a one-way design signature hash, a one-way daily visitor hash and anonymous aggregate counters are stored.")


@app.route("/thanks")
def thanks_page():
    lang_ko = _want_ko()
    return render_template("thanks.html", page="thanks",
                           title=("결제 완료 | %s" % BRAND) if lang_ko else ("Thank you | %s" % BRAND),
                           meta_desc="ParcelDie 이용권." if lang_ko else "Your ParcelDie pass.",
                           order=request.args.get("order", ""),
                           redownload=(request.args.get("redownload") == "1"), lang_ko=lang_ko)


# --------------------------------------------------------------------------- reviews (customer upload)

def _public_review_cards(limit: int = 60):
    """Approved reviews only — real submissions, never seeded/fake. No email leaves the DB."""
    cards = []
    for r in STORE.public_reviews(limit):
        photo_url = None
        if r.get("has_photo") and r.get("photo_public"):
            photo_url = "/reviews/photo/%d" % int(r["id"])
        cards.append({
            "id": r["id"], "body": r.get("body") or "", "rating": r.get("rating"),
            "display_name": (r.get("display_name") or "").strip(),
            "box_label": (r.get("box_label") or "").strip(),
            "date": (r.get("reviewed_at") or r.get("created_at") or "")[:10],
            "lang": r.get("lang") or "en", "photo_url": photo_url,
            "photo_w": r.get("photo_w"), "photo_h": r.get("photo_h"),
        })
    return cards


def _render_reviews(ko: bool, *, submitted: bool = False, errors: dict | None = None,
                    values: dict | None = None, status: int = 200):
    values = values or {}
    errors = errors or {}
    box_options = [{"slug": s["slug"], "name": s["name"], "code": s["code"]} for s in _structures_public()]
    html = render_template(
        "reviews.html", page="reviews", lang_ko=ko,
        title=("실제 후기 · 사진 올리기 | %s" % BRAND) if ko else ("Customer reviews & real photos — post yours | %s" % BRAND),
        meta_desc=("ParcelDie로 접어 본 박스의 실제 후기와 사진을 직접 올려 주세요. 사진을 올려 주신 분께 5건 팩($19 상당) 무료 제공 — 후기는 확인 후 게시됩니다." if ko else
                   "Post your own ParcelDie review and a real photo of the box you folded right here on the site — no email needed. A real photo earns a free 5-Pack ($19 value). Reviews are published after a quick check."),
        reviews=_public_review_cards(), box_options=box_options,
        submitted=submitted, errors=errors, values=values,
        form={k: values.get(k, "") for k in ("body", "rating", "box_slug", "box_other", "display_name", "email", "photo_public")},
        max_photo_mb=rv.MAX_UPLOAD_BYTES // (1024 * 1024),
    )
    return html, status


@app.route("/reviews", methods=["GET", "POST"])
def reviews_page():
    ko = _want_ko()
    if request.method == "GET":
        return _render_reviews(ko, submitted=request.args.get("submitted") == "1")
    # POST — multipart form with optional photo
    if not _rate_limit("review", 5, 600):
        return _render_reviews(ko, errors={"_form": "rate_limited"}, status=429)
    form = request.form
    # Honeypot: a real visitor never fills this hidden field. Drop silently, store nothing.
    if (form.get("website") or "").strip():
        return _render_reviews(ko, errors={"_form": "spam_detected"}, status=400)
    clean, errors, _slug = rv.validate_review(form, geo.STRUCTURES)
    photo = None
    up = request.files.get("photo")
    if up is not None and (up.filename or "").strip():
        ctype = (up.mimetype or "").split(";")[0].strip().lower()
        if ctype and ctype not in rv.ALLOWED_MIMES and ctype != "application/octet-stream":
            errors["photo"] = "photo_type"
        else:
            photo, perr = rv.process_photo(up)
            if perr:
                errors["photo"] = perr
    if errors:
        values = {k: (form.get(k) or "") for k in
                  ("body", "rating", "box_slug", "box_other", "display_name", "email", "photo_public")}
        return _render_reviews(ko, errors=errors, values=values, status=400)
    try:
        rid = STORE.create_review(
            lang="ko" if ko else "en", box_slug=clean["box_slug"], box_label=clean["box_label"],
            rating=clean["rating"], body=clean["body"], display_name=clean["display_name"],
            email=clean["email"], photo_public=clean["photo_public"], photo=photo,
        )
    except Exception:
        app.logger.exception("review: could not save submission")
        return _render_reviews(ko, errors={"_form": "save_failed"}, status=500)
    return _render_reviews(ko, submitted=True, values={}, status=200)


@app.route("/reviews/photo/<int:rid>")
def review_photo(rid):
    """Public photo — only for approved reviews whose author consented to publish it."""
    row = STORE.get_review_photo(rid)
    if not row or not row.get("photo_bytes"):
        abort(404)
    if row.get("status") != "approved" or not row.get("photo_public"):
        abort(404)
    resp = Response(row["photo_bytes"], mimetype=row.get("photo_mime") or "image/webp")
    resp.headers["Cache-Control"] = "public, max-age=3600"
    return resp


@app.route("/thumb/<slug>.svg")
def thumb_svg(slug):
    if slug not in geo.STRUCTURES:
        abort(404)
    svg = th.thumb_svg(slug)
    resp = Response(svg, mimetype="image/svg+xml")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/thumb/p/<slug>.svg")
def thumb_preset_svg(slug):
    if cp.get_preset(slug) is None:
        abort(404)
    svg = th.thumb_preset_svg(slug)
    resp = Response(svg, mimetype="image/svg+xml")
    resp.headers["Cache-Control"] = "public, max-age=604800"
    return resp


@app.route("/thumb3d/<slug>.svg")
def thumb3d_svg(slug):
    """Crisp 3D-only folded preview (360×270) for the catalog's 3D Grid view."""
    if slug not in geo.STRUCTURES:
        abort(404)
    svg = th.thumb3d_svg(slug)
    resp = Response(svg, mimetype="image/svg+xml")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/thumb3d/p/<slug>.svg")
def thumb3d_preset_svg(slug):
    if cp.get_preset(slug) is None:
        abort(404)
    svg = th.thumb3d_preset_svg(slug)
    resp = Response(svg, mimetype="image/svg+xml")
    resp.headers["Cache-Control"] = "public, max-age=604800"
    return resp


@app.route("/thumb2d/<slug>.svg")
def thumb2d_svg(slug):
    """2D-only dieline preview (red cut / blue fold) for the 2D + 3D split catalog card."""
    if slug not in geo.STRUCTURES:
        abort(404)
    svg = th.thumb2d_svg(slug)
    resp = Response(svg, mimetype="image/svg+xml")
    resp.headers["Cache-Control"] = "public, max-age=86400"
    return resp


@app.route("/thumb2d/p/<slug>.svg")
def thumb2d_preset_svg(slug):
    if cp.get_preset(slug) is None:
        abort(404)
    svg = th.thumb2d_preset_svg(slug)
    resp = Response(svg, mimetype="image/svg+xml")
    resp.headers["Cache-Control"] = "public, max-age=604800"
    return resp


@app.route("/robots.txt")
def robots():
    lines = ["User-agent: *", "Allow: /", "Disallow: /api/", "Disallow: /thanks", "Disallow: /redownload", "", "Sitemap: %s/sitemap.xml" % _base_url()]
    return Response("\n".join(lines) + "\n", mimetype="text/plain")


@app.route("/sitemap.xml")
def sitemap():
    base = _base_url()
    urls = [("/", "1.0"), ("/ko", "0.9"), ("/dim-weight-calculator", "0.9"), ("/sheet-calculator", "0.8"),
            ("/dielines", "0.9"), ("/pricing", "0.8"), ("/reviews", "0.6"),
            ("/terms", "0.3"), ("/privacy", "0.3"), ("/refund", "0.4")]
    for slug in geo.STRUCTURE_ORDER:
        urls.append(("/dieline/%s" % slug, "0.9"))
        for (L, W, H) in geo.STRUCTURES[slug]["presets"][:3]:
            urls.append(("/dieline/%s/%sx%sx%smm" % (slug, L, W, H), "0.7"))
    for p in cp.PRESETS:
        urls.append(("/template/%s" % p["slug"], "0.8"))
    parts = ['<?xml version="1.0" encoding="UTF-8"?>',
             '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">']
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    # English home and the Korean landing are hreflang alternates of each other.
    alternates = {
        "/": [("en", "/"), ("ko", "/ko"), ("x-default", "/")],
        "/ko": [("ko", "/ko"), ("en", "/"), ("x-default", "/")],
    }
    for path, prio in urls:
        if path in alternates:
            parts.append("  <url><loc>%s%s</loc><lastmod>%s</lastmod><priority>%s</priority>" % (base, path, today, prio))
            for hl, hp in alternates[path]:
                parts.append('    <xhtml:link rel="alternate" hreflang="%s" href="%s%s"/>' % (hl, base, hp))
            parts.append("  </url>")
        else:
            parts.append("  <url><loc>%s%s</loc><lastmod>%s</lastmod><priority>%s</priority></url>" % (base, path, today, prio))
    parts.append("</urlset>")
    return Response("\n".join(parts) + "\n", mimetype="application/xml")


# --------------------------------------------------------------------------- API: dieline


@app.errorhandler(geo.GeometryError)
def handle_geometry_error(e):
    if request.path.startswith("/api/"):
        body = {"ok": False, "error": e.code, "message": e.message}
        body.update(getattr(e, "extra", {}) or {})
        return jsonify(body), 400
    return e.message, 400


@app.route("/api/dieline/<slug>")
def api_dieline(slug):
    if slug not in geo.STRUCTURES:
        return jsonify({"ok": False, "error": "unknown_structure", "message": "Unknown box structure."}), 404
    doc = _doc_from_query(slug)
    return jsonify(doc)


@app.route("/api/preview/<slug>.png")
def api_preview_png(slug):
    if slug not in geo.STRUCTURES:
        return jsonify({"ok": False, "error": "unknown_structure", "message": "Unknown box structure."}), 404
    doc = _doc_from_query(slug)
    png = ex.to_preview_png(doc)
    resp = Response(png, mimetype="image/png")
    resp.headers["Content-Disposition"] = 'inline; filename="parceldie-preview-%s.png"' % slug
    resp.headers["X-ParcelDie-Preview"] = "watermarked-low-res"
    return resp


# --------------------------------------------------------------------------- public sample files


def _sample_doc(slug):
    spec = _SAMPLE_SPECS[slug]
    return geo.build_dieline(slug, spec["L"], spec["W"], spec["H"], units="mm", mode="inner",
                             board=spec["board"], t=None, bleed=spec["bleed"])


@app.route("/api/sample/<slug>-layered.svg")
@app.route("/api/sample/<slug>-layered.pdf")
def api_sample_layered(slug):
    """Public real layered sample (free, no pass): genuine engine output to inspect layer quality."""
    fmt = request.path.rsplit(".", 1)[-1].lower()
    if slug not in _SAMPLE_SPECS or fmt not in ("svg", "pdf"):
        return jsonify({"ok": False, "error": "not_found", "message": "Unknown sample file."}), 404
    doc = _sample_doc(slug)
    inner = doc["dims"]["inner"]
    base = "parceldie-sample-%s-%gx%gx%gmm-eflute-layered" % (slug, inner["L"], inner["W"], inner["H"])
    if fmt == "svg":
        data, ctype = ex.to_svg(doc), "image/svg+xml"
    else:
        data, ctype = ex.to_pdf(doc), "application/pdf"
    resp = Response(data, mimetype=ctype)
    resp.headers["Content-Disposition"] = 'attachment; filename="%s.%s"' % (base, fmt)
    resp.headers["X-ParcelDie-Sample"] = "%s-%gx%gx%gmm-eflute" % (slug, inner["L"], inner["W"], inner["H"])
    resp.headers["X-ParcelDie-Pass"] = "free-sample"
    resp.headers["Cache-Control"] = "public, max-age=3600"
    _track_event("sample_download")
    return resp


@app.route("/api/testfold/<slug>.pdf")
def api_testfold_pdf(slug):
    """Free watermarked preview-resolution A4 test-fold PDF (no pass, no vector layers)."""
    if slug not in geo.STRUCTURES:
        return jsonify({"ok": False, "error": "unknown_structure", "message": "Unknown box structure."}), 404
    if not _rate_limit("testfold", 120, 600):
        return jsonify({"ok": False, "error": "rate_limited", "message": "Too many test-fold downloads — try again in a minute."}), 429
    doc = _doc_from_query(slug, default_dims=True)
    try:
        data = pk.to_free_test_fold_pdf(doc, "a4")
    except pk.PrintError as e:
        return jsonify({"ok": False, "error": e.code, "message": e.message}), e.status
    inner = doc["dims"]["inner"]
    fname = "parceldie-testfold-a4-%s-%gx%gx%gmm-watermarked.pdf" % (slug, inner["L"], inner["W"], inner["H"])
    resp = Response(data, mimetype="application/pdf")
    resp.headers["Content-Disposition"] = 'attachment; filename="%s"' % fname
    resp.headers["X-ParcelDie-Preview"] = "test-fold-watermarked-preview-resolution-no-vector-layers"
    resp.headers["Cache-Control"] = "no-store"
    _track_event("free_testfold")
    return resp


def _beta_export_response(slug):
    """Phase 0 sales gate: unverified (Beta / preview only) structures cannot be bought/downloaded."""
    gate = spec.gate_for(slug, geo.STRUCTURES)
    if not gate["beta"]:
        return None
    return jsonify({
        "ok": False, "error": "beta_preview_only",
        "message": "This structure is Beta / preview only — paid download is disabled until its formula spec and mockup are verified. Free preview and the watermarked PNG stay free.",
        "gate": gate,
    }), 403


_EXPORT_FORMATS = {
    "svg": ("image/svg+xml", "svg", ex.to_svg),
    "pdf": ("application/pdf", "pdf", ex.to_pdf),
    "ai": ("application/pdf", "ai", ex.to_ai),
    "dxf": ("application/dxf", "dxf", ex.to_dxf),
}


@app.route("/api/export/<slug>/<fmt>")
def api_export(slug, fmt):
    if slug not in geo.STRUCTURES:
        return jsonify({"ok": False, "error": "unknown_structure", "message": "Unknown box structure."}), 404
    fmt = fmt.lower()
    if fmt not in _EXPORT_FORMATS:
        return jsonify({"ok": False, "error": "bad_format", "message": "Format must be svg, pdf, ai or dxf."}), 400
    doc = _doc_from_query(slug)  # validation first; bad inputs -> 400
    blocked = _beta_export_response(slug)
    if blocked is not None:
        return blocked
    token = _pass_token()
    ok, code, info = STORE.authorize_export(token, doc["signature"])
    if not ok:
        status = 402
        if code in ("pass_expired",):
            status = 402
        return jsonify({
            "ok": False, "error": code,
            "message": "A one-time Dieline Pass is required to download clean 1:1 files. Free preview stays free.",
            "pricing_url": "/pricing", "tiers": [st.TIERS[k] for k in st.TIER_ORDER],
            "pass": info,
        }), status
    ctype, ext, fn = _EXPORT_FORMATS[fmt]
    data = fn(doc)
    inner = doc["dims"]["inner"]
    fname = "parceldie-%s-%gx%gx%gmm-t%g.%s" % (slug, inner["L"], inner["W"], inner["H"], doc["params"]["t"], ext)
    resp = Response(data, mimetype=ctype)
    resp.headers["Content-Disposition"] = 'attachment; filename="%s"' % fname
    resp.headers["X-ParcelDie-Pass"] = code
    resp.headers["X-ParcelDie-Signature"] = doc["signature"]
    if fmt == "ai":
        # Honest label: the .ai is a PDF-based Illustrator-compatible file, not a native AI binary.
        resp.headers["X-ParcelDie-Format"] = "ai-illustrator-compatible-pdf"
    if info and info.get("credits_remaining") is not None:
        resp.headers["X-ParcelDie-Credits"] = str(info["credits_remaining"])
    _track_event("paid_export")
    return resp


# --------------------------------------------------------------------------- API: print PDF (artwork + tiled)


@app.route("/api/print-plan/<slug>")
def api_print_plan(slug):
    """Free preview: how many A4 / US Letter pages a tiled print takes (badge in the export area)."""
    if slug not in geo.STRUCTURES:
        return jsonify({"ok": False, "error": "unknown_structure", "message": "Unknown box structure."}), 404
    doc = _doc_from_query(slug)
    a4 = pk.tile_plan(doc, "a4")
    letter = pk.tile_plan(doc, "letter")
    return jsonify({
        "ok": True,
        "sheet": {"w": doc["sheet"]["w"], "h": doc["sheet"]["h"],
                  "page_w": doc["sheet"]["page_w"], "page_h": doc["sheet"]["page_h"]},
        "tiles": {"a4": a4, "letter": letter},
        "max_pages": pk.MAX_TILES,
        "overlap_mm": pk.TILE_OVERLAP,
        "ruler_mm": pk.RULER_MM,
        "scale_note": "Check scale = 100% (Actual Size) — 50 mm test ruler on every page",
    })


@app.route("/api/export/<slug>/pdf", methods=["POST"])
def api_export_print(slug):
    """Gated print PDF: dieline-only or artwork 1:1 proof, single sheet or tiled A4 / US Letter.

    Geometry comes from the query string (same parameters as the free preview); the JSON body
    carries the optional Panel Editor design (colours, text, rasterised logos). It is processed
    in memory for this one response and immediately discarded — nothing is stored on the server.
    """
    if slug not in geo.STRUCTURES:
        return jsonify({"ok": False, "error": "unknown_structure", "message": "Unknown box structure."}), 404
    if not _rate_limit("printpdf", 300, 600):
        return jsonify({"ok": False, "error": "rate_limited", "message": "Too many PDF exports — try again in a minute."}), 429
    doc = _doc_from_query(slug)  # validation first: bad dimensions -> 400
    blocked = _beta_export_response(slug)
    if blocked is not None:
        return blocked
    body = request.get_json(silent=True)
    if body is None:
        body = {}
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "bad_body", "message": "Request body must be a JSON object."}), 400
    mode = str(body.get("mode") or request.args.get("mode") or "dieline").lower()
    sheet = str(body.get("sheet") or request.args.get("sheet") or "single").lower()
    if mode not in ("dieline", "artwork"):
        return jsonify({"ok": False, "error": "bad_mode", "message": "mode must be dieline or artwork."}), 400
    if sheet not in ("single", "a4", "letter"):
        return jsonify({"ok": False, "error": "bad_sheet", "message": "sheet must be single, a4 or letter."}), 400

    design = None
    if mode == "artwork":
        try:
            design = pk.parse_design(body.get("design") or {}, doc)
        except pk.PrintError as e:
            return jsonify({"ok": False, "error": e.code, "message": e.message}), e.status

    token = _pass_token()
    ok, code, info = STORE.authorize_export(token, doc["signature"])
    if not ok:
        return jsonify({
            "ok": False, "error": code,
            "message": "A one-time Dieline Pass is required to download print-ready PDFs. Free preview stays free.",
            "pricing_url": "/pricing", "tiers": [st.TIERS[k] for k in st.TIER_ORDER],
            "pass": info,
        }), 402

    try:
        data = pk.to_print_pdf(doc, design=design, mode=mode, sheet=sheet)
    except pk.PrintError as e:
        return jsonify({"ok": False, "error": e.code, "message": e.message}), e.status

    inner = doc["dims"]["inner"]
    base = "parceldie-%s-%gx%gx%gmm" % (slug, inner["L"], inner["W"], inner["H"])
    if mode == "artwork":
        base += "-artwork-proof"
    if sheet in ("a4", "letter"):
        plan = pk.tile_plan(doc, sheet)
        fname = "%s-%s-tiles-%dx%d.pdf" % (base, sheet, plan["cols"], plan["rows"])
    else:
        fname = "%s-print.pdf" % base if mode == "artwork" else "%s-t%g.pdf" % (base, doc["params"]["t"])
    resp = Response(data, mimetype="application/pdf")
    resp.headers["Content-Disposition"] = 'attachment; filename="%s"' % fname
    resp.headers["X-ParcelDie-Pass"] = code
    resp.headers["X-ParcelDie-Signature"] = doc["signature"]
    resp.headers["X-ParcelDie-Mode"] = mode
    resp.headers["X-ParcelDie-Sheet"] = sheet
    resp.headers["X-ParcelDie-Artwork-Panels"] = str((design or {}).get("stats", {}).get("panels", 0)) if design else "0"
    resp.headers["X-ParcelDie-Artwork-Logos"] = str((design or {}).get("stats", {}).get("logos", 0)) if design else "0"
    if info and info.get("credits_remaining") is not None:
        resp.headers["X-ParcelDie-Credits"] = str(info["credits_remaining"])
    _track_event("paid_export")
    return resp


# --------------------------------------------------------------------------- API: DIM calculator


@app.route("/api/dim/calculate", methods=["POST"])
def api_dim_calc():
    if not _rate_limit("dim", 240, 600):
        return jsonify({"ok": False, "error": "rate_limited", "message": "Too many requests — try again in a minute."}), 429
    payload = request.get_json(silent=True) or {}
    try:
        res = dw.calculate(payload)
    except dw.DimError as e:
        return jsonify({"ok": False, "error": e.code, "message": e.message}), 400
    return jsonify(res)


@app.route("/api/dim/savings", methods=["POST"])
def api_dim_savings():
    """Home-hero DIM wedge: current box vs optimal box, DIM weight + ESTIMATED cost savings.

    Every dollar field returned here is an estimate built from the visitor's editable rate
    assumption, with the divisor, rounding rule and clearance assumption included in `basis`.
    """
    if not _rate_limit("dim_savings", 300, 600):
        return jsonify({"ok": False, "error": "rate_limited", "message": "Too many requests — try again in a minute."}), 429
    payload = request.get_json(silent=True) or {}
    try:
        res = dw.calculate_savings(payload)
    except dw.DimError as e:
        return jsonify({"ok": False, "error": e.code, "message": e.message}), 400
    return jsonify(res)


# --------------------------------------------------------------------------- API: nesting & cost estimator


@app.route("/api/nesting")
def api_nesting():
    """Sheet nesting / imposition yield calculator (free, login-less)."""
    a = request.args
    blank_w, blank_h = a.get("blank_w"), a.get("blank_h")
    if (blank_w in (None, "") or blank_h in (None, "")) and a.get("structure") in geo.STRUCTURES:
        try:
            doc = geo.build_dieline(a.get("structure"), a.get("L"), a.get("W"), a.get("H"),
                                    units=a.get("units", "mm"), mode=a.get("mode", "inner"),
                                    board=a.get("board") or None,
                                    t=(float(a.get("t")) if a.get("t") not in (None, "") else None),
                                    bleed=a.get("bleed", "3"))
            blank_w, blank_h = doc["stats"]["flat_w"], doc["stats"]["flat_h"]
        except Exception:
            pass
    try:
        res = nest.calculate(
            blank_w=blank_w, blank_h=blank_h, sheet=a.get("sheet") or "sra3",
            sheet_w=a.get("sheet_w"), sheet_h=a.get("sheet_h"),
            margin=a.get("margin", 10), gripper=a.get("gripper", 12), gap=a.get("gap", 4),
            qty=a.get("qty", 1000), makeready_pct=a.get("makeready", 5),
        )
    except nest.NestError as e:
        return jsonify({"ok": False, "error": e.code, "message": e.message}), 400
    return jsonify(res)


@app.route("/api/costing/<slug>", methods=["GET", "POST"])
def api_costing(slug):
    """Empty-box weight + quick cost estimate for a dieline (free, login-less)."""
    if slug not in geo.STRUCTURES:
        return jsonify({"ok": False, "error": "unknown_structure", "message": "Unknown box structure."}), 404
    doc = _doc_from_query(slug)
    payload = request.get_json(silent=True) if request.method == "POST" else None
    if payload is None:
        payload = request.args.to_dict()
    if not isinstance(payload, dict):
        payload = {}
    try:
        res = cost.estimate(doc, payload)
    except Exception as e:
        return jsonify({"ok": False, "error": "bad_cost_input", "message": str(e)}), 400
    return jsonify(res)


@app.route("/api/dim/divisors")
def api_divisors():
    return jsonify({"ok": True, "divisors": dw.divisors_table()})


# --------------------------------------------------------------------------- API: pass & checkout


def _public_payment():
    """Browser-facing payment config: never expose the internal provider label, and carry the
    page locale (lang_ko) when the caller asks for it so a refresh cannot flip the UI back to EN."""
    payment = CFG.public_config()
    payment.pop("mode_label", None)
    if _want_ko():
        payment["lang_ko"] = True
    return payment


@app.route("/api/pass")
def api_pass():
    token = _pass_token()
    return jsonify({"ok": True, "pass": STORE.pass_info(token), "payment": _public_payment()})


@app.route("/api/pricing")
def api_pricing():
    return jsonify({"ok": True, "tiers": [st.TIERS[k] for k in st.TIER_ORDER], "payment": _public_payment()})


@app.route("/api/checkout", methods=["POST"])
def api_checkout():
    if not _rate_limit("checkout", 30, 600):
        return jsonify({"ok": False, "error": "rate_limited", "message": "Too many checkout attempts — try again shortly."}), 429
    body = request.get_json(silent=True) or {}
    tier = body.get("tier")
    sandbox_flag = body.get("sandbox") is True
    try:
        res = pay.start_checkout(CFG, STORE, tier, _base_url(), sandbox_flag)
    except pay.CheckoutError as e:
        return jsonify({"ok": False, "error": e.code, "message": e.message}), e.status
    res["ok"] = True
    _track_event("checkout_start")
    return jsonify(res)


@app.route("/api/checkout/claim", methods=["POST"])
def api_checkout_claim():
    """Exchange the one-time claim code from /api/checkout for the pass of a live-paid order.

    The browser polls this after the Paddle overlay / Stripe redirect because a payment webhook
    cannot set the buyer's pass cookie. Sets the pass cookie once the webhook has marked the
    order paid (single use — the claim hash is cleared on success).
    """
    if not _rate_limit("claim", 120, 600):
        return jsonify({"ok": False, "error": "rate_limited", "message": "Too many attempts — try again shortly."}), 429
    body = request.get_json(silent=True) or {}
    if not isinstance(body, dict):
        body = {}
    try:
        res = pay.claim_pass(CFG, STORE, str(body.get("order_id") or ""), str(body.get("claim_code") or ""))
    except pay.CheckoutError as e:
        return jsonify({"ok": False, "error": e.code, "message": e.message}), e.status
    if res.get("redownload_token"):
        res["redownload_url"] = _base_url() + "/redownload/" + str(res.pop("redownload_token"))
    resp = make_response(jsonify(res))
    if res.get("pass_token"):
        resp.set_cookie(COOKIE_NAME, res["pass_token"], max_age=60 * 60 * 24 * 365, httponly=True,
                        samesite="Lax", secure=COOKIE_SECURE)
    return resp


@app.route("/api/metrics/event", methods=["POST"])
def api_metrics_event():
    """Lightweight first-party engagement counter — allow-listed events only, no PII."""
    if not _rate_limit("event", 120, 600):
        return jsonify({"ok": False, "error": "rate_limited", "message": "Too many events."}), 429
    if mx.is_bot_user_agent(request.headers.get("User-Agent")):
        return jsonify({"ok": True, "counted": False})
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        return jsonify({"ok": False, "error": "invalid_event", "message": "A JSON body with an event name is required."}), 400
    event = str(body.get("event") or "").strip().lower()
    if event not in st.CLIENT_EVENT_NAMES:
        return jsonify({"ok": False, "error": "invalid_event", "message": "Unsupported event."}), 400
    _track_event(event)
    return jsonify({"ok": True, "counted": True})


@app.route("/api/admin/metrics")
def api_admin_metrics():
    """First-party traffic totals — protected by PARCELDIE_ADMIN_TOKEN (fail-closed)."""
    denied = _admin_guard()
    if denied is not None:
        return denied
    snapshot = STORE.metrics_snapshot(days=request.args.get("days", 14))
    return jsonify({"ok": True, **snapshot})


def _admin_guard():
    """Shared PARCELDIE_ADMIN_TOKEN check for /api/admin/* (fails closed when unset)."""
    expected = (os.environ.get("PARCELDIE_ADMIN_TOKEN") or "").strip()
    if not expected:
        return jsonify({"ok": False, "error": "admin_not_configured",
                        "message": "Admin endpoint is not configured (set PARCELDIE_ADMIN_TOKEN)."}), 503
    token = (request.headers.get("X-Admin-Token") or "").strip()
    if not token:
        auth = (request.headers.get("Authorization") or "").strip()
        if auth[:7].lower() == "bearer ":
            token = auth[7:].strip()
    if not token or not hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8")):
        return jsonify({"ok": False, "error": "unauthorized", "message": "Invalid or missing admin token."}), 401
    return None


def _admin_review_dict(r: dict) -> dict:
    out = {k: r.get(k) for k in ("id", "created_at", "status", "lang", "box_slug", "box_label",
                                 "rating", "body", "display_name", "email", "photo_public",
                                 "photo_mime", "photo_w", "photo_h", "photo_sha256", "has_photo",
                                 "reviewed_at")}
    out["photo_url"] = ("/api/admin/reviews/%d/photo" % int(r["id"])) if r.get("has_photo") else None
    return out


@app.route("/api/admin/reviews")
def api_admin_reviews():
    """List submitted reviews for moderation (pending first) — admin token required."""
    denied = _admin_guard()
    if denied is not None:
        return denied
    status = (request.args.get("status") or "").strip().lower()
    if status not in ("", "pending", "approved", "rejected"):
        return jsonify({"ok": False, "error": "bad_status", "message": "status must be pending|approved|rejected."}), 400
    rows = STORE.list_reviews(status or None, limit=request.args.get("limit", 100))
    counts = {s: sum(1 for r in STORE.list_reviews(s, limit=500)) for s in ("pending", "approved", "rejected")}
    return jsonify({"ok": True, "reviews": [_admin_review_dict(r) for r in rows], "counts": counts})


@app.route("/api/admin/reviews/<int:rid>", methods=["GET", "DELETE"])
def api_admin_review(rid):
    denied = _admin_guard()
    if denied is not None:
        return denied
    if request.method == "DELETE":
        if not STORE.delete_review(rid):
            return jsonify({"ok": False, "error": "not_found"}), 404
        return jsonify({"ok": True, "deleted": rid})
    r = STORE.get_review(rid)
    if not r:
        return jsonify({"ok": False, "error": "not_found"}), 404
    return jsonify({"ok": True, "review": _admin_review_dict(r)})


@app.route("/api/admin/reviews/<int:rid>/photo")
def api_admin_review_photo(rid):
    denied = _admin_guard()
    if denied is not None:
        return denied
    row = STORE.get_review_photo(rid)
    if not row or not row.get("photo_bytes"):
        return jsonify({"ok": False, "error": "not_found"}), 404
    resp = Response(row["photo_bytes"], mimetype=row.get("photo_mime") or "image/webp")
    resp.headers["Cache-Control"] = "no-store"
    return resp


@app.route("/api/admin/reviews/<int:rid>/<any(approve, reject):action>", methods=["POST"])
def api_admin_review_moderate(rid, action):
    """Approve → shown in the public gallery; reject → kept out of the gallery."""
    denied = _admin_guard()
    if denied is not None:
        return denied
    new_status = "approved" if action == "approve" else "rejected"
    if not STORE.set_review_status(rid, new_status):
        return jsonify({"ok": False, "error": "not_found"}), 404
    r = STORE.get_review(rid)
    return jsonify({"ok": True, "review": _admin_review_dict(r)}), 200


@app.route("/api/checkout/sandbox-complete", methods=["POST"])
def api_checkout_sandbox_complete():
    if not _rate_limit("sandbox_complete", 40, 600):
        return jsonify({"ok": False, "error": "rate_limited", "message": "Too many attempts — try again shortly."}), 429
    body = request.get_json(silent=True) or {}
    try:
        res = pay.complete_sandbox(CFG, STORE, body.get("order_id", ""))
    except pay.CheckoutError as e:
        return jsonify({"ok": False, "error": e.code, "message": e.message}), e.status
    if res.get("redownload_token"):
        res["redownload_url"] = _base_url() + "/redownload/" + str(res.pop("redownload_token"))
    resp = make_response(jsonify(res))
    if res.get("pass_token"):
        resp.set_cookie(COOKIE_NAME, res["pass_token"], max_age=60 * 60 * 24 * 365, httponly=True,
                        samesite="Lax", secure=COOKIE_SECURE)
    return resp


@app.route("/api/pass/clear", methods=["POST"])
def api_pass_clear():
    resp = make_response(jsonify({"ok": True}))
    resp.delete_cookie(COOKIE_NAME)
    return resp


# --------------------------------------------------------------------------- webhooks


@app.route("/webhooks/paddle", methods=["POST"])
@app.route("/api/webhooks/paddle", methods=["POST"])
def webhook_paddle():
    raw = request.get_data()
    sig = request.headers.get("Paddle-Signature", "")
    if not CFG.paddle_webhook_secret:
        return jsonify({"ok": False, "error": "webhook_not_configured"}), 503
    if not pay.verify_paddle_signature(CFG.paddle_webhook_secret, sig, raw):
        return jsonify({"ok": False, "error": "bad_signature"}), 400
    try:
        event = json.loads(raw.decode("utf-8"))
    except Exception:
        return jsonify({"ok": False, "error": "bad_json"}), 400
    pay.handle_paddle_event(STORE, event)
    return jsonify({"ok": True})


@app.route("/webhooks/stripe", methods=["POST"])
@app.route("/api/webhooks/stripe", methods=["POST"])
def webhook_stripe():
    raw = request.get_data()
    sig = request.headers.get("Stripe-Signature", "")
    if not CFG.stripe_webhook_secret:
        return jsonify({"ok": False, "error": "webhook_not_configured"}), 503
    if not pay.verify_stripe_signature(CFG.stripe_webhook_secret, sig, raw):
        return jsonify({"ok": False, "error": "bad_signature"}), 400
    try:
        event = json.loads(raw.decode("utf-8"))
    except Exception:
        return jsonify({"ok": False, "error": "bad_json"}), 400
    pay.handle_stripe_event(STORE, event)
    return jsonify({"ok": True})


@app.route("/api/health")
def api_health():
    return jsonify({"ok": True, "service": "parceldie", "structures": len(geo.STRUCTURES),
                    "templates": len(cp.PRESETS), "storage": STORE.backend,
                    "payment_provider": CFG.provider, "demo_mode": CFG.demo and CFG.provider is None,
                    "paddle": CFG.paddle_status(),
                    "site_url": SITE_URL})


# --------------------------------------------------------------------------- errors


@app.errorhandler(404)
def not_found(e):
    if request.path.startswith("/api/") or request.path.startswith("/webhooks/"):
        return jsonify({"ok": False, "error": "not_found", "message": "Not found."}), 404
    return render_template("404.html", page="404", title="Page not found | %s" % BRAND,
                           meta_desc="This page does not exist."), 404


@app.errorhandler(413)
def payload_too_large(e):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "payload_too_large",
                        "message": "Request body is too large (6 MB max including logos)."}), 413
    return "Payload too large", 413


@app.errorhandler(405)
def method_not_allowed(e):
    if request.path.startswith("/api/"):
        return jsonify({"ok": False, "error": "method_not_allowed"}), 405
    return "Method not allowed", 405


@app.errorhandler(500)
def server_error(e):
    if request.path.startswith("/api/") or request.path.startswith("/webhooks/"):
        return jsonify({"ok": False, "error": "server_error", "message": "Something went wrong."}), 500
    return render_template("404.html", page="500", title="Something went wrong | %s" % BRAND,
                           meta_desc="Server error."), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port, debug=os.environ.get("PARCELDIE_DEBUG", "0") == "1")
