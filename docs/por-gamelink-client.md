# PoR GameLink client (OpenUA-local)
> **Note (2026-11-19):** some `data/work/` paths cited below are absent from this checkout. Folders listed in [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md) were deleted as scratch. Mac-release inputs (resource forks, `disasm/`, `gamedata`, `mac12`) belong to the upstream author's Mac workflow and were never present in this checkout — see docs/mac-release.md. Findings stand.

**Status: CLIENT ONLY. playable: false. One live read-only framebuffer check performed; no gameplay input or code execution captured.**

`tools/por_gamelink.py` is a stdlib-only, Windows-only client for DOSBox-X's GameLink v4
shared-memory channel. It can read status, read the framebuffer, read guest RAM, and send
keys. It does **not** launch DOSBox-X, does **not** write guest RAM, does **not** send mouse
input, and does **not** touch the retail install. Its tests are synthetic and never open a
live DOSBox-X channel.

Companions: [por-runtime-capture-assessment.md](por-runtime-capture-assessment.md) (why a
capture is still blocked), [por-int3f-runtime-capture.md](por-int3f-runtime-capture.md).

---

## Provenance: what is generic, what is not

Read-only sources: `GoldBox/docs/engine/research/dosbox-x-gamelink-automation.md` and
`GoldBox/tools/dosbox_gamelink.py`. Nothing in GoldBox was edited.

| Item | Class | Where it came from | Carried here? |
| --- | --- | --- | --- |
| Mapping `DWD_GAMELINK_MMAP_R4`, mutex `DWD_GAMELINK_MUTEX_R4` | Generic DOSBox-X | GoldBox client; hard-coded literals in the binary (strings scan, 2026-07-17) | Yes |
| Protocol version byte = 4 | Generic | GoldBox client, upstream `gamelink.h` cited there | Yes; anything else is refused |
| Header layout (version, flags, 64 B, program at +66, 260 B), frame header (12 B), 1280x1024 max frame, key bitmap (8 x uint32), RAM size + RAM region after the core record | Generic | GoldBox client offsets | Yes, with the caveats below |
| PC set-1 scancodes for the named keys | Generic | GoldBox `SCAN_CODES` | Yes (same table) |
| Consumption handshake: write key state, set ready=1, wait for ready=0 | Generic | GoldBox client | Yes |
| Framebuffer pixels read as B,G,R,A; PNG alpha forced opaque | Generic, **not verified here** | GoldBox `write_png`; upstream README (per GoldBox) | Yes, see "Unverified" |
| Singleton hazard: one machine-wide channel; collisions with a second dosbox-x | Generic | GoldBox 2026-07-17 entry | Yes; the guard implements the mitigation |
| `FLAG_WANT_KEYB` | Generic name, value not recorded | GoldBox proof run | Reported raw as hex; not interpreted |
| Program name `COMMAND` / `GAME`, frame sizes 720x400 / 640x400 | **Observations from one session or one game** | GoldBox proof and Gateway session | **No.** Frame size is bounded only by the protocol max |
| Secret of the Silver Blades startup route (two Downs + Enter, slot A, party menu) | **Title-specific route** | GoldBox `secret-startup-input-trace.md` | **No** |
| Curse of the Azure Bonds / Gateway / DQK menu and combat routes, the ECL/GEO evidence, the `dosbox_ollama_agent.py` checkpoint loop, the `dosbox_x_debugbox_probe.ps1` debugger channel | **Title-specific or other tooling** | GoldBox | **No** |
| `[sdl] mouse_emulation=always` | DOSBox-X config for mouse, out of scope | GoldBox 2026-07-18 entry | **No** (no mouse commands here) |
| `AUTOTYPE` / `ADDKEY` | Generic DOSBox-X options | GoldBox | Not used; this client does not configure DOSBox-X |
| Retail PoR pins, GAME.OVR/START.EXE hashes, descriptor segments 3581/30CF/3089 | **PoR-specific** | OpenUA capture assessment | **No** |

Nothing in the client encodes a Gold Box route, a save, a menu, or a CS:IP. The only PoR
connection is the documentation that points at the assessment.

## Unverified in this checkout

These come from the GoldBox source and notes, not from a live run here:

- **Layout constants.** The offsets are the GoldBox client's. The client was not run against
  a live DOSBox-X in this session, so the layout is trusted, not observed.
- **Framebuffer byte order and format 1.** GoldBox's `write_png` reads B,G,R,A; the error text
  there says "RGBA". The client follows the write_png reading. A visual check on the first
  live frame is required before trusting colours.
- **Region size bound.** Bounds come from `VirtualQuery` on the view. If DOSBox-X ever maps
  pages with mixed attributes, the reported region can be smaller than the mapping, and reads
  are refused rather than over-read. That is the safe direction, but it has not been seen.
- **The 1-second consume timeout** and the 50 ms polling are GoldBox's values.

## Commands

All commands accept `--timeout SECONDS` (channel wait) and `--pid N` (require N to be the sole
dosbox-x process). Output is JSON on stdout; refusals go to stderr.

```powershell
python tools/por_gamelink.py status
python tools/por_gamelink.py --pid 4242 status
python tools/por_gamelink.py press up up s --pace 0.25 --hold 0.15   # sends input
python tools/por_gamelink.py screenshot data/work/por-gamelink/frame.png
python tools/por_gamelink.py screenshot data/work/por-gamelink/next.png --after-sequence 79 --wait 5
python tools/por_gamelink.py peek 0x400 0x20
python tools/por_gamelink.py dump-memory data/work/por-gamelink/ram.bin --start 0 --length 0x100000
```

