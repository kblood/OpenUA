# PoR event pictures -> FRUA picture (task PC1)

**Status: CONVERTER, 2026-11-24. Frame 0 only. `playable: false`, `tier_c: not-run`.**

Tool: `tools/gfx_pic_convert.py`. Tests: `tests/test_gfx_pic_convert.py`. Output
(git-ignored): `data/work/gfx-pic-convert/`. Nothing was written to the install,
no emulator, no commit.

## Usage

    python tools/gfx_pic_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" --pic-file PIC1 --list
    python tools/gfx_pic_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" --pic-file PIC1 --block 4 --out data/work/gfx-pic-convert/pic1-b4

`--block` is the DAX block id (the same meaning as `tools/por_pic_decode.py --block`).
`--index` selects by TOC position when an id repeats. `--id` sets the FRUA picture
id used in the file name (default: the block id). `--out` must be new or empty and
sit under a folder named `data`, outside the install. The output is the per-id
file `pica1004.ctl` (name from `art_convert.mac_name`).

## Source-confirmed container

The picture is a big-endian GLIB leaf with two items, read from source and from
the existing converted sample `data/work/por-openua-areatest-20261117a/PICA.ctl`
(a 28-picture DOS-derived library whose picture items have exactly this shape):

| item | content | facts |
|---|---|---|
| 0 | type-8 palette block | `u16 h=1` (low byte bit 0 = explicit window), `i16 start`, `i16 count`, `u8 0`, `u8 0xC8`, RGB x count. `tools/prequant.py pal_window`, `tools/artview.py clut_of`; sample: start 32, count 224 |
| 1 | picture | `u16 height`, `i16 0`, `i16 0`, `u8 W/8`, `u8 0xC2` (colour 0x40, mode 2 = PackBits per row); sample is 88 rows, `w8=11`. `tools/artview.py piece_pixels`, `tools/perband.py`; `art_convert.packbits_row` is the SSI packer |

The per-id design file is the sub-GLIB itself (count 2). `l33ac` probes
`<design>:<base><digit><id:03>.ctl` before the root (boot.c, per-id override;
docs/gfx-frua-target-formats.md section 1, A5). `l541a` (boot.c, the PIC branch
around line 96607) builds the name `PIC%c1` with the letter from the id band:
`A` <76, `B` <138, `C` <164, `D` <193, `E` <227, `F` otherwise. The engine then
uses `(count-1)` as the frame count and draws item 1 (`l534a`: item `d+1`).
So item 0 is the palette and item 1 is frame 0, as the converter writes.

## Source-confirmed PoR side

- DAX container and RLE: `tools/por_ecl.py parse_dax`, `rle_decode`.
- Frame 0 of every PIC block is 88x88 in all PIC1 blocks run here (7 of 7
  listed). The test asserts 88x88 for every block of PIC1-8 in the install.
- Frame 0 is identical under `anim-plain` and `anim-xor` (only frames k>0 differ),
  so frame 0 does not depend on the unverified XOR question
  (docs/gfx-pic-frame-check.md).
- EGA nibbles: high nibble is the left pixel (`por_pic_decode._nibbles`).

## Palette rule

EGA index `i` -> absolute CLUT `32 + i` (docs/gfx-palette-model.md sections 0.3
and 2.2). The palette item has count 16 at 32..47, with RGB from
`por_pic_decode.EGA_STANDARD_PALETTE` (copied through the import, not copied as text).
Pixel bytes are the absolute CLUT indices (32..47), as in the sample (sample
pixels run 32..251).

**Doc inconsistency found.** `docs/gfx-palette-model.md` section 2.2 says
"store index i as is", which would put pictures on CLUT 0..15, the ALWAYS chrome
band (`clobber`, section 0). Section 0.3 and section 2.1 say `32 + i`. The
converter uses `32 + i`. Section 2.2 is corrected to `32 + i` in
`docs/gfx-palette-model.md` (2026-11-24).

## Round trip and tests

Each output is read back with `tools/artview.py` (`piece_pixels` for the pixels,
`clut_of` for the palette). The read-back must equal the source frame 0 exactly,
and the CLUT must equal the IBM EGA rule. `verify()` in the tool does this and
the CLI runs it before writing.

    python -m pytest tests/test_gfx_pic_convert.py -q --no-header -p no:cacheprovider
    37 passed in 2.03s

The tail of the run: 37 passed, no skips. The real-install test ran (the install
is present), and converted and read back every block of PIC1-8. It asserted 88x88
for each block and `count >= 92`. The sum over PIC1-8 is 92 blocks, per
docs/gfx-pic-frame-check.md.

## Not confirmed from source (stated, not guessed)

1. **Which FRUA picture id a PoR block answers to.** The engine asks for a picture
   by id (`ev[6]`, docs/event-pictures-wall.md), and the event-to-block link is
   open (docs/por-event-picture-match.md, "No loaded-record link"). The default
   `--id` = block id is a placeholder. PoR block ids repeat across PIC1-8
   (the same doc: duplicate archives), so two files can write the same
   `picX1NNN.ctl` name. The converter does not detect this across files.
2. **The palette model itself.** The IBM EGA RGB is the public default and is not
   verified as PoR's palette (docs/gfx-palette-model.md 1a: HYPOTHESIS). The index
   mapping is lossless; the colour mapping is not.
3. **Whether the PIC branch of `l541a` commits the palette.** The branch on the
   string at 0x744 (boot.c ~96621: `l3f3c` vs `l3eea` + `jt1066`) could not be
   matched to a name. The Mac STRS resource is not in `data/work` (no
   `UnlimitedAdventures.rfork`), so the string is unresolved. The palette item
   assumes the commit path (jt993 reads a type-8 block). The FRUA sample has that
   item, which supports it, but does not prove the path.

**Layout check against the engine.** `docs/gfx-picture-item-layout.md` (section 7, rows 1-3 and 9; sections
2-3) confirms this container: a flat count-2 leaf per id, the palette at item 0 (`hdr[11] = 0`), the picture
at item 1, and flags `0xC2`.
4. **Index 13.** Kept opaque (CLUT 45), per docs/gfx-palette-model.md section 4 (T2 not run).
5. **Frames beyond 0.** Not written. Their order and XOR rule are unverified.
6. **`w8` and the `0xC8` palette flag.** The sample palette item has `0xC8`; the
   converter copies that. What the engine reads from the high nibble was not traced;
   the low nibble (8) is what `pal_window` checks.
7. **`l534a` frame indexing** (item `d+1`) and the `count-1` frame count were read
   from source, but not run in the emulator. This is a source reading.
8. **Dimensions beyond PIC1.** Frame 0 is 88x88 for every PIC1 block tested and
   for every PIC block in the install (the real-install test asserts it).
9. **`CPIC`.** Converted by PC2, `tools/gfx_cpic_convert.py` (`docs/gfx-cpic-convert.md`); this
   item is superseded. PC2's per-id leaf layout (palette at item 0) conflicts with the engine, which
   needs a picture at item 0 (`docs/gfx-picture-item-layout.md`, section 7, row 6).

## Files

- `tools/gfx_pic_convert.py` (new)
- `tests/test_gfx_pic_convert.py` (new)
- `docs/gfx-pic-convert.md` (this note)
- `data/work/gfx-pic-convert/pic1-b4/pica1004.ctl` (output, git-ignored)
