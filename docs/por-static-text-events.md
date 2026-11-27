Status: **inconclusive** (zero scoreable rows; pre-registered verdict C5). HYPOTHESIS H-T2, static only. `playable: false`, `tier_c: not-run`, `accepted: false`, `runtime_verified: false`.

# Pool of Radiance static text events (T12.25, hypothesis H-T2)

Tool: `tools/por_static_text_events.py`. Tests: `tests/test_por_static_text_events.py`. Output (git-ignored, under `data/work/por-static-text-events/`): `selection.json`, `selection.sha256`, `selection.md` (select); `score/score.json`, `score/score.md` (score); `design/PORSLICE.DSN/` (a copy of the design) and `design/design-events.json`, `design/design-events.md` (design).

---

## Question

[`por-ecl-cell-flow.md`](por-ecl-cell-flow.md) (T12.22, H-F) predicts which ECL table entry a plane-2 value reaches. H-T2 asks the next question, statically: when that handler prints exactly one string and does nothing else, is that string the text the game shows on the cell? The tool selects such values by a rule written in its module docstring before any scoring run (S-v1), scores the selection against the observed triples with negative controls (C-v1), and optionally writes one hypothesis message event per cell into a copy of a design (D-v1). The rules and thresholds are in `tools/por_static_text_events.py` and are not restated here; they were not changed for this note.

## Exact commands

Run from the repo root. `PATH/TO/POOLRAD` is the install folder (a folder that holds a `POOLRAD` subfolder is also accepted; or set `OPENUA_POR_INSTALL`). The install is read only.

```sh
python tools/por_static_text_events.py select --install "PATH/TO/POOLRAD" \
    --predictions data/work/por-ecl-cell-flow/predictions.json -o data/work/por-static-text-events

python tools/por_static_text_events.py score --install "PATH/TO/POOLRAD" --observed-dir data/work \
    --predictions data/work/por-ecl-cell-flow/predictions.json \
    --selection data/work/por-static-text-events/selection.json -o data/work/por-static-text-events/score

python tools/por_static_text_events.py design --install "PATH/TO/POOLRAD" --observed-dir data/work \
    --predictions data/work/por-ecl-cell-flow/predictions.json \
    --selection data/work/por-static-text-events/selection.json \
    --design data/work/por-slice/run-corrected-sets/final/PORSLICE.DSN \
    --out data/work/por-static-text-events/design
```

`select` takes no observed-text option (enforced: the parser has no such flag, and `run_select` never calls the observed-triple reader). `score` and `design` refuse a selection whose SHA-256 differs from `selection.sha256`, whose `predictions_sha256` names other predictions, or whose install hashes no longer match. `selection.json` records the install's file hashes (`install_sha256`), so the select run can be checked against a changed install. The exact command lines of the recorded run were not written to a file; the lines above are the documented ones.

## Real-run numbers

Copied from the output JSON files (not retyped). `selection.json` SHA-256 `5a24d601fb640fcc775cbd6c107971b0eb78b96e9d4d2fd614f1aa887e9bf968` (matches `selection.sha256`). Its `predictions_sha256` is `fffabf5f6234c8c3e46257c2aa3431fdf28e9e2a54baee3b4824f3e4a6fca597`.

**Select (`selection.json`, `summary`).**

| measure | value |
| --- | ---: |
| DISPATCH values examined | 370 |
| selected (one reached string, text-only, complete walk) | 16 |
| excluded: flag-write | 295 |
| excluded: no-text | 11 |
| excluded: random | 20 |
| excluded: combat | 10 |
| excluded: unverified-op | 18 |
| not dispatch: no-handler / unresolved / ambiguous | 1677 / 697 / 38 |
| Stage A agreement | 370 checked, 0 mismatch |

Selected values per block (`per_block`, selected of dispatch): ECL4/2 4 of 45, ECL4/10 2 of 45, ECL4/21 2 of 31, ECL6/25 6 of 30, ECL7/26 2 of 13; the other six blocks have 0 selected (ECL1/18 0 of 20, ECL2/20 0 of 41, ECL3/14 0 of 42, ECL6/28 0 of 9, ECL8/13 0 of 58, ECL8/27 0 of 36).

The 16 selected rows (`selected`; index is the table index, entry the handler offset, GEO the paired block):

