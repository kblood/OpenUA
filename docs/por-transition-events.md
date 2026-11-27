# Pool of Radiance transition → FRUA passage events (T12.6b)

**Status: GENERATOR AND STATIC CHECKS ONLY. `playable: false`.** Nothing here was run in OpenUA, the 68k
engine or an emulator (no DOSBox-X, Hatari or amiberry was started). The transition is observed (one live
run, both directions). The FRUA mapping is a hypothesis, and so is the trigger geometry it relies on.
Date: 2026-11-25.

Files:
- [tools/por_transition_events.py](../tools/por_transition_events.py): the generator and its checks.
- [tests/test_por_transition_events.py](../tests/test_por_transition_events.py): 25 tests. All but one are synthetic; the one real-data test skips when the run-events design is not on disk.
- This document.

Evidence it builds on: [por-transition-live.md](por-transition-live.md) (observed), [por-frua-event-examples.md](por-frua-event-examples.md) (the transfer recipe), [por_game_module.py](../tools/por_game_module.py) (MODULE_TABLE, the start placement), [geo-format.md](geo-format.md), and [por-frua-event-hook.md](por-frua-event-hook.md) (E7: when a hook fires).

## 1. What was run

```
python -m pytest tests/test_por_transition_events.py -q -p no:cacheprovider
python tools/por_transition_events.py --out data/work/por-transition-events/run1
python tools/por_transition_events.py --out data/work/por-transition-events/run2     # repeat
```

- Test result: **25 passed** (real-data test included; not skipped), in about 2 to 3 seconds.
- Real run 1: **exit 0, verdict pass, playable false**. Checks: all 18 pass, none not-claimed, none failed.
- Real run 2 (repeat, same input): `transition-events.json`, `transition-events.md`, `GEO010.DAT` and
  `GEO011.DAT` are byte-identical to run 1. The JSON records the design folder name only, not the `--out`
  folder, so the two runs match.
- Input: `data/work/por-game-module/run-events/PORGAME.DSN` (read only). Output: `data/work/por-transition-events/run1/`
  (git-ignored). Of the 30 files in the design, 28 are byte-identical in the output; only `GEO010.DAT` (area 10)
  and `GEO011.DAT` (area 11) changed.

## 2. The transitions and the mapping

The observed live run, from [por-transition-live.md](por-transition-live.md):

| step | from (PoR) | lands (PoR) | facing | text on the screen after |
|---|---|---|---|---|
| E | GEO2/20 (15,4) | GEO3/0 (0,4) | E kept | gateway text |
| W | GEO3/0 (0,4) | GEO2/20 (15,4) | W kept | slums text |

Area numbers come from `por_game_module.MODULE_TABLE`, re-read by the tool (`area_for(2,20) == 10`,
`area_for(3,0) == 11`). The placement is the one `por_game_module` uses for the start: PoR (x, y) →
FRUA (col = y, row = x), facing codes N0 E2 S4 W6 unchanged.

The tool writes two passage events (type 11, `tools/geo.py set_passage` with the facing condition):

| | east | west |
|---|---|---|
| source area and cell (col, row) | 10, (4, 15) | 11, (4, 0) |
| event index, hook byte | 18, 19 | 0, 1 |
| condition (ev[1]) and mask (ev[2]) | type 8, `0x40`; mask `0x02` (facing E) | type 8, `0x40`; mask `0x08` (facing W) |
| destination area and landing (col, row) | 11, (4, 0) | 10, (4, 15) |
| landing facing | E (2) | W (6) |

Both source cells were unhooked in the module, and both landing cells were unhooked; the other observed
message hooks in area 10 sit on other cells (§4).

## 3. Why this mapping: the loop analysis

FRUA hooks a cell, and an event fires when the party **enters** a hooked cell. Its landing cell also runs
its event on fresh entry (`src/engine/boot.c` L4b56, 5135–5191, as read in E7 of
[por-frua-event-hook.md](por-frua-event-hook.md)). PoR fires when the party **steps off** the edge. There is
no FRUA cell off the map, so each passage sits on the PoR edge cell, and that gives three hazards:

1. **Immediate bounce.** The landing of each passage is the source of the other. Without a guard, the
   party arrives in area 11 on (4,0), that cell's passage fires, the party goes back to area 10 on (4,15),
   and so on without end.
2. **Start fires on placement.** The start is (4,15) in area 10, the east source. Fresh entry runs the
   landing's event, so an unguarded east passage transfers the party on load.
3. **Facing is the only discriminator.** The landing keeps the facing of the step (PoR "facing kept"). The
   return passage needs the opposite facing.

**Chosen: a facing gate (condition type 8) on each passage, with the mask of its step direction.** The
engine's own bit map, `boot.c` l694e case 8 (4369–4382): facing 0 → bit 0 (N), 2 → bit 1 (E), 4 → bit 2 (S),
6 → bit 3 (W). So:
- The east passage fires only when the party faces E (mask `0x02`). It lands in area 11 facing E. The west
  passage (mask `0x08`) does not fire on that arrival.
