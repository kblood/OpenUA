# G-ART Q2 T-Q4: combat sets 2-5 and the orc palette source (static)

**Status: 2026-11-28. Static only. Stops used: 0. No DOS run, no DOSBox-X start or stop; `data/work/frua-dos`
not read or written. `playable: false`.** Nothing is committed. Results: `data/work/gfx-q2/t-q4/`.

Labels: OBSERVED = read from a file or source line; MEAS = measured by `tools/gfx_q4_dungcom_set.py` on files;
ASSUME = taken without proof; HYPOTHESIS = not settled.

## 1. The header byte that picks the set

- **OBSERVED (source):** `src/engine/boot.c` `l3f24`, lines 55827-55862. The outdoor branch (game record byte 34
  set, the dungeon walk) reads `lib_id = ds[12]` (0 becomes 1) and loads `DungCom1` with that id. The indoor branch
  reads `ds[264]` and loads `WildCom1`. `ds` is the GEO HDR data.
- **MEAS (file):** the HDR chunk of a GEO file starts at file offset 24 (the `HDR ` tag at 16, BE size 290 at 20,
  `docs/gfx-plan-q2.md` names the layout). So `ds[12]` is **file byte 36** and `ds[264]` is file byte 288.
- **MEAS:** `data/work/frua-dos-backup-D5e/PORSLICE.DSN/GEO010.DAT` (sha `63ef63de`, the area-2 design) has file
  byte 36 = **1** (DungCom1, matching the D5 finding that every converted combat asked set 1) and byte 288 = 0.
- **ASSUME:** the D5e combat took the outdoor path (it showed the DUNG room, not `WildCom1`). The Q-D2 screen decides it.
- So the header-byte question of the plan is answered: it is byte 36, and the plan's "header byte not found" risk
  does not apply. What is still open is the in-game effect (Q-D2).

## 2. Variants (TEST-ONLY, built on the D5e backup)

Each is a copy of the D5e `PORSLICE.DSN` with a `TEST-ONLY-DO-NOT-SHIP.txt` label inside it. Read back by the tool.

| Variant | Folder | Change vs backup | Read back |
|---|---|---|---|
| set 2 | `data/work/gfx-q2/t-q4/variants/set2/PORSLICE.DSN/` | GEO010 byte 36 = 2; `DUNG1001..1005.TLB` = pack5 perid-markers | byte 36 = 2 (MEAS); GEO010 `c7b63836`; 29 other files equal backup |
| set 5 | `data/work/gfx-q2/t-q4/variants/set5/PORSLICE.DSN/` | GEO010 byte 36 = 5; same five marker files | byte 36 = 5 (MEAS); GEO010 `ec75f9d5`; 29 equal |
| orc | `data/work/gfx-q2/t-q4/variants/orc/PORSLICE.DSN/` | `CPIC1003.TLB` (`80e70be8`) added; GEO010 unchanged (id 1); no DUNG files, so the stock room | byte 36 = 1; GEO010 `63ef63de`; 30 equal |

The five marker files are `data/work/gfx-d5/pack5/perid-markers/DUNG1001..1005.TLB` (MEAS: `7a4260c0`, `e3f5ebbc`,
`94203a05`, `ced02ab1`, `29001c54`). The orc file is `data/work/gfx-a4e/design-copies/CPIC1003.TLB` (MEAS `80e70be8`,
the A4e baseline, equal to `window-dungcom/CPIC1003.TLB`).

The stock root DUNGCOM is `G:/Games/Unlimited Adventures/DISK2/DUNGCOM.TLB`, sha `d3b1eaa7` (MEAS, read only; the
backup copy is the same). The variants do not contain a root file. Q-D2 must put the stock root in place for the orc run.

## 3. The orc palette source

- **MEAS:** `CPIC1003.TLB` is a TILE HLIB with **two items, both 24x24 picture items (method 0x15), and no palette
  item**. So the orc file carries no colours of its own. The plan's question "read the palette item inside
  `CPIC1003.TLB`" has the answer: there is none.
- **OBSERVED (A4f, cited in the `tools/gfx_dungcom_pack.py` docstring and `docs/gfx-d5b-dungcom-dos.md`):** DOS ignores a design-local palette. The orc's
  colours therefore come from the **root** DUNGCOM palette item (ASSUME: DungCom1, sub 0, for set 1).
- The orc's pixels are FRUA palette entries (MEAS, deplanarised). Of 576 px (both banks equal), entry 0 = 88 px
  (PoR 8, not in any palette item: its colour comes from the screen, black by probe E, OBSERVED in
  `docs/gfx-d5b-dungcom-dos.md`), entry 255 = 306 px (the key, never drawn), and the other 182 px sit on
  entries 174-254 (the window).

### Predicted orc colours under three roots (ASSUME: sub 0 palette item)

Pixels per entry (MEAS count, RGB predicted):

