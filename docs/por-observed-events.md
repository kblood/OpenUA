# Observed-text events, area 2 block 20 (T4.7b, Tier A)

Status: TIER-A GENERATOR, observed text only (O1 of the event-conversion options). `playable: false`. Date: 2026-11-20. Labels: hypothesis, observed-only. Tier C: not-run.

Tool: [`tools/por_observed_events.py`](../tools/por_observed_events.py). Test: `tests/test_por_observed_events.py` (103 tests; four read the real install and skip without it). Inputs: the observed-text table ([`por-observed-text-table.md`](por-observed-text-table.md), JSON under `data/work/por-observed-text-table/`) and the retail POOLRAD folder, read only. Output (git-ignored): `data/work/por-observed-events/area2-b20/`.

## Question

Does the recommended option O1 ([`por-event-conversion-options.md`](por-event-conversion-options.md), section "Recommendation") build as a Tier A design: one message event per observed plane-2 value, with each GEO2/20 cell that holds that value hooked to it, and a loss report for everything else?

## Result (real install, computed by the tool)

- **Events built: 18** (ENCR slots 0 to 17 of 100). One per value that has exactly one specific string and at least one same-block ok walk.
- **Cells hooked: 141** of the 158 nonzero plane-2 cells in GEO2/20. Every cell that holds a converted value is hooked, including cells never walked (see Limits).
- **Cells not converted: 17.** Value 149 (13 cells, generic prompt only), 147 (1 cell, two specific strings), 140 (1 cell) and 143 (2 cells) (no ok walk).
- **Bytes used:** STRG body 1,210 of 6,762 bytes, 18 of 400 string slots; ENCR 360 of 2,000 bytes. The longest string is 186 characters (value 131); the FRUA limit is 337.
- **Strings not fitted: none.** No limit was hit, so no value was cut or dropped for size.
- **Tier A: pass.** 14 checks on the written bytes, plus the base design's own Tier A (pass) and `tools/por_dsn_load_smoke.py` (pass, 9 checks). `tier-c: not-run`.

The 18 events, in observed-value order: 17, 128, 129, 130, 131, 132, 133, 134, 135, 136, 137, 138, 139, 141, 142, 144, 146, 148. Nine are thin (fewer than three specific-string ok walks): 17, 133, 136, 137, 138, 139, 141, 142, 148. They are kept and flagged. Value 146 has the most cells (72) and the fewest walks per cell (17 walked).

The full report with every event row, the checks and the limitations is `data/work/por-observed-events/area2-b20/observed-events.md`. The sidecar, with the source runs, ok walks, thin flag, source archive hash and payload hash for each event, is `observed-events.json`.

## Per-cell sharing (`--sharing per-cell`, T4.10)

The default (`--sharing shared`) gives every cell of a value the same event. The engine's
behaviour for many hooks on one event is not established (Doubts, item 3), so
`--sharing per-cell` builds the other form: one message event per hooked cell. The events of
one value point at the same STRG text id, so the string is written once per value. Default
output is unchanged; the sidecar gains only a `"sharing"` field (`"shared"` by default).

Order and cap. Eligible cells are taken in value order (ascending), then each value's cells in
row-major order by (y, x) in PoR coordinates. The first 100 get an event, which is the ENCR
limit (`tools/geo.py` `MAX_EVENTS`). Every later eligible cell is left unhooked and listed
in the loss report with the reason `event cap`. Values with no converted string, and the
size rule, are the same in both modes.

Real install, `--sharing per-cell` (computed by the tool; output under
`data/work/por-observed-events/per-cell-t410/`):

- **Events built: 100** (ENCR slots 0 to 99). **Cells hooked: 100** of the 141 eligible cells.
- **Cells unhooked by the cap: 41.** Value 146 loses 40 of its 72 cells (the last 40 in
  (y, x) order). Value 148 loses its one cell, so it gets no event and no string.
