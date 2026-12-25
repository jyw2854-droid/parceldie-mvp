"""Receiving lock-slit audit tests (2026-12-24).

User feedback: "보면 도면이 종이 집어넣어서 고정 할때 고정하는 종이 넣는 구멍도 없어"

Covers the 29 tuck/lock/ear/clasp structures classified in dieline.lock_slits.LOCK_SLIT_AUDIT:
  * slit_added (15)    -> die-cut receiving slits (kind='lock_slit', CUT layer) exist, sit inside
                          their target panel polygon, are pierced in the 3D model, stay inside
                          the panel for every preset/edge size, and panel labels never cover them
  * already_done (3)   -> the pre-existing receiving slots are still there (mailer-box 4 base
                          lock slots, lipstick safety-tuck slits, long-carry-mailer lock hole/slits)
  * friction_fit (11)  -> no lock_slit hole is added to a clean friction-fit / glue / telescopic box
Also verifies mailer-box, burger-clamshell, bento-lunch-box, egg-carton-6 and envelope-clasp-mailer
build cleanly for 2D (SVG / free preview PNG) and 3D (rig model + fold transforms), and that the
export unlock signature is unchanged (signatures match the pre-audit build).
"""
import io
import math
import os
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dieline import geometry as g  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import lock_slits as ls  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"

AUDITED_29 = [
    "mailer-box", "tuck-end-carton", "straight-tuck-end", "auto-lock-bottom", "snap-lock-bottom",
    "flip-top-box", "burger-clamshell", "vinyl-lp-mailer", "cd-sleeve", "heart-box",
    "donut-flat-box", "egg-carton-6", "angled-tuck-box", "euro-hang-box", "tear-away-display-box",
    "bowtie-mailer", "corner-crush-mailer", "watch-pillow-box", "eyeglasses-case-box",
    "double-lid-mailer", "bento-lunch-box", "cookie-window-carton", "dropper-serum-box",
    "lipstick-slim-carton", "blister-pharma-carton", "shoe-box-hinged", "business-card-box",
    "envelope-clasp-mailer", "long-carry-mailer",
]

# export-unlock signatures captured from the pre-audit build (HEAD 33746f9) — the audit must not
# change them (receiving slits are geometry holes, not option/cutout signature inputs)
PRE_AUDIT_SIG = {
    "mailer-box": "3a1c7590d0a28c971daa5d9a0b85e7e9",
    "burger-clamshell": "db4286234142c0339e6234eb147df128",
    "bento-lunch-box": "ecffd073e35058e037ce6107eb616927",
    "egg-carton-6": "968751d3df0700a1ec0e2a3a2191d74d",
    "donut-flat-box": "44cda37aa72f1475baa0bfa351d6d1f1",
    "shoe-box-hinged": "f91ad74b465cd45b4d4bfe7ad764bd98",
    "double-lid-mailer": "32cbe406761658bcc946d7be5453dd5d",
    "corner-crush-mailer": "ff442454fc11c8806ecd884b2dad6069",
    "bowtie-mailer": "c0ff0e649dd6273c22f92cc2e7bcf148",
    "eyeglasses-case-box": "517087b291d5b86dd5694960c08fc798",
    "business-card-box": "b93339858d5be5615ed70aeed0d57571",
    "envelope-clasp-mailer": "686eafd5bfeaf21264c72ab3d7371ec6",
    "watch-pillow-box": "4b44032e9514c22bba48961ddb8ea781",
    "flip-top-box": "5180b606cafb45684dcc005f872967f9",
    "vinyl-lp-mailer": "af7379d8106f9d8b662aca0a1967c6c3",
    "angled-tuck-box": "6349815cceb868ddc720802917be0c47",
}


def build(slug, L=None, W=None, H=None, **kw):
    d = g.STRUCTURES[slug]["default"]
    args = {"L": d["L"] if L is None else L, "W": d["W"] if W is None else W,
            "H": d["H"] if H is None else H, "units": "mm", "mode": "inner",
            "board": g.STRUCTURES[slug]["board"]}
    args.update(kw)
    return g.build_dieline(slug, **args)


def lock_slits_of(doc):
    return [h for h in doc["layers"]["holes"] if h.get("kind") == ls.SLIT_KIND]


