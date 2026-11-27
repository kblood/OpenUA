Status: STATIC table and counts. `playable: false`. No emulator, no commit, the install was read only. Observed text is OBSERVED; static text is STATIC; the proposal in section 4 is HYPOTHESIS.

# ECL static events: every plane-2 value, with its static ON_GOTO text

Question (EV1): for GEO2/20 and GEO1/18, what static ON_GOTO text does each plane-2 value of the retail GEO block map to, under each IF branch rule, and how does that compare with the observed text? The converter `tools/por_observed_events.py` builds 18 events from observed text only. This note asks how many more cells a static map could reach, and how many cells depend on the branch rule.

Tool: `tools/ecl_static_events.py` (new). It imports `tools/ecl_ongoto_map.py` (chain finder, walk, `norm`, `check_out`), `tools/por_observed_text_table.py` (`GeoSource`, `census_of`) and `tools/por_ecl.py`. None of them is changed.

Run (output is git-ignored):

    python tools/ecl_static_events.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/ecl-static-events/run-1

Outputs: `data/work/ecl-static-events/run-1/ecl_static_events.json` (full strings, walk status, hashes) and `ecl_static_events.md` (the tables below, with the full text in the JSON).

## 1. Method, in brief

- **Cells and values.** Every nonzero plane-2 value of the block, counted from the install's GEO DAX (`GeoSource.plane2`, read only). GEO2/20: 158 nonzero cells, 22 values. GEO1/18: 179 nonzero cells, 12 values.
- **Selector and map.** `s = v & 0x7F`; entry `s` of the same-numbered ECL block's ON_GOTO (GEO2/20 is the loop chain at `0x00CB` with 21 entries; GEO1/18 is the direct chain at `0x01C2` with 12 entries). A value with `s >= N` is UNREACHABLE.
- **Observed text.** The observed-text tables, doc rule (PRESS and the `(WHAT DO YOU DO?)` prompt are not specific). A value is "single" when it has exactly one distinct string. Distinct strings are counted directly. The GEO1 table's `conflict` flag is False for value 128, which has four strings, so the flag is not used.
- **Static text, three rules, kept separate.** `skip-exit` is the decisive pre-registered rule of `docs/ecl-ongoto-map.md`. `run` and `skip-all` are its sensitivity rules. None is preferred, and no "best" text is produced.
- **Statuses (per value, per rule).** OBSERVED+MATCH and OBSERVED+MISMATCH (one observed string, compared on the first 40 characters as the map tool does). STATIC-ONLY (static text, no single observed string). NO-TEXT (in range, the walk reaches no string under this rule). UNREACHABLE (`s >= N`, or no chain). OBSERVED-CONFLICT (two or more distinct observed strings). The last label is added here because the five labels in the brief do not cover a conflict; it is not scored. Priority is UNREACHABLE, then NO-TEXT, then the observed-based labels.
- **Ambiguous.** A value is ambiguous when its static outcome (text, or no text) differs between rules. The breakdown is by pair of rules, so the `run` rule's effect is visible on its own.

## 2. Headline counts

Values / cells, per rule. The 22 GEO2 values and 158 cells, and the 12 GEO1 values and 179 cells, each sum to the totals in every row.

| block | rule | MATCH | MISMATCH | STATIC-ONLY | NO-TEXT | UNREACHABLE | CONFLICT |
| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |
| GEO2/20 | skip-exit (decisive) | 14 / 125 | 4 / 16 | 2 / 3 | 0 / 0 | 1 / 13 | 1 / 1 |
| GEO2/20 | run | 1 / 1 | 0 / 0 | 0 / 0 | 20 / 144 | 1 / 13 | 0 / 0 |
| GEO2/20 | skip-all | 16 / 53 | 0 / 0 | 2 / 3 | 2 / 88 | 1 / 13 | 1 / 1 |
| GEO1/18 | skip-exit (decisive) | 2 / 2 | 0 / 0 | 6 / 35 | 4 / 142 | 0 / 0 | 0 / 0 |
| GEO1/18 | run | 2 / 2 | 0 / 0 | 1 / 1 | 9 / 176 | 0 / 0 | 0 / 0 |
| GEO1/18 | skip-all | 2 / 2 | 0 / 0 | 6 / 35 | 4 / 142 | 0 / 0 | 0 / 0 |

