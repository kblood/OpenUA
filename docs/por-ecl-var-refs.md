# Pool of Radiance ECL variable references for guest linear 0x01B4B1 (T2.17)

Status: HYPOTHESIS, static only. `playable: false`, `accepted: false`, `runtime_verified: false`.
Tool: `tools/por_ecl_var_refs.py` (test: `tests/test_por_ecl_var_refs.py`; 14 synthetic tests pass, and
the real-install test passes with `OPENUA_POR_INSTALL` set). Output (git-ignored):
`data/work/por-ecl-var-refs/por_ecl_var_refs.{json,md}`. Date: 2026-11-20.

Verdict: **found, as a reference only.** Three compare-like instructions in ECL1/18 read the candidate
word 0xC04F. That is a reference, not an identification of the event variable, and the id-range compares
in the same two blocks do not all read it (details below).

---

## Question

[`por-event-var-finder.md`](por-event-var-finder.md) (T2.16) found that the 1 MiB guest RAM byte at linear
0x01B4B1 equals the plane-2 byte of the cell just entered. Could that byte be a variable an ECL script
reads? The task asked for the mapping from the linear address to the ECL operand space, then the list of
ECL2/20 and ECL1/18 instructions whose operands name it.

## Chain of documented facts (no base was guessed)

| Step | Fact | Source |
|---|---|---|
| 1 | Party x, y, facing at linear 0x1B4AD, 0x1B4AE, 0x1B4AF | [`por-runtime-observations.md`](por-runtime-observations.md); `tools/por_explore.py` `POS_ADDRESS` |
| 2 | The same bytes are DGROUP `DS:6AAD`, `6AAE`, `6AAF` in GAME.OVR code | [`por-door-reader-branch-probe.md`](por-door-reader-branch-probe.md) |
| 3 | Live DS is `0x14A0` (one live capture, quoted); static START literal `0x0C7C` | [`por-door-indirect-probe.md`](por-door-indirect-probe.md), [`por-door-ds-entry-probe.md`](por-door-ds-entry-probe.md), [`por-ecl-fixup-probe.md`](por-ecl-fixup-probe.md) (difference `0x0824`) |
| 4 | ECL memory getter (GAME.OVR:0x82DF; guard `cmp [bp+6],0xC04B`): ECL `0xC04B..0xC04F` map to DGROUP `0x6AAD..0x6AB1` | [`por-geo-descriptor-probe.md`](por-geo-descriptor-probe.md) (getter table) |
| 5 | The decoder reads 0x01/0x03/0x81 operands as a little-endian word | `tools/por_ecl.py` `read_operand`; operand classes in [`por-loadpieces-trace.md`](por-loadpieces-trace.md) |

Derived: linear `0x14A00 + 0x6AB1 = 0x1B4B1`, so the candidate is DGROUP `0x6AB1`, which is ECL word
`0xC04F`. The base is the live DS 0x14A0 because it is the only documented base under which the three
position bytes land on the documented party offsets `0x6AAD..0x6AAF` (the position check in the tool).
The static base 0x0C7C maps them to `0xECED..0xECEF`, which the notes do not use, so it is rejected by that
check.

**Base status.** One live DS value, quoted from one capture. It is not shown to hold in every run.

### Candidate words

| Match | Linear | DS offset | ECL word | Basis |
|---|---|---|---|---|
| neighbour -2 | 0x1B4AF | 0x6AAF | 0xC04D | documented getter case 2, **the party facing byte** |
| neighbour -1 | 0x1B4B0 | 0x6AB0 | 0xC04E | documented getter case 3 |
| **primary** | **0x1B4B1** | **0x6AB1** | **0xC04F** | documented getter case 4 |
| neighbour +1 | 0x1B4B2 | 0x6AB2 | 0xC050 | extrapolated past the five documented cases |
| neighbour +2 | 0x1B4B3 | 0x6AB3 | 0xC051 | extrapolated past the five documented cases |

Controls (documented party bytes, not candidates): x `0xC04B`, y `0xC04C`, facing `0xC04D`.

The `-2` neighbour is the facing byte, so a `-2` hit is a facing reference and says nothing about
0x01B4B1. The `+1` and `+2` words are outside the five documented getter cases, so their mapping is an
extrapolation.

---

## Method

