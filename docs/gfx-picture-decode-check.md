# PoR picture decode check (task G5)

**Status: CHECK RESULT, 2026-11-24. `playable: false`. Visual confirmation is partial (see the not-confirmed list).**

Scope: every picture class in the retail install `G:\Games\Pool of Radiance\POOLRAD` (read only), decoded with
`tools/por_pic_decode.py` (EGA_STANDARD_PALETTE, not the game palette). Outputs are under
`data/work/gfx-pic-check/` (git-ignored): `pic/`, `cpic/`, `head/`, `body/`, `sprit/`, `misc/` (report.json,
report.md, contact sheets). `item/` holds only a report; the ITEM files produced no sheets.

A size match is necessary, not sufficient. "Exact" below means the block's raw length equals the candidate
layout's header-derived size. Verdicts describe only what was seen on the contact sheets.

## Table

Blocks = TOC entries across all files in the class. Exact = blocks whose raw size matches the layout the tool
rendered. Viewed = sheets I actually looked at (see the list at the end).

| class | blocks | exact-size matches | visual verdict | layout used | open problem |
|---|---:|---:|---|---|---|
| PIC1-8 | 92 (7,13,3,17,10,14,14,14) | 92/92 (anim-xor); 92/92 also for anim-plain | PIC1, PIC2, PIC4, PIC6 viewed: recognisable figures and scenes in frame runs (bows, armoured fighters, monsters); colours are EGA-default, not the game's; frame-to-frame XOR not checked. PIC3, PIC5, PIC7, PIC8 not viewed. | anim-xor (tie broken by family hint, not by size) | Size cannot tell anim-plain from anim-xor; Greybox's PIC prefix rule does not hold (0/92 planar5, category byte is 0x00/0x01/0x03, not 0x0c/0x0e/0x0f). Frame order stays INCONCLUSIVE (`docs/gfx-pic-frame-check.md`); frame 0 is the only verified frame. |
| CPIC1-8 | 218 (22,38,14,44,20,30,22,28) | 218/218 (frame17-single) | CPIC2 viewed: recognisable small figures and monsters, clean rows, readable colours (EGA default). Others not viewed. | frame17-single (4bpp) | Combat-palette swap (colours 0 and 8) not applied. |
| HEAD1-8 | 63 (3,5,21,3,11,7,10,3) | 63/63 | HEAD3 viewed: recognisable faces (bearded men, elder, woman, helmeted figure), clean grid, no skew. Others not viewed. | frame17-single | Palette is EGA default; no check against the game's own colours. |
| CHEAD | 56 | 56/56 | Viewed: small figures, recognisable only at a glance; too small to judge detail. | frame17-single | Same palette caveat. |
| BODY1-8 | 46 (3,6,16,3,6,5,4,3) | 46/46 | BODY1 contact sheet viewed by orchestrator 2026-11-24: three recognisable torsos. BODY2-8 not viewed. | frame17-single | EGA-default palette; BODY2-8 not confirmed. |
| CBODY | 128 | 128/128 | Viewed: small full-body figures in poses, recognisable as figures, sheet 1 of 3 only. | frame17-single | Other two sheets not viewed. |
| SPRIT1-8 | 88 (5,15,7,12,11,14,12,12) | 88/88 (anim-plain) | SPRIT2, SPRIT5 viewed: recognisable monsters and creatures, multi-frame runs, clean. SPRIT1,3,4,6,7,8 not viewed. | anim-plain | Palette EGA default; frame origins (x/y) not used. |
| COMSPR | 26 | 26/26 | Viewed: recognisable weapon and spell-effect icons (swords, arrows, bolts, explosion, skull). | frame17-single | Palette caveat. |
| ICON | 6 | 6/6 | Viewed: tiny figure sprites, too small to judge; figures are visible. | frame17-single | Too small to confirm. |
| TITLE | 2 | 2/2 | Viewed: "SSI PRESENTS", "Advanced Dungeons & Dragons", "POOL OF RADIANCE", "Forgotten Realms" and copyright lines are all legible; layout looks right. Strongest confirmation in this check. | frame17-single | Colours EGA default (yellow, blue) — roughly plausible, not verified. |
| FINAL5 | 8 | 5/8 (3 blocks do not match) | Viewed: a dungeon-corridor view and two figures, plus a flat grey block and a solid magenta block. Partly recognisable; the unmatched blocks are not shown. | frame17-single | 3 of 8 blocks unmatched and not decoded. |
| BACPAC | 1 | 1/1 (frame17-tileset) | Viewed: textured backdrop tiles (brown/green/cyan), some figure fragments; plausible backdrop art. Tile joins not checked. | frame17-tileset | A single block; seam correctness unverified. |
| SQRPACI | 2 | 2/2 (frame17-tileset) | Viewed: a very long strip (7164 px wide) of mixed green, blue and grey with no recognisable image. | frame17-tileset | Looks like noise / wrong row stride. Size match is not evidence of correct pixels here. |
| ITEM1-8 | 46 (7,8,10,10,4,1,1,5) | 0/46 (no layout matched) | Not an image: blocks are item-name text records (e.g. "Tapestry", "Ring", "Magic User Scroll") padded with zeros. | none | Correctly undecoded; these are item data, not pictures. |

## Greybox layout rules vs the tool's candidates

