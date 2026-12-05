# G-ART round Q, wave 2, T-Q7: portrait id 25 on PoR text 136 (static; Q-D1 outline)

Status: STATIC ONLY. No DOS run, no window start or stop (stops used: 0). Results under
`data/work/gfx-q2/t-q7/`. playable: false. Labels: OBSERVED = seen on a screenshot or read from a file by
this task; MEAS = computed by the tool below from files; ASSUME = taken without proof; HYPOTHESIS = not settled.

Plan: `docs/gfx-plan-q2.md` section 2 (T-Q7) and section 4 (Q-D1). Inputs read: `docs/gfx-d5d-title-portrait-dos.md`
(section 2.1, id 25), `docs/gfx-d5e-portrait-cause.md` (sections 2 and 7), `docs/geo-format.md` (cell special byte).

## 1. Tools and tests

| file | status |
|---|---|
| `tools/gfx_q7_portrait25.py` | NEW. Finds text 136, stages the TEST-ONLY variant, reads it back. Imports `tools/gfx_portrait_check.py`, `tools/gfx_portrait_compose.py`, `tools/gfx_event_picture.py` unchanged. |
| `tests/test_gfx_q7_portrait25.py` | NEW. 13 tests: 9 synthetic (lookup and guards), 4 real-data (install + D5e backup present). Result: 13 passed (one pytest run, both env vars set). |
| `tools/gfx_portrait_check.py`, `tools/gfx_portrait_compose.py` | used, not edited. |

Input design: the D5e backup `data/work/frua-dos-backup-D5e/PORSLICE.DSN` (walls build, GEO010 sha 63ef63de, MEAS).
The live work copy `data/work/frua-dos` is not read or written. The new tool refuses any design path under
`frua-dos` that is not a `frua-dos-backup*` folder (tested).

## 2. Text 136: the three-way check (MEAS unless marked)

| check | result |
|---|---|
| (a) special byte N selects ENCR event N-1 | `docs/geo-format.md` (cell special = event index + 1), same rule as D5e section 2 |
| (b) hook cell | exactly one cell with special byte 9 in GEO010: **col 5, row 3** (`hooks_by_event`) -> **0-based event 8** |
| (c) message event shows the woman text | event 8: type 2 (message), lines `[9]`; STRG 1-based 9 = "SEATED AT A TABLE IS A RAGGED OLD WOMAN. SHE GREETS YOU. 'WELCOME. FOR THE PRICE OF A FEW COPPERS, I WILL TELL YOUR FORTUNE.' (WHAT DO YOU DO?)" |
| only one event shows STRG 9 | MEAS: the tool refuses otherwise; one event found |
| PoR text 136 = STRG 9 | ASSUME: matched by content, and by `docs/gfx-d5d-title-portrait-dos.md` section 2.1 ("the cloaked woman of text 136"). The FRUA STRG is not indexed by PoR text number (the offset from PoR text to STRG index differs across the messages: 131->4, 136->9, 141->13, 142->14), so the match is by content, not arithmetic. |

Result: text 136 IS in the area-2 slice. It is event **0-based 8** on hook cell **(col 5, row 3)**. The plan's
"text 136 may be outside the slice" risk does not apply (MEAS).

## 3. The variant (TEST-ONLY, not for shipping)

Built by `gfx_portrait_check.build_start_variant` (the start-variant rule of that tool, unchanged):

- event 8: byte 6 = 234 (PICF1234), byte 7 = 128 (PIC arm) (MEAS, `bind.json`: `old` 0 -> `new` 234).
- entry point 0 moved from (row 15, col 4, facing 6) to **(row 3, col 5, facing 6)**, the hook cell. Facing 6 is the
  stock facing (ASSUME that it is valid for this cell; the D5e start cell used 6 and fired its text, OBSERVED
  `data\work\frua-dos-shots\D5e\V2-03-begin.png`).
- Byte diff against the backup (MEAS): offsets 38, 39 (entry 0 row, col) and 3952, 3953 (event 8 bytes 6, 7). Nothing else.
- Picture: `PICF1234.TLB`, 3,690 bytes, sha256 `ebf1a8c5...c2bb73` (MEAS). It is the composite of HEAD2 block 25 over
  BODY1 block 25 (the only HEAD set and the only BODY set with id 25, MEAS). Pairing by eye: ASSUME (D5d).

