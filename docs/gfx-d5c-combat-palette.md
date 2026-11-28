# G-ART D5c (PLAN P, follow-up to D5b): the monster colours, the swap room with the orc, and the module wiring

Labels: OBSERVED = seen on a DOSBox-X screenshot (path given) or read from a file here; MEAS = measured from a file
or PNG here; ASSUME = taken without proof; HYPOTHESIS = not settled.

Screen colours are read from the PNGs as they are (DOSBox-X rendering, not the stored 8-bit palette values; the
rendered values differ from the stored ones by 1..14 levels, so colours are compared as measured screen values).

## 0. Results in one table

| Question | Answer | Label | Evidence |
|---|---|---|---|
| Which picture class are the stock monsters? | Root `CPIC.TLB` (sha `425db34d`), the combat monster pictures | OBSERVED (R1 has no `CPIC1003`, the shapes are the stock spearmen); ASSUME (class name from D5-3 / T14.27 loader notes) | `frua-dos-shots\D5b\R1-04-combat.png` |
| Which monsters are green with pink shields in R3? | **Not stock.** The four figures in R2, R3, R4 are the PoR orc (`CPIC1003.TLB` per-id file) in PoR colours. Their colour counts equal the orc counts of T14.27 (red 1060, light red 979, brown 832) | OBSERVED (counts), HYPOTHESIS (identity of the four figures as orcs) | `D5b\R2-02`, `D5c\R4-09-combat.png`, T14.27 |
| Does pack5's palette item 0 change the monster colours? | No. pack4 and pack5 per-id palette items are byte-identical, and equal the stock DUNGCOM sub item 0 | MEAS | section 1.2 |
| Does the swap change any stock monster pixel? | No. Stock CPIC uses **0** pixels of entry 8 and 33,948 of entry 0; the swap changes tile payload bytes only, never CPIC | MEAS | `gfx_orc_dark_grey.stock_entry_usage` |
| Why did the monsters change colour between R1 and R2-R4? | The orc per-id file and/or the A4e root DUNGCOM (both are present in R2-R4 and absent in R1). Not separated: no run has the orc file with stock root, or the A4e root without the orc | HYPOTHESIS | section 1.3 |
| Swap room + PoR orc in one combat (task 2) | Run R4: pack5 + A4e root DUNGCOM + orc **baseline** (PoR 8 -> entry 0). Field dark grey 82.4%, black 4.7%, the orc colours as in R2 | OBSERVED | `data\work\frua-dos-shots\D5c\R4-09-combat.png` |
| Module build wiring (task 3) | `combat.dungcom` = `swap`, sets 1..5. `gfx_build_module.py` writes `DUNG1001..1005` into `design-local/common/`. Real build reproduces the pack5 per-id files byte for byte | MEAS (test) | section 3 |

## 1. Task 1: the monster colours (static, plus the R1-R4 screens)

### 1.1 The screens (the same fight, the same four figures)

All five shots show the same battle: the same party (TESTA at the right), the same four monsters in the upper-left and
lower-middle, the same room. The runs differ in the root DUNGCOM, the per-id room file, and whether the orc per-id file
is present:

| Run | Shot | Room tiles | Root DUNGCOM | Orc per-id file | Field (dark grey 85 / black 0) | Monster colours (box 25..170 x 185..300, px) |
|---|---|---|---|---|---|---|
| D5 run A | `D5\A-12-combat.png` | DUNG1001 (stock palette) | stock `d3b1eaa7` | none | blue field (room tiles not drawn) | (93,36,4) 956, (227,0,4) 476, (255,89,0) 324: orange-red stock spearmen |
| R1 (D5b) | `D5b\R1-04-combat.png` | pack4 | stock `d3b1eaa7` | none | black 83.9% | (93,36,4) 956, (227,0,4) 476, (255,89,0) 324: same as run A |
| R2 (D5b) | `D5b\R2-02-combat.png` | pack4 | A4e `a06d9f86` | v8 | black 83.1% | (178,146,65) 1060, (69,117,8) 979, (170,109,97) 832 |
| R3 (D5b) | `D5b\R3-02-combat.png` | pack5 | A4e `a06d9f86` | v8 | dark grey 84.2% | (178,146,65) 794, (69,117,8) 729, (170,109,97) 626 (one figure sits below the box, see 1.3) |
| R4 (D5c) | `D5c\R4-09-combat.png` | pack5 | A4e `a06d9f86` | baseline | dark grey 82.4%, black 4.7% | (178,146,65) 1060, (69,117,8) 979, (170,109,97) 832 |

