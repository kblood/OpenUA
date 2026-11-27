# PoR graphics extraction inventory (task G1)

**Status: READ-ONLY INVENTORY, 2026-11-24. Records no decoded result. `playable: false`.**

Scope: for each PoR graphics class in `docs/gfx-port-plan.md`, what exists in the Greybox loaders
(`C:\Modding\GoldBox`), what each decoder is validated on, and the matching OpenUA tool and its
stated status. Nothing was run; every claim below is a file read or a grep hit. Paths are
relative to the repo named in the heading of each subsection. "not found" means the search turned
up nothing for PoR. Line numbers are from the files as they stand on disk.

Abbreviations: **GB** = `C:\Modding\GoldBox`, **OU** = `C:\Modding\OpenUA`.
Greybox loaders live under `GB/packages/engine/src/loaders/`; tests under `GB/packages/engine/test/`.

## 0. Which PoR evidence exists at all

- **PoR DOS is a known Greybox target, GOG POOLRAD only.** `GB/packages/engine/src/detect/profiles.ts:236-244`
  (title `Pool of Radiance`, DOS variant, signature `POOL.CFG`, `graphicSet: 'dos-ega'`).
  `GB/docs/goldbox-versions-holdings.md:10-18` records that the DOS copies are installed via GOG Galaxy.
- **PoR DOS files used by Greybox tests and apps:** `GB/packages/engine/test/gen1Font.test.ts:278-307`
  (`PoolOfRadiance/8X8D1`..`8X8D8` under `.../Pool of Radiance/POOLRAD/`),
  `GB/packages/engine/test/dungeon.test.ts:213-240`, `GB/packages/engine/test/item.test.ts:88`,
  `GB/packages/engine/test/monster.test.ts:492`, `GB/packages/engine/test/gen1AreaIndex.test.ts:68`,
  `GB/apps/web/src/ui/gameData.ts:1111-1117` (ECL1, GEO1, WALLDEF1, 8X8D1, MON1CHA, ITEM1).
- **PoR Amiga (WHDLoad, 1989) is decoded by Greybox,** `GB/packages/engine/src/loaders/poolAmiga.ts`
  (container, LZSS, 4 planes, five fixed palettes). Validated on the 23 real files by a checked-in
  golden hash fixture, `GB/packages/engine/test/poolAmiga.test.ts:2, 33`. It is a different codec from DOS.
- **No Greybox test decodes PoR DOS pixels.** The PoR DOS checks are structural (counts, sizes, a
  font glyph sheet) or they are "does it load". See the per-class rows.

## 1. Inventory table

Columns: class | Greybox file:function | validated on | OpenUA tool + status | gap.

