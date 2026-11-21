# Pool of Radiance wall art delivery: option A or option B (T4.2, read-only study)

**Status: STUDY, not a result. `playable: false`. `binds_wall_slot: false`.** Written 2026-11-20 as task
T4.2 of [por-conversion-plan.md](por-conversion-plan.md) (backlog line 125). It claims no PoR wall
renders in OpenUA or FRUA, no art is bound, and no runtime behaviour is shown. It follows
[por-frua-target-mapping.md](por-frua-target-mapping.md) (T4.1), which it does not repeat.

**Environment boundary.** Counts were taken from the local Pool of Radiance install, read only, with
`tools/por_wall_art_counts.py`. Nothing was written under the install. No OpenUA build was run, no
emulator was started, and no DOSBox-X was launched. Engine behaviour is UNKNOWN unless a line of
engine code or a cited repo doc states it.

**Evidence labels**

- **OBSERVED-STATIC**: a count or byte read from the install's files by the helper, or a fact read
  from code or a cited doc (file:line given).
- **HYPOTHESIS**: an inference the cited source labels as unproven, or one I make here and label.
- **UNKNOWN**: not established by anything read here.

---

## 0. Short answer

1. **Recommended: option A now, with per-edge provenance and a loss label. Option B is not chosen.**
   B is blocked by a structural mismatch that the counts make concrete, not only by effort: a PoR
   bank holds **70** 8x8 tiles, while a FRUA wall set holds **48** pieces (section 3.3). The mapping
   from one to the other is exactly the unverified part.
2. **The PoR wall data is small and fully static.** 29 GEO blocks, 38 WALLDEF blocks (42 records,
   32,760 bytes), and 44 usable 8X8D tile banks (3,016 tiles, 96,512 packed bytes). All 15 wall slots
   appear on GEO edges (section 2).
3. **The slot count matches FRUA's.** PoR uses 15 wall slots; FRUA's texture nibble has 15 usable values
   (3 groups x 5 facets, boot.c:12416-12417, 13605-13625). That makes A's slot mapping count-compatible.
   Whether PoR's slot means what FRUA's facet means is not established (T4.1 Q3, Q4).
4. **Which WALLDEF blocks an area uses is not established.** The only link in the repo is the ECL
   LOAD_PIECES operand, a CoK-style hypothesis, and the ECL walks almost never complete (section 2.4).

---

## 1. What was counted, and how

Command (read only, output under the git-ignored `data/`):

    python tools/por_wall_art_counts.py --install INSTALL --json data/work/por-wall-art-counts/counts.json

The helper reuses existing decoders and writes nothing else:

- GEO: `tools/por_map.py` `parse_dax`, `rle_decode`, `decode_gen1_geo` (por_map.py:101, 133, 189).
- WALLDEF: `tools/por_wall_binding.py` `read_walldef_blocks` (por_wall_binding.py:170).
- 8X8D: `tools/por_8x8d.py` `check_block` (por_8x8d.py:148), with the 17-byte header and 32-byte tile
  constants at por_8x8d.py:70, 74.
- ECL LOAD_PIECES: `tools/por_loadpieces_census.py` `census_archive` (por_loadpieces_census.py:244).

Overlap, stated plainly: `tools/por_wall_candidates.py` already previews WALLDEF blocks against 8X8D
banks, and it can take the LOAD_PIECES census as input. The new helper adds per-area totals, GEO slot
usage, and a single JSON. It does not replace the candidate previews.

Two verification notes. (a) The 8X8D raw sizes sum to 98,676 bytes, which matches the catalogue
(`data/work/por-catalog/catalog.md`, the 8X8D row). (b) Block counts for GEO (29), WALLDEF (38
blocks, 42 records), and 8X8D (45 blocks) match the same catalogue. The new test
`tests/test_por_wall_art_counts.py::test_real_install_totals_match_the_catalogue` asserts those totals
and was run with the install set. It passed.

---

## 2. What the 8 areas contain (OBSERVED-STATIC)

