# Pool of Radiance: do the 12 absent far-call windows match START.EXE with the segment words masked?
> **Note (2026-11-19):** the raw evidence folders cited below under `data/work/` were pruned; see [data-work-pruned-2026-11-19.md](data-work-pruned-2026-11-19.md). Findings stand; regenerate the raw output with the named tool if needed.

**Status: MASKED-OPERAND-HYPOTHESIS-ONLY. `playable: false`.** This is a diagnostic test of one
hypothesis, not a mapping and not proof of origin. Nothing here says a routine was **executed or
called**, reached by control flow, or what it does. GoldBox is not used as evidence anywhere.

Tool: [`tools/por_target_mask_probe.py`](../tools/por_target_mask_probe.py). Tests:
[`tests/test_por_target_mask_probe.py`](../tests/test_por_target_mask_probe.py). Output (git-ignored):
`data/work/por-target-mask-probe/por_target_mask_probe.json`.

Builds on [por-overlay-group-map.md](por-overlay-group-map.md). The tool imports
`tools/por_overlay_group_map.py` **unchanged** for the group map, the exact window classification, the
pins, and the dump reader. It adds no edit to any existing file.

---

## The question

The overlay-group probe left 12 far-call target windows with no exact pinned match: 6 distinct live
targets (`1F6F:0626` ×7 sites, `1F6F:09E3`, `1F6F:0D68`, `1C57:02E8`, `20FF:0000`, `20FF:0104`). Its
earlier scratch check, which masked the 16-bit segment word after each `9A`, found one START.EXE
candidate per target. This probe turns that check into a tool with explicit guards and falsification
cases. It asks one question: **does each absent window match exactly one pinned file once only the
far-call segment words are masked?**

## Method

1. **Scope.** The 12 sites whose exact status is `absent` in the unchanged overlay probe, grouped by
   distinct live target (6). The window is the 32 live bytes at `target_linear` in the dump.
2. **Mask.** A greedy left-to-right scan. A `9A` at window index `i` with `i+4` inside the window is a
   far-call opcode: bytes `i+3` and `i+4` (the segment word) are masked, and the scan resumes at `i+5`
   so the 2-byte offset word is never read as an opcode. A `9A` whose segment word would run past the
   window is reported as a tail opcode and not masked. Nothing else is masked: the `9A` byte and the
   offset word must match exactly.
3. **Guards against broad masking.**
   - At most **4** masked operands per window (8 of 32 bytes). Over budget is `refused-broad-mask`.
   - The anchor is the **longest contiguous unmasked run**. It must be at least **8** bytes, or the
     window is `not-evaluable`.
   - The unmasked bytes must carry at least **8 distinct values**, or the window is `not-evaluable`.
     This stops padding or a repeated fill from matching many places by chance.
4. **Search.** Every offset where the anchor occurs in GAME.OVR or START.EXE is a start candidate. A
   candidate is accepted only if **every unmasked byte** matches. The target is
   `masked-unique-<file>` only if exactly **one** candidate exists across both files. Two or more is
   `masked-ambiguous`; none is `masked-absent`.
5. **Reporting.** Per target: masked operands and byte count, unmasked byte count, the exact anchor
   offset and length, the candidates per file, and for each masked word the live segment, the file
   segment, and their delta. `masked_deltas_equal_group_delta` says whether every masked delta equals the
   group's own uniform relocation delta.
6. **Consistency (not a gate).** For each live segment, the displacement (file offset minus segment
   offset) of each unique candidate, and whether those displacements agree.

## Result on the retail dump

Pins matched before the run (GAME.OVR 206,105 bytes, START.EXE 65,231 bytes, both SHA-256 pinned, by the
unchanged probe). Dump `data/work/por-wheel-live-capture/ram-000000-100000.bin`, base `0`.

| Live target | Sites | Masked bytes | Anchor (unmasked run) | Candidate (START.EXE) | Masked delta | Displacement |
| --- | ---: | ---: | ---: | --- | --- | --- |
| `1C57:02E8` | 1 | 2 | 23 @ 0 | `0x423A` | `0x1866` | `0x3F52` |
| `1F6F:0626` | 7 | 2 | 25 @ 0 | `0x76EF` | `0x1866` | `0x70C9` |
| `1F6F:09E3` | 1 | 2 | 24 @ 0 | `0x7AAC` | `0x1866` | `0x70C9` |
| `1F6F:0D68` | 1 | 2 | 23 @ 0 | `0x7E31` | `0x1866` | `0x70C9` |
| `20FF:0000` | 1 | 2 | 16 @ 0 | `0x89C7` | `0x1866` | `0x89C7` |
| `20FF:0104` | 1 | 2 | 19 @ 13 | `0x8AB3` | `0x1866` | `0x89AF` |

- All 6 targets: **`masked-unique-START.EXE`**, zero GAME.OVR candidates, and exactly one candidate
  each. Each has one masked operand (2 masked bytes, 30 unmasked). The anchors are 16 to 25 bytes, with
  at least 23 distinct byte values in each.
- Every masked segment word has live-minus-file delta **`0x1866`**, the same uniform delta the overlay
  probe measured across all 30 far-call sites of the group. The masked words were read independently of
  that measurement, so this is a cross-check, not an input.
- Segment `1F6F` (3 targets): one displacement, **`0x70C9`**, uniform. It is the same displacement as
  the exact unique copy at `1F6F:01DF` → START `0x72A8` from the overlay doc. That is a consistency
  observation, not a proof.