| class | Greybox file:function | validated on | OpenUA tool + status | gap |
|---|---|---|---|---|
| **8X8D** (8x8 tile banks) | `GB/packages/engine/src/loaders/tiles8x8.ts:171` `decode8x8dBlock`; sniff `:76`; constants `:62-73` (17-byte header, 32-byte 4bpp tiles, transparent index 13 at `:73`). Dispatch by stem prefix: `GB/packages/engine/src/loaders/dax.ts:797-811` `kindFromName` (`8X8D` to `tile8x8`). Font block 201: `GB/packages/engine/src/loaders/cokFont.ts:1-28`, reached via `dax.ts:758-765`. | Tiles: CoK `8X8D1.DAX` blocks 11, 202, 203 (`GB/packages/engine/test/tiles8x8.test.ts:6-7`). Font block 201: sweep over every `8X8D*` file including PoR `8X8D1` (1416 bytes = 177 glyphs), `GB/packages/engine/test/gen1Font.test.ts:278-307, 352-358`, `GB/packages/engine/src/loaders/dax.ts:93-98`. Tile pixels for PoR: **not found.** | `OU/tools/por_8x8d.py:148` `check_block`. STATUS `format-check-and-decode-candidate` (`:64-66`), header states "format check and per-tile palette-index decode. `playable: false`" (`:356`). Retail check: 44 of 45 TOC blocks ok, 3016 tiles (`OU/docs/por-8x8d-blocks.md:99-110`). Matrix: `framing-only` (`OU/docs/por-coverage-matrix.md`, 8X8D1..8 rows). Tests: `OU/tests/test_por_8x8d.py`. | No pixel check against anything. Block 201 (PoR font, 1416 bytes) is rejected as `length-mismatch` (`OU/docs/por-8x8d-blocks.md:115-118`). No tile bound to a slot (`por_8x8d.py:356-360`). |
| **WALLDEF** (wall tile-id tables) | `GB/packages/engine/src/loaders/walldef.ts:63` `decodeWalldefBlock`; `:102` `sniffWalldef`; constants `:21-27` (780-byte record, 5 slices x 156 columns, tile base `0x2D` at `:27`). | CoK WALLDEF1 block 23 golden (`GB/packages/engine/test/walldef.test.ts:2-3`). PoR: `GB/packages/engine/test/dungeon.test.ts:218-240`, PoR ECL1#18 loads with `setBlockIds [1,3,5]`, non-null walldef sets, and 8X8D set counts `> 0`. Counts only, no tile-id values checked. | `OU/tools/por_walls.py` (`:1-10`) **CENSUS-ONLY**, "does NOT bind any PoR wall slot." `OU/tools/por_wall_binding.py:170` `read_walldef_blocks`. `OU/tools/por_pic_decode.py` layout `walldef-780` (size rule only, decode `None`; candidate table `:314-381`). Matrix: WALLDEF1 `framing-only`, milestone M2 (`OU/docs/por-coverage-matrix.md`). | No PoR decode of the 780-byte records to tile ids. Wall binding is named as the M2 blocker (`OU/docs/por-coverage-matrix.md`, line 29). |
| **PIC** (event/encounter pictures) | Gateway 5-plane: `GB/packages/engine/src/loaders/daxVgaPicture.ts:464` `parseGatewayPicPlanar5`. CoK/DoK EGA animated: `GB/packages/engine/src/loaders/dax.ts:341` `parseAnimatedPicture` (PIC/BODY XOR delta, `:337-338`; `isPic` `:547`). Treasures/Pools/BR DRAW18: `GB/packages/engine/src/loaders/daxVgaCompressedPicture.ts:120` `parseVgaCompressedPicture`. | Gateway PIC2 block 5 golden (`GB/packages/engine/test/dax-gateway-pic-planar5.test.ts:1-8`). Treasures/Pools in `GB/packages/engine/test/dax-vga-compressed-picture.test.ts:30` (PIC1 of **Pools of Darkness**, not PoR). PoR PIC: **not found.** | `OU/tools/por_pic_decode.py` STATUS `HYPOTHESIS DECODER (images)` (`:2`, `:57`), `playable: false`. Candidates `:314-381`: `frame17-single`, `frame17-tileset`, `anim-plain`, `anim-xor`, `walldef-780`, `gateway-vga-planar5` (size-only). Tests: `OU/tests/test_por_pic_decode.py` (synthetic, plus `REAL_INSTALL = G:/Games/Pool of Radiance/POOLRAD` at `:22`). Matrix: PIC1..7 `framing-only`, M6. | Codec for PoR PIC is unknown. No PoR block has been decoded and compared to anything. The anim candidates cite CoK / Gateway byte figures from GB docs (`por_pic_decode.py` candidate `source` strings, `:314-381`). |
| **CPIC** (compressed/combat pictures, icon source in app) | Name dispatch only: `GB/packages/engine/src/loaders/dax.ts:797-811` (`cpic`). Decode path: shape-based, `dax.ts:532` `decodeDax`. Late-Gen1 `CPIC` sized frames are described in `GB/packages/engine/src/loaders/daxVgaChunkyItems.ts:1-21` (Pools of Darkness capture, not PoR). | Pools of Darkness capture for `CPIC` framing (`daxVgaChunkyItems.ts:16-18`). PoR CPIC: **not found.** `GB/apps/web/src/ui/combat.ts:287` names PoR `CPIC1.DAX` as `iconPath` with no decode test behind it. | `OU/tools/por_dax_catalog.py:91` (class regex only, `CATALOGUE-ONLY`, `:1-10`). `OU/docs/por-coverage-matrix.md` CPIC1..8 `framing-only`, M6. No OpenUA decoder. | No decoder and no PoR evidence. The Greybox combat-icon path is an unvalidated consumer. |
| **HEAD** (portraits) | DOS: **not found** (no `head` handling in `GB/packages/engine/src/loaders/dax.ts:797-811`). Amiga: `GB/packages/engine/src/loaders/poolAmiga.ts:344` `PIC_FILES` includes `head`. | Amiga PoR golden (`poolAmiga.test.ts`). DOS: not found. | `OU/tools/por_pic_decode.py` (generic candidates, synthetic tests `OU/tests/test_por_pic_decode.py:353, 365, 378, 396`). Matrix HEAD1..8 `framing-only`, M6 (`OU/docs/por-coverage-matrix.md:195-202`). | No DOS decoder. Amiga decoder is not usable on DOS bytes. |
| **BODY** (portraits, XOR animation) | `GB/packages/engine/src/loaders/dax.ts:802` (`cbody` kind for `BODY`/`CBODY`), XOR path `dax.ts:337-338, 547`. Gateway `BODY.DAX`: `GB/packages/engine/src/loaders/daxVgaPicture.ts:1-12`. | Gateway `BODY.DAX` (`daxVgaPicture.ts:9-12`). PoR BODY: **not found.** | Matrix `BODY1.DAX` `framing-only`, M6. No OpenUA decoder beyond the generic `anim-xor` candidate. | No PoR decode and no PoR validation. |
| **CBODY** (portraits, colour) | `GB/packages/engine/src/loaders/dax.ts:802` (kind), decoded as plain EGA frames, `dax.ts:532`. `GB/packages/engine/src/loaders/daxVgaPicture.ts:9-12` says CBODY is plain EGA, not the Gateway format. Detect marker: `GB/packages/engine/src/detect/profiles.ts:122-123`. | CoK/DoK-family EGA (per `dax.ts:1-11` header). PoR CBODY: **not found.** | Matrix `CBODY.DAX` `framing-only`, M6 (`OU/docs/por-coverage-matrix.md:131`). | No PoR decode, no PoR validation. |
| **CHEAD** (portraits) | `GB/packages/engine/src/loaders/dax.ts:797-811` (`chead`), decoded as plain EGA per `daxVgaPicture.ts:9-12`. Detect marker: `GB/packages/engine/src/detect/profiles.ts:122`. | PoR CHEAD: **not found.** | Matrix `CHEAD.DAX` `framing-only`, M6 (`OU/docs/por-coverage-matrix.md:132`). | No PoR decode, no PoR validation. |
| **SPRIT** (sprites, multi-frame) | `GB/packages/engine/src/loaders/dax.ts:341` `parseAnimatedPicture` (SPRIT frames verbatim, no XOR, `dax.ts:337-338`); Treasures/Pools `SPRIT1` in `GB/packages/engine/test/dax-vga-compressed-picture.test.ts:10` (**Pools of Darkness**). | Pools of Darkness SPRIT1 (`dax-vga-compressed-picture.test.ts:10`). PoR SPRIT: **not found.** | `OU/tools/por_pic_decode.py` `anim-plain` (`:314-381`), with a PoR header reference that comes from `GB/docs/dax-format.md` section 4c (`:229-241`) and not from an OpenUA decode. Matrix SPRIT1 `framing-only`, M6. | PoR SPRIT frame layout is asserted from Greybox docs, not decoded from PoR bytes. |
| **COMSPR** (combat sprites) | Name dispatch: `GB/packages/engine/src/loaders/dax.ts:797-811` (`comspr`). Detect marker: `GB/packages/engine/src/detect/profiles.ts:121, 300, 424`. Amiga CoK/DoK comspr table: `GB/packages/engine/src/loaders/amigaToHlib.ts:146`. | CoK/DoK (per `amigaToHlib.ts:146`). PoR COMSPR: **not found.** | Matrix `COMSPR.DAX` `framing-only`, M6 (`OU/docs/por-coverage-matrix.md:167`). | No PoR decode, no PoR validation. |
| **ICON** | DOS: **not found** (no `icon` name in `dax.ts:797-811`). | not found. | Matrix `ICON.DAX` `framing-only`, M6 (`OU/docs/por-coverage-matrix.md`). `OU/tools/por_dax_catalog.py:102` classifies only. `OU/tools/icongrid_repro.sh` is a FRUA regression probe, not a PoR decoder. | No decoder. Greybox `combat.ts` uses `CPIC1` for icons, not `ICON`. |
| **SQRPACI** | DOS: **not found.** Amiga mention only: `GB/packages/engine/test/daaIndexValidation.test.ts:50-58, 57` (`PoolOfRadiance/sqrpaci.dax` listed in a DAA-format claim). The Amiga PoR `PIC_FILES` set (`poolAmiga.ts:344`) does **not** include `sqrpaci`. | not found (DOS). Amiga name appears only in a DAA index test. | Matrix `SQRPACI.DAX` `framing-only`, M6 (`OU/docs/por-coverage-matrix.md`). `OU/tools/por_dax_catalog.py` classifies only. | No decoder, no PoR evidence. The Amiga file name is listed as DAA in a Greybox test, so its codec is not settled. |
| **BACPAC** (backdrops) | DOS: **not found.** Amiga: `GB/packages/engine/src/loaders/poolAmiga.ts:344` (`bacpac` in `PIC_FILES`). | Amiga PoR golden only. DOS: not found. | Matrix `BACPAC.DAX` `framing-only`, M6 (`OU/docs/por-coverage-matrix.md:122`). | No DOS decoder. |
| **FINAL5** (ending picture, 36603 bytes) | DOS: **not found.** Amiga: `GB/packages/engine/src/loaders/poolAmiga.ts:344` (`final` in `PIC_FILES`). | Amiga PoR golden only. | Matrix `FINAL5.DAX` `framing-only`, M6 (`OU/docs/por-coverage-matrix.md:185`). | No DOS decoder. Largest single PoR picture block class, never decoded. |
| **TITLE** | DOS: `GB/packages/engine/src/loaders/dax.ts:800` (`title` kind). The `TITLE` decoders are for other titles: Gateway 256-colour-free planar (`GB/packages/engine/src/loaders/daxVgaPicture.ts:1-12`, Gateway `TITLE.DAX`) and Treasures/Pools 320x200 VGA256 (`GB/packages/engine/src/loaders/daxVga256Title.ts:1-12`). | Gateway `TITLE.DAX` (`GB/packages/engine/test/dax-vga-picture.test.ts:1-10`); Treasures/Pools VGA256 title (`daxVga256Title.ts`). PoR TITLE: **not found.** | Matrix `TITLE.DAX` `framing-only`, M6 (`OU/docs/por-coverage-matrix.md`). No OpenUA decoder. | PoR TITLE is EGA (per `profiles.ts:236-244`, `dos-ega`) and no Greybox path has been run against it. |
| **ITEM** (item graphics or records) | Item records, not pixels: `GB/packages/engine/src/loaders/item.ts`, validated for PoR in `GB/packages/engine/test/item.test.ts:88`. Item pixel arrays for Treasures/Pools: `GB/packages/engine/src/loaders/daxVgaChunkyItems.ts:40` (not PoR). PoR item graphics: **not found.** | Item records: PoR path in `item.test.ts:88`. Graphics: not found. | `OU/tools/por_item_decode.py` STATUS `HYPOTHESIS-LAYOUT` (`:4`, `:526`), `playable: false`. Matrix ITEM1..8 `unknown` (`OU/docs/por-coverage-matrix.md`). | No item graphics decoded. ITEM1..8 are 63-byte records, not images, per `por_item_decode.py` docstring. |
| **DUNGCOM / WILDCOM / RANDCOM** (combat backdrops) | `GB/packages/engine/src/loaders/dax.ts:467` `parseTileSet` (`TILESET_HEADER 17` at `:404`; DUNGCOM/WILDCOM/RANDCOM 24x24 tiles at `:444-448`). Terrain map: `GB/packages/engine/src/combat/terrain.ts:10`. PoR combat path names DUNGCOM at `GB/apps/web/src/ui/combat.ts:288`. | DUNGCOM counts in a CoK-family comment (`dax.ts:444-448`). PoR: **not found.** `GB/packages/engine/test/amigaGlibSetsCensus.test.ts:137-199` covers Amiga DUNGCOM/WILDCOM/RANDCOM frame counts only. | `OU/tools/por_pic_decode.py` candidate `frame17-tileset` (`:314-381`, source string cites the CoK DUNGCOM figure `17 + 25*288 = 7217`). Matrix DUNGCOM, WILDCOM, RANDCOM `framing-only`, M6 (`OU/docs/por-coverage-matrix.md:176`). | PoR DUNGCOM tile count and size are not checked. The `24x24` fixed value in Greybox and the generic size in OpenUA have not been reconciled against PoR bytes. |

