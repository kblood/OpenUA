# Greybox wall and renderer claims vs OpenUA results (task G2)

**Status: CLAIM LIST. No test was run. `playable: false`. Binds no wall slot and no art.**
Date 2026-11-24. Plan: [gfx-port-plan.md](gfx-port-plan.md). Input: Greybox research notes and source
(read only), OpenUA notes and tool docstrings (read only). Nothing under `C:\Modding\GoldBox`, the retail
install, or `data/` was written. No emulator was started.

## Abbreviations and scope

- `GB` = `C:\Modding\GoldBox`. `RES` = `GB\docs\engine\research`. `LDR` = `GB\packages\engine\src\loaders`.
  `DAXF` = `GB\docs\dax-format.md`.
- `OU` = `C:\Modding\OpenUA`. `m2` = `OU\docs\por-m2-first-view-analysis.md`. `wad` = `OU\docs\por-wall-art-delivery.md`.
- `geom` = `RES\firstperson-wall-geometry-cok.md`. `walk` = `RES\firstperson-wall-walk-cok.md`.
  `ovr030` = `RES\decompile-ovr030-3d-renderer.md`.
- Line numbers are as read on 2026-11-24.

**Scope tags** (where the claim comes from, not what PoR does):
- `[CoK/COAB]`: Champions of Krynn or Curse of the Azure Bonds (the same pre-DQK Gold Box renderer). Applied
  to PoR only as a hypothesis unless an OU result says otherwise.
- `[DoK]`, `[NWN]`, `[C64]`, `[DQK output]`: other titles, platforms or output targets.
- `[PoR]`: Pool-specific evidence, from OU results or from a Greybox note about PoR.
- `[OU-FRUA]`: OpenUA's own FRUA-side fact, listed because the piece model needs both sides.

**Verdict vocabulary** (against OU results only):
- `AGREES`: an OU result reproduces the claim. "fit" means the result is a fit to the same captures
  the rule was shaped on (see `m2` and the evidence-status row 5 caveat), not an independent prediction.
- `DISAGREES`: an OU observation or retail-byte count contradicts the claim as applied to PoR.
- `PARTIAL`: some part agrees and some part is open.
- `UNTESTED`: no OU result. Each one needs a test (named in the claim or in section K).

---

## A. WALLDEF record and block layout

1. **Record = 780 bytes = `byte[5][156]`; a block is k whole records.** `[CoK/COAB]` `LDR\walldef.ts:20-25, 63-70`;
   `geom` section 6.1 (line 349); `ovr030` line 85. PoR: `tools/por_walls.py` (`WALLDEF_RECORD = 780`, header);
   `wad` section 2.2: 38 blocks, 42 records, 32,760 bytes, every block whole records.
   **AGREES** (static counts; the 5x156 shape is exercised by the 820/820 fit, see claim 2).

2. **Record grid is 5 slices x 156 columns, row-major.** `[CoK/COAB]` `LDR\walldef.ts:74-76`; `geom` section 3 (line 157).
   PoR: `OU\tools\por_view_predict.py` reads 5 x 156 row-major (its docstring); `m2` line 19 table.
   **AGREES (fit only).**

3. **All-zero trailing records are trimmed; a block never goes below one record.** `[NWN]` `LDR\walldef.ts:80-97`.
   PoR: no observation. **UNTESTED.** Test T-A3: count all-zero 780-byte records per PoR WALLDEF block with
   `tools/por_wall_binding.py` `read_walldef_blocks(install, area)` (`por_wall_binding.py:170`), areas 1-8.
   A zero-filled record would be a padding candidate and would change any record-count rule (claim 15).

4. **C64 WALLDEF is not a fixed 5x156 grid.** `[C64]` `RES\c64-walldef-format.md` section 1 (lengths do not divide
   by 780), section 0 (DoK oracle). The C64 Pool row (line 140): 18 ids, 21,329 bytes. Pool has no `0xF0` escape
   at all (lines 265-267). This is the C64 release only.
   **UNTESTED for DOS PoR; out of scope** for the DOS test set. Do not carry it over to the DOS release.

## B. GEO cell layout, edges, and slot to set and variant

5. **GEO block = 1026 bytes: a 2-byte size field (1024) and four 256-cell planes; 16x16 map.** `[CoK/COAB]`
   `ovr030` lines 83-84; `geom` section 5.2 (lines 264-272). PoR: `OU\tools\por_map.py` `decode_gen1_geo`
   (docstring, size field 1024); `wad` section 2.1 (29 of 29 GEO blocks decode to 1026 bytes).
   **AGREES** (static).

6. **Plane 0 = N<<4 | E; plane 1 = S<<4 | W; plane 3 = four 2-bit door fields (dir0 bits 0-1, dir2 bits 2-3, dir4 bits
   4-5, dir6 bits 6-7).** `[CoK/COAB]` `geom` lines 264-272; `geom` lines 278-284 flag that `LDR\geo.ts` reads it
   differently. PoR: `por_map.py` lines 199-218 use the same nibble and 2-bit layout, and say the compass names are "not
   established" for PoR. `OU\docs\por-label-mirror-check.md` line 11: the identity labels match 820 of 820 views; the
   three reflections match 1 of 717 discriminating views. So the chirality of the labels is supported.
   **AGREES** on layout and chirality (fit). The rotation (90 or 180 degrees) is **UNTESTED**: the same note says
   rotations are invariant for first-person views, so it needs an automap or overhead observation.

