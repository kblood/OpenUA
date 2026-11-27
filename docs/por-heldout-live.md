# Pool of Radiance: held-out cell check and locked doors (T12.26, orchestrator)

**Status: OBSERVED ON ORIGINAL, one run. `playable: false`.** Date 2026-11-25. DOSBox-X, the user's save state
(slot 1), retail save A. Retail files untouched (the overlay stayed empty). No code word was involved. No
guest memory was written.

Evidence (git-ignored): `data/work/por-heldout-live/run1/` (window shot and 1 MiB dump per key,
`records.jsonl`, and `x<index>-*` files for keys sent at menus). Key plan:
`data/work/scratch/plan_cell00.json`.

## The prediction

[por-ecl-cell-flow.md](por-ecl-cell-flow.md) predicted, before any observation of this cell
(`predictions.json` SHA-256 `fffabf5f6234c8c3e46257c2aa3431fdf28e9e2a54baee3b4824f3e4a6fca597`), that GEO2/20
cell (0,0), plane-2 value 140, runs the handler at `0x1207`, which reaches one string: "YOU HAVE STUMBLED INTO
A TREASURE ROOM." The string was in no observed source.

## Result

| Step | Observed |
| --- | --- |
| Arrive (0,0) facing W, byte `0x1B4B1` = 140 | full screen: "THE PARTY HAS FOUND TREASURE!", experience points per character, press-enter bar |
| RAM after the previous step | the predicted string is absent |
| RAM after this step | the predicted string is present (offset 113362, over remains of older slums text) |
| `enter` | treasure menu (VIEW TAKE POOL SHARE EXIT) |
| `e`, `n` | "still treasure left" question; declined; back on the map at (0,0) |

- **The prediction holds in memory, not on screen:** the string was decoded during that step. It was not seen in
  a screen capture; the treasure screen was already showing 4 s after the key.
- The treasure, the experience award and the menu are not reproduced by any converted event.
- One cell, one visit. It is the only held-out ECL2/20 value with a single predicted string.

## Locked doors

Three edges that the walk rule treats as blocked (class 15 in the design) showed **"LOCKED. BASH PICK EXIT"**:
(9,2) W, (7,3) W and (2,1) N. `b` opened each at the first try and moved the party through.

Each success changed exactly one byte of the map buffer, in plane 3, on the cell the party left:

| Cell | Edge | Before | After |
| --- | --- | --- | --- |
| (9,2) | W | `0x80` | `0x40` |
| (7,3) | W | `0x80` | `0x40` |
| (2,1) | N | `0x02` | `0x01` |

- This fits plane 3 holding two bits per side (N bits 0-1, E 2-3, S 4-5, W 6-7), with 2 = locked door and
  1 = unlocked door. E and S positions and the value 3 were not observed. The neighbour cell's byte did not change.
- The converted design writes these edges as blocked. They should become locked doors; the FRUA wall byte for
  that is not yet checked.

## Other observations

- The same goblin encounter appeared at (14,7) as on the route walk; `f` ended it.
- Values 132 (6,3) and 133 (6,2) showed their previously observed texts.
- Value 149 cells ((2,0), (1,0)) showed no text. 149 & `0x7F` = 21 lies outside the 21-entry table.
- With the three doors opened, cell (0,0) is reached in 47 route keys from the save's start.
