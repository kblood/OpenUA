# Pool of Radiance encounters as FRUA combat events (T12.5)

Status: ENCOUNTER EVENT GENERATOR, two encounters, Tier A structural checks only. `playable: false`.
Nothing here was loaded in OpenUA or run in an emulator. Labels: hypothesis (per encounter), with a count label per monster.

Tool: [tools/por_encounter_events.py](../tools/por_encounter_events.py). Tests: [tests/test_por_encounter_events.py](../tests/test_por_encounter_events.py) (50 synthetic, 2 real-data tests skipped without `OPENUA_POR_INSTALL`; 52 pass with it set).

## Question

Can one observed PoR fight become a FRUA combat event on an area's GEO file, with the monster ids checked, the cells hooked, the walls and the other events left as they were, and a loss report for everything the event does not reproduce? The next gate needs one converted encounter.

## What it does

1. Reads an encounter manifest (JSON). The default is `DEFAULT_MANIFEST` in the tool: the two fights the evidence shows, the orc fight at PoR (11, 0) and the kobold fight at PoR (7, 0).
2. Adds one combat event (type 1, `tools/geo.py` `set_combat`) per encounter, in the first free event slot. The event carries the monster groups, `text_id` = the encounter's intro string (added to the string table only if the design does not hold it already), picture 0, condition "always", not once-only.
3. Hooks the encounter's cell: byte 4 = event index + 1. Walls, zone and flag bits are kept.
4. Refuses a cell that is already hooked, unless the encounter says `"replaces_message_hook": true` and the hooked event is a one-line message whose text is the intro text. The message event is not changed: it stays in its slot and still fires on its other cells.
5. Reads back everything from the written folder and reports each check.

Inputs: `--design DIR` (a folder with `GEO<area>.DAT`: a `por_to_frua` design, or an existing design such as the one `por_observed_events` writes; read only), `--area N` (default 2; the whole-game area 10 is `GEO010.DAT`), `--manifest FILE` (optional), `--install DIR` (optional, FRUA install with `DISK2/MONST.GLB`, read only; default the `OPENUA_FRUA_DOS` folder), `--out DIR` (new or empty, inside a folder named `data`, not inside the design or the install).

Coordinates: PoR cell (x, y) is written at FRUA (col = y, row = x), as the other PoR tools do. That is the one-route transpose fit, not independently validated.

## The evidence for each count

**Orc fight, PoR (11, 0), value 129: `observed-lower-bound`, 4 monsters.**
The combat screen of the orc runs (MOVE bar, grey battlefield) shows 4 red monster sprites: two on the top row, two in the middle. It shows 6 party sprites. Counted from an enlarged crop of `ev-t228p/shots/abnormal-01-after-e3.png`. The same 4 are in `ev-t228q/shots/cell001-after-keys.png`. `ev-t228q/shots/abnormal-01-after-e1.png` is byte-identical to the `ev-t228p` e3 frame, so there are two distinct images, not three. The screen gives no monster name and no group size. The name ORC comes from the value-129 text ("SEVERAL ORCS ARE ARGUING..."), not from the sprites. Monster id 3 is ORC in the root `MONST.GLB` (checked).

**Kobold fight, PoR (7, 0), value 134: `observed-lower-bound`, 12 monsters.**
Run `ev-full2` steps north onto (7, 0). `cell001-after.png` shows a monster picture (a dog-headed creature with a sword) in the view window. The recovery keys then reach the combat screen: `abnormal-01-after-e3.png` (byte-identical to the e1, e2 and f1 to f3 shots) shows 12 identical red monster sprites, 6 on the top row and 6 around a seventh sprite with other colours and a shield on the second row, plus 6 party sprites. The seventh sprite is not counted: its type is not established. The name KOBOLD comes from the intro text and the 2026-11-20 plan note, not from a name on screen. Monster id 1 is KOBOLD in the root `MONST.GLB` (checked).

Correction (2026-11-25): the first version of this note said no kept screenshot shows the monsters and wrote 2. That was wrong; the battlefield shots above were not opened. The observed-screen-class note reads value 134 as map-view in all 8 of its shots; why it does not count these battlefield shots is not established.

## Run2 (real design, real MONST.GLB)

```
python tools/por_encounter_events.py --design data/work/por-observed-events/area2-b20/POR2B20.DSN --out data/work/por-encounter-events/run2 --install "G:/Games/Unlimited Adventures"
```

