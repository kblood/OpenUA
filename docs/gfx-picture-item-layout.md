# Picture item layout the engine expects (PIC and CPIC)

**Status: static source reading, 2026-11-24. Nothing built, run or converted. `playable: false`.**

Question: which item index in a per-id picture leaf holds what (palette or picture), how the
palette item is found and installed, what the flags byte selects, and whether the two converters
(`tools/gfx_pic_convert.py`, `tools/gfx_cpic_convert.py`) match it. The converters were not edited.

Method: `src/engine/boot.c` read at the lines cited, plus `tools/artview.py` (`piece_pixels`,
`clut_of`) and `tools/prequant.py` (`parse_glib`, `walk_palettes`, `pal_window`) run against the
DOS-derived samples under `data/work/por-openua-areatest-20261117a/` and our outputs under
`data/work/gfx-pic-convert/pic1-b4/` and `data/work/gfx-cpic-convert/all/CPIC1/`. The engine's
STRS pool is not in the checkout, so string-keyed branches are marked where they depend on it.

## 1. Container (both families)

GLIB, big-endian. Header 16 bytes: `+0 'GLIB'`, `+4 u32 total size`, `+8 u16 item count`,
`+10 u8 0`, `+11 u8 index-type` (LBIndxType), `+12 'TILE'` (the 4-byte tag). Item offset table at
`+16`, `count+1` big-endian u32 entries; item `i` spans `[off[i], off[i+1])`.

- Engine: `l37aa` item lookup, boot.c:8859-8880; `jt1015` item size, boot.c:81597-81617;
  `jt1011` on-disk item size, boot.c:71784.
- Item 8-byte header (read by `l2856`, boot.c:8913-8925 and `l309c`, boot.c:7207-7263):
  `+0 u16 h`, `+2 i16 ybear`, `+4 i16 xbear` (for pictures), `+6 u8 w8` (width/8), `+7 u8 flags`.
  Palette blocks reuse the same 8 bytes with a different meaning (section 3).
- Our writer, `tools/gfx_pic_convert.py:127-143` (`glib_leaf`), writes exactly this: `+10,+11 = 00 00`,
  `+12 = TILE`, count 2. The DOS PICA leaves (`PICA.ctl` items 1-3, each a count-2 GLIB, `+10,+11 = 00 00`,
  `+12 = TILE`) match.

## 2. The per-id picture file (PIC)

`l541a("PIC", id)` builds the name `PIC<letter>1` (letter by id band A<76, B<138, C<164, D<193,
E<227, F otherwise; boot.c:96607-96615), then `l33ac(name, id, 0, 0, ...)` (boot.c:96619).

`l33ac` (boot.c:86102) resolves the per-id override first. The name is
`<design>:<base><digit><id:%03d>.ctl` (`jt394` at boot.c:86175-86177, `jt398` open at 86213),
read to EOF with `jt460` (86220). If that misses, the 8.3 spelling is tried (86239-86262). The
base library (`PICA.ctl`) is the fallback through `jt987` with the `jt104` callback (86291).

So the **per-id override file is the whole group**: a flat GLIB leaf whose items are read by
index. That is exactly what `gfx_pic_convert` writes. The DOS `PICA.ctl` base library stores the same
leaf as a nested item (count 2), so the converter writes the sub-GLIB as its own file, which is the
form the override path reads. Consistent with docs/gfx-pic-convert.md.

Item roles, from code and confirmed by the DOS sample:

| item | role | evidence |
|---|---|---|
| 0 | type-8 palette block | `jt993` reads it when the palette index is 0 (section 3) |
| 1 | picture, frame 0 | `l534a(3,3,1,0)` (boot.c:96769, 96780, call sites in the PIC layer) with `d=0`: draws only `l3880(a,b,d+1)` = item 1 (boot.c:96404-96420) |

There is no frame 1 for PIC; `d = 0` is passed by the event-picture callers. The sample agrees:
PICA item 1 reads back as 88x88 = 7744 pixels (artview `piece_pixels`), palette 32..255.

## 3. Palette item: detection and installation

**Detection, the item (jt993).** `jt993(handle, idx)` (boot.c:81981) fetches item `idx` with
`l2856`, then tests:

- boot.c:81997 `if ((hdr[7] & 15) != 8)` — the **low nibble of byte 7 is the type**. Not 8 means
  "Invalid TNPalette", no install.
