# Observed-text events, GEO1/18 (area 1 block 18), Tier A

**Status: TIER-A GENERATOR, observed text only, labels hypothesis and observed-only. `playable: false`. Tier C not-run.** Date: 2026-11-21. Task T4.16 (Tier A only). The sibling of [por-observed-events.md](por-observed-events.md) (area 2 block 20). That tool is not changed, and its design output is byte-identical.

Tool: [`tools/por_observed_events_a1.py`](../tools/por_observed_events_a1.py). Test: `tests/test_por_observed_events_a1.py` (synthetic fixtures, plus one real-install test that skips when the install or the table is absent). Output (git-ignored): `data/work/por-observed-events-a1/area1-b18/`.

## Question

Given the GEO1/18 observed-text table ([por-observed-text-table-a1.md](por-observed-text-table-a1.md)), which plane-2 values can become observed-only message events in a FRUA design for area 1 block 18, and what cannot be converted, and why?

## Result

Run on the retail POOLRAD folder (read only):

- **Events built: 2** (values 3 and 5). Each is one specific OWN string with exactly one OK OWN walk in the table. Both are thin (one specific OWN walk each; kept and flagged).
- **Cells hooked: 2** of 179 nonzero plane-2 cells. Value 3 at PoR (5,8) (FRUA col 8, row 5); value 5 at PoR (13,8) (FRUA col 8, row 13).
- **Cells not converted: 177**, each listed with a reason in the loss report (below).
- **Bytes used:** STRG body 93 of 6,762 bytes (2 of 400 slots); ENCR 40 of 2,000 bytes (2 of 100 events). The GEO file is the engine size (12,962 bytes).
- **Tier A: pass.** Tier C: not-run. `playable: false`.
- **Entry event (value 128): recorded, not hooked, not converted.** It fires on a fresh area entry, which has no cell.

Command that produced the numbers (run from the repository root):

    python tools/por_observed_events_a1.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/por-observed-events-a1/area1-b18

### What two events means

Only 2 of the 12 nonzero plane-2 values can be converted from the table, and between them they cover 2 cells, about 1 percent of the 179. The design for GEO1/18 therefore carries almost no observed text. Both converted events rest on one OK OWN walk each, so each hook is one observation of one cell. Most of the area (177 cells) is silent in the design, and that silence is a gap in the evidence, not a finding that those cells have no text. The table has no OWN text for seven values (118 cells), and value 128's OWN walks carry only the entry text.

## The events

| Event | Value | Cell (PoR) | FRUA (col, row) | Own ok walks | String |
|---:|---:|---|---|---:|---|
| 0 | 3 | (5, 8) | (8, 5) | 1 | OVER THIS DOOR IS A CRUDE SIGN SAYING, 'THE PITT.' |
| 1 | 5 | (13, 8) | (8, 13) | 1 | THIS IS A SMALL SHRINE. SYMBOLS OF BANE HAVE REPLACED THOSE OF ILMATER. |

Each string is the install's 6-bit zero-skip decode of `ECL1.DAX` block 18, matched exactly to the table (`tools/por_ram_text_diff.block_payloads`, then `tools/por_text_event.read_payload`). A string the install does not decode is reported under reason `decode`, not forced in.

## The entry event (value 128): entry event, fires first on a fresh entry, not converted

The table's value 128 has four strings: the plaza text ("THE PLAZA AHEAD IS CROWDED WITH MONSTERS. HOW WILL YOU PROCEDE?") and three menu strings ("STRIDE BOLDLY FORWARD!", "SNEAK, REMAINING UNSEEN", "DISGUISE PARTY AS MONSTERS."). All four decode from the install (ECL1 block 18, offsets 316, 368, 387, 410). Its own OK OWN walks carry these texts, but the table's rule says a value-128 walk is the entry event firing on a fresh entry, not the cell's own event. Value 128 has two cells.

The tool records the entry event in the sidecar (`entry_event`, `hooked: false`) and in the loss report as **entry event, fires first on a fresh entry, not converted**. It is not hooked: a one-off area entry has no cell to hang it on. Whether a FRUA design can fire it at all is not established (`docs/por-frua-event-hook.md`, E7).

## Loss report (every nonzero plane-2 cell not converted)

| Value | Cells | Reason | Detail |
|---:|---:|---|---|
| 1 | 3 | no text observed | the own event was observed in 1 ok walk, with no text |
| 11 | 54 | no text observed | the same, 1 ok walk |
| 128 | 2 | entry event | fires first on a fresh entry, not converted (see above) |
| 130 | 1 | observed only in a failed record | `ev-t316#6` (abnormal-stuck): YOU OPENED THE DOOR INTO A DRUNK BUCCANEER. |
| 132 | 1 | entry-masked only | no OWN ok walk; 1 ok walk, ENTRY-masked |
| 134 | 1 | observed only in a failed record | `ev-t318#3` (abnormal-stuck): A ROBED ORC IS SITTING HERE. WHAT DO YOU DO? / WHAT DO YOU DO? |
| 135 | 15 | entry-masked only | no OWN ok walk; 4 ok walks, all ENTRY-masked |
| 136 | 14 | entry-masked only | no OWN ok walk; 3 ok walks, all ENTRY-masked |
| 137 | 80 | entry-masked only | no OWN ok walk; 4 ok walks, all ENTRY-masked |
| 138 | 6 | entry-masked only | no OWN ok walk; 4 ok walks, all ENTRY-masked |