- The west passage fires only when facing W (mask `0x08`). It lands in area 10 facing W. The east passage
  (mask `0x02`) does not fire there.
- The start is facing W, so the east passage does not fire on placement.

The gate is static-checked on the written bytes, not just argued: every arrival (both landings and the start
cell) is evaluated with the engine's rule, and a transfer that would fire there is a refusal. The report
shows all three arrivals as `fires: no`.

**Refused by name:** gate `always` (no facing condition). Each landing would fire its partner on arrival,
and the east passage would fire on placement at the start. `validate_manifest` refuses it, and a landing
that already holds an ungated passage is refused by `apply_transitions` (tested).

**Real precedent for the gate (read only):** across the install's 27 GEO files (HEIRS.DSN and TUTORIAL.DSN),
5 hooked cells carry a passage event (type 11 or 34) with condition 8 and mask 4 (S). So a facing-gated
passage on a hooked cell is in shipped SSI data, though none of them is this pair.

**Rejected alternatives:**
- Ungated pair: loops (above).
- One-way (east only): does not reproduce the return the live run shows.
- Hook one cell inside the edge: fires a step early again and does not avoid the bounce; less faithful.

## 4. Established, Hypothesis, and what is not established

Labels: **observed** (the live run), **code** (the engine source, read, not run), **doc** (a repo document),
**census** (the real install, read only), **data** (the design bytes), **hypothesis** (not shown).

### Established

- **E1 observed.** Step E from GEO2/20 (15,4) facing E puts the party on GEO3/0 (0,4) facing E. Step W from
  GEO3/0 (0,4) facing W puts it on GEO2/20 (15,4) facing W. No prompt. The clock did not move. One run.
- **E2 code.** A passage's landing facing is set from `ev[7] & 12 >> 1` before the new level loads
  (`boot.c` 51713), so the arrival facing is the one the gate sees.
- **E3 code.** Condition 8 tests the party facing bit (`boot.c` 4369–4382, bits as in §3). If the play mode
  byte (-27990) is not 4 the gate passes unconditionally (`else result = 1`, 4382).
- **E4 code.** Dungeon fresh entry sets mode 4 for levels ≥ 5 before it runs the landing's event
  (`boot.c` 5135–5138, L4b0e). Areas 10 and 11 are dungeon levels, so the gate is live on arrival.
- **E5 code and census.** A direct landing reads its column from `ev[8]` and its row from `ev[9]`, the census
  placement (135 of 135 direct landings fit the bounds, [por-frua-event-examples.md](por-frua-event-examples.md) §7(b)).
  The tool writes `set_passage(x = row, y = col)`, and `passages-read-back` confirms it.
- **E6 code.** `ev[10]` is an arrival text word. `l5676` reads it before the level load (`boot.c` 51648) and
  shows it after landing (51720, `ev10nz`).
- **E7 census.** 5 hooked passage cells with condition 8 and mask 4 exist in the install (§3).
- **E8 data.** In the run-events design the source and landing cells are unhooked, and every shared edge on the
  walk-in is zero (`approach-open`). The walls, zone and flag bits of all 512 cells are unchanged, the string
  tables are unchanged, and every existing event slot is byte-identical.