- R2 and R4 have identical per-colour counts, and the figures sit at the same places (MEAS). R2 and R4 differ only in
  the room tiles (pack4 vs pack5) and the orc's PoR-8 mapping (v8 vs baseline). So the room and the orc variant do not
  change the orc's three main colours.
- The three colours (red 1060, light red 979, brown 832) are the counts T14.27 recorded for the PoR orc in PoR colours
  (OBSERVED there in `T14n\17-w3-combat.png`). So the four figures from R2 onwards are the orc, not stock monsters.
  The brief's "stock monsters are green with pink shields" is the orc.

### 1.2 The palettes (MEAS)

- `data\work\gfx-d5\pack4\palette\DUNGCOM.TLB` and `pack5\palette\DUNGCOM.TLB` are both sha `7b8866bd` (the P3 root
  patch, not used by the room).
- The per-id room file's palette item 0 (`DUNG1001.TLB`, 680 bytes, entries 32..255): **identical in pack4 and pack5**,
  and equal to the stock DUNGCOM sub-1 item 0 (stock `d3b1eaa7`) on entries 144..255.
- Pixel tiles differ in all five sets (sha differs: DUNG1001 pack4 `60157f45`, pack5 `f8b8b942`; the other four too).
- The A4e root (`a06d9f86`) changes 9 entries per sub (174, 179, 193, 194, 202, 228, 247, 252, 254; MEAS, see
  `gfx_dungcom_pack.root_patch_changes`). The P3 root (`7b8866bd`) changes 14 (adds 181, 199, 226, 236, 255).
- The shot colours in R2/R4 match the stock sub-1 values on entries 179, 194, 202, 247, 252 (rounded by the DAC) and
  not the A4e values. So the figures in R2-R4 take their colours from the stock-valued palette, not from the A4e root
  entries. Consistent with the T15.16 finding that the room palette (per-id item 0) is what the screen uses, and with the
  orc's own palette item (HYPOTHESIS: `CPIC1003.TLB` commits it; not read here).

### 1.3 Why R1 differs from R2-R4 (HYPOTHESIS)

R1 (no orc file, stock root) gives orange-red stock spearmen; R2-R4 (orc file, A4e root) give the orc. Two changes
separate them, and no run has one without the other: (a) the orc per-id file is present, (b) the root DUNGCOM is the A4e
patch. The swap is not one of them (pack4 and pack5 show the same orc colours in R2 vs R4, and R3 vs R4 layout apart).
R3's lower counts come from layout, not colour: in R3 one figure sits below y=300 (outside the box), so its pixels are
not counted. This is MEAS from the image, not a colour change.

### 1.4 Does the swap touch monsters? (MEAS)

- Stock CPIC (`data\work\frua-dos-backup-D5a\game-root-files\CPIC.TLB`): 231,552 pixels in total; **entry 8 = 0**;
  entry 0 = 33,948. So the tile swap (0 <-> 8 on tiles only) cannot change a stock monster pixel.
- The orc's PoR-8 pixels (88 of 576, `gfx_orc_dark_grey`) are the only pixels that the orc variant moves (v8: entry 8;
  baseline: entry 0). Baseline keeps them black.

## 2. Task 2: the swap room and the PoR orc in one combat (DOS run R4)

