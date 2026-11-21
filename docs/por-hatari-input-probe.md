# Hatari key-input probe — generator and validator for headless menu walks
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

Status: **tool and synthetic tests only. No runtime success is claimed.**
Nothing in this note shows that a key reached the emulated keyboard, that a
menu advanced, or that a screen changed. Hatari was not launched.

Files added (nothing existing was modified):

- `tools/por_hatari_input_probe.py` — generates and validates a control
  artifact; probes a Hatari binary's help strings (static, read-only).
- `tests/test_por_hatari_input_probe.py` — 64 synthetic tests, plus one test
  that reads the local extracted Hatari binary (skipped if absent). All 65
  pass (`python -m pytest tests/test_por_hatari_input_probe.py`).

## 1. Route chosen

Hatari's own control channel. The 2.3.1 binary's command help lists, for the
`--cmd-fifo` / `--control-socket` channel:

```
Supported mouse button and key events are:
- doubleclick
- rightdown
- rightup
- keypress <key>
- keydown <key>
- keyup <key>
<key> can be either a single ASCII character or an ST scancode
(e.g. space has scancode of 57 and enter 28).
```

and, in the same command list, `- hatari-event <event to simulate>`.
So the lines the tool produces are:

```
hatari-event keypress P
hatari-event keypress 28        (Return)
hatari-event keydown 80         (Down)
hatari-event keyup 80
```

Why this route rather than the xdotool route used by `tools/hatari_ui.sh key`:

- `tools/hatari_ui.sh:336-340` says SDL only reacts to XTEST keys delivered to
  the **focused** window, so the script has to activate the window first.
- `docs/play-loop-wall.md:480-483` records that "XTEST Return does NOT reach
  SDL on a real :0 display", and that the working form is the FIFO
  (`hatari-event keypress <ascii>` / `keydown 28`+`keyup 28` for Return).
  That note is the repo's only prior record of the FIFO key form. It is
  recorded as a finding, not re-run here.
- The FIFO form does not depend on X focus. This is the reason to prefer it
  for a headless session.

## 2. Evidence (exact)

| Claim | Evidence | Where |
|---|---|---|
| Binary is Hatari 2.3.1 | banner `Hatari v2.3.1` | `usr/bin/hatari` (extracted from the .deb) |
| Key command help exists | strings `- keypress <key>`, `- keydown <key>`, `- keyup <key>`, offset ~14471464 (`Supported mouse button and key events`) | same binary |
| Key form is ASCII char or ST scancode | `<key> can be either a single ASCII character or an ST scancode` at byte 14471590 | same binary |
| Non-alphanumeric chars need a scancode | `ERROR: non-alphanumeric character '%c' needs to be given as keycode` at 14471352 | same binary |
| Bad scancode is rejected | `ERROR: '%s' isn't a valid key scancode, got value %d` at 14471308 | same binary |
| `hatari-event` is a control command | `- hatari-event <event to simulate>` at 14471850 | same binary |
| FIFO and socket channels | `--cmd-fifo` at 14463038; `--control-socket` present | same binary |
| Man page agrees | `--cmd-fifo <path>` described; "same as with the control socket" | `usr/share/man/man1/hatari.1.gz` (zcat), lines ~606-614 |
| Scancodes | Tab 15, Return 28, Enter 114, Space 57, Left 75, Right 77, Up 72, Down 80 | `usr/share/doc/hatari/hconsole/example-commands` (comment block) |
| Keypress usage in a shipped example | `keypress Z` after `keydown 29`; `keypress %s` with `code.Return` | `usr/share/doc/hatari/hconsole/example.py` |
| Repo precedent for the FIFO key form | Return via `hatari-event keypress`/`keydown 28`+`keyup 28` | `docs/play-loop-wall.md:480-483` |
| FIFO write blocks until read | documented hazard and the bounded `fifo_send` pattern | `tools/hatari_ui.sh:162-194`; `.claude/skills/run-falcon-port/SKILL.md:516-520` |

Local artifacts (under `data/`, git-ignored, not committed):

- `data/work/hatari-package-check/hatari_2.3.1+dfsg-1_amd64.deb`
  — sha256 `f623112b20de2c9e63f457913f13ce47a9b2530a6b777be4c1ab29eb68b21b73`
- `data/work/por-hatari-input-probe-deb/usr/bin/hatari` — extracted from the
  .deb by `data/work/por-hatari-input-probe-extract.py` (a Python `ar` + `tar`
  reader; `strings` is not installed here). sha256
  `ad03b035def2d186662af76023e0bdcff20aa71c9f189c61ad43f75ecf1a3a8a`,
  18,333,888 bytes.
- `probe-binary` on that file: `route_strings_present: true`,
  `version_banner: 2.3.1`. This is a static string check. The binary was not run.

### Version mismatch to resolve