Read against the observed events (GEO2 only):

- **Observed.** 18 single-string values hold **141** cells (the same 141 as the 18-event count). Under the decisive rule 14 match and 4 mismatch (131, 133, 138, 144).
- **Static-only, extra.** Under the decisive rule, 2 GEO2 values (140 and 143, 3 cells) have a static text and no single observed string. Under `skip-all` it is the same 2 values. Under `run` it is 0. So a static map adds **3 cells** to GEO2, about 2 percent of the 141 observed cells.
- **Static-only, GEO1.** 6 values, 35 cells under the decisive rule. Of these, 5 values (32 cells: 130, 132, 134, 135, 136) are `entry-masked-only`, where the live walks ran the entry event and no own text was seen. One value (1, 3 cells) is `own-no-text`, where an OK own walk showed no text, so the static text there is contrary to the only observation.
- **Value 128 on GEO1** has four observed strings (CONFLICT in the table) and is the entry event. Its static walk reaches EXIT (NO-TEXT) under every rule.
- **Value 149 on GEO2** (13 cells, generic prompt only) is above the 21-entry range (UNREACHABLE under every rule).
- **Value 147 on GEO2** (1 cell, two sentences in one cell) is CONFLICT. Under `skip-all` it has a static text, under the decisive rule it does not.

## 3. Ambiguity (cells that depend on the branch rule)

| block | pair of rules | values | cells |
| --- | --- | ---: | ---: |
| GEO2/20 | skip-exit vs skip-all | 7 | 105 |
| GEO2/20 | skip-exit vs run | 20 | 144 |
| GEO2/20 | skip-all vs run | 18 | 56 |
| GEO1/18 | skip-exit vs skip-all | 3 | 3 |
| GEO1/18 | skip-exit vs run | 5 | 34 |
| GEO1/18 | skip-all vs run | 6 | 35 |

- **Any pair** (the cells of a value whose static outcome differs between at least two rules): **GEO2 144 of 158 cells** (20 values), **GEO1 35 of 179 cells** (6 values). Almost all of this comes from the `run` rule, which reaches a text for only one GEO2 value.
- **The two non-`run` rules only** (decisive and `skip-all`): **GEO2 105 cells** (7 values: 128, 131, 133, 138, 144, 146 and 147) and **GEO1 3 cells** (values 130, 132, 134). Value 146 alone is 72 cells: its static text is the decisive one under `skip-exit` and NO-TEXT under `skip-all` (its walk reaches EXIT). Value 128 (16 cells) is the other case: NO-TEXT under `skip-all` because its walk reaches a nested ON_GOTO.
- **Strict rule** (all three rules give the same text, in range): GEO2 1 value / 1 cell (17, observed), GEO1 2 values / 2 cells (3 and 5, observed). **No STATIC-ONLY value survives the strict rule**, on either block.

## 4. HYPOTHESIS: how a converter flag might use static-only texts

Not a design. Labelled HYPOTHESIS.

