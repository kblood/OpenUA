# Pool of Radiance GameLink live client check (2026-11-17)
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: live read-only framebuffer check; no gameplay input or code execution captured.**
This checks that the new OpenUA-local GameLink client can read one existing DOSBox-X
session and convert its framebuffer to PNG. It does not establish any overlay, GEO,
event, wall-render or campaign behavior.

## Observed session

The process was already running when inspected. Its command line pointed at
`data/work/por-gamelink-run/run1/probe.conf`, mounting the temporary copy
`data/work/por-geo-run/POOLRAD`. The process was left running; no key or debugger command
was sent during this framebuffer check.

`python tools/por_gamelink.py --pid 34644 status` reported:

| Field | Value |
| --- | --- |
| Process | PID 34644, DOSBox-X build from the read-only GoldBox build tree |
| GameLink protocol | 4 |
| Program | `START` |
| RAM size | 16 MiB |
| Frame | sequence 102, 640 x 400, format 1 |

`python tools/por_gamelink.py --pid 34644 screenshot data/work/por-gamelink-client-live-check/por-frame-pid34644.png`
returned the same frame sequence. The decoded screen is legible and shows the game asking
for the Pool of Radiance translation-wheel code word. The PNG SHA-256 is
`E7A9EE96CCD383256D438CF66CFA5DA14A1D91C0544B2BCF3BD7A689922A8782`.

The separate GOG Code Generator remained running as PID 40708 and was not restarted or
interacted with. Its accessibility tree exposed only unnamed custom elements; two
computer-use screenshot attempts timed out. No code word was guessed or entered.

## File integrity and limits

The live config names the temporary copy, not the retail install. At the time of this
check, `GAME.OVR` and `START.EXE` in the retail install still matched the temporary copy
and the existing pins:

| File | SHA-256 | Retail matches temp copy |
| --- | --- | --- |
| `GAME.OVR` | `872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614` | yes |
| `START.EXE` | `d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd` | yes |

This confirms that the GameLink client connected to a live DOSBox-X GameLink v4 channel,
read a frame, and produced a legible image. The framebuffer color conversion worked for
this frame. It does not prove which process owns the machine-wide mapping; the client
only confirmed that PID 34644 was the sole `dosbox*.exe` process before and after the
read. No keys were sent, so the game remains at its codewheel prompt. No runtime hit was
captured for an overlay, ECL handler, GEO loader or wall renderer.

## Follow-up read-only memory snapshot

A later check used the same PID guard to read 1 MiB of guest memory without sending input.
The dump is non-atomic. A new offline validator found the pinned `START.EXE` MZ entry
window once at linear `0x29262`, and checked the copied-segment/PSP relation. The validator
does not observe CPU registers or prove the copied code was executing at the snapshot.
Candidate reads at `2925:4422` and `1866:4422` do not establish DS or the fixup delta.
Details and the dump hash are in [`por-live-dump-identity.md`](por-live-dump-identity.md).
