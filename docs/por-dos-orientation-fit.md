# PORSLICE DOS orientation fit: displayed (a,b) and GEO wall bytes

**Status: ORIENTATION FIT, HYPOTHESIS. `playable: false`. `tier_c: DOS-observed`.** Label: hypothesis. The pre-registered rule finds **no consistent rule** (best 49/63). Two post-hoc models that the pre-registration did not name both put the H0 identity mapping alone at 63/63, and one logged movement check favours it. Nothing here is a validated rule until the six live cells in section 6 are run. Written 2026-11-26 by a Haiku research agent, offline only: no emulator was touched and `por_frua_dos` was not called.

Files: `tools/por_dos_orientation_fit.py`, `tests/test_por_dos_orientation_fit.py` (18 tests, synthetic data), outputs under `data/work/por-orientation-fit/` (git-ignored: `fit_vis.json`, `fit_blk.json`, `run_vis.txt`, `run_blk.txt`, `panel_table.md`, helper scripts `make_montage.py`, `make_compass.py`, `corner_probe.py`, and `crops/`).

---

## 1. Short answer

| question | answer | strength |
|---|---|---|
| Displayed `(a,b)` | **a = GEO row** (E-W axis: W decreases a, E increases a); **b = GEO col** (N-S axis: N decreases b, S increases b). Cell read: `Geo.cell(col=b, row=a)`. | strong: readouts (section 2) + the best exploratory fit is this map |
| Byte order | bytes 0..3 = **N, E, S, W**, unpermuted | strong for the exploratory models; the pre-registered rule cannot separate it |
| Left / right | standard: L = facing turned left | exploratory fit only; mirror scores lower |
| What `por_to_frua` does | writes `set_cell(col=y, row=x)` with walls in `N,E,S,W` order (no permutation). Under the displayed map above this is **exactly right**. | consistent; see section 5 |
| The real mismatch | Faces whose texture slot is in **wall group 2 (slots 6-10)** are **never drawn** in PORSLICE (17 of 17 sides, about 8 distinct edges). Movement is not drawn-based, so these edges can still block. | a converter/art issue, not orientation |

The pre-registered rule (visible = any non-zero texture slot) does not fit anything. Its best member is the transpose at 49/63, which is what the T13.9 agent assumed. The transpose is contradicted by two logged movement records; the H0 identity member is not. So the T13.9 result ("no consistent rule") was an artefact of the visibility rule, not evidence against H0.

## 2. Coordinates: the readouts

Read from the status box (`data/work/frua-dos/`, cropped in `crops/readout*.png`, verified by the agent):

- Start (T13.1, manifest): area 10, readout `15,4`, compass `W`. `GEO010 entry_point(0)` = `(row 15, col 4, facing 6)` (`tools/geo.py:173-187`). So the readout is `(row, col)` for the entry tuple.
- `t5-01` `4,4` facing N, press `up` → `t5-05` readout **`4,3`**: N changes the second number (b). In geo terms col decreases.
- `t5-10` readout **`3,3`** after one move W from `4,3` (facing W): W changes the first number (a).
- `t4-17`..`t4-23`: E from `0,4` → `1,4` → `2,4` → `3,4` → `4,4`: E increases a.

This confirms the geometry the converter assumes: `y` runs south (b increases south), `x` runs east (a increases east), `y 0 = north` (`tools/por_map.py:189-214`). `por_map.build_openua_geo` writes PoR `(x,y)` at `cell(col=y, row=x)`, so the readout of a converted cell is **PoR (x,y)** itself.

The earlier T13.9 agent's convention (display `x,y` = `col,row`) is the transpose. It is contradicted by movement (section 4).

## 3. The pre-registered rule and what was run

The rule is in the docstring of `tools/por_dos_orientation_fit.py` and was fixed before the first run. Two honesty notes, which the note must carry:

