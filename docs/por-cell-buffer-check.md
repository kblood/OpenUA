# Cell-buffer check (E2): does the far-pointer buffer hold the plane-2 byte?

Status: HYPOTHESIS, observation-only. `playable: false`. Date: 2026-11-20. Task T2.20 (experiment E2 from
[`por-event-dispatch-synthesis.md`](por-event-dispatch-synthesis.md)). Tool: `tools/por_cell_buffer_check.py`
(test: `tests/test_por_cell_buffer_check.py`, 22 pass, one real-data test included). Output (git-ignored):
`data/work/por-cell-buffer-check/por-cell-buffer-check.{json,md}`.

**Verdict.** Buffer: **confirmed** on the 99 cells the probe did not write (two reload runs; 99/99 hit the primary
layout). Route (the cell byte reaches the writers' store to DGROUP `0x6AB1`): **inconclusive**. Claim C18 is not
promoted to "supported". The check looks at buffer content only, and a hit there is close to forced when the RAM
copy is the install block bit for bit (see below).

---

## Question

[`por-event-dispatch-synthesis.md`](por-event-dispatch-synthesis.md) (C16 to C18) records that the far call
`03D5:0034` returns `ES:[DI+0x200]`, with `ES:DI` the far pointer at DGROUP `0x6A5C` and `DI = 16*Y + X`, and that
the writers store the result into `0x6AB1`. The open link (C18) is that `ptr + 0x200 + 16*Y + X` is the cell's
GEO plane-2 byte. E2 asks whether the per-cell RAM dumps of the event-probe runs hold that byte at that place.

## Method

- **Pointer.** Live DS `0x14A0` (one quoted capture, [`por-ecl-var-refs.md`](por-ecl-var-refs.md)) puts DGROUP
  `0x6A5C` at linear `0x1B45C`. The callee does `les di,[0x6A5C]` (far load), so the slot is read as an offset
  word at `0x1B45C` and a segment word at `0x1B45E`, and the buffer is at `seg*16 + off`. The near reading
  (`0x14A00 + off`) is kept as a control.
- **Cells.** Records with `status == ok` and readable before and after dumps (checked the way
  `tools/por_event_var_finder.py` checks them, by importing it). Plane 2 comes from `ceiling-walked.json` for
  `ev-oos-ceiling` (matched on run and index, with x and y agreeing) and from the install GEO decode
  (`Plane2Source`, `tools/por_map.py`) for the reload runs.
- **Layouts (24).** `far` and `near`, each with the plane offset `+0x000`, `+0x100`, `+0x200` or `+0x300` and the
  index order `16*y+x` (yx) or `16*x+y` (xy); and the primary `+0x200 yx` with the four neighbours `y-1`, `y+1`,
  `x-1`, `x+1` (off-grid cells are not eligible; no wrap to the next row). A hit is `dump_after[addr] == v`.
- **Block search.** The 1024-byte GEO body (`raw[2:]`) is searched for in each after dump. The probe pokes it at
  `0x3DA10` (`tools/por_event_probe.py`, `POKE_WINDOWS` in `tools/por_gamelink.py`).
- **Circularity.** The record field `geo_poked` says whether the probe wrote the body into the buffer for that
  cell before the step. Where it did (`true`), a hit is the probe's own write, so the verdict uses only cells with
  `geo_poked == false`. All-cell rates are reported too, labelled circular.
- **Control.** Plane-2 labels shuffled among the test cells, `random.Random(1)`, 20 shuffles.
- **Verdict rules** were fixed in the tool's docstring before the run (buffer: confirmed when the primary passes
  at 90 % in every tested run, no other layout does, and the shuffled mean is under half the real rate; not
  confirmed when it is under 50 % in every run; route: always inconclusive from this tool).

## Results

| Run | Records | Eligible | Test cells (`geo_poked` false) | Plane-2 source | Pointer (far seg:off) | Body at far pointer | Primary, test cells | Shuffled mean | Primary, all cells |
| --- | ---: | ---: | ---: | --- | --- | ---: | ---: | ---: | ---: |
| ev-oos-ceiling | 28 | 27 | 0 (27 poked) | walked JSON 27 | 0x3DA1:0x0000, constant | 27 of 27 | none | - | 27/27 (circular) |
| ev-reload1 | 43 | 40 | 40 | install GEO 40 | 0x3DA1:0x0000, constant | 40 of 40 | 40/40 = 1.000 | 0.115 (max 0.25) | 40/40 |
| ev-reload2 | 60 | 59 | 59 | install GEO 59 | 0x3DA1:0x0000, constant | 59 of 59 | 59/59 = 1.000 | 0.218 (max 0.32) | 59/59 |

- **Pointer.** The two bytes at `+0` and `+2` of `0x1B45C` are `00 00` (offset `0x0000`) and `A1 3D` (segment
  `0x3DA1`). So the far pointer names linear `0x3DA10`, the address the probe pokes. It is the same before and
  after the step in all 126 cells, and in every cell of every run. The near reading `0x14A00 + 0` is the DS base
  itself and is not the buffer.