- **Cells hooked per value** (eligible cells in brackets): 17: 1 (1); 128: 16 (16); 129: 6 (6);
  130: 4 (4); 131: 6 (6); 132: 4 (4); 133: 2 (2); 134: 4 (4); 135: 9 (9); 136: 1 (1); 137: 2 (2);
  138: 2 (2); 139: 1 (1); 141: 3 (3); 142: 1 (1); 144: 6 (6); 146: 32 (72); 148: 0 (1).
- **STRG:** 17 string slots (one per value that gets an event), body 1,099 bytes.
  ENCR: 300 bytes changed, all in the 100 used slots.
- **Not converted, unchanged from shared mode:** 140 (1 cell), 143 (2 cells), 147 (1 cell, conflict),
  149 (13 cells, generic only). Total reported not converted: 58 cells (17 + 41).
- **Tier A: pass.** All 14 checks pass, including `hooks-read-back` (100 hooked cells, no others),
  `map-changes-hook-bytes-only` (100 hook bytes), `limits-held` and `loader-smoke`. `playable: false`,
  `tier_c: not-run`, every event `observed-only`.

Which cells lose their hook is a question of order, not of content: the cap drops cells by
their place in the (value, y, x) order, so the cut falls mid-value (value 146). Nothing is
truncated.

## Start cell (`--start X,Y,F`, T4.13)

Without `--start` the design is unbound, as above: GEO entry 0 is zero and the sidecar has
`base_design.start: null`. With `--start X,Y,F` (the handoff design uses `15,4,6`, facing W) the
tool calls `tools/por_to_frua.generate` with the same start, so the base and the observed design
bind the start in the same cell. The start is validated there: off-grid, bad-facing and
malformed starts, and an enclosed start cell, are refused before anything is written.

