# Pool of Radiance masked-id dispatch check (T2.18, hypothesis M)

Status: HYPOTHESIS, static only. `playable: false`, `accepted: false`, `runtime_verified: false`.
Date: 2026-11-20.

Tool: `tools/por_ecl_masked_dispatch.py` (imports `por_ecl`, `por_ecl_var_refs` and
`por_ecl_event_dispatch`). Tests: `tests/test_por_ecl_masked_dispatch.py`: 19 synthetic tests pass and
1 real-install test skips without `OPENUA_POR_INSTALL`; with it set, all 20 pass. Output (git-ignored):
`data/work/por-ecl-masked-dispatch/por_ecl_masked_dispatch.{json,md}`.

Command (install path is a placeholder):

```sh
python tools/por_ecl_masked_dispatch.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-masked-dispatch
```

**Verdict: contradicted** (pre-registered rule, below). Three known literals have a compare in a window,
and none of them reaches its live string within the 10-instruction cap. The verdict does not depend on the
cap: with the cap removed, one id (128) matches, and the rule still gives `contradicted`.

---

## Question

[`por-ecl-var-refs.md`](por-ecl-var-refs.md) (T2.17) gives a candidate ECL word 0xC04F for the GEO
plane-2 byte. The GoldBox note cited there says ECL1#18 reads `[C04F]` with `AND #7F`. Hypothesis M
asks: after that AND, do the script's compares use the masked value (plane-2 & 0x7F: 128 -> 0, 129 -> 1,
130 -> 2, 137 -> 9, 141 -> 13), and does the branch for literal L lead to the string shown live for
plane-2 128+L?

