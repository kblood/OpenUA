# PORSLICE wall sets: opaque-facet fix in the wall-set chooser

**Status: OFFLINE. `playable: false`. `tier_c: DOS-observed pending`. Label: HYPOTHESIS.** The fix removes the transparent binding; whether the new faces draw is not yet observed.
Written 2026-11-26 by a Haiku implementation agent. Follows [por-group2-walls.md](por-group2-walls.md) sections 5 and 7, which found the cause and proposed this change. No emulator run; `por_frua_dos` not called; nothing committed.

Labels: **OBSERVED** = read from a file by a command run here; **PORT** = the port's own code; **HYPOTHESIS** = an inference with a stated test.

---

## 1. What changed

**Code (`tools/por_wallset_match.py`, `frua_candidates`, line 271-ish):** a FRUA wall-set facet is a candidate only if its piece has at least one opaque pixel (`px != FRUA_TRANSPARENT`, 255). Before, a facet was usable when `w > 0 and h > 0` only. Nothing else in the tool changed.

```python
ok = item is not None and item["w"] > 0 and item["h"] > 0 \
    and any(px != FRUA_TRANSPARENT for px in item["px"][: item["w"] * item["h"]])
```

**Tests (`tests/test_por_wallset_match.py`):**

| test | what it pins |
|---|---|
| `test_all_transparent_facet_is_not_a_candidate` | an all-255 facet is `usable: False` with no `features`; its neighbour stays usable |
| `test_facet_with_one_opaque_pixel_is_a_candidate` | one index-1 pixel in 64 is usable; opaque = 1/64 |
| `test_opacity_test_changes_only_the_transparent_facets` | same candidate count, keys, nibbles, expressibility and items; only the transparent facets drop out |
| `test_transparent_facet_is_not_chosen_as_best_facet` | (set 12, facet 0) is never a usable candidate |
| `test_real_opacity_test_excludes_exactly_the_three_transparent_facets` (real data) | exactly `{(9,0), (9,4), (12,0)}` are unusable in the real libraries |

Run (install env set, FRUA root):

    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" \
        python -m pytest tests/test_por_wallset_match.py -q -p no:cacheprovider

Result: **37 passed**. The real-data test ran and passed.

Env note: `OPENUA_FRUA_DOS` must be the install root (`G:/Games/Unlimited Adventures`), not `.../DISK2`. The existing test `test_real_designs_name_exactly_the_evidenced_wall_ids` reads `HEIRS.DSN` from that folder and fails with `.../DISK2`. This is not caused by the change.

**Fixed-set mode (no `--choose-art-sets`):** manifests are byte-identical (checked: `data/work/por-wallset-opaque-fixedmode/manifests` against `data/work/por-wallset-match/manifests`, all six `cmp` equal). Its JSON differs in one diagnostic field: `areas[*].slots[*].proposal.best` for PoR slots 4 (area 1), 14 (area 2), 4 (areas 3 and 4). The best non-expressible candidate was the transparent set 9 facet 0 and is now set 9 facet 2. No manifest or design reads that field.

---

## 2. Chooser re-run (new folder)

Command: `docs/por-wallset-match.md` section 2b, with a new `--out`:

    python tools/por_wallset_match.py --install "G:/Games/Pool of Radiance" \
        --frua "G:/Games/Unlimited Adventures/DISK2" \
        --loadpieces data/work/por-loadpieces-census/retail/por_loadpieces.json \
        --choose-art-sets --out data/work/por-wallset-opaque

Output: `data/work/por-wallset-opaque/` (`por-wallset-match.json`, `.md`, `manifests/area-{1,2,3,4,6,8}.json`). `frua.unusable_candidates` = set 9 facet 0, set 9 facet 4, set 12 facet 0 (OBSERVED). Same 364 triples searched.

**Old** = `data/work/por-wallset-match-sets/` (the manifests `data/work/por-slice/run-corrected-sets` was built from; the area-2 manifest sha256 `43248ea3...` matches the module record). Left untouched.

### 2a. Per-area diff, old vs new (OBSERVED)

