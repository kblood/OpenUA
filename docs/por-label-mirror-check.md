# PoR wall-label mirror check (T4.12, Tier B)

**Status: HYPOTHESIS CHECK at Tier B (visual). `playable: false`. Binds no wall slot.** Written 2026-11-20 as task T4.12 of [por-conversion-plan.md](por-conversion-plan.md). `tools/por_label_mirror_check.py` is the check; `tests/test_por_label_mirror_check.py` pins it. Tier C (a walk on the live engine) is not run.

Evidence labels: **MEASURED** = counted by the tool on the ten surveys in `data/work/por-survey/`. **DERIVED** = my step from the measurements. **HYPOTHESIS** = the reading the verdict rests on.

---

## 0. Verdict

**Confirmed at Tier B strength, for one question only: the wall labels are not mirrored as a whole.** The identity (the labels and poses as recorded) matches all 820 captured views exactly. Every reflection of the map (mirror_x, mirror_y, transpose) matches 99 of the 820 views, and only 1 of the 717 views that a reflection actually changes. That is 0.14 % of the views it can discriminate, against the 25 % threshold set in advance.

The check does **not** settle which axis, or which absolute compass direction, the labels are on. A first-person view cannot see a rotation of the whole world with the observer (see section 3), so a placement rotated by 90, 180 or 270 degrees is invisible to this test. That part stays with the FRUA-side conventions (T4.8, section 1b) and a live walk.

| question | answer at Tier B | strength |
|---|---|---|
| Are the labels (E/W edges, x, facing E2/W6 and so on) mirrored relative to the captures? | **No** (MEASURED: the identity matches 820/820; reflections match 1 of 717 changed views) | Tier B, conditional on the walk's handedness (section 4) |
| Is the placement off by a global rotation? | **Not testable** here (rotations are invisible to the first-person view) | open: needs FRUA-side convention or Tier C |
| Which single axis a label error would lie on? | **Not testable** as a single-axis question: all reflections are one test | open |

---

## 1. Method

The inputs are the ten render reports in `data/work/por-survey/render-*.json` (820 views, 16x16 areas, cardinal facings only). Each report names its survey folder, area and WALLDEF sets, and the tool reads them through `tools/por_render_view.py`'s own loaders (`load_inputs`, `learn_background`, `score_view`). Nothing in `por_render_view` is modified.

Each captured view is re-rendered after a transform is applied to the map and the pose. The captured bytes are never changed.

| transform | map | pose | kind |
|---|---|---|---|
| identity | as recorded | as recorded | identity |
| mirror_x | x -> 15-x; E and W edges swapped | facing E<->W (2<->6, 1<->7, 3<->5) | reflection |
| mirror_y | y -> 15-y; N and S edges swapped | facing N<->S (0<->4, 1<->3, 5<->7) | reflection |
| rotate_180 | both of the above | facing +4 | rotation |
| transpose | x and y swapped; N<->W and E<->S edges | facing N<->W and E<->S (0<->6, 2<->4) | reflection |
| rotate_90 (diagnostic, not one of the five asked for) | 90 degrees, all edges turned | facing +2 | rotation |

Each transform is first checked against the walk's own compass (`pp.XD`, `pp.YD`) and the edge directions. A transform that fails this check refuses the run (test `test_a_mirror_that_does_not_swap_edges_is_caught`).

A render is **exact** when all 88x88 pixels equal the capture. Two background variants are scored:

- **learned**: the background is learned again for each transform, as `por_render_view.run` does.
- **fixed**: the identity's learned rows are used for every transform, so the background cannot adapt to the transform.

A view is **discriminating** for a transform when the transform changes the predicted wall-id grid of that view (`pp.predict_ids`). For a view that is not discriminating, the transform draws what the identity draws, so it cannot separate the two.

**Verdict rule** (fixed in the code, applied to the totals of all ten surveys):

