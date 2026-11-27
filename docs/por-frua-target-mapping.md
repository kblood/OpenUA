# Pool of Radiance -> OpenUA/FRUA target mapping (T4.1, read-only study)

**Status: STUDY, not a result. `playable: false`.** Written 2026-11-20 as task T4.1 of
[por-conversion-plan.md](por-conversion-plan.md) (backlog line 124). This document claims
no PoR module works, no art is bound, and no runtime behaviour is shown.

**Environment boundary** (as written then; corrected 2026-11-26: no Mac data is needed, see plan T12.29). This PC had no OpenUA runtime data. `data/work/UnlimitedAdventures.rfork`
is absent (checked), so no Mac-release data is present, and no emulator or OpenUA build was run
here. Every validation in this document is a host-side reading of files. I executed no tool, test,
or process while writing it. Behaviour that depends on the 68k engine is marked UNKNOWN unless a
line of engine code or a cited doc states it.

**Evidence labels, used throughout**

- **OBSERVED**: read in code or data by me (file:line cited), or stated as an observation in a cited
  repo doc. Doc-sourced PoR observations are marked "(per doc)" because I did not re-run the
  retail capture.
- **HYPOTHESIS**: a stated model that the cited source itself labels as unproven.
- **UNKNOWN**: not established by anything I read.

**Abbreviations.** `plan:N` = `docs/por-conversion-plan.md` line N; `m2:N` = `docs/por-m2-first-view-analysis.md` line N;
`geo-format.md`, `por-converter.md` and similar names are under `docs/`.

**Sources read.** `tools/dsn.py`, `tools/geo.py`, `tools/por_map.py`, `tools/por_dsn_load_smoke.py`,
`tools/por_game001.py`, `tools/wall_extract.py`, `docs/por-dsn-load-smoke.md`, `docs/por-converter.md`
(slices 2, 4, pipeline and multi-area sections), `docs/por-m2-first-view-analysis.md`,
`docs/por-conversion-plan.md`, `docs/por-coverage-matrix.md` (rows only), `docs/geo-format.md`,
`docs/dungeon-view-wall.md`, `docs/fan-module-hacks.md` (support matrix), `docs/decisions.md`
(ADR-0011, 0014, 0015, 0017), `src/engine/boot.c` (the ranges cited). One GoldBox reference
is cited, labelled as such. I did not read `G:\` or any retail file.

---

## 0. Short answer

1. **What a design needs to load and show an area.** From the code, a `NAME.DSN/` folder needs:
   `GAME001.DAT` (388 bytes, with the start area at byte 48 and the 1-based start entry at byte 49),
   and a `GEO<NNN>.DAT` for that start area. The GEO must be exactly 12962 bytes and parse
   as the FORM/AMOD container. The area's HDR must carry an entry point and, for a textured
   first-person view, the wall-set ids in HDR[4..6]. Those ids choose 8X8DB/8X8DC art
   libraries, which the design can supply itself (design-first) or take from the install root.
   Events, strings, monsters, items and music are not needed to load geometry.
2. **Where a PoR area maps.** The 16x16 walls map onto the FRUA cell/edge grid. The current
   converter does this with Gen1 slot and door flags, and places the Gen1 slot value into the
   FRUA texture-group nibble unchanged. Art is the open part. The converter currently writes FRUA's
   own `ART_BLOCK` (wall sets 5, 8, 1), so PoR walls draw FRUA stone and wood, not PoR art. No
   PoR art is bound anywhere in the repo.
3. **Main finding.** FRUA's renderer already uses the arithmetic `group = (w-1)//5`,
   `facet = (w-1)%5` for a wall nibble `w` (boot.c:13612, 13624). The CoK source uses the same
   arithmetic for WALLDEF rows (GoldBox reference). That makes a style-level mapping of PoR slots
   onto FRUA groups mechanical. Whether PoR's slot-to-art relation matches this is not established.

---

## 1. DSN files a loadable design needs

