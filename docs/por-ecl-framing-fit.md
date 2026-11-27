# PoR ECL framing fit (goal G-ECL, milestone E0)

Status: **static result, not runtime-verified.** `playable: false`. Nothing here assigns gameplay
meaning; mnemonics are the names already in `tools/por_ecl.py`.

Files (uncommitted, new only):

- `tools/por_ecl_framing_fit.py`: the fit. Read-only on the install; refuses `--out` inside it.
- `tests/test_por_ecl_framing_fit.py`: 13 tests. Synthetic blocks, plus one install-backed test
  (skipped when the install is absent) that walks the 29 blocks with the fitted table.

Reproduce (about 10 minutes, because the fit runs two starts):

    python tools/por_ecl_framing_fit.py --install "G:\Games\Pool of Radiance\POOLRAD" --out <scratch dir>

It writes `fit.json` (counts, offsets and opcode numbers; no bytes or text) and `fit.md`.

## Result

The E0 exit criterion holds as written. All 29 blocks (ECL1-8.DAX) walk from every header entry
point with **0 halts, 0 bytes claimed twice, and 0 branch targets off the block**, and every entry's
walk reaches EXIT, RETURN or NEWECL.

The table is upstream's GEN1 counts (which match the Gen1-LONG counts Greybox reads for PoR) with
**one change**: ECL_CLOCK (0x34) takes **1** operand, not 2. The vbase is **0x98FE**, not the CoK
0x7FFE.

Two starting points, upstream `gen1` and the decoder's spec-menu table, converge on the same table.
The two final tables differ only at 0x41, which no walk reaches.

