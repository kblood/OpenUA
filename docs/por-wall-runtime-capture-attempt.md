# Pool of Radiance wall mapping: runtime capture attempt (slice 9)

**Status: BLOCKED AT COPY PROTECTION. No gameplay view reached. `playable: false`. Binds no wall cell.**

Goal: reach a normal gameplay view that shows a wall cell whose raw-index and CoK-derived
8X8D mappings predict different art, then compare the rendered tile with the retail screen.
Companions: [por-mapping-gate.md](por-mapping-gate.md), [por-wall-candidates.md](por-wall-candidates.md),
[por-runtime-capture-assessment.md](por-runtime-capture-assessment.md).

## What was attempted

| Step | Result |
| --- | --- |
| Locate a DOSBox-X binary | Found the read-only build under GoldBox `build/dosbox-gamelink-cok-creation-20261015-a/` (DOSBox-X 2026.07.02, x64 SDL2). Copied its folder to temp; nothing written to GoldBox. |
| Temp retail copy | `G:\Games\Pool of Radiance\POOLRAD` copied to `%TEMP%` (153 entries, 77 MB). `GAME.OVR` in the copy matched the install byte-for-byte. |
| Config | Temp-only `run.conf`: `mount c` the temp copy, `c:`, `start.exe`, `cycles=fixed 3000`, SDL surface output. |
| Boot | `START.EXE` runs. Window captured by window handle (`PrintWindow`), not full desktop. |
| Reached screen | The in-game **copy-protection decoder wheel** ("Use the translation wheel to decipher the code word ... Input the code word"). |

The emulator was then stopped, the temp game copy was deleted, and the retail install was
re-checked: `GAME.OVR` mtime still 2021-03-21 (SHA-256 prefix `872964A32CEF0FC3`).

## Blocker

The game cannot pass the protection wheel without the code word. The GOG package includes
`G:\Games\Pool of Radiance\codewheel.exe`, the official codewheel utility, and the Quick
Reference Card explains the two-symbol/path lookup. The utility was launched during follow-up,
but its window could not be captured after a refreshed retry; no prompt symbols or code word
were entered or recorded. This run therefore remains blocked at the wheel. Two routes remain
out of scope:

- Patching the protection check (`tools/patch_pool_protection.py` in GoldBox) produces a patched
  binary. Not allowed here.
- Typing a code word taken from a research note or a derived key is not a normal route from the
  user's own copy and was not used.

No saved game was loaded. The copied `SAVGAMA.DAT` / `SAVGAMJ.DAT` were not tested, because
the wheel appears before the game's normal menus and this run did not confirm that a save can
bypass it. Testing that is the first unblocked check (see Next actions).

Follow-up: [por-save-wheel-check.md](por-save-wheel-check.md) records the save test. The wheel
appears straight after the credits, Escape does not skip it, and no save menu was reached.

## What is still unknown

- Whether the wheel is shown on every start, or only on new game / first load. Not tested.
- Which normal in-game route puts the party in a wall-bearing area (`ECL1..8` / `WALLDEF1..8`).
- Whether the emulator debugger (`Debug` menu) can break on the `LOAD_PIECES` path without
  a patched binary. Not tested.

## Next actions

1. **Next action:** capture the actual prompt symbols/path from a temp-only run, then use the
   installed official codewheel utility and its documented lookup. If the UI remains inaccessible,
   use a user-supplied manual answer or save that starts past the wheel. No code word is recorded here.
2. Once past the wheel: from the temp copy, create a party (normal menu), walk to a dungeon
   area that contains a WALLDEF block with a known record (see `por-wall-candidates` retail run
   for block/record data), and capture the screen with DOSBox-X's own capture (`Capture` menu)
   to `%TEMP%`, outside the repo.
3. Decode the captured screen palette indices and compare them against the candidate tiles
   from `tools/por_wall_candidates.py` for the raw and CoK-subtracted readings. Record only
   offsets, hashes and brief byte evidence.
4. Use the emulator debugger (or INT 3F capture) to record the archive, block, record, facet and
   column value for the cell that was drawn.

## Limits

- No pixel comparison was made. No wall cell was identified on screen.
- The mapping gate in [por-mapping-gate.md](por-mapping-gate.md) still selects no reading.
- No copyrighted screenshots, decoded images, or game data are stored in the repository.
  The capture PNG (window only) exists only in `%TEMP%` and was not copied into OpenUA.
- `playable: false`; nothing here changes the shared CoK rules.

## Reproduction

1. Copy `POOLRAD` to a new temp folder (never run from the install).
2. Copy the DOSBox-X folder from a local build to a second temp folder.
3. Write a config with `mount c <temp game>`, `c:`, `start.exe` and run
   `dosbox-x.exe -conf <config> -noconsole -fastlaunch -nopromptfolder`.
4. Capture the window by handle with `PrintWindow`, not the full desktop.
