# Pool of Radiance LOAD_PIECES (0x37) census: status and evidence
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: census only. `playable: false`.** `tools/por_loadpieces_census.py` walks every
TOC block of `ECL1.DAX` through `ECL8.DAX` with the existing ECL framing decoder
(`tools/por_ecl.py`) and records each opcode `0x37` (LOAD_PIECES) that the walk reaches.
It binds no WALLDEF block to any wall slot, does not change `tools/por_walls.py`, and
produces no module. Absence of `0x37` is not evidence that no load occurs (see
"Coverage" below).

Related: `docs/por-ecl-decoder.md` (the single-block decoder this reuses) and
`docs/por-converter.md` (the wall census, whose slot bindings remain unresolved).

---

## Usage

```sh
# GOG-style install: reads ECL<n>.DAX here or in its POOLRAD subfolder, read-only
python3 tools/por_loadpieces_census.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-loadpieces-census/retail

# optional retail anchor test (skipped unless the variable is set)
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_loadpieces_census.py
```

Outputs in `OUT` (deterministic: sorted keys, no timestamps, no absolute paths, no source
strings and no art or tail bytes; tails are kept as length and SHA-256 only):

- `por_loadpieces.json`: schema `openua.por-loadpieces-census`, version 1, `playable: false`.
  Holds per-archive source hashes, per-block walks in both framings (stop, coverage,
  unsupported-tail length and SHA-256, `load_pieces_status`), the flat list of decoded
  `0x37` occurrences, diagnostics, and the "not claimed" list.
- `por_loadpieces_report.md`: the same, as Markdown tables.

Exit codes: `0` census written, all eight archives present and every block decoded;
`1` census written with at least one diagnostic (absent archive, container/RLE/header
failure, non-ECL block). Coverage is still reported; `2` named refusal (bad install,
ambiguous archive, output inside the source or outside `data/` in the repository).

Output goes under `data/` (git-ignored). Nothing is written under the install.

---

## What each occurrence records

Every decoded `0x37` keeps, exactly as `por_ecl` decoded them:

| Field | Meaning |
|---|---|
| `archive`, `toc_index`, `block_id` | which DAX, which TOC entry, and the block id |
| `framing` | `conservative` or `spec-menus` (the two menu framings are never merged) |
| `instruction_offset` | byte offset of the `0x37` opcode in the decoded block |
| `operands[0..2]` | `offset`, `code`, `high`, `size`, plus `val` and `word` for 3-byte codes |
| `operands[].class` | mechanical class (see below) and `value` for literals |
| `hypothesis` | the CoK-spec reading, always labelled (see below) |

### Classification (mechanical, not semantic)

- `literal`: code `0x00` (value = `high`) or `0x02` (value = `word`). These are the two
  immediate codes in `docs/engine/research/ecl-opcode-spec-for-asm.md` section 2.2.
- `string`: code `0x80`. Only length and SHA-256 are kept.
- `non-literal`: any other code (for example `0x7F` variable, `0x81` runtime pointer, `0x01`/`0x03`
  variable references). Their values are not guessed.

### CoK-spec hypothesis (not a PoR mapping)

When all three operands are literal and fit in 8 bits, the census applies the CoK
LOAD_PIECES dispatch from `docs/engine/research/firstperson-wall-walk-cok.md` 3.3, with
`var_3 = operand 0`, `var_2 = operand 1`, `var_1 = operand 2`:

- `var_3 == 0x7F`: CoK loads WALLDEF block 0 into set 1 and loads nothing else. The
  spec document (`ecl-opcode-spec-for-asm.md`, LOAD_PIECES entry) reads the same value as
  the literal set id `0x7F`. The two sources disagree, and both are recorded in the basis.
- Otherwise the branch depends on memory bytes `0x4BE7` and `0x4BE8` at run time, which a
  static decode cannot read. Both branches are written out: the normal three-set branch and
  the two-set branch (which skips set 2). `0xFF` means reset in the normal branch and no-op
  in the two-set branch.

Every hypothesis carries `status: hypothesis-unverified-for-por`. It is not a verified
PoR WALLDEF mapping, and `tools/por_walls.py` bindings are unchanged.

