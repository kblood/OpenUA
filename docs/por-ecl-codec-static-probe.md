# Pool of Radiance 0x80 codec: static and executed evidence from PoR's own bytes
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: static-probe-only. `playable: false`.** Tool: `tools/por_ecl_codec_static.py`.
Tests: `tests/test_por_ecl_codec_static.py`. Sources: the user's local GOG DOS install,
`GAME.OVR` and `START.EXE`, pinned by size and SHA-256, opened read-only. Nothing in the
install is written. Outputs go under `data/work/` and are not committed.

This note answers one question: does Pool of Radiance's own code (not GoldBox's
documentation or GoldBox's games) validate the 6-bit `0x80` string codec, and the
operand length? GoldBox evidence is not used as PoR evidence anywhere below.

---

## Verdict

- **Codec layout: upgraded from hypothesis to PoR-code-verified.** The retail unpacker
  at `GAME.OVR:0x8626` emits the standard MSB-first 6-bit split of the payload (4 values
  per 3 bytes), a 6-bit value 0 is skipped rather than used as a terminator, and the
  retail char map at `GAME.OVR:0x7BA6` is `v+0x40` for `v <= 0x1F`, else `v`. Established
  by reading the bytes and by executing them: 2009 synthetic payloads, zero disagreements.
- **Operand length: consistent, and the writer is now found in PoR code.** The unpacker
  consumes exactly the byte count it is given (one stream-pointer increment per byte,
  verified for every vector). The count is read from the DGROUP column at `[di+0x7085]`.
  Its only reached writer is `GAME.OVR:0x07526` (`mov [di+0x7085],dl`, storing `S(p+2)`),
  found by the cross-reference in `docs/por-ecl-length-xref.md`. That note reconciles
  the count with the census `high` byte and the payload offset. **Caveat:** this is
  static code evidence. Whether the ECL walk reaches that parser at run time (its caller
  is a far call) is not shown.
- **Correction to the earlier statement.** An earlier version of this note said the column
  is stored in no instruction. That was a search artifact: it matched only the `reg = AL`
  form. The `reg = DL` store at `0x07526` was never searched for, and it is found now.
- **Acceptance: unchanged.** Agreement with the codec does not make any string Pool of
  Radiance text. A matched on-screen run is still required (see `por-ecl-codec-candidates.md`).

---

## Pinned sources

| File | Size | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |

Both matched their pins on the run that produced these numbers.

---

## Static evidence: exact offsets and bytes (GAME.OVR file offsets)

Every row was checked by the probe (`static_checks`). All 19 matched.

| Name | Offset | Bytes | Meaning |
| --- | --- | --- | --- |
| operand-parser-prologue | `0x074D3` | `55 89 E5` | the documented operand parser entry (`retf 2`) |
| arm-cmp-0x80 | `0x07569` | `3C 80 75 39` | `cmp al,0x80 ; jnz 0x75A6` (the `0x80` arm) |
| arm-push-cs-call-unpack | `0x0758E` | `0E E8 94 10` | `push cs ; call 0x8626` (the only near call to `0x8626`) |
| unpack-prologue | `0x08626` | `55 89 E5 81 EC 08 02` | `push bp ; mov bp,sp ; sub sp,0x208` |
| loop-bound-test | `0x08645` | `8A 46 FF 3A 46 08 72 03` | `mov al,[bp-1] ; cmp al,[bp+8] ; jb` |
| stream-index-inc | `0x08656` | `FF 06 ED 49` | `inc word [0x49ED]` (one per byte read) |
| stream-far-read | `0x08660` | `A1 ED 49 C4 3E DE 49 03 F8 26 8A 85 00 67` | `mov ax,[0x49ED] ; les di,[0x49DE] ; add di,ax ; mov al,es:[di+0x6700]` |
| zero-skip-test | `0x08701` | `80 7E FB 00 74 55` | `cmp [bp-5],0 ; jz 0x875C` (value 0 is skipped) |
| state1-shr2 | `0x08680` | `B9 02 00 D3 E8` | `mov cx,2 ; shr ax,cl` |
| state2-shl6 | `0x0869F` | `B9 06 00 D3 E0` | `mov cx,6 ; shl ax,cl` |
| state2-shr2-after | `0x086AE` | `B9 02 00 D3 E8` | `mov cx,2 ; shr ax,cl` (applied to the state-2 value) |
| state3-shr4 | `0x086C1` | `B9 04 00 D3 E8` | `mov cx,4 ; shr ax,cl` |
| state3-shl4 | `0x086CD` | `B9 04 00 D3 E0` | `mov cx,4 ; shl ax,cl` |
| state3-shr2-after | `0x086DC` | `B9 02 00 D3 E8` | `mov cx,2 ; shr ax,cl` (applied to the state-3 value) |
| state4-mask | `0x086ED` | `24 3F` | `and al,0x3f` |
| flush-test | `0x0875F` | `80 7E FA 04 75 63` | `cmp [bp-6],4 ; jnz 0x87C8` |
| flush-mask | `0x08768` | `24 3F` | `and al,0x3f` (final value after the loop) |
| char-map-prologue | `0x07BA6` | `55 89 E5 83 EC 02 80 7E 06 1F 76 08` | `cmp [bp+6],0x1f ; jbe` |
| char-map-add-0x40 | `0x07BBF` | `05 40 00` | `add ax,0x40` |

