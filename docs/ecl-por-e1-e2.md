# PoR ECL: E1 (framing against observed text) and E2 (scratch host run)

Status: **scratch analysis, `playable: false`, `runtime_verified: false`.** Goal G-ECL,
plan P workstream P6. Nothing is merged, committed or wired into the engine. No DOS
game was run (the copy-protection codeword is never guessed or automated). The install
was read only. Upstream `ecl.c`/`ecl.h` were copied from `upstream/main` (rev
`d6fd1a0f412c`, `ecl.c` sha256 `3b589188…8e15b`, `ecl.h` sha256 `cb94e5d4…651d`), not
checked out.

Labels: **OBSERVED** (read from an observed run's output, file named), **MEAS** (measured
by a tool here), **ASSUME** (a reading taken without proof), **HYPOTHESIS**.

The outputs hold game text and live under `data/work/ecl-por/` (git-ignored). This note
holds counts and hashes only.

## Files

| File | Role |
|---|---|
| `tests/ecl_por_host.c` | C host: drives upstream `ecl.c` one instruction at a time against a mock host that records every host op and answers `ECL_HOST_UNHANDLED`. |
| `tools/ecl_por_host_run.py` | E2 driver: reads the 29 blocks, fetches upstream, builds, runs, writes JSON + markdown. |
| `tools/ecl_por_e1.py` | E1 analysis: observed strings vs walk, weak opcodes, unreached spans, ON_GOTO fall-through, static host-op sites. |
| `tests/test_ecl_por_host.py` | 15 tests: dialect table, synthetic blocks, one real-install test. |
| `tests/test_ecl_por_e1.py` | 11 tests: layout, walk replica, shape, observed loader, real-install checks. |
| `data/work/ecl-por/ecl-por-host.{json,md}` | E2 output (JSON holds decoded PoR text). |
| `data/work/ecl-por/e1/ecl-por-e1.{json,md}` | E1 output. |

Result: **26 tests pass** (`OPENUA_POR_INSTALL` set; the real-install tests resolve the
`POOLRAD` folder under the given path). Nothing was skipped.

Compiler: no `gcc`, `cc` or `clang` on PATH. The build uses the LLVM `clang` 17.0.3
that ships with Visual Studio 2022 (`VC/Tools/Llvm/bin/clang.exe`), found by
`tools/ecl_por_host_run.py` (`OPENUA_CC` or PATH first, then that path).

## E1 — the framing against observed text

Question: does the PoR walk (fitted table: upstream gen1 with ECL_CLOCK 0x34 at one
operand, vbase 0x98FE) place the observed on-screen strings at operands that decode to
the same text?

### Observed input