- A future flag in the events converter (name not chosen) could add an event for a value that has a static text and no single observed string. The candidates are GEO2 140 and 143 (3 cells) and GEO1 values 1, 130, 132, 134, 135 and 136 (35 cells). The strict rule admits none of them, so a flag that uses static-only texts has to choose a branch rule. The decisive rule is the only one pre-registered, so it is the only defensible choice, and it is the one with the 4 mismatches below.
- The four observed mismatches are the risk. Under the decisive rule, 4 of the 18 single-string GEO2 values (131, 133, 138, 144, 16 cells) carry the wrong static text. That is about 22 percent of the values that can be checked. Their static texts are the guarded-GOTO paths the decisive walk takes (see `docs/ecl-ongoto-map.md`, section 3.1).
- The four mismatches are exactly the values that `skip-all` gets right. `skip-all` was looked at only after its output was seen (the map note says so), so its 16 of 16 is not evidence. The branch rule decides the four mismatches, and no observation settles which rule is correct.
- So a flag would at minimum need: the event labelled with its text source (static, not observed); ambiguous values excluded (any pair); conflicts excluded; off by default; and a fresh live check of the candidate texts (for example 140 "YOU HAVE STUMBLED INTO A TREASURE ROOM." and 143 "YOU HAVE ALERTED THE GUARDS.") before any of them reaches the game. Those two are the cheapest test: they are the only static-only GEO2 values, and both are NO-TEXT under `run`.

## 5. Limits

- Static analysis only. Nothing is run in the game. The walk is the map tool's bounded heuristic, with its IF branch rules; the three rules give different outcomes, which is the point of section 3.
- The observed texts are the tables' 40-character prefixes for matching. Nine of the 18 single-string values are thin (fewer than 3 cells): 17, 133, 136, 137, 138, 139, 141, 142, 148 (`docs/por-event-count.md`).
- The decoders stop after the entries in both blocks (GEO2 at `0x1DFA`, 5 tail bytes; GEO1 at `0x1957`, 63 tail bytes), so the ON_GOTO entries are fully decoded but the tail is not.
- The GEO1 observed walks are OWN walks of the block; `entry-masked-only` values have no own text at all, so their static text has no observation to check against.

## 6. Tests

`python -m pytest tests/test_ecl_static_events.py -q --no-header -p no:cacheprovider`: 13 passed, 0 skipped. Twelve tests use synthetic data (a hand-written instruction stream with three branch outcomes, and tiny observed tables). One real-install test checks the headline counts, the four mismatches, the 149 range rule, and the strict rule against the install and the two observed tables.

## 7. Tables

Per-value rows for each block, copied from `ecl_static_events.md`. Texts are the first 40 characters. `ambiguous` is "yes" when the static outcome differs between rules.

## GEO2.DAX/20 (ECL ECL2.DAX/20, loop chain at 0x00CB, 21 entries)

