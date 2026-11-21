# Failed-record event pictures (T9.6): do failed event screens show the predicted picture?

Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.
Date: 2026-11-21. Tool: [`tools/por_event_picture_match_failed.py`](../tools/por_event_picture_match_failed.py). Test: `tests/test_por_event_picture_match_failed.py` (21 synthetic pass; the real-data test reads the install and `data/work/por-text/ev-reload1` read only and skips when absent). Output (git-ignored): `data/work/por-event-picture-match-failed/por_event_picture_match_failed.{json,md}`.

## Question

The event-probe runs left some event cells FAILED (`abnormal-stuck`, `undecodable-after`, `approach-readback`). Their screenshots may still show the event picture in the left pane. The T9.5 note ([`por-setup-monster-picture-rule.md`](por-setup-monster-picture-rule.md)) predicted that event 143 (`YOU HAVE ALERTED THE GUARDS.`) shows PIC block 2, because `SETUP_MONSTER(#2,#1,#2)` precedes its string. This note checks that prediction on the failed shots, and compares the matched block of the other failed values with their nearest preceding `SETUP_MONSTER` first operand.

> **Run-set note (T9.12, 2026-11-21).** `ev-t97` is not among the ten runs above. A default run of this tool over all eleven runs would add two failed cells of that run: a failed **143** (cell 1, `shots/cell001-after.png`, abnormal-stuck, record 1) and a failed **140** (cell 3, `shots/cell003-after.png`, abnormal-stuck, record 3). Those would make 27 failed target records in 11 runs, not 25 in 10. This is expected from the live result of T9.7/T9.8, not from a re-run of this tool: cell 1's AFTER shot matches PIC block 2 at the pane origin (the 143 prediction, confirmed on a fresh reload at pixel level), so the 143 row would show three shots with one more match. Cell 3 (140) shows no PIC match at the origin, so the 140 row would gain one shot and no usable block. The 25-in-10 figures and the table below are unchanged. Its abnormal-01 files are record 3's (140), not record 1's; they are not listed by `events.json` and are not used here.

## Verdict on the prediction (143 -> PIC block 2): CONFIRMED under the pre-registered stale rule, FRAGILE

