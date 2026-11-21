# Pool of Radiance ECL opcode evidence ledger

**Status: LEDGER (evidence ledger skeleton) for the ECL opcode census. `playable: false`.** Date 2026-11-20. Source census: `data/work/por-ecl-opcodes/opcode-census.json` (and `.md`), produced by `tools/por_ecl_opcode_census.py`. This ledger assigns no meaning to any opcode.

## How to read it

- One row per opcode the census saw under either framing (62 rows). The two count columns are the census instruction counts in the `all` scope, copied from the JSON. `Blocks` is `c:` (conservative) and `s:` (spec-menus) block counts.
- `Decoder mnemonic` is the name in the decoder's opcode table (`tools/por_ecl.py`, GoldBox-derived). `?` means the table has no name. A name is not an established meaning.
- `Framing-dependent` is yes when the opcode is seen only under the `spec-menus` framing, which is unproven.
- `Operand shape` is the decoder's own classification (fixed operand count, and the operand position of the count where the decoder has one), followed by the operand slot classes the walk saw.
- **Rule:** an opcode's `Semantics` cell stays `unverified` unless a runtime trace or observation is cited in its `Evidence` cell, naming the run folder and the cell or trace. Until then the row makes no claim about what the game does with the opcode.
- The operand-code table is separate. Byte `0x80` is an inline-string operand code, not an opcode, so it is not one of the rows above.

## Opcode table

