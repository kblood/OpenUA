# Event prelude compare (T9.3): is the dark ceiling a property of the event's opcodes?

Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.
Date: 2026-11-21. Tool: [`tools/por_event_prelude_compare.py`](../tools/por_event_prelude_compare.py). Test: `tests/test_por_event_prelude_compare.py` (18 pass, including one real-install test on ECL2.DAX). Output (git-ignored): `data/work/por-event-prelude-compare/por_event_prelude_compare.{json,md}`.

## Question

Hypothesis P, from the T9.1 note ([`por-ceiling-event-link.md`](por-ceiling-event-link.md)): the dark ceiling colour seen after stepping onto plane-2 129, 137 or 141 is set by opcodes in the event's own code that those three share and the white or cyan events do not. The T9.1 note showed that the dark colour follows the event text (one colour per text) and that an interior or encounter tag does not separate dark from white. It did not look at the code. This note does, on the static walk of one block.

## Verdict on P: SUPPORTED, in one narrow form only

- **The operand-level form holds on this walk, and only that form.** The three dark events share one literal-argument instruction, `SETUP_MONSTER(#4,#1,#4)`, in the two instructions straight before the string (the window before the string is `EXIT ; SETUP_MONSTER(#4,#1,#4) ; APPROACH ; PRINTCLEAR "<text>"` for 129, 137 and 141). No measured white or cyan event has that instruction in its 15-instruction window. Across the whole walk the literal `(#4,#1,#4)` occurs at exactly three `SETUP_MONSTER` instructions, all three before a dark string.
- **The mnemonic-level form fails.** `SETUP_MONSTER` also sits before cyan 138 and cyan 142 (with the literal `(#6,#1,#6)`), and `APPROACH` before 138. The dark events differ from those controls only in the literal argument, so P as worded ("the opcodes the dark three share") holds only if the literal counts as part of the opcode.
- **The support is weak.** Three dark events against 11 controls. The discriminator was picked from a search of 96 distinct instruction features in the 15-instruction window (23 mnemonics, 61 word references in the same window). The rule that decides "supported" was written into the tool before the run, but the search itself was one pass over all features, so one passing token is what chance would also give some of the time. No causal claim follows. The walk is linear, and the events may branch and enter from elsewhere.

What would make this stronger is a measured colour for an event that the operand form predicts. The two cheapest are 130 and 143, which share `SETUP_MONSTER(#2,#1,#2)` and no `(#4,#1,#4)`. Under P they should not be dark. No colour is measured for either in the T9.1 note. An observation of those two cells (no manipulation) would test the prediction. Neither has been run.

## Inputs and method

- **Source.** `ECL2.DAX`, block 20 (GEO2/20), read from the retail install's POOLRAD folder, read only. Walk framing `spec-menus` from byte 22, reused from [`tools/por_ecl_menu_walk.py`](../tools/por_ecl_menu_walk.py) (the same walk as the menu-walk output). It reaches 762 instructions and stops at `truncated-operand` at byte 7674, which is 0.9965 of the block.
- **Strings.** An event is found by the first 40 characters of its text (whitespace collapsed). Each must match exactly one 0x80 string operand in the walk, so the anchor is the instruction that carries that operand. All 22 event rows (14 scored, 8 unscored; 147 has two texts) matched exactly once.
- **Texts and colours.** The texts and measured colours are the T9.1 note's text table, not re-read from the screen shots. Scored: the dark three (129, 137, 141); the 8 measured white (128, 131, 132, 133, 135, 139, 144, 146) and the 3 measured cyan (17, 138, 142). Unscored: 130, 134, 136, 140, 143, 147 (two texts), 148. Unscored events are listed and used only for the prediction in the last section.
- **Windows.** The 15 instructions before the anchor and the 5 after, in the same linear walk. All 14 scored windows are full (15 and 5) with zero walk gaps. The walk is contiguous from byte 22 to the stop.
- **Scopes.** `anchor`; `before` (15); `before-since-break` (the 15, cut after the last EXIT, RETURN or GOTO inside them); `after` (5). This last-break cut tests whether a feature only lies in the code of an earlier path that the walk then leaves.
- **Families.** `mnem` (the mnemonic), `insn` (mnemonic with operand classes and values, e.g. `SETUP_MONSTER(0x00:#4,0x00:#1,0x00:#4)`), `wordref` (word addresses referenced by code 0x01 or 0x81 operands).
- **Discrimination.** For each scope and family: the features present in all three dark windows (`dark_common`); the features present in every scored window (`shared_all`, excluded because they cannot separate the groups); and `dark_discriminating` = `dark_common` minus the union of the 11 control windows.
- **Verdict rule (in the tool).** Inconclusive when the windows are not comparable. Supported when a dark discriminator in the 15-instruction window also appears in the since-break window. Inconclusive when one appears in some scope only. Contradicted when none appears in any scope.

