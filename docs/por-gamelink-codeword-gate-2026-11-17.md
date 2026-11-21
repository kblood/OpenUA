# Pool of Radiance: GameLink run stops at the code-wheel gate (2026-11-17)
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: blocked before any GEO load. No input was delivered. `playable: false`. `mappings: []`.
No GEO open or seek was observed. This is not an area mapping.**

Companion of [por-geo-run-capture-2026-11-17.md](por-geo-run-capture-2026-11-17.md) (the earlier
boot-only debugger run) and [por-geo-capture-aid.md](por-geo-capture-aid.md) (the checklist).

## What was attempted

Goal: drive a DOSBox-X run of Pool of Radiance through the focusless GameLink client until the first
`GEO<n>.DAX` load, then record the observed seek.

- Emulator: GoldBox candidate build `dosbox-x-v2026.07.02` (pinned minimal GameLink fix), SHA-256
  `3f548183dc0e937482b531cf72c024108636af822f2c89e19e757a318cc4d509`, matched against
  `build/dosbox-gamelink-cok-creation-20261015-a/manifest.json` `candidateSha256`. Not modified.
- Mode: headless GameLink master (`dosbox_x_debugbox_probe.ps1 -GameLink -RunDirect -LoadFixKb 64`),
  SDL dummy video/audio, hidden process, `-DosLogFile` (DOS FILES channel). No visible window.
- Guest: `START.EXE` in a temporary copy of the retail `POOLRAD` folder
  (`data/work/por-geo-run/POOLRAD`). No debugger commands were issued in this run.
- Input: none sent. The run stopped at the copy-protection screen before any key was delivered.
- Process: one owned DOSBox-X PID (34644), stopped by exact PID after capture. The GameLink mapping
  was absent afterwards.
- Not touched: `codewheel.exe` PID 40708 (`G:\games\pool of radiance\codewheel.exe`), still running.
  Nothing under `GoldBox`, `G:\Games` or the OpenUA tree was written, apart from `data/work`.

## Observations

| Item | Observed | Evidence |
| --- | --- | --- |
| GameLink session came up headless | yes; frame 640x400, program `START` after load | `run1/probe-process.json`, `run1/probe_shot.png` |
| Loading screen | `LOADING...PLEASE WAIT` | `run1/probe_shot.png` |
| Code-wheel protection gate | `USE THE TRANSLATION WHEEL TO DECIPHER THE CODE WORD ... INPUT THE CODE WORD:` | `run1/poll2_05.png` (frames `poll2_00..05` are one static screen, hash `e7a9ee96ccd3`) |
| DOS opens in the run (not ordered against frames) | `POOL.CFG`, `GAME.OVR` (AH=3D), `COMSPR.DAX` (78 opens), `TITLE.DAX` (6, from log line 279), `SQRPACI.DAX` (6), `8X8D1.DAX` (6), `ITEMS` (3) | `run1/dos-files.log`, 290 lines |
| Any `GEO*.DAX` open | **none** | `grep -i geo run1/dos-files.log` returns nothing |
| Overlay seeks | not observed (no debugger; the file log has no seek records) | — |

`TITLE.DAX` opens start at log line 279 of 290, near the end of the log. I did not correlate those opens
with frames, so this run makes no claim about whether a title screen was shown before the gate. The
last captured frame is the gate itself, and no game menu was observed. The gate sits before any game
menu this run reached, so the `CHRDATA*.SAV` party saves cannot be used until the gate is passed.

## Why I stopped

The gate asks for a word that is read from the physical translation wheel. The only wheel helper on
this machine is `codewheel.exe` (PID 40708), and the task said not to touch it. I did not look up,
guess, or script a code word, and I did not patch the executable or the check. Any of those would
mean getting past the protection rather than running the game. The run therefore cannot reach the
first GEO load without a decision from the owner.

## Pins

| File set | Before | After run | Result |
| --- | --- | --- | --- |
| Retail `GAME.OVR`, `START.EXE`, `GEO1..8.DAX` (`G:\Games\Pool of Radiance\POOLRAD`) | matches `data/work/por-geo-run-pins-before.txt` | `data/work/por-gamelink-run/retail-pins-after-run1.txt` | identical (10 of 10) |
| Temp copy (`data/work/por-geo-run/POOLRAD`) | matches retail | `data/work/por-gamelink-run/copy-pins-after-run1.txt` | identical (10 of 10) |

## Process note

- **Shared session.** An untracked, read-only check from another agent in this repo,
  [por-gamelink-live-check-2026-11-17.md](por-gamelink-live-check-2026-11-17.md), reports reading
  this same PID 34644 by framebuffer (sequence 102, code-word prompt, no input sent) and by a 1 MiB
  memory dump. I did not run that check, and this note does not establish its timing relative to my
  launch. It is a second reader of one GameLink singleton, not a second session, and it did not
  change the run's observations.

While polling frames I passed a `/c/...` path to a Windows Python subprocess. It wrote ten duplicate
frames under `C:\c\Modding\OpenUA\...`. I deleted that stray directory (it held only this run's
duplicates) and recaptured with native `C:\...` paths. The `run1/poll2_*.png` set is the valid one.

## What this does and does not establish

- **Establishes:** the GameLink headless launch works on this machine for this build, and frame
  capture works. The game reaches the code-wheel gate (the last frame captured), and no `GEO*.DAX`
  open appears in the log up to that point.
- **Does not establish:** any input delivery to the game (none was sent), any GEO open or seek, any
  overlay-owner stop, any TOC block binding, or any area meaning.

## Next step (needs an owner decision)

Options, in order of how little they assume:

1. The owner reads the wheel for this temporary copy and provides the code word in the conversation.
   It would then be typed through GameLink into the copy only. The word is not saved to the repo.
2. The owner accepts a different route to the game, for example a runtime with the check already
   passed. This requires that choice to be made by the owner.

Once past the gate, the remaining work is: a GameLink keypress route to a saved party (`CHRDATA*.SAV`
present in the folder), debugger stops on `INT 21h AH=42` and `AH=3D` for the `GEO<n>.DAX` name (which
the headless probe does not currently issue), and the check with `por_geo_capture_aid.py check`.
