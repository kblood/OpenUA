# M4 vertical slice build (T12.10; New Phlan stage T12.18)

**Status: M4 slice assembled as one design, structural checks only. `playable: false`. `tier_c: not-run`. Runtime view: NOT RUN.** The M4 gate in `docs/por-conversion-plan.md` (an OpenUA screenshot against the original at the same cell and facing) is **not met**. Nothing here loads the design in OpenUA, the 68k engine or an emulator.

Tool: `tools/por_slice_build.py`. Tests: `tests/test_por_slice_build.py`.

> **T12.21 corrected the design.** The section "T12.21: the corrected design" below is the current one. The sections that describe `run-newphlan` (the first design: value 128 hooked on 16 cells, the orc fight on (11, 0) only, no slums text on the return) are kept as a record. Where they disagree with the T12.21 section, the T12.21 section wins.

## T12.21: the corrected design (current)

The continuous walk on the original (docs/por-route-live.md, T12.16) changed three things. The slice now follows it, and each change is switchable only where the existing byte-identity tests need it (none does: the standalone tools' defaults are unchanged).

1. **Value 128 is not a per-cell message.** Six arrivals on four value-128 cells showed nothing on the walk. The slums text appeared on re-entering the area through the gateway. The slice writes **no per-cell hook for value 128** (`por_slice_build.SLICE_AREA_ENTRY_VALUES = (128,)`, passed to `por_game_module.generate(area_entry_values=...)`). The value gets no event; its 16 cells are listed as not hooked, with the reason `area-entry-text`. The slums text is put **on arrival through the west return** (passage 0 on area 11, the same arrival-text mechanism as the gateway text). Label: *observed on re-entry; area-entry reading is a hypothesis; a one-time or flag-gated per-cell message is not excluded*.
2. **The orc fight is on every value-129 cell.** The combat event (carrying the value-129 text, "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.") is hooked on all six value-129 cells of area 10: (13, 1), (11, 0), (12, 0), (13, 0), (11, 1), (12, 1). The walk entered (13, 1) first and the combat screen opened there. Only (13, 1) was walked; the other five are a **hypothesis**. The count stays 4 (observed lower bound). The kobold fight at (7, 0) is unchanged. The once-only bit is left off (its meaning is not evidenced), so repeated fights are a stated limit. Manifest: `tools/por_encounter_events.py` `SLICE_MANIFEST` (the `also_por_cells` key).
3. **Loss report.** Added: "random encounters observed on plane-2 value 0 cells (goblins, kobolds); not converted; trigger, odds and monster lists not established".

### Arrival texts (both passages)

| passage | area (source) | landing | arrival text (id, table of the source area) | label |
|---|---:|---|---|---|
| east gateway (passage 19) | 10 | area 11 (col 4, row 0) | the gateway line, id 18 in area 10's table | observed-only / hypothesis |
| west return (passage 0) | 11 | area 10 (col 4, row 15), PoR (15, 4) | the slums line `YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN.`, id 5 in area 11's table | observed-only / hypothesis; observed on re-entry |

The slums text is the transition manifest's `observed_text` for the west passage (the first sentence of the 128 text). The arrival-text writer is the same `add_arrival_text`, applied to the passage's own source area. `--no-gateway` leaves both out.

### Checks added (final bytes, read back)

- `area-entry-unhooked`: the 16 value-128 cells carry no hook in the final bytes (module: `obs-area-entry-unhooked`). Pass.
- `arrival-text-return-readback`: passage 0 on area 11 reads arrival id 5 = the slums text. Pass.
- `arrival-text-only-gateway` now allows the two arrival passages. `final-equals-previous-stage-except-gateway` now expects area 10 and area 11 to differ (the two arrival texts).
- `newphlan-keeps-transition-events` ignores the two bytes of the west return's arrival word (the one pair this slice writes into a transition-stage passage).
- `encounter-combat-readback` and `hooks-exact` read every cell of an encounter (six for the orc).

### Real runs (2026-11-25, this machine)

Both pairs are byte-identical on the final design (`final/PORSLICE.DSN`), the reports and the sidecar. The stage JSON files differ only in the absolute folder name of the run (a path written into the encounter and transition stage JSON, see "Found, not fixed"); after normalising the run folder name they are equal.

| run | command | final checks | module checks (pass / not-claimed / fail) | verdict |
|---|---|---|---|---|
| `data/work/por-slice/run-corrected` (+ `run-corrected-repeat`) | `python tools/por_slice_build.py --install "G:/Games/Pool of Radiance" --frua-install "G:/Games/Unlimited Adventures" --out data/work/por-slice/run-corrected` | 121 pass, 0 fail | 297: 269 / 28 / 0 | pass |
| `data/work/por-slice/run-corrected-sets` (+ `run-corrected-sets-repeat`) | the same, with `--wall-manifests data/work/por-wallset-match-sets/manifests` | 121 pass, 0 fail | 297: 269 / 28 / 0 | pass |

Gate: geometry pass, wall art pass, text pass, encounter pass, transition pass, GAME001 start pass, runtime view not-run. Stages: module pass (29 areas), encounters pass (2 combat events, 6 + 1 cells), transitions pass (2 passages), New Phlan pass (4 message events). The 28 not-claimed module checks are the per-area start checks of the 28 non-start areas (no entry claimed).

The area-10 observed record of the corrected module: 17 events (value 128 has none), 125 cells hooked, 33 not hooked (16 area-entry, 17 as before). The default observed run (no option) is unchanged: 18 events, 141 hooked.

Tests (T12.21): `tests/test_por_slice_build.py` gives 33 passed, 1 skipped without the retail variables, and 34 passed with `OPENUA_POR_INSTALL` set. The new ones: the return record, one combat event on all six orc cells, the area-entry hook caught in the final bytes (and absent without the option), and the arrival texts on both passages.

### Run the corrected build

```
python tools/por_slice_build.py --install "G:/Games/Pool of Radiance" --frua-install "G:/Games/Unlimited Adventures" --out data/work/por-slice/run-corrected
python tools/por_slice_build.py --install "G:/Games/Pool of Radiance" --frua-install "G:/Games/Unlimited Adventures" --wall-manifests data/work/por-wallset-match-sets/manifests --out data/work/por-slice/run-corrected-sets
```

### What is still not established (T12.21)

- That value 128 is the area-entry text (one walk, one entry; a one-time or flag-gated per-cell message is not excluded).
- That the orc fight starts on the five value-129 cells other than (13, 1), that it repeats, or that the random encounters are as recorded (not converted).
- That the arrival texts show in the engine (code reading only; not run).
- Everything in the M4 gate's "runtime view": not run. `playable: false`.

### Found, not fixed (T12.21)

- The transition stage's own report (`docs/por-transition-events.md`, and the transition tool's `LOSS_GENERAL`) still says the arrival texts are not written and that the slums text sits on (15, 0..3). This slice's combined loss report replaces those lines; the stage's own report is not edited (outside this task's files).
- The New Phlan stage lists value 128 as "not observed, not converted" (21 cells); the combined report keeps that line, which is the New Phlan tool's own list.
- The encounter and transition stage JSON files record absolute folder paths (`design.folder`, `written.folder`); repeat runs in another folder differ only there.
- `docs/por-conversion-plan.md` changed on disk since the encounter evidence was last hashed, so the encounter JSON's evidence sha256 for it differs from the earlier run2 (a shared file; not edited here).

## Earlier design (T12.10 and T12.18), kept as a record


## What the command does

It assembles the M4 vertical slice (one area in its neighbourhood: geometry, wall art, observed text, one encounter and one transition, plus the GAME001 start) into one FRUA design folder. Each step is the existing tool's own function, imported, not copied:

| step | tool (function) | output stage |
|---|---|---|
| 1. whole-game module, with observed-text events and wall manifests | `por_game_module.generate` | `OUT/module/PORGAME.DSN` |
| 2. the two observed combat events, area 10 (GEO010.DAT), built-in manifest | `por_encounter_events.run` | `OUT/encounters/PORGAME.DSN` |
| 3. the east and west gateway passages, areas 10 and 11, built-in manifest | `por_transition_events.run` | `OUT/transitions/PORGAME.DSN` |
| 4. the New Phlan message events on area 11 (optional, see below) | `por_newphlan_events.run` | `OUT/newphlan/PORGAME.DSN` |
| 5. arrival text of the east passage (optional, see below) | this tool | added in memory |
| 6. the final design | this tool | `OUT/final/PORSLICE.DSN` |

The final folder is written, read back from disk, and verified on those final bytes. A failed check removes `OUT/final/` and exits 1. A refusal from any tool exits 2. Stage folders are kept for diagnosis, and no final folder is left behind on failure.

Verified on the final bytes (`verify_final`, 119 checks in the recorded run):

- every layer is present: the wall nibbles as the manifest maps them (29,696 wall sides), the observed message events and their string references, both combat events (groups, intro text, hook), both passages (destination, landing, facing gate, no prompt, not once-only), the four New Phlan message events (type, text id, string, hooks), the start read back as area 10 entry 0 = (row 15, col 4) facing 6, and the GAME001 start (area 10, entry 1);
- the transition stage's passages and their hooks on area 11 read back unchanged after the New Phlan stage (`newphlan-keeps-transition-events`);
- every other byte equals the stage before it: the untouched areas are byte-identical to the module stage, and in areas 10 and 11 the header, the walls, zone and flag bits are unchanged. Hook bytes change only at the encounter cells, the passage source cells and the New Phlan cells. Event slots change only where a tool filled an empty slot. String slots change only where a tool added a string. A message hook is replaced only where a manifest says `replaces_message_hook`;
- the New Phlan stage differs from the transition stage only in `GEO011.DAT` (`newphlan-stage-changes-area-11-only`);
- the final folder differs from the New Phlan stage (or the transition stage with `--no-newphlan`) only in `GEO010.DAT` (the arrival text): `final-equals-previous-stage-except-gateway`;
- the loader-equivalent checks of `tools/por_dsn_load_smoke.py` pass on the final folder.

## Exact command

```
python tools/por_slice_build.py --install "G:/Games/Pool of Radiance" --frua-install "G:/Games/Unlimited Adventures" --out data/work/por-slice/run-newphlan
```

- `--install` is the Pool of Radiance folder (read only). `--frua-install` is the FRUA install, read only, and is used only to check the monster names against `DISK2/MONST.GLB`; without it the names are `not-claimed`.
- `--out` must be a new or empty folder inside a folder named `data`.
- `--newphlan-runs` is the transition live runs folder holding `records.json` for the New Phlan events. Default `data/work/por-transition-live`. **It must exist** unless `--no-newphlan` is given: a missing folder, or one without usable `records.json`, is refused (exit 2) before any stage is written.
- `--no-newphlan` leaves the New Phlan events out (area 11 is then the transition stage's bytes, and the run needs no runs folder).
- `--no-gateway` leaves the arrival text out.
- `--wall-manifests` defaults to `data/work/por-wallset-match/manifests`.

## Result of the recorded runs

Real data, read only from the installs.

- `data/work/por-slice/run-newphlan`: verdict **pass** (structural); exit 0; about 9 seconds. Stages: module pass (29 areas), encounters pass (2 combat events), transitions pass (2 passages), **newphlan pass (4 message events)**. Final: `final/PORSLICE.DSN`, 30 files (GAME001.DAT and GEO005..GEO033.DAT), flat 8.3; final checks **119 pass, 0 fail**.
- `data/work/por-slice/run-newphlan-repeat` (same command): all 30 final files, `slice-build.json`, `slice-report.md`, `slice-loss-report.md` and `newphlan/newphlan-events.json` are **byte-identical** to `run-newphlan`.
- `data/work/por-slice/run-nonewphlan` (same command with `--no-newphlan`): GEO010.DAT is **byte-identical** to `run-newphlan`'s; GEO011.DAT is the only final file that differs. This is the proof that the New Phlan stage does not touch area 10.
- The earlier `data/work/por-slice/run1` and `run2` (before the New Phlan stage) hold 116 final checks; they are kept as they were.

## M4 gate

| gate | status | label | evidence |
|---|---|---|---|
| geometry | pass | structural (playable: false) | GEO round-trip and in-memory build for areas 10 and 11; HDR, walls, zone and flag bits equal the module stage; the other 27 areas byte-identical |
| wall art | pass | automatic suggestion, not visually verified (hypothesis) | area 10 uses `area-2.json` (GEO2 block 20). 29,696 wall sides: low nibble = manifest mapping of the source slot, high nibble = no-manifest run. `area-5` and `area-7` manifests are absent, so GEO5 and GEO7 keep the identity mapping |
| text | pass | observed-only / hypothesis | observed message events of GEO2/20 (area 10) and GEO1/18 (area 5): every string reference exists and holds its text; bytes kept; hooks kept except the two declared replacements (see below). New Phlan events on area 11 (GEO3/0): each reads back as a message with its own string on its cells; the transition stage's area-11 passages keep their bytes and hooks |
| encounter | pass | hypothesis (counts: observed-lower-bound) | two combat events on area 10: ORC x4 at FRUA (col 0, row 11), KOBOLD x12 at (col 0, row 7). Groups, text id and hook read back. Monster names resolve from MONST.GLB (ORC id 3, KOBOLD id 1) |
| transition | pass | observed transition; FRUA mapping hypothesis | east passage area 10 (col 4, row 15) to area 11 landing (col 4, row 0), facing E; west passage area 11 (col 4, row 0) to area 10 landing (col 4, row 15), facing W; facing gate (mask 0x02 / 0x08); approach edges open; no transfer fires on arrival (3 arrivals, both landings and the start) |
| GAME001 start | pass | read back from the bytes; not a runtime start | GAME001 reads start area 10, entry 1; GEO010 entry 0 reads (row 15, col 4, facing 6), i.e. PoR (x 15, y 4) facing W |
| runtime view | **not-run** | NOT RUN (playable: false; tier_c: not-run) | no OpenUA load, no screenshot, no side-by-side comparison with the original |

The gate status is **pass for every row that this tool can check, and the M4 gate is not met** because the runtime view is not run.

## Interplay of the layers

- **Encounters replace two observed hooks, as declared.** The orc and kobold intro messages are observed message events 2 and 7 of area 10. Their cells (FRUA (col 0, row 11) and (col 0, row 7)) are hooked by the combat events now. The encounter tool refuses unless the hooked message is the intro text, and both are. Those two observed messages keep their bytes and still fire on their other cells. This is the `replaces_message_hook: true` the manifest asks for, not an accident.
- **Passages do not touch observed hooks.** The east source is the start cell (PoR (15, 4)). The module refuses an observed event on the start cell, and the transition tool refuses a non-message hook on a source, so the passage cannot silently overwrite text.
- **Event slots:** the 18 observed events of area 10 occupy slots 0 to 17; the combat events take the next free slots (18 and 19); the east passage takes slot 20. On area 11 the west passage is slot 0, and the four New Phlan message events take slots 1 to 4.
- **New Phlan does not reserve or overwrite a hook.** Its tool reserves every hooked cell of the transition design, so the west passage's source cell (PoR (0,4), the landing of the east passage) keeps its passage hook. The New Phlan cells are cells that had no hook.

## New Phlan events (area 11; T12.18, observed-only / hypothesis)

The stage is `tools/por_newphlan_events.run` on the transition stage's design, unchanged. Its own report (`OUT/newphlan/newphlan-events.json`, `newphlan-events.md`) holds the matched texts and the per-value evidence; the texts are game text and are not copied into this document.

| event (area 11 slot) | value | text id | hooked FRUA cells (col, row) | RAM status |
|---|---|---|---|---|
| 1 | 26 | 1 | (3,4), (4,3), (4,5) | full |
| 2 | 135 | 2 | (1,1), (1,3), (3,1) | fragment (its question full; its first sentence 19 of 42 characters) |
| 3 | 155 | 3 | (4,4) | full |
| 4 | 156 | 4 | (5,4) | full |

- Value 25 (the gateway text) has one GEO3/0 cell, PoR (0,4), which is the passage landing. It keeps its passage hook, so the value-25 text gets no event. The gateway text is therefore not placed by this stage; the **arrival text** of the east passage (step 5) carries the same gateway line, on area 10.
- The FRUA cells of value 26, 135 and 155/156 are the walked cells of each value; the other cells of a value (for example (1,1) and (3,1) of value 135 that were not walked) carry the same text **by hypothesis**: the value is assumed to select the text.
- Every label is `observed-only` and `hypothesis`. Nothing here shows that the engine fires these events, or that a plane-2 value selects a text in the original engine.

## Arrival text (optional layer)

The observed gateway step showed the gateway line on the GEO3/0 landing (`docs/por-transition-live.md`). The field that would show it is the passage's arrival word, `ev[10..11]`. The code reading:

- `src/engine/boot.c` 51608 and 57cc: `*(short *)(ev + 10)` is nonzero when the passage has an arrival text. It is read before the level load and passed through `jt1180` (boot.c 31273), which swaps the big-endian short back to a little-endian value. `jt232` then reads the text from the string table handle at `g_a5_-13034`, which is the loaded area's string table (boot.c 1011, 1344).
- `boot.c` 51720 (`if (ev10nz)`): the text is shown after landing.
- `tools/geo.py` `strg_write`: event text ids are 1-based (`jt232` reads index num-1). `geo.py` `set_passage` writes 0 there, so the transition stage never wrote it.

The tool writes the observed text into area 10's string table (slot 18, id 19) and sets passage 20's `ev[10..11]` to 19. The read-back checks pass. **Labelled observed-only / hypothesis: the code reading is established; whether the text shows in the running engine is not run.** The slums text (the west passage) is not written: that passage has no arrival id. Area 10 is not touched by the New Phlan stage, so `GEO010.DAT` is the same with and without it.

`--no-gateway` leaves `ev[10..11]` at 0 and the table unchanged.

## Combined loss report

`data/work/por-slice/run-newphlan/slice-loss-report.md` concatenates the module loss report, the encounter, transition and New Phlan loss lines, and the arrival text section. Two transition loss lines are replaced there, and only there, because this slice now writes the gateway text: "Observed text not reproduced (gateway)" and the general "Arrival text ... NOT written". The transition stage's own report is not edited. The main losses:

- Trigger geometry (a passage fires on entry to the hooked cell, facing the step direction), the facing gate's behaviour on other facings, and whether a step off the map is refused, are not observed.
- The encounter counts are observed lower bounds (sprite counts). Group sizes, positions, stats and treasure are not converted. The kobold fight's differently coloured sprite is not counted.
- Wall art: option A (map to existing FRUA art, provenance-labelled). No art is emitted. The manifests are automatic suggestions, and the GEO5 and GEO7 blocks have no manifest.
- New Phlan: value 25 (the gateway text) is not placed (its one cell is the passage landing). The temple (value 135) converts only its prompt; the YES/NO bar and the healing outcome are not reproduced. The facing change to S on entering PoR (4,4) (value 155) is not reproduced. The values not walked in the live runs (about thirty values, 128 included) are not converted. The cells of a value that were not walked get the value's text by hypothesis.
- Slums text: the west passage has no arrival text; the return is not reproduced at PoR (15, 4).
- Only the row-4 edge of area 10 and the matching edge of area 11 were walked. No other edge is claimed.
- Repeated visits, multi-step walks and the once-only behaviour are not observed.

## Run the original DOS engine with this design (not run)

`tools/por_frua_dos.py` can place a design in a copy of the FRUA DOS install. Its `plan` subcommand was run on the earlier recorded design (read only; it writes nothing and starts nothing):

```
python tools/por_frua_dos.py plan --design data/work/por-slice/run1/final/PORSLICE.DSN
```

The plan's copy and conf were printed, and every prepare check passed for the design (flat 8.3 `PORSLICE.DSN`, 30 files) except one: `data/work/frua-dos` already exists from an earlier prepare, so `prepare` needs `--replace` (it deletes only a work area that carries this tool's marker). The command that would prepare the design, **not run here**, is:

```
python tools/por_frua_dos.py prepare --design data/work/por-slice/run-newphlan/final/PORSLICE.DSN --replace
```

Starting DOSBox-X through `por_frua_dos.py start` is not done. `docs/por-frua-dos.md` says the FRUA DOS path is untested live. (The `plan` above was not re-run on `run-newphlan`.)

## Established

- The slice is one FRUA design of 29 areas, with GAME001 starting at area 10 entry 1, and the start cell read back as (row 15, col 4) facing 6 from the bytes.
- Area 10 holds the wall nibbles as the manifest maps them, the observed message events, both combat events, and the east passage; area 11 holds the west passage and the four New Phlan message events.
- Every byte outside the declared changes equals the stage before it (see the verification list above).
- The two combat events' monster names resolve from the FRUA `MONST.GLB` bank (ORC, KOBOLD); the counts are observed lower bounds, labelled.
- The build is deterministic: the same command gives byte-identical final folders and reports (`run-newphlan` vs `run-newphlan-repeat`).
- The New Phlan stage changes area 11 only, and `GEO010.DAT` is byte-identical with and without it (`run-newphlan` vs `run-nonewphlan`).
- The encounter tool's replacement of the two observed intro hooks is declared in its manifest and is verified against the message text.

## Not established

- That OpenUA loads this design, places the party at area 10 (15, 4) and draws it (runtime view not run; playable false).
- That the wall art shown matches the original. The manifests are automatic suggestions, not visually verified.
- That the observed text, the combat events, the passages and the New Phlan message events fire in the running engine (the boot.c paths are read, not run).
- That the arrival text shows in the engine (code reading only).
- That a plane-2 value selects its text in the original engine, or that the cells not walked carry the value's text (New Phlan: hypothesis).
- The trigger geometry, the facing gate on other facings, and whether PoR refuses a step onto the edge in another facing.
- Group sizes, monster stats and treasure beyond the manifest counts.
- That the FRUA DOS engine runs this design (only `plan` was run, on the earlier design).

## Found, not fixed

- **The encounter tool's JSON records absolute paths** (`design.folder`, `written.folder`, `inputs.install`, `monster_bank`) in `OUT/encounters/encounter-events.json`. The final design bytes do not contain them and are identical across runs, and this tool's own reports are path-free, but the stage file is machine-specific. Not edited: it is the encounter tool's output.
- **The transition stage's loss lines** (`LOSS_GENERAL`) still say the arrival text is not written. This is correct for that stage, and is corrected only in the combined report here. `docs/por-transition-events.md` still reads as before.
- **The wall manifests are missing for `area-5.json` and `area-7.json`** (GEO5 and GEO7). Those blocks keep the identity mapping. Not in this slice.
- **`por_frua_dos.py plan` reports the existing `data/work/frua-dos` as non-empty**, so a real `prepare` needs `--replace`. Not run.
- **Failure leaves stage folders behind** (only `final/` is removed). A rerun needs a new `--out`.
- **The New Phlan loss lines list every unwalked value as "not observed, not converted"** (about thirty lines). Accurate, but noisy; the New Phlan tool's report was not changed.
- **`docs/por-newphlan-events.md` still describes the design it was run on as `por-transition-events/run2`, and says the New Phlan strings are not matched byte for byte in `docs/por-transition-live.md`.** Neither doc was edited here; both are outside this task's edit list.
- **The New Phlan run reads `records.json` up front, but the RAM dumps only inside the stage.** A missing or mismatched dump is a refusal from `por_newphlan_events` (exit 2), raised after the earlier stage folders are written, so they are kept and no final folder is written. The up-front check does not cover the dumps, and no test exercises that path.

## Files

- `tools/por_slice_build.py`: the assembler. Imports `por_game_module`, `por_encounter_events`, `por_transition_events`, `por_newphlan_events`, `por_dsn_load_smoke`, `por_game001`, `por_to_frua`, `por_ram_text_diff`, `por_text_event`, `geo`.
- `tests/test_por_slice_build.py`: 30 tests: 29 synthetic (no install read, no process started; the New Phlan stage is a stand-in runner, the module stage a synthetic folder) and 1 real-data test that runs only when `OPENUA_POR_INSTALL` is set. Without it: 29 passed, 1 skipped. With it: 30 passed.
- `docs/por-slice-build.md`: this document.
- Outputs (git-ignored, under `data/`): `data/work/por-slice/run-newphlan`, `run-newphlan-repeat`, `run-newphlan-recheck` (a rerun after the last code edit, byte-identical), `run-nonewphlan`, and the earlier `run1` and `run2`.
