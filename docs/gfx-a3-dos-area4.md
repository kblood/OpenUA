# G-ART A3b: why the area-4 DOS check stopped at DISK READ ERROR, and the street view that now runs

**Status: A3b, 2026-11-27. `playable: false`.** Scope: the one-area design of PoR GEO4 block 21 run in the ORIGINAL DOS
"Unlimited Adventures" in the isolated work copy. Nothing under the retail or PoR install was written. No PoR codeword was
typed (the protection prompt got `test`). Nothing committed. Prior: [gfx-a3-all-areas.md](gfx-a3-all-areas.md) (section 5, the blocker).

Labels: **OBSERVED** = seen in a DOSBox-X screenshot or read from a file; **MEAS** = computed by a named command on named files;
**HYPOTHESIS** = not established.

## 1. Root cause

- **OBSERVED (screen + file):** the failing one-area design had GAME001 byte 48 = 4, so the engine loaded `GEO004.DAT`.
  With the same design renumbered to GEO015 (byte 48 = 15), BEGIN ADVENTURING places the party at 11,8 facing S with the
  street view drawn and no DISK READ ERROR.
- **MEAS:** the PoR module table assigns GEO4 block 21 to FRUA area **15** (`tools/por_game_module.py` `MODULE_TABLE`
  `(4, 21, 15)`; the slice's areas are 5..33). `tools/por_to_frua.py` uses `--area` both as the PoR `.DAX` number and as the
  design's area number, so it wrote GEO004 with start area 4.
- **HYPOTHESIS, from repo notes and `src/engine/boot.c` (~1552, "OVERLAND (level <= 4)"):** FRUA levels 1..4 are overland and
  5 and up are dungeon. The start of an area-4 design therefore took the overland path, and that path fails here.
- **Not identified:** which file the overland start path reads. No DOS trace was made. The install's `DISK2` holds
  `WILDCOM.TLB` and `TOPVIEW.TLB`; whether they are read here is a HYPOTHESIS. The fix does not depend on it.
- Consistent with the earlier run 22240: it added the slice's GEO005..033 but kept start byte 48 = 4 and still failed.

Files in each design folder (MEAS):

| folder | files |
|---|---|
| A3 one-area build (failing) | `GAME001.DAT` (start area 4), `GEO004.DAT` |
| fixed one-area design | `GAME001.DAT` (start area 15, entry 1), `GEO015.DAT` (same bytes as GEO004) |
| slice `run-por-art-v2/final/PORSLICE.DSN` | `GAME001.DAT` (start area 10), `GEO005.DAT`..`GEO033.DAT` |

Art sets (MEAS): the stock `8X8DC.TLB` holds ids 10..16 and `8X8DB.TLB` ids 1..9, in the install and in the work copy. Every
`art_sets` of the v2 area manifests (1, 2, 5, 7, 10, 13, 14, 15, 16) is present. The A3 plan ids for area 4 (10, 11, 15) are
present in the stock DC. The one-area DOS check spliced its sets into 14..16, as before, so set ids were not the cause.

## 2. The fix (data only)

`data/work/gfx-a3/dos/area-4/design-geo15/POR4B21.DSN`: `GEO004.DAT` copied to `GEO015.DAT`, and GAME001 byte 48 set to 15.
`tools/por_game001.parse_game001` reads it back as `start_area 15, start_entry 1`. No tool was changed.

## 3. Area-4 street view with its own PoR sets (OBSERVED)

Work copy: `por_frua_dos prepare --design ...design-geo15/POR4B21.DSN --replace`. `8X8DC.TLB` = area-4 sets in 14..16
(`data/work/gfx-a3/dos/area-4/8X8DC.TLB`, blit bearing, no swap). `BACK.TLB` = the v2 backdrop. START.DAT names POR4B21.DSN.
Roster: the 10 `.CCH` files from the `-r6` backup. Party: GENA. Position **11,8 facing S** (`08-begin-b.png`).

## 4. Comparison with a PoR reference

Metric as in A2d: pixels within 30 per channel. The DOS pane box is **FITTED** on area 2 (`56,107,232,320`) and also reported
on the A2c box (`56,107,234,322`).

The area-4 reference is **not a capture of a PoR save**. `data/work/por-survey/synth-area4-GEO4_21/views.jsonl` holds 60 views
from `por_explore` runs in which the emulator's RAM was edited to load GEO4 block 21 (`tools/por_synth_survey.py`,
`synthetic: true`). The game drew them with its own engine and art, so they are real PoR renders of this map, but with the wall
sets the game had loaded at the time. MEAS: `tools/por_render_view.py` reproduces all 60 at 100% pixels with WALLDEF sets 1/5/9,
and at 87.6% with the table's 1/3/20. So the reference art is **1/5/9**, not area 4's table sets.
Reference cell: source (8,11) facing S (view seq 3).

