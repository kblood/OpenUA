# Pool of Radiance wall types -> FRUA wall-set suggestions (T12.7a)

**Status: AUTOMATIC SUGGESTION, NOT VISUALLY VERIFIED. `playable: false`. `binds_wall_slot: false`.**
Written as task T12.7a under option A (FRUA's own wall art; no PoR art emitted; see
[por-wall-art-delivery.md](por-wall-art-delivery.md) section 5). The tool proposes which FRUA
(set, facet) each PoR wall row resembles, and writes per-area manifests in the format
`tools/por_to_frua.py --manifest` accepts. Nothing here was loaded in OpenUA, DOSBox or Hatari,
and no proposal has been checked against a screenshot.

Tool: `tools/por_wallset_match.py`. Tests: `tests/test_por_wallset_match.py` (32 tests: 28 synthetic,
4 retail-dependent, skipped without `OPENUA_FRUA_DOS` / `OPENUA_POR_INSTALL`).

**T12.17 (milestone M4): each area can choose its own three wall sets.** Section 2b. The default run
(sets 5, 8, 1) is unchanged; `--choose-art-sets` writes manifests with an `art_sets` key.

---

## 1. What was decoded (OBSERVED, from the install, read only)

**FRUA wall sets: decoded.** `8X8DB.TLB` (sets 1..9) and `8X8DC.TLB` (sets 10..16) are little-endian
`HLIB` containers. `tools/art_convert.py` converts them to the Mac `GLIB` form in memory, and
`tools/wall_extract.py` reads the sets. Entry index = set id (DB), or entry index + 9 (DC), as
boot.c:13591-13598 states. Every set has 48 items: item 0 is a palette item (first colour 32, count
37, RGB triplets), and items 1..47 are pieces. Every piece is raw 8bpp (flags low nibble 5), and each
body is exactly width x height bytes. The five facet pieces are items 8, 18, 27, 36, 45
(boot.c:12428, `g_cw_facet_piece`), so **FRUA facet f of set s is one concrete piece**.

**Sanity check (I opened the sheets).** `data/work/por-wallset-match/frua/set-05.png` shows grey
brick walls, an arch, a dark niche, an iron portcullis and wooden doors. The yellow outlines fall on
items 8, 18, 27, 36 and 45 (plain wall, arch, niche, portcullis, door), as the facet table says.
`frua/set-14.png` (a DC set) shows the same wall and door shapes in a teal palette. The decode
looks like walls.

**PoR wall types: decoded.** A WALLDEF record is 780 bytes = 5 rows x 156 slots. Each slot id is
relocated by `por_view_predict.relocate` for set position s, and the tile index is
`id - SYMBOL_SET_FIX[s]` in the 8X8D bank paired with the record. The 156 slot tiles of one row are
drawn on a 12 x 13 display grid. That layout is for display only; the real screen layout of a row
is not established.

**Limit of the PoR decode, from the repo's own rule.** Over all 8 areas, 15,721 slot ids are
out of bank under the position rule. Of those, 14,370 are ids below 0x2E. This is the set-0 residual
that `tools/por_wall_binding.py` already lists (ids 0x01..0x2D). Only about 42% of slots resolve to a
tile (13,907 of 32,760 for set position 1). The PoR sheets therefore show the resolvable part only.
The set position makes no difference beyond wraps: for 119 of 120 comparable rows in areas 1, 2 and
5, the mosaic is identical for s = 1, 2 and 3. Under the rule, `id - FIX[s]` cancels the relocation
offset. The three set-position rows in each PoR sheet are kept for completeness.

Sheets (under the git-ignored `data/work/por-wallset-match/`):
- `frua/set-NN.png` (NN = 01..16): items 1..47 of each set, facet items outlined in yellow.
- `frua/facet-pieces.png`: rows = sets 1..16, columns = facets 0..4.
- `por/area-A.png` (A = 1..8): rows = (block, record, set position), columns = rows t 0..4.
  Dark = slot id 0 (nothing drawn); magenta = id outside the bank.