---

## Coverage: why absence is not established

The existing walker stops at the first byte it cannot frame and keeps the rest as raw
data. Each block's walk therefore has a `stop` record (kind, offset, opcode, detail) and an
`unsupported_tail` record. A block with no decoded `0x37` is "absent" only when its walk
reached end-of-block (`load_pieces_status: absent-in-complete-walk`). A stopped walk is
`not-established-walk-incomplete`. The tail's count of `0x37` bytes is a raw byte count, not
an instruction, and is reported only as an indicator.

### Retail result (user-supplied DOS install, census run once, output under data/work)

Coverage on the 29 retail ECL blocks (8 archives):

| Framing | Complete walks | Stopped walks | `0x37` decoded | Blocks with `0x37` | Absence established | Tail bytes equal to `0x37` |
|---|---|---|---|---|---|---|
| conservative | 0 of 29 | 29 | 10 | 8 | 0 | 135 |
| spec-menus | 1 of 29 | 28 | 25 | 19 | 1 | 85 |

Stops are mostly the menu framings (`ambiguous-framing` at `0x15`/`0x2B`) under
conservative mode, and `unknown-opcode` at offsets such as `0xFF`, `0x4B`, `0xF5`, `0x63`
under spec-menus. The unknown-opcode stops mean the opcode table or the framing does not
yet describe PoR at those offsets. They are not proof of any block layout.

Every decoded `0x37` in this run has three literal operands (code `0x00`). Values include
`1,3,5`, `2,4,1`, `1,5,9`, `24,25,1`, `17,18,255`, and `127,127,127` (block 0 default under
the CoK rule). The values look like WALLDEF set ids, but that is a plausibility check, not
evidence of semantics.

The 35 framing-tagged records are in the decoded prefixes: 10 conservative and 25
spec-menus. They cover 25 unique archive/block/offset locations; records at matching
locations are kept once per framing and are not independent confirmations. An occurrence
is only trustworthy if the framing before it is correct, and that is not yet validated on
PoR. The operand-level follow-up, including raw arguments, candidate control flow and
block-local dataflow, is documented in [`por-loadpieces-trace.md`](por-loadpieces-trace.md).

---

## What evidence remains before slot-to-art binding

1. **PoR framing coverage.** A full, validated walk of each block is needed before absence
   can be claimed. The stops show the table or framing is incomplete for PoR: menu framing
   is unresolved, and several unknown opcodes appear. Next: a PoR-specific opcode table or
   a framing validator against the retail bytes.
2. **Runtime two-set flags.** The branch depends on memory `0x4BE7`/`0x4BE8` at each
   LOAD_PIECES. These are set by SAVE opcodes in the same block; the census does not
   read them.
3. **The `0x7F` meaning.** CoK says "block 0"; the spec says literal set id `0x7F`. A PoR
   check (for example against a WALLDEF archive that does or does not hold block 0) is
   needed.
4. **Area association.** Which ECL block runs for which GEO area, and in which order, is
   not established here. A `0x37` in a block is not yet tied to an area.
5. **WALLDEF block to 8X8D to art.** The WALLDEF block ids in these operands must be
   confirmed against the WALLDEF inventory (`tools/por_walls.py`), then mapped to 8X8D tile
   banks and to OpenUA wall art. No PoR tile to FRUA art conversion exists yet.

---

## Not claimed

- no WALLDEF block is bound to a PoR wall slot
- no change to `tools/por_walls.py` bindings
- no OpenUA or FRUA art, texture group or module is produced
- no reachability or route claim
- a `0x37` that is not decoded does not mean that no load occurs
- the linear walk is a framing hypothesis; only the prefix before a stop is decoded
- the spec-menus framing is a census result, not proof
- tail byte counts are raw bytes, not instructions

## Tests

`tests/test_por_loadpieces_census.py` (synthetic, no retail data needed): literal operand
preservation, the CoK hypothesis branches, non-literal and string operands (no text
written), stops with absence not established, the menu framing split, container and
non-ECL diagnostics, exit codes, determinism, path-free output, source files unchanged,
and refusals. One retail anchor runs only with `OPENUA_POR_INSTALL` set.
