# Pool of Radiance: the bit layout of the plane-3 direction field (static, observe-only)
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: STATIC-PROBE-ONLY. `playable: false`. No door, passability or movement rule is proven.**
Tool: [`tools/por_plane3_field_layout_probe.py`](../tools/por_plane3_field_layout_probe.py). Tests:
[`tests/test_por_plane3_field_layout_probe.py`](../tests/test_por_plane3_field_layout_probe.py) (31 tests:
26 synthetic with falsifiers, 5 retail-gated; all 31 pass with the pinned install present).
Output (git-ignored): `data/work/por-plane3-field-layout-probe/por_plane3_field_layout_probe.json` and `..._report.md`.

This follows [por-door-reader-branch-probe.md](por-door-reader-branch-probe.md). That probe named the
consumers of the plane-3 reader. This one reads the bit layout the writer, clearer and reader share,
and the shape of the reader's gate, straight from the decoded arms, and checks that the four routines agree.

## Pins

| file | size | sha256 |
| --- | ---: | --- |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` |

Both matched before and after the run. Unpinned input is refused (no override). Read-only.

## Answer

The bytes give a fixed bit layout and a fixed branch shape per direction. They do **not** name a runtime action.

1. **Layout (E1).** The plane-3 byte at `[row*16 + col]` (`row` = `[bp+8]`, `col` = `[bp+10]`) holds four aligned
   2-bit pairs. The direction byte `[bp+6]` selects one pair: `0 -> bits 0-1 (0x03)`, `2 -> bits 2-3 (0x0C)`,
   `4 -> bits 4-5 (0x30)`, `6 -> bits 6-7 (0xC0)`. The writer, the clearer and the reader use the same pair
   for each of the four directions. No other direction value touches plane 3.
2. **Writer `0x167D4` (E1).** Sets the selected pair to `01` and keeps the other bits. It runs only when
   `row` and `col` are in `0..15` (signed compares, `0x167D7`-`0x167E9`) and `dir` is in `{0,2,4,6}`. Any other
   case takes the no-op edge to the epilogue (`0x168FD`).
3. **Clearer `0x166CB` (E1).** Sets the selected pair to `00`, for `dir` in `{0,2,4,6}`. It has **no** range gate:
   the index is not checked, so an out-of-range `row`/`col` would address other bytes. The callers pass party bytes (below).
4. **Reader `0x2EC47` (E1).** Returns the selected pair's value (`0..3`) only after two gates. Every other path returns
   `1`, which is the default stored at `0x2EC9A` (`c6 46 fe 01`). So **`R == 1` has three sources**: a field value of 1,
   a zero nibble from the gate helper (item 5), and a direction outside `{0,2,4,6}`. Returning 1 is not passability.
5. **The reader's gate is a different field (E1).** Helper `0x2ED72` reads a nibble from **planes 0 and 1**, not plane 3:
   dir 0 = high nibble of plane 0 (`+0x000`), dir 2 = low nibble of plane 0, dir 4 = high nibble of plane 1 (`+0x100`),
   dir 6 = low nibble of plane 1. Zero returns the default. For a direction outside the four, the helper returns
   its uninitialised `[bp-1]`, but the reader's dispatch then falls through to the default `1`, so the reader still returns `1`.
6. **Plane-3 census (E1, decoded walks).** Eight stores to `es [di+0x300]` exist, all in group `0x166CB`
   (four in the writer, four in the clearer). Twelve loads exist: four each in the writer, the clearer and the reader.
   No other decoded store to `+0x300` was found in the group walks. Two values are stored: `01` (the writer's OR) and `00`
   (the clearer). Values `2` and `3` are never produced by code in these routines.
7. **Callers (E1 producers; E2 slot assignment where noted).**

   | site | in | callee | direction argument | row / col argument | gate seen |
   | --- | --- | --- | --- | --- | --- |
   | `0x16B5C` | `0x1695F` | writer | `DS:6AAF` | `DS:6AAE` / `DS:6AAD` | `[bp-6] != 0` (jz at `0x16B4D`) |
   | `0x16C28` | `0x16BAA` | writer | `DS:6AAF` | `DS:6AAE` / `DS:6AAD` | `[bp-6] != 0` (jz at `0x16C19`) |
   | `0x16B9A` | `0x1695F` | writer | **computed**: `(DS:6AAF + 4) mod 8` (`add 4`, `cwd`, `idiv` by 8, `xchg`) | computed from `DS:6AAE` and register `DX` (E2) | same fall-through |
   | `0x16C66` | `0x16BAA` | writer | computed, same shape as `0x16B9A` | computed (E2) | same fall-through |
   | `0x17558` | `0x17438` | clearer | `DS:6AAF` | `DS:6AAE` / `DS:6AAD` | call to far `0AF8:0C10` returns ZF=1 (jnz at `0x17549`; callee body not decoded) |
   | `0x17697` | `0x17438` | clearer | `DS:6AAF` | `DS:6AAE` / `DS:6AAD` | same far gate (`0x17688`) |

   The `DS:6AAD`/`6AAE`/`6AAF` mapping is the party position and direction bytes named by the reader-branch probe.
   This probe takes that naming as input and does not re-prove it. The `[bp-6]` local has no decoded origin (E2/U).
   The neighbour write's direction is an E1 arithmetic result. Whether `(dir+4) mod 8` means "the opposite side of the
   edge" depends on a direction numbering the bytes do not state; it is a reading, not a finding.

## What this says about "action" and "branch behaviour"

- **Branch behaviour per value** is now pinned for the reader's *shape* (E1): value `1` is ambiguous; value `0` and
  values `2`/`3` reach the consumer arms documented in the reader-branch probe. Those consumer arms are unchanged here.
- **Runtime action** is not identified. The writer and clearer act on the party's own cell and direction, which is
  consistent with a door or wall-marking effect, but nothing in these bytes says what event calls them.
  The trigger for group `0x166CB` remains open (see the caller and indirect probes).
- **Values 2 and 3** are never *stored* by the routines here. The door docs record that plane 3 is filled from
  GEO block data by a loader this probe does not decode, so `2`/`3` may still occur as initial data. That is open.

## Evidence classes

- **E1, byte-exact.** Read from the decoded row or the arm's own instructions; checked by the tool's extraction.
- **E2, decoded, conditional.** A producer is decoded, but its value depends on a register or local set outside the block.
- **E4, identity assumption.** The reader identity `03D5:002F -> 0x2EC47` is carried from
  `por_door_caller_probe.py`. It is written into the JSON as `"evidence": "E4"` and not re-proven here.
- **U, unresolved.** Named in the open list.

## Checks (all True on the pinned install)

| check | result |
| --- | --- |
| writer, clearer, reader, gate helper: each has exactly dirs `{0,2,4,6}` and every arm ok | True, True, True, True |
| writer, clearer, reader and gate agree on pair mask and shift for each dir | True |
| reader calls `0x2EC16` then `0x2ED72`, each followed by `or al,al` (`08c0`) | True |
| reader default `[bp-2] = 1` at `0x2EC9A` | True |
| plane-3 stores confined to group `0x166CB` | True |

## Limits the parent should keep

1. **No trigger.** Nothing shows a call ran or what a value meant in play.
2. **The reader identity is E4.** If `03D5:002F` is not `0x2EC47`, the reader rows are about another callee.
3. **Range helper and far routines.** `0x2EC16` is analysed only by its return shape. `0AF8:0C10`, `03D5:002A`
   and the others are not decoded.
4. **Census scope.** Decoded walks of group bodies (closure plus prologue sweep), about 94.6% of group-body bytes.
   START.EXE was not included in the plane census. Not exhaustive.
5. **Compass names.** `por-geo-door-semantics.md` labels the masks `W/S/E/N`. The bytes give only the direction
   numbers `0/2/4/6`. Those compass names are not established here.
6. **Clearer range.** The clearer does no range check. Whether its callers ever pass an out-of-range cell is not decoded.
7. **Other titles.** No GoldBox, CoK or COAB material was used. Nothing here is PoR semantics beyond the bytes listed.

## Open edges

- The trigger for group `0x166CB` and for the callers that set `[bp-6]` and the far gate `0AF8:0C10`.
- The writers of planes 0 and 1 (the gate nibbles). None was found in the three routines.
- Whether `2`/`3` in plane 3 come from GEO data and how the loader fills the buffer.
- Runtime. No dump, trace or emulator run; the copy-protected runtime path is unavailable
  ([por-wall-runtime-capture-attempt.md](por-wall-runtime-capture-attempt.md)).

## Commands and results

Run on this checkout, Windows, Python 3.13 with the repo venv (`tools/.venv`).

```sh
# 1. Probe run, read-only on the pinned install, output under data/work
tools/.venv/Scripts/python.exe -I tools/por_plane3_field_layout_probe.py \
    --install data/work/por-geo-run/POOLRAD -o data/work/por-plane3-field-layout-probe
