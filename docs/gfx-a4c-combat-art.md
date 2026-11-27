# G-ART A4c: combat art for the converted module's monsters (static)

**Status: STATIC, 2026-11-27. `playable: false`. Nothing was run in DOS, DOSBox-X, Hatari or OpenUA. No window was touched and no install was written.** The DOS step is A4b (below). Labels: **MEAS** = read from a file in this run; **ASSUME** = a stated reading this run does not check; **UNKNOWN** = not established, with the test that would settle it.

## 0. Answer in brief

1. **The slice's first encounter is ORC** (`orc-129`, 4 x ORC, FRUA monster id 3). Its PoR fight (ECL2 block 20, offset 1316 to COMBAT 1390) loads two PoR groups, MON2CHA id 13 x1 and id 4 x3, both named ORC, both with **picture 4 = CPIC2 block 4** (MEAS, `tools/por_monster_area_map.py` run2 `observed_fights`). The second encounter (`kobold-134-7-0`, 12 x KOBOLD, FRUA id 1) uses picture 0 = CPIC2 block 0 (MEAS).
2. **The FRUA record has no per-monster picture field.** The on-disk 450-byte MONST record has no byte that varies with the monster and selects a picture (section 2). The combat key is the monster id itself (ASSUME, from `jt56("CPIC", code, slot)`). So the change for the ORC is a **new file, not a record edit**.
3. **The converter's current layout does not match what FRUA stores.** Stock FRUA `CPIC.TLB` uses flags 0xC5 (raw, keyed with index 255 transparent) and CLUT 144..255. Our default writes 0xC2 (opaque PackBits) at CLUT 32..47. MEAS, section 3.
4. **Added, opt-in, defaults unchanged:** `--keyed` (flags 0xC5, PoR 0 becomes the key 255, PoR 8 becomes 0) and `--clut-base N`. The keyed leaf converts to the **stock HLIB picture header exactly** (MEAS, section 5).
5. **Contact sheet:** `C:\Modding\OpenUA\data\work\gfx-a4c\orc-run1\contact.png` (PoR original | default converted | keyed converted over the EGA 8 battlefield). Numbers: `...\orc-run1\contact.json`.

## 1. Table: monster to PoR picture block (MEAS unless marked)

Area 2 is the only area in the slice. Records are the PoR candidate layout (`tools/por_monster_decode.py`, unverified field names); the names are the FRUA-name join (`por_monster_area_map`).

| FRUA id (slice name) | PoR source record(s) (archive, id, name) | PoR picture (LOAD operand 3) | PoR combat picture file | COMSPR | SPRIT | FRUA field that must reference it |
|---|---|---|---|---|---|---|
| **3 ORC** (orc-129, 4 x) | MON2CHA **4** "ORC" (count 3) and MON2CHA **13** "ORC" (count 1); fight total 4 = observed 4 | **4** (both groups) | **CPIC2 block 4**, 24x24, 306 px of index 0, 88 of index 8 | none (COMSPR holds icons, not monsters; ASSUME) | UNKNOWN (SPRIT2 not checked for this id) | per-id `CPIC1003.ctl` in the design (OpenUA). **No MONST record field**: key = monster id 3 (ASSUME, section 2) |
| 1 KOBOLD (kobold-134-7-0, 12 x, lower bound) | MON2CHA **0** "KOBOLD" (count 15); MON2CHA 11 "KOBOLD LEADER" (count 1) is in the same fight, no FRUA stock name | **0** (KOBOLD); 1 (KOBOLD LEADER) | **CPIC2 block 0** (KOBOLD); CPIC2 block 1 (KOBOLD LEADER) | none (ASSUME) | UNKNOWN | per-id `CPIC1001.ctl` (not converted here; same route as ORC) |
| (not in slice) ORC LEADER | MON2CHA 5, 14, 15 "ORC LEADER" | 5 | CPIC2 block 5 | | | no FRUA stock name (MEAS: unmapped) |
| (not in slice) GOBLIN GUARD / LEADER | MON2CHA 2, 3 | 2, 3 | CPIC2 blocks 2, 3 | | | unmapped |