### 2.1 GEO walls

| Quantity | Value |
|---|---|
| GEO blocks, areas 1-8 | 29; all 29 decode to a 1026-byte Gen1 block |
| Cells | 7,424 (29 x 256) |
| Non-zero wall edges | 12,798 of 29,696 edge bytes (4 per cell) |
| Wall slots named by any edge | 1 to 15, all present |
| Edges per slot (all areas) | 1: 1,622; 2: 507; 3: 838; 4: 2,842; 5: 604; 6: 1,248; 7: 1,118; 8: 560; 9: 1,173; 10: 226; 11: 140; 12: 299; 13: 275; 14: 1,163; 15: 183 |
| Distinct slots per block, max | 15 (areas 3, 4, 5, 6 and 8 each have a block with 15) |

Sources: helper output above; the Gen1 layout and "compass labels not established" are at
por_map.py:189-227 and por_map.py:199-202. The helper uses the same N/E/S/W reading as the converter.

### 2.2 WALLDEF tables

| Area | WALLDEF blocks | Records | Distinct non-zero ids | Max id |
|---|---:|---:|---:|---:|
| 1 | 3 | 3 | 107 | 115 |
| 2 | 6 | 6 | 109 | 115 |
| 3 | 4 | 6 | 246 | 255 |
| 4 | 6 | 7 | 180 | 185 |
| 5 | 2 | 3 | 175 | 185 |
| 6 | 5 | 5 | 104 | 115 |
| 7 | 5 | 5 | 105 | 115 |
| 8 | 7 | 7 | 110 | 115 |
| **Total** | **38** | **42** | | |

- Every WALLDEF block is whole records (no flags in any area). 42 x 780 bytes = 32,760 bytes, which
  matches the catalogue's decoded total for WALLDEF.
- The record size is 780 bytes (5 rows x 156 ids): por_wall_binding.py:77, por_view_predict.py:143.
- **Correction to T4.1 (for its owner, not edited here).** `docs/por-frua-target-mapping.md` section 4
  says "WALLDEF values run 1..115" (citing m2:30-31). That is one survey's range. Across the install,
  ids reach 185 (areas 4, 5) and 255 (area 3). OBSERVED-STATIC.

### 2.3 8X8D tile banks

| Quantity | Value |
|---|---|
| 8X8D blocks | 45; 44 pass the standard-frame check |
| Flagged block | 1 (area 1): fails four checks: height-not-8, width-not-8px, nonzero-placement, length-mismatch |
| Tiles in the 44 usable blocks | 3,016 |
| Blocks with exactly 70 tiles | 42 of 44 (raw size 2,257 = 17 + 70 x 32) |
| Packed tile payload | 3,016 x 32 = 96,512 bytes (4 bits per pixel) |

- Tile format: 8x8, 4 bpp, 32 packed bytes (por_8x8d.py:70-75). The 17-byte header is
  por_8x8d.py:70. The "70 tiles" count matches the note at m2:22.
- The 8X8D "width/height" and placement checks are at por_8x8d.py:148-166 (`check_block`).

### 2.4 LOAD_PIECES (ECL opcode 0x37): the only link to WALLDEF ids

| Quantity | Conservative framing | Spec-menus framing |
|---|---:|---:|
| 0x37 occurrences, all areas | 10 | 25 |
| Non-literal operands | 0 | 0 |
| Distinct WALLDEF ids named | 13 | 18 |
| ECL blocks whose walk completed | **0 of 29** | **1 of 29** |

- The three operands of `Pieces` name the WALLDEF block ids (m2:120-131, OBSERVED per doc for several
  areas). The census labels the CoK interpretation a hypothesis (por_loadpieces_census.py: the
  "hypothesis-unverified-for-por" status).
- Because almost no walk completes, **an absent 0x37 is not established for any area.** Area 7 shows
  none, and its walks are all incomplete. The census states this rule (por_loadpieces_census.py:
  "absent-in-complete-walk" vs "not-established-walk-incomplete").
