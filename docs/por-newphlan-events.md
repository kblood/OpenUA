# New Phlan (GEO3/0) observed text -> FRUA message events, area 11 (T12.14)

Status: OBSERVED-TEXT EVENTS, area 11 (GEO3/0), milestone M3/M6. Observed-only; `playable: false`;
Tier C not run. `verdict: pass` means the structural checks passed on the written bytes, nothing more.

Tool: `tools/por_newphlan_events.py`. Tests: `tests/test_por_newphlan_events.py`.
Generated report (git-ignored, holds the strings): `data/work/por-newphlan-events/run1/newphlan-events.md`.

## Established

- The on-screen texts of five GEO3/0 plane-2 values (25, 26, 135, 155, 156) are in the install's
  `ECL3.DAX`, decoded with the 6-bit codec (`tools/por_ecl_text_diagnostic.decode_payload`), and
  each one appears in a RAM dump that is new after its step (absent from the dump before it).
- Four values match in full: 25, 26, 155 and 156. Value 135 matches as a fragment: its question
  (23 characters) is in full, and its first sentence only as 19 of 42 characters (the YES/NO bar
  overwrote the start).
- The texts of 25, 26 and 135 are in ECL3 block 0, beyond the point where the census walk
  (`tools/por_ecl_strings`) stops (conservative at 473, spec-menus at 1868). Only a raw scan of the
  block's 0x80 string headers finds them. Their framing is therefore "beyond census walk", not a census frame.
- The texts of 155 and 156 are in ECL3 block 8, not block 0. The default rule of
  `tools/por_text_gate.default_ecl` (GEO3/0 -> ECL3/0) does not give their block.
- A cell of value 25 is the passage landing (PoR (0,4) = FRUA col 4, row 0). It keeps its passage
  hook. The value-25 text therefore gets no event.
- Written area 11 (`GEO011.DAT`, 4 events, 9 hooked cells): walls, zone and flags of all 256 cells
  unchanged; only byte 4 (the hook) of the new cells changed; the input's one hook and event read
  back byte for byte; the other 29 design files are byte copies; a second in-memory build gives the
  same bytes; the written bytes equal the verified bytes.

| value | cells (PoR, observed) | text (block, offset) | length (chars / bytes) | RAM status | event |
| ---: | --- | --- | --- | --- | --- |
| 25 | (0,4) | ECL3/0 0x11DB | 84 / 63 | full | none: the only cell is the passage landing |
| 26 | (3,4) observed; (4,3), (5,4) | ECL3/0 0x12D8 | 80 / 60 | full (2 walks) | event 1, 3 cells |
| 135 | (1,3) observed; (1,1), (3,1) | ECL3/0 0x07D3 + 0x1119 | 42 + 23 = 65 / 32 + 18 | fragment (first piece 19 of 42 chars); full (question) | event 2, 3 cells |
| 155 | (4,4) | ECL3/8 0x0180 | 79 / 60 | full | event 3, 1 cell |
| 156 | (4,5) | ECL3/8 0x023F | 100 / 75 | full | event 4, 1 cell |

The offsets are the position of the 0x80 string header in the decoded block. The texts are the
install's decode; they are not copied here.

## Not established

- How a plane-2 value selects a message event in the original engine. The pairing is an observation.
- Whether a message event fires on entering a cell in the FRUA engine.
- The YES/NO outcome and the healing effect of the temple.
- The facing change to S on entering PoR (4,4).
- The ECL block of values 155 and 156 as a rule (the observed block is ECL3/8).
- Whether the cells that were not walked carry the same text: PoR (1,1) and (3,1) (value 135) and
  (4,3) and (5,4) (value 26). The value is assumed to select the text. Walked: (0,4), (1,3), (3,4),
  (4,4), (4,5).

## Loss report

- Value 25: not converted. Its one GEO3/0 cell, PoR (0,4), is the passage landing; the passage event
  keeps the hook. The gateway text is verified and reported, but it is not placed.
- Temple (value 135): only the prompt is converted (the sentence and the question, joined without a
  separator, 65 characters). The YES/NO bar and the healing outcome are not reproduced.