Call-site survey (byte-pattern `E8 rel16` whose target is the entry; the decoder's
boundary check is not applied, so this is a candidate list, not a proof):

- `GAME.OVR:0x8626` is called from one site: `0x758F`, the push-cs form.
- `GAME.OVR:0x7BA6` is called from two sites, `0x870C` and `0x8778`, both inside `0x8626`.

### Lookup table

**None found.** The 6-bit-to-character map is arithmetic at `0x7BA6`, not a table. A search
for the 32-byte run `0x40..0x5F` and the 64-byte run `0x20..0x5F` found neither in
`GAME.OVR` or `START.EXE`.

### Codec-shaped byte patterns that are not the codec (rejected leads)

Recorded so the next reader does not re-chase them:

- `GAME.OVR:0x16814` `24 3F` followed by `0x16816` `0C 40` (`and al,0x3f ; or al,0x40`). The
  enclosing routine (prologue `0x167D4`) is a plotter: `les [0x6A5C]`, `mov cl,4 ; shl ax,cl`
  on bp-relative arguments, and a store to `es:[di+0x300]`. It is not on the ECL path. The
  same routine family sits at `0x166F0`.
- `GAME.OVR:0x2DB2E` `04 40` and `0x7649` `3C 80`: not analyzed. Neither is on the
  `0x8626` path, so they are not evidence for this codec.

---

## Derivation: the four states, from the bytes

`[bp-3]` is the current byte and `[bp-4]` the previous one. The loop reads one byte in
states 1, 2 and 3 and reads none in state 4. Each state's value is computed from the bytes
above, and `[bp-5]` holds the result before the zero test.

| State | Test | Value | Standard split |
| --- | --- | --- | --- |
| 1 | `0x08677` `cmp al,1` | `b1 >> 2` | c1 = `b1>>2` |
| 2 | `0x0868A` `cmp al,2` | `((b1<<6)+(b2>>2)) & 0xFF`, then `>>2` | c2 = `((b1&3)<<4)\|(b2>>4)` |
| 3 | `0x086B8` `cmp al,3` | `((b2<<4)+(b3>>4)) & 0xFF`, then `>>2` | c3 = `((b2&0xF)<<2)\|(b3>>6)` |
| 4 | `0x086E6` `cmp al,4` | `b3 & 0x3F` | c4 = `b3 & 0x3F` |

The two `>>2` steps in states 2 and 3 (`0x086A9..0x086B3`, `0x086D7..0x086E1`) are the
easy part to miss. Without them the value is 8 bits wide, not 6. The emulator follows the
bytes, so it gets them right.

**Loop exit.** The loop exits when `[bp-1]` (bytes read) reaches `[bp+8]`. If the exit
falls in state 4, the final value is flushed at `0x0875F`. Otherwise nothing is flushed.
So a payload of `n` bytes yields `floor(8n/6)` values. Values equal to 0 are skipped.

**Length.** Only the byte count (`[bp+8]`) limits the loop. Each read is one byte, so
`consumed == n` for any `n`. A 1-byte payload gives one character, a 2-byte payload two, a
3-byte payload four.

---

## Executed evidence (retail bytes, 8086-subset interpreter)

`tools/por_ecl_codec_static.py` runs `GAME.OVR:0x8626` and `0x7BA6` in a small interpreter
for the instruction subset these routines use. It fetches code from the file bytes, runs
the caller's pushes (count, dest, `push cs`, near call), and hooks the four emit points to
record each value and character. The overlay far calls that append output are skipped.

- Vectors: 2009 (9 edge cases plus 2000 seeded random payloads of 0 to 12 bytes, 20% zeros).
  All 2009 match the reference: the emitted values, the emitted characters, and
  `consumed == len`.
- Decoder cross-check: the emulated instruction length agreed with
  `por_loadpieces_handler.decode` on every executed instruction (0 disagreements).
- Coverage: 120 offsets executed, including all 11 key paths (entry, loop test, stream read,
  zero skip, both emit points, flush, char map, end).
- Census cross-check (`--census`): all 1841 `0x80` payloads in
  `data/work/por-ecl-strings/retail/por_ecl_strings.json` run through the emulator with
  0 disagreements. 145 are zero-length, and 0 have a nonzero value after a zero (the census
  claim that zeros are trailing padding holds).

