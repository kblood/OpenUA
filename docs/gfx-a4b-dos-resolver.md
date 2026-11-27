# G-ART A4b: does DOS FRUA read a design's art, or only the game root?

**Status: 2026-11-27. Static read plus one DOS A/B run. `playable: false`.** No commit, no install written.
The DOS work copy (`data/work/frua-dos/game/`) was changed for the test and is back on the area-2 build.

Labels: **OBSERVED** = seen in a DOSBox-X screenshot or read from a file this run; **HYPOTHESIS** = not
settled here.

## 1. Answer

**OBSERVED: in DOS FRUA, the wall set file `8X8DC.TLB` and the backdrop file `BACK.TLB` are read from the
game root only. A copy in the design folder (`PORSLICE.DSN\`) was ignored.** Both classes were tested in
the same window, and each showed its stock look at 14,4 S, so this covers walls and backdrops together.

This is the opposite of OpenUA's engine (ADR-0011, design-first). DOS is a different binary, so ADR-0011
does not describe DOS. For DOS, the only tested way to change these two art classes is to overwrite the
root files, which is the UA Shell "hack manager" model that ADR-0011 rejected for OpenUA.

What is **not** settled: the per-id art names (`PICx1yyy.TLB`, `CPIC1yyy.TLB`, `SPRI0yyy.TLB`,
`BIGP0yyy.TLB`) that the DOS binary and the UA docs mention. They were not tested (section 4).

## 2. Static candidates (step 1)

Read-only. `CKIT.EXE` is the DOS game (587,843 bytes, install `G:\Games\Unlimited Adventures`). The strings
below come from `CKIT.EXE` byte strings (offsets are file offsets).

| candidate | where it appears | what it says | status |
|---|---|---|---|
| `8x8d%c%d` next to `back1` | `CKIT.EXE` ~579,925 | the Mac-style per-set name (`8x8db1`, `8x8dc1` ...) and a `back1` name | HYPOTHESIS: the Mac naming, no extension |
| `%s.tlb`, `%s%d%03d.tlb` | ~552,113 | a generic library name and a per-id name | HYPOTHESIS: art library build |
| `PIC%c1%03d.tlb`, `CPIC1%03d.tlb`, `SPRI0%03d.tlb`, `BIGP0%03d.tlb` | ~582,214 | per-id picture files (Art Gallery style) | UNTESTED for design folders |
| `bigpi%c%d` | ~568,011 | per-id big picture name | UNTESTED |
| `MONST%03d.dat`, `%s%03d.dat` | ~567,986 / 582,464 | per-id monster and design data | UNTESTED for art |
| `heirs.dsn`, `tutorial.dsn`, `DSN`, `SAVE`, `Art Gallery`, `Edit Modules`, `Select a Design` | ~582,611 | the design list and the editor menu | MEAS (strings) |

The DOS binary does not reveal, from strings alone, whether a name is joined to a design path. That needs
disassembly, which was not done here. The DOS run below is the test that matters.

**Real designs in the install (MEAS, read-only):**

- `HEIRS.DSN\` and `TUTORIAL.DSN\` hold no art files. They have `GAME001.DAT`, `GEO*.DAT`,
  `STRG*.DAT` and `SAVE\`. HEIRS also holds `MONST101.DAT`, `MONST102.DAT`, `MONST108.DAT`, `MONST109.DAT`
  (per-design monster data), which are not in the root (the root has only `DISK2\MONST.GLB`).
- The root `DISK2\` holds all the stock art: `8X8DB.TLB`, `8X8DC.TLB`, `BACK.TLB`, `PICA..PICF.TLB`,
  `CPIC.TLB`, `BIGPIC.TLB`, `SPRIT.TLB`, `COMSPR.TLB`, and others.

**UA docs (hackdocs, `D:\Modding\GoldBoxEditor\hackdocs\`, 2003 UA Shell notes; not authoritative):**

- `UAFILES.TXT` (~line 232): "Other files with the extension `.TLB` will appear in the adventure directory if
  the author of the scenario has imported any new artwork." This is a claim that design folders carry TLBs.
  **The test below does not support it for `8X8DC.TLB` or `BACK.TLB`.**
- `UAART.TXT` (~line 270): per-id names: "Combat icons are saved as `CPIC1yyy.TLB`", "Sprites ... `SPRI0yyy.TLB`",
  "Big Pics and Maps ... `BIGP0yyy.TLB`", "Pics are saved as `PICx1yyy.TLB`", "Monster stats ... `MONSTyyy.DAT`".
- `UAFILES.TXT` on `STRG002.DAT`: created "if you rename certain pieces of art".
- `UATFILES.TXT`: the stock root sizes (`8X8DB` 296,414; `8X8DC` 231,606; `BACK` 149,974), which match the install.

Greybox (`C:\Modding\GoldBox`): a full search for design-folder art notes was not completed (the search walked `node_modules` and was stopped). Not checked.

## 3. DOS run (step 2): design copy against root copy

Stock files are the retail bytes (sha `d96bb16d…` for `8X8DC.TLB`, `cb117bc2…` for `BACK.TLB`, checked against
the install). The area-2 build is `8X8DC.TLB` sha `38504021…` and `BACK.TLB` sha `e3b8a926…` (kept in
`data\work\gfx-T14l\`).

| window | PID | root `DISK2\8X8DC.TLB` | root `DISK2\BACK.TLB` | `PORSLICE.DSN\8X8DC.TLB` | `PORSLICE.DSN\BACK.TLB` | 14,4 S shows |
|---|---|---|---|---|---|---|
| (before) area-2 root build | 42852 | area-2 | area-2 | none | none | PoR: light grey walls, cyan edge lines, cyan ceiling, brown floor, door (`00-live-before-stop-42852.png` shows 14,4 N) |
| **A: design copy, stock root** | 35300 | **stock** | **stock** | **area-2** | **area-2** | **stock**: red brick, gold beam ceiling, grey floor, stock door (`04-varA-14-4-S.png`) |
| final: area-2 restored | 38388 | area-2 | area-2 | none | none | PoR (`05-final-area2-14-4-S.png`) |

- **OBSERVED:** variant A at 14,4 S (`04-varA-14-4-S.png`) is 3.1% pixel-equal to the T14k restored-build
  shot at the same cell (`T14k\49-prev-a2-14-4-S.png`). The final restored shot is **100.0%** equal to the
  same reference over the 3-D pane box (56,107 to 234,322). So the stock view came from the root copy, and
  the design copy did not change it.
- **OBSERVED:** variant A at 15,4 W (`03-varA-begin.png`) also shows stock red brick and the stock gold ceiling.
- **OBSERVED:** the start cell (15,4 W) and the cell after `up` (14,4) were both checked in variant A. Only
  these two views were read; other areas were not.

The design-folder copies were verified present with their sha before and after the window ran, so the
engine had the files and did not use them.

## 4. What was not tested

1. **Per-id names in a design folder** (`PICA1017.TLB`, `CPIC1xxx.TLB`, `BIGP0xxx.TLB`, `SPRI0xxx.TLB`). Their
   DOS binding needs an event or cell that is bound to that id. Not run. Some of them may be design-first
   (HYPOTHESIS); this run does not show it.
2. **`MONST%03d.dat` in a design** (the stock HEIRS design has per-design monster files). Whether DOS reads
   them design-first is not tested (HYPOTHESIS: data is design-first, art is root only, from this run's split).
3. **Other art classes** (`8X8DB.TLB`, `CPIC.TLB`, `PIC*.TLB`, `BIGPIC`, `TITLE`, `ALWAYS`, `FRAME`, `MENU`, `GEN`).
   Only `8X8DC` and `BACK` were copied into a design.
4. **Whether a design copy of a root file would ever win** (for example, a design `8X8DB.TLB` alone). Not tested.

## 5. Consequences

- **PoR module for DOS FRUA:** a design folder alone does not carry the PoR walls or backdrop. For these two
  classes the module needs a root overwrite (a "hack"), which is the UA Shell hack-manager model. The module can
  still carry its geometry (`GEO*.DAT`) and its `GAME001.DAT` in the design folder, as before.
- **OpenUA (ADR-0011):** the OpenUA engine's design-first art resolver is its own policy. It is not evidence about
  DOS. ADR-0011's claim that the design folder is the first place art is read applies to OpenUA's engine only. This
  run gives no evidence that DOS does the same. Do not cite it as DOS parity.
- **`docs/gfx-frua-target-formats.md` (lines 20–26, 35–50):** its "design-first" reading comes from the Mac and
  OpenUA sources (`ua_open_art`, `l33ac`, `l17e2`). It does not describe the DOS binary. Read it as OpenUA's
  policy.
- **`docs/gfx-a4-inventory.md` section 7 (UNKNOWN, design-replaceable art):** now answered for walls and backdrop:
  root-only in DOS. The other classes stay UNKNOWN.

## 6. Run record

- Stop 1: PID 42852 (area-2 root build), stopped after SAVE backup `data\work\frua-dos-backup-T14l` (19 files,
  START.DAT included). Message to the orchestrator sent first.
- Variant A: PID 35300 (design copy, stock root), started by `start --visible` (dry-run first, all checks PASS).
  Stop 2: after SAVE backup `data\work\frua-dos-backup-T14l-r2` (19 files). Message sent first.
- Final: PID 38388 (area-2 restored in root, design folder with no TLB), **left running**. 14,4 S shown in
  `data\work\frua-dos-shots\T14l\05-final-area2-14-4-S.png`.
- Design-folder copies were moved (not deleted) to `data\work\gfx-T14l\design-copies\`.
- Stops used: 2 (the brief allowed 3). No second variant was needed.
- Screenshots: `data\work\frua-dos-shots\T14l\` (00 live, 01 boot, 02 after test, 03 begin, 04 variant A 14,4 S, 05 final 14,4 S).
- Pixel check: `data\work\gfx-T14l\pane_diff.py` (scratch, under `data`, not committed).
- Keys: `space space esc`, `t e s t enter` (UA's own prompt), `p a esc a a esc esc b`, `up right right right`. No PoR
  codeword was typed.

## 7. Not done

- The numeric 98.99 at 14,4 S was not recomputed. The measuring command was not recorded in the T14k notes. The
  restored pane is identical (100%) to the T14k restored-build shot, so the build is the same. The
  98.99 figure stands on the T14k measurement.
- No tests were written (this task adds one doc and no code). No commit, no push, no checkout.
