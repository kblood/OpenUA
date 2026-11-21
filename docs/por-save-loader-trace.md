# Pool of Radiance: save-loader trace at GAME.OVR:0x1F42C (negative result)
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: static trace. `playable: false`. `mappings: []`. No save-file offset or length is proven.**

Tool: `tools/por_save_loader_trace.py`. Tests: `tests/test_por_save_loader_trace.py` (18 tests).
Outputs: `data/work/por-save-loader-trace/retail/` (JSON and report).

## Question and answer

> Does the routine at `GAME.OVR:0x1F42C` (a layout neighbour of, but not a proven reference owner
> of, the `savgam` literal) read the save files `SAVGAMA.DAT` / `SAVGAMJ.DAT`? If so, what are
> the save offsets and lengths?

**No, not from this routine.** Decoded to its `retf`, the owner never opens a file, never
reads a byte of a save file, and never references the `savgam` literal. It is a
record-registration routine: it appends a far-pointer record to a linked list, assigns the
record the lowest free slot index in 0..8, bumps a counter, and calls out. The file reads, if
any, sit behind three far calls whose targets this probe does not resolve. So no save offset,
no save length, no area, and no start entry is established. The result is negative, and the
probe's output says so.

## The routine (instruction-proven)

Decoded with the repo's 16-bit decoder (`por_loadpieces_handler.linear`). 99 instructions,
from `0x1F42C` (`push bp`) to `0x1F562` (`retf 4`). No decode error and no diagnostic.

The argument is a far pointer `P` at `[bp+6]` (offset) and `[bp+8]` (segment), loaded by
`les di,[bp+6]`. Operations, in order:

1. `es:[P+0xBF] = 0xFF` (slot index set to an "unassigned" sentinel).
2. Append `P` to the list. Head is the far pointer at DGROUP `0x5D96:0x5D98`. If the head is
   null, set head and `0x5D92:0x5D94` to `P`. Otherwise walk the next links (`es:[x+0x104]`,
   far, null-terminated) to the tail and set `tail.next = P`.
3. `call far 0x0AF8:0x16A8` with `ss:[bp-12]` (an 8-byte buffer), `8`, and byte `0`.
4. Walk the list from the head. For each node `N`, `call far 0x0AF8:0x0DC0` with `N.slot`
   (byte at `N+0xBF`, passed in `AL`) and the CS-relative string at `CS:0x1426`. The branch
   that follows is `jz` on the flags the callee leaves. If that is non-zero, the flag array
   gets `flags[N.slot] = 1`.
5. Set `0x5D92:0x5D94 = P`. Then `P.slot` = the lowest `s < 8` with `flags[s] == 0`, or `8` if
   all eight are set. The loop stops at the cap by `cmp byte [P+0xBF], 8` / `jnb`.
6. `word [ptr49D6 + 0x67C] += 1`, where `0x49D6:0x49D8` is a far pointer to a counter block.
7. `call far 0x00AC:0x0025` with `P`.
8. `retf 4`.

### Record fields (ES-relative through `P`)

| Offset | Width | Role (what the instructions do) |
| --- | --- | --- |
| `+0x0BF` | byte | slot index: written `0xFF` on entry, assigned in step 5, read in step 4 |
| `+0x104` | far pointer | next link (offset word at `+0x104`, segment word at `+0x106`) |

The field is at `+0x0BF`, but the counter `+0x67C` is in a **different** block, reached through
DGROUP `0x49D6`. Nothing here gives the size of the record. The highest offset touched is `+0x107`.

### DGROUP globals (instruction-derived roles)

| Address | Role |
| --- | --- |
| `0x5D96:0x5D98` | list head (far pointer) |
| `0x5D92:0x5D94` | last-registered record (far pointer) |
| `0x49D6:0x49D8` | far pointer to a counter block (word at `+0x67C`) |

These roles are read from how the code uses them. They are not names from the save format.

### Slot cap and the flag array

- The slot cap is `8` (`cmp byte [P+0xBF], 8` at `0x1F527`). The flag buffer is 8 bytes (the
  count pushed for the call at `0x1F4B0`). So the slot index domain is 0..8, and index 8 is one
  past the buffer.
- **Aliasing hazard (instruction-derived).** The store `mov byte [bp+di-12], 1` at `0x1F4EB`
  writes `bp-12+8 = bp-4` when `di = 8`. That is the low byte of the list cursor
  (`les [bp-4]` at `0x1F4CA`). Slot 8 is assigned only when all eight slots are already flagged,
  and the store then needs a non-zero callee result for that node. Whether that happens, and
  what the cursor does afterwards, is **not established**. Only the instruction is proven.