Caveat on the one change: its evidence is a single site (ECL7.DAX#17, block offset 0x439), and that
is also the only residual halt of upstream's table. The clean result is therefore weaker than the
headline numbers suggest. See the 0x34 row below.

## Reproduced failures

| Walker | Table | vbase | Halts over ECL1-8 |
|---|---|---|---:|
| upstream `tools/ecl.py` (as shipped) | `gen1` | 0x7FFE | **22** (2, 3, 9, 2, 0, 3, 1, 2) |
| upstream `tools/ecl.py`, vbase changed only | `gen1` | 0x98FE | 1 (ECL7#17, opcode 0x9D) |
| this tool, upstream start | `gen1` | 0x98FE | 1 (same site) |
| this tool, fitted | `gen1` + 0x34 = 1 | 0x98FE | **0** |

The 22 matches the brief. Most of those halts come from the vbase, not the table: changing only the
vbase drops them to 1.

## Method

1. Blocks are read from the install with `por_ecl.parse_dax` and `rle_decode`, read-only. Header:
   magic 0x1388, then five {segment 0x0101, vaddr} pairs; the vaddrs sit at byte offsets 4, 8, 12,
   16 and 20. Code starts at byte 22. The five entries are `vmRun1`, `searchLocation`,
   `preCampCheck`, `campInterrupted` and `initialEntry`.
2. Walker: upstream's and Greybox's rules. IF_* guards the next instruction; GOTO goes only to its
   target; GOSUB and ON_GOSUB also continue; EXIT, RETURN and NEWECL end a path. Operands are 2 bytes
   {code, value}, 3 bytes when code is 1, 2, 3 or 0x81, and code 0x80 is an inline string of `value`
   packed bytes. This is GoldBox's encoding and was **not varied** (see Not determined).
3. Score for a table and vbase, summed over the blocks:
   `bad = halts + bytes claimed by two instructions + branch targets off the block`, and
   `covered` = bytes reached. Lower bad wins; at equal bad, more covered wins. The coverage tiebreak
   matters: a wrong count often ends a path at an EXIT byte. That is clean, but it explains less of
   the block.
4. Coordinate descent over the opcodes the walk reaches, plus any that halt. Candidate configs are
   (fixed operands 0-8, no count) and (fixed 1-6, count-operand index). ON_GOTO and ON_GOSUB are only
   tried with a count index. Without one, their targets go unread and the score looks clean for the
   wrong reason.
5. vbase: every base the five header pointers of all 29 blocks allow, plus 0x7FFE and 0x8000.

## vbase

The header pointers alone allow 8 common bases, 0x98F7 to 0x98FE. Only 0x98FE scores bad = 0. The
others score 118 to 654. 0x7FFE scores 157 and 0x8000 scores 164. Under 0x98FE the entry pointers
of most blocks land on block offset 22, the first code byte, and every block's pointers fall inside
its length.

Greybox's PoR census (`docs/engine/research/ecl-census-reachability.md` in `C:\Modding\GoldBox`,
PoR row: 29 blocks, 1 deep desync, 163,902 reachable bytes) matches this walk's coverage under the
upstream start, 163,902. Its `gen1-ecl-natural-encounters.md` reports one PoR unknown opcode, `0x9d`
x1, which is the same residual halt. That corroborates from a separate walker. It is not a second
measurement of PoR.

## Fitted table: changes from upstream GEN1

| opcode | mnemonic | upstream | fitted | evidence |
|---|---|---:|---:|---|
| 0x34 | ECL_CLOCK | 2 | **1** | One site (ECL7#17, block offset 0x439). With 2 operands, the GOSUB opcode byte at 0x43C is read as the second operand's code, and the walk then halts on 0x9D at 0x43F. With 1 operand, the walk continues cleanly into GOSUB at 0x43C, whose target word 0x9DA7 is inside the block. Under the tiebreak, 5 and 6 operands with no count, and some count-indexed configs, also score bad = 0 with the same coverage. 0 operands scores bad = 0 with less coverage. So 1 is the chosen value at that site, not an isolated proof. |

Other opcodes that moved during the descent (0x0E, 0x36) ended at upstream's value. The decoder's own
table has ADD_NPC at 1, but the fit from that start moves it to 2, and no walk accepts 1. Every other
reached opcode keeps upstream's count.

## Per-opcode evidence (fitted table)

"alts worse" is how many of the other candidate configs (every other opcode held fixed) add a halt,
an overlap or an off-block target; the candidate pool is about 29 per opcode. "alt clean/tied" counts
alternatives that also score bad = 0 but do not score better: they explain less coverage, or they tie
exactly. **strong** = no clean or tied alternative and at least 5 sites. **weak** = otherwise. Weak
does not mean wrong. It means this evidence does not settle the count.

| opcode | mnemonic | sites | fixed,count_at | alts worse | alt clean/tied | label | note |
|---|---|---:|---|---:|---:|---|---|
| 0x00 | EXIT | 972 | 0,- | 29 | 0 | strong | |
| 0x01 | GOTO | 1614 | 1,- | 29 | 0 | strong | |
| 0x02 | GOSUB | 872 | 1,- | 29 | 0 | strong | |
| 0x03 | COMPARE | 1477 | 2,- | 29 | 0 | strong | |
| 0x04 | ADD | 311 | 3,- | 29 | 0 | strong | |
| 0x05 | SUBTRACT | 76 | 3,- | 29 | 0 | strong | |
| 0x06 | DIVIDE | 29 | 3,- | 29 | 0 | strong | |
| 0x07 | MULTIPLY | 12 | 3,- | 29 | 0 | strong | |
| 0x08 | RANDOM | 141 | 2,- | 29 | 0 | strong | |
| 0x09 | SAVE | 2316 | 2,- | 29 | 0 | strong | |
| 0x0A | LOAD_CHARACTER | 34 | 1,- | 29 | 0 | strong | |
| 0x0B | LOAD_MONSTER | 326 | 3,- | 29 | 0 | strong | |
| 0x0C | SETUP_MONSTER | 186 | 3,- | 29 | 0 | strong | |
| 0x0D | APPROACH | 95 | 0,- | 29 | 0 | strong | |
| 0x0E | PICTURE | 135 | 1,- | 28 | 1 | weak | one clean alternative explains less |
| 0x0F | INPUT_NUMBER | 2 | 2,- | 23 | 6 | weak | 2 sites; 3 tied configs; the 2 is upstream's, not evidence |
| 0x10 | INPUT_STRING | 10 | 2,- | 28 | 1 | weak | |
| 0x11 | PRINT | 282 | 1,- | 29 | 0 | strong | |
| 0x12 | PRINTCLEAR | 1295 | 1,- | 29 | 0 | strong | |
| 0x13 | RETURN | 437 | 0,- | 29 | 0 | strong | |
| 0x14 | COMPARE_AND | 65 | 4,- | 29 | 0 | strong | |
| 0x15 | VERTICAL_MENU | 15 | 3,2 | 28 | 1 | weak | |
| 0x16 | IF_EQ | 672 | 0,- | 29 | 0 | strong | |
| 0x17 | IF_NE | 621 | 0,- | 29 | 0 | strong | |
| 0x18 | IF_LT | 177 | 0,- | 29 | 0 | strong | |
| 0x19 | IF_GT | 279 | 0,- | 29 | 0 | strong | |
| 0x1A | IF_LE | 24 | 0,- | 29 | 0 | strong | |
| 0x1B | IF_GE | 125 | 0,- | 29 | 0 | strong | |
| 0x1C | CLEARMONSTERS | 247 | 0,- | 29 | 0 | strong | |
| 0x1D | PARTYSTRENGTH | 17 | 1,- | 29 | 0 | strong | |
| 0x1E | CHECKPARTY | 4 | 6,- | 28 | 1 | weak | 4 sites |
| 0x20 | NEWECL | 79 | 1,- | 28 | 1 | weak | |
| 0x21 | LOAD_FILES | 61 | 3,- | 27 | 2 | weak | |
| 0x22 | PARTY_SURPRISE | 22 | 2,- | 29 | 0 | strong | |
| 0x23 | SURPRISE | 22 | 4,- | 29 | 0 | strong | |
| 0x24 | COMBAT | 241 | 0,- | 29 | 0 | strong | |
| 0x25 | ON_GOTO | 409 | 2,1 | 20 | 0 | strong | count-indexed only |
| 0x26 | ON_GOSUB | 33 | 2,1 | 20 | 0 | strong | count-indexed only |
| 0x27 | TREASURE | 75 | 8,- | 29 | 0 | strong | |
| 0x28 | ROB | 14 | 3,- | 24 | 5 | weak | |
| 0x29 | ENCOUNTER_MENU | 94 | 14,- | 23 | 7 | weak | |
| 0x2A | GETTABLE | 271 | 3,- | 29 | 0 | strong | |
| 0x2B | HORIZONTAL_MENU | 199 | 2,1 | 28 | 1 | weak | |
| 0x2C | PARLAY | 24 | 6,- | 24 | 5 | weak | |
| 0x2D | CALL | 178 | 1,- | 29 | 0 | strong | |
| 0x2E | DAMAGE | 46 | 5,- | 27 | 2 | weak | |
| 0x2F | AND | 352 | 3,- | 29 | 0 | strong | |
| 0x30 | OR | 194 | 3,- | 29 | 0 | strong | |
| 0x31 | SPRITE_OFF | 53 | 0,- | 29 | 0 | strong | matches Greybox's Gen1-LONG zero-operand 0x31 |
| 0x32 | FIND_ITEM | 7 | 1,- | 27 | 2 | weak | |
| 0x33 | PRINT_RETURN | 16 | 0,- | 29 | 0 | strong | |
| 0x34 | ECL_CLOCK | 1 | 1,- | 20 | 9 | weak | **the one change**; one site; 6 tied and 3 clean-but-less configs (see above) |
| 0x35 | SAVE_TABLE | 17 | 3,- | 29 | 0 | strong | |
| 0x36 | ADD_NPC | 8 | 2,- | 29 | 0 | strong | |
| 0x37 | LOAD_PIECES | 35 | 3,- | 26 | 3 | weak | |
| 0x38 | PROGRAM | 4 | 1,- | 28 | 1 | weak | 4 sites |
| 0x39 | WHO | 11 | 1,- | 29 | 0 | strong | |
| 0x3A | DELAY | 187 | 0,- | 29 | 0 | strong | |
| 0x3B | SPELL | 1 | 3,- | 26 | 3 | weak | 1 site |
| 0x3C | PROTECTION | 12 | 1,- | 29 | 0 | strong | |
| 0x3D | CLEAR_BOX | 27 | 0,- | 29 | 0 | strong | |

Summary: 61 opcodes are reached. 44 are strong and 17 are weak. The weakest, by site count, are 0x3B
(1 site), 0x34 (1), 0x0F (2), 0x1E (4) and 0x38 (4). They should be checked against the original
game before a host handler depends on them.

Not reached by any walk, so no evidence at all: 0x1F, 0x3E, 0x3F, 0x40, 0x41. Their table entries are
upstream's and unverified. Greybox also reports PoR as clean of 0x41, which fits. No walk reaches any
opcode above 0x3D. The decoder's older walks that hit 0x49, 0x4B, 0x63, 0x64 and 0x6C were misframed,
not PoR opcodes.

## Verified vs hypothesis

Verified by the tool on the install (static, reproducible):

- The header layout. Under 0x98FE, the only one of the 8 header-feasible bases that scores bad = 0.
- The fitted table walks all 29 blocks from all 5 entries with 0 halts, 0 overlapping bytes and 0
  off-block targets. `tests/test_por_ecl_framing_fit.py` checks this on the install.
- Upstream's walker, as shipped, halts 22 times over ECL1-8. With only the vbase changed, it halts once.

Hypothesis, not verified:

- That the fitted counts are PoR's real operand counts. A zero-bad walk is consistent evidence, not
  proof. EXIT and RETURN end a path cleanly, and 17 opcodes are weak.
- That ECL_CLOCK takes one operand in PoR. This rests on one site. CoAB's `CMD_EclClock` reads two
  values (Greybox `packages/engine/src/ecl/opcodes.ts`, 0x34 wordSet 2). PoR may differ, or the site
  may be an encoding exception. Check it against the game.
- The operand encoding (3-byte word codes 1, 2, 3 and 0x81; code 0x80 inline string). Not varied.
- That the walk follows PoR's real control flow. The rules are upstream's and Greybox's.

## Not determined

1. **Unreached bytes.** 11,685 of 175,627 bytes after the headers (6.7%) fall in 190 spans no walk
   reaches. The largest are ECL7#17 (1,863 bytes across the block's unreached spans), ECL2#9 (1,038),
   ECL5#3 (1,025) and ECL5#5 (1,241). They may be data (GETTABLE-style tables, text), code reached only
   through NEWECL into another block (not followed here), or code behind opcodes treated as terminal.
   This was not checked. The full span list is in `fit.json`.
2. **The weak opcodes** (table above). Settling them needs more sites or the original game.
3. **ECL_CLOCK's count** beyond "1 is the lowest zero-bad count at its one site".
4. **Encoding variants.** Only GoldBox's operand encoding was tested. Another string or word encoding
   might walk as cleanly; no walk tested one.
5. **Opcodes 0x1F and 0x3E-0x41** have no sites.
6. **Runtime.** No emulator run and no comparison with the original game's output (that is E1).

## Other notes

- `POR_FITTED_TABLE` in the tool is upstream's GEN1 table with 0x34 = 1. The install test walks with it.
- Upstream's `tools/ecl.py` and `src/engine/ecl.c` are neither modified nor imported. The counts are
  restated in the tool with attribution to upstream (Greybox, 0BSD).
- Test results and run log: see the final report of this milestone.
