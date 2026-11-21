# Pool of Radiance ECL event-dispatch check (T2.15)

Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`. No event
mapping is made and no module is written. Date: 2026-11-20.

Tool: `tools/por_ecl_event_dispatch.py`. Tests: `tests/test_por_ecl_event_dispatch.py` (37 pass and
2 real-install checks skipped without `OPENUA_POR_INSTALL`; 39 pass with it set). Output (git-ignored):
`data/work/por-ecl-event-dispatch/ecl2-20/` and `.../ecl1-18/`, each `por_ecl_event_dispatch.{json,md}`.

Command (install path is a placeholder):

```sh
python tools/por_ecl_event_dispatch.py --install "PATH/TO/POOLRAD" --ecl 2 --block 20 \
    -o data/work/por-ecl-event-dispatch/ecl2-20
python tools/por_ecl_event_dispatch.py --install "PATH/TO/POOLRAD" --ecl 1 --block 18 \
    -o data/work/por-ecl-event-dispatch/ecl1-18
```

---

## Question

Live evidence (T2.14, 2026-11-20): GEO cells with plane-2 values 128, 129, 130, 137 and 141, in
several GEO blocks, produced these ECL2/20 strings with the ECL2/20 body loaded:

| Id | Observed text (prefix) |
|---|---|
| 128 | YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN |
| 129 | SEVERAL ORCS ARE ARGUING OVER SOME PAPERS. |
| 130 | A HEALTHY-LOOKING GOBLIN IS INSTRUCTING A GROUP OF YOUNG WARRIORS |
| 137 | A LARGE ORC RAISES HIS HEAD AND SNARLS, |
| 141 | GUARDS RUN TO INTERCEPT YOU. |

The ECL2/20 header has five entry slots (block offsets 22, 119, 272, 331, 352), so an id is not a direct
slot index (`docs/por-ecl-entry-table.md`).

**Hypothesis D** (orchestrator reading, from the T2.13 verdict; not established): an entry slot runs on
each step, and the script compares the cell's event id, a game variable, with constants 128..141 through
COMPARE, IF_*, ON_GOTO or GETTABLE, then branches to that event's code. D also offers a reason for
ECL1/18's plaza text firing on the first `up` in every cell.

This note tests D **statically**, in the one form a static check can see: the constants are literal
operands of a compare-like instruction.

---

## Method

- Walk: the decoder's `spec-menus` framing from the header end (`tools/por_ecl.py`), a **linear** walk.
  No branch edge is followed.
- Compare-like instructions are the decoder's own labels: COMPARE, COMPARE_AND, IF_EQ, IF_NE, IF_LT,
  IF_GT, IF_LE, IF_GE (class `compare`); ON_GOTO, ON_GOSUB (`table-branch`); GETTABLE (`lookup`);
  GOTO, GOSUB (`branch`). All are listed. Only the first three classes are checked for constants. A
  `branch` operand is a jump target, so it is never a constant.
- Operand classes follow `docs/por-loadpieces-trace.md`. A **constant** is a literal operand: code
  `0x00` (imm8, value = high byte) or `0x02` (imm16, value = word). Memory references (`0x01`, `0x03`,
  `0x7F`), runtime pointers (`0x81`), string operands (`0x80`) and opcode bytes are never constants.
- For ON_GOTO and ON_GOSUB only the selector (operand 0) is checked. The count and the entry vaddrs are
  not comparisons.
- A flagged instruction is one with a constant whose value is in 128..141. For each: the walk position,
  the header entry slot whose linear range holds it (base `0x98FE`, conditional), the next 6
  instructions, and the first 0x80 string operand reached after it in walk order.
- The first string is compared with the observed text. `equal` means the candidate text starts with the
  observed prefix. `contains` means the prefix appears inside it. `no` is anything else.
- **Pre-registered verdict** (fixed in the tool before the run): `inconclusive` if the block has no
  observed id to test; `contradicted` if an observed id has no flagged literal comparison anywhere in
  the linear walk; `supported` if every observed id has a flagged comparison whose first string after it
  is equal to its text; `inconclusive` otherwise.

---

## Numbers

### ECL2 block 20 (the goblin block)

| quantity | value |
|---|---:|
| instructions in the spec-menus walk | 762 |
| walk stop | truncated operand at `0x1DFA` (7674), 5 bytes before the end |
| decoded fraction of the body | 0.9993 |
| compare-like instructions | 314 (compare 184, table-branch 20, lookup 7, branch 103) |
| flagged compare-like instructions | **1** |
| id-range literal operands, any instruction | COMPARE 1 (value 128); TREASURE 2 (values 129 at `0x0A92`, 131 at `0x17FD`; TREASURE is not compare-like) |

Per id:

| Id | Observed text | Literal compares | First string after equal | Observed text in the walk |
|---|---|---:|---:|---|
| 128 | monster-crawling slums | 1 | 0 | PRINTCLEAR `0x01BA`, prefix equal |
| 129 | orcs arguing | **0** | - | PRINTCLEAR `0x052C` |
| 130 | goblin instructing | **0** | - | PRINTCLEAR `0x058A` |
| 137 | large orc snarls | **0** | - | PRINTCLEAR `0x10A7` |
| 141 | guards intercept | **0** | - | PRINTCLEAR `0x125B` |

The one flagged instruction:

- `0x181A` COMPARE, operand 0 a memory reference (`0x01`), operand 1 literal 128. Entry slot 4 (range
  from `0x0160`, open to the end).
- Next six: `0x1820 IF_GT`, `0x1821 GOTO`, `0x1825 COMPARE` (memory reference against literal 1),
  `0x182B IF_LT`, `0x182C ADD` (literal 1 and two memory references), `0x1835 IF_LT`.
- First string after it: `0x191C` at walk index 656, distance 57, candidate text `YOU HIDE.`. This is not
  the observed slums text. Match: **no**.

Every observed text sits in one PRINTCLEAR operand, so each is reached only by its own PRINTCLEAR. None of
the four texts for ids 129, 130, 137 and 141 is preceded by a literal compare with its id.

### ECL1 block 18 (the plaza block)

| quantity | value |
|---|---:|
| instructions in the spec-menus walk | 629 |
| walk stop | unknown opcode `0xFF` at `0x1957` (6487) |
| decoded fraction of the body | 0.9903 |
| compare-like instructions | 306 (compare 149, table-branch 20, lookup 12, branch 125) |
| flagged compare-like instructions | **10** (all COMPARE) |
| id-range literal operands, any instruction | COMPARE 10; SAVE 1 (literal 128 at `0x1411`); OR 1 (literal 128 at `0x141D`) |

Flagged compares, by id: 128 six times, 132 once, 137 twice, 138 once. Their first strings:

- `0x002D` COMPARE (walk 5), memory reference against literal **132**, entry slot 2 (range from `0x0016`,
  to `0x0062`). First string after: the plaza VERTICAL_MENU text at `0x0138` (walk 67, distance 62),
  `THE PLAZA AHEAD IS CROWDED WITH MONSTERS. HOW WILL YOU PROCEDE?`. **Equal** to the plaza text.
- `0x003A` COMPARE (walk 8), memory reference against literal **138**, same slot. First string after: the
  same plaza menu text, distance 59. **Equal.**
- The other eight compares (six against 128, two against 137) are followed by other strings, for example
  `THE PARTY RUNS AND ESCAPES.` (`0x0525`) and `THE BATTLE IS OVER, THE PATRONS RETURN TO DRINKING.`
  (`0x10F2`). None of them is the plaza text.

The two plaza-matching compares sit in the walk before the plaza menu, which is at the header slot 2 range.
That is a linear fact. It does not show that either compare guards the menu. Which id the `up` key carries
is not in the live note, so the test cannot say whether 132 or 138 is the `up` step.

---

## Per-id findings (the five ids asked for)

| Id | Literal compare with this constant (ECL2/20) | First string after it equals the observed text | Note |
|---|---|---|---|
| 128 | yes, one, at `0x181A` (slot 4) | **no**: `YOU HIDE.` (distance 57) | the only id-range literal compare in the block |
| 129 | **no** | not testable | only a TREASURE literal, not a compare |
| 130 | **no** | not testable | the goblin text is in a PRINTCLEAR at `0x058A` |
| 137 | **no** | not testable | |
| 141 | **no** | not testable | |

---

## Verdict on D

**CONTRADICTED** in the literal-constant form, under the pre-registered rule. Four of the five observed ids
(129, 130, 137, 141) have no literal compare with their constant anywhere in the 762-instruction walk of
ECL2/20 (decoded fraction 0.9993). The fifth (128) has one compare, and the string after it is not the
observed text.

Scope, so the word is not over-read:

- It tests literal constants only. A constant that reaches the compare through a variable, a GETTABLE
  table, or arithmetic is **not** tested. This block contains no id-range literal in any instruction except
  that one COMPARE and two TREASURE operands, so a literal route through a SAVE is ruled out here. A
  computed route is not.
- The walk is linear and covers 99.93% of the body. Absence is therefore strong evidence for this block.
  It says nothing about another block that might hold the decision.
- ECL1/18 neither supports nor refutes D. Its plaza compares (132, 138) match the plaza text, but the `up`
  id is not known, so its verdict is **inconclusive** (below).

**ECL1 block 18, plaza.** Verdict **inconclusive**. Two literal compares, 132 and 138, have the plaza text as
their first following string. That fits D as a possible `up` dispatch, but it is linear adjacency, 59 to 62
instructions long, with no id for `up` to compare against.

---

## Limits

- **Linear walks only.** A "first string after" is a count in walk order, not a path. Distances of 57 and 62
  instructions are not evidence of a dispatch.
- **28 of 29 retail blocks stop early** under spec-menus (`docs/por-ecl-opcode-ledger.md`). ECL2/20 is the
  best-covered block here (0.9993). ECL1/18 stops at 0.9903. Other blocks are not run.
- **Framing.** `spec-menus` is census-supported, not proven (`docs/por-ecl-decoder.md`).
- **Entry-slot base `0x98FE`** is conditional (`docs/por-ecl-entry-origin-probe.md`). Slot ranges depend on it.
- **Strings are candidate text.** The 6-bit codec output is not accepted text, and `equal` is a prefix match
  against the observed text as recorded in the live note.
- **Operand classes** are the decoder's labels (GoldBox-derived). A memory reference is not resolved to a
  value.

## Hypothesis labels

| Label | Meaning here |
|---|---|
| D (event-id dispatch by literal compare) | HYPOTHESIS, tested in literal form: **contradicted** on ECL2/20 |
| D-var (constant reached through a variable or table) | HYPOTHESIS, **not tested** by this check |
| Plaza-compare reading (132 or 138 is the `up` step) | HYPOTHESIS, **not established**: `up`'s id is unknown |
| Spec-menus framing for the strings | HYPOTHESIS (census-supported) |

## Not claimed

- No event-id mapping, no GEO-plane-2-to-ECL rule, no opcode semantics.
- No claim that any comparison selects or guards any string or menu.
- No runtime reachability, no accepted or playable text, no FRUA event mapping, no module.
- `playable: false` throughout.

## Not established

- That the plane-2 value is the variable any comparison reads.
- That the observed text strings are exact (they are live-note prefixes).
- That the first string after a compare is the string it selects.
- That any constant reaches a compare through a route other than a literal operand.

## Next steps

1. Trace the code that reads the GEO plane-2 byte and passes it to the VM, to see whether the id reaches the
   script as a variable. That decides D-var, which this check cannot test.
2. Find the `up` key's id (a runtime capture of the variable at the first step of ECL1/18). That decides
   whether 132 or 138 is the plaza's compare.
3. Run the same command on the other GEO-linked blocks, to see whether the literal result is block-specific.

Related: [`por-ecl-entry-table.md`](por-ecl-entry-table.md) (T2.13),
[`por-ecl-menu-dispatch.md`](por-ecl-menu-dispatch.md) (T5.1),
[`por-ecl-menu-walk-1-18.md`](por-ecl-menu-walk-1-18.md),
[`por-ecl-decoder.md`](por-ecl-decoder.md),
[`por-ecl-opcode-ledger.md`](por-ecl-opcode-ledger.md).