Other MEAS facts in the same run: the PoR combat picture number equals the **event** picture number in every fight of ECL2/20 that the T9.5 rule scored (event 129 = PIC2 block 4, which is the same number as CPIC2 block 4). Same number, different archive. Whether the event picture and the combat picture are one key is ASSUME, not shown.

**The LOAD operand reading:** the chain is LOAD_MONSTER (id, count, picture). Greybox states the contract as `{monsterId, count, picBlockId}`, with `picBlockId` selecting a block of the same-numbered `CPIC<n>` (`C:\Modding\GoldBox\docs\engine\research\cok-art-identity-crosswalk-2026-10-31.md`, CPIC1/2/3 row: "ECL1#32's MON1CHA#12 -> CPIC1#12 and MON1CHA#59 -> CPIC1#35"). That is a claim about another Gold Box title, so for PoR it is ASSUME; the PoR fight data is consistent with it (picture 4 and 0 are the only numbers the 129 and 134 fights use).

**The SETUP operands:** `SETUP_MONSTER(#4,#1,#4)` at 1316 and `(#0,#1,#0)` at 3023. MEAS (T9.5 note): operand 3 equals operand 1 in 10 of 12 SETUPs in ECL2/20, and the first operand matched the event picture in the scored events. Only the LOAD third operand is the combat picture (Greybox contract). Reading the SETUP first operand as the event picture is ASSUME.

## 2. FRUA record fields (MEAS on the root `DISK2/MONST.GLB`, read only)

`MONST.GLB` is an HLIB DATA bank, 127 monsters. Each item expands (PackBits, `por_frua_event_census.monster_record`) to 450 bytes. The name is the C-string at +96: ORC = id 3, KOBOLD = id 1 (MEAS).

| byte | what it holds (MEAS) | does it select a picture? |
|---|---|---|
| +181 | 0 in 111 records, **255 in 16**. ORC = 255, KOBOLD = 255. The 255 set is the humanoid low tier (KOBOLD, GOBLIN, ORC, HOBGOBLIN, ORC CHIEFTAIN, GNOLL, TROLL, GHOUL, GRIFFON, WYVERN, EFREETI, OWL BEAR, BUGBEAR, ALIAS, DRAGONBAIT) | **No**: two values only, not a block id. A class flag, not a key (ASSUME). In the combat code +181 is written as `rec[181] = code` in `jt592` (an effect-monster spawn, boot.c:35180); the encounter path is not traced |
| +188, +189 | 0 in all 127 records | No (runtime slots, boot.c:35240-35249) |
| +130 | 1 for 76 records (combat size, a runtime value in FRUA; `jt53`) | No |
| +96 | name | No |
| +135, +137, +395 | damage die, THAC0, HP (decompilation.md "MONSTnnn.DAT") | No |

**Conclusion, MEAS:** no byte on disk holds a per-monster picture key. The FRUA picture for a monster is found by its **monster id**, the key the engine passes to `jt56("CPIC", code, slot)` (boot.c:35180, 43634 `m[181]`). So the record needs **no edit**; the file is named for the id.

**UNKNOWN (settle in A4b or a trace):** whether an encounter monster's key is the MONST id (ASSUME), or the on-disk +181 byte. If the encounter path copied the disk byte, the ORC key would be **255**, not 3, and the file would be `CPIC1255.ctl`. One combat with a logged `jt56` key (`FRUA_ARTTRACE`, `docs/gfx-picture-item-layout.md` section 8 item 2) settles it.

## 3. The open items, settled or not

### 3.1 CLUT window (the CPIC palette)

