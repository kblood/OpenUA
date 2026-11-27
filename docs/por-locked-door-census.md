# PoR locked-door census (T12.27)

**Status: CENSUS OF FRUA DESIGN EDGE PASSABILITY. NOT A CONVERSION. `playable: false`. `tier_c: not-run`.** The tool reads the passability nibble of every edge in two FRUA design folders and counts them. It runs nothing in the engine. The label "locked door" for passability 2 and 15 is a hypothesis, not a result.

## Purpose

T12.27 asks how plane-3 state 2 in the Pool of Radiance (PoR) conversion becomes a FRUA locked door. The converter writes door state 2 as edge passability 15 by default. Passability 15 is also the textureless blocker. This census shows how the FRUA design GEO files actually use each passability value, so the locked-door question can be checked against real design data. It is read-only: it writes nothing into the designs and changes no passability.

Tool: `tools/por_locked_door_census.py` (tests: `tests/test_por_locked_door_census.py`).

## Command

```
OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" python tools/por_locked_door_census.py --out data/work/por-locked-doors-note
```

Inputs: `HEIRS.DSN` and `TUTORIAL.DSN` under the FRUA install root (the tool's default when `OPENUA_FRUA_DOS` is set; read only). Output: `census.json` and `census.md` under `data/work/por-locked-doors-note/` (git-ignored). Exit code 0. The tool's stdout:

```
designs: 2; areas: 27; in-bounds edges: 51856
passability (primary): 0:32731, 1:15, 2:585, 3:17, 4:17, 5:24, 10:1, 14:14587, 15:3879
shared interior edges: 24726; equal: 23995; differ: 731
wrote C:\Modding\OpenUA\data\work\por-locked-doors-note\census.json and C:\Modding\OpenUA\data\work\por-locked-doors-note\census.md
playable: false (census of design data; nothing was run)
```

## Census numbers

Totals, primary pairing (`coord-audit`, `docs/coord-audit.md` section 3). Copied from `census.md`:

| passability | in-bounds edges | off-map (boundary) edges |
| --: | --: | --: |
| 0 | 32731 | 719 |
| 1 | 15 | 0 |
| 2 | 585 | 1 |
| 3 | 17 | 0 |
| 4 | 17 | 0 |
| 5 | 24 | 0 |
| 10 | 1 | 0 |
| 14 | 14587 | 1259 |
| 15 | 3879 | 425 |

- Shared interior edges: 24726; both sides equal: 23995; differ: 731.
- Shared edges with a door-class side (1..5), primary, low|high: count: 2|2: 289, 0|5: 12, 0|1: 7, 3|3: 7, 2|4: 6, 4|5: 6, 5|14: 6, 1|1: 3, 4|4: 2, 0|3: 1, 3|14: 1, 1|3: 1, 1|4: 1.

**Sensitivity check, transposed pairing.** The tool also runs the transposed neighbour pairing. Its shared-edge agreement is different: both sides equal 14287, differ 10439 (in-bounds passability 2 edges: 585, the same count). The agreement result therefore depends on the axis reading. The primary agreement figures above must not be quoted without this caveat.

Per design and area, the full table is in `data/work/por-locked-doors-note/census.md` (27 areas).

## The door-2 passability option (opt-in)

- `tools/por_to_frua.py --candidate-flag2-passable N` (N = 0..15) is the converter's opt-in candidate. **Default: off**, so door flag 2 is written as passability 15.
- With the option set, the converter writes door flag 2 as passability N for the edges it covers. `tools/por_map.py` names N = 2 as the candidate value (`CANDIDATE_FLAG2_PASSABILITY = 2`).
- The candidate's evidence is one bounded run recorded in [`por-door-flag2-candidate-runtime-20261118.md`](por-door-flag2-candidate-runtime-20261118.md): the candidate behaviour was observed, PoR parity was not established, and the default was not changed.
- The orchestrator checked that the default outputs are unchanged by the option: before and after outputs under `data/work/por-locked-doors` are identical (36 files).

## What is NOT claimed

- No OpenUA engine run. No design was loaded into the engine, no door was opened or blocked, and no movement was observed.
- No claim that passability 2 or 15 is a locked door, a menu door or a secret door. The class labels in the tool are comments, not findings.
- The plan's "wall byte to be checked" for T12.27 is not checked here.
- Plane-3 state 2 to FRUA locked door is not established by this census.
- No retail PoR install was read, and no emulator was started.
- Nothing under `data/` is committed.
