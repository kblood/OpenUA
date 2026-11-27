# G-ART P2: event pictures for the converted module (static; DOS not run)

**Status: 2026-11-27. `playable: false`. Static work only: no DOS run, no window, nothing committed.**
Workstream P2 of PLAN P (`docs/por-conversion-plan.md`). Builds on P1 (`docs/gfx-p1-converter-fixes.md`:
byte 7 = 128 and the `openua.pic-bindings` table) and on A4h (`docs/gfx-a4h-event-picture-arm.md`).

Labels: **OBSERVED** = seen in a DOSBox-X run (A4h) or read from a file here (path given). **MEAS** = measured
from a file here. **ASSUME** = a reading, not checked. **HYPOTHESIS** = not settled by a run.

## 0. Answer in brief

1. **Scope.** The repo holds converted text or encounter events for **area 2 only** (`POR2B20`, GEO2 block 20).
   Areas 1, 3, 4, 6 and 8 have walls only (P3 built them; no observed-event or encounter output exists for them),
   so their picture plan is empty (MEAS: `data/work/por-observed-events/`, `data/work/por-encounter-events/`).
   Area numbers here are the PoR GEO number as the walls work uses them (P3/P5), not `tools/por_game_module.py`'s
   numbering (areas 5..33).
2. **Eleven pictured events, six pictures.** Ten bindings (eight text messages, two combat intros) and one
   alternative test file. Table in section 1.
3. **Ids.** Free ids below 240 (stock PIC masters read from the FRUA install, MEAS): **84** (band A 48, B 28,
   C 0, D 0, E 0, F 8). The bound pictures use **235, 236, 237, 238, 239** and the DOS-test alternative uses
   **232**. Id 235 is the one the A4h run observed (the PoR orc in DOS). The other five are the same band
   letter F but **not observed** (flagged, section 4).
4. **Conflict.** Goblin value 130: block 2 has 13 matched shots, block 4 has 2 (the orc picture, same digest as
   block 4 of 129/137/141). Chosen: **block 2 (ASSUME)**. Block 4 is the DOS alternative at id 232.
5. **Byte diff (dry run, OBSERVED here as file bytes, MEAS):** with `--pic-bindings`, the only bytes that change
   in the module are **bytes 6 and 7 of the bound event slots**: text slots 2, 3, 7, 10, 11, 13, 14, 17 (observed
   run) and the two encounter slots 18 and 19 (encounter run). No MAP, STRG, HDR or other ENCR byte changes.
   Without the table the output is byte-identical to the existing run (`cmp` against
   `data/work/por-observed-events/area2-b20/POR2B20.DSN/GEO002.DAT`).
6. **Nothing is shown in DOS.** Every picture below is a file-level result. The DOS order is in section 5.

## 1. The plan (MEAS from the matcher and the converted events; ASSUME for the block choice)

| event | kind | PoR value | PoR source (block) | FRUA id | slot | note |
|---|---|---:|---|---:|---:|---|
| SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. | text | 129 | PIC1 block 4 (12 shots) | 235 | 2 | A4h orc id |
| orc-129-11-0 (combat, 4 x ORC) | encounter | 129 | PIC1 block 4 | 235 | 18 | replaces hook (11,0) |
| A HEALTHY-LOOKING GOBLIN IS INSTRUCTING... | text | 130 | PIC1 block 2 (13 shots) **conflict** | 236 | 3 | block 4 alt = id 232 |
| YOU INTERRUPT SOME FEEDING KOBOLDS. | text | 134 | PIC2 block 0 (4 shots) | 237 | 7 | |
| kobold-134-7-0 (combat, 12 x KOBOLD) | encounter | 134 | PIC2 block 0 | 237 | 19 | |
| A LARGE ORC RAISES HIS HEAD AND SNARLS... | text | 137 | PIC1 block 4 | 235 | 10 | thin event |
| SOME HOBGOBLINS ARE ARGUING OVER A PILE OF GOLD. | text | 138 | PIC1 block 6 (2 shots) | 238 | 11 | thin event |
| GUARDS RUN TO INTERCEPT YOU. | text | 141 | PIC1 block 4 (2 shots) | 235 | 13 | thin event |
| YOU INTRUDE ON A GATHERING OF MONSTER LEADERS. | text | 142 | PIC1 block 6 (1 shot) | 238 | 14 | thin event |
| SOME MONSTERS ARE TOSSING A SACK OF GRAIN. | text | 148 | PIC2 block 31 (1 shot) | 239 | 17 | thin event |
| YOU BURST INTO AN ELEGANTLY PANELLED ROOM. | text | 131 | HEAD2 block 8 (portrait) | - | 4 | **not a PIC: not bound** |
| SEATED AT A TABLE IS A RAGGED OLD WOMAN. | text | 136 | HEAD2 block 25 (portrait) | - | 9 | **not a PIC: not bound** |

