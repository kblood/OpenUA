# Pool of Radiance ECL word reader (T3.15)

Status: HYPOTHESIS, read-only RAM check. `playable: false`, `accepted: false`, `runtime_verified: false`.
Tool: `tools/por_ecl_word_reader.py` (test: `tests/test_por_ecl_word_reader.py`; 22 pass without the install and
24 with it, 2 real-data tests skipped without). Head evaluator: `tools/por_ecl_head_predict.py` with the new
`--word NAME=VALUE` (test: `tests/test_por_ecl_head_predict.py`; the default output is byte-identical to the T3.12
run). Outputs (git-ignored): `data/work/por-ecl-word-reader/`, `data/work/por-ecl-head-predict-word-before/`,
`data/work/por-ecl-head-predict-word-after/`. Date: 2026-11-21. No emulator was run; the dumps were read only.

**Verdict: the reader works for the four head words in the runs that pass its control, and it reads the table
words as 0. The head is still inconclusive.** With those values the evaluator decides the first compares of the
head, but every one of the 8 assumption sets stops before any inline string, for all 12 plane-2 values. No set
reproduces "all 12 reach the plaza text". The DGROUP control, which is the check on the plane-2 premise, **fails
in ev-geo1-18**, so the head rerun for that run rests on a premise the run does not support.

---

## Question

[`por-ecl-getter-decode.md`](por-ecl-getter-decode.md) (T3.14) decoded the getter's non-DGROUP branch. Words 0x4A34,
0x4A35 and 0x4AE7 take class 0 and 0x6DD2 takes class 1. Each reads a far pointer kept in DS (class 0 at DS
0x49D2 / 0x49D4, class 1 at DS 0x49D6 / 0x49D8), then a table word at `seg:(ptr + 2*w + C) mod 2^16`. Under the
live DS 0x14A0 the pointer cells are at linear 0x193D2..0x193D9. The task asked for three things:

1. read those pointer cells and the table words from the RAM dumps of ev-geo1-18 (and ev-oos-ceiling, values only);
2. check the reader with the DGROUP control: word 0xC04F, linear 0x1B4B1, must reproduce the cell's plane-2 byte;
3. re-run the head evaluator for the 12 plane-2 values with the words read from the BEFORE dump (and separately
   from the AFTER dump), and say which assumption set, if any, reproduces the live result.

## Method

- **Access from the decoder, not from a table.** `derive_access` runs the getter decoder
  (`tools/por_ecl_getter_decode.py`, imported: `run_getter`, `decode_all`, `self_check`) for each word. The class is
  the decoder's type class. A table word is accepted only when its class is 0 or 1 and its far-pointer cells are
  the documented pair for that class. The DGROUP control is accepted only in class 4 on the DS read at `0x840E`.
  Any other word is refused and listed. The getter's self-check must pass first.
- **Reading a dump.** The pointer `P` and segment `S` are read little-endian at the documented DS cells. The target
  is `(S << 4) + ((P + k) & 0xFFFF)`, where `k` is the decoder's displacement (`2*w + C` as the decoder computes
  it: 616 = 0x268 for 0x4A34, 1444 = 0x5A4 for 0x6DD2). The word is read at the target and the next byte
  (offset + 1 wraps in 16 bits). A target past the dump is reported, not read.
- **Live DS 0x14A0** is the one documented base. The dumps agree with it: the party bytes at DS:0x6AAD..0x6AAF
  (linear 0x1B4AD..0x1B4AF) equal the events positions in **29 of 29** ev-geo1-18 cells and **27 of 27**
  ev-oos-ceiling cells, before and after.
- **Control.** The byte at DS:0x6AB1 (linear 0x1B4B1) in the AFTER dump must equal the cell's plane-2 byte, which
  is decoded from the install's GEO block with `Plane2Source` (the decoder of `tools/por_map.py`, as in
  `tools/por_event_var_finder.py`). The finder's rule: at least 90 % of cells, and at least 90 % of the cells of
  each value. The control must pass for the other readings in that run to be trusted.
- Runs are read from `events.json` records with status `ok` (ev-geo1-18: 29 of 30, record 10 is `failed`;
  ev-oos-ceiling: 27 of 28, one `failed`).

