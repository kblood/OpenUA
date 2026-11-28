# Pool of Radiance to OpenUA: conversion summary

**Status: SUMMARY, 2026-11-21. Records no new result. `playable: false`. tier_c: not-run.** Built only from [por-evidence-status.md](por-evidence-status.md), [por-conversion-plan.md](por-conversion-plan.md) and the tool notes they cite. Nothing here has been loaded or played in OpenUA, and no converted module is claimed to run in the game.

The effort reads Pool of Radiance (SSI, DOS) from a read-only retail install and tries to turn one area into an OpenUA design. Each claim is checked in tiers: **Tier A** (structural checks on our own output), **Tier B** (a host renderer matched against captured screens), **Tier C** (the design running in OpenUA on a real or emulated target, which has not been done). For every row of the claims table, see [por-evidence-status.md](por-evidence-status.md). The reading order for the rest is [por-notes-index.md](por-notes-index.md) and [por-tools-overview.md](por-tools-overview.md).

## 1. What exists today

Commands are the ones in the tools overview. `INSTALL` is the retail folder (read only). `OUT` is a new folder under `data/`, which is git-ignored.

1. **Catalogue.** `python tools/por_dax_catalog.py --install INSTALL --out OUT` lists the DAX archives and blocks. `por_ecl_text_catalog` lists the string payloads of the ECL scripts.
2. **Decode the map and art.** GEO blocks give the cells and walls. WALLDEF records map to 8X8D tiles (the wall art). ECL scripts are decoded as a container and a text codec, with no instruction semantics.
3. **Observe the original.** The DOSBox-X harness (section 4) records screens and guest RAM from a save the user made.
4. **Area 2 block 20, Tier A.** `python tools/por_to_frua.py --install INSTALL --area 2 --block 20 --out OUT --start 15,4,6` writes a design folder (`GAME001.DAT`, `GEO<NNN>.DAT`), a loss report and the manifest used. The start is facing 6 (W).
5. **Observed-text events.** `python tools/por_observed_text_table.py --install INSTALL --out OUT` derives the value-to-text table. Then `python tools/por_observed_events.py --install INSTALL [--table FILE] [--sharing shared|per-cell] --start 15,4,6 --out OUT` builds the design with observed-only message events. The default shared mode gives 18 events and hooks 141 of 158 nonzero cells. Per-cell mode gives 100 events and hooks 100 of 141 eligible cells. Both pass Tier A.
6. **Host view renderer (Tier B).** `python tools/por_render_view.py --install INSTALL [--area AREA] --wd-set1 N --wd-set2 N [...]` draws the first-person view. The option list is shortened here; see its `--help`. It matches 820 of 820 captured views (a fit, see section 2).
7. **Handoff pack.** `python tools/por_handoff_pack.py --design DESIGN --out OUT [--views VIEWS] [--route ROUTE] [--observed-events DIR ...]` copies one design, the event folders and the loss reports. It writes `CHECKLIST-TIER-C.md` (14 steps) and always states `tier_c: not-run`. No separate handoff-pack note exists; the pack is described in [por-observed-events.md](por-observed-events.md) and [por-frua-event-hook.md](por-frua-event-hook.md).
8. **Orientation check.** `python -I tools/por_orientation_check.py` reads only this repository and checks the placement transform against the documented FRUA convention.

## 2. What is verified and what is a hypothesis

Labels are those of [por-evidence-status.md](por-evidence-status.md). Each bullet names the strongest label the evidence supports.

