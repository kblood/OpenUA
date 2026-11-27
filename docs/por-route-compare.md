Status: ORIGINAL-VS-DESIGN TABLE for scripted route A (T12.20). Original side only: the design is read from the route file, not run. `playable: false`.

# Route A: original against design, key by key

This note answers the M5 gate question "do the slice's events behave as in the original on a scripted route" for the one route that was walked on the original. It sets what the route file says the design does against what the DOSBox-X run showed, index by index. It says nothing about the design at run time: no DOS FRUA run, no OpenUA run.

Tool: [`tools/por_route_compare.py`](../tools/por_route_compare.py). Tests: [`tests/test_por_route_compare.py`](../tests/test_por_route_compare.py) (24 pass: 23 synthetic, 1 real-data). Run:

```
python tools/por_route_compare.py
```

The defaults read `data/work/por-slice-route/run1/route.json` and `data/work/por-route-live/run1/` (records and screenshots), and write `data/work/por-route-compare/run1/comparison.json` and `comparison.md` (git-ignored). Output is deterministic; the run reads only.

Inputs: [por-route-live.md](por-route-live.md) (the observations), [por-slice-route.md](por-slice-route.md) (the route and its design expectations).

## Method

**Screenshots.** Each window PNG (656 x 459) is decoded with the repo's own reader (`tools/por_view_tiles.py`: `read_png`, `to_ega_frame`). The 640 x 400 client sits at origin (8, 51), pixel-doubled, so the 320 x 200 EGA frame is the reading unit. Shot names are never used. Four features are read from the frame:

| feature | region (frame) | rule | measured on run1 |
| --- | --- | --- | --- |
| view | right panel, rows 4..119, cols 160..315 | share of EGA 8 (dark grey): combat at >= `COMBAT_GREY_MIN` 0.5, map at <= `MAP_GREY_MAX` 0.05, else unknown | map 0.0 (80 shots); combat 0.91 (1 shot) |
| bar | bottom bar, rows 192..199 | ground = most common colour there. No ink: empty. Grey ground: combat-command. Black ground with only white ink: press-enter. Black ground with green and white ink: map-command if the ink reaches column >= `MAP_BAR_RIGHT_MIN` 227, else encounter-choice. Else unknown | map-command right edge 263 (76 shots); encounter-choice 183 and 191 (2); press-enter 271 (1); combat-command 263 (1); empty (1) |
| pane | message pane, rows 136..179, cols 8..311 | count of green (EGA 10) text ink: text at >= `MSG_TEXT_MIN` 100, empty at 0, else unknown. A SHA-256 of the pane pixels is kept | empty 0 px (66 shots); text 417 to 2206 px (15 shots) |
| class | from the above | combat (combat view); encounter (map view, encounter-choice bar); map (map view, other known bar); unknown otherwise | 1 combat, 2 encounter, 78 map; no unknown |

The thresholds sit in gaps that the run leaves open (the bar edge between 191 and 263, the pane between 0 and 417). They are stated constants fitted to these shots, not game constants. A class is never guessed: an unreadable feature gives "unknown".

**Sequence and carry-over.** The records are read in file order. The first send of a key that was eaten by a random-encounter menu is kept but marked superseded, and not classified: its screenshot file was overwritten by the resend. An extra shot named `x<NNN>-<label>` (the flee key, not in the records) is placed just before the last record of index NNN. A pane whose pixels equal the previous screenshot's pane is a **carry-over**: the original keeps the last text on screen, so it is not a new message.

**Observed kinds** per index: `combat`, `encounter`, `message` (a new pane text), `area` (the map field `[GEO file, block]` changed), `unknown`.

**Design kinds** per index: the route record numbered `n = index + 1` (the route numbers its 92 design keys; the PoR list has the same total, so the numbering is shared). `message` maps to message, `combat` to combat, `passage` to area.

**Passage pairs.** A design passage into area A pairs with an observed area change into A at the same index (offset 0) or one index later (offset 1: the one-step-early reading, route flag D1). Area 11 is the field `GEO3`, area 10 is `GEO2` (docs/por-route-live.md). A message on the transfer into area 11 is the design's arrival text (route, "established": id 19). A message on any other transfer is not attributed.

**Verdict per index** (0 to 91):

- `not-sent`: no record for the index.
- `agree`: the same kinds on both sides (including none).
- `agree (one step offset)`: a paired passage, one index apart.
- `design-only`: the design fires a kind the original did not show.
- `original-only`: the original shows a kind the design lacks.
- `different-kind`: both sides differ (none in this run).
- `not-comparable`: the observed class is unknown, or the PoR key list differs from the design before this key and no kind differs (so no cell-level comparison exists).

**Position.** Expected (cell, facing) is the design state at the same index when the PoR keys equal the design keys up to that key. A PoR-only key expects the segment's last design state. Otherwise there is no expectation.

## Validation of the classifier

The viewed facts below were checked by eye on the window images. They are the validation set, not classifier input. 19 of 19 checks agree.

