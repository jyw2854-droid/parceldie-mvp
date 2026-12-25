"""Receiving lock-slit audit + die-cut receiving slits for the 29 tuck/lock/ear/clasp structures.

User feedback (2026-12-24): "보면 도면이 종이 집어넣어서 고정 할때 고정하는 종이 넣는 구멍도 없어"
— the dielines showed tuck / lock tabs but no hole for the tab that fixes the lid to go into.

Every structure that carries a TUCK / LOCK / EAR / CLASP face is classified here so no box can
silently ship with a lock tab and no catch again:

  slit_added    a lock tab / wing / ear / clasp tongue / skirt tip folds OVER a wall or panel and
                physically needs a catch opening.  We cut a real die-cut receiving slit
                (`kind='lock_slit'`, CUT layer, pierced in 3D) on the target panel, directly
                opposite the tab tip line: the slit length is a little narrower than the tab so
                the paper catches, and it is clamped inside the panel polygon for every size.
  already_done  the structure already carried its receiving slots before this audit:
                  * mailer-box          — 4 base lock slots (kind='slot') receive the rolled
                                          inner-wall locking tabs of the double side walls
                  * lipstick-slim-carton — 2 safety-tuck lock slits (kind='slot') on the front
                  * (long-carry-mailer moved to friction_fit on 2026-12-24 when it was rebuilt to the
                    user's 5-panel CAD: the hidden lock tab is cut in the blank, no receiving hole)
  friction_fit  a plain tuck flap slips inside the front wall (or the base locks by its own
                die-cut flaps/tongue, or the box closes by glue/telescopic lid); no hole is cut
                because adding one would weaken a clean carton and is not part of the real
                FEFCO/ECMA construction.

`LOCK_SLIT_AUDIT` is the single source of truth consumed by tests/test_lock_slit_audit.py and
docs/LOCK_SLIT_AUDIT_29.md.
"""
from __future__ import annotations

import math

from . import geometry as g

VALID_STATUS = ("slit_added", "already_done", "friction_fit")

SLIT_KIND = "lock_slit"


def _clamp(v, lo, hi):
    return max(lo, min(hi, v))


def _S(face, cx, cy, length, height, orient, note, mirror_face=None):
    """One slit spec in builder flat coords (y down): centre, long/short size, orientation."""
    return {"face": face, "cx": cx, "cy": cy, "length": length, "height": height,
            "orient": orient, "note": note, "mirror_face": mirror_face}


# --------------------------------------------------------------------------- slit plan per box

def _slits_burger_clamshell(L, W, H, t):
    Lm, Wm = L + t, W + t
    h = H + t
    tw = Lm * 0.52                        # trapezoid lock tab width at the hinge
    td = min(h * 0.62, 0.45 * Wm)         # how far the tab hangs down outside the front wall
    ch = min(6.0, td * 0.3, tw * 0.12)
    tip_w = tw - 2.0 * ch                 # straight tip edge of the trapezoid
    ln = max(8.0, 0.78 * tip_w)
    th = _clamp(0.022 * Lm, 1.8, 3.0)
    # front wall flat y = Wm + height above base; the lock tab tip lands at h - td above the base
    return [_S("front", Lm / 2.0, Wm + h - td, ln, th, "h",
               "Front-wall receiving slit directly opposite the LOCK TAB tip (tab folds down outside the front wall)")]


def _slits_bento_lunch_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    w = min(0.42 * Hm, 0.62 * Wm)         # lock wing depth
    ins = min(0.12 * Wm, 18.0)            # wing inset from both depth ends
    wing_len = Wm - 2.0 * ins             # wing hinge length along the side wall
    ln = max(10.0, 0.78 * wing_len)
    th = _clamp(0.10 * w, 2.0, 3.2)
    s = Hm - w                            # wing tip height above the base
    # side walls: height above base = -x (left wall, hinge x=0) / x-Lm (right wall, hinge x=Lm)
    return [_S("left", -s, Wm / 2.0, ln, th, "v",
               "Left side-wall receiving slit opposite the LOCK WING tip (wing folds down outside the side wall)"),
            _S("right", Lm + s, Wm / 2.0, ln, th, "v",
               "Right side-wall receiving slit opposite the LOCK WING tip (wing folds down outside the side wall)")]