- **MEAS, stock `DISK2/CPIC.TLB`** (HLIB master-leaf, 254 images, read through `art_convert.convert` to GLIB): palette block at ptr[1], `first_col 144`, `ncolors 112` (entries 144..255), `nranges 0`, `cmagic 24`. Pictures use absolute indices only in **144..255** (plus 0 and 255, section 3.3). Share of pixels in 32..47: **0.0**.
- **MEAS, our converter:** pixels are CLUT 32..47 (`gpc.FRUA_BASE`).
- **Verdict: the window is 144..255 for FRUA's own combat art; 32..47 is not what FRUA stores.** This settles the window *as FRUA stores it*. It does **not** settle what colour each PoR EGA index should get: stock entries 144..159 are not EGA (144 = white, 145..150 = greys, 151 = red-ish; `prequant`-style dump, MEAS), so a keyed file at 144 needs its palette entries 144..159 replaced with the EGA RGB to be meaningful (section 6).
- **Palette installation for the per-id leaf: UNKNOWN.** `jt56` never calls `jt993`/`l3eea` (layout note, section 5). The stock palette sits in item 1 of the whole library, which the per-id group does not contain.
- **Conflict found:** `docs/hlib-format.md` section 2 says "cpic/combat-icon leaves ... carry no palette (ncolors==0)". The stock `CPIC.TLB` **does** carry one (ncolors 112). MEAS; the HLIB note should be corrected (not edited here: this run writes new files only).

### 3.2 Opaque or keyed

- **MEAS, stock:** all 254 stock pictures are flags 0xC5 (raw 8bpp, the mode 5 path skips index 255, `docs/gfx-picture-item-layout.md` section 4). 47.8% of stock pixels are 255; every picture contains 255. Converted to HLIB, the stock form is method **0x15** (21).
- **MEAS, ours:** default 0xC2 (opaque PackBits, mode 2), no key.
- **Verdict: FRUA stores its combat pictures keyed (0xC5, 255 transparent).** SETTLED for the FRUA format. The PoR *transparency* is a separate question, in 3.3.

### 3.3 Colour 0 and 8 (the swap)

- **MEAS, PoR corpus** (all 218 CPIC blocks, frame 0, `gfx_cpic_convert.frame0`): index **0 = 63.3%** of pixels (108,649), index **8 = 12.2%** (20,987), no index 255.
- **MEAS, stock:** index **8 is never used** (0 of 231,552 pixels); index **0 = 14.7%**; index **255 = 47.8%**.
- **Share-level match:** PoR 0 is the largest class and stock 255 is the largest class; PoR 8 (12%) and stock 0 (15%) are close. Read as: PoR 0 became the key, PoR 8 became 0. Consistent, **not** proof: the two samples are different art (254 stock images, 218 PoR blocks) and the shares differ by about 15 points on the key.
- **MEAS, screen (from `docs/gfx-cpic-convert.md`, swap test, one picture):** on the PoR battlefield, file 0 pixels show as the grey (EGA 8) battlefield and file 8 pixels show as black. So file 0 looks like background, which fits transparency over a grey battlefield (ASSUME, the Greybox claim "black <-> transparent").
- **Verdict:** keyed mode (PoR 0 -> 255, PoR 8 -> 0, else unchanged) is the mapping the stock corpus and the screen are both consistent with. The **swap** (default, opaque) puts 0 at EGA 8 instead of transparent. Both render the same on a grey battlefield (contact sheet, panel 2 vs 3). Which one FRUA's battlefield shows is UNKNOWN (A4b).

### 3.4 Frame order

- **MEAS:** every PoR CPIC block decodes to **exactly one frame** (218 of 218, `frame0` refuses anything else; the 17-byte header has item_count 1). Every stock CPIC picture is one image (254 of 254 with a single 8-byte header and one payload).
- **Verdict: SETTLED. CPIC has no frames after 0**, so frame 0 is the whole picture. "Frame 0 only" loses nothing for CPIC. (PIC and SPRIT are a separate question and not settled here.)

### 3.5 What FRUA expects for combat pictures