1. The first run was after I had read the screenshots and the byte dump for the symmetric cell `(4,4)`, `(4,3)`. The rule text was written after that look, so the pre-registration is partial.
2. The exploratory models in section 4 were added **after** the pre-registered run, to explain its residuals. They are labelled post hoc throughout.

**Byte classes.** `high = b >> 4` (wall type), `slot = b & 0x0F` (texture). From `GEOGRIDS.TXT` lines 14-17 ("Blank Wall" = slot 0) and 20-36 (type 0 Open, 16 Secret, 32 Locked, ..., 224 Blocked, 240 False door), and `docs/geo-format.md:452-453, 476-479` ("0 draws nothing"):

- **VIS (primary, pre-registered):** a face is drawn iff `slot != 0`. This is the observed quantity (a drawn face).
- **BLK (sensitivity):** a wall iff `high != 0` (includes 0xF False door; the earlier draft's `{1..E}` left that out). On this data VIS and BLK give identical predictions, because every observed byte is either `00` or has both nibbles set (`run_blk.txt`).

**Family (768 members):** 8 symmetries of the display grid (the 8 dihedral maps; identity = H0) x 24 byte-to-direction permutations x 2 left/right x 2 variants (`own` = the cell's edge; `nb` = OR of the own edge and the neighbour's facing edge). Score = number of readable sides predicted correctly.

**Observations: 21 panels, 63 sides** (table in section 7). Repeats are listed once. Excluded: `t4-07` (readout `14,4` S after `right` from `14,7`: the unexplained position change the T13.9 log calls M3); `t4-14`, `t4-15` (no readable readout); `t5-10` (3,3 W: only far faces visible); duplicates `t4-06`, `t4-18`, `t4-22`, `t5-12`.

**Reading the faces.** Each side was read from the 3D view and checked with a top-corner probe. A **near side wall reaches the top corner** of the view (stone slant); an open near side shows the ceiling beam there. A face that starts mid-height is the **next cell's** wall seen through an open side (depth 2). A front face at depth 1 is a large block filling the view; a far front block is depth 2. This depth rule is my reading of the renderer's depth slices (`src/engine/boot.c:13628`, not DOS evidence) and corrects several earlier readings (section 7).

**Results (`data/work/por-orientation-fit/fit_vis.json`, 10,000 label shuffles):**

| member (sym\|perm\|LR\|variant) | matches / 63 | ties | member p (uncorrected) |
|---|---|---|---|
| `T\|NSEW\|std\|own` (display (a,b) = cell(col=a,row=b)) | **49** | 1 | 0.0002 |
| `T\|WSEN\|std\|nb` / `T\|WSEN\|std\|own` | 49 | 2 | 0.0001 |
| `T.rot180\|SNWE\|std\|own` | 46 | 1 | 0.0001 |
| **`id\|NESW\|std\|own` (H0, identity bytes)** | **46** | 2 | 0.0001 |
| `id\|NESW\|std\|nb` | 46 | 2 | 0.0001 |
| `T.flipB\|ESNW\|std\|own` | 45 | 1 | 0.0080 |
| `id\|WESN\|std\|own` | 45 | 1 | 0.0001 |

- Verdict (pre-registered): **no consistent rule**. No member reaches 63/63.
- Family-max p (max over 768 members, 10,000 shuffles of the item labels): **0.0038**. Whole-panel null (2,000 shuffles of panels): **0.0020**. The p-values are real, but the fit is weak: a constant "everything open" predictor scores **45/63** (the observed sides are 45 open, 18 wall), so the best member is only 4 above a constant. 63 sides from about 21 panels, with many sides sharing edges, makes the effective sample smaller than 63 and the p-values optimistic.
- Null mean of the family max: 42.6.

## 4. Post-hoc models (not pre-registered)

**Why:** the H0 identity member has **46/63**; its 17 misses are almost all on a single byte class (table in section 7, column "H0 VIS predicts"). Tabulated against the own-edge byte with **no** orientation applied:

| texture slot | observed sides |
|---|---|
| 0 | 28 open |
| 1, 3, D | 18 wall |
| 6, A | 17 open |

Slots 6 and A are never drawn, and no other slot is ambiguous. The engine's wall-set table (`src/engine/boot.c:13600-13613`, "slots 1-5 Wall1, 6-10 Wall2, 11-15 Wall3") groups them: slot 6 and slot A are both in **Wall2**, and the drawn ones are in Wall1 (1, 3) and Wall3 (D). This comment is the port's, not DOS evidence, so the group boundaries are taken from the engine, and only "which group is drawn" is fitted.

| model | learned bits | best member | H0 (`id\|NESW\|std\|own`) | next best | family p (2,000 shuffles, floor 1/2001) |
|---|---|---|---|---|---|
| per-slot visibility (6 classes) | 6 | `id\|NESW\|std\|own` 63 | **63** | `id\|WESN\|std\|own` 61 (4 classes) | 0.0005 |
| per-group visibility (none + Wall1..3, 4 classes) | 3 | `id\|NESW\|std\|own` 63 | **63** | `id\|WESN\|std\|own` 61 (3 classes) | 0.0005 |

Only the H0 identity member is perfect under either classifier. These models are **post hoc** and use the same observations to choose their visibility per class, so they are fitted, not validated. The group model is the defensible one: its class boundaries come from the engine, and it has the fewest free choices. The honest reading: with the group-2 faces undrawn, H0 with identity bytes explains all 63 sides. The `nb` variant is not evaluated in these models (the per-class fit uses the own edge only).

## 5. What `por_to_frua` does to the wall bytes, and does it predict the fit?

- **Placement:** `tools/por_map.py:419-421` `g.set_cell(c["y"], c["x"], walls=...)` = `cell(col=y, row=x)`. Under the displayed map (section 2) the cell reads as `(a,b) = (x,y)`, which is what H0 needs. **No change is indicated.**
- **Byte order:** `por_map.py:419-420` takes the walls in `("N","E","S","W")` order and writes them to bytes 0..3 unchanged (`map_edge(slot, door)` gives one byte per edge; no permutation). The H0 identity permutation is exactly that. **No change is indicated.** This is also what `docs/geo-format.md:113` and `GEOGRIDS.TXT` lines 6-9 state.
- **Start:** `por_map.py:422-424` `set_entry_point(0, row=ex, col=ey, facing)`: the readout `15,4` for the start is `(row, col)` = PoR `(x,y)`. Consistent.
- **Does the converter's transpose predict the best rule?** Under the pre-registered VIS rule, no: the pre-registered best is the transpose (49), and the converter's H0 identity scores 46. Under the exploratory group model, the converter's convention is the unique 63/63. So the converter predicts the best model, not the best pre-registered rule, and the disagreement is entirely the visibility rule.
- **Movement contradicts the transpose.** T13.9 logged `(14,5)` facing S moving to `(14,6)`; the transpose's edge there is `E6` (solid), H0's is `00`. Readouts `t4-18` (`0,4`) to `t4-19` (`1,4`) show an `up` facing E moving the party out of `(0,4)`; the transpose's E edge there is `E3` (solid), H0's is `00`. Readouts in `t4-03` (`14,5` S) and `t4-05` (`14,7` S) confirm a southward path between them. The move records are the earlier agents' logs, not re-run here.

**So what the converter must change: nothing in placement or byte order. The open item is the drawn-face problem for group 2** (slots 6-10). Candidates, none made: (a) the PORSLICE design binds no Wall2 art (check the `ART` folder and the design's art binding, `src/engine/boot.c` `g_cw_sid`); (b) the converter should map PoR wall slots into the drawn groups, or the art binding should be extended. Decide after the live test in section 6.

## 6. Next live test (at most six cells)

Movement, not drawing, is the discriminator: a solid edge (high nibble 14) should block `up`. The party is seen in the readout before and after each press; a blocked press leaves it unchanged. Predictions:

| # | area | cell (a,b) | facing | H0 predicts | transpose predicts | why |
|---|---|---|---|---|---|---|
| 1 | 10 | (15,4) start | N | **blocked** (edge `E6`) | pass | start cell; drawn open, so the view cannot tell |
| 2 | 10 | (14,4) | N | **blocked** (`E6`) | pass | reached by one `up` facing W from the start |
| 3 | 10 | (14,6) | W | **blocked** (`ED`, group 2 drawn) | pass | reached by S moves |
| 4 | 11 | (0,4) | N | **pass** (`00`) | blocked (`ED`) | control, after the passage |
| 5 | 11 | (0,4) | S | **blocked** (`E6`) | pass | drawn open |
| 6 | 11 | (2,4) | S | **blocked** (`E6`) | pass | drawn open; already seen |

If H0 is right, 1, 2, 3, 5, 6 block and 4 passes. If the transpose is right, the reverse. A mixed result means neither; the rule then needs the edge bytes read again. Record readout before/after each press and the screenshot. This test is for a Haiku live agent; it is not run here.

## 7. Per-panel table (21 panels, 63 sides)

`F`, `L`, `R` = observed sides (`W` = face drawn, `O` = no face). "H0 VIS predicts" marks `!` where the pre-registered VIS prediction disagrees with the observation. "H0 group-model" is the per-group rule from section 4 (all 63 agree).

| # | area | display (a,b) | facing | F | L | R | own edges N,E,S,W (H0) | H0 VIS predicts F/L/R | H0 group-model F/L/R | source |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | 11 | (4,4) | N | W | W | W | 13 13 00 13 | F:W L:W R:W | F:W L:W R:W | t5-01-4,4-N.png |
| 2 | 11 | (4,4) | W | W | O | W | 13 13 00 13 | F:W L:O R:W | F:W L:O R:W | t5-02-4,4-W.png |
| 3 | 11 | (4,4) | S | O | W | W | 13 13 00 13 | F:O L:W R:W | F:O L:W R:W | t5-03-4,4-S.png |
| 4 | 11 | (4,4) | E | W | W | O | 13 13 00 13 | F:W L:W R:O | F:W L:W R:O | t5-04-4,4-E.png (repeat t4-23) |
| 5 | 11 | (4,3) | N | O | O | O | 00 00 11 00 | F:O L:O R:O | F:O L:O R:O | t5-06-cell4,3-W.png (compass N) |
| 6 | 11 | (4,3) | W | O | W | O | 00 00 11 00 | F:O L:W R:O | F:O L:W R:O | t5-07-cell4,3-W.png |
| 7 | 11 | (4,3) | S | W | O | O | 00 00 11 00 | F:W L:O R:O | F:W L:O R:O | t5-08-cell4,3-S.png |
| 8 | 11 | (4,3) | E | O | O | W | 00 00 11 00 | F:O L:O R:W | F:O L:O R:W | t5-09-cell4,3-E.png |
| 9 | 11 | (2,4) | S | O | O | O | 00 00 E6 00 | F:W! L:O R:O | F:O L:O R:O | t5-11-at-2,4S.png |
| 10 | 11 | (0,4) | E | O | O | O | 00 00 E6 13 | F:O L:O R:W! | F:O L:O R:O | t4-17-up-E-gateway.png (repeat t4-18) |
| 11 | 11 | (1,4) | E | O | O | O | 1A 00 16 00 | F:O L:W! R:W! | F:O L:O R:O | t4-19-a11-up1.png |
| 12 | 11 | (2,4) | E | O | O | O | 00 00 E6 00 | F:O L:O R:W! | F:O L:O R:O | t4-20-a11-up2.png |
| 13 | 11 | (3,4) | E | W | O | O | 00 11 00 00 | F:W L:O R:O | F:W L:O R:O | t4-21-a11-up3.png (repeat t4-22) |
| 14 | 10 | (15,4) | S | O | W | O | E6 13 E6 00 | F:W! L:W R:O | F:O L:W R:O | t5-14-a10-15,4-S.png |
| 15 | 10 | (15,4) | E | W | O | O | E6 13 E6 00 | F:W L:W! R:W! | F:W L:O R:O | t5-15-a10-15,4-E.png |
| 16 | 10 | (15,4) | N | O | O | W | E6 13 E6 00 | F:W! L:O R:W | F:O L:O R:W | t5-16-a10-15,4-N.png |
| 17 | 10 | (15,4) | W | O | O | O | E6 13 E6 00 | F:O L:W! R:W! | F:O L:O R:O | t5-13-a10-start.png (repeat t5-12) |
| 18 | 10 | (14,4) | W | O | O | O | E6 00 16 E6 | F:W! L:W! R:W! | F:O L:O R:O | t5-17-a10-14,4-W.png |
| 19 | 10 | (14,4) | E | O | O | O | E6 00 16 E6 | F:O L:W! R:W! | F:O L:O R:O | t4-16-turnback.png |
| 20 | 10 | (14,5) | S | O | O | W | 13 00 00 ED | F:O L:O R:W | F:O L:O R:W | t4-03-up.png |
| 21 | 10 | (14,7) | S | O | O | W | 00 00 E6 13 | F:W! L:O R:W | F:O L:O R:W | t4-05-up.png (repeat t4-06) |

All entries are re-read by the agent this session (3D view; the readout and compass were checked for every panel used). Corrections to the T13.3 and T13.9 readings (not overwriting them):

- `(4,3)` N: R is **open** (T13.9 said wall). The stone there starts mid-height (next cell).
- `(15,4)` S: R is **open** (T13.9 said red-brick wall). The brick starts mid-height.
- `(15,4)` E, `(15,4)` W, `(14,4)` W and `(14,4)` E: the red brick on the left or right starts mid-height (depth 2), so the near side is open.
- `(0,4)` E (T13.3 "L stone"): the stone starts mid-height, so L is open.
- `(2,4)` E (T13.3 "F stone wall with dark doorway at ~2"): the wall is at depth 2, so F is open.
- `(2,4)` S and `(14,7)` S: new readings from this pass. `t5-12` (labelled `(0,4)` W by the agent) reads `15,4`, and its view matches `t5-13`, so it is a repeat of `(15,4)` W.

## 8. Limits

- The 21 panels come from about 8 distinct edge bytes; the post-hoc group model is supported by roughly that many independent edges. Treat the 63/63 as a strong hint, not a fit.
- Visibility, not orientation, drives most of the residual; the group boundaries come from the port's comment, and the DOS renderer's wall-group behaviour is unverified.
- The screen shows no area number. Area membership of each panel comes from the walk (the passage and arrival events in T13.3/T13.9), not from the display; the readouts and compasses were checked, the area was not.
- The movement logs (T13.3, T13.9) are cited from the plan doc, not re-run. Section 6 is the test that would confirm or refute H0 without relying on drawing.
- The depth rule for side faces is a reading of the renderer, not measured against DOS source.
- Nothing here changes `por_to_frua`, `por_game_module.py`, `docs/por-conversion-plan.md` or the index (the request asked for one note). The "converter orientation" entry in `docs/por-evidence-status.md:64` should be updated by the orchestrator after the live test.

## 9. Test line

`python -m pytest tests/test_por_dos_orientation_fit.py -q -p no:cacheprovider` : **18 passed** (synthetic data; covers the byte classes, the wall-group boundaries, H0 mapping, the transpose, standard vs mirror left/right, the own vs neighbour OR, planted-member recovery, the p-value range, the group-model recovery, and the observation table shape).
