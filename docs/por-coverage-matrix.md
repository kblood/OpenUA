# Pool of Radiance install: per-file coverage matrix

**Status: inventory only. playable: false.**

Date: 2026-11-19. Plan: [por-conversion-plan.md](por-conversion-plan.md) (milestones M1-M6).
Nothing here is a verified result. A `decoded` status means a decoder ran over the bytes
without error; it does not mean the decoded meaning was checked against the original.
No row is marked verified, because no document in the repo establishes one for any file.

## Command used

```
python tools/por_coverage_matrix.py --install "G:/Games/Pool of Radiance/POOLRAD" --out data/work/por-coverage
```

Read-only over the retail folder: every file is opened `rb`, symlinks are not followed,
nothing is written there. Outputs are git-ignored under `data/work/por-coverage/`:
`por_coverage_matrix.json` (machine-readable) and `por_coverage_matrix.md` (the table below,
generated). The table carries names, sizes, SHA-256 prefixes, and block ids and sizes only;
no file contents. Tests: `tests/test_por_coverage_matrix.py` (synthetic fixtures; the
real-install test runs only when the folder is present).

## Ranked blockers: what blocks what

1. **M1 (runtime ground truth) blocks every milestone gate that says "observed in the
   original".** M2's and M3's gates both compare against captured screens; M1 has no
   captured screen or guest-RAM dump yet. Until then every `hypothesis` and
   `framing-only` row stays where it is.
2. **M2 (wall art) is blocked by the WALLDEF -> 8X8D binding.** WALLDEF (8 banks) and 8X8D
   (8 banks) both parse, and 44 of 45 8X8D blocks pass the standard-frame check. No slot is
   bound to a tile; every reading in the probe series fails its gate. M2 needs M1.
3. **M4 (vertical slice) needs geometry plus wall art plus a text event plus one
   transition.** Geometry is the most advanced input: all 29 GEO blocks decode. The
   area-to-block binding and the start entry are not established (`por-area-evidence.md`).
   M4 therefore needs M1 (start state) and M2.
4. **M3 (text) is blocked by the ECL 0x80 codec being unchecked against the screen.** The
   codec is supported by static code evidence (`por-ecl-codec-static-probe.md`) but has no
   on-screen confirmation, and the repo's own documents disagree about its status (see
   below). M3 needs M1.
5. **M5 (events) needs ECL instruction semantics.** ECL is framing-only. Its opcodes have no
   confirmed meaning, so no event can be emitted with a claim of equivalence. M5 needs M3
   and M4's slice to test against.
6. **M6 (rest of the game) has no converter for monsters, items, character records, saves
   or the picture/sprite banks.** Their roles are not decided. 119 rows are M6, and 66 of
   those are `unknown`. This is the largest block by count, but it is last in the order.

## What the inventory says

- **153 files, 1,589,632 bytes:** 113 DAX archives, 2 DAT, 1 EXE, 1 OVR, 1 CFG, 35 other
  (34 `CHRDAT*` records and `ITEMS`, which have no extension).
- **DAX blocks: 1,245 total, 1,245 decode, 0 fail** (container parse plus signed-byte RLE, with
  each decoded size equal to its TOC raw size). The per-block failure path is exercised only by
  synthetic fixtures in the test suite.
- **One family-level check fails:** `8X8D1.DAX` block 201 (not an 8x8 frame; 1,416 bytes,
  documented as unsupported in `por-8x8d-blocks.md`). No other 8X8D or GEO check fails. WALLDEF
  has no family check in this tool.
- **Rows by status:** `decoded` 8 (GEO), `framing-only` 77, `hypothesis` 2 (the two saves),
  `unknown` 66, `verified` 0.
- **Rows by milestone:** M2 18, M3 0, M4 8, M5 8, M6 119.

## Surprises and open points

- **No row is M3.** The text codec lives inside the ECL blocks, so the ECL rows are mapped to M5
  with the M3 dependency noted. Decide whether M3 should own those rows, or whether the text
  check should be a separate sub-row.