Verdict: **pass** (16 of 16 checks). Output (git-ignored): `data/work/por-encounter-events/run2/` (`POR2B20.DSN/` with the changed GEO002.DAT and GAME001.DAT, `encounter-events.json`, `encounter-events.md`).

| encounter | PoR (x, y) | FRUA (col, row) | event | text id | monsters | count label | replaces event |
|---|---|---|---:|---:|---|---|---:|
| orc-129-11-0 | (11, 0) | (0, 11) | 18 | 3 | 4 x ORC (id 3) | observed-lower-bound | 2 |
| kobold-134-7-0 | (7, 0) | (0, 7) | 19 | 8 | 12 x KOBOLD (id 1) | observed-lower-bound | 7 |

- **Events:** 20 of 100 slots used (18 and 19 are new). The existing events 0 to 17 are byte-identical.
- **Hooks:** 141 cells hooked before, 141 after. Two cells changed: (0, 11) from message 2 to combat 18, and (0, 7) from message 7 to combat 19. No other cell changed.
- **Walls:** the walls, zone and flag bits of all 256 cells are identical. The HDR is identical.
- **Strings:** no string added (both intro texts were already in the table, text ids 3 and 8).
- **Monsters:** ids 3 and 1 resolve to ORC and KOBOLD in the root `MONST.GLB` (item 3 and item 1).
- **Other files:** `GAME001.DAT` copied byte for byte. The GEO on disk equals the bytes verified.

Message 2 (value 129) still fires on the other five cells of value 129. Message 7 (value 134) still fires on the other seven cells of value 134.

## Checks

`geo-parses`, `hdr-unchanged`, `walls-unchanged`, `hooks-exact` (the changed hook bytes are exactly the encounter cells), `hooks-read-back` (each cell reads back its combat event, type 1), `events-preserved` (every existing event slot byte-identical; the new slots were empty), `combat-readback` (groups, text id, picture 0, type 1 via `geo.py`), `strg-preserved`, `intro-text-readback`, `replaced-message-kept`, `event-cap`, `monster-N-resolves` (pass, or `not-claimed` when no bank is given), `written-matches-verified`, `other-files-copied`, `evidence-present`.

Refused before anything is written: a manifest error, a missing evidence file, a cell hooked by something other than a matching message, a replacement without the flag, an off-grid cell, no free event or string slot, a monster name that differs from the bank or the design file, and a `--out` that is not new, not under `data`, or inside the design or the install.

## Loss report: what the combat event does not reproduce

- **Monster stats.** The FRUA fight takes each monster's stats from `MONST.GLB` (or the design's `MONSTnnn.DAT`). PoR's HP, AC, attacks and monster picture are not compared, so the fight can differ.
- **Group size.** The count is the manifest's. Both counts are lower bounds from sprites; a larger PoR group is not reproduced, and the differently coloured sprite in the kobold shot is left out.
- **Positions and formation.** Nothing is written; FRUA places the monsters.
- **Surprise, range, config.** The count-byte flag bits and combat byte 7 are written as 0 (`geo.set_combat`). Whether PoR's surprise or ambush rules apply is not established.
- **Picture.** Picture 0: no monster picture is bound.
- **Intro text.** text_id is the observed string. Whether FRUA shows that text before the fight is not verified.
- **Treasure and experience.** None written; the combat event has no treasure fields.
- **Once-only and repeat.** Once-only is off and the condition is "always", so the event fires on every entry. PoR's once-only or repeat behaviour for the cell is unverified.
- **Facing.** The combat event has no facing field; the manifest's facing is a record only.
- **The replaced hooks.** Cell (0, 11) no longer fires message 2 and cell (0, 7) no longer fires message 7.
- **Engine.** Nothing was run. That a hook byte of event index + 1 fires a combat event, and that FRUA combat runs these bytes, is unverified (see [por-observed-events.md](por-observed-events.md), Doubts 1 and 4).

## Not established

