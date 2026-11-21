# Pool of Radiance: offline binding audit (GEO block, WALLDEF slot, start entry)

**Status: no proof path found offline. `playable: false`. `mappings: []`. No tool and no tests added.**

Question: can PoR-owned bytes, or the verified retail files, bind any of these without the
protection-wheel interaction?

1. GEO TOC block -> in-game area.
2. WALLDEF record / slot -> 8X8D tile.
3. The original start entry (area, cell, facing).

Answer: **no.** Each binding needs either a caller's argument values from a run, or a decoded
field whose meaning is already established. Neither exists in the repo or in the install. Nothing
below is a mapping. No code was added, because no discriminating test could be written against
the evidence that exists.

## What was checked (2026-11-17)

| Source | What it gave | Binds? |
| --- | --- | --- |
| `docs/por-area-evidence.md` (GEO literal's layout owner) | Layout owner `GAME.OVR:0x2F6FF` is the WALLDEF wrapper, not the GEO loader (START stub 6 enters it). The GEO literal is read by the GEO fill at `0x2F9BE`. No `E8` near call found. The WALLDEF wrapper's argument reads `[bp+6]` (compare 1..3) and `[bp+8]` (compare 0..10) are not traced to a caller. | No |
| `docs/por-geo-run-capture-2026-11-17.md` | One boot-only debugger run. Group-29 read confirmed; owner and GEO open not reached. | No |
| GEO block layout (`tools/por_map.py`, `decode_gen1_geo`) | 1026 bytes: a size word, then four 256-byte planes, a 16x16 grid. The block has **no area field**. Plane 2 is kept raw and its consumer is not established (`docs/por-geo-descriptor-probe.md`). | No |
| ECL header (`docs/por-ecl-decoder.md` sections 1-2) | Magic `0x1388` plus five far pointers (slot 4 = `0x9A5E` in block 20). These are event-routine vaddrs, not a start cell. The CoK entry invariant fails. | No |
| LOAD_PIECES census (`docs/por-loadpieces-census.md`) | Operands decoded. The set and the WALLDEF-to-block binding are hypotheses only. | No |
| WALLDEF index readings (`docs/por-index-relation.md`, `docs/por-mapping-gate.md`) | Outcome `unresolved`. Every reading fails a gate. | No |
| 8X8D blocks (`docs/por-8x8d-blocks.md`) | 44 of 45 blocks pass the standard-frame check. No block is bound to a WALLDEF slot. | No |
| `SAVGAMA.DAT` / `SAVGAMJ.DAT` (13,137 bytes each) | Still not parsed. A static trace of the nearby routine at `GAME.OVR:0x1F42C` shows it never reads a save byte; it appends an in-memory record and calls three unresolved far routines. The `savgam` literal at `0x1F565` is unreferenced by that routine. | No (layout unknown) |
| `CHRDATA*.SAV` / `CHRDATJ*.SAV` (285 bytes) | Character records, not checked for location fields. | No |
| `GAME001.DAT` | Not in the PoR install. Its byte 48 is an OpenUA design field, not PoR evidence. | No |
| CoK / DoK / GoldBox sources | Used only as the cited rules for comparison. No PoR fact is taken from them. | No |

### Install integrity

The install was hashed before any access (153 files, `sha256sum`) and again after the reads
above. The two manifests are identical. The manifests are in `%TEMP%`, outside the repo.
The DOSBox-X process and `codewheel.exe` were not started, and no input was sent. GoldBox was
not written to.

## Why each binding is blocked

- **Block -> area.** The GEO block cannot name its own area. The only link is the caller of the
  GEO fill (`GAME.OVR:0x2F9BE`, the reader of the GEO literal), which is not identified. The stub
  scanner lists group 29 only as a partial row (7 of 8) and does not accept it (see
  `docs/por-wall-group29-target-probe.md`). A static route needs the INT 3F dispatch for group 29 and
  every group that could call it. That has not been decoded. `0x2F6FF` is not a GEO loader.
- **WALLDEF -> 8X8D.** The set for each `LOAD_PIECES` call is not established for PoR. The
  index readings are not supported by the 8X8D item counts. There is no screen to test against,
  and the capture route is blocked at the protection wheel.
- **Start entry.** The ECL header holds event vaddrs, not a start cell. `START.EXE` and
  `GAME.OVR` contain no recognised start constant. The save files remain unparsed, and a save is
  not the start. The nearby routine at `0x1F42C` is not shown to read them.

## Highest-value next evidence (offline first)

1. **Resolve the registration routine's callees.** The routine at `GAME.OVR:0x1F42C` passes an
   8-byte stack buffer to `0x0AF8:0x16A8`, then calls `0x0AF8:0x0DC0` and `0x00AC:0x0025`.
   Their segment literals require a load-segment fixup. Resolve these targets from PoR-owned
   overlay tables before deciding whether any reads a save file. The registration routine itself
   proves no save offsets or lengths.
2. **Trace the GEO-fill caller.** Resolve which routine calls `GAME.OVR:0x2F9BE` (the GEO fill that
   reads the literal at `0x2F994`), by decoding INT 3F dispatch for group 29 across the group table.
   The discriminator: a caller whose argument values for the GEO fill are constant or derivable. The
   WALLDEF wrapper's `[bp+6]` and `[bp+8]` are a separate question and are not used here.
3. **Runtime, only once the input route is verified.** The first in-game GEO open, with its
   argument values, as in `docs/por-geo-run-capture-2026-11-17.md`. This is out of scope here
   (no input is sent, and the codewheel is not touched).

## Not claimed

- No GEO block is bound to an area, and no start area, cell or facing is recorded.
- No WALLDEF slot is bound to an 8X8D tile, and no set is assigned.
- No `playable` module, no visual equivalence with the DOS game.
- The save files are not parsed, and no format is assumed for them.

## Changes

This audit now incorporates the `por-save-loader-trace` result. No retail file or GoldBox file
was modified, and nothing was committed or pushed.