Keys: letters, digits, `up down left right enter esc space backspace insert`, keypad
`kp_*`, `shift ctrl alt`, `semicolon backslash`. A `+` combines keys: `up+s` holds `up`, then
`s`, and releases in reverse. Anything else is a `ValueError` before any input is sent.

Write only under `data/` (git-ignored) or a temporary folder. Never write output into the retail
install.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Success |
| 1 | Other error (bad argument, RAM range refused, mapping error) |
| 2 | Refused by a guard: platform, process count, PID mismatch, protocol version, or the process list was incomplete |
| 3 | Stale or incomplete frame, guest did not consume input, mutex or channel timeout |

## Guards and their limits

Every read and every input operation runs `ProcessGuard.check` **before** it touches shared
memory and again **after** a read. Input checks run before each key edge, including each
release.

- **Process count.** Refuses unless exactly one process named `dosbox*.exe` (case-insensitive)
  runs. The pattern is deliberately broad: a differently named DOSBox-X build counts too, so
  the guard refuses more, not less.
- **PID.** With `--pid N`, the sole process must be N.
- **Platform.** Anything except `win32` is refused before any OS call.
- **Protocol.** Version byte must equal 4, or the operation is refused.
- **Frames.** A frame is only returned if its format is 1, its size is within 1280x1024, its
  header is unchanged across the payload read, and (with `--after-sequence`) its sequence moved
  forward within half the 16-bit ring. A frame that does not advance is `StaleFrame`.
- **Memory dumps.** Each chunk is a separate guarded read. The guest runs between chunks, so
  **a dump is not an atomic snapshot**. A change in the reported RAM size aborts the dump.
- **Input release.** If a key-down was sent and the guard then refuses, the client still tries
  to release it, but the release also goes through the guard. If the release is refused, the
  client reports the scancodes that may still be held (`keys_possibly_still_held_scancodes`).
  It does not force more input to clear them.

### What this does NOT prove

The guard shows that **one** dosbox-x process was running at each check. It does **not** prove
that the shared mapping belongs to that process. Three gaps remain:

1. **Ownership is inferred, not observed.** The mapping and mutex are machine-wide names. A
   stale mapping from a dead process, or a process that is not GameLink master, would still
   pass the count.
2. **Check-to-use race.** A second dosbox-x can start between a check and the shared-memory
   access. The before/after checks narrow that window to the duration of one operation. They do
   not close it.
3. **Count is not identity.** Two agents could each see "one process" at different times.

**Advice for a capture.** Treat any GameLink-driven result as unverified unless the capture also
records an independent identity check (a boot banner, a hash-locked mount path, or a resident
byte check) and this client's `status` output is taken at the start and end of the run.

- Launch DOSBox-X only through the capture owner's harness, and record its PID.
- Pass `--pid <that PID>` on every client call. If the PID changes or a second process appears,
  stop and re-run the whole capture.
- Check exclusivity again before each key sequence and before each screenshot that will be used
  as evidence, not only at the start.
- On a refusal, do **not** kill processes by name. Stop only the PID your own harness started, or
  wait for the other session to end. The GoldBox notes record a concurrent agent losing its
  session to a blanket `Stop-Process -Name dosbox-x`.

## Tests

```sh
python -m pytest -q tests/test_por_gamelink.py
```

The suite is synthetic: an in-memory fake of the view, fake process lists, and a Windows-only
round trip over a private mapping and mutex with unique names. It never starts DOSBox-X and never
sends input.

Coverage: key encoding, scancode bitmap, header and frame parsing, incomplete and stale frames,
the sequence ring, RAM range refusals, PNG output (CRC and channel order), the process guard
(zero, two, PID mismatch, guard checks before any shared-memory access), mid-press refusal with
the held-key report, the protocol version gate, the dump-size change, poke window refusals, the absence of mouse
and click commands, and CLI exit codes.

Result on 2026-11-17 (Windows 10, Python 3.13.7, pytest 9.2.0): **63 passed**, none skipped.

## Scope and deliberate omissions

- No DOSBox-X launch, no config files, no AUTOTYPE.
- Guest-RAM writes only through `GameLink.poke` (added 2026-11-20): refused unless the range lies wholly in
  one of `POKE_WINDOWS` = (0x1B4AD, 3) party x/y/facing and (0x3DA10, 1024) the decoded GEO map buffer; the CLI
  `poke` needs `--i-know-this-edits-emulator-ram`. It edits the emulator's RAM only, never a file. Verified
  live 2026-11-20: poking block `GEO2.DAX/9` and `3,5 E`, then `left`, redrew the view and status line for that map.
- No mouse commands (GoldBox's `move`/`click` were not ported).
- No debugger channel and no breakpoints. Use the existing debugger helpers for those.
- No vision or agent loop.

## Next step (not run)

The first live read-only check is recorded in
[`por-gamelink-live-check-2026-11-17.md`](por-gamelink-live-check-2026-11-17.md). It read a
pre-existing PoR session's status and one screenshot; the frame is legible and its colors
decoded plausibly. It stopped at the translation-wheel prompt. Before any key is sent in a
future capture, confirm protocol 4, the program string matches the launch, the frame is
non-empty, and the PNG colors look right. No PoR route or key sequence is established by
this check.

## Claim boundary

- Proves (synthetic tests): the client's encoding, parsing, bounds and refusal logic behave as
  written, including the Win32 call path against a private mapping created by the test.
- Does not prove: that a live DOSBox-X exposes this layout; the framebuffer byte order on a real
  frame; that the mapping belongs to the one dosbox-x process; that any Gold Box or PoR route
  reaches any code.
- Retail PoR files: not read, not written by this client or its tests.
