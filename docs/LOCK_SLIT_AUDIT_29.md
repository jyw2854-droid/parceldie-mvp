# ParcelDie — 29-structure receiving lock-slit audit (2026-12-24)

User feedback (verbatim): **"보면 도면이 종이 집어넣어서 고정 할때 고정하는 종이 넣는 구멍도 없어"**
— the dielines carried tuck / lock tabs but no receiving hole for the locking paper to go into.

Goal: every one of the 101 structures is audited for whether a tuck / lock / ear / clasp tab physically
needs a receiving opening, and every box that needs one gets a real die-cut receiving slit on the **CUT
layer** (`kind='lock_slit'`, pierced in 3D, included in SVG / PDF / AI / DXF CUT and in the free preview
PNG — no extra numeric dimensions are added; only the cut slit line shows).

Implemented centrally in `dieline/lock_slits.py` (`LOCK_SLIT_AUDIT` + `add_receiving_slits()` called from
`geometry.build_dieline()` after option cutouts, and `clear_label_position()` keeps the 2D panel label off
each slit so the cut line stays readable). The generator / PDF spec sheet also gains one
`Receiving slit (...)` formula row per updated structure.

> Note on the original read-only scan: it looked for a top-level `model.holes` field that does not exist
> in the built document, so it reported 0 receiving slots for all 29 boxes. This audit inspected the real
> per-face holes (`layers['holes']` / `model.faces[*].holes`) and found that **mailer-box** (4 base lock
> slots) and **lipstick-slim-carton** (2 safety-tuck slits) already had their receiving openings — they
> are classified `already_done` and left unchanged. (long-carry-mailer was rebuilt to the user's 5-panel
> double-lid CAD on 2026-12-24: its hidden lock tab is cut in the blank, so it moved to `friction_fit`.)

## Summary

| Metric | Count |
|---|---:|
| Audited structures (TUCK / LOCK / EAR / CLASP faces) | 29 |
| `slit_added` — new die-cut receiving slit(s) added on the CUT layer | 15 |
| `already_done` — receiving slots were already present (verified, unchanged) | 2 |
| `friction_fit` — plain tuck / self-locking base / glue / telescopic lid: no slit cut (documented) | 12 |

### Classification rule

- **slit_added**: a lock tab, side wing, lock ear, clasp tongue or full-width front skirt folds **over**
  a wall/panel; the target panel gets a stadium die-cut receiving slit (`kind='lock_slit'`) directly
  opposite the tab tip line, slightly narrower than the tab so the paper catches, and clamped inside the
  panel polygon for every case size.
- **already_done**: the receiving slot already ships (mailer-box base lock slots; lipstick safety-tuck
  slits).
- **friction_fit**: a plain tuck flap slips **inside** the closure (reverse/straight tuck end, bakery
  cartons, pharma carton, euro hang box, tear-away carton), or the base locks by its own die-cut flaps
  (crash-lock / 1-2-3 snap-lock), or the box closes by glue ears / telescopic lid (cd-sleeve, heart-box).
  Cutting a hole here would be wrong packaging and would weaken a clean carton — so none is cut.

### What was added where (at default size, mm)

