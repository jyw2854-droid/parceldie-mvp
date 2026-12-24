"""ParcelDie — first-party, cookie-free traffic-source helpers.

The counter stores no personal data:

  * Store keeps only (UTC day, event, source) integer totals in `daily_metrics`.
  * For daily unique-visitor deduplication, Store stores a one-way salted
    SHA-256 hex digest of f"{day}|{salt}|{client_ip}|{ua_family}" in
    `daily_visitors` (primary key: day + digest). The raw IP is held in memory
    for the request only and is never written to the database or logs, and only
    a coarse browser-family label ("chrome", "safari", ...) is folded into the
    digest — never the full user-agent string.

This module turns a request's `?utm_source=` / `?ref=` query value or `Referer`
header into a short lowercase source label, filters automated / link-preview
user agents out of counted page views, and computes the daily visitor digest.
Nothing here reads or writes cookies, and no third-party script is involved.
"""
from __future__ import annotations

import hashlib
import os
import re
import secrets
from urllib.parse import urlparse

MAX_SOURCE_LEN = 32

# Fallback salt when neither PARCELDIE_METRICS_SALT nor PARCELDIE_ADMIN_TOKEN is
# configured: random per process, so hashes are never predictable across
# deployments (dedup simply restarts with the process in that mode).
_PROCESS_SALT = secrets.token_hex(32)

# Lowercase substrings that mark automated / non-browser requests. Counted page
# views from these user agents are NOT recorded (health checks, uptime pings,
# crawlers, link-preview unfurlers, scripted HTTP clients).
BOT_UA_PATTERNS = (
    "bot",
    "crawler",
    "spider",
    "slurp",
    "bingpreview",
    "facebookexternalhit",
    "headless",
    "phantomjs",
    "playwright",
    "puppeteer",
    "lighthouse",
    "curl/",
    "wget",
    "python-urllib",
    "python-requests",
    "httpx",
    "go-http-client",
    "okhttp",
    "axios",
    "libwww-perl",
    "httpclient",
    "scrapy",
    "postman",
    "uptimerobot",
    "pingdom",
    "statuscake",
    "monitor",
    "keepalive",
    "preview",
    "prerender",
    "validator",
    "fetch",
    "undici",
    "node/",
    "node-fetch",
    "got/",
    "got (",
    "java/",
    "ruby",
    "perl",
    "php/",
    "apachebench",
    "k6",
    "zgrab",
    "censys",
    "shodan",
    "masscan",
    "scanner",
    "inspect",
    "headlesschrome",
    "chrome-lighthouse",
    "slack",
    "discord",
    "whatsapp",
    "telegram",
    "applebot",
    "linkedinbot",
    "embedly",
    "quora link preview",
    "skypeuripreview",
    "redditbot",
    "pinterest",
)

# Short aliases -> canonical source labels.
SOURCE_ALIASES = {
    "ph": "producthunt",
    "product_hunt": "producthunt",
    "product-hunt": "producthunt",
    "producthunt.com": "producthunt",
    "www.producthunt.com": "producthunt",
    "twitter": "x",
    "twitter.com": "x",
    "www.twitter.com": "x",
    "mobile.twitter.com": "x",
    "t.co": "x",
    "x.com": "x",
    "www.x.com": "x",
    "reddit.com": "reddit",
    "www.reddit.com": "reddit",
    "old.reddit.com": "reddit",
    "redd.it": "reddit",
    "hn": "hackernews",
    "hackernews": "hackernews",
    "hacker_news": "hackernews",
    "news.ycombinator.com": "hackernews",
    "ycombinator": "hackernews",
    "google": "google",
    "google.com": "google",
    "www.google.com": "google",
    "bing": "bing",
    "bing.com": "bing",
    "www.bing.com": "bing",
}

# Referer host (domain suffix) -> source label. Checked in order.
REFERER_HOST_RULES = (
    ("producthunt.com", "producthunt"),
    ("x.com", "x"),
    ("t.co", "x"),
    ("twitter.com", "x"),
    ("reddit.com", "reddit"),
    ("redd.it", "reddit"),
    ("news.ycombinator.com", "hackernews"),
    ("google.", "google"),
    ("bing.com", "bing"),
    ("duckduckgo.com", "duckduckgo"),
    ("etsy.com", "etsy"),
    ("pinterest.com", "pinterest"),
    ("indiehackers.com", "indiehackers"),
    ("alternativeto.net", "alternativeto"),
    ("saashub.com", "saashub"),
    ("microlaunch.net", "microlaunch"),
    ("peerlist.io", "peerlist"),
    ("uneed.best", "uneed"),
    ("fazier.com", "fazier"),
)

_INTERNAL_HOSTS = {"localhost", "0.0.0.0", "::1"}


def is_bot_user_agent(user_agent: str | None) -> bool:
    """True for automated / non-browser user agents."""
    ua = (user_agent or "").strip().lower()
    if not ua:
        return True
    return any(pattern in ua for pattern in BOT_UA_PATTERNS)


