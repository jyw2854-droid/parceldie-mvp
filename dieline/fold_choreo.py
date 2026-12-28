"""Automatic staggered fold choreography (fold_s / fold_e) for every ParcelDie structure.

Each hinged face gets a timing window [fold_s, fold_e] inside the 0..1 fold slider: the hinge
only rotates while the slider is inside its window (local = clamp((s - fold_s)/(fold_e - fold_s))).
`three-lite.js::_rawPoint` and `geometry.fold_transforms` already honour these windows.

The helper is structure-aware — it reads each face's label, hinge tree depth, part and hinge
orientation (flat panel chains for tube structures vs. base-rooted boxes) and assigns a realistic
assembly order:

    dust flaps / inner walls / glue tabs  ->  side / front / back walls  ->  main lid
                                          ->  tuck flaps / lock tabs / lid ears

With the slider at 0 everything is flat, at 0.5 the box is caught mid-assembly with walls up and
lid closing (no flap slamming through a wall it has not cleared yet), and at 1 every window has
reached 1 so the box closes exactly as before.

Structures that already ship a handcrafted choreography (long-carry-mailer) are left untouched.
"""
from __future__ import annotations

import math

# label keywords ------------------------------------------------------------------
_GLUE_KW = ("GLUE", "PASTE", "SEAM", "SEAL FIN")
_EARLY_KW = ("DUST", "CORNER", "ROLL", "INNER WALL", "INNER LIP", "RIM", "BUMPER", "GUSSET",
             "TURN-IN", "FOLD-OVER", "LINER", "DIVIDER", "SIDE FLAP", "END FLAP", "SCALLOP",
             "NECK LOCK", "SIDE LOCK")
_LATE_KW = ("TUCK", "LOCK", "MAGNET", "HOOK", "CLASP", "SKIRT", "LIP", "TONGUE", "EAR", "TAB",
            "HANDLE", "CARRY FLAP", "PEEL-SEAL")
_LID_KW = ("LID", "COVER", "ROOF", "TOP", "CROWN", "PETAL", "GABLE", "CANOPY")
_WALL_KW = ("WALL", "SIDE", "FRONT", "BACK", "PANEL", "SLEEVE", "WRAP", "END CAP", "BAND",
            "SPINE", "SHELF", "RISER", "BASE", "BOTTOM")


def _lab(fc) -> str:
    return (fc.get("label") or "").upper()


def _has(txt: str, kws) -> bool:
    return any(k in txt for k in kws)


def _win(fc) -> tuple | None:
    fs, fe = fc.get("fold_s"), fc.get("fold_e")
    if fs is None and fe is None:
        return None
    a = 0.0 if fs is None else float(fs)
    b = 1.0 if fe is None else float(fe)
    return (a, b)


def _clamp_window(s: float, e: float) -> tuple:
    s = max(0.0, min(0.94, float(s)))
    e = max(s + 0.03, min(1.0, float(e)))
    return (round(s, 3), round(e, 3))

def _centroid(poly):
    xs = [p[0] for p in poly]
    ys = [p[1] for p in poly]
    return (sum(xs) / len(xs), sum(ys) / len(ys))


def _area(poly):
    a = 0.0
    for i in range(len(poly)):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % len(poly)]
        a += x1 * y2 - x2 * y1
    return abs(a) / 2.0


def _build_tree(faces):
    by_id = {f["id"]: f for f in faces}
    children = {}
    roots = []
    for f in faces:
        p = f.get("parent")
        if p and p in by_id:
            children.setdefault(p, []).append(f["id"])
        else:
            roots.append(f["id"])

    depth = {}
    order = []
    stack = [(r, 0) for r in roots]
    while stack:
        fid, d = stack.pop()
        if fid in depth:
            continue
        depth[fid] = d
        order.append(fid)
        for c in reversed(children.get(fid, [])):
            stack.append((c, d + 1))
    # ensure every face is present (broader parents / cycles safe-guard)
    for f in faces:
        if f["id"] not in depth:
            depth[f["id"]] = 0
            order.append(f["id"])
    return by_id, children, roots, depth, order