## Results

### Access (derived from the decoder)

| word | class | pointer cells (offset, segment) | displacement | decoder read |
| --- | ---: | --- | ---: | --- |
| `0x4A34` | 0 | DS 0x49D2, DS 0x49D4 | 0x268 | 0x8305 |
| `0x4A35` | 0 | DS 0x49D2, DS 0x49D4 | 0x26A | 0x8305 |
| `0x4AE7` | 0 | DS 0x49D2, DS 0x49D4 | 0x3CE | 0x8305 |
| `0x6DD2` | 1 | DS 0x49D6, DS 0x49D8 | 0x5A4 | 0x8334 |
| `0xC04F` (control) | 4 | DGROUP DS 0x6AB1 | - | 0x840E |

No word was refused in the two runs. `0x6F00` (class 4, no table) is refused in the real-data test.

### Pointer cells and table words: constant, and nearly empty

| run | word | pointer (P : S) | target (linear) | value before / after, every cell | nonzero bytes in the 256-byte window |
| --- | --- | --- | --- | --- | --- |
| ev-geo1-18 (29 cells) | 0x4A34 | 0x0000 : 0x3996 | 0x39BC8 | 0x0000 / 0x0000 | 1 |
| ev-geo1-18 | 0x4A35 | 0x0000 : 0x3996 | 0x39BCA | 0x0000 / 0x0000 | 1 |
| ev-geo1-18 | 0x4AE7 | 0x0000 : 0x3996 | 0x39D2E | 0x0000 / 0x0000 | 5 |
| ev-geo1-18 | 0x6DD2 | 0x0000 : 0x3A16 | 0x3A704 | 0x0000 / 0x0000 | 3 |
| ev-oos-ceiling (27 cells) | the same four | the same pairs | the same targets | 0x0000 / 0x0000 | the same counts |

- **Constant across cells and across phases.** The pointer pairs and the target addresses are the same in every
  cell, before and after the step. The values are the same too. Every target lies inside the dump.
- **The zero is a read, but a weak one.** The 256-byte window at each target holds 1 to 5 nonzero bytes. The
  readings are zero because the table is almost empty at those addresses, not because the reader fails to find
  data. Whether the game reads these entries from this table in play is not shown here.
- The head's compares therefore see **0** for 0x4A34, 0x4A35, 0x4AE7 and 0x6DD2, in every cell and in both phases.

### Control: the DGROUP byte at linear 0x1B4B1

| run | after byte = plane-2 byte | per value (after hits / cells) | verdict |
| --- | --- | --- | --- |
| ev-oos-ceiling | **27 / 27** | 128: 7/7, 129: 6/6, 130: 7/7, 137: 7/7 | **pass** (agrees with T2.16) |
| ev-geo1-18 | **2 / 29** | 128: 2/2; the other 10 values: 0/27 | **fail** |

In ev-geo1-18 the byte at 0x1B4B1 is **0x80 in every cell before and after**, whatever the plane-2 byte is (1, 3, 5,
11, 128, ... 138). The two hits are the two cells with plane-2 = 128. The control does not reproduce the plane-2
byte in this run. That is the same result the finder recorded ("does not pass in ev-geo1-18"). The T2.16 claim
(the byte at 0x1B4B1 is the plane-2 byte) holds in ev-oos-ceiling, as the finder recorded, and fails here.

**Consequence.** The ev-geo1-18 table readings are not distrusted for their own pointer and value, which are the
same as ev-oos-ceiling's, where the control passes. But the **sweep premise of the head evaluator** (word 0xC04F
holds the plane-2 byte in the ev-geo1-18 cells) is not supported by that run, so the head rerun below is a rerun
on a premise the run contradicts. Read it as "what the evaluator says if the premise holds", nothing more.

### Head rerun (tools/por_ecl_head_predict.py, `--word` for the four words)

Both reruns use `--word 0x4A34=0 --word 0x4A35=0 --word 0x4AE7=0 --word 0x6DD2=0`. The BEFORE and AFTER readings
agree for every value (`head inputs: agree within value: yes; shared: yes`), so the two runs are identical in
their inputs and their outputs. Word 0xC04F is the sweep (each of the 12 plane-2 values).

