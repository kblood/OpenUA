# G-ART round Q, T-Q3: the full-size area-2 hang in PORSLICE (static)

**Status: STATIC, 2026-11-28. `playable: false`.** No DOS window was started or stopped, `data\work\frua-dos` was not
touched, nothing under `src/` or `data/` was written, nothing was committed. Stops used: **0**. Plan: `docs/gfx-plan-q.md`
(T-Q3, not edited). Prior: `docs/gfx-a3h-fullsize.md` (section 9), `docs/gfx-wallset-build.md` (section 9),
`docs/gfx-p11-area-designs.md`, `docs/por-conversion-plan.md` T15.5(b) and T15.8.

Labels: **OBSERVED** read from a DOS log, screenshot or the T15.8 record. **MEAS** computed by a named tool on named files.
**ASSUME** not checked. **HYPOTHESIS** not settled.

## 0. Answer in short

1. **The masters do not explain the hang (MEAS).** The full-size area-2 master and the full-size masters of areas 3, 6 and 8
   have the same structure: same header, same ids (10..16), same set sizes (sets 14, 15, 16 = 50,244 bytes each), same
   piece counts (47 per set), the same piece headers (height, width, vofs, hofs, method) and the same validator result
   (0 problems). Sets 10..13 are byte-identical to stock. Nothing in the master is outside a stock field.
2. **The one real difference is the design, not the master (OBSERVED + MEAS).** The three full-size builds that ran were
   **single-area** designs (POR3B14, POR6B1, POR8B16, one GEO each, start area 5). The area-2 full build that hung was run in
   **PORSLICE**, a 29-GEO multi-area design (GEO005..GEO033, start area 10). No full-size master has ever been run in a
   single-area area-2 design, so the experiment that separates "the area-2 master" from "PORSLICE" was never done.
3. **Load at the start is the same size in both (MEAS).** The start area of PORSLICE (GEO010) binds sets 14, 15, 16. Its
   loads are 50,244 x 3 = **150,732 bytes**, exactly the load of the working single-area full builds. So the first load
   does not differ in size.
4. **The slice design is common to the run that worked (MEAS of the file identity, OBSERVED run).** The cropped area-2
   build ran in the same `PORSLICE` design (GEO010 sha 63ef63de; T15.8 restore and `docs/gfx-a3h-fullsize.md` section 9.3,
   98.99% at 14,4 S), and the full build hung in it.
   So the PORSLICE design alone does not hang: the hang needs **PORSLICE together with the full-size sets**. Single-area full
   designs are the other half of that comparison (they work with full sets, without the slice).
4. **A candidate exists (section 5)**: the single-area P11 area-2 design (`data/work/gfx-p11/2/POR2B20.DSN`, GEO005, start 5,
   the same shape as the POR3B14 design that ran) with the full-size area-2 master. It was never run. **Not run here.**

## 1. Diff table, the masters (MEAS; `data/work/gfx-q3/gfx_q3_hang_compare.md`)

| master | file bytes | sha12 | problems | sets 14 / 15 / 16 (bytes) | 14-16 total | reads at 32766 | beyond-stock rows | piece headers vs full3 |
|---|---:|---|---:|---|---:|---|---:|---|
| **full2 (HUNG in PORSLICE)** | 278,710 | 29a6f3d5bb9d | 0 | 50,244 / 50,244 / 50,244 | 150,732 | 2/2/2 | 111 | identical |
| cropped2 (RAN in PORSLICE, 98.99%) | 233,638 | 385040217082 | 0 | 35,220 / 35,220 / 35,220 | 105,660 | 2/2/2 | 6 | differ (45 per set) |
| full3 (RAN, single area) | 278,710 | de53877ed4c1 | 0 | 50,244 x 3 | 150,732 | 2/2/2 | 111 | reference |
| full6 (RAN, single area) | 278,710 | 381a01e7976f | 0 | 50,244 x 3 | 150,732 | 2/2/2 | 111 | identical |
| full8 (RAN, single area) | 278,710 | e90358b47811 | 0 | 50,244 x 3 | 150,732 | 2/2/2 | 111 | identical |
| stock DISK2/8X8DC (retail) | 231,606 | d96bb16de544 | 0 | 37,340 / 32,384 / 33,904 (old 14-16) | - | - | - | - |

Shared by all five full builds (MEAS): header tag `HLIB`, magic 1, pointer count 9, EOF pointer = file size, id table
`10..16`, palette `ncolors 37, first 32, cmagic 24`, every piece method 21 (uncompressed), max piece 88 x 56 (the stock
maximum). Set byte offsets are identical across the full builds (set 14 at 127,978; set 15 at 178,222; set 16 at 228,466).
The stock file already has offsets above 0xFFFF (set 16 at 197,702), so the full builds add no new 16-bit offset.