Other Greybox loaders that are **not** PoR graphics but are often mistaken for it:
`cokWallPort.ts` (CoK/DoK wall port, `:29-60`), `glibTileBank.ts` (GLIB, `:68`), `daxVga256Title.ts` (Treasures/Pools),
`daxTreasures8x8dTile.ts` (Treasures "mode 2" 8X8D, `:128-182`), `daxVgaPaletteRecord.ts` (Treasures/Pools palette, `:64-90`).

OpenUA tools that touch graphics but are **not** PoR DAX decoders:
`OU/tools/art_convert.py` (HLIB to GLIB for FRUA fan modules, header `:1-30`), `OU/tools/wall_extract.py`
(FRUA `8X8DB/8X8DC.CTL` GLIB-of-GLIBs wall libraries, header `:1-20`), `OU/tools/artview.py` (FRUA GLIB/HLIB to PNG, header `:1-20`),
`OU/tools/por_convert.py` (source inventory only; BMP and `Game.dat` header, not DAX, header `:1-10`).

## 2. Decoder differences noticed (Greybox vs OpenUA, same format)

1. **DAX container TOC.** Both read a `u16` TOC-size word and 9-byte entries; both reject a size that is not a
   multiple of 9. Greybox: `GB/packages/engine/src/loaders/dax.ts:147-160` (`parseContainer`, data base `2 + tocBytes`).
   OpenUA: `OU/tools/por_ecl.py:202-230` (`parse_dax`), which also checks that the TOC runs inside the file and that
   block offsets are contiguous (`expected_offset`). OpenUA is stricter.

