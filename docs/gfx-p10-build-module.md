# G-ART P10: one reproducible build of a module's art (`tools/gfx_build_module.py`)

**Status: static build, 2026-11-27. `playable: false`.** Nothing was run in DOS, nothing was written to
`G:\Games\Unlimited Adventures`, the DOS work copy (`data/work/frua-dos`) and the PoR install were only read, and
nothing was committed. Plan: [por-conversion-plan.md](por-conversion-plan.md) PLAN P, workstream P10 (not edited).

Labels: **OBSERVED** seen in a DOS run or read from a file here; **MEAS** computed here from named files;
**ASSUME** / **HYPOTHESIS** not tested.

## 1. What it does

Before P10, the module's art came from about fifteen tools run by hand. `gfx_build_module.py` runs the existing
tools in order, by calling their Python entry points (`main()` or `build()`), and writes one folder:

| step | calls (existing tool) | writes |
|---|---|---|
| `walls` | `gfx_wallset_build.main` per area, then `gfx_dos_tlb.main` | `walls/area<N>/` (`perid/*.ctl`, `8X8DC.TLB` with sets 14..16, manifest, build.json) |
| `backdrop` | `gfx_dos_backdrop.main` per area | `backdrop/area<N>/BACK.TLB` (picture 8, sky per area) |
| `combat` | `gfx_p3_inventory.main`, then `gfx_combat_pack.main --inventory` | `combat/inventory/`, `combat/cpic/` (`CPIC1<id>.TLB`, `palette-patch.json`, `report.json`) |
| `pictures` | `gfx_p2_event_pictures.build`; `por_observed_events.run` and `por_encounter_events.run` with the bindings | `pictures/p2/` (`PIC*.TLB`, `bindings.json`), `design/area<M>/<POR folder>.DSN/` |
| `package` | `gfx_pack_dos.build` per area | `packs/area<N>-level/` (`install.ps1`, `restore.ps1`, `MANIFEST.json`, `DISK2\` files), `design-local/`, `README.md` |

Every build also writes `BUILD.json` (inputs, tool hashes, output sha256) and `run_log.json` (timings, not hashed).
The orchestration itself is new; the building is not (no tool logic was copied).

## 2. Command lines

The PoR install is the folder that contains `POOLRAD\`; the FRUA folder contains `DISK2\`. The tool refuses
an `--out` that is not under a folder named `data`, and refuses the DOS work copy.

```
# plan only (writes nothing; prints steps with their dependencies and per-area parameters)
python tools/gfx_build_module.py --install "G:/Games/Pool of Radiance" --frua "G:/Games/Unlimited Adventures" --out data/work/gfx-p10/<name> --dry-run

# the whole module (all eight areas, all steps), and the determinism proof (builds <name> and <name>-rerun)
python tools/gfx_build_module.py --install "G:/Games/Pool of Radiance" --frua "G:/Games/Unlimited Adventures" --out data/work/gfx-p10/final --areas 1,2,3,4,5,6,8,7 --steps all --check-determinism

# two areas, walls and packages only (the steps they need are pulled in: backdrop, combat, pictures)
python tools/gfx_build_module.py --install "G:/Games/Pool of Radiance" --frua "G:/Games/Unlimited Adventures" --out data/work/gfx-p10/t35 --areas 3,5 --steps walls,package
```

Exit codes: 0 built (and deterministic, with `--check-determinism`), 1 the determinism check failed, 2 refused
(bad config, bad `--out`, missing install, a step failed). `--areas` defaults to `1,2,3,4,5,6,8,7`; `--steps`
defaults to `all`. A step that is asked for pulls in the steps it depends on: `package` needs `walls`,
`backdrop`, `combat` and `pictures`. The output folder must not exist or must be empty.

## 3. Config (`tools/gfx_build_module.json`, `--config FILE`)

Schema `openua.gfx-build-module-config` v1. Paths are repo-relative. The loader refuses a wrong schema, a mode
other than `full` or `cropped`, `set_ids` other than `[14,15,16]` (the builder writes those ids), a sky that is
not an EGA index 0..15, a bearing other than `region0`, and missing sections.

| key | meaning |
|---|---|
| `walls.ref`, `walls.ref_dc`, `walls.ref_set` | the FRUA reference wall libraries for piece sizes (as in the recorded builds) |
| `walls.bearing` | `region0` (every recorded build used it) |
| `areas.<N>.block` | the WALLDEF block (`WALLDEF<N>.DAX`) read by set 1 by default |
| `areas.<N>.group_blocks` | the WALLDEF block of set 1, 2, 3 (the render-search winner, `docs/gfx-p5-wall-gaps.md`) |
| `areas.<N>.group_records` | the WALLDEF record of each set, or `null` (only area 5 uses `[0,1,0]`) |
| `areas.<N>.mode` | `full` = `--fullsize`; `cropped` = the A1 crop |
| `areas.<N>.swap` | list of `[a, b]` slot swaps (area 2: `[[11,14]]`) |
| `areas.<N>.sky_ega` | the EGA index of the sky (15 white, 11 cyan) |
| `areas.<N>.set_ids` | `[14,15,16]` (checked) |
| `areas.<N>.note` | the evidence for the choice (free text) |
| `backdrop.pic_id`, `horizon`, `floor_ega` | picture 8, sky above row 48, floor EGA 6 |
| `combat.monster_map`, `combat.encounters` | inputs of the P3 inventory |
| `pictures.observed`, `encounters`, `match`, `observed_table` | inputs of the P2 event pictures |
| `pictures.bindings` | the picture-bindings table; the regenerated `bindings.json` must equal it byte for byte |
| `pictures.design_area`, `design_folder` | the area whose design variant gets the bindings (2, `POR2B20.DSN`); the folder name is taken from the output |

The shipped config holds the choices from the recorded runs (`data/work/gfx-a3h`, `gfx-p5`, `gfx-p2`, `gfx-p3`),
including `mode` per area. **Two choices differ from what DOS observed**, because the brief said so and is
followed here: area 1 and area 4 are `full`, while the DOS-observed builds of both were `cropped`
(`data/work/gfx-a3h/area1/cropped-r0`, `area4/cropped-r0`; area 1 at DOS 98.30%). Set `"mode": "cropped"` for
those two areas to rebuild the DOS-observed masters. Sky colours for areas 5 and 7 are HYPOTHESIS.

## 4. Output and the BUILD.json record

```
<out>/
  BUILD.json          schema, steps run, areas, config path and sha256, tools (git blob sha1), inputs, outputs
  README.md           what to copy where (DOS root pack, DOS design folder, OpenUA design-local)
  run_log.json        per-step seconds (not hashed)
  walls/area<N>/      perid/8x8d1014..1016.ctl, 8X8DC.TLB, manifest.json, build.json, coverage.md, ...
  backdrop/area<N>/BACK.TLB
  combat/inventory/   inventory.json, inventory.md
  combat/cpic/        CPIC1<id>.TLB (21 files here), palette-patch.json, report.json, contact sheets
  pictures/p2/        PICF12xx.TLB (6 here), bindings.json, plan.json, plan.md
  design/area2/<POR2B20>.DSN/   GAME001.DAT, GEO002.DAT (pictures bound)
  packs/specs/area<N>-level.json   the gfx-p4-pack spec each package was built from
  packs/area<N>-level/         install.ps1, restore.ps1, MANIFEST.json, DISK2\ (only the replaced files)
  design-local/common/         CPIC1<id>.TLB and PIC<letter>1<id>.TLB (copy into the design folder)
  design-local/area<N>/        8x8d1014..1016.ctl for that area (OpenUA per-id wall overrides)
```

`BUILD.json` records, for each input, its repo-relative path (or `external:<name>` for files outside the repo, so
no absolute install path is written) and sha256; for each output, its sha256 and size. Text outputs that record
the build folder path (the pack manifests and specs) are stored as `path_embedded: true` with
`sha256_path_normalised` instead of the raw hash (see section 5).

## 5. Determinism: what was proved

`--check-determinism` builds into `<out>` and again into `<out>-rerun`, then compares every file
(`compare_builds`). Each file is one of:

- **raw identical**: the same bytes;
- **identical after path normalisation**: the file records its own build folder (the pack `MANIFEST.json` and
  `specs/*.json` write the source paths of their inputs, which name the build folder). The folder's path, in the
  forms the tools write it (absolute posix, native, JSON-escaped native, repo-relative), is replaced by `<BUILD>`
  before comparing. The match must end at the folder name (`full-1` does not match inside `full-1-rerun`);
- **different**: fails the check.

`BUILD.json` is compared with the raw hash and size of path-embedded outputs removed (their normalised hash
stays), so it is an exact comparison of everything else.

Result of the final run (`data/work/gfx-p10/final.determinism.json`, MEAS): **OK**, 428 files; **410 raw
identical**; **18 identical after path normalisation**: the 8 pack `MANIFEST.json` files, the 8 pack specs
(`packs/specs/area<N>-level.json`) and the 2 encounter-event files in `pictures/design/enc/` (the P2 encounter
writer records its input path); **0 different**; BUILD.json identical. The `<out>-rerun` folder was
deleted after the comparison; the report keeps every hash it compared. Run it again with `--check-determinism`
to reproduce.

The 18 path-normalised files are not a weakness of the outputs: the same files in two folders with different
names differ by the folder name, and no tool in the chain writes a timestamp or a random id (checked: the
builders, `gfx_dos_tlb`, `gfx_dos_backdrop`, `gfx_pack_dos`, the P2 and P3 writers).

## 6. Reproduction of recorded artefacts (MEAS)

Every rebuilt master was compared with the DOS-era master that the same settings produced:

| area | build here | recorded master | sha256 (first 10) | equal |
|---|---|---|---|---|
| 1 | full | `data/work/gfx-a3h/area1/full-r0/8X8DC.TLB` | de53877ed4 | yes |
| 2 | cropped, swap 11:14 | `data/work/gfx-a3h/area2/cropped-r0/8X8DC.TLB` | 3850402170 | yes |
| 3 | full | `data/work/gfx-a3h/area3/full-r0/8X8DC.TLB` | de53877ed4 | yes |
| 4 | full | `data/work/gfx-a3h/area4/full-r0/8X8DC.TLB` | bd5aa1fdec | yes |
| 5 | full, group records 0,1,0 | `data/work/gfx-p5/area5-fullsize/8X8DC.TLB` | 878aeacb0e | yes |
| 6 | full | `data/work/gfx-a3h/area6/full-r0/8X8DC.TLB` | 381a01e797 | yes |
| 7 | full | `data/work/gfx-p5/area7-fullsize/8X8DC.TLB` | b88a026cf7 | yes |
| 8 | full | `data/work/gfx-a3h/area8/full-r0/8X8DC.TLB` | e90358b478 | yes |

Backdrop: horizon 48 (sky rows 0..47, floor 48..87) reproduces `data/work/gfx-a4-var/dos/BACK.TLB` (cyan, sha
`e3b8a92664`) and `data/work/gfx-a4-T14i/area1/BACK.TLB` (white, `391f487e44`) byte for byte. The default
`--ceiling-rows 17 --floor-row 71` of `gfx_dos_backdrop` does **not** give these; the config sets 48/48.

Combat: the 21 `CPIC1<id>.TLB` files and `palette-patch.json` equal `data/work/gfx-p3/run1/` byte for byte.
Pictures: the 6 `PIC*.TLB` and `bindings.json` equal `data/work/gfx-p2/run1/`, and the area-2 design GEO002.DAT
and GAME001.DAT equal `data/work/gfx-p2/design/enc-pic/POR2B20.DSN/`.

## 7. Timings (MEAS, this machine)

| run | wall time |
|---|---|
| full build, 8 areas, all steps (`run_log.json` total) | 14.8 s: walls 8.9, combat 3.1, pictures 2.0, package 0.8, backdrop 0.04 |
| full build with `--check-determinism` (two builds and the comparison) | 31.8 s |
| areas 3 and 5, `--steps walls,package` (pulls in backdrop, combat, pictures) | about 7 s |

## 8. Tests

`tests/test_gfx_build_module.py`: **23** tests (21 always run; 2 real-install tests skip without
`OPENUA_FRUA_DOS` and `OPENUA_POR_INSTALL`, and then the count is 21 passed, 2 skipped). With the environment set:
23 passed in about 21 s.

- Synthetic (mocked steps, no install needed): step expansion and dependency order; `--steps` and `--areas`
  parsing and refusals; the shipped config (areas 1..8, area 2 cropped with swap 11:14, area 1 sky 15, area 5 group
  records); 7 config refusals; the output-folder refusals (outside `data`, the DOS work copy); `--dry-run` writes
  nothing; a non-empty output is refused; a missing install is refused; the orchestration writes `BUILD.json`,
  `run_log.json` and the input/tool records; a request for `package` runs every dependency in order; the
  determinism comparison accepts path-only differences and refuses a real one; the git blob hash (checked against
  `git hash-object` for `hello\n`).
- Real install (`OPENUA_FRUA_DOS`, `OPENUA_POR_INSTALL`): areas 3 and 5, `--steps walls,package` into a folder under
  `data/work/gfx-p10/pytest-*`, checks the masters against the recorded ones and the pack DISK2 files; and a
  two-build determinism test. Both folders are removed afterwards.

## 9. Not automated, and open

- **DOS verification.** Nothing here runs DOS. The packs' `install.ps1` was not run on any copy by this tool
  (`tests/test_gfx_p4_pack.py` covers the P4 package scripts). Every DOS statement is OBSERVED only for the
  walls/backdrop files already tested (`gfx-a4b`), and HYPOTHESIS for the palette and the design-folder files.
- **Mode choice.** Areas 1 and 4 are full-size here (as the brief said) but were DOS-observed cropped (section 3).
  Area 2 is cropped because full-size area 2 hung DOS (`docs/gfx-p5-wall-gaps.md` section 4). The render
  winners of areas 5 and 7 are unique in the survey but DOS-unobserved.
- **Sky colours.** Area 1 white (EGA 15; DOS-observed with the cropped build, T14.19). The others cyan (EGA 11):
  the survey's sky for areas 2, 4, 6 and 8 (`docs/gfx-a3e-cell-map.md`), and the same picture for 3, 5 and 7, which
  was not checked separately. Areas 3, 5 and 7 are HYPOTHESIS.
- **Design variants.** Only the area-2 design variant (with pictures) is built. Other areas have no design folder
  here, so the picture bindings for their events and their design-local files are not wired. The P1 bindings
  table (`pictures.bindings`) has entries for area 2 only.
- **The v2 module is not the input.** The brief said to use `data/work/por-slice/run-por-art-v2` as the module
  input. That folder holds GEO005..GEO033 (the slice's areas 5..33). It has no area-2 GEO, so the area-2 variant
  comes from the P2 chain that already binds the pictures (`por_observed_events.run` with the bindings, then
  `por_encounter_events.run` with the bindings), which is the same code and the same table as P2. Its GEO002.DAT
  equals the P2 run byte for byte.
- **Tool hashes are direct entry points.** `BUILD.json` hashes the 14 tools this orchestration names. A change to
  a module they import (for example `geo.py` or `gfx_por_region.py`) is not in the hash list. The outputs are
  hashed in any case, so an output change is still visible.
- **Path-normalised files** are compared after replacing the build folder path (section 5). Raw hashes of those
  18 files differ between two folders with different names, by design.
- **Pack spec paths.** The spec files name the build folder (absolute posix), so the spec for a rebuilt folder
  differs as text; the masters they name do not.
- **Not wired.** All five steps run. Not wired: a design folder for each area (the brief names only area 2); the
  copy of `design-local/` into the engine's design folders (the README says where to copy; ADR-0011); and the
  DUNGCOM/WILDCOM palette is carried inside each root pack (the pack builder writes it; nothing was checked in DOS).
- **Palette damage (MEAS, not looked at in DOS).** The P3 palette plan changes 644 stock pixels in 83 stock CPIC
  pictures (`combat/cpic/damage.md`, `damage.json`; `docs/gfx-p3-combat-all.md`). The DOS result of that is open.
