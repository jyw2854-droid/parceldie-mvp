"""Customer review + real-photo submission helpers (POST /reviews).

The site lets customers upload their own review and a real photo of the box they folded —
never a mailto: form. Photos are validated with Pillow, re-encoded to WebP (which drops the
original file's EXIF / GPS metadata) and stored in the `reviews` table (SQLite BLOB or
PostgreSQL BYTEA) so the binary survives Render restarts/redeploys.

Nothing is public until an admin approves it (`status='approved'`).
"""
from __future__ import annotations

import hashlib
import io
import re

from PIL import Image, ImageOps

MAX_UPLOAD_BYTES = 5 * 1024 * 1024          # 5 MB per photo
MAX_STORE_EDGE = 1600                        # longest stored edge (px)
WEBP_QUALITY = 82
ALLOWED_FORMATS = ("JPEG", "PNG", "WEBP")
ALLOWED_MIMES = {"image/jpeg", "image/jpg", "image/png", "image/webp"}

BODY_MIN, BODY_MAX = 4, 1500
NAME_MAX = 60
EMAIL_MAX = 200
BOX_MAX = 120

_EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def _clean_text(value, max_len: int) -> str:
    s = _CTRL_RE.sub("", str(value or ""))
    s = s.replace("\r\n", "\n").replace("\r", "\n")
    s = "\n".join(line.rstrip() for line in s.split("\n"))
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    return s[:max_len]


def process_photo(file_storage):
    """Validate + normalise one uploaded photo.

    Returns ``(photo_dict | None, error_code | None)``:
      · photo_dict = {mime, bytes, w, h, sha256} (always re-encoded WebP, EXIF stripped)
      · error_code = None when no file / success, or one of
        'photo_too_large' | 'photo_type' | 'photo_invalid' | 'photo_too_small'
    """
    if file_storage is None:
        return None, None
    try:
        raw = file_storage.stream.read(MAX_UPLOAD_BYTES + 1)
    except Exception:
        return None, "photo_invalid"
    if not raw:
        return None, None
    if len(raw) > MAX_UPLOAD_BYTES:
        return None, "photo_too_large"
    try:
        with Image.open(io.BytesIO(raw)) as probe:
            fmt = (probe.format or "").upper()
            if fmt not in ALLOWED_FORMATS:
                return None, "photo_type"
            probe.verify()
        with Image.open(io.BytesIO(raw)) as im:
            im = ImageOps.exif_transpose(im)       # apply orientation, then drop the tag
            # Strip every metadata block that could carry location / device / comments.
            for key in ("exif", "xmp", "comment", "icc_profile"):
                im.info.pop(key, None)
            if im.mode in ("P", "PA", "LA"):
                im = im.convert("RGBA")
            if im.mode not in ("RGB", "RGBA"):
                im = im.convert("RGB")
            w, h = im.size
            if w < 64 or h < 64:
                return None, "photo_too_small"
            im.thumbnail((MAX_STORE_EDGE, MAX_STORE_EDGE), Image.LANCZOS)
            out = io.BytesIO()
            # Saving without an `exif=` argument writes a clean WebP with no EXIF / GPS block.
            im.save(out, format="WEBP", quality=WEBP_QUALITY, method=4)
            data = out.getvalue()
            return {
                "mime": "image/webp",
                "bytes": data,
                "w": int(im.size[0]),
                "h": int(im.size[1]),
                "sha256": hashlib.sha256(data).hexdigest(),
            }, None
    except Exception:
        return None, "photo_invalid"


def validate_review(form, structures: dict):
    """Validate the text fields of a review form.

    Returns ``(clean, errors, box_slug)`` where `errors` maps field → error code.
    `structures` is the geo.STRUCTURES mapping (slug → metadata).
    """
    errors: dict = {}
    body = _clean_text(form.get("body"), BODY_MAX + 1)
    if not body:
        errors["body"] = "body_required"
    elif len(body) < BODY_MIN:
        errors["body"] = "body_too_short"
    elif len(body) > BODY_MAX:
        errors["body"] = "body_too_long"

    rating_raw = str(form.get("rating") or "").strip()
    rating = None
    if rating_raw:
        try:
            rating = int(rating_raw)
        except ValueError:
            errors["rating"] = "rating_invalid"
        else:
            if rating < 1 or rating > 5:
                errors["rating"] = "rating_invalid"

    slug = str(form.get("box_slug") or "").strip()
    desc = _clean_text(form.get("box_other"), BOX_MAX)
    box_slug, box_label = "", ""
    if slug and slug in structures:
        box_slug = slug
        box_label = "%s · %s" % (structures[slug]["name"], structures[slug]["code"])
    elif slug == "other" or slug == "":
        box_label = desc
    else:
        # Unknown slug: keep the typed description, never echo an arbitrary slug into a URL.
        box_label = desc

    name = _clean_text(form.get("display_name"), NAME_MAX + 1)
    if len(name) > NAME_MAX:
        errors["display_name"] = "name_too_long"
    name = name[:NAME_MAX]

    email = _clean_text(form.get("email"), EMAIL_MAX + 1).lower()
    if len(email) > EMAIL_MAX or (email and not _EMAIL_RE.match(email)):
        errors["email"] = "email_invalid"
        email = ""

    clean = {
        "body": body[:BODY_MAX],
        "rating": rating,
        "box_slug": box_slug,
        "box_label": box_label,
        "display_name": name,
        "email": email,
        "photo_public": 1 if str(form.get("photo_public") or "").lower() in ("1", "on", "yes", "true") else 0,
    }
    return clean, errors, box_slug
