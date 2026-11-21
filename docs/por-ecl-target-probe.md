# Pool of Radiance ECL far target: no defensible clean identification; one conditional routine-B lead, not resolved
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`.** `tools/por_ecl_target_probe.py` reads the user-supplied
retail `GAME.OVR` and `START.EXE` read-only and asks what those bytes support for the far target of the ECL
loader call at `GAME.OVR:0x0E63B`. It does not name the target's routine, does not decide whether it is an
interrupt handler, allocator, reader or writer, does not interpret the pushed word or the returned `DX:AX`,
and emits no module.

Companion to [por-ecl-base-probe.md](por-ecl-base-probe.md), whose "far target not decodable here" item this
note narrows, and to [por-farcall-resolution.md](por-farcall-resolution.md), whose image-address convention it
reuses as an assumption.

---

## Pinned sources

| File | Size | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |

The pins are imported from `tools/por_farcall_resolve.py`. Both matched on the retail run. The tool opens both
read-only and refuses unpinned files unless `--allow-unpinned` is given, which marks the output as not evidence.

## Usage

```sh
python3 tools/por_ecl_target_probe.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-ecl-target-probe/retail
```

Outputs: `por_ecl_target_probe.json` (schema `openua.por-ecl-target-probe` v2, `playable: false`) and
`por_ecl_target_probe_report.md`. Stdlib-only; it reuses the 8086 decoder in `por_loadpieces_handler.py` and the
stub and overlay helpers in `por_farcall_resolve.py`. Exit `0` if a defensible mapping cleanly identifies code,
`1` if none does (the gap is the result), `2` for a named refusal. A promising conditional candidate does not
change `1` to `0`: it is a lead, not a resolved target. Output is deterministic.

The verdict keeps three things apart, and the report labels each:

- `clean_code_identification`: a **defensible** candidate identifies code (stub, prologue, or instruction start
  after a return). Currently `false`.
- `promising_conditional_candidates`: a **conditional** candidate identifies code. Currently
  `["conditional-routine-b-cs"]`. This is a lead, not a resolution.
- `runtime_target_resolved`: always `false` in this static tool. Static bytes do not show the overlay fixup delta
  or that the call at `0x0E63B` runs. `promoted_targets` is always empty.

---

## Conventions kept apart

The tool labels each value with one of these, and this note does too.

- **Raw literal.** The `seg:off` words as written in the call: `0x0AF8:0x023F`, from bytes `9A 3F 02 F8 0A` at
  GAME.OVR `0x0E63B`. The offset word is at `0x0E63C`, the segment word at `0x0E63E`.
- **Relocation / fixup.** The overlay that holds the call (descriptor `0xE5D3`, fixup table after its code) lists
  the segment word (`0x0E63E`), so the loader rewrites it. The offset word is not listed. START has `nreloc = 0`,
  so START carries no relocation of its own.
- **Load segment.** The segment the resident image is loaded at at run time. START's own bytes do not fix it. The
  runtime capture gives `0x0824` (live entry CS `0x1796` less the file's entry CS `0x0F72`). The probe reads the
  file's entry CS from the header and derives the same `0x0824`, and it records the value as quoted, not fixed by
  the static bytes.
- **File offset.** A byte position in START.EXE. The MZ image base is `cparhdr * 16 = 0x200`.

The two existing notes use "image address" differently. `por-farcall-resolution.md` means a file offset
(`0x200 + seg*16 + off`). `por-int3f-handler.md` means file offset minus `0x200`. This note uses file offsets
throughout and says so.

## Candidate mappings

Only these are enumerated. Each is checked against the exact START bytes.

| Candidate | Formula | File offset | Status |
| --- | --- | ---: | --- |
| `zero-skew-mz-load` | `hdr + seg*16 + off` | `0xB3BF` | defensible as an assumption |
| `excluded-cok-minus-1` | `hdr + seg*16 + off - 1` | `0xB3BE` | excluded (GoldBox CoK skew, Greybox; PoR's stub test rejected `-1` for both handler `2b` calls) |
| `excluded-no-mz-base` | `seg*16 + off` | `0xB1BF` | excluded (contradicts the MZ image base) |
| `excluded-segment-dropped` | `hdr + off` | `0x043F` | excluded (drops the fixup-listed segment word) |
| `conditional-routine-b-cs` | `file_base(0x131C) + off`, if `seg + 0x0824 = 0x131C` | `0xAEB5` | **conditional** (see below) |

The zero-skew candidate is the one `por_farcall_resolve.py` assumes. Its support is the same as before: an MZ
load module that begins at `0x200` with no relocations, and the stub and prologue checks made for the handler's
`2b` calls. Nothing here proves it for `0x0AF8`. The runtime cross-check below bears on it, and it is kept as
the direct map, not promoted.

The conditional candidate is new in this revision. It is kept separate because it rests on premises the static
bytes do not establish (see "Conditional candidate" below).

The `-1` candidate is a Greybox import from the GoldBox CoK resolver. It is listed only as a comparator. No PoR
claim rests on it.

---

## What the retail bytes establish

1. **The call is what the ECL probe says it is.** GAME.OVR `0x0E63B` holds `9A 3F 02 F8 0A`. The four bytes before
   it are `B8 00 1E 50` (`mov ax,0x1E00; push ax`), so one word is pushed. The
   bytes after the call are `A3 DE 49` (`mov [0x49DE],ax`). They are not `ADD SP,imm`, so no immediate SP
   adjustment follows the call. The probe checks only those next bytes (`immediate_sp_adjust_follows`). It does not
   inspect the rest of the routine, so whether the caller cleans up the pushed word later is not established.

2. **The zero-skew target is in-image and is not a VROOMM stub.** Its file offset `0xB3BF` lies inside START and
   after the stub region (the stub runs in START end at `0xBB8`, and none covers `0xB3BF`). It does not begin a
   Borland prologue: the bytes are `0C 33 C9 26 87 4D 08 26 8B 1D B4 40`.

3. **The zero-skew target is not an instruction start after the nearest preceding return.** The nearest `ret` or
   `retf` before `0xB3BF` is `CA 04 00` at `0xB3B2`, which ends at `0xB3B5`. Walking forward from `0xB3B5`, the
   instruction starts are `0xB3B5, B7, B8, BC, C0, C2, ...`. `0xB3BF` is not among them. It is the displacement
   byte of `26 C5 55 0C` (`es lds dx,[di+0x0C]`) at `0xB3BC`. This is an inferred boundary (a return ends a
   routine), not a proof. It is the only layout fact used.

4. **The walk from the zero-skew target does not balance DS.** Decoded from `0xB3BF`, the walk is
   `or al,33h; leave; es xchg; es mov; mov ah,40h; int 21h; jb; xor ax,ax; pop ds; retf 4`. It pops DS with no push
   in the walk. The walk from `0xB3B5` does push DS (`0xB3B7`) before it pops DS (`0xB3D1`), and it reaches the
   same `retf 4` at `0xB3D2`. The `leave` (`C9`) decode is the decoder's name for that byte; no claim is made about
   the CPU level it implies.

5. **The chain from `0xB3B5` is a 13-instruction walk to `retf 4`, with one `INT 21h`.** Its literal bytes are
   `8B DC; 1E; 36 C4 7F 04; 26 C5 55 0C; 33 C9; 26 87 4D 08; 26 8B 1D; B4 40; CD 21; 72 02; 33 C0; 1F; CA 04 00`.
   It loads `AH = 0x40` before `INT 21h` and tests the carry flag. Those are bytes-level facts. They say nothing
   about what the routine does for the ECL loader.

6. **Arity, conditional on the target being this walk.** The chain declares `retf 4`. The caller pushes one word
   (`AX`), and no immediate SP adjustment follows the call. So the declared argument bytes (4) exceed the pushed
   bytes (2) by 2, if the caller does no later cleanup that is not inspected. If the target is this routine, callee
   cleanup would leave the caller's stack 2 bytes short. The target is not established as this routine, so this is
   a conditional fact, not a conclusion.

## Conditional candidate: routine B's segment

This is a lead. It is not a resolved runtime target and nothing is promoted.

- **The CS match.** The raw segment `0x0AF8` plus the load segment `0x0824` gives `0x131C`. That is the live CS of
  routine B in `por-int3f-runtime-capture.md`.
- **The base.** The runtime capture placed routine B's bytes at file base `0x0AC76` by a unique byte-window match.
  That match covers CS offsets `0x00D0..0x014F` only. Inside it, one literal differs from the file (`131C:00F4`:
  file `0C7C`, live `14A0`, a difference of `0x0824`), which the capture reads as the load-segment adjustment.
- **The candidate.** Same-CS offset `0x023F` is outside that verified window. Applying the base gives file
  `0xAC76 + 0x023F = 0xAEB5`. The bytes there are `55 8B EC`, a Borland prologue. A bounded linear walk from that
  prologue (branches not followed) reaches a `retf 2` and stops there. `retf 2` matches the one pushed word (two
  bytes), but that is a size match, not a semantic one.
- **The premises it rests on.** None of these is captured here:
  1. the overlay fixup adds the load segment to the listed seg word at `GAME.OVR 0x0E63E`;
  2. the routine-B byte-window base extends across the segment, so that `0x023F` lies at `base + 0x023F`;
  3. the call at `0x0E63B` runs at run time.

**The direct map and the window disagree for the same segment, under one extra assumption.** Under a contiguous,
paragraph-aligned MZ map (`file = hdr + (CS - load segment)*16 + off`), CS `0x131C` (raw `0x0AF8`) sits at
`0x200 + 0xAF80 = 0xB180`. The byte-window base is `0xAC76`, which is `0x50A` lower. Under that assumption the
two cannot both hold for this segment. The zero-skew target `0xB3BF` is the direct-map address of `0x0AF8:0x023F`,
and the conditional target `0xAEB5` is the window-base address; they are `0x50A` apart. The window base is a byte
match over 128 bytes, but only over those bytes, and it is applied to `0x023F` by extrapolation. The direct map is
an assumption. So under the contiguity assumption it is the direct map that conflicts with the captured bytes. This
is a conflict, not a refutation of the capture: it is recorded in the report and does not choose a mapping.

The direct zero-skew candidate is kept as it was. It is not promoted and not demoted by this section. Its
straddle at `0xB3BC` (inside `26 C5 55 0C`) is unchanged.

## What the bytes do not establish

- **Which candidate is the true image address of `0x0AF8:0x023F`.** The zero-skew candidate is in-image and is the
  only defensible one, but its bytes are not a stub, not a prologue and not an instruction start after a return.
  No defensible mapping gives a clean identification, so the probe's verdict is `clean_code_identification: false`.
  The conditional routine-B candidate at `0xAEB5` is a prologue, so it is a promising lead. It is not established
  as the address, and `runtime_target_resolved` stays `false`.
- **The load segment, and so the runtime address.** The fixup table shows the segment word is rewritten. The
  runtime capture quotes `0x0824`, and the probe derives the same value from the header. Whether the overlay
  fixup adds that amount to the seg word is not captured, so the runtime address `L + 0xAF8` is not established.
- **What the target does**, whether it allocates, reads, writes, or what it returns in `DX:AX`.
- **Whether the call runs at run time.** No trace was taken.

## Cross-checks and discrepancies

- **The runtime CS bases have residue 6, under an extra assumption.** `por-int3f-runtime-capture.md` puts the live
  INT 3Fh routine A at `12C6:02E6`, file `0xA9FC`, which implies a CS file base of `0xA716`. Routine B's byte-window
  base is `0xAC76`. Both give `(base - 0x200) mod 16 = 6`. That residue is only meaningful under the extra assumption
  that START is a contiguous, paragraph-aligned MZ map, where the residue should be 0. Under that assumption the
  residue is 6 and the direct map disagrees with the window base for routine B's segment (see the conditional
  section). The assumption is not one the capture makes, and the probe does not make it on the capture's behalf.
  This does not show the runtime capture cannot hold as written. The byte matches were made at the stated bases.
  The probe records the residues and does not use them to pick a mapping.
- **The "0x0AF8 stubs" reading is not supported at this target.** `por-ecl-codec-static-probe.md` describes
  `0x0AF8:xxxx` calls as overlay stubs that append to a buffer. Under the zero-skew model this target is not a
  stub, so the bytes do not support that description for `0x023F`. The other `0x0AF8` offsets were not checked here.

## Falsifiers and tests

`tests/test_por_ecl_target_probe.py` runs 29 synthetic tests and 1 retail test (skipped without
`OPENUA_POR_INSTALL`). The synthetic tests cover:

- the literal, the pushed word and the absence of an overlay;
- the SP check: only the immediate next bytes are reported, under the `immediate_sp_adjust_follows` key;
- the candidate formulas and their status labels, including the conditional candidate;
- the conditional candidate's CS and load-segment gate (a different segment or load segment is excluded), and its
  window extent (offset `0x023F` is outside the verified window);
- refusal of a call site that is not `9A 3F 02 F8 0A`;
- a prologue at the zero-skew target giving a clean identification, and a stub at it doing the same;
- the no-identification verdict, which has no promising conditional candidate either;
- a prologue at the conditional target: promising, but `runtime_target_resolved` false and nothing promoted;
- the conditional walk: linear, and it ends in `retf 2`;
- defensible and promising results kept in separate lists;
- a falsifier: a non-prologue at the conditional target is not promising; a load segment other than the
  captured one excludes the conditional candidate;
- the chain boundary: an instruction start is reported as one, and the displacement byte is reported as
  inside an instruction; the zero-skew and conditional targets are `0x50A` apart;
- a falsifier: replacing the preceding `retf` with a `nop` removes the boundary;
- walk facts for an unbalanced DS pop, and a balanced routine;
- the runtime residues (6, 6) under the stated extra assumption, and the direct-map conflict as a conflict, not a
  refutation;
- the header fields recorded (entry CS, relocation count, derived load segment);
- determinism, refusal of unpinned files, refusal of an output folder inside the install, and the report's
  resolution-status lines.

The retail test pins the facts above on the user-supplied files: the literal, the fixup membership, the pushed
word, the immediate-SP check, the zero-skew bytes and straddle at `0xB3BC`, the 10-instruction zero-skew walk, the
13-instruction chain, the `retf 4` at `0xB3D2`, the header (`nreloc = 0`, entry CS `0x0F72`, derived load segment
`0x0824`), the conditional candidate at `0xAEB5` (`55 8B EC`, CS `0x131C`, outside the window, a prologue, and a
walk ending in `retf 2`), the residues, and the verdict: promising conditional `conditional-routine-b-cs`, no
defensible clean identification, `runtime_target_resolved` false, nothing promoted, exit `1`.

Last run (2026-11-17), focused file only, with `OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD"`:
`30 passed` (29 synthetic and the retail test). The retail test was run, not skipped.

