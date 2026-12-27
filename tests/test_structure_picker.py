"""Unit tests for the visual 3D-thumbnail structure picker on the generator page (2026-12-24).

Covers:
  * sidebar trigger button markup (3D thumb, box name, category label, chevron, dialog wiring)
  * the hidden native <select id="structureSelect"> stays in the DOM, synced (selected option), in sync with the visual picker
  * searchable modal: 100 lazy /thumb3d/<slug>.svg cards, active card highlighted, category tabs (All + 7)
  * search payload covers name / slug / category label / FEFCO-style code for every structure
  * picker is present on all 100 /dieline/<slug> pages, on /template/<preset> and /dieline/<slug>/<size>
"""
import html as html_lib
import os
import re
import sys
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)

_TMP = tempfile.mkdtemp(prefix="parceldie-picker-")
os.environ["PARCELDIE_DB"] = os.path.join(_TMP, "picker.db")
os.environ["PARCELDIE_DEMO_CHECKOUT"] = "1"
for k in ("PADDLE_API_KEY", "STRIPE_SECRET_KEY", "PADDLE_WEBHOOK_SECRET", "STRIPE_WEBHOOK_SECRET"):
    os.environ.pop(k, None)

import app as A  # noqa: E402
from dieline import catalog_presets as cp  # noqa: E402
from dieline import geometry as g  # noqa: E402

APP = A.app
APP.config["TESTING"] = True

CARD_RE = re.compile(
    r'<a class="sp-card(?P<active> is-active)?" href="(?P<href>[^"]+)" data-cat="(?P<cat>[^"]+)" '
    r'data-slug="(?P<slug>[^"]+)" data-search="(?P<search>[^"]*)"(?P<current>[^>]*)>'
)


def _cards(html):
    return [m.groupdict() for m in CARD_RE.finditer(html)]


class StructurePickerMarkupTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()
        # 2026-12-26: the picker lists the 12 public structures — test page = mailer-box (visible)
        r = self.c.get("/dieline/mailer-box")
        self.assertEqual(r.status_code, 200)
        self.html = r.get_data(as_text=True)

    def test_sidebar_trigger_shows_3d_thumb_name_category_and_chevron(self):
        html = self.html
        self.assertEqual(html.count('id="structurePickerBtn"'), 1)
        btn = re.search(r'<button type="button" id="structurePickerBtn"[^>]*>', html)
        self.assertIsNotNone(btn, "trigger must be a type=button (never submits the form)")
        tag = btn.group(0)
        self.assertIn('aria-haspopup="dialog"', tag)
        self.assertIn('aria-expanded="false"', tag)
        self.assertIn('aria-controls="structurePicker"', tag)
        self.assertIn('aria-labelledby="structureLabel structureTriggerName"', tag)
        self.assertIn('id="structureTriggerThumb" src="/static/thumbs_pbr/mailer-box.webp"', html)
        self.assertIn('<span class="struct-trigger-name" id="structureTriggerName">Mailer Box</span>', html)
        self.assertIn('<span class="struct-trigger-code">FEFCO 0427</span> · E-Commerce Mailers', html)
        self.assertIn('class="struct-trigger-chev" aria-hidden="true">▾</span>', html)

    def test_hidden_native_select_is_kept_and_synced(self):
        html = self.html
        sel = re.search(r'<select id="structureSelect"[^>]*>', html)
        self.assertIsNotNone(sel, "legacy #structureSelect must remain for select_option / no-JS flows")
        self.assertIn('class="sr-only"', sel.group(0))
        self.assertIn('tabindex="-1"', sel.group(0))
        # still holds one option per structure, grouped by the 7 categories
        body = html[sel.end():html.index("</select>", sel.end())]
        self.assertEqual(len(re.findall(r'<option value="[^"]+"', body)), len(A.VISIBLE_SLUGS))
        self.assertEqual(body.count("<optgroup "), 7)
        self.assertRegex(body, r'<option value="mailer-box" selected>')
        self.assertNotIn("vinyl-lp-mailer", body)

    def test_modal_dialog_has_100_lazy_3d_thumbnail_cards(self):
        from dieline import popularity as pop
        html = self.html
        dlg = re.search(r'<dialog id="structurePicker" class="struct-picker" aria-labelledby="structurePickerTitle">', html)
        self.assertIsNotNone(dlg)
        import app as _A
        vis = [x["slug"] for x in _A._structures_public()]
        cards = _cards(html)
        self.assertEqual(len(cards), len(vis))
        # 2026-12-26: picker cards = the public structures in popularity order
        self.assertEqual([c["slug"] for c in cards], vis)
        for c in cards:
            self.assertEqual(c["href"], "/dieline/%s" % c["slug"])
            self.assertEqual(c["cat"], g.STRUCTURES[c["slug"]]["category"])
        # each card carries its own crisp 3D-only WebP, lazy loaded
        imgs = re.findall(r'<span class="sp-thumb"><img src="/static/thumbs_pbr/([^"]+)\.webp" alt="[^"]+" width="360" height="270" loading="lazy" decoding="async"></span>', html)
        self.assertEqual(imgs, vis)

    def test_active_card_is_highlighted_and_only_one(self):
        cards = _cards(self.html)
        active = [c for c in cards if c["active"]]
        self.assertEqual(len(active), 1)
        self.assertEqual(active[0]["slug"], "mailer-box")
        self.assertIn('aria-current="page"', active[0]["current"])
        self.assertNotIn("aria-current", "".join(c["current"] for c in cards if not c["active"]))

    def test_category_tabs_cover_all_plus_7_categories_with_counts(self):
        html = self.html
        tabs = re.findall(r'<button type="button" class="sp-tab[^"]*" data-cat="([^"]+)" aria-pressed="(true|false)">([^<]+)<span class="sp-tab-count">(\d+)</span>', html)
        ids = [t[0] for t in tabs]
        self.assertEqual(ids, [c["id"] for c in g.CATEGORIES])
        self.assertEqual(ids[0], "all")
        self.assertEqual(len(ids), 8)
        self.assertEqual(tabs[0][1], "true", "All tab starts active")
        self.assertEqual(tabs[0][2].strip(), "All")
        import app as _A
        counts = {t[0]: int(t[3]) for t in tabs if t[0] != "all"}
        self.assertEqual(sum(counts.values()), len(A.VISIBLE_SLUGS))
        for cid, n in counts.items():
            want = sum(1 for sl in _A.VISIBLE_SLUGS if g.STRUCTURES[sl]["category"] == cid)
            self.assertEqual(n, want, cid)

    def test_search_payload_matches_name_slug_category_and_code(self):
        import app as _A
        cards = _cards(self.html)
        by_slug = {c["slug"]: c["search"] for c in cards}
        for slug in _A.VISIBLE_SLUGS:
            m = g.STRUCTURES[slug]
            hay = html_lib.unescape(by_slug[slug]).lower()
            self.assertIn(m["name"].lower(), hay, slug)
            self.assertIn(slug, hay, slug)
            self.assertIn(slug.replace("-", " "), hay, slug)
            self.assertIn(m["code"].lower(), hay, slug)
            self.assertIn(g.CATEGORIES[[c["id"] for c in g.CATEGORIES].index(m["category"])]["label"].lower(), hay, slug)
        # spot checks: searching "mailer" or a FEFCO code finds the matching structures
        self.assertIn("mailer", by_slug["mailer-box"])
        self.assertIn("fefco", by_slug["mailer-box"])
        self.assertTrue(any("0427" in v for v in by_slug.values()))

    def test_dialog_has_search_close_and_empty_state(self):
        html = self.html
        self.assertIn('id="structurePickerSearch" type="search"', html)
        self.assertIn('id="structurePickerClose" aria-label="Close structure picker"', html)
        self.assertIn('id="structurePickerEmpty" hidden', html)
        self.assertIn('id="structurePickerCount" aria-live="polite"', html)

    def test_js_and_css_wire_the_picker(self):
        with open(os.path.join(ROOT, "static", "js", "generator.js"), encoding="utf-8") as fh:
            js = fh.read()
        with open(os.path.join(ROOT, "static", "css", "app.css"), encoding="utf-8") as fh:
            css = fh.read()
        self.assertIn("function bindStructurePicker()", js)
        self.assertIn("bindStructurePicker();", js)
        self.assertIn("dialog.struct-picker", css)
        self.assertIn(".sp-grid", css)
        # mobile 390: full-width sheet + 2-column thumbnail grid + 44px touch targets
        mobile = css[css.index("@media (max-width: 700px)"):]
        self.assertIn("grid-template-columns: repeat(2, minmax(0, 1fr))", mobile)
        self.assertIn("min-height: 44px", mobile)


