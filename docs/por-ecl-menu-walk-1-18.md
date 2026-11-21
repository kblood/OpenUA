# Pool of Radiance ECL menu walk: ECL1.DAX/18 (plaza menu) and ECL2.DAX/20

**Status: HYPOTHESIS. `playable: false`. `accepted: false`. `runtime_verified: false`.** A linear walk from byte 22 under the decoder's `spec-menus` framing, compared with `conservative`. It lists instructions, menu items and where the walk stops. It establishes no control flow and no meaning for any opcode or choice.

Tool: `tools/por_ecl_menu_walk.py`. Tests: `tests/test_por_ecl_menu_walk.py` (16 tests: 15 synthetic, 1 retail-gated on `OPENUA_POR_INSTALL`, which runs and passes when the variable is set). Companions (read, not changed): [por-ecl-decoder.md](por-ecl-decoder.md) (the two framings), [por-ecl-menu-framing-probe.md](por-ecl-menu-framing-probe.md) (the classifier and handler bytes for 0x15 and 0x2B).

---

## Question and answer

| Question | Answer | Basis |
| --- | --- | --- |
| Does the spec-menus walk decode the plaza menu at `ECL1.DAX/18@312` cleanly, with count 3 matching the three choices? | **Yes, as a parse.** Count operand is a literal 3 at @366; three items at @368, @387, @410. Their texts are STRIDE BOLDLY FORWARD!, DISGUISE PARTY AS MONSTERS. and SNEAK, REMAINING UNSEEN, which are the three on-screen choices. Offset order is STRIDE, DISGUISE, SNEAK, not the STRIDE, SNEAK, DISGUISE order in the handoff. | `por_ecl_menu_walk.json`, menu at 312 |
| How far past @312 does the spec walk get? | To offset **6487** (an unknown byte `0xFF`). That is **6175 bytes past the menu start**, **6465 walked bytes = 98.70% of the 6550-byte block**, 63 bytes unwalked. | walk summary |
| What does the conservative walk do? | Stops at **312** (`ambiguous-framing`, opcode 0x15) after **67 instructions** and 290 walked bytes (4.43% of the block). Its instructions are an exact prefix of the spec walk. | conservative block of the output |
| What opcodes follow the plaza menu? | `GETTABLE` @430, `EXIT` @440, `AND` @441, `ON_GOTO` @450 (12 raw entries), `RANDOM` @492, `COMPARE` @498, `IF_LT` @504, `GOTO` @505. Across the whole walk: 207 branch edges (87 GOTO, 82 ON_GOTO, 38 GOSUB), none indirect, none resolved to an offset. | instruction listing, edges |
| Does the walk establish what the choices do? | **No.** The `ON_GOTO` after the menu has **12** entries, not 3, so it is not obviously the choice dispatch. Nothing here links a choice to a branch. | see section 3 |
| Does the same framing hold for ECL2.DAX/20? | The walk runs to **7674** (a `DIVIDE` operand truncated at the end, 5 bytes unwalked, **99.65%** of the block). Conservative stops at **1751** (`0x2B`, 22.52%). All 13 menus in that block are `HORIZONTAL_MENU` and their counts match their items. | section 4 |

---

## 1. ECL1.DAX/18: the two walks

Source `ECL1.DAX`, TOC index 0, block id 18, length 6550 (header 22, body 6528). Magic `0x1388`, all five header segments expected.

| framing | instructions | stop | stop offset | walked bytes | share of block | why |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| spec-menus | 629 | unknown-opcode `0xFF` | 6487 | 6465 | 0.9870 | the byte is not in the decoder's opcode table, so its length is unknown |
| conservative | 67 | ambiguous-framing `0x15` | 312 | 290 | 0.0443 | conservative framing refuses to walk a menu opcode |

Menus under the spec framing: **12**, six `VERTICAL_MENU` (0x15) and six `HORIZONTAL_MENU` (0x2B). Every count matches its item count. Each menu's first item, in byte order, is listed in the table below.

