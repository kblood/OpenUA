# Running a generated FRUA design in the original DOS game (Tier C-DOS)

**Status: untested live.** `tools/por_frua_dos.py` has synthetic tests only
(`tests/test_por_frua_dos.py`, 53 tests, fake process lister, launcher and killer). The
`prepare` step was run for real once, into `data/work/frua-dos`, and that is all. Nothing has
started, listed, stopped or captured a DOSBox-X process or window through this tool. `playable: false`.

This is a runtime check of a generated design (`por_to_frua` output) in the ORIGINAL DOS
"Forgotten Realms: Unlimited Adventures" engine. It is not OpenUA. The retail install is read-only
to this tool: it is only ever copied from.

## Launch facts (from the GOG layout, read 2026-11-25)

- Install: `G:\Games\Unlimited Adventures`. `START.BAT` is one line of game launch:
  `ckit SB220 SI7 RB330`, then `exit`. `CKIT.EXE` is the game. `DISK1`..`DISK3`, `ART`,
  `HEIRS.DSN`, `TUTORIAL.DSN` are game data. `INSTALL.EXE` and `SOUND.EXE` are setup tools.
- GOG's `dosbox_ua.conf` (DOSBox 0.74 format, at the install root) mounts the game folder as C:,
  then shows a menu (1 play, 2 setup, 3 exit). Its autoexec also prints a **copy-protection
  notice** that says: "When the protection screen comes up in-game just type anything, press ENTER
  and the game will continue." The `pause` after that notice is in the GOG conf, not in this tool's.
- The GOG conf sets `fullscreen=true` and `output=overlay`. Neither is kept here: the work conf
  uses a window with `output=surface`, so PrintWindow can capture it.

## Copy, not overlay

The work area is a **copy** of the install, not a DOSBox-X overlay mount. Reasons:

1. The copy is about **5.2 MB, 109 files** (measured with `plan`; the `du` figure in the
   directory listing is inflated by block allocation, so the byte count is the one to trust).
2. The game can create and save files freely in the work copy. The retail folder never appears
   in a conf and never needs an overlay write-directory guard.
3. Overlay mounts in DOSBox-X behave differently for directories the game creates and for
   deletes. A copy avoids that whole class of problem.

Excluded from the copy (root level only): `DOSBOX\`, `__support\`, `cloud_saves\`, `Manual.pdf`,
`Refcard.pdf`, `dosbox_ua*.conf`, `goggame-*`, `*.hashdb`, `goglog.ini`, `*.ico`, `unins000.*`,
`*.lnk`. Every other file is copied, so an unknown file is kept, not dropped. The one exception
is any `SAVE\` folder in the install (for example `HEIRS.DSN\SAVE\`): it is never copied. See the
SAVE section below.

## Layout of the work area

```
data/work/frua-dos/                 work area (git-ignored; marker .frua-dos-workarea.json)
  frua-dos.conf                     DOSBox-X conf written by prepare (owned)
  game/                             the copy of the install (owned, but see the owned set)
    START.BAT, CKIT.EXE, ART\, DISK1\, DISK2\, DISK3\, HEIRS.DSN\, TUTORIAL.DSN\ ...
    NAME.DSN\                       the placed design (8.3 name, flat files)
    every NAME.DSN\ also has an empty SAVE\ (see the SAVE section)
  replaced-extras-<timestamp>\      made by --replace only: non-design files moved out of a design folder
  shots\, *.log, notes ...          anything else you put here: kept by --replace, never deleted
