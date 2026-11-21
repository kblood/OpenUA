# Ceiling colour and the event that fires on entry (T9.1)

Status: HYPOTHESIS. playable: false. Association only; no cause is claimed.
Date: 2026-11-21. Tool: [`tools/por_ceiling_event_link.py`](../tools/por_ceiling_event_link.py). Test: `tests/test_por_ceiling_event_link.py` (32 pass: synthetic, plus one real-data test that skips when the data folders are absent). Output (git-ignored): `data/work/por-ceiling-event-link/por-ceiling-event-link.{json,md}`.

## Question

Hypothesis C (from the T2.14 and T2.9 notes): the ceiling colour after walking into a cell (dark, white or cyan) is set by the event that fires on entering it, an interior or encounter scene, and not by the GEO cell. The dark colour was seen on plane-2 values 129, 137 and 141, whose live texts are an orc argument, an orc in his home and guards. Can the existing evidence test this, without a new live run?

## Inputs and method (existing files only, read only)

- The two ceiling-walked reports (`ev-reload1` and `ev-reload2` in one block, GEO2/20; and `ev-oos-ceiling` in six other blocks). 131 walked records in all, 101 measurable.
- The text-gate outputs for the same runs (`gate-reload12`, `gate-oos-ecl2`), joined by (run, index). The join also checks block, x, y and facing. 131 of 131 joined and matched.
- The observed-screen-class output, joined to each record's AFTER shot by (run, file). 131 of 131 joined.
- Each event string is tagged interior, encounter, outdoor or other by reading the text (the tags are listed in `EVENT_TAGS` in the tool, with a reason each). A record is interior-or-encounter when all its event strings carry those tags. The PRESS prompt and the bare "(WHAT DO YOU DO?)" prompt are not event text.

**The word "measurable" needs care.** The ceiling tool's flag means the AREA command bar is on the screen and the view is not covered. It does not mean the message pane is empty. The screen tool calls the AREA-bar screens with text in the pane `map-view-with-text`, and the AREA-bar screens with an empty pane `map-view-empty-pane`. Only the PRESS prompt screens are event screens. The brief assumed that event screens are "not-a-map-view". That is not what the data shows: the measurable dark shots are all AREA-bar map views with event text on the pane.

## Result

**Colour and screen, all 131 records:** dark 23, white 74, cyan 4, unmeasurable 30. Screen kinds: map-view-with-text 85, map-view-empty-pane 41, event-prompt-screen 5.

**Dark shots (23).** All 23 are map views (AREA bar) with event text on the pane. None has an empty pane, none is a PRESS-prompt event screen, and none lacks event text. The texts are three strings:

- "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS." (plane-2 129, 12 shots: 6 in `ev-reload1`, 6 in `ev-oos-ceiling`)
- "A LARGE ORC RAISES HIS HEAD AND SNARLS, 'HOW DARE YOU BREAK INTO OUR HOME?'" (plane-2 137, 9 shots: 2 and 7)
- "GUARDS RUN TO INTERCEPT YOU." (plane-2 141, 2 shots, both in `ev-reload1`)

All 23 are interior-or-encounter by the tags. So "dark implies interior or encounter text" holds on this data.

**The converse fails.** Of 57 measurable interior-or-encounter shots, 34 are not dark: 31 white and 3 cyan. Every one of the 34 comes from the two in-sample runs (GEO2/20):

| event text (prefix) | tag | measurable colour |
| --- | --- | --- |
| YOU HAVE ENTERED THE MYSTERIOUS BUILDING ... ROPE GUILD | interior | white 17 |
| THIS LARGE ROOM IS APPARENTLY EMPTY | interior | white 6 |
| THE ROOM IS DIRTY AND HAS A STRONG AND UNPLEASANT ODOR | interior | white 4 |
| YOU HAVE ENTERED A VERY UNCLEAN STABLE | interior | white 2 |
| YOU BURST INTO AN ELEGANTLY PANELLED ROOM | interior | white 1 |
| YOU HAVE ENTERED A SMALL STORAGE ROOM | interior | white 1 |
| SOME HOBGOBLINS ARE ARGUING OVER A PILE OF GOLD | encounter | cyan 2 |
| YOU INTRUDE ON A GATHERING OF MONSTER LEADERS | encounter | cyan 1 |

So a room, a building or a stable entered by the party is white as often as not. "Interior means dark" is not the rule.

**Within each event text the colour is one class.** Of the 14 texts with a measurable shot, every one gives a single colour class (dark, white or cyan). So the colour is a function of the text in these records. That fits "the event sets the colour", but plane-2 and the text are one-to-one here (T2.14), so the event and the plane-2 value cannot be separated.

**Other checks.** No dark record lacks text. The two white outdoor texts (the slums, value 128; the hemp market, 135) and the 13 white records with no text (value 149, empty pane) give no dark shot. The slums text is in RAM on 21 white shots, but the pane is empty on screen 2 s after the key.

## Verdict on hypothesis C

**CONTRADICTED**, in the form the brief states (dark is the interior or encounter scene, and interior or encounter scenes are dark). Half of that claim holds (all 23 dark shots are interior-or-encounter), and the other half fails (34 of 57 measurable interior-or-encounter shots are white or cyan). The rule and the counts are in the tool's JSON (`hypothesis.verdict_rule`, `interior_encounter_test`).

The weaker claim, that the event decides the colour, is consistent with the data: the same event text gives one colour class in all 14 texts with a measurable shot. A contradiction of the weaker claim would need one text with two colours, and none exists here. Plane 2 and the text are one-to-one, so this does not separate the event from the plane-2 value.

## Limits

- **The counterexamples come from the in-sample runs only.** The out-of-sample run (`ev-oos-ceiling`, six other blocks) has 13 dark shots, all interior-or-encounter, and 5 white shots, all on the slums text (outdoor). It has no measurable interior-or-encounter shot that is white or cyan, so it cannot test the converse. The contradiction therefore rests on one block (GEO2/20), two runs, and the same screenshots that the ceiling and screen tools already read.
- **Small n.** 23 dark shots on three texts. The 34 counterexamples sit on eight texts, most of them with 1 to 6 shots.
- **Scene tags are a reading of text.** They are labels for this test, not game attributes. Re-tagging a text would move its shots across the test's line; the verdict changes only if the white interior texts (rooms, a building, a stable) were re-tagged as outdoor or other, and that is not a reading of the text.
- **Plane 2 and the text are one-to-one** in these runs. The data cannot tell "the event sets the colour" from "the plane-2 value sets the colour".
- **Shots are 2 s after the key.** A pane may still have been printing. An empty pane is not evidence that no message was shown, and value 128 shows exactly that case.
- **No live test was run, and this note does not propose a manipulation.** A live test would pre-set a different event (a save or overlay edit), so it would test a different thing from a walk as it happened. Any follow-up needs a new, unmanipulated walk that includes measurable interior-or-encounter cells; the out-of-sample run did not contain any.
- The p-values from the ceiling note are not repeated here; this test is a count, not a significance test.

## Related

- [`por-ceiling-outcomes.md`](por-ceiling-outcomes.md) (T2.8, and the 2026-11-20 out-of-sample update)
- [`por-observed-screen-class.md`](por-observed-screen-class.md) (T2.29): screen kinds and the combat screen on 129
- [`por-observed-text-table.md`](por-observed-text-table.md) (T2.25): the plane-2 to text table
- [`por-conversion-plan.md`](por-conversion-plan.md), entries T2.9, T2.14, T2.28, T2.29 and T9.1

`playable: false`. Nothing here establishes a rule of the game.