- Values **127** (area 3) and **255** (area 8) appear as operands. m2:123 notes that a WALLDEF id of 127 is
  refused by the loader. 255 is FRUA's "overland / no wall set" (boot.c:13593).
- The ECL-to-area link is an assumption, labelled as one in `tools/por_wall_candidates.py`. The area-2
  loss report says the ECL block for its map is "not established" (`data/work/por-to-frua/area2-b20/loss-report.md`).

---

## 3. What FRUA can hold, from the repo

### 3.1 Wall slots and sets

- **Groups x facets.** `CW_SLOTS 3` (one per wall group) and `CW_FACETS 5` (boot.c:12416-12417).
  Nibble `w` 1..15 maps to group `(w-1)/5` and facet `(w-1)%5` in auto mode (boot.c:13605-13625;
  `wall_slot_for_edge` at 13605, `facet_for_edge` at 13621).
- **Set ids.** Ids 1..9 are in `8X8DB.CTL` and 10..16 in `8X8DC.CTL` (boot.c:13591-13598). The HDR[4..6]
  bytes choose them (T4.1 section 2).
- **Pieces per set.** `CW_NPIECE 48` (boot.c:12415). A set is a GLIB of 48 pieces plus an item-0 palette
  (wall_extract.py:4-18).
- **Piece shapes.** 8x8 solids, 16x56 wedges, a 56x56 wall, and a door (dungeon-view-wall.md:184-187).
  A piece is an 8-byte header plus raw 8-bpp indices (wall_extract.py:9-18).

### 3.2 Sizes and budget

| Quantity | Value | Source |
|---|---|---|
| Base `8X8DB.CTL` | 296,414 bytes | docs/decisions.md:577 |
| Pool of Radiance's converted `8x8db` (not in this repo) | 296,922 bytes | docs/decisions.md:577 |
| Mac 68k pool budget | 450 K; two wall files do not coexist | docs/decisions.md:578-579 |

### 3.3 The 70-versus-48 mismatch (OBSERVED-STATIC, with one HYPOTHESIS)

A PoR bank has 70 tiles (section 2.3). A FRUA set has 48 pieces (boot.c:12415). Nothing in the repo says
which PoR tile fills which FRUA piece. A one-to-one tile-to-piece replacement is therefore not defined.

HYPOTHESIS (arithmetic, not a plan): re-encoded at one byte per pixel, the 3,016 PoR tiles would be
3,016 x 64 = 193,024 bytes of indices before any piece headers. That is about 65% of the base
`8X8DB.CTL`, and by docs/decisions.md:578-579 it would strain the pool. The figure is an upper bound for the
whole PoR vocabulary, not for one wall set.

### 3.4 DSN folder

- `GAME001.DAT` is 388 bytes (dsn.py:28). `GEO<NNN>.DAT` must be exactly 12,962 bytes (geo.py:27).
- Area numbers: the writer accepts 1..999 (dsn.py:61-62). The engine addresses 0..255 (T4.1 section 1).
- Cells per area are capped at 576 (geo.py:36). The 16x16 PoR grid fits.
- The writer writes only `GAME001.DAT` and the GEO files (dsn.py:83-97) and `start.dat` on request
  (dsn.py:99-104). **No function in `tools/` writes a wall library (`8X8DB`/`8X8DC`).** `wall_extract.py`
  reads them (wall_extract.py:32); `art_convert.py` converts DOS HLIB art (art_convert.py:1078-1099).
- The engine resolves wall libraries design-first and falls back to the root (ADR-0011,
  docs/decisions.md:529-533; boot.c:3200-3212, per T4.1 section 3). Whether a *partial* design
  library falls back per set is UNKNOWN (T4.1 Q1).
- DOS naming: `art_convert.py` says the 8.3 name for the two wall sets is unconfirmed and it refuses to guess
  (art_convert.py:761-763, and the refusal at art_convert.py:1005). This affects DOS-origin modules, not
  files OpenUA writes itself.