7. **Plane 2 is a backdrop, zone or special byte, not a wall plane.** `[CoK/COAB]` `geom` line 270.
   PoR: `por_map.py` keeps it raw ("event/backdrop byte"). **UNTESTED** (no PoR meaning established).

8. **Off-map reads: open (0) only when the ECL block id is 0 or 10; otherwise coordinates clamp-wrap
   (> 15 becomes 0, < 0 becomes 15).** `[CoK/COAB]` `walk` lines 77-91; `ovr030` lines 62-63.
   PoR: `OU\tools\por_view_predict.py` line 70 implements the literal clamp-wrap and an `open` mode, and reports both
   (`--offmap`). `m2` line 91: wrap explains marginally more than open (2 views differ).
   **PARTIAL.** The wrap-or-open choice is tested only as a global mode; the ECL-id condition is **UNTESTED**.
   Test T-B8: run `tools/por_view_predict.py` with `--offmap wrap` and `--offmap open` on each area's survey, and group the
   per-area winner by whether that area's ECL block is 0 or 10 (area n = ECL n is an OU assumption, `wad` section 6, U1).
   Inputs: the survey folders under `data/work/por-survey/` (listed in `m2`).

9. **Slot to wall set and variant: `wallset = (slot-1) / 5` (0..2), `slice = (slot-1) % 5` (0..4); slots 1..15;
   slot 0 is open.** `[CoK/COAB]` `geom` lines 41-42, 121-127, 154-155; `walk` section 2.1; `ovr030` lines 47-48.
   PoR: `tools/por_walls.py` header (row and set arithmetic "taken from GoldBox's CoK evidence", recorded as an index,
   not a binding); the arithmetic is used inside the 820/820 fit.
   **AGREES (fit only).** The formula is never ablated. Test: section K, P-3.

10. **All 15 wall slots are present on GEO edges.** `[CoK/COAB]` `geom` section 4 (slots 1..15).
    PoR: `wad` section 2.1 (slots 1 to 15 all present; 12,798 non-zero edges).
    **AGREES** (static; the range matches).

11. **The five rows are wall-graphic variants, not depth. Depth is three passes, Far (2 cells ahead), Mid (1 ahead)
    and Near (the party cell), painted far to near.** `[CoK/COAB]` `geom` section 2 (Q1, lines 101-132); `walk`
    section 1 (line 73); `ovr030` lines 17-25.
    PoR: `m2` line 91 and `OU\docs\por-conversion-plan.md` lines 202-203: the reversed draw order costs 85-93 % of
    cells, so the order is load-bearing in the fit.
    **AGREES** (fit with ablation).

## C. Wall set and symbol set to tile binding

12. **Three WALLDEF sets per area come from the three operands of the ECL Pieces opcode, in order: set 1, set 2, set 3.**
    Operand `0xFF` leaves the set empty (Reset). `[CoK/COAB]` `walk` lines 377-402 (`ovr003.cs:501`); section 3.4
    (lines 436-447: the block ids are ECL data, not a table).
    PoR: `OU\docs\por-m2-first-view-analysis.md` save-patch table (offsets 1013, 1015, 1017 for the WALLDEF ids and
    5525, 5527, 5529 for the Pieces operands); the survey fit uses the operands as sets 1, 2, 3 (`m2`, areas 1-8).
    **AGREES** (order, fit). The ECL operand width is **UNTESTED**: `m2` shows PoR operands as 16-bit words
    (`37 00 s1 00 s2 00 s3`), and the CoK `vm_GetCmdValue` reads are not checked against that encoding.
    Test T-C12: decode the Pieces operands with `tools/por_loadpieces_census.py` (`census_archive`) and compare the
    decoded words with the `m2` values for areas 2 and 3.

13. **Sentinel 0x7F in the set-1 operand means "load WALLDEF block 0 as set 1" (a default blank set).** `[CoK/COAB]`
    `walk` lines 390, 400-402; `walk` section 6 table (line 602).
    PoR: `m2` line 123 and `wad` section 2.4 (line 131): operand 127 is refused by the PoR loader (area 3).
    **DISAGREES.** The PoR loader refuses 127, and nothing seen so far shows the CoK special case.
    Test T-C13 (static): list the WALLDEF block ids in `WALLDEF1..8.DAX` (`tools/por_walls.py` census). If no archive
    holds a block id 0, the CoK branch has no target in PoR.

14. **Sets 1 and 3 (and 2) pair 1:1 with the 8X8D block of the same id when the WALLDEF block has one record.**
    `[CoK/COAB]` `geom` lines 333-339; `walk` lines 343-351.
    PoR: `m2` survey section: set 1 explained 89-92 % and set 3 85-100 % of ids by `tile = id - fix[set]` in the bank
    paired by this rule (`OU\docs\por-evidence-status.md` row 3).
    **AGREES** for sets 1 and 3 (fit). Set 2 is weaker (`m2`: areas 4, 6, 7, 8 at 14/23, 21/35, 17/28, 3/10).