Setup (`data\work\frua-dos-backup-D5c` holds the state before the run; SHA256SUMS.txt, 49 files):
- Design: `data\work\gfx-d5\design-A\PORSLICE.DSN` (GEO010 `7b31086b`, PICF1235 `2f5d79df`), the design the D5b runs used.
- Design-local: `DUNG1001..1005.TLB` = pack5 (`f8b8b942`, ..., DUNG1005 `def2f05f`); `CPIC1003.TLB` = the A4e baseline
  (`80e70be8`, the orc with PoR 8 -> entry 0).
- Root: `8X8DC` 38504021, `BACK` e3b8a926, `CPIC` 425db34d, `WILDCOM` 2845d29a (the area-2 walls build), `DUNGCOM`
  = A4e `a06d9f86`.
- Route: copy protection `T E S T ENTER` (UA's own prompt); `Space`, `Esc` before it as in D5; `P`; `A`+`DOWN DOWN
  ENTER`; `DOWN ENTER ESC`; `B`; the 25-key R_A3 route (`data\work\gfx-T15b\keys\routes.json`, `--pace-ms 500
  --hold-ms 150`); `ENTER`; `ENTER`.
- Process note: the first key batch in this run skipped the Space/Esc and the P/A/B preamble, and the route keys were
  sent at the title screen. It did not change the state (sizes identical, `D5c\R4-02`/`R4-03` 25,309 bytes), and the
  preamble was then run in order. The shots `R4-01..R4-03` are therefore not the combat; only `R4-09` is.

Shots (`data\work\frua-dos-shots\D5c\`): `R4-00-boot.png`, `R4-01-after-test.png`, `R4-04-state-check.png` (main
menu, design PORSLICE.DSN), `R4-05-after-p.png`, `R4-06-party.png`, `R4-07-begin.png`, `R4-08-after-route.png` (the
orc picture, 29,872 bytes, as in D5 `A-11`), `R4-09-combat.png` (combat), `R-final-boot.png` (restored build).

Colours (MEAS, `R4-09-combat.png`):

| Class | Field box 25..358 x 70..355 | PoR combat screen (`ev-t228p\shots\abnormal-01-after-e3.png`, D5b table) |
|---|---|---|
| dark grey (85,85,85) | 82.4% | 58.9% |
| black (0,0,0) | 4.7% | 11.6% |
| light grey (170,170,170) | 5.0% | 20.9% |

- Room: dark grey field (the tile swap works: PoR index 0 -> entry 8), cobble band and the diagonal wall piece, like
  the PoR combat room. The field is still greyer than PoR's (82% vs 59%) and blacker in PoR (12% vs 5%): the same colour
  family, not the same proportions. The crops are not identical, so the proportions are not a strict test (D5b section 2).
- Orc: its three main colours are the R2 values (see 1.1). The PoR-8 pixels of the orc are black in R4 (baseline), as
  the A4e baseline defines.
- Party (TESTA, the highlighted figure and the figure at right): not measured separately in this run; visually the
  same as in R1-R3.
- Verdict: the swap room and the orc now run in one combat, OBSERVED. Whether PoR 0 is dark grey and PoR 8 black
  (reading (a) of D5b) is still HYPOTHESIS: R4 shows the two agree (room 0 -> dark grey, orc 8 -> black), which is the
  configuration reading (a) predicted, but it does not prove it.

Window state: stops used in this agent: 2 (PID 16152 area-2 window, PID 11020 test window). Restored build verified
by cmp against `data\work\frua-dos-backup-D5a` and `data\work\frua-dos-backup-D5c` (all equal): root `8X8DC` 38504021,
`BACK` e3b8a926, `DUNGCOM` d3b1eaa7, `CPIC` 425db34d, `WILDCOM` 2845d29a; design `GEO010` 63ef63de; no `DUNG1*`,
`CPIC1*` or `PICF1235` in the design; `START.DAT` e2c1edc5. Running now: **PID 38596**, visible, restored
area-2 walls build. Boot shot `data\work\frua-dos-shots\D5c\R-final-boot.png`.

## 3. Task 3: the module build (`tools/gfx_build_module.py`, `tools/gfx_build_module.json`)

- Config: `combat.dungcom = {variant: "swap", sets: [1,2,3,4,5]}`. Only `swap` and the sets are valid
  (`load_config` refuses anything else).
- Build: the `combat` step (not a new step, so the step list and its dependency tests do not change) calls
  `gfx_dungcom_pack.build(ctx.pool, ctx.disk2, combat/dungcom, variant)`. `ctx.pool` is the POOLRAD folder, where
  `DUNGCOM.DAX` lives (the first version passed the install root and failed in the real test; fixed).
- Package: `design-local/common/` gets `DUNG1001..1005.TLB` from `combat/dungcom/perid-tiles/` next to the CPIC and PIC
  files. The README lists them and counts them separately.
- Palette: the build does not write the root DUNGCOM (only the tiles are copied; the room uses its own palette item 0,
  which is stock, MEAS).
- Sets 2-5: they get the same PoR tiles (ASSUME, `gfx_dungcom_pack` writes the same tiles into each set). Only set 1 is
  observed in DOS (the orc room asks for set 1, from the module header id). No converted encounter has been shown to ask
  for sets 2-5; `tools/por_to_frua.py` and `tools/geo.py` write no DungCom id (MEAS, D5b section 5).
- `gfx_dungcom_pack.py` added to the build's `TOOL_FILES` (hashed into BUILD.json).
- No tool default was changed: `gfx_dungcom_pack.build` still defaults to `ega`.

## 4. Tests

Run one at a time with `OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"` and `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`:

| File | Result |
|---|---|
| `tests/test_gfx_build_dungcom.py` (new, 9) | 9 passed (includes a real byte-for-byte check of the five per-id files against `data\work\gfx-d5\pack5\perid-tiles`) |
| `tests/test_gfx_build_module.py` | 23 passed (real areas 3 and 5 walls + package, now with the dungcom combat step) |
| `tests/test_gfx_dungcom_pack.py` | 24 passed |
| `tests/test_gfx_dungcom_dos_compare.py` | 7 passed |
| `tests/test_gfx_combat_pack.py` | 21 passed |
| `tests/test_gfx_a4e_combat_palette.py` | 22 passed |
| `tests/test_gfx_orc_dark_grey.py` | 11 passed |

Total 117 passed, no failures, no skips in these runs.

## 5. Not done / next

1. Separate the R1 -> R2 colour change (orc file vs A4e root): one DOS run with the orc file and the stock root (no
   A4e patch). Not run: the stop budget (2 of 5 used; the brief's plan kept the rest in reserve).
2. The orc's own palette commit: not read from `CPIC1003.TLB`; HYPOTHESIS that it is the source of the orc colours.
3. Sets 2-5 in DOS: not run.
4. The module build's own `CPIC1003.TLB` is not compared with the A4e baseline (`80e70be8`): the build's combat step
   uses `gfx_combat_pack` (P3 palette plan), which may differ from the A4e variant. Not checked here.
5. The root `DUNGCOM` of the module build: not written (the palette plan of the build is unchanged).

## 6. Files

- Shots: `data\work\frua-dos-shots\D5c\` (R4-00 .. R4-09, R-final-boot); earlier D5b shots as in D5b section 8.
- Backups: `data\work\frua-dos-backup-D5c` (49 files, SHA256SUMS.txt), `data\work\frua-dos-backup-D5a` (unchanged).
- Build output of the test: `data\work\gfx-d5c` is not written (the test uses a temp folder under pytest).
- Code: `tools/gfx_build_module.py`, `tools/gfx_build_module.json`, `tests/test_gfx_build_dungcom.py`.