| Opcode | Decoder mnemonic | Count conservative | Count spec-menus | Blocks | Framing-dependent | Operand shape | Semantics | Evidence | Notes |
|---|---|---:|---:|---|---|---|---|---|---|
| 0x00 | EXIT | 209 | 856 | c:21 / s:28 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x01 | GOTO | 297 | 1168 | c:28 / s:29 | no | 1 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x02 | GOSUB | 139 | 580 | c:21 / s:27 | no | 1 fixed, no count; slots seen: string, three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x03 | COMPARE | 413 | 1135 | c:26 / s:28 | no | 2 fixed, no count; slots seen: string, three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x04 | ADD | 107 | 261 | c:23 / s:28 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x05 | SUBTRACT | 35 | 73 | c:12 / s:21 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x06 | DIVIDE | 10 | 30 | c:5 / s:13 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x07 | MULTIPLY | 7 | 13 | c:5 / s:10 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x08 | RANDOM | 25 | 102 | c:15 / s:23 | no | 2 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x09 | SAVE | 498 | 1671 | c:27 / s:29 | no | 2 fixed, no count; slots seen: string, three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x0A | LOAD_CHARACTER | 6 | 24 | c:3 / s:9 | no | 1 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x0B | LOAD_MONSTER | 29 | 226 | c:6 / s:21 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x0C | SETUP_MONSTER | 26 | 131 | c:12 / s:22 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x0D | APPROACH | 15 | 79 | c:7 / s:19 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x0E | PICTURE | 13 | 97 | c:11 / s:19 | no | 1 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x0F | INPUT_NUMBER | 1 | 3 | c:1 / s:3 | no | 2 fixed, no count; slots seen: three-byte, two-byte | unverified |  | conservative: one block only; name is from the decoder table (GoldBox-derived), unverified |
| 0x10 | INPUT_STRING | 0 | 9 | c:0 / s:5 | yes | 2 fixed, no count; slots seen: three-byte, two-byte | unverified |  | seen only under spec-menus; name is from the decoder table (GoldBox-derived), unverified |
| 0x11 | PRINT | 29 | 197 | c:15 / s:22 | no | 1 fixed, no count; slots seen: string, three-byte, two-byte | observed owning an on-screen string (1 string) | `data/work/por-ecl-context-reload12/string-context.md` (from `data/work/por-text/gate-reload12`, 22 strings): owns "(WHAT DO YOU DO?)" under spec-menus framing | owns an inline string that was seen on screen; that is not proof of what the opcode does; name is from the decoder table (GoldBox-derived), unverified |
| 0x12 | PRINTCLEAR | 127 | 900 | c:23 / s:26 | no | 1 fixed, no count; slots seen: string, three-byte | observed owning on-screen strings (20 strings) | `data/work/por-ecl-context-reload12/string-context.md` (from `data/work/por-text/gate-reload12`): owns 20 of the 22 matched strings under spec-menus (4 also reached under conservative framing) | owns inline strings that were seen on screen; that is not proof of what the opcode does; name is from the decoder table (GoldBox-derived), unverified |
| 0x13 | RETURN | 128 | 333 | c:18 / s:24 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x14 | COMPARE_AND | 21 | 45 | c:13 / s:20 | no | 4 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x15 | VERTICAL_MENU | 0 | 11 | c:0 / s:5 | yes | conservative walk stops (ambiguous-framing); spec-menus 3 fixed, count at operand 2; slots seen: string, three-byte, two-byte | observed owning on-screen strings under spec-menus only (4 strings, 1 block) | `data/work/por-text/ctx-geo1-18/string-context.md` (from `data/work/por-text/gate-geo1-18-ecl1`, 2026-11-20 live run with an embedded ECL1/18 body): owns "THE PLAZA AHEAD IS CROWDED WITH MONSTERS...", "STRIDE BOLDLY FORWARD!", "DISGUISE PARTY AS MONSTERS.", "SNEAK, REMAINING UNSEEN" (all at @312); the conservative walk stops at 312. First runtime-side support for the spec-menus framing; one block, so not a proof of the framing or of the menu semantics | seen only under spec-menus; conservative walks stop at this opcode; name is from the decoder table (GoldBox-derived), unverified |
| 0x16 | IF_EQ | 184 | 488 | c:26 / s:28 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x17 | IF_NE | 109 | 391 | c:24 / s:26 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x18 | IF_LT | 48 | 132 | c:15 / s:21 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x19 | IF_GT | 59 | 214 | c:15 / s:23 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x1A | IF_LE | 6 | 23 | c:5 / s:10 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x1B | IF_GE | 41 | 108 | c:15 / s:23 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x1C | CLEARMONSTERS | 17 | 165 | c:5 / s:20 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x1D | PARTYSTRENGTH | 4 | 15 | c:3 / s:10 | no | 1 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x1E | CHECKPARTY | 0 | 5 | c:0 / s:4 | yes | 6 fixed, no count; slots seen: three-byte, two-byte | unverified |  | seen only under spec-menus; name is from the decoder table (GoldBox-derived), unverified |
| 0x1F | UNKNOWN_1F | 0 | 1 | c:0 / s:1 | yes | 2 fixed, no count; slots seen: three-byte, two-byte | unverified |  | seen only under spec-menus; spec-menus: one block only; decoder table comment: no known semantics; name is from the decoder table (GoldBox-derived), unverified |
| 0x20 | NEWECL | 25 | 68 | c:16 / s:25 | no | 1 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x21 | LOAD_FILES | 13 | 42 | c:10 / s:25 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x22 | PARTY_SURPRISE | 6 | 15 | c:6 / s:12 | no | 2 fixed, no count; slots seen: three-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x23 | SURPRISE | 6 | 15 | c:6 / s:12 | no | 4 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x24 | COMBAT | 17 | 162 | c:5 / s:20 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x25 | ON_GOTO | 41 | 281 | c:15 / s:25 | no | 2 fixed, count at operand 1; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x26 | ON_GOSUB | 11 | 23 | c:8 / s:11 | no | 2 fixed, count at operand 1; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x27 | TREASURE | 2 | 49 | c:1 / s:14 | no | 8 fixed, no count; slots seen: three-byte, two-byte | unverified |  | conservative: one block only; name is from the decoder table (GoldBox-derived), unverified |
| 0x28 | ROB | 0 | 11 | c:0 / s:7 | yes | 3 fixed, no count; slots seen: two-byte | unverified |  | seen only under spec-menus; name is from the decoder table (GoldBox-derived), unverified |
| 0x29 | ENCOUNTER_MENU | 6 | 46 | c:2 / s:13 | no | 14 fixed, no count; slots seen: string, three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x2A | GETTABLE | 64 | 182 | c:15 / s:21 | no | 3 fixed, no count; slots seen: three-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x2B | HORIZONTAL_MENU | 0 | 149 | c:0 / s:25 | yes | conservative walk stops (ambiguous-framing); spec-menus 2 fixed, count at operand 1; slots seen: string, three-byte, two-byte | unverified |  | seen only under spec-menus; conservative walks stop at this opcode; name is from the decoder table (GoldBox-derived), unverified |
| 0x2C | PARLAY | 0 | 25 | c:0 / s:12 | yes | 6 fixed, no count; slots seen: three-byte, two-byte | unverified |  | seen only under spec-menus; name is from the decoder table (GoldBox-derived), unverified |
| 0x2D | CALL | 33 | 131 | c:17 / s:27 | no | 1 fixed, no count; slots seen: three-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x2E | DAMAGE | 4 | 26 | c:2 / s:9 | no | 5 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x2F | AND | 45 | 190 | c:20 / s:26 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x30 | OR | 4 | 99 | c:4 / s:14 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x31 | SPRITE_OFF | 6 | 35 | c:4 / s:19 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x32 | FIND_ITEM | 1 | 3 | c:1 / s:3 | no | 1 fixed, no count; slots seen: two-byte | unverified |  | conservative: one block only; name is from the decoder table (GoldBox-derived), unverified |
| 0x33 | PRINT_RETURN | 2 | 9 | c:1 / s:3 | no | 0 fixed, no count | unverified |  | conservative: one block only; name is from the decoder table (GoldBox-derived), unverified |
| 0x34 | ECL_CLOCK | 1 | 1 | c:1 / s:1 | no | 2 fixed, no count; slots seen: three-byte, two-byte | unverified |  | conservative: one block only; spec-menus: one block only; name is from the decoder table (GoldBox-derived), unverified |
| 0x35 | SAVE_TABLE | 5 | 17 | c:3 / s:6 | no | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x36 | ADD_NPC | 0 | 6 | c:0 / s:6 | yes | 1 fixed, no count; slots seen: three-byte, two-byte | unverified |  | seen only under spec-menus; name is from the decoder table (GoldBox-derived), unverified |
| 0x37 | LOAD_PIECES | 10 | 25 | c:8 / s:19 | no | 3 fixed, no count; slots seen: two-byte | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x38 | PROGRAM | 0 | 1 | c:0 / s:1 | yes | 1 fixed, no count; slots seen: two-byte | unverified |  | seen only under spec-menus; spec-menus: one block only; name is from the decoder table (GoldBox-derived), unverified |
| 0x39 | WHO | 0 | 5 | c:0 / s:4 | yes | 1 fixed, no count; slots seen: string, two-byte | unverified |  | seen only under spec-menus; name is from the decoder table (GoldBox-derived), unverified |
| 0x3A | DELAY | 33 | 117 | c:14 / s:19 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |
| 0x3B | SPELL | 0 | 1 | c:0 / s:1 | yes | 3 fixed, no count; slots seen: three-byte, two-byte | unverified |  | seen only under spec-menus; spec-menus: one block only; name is from the decoder table (GoldBox-derived), unverified |
| 0x3C | PROTECTION | 3 | 6 | c:1 / s:2 | no | 1 fixed, no count; slots seen: three-byte | unverified |  | conservative: one block only; name is from the decoder table (GoldBox-derived), unverified |
| 0x3D | CLEAR_BOX | 4 | 27 | c:4 / s:4 | no | 0 fixed, no count | unverified |  | name is from the decoder table (GoldBox-derived), unverified |