| Structure | Target face(s) | Slits | Slit size at default (long × short mm) | Placement / after |
|---|---|---:|---|---|
| `burger-clamshell` | front | 1 | front: 39.5×2.7 | 1 horizontal CUT slit on the front wall, centred opposite the LOCK TAB tip |
| `bento-lunch-box` | left, right | 2 | left: 90.1×2.4; right: 90.1×2.4 | 1 CUT slit on each side wall opposite the LOCK WING tip |
| `egg-carton-6` | left, right | 2 | left: 15.4×2.1; right: 15.4×2.1 | 1 CUT slit on each side wall opposite the LOCK EAR tip |
| `donut-flat-box` | front | 2 | front: 78.8×3.0; front: 78.8×3.0 | 2 CUT slits on the short front wall under each split tuck |
| `shoe-box-hinged` | front | 1 | front: 163.3×3.0 | 1 horizontal CUT slit on the front wall opposite the TUCK FLAP tip |
| `double-lid-mailer` | front | 2 | front: 68.4×3.0; front: 68.4×3.0 | 2 CUT slits on the front wall opposite the TUCK A and TUCK B tips |
| `corner-crush-mailer` | front | 1 | front: 164.1×3.0 | 1 horizontal CUT slit on the front wall opposite the TUCK tip |
| `bowtie-mailer` | front | 1 | front: 72.4×2.0 | 1 horizontal CUT slit on the front wall opposite the TUCK tip |
| `eyeglasses-case-box` | front | 1 | front: 41.7×3.0 | 1 horizontal CUT slit below the pinch scoop on the front wall |
| `business-card-box` | front | 1 | front: 29.4×1.8 | 1 horizontal CUT slit below the thumb scoop on the front wall |
| `envelope-clasp-mailer` | back, flap | 2 | back: 43.7×2.2; flap: 43.7×2.2 | 2 aligned CUT slits (pointed flap + back panel) at the clasp tongue tip line |
| `watch-pillow-box` | front | 1 | front: 27.1×2.0 | 1 horizontal CUT slit on the front wall opposite the CLASP tip |
| `flip-top-box` | front | 2 | front: 46.0×3.0; front: 46.0×3.0 | 2 horizontal CUT corner catch slits on the front wall at the skirt edge line |
| `vinyl-lp-mailer` | front | 2 | front: 46.0×3.0; front: 46.0×3.0 | 2 horizontal CUT corner catch slits on the front wall at the skirt edge line |
| `angled-tuck-box` | right | 1 | right: 32.9×1.8 | 1 vertical-axis CUT slit on the low right side wall opposite the TUCK FLAP tip |

### Slit detail (exact rules)

- **`burger-clamshell`** — Trapezoid lock tab hangs outside the front wall; the wall needs a die-cut receiving slit at the tab tip line so the tab clicks in.
- **`bento-lunch-box`** — Side lock wings fold down over the side walls; each wall gets a die-cut receiving slit at the wing tip line. Front tuck stays friction-fit inside the front wall.
- **`egg-carton-6`** — Side lock ears fold down outside the side walls; each wall gets a die-cut receiving slit at the ear tip line. Front LOCK TUCK stays friction-fit inside the front wall.
- **`donut-flat-box`** — Two split front tuck flaps; the short front wall gets two catch slits just under its top edge, centred under each tuck.
- **`shoe-box-hinged`** — Wide front tuck flap slides inside the front wall; the wall gets a receiving slit at the tuck tip line so the lid stays locked.
- **`double-lid-mailer`** — Twin front tuck flaps side by side; the front wall gets two catch slits centred under each tuck (clear of the return tear perforations).
- **`corner-crush-mailer`** — Front tuck flap needs a catch slit in the front wall at the tuck tip line.
- **`bowtie-mailer`** — Front tuck gets a catch slit in the front wall. The swallow-tail bow ears only sit against the side walls decoratively, so no side slit is cut.
- **`eyeglasses-case-box`** — Front tuck flap under the pinch-scooped front wall; the catch slit sits just below the scoop opposite the tuck tip.
- **`business-card-box`** — Front tuck flap under the thumb-scooped front wall; the catch slit sits just below the scoop opposite the tuck tip.
- **`envelope-clasp-mailer`** — Clasp envelope construction: the clasp slot is punched through both the pointed flap and the back panel where the tongue tip lands.
- **`watch-pillow-box`** — Front clasp tab needs a receiving slit in the front wall at the clasp tip line.
- **`flip-top-box`** — Full-width front skirt drops over the front wall; two corner catch slits in the front wall at the skirt's bottom-edge line lock the lid like a pizza box.
- **`vinyl-lp-mailer`** — Full-width front skirt drops over the front wall; two corner catch slits in the front wall at the skirt's bottom-edge line lock the lid. Bumper wings stay protective over-folds.
- **`angled-tuck-box`** — Roof tuck flap folds down inside the low right side wall; the low wall gets a receiving slit at the tuck tip line.

## Full table (before → after → reason)