| offset | opcode | count (value) | items | item texts (candidate decode, first three shown) |
| ---: | --- | ---: | ---: | --- |
| 312 | VERTICAL_MENU | 3 | 3 | STRIDE BOLDLY FORWARD!; DISGUISE PARTY AS MONSTERS.; SNEAK, REMAINING UNSEEN |
| 2613 | VERTICAL_MENU | 4 | 4 | STAND AND LISTEN; MOVE IN CLOSER; LISTEN TO COMMENTS; LEAVE |
| 2782 | VERTICAL_MENU | 3 | 3 | MAKE A BID; WAIT FOR WINNER; TRY TO LEAVE |
| 3034 | VERTICAL_MENU | 3 | 3 | FOLLOW THE OGRE; MOVE QUIETLY AWAY; LOOK FOR THE MAN IN PLAIN CLOTHES |
| 4180 | HORIZONTAL_MENU | 4 | 4 | CHALLENGE; ATTACK; FLEE; BRIBE |
| 4598 | HORIZONTAL_MENU | 2 | 2 | YES; NO |
| 4691 | VERTICAL_MENU | 4 | 4 | MIX WITH MONSTERS; DRINK HEAVILY; ATTACK; LEAVE |
| 4832 | VERTICAL_MENU | 4 | 4 | ATTACK; TRY TO LEAVE; INSULT BACK; JOIN IN HEAVY DRINKING |
| 5436 | HORIZONTAL_MENU | 2 | 2 | YES; NO |
| 5651 | HORIZONTAL_MENU | 3 | 3 | LEAVE; GREET; ATTACK |
| 5827 | HORIZONTAL_MENU | 2 | 2 | YES; NO |
| 6431 | HORIZONTAL_MENU | 1 | 1 | PRESS <RETURN> OR BUTTON TO CONTINUE |

The item texts are candidate decodes of the PoR 6-bit codec, not accepted text. Their shape (a prompt, then short choices, with "PRESS <RETURN>" at the end) is consistent with menus, but that is a reading of the strings, not a proof of the framing.

## 2. The plaza menu at @312, byte by byte

| offset | bytes (structure) | meaning under spec-menus |
| ---: | --- | --- |
| 312 | `15` | VERTICAL_MENU |
| 313 | `01 79 6E` | operand 0, a 3-byte word code, not a string |
| 316 | `80 30` + 48 packed bytes | operand 1, the prompt: THE PLAZA AHEAD IS CROWDED WITH MONSTERS. HOW WILL YOU PROCEDE? |
| 366 | `00 03` | operand 2, literal count 3 |
| 368 | `80 11` + 17 bytes | item 1: STRIDE BOLDLY FORWARD! |
| 387 | `80 15` + 21 bytes | item 2: DISGUISE PARTY AS MONSTERS. |
| 410 | `80 12` + 18 bytes | item 3: SNEAK, REMAINING UNSEEN |
| 430 | `2A` | next instruction: GETTABLE (three operands, 10 bytes) |

The three items match the three on-screen choices, and they sit at the same offsets the decoder's string-context gate already reported as owned by 0x15 @312 (see `data/work/por-ecl-context/string-context.md`, which the gate build produced). Nothing new was found in the bytes.

## 3. What follows the plaza menu

The linear walk continues after the menu as follows. These are linear successors, not followed branches.

- `@430 GETTABLE`, `@440 EXIT`, `@441 AND`, then `@450 ON_GOTO` with a selector operand and a literal count of **12**, so twelve raw target entries follow.
- `@492 RANDOM`, `@498 COMPARE`, `@504 IF_LT`, `@505 GOTO`.
- The most frequent mnemonics after the first menu, across the walk: GOTO 84, COMPARE 62, SAVE 61, PRINTCLEAR 56, GOSUB 36, IF_EQ 26, PRINT 21, EXIT 20, ON_GOTO 19.

Two details matter for reading the plaza menu:

- The `ON_GOTO` at 450 has **12** entries and the menu has **3** choices. The walk does not show that the ON_GOTO selects among the menu's choices, and the count mismatch argues against that reading without more evidence.
- The table in the decoder lists `IF_EQ`, `IF_LT` and the other conditional opcodes (0x16 to 0x1B) with **zero** fixed operands, so the walk treats them as one byte. The walk after them looks regular (for example `COMPARE`, `IF_EQ`, `GOTO`), but the walk does not check that this is the true layout.