- **E9 doc.** PoR facing codes equal the engine's compass codes (N0 E2 S4 W6), so `facing kept` is written as
  the same number (`por_to_frua.py` FACINGS, the comment that they are the engine's direction codes).

### Hypothesis (not shown)

- **H1 trigger geometry.** The event fires when the party enters the edge cell from the inside, facing the
  edge. PoR fires when the party steps off the edge. So the FRUA party is moved one step early and never
  stands on the PoR edge cell. This is the main difference and it is not verified.
- **H2 axes.** x → row, y → col is the one-route transpose fit (`por_game_module` docstring), not independently
  checked. E = row + 1 comes from [coord-audit.md](coord-audit.md) §"What the NAMES say" (index 2 = E gives
  delta (0, +1) on the A, B pair, where B is the row in geo.py's names). Not run.
- **H3 walk-in.** A zero wall byte is open. That wall id 0 means no wall is a reading, not a checked fact.
- **H4 arrival text.** Setting `ev[10]` would show the text on arrival (E6). The tool does not set it (§5).
- **H5 fresh-entry conflict.** `boot.c` L4b56 runs the landing's event on fresh entry, while
  [geo-format.md](geo-format.md) says a passage does not fire on initial placement. Unresolved. The gate is
  safe under both readings: the start is facing W and the east passage wants E.

### Not established

- Whether a transfer hook fires at all in the running engine (E7 is read from code, not run).
- Whether the events run in the order the static model predicts after the first arrival.
- Repeated transfers and multi-step walks after arrival (the live run had one visit each way).
- Whether PoR refuses a step onto the edge cell in another facing. Only E and W, on row 4, were walked.
- Other edges: N and S have no evidence, and the tool refuses them by name.
- The gateway and slums texts: not reproduced (§5).

## 5. Loss report (summary; the full list is in the run's `transition-events.md`)

- **Trigger geometry** (H1): one step early, entry not step-off. Not verified.
- **Facing gate**: the passage fires only when the party enters facing the step direction. Other facings do
  nothing. PoR's behaviour there is not observed.
- **Arrival text not written.** The gateway text (GEO3/0 landing) and the slums text (the return) are not in the
  output. `ev[10]` is 0, and the STRG tables are unchanged. By E6 the arrival text is an `ev[10]` word read from
  the **source** area's string table, so it would sit on the passage itself, pointing into area 10 or 11's STRG.
  `por_game_module` has no observed table for GEO3/0 (it has GEO2/20 and GEO1/18 only), so the gateway text
  is not even in the module's data yet.
- **Slums text not at the arrival cell.** In the module the slums message sits on PoR (15,0)–(15,3), which is
  FRUA (col 0–3, row 15). PoR (15,4), the arrival cell, has no message, so the return is not reproduced there.
- **Confirm prompt**: none, which matches the live run. `set_passage` writes ev[7] with only the facing bits,
  so bits 4 to 7 are zero: the confirm bit 5 and the invert bit 6 (both prompt-only), and bit 4, which on type 11
  makes the engine call `l40b4` (`boot.c` 4807). What `l40b4` does is not established; bit 4 is left 0.
- **Picture** (ev[6]) and **prompt text** (ev[4]): 0. None was observed.
- **Marker landing** (ev[12] bit 0): unused. ev[12] bit 2 and bit 3 (the drow gear scan) are 0.
- **Once-only off**: the passage fires on every entry.
- **One hook per cell.** A message cannot share a passage cell. Its replacement is refused unless the manifest
  says `replaces_message_hook` (the flag is in the tool and tested; no replacement was needed here).
- **Other edge cells** were not walked and are not claimed.

## 6. Checks (run 1)

All 18 checks pass: `geo-parses`, `hdr-unchanged`, `walls-zone-flags-unchanged` (512 cells, 2 areas),
`hooks-exact` (2), `hooks-read-back`, `passages-read-back` (dest area, landing cell with x = row and y = col,
facing, no prompt, no marker, facing condition, not once-only, no chain), `events-preserved` (new slots 18 in area
10 and 0 in area 11 were empty), `strg-unchanged`, `approach-open`, `arrival-no-fire` (3 arrivals), `start-no-fire`,
`apply-repeat-identical`, `module-table-*` (2), `written-matches-verified-10` and `-11`, `other-files-copied`,
`evidence-present` (3 files hashed).

## 7. Found, not fixed

- **boot.c l694e type 8 falls through when the play mode is not 4** (`else result = 1`, 4382). A facing-gated
  passage fired outside mode 4 would fire regardless of facing, which is the loop. Not reachable for levels ≥ 5
  as shown in E4; other paths are not analysed. Not changed (src/engine is read only here).
- **`docs/geo-format.md`'s passage paragraph** says a passage cannot sit on the start tile, which conflicts
  with `boot.c` L4b56 (E7 of [por-frua-event-hook.md](por-frua-event-hook.md)). Not edited (out of scope).
- **`tools/geo.py` `set_passage`** silently zeroes ev[4], ev[6], ev[7] bits 4 to 7, ev[10] and all of ev[12]
  (bit 0 is cleared on purpose: a direct landing).
  [por-frua-event-examples.md](por-frua-event-examples.md) §9 already recorded this and suggested raising. The
  tool relies on the zeroing for the fields listed in §5, and checks what it relies on.
- **The live-run slums text** is on PoR (15,4) in the evidence but in the module's observed table it is on
  (15,0)–(15,3). Either the observed table or the evidence needs a second look. Not changed.
- **The default manifest cites two PNGs under `data/`** (git-ignored, like the encounter tool). A fresh checkout
  without them is refused with the missing path named. The tests use a docs-only manifest.
- **`tools/README.md`, `docs/por-tools-overview.md`, `docs/por-notes-index.md`, `docs/por-evidence-status.md`
  and the conversion plan** were not updated, as instructed. Their entries for this tool are still missing.

## 8. Reproduce

```
python -m pytest tests/test_por_transition_events.py -q -p no:cacheprovider
python tools/por_transition_events.py --out data/work/por-transition-events/run1
python tools/por_transition_events.py --design <design folder> --manifest <file> --out data/work/<new folder>
```

Exit codes: 0 pass; 1 a check failed (the output is still written); 2 refused (nothing written).