| area (manifest) | art_sets old | art_sets new | Wall2 | slots rebound (PoR slot: old nibble → new nibble) | summed score, old → new (milli; gain over 5/8/1) |
|---|---|---|---|---|---|
| 1 → GEO005, 006, 007 | [5, 12, 13] | [5, 10, 13] | 12 → **10** | 4: 6→12; 5: 6→12; 9: 5→8; 10: 3→9; 13: 10→9 (5 slots) | 11713 → 11505 (402 → 194) |
| 2 → GEO008, 009, 010 | [5, 12, 16] | [5, 13, 16] | 12 → **13** | 4: 6→7; 5: 8→7; 14: 6→7; 15: 6→7 (4 slots) | 11416 → 11206 (387 → 177) |
| 3 → GEO011, 012 | [5, 12, 13] | [5, 10, 13] | 12 → **10** | 4: 6→12; 5: 6→12; 9: 5→8; 10: 3→9; 13: 10→9 (5 slots) | 11713 → 11505 (402 → 194) |
| 4 → GEO013, 014, 015 | [5, 12, 13] | [5, 10, 13] | 12 → **10** | 4: 6→12; 5: 6→12; 9: 5→8; 10: 3→9 (4 slots) | 11317 → 11088 (370 → 141) |
| 6 | [5, 7, 13] | same | none | none | 11857 (184, unchanged) |
| 8 | [5, 10, 16] | same | none | none | 8619 (119, unchanged) |
| 5, 7 | no wall rows | no wall rows | none | none | n/a |

**Which areas change Wall2:** areas 1, 2, 3 and 4. Areas 6 and 8 do not. Area 1's manifest is not used by any PORSLICE area number; it lands on GEO005-007 (see the mapping note below).

**Which nibbles rebind:** the nibbles listed above. Nibble 6 (= group 1 facet 0, the old Wall2 id 12 facet 0) and nibble 10 (= group 2 facet 4, id 12 facet 4) are the ones that go away in the PORSLICE areas.

**Mapping note (OBSERVED):** the census numbers the FRUA file, and the module picks each manifest by its PoR file (`data/work/por-slice/run-opaque-facets/module/loss-report.md`): `GEO1.DAX` (FRUA GEO005-007) → area-1 manifest; `GEO2.DAX` (GEO008-010) → area-2; `GEO3.DAX` (GEO011-012) → area-3; `GEO4.DAX` (GEO013-015) → area-4. So area 2's manifest changes GEO008-010, not only GEO010.

Nibble = `5*group + facet + 1`. The old Wall2 id 12 is **8X8DC set 3**. The new Wall2 ids are 10 (8X8DC set 1) and 13 (8X8DC set 4). Id 12 no longer appears anywhere in PORSLICE.

### 2b. Slot-level choices, old → new (OBSERVED, `art_choice` of each slot)

Format: nibble, `id/facet` (score). The id of a Wall2 or Wall3 nibble is the manifest's `art_sets` entry for that group.

| area | slot | old | new |
|---|---|---|---|
| 1, 3, 4 | 4 | 6, 12/0 (0.924) | 12, 13/1 (0.677) |
| 1, 3, 4 | 5 | 6, 12/0 (0.646) | 12, 13/1 (0.638) |
| 1, 3, 4 | 9 | 5, 5/4 (0.764) | 8, 10/2 (0.777) |
| 1, 3, 4 | 10 | 3, 5/2 (0.745) | 9, 10/3 (0.758) |
| 1, 3 | 13 | 10, 12/4 (0.796) | 9, 10/3 (0.817) |
| 2 | 4 | 6, 12/0 (0.621) | 7, 13/1 (0.642) |
| 2 | 5 | 8, 12/2 (0.680) | 7, 13/1 (0.704) |
| 2 | 14 | 6, 12/0 (0.924) | 7, 13/1 (0.677) |
| 2 | 15 | 6, 12/0 (0.646) | 7, 13/1 (0.638) |

Area 4's slot 13 is unchanged (5/2, nibble 3).

**Transparent-binding check (OBSERVED):** the old manifests bound (12, 0) to nibble 6 for **2,459** edges in GEO005-015 (277 + 231 + 170 + 241 + 182 + 334 + 63 + 319 + 269 + 150 + 223). New manifests and the new design bind none of `{(9,0), (9,4), (12,0)}` (a programmatic check over all manifests and all `art_choice` entries: 0 hits).

**Score threshold: the tool defines none.** `por_wallset_match.py` has no acceptance threshold; the score only ranks. So this is a report, not a check. The lowest chosen score moves from **0.621** (old, area 2 slot 4) to **0.638** (new, several slots on 13/1). Rows below 0.70 go from 14 to 17. No slot fell out of the choice. The lowest new row sits on a facet that is only 30% opaque (section 5).

---

## 3. Rebuilt design