---

## 4. The two options and what each loses

The loss report sections are fixed by `tools/por_to_frua.py`: "Walls" (por_to_frua.py:437) and "Not
converted (lost)" (por_to_frua.py:453). The current Walls text says "unverified binding" per slot and
"art: not emitted (option A)" (por_to_frua.py:443).

### Option A: map PoR slots to FRUA sets, emit no art (current behaviour)

- **What it does.** Writes `HDR[4..13] = ART_BLOCK`, which names root sets 5, 8 and 1 (dsn.py:146). Each PoR
  slot `S` keeps its value as the texture nibble, which selects FRUA group `(S-1)//5` and facet `(S-1)%5`
  (T4.1 section 6; loss-report example in `data/work/por-to-frua/area2-b20/loss-report.md`).
- **Loses.** All PoR art (the 42 WALLDEF records and the 3,016 tiles are not used). Walls show FRUA stone
  and wood. The PoR-set to FRUA-set choice is an authoring decision with no evidence (T4.1 section 7).
  HYPOTHESIS: a PoR door may draw as a FRUA window, because the facet meaning is FRUA's.
- **Loss categories (today):** "unverified binding" (Walls), "art: not emitted" (Walls), and the
  Not-converted list (events, text, monsters, items, music, party, transitions, dungeon mode).
- **Proposed addition (for T4.3):** a per-edge provenance record (PoR slot, FRUA nibble, group, facet)
  and a "style-substituted" label in the Walls section. These are output-only changes.

### Option B: emit design-local replacement art (R1, ADR-0011)

- **What it would do.** Write `NAME.DSN/8X8DB.CTL` (and DC) from PoR's tiles, so the design's sets replace
  FRUA's. The mechanism exists in the engine (ADR-0011).
- **Blocked by (each is a loss or a gate):**
  1. **Piece model.** PoR's unit is an 8x8 4-bpp tile in an 11x11 grid (m2:9-12). FRUA's unit is a
     48-piece set of mixed shapes (section 3.1, 3.3). There is no repo model that maps one to the other.
  2. **Palette.** PoR is 16 EGA colours (m2:9-10). FRUA indexes a shared dungeon CLUT whose model is
     unresolved (T4.1 section 3, item 4; docs/dungeon-view-wall.md:186-199).
  3. **Binding rule.** The WALLDEF-to-8X8D tile rule is not met (M2 gate not met, m2:160-162).
     Wrong tiles would be visible wrong art. The T4.1 risk note says that is worse than a labelled stand-in.
  4. **Writer.** No tool assembles a GLIB-of-GLIBs wall library from raw tiles (section 3.4).
  5. **Capacity.** Section 3.3 (HYPOTHESIS) and ADR-0011's pool warning (docs/decisions.md:576-579).
  6. **Partial-library fallback.** Unknown (T4.1 Q1). If a partial library blanks the other sets, B could
     remove art that A keeps.
- **Loss categories B would add:** piece-model, palette, binding-rule, capacity, writer, and fallback.
  None of these has a current entry in `por_to_frua.py`.
- **Tier.** Tier B or C only (plan:102-104). Nothing here can be checked on this PC.

### Comparison

| | A (recommended) | B |
|---|---|---|
| PoR art in output | none | would be PoR tiles, unproven |
| Wrong-art risk | visible FRUA art, labelled | visible wrong art if the binding is wrong |
| Blockers in repo | none for the output shape | piece model, palette, binding rule, writer, capacity, fallback |
| Checkable here (Tier A) | yes, structural | no |
| What it proves | a structurally valid design | nothing until a Tier B check |

---

## 5. Recommendation

**Choose A for T4.3, with per-edge provenance and the "style-substituted" label.** Do not describe any
output as PoR art. Keep option B as a later, gated pilot. The gates are: Q1 (partial-library fallback,
static trace possible), a written piece-to-tile model, the M2 tile-binding rule, and a Tier B check. This
matches the hybrid recommendation in T4.1 (section 7, candidate C).