Colour: a FRUA index in the set's own palette band (32..68) is drawn in that palette; other indices
are grey by index value; index 255 is magenta (transparent). The PoR colours are the EGA palette
that `tools/por_8x8d.py` assumes. Neither palette is verified against the level CLUT, so the colour
is a view aid, not evidence.

---

## 2. The binding space (OBSERVED, code)

A manifest can name nibbles 1..15 only (`por_to_frua.load_manifest`). Nibble n selects group
`(n-1)//5` and facet `(n-1)%5`. `dsn.ART_BLOCK` fixes the group to root sets **5 (group 0), 8 (group
1), 1 (group 2)** (`HDR[4..6] = 05 08 01`). So a manifest can express only (set 5 | 8 | 1) x (facet
0..4), which is 15 candidates. Sets 2..4, 6, 7 and 9..16 are scored and reported as
`not-expressible`. Using them would mean changing `ART_BLOCK`, which is out of scope for option A.
(Superseded by section 2b for the choice mode: a manifest's `art_sets` key sets HDR[4..6] itself.)

---

## 2b. Per-area set choice (T12.17, `--choose-art-sets`)

### Step 1: the format, shown (OBSERVED, read only)

**HDR[4..6] are per-level wall-set ids, and they select the art.**
- *Engine.* `load_wall_groups` (src/engine/boot.c:13258) loads slot i from `ds[4+i]` for i = 0..2.
  `wallset_for_id` (boot.c:13591) maps id 1..9 to set id in 8X8DB and id 10..16 to set id-9 in 8X8DC.
  Id 0 and id 255 give no wall set. Nibbles 1..5 use slot 0 (HDR[4]), 6..10 slot 1 (HDR[5]) and
  11..15 slot 2 (HDR[6]), so nibble n is group (n-1)//5, as section 2 says.
- *Palette.* Each slot has its own fixed clut band (`g_cw_base` = 32, 69, 106; boot.c:12429). Each
  of the 16 sets has a 37-entry palette at first colour 32 (decoded by this tool's `load_frua`). So any three
  distinct sets fit the three bands. No palette rule limits the choice.
- *Shipped designs.* HDR[4..6] over HEIRS.DSN GEO001..040 and TUTORIAL.DSN GEO040 (read here with
  `tools/geo.py`) hold: 1, 2, 4, 5, 6, 7, 8 (8X8DB); 10, 11, 12, 13, 14, 15, 16 (8X8DC); and 255 in
  the four overland areas GEO001..004. The 8X8DC ids are used in real levels: HEIRS GEO013 is
  (15, 16, 6), GEO039 is (13, 14, 6), and TUTORIAL GEO040 is (1, 2, 10). The two libraries are mixed
  in one level, so no extra rule shows in the data.
- *Overland.* 255 is not a wall set and is never offered.

**Not shown, so restricted.** Ids **3 and 9** occur in no shipped design. The engine maps them like
the others, but nothing in the data shows them drawing. The choice is therefore restricted to the 14
ids the designs use: `DESIGN_ART_IDS = (1, 2, 4, 5, 6, 7, 8, 10..16)`. The consumer
(`por_to_frua.check_art_sets`) accepts any engine id 1..16, distinct; the restriction is the tool's.

**Not established here.** That the OpenUA runtime loads `8X8DC` for ids 10..16. The Makefile stages
every HLIB `.TLB` with its `.ctl` twin (Makefile ~603), which would include 8X8DC, but that is a
stated rule, not a result. Nothing was run in Hatari, DOSBox-X or ARAnyM. HDR[7..13] is kept as
`dsn.ART_BLOCK[3:]`: its fields are still unmapped.

### Method

- The manifest key `"art_sets": [A, B, C]` sets HDR[4..6] of that GEO (group 0 = A, 1 = B, 2 = C).
  Three distinct ids 1..16 are required. The nibbles of that manifest are `5*group + facet + 1`.
- Per area, the tool takes the wall rows the census assigns (15 for areas 1..4 and 6, 10 for area 8;
  none for areas 5 and 7). For each row, a triple's score is the best score over its three sets and
  five facets (ties: lower set, then lower facet).
- It searches all 364 triples of `DESIGN_ART_IDS` exhaustively and keeps the one with the largest sum
  over the rows. A tie goes to the smaller sorted triple. The baseline 5, 8, 1 is one of the triples,
  so the chosen sum is never below the baseline.
- Scores are the structure-only measure of section 3, which is not validated. Integers in milli-units
  keep totals and ties exact.

### Results (this install, 2026-11-25)

Output: `data/work/por-wallset-match-sets/` (new folder; the old `data/work/por-wallset-match/` is
untouched, and the default run reproduces its manifests, JSON and markdown byte for byte).

| area | chosen sets (group 0 / 1 / 2) | total, chosen vs baseline 5/8/1 | gain | wall rows |
|---|---|---|---|---|
| 1 | 5 / 12 / 13 | 11.713 vs 11.311 | +0.402 | 15 |
| 2 | 5 / 12 / 16 | 11.416 vs 11.029 | +0.387 | 15 |
| 3 | 5 / 12 / 13 | 11.713 vs 11.311 | +0.402 | 15 |
| 4 | 5 / 12 / 13 | 11.317 vs 10.947 | +0.370 | 15 |
| 5 | none (no census assignment) | - | - | 0 |
| 6 | 5 / 7 / 13 | 11.857 vs 11.673 | +0.184 | 15 |
| 7 | none (no census assignment) | - | - | 0 |
| 8 | 5 / 10 / 16 | 8.619 vs 8.500 | +0.119 | 10 |

Example, area 1: slot 4 (set position 1, row 3) moves from set 5 facet 1 (score 0.670) to set 12
facet 0, nibble 6 (score 0.924). Set 5 keeps group 0 in every area. The gains are sums of
similarity changes. **They are not evidence that the walls look better. Automatic suggestion, not
visually verified; playable: false.**

Checks run on the result (no visual check): `por_game_module --wall-manifests` on these manifests
gives tier-a pass and 29 of 29 `walls-art-sets` pass (each written HDR[4..6] equals its manifest's
`art_sets`). `por_slice_build` with these manifests (into `data/work/por-slice/run-sets`) passed every
gate, including `gate wall art`, in a run made before `tools/por_slice_build.py` was edited again. The
file now raises `NameError: START_AREA` at import (line 108), so re-run it once that file is fixed.

---

---

## 3. Method

**Slot to PoR row (OBSERVED, transcription).** GEO slot S selects wallset `(S-1)//5` and row
`(S-1)%5` of the relocated WALLDEF tables (`por_view_predict.draw_3d_8x8_titles`, lines 240-247). So
slot S is row `(S-1)%5` of the record loaded as set `(S-1)//5 + 1`. That is 3 sets x 5 rows = 15
slots. Which WALLDEF block each set position loads is **not established**.

**Set-to-block assignment (HYPOTHESIS, labelled).** The only candidate source in the repo is the
LOAD_PIECES census (`tools/por_loadpieces_census.py`, run here into
`data/work/por-loadpieces-census/retail/`). It is labelled `hypothesis-unverified-for-por`. The rule
the tool applies:

- use the occurrences whose archive is `ECLn.DAX`, for area n. **The ECL-to-area match is an
  assumption.**
- conservative framing first, then spec-menus; within a framing, ascending ECL block id;
- the census's own three-set mapping is used; operands 127 (refused by the loader,
  docs/por-wall-art-delivery.md 2.4) and occurrences with no mapping are refused;
- the first occurrence whose used sets name blocks present in `WALLDEF{n}.DAX` is taken. The
  record for set k is record 0 of that block (the call record).

Every other occurrence is written to the report as an alternative or a refusal.

**Similarity (structure only; palette free).** For an image's opaque pixels (FRUA: index != 255;
PoR mosaic: in-bank tile pixels):