Decoder-table names with no census row (never seen in either framing): 0x3E DUMP, 0x3F FIND_SPECIAL, 0x40 DESTROY_ITEMS.

## Operand codes (not opcodes)

| Operand code | Role | Semantics | Evidence | Notes |
|---|---|---|---|---|
| 0x80 | inline string operand (decoder `STRING_CODE`; the high byte is the packed byte count) | observed on screen (1 string) | data/work/por-survey/ev-full/textdiff1.json and .md, cell `ev-full#1` (x 7, y 0, facing 0; GEO2.DAX/20 mapped to ECL2.DAX/20; operand offset 7620; 6-bit zero-skip codec; `spec-menus-only`); data/work/por-text/gate-evfull/text-gate.json; docs/por-conversion-plan.md, progress log entry 'T3.1a live: first event text matched' | One on-screen line matched byte for byte against a decoded payload of block 20. The same cell's diff also matched a second exact string (a continue prompt), so the cell holds 2 distinct exact strings; the label counts the one line the plan cites. The text is not reproduced here. The codec is a hypothesis and the text gate is `gate-not-met` (2 of 20 distinct strings, 1 of 5 cells). The match uses the `spec-menus` framing. The census does not show that the game reaches this payload. |

Census: under spec-menus, the `string 0x80` operand class appears in the operand slots of 9 opcodes (0x12 (893), 0x2B (346), 0x11 (148), 0x29 (130), 0x09 (80), 0x15 (49)). Separately, the byte 0x80 at an opcode position stops the walk in 2 conservative and 3 spec-menus blocks (see Walk-stop reasons).

## Walk-stop reasons

Copied from the census. Under spec-menus, 26 of 29 walks stop on a byte that is not in the opcode table, so the spec-menus counts are not established.

| Stop reason | conservative | spec-menus |
|---|---:|---:|
| ambiguous-framing | 25 | 0 |
| end-of-block | 0 | 1 |
| truncated-operand | 0 | 2 |
| unknown-opcode | 4 | 26 |

Stop bytes (the byte found at the stop position, with its walk count):

