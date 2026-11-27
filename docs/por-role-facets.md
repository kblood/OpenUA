# PORSLICE role-based wall facets: solid walls get facet 0, doors get facet 4

**Status: OFFLINE. `playable: false`. `tier_c: not-run`. `runtime view: not-run`.** The rebuilt design passes every structural gate. Nothing was run in DOSBox-X or Hatari; the DOS FRUA check is a separate step. The role rule and the door-flag-1 passability are **HYPOTHESIS** until observed.
Written 2026-11-27 by a Haiku implementation agent. Follows [por-wallset-opaque-facets.md](por-wallset-opaque-facets.md) (the opaque-facet run, `run-opaque-facets`, which is left untouched). Nothing committed.

Labels: **OBSERVED** = read from a file or produced by a command run here; **PORT** = the port's own code; **HYPOTHESIS** = an inference with a stated test.

---

## 1. Why

The user looked at the DOSBox-X window of the opaque-facets design. A street shows a red brick corridor with dark doorway openings in every side wall: "all walls are doorways but they do not work as doors".

Static diagnosis (HYPOTHESIS, not yet tested in DOS):

- **(a) Wrong facet for solid walls.** The opaque-facets chooser ranks every (set, facet) of the triple together. For many PoR wall rows the best match is facet 1 (arch) or facet 2 (niche), so plain solid walls are drawn as openings. Example, area 1 (before this change): slots 4 and 5 -> nibble 12 (group 2 facet 1 = arch); slots 1-3 -> nibble 3 (group 0 facet 2 = niche).
- **(b) Door flag 1 written as a secret door.** `map_edge` writes PoR door flag 1 as passability 1 (`0x10 | slot`), which the engine reports as "A SECRET DOOR!" and blocks. That mapping is an assumption (`docs/por-frua-target-mapping.md` Q11). The user reports that the doors do not work. Upstream OpenUA writes passability 0 (open, textured) for these flags.

## 2. What changed (PORT)

The change is opt-in. Without the new flags every tool's output is byte-identical to before (checked, section 6).

**Role-based binding** (`tools/por_wallset_match.py --role-facets`):

- A solid edge (PoR door flag 0) takes **facet 0** (plain wall) of the group whose facet 0 scores best for that slot, among the area's three sets.
- An edge with door flag >= 1 takes **facet 4** (door) of the group whose facet 4 scores best. Facets 3, then 1, are used only when no facet 4 of the triple is usable (`frua_candidates` already drops transparent facets). None fired in this run.
- The triple of sets is chosen exactly as before (`--choose-art-sets`), so the `art_sets` of the new manifests are the same as `run-opaque-facets`.
- The manifest gets a new key `door_bindings` (`{slot: nibble}`) next to `wall_bindings` (solid). Without `--role-facets` there is no `door_bindings` key.

`role_choice`, `triple_best_facet` and `DOOR_FALLBACK_FACETS` live in `tools/por_wallset_match.py`.

**Consumers** (all accept the new key, and all keep the old rule when it is absent):

| file | change |
|---|---|
| `tools/por_to_frua.py` | `MANIFEST_KEYS` gains `door_bindings` (validated like `wall_bindings`; absent = `{}`). `_nibble_for_edge` is the single rule: door flag >= 1 with a `door_bindings` entry -> that nibble; otherwise `wall_bindings.get(slot, slot)`. `build_area(door_map=, door1_passability=)`, `generate(door1_passability=)`, CLI `--door1-passability N` (0..15, default off = 1). The used-manifest JSON gains `door_bindings` / `door1_passability` only when present. |
| `tools/por_map.py` | `map_edge(..., door1_passability=None)` and `build_openua_geo(..., door1_passability=None)`. Default None = 1, as before. Rule name stays `auto-door`. |
| `tools/por_game_module.py` | `WALL_KEYS` gains `door_bindings`; `door_maps` flow through `decode_module` and `_decode_and_observe`; the `walls-mapped` check uses the same `_nibble_for_edge` rule; the no-manifest reference run takes the same door-1 option (so the check compares only the wall nibble); `--door1-passability`. |
| `tools/por_slice_build.py` | `--door1-passability` passed to the module stage and to the reference run; the final `final-walls-mapped` check uses the door rule and receives `door_map`. |

**Door-1 passability** (`--door1-passability N`): door flag 1 is written as `(N << 4) | nibble`. Default None = 1 (unchanged). Used with **0** in this run, which writes `0x00 | nibble`. The option touches only door-flag-1 edges. Door flags 2 and 3 keep passability 15, and solid walls (flag 0) are unchanged.

**Byte rule per edge, as written by the new design** (HYPOTHESIS for the door rows):