def _part_kind(part_id, root_face):
    ptxt = (part_id or "").lower()
    rlab = _lab(root_face) if root_face else ""
    if ptxt in ("lid", "cover", "top") or _has(rlab, ("LID", "COVER", "TOP")):
        if not _has(rlab, ("BASE", "PANEL")) or "LID" in rlab or "COVER" in rlab or ptxt == "lid":
            return "lid"
    if ptxt in ("collar", "neck", "tray", "sleeve", "insert", "divider"):
        return "mid"
    return "base"


_PART_SHIFT = {"base": 0.0, "mid": 0.14, "lid": 0.28}


# --------------------------------------------------------------------------- tube (upAxis y)
def _tube_windows(faces, by_id, children, roots, depth, order, part_of_root, part_kinds):
    """Panels strung along x (tube walls) fold in a chain; top/bottom flaps fold after them."""
    # Which faces belong to the wall chain? Vertical hinges join wall panels; a vertical-stack
    # pouch (front -> bottom gusset -> back) also continues its chain over horizontal hinges.
    chain_faces = set()
    for f in faces:
        if not f.get("hinge") or f.get("parent") not in by_id:
            continue
        (ax, ay), (bx, by) = f["hinge"]
        if abs(ax - bx) < abs(ay - by):
            chain_faces.add(f["id"])
    changed = True
    while changed:
        changed = False
        for f in faces:
            fid = f["id"]
            if fid in chain_faces or not f.get("hinge") or f.get("parent") not in by_id:
                continue
            lab = _lab(f)
            pid = f["parent"]
            if "GUSSET" in lab and children.get(fid):
                chain_faces.add(fid); changed = True
            elif pid in chain_faces and lab.strip() in ("BACK", "FRONT", "BACK WALL", "FRONT PANEL", "BACK PANEL"):
                chain_faces.add(fid); changed = True
    # chain depth per part
    chain_max = {}
    for fid in chain_faces:
        f = by_id[fid]
        pk = part_kinds[f["part"]]
        chain_max[pk] = max(chain_max.get(pk, 0), depth[fid])
    # chain windows
    chain_win = {}
    chain_end = {}
    for f in faces:
        fid = f["id"]
        if fid not in chain_faces or f.get("parent") not in by_id:
            continue
        (ax, ay), (bx, by) = f["hinge"]
        vertical = abs(ax - bx) < abs(ay - by)
        pk = part_kinds[f["part"]]
        d = depth[fid]
        shift = _PART_SHIFT[pk]
        D = max(2, chain_max.get(pk, d))
        step = min(0.07, 0.36 / (D - 1)) if D > 1 else 0.0
        s = 0.06 + step * (d - 1) + shift
        e = s + 0.22
        w = _clamp_window(s, e)
        chain_win[fid] = w
        chain_end[pk] = max(chain_end.get(pk, 0.0), w[1])
    # flaps
    for f in faces:
        fid = f["id"]
        if fid in chain_win:
            continue
        if not f.get("hinge") or f.get("parent") not in by_id:
            continue
        lab = _lab(f)
        parent = by_id[f["parent"]]
        pk = part_kinds[f["part"]]
        shift = _PART_SHIFT[pk]
        ce = chain_end.get(pk, 0.49 + shift)
        # attached panel's chain window end (the face this flap is hinged to)
        pe = chain_end.get(pk, 0.49 + shift)
        pw = _win(parent) or chain_win.get(parent["id"])
        if pw:
            pe = pw[1]
        cy = _centroid(f["poly"])[1]
        py = _centroid(parent["poly"])[1]
        top = cy < py
        role = _tube_flap_role(lab, f, parent, top)
        if role == "glue":
            s, e = max(0.06, pe - 0.14), pe + 0.06
        elif role == "bottom_minor":
            # minor (side / dust) flaps close 90° FIRST, then the major / closure flaps land
            # on top of them — 2026-12-26 audit: simultaneous minor+major folding made the
            # flaps X-cross at 70–85% (02, 09, 11) and the closure swept through the dust
            # flaps (03, 04).  Windows are now strictly sequential: minor -> closure -> tuck.
            s, e = ce + 0.00, ce + 0.14
        elif role == "bottom_closure":
            s, e = ce + 0.14, ce + 0.32
        elif role == "bottom_tuck":
            s, e = ce + 0.32, ce + 0.46
        elif role == "top_minor":
            s, e = ce + 0.06, ce + 0.20
        elif role == "top_closure":
            s, e = ce + 0.20, ce + 0.38
        elif role == "top_tuck":
            # A tuck on a closure lid folds WITH the lid (crease pre-broken): it stays vertical
            # and slides down inside the far wall.  Started after the lid had landed, it swept
            # through the back wall at 92–99 % (2026-12-26 audit: 06 + common E on 03–06).
            s, e = ce + 0.20, ce + 0.38
        elif role == "num":
            try:
                n = int(lab.strip())
            except ValueError:
                n = 1
            s = ce + 0.02 + 0.05 * max(0, n - 1)
            e = s + 0.14
        else:  # generic flap: side-agnostic early/late
            if top:
                s, e = ce + 0.16, ce + 0.34
            else:
                s, e = ce + 0.02, ce + 0.20
        # a bottom tuck on top of a closure must start near the closure's end
        if role == "bottom_tuck" and pw:
            s = max(s, pw[1] - 0.06)
            e = min(1.0, max(s + 0.10, e))
        chain_win[fid] = _clamp_window(s, e)
    return chain_win


