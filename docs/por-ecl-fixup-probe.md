# Pool of Radiance overlay-fixup applier: a fixup-table loop is in START.EXE; its delta value is not established
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`.** `tools/por_ecl_fixup_probe.py` reads the pinned retail
`GAME.OVR` and `START.EXE` read-only. It asks whether PoR's own code adds a delta to the segment words that the
overlay fixup table names, and in particular the word at `GAME.OVR:0x0E63E` (the literal `0x0AF8` in the ECL far call
`9A 3F 02 F8 0A` at `0x0E63B`). It also records the START entry's self-relocation, which is a different mechanism.

Companion to [por-ecl-target-probe.md](por-ecl-target-probe.md) (the far target and its conditional lead),
[por-int3f-runtime-capture.md](por-int3f-runtime-capture.md) and [por-int3f-live-dispatch.md](por-int3f-live-dispatch.md)
(the runtime facts quoted here). No GoldBox, install, DOSBox or GameLink activity; nothing under `data/work/por-geo-run`.

---

## Verdict

| Question | Answer | Basis |
| --- | --- | --- |
| Does PoR code contain a loop that adds a delta to words listed in an overlay fixup table? | **Yes, by bytes.** `lodsw ; mov bx,ax ; add es:[bx],di ; loop` at START `0xA9E8..0xA9EE`, reading `fixupsz/2` words after the overlay code | Bytes; the DOS read sequence and count check before it |
| Is `0x0E63E` listed in that table? | **Yes.** Overlay `0xE5D3`, rel `0x6B`, the table is 55 words at `0xEBED..0xEC5B`; the offset word `0x0E63C` (rel `0x69`) is not listed | GAME.OVR bytes via `frs.scan_groups` / `fixup_table` |
| What is the delta? | **`DI = word[DS:0x4422] + 0x10`** (bytes-level chain). The value of `word[DS:0x4422]` is **not established** | Chain: `mov di,[4422]` at `0xA989`, `add di,0x10` at `0xA98D`, no other DI write in the straight-line region |
| Is `[DS:0x4422]` written by any other code? | **Only once**, among DS-direct accesses: `mov [0x4422],es` at `0xAC7B` (routine B's window, live `131C:0005`). ES there is the caller's, not in the bytes. Writes through a pointer register are not searched | Raw search for the displacement `22 44`; decoded writers |
| Is the value `0x0824`? | **Not established.** It is `0x0824` only if ES at `0xAC7B` is the PSP `0x0814` (then `+0x10` gives the load segment). No runtime observation of ES or `[0x4422]` exists | Conditional candidate, not promoted |
| Is the loader's caller established? | **No.** Its closure from the MZ entry and from the INT 3Fh handler does not reach it. No far-call literal encodes it under the routine-A window (byte check) | Closures; byte-pattern check, which is not reachability |
| Does the START entry self-relocate with `0x0824`? | **Yes, by bytes**: the entry stores `ES+0x10` at `DS:0004`, copies the file tail to `D = 0x0824 + CS:[0x0C]`, and the copy runs a segment-grouped `add es:[di],bx` loop with `BX = [0x0004]`. This is START's own image, **not** the GAME.OVR fixup table | Entry bytes; loop at file `0xF9B0..0xF9EE` (copy `CS0:0x90`) |

`delta_value_established` is **false**, so the tool exits `1`. The question is answered in part: the applier and the
delta's form are found; its value is open.

---

## Pinned inputs (read-only)

| File | Size | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |

Both matched on the retail run. The tool refuses unpinned files unless `--allow-unpinned` is given, which marks the
output as not evidence.

---

## Three conventions, kept apart

- **MZ relocations.** START's header reports `nreloc = 0`. No MZ relocation is applied to anything here. GAME.OVR is not
  an MZ image.
- **Overlay fixup entries.** The 16-bit words in the FBOV table after an overlay's code (`fileofs + codesz`), each naming a
  code word that holds a segment value. The table is sorted (`0` descents). Entries are overlay-relative offsets.
- **Selectors and load segment.** The literal `0x0AF8` is image-relative (it is a link-time value; `0x0AF8 + 0x0824 =
  0x131C`, routine B's live CS). The load segment `0x0824` is quoted from the runtime entry CS `0x1796` less the file entry
  CS `0x0F72`, and the entry bytes compute `PSP + 0x10` (with PSP `0x0814` quoted).

File offsets are used throughout. The start of the START image is file `0x200` (`cparhdr = 0x20`).

---

## The fixup applier (GAME.OVR side), by bytes

Routine candidate `0xA97E..0xA9F8` (preceded by `ret` at `0xA97D`, ends `retf 2` at `0xA9F8`; a candidate boundary,
not proof). It is a far routine that takes one pushed word, which is consistent with the ECL caller's `push 0x1E00`.

| Step | Bytes | Meaning (bytes-level) |
| --- | --- | --- |
| `0xA989` `mov di,[0x4422]` | `8B 3E 22 44` | DI from a DS word |
| `0xA98D` `add di,0x10` | `83 C7 10` | DI = word + `0x10` |
| `0xA99A..0xA9A5` | `add dx,[43E8]; adc cx,[43EA]; mov ax,4200h; int 21h` | seek to `es:[4..7]` + the seek base |
| `0xA9B3..0xA9B5` | `mov ah,3Fh; int 21h` | read `es:[8]` (codesz) bytes into `DS:0`, then `cmp ax,cx; jb` |
| `0xA9C0..0xA9C9` | `mov cl,4; shr ax,cl` (paragraphs), `add ax,es:[10h]`, `mov ds,ax` | the table is read just past the code, at the buffer segment `es:[10h]` plus the paragraphs of codesz |
| `0xA9D4..0xA9D6` | `mov ah,3Fh; int 21h` | read `es:[0Ah]` (fixupsz) bytes: the FBOV fixup table |
| `0xA9DE..0xA9E2` | `shr cx,1; xor si,si; mov es,es:[10h]` | count = fixupsz/2; ES = the buffer (code) segment |
| `0xA9E8..0xA9EE` | `lodsw ; mov bx,ax ; add es:[bx],di ; loop` | **for each listed word `w`: `buffer:[w] += DI`** |

The tool's `delta_chain` walks back from the `add` (`0xA9EB`), crosses the `int 21h` instructions and the
conditional branches (passed through, their fall-through is straight-line), and stops at a join point with a branch source
outside the loop. It finds exactly two steps: `add-imm 0x10` at `0xA98D`, then `mem [0x4422]` at `0xA989`. It crosses three INT 21h instructions (`0xA9A5`, `0xA9B5`, `0xA9D6`). The loop body
(`lodsw`, `mov bx,ax`, `add es:[bx],di`, `loop`) never writes DI, so the back edge does not change the chain.

**The DOS calls preserve DI** (INT 21h AH=3Fh/42h by convention; not checked in the bytes). If a DOS call clobbered DI,
the chain would be wrong; the convention is stated as an assumption.

**The file.** The handle is `mov bx,[0x43FC]` (`0xA985`), which is written only at `0xA7C0`. Whether that handle is
GAME.OVR is not established here.

---

## The delta source: `[DS:0x4422]`

- Reads: six (the tool lists them; `mov es,[0x4422]` at `0xC34C` and `0xC388`, `mov ds,[0x4422]` at `0xA814`
  and `0xA847`, and `sub bx,[0x4422]` at `0xAD8A`; the sixth is the loader's own `mov di,[0x4422]` at `0xA989`).
- **One store**, `mov [0x4422],es` at `0xAC7B`. That is routine B's window (`131C:0000` ↔ file `0xAC76`), which the
  runtime capture verified only at `131C:00D0..014F`. The bytes before the store in that routine are `mov dx,0C7Ch`
  (relocated to `14A0`) and `mov ds,dx`; neither writes ES. The scan stops at the `ret` at `0xAC74`, so **ES at the store
  is the caller's value, not in the bytes.**
- So `word[0x4422] = ES_at_0xAC7B`, and the delta `DI = ES + 0x10`. If ES is the PSP `0x0814`, the delta is `0x0824`, the
  load segment, and the fixed word becomes `0x0AF8 + 0x0824 = 0x131C` (routine B's CS). That is a **conditional
  candidate**, and it is not promoted.

---

## The START entry: a separate self-relocation

The entry block at file `0xF932` is decoded from the pinned bytes, and it matches the expected sequence:

```
mov ax,es ; add ax,0x10          ; AX = PSP + 0x10 (= 0x0824 if ES = PSP)
push cs ; pop ds
mov [0x0004],ax                  ; the delta, stored in the image
add ax,[0x000C]                  ; AX = load + 0x10BF = D (0x18E3 if load = 0x0824)
mov es,ax ; mov cx,[0x0006]      ; CX = 0x05AF bytes
... std ; rep movsb ...          ; copy CS:0..CX-1 (the file tail, file 0xF920..0xFECE) to D:0..
push ax ; push 0x38 ; retf       ; jump to D:0x0038 (file 0xF958)
```

The copied block is the file tail (`0x5AF` bytes). Its copy runs a **segment-grouped relocation loop** at copy offset `0x90`
(file `0xF9B0..0xF9EE`): `BX = [0x0004]` (the load segment), `DX` steps `0, 0x1000, ..., 0xF000`, `ES = DX + BX`, and
`lodsw ; mov di,ax ; cmp di,0xFFFF ; jz ; add es:[di],bx ; loop` applies `+BX` to each listed word. The table is at
`CS:0x012D` (file `0xFA4D`). This loop is in START's own image, not GAME.OVR's table. The tool reports it as a second
site: its `delta chain` is unresolved (a join point at its outer back edge), and its closure is the entry-copy root.

This is the mechanism that fits the runtime observation in [por-int3f-runtime-capture.md](por-int3f-runtime-capture.md):
routine B's `mov dx,imm16` immediate, file `0x0C7C`, live `14A0` (quoted; difference `0x0824`). **See the discrepancy
below for the offset.**

---

## Reachability and closure limits

Every closure is a bounded direct-flow walk from a named root (`tools/por_ecl_fixup_probe.py`, `closure`). It follows
`seq`, both arms of `jcc`, `jmp`, near `call` (target and fall-through), and `call_far` fall-through only. It **does not**
follow far calls or far jumps, indirect transfers, or INT (an opaque sequential instruction). It stops at `ret`/`retf`.
The limit is 20,000 instructions; no closure hit it.

| Root | Block | Visited | Far not followed | Indirect not followed | Loop in closure |
| --- | --- | ---: | ---: | ---: | --- |
| MZ entry `0xF932` | whole file | 18 | 0 | 0 | neither |
| Entry copy `CS0:0x38` (`0xF958`) | copy `[0xF920, 0xFECF)` | 106 | 0 | 1 (1 undecodable) | the second loop (`0xF9E0`) |
| INT 3Fh handler, routine A (`0xA9FC`) | whole file | 267 | 1 | 2 | neither |
| Loader candidate `0xA97E` | whole file | 46 | 0 | 0 | the fixup loop (`0xA9EE`) |

So: the fixup loop is inside its own routine's direct flow, which is trivial. The loader is **not** reached from the MZ
entry or from the INT 3Fh handler by direct flow. Its callers (a far call, a `callf`, or a call through a stored pointer)
are not established. The handler's far transfer `callf [0x43F0]` goes to `12C6:02E5` (`retf`), per the live dispatch note,
and not to the loader. A byte check finds **no** far-call literal `9A 68 02 A2 0A` (the loader under the routine-A window,
`12C6:0268`) in START or GAME.OVR. A byte match would not be reachability, and a non-match does not rule out a `callf` or
a near call from unlisted code.

---

## Window placement and the MZ direct map (0x50A)

Two runtime window placements are unique: routine A `12C6:0000 ↔ file 0xA716`, routine B `131C:0000 ↔ file 0xAC76`.
The MZ direct map `file = 0x200 + (CS − 0x0824)·16 + IP` places them at `0xAC20` and `0xB180`. Both windows sit
**`0x50A` below** the direct map, by the same amount. The entry (`1796:0012` ↔ `0xF932`) does match the direct map.

The entry copy above moves only the file tail (`0xF920..0xFECE`) to `D = 0x18E3`. It does not contain routines A or B.
So the live placement of routines A and B is not explained by the copy, and it is not established here. **No live address
is mapped by this tool.** The window-based placements are used only to name where to look at run time.

The ECL literal (`0x0AF8:0x023F`) is consistent with routine B's window in the image-relative sense: `131C − 0x0824 =
0x0AF8`, and the window gives offset `0x023F` (file `0xAC76 + 0x023F = 0xAEB5`). The target probe already records this as a
conditional lead. This tool does not promote it.

---

## Discrepancies found in existing notes (not edited here)

- [por-int3f-runtime-capture.md](por-int3f-runtime-capture.md) places routine B's `mov dx,imm16` at `131C:00F4` (immediate
  `0C7C` → `14A0`). In the pinned bytes, the `BA 7C 0C` (`mov dx,0C7Ch`) is at window offset **`0xED`**, file `0xAD63`
  (the handler listing in the same note reads `ED mov dx,14A0 (reloc)`). The file byte at window `0xF4` is `1C`. The
  `00F4` label appears to be wrong; the `+0x0824` difference is the same either way, but the offset should be corrected by
  whoever owns that note. Only the bytes were checked here; the live snapshot (deleted) was not re-read.

---

## What would settle the delta

1. **ES at the `mov [0x4422],es`.** A debugger stop at the store, reading ES (window-extrapolated `131C:0005`; the window
   is verified only from `131C:00D0`, so confirm the bytes at `131C:0000..00CF` first). If ES = `0x0814` (PSP), the delta
   is `0x0824` as a candidate, still needing a second step.
2. **A live stop on the fixup loop's `add`** (`0xA9EB`; window-extrapolated `12C6:02D5`), read `DI`, `ES`, and the word at
   `ES:[bx]` before and after. This is observed evidence of the delta, and of which GAME.OVR word it changes. It needs the
   overlay load to run in the emulated session; the live dispatch note found no `0x37` dispatch at startup, so the load may
   only happen in a gameplay route that is not supplied here.
3. **A caller stop** at the loader's entry (`0xA97E`, window-extrapolated `12C6:0268`) to see whether it runs at startup at all.

None of these is run here. Each is a DOSBox-X debugger step on a scratch copy, to be done under the runtime-capture rules.

---

## Not inferred

- The delta is **not** `0x0824` for the GAME.OVR fixup. It is `word[DS:0x4422] + 0x10`, and the word is not established.
- The ECL call does not run at `131C:023F` on the strength of the literal alone.
- No live address is mapped for the loader, for the fixup loop, or for the ECL call.

---

## Reproduce

```sh
python3 tools/por_ecl_fixup_probe.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-ecl-fixup-probe/retail
```

Outputs: `por_ecl_fixup_probe.json` (schema `openua.por-ecl-fixup-probe` v1, `playable: false`) and
`por_ecl_fixup_probe_report.md`. Stdlib-only; it reuses `por_farcall_resolve.py` (pins, overlay descriptors, fixup table),
`por_loadpieces_handler.py` (the 8086 decoder) and `por_convert.py` (output-location checks). Exit `0` only if the delta
value is established (never on current bytes), `1` if the question is open (the expected result), `2` for a named refusal.

## Tests

`tests/test_por_ecl_fixup_probe.py`: synthetic START and GAME.OVR blobs (fixup-shaped loop with a DS-direct delta source;
a join point that blocks the chain; an unrelated loop; writer and reader classification; ES source after a return and in
straight-line code; the entry copy and its formula; overlay listed and not listed; closure limits; the routine-B window
literal; byte-only far-literal hits; the verdict never establishing the value; pin and output refusals), plus one retail
test gated on `OPENUA_POR_INSTALL` that pins the observed structure.

```text
OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" tools/.venv/Scripts/python.exe -m pytest -q tests/test_por_ecl_fixup_probe.py
  -> 18 passed (retail test included)
```
