"""101-structure glue / assembly-seam audit tests (2026-12-24).

Every structure must be explicitly classified in dieline.glue_audit.GLUE_AUDIT and its built
geometry must match that classification:
  * glued     -> is_glue=True faces exist, a layers['glue'] polygon layer exists, 2D annotations
                 carry a GLUE marker, paid SVG/PDF/AI/DXF hatch them on a non-cutting layer
  * interlock / heat_seal / fold_only -> zero is_glue faces (no stray GLUE hatch)

Also covers the 2-hole snap-in plastic carry handle mount (`handle_mount=dual_lock`).
"""
import io
import math
import os
import re
import sys
import unittest
import xml.etree.ElementTree as ET

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from dieline import geometry as g  # noqa: E402
from dieline import exporters as ex  # noqa: E402
from dieline import glue_audit as ga  # noqa: E402

NS = "{http://www.w3.org/2000/svg}"


def build(slug, **kw):
    d = g.STRUCTURES[slug]["default"]
    args = {"L": d["L"], "W": d["W"], "H": d["H"], "units": "mm", "mode": "inner"}
    args.update(kw)
    return g.build_dieline(slug, **args)


class GlueAuditRegistryTests(unittest.TestCase):
    def test_every_structure_is_explicitly_classified(self):
        self.assertEqual(set(ga.GLUE_AUDIT.keys()), set(g.STRUCTURES.keys()))
        self.assertEqual(len(ga.GLUE_AUDIT), 101)
        for slug, row in ga.GLUE_AUDIT.items():
            self.assertIn(row["type"], ga.VALID_TYPES, slug)
            self.assertTrue(row.get("reason") and len(row["reason"]) > 12, slug)

    def test_classification_matches_built_glue_faces(self):
        for slug, row in ga.GLUE_AUDIT.items():
            with self.subTest(slug=slug):
                doc = build(slug)
                glues = doc["layers"]["glue"]
                mfaces = doc["model"].get("faces") or []
                if mfaces:
                    flagged = [f["id"] for f in mfaces if f.get("is_glue")]
                else:
                    flagged = list(doc["model"].get("glue_faces") or [])
                if row["type"] == "glued":
                    self.assertGreaterEqual(len(glues), 1, "glued structure has no glue face: %s" % slug)
                    self.assertEqual(doc["glue"]["count"], len(glues))
                    self.assertEqual(sorted(flagged), sorted(x["face"] for x in glues))
                    labels = [a for a in doc["layers"]["annotations"] if a.get("glue")]
                    self.assertGreaterEqual(len(labels), 1, "no GLUE marker on 2D: %s" % slug)
                    for a in labels:
                        self.assertEqual(a["text"], "GLUE")
                else:
                    self.assertEqual(glues, [], "%s (%s) must stay glue-free" % (slug, row["type"]))
                    self.assertEqual(flagged, [])
                    self.assertFalse([a for a in doc["layers"]["annotations"] if a.get("glue")])

    def test_glue_polygons_have_hatch_segments(self):
        for slug, row in ga.GLUE_AUDIT.items():
            if row["type"] != "glued":
                continue
            doc = build(slug)
            for gf in doc["layers"]["glue"]:
                segs = ex.hatch_segments(gf["points"], 3.2, 45.0)
                self.assertGreater(len(segs), 0, "%s face %s hatch empty" % (slug, gf["face"]))

    def test_glue_faces_never_cut_laser_layer(self):
        # glue faces are annotation polygons only; the CUT layer equals the union outline,
        # and no glue face adds extra CUT loops beyond the part outlines + holes.
        for slug in ("rsc-shipping-box", "display-tray", "phone-box-telescope", "shipping-divider-box"):
            doc = build(slug)
            self.assertEqual(len(doc["layers"]["cut"]), doc["stats"]["parts"] if doc["stats"]["parts"] > 1 else 1)