| value | sel | cells | observed | static skip-exit | static run | static skip-all | status skip-exit | status run | status skip-all | ambiguous |
| ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 17 | 17 | 1 | single: YOU ARE JUST NORTH OF THE ENTRY TO THE O | YOU ARE JUST NORTH OF THE ENTRY TO THE O | YOU ARE JUST NORTH OF THE ENTRY TO THE O | YOU ARE JUST NORTH OF THE ENTRY TO THE O | OBSERVED+MATCH | OBSERVED+MATCH | OBSERVED+MATCH | no |
| 128 | 0 | 16 | single: YOU HAVE ENTERED THE MONSTER-CRAWLING SL | YOU HAVE ENTERED THE MONSTER-CRAWLING SL | - | - | OBSERVED+MATCH | NO-TEXT | NO-TEXT | yes |
| 129 | 1 | 6 | single: SEVERAL ORCS ARE ARGUING OVER SOME PAPER | SEVERAL ORCS ARE ARGUING OVER SOME PAPER | - | SEVERAL ORCS ARE ARGUING OVER SOME PAPER | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 130 | 2 | 4 | single: A HEALTHY-LOOKING GOBLIN IS INSTRUCTING  | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING  | - | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING  | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 131 | 3 | 6 | single: YOU BURST INTO AN ELEGANTLY PANELLED ROO | 'YOU HAVE DONE WELL. GIVE ME THE POTION  | - | YOU BURST INTO AN ELEGANTLY PANELLED ROO | OBSERVED+MISMATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 132 | 4 | 4 | single: THE ROOM IS DIRTY AND HAS A STRONG AND U | THE ROOM IS DIRTY AND HAS A STRONG AND U | - | THE ROOM IS DIRTY AND HAS A STRONG AND U | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 133 | 5 | 2 | single: YOU HAVE ENTERED A VERY UNCLEAN STABLE.  | YOU FIND A LONG LEATHER BAG. WILL YOU OP | - | YOU HAVE ENTERED A VERY UNCLEAN STABLE.  | OBSERVED+MISMATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 134 | 6 | 4 | single: YOU INTERRUPT SOME FEEDING KOBOLDS. | YOU INTERRUPT SOME FEEDING KOBOLDS. | - | YOU INTERRUPT SOME FEEDING KOBOLDS. | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 135 | 7 | 9 | single: YOU WANDER IN THE OLD HEMP MARKET. MONST | YOU WANDER IN THE OLD HEMP MARKET. MONST | - | YOU WANDER IN THE OLD HEMP MARKET. MONST | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 136 | 8 | 1 | single: SEATED AT A TABLE IS A RAGGED OLD WOMAN. | SEATED AT A TABLE IS A RAGGED OLD WOMAN. | - | SEATED AT A TABLE IS A RAGGED OLD WOMAN. | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 137 | 9 | 2 | single: A LARGE ORC RAISES HIS HEAD AND SNARLS,  | A LARGE ORC RAISES HIS HEAD AND SNARLS,  | - | A LARGE ORC RAISES HIS HEAD AND SNARLS,  | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 138 | 10 | 2 | single: SOME HOBGOBLINS ARE ARGUING OVER A PILE  | YOU FIND A LARGE NUMBER OF VALUABLES. | - | SOME HOBGOBLINS ARE ARGUING OVER A PILE  | OBSERVED+MISMATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 139 | 11 | 1 | single: YOU HAVE ENTERED A SMALL STORAGE ROOM. | YOU HAVE ENTERED A SMALL STORAGE ROOM. | - | YOU HAVE ENTERED A SMALL STORAGE ROOM. | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 140 | 12 | 1 | no-ok-cell | YOU HAVE STUMBLED INTO A TREASURE ROOM. | - | YOU HAVE STUMBLED INTO A TREASURE ROOM. | STATIC-ONLY | NO-TEXT | STATIC-ONLY | yes |
| 141 | 13 | 3 | single: GUARDS RUN TO INTERCEPT YOU. | GUARDS RUN TO INTERCEPT YOU. | - | GUARDS RUN TO INTERCEPT YOU. | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 142 | 14 | 1 | single: YOU INTRUDE ON A GATHERING OF MONSTER LE | YOU INTRUDE ON A GATHERING OF MONSTER LE | - | YOU INTRUDE ON A GATHERING OF MONSTER LE | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 143 | 15 | 2 | no-ok-cell | YOU HAVE ALERTED THE GUARDS. | - | YOU HAVE ALERTED THE GUARDS. | STATIC-ONLY | NO-TEXT | STATIC-ONLY | yes |
| 144 | 16 | 6 | single: THIS LARGE ROOM IS APPARENTLY EMPTY. | YOU FIND A LOOSE FLOORBOARD. PRYING IT U | - | THIS LARGE ROOM IS APPARENTLY EMPTY. | OBSERVED+MISMATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 146 | 18 | 72 | single: YOU HAVE ENTERED THE MYSTERIOUS BUILDING | YOU HAVE ENTERED THE MYSTERIOUS BUILDING | - | - | OBSERVED+MATCH | NO-TEXT | NO-TEXT | yes |
| 147 | 19 | 1 | conflict (2 strings) | I AM SORRY, BUT I HAVE NOTHING TO SELL N | - | A MAN HURRIES FORWARD. 'I AM SORRY, NOBL | OBSERVED-CONFLICT | NO-TEXT | OBSERVED-CONFLICT | yes |
| 148 | 20 | 1 | single: SOME MONSTERS ARE TOSSING A SACK OF GRAI | SOME MONSTERS ARE TOSSING A SACK OF GRAI | - | SOME MONSTERS ARE TOSSING A SACK OF GRAI | OBSERVED+MATCH | NO-TEXT | OBSERVED+MATCH | yes |
| 149 | 21 | 13 | generic-only | - | - | - | UNREACHABLE | UNREACHABLE | UNREACHABLE | no |