## Far calls (all three unresolved)

| Site | Target | Notes |
| --- | --- | --- |
| `0x1F4B0` | `0x0AF8:0x16A8` | 8-byte buffer, count 8, byte 0. The fill is unknown. |
| `0x1F4D8` | `0x0AF8:0x0DC0` | Slot byte and `CS:0x1426`. The `jz` reads flags the callee left. Whether it returns a Boolean is not shown: no `AL` test follows. |
| `0x1F55A` | `0x00AC:0x0025` | Passes `P`. |

The literals are image-relative link-time values, as `docs/por-ecl-fixup-probe.md` and
`docs/por-ecl-target-probe.md` show for `0x0AF8`. They cannot be resolved to a segment without a
load-segment fixup, and this probe does not supply one.

## The `savgam` literal (corrected reading)

`GAME.OVR:0x1F565` holds `\x06savgam` (verified in the retail test). The owner at `0x1F42C`
sits directly before it, by layout only. **No operand of the routine equals `0x1F565`** (or its
offset from the entry, `0x139`). The only CS-relative string operand is `CS:0x1426`. It would
match the literal only under a group base of `0x1F565 - 0x1426 = 0x1E13F`, which is not
paragraph-aligned. That is a weak fit, and the base model is not proven. So the layout owner
is **not** a reference to the literal. The earlier note in `docs/por-area-evidence.md` should
be read with this in mind.

## Install integrity

Hashed before and after, in full, under `data/work/por-save-loader/`:

- `install-before.sha256` and `install-after.sha256`: all 153 files under the install.
  `diff` reports them identical.
- Pinned, hashed by the probe before and after the run (`install_unchanged: true`):

| File | Size | SHA-256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |
| `SAVGAMA.DAT` | 13,137 | `abca248371287c43c99e1b34e03394819fca3cf406bed184e7e4fbfe4f0c08f1` |
| `SAVGAMJ.DAT` | 13,137 | `4b64213a9d19d082af6a075b7aa54407c5cfe3883f6ade1f3862283c130d6ca9` |

`SAVGAMA.DAT` and `SAVGAMJ.DAT` are hashed, never parsed. DOSBox and `codewheel.exe` were not
started, and no input was sent. Nothing was written under the install. The run wrote only
under `data/work/`.

## Tests and run

```sh
tools/.venv/Scripts/python.exe -m pytest tests/test_por_save_loader_trace.py -q   # 18 passed
tools/.venv/Scripts/python.exe -m pytest tests/test_por_area_evidence.py tests/test_por_loadpieces_handler.py -q   # 58 passed, 1 skipped
python tools/por_save_loader_trace.py --install "G:/Games/Pool of Radiance/POOLRAD"   # exit 0
```

- Synthetic (no install): field and global extraction, the index-8 hazard and its absence at a
  9-byte buffer, a missing `retf`, an undecodable opcode, determinism, the no-save-claim report
  text, the output refusals (outside `data/work`, inside the install), and the unpinned refusal.
- Retail-gated (runs when the install is present): pins and unchanged install, every negative
  claim, the 99-instruction trace to `retf 4` at `0x1F562`, the `\x06savgam` bytes and the absence of
  any reference to them, the three far-call literals, the field and global sets, the hazard at
  `bp-4`, and the hashes.

## Limits (exact)

- This trace shows what the routine does with its own operands. It does not show who calls it,
  what the three callees do, or what `SAVGAMA.DAT` contains.
- The record size is unknown. Only the accessed offsets (`+0xBF`, `+0x104..+0x107`) are known.
- The slot domain 0..8 is in-memory. It says nothing about how many save files exist.
- The aliasing hazard is an instruction fact. Its reachability and effect are not verified.
- No CoK or DoK method was used. GoldBox was not read for this slice. Every claim is PoR
  instruction evidence.
- `playable: false`, `mappings: []`, `save_offsets_proven: []`, `save_lengths_proven: []`,
  `area_fields: unknown`, `start_entry_fields: unknown`.

## What would settle the save-file question

1. **The three callees.** The `0x0AF8:0x16A8` fill is the step most likely to read files. Decoding
   it, with a load-segment fixup for `0x0AF8`, would show whether a save-file read happens here.
2. **A runtime capture of the arguments** at the `0x1F42C` entry (the record `P`, its slot, and the
   list) during a save load. The capture would also show whether the slot-8 path is reached. It
   needs the input route that `docs/por-geo-run-capture-2026-11-17.md` documents as blocked at
   the protection wheel.
3. **The caller** of `0x1F42C`. A far call from another group needs the segment resolved first.
