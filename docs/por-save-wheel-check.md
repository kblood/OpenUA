# Pool of Radiance: saved-game vs. decoder-wheel check (follow-up to slice 9)

**Status: BLOCKED. Saves do not reach a menu without the code word. `playable: false`. Binds no wall cell.**

Follow-up to [por-wall-runtime-capture-attempt.md](por-wall-runtime-capture-attempt.md).
Question: can `SAVGAMA.DAT` or `SAVGAMJ.DAT` (13,137 bytes each) be loaded so that the
protection wheel is never answered?

## Steps attempted (temp copy only)

| Step | Result |
| --- | --- |
| Hash and mtime originals (`SAVGAMA.DAT`, `SAVGAMJ.DAT`, `START.EXE`, `GAME.OVR`) | Recorded before and after; all unchanged. |
| Copy `POOLRAD` to a new `%TEMP%` folder; copy the DOSBox-X build folder | Copy `GAME.OVR` hash matches the install. |
| Run `START.EXE` with a temp-only config (`cycles=fixed 3000`, `mount c` on the temp copy) | Starts. |
| Enter at title | Credits screen. |
| Enter at credits | **Decoder-wheel prompt** ("Use the translation wheel to decipher the code word ... Input the code word"). |
| Escape at the wheel prompt | No change; prompt remains. |

The run stopped at the prompt. Nothing was typed as a code word and no answer was guessed.
Because the wheel comes straight after the credits, before any game menu, the save-load
menu was never reached. The saves were therefore not opened in-game.

## Result

- With the observed boot path (title -> credits -> wheel), neither save can be reached
  without answering the wheel. Escape does not skip it.
- Whether a save file carries a flag that skips the wheel cannot be tested from here,
  because no route into the load menu exists before the wheel.
- No runtime evidence was produced. No code was changed. No patch was applied to
  `START.EXE` or `GAME.OVR`.

## Cleanup

The temp game copy and DOSBox-X folder were deleted after the run. No screenshots or game
data were copied into the repository. Originals re-verified after the run:

| File | Bytes | SHA-256 | mtime |
| --- | --- | --- | --- |
| `SAVGAMA.DAT` | 13137 | `ABCA2483...C08F1` | 2021-03-21 13:43:04 +01:00 |
| `SAVGAMJ.DAT` | 13137 | `4B64213A...30D6CA9` | 2021-03-21 13:43:04 +01:00 |
| `START.EXE` | 65231 | `D825DF2B...0A6B07BD` | 2021-03-21 13:42:56 +01:00 |
| `GAME.OVR` | 206105 | `872964A3...7928614` | 2021-03-21 13:43:04 +01:00 |

## Follow-up

The parent GOG package contains the official codewheel utility at
`G:\Games\Pool of Radiance\codewheel.exe`; the Quick Reference Card describes the
two-symbol/path lookup. A follow-up launched the utility, but window capture timed out after
refreshing the selected window. The prompt symbols have not been captured and no answer was
entered. The save check therefore remains blocked. See
[por-wall-runtime-capture-attempt.md](por-wall-runtime-capture-attempt.md) for the updated path.

If that utility cannot be operated, a manual answer or save file that starts beyond the wheel
would still unblock the runtime capture.

Once the wheel is passed, continue with the wall-bearing area capture described in the
next-actions section of the slice-9 note.

## Limits

- Only one prompt path was observed (title -> credits -> wheel).
- Other possible boot paths (keys at the title screen) were not exercised.
- Nothing here changes the shared CoK rules or the mapping gate in
  [por-mapping-gate.md](por-mapping-gate.md).