With `--start` the sidecar records `base_design.start` as `[X, Y, F]` and `base_design.start_cell`
(plane-2 value there, whether an event hooks it, the policy applied, `allow_hooked_start`). Two
checks are added: `start-readback` (GEO entry 0 and the GAME001 start area and entry, read back
from the written folder) and `base-start-readback` (the base design's own check, carried). Both
pass on the real install. Without the flag the outputs and the checks are unchanged. A test pins
their sha256 to the values the tool wrote before this flag existed.

**Hooked start cell.** A start cell that an event hooks would show that event's text on placement
(the fresh-entry question, U2 in `docs/por-frua-event-hook.md`, is not resolved). The tool refuses
such a start with a named error, and the refusal removes the base folder it wrote. With
`--allow-hooked-start` it builds the design and records `hooked: true`, the event index and the
policy `hooked; allowed by --allow-hooked-start`. A plane-2 value that is nonzero but not converted
to an event (generic only, conflict, no ok walk) is not a hook in the output, so it does not refuse
and is recorded as `hooked: false` with its value. `--allow-hooked-start` without `--start` is
refused.

Real install, `--start 15,4,6` (computed by the tool):

- **Tier A: pass** in both sharing modes, with the start checks passing (`start-readback`,
  `base-start-readback`). Shared: 18 events, 141 cells hooked. Per-cell: 100 events, 100 hooked.
- **Start recorded:** `base_design.start` is `[15, 4, 6]`, facing west.
- **(15,4) is unhooked.** Its plane-2 value is 0, so no event hooks it, and the refusal does not
  apply. The start-cell question (U2) does not arise on this data.

## Observed screen class (`--screen-class JSON`, T4.14)

Optional, default none. The JSON is the output of `tools/por_observed_screen_class.py`
(`openua.por-observed-screen-class`, label `hypothesis`). The tool refuses anything else by name:
not JSON, another schema or `schema_version`, another `tool`, another `label`, a values list that is
not a list, a value listed twice, or a value whose class counts or `after_combat`/`after_menu` are
missing or not integers. Nothing is written when it refuses.

It labels and does not change the design. The events, hooks, checks and design bytes are the same
with or without the flag (a test pins this). With the flag:

- each event in the sidecar gains `screen_class`: `classes` (the JSON's per-class screenshot counts
  for that value, over all its shots), `after_combat` and `after_menu` (after-screen counts),
  `starts_combat_observed` (true if any after-screen was combat) and `menu_or_encounter_observed`
  (true if any after-screen was menu). A value absent from the JSON gets `screen_class: null`.
- the sidecar gains `inputs.screen_class` (schema, tool, label, sha256 of the JSON, value count) and
  a top-level `screen_class` with `flagged_values` and `loss_report`.
- the report gains an "Observed screen class" table and a "Loss report: observed screen class"
  section with one line per flagged value:
  `observed screen includes a combat/menu: the converted message is only the first screen; the engine behaviour of this value is not converted`.
  A flagged value with several events (per-cell) names all of them.

Limit: `classes` counts every shot of the value (before, after and after-keys), as the JSON records
it. Only the two booleans come from the after-screens. The per-value counts and flags in the JSON
cover every block the runs visited, not only GEO2/20; for the current data the flags are the same
for both (128 and 129 only, checked on the JSON).

Real install, `--start 15,4,6 --screen-class data/work/por-observed-screen-class/observed-screen-class.json`
(folder `data/work/por-observed-events/area2-b20-start-screens/`, computed by the tool):

- **Tier A: pass** (the same checks and loader smoke as without the flag; `start-readback` passes).
  18 events, 141 cells hooked, `playable: false`, Tier C not-run.
- **Flagged, 2 events:** event 2 = value 129, `starts_combat_observed: true` (16 after-screens are
  combat); event 1 = value 128, `menu_or_encounter_observed: true` (2 after-screens are the
  encounter command bar). The other 16 events carry `starts_combat_observed: false` and
  `menu_or_encounter_observed: false`, with their class counts.
- Two loss-report lines, one each for 128 and 129.

The flags are labels. They do not say that the engine runs the combat or the menu, and they do not
change the message text that is converted.

## Observed picture (`--pictures JSON`, T4.15)

Optional, default none. The JSON is the output of `tools/por_event_picture_match.py`
(`openua.por-event-picture-match`, schema version 1, status and `hypothesis.label` `hypothesis`).
The tool refuses anything else by name, before anything is written: not JSON, another schema or
`schema_version`, a `tool` field that names another tool (the JSON has no `tool` field of its own,
so an absent one is accepted), a label other than `hypothesis`, no `shot_rows` list (the match
scores come from it), a values list that is not a list, a value with a missing or non-integer
`plane2`, a value listed twice, a value with no `pictures` list, a picture with no `identities`, an
identity with no file name or with a missing, non-integer, negative or boolean block id, a picture
whose identities give more than one block id or family, a picture with no digest or no integer
`shots`.

A picture's family is its file name stem without trailing digits (`PIC1.DAX` gives `PIC`,
`HEAD2.DAX` gives `HEAD`). Its `match_score` is the lowest pixel agreement among the shots of that
value whose best candidate is that picture (taken from `shot_rows`); it is `null` if no such shot.

It is a hint and does not change the design. The events, hooks, checks and design bytes are the
same with or without the flag (a test pins this). With the flag:

- each event in the sidecar gains `observed_picture`: for one picture,
  `{status: "picture", family, block_id, match_score, shots}`; for a value whose cells show two
  pictures, `{status: "conflict", candidates: [...]}` with one entry per picture. `null` when the
  value is not in the JSON or has no picture. The conflict is not resolved to one picture.
- the sidecar gains `inputs.pictures` (schema, schema_version, label, sha256 of the JSON, value
  count, the plane-2 values listed) and a top-level `observed_picture` with `events_with_picture`
  and `loss_report`.
- the report gains an "Observed picture" table and a "Loss report: observed picture" section with
  one line per event that has a picture:
  `observed picture <family> block <id>: FRUA picture binding of the event is not converted (hint only)`.
  A conflict line reads `observed picture conflict: PIC block 2 and PIC block 4: ...` with the same
  ending.
- the console adds a `pictures:` line with the events that carry a picture.

Limit: the JSON's block ids are the picture-match tool's own identities. Whether the game loads a
picture for an event from the archive and block named here is not established, and the picture
binding is not converted into FRUA. A `shots` count is the number of shots in the JSON, not a count
of times the game shows the picture.