2. **RLE, the same control code with different failure handling.** Both use the signed-byte scheme: control
   `< 0x80` copies `c+1` literals; otherwise repeat the next byte `256-c` times.
   Greybox `GB/packages/engine/src/util/rle.ts:37-59` (`signedByteRLE`) silently stops at the expected length and
   drops a repeat run that has no value byte. OpenUA `OU/tools/por_ecl.py:232-250` (`rle_decode`) raises on a
   literal overrun and on a repeat without a value byte. On malformed input Greybox returns a short buffer and
   OpenUA refuses the block. A PoR block that Greybox "decodes" may be truncated without any error.

3. **8X8D header and tile format.** Both use a 17-byte header and 32-byte, 8x8, 4bpp tiles with the high nibble as the
   left pixel. Greybox `GB/packages/engine/src/loaders/tiles8x8.ts:1-30` (header comment) and `:62-73` (constants).
   OpenUA `OU/tools/por_8x8d.py:1-22` (format rule). Differences: OpenUA requires `height == 8`, `width_div8 == 1`,
   `x == y == 0`, `item_count >= 1`, and `len == 17 + N*32` exactly. Greybox checks none of the x/y fields and
   applies transparency index 13 (`tiles8x8.ts:73`). OpenUA keeps raw palette indices and applies no key.