def _tube_flap_role(lab, f, parent, top):
    """Role of a tube-structure flap.  `top` = the flap sits on the top edge (smaller flat y).

    Minor flaps hang on the SIDE (width) panels; major / closure flaps hang on the FRONT / BACK
    (length) panels.  The role decides whether the flap closes early (minor) or after the
    minor flaps are down (closure), and whether a tuck / lock tongue folds last.
    """
    side = "top" if top else "bottom"
    if _has(lab, ("GLUE", "SEAL FIN")):
        return "glue"
    if lab.strip().isdigit():
        return "num"
    # auto-lock bottom (ECMA A60.20.00.03): SIDE LOCK wings -> back lock flap -> front lock flap
    if "SIDE LOCK" in lab:
        return side + "_minor"
    if "LOCK (BACK)" in lab:
        return side + "_closure"
    if "LOCK (FRONT)" in lab:
        return side + "_tuck"
    if _has(lab, ("DUST", "MINOR", "TURN-IN", "TUCK-IN", "GUSSET")):
        return side + "_minor"
    if _has(lab, ("TUCK", "MAGNET", "HANDLE", "CARRY FLAP", "CLASP", "EAR", "HOOK")):
        return side + "_tuck"
    if _has(lab, ("MAJOR", "CLOSURE")):
        return side + "_closure"
    # generic TOP FLAP / BOTTOM FLAP: the flap hinged on a SIDE panel is the minor flap
    if parent is not None and "SIDE" in _lab(parent):
        return side + "_minor"
    return side + "_closure"


# --------------------------------------------------------------------------- z-up (base-rooted)
def _z_role(f, depth, pk, anc_roles):
    lab = _lab(f)
    if _has(lab, _GLUE_KW):
        return "glue"
    if "LID" in lab and ("EAR" in lab or "SKIRT" in lab):
        return "late"
    if _has(lab, _EARLY_KW):
        if "LID" in lab and "INNER" not in lab and "LIP" not in lab:
            return "lid"
        return "early"
    if _has(lab, _LATE_KW):
        if depth == 1 and lab.strip() in ("FRONT LIP", "END LIP", "LIP", "SIDE LIP"):
            return "wall"
        if depth == 1 and "HANDLE" in lab and "LID" not in lab and "TOP" not in lab:
            return "lid"
        return "late"
    if pk == "lid" and depth == 1:
        return "lid"
    if _has(lab, _LID_KW):
        if "lid" in anc_roles:
            return "wrap"
        return "lid"
    if _has(lab, _WALL_KW):
        if "lid" in anc_roles:
            return "wrap"
        return "wall"
    if "lid" in anc_roles:
        return "late"
    if depth == 1:
        return "wall"
    return "early"


