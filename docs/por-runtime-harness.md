# Pool of Radiance runtime harness (M1): verified mechanism, scripts, procedure

**Status: M1 MECHANISM VERIFIED BY HAND (2026-11-19). Keyboard input by PostMessage is verified live
(V8, same day). The scripts are UNTESTED LIVE as a whole until the orchestrator runs them. `playable: false`.**

- The mechanism (section 0) was observed live by the orchestrator on 2026-11-19: GameLink master in
  a visible window, a save-state load through the DOSBox-X Win32 menu by PostMessage, a PrintWindow
  capture without focus, and guest keys by PostMessage (V8). Those observations are **verified-live**;
  the evidence is the orchestrator's observation, not a file in this checkout.
- The four scripts (`tools/por_dosbox_run.py`, `tools/por_dosbox_ui.py`, `tools/por_m1_capture.py`,
  `tools/por_survey.py`) have **synthetic tests only**. The work that wrote them did not start, stop,
  message or capture any DOSBox-X process or window. The user's own DOSBox-X (PID 22556) was not touched.
  The live DOSBox-X used by the orchestrator (PID 23012 at the time) was not touched either.
- Nothing here is a capture result. The M1 gate is passed only when the orchestrator's live run
  produces a `window.png` that visibly shows the saved state (section 1).