Other area-2 text values (128, 132, 133, 135, 139, 144, 146, 17) have no picture in the matcher: no binding.
Picture choice rule (`choose_picture`): PIC archives only; a value with several PIC pictures takes the one with
the most matched shots; the archive order is PIC1 before PIC2, so 134 and 148 take PIC2 (their identities are
PIC2 with PIC7/PIC8 or PIC5 copies of the same block).

The bindings table is `data/work/gfx-p2/run1/bindings.json` (schema `openua.pic-bindings` v1, validated by
`tools/gfx_pic_binding.parse_doc`): ten rows, text keys for the message events, encounter ids for the combat
events.

## 2. Ids (MEAS from the stock masters; `tools/gfx_pic_binding.stock_pic_ids`, read only)

- Stock ids (155) are the ids of `DISK2\PICA..PICF.TLB`. Free ids below 240: 84. By band (`pic_letter`):
  A (< 76) 48, B (< 138) 28, C (< 164) 0, D (< 193) 0, E (< 227) 0, F (else) 8 (232..239).
- Allocation order (`ID_ORDER`): 235, 236, 237, 238, 239, 232, 233, 234, then the other free ids ascending
  (fallback, flagged). Distinct pictures are keyed by pixel digest, so the same picture under two events takes one
  id. Alternatives take their own id after the bound pictures.
- Distinct pictures: 5 bound + 1 alternative = 6 files. **No shortage**: 8 free ids in band F remain for these.
- Fallback if more pictures come later: the 28 band-B and 48 band-A ids (none observed in DOS; the same rule
  applies, so each would need a DOS check).

## 3. The files (OBSERVED for 235 only; MEAS for the bytes)

`data/work/gfx-p2/run1/` (git-ignored): six DOS per-id files, each read back and checked against the PoR frame 0
(`gfx_pic_dos.verify`), with a contact sheet (PoR raw EGA | the read-back file with its own palette item):

| file | PoR source | bytes | sha256 (first 12) | role |
|---|---|---:|---|---|
| PICF1235.TLB | PIC1 block 4 | 5,872 | 2f5d79df4a37 | bound (orc); **byte-identical to the A4h file `data/work/gfx-t14q/PICF1235.TLB`** |
| PICF1236.TLB | PIC1 block 2 | 5,872 | 84e409e37864 | goblin (conflict choice) |
| PICF1237.TLB | PIC2 block 0 | 5,872 | 33c8776dfafe | kobold |
| PICF1238.TLB | PIC1 block 6 | 5,872 | ccb1c057e1f3 | hobgoblin / leaders |
| PICF1239.TLB | PIC2 block 31 | 5,872 | 871f80d0ae91 | grain |
| PICF1232.TLB | PIC1 block 4 | 5,872 | 2f5d79df4a37 | DOS alternative for goblin (same bytes as 235) |

`contact/contact-all.png` (six rows, PoR raw left, read-back right): all six rows match by eye (checked).
Palette: the file palette item is the EGA RGB rule (`gfx_pic_dos.dos_palette_item`), the same as A4h's file.
Whether the PoR screen uses this palette is the A4g/A4h question (A4g said five indices differ, A4h could
not reproduce it): **not settled here**.

## 4. What is not observed (flags)

- **Ids 236..239 and 232 are not observed in DOS.** A4h observed only the band F id 235 (`PICF1235.TLB`, root
  clean, drawn, no error) and the stock id 4. The other ids use the same name rule and band letter, so they are the
  same mechanism by ASSUME.
- **Goblin 130 is a conflict.** Block 2 (13 shots, identity 1.0) is chosen. The two block-4 shots carry the orc
  picture: probably a neighbouring orc event on screen (ASSUME, not checked). DOS-2 settles it.
