# G-ART A4d: the PoR orc in DOS FRUA, root and design placement of CPIC.TLB

**Status: 2026-11-27. DOS run, 4 window stops. `playable: false`.** The DOS work copy (`data/work/frua-dos/game/`) was changed for the test and is left on the area-2 PoR build with the stock `CPIC.TLB` in the root. The install was only read. No commit.

Labels: **OBSERVED** = seen in a DOSBox-X screenshot or read from a file in this run (path given); **MEAS** = measured from a file here; **HYPOTHESIS** = not settled.

## 0. Answer in brief

1. **OBSERVED: the root `DISK2\CPIC.TLB` is read by DOS FRUA, and the id 3 monster picture on the combat screen comes from our replacement.** With the PoR orc in ptr 6 and ptr 7, the four ORC sprites are the PoR sword-and-shield figure, not the stock spear-carrier (`09-combat-root-planar.png`, `ref-por-crop-x4.png`, `diag\stock-id3-planar.png`).
2. **OBSERVED: the colours are NOT PoR's.** The monsters are green and tan. None of the RGB values we wrote appears on screen (section 4).
3. **OBSERVED: the palette item we edited in the root `CPIC.TLB` has no visible effect.** The on-screen colours are the stock palette values at 144..255, not ours. The same 112-entry block is in `DUNGCOM.TLB` (111 of 112 entries equal) and `WILDCOM.TLB` (111 of 112). **HYPOTHESIS:** the combat screen loads its palette from the combat library (DUNGCOM for dungeon combat), not from `CPIC.TLB`. Not tested (section 6).
4. **OBSERVED: the design-folder copy is ignored.** With the stock `CPIC.TLB` in the root and our copy in `PORSLICE.DSN\`, the stock spear figures are drawn (`10-combat-design-test.png`). This matches A4b (walls and backdrop are root-only in DOS), and it is one window.
5. **Not tested:** the per-id name in the design (`CPIC1003.TLB`). The four stops were used; a fifth would have broken the brief's limit. Next step, section 7.
6. **A DOS bug found and fixed along the way:** the uncompressed picture method 0x15 is **Mode-X plane-major** (4 planes over the whole picture), not row-major. A row-major payload reads back as scrambled noise (`08-combat-root-test.png`). The fixed writer is in `tools/gfx_a4d_cpic_splice.py`.

## 1. What was spliced

| item | value | label |
|---|---|---|
| source | Pool of Radiance `CPIC2` block 4, 24x24, frame 0 (the ORC picture of orc-129) | MEAS (`docs/gfx-a4c-combat-art.md`) |
| target | `DISK2\CPIC.TLB`, ptr 6 (id 3 ORC) and ptr 7 (id 131) | MEAS (id table read here) |
| size | both entries 584 bytes, the new entry 584 bytes: no pointer moves, file size 235,990 unchanged | MEAS |
| pixel key | PoR 0 -> 255 (transparent); PoR 8 -> index 0 (the A4c keyed rule); other EGA indices get palette entries (below) | ASSUME (A4c) |
| palette entries used | 174, 193, 194, 202, 206, 228, 247, 252, 254 (9 entries, least-used by the stock pictures) | MEAS |
| palette RGB written | EGA standard RGB for PoR 3, 4, 5, 6, 7, 9, 11, 12, 15 (`ppd.EGA_STANDARD_PALETTE`) | HYPOTHESIS (PoR's own palette not known) |
| output | `data\work\gfx-a4d\least-planar\CPIC.TLB`, sha256 `b0746323...` | MEAS |

**Why not 144..159:** the stock palette is one shared item, so an edit recolours every stock picture that uses the edited index. Measured (`data\work\gfx-a4d\contig144\report.json` and `least-planar\report.json`):

| window | palette entries changed | stock pixels on those entries | stock pictures touched |
|---|---|---|---|
| contiguous 144..152 (the A4c suggestion) | 9 | 10,683 | 209 of 254 |
| least-used (chosen) | 9 (174, 193, 194, 202, 206, 228, 247, 252, 254) | 295 | 50 of 254 |

Index 254 is used by no stock picture; the other eight are used by 3 to 14 stock pictures each. The 50 pictures listed are in `least-planar\report.json` (`harm.stock_pictures_touched_ids`). **Observed effect of these edits in the game: none visible** (section 4), so the cost is a table-level figure, not a seen one.

## 2. Stock `CPIC.TLB` layout (MEAS, read here)

- HLIB master, magic 1, **tag `TILE`** (`tools/gfx_dos_tlb.py` refuses it: it checks for `HLIB`). 257 pointers.
- ptr 0: id table, 254 ids. ptr 1: palette item, 8-byte header (`01 00`, first colour 144, count 112, `00 18`), then 112 RGB triples (8-bit). Entries 144..255.
- every picture: one bare entry, LE header `(height, 0, 0, width/4, 0x15)`, then the pixels.
- **Pixel order (MEAS, this run): method 0x15 is Mode-X plane-major.** The stock id 3 picture: 37% of horizontal neighbours equal when read row-major, 58% after `art_convert.deplanarize`. Our row-major payload: 67% row-major, 38% planar-read (the noise on screen). `art_convert.planarize` is the DOS writer; a round trip is exact.
- Pixel use (MEAS): indices 144..253 and 255 (key) are used; 254 is never used. Indices 0..6 and 9..16 also appear in stock pictures; the palette they use is not established (ASSUME: the game's base palette).

**Correction to `docs/gfx-a4c-combat-art.md` section 5:** that section compared the HLIB header and size and said pixel equality was not shown. The pixel order was not right in any run before this one. The A4c keyed GLIB leaf (`gfx_cpic_convert.keyed_leaf`) is linear, and is not the DOS layout; the DOS entry must be planar. This run's writer does that.

## 3. The DOS runs (4 stops; the brief's limit)

| stop | window stopped (PID) | why | SAVE backup (19 files: 18 SAVE + START.DAT; 18 hashes equal the game's) | next window (PID) | result |
|---|---|---|---|---|---|
| 1 | 38388 (area-2 build, stock CPIC) | root test 1 | `data\work\frua-dos-backup-T14m` | 3660 (root = row-major splice) | noise sprites (`08-combat-root-test.png`) |
| 2 (the spare) | 3660 | root test 2, planar fix | `frua-dos-backup-T14m-r2` | 39876 (root = planar splice) | PoR-shaped orc, wrong colours (`09-combat-root-planar.png`) |
| 3 | 39876 | design test: root stock, planar copy in `PORSLICE.DSN\` | `frua-dos-backup-T14m-r3` | 22588 | stock figures drawn (`10-combat-design-test.png`) |
| 4 | 22588 | restore area 2; design copy moved out (`data\work\gfx-a4d\design-copies\CPIC.TLB`, not deleted) | `frua-dos-backup-T14m-r4` | **44020, left running** | 3-D pane = the earlier area-2 start view, 38,664 of 38,664 pixels (`11-restored-area2-15-4.png` vs `06-begin-15-4.png`) |

Stop 2 used the spare: the first root window showed the layout bug, so the same test was repeated with the fixed file. Every stop was preceded by a message to the orchestrator and a SAVE backup.

**Keys sent (all windows):** `space space esc`; `t e s t enter` (UA's own prompt; no PoR codeword); `p`; `a`; `down down a`; `down a` (TESTA, TESTB added); `esc`; `b`. Walk (the 25-key A3 list from `data\work\por-slice-route\run-corrected\keys\A3.design.txt`, from 15,4 W, all plain cells, no passage): `up left up up up left left left up left left left` then `up up up up up left left left up left up left up`; then `enter` at the message.

**Route check (OBSERVED):** 13,1 with "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. PRESS RETURN TO CONTINUE." (`07-after-a3-walk.png`); the same text PoR shows on that cell (`docs/por-slice-route.md`). Party after the fight: TESTA HP 35 (from 37) in the design test.

## 4. What the combat screen showed

**OBSERVED shape.** Four humanoids in a 2x2-like arrangement (FRUA's own placement), each with a sword in one hand and a shield, as in PoR's orc (`ref-por-crop-x4.png`: sword left, shield right). The stock id 3 picture is a spear-carrier in orange armour (`diag\stock-id3-planar.png`). So the sprites on screen are the replaced picture.

**OBSERVED colour, not PoR's.** Sampled from `09-combat-root-planar.png` (monster area, System.Drawing): skin green `69,117,8`, tan `170,109,97`, steel `174,195,219`, blue-grey `93,101,154`, green `60,138,97`, orange `255,101,0`, battlefield `48,48,56`, black `0,0,0`, white `255,255,255`. **No pixel of the PoR red (`170,0,0`, `255,85,85`) is on screen.**

**OBSERVED: the on-screen colours are the stock palette's values, not ours.** Against the stock CPIC palette (144..255): white = 144 and black = 254 (exact); each other sampled colour is within Euclidean distance 1 to 5 of a stock entry (e.g. `174,195,219` ~ 202 `175,195,219`; `255,101,0` ~ 174 `255,103,0`; `170,109,97` ~ 194 `171,111,99`). The entries we edited (for example 193, our red) show the stock grey (`147,135,119`) there. So the edit to ptr 1 did not reach the screen.

**HYPOTHESIS (section 6):** the combat palette for 144..255 comes from the combat library's palette, not from `CPIC.TLB`.

## 5. The design-placement test (stop 3)

With stock `DISK2\CPIC.TLB` in the root and the planar copy in `PORSLICE.DSN\CPIC.TLB`, the combat screen drew the **stock** figures (orange, spears; `10-combat-design-test.png`), the same as the stock id 3 render. **OBSERVED, one window:** the design-folder `CPIC.TLB` was not used. This is the same answer A4b gave for walls and backdrop (`docs/gfx-a4b-dos-resolver.md`): DOS FRUA reads these classes from the game root.

## 6. The palette source (HYPOTHESIS)

- `DISK2\DUNGCOM.TLB` (offset 538) and `DISK2\WILDCOM.TLB` (offset 586) contain a palette block whose entries are equal to the stock CPIC palette at the same positions (111 of 112 entries identical in each, MEAS). `ART\DRAWCPIC.LBM` and `ART\DRAWCPIC.PCX` also hold these values (MEAS).
- **HYPOTHESIS H1:** on entering a combat screen, FRUA loads the palette of the combat library for the terrain (DUNGCOM for dungeon combat) and this overrides `CPIC.TLB`'s palette item for entries 144..255. **H1 is consistent with section 4 and is not tested.** It is the reason the palette edit in the root had no visible effect.
- Consequence if H1 holds: the colours of the orc are set in `DUNGCOM.TLB`, which also colours the dungeon combat backdrop. A least-harm choice would be made there (not done). The 1-entry difference between DUNGCOM and the stock block is not identified.
- The screen palette is not read from the DOS binary here; this is a static inference from the file contents plus the observed colours.

## 7. Not done (and why)

1. **Per-id design name `CPIC1003.TLB` in `PORSLICE.DSN\`**: not tested. Stops were used up (4). The design answer (generic name, root wins) is the first reason to test it; the per-id test is the next run.
2. **The palette test (H1):** edit the DUNGCOM palette entries 174..254 in the work copy root, one window, then see whether the orc turns red. Not run.
3. Bank 1 (id 131 pairing with a+128), KOBOLD (CPIC2 block 0), and the ORC LEADER: not converted or drawn.
4. PoR's own palette (the EGA RGB is a hypothesis; no colour verdict).
5. The monster layout: FRUA places the four monsters itself; the PoR layout (two rows of two) is not the same.

## 8. Files

- `tools/gfx_a4d_cpic_splice.py` (new): the splice, read-back verifier, and harm report. CLI: `--stock DISK2/CPIC.TLB --install <PoR>\POOLRAD --out data\work\...` (default: least-used window; `--contiguous-base 144` for comparison). Does not change `gfx_cpic_convert.py` or `gfx_dos_tlb.py`.
- `tests/test_gfx_a4d_cpic_splice.py` (new): **18 tests, 18 passed, 0 skipped** (`OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"`, one pytest run). Synthetic masters (14), real data (4: stock master, the splice verifies, least-used beats contiguous, the planar item equals the A4c leaf's HLIB item as art_convert writes it).
- `data\work\gfx-a4d\`: `least-planar\` (the spliced file used in tests 2 and 3, and the planar report), `least\` (the row-major file of test 1, wrong, kept as evidence), `contig144\` (comparison), `rerun-check\` (same sha as `least-planar`), `backup\CPIC.TLB.stock` (sha `425db34d...`), `design-copies\CPIC.TLB` (the planar copy moved out at stop 4), `diag\` (renders: `new-id3-ptr6.png` is our row-major payload, `stock-id3-ptr6.png` the stock row-major noise, `stock-id3-planar.png` the stock picture as DOS reads it).
- SAVE backups: `data\work\frua-dos-backup-T14m`, `-r2`, `-r3`, `-r4` (19 files each).
- Screenshots: `data\work\frua-dos-shots\T14m\` (01 boot, 02 protection, 03 party empty, 04 roster, 05 party, 06 begin 15,4, 07 message at 13,1, 08 combat root test 1 (+ `08-crop-battlefield-x4.png`), 09 combat root test 2 (planar), 10 combat design test, 11 restored area 2 at 15,4, `ref-por-crop-x4.png` the PoR orc).
- Current window: **PID 44020**, `data\work\frua-dos\frua-dos.conf`, area-2 PoR walls build: root `8X8DC.TLB` sha `38504021...`, `BACK.TLB` sha `e3b8a926...`, `CPIC.TLB` sha `425db34d...` (stock); no TLB in `PORSLICE.DSN\`.
- Housekeeping: a mistaken 1x1 PNG (`ref-por-crop-x2.png`) and two scratch lists in `/tmp` were made by this run and removed at once. No screenshot was deleted.

## 9. Commands

    python tools/gfx_a4d_cpic_splice.py --stock "G:/Games/Unlimited Adventures/DISK2/CPIC.TLB" --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/gfx-a4d/least-planar/
    python tools/gfx_a4d_cpic_splice.py --stock "G:/Games/Unlimited Adventures/DISK2/CPIC.TLB" --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/gfx-a4d/contig144/ --contiguous-base 144
    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" python -m pytest tests/test_gfx_a4d_cpic_splice.py -q --no-header -p no:cacheprovider
    # DOS (work copy only; never prepare, which would delete evidence):
    python tools/por_frua_dos.py stop
    python tools/por_frua_dos.py start --visible
    python tools/por_frua_dos.py keys <KEY ...>      # keys as in section 3
    python tools/por_frua_dos.py screenshot data/work/frua-dos-shots/T14m/<name>.png
