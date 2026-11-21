# Pool of Radiance: far callees of the record routine at GAME.OVR:0x1F42C (unresolved; negative)
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`. `resolved: false`. No save offset, length, or
save-file read or write is established.**

`tools/por_save_record_callees_probe.py` reads the pinned retail `GAME.OVR` and `START.EXE`
read-only and hashes the save files without parsing them. Tests: `tests/test_por_save_record_callees_probe.py`
(14 tests; 7 synthetic, 7 retail-gated). Outputs: `data/work/por-save-record-callees/retail/`.

Companion to [por-save-loader-trace.md](por-save-loader-trace.md), whose "far calls, all three
unresolved" table this note works on, and to [por-ecl-fixup-entry-probe.md](por-ecl-fixup-entry-probe.md)
and [por-ecl-target-probe.md](por-ecl-target-probe.md), which supply the load-segment chain.

---

## Question and answer

> Can the far targets of the record routine's three calls (`0x0AF8:0x16A8`, `0x0AF8:0x0DC0`,
> `0x00AC:0x0025`) be resolved from the retail bytes, and does any of them read or write save data?

**No, not resolved.** The call sites and the fixup listing are byte-exact. The load-segment delta is
still not derived, so no target has a bytes-established file offset. The one candidate for the fill
callee that looks like a real body (`0x0AF8:0x16A8`) sits at a placement the residue law forbids.
Under the quoted window it would be an 8-byte `rep stosb` on the caller's buffer, with no DOS call,
but that reading is conditional on a placement the bytes do not allow. So save-data access by these
callees remains open.

---

## Pinned sources

| File | Size | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |

`SAVGAMA.DAT` and `SAVGAMJ.DAT` (13,137 bytes each) are hashed only. The four files were hashed
(size, mtime, SHA-256) before and after the run: `install_unchanged: true`. DOSBox and `codewheel.exe`
were not started, no input was sent, GoldBox was not read, and nothing was written under the install.

## Usage

```sh
python tools/por_save_record_callees_probe.py --install "G:/Games/Pool of Radiance/POOLRAD"
```

Exit `0` only if every callee resolves to one placement the residue law allows and whose bytes are read.
Exit `1` is the result here. Exit `2` is a named refusal (pin mismatch, output outside `data/work`,
output inside the install). Stdlib-only apart from the existing decoder. Output is deterministic.

---

## Bytes that are established

1. **The three call sites** match their pinned bytes: `9A A8 16 F8 0A` at `0x1F4B0`,
   `9A C0 0D F8 0A` at `0x1F4D8`, `9A 25 00 AC 00` at `0x1F55A`.
2. **The overlay group.** The entry `0x1F42C` lies in the group at fileofs `0x1DFE6` (codesz `0x23E5`,
   fixupsz `0x2D2`), at overlay-relative `0x1446`. The scanner's group lookup is `frs.scan_groups`
   (accepted groups only).
3. **All three seg words are fixup-listed.** Overlay-relative `0x14CD`, `0x14F5`, and `0x1577` are in the
   table. The offset words (`0x14CB`, `0x14F3`, `0x1575`) are not checked here.
4. **The caller pops nothing after the fill call.** The bytes following `0x1F4B0` go straight to a
   `mov ax,[0x5D96]`, with no `add sp,N`. So the fill callee must clean its four pushed words, which is a
   `retf 8` (or an equivalent). The `retf 8` is the only interface fact the call site fixes.
5. **The fixup loop's delta form** (from `docs/por-ecl-fixup-entry-probe.md`, not re-derived):
   `DI = word[DS:0x4422] + 0x10`. Its value is not established.

## The chain that does not resolve

| Step | Status |
| --- | --- |
| Load-segment delta `L` | **Not derived.** `0x0824` is quoted from the runtime capture (`PSP 0x0814 + 0x10`). |
| Window placement `131C:0000 = file 0xAC76` | **Quoted**, from the same capture. |
| Residue law (paragraph-aligned placement) | **Violated** by the window for every call (below). |
| Zero-skew family `file = 0x200 + seg*16 + off` | Paragraph-consistent (the `DI = L` member). Its `k` is not fixed by the bytes. |

For each callee, the two placements in the probe:

| Callee | Window file | Residue (window) | Zero-skew file | Zero-skew bytes |
| --- | ---: | --- | ---: | --- |
| `0AF8:16A8` | `0xC31E` | **fails** (`0xE` vs `0x8`) | `0xC828` | `00 0a 07 04 …`: not code; decoder fails at `0xC831` |
| `0AF8:0DC0` | `0xBA36` | **fails** (`0x6` vs `0x0`) | `0xBF40` | `01 00 00 00 33 c0 …`: no prologue; not code |
| `00AC:0025` | `0x07DB` | **fails** (`0xB` vs `0x5`) | `0x0CE5` | `03 c2 c4 7e …`: mid-body; no prologue |

The window's offset from the zero-skew target is `-0x50A` for every call. `0x50A` is not a multiple
of 16. This is the same displacement `docs/por-ecl-target-probe.md` reported for `0AF8:023F`, and the
probe confirms it for the record routine's three callees. A paragraph-aligned placement cannot produce
it, so the window is not an admissible placement unless a non-paragraph displacement of the head is
established in the bytes (none is).

## The fill callee under the window (conditional)

The window placement `0xC31E` is the only body in START with the fill interface. It sits after a
`retf 0Ah` at `0xC31B` (so it is a clean routine boundary). Its bytes, annotated from the raw encoding:

```
C31E  8B DC                mov bx,sp
C320  36 C4 7F 08          ss: les di,[bx+8]     ; buffer far pointer (pushed seg:off)
C324  36 8B 4F 06          ss: mov cx,[bx+6]     ; count 8
C328  36 8A 47 04          ss: mov al,[bx+4]     ; byte 0
C32C  FC                   cld
C32D  F3 AA                rep stosb             ; ES:DI[0..CX) = AL
C32F  CA 08 00             retf 8
```

Decoded to its `retf` in 7 instructions. There is no `int 21h`, no far call, no near call, and no
read of a global. So **if** the window were the placement, `0AF8:16A8` would zero the caller's own 8-byte
stack buffer (`ss:bp-12`) and touch no file and no save byte. That reading is **conditional**: the
window fails the residue law, so the placement is not admissible. It is recorded as the only shape match,
not as a resolution.

Shape search over START: the `rep stosb ; retf 8` form occurs once (`0xC32D`, residue 13). No
residue-consistent `rep stosb ; retf 8` body exists in START for this call (the call's offset is
`0x16A8`, residue 8). Bodies ending in `retf 8` at residue 8 do exist (five, at `0x3298`, `0x61C8`,
`0x8048`, `0xC2F8`, `0xC408`), but they are function epilogues, not fill bodies. A loop-form fill
(`stosb` with `loop`, or a bytewise store loop) is **not** excluded by this search.

## The other two callees

- `0AF8:0DC0` (the per-node flag test, fed the slot byte and `CS:0x1426`): its only placement with
  any decodable body is the window (`0xBA36`), which fails the residue law. The zero-skew bytes are not
  a function start. Its semantics and its return convention are not established, and it is not
  classified as a read or a write.
- `00AC:0025` (passes `P`): the window placement `0x07DB` holds `CD 3F 7A 31 00 …`, a VROOMM stub
  (`int 3Fh` with proc offset `0x317A`), not a body. The window fails the residue law there too.
  The zero-skew placement `0x0CE5` is mid-body. Whether the stub is the real target, and which overlay
  group it names, is not established.

## Verdict fields (retail run)

From `data/work/por-save-record-callees/retail/por_save_record_callees_probe.json` (exit `1`):

- `pins_match`: GAME.OVR and START.EXE true; `install_unchanged`: true.
- All three `bytes_ok` and all three `seg_word_fixup_listed`: true.
- All three window candidates: `residue_ok: false`.
- `fill_verdict.window_candidate_is_memset_shape`: true; `residue_consistent_memset_bodies`: `[]`.
- `resolved`: false; `save_offsets_proven`: `[]`; `playable`: false.

## Limits (exact)

- The load-segment delta is quoted, not derived. The window is quoted and fails the residue law. So no
  placement of any callee is established by the bytes.
- The zero-skew family is paragraph-consistent but its `k` is free. The probe does not pick a `k`. Any
  `k` placement that gives a body is an assumption (an exploratory sweep found 6 to 15 prologues per
  callee, not discriminating; the sweep was exploratory and is not in the tool).
- The shape search covers the `rep stosb ; retf 8` fill only. It does not exclude a loop-form fill or a
  body with a different return convention.
- Nothing here names what the callees do beyond the window bytes. No caller of `0x1F42C` is found. The
  record routine's other callers and the overlay that holds the routine are not traced.
- No save-file offset, length, area, or start-entry field is established.

## What would settle it

1. **A paragraph-consistent load origin.** The runtime value of `word[DS:0x4422]` (the loader's delta
   base) at the fixup loop, or a runtime read of the segment of routine B's start. With `k` fixed, the
   three callees each have one placement, and the residue test becomes a check instead of an exclusion.
2. **A runtime breakpoint or memory dump at the `0x1F4B0` call** (the fill's CS:IP and the 8-byte buffer
   after return). This would confirm or refute the `rep stosb` reading directly. It needs the input route
   that `docs/por-geo-run-capture-2026-11-17.md` records as blocked, so it is not attempted here.
3. **A trace of `0AF8:0DC0` and `00AC:0025`** under the same runtime capture, since their placements
   also depend on the unresolved delta.
