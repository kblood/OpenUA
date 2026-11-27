# Pool of Radiance slice: scripted route through the assembled design (T12.15)

**Status: SCRIPTED ROUTE, structural only. `playable: false`. Not run.** Nothing here started DOSBox-X, OpenUA, the 68k engine or any emulator; the key lists are for the orchestrator to run in the original PoR and in the original DOS FRUA engine. The structural checks pass (14 of 14), which says the route is consistent with the design's bytes and the observed sidecar, not that either game does what the route says.

Tool: [`tools/por_slice_route.py`](../tools/por_slice_route.py). Tests: [`tests/test_por_slice_route.py`](../tests/test_por_slice_route.py) (24 pass: 20 synthetic, 4 real-data). Run:

```
python tools/por_slice_route.py --design data/work/por-slice/run1/final/PORSLICE.DSN --out data/work/por-slice-route/run1
```

Output (git-ignored, under `data/`): `data/work/por-slice-route/run1/route.json` (every step), `route.md` (every step as a table, the checks, the not-converted list), and `keys/` (one key file per segment, for both harnesses). The design is read only. The evidence is the observed-events sidecar `data/work/por-observed-events/area2-b20-start-screens-pics/observed-events.json` (read only). `run1` was regenerated several times in this session while the tool was corrected (numbering, arrival-text check, wording, the H-entry flag); the folder holds the last run's outputs, and `build()` is deterministic (`test_real_build_is_deterministic`, which compares two in-process builds; no second run folder was written).

> **T12.21 corrected the route.** The section "T12.21: the corrected route" below is current. The route A table and the H-entry test in the sections after it describe run1 (the earlier design, with 128 cells as per-cell messages and the orc fight on (11, 0)); they are kept as a record, and route B is unchanged in its design. Where they disagree, the T12.21 section wins.

## T12.21: the corrected route (current)

Tool: the same `tools/por_slice_route.py`, rewritten for the corrected design. Run (new folder, read only on the design):

```
python tools/por_slice_route.py --design data/work/por-slice/run-corrected-sets/final/PORSLICE.DSN --out data/work/por-slice-route/run-corrected
```

Output (git-ignored): `data/work/por-slice-route/run-corrected/` (`route.json`, `route.md`, `keys/`). `run1` is kept as it was. Result: **19 of 19 checks pass**; `playable: false`; not run.

### Route A (main), corrected

Route A no longer visits any value-128 cell as a message, and it no longer stops on a message: it walks the east gateway, the west return, and then fights on the first value-129 cell.

| segment | goal | start (PoR) | end (PoR) | moves | keys (design / PoR) | fires |
|---|---|---|---|---:|---:|---|
| A1 | the east gateway, entered facing E | (15,4) W | (15,4) E, transfer to area 11 | 4 | 4 / 5 | passage 19; arrival text id 18 (the gateway line, area 10 table) |
| A2 | the west return, entered facing W | (0,4) E (landing) | (0,4) W, transfer to area 10 | 4 | 4 / 3 | passage 0; arrival text id 5 (the slums line, area 11 table) |
| A3 | the first value-129 cell (any of the six; the fight ends the run) | (15,4) W (landing) | (13,1) W | 25 | 25 / 25 | combat 17 (ORC, encounter `orc-129`, intro text id 2) |