| term | meaning |
|---|---|
| `eq_h` | share of horizontally adjacent opaque pairs with equal index |
| `eq_v` | the same, vertically |
| `distinct` | distinct opaque index values / 16, capped at 1 (16 = EGA size, the smaller index space) |
| `opaque` | opaque pixels / all pixels |
| `aspect` | clamp(0.5 + log2(w/h)/4, 0, 1) |
| `occ` | 8 x 8 grid of area-averaged opaque fraction (64 values) |

`score = 1 - (|d eq_h| + |d eq_v| + |d distinct| + |d opaque| + |d aspect| + 2 * mean|d occ|) / 7`,
which lies in [0, 1]. Colour is not used, for the reasons in section 1. The score ranks texture
structure, not appearance. It is not validated.

**Proposals.** For each PoR wall type (area, block, record, set position, row), every usable
FRUA candidate (sets 1..16 x facets 0..4) is scored. The output keeps the best and second-best
overall and the best and second-best among the 15 expressible candidates. Each proposal is labelled
`automatic suggestion, not visually verified`. The full table is in `por-wallset-match.json`
(630 types).

**Manifest.** For each assigned slot, the manifest nibble is the best expressible candidate of its
PoR row (set position = the set's k). Each file contains only the `wall_bindings` key, and is checked
by `por_to_frua.load_manifest` before it is written.

---

## 4. Results (this install)

| area | assignment (source) | sets 1/2/3 (WALLDEF block) | manifest | notes |
|---|---|---|---|---|
| 1 | ECL1 block 18, conservative | 1 / 3 / 5 | `manifests/area-1.json` (15 slots) | alt: block 18 spec-menus, same sets |
| 2 | ECL2 block 20, conservative | 2 / 4 / 1 | `manifests/area-2.json` (15) | alts: blocks 9, 15, 20 (spec-menus) |
| 3 | ECL3 block 14, spec-menus | 1 / 3 / 5 | `manifests/area-3.json` (15) | conservative occurrences all name 127: refused |
| 4 | ECL4 block 2, conservative | 1 / 3 / 20 | `manifests/area-4.json` (15) | block 10 names WALLDEF4 block 22, absent: refused |
| 5 | none | - | none | every ECL5 occurrence names WALLDEF5 block 25, absent |
| 6 | ECL6 block 1, spec-menus | 2 / 6 / 6 | `manifests/area-6.json` (15) | alt: block 28 (spec-menus) |
| 7 | none | - | none | no LOAD_PIECES occurrence in ECL7 |
| 8 | ECL8 block 13, conservative | 17 / 18 / none | `manifests/area-8.json` (10) | set 3 is 255 (reset): slots 11..15 unassigned |

Manifests are in `data/work/por-wallset-match/manifests/area-A.json`. Areas 5 and 7 have none, so
`por_to_frua` keeps the identity mapping there. Area 8 names only 10 slots.

Example of the output (area 1, slot 1 = set position 1, row 0): the best overall FRUA candidate is set 3
facet 4 (score 0.721, not expressible); the best expressible one is set 5 facet 2, nibble 3 (0.666).

**End-to-end check (structural only).** `tools/por_to_frua.py --area 1 --block 18 --manifest
manifests/area-1.json` built `data/work/por-to-frua/wallset-area1/POR1B18.DSN`. Tier A passed. The
loss report echoes the 15 overrides, and the GEO start is unbound. This shows the manifest is
consumed. It does not show the walls look right.

---

## 5. How to use

Build a design with one area's manifest (the GEO block id is the caller's choice; GEO1 has blocks
18, 24, 31):

    python tools/por_to_frua.py --install "G:/Games/Pool of Radiance/POOLRAD" --area 1 --block 18 \
        --out data/work/por-to-frua/area1-wallset \
        --manifest data/work/por-wallset-match/manifests/area-1.json