| Stop byte | conservative | spec-menus |
|---|---:|---:|
| 0x06 | 0 | 1 |
| 0x08 | 0 | 1 |
| 0x15 | 3 | 0 |
| 0x2B | 22 | 0 |
| 0x49 | 0 | 1 |
| 0x4B | 0 | 2 |
| 0x4E | 0 | 1 |
| 0x5D | 0 | 1 |
| 0x60 | 0 | 1 |
| 0x63 | 0 | 2 |
| 0x64 | 0 | 2 |
| 0x6C | 0 | 2 |
| 0x71 | 0 | 1 |
| 0x77 | 0 | 1 |
| 0x79 | 0 | 1 |
| 0x80 | 2 | 3 |
| 0x81 | 0 | 1 |
| 0x9D | 1 | 1 |
| 0xF5 | 0 | 1 |
| 0xF7 | 0 | 1 |
| 0xFA | 0 | 1 |
| 0xFF | 1 | 3 |

## Coverage

Decoded bytes over block body bytes, from the census. Coverage is the linear walk only.

| Area | conservative decoded | conservative body | conservative fraction | spec-menus decoded | spec-menus body | spec-menus fraction |
|---|---:|---:|---:|---:|---:|---:|
| 1 | 438 | 14162 | 3.09% | 6613 | 14162 | 46.70% |
| 2 | 2615 | 19528 | 13.39% | 18966 | 19528 | 97.12% |
| 3 | 2939 | 24388 | 12.05% | 18680 | 24388 | 76.59% |
| 4 | 5118 | 19486 | 26.27% | 14375 | 19486 | 73.77% |
| 5 | 1261 | 27224 | 4.63% | 7748 | 27224 | 28.46% |
| 6 | 4247 | 24142 | 17.59% | 23966 | 24142 | 99.27% |
| 7 | 2085 | 23124 | 9.02% | 7192 | 23124 | 31.10% |
| 8 | 2404 | 23573 | 10.20% | 16115 | 23573 | 68.36% |
| all | 21107 | 175627 | 12.02% | 113655 | 175627 | 64.71% |

## What would verify each group

One line per group present in the census. Each line names the observation that would test the group. None of them has a result yet.

- **Text output** (0x11, 0x12, 0x33): RAM diff of the text buffer before and after stepping onto a cell whose event reaches the opcode, with the on-screen line matched to the payload (`tools/por_ram_text_diff.py`).
- **Text input** (0x0F, 0x10): Screen capture of the input prompt plus the RAM cell the typed number or string lands in, on a cell whose event reaches the opcode.
- **Compare and branch** (0x03, 0x14, 0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x2F, 0x30): RAM diff of the compared variable cells, with the branch taken and not taken on cells whose events use it, plus the next-opcode trace.
- **Arithmetic and variables** (0x04, 0x05, 0x06, 0x07, 0x08, 0x09, 0x1D, 0x2A, 0x35): RAM diff of the destination cells before and after stepping onto a cell whose event uses the opcode.
- **Goto, gosub, return, computed jump** (0x01, 0x02, 0x13, 0x20, 0x25, 0x26, 0x2D): GameLink trace of the interpreter dispatch: program counter sequence through the jump, call or return on a cell whose event takes it.
- **Exit** (0x00): GameLink trace of the interpreter dispatch showing the return to the map loop after the opcode.
- **Combat call and encounters** (0x0B, 0x0C, 0x0D, 0x1C, 0x22, 0x23, 0x24, 0x29): GameLink trace of the dispatch on an encounter cell, aligned with the screen at the encounter.
- **Menus** (0x15, 0x2B, 0x2C): Screen capture of the menu plus the RAM diff of the choice cell, and a check of the item count on screen against the operand count.
- **Party, items and spells** (0x1E, 0x27, 0x28, 0x2E, 0x32, 0x36, 0x38, 0x39, 0x3A, 0x3B, 0x3C): RAM diff of the party and item tables before and after the opcode, with the screen change on the same frame.
- **Loading and saving** (0x0A, 0x21, 0x37, 0x3D): DOS file-open log and RAM diff of the loaded block, aligned with the opcode dispatch.
- **Graphics and timing** (0x0E, 0x31, 0x34): Screen capture before and after the opcode, timed against the dispatch trace.
- **Unclassified** (0x1F): No candidate observation yet: the name carries no basis, so a dispatch trace comes first.

## Caveats

- The census assigns no semantics. Counts are observations of the linear walk from byte 22, not a count of what the game runs.
- An opcode absent from the table is not shown to be absent from the game.
- Rare opcodes (one block) may be real rarities or walk-stop artefacts.