Paths: `data/work/gfx-q2/t-q7/variant/PORSLICE.DSN/GEO010.DAT` (sha256 `60c40b2a...5b90a4`),
`data/work/gfx-q2/t-q7/variant/PORSLICE.DSN/PICF1234.TLB`, `data/work/gfx-q2/t-q7/variant/bind.json`.

## 4. Read-back (MEAS, all 12 checks true)

Read-back report: `data/work/gfx-q2/t-q7/t-q7-readback.json` (also the stdout copy `run1-stdout.txt`).

| check | result |
|---|---|
| event 8 type is message | true |
| event 8 byte 6 = 234 | true |
| event 8 byte 7 = 128 (PIC arm) | true |
| event 8 message lines unchanged | true |
| entry 0 is a hook cell of event 8 | true (3,5 -> (col 5, row 3)) |
| entry 0 facing = 6 | true |
| cell special at entry = 9 | true |
| `PICF1234.TLB` present, two items (palette, picture) | true |
| picture 88x88 | true |
| picture decodes (independent DOS decoder) to the PoR source pixels of HEAD2 25 over BODY1 25 | true |
| palette item equals the build's palette item | true (self-consistency; palette NOT compared with PoR's own, see section 6) |

Negative control (pytest): the same check with event 7 fails on `event_lines_unchanged` (MEAS).

## 5. Q-D1 portrait check: outline for the DOS run (NOT run here)

Gate (plan section 4): T-Q6 and T-Q7 static accepted; Q-D4 restore checked. This task only prepares the variant.
The Q-D1 run is one shared run with T-Q6. Its T-Q7 share is **one window stop** (woman variant), plus the shared restore.

1. Orchestrator: back up the work copy first (`data\work\frua-dos-backup-Q7`: SAVE, START.DAT, the design folder,
   every root file the run changes). Tell the user before any window stop.
2. Stage the variant files into the work copy's `PORSLICE.DSN` only (GEO010.DAT and PICF1234.TLB). Do not touch
   other design files. Check the sha of GEO010 against section 3 before the start.
3. `tools/por_frua_dos.py start --visible` (no `-I`). Check the screen before any key. Keys T E S T ENTER only at UA's
   own prompt (never at the main menu: T15.19).
4. Start the walk on the hook (entry 3,5 facing 6, as in the D5e V2 method). Screenshot before the step, after the
   step (text 136 shown), and after the portrait appears. Save under `data\work\frua-dos-shots\Q7\`; never delete.
5. Judge: the text appears (OBSERVED, screenshot path needed); the portrait is drawn in the portrait area (OBSERVED);
   colours by eye only (no PoR capture of this screen exists, so no measured palette claim).
6. Restore (shared with T-Q6): `cmp` every changed file against the backup; hashes from plan section 4
   (`DISK2\8X8DC.TLB` 38504021, `BACK` e3b8, `DUNGCOM` d3b1eaa7, `CPIC` 425db34d, `WILDCOM` 2845d29a,
   `PORSLICE.DSN\GEO010.DAT` 63ef63de, `START.DAT` e2c1edc5); no `PICF1*` left in PORSLICE; the window runs the
   area-2 walls build, PID named in the report.
7. Pass criterion: portrait drawn on text 136 with the hook start. Fail: text shown without a picture (then the
   record of the picture byte is re-read from the DOS copy, not guessed).

## 6. Not established

- The palette: the composite's palette item is the build's own; it is not compared with PoR's own palette for
  this screen (ASSUME, same as D5e: "palette judged by eye only").
- Whether a walk (not the test-only entry move) reaches hook (5,3): not tested. The test-only start is the method
  D5e used for text 131; its entry-cell firing is OBSERVED there (V2), but the woman's cell has not been walked.
- Picture id 234 is assumed free in the design (design-local art resolves first, ADR-0011; no stock PICF1234 check
  made here, ASSUME from `docs/por-conversion-plan.md` (free ids 232-239)).
- The PoR-to-STRG text match (section 2, row 5) is by content (ASSUME).

## 7. Stops and state

Stops used: 0. DOS runs: none. Windows started or stopped: none. Restore: nothing to restore (no DOS file changed; the
live work copy was not read or written). Git: nothing committed. No edits to `docs/por-conversion-plan.md`,
`docs/por-notes-index.md`, `docs/por-tools-overview.md`, `docs/por-evidence-status.md`, and no existing tool or test
was edited.
