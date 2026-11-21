# Extra-poke check (T2.23)

Status: HYPOTHESIS, observation-only. playable: false.
Date: 2026-11-20.

Tool: `tools/por_extra_poke_check.py` (tests: `tests/test_por_extra_poke_check.py`).
Output (git-ignored): `data/work/por-extra-poke-check/extra-poke-check.json` and `extra-poke-check.md`.
Command: `python tools/por_extra_poke_check.py --run data/work/por-text/ev-e3-a --run data/work/por-text/ev-e3-b --out data/work/por-extra-poke-check`
(the install defaults to the read-only retail folder).

## Question

Two live runs of `tools/por_event_probe.py` with `--extra-poke` (applied after the baseline dump and before `up`) both
produced the event text for the value the probe did not poke:

- Run A (`ev-e3-a`): the byte at linear 0x1B4B1, which normally holds the cell's plane-2 byte (130 = 0x82), was poked to
  129 (0x81) in both cells. The 130 event text still appeared.
- Run B (`ev-e3-b`): the GEO buffer plane-2 bytes at linear 0x3DC35 and 0x3DD0F were poked to 129 in both cells. The 129
  event text appeared.

The question is whether the step rewrote 0x1B4B1 from the GEO buffer before the event, or left it alone.

## Result

Both runs have two cells, and both cells have the same plane-2 value and the same poke value. The per-cell numbers are
below. The overall verdict is **inconclusive**.

| run | poke | cells | baseline at 0x1B4B1 | after at 0x1B4B1 | plane-2 | raw rule | verdict |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `ev-e3-a` | 0x1B4B1 = 129 | cell001 (GEO6.DAX/25, 5,2); cell002 (GEO7.DAX/22, 15,15) | 0, 0 | 130, 130 | 130, 130 | engine rewrote 0x1B4B1 from the buffer | inconclusive (guard) |
| `ev-e3-b` | 0x3DC35 and 0x3DD0F = 129 | same two cells | 0, 0 | 129, 129 | 130, 130 | engine rewrote 0x1B4B1 from the buffer | inconclusive (guard) |

Poke classes: run A's watch poke (0x1B4B1 = 129) is `other` in both cells, since the after value (130) is neither the
poked value nor the baseline. Run B's four buffer pokes (two per cell) are all `unchanged`: the buffer bytes read 129
after the step, as poked.

The raw rule reads run A's `after = 130 = plane-2` as "the engine put the buffer value back", and run B's `after = 129`
as "the engine copied the poked buffer byte into 0x1B4B1". The guard then rejects both readings. The guard is
the tool's own rule, not part of the brief: a run only gets a rewrite or unused verdict when its cells expect at
least two distinct values. Here every cell in a run expects the same value (130 in A, 129 in B), so a constant write
from elsewhere in the step would produce exactly the same numbers as a copy from the buffer. The JSON keeps the raw
rule result beside the guarded verdict.

## What the numbers do and do not show

- Run A: 0x1B4B1 went from 0 to 130 between the poke (129) and the after dump. Something wrote 130 after the poke.
  130 is the target cell's plane-2 byte, which fits a rewrite from the buffer, but with both cells at 130 this run cannot
  tell a buffer copy from a constant 130.
- Run B: 0x1B4B1 is 129 after the step in both cells, the value that was poked into the buffer. A copy from the buffer
  fits. A constant 129 fits too, and the cells did not differ.
- The baseline at 0x1B4B1 is 0 in all four cells, not the plane-2 byte. The baseline is taken at the approach cell (one
  step before the target), so the numbers do not show the target's plane-2 in 0x1B4B1 before `up`. This is also why
  the baseline cannot serve as a "restored" reference for the watch byte.
- Run B's buffer baselines (0x3DC35 and 0x3DD0F read 128 or 130 before the poke) are reported in the markdown table as
  recorded; they were not interpreted.

## What would separate the readings

- Two or more cells with different plane-2 values in run A, and a verdict that tracks them (after = each cell's
  plane-2). Run A needs at least two distinct plane-2 values among the cells.
- Run B with at least two distinct poke values across cells, so that a copy from the buffer and a constant write give
  different numbers.
- A dump between the poke and `up` (or a second dump after `up`), so a rewrite before the event can be separated from a
  later one. The live runs have one dump after `up`.

## Limits

- Two cells per run, so four cell observations.
- One RAM dump after `up` per cell.
- A restore to the pre-poke value, when that value equals plane-2, is not separable from a rewrite from the buffer.
  `unused` only says the step left the byte at the value its test expects. It does not show the byte is never read.
- The event text (130 in run A, 129 in run B) is from the live run notes and was not re-read by the tool.
- Plane-2 comes from the GEO block through the decoder shared with the other PoR tools (`por_event_var_finder.Plane2Source`).

## Rules applied

The tool reads the run folders and the install read only, and writes only under the output folder, which must have an
ancestor named `data`. Output has no absolute paths and no timestamps. Playable: false.