The DOS cell is design (11,8). The design transposes source x to row and source y to column, so **source S = design E**.
This is a HYPOTHESIS for the facing rule; the E test below supports it.

| DOS run (screenshot) | sets | facing | scan box | A2c box |
|---|---|---|---:|---:|
| blit, no swap (`08-begin-b.png`) | 1/3/20 | S | 40.95% | 40.61% |
| region0 + swap 11:14 (`12-r0f2-begin.png`) | 1/3/20 | S | 40.70% | 40.35% |
| region0 + swap (`13-r0f2-11-8-E.png`) | 1/3/20 | E | 42.73% | 41.70% |
| region0 + swap, diagnostic (`14-diag-159-E.png`) | 1/5/9 | E | 45.80% | 44.16% |

Reading: the facing change (S to E) gives a closed wall one cell ahead, as in the PoR capture. The art choice (1/3/20 against
1/5/9) moves the match only 3 points. The remaining gap is placement (the DOS band sits several rows higher than PoR's, the
A2b vertical-bearing issue) and the centre door, which is plain grey in DOS (no `door_bindings`, A2b). HYPOTHESIS for both;
not fixed here.

Side-by-sides (PoR | DOS | diff, red = mismatch) in `data/work/gfx-a3/dos/area-4/compare/`:
`side-by-side-area4-8-11-S.png`, `side-by-side-area4-8-11-S-r0f2.png`, `side-by-side-area4-8-11-src-S-vs-dos-E-r0f2.png`,
`side-by-side-area4-DIAG-159-dosE-vs-porS.png`. The PoR panel is the 88x88 index view mapped with the EGA standard palette (the
A2 stand-in). The numbers come from a scratch script, not a repo tool: `gfx_a2b_view_diff.sample_dos` and `match_dos`.

## 5. The area-2 v2 design is restored (final state)

`data/work/frua-dos-shots/T14f/15-final-v2-14-4-W.png`: PORSLICE v2 at 14,4 facing W, the same TLB and backdrop as A2d. Checked with
`tools/gfx_a2c_dos_por.py` on the W capture (`data/work/por-shots/step1.png`, scan box): **99.12%** (7676/7744), equal to A2d.

## 6. Window log (this task)

| PID | design | result |
|---|---|---|
| 18796 | area-2 v2 (before) | stopped after SAVE backup `data/work/frua-dos-backup-T14f` (18 files, hashes equal) |
| 24960 | area-4 GEO015, blit | street view 11,8 S; stopped after `-T14f-r2` (11 files) |
| 20552 | area-4 region0 + swap, 1/3/20 | 11,8 S and E; stopped after `-T14f-r3` (10 files) |
| 46488 | area-4 diagnostic, 1/5/9 | 11,8 E; stopped after `-T14f-r4` (10 files) |
| **17464** | **area-2 v2, left running** | 14,4 W (`15-final-v2-14-4-W.png`) |

## 7. Tests

Eight files, one pytest run: `test_gfx_dos_tlb.py`, `test_gfx_wallset_build.py`, `test_gfx_a3_report.py`, `test_gfx_a2d_variants.py`,
`test_gfx_a2c_variants.py`, `test_gfx_a2b_view_diff.py`, `test_por_game001.py`, `test_por_frua_dos.py`: 181 tests, 180 passed and
1 failed on the first run. The failure was `test_real_builds_give_nine_distinct_wall_sets` (11 instead of 9): two diagnostic builds
were written under `data/work/gfx-a3/area-4-r0f2*`, which that test globs. They were moved to `data/work/gfx-a3-variants/`, and the
test then passed (`test_gfx_a3_report.py` 10/10). No tool or test was changed.

## 8. Open

1. Identify the file the overland start path reads (a DOS-side trace, or a read of the engine path). Not done.
2. The residual mismatch on the E view: vertical placement (A2b bearing) and the door binding. Not done.
3. Which WALLDEF sets PoR uses for area 4: the table says 1/3/20, the captures used 1/5/9. Open.
