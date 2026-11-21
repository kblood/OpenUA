# Pool of Radiance LOAD_PIECES (0x37) operand trace: status and evidence
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: TRACE-ONLY. `playable: false`.** `tools/por_loadpieces_trace.py` annotates each
opcode `0x37` that the existing ECL framing decoder (`tools/por_ecl.py`) reaches in
`ECL1.DAX` through `ECL8.DAX`. For each one it records the raw bytes, the operand kinds and
values, the control-flow predecessors, and a block-local dataflow pass. It does not bind any
`WALLDEF` block to a set or a wall, does not change `tools/por_walls.py`, does not emit a
module, and does not state any PoR semantic.

It extends the census (`docs/por-loadpieces-census.md`). The census answers *where* a 0x37
is decoded. This trace answers *what its arguments can and cannot be resolved to*, and
which evidence is still missing.

---

## Usage

```sh
# GOG-style install, read-only; output under data/ (git-ignored)
python3 tools/por_loadpieces_trace.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-loadpieces-trace/retail

# optional: a user-supplied base for jump targets (default is a per-block candidate)
python3 tools/por_loadpieces_trace.py --install PATH -o OUT --vbase 0x98FE
```

Outputs in `OUT`: `por_loadpieces_trace.json` (schema `openua.por-loadpieces-trace`, version 1)
and `por_loadpieces_trace_report.md`. Output is deterministic, has no timestamps and no
absolute paths, never includes string text (string operands keep length and SHA-256 only),
and is refused inside the source or inside the repository outside `data/`.

Exit codes: `0` trace written, every archive present and every block decoded; `1` trace
written with diagnostics (absent archive, container, RLE or header error); `2` named refusal
(bad install, bad `--vbase`, unsafe output).

---

## Method

1. **Decode.** Every ECL block is decoded with the existing DAX, RLE and header code, then
   walked in **both** framings, `conservative` and `spec-menus`. The two are reported side by
   side. They are never merged, and neither is chosen by coverage.
2. **Operands.** Each operand gets a kind (see below). A literal (code `0x00` or `0x02`) is
   *resolved* under the framing that decoded it. A memory reference is not resolved.
3. **Base.** Jump targets are vaddrs and need a base (`offset = vaddr - base`). The tool
   uses one of two bases, and labels which one:
   - `user-supplied`: `--vbase`, applied to every block;
   - `candidate:header-slot0-minus-22`: per block, header slot 0 minus 22. This is the
     "best fit" from `docs/por-ecl-decoder.md`. It is a candidate, not proof.
   Nothing that depends on the base is `resolved`.
4. **Control-flow graph.** Nodes are decoded instruction starts. Edges are resolved jump
   targets plus fall-through (`GOTO`, `EXIT` and `RETURN` do not fall through). Entries are
   offset 22 and every header slot that lands on an instruction start.
5. **Dominance.** A write dominates the 0x37 when every path from an entry to the 0x37
   passes through it. Dominance is computed only when:
   - there is a base;
   - every header slot resolves to an instruction start;
   - the 0x37 is reachable on resolved edges;
   - no unresolved edge (indirect, out-of-block, undecoded-tail or mid-instruction target)
     starts at a reachable instruction.
   Otherwise the status names the reason, and no dominance is claimed. For a stopped walk,
   dominance covers the decoded prefix only (`decoded-prefix-paths-only`); the undecoded
   tail is not modelled.
