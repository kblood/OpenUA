# G-ART P4: packaging PoR modules for DOS FRUA (root level packs, id plan, install and restore)

**Status: 2026-11-27, static work plus a dry run on a COPY of the stock `DISK2`. `playable: false`.** Nothing was
run in DOS, nothing was written to `G:\Games\Unlimited Adventures`, and nothing was committed.

Labels: **OBSERVED** = seen in a DOSBox-X run or read from a file here; **MEAS** = computed here from files;
**ASSUME** / **HYPOTHESIS** = not tested. Workstream P4 of PLAN P (`docs/por-conversion-plan.md`).

## 1. Answer

1. **A PoR module for DOS FRUA is a design folder plus a root level pack.** The design folder carries the module
   (GEO, GAME001, per-id `CPIC1<id>.TLB` and `PIC<letter>1<id>.TLB`). DOS reads the wall masters, the backdrop and
   the combat palette masters from the **game root only** (OBSERVED for `8X8DC.TLB` and `BACK.TLB`,
   `docs/gfx-a4b-dos-resolver.md`; the same rule is assumed for `DUNGCOM`/`WILDCOM`, HYPOTHESIS). So a level pack is a
   set of replacement root files.
2. **Option 1 (one root install per area, switchable) is the one to use now.** Each area's three wall sets sit at
   ids 14..16, which is what the converter already writes into each GEO. Areas 1, 2, 4 (cropped) and 3, 6, 8 (full
   size) were rendered in DOS in the earlier runs; areas 5 and 7 are static only. Switching areas is restore, then
   install.
3. **Option 2 (all areas in one root install) fits the 16 ids only with full-size sets everywhere, and it costs the
   stock game.** The distinct set count is **19** for the validated mix (the builds DOS was run with: areas 1, 2, 4
   cropped, 3, 6, 8 full, and 5, 7 full), which does **not** fit. With all full size it is **14** (13 with the
   area-2 no-swap fix), which fits. But only ids 3 and 9 are free: the other 12 ids are used by stock HEIRS and
   TUTORIAL designs (23 of 27 stock designs touch an overwritten id), and the id 1..9 file (`8X8DB.TLB`) being read
   from the root in DOS is untested.
4. **Option 3 (OpenUA design-local layout) is the OpenUA target, not a DOS one.** DOS ignores design-folder wall and
   backdrop files (OBSERVED), so the design folder can carry the area's art for OpenUA, and the root pack is what
   DOS uses. The two do not conflict.
5. Built and dry-run: packages for **all eight areas** (`area1-level`..`area8-level`) and the option-2 package
   (`merged-all-full`), with a manifest of sha256 for every file. The install/restore scripts were run on the copy:
   install, refused second install, restore, and switching area 1 -> 3 -> 8 -> restore, each round trip verified
   byte-identical to the stock `DISK2` (sha256). **D4 (DOS) has not been run.**

## 2. What a PoR module for DOS FRUA consists of

