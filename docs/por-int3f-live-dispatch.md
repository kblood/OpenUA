# Pool of Radiance INT 3Fh live dispatch: handler invocation, callf target, and the 0x37 question

**Status: LIVE, START.EXE init only, no keys sent. `playable: false`.** Two DOSBox-X debugger runs on a
temporary copy of the retail install show the INT 3Fh handler (routine A, `12C6:02E6`) **invoked by the
real vector**, its inline proc word, and the far pointer it calls. The far pointer is `12C6:02E5`, which is
a bare `retf`. **No overlay dispatch and no ECL opcode `0x37` dispatch was observed.** Nothing here
establishes gameplay behaviour.

Follows [por-int3f-runtime-capture.md](por-int3f-runtime-capture.md) (IVT read, routine A at `12C6:02E6`)
and [por-int3f-handler.md](por-int3f-handler.md). Companion verifier:
[`tools/por_int3f_live_probe.py`](../tools/por_int3f_live_probe.py), tests in
`tests/test_por_int3f_live_probe.py`.

---

## Verdict

| Question | Answer | Evidence |
| --- | --- | --- |
| Is routine A's handler **truly invoked** by the INT 3Fh vector? | **Yes.** Stop at `12C6:02E6` (first instruction of the handler) with a valid INT frame on the stack | Run 2, stop 1; run 1 manual stop; 18 further handler-entry stops in run 1 |
| What does the frame say? | Saved `IP=0022`, `CS=0C4C`, `FLAGS=7246` at `1D16:3FF6` | Run 2 `e1-frame` dump; verifier `ok` |
| Is the caller at the saved address a `CD 3F`? | **Yes** at `0C4C:0020` (`CD 3F`), inline word at `0C4C:0022` = **`02AD`** | Run 2 `D 0C4C:0010`, row `0C4C:00000020 CD 3F AD 02 00 ...` |
| Does routine A push that word for the callf? | **Yes.** The word is popped into `EBX` at the callf stop | Run 2 `12C6:032A` panel `EBX=000002AD`; run 1 `[SS:3FE2]=02AD` at `12C6:0320` |
| What is the far pointer at `DS:43F0` when the callf is reached? | **`12C6:02E5`** (bytes `E5 02 C6 12`) | Run 2 `12C6:032A`; run 1 at the first callf and at a later callf (`ptr2`) |
| Where does the callf go? | **`12C6:02E5` = `CB` (`retf`).** Confirmed by breakpoint stop, then return to `12C6:032E` | Run 2 `BP 12C6:02E5` stop with `ESP=3FE0` (run 1 showed `ESP=3FE4` at the callf), stack `2E 03 C6 12` |
| Is there an overlay dispatch behind the callf? | **Not observed.** The callf target returns at once | Run 2 landing; run 1's later callf pointers were the same |
| Is ECL opcode `0x37` dispatched? | **Not observed.** No GAME.OVR code ran through INT 3Fh in these windows | See "What this does not show" |
| Do the static candidates `1DF0` / `1CC3` (stubs 21 and 20) appear live? | **No.** 17 distinct live proc words were seen; neither candidate word is among them | Run 1 loop, `BX` at `12C6:032A` |
| Does the arity comparison change? | It is still **CONDITIONAL**. The live callf path is a no-op, so it neither confirms nor refutes stack discipline for a real callee | [por-candidate-procs.md](por-candidate-procs.md) |

---

## Pinned inputs (read-only, re-verified after every run)

| File | Size | SHA-256 | Mtime (UTC) |
| --- | ---: | --- | --- |
| `START.EXE` | 65,231 | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` | 2021-03-21 12:42:56 (unchanged) |
| `GAME.OVR` | 206,105 | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` | 2021-03-21 12:43:04 (unchanged) |

Checked before the runs and after cleanup: sizes, mtimes, and hashes match the pins. The install was copied
under `%TEMP%` for every emulator run; the original was only read by the static tools and the verifier.

DOSBox-X: `dosbox-x.exe` SHA-256 `3F548183DC0E937482B531CF72C024108636AF822F2C89E19E757A318CC4D509`
(the pin in `tools/por_runtime_capture_plan.py`), copied from the GoldBox build folder into the scratch copy.
The debugger helper `DosboxDebuggerInput.dll` was copied from the GoldBox tools folder. GoldBox was not written.

---

## Run 2 (clean, the reference sequence)

Scratch copy only; config `cycles=fixed 25000`, SDL dummy video and audio, `nosound`, `DEBUGBOX START.EXE`.
No keys were sent. Breakpoints were armed at the entry stop (`1796:0012`) in this order, then `RUN`:

1. `BP 12C6:02E6`, `BP 12C6:032A`, `BP 12C6:02E5`.
2. `RUN` → stop at `12C6:02E6`. Registers: `DS=14A0 ES=14A0 SS=1D16 ESP=3FF6`. `D 1D16:3FF6` → `22 00 4C 0C 46 72`
   (IP `0022`, CS `0C4C`, FLAGS `7246`). `D 0C4C:0010` → `0C4C:0020  CD 3F AD 02 00 CD 3F 3B 00 00 CD 3F 5D 01 00 00`.
