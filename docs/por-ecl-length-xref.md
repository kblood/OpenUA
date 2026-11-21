# Pool of Radiance ECL 0x80 length column: who writes DGROUP 0x7085
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: static-xref-only. `playable: false`.** Tool: `tools/por_ecl_length_xref.py`.
Tests: `tests/test_por_ecl_length_xref.py`. Sources: the user's local GOG DOS install,
`GAME.OVR` and `START.EXE`, pinned by size and SHA-256 and opened read-only. Outputs go under
`data/work/` and are not committed.

This note answers the open question left by `docs/por-ecl-codec-static-probe.md`: the 0x80
unpacker takes its byte count from DGROUP column `0x7085`, and the earlier probe found no store
to it. Does PoR's own code write that column, and if so, from what?

---

## Verdict

- **The writer is found, in PoR code.** `GAME.OVR:0x07526`, bytes `88 95 85 70`, is
  `mov [di+0x7085],dl`. It sits inside the operand parser at `GAME.OVR:0x074D3`, on a
  straight-line path of the per-element loop. Across every byte offset of `GAME.OVR` and
  `START.EXE`, it is the only DS-based or direct store to `0x7085` that reaches the
  instruction-start closure, and the only one at all in that closure.
- **Correction to the earlier probe (applied).** `por-ecl-codec-static-probe.md` said the column
  is "stored in none". That was an artifact of its search: `column_refs` matched only `88 85 ...`
  (reg = AL). The `88 95 ...` form (reg = DL) was never searched. This tool searches the operand
  fields, not the reg byte. The earlier note now cites this writer.
- **Framing, reconciled with the decoder.** For the `0x80` arm, the type is `S(p+1)`, the count
  is `S(p+2)`, and the payload starts at `S(p+3)`, where `p` is the stream pointer `[0x49ED]`
  at the start of the element. If the operand's code byte is `S(p+1)` (the byte the parser
  tests against `0x80`), then the decoder's `high` byte (the census `declared_length`) is
  `S(p+2)`, and its payload starts at `S(p+3)` (`payload_offset` = operand offset + 2). See
  "Reconciliation with the census framing" below.
- **The `0x80` length contract is code-evidenced.** The count the retail 0x80 arm passes to the
  unpacker is the census `high` byte, by static reading. This is evidence from PoR's own
  code, not from GoldBox.
- **Not established:** that the operand parser is reached from the ECL walk at runtime (its
  caller is a far call and is not resolved), that the parser's stream `S(k)` and the decoder's
  block offset `k` index the same bytes, and any runtime trace. See "What is still open".

---

## Pinned sources

| File | Size | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |

Both matched the pins on the run that produced these numbers. `START.EXE` load image: 64,719
bytes after a 512-byte MZ header (`e_cparhdr = 0x20`).

---

## The writer, exact bytes

All offsets are `GAME.OVR` file offsets. Each row is a reached instruction start.

| Offset | Bytes | Instruction | Role |
| --- | --- | --- | --- |
| `0x0750F` | `a1 ed 49` | `mov ax,[0x49ed]` | `ax = p` |
| `0x07512` | `40 40` | `inc ax ; inc ax` | `ax = p+2` |
| `0x07514` | `c4 3e de 49` | `les di,[0x49de]` | `es:di` = stream far pointer |
| `0x07518` | `03 f8` | `add di,ax` | `di = base + p+2` |
| `0x0751A` | `26 8a 95 00 67` | `mov dl,es:[di+0x6700]` | **`dl = S(p+2)`** |
| `0x0751F` | `8a 46 ff` | `mov al,[bp-1]` | element index `i` |
| `0x07522` | `30 e4` | `xor ah,ah` | |
| `0x07524` | `8b f8` | `mov di,ax` | `di = i` |
| **`0x07526`** | **`88 95 85 70`** | **`mov [di+0x7085],dl`** | **the only writer: `col7085[i] = S(p+2)`** |
| `0x0752A` | `a1 ed 49` | `mov ax,[0x49ed]` | |
| `0x0752D` | `40 40` | `inc ax ; inc ax` | |
| `0x0752F` | `a3 ed 49` | `mov [0x49ed],ax` | `p := p+2` |

The chain is 27 bytes, `0x0750F..0x07529`, and is checked byte-for-byte by a retail test.

---

## How the value reaches `0x7085`

The loop is in `0x074D3`, a `retf 2` routine with `N = [bp+6]`. Its index is `i = [bp-1]`, which
runs `1..N` inclusive (`0x074E3..0x074EA` and the tail `0x075F4..0x075FC`). Each element starts
with the stream pointer `p = [0x49ED]`; `S(k)` is the stream byte at `k` (`es:[di+0x6700]`,
with `es:di` from the far pointer `[0x49DE]`).

1. `0x074F5..0x074FF`: `dl = S(p+1)`. Then `0x0750B`: `col7005[i] = dl`. This is the **type**
   byte, read by the arm test at `0x07539`.