Build (same arguments as `run-corrected-sets`, the new manifests, a new output; console log `data/work/por-slice/run-opaque-facets-console.txt`):

    python tools/por_slice_build.py --install "G:/Games/Pool of Radiance" \
        --frua-install "G:/Games/Unlimited Adventures" \
        --wall-manifests data/work/por-wallset-opaque/manifests --out data/work/por-slice/run-opaque-facets

Result: all stages pass. Gates geometry, wall art, text, encounter, transition and GAME001 start pass; runtime view not-run. Verdict: `pass (playable false; tier_c not-run; runtime view not-run)`. The tool is documented as read-only for the install; this run did not separately verify that.

**Rebuilt design: `data/work/por-slice/run-opaque-facets/final/PORSLICE.DSN`**

**Comparison with `data/work/por-slice/run-corrected-sets/final/PORSLICE.DSN` (OBSERVED):**

- **File list:** identical, 29 files (GAME001.DAT and GEO005-GEO033.DAT).
- **Bytes:** GEO005-GEO015 differ. The other 18 GEO files and GAME001 are byte-identical.

| file | differing bytes | | file | differing bytes |
|---|---|---|---|---|
| GEO005 | 340 | | GEO011 | 101 |
| GEO006 | 248 | | GEO012 | 379 |
| GEO007 | 195 | | GEO013 | 403 |
| GEO008 | 308 | | GEO014 | 189 |
| GEO009 | 195 | | GEO015 | 244 |
| GEO010 | 356 | | **total** | **2,958** |

  All 2,958 differing bytes are in the **low nibble** (the texture slot). **0** change the high nibble (the wall type). All files keep their length (12,962 bytes).
- **Sidecars and events:** `encounters/encounter-events.json`, `transitions/transition-events.json`, `newphlan/newphlan-events.json` and `slice-build.json` are identical once the GEO sha256 fields and the folder paths are masked. `slice-report.md` is byte-identical. `module/por-game-module.json` differs only in 11 `detail` strings (the art_sets and nibble counts, for example "HDR[4..6] is the manifest's art_sets [5, 10, 13] … 12 (set 13 facet 1) x289").

---

## 4. Census of the new design (OBSERVED)

    python -I tools/por_group2_wall_census.py data/work/por-slice/run-opaque-facets/final/PORSLICE.DSN

Outputs in `data/work/por-group2-walls-opaque/`: `census_old.txt`, `census_opaque.txt`, `census_old.json`, `census_opaque.json`, and the face listings `faces_old_10_11.txt`, `faces_new_10_11.txt`, `faces_new_16.txt`.

| GEO | HDR[4..6] old → new | slot-6 edges old → new | slot-A (10) edges old → new |
|---|---|---|---|
| 005 | 5,12,13 → 5,10,13 | 277 → 0 | 1 → 0 |
| 006 | 5,12,13 → 5,10,13 | 231 → 0 | 4 → 0 |
| 007 | 5,12,13 → 5,10,13 | 170 → 0 | 0 → 0 |
| 008 | 5,12,16 → 5,13,16 | 241 → 0 | 0 → 0 |
| 009 | 5,12,16 → 5,13,16 | 182 → 0 | 0 → 0 |
| **010** | 5,12,16 → 5,13,16 | **334 → 0** | 0 → 0 |
| **011** | 5,12,13 → 5,10,13 | **63 → 0** | **7 → 0** |
| 012 | 5,12,13 → 5,10,13 | 319 → 0 | 0 → 0 |
| 013 | 5,12,13 → 5,10,13 | 269 → 0 | 0 → 0 |
| 014 | 5,12,13 → 5,10,13 | 150 → 0 | 0 → 0 |
| 015 | 5,12,13 → 5,10,13 | 223 → 0 | 0 → 0 |
| 016-033 | unchanged | unchanged | unchanged |

Total slot-6 edges in GEO005-015: **2,459 → 0**.

**Areas 10 and 11, the target rows:** no nibble-6 edge is left there, so none binds a transparent facet. The Wall2 edges that replaced them:

- **GEO010 (area 10):** slot 7 = 355 edges, id 13 (8X8DC set 4) facet 1 (30% opaque). Before: slot 6 (334) and slot 8 (21).
- **GEO011 (area 11):** Wall2 slot 8 = 22 (id 10 facet 2, 71% opaque), slot 9 = 15 (id 10 facet 3, 49% opaque); Wall3 slot 12 = 111 (id 13 facet 1). Before: slots 6 (63), 10 (7) and 12 (48).