- Value 135's first sentence is a fragment match only (19 of 42 characters in RAM).
- Facing change on entering PoR (4,4) (value 155): the party turned from E to S with no turn key; not reproduced.
- Values not observed in the walks (1, 2, 3, 4, 8, 128, 133, 134, 137–152, 157–163; 128 has 21 cells): not converted.
- The FRUA message events are placed on the cells of the walked values, and the other cells of
  each value are hypothesis (see Not established).
- The design's existing passage hook at (col 4, row 0) is kept; the tool does not hook any reserved cell.

## Events written (run1)

| event | value | text id | chars | packed bytes | hooked FRUA cells (col, row) |
| ---: | ---: | ---: | ---: | ---: | --- |
| 1 | 26 | 1 | 80 | 61 | (3,4), (4,3), (4,5) |
| 2 | 135 | 2 | 65 | 50 | (1,1), (1,3), (3,1) |
| 3 | 155 | 3 | 79 | 60 | (4,4) |
| 4 | 156 | 4 | 100 | 76 | (5,4) |

All events are type 2 (Message / Text) and carry the label `observed-only` and `hypothesis: true`
in the sidecar. Cell hooks: `event index + 1`. Area 11's passage (event 0, type 11) is unchanged.

## Command

```
python tools/por_newphlan_events.py --install "G:/Games/Pool of Radiance" --design data/work/por-transition-events/run2/PORGAME.DSN --runs data/work/por-transition-live --out data/work/por-newphlan-events/run1
```

Real run result: `verdict: pass (4 events, 22 checks)`, exit 0. `GEO011.DAT` sha256
`8ac8e41fc072fbd068896a5bad7be16a5f4217902207533daf09b86a6e4c3dde`; a re-run gives the same bytes.

Design used: `data/work/por-transition-events/run2/PORGAME.DSN`, not the tool's default
`data/work/por-game-module/run-events/PORGAME.DSN`. The default design has no passage hook at (col 4,
row 0), so the reservation would be untested there. The default design was not run (one real run only);
the reserved cell (0,4) also comes from `tools/por_transition_events.DEFAULT_MANIFEST`.

## Tests

```
python -m pytest tests/test_por_newphlan_events.py -q -p no:cacheprovider
```

- Without `OPENUA_POR_INSTALL`: 15 passed, 1 skipped (the real-data test).
- With `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`: 16 passed (the real run is repeated into a second folder; the GEO bytes must match).

Synthetic tests cover the codec, full and fragment matching, the new-text rule, value verdicts,
event writing with the passage kept, reserved cells, record pairs, dump checks and output refusals.

## Inputs and sources (read only)

- Install: `G:/Games/Pool of Radiance` (ECL3.DAX, GEO3.DAX; read only).
- RAM dumps and `records.json`: `data/work/por-transition-live/run1` (pair 02-before -> 03-after,
  explicit), `run2-newphlan` and `run3-newphlan` (consecutive shots of one walk, value change only).
- Step facts (cells, facings, values) as in `docs/por-transition-live.md`, "Follow-up walks in GEO3/0".

## Limitations

- A RAM match shows the RAM text equals the install's decode. It does not show that the game reads
  that payload for this event.
- The 135 fragment match depends on one overlay; a clean capture of the first sentence would make it full.
- Text beyond the census walk is read by a raw scan of block 0. The census (`tools/por_ecl_strings`) does not count these payloads as frames.

## Found and not fixed

- `tools/por_text_event.read_payload` (and so `tools/por_observed_events` for block 20) only reads
  census-walked payloads. Payloads of ECL3/0 beyond the walk stop are refused there. Left as is.
- `tools/por_text_gate.default_ecl` maps GEO3/0 to ECL3/0. Values 155 and 156 are in ECL3/8. Left as is.
- `docs/por-transition-live.md` still says the New Phlan strings are "not yet matched byte for byte"; this run matches them.
  That doc was not edited here.
- `tools/por_transition_events` default design (`run-events`) has no passage hook on GEO011; the run2 transition design does.

Playable: false. Nothing was run in OpenUA, the 68k engine or an emulator.