| entry (px) | stock root `d3b1eaa7` | A4e window root `a06d9f86` | P3 pack5 root `7b8866bd` |
|---|---|---|---|
| 174 (2) | 255,103,0 | 0,170,170 | 170,0,170 |
| 179 (56) | 179,147,67 | **170,0,0** | **85,255,85** |
| 193 (5) | 147,135,119 | 170,0,170 | 0,170,0 |
| 194 (43) | 171,111,99 | 170,85,0 | 0,170,170 |
| 202 (6) | 175,195,219 | 170,170,170 | 170,0,0 |
| 228 (2) | 39,15,127 | 85,85,255 | 170,170,170 |
| 247 (6) | 63,139,99 | 85,255,255 | 85,85,255 |
| 252 (50) | 71,119,11 | 255,85,85 | 170,85,0 |
| 254 (12) | 0,0,0 | 255,255,255 | 0,0,170 |

- **Discrepancy (HYPOTHESIS, not settled):** `docs/por-conversion-plan.md` (T15 notes, line 931) records the orc in
  the R2-R4 runs as **green**. The A4e window root predicts entry 179 (56 px, the largest orc band) as **red**. The
  P3 root predicts green. So either the root in place in those runs was not `a06d9f86`, or DOS does not read the
  orc's entries from the palette item this way. The static work cannot say which. Q-D2 must check the orc's colour
  on screen against all three columns before any root is chosen (U5 stays open).

### Marker sets (what each set should look like)

Each marker file paints one solid entry on every tile (MEAS, all 26 tiles, 14,976 px):

| set | marker entry | predicted room colour (stock sub k-1) |
|---|---|---|
| 1 (control) | 65 | 43,87,211 (blue). Agrees with the D5 run A screen, "blue field, room tiles not drawn" (OBSERVED, `docs/gfx-d5c-combat-palette.md` line 31) |
| 2 | 66 | 0,171,0 (green) |
| 3 | 68 | 171,0,0 (red) |
| 4 | 69 | 171,0,171 (magenta) |
| 5 | 71 | 195,179,163 (tan) |

ASSUME: the room uses the palette item of the set's own sub (sub k-1) in the root in force, as the D5 run did for set 1.

## 4. Test and tool

- `tools/gfx_q4_dungcom_set.py` (new). Reads the D5e backup, the stock DISK2 and the pack folders read-only; writes
  only under `--out` (must sit under a folder named `data`, must be new or empty).
- `tests/test_gfx_q4_dungcom_set.py` (new): **12 passed** in one run with `OPENUA_FRUA_DOS="G:/Games/Unlimited
  Adventures"` and `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`. Covers the header offset, the one-byte edit and
  refusals, the orc structure (with and without a palette item), the marker entries, the real build read-back, and
  the results folder.
- **Not run (per the brief, one pytest file only):** `tests/test_gfx_dungcom_pack.py`, `tests/test_gfx_combat_pack.py`,
  `tests/test_gfx_a4e_combat_palette.py`. The plan's acceptance lists them; run them in a separate pass.

## 5. Ready Q-D2 brief (outline; the orchestrator decides when it runs)

Preconditions: Q-D4 finished and restored and checked; the Q-D2 agent is Haiku; window stops are announced to the
user before each one; at most 5 stops; one DOS agent; `tools/por_frua_dos.py start --visible` without `-I`; the
recorded PID only.

1. Backup first: `data\work\frua-dos-backup-Q-D2` (SAVE, START.DAT, the design folder, and each root file changed).
2. **Set 2, set 5 and set 1 control.** Copy `variants\set2\PORSLICE.DSN` (then set5) over the design folder. Keep
   the stock root. Start the window; check UA's prompt on screen before any key. Route: `R_A3_orc_fight_only` via
   `tools/gfx_q8_route_replay.py` (25 keys, pace 500 ms, as the D5b run), start cell as D5e (GEO010, row/col from the
   route). Screenshot the combat screen to `data\work\frua-dos-shots\Q-D2\`. Expect the room colour in section 3
   (66 green for set 2, 71 tan for set 5, 65 blue for the control). Keys `T E S T ENTER` only at UA's own prompt.
3. **Orc.** Copy `variants\orc\PORSLICE.DSN` (CPIC1003 added, GEO010 id 1, no DUNG files) and set the stock root
   `DISK2\DUNGCOM.TLB` (sha `d3b1eaa7`). Run the same route. Measure the orc box colours on the screenshot and
   compare with the three columns in section 3. Record which column matches (OBSERVED), then restore the root.
4. **Restore** the area-2 walls build from `data\work\frua-dos-backup-D5e`: `cmp`-verify GEO010 `63ef63de`, the root
   `DUNGCOM` (`d3b1eaa7` for stock, or the backup's own copy), `CPIC` `425db34d`, and remove every `DUNG100*`,
   `CPIC1003` and the label from the design. Message the user before each stop.
5. Report: PIDs, stops used, the screenshot paths, the measured orc colours against the table, and whether the orc
   test settles the green-vs-red question (HYPOTHESIS until measured).

## 6. Open items and what they block

- Settled statically: the header byte (byte 36), the header-to-set path (outdoor branch), `CPIC1003.TLB` has no
  palette item.
- Not settled: which root the orc's colours come from in DOS (the green-vs-red conflict above). This decides U5 and
  T-Q9's default (section 5 of the plan). Q-D2 settles it, not this doc.
- Not settled: that the sets 2-5 rooms draw as predicted (Q-D2 step 2).
