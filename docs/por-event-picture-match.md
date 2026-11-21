# Event picture match (T9.4): does the SETUP_MONSTER operand name the picture?

Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.
Date: 2026-11-21. Tool: [`tools/por_event_picture_match.py`](../tools/por_event_picture_match.py). Test: `tests/test_por_event_picture_match.py` (19 pass, including one real-data test that reads the retail install and the event-probe runs read only). Output (git-ignored): `data/work/por-event-picture-match/por_event_picture_match.{json,md}`.

## Question

Hypothesis Q: the first operand of `SETUP_MONSTER` (or the operand of a `PICTURE` next to an event string in the ECL2/20 walk) is the id of the picture block shown in the left pane of that event's screen. The live shots show a picture there: the goblin for 130, a man in a purple robe for 131, the orc for 129. This note tests Q offline against the event-probe shots and the install's art archives.

## Verdict on Q: INCONCLUSIVE

- **Seven events have the operand equal to a matched block id, four rows differ.** Equal: 129, 137, 141 (PIC4, operand 4), 138, 142 (PIC6, operand 6), 134 (block 0, operand 0), 148 (block 31, operand 31). Differ: 131 (HEAD2/HEAD3 block 8, nearest operand `SETUP_MONSTER(#24,...)`), 136 (HEAD2 block 25, `PICTURE(#13)`), and 147 twice (HEAD2 block 5, `PICTURE(#9)`).
- **The chance baseline is as high as the result.** A block id is a small number, and the walk's literal `SETUP_MONSTER`/`PICTURE` operands mostly are block ids of the same family. The expected number of equal rows by chance is 5.89 of 11 scored rows, against 7 observed. The verdict rule needs at least twice the chance expectation for SUPPORTED, so the result is INCONCLUSIVE, not supported.
- **The HEAD-archive events do not fit.** The three events whose picture comes from HEAD2 (131, 136, 147) have operands that differ from the block id. Whether the game loads those pictures from a HEAD archive at all is not established.
- **The clearest cases are the three dark events.** 129, 137 and 141 all show PIC block 4 in every matched shot, and all three sit directly after `SETUP_MONSTER(#4,#1,#4)`. This matches the picture of the orc. It is one archive and one literal, so it supports the link only for that group.

Q is not contradicted by these data, and not supported beyond chance. No causal claim follows.

## Inputs and method

- **Events.** The event-probe run folders under `data/work/por-text` (13 runs, 215 cells). Cells with status `ok` contribute their AFTER shot and, when present, their AFTER-KEYS shot: 191 shots in all. Cells with status `failed` (25), `not-run` (8) and `abnormal-recovered` (1) are skipped. The plane-2 value is the one the GEO block holds at the cell (read through `tools/por_ceiling_walked.analyse`). The probe's own note agrees with the GEO value in every cell (0 mismatches).
- **Screen.** Each shot is decoded to the 320x200 EGA index frame with `tools/por_view_tiles` (`read_png`, `to_ega_frame` at the client origin (8, 51)). Every shot decodes; none is off-palette.
- **Art blocks.** Every renderable archive of the install in the families PIC, CPIC, HEAD, CHEAD, SPRIT, BODY and CBODY, decoded with the layout that `tools/por_pic_decode.py` chooses per file (`anim-xor` for PIC, `anim-plain` for SPRIT, `frame17-single` for the rest). That is 1,094 frames over the whole install, including the duplicate PIC1/PIC2 and HEAD2/HEAD3 blocks.
- **Pane.** The picture pane is assumed at the view origin (24, 24), the same origin as the first-person view. Each block frame is placed at that anchor and compared with the screen crop of its size. A radius-2 search around the origin runs only when the origin finds no match. In practice all 58 matched shots matched at the origin; the radius-2 search ran on 133 shots and found nothing, so it contributed no match. The frame sizes seen are 88x88 and 88x40, which is consistent with a picture drawn at the origin and not scaled.
- **Match rule.** A candidate is a MATCH when, under a per-index palette mapping learned from the pixels, at least 98% of the pixels agree, the mapping is bijective over at least 3 colours, and the frame has at least 400 pixels. Identity (screen index equal to block index) is reported separately. Every reported MATCH has agreement 1.0 and identity 1.0, so the game palette is the block palette in these shots.
- **Walk.** The ECL2/20 walk (spec-menus framing, 762+ instructions, stopping at a truncated operand at byte 7674, 0.9965 of the block) is reused through `tools/por_event_prelude_compare` (`EVENTS`, `locate`, `window`). For each of the 22 event rows with a unique string, the nearest `SETUP_MONSTER` or `PICTURE` is taken from the 15 instructions before the string, then from the 5 after. Its literal first operand is compared with the block ids and TOC indices of the matched frames.
- **Chance baseline.** For each scored row, the share of the walk's census of literal `SETUP_MONSTER`/`PICTURE` operands that are block ids of the matched family. The sum over rows is the expected number of equal results by chance.

