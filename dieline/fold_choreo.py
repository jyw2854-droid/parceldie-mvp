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
        role = _tube_flap_role(lab, f, parent)
        if role == "glue":
            s, e = max(0.06, pe - 0.14), pe + 0.06
        elif role == "bottom_minor":
            s, e = ce + 0.02, ce + 0.18
        elif role == "bottom_closure":
            s, e = ce + 0.14, ce + 0.32
        elif role == "bottom_tuck":
            s, e = ce + 0.28, ce + 0.42
        elif role == "top_minor":
            s, e = ce + 0.12, ce + 0.28
        elif role == "top_closure":
            s, e = ce + 0.24, ce + 0.42
        elif role == "top_tuck":
            s, e = ce + 0.38, ce + 0.52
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
        # a tuck/lock on top of a closure must start near the closure's end
        if role in ("top_tuck", "bottom_tuck") and pw:
            s = max(s, pw[1] - 0.06)
            e = min(1.0, max(s + 0.10, e))
        chain_win[fid] = _clamp_window(s, e)
    return chain_win


def _tube_flap_role(lab, f, parent):
    if _has(lab, ("GLUE", "SEAL FIN")):
        return "glue"
    if lab.strip().isdigit():
        return "num"
    if _has(lab, ("TUCK", "LOCK", "MAGNET", "HANDLE", "CARRY FLAP", "CLASP", "EAR", "HOOK")):
        return "top_tuck"
    if _has(lab, ("DUST", "MINOR", "TURN-IN", "TUCK-IN", "GUSSET")):
        return "top_minor"
    # which side?
    cy = _centroid(f["poly"])[1]
    py = _centroid(parent["poly"])[1] if parent else cy
    top = cy <= py
    if _has(lab, ("MAJOR", "TOP FLAP", "BOTTOM FLAP", "TOP", "BOTTOM", "LID", "BASE", "ROOF",
                  "CAN TOP", "END CAP", "CLOSURE", "DISC", "TURN-IN")):
        return "top_closure" if top else "bottom_closure"
    return "top_closure" if top else "bottom_closure"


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
    return wins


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
    # the tuck flap only turns after the lid has landed
    for fid, f in by_id.items():
        if (f.get("label") or "").upper() == "TUCK FLAP":
            out[fid] = _clamp_window(0.78, 0.94)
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