Greybox sources read: `daxVgaPicture.ts`, `tiles8x8.ts`, `dax.ts` (sniff/standard frame), `daxVgaChunkyItems.ts`,
`docs/dax-format.md`, `docs/pool-amiga-format.md`.

1. **Planar5 with 33-byte prefix** (`daxVgaPicture.ts`, `parseVgaExtendedPicture`): size `17 + 33 + h*5*ceil(w/8)`.
   Its header comments say this is Gateway to the Savage Frontier (TITLE, BIGPIC, BODY, CPIC2-6 there), not PoR.
   The tool's `gateway-vga-planar5` candidate uses the same formula and matches 0 blocks.
   Direct check on PoR files (script in /tmp, not committed): exact matches of `17 + 33 + h*5*w8` = 0 for TITLE (0/2),
   CPIC2 (0/38), CPIC6 (0/30), BODY1 (0/3), CBODY (0/128), CHEAD (0/56), HEAD1 (0/3), PIC1 (0/7), PIC2 (0/13), SPRIT1 (0/5), ICON (0/6).
   Greybox's own `dax.ts`/`dax-format` notes say CBODY and CHEAD are plain EGA, which agrees with the tool.
2. **PIC animation with prefix** (same file, `parseGatewayPicPlanar5`): 22-byte head, a 17/33/41-byte prefix chosen
   by `raw[14]` (0x0c/0x0e/0x0f), then 5-plane pixels; tail frames have a 14-byte header and XOR-delta pixels.
   On PoR PIC blocks `raw[14]` is 0x00, 0x01 or 0x03 (PIC1: 6 x 0x00, 1 x 0x03; PIC2: 10 x 0x00, 2 x 0x01, 1 x 0x03),
   so the Greybox category gate rejects every PoR PIC block. The tool's `anim-plain`/`anim-xor` candidates instead
   use 21-byte frame headers, 4 planes (`h*w8*4`), no prefix, and full-size tail frames. Those tool candidates match
   every PIC/SPRIT block by size; the Greybox rule does not.
3. **Chunky items** (`daxVgaChunkyItems.ts`): 10-byte header, embedded 6-bit palette, seed bytes, 8-bit chunky pixels.
   Checked on ITEM1, ITEM2, ITEM3, ITEM5, PIC1, CPIC2, BODY1: 0 exact matches. Not applicable to these PoR classes.
4. **8x8 tiles** (`tiles8x8.ts`): 17-byte header then 32-byte 4bpp tiles (`17 + N*32`). This matches the tool's
   `frame17-single` / `frame17-tileset` rule (`17 + n*h*w8*4`), i.e. the same 4bpp layout. Agreement on this one.

Summary of differences: the tool's frame17 (4bpp) rule agrees with Greybox's tile rule and with the PoR class sizes.
Greybox's planar5 and PIC prefix rules belong to Gateway and do not hold on PoR bytes. The tool's anim-plain/anim-xor
pair is the 4bpp analogue of the Greybox PIC wrapper with the prefix and 5th plane removed, and it is not
cross-checked by Greybox.

## Classes whose decode is NOT confirmed visually

- PIC3, PIC5, PIC7, PIC8 (sheets exist, not viewed). PIC1, PIC2, PIC4, PIC6 are viewed but only "recognisable"; frame order and XOR deltas not checked. Frame order is INCONCLUSIVE (`docs/gfx-pic-frame-check.md`); frame 0 is the only verified frame.
- CPIC1, CPIC3-CPIC8 (not viewed).
- HEAD1, HEAD2, HEAD4-HEAD8, CHEAD (only at-a-glance).
- BODY1 viewed by orchestrator 2026-11-24: three recognisable torsos. BODY2-BODY8 (not viewed), CBODY sheets 2 and 3 (not viewed).
- SPRIT1, SPRIT3, SPRIT4, SPRIT6, SPRIT7, SPRIT8 (not viewed).
- ICON (too small to judge).
- FINAL5 (3 of 8 blocks unmatched and undecoded).
- BACPAC (single block, seams unchecked).
- SQRPACI (looks like noise; NOT confirmed, likely wrong layout).
- ITEM1-8 (not pictures; nothing to confirm).

Confirmed visually in a usable sense: TITLE (text legible), COMSPR (icons), HEAD3 (faces), SPRIT2 and SPRIT5 (creatures).
Still EGA-default colours in all of them.

## Three worst gaps

1. **Palette.** Every class is shown in the EGA default palette, not the game's. The CPIC combat-palette swap is not applied, and no palette check against the game exists. Visual colour verdicts are therefore not evidence.
2. **PIC family layout.** anim-plain and anim-xor both match all 92 PIC blocks by size; the tool picks anim-xor by a family hint, not by size. Greybox's PIC rule (prefix plus 5 planes) does not apply to PoR. Whether the later frames are XOR deltas (or full frames) is unverified visually.
3. **SQRPACI, FINAL5, BACPAC.** SQRPACI matches its tileset size but shows noise; FINAL5 leaves 3 of 8 blocks undecoded; BACPAC is one block with unchecked tile joins. These show that a size match is not sufficient for the tileset layouts.

## Not done

- No commits, no emulator, nothing written to `G:` or `C:\Modding\GoldBox`.
- Greybox probes used throwaway scripts in `C:\Users\Caldor\AppData\Local\Temp\gfxprobe` (outside the repo).
- Contact sheets not yet viewed are listed above; viewing them would tighten the table but is not needed for the verdicts recorded.
