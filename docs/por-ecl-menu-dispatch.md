# Pool of Radiance ECL menu dispatch check (hypothesis H)

**Status: HYPOTHESIS. `playable: false`. `accepted: false`. `runtime_verified: false`.** A linear-window test of one framing claim. It shows counts and adjacency. It shows no control flow, no dispatch, and no meaning for any menu or opcode.

Tool: `tools/por_ecl_menu_dispatch.py`. Tests: `tests/test_por_ecl_menu_dispatch.py` (18 tests: 17 synthetic, 1 retail-gated on `OPENUA_POR_INSTALL`, which runs and passes when the variable is set). Companions (read, not changed): [por-ecl-menu-walk-1-18.md](por-ecl-menu-walk-1-18.md) (the spec-menus walk this reuses), [por-ecl-decoder.md](por-ecl-decoder.md) (the two framings). Output (not committed): `data/work/por-ecl-menu-dispatch/por_ecl_menu_dispatch.json` and `.md`.

---

## Hypothesis and verdict

**H.** After a menu opcode (0x15 VERTICAL_MENU or 0x2B HORIZONTAL_MENU), the script dispatches on the chosen item with a branch (ON_GOTO / ON_GOSUB, or an IF / COMPARE chain) whose entry count equals the menu's item count.

**Verdict: contradicted, under the rule fixed before the run.** Nine of the 126 menus whose 8-instruction linear window holds an ON_GOTO or ON_GOSUB have an entry count that differs from the item count. The plaza menu (ECL1 block 18, @312, three items) is one of the nine: its ON_GOTO @450 sits four instructions later and has 12 entries.

The verdict is narrow. It is a statement about linear adjacency, not dispatch. It does not show that @450 is the plaza's branch, and it does not show that any matching pair is one. Read it with the numbers below, not as a refutation of the framing.

Verdict rule (fixed in the tool before the run):

- `inconclusive` if no menu has an ON_* inside its window;
- `contradicted` if any in-window ON_* entry count differs from its item count;
- `supported` otherwise.

---

## Method

- Input: all eight archives, `ECL1.DAX` to `ECL8.DAX`, read from the pinned retail POOLRAD folder (read-only). Every TOC entry is an ECL block (29 blocks, none rejected).
- Walk: the spec-menus linear walk from byte 22, taken from `por_ecl_menu_walk.walk_view`. It is the same walk as the menu-walk note, not a new one.
- For each menu: the next 8 instructions of that walk form the window. The tool records whether a dispatch-like opcode is in the window (ON_GOTO, ON_GOSUB, GOTO, COMPARE, GETTABLE, IF_*), and for the first ON_GOTO / ON_GOSUB in the window, its entry count (count operand, index 1) against the menu's item count.
- Context only: the nearest later ON_* anywhere in the same walk, and how many instructions after the menu it is.
- Nothing follows a jump. A window is adjacency in the byte stream.

---

## Numbers

### Totals

| quantity | value |
| --- | ---: |
| ECL archives / blocks | 8 / 29 (all ECL, 0 non-ECL) |
| blocks whose linear walk stopped early | 28 (26 unknown-opcode, 2 truncated-operand) |
| blocks walked to the end | 1 |
| menus, spec-menus walk | 160 (149 HORIZONTAL_MENU 0x2B, 11 VERTICAL_MENU 0x15) |
| menus in blocks that stopped early | 154 |
| menus whose 8-instruction window is truncated (walk ended) | 3 |
| menus with any dispatch-like opcode in window | 154 |
| menus with a dispatch-like opcode but no ON_* in window | 28 |
| menus with no dispatch-like opcode in window | 6 |
| **menus with an ON_GOTO / ON_GOSUB in window** | **126** |
| of which entry count == item count | **117** |
| of which entry count != item count | **9** |
| menus with a later ON_* anywhere in the walk (context) | 145 |

### In-window matches by menu opcode

| opcode | menus with in-window ON_* | equal | unequal |
| --- | ---: | ---: | ---: |
| 0x15 VERTICAL_MENU | 11 | 10 | 1 |
| 0x2B HORIZONTAL_MENU | 115 | 107 | 8 |

### Distance and the size of the difference

- The first ON_* in the window is the **immediately following instruction in 119 of 126** cases. At two steps 5 cases, at four 1, at seven 1.
- Entry count minus item count, over the 126: **0 in 117**, **-1 in 8**, **+9 in 1** (the plaza menu, 12 minus 3).

### Distribution of (item count, entry count), first ON_* in window

| item count | entry count | menus | equal |
| ---: | ---: | ---: | --- |
| 2 | 2 | 66 | yes |
| 3 | 3 | 30 | yes |
| 4 | 4 | 19 | yes |
| 5 | 5 | 2 | yes |
| 2 | 1 | 2 | no |
| 3 | 2 | 3 | no |
| 4 | 3 | 2 | no |
| 5 | 4 | 1 | no |
| 3 | 12 | 1 | no (plaza, ECL1 block 18 @312 -> ON_GOTO @450) |

Sum 126. The nine unequal cases are one 0x15 menu (the plaza) and eight 0x2B menus, and eight of the nine are "entry count = item count minus one".

### Per area

