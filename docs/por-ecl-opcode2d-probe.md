# Pool of Radiance: the ECL opcode 0x2D handler at GAME.OVR:0x3A15, control and dataflow
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`.**

`tools/por_ecl_opcode2d_probe.py` reads the pinned retail `GAME.OVR` and `START.EXE` read-only and traces the routine at
`0x3A15` from its prologue to its `retf` at `0x3B18`. It records every path, every far call with the words pushed before
it, every DS-direct read and write with its source, and the callee-return conditions under which each path runs.

It establishes **control and dataflow only**. It does not map any far callee, does not assign opcode semantics, and does
not emit FRUA events. No GoldBox, CoK or Greybox label is used to give the routine a meaning.

Companions (read only, not changed): [por-ecl-fixup-probe.md](por-ecl-fixup-probe.md) (the delta formula used here as a
condition), [por-farcall-resolution.md](por-farcall-resolution.md) (the far-call stub model, not adopted here),
[por-geo-descriptor-probe.md](por-geo-descriptor-probe.md) (the Greybox route label `0x2d -> 0x3a15`, cross-check only).

---

## Verdict

| Question | Answer | Basis |
| --- | --- | --- |
| Is the control flow of `0x3A15` closed? | **Yes.** 16 paths, one `retf` (at `0x3B18`), 88 instructions on the linear span, every one on a path, no unmodelled opcode, no backward branch | Path walk over the bytes; `routine.control_dataflow_closed` |
| What does the dispatcher send to `0x3A15`? | Compare value **`0x2D`**: `cmp al,0x2D` at `0x3E1B`, `jnz`, `push cs`, `call near 0x3A15` at `0x3E20` | Bytes; cross-checked by `por_loadpieces_handler.dispatch_cases` (case 45 → `0x3A15`) |
| Are the far callees resolved? | **No.** All 11 segment words are in the overlay's fixup table; the delta is not established, so no target is mapped | `far_call_fixup`; conditional formula only |
| Is the dispatch key the ECL opcode byte? | **Not established.** The key is `[DS:0x6F7F]`; its origin is an `ES:[DI+0x6700]` read in the caller at `0x3EB7` | Bytes; source pointer not traced |
| Is `0x3A15` reached from a PoR root? | **Not established.** Direct callers are listed (one near call, then one more level); the far-call graph is unresolved | Byte-led inventory; no closure from a root |
| What do the stores mean? | Not assigned. They are recorded as the byte or AL they write | — |

---

## Pinned inputs (read-only)

| File | Size | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |

Both matched on the retail run. No DAX file was read: the routine's control and dataflow close on `GAME.OVR` bytes alone.
The probe hashes both files before and after the run; they are unchanged.

---

## The routine, by bytes

The compare immediates in the routine are on the value **`AX = (callee return word − 0x7FFF) mod 2^16`**. The arithmetic
is in the bytes: `mov [bp-2],ax` stores the return word, `sub ax,0x7fff` at `0x3A36`, `mov [bp-4],ax`, `mov ax,[bp-4]`,
then the compares. So each compare immediate `c` tests a return word `c + 0x7FFF`:

| Compare (`AX` after the subtraction) | Return word of the call at `0x3A2B` | Arm |
| --- | --- | --- |
| `cmp ax,0xAC91` (`0x3A3F`) | **`0x2C90`** | branch A: the `0x3D5:0x0034` call |
| `cmp ax,1` (`0x3AA3`) | `0x8000` | `push 1`, `call 0x2B:0x007A` |
| `cmp ax,2` (`0x3AB2`) | `0x8001` | `push 0`, `call 0x2B:0x007A` |
| `cmp ax,0x3A04` (`0x3AC1`) | `0xBA03` | `mov ax,[0x84CC]`, then the `0x08AE:0x00DC` calls |
| `cmp ax,0x401F` (`0x3AE9`) | `0xC01E` | `call 0x2B:0x007F` |
| `cmp ax,0x4019` (`0x3AF5`) | `0xC018` | branch B2, if `[0x49FA]==1`: the `0x3D5:0x002A` call |

### Exact control structure

1. **Prologue** `push bp; mov bp,sp; sub sp,4`, then `mov al,1; push ax; call far 0x2B:0x002A` (`0x3A15`–`0x3A20`). The
   callee's `AX` is not stored; the next push uses its `AH`.
2. **Second call** `push [0x7086]; push [0x7046]` (bytes, with `AH` from the first callee), `call far 0x2B:0x004D`
   (`0x3A23`–`0x3A2D`). `AX` is stored to `[bp-2]`, then `ret − 0x7FFF` to `[bp-4]`.
3. **Branch A** (`ret == 0x2C90`, `0x3A42` `jnz` not taken): `push [0x6AAD]`, `push [0x6AAE]` (`AH = 0xAC`, since `AX` is
   exactly `0xAC91` on this arm), `call far 0x3D5:0x0034`, `mov [0x6AB1],al` (`0x3A51`). Then `cmp [0x4431],0`; if zero,
   exit. If non-zero, and any of `[0x84E0]`, `[0x84E3]`, `[0x84E5]`, `[0x84E6]`, `[0x84E8]` is non-zero, then
   `call far 0x3CA:0x0025`, `call far 0x00BA:0x290B`, and the five flags are cleared to 0 (`0x3A88`–`0x3A9C`). Exit.
4. **Branch B** (not A): the chain above. Each arm calls one far routine; `0x3AC6`–`0x3AE7` loads `AX` from `[0x84CC]`
   and calls `0x08AE:0x00DC` with `push word [0x2628]` (equal to 8) or `push word [0x262A]` (equal to 0x0A).
5. **Branch B2** (`ret == 0xC018` and `[0x49FA] == 1`): `push [0x6AAD]`, `push [0x6AAE]`, `push [0x6AAF]`
   (`AH = 0x40`), `call far 0x3D5:0x002A`, `mov [0x6AB0],al` (`0x3B12`).
6. **Exit** (every path, `0x3B15`): `mov sp,bp; pop bp; retf` (`CB`, no immediate). The `mov sp,bp` makes the routine's
   exit `SP` independent of how each callee cleans its arguments. The routine pops no argument bytes itself.

### Far calls (11 sites; literal `seg:off` as the bytes write it)

| Site | Literal | Paths | Preconditions (conditions before the call) | Words pushed before it |
| ---: | --- | ---: | --- | --- |
| `0x3A1E` | `002B:002A` | 16 | none | `AH` unknown (entry), `AL = 0x01` |
| `0x3A2B` | `002B:004D` | 16 | none | `AH` unknown (return of `0x3A1E`), `AL` = `[0x7086]`, then `[0x7046]` |
| `0x3A4C` | `03D5:0034` | 7 | return of `0x3A2B` = `0x2C90` | `AH = 0xAC`, `AL` = `[0x6AAD]`, then `[0x6AAE]` |
| `0x3A7E` | `03CA:0025` | 5 | as `0x3A4C`, and `[0x4431] != 0`, and one of the five flags `!= 0` | none |
| `0x3A83` | `00BA:290B` | 5 | as `0x3A7E` | none |
| `0x3AAB` | `002B:007A` | 1 | return `!= 0x2C90`, return `= 0x8000` | `AX = 0x0001` |
| `0x3ABA` | `002B:007A` | 1 | return `!= 0x2C90, != 0x8000`, `= 0x8001` | `AX = 0x0000` |
| `0x3AD2` | `08AE:00DC` | 1 | return `= 0xBA03`, `[0x84CC] == 8` | word `[0x2628]` |
| `0x3AE2` | `08AE:00DC` | 1 | return `= 0xBA03`, `[0x84CC] != 8`, `== 0x0A` | word `[0x262A]` |
| `0x3AEE` | `002B:007F` | 1 | return `= 0xC01E` | none |
| `0x3B0D` | `03D5:002A` | 1 | return `= 0xC018`, `[0x49FA] == 1` | `AH = 0x40`, `AL` = `[0x6AAD]`, `[0x6AAE]`, `[0x6AAF]` |

Reads and writes (DS-direct; each store's source is the byte or AL it writes):

| Address | Access | Where | Source |
| --- | --- | --- | --- |
| `0x6AAD`, `0x6AAE`, `0x6AAF` | read | `0x3A44`, `0x3A48`, `0x3B01`–`0x3B09` | pushed as arguments |
| `0x6AB1` | write | `0x3A51` | AL = the byte returned by `0x3D5:0x0034` |
| `0x6AB0` | write | `0x3B12` | AL = the byte returned by `0x3D5:0x002A` (branch B2 only) |
| `0x4431`, `0x84E0`, `0x84E3`, `0x84E5`, `0x84E6`, `0x84E8`, `0x49FA` | read (compare) | `0x3A54`–`0x3AFA` | the branch tests |
| `0x84E0`, `0x84E3`, `0x84E5`, `0x84E6`, `0x84E8` | write `0` | `0x3A88`–`0x3A9C` | the call path clears them |
| `0x84CC`, `0x2628`, `0x262A`, `0x7086`, `0x7046` | read | `0x3AC6`, `0x3ACE`, `0x3ADE`, `0x3A23`, `0x3A27` | the far-call arguments |

Stack slots used: `[bp-2]` and `[bp-4]` only.

---

## Far-call resolution: the fixup formula, as a condition only

Every listed segment word is in the fixup table of the overlay that holds `0x3A15` (the overlay at `GAME.OVR` file
`0x0D46`, `codesz 0x350D`, fixup table `0x4253`, 402 words). None of the 11 **offset** words is listed. The membership is
an exact byte test, by the convention `por_ecl_fixup_probe` verified at `0x0E63E`.

The fixup applier adds `DI` to each listed word, with `DI = word[DS:0x4422] + 0x10` (the probe's delta chain). Under that
formula, a call's loaded segment would be `literal + DI`. **`DI` is not established** (`0x4422` has one store, at
`0xAC7B`, whose ES is not in the bytes), so the probe records the formula and evaluates nothing. In particular, no
target is mapped, no value of `DI` is assumed, and the `0x0824` candidate of the fixup probe is not used.

The literal `2B:002A` here is the same bytes as the handler's `2B:2A` call that
[por-farcall-resolution.md](por-farcall-resolution.md) resolved under the zero-skew stub model. That model is an assumption
in that doc, and it is not adopted here.

---

## The dispatcher arm for `0x2D`

- Key: `mov al,[0x6F7F]` at `0x3C76` (`a0 7f 6f`). The compare chain is `cmp al,imm` arms; the `0x2D` arm is at `0x3E1B`.
- `0x3E1B`: `3c 2d` (cmp AL,0x2D), `0x3E1D`: `75 07` (jnz to `0x3E26`), `0x3E1F`: `0e` (push cs), `0x3E20`: `e8 f2 fb`
  (call near), target `0x3E23 − 0x40E = 0x3A15`. The byte check and the decoder agree.
- The `push cs` / `call near` pair is matched by the `retf` at `0x3B18`: the near call pushes IP, `push cs` pushes CS, and
  the `retf` pops both.
- **Key writers** (byte-pattern `mov [0x6F7F],al`, inventory only): `0x3EE7` (inside the caller `0x3EB7`, after the value
  is read through `ES:[DI+0x6700]`) and `0x938A`. The second writer is not traced.
- Whether the key is the ECL opcode byte is **not established**. The task's label "ECL opcode 0x2D" is the Greybox route
  name; the bytes show only the compare value.

---

## Direct callers (byte-led inventory; reachability not established)

Each caller passes a decoded-boundary check: a linear decode from the enclosing prologue lands on the call site.

| Target | Near `e8` (boundary) | Far `9A` with this offset |
| --- | --- | --- |
| `0x3A15` | `0x3E20` (in the dispatcher `0x3C73`) | none |
| `0x3C73` (dispatcher) | `0x3EEB` (in the proc at `0x3EB7`) | none |
| `0x3EB7` (the dispatch driver) | `0x3B28`, `0x3B45`, `0x3F38`, `0x4004`, `0x4013`, `0x40AD`, `0x4156`, `0x419E`, `0x422D` (all boundary-true) | none |

The far search matches `9A` followed by the offset word in `GAME.OVR` and `START.EXE`, with any segment. None is found, so
no far caller of any of these is in the bytes. A byte match is not reachability, and a caller's own callers are not traced
to a PoR root here. **Reachability from a root is not established.**

---

## Self-check (mutations in memory; no disk writes)

| Mutation | Baseline | Mutant | Changed |
| --- | --- | --- | --- |
| `0x3A41`: the compare's high byte `0xAC` → `0xAD` | branch A precondition: return `0x2C90`; pushed `AH = 0xAC` | return `0x2D90`; pushed `AH = 0xAD` | yes |
| `0x3E1C`: the dispatch compare value `0x2D` → `0x2E` | case `0x2D` | case `0x2E` | yes |

Both facts change when the bytes change, so the trace reads the bytes and does not echo the expected values. The synthetic
test uses the same instruction forms with a one-byte mutation.

---

## Reproduce

```sh
python tools/por_ecl_opcode2d_probe.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-ecl-opcode2d-probe/retail
```

Exit `0`: pins match, every byte check passes, the routine's control and dataflow is closed, the dispatcher's `0x2D` arm
calls `0x3A15`, and the mutations discriminate. Exit `1` means a structural check failed. Exit `2` is a named refusal (a
missing or unpinned file, or an output folder inside the install). Output is git-ignored under `data/work/`. Outputs are
`por_ecl_opcode2d_probe.json` (schema `openua.por-ecl-opcode2d-probe`, v1) and `por_ecl_opcode2d_probe_report.md`.

## Tests

`tests/test_por_ecl_opcode2d_probe.py`: 24 tests. 12 run on a synthetic routine (two paths, the callee-return precondition,
the pushed word and the store source, an exact mutation, an unmodelled opcode, a backward branch, the retf expectation,
fixup membership, a backward near call, and the refusals). 12 are retail-gated on `OPENUA_POR_INSTALL` (pins, byte checks,
closure, literals, fixup membership, branch preconditions, store sources, the dispatch arm, callers, mutations, verdict,
install unchanged, deterministic output).

Run on the pinned retail install (`OPENUA_POR_INSTALL='G:\Games\Pool of Radiance\POOLRAD'`):
`24 passed`. Without the variable: `12 passed, 12 skipped`.

---

## Not established

- What any far callee does (`2B:002A`, `2B:004D`, `3D5:0034`, `3D5:002A`, `3CA:0025`, `00BA:290B`, `2B:007A`, `08AE:00DC`,
  `2B:007F`). Their segment words are fixup-listed and the delta is not established.
- The delta `DI` (the fixup probe's open item). No target is mapped on any formula.
- Whether the key `[0x6F7F]` is the ECL opcode byte, and where its source pointer `[0x49DE]`/`[0x49ED]` comes from.
- Whether any path from a PoR root reaches the dispatcher or `0x3EB7`.
- What the stores mean to the game. Stores are recorded as the bytes they write.

## Next evidence that would settle it

1. The delta `DI` in the fixup applier (the `[0x4422]` store at `0xAC7B` and its caller's `ES`). It resolves every far
   callee at once, and the same fixup-probe question. This is the single item that unlocks the callee facts.
2. A reachability root for `0x3EB7` (its nine near callers, traced upward to a root the bytes show).
3. The source of the dispatch key: the `[0x49DE]` far pointer and the `[0x49ED]` index read in `0x3EB7`.
4. Only then, opcode semantics. No FRUA event output should follow from this document.