## Pictures per plane-2 value (after shots)

| plane 2 | status | shots | matched | distinct pictures | archive (block id) |
| ---: | --- | ---: | ---: | ---: | --- |
| 129 | picture | 12 | 12 | 1 | PIC1/PIC2 block 4 (88x88) |
| 130 | conflict | 16 | 15 | 2 | PIC1/PIC2 block 2 (13 shots); PIC1/PIC2 block 4 (2 shots) |
| 131 | picture | 7 | 6 | 1 | HEAD2/HEAD3 block 8 (88x40) |
| 134 | picture | 5 | 4 | 1 | PIC2/PIC7/PIC8 block 0 (88x88) |
| 136 | picture | 5 | 2 | 1 | HEAD2 block 25 (88x40) |
| 137 | picture | 13 | 9 | 1 | PIC1/PIC2 block 4 |
| 138 | picture | 6 | 2 | 1 | PIC1/PIC2 block 6 |
| 141 | picture | 2 | 2 | 1 | PIC1/PIC2 block 4 |
| 142 | picture | 1 | 1 | 1 | PIC1/PIC2 block 6 |
| 147 | picture | 1 | 1 | 1 | HEAD2 block 5 (88x40) |
| 148 | picture | 1 | 1 | 1 | PIC2/PIC5 block 31 |
| 128, 132, 133, 135, 139, 144, 146, 17, 149 | no-picture | 1 to 36 each | 0 | 0 | none (pane shows the map view) |
| 140, 143 | not-measured | 0 | 0 | 0 | the only records are abnormal-stuck |

Values 3, 9 and 13 show a picture (one shot each) but have no event string in the walk table, so they are not compared. Values 1, 4, 5, 6, 7, 11, 74 and 75 are no-picture and not in the walk table.

## Operands against the matched pictures

| index | plane 2 | text (40 chars) | matched picture | nearest operand | literal | equal block id | chance | result |
| ---: | ---: | --- | --- | --- | ---: | --- | ---: | --- |
| 0 | 129 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. | PIC1/PIC2 block 4 | SETUP_MONSTER, before, distance 1 | 4 | yes | 0.63 | operand-equals-block-id |
| 1 | 137 | A LARGE ORC RAISES HIS HEAD AND SNARLS, ... | PIC1/PIC2 block 4 | SETUP_MONSTER, before | 4 | yes | 0.63 | operand-equals-block-id |
| 2 | 141 | GUARDS RUN TO INTERCEPT YOU. | PIC1/PIC2 block 4 | SETUP_MONSTER, before | 4 | yes | 0.63 | operand-equals-block-id |
| 4 | 131 | YOU BURST INTO AN ELEGANTLY PANELLED ROOM. | HEAD2/HEAD3 block 8 | SETUP_MONSTER, before, distance 7 | 24 | no | 0.37 | operand-differs |
| 12 | 138 | SOME HOBGOBLINS ARE ARGUING OVER A PILE OF GOLD. | PIC1/PIC2 block 6 | SETUP_MONSTER, before | 6 | yes | 0.63 | operand-equals-block-id |
| 13 | 142 | YOU INTRUDE ON A GATHERING OF MONSTER LEADERS. | PIC1/PIC2 block 6 | SETUP_MONSTER, before | 6 | yes | 0.63 | operand-equals-block-id |
| 14 | 130 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING ... | conflict (block 2 and block 4) | SETUP_MONSTER, before | 2 | - | - | picture-conflict |
| 15 | 134 | YOU INTERRUPT SOME FEEDING KOBOLDS. | PIC2/PIC7/PIC8 block 0 | SETUP_MONSTER, before | 0 | yes | 0.63 | operand-equals-block-id |
| 16 | 136 | SEATED AT A TABLE IS A RAGGED OLD WOMAN. | HEAD2 block 25 | PICTURE, before | 13 | no | 0.37 | operand-differs |
| 19, 20 | 147 | A MAN HURRIES FORWARD ... (two texts) | HEAD2 block 5 | PICTURE, before | 9 | no | 0.37 | operand-differs (twice) |
| 21 | 148 | SOME MONSTERS ARE TOSSING A SACK OF GRAIN. | PIC2/PIC5 block 31 | SETUP_MONSTER, before | 31 | yes | 0.63 | operand-equals-block-id |
| - | 128, 132, 133, 135, 139, 144, 146, 17, 149 | | no picture | | | | | no-picture |
| 17 | 140 | | no ok shot (its one record is abnormal-stuck) | | | | | not-measured |
| 18 | 143 | | no ok shot (both records abnormal-stuck) | SETUP_MONSTER, before, literal 2 | 2 | - | - | not-measured (not scored) |

