# PoR wall art vocabulary: census (TASK P3)

**Status: CENSUS, not a result. `playable: false`. `binds_wall_slot: false`.** Written 2026-11-24 for
[gfx-port-plan.md](gfx-port-plan.md). Source: the retail install `G:\Games\Pool of Radiance\POOLRAD`,
read only. Tools: `tools/por_map.py`, `tools/por_8x8d.py`, `tools/por_walls.py`,
`tools/por_wall_art_counts.py`, `tools/por_wall_binding.py`, `tools/por_view_predict.py`, used as libraries,
not modified. The census script and its outputs are in `data/work/gfx-tile-census/` (git-ignored):
`census.py`, `cases.py`, `census.json`, `run.log`, `sheet-family0.png`, `sheet-family1.png`,
`sheet-family2.png`.

Labels: **VERIFIED-HERE** (computed in this census), **DOC-REPORTED** (copied from a doc, with its source),
**HYPOTHESIS** (not established).

## 0. Headline numbers

- 45 `8X8D` TOC entries in 8 archives; 44 pass the standard-frame check; **3,016 valid tiles**; 42 of the 44
  valid blocks hold exactly 70 tiles. **VERIFIED-HERE** (matches the 3,016 and 70 in
  `docs/por-wall-art-delivery.md` 2.3; the doc's numbers are confirmed, not copied).
- Distinct tile **pixel content** across the whole game: **1,334** exact (4-bit indices, 0xD included as a
  value); **1,164** after treating colour 0xD as a wildcard (greedy clustering, order dependent). VERIFIED-HERE.
- 42 WALLDEF records in 38 blocks (areas 1-8). **VERIFIED-HERE**, matches `docs/por-wall-art-delivery.md` 2.2.
- **The binding rule does not depend on the set position.** Under the documented relocation and
  `tile = id - SYMBOL_SET_FIX[s]`, the index is algebraically `raw - 0x2E` for every raw byte >= 0x2D, for
  s = 1, 2 and 3. The set position only changes which rows wrap past 0xFF and fail, not which tile a resolved
  id selects. VERIFIED-HERE (section 4). This disagrees with the intent described in
  `tools/por_wall_binding.py`'s docstring.
- Per slice, the largest distinct-tile count for one (area, bank block, record, slice) case is **51**
  (median 15). No case exceeds 70. Pooling all records of one area gives up to 153 distinct tiles per slice.
  VERIFIED-HERE.
- Against a 47-piece FRUA set: one case (one area, block, record and slice, counted once per set position)
  exceeds 47 (it has 51). Every other case fits. VERIFIED-HERE. Per-piece-class counts are **not measured**
  (no FRUA `8X8DB.CTL` is in the repo or `data/work`).

## 1. Method

- **Archives.** `pm.parse_dax` and `pm.rle_decode` for each `8X8D{1..8}.DAX` TOC entry. Each block goes through
  `por_8x8d.check_block` (height 8, width 8, zero placement, item count, length). Valid blocks are decoded
  with `por_8x8d.decode_tiles` into 64 palette indices per tile. VERIFIED-HERE.
- **Tile counts.** Taken from the header item count, which equals `(raw - 17) / 32` for every valid block.
  VERIFIED-HERE.
- **WALLDEF.** `por_wall_binding.read_walldef_blocks` (no flagged blocks in any area). Records are 780 bytes
  = 5 slices x 156 columns, row-major. VERIFIED-HERE.
- **Binding rule (as in the repo).** `relocate(rec, s)` from `por_view_predict`: bytes >= 0x2D become
  `(raw + SYMBOL_SET_FIX[s] - SYMBOL_SET_FIX[1]) mod 256`, smaller bytes are kept. `SYMBOL_SET_FIX` is
  `(0x01, 0x2E, 0x74, 0xBA, 0x100)`, so set positions 1, 2 and 3 use 0x2E, 0x74 and 0xBA (DOC-REPORTED,
  `tools/por_view_predict.py:145`). Tile index = `N - SYMBOL_SET_FIX[s]`. The bank block paired with a record
  is the block id when the WALLDEF block holds one record, else `block*10 + i + 1` (HYPOTHESIS, as the tool
  states).
- **Slice.** `slice = (slot - 1) % 5` in the GEO wall-slot sense (`por_walls.slot_index`), which is the row
  index r = 0..4 of the 5 x 156 table. The census uses r directly. VERIFIED-HERE.
- **Distinct.** Exact = identical 64-index tiles. Wildcard = a greedy cluster where two tiles are compatible
  when every pixel is equal or either side is 0xD (HYPOTHESIS that 0xD is transparent, as the tool states).
  The clustering is order dependent, so the wildcard count is a single run's result.

## 2. Per area (VERIFIED-HERE)

| Area | WALLDEF blocks | records | 8X8D TOC | valid blocks | valid tiles | distinct exact | distinct wildcard |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 3 | 3 | 6 | 5 | 286 | 280 | 254 |
| 2 | 6 | 6 | 6 | 6 | 420 | 404 | 387 |
| 3 | 4 | 6 | 6 | 6 | 420 | 368 | 348 |
| 4 | 6 | 7 | 7 | 7 | 490 | 470 | 401 |
| 5 | 2 | 3 | 3 | 3 | 210 | 209 | 198 |
| 6 | 5 | 5 | 5 | 5 | 350 | 327 | 283 |
| 7 | 5 | 5 | 5 | 5 | 350 | 333 | 312 |
| 8 | 7 | 7 | 7 | 7 | 490 | 462 | 416 |
| **All** | **38** | **42** | **45** | **44** | **3,016** | **1,334** | **1,164** |

The area rows sum to 2,853 exact tiles, not 1,334, because banks repeat across areas (the global row is the
dedupe over all valid tiles). VERIFIED-HERE.

Flagged block: area 1, block 201 (TOC entry 3, raw 1,416 bytes): `height-not-8`, `width-not-8px`,
`nonzero-placement`, `length-mismatch`. Matches DOC 2.3. VERIFIED-HERE.

Blocks with 70 tiles: 42 of 44. The other two valid blocks hold 31 (area 1, block 202) and 45 (area 1,
block 203). VERIFIED-HERE.

## 3. Bank families (VERIFIED-HERE, by bank block id // 100)

The bank block ids form three bands. The "family" here is an analysis grouping, not a PoR concept.

| Family | Bank blocks (area, id) | valid tiles | distinct exact | distinct wildcard |
|---|---|---:|---:|---:|
| 0 (ids 1-23) | 35 blocks in areas 1-8 | 2,450 | 923 | 824 |
| 1 (ids 101-103) | area 3 only | 210 | 210 | 209 |
| 2 (ids 201-242) | areas 1, 4, 5 | 356 | 353 | 318 |

Family 0 holds most of the vocabulary. The contact sheets (section 6) show the families are visually distinct.

## 4. Distinct tiles per slice and the binding rule (VERIFIED-HERE)

**Per slice, per area (union over records and bank blocks, exact distinct).** The values are the same for set
positions 1, 2 and 3, because of section 4.1.

| Area | slice 0 | slice 1 | slice 2 | slice 3 | slice 4 |
|---:|---:|---:|---:|---:|---:|
| 1 | 56 | 71 | 46 | 25 | 47 |
| 2 | 132 | 122 | 148 | 70 | 101 |
| 3 | 67 | 71 | 67 | 37 | 65 |
| 4 | 113 | 153 | 130 | 44 | 70 |
| 5 | 45 | 74 | 25 | 18 | 21 |
| 6 | 86 | 116 | 105 | 55 | 80 |
| 7 | 74 | 113 | 78 | 67 | 80 |
| 8 | 88 | 153 | 132 | 80 | 133 |

**Per case** (one WALLDEF block, one record, one set position, one slice; 42 records x 5 slices x 3 set
positions = 630 cases, of which 210 are distinct because the set positions give the same tiles): distinct
in-bank tiles per case have min 0, median 15, max 51. No case exceeds 70. Three cases exceed 47: they are the
same case under the three set positions, so there is one such case. VERIFIED-HERE. This is the first
measurement of claim 49 (`docs/gfx-greybox-wall-claims.md`, P-5). The bound "one slice uses at most 70" holds
per bank-block case. The area-level union can exceed 70 because one area uses several banks.

**4.1 The set position cancels.** `relocate` adds `FIX[s] - FIX[1]` to each byte >= 0x2D, then the rule
subtracts `FIX[s]`. For any byte >= 0x2D the net index is `raw - 0x2E`, the same for all s. The only
difference is the 8-bit wrap: `raw + FIX[s] - FIX[1] > 0xFF` for s = 2 when raw >= 0xBA, and for s = 3 when
raw >= 0x74. A wrapped id then falls below `FIX[s]` and is "unresolvable". Result: the resolved tile set is
identical for all three positions, and the position only changes the failure label (section 5).
VERIFIED-HERE. This disagrees with the intent in `tools/por_wall_binding.py` (its candidate rule says the
index depends on the set position s). The per-set bank tile sets were checked to be equal (2,407 distinct
`(area, bank, index)` keys for each position, identical sets).

## 5. Ids the rule cannot resolve (VERIFIED-HERE, summed over the rows of the 42 records)

Each slot of each record is counted once per set position. The three positions are reported separately.

| Reason | set 1 | set 2 | set 3 |
|---|---:|---:|---:|
| id < FIX[s] (includes all raw bytes 0x01-0x2D, and wrapped ids) | 14,568 | 14,921 | 16,491 |
| out-of-bank (index >= bank tile count) | 1,351 | 974 | 0 |
| no-bank (paired block absent or not valid) | 582 | 580 | 0 |

- Raw bytes 0x01-0x2D (the set-0 range, which the binding tool leaves as residuals) appear 14,568 times across
  the 42 records, which is 44% of the 32,760 slot bytes. VERIFIED-HERE.
- All no-bank rows are in area 3. Its block 0 holds 3 records, paired (HYPOTHESIS rule) with banks 1, 2 and 3;
  bank 2 is absent from `8X8D3.DAX`, so record 1 has no bank. The multi-record blocks of areas 4 (block 21,
  banks 211 and 212) and 5 (block 24, banks 241 and 242) pair with banks that are present, so they produce no
  no-bank rows. VERIFIED-HERE.
- Distinct unresolved ids (raw values with at least one unresolved row): 185 for set 1, 140 for set 2 and 140
  for set 3. VERIFIED-HERE (`census.json`, `by_set`).

## 6. Contact sheets

Rendered from the distinct exact tiles in each family (all valid bank tiles, not only those the rule uses).
Each tile is 8 x 8 pixels, scaled x2, 32 tiles per row, row-major order.

- `sheet-family0.png`: 923 tiles (family 0, ids 1-23).
- `sheet-family1.png`: 210 tiles (family 1, ids 101-103).
- `sheet-family2.png`: 353 tiles (family 2, ids 201-242).

Colours are the EGA default palette from `por_8x8d.EGA_PALETTE`, **not PoR's own palette** (HYPOTHESIS: the
engine's PoR palette would look different). Index 0xD is drawn as a dark/bright magenta checker, which is close
to EGA 13 at this scale, so magenta blocks are not always the key.

What the sheets show (observation from the images, VERIFIED-HERE by eye):

- **Family 0** is most of the vocabulary: wall faces (brick, stone, wood), doorways and arches, corridor-like
  shapes, and some plain strips. Many tiles are mostly the 0xD key, so the tiles are sparse. The wildcard count
  (824) is about 100 below the exact count (923), which indicates many near-duplicates differing only at key
  pixels.
- **Family 1** (area 3 only, 210 tiles, almost no duplicates) is mostly stone and brick with bright colours.
- **Family 2** (areas 1, 4, 5) opens with four arrow-like glyphs in the top row (HYPOTHESIS: direction or
  navigation icons, not walls), followed by mixed wall and door-like tiles.

## 7. FRUA capacity comparison (items 5 of the brief)

FRUA side (DOC-REPORTED, not re-measured):

- A wall set is 47 pieces plus an item-0 palette (`docs/gfx-frua-target-formats.md` A1). **Disagreement in the
  repo:** `tools/wall_extract.py` (its docstring, line 5) and `docs/dungeon-view-wall.md` say 48 pieces;
  `src/engine/boot.c:12415` has `CW_NPIECE 48`, which counts item slots including the palette. This census uses
  47 as the brief asks; the difference is one piece.
- Piece shapes (`docs/dungeon-view-wall.md:184-187`): 8x8 solids, 16x56 wedges, 56x56 walls, a door piece. The
  number of pieces in each class is **not measured**: no `8X8DB.CTL` or `8X8DC.CTL` is in the repo or
  `data/work`.
- Budget: about 34 K per set and a 450 K pool (`docs/gfx-frua-target-formats.md` section 4; `boot.c:3328`,
  `decisions.md:576-579`). DOC-REPORTED.

PoR side (VERIFIED-HERE):

| Unit | Distinct exact tiles | As a multiple of 47 pieces | Notes |
|---|---:|---:|---|
| One area (range) | 209-470 | 4.4x-10x | area 5 low, area 4 high |
| Family 0 | 923 | 19.6x | all area blocks with ids 1-23 |
| Family 1 | 210 | 4.5x | area 3 only |
| Family 2 | 353 | 7.5x | areas 1, 4, 5 |
| All areas | 1,334 | 28.4x | exact; 1,164 with wildcard (24.8x) |
| One case (block, record, slice) | median 15, max 51 | 0.3x-1.1x | fits a set except one case |

Pool arithmetic (HYPOTHESIS, not a plan): a tile at 8 bpp is 64 bytes and at 4 bpp 32 bytes.

- At 8 bpp, one 34,816-byte set budget holds 544 tiles. Family 0 (923 tiles) would need 59,072 bytes; all 1,334
  tiles need 85,376 bytes, about 2.5 set budgets. VERIFIED-HERE arithmetic over DOC-REPORTED budget.
- At 4 bpp, family 0 needs 29,536 bytes (fits one set budget); all 1,334 need 42,688 bytes.
- These are tile bytes only. FRUA pieces carry 8-byte headers and are not 8x8 tiles, so the piece budget is a
  different number. The upper-bound comparison is in `docs/gfx-frua-target-formats.md` 3.3, DOC-REPORTED.

## 8. Disagreements with the docs (summary)

1. **Binding rule does not depend on the set position** (section 4.1). `tools/por_wall_binding.py` and
   `docs/por-wall-art-delivery.md` 3.3 imply it does. Needs an owner decision on the rule.
2. **47 vs 48 pieces per FRUA set** (section 7): `wall_extract.py` and `dungeon-view-wall.md` say 48; the gfx
   target doc, the brief and `CW_NPIECE` differ by the palette item.
3. **Claim 49, "a slice uses at most 70 distinct tiles"**: holds per bank-block case (max 51), but a whole area's
   slice can use up to 153 tiles because one area draws from several banks. The claim is true only per block.
4. **Claim 49's 48-piece plausibility**: one case (51 distinct) is above 47. Not a contradiction, but the
   48-piece model cannot hold every case with one tile per piece.
5. The docs' 3,016, 70, 42, 44, 45 and the flagged block all match. No count from `por-wall-art-delivery.md`
   section 2.2 or 2.3 was contradicted by this census.

## 9. Not measured, and open

- No FRUA piece-class counts (needs a FRUA `8X8DB.CTL` copy; not in this repo).
- No PoR palette: the sheets use the EGA default, so colours are not PoR's.
- The wildcard count is a greedy, order-dependent clustering under a transparency HYPOTHESIS.
- The bank-pairing rule for multi-record blocks (`block*10 + i + 1`) is HYPOTHESIS, as the tool states. The
  no-bank rows depend on it.
- Which tiles a real PoR screen draws is not measured here (that is P-5's view-level test, not this census).
