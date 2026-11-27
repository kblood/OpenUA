# Pool of Radiance: first observed area transition (T12.6)

**Status: OBSERVED ON ORIGINAL, one run, one gateway, both directions. `playable: false`.** Date 2026-11-25.
Run by the orchestrator in DOSBox-X from the user's save state (slot 1) and retail save A. Retail files
untouched (the overlay stayed empty). No code word was involved. No guest memory was written.

Evidence (git-ignored): `data/work/por-transition-live/run1/` (window shots `01`..`07` and 1 MiB RAM dumps).

## Steps

Load the state, press `l`, `a`. Start: `15,4 W`. Press `left`, `left` (now `E`), `up`. Press `left`,
`left` (now `W`), `up`.

## Observed

Party bytes are `0x1B4AD..0x1B4AF` (x, y, facing; N=0, E=2, S=4, W=6). The map is the GEO block whose 1024
map bytes equal the buffer at `0x3DA10` (0 differing bytes in all four dumps).

| Dump | x, y, facing | Map in buffer | Byte `0x1B4B1` | Text on screen after the step |
| --- | --- | --- | --- | --- |
| `02-before` | 15, 4, E | GEO2/20 | 0x00 | none |
| `03-after` | 0, 4, E | GEO3/0 | 0x19 | "YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS. THE CITY WATCH EYES YOU SUSPICIOUSLY." |
| `06-before` | 0, 4, W | GEO3/0 | 0x19 | (the same text, still shown) |
| `07-after` | 15, 4, W | GEO2/20 | 0x00 | "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN. ..." (partly printed) |

- Stepping **east** off GEO2/20 at (15,4) loads GEO3/0 and puts the party at (0,4), facing kept.
- Stepping **west** off GEO3/0 at (0,4) loads GEO2/20 and puts the party at (15,4), facing kept.
- The status line still read `15,4 E` right after the first step; it read `0,4 W` after turning. The
  party bytes had already changed.
- The clock stayed at 10:50.
- Cell planes: GEO3/0 (0,4) = `00 41 19 40` (plane 2 = 0x19, equal to `0x1B4B1` after the step).
  GEO2/20 (15,4) = `eb e0 00 04`.

## Static fact found alongside

In the retail install every ECL block id occurs in exactly one of `ECL1.DAX`..`ECL8.DAX` (ids 0..29), and
every GEO block id in exactly one `GEO<n>.DAX` (ids 0..32). Block 0 is in area 3, block 29 in area 8.

## Hypotheses (not established)

- `NEWECL` takes a block id that is looked up across the archives. ECL2/20 holds a `NEWECL 0` at 0x005F;
  that fits this transition. This contradicts the "block 0 is a sentinel" reading in
  [por-transition-candidates.md](por-transition-candidates.md). The instruction was not traced, so it is
  not shown that it ran.
- The gateway text is the event of plane-2 value 25 on GEO3/0. One cell, one visit.
- The slums text after the return is the fresh-entry event, as seen before on area load.
- Other cells on the same map edges behave the same way. Only row 4 was walked.

## Next

A FRUA passage event pair for this gateway in the whole-game module (areas 10 and 11), with the loop hazard
at the landing cells handled and stated.

## Follow-up walks in GEO3/0 (same day)

Runs `data/work/por-transition-live/run2-newphlan/` and `run3-newphlan/` (window shots, 1 MiB dumps,
`records.json` in each). Same method: load the state, `l`, `a`, `left`, `left`, `up` (arrive GEO3/0 (0,4) E),
then the keys below. The map buffer matched GEO3/0 with 0 differing bytes in every dump, and `0x1B4B1`
equalled the plane-2 byte of the party cell in every dump. No memory was written.

| Cell (facing on arrival) | Plane 2 | On screen | Keys after arrival |
| --- | ---: | --- | --- |
| (0,4) E | 25 | "YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS. THE CITY WATCH EYES YOU SUSPICIOUSLY." | none |
| (1,3) N | 135 | portrait; "YOU ARE WELCOMED BY PRIESTESS JOY OF SUNE.' DO YOU SEEK HEALING?'" with a YES / NO bar | `up left up` |
| (3,4) E | 26 | city hall view; "YOU ARE OUTSIDE THE CITY HALL. THE CITY CLERK WAITS INSIDE TO AWARD COMMISSIONS." and a press-return bar | `up up up` |
| (4,4) S | 155 | "YOU ENTER THE CITY HALL. AS YOU FACE DOWN THE HALLWAY, YOU SEE A GUARDED DOOR." | `up up up enter up` |
| (4,5) S | 156 | "YOU ARE OUTSIDE THE CLERK'S OFFICE. GUARDS POSTED AROUND A DOOR IN THE SOUTH WALL WATCH YOU CLOSELY." | `up up up enter up up` |

- Answering `n` at the temple put the party back on (1,4), facing N; stepping up again repeated the question.
- On entering (4,4) the facing changed from E to S without a turn key.
- Cells with plane 2 = 0 showed no new text.
- These are single visits. They fit "plane 2 selects the event" on a third map; they do not show the mechanism.
  The strings were later matched to `ECL3.DAX` (values 155 and 156 sit in ECL3/8; the temple prompt's
  first sentence matches only in part): see [por-newphlan-events.md](por-newphlan-events.md).