- **Overall verdict: inconclusive** (96 of 96 primary runs undetermined, both reruns).
- **No value reaches an inline string under any of the 8 primary sets.** The path stops before the menu in every
  case. So none is "the plaza text", and none is "a different text" either. The plaza prompt is at block offset
  0x0138 and the head never reaches it.
- **The stop depends on the set, not on the value.** For each set the same stop holds for all 12 values:

| set (word rule / IF polarity / COMPARE order) | stop, all 12 values | first string reached |
| --- | --- | --- |
| raw / exec-on-true / mem-left | EXIT at 0x0054 (subroutine end, not modelled) | none |
| raw / exec-on-true / lit-left | GOSUB at 0x001D (subroutine call, not modelled) | none |
| raw / skip-on-true / mem-left | GOSUB at 0x001D | none |
| raw / skip-on-true / lit-left | EXIT at 0x0054 | none |
| mask7 / exec-on-true / mem-left | EXIT at 0x0054 | none |
| mask7 / exec-on-true / lit-left | GOSUB at 0x001D | none |
| mask7 / skip-on-true / mem-left | GOSUB at 0x001D | none |
| mask7 / skip-on-true / lit-left | EXIT at 0x0054 | none |

- **Why the order matters here.** The first compare (0x0016) reads 0x4A34 = 0 against the literal 64. With
  `mem-left` the sign is -1, so IF_GE is false and the next instruction (the GOSUB) is skipped; the path reaches
  the EXIT at 0x0054. With `lit-left` the sign is +1, IF_GE is true and the GOSUB runs. This is the one place where
  COMPARE operand order changes the result, and it changes the stop, not a string.
- **The plane-2 value only changes the path at two IFs.** For 132 (0x0033) and 138 (0x0040), the IF_EQ on the
  0xC04F compare runs its SAVE, and for every other value it skips. Both branches meet at the same stop. So the
  path differs between values but not in the outcome.
- **Which set reproduces "all 12 reach the plaza text": none.** No set determines a string for any value, so the
  live result is neither confirmed nor contradicted by the head.

The head rerun therefore moves the head from "undetermined at the first compare" (T3.12) to "determined through
the first compares, then undetermined at a subroutine boundary the evaluator does not model". It does not reach
the menu.

### Ev-oos-ceiling (values only, no head evaluation)

The same four words are 0 and the same pointer pairs apply in all 27 cells (before and after). Its control
passes (27/27). Its 27 eligible records are GEO cells (GEO2/15, GEO3/14, GEO6/25, GEO7/22, GEO7/23, GEO8/13,
GEO8/27), not ECL2/20 cells, so the task's label "body ECL2/20" is not what the records say; the reader reads
whatever the cells are. Its plane-2 values are 128, 129, 130 and 137. The values agree with ev-geo1-18's.

## What this shows and does not show

- **Shows:** the getter's table pointer pairs for the four head words are constant in both runs, and the words
  read 0 there. The live DS base 0x14A0 is consistent with the party bytes in all 56 cells. The DGROUP control
  passes in one run and fails in the other.
- **Does not show:** that the 0 values are what the game's head compares in play (the table windows are nearly
  empty); that 0xC04F is the plane-2 byte in ev-geo1-18 (the control fails there); that the head reaches the
  plaza prompt; or anything about play.

## Documented pairs (T3.13, kept)

The earlier check asked which ECL words have a documented guest address. The getter table (T3.13) documents
only the DGROUP ladder for words `>= 0xC04B`. The pairs are kept here as the record of that check.

