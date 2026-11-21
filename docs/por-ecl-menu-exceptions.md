# Pool of Radiance ECL menu exceptions: the nine off-count menus (T5.2)

**Status: HYPOTHESIS. `playable: false`. `accepted: false`. `runtime_verified: false`.** A descriptive split of the nine menus that `por_ecl_menu_dispatch` counts as unequal, against the 117 equal ones. Linear windows and candidate item strings only. Nothing here shows what any menu, item or ON_* does in the game.

Tool: `tools/por_ecl_menu_exceptions.py`. Tests: `tests/test_por_ecl_menu_exceptions.py` (20 tests: 19 synthetic, 1 retail-gated on `OPENUA_POR_INSTALL`; all 20 pass with the retail install set). Companions (read, not changed): [por-ecl-menu-dispatch.md](por-ecl-menu-dispatch.md) (the population and the verdict this reuses by import), [por-ecl-menu-walk-1-18.md](por-ecl-menu-walk-1-18.md). Output (not committed): `data/work/por-ecl-menu-exceptions/por_ecl_menu_exceptions.json` and `.md`.

---

## Question

The dispatch check (hypothesis H: a menu's item count equals the entry count of the ON_GOTO / ON_GOSUB that follows it in its 8-instruction linear window) gives 126 menus with an in-window ON_*. 117 have equal counts. Nine do not: eight have entries = items - 1, and one (the ECL1 block 18 plaza menu, @312, three items) has 12 entries, +9.

This note asks whether the nine share a visible shape on features that could explain an off-by-one. The features were fixed in the tool before the comparison, except one that was added afterwards and is labelled as such below.

---

## Plain reading

- **There is one candidate shape, and it is post-hoc.** All eight entries = items - 1 menus carry an item whose text is an attack / fight / combat / kill word (ATTACK, COMBAT, FIGHT, KILL THEM). The plaza (+9) has none. The word list was written after the nine were read, so this is a lead, not a test.
- **The shape is not sufficient.** Forty-three of the 117 equal-count menus also carry such a word, and their counts match. So a fight item does not by itself predict a mismatch: 8 of the 51 fight-bearing menus are off by one, against 1 of the 75 others (the plaza). Fisher's exact test on that 2x2 gives p = 0.003 (two-sided). That is uncorrected for the choice of feature, so it is weak evidence even as a lead.
- **Nothing else separates the nine cleanly.** Item count, menu opcode and the instruction before the menu all differ in direction across small groups, and none is a consistent split. The one pre-listed feature with a notable gap is the exit-like last item: 1 of 9 exceptions has one (LEAVE, ECL5 block 6 @1391), against 58 of 117 equal menus (49.6%). The exact one-sided tail is about 0.026. That is one of about eight pre-listed features, with no correction, so it is not a finding.
- **The plaza is a different kind of case.** It is +9, not -1, and its ON_GOTO @450 sits four instructions after the menu with GETTABLE, EXIT and AND between. The dispatch note already flags that EXIT ends a subroutine in the decoder's labels, so the linear window may simply not be the plaza's branch. Nothing in these features explains it.

So: a possible shape for the eight -1 cases (fight-like items), no pattern for the plaza, and no pattern at all on the other pre-listed features. The equal-count population is still the typical case, 117 of 126.

---

## What it implies for the item-count / entry-count framing

- The framing (entry count = item count after a menu) survives as the majority case in the window: 117 of 126. These nine do not refute it as a general rule; they say the rule is not exact in the linear windows.
- If the fight-like shape held up, the framing would need a refinement, not a rejection: the ON_* would count only the items routed through it, and fight-like items would be routed elsewhere in some menus. That is a hypothesis about the game's code, and the 43 equal fight-bearing menus argue against a simple "fight items are never in the ON_*" rule. Any refinement would have to say which fight-bearing menus carry the item in the ON_* and which do not.
- The plaza's +9 is a linear-adjacency question first: the framing does not yet say whether @450 belongs to @312 at all. Settling that comes before any count rule.
- The count framing and the spec-menus walk are still census-supported readings, not established facts (as the dispatch note says).

---

## The nine

| archive | block (toc) | menu @ | op | items | item texts (first 30 chars) | last item exit-like | ON_* @ | entries | steps | between | before menu |
| --- | --- | ---: | --- | ---: | --- | --- | --- | ---: | ---: | --- | --- |
| ECL1 | 18 (0) | 312 | 0x15 VERTICAL_MENU | 3 | STRIDE BOLDLY FORWARD! / DISGUISE PARTY AS MONSTERS. / SNEAK, REMAINING UNSEEN | no | @450 ON_GOTO | 12 | 4 | GETTABLE, EXIT, AND | EXIT |
| ECL2 | 9 (0) | 3679 | 0x2B HORIZONTAL_MENU | 3 | FLEE / SURRENDER / ATTACK | no | @3706 ON_GOTO | 2 | 1 | none | PRINTCLEAR |
| ECL2 | 9 (0) | 4141 | 0x2B HORIZONTAL_MENU | 2 | ATTACK / TAKE THE PUNCH | no | @4167 ON_GOTO | 1 | 1 | none | SAVE |
| ECL2 | 15 (1) | 3075 | 0x2B HORIZONTAL_MENU | 4 | COMBAT / WAIT / FLEE / APPROACH | no | @3110 ON_GOTO | 3 | 2 | PRINTCLEAR | PRINTCLEAR |
| ECL2 | 15 (1) | 3896 | 0x2B HORIZONTAL_MENU | 5 | COMBAT / WAIT / FLEE / PARLAY / IGNORE | no | @3937 ON_GOTO | 4 | 2 | PRINTCLEAR | PRINTCLEAR |
| ECL5 | 6 (3) | 1391 | 0x2B HORIZONTAL_MENU | 3 | TIE THEM UP / KILL THEM / LEAVE | yes (leave) | @1423 ON_GOTO | 2 | 1 | none | OR |
| ECL5 | 6 (3) | 2943 | 0x2B HORIZONTAL_MENU | 4 | ACCEPT BLESSING / TALK / LEAVE / KILL THEM | no | @2989 ON_GOTO | 3 | 2 | SAVE | APPROACH |
| ECL8 | 29 (3) | 1202 | 0x2B HORIZONTAL_MENU | 2 | SURRENDER / FIGHT | no | @1229 ON_GOTO | 1 | 2 | SAVE | PRINTCLEAR |
| ECL8 | 29 (3) | 3982 | 0x2B HORIZONTAL_MENU | 3 | RELEASE THEM? / FIGHT? / QUESTION THEM? | no | @4020 ON_GOTO | 2 | 1 | none | PRINTCLEAR |

Item texts are candidate 6-bit decodes from `por_ecl`, not verified game text. "Between" is the mnemonics of the linear instructions between the menu and the ON_*.

---

## Features: the nine against the 117

Shares are of each group (9 and 117). A menu with several exit-like words counts once under each. "Pre-listed" features were fixed in the tool before the run. The fight-word feature is marked POST-HOC.

| feature | value | among the 9 | among the 117 |
| --- | --- | ---: | ---: |
| menu opcode | 0x15 VERTICAL_MENU | 1 of 9 (11.1%) | 10 of 117 (8.5%) |
| menu opcode | 0x2B HORIZONTAL_MENU | 8 of 9 (88.9%) | 107 of 117 (91.5%) |
| item count | 2 | 2 of 9 (22.2%) | 66 of 117 (56.4%) |
| item count | 3 | 4 of 9 (44.4%) | 30 of 117 (25.6%) |
| item count | 4 | 2 of 9 (22.2%) | 19 of 117 (16.2%) |
| item count | 5 | 1 of 9 (11.1%) | 2 of 117 (1.7%) |
| last item exit-like | yes | 1 of 9 (11.1%) | 58 of 117 (49.6%) |
| last item exit-like | no | 8 of 9 (88.9%) | 59 of 117 (50.4%) |
| exit-like word in last item | leave | 1 of 9 (11.1%) | 43 of 117 (36.8%) |
| exit-like word in last item | no | 0 of 9 | 10 of 117 (8.5%) |
| exit-like word in last item | back, exit, none, nothing, stop | 0 of 9 each | 1 of 117 each |
| ON_* immediately after menu | yes | 4 of 9 (44.4%) | 115 of 117 (98.3%) |
| ON_* immediately after menu | no | 5 of 9 (55.6%) | 2 of 117 (1.7%) |
| instructions between (steps) | 1 / 2 / 4 / 7 | 4 / 4 / 1 / 0 of 9 | 115 / 1 / 0 / 1 of 117 |
| instruction before menu | PRINTCLEAR | 5 of 9 (55.6%) | 94 of 117 (80.3%) |
| instruction before menu | GOSUB | 0 of 9 | 16 of 117 (13.7%) |
| instruction before menu | APPROACH, EXIT, OR, SAVE | 1 of 9 each | 0 of 117 each |
| archive | ECL2 | 4 of 9 (44.4%) | 13 of 117 (11.1%) |
| archive | ECL5 | 2 of 9 (22.2%) | 1 of 117 (0.9%) |
| archive | ECL8 | 2 of 9 (22.2%) | 15 of 117 (12.8%) |
| archive | ECL6 | 0 of 9 | 42 of 117 (35.9%) |
| POST-HOC fight-like word in any item | attack, combat, fight, kill (2 each) | 8 of 9 (88.9%) | 43 of 117 (36.8%): attack 32, fight 7, kill 4, combat 0 |
| POST-HOC fight-like word in any item | none | 1 of 9 (11.1%) | 74 of 117 (63.2%) |

The full table, with every value and the archive rows, is in the tool's output.

Exact tails (computed by hand from the counts above, not by the tool): fight-like word, Fisher two-sided p = 0.003 (post-hoc); exit-like last item, one-sided hypergeometric p = 0.026 (pre-listed, uncorrected); item count 3, p about 0.20 (no signal). With about eight pre-listed features, none of these survives a correction for multiple comparisons, and the fight feature was chosen after the look.

---

## What would test it live (not run)

Nothing here was run in an emulator or in DOSBox-X. Two checks would separate the readings. Both need the live game and a save state at the menu.

1. **Fight item in an off-by-one menu.** ECL2 block 9 @4141 is the simplest case: two items (ATTACK / TAKE THE PUNCH) and one entry in the ON_GOTO @4167. Select ATTACK and select TAKE THE PUNCH in turn, and record where each goes (which block or routine, not just the screen). If ATTACK leaves the menu's ON_* and goes to a combat path while TAKE THE PUNCH takes the single entry, the fight-routed reading gains support. If both take the one entry, or neither goes to the ON_*, it is refuted for this menu.
2. **Same item in an equal-count menu.** Repeat with one of the 43 equal-count menus that carry a fight word. The tool writes them to the `population` list in `por_ecl_menu_exceptions.json` (filter on `fight_like_words_any_item`). If the fight item goes through the ON_* there and through a separate path in the -1 menus, the difference is the thing to explain. If the fight item goes the same way in both, the fight shape is not the cause.
3. **The plaza.** Confirm whether choosing any of the three menu items from @312 ever reaches the 12-entry ON_GOTO @450, and where the other paths go. Until then, the +9 is a linear-adjacency counter-example and not a dispatch mismatch.

The test has to be on the menu and its branch as the game runs, not the linear walk. A trace of the choice and the resulting block is the evidence; the linear windows are not.

---

## Caveats

- Nine cases is a small sample. A share that differs between nine and 117 describes the nine.
- The feature list was fixed before the run, except the POST-HOC fight-word feature, which was added after the nine were read. Absence of a feature here is not evidence of no pattern.
- Item strings are candidate 6-bit decodes. A garbled last item can hide an exit-like word or invent one.
- The population and the nine come from the dispatch tool's 8-instruction linear windows. The window length is inherited and was not re-tested. Its choice moves the totals (see the dispatch note).
- "Instruction before the menu" is the previous linear instruction, not a control-flow predecessor.
- Linear walks from byte 22 stop early in 28 of 29 blocks, so menus after a stop are not in the population at all. The nine are a lower bound on the unequal menus in these archives.

---

## Not claimed

- No control flow: no branch is followed, and no "between" instruction is shown to lie on a path.
- No dispatch: no ON_* is shown to be the choice branch of the menu before it.
- No meaning of any menu, item, opcode or selector value. "Fight-like" is a word match on candidate text, not a semantic label.
- No reading of the item strings as verified game text.
- No accepted or playable text, no FRUA event mapping, no module generation.

## Not established

- Why any of the nine entry counts differs from its item count.
- That an exit-like last item marks an unlisted choice.
- That the fight-like item is routed outside the ON_* in the eight -1 menus.
- That any feature separates the nine from the 117.
- That the spec-menus count-driven framing is the game's framing.

---

## Reproduce

```sh
python tools/por_ecl_menu_exceptions.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-menu-exceptions
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_ecl_menu_exceptions.py -q --no-header -p no:cacheprovider
```

The synthetic tests run with no install.
