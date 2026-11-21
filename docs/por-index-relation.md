# Pool of Radiance WALLDEF -> 8X8D index relation (slice 7)
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: HYPOTHESIS-COMPARISON-UNVERIFIED. `playable: false`.**
`tools/por_index_relation.py` scores several plausible readings of a WALLDEF byte as
an 8X8D item index, against the paired 8X8D block, on a user-supplied Pool of Radiance
DOS install. It selects no reading, binds no PoR wall slot to a tile, and draws no
preview. A valid count is arithmetic, not evidence that a reading is the one the game
uses.

Related: [`por-wall-candidates.md`](por-wall-candidates.md) (slice 6, raw reading and
previews), [`por-8x8d-blocks.md`](por-8x8d-blocks.md) (slice 5, the 8X8D format rule),
[`por-loadpieces-census.md`](por-loadpieces-census.md) (the LOAD_PIECES set hypotheses),
[`por-converter.md`](por-converter.md) (the overall status).

The CoK constants and rules come from GoldBox research,
`docs/engine/research/firstperson-wall-walk-cok.md` sections 3.1-3.3 (outside this
repository). They are cited as a hypothesis for comparison. This tool does not assert
that they hold for Pool of Radiance.

---

## What the readings are

A WALLDEF record is 5 rows x 156 columns of bytes (780 bytes). Record `r` of a block with
`k` records is paired with 8X8D block `B*10+r+1` (`k>1`) or `B` (`k==1`), by the
documented CoK rule (`por_wall_candidates.paired_8x8d_ids`). The reading is applied
per record under a call set `S`. The record's bank is `b = S + r`, because CoK's
`LoadWalldef` loads record `i` into set `S + i`. A call with set `S` is permitted only
when `S + k <= 4` (CoK's FATAL check).

| Candidate | Assumption | Index for a WALLDEF byte `v` |
| --- | --- | --- |
| `raw` | none | `idx = v`; valid when `v < N` |
| `cok-setS` | CoK `LoadWalldef` offset plus `Put8x8Symbol` routing, call set `S` | `off = fix[S] - fix[1]`; `v1 = (v + off) mod 256` if `v >= 0x2D` else `v`; `bank = band(v1)`; `idx = v1 - fix[bank]`. Valid only when `bank == S + r` and `idx < N` |
| `subtract-setS` | naive base subtraction, no Offset step | `idx = v - fix[S + r]`; valid when `0 <= idx < N` |

`fix = symbol_set_fix = {0x0001, 0x002E, 0x0074, 0x00BA, 0x0100}`. The bands are
`0x01..0x2D` (bank 0, 45 values), `0x2E..0x73` (bank 1), `0x74..0xB9` (bank 2),
`0xBA..0xFF` (bank 3), and `0x100..0x127` (bank 4, unreachable from a byte). Value 0
belongs to no band.

Every cell gets one reason code: `valid`, `out-of-range` (own bank, index >= N),
`below-zero` (naive reading), `other-set-bank` (CoK routes the cell to a different set's
bank, which needs that bank's 8X8D block, not loaded for this record), `fixed-bank-0`
(CoK routes to the fixed set-0 bank, `0xCB` in the research), or `unrouted-zero`.

### The CoK composite reduces to `v - 0x2E`

The Offset step and the routing subtraction cancel. For `v` in `0x2E..0x73`, every call
set `S` shifts `v` into bank `S` (`v + fix[S] - 0x2E` lands in band `S`), and the index is
`v - 0x2E` for all three sets. The set changes only which bank the cell is routed to,
not the index. This is an identity of the cited formula, checked by
`tests/test_por_index_relation.py`. The naive `subtract` reading gives a different index
for sets 2 and 3 (`v - 0x74`, `v - 0xBA`), so the two readings differ for those sets.

## Retail run (local GOG DOS install, 2026-11-17)

Command (paths are the user's, not committed):

```sh
python tools/por_index_relation.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-index-relation/retail \
    --loadpieces data/work/por-loadpieces-census/retail/por_loadpieces.json
```

Source: 16 archives (`WALLDEF1-8.DAX`, `8X8D1-8.DAX`), all present, none absent.
Hashes were taken before and after the run and were identical. The `8X8D1.DAX` hash
(`cce9313f...`) matches the slice 5 record. Exit 1: one record (area 3, block 0, a
3-record block, record 1) pairs with 8X8D block 2, which is absent in `8X8D3.DAX`. It is
`8x8d-block-missing`, and its 780 cells are unscored.

### Common population: single-record blocks (k = 1), 35 records, 27,300 cells

| Candidate | Valid | Valid % | Out of range | Below zero | Other set bank | Fixed bank 0 | Unrouted zero |
| --- | --: | --: | --: | --: | --: | --: | --: |
| `raw` | 21,154 | 77.5% | 6,146 | 0 | 0 | 0 | 0 |
| `cok-set1` | 12,675 | 46.4% | 0 | 0 | 0 | 12,483 | 2,142 |
| `cok-set2` | 12,675 | 46.4% | 0 | 0 | 6 | 12,477 | 2,142 |
| `cok-set3` | 12,675 | 46.4% | 0 | 0 | 6 | 12,477 | 2,142 |
| `subtract-set1` | 12,675 | 46.4% | 0 | 14,625 | 0 | 0 | 0 |
| `subtract-set2` | 0 | 0.0% | 0 | 27,300 | 0 | 0 | 0 |
| `subtract-set3` | 0 | 0.0% | 0 | 27,300 | 0 | 0 | 0 |

### All applicable records: 42 records, 31,980 scored cells (41 scored)

| Candidate | Records | Valid | Valid % | Out of range | Below zero | Other set bank | Fixed bank 0 | Unrouted zero |
| --- | --: | --: | --: | --: | --: | --: | --: | --: |
| `raw` | 42 | 23,909 | 74.8% | 8,071 | 0 | 0 | 0 | 0 |
| `cok-set1` | 42 | 14,724 | 46.0% | 0 | 0 | 534 | 14,370 | 2,352 |
| `cok-set2` | 39 | 14,127 | 46.4% | 0 | 0 | 337 | 13,604 | 2,352 |
| `cok-set3` | 35 | 12,675 | 46.4% | 0 | 0 | 6 | 12,477 | 2,142 |
| `subtract-set1` | 42 | 14,724 | 46.0% | 167 | 17,089 | 0 | 0 | 0 |
| `subtract-set2` | 39 | 161 | 0.5% | 0 | 30,259 | 0 | 0 | 0 |
| `subtract-set3` | 35 | 0 | 0.0% | 0 | 27,300 | 0 | 0 | 0 |

The `raw` row reproduces the slice 6 figures exactly (31,980 indices, 8,071 out of range).

### Other facts from the run

- WALLDEF value bands over all 32,760 cells: `0x00` 2,352 (7.2%); `0x01..0x2D` 14,568
  (44.5%); `0x2E..0x73` 13,907 (42.5%); `0x74..0xB9` 1,554 (4.7%); `0xBA..0xFF` 379 (1.2%).
- All 41 paired 8X8D blocks have **70** items. CoK's bands 1, 2 and 3 are also 70 wide.
  Band 0 is 45 wide and band 4 is 40 wide. The 45-item and 31-item blocks in `8X8D1`
  (block 203 and block 202) are not paired by the WALLDEF rule.
- Census set assignments: 146 entries over 31 blocks, none breaking `S + k <= 4`. This is
  a provenance check. The census never selects a candidate.

## What the numbers do and do not show

- **`raw` has the highest valid count, and it is the least constrained reading.** Every
  value below 70 is "valid" by construction. The 8,071 out-of-range cells are a
  finding about `raw`, as slice 6 said, but a higher valid count does not make `raw`
  correct.
- **Many values are in the CoK fixed-bank range, but the counts depend on the call set.**
  Across all 42 WALLDEF records, 14,568 cells (44.5%) have raw values in `0x01..0x2D`.
  The CoK `Offset` threshold is inclusive at `0x2D`, so that boundary value shifts for
  call sets 2 and 3; the candidate table applies the transform and reports only records
  with a usable paired 8X8D block. For the scored populations, `fixed-bank-0` is 14,370
  cells for `cok-set1`, 13,604 for `cok-set2`, and 12,477 for `cok-set3`. CoK research
  describes bank 0 as global UI art, not dungeon walls (`firstperson-wall-walk-cok.md`
  3.2). If PoR walls draw from that bank, the CoK reading is wrong for those cells; a
  DOS capture of a known WALLDEF cell is needed to decide.
- **The naive `subtract` reading fails for sets 2 and 3.** For those sets, 30,259 and
  27,300 cells would be negative. Most WALLDEF values are below `0x74`, so the naive
  per-set base reading does not fit these records. That rules out one reading. It does
  not confirm CoK's formula, which is different because of the Offset step.
- **The 70-item blocks fit the band widths.** That is consistent with the CoK band
  design, but it is one number, and it does not show which bank a cell is drawn from.
- **Set choice does not change the CoK index.** Only the bank changes. So the set
  question (which the LOAD_PIECES census cannot settle for PoR) matters for which 8X8D
  block is drawn from, not for the index within it.

Nothing here selects a winner. The `cok-setS` and `subtract-setS` rows depend on
research constants and an assumed record-to-bank layout that have not been checked
for PoR.

## Output

Written under the output folder, which must be outside the source and, inside the
repository, under `data/` (git-ignored):

- `por_index_relation.json`: schema `openua.por-index-relation`, version 1, status
  `hypothesis-comparison-unverified`, `playable: false`. Holds the candidate table,
  both populations (all applicable records, and single-record blocks), per-candidate
  reason counts, the WALLDEF value histogram and band counts, per-record scores with
  the paired block's status and item count, census set provenance per block, source
  hashes before and after, diagnostics, limits and next evidence.
- `por_index_relation_report.md`: the same comparison as tables, with the limits.

There are no preview images. A rendered reading would look like a tile binding, and
slice 6 already covers previews.

Exit codes: `0` analysis complete, no archive or block diagnostic, every record scored;
`1` output written but a diagnostic was raised or a record had no paired 8X8D block;
`2` refusal (missing install, output inside the source or outside `data/`, bad census
file, source changed during the run).

Determinism: sorted JSON keys, no timestamps, no absolute paths. The tests check that two
runs produce identical files.

## Not claimed

- No PoR wall slot is bound to any 8X8D tile, texture group or OpenUA art.
- No reading is selected, and no range count is treated as evidence for one.
- The CoK constants are a research source, not PoR-verified.
- A valid index does not show the intended tile. There is no PoR screen or DOS capture.
- No visual equivalence with the DOS game and no playable module.

## Next evidence needed

1. A decoded PoR `LOAD_PIECES` operand table that fixes the set of each WALLDEF call.
   The census has 35 occurrences, two branches, and the set `0x7F` special case, and it
   does not settle the set for any block.
2. A PoR screen or DOS capture showing the tile drawn by a known WALLDEF cell, with its
   value, record and facet. A cell with a value in band 0 (`0x01..0x2D`) and a cell in
   band 1 would separate `raw`, `cok-setS` and `subtract-setS`, since they predict
   different tiles.
3. Which 8X8D block PoR loads into set 0 and set 4 at boot. CoK says `0xCB` and `0xCA`
   (blocks 203 and 202 in `8X8D<area>`; `8X8D1` if the boot area is 1). Block 203 has 45
   items, the width of band 0. Block 202 has 31 items, not the 40 of band 4. The counts
   alone do not settle it, so this needs the loader.
4. Whether PoR applies an Offset step at all. Without it, the naive reading is the only
   one left, and it fails for sets 2 and 3 on these values.

## Tests

`tests/test_por_index_relation.py`: synthetic fixtures for each reading's arithmetic
(the CoK identity, fixed-bank routing, byte-wrap to zero, other-set routing, own-bank
range, the naive negative and range cases), the call-set population rule, record bank
assignment, unscored records, census provenance (no effect on counts), census-limit
reporting, schema refusal, the absence of preview files, determinism, source immutability,
absence of absolute paths, and refusals. The retail anchor test is skipped unless
`OPENUA_POR_INSTALL` is set. With it, the test asserts 31,980 scored cells and 8,071
out-of-range cells for `raw`, matching slice 6.

```sh
python -m pytest tests/test_por_index_relation.py -q
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_index_relation.py -q
```