- **Body.** The full 1024-byte install body is in the after dump at the far pointer in 126 of 126 cells, with
  offset `+0` in every case and no second copy found. Searching for the body elsewhere found nothing.
- **Layouts (test cells, reload runs).** The primary `far|+0x200|yx` hits 40/40 and 59/59. The other layouts
  behave as follows (reload1 / reload2):

  | Layout | reload1 | reload2 |
  | --- | ---: | ---: |
  | far +0x200 xy | 1/40 = 0.025 | 14/59 = 0.237 |
  | far +0x200 yx, y-1 | 18/33 = 0.545 | 23/54 = 0.426 |
  | far +0x200 yx, y+1 | 19/40 = 0.475 | 38/59 = 0.644 |
  | far +0x200 yx, x-1 | 19/35 = 0.543 | 36/57 = 0.632 |
  | far +0x200 yx, x+1 | 19/40 = 0.475 | 37/53 = 0.698 |
  | far +0x000 / +0x100 / +0x300 (yx) | 0 / 0 / 0 of 40 | 0 / 1 / 1 of 59 |
  | every near layout | 0 | 0 |

  The shuffled means are 0.00 to 0.22. Only the primary layout passes in every tested run.
- **Plane 2 agreement.** The walked plane 2 equals the install GEO decode on 27 of 27 ceiling cells.
- **The neighbours are not the same byte.** Adjacent cells differ in plane 2, so the rates of 0.43 to 0.70 show that
  the byte is indexed by the cell itself and not by a neighbour. This is the one thing these data discriminate.

## Verdict and why

1. **Buffer, on the 99 cells the probe did not write: confirmed.** The far pointer names `0x3DA10` in every run.
   In the reload runs the probe found the buffer already holding the GEO2.DAX/20 body and did not write it
   (`geo_poked` false), and the body is exact there. Plane 2 at `+0x200 + 16*y + x` equals the cell's plane-2 byte
   in 99 of 99 cells. Neighbour, transposed and other-plane layouts do not match. The shuffled control stays low.
2. **Ceiling cells (27): circular.** The probe poked the body into `0x3DA10` before each step, so the 27 of 27 hits
   there say nothing about the game. They are reported, not used.
3. **Route to `0x6AB1`: inconclusive.** Three things are not shown. (a) The reader of the buffer byte: the callee's
   `+0x200` read is by layout, not observed. (b) The writers' store of that byte into `0x6AB1`. (c) That the copy
   from `block+2` ran; the buffer may hold the block from the loader. The primary hit is also close to forced
   whenever the RAM copy is the install body, because the decoder defines plane 2 as `body[512 + 16y + x]`
   (`tests/test_por_cell_buffer_check.py` checks the decoder against that definition). So the buffer check confirms
   that the game's RAM holds the block at the place the layout says. It does not separate a read of plane 2 from any
   other read of that buffer.

**C18 status.** Still HYPOTHESIS. The buffer-level layout is consistent with it, and the layout is specific (the
neighbours fail). The writer link is untested, and that is the step E3 and the static writer work need.

## Limits

- The two non-poked runs share one GEO block (GEO2.DAX/20). The 99 test cells are one block's 16 x 16 grid, so
  they do not test the layout across blocks.
- Plane-2 values in those runs are 8 to 12 distinct bytes, with 1 to 17 cells per value. Per-value rates are not
  meaningful at the low counts.
- One quoted live DS (`0x14A0`) fixes the DGROUP-to-linear map. The pointer words themselves do not depend on it
  (they are read at `0x1B45C`, which the same base gives).
- Failed cells (one in ev-oos-ceiling, three in ev-reload1, one in ev-reload2; `status-failed`) are not in the
  tables.
- `geo_poked` is the probe's own record. It is trusted as written; the tool does not re-read the probe.
- Layouts were fixed before the run and are a small set. A layout outside it is not excluded.

## Not claimed

- No claim that the game's callee reads plane 2 from the buffer, that the fill copy ran, or that `0x6AB1` holds the
  plane-2 byte. Those are the static and live steps (E3 and the writer probes).
- No event id, no mapping from plane 2 to any text, no playable or accepted result.

## Reproduce

```
python tools/por_cell_buffer_check.py --install "<retail install>" \
  --run data/work/por-text/ev-oos-ceiling --run data/work/por-text/ev-reload1 --run data/work/por-text/ev-reload2 \
  --walked data/work/por-ceiling-walked-oos/ceiling-walked.json \
  --out data/work/por-cell-buffer-check --shuffles 20 --seed 1
```

The output has no absolute paths; runs are named by folder. Exit 0 on success, 2 when refused (the output must be
under a `data` folder and outside the install). The buffer verdict in the output is `buffer confirmed`; the route
verdict is `inconclusive`.