### Falsification (mutated copies, in memory, never written)

Each mutation changes one site and must make the emulator disagree with the reference on
at least one vector. The unmutated code disagrees on 0 vectors.

| Mutation | Offset | Change | Vectors disagreeing (of 2009) |
| --- | --- | --- | ---: |
| state1-shift-count | `0x08680` | state-1 `shr` count 2 to 3 | 1721 |
| zero-skip-inverted | `0x08705` | `jz` to `jnz` on the zero test | 1847 |
| char-map-threshold | `0x07BAC` | char map threshold `0x1f` to `0x3f` | 1636 |
| state4-mask | `0x086ED` | state-4 `and 0x3f` to `0x1f` | 818 |

Contrast with the other reading. On the 2009 vectors, the stop-at-zero reading
(GoldBox's `engine-terminator`) and PoR's skip-zero code disagree on **1050** vectors. The
census's real payloads show no mid-stream zeros, so the census cannot tell them apart. PoR's
code can: it skips.

---

## Control-flow limitations (what this does not prove)

1. **The length source is found in code; its runtime reach is open.** The loop bound
   `[bp+8]` is the caller's `[bp-6]`, which the `0x74D3` arm reads from DGROUP column
   `0x7085`. The column's reached writer is `GAME.OVR:0x07526`, and the reads are at
   `0x0269C`, `0x07577`, `0x075D1` (reached) and `0x07615`, `0x08E92` (unreached). The
   reconciliation with the census `high` byte is in `docs/por-ecl-length-xref.md`. What is
   still open is whether the ECL walk reaches `0x074D3` at run time: its caller is a far
   call, and no trace shows it.
2. **The `0x80` test uses a different column.** `cmp al,0x80` at `0x07569` compares a value
   loaded from DGROUP column `0x7005`, not from the ECL byte stream. That column's reached
   writer is `GAME.OVR:0x0750B`, in the same parser, filled from the stream byte after the
   element pointer (static cross-reference only; see `docs/por-ecl-length-xref.md`).
3. **Far calls are skipped.** After each emit the unpacker calls overlay stubs
   (`0x0AF8:xxxx`) that append to a stack buffer. The probe skips them and assumes they do
   not change the loop state (`[bp-1..-7]`, `[0x49ED]`). Plausible from the frame layout;
   not proven.
4. **Interpreter subset.** Only the opcodes these routines use are implemented. Anything
   else raises a named fault. There are no segment-load effects and no `far` jumps. The
   code is fetched by file offset, following the convention of the other PoR probes.
5. **No runtime.** Nothing here runs the ECL interpreter, the game, or the screen. The
   reachability of `0x74D3` from the ECL walk is not shown.
6. **Partial groups.** A tail of 1 or 2 bytes yields 1 or 2 characters, with the leftover
   bits dropped. The census has 862 such payloads (480 with length ≡ 1 mod 3, 382 with
   length ≡ 2 mod 3), and the random vectors cover the same shapes. All agree with the
   emulator. The retail code drops the leftover bits and reads no byte past the stated count.

---

## Falsification tests (the test file)

Synthetic (always run): the reference bit layout; the char map threshold; the skip-zero
versus terminator contrast; hand-encoded interpreter semantics (`shr` carry, `shr cl`,
`and`, `cmp`/`jnz`); the named fault on an unsupported opcode; the mutation refusal.

Retail (run when `OPENUA_POR_INSTALL` names the POOLRAD folder): static bytes; edge and
random vectors against the reference; the mid-stream zero contrast; each of the four
mutations detected; the end-to-end probe passing with the install hashes unchanged before
and after; the census cross-check.

Last run: `OPENUA_POR_INSTALL="/g/Games/Pool of Radiance/POOLRAD" python -m pytest
tests/test_por_ecl_codec_static.py -q` gave **20 passed** in about 34 s. Without the
variable, the 10 synthetic tests pass and the 10 retail tests skip.

---

## Reproduce

```sh
python -I tools/por_ecl_codec_static.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-ecl-codec-static/retail \
    --census data/work/por-ecl-strings/retail/por_ecl_strings.json
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_ecl_codec_static.py -q
```

Exit codes: 0 every check passed; 1 outputs written but a check failed; 2 named refusal
(missing or unpinned install file, output location unsafe).

---

## What would move this further

- Show that the ECL walk reaches the operand parser `GAME.OVR:0x074D3` at run time. The
  writers of `0x7085`, `0x7005` and `0x7045` are found (see `docs/por-ecl-length-xref.md`),
  so the remaining gap is the caller, not the writer. A run-time trace of the walk would
  close it.
- Emulate, or hand-trace, the first overlay far call after an emit to confirm it leaves the
  loop state alone.
- Only then: a matched on-screen run for any candidate text, as the codec-candidates note
  requires.
