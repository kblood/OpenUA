# Event-variable finder (T2.16): candidate RAM addresses for the current event id

Status: HYPOTHESIS, observation-only. playable: false. Tool: `tools/por_event_var_finder.py`
(test: `tests/test_por_event_var_finder.py`). Output: `data/work/por-event-var-finder/` (git-ignored).
Nothing here is an identification of the variable, and no emulator was run for this step.

## Question

On 2026-11-20 the ev-oos-ceiling run showed that GEO cells whose plane-2 byte is 128, 129, 130,
137 or 141 trigger the event text of the same ECL2/20 script. The question is whether some RAM
address in the guest's 1 MiB dump holds the event id, found from the dumps alone.

## Method (what the tool does)

For each run folder, every record with `status == ok` and readable before and after dumps is a
cell. Its plane-2 byte v is decoded from the install's GEO block (`GEO<n>.DAX/<id>`, index `y*16+x`)
with the `tools/por_plane2_census.py` decoder. That decode agrees with the walked-cells JSON
for all 28 cells of ev-oos-ceiling (test `test_real_plane2_decode_matches_walked_cells`).

A cell HITS an address a (one byte, or the little-endian word at a and a+1) when
`before[a] != after[a]` and `after[a] == R(v)`, with R one of:

- `eq`: v
- `mask7`: v & 0x7F
- `sub128`: v - 128 (only for v >= 128)

A candidate needs a hit in at least 90 % of the eligible cells of the run AND at least 90 % of the
cells of each distinct v. The per-v rule is what rejects a constant address: it can match one v
and not the others. A run needs at least 3 distinct v, otherwise it is not tested. The chance
control shuffles the plane-2 labels among the cells (`random.Random(1)`, 20 shuffles) and counts
passes. The dumps are handled as big integers with one byte per address, so the whole search is
C-speed bytes/int operations. The bit-field code is checked against a naive per-address loop in
the tests.

Runs (install `G:/Games/Pool of Radiance`, read only; `--shuffles 20 --seed 1`):

| Run | Records | Eligible cells | Distinct v | Skipped (reason) |
| --- | --- | --- | --- | --- |
| ev-oos-ceiling | 28 | 27 | 4 (128, 129, 130, 137) | status-failed 1 |
| ev-reload1 | 43 | 40 | 12 | status-failed 3 |
| ev-reload2 | 60 | 59 | 8 | status-failed 1 |
| ev-geo1-18 | 30 | 29 | 12 | status-failed 1 |

The four runs share no cell: zero shared (block, x, y) across the six pairs. Cross-run agreement
is therefore between disjoint cell sets.

## Results

Candidates that pass the rule (7 in total):

| Run | Address | Width | Relation | Hits (per v) |
| --- | --- | --- | --- | --- |
| ev-oos-ceiling | 0x01B4B1 | byte | eq | 27/27 (128 7/7, 129 6/6, 130 7/7, 137 7/7) |
| ev-reload1 | 0x01B4B1 | byte | eq | 40/40 (all 12 v at 100 %) |
| ev-reload1 | 0x03A864 | byte | mask7 | 40/40 |
| ev-reload1 | 0x03AB60 | byte | mask7 | 40/40 |
| ev-reload1 | 0x03A864 | word | mask7 | 40/40 |
| ev-reload1 | 0x03AB60 | word | mask7 | 40/40 |
| ev-reload2 | 0x01B4B1 | byte | eq | 59/59 (all 8 v at 100 %) |

- **Cross-run agreement:** 0x01B4B1 (byte, eq) passes in ev-oos-ceiling, ev-reload1 and
  ev-reload2, with disjoint cells and different id sets (4, 12 and 8 distinct values). It does not
  pass in ev-geo1-18 (29 cells, 12 values).
- **The mask7 candidates are copies, not independent evidence.** In all 40 ev-reload1 cells,
  `after[0x3A864] == after[0x3AB60] == (after[0x1B4B1] & 0x7F)`. They appear only in ev-reload1.
- **Spot check of the top candidate.** In the first cells of ev-oos-ceiling, `before[0x1B4B1]` is
  0x00 and `after[0x1B4B1]` is 0x81, 0x89, 0x80, 0x82 for cells with v = 129, 137, 128, 130. In the
  first cells of ev-reload2, `after` is 0x80 and 0x87 for v = 128 and 135. So the byte holds the cell's
  plane-2 byte exactly, in every cell checked (the sampled cells were not all the cells).

Chance control: in every run, every relation and width, the mean pass count over 20 label
shuffles is 0 (the shuffle maximum is 0 too). The real passes listed above are therefore 1 to 2
per combination against 0 by chance. The 95 % one-sided upper bound on the per-address chance
rate for a zero-pass control is 3 / (20 x 1,048,576) = 1.4e-7 (`chance_upper95` in the JSON).

## What this does and does not show

- **0x01B4B1 is the strongest candidate, but it may be a copy of the cell descriptor, not the event id.**
  After the step, the byte equals the plane-2 byte of the cell the party stands on. A variable
  that caches the current cell's descriptor would look the same. The finder cannot tell "current
  event id" from "current cell's plane-2 byte copied into RAM". The runs only ever show the
  plane-2 value itself, and the event id for a plane-2 value is not known from these data, so the
  two readings are not separated. A discriminator would be a cell whose event id differs from its
  plane-2 byte. None is in these runs.
- **Single-run and copy results are not replication.** The ev-reload1 mask7 pair is the low seven
  bits of 0x01B4B1 in the same run; it does not replicate in ev-reload2 or ev-oos-ceiling.
- **The chance control is weak.** The rule is strict, so shuffled labels almost never pass, and
  zero passes says little about how a real signal would compare with chance on the margin. It
  shows the rule does not fire on random labels in these data, not that the candidate is real.
- **The before dump is taken after the approach poke.** A variable that already holds the id
  before the step is unchanged, so the `before != after` rule excludes it. The search can only
  find addresses that change in the step.
- **Other encodings are not tested.** The relations are eq, v & 0x7F and v - 128 only. The event
  may be stored as a table index, a packed or offset value, or a different width. An absent
  candidate is not evidence against the variable.
- **Per-v rule at small n.** A v with one cell must hit in that cell (100 %). Most v in the reload
  runs have 1 to 6 cells, so the rule is strict for them and loose in what a single cell proves.
- **Addresses are offsets in the 1 MiB dump.** They are not segment:offset pairs. The mapping to
  the DOS real-mode address is not established here.
- **mask7 and sub128 coincide** for every observed v (all v >= 128), so their results are the same
  test under two names.

## Next steps (not done here)

1. Find a cell whose plane-2 byte and event id differ, or a run whose before dump is taken
   before the approach poke, to separate the id from the copied descriptor.
2. Check 0x01B4B1 against the event dispatcher's reads (static), without an emulator, if the
   static dispatch layout is recovered.
3. Re-run this tool on any new run folder; the output is deterministic for a given seed.

Tool: `python tools/por_event_var_finder.py --install "G:/Games/Pool of Radiance" --run <run> ... --out data/work/por-event-var-finder --shuffles 20 --seed 1`.
Each run takes under a minute (the largest, ev-reload2, takes about 23 s; all four together about
62 s). Exit 0 on success, 2 when refused. The JSON has no absolute paths; runs are named by folder.
