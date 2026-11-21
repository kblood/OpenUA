# Pool of Radiance: GEO manifest enumerator
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: enumeration and plan only. `playable: false`. No `.DSN` is written.**

Tool: `tools/por_geo_manifest.py`. Tests: `tests/test_por_geo_manifest.py`.

## Question and answer

> Can the current pipeline enumerate all retail GEO archive blocks into a
> deterministic conversion plan or map-only DSN batch, without hand-authored
> per-area entries?

**Enumeration: yes.** The install alone is enough to list every TOC block of
GEO1..GEO8.DAX and decode each one deterministically. Retail result on
2026-11-17: 8 archives, **29 blocks**, all 29 decoded, no duplicate ids.

**DSN batch: no.** A `.DSN` needs an entry cell, a facing, an area number and a
name. None of the first three is recoverable from the install with the evidence
this repo holds. `por_pipeline.py` takes them from a hand-written plan
(`plan-retail.json` names one test position, `(13,8) east`, labelled "not
recovered"). A batch without that plan would have to invent them.

So this tool takes the second branch: a standalone manifest enumerator. It
records each block's facts, plans one row per decoded block, and marks every
entry point `unresolved` (or `test-only` when the caller passes `--test-entry`,
applied to all rows at once). Area is always null.

## Usage

```sh
# full scope: all eight archives, entries unresolved
python3 tools/por_geo_manifest.py --install "G:/Games/Pool of Radiance" \
    -o data/work/por-geo-manifest/retail

# every plan row labelled test-only with one position (not evidence)
python3 tools/por_geo_manifest.py --install "G:/Games/Pool of Radiance" \
    -o data/work/por-geo-manifest/t --test-entry 13,8,east

# a subset: scope is recorded as "partial"
python3 tools/por_geo_manifest.py --install "G:/Games/Pool of Radiance" \
    -o data/work/por-geo-manifest/g2 --geo 2 --geo 5
```

| Exit | Meaning |
| --- | --- |
| 0 | every archive parsed and every TOC block decoded; install unchanged |
| 1 | the run completed, but an archive or block was refused (manifest written) |
| 2 | refusal: missing or ambiguous archive, bad argument, output inside the install or outside `data/`, or the install changed during the run (no manifest) |

Outputs in `-o`: `por_geo_manifest.json` (schema `openua.por-geo-manifest`,
version 0) and `por_geo_manifest_report.md`. Both are byte-identical across runs
over the same install. They hold hashes, counts and statuses, no absolute paths,
no timestamps.

## What a run records

Per archive: name, SHA-256, size, container status, TOC entry count, reason if
refused.

Per TOC block (key `geoN-iNN-bNNN`, TOC index and block id both in the key):
`block_id`, `data_offset`, `raw_size`, `comp_size`, `duplicate_block_id`,
status, and for decoded blocks: `decoded_sha256`, `cells_with_walls` (cells with
a non-zero wall slot on any edge), and a control-stream profile (largest literal
control, smallest repeat control, count of controls `0x7E`/`0x7F`/`0x80`).

Plan: one row per decoded block with `plan_status`, `area: null` and an `entry`
object. Unresolved entries carry `x`, `y`, `facing` as null and `basis` as null.
Test-only entries carry the position and the basis text "--test-entry argument;
not recovered from the install".

`dsn_batch.emitted` is always 0 in this version, with the reason stated.

## Method (what each step reuses)

All decoding is in `tools/por_map.py`, already in the repo:

1. `resolve_geo` finds `GEO<n>.DAX` in the install or its `POOLRAD` folder, and
   refuses an ambiguous or missing archive.
2. `parse_dax` enforces the container: TOC a positive multiple of 9, TOC inside
   the file, contiguous chain from offset 0, data section closing exactly at EOF.
   A failure refuses the archive, not the run.
3. `rle_decode(comp, raw_size)` must consume the block exactly and produce
   exactly `raw_size` bytes.
4. `decode_gen1_geo` requires 1026 bytes and size field 1024 and decodes the
   four planes.

A block that fails step 3 or 4 is recorded `refused` with its reason. The other
blocks are still listed and decoded.

## Comparison with the GoldBox DAX methods

The GoldBox repository is read-only reference here. Its DAX material is
`docs/dax-format.md` and `tools/dax_decode.py`. Its own rules were validated on
Champions of Krynn (CoK) and Death Knights of Krynn (DoK), and one section
records a Gateway/Treasures variant. Nothing below is a PoR rule unless the
right-hand column says so.

| Topic | GoldBox source and scope | Pool of Radiance evidence | Reuse decision |
| --- | --- | --- | --- |
| TOC layout `u8 id, u32 offset, u16 raw, u16 comp` | `dax-format.md` §1; verified on CoK/DoK, and GoldBox says 636/636 DOS DAX files across 11 titles close the chain (§1a) | 8/8 PoR GEO archives parse under `parse_dax`, EOF closure included | Reuse OpenUA `parse_dax` (strict). |
| Container validation | GoldBox `parse_container` reads the TOC and does **not** check chain or EOF. The corpus check lives in its doc, not its reader. | Strict check passes on all 8 PoR archives | Keep OpenUA's stricter check. GoldBox's reader is lenient by design, and a refusal rule is needed here. |
| Duplicate block ids | **CoK-only.** Three CoK files repeat an id (§1a). Engines resolve it inconsistently. | No duplicates within any archive or across the 29 ids | Flag and keep both rows. Do not pick a winner. |
| Signed-byte RLE | `dax-format.md` §2; byte-identical to DaxDump on CoK/DoK. GoldBox `rle_decode` does not check overrun or exact size. | Our decoder decodes all 29 blocks to exactly 1026 bytes. Decoded hashes match the earlier pipeline run for all 29, and GEO2#20 / GEO8#29 match the hashes in `docs/por-converter.md`. | Reuse OpenUA `rle_decode` (strict). PoR is not checked against DaxDump, so "byte-identical to the retail engine" is **not** claimed. |
| Writer envelope (no `0x7E`/`0x7F`/`0x80`, caps 126/127) | **CoK/DoK corpus rule**, 2.34M control bytes (§2a). Its decoder accepts all controls. | PoR observation over 29 blocks: 0 of those controls, largest literal control 0x45, smallest repeat control 0x81. Consistent, but 29 blocks is a small sample. | Recorded per block, not enforced. A PoR-specific rule would need a larger sample. |
| Standard 17-byte frame header | CoK/DoK graphics, §4a | Not applicable: GEO is not a frame | Not used. |
| Gen1 GEO 1026-byte block, 16x16, four planes, nibble walls, door bits | **Gen1 model** from GoldBox `find_geo_path.py`, CoK basis per `docs/engine/research/geo-map-format-cok.md`. Applied to the Gen1 family. | PoR-specific: two cell values (GEO2#20 at (1,5); GEO8#29 at (7,8) and (7,7)) pass in `docs/por-converter.md`. Nothing else is PoR-checked. | OpenUA `decode_gen1_geo` applies this. Semantics beyond the two checks are unverified for PoR. |

Summary of the split:

- **Rules inherited from CoK or DoK** (applied to PoR, not re-proven for PoR):
  the writer envelope, the Gen1 GEO layout, the decoder's byte-identity to
  DaxDump.
- **PoR-specific evidence from this repo and the retail install**: all 8 archives
  pass the container check; 29 blocks, all 1026 bytes, all decode; no id repeats;
  the 29 decoded hashes match the earlier run; two documented cell values match.

## What the output proves

- The install contains exactly 29 TOC blocks in the eight GEO archives, in the
  per-archive counts 3, 3, 2, 3, 5, 3, 4, 6, and every one passes the
  container, RLE and 1026-byte GEO checks.
- The decoded content of each block is reproducible: the same bytes give the
  same hash, and the hashes agree with the earlier pipeline run.
- The enumeration does not depend on hand-written input. Its plan rows are
  derived only from the install.
- The install is not modified (hashed before and after each run).

## What it does not prove

- **Entry points.** None is recovered. Each row's entry is `unresolved`, or
  `test-only` when a flag supplies it, and a test-only value is not evidence.
- **Facing and area.** Unrecovered. Area is null on every row.
- **Which block is which area.** The mapping from TOC block to the area number
  the retail engine loads is not established. A block with a decoded GEO layout
  is not thereby a playable map.
- **That any block is a map the game loads.** The Gen1 GEO layout is applied,
  and two cell values match. Nothing here shows the engine reads a given block.
- **Byte-identity with the retail engine's decompressor.** Not compared against
  DaxDump or a runtime capture for PoR.
- **Wall art, events, text, monsters, items, shops, campaign logic.** Not covered.
- **Whether a generated design loads or walks in OpenUA.** Not run.

## What would settle the open points

- The block-to-area mapping and the start entry need evidence from the retail
  binaries (`GAME.OVR`, `START.EXE`), or a runtime capture. GoldBox records
  that `START.EXE` is EXEPACK-compressed for CoK/DoK, so the routine may not be
  readable off disk. Whether that holds for the PoR `START.EXE` was not checked
  here.
- Until one of those lands, a DSN batch stays blocked. The next stage can still
  consume `por_geo_manifest.json`: it is the complete, deterministic list of
  block keys, with each key's unresolved fields named.

## Tests

```sh
python -m pytest tests/test_por_geo_manifest.py -q
```

20 tests. 19 use synthetic installs and check: enumeration covers every TOC
block in order; entries stay unresolved and no DSN folder appears; `--test-entry`
labels every row and refuses out-of-range input; a bad block is recorded and
does not stop the others; a repeated id in one archive is kept and flagged; a
repeated id across archives is reported; a bad container refuses only its
archive; a missing archive exits 2; `--geo` gives partial scope; output inside
the install is refused; the install's file tree is byte-identical after a run;
two runs are byte-identical; no absolute path appears in the manifest; the
decoded hash is the hash of the decoded block; the control profile sees the
probed controls. One test is a retail anchor (29 blocks, per-archive counts,
no duplicates, two documented hashes) that runs only when
`G:/Games/Pool of Radiance` is present.

Neighbouring suites (`test_por_map.py`, `test_por_pipeline.py`,
`test_por_game001.py`) pass unchanged: 76 tests.

## Not touched

- `tools/por_game001.py` is unchanged and its checks are not repeated here.
- Existing uncommitted work (`tools/README.md`, the `docs/daa-format.md` and
  `docs/dax-format.md` edits, the other `por_*` files) is left as found.
- No commit, no push.