3. `RUN` → stop at `12C6:032A` (`callf [43F0h]`). `EBX=000002AD`, `DS=14A0`, `ES=0C4C`, `AX=0000FFFF`.
   `D 14A0:43F0` → `E5 02 C6 12 16 21 42 21 96 39 4C 0C 05 00 FF FF`.
4. `RUN` → stop at `12C6:02E5`, `ESP=3FE0`. `D 1D16:3FE0` → `2E 03 C6 12 A0 14 A0 14 ...`
   (return `12C6:032E`, the byte after the 4-byte `callf`).
5. `D 12C6:02E0` → `00 1F CA 02 00 CB 55 8B EC 50 ...`: `12C6:02E5 = CB` (retf), `12C6:02E6 = 55` (push bp).

The verifier reproduces steps 2 to 5 from the snapshot files (`status: ok`, exit 0):

```text
python tools/por_int3f_live_probe.py --install PATH/TO/POOLRAD --snapshots SNAPDIR \
    --event "entry|<regs at 12C6:02E6>|<D SS:SP>|<D CS:(IP-16)>" \
    --event "callf|<regs at 12C6:032A>|<D 14A0:43F0>|<D 12C6:02E0>" -o OUTDIR
```

The verifier output records `entry ok 12C6:000002E6`, `callf ok 12C6:0000032A`, `ptr_43f0 12C6:02E5`,
`target first_byte CB`, `classification retf-noop`, and `static_cd3f_sites_with_word ["0x042d9"]` for the word
`02AD` (a single static `CD 3F AD 02` site in START.EXE; the mapping from live `0C4C:0020` to that file offset
is **not** established).

---

## Run 1 (exploratory, same entry sequence, longer)

Run 1 armed the same three breakpoints, then a bounded loop (no keys) that recorded each stop to a file.
Findings from it, with the reliability of each:

- **Handler entries:** the manual stop and 18 further `12C6:02E6` stops in the loop. Each frame reads IP `0022`
  and FLAGS `7246`. Caller CS varied from stop to stop (for example `0C12`, `0C0D`, `0C04`, `0BFF`, `0BF9`,
  `0BF4`, `0BF1`, `0BEE`), decreasing. **Not explained.** The caller bytes for those later CS values were
  **not** read validly (a tool bug, see below), so `CD 3F` at them is unverified.
- **Proc words:** `EBX` at 17 `12C6:032A` stops gave 17 distinct words: `0x00F7 0x0283 0x02A0 0x045E 0x0640
  0x07C0 0x08F6 0x0BD9 0x0E60 0x1206 0x1245 0x12FB 0x1932 0x2256 0x23E0 0x2B0D 0x37B0`. Each occurs as
  `CD 3F <word>` in START.EXE, one static site each (`0x12FB` has two). This is a static cross-check of live values,
  not a mapping of segments.
- **Far pointer:** `D 14A0:43F0` read at the first callf (`12C6:02E5`), and again at a later callf after the
  loop (`ptr2`, `E5 02 C6 12`). **The loop's own pointer reads are invalid:** a `D` command with a bad start
  offset returned `14A0:0000` (the `BEWARE` text), not `14A0:43F0`. Those 17 values must not be used. A corrected
  loop would be needed to say the pointer was `12C6:02E5` at every callf.
- **Command stream:** keystrokes sent while the emulator was running were not submitted. They accumulated on one
  input line (`TD 0C12:0010BP 12C6:02E5RUN...`) and stopped the debugger from taking commands. The process was
  then stopped and a clean run 2 replaced it. Run 2 is the reference; run 1 is supporting only.

---

## Static reference (file offsets, zero-skew from the runtime placement of routine A)

Runtime placement from [por-int3f-runtime-capture.md](por-int3f-runtime-capture.md): `12C6:0000` = file `0xA716`.

| Live | File | Bytes | Meaning |
| --- | ---: | --- | --- |
| `12C6:02E5` | `0xA9FB` | `CB` | `retf`: the callf target |
| `12C6:02E6` | `0xA9FC` | `55` | handler entry, `push bp` |
| `12C6:02FA` | `0xAA10` | `26 FF 37` | `push es:[bx]`: the inline proc word |
| `12C6:0320` | `0xAA36` | `5B` | `pop bx` |
| `12C6:032A` | `0xAA40` | `FF 1E F0 43` | `callf [43F0h]` |

Static search of the pinned files for `[43F0]` references (opcode-specific, not exhaustive): START.EXE has
one writer, install routine A's `mov word [43F0],2E5` at file `0xA7DE`, and one reader, the callf at `0xAA40`.
GAME.OVR has no `CD 3F` bytes and no `43F0` reference of the forms searched. START.EXE has 442 `CD 3F` pairs,
mostly in the stub table between file `0x355` and `0xC71`.