| item | FRUA stock (MEAS) | converter default | keyed mode |
|---|---|---|---|
| leaf layout | per-id group: item 0 = bank-0 picture, item 1 = bank-1 picture (`docs/gfx-picture-item-layout.md` section 5, boot.c:35231-35236) | `[pic, pic]` | `[pic, pic]` |
| size | 24x24 (158), 24x48 (40), 48x24 (30), 48x48 (26) | same class: PoR 146 / 36 / 32 / 4 | same |
| picture header | h, 0, 0, w/8, **0xC5** | 0xC2 | 0xC5 |
| pixels | absolute CLUT 144..255, key 255 | 32..47 | key 255, then CLUT base + index |
| palette item | whole library item 1 (112 entries at 144); none in a per-id leaf | none | none |
| transparency | 255 skipped | none | 255 skipped |

Items per leaf: the bank-1 picture (`a+128`) is the same picture as bank 0 in our file (the pairing is UNKNOWN; layout note section 6 item 5). The stock base library gives id 1 -> ptr# 2 and id 129 -> ptr# 3, so the DOS directory pairs a with a+128 (MEAS, `CPIC.TLB` id table).

## 4. The converted encounter (MEAS)

- **Source:** `G:\Games\Pool of Radiance\POOLRAD\CPIC2.DAX`, block 4 (TOC index 8), 24x24, frame 0.
- **Per-id file, default:** `C:\Modding\OpenUA\data\work\gfx-a4c\orc-run1\orc\cpic1003.ctl` (opaque, swap on, CLUT 32..47, 2 items, round trip OK).
- **Per-id file, keyed:** `C:\Modding\OpenUA\data\work\gfx-a4c\orc-run1\keyed\cpic1003.ctl` (flags 0xC5, CLUT 32..47, round trip OK).
- **Contact sheet:** `C:\Modding\OpenUA\data\work\gfx-a4c\orc-run1\contact.png`. Panels, EGA palette (`ppd.EGA_STANDARD_PALETTE`, the IBM default, HYPOTHESIS for PoR): 1 PoR raw EGA (0 = black); 2 default converted (opaque, 0 and 8 swapped); 3 keyed converted over EGA 8. Panels 2 and 3 look the same on the grey background, which is the intended equivalence.
- **Counts:** PoR 0 = 306, PoR 8 = 88, other 182 (the same 306 and 88 as the swap test). Keyed: 306 transparent, 88 at index 0, 182 unchanged.
- **Read-back:** both leaves are decoded from the written files and compared with the source mapping (`round_trip` in `contact.json`: both true).

The sheet is for an eye check; no pixel verdict on the colours is claimed (EGA palette is a hypothesis, and the colour in FRUA is unknown).

## 5. Stock format compatibility (MEAS)