#   -> "wrote data\work\por-plane3-field-layout-probe", exit 0

# 2. Focused tests (26 synthetic + 5 retail-gated; the install is present so none skipped)
tools/.venv/Scripts/python.exe -I -m pytest tests/test_por_plane3_field_layout_probe.py -q -p no:cacheprovider
#   -> 31 passed

# 3. Neighbouring door-probe tests (regression check; none of those files were edited)
tools/.venv/Scripts/python.exe -I -m pytest tests/test_por_door_reader_branch_probe.py \
    tests/test_por_door_caller_probe.py tests/test_por_door_indirect_probe.py -q -p no:cacheprovider
#   -> 70 passed

# 4. Pins unchanged
sha256sum data/work/por-geo-run/POOLRAD/GAME.OVR data/work/por-geo-run/POOLRAD/START.EXE
#   -> the two hashes in the Pins table
```

## Side effects and scope

- New files only: `tools/por_plane3_field_layout_probe.py`, `tests/test_por_plane3_field_layout_probe.py`,
  `docs/por-plane3-field-layout-probe.md`. Outputs are under `data/work/por-plane3-field-layout-probe/` (git-ignored).
- No existing tracked file was edited. The imports read `por_farcall_resolve`, `por_loadpieces_handler` and
  `por_door_caller_probe` only.
- Read-only on `data/work/por-geo-run/POOLRAD/GAME.OVR` and `START.EXE`. No write to any retail file.
- No emulator, DOSBox, Hatari, GameLink, codewheel or GoldBox tooling was run.
- `__pycache__` directories were created by the imports; they are git-ignored.
- Nothing committed or pushed.