6. **Writes.** Every memory write in the prefix is listed with its destination (`addrOf` of
   the destination operand, per the spec's IMPLEMENTED rows). Only a `SAVE` of a literal
   operand gets a value. Arithmetic and other writers get `not-evaluated`.

### Operand kinds

| Code | Kind | Meaning used here |
|---|---|---|
| `0x00` | `literal-imm8` | value = high (spec 2.2) |
| `0x02` | `literal-imm16` | value = word |
| `0x01`, `0x03` | `memory-ref-3byte` | rvalue dereferences `memory[word]` (spec 2.3) |
| `0x7F` | `memory-ref-2byte` | rvalue dereferences `memory[high]` (spec 2.2 reading; not checked on PoR) |
| `0x81` | `runtime-pointer` | value = word, not dereferenced |
| `0x80` | `string` | length and SHA-256 only |
| other | `unknown-code` | not interpreted |

### Output fields, per occurrence

- **`resolved`**: offset, length, raw bytes (strings masked), operands with role
  (`set1_var3` = operand 0, `set2_var2` = 1, `set3_var1` = 2, the CoK order), and
  `literal_set_arguments`. This is decoded bytes under one framing, not a dataflow result.
- **`candidate`**: `set_arguments_from_dataflow` (a memory operand's value only when exactly
  one literal writer dominates it), `walldef_block_id_presence` (a TOC check), the CoK branch
  reading (labelled hypothesis, copied from the census), `control_flow`
  (fall-through predecessor with its raw bytes and operand kinds; jump predecessors; CFG
  status; any preceding `LOAD_FILES`), and `dataflow` (status, dominating and
  non-dominating writes, and a CoK-address coincidence check).
- **`unknown`**: the evidence still missing for this occurrence, as a list of sentences.

The summary block counts records only. It makes no semantic claim.

---

## Retail result (read-only, one run; `data/work/por-loadpieces-trace/retail`)

Sources, SHA-256 checked before and after the run and unchanged for all 24 archives
(`ECL1-8`, `WALLDEF1-8`, `GEO1-8`). Same hashes as `docs/por-loadpieces-census.md`.

| Item | Result |
|---|---|
| Occurrences traced | 35: 10 `conservative`, 25 `spec-menus` |
| Keys vs census | identical (archive, TOC, block, framing, offset): 35 of 35 |
| Diagnostics | 0 |
| Set arguments literal | 35 of 35 (every operand is code `0x00`) |
| Walks | 58 (29 blocks x 2 framings): 30 `unknown-opcode`, 25 `ambiguous-framing`, 2 `truncated-operand`, 1 `end-of-block` |
| Dominance computed | 7 of 35, all `spec-menus` (none `conservative`) |
| Dominance not computed | 15 unresolved header entry, 8 unresolved edge reachable from an entry, 5 unreachable on resolved edges |
| Jump predecessors | 1 (ECL6 #1, `spec-menus`, 0x37 at 7625, from a GOTO at 7593) |
| Fall-through predecessor | `LOAD_FILES` 27 (19 `spec-menus`, 8 `conservative`); `SAVE` 3; `GOSUB` 3; none at offset 22 for 2 |
| `LOAD_FILES` arg0 literal | 26 of 27 records have a literal arg0 (ECL5 #3 is a memory reference) |
| arg0 equal to the enclosing ECL block id | 19 records |
| arg0 present as a GEO TOC id | 26 records |

### Dominance computed (the only occurrences with a dataflow claim)

| Archive, block | Framing | Offset | Dominating writes (offset: dest = value) |
|---|---|---|---|
| ECL2 #20 | spec-menus | 404 | 359: 0x49FB = 0; 365: 0x6E7D = 11; 378: 0x6E7D = 8; 384: 0x49FD = not literal; 391: 0x49FE = 9 |
| ECL3 #8 | spec-menus | 271 | none |
| ECL3 #11 | spec-menus | 289 | none |
| ECL6 #1 | spec-menus | 7625 | none (one jump predecessor) |
| ECL8 #29 | spec-menus | 883 | 844: 0x49FB = 0 |
| ECL8 #29 | spec-menus | 2419 | 293: 0x4A1A = 0; 302: 0x6E82 = not literal; 311: 0x6E79 = 0; 317: 0x6E7A = 2; 323: 0x9800 = not literal; 2254: 0x4ADB = 2; 2369: 0x4A10 = 0 |
| ECL8 #29 | spec-menus | 5560 | seven writes, similar to 2419 |

These dominating writes are candidates for flag-setting. None is shown to be the PoR two-set
flag. No set argument of these occurrences is a memory reference, so no dataflow value is
used for any set.

---

## Findings

### 1. Every retail set argument is a literal, so no dataflow is needed for them

All 35 occurrences carry three code-`0x00` operands, so the set ids are decoded bytes under
their framing. Nothing in the retail data requires a variable to be traced to get a set id.
The open question is not the value of the operands but whether the value is a WALLDEF block
id, and which archive holds it.

### 2. Literal set ids are not all WALLDEF TOC ids

Checking the eight `WALLDEF<n>.DAX` TOCs (block ids only, nothing decoded), four literal
values appear in no archive:

| Value | Occurrences (archive, block, framing, set role) | Plausible reading (candidate only) |
|---|---|---|
| 127 (0x7F) | ECL3 #0 (spec), #8 (both), #11 (spec): 12 set arguments | CoK reads 0x7F as block 0. `WALLDEF3` holds block 0, the only archive that does. The spec reads 0x7F as a literal id. Neither is verified. |
| 255 (0xFF) | ECL8 #13 (both), set 3 | CoK reads 0xFF as reset. Not verified for PoR. |
| 22 | ECL4 #10 (both), set 2 | none established |
| 25 | ECL5 #3, #4, #6 (spec), set 2 | none established |

The other values appear in at least one archive, so the check does not exclude them. This
is presence in a TOC, not a binding. Which archive holds which set is still unknown.

### 3. The control-flow graph is the bottleneck, not the operand decode

Under the candidate base, the CFG is complete for only 3 of 58 walks (ECL3 #8 spec, ECL6 #1
spec, ECL6 #19 spec). The gaps are:

- **Header slots not on instruction starts** (15 occurrences). For example ECL1 #18 slot 2
  is at offset -143, outside the block, so the candidate base is wrong for that block, or
  the slot is not an entry in the same sense. ECL3 #0 slot 4 at 500 is not a start.
- **Unresolved edges from reachable instructions** (8 occurrences). Some targets are in the
  undecoded tail, and some are indirect literals (`0x00`, which the decoder treats as
  unknown targets). ECL8 #29 spec 5560 is blocked only by a reachable edge at 5624.
- **Unreachable occurrences** (5). ECL4 #21 at 782 (both framings) and ECL8 #29 at 868 (both
  framings) and at 1685 (spec) are reached only through fall-through from a GOSUB or other
  instruction that the known edges do not reach.

Under the candidate base, the header slots of ECL2 #20 do land on instruction starts. That is
consistent with `docs/por-ecl-decoder.md` (base 0x98FE). But ECL2 #20 is the only block with a
clean prefix, and its `spec-menus` walk still stops at a truncated operand (7674) with one
indirect edge (7657) and one out-of-block jump (7653). Those are reported, not hidden.

### 4. The two-set flags are not established and are not at the CoK addresses

The CoK branch reads two flag bytes, `0x4BE7` and `0x4BE8`, set by SAVE before a LOAD_PIECES.
This is a CoK fact. For PoR, neither the addresses nor the values are established. The
trace checks whether any decoded prefix writes to `0x4BE7` or `0x4BE8`: none does (0 hits).
That check is weak. A 2-byte destination can only name an address below 256, and 0x4BE7
requires a 3-byte operand. A zero count means only that no decoded prefix names these
addresses. The check is not evidence against a PoR flag at another address.

Literal SAVEs that dominate an occurrence (for example ECL2 #20 at 404) are the candidate
set of flag writers for a future test. None is the flag.

### 5. Preceding LOAD_FILES: a pattern to verify, not an area binding

In 27 records the fall-through predecessor is `LOAD_FILES` (0x21). In CoK, its first operand is
a GEO map id (`docs/engine/research/firstperson-wall-walk-cok.md`). In PoR, 19 of these
records have an arg0 equal to the enclosing ECL block id, and 26 have an arg0 that is a GEO TOC
id. But ECL8 #29 at 883 and 5560 follow `LOAD_FILES` arg0 = 32, not 29, and ECL8 #16 at 1134
follows arg0 = 30. So "arg0 equals block id" is not a rule.

The tool reports this as an observation, with the summary's reading: a pattern to verify, not an
area binding. It does not use the GEO archive to pick an area, which the user asked us not
to do.

### 6. Both framings still disagree, and neither is validated

The `conservative` framing stops at the first `0x15` or `0x2B` in every block (25 walks), so
its dominance is never computed. The `spec-menus` framing decodes further but stops at
opcodes outside the table (`0xFF`, `0x4B`, `0xF5`, and others). Each 0x37 record is valid
only if the bytes before it are framed correctly. That is not validated on PoR, and the
trace does not choose a framing.

---

## Remaining blockers (exact missing evidence)

1. **Framing before each 0x37.** A PoR-specific validator, or a semantic test on a block whose
   menus must parse exactly. Without it, a dominance claim rests on an unvalidated prefix.
2. **Base per block.** A rule the tool can state and test on every block's header slots and
   jump targets (the `0x98FE` fit covers ECL2 #20 only, not the others). Until then most
   occurrences have `unresolved header entry` or `unresolved edge` status.
3. **Undecoded tails.** The unknown opcodes (`0xFF`, `0x4B`, `0xF5`, ...). Their meaning, or a
   proof that they are data, would turn `decoded-prefix-paths-only` into a complete walk.
4. **PoR flag addresses and values.** A test that finds which memory the two-set branch reads,
   from a block that SAVEs it, or from a runtime trace. CoK's `0x4BE7/0x4BE8` cannot be assumed.
5. **Set-to-archive binding.** Which `WALLDEF<n>.DAX` each set uses, from a source other than
   the census (the four absent values in finding 2 are a first test).
6. **Block-entry memory.** The values in memory when each block starts, including those written
   by `NEWECL` chains and `GOSUB` from other blocks.
7. **LOAD_FILES meaning on PoR.** Whether arg0 is a GEO id on PoR, and how it relates to the ECL
   block id (finding 5).

---

## GoldBox evidence (title-matched, read-only)

Consulted read-only from the GoldBox research repository's `docs/engine/research` directory. Only Pool of Radiance (PoR)
sources are cited here. Nothing in this section is a retail trace of the ECL/DAX files under
analysis, and nothing here changes the results above.

Sources that apply to PoR:

- `pool-ecl-dispatch-map.md`: the PoR dispatcher is at `GAME.OVR:0x3c73`, the operand parser at
  `GAME.OVR:0x74d3`, and the `0x37` handler at `0x19ba`. The table lists the opcodes PoR
  dispatches from `0x00` through `0x3d`, and `0x37` is among them. The file's claim boundary
  says handler semantics still need Pool behaviour or runtime evidence. The `0x37` handler
  address does not establish LOAD_PIECES operand meaning.
- `pool-operand-parser-cs-ip-confirmed-20260722.json`: live DOSBox-X confirmation that the PoR
  operand parser sits at `GAME.OVR:0x74D3` (`30CF:0000`), across the proven natural-route input
  sequence. Its `claim_boundary` excludes `search_location`'s branch (`0x9F13`), `COMBAT`
  (`0xA0B3`) and resume. Those are outside what this trace can use.
- `ecl-census-reachability.md`, the PoR row: 29 blocks, shallow desync 1, deep desync 1. This
  is a census of reachability over the PoR ECL blocks, not a decode of `0x37` operands.

Sources that are retracted or do not apply:

- The round-32 `0x37 -> {wordSet: 2}` override is **retracted and was never shipped**. The
  census document reproduces it only as a test-local clone against Treasures blocks. It is not
  PoR evidence, and this trace does not use it to choose a `0x37` operand width. Under the
  current evidence, `0x37` operand width on PoR is unresolved.
- `ecl-skip-path-opcode-bound.md` carries a retracted header and a `CORRECTED 2026-09-10`
  section. Those sections concern the skip path and runtime memory, and the document's title
  scope was not checked for PoR. It is not cited for any PoR claim here.
- `ecl-deep-desync-triage.md`: the EclDump oracle (Bar B) is marked **VOID**, because its own
  opcode table has the same `0x00..0x40` ceiling. The `0x41` opcode fix is measured against
  CoK, Secret and DoK. It does not apply to PoR, and the PoR census row is the only PoR entry
  used above.

Excluded as PoR evidence: Pools of Darkness (`pools-ecl-dispatch-map.md`; its `0x37` wordSet
2-vs-3 comparison is a different title), CoK (including the `0x4BE7/0x4BE8` flag addresses in
`firstperson-wall-walk-cok.md`), DoK, Treasures, Secret, NWN and DQK.

Effect on the blockers above: the GoldBox sources confirm the PoR `0x37` dispatch location and
the PoR operand-parser identity. They do not supply the `0x37` operand width, the PoR flag
addresses (blocker 4), or the LOAD_FILES meaning (blocker 7). Those stay open.

---

## Tests

`tests/test_por_loadpieces_trace.py` (synthetic, no retail data): literal and word-literal
operands in both framings, `0x7F` addresses from the high byte, fall-through and
unreachable-after-GOTO, jump predecessor under the candidate base, the user `--vbase` override,
a dominating SAVE, a bypassable SAVE (ON_GOTO), an unresolved edge blocking dominance, an
unresolved header slot, a labelled tail scope, WALLDEF and GEO presence, the CoK hypothesis,
reconciliation with census keys, determinism, path-free output, source hashes unchanged,
output guards, bad `--vbase`, missing archives (exit 1), and string masking. One retail
anchor test runs only with `OPENUA_POR_INSTALL` set.

Local result: 20 tests pass and 1 is skipped (the retail anchor). Together with the census and
ECL decoder tests, 70 pass and 3 are skipped.

---

## Not claimed

- no WALLDEF block is bound to a set or to a PoR wall slot; `tools/por_walls.py` is unchanged
- no module, no FRUA equivalence, no reachability or route claim
- a literal set argument is decoded bytes under a framing, not a verified WALLDEF id
- the candidate base is not a vbase, and control flow and dominance under it are candidates
- dominance is over the decoded prefix only; undecoded tails are not modelled
- the PoR two-set flag addresses and values are not established; CoK 0x4BE7/0x4BE8 are not assumed
- block-entry memory is unknown
- a value of 127 or 255 is not read as a sentinel for PoR
- the `LOAD_FILES` / block-id pattern is an observation to verify, not an area binding
- a decoded 0x37 is not proof that a load happens in play

---

## Source files

- `tools/por_loadpieces_trace.py` (this slice)
- `tests/test_por_loadpieces_trace.py` (synthetic tests; retail anchor opt-in)
- `docs/por-loadpieces-trace.md` (this file)
- Reused: `tools/por_ecl.py` (decoder), `tools/por_loadpieces_census.py` (census keys and
  CoK hypothesis), `tools/por_walls.py` (archive lookup), `tools/por_convert.py` (output guard)
- GoldBox read-only references: `docs/engine/research/ecl-opcode-spec-for-asm.md` (sections
  2.2, 2.3, 4.7), `docs/engine/research/firstperson-wall-walk-cok.md` section 3.3