Our keyed leaf, converted to HLIB by `art_convert.convert(..., to=HLIB)`, gives a picture header **(24, 0, 0, w4 6, method 0x15)** with a 576-byte payload. The stock picture for id 3 (ptr# 6 of `DISK2/CPIC.TLB`) has the same header and payload size. The default 0xC2 converts to method **0x12** with a **516-byte** payload (MEAS, same check), which is not the stock form. So the keyed form is the one FRUA's picture headers match (pixel-level equality is not shown; that is the A4b step).

## 6. What a DOS test needs (A4b; not run here)

FRUA's DOS binary reads the **whole HLIB `DISK2/CPIC.TLB`** (no per-id path), and the file has the ORC pictures at **ptr# 6 (id 3, bank 0) and ptr# 7 (id 131, bank 1)** (MEAS, id table). Both stock entries are 584 bytes, the same size as the converted keyed picture, so the splice keeps every other pointer valid.

**The files and where they go:**

1. **Root placement (work copy only):** `C:\Modding\OpenUA\data\work\frua-dos\game\DISK2\CPIC.TLB`. Replace ptr# 6 and ptr# 7 with the keyed picture (`--clut-base 144`, the stock window) and replace palette entries 144..159 (palette item 1) with the EGA RGB, so that index 144 is black and 255 keeps its magenta key. **Not built in this run.** Requires the install never be written: copy first.
2. **Design placement:** `PORSLICE.DSN\CPIC.TLB` (same file). **UNKNOWN whether DOS FRUA probes the design folder for a `.TLB`.** Every DOS test so far replaced root files (`docs/gfx-a2-dos-check.md`); A4b is the test that settles it.

**Monster record field:** none. Key = monster id 3 (ORC). No edit to MONST.GLB or MONST003.DAT.

**The per-id `CPIC1003.ctl` is for OpenUA** (`ua_open_art` / `l33ac`, design-first, ADR-0011). DOS FRUA does not read it. The DOS file is the HLIB `CPIC.TLB` above.

**Next DOS step (A4b, one run):** enter the orc-129 fight at FRUA cell (1,13) with the ORC converted at ptr 6/7. Compare the battlefield sprite with `data/work/por-text/ev-t228p/shots/abnormal-01-after-e3.png` (ORC, sprite at 56,56). If the grey battlefield is drawn behind the ORC, the keyed-as-transparent reading holds. If the ORC is missing or wrong, the key is UNKNOWN again, and the trace in section 2 decides whether the key is 3.

## 7. Settled and unsettled (summary)

| item | status | evidence |
|---|---|---|
| ORC = CPIC2 block 4 | MEAS (picture operand), ASSUME (CPIC archive = number of the operand) | area map `observed_fights`, Greybox contract |
| KOBOLD = CPIC2 block 0 | MEAS (same) | same |
| FRUA record carries no picture byte | MEAS (+181 only 0/255, +188/+189 zero) | section 2 |
| combat key = monster id | ASSUME (encounter path not traced) | `jt592`, `jt56`; UNKNOWN for encounters |
| FRUA stores combat art keyed (0xC5), 255 key | SETTLED (stock, 254 of 254) | section 3.2 |
| FRUA combat CLUT window = 144..255 | MEAS (stock palette item) | section 3.1 |
| colour of PoR index i in the 144 window | UNKNOWN | stock 144..159 are not EGA |
| palette installed for a per-id combat leaf | UNKNOWN | `jt56` has no palette path |
| PoR 0 = transparent, 8 -> black | ASSUME; consistent with stock shares and the screen | sections 3.3 |
| frame order (CPIC) | SETTLED: one frame only | section 3.4 |
| bank 1 = a+128 picture | UNKNOWN | layout note section 6 item 5 |
| HLIB CPIC has no palette (doc claim) | **contradicted** by stock (ncolors 112) | section 3.1 |

## 8. Files

- `tools/gfx_cpic_convert.py` (edited, untracked): `--keyed`, `--clut-base`; `keyed_index`, `keyed_frame`, `keyed_picture_item`, `keyed_leaf`, `decode_keyed`, `verify_keyed`, `convert_block_keyed`. Defaults unchanged (45 existing tests pass).
- `tools/gfx_a4c_contact.py` (new): one block, original vs converted, PNG and JSON.
- `tests/test_gfx_a4c_keyed.py` (new): 17 tests, all pass with both installs set (real-install and stock checks included).
- `docs/gfx-a4c-combat-art.md` (this note).
- `data/work/gfx-a4c/orc-run1/` (git-ignored): `contact.png`, `contact.json`, `orc/cpic1003.ctl`, `keyed/cpic1003.ctl`.

Commands (both installs set):

    python tools/gfx_a4c_contact.py --install "G:/Games/Pool of Radiance/POOLRAD" --file CPIC2 --block 4 --id 3 --out data/work/gfx-a4c/orc-run1
    python tools/gfx_cpic_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" --file CPIC2 --block 4 --id 3 --keyed --clut-base 144 --out data/work/gfx-a4c/keyed-144
    # without --id the name is cpic1004.ctl (the block id), not the monster id

    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" python -m pytest tests/test_gfx_a4c_keyed.py -q --no-header -p no:cacheprovider
    # 17 passed

## 9. Not done

- No DOS, DOSBox-X or Hatari run. No window was touched.
- The DOS `CPIC.TLB` splice (section 6) is described, not built.
- KOBOLD (block 0) and the ORC LEADER pictures are not converted or drawn.
- COMSPR and SPRIT are not converted; their monster use is not established.
- PoR stats (THAC0, HP, AC, damage) are not compared with the FRUA records; the PoR record layout is a candidate.
- The EGA palette is a hypothesis; no colour verdict is claimed.