class GlueExportLayerTests(unittest.TestCase):
    def test_svg_pdf_ai_dxf_png_have_glue_guides(self):
        for slug in ("rsc-shipping-box", "display-tray", "phone-box-telescope"):
            doc = build(slug)
            self.assertGreater(len(doc["layers"]["glue"]), 0, slug)
            svg = ex.to_svg(doc).decode("utf-8")
            root = ET.fromstring(svg)
            ids = {c.get("id") for c in root.findall(NS + "g")}
            self.assertIn("glue-area", ids, slug)
            self.assertIn("glueHatch", svg)
            self.assertIn("data-layer=\"GLUE_AREA\"", svg)
            self.assertIn("glue-legend", svg)
            gs = [c for c in root.findall(NS + "g") if c.get("id") == "glue-area"][0]
            self.assertEqual(len(gs.findall(NS + "path")), len(doc["layers"]["glue"]))

            pdf = ex.to_pdf(doc)
            self.assertTrue(pdf.startswith(b"%PDF-"))
            # amber hatch stroke colour present in the geometry page stream
            self.assertIn(b".851 .604 .306", pdf)
            self.assertIn(b"GLUE hatch", pdf)
            ai = ex.to_ai(doc)
            self.assertIn(b"GLUE hatch", ai)

            dxf = ex.to_dxf(doc).decode("ascii")
            self.assertIn("\n2\nGLUE\n", dxf)
            self.assertGreater(dxf.count("0\nLINE\n8\nGLUE\n"), 0, slug)
            # the GLUE layer is separate from CUT (no glue hatch on the laser layer)
            cut_lines = re.findall(r"0\nLINE\n8\nCUT\n", dxf)
            self.assertGreater(len(cut_lines), 0)

            png = ex.to_preview_png(doc)
            self.assertTrue(png.startswith(b"\x89PNG"))

    def test_free_png_glue_markers_carry_no_numbers(self):
        doc = build("display-tray")
        anns = ex.preview_annotations(doc)
        glue_anns = [a for a in anns if a["kind"] == "glue_label"]
        self.assertGreater(len(glue_anns), 0)
        for a in glue_anns:
            self.assertEqual(a["text"], "GLUE")
            self.assertTrue(all(k in ("kind", "x", "y", "text", "size") for k in a))
        # no dimension ("dim") annotations leak into the free PNG
        self.assertFalse([a for a in anns if a["kind"] == "dim"])

    def test_dual_lock_spec_sheet_note(self):
        doc = build("long-carry-mailer", L=720, W=250, H=250, board="bflute",
                    options={"carry_handle": "white", "handle_mount": "dual_lock"})
        pdf = ex.to_pdf(doc)
        self.assertIn(b"Handle mount", pdf)
        self.assertIn(b"pin slots", pdf)