15. **Multi-record WALLDEF block B pairs with 8X8D blocks B*10+1 .. B*10+k.** `[CoK/COAB]` `geom` lines 333-335;
    `walk` lines 343-349; `RES\dok-wall-art-cross-disk.md` (DoK, cross-disk, for context).
    PoR: `m2` binding section: `block*10+i+1` fails. `WALLDEF3` block 0 record 1 needs `8X8D3` block 2, which is absent
    (`8X8D3` holds 1, 3, 5, 101-103); 2,336 rows have no bank.
    **DISAGREES** (for PoR, on the static archive inventory). Test T-C15: list the 8X8D block ids in every
    `8X8D1..8.DAX` (`tools/por_8x8d.py` `check_block`, `por_8x8d.py:148`) and check every multi-record WALLDEF block
    (the record counts in `wad` section 2.2 imply at least one in each of areas 3, 4 and 5) against `B*10+1..B*10+k`.

16. **Relocation: a WALLDEF byte >= 0x2D gains `symbol_set_fix[set] - symbol_set_fix[1]` (0, 0x46 or 0x8C for sets 1, 2,
    3), taken mod 256.** `[CoK/COAB]` `geom` lines 357-371; `walk` lines 327-334; `LDR\tiles8x8.ts` lines 167-168.
    PoR: `OU\tools\por_view_predict.py` docstring (`byte + fix[s] - fix[1]` mod 256); the fit uses it (820 of 820).
    **AGREES** (fit). For multi-record blocks the Greybox notes disagree (claim 17), and PoR is **UNTESTED**
    (`m2` line 189: the views "cannot tell a +0x46 offset from +0" for set 2).

