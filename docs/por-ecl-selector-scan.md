# Pool of Radiance ECL selector scan: what the ON_GOTO selector [0x9800] reads (T2.21, E1)

Status: HYPOTHESIS, static, read-only. `playable: false`, `accepted: false`, `runtime_verified: false`.
Tool: `tools/por_ecl_selector_scan.py` (test: `tests/test_por_ecl_selector_scan.py`; 20 synthetic tests
pass, and the real-install test passes with `OPENUA_POR_INSTALL` set, 21 in all). Output (git-ignored):
`data/work/por-ecl-selector-scan/por_ecl_selector_scan.{json,md}`. Date: 2026-11-20.

Verdict on hypothesis S (the ON_GOTO selector `[0x9800]` scans keys 128..141): **inconclusive** under the
rule fixed in the tool before the run. A post-run reading of the same instructions leans **contradicted in
its stated form**. That reading is labelled below and is not the pre-registered result.

---

## Question

[`por-event-dispatch-synthesis.md`](por-event-dispatch-synthesis.md) (claim C8, experiment E1) and
[`por-ecl-decoder.md`](por-ecl-decoder.md) (section 4) say the ECL2/20 `ON_GOTO` selector is the variable
`[0x9800]`, a "bounded linear search", and that it is not equated with a GEO cell descriptor. Nothing in the
notes says which instruction reads or writes `0x9800`, or what the search compares. Hypothesis S: the
selector scans keys 128..141 (script-side control flow), which would be a route for the live event ids.

## Method

- Walk: the decoder's `spec-menus` framing, linear, for ECL2 block 20 and ECL1 block 18 (`tools/por_ecl.py`).
  No branch edge is followed.
- Every ON_GOTO / ON_GOSUB (table-branch) and GETTABLE (lookup): selector operand (address or literal),
  count, entries (raw word, conditional offset under 0x98FE, instruction-start check), incoming jump edges.
- For each ON_GOTO / ON_GOSUB: the 6 preceding instructions; and whether a compare-class, GETTABLE or AND
  instruction in the 6 (and 12) before it touches `0xC04F` or carries a literal in 128..141 or 0..13.
  Base rates over the whole walk are reported beside these, because literal 0 is common.
- Every instruction with an address-like operand (3-byte codes 0x01, 0x03, 0x81) whose word is `0x9800`.
  Direction is **unverified** for every hit: the decoder does not label operand roles.