The literal compares on 128..141 are absent ([`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md),
T2.15), so the test looks at compares on 0..13 instead.

Live strings (T2.14, ECL2/20 text, prefix):

| Id | Masked literal | Live text (prefix) |
|---:|---:|---|
| 128 | 0 | YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN |
| 129 | 1 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. |
| 130 | 2 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING A GROUP OF YOUNG WARRIORS |
| 137 | 9 | A LARGE ORC RAISES HIS HEAD AND SNARLS, |
| 141 | 13 | GUARDS RUN TO INTERCEPT YOU. |

---

## Method

- Walk: the decoder's `spec-menus` framing from the header end (`tools/por_ecl.py` `walk_block`), a
  **linear** walk. No branch is followed.
- AND hit: opcode 0x2F (decoder label AND) with one operand slot that is word 0xC04F (codes 0x01, 0x03,
  0x81) and one that is the literal 0x7F (code 0x00 with value 0x7F, or code 0x02 with value 0x7F).
- **Destination: not established.** The decoder labels no operand roles, and the opcode ledger marks AND's
  operand direction unverified (`por-ecl-opcode-ledger.md`). Every slot is reported by position.
- Window: the next 40 instructions in walk order after the AND.
- Compare-like instructions (decoder labels): COMPARE, COMPARE_AND, IF_EQ..IF_GE, ON_GOTO, ON_GOSUB. For
  ON_GOTO only the selector is a comparison; the count is not.
- For each literal L in 0..13: the **first** compare in the window that holds L, and the first string
  operand reached after that compare in walk order (`por_ecl_event_dispatch.first_string_after`).
- A known literal matches when its first string is an `equal` prefix of the live text and sits at most
  **10 instructions** after the compare. The 10 is my choice, fixed in the tool before the first run. The
  sensitivity line removes the cap.
- Branch entries in the window: GOTO / GOSUB targets, and ON_GOTO / ON_GOSUB entries, as raw vaddr and as
  `(vaddr - 0x98FE) mod 65536` (conditional base, `por-ecl-decoder.md`). An IF_* followed by GOTO is
  marked with its IF.

**Pre-registered verdict** (in the tool, before the run; both blocks together):
- `inconclusive` if no AND reads 0xC04F with literal 0x7F in either walk;
- `inconclusive` if a block holding such an AND covers less than 90 % of its body;
- `inconclusive` if no known literal (0, 1, 2, 9, 13) has a compare in any such window;
- `supported` if at least 3 known ids match (within the cap);
- `contradicted` if at least 3 known literals have a compare in a window but fewer than 3 match. The
  "at least 3 tested" condition is my reading of "compares exist"; it is stated in the tool.
- `inconclusive` otherwise.

---

## Results

### Walks

| Block | Instructions | Coverage | Stop | AND total | AND reading 0xC04F | AND with literal 0x7F | Windows |
|---|---:|---:|---|---:|---:|---:|---:|
| ECL2/20 | 762 | 0.9993 | truncated operand at `0x1DFA` | 2 | 2 | 2 | 2 |
| ECL1/18 | 629 | 0.9903 | unknown opcode `0xFF` at `0x1957` | 1 | 1 | 1 | 1 |

Both walks cover more than 90 % of the body, and each AND's 40-instruction window is complete.

### The three ANDs

| Block | Offset | Slots (positional) | Compare-like in window | Branch entries (GOTO/GOSUB) | Other memory word |
|---|---|---|---:|---:|---|
| ECL2/20 | `0x006D` (walk 21) | 0: literal 0x7F; 1: 0xC04F; 2: memory 0x6E82 | 12 | 27 (6) | 0x6E82 |
| ECL2/20 | `0x0089` | 0: literal 0x7F; 1: 0xC04F; 2: memory 0x6E82 | 15 | 27 (6) | 0x6E82 |
| ECL1/18 | `0x01B9` | 0: 0xC04F; 1: literal 0x7F; 2: memory 0x6E79 | 23 | 25 (13) | 0x6E79 |

The ECL1 AND is the GoldBox `AND #7F` at `0x9AB7` under the conditional base (see T2.17). The GoldBox note
cited in T2.17 names only ECL1#18; the two ECL2 ANDs are reported here because they also read 0xC04F with a
literal 0x7F. T2.17 listed them as address-like hits, without the literal check.

### Literal table, per window (the known literals and the literals that were reached)

Only literals with a compare, or a known id, are shown. Distances: compare from the AND; string from the
compare.

| Block / AND | Literal | Compares in window | First compare | First string after it | Text | Known id | Level | Matched (cap 10) |
|---|---:|---:|---|---|---|---:|---|---|
| ECL2/20 `0x006D` | 0 | 2 | `0x0126` COMPARE, +26 | `0x01BA` PRINTCLEAR, +35 | YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN | 128 | equal | no |
| ECL2/20 `0x006D` | 1 | 0 | - | - | - | 129 | - | no |
| ECL2/20 `0x006D` | 2 | 0 | - | - | - | 130 | - | no |
| ECL2/20 `0x006D` | 9 | 0 | - | - | - | 137 | - | no |
| ECL2/20 `0x006D` | 13 | 0 | - | - | - | 141 | - | no |
| ECL2/20 `0x0089` | 0 | 2 | `0x0126` COMPARE, +20 | `0x01BA` PRINTCLEAR, +35 | (same string) | 128 | equal | no |
| ECL1/18 `0x01B9` | 0 | 2 | `0x0234` COMPARE, +21 | `0x029C`, +26 | THEY GLARE AT YOUR PARTY, ... | 128 | no | no |
| ECL1/18 `0x01B9` | 1 | 2 | `0x0213` COMPARE, +12 | `0x029C`, +35 | THEY GLARE AT YOUR PARTY, ... | 129 | no | no |
| ECL1/18 `0x01B9` | 2 | 0 | - | - | - | 130 | - | no |
| ECL1/18 `0x01B9` | 9 | 1 | `0x0229` COMPARE, +18 | `0x029C`, +29 | THEY GLARE AT YOUR PARTY, ... | 137 | no | no |
| ECL1/18 `0x01B9` | 13 | 0 | - | - | - | 141 | - | no |

Other literals with a compare in the ECL1 window (3: one compare at `0x01FD`, +6; string `0x029C`, +41)
also reach `0x029C`. ECL2/20 has no compare on 1, 2, 9 or 13 in either window.

### Known ids

| Id | Masked literal | Tested (a compare in some window) | Matched within 10 | Equal at any distance |
|---:|---:|---|---|---|
| 128 | 0 | yes (ECL2/20 windows, `0x0126`) | no (string +35 from the compare) | yes |
| 129 | 1 | yes (ECL1/18 window, `0x0213`) | no (`THEY GLARE...`) | no |
| 130 | 2 | no (no compare on 2 in any window) | - | - |
| 137 | 9 | yes (ECL1/18 window, `0x0229`) | no (`THEY GLARE...`) | no |
| 141 | 13 | no (no compare on 13 in any window) | - | - |

Tested: 3 (128, 129, 137). Matched within the cap: 0. Matched at any distance: 1 (128).

---

## Verdict

**contradicted.** By the pre-registered rule: 3 known literals have a compare in a window (ids 128, 129,
137), and 0 of them match within 10 instructions. The sensitivity line removes the cap: 1 of 5 (128)
matches, still below 3, so the label is `contradicted` at any cap. Two ids (130, 141) were never tested,
because the windows have no compare on 2 or 13.

## Reading the result

- **The id-128 reach is real but far.** The literal-0 compare in the ECL2/20 windows (`0x0126`) is
  followed, 35 instructions later (61 instructions after the AND in the first window), by the 128 text.
  That is a linear adjacency in the walk. The walk does not show that the compare branches there, and 35
  instructions is well outside the cap.
- **The ECL1/18 tests are cross-block.** The live strings are ECL2/20 text. The windows of ECL1/18 can only
  match text that is also in ECL1/18, and their first strings are `THEY GLARE AT YOUR PARTY`. Literals 0, 1,
  3 and 9 all reach that same string, so the first string after a compare is shared by several literals
  there. A shared "first string after" cannot be the text a particular branch selects. This weakens any
  per-literal reading of the ECL1/18 table.
- **Plane-2 values 130 and 141 are untested.** Hypothesis M needs compares on 2 and 13 in the windows, and
  the walk has none. A static walk cannot test them.
- **The result does not establish a dispatch.** It establishes what the linear walk contains after the
  AND. The destination of the AND is not established, and so the window is not shown to read the AND's
  result.

## Hypothesis labels

- **H-M**: the AND with 0x7F on 0xC04F feeds a compare on the masked value 0..13, and the branch for L
  leads to the live string for 128+L. **Contradicted** on the pre-registered rule; not promoted.
- **H-M-id** (per id): masked literal L reaches the live string for 128+L. Tested for 128, 129 and 137;
  matched within the cap for none; 128 is equal at +35, outside the cap. Not promoted.

## Not claimed

- No control flow: each window is the next instructions in walk order. No branch is followed.
- No opcode semantics: mnemonics and operand roles are the decoder's labels; AND's destination is not known.
- No link between a compare and the string it may select. A string match is text equality.
- No identification of the variable at 0xC04F and no plane-2 to ECL mapping (see T2.17).
- No runtime reachability, no accepted or playable text, no FRUA event mapping, no module.

## Not established

- Which operand slot of the AND is the destination, and whether compares read the AND's result or its other
  memory word (0x6E82 / 0x6E79).
- That the plane-2 byte reaches word 0xC04F (the T2.17 chain rests on one quoted live DS, 0x14A0).
- That the first compare on literal L in a window is the compare the script takes for L.
- That a branch target in a window is taken, or that the first string after it is the one shown.
- The spec-menus framing and the walk coverage of the two blocks (census-supported, not proven).

## Next steps

1. Decide AND operand roles from a source that states them, or from a run that shows the value written
   to the slot; the window tests depend on it.
2. Compares on literal 2 and 13 are absent from both linear walks. Looking further needs a walk that follows
   branch edges, which this tool does not do.
3. A live capture of word 0xC04F at the AND (ECL1/18 `0x01B9`) for a cell with plane-2 130 and 141 would
   test the masked value directly.

Related: [`por-ecl-var-refs.md`](por-ecl-var-refs.md) (T2.17), [`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md)
(T2.15), [`por-ecl-decoder.md`](por-ecl-decoder.md), [`por-ecl-opcode-ledger.md`](por-ecl-opcode-ledger.md),
[`por-event-var-finder.md`](por-event-var-finder.md) (T2.16).
