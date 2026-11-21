# Pool of Radiance ECL entry table probe (T2.13)

Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`. No event
mapping is made and no module is written. Date: 2026-11-20.

Tool: `tools/por_ecl_entry_table.py`. Tests: `tests/test_por_ecl_entry_table.py` (41 synthetic pass,
1 real-install check skipped without `OPENUA_POR_INSTALL`; 42 pass with it set). Output
(git-ignored): `data/work/por-ecl-entry-table/ecl2-20/por_ecl_entry_table.{json,md}`.

Command (install path is a placeholder):

```sh
python tools/por_ecl_entry_table.py --install "PATH/TO/POOLRAD" --ecl 2 --block 20 \
    -o data/work/por-ecl-entry-table/ecl2-20
```

Question. Live evidence (run `ev-oos-ceiling`) showed GEO cells with plane-2 value 130, in different
GEO blocks, all producing the same event screen: a goblin picture and the text
`A HEALTHY-LOOKING GOBLIN IS INSTRUCTING`. That string is in ECL2.DAX block 20, the body loaded with
the save. Hypothesis under test: **the GEO plane-2 value is an event id looked up in the loaded ECL
body's entry table.** The run also showed a dark top row (colour 8) after walking into cells on plane-2
129, 137 and 141, and a white one on 128.

---

## What the notes establish (and what they do not)

| Claim | Level | Basis |
|---|---|---|
| The ECL header is a 2-byte magic `0x1388` and five 4-byte far pointers (segment `0x0101`, vaddr); the body starts at byte 22 | validated on 29 of 29 retail blocks | `docs/por-ecl-decoder.md` (evidence table) |
| The VM takes its entry vaddr from one of the five header slots (`push [0x49E3..0x49EB]` before `call 0x3EB7`) | static bytes | `docs/por-ecl-entry-origin-probe.md`, section 5 |
| Slot-to-offset base `0x98FE` | CONDITIONAL, not promoted | `docs/por-ecl-entry-origin-probe.md`, `docs/por-ecl-decoder.md` section 6 |
| Any rule that maps an event id (128..141) to a header slot or a body offset | **not established** | none of the notes |
| Whether the game reads any other table for event ids | **not established** | none of the notes |

The header holds **five** entries. The question needs fourteen distinct ids (128..141). So the
header table cannot be the whole id-to-script lookup, unless the id is first reduced to one of five
values. The notes give no such reduction. Every id-to-offset rule below is therefore a labelled
hypothesis.

---

## Candidates (all HYPOTHESIS)

The tool tests four candidate rules. It also reports one prelude check (H5) that uses bytes only.

| Id | Rule | Label | Why it is in the list |
|---|---|---|---|
| H1 | header slot `id - 128`; offset = `(vaddr - 0x98FE) mod 65536` | HYPOTHESIS | The most natural reading of a 5-slot table. `128` is an assumption. |
| H2 | header slot `id` directly | HYPOTHESIS (falsifier) | Only ids 0..4 can match. |
| H3 | raw block offset `= id` | HYPOTHESIS (weakest) | The id read as a byte offset. No note supports it. |
| H4 | vaddr `= id`, offset `= (id - 0x98FE) mod 65536` | HYPOTHESIS (falsifier) | A small id under `0x98FE` wraps past the block, so every id should be out-of-block. |
| H5 | prelude byte (positions 0..21) equal to the id | HYPOTHESIS, report only | Derived from the 22-byte prelude the decoder skips. |

Block 20 prelude (22 bytes): `88 13 | 01 01 14 99 | 01 01 75 99 | 01 01 0E 9A | 01 01 49 9A | 01 01 5E 9A`.
Header vaddrs `0x9914, 0x9975, 0x9A0E, 0x9A49, 0x9A5E`. Under `0x98FE` these are offsets
`0x0016 (22), 0x0077 (119), 0x0110 (272), 0x014B (331), 0x0160 (352)`.

H5 result: the only id in 128..141 that equals a prelude byte is `136` (`0x88`), the magic's low
byte at position 0. That byte is the same in every ECL block, so it cannot be a per-event key.

---

## Walks

Each candidate offset starts a **linear** `spec-menus` walk, with the decoder's own opcode table and
framing. The walk is not control flow. "Reaches" means the target string appears in the linear walk
from that offset. The window is the first 12 instructions.

The linear walk from the header end has 762 instructions and stops with a truncated operand at offset
`0x1DFA` (7674), as the decoder notes record. The target is a `PRINTCLEAR` (`0x12`) whose `0x80`
operand decodes to the target text (candidate, 6-bit codec, not accepted text). It sits at block
offset `0x058A` (1418), at linear instruction index 186.

### Target within the first 12 instructions

| Id | Group | H1 (slot) | H3 (raw) | H4 (vaddr) |
|---|---|---|---|---|
| 128 | control | `0x0016`, index 186, **no** | `0x0080`, index 161, **no** | out-of-block |
| 129 | dark | `0x0077`, index 163, **no** | `0x0081`, index 163, **no** | out-of-block |
| 130 | control | `0x0110`, index 145, **no** | `0x0082`, index 162, **no** | out-of-block |
| 131 | other | `0x014B`, index 130, **no** | `0x0083`, index 161, **no** | out-of-block |
| 132 | other | `0x0160`, index 125, **no** | `0x0084`, index 160, **no** | out-of-block |
| 137 | dark | no entry | `0x0089`, index 159, **no** | out-of-block |
| 141 | dark | no entry | `0x008D`, no hit, **no** | out-of-block |

H2 gives `no-entry` for every id in 128..141 (its only matches would be ids 0..4). The full table,
including the H1 and H3 windows for every id, is in the generated `.md`. **No candidate reaches the goblin string within 12
instructions for any of the fourteen ids.**

### Entry 130 (the test the question asks for)

Under H1, id 130 is slot 2, offset `0x0110`, linear start: yes. Its first 12 instructions are
`COMPARE, IF_EQ, GOTO, COMPARE, IF_GE, GOTO, COMPARE, IF_EQ, GOTO, SAVE, SAVE, EXIT`. The target is
**not** among them. In the linear walk from `0x0110` the target appears at index 145, which is
133 instructions past the window. That count follows the linear walk only; it is not a path.

Under H3, id 130 is offset `0x0082`, which is **not** a linear start. Its window begins with `EXIT`,
then `GOTO`, then `PRINTCLEAR` at `0x0086`, and the target appears at index 162.

---

## Dark versus control: opcodes seen (H1 windows)

Under H1, only id 129 of the dark group has a walk. Ids 137 and 141 have no slot under H1, so H1
cannot say anything about them.

| Group | Ids walked under H1 | Opcodes in the 12-instruction windows |
|---|---|---|
| dark | 129 | `0x01 GOTO, 0x03 COMPARE, 0x09 SAVE, 0x0E PICTURE, 0x12 PRINTCLEAR, 0x16 IF_EQ, 0x2F AND` |
| control | 128, 130 | `0x00 EXIT, 0x01 GOTO, 0x03 COMPARE, 0x09 SAVE, 0x16 IF_EQ, 0x1B IF_GE, 0x2D CALL` |

- Dark-only opcodes (H1): `0x0E PICTURE`, `0x12 PRINTCLEAR`, `0x2F AND`.
- Control-only opcodes (H1): `0x00 EXIT`, `0x1B IF_GE`, `0x2D CALL`.

Details of the three dark-only opcodes:

- `PICTURE` at `0x007D` with operand `0x00:255`. The picture number is 255 under this reading.
- `PRINTCLEAR` at `0x0086` with a `0x80` operand of length 0. It clears the text area and writes
  nothing (status `empty`).
- `AND` at `0x2F`. It writes a variable; its target is not decoded here.

Flag classes, by mnemonic only (plausibility, not evidence that the opcode changes the view):

- `display`: `PICTURE`, `PRINT`, `PRINTCLEAR`, `PRINT_RETURN`, `SPRITE_OFF`, `CLEAR_BOX`,
  `LOAD_FILES`, `LOAD_PIECES`.
- `store`: `ADD, SUBTRACT, MULTIPLY, DIVIDE, RANDOM, SAVE, GETTABLE, AND, OR, SAVE_TABLE`. A store
  could feed a colour variable, but the target is not decoded.
- `no-semantics`: `UNKNOWN_1F` (`0x1F`).
- `block-switch`: `NEWECL` (`0x20`).

Flagged opcodes in the dark-group windows, H1: `SAVE` (six times, id 129), `PICTURE` and
`PRINTCLEAR` (display), and `AND` (store). Id 129's window has `PICTURE` 255 and an empty
`PRINTCLEAR` close together. That is consistent with a view clear and redraw, but it is not
evidence of a colour. Under H3 the dark-group windows differ (137 adds `ADD`, `0x04`), but H3 is a
weak rule, and its windows are less reliable (141 is not a linear start, and 129 is not one either).

**Opcode that could set the ceiling colour:** none is shown. `PICTURE` and the empty `PRINTCLEAR`
are the strongest display candidates in the 129 window, and `SAVE` and `AND` are the strongest store
candidates. Each is a plausibility by mnemonic. Nothing here identifies the colour operation.

---

## Verdict on "plane-2 = event id into the loaded ECL body's entry table"

**INCONCLUSIVE.** The specific rule tested, H1 (header slot `id - 128`), is **contradicted** at the
stated test: entry 130 does not reach `A HEALTHY-LOOKING GOBLIN IS INSTRUCTING` within its first 12
instructions. But the general hypothesis is not decided:

- the header has five slots, and fourteen ids are in play; no note reduces one to the other;
- ids 137 and 141 have no header slot at all, so H1 cannot explain their dark top row;
- H2 and H4 fail by construction; H3 has no support.

What would decide it: a runtime capture (not this slice) of which ECL offset the VM enters for a GEO
cell with plane-2 130, and whether the goblin text is on that path; or a static trace of the code that
reads the GEO plane-2 byte and passes it to the VM, which is not located in the notes.

---

## Limits

- Linear walks only. No control flow, no branch resolution. A "target index" is a count along the
  linear walk, not a count along any game path.
- The 12-instruction window is a choice. The full walk and every window are in the JSON.
- The `spec-menus` framing is census-supported, not proven (`docs/por-ecl-decoder.md`).
- The vbase `0x98FE` is conditional (`docs/por-ecl-entry-origin-probe.md`). H1 and H4 depend on it.
- Mnemonics and operand meanings are the decoder's GoldBox-derived labels. The candidate text is
  6-bit-codec output, not accepted text.
- Only block 20 of ECL2 was run. The result says nothing about other blocks.
- The live capture's 130 cells came from several GEO blocks. Their map to ECL2/20 is not shown here.

## Not claimed

- No id-to-offset mapping. H1 to H5 are hypotheses; none is established.
- No opcode semantics, and no colour or view effect of any opcode.
- No runtime reachability, no FRUA event mapping, no module, no accepted or playable text.
- `playable: false` throughout.

## Next steps

1. Trace the code that reads the GEO plane-2 byte to the VM, and find whether any table is consulted
   between them. That decides the id-to-offset question, not this probe.
2. Re-run the same command on any other ECL block that holds a goblin text, to test whether the
   window result is block-specific.
3. If a runtime capture is made, record the ECL offset the VM enters, and compare it with H1 through
   H4 in one run.

Related: [`por-ecl-decoder.md`](por-ecl-decoder.md),
[`por-ecl-entry-origin-probe.md`](por-ecl-entry-origin-probe.md),
[`por-ecl-menu-walk-1-18.md`](por-ecl-menu-walk-1-18.md),
[`por-ceiling-outcomes.md`](por-ceiling-outcomes.md),
[`por-plane2-census.md`](por-plane2-census.md).