- **The repo disagrees with itself on the codec.** `por-conversion-plan.md` calls it an
  unverified candidate. `por-ecl-codec-candidates.md` is `hypothesis-unverified`.
  `por-ecl-codec-static-probe.md` says the layout is "PoR-code-verified" by executing the
  retail unpacker in an emulator. `por-ecl-text-diagnostic.md` calls it the
  "PoR-retail-verified 6-bit codec". This matrix records the codec as static code evidence
  only, which is neither `verified` nor a screen result.
- **Install hashes match the probes' pins.** The SHA-256 values of `GAME.OVR`, `START.EXE`,
  `SAVGAMA.DAT` and `SAVGAMJ.DAT` appear in `tools/*.py` as pins (16, 16, 2 and 2 files that
  reference them). Those values are what the static probes were run against.
- **Name collisions with Krynn.** `docs/amiga-inventory.md` assigns roles to `DUNGCOM`,
  `COMSPR`, `CPIC*` and similar names. Those are Champions/Death Knights disk files, not Pool
  of Radiance evidence, so no role is taken from that file.
- **Files no existing tool understands:** all 34 `CHRDAT*` records, `ITEMS`, the 22 `MON*`
  records, and `POOL.CFG` have no decoder in the repo. The 51 picture/sprite/UI art banks
  pass container and RLE only; their pixel format is unsolved for PoR (`dax-format.md` section
  4c, derived from CoK/DoK).
- **Targets not decided:** the 51 art-bank rows and `POOL.CFG`. The item, monster and character
  rows carry the target the plan names (item, monster, save/other) even though their formats are
  undecoded. A target is written only where a doc in the repo states it.

## Table (generated by `tools/por_coverage_matrix.py`)

Columns: Blocks ok is decoded blocks over all TOC blocks. Failing block ids are TOC block ids that
did not decode. Status is one of `decoded`, `framing-only`, `hypothesis`, `unknown`. Milestone
refers to docs/por-conversion-plan.md.


Status: inventory only. playable: false.

Generated by `tools/por_coverage_matrix.py`. Read-only over the install.
Only names, sizes, hashes and block ids/sizes are recorded; no file contents.

### Counts

| Item | Value |
| --- | --- |
| Files | 153 (1589632 bytes) |
| By kind | CFG 1, DAT 2, DAX archive 113, EXE 1, OVR 1, other 35 |
| DAX archives | 113 (container failures: 0) |
| DAX blocks decoded / failing / total | 1245 / 0 / 1245 |
| Family checks failed | 1 |
| Rows by status | decoded 8, framing-only 77, hypothesis 2, unknown 66 |
| Rows by milestone | M2 18, M3 0, M4 8, M5 8, M6 119 |

### Files