| File | Size / rule | Purpose | Read by (engine) | What the PoR converter emits today |
|---|---|---|---|---|
| `NAME.DSN/` (folder) | `*.DSN`; the converter restricts names to 1..8 chars of `A-Z 0-9 _` (por_map.py:77, 668) | Design folder. The design picker enumerates `*.DSN` | design picker, `jt990("*.DSN")` (boot.c:71634) | Yes, via `Design.write` (por_map.py:688-692) |
| `GAME001.DAT` | 388 bytes (`GAME_SIZE`, dsn.py:28). The engine reads the record and requires header length `>= 50` before honouring the start level (boot.c:23290) | Settings record. Title at 0 (31 bytes), XP u32 at 32, platinum 36, gems 40, jewelry 44, **start area byte 48**, **start entry byte 49 (1-based)**, equipment byte 50 (dsn.py:31-38) | `jt127("GAME",1)` at boot.c:23289 (and jt361, boot.c:2291). Design-first by ADR-0011's `jt127` rule (decisions.md:538-542) | Yes (`dsn.Design.game001`, dsn.py:66-81). XP 15000, platinum 100, equipment 2 are writer defaults (dsn.py:49-53), not PoR values. Start area = `--area`, default 5. Start entry always 1 (por_map.py:690) |
| `GEO<NNN>.DAT` | **exactly 12962 bytes** (geo.py:27; the smoke check at por_dsn_load_smoke.py:28, 178-180). Area number 1..999 in `dsn.py`, but the engine addresses only 0..255 (por_dsn_load_smoke.py:63-65) | One area: FORM/AMOD, then HDR 290, MAP 3456, ENCR 2000, STRG 7168 (geo.py:27-33) | `jt198` / L7226 (named in por_dsn_load_smoke.py:14-16). The start-level probe in boot.c:23297-23309 | Yes, one file per emitted area (dsn.py:92-94). Walls set; HDR[4..13] = `ART_BLOCK`; one entry (por_map.py:417, 424); ENCR and STRG empty (`Geo.blank`, geo.py:787-798) |
| `start.dat` (at the base dir, not in the folder) | 35 bytes: 34-byte name + flag byte (dsn.py:99-104) | Makes a design current | Referenced 6 times under `src/engine/`. I did not trace which read consumes it. Its loader requirement is UNKNOWN (smoke tool: "Not checked", por_dsn_load_smoke.py:80) | No. `por_map` calls `d.write(...)` without `make_current` (por_map.py:692) |
| `8X8DB.CTL` / `8X8DC.CTL` | Root files, base 8X8DB about 296,414 bytes (decisions.md:576-578). A GLIB of wall sets (section 3) | Wall-piece libraries for Wall1-3. Ids 1..9 are in DB, 10..16 in DC (boot.c:13591-13598) | `cw_load_slot` → `cw_setglib_load` (boot.c:12990-13027); design-first via `l33ac` / `ua_open_art` (boot.c:3200-3212) | No. The converter ships none, so the root copy is used |
| `FRAME.CTL`, `BACK*`, `ALWAYS`, `BIGPIC`, `DUNGCOM`, font / `PIC*` | Art libraries (decisions.md:573-575 lists them as design-first candidates) | UI chrome, backdrops, pictures | Listed as ADR-0011 work items; per-file reads not traced here | No |
| `MONSTnnn.DAT` | Up to 450 bytes, RLE-packed allowed (boot.c:1760-1779) | Monster records, used by combat events (geo.py:273-293) | `jt127("MONST", num)` (boot.c:1779) | No (no monster records; `UNSUPPORTED_MAP_ONLY`, por_map.py:562-575) |
| `item.dat` / `ITEMS.DAT` | 255 x 18-byte records (boot.c:99925) | Item table, read by the GLIB loader `jt987` (boot.c:99927-99932, 100111-100114) | `jt987` group 49 | No |
| `MUSIC.SLB` and song files | Design-first then root (boot.c:28275-28285, decisions.md ADR-0011) | Music bank and MIDI score (`RODQ`, `DQKQ`, `DQK` stems) | `port_music_midi` (boot.c:28275) | No. No PoR music row in the coverage matrix (grep found none; docs/por-coverage-matrix.md) |
| `SAVE\*.CCH`, `SavGam<c>.csv` | Design-scoped save paths (boot.c:43270-43305) | Runtime saves | Written at play, not required for loading | No |

**What the smoke check covers and does not (OBSERVED).** `tools/por_dsn_load_smoke.py` checks:
the folder name, GAME001 present with bytes 48-49, start area nonzero, at least one GEO, start GEO
present, area ≤ 255, exact 12962-byte size, and `geo.Geo.parse`. It says it does not check
`start.dat`, GEO event or string contents, monster or item references, art resolution, or whether
the start entry matches the area's entry table (por_dsn_load_smoke.py:80-84). A pass therefore
does not show that the art or the start cell is right. Its own LIMITATIONS list is at por_dsn_load_smoke.py:75-88.

---

## 2. GEO container and the cell / edge / wall encoding (OBSERVED, code)

**Container.** `FORM` then `AMOD` (sized sub-chunk), then `HDR ` (290 bytes), `MAP ` (3456),
`ENCR` (2000), `STRG` (7168). Total 12962 (geo.py:12-14, 27-33; build at geo.py:774-784).
The container and HDR are big-endian (geo.py:21-22; struct `">I"` at geo.py:777-782). The STRG
header is little-endian on disk (geo.py:735). The parser checks the version word at HDR[0..1] is
100..106 (geo.py:40-41, 765-767) and `width*height` is 1..576 (geo.py:768-771).

**HDR fields the converter uses.**