Reason, in one line: the repo has no piece-to-tile model and no writer for one, and the 70-tile versus
48-piece mismatch means B cannot be specified from the existing data.

---

## 6. Explicit unknowns

- **U1.** Which ECL block belongs to which area (ECLn = area n is an assumption; area-2 loss report).
- **U2.** Whether any ECL walk reaches the end of its block. For LOAD_PIECES, 0 of 29 conservative and 1 of
  29 spec-menus walks completed. Absence of a 0x37 is therefore not established.
- **U3.** WALLDEF id meanings above 115 (ids 185 and 255 occur, section 2.2).
- **U4.** Whether operand 127 or 255 is a real wall set (section 2.4).
- **U5.** The tile binding rule `tile = id - SYMBOL_SET_FIX[set]` (M2 gate not met, m2:160-162).
- **U6.** Whether PoR's slot-to-facet arithmetic matches FRUA's (T4.1 Q3, Q4).
- **U7.** Partial design-library fallback per set (T4.1 Q1).
- **U8.** The palette model for both sides (T4.1 section 3, item 4).
- **U9.** How the 296,922-byte "Pool of Radiance" `8x8db` in docs/decisions.md:577 was produced, and whether it
  contains PoR art. The file is not in this repo.
- **U10.** Whether a PoR tile can be mapped to a FRUA piece at all. Nothing read here decides it.
- **U11.** Behaviour of the engine with any of this. No design was loaded or rendered.

---

## 7. Follow-up tasks (three)

1. **T4.3 provenance and label (A).** Change `tools/por_to_frua.py` (Walls section at line 437 and
   `walldef_summary` at line 276) to write a per-edge provenance sidecar and the "style-substituted" label.
   Extend `tests/test_por_to_frua.py`. Output-only; no art emitted. Tier A checks only.
2. **Q1 static trace (B gate).** Read `src/engine/boot.c` lines 12987-13027 (`cw_setglib_load`) and 3200-3234
   (`l33ac`, `ua_open_art`) to answer whether a partial design `8X8DB.CTL` falls back per set. Record the
   answer in a new `docs/por-wall-art-q1-trace.md`. No engine change.
3. **Shape comparison (B gate).** Add `tools/por_wall_shape_compare.py` with `tests/test_por_wall_shape_compare.py`.
   It would compare one PoR 70-tile bank (`tools/por_8x8d.py` `decode_tiles`) with one FRUA set's piece
   shapes (`tools/wall_extract.py` `piece`) on silhouette only, without palette. This tests T4.1 Q9 and the
   70-versus-48 question. Output is observation only.

---

## 8. Caveats

- The counts are static and come from one install. Nothing was run in OpenUA.
- The LOAD_PIECES link and the ECL-to-area mapping are hypotheses, and most ECL walks are incomplete (section 2.4).
- The 70-versus-48 comparison and the 193 KB figure are arithmetic on repo facts, not evidence about FRUA's
  visual result.
- The helper's 8X8D flag records each failed check, so one block counts four flags. The "44 usable blocks"
  figure is the number of blocks that pass every check.
- Tests: `tests/test_por_wall_art_counts.py` (synthetic plus a real-install test that skips without
  `OPENUA_POR_INSTALL`). See the notes index and the tools overview for the row.

## Changes made

Added `tools/por_wall_art_counts.py`, `tests/test_por_wall_art_counts.py`, and this document. Added one row
and updated the tool count (34 to 35) in `docs/por-tools-overview.md`; added the new tool to
`EXPECTED_TOOLS` in `tests/test_por_tools_overview.py`; added this note to `docs/por-notes-index.md`. No
commit, no push, no edit to `docs/por-conversion-plan.md`, `tools/por_area_save.py`,
`tools/por_event_probe.py`, `tools/por_text_*.py`, or their tests. Counts were written only under
`data/work/por-wall-art-counts/`.
