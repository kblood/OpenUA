# Pool of Radiance: translation-wheel prompt, static trace
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`. Retail bytes only. No runtime evidence.**
The wheel's symbol identities, path values, and expected answers are **not** derived here.

Tool: [`tools/por_wheel_prompt_probe.py`](../tools/por_wheel_prompt_probe.py). Tests:
[`tests/test_por_wheel_prompt_probe.py`](../tests/test_por_wheel_prompt_probe.py). Output (git-ignored):
`data/work/por-wheel-prompt-probe/`. This is PoR-owned evidence only. It does not use the GoldBox
data, and it does not overlap the official GOG `codewheel.exe` analysis in `data/work/por-codewheel-probe/`.

## Inputs and pins

| File | Size | SHA-256 | mtime (unchanged) |
| --- | ---: | --- | --- |
| `GAME.OVR` | 206,105 | `872964a3…7928614` | 2021-03-21 |
| `START.EXE` | 65,231 | `d825df2b…0a6b07bd` | 2021-03-21 |

Both match their pins before and after the probe runs. The probe reads them from
`G:\Games\Pool of Radiance\POOLRAD` and never writes there. No game, DOSBox-X, GameLink, or
codewheel.exe process was started, sent input to, or restarted.

## What the bytes establish

1. **The prompt text is a run of Pascal (length-prefixed) strings in GAME.OVR**, from `0x09AD`
   to `0x0AA8`. Each length byte is 1..0x7F and the text is printable. The run ends exactly at
   `0x0AA9`, where `55 89 E5` (push bp; mov bp,sp) begins a routine.

   | Offset | Len | Text |
   | ---: | ---: | --- |
   | 0x09AD | 37 | USE THE TRANSLATION WHEEL TO DECIPHER |
   | 0x09D3 | 14 | THE CODE WORD. |
   | 0x09E2 | 35 | MATCH THE ESPRUAR RUNE (OUTER RING) |
   | 0x0A06 | 33 | WITH THE DETHEK RUNE (INNER RING) |
   | 0x0A28 | 38 | AND READ THE CODE WORD UNDER THE PATH: |
   | 0x0A4F | 5 | (five spaces) |
   | 0x0A55 | 36 | READ FROM THE INSIDE TO THE OUTSIDE. |
   | 0x0A7A | 21 | INPUT THE CODE WORD:  |
   | 0x0A90 | 24 | Sorry, that's incorrect. |

2. **The rune names are literal text, and there are only two of them.** The `RUNE` word occurs
   twice in the two binaries in total, both in GAME.OVR inside the prompt run. The outer ring
   is `ESPRUAR` (at `0x09F5`) and the inner ring is `DETHEK` (at `0x0A17`). START.EXE contains no
   `RUNE` text. So this build's prompt text fixes the pair by name; no rune-name table is present.

3. **The screen agrees with the bytes on the inner rune.** The earlier brief said the inner rune
   reads `DENEIR`. Neither the GAME.OVR bytes nor the live frame
   (`data/work/por-gamelink-client-live-check/por-frame-pid34644.png`) reads `DENEIR`; both read
   `DETHEK`. The brief's wording is not used.

4. **Routine structure at `0x0AA9`** (linear listing, with a bounded static control-flow follow-up):
   - The routine is inside the GAME.OVR group whose START.EXE descriptor is at `0x039E`:
     file offset `0x09AC`, `codesz=0x035E`, `fixupsz=0x003C`. Code ends at `0x0D0A`.
     The prompt routine ends at its `retf` at `0x0D04` (`0x0D05` exclusive), before the group's
     fixup table. The probe bounds its sweep at the group's code end.
   - The bytes contain apparent loop machinery around a byte counter at `[bp-43]`: initialization
     at `0x0AB0`, increment at `0x0AB6`, compare with 3 at `0x0CF3`, and a back edge at
     `0x0CF9 -> 0x0AB6`. However, a bounded static CFG from the entry does not reach the increment,
     compare, or back edge. After the call at `0x0CD3`, `0x0CD8`–`0x0CD9` are NOPs and the
     unconditional jump at `0x0CDA` goes to the epilogue. The static path therefore reaches one
     index draw and one subsequent comparison before returning; this is not proof of runtime
     execution. The earlier "five steps" wording is wrong and is not used.
   - The entry path starts with `B8 0D 00 / 50 / 9A` (`mov ax,0x0d; push ax; call far 0AF8:11C0`)
     at `0x0AB9`. The byte returned in AL is stored to `[bp-42]` at `0x0AC2`. Its meaning is not
     established (see below).
   - The reachable body reads `[bp-42]`, multiplies it by `0x15` (`MOV DX,0x15; MUL`), and uses the
     product as a DI-relative record offset, with no base added in this routine. Stride-0x15 sites:
     `0x0B53, 0x0B7D, 0x0BC4, 0x0BE2, 0x0C01, 0x0C55, 0x0CC6`. Fields `[di+9]`, `[di+10]`, and
     `[di+11]` are loaded. Field `[di+12]` is compared with `0xFF` at `0x0BE9` and loaded at
     `0x0C08` (`8A 85 0C 00`); it is not written there. The bounded stride-idiom census found no
     writer to fields 9–12, but does not prove no writer exists through another addressing pattern.
   - At `0x0CD3` the routine passes the input buffer and `record+2` to a far-call target whose
     START.EXE `0xB886` bytes have a Pascal-string-compare shape. The captured dump maps that target
     uniquely to those START bytes. This is a candidate input-to-record comparison, not proof that
     it ran or that the record string is the expected answer; see
     [`por-wheel-dataflow-probe.md`](por-wheel-dataflow-probe.md).
   - The bounded routine has 30 far calls, all with literal `seg:off` operands (listed in the
     report). The 30 segment words match the group's 30 fixup words at `0x0D0A` in call order.
     The following procedure (group file offset `0x0D46`) is excluded. The captured dump maps some
     targets to memory-present START bytes, but this does not establish execution or resolve every
     target; see [`por-overlay-group-map.md`](por-overlay-group-map.md).

5. **The routine's string-source pointers do not land on the prompt text.** The pattern
   `MOV DI,K ; PUSH CS ; PUSH DI` appears 10 times, with K in `{0x00, 0x01, 0x27, 0x36, 0x5A, 0x7C,
   0xA3, 0xA9, 0xCE, 0xE4}`. The bytes at GAME.OVR file offset K are the VROOMM overlay header
   (`FBOV`, `WARNING: Insufficient Memory…`) or unrelated code. So K is not a file offset into
   the prompt run, and the segment base for these pointers is not established.

6. **No immediate-form reference to any prompt string exists.** The probe searched both binaries for
   `MOV r16,imm16`, `MOV DI,imm16`, and `PUSH imm16` encodings equal to each prompt-string offset.
   Zero hits in either file. The prompt run is therefore not referenced by any such immediate. The
   mechanism that loads the prompt text (table index, computed address, or another routine) is
   unidentified.

## What is NOT established (and why)

- **Record contents and symbol identities.** A static path indexes a stride-`0x15` record and
  passes `record+2` with the input buffer to a string-compare-shaped target. The record table's DS
  base and contents are not established, and the index source at `0x0AB9` is not runtime-traced.
- **Whether the `0x0D` call is random.** The callee `0AF8:11C0` is a VROOMM-selected far target.
  Its body is not parsed, and the argument 13 is only a literal. "Random, seeded, or table-driven" is
  open.
- **The expected answer and message selection.** A candidate string comparison at `0x0CD3` is
  identified statically, but its runtime operands, result use, record contents, and relationship to
  the `Sorry, that's incorrect.` message are not established. No expected answer is derived or
  guessed.