| File | Kind | Bytes | SHA-256 (first 16) | Blocks ok | Failing block ids | Family | Decoder (tool) | Status | Status doc | Target | Milestone | Notes |
| --- | --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 8X8D1.DAX | DAX archive | 9711 | cce9313f23a60020 | 6/6 | none | 8X8D 8x8 tile bank | tools/por_8x8d.py check_block | framing-only | docs/por-8x8d-blocks.md | wall art | M2 | Standard-frame check; palette is assumed IBM EGA; no tile bound to a slot; PoR item order unverified. |
| 8X8D2.DAX | DAX archive | 12190 | 418fc6cfa448646d | 6/6 | none | 8X8D 8x8 tile bank | tools/por_8x8d.py check_block | framing-only | docs/por-8x8d-blocks.md | wall art | M2 | Standard-frame check; palette is assumed IBM EGA; no tile bound to a slot; PoR item order unverified. |
| 8X8D3.DAX | DAX archive | 12967 | 379aea0e70fe2f74 | 6/6 | none | 8X8D 8x8 tile bank | tools/por_8x8d.py check_block | framing-only | docs/por-8x8d-blocks.md | wall art | M2 | Standard-frame check; palette is assumed IBM EGA; no tile bound to a slot; PoR item order unverified. |
| 8X8D4.DAX | DAX archive | 14343 | 02dbb15f007e8609 | 7/7 | none | 8X8D 8x8 tile bank | tools/por_8x8d.py check_block | framing-only | docs/por-8x8d-blocks.md | wall art | M2 | Standard-frame check; palette is assumed IBM EGA; no tile bound to a slot; PoR item order unverified. |
| 8X8D5.DAX | DAX archive | 5847 | 90698c59d65d38b5 | 3/3 | none | 8X8D 8x8 tile bank | tools/por_8x8d.py check_block | framing-only | docs/por-8x8d-blocks.md | wall art | M2 | Standard-frame check; palette is assumed IBM EGA; no tile bound to a slot; PoR item order unverified. |
| 8X8D6.DAX | DAX archive | 10285 | f24577eec17af3bb | 5/5 | none | 8X8D 8x8 tile bank | tools/por_8x8d.py check_block | framing-only | docs/por-8x8d-blocks.md | wall art | M2 | Standard-frame check; palette is assumed IBM EGA; no tile bound to a slot; PoR item order unverified. |
| 8X8D7.DAX | DAX archive | 9820 | d8086eb6b52f8a0b | 5/5 | none | 8X8D 8x8 tile bank | tools/por_8x8d.py check_block | framing-only | docs/por-8x8d-blocks.md | wall art | M2 | Standard-frame check; palette is assumed IBM EGA; no tile bound to a slot; PoR item order unverified. |
| 8X8D8.DAX | DAX archive | 14510 | 05590e593534715f | 7/7 | none | 8X8D 8x8 tile bank | tools/por_8x8d.py check_block | framing-only | docs/por-8x8d-blocks.md | wall art | M2 | Standard-frame check; palette is assumed IBM EGA; no tile bound to a slot; PoR item order unverified. |
| BACPAC.DAX | DAX archive | 11328 | 17033abf359e9d27 | 1/1 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| BODY1.DAX | DAX archive | 4139 | a7ead275498703c3 | 3/3 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| BODY2.DAX | DAX archive | 7685 | 221a04bf51421c65 | 6/6 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| BODY3.DAX | DAX archive | 21505 | 7ea261c09a932931 | 16/16 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| BODY4.DAX | DAX archive | 4185 | 7de15cbbb0ea1809 | 3/3 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| BODY5.DAX | DAX archive | 8230 | b27fa5baabfe1ac0 | 6/6 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| BODY6.DAX | DAX archive | 6545 | 4212c957474012b0 | 5/5 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| BODY7.DAX | DAX archive | 5717 | 67c83e25e9c63a19 | 4/4 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| BODY8.DAX | DAX archive | 3973 | 36d6c30d15706c1a | 3/3 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CBODY.DAX | DAX archive | 23978 | 9928778ce936d070 | 128/128 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CHEAD.DAX | DAX archive | 3442 | aecd2ebbcd0f6c9d | 56/56 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CHRDATA1.ITM | other | 126 | a1927b99e61de81f | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA1.SAV | other | 285 | d7ba1321e1fca846 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA1.SPC | other | 36 | 5ad1965e13b304ef | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA2.ITM | other | 126 | 1068419d97cae13f | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA2.SAV | other | 285 | 6e82edf77f8c213f | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA2.SPC | other | 9 | dca13ba560aa8186 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA3.ITM | other | 189 | a069154daf5870f1 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA3.SAV | other | 285 | 0dd9737e34c75c0a | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA3.SPC | other | 9 | 61f7d673eb99a328 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA4.ITM | other | 189 | 2583a54045d43f64 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA4.SAV | other | 285 | a8596f9be05c439a | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA5.ITM | other | 63 | caf8e0db328867a8 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA5.SAV | other | 285 | 0dd24d3201adc5d5 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA6.ITM | other | 189 | ab5c48038c4000a6 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA6.SAV | other | 285 | 51a2a026381993f4 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATA6.SPC | other | 18 | 6aee25f3773bc03c | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ1.ITM | other | 126 | beb57c33402d8aee | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ1.SAV | other | 285 | 1bcd51f9899629b4 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ1.SPC | other | 45 | 796af05ee3361259 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ2.ITM | other | 126 | bd8a75e0c112130b | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ2.SAV | other | 285 | bc25831d3892f2ca | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ2.SPC | other | 18 | ba2b173b26799adb | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ3.ITM | other | 189 | 20d8fadd91a6a848 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ3.SAV | other | 285 | 602b97b41eda64a9 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ3.SPC | other | 18 | 237b3ae94dc00d43 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ4.ITM | other | 189 | 9cf0bc38b8f73323 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ4.SAV | other | 285 | 3ba526a9c7942b9a | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ4.SPC | other | 9 | a52efbc4fcef6d19 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ5.ITM | other | 63 | c44a4cde4a148d2c | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ5.SAV | other | 285 | 0ef73f6abd1ddb71 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ5.SPC | other | 9 | a52efbc4fcef6d19 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ6.ITM | other | 189 | 24f23ab53160c78d | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ6.SAV | other | 285 | 8a27353ead8cc566 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| CHRDATJ6.SPC | other | 27 | ecd6ab9401460850 | - | - | party character record | none | unknown | docs/por-save-state-probe.md | save/other (party state) | M6 | Character records; location fields not checked in the repo. |
| COMSPR.DAX | DAX archive | 3612 | 6bff177f6776339a | 26/26 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CPIC1.DAX | DAX archive | 6182 | 61a13e8daf91b511 | 22/22 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CPIC2.DAX | DAX archive | 11505 | d9c24617095cb341 | 38/38 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CPIC3.DAX | DAX archive | 3150 | 0e063d1b65983263 | 14/14 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CPIC4.DAX | DAX archive | 12154 | 181fe21499fce050 | 44/44 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CPIC5.DAX | DAX archive | 7779 | ace0d371b4e5a7fc | 20/20 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CPIC6.DAX | DAX archive | 8101 | f8285ccd2642a3c8 | 30/30 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CPIC7.DAX | DAX archive | 6178 | 6918aa709d53ef60 | 22/22 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| CPIC8.DAX | DAX archive | 10325 | dda82c9521fad757 | 28/28 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| DUNGCOM.DAX | DAX archive | 5664 | 96149f6bcaca8577 | 1/1 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| ECL1.DAX | DAX archive | 14564 | b1d08075869ef58a | 2/2 | none | ECL event-script block | tools/por_ecl.py (framing); tools/por_ecl_text_diagnostic.py | framing-only | docs/por-ecl-decoder.md | event script | M5 | Instruction framing and candidate edges only; no opcode semantics. The 0x80 6-bit text codec is static code evidence (docs/por-ecl-codec-static-probe.md), not screen-verified: M3. |
| ECL2.DAX | DAX archive | 19968 | 6ad6dc5aa53da82f | 3/3 | none | ECL event-script block | tools/por_ecl.py (framing); tools/por_ecl_text_diagnostic.py | framing-only | docs/por-ecl-decoder.md | event script | M5 | Instruction framing and candidate edges only; no opcode semantics. The 0x80 6-bit text codec is static code evidence (docs/por-ecl-codec-static-probe.md), not screen-verified: M3. |
| ECL3.DAX | DAX archive | 24955 | fe3f2d46ca7f71ca | 4/4 | none | ECL event-script block | tools/por_ecl.py (framing); tools/por_ecl_text_diagnostic.py | framing-only | docs/por-ecl-decoder.md | event script | M5 | Instruction framing and candidate edges only; no opcode semantics. The 0x80 6-bit text codec is static code evidence (docs/por-ecl-codec-static-probe.md), not screen-verified: M3. |
| ECL4.DAX | DAX archive | 19950 | c01eecd57718e389 | 3/3 | none | ECL event-script block | tools/por_ecl.py (framing); tools/por_ecl_text_diagnostic.py | framing-only | docs/por-ecl-decoder.md | event script | M5 | Instruction framing and candidate edges only; no opcode semantics. The 0x80 6-bit text codec is static code evidence (docs/por-ecl-codec-static-probe.md), not screen-verified: M3. |
| ECL5.DAX | DAX archive | 27914 | 475bcb10a321d78b | 5/5 | none | ECL event-script block | tools/por_ecl.py (framing); tools/por_ecl_text_diagnostic.py | framing-only | docs/por-ecl-decoder.md | event script | M5 | Instruction framing and candidate edges only; no opcode semantics. The 0x80 6-bit text codec is static code evidence (docs/por-ecl-codec-static-probe.md), not screen-verified: M3. |
| ECL6.DAX | DAX archive | 24894 | cd40ea59659fdcc0 | 4/4 | none | ECL event-script block | tools/por_ecl.py (framing); tools/por_ecl_text_diagnostic.py | framing-only | docs/por-ecl-decoder.md | event script | M5 | Instruction framing and candidate edges only; no opcode semantics. The 0x80 6-bit text codec is static code evidence (docs/por-ecl-codec-static-probe.md), not screen-verified: M3. |
| ECL7.DAX | DAX archive | 23574 | 74b9aa32373d9bbc | 4/4 | none | ECL event-script block | tools/por_ecl.py (framing); tools/por_ecl_text_diagnostic.py | framing-only | docs/por-ecl-decoder.md | event script | M5 | Instruction framing and candidate edges only; no opcode semantics. The 0x80 6-bit text codec is static code evidence (docs/por-ecl-codec-static-probe.md), not screen-verified: M3. |
| ECL8.DAX | DAX archive | 24167 | 81a07cf9ca1ac172 | 4/4 | none | ECL event-script block | tools/por_ecl.py (framing); tools/por_ecl_text_diagnostic.py | framing-only | docs/por-ecl-decoder.md | event script | M5 | Instruction framing and candidate edges only; no opcode semantics. The 0x80 6-bit text codec is static code evidence (docs/por-ecl-codec-static-probe.md), not screen-verified: M3. |
| FINAL5.DAX | DAX archive | 36603 | b8e60dbe397bc8e7 | 8/8 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| GAME.OVR | OVR | 206105 | 872964a32cef0fc3 | - | - | GAME.OVR overlay (program code) | static 8086 probes, e.g. tools/por_candidate_procs.py | framing-only | docs/por-area-evidence.md | n/a (program code) | M2 | Evidence source, not content. Holds the WALLDEF layout owner and the GEO fill; no content decoded from it. |
| GEO1.DAX | DAX archive | 2619 | e6bcc8c5ea4b1014 | 3/3 | none | GEO map block (Gen1 model) | tools/por_map.py decode_gen1_geo | decoded | docs/por-converter.md | geometry | M4 | Block layout decodes; compass labels not established; block-to-area and start entry unresolved. |
| GEO2.DAX | DAX archive | 2572 | 2035246014efdb26 | 3/3 | none | GEO map block (Gen1 model) | tools/por_map.py decode_gen1_geo | decoded | docs/por-converter.md | geometry | M4 | Block layout decodes; compass labels not established; block-to-area and start entry unresolved. |
| GEO3.DAX | DAX archive | 1761 | ce4b4ecb74b03ca1 | 2/2 | none | GEO map block (Gen1 model) | tools/por_map.py decode_gen1_geo | decoded | docs/por-converter.md | geometry | M4 | Block layout decodes; compass labels not established; block-to-area and start entry unresolved. |
| GEO4.DAX | DAX archive | 2861 | 167017243737cfac | 3/3 | none | GEO map block (Gen1 model) | tools/por_map.py decode_gen1_geo | decoded | docs/por-converter.md | geometry | M4 | Block layout decodes; compass labels not established; block-to-area and start entry unresolved. |
| GEO5.DAX | DAX archive | 3612 | 24c5b6f1bbf18b6f | 5/5 | none | GEO map block (Gen1 model) | tools/por_map.py decode_gen1_geo | decoded | docs/por-converter.md | geometry | M4 | Block layout decodes; compass labels not established; block-to-area and start entry unresolved. |
| GEO6.DAX | DAX archive | 2324 | 8bf4bbf5b1845c9d | 3/3 | none | GEO map block (Gen1 model) | tools/por_map.py decode_gen1_geo | decoded | docs/por-converter.md | geometry | M4 | Block layout decodes; compass labels not established; block-to-area and start entry unresolved. |
| GEO7.DAX | DAX archive | 3118 | 5f30b6e76ca42b56 | 4/4 | none | GEO map block (Gen1 model) | tools/por_map.py decode_gen1_geo | decoded | docs/por-converter.md | geometry | M4 | Block layout decodes; compass labels not established; block-to-area and start entry unresolved. |
| GEO8.DAX | DAX archive | 4690 | 050cd0316ebf339f | 6/6 | none | GEO map block (Gen1 model) | tools/por_map.py decode_gen1_geo | decoded | docs/por-converter.md | geometry | M4 | Block layout decodes; compass labels not established; block-to-area and start entry unresolved. |
| HEAD1.DAX | DAX archive | 1863 | 20f95a9acd7c3626 | 3/3 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| HEAD2.DAX | DAX archive | 2808 | 98420012ee7e4070 | 5/5 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| HEAD3.DAX | DAX archive | 12403 | 1413773d5c2841bf | 21/21 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| HEAD4.DAX | DAX archive | 1702 | edb292f32c4213e1 | 3/3 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| HEAD5.DAX | DAX archive | 6708 | fda77add43df4d83 | 11/11 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| HEAD6.DAX | DAX archive | 4577 | f6c7b6b67341b1d4 | 7/7 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| HEAD7.DAX | DAX archive | 6192 | 3359dbf1a1726ee3 | 10/10 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| HEAD8.DAX | DAX archive | 1814 | 0435c5b0d9ac9a99 | 3/3 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| ICON.DAX | DAX archive | 1287 | 6ca4bce61eb5c31c | 6/6 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| ITEM1.DAX | DAX archive | 2785 | 54216036d2897201 | 7/7 | none | item data / item graphics | none | unknown | - | item | M6 | Not started as a converter (docs/por-conversion-plan.md). Role of each file not classified. |
| ITEM2.DAX | DAX archive | 632 | 48bedd08c0750aa1 | 8/8 | none | item data / item graphics | none | unknown | - | item | M6 | Not started as a converter (docs/por-conversion-plan.md). Role of each file not classified. |
| ITEM3.DAX | DAX archive | 4687 | 84d71e83b5d51b02 | 10/10 | none | item data / item graphics | none | unknown | - | item | M6 | Not started as a converter (docs/por-conversion-plan.md). Role of each file not classified. |
| ITEM4.DAX | DAX archive | 2364 | 468b427186027fdb | 10/10 | none | item data / item graphics | none | unknown | - | item | M6 | Not started as a converter (docs/por-conversion-plan.md). Role of each file not classified. |
| ITEM5.DAX | DAX archive | 2130 | 4c03380630a978d6 | 4/4 | none | item data / item graphics | none | unknown | - | item | M6 | Not started as a converter (docs/por-conversion-plan.md). Role of each file not classified. |
| ITEM6.DAX | DAX archive | 27 | bb26f127d13ae6f8 | 1/1 | none | item data / item graphics | none | unknown | - | item | M6 | Not started as a converter (docs/por-conversion-plan.md). Role of each file not classified. |
| ITEM7.DAX | DAX archive | 81 | f83968c1b177bfa8 | 1/1 | none | item data / item graphics | none | unknown | - | item | M6 | Not started as a converter (docs/por-conversion-plan.md). Role of each file not classified. |
| ITEM8.DAX | DAX archive | 716 | c6c1c456f99a8848 | 5/5 | none | item data / item graphics | none | unknown | - | item | M6 | Not started as a converter (docs/por-conversion-plan.md). Role of each file not classified. |
| ITEMS | other | 2050 | ece7dc8d8331c9b9 | - | - | item data / item graphics | none | unknown | - | item | M6 | Not started as a converter (docs/por-conversion-plan.md). Role of each file not classified. |
| MON1CHA.DAX | DAX archive | 1766 | 304cf750bac1474a | 15/15 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON1ITM.DAX | DAX archive | 792 | 048e3f8e2a434004 | 13/13 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON2CHA.DAX | DAX archive | 3254 | 30ba6c43886dcf9a | 28/28 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON2ITM.DAX | DAX archive | 1293 | 06a69dd2a63077a4 | 19/19 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON2SPC.DAX | DAX archive | 150 | 8ab7c7a7593466eb | 4/4 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON3CHA.DAX | DAX archive | 2521 | bfcea37ee0ebb754 | 20/20 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON3ITM.DAX | DAX archive | 1329 | 8ba4c7f722469c67 | 18/18 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON4CHA.DAX | DAX archive | 3006 | e6f6de26dcd8880d | 26/26 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON4ITM.DAX | DAX archive | 349 | e9c8ee5a987a498c | 8/8 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON4SPC.DAX | DAX archive | 904 | 4e87bb3aeb9d6a87 | 16/16 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON5CHA.DAX | DAX archive | 2377 | dd8bc74ea450a581 | 19/19 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON5ITM.DAX | DAX archive | 739 | dd3bf78c479909b8 | 12/12 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON5SPC.DAX | DAX archive | 238 | d711f338646c474a | 8/8 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON6CHA.DAX | DAX archive | 2562 | 2ad12c6a1f3b1f8a | 22/22 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON6ITM.DAX | DAX archive | 978 | b56cf3c70e13f311 | 11/11 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON6SPC.DAX | DAX archive | 124 | c3304d4a8b5fad3c | 6/6 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON7CHA.DAX | DAX archive | 2773 | af406dd08cd0e4b0 | 24/24 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON7ITM.DAX | DAX archive | 1320 | 86ef5f43c05db3c1 | 18/18 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON7SPC.DAX | DAX archive | 36 | e068cfe5d81874f8 | 2/2 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON8CHA.DAX | DAX archive | 2042 | 3d47476ed41519a0 | 18/18 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON8ITM.DAX | DAX archive | 350 | ffeebbd582254289 | 6/6 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| MON8SPC.DAX | DAX archive | 134 | b5d80a56634e30b7 | 6/6 | none | monster record / graphics / special | none | unknown | - | monster | M6 | Not started as a converter (docs/por-conversion-plan.md). |
| PIC1.DAX | DAX archive | 36273 | ff636705387218dc | 7/7 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| PIC2.DAX | DAX archive | 71533 | aa0f7e67e65b362e | 13/13 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| PIC3.DAX | DAX archive | 15316 | 44fc6edc72bad4a6 | 3/3 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| PIC4.DAX | DAX archive | 91885 | 346d2f48680a7693 | 17/17 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| PIC5.DAX | DAX archive | 46750 | 522f71a6de97a59e | 10/10 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| PIC6.DAX | DAX archive | 66888 | 2c93668dc322c482 | 14/14 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| PIC7.DAX | DAX archive | 67804 | 4171a7d575b562cc | 14/14 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| PIC8.DAX | DAX archive | 67227 | 760cf9042110bbf4 | 14/14 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| POOL.CFG | CFG | 35 | 36aa303978757554 | - | - | install configuration | none | unknown | - | not decided | M6 | Named in the DOS open log only. |
| RANDCOM.DAX | DAX archive | 755 | 9e176f9521f0157c | 1/1 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| SAVGAMA.DAT | DAT | 13137 | abca248371287c43 | - | - | saved-game snapshot (two pinned saves) | tools/por_save_state_probe.py | hypothesis | docs/por-save-state-probe.md | save/other | M6 | Byte observations and candidate fields only; not a save schema; runtime_established false. |
| SAVGAMJ.DAT | DAT | 13137 | 4b64213a9d19d082 | - | - | saved-game snapshot (two pinned saves) | tools/por_save_state_probe.py | hypothesis | docs/por-save-state-probe.md | save/other | M6 | Byte observations and candidate fields only; not a save schema; runtime_established false. |
| SPRIT1.DAX | DAX archive | 5613 | a7a822a1fb883aa6 | 5/5 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| SPRIT2.DAX | DAX archive | 16768 | 413c1dd3a1a78712 | 15/15 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| SPRIT3.DAX | DAX archive | 6124 | 890f70ff6fb131f0 | 7/7 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| SPRIT4.DAX | DAX archive | 11176 | 3a32d1a894ab35c5 | 12/12 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| SPRIT5.DAX | DAX archive | 13174 | edcba16aab8187fe | 11/11 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| SPRIT6.DAX | DAX archive | 13727 | 53b777d72abba897 | 14/14 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| SPRIT7.DAX | DAX archive | 12985 | 11090b90c51a655a | 12/12 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| SPRIT8.DAX | DAX archive | 14853 | 046fb1431b1401e7 | 12/12 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| SQRPACI.DAX | DAX archive | 69788 | 88c7892b2b0fb969 | 2/2 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| START.EXE | EXE | 65231 | d825df2b174675c9 | - | - | START.EXE (program code) | static probes, e.g. tools/por_int3f_handler.py | framing-only | docs/por-int3f-handler.md | n/a (program code) | M2 | Evidence source, not content. INT 3Fh vector sites located; handler semantics not established. |
| TITLE.DAX | DAX archive | 33898 | 7944ab87afbe0002 | 2/2 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |
| WALLDEF1.DAX | DAX archive | 2147 | 7a6102b9a38b2400 | 3/3 | none | WALLDEF wall-definition bank | tools/por_walls.py census_walldef | framing-only | docs/por-converter.md | wall art | M2 | Records counted; WALLDEF slot -> 8X8D binding unresolved (every reading fails its gate). |
| WALLDEF2.DAX | DAX archive | 4044 | bfbd4106d6207ea2 | 6/6 | none | WALLDEF wall-definition bank | tools/por_walls.py census_walldef | framing-only | docs/por-converter.md | wall art | M2 | Records counted; WALLDEF slot -> 8X8D binding unresolved (every reading fails its gate). |
| WALLDEF3.DAX | DAX archive | 4289 | 86a8b136b0254398 | 4/4 | none | WALLDEF wall-definition bank | tools/por_walls.py census_walldef | framing-only | docs/por-converter.md | wall art | M2 | Records counted; WALLDEF slot -> 8X8D binding unresolved (every reading fails its gate). |
| WALLDEF4.DAX | DAX archive | 4956 | e1729459c867048b | 6/6 | none | WALLDEF wall-definition bank | tools/por_walls.py census_walldef | framing-only | docs/por-converter.md | wall art | M2 | Records counted; WALLDEF slot -> 8X8D binding unresolved (every reading fails its gate). |
| WALLDEF5.DAX | DAX archive | 2121 | 26d2dbab7054fc22 | 2/2 | none | WALLDEF wall-definition bank | tools/por_walls.py census_walldef | framing-only | docs/por-converter.md | wall art | M2 | Records counted; WALLDEF slot -> 8X8D binding unresolved (every reading fails its gate). |
| WALLDEF6.DAX | DAX archive | 3492 | d1b1ebc727dca3e6 | 5/5 | none | WALLDEF wall-definition bank | tools/por_walls.py census_walldef | framing-only | docs/por-converter.md | wall art | M2 | Records counted; WALLDEF slot -> 8X8D binding unresolved (every reading fails its gate). |
| WALLDEF7.DAX | DAX archive | 3176 | cbb055cf16e516cd | 5/5 | none | WALLDEF wall-definition bank | tools/por_walls.py census_walldef | framing-only | docs/por-converter.md | wall art | M2 | Records counted; WALLDEF slot -> 8X8D binding unresolved (every reading fails its gate). |
| WALLDEF8.DAX | DAX archive | 4998 | 1fc950ad158ef154 | 7/7 | none | WALLDEF wall-definition bank | tools/por_walls.py census_walldef | framing-only | docs/por-converter.md | wall art | M2 | Records counted; WALLDEF slot -> 8X8D binding unresolved (every reading fails its gate). |
| WILDCOM.DAX | DAX archive | 5786 | b56655e896772d11 | 1/1 | none | picture / sprite / UI art bank | tools/dax container + RLE (this tool, via por_map) | framing-only | docs/dax-format.md | not decided | M6 | Container and RLE pass; pixel content not decoded for PoR. dax-format.md section 4c: complex-frame variant unsolved (CoK/DoK evidence). |

