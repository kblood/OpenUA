# Pool of Radiance: runtime observations (original DOS game under DOSBox-X)

**Status: OBSERVED FROM THE RETAIL GAME, 2026-11-19. `playable: false`. Binds no wall tile or area yet.**
First ground truth for milestones M2-M4 in [por-conversion-plan.md](por-conversion-plan.md). Method:
[por-runtime-harness.md](por-runtime-harness.md). Evidence files are git-ignored under
`data/work/por-shots/` and `data/work/por-m1-20261119*`; rerun the harness to regenerate.

## Route to a drivable game (verified)

1. User-made DOSBox-X state (slot 1, program START, at the game's main menu; the code word was entered by the user once).
2. Load that state through the window menu (`tools/por_dosbox_ui.py load-state`).
3. Post keys `L`, then `A` to the window: the main menu asks `LOAD WHICH GAME: A J`; `A` loads the retail
   `SAVGAMA.DAT` into the first-person dungeon view. The party roster seen: THRENDER GRONE, BAKSHI, RHIANNON,
   BROTHER SEAN, DARKSTAR, PHINEAS. Status line at load: `15,4 W 10:50`.
4. Arrow keys posted to the window move and turn the party with no focus and no human input.

## Observed facts (each cell = an observation, not an inference)

| Fact | Observation | Confidence |
| --- | --- | --- |
| Status text is `x,y FACING hh:mm` | `15,4 W 10:50` -> up arrow -> `14,4 W 10:51` -> left arrow -> `14,4 S 10:51` | observed |
| Walking forward facing west decreases x | `15,4 W` to `14,4 W` | observed |
| Turn-left from west gives south | `14,4 W` -> `14,4 S` | observed |
| Position bytes in guest RAM: linear `0x1B4AD` = x, `0x1B4AE` = y, `0x1B4AF` = facing | before step `0f 04 06`; after step `0e 04 06`; after turn `0e 04 04` | observed in one session; address valid for this state image only |
| Facing encoding is N=0, E=2, S=4, W=6 | four left turns from `W` read `06 04 02 00 06` in the facing byte (W, S, E, N, W); matches the repo's `FACINGS` (`tools/por_map.py`) | all four observed (see survey rows below) |
| First-person view: grey side/end walls, cyan ceiling, brown floor, plank door sprite visible | screenshots `por-shots/key-A2.png`, `step1.png`, `turn1.png` | observed |
| This save is in `GEO2.DAX` block 20 | DOS file-open log (`-set log` transport) shows `GEO2.DAX`, `WALLDEF2.DAX`, `8X8D2.DAX` opened right after `SAVGAMA.DAT`; the TOC of GEO2.DAX is blocks 9, 15, 20 and only block 20's decoded 1024-byte body is found verbatim in guest RAM (linear `0x3DA10`; planes at `0x3DA10 + 256*p`) | observed (this save, this run) |
| Start cell `15,4` facing W | GEO block 20 cell (15,4) plane bytes `eb e0 00 04`: N wall slot 0xE, S wall slot 0xE, W slot 0 (open) -> matches the screenshot (grey walls both sides, open corridor ahead) | observed + decoded; the slot-to-art binding is still M2 |

## Not yet known (do not treat as established)

- Whether the area id byte exists in RAM: the id was found from the file log (GEO2 block 20), not from a RAM field.
- A second area (needed for M2's >= 2 areas gate).
- How wall facets map to 8X8D tiles: no pixel comparison has been done yet (that is M2).
- Whether the RAM addresses above are stable across fresh boots (they are stable across loads of the same state).

## Next

1. DONE 2026-11-19: file-open log and a four-facing survey at `15,4` (`tools/por_survey.py`, evidence under
   `data/work/por-survey/run1/`, git-ignored). Log transport works (`-set log` + `[log] files`).
2. Walk a corridor survey and compare rendered facets to WALLDEF2/8X8D2 candidates (M2).