The local package is **2.3.1**. Other repo docs cite **2.6.1**
(`docs/tos-compatibility.md:3`, `docs/planar-plan.md:3078`). The
`hatari_ui.sh` comment (`tools/hatari_ui.sh:456-458`) says `hatari-debug`
needs 2.4.1+, but the 2.3.1 help text also lists `hatari-debug`, so that
comment is unconfirmed either way. I did not confirm the key-event verbs
against 2.6.1. Before relying on this route in a headless
run, check the exact binary that will run, with the same `probe-binary`
command:

```
python tools/por_hatari_input_probe.py probe-binary --binary <path-to-hatari>
```

## 3. Using the tool

```
python tools/por_hatari_input_probe.py keys
python tools/por_hatari_input_probe.py probe-binary --binary <hatari>
python tools/por_hatari_input_probe.py generate --spec <spec.json> --out data/work/<NEW-DIR>
python tools/por_hatari_input_probe.py validate --dir data/work/<DIR>
```

Spec (JSON):

```json
{"name": "menu-walk-example",
 "steps": [
   {"key": "P", "note": "Play"},
   {"key": "return", "wait_s": 2.0},
   {"key": "down", "mode": "down_up", "hold_s": 0.1, "wait_s": 1.0}
 ]}
```

Output under `--out` (a **new** directory strictly inside `data/`; never
overwritten, and the tool refuses paths outside `data/`):

- `hatari_input_plan.json` — schema, normalized steps, the command list with a
  `delay_before_s` per line, `claims` (all `false`), driver requirements, limits,
  and the sha256 of the FIFO text.
- `hatari_cmd_fifo.txt` — the Hatari control lines in send order.

Example, from a local smoke run (`data/work/por-hatari-input-probe-demo`):
four lines, scheduled minimum 3.1 s, `status: generated-not-executed`, and
`validate` passes all checks. The FIFO file is the four lines above, and
the schedule is 0 s before the first line, 1.0 s after P, 2.0 s after
Return, and 0.1 s between keydown and keyup.

`validate` re-derives every step, the command list and the FIFO bytes from
the plan's own steps, and compares them with the stored values. It reports
a failure if the FIFO file is edited, the steps or claims change, or the
plan is unreadable.

Refusals (tested): escape and other scancodes 1-9 (ambiguous with an ASCII
digit); unknown names; `wait_s` above 60; `hold_s` above 2 or on a `press`
step; more than 500 steps; unknown fields; `--out` outside `data/`, equal to
`data/`, or an existing non-empty directory.

## 4. What the tool does not do

- It never runs or signals Hatari, never opens or writes a FIFO or socket,
  never calls xdotool or any X11 tool, and never spawns a subprocess. Tests
  replace `subprocess` and `os.system` with failing stubs, and a module-level
  test checks the source for process-spawning imports.
- It does not verify that Hatari accepts the lines, that a key reaches the
  IKBD, or that OpenUA advances.
- It does not write a driver. The driver has these requirements (recorded in
  the plan):
  1. Hatari must be running with `--cmd-fifo <path>`.
  2. A FIFO write blocks until Hatari opens it. Write each line with a hard
     timeout. Never use a bare `echo > fifo` redirect
     (`tools/hatari_ui.sh:164-168`).
  3. Refuse to write when no `hatari` process exists.
  4. Honour `delay_before_s` between lines.
  5. Confirm a result separately (a screenshot or log marker). A successful
     FIFO write proves only that Hatari read the line.

## 5. Limits

- **Unverified at runtime.** Every claim about execution is untested. The
  2.3.1 help strings show the commands exist in that binary. They do not show
  the keys reach the emulated keyboard, and they do not show behaviour in
  2.6.1.
- **Scancode 1-9 refused.** Escape (1) cannot be sent by this tool. As a bare
  number, Hatari could read it as an ASCII character.
- **Letters and digits** are sent upper-case as ASCII characters. Lower case
  is not tested. Digits as characters are the least-evidenced case.
- **Timing is a schedule, not a measurement.** Real delivery depends on the
  emulated machine's speed. The 8 MHz ST needs longer waits. `hatari_ui.sh`
  uses 3-6 s for that reason (`tools/hatari_ui.sh:360`).
- **Output is text.** The tool produces no screenshots and reads no OpenUA
  log, so it cannot show a menu advanced.

## 6. What would settle it (not done here)

Start a headless Hatari (`--cmd-fifo`, a display such as Xvfb) with
`frua.prg`. Wait for the known "menu: modal up" marker
(`tools/hatari_ui.sh:303-306`). Then write the generated lines with a bounded
writer and check the outcome: a screenshot diff or the next log marker, for a
known menu transition. Only that run would support a claim that a
headless menu walk works. Starting Hatari needs the user's go-ahead, and this
session did not do it. No process was started, stopped, or signalled.