| part | where | what | read by DOS from | status |
|---|---|---|---|---|
| (a) module | design folder `POR<M>B<block>.DSN\` | `GAME001.DAT`, `GEO<NNN>.DAT` (HDR[4..6] = the area's three wall-set ids), `SAVE\`, per-id `CPIC1<id>.TLB` (monsters), `PIC<letter>1<id>.TLB` (event pictures) | design folder (per-id names) | per-id design-local read: OBSERVED (brief of P4; `docs/gfx-a8-other-classes.md`) |
| (b1) walls | root `DISK2\8X8DC.TLB` (and `8X8DB.TLB` for ids 1..9) | the area's sets at ids 14..16 (option 1) | **root only** | OBSERVED (`gfx-a4b`) |
| (b2) backdrop | root `DISK2\BACK.TLB` | picture 8 with the area's sky (white for area 1, cyan elsewhere) | **root only** | OBSERVED (`gfx-a4b`; the white sky from T14.19) |
| (b3) combat palette | root `DISK2\DUNGCOM.TLB`, `WILDCOM.TLB` | the P3 palette plan written into the unused palette slots 174..254 | root (HYPOTHESIS, not run) | MEAS: writes no stock pixel (section 6) |
| (c) switch | the game folder | `install.ps1 -Target <game>` after `restore.ps1 -Target <game>` | - | dry run on a copy only |

A level pack = (b1) + (b2) + (b3). The combat patch (b3) is the same bytes in every area pack, so it is shared; the
walls and the backdrop differ per area.

## 3. Options

| | option 1: one root install per area | option 2: all areas in one root install | option 3: OpenUA design-local |
|---|---|---|---|
| what is installed | one level pack at a time (ids 14..16, BACK, palette) | every distinct set at a planned id (14 ids), one BACK, palette | nothing in root; the design folder carries `8X8DC.TLB` (the area's three sets), `BACK.TLB`, per-id files |
| GEO changes | none (HDR[4..6] = 14,15,16 already) | HDR[4..6] of every area rewritten to its planned ids (manifest `art_sets`) | none for DOS; OpenUA reads the design-folder files (ADR-0011) |
| DOS-observed sets | yes: area 1, 2, 4 cropped; area 3, 6, 8 full (T14.19/T14.20) | no: 19 distinct sets with the observed builds; 14 needs full size in areas 1, 2, 4, which was not run (area 2 full HUNG) | DOS cannot use it |
| ids used | 14, 15, 16 (DC) | 14 of 16: 3 and 9 (free) plus 12 stock ids | - |
| stock damage while installed | 2 stock designs use 14..16 (`HEIRS` GEO013, GEO039); the backdrop (picture 8) and the combat palette slots change for every stock design (HYPOTHESIS for the backdrop) | 23 of 27 stock designs touch an overwritten id; the single BACK gives area 1 cyan sky | none |
| areas at once | one | all eight (if the plan holds) | all eight (OpenUA reads per design) |
| untested parts | DOS run of areas 5 and 7 (static only) | DB file read from root (ids 1..9), the full-size areas 1, 4, 5, 7 in DOS, the GEO rewrites | the OpenUA engine path (not run here) |
| restore | `restore.ps1` | `restore.ps1` (5 stock files) | not needed |

**Recommendation.** Option 1 for DOS now, because it uses only the sets DOS has already rendered, needs no GEO
change, and restores in one step. Option 2 only if the user wants every PoR area playable at once in DOS and accepts
the stock HEIRS change (it cannot be fully validated until the DOS checks in section 8 are done). Option 3 for the
OpenUA build, alongside option 1 in DOS.

## 4. The id plan with real data

Tool: `tools/gfx_p4_idplan.py` (output `data/work/gfx-p4/idplan.json`, MEAS). Distinct sets are counted by the hash
of their 47 pieces (the raw-byte count is the same in every case here).

**Stock ids (MEAS, read from the install).** `8X8DB.TLB` holds ids 1..9 and `8X8DC.TLB` holds ids 10..16 (the id
tables). The 27 stock designs (26 HEIRS + TUTORIAL) reference ids 1, 2, 4..8, 10..16 at GEO HDR[4..6] (file offset
28..30); 255 is an unbound slot (12 slots). **Ids 3 and 9 are the only ids no stock design uses.** Ids used most:
1 (14 slots), 2 (12), 10 (10), 8 (8), 5 and 6 (6 each).

**Distinct sets per variant (MEAS):**

| variant | area builds | distinct sets | fits 16 | max areas in DC ids 10..16 alone |
|---|---|---|---|---|
| `dos_validated` | 1, 2, 4 cropped; 3, 6, 8 full; 5, 7 full | **19** | **no** | 3 |
| `all_full` | all full (area 2 = swap, which hung in DOS) | **14** | yes | 4 |
| `all_full_area2_fixed` | all full, area 2 no swap (`gfx-p5/area2-fullsize-fixed`) | **13** | yes | 5 |

The DOS-observed builds are the ones in the T14.19 and T14.20 rows of the plan: area 1 `gfx-a3h/area1/cropped-r0`
(DC `d18b888a`, the same bytes as the built master), area 2 cropped (`38504021`), area 4 cropped (`0c3da0de`),
area 3, 6, 8 full (`de53877e`, `381a01e7`, `e90358b4`).

**Option-2 plan (`all_full`, MEAS):** 14 sets to ids 3..16 (ids 3 and 9 first, then the stock ids except 1 and 2):

| area | groups 0, 1, 2 (ids) |
|---|---|
| 1 | 3, 9, 4 |
| 2 | 5, 6, 7 |
| 3 | 3, 9, 4 (same sets as area 1) |
| 4 | 3, 4, 8 |
| 5 | 10, 11, 3 |
| 6 | 5, 12, 12 |
| 7 | 13, 14, 15 |
| 8 | 8, 16, 15 |

Ids 1 and 2 keep their stock sets. Which ids live in which file: 3, 4, 5, 6, 7, 8, 9 are in `8X8DB.TLB`; 10..16 in
`8X8DC.TLB` (the id tables). **What breaks:** (i) `8X8DB.TLB` root read for ids 1..9 is HYPOTHESIS (the DB file was
never checked in DOS; the OpenUA engine's id split is the same, `src/engine/boot.c` l.13595, which is OpenUA code, not
DOS); (ii) the stock HEIRS and TUTORIAL designs show PoR walls while the pack is installed (23 of 27 designs);
(iii) area 1's sky is cyan in option 2, not white (one picture 8); (iv) if 16 were not enough, the plan refuses
(`plan_ids` stops with "ids available"), and the next step would be to drop a set (the cropped-to-full choice of
area 2, or the area-5/7 sets), not to reuse an id.

## 5. The package: spec, builder, manifest

Spec (`openua.gfx-p4-pack` v1; generated by `tools/gfx_p4_idplan.py --specs`, under `data/work/gfx-p4/specs/`):
`pack_id`, `areas`, `sets` (`target_id`, `from` master, `from_id`), `back` (`from`), `palette_patch`, `notes`.

Builder: `tools/gfx_pack_dos.py --spec <json> --stock "<game>/DISK2" --out data/work/gfx-p4/pkg/<pack_id>`
- reads the stock files; writes only `DISK2\<name>` for the files it replaces, `install.ps1`, `restore.ps1` (copied
  from `tools/gfx_p4_install.ps1` and `tools/gfx_p4_restore.ps1`) and `MANIFEST.json`;
- refuses: output not under a folder named `data`, output inside the game folder, a non-empty output, a source
  that is not an HLIB master, an id that the source does not hold, a BACK source that changes any picture but 8, a
  palette that writes a non-palette byte (`verify_palette_only`), a set that does not verify (`gfx_dos_tlb.verify`);
- reads each written file back and checks its sha256 against the manifest.

Manifest (`openua.gfx-p4-manifest` v1): per file `path`, `stock_sha256`, `stock_bytes`, `pack_sha256`, `pack_bytes`,
`changes` (which source fed which id); `sources` (sha256 of every source master and the palette patch); `scripts`
(sha256 of `install.ps1`, `restore.ps1`); `state_dir` (`OPENUA-GFX-P4`); `playable: false`; `dos_status`.

| package | DISK2 files written (pack sha256, first 10) |
|---|---|
| area1-level | 8X8DC `d18b888a4a`, BACK `391f487e44` (white sky), DUNGCOM `7bb8478373`, WILDCOM `5b057a0c55` |
| area2-level | 8X8DC `3850402170`, BACK `e3b8a92664`, DUNGCOM, WILDCOM |
| area3-level | 8X8DC `de53877ed4`, BACK `e3b8a92664`, DUNGCOM, WILDCOM |
| area4-level | 8X8DC `0c3da0de5b`, BACK `e3b8a92664`, DUNGCOM, WILDCOM |
| area5-level | 8X8DC `878aeacb0e`, BACK `e3b8a92664` (HYPOTHESIS: the sky of areas 5 and 7 is not checked), DUNGCOM, WILDCOM |
| area6-level | 8X8DC `381a01e797`, BACK `e3b8a92664`, DUNGCOM, WILDCOM |
| area7-level | 8X8DC `b88a026cf7`, BACK `e3b8a92664` (HYPOTHESIS, as area 5), DUNGCOM, WILDCOM |
| area8-level | 8X8DC `e90358b478`, BACK `e3b8a92664`, DUNGCOM, WILDCOM |
| merged-all-full | 8X8DB `e4e7aa7513`, 8X8DC `c1ff87408b`, BACK `e3b8a92664`, DUNGCOM, WILDCOM |

DUNGCOM and WILDCOM are `7bb8478373` and `5b057a0c55` in every package (the palette patch is the same). Each area
package is 0.56 MB (0.61 MB for the full-size areas); the merged package is 1.1 MB.

## 6. Install and restore (the procedure)

```
python tools/gfx_p4_idplan.py --game "G:/Games/Unlimited Adventures" --out data/work/gfx-p4/idplan.json --specs data/work/gfx-p4/specs
python tools/gfx_pack_dos.py --spec data/work/gfx-p4/specs/area1-level.json --stock "G:/Games/Unlimited Adventures/DISK2" --out data/work/gfx-p4/pkg/area1-level
powershell -NoProfile -ExecutionPolicy Bypass -File data\work\gfx-p4\pkg\area1-level\install.ps1 -Target "<game folder>" -Check
powershell -NoProfile -ExecutionPolicy Bypass -File data\work\gfx-p4\pkg\area1-level\install.ps1 -Target "<game folder>"
powershell -NoProfile -ExecutionPolicy Bypass -File data\work\gfx-p4\pkg\area1-level\restore.ps1 -Target "<game folder>"
```

- `-Target` is required (no default). It is the folder that contains `DISK2\`. A wrong folder is refused at the
  `DISK2` check. Nothing is written with `-Check`.
- **install** checks the package (every file and both scripts hash to the manifest), the target (`DISK2` exists,
  no `OPENUA-GFX-P4\state.json`), and that every listed game file is the stock file (refuses a file that is already
  the pack file, or any other file). It copies the stock files to `<game>\OPENUA-GFX-P4\backup\DISK2\` (checked by
  sha256), writes `state.json` (status `installing`), copies the pack files, checks each by sha256, and sets status
  `installed`. A failed copy restores the backups and reports it.
- **restore** works from `state.json` and the backups; it needs no package. It refuses (and changes nothing) when a
  backup is not the stock file, a game file is neither the stock nor the pack file (changed since install), or
  there is no state. It copies the backups back, checks each by sha256, and renames `state.json` to
  `restored-<time>.json` (kept as the record). The backups stay.
- To switch areas: restore, then install the other package. A second install without a restore is refused.

**Dry run on a copy (done, MEAS):** `G:\Games\Unlimited Adventures\DISK2` (18 files) copied read-only to
`data/work/gfx-p4/copy/DISK2` and checked file by file against the source (no mismatch). Then, with
`powershell.exe -ExecutionPolicy Bypass`:
- area 1: `-Check` OK; install (4 files replaced: hashes as the manifest); second install refused ("a pack is already
  installed"); restore `-Check` OK; restore; all 18 files match the stock sha256 again.
- switching: area 3 install -> restore -> area 8 install -> restore: each time the four files change and all 18 match
  the stock after restore.
- merged-all-full: install (5 files, `8X8DB.TLB` included) -> the DB hash matches the manifest -> restore -> all 18 match.
- The scripts parse with no errors (`System.Management.Automation.Language.Parser`). One bug was found and fixed in
  the dry run: `"$StateDir:"` in a message is read as a drive-qualified variable (a parse error). The fix is
  `${StateDir}`, and the packages were rebuilt.

## 7. The OpenUA design-local layout

For OpenUA (ADR-0011, design first; the base-library open in `src/engine/boot.c` (~l.85369) probes the design folder
first), an area's module folder carries its art, and the root pack is not needed:

```
POR1B18.DSN\
  GAME001.DAT            the design settings (start area = 1)
  GEO005.DAT             the area's geometry; HDR[4..6] = 14,15,16
  8X8DC.TLB              the area's three wall sets (the area-pack master, whole file; OpenUA reads it first)
  BACK.TLB               the area's backdrop (white sky for area 1)
  CPIC1<id>.TLB          per-id combat pictures (P3)
  PIC<letter>1<id>.TLB   per-id event pictures (P2)
  SAVE\                  saves
