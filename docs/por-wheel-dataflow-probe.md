# Pool of Radiance: wheel routine, record dataflow and the comparator, static
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`.** Retail bytes plus one RAM dump, read-only. Every
result is tagged with its layer. "File bytes" is what the pinned files hold. "Memory-present" is what
the dump holds, through the overlay group map. "Reachability" is a static walk over the decoded bytes,
which is **not execution**. No expected code word is derived here.

Tool: [`tools/por_wheel_dataflow_probe.py`](../tools/por_wheel_dataflow_probe.py). Tests:
[`tests/test_por_wheel_dataflow_probe.py`](../tests/test_por_wheel_dataflow_probe.py) (16 synthetic, 1
retail gated by `OPENUA_POR_INSTALL`). Output (git-ignored): `data/work/por-wheel-dataflow-probe/`.
Builds on [por-wheel-prompt-trace.md](por-wheel-prompt-trace.md) and
[por-overlay-group-map.md](por-overlay-group-map.md); it reuses their decoder and group parser and does
not edit them.

## Inputs

| File | Size | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a3…7928614` |
| `START.EXE` | 65,231 | `d825df2b…0a6b07bd` |
| dump `data/work/por-wheel-live-capture/ram-000000-100000.bin` (memory check only) | 1,048,576 | `3788787c…0516fa` |

Both binaries are refused unless they match their pins. There is no override. The dump is used only
through `por_overlay_group_map.analyze()`, and its caller metadata (PID, status) is not used.

## Usage

```sh
python tools/por_wheel_dataflow_probe.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-wheel-dataflow-probe \
    --dump data/work/por-wheel-live-capture/ram-000000-100000.bin
OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python -m pytest tests/test_por_wheel_dataflow_probe.py
```

Exit `0` = every static check holds; `1` = a check fails (reported); `2` = a named refusal (unpinned
input, output inside the install or outside `data/`, or a dump the overlay map refuses). The retail
run exits `0`: all nine checks hold.

## Results

### 1. Record addressing (file bytes)

The prompt routine (`GAME.OVR 0x0AA9`–`0x0D04`) indexes records with the stride idiom
`mov dx,0x15 ; mul dx ; mov di,ax`, where `AX = [bp-42] * 0x15`. **There is no base added**: DI is the
record offset alone, so the accesses are `DS:(index*21 + field)`. The index byte is stored at `0x0AC2`
after the call to `0AF8:11C0` with argument 13. The routine's record-relative accesses, with the
direction taken from the opcode byte:

| Site | Instruction | Direction | Field |
| ---: | --- | --- | ---: |
| `0x0B5A` | `8A 85 09 00` `mov al,[di+9]` | load | 9 |
| `0x0B84` | `8A 85 0A 00` `mov al,[di+10]` | load | 10 |
| `0x0BCB` | `8A 85 0B 00` `mov al,[di+11]` | load | 11 |
| `0x0BE9` | `80 BD 0C 00 FF` `cmp byte [di+12],0xFF` | read | 12 |
| `0x0C08` | `8A 85 0C 00` `mov al,[di+12]` | load | 12 |

**Correction to the existing docs.** `por-wheel-prompt-trace.md` (section 4) says `[di+12]` is written
at `0x0C08`, and that "the code also writes it". The bytes say otherwise: `8A` is `MOV r8,r/m8`, a load.
The decoder's text `mov [di+12]` does not show direction, and that is where the error came from. This
probe classifies by opcode and reports the load. That earlier doc is left unchanged here, as asked.

### 2. Writes to fields 9..12 (file bytes)

- **In the routine: none.** Every access above is a load or a compare.
- **At the other stride sites: none.** The census found 8 sites of the idiom, 7 in the routine and one
  in START.EXE (`0x1291`). Each site's window is decoded from a boundary-verified start, and none
  contains a store or read-modify-write to fields 9..12.
- **Byte-pattern candidates, unattributed.** A raw scan for DI-based stores with disp 9..12 finds 35
  candidates in GAME.OVR and 8 in START.EXE. They are not tied to the stride idiom, so they are listed in
  the JSON with `attributed: false` and are not treated as writers.

So under the only index idiom found, the record table is read and never written. That is not proof that
no writer exists: a loop that adds 21 per step, or a different base register, would not show up as a
stride site. A one-off byte scan for `add di,0x15` also found none, but the tool does not check that form.

### 3. Pointers and the comparison (file bytes)

Two far pointers are pushed before the call at `0x0CD3`: `push ss; push di` with `DI = bp-41` (the input
buffer, pushed first), then `push ds; push di` with `DI = rec+2` (pushed last). The call's
target is `0AF8:0C10`. Its raw operand is at `0x0CD4`–`0x0CD7`.