- Walk: `spec-menus` framing from the header end, linear (no branch edge followed), through
  `tools/por_ecl.py` `walk_block`, the same walk as [`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md).
- Address-like operand: codes 0x01, 0x03 (memory reference, word) and 0x81 (runtime pointer, word). The
  literal codes 0x00 and 0x02 are never address-like; a literal equal to a candidate is counted and
  excluded. The 0x7F operand has an 8-bit field and cannot hold 0xC04F, so it is not scanned.
- Walked operands include the count operands (for ON_GOTO and ON_GOSUB these are jump entries).
- Per hit: walk position, opcode, mnemonic, slot, the next 4 instructions, and the first decoded candidate
  string after it in walk order.
- **Pre-registered verdict** (fixed in the tool before the run): `inconclusive` if no base passes the
  position check; `found` if the primary word is an address-like operand of a compare-like instruction
  (COMPARE, COMPARE_AND, IF_EQ..IF_GE) in either walk; `inconclusive` if it appears only in other
  instructions, or a walk covers less than 90 % of its body; `not found` otherwise. Neighbour hits never
  change the verdict.

---

## Results

| Block | Instructions | Coverage | Stop | Address-like hits | Primary | Primary in compare-like | Neighbours | Literal-equal (excluded) | Control hits |
|---|---:|---:|---|---:|---:|---:|---:|---:|---:|
| ECL2/20 | 762 | 0.9993 | truncated operand at `0x1DFA` | 7 | 2 | 0 | 5 (all -2) | 0 | 13 |
| ECL1/18 | 629 | 0.9903 | unknown opcode `0xFF` at `0x1957` | 8 | 5 | 3 | 3 (all -2) | 0 | 9 |

### Primary-word hits (0xC04F)

| Block | Offset | Mnemonic | Operand | Compare-like | Next 4 (offsets) | First candidate string after |
|---|---|---|---|---|---|---|
| ECL1/18 | `0x002D` | COMPARE | memory `0xC04F` against literal 132 | yes | `0x0033` IF_EQ, `0x0034` SAVE, `0x003A` COMPARE, `0x0040` IF_EQ | +62, the plaza VERTICAL_MENU text |
| ECL1/18 | `0x003A` | COMPARE | memory `0xC04F` against literal 138 | yes | `0x0040` IF_EQ, `0x0041` SAVE, `0x0047` COMPARE, `0x004D` IF_GT | +59, the same plaza text |
| ECL1/18 | `0x01B9` | AND | memory `0xC04F`, literal `0x7F`, memory `0x6E79` | no | `0x01C2` ON_GOTO, `0x01EC` RANDOM, `0x01F2` COMPARE, `0x01F8` IF_LT | +47 |
| ECL1/18 | `0x04F4` | COMPARE | memory `0xC04F` | yes | `0x04FA` IF_LT, `0x04FB` GOTO, `0x04FF` COMPARE, `0x0505` IF_GT | +15, "THE PARTY RUNS AND ESCAPES." |
| ECL1/18 | `0x18B5` | SAVE | memory `0xC04F` | no | `0x18BC` EXIT, `0x18BD` COMPARE, `0x18C3` IF_EQ, `0x18C4` EXIT | +5 |
| ECL2/20 | `0x006D` | AND | memory `0xC04F` | no | `0x0076` EXIT, `0x0077` SAVE, `0x007D` PICTURE, `0x0080` SAVE | +5 |
| ECL2/20 | `0x0089` | AND | memory `0xC04F` | no | `0x0092` SAVE, `0x0098` SAVE, `0x009E` SAVE, `0x00A4` SAVE | +55, "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN" |

The full table, with the neighbour hits and their strings, is in the generated markdown.

### Id-range compares (literal 128..141 in a compare-like instruction)

| Block | Count | Reading 0xC04F | Memory word for the other ids |
|---|---:|---:|---|
| ECL2/20 | 1 (id 128 at `0x181A`) | 0 | `0x6DC7` |
| ECL1/18 | 10 | 2 (ids 132 at `0x002D`, 138 at `0x003A`) | id 128 (six compares, `0x04FF`..`0x18A9`): `0x6DC7`; id 137 (two, `0x18BD`, `0x18F5`): `0x4A1A` |

The ECL1/18 count (10) and the ids match [`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md) (six 128s, one
132, one 137 pair, one 138).

---

## Reading the result

- **Found, as a reference.** Three compare-like instructions in ECL1/18 (`0x002D`, `0x003A`, `0x04F4`) read
  word `0xC04F`. The two at `0x002D` and `0x003A` compare it with ids 132 and 138, the same plaza compares
  the event-dispatch note flagged. That note had the literal compares but not their memory word.
- **The GoldBox cross-check holds on the decoder's reading.** GoldBox `pool-natural-encounter-route.md`
  (cited in [`por-geo-descriptor-probe.md`](por-geo-descriptor-probe.md) as G5, not checked there) says ECL1#18 at `9AB7` reads `[C04F]` with `AND #7F`. Under the
  conditional base `0x98FE` (`por-ecl-decoder.md`), `0x9AB7` is block offset `0x01B9`, and that is the AND
  above: memory `0xC04F` with literal `0x7F`. This agrees with the T2.16 `mask7` relation, but the agreement
  rests on the conditional base and on the GoldBox text, not on a run. Whether the AND's first operand is
  the destination or a source is not established.
