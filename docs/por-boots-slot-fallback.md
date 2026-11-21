# PoR / OpenUA: A5 slot -13448 "Boots" fallback — evidence boundary

Scope: the headless-boot fix in `src/main.c` (`seed_boots_slot()`), its test
`tests/test_boots_slot_fallback.py`. Nothing else changed.

## What is established

- A5 slot **-13448** is a DATA string-pointer. `src/engine/boot.c` (the A4-map
  seeding comment, ~line 11799) identifies it as **STRS+8954**, text `Boots`.
  It feeds `l31cc` -> `g_str_22253`, which the phase-5 boot check compares
  against. When that string is empty the check mismatches and the
  copy-protection challenge (`jt931`) runs, which blocks the headless boot.
- On the DOS CKIT path the generated A4 map is **empty**
  (`src/engine/a4_map.c`: `g_a4_map_count = 0`, `g_a5int_map_count = 0`), so
  the A4-map path never populates -13448. Nothing in the existing boot code
  seeds it there.
- The CKIT-derived STRS resource at offset **+8954** is exactly `Boots\0`
  (byte-exact check against the staged FRSC resource, as reported in the task
  brief; not re-run as part of this change). The first `Boots` occurrence, at
  **+1188**, is a different string position and is deliberately *not* used.

## What the fallback does

`seed_boots_slot(&g_a5_long(-13448), strs_base, strs_size)` runs after
`boot_a5_seed_defaults()` and only writes the slot when all of these hold:

1. the slot is still **zero** (the DATA/DREL replay and the A4 map have priority;
   a populated slot is never touched);
2. the STRS resource is present (`strs_base != NULL`);
3. `strs_size >= 8954 + 6` (the full `Boots\0` fits);
4. the six bytes at +8954 are exactly `B o o t s \0`.

No search, no other offset, no other slot. If any condition fails the function
returns 0 and the slot stays zero, which is the pre-existing behaviour.

## What is NOT established

- **Not a retail patch or answer key.** The seed keys on the user's own STRS
  bytes at one CKIT-derived position. It does not contain or emit any game text.
- **Not a verification of the protection.** The seed makes the phase-5 marker
  compare succeed so the headless boot skips the `jt931` challenge. It does not
  implement, check, or validate the manual-word challenge. Treat a boot that
  passes this way as a test-harness result, not as the original copy check.
- **Only -13448 is seeded.** Other A4-map slots remain zero on this path; the
  fallback does not claim the DOS build is otherwise equivalent to the Mac replay.
- **Mac-offset equivalence is not claimed.** The +8954 position is the CKIT STRS
  layout. The Mac STRS layout was not compared here.
- **Not run in an emulator in this change.** The host-side tests exercise the
  extracted helper only. No Hatari/ST boot was run for this change.
- **Inert on other STRS builds.** If the resource differs at +8954 (other
  version, other bytes), the exact-match gate fails and the original headless
  hang returns. That is intended.

## Tests

`tests/test_boots_slot_fallback.py` extracts the block between the
`BEGIN/END boots-slot-fallback` markers, compiles it with the host C compiler
(skipped if none is on PATH) and runs synthetic STRS blobs: exact match, length
boundary (+6 fits / +5 rejected), decoy at +1188, near-miss bytes, populated
slot, NULL resource, and empty resource. A structural check asserts the call
follows `boot_a5_seed_defaults()`.