def ua_family(user_agent: str | None) -> str:
    """Coarse browser-family label ("chrome", "safari", "firefox"...).

    Only this short label — never the full user-agent string — is folded into
    the daily visitor digest.
    """
    ua = (user_agent or "").strip().lower()
    if not ua:
        return "unknown"
    if "edg/" in ua or "edga/" in ua or "edgios" in ua:
        return "edge"
    if "opr/" in ua or "opera" in ua:
        return "opera"
    if "samsungbrowser" in ua:
        return "samsung"
    if "crios" in ua:
        return "chrome-ios"
    if "fxios" in ua:
        return "firefox-ios"
    if "firefox/" in ua:
        return "firefox"
    if "chrome/" in ua or "chromium" in ua:
        return "chrome"
    if "safari/" in ua:
        if "mobile/" in ua or "iphone" in ua or "ipad" in ua:
            return "safari-ios"
        return "safari"
    return "other"


def client_ip(forwarded_for: str | None, remote_addr: str | None) -> str:
    """Client IP behind the hosting proxy: first X-Forwarded-For entry, else socket address.

    Only ever used in memory to compute the daily visitor digest for this request.
    """
    first = (forwarded_for or "").split(",")[0].strip()
    ip = first or (remote_addr or "").strip()
    return ip[:64]


def metrics_salt() -> str:
    """Salt for the daily visitor digest.

    Order: PARCELDIE_METRICS_SALT -> derived from PARCELDIE_ADMIN_TOKEN ->
    per-process random fallback.
    """
    explicit = os.environ.get("PARCELDIE_METRICS_SALT", "").strip()
    if explicit:
        return explicit
    admin = os.environ.get("PARCELDIE_ADMIN_TOKEN", "").strip()
    if admin:
        return hashlib.sha256(f"parceldie-metrics-salt|{admin}".encode("utf-8")).hexdigest()
    return _PROCESS_SALT


def visitor_hash(day: str, ip: str | None, user_agent: str | None,
                 salt: str | None = None) -> str:
    """One-way salted SHA-256 hex digest used for daily unique-visitor dedup.

    Input: f"{day}|{salt}|{client_ip}|{ua_family}" — no cookie, no stored IP.
    """
    key = salt if salt is not None else metrics_salt()
    material = f"{(day or '').strip()}|{key}|{(ip or 'unknown').strip()}|{ua_family(user_agent)}"
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


def normalize_source(value: str | None) -> str:
    """Lowercase, alias-map and clamp a source label to 32 safe characters."""
    raw = (value or "").strip().lower()
    if not raw:
        return ""
    if "://" in raw:
        try:
            raw = (urlparse(raw).hostname or raw).lower()
        except Exception:
            pass
    raw = raw.strip().strip("/")
    mapped = SOURCE_ALIASES.get(raw)
    if mapped is None and raw.startswith("www."):
        mapped = SOURCE_ALIASES.get(raw[4:])
    text = mapped if mapped is not None else raw
    text = re.sub(r"[^a-z0-9_-]+", "-", text).strip("-_")
    return text[:MAX_SOURCE_LEN]


def _clean_hosts(hosts) -> set:
    out = set()
    for item in hosts or ():
        host = (item or "").strip().lower()
        if not host:
            continue
        if "://" in host:
            host = urlparse(host).hostname or ""
        host = host.split("/")[0].strip()
        if host.startswith("["):  # IPv6 literal
            host = host.split("]")[0].strip("[")
        else:
            host = host.split(":")[0]
        host = host.strip(".")
        if host:
            out.add(host)
    return out


def _host_matches(host: str, domain: str) -> bool:
    if domain.endswith("."):
        return host.startswith(domain)
    return host == domain or host.endswith("." + domain)


def classify_source(query_source: str | None, referer: str | None, self_hosts=()) -> str:
    """Classify one request into a short lowercase source label.

    Order: `?utm_source=` / `?ref=` query value first, then the Referer host.
    Same-site Referer -> ``internal`` (excluded from counted views);
    no Referer -> ``direct``; unknown external Referer -> ``other``.
    """
    from_query = normalize_source(query_source)
    if from_query:
        return from_query

    ref = (referer or "").strip()
    if not ref:
        return "direct"
    try:
        host = (urlparse(ref).hostname or "").lower().strip(".")
    except Exception:
        host = ""
    if not host:
        return "direct"

    selfs = _clean_hosts(self_hosts)
    if host in selfs or host in _INTERNAL_HOSTS or host.startswith("127."):
        return "internal"
    for domain, label in REFERER_HOST_RULES:
        if _host_matches(host, domain):
            return label
    return "other"


def classify_request(args, headers, self_hosts=()) -> str:
    """Convenience wrapper for Flask's `request.args` / `request.headers`."""
    query_source = None
    if args is not None:
        query_source = args.get("utm_source") or args.get("ref")
    referer = headers.get("Referer") if headers is not None else None
    return classify_source(query_source, referer, self_hosts)