Regenerate everything (about 8 s; needs the census JSON and both installs):

    python tools/por_wallset_match.py --install "G:/Games/Pool of Radiance/POOLRAD" \
        --frua "G:/Games/Unlimited Adventures/DISK2" \
        --loadpieces data/work/por-loadpieces-census/retail/por_loadpieces.json \
        --out data/work/por-wallset-match

`--out` must be a new or empty folder inside `data/`. It must not lie inside the install, and the
decoded art stays under `data/`. Exit codes: 0 ok, 2 refused.

Per-area set choice (T12.17), into a new folder:

    python tools/por_wallset_match.py --install "G:/Games/Pool of Radiance" \
        --frua "G:/Games/Unlimited Adventures/DISK2" \
        --loadpieces data/work/por-loadpieces-census/retail/por_loadpieces.json \
        --choose-art-sets --out data/work/por-wallset-match-sets

Apply the chosen manifests to a whole-game module (every block of each GEO; off by default):

    python tools/por_game_module.py --install "G:/Games/Pool of Radiance" \
        --wall-manifests data/work/por-wallset-match-sets/manifests --out data/work/por-game-module/run-sets

A one-area design with a chosen manifest: `python tools/por_to_frua.py ... --manifest
data/work/por-wallset-match-sets/manifests/area-1.json` (the `art_sets` key is read there too).