class StructurePickerAcrossPagesTests(unittest.TestCase):
    def setUp(self):
        self.c = APP.test_client()

    def test_every_structure_page_has_picker_with_its_own_trigger_thumb(self):
        import app as _A
        for slug in _A.VISIBLE_SLUGS:
            r = self.c.get("/dieline/%s" % slug)
            self.assertEqual(r.status_code, 200, slug)
            html = r.get_data(as_text=True)
            self.assertIn('id="structurePickerBtn"', html, slug)
            self.assertIn('id="structureTriggerThumb" src="/static/thumbs_pbr/%s.webp"' % slug, html, slug)
            self.assertEqual(len(_cards(html)), len(_A.VISIBLE_SLUGS), slug)
            active = [c["slug"] for c in _cards(html) if c["active"]]
            self.assertEqual(active, [slug], slug)
        # a hidden structure is still reachable by direct URL (noindex, Beta) with the public picker
        hid = self.c.get("/dieline/vinyl-lp-mailer")
        self.assertEqual(hid.status_code, 200)
        hhtml = hid.get_data(as_text=True)
        self.assertIn('id="structurePickerBtn"', hhtml)
        self.assertEqual(len(_cards(hhtml)), len(_A.VISIBLE_SLUGS))
        self.assertIn('name="robots" content="noindex, nofollow"', hhtml)

    def test_preset_and_size_pages_have_picker(self):
        p = cp.PRESETS[0]
        r = self.c.get("/template/%s" % p["slug"])
        self.assertEqual(r.status_code, 200)
        html = r.get_data(as_text=True)
        self.assertIn('id="structurePickerBtn"', html)
        self.assertIn('id="structureTriggerThumb" src="/static/thumbs_pbr/%s.webp"' % p["structure"], html)
        self.assertEqual(len(_cards(html)), len(A.VISIBLE_SLUGS))

        r2 = self.c.get("/dieline/mailer-box/220x160x80mm")
        self.assertEqual(r2.status_code, 200)
        html2 = r2.get_data(as_text=True)
        self.assertIn('id="structurePickerBtn"', html2)
        self.assertEqual(len(_cards(html2)), len(A.VISIBLE_SLUGS))
        self.assertEqual([c["slug"] for c in _cards(html2) if c["active"]], ["mailer-box"])


if __name__ == "__main__":
    unittest.main()