| block | value | index | entry | paired GEO | text |
| --- | ---: | ---: | --- | --- | --- |
| ECL4/2 | 15 | 15 | 0x00B8 | GEO4/2 | THE REMAINS OF A SMOKING FIRE. |
| ECL4/2 | 19 | 19 | 0x00B8 | GEO4/2 | THIS ROOM HAS HAD BLOOD SMEARED ON THE FLOOR AND WALLS IN A RITUAL, UNHOLY MANNER. |
| ECL4/2 | 143 | 15 | 0x00B8 | GEO4/2 | THE REMAINS OF A SMOKING FIRE. |
| ECL4/2 | 147 | 19 | 0x00B8 | GEO4/2 | THIS ROOM HAS HAD BLOOD SMEARED ON THE FLOOR AND WALLS IN A RITUAL, UNHOLY MANNER. |
| ECL4/10 | 17 | 17 | 0x00E4 | GEO4/10 | THE CHAMBER IS FILLED WITH USELESS CLOTHING AND RUSTING ARMOR. |
| ECL4/10 | 145 | 17 | 0x00E4 | GEO4/10 | THE CHAMBER IS FILLED WITH USELESS CLOTHING AND RUSTING ARMOR. |
| ECL4/21 | 14 | 14 | 0x00E8 | GEO4/21 | SPECIAL STANDS IN THE NORTHWESTERN CORNER HOLD EQUIPMENT. |
| ECL4/21 | 142 | 14 | 0x00E8 | GEO4/21 | SPECIAL STANDS IN THE NORTHWESTERN CORNER HOLD EQUIPMENT. |
| ECL6/25 | 4 | 4 | 0x0C22 | GEO6/25 | LYING ON THE GROUND HERE ARE THE DISSOLVING REMAINS OF A DWARF. HE IS COVERED IN ACID. |
| ECL6/25 | 5 | 5 | 0x0C22 | GEO6/25 | THE GROUND HERE IS SOFT AND FRESHLY CHURNED. |
| ECL6/25 | 8 | 8 | 0x0C22 | GEO6/25 | LYING ON THE FLOOR IS A LARGE, SHEDDED SNAKE SKIN. |
| ECL6/25 | 132 | 4 | 0x0C22 | GEO6/25 | LYING ON THE GROUND HERE ARE THE DISSOLVING REMAINS OF A DWARF. HE IS COVERED IN ACID. |
| ECL6/25 | 133 | 5 | 0x0C22 | GEO6/25 | THE GROUND HERE IS SOFT AND FRESHLY CHURNED. |
| ECL6/25 | 136 | 8 | 0x0C22 | GEO6/25 | LYING ON THE FLOOR IS A LARGE, SHEDDED SNAKE SKIN. |
| ECL7/26 | 1 | 1 | 0x0C9D | GEO7/26 | YOU ARE AT THE EDGE OF THE GROVE. |
| ECL7/26 | 5 | 5 | 0x0C9D | GEO7/26 | AN AWFUL STENCH IS COMING FROM THE WEST. |

Descriptively: seven of the sixteen are a value v and v + 128 that share a handler (14 values in total); the other two (ECL7/26, values 1 and 5) stand alone. The 16 values reach 9 distinct (block, index) handlers.

**Score (`score/score.json`, `counts` and `verdict`).**

| measure | value |
| --- | ---: |
| verdict (C5) | inconclusive |
| selected values | 16 |
| selected values with observed text | 0 |
| held-out selected values | 16 |
| observed triples total | 32 |
| observed triples outside the selection | 32 |
| observed triples on the selection | 0 |
| scoreable | 0 |
| unscoreable | 0 |

The controls (`index_plus_1`, `index_minus_1`, `constant_text`) have 0 of 0 scoreable rows, so no control fraction is defined. The 32 observed triples all name values outside the selection, so nothing was scored.

**Design (`design/design-events.json`).** Verdict of the copy checks: `pass` (60 checks, all `pass`). Events written: 53. By area (`events_by_area`): GEO013 2, GEO014 1, GEO015 2, GEO022 6, GEO027 42. Skipped rows: 7, all `value has no cells in the paired GEO block`. Changed files in the copy: the five GEO files above; the other design files are byte-identical (checked by the copy checks). The input folder is never written.

## Verdict and what it means

Inconclusive, by the pre-registered C5 rule: zero scoreable rows (C5 needs at least five). The real run did not test H-T2. It only shows that the selection and the observed triples do not overlap: the held-out selection (16 of 16 values) has no observed text to compare with. The design events are therefore held-out only (rule D1), and no value that carries observed text was given a second text.

## Not blind

The observed triples existed before rule S was written; the module docstring says so. The selection does not read them, and no variant of S or C was run after scoring. The selection rule is still the one pre-registered; a result from a different selection would be a new rule (S-v2) and a new note.

## What is NOT claimed

- That the selected handler text is the text the game shows on any cell (static reading only, nothing observed).
- That the ECL n/id to GEO n/id pairing holds (the pairing is a hypothesis, as in the cell-flow note).
- That any cell reaches any selected handler at run time, or that any design event fires.
- Any playability, any `accepted` or `runtime_verified` status; every output carries `playable: false`.
- That the 53 design events are correct text placements. They are hypothesis message events in a copy, for a later observation to check.
- That the 16 values are a sample from which a hit rate can be read.
- No emulator, Hatari, or DOSBox run was made for this note, and the retail install was not touched by this task.

## Tests

`tests/test_por_static_text_events.py` builds synthetic ECL blocks in memory (PRINT, COMBAT, IF_EQ, GOTO and the other opcodes named by the S3 categories). The install reads are monkeypatched and the output folder is redirected into `tmp_path`, so select, score and design run end to end without retail data and without writing under `data/`. The tests cover the walk and each exclusion reason, the select-has-no-observed-source enforcement, the sha checks and refusals, the score verdict thresholds and controls, the design copy (input never written, unchanged files identical, observed values skipped), and the CLI exit codes. The real-run tests read the recorded outputs above and skip when those files are absent. The one test that re-runs `select` against a real install needs `OPENUA_POR_INSTALL` and skips otherwise; it was not run for this note.

## Reproduce

```sh
python -m pytest tests/test_por_static_text_events.py -q -p no:cacheprovider
```

## Files

- `tools/por_static_text_events.py`: the tool (unchanged for this note).
- `tests/test_por_static_text_events.py`: the tests.
- `data/work/por-static-text-events/`: the recorded outputs (git-ignored).
- [`por-ecl-cell-flow.md`](por-ecl-cell-flow.md): the Stage A prediction this tool reads.
- [`por-ecl-cell-dispatch.md`](por-ecl-cell-dispatch.md): the observed triples and the earlier inconclusive test (H-T).

## Found and not fixed

Nothing found in the tool. Read against its own docstring, the walk, the selection, the scoring and the design checks agree with each other, and the refusal paths are the ones the docstring names. No change was made to the tool.