---

## What this does not show

1. **No overlay dispatch.** The only callf target observed is `12C6:02E5`, a `retf`. Nothing loaded from GAME.OVR
   ran through INT 3Fh in these windows. GAME.OVR contains no `CD 3F` bytes, so an INT 3Fh issued from GAME.OVR code
   would need a runtime-generated `CD 3F`, which was not seen.
2. **No `0x37` dispatch.** The dispatcher compare `cmp al,0x37` (GAME.OVR `0x3D9E`) was not reached and was not
   armed. The routes in [por-runtime-capture-assessment.md](por-runtime-capture-assessment.md) still need a
   gameplay state that reaches opcode `0x37`. A startup-only run does not supply one.
3. **The static candidates `0x92C3` and `0x9196` (GAME.OVR) and stubs `1DF0` / `1CC3` (START) are not live.**
   None of their proc words appeared in the 17 live callf stops. The live words are START-stub words, and no mapping
   from a proc word to a GAME.OVR offset is established.
4. **The pointer's writer is unknown.** `DS:43F0` was `12C6:02E5` at three direct reads (run 1 first callf, run 1
   later callf, run 2 callf). Static search found only install routine A as a writer, with the forms searched; no
   other write was found by those forms, and the search was not exhaustive. A memory-write watch is the way to
   settle this (see next evidence).
5. **The return path after the retf.** Run 2 confirms the callf returns to `12C6:032E`. The rest of routine A
   (the `pop` sequence, `iret`, and the `sub [bp+2],2` / `jnz` at `12C6:0301` that rewrites saved state) is not
   observed dynamically here. The static note on saved-IP rewriting stays open.
6. **Caller segments.** Caller CS varied across run 1 (`0C12` down to `0BEE`) while the saved IP stayed `0022`.
   Why is not established. The START image base is also not established, so these values are not mapped to
   file offsets.
7. **The arity comparison** in [por-candidate-procs.md](por-candidate-procs.md) stays **CONDITIONAL**. This capture
   shows a no-op callee, not a stack-using one.

---

## Blockers

- **A startup-only run does not reach a non-no-op callf.** Every observed callf returned at once.
- **The debugger input path is fragile.** Commands sent while the emulator is running can accumulate and block
  further commands. Use only when a stop is confirmed (register panel changed and `I->` prompt shown), and keep the
  check.
- **No gameplay route is recorded here** and none may be driven under the task's rules.

## Next evidence that would settle it

1. **A memory-write watch on `14A0:43F0`** (four bytes) in run-2 style, to name the instruction that writes the pointer
   after the first callf. If DOSBox-X's debugger has no write breakpoint, use a stop-and-read at every callf with a
   correctly formed `D 14A0:43F0` (one check per callf, no loop shortcut).
2. **A corrected loop**: every callf stop reads `D 14A0:43F0` with its full start address, every handler entry reads
   the caller at `CS:(IP-16)`, and each stop is verified by its register panel before the next command.
3. **Caller mapping**: the load segment of START in this run (the entry CS `1796` gives load segment `0824`, as in
   [por-int3f-runtime-capture.md](por-int3f-runtime-capture.md); the PSP is at `0814`) and an anchor, such as a string
   or a stub run, so that `0C4C:0020` maps to one file offset.
4. **Only then**, with a route that reaches opcode `0x37` (not supplied here): arm `GAME.OVR` `0x3D9E` at the observed
   overlay segment, and check whether a callf target other than `12C6:02E5` appears.

---

## Cleanup and reproduction

- Both DOSBox-X processes were stopped. Both scratch folders (install copy, emulator copy, helper, snapshots) were
  deleted from `%TEMP%`. Nothing from the install, emulator, or snapshots is in the repository. Only offsets, short
  byte evidence (16 bytes or less per item), this document, the verifier and its tests were added.
- GoldBox: read-only (the emulator and helper were copied out). Nothing written there.

---

## Tests

`tests/test_por_int3f_live_probe.py` (synthetic only): register-panel parsing and refusal; static `CD 3F <word>`
search; an entry event at the handler address with a `CD 3F` caller, and the two mismatch cases (wrong address, no
`CD 3F`); a callf event with a `retf` target, a non-`retf` target, and no target dump; pin refusal for unpinned
installs; bad event spec and missing snapshot folder refusal; deterministic JSON with `playable: false`.

```text
python -m pytest -q tests/test_por_int3f_live_probe.py tests/test_por_int3f_runtime_capture.py tests/test_por_int3f_handler.py
  -> 32 passed, 2 skipped (retail tests need OPENUA_POR_INSTALL)
OPENUA_POR_INSTALL="PATH/TO/POOLRAD" python -m pytest -q tests/test_por_int3f_runtime_capture.py tests/test_por_int3f_handler.py
  -> 22 passed
```