4. **8X8D block 201 (font).** Greybox decodes it as a flat array of 8-byte glyphs (`cokFont.ts:1-28`, reached through
   `dax.ts:758-765`, validated across nine titles including PoR, `gen1Font.test.ts:352-358`). OpenUA rejects it
   (`OU/docs/por-8x8d-blocks.md:115-118`). This is the clearest PoR-specific disagreement between the two.

5. **Greybox test comment contradicts the Greybox code.** `GB/packages/engine/test/tiles8x8.test.ts:4-5` and `:30`
   describe a "9-byte header with the count byte at offset 8". The code at `tiles8x8.ts:1-30` uses 17 bytes, and
   `tiles8x8.ts:62` sets `TILE8X8_HEADER = 17`. The test comment is stale. The test is still a CoK golden and is not
   reliable documentation of the layout.

6. **Animated frames (PIC/SPRIT/BODY).** Both use a 21-byte per-frame header: `u32 delay`, `u16 height`, `u16 width_div8`,
   `u16 x`, `u16 y`, `u8 pad`, `u8[8] field_9`. Greybox `GB/packages/engine/src/loaders/dax.ts:328-352` requires
   `numFrames` in `1..64` and an exact consume. OpenUA `OU/tools/por_pic_decode.py` candidates `anim-plain` and
   `anim-xor` (`:314-381`) use the sum rule `1 + sum(21 + h*wd*4)` and do not cap the frame count. XOR-delta is
   applied to PIC/BODY in both. Greybox restricts it by stem (`dax.ts:547`), OpenUA by candidate choice.