def _slits_egg_carton_6(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    ew = min(0.28 * Hm, 22.0)             # lock ear depth
    el = min(0.24 * Wm, 0.40 * Lm)        # lock ear length along the side wall
    straight = max(4.0, el - 2.0 * ew * 0.40)
    ln = max(6.0, 0.80 * straight)
    th = _clamp(0.10 * ew, 1.8, 3.0)
    s = Hm - ew                           # ear tip height above the base
    return [_S("left", -s, Wm / 2.0, ln, th, "v",
               "Left side-wall receiving slit opposite the LOCK EAR tip (ear folds outside the side wall)"),
            _S("right", Lm + s, Wm / 2.0, ln, th, "v",
               "Right side-wall receiving slit opposite the LOCK EAR tip (ear folds outside the side wall)")]


def _slits_donut_flat_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    hb = Hm
    hf = 0.62 * hb                        # short front wall
    r = min(0.13 * Lm, 0.42 * Wm)         # thumb scoop radius on the lid front edge
    cx = Lm / 2.0
    # the split tucks are inset on BOTH sides in the builder (x0+inset .. x1-inset) -> the slit
    # centre and length follow those true tuck bounds so tab and slit line up 1:1
    ins_l = min(3.0, (cx - r) * 0.1)
    ins_r = min(3.0, (Lm - cx - r) * 0.1)
    wl = (cx - r) - 2.0 * ins_l           # left split tuck width
    wr = (Lm - cx - r) - 2.0 * ins_r      # right split tuck width
    th = _clamp(0.018 * Lm, 1.8, 3.0)
    # the tuck flaps hang from the full-height lid; the front wall tops out at hf -> cut the catch
    # slits just under the front wall's top edge, centred under each split tuck
    cy = Wm + hf - max(2.6, th * 1.5)
    return [_S("front", (cx - r) / 2.0, cy, max(8.0, 0.62 * wl), th, "h",
               "Front-wall receiving slit under the left split TUCK FLAP (lock tab lands on it)"),
            _S("front", (cx + r + Lm) / 2.0, cy, max(8.0, 0.62 * wr), th, "h",
               "Front-wall receiving slit under the right split TUCK FLAP (lock tab lands on it)")]


def _slits_shoe_box_hinged(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    tw = 0.74 * Lm
    td = min(0.38 * Hm, 0.66 * Wm)
    inset = min(6.0, tw * 0.05)
    ln = max(10.0, 0.70 * (tw - 2.0 * inset))
    th = _clamp(0.018 * Lm, 1.8, 3.0)
    return [_S("front", Lm / 2.0, Wm + Hm - td, ln, th, "h",
               "Front-wall receiving slit opposite the wide TUCK FLAP tip")]


def _slits_double_lid_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    gap_w = max(16.0, 0.09 * Lm)
    tuck_w = (Lm - gap_w) / 2.0 - 0.04 * Lm
    td = min(0.42 * Hm, 0.70 * Wm)
    x_l = 0.04 * Lm
    x_r = Lm - 0.04 * Lm - tuck_w
    inset = min(4.0, tuck_w * 0.08)
    ln = max(10.0, 0.68 * (tuck_w - 2.0 * inset))
    th = _clamp(0.018 * Lm, 1.8, 3.0)
    cy = Wm + Hm - td
    return [_S("front", x_l + tuck_w / 2.0, cy, ln, th, "h",
               "Front-wall receiving slit opposite the TUCK A tip"),
            _S("front", x_r + tuck_w / 2.0, cy, ln, th, "h",
               "Front-wall receiving slit opposite the TUCK B tip")]


def _slits_corner_crush_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    td = min(0.40 * Hm, 0.7 * Wm)
    inset = min(3.5, 0.06 * Lm)
    ln = max(10.0, 0.70 * (Lm - 2.0 * inset))
    th = _clamp(0.018 * Lm, 1.8, 3.0)
    return [_S("front", Lm / 2.0, Wm + Hm - td, ln, th, "h",
               "Front-wall receiving slit opposite the TUCK tip")]


def _slits_bowtie_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    td = min(0.40 * Hm, 0.7 * Wm)
    inset = min(3.5, 0.06 * Lm)
    ln = max(8.0, 0.70 * (Lm - 2.0 * inset))
    th = _clamp(0.018 * Lm, 1.8, 3.0)
    return [_S("front", Lm / 2.0, Wm + Hm - td, ln, th, "h",
               "Front-wall receiving slit opposite the TUCK tip (bow ears are decorative over-folds)")]


def _slits_eyeglasses_case_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    hf = 0.84 * Hm                        # scooped front wall height
    td = min(0.34 * Hm, 0.62 * Wm)
    tw = 0.46 * Lm
    inset = min(6.0, tw * 0.08)
    ln = max(8.0, 0.65 * (tw - 2.0 * inset))
    th = _clamp(0.018 * Lm, 1.8, 3.0)
    dip = min(0.30 * hf, 0.34 * Wm)       # centre scoop depth
    # 5 mm ABOVE the tuck tip line (the tuck now passes the slit) but kept below the pinch scoop
    # so the slit stays inside the wall polygon
    cy = min(Wm + Hm - td + 5.0, Wm + hf - dip - th * 1.4)
    return [_S("front", Lm / 2.0, cy, ln, th, "h",
               "Front-wall receiving slit under the pinch scoop, 5 mm above the TUCK FLAP tip")]


def _slits_business_card_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    hf = 0.86 * Hm                        # scooped front wall height
    dip = 0.24 * hf                       # centre scoop depth
    tw = 0.56 * Lm
    td = min(0.34 * Hm, 0.60 * Wm)
    inset = min(4.0, tw * 0.07)
    ln = max(8.0, 0.64 * (tw - 2.0 * inset))
    th = _clamp(0.018 * Lm, 1.8, 2.8)
    cy = min(Wm + Hm - td + 5.0, Wm + hf - dip - th * 1.4)
    return [_S("front", Lm / 2.0, cy, ln, th, "h",
               "Front-wall receiving slit under the thumb scoop, 5 mm above the TUCK FLAP tip")]


def _slits_envelope_clasp_mailer(L, W, H, t):
    Lm, Wm = L + t, W + t
    fl_t = min(0.72 * Wm, 0.86 * Lm)      # pointed flap length
    cw = 0.28 * Lm                        # clasp tongue width (tip0..tip1)
    ch = min(0.17 * Wm, 0.26 * fl_t)      # clasp tongue depth
    # the tongue folds back over the pointed flap: its rounded tip lands fl_t - ch from the top edge.
    # the bottom flap overlaps the back panel from 0.58*Wm downward -> keep the slit clear above it.
    tip_d = fl_t - ch
    th = _clamp(0.07 * ch, 2.0, 2.6)
    band_lo = tip_d + 1.4 + th / 2.0
    band_hi = 0.58 * Wm - 1.4 - th / 2.0
    if band_hi >= band_lo:
        d = _clamp(tip_d + 0.13 * ch, band_lo, band_hi)
    else:                                 # tiny envelope: hug the tongue tip, stay inside the panel
        d = _clamp(tip_d + 0.10 * ch, th / 2.0 + 1.2, Wm - th / 2.0 - 1.2)
    ln = max(10.0, 0.62 * cw)
    return [_S("back", Lm / 2.0, d, ln, th, "h",
               "Back-panel receiving slit for the TUCK CLASP tongue tip (mirrored slit cut in the pointed flap)"),
            _S("flap", Lm / 2.0, -d, ln, th, "h",
               "Pointed-flap receiving slit for the TUCK CLASP tongue (the same slot punched through both layers)")]


def _slits_watch_pillow_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    tw = 0.34 * Lm
    td = min(0.30 * Hm, 0.55 * Wm)
    ln = max(8.0, 0.72 * tw)
    th = _clamp(0.018 * Lm, 1.8, 2.8)
    return [_S("front", Lm / 2.0, Wm + Hm - td, ln, th, "h",
               "Front-wall receiving slit opposite the CLASP tip")]


def _slits_flip_top_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    tuck_d = max(10.0, min(60.0, 0.55 * Hm))   # front skirt depth over the outside of the front wall
    cy = Wm + Hm - tuck_d
    ln = max(12.0, min(0.16 * Lm, 46.0))
    th = _clamp(0.018 * Lm, 1.8, 3.0)
    return [_S("front", 0.14 * Lm, cy, ln, th, "h",
               "Front-wall corner catch slit opposite the left end of the FRONT SKIRT bottom edge"),
            _S("front", 0.86 * Lm, cy, ln, th, "h",
               "Front-wall corner catch slit opposite the right end of the FRONT SKIRT bottom edge")]


def _slits_vinyl_lp_mailer(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    skirt_d = max(10.0, min(0.52 * Hm, Hm - 4.0))
    cy = Wm + Hm - skirt_d
    ln = max(12.0, min(0.14 * Lm, 46.0))
    th = _clamp(0.018 * Lm, 1.8, 3.0)
    return [_S("front", 0.12 * Lm, cy, ln, th, "h",
               "Front-wall corner catch slit opposite the left end of the FRONT SKIRT bottom edge"),
            _S("front", 0.88 * Lm, cy, ln, th, "h",
               "Front-wall corner catch slit opposite the right end of the FRONT SKIRT bottom edge")]


def _slits_angled_tuck_box(L, W, H, t):
    Lm, Wm, Hm = L + t, W + t, H + t
    Hr = max(0.5 * Hm, 0.64 * Hm)         # low right wall height
    inset = min(0.12 * Wm, 12.0)
    td = min(0.34 * Hr, 0.45 * Wm)        # tuck depth inside the low wall
    tw = Wm - 2.0 * inset
    ln = max(8.0, 0.66 * tw)
    th = _clamp(0.018 * Lm, 1.8, 2.8)
    return [_S("right", Lm + Hr - td, Wm / 2.0, ln, th, "v",
               "Low right side-wall receiving slit opposite the TUCK FLAP tip (tuck folds inside the low wall)")]


def _slits_cake_popup_handle_box(L, W, H, t):
    """1-piece pop-up handle cake box: the front and back walls are unglued drop-down flaps hinged
    on the base; the lid's end lock flaps drop down outside them and their centred lock tongues
    land on one catch slit on each wall at the tongue tip line.  Sizes come from the builder's
    own lip_dims() so flap tongue and slit stay 1:1."""
    from . import structures_wave5 as w5
    Lm, Wm, Hm = L + t, W + t, H + t
    ld = w5.lip_dims(Wm, Hm)
    th = _clamp(0.018 * Wm, 1.8, 3.0)
    slit_len = max(8.0, ld["tab_w"] - 6.0)
    z_tip = Hm - ld["lf"] - ld["tab_h"]          # tongue tip height above the base
    cy_z = z_tip + th / 2.0 + 0.5                # slit bottom sits 0.5 mm above the tongue tip
    # wall faces in builder flat coords (y down): back wall rect(0, -Hm, Wm, 0) -> z = -y;
    # front wall rect(0, Lm, Wm, Lm + Hm) -> z = y - Lm
    return [_S("back", Wm / 2.0, -cy_z, slit_len, th, "h",
               "Back-wall receiving slit at the LID BACK FLAP lock tongue tip line"),
            _S("front", Wm / 2.0, Lm + cy_z, slit_len, th, "h",
               "Front-wall receiving slit at the LID FRONT FLAP lock tongue tip line")]


_SLIT_PLAN = {
    "burger-clamshell": _slits_burger_clamshell,
    "bento-lunch-box": _slits_bento_lunch_box,
    "egg-carton-6": _slits_egg_carton_6,
    "donut-flat-box": _slits_donut_flat_box,
    "shoe-box-hinged": _slits_shoe_box_hinged,
    "double-lid-mailer": _slits_double_lid_mailer,
    "corner-crush-mailer": _slits_corner_crush_mailer,
    "bowtie-mailer": _slits_bowtie_mailer,
    "eyeglasses-case-box": _slits_eyeglasses_case_box,
    "business-card-box": _slits_business_card_box,
    "envelope-clasp-mailer": _slits_envelope_clasp_mailer,
    "watch-pillow-box": _slits_watch_pillow_box,
    "flip-top-box": _slits_flip_top_box,
    "vinyl-lp-mailer": _slits_vinyl_lp_mailer,
    "angled-tuck-box": _slits_angled_tuck_box,
    "cake-popup-handle-box": _slits_cake_popup_handle_box,
}


# --------------------------------------------------------------------------- slit carving

def _stadium(cx, cy, length, height, orient="h", n=6):
    """Stadium loop, long axis along flat x ('h') or flat y ('v')."""
    pts = g.stadium_loop(0.0, 0.0, max(length, height), height, n=n)
    if orient == "v":
        pts = [(-y, x) for x, y in pts]       # rotate 90 deg: long axis along flat y
    return [(cx + x, cy + y) for x, y in pts]


def _loop_inside(poly, loop, eps=0.02):
    for x, y in loop:
        if not g.point_in_poly((x, y), poly):
            return False
    return True


def _fit_slit(face_poly, cx, cy, length, height, orient, margin=1.2):
    """Clamp a slit loop inside `face_poly`; shifts toward the polygon centroid / shrinks if needed."""
    x0, y0, x1, y1 = g.poly_bbox(face_poly)
    long_dim = (x1 - x0) if orient == "h" else (y1 - y0)
    thin_dim = (y1 - y0) if orient == "h" else (x1 - x0)
    m = min(margin, max(0.4, 0.25 * thin_dim), max(0.4, 0.25 * long_dim))
    height = max(1.0, min(height, max(1.0, thin_dim - 2.0 * m)))
    length = max(3.0, min(length, max(3.0, long_dim - 2.0 * m)))
    if orient == "h":
        cx = _clamp(cx, x0 + m + length / 2.0, x1 - m - length / 2.0)
        cy = _clamp(cy, y0 + m + height / 2.0, y1 - m - height / 2.0)
    else:
        cx = _clamp(cx, x0 + m + height / 2.0, x1 - m - height / 2.0)
        cy = _clamp(cy, y0 + m + length / 2.0, y1 - m - length / 2.0)
    loop = _stadium(cx, cy, length, height, orient)
    if _loop_inside(face_poly, loop):
        return loop
    # Non-rectangular face (e.g. scooped front wall): walk the centre toward the polygon centroid
    # in small steps and shrink the slit until every point is inside the panel.
    ccx, ccy = g.poly_centroid(face_poly)
    best = None
    for step in range(0, 21):
        t = step / 20.0
        sx = cx + (ccx - cx) * t
        sy = cy + (ccy - cy) * t
        for shrink in (1.0, 0.85, 0.7, 0.55, 0.4, 0.28):
            lp = _stadium(sx, sy, length * shrink, height * min(1.0, shrink + 0.15), orient)
            if _loop_inside(face_poly, lp):
                return lp
            best = lp
    return best


def _label_box(cx, cy, size, text):
    """Approximate 2D annotation glyph box (label line + smaller size sub-line)."""
    w = max(1.0, 0.60 * len(text) * size * 0.92)
    return (cx - w / 2.0, cy - 1.25 * size, cx + w / 2.0, cy + 1.65 * size)


def _overlap(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def clear_label_position(poly, text, size, cx, cy, slit_boxes):
    """Move a panel label (when possible) so it never covers a lock_slit cut line on 2D.

    Only called for faces that received a lock_slit. The label is re-centred in the larger
    clear band above/below (horizontal slit) or left/right (vertical slit) of the slit.
    """
    if not slit_boxes:
        return cx, cy, size
    box = _label_box(cx, cy, size, text)
    if not any(_overlap(box, sb) for sb in slit_boxes):
        return cx, cy, size
    x0, y0, x1, y1 = g.poly_bbox(poly)
    pad = max(1.0, 0.55 * size)
    best = None
    for sb in slit_boxes:
        if not _overlap(box, sb):
            continue
        sw, sh = sb[2] - sb[0], sb[3] - sb[1]
        cands = []
        if sw >= sh:      # horizontal slit -> try above / below
            cands.append((cx, (y0 + sb[1] - pad) / 2.0))
            cands.append((cx, (sb[3] + pad + y1) / 2.0))
        else:             # vertical slit -> try left / right
            cands.append(((x0 + sb[0] - pad) / 2.0, cy))
            cands.append(((sb[2] + pad + x1) / 2.0, cy))
        for nx, ny in cands:
            nb = _label_box(nx, ny, size, text)
            if nb[0] < x0 + 0.5 or nb[2] > x1 - 0.5 or nb[1] < y0 + 0.5 or nb[3] > y1 - 0.5:
                continue
            if not g.point_in_poly((nx, ny), poly):
                continue
            if any(_overlap(nb, s2) for s2 in slit_boxes):
                continue
            score = min(nx - x0, x1 - nx, ny - y0, y1 - ny)
            if best is None or score > best[0]:
                best = (score, nx, ny)
    if best:
        return best[1], best[2], size
    return cx, cy, size


def add_receiving_slits(structure, res, L, W, H, t):
    """Append the structure's die-cut receiving slits (`kind='lock_slit'`) to res['holes']."""
    plan = _SLIT_PLAN.get(structure)
    if not plan:
        return []
    faces = {f["id"]: f for f in res["faces"]}
    added = []
    for spec in plan(L, W, H, t):
        fc = faces.get(spec["face"])
        if fc is None:
            continue
        loop = _fit_slit(fc["poly"], spec["cx"], spec["cy"], spec["length"], spec["height"], spec["orient"])
        if not loop:
            continue
        res["holes"].append({"points": loop, "face": spec["face"], "kind": SLIT_KIND})
        added.append({"face": spec["face"], "note": spec["note"]})
    return added


# --------------------------------------------------------------------------- audit registry (29)

def _row(name, status, tabs, target_faces, slit_count, reason, before, after):
    return {"name": name, "status": status, "tabs": tabs, "target_faces": target_faces,
            "slit_count": slit_count, "reason": reason, "before": before, "after": after}


LOCK_SLIT_AUDIT = {
    "cake-popup-handle-box": _row(
        "Pop-Up Handle Cake Box", "slit_added", "LID END LOCK FLAPS x2 (back + front, fold down outside the drop-down end walls)", ["front", "back"], 2,
        "The lid's back and front end flaps drop down outside the unglued drop-down end walls; each centred lock tongue needs a die-cut receiving slit at its tip line so the walls stay locked upright until they are released to open.",
        "LID END LOCK FLAPS present, back and front walls plain (0 holes)", "1 horizontal CUT slit on each of the back and front walls, centred opposite the lock tongue tip"),
    # ---- slit_added (16): a lock tab / wing / ear / clasp tongue / skirt tip folds OVER a panel
    "burger-clamshell": _row(
        "Burger Clamshell", "slit_added", "LOCK TAB (front, folds down outside the front wall)", ["front"], 1,
        "Trapezoid lock tab hangs outside the front wall; the wall needs a die-cut receiving slit at the tab tip line so the tab clicks in.",
        "LOCK TAB present, front wall plain (0 holes)", "1 horizontal CUT slit on the front wall, centred opposite the LOCK TAB tip"),
    "bento-lunch-box": _row(
        "Bento Lunch Box", "slit_added", "LOCK WING x2 (fold down outside the left/right side walls)", ["left", "right"], 2,
        "Side lock wings fold down over the side walls; each wall gets a die-cut receiving slit at the wing tip line. Front tuck stays friction-fit inside the front wall.",
        "LOCK WING x2 present, side walls plain", "1 CUT slit on each side wall opposite the LOCK WING tip"),
    "egg-carton-6": _row(
        "6-Egg Carton", "slit_added", "LOCK EAR x2 (fold outside the side walls)", ["left", "right"], 2,
        "Side lock ears fold down outside the side walls; each wall gets a die-cut receiving slit at the ear tip line. Front LOCK TUCK stays friction-fit inside the front wall.",
        "LOCK EAR x2 present, side walls plain", "1 CUT slit on each side wall opposite the LOCK EAR tip"),
    "donut-flat-box": _row(
        "Donut Flat Box", "slit_added", "TUCK FLAP x2 with LOCK TAB (split outer tucks either side of the thumb scoop)", ["front"], 2,
        "Two split front tuck flaps; the short front wall gets two catch slits just under its top edge, centred under each tuck.",
        "TUCK FLAP x2 present, front wall plain", "2 CUT slits on the short front wall under each split tuck"),
    "shoe-box-hinged": _row(
        "Hinged Shoe Box", "slit_added", "TUCK FLAP (wide front tuck)", ["front"], 1,
        "Wide front tuck flap slides inside the front wall; the wall gets a receiving slit at the tuck tip line so the lid stays locked.",
        "TUCK FLAP present, front wall plain", "1 horizontal CUT slit on the front wall opposite the TUCK FLAP tip"),
    "double-lid-mailer": _row(
        "Double-Lid Mailer", "slit_added", "TUCK A + TUCK B (twin front tucks)", ["front"], 2,
        "Twin front tuck flaps side by side; the front wall gets two catch slits centred under each tuck (clear of the return tear perforations).",
        "TUCK A/B present, front wall has only tear perforations", "2 CUT slits on the front wall opposite the TUCK A and TUCK B tips"),
    "corner-crush-mailer": _row(
        "Corner-Crush Mailer", "slit_added", "TUCK (front tuck)", ["front"], 1,
        "Front tuck flap needs a catch slit in the front wall at the tuck tip line.",
        "TUCK present, front wall plain", "1 horizontal CUT slit on the front wall opposite the TUCK tip"),
    "bowtie-mailer": _row(
        "Bowtie Mailer", "slit_added", "TUCK (front tuck); BOW EAR x2 are decorative over-folds", ["front"], 1,
        "Front tuck gets a catch slit in the front wall. The swallow-tail bow ears only sit against the side walls decoratively, so no side slit is cut.",
        "TUCK present, front wall plain", "1 horizontal CUT slit on the front wall opposite the TUCK tip"),
    "eyeglasses-case-box": _row(
        "Eyeglasses Case Box", "slit_added", "TUCK FLAP (front tuck)", ["front"], 1,
        "Front tuck flap under the pinch-scooped front wall; the catch slit sits just below the scoop opposite the tuck tip.",
        "TUCK FLAP present, scooped front wall plain", "1 horizontal CUT slit below the pinch scoop on the front wall"),
    "business-card-box": _row(
        "Business Card Box", "slit_added", "TUCK FLAP (front tuck)", ["front"], 1,
        "Front tuck flap under the thumb-scooped front wall; the catch slit sits just below the scoop opposite the tuck tip.",
        "TUCK FLAP present, scooped front wall plain", "1 horizontal CUT slit below the thumb scoop on the front wall"),
    "envelope-clasp-mailer": _row(
        "Envelope Clasp Mailer", "slit_added", "TUCK CLASP (rounded tongue folded over the pointed flap tip)", ["back", "flap"], 2,
        "Clasp envelope construction: the clasp slot is punched through both the pointed flap and the back panel where the tongue tip lands.",
        "TUCK CLASP present, back panel & flap plain", "2 aligned CUT slits (pointed flap + back panel) at the clasp tongue tip line"),
    "watch-pillow-box": _row(
        "Watch Pillow Box", "slit_added", "CLASP (0.34-L front tab)", ["front"], 1,
        "Front clasp tab needs a receiving slit in the front wall at the clasp tip line.",
        "CLASP present, front wall plain", "1 horizontal CUT slit on the front wall opposite the CLASP tip"),
    "flip-top-box": _row(
        "Flip-Top Box", "slit_added", "FRONT SKIRT (drops down outside the front wall)", ["front"], 2,
        "Full-width front skirt drops over the front wall; two corner catch slits in the front wall at the skirt's bottom-edge line lock the lid like a pizza box.",
        "FRONT SKIRT present, front wall plain", "2 horizontal CUT corner catch slits on the front wall at the skirt edge line"),
    "vinyl-lp-mailer": _row(
        "Vinyl LP Mailer", "slit_added", "FRONT SKIRT (drops down outside the front wall) + decorative bumper wings", ["front"], 2,
        "Full-width front skirt drops over the front wall; two corner catch slits in the front wall at the skirt's bottom-edge line lock the lid. Bumper wings stay protective over-folds.",
        "FRONT SKIRT present, front wall plain", "2 horizontal CUT corner catch slits on the front wall at the skirt edge line"),
    "angled-tuck-box": _row(
        "Angled Tuck Box", "slit_added", "TUCK FLAP (tucked inside the low right wall)", ["right"], 1,
        "Roof tuck flap folds down inside the low right side wall; the low wall gets a receiving slit at the tuck tip line.",
        "TUCK FLAP present, low side wall plain", "1 vertical-axis CUT slit on the low right side wall opposite the TUCK FLAP tip"),

    # ---- already_done (3): receiving slots already shipped before this audit
    "mailer-box": _row(
        "Mailer Box", "already_done", "CORNER EAR x4, LID EAR x2, TUCK FLAP; rolled inner-wall lock tabs", ["base"], 4,
        "FEFCO 0427 roll-end mailer: the 4 base lock slots (kind='slot') already receive the locking tabs of the double rolled side walls. The front tuck flap slides inside the front wall (friction); corner/lid ears are friction folds.",
        "4 base lock slots already present (receiving the rolled inner-wall tabs)", "unchanged — verified the 4 base slots align with the inner-wall tabs; no extra hole added"),
    "lipstick-slim-carton": _row(
        "Lipstick Slim Carton", "already_done", "TUCK top + bottom (straight tuck)", ["front"], 2,
        "Straight-tuck carton with the safety-tuck detail already cut: 2 safety-tuck lock slits (kind='slot') either side of the oval thumb notch on the front panel. Tuck tips are otherwise friction-fit inside the front wall.",
        "2 safety-tuck lock slits + thumb notch already present on the front panel", "unchanged — existing safety-tuck slits verified inside the front panel"),
    # ---- friction_fit (11): plain tuck inside the wall, self-locking base, or glue / telescopic lid
    "tuck-end-carton": _row(
        "Reverse Tuck End Carton", "friction_fit", "TUCK x2 (top front, bottom back)", [], 0,
        "ECMA A20.20.03.01 reverse tuck end: both tuck flaps slip inside the end closures and are held by friction with the dust flaps. Real cartons carry no receiving slit (an optional thumb notch exists as a generator option).",
        "plain tuck-end carton, no receiving slit", "no hole added — friction-fit tuck (documented)"),
    "straight-tuck-end": _row(
        "Straight Tuck End Carton", "friction_fit", "TUCK x2 (both on the front)", [], 0,
        "ECMA A20.20.03.03 straight tuck end: tuck flaps slip inside the end closures, friction-fit with the dust flaps. No receiving slit in the real construction.",
        "plain tuck-end carton, no receiving slit", "no hole added — friction-fit tuck (documented)"),
    "auto-lock-bottom": _row(
        "Auto-Lock Bottom Box", "friction_fit", "SIDE LOCK x2, LOCK (BACK) with notch, LOCK (FRONT) with tongue, TUCK top", [], 0,
        "ECMA A60.20 crash-lock / auto-lock bottom: the bottom locks by its own die-cut major flaps (semicircular tongue Ø = notch Ø + 4 mm) and 45° glue-web crease — a self-locking interlock, not a receiving hole. Top tuck is friction-fit.",
        "self-locking crash bottom + friction tuck", "no hole added — self-locking flaps (documented)"),
    "snap-lock-bottom": _row(
        "Snap-Lock / 1-2-3 Bottom Box", "friction_fit", "1 / 2 / 3 bottom flaps with lock tongue, TUCK top", [], 0,
        "ECMA A55.20 1-2-3 snap-lock bottom: the front flap's lock tongue snaps under the notched back flap — the flaps interlock with each other, no separate receiving slit. Top tuck is friction-fit.",
        "1-2-3 self-locking bottom + friction tuck", "no hole added — interlocking flaps (documented)"),
    "euro-hang-box": _row(
        "Euro Hang Box", "friction_fit", "TUCK (inside the back panel)", [], 0,
        "Retail tuck carton: the top tuck slips inside the back panel (friction-fit); the header euro slot is a hang hole, not a lock.",
        "friction tuck inside the back", "no hole added — friction-fit tuck (documented)"),
    "tear-away-display-box": _row(
        "Tear-Away Display Box", "friction_fit", "TUCK (front tuck lid)", [], 0,
        "Shelf-ready carton: lid tuck slips inside the front panel, friction-fit; the perforated rip panel is the opening feature.",
        "friction tuck inside the front", "no hole added — friction-fit tuck (documented)"),
    "cookie-window-carton": _row(
        "Cookie Window Carton", "friction_fit", "TUCK top + bottom", [], 0,
        "Low tuck-end bakery carton: both tucks slip inside the closures with dust flaps, friction-fit; the windows are display cutouts.",
        "friction tuck top + bottom", "no hole added — friction-fit tuck (documented)"),
    "dropper-serum-box": _row(
        "Dropper Serum Box", "friction_fit", "TUCK top + bottom, NECK LOCK (inner flap)", [], 0,
        "Straight-tuck tube: tucks slip inside the closures (friction-fit); the NECK LOCK is an inward-folding cradle flap, not a lock tab.",
        "friction tuck top + bottom, inner neck lock flap", "no hole added — friction-fit tuck (documented)"),
    "blister-pharma-carton": _row(
        "Blister Pharma Carton", "friction_fit", "TUCK top + bottom", [], 0,
        "Reverse tuck carton with tamper-evident tear perforations: tucks slip inside the closures, friction-fit.",
        "friction tuck top + bottom", "no hole added — friction-fit tuck (documented)"),
    "cd-sleeve": _row(
        "CD Pocket Sleeve", "friction_fit", "GLUE EAR x2 (folded 180° inside)", [], 0,
        "Square pocket sleeve: top and bottom glue ears bond 180° inside; there is no tuck/lock tab to receive. The thumb cutout is the opening feature.",
        "glue ears only, no lock tab", "no hole added — glue-closed sleeve (documented)"),
    "heart-box": _row(
        "Heart Gift Box", "friction_fit", "GLUE TAB x18 per tray/lid hull walls", [], 0,
        "Two-piece telescopic heart box: the enlarged lid drops over the base tray; walls bond with glue tabs. No tuck/lock tab needs a receiving slit.",
        "two-piece telescopic lid + glue tabs", "no hole added — telescopic lid / glue-sealed (documented)"),
    "long-carry-mailer": _row(
        "Long Carry Mailer", "friction_fit", "TOP TUCK TAB (centre, with thumb notch) + HIDDEN LOCK TAB across the front-wall / inner-lid fold", [], 0,
        "5-panel double-lid carry box (user CAD 2026-12-24): the outer lid's top tuck tab folds down outside the front wall (friction) and the hidden lock tab is already cut into the blank across the 121 mm fold slit — the CAD has no separate receiving slit or lock hole.",
        "CAD front wall + back wall plain; hidden lock tab cut in the blank", "no hole added — tuck + hidden lock tab folds (documented)"),
}


def audit_row(slug):
    return LOCK_SLIT_AUDIT.get(slug)


def audit_slugs_by_status(status):
    return [s for s, r in LOCK_SLIT_AUDIT.items() if r["status"] == status]


# --------------------------------------------------------------------------- spec-sheet rows

# one extra "formulas" row per slit_added structure so the generator / PDF spec sheet names the slit
SPEC_ROWS = {
    "burger-clamshell": ("Receiving slit (front wall)", "0.78 × lock-tab tip width × clamp(0.022·L, 1.8, 3.0) mm, centred on the LOCK TAB tip line"),
    "bento-lunch-box": ("Receiving slits (side walls ×2)", "0.78 × wing length × clamp(0.10·w, 2.0, 3.2) mm, one per side wall at the LOCK WING tip line"),
    "egg-carton-6": ("Receiving slits (side walls ×2)", "0.80 × ear straight edge × clamp(0.10·ew, 1.8, 3.0) mm, one per side wall at the LOCK EAR tip line"),
    "donut-flat-box": ("Receiving slits (front wall ×2)", "0.62 × split-tuck width × clamp(0.018·L, 1.8, 3.0) mm, under each TUCK FLAP just below the short front wall's top edge"),
    "shoe-box-hinged": ("Receiving slit (front wall)", "0.70 × tuck width × clamp(0.018·L, 1.8, 3.0) mm, centred on the TUCK FLAP tip line"),
    "double-lid-mailer": ("Receiving slits (front wall ×2)", "0.68 × tuck width × clamp(0.018·L, 1.8, 3.0) mm, one under each of TUCK A / TUCK B"),
    "corner-crush-mailer": ("Receiving slit (front wall)", "0.70 × tuck width × clamp(0.018·L, 1.8, 3.0) mm, centred on the TUCK tip line"),
    "bowtie-mailer": ("Receiving slit (front wall)", "0.70 × tuck width × clamp(0.018·L, 1.8, 3.0) mm, centred on the TUCK tip line (bow ears stay decorative)"),
    "eyeglasses-case-box": ("Receiving slit (front wall)", "0.65 × tuck width × clamp(0.018·L, 1.8, 3.0) mm, just below the pinch scoop, opposite the TUCK FLAP tip"),
    "business-card-box": ("Receiving slit (front wall)", "0.64 × tuck width × clamp(0.018·L, 1.8, 2.8) mm, just below the thumb scoop, opposite the TUCK FLAP tip"),
    "envelope-clasp-mailer": ("Receiving slits (flap + back panel)", "0.62 × clasp width × clamp(0.07·clasp depth, 2.0, 2.6) mm, aligned slot punched through flap and back at the TUCK CLASP tongue tip line"),
    "watch-pillow-box": ("Receiving slit (front wall)", "0.72 × clasp width × clamp(0.018·L, 1.8, 2.8) mm, centred on the CLASP tip line"),
    "flip-top-box": ("Receiving slits (front wall ×2)", "min(0.16·L, 46) × clamp(0.018·L, 1.8, 3.0) mm at 0.14·L / 0.86·L on the FRONT SKIRT bottom-edge line"),
    "vinyl-lp-mailer": ("Receiving slits (front wall ×2)", "min(0.14·L, 46) × clamp(0.018·L, 1.8, 3.0) mm at 0.12·L / 0.88·L on the FRONT SKIRT bottom-edge line"),
    "angled-tuck-box": ("Receiving slit (low right side wall)", "0.66 × tuck width × clamp(0.018·L, 1.8, 2.8) mm, at the TUCK FLAP tip line inside the low wall"),
    "cake-popup-handle-box": ("Receiving slits (front + back walls)", "0.42·W − 6 mm × clamp(0.018·W, 1.8, 3.0) mm, one on each drop-down end wall centred on the LID END LOCK FLAP tongue tip line"),
}


def _patch_spec_rows():
    for slug, row in SPEC_ROWS.items():
        spec = g.STRUCTURES.get(slug)
        if not spec:
            continue
        rows = spec.setdefault("formulas", [])
        if not any(k == row[0] for k, _ in rows):
            rows.append(row)


_patch_spec_rows()
