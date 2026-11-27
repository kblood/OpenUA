# PORSLICE group-2 walls: why faces with texture slots 6 and A are not drawn

**Status: DIAGNOSIS, OFFLINE. `playable: false`. No fix made; no emulator run; `por_frua_dos` not called.**
Written 2026-11-26 by a Haiku research agent. Follows [por-dos-orientation-fit.md](por-dos-orientation-fit.md)
section 5, which found the converter's placement and byte order fine and left the drawn-face problem open.

Labels used below:

- **OBSERVED**: read from a file in this repo, the install, or the work copy, by a command in this note.
- **HACKDOCS**: from `D:\Modding\GoldBoxEditor\hackdocs` (the FRUA format notes). A documented field, not a DOS run.
- **PORT**: from the port's own code or comment (`src/engine/boot.c`, `tools/*.py`). Not DOS evidence.
- **HYPOTHESIS**: an inference. Stated with its test.

---

## 1. Short answer

**Most likely cause (HYPOTHESIS, strong for the slot-6 faces, which are 397 of the 425 group-2 edges in areas 10
and 11).** The converter binds PoR wall rows to FRUA nibble 6, which is **facet 0 of wall set 12** (8X8DC set 3).
Facet 0 of set 12 is an **8x1 piece that is 100% transparent** (OBSERVED, section 3). A transparent piece has
nothing to draw, so every face bound to nibble 6 is blank. The mechanism that picks set 12 is a gap in the
converter's candidate test: `tools/por_wallset_match.py:271` calls a facet usable when `w > 0 and h > 0`, with
no opacity test. The structure score then scores that empty piece **0.924** for sparse PoR rows, the best within its triple (OBSERVED,
section 5). The port's own comment calls facet 0 the "plain wall" (`boot.c:12424`-`12428`, PORT).

**Two things this does not yet explain.** Slot A (nibble 10 = set 12 facet 4, 7 faces in area 11) is a 56x24
piece that is 43% opaque, so transparency does not explain it. Its cause is open (section 6, H2). And slot 8
(facet 2, 29% opaque, 21 faces in area 10) is the one within-set control, not yet observed in DOS.

**Scope (OBSERVED, from the census):** the same set-12 choice is in **11 PORSLICE GEO files, 5 through 15**,
with 2,459 nibble-6 edges in total. Areas 10 and 11 are the ones observed. The rest is a prediction (section 8).

---

## 2. The wall-set fields, and the values areas 10 and 11 carry

**Which header fields name the wall art.** HACKDOCS (`GEODATA.TXT`, offset table, offsets 28-30): "Wall Slots #1-3 (Set to 255 in
overland modules)" at file offsets 28, 29, 30. The file's FORM/AMOD/HDR framing adds 24 bytes before the HDR
(consistent with `tools/geo.py`: entry col/row at offsets 38/39 are `hdr[14]`/`hdr[15]`), so **Wall1, Wall2, Wall3
are `hdr[4]`, `hdr[5]`, `hdr[6]`**. The engine reads them as `ds[4+i]` (`src/engine/boot.c:13252`,
`load_wall_groups`, line 13252). OBSERVED: `tools/geo.py` header fields agree with that map.

**Values, OBSERVED** (`python -I tools/por_group2_wall_census.py data/work/frua-dos/game/PORSLICE.DSN`):

| area (= GEO no.) | HDR[4..6] Wall1, Wall2, Wall3 | Wall1 set | Wall2 set | Wall3 set |
|---|---|---|---|---|
| 10 (GEO010) | 5, **12**, 16 | 8X8DB set 5 | **8X8DC set 3** | 8X8DC set 7 |
| 11 (GEO011) | 5, **12**, 13 | 8X8DB set 5 | **8X8DC set 3** | 8X8DC set 4 |