- Pre-registered rule (in the tool's docstring, fixed before the first run on the install):
  - `inconclusive` if ECL2/20 has no ON_GOTO / ON_GOSUB selector equal to `0x9800`;
  - `supported` if a read of `0x9800` in a compare-class, GETTABLE or AND instruction also carries a literal
    in 128..141, or a `0x9800` selector has such a literal in its 6 preceding such instructions (co-occurrence);
  - `contradicted` if the selector exists, **no** compare-class, GETTABLE or AND instruction reads `0x9800`,
    and the walk decodes at least 99% of the body;
  - `inconclusive` otherwise.

Command (the install path is a placeholder here; the run used the read-only retail install, and no path is
written to the outputs):

```sh
python tools/por_ecl_selector_scan.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-selector-scan
```

---

## Numbers

| quantity | ECL2 block 20 | ECL1 block 18 |
|---|---:|---:|
| instructions in the spec-menus walk | 762 | 629 |
| walk stop | truncated operand at `0x1DFA` | unknown opcode `0xFF` at `0x1957` |
| decoded fraction of the body | 0.9993 | 0.9903 |
| ON_GOTO / ON_GOSUB | 20 | 20 |
| ... with selector address `0x9800` | **1** (at `0x00CB`, 21 entries) | 0 |
| GETTABLE | 7 | 12 |
| instructions with an address operand `0x9800` (direction unverified) | 6 | 7 |
| ... compare-class, GETTABLE or AND among them | 2 (both COMPARE) | 0 |
| ... with a literal 128..141 in the same instruction | 0 | 0 |
| literal operands equal to `0x9800` | 0 | 0 |
| address operands equal to `0xC04F` | 2 (AND x2, at `0x006D` and `0x0089`) | 5 (COMPARE x3 at `0x002D`, `0x003A`, `0x04F4`; AND x1 at `0x01B9`; SAVE x1 at `0x18B5`) |
| base rate: compare-class/GETTABLE/AND instructions | 193 | 162 |
| ... with a small literal 0..13 | 24 | 29 |
| ... with a key literal 128..141 | 1 | 10 |

Selector words (census of the ON_GOTO / ON_GOSUB instructions, count):

- ECL2/20: `0x9801` x7, `0x9802` x7, `0x6E81` x3, `0x6E7F` x1, `0x980A` x1, `0x9800` x1.
- ECL1/18: `0x6E79` x19, `0xC04D` x1.

Near-window flags over the 20 ON_GOTO / ON_GOSUB of each block (6 preceding instructions):

- ECL2/20: `0xC04F` touched in 0; a key literal 128..141 in 0; a small literal 0..13 in 2 (`0x0BA1`, `0x13F8`).
  The 12-instruction window: `0xC04F` in 0, key in 0, small in 7.
- ECL1/18: `0xC04F` touched in 1 (ON_GOTO `0x01C2` on `[0x6E79]`, its AND at `0x01B9` reads `0xC04F`);
  key in 0; small in 4. The 12-instruction window: `0xC04F` in 1, key in 1, small in 10.

The per-selector rows (walk index, offset, selector, count, entries, flags, incoming edges, and the 6
preceding instructions with operands) are in the generated report, not copied here.

---

## The `0x9800` instructions in ECL2/20

These are the six address-operand hits, with the decoder's labels and the literals in the same instruction.
Direction is unverified in every row.

| offset | mnemonic | operands (decoder labels) | literals in the same instruction |
|---|---|---|---|
| `0x00A4` | SAVE | literal 0, address `0x9800` | 0 |
| `0x00AA` | COMPARE | address `0x9800`, address `0x6E82` | none |
| `0x00B6` | COMPARE | address `0x9800`, literal 20 | 20 |
| `0x00BE` | ADD | literal 1, address `0x9800` (twice) | 1 |
| `0x00CB` | ON_GOTO | selector address `0x9800`, count literal 21 | 21 (the count) |

The ON_GOTO at `0x00CB` has 21 entries. Its six preceding instructions (walk 34 to 39) are:

- `0x00B2` GOTO, target conditional offset `0x00CB` (the ON_GOTO itself);
- `0x00B6` COMPARE `[0x9800]`, literal 20;
- `0x00BC` IF_GT;
- `0x00BD` EXIT;
- `0x00BE` ADD literal 1 to `[0x9800]`;
- `0x00C7` GOTO, target conditional offset `0x00AA`.

None of the six touches `0xC04F`, and none has a literal in 128..141 or 0..13 (the 20 is neither). The
only incoming jump edge to the ON_GOTO in the linear walk is that GOTO at `0x00B2`.

ECL1/18 has no `0x9800` selector. Its seven hits are the runtime-pointer code `0x81` with word `0x9800`, in four
SAVE and three PRINT instructions (`0x06D3`, `0x06E3`, `0x06F1`, `0x0704`, `0x07B1`, `0x0819`, `0x0867`). The
decoder labels `0x81` as a runtime pointer, not dereferenced, so these are reported and not interpreted.

---

## Verdict

**Pre-registered verdict: inconclusive.** The ECL2/20 walk has one `0x9800` selector, so there is something to
test. It has two compare-class reads of `0x9800` (`0x00AA` and `0x00B6`), so the "contradicted" branch
(no such read) does not apply. Neither compare carries a literal in 128..141, and the selector's six preceding
instructions carry none either, so "supported" does not apply. Under the rule, that leaves inconclusive.

**Post-run reading (not part of the rule; the rule was not amended).** The instructions around `0x00A4` to
`0x00CB` read as a counter loop, not as a scan of keys 128..141:

1. `0x00A4` writes literal 0 to `[0x9800]` (role unverified).
2. `0x00AA` compares `[0x9800]` with the word `[0x6E82]`; a match takes the GOTO at `0x00B2` to the ON_GOTO.
3. `0x00B6` compares `[0x9800]` with literal 20; `IF_GT` takes the EXIT at `0x00BD` when the value is above 20.
4. `0x00BE` adds literal 1 to `[0x9800]`; `0x00C7` loops back to `0x00AA`.
5. `0x00CB` ON_GOTO dispatches on `[0x9800]`, which can only be 0 to 20, over 21 entries.

Under the decoder's operand order, the counter starts at 0 and exits above 20, so the values it compares are
0..20, and the ON_GOTO can select only those indices. A key of 128..141 can never be matched by this loop.
That leans **contradicted in the stated form**. Its weak point is the operand order (which slot is the counter,
which is the key, and whether the ADD writes `0x9800`), and the decoder does not label operand roles. The
linear walk also cannot show that `[0x6E82]` never holds 128..141; it shows only that the counter cannot reach
them.

---

## Limits

- Linear walks only. The GOTO and ON_GOTO targets are listed, never executed, and the ON_GOTO entry at
  `0x00CB` is reached in the walk only by the GOTO at `0x00B2`.
- Nothing here proves control flow. The conditional base 0x98FE is used only for the instruction-start check.
- Operand roles (read or write, key or bound or target) are unverified. The post-run reading depends on the
  operand order of COMPARE, ADD and SAVE, which the decoder does not label.
- The ECL2/20 walk stops at a truncated operand at `0x1DFA`, five bytes before the end. The `0x9800` loop lies
  well before that stop.
- The `0x981x` and `0x9800`-area words are other ON_GOTO selectors in the same block (`0x9801`, `0x9802`,
  `0x980A`). Their meaning is not checked here; the census shows they form a family, not a single key.

---

## Not claimed, not established

- No mapping of any key, selector, counter or table to a game event, cell, text or screen.
- No opcode semantics. The mnemonics are the decoder's labels.
- No runtime reachability of the loop, the ON_GOTO entries, or the `0x981x` selectors.
- That `[0x6E82]` is the event variable, or that it holds any particular value at run time.
- That the engine (GAME.OVR or START) does not run the search instead of the script.
- `playable: false` throughout.

Related notes: [`por-event-dispatch-synthesis.md`](por-event-dispatch-synthesis.md) (C8, E1),
[`por-ecl-decoder.md`](por-ecl-decoder.md) (section 4, ON_GOTO paragraph),
[`por-ecl-event-dispatch.md`](por-ecl-event-dispatch.md) (T2.15, hypothesis D),
[`por-ecl-var-refs.md`](por-ecl-var-refs.md) (T2.17, the `0xC04F` references),
[`por-ecl-masked-dispatch.md`](por-ecl-masked-dispatch.md) (T2.18, hypothesis M),
[`por-notes-index.md`](por-notes-index.md).