- How a hook byte maps to an engine event, and whether a combat event fires on entry.
- Whether the FRUA combat screen shows the intro text.
- PoR group sizes, positions, stats, treasure and once-only behaviour (only the manifest's counts are written).
- The type of the differently coloured sprite in the kobold fight.
- Whether the fights happen on the other cells of values 129 and 134. Only (11, 0) and (7, 0) are used here.

## Default manifest

The default is `DEFAULT_MANIFEST` in the tool. To use another, write a JSON file with the same schema (`openua.por-encounter-manifest`, `schema_version` 1) and pass it with `--manifest`. Unknown keys, bad counts, bad ids and missing evidence are refused.

## Tests

`python -m pytest tests/test_por_encounter_events.py -q -p no:cacheprovider` gives 64 passed, 2 skipped without the retail variables. With `OPENUA_POR_INSTALL` and `OPENUA_FRUA_DOS` set it gives 66 passed. (T12.21 added 14 synthetic tests: the `also_por_cells` hooks and replacements, the refusals, the slice manifest, and the loss lines.)

## T12.21: one fight on every value-129 cell (the slice manifest)

The continuous walk on the original (docs/por-route-live.md, T12.16) entered PoR (13, 1) first. The value-129 text showed there and the combat screen opened on the dismiss key. (11, 0) was not reached on that walk. So the orc fight is now one combat event hooked on all six value-129 cells of area 10.

- **Manifest key.** An encounter may list `also_por_cells`: further PoR cells of the same fight. Each cell gets the same hook byte (event index + 1). Validation: each cell is [x, y] in 0..255, no cell is listed twice, and no cell is used by another encounter. Keys other than `por_cell` and `also_por_cells` are still refused. The default manifest has no such key, so the standalone run is unchanged in its encounters.
- **SLICE_MANIFEST** (`pe.SLICE_MANIFEST`, built from DEFAULT_MANIFEST): the orc encounter id is `orc-129`, its `por_cell` is (13, 1) (the walked cell), and `also_por_cells` is (11, 0), (12, 0), (13, 0), (11, 1), (12, 1). The count stays 4 (observed lower bound). The kobold fight at (7, 0) is unchanged. Two evidence items are added: the walk's screenshots `data/work/por-route-live/run1/s082-up.png` (the value-129 text on entering (13, 1)) and `s083-enter.png` (the combat screen after the dismiss key).
- **Labels.** Only (13, 1) was walked. The other five value-129 cells are a **hypothesis**: the same value carries the same message and the same fight. The loss report says so for the encounter. The sidecar's value-129 cells are the six cells listed above, from the observed table.
- **Replacement.** The value-129 message (intro text, one line) is replaced on every listed cell, as the existing rule requires per cell. Its event is byte-identical and fires on no cell now. `replaced` (the first replaced hook, as before) and `replaced_hooks` (one per cell) are both in the record; `still_hooked` gives the cells the replaced message still fires on (0 here).
- **Repeated fights.** The event fires on each of its six cells on every entry. PoR's behaviour after the first fight is not established. The once-only bit (ev[1] bit 0, which `geo.set_combat` takes as `once_only`) is left **off**: its meaning is not evidenced in `docs/por-frua-event-examples.md` (the bit 2 note there is a different bit, and the once-only setting is described only as "set in data") or in `src/engine`. So repeated fights are a stated limit, not a fix.
- **Pure function.** `pe.run(..., manifest_doc=...)` takes an in-code manifest. `pe.load_manifest(path, doc)` returns it with the label "built-in SLICE_MANIFEST". The slice build passes `manifest_doc=pe.SLICE_MANIFEST`.

## T12.21: random encounters (loss report)

A new line in the general loss report, in every encounter report: "Random encounters: observed on plane-2 value 0 cells (goblins, kobolds); not converted; trigger, odds and monster lists not established." Source: the walk's random-encounter screens (`docs/por-route-live.md`: the goblin fight at (14, 7), the kobold fight at (13, 7), both value 0, both fled with `f`). Nothing about them is converted.

## T12.21: the standalone output

The default run (`--design ... --out ...`, the `DEFAULT_MANIFEST`) differs from the earlier `run2` in: the random-encounter loss line; the replaced-hook line now says how many other cells the message still fires on (for example "5 other cell(s)" where run2 said "its other cells"); and the JSON gained `por_cells`, `frua_cells`, `replaced_hooks` and `hooks.replaced` as a flat list of replaced hooks. The hook bytes, the events and the strings are unchanged (the GEO SHA-256 `geo_sha256_after` equals run2's). The evidence hash of `docs/por-conversion-plan.md` differs from run2's because that document has changed since run2; the tool hashes it as it is now.
