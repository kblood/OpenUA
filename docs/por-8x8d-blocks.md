# Pool of Radiance 8X8D block check and tile decode (slice 5)
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: format check plus per-tile palette-index decode. `playable: false`.**
`tools/por_8x8d.py` checks every block of `8X8D1.DAX` through `8X8D8.DAX` against one
explicit format rule, decodes only the blocks that pass, and writes palette-index files
and optional PNG previews into an ignored folder. It binds no 8X8D tile to a WALLDEF
slot, LOAD_PIECES operand, or PoR screen. It claims no visual equivalence with the DOS
game and produces no module.

Related: `docs/dax-format.md` section 4a (the rule), `docs/dax-format.md` section 4b and
`docs/daa-format.md` section 7 (the two layouts this doc checks against),
`docs/por-converter.md` (wall census, still unresolved), and
`docs/por-loadpieces-census.md` (candidate LOAD_PIECES operands, hypotheses only).

---

## Usage

```sh
# GOG-style install: reads 8X8D<n>.DAX here or in its POOLRAD subfolder, read-only
python3 tools/por_8x8d.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-8x8d/retail

# one area, index files only
python3 tools/por_8x8d.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-8x8d/retail --area 1 --no-png

# opt-in retail anchor test (skipped unless the variable is set)
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_8x8d.py
```

Exit codes: `0` scan complete with no archive or RLE errors (unsupported blocks are
expected findings and do not change the code); `1` at least one archive is absent or
failed to parse, or a block failed RLE decode; `2` refusal (missing install folder, output
inside the source, or a source changed during the run).

## Format rule under test

From `docs/dax-format.md` section 4a (standard frame), which section 4b says 8X8D blocks
share. All checks run; a block that fails any of them is reported with every failing
reason code, and its bytes are never reinterpreted under another layout.

| offset | size | field | required |
|---|---|---|---|
| 0 | 2 | height | `8` (`height-not-8`) |
| 2 | 2 | width_div8 | `1`, so width 8 px per item (`width-not-8px`) |
| 4 | 2 | x_pos | `0` (`nonzero-placement`) |
| 6 | 2 | y_pos | `0` (`nonzero-placement`) |
| 8 | 1 | item_count N | `>= 1` (`zero-item-count`) |
| 9 | 8 | field_9 | recorded as hex, not interpreted |
| 17 | N x 32 | pixels | total length must equal `17 + N*32` exactly (`length-mismatch`) |

Short blocks fail with `short-header`. A decompressed length that does not match the TOC
raw size fails in RLE decode with `rle-decode-failed`, which is an error, not an
unsupported block.

Pixels: tile `t` is 8 rows of 4 bytes. Pixel `x` of row `y` is the high nibble of byte
`x // 2` when `x` is even, and the low nibble otherwise (`docs/dax-format.md` section 3).
The output is one byte per pixel, 64 bytes per tile, tile-major and row-major, with values
0..15.

## Why the DAA layout is not applied

`docs/daa-format.md` section 7 describes a different 8X8D layout: a 9-byte header with
the tile count at byte 8, and 4 bitplanes per row. Applied to retail `8X8D1.DAX` block 1
(N = 70), that layout would need a block of `9 + 4*70*8 = 2249` bytes. The real block is
`2257` bytes, and `17 + 70*32 = 2257` exactly. The DAA layout therefore does not describe
these DAX blocks, and the tool does not try it. The tile count sits at the same byte in
both, but the header is 8 bytes longer in DAX.

The `docs/dax-format.md` section 4b note (a 16-px-wide strip with an `8k+1` payload) is
arithmetically consistent with these sizes, because 17 is 1 mod 8 and 32 is 0 mod 8, so
`8k+1` is implied by the 17-byte header. It is not a discriminating test. The check that
decides is the item-count length equation above. A 16-px strip is only a different
row-major view of the same tile bytes, not a separate format.

## Evidence boundary for cross-title references

The matching 8X8D note in the GoldBox reference repository,
`docs/engine/research/8x8d-tile-encoding-cok.md`, is explicitly about **DOS Champions
of Krynn**. It is not used as the source of the PoR result here. The PoR layout claim is
supported by the PoR DOS archives themselves: each passing block's byte 8 count and
`17 + count * 32` equation match its TOC raw size, including all 44 passing blocks in the
local install. The DAA alternative is independently rejected against those same PoR bytes.

GoldBox's Pool of Radiance graphics write-up (`docs/pool-amiga-format.md`) covers the
**Amiga** edition's `.dax` assets and palette dispatch. That container is not the DOS
DAX archive tested here, so its palette, tile ordering, and transparency observations do
not establish DOS PoR behavior. Likewise, CoK's DOS EGA palette and color-13 transparency
key are not promoted to PoR facts. The PNG palette in this tool remains a visualization
assumption; only the decoded pixel indices and block-length structure are established.

## Retail check, 2026-11-16

Source: a user-supplied local GOG DOS install, read-only (`open "rb"`). Hashes were taken
before and after the run and were identical.