| PoR edge | written byte |
|---|---|
| slot 0 | `0x00` |
| flag 0 (solid), slot S | `(14 << 4) \| wall_bindings[S]` (facet 0) |
| flag 1, slot S | `(0 << 4) \| door_bindings[S]` (facet 4), this run |
| flag 2, slot S | `(15 << 4) \| door_bindings[S]` (facet 4); passability unchanged |
| flag 3, slot S | `(15 << 4) \| door_bindings[S]` (facet 4); passability unchanged |

Nibble = `5 * group + facet + 1`. Group = index of the set in the area's `art_sets`.

**Tests:** `tests/test_por_role_facets.py` (new, 20 tests, synthetic only). It covers: solid -> facet 0 and door -> facet 4 of their own best groups; the facet 3 / facet 1 fallback; the solid fallback; manifest acceptance and refusal; the old manifest document when `door_bindings` is absent; `map_edge` with and without the option; flags 2 and 3 and solid walls unchanged under `door1_passability=0`; `_nibble_for_edge`; the CLI refusal for 16; and a regression test that the slice's final `walls-mapped` check fails for a row without `door_map` (the bug found during the rebuild, section 5).

## 3. How to run

Environment (read only on the installs):

    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance"

Chooser, new folder (the census input is `data/work/por-loadpieces-census/retail/por_loadpieces.json`):

    python tools/por_wallset_match.py --install "G:/Games/Pool of Radiance" \
        --frua "G:/Games/Unlimited Adventures/DISK2" \
        --loadpieces data/work/por-loadpieces-census/retail/por_loadpieces.json \
        --choose-art-sets --role-facets --out data/work/por-wallset-roles

Slice, new folder (`--frua-install` is the install root, not `DISK2`):

    python tools/por_slice_build.py --install "G:/Games/Pool of Radiance" \
        --frua-install "G:/Games/Unlimited Adventures" \
        --wall-manifests data/work/por-wallset-roles/manifests \
        --out data/work/por-slice/run-role-facets --door1-passability 0 \
        > data/work/por-slice/run-role-facets-console.txt 2>&1

Tests (one run):

    python -m pytest tests/test_por_role_facets.py tests/test_por_wallset_match.py \
        tests/test_por_to_frua.py tests/test_por_map.py tests/test_por_map_flag2_candidate.py \
        tests/test_por_game_module_walls.py tests/test_por_game_module.py \
        tests/test_por_slice_build.py -q -p no:cacheprovider

## 4. Outputs (OBSERVED)

**Chooser:** `data/work/por-wallset-roles/` (`por-wallset-match.json`, `.md`, `manifests/area-{1,2,3,4,6,8}.json`). 85 wall rows have a role choice; **0 fallbacks** fired.

| manifest | sha256 |
|---|---|
| `area-1.json` | `f1a907c34585a2fedc441a0247df38defbf8bc62dab61d993461121f19bf9572` |
| `area-2.json` | `36dc3a4bd17bd34f0a12bd820d36a872a031b51b135adb0561a5ea2e7214adc4` |
| `area-3.json` | `f1a907c34585a2fedc441a0247df38defbf8bc62dab61d993461121f19bf9572` |
| `area-4.json` | `59be1778cce4e33b383d88ad3447d41e05f52afd8a1bb7618328985763cc9729` |
| `area-6.json` | `edd90c3e19e88990252238e8d8937ecbbf2ba00d616938041ae795d6960e3bd7` |
| `area-8.json` | `49a2af3b6e3fdef8cc233d735f9a9869f9da75d730037c800771d819ad30b8be` |

