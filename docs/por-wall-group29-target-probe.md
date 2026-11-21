# Pool of Radiance: WALLDEF layout candidate in GAME.OVR group 29, target 0x05FD
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`.**
**Answer: an entry candidate exists; no call edge is established.** The pinned bytes contain a
VROOMM stub for group 29 whose proc word is the group-relative target 0x05FD, and that proc lands on a
Borland prologue. Group 29 is a **partial** candidate in the shared scanner, not an accepted group. No
decoded caller into 0x05FD was found, and no far-call segment value could be tied to the stub without an
unknown loader delta. The runtime run that loaded this group did not reach the target.

`tools/por_wall_group29_target_probe.py` reads the user-supplied retail `GAME.OVR` and `START.EXE`
read-only, and checks whether the WALLDEF layout candidate has a discoverable entry or call edge under
the placement that group 29 takes at run time.

Related: [por-wall-render-probe.md](por-wall-render-probe.md) (the layout owner at `0x2EEF4`, from the
static walk), [por-geo-run-capture-2026-11-17.md](por-geo-run-capture-2026-11-17.md) (the one
observed group-29 load), [por-farcall-resolution.md](por-farcall-resolution.md) (VROOMM stub
convention and the zero-skew model), [por-geo-capture-aid.md](por-geo-capture-aid.md) (group 29
seek and size).

---

## The question and the arithmetic

Two things are kept apart throughout this document:

- **Observed group-29 load.** One DOSBox-X run (runtime-quoted, not retail) read `0x120B` bytes at seek
  `0x2E8F7`. That is what the run did.
- **Predicted target placement.** The group-relative target `0x05FD` lies at `33E7:05FD` only if the
  buffer-zero placement held for the whole group. That placement was **not observed**. It is an
  assumption the probe prints and labels as such.

Arithmetic:

- Group 29 (observed load): file seek `0x2E8F7`, read `0x120B` bytes.
- Layout candidate: WALLDEF literal `0x2F6AB`; owner file offset `0x2EEF4` (827 instructions, ends
  `retf 6` at `0x2F6A8`).
- Group-relative target: `0x2EEF4 - 0x2E8F7 = 0x05FD`, inside `[0x0000, 0x120B)`. So the target falls
  inside the span the observed load covers. This is containment arithmetic only.
- The run's dump at its own `33E7:0000` matches the retail bytes at `0x2E8F7` for 16 bytes. That supports
  the buffer-zero placement for that run only, and only for those 16 bytes.

The probe does not infer a call from the WALLDEF filename literal, from a CoK/DoK rule, or from the
layout. Every edge below is checked against the pinned bytes.

---

## Pinned sources

Both matched their pins on the retail run. Hashes were taken before and after; `unchanged_during_run`
is true.

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |

## Usage

```sh
python tools/por_wall_group29_target_probe.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-wall-group29-target-probe/retail

OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_wall_group29_target_probe.py -q
```

Outputs under `OUT` (`data/`, git-ignored): `por_wall_group29_target_probe.json` (schema
`openua.por-wall-group29-target-probe` v2) and `por_wall_group29_target_probe_report.md`. Stdlib-only,
reusing `por_farcall_resolve` (pins and the shared `scan_all`) and `por_loadpieces_handler` (decoder and
`walk`). It refuses an unpinned file unless `--allow-unpinned`, which marks the output as not retail
evidence, and it refuses an output folder inside the install. Exit `0` clean, `1` written with a
diagnostic, `2` named refusal. Retail run exit: `1`, with one diagnostic (below).

---

## What the retail bytes establish

### 1. Descriptor ownership (START.EXE, resident)

- One VROOMM header matches `fileofs = 0x2E8F7` and `codesz = 0x120B`: at START `0x3DD7`
  (`cd 3f 00 00 | f7 e8 02 00 | 0b 12 | 50 00 | 08 00`). Unique in START.EXE. `fixupsz = 0x0050`
  (40 words), `jmpcnt = 8`.
- The stub run starts at **header+0x17** (`0x3DEE`), not header+0x16. Scored over both candidate
  distances, `+0x16` gives 0 well-formed stubs and `+0x17` gives 7 of 8. The same scoring on the
  control group `fileofs 0x74D3` (header `0x45B`) picks `+0x16`, 25 of 25. So the alignment is
  group-specific, and the control shows the scoring is not biased toward `+0x17`.
- **Shared scanner row: partial, not accepted.** `por_farcall_resolve.scan_all` now returns this
  descriptor as a **partial** row (`partial_groups`): header `0x3DD7`, delta `+0x17`, 8 slots, 7 well-formed,
  slot 7 malformed. It is not in `groups` (the accepted list). The probe reads that row, cross-checks it
  field by field against its own parse (header offset, stub delta, stub count, codesz, fixupsz, proc
  words, per-slot validity and valid count), and reports it under `scanner_group_29`:
  `list: partial_groups`, `status: partial`, `scanner_accepted: false`, `proven: false`,
  `valid: "7 of 8"`, `malformed_slots: [7]`, `agrees_with_probe_parse: true`.
- The cross-check has no silent side. A field that differs, or a missing or duplicated row, raises a
  diagnostic (see Diagnostics). On the retail bytes all fields agree.
- Earlier versions of this probe called `scan_groups` (accepted only) and reported group 29 as absent.
  That was a fact about the accepted list, not about the bytes. The old `scanner_has_group_29: false`
  key has been replaced by `scanner_group_29`.

### 2. The stub run (START file offsets; image offset = file − `0x200`)

| # | File | Bytes | Proc (group-rel) | Trailer | Proc file | Prologue | Well formed |
| ---: | --- | --- | ---: | ---: | --- | --- | --- |
| 0 | `0x3DEE` | `cd 3f 06 12 00` | `0x1206` | `00` | `0x2FAFD` | yes | yes |
| 1 | `0x3DF3` | `cd 3f 55 01 00` | `0x0155` | `00` | `0x2EA4C` | yes | yes |
| 2 | `0x3DF8` | `cd 3f 7b 04 00` | `0x047B` | `00` | `0x2ED72` | yes | yes |
| 3 | `0x3DFD` | `cd 3f 50 03 00` | `0x0350` | `00` | `0x2EC47` | yes | yes |
| 4 | `0x3E02` | `cd 3f 7a 05 00` | `0x057A` | `00` | `0x2EE71` | yes | yes |
| **5** | **`0x3E07`** | **`cd 3f fd 05 00`** | **`0x05FD`** | `00` | **`0x2EEF4`** | **yes** | yes |
| 6 | `0x3E0C` | `cd 3f 08 0e 00` | `0x0E08` | `00` | `0x2F6FF` | yes | yes |
| 7 | `0x3E11` | `cd 3f c7 10 27` | `0x10C7` | **`27`** | `0x2F9BE` | yes (not a stub) | **no** |

- **Stub 5 is the entry candidate for the WALLDEF target.** Its proc is `0x05FD`, its trailer is `00`
  (as in every well-formed stub of the accepted groups), and its proc lands on `55 89 e5` at `0x2EEF4`.
  It is a candidate in a partial row. It is not a proven entry.
- **Stub 6 names `0x0E08`**, the file `0x2F6FF`: the WALLDEF wrapper, which builds `WALLDEF<d>.dax`.
  It is not a GEO loader. The runtime breakpoint quoted `33E7:0E08` targeted this wrapper. Its proc also
  lands on a prologue. Its callers are not probed here.
- **Stub 7 is the one malformed stub and is never a stub.** Its trailer is `0x27`, not `0x00`. The probe
  excludes it from the entry set (the walks start only from the seven well-formed procs), from the
  prologue tally (`7 of 7`, well-formed only), and from the stub-call filter. Its proc (`0x10C7`) still
  lands on a prologue, but that is weak evidence (prologues are common) and does not make slot 7 a stub.
  Whether slot 7 belongs to group 29 at all is open. The diagnostic `descriptor-stub-run-not-fully-well-formed`
  records this, and it is why the retail run exits `1`.
- The 9-byte gap between the header's fixed fields and the stub run (`d0 03 10 00 b2 00 10 00 b0`) is
  not interpreted. The control group's gap is 8 bytes, so the two headers differ in length.

### 3. Near edges into 0x05FD

- Byte-pattern branch sites in the group body (E8, E9, `0F 80..8F`, `EB`, `70..7F`) whose target is
  `0x05FD`: **0**.
- Decoded: the seven well-formed stub procs reach **1,369** instruction starts (the walks follow
  fall-through and branches, and record calls without entering them). Among them, a near call, jump or
  branch to `0x05FD`: **0**. (Before the malformed-slot exclusion the count was 1,493; that count included
  slot 7's proc as an entry and is no longer used.)

So no decoded in-group call reaches the owner. The owner's immediate predecessor, a wrapper at
`0x5F3` ending in `retf` at `0x5FC`, makes a far call (see §5) and does not reach `0x5FD`.

### 4. Far edges (literal offsets and the stub-call filter)

- Byte-pattern `9A` sites whose offset word is `0x05FD`, in any group: **0**.
- The stub-call necessary filter. A caller of stub 5 must place the resident image address in its
  `seg:off`. Two delta-free tests hold for any segment base, because the loader adds a delta to the
  segment word and not to the offset:
  1. offset ≡ stub image offset (mod 16): stub 5 is at image `0x3C07`, so offset ≡ `7` (mod 16);
  2. the segment word is listed in the containing group's fixup table. This is the pattern the handler's
     eleven far calls show (see [por-farcall-resolution.md](por-farcall-resolution.md), item 8). It is a
     filter taken from those calls, not a proof.

Stage counts over all 4,076 `9A` bytes in GAME.OVR (current output):

| Stage | Count |
| --- | ---: |
| `9A` byte in GAME.OVR | 4,076 |
| inside a known group | 3,002 |
| segment word fixup-listed | 2,968 |
| offset ≡ 7 (mod 16) | 111 |
| decoded and reachable from its group's stubs | **45** |

The 45 survivors group into a few `seg:off` pairs: `00BA:0767` (9), `00BA:2637` (8), `03E0:0057` (7),
`03F1:0137` (7), `00BA:23B7` (4), and six singletons or pairs (`00B0:0057` 1, `00BA:2F57` 1,
`0464:15C7` 1, `0AF8:04F7` 2, `0AF8:0567` 1, `0AF8:0B57` 4). The `00BA:0767` pair is the handler's own
call site that the static far-call probe already found does not land on a stub under the zero-skew
model. **The 45 survivors are necessary-condition matches and are not callers.** They pass a
one-in-sixteen test, so their count is not evidence. Their zero-skew values are reported for
information and none hits stub 5.

(The earlier figures in this section, 41 survivors and 2,862 fixup-listed, were stale: the probe's
recorded output already read 45 before this change. The stage counts above are the current output.)

### 5. The fixup table and the neighbouring far call

- The group's 40 fixup words include `0x05F9`, four bytes before the owner. It is the segment word of
  the far call `9A 52 1B 64 04` at `0x5F6` (call `0464:1B52`), which is the last instruction of the
  wrapper before the owner. The fixup entry belongs to that outgoing call, not to a reference to
  `0x05FD`.
- No fixup entry equals `0x05FD`.

### 6. Indirect pointer and proc words

- Byte-pattern occurrences of the word `0x05FD` in GAME.OVR: 6 sites. Five lie in other groups' bodies
  and one lies outside every known group. **None lies in group 29's body.** These are byte-pattern
  matches only. The probe decode-checks group-29 hits, not theirs. Their bytes (for example
  `8b 46 fd 05 ff 49`) show the same straddle as the START hits below: a displacement byte followed by
  an immediate, which is not a table entry.
- In START.EXE: the stub 5 proc word (stub run) and four `mov ax,[bp-3]; add ax,0` straddles at
  `0x3F7F`, `0x3F99`, `0x3FB3`, `0x3FCD`. None is a table entry for group 29.
- No `CD 3F FD 05` stub-shaped occurrence exists outside stub 5.

Result: there is no pointer table in the pinned bytes that names `0x05FD`. The only proc-table entry
that names it is stub 5.

---

## Relocation

- Offsets in this format are not relocated. A proc word, a far-call offset and a near-call displacement
  are the values written in the bytes.
- Far-call **segment** words are link-time values. The loader fixes them, and the fixup table lists them.
  The probe does not know the loader's resident segment or the fixup delta, and it predicts no segment.
  The one place a segment appears is the zero-skew column, which is information only and is the model
  that [por-farcall-resolution.md](por-farcall-resolution.md) found to fit 2 of 11 calls.
- Therefore only delta-free tests are used for callers (§4).

---

## Observed load and predicted placement (kept separate)

### Observed group-29 load (runtime-quoted; not retail)

From [por-geo-run-capture-2026-11-17.md](por-geo-run-capture-2026-11-17.md), one DOSBox-X run:

- read of `0x120B` bytes at seek `0x2E8F7` into `33E7:0000`: matches the retail bytes (16 of 16);
- breakpoint `33E7:0E08` quoted by that run (the WALLDEF wrapper, stub 6), which is group-relative `0x0E08` under buffer `0`, file `0x2F6FF`
  (`owner_file_matches_capture_doc: true`);
- owner stop not observed; no GEO open or seek; no stop at any target.

These are what the run did. The probe prints them under `placement.observed_load` with `observed: true`.

### Predicted target placement (assumed; not observed)

The probe prints a **predicted** runtime CS:IP `33E7:05FD` for the WALLDEF target, which holds only if
the buffer-zero placement holds for the whole group. It is printed under
`placement.predicted_target_placement` with `observed: false` (and `predicted_is_observed: false` in
`runtime_quoted`). The buffer-zero placement is supported only by the 16-byte dump and by the owner
quote. The segment `0x33E7` is a run value and no retail byte depends on it.

---

## Diagnostics

- `descriptor-stub-run-not-fully-well-formed`: stub 7 trailer `0x27`. Exit `1`. **This is the only
  diagnostic on the retail bytes.**

The shared-row cross-check can add these, none of which fire on the retail bytes:

- `shared-scanner-row-absent`: `scan_all` lists no row at group 29's fileofs.
- `shared-scanner-row-ambiguous`: `scan_all` lists more than one row at that fileofs.
- `shared-scanner-row-disagrees-with-probe-parse`: a field of the shared row differs from the probe's own
  parse. The diagnostic names the fields and both values. The probe does not pick either side.

Pins matched; the install was unchanged.

---

## Unresolved edges

| Edge | Status | Reason |
| --- | --- | --- |
| group 29 as a VROOMM group | partial candidate | `scan_all` lists it only as a partial row (7 of 8); not accepted; not proven |
| caller -> stub 5 (START file `0x3E07`, proc `0x05FD`) | unresolved | no decoded near call into `0x05FD`; no far literal whose offset and segment reach stub 5 under the delta-free tests and a known segment |
| resident segment / fixup delta | unknown | not established by the bytes; no value predicted |
| stub 6 (`0x0E08`, the WALLDEF wrapper) callers | not probed | outside this task's question |
| stub 7 (`0x10C7`, trailer `0x27`) ownership | open | malformed; never an entry; may belong to another overlay |
| runtime entry at `33E7:05FD` | not observed | the recorded run stopped at title; no input route |
| WALLDEF selection (which opcode or ECL call requests group 29) | not identified | not in the handler or the dispatch map used here |

## Missing evidence, exact

1. **Target.** A decoded caller in the retail bytes: an E8/E9/`0F 8x`/EB/`7x` site in group 29 whose
   target is group-relative `0x05FD`, or a `9A` site whose offset is stub 5's image offset (`0x3C07` under
   the resident image, offset ≡ 7 mod 16) with a segment value tied to the resident image. Neither exists
   in what this probe can decode.
2. **Dispatch.** The route from a WALLDEF request to proc `0x05FD`: which opcode, ECL call or INT 3Fh
   stub sequence selects group 29 and stub 5. Not identified.
3. **Runtime.** A stop at `33E7:05FD` under the observed placement, with the entry bytes `55 89 E5 83 EC
   18` and the caller's return CS:IP read from the stack at entry (the far return is `[sp+2]:[sp+4]`
   at the entry of a `push bp` routine, as the capture aid's owner checks assume). This needs an
   in-game route that reaches the WALLDEF code path.
4. **Resident segment.** The START image's segment in that run, so that the caller segment words in the
   fixup tables can be given values.
5. **Stub 7.** The meaning of trailer `0x27`, to decide whether stub 7 is group 29's, and whether group
   29's descriptor is a complete overlay at all (the shared scanner's partial status is the scanner's
   judgement, not a proof).

---

## What is not claimed

- No call from any PoR routine to `0x2EEF4` is claimed. No far-call target is assigned.
- Group 29 is not claimed as an accepted VROOMM group. The shared scanner lists it as partial.
- No WALLDEF slot, 8X8D tile, or area is bound. `mappings: []`.
- The filename literal, the CoK/DoK rules, and GoldBox were not used as evidence. The GoldBox
  corpus was not read.
- The runtime segment `0x33E7` is not a retail value. The predicted `33E7:05FD` is not an observation.

## Tests

`tests/test_por_wall_group29_target_probe.py` (41 tests; 2 retail-gated).

- Synthetic (39): descriptor uniqueness and codesz mismatch; alignment for group 29 style (`+0x17`)
  and control style (`+0x16`); malformed trailer; descriptor not unique; stub edge and prologue; prologue
  mutation; proc off-by-one negative; same-number stub in another group not counted; near rel
  off-by-one, near call unreachable (byte hit, not decoded); far offset off-by-one; the fixup-listed
  requirement; the positive stub-call candidate; fixup equal and neighbour; operand word inside a
  far literal vs a table candidate; stub-run word classification; output flags; no absolute paths;
  determinism; refusals (unpinned, output inside install, missing file); source immutability; the
  runtime quote labelled; the observed-load / predicted-placement split and schema v2.
- Shared scanner row (synthetic): a partial row is integrated and reported as not accepted; a malformed
  slot is excluded from the prologue tally and does not change reachability; no shared row is a
  diagnostic; the cross-check accepts an agreeing row and flags a field disagreement (procs, validity)
  without choosing; ambiguous rows are a diagnostic; a partial row is never reported as accepted.
- Retail (2, gated on `OPENUA_POR_INSTALL`): pins; group-29 descriptor, both alignments and the
  control; stub 5 (`0x3E07`, `0x05FD`, `cd 3f fd 05 00`); stub 7 trailer; the prologue at `0x2EEF4`; the
  far call at `0x5F6`; the shared row is partial at `0x3DD7`, not accepted, and agrees with the probe;
  zero near and far hits; no fixup equal; neighbour `0x05F9`; zero group-body word hits; prologue tally
  `7 of 7`; decoded-reachable `1369`; diagnostic list; install unchanged across the run.

Run:

```sh
OPENUA_POR_INSTALL='G:\Games\Pool of Radiance\POOLRAD' python -m pytest tests/test_por_wall_group29_target_probe.py -q
```

Result on the retail install: 41 passed. Without the variable: 39 passed, 2 skipped.

No emulator, DOSBox, GameLink or codewheel was run. No file under `G:\Games` or GoldBox was written.