- boot.c:82001 `if (hdr[1] & 1)` — explicit window: `start = i16 hdr[2..3]`,
  `count = i16 hdr[4..5]` (82002-82003). Else start 0, count 16 or 256 by `jt1200()`
  (82005-82011).
- `hdr[6]` = ncopy only when `hdr[1] & 2` (82016-82017). RGB payload starts at `+8`, 3 bytes per entry.
- boot.c:82039 `if (start < 145) g_clut_clobbered = 1;` — a window below 145 forces the dungeon wall
  bands to be reinstalled.

**Which item index (l3eea).** `l3eea(handle)` (boot.c:96365) computes `idx = (jt1017(lib) != 0)`
(boot.c:96379). `jt1017` returns **`hdr[11]`** (boot.c:82168-82179). So the palette item is **0 when
`hdr[11] == 0` and 1 when `hdr[11] != 0`**. This is the code's rule; it is an inference that the
byte is an "index-type" selector, not a documented field.

Samples agree with that rule:
- Our PIC and CPIC leaves: `hdr[11] = 0` -> palette at item 0 (matches the converter).
- DOS `PICA` per-id leaves: `hdr[11] = 0` -> palette at item 0 (sub 0 is type 8, 680 bytes,
  window 32..255).
- DOS `CPIC.ctl` root: `hdr[11] = 1` -> palette at item 1 (type 8, window 144..255, flags 0xC8).

**Where it is installed (CLUT window).**
- `l3eea` only commits when `!(jt1163() == 0 && jt1200() != 0)` (boot.c:96375-96376). `jt1163()` is a
  port stub that returns 0 (boot.c:6146-6151), so the commit runs only when `jt1200() == 3`
  (`jt1200` at boot.c:9727-9733: 3 when `g_a5_2347 == 0`). Source reading; the live value is not run.
- The PIC branch of `l541a` (boot.c:96621-96622) calls `l3f3c(32, 255)` (or `l3eea` + `jt1066` if the
  string test at 96621 is false; see section 6). `l3f3c` (boot.c:96447-96457) reserves 32..255 with
  zero bytes via `jt1069`, and only when `jt1163() != 0 || jt1200() == 0`.
- The RGB for a PIC picture is therefore installed at **draw time**: `l534a` calls `l3eea(g_a5_24320)`
  on every redraw (boot.c:96424). `g_a5_24320` is the group handle inside the -24322 slot
  (`l541a` writes `b+2`, boot.c:96619).

Consequence for PIC: the converter's window 32..47 (`count 16`, `gfx_pic_convert.py:103-108`) is
honoured; colours 48..255 stay as `l3f3c` zeroed them, which no picture uses. The DOS window
(32..255) is wider but the engine does not require it.

## 4. Flags byte (`+7`): what each value selects

The low nibble picks the decoder; bit 0x40 picks colour over 1bpp mono; bit 0x80 is used only by mode 3.

Quotes, `src/engine/boot.c`, in `l2d4e` (6730) unless stated:

- 6738 `short mode = (short)(flags & 15);` — the **low nibble is the mode**.
- 6743 `if (src == NULL || height <= 0 || bpp_w <= 0) return;` — **zero width draws nothing**.
- 6858-6859 `if (mode == 2) { if (!(flags & 0x40)) { ... 1bpp PackBits ...` — mode 2 with bit 0x40 is
  the colour arm below it (PackBits per row, opaque, no 255 key; note at 6975).
- 6993 `if (mode == 1 && !(flags & 0x40))` — mono two-plane; 7058 `if (mode == 1)` — colour two-plane.
- 7085 `} else if (flags & 0x40) {` — **every other mode with bit 0x40 is raw 8bpp, stride pix_w,
  255 transparent** (`if (v == 255) continue;`, 7097). This is the arm that mode 5 and mode 8 both fall into.
- 6782 `np = ((flags & 0x80) != 0) ? 1 : jt1198();` — bit 0x80 is read only in the mode 3 arm.
- `l309c` (7207): 7226 `mode = (short)metric[7];`, 7227 `if ((mode & 15) == 9)` — composite; 7263
  `bpp_w = metric[6]`. The full byte goes to `l2d4e`.
- `jt993` (81997) reads only the low nibble for the palette test; no palette code reads bit 0x40.

Per value:

| flags | low nibble | bit 0x40 | path in engine | what it is |
|---|---|---|---|---|
| 0xC2 | 2 | set | `mode==2` colour arm, 6858/6859 -> PackBits rows, opaque (6975) | picture, PackBits. Our PIC and CPIC pictures; DOS PIC pictures |
| 0xC5 | 5 | set | no mode-5 arm; falls to 7085 raw 8bpp, 255 transparent (7097) | picture, raw 8bpp, keyed. DOS CPIC root items 2+ (24x24, 584-byte items) |
| 0xC8 | 8 | set | `jt993` treats it as the palette (81997). If drawn, falls to 7085 with pix_w = 0 -> nothing (6743) | palette block, `h=1`, `w8=0` |

Note that the high nibble (0xC) is never tested as a value. Only bit 0x40 of it is tested, and only
on the picture path.

## 5. CPIC (combat overlay)

`jt56("CPIC", a, b)` (boot.c:35206-35240):
- `a` = monster code (the directory key), `b` = `rec[189]` (overlay slot). Callers: `jt592`
  (boot.c:35181, `jt56("CPIC", code, rec[189])`) and others at 43634, 51303, 51440, 83073.
- Binds `CPIC1` via `l33ac(buf, a, 3, sub=15)` (35230). `sub = 0` only for `CH` names, so for
  CPIC `sub = 15`. `l33ac` then sets mode 2 (86282-86285: `modeB==3` gives 1, and `subB==15` gives 2).
- **The conflict in docs/gfx-cpic-convert.md is real:**
  `l3b1e(handle, 0, 0, grp, b)` (35231) copies **raw item 0 into slot b**, and
  `l3b1e(handle, 1, 0, grp, b+38)` (35233-35236) copies **raw item 1 into slot b+38**. With `c == 0`,
  the source index is the literal `b` (`l3b1e`, boot.c:54962-54966: `src_item = b`).

Combat draws from those slots:
- `jt57` (boot.c:9847): `idx = rec_hi * 38 + rec_lo`, and the blit is `jt1001(..., idx)` (9967).
  The monster's `rec_lo` is `rec[189]` (38975-38980), and `rec_hi` is the bank bit `f15`.
- Bank 0 (slot b, raw item 0) is drawn when `f15 == 0` (callers at 56911 and 59629).
  Bank 1 (slot b+38, raw item 1) is drawn when `f15 == 1` (callers at 48679, 61123, 61183, 61217).
- `jt53(rec[189], 0)` sizes the monster from **bank 0**: `l3c24(-27866, idx=b)` (76378) reads the
  item's metric through `jt1005`. So `rec[130]` comes from item 0's header. Source reading; not run.

**(4) Would an item-0 palette in a CPIC leaf be drawn as a picture?** Yes, it is handed to the
picture blitter and it draws nothing. `l309c` reads its 8 bytes as a header: `h = 1`, `w8 = metric[6] = 0`,
`flags = 0xC8`. `l2d4e` returns at 6743 (`bpp_w <= 0`). `artview.piece_pixels` also returns no pixels
(0 for our CPIC item 0). So the outcome is **bank 0 is empty**, not garbage on screen. The monster
then appears only on bank 1 (`f15 == 1`), and `rec[130]` is derived from an empty bank.

**Base-library CPIC path (no per-id override).** The binder falls back to `CPIC.ctl`:
- `jt104` (boot.c:85741): `idx = jt1013(refnum, kindB)` (85750), then `jt1013(refnum, kindB + 100*digit)` (85753).
  `jt1013` (71820) scans item 0, the **directory** of `(id u16, index u16)` pairs.
- Mode 2 (CPIC): item for `a` goes to group item 0; then `jt1013(refnum, a + 128)` goes to group
  item 1 (`jt1021` at 85801 and 85807, `jt1023`, `jt1013` at 85810).
- So in the base library, **group items 0 and 1 are both pictures**, `a` and `a+128`. A per-id
  override has to match that: item 0 = bank 0 picture, item 1 = bank 1 picture. A palette item at
  item 0 breaks the contract.

DOS `CPIC.ctl` (root, 256 items, `hdr[11] = 1`):
- Item 0: directory, 254 pairs. Id 1 -> item 2, id 129 -> item 3, id 2 -> item 4, id 130 -> item 5.
  So id `a` -> item `2a` and id `a+128` -> item `2a+1`.
- Item 1: type-8 palette, window **144..255** (count 112), flags 0xC8. Palette at item 1 because `hdr[11] = 1`.
- Items 2+: 24x24, `w8 = 3`, **flags 0xC5**, 584 bytes (8 + 576 raw). Artview: 159 of 576 pixels are not 255,
  so 417 are transparent-keyed. DOS evidence only; not PoR evidence.