The observed strings come from `data/work/por-text/gate-*/text-gate.json` (28 gate
files, observed DOS PoR runs with RAM dumps before and after each event, exact match).
They reduce to **30 distinct (block, operand offset, text) observations, 30 distinct
texts, in 3 ECL blocks** (ECL1#18, ECL2#15, ECL2#20). 829 event cells match exactly, but
they resolve to those same 3 blocks. **OBSERVED.**

### 1a. Match rates

| Table | Observations | Reached by walk | Owner PRINT/PRINTCLEAR | Decode equals observed |
|---|---:|---:|---:|---:|
| fitted (this note's framing) | 30 | 30 (100%) | 24 (80%) | 30 (100%) |
| spec-menus (the gate's own table) | 30 | 30 (100%) | 24 (80%) | 30 (100%) |
| upstream gen1, vbase 0x98FE | 30 | 30 (100%) | 24 (80%) | 30 (100%) |

Owners under the fitted table: PRINTCLEAR 23, PRINT 1, VERTICAL_MENU 4, HORIZONTAL_MENU 2.
The six menu owners are menu entries, which the screen shows as text too. **MEAS.**

Decoded text equals observed in every case, under all three tables. Decode depends only on
the operand's position and length, and the three tables place these operands identically,
so **the observed text cannot tell the three framings apart.** This is the most important
limit of E1: no observed string sits where the 0x34 change or the spec-menus difference
applies. **MEAS (and a limit).**

### 1b. Walk-decoded PRINT/PRINTCLEAR sites (fitted table)

| Quantity | Value |
|---|---:|
| text sites (PRINT 219, PRINTCLEAR 1285) | 1504 |
| candidate decodes (the por_ecl 6-bit zero-skip codec) | 1479 |
| printable decodes (0x20 to 0x7E) | 1479 (98.3%) |
| sites with an observed string at the same operand | 24 |

The 98.3% printable rate is a plausibility check on the codec and the framing, not
proof. **MEAS.** The codec is a hypothesis (the gate says so).

### 1c. Owner of each observed operand: what observation supports

- An inline 0x80 text operand on PRINTCLEAR (0x12) or PRINT (0x11) is shown on screen:
  **OBSERVED** (24 observations; 5 of the 30 also appear as a requested text operand in
  the E2 mock run, with the same owner).
- An inline text operand on VERTICAL_MENU (0x15) or HORIZONTAL_MENU (0x2B) is shown on
  screen as menu entries: **OBSERVED** (6 observations).
- The meaning of those opcodes beyond "takes text shown on screen" (ECL_CLOCK, CALL,
  DELAY, LOAD_FILES and so on) is **ASSUME**: the names are the Greybox/CoK mnemonics
  in `tools/por_ecl.py`.

### 2. Weak opcodes

Observed text on or near any weak site: **none.**

| Opcode (CoK name) | Sites (fitted) | Observed text on the instruction | Observed text in next 4 instructions |
|---|---:|---:|---:|
| 0x34 ECL_CLOCK | 1 (ECL7#17 offset 0x439) | 0 | 0 |
| 0x9D | 0 instruction starts | — | — |
| 0x0F INPUT_NUMBER | 2 | 0 | 0 (walked text within window: 1) |
| 0x1E CHECKPARTY | 4 | 0 | 0 |
| 0x38 PROGRAM | 4 | 0 | 0 (walked text within window: 2) |
| 0x3B SPELL | 1 | 0 | 0 (walked text within window: 1) |

**0x9D** — resolved as a byte, not an opcode. Under the fitted table byte 0x9D occurs 383
times in the 29 blocks: 332 as an operand byte, 51 unreached, **0 as an instruction
start.** ECL7#17 offset 0x43F is the high byte of the GOSUB (0x02, at 0x43C) target word
0x9DA7, and the target offset 0x04A9 is a walked instruction start. This is the framing
doc's account (`docs/por-ecl-framing-fit.md`). **MEAS.** It supports the 1-operand
reading of 0x34 at that site only as consistency, not as proof of ECL_CLOCK's count.

The 0x34 count is a single-site choice, as the framing doc already says. Nothing
observed tests it.

### 3. Unreached bytes (fitted walk)

190 spans, 11,685 bytes of 175,627 (6.7%), **MEAS**. Classified by shape of a linear
decode from the span start under the fitted table:

| Shape | Spans | Bytes |
|---|---:|---:|
| linear to a terminal opcode (EXIT, GOTO, RETURN, NEWECL) | 101 | 4,492 |
| linear, no terminal | 30 | 4,207 |
| linear, partial (≥ 50% decoded) | 30 | 1,314 |
| linear, short (< 50%) | 29 | 1,672 |

A uniform-random baseline with the same span lengths gives 0.3% "linear to a terminal",
96.3% "short". So **the unreached spans are code-shaped, not random** (MEAS). Of the 101
terminal-ending spans, **all** start directly after an unconditional transfer:
NEWECL 39, ON_GOTO 36, EXIT 11, GOTO 11, RETURN 4.

- The core has only GOTO, GOSUB, IF guards and ON_GOTO/ON_GOSUB as control transfer
  (upstream `ecl.c`). The fitted walk already follows all 1,880 ON_GOTO/ON_GOSUB target
  operands, and every one is a walked instruction start (0 outside the block). So the
  ON_GOTO map (`docs/ecl-ongoto-map.md`) adds no reachable bytes. **MEAS.**
- No walked jump reaches these spans. The remaining candidates are dead code, or
  code entered through a path this model does not have. **HYPOTHESIS.**
- 16-bit words that happen to name an address inside a span (438 observed, 1,078 expected
  by chance) are not evidence and are not used. **MEAS.**

### 4. ON_GOTO fall-through: a reach extension that is NOT adopted

Upstream's core treats an out-of-range ON_GOTO selector as "takes none" and falls
through (`ecl.c`, the ON_GOTO case). The fit walk does not add that path. Adding it:

- walk replica with the fall-through off equals `FIT.walk` on 29 of 29 blocks (MEAS);
- with it on: walked bytes 163,942 → 172,305 (+8,363), halts 0, overlapping bytes 0;
- but **6 newly walked GOTO/GOSUB operands point nowhere valid**. Each has a value below
  vbase, which the core reads as a block offset. Four land inside the block on a byte that
  is not an instruction start (ECL2#9, ECL2#15, ECL5#7, ECL8#16). Two land outside the code
  (ECL4#21, ECL6#28). These are most likely misdecoded bytes, so the fall-through is
  **not supported by PoR's own consistency**.

Status: **OPEN.** Whether PoR's ON_GOTO falls through on an out-of-range selector is not
observed. The fitted table keeps the walk without the fall-through.

Also noted: the static walk treats any jump value as `(v - vbase) & 0xFFFF`, while the
core uses `v` directly when `v < vbase`. The two agree on every reached jump in the
current walk, but they differ for the 6 cases above (**MEAS**).

## E2 — the scratch host run

### Setup

- **Dialect `por`** (`tests/ecl_por_host.c`): upstream's gen1 frame table, copied from
  `ecl_dialect_get(ECL_GEN1)`, with **one** change, ECL_CLOCK (0x34) at 1 operand;
  vbase 0x98FE; header 22; magic 0x1388; `div_rem` 0x7F3F (the CoK value, **ASSUME**).
  The dump equals `POR_FITTED_TABLE` for all 0x42 opcodes (test).
- **Mock host:** every instruction the core does not run goes to the host; the host
  records it (opcode, operand summary with text) and returns `ECL_HOST_UNHANDLED`, so the
  script continues. Nothing is implemented. Menus, combat and pictures do not wait.
- **Runs:** each of the 29 blocks from each of its 5 header entries, a fresh VM, budget
  200,000 instructions. The VM advances one instruction at a time (`ecl_run(vm, 1)`),
  which gives every executed opcode and every GOTO/GOSUB target without touching the core.

### Result (MEAS, `data/work/ecl-por/ecl-por-host.md`)

| Quantity | Value |
|---|---:|
| blocks / runs (block × entry) | 29 / 145 |
| instructions executed | 4,605 |
| host requests | 604 |
| statuses | EXITED 143, CHAIN 2 (NEWECL) |
| **faults** | **0** |
| **budget hits** | **0** |
| ENTER_FAIL / NOLOAD | 0 / 0 |
| GOTO/GOSUB targets outside the block | 0 |

**Read this with care.** Each run takes one path with empty script memory: 4,605
instructions over 145 runs. The all-paths walk covers 163,942 bytes of the same blocks
(instructions and bytes are not comparable units; the point is that a run is one path).
Zero faults and zero budget hits describe these paths, not every path.

### Host-op inventory

Two columns, because they answer different questions.

**Dynamic (requests on the 145 executed paths):** 604 requests.

| Opcode | Name (CoK label) | Requests | Blocks (of 29) | Operand forms |
|---|---|---:|---:|---:|
| 0x2D | CALL | 150 | 22 | 5 |
| 0x12 | PRINTCLEAR | 101 | 24 | 65 |
| 0x3A | DELAY | 86 | 6 | 1 |
| 0x31 | SPRITE_OFF | 35 | 23 | 1 |
| 0x2B | HORIZONTAL_MENU | 34 | 14 | 19 |
| 0x0E | PICTURE | 27 | 15 | 4 |
| 0x21 | LOAD_FILES | 27 | 27 | 25 |
| 0x37 | LOAD_PIECES | 21 | 21 | 16 |
| 0x09 | SAVE (text operand) | 16 | 12 | 16 |
| 0x0C | SETUP_MONSTER | 15 | 13 | 12 |

**Static (every walked site, all paths, fitted table):** 3,986 host-op sites in total
(the core's own opcodes excluded). Top: PRINTCLEAR 1,295 (29 blocks), LOAD_MONSTER 326
(28), PRINT 282 (26), CLEARMONSTERS 247 (28), COMBAT 241 (28), HORIZONTAL_MENU 199 (29),
DELAY 187 (25), SETUP_MONSTER 186 (27), CALL 178 (28), PICTURE 135 (24). The complete table
is in `ecl-por-e1.md`, section 6.

Names are CoK labels from `tools/por_ecl.py`. Their meaning for PoR is **ASSUME**.

The E3 implication: PRINT/PRINTCLEAR, the menus, DELAY and CALL dominate both views, so
text, menus and delay come first in the host handlers. LOAD_MONSTER, CLEARMONSTERS,
COMBAT and SETUP_MONSTER dominate only in the static view. The dynamic view does not
reach them much, because a fresh run with no party state takes the early exits.

## What this does not show

- **Five held-out events:** the exit criterion of E1 asks for five matching scripted events.
  The observed text covers **three** ECL blocks. Criterion **not met** as written.
- The observed text does not discriminate the 0x34 count or spec-menus (see 1a).
- No weak opcode has observed text on or near it (see 2).
- No run exercises the menus, combat or pictures for real: the mock host never waits.
- The ON_GOTO fall-through is open (see 4).
- Framing is confirmed by static consistency and by observed text at 30 operands, not by
  running the DOS game.

## Blockers and next steps

- No blocker for E2. The host runs cleanly, and the real-install test passes.
- To settle the E1 criterion, the gate needs observed text in more ECL blocks. Static
  counts: PRINT in 26 blocks, PRINTCLEAR in 29; observed text covers 3 of them.
- To settle the ON_GOTO fall-through and the 0x34 count, an observed run that takes an
  out-of-range ON selector, or a 0x34 site, is needed. That is a DOS run, which this
  workstream does not do.
- E3 (handlers) should start from the static inventory, text/menus/delay first, as above.