2. `0x0750F..0x07526`: `dl = S(p+2)`. Then `0x07526`: `col7085[i] = dl`. This is the **count**
   candidate. The store has no branch in front of it, so it runs for every element.
3. `0x0752A..0x0752F`: `p := p+2`.
4. `0x07539..0x07547`: `t = col7005[i]`. If `t` is 1, 2 or 3, the record is 3 bytes: the aux byte
   `S(p+3)` is stored to `col7045[i]` at `0x07562`, and the loop continues.
5. `0x07569`: `cmp al,0x80`. For the `0x80` arm (`0x0756D..0x07594`):
   - `0x07577`: `count = col7085[i]` (`8a 85 85 70`, reached).
   - if `count != 0`, it pushes `count`, pushes the destination, and calls the unpacker
     `GAME.OVR:0x8626` at `0x0758F`. The unpacker reads its first byte at `p+1` after its own
     pre-increment, so the payload starts at `S(p+3)` and runs for `count` bytes.
   - if `count == 0`, the unpacker is not called.

So, for the `0x80` arm, with `p` the pointer before the element:

```
S(p+1) = 0x80         type  (tested at 0x07569)
S(p+2) = count        stored at 0x07526, read at 0x07577
S(p+3 ..p+2+count)    payload, read by 0x8626 (one byte per count)
```

This is the code's own reading. It agrees with the unpacker's behaviour that the probe already
measured (`consumed == count` for every vector). The reconciliation with the census is below.

