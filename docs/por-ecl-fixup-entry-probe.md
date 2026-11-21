# Pool of Radiance: caller/entry path into START 0xA97E, and ES at the store 0xAC7B
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`, `mappings: []`, no events.** `tools/por_ecl_fixup_entry_probe.py`
reads the pinned retail `START.EXE` and `GAME.OVR` read-only. It asks whether the bytes establish (a) the caller or
entry path into the overlay fixup loader at START file `0xA97E`, and (b) the value of ES at the sole DS-direct store
`mov [0x4422],es` at file `0xAC7B`. It builds on [por-ecl-fixup-probe.md](por-ecl-fixup-probe.md), which found the
fixup loop and the delta's form, `DI = word[DS:0x4422] + 0x10`.

Every file offset below is a START.EXE file offset (MZ image base `0x200`) unless marked `GAME.OVR`. Runtime facts
(PSP `0x0814`, load segment `0x0824`, the `12C6` and `131C` window placements) are **quoted** from earlier runtime
capture, not derived from the bytes.

---

## Answer

| Question | Answer | Basis |
| --- | --- | --- |
| Do the bytes show a caller path into `0xA97E`? | **Partly.** The chain's sites are byte-exact: the INT 3Fh vector install at `0xA7CB..0xA7F3`, the handler `0xA9FC`, the near calls to helper `0xAA4E` at `0xAA19` and `0xAA2A`, and `callf [0x8504]` at `0xAAC0`, whose pointer is `(0x0268, CS)`. The last hop is **not established**: the pointer's segment origin is quoted (window `12C6:0000 = file 0xA716`), and under any contiguous load the pointer offset cannot address the loader (see the residue law). The install routine's own entry, and whoever raises INT 3Fh, are not closed in the bytes. | Named sites, pointer edges, closures, residue law |
| What is ES at `0xAC7B`? | **Not established.** ES at the store equals ES on entry to the routine at `0xAC76`: no byte between them writes ES. That entry has **no byte-level caller** (the only far literal that reaches it under the window is the stub at `0x206`, which nothing calls). | Byte scan of `0xAC76..0xAC7A`; edges into `0xAC76` |
| Is `0x0824` (ES = PSP `0x0814`, plus `0x10`) the delta? | **Hypothesis only, not promoted.** The bytes give ES = `D = L + [CS:0x0C]` after the entry copy, and no byte path restores PSP into ES before routine B. | Entry bytes `0xF932..0xF957` |
| Is the delta value established? | **No.** `delta_value_established` is `false` (exit code `1`). | Verdict |

The question is answered **in part**. The byte chain shape is real and is recorded; the placement that would turn its
pointer into a file offset, and the caller of routine B, are not in START.EXE.

---

## Verdict fields (retail run)

From `data/work/por-ecl-fixup-entry-probe/retail/por_ecl_fixup_entry_probe.json` (exit `1`):

- `int3f_chain_sites_bytes_ok`: true (all chain sites match their pinned bytes)
- `b_store_is_sole_ds_direct_store_4422`: true (one decoded store, `0xAC7B`)
- `loader_reached_from_handler_under_WINDOW_quoted`: true
- `loader_reached_from_handler_under_CONTIG`: false
- `residue_law_consistent_for_chain`: false
- `loader_target_established_by_bytes`: false
- `loader_callers_established`: false
- `install_store_reached_from_roots`: false
- `b_entry_edge_sources`: `[0x206]`; `b_entry_edge_sources_closed_from_roots`: false
- `stub_206_has_byte_caller`: false
- `es_at_store_equals_es_at_routine_entry`: true
- `es_at_b_store_established`: false; `es_value_established`: false; `delta_value_established`: false

---

## Named sites (bytes checked)

Each row is an exact file offset and its pinned bytes. Every row matched on the retail run.

| Site | Offset | Bytes | Role |
| --- | ---: | --- | --- |
| loader pre-ret | `0xA97D` | `c3` | ends the routine before the loader |
| loader entry | `0xA97E` | `8b dc` | `mov bx,sp` |
| loader ES arg | `0xA980` | `36 8e 47 04` | `ss: mov es,[bx+4]`, the pushed ES |
| handler | `0xA9FC` | `55 8b ec 50 53` | INT 3Fh handler (push bp, mov bp,sp, ...) |
| handler `les` | `0xAA0D` | `c4 5e 02` | `les bx,[bp+2]`: ES = INT frame CS, BX = IP |
| call H (a) | `0xAA19` | `e8 32 00` | near call to `0xAA4E` |
| call H (b) | `0xAA2A` | `e8 21 00` | near call to `0xAA4E` |
| H entry | `0xAA4E` | `ff 06 e0 43` | `inc [0x43E0]` |
| H push ES frame | `0xAA67` | `06` | `push es` (saved for the loop) |
| H pop ES | `0xAAB6` | `07` | `pop es` (restores it) |
| H push ES arg | `0xAABE..0xAABF` | `06 06` | two `push es`: the loader argument |
| H callf | `0xAAC0` | `ff 1e 04 85` | `callf [0x8504]` |
| default dispatch | `0xAA40` | `ff 1e f0 43` | `callf [0x43F0]` (default target `0x02E5`, a `retf`) |
| install: pointer off | `0xA7CB` | `c7 06 04 85 68 02` | `mov [0x8504],0x0268` |
| install: pointer seg | `0xA7D1` | `8c 0e 06 85` | `mov [0x8506],cs` |
| install: default off | `0xA7DE` | `c7 06 f0 43 e5 02` | `mov [0x43F0],0x02E5`, only if `[0x43F0]\|[0x43F2] == 0` (`0xA7D5`) |
| install: default seg | `0xA7E4` | `8c 0e f2 43` | `mov [0x43F2],cs` |
| install: vector DX | `0xA7E9` | `ba e6 02` | `mov dx,0x02E6` |
| install: INT 21h | `0xA7EE` | `b8 3f 25 cd 21` | `mov ax,253Fh ; int 21h` (set vector 3Fh to DS:DX) |
| routine B pre-ret | `0xAC74` | `c3` | ret before B |
| routine B entry | `0xAC76` | `ba 7c 0c 8e da` | `mov dx,0C7Ch ; mov ds,dx` |
| **the store** | **`0xAC7B`** | **`8c 06 22 44`** | **`mov [0x4422],es`** |
| B pointer off | `0xACAD` | `c7 06 14 44 a9 00` | `mov [0x4414],0x00A9` |
| B pointer seg | `0xACB3` | `8c 0e 16 44` | `mov [0x4416],cs` |
| entry | `0xF932` | `8c c0 05 10 00` | `mov ax,es ; add ax,0x10` (CS:IP `0F72:0012`) |
| tail `bx = 0` | `0xFA15` | `bb 00 00` | `mov bx,0` before the far jump |
| tail far jump | `0xFA1E` | `2e ff 2f` | `cs: jmpf [bx]` (see the tail anomaly) |
| stub | `0x206` | `9a 00 00 f8 0a` | `call 0AF8:0000` (START image) |
| ECL call (GAME.OVR) | `GAME.OVR 0xE63B` | `9a 3f 02 f8 0a` | `call 0AF8:023F` (from the fixup probe) |

Each named site was also checked for an instruction boundary in the linear sweep, with one exception: **`0xAC76` is not a
sweep boundary.** The sweep decodes `0xAC75` (byte `00`) as the start of a 4-byte instruction that spans `0xAC76`. So
routine B's start is a convention (a `ret` at `0xAC74`, then one pad byte), not a decoded boundary.

---

## The residue law (the blocking evidence)

For a paragraph-aligned, contiguous DOS load of the image (the image starts at file `0x200` and loads at `PSP+0x10`), a
code address `seg:off` sits at file offset `F` with **`F mod 16 == off mod 16`**, whatever `seg` is: the load segment
cancels out. This needs no runtime value. The entry `0F72:0012` (file `0xF932`) satisfies it, as a control.

| Pointer | Offset | Offset mod 16 | Window file target | Target mod 16 | Consistent |
| --- | ---: | ---: | ---: | ---: | --- |
| entry `CS:IP` (control) | `0x0012` | 2 | `0xF932` | 2 | yes |
| loader, `[0x8504]` | `0x0268` | 8 | `0xA97E` | **E** | **no** |
| default dispatch, `[0x43F0]` | `0x02E5` | 5 | `0xA9FB` | **B** | **no** |
| second pointer, `[0x4414]` | `0x00A9` | 9 | `0xAD1F` | **F** | **no** |
| INT 3Fh vector, `DX` | `0x02E6` | 6 | `0xA9FC` | **C** | **no** |

So no contiguous origin makes the program's own pointers address the code they name. The window placements
(`12C6:0000 = 0xA716`, `131C:0000 = 0xAC76`) are consistent with each other (the two origins differ by `0x560` bytes,
matching the file), but they imply a memory displacement of **`0x50A` bytes** from the contiguous image (the contiguous
origin of file `0xA716` would be `0x8040 + 0xA716 = 0x12756`, not `0x12C60`). `0x50A` is not a multiple of 16, so it
**cannot be a segment-origin choice**. It must be either a displacement of the head in memory that no byte in START.EXE
describes (the only in-image copy moves the tail, in whole paragraphs), or a mis-attributed window. The fixup probe
called this "unexplained 0x50A"; this probe narrows it: a non-paragraph displacement of the head, or a wrong window.
Settling it takes a runtime read (below).

The window also has structural support from the bytes alone: the loader at `0xA97E` follows a `ret`, the handler at
`0xA9FC` is a prologue, and `0xAEB5` (the ECL literal under the window) is a prologue. That is suggestive, and it does not
rescue the residue law.

---

## Edges into the targets

Near edges come from the decoded sweep, plus a raw `E8`/`E9`/`EB` pattern at every offset (candidates only). Far
literals are every `9A` byte pattern in the image.

| Target | Near (decoded) | Near (raw) | Far literal, CONTIG | Far literal, WINDOW |
| --- | ---: | ---: | ---: | ---: |
| loader `0xA97E` | 0 | 0 | 0 | 0 |
| handler `0xA9FC` | 0 | 0 | 0 | 0 |
| H `0xAA4E` | 2 (`0xAA19`, `0xAA2A`) | 2 | 0 | 0 |
| routine B `0xAC76` | 0 | 0 | 0 | 1 (the stub `0x206`) |
| store `0xAC7B` | 0 | 0 | 0 | 0 |
| stub `0x206` | 0 | 0 | 0 | 0 |

Far literals in the image: 567 (553 at a sweep boundary). GAME.OVR has 4,076 `9A` byte-pattern hits; they are
overlay-relative (their seg words are changed by the overlay fixup delta, which is not in the bytes), so they give no
START target. Checked by hand under three models (link-time `0x200 + seg*16 + off`, direct with `L = 0x0824`, and the
quoted window), no GAME.OVR literal lands on `0xA97E`, `0xAC76`, `0xAC7B`, `0x206`, `0xA9FC` or `0xAA4E`.

The **only** far literal that reaches routine B is the stub at `0x206` (`0AF8:0000`), under the window. Under CONTIG
that literal goes to `0xB180`, which is not routine B. **No byte calls the stub** (no near call to `0x206`, no literal
`9A 06 00 00 00` or `9A 06 00 24 08`, in START or GAME.OVR).

---

## Closures (bounded direct flow)

Each closure follows sequential code, both arms of conditional branches, near calls, and only the named far or
indirect edges of its model. It stops at `ret`/`retf`.

| Root | Model | Visited | Loader in | B entry in | Indirect not followed |
| --- | --- | ---: | --- | --- | ---: |
| MZ entry `0xF932` | CONTIG / WINDOW | 18 | no | no | 0 |
| copy tail `0xF958` | CONTIG / WINDOW | 106 | no | no | 1 (`cs: jmpf [bx]`, `0xFA1E`) |
| INT 3Fh handler `0xA9FC` | CONTIG | 284 | no | no | 3 |
| INT 3Fh handler `0xA9FC` | WINDOW (quoted) | 464 | **yes** | no | 1 |
| H `0xAA4E` | CONTIG | 242 | no | no | 2 |
| H `0xAA4E` | WINDOW (quoted) | 421 | **yes** | no | 1 |
| routine B `0xAC76` | CONTIG / WINDOW | 175 | no | (its own entry) | 1 |

The loader is reached **only** through the window's quoted `[0x8504]` edge. The MZ entry and the copied tail do not reach
the head by direct flow at all: the tail's only exit is `cs: jmpf [bx]` at `0xFA1E`, with `BX = 0`.

The install store `0xA7CB` is **not** visited from any root's direct flow (under either model). So the INT 3Fh vector
install, and with it the handler path, is not closed from the entry in the bytes.

---

## Startup self-relocation, and VROOMM overlay loading (kept apart)

**Startup self-relocation** (once, at entry, before any INT 3Fh):

- `0xF932 mov ax,es ; add ax,0x10` gives `AX = L` (PSP `+0x10`, PSP from the DOS entry convention, not in the bytes).
- `0xF939 mov [0x0004],ax` stores `L`, which the relocation pass uses as `BX`.
- `0xF93C add ax,[0x000C] ; 0xF940 mov es,ax` gives `ES = D = L + 0x10BF` (the dst word `0x10BF` is at `CS:0x0C`).
- `0xF94C rep movsb` copies `CS:[0x0006] = 0x05AF` bytes (the file tail, `0xF920..0xFECE`) to `D:0`.
- `0xF9B0` is the relocation pass: it adds `BX = L` to each listed word. The table is at file `0xFA4D` (`CS:0x012D`).
  Of its first 512 words, **69 are the seg field of a `9A` literal** (word − 3 is `9A`); the table's terminator was not
  reached within 512 words, and the rest are not classified. The table does list the stub's seg field (image `0x9`,
  file `0x209`), so the stub's seg becomes `0AF8 + L = 0x131C` at runtime. Code bytes are not moved.
- `0xF958 retf` to `D:0x38`.

**VROOMM overlay loading** (per load, from the overlay stubs in GAME.OVR):

- Trigger: INT 3Fh. The vector is set at `0xA7EE` (`int 21h`, `AX=253Fh`) to `CS:0x02E6` (the handler, window).
- The handler `0xA9FC` saves ES in the frame: `les bx,[bp+2]` at `0xAA0D` loads ES from the INT frame's CS (runtime),
  and calls helper `H` at `0xAA4E` (near, at `0xAA19` or `0xAA2A`).
- `H` runs the loop and then `callf [0x8504]` at `0xAAC0`, pushing ES twice first. That is the loader at `0xA97E`, which
  takes the pushed ES as its argument (`ss: mov es,[bx+4]`) and applies `DI = word[0x4422] + 0x10` to the overlay's
  fixup words.

The two are different: the relocation edits the head's literal segs once, before any INT 3Fh. The loader's delta edits the
overlay's fixup words on every overlay load.

---

## ES at the store, and at the loader

- **The store `0xAC7B`.** ES at the store equals ES on entry to the routine at `0xAC76`: the bytes between them are
  `mov dx,0C7Ch` (`ba 7c 0c`), `mov ds,dx` (`8e da`), and the store. No ES write. The entry's ES is **not in the bytes**.
- **Entry to routine B.** No byte-level caller (see Edges). The window's only edge is the uncalled stub at `0x206`.
  So ES at the store is not established. Its source is a caller that the bytes do not contain.
- **The loader's ES argument.** `les bx,[bp+2]` at `0xAA0D` sets ES from the INT frame's CS. H pushes that ES at `0xAA67`,
  restores it with `pop es` at `0xAAB6`, pushes it twice at `0xAABE..0xAABF`, and `callf [0x8504]`. The loader's ES is
  therefore the INT caller's CS (runtime). This is the loader's buffer argument, **not** the value of `[0x4422]`.
  Assumption: the loop between `0xAA67` and `0xAAB6` is stack-balanced (its near calls are not analysed).
- **The copy's ES.** After `0xF940`, ES = `D = L + 0x10BF` (the entry's ES is the PSP only before that). The tail changes ES
  again (`8e c0` at `0xF9F1`, `0xF9FA`, and others), but the tail's only exit is the unresolved `jmpf`.

**The `0x0824` candidate.** The delta `0x0824` needs ES = PSP `0x0814` at the store. The bytes give `ES = D` after the
copy and no path that restores PSP. It is recorded as a hypothesis only (`status: hypothesis-only`, `promoted: false`).

---

## The tail anomaly (not used)

`0xFA15 mov bx,0 ; 0xFA1E cs: jmpf [bx]` reads the far pointer at `CS:0000`. The copy's first dword is `06 00 00 00`,
which as `off:seg` is `0000:0006`. That does not look like a valid jump target. The relocation pass changes only head
words, so the tail's own dword is not relocated by it. The exit is recorded as an anomaly and is not followed. It is
outside this question, and it needs its own runtime look.

---

## Scan coverage

- Linear sweep from `0x200`: 27,526 instructions; 64,043 of 64,719 image bytes lie inside decoded instructions. The sweep
  crosses data tables, so instruction-level results are used only at the named sites, which are byte-checked.
- Far literals: every offset in the image (byte pattern), 567 hits. GAME.OVR: 4,076 hits, overlay-relative.
- Near edges: decoded sweep, plus raw `E8`/`E9`/`EB` at every offset (candidates, not proof).
- DS-direct `0x4422`: decoded, one store (`0xAC7B`) and six reads (`0xA814`, `0xA847`, `0xA989`, `0xAD8A`, `0xC34C`,
  `0xC388`). The raw pattern `22 44` occurs seven times, which matches the seven decoded accesses.
- **Not searched:** stores through pointer registers (for example `mov [bx],..` into `0x4422`), writes by DOS, the overlay's
  own control flow beyond the ECL literal, and near calls from GAME.OVR (an overlay cannot target a START near label).

---

## Assumptions

1. The DOS EXE loader places the image paragraph-aligned at `PSP+0x10`. The residue law depends on this, not on the value
   of the load segment. `PSP 0x0814` and load segment `0x0824` are quoted from runtime capture.
2. WINDOW origins (`12C6:0000 = 0xA716`, `131C:0000 = 0xAC76`) are quoted. They are used only as a named model, never as
   bytes.
3. The INT 3Fh vector is the DOS AH=25h install at `0xA7EE`, with `DS = CS` (`push cs ; pop ds`) and `DX = 0x02E6`.
4. The loop between `0xAA67` and `0xAAB6` is stack-balanced.
5. DOS INT 21h preserves ES across the install (DOS convention, not checked in the bytes).
6. A `ret` at `0xAC74`, then one pad byte, marks routine B's start by convention. It is not a sweep boundary.

---

## Still needed (runtime, not static)

1. **The INT 3Fh vector** at IVT `0000:00FC/00FE` after the install, and the bytes at that `CS:IP`. This settles the
   handler's placement, and so whether the window is right or the head is displaced.
2. **The head's placement:** the bytes at the memory address of file `0xA9FC` (the contiguous address is
   `0x8040 + 0xA9FC = 0x12A3C`; the window address is `0x12F46`). If the handler bytes are at `0x12F46`, the head is
   displaced by `0x50A`.
3. **ES at the store `0xAC7B`**, and the caller's `CS:IP` at its first execution (a debugger stop, with the stack).
4. **Whether the stub `0x206` is ever executed**, and its caller.
5. **The install routine's own caller** (the routine containing `0xA7CB`), and whether it runs before any INT 3Fh.

None of these is run here. Each is a read on a scratch copy of the install, under the runtime-capture rules.

---

## Not established

- The segment origin of routine A and of routine B, and therefore the loader's file position from the pointer.
- Any entry edge into routine B at `0xAC76`, and so ES at the store `0xAC7B`.
- Who raises INT 3Fh at run time, and the install routine's caller.
- The value of the delta: `[DS:0x4422]` = ES at `0xAC7B`, which is not in the bytes.
- The tail's `jmpf [bx]` exit.

---

## Tests

`tests/test_por_ecl_fixup_entry_probe.py`: a synthetic `START.EXE` and `GAME.OVR` at the retail size and offsets, with
the chain's bytes at the named sites and nops elsewhere. The suite covers named-site checks, pointer offsets read from the
bytes, the residue-law helper, near and far edges, closures under each model, the B-edge closure, ES writes and the
loader's ES argument, the PSP hypothesis, verdict discipline, empty mappings and no events, determinism and path-free
output, refusals, and one retail-gated test. The retail test pins both files' sizes and hashes, and checks that the
install files are unchanged by the run (hash and mtime).

```text
OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" tools/.venv/Scripts/python.exe -m pytest -q tests/test_por_ecl_fixup_entry_probe.py
  -> 27 passed (retail test included)
```

## Reproduce

```sh
python3 tools/por_ecl_fixup_entry_probe.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-ecl-fixup-entry-probe/retail
```

Outputs: `por_ecl_fixup_entry_probe.json` (schema `openua.por-ecl-fixup-entry-probe` v1, `playable: false`,
`mappings: []`) and `por_ecl_fixup_entry_probe_report.md`. Stdlib-only. It reuses `por_farcall_resolve.py` (pins),
`por_loadpieces_handler.py` (the 8086 decoder), `por_ecl_fixup_probe.py` (the linear sweep and DS-direct accesses,
read-only) and `por_convert.py` (output-location checks). Exit `0` only if the ES at the store and the delta value are both
established (never today), `1` if the question is open (the expected result), `2` for a named refusal.