| index | viewed | classified |
| ---: | --- | --- |
| 4 | text, encounter bar | text, encounter-choice |
| 20, 22, 26, 69, 76, 79 | empty message window, map bar | empty, map-command (six indices, two checks each) |
| 45, 48 | text | text (both) |
| 82 | text, press-enter bar | text, press-enter |
| 83 | combat view | combat |

The bar of 45 and 48 was not stated, so those two checks are on the pane only. Index 48's bar is empty (no ink), with the text partly printed; the classifier reads that as the empty bar, not as a fault.

## Results

**Verdicts per index** (92 indices; 78 sent, 14 not sent):

| verdict | count |
| --- | ---: |
| agree | 64 |
| agree (one step offset) | 2 |
| design-only | 6 |
| original-only | 4 |
| different-kind | 0 |
| not-comparable | 2 |
| not-sent | 14 |

**Per cell plane-2 value** (sent indices):

| plane 2 | verdicts |
| ---: | --- |
| 0 | agree 57, agree (one step offset) 1, original-only 3 |
| 25 | agree (one step offset) 1, not-comparable 2 |
| 128 | agree 6, design-only 6 |
| 129 | agree 1, original-only 1 |

**Positions** (80 record lines): 74 match, 3 mismatch, 3 with no expectation. The mismatches are the two superseded first sends (indices 5 and 58) and the PoR-only gateway step (index 45). The 3 without expectation are indices 46 to 48 (the A4 landing, where the PoR key list differs from the design's). The 74 matches agree with the figure in por-route-live.md.

**Non-agree indices:**

| index | key | plane 2 | verdict | what the original showed |
| ---: | --- | ---: | --- | --- |
| 4 | up | 0 | original-only | random encounter menu with new text |
| 20 | up | 128 | design-only | nothing |
| 22 | up | 128 | design-only | nothing |
| 26 | up | 128 | design-only | nothing |
| 44 | up | 0 | agree (one step offset) | nothing; the transfer is one index later |
| 45 | up | 25 | agree (one step offset) | transfer into area 11 with the gateway text |
| 46 | left | 25 | not-comparable | nothing new (carry-over); landing walk differs |
| 47 | left | 25 | not-comparable | nothing new (carry-over); landing walk differs |
| 48 | up | 0 | original-only | transfer back to area 10 with a new text |
| 57 | up | 0 | original-only | random encounter menu with new text |
| 69 | up | 128 | design-only | nothing |
| 76 | up | 128 | design-only | nothing |
| 79 | up | 128 | design-only | nothing |
| 83 | enter | 129 | original-only | combat view (orc fight) |
| 21, 23, 27, 70, 77, 80, 84 to 91 | — | — | not-sent | no key was sent (no message on screen, or after the fight) |

Indices 5 and 58 agree on their resend. Their first sends are superseded (encounter menu, per the live run).

**Design defects the data supports** (the tool's `defects` list; each is a claim about the design, backed by the indices):

- **D1, value-128 hooks are not per-cell text.** Indices 20, 22, 26, 69, 76 and 79 are design-only: the design fires the value-128 text, the original showed nothing. Six sends, no text. The re-entry at index 48 does show text, which fits the area-entry reading in por-slice-route.md. Limit: a one-time or flag-gated text on these cells is not excluded.
- **D2, the passage fires one step early (route flag D1).** Indices 44 and 45: the design fires at 44, the original transfers at 45. Limit: one walk.
- **D3, the design has no random encounters.** Indices 4 and 57: encounter menus with no design counterpart. Trigger, odds and monster lists are not established.
- **D4, the orc combat starts at a different cell.** The original opened combat on the dismissal of the value-129 text at (13,1), index 83. The design's combat is at (11,0), index 91, which this run did not reach.
- **D5, the return to area 10 shows text the design does not write.** Index 48: the original shows a text on the transfer back; the route lists it as not converted.

Index 82 (the value-129 text, with the press-enter bar) agrees: that design hook is supported.

## Limits

- **One run, one walk.** Nothing here is repeated, and the orc fight is not played through.
- **Screen classes are heuristic.** They are pixel bands fitted to these shots, checked against 19 viewed facts. They say what the window showed when the shot was taken (about two seconds after the key), not why.
- **Carry-over is indistinguishable from a repeat.** Identical pane pixels mean "the same text is still shown". A second firing of the same text with no clear between would read as carry-over. Index 58's resend shows the flee text carried over, not a new firing.
- **Superseded first sends have no screenshot of their own.** Their shot file was overwritten by the resend, so the encounter menu that ate the key is known from the live notes, not from pixels.
- **The arrival-text attribution is a stated assumption.** It rests on the route's "established" list, not on a field of the route record. It affects only index 45.
- **The design side is the route file's reading.** Position expectations are the route's own cell walk. A route that is wrong is reported as a difference, which is the point of the table, but the tool does not say which side is wrong.
- **Not run:** no emulator, no game, no key, no screenshot taken. Only the existing window PNGs were read.

`playable: false`.
