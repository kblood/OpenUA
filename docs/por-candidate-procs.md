# Pool of Radiance GAME.OVR far-call candidate procedures: stack and flow facts
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`.** `tools/por_candidate_procs.py` takes the two
0x2b far-call stub candidates that `tools/por_farcall_resolve.py` reports for the 0x37 handler at
GAME.OVR:0x19ba, and reports bytes-level facts about the target procedures, the handler's pushes
before each call, and an arity comparison. It does not choose a resolution model, does not give
opcode `0x37` a meaning, does not name a runtime callee, does not bind WALLDEF, and emits no module.

Companion to [por-farcall-resolution.md](por-farcall-resolution.md) and
[por-loadpieces-handler.md](por-loadpieces-handler.md). Every statement about a target below is
conditional on the zero-skew image model (`hdr + seg*16 + off`) unless it is a fact of the bytes
themselves.

**Update (INT 3Fh locator).** [por-int3f-handler.md](por-int3f-handler.md) locates the two START.EXE
sites that install the INT 3Fh vector (handler offsets `0x2e6` and `0xd7`, relative to an install
CS that the bytes do not fix). It does not decode the handler, so the arity comparison below is
**CONDITIONAL**: the assumption that the INT 3Fh path preserves caller argument words is neither
verified nor refuted.

**Live startup update (2026-11-17).** [por-int3f-live-dispatch.md](por-int3f-live-dispatch.md) confirms
that routine A is invoked by a real `CD 3F` and reads inline word `0x02AD`, but its live far call
lands on a `retf` stub at `12C6:02E5`. The two procedures analyzed below (`GAME.OVR:0x92C3` and
`0x9196`) and their stubs (`0x1DF0`, `0x1CC3`) were not observed. This startup-only capture neither
identifies a runtime callee nor resolves the arity comparison; that remains **CONDITIONAL**.

---

## Pinned sources

| File | Size | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |

Both matched their pins on the run. The tool opens the install read-only and refuses an unpinned
file unless `--allow-unpinned` is given; that output is marked as not retail evidence.

## Usage

```sh
python3 tools/por_candidate_procs.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-candidate-procs/retail
```

Outputs: `por_candidate_procs.json` (schema `openua.por-candidate-procs` v1, `playable: false`) and
`por_candidate_procs_report.md`. Stdlib-only; it reuses the 8086 decoder and walker in
`por_loadpieces_handler.py` and the stub resolver in `por_farcall_resolve.py`. Exit `0` clean,
`1` output written with a diagnostic, `2` named refusal.

---

## Handler call sites

The handler `0x19ba` makes eleven far calls; two are through segment `0x2b`. Both are preceded in
address order by a single `push ax`, and no jump lands inside either push run.

| Site | seg:off | Bytes pushed before call | SP restored after call | In loop |
| --- | --- | ---: | --- | --- |
| `0x19c3` | `2b:2a` | 2 (`push ax`) | no (`mov [0x4431],1` follows) | no |
| `0x19da` | `2b:25` | 2 (`push ax`) | no (`mov dl,al` follows) | yes, backedge `0x19ef` |

The `2b:25` site is inside the loop `0x19d3`–`0x19ef`: `inc [bp-4]`, `mov al,[bp-4]`, `push ax`,
`call 2b:25`, then `mov dl,al` and `mov [bp+di-4],dl` with `di = [bp-4]`, then `cmp [bp-4],3; jnz`.
The `[bp+di-4]` store is an index-dependent access and is not counted as a fixed stack slot.

Neither site restores SP after the call. Each `push ax` takes its value from AL, which is the only
byte the handler writes before the push (`mov al,3`; `mov al,[bp-4]`). The high byte is whatever AH
held: the handler's `xor ah,ah` runs only after the in-loop `2b:25` call, so the first push's AH is
not set by the handler's own code, and later pushes depend on what the callee left in AH.

## Zero-skew targets and their return forms

| Site | Stub (group 0x74d3) | Target (GAME.OVR) | Prologue | Walk | Return | Declared arg bytes | Pushed |
| --- | --- | ---: | --- | --- | --- | ---: | ---: |
| `0x19c3` | index 21, proc `0x1df0` | `0x92c3` | `55 89 e5` | complete, 62 insns | `retf 6` | 6 | 2 |
| `0x19da` | index 20, proc `0x1cc3` | `0x9196` | `55 89 e5` | complete, 81 insns | `retf 10` | 10 | 2 |

Both targets are real Borland-framed procedures with complete walks and no indirect control flow.

### `0x92c3` (zero-skew target of `2b:2a`)

- Begins `les di,[bp+6]`: a 4-byte far-pointer read from the first argument slot.
- Reads `[bp+8]` (`push [bp+8]`) and reads/writes the byte at `[bp+10]` (`cmp`, `mov`). Its last
  argument read is `push [bp+6]`.
- Two far calls, `0xb0:0x0048` and `0xba:0x1509`. Under zero skew neither lands on a stub.
- One backedge, `0x9370` to `0x92dc`. Seventeen BP-relative locals.

### `0x9196` (zero-skew target of `2b:25`)

- Begins `les di,[bp+6]` (4 bytes), then reads word slots `[bp+10]`, `[bp+12]`, `[bp+14]` after
  calls. The handler's single pushed word does not cover those slots.
- Twenty-one far calls, all to segment `0xaf8` (`119a`, `1186`, `119e`). Under zero skew none lands
  on a stub. No near calls, no backedges, no BP-relative locals.

### Arity against the handler's pushes

| Target | Callee-cleanup match (declared = pushed 2) | Caller-cleanup match (plain return, SP restored) | Reads past the 2 pushed bytes | Writes past them |
| --- | --- | --- | --- | --- |
| `0x92c3` | no (6) | no | `+6` (4-byte `les`), `+8`, `+10` | `+10` |
| `0x9196` | no (10) | no | `+6` (4-byte `les`), `+10`, `+12`, `+14` | none |

Under the callee-cleanup reading (`retf imm` = bytes the caller pushes), neither zero-skew target
matches the handler's two pushed bytes. Under the caller-cleanup reading, neither matches either:
both have nonzero declared bytes, and the handler does not restore SP after the call.

## Skew sweep (a labelled sweep, not a resolution)

Applying the same comparison to every stub that `hdr + seg*16 + off + k` hits for `k` in `-8..+8`:

| Site | Skews that hit a stub | Targets and declared bytes | Any arity match? |
| --- | --- | --- | --- |
| `2b:2a` | `-5`, `0`, `+5` | `0x9196` (10), `0x92c3` (6), `0x9379` (plain, 0) | no |
| `2b:25` | `-5`, `0`, `+5` | `0x8eae` (plain, 0), `0x9196` (10), `0x92c3` (6) | no |

Within `±8`, every stub the call operands can reach is in group 0x74d3, and none of them matches the
handler's two pushed bytes under either convention. The `+5` target `0x9379` is a plain return, the
shape a caller-cleanup callee would have, but the handler does not restore SP after either call.

## Operand parser `0x74d3` (structural reference only)

The parser (`0x74d3`, declared 2) reads one byte at `[bp+6]` (`mov al,[bp+6]`) and returns with
`retf 2`. Its declared bytes equal the handler's two pushed bytes at both call sites, so it is the
only target in this analysis with a callee-cleanup match. This is an arity match, not an
identification. Its stub is at image `0x47b`, which is 90 (`2b:25`) and 95 (`2b:2a`) bytes below the
call operands, far outside the `±8` sweep.

---

## What the bytes establish

1. The two candidate targets, `0x92c3` and `0x9196`, each walk completely from a Borland prologue.
2. Each handler `2b` call pushes exactly one word, with no branch target inside the push run.
3. Neither `2b` call restores SP afterwards.
4. Both candidates declare argument bytes that differ from the two bytes pushed (6 and 10, against 2),
   and both read argument slots beyond those two bytes.
5. Across the skew sweep, no stub target matches the pushed bytes under either stack convention.

## What the bytes do not establish

- **Which resolution model is right.** Zero skew is an assumption. The `±8` sweep reports the stubs
  reachable from those operands; it does not choose among them.
- **That either candidate is a runtime callee of the `2b` calls.** The arity mismatch is evidence
  against the zero-skew identification under the two stated conventions, or evidence that the stub
  path uses a stack discipline this tool has not modelled. It does not say which.
- **The VROOMM stub path.** The int 3Fh handler in `START.EXE` is not decoded, so whether it leaves
  the caller's argument words in place is assumed, not shown.
- **What the procedures do**, what their arguments mean, and what opcode `0x37` means.
- **Whether the handler runs for opcode `0x37` at runtime.** There is still no DOS runtime capture.

## Next evidence that would settle it

1. Decode the int 3Fh handler in `START.EXE`: its stack effect, and how it maps a stub's `proc_off`
   to an overlay entry. This decides whether the arity comparison above applies at all.
2. A runtime CS:IP breakpoint at the handler's `2b:2a` and `2b:25` calls (`0x19c3`, `0x19da`), recording
   the stack pointer before and after the call, the overlay index loaded, and the procedure entered.
   This is the only evidence that could separate the zero-skew model from the sweep alternatives.
3. Opcode `0x37` semantics stay open. No WALLDEF binding should follow from this document.

---

## Tests

`tests/test_por_candidate_procs.py` (31 tests with the retail env var set, 30 plus one skipped
without it) runs on synthetic blobs. It covers the BP-access classifier on hand-encoded instructions,
the push run and jump-into-run case, a loop backedge, procedure facts and arity under both
conventions, a synthetic handler with two stub-hitting calls and its skew sweep, pin refusal,
output-location refusal, and determinism. The retail test runs only when `OPENUA_POR_INSTALL`
names the install and pins the facts above.