| HDR offset | Meaning | Source |
|---|---|---|
| 0..1 | version u16 BE, 100..106 | geo.py:124-129, 765 |
| 2 | width (columns) | geo.py:163-166 |
| 3 | height (rows; also the column stride) | geo.py:168-171 |
| 4, 5, 6 | **Wall1, Wall2, Wall3 wall-set ids** (ds[4..6]) | boot.c:13252-13259 (`load_wall_groups`), boot.c:15200 |
| 4..13 | art binding block. `ART_BLOCK` = `05 08 01 01 08 01 24 03 01 01` (HEIRS GEO005's values) | dsn.py:146, 160; por_map.py:417; geo-format.md:48-61 |
| 14 + 4i, 15 + 4i | entry i: **col at +14, row at +15** (code). See the inconsistency note in section 9 | geo.py:173-193, 189-193; geo-format.md:41, 60-71 |
| 16 + 4i (low 3 bits) | entry i facing: N=0, E=2, S=4, W=6 | geo.py:186-187; por_map.py:72-76 |
| 48 + 4z, 49 + 4z | zone z: interrupt event, bit 7 of byte +1 = no resting | geo.py:195-198 |

Note the dimensions are capped at 576 cells (`MAX_CELLS`, geo.py:36), so 24x24 is the maximum
area. The 16x16 PoR block fits.

**MAP cells.** Each cell is 6 bytes at `(col*height + row)*6` (column-major; geo.py:201-207).
The engine's view reads `ds + 290 + (col*ds[3] + row)*6 + edge` (boot.c:14826-14831). The
map-load note in dungeon-view-wall.md:30-46 verified the column-major layout against a real HEIRS
area.

| Cell byte | Meaning | Source |
|---|---|---|
| 0 | edge **N** (edge index 0) | geo-format.md:113 (table row `0..3`); dsn.py:107; por_map.py:71 |
| 1 | edge **E** (1) | as above |
| 2 | edge **S** (2) | as above |
| 3 | edge **W** (3) | as above |
| 4 | cell special. Event hook = event index + 1; 0 = none | dsn.py:165-169; geo.py:226-227 |
| 5 | zone (bits 2..4) and flags (bits 0,1,5..7). `set_cell` masks the zone bits | geo.py:219-230 |

**Edge byte = passability (high nibble) and texture group (low nibble).** This is the most
important encoding fact for art, and the repo has two conflicting statements (section 9).

- **High nibble = passability.** 0 open; 1 secret door; 6..13 event-togglable (per geo-format.md:449-451);
  14 solid; 15 "Blocked: force / knock / pick" (dsn.py:111-116).
- **Low nibble = wall texture slot.** 0 draws nothing and is invisible (dsn.py:118-130; boot.c:13610-13611
  returns -1 for `w == 0`). Nonzero 1..15 selects a wall graphic. The first-person sampler reads this nibble
  as "movement-type low nibble" (boot.c:14806-14831, returns `*cell & 15`).
- **Off-map edges.** `cell_edge` returns the constant `0xE1` (solid, texture 1) when the cell is
  outside the map (boot.c:12255-12262). The boundary is therefore drawn stone without any input.

**Event table and strings (present in the format; not used by the converter).**

- `ENCR`: 100 events x 20 bytes (geo.py:37-38). Type byte 0 (names at geo.py:50-87), condition in
  byte 1 (geo.py:91-101), param in 2, chain in 3. Typed decoders exist for combat (geo.py:273-318),
  treasure (321-364), temple (367-401), shop (404-451), passage (454-493), message (496-528),
  variable (533-570), question (572-607) and var-branch (609-626).
- `STRG`: a 400-slot length index and a 6-bit packed body, capacity 6762 bytes (geo.py:652-745,
  807-810). Event text ids are 1-based (geo.py:684-685).

**Wall byte example, from the converter's own code (OBSERVED).** `dsn.py`'s `WALL_SOLID = 0xE1`
means passability 14 (solid) with texture group 1 (dsn.py:131). The docs record the history of
0x10 (secret door) and 0xF0 (textureless blocker) as bugs (dsn.py:107-130; geo-format.md:451-478).

---

## 3. How FRUA chooses wall ART for a cell edge

Chain, step by step, with the code that implements it:

1. **Edge byte.** The view reads the edge for facing `f` at `edge = (dir & 6) >> 1` (boot.c:14830) and
   the cell at `(col*H + row)*6 + edge` (boot.c:14826-14831).
2. **Texture slot `w`.** `w = e & 0x0F`. If `w == 0`, no wall is drawn (boot.c:13605-13611).
3. **Group and facet.** In auto mode (`g_cw_auto = 1`, the default; boot.c:12537-12538):
   `group = (w-1)/5` in {0,1,2}, `facet = (w-1)%5` in {0..4} (boot.c:13612-13617, 13621-13625).
   So `w` 1..5 = group 0 (Wall1), 6..10 = group 1 (Wall2), 11..15 = group 2 (Wall3). The constants are
   `CW_SLOTS 3` and `CW_FACETS 5` (boot.c:12416-12417). In manual mode every face uses group 0 (boot.c:13612).
4. **Group to wall-set id.** `g_cw_grp[i] = ds[4+i]` and the set is loaded by `load_wall_groups`
   (boot.c:13252-13259). If a group has no loaded set (`g_cw_sid == 0`), the code falls back to group 0
   (boot.c:13614-13615).
5. **Wall-set id to library and set.** `wallset_for_id`: `id < 1` or `id == 255` means none. `1..9` →
   `8X8DB.CTL` set `id`. `10..16` → `8X8DC.CTL` set `id-9` (boot.c:13591-13598; the inverse is at boot.c:13001).
6. **Library load.** `cw_load_slot` takes the per-set sub-GLIB via `cw_setglib_load`, and falls back to the
   resident whole-file buffer on failure (boot.c:12990-13027, the set base at boot.c:12987). The facet's
   near-face piece is copied from `g_cw_facet_piece[facet]` (boot.c:13029).
7. **Design-first resolution.** The FC path `l33ac` composes `<design>:<name>` (boot.c:3203-3205, a comment
   on the code I did not trace through `l33ac`'s body). `ua_open_art` tries the design folder, then the
   root, for whole-file art (boot.c:3213-3234). ADR-0011 is the ratified policy (decisions.md:529-533).
8. **Drawing.** Side walls use `fill_wall_trap_c` with `sl = wall_slot_for_edge(el)` and facet
   `facet_for_edge(el)` (boot.c:13679-13684); the front face overlays the facet decoration on the plain
   wall (boot.c:13697-13706; `draw_front_face` in docs/function-index.md:275).

**Piece format (OBSERVED, `tools/wall_extract.py:4-18, 40-52`).** A wall library is a GLIB of GLIBs.
The top-level GLIB entries are wall sets. Each set is a GLIB of 48 pieces plus an item-0 palette.
A piece is an 8-byte header (height u16 BE, y-bearing s16, x-bearing s16, `bpp_w` = width/8, flags)
followed by `width*height` raw 8bpp indices. The docstring says the indices are direct indices into a
shared dungeon palette, not each set's own palette. It notes that stone sets use about 41..60 and wood
about 0..53 in 8X8DB.

**Palette model: unresolved in the repo.** `dungeon-view-wall.md:186-199` says the per-set 32-entry band
rebase "can't serve them" and that the port needs "the Mac's real per-level dungeon CLUT". The engine
still has `CW_BAND 37` and a per-set band (boot.c:12418; docs/dungeon-3d-stack-audit.md:25). So the
palette source is UNKNOWN, and the repo docs disagree with each other about it.

**What HEIRS uses (OBSERVED, per docs).** Wall1 = set 5 (stone), Wall2 = set 8 (wood), Wall3 = set 1
(stone), from `ds[4..6] = 5/8/1` (dungeon-3d-stack-audit.md:29; caravan-empty-dungeon-bug.md:60;
dungeon-view-wall.md:186). That is exactly the `ART_BLOCK` prefix `05 08 01` (dsn.py:146).

### Where a design can supply its own art

| Route | Format | Resolution | Status |
|---|---|---|---|
| **R0: root library** (no design art) | Root `8X8DB.CTL` / `8X8DC.CTL` | Falls through to the root (ADR-0011) | Works today. The converter's `ART_BLOCK` uses this route |
| **R1: design-local wall library** | `NAME.DSN/8X8DB.CTL` (and/or DC). GLIB-of-GLIBs, 8bpp pieces, 48 per set, as section 3 | Design-first, root fallback (boot.c:3200-3212; decisions.md:529-533) | Mechanism exists. Whether a *partial* design library (some sets only) falls back per set is UNKNOWN (section 8, Q1). Pool budget is tight (decisions.md:576-579) |
| **R2: DOS HLIB art converted on load** | `HLIB` files in the `.DSN`, converted to `.ctl` on first touch | ADR-0014 (decisions.md:705-722), Falcon/ST only (ADR-0015, decisions.md:756-762). `tools/art_convert.py` converts offline (fan-module-hacks.md:74-79) | Applies to DOS UA art. It is **not** applicable to PoR's `DAX` art, as far as the repo shows. PoR is not `HLIB` (UNKNOWN, but no doc says otherwise) |
| **R3: per-id pictures** `CPIC*.CTL` | Design art per picture id | "Open, unverified whether per-id design art resolves design-first" (decisions.md:581-584) | UNKNOWN |

---

## 4. PoR side: facts established so far

Each line carries its label. The source is the repo doc, and I did not re-run the capture.

**Geometry**

- The Gen1 GEO block is 1026 bytes: a uint16 size field of 1024, then four 256-byte planes, for a 16x16
  grid, with cell index `y*16 + x`, row 0 north (por_map.py:189-227; por-converter.md:781-787). **OBSERVED**
  for the size and layout, on the GEO2#20 and GEO8#29 blocks (por-converter.md:752-770). The compass labels
  are the Gen1 model and are **not established** (por-converter.md:772-778; por_map.py:199-202).
- Plane 3 holds direction-pair bits: direction code 0 → bits 0-1, 2 → bits 2-3, 4 → bits 4-5, 6 → bits 6-7.
  **OBSERVED** (static probe, por-converter.md:789-792). The label of each direction is **UNKNOWN**.
- Plane 2 is a per-cell descriptor (event or backdrop key). It is kept raw, not mapped
  (por_map.py:198-201; por-converter.md:914-918). **UNKNOWN**.
- Door flags: flag 0 solid; flag 1 "auto-door" (passable, ASSUMPTION); flag 2 "locked", observed on **one**
  route (GEO2 block 20, cell (14,10), west; LOCKED: BASH PICK EXIT; Bash succeeded and the party moved to
  (13,10)) (por_map.py:262-268; por-converter.md:799-806). **OBSERVED on one route, persistence not
  verified.** Flag 3: a CoK/other-title hypothesis (por_map.py:269-272). **HYPOTHESIS**.
- Coordinate transform: source x → OpenUA row, source y → OpenUA column, chosen to fit one route after a
  direct-orientation mismatch (por-converter.md:828-849; por_map.py:415-421, 469-471). **One-route fit,
  not independently validated.**
- Shared-edge agreement (`S(x,y)` vs `N(x,y+1)`, `E` vs `W`) is a diagnostic, not a rejection
  (por_map.py:356-371). The count is per map and not known here. OpenUA may read one side of a shared edge
  only; that choice is OpenUA's (por-converter.md:862-864). **UNKNOWN**.

**Wall art (the M2 facts; por-m2-first-view-analysis.md)**

- The first-person view is an 11x11 grid of 8x8 cells in an 88x88 region at frame (24,24) (m2:9-11).
  **OBSERVED** (one screen, per doc).
- The tile format is 8x8, 4 bits per pixel, 32 bytes (m2:12). The palette is "assumed IBM EGA"
  (docs/por-coverage-matrix.md, the `8X8D*` rows; docs/por-8x8d-blocks.md). **Palette assumed, not verified.**
- 8X8D2 block 1 has 70 tiles, resident in RAM as one table (m2:22). WALLDEF values run **1..115**, larger
  than the 70-tile table, so a direct index is ruled out (m2:30-31). **OBSERVED** (per doc).
- A WALLDEF record is 780 bytes = 5 rows x 156 values (por-converter.md:960-972). The census fits 38 blocks.
  The layout is from CoK/COAB source (GoldBox), **not** checked against PoR art (por-converter.md:972).
- **Three wall sets per map** come from the three operands of the ECL `Pieces` (LOAD_PIECES, 0x37) opcode
  in the save-embedded ECL block (m2:120-131). Live checks confirmed loads for areas 4 and GEO2 (m2:131-133).
  **OBSERVED** (per doc, live-checked for several areas).
- Tile binding: `tile = id - SYMBOL_SET_FIX[set]` with `SYMBOL_SET_FIX = (0x2E, 0x74, 0xBA)` holds for
  85-100 % of ids per set, with systematic exceptions (m2:93-103, 166). **OBSERVED-with-exceptions, not a
  stated rule.** The M2 gate is **not met** for the tile-binding rule (m2:160-162).
- The flat ceiling, floor and diagonal cells match no installed tile (m2:23, 49-52). **OBSERVED.**
- Transparent key: colour **0xD** looks transparent, since all 50 orphan cells differ from their predicted
  tile only at 0xD pixels (m2:173-175). **HYPOTHESIS.** The plan (plan:17) states it more strongly than
  m2 does. Use m2's label.
- The view walks cells by distance in CoK piece order, using the three wall sets and relocated ids. This
  explains 91-100 % of drawn cells on 9 maps in 7 areas (m2:89-91, 151-152). **HYPOTHESIS** (the walk was
  written from CoK documentation).
- Area 5 cannot be surveyed: `WALLDEF5` block 24 has two records (m2:136-138). **UNKNOWN** for area 5.
- Ids 0xBE/0xBF and about 31-124 "background" cells are unexplained (m2:99-102). **UNKNOWN**.

**Start, facings, and one save**

- Start cell `15,4` facing W in GEO2 block 20, from a save state (plan:153-154). **OBSERVED for one save
  only.** Facing bytes: W=6, S=4, E=2, N=0 (plan:154). The new-game start is **not** in the repo. Save
  offsets 12801-12803 hold x, y, facing (m2:126).
- The converter does not read a start from the source. `--entry` is user-supplied
  (por-converter.md:925; por_map.py:736-737). **UNKNOWN** where PoR stores its start.

**ECL, text, monsters, items**

- ECL: container and instruction framing only. "No opcode semantics" (coverage matrix, ECL rows; por-converter.md:919-922).
  The 6-bit text codec is static code evidence, **not screen-verified** (M3). **UNKNOWN** semantics.
- Monsters: `MON1CHA.DAX` … `MON5CHA.DAX`, `MON*ITM.DAX` and `MON*SPC.DAX` are inventoried with "monster
  record / graphics / special" and "Not started as a converter" (docs/por-coverage-matrix.md:213-223).
  **UNKNOWN** record format.
- Music: no PoR music or sound row in the coverage matrix (grep found none). **UNKNOWN**.

---

## 5. GAP TABLE: PoR concept → FRUA/OpenUA counterpart

"Automatable now" means the repo has code that does it, with a test or a documented run.

| PoR concept | FRUA/OpenUA counterpart | Automatable now | Lossy | Unknown |
|---|---|---|---|---|
| Map walls, 16x16 block (4 edges per cell) | GEO MAP, 6-byte cells, column-major (geo.py:201-207) | **Yes.** `build_openua_geo` (por_map.py:407-425) plus GEO round-trip tests (por-converter.md:883-896) | Plane 2 dropped; zones and cell flags zeroed (por_map.py:567-568) | Whether N/E/S/W labels are right (por-converter.md:843-846); shared-edge side choice (por-converter.md:862-864) |
| Doors: flag 0 / 1 / 2 / 3 | Passability nibble: 14 / 1 / 15 / 15 (por_map.py:318-326) | **Partly.** Flag 0 → 14, flag 1 → 1, flag 2 → 15 by default | Flags 2 and 3 both encode to 15 (por_map.py:324, 326). FRUA's 15 offers "BLOCKED: BASH \| EXIT" (dsn.py:113-116), similar in verb to the PoR route | Flag 1 semantics (ASSUMPTION, por_map.py:241-243); flag 3; whether Bash persists the opening (por-converter.md:800-806, 818-823) |
| Wall art (WALLDEF row, set and tile) | HDR[4..6] wall-set ids; 8X8DB/8X8DC GLIB pieces; facet index (section 3) | **Style only.** Slot → group and facet arithmetic (section 6) and choice of FRUA set. **No PoR art.** | Entire PoR art is lost. Converter's `ART_BLOCK` gives FRUA stone and wood (dsn.py:146) | Tile-binding rule (M2 gate not met, m2:160-162); FRUA piece layout for PoR's view; palette (section 3) |
| Start cell and facing | GAME001 bytes 48 / 49 (dsn.py:36-37); HDR entry 0 at HDR[14..16] (geo.py:189-193) | **Yes, from `--entry` only.** Not from the source | The PoR start is not read | Where PoR stores its start (section 4); FRUA entry index semantics (section 9) |
| Areas and transitions | One GEO per area (dsn.py:92-94). Passage event type 11 with dest area and landing (geo.py:454-493) | **Multi-area assembly exists** (por-converter.md:339-394). Transitions are not generated | PoR area and block numbering is not mapped to FRUA area numbers; no transitions | How ECL `Files` (0x21) and transfers map to areas (m2:124-125); FRUA area number range (0..255 for the engine, por_dsn_load_smoke.py:63-65) |
| ECL events and scripts | ENCR, 100 events x 20 bytes, typed (geo.py:37-38, 50-87) | **No** | All ECL lost | Opcode semantics (M5). `UNSUPPORTED_MAP_ONLY` (por_map.py:562-575) |
| Plane 2 descriptor (event / backdrop key) | Cell byte 4 (event index+1; dsn.py:165-169) or zone byte 5 | **No** | Dropped | Meaning (por-converter.md:914-918) |
| Text / strings | STRG, 400 slots, 6-bit packed, 1-based (geo.py:652-745) | **Packing: yes** (`strg_write`), but the source text is not extracted | All PoR text lost | ECL codec unverified (M3 gate, docs/por-conversion-plan.md:60-62) |
| Monsters and encounters | `MONSTnnn.DAT` (boot.c:1760-1779) and combat events, up to 6 groups with ids 1..255 (geo.py:273-318) | **No** | All | PoR monster record format; `MON*.DAX` not decoded (coverage matrix) |
| Items and treasure | `item.dat` 255 x 18 (boot.c:99925) and treasure events (geo.py:321-364) | **No** | All | PoR item table format (`MON*ITM.DAX`, coverage matrix) |
| Music | `MUSIC.SLB` design-first; MIDI stems `RODQ`, `DQKQ`, `DQK` (boot.c:28275-28285) | **No** | All | No PoR music row in the coverage matrix. **UNKNOWN** |
| Party and economy | GAME001 XP, platinum, gems, jewelry, equipment (dsn.py:31-38) | **Writer defaults only** (dsn.py:49-53) | Real PoR party and gold not read | PoR character and save records (coverage matrix save rows, "not a save schema") |
| Zones and rest rules | HDR zone rules 48 + 4z (geo.py:195-198) | **No** | Zero | PoR equivalent UNKNOWN |
| Backdrop (ceiling and floor art) | HDR[7..13] and the backdrop loader (dsn.py:139-142 comment; boot.c:13236 `load_backdrop(g_back_set)`) | **No** | Converter copies FRUA's bytes | How HDR[7..13] selects backdrops (fields unmapped, geo-format.md:48-61) |

---

## 6. What the current converter writes, and what that means for art

From `build_openua_geo` (por_map.py:407-425) and `convert` (por_map.py:617-715):

- `Geo.blank(16, 16)` (por_map.py:416); HDR[4:14] = `ART_BLOCK` (por_map.py:417).
- Each cell `(x, y)` is written to `set_cell(col=y, row=x)` (por_map.py:419-421), with walls in N, E, S, W
  order. The byte for each edge is `map_edge(slot, door)` (por_map.py:310-326):
  - slot 0 → `0x00` (open, whatever the door byte);
  - door 0 → `0xE0 | slot`;
  - door 1 → `0x10 | slot`;
  - door 2 → `0xF0 | slot` (default; opt-in passability 2 changes only this);
  - door 3 → `0xF0 | slot`.
- So the **texture nibble is the Gen1 slot, unchanged** (por_map.py:243-244, 254-273 for the basis labels).
  Under FRUA's arithmetic (section 3), a PoR slot `S` 1..15 lands in group `(S-1)//5` and facet `(S-1)%5`.
  That group then uses whatever FRUA set `ART_BLOCK` names for it: 5, 8 or 1.
- `GAME001` gets the title `PoR map-only <file> #<block>`, truncated to 31 bytes (por_map.py:674), start
  area `--area` (default 5, por_map.py:78), start entry 1 (por_map.py:690).

**Consequence.** The emitted design loads and shows walls, provided the header is valid and HDR[4..6] names
loadable sets. The walls show FRUA's stone and wood art in the groups that PoR's slots select. Nothing in
the output records which PoR wall id produced a given edge. The loss is recorded only in the report's
"Unsupported and lost" list (por_map.py:562-575).

---

## 7. Three candidate designs for delivering PoR wall art

### Candidate A: style remap on the root library (no new art)

Map each PoR wallset (the ECL `Pieces` operand, k = 1..3) to a FRUA wall-set id, write it into HDR[4+k-1],
and keep the Gen1 slot as the nibble. This is the current converter's behaviour plus a per-area HDR choice.

- **Pros.** Automatable with what exists. No new art files. Output stays small and passes the smoke checks.
  The three-group limit matches the three PoR sets exactly (`CW_SLOTS 3`, boot.c:12416). The arithmetic
  matches the CoK source, so the structure is right even though the art is not.
- **Cons.** The art is FRUA's, not PoR's. The facet index (plain, window, door, ...) is FRUA's meaning, not
  PoR's row meaning. So a PoR door can draw as a FRUA window. The PoR-set to FRUA-set choice is an authoring
  decision with no evidence behind it.
- **Risks.** The output could be read as a PoR conversion. A status line or a screenshot could then claim
  art that isn't there. Mitigation: record the PoR wallset and slot per edge in the sidecar, and keep the
  "style-substituted" label in every report.

### Candidate B: replacement art in the design (R1)

Emit `NAME.DSN/8X8DB.CTL` (and DC if needed) as GLIB-of-GLIBs, with pieces rendered from PoR's 8x8 tiles, so
the design's sets replace FRUA's.

- **Pros.** The only route to PoR's own art. The design-first mechanism already exists (ADR-0011).
- **Cons.** The largest effort, and the least evidence:
  - FRUA's pieces are not 8x8 tiles. They include 8x8 solids, 16x56 wedges, 56x56 walls and a door piece
    (dungeon-view-wall.md:182-186; boot.c:13029). PoR's view is an 11x11 grid of 8x8 tiles (m2:9-11).
    Turning one into the other needs a piece-to-screen model that the repo does not have.
  - The palette source is unresolved (section 3). PoR is EGA; FRUA indexes a shared dungeon CLUT.
  - The tile-binding rule is not established (M2 gate not met), so the tile choice per piece is itself
    unverified.
  - A whole library is about 296 KB, and the 450 K pool is tight (decisions.md:576-579).
- **Risks.** Visible wrong art, which is worse than a labelled stand-in. Untestable on this PC: this is a
  Tier C item (plan:104-105), so it can only be checked on a machine with OpenUA and game data.

### Candidate C: hybrid, staged (recommended)

Do A now, in T4.3, with per-edge art provenance recorded in the sidecar (PoR wallset, PoR slot, FRUA set,
FRUA group and facet). Keep B as a later pilot: one PoR-derived piece class (for example the plain facet of
one set) in a design-local library, tested on a Tier C machine. Extend only if the pilot renders correctly.

- **Pros.** Every step is testable here or on a Tier C machine. The provenance record means B can reuse A's
  output without a redesign. No step claims PoR art before it exists.
- **Cons.** Two render paths to keep in sync, and more output to manage.
- **Risks.** A partial design library may not fall back per set (Q1 below). If it doesn't, the pilot would
  blank the other sets, so Q1 has to be answered before B ships anything.

**Recommendation: C.** Take A as the T4.3 deliverable, with its labels. Gate B on Q1 (partial-library
fallback), Q2 (a design-local library takes effect) and the FRUA palette model. Do not state any PoR art in
any status line until B has a Tier B or C check.

---

## 8. Open questions (each testable)

- **Q1 (partial design library).** Does a `NAME.DSN/8X8DB.CTL` holding only set 5 leave a cell whose HDR[5]
  is 8 to draw from the root set 8, or does the design file shadow the root for all sets?
  *Test:* two designs, one with a partial design-local `8X8DB.CTL`. Compare the first-person view of a Wall2
  cell. Tier C. Host-side, read the per-set path in `cw_setglib_load` and `l33ac` (not read in this study).
- **Q2 (design-local library takes effect).** Does a design-local `8X8DB.CTL` replace what the wall path
  draws? *Test:* swap in a library with one visibly different piece and compare the render. Tier C.
- **Q3 (slot arithmetic in PoR).** For a PoR edge with slot `S`, does the rendered tile belong to WALLDEF
  set `(S-1)//5` and row `(S-1)%5`? *Test:* on one area, pick at least three cells with distinct `S`,
  capture each rendered tile with the M1 harness, and compare with the WALLDEF table. This is M2's gate
  stated per edge. Retail data, Tier B.
- **Q4 (facet meaning).** Do FRUA facets 1..4 of a set correspond to PoR WALLDEF rows 1..4? *Test:* render each
  facet in OpenUA and the matching PoR row for matched cells. Tier B and C.
- **Q5 (slot 0).** Does a PoR edge with slot 0 render nothing, as FRUA's `open` assumes (por_map.py:317-318)?
  *Test:* retail view at a cell with all four edges slot 0, against a neighbour with walls. Tier B.
- **Q6 (PoR start).** Where does PoR store the start cell for a new game? *Test:* run a new game under the
  M1 harness, record the party's x, y, facing, and search the GEO and ECL blocks for those values, or for
  the ECL header pointers. Retail data.
- **Q7 (entry axis).** Does the engine place the party at `col = HDR[14]`, `row = HDR[15]`? The geo-format
  table says the reverse (section 9). *Test:* a design with entry `(col 2, row 5)` and a known readout.
  Tier C. Host-side, read `l0bbc`.
- **Q8 (missing start GEO).** If GAME001 byte 48 names an area with no GEO, does the engine fail (dsn.py:12-13
  says "jt198 -> jt69 fatal") or fall back (boot.c:23293-23297 says "falls back")? *Test:* delete the GEO and
  run. Tier C. Also check the `refnum >= 0` test at boot.c:23306, since boot.c:22983 says `jt398` returns 0
  for early-outs, which that test would accept.
- **Q9 (piece transparency).** Which palette index, if any, is transparent in a FRUA wall piece? wall_extract
  says flags `255 = transparent` (wall_extract.py:12), which the PoR `0xD` hypothesis would need to match.
  *Test:* parse the real pieces and count indices. Needs the retail or Mac FRUA library, which is not here.
- **Q10 (door persistence).** Does Bash open a passability-15 edge persistently in OpenUA? *Test:* open, leave,
  re-enter. Tier C. The PoR side is the one-route observation in section 4.
- **Q11 (secret door).** Does a PoR door-1 edge pass without a prompt, as the `auto-door` assumption says
  (por_map.py:241-243)? *Test:* retail capture of a door-1 edge. Tier B.
- **Q12 (dungeon mode).** The converter comment says start level 5 means dungeon mode (dsn.py:197). Is that
  so, and does the start area number change the mode? *Test:* Tier C with areas 1 and 5.

---

## 9. Inconsistencies found in the repo (for the owners)

1. **Low nibble meaning.** `docs/geo-format.md:113` says the low nibble is "wall attribute (door/secret)".
   `geo-format.md:445-453`, `dsn.py:107-130`, `boot.c:13600-13604` and `boot.c:14806-14831` say it is the
   texture group. `geo.py:213-215` (`wall()` docstring) follows the stale reading. The code agrees with the
   texture reading. Treat the `geo.py` docstring as stale.
2. **Entry axis.** `geo-format.md:41` labels entry offset 14 as `[+0]=Y`, `[+1]=X`. Its prose
   (`geo-format.md:60-71`), `geo.py:173-193` and the test note in `geo.py:131-162` give col at +14 and row at
   +15. The code and the prose agree. The table is wrong or misleading.
3. **Missing start GEO.** `dsn.py:12-13` says the engine treats a missing start GEO as a jt69 fatal.
   `boot.c:23293-23297` says the engine only honours the header start level if its GEO is present, and
   otherwise keeps the default level. Both can be true, but Q8 must settle it.
4. **Palette model.** `wall_extract.py:14-18` says pieces index one shared dungeon palette.
   `boot.c:12418` and `dungeon-3d-stack-audit.md:25` describe a per-set 37-entry band at CLUT 32.
   `dungeon-view-wall.md:194-199` says the per-set band cannot serve the pieces. Unresolved.
5. **Dead references.** `por_map.py:34, 193` cite `tools/find_geo_path.py`, which is not in this checkout
   (it is a GoldBox tool). `docs/dax-format.md:8, 124` cites `tools/dax_decode.py`, which is also absent.
6. **Strength of the 0xD key.** `docs/por-conversion-plan.md:17` calls the 0xD transparency "established" (50/50).
   `docs/por-m2-first-view-analysis.md:173-175` labels it a hypothesis. Use m2's label.
7. **Name clash.** "Pool of Radiance" appears in `docs/fan-module-hacks.md:76, 474-476, 538, 605` and
   `docs/decisions.md:554-556, 577` (ADR-0011). In those passages it names a UA-format module that the engine
   plays and that ships its own per-id art. The text does not say whether that module derives from SSI's game.
   Keep it apart from the SSI game data this study is about.
8. **Doc-claimed loader behaviour.** `dsn.py:197` claims a level of 5 or more means dungeon mode. That is a
   code comment, and I did not verify it.

---

## 10. What I could not determine

- Whether a design-local `8X8DB.CTL` shadows the whole root file or applies per set (Q1). I read the comments
  at boot.c:3200-3212 and boot.c:12974, not the bodies of `l33ac` or `cw_setglib_load`.
- The palette model (section 3, item 4). Shared CLUT versus per-set band.
- The PoR start cell's source, the PoR ECL semantics, monster and item formats, and music. All UNKNOWN.
- Whether `start.dat` is required for a design to load. Not traced.
- Whether `MONSTnnn.DAT` and `item.dat` resolve design-first. I took ADR-0011's `jt127` rule as the basis for
  `MONST`, and did not trace `item.dat`'s `jt987` path.
- Any runtime behaviour. No design in this study was loaded, run, or rendered.
- I read `G:\` for nothing, and no retail file was opened. All PoR facts come from repo docs, which cite
  retail runs made elsewhere.
- I did not execute `tests/test_por_map.py`, `tests/test_por_dsn_load_smoke.py` or any converter. Statements
  about their output are from reading the code.

---

## Changes made

Only this file was created: `docs/por-frua-target-mapping.md`. No other file was modified. No git state changed.
No commit, push, or process was started.