7. **Gateway 5-plane pictures.** Both use `17 + 33 + h*5*ceil(w/8)`. Greybox decodes it
   (`GB/packages/engine/src/loaders/daxVgaPicture.ts:464` `parseGatewayPicPlanar5`, plane order extension-then-base at
   `:38-40`, 32-colour palette). OpenUA checks only the size (`por_pic_decode.py` `gateway-vga-planar5`, `decode: None`,
   "no 32-colour palette in this tool"). The size agrees; the decode does not exist in OpenUA.

8. **Late-Gen1 compressed pictures (DRAW18).** Greybox has a PackBits variant with an 11-byte header
   (`GB/packages/engine/src/loaders/daxVgaCompressedPicture.ts:1-12, 74, 120`). OpenUA has no equivalent. The PoR
   PIC blocks have not been tried against this codec, and the Greybox test corpus for it is Pools of Darkness.

9. **Tileset (DUNGCOM and friends).** Greybox fixes 24x24 for DUNGCOM/WILDCOM/RANDCOM (`dax.ts:444-448`), with an exact
   `17 + count*tileBytes` check (`dax.ts:484`). OpenUA infers the item size from the header and needs `item_count >= 2`
   for the tileset candidate (`por_pic_decode.py` `frame17-tileset`). Same arithmetic, different constants. Neither has
   been checked against the PoR DUNGCOM block size.

10. **Palette.** Both assume the fixed EGA-16 palette for DOS. Greybox: `makeEgaPalette` (`dax.ts:15` import; `dax.ts:1-11`
    header says the file has no palette). OpenUA: `EGA_STANDARD_PALETTE` (`por_pic_decode.py`, render path). Greybox
    additionally has five hard-coded Amiga palettes (`poolAmiga.ts:302-322`). OpenUA has none for Amiga.

11. **Bit depth.** 8X8D and frame pictures: 4bpp chunky in both. Gateway: 5 planes in both. Pool-Amiga: 4 contiguous
    planes with an LZSS-family bit stream (Greybox only, `poolAmiga.ts:20-21, 127`). Treasures/Pools VGA: 8bpp
    chunky (Greybox only, `daxVgaChunkyItems.ts:1-21`).

12. **Tile size.** 8x8 in both for 8X8D. 24x24 for DUNGCOM in Greybox (`dax.ts:444-448`), size inferred in OpenUA.

## 3. Gaps, in order of importance