**Palette for the combat CPIC.** `jt56` never calls `l3eea`/`jt993`. Nothing in the CPIC path commits
a palette, so the 0xC8 item in a per-id CPIC leaf is never installed, and the DOS root palette at
144..255 is not installed by `jt56` either. The combat CLUT source is **not settled from source**.

## 6. What the code does not settle

1. **The PIC string test.** `l541a` branches on `jt396(type, ua_strs_at(0x744))` (boot.c:96621) to
   choose `l3f3c` (palette reserve) over `l3eea` + `jt1066` (commit). The string at STRS offset 0x744 is
   not in the checkout (no `UnlimitedAdventures.rfork`). The comments at 96618-96620 say "PIC", so the
   reserve-only branch is probably the PIC path. If so, the RGB for PIC comes from `l534a -> l3eea` at
   draw time only, as section 3 says.
2. **Which `jt1200()` mode is live.** `l3eea` commits only at `jt1200() == 3`. `l3f3c` reserves only at
   `jt1200() == 0`. `jt1163` is a stub returning 0. Whether the live play path is mode 3 is a runtime fact.
3. **Whether a PoR per-id CPIC leaf needs a palette at all.** The base-library contract says no. The
   combat CLUT source is unknown (section 5).
4. **CPIC transparency.** The swap test (docs/gfx-cpic-convert.md) found the file's 0-pixels appear as
   screen colour 8 inside the 24x24 box, which is consistent with an opaque rectangle. It is also
   consistent with keyed pixels. The DOS sample is keyed (0xC5, 255). Not settled; do not change 0xC2
   without evidence.
5. **The bank-1 pairing.** Whether PoR's `a` and `a+128` are different art is not known. The base library
   has two pictures per monster; the converter has one block per picture.

## 7. Table: fact | evidence | PIC converter | CPIC converter | fix needed

Converter references: `gfx_pic_convert.py` `picture_glib` 148-151, `palette_item` 103-108,
`picture_item` 110-125, `PALETTE_FLAGS`/`PICTURE_FLAGS` 68-69. `gfx_cpic_convert.py` `convert_frame` 138-141
calls `gpc.picture_glib`.