Equal: 7 rows. Differ: 4 rows. Chance expectation: 5.89 (7 x 0.63 for the equal rows and 4 x 0.37 for the differing rows, summed over 11 rows). The verdict is written by the rule in the tool (INCONCLUSIVE: 7 equal, 4 differ, chance expectation 5.89).

## Why 130 is a conflict, and what it says about the pane

Of the 16 after shots for 130, 13 show the goblin picture (PIC block 2), which is the event's own picture. Two show the orc picture (PIC block 4), the picture of the previous event 129 in the `ev-e3-b` run. One shot matches nothing. The pane is therefore not always updated by the time the AFTER shot is taken. The conflict is recorded and excluded from the verdict, not resolved in favour of one picture. Had the goblin shots alone been used, 130 would be an equal row with operand 2 and block 2.

The same kind of lag is the likely reason 130 and 131 each show a second picture in some runs. The per-shot table in the JSON (`shot_rows`) names the picture of every shot, so the lagging shots can be seen directly.

## Limits

- **Few events, one walk.** Eleven scored rows from one ECL2/20 walk, against a chance expectation of 5.89. The verdict cannot be sharper than that.
- **The pane crop is assumed.** The origin (24, 24) and the 88-pixel picture size come from the first-person view geometry and from the decoded blocks. The radius-2 fallback never found a match for the events that matter here, so the assumption is not tested more widely.
- **Animated frames.** Each frame of a block is tested on its own. Which frame is on screen, and whether the game cycles frames, is not known. Most matches are frame 0.
- **Duplicate archives.** PIC1 and PIC2 (and HEAD2 and HEAD3, and PIC2/PIC7/PIC8 for block 0) carry identical blocks. The operand test passes if the operand equals the block id in any matched archive, so a match names a set of archives, not one.
- **Lagging screens.** Some AFTER shots show the previous event's picture (see 130). A shot is taken about two seconds after the key, and what the pane shows at that moment is not controlled.
- **Palette.** The palette is learned from the pixels per block. In every reported MATCH the mapping is the identity (agreement 1.0, identity 1.0), so no game palette is inferred.
- **No loaded-record link.** The operand is compared with a block id. How the game turns a `SETUP_MONSTER` or `PICTURE` operand into a block, and whether it uses the archive named here, is not established.
- **Monster link is not reused.** The earlier attempt (`tools/por_monster_pic_link.py`) tested monster records against picture blocks; this note does not depend on it. The monster-link note named in the brief is not in `docs/`, so the attempt is taken from its docstring only.

## Related

- [`por-event-prelude-compare.md`](por-event-prelude-compare.md) (T9.3): the dark events and their shared `SETUP_MONSTER(#4,#1,#4)`, which is also the literal of their matched picture block 4.
- [`por-observed-text-table.md`](por-observed-text-table.md) (T2.25): the plane-2 to text table.
- [`por-ceiling-event-link.md`](por-ceiling-event-link.md) (T9.1): the colour-by-text table.
- `tools/por_pic_decode.py` and `tests/test_por_pic_decode.py`: the decoder and its layouts; [`por-tools-overview.md`](por-tools-overview.md) lists it.

`playable: false`. Nothing here establishes a rule of the game.