_Z_BASE = {
    "glue": (0.02, 0.20),
    "early": (0.00, 0.26),
    "roll": (0.30, 0.50),
    "inner": (0.44, 0.64),
    "wall": (0.08, 0.42),
    "lid": (0.44, 0.74),
    "late": (0.78, 1.0),
    "wrap": (0.74, 0.94),
}


def _z_windows(faces, by_id, children, depth, order, part_kinds):
    out = {}
    role_of = {}
    # DFS from roots so ancestor roles are known
    for fid in order:
        f = by_id[fid]
        if not f.get("hinge") or f.get("parent") not in by_id:
            continue
        parent = by_id[f["parent"]]
        pk = part_kinds.get(f.get("part"), "base")
        shift = _PART_SHIFT[pk]
        d = depth[fid]
        anc = []
        cur = parent
        guard = 0
        while cur is not None and guard < 64:
            r = role_of.get(cur["id"])
            if r:
                anc.append(r)
            cur = by_id.get(cur.get("parent")) if cur.get("parent") in by_id else None
            guard += 1
        role = _z_role(f, d, pk, anc)
        lab = _lab(f)
        if role == "early" and "ROLL" in lab:
            role = "roll"
        if role == "early" and "INNER WALL" in lab:
            role = "inner"
        role_of[fid] = role
        parent_role = role_of.get(parent["id"])
        if role == "wrap" or parent_role == "wrap":
            # chain continuation after a lid: keep rolling around the box
            pwin = out.get(parent["id"])
            pe = pwin[1] if pwin else 0.74
            s, e = pe - 0.02, pe + 0.14
        elif pk == "lid" and role != "late":
            # detached lid / sleeve / collar: forms after the base has risen
            if role in ("glue", "early"):
                s, e = 0.60, 0.80
            elif role == "lid":
                s, e = (0.46, 0.76) if d == 1 else (0.56, 0.84)
            else:
                s, e = 0.46, 0.76
        else:
            s, e = _Z_BASE[role]
            # depth penalties for deep hinge chains
            if role == "wall" and d >= 2:
                s += 0.16 + 0.12 * (d - 2)
                e += 0.08 + 0.10 * (d - 2)
            elif role == "early" and d >= 3:
                s += 0.18 + 0.12 * (d - 3)
                e += 0.14 + 0.12 * (d - 3)
            elif role == "glue" and d >= 3:
                s += 0.26 + 0.20 * (d - 3)
                e += 0.26 + 0.20 * (d - 3)
            elif role == "late" and d >= 4:
                s = max(s, 0.84)
                e = 1.0
            elif role == "lid" and d >= 2:
                s += 0.04 * (d - 1)
                e = min(0.86, e + 0.04 * (d - 1))
            # part shift (collar forms between the base and the lid)
            shift = _PART_SHIFT[pk] if pk != "lid" else 0.0
            s += shift
            e += shift
        out[fid] = _clamp_window(s, e)
    return out