- Segment `20FF` (2 targets): displacements **`0x89AF` and `0x89C7` disagree**. The two windows
  are `0x104` apart in the dump, but their START candidates are `0xEC` apart. Either they are not one
  contiguous block, or one candidate is wrong. The probe does not decide which. This segment's
  consistency check **fails**.

The results match the earlier scratch check offset for offset (`0x423A`, `0x76EF`, `0x7AAC`, `0x7E31`,
`0x89C7`, `0x8AB3`).

## Why the candidates are not chance

A masked candidate must match all 30 unmasked bytes of the window exactly. Given anchors of 16 to 25
distinct byte values, the chance of a random window matching somewhere in about 0.5 MB of pinned data is
negligible. The real risk is systematic, not random: the mask model could be wrong, or the masked
2 bytes per operand could hide a real difference. Two checks address that: the delta equals the group's
delta, and the displacement agrees within a segment. The first passes for all six. The second passes for
`1F6F` and fails for `20FF`.

## Hypothesis, not established match

| Claim | Status |
| --- | --- |
| Each absent window matches one pinned START.EXE offset when the segment words of its far-call operands are masked | **Tested here** (hypothesis, diagnostic) |
| Those segment-word deltas equal the group's own relocation delta `0x1866` | Observed (cross-check) |
| The `1F6F` candidates share one displacement with the exact `1F6F:01DF` copy | Observed (consistency) |
| The `20FF` candidates are one contiguous block | **Not supported** (displacements differ) |
| The masked windows are exact copies of pinned bytes | **Not claimed** (the masked bytes differ by construction) |
| Any of the six routines was executed or called, or is reached by control flow | **not_established** |
| What any routine does, or any PoR meaning | **not_established** |

## Falsification cases (synthetic, in the test file)

| Case | Expected | Test |
| --- | --- | --- |
| Positive: only the segment word differs | `masked-unique-START.EXE`, anchor 22 at 0xA, delta `0x1866` | `test_exact_search_misses_but_masked_search_finds_one_start_candidate` |
| Wrong operand offset (live offset `+1`) | `masked-absent` | `test_wrong_operand_offset_is_absent` |
| Wrong opcode (live `9A` → `90`) | no operand masked; `masked-absent` | `test_wrong_opcode_is_absent_and_masks_nothing` |
| Repeated candidate in one file | `masked-ambiguous`, 2 hits | `test_repeated_candidate_in_one_file_is_ambiguous` |
| Candidates in both files | `masked-ambiguous`, one per file | `test_candidates_in_both_files_are_ambiguous` |
| No hit | `masked-absent` | `test_no_hit_is_absent` |
| Five far-call operands in one window | `refused-broad-mask`, no candidates even when the file holds the window | `test_broad_mask_is_refused_even_when_the_file_contains_the_window` |
| Longest unmasked run below 8 | `not-evaluable` | `test_short_unmasked_run_is_not_evaluable` |
| Unmasked bytes with 2 distinct values | `not-evaluable` | `test_low_information_bytes_are_not_evaluable` |
| `9A` inside another operand's offset word | not read as an opcode | `test_offset_word_holding_0x9a_is_not_read_as_an_opcode` |
| `9A` whose segment word runs past the window | reported as tail, not masked | `test_tail_far_call_is_reported_not_masked` |
| Unpinned GAME.OVR or START.EXE | `Refusal` (pin), before any window is tested | `test_unpinned_install_is_refused_at_the_pipeline` |
| No install folder given and no env var | exit 2 | `test_missing_install_folder_exits_2` |

## Limitations

- **The mask is an assumption.** It presumes the loader rewrote the segment word and nothing else. The
  greedy scan is not instruction-aligned, so a `9A` inside non-operand bytes could be masked by mistake.
  The budget and the anchor guards limit that, but do not rule it out.
- **Systematic error is not excluded.** Only 2 bytes per operand are free, so chance matches are not the
  concern; a wrong model is. The delta and displacement checks are the discriminators, and `20FF` fails
  one of them.
- **`20FF` is unresolved.** The two windows do not fit one START block at one displacement. The probe
  does not say whether they belong to different code or whether one candidate is wrong.
- **`1C57:02E8` has no consistency check.** It is the only target in its segment.
- **The pipeline's group map is not re-tested here.** The overlay probe's own tests cover it. This tool's
  synthetic tests exercise the window classifier and the pin refusal.
- **The dump is caller-declared non-atomic** (from the overlay doc). Nothing here uses it as a snapshot.
- **No runtime evidence.** Static bytes and one dump only. No GameLink, DOSBox, or live run was used.

## Commands

```sh
python tools/por_target_mask_probe.py --install "G:/Games/Pool of Radiance/POOLRAD"
python -m pytest tests/test_por_target_mask_probe.py -q
OPENUA_POR_INSTALL="G:/Games/Pool of Radiance/POOLRAD" python -m pytest tests/test_por_target_mask_probe.py -q
```

The first command exits `0` when every absent target is `masked-unique`, and `1` otherwise. Its status is
`masked-candidates-unique`, not `ok`, so it cannot be read as a proof. This status reports only that
each absent target has one masked candidate; it does **not** require segment-displacement consistency
(`20FF` fails that check). Exit `2` is a named refusal.