Set 14-16 spans: the cropped build has 35,220 bytes each, the full build 50,244 bytes each (+15,024 per set). Single set sizes
in the full build are below the 2 x 32,766 bound, i.e. two loader reads each, the same count as the cropped build
(section 3).

## 2. Diff table, the designs (MEAS; OBSERVED for the run identity)

| design | run in DOS with | start area | GEO files | art sets (HDR[4..6]) | sets loaded by the start GEO (bytes) |
|---|---|---:|---:|---|---|
| **PORSLICE** (`data/work/frua-dos/game/PORSLICE.DSN`) | full2 HUNG; cropped2 OK | 10 | 29 (GEO005..GEO033) | union [1, 5, 7, 8, 10, 13, 14, 15, 16] | GEO010 [14, 15, 16] = 150,732 full / 105,660 cropped |
| P11 area 2 (`gfx-p11/2/POR2B20.DSN`) | not run | 5 | 1 (GEO005) | [14, 15, 16] | [14, 15, 16] = 150,732 (full) |
| P11 area 3 (`gfx-p11/3/POR3B14.DSN`) | full3 RAN | 5 | 1 (GEO005) | [14, 15, 16] | 150,732 (full) |
| P11 area 6 (`gfx-p11/6/POR6B1.DSN`) | full6 RAN | 6 | 1 (GEO006) | [14, 15, 16] | 150,732 (full) |
| P11 area 8 (`gfx-p11/8/POR8B16.DSN`) | full8 RAN | 8 | 1 (GEO008) | [14, 15, 16] | 150,732 (full) |

Facts behind the table (MEAS):

- **PORSLICE binds the converted sets from more than one GEO.** GEO008, GEO009, GEO010 bind [14, 15, 16]. GEO028..GEO033
  bind [5, 10, 16], so set 16 (full 50,244) is also used there. GEO005..GEO007, GEO011..GEO015, GEO021..GEO023 bind
  [5, 10, 13] or [5, 7, 13]. GEO016..GEO020, GEO024..GEO027 bind [5, 8, 1]. So the slice loads the 8X8DB ids 1, 5, 7, 8
  (stock) and the 8X8DC ids 10, 13, 14, 15, 16 (13 and 10 stock, 14..16 converted).
- **GEO010 (area 10, the start) and the P11 area-2 GEO005 have the same header** (290 bytes, every byte equal) and the same
  slot histogram (slot 11 appears 240 times as a wall nibble, slot 14 three times, no slot 1). They are not byte-identical:
  **96 of 256 cells differ in their four wall bytes**. The wall-type sets differ too: the three converted-set GEOs of the
  slice (GEO008, GEO009, GEO010) carry types [0, 224, 240], with no type-16 (secret) byte, while the four P11 single-area
  designs carry type 16 (POR2B20 [16, 224, 240], POR3B14 [16, 224, 240], POR6B1 [16, 224, 240], POR8B16 [16, 224]). MEAS.
  Cause not established (ASSUME: the slice builds area 10 from `area-2.json`, the P11 design from its own manifest).
- **Swap 11 <-> 14 is present in both designs** (MEAS, slot histogram above). The area-2 master builds record the same swap
  in their `build.json` (`variant.swaps [[11, 14]]`, `wall_bindings "11": 14, "14": 11`). The T15.5 swap hypothesis is therefore not the difference between the two designs.
- **The area-2 full build and the area-2 cropped build have the same manifest and swap** (`build.json`, `variant.swaps
  [[11, 14]]`, `bearing region0`). The full one adds `cut: fullsize`. So the hung master is the cropped master's
  configuration, cut at full size, nothing else.

## 3. The 0x7ffe read (OBSERVED log; MEAS arithmetic; source read)

- The engine's chunked read is `jt401(refnum, buffer, 32766)` (`src/engine/boot.c:41538`, `:41583`). 32766 = 0x7ffe.
- The DOSBox-X log of every window carries the line `INT 21h READ warning: DX=ba08h CX=7ffeh exceeds 64KB, truncating
  to 7ffeh`. It appears in **116 of 186** logs in `data/work/dosbox-x/run/`, including the log of the window that is
  running now (pid 9152), so it is the routine boot read and does not identify the hung run (OBSERVED).
- The DOSBox message wording is not literal for 32,766 bytes. The arithmetic is DX + CX = 0xba08 + 0x7ffe = **0x13a06**,
  which passes the 64 KB segment (MEAS). That is the reason DOSBox gives. What DOS does with the wrap is UNKNOWN.
- The T15.8 log's last line is this read. The same last line is in 116 other logs, so a log tail does not identify a hang
  (OBSERVED). **Ruled down** as the cause, because it occurs in normal runs too.
