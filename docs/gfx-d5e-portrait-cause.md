# G-ART D5e: why the PoR portrait did not draw in DOS (T15.19), and the fix (2026-11-28)

**Status: the portrait IS drawn in DOS FRUA, OBSERVED (two screenshots below). The D5d failure was a binding error, not the file.**
Work copy only (`data\work\frua-dos\game`). No install touched, nothing committed, `playable: false`.

Labels: **OBSERVED** = seen in a DOSBox-X screenshot (path given); **MEAS** = computed from a file here;
**ASSUME** = a reading not checked; **HYPOTHESIS** = not settled.

## 1. Result in brief

1. **OBSERVED.** With the composite PoR portrait (HEAD2 block 8 over BODY3 block 8, 88x88, file `PICF1233.TLB`, the
   same bytes as D5d's `PICF1235.TLB`) bound to the right event, DOS draws it:
   - `data\work\frua-dos-shots\D5e\V2-03-begin.png`: the start cell (readout 12,9) fires PoR's own text 131 ("YOU BURST INTO AN
     ELEGANTLY PANELLED ROOM. A SMALL MAN SITS HUNCHED OVER A TABLE BY THE EAST WALL ... 'WELL?', HE DEMANDS. (WHAT DO YOU DO?)"),
     and the blond man with the pen is drawn in the picture pane.
   - `data\work\frua-dos-shots\D5e\V1-06-after-route.png`: the same composite bound to the orc combat (event 17, the walked
     one) shows the portrait with 'SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.'
2. **The cause (MEAS, from the files).** The D5d variants bound the wrong event records. `bind_bytes(geo, event, pic)` takes a
   **0-based** index (ENCR index), while the D5d text and the plan use **1-based** record numbers. The walk fires 0-based
   event **17** (the combat, 1-based record 18). D5d bound 0-based **2** (1-based record 3, the goblin message, hooked at
   cols 0-1, rows 9-10) and 0-based **18** (1-based record 19, the kobold combat, hooked only at col 0, row 7, which the walk
   never reaches). So the walked combat had no picture binding in any of the four variants, and the message bindings were never
   reached. The D5d "control" (D1) bound 0-based 17 and drew the orc, so the variants were not a like-for-like test either.
3. **The file was never the problem** (MEAS, section 3): same HLIB wrapper, same palette item, same item header, and the
   composite decodes (with a decoder written here, independent of the packer) to exactly the PoR source pixels.

## 2. The event indexing, checked three ways (MEAS)

| source | fact |
|---|---|
| `docs/geo-format.md` | a cell's MAP `special` byte N selects ENCR event N-1 |
| walls build GEO010 (`data\work\frua-dos-backup-D5e\PORSLICE.DSN\GEO010.DAT`, sha 63ef63de) | hook special 18 at cols 0-1 rows 11-13 -> index 17 (type 1, combat, text 2 'SEVERAL ORCS'); hook special 19 at col 0 row 7 -> index 18 (type 1, combat, text 7) |
| `data\work\gfx-T15b\keys\routes.json`, route `R_A3_orc_fight_only` | `fires`: event **17**, type 1, at PoR (13,1) (PoR x = row, y = col) |

Hook map used by the tool (`hooks_by_event`, 0-based index -> (col,row)):
index 2 (goblin msg, 1-based 3): (0-1, 9-10); index 3 (man msg, 1-based 4 'A SMALL MAN'): (9-10, 11-13);
index 8 (woman msg, 1-based 9): (5,3); index 17 (orc combat): (0-1, 11-13); index 18 (kobold combat): (0,7).

Note for the plan's bookkeeping (not edited here, the plan is read-only for this task): the D5d doc (`docs/gfx-d5d-title-portrait-dos.md`)
writes "record 2/18" and calls 18 the combat; in 0-based terms those are records 3 and 19. The combat the walk fires is record 18
(0-based 17). T15.10/T15.11's orc combat binding (`data\work\gfx-T15c\design-b`, 0-based 17 = 235) is the one that matches.

## 3. Static checks of the portrait file (MEAS)

Tool: `tools/gfx_portrait_check.py` (`--analyse`), tests `tests/test_gfx_portrait_check.py` (16).

- Composite file `data\work\gfx-d5d\portrait\id8\PICF1233.TLB` (sha e02933bd): 4,516 bytes; the D5d design copies are byte-identical.
- Orc file `data\work\gfx-p2\run1\PICF1235.TLB` (sha 2f5d79df): 5,872 bytes.
- Item headers: both `58 00 00 00 00 00 16 12` (88 rows, w/4 = 22, method 0x12). Palette items byte-identical.
- Payload: composite 4,424 bytes, orc 5,780 bytes (different content, same codec).
- Independent decoder (own run codec and four plane sweeps per row, no run may cross a row): the composite decodes to exactly
  `FRUA_BASE + index` of HEAD2 block 8 over BODY3 block 8 (**True**); the orc decodes cleanly too.
- Second encoder (greedy runs, the orc's wrapper): 4,548 bytes, decodes to the same pixels (**True**).
- Histograms: the composite is 57% CLUT 32 (EGA index 0, the black background), the orc about 18%. That is the picture, not a fault:
  rendered, the composite is a clean figure (a scratch PNG outside the repo, viewed here; not kept).
- Pixel values in the DOS picture are absolute CLUT indices `32 + i` (`tools/gfx_pic_convert.py`), which the first version of the check
  got wrong and was corrected.

## 4. DOS runs (one window at a time; three stops, all recorded)

Backup before stop 1: `data\work\frua-dos-backup-D5e\` (164 files, `..\frua-dos-backup-D5e.sha256`), the whole work-copy `game` tree.

| stop | window stopped | why |
|---|---|---|
| 1 | PID 13484 (area-2 walls build, the window the brief named) | deploy V1 |
| 2 | PID 20848 (V1: orc combat event 17 bound to the composite) | deploy V2 |
| 3 | PID 33800 (V2: man's message event 3 bound to 233, start moved to its hook) | restore the walls build |

Variants (staged under `data\work\gfx-d5e\`, each with `bind.json`):
- **V1** `v1\PORSLICE.DSN`: walls GEO010 with 0-based event 17 -> 235 (bytes 6-7 at file offsets 4132-4133: 235, 128) and
  `PICF1235.TLB` = composite. Nothing else changed (checked: `diff offsets [4132, 4133]`). Same keys as the orc control.
- **V2** `v2\PORSLICE.DSN`: walls GEO010 with 0-based event 3 -> 233 (file offsets 3852-3853) and entry point 0 moved from (row 15, col 4,
  facing 6) to (row 12, col 9, facing 6) (file offsets 38-39), so the start cell is the man's hook. `PICF1233.TLB` = composite.
  The start-cell fire is HYPOTHESIS by the doc (HEIRS caravan hook), and OBSERVED here (the message fired at the start).

Key sequence (both variants; a screenshot before each typed word): `space esc` -> UA's own rule-book word prompt -> `t e s t enter`
(UA's copy protection, not a PoR codeword) -> `p` -> `a down down enter` -> `down enter esc` -> `b` (start), then for V1 the 25 keys of
`R_A3_orc_fight_only`, for V2 nothing more. Screenshots, never deleted: `data\work\frua-dos-shots\D5e\`:
`V1-00-boot`, `V1-01-after-space-esc`, `V1-02-after-test`, `V1-03-party`, `V1-04-party-set`, `V1-05-begin`, `V1-06-after-route` (**the
orc-event portrait**), `V1-07-after-return` (combat with the stock monsters, no picture after the intro), `V2-01-prompt`, `V2-02-party`,
`V2-03-begin` (**the man's own event**), `R-final-boot`.

No mistake happened in the key sequence; the protection word went only into UA's prompt (each prompt checked by screenshot first).

## 5. Restore (verified)

- Restored the whole `game` tree from `data\work\frua-dos-backup-D5e\` (rm then copy). A full tree check (164 files, sha256) equals
  the backup list (`data\work\frua-dos-restored-D5e.sha256`); 0 per-id PICF files in `PORSLICE.DSN`; 29 GEO files.
- `cmp` against the backup: `DISK2\8X8DC.TLB` 38504021, `DISK2\BACK.TLB` e3b8a926, `DISK2\DUNGCOM.TLB` d3b1eaa7, `DISK2\CPIC.TLB`
  425db34d, `PORSLICE.DSN\GEO010.DAT` 63ef63de, `START.DAT` e2c1edc5, `DISK1\TITLE.TLB` ae0aff92 (stock). All seven OK.
- The SAVE folder under `PORSLICE.DSN` is restored from the backup (the test party TESTA/TESTB).
- Window: **PID 9152, running the restored area-2 walls build** (`data\work\frua-dos-shots\D5e\R-final-boot.png`, stock boot splash).

## 6. Blockers, not done, and what I could not settle

- **Not done:** the woman (text 136, id 25, `PICF1234`) in DOS; the portrait palette against PoR's own (both observed pictures are
  judged by eye only: the composite's colours look like the PoR contact render, no pixel measurement); sound.
- **Route tool finding (MEAS, not fixed here):** `tools/por_slice_route.py`'s wall model and turn sense do not replay the stored orc
  route `R_A3_orc_fight_only` on the walls build (replay refuses at key 2 under both turn rules; no relaxed edge is crossed). The DOS
  run shows that route reaches 13,1 and fires event 17, so the model is wrong for this build, or the route came from a different design
  (T15c opened 11 edges by hand). A route search therefore cannot be trusted here, which is why V2 starts on the hook instead.
- **Not changed:** the engine (`src/engine/boot.c`), the converter, `tools/geo.py`, the planned bookkeeping docs.

## 7. Commands

    python tools/gfx_portrait_check.py --analyse --install "G:/Games/Pool of Radiance/POOLRAD" --orc data/work/gfx-p2/run1/PICF1235.TLB \
        --composite-id 8 --composite-pic 235 --design data/work/frua-dos/game/PORSLICE.DSN
    python tools/gfx_portrait_check.py --variant --install "G:/Games/Pool of Radiance/POOLRAD" --design data/work/frua-dos/game/PORSLICE.DSN \
        --event 17 --picture 235 --composite-id 8 --out data/work/gfx-d5e/v1/PORSLICE.DSN
    python tools/gfx_portrait_check.py --variant --install "G:/Games/Pool of Radiance/POOLRAD" --design data/work/frua-dos-backup-D5e/PORSLICE.DSN \
        --event 3 --picture 233 --composite-id 8 --entry 12,9,6 --out data/work/gfx-d5e/v2/PORSLICE.DSN