Real install, `--start 15,4,6 --screen-class data/work/por-observed-screen-class/observed-screen-class.json --pictures data/work/por-event-picture-match/por_event_picture_match.json`
(folder `data/work/por-observed-events/area2-b20-start-screens-pics/`, computed by the tool):

- **Tier A: pass**, the same 16 checks as the `--start` run without the flag (including
  `start-readback` and `base-start-readback`), and the loader smoke.
  18 events, 141 cells hooked, `playable: false`, Tier C not-run.
- **Ten events carry a picture** (of the 18): event 2 = value 129 (PIC block 4, 12 shots); event 3 =
  value 130 (a conflict: PIC block 2, 13 shots, and PIC block 4, 2 shots); event 4 = value 131 (HEAD
  block 8, 6 shots); event 7 = value 134 (PIC block 0, 4 shots); event 9 = value 136 (HEAD block 25,
  2 shots); event 10 = value 137 (PIC block 4, 9 shots); event 11 = value 138 (PIC block 6, 2 shots);
  event 13 = value 141 (PIC block 4, 2 shots); event 14 = value 142 (PIC block 6, 1 shot); event 17 =
  value 148 (PIC block 31, 1 shot). The other eight events (values 17, 128, 132, 133, 135, 139, 144,
  146) carry `observed_picture: null`: the JSON lists them with no picture.
- Ten loss-report lines, one per event above; event 3 is the conflict line.
- Every match score is 1.0 (the lowest agreement over the matched shots).

One example in the brief differs from the JSON as written: value 130 is a conflict in the JSON
(block 2 in 13 shots, block 4 in 2), not block 2 alone. The other examples (129, 137, 141 to block 4;
138, 142 to block 6) match. Values 131 (HEAD block 8) and 136 (HEAD block 25) are HEAD archives,
not PIC.

## Method

1. **Table check.** The table's GEO2/20 block sha256 must equal the install's decoded block. Each value's cell count must equal the install's count, and the nonzero total must be 158. Any disagreement is a refusal, not a warning. All three hold on the real install.
2. **Rules, from the table.** A string is specific unless its `generic_prompt` flag is set. The PRESS prompt and the `(WHAT DO YOU DO?)` fragment are generic. A value converts when it has exactly one distinct specific string and at least one ok walk. Otherwise it is generic-only, no-ok-cell or conflict (two or more distinct specific strings).
3. **Strings from the install.** Each converted string is found as the 6-bit zero-skip decode of an ECL2.DAX block 20 payload, matched exactly to the table text. The string is then read through `tools/por_text_event.read_payload`, which checks the payload's sha256 against the block walk. A string with no install match is reported as `decode` and is not written.
4. **Placement.** A PoR cell (x, y) is written as FRUA cell (col = y, row = x), as `tools/por_text_event` does. In shared mode a value's cells all hook to its one event (per-cell mode: see above).
5. **Writers (reused, not copied).** The base design is `tools/por_to_frua.generate`, called by import. Each event goes through `tools/por_text_event.build_geo_bytes`, which writes the string (`Geo.strg_write`), the message event (`Geo.set_message`, confirm mask 0x1f) and one cell hook (`Geo.set_cell`, byte 4 = event index + 1). `fit_text` is used with truncation off.
6. **Limits.** Events are added in observed-value order. If one value does not fit, it and every later value are reported as `size` and nothing is truncated. The rule was not needed.

## Loss report

Every nonzero plane-2 cell not converted:

| Value | Cells | Reason | Detail |
|---:|---:|---|---|
| 140 | 1 | no ok cell | its one record failed (abnormal-stuck) |
| 143 | 2 | no ok cell | both records failed (abnormal-stuck) |
| 147 | 1 | conflict | two different sentences in one cell (`A MAN HURRIES FORWARD...` and `I AM SORRY, BUT I HAVE NOTHING TO SELL NOW.`); not chosen |
| 149 | 13 | generic-only | only the PRESS prompt is observed |

The 98 zero plane-2 cells carry no event and are not listed. Everything else the base design does not carry (wall art, monsters, items, music, party) is in the base loss report, `base/loss-report.md`.