- The full and cropped builds both need two such reads per set (MEAS, table in section 1), so the read count per set does not
  differ between the hung and the working masters.

## 4. Ranked causes (ALL HYPOTHESIS)

| rank | cause | evidence for | evidence against | test |
|---:|---|---|---|---|
| 1 | **The multi-area PORSLICE design with 50 K converted sets exceeds a DOS-side budget** that the single-area full builds (same 150,732 bytes at their start) do not. The extra resident data is elsewhere in the slice (29 GEOs, the 8X8DB sets, event pictures). | Only full-size run in a multi-area design hangs; every single-area full run (3 areas) works; the cropped slice (105,660) works. | The start-area bytes are identical in size; no DOS budget is known (UNKNOWN; the Mac pool of 450 K in `src/engine/boot.c:12944-12960` is not the DOS one). | Single-area P11 area 2 full (section 5). Draws = PORSLICE-specific. |
| 2 | **Wall content of the slice's converted-set GEOs interacts with the full sets**: GEO008..010 have no type-16 (secret) wall byte and 96 cells of GEO010 differ from the P11 candidate. A full-size piece reached through those bytes could hang only with the full sets. | MEAS: 96 of 256 cells; type 16 absent from GEO008..010 and present in all four P11 designs. | The same GEO010 ran with the cropped sets (section 0 item 4), so the content alone does not hang; it can only matter in combination with the full sets. | Same candidate: if P11 draws, the difference is not what hangs. |
| 3 | **Set 16 at full size is also used by GEO028..GEO033** ([5, 10, 16]); if the engine reads every set named in the design when it loads the module, the 15,024-byte growth of set 16 adds to the slice. | MEAS: set 16 appears in six GEOs of the slice and not in the single-area designs. | The start area does not name set 16 except through its three sets (GEO010 [14, 15, 16]); an unvisited area should not load its set. | Not tested by the candidate. Needs a slice test with GEO028..033 removed (out of T-Q3). |
| 4 | **The area-2 full master itself** (a value the engine reads inside the set, beyond what the validator checks). | Only the area-2 master is run in PORSLICE; the other full masters were not run in the slice. | Piece headers identical to areas 3, 6 and 8; 0 validator problems; beyond-stock counts equal (111). Nothing static. | Candidate: if the single-area area-2 full hangs too, the master is the cause (rank 4 moves to 1). |
| 5 | **Swap 11 <-> 14 with full-size sets.** (T15.5 hypothesis 2.) | The swap is the only area-2-specific build setting. | **Ruled down: OBSERVED that the no-swap full build also hangs in PORSLICE** (T15.8 D2a) and the swap full build hung in the fifth window of T14k (`gfx-a3h-fullsize.md` section 9.3). | none needed |
| 6 | **The 0x7ffe read crossing the 64 K segment** (section 3). | The wrap is real (MEAS). | Present in 116 of 186 logs, including normal boots. **Ruled down.** | none |
| 7 | **TLB structure beyond a stock limit** (offsets, header fields, piece bearings, palette). | The stock file already uses offsets above 0xFFFF; the full builds have one extra piece size class. | Validator 0 problems; headers identical to the working full builds; max piece 88 x 56 = stock maximum. **Ruled down**, and not discriminating. | none |

**Ranking note.** Rank 1 and rank 2 are both properties of PORSLICE and both are confirmed or killed by the same single-area
candidate. Rank 4 moves up only if the candidate hangs.

## 5. DOS candidate: exists (described, NOT run)

**Candidate: single-area area-2 full build in the P11 design (T-Q3 candidate, for a later DOS run).**

- Design: `data/work/gfx-p11/2/POR2B20.DSN` (GEO005.DAT, start area 5, art sets [14, 15, 16], swap 11 <-> 14 in the wall
  bytes). This is the P11 renumbering of the area-2 design; the T15a `POR2B20` copies (GEO002, start area 2) are not this
  design. The T15a copies failed with DISK READ ERROR at 0,0 because start area 2 is overland (T15.8 and P11, OBSERVED); the
  renumbered design has never been run (ASSUME it runs, as POR3B14, POR6B1 and POR8B16 with start area 5..8 did).
- Master: `data/work/gfx-a3h/area2/full-r0/8X8DC.TLB` (sha12 29a6f3d5bb9d, swap [[11, 14]], cut fullsize, bearing region0).
  Installed in the work copy's root as 8X8DC.TLB. The backdrop (BACK) is not part of this comparison; use the one the run
  plan records, and note it in the run log.