## Next evidence that would settle it

1. **A runtime CS:IP at the call site.** A DOSBox-X capture at `GAME.OVR:0x0E63B`, recording the live target
   `CS:IP` and the segment value the loader wrote into the call. This is the decisive step for both candidates:
   if the live target is `131C:023F`, the conditional candidate's premises (1) and (3) hold for that call; if it
   is elsewhere, the conditional candidate is refuted. It is out of scope for this static pass.
2. **The overlay fixup delta.** Whether the loader adds the load segment `0x0824` to the listed seg word at
   `0x0E63E`, and by how much. This is the conditional candidate's premise (1), and it is needed before any
   non-stub target can be resolved.
3. **Whether routine B's byte window covers the segment.** A capture that reads bytes at `131C:0200..0240` (or the
   byte window extended to include offset `0x023F`) would test premise (2) directly. It is also the check that
   separates the window base from the direct map for this segment.
4. **Reconcile the runtime CS bases with the MZ map.** The residue-6 and `0x50A` conflicts in the cross-check
   above are under the contiguity assumption. Testing that assumption is the same capture as item 3.

No WALLDEF binding, module, or semantic name for the target should follow from this note.

---

## Scope

Not touched: GoldBox, the local game install (read-only only, for the pinned files), DOSBox, GameLink, the
codewheel, and `data/work/por-geo-run`. No runtime action. Outputs go under `data/work/por-ecl-target-probe/`,
which is git-ignored.
