# Pool of Radiance ECL opcode coverage table (M5 gate, table half)

**Status: COVERAGE TABLE (T12.9). `playable: false`, `runtime_verified: false`, `assigns_semantics: false`.** Counts from the decoder's linear walk of ECL1-8 under both framings, classified by `tools/por_opcode_coverage.py`. Real run: `data/work/por-opcode-coverage/run1` (run2 is byte-identical). All 6 internal checks pass (58 + 58 + 86 + 18 + 62 + 62 comparisons). Nothing was executed in OpenUA or in DOSBox-X.

> **"translated" means only that the converter emits FRUA message text from the instruction. It does NOT mean that the behaviour matches the original game.**

Command (run from the repo root, the install is read only):

```
python tools/por_opcode_coverage.py --install "G:/Games/Pool of Radiance" --out data/work/por-opcode-coverage/run1
```

Outputs: `opcode-coverage.json` (schema `openua.por-opcode-coverage` v1) and `opcode-coverage.md`. Counts, opcodes, offsets and hashes only; no payload bytes, no game strings.

## Classes

Every instruction the walk reaches goes into exactly one class (rules are also in the tool's output):

| Class | Rule |
|---|---|
| translated | The converter's own walk (`tools/por_ecl_to_frua_events.py`, `walk_framings`) emits a FRUA message candidate: PRINT (0x11) or PRINTCLEAR (0x12) whose first operand is an inline string. |
| observed-not-translated | The ledger row is observed (Semantics starts "observed" and Evidence cites a run) but nothing is emitted for this instruction. |
| unsupported | Decoder mnemonic present, no ledger observation, nothing emitted. Semantics unverified. |
| unknown | No mnemonic (ledger `?`). Zero for walked instructions: an unknown byte ends the walk and is counted as a walk stop. |

Denominators: class shares are **% of walked instructions** in the row. Uncovered bytes are **% of block body bytes** (block length minus the 22-byte header). Uncovered bytes are never counted as handled. The two framings are separate walks and must not be summed.

## Per-area table

Blocks: all 29 ECL TOC entries walked under both framings (none skipped). FRUA areas are the hypothesis ECL<n> = GEO<n> through `por_game_module` MODULE_TABLE.

### conservative

| Area | FRUA areas (hyp.) | Blocks | Instructions | Translated | Obs-not-tr | Unsupported | Unknown | Translated % instr | Unsupported % instr | Body bytes | Uncovered bytes (% body) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5, 6, 7 | 2 | 98 | 0 | 0 | 98 | 0 | 0.0% | 100.0% | 14162 | 13724 (96.9%) |
| 2 | 8, 9, 10 | 3 | 388 | 12 | 1 | 375 | 0 | 3.1% | 96.6% | 19528 | 16913 (86.6%) |
| 3 | 11, 12 | 4 | 393 | 21 | 1 | 371 | 0 | 5.3% | 94.4% | 24388 | 21449 (87.9%) |
| 4 | 13, 14, 15 | 3 | 695 | 49 | 0 | 646 | 0 | 7.1% | 92.9% | 19486 | 14368 (73.7%) |
| 5 | 16-20 | 5 | 208 | 15 | 0 | 193 | 0 | 7.2% | 92.8% | 27224 | 25963 (95.4%) |
| 6 | 21, 22, 23 | 4 | 445 | 32 | 0 | 413 | 0 | 7.2% | 92.8% | 24142 | 19895 (82.4%) |
| 7 | 24-27 | 4 | 351 | 9 | 0 | 342 | 0 | 2.6% | 97.4% | 23124 | 21039 (91.0%) |
| 8 | 28-33 | 4 | 367 | 15 | 1 | 351 | 0 | 4.1% | 95.6% | 23573 | 21169 (89.8%) |
| **all** | - | 29 | **2945** | **153** | **3** | **2789** | **0** | 5.2% | 94.7% | 175627 | 154520 (88.0%) |

### spec-menus

| Area | FRUA areas (hyp.) | Blocks | Instructions | Translated | Obs-not-tr | Unsupported | Unknown | Translated % instr | Unsupported % instr | Body bytes | Uncovered bytes (% body) |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 | 5, 6, 7 | 2 | 660 | 73 | 10 | 577 | 0 | 11.1% | 87.4% | 14162 | 7549 (53.3%) |
| 2 | 8, 9, 10 | 3 | 1889 | 178 | 4 | 1707 | 0 | 9.4% | 90.4% | 19528 | 562 (2.9%) |
| 3 | 11, 12 | 4 | 1726 | 164 | 5 | 1557 | 0 | 9.5% | 90.2% | 24388 | 5708 (23.4%) |
| 4 | 13, 14, 15 | 3 | 1493 | 146 | 5 | 1342 | 0 | 9.8% | 89.9% | 19486 | 5111 (26.2%) |
| 5 | 16-20 | 5 | 880 | 79 | 4 | 797 | 0 | 9.0% | 90.6% | 27224 | 19476 (71.5%) |
| 6 | 21, 22, 23 | 4 | 1826 | 206 | 14 | 1606 | 0 | 11.3% | 88.0% | 24142 | 176 (0.7%) |
| 7 | 24-27 | 4 | 900 | 47 | 10 | 843 | 0 | 5.2% | 93.7% | 23124 | 15932 (68.9%) |
| 8 | 28-33 | 4 | 1879 | 148 | 15 | 1716 | 0 | 7.9% | 91.3% | 23573 | 7458 (31.6%) |
| **all** | - | 29 | **11253** | **1041** | **67** | **10145** | **0** | 9.3% | 90.2% | 175627 | 61972 (35.3%) |

Walk stops (blocks): conservative: `ambiguous-framing` 25, `unknown-opcode` 4. spec-menus: `unknown-opcode` 26, `truncated-operand` 2, `end-of-block` 1. The unknown-opcode stop bytes under spec-menus include 0x49, 0x4B (x2), 0x63, 0x64, 0x6C and others that are not in the decoder table. Conservative stop bytes (blocks): 0x2B (22), 0x15 (3), and 0x80, 0x9D, 0xFF (one or two each, the unknown-opcode stops).

## M4 slice: ECL2 block 20 (FRUA area 10, hypothesis)

One block (TOC 2). Body 7657 bytes.

| Framing | Instructions | Translated | Obs-not-tr | Unsupported | Uncovered bytes | Stop |
|---|---:|---:|---:|---:|---:|---|
| conservative | 212 | 7 (3.3%) | 1 | 204 (96.2%) | 5928 (77.4%) | ambiguous-framing at 0x2B |
| spec-menus | 762 | 67 (8.8%) | 3 | 692 (90.8%) | 5 (0.1%) | truncated-operand at 0x06 |

Largest unsupported opcodes, spec-menus (692 unsupported instructions): SAVE 0x09 (124, 17.9%), COMPARE 0x03 (84, 12.1%), EXIT 0x00 (64, 9.2%), GOTO 0x01 (62, 9.0%), IF_EQ 0x16 (41, 5.9%), GOSUB 0x02 (41, 5.9%), LOAD_MONSTER 0x0B (31, 4.5%), ON_GOTO 0x25 (20, 2.9%). The top six are 60% of the unsupported instructions. Translated: PRINTCLEAR 0x12 (62 instructions, all translated) and PRINT 0x11 (5). Observed-not-translated: PRINT 0x11 (3), which the ledger marks observed but which has no inline string in these walks.

Under conservative the walk stops at 0x2B on this block, so only 212 instructions are reached, and the M4 slice's 5928-byte gap is the walk's stop, not an opcode class.

## ECL1 block 18 (FRUA area 5, hypothesis)

One block (TOC 0). Body 6528 bytes.

| Framing | Instructions | Translated | Obs-not-tr | Unsupported | Uncovered bytes | Stop |
|---|---:|---:|---:|---:|---:|---|
| conservative | 67 | 0 | 0 | 67 (100%) | 6238 (95.6%) | ambiguous-framing at 0x15 |
| spec-menus | 629 | 73 (11.6%) | 10 | 546 (86.8%) | 63 (1.0%) | unknown-opcode at 0xFF |

Largest unsupported, spec-menus (546): GOTO 0x01 (87, 15.9%), SAVE 0x09 (83, 15.2%), COMPARE 0x03 (72, 13.2%), GOSUB 0x02 (38, 7.0%), IF_EQ 0x16 (30, 5.5%), EXIT 0x00 (29, 5.3%). Translated: PRINTCLEAR 0x12 (55), PRINT 0x11 (18). Observed-not-translated (10): VERTICAL_MENU 0x15 (6, the observed menu under spec-menus), PRINT 0x11 (3) and PRINTCLEAR 0x12 (1), both without an inline string.

## Checks (`run1`)

| Check | Result | What it compares |
|---|---|---|
| block-class-sums | pass (58) | per-block class counts = walked instructions |
| converter-agreement | pass (58) | this walk = the converter's own walk (instructions and translated count); decoded <= body |
| translated-only-text-opcodes | pass (86) | translated only for 0x11 / 0x12 |
| census-totals | pass (18) | blocks, instructions, stop reasons, body and decoded bytes, and every opcode count = `build_census` (both framings, all and per area) |
| ledger-covers-walk | pass (62) | every walked opcode has a ledger row |
| ledger-mnemonics | pass (62) | ledger mnemonic = decoder table name |

## Established

- The counts above are what the decoder's linear walk (from byte 22) reaches in the retail ECL1-8 archives. They agree with `tools/por_ecl_opcode_census.py` in every framing and area, opcode by opcode.
- Under the converter's own rule, 153 (conservative) and 1041 (spec-menus) instructions are translated candidates. These are PRINT/PRINTCLEAR inline strings only, and only the converter's text is claimed.
- 88.0% (conservative) and 35.3% (spec-menus) of body bytes are not covered by the walk. These are reported as uncovered, not as handled.
- The `unknown` class is zero in every row: the decoder's table has a name for every byte it walks. Unknown bytes appear as walk stops (table above).
- The output is deterministic: two real runs are byte-identical.

## Not established

- Any opcode's semantics. Every mnemonic is the decoder's GoldBox-derived name (ledger rule). "Unsupported" means "no observation, nothing emitted", not "does nothing".
- That "translated" matches the original. The converter emits text; nothing shows the text plays at the right time or place.
- That the walks are the code the game executes. Walks are linear, and both framings are hypotheses. Under spec-menus, 26 of 29 walks stop on a byte outside the table, so spec-menus counts are not established either.
- The FRUA area labels (ECL<n> = GEO<n>, block id to area). These are hypotheses from the converter's gate note.
- Anything about runtime. `runtime_verified: false`; no DOSBox-X or emulator run was made.

## Next step for M5 (proposal)

The M4 slice's unsupported instructions are dominated by control flow and state: SAVE (0x09), COMPARE (0x03), EXIT (0x00), GOTO (0x01), GOSUB (0x02), IF_EQ (0x16), and ON_GOTO (0x25). Together with the IF_* family these are about 60% of the unsupported instructions (spec-menus). They are the ones that decide WHEN a message plays, so they are the first candidates for a runtime observation (a GameLink trace of dispatch on a cell whose event takes that jump), following the "what would verify each group" list in the ledger. Until one of them has a cited observation, the M4 slice can only use the translated PRINT/PRINTCLEAR candidates, and only as observed text. The next concrete step is a dispatch trace for GOTO/COMPARE/IF_EQ on the ECL2 block 20 cells, then promoting those rows in the ledger with a cited run.

Hypothesis, not tested: the spec-menus framing reads more of block 20 (762 instructions against 212, and 62 PRINTCLEAR against 6), but its extra 550 instructions rest on the unproven menu framing. Conservative stops at 0x2B on this block; spec-menus stops at a truncated operand at 0x06.