- **Thin events** (fewer than 3 specific walks, `thin` in the observed JSON): the bound 137, 138, 141, 142, 148
  (and 133, 136 unbound). Their text is kept (the converter's own rule), so their pictures are as weak as their text.
- **HEAD portraits (131, 136, 147)** are a different archive (HEAD, 88x40, with BODY in the composite). Not PIC;
  not bound (P8 owns them).
- **Stock-id warnings**: none, since no allocated id is a stock id (checked in `build`).
- **Per-id file warnings** from `check_bindings` appear in the dry-run reports (the design folders written by the
  converters do not yet hold the PICF files). Expected: the DOS design variant must copy the six files in (section 5).

## 5. DOS verification list (ordered; one DOS agent at a time; only after P4/D-wave rules allow)

Each run: area-2 walls build (root combat files stock), the design `POR2B20`-family folder from
`data/work/gfx-p2/design/obs-pic/POR2B20.DSN` (or `enc-pic`) plus the PICF files of section 3 copied into the
**design** folder only. Walk from 15,4 facing W (A3 route, `docs/por-slice-route.md`).

1. **DOS-1 (re-check of A4h with the real converter output):** `enc-pic` design, PICF1235 only, root clean. Expect
   the orc at the text (slot 10, "A LARGE ORC") and at the combat (slot 18). The combat arm (byte 7 = 128) is new:
   A4h only bound messages and a stock id.
2. **DOS-2 (goblin conflict):** slot 3 with id 236 (block 2). If the screen shows the orc, the goblin is block 4;
   then bind slot 3 to 232 (block 4 file) and compare. Expected: the goblin.
3. **DOS-3 (kobold):** slot 7 and combat slot 19, id 237. Expect the kobold (PIC2 block 0).
4. **DOS-4 (hobgoblin and leaders):** slots 11 and 14, id 238 (PIC1 block 6).
5. **DOS-5 (grain):** slot 17, id 239 (PIC2 block 31).
6. **DOS-6 (negative control, last):** slot 17 with id 239 and the PICF1239 file **removed** from the design. A4h
   predicts a DISK READ ERROR (HYPOTHESIS: a non-stock id without its file fails). If it does not fail, the
   per-id rule is wrong for band F and every result above needs re-reading.
7. **DOS-7 (palette):** for each drawn picture, the colours against the PoR screen (the A4g/A4h discrepancy).

Stops: one window per step; back up SAVE, START.DAT and the design folder first (the DOS rule in PLAN P).

## 6. Code and tests

- `tools/gfx_p2_event_pictures.py` (new): the plan (`choose_picture`, `event_rows`, `allocate`, `allocation_rows`),
  the conversion with read-back and contact sheets (`convert_all`), the bindings table (`bindings_doc`), and the dry
  run (`dry_run`, `geo_byte_diff`). CLI: `python tools/gfx_p2_event_pictures.py --out data/work/gfx-p2/run1
  --design-out data/work/gfx-p2/design` (`--no-dryrun` skips the dry run). Refuses an output folder that is
  not empty.
- `tools/por_observed_events.py` (edited, default unchanged): `--pic-bindings FILE`. The message writers
  (`write_event`, `write_cell_event`) take `picture` (default 0); `convert_values` resolves the table per text;
  `run` loads and validates the table before any write; `picture_checks` reads back bytes 6/7 of every slot
  (pass for 18 events); the JSON gains `pic_bindings` only when the option is given. This is the writer that
  actually makes the area-2 text events, so P1's two converters were not enough for the real module.
  The `--pictures` option stays a label only.
- `tests/test_gfx_p2_event_pictures.py`: 14 tests (synthetic: picture choice, conflict, HEAD exclusion, id
  allocation, stock ids, bindings validity, event rows; real: free ids per band (84 / 48 / 28 / 8), the orc file
  byte-identical to A4h, the six files read back, the dry-run diff). Result: **14 passed** (after two test-helper
  fixes; the file was also edited on disk during the session, and its current content passes).
- Related suites: `tests/test_por_observed_events.py`, `tests/test_por_observed_events_a1.py`,
  `tests/test_gfx_p1_converter.py`, `tests/test_por_encounter_events.py`: **276 passed**.

Outputs (git-ignored, `data/work/gfx-p2/`): `run1/` (six PICF files, `bindings.json`, `plan.json`, `plan.md`,
`contact/`), `design/obs-nopic`, `obs-pic`, `enc-nopic`, `enc-pic` (the dry-run designs, with their JSON reports).

## 7. Not done / open

- No DOS run; no design folder with the PICF files has been run.
- Only area 2 has events. Areas 1, 3, 4, 6, 8 need their own text and encounter outputs before any picture plan
  for them exists.
- The `check_bindings` warning list repeats a line for each event that uses the same id (cosmetic; P1's function).
- The text keys are the decoded strings; a text the converter truncates would not match its key (none here:
  `strings_not_fitted` is empty for these ten).
