# Pool of Radiance: WALLDEF -> 8X8D render path, static probe
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`. `mappings: []`. `events_emitted: 0`.**
**Answer: not-established.** The pinned retail bytes do not establish a path from a WALLDEF
record byte, or a wall slot, through dungeon rendering to an 8X8D DAX tile index. No set,
bank or relocation step is established either. No wall mapping is emitted.

`tools/por_wall_render_probe.py` reads the user-supplied retail DOS install read-only and
reports what the bytes show about the WALLDEF and 8X8D name literals, their layout owners,
their callers and pointer sites, and the 780/156 record-size immediates. It lists every edge
it cannot settle under `unresolved_edges`.

Related: [por-wall-candidates.md](por-wall-candidates.md) (raw-index reading and previews),
[por-index-relation.md](por-index-relation.md) (index readings, hypothesis-only),
[por-8x8d-blocks.md](por-8x8d-blocks.md) (the 8X8D format rule),
[por-loadpieces-handler.md](por-loadpieces-handler.md) (the GAME.OVR 0x37 handler),
[por-farcall-resolution.md](por-farcall-resolution.md) (overlay stubs, partly resolved),
[por-area-evidence.md](por-area-evidence.md) (the GEO load routine, owner by layout).

---

## Usage

```sh
# user-supplied install, read-only; output under data/ (git-ignored)
python tools/por_wall_render_probe.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-wall-render-probe/retail

