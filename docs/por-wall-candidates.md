# Pool of Radiance WALLDEF candidate previews (slice 6)
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

`tools/por_wall_candidates.py` draws what one documented CoK rule would show
for PoR wall tables. **Hypothesis-unverified, `playable: false`.** It binds no
PoR wall slot to any 8X8D tile or OpenUA art.

## Rule under test

- **Pairing** (CoK `LoadWalldef`, `firstperson-wall-walk-cok.md` 3.1 and 6.1): a
  WALLDEF block `B` with `k > 1` records pairs with 8X8D `B*10+1 .. B*10+k`; with
  `k == 1` it pairs with 8X8D `B`.
- **Index** (raw reading, the only one needing no unknown input): each 780-byte
  record (5 facets x 156 columns) byte is an item index into the paired 8X8D
  block. CoK's `Put8x8Symbol` subtracts `symbol_set_fix[set]` after relocation,
  but the set comes from the ECL `LOAD_PIECES` call and is not established for
  PoR, so **no subtraction is applied and no set is assumed**.
- An index `>=` the paired block's decoded item count is **out of range**. It is
  counted and drawn as a magenta cell; it is never used to index a tile.

## Provenance and errors

- Source `ecl-occurrence`: a supplied `por_loadpieces.json` census names this
  WALLDEF block in an `ECLn.DAX` occurrence. The `ECLn <-> area n` match is an
  assumption, recorded as such. Both CoK branches are listed, not one chosen.
- Source `walldef-block-only`: no ECL link known.
- A candidate whose 8X8D block is absent, ambiguous, RLE-broken or fails the
  8X8D standard-frame check gets **no preview** and a named error code
  (`8x8d-archive-absent`, `8x8d-block-missing`, `8x8d-block-ambiguous`,
  `8x8d-block-unsupported`, `8x8d-block-rle-error`). No alternate pairing is tried.
- Shared 8X8D references between candidates in one area are listed, not resolved.

## Usage

```
python tools/por_wall_candidates.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-wall-candidates/retail \
    --loadpieces data/work/por-loadpieces-census/retail/por_loadpieces.json
```

Options: `--area N` (repeatable), `--select all|ecl-linked`. Output (`data/` only):
`por_wall_candidates.json`, `por_wall_candidates_report.md`, `candidates/<id>.png`.
Exit 0 clean; 1 a diagnostic or a no-preview candidate; 2 refusal. Source is opened
`rb`, hashed before and after the read, and never written.

## Retail run (2026-11-16, local GOG DOS install)

- 42 WALLDEF records in areas 1..8 (3 of them in block 0 pairing 8X8D 1..3).
- 41 previews written; all 41 contain out-of-range indices. 1 no-preview
  (`a3-t00-b000-r1`: 8X8D 2 missing).
- 31,980 indices validated, 8,071 out of range (values 70..255, 184 distinct).
- Descriptive ID bands over the same validated cells: 0x00: 2,352;
  0x01-0x2D: 14,370; 0x2E-0x73: 13,907; 0x74-0xB9: 974; 0xBA-0xFF: 377.
- Reading: most stored values sit in the CoK set-1 relocated-id band, which
  matches the relocation hypothesis, but the set is unknown, so no relocated
  preview is produced here. The raw-index rule is **not** supported by the
  8X8D item counts. This is a finding about the rule.
- The CoK doc describes WALLDEF1 blocks 1 and 3 as 2-record blocks; PoR's
  WALLDEF1 has blocks 1, 3, 5 with one record each. Not reconciled.
- Source DAX hashes (32 files: WALLDEF, 8X8D, ECL, GEO) identical before and after.

## Not claimed

No slot binding, no set assignment, no playable module, no visual equivalence
with the DOS game. A raw index that is in range does not show the intended tile.

## Follow-up (slice 7)

Slice 7 ([`por-index-relation.md`](por-index-relation.md)) compares this raw reading
with the CoK set-offset composite and a naive `- symbol_set_fix[set]` subtraction. The
CoK Offset step (`+ symbol_set_fix[set] - symbol_set_fix[1]` on values `>= 0x2D`) cancels
the routing subtraction, so the CoK index is `v - 0x2E` for every set. The naive
subtraction is a different reading and is not the CoK composite. Slice 7 selects none.

## Next evidence needed

1. A decoded PoR `LOAD_PIECES` table that fixes the set (1..3) for each WALLDEF block.
2. A PoR screen or DOS capture showing the tile drawn by a known WALLDEF cell.
3. A verified PoR 8X8D item order, so an index can be matched to a screen tile.
4. Then test the set relocation (raw vs `- symbol_set_fix[set]`) against that screen.

## Tests

`tests/test_por_wall_candidates.py`: synthetic only. Covers pairing arithmetic,
record split and row statistics, out-of-range counting and placeholder rendering,
missing / ambiguous / unsupported 8X8D errors, shared references, ECL same-area
linking and `--select`, census schema refusal, determinism, source-bytes
immutability, absence of absolute paths, and output refusals.