## GEO1.DAX/18 (ECL ECL1.DAX/18, direct chain at 0x01C2, 12 entries)

| value | sel | cells | observed | static skip-exit | static run | static skip-all | status skip-exit | status run | status skip-all | ambiguous |
| ---: | ---: | ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 1 | 3 | own-no-text | THE AUCTIONEER CRIES 'CREATURES OF ALL A | - | THE AUCTIONEER CRIES 'CREATURES OF ALL A | STATIC-ONLY | NO-TEXT | STATIC-ONLY | yes |
| 3 | 3 | 1 | single: OVER THIS DOOR IS A CRUDE SIGN SAYING, ' | OVER THIS DOOR IS A CRUDE SIGN SAYING, ' | OVER THIS DOOR IS A CRUDE SIGN SAYING, ' | OVER THIS DOOR IS A CRUDE SIGN SAYING, ' | OBSERVED+MATCH | OBSERVED+MATCH | OBSERVED+MATCH | no |
| 5 | 5 | 1 | single: THIS IS A SMALL SHRINE. SYMBOLS OF BANE  | THIS IS A SMALL SHRINE. SYMBOLS OF BANE  | THIS IS A SMALL SHRINE. SYMBOLS OF BANE  | THIS IS A SMALL SHRINE. SYMBOLS OF BANE  | OBSERVED+MATCH | OBSERVED+MATCH | OBSERVED+MATCH | no |
| 11 | 11 | 54 | own-no-text | - | - | - | NO-TEXT | NO-TEXT | NO-TEXT | no |
| 128 | 0 | 2 | conflict (4 strings) | - | - | - | NO-TEXT | NO-TEXT | NO-TEXT | no |
| 130 | 2 | 1 | entry-masked-only | THE BAR LOOKS LIKE IT WAS DESTROYED BY E | - | YOU HAVE ENTERED A CROWDED TAVERN. | STATIC-ONLY | NO-TEXT | STATIC-ONLY | yes |
| 132 | 4 | 1 | entry-masked-only | A YOUNG WOMAN COMES FORWARD 'WE PROVIDE  | A YOUNG WOMAN COMES FORWARD 'WE PROVIDE  | THIS IS A HIDDEN TEMPLE OF ILMATER. YOU  | STATIC-ONLY | STATIC-ONLY | STATIC-ONLY | yes |
| 134 | 6 | 1 | entry-masked-only | MANY CREATURES HAVE GATHERED. THE ROBED  | - | A ROBED ORC IS SITTING HERE. WHAT DO YOU | STATIC-ONLY | NO-TEXT | STATIC-ONLY | yes |
| 135 | 7 | 15 | entry-masked-only | AN ABANDONED SHOP. BROKEN SHELVES ARE AL | - | AN ABANDONED SHOP. BROKEN SHELVES ARE AL | STATIC-ONLY | NO-TEXT | STATIC-ONLY | yes |
| 136 | 8 | 14 | entry-masked-only | A DECAYED BUILDING LEFT TO THE RATS. | - | A DECAYED BUILDING LEFT TO THE RATS. | STATIC-ONLY | NO-TEXT | STATIC-ONLY | yes |
| 137 | 9 | 80 | entry-masked-only | - | - | - | NO-TEXT | NO-TEXT | NO-TEXT | no |
| 138 | 10 | 6 | entry-masked-only | - | - | - | NO-TEXT | NO-TEXT | NO-TEXT | no |

Texts are the first 40 characters, upper-cased, as the map tool compares them. The JSON holds the full static and observed strings.
