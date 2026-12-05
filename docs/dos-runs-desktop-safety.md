# DOS runs and the user's desktop (2026-12-05)

## What happened

During the round-Q DOS runs on 2026-12-05 the user lost mouse input in other applications: Opera and Brave
windows, Discord and the Windows taskbar stopped taking clicks and had to be restarted. Two of three Opera
windows still worked, so it was per-window, not a global mouse lock.

## Evidence (OBSERVED / MEAS)

| time (local) | event | source |
|---|---|---|
| 12:16:05 | Q-D9 visible DOSBox-X window started (`frua-dosbox-x-20261205-121605.log`) | `data\work\dosbox-x\run\` |
| 12:17:06 | the Q-D9 agent called `ShowWindow(SW_RESTORE)` on the DOSBox-X window (it had been minimised), outside the harness | agent transcript |
| 12:17:14 | Brave "stopped communicating with Windows" (Application Hang 1002) | Windows Application log |
| 12:17:19 | Opera, the same | Windows Application log |
| ~12:20 | the user reported it again while the Q-D9 window was still in use; "it stopped until I had you begin working on this again" | user |

Earlier windows the same day: Q-D7 11:56, Q-D8 12:06 (both visible).

## What is NOT the cause, or not shown to be

- The harness itself sends keys with `PostMessage` to our own window and captures with `PrintWindow`; it does not
  use `SendInput`, `SetForegroundWindow`, `AttachThreadInput`, hooks or `ClipCursor`. The conf sets `autolock=false`
  and DOSBox-X's `keyboard hook` defaults to false (`dosbox-x.reference.full.conf`). MEAS (grep of `tools/`).
- No other OpenUA activity matches the earlier browser hangs on 2026-12-03 (06:11 and 23:20): no DOSBox-X log, shot or
  action log in that window. Those hangs (which also hit `claude.exe`, `notepad++.exe` and the NVIDIA control panel)
  have another cause, still UNKNOWN. The SatelliteReign project's `SendInput` use ends on 2026-12-01.

**The mechanism is NOT proven.** HYPOTHESIS: a visible DOSBox-X window on the user's interactive desktop
(SDL window, `priority=higher` default, the agent's ad-hoc `ShowWindow`, forced `taskkill /F` stops) disturbs
input in other top-level windows. The timing link to the visible runs is strong; the exact Win32 path is not.

## Rule from now on

1. **No visible emulator window on the user's desktop** unless the user asks for one. `por_dosbox_run.launch_detached`
   (the only process launcher in `tools/`) refuses `visible=True` unless `OPENUA_DOS_ON_USER_DESKTOP=1`;
   `por_frua_dos.py start --visible` exits 2 with the reason. Test:
   `tests/test_por_dosbox_run.py::test_launch_detached_refuses_visible_without_opt_in`.
2. **Agents never call Win32 window APIs by hand** (`ShowWindow`, `SetForegroundWindow`, `SetWindowPos`,
   `SendInput`, `keybd_event`, `mouse_event`, `AttachThreadInput`, hooks), not on DOSBox-X and not on anything else.
   If the harness cannot do it, the run stops and the agent reports.
3. Live DOS runs are paused until an isolated runner exists (below).

## Way forward (proposed, not built)

Run DOSBox-X where it cannot touch the user's input:

- **A separate Win32 desktop** (`CreateDesktop`, `STARTUPINFO.lpDesktop`): its windows never reach the visible
  desktop and get no user input. Open questions: whether `PrintWindow` gives a real image there (no DWM
  composition on a non-input desktop), and whether `PostMessage` keys must come from a helper process on the same
  desktop. A first test can run entirely off-screen.
- **WSL with a virtual X server** (Xvfb + xdotool + DOSBox-X for Linux): full isolation, needs packages installed
  in WSL (user go-ahead).

## Found and fixed: the stuck Opera window (2026-12-05, later the same day)

- MEAS (read-only survey of every top-level window): the window "(4) Facebook - Opera" (pid 5620) was **visible,
  not hung, and DISABLED** (`IsWindowEnabled` = 0), with no visible window owning it, so no modal dialog was waiting.
  The other two Opera windows were enabled. A disabled window keeps the keyboard focus it had (the user could still
  type in the selected chat) but receives no mouse input: the exact symptom.
- Fix (on the user's request): `EnableWindow(hwnd, TRUE)` on that one window; afterwards enabled = 1, hung = 0.
- Detector: `tools/desktop_input_check.py` lists visible windows that are disabled without a dialog (exit 1), and hung
  windows. `--json FILE` saves the survey; `--fix HWND` re-enables one named window, only if it matches that state.
  Run it before and after any future DOS run, so whether a run disables other apps' windows is MEASURED, not guessed.
- Still UNKNOWN: what disabled the window. Disabling another process's window needs a call in that process (a modal
  dialog it opened and lost) or a cross-process `EnableWindow`; nothing in `tools/` calls `EnableWindow`.