- **contradicted**: a reflection matches more views exactly than the identity does.
- **confirmed**: the identity matches every view, and no reflection matches more than 25 % of its discriminating views, under either background variant.
- **ambiguous**: anything else, including any rotation that discriminates (which would mean the renderer is not rotation-invariant and the reflection test's premise fails).

---

## 2. Results (MEASURED)

Totals over the ten surveys (820 views; 2560 map cells):

| transform | kind | exact views | pixels exact | discriminating views | exact on discriminating | share | fixed-bg share | map cells changed |
|---|---|---|---|---|---|---|---|---|
| identity | identity | **820 / 820** | 100.00 % | 0 | 0 | n/a | n/a | 0 |
| mirror_x | reflection | 99 / 820 | 82.52 % | 717 | **1** | 0.14 % | 0.14 % | 1858 |
| mirror_y | reflection | 99 / 820 | 82.52 % | 717 | 1 | 0.14 % | 0.14 % | 2156 |
| transpose | reflection | 99 / 820 | 82.52 % | 717 | 1 | 0.14 % | 0.14 % | 2220 |
| rotate_180 | rotation | 820 / 820 | 100.00 % | **0** | 0 | n/a | n/a | 2240 |
| rotate_90 | rotation | 820 / 820 | 100.00 % | **0** | 0 | n/a | n/a | 2252 |

Per survey, for mirror_x (the three reflections give the same counts in every survey; section 3):

| survey | views | captured views not equal to their own flip | identity exact | mirror_x exact | discriminating | exact on discriminating | walk flip-equal |
|---|---|---|---|---|---|---|---|
| synth-a-GEO2_15 | 134 | 134 | 134 | 31 | 100 | 0 | 0 |
| synth-a-GEO2_20 | 132 | 123 | 132 | 19 | 113 | 0 | 0 |
| synth-a-GEO2_9 | 134 | 134 | 134 | 17 | 117 | 0 | 1 |
| synth-area1-GEO1_18 | 60 | 58 | 60 | 6 | 53 | 0 | 0 |
| synth-area3-GEO3_14 | 60 | 59 | 60 | 7 | 53 | 0 | 0 |
| synth-area4-GEO4_21 | 60 | 60 | 60 | 2 | 58 | 0 | 0 |
| synth-area5-GEO5_4 | 60 | 59 | 60 | 7 | 53 | 0 | 0 |
| synth-area6-GEO6_1 | 60 | 57 | 60 | 6 | 53 | 0 | 6 |
| synth-area7-GEO7_17 | 60 | 60 | 60 | 0 | 60 | 0 | 0 |
| synth-area8-GEO8_16 | 60 | 59 | 60 | 4 | 57 | 1 | 2 |

Three things the table shows:

- **The identity is exact on every view of every survey**, and it is not produced by a symmetric area: the same map changes in 80 to 248 of its 256 cells under mirror_x, depending on the survey.
- **The one reflection-exact discriminating view** (area8, seq 25, facing N) has only 7 drawn cells, and the two cells where the id grid differs render the same pixels. It is a coincidence of pixels, not a fit.
- **Captured views are asymmetric**: 803 of 820 captures differ from their own left-right flip. So the captures themselves carry the handedness the test needs. 17 views are left-right symmetric as pictures; they cannot discriminate by pixels.

The fixed-background column agrees with the learned one (the shares are the same to two decimals), so the background learning does not carry the result.

---

## 3. What the test is, structurally

**Rotations are invisible to a first-person view.** rotate_180 and rotate_90 give the identical predicted wall-id grid for every view (0 discriminating views in 820). A rigid rotation of the whole world together with the observer does not change what the observer sees, so the walk is invariant under it. The identity match for those transforms is an invariance, not evidence, and the tool says so in its verdict.

**All reflections are one test.** mirror_y equals rot180 composed with mirror_x, and transpose equals a 90-degree rotation composed with mirror_x. Since rotations are invariant, the three reflections give the same walk in every view. That is why their counts match in every survey. By the same argument the discriminating views are the same set for all three; checked directly on area1, and implied by the composition elsewhere. The test is a single **chirality** question: is the map mirrored as a whole? It cannot say which axis a label error would lie on.

**The verdict therefore has two parts.** The identity matching all 820 views shows the labels as recorded give the captured chirality. The rotation invariance shows that no first-person test can fix the absolute orientation of the placement.

---

## 4. Limits

- **Same decoder on both sides.** The walk's left/right choice (`tools/por_view_predict.left_of`, `f + 6`), the piece tables, and the 8X8D art are shared by the identity and by every transform. A label mirror is indistinguishable from a matching error in the walk's handedness, so the result is "the labels given this walk", not "the labels" in isolation.
- **Fitted renderer.** The renderer's hypotheses H1 to H4 (`tools/por_render_view.py`) were developed on these same captures with the labels as recorded. The identity match is therefore partly a fit. Only the reflections are an independent comparison, and they fail.
- **Background is in-sample.** The learned background uses the views it is scored on; the fixed-background column shows the result does not depend on that choice.
- **Piece tables are not mirror-symmetric.** The walk's flip-equal count is 9 of 820 (mirror_x), so a mirrored map does not render as a flipped picture. The test is therefore not "is the picture symmetric", and it is not a test of the captured image alone.
- **Symmetric areas and views.** No survey is symmetric as a map (80 to 248 changed cells per survey), and 17 captures are symmetric as pictures. The per-survey counts above show where the test has no power.
- **Only the five transforms asked for, plus one diagnostic.** A label-only relabel (E and W swapped without moving the map or the pose) is not a symmetry and is not in the tool. Its effect would be a different walk, not a reflection; it is not tested here.
- **Cardinal facings only**, 16x16 areas, ten surveys (820 views). Nothing is said about other areas.

---

## 5. What it means for the converter

- The converter writes PoR's N, E, S, W bytes in that order (identity on edges) and passes the facing codes through, with `y` as the FRUA column and `x` as the FRUA row (T4.8, section 3). A mirror of the converter's output relative to PoR's labels would be a mirror of the labels, and that is what this check excludes at Tier B, given the walk's handedness.
- T4.8's conditional (that PoR's labels mean compass directions, with `y` growing south and facing codes N0 E2 S4 W6) is **narrowed**, not closed. The chirality part now has support. The absolute orientation (is `N` north, is `E` east, in the FRUA frame) is not testable by a first-person view, because a global rotation leaves every view unchanged.
- Closing that part needs one of: the FRUA-side step-table signs read from the DATA image (T4.8 section 6), or a Tier C walk through an asymmetric corridor on the live engine.
- The walk's handedness is a shared assumption. If the FRUA engine's own left/right convention were wrong, both the labels and the placement would be off in the same way and this check would not show it.

---

## 6. Reproduce

```
python tools/por_label_mirror_check.py --install INSTALL \
    --render-report data/work/por-survey/render-*.json --out data/work/por-label-mirror
```

`INSTALL` is the read-only Pool of Radiance POOLRAD folder. Outputs are `por-label-mirror-check.json` and `.md` under `--out`, with no absolute paths and `playable: false`. The real-data test runs when `OPENUA_POR_INSTALL` names the install and `data/work/por-survey/render-synth-area1-GEO1_18.json` exists; it skips otherwise.

Tests: `python -m pytest tests/test_por_label_mirror_check.py -q --no-header -p no:cacheprovider`.

---

## 7. Rules

- Hypothesis labels only. `playable: false`. No emulator was run and no game was started.
- The retail install is read, never written. Outputs go under `data/work/por-label-mirror/`, which is git-ignored.
- Synthetic fixtures are written to a temporary folder. The real-data test is gated by `OPENUA_POR_INSTALL`.
