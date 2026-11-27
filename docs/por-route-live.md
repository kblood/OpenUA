# Pool of Radiance: scripted route A walked on the original (T12.16, orchestrator)

**Status: OBSERVED ON ORIGINAL, one continuous run, route A up to its first fight. `playable: false`.**
Date 2026-11-25. DOSBox-X, the user's save state (slot 1), retail save A. Retail files untouched (the overlay
stayed empty). No code word was involved. No guest memory was written.

Route: [por-slice-route.md](por-slice-route.md) (`data/work/por-slice-route/run1/route.json`), the PoR key list.
Evidence (git-ignored): `data/work/por-route-live/run1/` (a window shot and a 1 MiB dump per key,
`records.jsonl`; `x005-flee.*` and `x058-flee.*` are the two extra keys at the random encounters).
Driver: `data/work/scratch/route_walk.py` (git-ignored). The `index` below is the 0-based position in the
flat PoR key list.

## Positions

- Party bytes were compared with the route's expected cell and facing after each key: 74 matched.
- 4 differed. Index 5 and 58: a random encounter menu was open and the turn key went to it; the same key,
  resent after the encounter, matched. Index 45 and 48: the gateway, where PoR moves on the step off the map
  edge and the design moves one step earlier (known, route flag D1).
- 2 keys had no expected state (segment A4 has a different key count).
- The map buffer matched a GEO block with 0 differing bytes in every dump, and byte `0x1B4B1` equalled the
  plane-2 byte of the party cell in every dump.
- Six route `enter` keys (flat index 21, 23, 27, 70, 77, 80) were **not sent**, because no message was on screen.

## Observed on screen

| index | Cell, facing | Plane 2 | Message window |
| --- | --- | ---: | --- |
| 4 | (14,7) S | 0 | random encounter: "YOU HAVE SURPRISED A PARTY OF GOBLINS." (COMBAT WAIT FLEE PARLAY); `f`: "THE MONSTERS FLEE." |
| 20 | (14,2) E | 128 | empty |
| 22 | (15,2) E | 128 | empty |
| 26 | (14,2) W | 128 | empty |
| 45 | GEO3/0 (0,4) E | 25 | "YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS. ..." |
| 48 | (15,4) W | 0 | "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN. ..." (partly printed) |
| 57/58 | (13,7) W | 0 | random encounter: "YOU SPY A GROUP OF SEEDY-LOOKING KOBOLDS." (COMBAT WAIT FLEE ADVANCE); `f`: "THE MONSTERS FLEE." |
| 69 | (10,2) W | 128 | empty |
| 76 | (14,2) E | 128 | empty |
| 79 | (14,1) N | 128 | empty |
| 82 | (13,1) W | 129 | orc portrait; "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS." and a press-enter bar |
| 83 (`enter`) | (13,1) W | 129 | **the combat screen opens**; 4 orc figures visible in the part of the field shown |

The run stopped there (a fight ends a route). The party was not played through the fight.

## What this contradicts in the design

1. **Value 128 is not a per-cell message.** Six arrivals on four value-128 cells showed nothing. The slums
   text appeared on re-entering the area, on a cell with plane-2 value 0. This supports the area-entry reading
   (T3.16/T3.17). The design's 16 value-128 message hooks should be removed and the text placed on area entry.
   Limit: this does not exclude a one-time or flag-gated message on those cells.
2. **The orc fight starts at (13,1), not (11,0).** On this walk, dismissing the value-129 message at the first
   129 cell opened combat at once. Cells (12,1), (11,1) and (11,0) were not reached. The earlier (11,0) sighting
   came from a probe that entered that cell directly.
3. **Random encounters exist** on plane-2 value 0 cells (goblins at (14,7), kobolds at (13,7)). The design has
   none. Their trigger, odds and monster lists are not established.

## Not established

- Whether the same cells behave the same on another visit, with another party, or after the fight.
- The number of orcs (4 visible is a lower bound).
- Anything about the converted design at run time (DOS FRUA and OpenUA runs are still pending).