- **Primary (the task's rule).** Two AFTER shots of 143 (run `ev-reload1`, records 33 and 40, both `abnormal-stuck`) match PIC1/PIC2 block 2 at the pane origin, agreement 1.00 and identity 1.00. Neither is stale: the AFTER shot just before each record shows a different picture (a HEAD2 picture for 131). Verdict: **confirmed**.
- **But both shots repeat a picture the same run showed earlier for event 130.** Block 2 is the goblin picture (T9.4). In `ev-reload1` the ok cells 130 at records 3, 4, 10 and 11 show the same picture, 22 to 37 records before the 143 cells. The stale rule is "just before", so it does not exclude this repeat.
- **Sensitivity (repeats also excluded): no matched picture visible.** With those repeats removed there is no usable PIC match for 143.

So the 143 result is that the pane shows a block-2 picture at the 143 cells, and that picture is also the 130 picture of the same run. Whether the game drew it during the 143 event, or the pane kept it from 130, is not established. The prediction is not contradicted, but the evidence is two cells in one run, and it is not independent of 130. T9.5 already said block 2 for 143 would be a repeat of 130's picture, not a new finding; this note confirms that the repeat is what the failed shots show.

## Per plane-2 value (failed records)

| plane 2 | failed records (reasons) | shots (decoded, matched) | usable PIC blocks | status | nearest SETUP_MONSTER before (walk) | result |
| ---: | --- | --- | --- | --- | --- | --- |
| 129 | 7 (abnormal-stuck 4, approach-readback 3) | 8 (8, 4) | block 4 x4 | picture | `#4`, distance 2 | equal |
| 130 | 1 (abnormal-stuck) | 2 (2, 2) | none (HEAD1/6, non-PIC) | non-pic only | `#2`, distance 2 | non-PIC match, not compared |
| 131 | 3 (approach-readback) | 0 | - | no shot | `#24`, distance 7 | no shot |
| 132 | 1 (approach-readback) | 0 | - | no shot | none | no SETUP before |
| 134 | 1 (abnormal-stuck) | 2 (2, 2) | block 4 x2 | picture | `#0`, distance 3 | **differs** (block 4, operand 0) |
| 135 | 2 (approach-readback) | 0 | - | no shot | none | no SETUP before |
| 136 | 1 (undecodable-after) | 0 | - | no shot | none | no SETUP before |
| 137 | 1 (approach-readback) | 0 | - | no shot | `#4`, distance 2 | no shot |
| 140 | 2 (abnormal-stuck) | 2 (2, 0) | none | no picture | none | no SETUP before |
| 141 | 2 (abnormal-stuck) | 2 (2, 2) | block 4 x2 | picture | `#4`, distance 2 | equal |
| 143 | 2 (abnormal-stuck) | 2 (2, 2) | block 2 x2 | picture | `#2`, distance 2 | equal (block 2) |
| 146 | 2 (approach-readback) | 0 | - | no shot | none | no SETUP before |

Totals: 25 failed target records in 10 runs. 12 have an AFTER shot listed in `events.json`; 13 do not (all `approach-readback` and the one `undecodable-after`, which has no PNG). 18 shots were judged (12 AFTER, 6 AFTER-KEYS); 18 decode; 12 match; 0 are stale under the pre-registered rule.

Agreement is 1.00 and identity 1.00 for every matched shot, so the matches are exact picture identities in the pane crop, not approximate ones.

## Setup compare (other failed values)

- **Equal:** 129 and 141 (block 4, operand `#4`), and 143 (block 2, operand `#2`). Three equal rows, on two blocks, with 129 and 141 both the dark group.
- **Differs:** 134. The failed 134 shot (`ev-t318`, record 3) shows the dark-orc picture (block 4). The same run's earlier records 1 and 2 show no picture, and the T9.4 ok shots of 134 show block 0. This is the one row that contradicts the block-0 match of 134 in T9.4, and it is a failed shot. Where the block-4 pane came from is not established: the probe may have drawn it, or the pane may have kept a picture from before the run.
- **Not compared:** 130 (a HEAD1 block, not PIC) and the values with no shot (131, 135, 137, 146, plus 132 and 136 which have no SETUP before). 140 has no picture in either failed cell.

## Stale and repeat rules

- **Stale (pre-registered, excluded).** An AFTER shot is stale when the decodable AFTER shot just before it in the same run has a different plane-2 value and the same matched picture or the same full screen. None of the 18 shots is stale.
- **Repeat (reported, not excluded).** An earlier decodable AFTER shot of the same run, with a different plane-2 value, shows the same picture. Repeats are common because the dark group shares block 4 (129, 137, 141) and the goblin block 2 is shared by 130 and 143. For example, the 141 failed shot at record 27 repeats the block-4 picture of 129 (records 5 to 7 and 12 to 14) and of 137 (records 19 and 20) earlier in the run. The sensitivity verdict on 143 excludes repeats.

## Limits

- **Small and one-run.** The 143 verdict rests on two cells in `ev-reload1`. The second cell (40) is the same picture as the first (33), so this is one observation, not two.
- **Not independent of 130.** The matched picture is the goblin picture of 130 in the same run. See the sensitivity verdict above.
- **Abnormal records.** A failed record is a stuck or unreadable cell. What the pane shows there is evidence of what was on screen, not of which picture the event loads.
- **Cross-run sources are not excluded.** A picture can persist from an earlier run's state. The stale rule looks only inside a run, so a block-4 picture at 134 can come from outside the run.
- **Unlisted shots are not used.** The `abnormal-NN*.png` files in `ev-geo2-9` are not listed by `events.json`, so they have no SHA-256 check and are not judged. `ev-t227b` lists its `abnormal-01` shots, but its record is `abnormal-recovered`, not failed, so it is outside the selection.
- **Probe note not trusted.** Plane 2 is taken from the GEO block. Where a target record's note carries a plane-2 value, it agrees with the GEO plane 2 in every case (0 mismatches).

## Run

    python tools/por_event_picture_match_failed.py --install "POOLRAD" --out data/work/por-event-picture-match-failed

The install is read only (`OPENUA_POR_INSTALL` may replace `--install`). The output is written under `data/` (git-ignored) and contains no absolute paths. `playable: false`.

## Not claimed

- No causal claim: a match is a picture identity in one screenshot, not a load path of the game.
- Nothing here establishes a rule of the game. The 143 result is a hypothesis check on failed shots.
- No emulator was run and no live state was touched. The install and the event-probe run folders were read only.

## Not established

- Whether a failed event screen shows the picture its event loads, or a leftover from an earlier screen. The stale rule separates only the just-before case.
- The source of the block-4 picture at 134 in `ev-t318`.
- Whether a repeated picture (143 and 130, or the dark group) is drawn by each event or kept by the pane.