1. **No PoR picture has ever been decoded and checked.** Every PIC, CPIC, HEAD, BODY, CBODY, CHEAD, SPRIT, COMSPR,
   ICON, SQRPACI, BACPAC, FINAL5, TITLE and DUNGCOM/WILDCOM/RANDCOM row is `framing-only`, `unknown`, or
   "not found" in OpenUA. The Greybox PIC codecs are validated on Gateway, CoK/DoK, and Treasures/Pools, not PoR.
2. **The PoR DOS picture codec is not identified.** Greybox's three candidates (EGA animated, Gateway planar5,
   DRAW18) are validated on other titles. OpenUA's `por_pic_decode.py` candidates borrow their byte figures from
   CoK and Gateway docs. Which one, if any, is PoR's is unknown.
3. **The Greybox "PoR" evidence is structural only.** `dungeon.test.ts:218-240` checks counts; `gen1Font.test.ts`
   checks one font block. No test compares a PoR tile, wall, or picture to a reference image.
4. **8X8D block 201 disagreement.** Greybox decodes the PoR font, OpenUA rejects the block. Either the font is needed
   (text glyphs) or it is not; the two tools need one answer.
5. **WALLDEF to art binding.** The 780-byte records are censused (`OU/tools/por_walls.py`) and never resolved to tile
   ids. The coverage matrix lists this as the M2 blocker (`OU/docs/por-coverage-matrix.md`, line 29).
6. **Greybox names that point at Pools of Darkness.** `dax-vga-compressed-picture.test.ts:10, 30`,
   `daxVgaChunkyItems.ts:16-18`, `daxVga256Title.ts:1-12` all cite Pools of Darkness or Treasures, not PoR. Anyone
   reading them for PoR should check the title first.
7. **Amiga PoR decoder is the only decoder for HEAD, BODY, FINAL, BACPAC, PIC names (`poolAmiga.ts:344`).** It is not
   usable on the DOS bytes, but it is the only validated PoR decoder for those class names. SQRPACI is not in that
   set and its codec is not settled (`daaIndexValidation.test.ts:50-58`).
8. **Greybox RLE is lenient.** A truncated PoR block would decode short without an error (`util/rle.ts:37-59`). Any
   PoR extraction that uses the Greybox decoder needs a length check on the output.

## 4. Summary (6 lines)

1. Greybox decodes DOS PoR only structurally: 8X8D tiles (CoK golden), WALLDEF (CoK golden), ECL1#18 counts (`dungeon.test.ts:218-240`), and the block-201 font across nine titles including PoR (`gen1Font.test.ts`).
2. No Greybox test compares a PoR picture, sprite, icon, portrait, backdrop, or tile to pixels; the PoR picture codec is unidentified.
3. OpenUA has checks, not decoders, for PoR DOS: `por_8x8d.py` (format plus palette-index decode, retail 44/45 blocks ok), `por_walls.py` (census), `por_pic_decode.py` (hypothesis, size-only for Gateway), `por_dax_catalog.py` (catalogue).
4. Every PoR picture class (PIC, CPIC, HEAD, BODY, CBODY, CHEAD, SPRIT, COMSPR, ICON, SQRPACI, BACPAC, FINAL5, TITLE, ITEM graphics, DUNGCOM/WILDCOM/RANDCOM) is `framing-only`, `unknown`, or not found in `OU/docs/por-coverage-matrix.md`.
5. Decoder differences: 8X8D block 201 (Greybox decodes, OpenUA rejects), RLE failure handling (Greybox silent, OpenUA raises), 8X8D field checks (OpenUA strict), DUNGCOM size (fixed 24x24 vs inferred).
6. Most important gaps: no PoR picture decoded or verified; PoR picture codec unidentified; 8X8D font disagreement; WALLDEF tile-id resolution missing; Greybox docs and tests that name Pools of Darkness are easy to misread as PoR.

## 5. Notes on method

- Read-only. Nothing under `C:\Modding\GoldBox` or `G:\Games\Pool of Radiance\POOLRAD` was written. No test or tool was run.
- Greybox and OpenUA line numbers were read from the files as they stand; the working trees are dirty, so a later checkout can move them.
- "validated on" means a test or doc in the repo says so. A file name in a profile or a UI path is not validation and is labelled as such.