New histograms (slot: edge count, from `census_opaque.txt`; before in brackets):

    area 5   3:64  8:40  9:22  12:289 13:2     [1:9 3:85 5:40 6:277 10:1 12:12 13:2]
    area 10  3:61  7:355 13:106              [3:61 6:334 8:21 13:106]
    area 11  1:7 3:319 8:22 9:15 12:111 13:8  [1:7 3:327 5:22 6:63 10:7 12:48 13:8]

GEO008-010 move their slot-6 edges to slot 7 (Wall2, id 13). GEO011-015 move theirs to slot 12, which is the **Wall3** group (nibble 12 = group 2 facet 1, id 13), because the area 3 and area 4 manifests bind PoR slots 4 and 5 there. Areas 16-33 are unchanged. Full histograms are in the census files.

**Unexpected items (none in the census itself):**

- The census numbers FRUA files, but the module picks manifests by PoR file (section 2a mapping note), so area 2's manifest changes GEO008-010.
- Fixed-mode `proposal.best` changed for four rows (section 1). Manifests did not change.
- `OPENUA_FRUA_DOS` must be the install root, not `DISK2` (section 1).

---

## 5. Opacity of the facets now bound (OBSERVED; opaque = pixel != 255)

| id (8X8D set) | facet | size | opaque | used in the new design |
|---|---|---|---|---|
| 13 (DC set 4) | 1 | 56x56 | **30%** | GEO008-015 (Wall2 replacement for slot 6; Wall3 in GEO011-012) |
| 10 (DC set 1) | 2 | 48x46 | 71% | GEO011 slot 8 |
| 10 (DC set 1) | 3 | 32x36 | 49% | GEO011 slots 9 and 13 |
| 12 (DC set 3) | 0 | 8x1 | **0%** | nowhere in PORSLICE now |
| 12 (DC set 3) | 4 | 56x24 | 43% | nowhere in PORSLICE now |