data/work/frua-dos-saves/           kept SAVE\ contents while --replace rebuilds (created only if needed)
data/work/frua-dos-state/           DOSBox-X working dir (save states), kept across --replace
```

Evidence (screenshots, key logs, notes) belongs **outside** the work area, in
`data/work/frua-dos-shots/`, because `--replace` rewrites `game\`. The `screenshot` command refuses
any output path inside `game\`. Anything else you leave in the work area is kept by `--replace`, but
the screenshot convention is the one to follow.

## The owned set and `--replace`

Before this change `prepare --replace` deleted the whole work area with `rmtree`. Live-test
screenshots stored in `data/work/frua-dos/` were lost that way. `--replace` now deletes only what
prepare itself wrote. The set is pinned in the tool as `OWNED_TOP_FILES` and `OWNED_TOP_DIRS`, and
the marker records the rest:

- **Owned (deleted and rebuilt):** `.frua-dos-workarea.json` (the marker), `frua-dos.conf`, and
  `game\`. Under `game\`, only the paths the marker lists in `owned_files` (the install files
  prepare copied and the placed design's files) and `owned_dirs` (the folders it created, including
  the empty `SAVE\` folders). An owned folder is removed only if it is empty afterwards.
- **Kept, in place:** every other file or folder under the work area, for example `shots\`,
  `run.log`, `game\STRAY.TMP` or `game\ART\EVIDENCE.PNG`.
- **Kept, moved aside and restored:** each design folder's `SAVE\` contents (as before).
- **Moved to `replaced-extras-<timestamp>\`:** a file inside a design folder (`NAME.DSN\`, other
  than `SAVE\`) that prepare did not write, and any folder inside one that is not owned. These are
  moved, never deleted, and the folder is listed in the report.
- **Legacy marker:** a work area whose marker predates the owned lists is handled by recomputing the
  lists from the install and the design (the same lists prepare writes today). A design folder
  from an earlier, different design is then treated as non-owned, so its files are moved out.

`plan --replace` prints exactly these sets (DELETE, KEEP SAVE contents, KEEP in place, MOVE) with
counts, and writes nothing. `replace_plan` is the function both `plan` and `prepare` use, so the
listing and the real run agree.

## SAVE folder (observed in one live run; cause unconfirmed)

In one live run, the work copy of `PORSLICE.DSN` had no `SAVE\` folder. Add Character then showed
`PLEASE INSERT SAVE DISK`. Creating the folder by hand fixed it, and the game then wrote `TESTA.CCH`
and `TESTB.CCH` into it. The empty folder alone as the fix is **unconfirmed**, and so is the reason
`prepare` dropped it. This is what the tool does about it, with synthetic tests in
`tests/test_por_frua_dos.py`:

- **Every design folder gets an empty `SAVE\`**: each top-level `NAME.DSN` in the work copy
  (`HEIRS.DSN`, `TUTORIAL.DSN` and the placed design). Nothing is copied into it.
- **Retail `SAVE\` folders are never copied.** The install copy used to include them (for example
  `HEIRS.DSN\SAVE\SAVGAMA.CSV`, `VAULTA.DAT`). `scan_install` now skips every `SAVE\`, and `plan`
  lists each one as excluded.
- **`prepare --replace` keeps `SAVE\` contents.** Before it deletes the work copy, it moves each
  design's `SAVE\` into `data/work/frua-dos-saves/NAME.DSN/SAVE/`. After the rebuild it moves the
  contents back into the design folder of the same name. A kept `SAVE\` with no matching design
  folder stays in that sibling folder and is listed in the report. Nothing is deleted.
- `--replace` refuses (and touches nothing) if a kept `SAVE\` already exists for a design, so no
  kept content is overwritten.
- `plan` says which folders get an empty `SAVE\`, and that `--replace` moves `SAVE\` contents aside
  and restores them. It writes nothing.

The DOSBox-X executable and its run record are shared with the Pool of Radiance harness:
`data/work/dosbox-x/dosbox-x.exe` and `data/work/dosbox-x/run/pid.json`. Sharing the run record means
the two harnesses cannot run two DOSBox-X instances at once. It also means a PoR run record blocks
`start` here, and a FRUA record blocks `por_dosbox_run start`. That is deliberate.

## The conf and what it runs

`frua-dos.conf` has DOSBox-X settings that mirror the GOG DOSBox 0.74 conf where they carry over
(`machine=svga_s3`, `memsize=16`, `cycles=auto`, SB16 at 220/IRQ 7/DMA 1, MPU-401 intelligent),
plus `[sdl] fullscreen=false` and `output=surface`. The `[autoexec]` section is exactly:

```
@echo off
mount c "<work>\game"
c:
START.BAT
```

`START.BAT` runs `ckit SB220 SI7 RB330` and exits DOSBox-X when the game quits. The GOG `pause`,
the notice block and the launcher menu are not in this conf. `start` refuses any conf whose
autoexec differs from this (a test checks this, and it is also what stops an `ECHO ANSWER`-style
line from being added).

## Audio

Runs are silent by default. `prepare` writes `[mixer] nosound=true` and `[midi] mididevice=none`
(the Windows MIDI synth was playing the game's music). Nothing else in the conf changes: sb16, the
PC speaker, OPL and the MPU-401 stay configured, so the game still detects them. DOSBox-X's own
option help says `nosound` "enable silent mode, sound is still emulated though", so only the host
output is dropped; detection and timing are unchanged.

- `prepare --audio on` writes the old values (`nosound=false`, `mididevice=default`). `--audio mute`
  is the default. `plan --audio ...` prints the conf for the chosen mode and writes nothing.
- The mode is written with the conf. Switching needs `prepare --replace --audio on` (or `mute`);
  a plain `prepare` refuses a non-empty work area.
- `start` does not check the audio mode. It checks only the autoexec, so a conf in either mode starts.

## Commands

All commands take `--out DIR` (default `data/work/frua-dos`). `prepare` and `plan` take `--install`
(default the GOG folder). Work-area paths must be inside `data/`, and not inside a retail folder.

```
python tools/por_frua_dos.py plan    --design data/work/por-to-frua/area2-b20/POR2B20.DSN
python tools/por_frua_dos.py prepare --design data/work/por-to-frua/area2-b20/POR2B20.DSN [--replace]
python tools/por_frua_dos.py start   --visible --dry-run
python tools/por_frua_dos.py start   --visible
python tools/por_frua_dos.py plan --replace  --design data/work/por-to-frua/area2-b20/POR2B20.DSN
python tools/por_frua_dos.py screenshot data/work/frua-dos-shots/boot.png
python tools/por_frua_dos.py keys    <KEY> [<KEY> ...]
python tools/por_frua_dos.py stop
```

- `plan`: prints the copy list, the conf and the command line. It writes nothing and lists or starts
  no process.
- `prepare`: builds the work area. It refuses a non-empty target unless `--replace`. `--replace`
  works only on a folder that carries this tool's marker, deletes only the owned set, moves
  non-design extras to `replaced-extras-<timestamp>\`, and first moves `SAVE\` contents aside (see
  the owned set and the SAVE section). A plain re-run is refused.
- `start`: runs the checks (no other `dosbox*` process, no existing run record, marker present, conf
  exactly as generated, retail folder not named), then launches once. `--visible` drops the SDL dummy
  driver and `-noconsole`, which the screenshot and key commands need. Headless is hidden, so its
  screenshots are blank.
- `screenshot OUT.png`: PrintWindow of OUR window, through `por_dosbox_ui`. Refuses a non-`.png` name,
  any output inside `game\` (the copy that `--replace` rewrites), and any record not written for this
  work area. Store evidence in `data/work/frua-dos-shots/`, outside the work area (as in the example
  above). Live-test agents use that folder for new evidence.
- `keys`: PostMessage of exactly the keys given. Host hotkeys (ctrl+f9, alt+f4, f11) are refused
  unless `--allow-host-hotkeys` is given.
- `stop`: stops only the PID in the run record, and only if that record names this work area's conf.
  Same identity checks as `por_dosbox_run stop` (exe path and creation time).

Exit codes: 0 success; 1 usage or environment error (for example no run record); 2 refused by a guard.

## Copy protection: a person types the answer

The game's copy-protection screen asks for an answer typed in-game. **This tool never types a code
word or a protection answer, and it does not automate one.** `keys` sends only the keys given on
its command line, and nothing in the tool supplies a key on its own. When the protection screen
comes up, a person types the answer at the keyboard, or in the visible DOSBox-X window. The
GOG notice ("type anything, press ENTER") is a note for people; the tool does not act on it.

## Unknowns (what a live run has to settle)

1. **Does `START.BAT` reach the game in this conf?** `ckit SB220 SI7 RB330` is the GOG launch line;
   the conf is a DOSBox-X translation of the GOG DOSBox 0.74 conf and has not been run.
2. **How does the game select a design?** The copied design sits beside `HEIRS.DSN`. Which menu
   item loads `POR2B20.DSN` has not been observed. The live run has to find it.
3. **Does DOSBox-X accept every key in the conf?** The keys come from the GOG 0.74 conf and the PoR
   DOSBox-X conf. DOSBox-X may log warnings for keys it does not know. That is expected, not a
   failure, unless the game fails to start.
4. **Does the game need anything we excluded?** `Manual.pdf` and `Refcard.pdf` should not matter. The
   GOG files and `DOSBOX\` should not either. If the game refuses to start, add the excluded file
   back to `EXCLUDED_FILES` in the tool and rebuild.
5. **Speed.** `cycles=auto` is the GOG setting. Whether the game runs at a usable speed under
   DOSBox-X on this machine is not known.
6. **A user's own DOSBox-X blocks `start`.** Any `dosbox*` process, including one the user opened for
   their own games, makes `start` refuse, by design. Close it first.
7. **A PoR run record blocks `start` here**, and a FRUA record blocks `por_dosbox_run start`. Stop
   the first run before starting the second.