- Backup first: SAVE, START.DAT and the design folder to a new `data\work\frua-dos-backup-<tag>`. Message the user before
  every window stop. Start with `tools/por_frua_dos.py start --visible` (no `-I`). Keys `T E S T ENTER` only at UA's own
  "type anything" prompt, after the screen is checked. Screenshots to `data\work\frua-dos-shots\<tag>\`.
- Measurement: start at 15,4 W (the T15.8 start). Pass criterion for "draws": the area-2 walls are drawn at the start and a
  step or turn responds (keys respond, not the 6 s wait); score with `tools/gfx_p11_dos_score.py` against the survey view.
- Restore: the cropped area-2 build (sha12 385040217082, PORSLICE GEO010 sha 63ef63de) and START.DAT from the backup;
  `cmp` against the backup; one stop for the restore.

**Reading the result:**

- **Draws.** The full area-2 master is fine in a single-area design. The hang is PORSLICE-specific (rank 1 or 2). The next
  step would be a slice test, outside T-Q3, with GEO028..033 removed (rank 3).
- **Hangs.** The area-2 full master (or its single-area design) is the cause (rank 4). Nothing static points to a value in
  it, so the next step would be a per-set bisection (set 14 only, then 15, then 16), each a separate DOS run.

## 6. Limits and UNKNOWN

- **UNKNOWN: the DOS budget** for loaded wall sets and resident design data. `src/engine/boot.c` is the Mac-release code
  (450 K pool in the comments); the DOS executable is not in this repo, so the DOS pool size is not known.
- **UNKNOWN: what DOS does with the 0x7ffe read** that crosses the 64 K segment (section 3).
- **ASSUME: the slice's area 10 is the P11 area 2 with the `area-2.json` manifest** (T15.5 and `docs/por-slice-build.md`
  line 124). The 96-cell wall difference is MEAS and its cause is not established.
- **Not measured:** no DOS run of any full-size area-2 build in a single-area design. The T14k and T15.8 numbers are the only
  DOS data, and they are PORSLICE runs.
- The working full-size runs (areas 3, 6, 8) were scored in DOS in T14k (`gfx-a3h-fullsize.md` section 9); they are the reason
  the single-area designs are called "working" here (OBSERVED on screen, MEAS on score).

## 7. Files and tests

- Tool: `tools/gfx_q3_hang_compare.py` (read only; writes only `--out`). Uses `tools/gfx_walls_validate.py`, `tools/geo.py`
  (read only).
- Output (git-ignored): `data/work/gfx-q3/gfx_q3_hang_compare.json`, `data/work/gfx-q3/gfx_q3_hang_compare.md`.
- Tests: `tests/test_gfx_q3_hang_compare.py`, **14 passed, 0 skipped** (`OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures"
  OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" python -m pytest tests/test_gfx_q3_hang_compare.py -q`, one run).
- `tests/test_gfx_walls_validate.py` (listed in the plan) was **not** run, because the brief allowed only the new tests.
- Commands used: `python tools/gfx_q3_hang_compare.py --stock ... --db ... --master full2=... --master full3=... --design
  slice=data/work/frua-dos/game/PORSLICE.DSN --design p11-2=data/work/gfx-p11/2/POR2B20.DSN --ref full3 --out data/work/gfx-q3`.
- Scratch probes (scratchpad, not in the repo): `probe.py`, `probe2.py`, `probe3.py`.
- Read only: `G:\Games\Unlimited Adventures\DISK2\8X8DC.TLB` and `8X8DB.TLB`; `/d/Modding/GoldBoxEditor/hackdocs/GEOGRIDS.TXT`,
  `TLBFORM.TXT`.

## 8. Update 2026-12-05 (Q-D4b, Q-D7)

- Q-D4b (`docs/gfx-q-d4b-run.md`): the section 5 candidate DRAWS. Ranks 4, 5, 6, 7 are out; the hang is slice-specific.
- Q-D7 (`docs/gfx-q-d7-run.md`): PORSLICE without GEO028..033 still HANGS. **Rank 3 is out.** Ranks 1 and 2 remain; Q-D8
  (single-area design carrying the slice GEO010) separates them.
- Q-D8 (`docs/gfx-q-d8-run.md`): the single-area design that draws, with only its GEO swapped for the slice GEO010,
  HANGS. **Rank 1 is out as the trigger; rank 2 (GEO010 content) is in.** GEO010 hooks the start cell and its neighbours
  to event 16 (byte 4 = 0x10); the P11 GEO has no hooks. Q-D9 clears the hooks to split events from wall bytes.
- Q-D9 (`docs/gfx-q-d9-run.md`): the same GEO010 with all cell event hooks cleared DRAWS. **The hang needs the cell
  event hooks** (hook 16 at the start cell) plus the full-size sets; the wall bytes are not the cause.