def windows_for(faces, up_axis="z", structure=None):
    """Return {face_id: (fold_s, fold_e)} for every hinged face."""
    if not faces:
        return {}
    by_id, children, roots, depth, order = _build_tree(faces)
    part_kinds = {}
    root_of_part = {}
    for fid in order:
        f = by_id[fid]
        part = f.get("part", "main")
        if part not in root_of_part and (not f.get("parent") or f["parent"] not in by_id):
            root_of_part[part] = f
    for f in faces:
        part = f.get("part", "main")
        if part not in part_kinds:
            root = root_of_part.get(part)
            part_kinds[part] = _part_kind(part, root)
    if up_axis == "y":
        wins = _tube_windows(faces, by_id, children, roots, depth, order, root_of_part, part_kinds)
    else:
        wins = _z_windows(faces, by_id, children, depth, order, part_kinds)
    if structure == "mailer-box":
        wins = _mailer_overrides(by_id, wins)
    if structure == "full-overlap-rsc":
        wins = _full_overlap_overrides(by_id, wins)
    if structure == "two-piece-box":
        wins = _two_piece_overrides(by_id, wins)
    if structure == "cupcake-carrier-4":
        wins = _cupcake_carrier_overrides(by_id, wins)
    if structure == "gable-box":
        wins = _gable_overrides(by_id, wins)
    if structure == "drawer-box":
        wins = _drawer_overrides(by_id, wins)
    if structure == "egg-carton-6":
        wins = _egg_carton_overrides(by_id, wins)
    if structure == "macaron-sleeve-tray":
        wins = _macaron_overrides(by_id, wins)
    if structure == "sandwich-wedge":
        wins = _sandwich_overrides(by_id, wins)
    if structure == "sleeve-box":
        wins = _sleeve_overrides(by_id, wins)
    if structure == "flip-top-box":
        wins = _flip_top_overrides(by_id, wins)
    return wins


def _flip_top_overrides(by_id, wins):
    """FEFCO 0426 tray with double self-locking front wall + hinged lid.

    Assembly order (matches FEFCO 0426 / dielinemaker's 0426 fold steps):
      end walls up -> corner ears folded in (4) -> back + front walls up ->
      front roll + inner front panel fold down (double front wall traps the front ears) ->
      lid ears + front tuck pre-fold on the standing lid -> lid closes ->
      lock tongues fold flat through the base slots.
    """
    out = dict(wins)
    plan = {
        "left": (0.04, 0.18), "right": (0.04, 0.18),
        "ear_b_left": (0.20, 0.30), "ear_b_right": (0.20, 0.30),
        "ear_f_left": (0.20, 0.30), "ear_f_right": (0.20, 0.30),
        "back": (0.32, 0.44), "front": (0.32, 0.44),
        "front_roll": (0.44, 0.54),
        "tongue_25": (0.52, 0.60), "tongue_50": (0.52, 0.60), "tongue_75": (0.52, 0.60),
        "front_inside": (0.60, 0.74),
        "lid_ear_l": (0.74, 0.84), "lid_ear_r": (0.74, 0.84), "front_tuck": (0.74, 0.84),
        "lid": (0.86, 0.97),
    }
    for fid, w in plan.items():
        if fid in by_id:
            out[fid] = _clamp_window(*w)
    return out


def _sleeve_overrides(by_id, wins):
    """FEFCO 0503 sleeve: the glue seam is factory-glued FLAT — it is pre-broken inward while the
    tube is still flat (0.00-0.10), then carried round by the last wall (side_b, 0.76-0.92) and
    seats on the bottom panel.  Left to the generic wrap schedule (0.90-1.00) the seam hung below
    the bottom and its cut edge swung up through the bottom panel at 96-99.8 % (2026-12-28
    promotion audit, 0.005 fold grid)."""
    out = dict(wins)
    if "glue" in by_id:
        out["glue"] = _clamp_window(0.0, 0.10)
    return out


def _sandwich_overrides(by_id, wins):
    """The sloped front lands at 0.50; the base glue tab folds flat UNDER the base only after the
    front has settled (0.52-0.68) — folding it with the front swept it across the base panel."""
    out = dict(wins)
    if "front_glue" in by_id:
        out["front_glue"] = _clamp_window(0.52, 0.68)
    return out