- **`verified-on-original`**: the harness loads a user-made slot-1 state and reads the screen and guest RAM without the code word. Two runs gave identical VGA dumps. ([por-runtime-harness.md](por-runtime-harness.md); evidence row 1)
- **`verified-on-original`**: on ECL2/20, the plane-2 byte of a GEO cell selects which event text appears. This is 28 cells in one run, and the joined runs give 19 values with a specific string. ([por-observed-text-table.md](por-observed-text-table.md); rows 27, 37)
- **`verified-on-original`**: 22 on-screen strings from one ECL2/20 block are reproduced byte for byte from the DAX data. The 20-string gate is met, but the margin is thin, and 2 of the 22 are generic prompts. ECL1/18 gives 4 exact strings, below the gate. ([por-conversion-plan.md](por-conversion-plan.md); rows 9, 10)
- **`verified-on-original`**: a save copy patched to name another area loads that area. This is live for areas 1, 2 and 4; area 5 has not been run. ([por-conversion-plan.md](por-conversion-plan.md); row 26)
- **`reproduced-from-captures`**: the walk rule explains 91-100 % of drawn wall cells on 9 maps, and the renderer reproduces 820 of 820 captured views. Both are fits to the captures they were shaped on, not independent predictions. ([por-m2-first-view-analysis.md](por-m2-first-view-analysis.md); rows 2, 5)
- **`self-check`**: the area 2 block 20 design passes its structural checks (14 checks, including a GAME001 and GEO read-back). The 18 observed-only events pass theirs. Nothing was run in OpenUA. ([por-observed-events.md](por-observed-events.md); rows 6, 39)
- **`hypothesis`**: the event hook semantics the converter assumes (cell byte 4 = event index + 1, firing on entry, one event shared by many cells) are read from OpenUA source, not from a run. The source says one shared once-only event fires once for all its cells, which is not verified. ([por-frua-event-hook.md](por-frua-event-hook.md); row 41)
- **`self-check`**: the placement orientation is consistent with the documented FRUA convention. This is conditional on PoR's N label meaning north, which is unverified. A mirrored placement would also pass the structural checks. ([por-frua-orientation.md](por-frua-orientation.md); row 42)
- **`hypothesis`**: the dark-ceiling colour on values 129, 137 and 141 is a lead with no cause. The out-of-sample test agrees on the dark side only. The reading that dark ceilings mark interior or encounter text is **`contradicted`** (row 59). ([por-ceiling-outcomes.md](por-ceiling-outcomes.md); rows 19, 21, 59)
- **`contradicted`** and **`inconclusive`**: the static checks for how the cell byte reaches the ECL text (a direct slot rule, literal compares, a masked compare) are contradicted, and a selector scan is inconclusive. The mechanism is not shown. ([por-ecl-event-dispatch.md](por-ecl-event-dispatch.md); rows 28-32, 36)
- **`hypothesis`**: wall-art option A (map to existing FRUA art, with provenance labels, emit no PoR art) is the study's recommendation. Option B is gated. The plan's T4.1 entry says C, so this is open. ([por-wall-art-delivery.md](por-wall-art-delivery.md); row 24; discrepancy 1)
- **`not-run`**: Tier C, the design running in OpenUA. The handoff pack says `tier_c: not-run`. ([por-evidence-status.md](por-evidence-status.md); row 7)

- **`reproduced-from-captures`** (DOS FRUA, not the original program): in the converted module run in DOS FRUA, PoR's art draws for walls (96-100 % of sampled cells in six areas, 95.8-98.2 % in area 7), the combat room tiles (42 of 43 clean cells match the planar tile), the orc picture, the goblin and portrait event pictures, and the title. The palette of the combat room and the portrait is judged by eye, not measured. ([gfx-port-plan.md](gfx-port-plan.md); [por-conversion-plan.md](por-conversion-plan.md), T15.14-T15.20)

## 3. What is not done, and why

- **Tier C is not run.** It needs OpenUA built and run in an emulator. No Mac data is needed or wanted: DOS FRUA data is enough (ADR-0017), and `frua.prg` compiled on this PC on 2026-11-25 (plan T12.29). It has not been run (plan T12.30). The checklist is in the pack, not executed.
- **The event id to ECL code mapping is unknown.** The 18 events get ids in value order. None is shown to match an id the ECL code uses. ([por-event-conversion-options.md](por-event-conversion-options.md); [por-observed-events.md](por-observed-events.md), "Not established")
- **Combat, conversation and menu events are converted only as first-screen text.** Value 129 opens a combat screen (an orc group, verified on the original). Value 128 showed an encounter bar in one record, and value 134 shows a conversation prompt in one abnormal record (both hypotheses). The screen flags are labels; the design does not reproduce the encounter. ([por-observed-screen-class.md](por-observed-screen-class.md); rows 46-48)
- **Wall art is emitted for the test module only.** PoR walls, the combat room tiles, the orc combat picture, event pictures, one portrait and the title are drawn in DOS FRUA from files the tools build (design-local, and the title in the DOS root). Not done: party and item icons (FRUA has no item-icon slot), sprites, combat sets 2-5, the other monsters in DOS, and any packaging beyond the work copy. OpenUA packaging is design-local (ADR-0011). ([gfx-port-plan.md](gfx-port-plan.md); [por-conversion-plan.md](por-conversion-plan.md), T15.14-T15.20)
- **Monster and item layouts are candidates only.** The 285-byte monster record and the 63-byte item record have fields that are guesses. Only the item type has any evidence. (rows 22, 23; [por-evidence-status.md](por-evidence-status.md))
- **Text is verified for one ECL2/20 block.** ECL1/18 has 4 strings, below the gate. Other blocks give at most one event each.
- **Open discrepancies** (listed in [por-evidence-status.md](por-evidence-status.md), "Discrepancies"): 18 events built against 19 planned, with value 147's conflict depending on how the "(WHAT DO YOU DO?)" fragments are counted (item 10); the plan's headline that the embedded body "decides the on-screen text" is a hypothesis in the study (item 4); the combat after-screen count for value 129 differs between notes (item 19); and `docs/geo-format.md` says "verified end-to-end in Hatari" with no saved transcript (item 15).