**Module manifest record, OBSERVED** (`data/work/por-slice/run-corrected-sets/module/por-game-module.json`; the
`module/` path in the task is not in the repo, and this is the corrected-sets run's copy):

- area 10 record: `file PORGAME.DSN/GEO010.DAT`, `geo: 2` (the PoR area whose manifest it uses), `walls-art-sets: pass`.
- area 11 record: `file PORGAME.DSN/GEO011.DAT`, `geo: 3`, `walls-art-sets: pass`.
- The manifests they use: `data/work/por-wallset-match-sets/manifests/area-2.json`
  (sha256 `43248ea3...`, `art_sets [5, 12, 16]`) and `area-3.json` (sha256 `2f327037...`, `art_sets [5, 12, 13]`).

The T12.21 corrected design (`docs/por-slice-build.md`) built with `--wall-manifests data/work/por-wallset-match-sets/manifests`.

---

## 3. Which art the game resolves, and whether id 12 exists

**Files, OBSERVED.**

- `8X8DB.TLB` and `8X8DC.TLB` exist only in `DISK2\` of the install (`G:\Games\Unlimited Adventures\DISK2\`).
  They are not in `ART\` (which holds only `.LBM`/`.PCX`) and not in the design folders (`HEIRS.DSN`,
  `TUTORIAL.DSN`, and PORSLICE's work copy hold only `GAME001.DAT`, `GEO*.DAT`, `STRG*.DAT`, `SAVE\`).
- The DOS run mounts `C:` = `data/work/frua-dos/game` (`data/work/frua-dos/frua-dos.conf:65`). Its `DISK2\8X8DB.TLB`
  and `DISK2\8X8DC.TLB` match the install byte for byte (SHA-256 prefixes `4940db4e`, `d96bb16d`).
- So the resolution the DOS run performs is **design folder first (no 8X8D file there), then the root copy in
  `DISK2\`**. ADR-0011 (`docs/decisions.md:526`) describes this as design-first, root-fallback. HACKDOCS
  (`UAFILES.TXT`, lines 125-126) names the two files as the wall art. The path inside DOS is not read from code here.

**Id-to-set mapping, PORT** (`boot.c:13591` `wallset_for_id`): id 1-9 → `8X8DB` set id; id 10-16 → `8X8DC` set
id minus 9; id 0 and 255 → no wall set (255 is overland, `GEODATA` line 28). **OBSERVED** against the library:
`8X8DB` holds 9 sets (entries 1..9), `8X8DC` holds 7 (entries 1..7, ids 10..16). So **id 12 exists**: it is DC
set 3. The full facet census of all 16 sets is `data/work/por-group2-walls/set_facets.txt` (helper
`data/work/por-group2-walls/set_facets.py`).

**Id 12 as Wall2 in shipped designs, OBSERVED.** `HEIRS.DSN\GEO034.DAT` has HDR[4..6] = (11, **12**, 8) and
`GEO035.DAT` has (6, **12**, 11). So SSI's own levels use id 12 in the Wall2 position. Its nibbles are 7..10 in
GEO034 and 7..10 in GEO035; nibble 6 is never used there (`slot6=0` in both; GEO034 has 24/26/38/40 on nibbles
7/8/9/10). By contrast nibble 6 is common where the Wall2 set's facet 0 is opaque (for example HEIRS GEO005,
Wall2 = 8: 160 faces on nibble 6). See section 4.

**Blank or missing-art convention.** None in the engine for ids 1-16: id 0 and 255 give no set, and every id 1-16
is in an installed library. The nearest thing to "blank" is **the stub facets**: set 9 facets 0 and 4, and set 12
facet 0, are 8x1 and fully transparent (OBSERVED, `set_facets.txt`). The port's unloaded-group fallback
(`wall_slot_for_edge`, `boot.c:13614`, falls back to slot 0 when `g_cw_sid[slot]==0`) does not apply here, since the
group loads. The DOS fallback is not known.

---

## 4. Why Wall1 and Wall3 draw and Wall2 does not

**The binding code is the same for all three groups** (PORT, `boot.c:13252` `load_wall_groups` and `:13605`
`wall_slot_for_edge`: group = `(slot-1)/5`, facet = `(slot-1)%5`). The loader is the same too. Only the set differs.

**OBSERVED, the decisive pair.** Wall2 (set 12, DC) fails in area 10 while Wall3 (set 7, **also DC**, same library file)
draws in the same area (`D` faces, 106 edges in GEO010). In area 11, Wall3 is set 4 (DC) and draws (8 edges).
So **the DC library loads and draws**; the fault is in set 3's content, not in the library file or the loader.

**Set 3's content, OBSERVED** (`set_facets.txt`, facet items 8/18/27/36/45 = facets 0..4):

| set | facet 0 (item 8) | facet 1 | facet 2 | facet 3 | facet 4 |
|---|---|---|---|---|---|
| 12 (= id 12, Wall2) | **8x1, 0% opaque** | 56x56, 59% | 56x58, 29% | 56x23, 60% (yb -35) | 56x24, 43% (yb -34) |
| 7 (= id 16, Wall3, draws) | 56x56, 100% | 56x56, 100% | 40x40, 97% | 40x37, 90% | 40x37, 57% |
| 5 (= id 5, Wall1, draws) | 56x56, 100% | 56x56, 33% | 56x43, 66% | 40x39, 88% | 40x42, 73% |

Slots drawn in the DOS run, from the same panels: 1, 3 (Wall1 facets 0 and 2) and D (Wall3 facet 2). Slots 6 and A
(Wall2 facets 0 and 4) were not drawn. Set 12 facet 0 is the only empty facet 0 among the sets the drawn groups use (sets 5, 7, 4, 8, 16, 10 all have an opaque facet 0).

---

## 5. How the converter chose the ids, and why group 2 got set 12

**The chooser, PORT** (`tools/por_wallset_match.py`, `--choose-art-sets`, T12.17): it searches all 364 triples of
`DESIGN_ART_IDS` and keeps the triple that maximises the sum over wall rows of each row's best facet score. The
score is structure only (`image_features` / `similarity`, lines 377-443). A **candidate is "usable" when
`item["w"] > 0 and item["h"] > 0`** (`frua_candidates`, line 271). Nothing tests opacity.

**Why the stub wins, OBSERVED by computation.** The stub's features are: `eq_h=0, eq_v=0, distinct=0, opaque=0,
aspect=1.0 (clamped), occ=0`. An all-transparent 12x13 PoR-style row has `opaque=0`, `aspect=0.471`, and the same
zero features. Their similarity is **0.924**, which is exactly the score the chooser recorded for the rows it bound
to nibble 6 (`data/work/por-group2-walls/chooser_rows_areas_1_4.txt`). So the empty facet beats every real facet
on a sparse row. This reproduction assumes the PoR row is all transparent; the row's pixel opacity was not
extracted separately.

**The rows, OBSERVED** (`data/work/por-wallset-match-sets/por-wallset-match.json`, `areas[*].slots[*].art_choice`):

| manifest (PoR area) | art_sets | PoR slot → nibble, set/facet, score |
|---|---|---|
| area 2 → GEO010 | [5, 12, 16] | slot 4 → 6 (12/0, 0.621); slot 14 → 6 (12/0, 0.924); slot 15 → 6 (12/0, 0.646); slot 5 → 8 (12/2, 0.680) |
| area 3 → GEO011 | [5, 12, 13] | slot 4 → 6 (12/0, 0.924); slot 5 → 6 (12/0, 0.646); slot 13 → 10 (12/4, 0.796) |
| area 4 → GEO015 | [5, 12, 13] | slot 4 → 6 (12/0, 0.924); slot 5 → 6 (12/0, 0.646) |
| area 1 (not in PORSLICE) | [5, 12, 13] | the same rows as area 3 |

So the 334 nibble-6 edges in GEO010 come from PoR slots 4, 14, 15, and the 63 in GEO011 from slots 4, 5. The 7 slot-A
edges in GEO011 come from PoR slot 13 (set 12 facet 4, score 0.796).

**Why set 12 at all.** The exhaustive triple search picks set 12 for group 1 because the summed best-facet score is
higher with it (area 2 gain +0.387, area 3 +0.402; `docs/por-wallset-match.md` section 2b). Most of that gain is
the empty stub's 0.924 on sparse rows.

**Note the binding space.** A manifest can only name nibbles 1..15 (`binding_space`), so nibble 6 is the only way to
name set 12 facet 0 — there is no alternative nibble for that facet.

---

## 6. Ranked explanations

| rank | hypothesis | label | for | against | test |
|---|---|---|---|---|---|
| **H1** | Nibble 6 = set 12 facet 0 = an all-transparent 8x1 piece; a transparent piece draws nothing. Covers slot 6. | HYPOTHESIS (strong) | Facet 0 is 0% opaque (OBSERVED). All 334+63 slot-6 faces in areas 10/11 bind to it (OBSERVED). Slots 6 and A together are the 17 undrawn sides of the orientation fit, and slot 6 is most of them. SSI's levels never put nibble 6 on set 12 (OBSERVED), though they use nibble 6 freely on opaque sets. | "Transparent draws nothing" is the port's reading of the blit; DOS rule not read. | Live: slot-6 faces blank; slot-7/8 faces of an opaque set draw (section 8). |
| **H2** | Slot A (set 12 facet 4, 43% opaque, yb -34) is not drawn for a reason of its own (bearing or partial opacity in DOS). | HYPOTHESIS (weak) | 7 slot-A faces in GEO011 undrawn (orientation fit, `(1,4)` N). Its bearing is off-centre (OBSERVED). | SSI's GEO034 uses set 12 facet 4 on 40 faces (OBSERVED); if DOS draws them, facet 4 is not the problem. Port's bearing sign (`boot.c:7223`, top = anchor - yb) is for the glyph path, not walls (PORT). | Live: slot-A faces (section 8, rows L1, L6, L7). If they still blank after H1 is fixed, H2 holds. |
| **H3** | Whole set 3 unusable in DOS (library index off by one, or set content not read). | HYPOTHESIS (weak) | No slot-8 face has been observed in DOS, so nothing contradicts it yet. | Set 7 and set 4 of the same DC file draw (OBSERVED). An off-by-one would hit them too. | Live: slot-8 control (row C2). If slot 8 is blank as well, H3 or a set-wide cause. |
| H4 | Wall type nibble gates the draw (Secret, Blocked). | RULED OUT | Drawn and undrawn bytes both use Blocked: `ED` (slot D) drawn, `E6` (slot 6) undrawn (OBSERVED, orientation fit). Type cannot be the gate. | - | - |
| H5 | Converter put a PoR slot on the wrong wall group (group mismatch). | RULED OUT for the Wall2 faces | The bindings are in the right group: nibbles 6..10 are group 2 (PORT, `boot.c:13605`). The fault is the content, not the group. | - | - |

---

## 7. Smallest converter change (proposed, NOT made)

**Change (one line, in the candidate test):** in `tools/por_wallset_match.py` `frua_candidates` (line 271), make
a facet usable only if its piece has at least one opaque pixel:

    ok = item is not None and item["w"] > 0 and item["h"] > 0 \
         and any(px != FRUA_TRANSPARENT for px in item["px"][: item["w"] * item["h"]])

with `FRUA_TRANSPARENT = 255`. This excludes **set 9 facets 0 and 4** and **set 12 facet 0**, and nothing else (every
other facet is at least 16% opaque; `set_facets.txt`). It does not touch `por_to_frua.py`, the manifests or the
design; those are regenerated.

**Then, in order (commands, not run):**

1. `python tools/por_wallset_match.py ... --choose-art-sets` (writes `data/work/por-wallset-match-sets/`), with the
   change above.
2. `python tools/por_slice_build.py ... --wall-manifests data/work/por-wallset-match-sets/manifests --out data/work/por-slice/run-group2-fix`.
3. `python -I tools/por_group2_wall_census.py data/work/por-slice/run-group2-fix/.../PORSLICE.DSN --slots 6,10` and check
   that no area's chosen Wall2 facet is an all-transparent piece (expected: the slot-6 count drops from 2,459 to near
   zero; the Wall2 ids change away from 12 where the chooser picks another set).

**Expected effect, not measured:** areas 1-4 (manifests of GEO010, GEO011, GEO015) get a new group-1 set. Whether that
set is better is not known until the chooser is re-run. Slot A (H2) is **not** fixed by this change, because set 12
facet 4 is 43% opaque and still passes the test. A stronger test (for example a minimum opaque share) would be a guess;
do not add one without a DOS observation to fit it to.

**Guard to add with it (optional, same spirit):** `por_to_frua.check_art_sets` (or the manifest load) could refuse a
manifest whose chosen facet is all-transparent. Not needed for the fix above; it stops the next regression.

---

## 8. Live verification (six-plus cells, from the GEO data)

All pairs are from `data/work/por-group2-walls/faces_area10_slots_6_8_10_3_13.txt` and `faces_area11_slots_6_10_1_3.txt`
(OBSERVED). Readout = `row,col` as the DOS status box shows it (`docs/por-dos-orientation-fit.md` section 2). Facing:
N = 0, E = 2, S = 4, W = 6. "Front" is the face straight ahead; L/R are the faces to the left and right of that facing.

**Area 11 (GEO011):**

| row | readout (row,col) | facing | face | byte | slot | DOS observed before? |
|---|---|---|---|---|---|---|
| L1 | 1,4 | N | front | 0x1A | A (set 12 f4) | L side from (1,4) E: O (orientation fit #11) |
| L2 | 1,4 | S | front | 0x16 | 6 (stub) | R side from (1,4) E: O |
| L3 | 2,4 | S | front | 0xE6 | 6 (stub) | yes, O (orientation fit #9) |
| L4 | 0,4 | S | front | 0xE6 | 6 (stub) | R side from (0,4) E: O (orientation fit #10) |
| L5 | 2,2 | W | front | 0xE6 | 6 (stub) | no |
| L6 | 4,1 | W | front | 0x1A | A | no |
| L7 | 7,4 | E | front | 0x1A | A | no |
| L8 | 8,5 | N | front | 0xE6 | 6 (stub) | no |

**Area 10 (GEO010):**

| row | readout | facing | face | byte | slot | DOS observed before? |
|---|---|---|---|---|---|---|
| L9 | 15,4 (start) | N | front | 0xE6 | 6 (stub) | yes, O (orientation fit #16) |
| L10 | 14,4 | W | front | 0xE6 | 6 (stub) | yes, O (orientation fit #18) |
| L11 | 14,4 | N | front | 0xE6 | 6 (stub) | no |
| L12 | 7,4 | W | front | 0xE6 | 6 (stub) | no |

**Controls (same design):**

| row | readout | facing | face | byte | slot | why |
|---|---|---|---|---|---|---|
| C1 | 15,4 | E | front | 0x13 | 3 (Wall1 f2) | drawn in DOS (orientation fit #15): proves the panel and the view |
| C2 | 8,5 | N | front | 0x18 | 8 (set 12 f2, 29% opaque) | same set, opaque facet. The within-set control. Reachability unknown. |
| C3 | 7,4 (area 16, GEO016) | S | front | 0xE7 | 7 (set 8 f1, 100% opaque) | Wall2 of an opaque set (GEO016 Wall2 = 8). Group 2 in general. Reachability unknown. |

**Expected look (predictions, not observed):**

- **Under H1 (transparent facet 0):** L2-L5, L8-L12 stay blank now and become textured after the change in section 7.
  C1 is textured now. C2 and C3 are textured now (opaque facets of a Wall2 set).
- **Under H3 (set-wide fault):** C2 is blank too, and the change in section 7 fixes nothing in areas 10/11 except by moving
  to another set.
- **Under H2 (slot-A fault):** L1, L6, L7 stay blank even after the change in section 7, while the slot-6 rows become textured.
- A mixed result (slot 6 textured, L1/L6/L7 blank) is the H1 + H2 outcome, and says the next step is the slot-A facet.

Record, for each row: readout before and after the press, the 3D view screenshot, and whether the face is textured.

---

## 9. Limits

- The DOS draw rule is not read from code. "A transparent piece draws nothing" (H1) and "item 8 is facet 0"
  (`boot.c:12428`, PORT) are assumptions to test, not DOS facts.
- Set 12 facet 4 (H2) has counter-evidence in SSI's own GEO034 use, which is not verified in DOS either.
- The 0.924 reproduction assumes an all-transparent PoR row. The PoR row's pixel opacity was not extracted.
- The bearing argument (H2) uses the port's glyph-path sign convention, which is not the wall path.
- The per-area claims for areas 5-9 and 12-15 are census predictions. Only areas 10 and 11 were observed in DOS.
- The chooser fix (section 7) is not run. Its effect on the manifests is unknown until the chooser is re-run.
- `playable: false`. Nothing here changes `por_to_frua.py`, the manifests, the design, or the index docs.

---

## 10. Files and test line

Created by this study:

- `tools/por_group2_wall_census.py`: per-area wall-group census of a design folder (read only; `--slots` lists faces;
  `--json` writes the census).
- `tests/test_por_group2_wall_census.py`: 9 tests, synthetic GEO data plus one real-data test on PORSLICE.
- `docs/por-group2-walls.md`: this note.
- Work outputs, git-ignored, under `data/work/por-group2-walls/`:
  - `census_porslice.txt` and `census_porslice.json`: census of all 29 PORSLICE GEO files.
  - `census_areas10_11_slots6A.txt`: areas 10 and 11, slots 6 and A.
  - `faces_area10_slots_6_8_10_3_13.txt` and `faces_area11_slots_6_10_1_3.txt`: the live-list faces.
  - `set_facets.py` and `set_facets.txt`: facet census of all 16 wall sets (helper; run with `python -I`).
  - `chooser_rows_areas_1_4.txt`: the chooser's rows for areas 1-4.

Not changed: `docs/por-conversion-plan.md`, `docs/por-notes-index.md`, `docs/por-tools-overview.md`, the converter
tools, `docs/por-dos-orientation-fit.md`, any design data.

Test line: `python -m pytest tests/test_por_group2_wall_census.py -q -p no:cacheprovider` : **9 passed**.