| Structure | Name | Tab / lock face(s) | Status | Before | After | Reason |
|---|---|---|---|---|---|---|
| `burger-clamshell` | Burger Clamshell | LOCK TAB (front, folds down outside the front wall) | `slit_added` | LOCK TAB present, front wall plain (0 holes) | 1 horizontal CUT slit on the front wall, centred opposite the LOCK TAB tip | Trapezoid lock tab hangs outside the front wall; the wall needs a die-cut receiving slit at the tab tip line so the tab clicks in. |
| `bento-lunch-box` | Bento Lunch Box | LOCK WING x2 (fold down outside the left/right side walls) | `slit_added` | LOCK WING x2 present, side walls plain | 1 CUT slit on each side wall opposite the LOCK WING tip | Side lock wings fold down over the side walls; each wall gets a die-cut receiving slit at the wing tip line. Front tuck stays friction-fit inside the front wall. |
| `egg-carton-6` | 6-Egg Carton | LOCK EAR x2 (fold outside the side walls) | `slit_added` | LOCK EAR x2 present, side walls plain | 1 CUT slit on each side wall opposite the LOCK EAR tip | Side lock ears fold down outside the side walls; each wall gets a die-cut receiving slit at the ear tip line. Front LOCK TUCK stays friction-fit inside the front wall. |
| `donut-flat-box` | Donut Flat Box | TUCK FLAP x2 (split tucks either side of the thumb scoop) | `slit_added` | TUCK FLAP x2 present, front wall plain | 2 CUT slits on the short front wall under each split tuck | Two split front tuck flaps; the short front wall gets two catch slits just under its top edge, centred under each tuck. |
| `shoe-box-hinged` | Hinged Shoe Box | TUCK FLAP (wide front tuck) | `slit_added` | TUCK FLAP present, front wall plain | 1 horizontal CUT slit on the front wall opposite the TUCK FLAP tip | Wide front tuck flap slides inside the front wall; the wall gets a receiving slit at the tuck tip line so the lid stays locked. |
| `double-lid-mailer` | Double-Lid Mailer | TUCK A + TUCK B (twin front tucks) | `slit_added` | TUCK A/B present, front wall has only tear perforations | 2 CUT slits on the front wall opposite the TUCK A and TUCK B tips | Twin front tuck flaps side by side; the front wall gets two catch slits centred under each tuck (clear of the return tear perforations). |
| `corner-crush-mailer` | Corner-Crush Mailer | TUCK (front tuck) | `slit_added` | TUCK present, front wall plain | 1 horizontal CUT slit on the front wall opposite the TUCK tip | Front tuck flap needs a catch slit in the front wall at the tuck tip line. |
| `bowtie-mailer` | Bowtie Mailer | TUCK (front tuck); BOW EAR x2 are decorative over-folds | `slit_added` | TUCK present, front wall plain | 1 horizontal CUT slit on the front wall opposite the TUCK tip | Front tuck gets a catch slit in the front wall. The swallow-tail bow ears only sit against the side walls decoratively, so no side slit is cut. |
| `eyeglasses-case-box` | Eyeglasses Case Box | TUCK FLAP (front tuck) | `slit_added` | TUCK FLAP present, scooped front wall plain | 1 horizontal CUT slit below the pinch scoop on the front wall | Front tuck flap under the pinch-scooped front wall; the catch slit sits just below the scoop opposite the tuck tip. |
| `business-card-box` | Business Card Box | TUCK FLAP (front tuck) | `slit_added` | TUCK FLAP present, scooped front wall plain | 1 horizontal CUT slit below the thumb scoop on the front wall | Front tuck flap under the thumb-scooped front wall; the catch slit sits just below the scoop opposite the tuck tip. |
| `envelope-clasp-mailer` | Envelope Clasp Mailer | TUCK CLASP (rounded tongue folded over the pointed flap tip) | `slit_added` | TUCK CLASP present, back panel & flap plain | 2 aligned CUT slits (pointed flap + back panel) at the clasp tongue tip line | Clasp envelope construction: the clasp slot is punched through both the pointed flap and the back panel where the tongue tip lands. |
| `watch-pillow-box` | Watch Pillow Box | CLASP (0.34-L front tab) | `slit_added` | CLASP present, front wall plain | 1 horizontal CUT slit on the front wall opposite the CLASP tip | Front clasp tab needs a receiving slit in the front wall at the clasp tip line. |
| `flip-top-box` | Flip-Top Box | FRONT SKIRT (drops down outside the front wall) | `slit_added` | FRONT SKIRT present, front wall plain | 2 horizontal CUT corner catch slits on the front wall at the skirt edge line | Full-width front skirt drops over the front wall; two corner catch slits in the front wall at the skirt's bottom-edge line lock the lid like a pizza box. |
| `vinyl-lp-mailer` | Vinyl LP Mailer | FRONT SKIRT (drops down outside the front wall) + decorative bumper wings | `slit_added` | FRONT SKIRT present, front wall plain | 2 horizontal CUT corner catch slits on the front wall at the skirt edge line | Full-width front skirt drops over the front wall; two corner catch slits in the front wall at the skirt's bottom-edge line lock the lid. Bumper wings stay protective over-folds. |
| `angled-tuck-box` | Angled Tuck Box | TUCK FLAP (tucked inside the low right wall) | `slit_added` | TUCK FLAP present, low side wall plain | 1 vertical-axis CUT slit on the low right side wall opposite the TUCK FLAP tip | Roof tuck flap folds down inside the low right side wall; the low wall gets a receiving slit at the tuck tip line. |
| `mailer-box` | Mailer Box | CORNER EAR x4, LID EAR x2, TUCK FLAP; rolled inner-wall lock tabs | `already_done` | 4 base lock slots already present (receiving the rolled inner-wall tabs) | unchanged — verified the 4 base slots align with the inner-wall tabs; no extra hole added | FEFCO 0427 roll-end mailer: the 4 base lock slots (kind='slot') already receive the locking tabs of the double rolled side walls. The front tuck flap slides inside the front wall (friction); corner/lid ears are friction folds. |
| `lipstick-slim-carton` | Lipstick Slim Carton | TUCK top + bottom (straight tuck) | `already_done` | 2 safety-tuck lock slits + thumb notch already present on the front panel | unchanged — existing safety-tuck slits verified inside the front panel | Straight-tuck carton with the safety-tuck detail already cut: 2 safety-tuck lock slits (kind='slot') either side of the oval thumb notch on the front panel. Tuck tips are otherwise friction-fit inside the front wall. |
| `long-carry-mailer` | Long Carry Mailer | TOP TUCK TAB (centre, with thumb notch) + HIDDEN LOCK TAB across the front-wall / inner-lid fold | `friction_fit` | CAD front wall + back wall plain; hidden lock tab cut in the blank | no hole added — tuck + hidden lock tab folds (documented) | 5-panel double-lid carry box (user CAD 2026-12-24): the outer lid's top tuck tab folds down outside the front wall (friction) and the hidden lock tab is already cut into the blank across the 121 mm fold slit — the CAD has no separate receiving slit or lock hole. |
| `tuck-end-carton` | Reverse Tuck End Carton | TUCK x2 (top front, bottom back) | `friction_fit` | plain tuck-end carton, no receiving slit | no hole added — friction-fit tuck (documented) | ECMA A20.20.03.01 reverse tuck end: both tuck flaps slip inside the end closures and are held by friction with the dust flaps. Real cartons carry no receiving slit (an optional thumb notch exists as a generator option). |
| `straight-tuck-end` | Straight Tuck End Carton | TUCK x2 (both on the front) | `friction_fit` | plain tuck-end carton, no receiving slit | no hole added — friction-fit tuck (documented) | ECMA A20.20.03.03 straight tuck end: tuck flaps slip inside the end closures, friction-fit with the dust flaps. No receiving slit in the real construction. |
| `auto-lock-bottom` | Auto-Lock Bottom Box | SIDE LOCK x2, LOCK (BACK) with notch, LOCK (FRONT) with tongue, TUCK top | `friction_fit` | self-locking crash bottom + friction tuck | no hole added — self-locking flaps (documented) | ECMA A60.20 crash-lock / auto-lock bottom: the bottom locks by its own die-cut major flaps (semicircular tongue Ø = notch Ø + 4 mm) and 45° glue-web crease — a self-locking interlock, not a receiving hole. Top tuck is friction-fit. |
| `snap-lock-bottom` | Snap-Lock / 1-2-3 Bottom Box | 1 / 2 / 3 bottom flaps with lock tongue, TUCK top | `friction_fit` | 1-2-3 self-locking bottom + friction tuck | no hole added — interlocking flaps (documented) | ECMA A55.20 1-2-3 snap-lock bottom: the front flap's lock tongue snaps under the notched back flap — the flaps interlock with each other, no separate receiving slit. Top tuck is friction-fit. |
| `euro-hang-box` | Euro Hang Box | TUCK (inside the back panel) | `friction_fit` | friction tuck inside the back | no hole added — friction-fit tuck (documented) | Retail tuck carton: the top tuck slips inside the back panel (friction-fit); the header euro slot is a hang hole, not a lock. |
| `tear-away-display-box` | Tear-Away Display Box | TUCK (front tuck lid) | `friction_fit` | friction tuck inside the front | no hole added — friction-fit tuck (documented) | Shelf-ready carton: lid tuck slips inside the front panel, friction-fit; the perforated rip panel is the opening feature. |
| `cookie-window-carton` | Cookie Window Carton | TUCK top + bottom | `friction_fit` | friction tuck top + bottom | no hole added — friction-fit tuck (documented) | Low tuck-end bakery carton: both tucks slip inside the closures with dust flaps, friction-fit; the windows are display cutouts. |
| `dropper-serum-box` | Dropper Serum Box | TUCK top + bottom, NECK LOCK (inner flap) | `friction_fit` | friction tuck top + bottom, inner neck lock flap | no hole added — friction-fit tuck (documented) | Straight-tuck tube: tucks slip inside the closures (friction-fit); the NECK LOCK is an inward-folding cradle flap, not a lock tab. |
| `blister-pharma-carton` | Blister Pharma Carton | TUCK top + bottom | `friction_fit` | friction tuck top + bottom | no hole added — friction-fit tuck (documented) | Reverse tuck carton with tamper-evident tear perforations: tucks slip inside the closures, friction-fit. |
| `cd-sleeve` | CD Pocket Sleeve | GLUE EAR x2 (folded 180° inside) | `friction_fit` | glue ears only, no lock tab | no hole added — glue-closed sleeve (documented) | Square pocket sleeve: top and bottom glue ears bond 180° inside; there is no tuck/lock tab to receive. The thumb cutout is the opening feature. |
| `heart-box` | Heart Gift Box | GLUE TAB x18 per tray/lid hull walls | `friction_fit` | two-piece telescopic lid + glue tabs | no hole added — telescopic lid / glue-sealed (documented) | Two-piece telescopic heart box: the enlarged lid drops over the base tray; walls bond with glue tabs. No tuck/lock tab needs a receiving slit. |

## Tests & proof

- `tests/test_lock_slit_audit.py` (16 tests): registry covers exactly the 29 audited slugs and counts
  (15 / 3 / 11); every `slit_added` structure emits `slit_count` `lock_slit` CUT holes inside its target
  panel polygon for default + all presets + stretched/squashed sizes; each slit is pierced in the 3D
  model; slits appear in the SVG/DXF CUT layer; panel labels never cover a slit; export-unlock
  signatures match the pre-audit build; `already_done` slots are intact; `friction_fit` structures
  receive no slit; the spec sheet names each receiving slit; the five key boxes (mailer-box,
  burger-clamshell, bento-lunch-box, egg-carton-6, envelope-clasp-mailer) build cleanly for 2D (SVG +
  free preview PNG) and 3D (half-fold & closed).
- `tests/capture_lock_slits.py` — before/after browser proof sheets in
  `downloads/parceldie-lock-slits-2026-12-24/`:
  - `before-after-mailer-box-slots.png` (verified existing 4 base lock slots, unchanged)
  - `before-after-clamshell-bento-egg.png`
  - `after-lock-slits-sheet.png` (15 updated 2D dielines + 4 closed 3D renders)