Reason counts (cells): no text observed 57, entry-masked only 116, observed only in a failed record 2, entry event 2. No value is a conflict, and none is `unknown` (every value has at least one walk). The sum is 177, which with the 2 hooked cells gives the 179 nonzero cells of the install.

Two judgement calls, stated so they can be checked:

- **Value 130 is treated like 134.** The brief names 134 as the failed-record case. Value 130's only OWN text is also in a failed record (`ev-t316#6`, abnormal-stuck), and the table does not count failed records, so it gets the same reason. Its text is not converted.
- **"Entry-masked only" and "observed only in a failed record" overlap for 130 and 134.** Both have an ENTRY-masked ok walk as well. The failed-record reason is checked first, because it names the one observation that carries the value's own text.

## Checks

The Tier A checks are the area-2 tool's own `verify` function, reused by import (`tools/por_observed_events.verify`), plus one area-1 start check when `--start` is given. Every check passed on the real run:

- `files-exact`, `game001-unchanged`, `geo-round-trip`, `hdr-unchanged`, `base-tier-a` (the `tools/por_to_frua` design this builds on: pass), `map-changes-hook-bytes-only` (2 MAP bytes, both hook bytes), `encr-changes-event-slots-only`, `event-type-message`, `event-lines-reference-string`, `strg-text-readback`, `strg-round-trip-bytes`, `hooks-read-back` (2 hooked cells, no other cell hooked), `limits-held`, `loader-smoke` (`tools/por_dsn_load_smoke`, 9 checks, pass).
- `entry-cells-unhooked` (new here): the two value-128 cells carry no hook.

`loader-smoke` and the readbacks are host-side readings of the written bytes. A pass does not show that a message appears in play.

## What was reused and what was written

Reused by import from `tools/por_observed_events.py` (unchanged): `write_event`, `check_census`, `fit_for_storage`, `verify`, `start_hook_events`, `start_cell_record`, `parse_start_arg`, `tier_verdict`. Also `tools/por_to_frua.generate` (called with `area=1, block=18`; it accepts area 1 block 18 and passes Tier A, design folder `POR1B18.DSN`), `tools/por_text_event`, `tools/por_ram_text_diff` and `tools/por_dsn_load_smoke`.

Written here, because the area-2 versions are hard-wired to GEO2/20 (the module constants `AREA = 2` and `BLOCK = 20`, the block key `GEO2.DAX/20`, the area-2 table shape with `generic_prompt` flags and all-walk counts, and a start check that asserts start area 2): the table loader, the install plane-2 census, the string decode, the classification (which counts OWN walks, not all ok walks), the event record and the start readback. The area-2 tool's `classify` is not reused for the reason that the a1 table counts OWN walks and has no generic-prompt flags.

Not carried over: `--sharing per-cell` (with two hooked cells in total it adds nothing), `--screen-class` and `--pictures` (no area-1 JSON exists for them). `--start` and `--allow-hooked-start` are carried: the start is passed to `tools/por_to_frua`, and a start cell that an event hooks is refused unless the flag is given.

## Inputs (read only; sha256 in the sidecar)

- The GEO1/18 table: `data/work/por-observed-text-table-a1/observed-text-table-a1.json` (schema `openua.por-observed-text-table-a1`, label hypothesis, `playable: false`). Its `geo.raw_sha256` must equal the install's GEO1 block 18 decoded sha256 (`ed011a5f...`), and its 12 values and 179 nonzero cells must match the install's census. The tool refuses otherwise.
- The install's `GEO1.DAX` and `ECL1.DAX` (POOLRAD folder, read only).

## Labels

Every event is `observed-only` and `hypothesis: true`. The sidecar and the report say `playable: false`, `tier_c: not-run`, `runtime_loaded: false`, `engine_executed: false`. The observation sentence in the sidecar says the cell link is an observation, not a decoded ECL trigger.

## Not established

- How an event id maps to ECL code (N1 in [por-event-conversion-options.md](por-event-conversion-options.md)).
- Whether an OpenUA design runs a message event on entry, or on landing (N8; Tier C; `docs/por-frua-event-hook.md`, E7).
- Whether the entry event (value 128) can be represented in a FRUA design at all.
- Whether the plane-2 to text link holds for any cell beyond the one walked for each converted value. The two hooks rest on one OK OWN walk each.
- Whether the cell placement (PoR (x, y) -> FRUA (col=y, row=x)) is right. It is the same unvalidated transpose fit as the area-2 tool.

## Limitations

- Nothing was loaded or run by OpenUA, and no emulator was used.
- Strings are the install's 6-bit zero-skip decode of ECL1 block 18, verified only for this block.
- The events use the default condition and fire on every entry (once_only false), which the original may not do.
- Both events are thin and are kept and flagged.

Tests: `tests/test_por_observed_events_a1.py` (43 tests: the table rules, the events and hooks, the entry event, the loss report, the refusals, `--start`, `main`, and the real-install test that pins the numbers above). Run with `python -m pytest tests/test_por_observed_events_a1.py -q --no-header -p no:cacheprovider`.