- **Against the simple reading (0xC04F holds the event id).** The id-128 compares read `0x6DC7`, not `0xC04F`,
  in both blocks, and the one id-range compare in ECL2/20 (the 128 text) reads `0x6DC7` too. The ids 129, 130,
  137 and 141 that the live evidence observed have no compare on `0xC04F` in ECL2/20 at all. Only the ECL1/18
  plaza compares (132 and 138) read it. The static data do not show `0xC04F` as the variable the observed
  ids are compared with.
- **The 0x89 AND hit in ECL2/20** is followed, at distance 55, by the 128 slums text. That is linear adjacency
  in an AND, not a link: no compare reads `0xC04F` there.
- **Facing overlap.** Five ECL2/20 and three ECL1/18 hits read `0xC04D`, the facing byte. They are facing
  reads, not evidence for `0x01B4B1`.

## Hypothesis labels

| Label | Meaning here |
|---|---|
| H-DS | Linear 0x1B4B1 = DS 0x14A0 : 0x6AB1 under the live base. HYPOTHESIS: one quoted live DS, and the position check. |
| H-ECL | DGROUP 0x6AB1 is ECL word 0xC04F (getter table, five documented cases). HYPOTHESIS: the decoder's word is the address the getter receives. |
| H-REF | A compare-like operand names 0xC04F (ECL1/18 at 0x002D, 0x003A, 0x04F4). A reference, not an identification. |
| H-ID (not supported here) | 0xC04F holds the event id. The id-128 compares read another word, and only the 132 and 138 compares read 0xC04F. Not promoted. |

None of these labels is promoted.

## Not claimed

- No identification of the event variable. A reference is not the event id.
- No opcode semantics. Mnemonics are the decoder's GoldBox-derived labels, and the operand direction of AND, SAVE
  and ADD is not established.
- No control flow. Each walk is linear; branch edges are not followed.
- No runtime reachability, no accepted or playable text, no FRUA event mapping, no module.
- No emulator run. The T2.16 dumps were not re-read.

## Not established

- That the decoder's word for a 0x01, 0x03 or 0x81 operand is the ECL address the getter receives. The
  getter's guard and cases are the only evidence, and they are not checked against the walk here.
- That the ECL memory array is the DGROUP bytes `0x6AAD..0x6AB1` for every ECL script.
- That the live DS is 0x14A0 in every run. One quoted capture is the only source.
- That the byte written to `0x6AB1` is the GEO plane-2 byte ([`por-geo-descriptor-probe.md`](por-geo-descriptor-probe.md)).
- The ECL words `0xC04D..0xC051` beyond the getter cases shown (the +1 and +2 words are extrapolated).
- The spec-menus framing and the walk coverage of either block (census-supported, not proven).
- Which id the `up` key carries, so whether the 132 and 138 compares are the plaza's dispatch.

## Limits

- Static only, with one base. The position check accepts one DS value, so the candidate set depends on
  that quoted value.
- The `-2` neighbour is the facing byte, so the neighbour evidence is weak in both directions.
- Linear walks: a hit is a position in walk order. The "first string after" is a count, not a path.
- The GoldBox cross-check uses the conditional base `0x98FE`.

## Next steps

1. Trace the ECL memory getter's caller to see whether the decoder's word is the address it receives (the
   guard `cmp [bp+6],0xC04B` says yes for the five cases; the AND and COMPARE reads should match it).
2. A live capture of word `0xC04F` at the ECL1/18 plaza compares (`0x002D`, `0x003A`) at the first `up`:
   the value there would separate the id reading from the copied-descriptor reading.
3. Check the ECL2/20 id-128 compare's `0x6DC7` word against the same getter, to see whether the ids are
   compared through different memory words.

Tool: `python tools/por_ecl_var_refs.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-var-refs`.
Exit 0 on success, 2 on a named refusal. The JSON has no absolute paths, and two runs are byte-identical.
Sources are the ECL files' SHA-256 (ECL2.DAX `6ad6dc5a...`, ECL1.DAX `b1d08075...`).

Related: [`por-event-var-finder.md`](por-event-var-finder.md) (T2.16), [`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md)
(T2.15), [`por-ecl-entry-table.md`](por-ecl-entry-table.md) (T2.13), [`por-ecl-decoder.md`](por-ecl-decoder.md),
[`por-geo-descriptor-probe.md`](por-geo-descriptor-probe.md), [`por-door-reader-branch-probe.md`](por-door-reader-branch-probe.md).