(Areas 1 and 3 have identical manifests, as the opaque run's did.)

**Slice:** `data/work/por-slice/run-role-facets/`. Console log `run-role-facets-console.txt`. Verdict: **pass** (playable false; tier_c not-run; runtime view not-run). All stage checks pass: module 29 areas, encounters, transitions, New Phlan, gates geometry / wall art / text / encounter / transition / GAME001 start.

**Design:** `data/work/por-slice/run-role-facets/final/PORSLICE.DSN/` is a **folder** of 30 files (GAME001.DAT and GEO005-GEO033.DAT). Per-file sha256 list: `data/work/por-slice/run-role-facets.dsn-files.sha256.txt` (sha256 of that list: `fd6ed6f531b0af84102f644fdcab5d127e5390f93931ecf80acb243507f4c48e`). Key files:

| file | run-role-facets (new) sha256 | run-opaque-facets (old, untouched) sha256 |
|---|---|---|
| GAME001.DAT | `2e1e973bfaa1c18bffe2d08171254a98c56235b84962cf3b3cd5290bcdfd5cf1` | same (identical) |
| GEO005.DAT | `65414f3efacd5086aaacc1677e8d32811b3fe1cafd95f18fc9b552be41543130` | `b0af915a95a36986477bc68cb9c92a66811c8bfe526a02eac6440f0979e01e1d` |
| GEO010.DAT | `67cb22b99e7d6b2bb5bdd059859cb70cc40c8da864f4372174097728e03eb325` | `7f510408cc4b4e5b2033feb326428e0e4d26df7c8de1248b995404184625e162` |
| GEO011.DAT | `30b37bd965f62af48de8ad42d67cc2ad7d47297e52854767689c6254db4e5ed5` | `049f0e81d91c81e4cb0da2d21c56cede9ddec2e6ca0b6911d396e33414839883` |

**Byte comparison, new vs old GEO files (OBSERVED, scratch script over the 30 files):**

- **High nibble (wall passability):** 2,876 sides changed, **all** `1 -> 0`. These are door-flag-1 edges in every area with a block, because `--door1-passability` is module-wide. No solid or flag 2/3 high nibble changed.
- **Low nibble (texture):** changed in GEO005-015 (PoR GEO 1-4, which have manifests), in GEO021-023 and GEO028-033 (PoR GEO 6 and 8, whose manifests changed; the door-flag-2/3 edges now take the door facet too), and not in GEO016-020 or GEO024-027 (PoR GEO 5 and 7, which have no manifest).
- The `module` stage check `walls-mapped` and the final `final-walls-mapped` check both pass.

**Bound facets (OBSERVED, opacity by the opaque-pixel test):**

| set, facet | size | opaque | bindings (slots) |
|---|---|---|---|
| 5, facet 0 | 56x56 | 100% | 7 |
| 7, facet 0 | 56x56 | 100% | 15 |
| 10, facet 0 | 56x56 | 100% | 42 |
| 13, facet 0 | 56x56 | 98% | 6 |
| 16, facet 0 | 56x56 | 100% | 15 |
| 5, facet 4 | 40x42 | 74% | 41 |
| 10, facet 4 | 56x49 | 47% | 19 |
| 13, facet 4 | 56x40 | **34%** | 24 |
| 16, facet 4 | 40x33 | 65% | 1 |

(Slot counts over all areas, both bindings.)

## 5. Slot -> nibble tables, old vs new (OBSERVED, from the manifests)

Format: nibble (set/facet). Old = `run-opaque-facets` (`data/work/por-wallset-opaque/manifests`), one nibble per slot for every edge. New = `wall_bindings` (solid, facet 0) and `door_bindings` (door flag >= 1, facet 4). The triple is the same in old and new for every area.

**PoR area 1 (GEO1), art_sets [5, 10, 13]**

| slot | old | new solid | new door |
|---|---|---|---|
| 1-3 | 3 (5/f2) | 6 (10/f0) | 10 (10/f4) |
| 4 | 12 (13/f1) | 11 (13/f0) | 15 (13/f4) |
| 5 | 12 (13/f1) | 6 (10/f0) | 15 (13/f4) |
| 6, 7 | 3 (5/f2) | 6 (10/f0) | 5 (5/f4) |
| 8 | 3 (5/f2) | 6 (10/f0) | 10 (10/f4) |
| 9 | 8 (10/f2) | 6 (10/f0) | 5 (5/f4) |
| 10 | 9 (10/f3) | 6 (10/f0) | 10 (10/f4) |
| 11, 12 | 1 (5/f0) | 1 (5/f0) | 5 (5/f4) |
| 13 | 9 (10/f3) | 1 (5/f0) | 10 (10/f4) |
| 14 | 12 (13/f1) | 6 (10/f0) | 15 (13/f4) |
| 15 | 13 (13/f2) | 11 (13/f0) | 5 (5/f4) |

**PoR area 2 (GEO2), art_sets [5, 13, 16]**

| slot | old | new solid | new door |
|---|---|---|---|
| 1, 2 | 3 (5/f2) | 11 (16/f0) | 10 (13/f4) |
| 3 | 3 (5/f2) | 11 (16/f0) | 5 (5/f4) |
| 4, 5 | 7 (13/f1) | 11 (16/f0) | 10 (13/f4) |
| 6-9 | 13 (16/f2) | 11 (16/f0) | 5 (5/f4) |
| 10 | 3 (5/f2) | 11 (16/f0) | 5 (5/f4) |
| 11-13 | 3 (5/f2) | 11 (16/f0) | 10 (13/f4) |
| 14 | 7 (13/f1) | 6 (13/f0) | 10 (13/f4) |
| 15 | 7 (13/f1) | 11 (16/f0) | 10 (13/f4) |

**PoR area 3 (GEO3), art_sets [5, 10, 13]**: identical to area 1 (old and new; the manifests are byte-identical, sha256 above).

**PoR area 4 (GEO4), art_sets [5, 10, 13]**

| slot | old | new solid | new door |
|---|---|---|---|
| 1-3 | 3 (5/f2) | 6 (10/f0) | 10 (10/f4) |
| 4 | 12 (13/f1) | 11 (13/f0) | 15 (13/f4) |
| 5 | 12 (13/f1) | 6 (10/f0) | 15 (13/f4) |
| 6, 7 | 3 (5/f2) | 6 (10/f0) | 5 (5/f4) |
| 8 | 3 (5/f2) | 6 (10/f0) | 10 (10/f4) |
| 9 | 8 (10/f2) | 6 (10/f0) | 5 (5/f4) |
| 10 | 9 (10/f3) | 6 (10/f0) | 10 (10/f4) |
| 11 | 12 (13/f1) | 6 (10/f0) | 15 (13/f4) |
| 12, 13 | 3 (5/f2) | 6 (10/f0) | 10 (10/f4) |
| 14, 15 | 12 (13/f1) | 6 (10/f0) | 15 (13/f4) |

Differences from area 1 (same triple): slot 11 solid 1 -> 6 and door 5 -> 15; slots 12 and 13 solid 1 -> 6; slot 15 solid 11 -> 6.

**PoR area 6 (GEO6), art_sets [5, 7, 13]**

| slot | old | new solid | new door |
|---|---|---|---|
| 1, 2 | 3 (5/f2) | 6 (7/f0) | 15 (13/f4) |
| 3 | 3 (5/f2) | 6 (7/f0) | 5 (5/f4) |
| 4, 5 | 12 (13/f1) | 6 (7/f0) | 15 (13/f4) |
| 6-15 | 6 (7/f0) | 6 (7/f0) | 5 (5/f4) |

**PoR area 8 (GEO8), art_sets [5, 10, 16]**

| slot | old | new solid | new door |
|---|---|---|---|
| 1, 2, 4-7 | 6 (10/f0) | 6 (10/f0) | 5 (5/f4) |
| 3 | 3 (5/f2) | 6 (10/f0) | 5 (5/f4) |
| 8 | 1 (5/f0) | 1 (5/f0) | 5 (5/f4) |
| 9 | 13 (16/f2) | 6 (10/f0) | 5 (5/f4) |
| 10 | 11 (16/f0) | 11 (16/f0) | 15 (16/f4) |

Area 5 and area 7 have no wall rows and no manifest (identity mapping, as before).

**Observation on the solid choice (OBSERVED, a consequence of the score):** each area's solid walls collapse onto one or two facet-0 groups (for example 10/f0 for most of area 1, 16/f0 for most of area 2, 7/f0 for all of area 6). Facet 0 is nearly uniform (98-100% opaque plain brick), so the structure score ranks the groups close together. Visual variety among solid walls is therefore probably lower than in the PoR original. Not verified.

## 6. Checks (OBSERVED)

- **Tests:** 400 passed, 0 skipped, in one run over the eight suites in section 3 (the new role file 20; the three converter files 168; the module, slice and flag-2 suites 212). The real-install tests ran (`OPENUA_FRUA_DOS` and `OPENUA_POR_INSTALL` set).
- **Default output unchanged:** the chooser without `--role-facets` reproduced `data/work/por-wallset-opaque/manifests` byte for byte (six `cmp` equal). The slice with the old manifests and no door option reproduced `run-opaque-facets`: GAME001, GEO005, GEO010, GEO011, GEO021 and GEO033 sha256 equal. (Both scratch folders were removed.)
- **Slice gates:** all pass (section 4). One earlier attempt failed `final-walls-mapped` with 1,897 sides off, all on area 5. Cause: the slice rebuilt `walls_rows` without `door_map`, so door edges were checked against the solid mapping. Fixed, the failed folder deleted, and the design rebuilt; regression test added.

## 7. Not verified (read this before using the design)

- **No DOS observation.** Nothing was run in DOSBox-X or Hatari. The DOS FRUA check is the next step. Predicted result if H1 holds: plain walls draw as brick, not as arches or niches, and doors show door or portcullis art.
- **Door flag 1 passability 0 is an assumption** (`por_map` MAP_RULES `auto-door`, Q11). It is the upstream-OpenUA convention, not a PoR observation. If PoR door-1 edges need a prompt or a secret-door action, this run will hide that.
- **Facet 4 is named "door" by the FRUA facet table** (`por_wallset_match` FACET_ITEMS: plain, arch, niche, portcullis, door). The name is not checked against the picture of each bound piece. Set 13 facet 4 is 34% opaque and may draw sparsely.
- **The door facet is applied to flags 2 and 3 too.** Their passability is unchanged (15), so they stay blocked in the engine's terms, but their look changes. Untested.
- **Structure score only.** The group choice ranks by structure, not colour (`docs/por-wallset-match.md`, U5). No threshold exists.
- **One manifest per PoR GEO** applies to every block of that GEO (module hypothesis, `por_game_module` WALL_HYPOTHESIS). Areas 6 and 8 changed their solid choice, so their FRUA files 21-23 and 28-33 changed too.
- **Solid choice is near-uniform** per area (section 5). Not checked against any screenshot.

## 8. Files

- Code (modified, uncommitted): `tools/por_wallset_match.py`, `tools/por_to_frua.py`, `tools/por_map.py`, `tools/por_game_module.py`, `tools/por_slice_build.py`.
- Tests (new, uncommitted): `tests/test_por_role_facets.py`.
- Doc (new, uncommitted): this file. `docs/por-tools-overview.md` and the notes indexes are not edited here.
- Chooser output (new): `data/work/por-wallset-roles/`.
- Slice (new): `data/work/por-slice/run-role-facets/` (design `final/PORSLICE.DSN/`; console `run-role-facets-console.txt`; file hashes `run-role-facets.dsn-files.sha256.txt`).
- Unchanged: `data/work/por-slice/run-opaque-facets/`, `data/work/por-wallset-opaque/`, and every committed doc named in the task.


---

## 9. Round 2: curated roles (2026-11-27, Haiku implementation agent)

**Status: OFFLINE, still `playable: false`.** Round 2 changes which FRUA sets the role rule may pick. It does not change the rule's HYPOTHESIS status. Nothing was seen in DOS beyond the two sets recorded in section 5 (T14.5). Nothing committed.

Labels: **VISUAL** = read from the sheets (a reading, not a measurement); **PIXEL** = computed from the library bytes; **DOS** = seen in the DOSBox-X window (T14.5 or the user's note); **HYPOTHESIS** = an inference with a stated test.

### 9.1 Why round 2

Round 1 bound solid walls to whichever set scored best on structure. In the DOS window that meant set 13 facet 0 (coral, DOS) on most walls, and the door facet 4 of set 13 drew coral, not a door (DOS, T14-14). Round 2 limits the candidates to sets whose look was checked.

### 9.2 What was curated (VISUAL + PIXEL)

The table is `tools/por_wallset_roles.py` (stdlib; its docstring carries the evidence label). Sheets: `data/work/por-wallset-match/frua/set-NN.png` and `facet-pieces.png`, plus 3x renders of facets 0, 3 and 4 in `data/work/por-wallset-roles-curation/roles-a.png` (sets 1-8) and `roles-b.png` (sets 9-16). Opacity is PIXEL: the share of a facet's pixels that are not index 255, over the real libraries. The values are in `data/work/por-wallset-roles-curation/opacity.json`, and `tests/test_por_wallset_roles.py` recomputes them when `OPENUA_FRUA_DOS` is set.

Rules used:

- **Solid** (door flag 0): facet 0 of a set whose theme is in `--solid-themes` (default `grey-brick, red-brick, stone`) and whose facet 0 is >= 90% opaque. Result: sets **1, 2, 4, 5, 16**.
- **Door** (door flag >= 1): facet 4 of a set with door = yes. Result: sets **1, 5, 16**. Fallbacks, recorded in the JSON report: facet 3 of a gate = yes set (sets **5, 7**), then facet 1 of any set (arch, not curated).
- **Gate** (facet 3 portcullis or gate): used only as the door fallback.
- `unclear` is never read as yes: set 4 and set 7 facet 4, and set 2 facet 3.

| set | facet 0 theme | facet 0 opaque % | door (facet 4) | facet 4 opaque % | gate (facet 3) | what the sheet shows |
|---|---|---|---|---|---|---|
| 1 | stone | 100.0 | yes | 83.2 | no | grey cobble wall; f4 arched wooden door with studs; f3 plank door with ring |
| 2 | stone | 100.0 | no | 54.1 | unclear | grey cobble; f4 wall torch in a stone roundel; f3 stone block with barred window |
| 3 | other | 100.0 | no | 16.0 | no | sandstone-tan block; f3 tan arch; f4 vines and cracks |
| 4 | grey-brick | 100.0 | unclear | 63.5 | no | grey brick; f3 rubble and a broken hole; f4 grey stone block with a barred window, no door leaf |
| 5 | grey-brick | 100.0 | yes | 73.6 | yes | grey brick; f3 studded iron gate with bars; f4 arched wooden door with studs (DOS-observed) |
| 6 | cave | 96.3 | no | 77.3 | no | brown rock cave; f3 rock ledge; f4 rock with a torch |
| 7 | wood | 100.0 | unclear | 58.0 | yes | grey weathered planks; f3 iron portcullis; f4 grey stone block with a barred window |
| 8 | wood | 100.0 | no | 34.5 | no | brown planks; f3 arched wooden door; f4 fireplace |
| 9 | none | 0.0 | no | 0.0 | no | facets 0 and 4 are 8x1 and fully transparent; f3 spears and skulls |
| 10 | unclear | 100.0 | no | 47.2 | no | sheet: pale marble slab, no brick lines. User's DOS note (2026-11-27) says red brick. Conflict left unresolved, so not a solid set; f3 torch; f4 fireplace |
| 11 | vine | 55.1 | no | 43.2 | no | jungle trees (f0 55% opaque, below the solid gate); f3 bushes; f4 palm fronds |
| 12 | none | 0.0 | no | 43.2 | no | facet 0 is 8x1 and fully transparent; f3 bushes; f4 palm fronds |
| 13 | coral | 98.0 | no | 34.3 | no | teal coral; f4 teal crystals (DOS-observed: coral, not a door) |
| 14 | coral | 97.7 | no | 34.3 | no | teal coral; f4 teal crystals |
| 15 | other | 98.1 | no | 57.1 | no | orange-red rock, not brown cave; f3 and f4 demon faces |
| 16 | red-brick | 100.0 | yes | 65.0 | no | red brick; f3 arched red door (a door, not a gate); f4 red wooden door with a barred grate |

**Conflict, unresolved (set 10).** The sheet shows a pale marble slab with no brick lines. The user's DOS note from round 1 ("red brick set 10 look right") says red brick. The two disagree, so set 10's theme is `unclear` and set 10 is not a solid set. The user should decide. The fix is one line in the table (`"theme": "red-brick"`), after which the chooser must be re-run. The round-2 manifests are the same with or without it, because set 10 never won a solid slot under the restriction.

A possible cause, not checked: the sheets colour each set with its own palette item (item 0), and the shared level CLUT is unresolved (`docs/por-frua-target-mapping.md` section 3). If the game draws set 10 in another palette, the sheet colours of other sets could also differ from DOS. Only sets 5 and 13 have a DOS check.

### 9.3 The chooser (`tools/por_wallset_match.py --role-facets`, round 2)

- `--choose-art-sets --role-facets` now searches only **eligible** triples from `DESIGN_ART_IDS`: a triple must hold a curated solid set and a curated door set. Each area maximises the sum, over its wall rows, of the best solid score (facet 0, curated solid sets) and the best door score (facet 4, curated door sets). 199 of the 364 triples are eligible.
- **No search extension was needed.** Sets 1, 2, 4, 5, 16 (solid) and 1, 5, 16 (door) are all in `DESIGN_ART_IDS`.
- A fixed triple (no `--choose-art-sets`) is refused, with a named reason, if it holds no curated solid or door set. 5/8/1 is eligible, since set 5 is both.
- **Fallbacks: 0.** No binding in any area used a fallback. Fallbacks are written to the JSON report (`role_fallbacks`, per area, and `fallbacks_total`), not to the manifest keys.
- Round-1 behaviour (`role_choice(table, triple)` with no curation) is unchanged. The default (no `--role-facets`) is byte-identical: the `--choose-art-sets` run reproduced the six `data/work/por-wallset-opaque/manifests` files (cmp equal).
- New flag `--solid-themes`, valid only with `--role-facets`. Unknown theme names and `unclear` are refused.

Chooser output: `data/work/por-wallset-roles2/` (`por-wallset-match.json`, `.md`, `manifests/`).

| manifest | sha256 |
|---|---|
| `area-1.json` | `b80a27b94ee9a8f4e38e0fa08a78d6a02a5b828181f8c28c8eac89db13c40a70` |
| `area-2.json` | `0b1b1ed4de4c853fccc2c8405dcab4e9d55440e7378263fbe01b6453122418ea` |
| `area-3.json` | `b80a27b94ee9a8f4e38e0fa08a78d6a02a5b828181f8c28c8eac89db13c40a70` |
| `area-4.json` | `b3a1d4592bc8a0360727ef88a5920c51fe5001ebe96ac0456783d4cebf1344ab` |
| `area-6.json` | `7b35e2f888fcbca841802c90d03c354f64e950aee92ccdb4133a98eda68c6a72` |
| `area-8.json` | `b47343d0ff085f31018a1edea89d125b6da33b0cb414488dc72845b140b1a7ca` |

Areas 1 and 3 have identical manifests again, as in round 1 (same triple, same rows).

### 9.4 Slice (`tools/por_slice_build.py`, round 2)

Same options as round 1 (`--door1-passability 0`), new folder: `data/work/por-slice/run-role-facets2/` (console `run-role-facets2-console.txt`). Design: `data/work/por-slice/run-role-facets2/final/PORSLICE.DSN/` (a folder of 30 files). Verdict: **pass** (playable false; tier_c not-run; runtime view not-run). Every stage and gate passes.

Per-file sha256 list: `data/work/por-slice/run-role-facets2.dsn-files.sha256.txt`. Its own sha256 is `48fdb8de999f5c69e851bd64d0af4d1663f4789ade6c90c294622466be293071`. Against round 1, **20 of 30** files changed: GEO005-015 (PoR GEO 1-4), GEO021-023 and GEO028-033 (PoR GEO 6 and 8). GAME001, GEO016-020 and GEO024-027 are unchanged.

### 9.5 Per-area slot to nibble tables (OBSERVED, from the round-2 manifests)

Nibble n = group (n-1)//5, facet (n-1)%5, with the group taken from `art_sets`. Every area uses `art_sets` [1, 5, 16]. Area 5 and area 7 have no wall rows (identity, as before).

**PoR area 1**, art_sets [1, 5, 16]

| slot | solid nibble (set/facet) | door nibble (set/facet) |
|---|---|---|
| 1 | 11 (16/f0) | 15 (16/f4) |
| 2 | 11 (16/f0) | 15 (16/f4) |
| 3 | 11 (16/f0) | 15 (16/f4) |
| 4 | 1 (1/f0) | 15 (16/f4) |
| 5 | 11 (16/f0) | 15 (16/f4) |
| 6 | 11 (16/f0) | 10 (5/f4) |
| 7 | 11 (16/f0) | 10 (5/f4) |
| 8 | 11 (16/f0) | 15 (16/f4) |
| 9 | 11 (16/f0) | 5 (1/f4) |
| 10 | 11 (16/f0) | 10 (5/f4) |
| 11 | 6 (5/f0) | 5 (1/f4) |
| 12 | 6 (5/f0) | 5 (1/f4) |
| 13 | 11 (16/f0) | 15 (16/f4) |
| 14 | 11 (16/f0) | 15 (16/f4) |
| 15 | 1 (1/f0) | 5 (1/f4) |

**PoR area 2**, art_sets [1, 5, 16]

| slot | solid nibble (set/facet) | door nibble (set/facet) |
|---|---|---|
| 1 | 11 (16/f0) | 15 (16/f4) |
| 2 | 11 (16/f0) | 15 (16/f4) |
| 3 | 11 (16/f0) | 10 (5/f4) |
| 4 | 11 (16/f0) | 15 (16/f4) |
| 5 | 11 (16/f0) | 15 (16/f4) |
| 6 | 11 (16/f0) | 10 (5/f4) |
| 7 | 11 (16/f0) | 5 (1/f4) |
| 8 | 11 (16/f0) | 10 (5/f4) |
| 9 | 11 (16/f0) | 5 (1/f4) |
| 10 | 11 (16/f0) | 10 (5/f4) |
| 11 | 11 (16/f0) | 15 (16/f4) |
| 12 | 11 (16/f0) | 15 (16/f4) |
| 13 | 11 (16/f0) | 15 (16/f4) |
| 14 | 1 (1/f0) | 15 (16/f4) |
| 15 | 11 (16/f0) | 15 (16/f4) |

**PoR area 3**, art_sets [1, 5, 16]

| slot | solid nibble (set/facet) | door nibble (set/facet) |
|---|---|---|
| 1 | 11 (16/f0) | 15 (16/f4) |
| 2 | 11 (16/f0) | 15 (16/f4) |
| 3 | 11 (16/f0) | 15 (16/f4) |
| 4 | 1 (1/f0) | 15 (16/f4) |
| 5 | 11 (16/f0) | 15 (16/f4) |
| 6 | 11 (16/f0) | 10 (5/f4) |
| 7 | 11 (16/f0) | 10 (5/f4) |
| 8 | 11 (16/f0) | 15 (16/f4) |
| 9 | 11 (16/f0) | 5 (1/f4) |
| 10 | 11 (16/f0) | 10 (5/f4) |
| 11 | 6 (5/f0) | 5 (1/f4) |
| 12 | 6 (5/f0) | 5 (1/f4) |
| 13 | 11 (16/f0) | 15 (16/f4) |
| 14 | 11 (16/f0) | 15 (16/f4) |
| 15 | 1 (1/f0) | 5 (1/f4) |

**PoR area 4**, art_sets [1, 5, 16]

| slot | solid nibble (set/facet) | door nibble (set/facet) |
|---|---|---|
| 1 | 11 (16/f0) | 15 (16/f4) |
| 2 | 11 (16/f0) | 15 (16/f4) |
| 3 | 11 (16/f0) | 15 (16/f4) |
| 4 | 1 (1/f0) | 15 (16/f4) |
| 5 | 11 (16/f0) | 15 (16/f4) |
| 6 | 11 (16/f0) | 10 (5/f4) |
| 7 | 11 (16/f0) | 10 (5/f4) |
| 8 | 11 (16/f0) | 15 (16/f4) |
| 9 | 11 (16/f0) | 5 (1/f4) |
| 10 | 11 (16/f0) | 10 (5/f4) |
| 11 | 11 (16/f0) | 15 (16/f4) |
| 12 | 11 (16/f0) | 15 (16/f4) |
| 13 | 11 (16/f0) | 15 (16/f4) |
| 14 | 11 (16/f0) | 15 (16/f4) |
| 15 | 11 (16/f0) | 15 (16/f4) |

**PoR area 6**, art_sets [1, 5, 16]

| slot | solid nibble (set/facet) | door nibble (set/facet) |
|---|---|---|
| 1 | 11 (16/f0) | 15 (16/f4) |
| 2 | 11 (16/f0) | 15 (16/f4) |
| 3 | 11 (16/f0) | 10 (5/f4) |
| 4 | 11 (16/f0) | 15 (16/f4) |
| 5 | 11 (16/f0) | 15 (16/f4) |
| 6 | 1 (1/f0) | 5 (1/f4) |
| 7 | 1 (1/f0) | 5 (1/f4) |
| 8 | 1 (1/f0) | 5 (1/f4) |
| 9 | 1 (1/f0) | 5 (1/f4) |
| 10 | 1 (1/f0) | 5 (1/f4) |
| 11 | 1 (1/f0) | 5 (1/f4) |
| 12 | 1 (1/f0) | 5 (1/f4) |
| 13 | 1 (1/f0) | 5 (1/f4) |
| 14 | 1 (1/f0) | 5 (1/f4) |
| 15 | 1 (1/f0) | 5 (1/f4) |

**PoR area 8**, art_sets [1, 5, 16]

| slot | solid nibble (set/facet) | door nibble (set/facet) |
|---|---|---|
| 1 | 11 (16/f0) | 5 (1/f4) |
| 2 | 11 (16/f0) | 5 (1/f4) |
| 3 | 11 (16/f0) | 10 (5/f4) |
| 4 | 11 (16/f0) | 5 (1/f4) |
| 5 | 6 (5/f0) | 5 (1/f4) |
| 6 | 11 (16/f0) | 5 (1/f4) |
| 7 | 11 (16/f0) | 5 (1/f4) |
| 8 | 6 (5/f0) | 5 (1/f4) |
| 9 | 11 (16/f0) | 5 (1/f4) |
| 10 | 11 (16/f0) | 5 (1/f4) |

Reading the tables: solid walls are mostly **set 16 facet 0 (red brick)**, with set 5 facet 0 (grey brick) and set 1 facet 0 (stone) taking the rest. Doors are **set 5 facet 4** (DOS-observed wooden door), **set 16 facet 4** (red door, sheet only) and **set 1 facet 4** (arched wooden door, sheet only).

### 9.6 Checks (OBSERVED)

- Tests, one pytest at a time, with `OPENUA_FRUA_DOS` and `OPENUA_POR_INSTALL` set: `tests/test_por_wallset_roles.py` 20 passed (new: synthetic restriction, fallbacks, chooser, CLI refusals; real: pinned sets, the set-10 conflict, opacity against the pixels, the DOS anchors, and a real run that decodes every written nibble back to its set and facet); `tests/test_por_wallset_match.py` 37 passed; `tests/test_por_role_facets.py` 20 passed. Total 77.
- Default-run check: as above (six manifests byte-equal to the opaque run).
- Round-2 chooser re-run after the set-10 tag change: manifests byte-equal to the run before it.

### 9.7 Not verified

- **No DOS observation of round 2.** The predicted visible change: solid walls are red brick, and door edges show doors. Test in the DOS window (the next step), with the same door-flag-1 passability hypothesis as round 1.
- **The sheets' colours are a reading, not the game's.** Set 10 is the known conflict. Sets 1, 2, 4, 6, 7, 8, 11, 15 and 16 are unchecked in DOS, so their theme tags are VISUAL only.
- **Set 16 is now the main solid wall.** It is the best-scoring allowed set on structure. A dark red brick may be too strong on the streets; that is a judgement for the DOS window, not a number here.
- **Door = yes on a sheet is not a door in the game** until seen. Set 5 is the only DOS-confirmed door.
- Door-flag-1 passability 0 is still HYPOTHESIS (section 7).