---

## 6. Unknowns (not established by anything read here)

- **U1. Set-to-block assignment per area.** The census is a CoK-derived hypothesis. Its occurrences
  are few (10 conservative, 25 spec-menus), and almost no ECL walk completes (docs section 2.4).
  Manifests built from it are candidates, not facts.
- **U2. ECLn <-> area n.** An assumption, carried over from `tools/por_wall_candidates.py`.
- **U3. Slot-to-row arithmetic.** Transcribed from `draw_3d_8x8_titles`, not run. Facet t <-> row t
  is untested (docs/por-wall-art-delivery.md Q4).
- **U4. Set-0 ids (0x01..0x2D).** About 91% of out-of-bank slots. The PoR sheets omit them.
- **U5. Similarity validity.** Not validated against any screenshot. The score may rank
  texture structure without any visual likeness.
- **U6. Manifest nibble sharing.** Several slots can map to one nibble. Whether the design looks
  right with that is unknown.
- **U7. Engine behaviour.** Nothing was loaded or rendered in OpenUA. `playable: false`.
- **U8. Level CLUT.** FRUA pieces index a shared dungeon palette that is unresolved
  (docs/por-frua-target-mapping.md section 3). The set band 32..68 is a view aid only.
- **U9. Bank-missing types.** One PoR type (area 3, block 0, record 1) has no 8X8D bank block. It is
  reported as `bank-missing`, and its mosaic is all out-of-bank.
- **U10. One HDR[4..6] per GEO (T12.17).** A chosen triple applies to every block of its GEO. Each
  manifest was derived from one block per area, so this is the same hypothesis as U1 and U2.
- **U11. Ids 3 and 9.** Engine-valid (boot.c `wallset_for_id`) but unused by every shipped design
  here, so they are excluded from the choice. Nothing shows them drawing.
- **U12. 8X8DC at runtime.** Whether OpenUA loads `8X8DC` for ids 10..16 is not checked. The
  Makefile stages every `.TLB` with its `.ctl` twin, which is a stated rule. No emulator run.
- **U13. The choice is a structure score.** The triple maximises the structure-only similarity of
  section 3 (U5). A higher sum is not a better-looking wall.

## 7. Files

- `tools/por_wallset_match.py` (new; `--choose-art-sets` added by T12.17).
- `tests/test_por_wallset_match.py` (new; 28 synthetic, 4 retail-dependent). T12.17 adds the choice
  tests and the retail evidence scan (`DESIGN_ART_IDS` against HEIRS/TUTORIAL) and a choose-run.
- T12.17 also changed `tools/por_to_frua.py` (`art_sets`, `binding_sets`, `check_art_sets`) and
  `tools/por_game_module.py` (`--wall-manifests` applies `art_sets`); see docs/por-game-module.md.
- `data/work/por-wallset-match-sets/` (git-ignored): the chosen manifests, JSON and markdown.
- `docs/por-wallset-match.md` (this file).
- Outputs, git-ignored: `data/work/por-wallset-match/` (JSON, MD, sheets, manifests) and
  `data/work/por-loadpieces-census/retail/` (census input). Tier A design:
  `data/work/por-to-frua/wallset-area1/`.

Not done here: no row in `docs/por-tools-overview.md` for the new tool, and no entry in
`docs/por-notes-index.md`. Both files were out of scope for T12.7a.
