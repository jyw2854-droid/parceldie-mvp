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
        doc = build("long-carry-mailer", L=300, W=110, H=80, board="bflute",
                    options={"carry_handle": "white", "handle_mount": "dual_lock"})
        pdf = ex.to_pdf(doc)
        self.assertIn(b"Handle mount", pdf)
        self.assertIn(b"2-hole snap-in lock", pdf)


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
        a = g.build_dieline("long-carry-mailer", 300, 110, 80, board="bflute",
                            options={"carry_handle": "none"})
        b = g.build_dieline("long-carry-mailer", 300, 110, 80, board="bflute")
        self.assertEqual(a["signature"], b["signature"])
        self.assertEqual(a["options"]["handle_mount"], "slot")
        handles = [h for h in a["layers"]["holes"] if h.get("kind") == "handle"]
        self.assertEqual(len(handles), 1)
        self.assertEqual(a["cutouts"]["handle"].get("mount"), None)
        # slot is the default even when not given explicitly
        c = g.build_dieline("long-carry-mailer", 300, 110, 80, board="bflute",
                            options={"carry_handle": "white", "handle_mount": "slot"})
        d0 = g.build_dieline("long-carry-mailer", 300, 110, 80, board="bflute",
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

    def test_long_carry_mailer_dual_lock_is_a_vertical_top_bottom_pair(self):
        # matched to the reference video: one hole on the lid (top) and one directly BELOW on
        # the front wall (위아래), not two side-by-side pills on the lid.
        d = g.STRUCTURES["long-carry-mailer"]["default"]
        doc = g.build_dieline("long-carry-mailer", d["L"], d["W"], d["H"], board="bflute",
                              options={"handle_mount": "dual_lock", "carry_handle": "white"})
        hidx = doc["cutouts"]["handle"]
        self.assertEqual(hidx["mount"], "dual_lock")
        self.assertEqual(hidx["pair"], "vertical")
        self.assertEqual(hidx["holes"], 2)
        holes = [h for h in doc["layers"]["holes"] if h.get("kind") == "handle_mount"]
        self.assertEqual(len(holes), 2)
        self.assertEqual(sorted(h["face"] for h in holes), ["front", "lid"])
        self.assertFalse([h for h in doc["layers"]["holes"] if h.get("kind") == "handle"])
        by_face = {h["face"]: h for h in holes}
        lid_p = by_face["lid"]["points"]
        fr_p = by_face["front"]["points"]
        lcx = (min(p[0] for p in lid_p) + max(p[0] for p in lid_p)) / 2.0
        fcx = (min(p[0] for p in fr_p) + max(p[0] for p in fr_p)) / 2.0
        self.assertAlmostEqual(lcx, fcx, delta=0.5)          # same centre column (위아래)
        faces = {f["id"]: f for f in doc["model"]["faces"]}
        for fid, pts in (("lid", lid_p), ("front", fr_p)):
            poly = [(p[0], -p[1]) for p in faces[fid]["poly"]]
            for px, py in pts:
                self.assertTrue(g.point_in_poly((px, py), poly), "%s hole vertex outside panel" % fid)
                self.assertGreaterEqual(g._min_edge_dist((px, py), poly), 0.5, fid)
        # 3D handle anchor spans both holes: lid foot on top, front-wall foot below
        ch = doc["model"]["carryHandle"]
        self.assertEqual(ch["face"], "lid")
        self.assertEqual(ch["face2"], "front")
        self.assertEqual(ch["pair"], "vertical")
        self.assertGreater(ch["hole_w"], 20.0)
        self.assertGreater(ch["hole_h"], 8.0)
        self.assertGreater(ch["hole_w2"], 10.0)
        self.assertGreater(ch["hole_h2"], 6.0)
        # the default front lock hole is reused (same size) as the bottom lock hole
        slot = g.build_dieline("long-carry-mailer", d["L"], d["W"], d["H"], board="bflute")
        lock = [h for h in slot["layers"]["holes"] if h.get("kind") == "lock"][0]
        self.assertAlmostEqual(max(p[0] for p in fr_p) - min(p[0] for p in fr_p),
                               max(p[0] for p in lock["points"]) - min(p[0] for p in lock["points"]), delta=0.2)

    def test_dual_lock_changes_signature_and_dxf_cut_holes(self):
        slot = g.build_dieline("long-carry-mailer", 300, 110, 80, board="bflute",
                               options={"carry_handle": "white", "handle_mount": "slot"})
        dual = g.build_dieline("long-carry-mailer", 300, 110, 80, board="bflute",
                               options={"carry_handle": "white", "handle_mount": "dual_lock"})
        self.assertNotEqual(slot["signature"], dual["signature"])
        # same number of cut loops (the front lock hole is retagged as the bottom lock hole) but
        # the lid loop is now the handle-mount cutout, so the CUT geometry changes
        self.assertEqual(len(dual["layers"]["holes"]), len(slot["layers"]["holes"]))
        self.assertEqual([h["kind"] for h in dual["layers"]["holes"]].count("handle_mount"), 2)
        self.assertEqual([h["kind"] for h in slot["layers"]["holes"]].count("handle_mount"), 0)
        svg = ex.to_svg(dual).decode("utf-8")
        root = ET.fromstring(svg)
        cut = [c for c in root.findall(NS + "g") if c.get("id") == "cut"][0]
        self.assertEqual(len(cut.findall(NS + "path")), len(dual["layers"]["cut"]) + len(dual["layers"]["holes"]))
        dxf = ex.to_dxf(dual).decode("ascii")
        expected = sum(len(lp["points"]) for lp in dual["layers"]["cut"] + dual["layers"]["holes"])
        self.assertEqual(dxf.count("0\nLINE\n8\nCUT\n"), expected)
        # the front lock hole is part of the blank in both modes, so the CUT outline is the same;
        # dual_lock only retags the two holes as handle_mount cutouts (and moves the 3D handle).

    def test_dual_lock_respects_custom_size_and_clamps(self):
        doc = g.build_dieline("long-carry-mailer", 300, 110, 80, board="bflute",
                              options={"carry_handle": "white", "handle_mount": "dual_lock",
                                       "handle_w": 90, "handle_h": 16, "handle_x": 10, "handle_y": 5})
        info = doc["cutouts"]["handle"]
        self.assertFalse(info["clamped"])
        self.assertAlmostEqual(info["w"], 90.0, delta=0.05)
        self.assertAlmostEqual(info["x"], 10.0, delta=0.05)
        self.assertAlmostEqual(info["y"], 5.0, delta=0.05)
        big = g.build_dieline("long-carry-mailer", 300, 110, 80, board="bflute",
                              options={"carry_handle": "white", "handle_mount": "dual_lock",
                                       "handle_w": 999, "handle_x": 999})
        self.assertTrue(big["cutouts"]["handle"]["clamped"])
        self.assertEqual(len([h for h in big["layers"]["holes"] if h.get("kind") == "handle_mount"]), 2)
        faces = {f["id"]: f for f in big["model"]["faces"]}
        for fid in ("lid", "front"):
            face = faces[fid]
            mh = [h for h in (face.get("holes") or []) if h.get("kind") == "handle_mount"]
            self.assertEqual(len(mh), 1, fid)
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
        doc = g.build_dieline("long-carry-mailer", 300, 110, 80, board="bflute",
                              options={"handle_style": "side_oval", "handle_mount": "dual_lock"})
        self.assertEqual(doc["options"]["handle_mount"], "slot")
        doc2 = g.build_dieline("mailer-box", 200, 150, 50,
                               options={"handle_mount": "dual_lock"})
        self.assertEqual(doc2["options"]["handle_mount"], "slot")


if __name__ == "__main__":
    unittest.main()
