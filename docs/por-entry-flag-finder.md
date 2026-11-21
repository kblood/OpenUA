# Entry-flag finder (T3.20)

Status: HYPOTHESIS, observation-only. `playable: false`. Offline search of existing RAM dumps; no emulator was launched and no run folder was written.

Tool: `tools/por_entry_flag_finder.py` (tests: `tests/test_por_entry_flag_finder.py`). Output (git-ignored): `data/work/por-entry-flag-finder/entry-flag-finder.{json,md}`; the `--ok-only` sensitivity run is `data/work/por-entry-flag-finder-okonly/`.

Question (T3.20 in `por-conversion-plan.md`): which guest RAM byte holds an "area entry already fired" state? With the patched ECL1/18 save, the first step after a fresh entry fires the ENTRY event (plaza text, byte 0x1B4B1 = 0x80). In the reload-each-cell run every cell is a fresh entry; in the no-reload runs only the first step is.

## Data and rule

| Run | Role | Records | Cells with both dumps | Failed cells used |
| --- | --- | --- | --- | --- |
| `ev-geo1-18` | reload-each-cell (every cell a fresh entry) | 30 | 30 | cell 10 (`undecodable-after`) |
| `ev-t316` | no-reload | 8 | 6 (cells 1-6) | cell 6 (`abnormal-stuck`) |
| `ev-t318` | no-reload | 11 | 3 (cells 1-3) | cell 3 (`abnormal-stuck`) |

Only the `-before` and `-after` dumps are read (not `-after-keys`). The first cell of each no-reload run is the entry step. A byte a of a 1 MiB dump is a candidate when, with `old` = cell 1 before[a] and `new` = cell 1 after[a]:

- **E (entry changed):** old != new, in each no-reload run.
- **S (stays set):** every later cell of that run has before[a] == new and after[a] == new.
- **A (runs agree):** old and new are the same in every no-reload run.
- **R (reload pattern):** in the reload run every cell has before[a] == old and after[a] == new.

Excluded from candidates: the position bytes 0x1B4AD..0x1B4AF (poked by the probe), the GEO buffer 0x3DA10..0x3DE0F (poked by the probe), and the event byte 0x1B4B1 (reported separately). 1,047,548 addresses are tested.

## Results

| Condition | Addresses passing |
| --- | --- |
| E, ev-t316 | 1,034 |
| E, ev-t318 | 1,043 |
| S, ev-t316 (5 later cells) | 1,016,178 |
| S, ev-t318 (2 later cells) | 985,393 |
| A | 1,046,306 |
| R | 1,044,580 |
| E and S and A (no-reload) | 288 |
| **E and S and A and R (all)** | **279** |

**279 candidates pass all four conditions.** Every one satisfies each condition in both no-reload runs and in every reload cell; none is within 16 bytes of an anchor (see below). Full list with old/new values, DGROUP offsets and labels: the `.md` and `.json` under `data/work/por-entry-flag-finder/`.

Sensitivity: keeping only status-ok cells in the no-reload runs (`--ok-only`, which drops the failed cells 6 and 3 and leaves 4 and 1 later cells) gives **428** candidates. The count depends on how many later cells a run has, because S is weaker with fewer cells. The 279 figure is the default (any cell with both dumps).

### Event byte 0x1B4B1 (not a candidate)

Cell 1 before is **0x80** in both no-reload runs, and cell 1 after is also 0x80. So in these dumps the byte does **not** change at the entry step: E fails for it. R and A hold, because every reload cell also reads 0x80 before and after. The earlier reading that the entry "sets" 0x1B4B1 to 0x80 is therefore not visible as a transition here. The byte is 0x80 already in the patched save state. Cell 2 before in `ev-t316` reads 0x01 (not 0x80), so the byte is rewritten between cell 1 after and cell 2 before; that rewrite is not analysed. The byte is not a stable "done" flag in these dumps.

### Chance control

Per no-reload run, a random non-entry cell is made the entry step (the true entry cell becomes a later cell), 20 shuffles, seed 1. Passes per shuffle: 0 in all 20 for the full rule; the no-reload-only rule (E, S, A) gives 0 in 19 shuffles and 3 in one. Chance rate 0; the one-sided 95 % upper bound per address (rule of three) is 1.4e-7.

This control is weak. A random entry cell cannot reproduce the text strings a real entry writes (see below), so a zero chance rate does not show that the candidates are flags. The first version of the control permuted the whole cell order and reproduced the true result by chance (the true entry cell came first in both runs); it was fixed before these numbers were taken.

### What the 279 candidates look like

Labels are hypotheses from shape and value, not identifications:

- **buffer-like: 219.** Most sit in contiguous runs of 4 or more candidates. Many runs spell text. The largest read `DISGUISE PARTY AS MONSTERS.` (0x01BBC8..0x01BBE3, 28 bytes), `SNEAK, REMAINING UNSEEN` (0x01BCC8..0x01BCDF), and `STRIDE BOLDLY FORWARD!` (0x0209CF..0x0209E8, 0x020A9A..0x020AC9 and 0x020AE2..0x020AF8). 159 of the 279 candidates take a printable ASCII value as `new`. In 17 candidates the old value is printable and the new value is 0x00 (text cleared at entry). These are text buffers the entry event writes. They pass because the entry text stays in them.
- **mixed: 46.** Short runs (2 or 3 bytes) with non-printable values; no claim is made.
- **flag-like: 14.** Isolated bytes (run of 1), inside DGROUP, with a 0x00/0x01 new value or a single bit set. These are the only shape the tool labels as flag-like. The ones closest to the event byte:

| Address | DGROUP offset | Old | New | Distance from 0x1B4B1 |
| --- | --- | --- | --- | --- |
| 0x01B529 | 0x6B29 | 0x01 | 0x00 | 120 |
| 0x01CEE8 | 0x84E8 | 0x00 | 0x01 | 6711 |
| 0x0209AB | 0xBFAB | 0x3A | 0x01 | 21754 |

The other 11 flag-like candidates are at DGROUP offsets 0xC15C..0xC515; their old values are 0x09..0x72 (eight of the eleven printable ASCII) and their new value is 0x00. They are more likely text than flags.

- **Location:** 277 candidates lie in DGROUP (offsets 0x0000..0xFFFF). Two (0x000420, 0x000421) lie below DGROUP, in low memory, and are labelled buffer-like.
- **Near known variables:** none is within 16 bytes of the event byte (0x1B4B1, DGROUP 0x6AB1), the far pointer to the GEO buffer (0x1B45C..0x1B45F, DGROUP 0x6A5C), the position window, or the GEO buffer. The nearest is 0x01B529, 120 bytes from the event byte.

## Limits

- **Few cells.** The no-reload runs have 6 and 3 cells with dumps (5 and 2 later cells). S is weak with so few later cells, which is why the count moves from 279 to 428 under `--ok-only`.
- **Entry text dominates.** The entry event changes many unrelated bytes (text and screen buffers). The rule cannot tell a flag from a text buffer that stays set, and the labels above are shape descriptions only.
- **Event byte not a transition.** 0x1B4B1 already reads 0x80 before the entry step, so the entry marker the T3.16 reading relies on does not show as a change here.
- **One area, one save.** All runs use ECL1/18 with the same patched save, so a byte that depends on the save state would look the same in every run.
- **Failed cells.** Cell 10 of the reload run and cells 6 and 3 of the no-reload runs have a stuck or undecodable after-screen; their dumps are used as recorded.
- **No candidate is claimed as a game variable.** A candidate needs a live test before any meaning is given.

## What a live test would need

A live test would pre-set a candidate in a fresh patched save and check whether the first step still fires the ENTRY event (plaza text). The current tools cannot do that for any of the 279 addresses:

- `tools/por_event_probe.py` allows `--extra-poke ADDR:VAL` only for `EXTRA_POKE_RANGES = ((0x1B4B1, 1), (0x3DA10, 1024))`, and `tools/por_gamelink.py` allows the matching `POKE_WINDOWS`. A flag candidate such as 0x01B529 lies outside both. The allow-list would need a new one-byte entry (for example `(0x1B529, 1)`) in both files, with the change shown and approved first. The probe applies extra pokes after the baseline dump and before `up`, which is the timing a pre-entry flag needs.
- The test would compare the first-step event text with and without the poke, at the same save and cell (for example 0x01B529 set to the candidate's `new` value versus its `old` value). A change in the first-step text would be evidence for the byte; no change would rule it out for that value only.
- The live run needs the user's approval, and the emulator must be started by the run, not by this tool. No live run was made for T3.20.

## Files

- `tools/por_entry_flag_finder.py` (new): the finder, with `--root`, `--reload-run`, `--noreload-run`, `--out`, `--shuffles`, `--seed`, `--ok-only`.
- `tests/test_por_entry_flag_finder.py` (new): synthetic fixtures with planted flags and decoys (each decoy fails one condition), a full-size exclusion test, a control test, refusals, determinism and a real-data test that skips without the data folders.
- `docs/por-tools-overview.md`, `docs/por-notes-index.md`, `tests/test_por_tools_overview.py`: a row or link added for this tool.

playable: false.