Raw branch edges carry target vaddrs that the walk does not resolve: no `--vbase` is applied here, and no base is promoted (see [por-ecl-decoder.md](por-ecl-decoder.md)). The 0xFF stop at 6487 is the end of the walk, not a finding about the block's end.

## 4. ECL2.DAX/20 (the block the handoff names as carrying verified text)

Source `ECL2.DAX`, TOC index 2, block id 20, length 7679.

| framing | instructions | stop | stop offset | walked bytes | share of block | why |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| spec-menus | 762 | truncated-operand (`DIVIDE` 0x06 @7674) | 7674 | 7652 | 0.9965 | an operand runs past the end of the block (5 bytes unwalked) |
| conservative | 212 | ambiguous-framing `0x2B` | 1751 | 1729 | 0.2252 | conservative framing refuses to walk a menu opcode |

The conservative walk is a prefix of the spec walk. The spec walk holds **13** menus, all `HORIZONTAL_MENU`, and every count matches its items. The counts match the census in [por-ecl-decoder.md](por-ecl-decoder.md) (conservative stop 1751, spec truncation at 7674).

**Comparison with the gate strings (one-off check, not a tool output).** `data/work/por-ecl-context/string-context.json` holds 14 gate units for this block. Compared by operand offset with the walk's items:

- 13 units are text-printing strings owned by `PRINTCLEAR` or `PRINT` in the spec walk. Three are before the conservative stop (1325, 1419, 1609) and are owned by the same opcode under both framings. Ten are past it and are owned only under spec.
- 1 unit is a menu item: "PRESS <RETURN> OR BUTTON TO CONTINUE" at 7620, which is the walk's item of the 1-item menu at 7614, and the text matches exactly.

This agreement is between two outputs of the same decoder, so it is consistency, not independent confirmation. Only one menu item is tested, and it has one choice, so it says little about the 2-, 3- and 4-choice menus.

## 5. Not claimed and not established

Not claimed (the tool's own list):

- no opcode semantics; the mnemonics are the decoder's GoldBox-derived labels
- no control flow; branch edges are listed, not followed, and the walk is linear from byte 22
- no meaning of menu choices and no selector or result handling
- no runtime reachability and no on-screen binding of an item to a game action
- no accepted or playable text; item strings are candidate decodes only
- no FRUA event mapping and no module generation

Not established:

- that the spec-menus count-driven framing is the game's framing. It is a census-supported reading, and the classifier bytes in [por-ecl-menu-framing-probe.md](por-ecl-menu-framing-probe.md) do not settle the operand count.
- that the three items are the choices the player sees, in that order, or that choosing one leads to the branch after it.
- where the walk goes after a branch, and whether the bytes after the 0xFF at 6487 (63 bytes) are code.
- whether the `ON_GOTO` at 450, with its 12 entries, is the dispatch for the plaza menu.
- that the conditional opcodes 0x16 to 0x1B take no operands, which the walk assumes from the table.

## Reproduce

Run from the repository root. The install is read only, and the outputs go under `data/` (git-ignored). Replace `PATH/TO/POOLRAD` with the local POOLRAD folder.

```sh
python tools/por_ecl_menu_walk.py --install "PATH/TO/POOLRAD" --ecl 1 --block 18 \
    -o data/work/por-ecl-menu-walk/ecl1-18 \
    --expect "STRIDE BOLDLY FORWARD!" --expect "DISGUISE PARTY AS MONSTERS." \
    --expect "SNEAK, REMAINING UNSEEN"
python tools/por_ecl_menu_walk.py --install "PATH/TO/POOLRAD" --ecl 2 --block 20 \
    -o data/work/por-ecl-menu-walk/ecl2-20
```

Outputs: `por_ecl_menu_walk.json` (schema `openua.por-ecl-menu-walk` v1, `status: hypothesis`, `playable: false`, source name and SHA-256 only, no absolute paths) and `por_ecl_menu_walk.md` (the full instruction listing and the menu table). The `--expect` check in the ECL1 run reports that the plaza menu's items match in order, and that 1 of 12 menus shares an expected item.