def bbox(points):
    xs = [p[0] for p in points]
    ys = [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def model_poly(doc, face_id):
    for f in doc["model"]["faces"]:
        if f["id"] == face_id:
            return f["poly"]
    return None


def loop_inside_face(doc, hole):
    """layers['holes'] are flat y-down; model face polys are y-up (y negated)."""
    poly = model_poly(doc, hole["face"])
    if poly is None:
        return False
    return all(g.point_in_poly((x, -y), poly) for x, y in hole["points"])


def make_sizes(slug):
    m = g.STRUCTURES[slug]
    d = m["default"]
    out = [(d["L"], d["W"], d["H"])]
    for p in m["presets"]:
        combo = (p[0], p[1], p[2])
        if combo not in out:
            out.append(combo)
    # stretched / squashed edge sizes
    out.append((max(12, d["L"] * 0.72), max(12, d["W"] * 0.72), max(20, d["H"] * 0.72)))
    out.append((d["L"] * 1.35, d["W"] * 1.35, d["H"] * 1.35))
    return out


class LockSlitRegistryTests(unittest.TestCase):
    def test_registry_covers_exactly_the_29_audited_structures(self):
        self.assertEqual(set(ls.LOCK_SLIT_AUDIT.keys()), set(AUDITED_29))
        self.assertEqual(len(ls.LOCK_SLIT_AUDIT), 29)
        for slug in AUDITED_29:
            self.assertIn(slug, g.STRUCTURES, slug)

    def test_status_counts_and_rows_are_complete(self):
        counts = {s: len(ls.audit_slugs_by_status(s)) for s in ls.VALID_STATUS}
        self.assertEqual(counts, {"slit_added": 15, "already_done": 2, "friction_fit": 12})
        for slug, row in ls.LOCK_SLIT_AUDIT.items():
            with self.subTest(slug=slug):
                self.assertIn(row["status"], ls.VALID_STATUS)
                self.assertTrue(row["name"])
                self.assertTrue(row["tabs"])
                self.assertTrue(row["reason"] and len(row["reason"]) > 12)
                self.assertTrue(row["before"] and row["after"])
                if row["status"] in ("slit_added", "already_done"):
                    self.assertGreaterEqual(row["slit_count"], 1, slug)
                    self.assertTrue(row["target_faces"], slug)
                else:
                    self.assertEqual(row["slit_count"], 0, slug)
                    self.assertEqual(row["target_faces"], [], slug)

    def test_target_faces_exist_on_every_build(self):
        for slug, row in ls.LOCK_SLIT_AUDIT.items():
            if not row["target_faces"]:
                continue
            for (L, W, H) in make_sizes(slug):
                with self.subTest(slug=slug, size=(L, W, H)):
                    doc = build(slug, L, W, H)
                    ids = {f["id"] for f in doc["model"]["faces"]}
                    for fid in row["target_faces"]:
                        self.assertIn(fid, ids, "%s: target face %s missing" % (slug, fid))

    def test_spec_sheet_names_the_receiving_slit(self):
        for slug in ls.audit_slugs_by_status("slit_added"):
            with self.subTest(slug=slug):
                keys = [k for k, _ in g.STRUCTURES[slug]["formulas"]]
                self.assertTrue(any("Receiving slit" in k for k in keys), slug)


class SlitAddedTests(unittest.TestCase):
    def test_every_slit_added_structure_emits_cut_slits_inside_target_panel(self):
        for slug in ls.audit_slugs_by_status("slit_added"):
            row = ls.LOCK_SLIT_AUDIT[slug]
            for (L, W, H) in make_sizes(slug):
                with self.subTest(slug=slug, size=(L, W, H)):
                    doc = build(slug, L, W, H)
                    slits = lock_slits_of(doc)
                    self.assertEqual(len(slits), row["slit_count"], slug)
                    self.assertTrue(slits, "%s emitted no CUT lock_slit" % slug)
                    per_face = {}
                    for h in slits:
                        self.assertTrue(h.get("hole"), slug)
                        self.assertEqual(h["part"], "main")
                        self.assertIn(h["face"], row["target_faces"], slug)
                        per_face[h["face"]] = per_face.get(h["face"], 0) + 1
                        self.assertTrue(loop_inside_face(doc, h),
                                        "%s: lock_slit outside face %s" % (slug, h["face"]))
                        x0, y0, x1, y1 = bbox(h["points"])
                        self.assertGreaterEqual(min(x1 - x0, y1 - y0), 1.0, "%s: degenerate slit" % slug)
                        self.assertGreaterEqual(max(x1 - x0, y1 - y0), 5.0, "%s: too-short slit" % slug)
                    for fid in row["target_faces"]:
                        self.assertGreaterEqual(per_face.get(fid, 0), 1,
                                                "%s: no lock_slit on target face %s" % (slug, fid))

    def test_every_slit_is_pierced_in_the_3d_model(self):
        for slug in ls.audit_slugs_by_status("slit_added"):
            with self.subTest(slug=slug):
                doc = build(slug)
                self.assertEqual(doc["model"]["type"], "rig")
                mfaces = {f["id"]: f for f in doc["model"]["faces"]}
                slits = lock_slits_of(doc)
                self.assertTrue(slits)
                for h in slits:
                    mh = [x for x in (mfaces[h["face"]].get("holes") or []) if x.get("kind") == ls.SLIT_KIND]
                    self.assertGreaterEqual(len(mh), 1, "%s: 3D face %s missing lock_slit" % (slug, h["face"]))
                    # model hole points are the same loop, y flipped (y-up)
                    mloops = [[(p[0], -p[1]) for p in x["points"]] for x in mh]
                    flat = [(round(x, 3), round(y, 3)) for x, y in h["points"]]
                    self.assertTrue(any(flat == [(round(x, 3), round(y, 3)) for x, y in lp] for lp in mloops),
                                    "%s: 3D hole loop mismatch" % slug)

    def test_slits_land_on_the_cut_layer_of_svg_and_dxf(self):
        for slug in ("burger-clamshell", "bento-lunch-box", "egg-carton-6", "envelope-clasp-mailer"):
            with self.subTest(slug=slug):
                doc = build(slug)
                svg = ex.to_svg(doc)
                root = ET.fromstring(svg)
                groups = {c.get("id"): c for c in root.findall(NS + "g")}
                self.assertIn("cut", groups)
                self.assertEqual(len(groups["cut"].findall(NS + "path")),
                                 len(doc["layers"]["cut"]) + len(doc["layers"]["holes"]))
                dxf = ex.to_dxf(doc).decode("utf-8", "ignore")
                self.assertIn("SECTION", dxf)
                self.assertNotIn("nan", dxf.lower())

    def test_panel_labels_do_not_cover_slits_on_2d(self):
        for slug in ls.audit_slugs_by_status("slit_added"):
            with self.subTest(slug=slug):
                doc = build(slug)
                slits = lock_slits_of(doc)
                boxes = {}
                for h in slits:
                    boxes.setdefault(h["face"], []).append(bbox(h["points"]))
                for a in doc["layers"]["annotations"]:
                    if a.get("kind") != "text":
                        continue
                    # every annotation whose text equals a face label must not overlap that face's slit boxes
                    for f in doc["model"]["faces"]:
                        if f.get("small") or f.get("is_glue") or (f.get("label") or "") != a["text"]:
                            continue
                        sb = boxes.get(f["id"])
                        if not sb:
                            continue
                        anchor_y = a["y"] + a.get("size", 3.0) * 0.15
                        lb = ls._label_box(a["x"], anchor_y, a.get("size", 3.0), a["text"])
                        for b in sb:
                            self.assertFalse(ls._overlap(lb, b),
                                             "%s: label %r covers lock_slit on %s" % (slug, a["text"], f["id"]))

    def test_signature_unchanged_from_pre_audit_build(self):
        for slug, sig in PRE_AUDIT_SIG.items():
            with self.subTest(slug=slug):
                doc = build(slug)
                self.assertEqual(doc["signature"], sig,
                                 "%s: receiving slits must not change the export unlock signature" % slug)


class AlreadyDoneTests(unittest.TestCase):
    def test_mailer_box_keeps_its_four_base_lock_slots(self):
        doc = build("mailer-box")
        holes = doc["layers"]["holes"]
        self.assertEqual(len(holes), 4)
        for h in holes:
            self.assertEqual(h["kind"], "slot")
            self.assertEqual(h["face"], "base")
            self.assertTrue(loop_inside_face(doc, h))
        self.assertEqual(len(lock_slits_of(doc)), 0)

    def test_lipstick_keeps_its_safety_tuck_slits(self):
        doc = build("lipstick-slim-carton")
        slots = [h for h in doc["layers"]["holes"] if h["kind"] == "slot"]
        self.assertEqual(len(slots), 2)
        for h in slots:
            self.assertEqual(h["face"], "front")
            self.assertTrue(loop_inside_face(doc, h))
        self.assertTrue(any(h["kind"] == "thumb" for h in doc["layers"]["holes"]))

    def test_long_carry_mailer_is_a_friction_tuck_with_hidden_lock_tab(self):
        # rebuilt 2026-12-24 to the user's 5-panel double-lid CAD: the top tuck tab folds down
        # outside the plain front wall (friction) and the hidden lock tab is cut in the blank —
        # no separate receiving hole / lock slit is part of the drawing.
        doc = build("long-carry-mailer")
        holes = doc["layers"]["holes"]
        self.assertEqual([h for h in holes if h["kind"] in ("lock", "slot")], [])
        self.assertEqual(len(lock_slits_of(doc)), 0)
        self.assertEqual(len([h for h in holes if h["kind"] == "handle" and h["face"] == "lid"]), 1)
        self.assertEqual(len([h for h in holes if h["kind"] == "handle_mount" and h["face"] == "inner_lid"]), 2)
        self.assertEqual(ls.LOCK_SLIT_AUDIT["long-carry-mailer"]["status"], "friction_fit")
        self.assertEqual(ls.LOCK_SLIT_AUDIT["long-carry-mailer"]["slit_count"], 0)


class FrictionFitTests(unittest.TestCase):
    def test_friction_fit_structures_receive_no_lock_slit(self):
        for slug in ls.audit_slugs_by_status("friction_fit"):
            with self.subTest(slug=slug):
                doc = build(slug)
                self.assertEqual(lock_slits_of(doc), [], "%s is friction_fit — no slit should be cut" % slug)

    def test_whole_catalogue_still_builds_101(self):
        self.assertEqual(len(g.STRUCTURE_ORDER), 101)
        for slug in g.STRUCTURE_ORDER:
            with self.subTest(slug=slug):
                doc = build(slug)
                self.assertTrue(doc["ok"], slug)
                # cake-carrier-tall (2026-12-25 redesign) carries its own 2 receiving lock slits for
                # the front drop-panel lock tabs (built directly in structures_wave3, outside the
                # 29-structure registry above).
                if slug not in ls._SLIT_PLAN and slug != "cake-carrier-tall":
                    self.assertEqual(len(lock_slits_of(doc)), 0, slug)


class KeyStructureRenderTests(unittest.TestCase):
    KEYS = ("mailer-box", "burger-clamshell", "bento-lunch-box", "egg-carton-6", "envelope-clasp-mailer")

    def test_2d_layers_and_free_preview_png(self):
        for slug in self.KEYS:
            with self.subTest(slug=slug):
                doc = build(slug)
                self.assertTrue(doc["ok"])
                self.assertGreater(len(doc["layers"]["cut"]), 0)
                self.assertGreater(len(doc["layers"]["holes"]), 0)
                svg = ex.to_svg(doc).decode("utf-8")
                self.assertNotIn("nan", svg.lower())
                self.assertNotIn("inf", svg.lower().replace("info", ""))
                png = ex.to_preview_png(doc)
                self.assertTrue(png[:8] == b"\x89PNG\r\n\x1a\n")
                from PIL import Image
                im = Image.open(io.BytesIO(png))
                self.assertGreater(im.width, 200)
                self.assertGreater(im.height, 200)
                # the free preview must stay dimension-clean: no "120.5 × 40.5" per-panel sizes
                txt = " ".join(a["text"] for a in ex.preview_annotations(doc) if a["kind"] == "text")
                self.assertNotIn("×", txt)

    def test_3d_model_folds_cleanly_at_half_and_closed(self):
        for slug in self.KEYS:
            with self.subTest(slug=slug):
                doc = build(slug)
                m = doc["model"]
                self.assertEqual(m["type"], "rig")
                self.assertGreaterEqual(len(m["faces"]), 5)
                for s in (0.0, 0.5, 1.0):
                    folded = g.fold_transforms(m["faces"], s)
                    for fid, pts in folded.items():
                        for x, y, z in pts:
                            self.assertTrue(math.isfinite(x) and math.isfinite(y) and math.isfinite(z), fid)
                    xs = [p[0] for pts in folded.values() for p in pts]
                    ys = [p[1] for pts in folded.values() for p in pts]
                    zs = [p[2] for pts in folded.values() for p in pts]
                    self.assertGreater(max(xs) - min(xs), 5.0)
                    self.assertGreater(max(ys) - min(ys), 5.0)
                    self.assertGreaterEqual(max(zs) - min(zs), -1e-6)
                # every model face poly has positive area and every hole loop is inside its face
                for f in m["faces"]:
                    self.assertGreater(abs(g.poly_area([tuple(p) for p in f["poly"]])), 1.0, f["id"])
                    for h in (f.get("holes") or []):
                        self.assertTrue(all(g.point_in_poly(tuple(p), f["poly"]) for p in h["points"]),
                                        "%s %s hole outside face" % (slug, f["id"]))


if __name__ == "__main__":
    unittest.main()
