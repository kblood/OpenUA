# Pool of Radiance WALLDEF -> 8X8D mapping gate (slice 8)
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: HYPOTHESIS-GATE-UNVERIFIED. `playable: false`. Binds no tile.**

`tools/por_mapping_gate.py` reads the slice-7 manifest `por_index_relation.json`
(from [`por-index-relation.md`](por-index-relation.md)) and applies a fixed set of hard
gates to each compared reading. It does not reopen the DOS install and does not
compare pixels. A reading passes only if every gate count is zero in both populations.
The tool names a reading only when exactly one passes, and that result is marked
`gate-candidate-unverified`.

## Why gates, not a score

Each gate is a yes/no property a reading must have to be drawable from the blocks that
were loaded. A weighted score would let a large valid count hide a hard failure. The
valid count, the unrouted-zero count and the valid fraction are reported but do not
affect the outcome.

## Gates

| Gate | Reason code (slice 7) | Basis |
| --- | --- | --- |
| G1-in-range | `out-of-range` | An index must name an item of the paired 8X8D block. |
| G2-non-negative | `below-zero` | A negative index names no item. |
| G3-own-bank | `other-set-bank` | The cell routes to a bank whose 8X8D block is not loaded for that record (cok-setS). |
| G4-no-bank-0 | `fixed-bank-0` | **Research assumption**: CoK bank 0 is global UI art (`firstperson-wall-walk-cok.md` 3.2). Not PoR evidence. |

A reading must pass in **both** populations (`all_applicable` and `single_record_blocks`).

## Outcomes

- `unresolved`: no reading passes. The current evidence does not select a mapping.
- `gate-candidate-unverified`: exactly one reading passes. Named only; still unbound.
- `ambiguous`: more than one passes. Nothing is selected.

Exit codes: `0` one gate candidate; `1` unresolved or ambiguous (the report is the
result); `2` refusal (missing, wrong-schema or internally inconsistent manifest; output
location refused).

## Retail run (local GOG DOS install, 2026-11-17)

Input: `data/work/por-index-relation/retail/por_index_relation.json`, sha256
`929336f4...979449`. Outcome: **unresolved**. Exit 1.

| Reading | Gates failing (all_applicable) |
| --- | --- |
| `raw` | G1 (8,071 cells) |
| `cok-set1` | G3 (534), G4 (14,370) |
| `cok-set2` | G3 (337), G4 (13,604) |
| `cok-set3` | G3 (6), G4 (12,477) |
| `subtract-set1` | G1 (167), G2 (17,089) |
| `subtract-set2` | G2 (30,259) |
| `subtract-set3` | G2 (27,300) |

Each reading fails at least one gate. `raw` fails only G1, so G1 is the decisive
failure for `raw` if the index must be in range. The CoK readings fail G4, which rests
on the research assumption, so a G4 failure is not decisive by itself. The output does
not rank these readings. A count of violating cells is not a selection.

## Usage

```sh
python tools/por_mapping_gate.py \
    --relation data/work/por-index-relation/retail/por_index_relation.json \
    -o data/work/por-mapping-gate/retail
```

Output (`data/` only): `por_mapping_gate.json` (schema `openua.por-mapping-gate`) and
`por_mapping_gate_report.md`. No absolute paths, no timestamps, deterministic.

## Next evidence needed

1. A decoded PoR `LOAD_PIECES` operand table that fixes the call set of each WALLDEF
   block (slice 7 next evidence 1).
2. A DOS capture or screen showing the tile drawn by one WALLDEF cell with a known value,
   record and facet, chosen so that `raw`, `cok-setS` and `subtract-setS` predict
   different tiles (slice 7 next evidence 2).
3. Which 8X8D block PoR loads into set 0 and set 4 at boot, and whether PoR applies the
   CoK Offset step at all.
4. For G4: evidence that PoR draws dungeon wall cells from bank 0, or a capture showing
   UI art in a wall position. Either would settle the research assumption.

## Limits

- Gates test counts from the slice-7 manifest, not pixels.
- Passing every gate is necessary, not sufficient. No reading is bound to a wall slot,
  8X8D tile, texture group or OpenUA art.
- No playable module and no visual equivalence with the DOS game.

## Tests

`tests/test_por_mapping_gate.py`: synthetic manifests for gate arithmetic, the three
outcomes, refusals (schema, playable, status, missing population, inconsistent counts),
output-location refusals, determinism, source immutability, absence of absolute paths,
and a retail anchor that runs only when the local slice-7 output exists (outcome
`unresolved`, `raw` G1 = 8,071).

```sh
python -m pytest tests/test_por_mapping_gate.py -q
```
