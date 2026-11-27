# PoR PIC frame check: anim-plain vs anim-xor (task W2d)

**Status: CHECK RESULT, 2026-11-24. Verdict: INCONCLUSIVE. `playable: false`.**

Question. `tools/por_pic_decode.py` gives the PIC family two layouts that both match all 92 PIC blocks by size:
`anim-plain` (every frame as stored) and `anim-xor` (frame k>0 = stored k XOR frame 0). The tool picks `anim-xor`
from a family hint (`FAMILY_LAYOUT_HINT`), not from size. This note asks whether the captured screens can tell
them apart.

## Inputs

- Matcher: `tools/por_event_picture_match.py` (T9.4). Its output `data/work/por-event-picture-match/por_event_picture_match.json`
  lists 58 matched shots; 48 of them are PIC blocks, 10 are HEAD2 blocks (not used here).
- Captures: the AFTER shots of the event-probe runs under `data/work/por-text/<run>/shots/` (read only). The matcher
  read them with `tools/por_view_tiles` (`to_ega_frame` at client origin 8,51), then cropped the picture pane at
  origin (24, 24).
- Install: `G:\Games\Pool of Radiance\POOLRAD`, read only.
- Script (throwaway, not a tool): `data/work/gfx-pic-frame-check/pic_frame_check.py`. It imports
  `por_pic_decode` and `por_ecl` and changes neither. Raw output: `data/work/gfx-pic-frame-check/pic_frame_check.{json,md}`;
  renders in `data/work/gfx-pic-frame-check/render/` (one readings sheet per block: plain | xor | chain columns, and the capture pane).

## Method

For each PIC block that the matcher matched on a capture (5 blocks), the script decodes the block's raw bytes three ways:

- `plain`: `anim-plain` candidate, all frames as stored.
- `xor`: `anim-xor` candidate, frame k>0 = stored k XOR frame 0 (the tool's own rule).
- `chain`: computed in the script, frame k>0 = stored k XOR decoded frame k-1. This is the reading the task
  named ("frame k-1 XOR delta"). The tool does not implement it.

Every frame of every reading is compared, index by index, with the capture's pane crop at (24, 24) of that frame's
size. The count is the number of mismatching pixels, so 0 means exact.

## Results

Each of the 5 blocks has one distinct pane crop in the captures (all its shots show the same picture). The 5 panes
come from 48 matched shots in total.

| block | frames | exact frame(s) in capture, all three readings | frame 0 mismatch | frame k>0 mismatch, plain | frame k>0 mismatch, xor | frame k>0 mismatch, chain | shots |
|---|---:|---|---:|---|---|---|---:|
| PIC1 block 2 (toc 3) | 2 | 0 only | 0 of 7744 | no exact match | no exact match | no exact match | 13 |
| PIC1 block 4 (toc 6) | 4 | 0 only | 0 of 7744 | no exact match | no exact match | no exact match | 27 |
| PIC1 block 6 (toc 4) | 4 | 0 only | 0 of 7744 | no exact match | no exact match | no exact match | 3 |
| PIC2 block 0 (toc 9) | 4 | 0 only | 0 of 7744 | no exact match | no exact match | no exact match | 4 |
| PIC2 block 31 (toc 10) | 8 | 0 only | 0 of 7744 | no exact match | no exact match | no exact match | 1 |

What the table shows:

- **Frame 0 is exact in every shot, under all three readings.** The readings share frame 0, so the captured screens are
  frame 0 of each block, with 0 mismatching pixels out of 7744. The 88x88 pane at origin (24, 24) is confirmed
  for all 48 PIC shots.
- **No capture matches any frame k>0**, under any reading. Pixel-exact evidence for frame order or XOR deltas is
  therefore absent. The captures show frame 0 only.
- **The readings do differ at k>0, and the difference is large.** Plain vs xor: 6,355 to 7,252 pixels per frame
  (of 7744) on the multi-frame blocks. Xor vs chain differs from k = 2 on (PIC1 block 6 frame 2: 892 pixels;
  PIC2 block 31 frame 2: 149 pixels; frame 1 is identical in the two, since both are stored_1 XOR frame 0).
  So the two readings can disagree at all, and the chain reading can disagree with the tool's xor reading.

## Indirect evidence (not a pixel match)

The share of index-0 pixels in each frame, by reading (block frame 0 is the same in all three):

| block | plain k>0 | xor k>0 | chain k>0 | frame 0 |
|---|---|---|---|---:|
| PIC1 block 6 | 0.885, 0.851, 0.885 | 0.066, 0.068, 0.066 | 0.066, 0.071, 0.068 | 0.064 |
| PIC1 block 4 | 0.798, 0.785, 0.798 | 0.152, 0.152, 0.152 | 0.152, 0.144, 0.152 | 0.179 |
| PIC2 block 0 | 0.895, 0.866, 0.895 | 0.129, 0.125, 0.129 | 0.129, 0.126, 0.125 | 0.123 |
| PIC2 block 31 | 0.906 to 0.981 | 0.164 to 0.184 | 0.164 to 0.184 | 0.165 |

Under `anim-plain`, frames k>0 are 79 to 98 percent background, which looks like a delta. Under `anim-xor` and
`chain` they match frame 0 (6 to 18 percent background). The render sheets show the same thing: the plain
frames k>0 are mostly black with fragments of a figure, and the xor and chain frames are full figures.
This favours the reading in which frames k>0 are deltas, which is `anim-xor` or `chain`, not `anim-plain`.
It does not say which of the two. It is not a match to any screen and does not settle the verdict.

## Verdict

**INCONCLUSIVE.**

- Sample: 5 PIC blocks (4 multi-frame, 4 to 8 frames each), 48 matched shots, 5 distinct pane crops, all frame 0.
- `anim-xor CONFIRMED` needs a capture that equals a frame k>0 under xor and not under plain. None exists.
- `anim-plain CONFIRMED` needs a capture equal to a stored frame k>0 that is not the xor result. None exists.
- `BOTH-EQUAL` does not apply: the readings differ at every frame k>0 of every block tested (plain vs xor by 6,000+
  pixels), so the two layouts are not the same picture.
- The frame-order question (which frame is on screen, and whether the game cycles frames) is unverified for all
  frames beyond 0. A capture of a block showing frame 1 or later would settle it.

## Limits

- Captures cover frame 0 only. Frames beyond 0 remain unverified under both layouts.
- The indirect background-share evidence is a statistic on the decoded bytes, not a screen match. It favours the
  delta reading but does not prove the game draws `anim-xor` frames.
- Five blocks is a small sample. The 48 shots are repeats of five panes, so the sample is effectively 5.
- Under `anim-xor` the tool applies the XOR to frame 0 only (the `xor` reading). The `chain` reading is
  not implemented by the tool; it is included only to show the readings can differ. Neither is established as the game's rule.
- Matcher ties: `por_event_picture_match` sorts ties to the lowest frame, so its `best` field is frame 0 by
  construction for a tie. This note does not rely on it: the script lists every exact frame.
- Palette: the matched pane is the game palette (identity 1.0 under the matcher), so colour is not in question here.

## Not done

- No changes to `tools/por_pic_decode.py` or any other tool or doc. No commits. No emulator. No writes to `G:`.
- No new screenshots. The check uses only the existing captures under `data/work/por-text/`.
- The FAMILY_LAYOUT_HINT for PIC (`anim-xor`) is not changed. It remains a hint, not evidence.

## Next step that would decide it

Find or capture a screen that shows a PIC block at a frame other than 0 (the same block, a later frame, in a run where
the event stays on screen). One exact match to a frame k>0 under one reading and a mismatch under the other is
enough for a CONFIRMED verdict on that reading.