| archive | TOC entries | ok | unsupported | error | tiles decoded |
|---|---|---|---|---|---|
| 8X8D1.DAX | 6 | 5 | 1 | 0 | 286 |
| 8X8D2.DAX | 6 | 6 | 0 | 0 | 420 |
| 8X8D3.DAX | 6 | 6 | 0 | 0 | 420 |
| 8X8D4.DAX | 7 | 7 | 0 | 0 | 490 |
| 8X8D5.DAX | 3 | 3 | 0 | 0 | 210 |
| 8X8D6.DAX | 5 | 5 | 0 | 0 | 350 |
| 8X8D7.DAX | 5 | 5 | 0 | 0 | 350 |
| 8X8D8.DAX | 7 | 7 | 0 | 0 | 490 |
| **total** | **44 + 1 = 45** | **44** | **1** | **0** | **3016** |

Dimensions: every passing block is 8 x 8 tiles (`height 8`, `width_div8 1`), 4 bpp. Tile
counts are 70 for 42 blocks, 31 for `8X8D1` block 202, and 45 for `8X8D1` block 203. Every
passing block has placement `0,0`, and every length equation holds exactly.

Unsupported: `8X8D1.DAX` TOC index 3, block id 201 (raw 1416, compressed 1341). Its
header is `ff fd fd f5 e5 fd 81 ff 0f`, so height reads 65023, width_div8 reads 62973, and
placement is nonzero. It fails `height-not-8`, `width-not-8px`, `nonzero-placement` and
`length-mismatch`. Its bytes are preserved as unsupported. No alternative layout is guessed
for it.

Source SHA-256 (identical before and after the run):

| file | sha256 |
|---|---|
| 8X8D1.DAX | `cce9313f23a600200fec60b5d46cd08aa9535a6143eee5d5d768a1d4e0415021` |
| 8X8D2.DAX | `418fc6cfa448646d3f0b590b53d1c926a0b308a521260469c0d06d05a7869cf4` |
| 8X8D3.DAX | `379aea0e70fe2f74512a2845176b3fb65d2d1f883abf661e7c8a9813e319c223` |
| 8X8D4.DAX | `02dbb15f007e8609d365dcbf47b1ae850bff577569e5b844931f9312569fa032` |
| 8X8D5.DAX | `90698c59d65d38b5cd4fb80c7ec8e9ad90f7ecce087d66dc47f5cf5b56ff3a2f` |
| 8X8D6.DAX | `f24577eec17af3bbfe0ee8517391157b4b655a35082429d2618de223c2021083` |
| 8X8D7.DAX | `d8086eb6b52f8a0b04156d67d2cfc16d4aefc571aad440285a55a601236bf0a2` |
| 8X8D8.DAX | `05590e593534715f26790a82f9dbaf1ee73e29e7b71a038ee039a3d64651c4d5` |

Determinism: two runs into separate folders produced byte-identical manifest, report, and
block files. The manifest and report contain no absolute paths.

Visual sanity check: one contact sheet (`8X8D1` block 1, 70 tiles) was viewed as a PNG
using the assumed EGA palette. It shows dungeon-wall-like shapes (arches, doors, brickwork
and light-and-dark bands). This is a plausibility check only. It is not a comparison with
any PoR screen.

## Output

Written under the output folder, which must be outside the source and, inside the
repository, under `data/` (git-ignored):

- `8x8d_manifest.json`: schema `openua.por-8x8d`, version 1, `status`
  `format-check-and-decode-candidate`, `playable: false`, reason codes, per-block header
  fields, `field_9` hex, decoded-data SHA-256, index SHA-256, and per-value histograms.
- `8x8d_report.md`: summary, archive hashes before and after, block table, and not-claimed list.
- `blocks/<ARCHIVE>_t<toc>_b<id>.idx`: N x 64 palette-index bytes, passing blocks only.
- `blocks/<ARCHIVE>_t<toc>_b<id>.png`: contact sheet preview, passing blocks only, using
  the assumed EGA palette. Omitted with `--no-png`.

No pixel or art output is committed. Only the tool, tests, and this documentation are in git.

## Not claimed

- No PoR 8X8D tile is bound to a WALLDEF slot, a LOAD_PIECES operand, or a screen. The
  WALLDEF slot bindings in `docs/por-converter.md` remain unresolved.
- Candidate LOAD_PIECES results (`docs/por-loadpieces-census.md`) are hypotheses. They are
  not verified bindings.
- The palette is the IBM EGA default, assumed and not verified for PoR. The palette
  indices are the decoded output.
- Tile order within a bank is the block's item order. It is not checked against any PoR
  screenshot.
- Header bytes 9..16 (`field_9`) are not interpreted.
- No visual equivalence with the DOS game and no playable module.

## Tests

`tests/test_por_8x8d.py`: 23 synthetic tests (format rules, length invariant, nibble
order, reason codes, classification, refusals, exit codes, determinism, source unchanged,
preservation of unlisted output files, preview PNG) plus one retail anchor test that is skipped unless
`OPENUA_POR_INSTALL` is set. With the anchor enabled, the test asserts 45 blocks, 44 ok,
1 unsupported (`8X8D1` block 201), and 3016 tiles.

```sh
python -m pytest tests/test_por_8x8d.py -q
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_8x8d.py -q
```

## Next evidence needed

1. Visual review of the contact sheets against retail screens (not done here). This is
   the only way to test the tile order and palette.
2. An explanation for `8X8D1` block 201. Its header is not a standard frame, and it may be a
   different asset type. Examine it separately; do not force it into this layout.
3. A verified LOAD_PIECES or WALLDEF-to-bank mapping. Until then, no tile is bound.
