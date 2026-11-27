# PoR combat pictures -> FRUA per-id picture (task PC2)

**Status: CONVERTER, 2026-11-24. Frame 0 only. `playable: false`, `tier_c: not-run`.**

Tool: `tools/gfx_cpic_convert.py`. Tests: `tests/test_gfx_cpic_convert.py`. Output (git-ignored):
`data/work/gfx-cpic-convert/`. Nothing was written to the install, no emulator, no commit.
`tools/gfx_pic_convert.py` (PC1) is imported, not modified.

## Usage

    python tools/gfx_cpic_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" --list --file CPIC2
    python tools/gfx_cpic_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" --file CPIC2 --block 4 --out data/work/gfx-cpic-convert/one
    python tools/gfx_cpic_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" --file CPIC2 --all --out data/work/gfx-cpic-convert/all/CPIC2
    python tools/gfx_cpic_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" --check-collisions
    python tools/gfx_cpic_convert.py --install "G:/Games/Pool of Radiance/POOLRAD" --swap-test --out data/work/gfx-cpic-convert/swap-test-3

`--block` is the PoR block id; `--index` selects by TOC position. `--id` sets the FRUA id in the
file name (default: the block id, a placeholder as in PC1). `--swap-0-8` / `--no-swap-0-8`
override the swap default. `--out` must be new or empty and sit under a folder named `data`,
outside the install. Output names are lowercase: `cpic1004.ctl` (the `art_convert.mac_name`
rule, the same as PC1's `pica1004.ctl`).

## Container and dimensions

Source of the block layout: `docs/gfx-picture-decode-check.md` (CPIC1-8, 218/218 blocks exact
under `frame17-single`). Re-checked this session through `tools/por_pic_decode.py`
(`candidate_by_name("frame17-single")`): **all 218 blocks pass, item_count 1 each**. Frame sizes:
24x24 (146 blocks), 24x48 (36), 48x24 (32), 48x48 (4). Pixels are 4bpp EGA, high nibble left.

The output is a big-endian GLIB leaf with **two items, both the same picture**: `[picture, picture]`
(`gfx_cpic_convert.picture_leaf`). Each picture item is PC1's mode-2 PackBits item
(`gfx_pic_convert.picture_item`: `u16 height, i16 0, i16 0, u8 W/8, u8 0xC2`, pixels at CLUT 32+i).
There is **no palette item**. The layout is fixed by `docs/gfx-picture-item-layout.md`: `jt56`
copies raw item 0 into combat bank 0 and raw item 1 into bank 1 (`src/engine/boot.c:35231-35236`),
so both must be pictures (section 5, and row 6 of the section 7 table). Read back through
`decode_cpic` / `verify_cpic`, which use `tools/artview.py` (`piece_pixels`) and check both items.

Name and engine slot (`src/engine/boot.c`): `jt56("CPIC", a, b)` (~35206-35235) calls
`l33ac("CPIC1", a, 3, 15)`, and the binder builds `CPIC1<a:%03d>.ctl` (~86175-86177), probed
design-first (~86180-86221). The whole-library name is `CPIC.ctl`. `tools/art_convert.py`
(STEM AUDIT, portraits row, ~970) gives the identity 8.3 rule.

## Source conflicts (stated, not resolved)

1. **Item layout of a per-id CPIC leaf: RESOLVED** by `docs/gfx-picture-item-layout.md`
   (sections 5 and 7, row 6). `jt56` copies raw items 0 and 1 into combat banks 0 and 1, so the
   leaf is `[picture, picture]`. The earlier PC1 layout (palette at item 0) drew nothing on bank 0.
   This converter now writes the two-picture layout. Same art in both banks until the a / a+128
   pairing is known (layout note, section 6 item 5).
2. **Palette window.** The DOS-derived sample `data/work/por-openua-areatest-20261117a/CPIC.ctl`
   has its palette window at 144..255 (112 entries) and its 24x24 pictures use draw method 0xC5,
   not 32..47 and 0xC2. The sample is DOS-derived, not PoR bytes, so it is not evidence for PoR's
   CLUT window. The brief's 32+i rule (PC1) is used.
3. **Which FRUA id a block answers to** is not established. 50 of the 116 block ids repeat across
   CPIC1-8 (152 blocks sit in collisions). Within one file no id repeats. `--check-collisions`
   reports 50 colliding names and exits 2; a single output folder across all eight files is
   refused. Convert one file at a time into its own folder.

## Colour 0/8 swap: offline test

Claim (Greybox, `C:\Modding\GoldBox\docs\amiga-format-research.md` line 84): "a special 'combat
palette' swaps colors 0 and 8 (black <-> transparent) for filenames like CPIC*, CHEAD*, DUNGCOM*".
The claim cites Gold Box Explorer `EgaBlock.cs`, not a PoR screen.

Method (`swap_test`, run `data/work/gfx-cpic-convert/swap-test-3/swap-test.json`):
- Screens: the 18 combat-class shots that `docs/por-observed-screen-class.md` lists (value 129,
  GEO2/20 (11,0), runs `ev-t228p` and `ev-t228q`), read from `data/work/por-text/<run>/shots/`
  through `tools/por_view_tiles.py` (`read_png`, `to_ega_frame`, origin 8,51). 18 shots reduce to
  **3 unique frames** (by hash). All three are the same encounter.
- Templates: every CPIC block's frame 0, decoded by `por_pic_decode`'s `frame17-single`.
  218 blocks: 4 flat (fewer than 4 EGA indices, excluded), 100 duplicate content (counted once),
  **114 distinct pictures tested**.
- Two mappings per picture: identity, and 0<->8 swapped. Each is searched for an **exact**
  placement (0 mismatches) on every unique screen (stdlib `bytes.find`; a best-offset mismatch
  over all positions was not computed, to keep the search stdlib-only).

Result:

| identity-only | swap-only | both | neither |
|---:|---:|---:|---:|
| 0 | 1 | 0 | 113 |

The one swap-only picture: CPIC1, CPIC2, CPIC4 and CPIC6 block 4 (the same 24x24 picture, 11
colours, 306 pixels of index 0 and 88 of index 8). Exact placement at (56,56) on
`ev-t228p/shots/abnormal-01-after-e1.png`. At that spot, the identity mapping has **394
mismatched pixels, exactly the 306 + 88 colour-0 and colour-8 pixels**, so the swap is the only
difference. The swapped mapping has **0**. A crop (`swap-test-3/match-crop.png`) shows a red
combat monster on the dark-grey battlefield, the grey being colour 8 on screen where the file
has 0.

**Verdict: SUPPORTED** (rule in `swap_verdict`: swap-only > identity-only). It is supported by
**one distinct picture from one encounter**. The verdict is one exact hit, not a rate.

What the test cannot say:
- 113 of 114 pictures have no exact placement under either mapping, so the screens say nothing
  about them. A non-match is not a contradiction.
- Only frame 0 is tested. Frames beyond 0 are not written (PC1 rule).
- The three screens are one encounter. Other combat screens (for example a CHEAD or DUNGCOM
  screen, which the Greybox claim also names) were not available.

Default: `SWAP_0_8_DEFAULT = True`, set because the verdict is SUPPORTED. The test
`test_real_swap_test_verdict_matches_default` fails if the default and the verdict disagree.
`--no-swap-0-8` produces the identity output.

## Round trip and tests

Each output is read back through `decode_cpic` and checked by `verify_cpic`: both items must have
the source size, and their pixels must equal the written indices. A leaf with a palette item, or
with items that differ, is refused (tests `test_verify_refuses_*`).

Tests, with the real install present (no skips):

    python -m pytest tests/test_gfx_cpic_convert.py -q --no-header -p no:cacheprovider
    45 passed in 8.69s

New in this layout: item count 2; both items identical to the source picture; no palette item
(flags low nibble is not 8, and `artview.clut_of` finds no palette); the real install converts all
218 blocks with both swap settings and reads both items back. Name-collision tests are unchanged
(`plan_names`, `--check-collisions`).

**Stale outputs.** The `.ctl` files under `data/work/gfx-cpic-convert/all/` (218 files, from the
earlier one-picture-plus-palette layout) predate this change and must be regenerated before any
run uses them. Regenerate into new folders, one per CPIC file.

## Open

- **palette window: DOS root CPIC uses CLUT 144..255 and flags 0xC5; undecided.** The DOS root
  `CPIC.ctl` palette sits at 144..255 with 24x24 pictures at flags 0xC5 (layout note, section 5).
  This converter keeps the PC1 CLUT 32..47 and flags 0xC2. Nothing in the per-id CPIC path
  installs a palette, so no window is confirmed for PoR.
- **opaque vs keyed: undecided.** 0xC2 is opaque; the DOS sample uses 0xC5 with colour 255 keyed
  (417 of 576 pixels transparent). Layout note, section 6 item 4. Decide with a combat-frame
  render (layout note, section 8 item 3), not by changing the flags byte here.

## Not confirmed

1. The combat palette source: whether PoR installs a palette for combat at all (layout note,
   section 5 "Palette for the combat CPIC"). Per-id leaves carry no palette item now.
2. The palette RGB (IBM EGA, HYPOTHESIS, `docs/gfx-palette-model.md` 1a) and the CLUT window
   (conflict 2).
3. The FRUA id for each block (conflict 3); the placeholder is the block id.
4. The swap, from one picture in one encounter (above).
5. Frame order and the XOR question: not in scope (frame 0 only).

## Owner notes (files this task does not edit)

- `docs/gfx-palette-model.md` section 2.3 says "Hold; do not pick a window" and "UNKNOWN". It
  should now record the one-picture SUPPORTED result and its sample size.
- `docs/gfx-pic-convert.md` item 9 says CPIC is not converted. It is now converted by this tool.
- `docs/gfx-frua-portrait-targets.md` gives the CPIC name rule that this converter follows.

## Files

- `tools/gfx_cpic_convert.py` (new)
- `tests/test_gfx_cpic_convert.py` (new)
- `docs/gfx-cpic-convert.md` (this note)
- `data/work/gfx-cpic-convert/all/CPIC1..8/` (218 outputs), `data/work/gfx-cpic-convert/swap-test-3/`
  (swap report and crop) (all git-ignored)