- **Far-call targets.** The far calls `0AF8:xxxx`, `0709:xxxx`, `03F1:xxxx`, `0899:xxxx`, and
  `002B:xxxx` are VROOMM loader-fixed selectors. `por-farcall-resolution.md` shows that the
  handler's far calls land on `CD 3F` stubs under a model that does not explain most calls. This
  probe does not parse the overlay manager's tables, so none of them has a resolved meaning.
- **Runtime ownership.** No CS, DS, or overlay segment is observed. The file offsets above are
  static bytes only.

## Blocker

The bytes give the prompt text, one static path through an apparent loop, a stride-`0x15` record
index, and a candidate comparison of the input buffer against a string at `record+2`. They do not
give the record contents, expected answer, or runtime use of that comparison. The call at `0x0AB9`
has a memory-present START target mapping, but its return value is not traced at runtime; the DS
base and record data are also unknown. The prompt-string references remain unresolved (no immediate
form; `CS:K` pointers miss the run). A register and memory capture at `0x0CD3`, plus a write
breakpoint on the record range, would settle the comparison operands and table initialization.

So the wheel cannot be answered from static PoR bytes alone. The user's runtime-capture goal stays
blocked at the wheel unless a human answers it, or a verified answer source is provided. Guessed
answers are not used.

## Reproduce

```sh
python tools/por_wheel_prompt_probe.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-wheel-prompt-probe
OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python -m pytest tests/test_por_wheel_prompt_probe.py
```

The probe exits 0 when its six structural checks hold and 1 when one fails. It exits 2 on a pin
mismatch or an output path inside the install. Default tests use synthetic bytes only.

## Next evidence (in order)

1. Parse the VROOMM overlay table (`fixupsz` table and stub groups, as in `por-farcall-resolution.md`) to
   name the `0AF8:11C0` and `0AF8:0B0B` targets. This is static, and it is the cheapest way to tell a
   random source from a table lookup.
2. Locate the reference path for `0x09AD` (the first prompt string) with a read-only memory dump at the
   prompt, using the PID-guarded GameLink client already in use. This needs no input sent.
3. The static candidate comparison at `0x0CD3` is located, but reachability at runtime, operand
   contents, and result use are not known. Capture those values and then search for the code that
   selects the `Sorry, that's incorrect.` message.