17. **Relocation for a multi-record block: one offset for all k records (the call's set) vs a per-set offset.**
    `[CoK/COAB]` `walk` lines 335-341 (the call's set offset for all k records); `geom` section 6.1 (implies per-set).
    **Greybox internal DISAGREEMENT.** PoR: the area-5 two-record case is an OU hypothesis (`m2` section "Area 5", lines
    177-190); no PoR test separates the two readings.
    **UNTESTED.** Test T-C17: `tools/por_view_predict.py --wd-spill` (existing) on the area-5 survey, with the set-2 offset
    changed from 0x46 to 0 and back; compare the explained share. The `m2` note says the views cannot tell them apart, so
    expect no difference and record that.

18. **symbol_set_fix = {0x01, 0x2E, 0x74, 0xBA, 0x100}; id ranges 0x01..0x2D to set 0, 0x2E..0x73 to 1, 0x74..0xB9 to 2,
    0xBA..0xFF to 3, 0x100..0x127 to 4.** `[CoK/COAB]` `geom` lines 364-378; `walk` lines 353-363.
    PoR: `OU\tools\por_index_relation.py` lines 97-100 and `por_view_predict.py` lines 145-147 (same table).
    **AGREES** (constants). Each set's id band is exactly 70 ids wide (0x2E..0x73, 0x74..0xB9, 0xBA..0xFF), which matches
    the 70-tile banks (claim 26).

19. **Tile index = id - symbol_set_fix[set].** `[CoK/COAB]` `geom` line 378; `walk` line 362; `LDR\tiles8x8.ts` lines 167-168.
    PoR: `OU\docs\por-evidence-status.md` row 3 (reproduced-from-captures): holds for 85-100 % of ids per set in the
    synthetic survey; set 2 weak in areas 4, 6, 7, 8. `m2` shift section: the modal shift equals `SYMBOL_SET_FIX` in
    every set on areas 2, 4, 8 (`tools/por_h2_shift.py`). Exceptions repeat across maps: set 1 ids 103/104 and 46/47;
    set 2 ids 149 and 165; set 3 ids 208-210 (`m2`, survey section).
    **AGREES** (fit with exceptions). Not an independent prediction (`m2`, evidence-status caveat).

20. **Set 0 bank is 8X8D block 0xCB (= 203) and set 4 bank is 0xCA (= 202); both are loaded at boot and are not
    per-dungeon.** `[CoK/COAB]` `walk` lines 364-375 (`seg001.cs:309-310`).
    PoR: `m2` (set-0 section and the binding section) identifies the set-0 bank as `8X8D1` block 203, and `m2` line 221
    names "the set-0 bank rule beyond 8X8D1/203". **AGREES on the bank identity.** Whether set 0 is "game-global" for PoR
    is **UNTESTED**. Set 4 is **UNTESTED** (see claim 23: no WALLDEF entry can reach it, and no set-4 id has been seen).

21. **Set-0 tile index is id - 1 (fix[0] = 1), for every set-0 id that has a bank tile.** `[CoK/COAB]` `geom` line 378
    and `walk` line 362 (by formula).
    PoR: `m2` line 97: the rule holds for only 43-63 % of set-0 ids that have a bank candidate; many set-0 ids have no
    tile in any installed block (flat or procedural cells). `m2` line 221: 14-16 of about 20 candidates matched.
    **DISAGREES** (as the sole rule for set 0). Test T-C21: `tools/por_wall_binding.py` (table over all records, set-0
    rows, bank 203) and `tools/por_h2_orphans.py` on the existing surveys, split by id, to see which set-0 ids fail and
    whether they are the flat or procedural cells.

22. **Ids 0x01..0x2D are reserved: 0 = none, 1 = border, and they are never tiles (the lookup returns null below 0x2D).**
    `[CoK/COAB]` `LDR\walldef.ts` lines 11-13, 26-27, 44-48, 55-57. The Greybox geometry and walk pseudocode disagree:
    they blit any id > 0 and route 0x01..0x2D to set 0 (`geom` lines 159, 377; `walk` line 360).
    PoR: `m2` line 212: every observed mismatch is an out-of-bank row, and the set-0 bytes 0x01..0x2A are the ones that
    point into the set-0 bank (`8X8D1` block 203). **DISAGREES** with the `walldef.ts` reading; **AGREES** with the
    geometry and walk reading. Greybox internal DISAGREEMENT (section I).
    Test T-C22: in the existing surveys, check whether cells predicted from ids 1..0x2C (set 0) show bank-203 tiles
    (`tools/por_view_predict.py` per-id tallies, `m2` lines 209-215).

23. **WALLDEF entries are single bytes, so no WALLDEF entry can name a tile at 0x100 or above after relocation.**
    `[CoK/COAB]` `geom` lines 433 and 448-451 (the relocated value is masked `&0xff`); `walk` line 361 (set 4 is
    0x100..0x127). PoR: the largest WALLDEF byte seen is 255 (`wad` section 2.2, max-id column); OU has no set-4 reference.
    **AGREES** (static: a byte cannot hold 0x100). Greybox's own `LDR\walldef.ts:55-57` does not mask (it returns
    `value + base`), so it could return a value above 0xFF; see section I.

24. **The DAX format stores no transparency flag; transparency is a renderer choice (index 13 is keyed only when the
    caller asks for it).** `[CoK/DoK]` `DAXF` section 3 (lines 155-160: pixels are plain indices); `LDR\tiles8x8.ts`
    lines 50-58 (the `transparentMagenta` option, off by default). PoR: the 8X8D pixel layout has no flag field (the
    17-byte header, claim 25). Its key value is claim 27. **AGREES** (static; the key is a rendering choice).

25. **Block framing: a 17-byte header (height 8, width/8 = 1, x and y 0, count at byte 8, 8 bytes of metadata), then
    N tiles of 32 bytes, with `length = 17 + 32*N` exactly.** `[CoK/COAB]` `LDR\tiles8x8.ts` lines 15-16 ("VERIFIED by
    render") and 75-95; `DAXF` section 4a (lines 169-191, "734/734 single frames").
    PoR: `por_8x8d.py` `check_block` enforces the same rule. 44 of 45 blocks pass; the flagged block is in area 1 with four
    failed checks (`wad` section 2.3). **AGREES** (static).
    **Greybox internal DISAGREEMENT:** `DAXF` section 4b (lines 221-227) describes 8x8 strips as 16 px wide with an `8k+1`
    payload, and labels that "ASSUMED". That contradicts section 4a, `tiles8x8.ts` and the PoR counts. Treat section 4b
    as stale for 8X8D.

26. **A wall bank holds 70 tiles.** `[CoK/COAB]` `geom` lines 344-348 (PARTIAL, "70 is the working figure");
    `RES\cok-wall-block23-restyle-2026-10-26.md` (CoK DOS block 23 frames as exactly 70 tiles).
    PoR: 42 of 44 usable PoR 8X8D blocks have exactly 70 tiles (`wad` section 2.3; `por_8x8d.py`).
    **AGREES** (static). The other two blocks differ; see the `wad` section 2.3 counts.

27. **Colour index 13 (EGA magenta, 0xD) is the transparent key on wall tiles.** `[CoK/COAB]` `LDR\tiles8x8.ts` lines 26,
    50-58, 73 (the option is off by default); `LDR\cokWallPort.ts` lines 174-183 (maps 13 to HLIB key 255);
    `RES\cok-wall-block23-restyle-2026-10-26.md` (runtime mask = source index 13; 655 cells in block 23),
    `RES\cok-wall-block31-restyle-2026-10-26.md` (930 transparent cells), `RES\cok-wall-block32-restyle-2026-10-26.md`
    (2,236 cells).
    PoR: `m2` lines 164-176: all 50 orphan cells in five surveys differ from the predicted tile only at 0xD pixels
    (hypothesis, "consistent with data"); lines 194-199: the 0xBE/0xBF "inconsistency" is explained by the 0xD wildcard
    (372 of 372 occurrences); line 214: 745 id comparisons, 646 exact, 99 only through 0xD, 0 failures.
    Open: 11 key pixels with other colours were not examined (`m2` lines 173-175).
    **AGREES** (hypothesis, consistent with data). **OU internal DISAGREEMENT:** `OU\docs\por-conversion-plan.md` line 17
    calls the 0xD key "established"; `OU\docs\por-evidence-status.md` row 4 labels it "hypothesis". Use the evidence-status
    label.
    Test T-D27: (a) `tools/por_view_residual.py` on the existing GEO2 15 and 20 surveys, to classify the 11 non-0xD key
    pixels; (b) `tools/por_h2_orphans.py` on the same surveys, to confirm the 50-of-50 count on other maps. Retail-only
    check: count index-13 pixels in each PoR bank with `por_8x8d.py` `decode_tiles` (`por_8x8d.py:169`).

28. **Pixel values index a 16-entry palette; no palette is stored in the DAX file.** `[CoK/DoK]` `DAXF` lines 313-314
    (no palette in the file) and 343-349 ("colors render correctly", verified for CoK and DoK).
    PoR: the palette-index count is 16 (`m2` lines 9-10: a screenshot of 16 EGA colours); the PoR banks have no palette
    bytes (the exact `17 + 32*N` length, claim 25). **AGREES** (16 indices, no palette bytes). The RGB values for PoR are
    claim 29.

## D. Palette

29. **The palette is the 16 fixed IBM EGA colours, brown at index 6 (AA5500); RGB table as in `DAXF` section 5.**
    `[CoK/DoK]` `DAXF` lines 311-331; `LDR\tiles8x8.ts` line 215 (`makeEgaPalette`); `LDR\cokWallPort.ts` lines 97-99 and
    167-172 (EGA 16 relocated to base 32 in the DQK output).
    PoR: `OU\tools\por_8x8d.py` docstring: the IBM default is "an assumption for review only", and "nothing here establishes
    that the palette ... matches the PoR screens". `OU\docs\por-coverage-matrix.md` (8X8D row): "palette is assumed IBM
    EGA". `RES\pool-verified-release-contract.md` lines 107-110 calls PoR's graphics a "calibrated DOS-EGA source" (no RGB).
    **UNTESTED** (RGB values). Test T-E29a (offline, existing data): take `data/work/por-survey/run1/01-start.png` (a
    pixel-doubled EGA screenshot, `m2` lines 1-6), undo the 2x, read the RGB of each of the 16 index colours and compare
    with the IBM table. Caveat: the capture came from DOSBox-X, whose default EGA palette is the same table, so a match shows
    agreement with the emulator, not with the original machine.
    Test T-E29b (static, needs a new tool): search PoR's program code for EGA palette writes (INT 10h AX=1000h or 1002h, or
    OUT 3C0h sequences). Gap: `START.EXE` may be packed, and no OU tool does this yet.

30. **Single-source graphics: PoR uses one EGA source for every class, with no alternate mode.** `[PoR]`
    `RES\pool-verified-release-contract.md` lines 107-110 ("pool-single-source-graphics").
    **UNTESTED** as a graphics claim in OU, but consistent with the one-palette observation in claim 28.

## E. Piece placement and grid geometry

31. **The first-person view is an 11x11 grid of 8x8 cells (draw-grid columns and rows 0..10), with the tile origin at
    `((col+3)*8, (row+3)*8)`: the grid starts at pixel (24, 24) and spans 88 x 88 px.** `[CoK/COAB]` `geom` lines 61-76, 97,
    159 (guard `0..10`); `OU\tools\por_view_predict.py` (`CELLS = 11`, `GRID_MAX = 10`).
    PoR: `m2` line 11 ("the 88x88 region at frame (24,24), i.e. an 11x11 grid of 8x8 cells") and line 19 (15 distinct cells
    across 121); `OU\docs\por-conversion-plan.md` line 201 (820 of 820 views pixel for pixel).
    **AGREES** (observed in one view, and by the fit).

32. **The CoK viewport is a 168 x 168 px box (x and y from 8 to 176); pieces fill it.** `[CoK/COAB]` `geom` lines 55-95
    (lines 85-90 say large pieces "extend ... to fill the whole 8..176 box"; the clip box is "the true bound").
    PoR: the observed first-person region is 88 x 88 at (24, 24) (`m2` line 11). Nothing in OU shows a 168 box.
    **DISAGREES** (for PoR's first-person view). Also a **Greybox internal DISAGREEMENT**: lines 159 and 197-202 cap the
    grid at columns and rows 0..10, so the largest pixel reached is 112, not 176.
    Test T-F32: in the existing survey frames, check whether any pixel outside x 24..112, y 24..112 changes between views
    of the same map, apart from background rows (frame PNGs under `data/work/por-survey/`; a short script over the
    pixel-doubled captures, using the `m2` method).

33. **Piece anchors (COL_BASE for pieces A..J) = 5, 4, 6, 4, 2, 7, 2, 0, 9, 5; ROW_BASE = 4, 3, 3, 3, 1, 1, 1, 0, 0, 4.**
    `[CoK/COAB]` `geom` lines 173-184 and 207-218 (table 3.1 and the pixel rectangles); `walk` section 2.4 (line 261).
    PoR: `OU\tools\por_view_predict.py` lines 164-165 hold the same numbers; the 820/820 fit depends on them.
    **AGREES** (fit). Not ablated (section K, P-1).

34. **Piece run sizes (rows x columns): A 2x1, B 4x1, C 4x1, D 4x3, E 8x2, F 8x2, G 8x7, H 11x2, I 11x2, J 2x1. They cover 156
    columns, in runs of 2, 4, 4, 12, 16, 16, 56, 22, 22, 2 from base offsets 0, 2, 6, 10, 22, 38, 54, 110, 132, 154.**
    `[CoK/COAB]` `geom` lines 146-148, 173-190 (the sum is checked at line 186); `walk` section 2.4.
    PoR: `por_view_predict.py` lines 157 and 161-162 hold the same values; fit.
    **AGREES** (fit). Not ablated (section K, P-1). The 156-column layout is claimed for PoR only through this fit.

35. **Piece 9 starts at column 154 (the table) or at column 1 (the text).** `[CoK/COAB]` table value 154 (`geom` table
    line 154; `walk` `idxOffset[9]`); `geom` lines 168-169 say "the 11th `idxOffset` entry (`1`) is the start used by piece 9".
    **Greybox internal DISAGREEMENT.** PoR: `por_view_predict.py` defaults to 154 and offers `--piece9-start 1`; no OU doc
    records which reading fits better (searched: none).
    **UNTESTED.** Test T-F35 (existing tool, no code): run `tools/por_view_predict.py EXPLORE_DIR --install POOLRAD --area N
    --wd-set1 ...` once with `--piece9-start 154` and once with `--piece9-start 1` on each survey, and compare the "drawn
    cells explained" share (section K, P-2).

36. **Piece pixel rectangles (derived from claims 33-34): far front 8x16, far side 8x32, mid front 24x32, mid side 16x64,
    near front 56x64, near side 16x88.** `[CoK/COAB]` `geom` lines 207-218 (arithmetic from the constants).
    PoR: not measured per piece. The 88 x 88 grid (claim 31) and the fit imply the same extents. **UNTESTED** per piece;
    test in section K, P-4.

37. **Depth-pass lateral steps: far fans step 2 per cell, mid scans step 3, near scans step 7 (`var_12` = -6, -3, 0 and
    -7, 0, with mirrors).** `[CoK/COAB]` `walk` lines 102-225 (the loop bodies); `geom` lines 318-320.
    PoR: fit (the 820/820 uses these steps). **AGREES** (fit).

38. **Facing and direction model: 8-way compass deltas; party facing is even (N 0, E 2, S 4, W 6); `left = (f+6)%8`,
    `right = (f+2)%8`, `behind = (f+4)%8`.** `[CoK/COAB]` `geom` lines 248-259; `walk` lines 46-54.
    PoR: `OU\docs\por-label-mirror-check.md` (chirality, see claim 6); the facing labels E2 and W6 appear in
    `OU\docs\por-label-mirror-check.md` line 17. **AGREES** for chirality. The global rotation is **UNTESTED** (claim 6).

39. **Background: sky and floor colour blocks drawn before any wall; the sun and moon sprites are drawn only outdoors, when
    the sky colour is 11.** `[CoK/COAB]` `geom` lines 79-82; `ovr030` lines 65-79.
    PoR: `OU\docs\por-conversion-plan.md` line 239: sky colour 15 in area 1 and 11 in areas 2-8 (a procedural model with
    rows 0-4 sky, row 5 horizon, rows 6-10 floor). The sky value 11 matches the `ovr030` outdoor condition (AGREES on the
    value, areas 2-8 only). `m2` lines 201-208: a non-uniform 8x8 horizon pattern in view row 5 that matches no installed
    tile; the Greybox colour-block description has no such cell.
    **PARTIAL.** The sky value AGREES; the horizon cell is **UNTESTED** against Greybox (an OU finding with no Greybox
    counterpart). The sun and moon sprites are **UNTESTED** for PoR.

40. **PoR's 88 x 88 regional viewport (DrawAreaMap) is rendered from GEO5 wall masks and 8X8D1 block 202.** `[PoR]`
    `RES\pool-verified-release-contract.md` lines 107-110. OU's first-person evidence cites block 1 of `8X8D1..3` and block 203
    of `8X8D1` (`m2` lines 47-52), not block 202.
    **UNTESTED** (no OU result on the regional view). Test T-F40: `tools/por_view_tiles.py` on a regional or overland
    capture, if one exists under `data/work/`; the question is whether its cells are bank-202 tiles.

## F. Other titles and inter-disk rules (not PoR; listed so they are not carried over)

41. **Wall block ids are per archive; the same id can hold different wall pools on different WALLDEF disks (CoK id 23).**
    `[CoK]` `RES\dok-wall-art-cross-disk.md` lines 46-52; `LDR\cokWallPort.ts` lines 205-245.
    PoR: OU resolves the area's own archive (`WALLDEF<n>`; `por_wall_binding.py` `read_walldef_blocks(install, area)`).
    **UNTESTED** for PoR: no OU check looks for same-id, different-content pairs across `WALLDEF1..8`.
    Test T-G41: identity scan. For every block id that appears in more than one `WALLDEF<n>.DAX`, compare the bytes (with
    the `por_wall_binding.py` reader). Zero collisions would be the DoK pattern; any collision means the per-area rule is
    needed.

42. **DoK has 5 WALLDEF and 8X8D archives against 3 ECL disks; a cross-disk lookup is safe only with no collisions.**
    `[DoK]` `RES\dok-wall-art-cross-disk.md` lines 17-44. **Not applicable to PoR** (PoR uses one archive per area number).

43. **DQK output routes bank letters by a threshold: id <= 9 opens 8X8DB, id > 9 opens 8X8DC.** `[DQK output]`
    `LDR\cokWallPort.ts` lines 55-76 and 89-95. **Not applicable** to the PoR analysis.

44. **Two-set mode: when the flags at 0x4BE7 and 0x4BE8 are both 1, the Pieces operand for set 2 is skipped.** `[CoK]`
    `walk` lines 404-417; `LDR\cokWallPort.ts` lines 33-37. PoR has no known equivalent flag; OU uses the area-5 spill
    hypothesis instead (`m2` lines 177-190). **UNTESTED** for PoR. Test T-G44: find the PoR flag bytes (needs a static read
    of PoR's ECL and code; no OU tool yet). Keep it open.

## G. Piece model claims (FRUA side and the comparison)

45. **A FRUA wall set has 48 pieces; each piece is an 8-byte header and raw 8-bpp indices into the shared dungeon palette;
    the piece roles are not in one table.** `[OU-FRUA]` `OU\tools\wall_extract.py` docstring (lines 4-18);
    `OU\docs\dungeon-view-wall.md` lines 184-187 (idx 1 = 8x8 solid, idx 6 and 7 = 16x56 wedges, idx 8 = 56x56 wall,
    idx 42 = door) and line 401 (slot 0 uses far idx 2 with near idx 30); `OU\docs\por-frua-target-mapping.md` section 3.
    PoR: nothing yet. **UNTESTED.** Needs a local copy of FRUA's `8X8DB.CTL` (not in this repo).

46. **The FRUA dungeon view is an 88 x 88 hole, the same extent as PoR's view.** `[OU-FRUA]` `OU\docs\dungeon-view-wall.md`
    lines 147 and 192 ("the 88px hole", "the 88x88 hole").
    PoR: 88 x 88 (claim 31). **AGREES** on the extent only.

47. **FRUA picks a wall piece by group = (w-1)/5 and facet = (w-1)%5, the same arithmetic as PoR's wallset and slice.**
    `[OU-FRUA]` `OU\docs\por-frua-target-mapping.md` section 6, items 3-5 (boot.c:13605-13625).
    PoR: claim 9. **AGREES** on the arithmetic. The meaning of facet i in FRUA and slice i in PoR is **UNTESTED** (is PoR
    slice 2 a door, and FRUA facet 2 a window?). Test P-3.

48. **Predicted shape mismatch: PoR's near side is 16 x 88 (11 rows) and near front 56 x 64 (8 rows x 7 cols); FRUA's near
    wedge is 16 x 56 and its near wall is 56 x 56.** Derived from claims 34, 36 and 45.
    **UNTESTED** (a predicted disagreement, not an observed one). Test P-4.

49. **One PoR slice (one record, one row) has 156 columns; each piece reads a run of them; a bank has 70 tiles; so one slice
    uses at most 70 distinct tiles.** `[CoK/COAB]` `geom` lines 186-190 (156 columns) and 344-348 (70 tiles); `wad` section 2.3.
    PoR: not measured. **UNTESTED.** Test P-5.

---

## H. Files reviewed that carry no wall claim

- `RES\pool-runtime-overlay-map.md`: VROOMM overlay addresses only (no wall data).
- `RES\pool-symbol-runtime-bytematch.md`: one PoR symbol (`operand_parser`), not a wall function.
- `RES\pool-of-radiance-to-frua-module-plan.md`: plan only; names "art IDs" (line 77) without wall rules.
- `RES\dok-wall-art-cross-disk.md`, `RES\c64-walldef-format.md`, `RES\cok-wall-block23/31/32-restyle-*.md`: used above for
  scope (CoK, DoK, C64) and the transparent-key counts; no PoR claim.
- `LDR\walldef.ts`, `LDR\tiles8x8.ts`, `LDR\cokWallPort.ts`, `DAXF`: sources of the claims above.

## I. Internal inconsistencies to fix (not claims)

- **Greybox:** `geom` lines 85-90 (pieces fill the 168 box) vs lines 159 and 197-202 (grid capped at 0..10).
- **Greybox:** `geom` section 3 text (piece 9 at idxOffset entry 1) vs its own table (154).
- **Greybox:** `geom` section 6.1 (per-set offset) vs `walk` section 3.2 (the call's offset for all k records).
- **Greybox:** `LDR\walldef.ts` (ids below 0x2D are never tiles) vs `geom` and `walk` (ids 1..0x2D route to set 0).
- **Greybox:** `LDR\walldef.ts:55-57` (`value + base`, no mask) vs `geom` line 433 (`&0xff`): only the masked form stays
  inside a byte (claim 23).
- **Greybox:** `DAXF` section 4b (16 px strips, "ASSUMED") vs section 4a and `LDR\tiles8x8.ts` (17-byte header, verified).
- **Greybox:** `ovr030` lines 96-98 (table bytes not yet confirmed in the binary) vs `geom` (CONFIRMED).
- **OpenUA:** `OU\docs\por-conversion-plan.md` line 17 ("0xD established") vs `OU\docs\por-evidence-status.md` row 4 ("hypothesis").

## J. Totals (this list)

- 49 claims, numbered 1 to 49. Verdicts (claim 22 is split between two verdicts, and claims 6, 12, 16, 20 and 38 each carry
  one verdict for the layout part and another for an open part; the primary verdict is counted):
  - AGREES: 27 (most are fit-level, not independent predictions).
  - DISAGREES: 4 (claims 13, 15, 21, 32), plus claim 22 on the `walldef.ts` side.
  - PARTIAL: 2 (claims 8, 39).
  - UNTESTED: 14 (claim 4 is out of scope for the DOS release).
  - Not applicable (other titles): 2 (claims 42, 43).
- No test was run. No file other than this note was written. No commit.

---

## K. The five claims whose test would unblock the most (the piece model)

These five decide how PoR's 8x8 tiles in an 11x11 grid relate to FRUA's 48-piece wall sets. Each names a test that uses
existing tools on retail bytes or on the existing survey folders under `data/work/` (which `m2` lists). None has been run.

**P-1. The 10-piece partition and anchors (claims 31, 33, 34).** Every piece rectangle, run offset and anchor is the CoK
table, and the 820/820 fit never ablates it. Test: (a) static: over all PoR WALLDEF records (`tools/por_wall_binding.py`,
`read_walldef_blocks` for areas 1-8), count how often each of the 156 columns is non-zero. Under the CoK partition the
near-front run (columns 54-109) and the near-side runs (110-153) should carry ids; a column range that is always zero in
PoR would show the partition is wrong for PoR. (b) ablation: `tools/por_view_predict.py` with a permuted partition (needs a
small option, a gap in the tool). Unblocks: which of the 10 roles PoR draws with which tiles.

**P-2. Piece 9 start, 154 or 1 (claim 35).** One concrete choice that changes every far-cap piece. Test: run the existing
`tools/por_view_predict.py EXPLORE_DIR --install <POOLRAD> --area N --wd-set1 ... --piece9-start 154` and the same with
`--piece9-start 1`, on each survey under `data/work/por-survey/`, and compare the "drawn cells explained" share. No code
change. Unblocks: the corner caps, which are drawn in every far view.

**P-3. Slot arithmetic and what each slice means (claims 9, 47).** The fit uses `wallset = (slot-1)//5` and
`slice = (slot-1)%5` and never tests them. Test: (a) ablate the formula in `por_view_predict.py` (swap slice and wallset, or
offset by one) and count the drop in explained share; (b) for each slice 0..4, tabulate the tile families seen in the
captures (door tiles 40-42 and 50, joint tiles 38 and 39, plain tile 12 and tiles 13-16, from `m2` lines 47-52). Unblocks:
whether PoR slices map to FRUA facets (plain, door, arch) at all, which is the mapping the converter needs.

**P-4. FRUA piece rectangles vs PoR piece rectangles (claims 36, 45, 46, 48).** Test (needs a local copy of FRUA's
`8X8DB.CTL`, not in this repo): `tools/wall_extract.py 8X8DB.CTL --sets 1,5,8` and read the height and `bpp_w` of pieces 1,
2, 6, 7, 8, 30 and 42. Compare with PoR's rectangles (8x16, 8x32, 24x32, 16x64, 56x64, 16x88). The predicted mismatches are
the near side (PoR 88 tall, FRUA wedge 56 tall) and the near front (PoR 8 rows, FRUA wall 7 rows). Unblocks: whether a FRUA
piece can be filled from a PoR tile grid at its own size, or needs a resample or a per-piece model.

**P-5. Distinct tiles per slice against 48, 70 and 156 (claim 49).** Test, offline on the retail archives only: with
`tools/por_wall_binding.py` (`read_walldef_blocks`) and `tools/por_8x8d.py` (`check_block`, `decode_tiles`), count for each
(area, block, record, slice) the distinct non-zero ids, how many fall in the set-0 band (1..0x2D), and how many are above
0xFF (expected none, claim 23). If each slice uses about 48 distinct tiles across its 156 columns, a 48-piece count is
plausible; if it uses about 70, the bank size is the unit. Unblocks: the number of FRUA piece slots that one PoR slice can
fill, which is the first number a piece-to-tile model needs.

**Why these five.** P-3 and P-1/P-2 are the geometry that the 820/820 fit rests on, and the fit has never been re-run with any
of them changed. P-4 is the only test that compares the two sides' piece sizes directly. P-5 gives the count the
48-versus-70 question needs. Claims 13, 15, 17, 21, 27 and 29 are also open, but they bind tiles and palette rather than the
piece model, so they come after these five.