| archive | blocks | menus | with in-window ON_* | equal | unequal |
| --- | ---: | ---: | ---: | ---: | ---: |
| ECL1 | 2 | 12 | 11 | 10 | 1 |
| ECL2 | 3 | 22 | 17 | 13 | 4 |
| ECL3 | 4 | 21 | 15 | 15 | 0 |
| ECL4 | 3 | 11 | 9 | 9 | 0 |
| ECL5 | 5 | 13 | 3 | 1 | 2 |
| ECL6 | 4 | 45 | 42 | 42 | 0 |
| ECL7 | 4 | 13 | 12 | 12 | 0 |
| ECL8 | 4 | 23 | 17 | 15 | 2 |
| **total** | **29** | **160** | **126** | **117** | **9** |

### The nine unequal windows

| archive | block (toc) | menu @ | items | first ON_* @ | entries | steps after menu |
| --- | --- | ---: | ---: | --- | ---: | ---: |
| ECL1 | 18 (0) | 312 | 3 | ON_GOTO @450 | 12 | 4 |
| ECL2 | 9 (0) | 3679 | 3 | ON_GOTO @3706 | 2 | 1 |
| ECL2 | 9 (0) | 4141 | 2 | ON_GOTO @4167 | 1 | 1 |
| ECL2 | 15 (1) | 3075 | 4 | ON_GOTO @3110 | 3 | 2 |
| ECL2 | 15 (1) | 3896 | 5 | ON_GOTO @3937 | 4 | 2 |
| ECL5 | 6 (3) | 1391 | 3 | ON_GOTO @1423 | 2 | 1 |
| ECL5 | 6 (3) | 2943 | 4 | ON_GOTO @2989 | 3 | 2 |
| ECL8 | 29 (3) | 1202 | 2 | ON_GOTO @1229 | 1 | 2 |
| ECL8 | 29 (3) | 3982 | 3 | ON_GOTO @4020 | 2 | 1 |

### Beyond the window (context)

- 19 menus have their nearest later ON_* more than 8 instructions after them (18 to 113 instructions). **None of the 19 has an equal count.** Their (items, entries) pairs are, for example, (1, 2), (1, 13), (2, 18).
- For these 19, the nearest later ON_* is never an equal count. Every equal match the walk produced is inside an 8-instruction window, so the window choice matters to the totals. A different window length would move the numbers; this check fixes 8 in advance and does not test other lengths.

---

## What this does and does not show

- **Counter-example, linear.** The plaza menu's window holds a 12-entry ON_GOTO against three items. Under the stated rule that is a contradiction, and the verdict stands as pre-registered. It is one of nine. Between the menu @312 and the ON_GOTO @450 the linear walk passes GETTABLE @430, EXIT @440 and AND @441. The decoder treats EXIT (0x00) as a subroutine end, so fall-through from the menu to @450 is doubtful. That is a reading of the decoder's labels, not an established fact. Whether @450 belongs to the plaza's choice at all is not shown.
- **Equality is mostly adjacency.** Most matches are the immediately following instruction (119 of 126). The pattern is "menu, its items, then an ON_* whose count is the item count". That is compatible with a dispatch placed right after its menu, but the test cannot tell a real dispatch from any other ON_GOTO that happens to follow.
- **Off-by-one.** Eight unequal cases have one fewer entry than items. That could be an unlisted case (an escape or "none" choice), a framing error of one operand, or chance on small numbers. This check does not decide which.
- **Framing.** The spec-menus framing sizes each menu by its count operand. If that sizing were badly wrong, an ON_GOTO landing exactly at the next instruction with a matching count would be less likely than it is here. That is a weak, indirect observation, not a test: the conservative framing stops at the menu and gives nothing to compare against. The framing stays a census-supported reading.

---

## Caveats

- Linear walks from byte 22 stop early. 154 of 160 menus sit in blocks whose walk stopped (26 unknown opcodes, 2 truncated operands). Menus after a stop are not seen at all, so 160 is a lower bound on the menus in these archives.
- A window is the next eight instructions of a linear walk. A dispatch in a window may belong to another menu, a fall-through, or nothing. A window that misses a real dispatch looks the same as one with no dispatch.
- Entry count and item count are both small numbers (mostly 2 to 5). Equal counts can occur by chance, so a match is weak evidence and an unequal count is only a linear counter-example.
- Only ON_GOTO and ON_GOSUB carry a checkable entry count. IF_*, COMPARE, GETTABLE and GOTO are counted as present in a window, not as count matches. The 28 menus with dispatch-like opcodes but no ON_* are untested by this check.
- 34 of 160 menus have no ON_* in their window, so the count test does not apply to them.
- Window truncation: 3 menus sit at the end of a walk, so their windows are shorter than 8.
- The tool follows the spec-menus framing only. Its conservative-framing sibling is not run here.

---

## Not claimed

- No control flow: branch edges are not followed, and no window is shown to be a dispatch.
- No meaning of any opcode, menu choice, or selector value.
- No runtime reachability, and no binding of an item to a branch or an on-screen choice.
- No accepted or playable text; no FRUA event mapping; no module generation.

## Not established

- That any menu is followed by its dispatch branch in the game's own code.
- That an entry count equal to the item count is anything but a coincidence of small numbers.
- Where a walk goes after a stop, or whether the bytes after a stop are code.
- That the spec-menus count-driven framing is the game's framing.

---

## Reproduce

```sh
python tools/por_ecl_menu_dispatch.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-menu-dispatch
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_ecl_menu_dispatch.py -q --no-header -p no:cacheprovider
```

## Tool note (not changed here)

`tools/por_ecl_menu_walk.py` calls `E.validate_output_dir` with the ECL file path, so it refuses output only inside that file, not inside the install folder its docstring names. The new tool passes the folder (`src.parent`) and has a test for it. The sibling tool has the same gap and was left unchanged because this task did not cover it.