- **Value 128 expects nothing.** The six route steps on the 16 value-128 cells fire nothing (`value-128-cells-expect-nothing`). The design has no hook on any of them (`area-entry-unhooked`). Route A fires no message at all (`route-A-no-message`).
- **The fight is the first value-129 cell, last.** The route's first entry into a value-129 cell is (13,1), the fight is its last record (`orc-first-value-129-cell`), and the end cell is the cell the continuous walk entered first (`orc-cell-is-the-observed-walk`).
- **The slums text on the west return.** The return lands on PoR (15,4) facing W, and the arrival text (id 5 in area 11's table) starts with the observed slums quote (`arrival-text-return`). Label: observed on re-entry; the area-entry reading is a hypothesis.
- **The gateway.** The east gateway fires into area 11, the return into area 10 (`gateway-east`); the arrival text reads the observed gateway quote (`arrival-text-quote`); no arrival fires (`arrivals-no-fire`).
- **Replay.** Each key list reproduces its states and firings on the model (`route-keys-replay`, 4 segments, 4 ok). Route B still reaches the kobold cell (7, 0) after 2 class-15 crossings (`route-B-reaches-kobold`; D8).

The PoR key lists: A1 is `up left left up` plus one more `up` (the step off the map); A2 is `left left up` (observed, the return path of docs/por-transition-live.md); A3 is the design list (25 keys). Key files are in `data/work/por-slice-route/run-corrected/keys/`.

### How the checks were made different (T12.21)

- **Sidecar by text.** The design holds 17 observed message events; the sidecar holds 18 (value 128 is the 18th). The sidecar's events are matched to the design by text and length (`map_sidecar`), not by index. Value 128 is the one sidecar event with no design event (`sidecar-matches-design`: 17 matched, 1 area-entry).
- **Encounters from the slice manifest.** `encounter_cells` reads `pe.SLICE_MANIFEST`: the orc fight is one combat event on six cells (`orc-129`), the kobold on one.
- **Arrival text by source area.** `arrival_of` reads a passage's ev[10..11] from its own area's string table, the way the slice writes it.
- **Tests.** `tests/test_por_slice_route.py`: 31 pass (no retail variables needed; the real-data tests read `data/work/por-slice/run-corrected-sets/final` and skip when it is absent). Seven synthetic tests are new: a synthetic corrected slice passes every check; a value-128 hook fails `area-entry-unhooked` (two cases); the sidecar mapping (match, area-entry, ambiguous, unmatched, length); the arrival text reader; the encounter cells. The real-data test of route A now asserts the (13,1) fight, no message, and the slums arrival text.

### Not converted (T12.21 changes to the list)

- Value 128: no per-cell hook in the slice; the text is the west return's arrival text only (observed on re-entry; the area-entry reading is a hypothesis; a one-time or flag-gated per-cell message is not excluded).
- Orc: the five value-129 cells other than (13,1) are a hypothesis (same value, same text). Repeated fights: not established (once-only left off).
- Random encounters on value 0 cells (goblins, kobolds): not converted; trigger, odds and monster lists not established.

### Still not established (T12.21)

- That the engine shows the slums and gateway arrival texts, or that the fights fire on the other five cells.
- Whether the design's key semantics for `up` and `left` in FRUA match PoR (D10), the kobold route (D8), and every runtime fact, as before.

Builds on: [por-slice-build.md](por-slice-build.md) (the design), [por-transition-live.md](por-transition-live.md) (the observed gateway, both ways), [por-transition-events.md](por-transition-events.md) (the passages and the one-step-early reading), [por-observed-events.md](por-observed-events.md) (the message events), [por-encounter-events.md](por-encounter-events.md) (the two fights), [por-frua-dos.md](por-frua-dos.md) (the DOS harness), [por-conversion-plan.md](por-conversion-plan.md) (M5 and M6).

## The question

M6's gate needs "a documented playable route through the claimed content; an honest list of what is not converted". M5's gate needs the M4 slice's events to behave as in the original on a scripted route. This note makes the route: one walk through the slice that fires observed message events, the orc fight, the east gateway into area 11 and the return, with the fights last, and records for every step what the design does and what the original was observed to do.

## Method (what the tool does)

- **Walls.** A step needs both sides of an edge passable. A wall byte is passable under `por_map._passable_unconditionally` (slot 0 or door 1). Class 15 (the Blocked-menu edge: door 2 or 3) is blocked, except in route B, which pays a large cost and records each crossing. An asymmetric edge is blocked.
- **Keys.** `left` turns 90 degrees anticlockwise (W, S, E, N, W). `up` steps forward. The PoR keys are observed ([por-transition-live.md](por-transition-live.md): `left, left, up` from (15,4) facing W reaches the gateway). The engine's own arrow-key table says the same (`src/engine/boot.c`, the scancode switch at lines 24194 to 24197: Up forward, Left turn left). **The DOS FRUA key semantics are not read here** (see the not-established list).
- **Search.** Dijkstra over (cell, facing), so turns are keys. A message cell costs a little extra, so a walk avoids firing one when it can. A passage or combat cell may only end a segment, so a walk cannot end a run by accident.
- **Replay.** Every key list is replayed on the same model: each `up` must land on the recorded cell and facing and fire the recorded event, and each segment must end on its goal.
- **Coordinates.** PoR (x, y) is FRUA (col = y, row = x). N is y-1, E is x+1, S is y+1, W is x-1 (the one-route transpose fit, as elsewhere).

## The route

Route A is the main route. It reaches the orc cell last, because a fight ends the run (T2.28: the recovery keys did not leave the orc combat screen). Route B reaches the kobold cell, which the walk rule cannot reach (see below).

| segment | area | goal | start (PoR) | end (PoR) | moves | keys: design / PoR | fires on the goal | other fires (flagged) |
|---|---:|---|---|---|---:|---:|---|---|
| A1 | 10 | value-128 message cell (14,2) | (15,4) W | (14,2) E | 21 | 22 / 22 | message 128 (1 line) | none |
| A2 | 10 | value-128 message cell (15,2) | (14,2) E | (15,2) E | 1 | 2 / 2 | message 128 | none |
| A3 | 10 | east gateway, entered facing E | (15,2) E | (15,4) E, then transfer | 20 | 21 / 22 | passage 20 to area 11 | message 128 at (14,2) again |
| A4 | 11 | west return, entered facing W | (0,4) E (landing) | (0,4) W, then transfer | 4 | 4 / 3 | passage 0 to area 10 | none |
| A5 | 10 | value-128 message cell (10,2) | (15,4) W (landing) | (10,2) W | 21 | 22 / 22 | message 128 | none |
| A6 | 10 | orc fight cell (11,0), **last** | (10,2) W | (11,0) N | 16 | 21 / 21 | combat 18 (ORC) | message 128 at (14,2) and (14,1); message 129 at (13,1), (12,1), (11,1) |
| **A total** | | | | | **83** | **92 / 92** | | 6 unintended (1 + 5) |
| B1 | 10 | kobold fight cell (7,0), **last**; crosses 2 class-15 edges | (15,4) W | (7,0) E | 48 | 53 / 53 | combat 19 (KOBOLD) | message 128 (10,2), (9,2); 132 at (6,3); 133 at (6,2), (5,2) |

Setup, before A1: PoR `l, a` (the retail save A load, as in [por-transition-live.md](por-transition-live.md)). FRUA: no setup keys; how the DOS game selects `PORSLICE.DSN` is unknown ([por-frua-dos.md](por-frua-dos.md), unknown 2).

**The gateway (A3 to A4).** In the design the east passage is the start cell's own hook, and it fires when the party enters (15,4) facing E from (14,4). So the design's gateway is `up` from (14,4), while PoR's is `up` from (15,4) onto the map edge. The PoR key list is the design list plus one `up`. The return is the reverse: the design's landing (0,4) is the passage cell itself, so the design needs `up, left, left, up`, and PoR needs `left, left, up` (observed).

**Message firings in A, and the H-entry test.** Three intended firings, on three distinct value-128 cells: (14,2), (15,2), (10,2). Value 128 is the text "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN", which reads like an area-entry text. Plan T3.16 and T3.17 (a live run on GEO1/18) found that the first step after a fresh entry showed the entry text, and later 128 cells showed none. The observed-events sidecar's value-128 cells come from per-cell reload runs, and every reload is a fresh entry, so those runs cannot tell a cell's own text from the entry text. Two readings predict different things for route A:

- **per-cell:** the 128 text appears on (14,2), (15,2) and (10,2) in the continuous run.
- **H-entry:** no 128 text on those cells, because the continuous run from the save is not a fresh entry.

Route A is therefore a test of H-entry, not a confirmed walk. Its three 128 steps are flagged `h-entry-test` in `route.md`. The return to (15,4) does show the 128 text in PoR ([por-transition-live.md](por-transition-live.md), 07-after), which fits H-entry (a fresh entry of area 10); the design does not write that. Under the walk rule, value 129 is the only other message reachable, and it is on the orc approach. So the least certain observation in route A is the text at the 128 cells. The requirement of "at least 3 observed message events" is met by three value-128 cells (the H-entry test) plus the value-129 approach; the distinct design events are 1 (value 128) and 2 (value 129).

The route also fires value 128 again at (14,2) (A3) and at (14,1) (A6), and value 129 three times on the orc approach (13,1), (12,1), (11,1). Under the walk rule the orc cell (11,0) is entered only from (11,1) or (12,0), and both are value 129 in the design, so the approach always fires the 129 text. Under the walk rule the north-east pocket (the value-128 cells (14..15, 0..3) and the value-129 cells (11..13, 0..1)) has one exit, (14,2) W to (13,2), which is why (14,2) fires twice. Those are walls, not search order: the search penalty did not avoid them because there is no alternative.

The distinct design events in route A's message firings are 1 (value 128) and 2 (value 129). The requirement of "at least three observed message events" is met by three intended firings on three cells, not by three events.

### Key lists

The harnesses take the keys as names (`left`, `up`, `enter`, and `l`, `a` for the PoR load). Files, one line of space-separated keys each, in `data/work/por-slice-route/run1/keys/`:

- `setup.por.txt`: `l a`. `setup.frua.txt`: empty.
- Per segment: `A1.design.txt`, `A1.por.txt`, ... `A6.*`, `B1.*`. The `.por` file is the PoR list (differs from the design list in A3 and A4 only).
- `route-A.design.txt` and `route-A.por.txt`: all of A in order (92 keys each).

The route-A design list, in order:

```
up left up up up left left left up left left left up up up up up left left left up enter
up enter
left left up enter up left up up up up up left up left up up up left left left up
up left left up
up left up up up left left left up left left left up up up up up left up up up enter
left left up up up up enter left up enter left up enter up enter up enter left left left up
```

PoR A3 is the design A3 list plus one `up`; PoR A4 is `left left up`.

## Not converted (the claimed content: the M4 slice)

| category | item | what is missing |
|---|---|---|
| monsters | the two combat events (PoR (11,0), (7,0)) | group counts are lower bounds (ORC 4, KOBOLD 12); stats, pictures, positions, treasure and composition are not converted |
| menus | the temple YES/NO (value 135, PoR (1,3)) | the design holds a plain message; the question and both answers are not converted |
| menus | press-return bars | the design pauses after each line (confirm mask 0x1f); the FRUA dismiss key is not established |
| text | the slums text on the return to PoR (15,4) | not reproduced: the design's (15,4) is the passage, with no message |
| text | the gateway arrival text | written as the passage's arrival text (id 19, area 10 table, LE in bytes 10 to 11); whether the engine shows it is not run |
| scripts | ECL logic (triggers, branches, variables, monsters' turns) | only the observed message texts are converted; 9.3 % of walked instructions are translated, 90.2 % unsupported ([por-opcode-coverage.md](por-opcode-coverage.md)) |
| pictures | event pictures | the observed picture hints (10 events) are not bound |
| art | wall art | automatic manifest suggestions, not visually verified ([por-slice-build.md](por-slice-build.md)) |
| transitions | the other edges and areas | the N and S edges and the other passages are absent; only the east and west gateway exist |
| encounters | the kobold fight on route A | not reachable under the walk rule (route B only) |
| text | values 140, 143, 147, 149 and the uncounted cells of 146 | no event, or the value's cells beyond the walked ones (sidecar) |
| state | clock, experience, treasure, quest flags, party | not converted |
| sound | message and combat sound bytes | not converted (written as 0) |
| repeat | once-only and repeat | every converted event fires on every entry; PoR behaviour not established |

## Differences between PoR and FRUA movement and triggering

The tool's `DIFFERENCES` list has the same twelve items, each with its source.

- **D1 one step early.** The design fires the passage on entering the edge cell; PoR fires on the step off the map ([por-transition-events.md](por-transition-events.md), H1; not verified).
- **D2 one extra `up`** at the gateway (design) and at the return (design: `up` off the landing first).
- **D3 the facing gate.** The design fires only when entering facing the step direction. PoR's facing behaviour was observed only for E and W on row 4.
- **D4 the start cell** is a passage cell in the design; in PoR it is an ordinary cell.
- **D5 arrival text** is written in the design, observed in PoR; the design's display is not run.
- **D6 encounter flags.** The screen-class note reports that value 128 has 2 after-screens showing the encounter command bar, and value 129 has 16 after-screens in combat. Which cells, is not established. A PoR walk could end early at one of them; the design does not.
- **D7 message sharing.** One event per value, on every cell of the value (shared mode). Whether the engine takes many hooks on one event is not established ([por-observed-events.md](por-observed-events.md), Doubt 3).
- **D8 class-15 edges.** PoR's locked door gives the Bash/pick menu ([por_map.py](../tools/por_map.py), `RULE_EVIDENCE` "locked"); FRUA's behaviour is not established.
- **D9 once-only and repeat.** Not established in PoR.
- **D10 keys.** PoR: `left` turns left, `up` steps forward (observed). The engine's table agrees. The DOS FRUA uses the same key names: assumed, not shown.
- **D11 map edge.** The design has no cell off the grid, so a walk never steps off it.
- **D12 wall rule.** The walk uses por_map's unconditional rule. PoR's rule for other classes and edge cells is not observed.

## Established

- The design's bytes give the start (PoR (15,4) facing W), the 18 observed message events (slot, text id and length agree with the sidecar), the two combat events on the manifest cells, the east and west passages with their facing gates, and the arrival text (id 19, starts with the observed gateway quote).
- Under the stated walk rule, route A is reachable: 67 cells are reachable from the start; the orc cell is among them; the kobold cell is not.
- Every key list reaches the recorded states and events on the model (the 7 segments of routes A and B: 7 pass). No route-A step crosses a class-15 edge. The combat is the route's last record.
- The arrivals (start and both landings) do not fire under the facing gate.
- The PoR gateway and return key sequences are observed ([por-transition-live.md](por-transition-live.md), run1).
- The orc fight reached a combat screen after the value-129 text (T2.28, run `ev-t228p`).

## Not established

- That OpenUA or the DOS FRUA engine loads this design, places the party at (15,4), and runs any of these events. `playable: false`; nothing was run.
- That the design's walk matches the PoR walk cell by cell. The walls are assumed to mean the same in both (D12). **The sidecar's "walked" cells are not map walks**: each was probed by a reload, a poked approach pose and one step ([por-text-other-areas-study.md](por-text-other-areas-study.md), the per-cell probe). So no PoR run has walked route A.
- Whether value 128 is a per-cell event or the area-entry text. Plan T3.16 and T3.17 favour the entry reading on GEO1/18 (one live run, six cells); the reload runs that gave the 16 value-128 cells cannot separate the two. Route A's continuous run from the save is the test.
- That a message or a passage fires on entry in the engine ([por-transition-events.md](por-transition-events.md) H1; [por-observed-events.md](por-observed-events.md), Doubt 2).
- Whether value-128 or value-129 cells start an encounter in PoR, and which cells (D6).
- The FRUA key for dismissing a message, and whether the DOS engine reads `left` and `up` as PoR does (D10).
- Route B: the class-15 edges, in either game (D8).
- Once-only and repeat behaviour, including the second value-128 firing at (14,2) in one run (D9). T2.28 and T2.27b (`docs/por-conversion-plan.md`) describe value 128 as not repeating and firing once across cells; neither records several 128 cells in one continuous run.

## Found, not fixed

1. **The kobold cell conflicts with the walls.** The design reaches PoR (7,0) only through class-15 edges, but [por-encounter-events.md](por-encounter-events.md) records a PoR run (`ev-full2`) that stepped onto (7,0), and the sidecar lists (7,0), (8,0), (7,1), (8,1) as value 134's cells. If that run used the probe's pose poke, it does not show a walk to (7,0); the note does not say how the party got there. Either the probe's entry bypassed the walls, the class-15 reading is wrong for this pocket, or the walk rule is too strict here. Not settled. A PoR check (for example a walk from the start toward (7,0) that stops at the first class-15 edge) would settle which.
2. **The arrival text's string table is described two ways.** [por-transition-events.md](por-transition-events.md) E6 says the arrival text is read from the source area's table; [por-slice-build.md](por-slice-build.md) says it is read from the area's table before the level load and writes it into area 10. The design follows the slice build. Not resolved.
3. **"Walked" means a probe entry** in the observed-events sidecar and in the observed-events doc. The name invites reading it as a map walk; the route's evidence strings now say "probe entry".
4. **The tool imports `por_map._passable_unconditionally`**, a private name, to reuse the passability rule. It works; a public name would be safer.
5. **Value 128 may be the wrong model in the observed-events design.** That design hooks value 128 on 16 cells as per-cell messages. If the text is the area-entry text (H-entry), those 16 hooks are wrong: the text would show on a fresh entry of area 10 (the start after a load, and the return), not on the cells. `tools/por_observed_events.py` and its sidecar were not edited here. The route's flags point at the cells, and the H-entry test in route A is the check the orchestrator can run.
6. **Repeat firings of value 128.** T2.28 says the 128 event "does not repeat", and T2.27b says it "fires once across cells" (`docs/por-conversion-plan.md`). The methods behind those notes are not read here, and neither records several 128 cells in one continuous run. Route A fires 128 at (14,2) twice in one run, which those notes may not cover. Not settled.

## Files

- `tools/por_slice_route.py` (new): the route search, replay, checks and outputs. Imports `geo`, `por_map`, `por_slice_build`, `por_encounter_events`.
- `tests/test_por_slice_route.py` (new): 24 tests (20 synthetic, 4 real-data; the real-data tests read the final design and the sidecar, and skip if either is missing). Run: `python -m pytest tests/test_por_slice_route.py -q -p no:cacheprovider`.
- `docs/por-slice-route.md` (new): this note.
- Outputs (git-ignored, under `data/`): `data/work/por-slice-route/run1/` (`route.json`, `route.md`, `keys/`).

`playable: false`.