```

DOS ignores the `8X8DC.TLB` and `BACK.TLB` here (OBSERVED), so the same folder works in both engines, with the root
pack needed only for DOS. OpenUA reads the design copy (HYPOTHESIS until an OpenUA run shows the wall set it picks).

## 8. Needs DOS (D4, not run)

Install the area-1 package in the work copy (`data/work/gfx-p4/copy`, DOS-run from there, not from `G:`), then:
1. **Area 1 (POR1B18, GEO005)**: the white sky and the walls of T14.19 (cells 4,7 S and 4,6 S; expect the DOS
   values 98.30% and 98.35%, scanned box). Confirms that the package reproduces the observed build.
2. **Area 3 or 4 (switch)**: restore, install the area-3 (or area-4) package; check one cell (e.g. 14,4 S area 2
   is the reference; for area 4, 8,11 S = 100.00%). Confirms switching.
3. **Stock check**: after restore, a stock HEIRS area (e.g. GEO013) looks as before the install.
4. **Combat palette (b3)**: one combat room (DUNGCOM) with the patched palette; expected no stock pixel change
   (MEAS by pixels, not yet seen).
5. **Option-2 probe (only if option 2 is wanted)**: `8X8DB.TLB` root read for ids 3 or 9 (a marker set) before any
   full install. Without it option 2 is not usable.

Each DOS stop: SAVE backup first (`data\work\frua-dos-backup-*`), `start --visible`, one agent at a time, screenshots
under `data\work\frua-dos-shots\`, copy-protection prompt answered with UA's own word (no PoR codeword), and the
area-2 walls build (or the stock files) restored at the end, as in the PLAN P common rules.

## 9. Not done, and open points

- No DOS run (D4). Nothing was installed in `G:\Games\Unlimited Adventures` or the PoR install.
- Areas 5 and 7: static only (their backdrop and sky colour are not checked; the white-sky question is open).
- Area 2 full size hung in DOS. The option-2 plan uses it only in the `all_full` variant; `all_full_area2_fixed`
  (13 sets) is untested.
- The combat palette (RGB from `ppd.EGA_STANDARD_PALETTE`) is ASSUME (P3). The patch writes 13 entries whose stock
  colours are read by no stock pixel (MEAS).
- The CPIC root (`CPIC.TLB`) is not patched: the per-id files carry their own palette (P3 and A4e).
- Tests: `tests/test_gfx_p4_pack.py` (18: spec and path guards, manifest, the scripts under `powershell.exe` on
  synthetic files, and real-data tests: DC equal to the DOS-observed build, BACK picture-8-only, palette-only patch,
  routing of ids, a real install/restore round trip on a copy in `tmp_path`); `tests/test_gfx_p4_idplan.py` (10:
  the planning rules, the variant table, and the real counts 19 / 14 / 13, the stock ids 3 and 9, the merged spec).
  All 28 pass with `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"` and `tools/.venv` (`python -I -m pytest`).

## 10. Files

- `tools/gfx_p4_idplan.py` (plan, distinct counts, specs), `tools/gfx_pack_dos.py` (builder),
  `tools/gfx_p4_install.ps1` and `tools/gfx_p4_restore.ps1` (copied into each package as `install.ps1` and
  `restore.ps1`).
- `tests/test_gfx_p4_pack.py`, `tests/test_gfx_p4_idplan.py`.
- `docs/gfx-p4-packaging.md` (this file).
- Data (git-ignored): `data/work/gfx-p4/idplan.json`, `data/work/gfx-p4/specs/*.json`,
  `data/work/gfx-p4/pkg/<pack>/`, `data/work/gfx-p4/copy/` (the DISK2 copy and its OPENUA-GFX-P4 state folder),
  `data/work/gfx-p4/scratch/` (the measurement scripts).