Values 131 and 136 each have the `(WHAT DO YOU DO?)` fragment matched in the same cell as the full sentence. The fragment is the tail of the one full string, so it counts as generic and the value converts. Whether the original shows that tail as a separate prompt is not established.

## Strings that could not be fitted

None. The longest string is 186 characters, under the 337-character limit, and the 18 strings use 1,210 of 6,762 body bytes.

## Limits and checks

- STRG: 400 slots, 6,762 body bytes; 254 packed bytes per string (337 characters). Used: 18 slots, 1,210 bytes.
- ENCR: 100 events. Used: 18.
- The 14 Tier A checks, all pass: `files-exact`, `game001-unchanged`, `geo-round-trip`, `hdr-unchanged`, `base-tier-a`, `map-changes-hook-bytes-only` (141 hook bytes, nothing else in MAP), `encr-changes-event-slots-only` (54 bytes, all in the 18 used slots), `event-type-message`, `event-lines-reference-string`, `strg-text-readback`, `strg-round-trip-bytes` (STRG re-written from its read-back strings reproduces the bytes), `hooks-read-back` (each hooked cell reads back to its event, type 2, and its string; no other cell is hooked), `limits-held`, `loader-smoke`.

## Doubts about the hook mechanism in FRUA

These are the points where this tool assumes something the repo has not verified. Each is a Tier C question.

1. **The cell hook.** Byte 4 of a cell = event index + 1 is taken from `tools/dsn.py`'s `_hook` and its demo. The engine reading of that byte is not checked here.
2. **Entry fires the message.** The demo's comment says the entry cell fires the message. That the engine fires it when the party enters the cell is not verified.
3. **Shared events.** Here one event is shared by every cell of a value (up to 72 cells). The demo gives each cell its own event. Whether the engine accepts many hooks to one event is not established. `--sharing per-cell` is the other form, with one event per cell (capped at 100, so 41 cells are unhooked on the real install); the two forms are the two sides of the same open question and neither is shown to work in the engine.
4. **The byte's other meaning.** The demo also hooks special 2 (combat) and 3 (passage) in the same byte. Whether a hook value always means "event index + 1" is an assumption.
5. **Condition and repeat.** Each event uses the default condition (always) and fires on every entry. The original's repeat behaviour is not known (N5).
6. **Placement.** The PoR (x, y) to FRUA (col = y, row = x) map is the one-route transpose fit. If it is wrong, every hook lands on a mirrored cell and the Tier A checks still pass.
7. **Codec.** The strings are the 6-bit zero-skip decode, verified for this block only (N7).
8. **Untested cells.** Value 146 has 72 cells but 17 walks, so 55 of its hooks rest on the value alone. Thin events rest on one to two walks.
9. **State.** Whether the text depends on state beyond the cell (N4) is untested.

## Not established

- How an event id maps to ECL code (N1). This tool assigns event ids in value order (0 to 17). Whether any of them match an id the ECL code uses is not established.
- Whether an OpenUA design runs a message event on entry (N8).
- Whether the text depends on re-entry or facing (N5).
- Whether the cell placement is right.

## Tier C (not run)

Tier C needs OpenUA and the game data, on a machine that can run them. No DOSBox-X run was made here. Suggested checklist, from the options note: walk into one cell per converted value and compare the text with a DOSBox-X capture at the same cell; repeat one entry; and check one value from each approach facing. The user must be told before any DOSBox-X launch.

## Reproduce

```
python -m pytest tests/test_por_observed_events.py -q --no-header -p no:cacheprovider
python tools/por_observed_events.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/por-observed-events/area2-b20
python tools/por_observed_events.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/por-observed-events/area2-b20-per-cell --sharing per-cell
python tools/por_observed_events.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/por-observed-events/area2-b20-start --start 15,4,6
python tools/por_observed_events.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/por-observed-events/per-cell-start --sharing per-cell --start 15,4,6
```

The output folder must be new or empty. Delete it before a re-run. Nothing is written under the install or the repository.

`playable: false`.