| # | format fact | evidence (file:line or dump) | PIC converter correct? | CPIC converter correct? | fix needed |
|---|---|---|---|---|---|
| 1 | Per-id override is the whole flat GLIB leaf (count 2) | boot.c:86206-86225 (`jt460` read-to-EOF); DOS PICA.ctl items 1-3 are count-2 sub-GLIBs | Yes | Structure yes, contents wrong (row 6) | none for PIC |
| 2 | Picture is item 1 of a PIC leaf; `d=0` draws only item 1 | boot.c:96404-96420 (`l534a`), 96769 (`l534a(3,3,1,0)`); PICA item 1 -> 88x88 | Yes | n/a | none |
| 3 | Palette is item 0 for `hdr[11]==0` | boot.c:96379 (`idx = jt1017 != 0`), 82168-82179 (`jt1017` returns `hdr[11]`); DOS PICA `hdr[11]=0`; our output `hdr[11]=0` | Yes | Yes (leaf), but see 6 | none |
| 4 | DOS root CPIC.ctl palette at item 1 (`hdr[11]=1`) | dump: CPIC.ctl item 1 type-8, 144..255, 0xC8; `hdr[11]=1` | n/a | Not used by per-id path | none (informs the base-library contract) |
| 5 | Palette detected by low nibble 8 of byte 7, window from `hdr[1]&1` at `+2`/`+4` | boot.c:81997, 82001-82003; `prequant.pal_window` | Yes (`hdr[1]=1`, `start 32`, `count 16`, byte7 0xC8) | Palette written but never committed | none for PIC; CPIC: see 6 |
| 6 | CPIC leaf item 0 = bank 0 picture; item 1 = bank 1 picture | boot.c:35231-35236 (`l3b1e` raw items 0/1 to slots b and b+38), 54962-54966 (`c==0` -> `src=b`), 9847/9967 (`jt57` draws slot `f15*38+b`), base path 85801-85810 | n/a | **No**: item 0 is a palette (zero-width, invisible). Bank 0 empty | Drop the palette item. Write `glib_leaf([picture, picture])` (same art in both banks until the a/a+128 pairing is known) |
| 7 | Palette item in a combat leaf draws nothing | l309c 7226/7263 (`metric` from item 0), l2d4e 6743 (`bpp_w<=0` returns); artview `piece_pixels(item0)` = 0 | n/a | Harmless, but bank 0 is lost | covered by 6 |
| 8 | jt53 sizes the monster from bank 0 | boot.c:76399 (`jt53`), 76378 (`l3c24` -> `jt1005` on `-27866` item b), 35182 (`rec[130]` from `jt53`) | n/a | Item 0 header feeds `rec[130]` | covered by 6 (bank 0 must be a picture) |
| 9 | Flags 0xC2 = mode 2 PackBits, colour, opaque | boot.c:6858-6859, 6975 (no 255 key); DOS PICA sub1 `0xC2`, w8=11 | **Yes** (PackBits per row, `w8`, `h`) | Matches the DOS PIC family; CPIC pictures are opaque (no 255) | none for PIC. CPIC: see 10 |
| 10 | Flags 0xC5 = mode 5 raw 8bpp, stride `w8*8`, 255 transparent | boot.c:7085-7097 (no mode-5 arm; `flags&0x40` raw path; `v==255` skip); DOS CPIC root items 2+ `0xC5`, 417/576 px keyed | n/a | **Open**: our 0xC2 box is opaque; DOS uses keyed raw. PoR transparency unsettled (section 6.4) | Decide with the swap test. If keyed, emit `0xC5` raw rows with 255 for transparent pixels (not PackBits) |
| 11 | Flags 0xC8 = palette block; the high nibble is never read as a value | boot.c:81997 (`&15 == 8`); 6738 (`flags & 15`); 0x40 only consulted on draw paths | Yes (writes 0xC8 for the palette) | Palette block present but never committed or drawn | CPIC: drop the palette item (row 6) |
| 12 | Palette window: explicit window applies, count is from the block | boot.c:82001-82011; DOS CPIC 144..255 (`jt993` honours it) | Yes (32..47). A 16-entry window is legal | Window 32..47 is not a CPIC requirement (no commit path) | CPIC: no palette item, so no window needed |
| 13 | Palette installed at draw time for PIC (`l534a -> l3eea`), reserve by `l3f3c` | boot.c:96424, 96375-96383, 96621-96622, 96455 | Yes (per design, subject to the `jt1200()` gates) | n/a | none in the converter. Runtime test: section 8 |
| 14 | Naming: `<base><digit><id:%03d>.ctl`, lowercase in the converter | boot.c:86175-86177, 86213; `art_convert.mac_name` | Yes (`pica1004.ctl` = `PICA`+`1`+`004`) | Yes (`cpic1004.ctl`) | none |
| 15 | `hdr[11] = 0` on our leaves; the CPIC base path ignores it | `gfx_pic_convert.py` `glib_leaf` 127-143 (`b"\x00\x00"`); boot.c:82168-82179 | Yes | Harmless (the CPIC path never reads it) | none |

## 8. Smallest runtime tests (not run here)

1. **PIC palette path.** Build with `-DFRUA_PALTRACE` (boot.c already logs "PAL: l3f3c reserve-range"
   and "PAL: l3eea/jt124 commit"). Boot to one event picture whose design file is `pica1004.ctl`.
   Then check which of the two lines appears, and whether the picture's colours are right. That
   settles 0x744 and the `jt1200()` gate.
2. **CPIC bank 0.** Put one converted `cpic1004.ctl` in a design folder for a monster with code 4. In
   one combat with that monster on screen, check the sprite. The current layout should show the
   monster only on bank 1 (`f15 == 1`). The `FRUA_ARTTRACE` line "DESIGN OVERRIDE loaded" confirms
   the override was used. Swap the layout to `[picture, picture]` and confirm the sprite draws on
   both banks.
3. **CPIC transparency.** Render one combat frame with the 24x24 piece as `0xC2` (opaque) and as
   `0xC5` (keyed). Compare against `data/work/gfx-cpic-convert/swap-test-3/match-crop.png`.
4. **Combat CLUT.** Log which `jt993`/`l3eea` call (if any) runs during a combat round. This decides
   where the combat palette comes from.

## 9. Files

- Read only: `src/engine/boot.c`, `tools/gfx_pic_convert.py`, `tools/gfx_cpic_convert.py`, `tools/artview.py`,
  `tools/prequant.py`, `tools/wall_extract.py` (not needed: `artview` covered the same readers), the four
  docs named in the task, and the DOS samples and our outputs listed in section 0.
- Written: `docs/gfx-picture-item-layout.md` (this file). No converter, test, or engine file was edited.