def _egg_carton_overrides(by_id, wins):
    """Walls up first (0.06-0.32) -> cup deck closes together with its lock tuck and lock ears
    (0.34-0.60): the tuck and ears ride the lid, stay perpendicular and slide down inside the
    front wall / outside the side walls.  The stock schedule closed the lid at 0-26 % while the
    walls were still rising, and the tuck/ears (0.78-1.0) swept through the walls."""
    out = dict(wins)
    plan = {"back": (0.06, 0.32), "front": (0.06, 0.32), "left": (0.06, 0.32), "right": (0.06, 0.32),
            "lid": (0.34, 0.60), "tuck": (0.34, 0.60), "ear_l": (0.34, 0.60), "ear_r": (0.34, 0.60)}
    for fid, w in plan.items():
        if fid in by_id:
            out[fid] = _clamp_window(*w)
    return out


def _macaron_overrides(by_id, wins):
    """Sleeve tube + tray + dividers all fold in their own tiles first (0.06-0.44), tabs last
    (0.24-0.42), so the parts can be seated into the finished sleeve along its open end.
    (Default part motion drove the folding tray, dividers and sleeve through each other.)"""
    out = dict(wins)
    plan = {"s_back": (0.06, 0.26), "s_front": (0.06, 0.26), "s_top": (0.24, 0.44), "s_glue": (0.44, 0.58),
            "t_back": (0.06, 0.28), "t_front": (0.06, 0.28), "t_left": (0.06, 0.28), "t_right": (0.06, 0.28),
            "t_tab_lt": (0.02, 0.14), "t_tab_lb": (0.02, 0.14), "t_tab_rt": (0.02, 0.14), "t_tab_rb": (0.02, 0.14),
            "d1_wall": (0.06, 0.28), "d2_wall": (0.06, 0.28)}
    for fid, w in plan.items():
        if fid in by_id:
            out[fid] = _clamp_window(*w)
    return out


def _drawer_overrides(by_id, wins):
    """Sleeve tube folds FIRST (same rhythm as its own walls) so the finished sleeve slides over
    the tray in one clean pass (the 70 % frame used to catch a half-folded sleeve mid-slide).
    The sleeve's glue seam is the same pre-broken (0.00-0.10) FEFCO 0503 seam as sleeve-box:
    folded last (0.90-1.00) it swung through the sleeve bottom at 98-99.8 % (2026-12-28 audit)."""
    out = dict(wins)
    plan = {"l_side_a": (0.06, 0.28), "l_top": (0.22, 0.42), "l_side_b": (0.38, 0.56),
            "l_glue": (0.0, 0.10)}
    for fid, w in plan.items():
        if fid in by_id:
            out[fid] = _clamp_window(*w)
    return out


def _two_piece_overrides(by_id, wins):
    """Telescope lid: fold the lid's own tabs + walls in the same early pass as the base tray
    (the lid part only lifts/hovers/drops after BOTH trays are folded, see _build_two_piece)."""
    out = dict(wins)
    for fid, f in by_id.items():
        if f.get("part") != "lid":
            continue
        lab = (f.get("label") or "").upper()
        if "GLUE TAB" in lab:
            out[fid] = _clamp_window(0.04, 0.20)
        elif "WALL" in lab or "PANEL" in lab:
            out[fid] = _clamp_window(0.10, 0.40)
    return out


def _cupcake_carrier_overrides(by_id, wins):
    """Insert shelf drops in (0.42-0.56) while the lid is still standing open; the dome lid only
    closes after the shelf is seated (0.60-0.82) and its four skirts tuck last (0.82-1.0)."""
    out = dict(wins)
    for fid, f in by_id.items():
        lab = (f.get("label") or "").upper()
        if "SKIRT" in lab or fid.startswith("sk_"):
            out[fid] = _clamp_window(0.82, 1.0)
        elif fid == "lid" or lab == "DOME LID":
            out[fid] = _clamp_window(0.60, 0.82)
    return out