The callee at START.EXE `0xB886` is a leaf routine with no `push bp` frame. Its bytes, read by hand
from the listing (the decoder's text is coarse; the bytes are authoritative):

```
fc            cld
8b dc         mov bx,sp
8c da         mov dx,ds
36 c5 77 08   ss lds si,[bx+8]     ; DS:SI = first pointer pushed (SS:bp-41)
36 c4 7f 04   ss les di,[bx+4]     ; ES:DI = last pointer pushed (DS:rec+2)
ac            lodsb                ; input length
26 8a 25      es mov ah,[di]       ; record length byte at rec+2
...           cmp / rep cmpsb      ; length then bytes
8e da         mov ds,dx
ca 08 00      retf 8
```

Read this way, **both pointers are Pascal strings**: each callee path reads a length byte first. So
`DS:rec+2` is a length-prefixed string in the record. This is a static reading of the callee's shape. It
does not establish what the string contains, and it does not establish that the string is the wheel's
answer. Argument order matches the overlay map's reading (destination at `[sp+4]`, source at `[sp+8]`).

### 4. The far-call target (file bytes, then memory-present)

- **File bytes.** The seg word of the call at `0x0CD3` (file offset `0x0CD6`) is one of the **30
  loader-fixup words** of the prompt group (descriptor `0x39E`, file offset `0x9AC`, codesz `0x35E`).
  So the loader patches that word, and the file holds only the raw `0AF8`. Which live segment `0AF8`
  becomes is **not derivable from the file bytes**.
- **Memory-present.** With the dump, the overlay map finds the group at linear `0x49150`. Its far-call
  target `235E:0C10` matches START.EXE `0xB886` uniquely (`memory-present-START-0xB886`, live segment
  `0x235E`). This is a byte match in RAM, not a claim that the routine ran.
- **Other callers.** Outside the prompt group, the same `9A 10 0C F8 0A` pattern occurs 31 more times
  (28 in GAME.OVR, 3 in START.EXE). None of them is a fixup of this group. What their segment words are at
  run time is **not established** here.

### 5. Static flow (reachability, not execution)

From `0x0AA9` the static walk reaches the call at `0x0CD3`. Then `0x0CD8`–`0x0CD9` are **two NOPs**,
and `0x0CDA` is an **unconditional** `EB 25` to the epilogue at `0x0D01`. The result of the
`0AF8:0C10` comparison is not tested by any branch.

Fifteen linear sites are not reached from the entry, including the loop head `0x0AB6` (`inc [bp-43]`)
and the tail `0x0CDC`–`0x0CFC` (the `cmp [bp-43],3` and the back edge `jmp 0x0AB6`). No branch from
outside the tail enters it. **So as shipped, the bytes' static flow is one pass**: one index draw, one
comparison, then return. The counter and the loop exist in the bytes, but the back edge is not reachable.
This conflicts with the "three-pass" wording in `por-wheel-prompt-trace.md`. The conflict is static
only. It can be settled by runtime evidence (section 7), and it is not resolved here.

### 6. Record table: static or constructed (not established)

- **DS base not established.** START.EXE's MZ header has **no relocation records** (`e_crlc = 0`).
  So the DGROUP paragraph cannot be placed in the file image from relocations. The `mov ax,imm16 ; mov ds,ax`
  candidates in START.EXE (nine sites, immediates `0x08AE`, `0x0C7C`, `0x0040`) are listed but not tied
  to this routine's DS.
- **A second base.** START.EXE `0x1291` uses the same stride idiom with `add di,0x10A7` before a Pascal
  append. That is a different base (`rec+4263`), and its relation to the first table is not established.
- **Consequence.** Whether the 13 × 21-byte table (index `0..12`) is in the file image or built at run
  time is **not established**. The index range `0..12` is consistent with 13 records, but that is an
  observation, not a finding.

## What is NOT established

- The DS value the routine runs with, and so where the record table lives.
- Whether the table is static (file-resident) or constructed (run-time writes). No writer found under the
  stride idiom does not settle it.
- The contents of any record, and what the `rec+2` string means.
- The live segment of `0AF8` outside a dump.
- Whether the routine is executed, how many passes run, and whether the comparison's result matters.
- Any expected answer. Nothing here derives one, and nothing takes one from the prompt text.

## Runtime evidence that would settle the open points

Each item needs a live capture (DOSBox-X / GameLink, PID-guarded), and none was done here.

1. **Table layout and the DS value.** At the live `0AF8:0C10` call, read the DS register and
   `SS:[bp-42]`. Dump `DS:0` through `DS:0x111` (13 × 21 bytes). If that matches a file image of
   DGROUP, the table is static. If it is zero or different across captures, it is constructed.
2. **Writers.** A write breakpoint on `DS:0..0x111` (or on the table's linear range) would list any
   writer, including one outside the stride idiom. Its absence would be stronger than this probe's census.
3. **The one-pass question.** Break at the linear address of `0x0CDC` and at `0x0AB6`. If neither
   is hit in a full prompt run, the static one-pass reading is confirmed; if either is hit, the static
   CFG is wrong about the branch set.
4. **The comparator's operands.** Break at `0x0CD3` and read the two far pointers (`SS:bp-41` and
   `DS:rec+2`) and the lengths. This would show which record and which typed string are compared.

## Reproduce

```sh
python tools/por_wheel_dataflow_probe.py --install "G:/Games/Pool of Radiance/POOLRAD" \
    -o data/work/por-wheel-dataflow-probe \
    --dump data/work/por-wheel-live-capture/ram-000000-100000.bin
python -m pytest tests/test_por_wheel_dataflow_probe.py
```

The output folder must be under `data/`. The probe writes only there and never writes into the install.