The test is "at least one opaque pixel". The chosen facet 13/1 is 30% opaque: it draws, but with thin coverage. A stronger test was not added (the note's section 7 says there is no DOS observation to fit one to).

---

## 6. Live verification list (new bindings)

Readout = (row, col) as the DOS status box shows it. Facing N = 0, E = 2, S = 4, W = 6. Bytes come from the old and new designs (the census face listings). The new art set and facet is the id from the area's `art_sets` plus the facet index. The id-to-set names are 8X8DB for ids 1-9 and 8X8DC for ids 10-16 (id minus 9 is the set).

| row | area / file | readout | facing | face | old byte (slot → art) | new byte (slot) | new art: set, facet | opaque | test |
|---|---|---|---|---|---|---|---|---|---|
| L1 | 11 / GEO011 | 1,4 | N | front | 0x1A (A → id 12 f4) | 0x19 (9) | id 10 (DC set 1), facet 3 | 49% | if it draws: the set-12-f4 facet was the cause (H2) |
| L2 | 11 / GEO011 | 1,4 | S | front | 0x16 (6 → id 12 f0) | 0x1C (12) | id 13 (DC set 4), facet 1 | 30% | H1: should draw now |
| L3 | 11 / GEO011 | 2,4 | S | front | 0xE6 (6) | 0xEC (12) | id 13 (DC set 4), facet 1 | 30% | H1 |
| L4 | 11 / GEO011 | 0,4 | S | front | 0xE6 (6) | 0xEC (12) | id 13 (DC set 4), facet 1 | 30% | H1 |
| L5 | 11 / GEO011 | 2,2 | W | front | 0xE6 (6) | 0xEC (12) | id 13 (DC set 4), facet 1 | 30% | H1 |
| L6 | 11 / GEO011 | 4,1 | W | front | 0x1A (A) | 0x19 (9) | id 10 (DC set 1), facet 3 | 49% | H2, as L1 |
| L7 | 11 / GEO011 | 7,4 | E | front | 0x1A (A) | 0x19 (9) | id 10 (DC set 1), facet 3 | 49% | H2, as L1 |
| L8 | 11 / GEO011 | 8,5 | N | front | 0xE6 (6) | 0xEC (12) | id 13 (DC set 4), facet 1 | 30% | H1 |
| L9 | 10 / GEO010 | 15,4 (start) | N | front | 0xE6 (6) | 0xE7 (7) | id 13 (DC set 4), facet 1 | 30% | H1 |
| L10 | 10 / GEO010 | 14,4 | W | front | 0xE6 (6) | 0xE7 (7) | id 13 (DC set 4), facet 1 | 30% | H1 |
| L11 | 10 / GEO010 | 14,4 | N | front | 0xE6 (6) | 0xE7 (7) | id 13 (DC set 4), facet 1 | 30% | H1 |
| L12 | 10 / GEO010 | 7,4 | W | front | 0xE6 (6) | 0xE7 (7) | id 13 (DC set 4), facet 1 | 30% | H1 |
| C1 | 10 / GEO010 | 15,4 | E | front | 0x13 (3 → id 5 f2) | 0x13 (3) | id 5 (DB set 5), facet 2 | 67% | control: drawn in DOS before (orientation fit #15); unchanged |
| C2 | 10 / GEO010 | 8,5 | N | front | 0x18 (8 → id 12 f2) | 0x17 (7) | id 13 (DC set 4), facet 1 | 30% | the old within-set control (id 12 f2) is gone; this row now tests id 13 f1 |
| C3 | 16 / GEO016 | 7,4 | S | front | 0xE7 (7) | 0xE7 (7) | id 8 (DB set 8), facet 1 | 100% | control: unchanged, opaque Wall2 of an opaque set; reachability unknown |

**Readings**

- **H1 (transparent facet 0 blanks slot 6):** rows L2-L5, L8 and L9-L12 should now draw. Before the change they did not draw in DOS. Of these rows, L3 is an observed O in the orientation fit (#9), and L4 is an observed O as a side face (#10) (`docs/por-dos-orientation-fit.md`); the rest are predictions.
- **H2 (slot-A, set-12-f4 fault):** L1, L6 and L7 moved off set 12 facet 4 onto id 10 facet 3. If they draw, the set-12-f4 facet (or its content) was the cause. If they stay blank while the H1 rows draw, the cause is something else (bearing or orientation) and H2 stays open.
- **H3 (whole set-3 fault):** set 3 (id 12) is no longer bound anywhere in PORSLICE. H3 cannot be tested in this design. The old control C2 (set 12 facet 2) is gone too.
- **Mixed outcome:** H1 rows drawn and L1/L6/L7 blank is the H1-only result. The next step is the orientation of those rows, not the set.

Record for each row: the readout before and after the press, the 3D view screenshot, and whether the face is textured.

---

## 7. Open: the slot-A question

Set 12 facet 4 (56x24, 43% opaque) is still **unexplained**. Its 7 faces in GEO011 (old PoR slot 13) were undrawn in the orientation fit (`docs/por-dos-orientation-fit.md`). This change does not explain it. It removes set 12 from PORSLICE, so this design no longer exercises the question. It stays open for SSI's own levels: `HEIRS.DSN\GEO034.DAT` uses set 12 facet 4 on 40 faces (OBSERVED, `docs/por-group2-walls.md` section 6). Whether those draw in DOS is untested. Rows L1, L6 and L7 test it indirectly. A direct test needs a DOS run on GEO034.

---

## 8. Limits

- The DOS draw rule is not read from code. "A transparent piece draws nothing" and "the opaque facets draw" remain HYPOTHESIS until a live run.
- Opacity is a single-pixel test. Facet 13/1 is 30% opaque and may draw only sparsely.
- The chooser score is structure-only and unvalidated (`docs/por-wallset-match.md`, U5). Its choice moved for areas 1-4 only.
- No threshold exists in the tool. The "below threshold" check is a report of the lowest scores, not a pass or fail.
- `tier_c: DOS-observed pending`. `playable: false`. Nothing was run in DOSBox-X or Hatari. `por_frua_dos` not called.
- Not changed: `docs/por-conversion-plan.md`, `docs/por-notes-index.md`, `docs/por-tools-overview.md`, `docs/por-wallset-match.md`, `docs/por-group2-walls.md` (its section 7 still reads "not made"; this note supersedes it), and the `run-corrected-sets` and `frua-dos` outputs.

## 9. Files

- Code: `tools/por_wallset_match.py` (candidate test, about line 271).
- Tests: `tests/test_por_wallset_match.py` (5 new; 37 pass with the install env). Run together with `tests/test_por_group2_wall_census.py`, `tests/test_por_slice_build.py`, `tests/test_por_game_module_walls.py` and `tests/test_por_tools_overview.py`: 127 passed.
- Chooser output (new): `data/work/por-wallset-opaque/`. Fixed-mode check: `data/work/por-wallset-opaque-fixedmode/`.
- Slice (new): `data/work/por-slice/run-opaque-facets/` (the design is `final/PORSLICE.DSN`; console log `run-opaque-facets-console.txt`).
- Census and face listings: `data/work/por-group2-walls-opaque/`.
