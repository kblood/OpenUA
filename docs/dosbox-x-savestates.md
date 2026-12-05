# DOSBox-X save states vanish (Pool of Radiance)

Status: **fixed and verified by the user on 2026-11-19** (see "Result of the
first test"). The sections before it are the original diagnosis, written before
that test. All states recorded here are Pool of Radiance states.

## What was observed

- Save states (slots 1-3, named PoR / PoR2 / PoR3, program START) were accepted
  by the UI.
- No save files could be found on disk afterwards.
- After restarting DOSBox-X the slots were empty.
- The only related artifact: an **empty** folder
  `C:\Users\Caldor\AppData\Local\DOSBox-X\SAVE` (created 2026-11-19 18:02), next
  to the per-version configs `dosbox-x-2026.07.02.conf` (18 bytes, only the
  `CONFIGFILE_INTRO` line, written 17:51) and `dosbox-x-2026.10.01.conf`
  (124 KB, from a different version).
- A search of AppData, Documents, Desktop, the DOSBox-X work folder and
  `data/` for recently-modified `*.sav` / `*save*` / `*.state` files found
  nothing from DOSBox-X.

## Documented behaviour (sources)

| Point | What the sources say |
|---|---|
| Slots and files | "support for up to 100 save slots, selectable from the menu, as well as the option to use your own save files." — [Feature Highlights](https://github.com/joncampbell123/dosbox-x/wiki/DOSBox%E2%80%90X%E2%80%99s-Feature-Highlights) |
| `-savedir [path]` (command line) | "Uses the specified path as DOSBox-X's save path, including the location for the saved states." No default given. — [Command-Line Options](https://github.com/joncampbell123/dosbox-x/wiki/DOSBox%E2%80%90X%E2%80%99s-Command%E2%80%90Line-Options) |
| `-defaultdir [path]` | Sets the default path for files including `dosbox-x.conf`. With no path, uses the primary config file's directory. — same page |
| `-promptfolder` / `-nopromptfolder` | Show / suppress the prompt for a working directory at startup. — same page |
| `working directory option` | Values: `autoprompt` (auto-decide whether to prompt), `config`, `custom` (use `working directory default`), `default` (similar to autoprompt, but asks whether to save the selected folder), `force`, `noprompt`, `program`, `prompt`, `userconfig`. Default in the shipped config: `default`. — `data/work/dosbox-x/dosbox-x.reference.full.conf` lines 221-231 and 476 (also `CHANGELOG.txt` ~line 4258, which introduced the option) |
| `working directory default` | "The default directory to act as DOSBox-X's working directory." Default: empty. — reference conf line 477 |
| `saveslot` / `savefile` | `saveslot` = default slot 1-100; `savefile` = a named save file used instead of the slot if set. Both default to slot 1 / empty. — reference conf lines 490-491 |
| `saveremark` | Default `true`: DOSBox-X asks for a remark on every save. — reference conf line 493 |

Not found in any fetched source: the exact default folder for `.sav` files on
Windows, and the file-name pattern. The wiki pages fetched were last edited in
2022 and do not describe the `[dosbox]` config keys. A search for the
configuration-file wiki page returned 404.

## Hypotheses for why the states vanished (unverified)

1. **Working-directory ambiguity (most likely, moderate-low confidence).**
   With `working directory option = default`, DOSBox-X decides or asks at start
   which folder is its working directory, and the save-state location follows
   that folder. The empty `AppData\Local\DOSBox-X\SAVE` created at 18:02 suggests
   that, at least at that point, the save folder resolved under the *user config
   directory*, not under the game or this repo. If the prompt was dismissed or
   auto-decided differently between launches, the next launch would look in a
   different place. This explains "accepted but not found" and "empty after
   restart", but I have no direct evidence of the actual path used.
2. **Write failed after the UI accepted the save (low-moderate).** The empty
   SAVE folder is consistent with DOSBox-X creating the folder and then not
   writing a file in it. One search result reports a crash when saving with an
   SDL1 build (anecdotal). The build here is the SDL2 `dosbox-x.exe`, but this
   was not checked.
3. **Remark prompt cancelled (low).** `saveremark = true` shows a remark dialog
   on each save. If it was cancelled, no state is written. The UI would then
   not report success, so this is unlikely given the report.
4. **Overlay mount is NOT the cause (high confidence).** `[autoexec]` mounts C:
   as an overlay onto `data\work\dosbox-x\overlay`. Save states are written by
   the emulator host process, not by guest DOS writes, so the DOS overlay should
   not capture or hide them. (Not checked against the source, only against how
   the feature is documented.)
5. **Per-version user config is not the cause (moderate).** The 18-byte
   `dosbox-x-2026.07.02.conf` has no settings. The `2026.10.01` file has the
   working-directory keys commented out; it belongs to another version and is
   not expected to load for this binary. Load order of user config vs. `-conf`
   was not confirmed in source. If the user config is read after `-conf`, it
   could override keys, but it currently sets none of the save or working-dir
   keys, so it is not a suspect.

## Config change made

File: `data/work/dosbox-x/pool-dosboxx.conf` (git-ignored). Backup:
`data/work/dosbox-x/pool-dosboxx.conf.bak`.

Added to `[dosbox]` (nothing else changed):

```ini
[dosbox]
machine=svga_s3
memsize=16
working directory option=custom
working directory default=C:\Modding\OpenUA\data\work\dosbox-x\work
saveslot=1
```

Created the folder `data/work/dosbox-x/work` (empty). **No `SAVE` subfolder was
created**: no source says states go to `<workdir>\SAVE`. If the human's test
shows a different location, the actual location is the answer, not this folder.

The [sdl], [cpu], [dos] and [autoexec] sections are unchanged. The
`[autoexec]` section is unchanged; it mounts `G:\Games\Pool of Radiance` as C:
and the overlay on top, as before. Nothing in this change writes to G:\.

## Verification steps for the human (do not skip the "before closing" step)

1. Open a terminal in `C:\Modding\OpenUA\data\work\dosbox-x`.
2. Start DOSBox-X: `dosbox-x.exe -conf pool-dosboxx.conf`
3. If a working-directory prompt appears, accept the folder
   `C:\Modding\OpenUA\data\work\dosbox-x\work`. Note what the prompt says.
4. Enter the codeword and reach the main menu.
5. Save to slot 1: use **Capture > Save state** (or Ctrl+F5 if that is the
   default mapping; the menu item is the reliable route). Enter a remark if
   asked.
6. **Before closing DOSBox-X**, check in another Explorer window or terminal:
   `dir C:\Modding\OpenUA\data\work\dosbox-x\work`
   A new file should appear with a non-zero size. Note its exact name and
   extension. Also check `C:\Users\Caldor\AppData\Local\DOSBox-X\SAVE` for any
   new file.
7. Only if a file appeared: close DOSBox-X, start it again with the same
   command, and load slot 1 (F9, or Capture > Load state).
8. Report back: (a) whether a file appeared and its full path, (b) its size,
   (c) whether slot 1 loads after restart. If nothing appears in step 6, report
   the path shown by any working-directory prompt and whether any error
   message appeared.

Never write to `G:\Games\Pool of Radiance` and never touch the GoldBox folder.

## Open questions

- The exact on-disk default for `.sav` files on Windows, not found in the
  sources above.
- Whether `-savedir` has a config-file equivalent in this build; it is documented
  only as a command-line option.
- Whether the user config is loaded before or after `-conf`.

## Result of the first test (2026-11-19, human-run)

With `working directory option=custom` and
`working directory default=C:\Modding\OpenUA\data\work\dosbox-x\work`, saving
from the main menu produced files on disk:

- `data/work/dosbox-x/work/save/1.sav` (264,717 bytes) — the slot-1 state. So
  states are written to `<working directory>\save\<slot>.sav`.
- `data/work/dosbox-x/PoR.sav` (264,803 bytes) — a state the human saved to a
  named file, which landed in the DOSBox-X program directory.

`AppData\Local\DOSBox-X\SAVE` stayed empty. This supports (but does not prove)
the earlier hypothesis that states had been going to a working directory that
changed between launches.

Verified by the human on 2026-11-19: after a restart, loading a saved state
worked (no codeword prompt needed). A later save to the name `PoR` overwrote
`data/work/dosbox-x/PoR.sav` (271,507 bytes, 20:23:19); `work/save/1.sav`
(264,717 bytes) is the older slot-1 state. Saving to a name writes next to
`dosbox-x.exe`; saving to a slot writes `work/save/<slot>.sav`. Copy a state
you want to keep, because saving to the same name/slot overwrites it.

Backups of those two states (byte-identical on 2026-11-25) are in
`data/work/dosbox-x/states/`: `slot1-20261119-2021.sav` and
`PoR-20261119-2023.sav`.

## The first three states are not lost

The states reported as vanished are on disk in the repository root:
`save/1.sav`, `save/2.sav`, `save/3.sav` (264,422 / 264,402 / 272,484 bytes).
Each records remark `PoR` / `PoR2` / `PoR3`, program `START`, and a time of
2026-11-19 18:12 to 18:14. Likely cause (not verified): that launch used the
repository root as its working directory, which fits hypothesis 1.

The `save/` folder is untracked and not git-ignored. Do not commit it: save
states contain game memory.

## Unlimited Adventures needs no save state

The isolated Unlimited Adventures copy (`tools/por_frua_dos.py`, program
`CKIT`) does not need a save state. Its startup screen ("RULE BOOK, PAGE (n) /
WHAT IS WORD # n ...") looks like a codeword check, but the GOG release
accepts any word (user, 2026-12-02). Type T E S T ENTER there. The Pool of
Radiance states above do not apply to it, and the never-type codeword rule is
for Pool of Radiance only.