class DualLockHandleMountTests(unittest.TestCase):
    def _doc(self, **opts):
        base = {"L": 300, "W": 110, "H": 80, "board": "bflute"}
        base.update(opts)
        return g.build_dieline("long-carry-mailer", base["L"], base["W"], base["H"],
                               board=base["board"], options={"handle_style": "top_slot", **{k: v for k, v in base.items() if k not in ("L", "W", "H", "board")}})

    def test_option_spec_exposes_handle_mount(self):
        for slug in g._HANDLE_TOP:
            spec = g.structure_options(slug)["handle_mount"]
            self.assertEqual(spec["values"], ["slot", "dual_lock"])
            self.assertEqual(spec["default"], "slot")
        self.assertEqual(g.structure_options("mailer-box")["handle_mount"]["values"], ["slot"])
        self.assertEqual(g.default_options("long-carry-mailer")["handle_mount"], "slot")

    def test_slot_default_keeps_legacy_signature_and_single_hole(self):
        a = g.build_dieline("long-carry-mailer", 720, 250, 250, board="bflute",
                            options={"carry_handle": "none"})
        b = g.build_dieline("long-carry-mailer", 720, 250, 250, board="bflute")
        self.assertEqual(a["signature"], b["signature"])
        self.assertEqual(a["options"]["handle_mount"], "slot")
        handles = [h for h in a["layers"]["holes"] if h.get("kind") == "handle"]
        self.assertEqual(len(handles), 1)
        self.assertEqual(handles[0]["face"], "lid")
        self.assertEqual(a["cutouts"]["handle"].get("mount"), "slot")
        self.assertEqual(a["cutouts"]["handle"].get("slots"), 2)
        # slot is the default even when not given explicitly
        c = g.build_dieline("long-carry-mailer", 720, 250, 250, board="bflute",
                            options={"carry_handle": "white", "handle_mount": "slot"})
        d0 = g.build_dieline("long-carry-mailer", 720, 250, 250, board="bflute",
                            options={"carry_handle": "white"})
        self.assertEqual(c["signature"], d0["signature"])

    def test_dual_lock_produces_exactly_two_symmetric_cut_holes_inside_lid(self):
        for slug in sorted(g._HANDLE_TOP):
            if slug == "long-carry-mailer":
                continue    # video-matched carry mailer: vertical lid + front-wall pair (own test below)
            with self.subTest(slug=slug):
                d = g.STRUCTURES[slug]["default"]
                doc = g.build_dieline(slug, d["L"], d["W"], d["H"],
                                      options={"handle_mount": "dual_lock", "carry_handle": "white"})
                self.assertEqual(doc["options"]["handle_mount"], "dual_lock")
                hidx = doc["cutouts"]["handle"]
                self.assertEqual(hidx["mount"], "dual_lock")
                target_faces = g._HANDLE_TOP_FACES[slug]
                self.assertEqual(hidx["holes"], 2 * len(target_faces))
                holes = [h for h in doc["layers"]["holes"] if h.get("kind") == "handle_mount"]
                # dual_lock REPLACES the single long slot (2 lock holes per handle face)
                self.assertEqual(len(holes), 2 * len(target_faces), slug)
                self.assertFalse([h for h in doc["layers"]["holes"] if h.get("kind") == "handle"], slug)
                faces = {f["id"]: f for f in doc["model"]["faces"]}
                for fid in target_faces:
                    face = faces[fid]
                    mh = [h for h in (face.get("holes") or []) if h.get("kind") == "handle_mount"]
                    self.assertEqual(len(mh), 2, "%s %s" % (slug, fid))
                    for h in mh:
                        xs = [p[0] for p in h["points"]]
                        ys = [p[1] for p in h["points"]]
                        for px, py in h["points"]:
                            self.assertTrue(g.point_in_poly((px, py), [tuple(p) for p in face["poly"]]),
                                            "%s hole vertex outside %s" % (slug, fid))
                        fxs = [p[0] for p in face["poly"]]
                        fys = [p[1] for p in face["poly"]]
                        m = g._cut_margin(max(fxs) - min(fxs), max(fys) - min(fys))
                        self.assertGreaterEqual(min(xs), min(fxs) + m - 0.05, slug)
                        self.assertLessEqual(max(xs), max(fxs) - m + 0.05, slug)
                        self.assertGreaterEqual(min(ys), min(fys) + m - 0.05, slug)
                        self.assertLessEqual(max(ys), max(fys) - m + 0.05, slug)
                    # symmetric about the panel centre (same |offset|, mirrored x)
                    cs = sorted((sum(p[0] for p in h["points"]) / len(h["points"]),
                                 sum(p[1] for p in h["points"]) / len(h["points"])) for h in mh)
                    fxs = [p[0] for p in face["poly"]]
                    cx = (min(fxs) + max(fxs)) / 2.0
                    self.assertAlmostEqual((cs[0][0] + cs[1][0]) / 2.0, cx, delta=0.3)
                    self.assertAlmostEqual(cs[0][1], cs[1][1], delta=0.3)
                    self.assertGreater(cs[1][0] - cs[0][0], 4.0)
                # 3D carry handle anchor seats into both holes of the first handle face
                ch = doc["model"]["carryHandle"]
                self.assertEqual(ch["mount"], "dual_lock")
                self.assertEqual(ch["face"], target_faces[0])
                self.assertGreater(ch["span"], 0)
                self.assertGreater(ch["hole_w"], 0)
                mh0 = [h for h in faces[target_faces[0]]["holes"] if h.get("kind") == "handle_mount"]
                cs0 = sorted(sum(p[0] for p in h["points"]) / len(h["points"]) for h in mh0)
                self.assertAlmostEqual(ch["span"], abs(cs0[1] - cs0[0]) / 2.0, delta=0.3)

    def test_long_carry_mailer_cad_pin_slots_on_inner_lid_and_dogbone_exit(self):
        # user CAD 2026-12-24: outer lid (Panel 1) carries the euro dog-bone exit cutout; the
        # inner lid (Panel 5) carries TWO small vertical pill pin slots on its centre line — the
        # snap-in plastic handle's two feet lock there.
        d = g.STRUCTURES["long-carry-mailer"]["default"]
        doc = g.build_dieline("long-carry-mailer", d["L"], d["W"], d["H"], board="bflute",
                              options={"carry_handle": "white"})
        hidx = doc["cutouts"]["handle"]
        self.assertEqual(hidx["mount"], "slot")
        self.assertEqual(hidx["mount_style"], "pin_slots")
        self.assertEqual(hidx["slots"], 2)
        self.assertEqual(hidx["slot_face"], "inner_lid")
        self.assertAlmostEqual(hidx["w"], 121.0, delta=2.0)       # CAD 121
        self.assertAlmostEqual(hidx["h"], 42.0, delta=1.5)        # CAD boss Ø42
        self.assertAlmostEqual(hidx["bar_h"], 22.0, delta=1.0)    # CAD bar 22
        self.assertAlmostEqual(hidx["slot_w"], 13.0, delta=0.8)   # CAD 13
        self.assertAlmostEqual(hidx["slot_h"], 22.5, delta=0.8)   # CAD 22.5
        self.assertAlmostEqual(hidx["slot_span"], 111.0, delta=1.5)   # CAD 111 c-c
        holes = [h for h in doc["layers"]["holes"] if h.get("kind") == "handle_mount"]
        self.assertEqual(len(holes), 2)
        self.assertEqual(sorted(h["face"] for h in holes), ["inner_lid", "inner_lid"])
        self.assertEqual(len([h for h in doc["layers"]["holes"] if h.get("kind") == "handle"]), 1)
        faces = {f["id"]: f for f in doc["model"]["faces"]}
        poly = [(p[0], -p[1]) for p in faces["inner_lid"]["poly"]]
        boxes = []
        for h in holes:
            xs = [p[0] for p in h["points"]]
            ys = [p[1] for p in h["points"]]
            for px, py in h["points"]:
                self.assertTrue(g.point_in_poly((px, py), poly), "pin slot vertex outside inner lid")
                self.assertGreaterEqual(g._min_edge_dist((px, py), poly), 0.5)
            boxes.append((min(xs), max(xs), min(ys), max(ys)))
        boxes.sort(key=lambda b: (b[0] + b[1]) / 2.0)
        c0 = (boxes[0][0] + boxes[0][1]) / 2.0
        c1 = (boxes[1][0] + boxes[1][1]) / 2.0
        self.assertAlmostEqual(c1 - c0, 111.0, delta=1.5)
        self.assertAlmostEqual((c0 + c1) / 2.0, d["L"] / 2.0 + 1.5, delta=0.5)   # centred on the length (Lm = L + t)
        # vertical pills: taller than wide, centred on the inner-lid centre line
        self.assertGreater(boxes[0][3] - boxes[0][2], boxes[0][1] - boxes[0][0])
        idl_ys = [p[1] for p in poly]
        self.assertAlmostEqual((boxes[0][2] + boxes[0][3]) / 2.0, (min(idl_ys) + max(idl_ys)) / 2.0, delta=0.6)
        # 3D handle anchor: feet on the inner-lid pin slots, strap exits the outer-lid dog-bone
        ch = doc["model"]["carryHandle"]
        self.assertEqual(ch["face"], "inner_lid")
        self.assertEqual(ch["mount"], "pin_slots")
        self.assertEqual(ch["exit_face"], "lid")
        self.assertAlmostEqual(ch["span"] * 2.0, 111.0, delta=1.5)
        self.assertAlmostEqual(ch["drop"], 3.0, delta=0.01)
        self.assertAlmostEqual(ch["exit_w"], 121.0, delta=2.0)
        self.assertAlmostEqual(ch["exit_h"], 42.0, delta=1.5)
        # no front-wall lock hole / back-wall lock slits from the old video-match layout
        self.assertFalse([h for h in doc["layers"]["holes"] if h.get("kind") in ("lock", "slot")])
        # dual_lock variant enlarges the two pin slots and changes the signature
        dual = g.build_dieline("long-carry-mailer", d["L"], d["W"], d["H"], board="bflute",
                               options={"carry_handle": "white", "handle_mount": "dual_lock"})
        self.assertNotEqual(dual["signature"], doc["signature"])
        self.assertEqual(dual["cutouts"]["handle"]["mount"], "dual_lock")
        self.assertEqual(dual["cutouts"]["handle"]["slots"], 2)
        self.assertGreater(dual["cutouts"]["handle"]["slot_w"], hidx["slot_w"] * 1.15)
        self.assertEqual(len([h for h in dual["layers"]["holes"] if h.get("kind") == "handle_mount"]), 2)

    def test_dual_lock_changes_signature_and_dxf_cut_holes(self):
        slot = g.build_dieline("long-carry-mailer", 720, 250, 250, board="bflute",
                               options={"carry_handle": "white", "handle_mount": "slot"})
        dual = g.build_dieline("long-carry-mailer", 720, 250, 250, board="bflute",
                               options={"carry_handle": "white", "handle_mount": "dual_lock"})
        self.assertNotEqual(slot["signature"], dual["signature"])
        # both cut the same number of loops (dog-bone exit + 2 pin slots); dual_lock enlarges the pins
        self.assertEqual(len(dual["layers"]["holes"]), len(slot["layers"]["holes"]))
        self.assertEqual([h["kind"] for h in dual["layers"]["holes"]].count("handle_mount"), 2)
        self.assertEqual([h["kind"] for h in slot["layers"]["holes"]].count("handle_mount"), 2)
        svg = ex.to_svg(dual).decode("utf-8")
        root = ET.fromstring(svg)
        cut = [c for c in root.findall(NS + "g") if c.get("id") == "cut"][0]
        self.assertEqual(len(cut.findall(NS + "path")), len(dual["layers"]["cut"]) + len(dual["layers"]["holes"]))
        dxf = ex.to_dxf(dual).decode("ascii")
        expected = sum((len(lp["points"]) if lp.get("closed", True) else len(lp["points"]) - 1)
                       for lp in dual["layers"]["cut"] + dual["layers"]["holes"])
        self.assertEqual(dxf.count("0\nLINE\n8\nCUT\n"), expected)

    def test_dual_lock_respects_custom_size_and_clamps(self):
        doc = g.build_dieline("long-carry-mailer", 720, 250, 250, board="bflute",
                              options={"carry_handle": "white", "handle_mount": "dual_lock",
                                       "handle_w": 90, "handle_h": 16, "handle_x": 10, "handle_y": 5})
        info = doc["cutouts"]["handle"]
        self.assertFalse(info["clamped"])
        self.assertAlmostEqual(info["w"], 90.0, delta=0.05)
        self.assertAlmostEqual(info["x"], 10.0, delta=0.05)
        self.assertAlmostEqual(info["y"], 5.0, delta=0.05)
        big = g.build_dieline("long-carry-mailer", 720, 250, 250, board="bflute",
                              options={"carry_handle": "white", "handle_mount": "dual_lock",
                                       "handle_w": 999, "handle_x": 999})
        self.assertTrue(big["cutouts"]["handle"]["clamped"])
        self.assertEqual(len([h for h in big["layers"]["holes"] if h.get("kind") == "handle_mount"]), 2)
        faces = {f["id"]: f for f in big["model"]["faces"]}
        for fid in ("lid", "inner_lid"):
            face = faces[fid]
            mh = [h for h in (face.get("holes") or []) if h.get("kind") in ("handle_mount", "handle")]
            self.assertEqual(len(mh), 1 if fid == "lid" else 2, fid)
            for h in mh:
                for px, py in h["points"]:
                    self.assertTrue(g.point_in_poly((px, py), [tuple(p) for p in face["poly"]]), fid)

    def test_gable_and_suitcase_dual_lock(self):
        for slug in ("gable-box", "suitcase-box"):
            doc = g.build_dieline(slug, 200, 150, 90, options={"handle_mount": "dual_lock"})
            holes = [h for h in doc["layers"]["holes"] if h.get("kind") == "handle_mount"]
            faces_ids = {h["face"] for h in holes}
            self.assertEqual(len(holes), 4, slug)  # two faces (front+back handles) x 2 lock holes
            self.assertEqual(faces_ids, set(g._HANDLE_TOP_FACES[slug]))
            self.assertEqual(doc["options"]["carry_handle"], "none")

    def test_handle_mount_cleared_when_not_top_slot(self):
        doc = g.build_dieline("long-carry-mailer", 720, 250, 250, board="bflute",
                              options={"handle_style": "side_oval", "handle_mount": "dual_lock"})
        self.assertEqual(doc["options"]["handle_mount"], "slot")
        doc2 = g.build_dieline("mailer-box", 200, 150, 50,
                               options={"handle_mount": "dual_lock"})
        self.assertEqual(doc2["options"]["handle_mount"], "slot")


if __name__ == "__main__":
    unittest.main()
