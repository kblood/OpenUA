# G-ART Q2 T-Q9: root-pack dry run on a COPY

**Status: 2026-11-28. Static only. Stops used: 0. No DOS run, no DOSBox-X start or stop; `data/work/frua-dos` not
read or written. `playable: false`. Nothing committed. U4 and U5 NOT decided here; neither DUNGCOM variant is the
default.**

Labels: OBSERVED = seen in a command output or file; MEAS = measured by `tools/gfx_q9_root_pack.py` on files;
ASSUME = taken without proof; HYPOTHESIS = not settled.

## 1. What was built

- Tool: `tools/gfx_q9_root_pack.py` (new). Wraps the unedited `tools/gfx_pack_dos.py` (`build_files`, `load_spec`).
- Per area (3 and 8) and per DUNGCOM variant, a two-disk package with four files: `DISK1/TITLE.TLB`,
  `DISK2/8X8DC.TLB`, `DISK2/BACK.TLB`, `DISK2/DUNGCOM.TLB`, plus `MANIFEST.json` and `install.ps1` / `restore.ps1`.
- Variants: `patched` (root palette patch as the P4 spec ships it) and `nopatch` (stock DUNGCOM bytes).
  **Neither is the default** (manifest field `default: null`; U5 open).
- Inputs (read only): stock DISK1 and DISK2 from `G:\Games\Unlimited Adventures`; per-area walls, BACK and palette
  patch from the P4 specs `data/work/gfx-p4/specs/area3-level.json` and `area8-level.json`; title from
  `data/work/gfx-d5d/title/TITLE.TLB` (MEAS sha256 `548f943d...`).

## 2. Packages (MEAS)

| Package | DUNGCOM sha256 (prefix) | 8X8DC prefix | BACK prefix | TITLE prefix |
|---|---|---|---|---|
| `area3-patched` | 7bb84783 (patched) | de53877e | e3b8a926 | 548f943d |
| `area8-patched` | 7bb84783 (patched) | e90358b4 | e3b8a926 | 548f943d |
| `area3-nopatch` | d3b1eaa7 (= stock) | de53877e | e3b8a926 | 548f943d |
| `area8-nopatch` | d3b1eaa7 (= stock) | e90358b4 | e3b8a926 | 548f943d |

Stock: `DISK2\DUNGCOM.TLB` d3b1eaa7, `DISK2\BACK.TLB` cb117bc2, `DISK2\8X8DC.TLB` d96bb16d, `DISK1\TITLE.TLB`
ae0aff92 (MEAS). The `e90358b4` and `e3b8a926` values match the existing P4 area-8 pack (MEAS).

Paths: `data/work/gfx-q2/t-q9/pkg/<pack_id>/` (four folders).

## 3. Dry run on the copy (MEAS)

Copy: `data/work/gfx-q2/t-q9/copy/` (DISK1 27 files, DISK2 18 files, copied from the install and sha-checked against it).

Per variant: install area 3 -> second install refused ("already installed") -> switch to area 8 -> restore. Result
record: `data/work/gfx-q2/t-q9/dryrun.json`.

- `patched`: tree equal to stock after restore, 45 files compared.
- `nopatch`: tree equal to stock after restore, 45 files compared.
- Targets `G:/Games/Unlimited Adventures` and `.../DISK2`: refused (MEAS).

The copy keeps `OPENUA-GFX-Q9/backup/` at its root (the stock files, outside DISK1/DISK2). The marker
`OPENUA-GFX-Q9/manifest.json` is removed by restore.

## 4. Safety

- Every target and output must resolve under `data/work/gfx-q2/`; a `G:\` path is refused by `check_under_allowed`
  before any read or write (tested).
- Install refuses unless each DISK1 / DISK2 target file is exactly stock sha256 (per file, reported per disk),
  and refuses a second install. A failed read-back is reported, and the backup taken before the copy is kept.
- The G: install was read only: file counts UA 141 and PoR 189 before and after; sha256 of `DISK2\8X8DC.TLB`,
  `DISK1\TITLE.TLB` and `DISK2\DUNGCOM.TLB` unchanged (MEAS, 2026-11-28).

## 5. Tests

`tests/test_gfx_q9_root_pack.py`: **15 passed** in one pytest run with `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"`
and `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"` (MEAS). Nine synthetic (G and out-of-work refusals, the
accepted path, both variants, neither default) and six real-data (build of both variants for areas 3 and 8, stock
refusal writes nothing, round trip for each variant, dry run). The real-data tests write only to a scratch folder
under `data/work/gfx-q2/t-q9/test-scratch/`, removed by the fixture.

## 6. Deviations and open items (honest list)

- **PowerShell twins are NOT run.** `install.ps1` / `restore.ps1` are written into each package and parse-checked
  with the PowerShell parser (8 of 8 OK, MEAS). They have not been executed on any folder (ASSUME: they behave like
  the Python `install` / `restore`; no test of that equivalence).
- **WILDCOM is not in the package.** The P4 spec patches WILDCOM too; the plan's file list omits it, so this tool
  drops it from the output (MEAS, filter in `build_entries`).
- **`gfx_build_module.py` is not imported.** The plan named it; the per-area inputs come from the P4 specs instead.
- **The title is ASSUME-only.** The PoR title is written as root `DISK1\TITLE.TLB`; DOS has not been run with it
  (HYPOTHESIS: DOS reads the title from the root).
- **U5 open.** Q-D2 (orc-with-stock-root, see `docs/gfx-q4-combat-sets.md`) has not run, so the `patched` vs
  `nopatch` choice is open and both are built.
- **Real install not touched.** U4: any use beyond the copy is the user's decision and runs the install script.
- **Plan acceptance not run here:** `tests/test_gfx_p4_pack.py`, `tests/test_gfx_build_module.py`,
  `tests/test_gfx_p4_idplan.py`, `tests/test_gfx_title_convert.py`, `tests/test_gfx_build_dungcom.py`. The brief
  allowed one pytest file only; they are a separate pass.

## 7. Files

- `tools/gfx_q9_root_pack.py` (new)
- `tests/test_gfx_q9_root_pack.py` (new)
- `docs/gfx-q9-root-pack.md` (this file)
- `data/work/gfx-q2/t-q9/pkg/` (four packages), `data/work/gfx-q2/t-q9/copy/` (the copy), `data/work/gfx-q2/t-q9/dryrun.json`