Between the store at `0x07526` and the read at `0x07577`, no reached instruction writes
`0x7085` (the tool's writer list has one element). The read uses the same index `i`
(`0x07570..0x07575`).

## Reconciliation with the census framing

The decoder (`tools/por_ecl.py`, operand read at `pos`) and the census (`tools/por_ecl_strings.py`,
`make_frame`) read a `0x80` operand at block offset `q` as: code byte `block[q] = 0x80`, `high =
block[q+1]`, and payload `block[q+2 .. q+2+high)`. The census records `declared_length = high`,
`payload_offset = q+2`, and `operand_total_length = 2 + high`.

The parser reads the same bytes relative to the element pointer `p`. With `q = p+1`:

| Decoder, block offset | Parser, stream offset | Role in the parser |
| --- | --- | --- |
| `block[q] = 0x80` | `S(p+1)` | type; tested against `0x80` at `0x07569` |
| `block[q+1] = high` | `S(p+2)` | count; stored at `0x07526`, read at `0x07577` |
| `block[q+2 .. q+1+high]` | `S(p+3 .. p+2+count)` | payload; read by the unpacker `0x8626` |

So the decoder's `high` (the census `declared_length`) is the count the retail 0x80 arm passes to
the unpacker, and the census payload is the `high` bytes that unpacker reads. The element advance
agrees too: the parser adds 2 at `0x0752F`, and the unpacker adds one per byte (the probe's
`consumed == count`), so the next element starts at `p+2+count`, which is the byte after the
payload, `q+2+high`. That is the census's `operand_total_length = 2 + declared_length`.

**What this reconciliation does not show:**

- It takes the parser's `S(k)` and the decoder's `block[k]` to index the same bytes. The
  stream base (`[0x49DE]` plus `0x6700`) is not tied to the block base in this note. The
  census's offsets are block offsets, and that tie is the alignment this note cannot check.
- It is static. The parser's caller (`0x074D3`, `retf 2`) is reached through far calls, and no
  run-time trace shows the ECL walk reaches it. The census `spec-menus` framing decides which
  operands the census lists. It does not change the count an operand carries.
- It says nothing about whether a decoded payload is text. See `docs/por-ecl-text-diagnostic.md`.

Other readers of `0x7085`, reached: `0x0269C` (in a routine at `0x0263E`, which also pushes
`col7045` and calls far `0x002B:0x004D`), and `0x075D1` (the `0x81` arm, which passes it to
`0x07B82`). Unreached readers: `0x07615`, `0x08E92`. These are listed; their roles are not traced.

---

## Scan coverage (what was searched, and what it does not prove)

Tool output, `GAME.OVR` (206,105 offsets) and `START.EXE` (64,719 image offsets):

| | GAME.OVR | START.EXE |
| --- | ---: | ---: |
| Offsets tried as instruction starts | 206,105 | 64,719 |
| Decodable | 201,066 | 62,735 |
| Undecodable (candidates that are data or not in the decoder) | 5,039 | 1,984 |
| Reached instruction starts (near-call closure) | 5,171 | 18 |
| Reached fraction of bytes | 6.7% | 0.06% |
| Walks (seeds plus near-call targets), all complete | 59 / 59 | 1 / 1 |
| Far calls in walks (not followed) | 409 | 0 |
| Indirect calls or jumps in walks | 0 | 0 |
| Closed under near calls, no far or indirect | **no** | yes (18 instructions) |

- **Operand fields searched:** every `ModRM` memory operand (mod 00/01/02, all rm values), the
  absolute `[disp16]` form, the `A0..A3` moffs form, and any instruction with an immediate equal
  to `0x7085` (`lea`, `mov reg,imm`, ALU with imm16, `push imm16`). Each match is classed by
  access: `write`, `rmw`, `read`, `address` (`lea`, no access), or `materialize` (immediate).
  The access table covers every modrm opcode the decoder accepts; x87 escapes are `unknown`
  and none occur in reached code.
- **Segment:** DS-based forms and absolute forms are the column candidates. BP-based forms are
  SS and are reported separately (none reach 0x7085 in either file). Segment-override prefixes
  are reported (none here).
- **Reached** means the instruction start is in the near-call closure from the seeds (`0x074D3`,
  `0x8626`, `0x7BA6`, `0x19BA`, `0x3C73`, and the `START.EXE` entry). It is evidence of code. An
  unreached match is a candidate only.
- The superset covers all `0x7085` displacements in both files. It does **not** cover:
  - stores through a base register loaded with a constant, where the displacement is not
    `0x7085` (for example `[bx+0x0085]` with `bx = 0x7000`);
  - string stores, which use ES:DI (in `GAME.OVR`, 0 implicit writes in reached code; 1,258
    in unreached bytes, which are not evidence);
  - far-call targets, which are not followed (409 in reached walks).
- **Exhaustive proof is not claimed.** The tool's `closed_under_near_and_no_far` is `false`.

---

## Falsification (tests and mutations)

Synthetic (always run): access classification; indexed, direct, moffs, `lea`, immediate and
BP-based forms; the segment-override case; displacement off by one (`0x7084`, `0x7086`); a column
address inside an immediate (`mov ax,0x7085`); an unreached island; closure through a near call;
a far call that is not followed; undecodable bytes counted; an MZ header; refusal of unpinned
installs; refusal of output outside `data/`; and the NOP falsification of a store.

Retail (`OPENUA_POR_INSTALL`):

- The single reached DS writer to `0x7085` is `GAME.OVR:0x07526`, bytes `88 95 85 70`, source
  `dl`.
- The six references are the reads `0x0269C`, `0x07577`, `0x075D1` (reached) and `0x07615`,
  `0x08E92` (unreached), plus the store. This matches the five load sites recorded by the earlier
  probe, and adds the store.
- The 27-byte chain `0x0750F..0x07529` matches the stated bytes exactly.
- `START.EXE` has no references to any of the three columns.
- Replacing `0x07526..0x0752A` with NOPs removes the writer. This is the falsification: the
  writer is the store, not the reads around it.
- A direct store `C6 06 85 70 00` placed in an unreached region is listed as a direct write with
  `reached: false`, and the reached writer count stays at one.
- Two runs produce byte-identical JSON and Markdown.
- The closure is not claimed exhaustive (`far_calls_in_walks = 409`).

Last run: `OPENUA_POR_INSTALL="/g/Games/Pool of Radiance/POOLRAD" python -m pytest
tests/test_por_ecl_length_xref.py -q` gave **48 passed in 9.76 s**. Without the variable, the
synthetic tests run and the retail tests skip.

---

## Reproduce

```sh
python -I tools/por_ecl_length_xref.py --install "PATH/TO/POOLRAD" \
    -o data/work/por-ecl-length-xref/retail
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest tests/test_por_ecl_length_xref.py -q
```

Exit codes: 0 outputs written; 2 named refusal (missing or unpinned install file, output
location unsafe). The tool is stdlib-only and deterministic (sorted keys, no timestamps, no
absolute paths). It writes only under the output folder, and refuses one inside the install or
inside the repository outside `data/`.

---

## What is still open (next evidence)

1. **The caller of `0x074D3`.** It is a `retf 2` routine, and its callers are far calls
   (overlay stubs). Until a far-call site that reaches it from the ECL walk is found, the
   stream-to-column chain is established for the code path, not for runtime.
2. **An executed trace.** The 8086 subset in `por_ecl_codec_static.py` already runs the unpacker
   and has `les`, `push cs` and conditional jumps. It has not been pointed at `0x074D3`, and
   the `0x81` arm would also need `push [bp-4]` (`FF /6`) and the far calls `0x7B82` and
   `0x87CE`, which are not run. Running only the `0x80` arm on synthetic streams would confirm
   `count = S(p+2)` and `payload = S(p+3..)`, and the falsification (`[di+0x7085]` changed to
   `[di+0x7084]`) would show whether the test can fail.
3. **Census cross-check.** Done on offsets, in "Reconciliation with the census framing": the
   census `declared_length` is the decoder's `high` byte, and `payload_offset = operand + 2`.
   What remains is the stream alignment: showing that the parser's `S(k)` and the decoder's
   `block[k]` are the same bytes, by running the parser on a real block (not by a unit test
   on synthetic bytes).
4. **Constant-base aliases.** Scan `mov reg,imm16` constants that, plus a small displacement,
   reach `0x7085`. This closes the gap in "Scan coverage".
5. **Done:** `por-ecl-codec-static-probe.md` now cites the writer at `0x07526` instead of
   "stored in none".