def _gable_overrides(by_id, wins):
    """1-2-3 snap bottom: side tabs (1) -> back flap (2) -> front flap (3), each finishing before
    the next one sweeps past it (0.6 mm clip on the side tab at 70 % in the 2026-12-27 audit)."""
    out = dict(wins)
    plan = {
        "bot_side_side_l": (0.50, 0.62), "bot_side_side_r": (0.50, 0.62),
        "bot_back": (0.54, 0.66),
        "bot_front": (0.65, 0.79),
    }
    for fid, w in plan.items():
        if fid in by_id:
            out[fid] = _clamp_window(*w)
    return out


def _full_overlap_overrides(by_id, wins):
    """FEFCO 0203: the two full-depth major flaps (tf1/bf1 on the front panel, tf3/bf3 on the
    back panel) both cover the whole opening, so folding them together made them cross in
    mid-air (2026-12-26 audit: bf1↔bf3 226.8 mm at 70 %, tf1↔tf3 at 85 %).  Order:
    minor side flaps -> major on the front panel -> major on the back panel (on top of it).
    """
    out = dict(wins)
    plan = {
        "bf2": (0.49, 0.63), "bf4": (0.49, 0.63), "tf2": (0.55, 0.69), "tf4": (0.55, 0.69),
        "bf1": (0.63, 0.79), "bf3": (0.79, 0.95),
        "tf1": (0.69, 0.83), "tf3": (0.83, 0.97),
    }
    for fid, w in plan.items():
        if fid in out or fid in by_id:
            out[fid] = _clamp_window(*w)
    return out


def _mailer_overrides(by_id, wins):
    """FEFCO 0427: the lid's two side lock ears turn inward 90° FIRST, before the lid closes down.

    The ears hang off the lid's left / right edges; folding them fully while the lid is still
    open (ears finish before the lid hinge starts) keeps them from sweeping through the rolled
    side wall and lets them drop outside it as the lid lands.
    """
    out = dict(wins)
    ear_ids = [fid for fid in by_id if (by_id[fid].get("label") or "").upper() == "LID EAR"]
    lid_ids = [fid for fid in by_id if (by_id[fid].get("label") or "").upper() == "LID"]
    if not ear_ids or not lid_ids:
        return out
    ear_win = _clamp_window(0.40, 0.52)
    lid_win = _clamp_window(0.540, 0.80)
    for fid in ear_ids:
        out[fid] = ear_win
    for fid in lid_ids:
        out[fid] = lid_win
    # The tuck flap crease is pre-broken BEFORE the lid comes down (tuck turns 90° relative to
    # the lid, then lid + tuck close as one piece and the tuck drops inside the front wall).
    # 2026-12-26 audit: with lid_d = W − t the tuck crease sits 1.5 mm inside the front wall,
    # so turning the tuck AFTER the lid has landed swept it through the wall (85–90% clip).
    # Pre-folded tuck: 0 penetrations on a 0.01 slider grid.
    for fid, f in by_id.items():
        if (f.get("label") or "").upper() == "TUCK FLAP":
            out[fid] = _clamp_window(0.44, 0.54)
    return out


def assign_fold_windows(faces, up_axis="z", structure=None):
    """Assign fold_s / fold_e to every hinged face that has no handcrafted window yet.

    Returns the number of faces that received a window. If the structure already carries any
    fold window (a handcrafted choreography such as long-carry-mailer) it is preserved as-is.
    """
    if not faces:
        return 0
    if any(f.get("fold_s") is not None or f.get("fold_e") is not None for f in faces):
        return 0
    wins = windows_for(faces, up_axis=up_axis, structure=structure)
    n = 0
    for f in faces:
        w = wins.get(f.get("id"))
        if not w:
            continue
        f["fold_s"], f["fold_e"] = w
        n += 1
    return n


def local_progress(face, s: float) -> float:
    """How far a single face's hinge has turned at slider position s (0..1)."""
    w = _win(face)
    if not w:
        return max(0.0, min(1.0, s))
    a, b = w
    if b <= a:
        return 1.0
    return max(0.0, min(1.0, (s - a) / (b - a)))