## 4. The live-run harness

1. DOSBox-X runs the retail install through an overlay. The retail files are never written, the overlay is emptied after each run, and the tools stop only the process they started.
2. The user makes the save in slot 1. Backups are kept under `data/work/dosbox-x/states/` ([dosbox-x-savestates.md](dosbox-x-savestates.md)). The slot is loaded by a window message through the menu, and the code word is never automated.
3. Keys are sent as window messages. GameLink keys cannot press DOSBox-X host hotkeys such as F11, and visible mode publishes no GameLink frame, so screenshots come from PrintWindow ([por-runtime-harness.md](por-runtime-harness.md)).
4. The probe is `python tools/por_event_probe.py --out DIR --save a --install INSTALL --cells FILE.json [--slot 1] [--after-keys enter,enter --after-keys-always] [--reload-each-cell] [--extra-poke ADDR:VAL] [--dry-run] [--probe]`. Per cell it approaches, takes a baseline dump, sends `up`, and takes an after-dump. `--extra-poke` is limited to 0x1B4B1 or the GEO buffer 0x3DA10-0x3DE0F, at most four pokes, each read back. Five failed cells in a row stop the run.
5. Lessons. (a) **Stuck prompts:** a door, conversation or combat prompt that the recovery chain cannot leave ends the later cells (`abnormal-stuck`, then `approach-readback`). (b) **Area-entry event:** the first step after a fresh entry runs the entry event (value 128), so `--reload-each-cell` masks each cell's own event. (c) **Abnormal-file naming bug:** failed recovery chains reuse the `abnormal-NN` names, so unnamed files were assigned to the first abnormal record. The reader is fixed (row 66); the writers and the existing folders are not. The probe's docstring still says `--reload-each-cell` and `--extra-poke` are untested live, while the plan logs live runs with them. That wording is open.

## 5. Next steps

1. **Tier C run.** This is the gate for every converter claim. It needs the user's go-ahead (including how the copy check is handled, plan T12.30) and an emulator run of the pack's checklist; the DOS-data build compiles on this PC (T12.29). The plan's other options are to stop at Tier A and B, or to run a DOS-side check only (already done). (plan T4.17)
2. **Wall-art decision.** Choose option A or C, and fix the plan's T4.1 wording to match. This needs the user's decision only; the study recommends A.
3. **Event count.** Decide how value 147's "(WHAT DO YOU DO?)" fragments count, which settles 18 against 19 events. This is an offline re-run of the existing tools and needs no emulator.
4. **One pre-registered event-id test.** Either a static rule on the picture match or a live test of the entry flag (not queued). The live test needs the user's approval and a new poke allow-list entry.
5. **Re-run the open event values.** Values 130-138 on ECL1/18 have no own text yet, and one conversation prompt blocks the sequence. A re-run needs the reader fix in place, prompt-aware recovery, and the user's go-ahead before any DOSBox-X launch.

## Reproduce

```
python -m pytest tests/test_por_conversion_summary.py tests/test_por_notes_index.py -q --no-header -p no:cacheprovider
```

The retail-dependent tools need the `INSTALL` folder. The output folders must be new or empty, and they are git-ignored under `data/`.