Plan reference: `docs/por-conversion-plan.md`, milestone M1. Companion notes:
`docs/por-gamelink-client.md` (client), `docs/por-gamelink-codeword-gate-2026-11-17.md`
(headless run that reached the code-wheel gate), `docs/dosbox-x-savestates.md` (user's save states).

## Claim labels

- **verified-live**: observed by the orchestrator in a live DOSBox-X session on 2026-11-19. The
  evidence is that observation (quoted in each row); it is not reproducible from files here.
- **verified**: checked in this checkout by reading the binary, the config, a save file, or the
  launcher's own tests.
- **documented**: stated in a repo doc, the GoldBox probe, or a DOSBox-X doc/search result. Not
  reproduced here.
- **hypothesis**: plausible from the above, not checked.

Sources read (all read-only): `data/work/dosbox-x/dosbox-x.exe` (strings, `grep -a`),
`dosbox-x.reference.full.conf`, `CHANGELOG.txt`, `README.txt`, `pool-dosboxx.conf`, the
save files under `data/work/dosbox-x/` (zip entries via Python `zipfile`);
`GoldBox/tools/dosbox_x_debugbox_probe.ps1`; `GoldBox/docs/engine/research/dosbox-x-gamelink-automation.md`.

`dosbox-x.exe -help` was **not** run. The option table is the same text as in the binary's
strings. The binary strings were used instead.

---

## 0. Verified facts (live, 2026-11-19)

| ID | Fact | Label | Evidence |
| --- | --- | --- | --- |
| V1 | GameLink F9 and Ctrl+F9 do **not** trigger DOSBox-X host hotkeys. F9 reached the guest as an ordinary keypress. Ctrl+F9 is `Quit from DOSBox-X` in this build's menu. The DOSBox-X host key is F11 (F11+S save state, F11+L load state, F11+C config). GameLink keys therefore cannot press the host key. | **verified-live** | Orchestrator's live key test (F9 became a guest key in the headless `output=gamelink` run, V6); the menu item `Quit from DOSBox-X` (id 4100) listed in V2. |
| V2 | The DOSBox-X window has a real Win32 menu bar. Enumerated with GetMenu, GetSubMenu, GetMenuItemCount, GetMenuString(MF_BYPOSITION = 0x400) and GetMenuItemID. Capture menu: `Save state F11+S` (id 5203), `Load state F11+L` (id 5204), and a `Select save slot` submenu with `Slot 1 [Program: START] (2026-11-19 20:21) - PoR` (id 4348) through `Slot 10` (id 4357; `Slot N [Empty slot]` when empty). Others: `Quit from DOSBox-X` 4100, `Pause emulation` 4109, `Reset virtual machine` 4096. | **verified-live** | Orchestrator's live menu enumeration, 2026-11-19. |
| V3 | `PostMessage(hwnd, WM_COMMAND = 0x111, wParam = menu id, lParam = 0)` to the DOSBox-X main window works **without focus**. Posting 5204 loaded slot 1: the screen went from the credits screen to the game's main menu (`CREATE NEW CHARACTER / ADD CHARACTER TO PARTY / LOAD SAVED GAME / EXIT TO DOS`). | **verified-live** | Orchestrator's live load, 2026-11-19. |
| V4 | `PrintWindow(hwnd, hdc, flags = 2)` (PW_RENDERFULLCONTENT) captures the DOSBox-X window **without focus**: 656x459 including the menu bar and borders for a 640x400 client area. | **verified-live** | Orchestrator's live capture, 2026-11-19. |
| V5 | GameLink master works in a **visible** window started with `-conf pool-dosboxx.conf -set "sdl gamelink master=true"` (output stays `overlay`). `por_gamelink.py status` returns version 4, program START, ram_size 16777216, flags 0x04. `dump-memory` of the first 1 MiB works (about 49% non-zero bytes after the state load). In this mode **no frame is published** (frame format 0). Frames and keys work only with `output=gamelink`, which is headless (no menu), so no state load is possible there. | **verified-live** | Orchestrator's live `status` and `dump-memory`, 2026-11-19. |
| V6 | In headless `output=gamelink` mode, GameLink frame capture and guest keys work (title screen captured; F9 became a guest key). | **verified-live** | Orchestrator's live run, 2026-11-19. |
| V7 | Slot saves live at `data/work/dosbox-x/work/save/<slot>.sav` (the working directory is pinned in `pool-dosboxx.conf`). Backups of the user's states are in `data/work/dosbox-x/states/`. | **verified-live** (location) and **verified** (the directory exists in this checkout: `work/save/1.sav`) | Orchestrator's live run; directory listing in this checkout. |
| V8 | Guest keyboard input reaches the **visible** window without focus, by posting window messages. Key down: `PostMessage(hwnd, WM_KEYDOWN = 0x100, VK, lParam = 1 + (scancode << 16))`. About 120 ms later, key up: `PostMessage(hwnd, WM_KEYUP = 0x101, VK, lParam = 1 + (scancode << 16) + (1 << 30) + (1 << 31))`. Scancode = `MapVirtualKey(VK, 0)`. After slot 1 was loaded (the game's main menu), VK 0x4C (L) showed the prompt `LOAD WHICH GAME: A J`; VK 0x41 (A) then loaded the retail saved game: first-person dungeon view, status text `15,4 W 10:50`, the party roster (THRENDER GRONE, BAKSHI, RHIANNON, BROTHER SEAN, DARKSTAR, PHINEAS) and the command bar `AREA CAST VIEW ENCAMP SEARCH LOOK`. Route from the state: load-state slot 1, key l, key a, wait about 3-4 s. | **verified-live** | Orchestrator's live run, 2026-11-19. Not reproducible from files here. |
| V9 | GameLink `press` is **not consumed** in visible mode: no frame and no key effect. The headless `output=gamelink` mode is the one that consumes GameLink keys and publishes frames, and it has no menu. So in visible mode keys go through the window (V8), not through GameLink. | **verified-live** | Orchestrator's live run, 2026-11-19 (consistent with V5). |

What these facts settle:

- **The host hotkey route is closed.** GameLink can only send guest keys. A state load must go through
  the Win32 menu (V2, V3), not through a key.
- **A state load needs no focus and no key injection.** Post the menu item; capture with PrintWindow.
- **The `-set` form works** (V5). Section 1a's "hypothesis" on the argv form is now verified-live.
- **Visible mode has no GameLink frame.** Screenshots in visible mode come from PrintWindow
  (`por_dosbox_ui.py window-shot`), not from `por_gamelink.py screenshot`.
- **Code word.** Nothing here automates the code word. States the user saved are loaded instead.
- **Guest keys work in a visible window, without focus (V8).** `por_dosbox_ui.py key` posts them. The
  GameLink `press` route does not (V9). Host hotkeys are never sent: see the refusals in section 1c.

---

## 1. Recommended procedure (M1)

**Preconditions**

- **One DOSBox-X at a time.** GameLink's shared memory is machine-wide. The user's own DOSBox-X window
  (PID 22556 at the time of writing) must be closed before a run. The orchestrator closes it, after
  telling the user. `por_m1_capture.py` and `por_dosbox_run.py start` refuse while any `dosbox*`
  process runs.
- **Never send Ctrl+F9.** It is `Quit from DOSBox-X` (V1).

**The gate script (all steps, one command)**

1. Dry run. Prints the plan; starts nothing; writes nothing:
   `python tools/por_m1_capture.py --out data/work/m1/<stamp> --slot 1 --dry-run`
2. Run. Optional `--state-file PATH` copies a state over `work/save/<slot>.sav`, after a verified
   backup with a timestamp suffix next to it:
   `python tools/por_m1_capture.py --out data/work/m1/<stamp> --slot 1`
3. Read the exit code and `capture.json`:
   - exit 0, `"loaded": true`: the image changed. Also write `window.png`, `ram-1mib.bin`,
     `vga-a0000-64k.bin`.
   - exit 3, `"loaded": false`: the image did not change. Do not treat it as a loaded state.
   - exit 2: refused before anything started (see the printed reason).
   - exit 1: an error; `capture.json` has an `error` field. The PID was still stopped.
4. **Look at `window.png`.** The gate requires the image to show the state the user saved (for slot 1
   in this checkout, the game's main menu). A changed image alone is not proof: an animated screen
   (the credits) also changes. Only then use the RAM dumps.

**The same steps by hand (for diagnosis; each is one command)**

- `python tools/por_dosbox_run.py start --visible` (writes `data/work/dosbox-x/run/pid.json`)
- `python tools/por_gamelink.py --pid <PID> status` (version 4 and a program name)
- `python tools/por_dosbox_ui.py --pid <PID> menu` (the item ids, read from the menu)
- `python tools/por_dosbox_ui.py --pid <PID> load-state --slot 1` (exit 0 only if the image changed)
- `python tools/por_dosbox_ui.py --pid <PID> window-shot <dir>/window.png`
- `python tools/por_gamelink.py --pid <PID> dump-memory <dir>/ram-1mib.bin --start 0 --length 0x100000`
- `python tools/por_dosbox_run.py stop --dry-run`, then `python tools/por_dosbox_run.py stop`
  (stops only the PID in `pid.json`; never by name)

`--pid` is a global option of both `por_gamelink.py` and `por_dosbox_ui.py`; put it before the
subcommand.

---

## 1c. Keys, the survey driver and the DOS FILES log (added 2026-11-19; synthetic tests only)

**Keys.** `por_dosbox_ui.py --pid N key KEY [KEY ...] [--hold-ms 120] [--pace-ms 200]` posts each key
to the main window (V8): key down, hold, key up, then pace before the next key. Names: `a`-`z`, `0`-`9`,
`enter`, `esc`, `space`, `backspace`, `tab`, `up`, `down`, `left`, `right`, `f1`-`f12`, and combos such as
`shift+x` (the modifiers `shift`, `ctrl`, `alt` go down first and up last). Output is JSON listing the keys.

```
python tools/por_dosbox_ui.py --pid <PID> key l a          # the verified route from the slot-1 state
python tools/por_dosbox_ui.py --pid <PID> key left
```

- **Refused (exit 2, nothing posted):** `ctrl+f9` (Quit from DOSBox-X), `alt+f4` (closes the window) and
  any `f11` (the DOSBox-X host key, `F11+L` and `F11+S`), with any extra modifiers. `--allow-host-hotkeys`
  overrides this; no script in this repo passes it.
- The PID is identity-checked before any post, exactly as the other subcommands.
- The lParam and timing are the verified form (V8). **Arrow keys** also set bit 24 (the extended-key bit),
  as Win32 specifies for extended keys. That bit is **documented**, not verified live. The other keys
  match V8 exactly.

**The survey driver.** `tools/por_survey.py` runs a scripted sequence and keeps a record of every step.

```
python tools/por_survey.py --out DIR --script FILE.json [--slot 1] [--dry-run]
python tools/por_survey.py --out DIR --script FILE.json --dos-files-log data/work/<new>/dos.log
python tools/por_survey.py --out DIR --script FILE.json --no-start --pid N     # attach; never stopped
```

Order of work: validate the script (refusals start nothing) → refuse if `DIR` is not empty → preflight
(start mode: `start_checks`, which refuses if any other `dosbox*` runs; attach mode: the PID must be our
`dosbox-x.exe`) → start a visible DOSBox-X we own, or attach → wait for GameLink and the menu bar →
`load-state` for the slot (if the image did not change: exit 3, no steps) → preamble keys → for each
step: keys, wait, `DIR/<nn>-<label>.png`, optional `DIR/<nn>-<label>-ram-1mib.bin`, and the DOS FILES log
size before and after the step → `DIR/survey.json`. Start mode stops only its own PID (`pid.json`).
`survey.json` is written in every run that passed argument validation, including after an error.

Exit codes: 0 completed; 1 error; 2 refused; 3 the slot did not visibly change (no steps run).

**Script JSON.** Unknown keys are refused. Host-hotkey chords are refused here, with no override.

```json
{
  "preamble": "load-save-a",
  "steps": [
    {"keys": ["left"], "wait_s": 1.0, "label": "turn-left", "ram": false},
    {"keys": ["up"], "wait_s": 1.0, "label": "step-forward", "ram": false}
  ]
}
```

- `preamble`: `none` (default) or `load-save-a`. `load-save-a` sends `l`, waits 1.0 s, sends `a`, waits 4.0 s.
  The 1.0 s gap is a choice made in the tool. The live run did not record its timing (V8).
- `label`: lower-case letters, digits and `-`, at most 40 characters, unique in the script. It names the files.
- `keys`: a list of key specs (above); `[]` makes a wait-only step. `wait_s`: 0 to 600 (default 1.0).
- `ram`: `true` also writes a 1 MiB guest-RAM dump (`ram-1mib.bin`), via GameLink in start mode.
- **Worked example.** Turn left once, then step forward once. `left` and `up` are the arrow keys. **Which
  key steps forward in Pool of Radiance is not verified here.** Check the first PNG before trusting the
  second label.

Files written for the example: `DIR/01-turn-left.png`, `DIR/02-step-forward.png`, `DIR/survey.json`. The
`survey.json` has `status`, `load` (the slot-load result), `steps` (each with the PNG's SHA-256, the keys,
the wait, and the DOS log offsets), `launch` and `stop_exit` (start mode only).

**The DOS FILES log (`--dos-files-log PATH`, plan and start, both modes).** Adds
`-set "log logfile=PATH"`, `-set "log files=normal"` and `-set "log fileio=true"`: the same three keys the
GoldBox probe writes (see section 1a for each claim's label). The path must be a **new** file under
`data/work`, with no whitespace. It is refused otherwise. In survey mode the log is only available at start,
not with `--no-start`.

- `fileio=true` also logs reads, writes and closes, so the file can grow fast.
- Not yet observed: that DOSBox-X writes this file with the `-set` form. Until a run shows it, the offsets in
  `survey.json` are the only evidence, and `offset_before == offset_after` on every step would mean nothing
  was logged.

**Attach mode loads the slot.** `--no-start --pid N` still runs `load-state`, which loads the slot inside
the DOSBox-X it attaches to. It replaces that process's current game state. Attach only to a window whose
state you can afford to lose.

---

## 2. The tools

| Tool | What it does | Refusals (exit 2) |
| --- | --- | --- |
| `tools/por_dosbox_run.py` | `plan [--visible] [--dos-files-log PATH]`, `start [--visible] [--dry-run] [--dos-files-log PATH]`, `stop [--dry-run]`. Visible mode: GameLink master only (no `output=gamelink`), no SDL dummy environment, no `-noconsole`. Headless is the default and is unchanged. `--dos-files-log` adds the three `-set [log]` options (section 1c). | another `dosbox*` process; exe or conf missing; `pid.json` exists; retail mount not protected by an overlay under `data/work`; DOS files log not a new file under `data/work` or with whitespace in its path. Stop: the PID's image or creation time does not match the record. |
| `tools/por_dosbox_ui.py --pid N` | `menu` (JSON: path, text, id, popup); `command QUERY [--dry-run] [--allow-dangerous]`; `select-slot N`; `load-state [--slot N] [--timeout S] [--interval S]`; `window-shot OUT.png`; `key KEY [KEY ...] [--hold-ms 120] [--pace-ms 200] [--allow-host-hotkeys]` (section 1c). Menu ids are looked up by text at run time. | PID not running or not our `dosbox-x.exe` (exact name and full path); 0 or more than 1 menu matches; a popup or separator; `quit`, `restart`, `reset`, `reboot`, `apm` labels without `--allow-dangerous`; slot outside 1..10; for `key`: an unknown key name, a negative timing, `ctrl+f9`, `alt+f4` or `f11` without `--allow-host-hotkeys`. |
| `tools/por_survey.py --out DIR --script FILE.json` | Scripted survey (section 1c): start a visible DOSBox-X we own, or `--no-start --pid N` to attach; load the slot; run the preamble and steps; per step a window PNG, optionally a 1 MiB RAM dump, and the DOS files log offsets; `survey.json`. `--dry-run` prints the plan. Stops only its own PID; never stops an attached one. | `DIR` not empty; script invalid (unknown keys, bad label, host-hotkey chord, bad wait); `--no-start` without `--pid` (or `--pid` without it); `--dos-files-log` with `--no-start`; another `dosbox*` running (start mode); PID not our `dosbox-x.exe` (attach); slot outside 1..10. Exit 3 if the slot did not change (no steps run). |
| `tools/por_m1_capture.py --out DIR` | The gate: preflight, optional state copy, visible start, GameLink wait, menu wait, load, outputs, stop of our PID, `capture.json`. Options `--slot N` (default 1), `--state-file PATH`, `--dry-run`. | another `dosbox*` running; `DIR` already holds capture output; bad slot; state file missing, empty, or the slot file itself; backup name already exists; a copy that does not verify. |
| `tools/por_gamelink.py` | Unchanged client: `status`, `press`, `screenshot`, `peek`, `dump-memory`. See `docs/por-gamelink-client.md`. | as documented there |

Exit codes (`por_dosbox_ui.py` and `por_m1_capture.py`): 0 success; 1 error; 2 refused; 3 the state did
not visibly change (`load-state` and the M1 run). `por_dosbox_run.py`: 0 success, 1 usage or
environment error, 2 refused. `por_survey.py`: 0 completed, 1 error, 2 refused, 3 the slot did not change
(no steps run).

Outputs of `por_m1_capture.py` in `DIR` (never overwritten; refused if present):

- `window.png`: the window at the end of the load (written in both outcomes)
- `ram-1mib.bin`: guest RAM 0..1 MiB, only when the image changed
- `vga-a0000-64k.bin`: guest RAM 0xA0000..0xAFFFF, only when the image changed
- `capture.json`: our PID, the launch record, GameLink status, the load result (before and after
  SHA-256 of the BGRA capture, polls, timing), the slot-file SHA-256, any state-copy backup,
  per-file SHA-256, the DOSBox-X PIDs seen at capture, tool versions, `loaded`, `exit_code`,
  `stop_exit`, and `error` or `refused` when set.

---

## 3. Failure modes

- **Focus is not needed.** PostMessage and PrintWindow work with the window in the background (V3, V4).
  Do not bring the window to the front to make a run work.
- **Do not send Ctrl+F9.** It quits DOSBox-X (V1). No script sends it.
- **GameLink keys cannot press host hotkeys.** Use the menu (V2, V3), never F11 by key injection.
- **One DOSBox-X at a time.** Two processes collide on GameLink's machine-wide mapping. The GameLink
  client refuses when two `dosbox*` processes run; the launcher refuses before it starts one.
- **Visible mode publishes no GameLink frame** (V5). Use `window-shot`, which is PrintWindow.
- **An animated screen can report `changed`.** The credits animate. `load-state` reports
  `changed=true` on any difference from the pre-load capture. Look at `window.png` before a success
  claim.
- **A changed image is not a load.** The image can change for other reasons (a menu reacting to the
  posted id, a redraw). The gate is the picture, not the flag.
- **Menu text drift.** If a build's menu text differs, the lookup refuses (0 matches) and the `menu`
  output shows the real text. No id is hard-coded, so a renamed item cannot post the wrong command.
- **Dangerous items.** `quit`, `restart`, `reset`, `reboot`, `apm` labels are refused unless
  `--allow-dangerous` is given. The M1 script never passes it.
- **Dump is not atomic.** Each 64 KiB chunk is a separate guarded read; the guest runs between chunks
  (see `docs/por-gamelink-client.md`).
- **PID reuse.** The identity check (exact image and path) and the creation-time check narrow the risk;
  they do not prove the GameLink mapping belongs to the PID. The guard refuses when two dosbox
  processes run.
- **A failed stop keeps `pid.json`.** `por_m1_capture.py` then exits 1. Stop the PID in `pid.json` by
  hand with `por_dosbox_run.py stop`. Do not stop by name.
- **The M1 script does not guarantee a stop if the launch returns before `pid.json` is written.** It
  stops any `pid.json` it finds, because preflight refuses an existing record; a crash between the
  launch and the write is not covered.
- **Keys can be lost without any sign.** `key` only knows that PostMessage returned TRUE. It cannot know
  that the game read the key. A key sent while the game is busy (a redraw, a long DOS call) can be dropped.
  Judge a key by the PNG after it, never by the exit code.
- **Timing is only verified for L then A (V8).** The 120 ms hold and 200 ms pace come from that run. The 1.0 s
  gap in `load-save-a` is a choice made here, not an observation.
- **Arrow keys are the least verified keys.** The extended-key bit (bit 24) is documented by Win32, not seen
  live. If `left` or `up` does nothing, suspect the lParam (or the window focus model) before the game.
- **Alt combinations are not verified.** A real Alt press uses WM_SYSKEYDOWN; this tool posts WM_KEYDOWN
  with VK_MENU. Do not rely on `alt+...` combos. The `alt+f4` refusal is a safety rule, not a test of Alt.
- **Modifiers are the generic virtual keys** (VK_SHIFT, VK_CONTROL, VK_MENU), not the left/right ones. Not
  verified live.
- **Host hotkeys are refused, not avoided.** Ctrl+F9 quits DOSBox-X (V1); F11 is the host key. The refusals
  in `por_dosbox_ui.py key` and in `por_survey.py` scripts are the only guard. An `--allow-host-hotkeys` run
  is an explicit decision.
- **A survey that loads nothing stops.** If `load-state` reports the image did not change, `por_survey.py`
  exits 3 and runs no step. That is the honest outcome; it is not a success.
- **Attach mode replaces the attached game's state** (section 1c). The slot is loaded in that process.
- **DOS files log: silent if the `-set` form is not honoured.** If DOSBox-X ignores the `[log]` options, the
  file is never created and every offset is 0. Check the file after the first live run, not the exit code.
- **A survey's own RAM dump needs GameLink.** In start mode GameLink is up (visible master, V5). In attach mode a
  second `dosbox*` process makes GameLink's guard refuse, which is recorded as an error in `survey.json`.
- **`survey.json` records a failed stop.** If our PID does not stop, the run exits 1 and `pid.json` is kept.
  Stop that PID by hand with `por_dosbox_run.py stop`. Never by name.

---

## 1a. How GameLink master is enabled

| Claim | Label | Evidence |
| --- | --- | --- |
| Config key `gamelink master` exists in `[sdl]`; the help text says "Allow Game Link connections e.g. from Grid Cartographer; required for output=gamelink, otherwise optional." | **verified** | `strings dosbox-x.exe`: `gamelink master`, the help line above |
| Output mode `gamelink` exists (`output=gamelink`); internal `output_gamelink` | **verified** | binary strings |
| Shared-memory names `DWD_GAMELINK_MMAP_R4` / `DWD_GAMELINK_MUTEX_R4` are literals with no instance suffix | **verified** | binary strings (also in the GoldBox automation note) |
| The probe enables master by writing `[sdl]` lines `output=gamelink` and `gamelink master=true` into a generated conf | **documented** | `GoldBox/tools/dosbox_x_debugbox_probe.ps1` (the `$gameLinkBlock` here-string) |
| The headless probe also sets child-only env `SDL_VIDEODRIVER=dummy`, `SDL_AUDIODRIVER=dummy`, hidden launch, `-noconsole -fastlaunch -nopromptfolder` | **documented** | same probe, `Start-Process` block |
| A headless run on this machine reached the code-wheel gate with a valid GameLink frame | **documented** | `docs/por-gamelink-codeword-gate-2026-11-17.md` (another agent's run; not re-run here) |
| `-set "sdl gamelink master=true"` on the command line enables the mapping in a visible window, with output still `overlay` | **verified-live** | V5 |
| `-set "sdl output=gamelink"` on the command line is the headless mode (frames and keys work) | **verified-live** | V6 |
| A `-gamelink` command-line flag exists | **not present**: no `-gamelink` string in the binary's help table. | binary strings |
| An environment variable enables GameLink | **none found.** Only `SDL_VIDEODRIVER` and `SDL_AUDIODRIVER` appear among the strings. | binary strings |
| `-fastlaunch` skips the BIOS logo and welcome banner; `-noconsole` hides the logging console (Windows debug builds only). Neither hides the game window. | **verified** | binary help strings (`-fastlaunch`: "skip the BIOS logo and welcome banner"; `-noconsole`: "Do not show logging console") |
| `-set <section property=value>` is the generic config override ("Set the config option (overriding the config file)"); it is not limited to `[sdl]`. | **verified** (help text); **documented** for the `[log]` section; not run for `[log]` | binary help strings |
| `[log]` keys `logfile`, `files` (values `true`, `false`, `debug`, `normal`, `warn`, `error`, `fatal`, `never`) and `fileio` exist. `[log]` spans reference-conf lines 109-191, so `files` (174) and `fileio` (189) are inside it. | **verified** | `data/work/dosbox-x/dosbox-x.reference.full.conf`; `fileio` string in `dosbox-x.exe` |
| The FILES channel message `file open command %X file %s` exists in this build. The GoldBox probe says it is logged at LOG_NORMAL on each INT 21h open (`DOS_OpenFile`, `src/dos/dos_files.cpp`). | **verified** (message string); the logging behaviour is **documented** only | `grep -a` on `dosbox-x.exe`; `GoldBox/tools/dosbox_x_debugbox_probe.ps1` lines 72-77 |
| The GoldBox probe enables the DOS FILES log by writing a `[log]` block (`logfile=<path>`, `files=normal`, `fileio=true`) into its generated conf (`-DosLogFile`). Here the same three keys are passed as `-set "log logfile=PATH"`, `-set "log files=normal"`, `-set "log fileio=true"` (`por_dosbox_run.py --dos-files-log PATH`). The conf is not modified. | **documented** (probe) + **verified** (keys) + **hypothesis** (the `-set` transport for `[log]`) until a live run writes a log | `GoldBox/tools/dosbox_x_debugbox_probe.ps1` lines 72-77, 249-252 |
| The DOS FILES log file is new (refused if it exists), under `data/work`, with no whitespace in its path. | **design** (a guard in `por_dosbox_run.py`, covered by the synthetic tests in `tests/test_por_dosbox_run.py`) | this checkout |

**Mechanism in use:** `-conf pool-dosboxx.conf -set "sdl gamelink master=true"` in visible mode (V5);
`-set "sdl output=gamelink"` as well in headless mode. The conf file is not modified. The Singleton
hazard (**documented**, GoldBox automation note, 2026-07-17) is why the launcher refuses while any
`dosbox*` process runs.

---

## 1b. Loading a save state

| Claim | Label | Evidence |
| --- | --- | --- |
| No command-line flag loads a state at startup. The option table in the binary has `-conf -c -set -savedir -defaultdir -fastlaunch -nopromptfolder -promptfolder -noautoexec -noconfig -noconsole -exit -silent -opensaves -prerun -printconf -editconf -defaultconf -userconf -debug -lang -machine -o -startmapper -scaler -forcescaler`. | **verified** (for this build's help text) | binary strings |
| A state is loaded from the **Win32 menu** by posting `Load state` (id 5204, from `Capture`) after selecting `Slot N` (ids 4348..4357). PostMessage needs no focus. | **verified-live** | V2, V3 |
| The host-key route (F11 + L, by GameLink or by AUTOTYPE) is **not** used. GameLink keys reach the guest only (V1). Guest keys after a load are sent by PostMessage to the window (V8, `por_dosbox_ui.py key`), not by GameLink. | **verified-live** | V1, V8, V9 |
| `-opensaves <param>` is listed as "Launch saves". Its behaviour is not known; not run. | **verified** that it exists; behaviour **unknown** | help table |
| Config keys `saveslot` (default 1), `savefile`, `saveremark`, `forceloadstate`, `autosave` exist | **verified** | `dosbox-x.reference.full.conf` lines ~256-264, 489-494 |
| `forceloadstate=true` loads a state despite a mismatch in version, machine type, program name or memory size | **documented** | reference conf line ~264 |
| A state is a ZIP. For `data/work/dosbox-x/PoR.sav` and `states/*.sav`: `DOSBox-X_Version` = "DOSBox-X 2026.07.02 (SDL2)", `Program_Name` = START, `Machine_Type` = MCH_VGA, `Memory_Size` = 4096, `Save_Remark` = PoR | **verified** (read via `zipfile`, read-only) | save files |
| The slot-1 load succeeded in the live run (V3) with no refusal observed. | **verified-live** | V3. Whether `forceloadstate` was set was not recorded. |
| The state's `Memory_Size` (4096) differs from the conf's `memsize=16`. The unit is not established. No load refusal was observed (V3). | **open** (no refusal seen) | save metadata vs conf; V3 |
| Slot saves are at `work/save/<slot>.sav`; a named save is at the exe root as `PoR.sav`. The two locations are not explained by the docs. | **verified** (locations); **unexplained** | directory listings |
| AUTOTYPE can fire mapper events from AUTOEXEC.BAT | **documented** (GoldBox note); not used | GoldBox automation note |

**Answer to 1b:** the state is loaded from the menu (V2, V3), by `por_dosbox_ui.py load-state`. There is
still no startup flag. The launch must be **visible** for the menu to exist (V5 needs no output mode
change; headless has no menu).

---

## What the launcher does (`tools/por_dosbox_run.py`, stdlib only, Windows)

- `plan [--visible]`: prints mode, argv, env additions, cwd, conf, pid-file path, the state-load note,
  and every check. Exit 0 if all pass, 2 if any fail. Launches nothing.
- `start [--visible] [--dry-run]`: runs the checks and refuses (exit 2) if any fail (the list is in
  section 2). Otherwise launches detached:
  - headless (default): `-set "sdl output=gamelink"`, `-set "sdl gamelink master=true"`,
    `-noconsole -fastlaunch -nopromptfolder`; `SDL_VIDEODRIVER=dummy` and `SDL_AUDIODRIVER=dummy` in
    the child environment only; hidden (`SW_HIDE`).
  - `--visible`: `-set "sdl gamelink master=true"`, `-fastlaunch -nopromptfolder` (no `-noconsole`);
    no SDL environment added; shown without activation (`SW_SHOWNOACTIVATE`), so focus is not taken.
  It writes `data/work/dosbox-x/run/pid.json` = `{pid, command, started}` in both modes.
- `stop [--dry-run]`: reads `pid.json`, looks up that exact PID, and stops it only if its image is our
  `dosbox-x.exe` (exact path) and it was created no later than the recorded launch (plus 5 s). It runs
  `taskkill /PID n`, and `taskkill /PID n /F` only if the process is still there after 10 s. It clears
  `pid.json` only when the PID is gone.

`tools/por_dosbox_ui.py` reuses `por_dosbox_run.exe_identity_check` (the same image check as `stop`) and
`list_processes_windows`. `tools/por_m1_capture.py` reuses `start_checks`, `start_process`, `cmd_stop`,
`launch_detached` and `kill_pid`, and the GameLink client (`por_gamelink.GameLink`, `ProcessGuard`,
`png_bytes`).

Limits: the process listing is `Get-CimInstance Win32_Process` via PowerShell. It fails closed. A PID can
be reused. The launcher does not prove the GameLink mapping belongs to the PID it started (same limit as
the client).

---

## Tests (all synthetic; no process is started, stopped or messaged)

Each file has an autouse fixture that makes any real `subprocess` call, any real `ctypes.WinDLL` or
`windll` call, and any real process listing fail the test. The Win32 layer is replaced by a fake menu
and a frame queue; process tables, launchers and killers are injected.

- `tests/test_por_dosbox_run.py` (59): plan and checks; refusals (other dosbox, missing exe or conf,
  existing `pid.json`, writable retail mount, overlay outside `data/work`, retail path on a non-mount
  line); launch record; dry-runs; stop refusals and kill-only-the-recorded-PID; the visible mode (argv,
  env, the `SW_SHOWNOACTIVATE` flag, refusals still in force); the headless default unchanged; the DOS
  files log (the three `-set` options in both modes; refusals for a path outside `data/work`, the work
  root itself, `..` escapes, whitespace, a relative path, an existing file; plan and start; dry-run).
- `tests/test_por_dosbox_ui.py` (118): label normalisation and hotkey stripping; menu tree and paths; 0,
  1 and >1 matches; popups and separators refused; dangerous labels refused and allowed only with the
  flag; slot lookup (1..10, bad numbers); identity (not running, another PID, same name elsewhere);
  one menu window only; load-state (changed, unchanged, timeout, slot before load, missing slot stops
  before posting); PNG output; CLI exit codes; key parsing (names, combos, bad names); the host-hotkey
  guard (ctrl+f9, alt+f4, f11 and their combinations refused; the flag allows them); key message order,
  lParams and timings; a failed post mid-chord releases the keys still held; the three Win32 key calls
  (message numbers checked through a fake `user32`); the `key` CLI (refusals post nothing; exit 1 on a
  failed post).
- `tests/test_por_survey.py` (57): script validation (every refusal listed by its message, including
  host-hotkey chords and bad labels); argument combinations; a non-empty output directory refused before
  anything; dry-run writes nothing; start refused with another dosbox running (`survey.json` still written);
  attach refused for a PID that is not our exe; the attach happy path never stops or starts a process;
  start mode launches visibly and stops only its PID; the preamble keys in order; the key lParams; RAM dump
  and its hash; DOS-log offsets before and after each step; an unchanged load (exit 3, no steps); a capture
  failure mid-survey (exit 1, earlier steps kept, our PID stopped); a stop that fails (exit 1, `pid.json`
  kept); CLI exit codes.
- `tests/test_por_m1_capture.py` (24): dry-run writes nothing; each refusal starts nothing; the state-file
  backup and copy (verified; a name collision refused; a bad copy leaves the backup); the happy path
  writes every output and stops only our PID; unchanged exits 3 with `loaded: false`; GameLink, menu and
  post failures exit 1 and still stop the PID; a failed stop exits 1 and keeps `pid.json`.

Results (2026-11-19): `python -m pytest tests/test_por_dosbox_run.py tests/test_por_dosbox_ui.py
tests/test_por_m1_capture.py -q -p no:cacheprovider`: 108 passed. Full suite
`python -m pytest tests -q -p no:cacheprovider`: 3339 passed, 377 skipped, 45 errors. The 45 errors
are the pre-existing set (`FileNotFoundError` for a missing C compiler executable, in
`test_xmi2slb_c.py`, `test_artconv_c.py`, `test_installer.py`, `test_instdisk.py`, `test_uaconv.py`);
none is in the files this work touched.

---

## Open questions (in order)

1. **Does `por_m1_capture.py` run end to end live?** The first live run is the orchestrator's. Until then
   the script is untested.
2. **Does `changed` track a real load when the pre-load screen animates?** Not tested. The gate is the
   picture (section 3).
3. **Is the `Memory_Size` 4096 vs `memsize=16` difference a problem?** No refusal was seen (V3). Open
   until a run shows a refusal or a mismatch.
4. **Does `-fastlaunch` affect a visible window?** The help text says it skips the BIOS logo and banner.
   The visible mode keeps it. Not observed either way.
5. **What does `-opensaves <param>` do?** Not tested, and not used.
6. **Do the arrow keys work by PostMessage?** The extended-key bit is documented, not seen live. Run
   `por_dosbox_ui.py key left` once and look at the PNG before the first survey.
7. **Does `-set "log logfile=..."` write the DOS FILES log?** Not run. The first live run with
   `--dos-files-log` settles it: a non-zero `offset_after` on a step with a DOS open, or the file's absence.
8. **Which key steps forward in Pool of Radiance?** Not established. The worked example uses `up`, labelled
   as unverified.
