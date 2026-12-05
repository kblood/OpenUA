# Frozen windows on the user's desktop: what happened, how to fix it, how to avoid it

Written for any AI agent (or person) working on this PC. Read it before running an emulator or any tool that opens
windows, and whenever the user says a window "won't take clicks".

## TL;DR

- **Symptom:** a window (Opera, Brave, Discord, possibly the taskbar) ignores the mouse: no tabs, no buttons. Typing
  may still work in the field that had focus. Other windows of the same app can still work.
- **Cause found:** Windows had the window marked **DISABLED** (`IsWindowEnabled` = 0), with no dialog open to explain
  it. A disabled window gets no mouse input but keeps its keyboard focus. It is not hung or crashed.
- **Fix, no restart needed:**
  ```
  python C:\Modding\OpenUA\tools\desktop_input_check.py            # find it (exit 1 if one is stuck)
  python C:\Modding\OpenUA\tools\desktop_input_check.py --fix HWND  # re-enable that one window (hex id from the report)
  ```
  Verified 2026-12-05: the stuck Opera window worked again at once; the user confirmed it.
- **What disabled it:** UNKNOWN. It happened while this project's agents had visible DOSBox-X test windows open on the
  user's desktop (details below). So: **no visible emulator windows on the user's desktop, and no hand-made Win32
  window or input calls.**

## What happened (2026-12-05)

| time (local) | event | source |
|---|---|---|
| 11:56, 12:06 | Q-D7 and Q-D8 test runs: a visible DOSBox-X window each, started with `tools/por_frua_dos.py start --visible` | `data\work\dosbox-x\run\` logs |
| 12:16:05 | Q-D9 run started, visible DOSBox-X window | run log |
| 12:17:06 | the Q-D9 agent found the DOSBox-X window minimised and called `ShowWindow(SW_RESTORE)` on it **by hand**, outside the harness | agent transcript |
| 12:17:14 / 12:17:19 | Windows logged Brave, then Opera, as "stopped communicating" (Application Hang 1002). The user had force-closed them | Windows Application event log |
| ~12:20 | it happened again in one of three Opera windows while the run was still going; the user saw it stop when the runs stopped | user |
| later | read-only survey: that Opera window was visible, not hung, DISABLED, owning no visible window. `EnableWindow(hwnd, TRUE)` on it fixed it | `tools/desktop_input_check.py` |

Earlier, unrelated: Brave and Opera also hung on 2026-12-03 at 06:11 and 23:20 (with `claude.exe`, Notepad++ and the
NVIDIA control panel). No OpenUA run was active then, so something else was involved that time. UNKNOWN.

## What is known and what is not

- KNOWN: the stuck state is "disabled", and re-enabling fixes it (MEASURED and fixed live).
- KNOWN: the OpenUA harness sends keys only with `PostMessage` to its own DOSBox-X window and takes screenshots with
  `PrintWindow`. It does not use `SendInput`, `SetForegroundWindow`, `AttachThreadInput`, hooks, `ClipCursor` or
  `EnableWindow` (grep of `tools/`). The DOSBox-X conf has `autolock=false`; `keyboard hook` defaults to false.
- NOT KNOWN: what disabled the Opera window. An app's window is normally disabled by the app itself while it shows a
  modal dialog, or by some process calling `EnableWindow` on it. The strongest lead is timing: the visible test windows
  and an agent's hand-made `ShowWindow` call. That is a correlation, not a proof.

## How to avoid it (rules in force)

1. **No visible emulator windows on the user's desktop** unless the user asks for one.
   `tools/por_dosbox_run.py` `launch_detached` (the only process launcher in `tools/`) refuses a visible window unless
   `OPENUA_DOS_ON_USER_DESKTOP=1` is set; `por_frua_dos.py start --visible` then exits 2 with the reason. Never set
   that variable on your own initiative. Test: `tests/test_por_dosbox_run.py::test_launch_detached_refuses_visible_without_opt_in`.
2. **Never call Win32 window or input functions by hand** on any window: `ShowWindow`, `SetForegroundWindow`,
   `SetWindowPos`, `EnableWindow`, `SendInput`, `keybd_event`, `mouse_event`, `AttachThreadInput`, hooks,
   `ClipCursor`. If the harness cannot do something (for example, the window got minimised), stop and report.
   The one exception is `desktop_input_check.py --fix`, run when the user asks for a stuck window to be fixed.
3. **Run the detector before and after any test that opens windows**:
   `python tools/desktop_input_check.py --json <run folder>\desktop-before.json`, then `desktop-after.json`. Exit 1 after
   the run means the run left a window disabled. Report it, and fix it only with the user's agreement.
4. **Live DOS runs are paused** until they run somewhere that cannot touch the user's input:
   - a separate hidden Win32 desktop (`CreateDesktop` + `STARTUPINFO.lpDesktop`). To test: whether `PrintWindow` gives a
     real image there, and whether keys must come from a helper process on that desktop. Nothing appears on screen.
   - or DOSBox-X for Linux in WSL with a virtual X server (Xvfb + xdotool). Needs packages installed, so the user's
     go-ahead first.

## If the user reports a frozen window

1. Run `python tools/desktop_input_check.py` (read-only). It prints each `DISABLED (ignores mouse)` window with its
   HWND, process and title, plus any `HUNG` window.
2. If the window they mean is listed as DISABLED, and they want it fixed: `--fix <HWND>`. It only acts on a window that
   is visible, disabled and owns no visible dialog, then prints `re-enabled ... enabled=1`.
3. If it is listed as HUNG instead, the app's thread is stuck. Re-enabling won't help; the app needs to be closed
   (the user's decision).
4. If nothing is listed, the cause is something else (for example a mouse capture or an overlay). Report what you see.
   Do not experiment with window calls.
5. Check what was running at the time (test windows, other agents' runs) and add a row to the table above.