# focused test; the retail anchor runs only when the variable names the install
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_wall_render_probe.py -q
```

Outputs in `OUT`: `por_wall_render_probe.json` (schema `openua.por-wall-render-probe`,
version 1) and `por_wall_render_probe_report.md`. Stdlib-only, plus the existing PoR helpers
(`por_farcall_resolve`, `por_loadpieces_handler`, `por_map`, `por_convert`). It refuses a
`GAME.OVR` or `START.EXE` that does not match its pin, and any archive that does not match its
pin, unless `--allow-unpinned` is given; that flag marks the output as not retail evidence. It
refuses an output folder inside the install. Output is deterministic, with no timestamps and no
absolute paths.

Exit codes: `0` every pin matched, every archive parsed, every scan completed; `1` output
written with a diagnostic (a pin, archive or decode problem); `2` named refusal.

---

## Pinned sources

Hashes were taken before and after the retail run; every file was unchanged (`source_unchanged`).

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |
| `WALLDEF1.DAX` .. `WALLDEF8.DAX` | 2147, 4044, 4289, 4956, 2121, 3492, 3176, 4998 | pinned in the tool (`WALLDEF_PINS`) |
| `8X8D1.DAX` .. `8X8D8.DAX` | 9711, 12190, 12967, 14343, 5847, 10285, 9820, 14510 | pinned in the tool (`X8D_PINS`); the 8X8D hashes match [por-8x8d-blocks.md](por-8x8d-blocks.md) |

All 16 archives and both executables matched their pins on the retail run.

**Record size from the TOC, not from the constant.** All 38 WALLDEF blocks have a raw size that
is a multiple of 780 (`WALLDEF1` blocks 1, 3, 5 are one record each; `WALLDEF3` block 0 is three
records). Every 8X8D block in `8X8D2`..`8X8D8` has raw size 2,257 (`17 + 70*32`). In `8X8D1`,
three blocks differ: raw 1,416 (the unsupported block 201 in por-8x8d-blocks.md), 1,009 (31 items,
block 202) and 1,457 (45 items, block 203). The other `8X8D1` blocks are 2,257.

---

## What the retail bytes establish

Numbers are from `data/work/por-wall-render-probe/retail/por_wall_render_probe.json`.

### 1. The name literals

Every case-insensitive `WALLDEF` or `8X8D` occurrence was scanned at every byte offset.

| File | Offset of length byte | Bytes (hex) | Text | Piece | Tail |
| --- | --- | --- | --- | --- | --- |
| `GAME.OVR` | `0x2F6AB` | `07` `57 41 4C 4C 44 45 46` | `WALLDEF` | Pascal | `04 2E 64 61 78` (`.dax`) |
| `GAME.OVR` | `0x32255` | `04` `38 78 38 64` | `8x8d` | Pascal | none; followed by `13` `Unable to ...` |
| `START.EXE` | `0x723A` | `05` `38 58 38 64 31` | `8X8d1` | Pascal | `04 .dax` |

- `GAME.OVR`: 3 case-insensitive occurrences of `WALLDEF` or `8X8D` (with an optional digit).
  Two are Pascal pieces (`0x2F6AB` and `0x32255`). The third is a bare `8x8D` at `0x3226A`
  with no length byte before it, so it is not a piece and no owner is sought for it.
- `START.EXE`: 1 occurrence, the Pascal piece `8X8d1` with the `.dax` tail.
- No `WALLDEF` occurrence exists in `START.EXE`. The `8X8` bytes at `GAME.OVR` `0x1DF81` are not
  an `8X8D` match and are not counted.
- The `8x8d` piece carries no digit and no extension. The digit and extension are not in the
  literal, so the file name is assembled at run time. Which digit is chosen is not established.

### 2. Layout owners (candidates, not references)

The owner is the procedure whose first `ret`/`retf` ends exactly at the literal's length byte,
found by a decoded walk from each prologue (`55 89 e5` or `55 8b ec`) in the 0x2000 bytes before
it. Each walk is capped at 4,000 instructions.

- **`WALLDEF` at `0x2F6AB`: layout-unique owner `0x2EEF4`.** The owner is 827 decoded
  instructions, ends in `retf 6` at `0x2F6A8` (bytes `ca 06 00`, preceded by `89 ec 5d`), and
  has 39 near calls out and no far calls out. Of the 33 prologues in the window, 12 walks
  reach the literal on an instruction boundary; 21 meet a decode error before it; no other
  prologue has its first return at the literal.
- **`8x8d` at `0x32255`: no layout match.** No prologue's first ret/retf ends at the literal.
  Of 33 prologues, none reaches the length byte on an instruction boundary in an unstopped
  sweep, and all 33 meet a decode error before it. The region is not decodable as code from
  any prologue in the window, so no owner is claimed.
- **`8X8d1` at `0x723A` in `START.EXE`: layout-unique owner `0x7180`.** The owner is 89
  instructions, ends in `retf 12` at `0x7237` (bytes `ca 0c 00`), and has 3 near calls out
  and 1 far call out. It has no CS-relative pointer operand and no argument compare.

The owner of `WALLDEF` is 827 instructions long. Earlier versions of
`tools/por_area_evidence.py` capped owner walks at 800 instructions and missed it. The current
tool uses `MAX_WALK = PROLOGUE_WINDOW` (`0x2000`), and its retail anchor verifies this layout
candidate. The larger bound changes this owner result only; it does not establish a reference
to the `WALLDEF` literal or a wall-art binding.

### 3. Callers and pointer sites

- **Near calls (`E8`) to `0x2EEF4`:** none. **Far calls (`9A`) with offset `0x2EEF4`:** none.
- **Near calls to `0x7180` in `START.EXE`:** 4, at `0x7DC0`, `0x7DD6`, `0x7F57`, `0x7F71`; each
  site is decode-checked as a `call`. Their callers are not traced.
- **Pointer sites** (`mov r16,imm16` (B8+r) immediately followed by `push cs`, with the immediate
  equal to the literal offset):
  - zero-base model (CS offset = file offset): 0 hits for `WALLDEF` at `0x2F6AB` (length byte and
    text), 0 hits for `8X8d1`.
  - overlay-group model for `GAME.OVR`: `0x2F6AB` lies in no recognised VROOMM group. None of the
    19 groups from `por_farcall_resolve.scan_groups` covers it (the group at `0x27018` ends at
    `0x2A7CD`). The scan is partial, so an unrecognised covering group may exist. Status: `uncovered`.
  - START.EXE resident model: the CS segment (`CS=0xF72`, image base `0x200`) starts at file
    offset `0xF920`. The literal at `0x723A` lies below it, so it is not in the resident code
    segment. Status: `not-in-cs-segment`.

### 4. The 780/156 record-size immediates

A `mov r16,imm16` with immediate 780 (`0x030C`) or 156 (`0x009C`) was scanned in both files. 19
sites are in `GAME.OVR` and none in `START.EXE`. Each site was classified against the owner walk:

- 6 sites lie inside the owner's address range but are not on an instruction boundary of its
  walk. Example: `0x2F197` (`bc 0c 03`) begins one byte inside `a1 bc 0c` (`mov ax,[0x0cbc]`) at
  `0x2F196`, so that byte-pattern hit is a false positive.
- 13 sites lie outside the owner's range (`0x14DB6` .. `0x2AC20` and `0x2EBA6`..`0x2EBD7` before
  it; `0x2F77E` .. `0x2F8E9` after its literal).

No site is shown to index a WALLDEF record. The stride scan is byte-pattern based, and only the
site itself was decode-checked.

### 5. Coverage statement

The ret-stopped owner test and the unstopped sweep differ. For `WALLDEF`, 21 of 33 prologues
meet an unsupported opcode before the literal when the walk does not stop at returns, so the
region is only partly decodable from these starts. The probe reports this in `sweep_reach`
rather than treating any walk as complete.

---

## What the bytes do not establish

- Which procedure reads the `WALLDEF` or `8X8D` archive, and by which call path (near, far,
  or the INT 3Fh stub route in [por-int3f-handler.md](por-int3f-handler.md)).
- Which WALLDEF block, record or wall slot a dungeon cell selects.
- Which 8X8D block or bank a cell draws, or which set (1..3 in the CoK research) applies.
- Whether any set offset or relocation is applied, or what constant it uses.
- How the 5 x 156 facet rows are read, drawn or indexed.
- The digit appended to `8x8d` and `8X8d1` at run time.
- Whether the owner at `0x2EEF4` runs at all for a dungeon cell.

The 780 and 156 constants and the set arithmetic in [por-index-relation.md](por-index-relation.md)
come from the GoldBox research. They are used here only as candidate immediates and as the record
size the TOC confirms. No renderer rule is taken from CoK, DoK, or Greybox.

---

## Unresolved edges

| Edge | Status | Reason |
| --- | --- | --- |
| literal -> owner, `WALLDEF` `0x2F6AB` | layout-unique (`0x2EEF4`) | layout candidate only; no reference from its body is shown |
| callers -> owner `0x2EEF4` | none found | no near E8 and no far 9A candidate |
| pointer -> `WALLDEF` `0x2F6AB` | zero-base 0 hits; group uncovered | no CS-relative pointer under the stated models |
| literal -> owner, `8x8d` `0x32255` | no-layout-match | no prologue's first ret ends at the literal; region not decodable from prologues |
| literal -> owner, `8X8d1` `0x723A` | layout-unique (`0x7180`) | layout candidate; 4 near callers; no CS pointer in the owner |
| pointer -> `8X8d1` `0x723A` | not-in-cs-segment | the literal is below the resident CS segment |
| record stride 780/156 (`GAME.OVR`) | 19 candidates | 6 misaligned in owner range, 13 outside; none shown to index a record |
| set / bank / relocation | unresolved | no set argument or `symbol_set_fix` constant established for PoR |
| facet render path | unresolved | no renderer procedure identified in the probed bytes |

---

## Next evidence needed

1. **The overlay descriptor for the code around `0x2EEF4`.** `scan_groups` does not recognise a
   group covering `0x2F6AB`. A descriptor parse of the `START.EXE` headers for the `0x27018`..`0x2F6AB`
   span would give a group base, and then the group-base pointer model could be tested.
2. **A decoded caller of `0x2EEF4`.** Either a far call from another overlay with its segment
   resolved, or a runtime CS:IP breakpoint on entry to `0x2EEF4` during a dungeon load. Neither
   was taken here.
3. **The `8x8d` region.** Every prologue walk meets an unsupported opcode before `0x32255`. The
   bytes around it need a check for data inside a code region, and the run-time digit needs a
   capture of the file-name assembly.
4. **A whole-region linear sweep** for the 780/156 stride immediates, with each site checked for
   a boundary, before any site is taken as a record index.
5. Only after 1 to 4 agree, a DOS capture of a known WALLDEF cell's tile. Until then no WALLDEF
   slot may be bound to an 8X8D tile.

---

## What was not done

- No DOSBox, GameLink or codewheel step, and no runtime capture. Retail files were read only.
- No GoldBox file was read or written; CoK, DoK and Greybox were not used as PoR evidence.
- No mapping, preview, module or event output. `mappings` is empty and `events_emitted` is 0.

## Tests

`tests/test_por_wall_render_probe.py` (24 tests). Synthetic fixtures cover the Pascal name
literal and bare occurrences, the layout owner (unique, ambiguous, walk-cap refusal, and a
mutation where the return moves away from the literal), the owner's argument compare and `retf`
width, the sweep-reach counts, near and far callers, the zero-base pointer model with an
off-by-one negative and a missing `push cs` negative, the START.EXE CS-relative model (in and
out of segment), the 780 stride with a 1036 neighbour negative, the classification counts, output
flags, determinism, refusals (unpinned, output inside the install, missing archive), and source
immutability. The retail anchor runs only with `OPENUA_POR_INSTALL` set and checks the pins, the
owners and their counts, the zero pointer hits, the `not-in-cs-segment` result, the stride classes
and source immutability.

```sh
OPENUA_POR_INSTALL='G:\Games\Pool of Radiance\POOLRAD' python -m pytest tests/test_por_wall_render_probe.py -q
```