| # | ECL word | Guest address | Source | Evidence class | Range |
| --- | --- | --- | --- | --- | --- |
| P1 | `0xC04B` | DGROUP `0x6AAD` (party x) | [`por-geo-descriptor-probe.md`](por-geo-descriptor-probe.md) getter table, case 0 | retail bytes (static) | `>= 0xC04B` |
| P2 | `0xC04C` | DGROUP `0x6AAE` (party y) | same table, case 1 | retail bytes (static) | `>= 0xC04B` |
| P3 | `0xC04D` | DGROUP `0x6AAF` (party facing) | same table, case 2 | retail bytes (static) | `>= 0xC04B` |
| P4 | `0xC04E` | DGROUP `0x6AB0` | same table, case 3 | retail bytes (static) | `>= 0xC04B` |
| P5 | `0xC04F` | DGROUP `0x6AB1` | same table, case 4 (read at file offset `0x840E`) | retail bytes (static) | `>= 0xC04B` |
| P6 | `0xC04F` | linear `0x1B4B1` | [`por-ecl-var-refs.md`](por-ecl-var-refs.md) (T2.17), via live DS `0x14A0` | one live capture (DS value) plus P5 | `>= 0xC04B` |

P1 to P5 are one function (the getter at `GAME.OVR:0x82DF`, read as five cases of one ladder). P6 rests on the
one quoted DS value. Below `0xC04B` there was no documented pair at T3.13; the T3.14 decode
([`por-ecl-getter-decode.md`](por-ecl-getter-decode.md)) supplies the table access for the four head words, and
this note reads it.

## Hypothesis labels

| Label | Meaning here |
| --- | --- |
| H-TABLE | The class-0 and class-1 far-pointer reads of the getter, at DS 0x14A0, give the head words' table entries. HYPOTHESIS: the decode is static; the reads are as the decoder runs them. |
| H-ZERO | The table words read 0 in both runs. HYPOTHESIS: the windows are nearly empty, so 0 may be the table's real content or a region the game does not use. Not promoted. |
| H-DGROUP | The DGROUP byte at linear 0x1B4B1 is the plane-2 byte. Passes in ev-oos-ceiling (27/27), fails in ev-geo1-18 (2/29). Not promoted. |
| H-HEAD-SWEEP | Word 0xC04F holds the plane-2 byte in the head evaluator. Rests on H-DGROUP, so it is unsupported in ev-geo1-18. Not promoted. |
| P1..P6 | The documented pairs above. |

None of these labels is promoted. `playable: false`.

## Not claimed

- No meaning for any ECL word. A read is not an identification.
- No claim that the zero table values are the game's values in play. The windows hold 1 to 5 nonzero bytes.
- No claim that 0xC04F is the event id or the plane-2 byte in ev-geo1-18. The control fails there.
- No head path reaches the plaza prompt. No set reproduces the live result. No runtime reachability.
- No emulator was run, and no dump was written.

## Reproduce

```sh
python tools/por_ecl_word_reader.py --install "PATH/TO/POOLRAD" --out data/work/por-ecl-word-reader
python tools/por_ecl_head_predict.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-head-predict-word-before \
    --word 0x4A34=0 --word 0x4A35=0 --word 0x4AE7=0 --word 0x6DD2=0 --events data/work/por-text/ev-geo1-18/events.json
python tools/por_ecl_head_predict.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-head-predict-word-after \
    --word 0x4A34=0 --word 0x4A35=0 --word 0x4AE7=0 --word 0x6DD2=0 --events data/work/por-text/ev-geo1-18/events.json
OPENUA_POR_INSTALL='PATH/TO/POOLRAD' python -m pytest tests/test_por_ecl_word_reader.py tests/test_por_ecl_head_predict.py -q --no-header -p no:cacheprovider
```

The reader's `head_inputs` section gives the values to feed `--word`; they must agree within each value (they do
here). The reader exits 0 with a failed control; the verdict is in its JSON and Markdown.

## Related

[`por-ecl-getter-decode.md`](por-ecl-getter-decode.md) (T3.14, the access), [`por-ecl-head-predict.md`](por-ecl-head-predict.md)
(T3.12, the evaluator's first verdict), [`por-ecl-var-refs.md`](por-ecl-var-refs.md) (T2.17, DS 0x14A0 and the
0xC04F reference), [`por-event-var-finder.md`](por-event-var-finder.md) (T2.16, the byte at 0x1B4B1 and the
ev-geo1-18 non-pass), [`por-geo-descriptor-probe.md`](por-geo-descriptor-probe.md) (the DGROUP ladder).