## Listing (scored and unscored events)

Last 3 instructions before the string, as `mnemonic(operands)` with `#n` a literal byte and `wn` a word reference. Flow breaks are counted in the 15-instruction window. The full 15 and 5 are in the JSON and the tool's Markdown.

| plane 2 | role | colour (T9.1) | anchor offset | last 3 instructions before the string | flow breaks in the 15 (last one) | since-break count |
| ---: | --- | --- | ---: | --- | --- | ---: |
| 129 | dark | dark | 1324 | EXIT() ; SETUP_MONSTER(#4,#1,#4) ; APPROACH() | 1 (EXIT) | 2 |
| 137 | dark | dark | 4263 | EXIT() ; SETUP_MONSTER(#4,#1,#4) ; APPROACH() | 4 (EXIT) | 2 |
| 141 | dark | dark | 4699 | EXIT() ; SETUP_MONSTER(#4,#1,#4) ; APPROACH() | 4 (EXIT) | 2 |
| 128 | control | white | 442 | EXIT() ; COMPARE(w18944,#255) ; IF_NE() | 3 (EXIT) | 2 |
| 131 | control | white | 1608 | COMPARE(w18948,#250) ; IF_EQ() ; GOTO(w41684) | 5 (GOTO) | 0 |
| 132 | control | white | 2762 | IF_EQ() ; EXIT() ; SAVE(#250,w18951) | 3 (EXIT) | 1 |
| 133 | control | white | 2819 | COMPARE(w18952,#250) ; IF_GE() ; GOTO(w42073) | 4 (GOTO) | 0 |
| 135 | control | white | 3127 | IF_EQ() ; EXIT() ; SAVE(#255,w18954) | 3 (EXIT) | 1 |
| 139 | control | white | 4582 | IF_EQ() ; EXIT() ; SAVE(#255,w18959) | 4 (EXIT) | 1 |
| 144 | control | white | 4969 | IF_EQ() ; GOTO(w44166) ; SAVE(#255,w18964) | 2 (GOTO) | 1 |
| 146 | control | white | 5234 | EXIT() ; COMPARE(w18967,#255) ; IF_NE() | 3 (EXIT) | 2 |
| 17 | control | cyan | 5150 | COMBAT() ; SAVE(#255,w19075) ; EXIT() | 3 (EXIT) | 0 |
| 138 | control | cyan | 4386 | GOTO(w43660) ; SETUP_MONSTER(#6,#1,#6) ; APPROACH() | 2 (GOTO) | 2 |
| 142 | control | cyan | 4781 | IF_EQ() ; EXIT() ; SETUP_MONSTER(#6,#1,#6) | 2 (EXIT) | 1 |
| 130 | unscored | - | 1418 | EXIT() ; SETUP_MONSTER(#2,#1,#2) ; APPROACH() | 2 (EXIT) | 2 |
| 134 | unscored | - | 3032 | SETUP_MONSTER(#0,#1,#0) ; DELAY() ; APPROACH() | 3 (EXIT) | 3 |
| 136 | unscored | - | 3411 | SAVE(#251,w18955) ; SAVE(#25,w28129) ; PICTURE(#13) | 4 (EXIT) | 3 |
| 140 | unscored | - | 4623 | COMPARE(w19158,#255) ; IF_EQ() ; EXIT() | 4 (EXIT) | 0 |
| 143 | unscored | - | 4885 | EXIT() ; SETUP_MONSTER(#2,#1,#2) ; APPROACH() | 2 (EXIT) | 2 |
| 147 | unscored | - | 5502 | PRINTCLEAR(S) ; IF_EQ() ; GOTO(w44728) | 5 (GOTO) | 0 |
| 147 | unscored | - | 5440 | SAVE(#5,w28129) ; PICTURE(#9) ; IF_EQ() | 4 (EXIT) | 4 |
| 148 | unscored | - | 6009 | SAVE(#0,w28107) ; SAVE(#75,w28102) ; SETUP_MONSTER(#31,#0,#31) | 3 (EXIT) | 3 |

Two things the table shows. The dark three share the same last three instructions word for word, and the since-break window of each is the same two instructions (`SETUP_MONSTER(#4,#1,#4)`, `APPROACH()`). Also, the cyan 142 window has `SETUP_MONSTER(#6,#1,#6)` directly before the string (no `APPROACH`), so the "setup, approach, text" shape is not the same in every encounter.

## Census of SETUP_MONSTER in the walk (all 12)

| offset | instruction | next instruction | event string within 3 instructions |
| ---: | --- | --- | --- |
| 800 | SETUP_MONSTER(w38951,#2,w28288) | APPROACH | none |
| 1316 | SETUP_MONSTER(#4,#1,#4) | APPROACH | 129 (dark) |
| 1410 | SETUP_MONSTER(#2,#1,#2) | APPROACH | 130 (unscored) |
| 1579 | SETUP_MONSTER(#24,#1,#2) | COMPARE | none |
| 3023 | SETUP_MONSTER(#0,#1,#0) | DELAY | 134 (unscored) |
| 4255 | SETUP_MONSTER(#4,#1,#4) | APPROACH | 137 (dark) |
| 4378 | SETUP_MONSTER(#6,#1,#6) | APPROACH | 138 (cyan) |
| 4691 | SETUP_MONSTER(#4,#1,#4) | APPROACH | 141 (dark) |
| 4774 | SETUP_MONSTER(#6,#1,#6) | PRINTCLEAR | 142 (cyan) |
| 4877 | SETUP_MONSTER(#2,#1,#2) | APPROACH | 143 (unscored) |
| 5704 | SETUP_MONSTER(#6,#2,#6) | DELAY | none |
| 6002 | SETUP_MONSTER(#31,#0,#31) | PRINTCLEAR | 148 (unscored) |

The literal `(#4,#1,#4)` occurs three times in the walk and each of the three is directly before a dark string. The literal `(#6,#1,#6)` sits before two cyan events, so what separates the dark and cyan encounters here is the literal, not the template.

## Discriminating features

Scored windows only (3 dark, 11 control). `search space` is the number of distinct features in the scored windows for that family and scope. `shared by all` features are excluded.

| family | scope | search space | dark common | shared by all (excluded) | dark-discriminating | control-discriminating | dark partial (1-2 of 3, no control) |
| --- | --- | ---: | ---: | ---: | --- | --- | ---: |
| mnem | anchor | 1 | 1 | 1 | none | none | 0 |
| mnem | before | 23 | 5 | 2 | none | none | 1 |
| mnem | before-since-break | 5 | 2 | 0 | none | none | 0 |
| mnem | after | 17 | 4 | 0 | none | none | 0 |
| insn | anchor | 1 | 1 | 1 | none | none | 0 |
| insn | before | 96 | 4 | 1 | SETUP_MONSTER(#4,#1,#4) | none | 17 |
| insn | before-since-break | 10 | 2 | 0 | SETUP_MONSTER(#4,#1,#4) | none | 0 |
| insn | after | 42 | 2 | 0 | none | none | 7 |
| wordref | anchor | 0 | 0 | 0 | none | none | 0 |
| wordref | before | 61 | 0 | 0 | none | none | 21 |
| wordref | before-since-break | 6 | 0 | 0 | none | none | 0 |
| wordref | after | 24 | 2 | 0 | none | none | 0 |

- **Shared by all, excluded (control).** `insn` `before`: `EXIT()` is in every scored window. `mnem` `before`: `M:COMPARE` and `M:EXIT`. These cannot separate the groups by construction.
- **Dark common but not discriminating.** `insn` `before` has 4 features common to the three dark windows: `APPROACH()`, `EXIT()`, `IF_EQ()` and `SETUP_MONSTER(#4,#1,#4)`. The first three also occur in control windows, so only the last is a discriminator. `wordref` `before` shares no word reference across the three dark windows, so the word references do not carry the dark events.
- **Discriminators.** One: `SETUP_MONSTER(#4,#1,#4)`, in `insn` `before` and `insn` `before-since-break`. None in `mnem` or `wordref` at any scope, and none in `anchor` or `after`.
- **Mean Jaccard of the `insn` `before` window sets:** dark with dark 0.231, dark with control 0.136, control with control 0.177. The dark windows overlap each other more than they overlap controls, but control with control (0.177) is close to dark with dark (0.231), so the windows overlap a lot overall and the split is not clean.
- **PICTURE.** `PICTURE` with literal ids (#13 before unscored 136; #9 before 147) appears in the 15-instruction windows of unscored 136, 147 (two texts) and 148, and in none of the 14 scored windows. It does not discriminate among the scored events, and it is not a feature of the dark three.

## Prediction for the unscored events (not a test)

By the operand form, the 8 unscored rows have no `SETUP_MONSTER(#4,#1,#4)` in their 15-instruction window, so they are predicted not dark. That prediction matches the census (no `(#4,#1,#4)` anywhere else in the walk), but it is a prediction, not a result. The T9.1 note measures no colour for these texts. A later walk that measures 130 and 143 (both `(#2,#1,#2)`) would be the first check. The mnemonic-level reading would predict dark for every event with a `SETUP_MONSTER` in its window (among the unscored: 130, 134, 143 and 148), and the scored cyan 138 and 142 already show that reading is wrong. The operand reading predicts none of them dark.

## Limits

- **Linear walk, branching events.** The 15 instructions before a string are the code above it in byte order, not the code that runs before it on the path into the event. `flow breaks` only mark where a linear fall-through is known to end (EXIT, RETURN, GOTO). `ON_GOTO` and the menus are not treated as breaks. No entry offset for any event is known (T2.13 open), so no window is a path.
- **Spec-menus framing.** The walk uses the count-driven framing for 0x15 and 0x2B, which is a census-supported reading, not proven. Under the conservative framing the walk stops at byte 1751 (`ambiguous-framing`), so only the scored events before that byte (128 at 442, 129 at 1324, 131 at 1608) lie inside the conservative walk. The other 11 scored windows exist only under the spec framing.
- **Operand classes are decoder labels.** `0x00` is read as a literal byte (`#n`), `0x01` and `0x81` as word references (`wn`). These are the decoder's GoldBox-derived classes, not verified game semantics. A literal's meaning (monster group, count, slot) is not established, and is not claimed.
- **Small n and an open search.** Three dark events, 11 controls, one block (GEO2/20). Each text is one event, and each text gives one colour class (T9.1), so colour and text are confounded with plane-2 value (T2.14). The one discriminator was chosen from 96 features and the 15-instruction window size is the brief's, not tuned here.
- **Colours are from the T9.1 note.** The 11 control colours come from the in-sample runs (GEO2/20 and the out-of-sample run). They are not re-read from the screenshots in this note.
- **Shots are 2 s after the key.** The colour is read from a shot taken after the text has printed. Code after the string (the `after` scope) can run before or after that shot, depending on what the event does next, and the walk does not say which. The `after` scope has no discriminator in any case.
- **Prelude sharing.** The dark three share their last three instructions, so the windows are not independent. Each dark window carries the same prelude, and that is also why `dark_dark` similarity is high in the `since-break` scope.
- **No manipulation, no run.** No emulator was run and no live state was changed. The next evidence is a measured colour for 130 and 143 from a walk that already exists, or a new unmanipulated walk.

## Related

- [`por-ceiling-event-link.md`](por-ceiling-event-link.md) (T9.1): the colour-by-text table and the test of hypothesis C that this note builds on.
- [`por-observed-text-table.md`](por-observed-text-table.md) (T2.25): the plane-2 to text table.
- [`por-ecl-decoder.md`](por-ecl-decoder.md) and [`tools/por_ecl_menu_walk.py`](../tools/por_ecl_menu_walk.py): the decoder and the spec-menus walk this note reuses.
- [`por-conversion-plan.md`](por-conversion-plan.md), entry T9.3.

`playable: false`. Nothing here establishes a rule of the game.
