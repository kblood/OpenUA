# FRUA design art: what a `NAME.DSN` folder can carry, per art class (TASK G3)

**Status: read-only study, 2026-11-24. Records no port result. `playable: false`, `tier_c: not-run`.**

Scope: which art files a design folder can override, in what container and layout, which engine
code opens each, and whether the open resolves design-first today. Also: the PoR-class to FRUA-library
mapping, the answer to T4.1 Q1 / U7 (partial design library fallback), and the pool limits.

Method: read-only. Sources are `src/engine/boot.c` (line numbers below), `tools/art_convert.py`,
`tools/wall_extract.py`, `tools/dsn.py`, `tools/artview.py`, `docs/decisions.md` (ADR-0007, ADR-0011,
ADR-0014), `docs/dax-format.md`, `docs/dungeon-view-wall.md`, `docs/event-pictures-wall.md`,
`docs/por-frua-target-mapping.md`, `docs/por-wall-art-delivery.md`, and the GoldBox references
`docs/glib-format.md`, `docs/hlib-format.md` and `packages/engine/src/module/frua/tlb.ts`.
Nothing was built or run. Anything not read from source is marked **assumption** or **not traced**.

---

## 0. The rule in one paragraph

A design folder is `<design>:` (the current design dir, A5 slot `-31336`, see `jt431` concatenation at
boot.c:34692). The art resolver is `ua_open_art` (boot.c:3213-3308) for whole-file direct opens, and
the library binder `l33ac` (boot.c:86102-86292) with the base-library open `l17e2` (boot.c:85331) for
everything that goes through the FC pool. Both try `<design>:<name>` first and fall back to the bare
root name. The binder checks a **per-id override** first (`<design>:<base><digit><id:03>.ctl`, plus an
8.3 spelling), then the **whole library** (`<design>:<base>.ctl`), then the root library. Nothing in
the design folder ever overwrites a root file (ADR-0011, decisions.md:529-533).

Design art is **GLIB** (big-endian, the Mac container) on disk. A DOS **HLIB** `.TLB` in a design is
converted on first touch (ADR-0014) when a `.ctl` is missed and a sibling `.TLB` exists
(boot.c:3247-3261 for `ua_open_art`; the `HLIB` peek is at boot.c:3229-3245). The colour build reads
`.CTL`; the B&W build (`jt1200()==3`) reads `.TLB` (jt997 at boot.c:86090, l33ac at 86175).

---

## 1. Art classes: container, layout, header, depth, palette, opener, design-first

Column key. **Name** is the file name the engine probes (design copy has the same name in
`NAME.DSN/`). **Container**: GLIB = big-endian Mac/FRUA leaf or master; HLIB = DOS little-endian
(only in source/fan modules, converted on touch). **Depth**: colour build (`.CTL`) / B&W build (`.TLB`).

| # | Class | Design-side name(s) | Container | Item / piece layout | Image header | Bit depth (colour / B&W) | Palette model | Opened by (file:line) | Design-first today |
|---|---|---|---|---|---|---|---|---|---|
| A1 | **Wall sets, colour** | `8X8DB.CTL` (wall ids 1..9), `8X8DC.CTL` (ids 10..16) | GLIB-of-GLIBs: top-level items = wall sets; each set is a GLIB of 48 piece slots | 9 sets in DB, 7 in DC (`g_cw_setmax`, boot.c:13007). Set = item 0 palette (wall_extract.py docstring: 37-entry) + pieces 1..47; pieces 4,7,10,14,...,47 are 10-byte stubs in shipped `.TLB`s and are synthesised by mirror (boot.c:3401-3419) | Piece: 8 bytes big-endian `{u16 height, s16 y-bearing, s16 x-bearing, u8 width/8, u8 flags}` then `w*h` raw bytes (wall_extract.py:1-16, 28-41). Flags low nibble documented as `5` = raw 8bpp (wall_extract.py:9) | 8bpp index / 1bpp (B&W `.TLB`) | Pieces index ONE shared dungeon CLUT, not each set's item-0 palette (wall_extract.py:9-14; dungeon-view-wall.md:187-198). Wall CLUT window 32..68 per UAPALETT (hlib-format.md §2) | Whole-file: `cw_wallfile_load` -> `ua_open_art` (boot.c:3310-3349, open at 3339). Faithful per-set: `cw_setglib_load` -> `l33ac` (boot.c:12962-12988, call at 12981); name built at boot.c:3386-3390 (`8x8d{b,c}{digit}`) | **Yes** (design-first). Per-id: boot.c:86175-86213. Whole-library: l17e2 design probe at boot.c:85378-85392. Fallback path `ua_open_art` boot.c:3213 |
| A2 | Wall per-id override | `8x8db<d><nnn>.ctl` (e.g. `8x8db1008.ctl`), 8.3 `8x8d<d><nnn>.ctl` | one GLIB set file (leaf; the set itself, not a library) | the single set as a sub-GLIB | as A1 | as A1 | as A1 | l33ac override block, boot.c:86175-86213; 8.3 retry 86237-86261 | **Yes** (design probed first; a read-to-EOF success returns and skips the root) |
| A3 | Portrait / combat picture | `CPIC.CTL` (whole), `CPIC1<nnn>.ctl` (per-id) | per-id: leaf GLIB; whole: GLIB with magic-1 id table (CPIC is magic 1 per hlib-format.md §1a) | item per picture id | HLIB §3 header (`u16 h, u16 yoff, u16 xoff, u8 w/4, u8 method`) on DOS; GLIB equivalent is `{u16 rows, i16 xhot, i16 yhot, u8 stride=W/8, u8 flags}` (art_convert.py:28-48) | 8bpp (colour) ; 1bpp (B&W) | per-leaf colour table, `first_col`/`ncolors` window (hlib-format.md §2); pictures own CLUT 32..255 (event-pictures-wall.md:43-61) | `jt56("CPIC", ...)` (boot.c:35206-35230) -> `l33ac("CPIC1", id, 3, 15)` (boot.c:35216-35226); other callers 35181, 43634, 51303, 83073, 88608 | **Yes** for per-id (A2 path, same `l33ac`) and whole-file via l17e2 (boot.c:85378). Per-id design art is the ADR-0011 "open, unverified" item (decisions.md:581-584); by reading the binder it is probed first, so the open question is now answered **for the binder path** (see §3) |
| A4 | Big picture (event / backdrop) | `BIGPIC.CTL`, per-id `bigpi{c,x}<d><nnn>.ctl` (letter by id band: `c` for id<248, `x` otherwise; art_convert.py:955-1000) | GLIB, per-id leaves | one leaf per picture id | GLIB 8-byte header, stride W/8 (art_convert.py:28-48) | 8bpp / 1bpp | palette commit `l3eea`->`jt993`->`l3f3c` installs CLUT range (event-pictures-wall.md:28-61). Range 32..255 | `l579e` (JT[43]) per event-pictures-wall.md:149; the literal `"bigpi%c%d"` is not in `boot.c` by grep (name comes from the STRS pool; `ua_strs_at`) | **Not traced** at the open site. It loads per id; if it goes through `l33ac`, it inherits A2 design-first. Assumption: yes |
| A5 | Picture families `PIC` / `SPRIT` | `PIC{A-F}1<nnn>.ctl` (letter by id band A<76, B<138, C<164, D<193, E<227, F), `SPRIT<d><nnn>` / `sprit<nnnn>.ctl` (art_convert.py:1000-1010) | per-id leaf GLIB | one leaf per id | as A3 | 8bpp / 1bpp | as A3 (pictures 32..255) | PIC: `boot.c:96607-96620` (`jt488("PIC%c1", letter)` -> `l33ac(name, idb, 0, 0, ...)`). SPRIT: `l541a` at boot.c:88659 and 96752 (l541a body **not traced** in this pass) | PIC: **Yes** (via `l33ac`). SPRIT: **not traced** |
| A6 | Backdrop (3D view) | `BACK.CTL` (colour), `BACK.TLB` (B&W), per-id `back<g><nnn>` (identity name, art_convert.py:1000-1010) | GLIB (whole) | backdrop image + palette window 144..175 (hlib-format.md §2 `BACK leaves store first_col=144, ncolors=32`) | GLIB 8-byte; engine treats BACK as 88x88 (boot.c:3753) | 8bpp / 1bpp | window 144..175 (BACK_PAL_BASE) | `load_backdrop` `ua_open_art("\010BACK.CTL")` boot.c:13322; B&W `"\010BACK.TLB"` boot.c:13449 | **Yes** (`ua_open_art`, boot.c:3213). Per-id BACK path not traced |
| A7 | Dungeon combat map | `DUNGCOM1` (name passed to binder), per-id `DUNGCOM1<nnn>`-style via `l33ac` | GLIB | `jt110(&handle,0,0,1,"DUNGCOM1")` -> `l33ac("DUNGCOM1", 1, 0, 0, ...)` (boot.c:36181-36258) | GLIB 8-byte | 8bpp / 1bpp | UI/combat palette (**not traced** beyond the call) | l33ac boot.c:86102 via jt110 boot.c:36258 | **Yes** for per-id (A2 path). Whole-file: via l17e2 (assumption) |
| A8 | UI chrome (ALWAYS, FRAME, GEN, MENU) | `ALWAYS.CTL`, `FRAME.CTL`, `GEN.CTL`, `MENU.CTL` | GLIB, whole-file (leaf) | glyph items (ALWAYS: buttons; FRAME: 3 plates + surround pieces, boot.c:5739) | GLIB 8-byte | 8bpp | ALWAYS 0..15, FRAME/GEN 16..31 (hlib-format.md §2) | ALWAYS: `jt997("ALWAYS")` boot.c:16673 (-> jt1014 -> jt987 -> l17e2). FRAME: `jt997("FRAME")` boot.c:16647, `ua_open_art("\011FRAME.CTL")` boot.c:29930. MENU: `ua_open_art` boot.c:16693, 29903. GEN: boot.c:29964 | **Yes** (ua_open_art, or l17e2 probe for jt997 names). The `jt997` route depends on `jt419` keeping an existing `.CTL` extension (assumption, not read) |
| A9 | Title | `TITLE.CTL` / `TITLE.TLB` | GLIB whole-file | single 320x200 picture (dax-format §4a shape) | GLIB 8-byte | 8bpp / 1bpp | full-range CLUT (not traced) | boot.c:30302 `ua_open_art` | **Yes** (ua_open_art) |
| A10 | Combat body / head | `CBODY` (whole, via jt56 `CBODYS` name), `CHEAD` | GLIB, whole-file | body icons (boot.c:7063 notes "larger CBODY monster icons") | GLIB 8-byte | 8bpp / 1bpp | sub 15 vs 0 (`jt56` lines 35206-35258) | `jt56("CBODYS")` boot.c:35266, 43566 -> `jt482` strips the trailing `S` (boot.c:35206-35210) -> `l33ac("CBODY", -1, 1, 0)` plain-name branch (boot.c:35240-35246) | **Yes** via the plain-name `l33ac` -> `jt997` -> `jt987` -> `l17e2` probe (assumption on `jt419`). The CHEAD branch was not traced to the end (`jt482` on a 5-char name looks suspicious) |
| A11 | Font / glyph | no font library name found in `boot.c` by grep for FONT | not traced | not traced | not traced | not traced | not traced | not traced | not traced |
| A12 | Items | `ITEM.DAT` / `ITEMS.DAT` (255 x 18-byte records, geo-format; boot.c:99925 per T4.1) | DAT, not art. Read by `jt987` group 49 | records | n/a | n/a | n/a | boot.c:99927-99932 per T4.1 | **Not traced** (not an art class in this pass) |
| A13 | Icon (`ICON`) | no `ICON` library literal in `src/engine` (grep) | n/a | n/a | n/a | n/a | n/a | n/a | No FRUA icon library found. Combat icons ride `CPIC`/`COMSPR` (jt56 kind 49, boot.c:35216-35222) |

Notes on the table:
- **Container identity.** Every library the engine opens is `GLIB` at runtime (`l37aa` checks `GLIB` magic at +0, boot.c:8859-8884; jt1014 checks `0x474C4942`, boot.c:86061-86080). A `GLIB-of-GLIBs` is a master whose items are self-contained GLIB sets; the sets' own pointers are relative to the set start (glib-format.md §1, hlib-format.md §1b).
- **Header conflict, not resolved.** `wall_extract.py` documents the piece flag low nibble as `5` (raw 8bpp). `art_convert.py:43-47` says the low nibble is the drawing method (16, 17, 18, 21, 23, 25). These two documents disagree on what the low nibble means. Not resolved here.
- **Per-id wall key and file content** (source: the per-id mode notes in `tools/gfx_glib_writer.py`, which cite boot.c:86200-86225). The per-id key is the wall id 1..16, not the DC-local set index. `cw_load_slot` maps DC set s to id s+9 (boot.c:13001; `wallset_for_id`, boot.c:13591-13598: ids 1..9 are DB sets, ids 10..16 are DC sets N-9). The long name is `8x8d<bank><digit><id:%03d>.ctl`, bank `b` for ids 1..9 and `c` for 10..16 (boot.c:86175-86177). The 8.3 spelling `8x8d<digit><id:%03d>.ctl` is the clip the retry uses (boot.c:86237-86242). The writer emits only the 8.3 name, because a long name would be clipped by GEMDOS and cannot be the file the retry finds on a real FAT volume. A per-id file holds a single set GLIB (tag TILE, entry 0 the palette, entries 1.. the pieces), not a library wrapper (boot.c:86200-86221, 12981-12988). Single-set content is inferred from source and was not run in an emulator.
- **Piece count: 47 pieces plus the palette.** The writer's count note says the observed sets carry 48 entries (item-0 palette + 47 pieces). That matches `CW_NPIECE 48` (boot.c:12415), which counts the palette slot on this reading. The comment on that line says "pieces per set", so the count reading is the writer's, not the engine comment's.
- **Stride.** HLIB stride is `W/4` (Mode-X plane stride); GLIB is `W/8` (art_convert.py:28-48). A converter targeting GLIB must write `W/8`.

---

## 2. PoR class to FRUA library mapping

PoR source facts: `docs/dax-format.md` (EGA, 16 fixed colours, high nibble first, 2 px per byte,
palette not in file, dax-format.md:67-72, 156-175), `docs/por-frua-target-mapping.md` §3-4
(8x8 4bpp tile, 32 bytes, 11x11 view, 70 tiles per block, palette assumed IBM EGA, T4.1 §4),
`docs/dax-format.md` §4a (17-byte standard frame) and §4c (complex PIC/SPRIT header UNSOLVED).

| PoR class (DAX) | PoR geometry (as documented) | FRUA target (design-side) | Dimension / depth compatibility | Gap |
|---|---|---|---|---|
| `8X8D1-8` + `WALLDEF1-8` | 8x8, 4bpp chunky, 32 bytes/tile, 70 tiles per block (T4.1 §4, dax-format §4b) | `8X8DB.CTL` / `8X8DC.CTL` sets, 48 pieces per set (A1) | PoR tile 64 px = 64 bytes at 8bpp (2x the 32-byte packed size). FRUA pieces are NOT 8x8: 16x56 wedges, 56x56 walls, door piece (dungeon-view-wall.md:182-186; boot.c:13029). A 1:1 tile-to-piece map does not exist (T4.1 §7, Option B blocker 1) | Piece model, palette (A1 shared CLUT), binding rule, and writer (no tool writes a wall library: por-wall-art-delivery.md §3.4). Not solved. |
| `PIC1-8` | 17-byte frame (simple) or the complex header with `width_div8 == 0` (dax-format §4c, UNSOLVED) | `PIC{A-F}1<nnn>.ctl` per id (A5) | PoR simple frame 4bpp, 2 px/byte; FRUA 8bpp, 1 byte/px. Simple PoR frame of `w x h` becomes `w*h` bytes in FRUA (2x the payload) | Complex-header decode unsolved on the PoR side (dax-format §4c). Palette: PoR EGA, FRUA pictures 32..255 (A5) |
| `CPIC1-8` | as PIC (complex, same unsolved header family; dax-format §4c) | `CPIC1<nnn>.ctl` per id (A3) and whole `CPIC.CTL` | same 2x payload; `CPIC` is magic-1 leaf (id table at ptr[0], colour table at ptr[1]) (hlib-format.md §1a) | Whole-library vs per-id choice; PoR leaf -> GLIB leaf writer not present in `tools/` |
| `FINAL5`, `TITLE` | TITLE standard 320x200 (dax-format §4a table: TITLE_001 (200,40) 320x200) | `TITLE.CTL` (A9) | 320x200 at 8bpp = 64,000 bytes (vs 32,000 packed PoR). The engine allocates `NewPtr(200000)` for the title (boot.c:30306) so it fits | Palette: PoR EGA -> FRUA title CLUT (not traced) |
| `HEAD1-8`, `CHEAD` | combat head 24x10 (dax-format §4a: CHEAD_000 (10,3) 24x10) | `HEAD`/`CHEAD` per the jt56 CHEAD branch (A10) | small; 24x10 at 8bpp = 240 bytes | **HEAD library name not established.** The jt56 CHEAD branch was not traced to the end (A10). Treat as an open mapping |
| `BODY1-8`, `CBODY` | combat body icons (monster bodies) | `CBODY` whole (A10); `CBODYS` at call sites | not measured | Name chain via `jt482` not confirmed (A10) |
| `SPRIT1-8` | complex header (dax-format §4c: SPRIT1 `{3,0,0x5000,0x0700,...}`) | `SPRIT<d><nnn>` / `sprit<nnnn>.ctl` per id via `l541a` (A5) | unsolved header on PoR side | `l541a` not traced (A5) |
| `COMSPR` | combat sprites | `COMSPR` (jt56 kind 49, boot.c:35218-35220) | not traced | no PoR decode for COMSPR in these docs |
| `ICON`, `SQRPACI`, `BACPAC` | not documented in the PoR docs read | no FRUA `ICON` library (A13). Backdrops go to `BACK.CTL` (A6) for `BACPAC` only by analogy | not traced | **No FRUA target found for ICON or SQRPACI.** BACPAC -> BACK is an assumption (BACK = 88x88 backdrop, boot.c:3753) |
| `ITEM1-8` | item records (not art) | `ITEM.DAT` / `ITEMS.DAT` (A12) | n/a | item icons: no FRUA art class identified |
| `DUNGCOM`, `WILDCOM`, `RANDCOM` | dungeon/wilderness/random combat maps | `DUNGCOM1` via `l33ac` (A7). WILDCOM/RANDCOM: no FRUA literal found | `DUNGCOM1` is 8bpp GLIB | WILDCOM and RANDCOM: **not traced** |

Portrait and icon findings (CPIC, CBODY, HEAD, CHEAD, BODY, ICON, SQRPACI, BACPAC, RANDCOM, FINAL5, item text)
are summarised in `docs/gfx-frua-portrait-targets.md`: section 1 (one row per PoR class), section 2 (what a module
can carry) and section 3 (classes with no FRUA slot).

Palette summary (for G6): PoR is 16 fixed EGA colours (dax-format.md:156-175). FRUA colour is 8bpp
indexed with per-class CLUT windows: ALWAYS 0-15, FRAME/GEN 16-31, walls 32-68, combat sprites 64-95,
backdrops 144-175, sprites about 176-255, pictures 32-255 (hlib-format.md §2, UAPALETT). A converter
must remap PoR 0..15 into the target class's window and must not write outside it, or it clobbers the
FRAME chrome band (event-pictures-wall.md:66-77).

---

## 3. T4.1 Q1 / U7: does a partial design library fall back per set?

**Question.** A design carries only some wall sets in `8X8DB.CTL`. Does the engine fall back per set to
the root library, or does a partial library blank the others?

**Answer (from source).** It **does not fall back to the root for the omitted sets**. The sets the
design file contains load normally from the design. Only the sets the design file omits are blank.
The other sets are not blanked. This holds for a design whole-file `8X8DB.CTL`. The per-set fallback
that does exist applies to **per-id override files**, not to a partial whole-file library.

Evidence, in the order the code runs for one wall set id `N` (set `id` from `wallset_for_id`,
boot.c:13591-13598: ids 1..9 -> DB set N, ids 10..16 -> DC set N-9):

1. **Per-id override first.** `l33ac` builds `<design>:8x8db<d><N:03>.ctl` (boot.c:86175-86177) and
   the key check `jt464(namebuf)` (boot.c:86180). If it opens and `jt460` reads to EOF, the binder
   **returns** (boot.c:86210-86221). Root is never consulted. If not, it tries the 8.3 spelling
   `<design>:8x8d<d><N:03>.ctl` (boot.c:86237-86259).
2. **Whole-library open through the design.** If neither per-id file exists, `l33ac` calls
   `jt987(kind, "8x8db.ctl", 0, jt104)` (boot.c:86291). `jt987` calls `l17e2` (boot.c:85485).
3. **`l17e2` probes the design before the root.** For mode 0 and a `.ctl`/`.tlb` name, it opens
   `<design>:8x8db.ctl` first (boot.c:85378-85392). The root is opened **only if that open fails**:
   `if (refnum < 0) refnum = jt398(spec, ...)` (boot.c:85394-85395). So if the design ships a
   `8X8DB.CTL`, the root file is never opened for that load, whatever the design file contains.
4. **The callback decides per set.** `jt104` (boot.c:85741) looks up the set id in the file's directory
   with `jt1013` (boot.c:71821; `ent = {id u16, index u16}`). It tries `id`, then `id + 100*digit`
   (boot.c:85750-85754). If neither is in the design file it returns 0 (REJECT).
5. **Reject is retried, then given up.** `l17e2` treats a rejected callback as a failed attempt
   (boot.c:85400-85427 `retry`), retries the **same design-first open**, and returns 0 after the
   attempts are used up (attempts set at boot.c:85357; return 0 near boot.c:85456). The root is still not tried. `jt987` then shows the
   cold disk-retry dialog for up to `JT987_MAX_ROUNDS = 3` rounds and returns 0 (boot.c:85458-85500,
   constants at 85474-85475; the dialog body is at jt1152, boot.c:27893).

**What the root fallback does do.** The root is used only when the design does **not** ship the file
at all (step 3, `refnum < 0`), or for a per-id file that is absent while the design ships no whole
library. So:

| Design ships | Set in design | Set not in design | Result for omitted set |
|---|---|---|---|
| per-id file for set N only, no `8X8DB.CTL` | yes (per-id, step 1) | n/a | other sets come from root `8X8DB.CTL` (step 2/3 with root) |
| whole `8X8DB.CTL` with sets 1..4 | sets 1..4 load from design | sets 5..9 | **blank**, root NOT consulted (steps 3-5) |
| whole `8X8DB.CTL` with sets 1..4 **and** per-id `8x8db1006.ctl` | sets 1..4 from design; set 6 from per-id file | sets 5, 7..9 | set 6 from design per-id; 5, 7..9 blank |

So a partial **whole-file** library blanks only the omitted sets. It does not blank the sets it does
contain, and it does not hand the omitted sets to the root. Per-set mixing is possible only with
per-id files.

**Caveats, and what was not determined statically.**
- **The failure return is not fully traced.** `l33ac` sets the binder slot `slot[0] = i+2`
  (boot.c:86144-86145) before the load, and it does not unbind on failure. `cw_setglib_load` then
  returns `jt468(group)` (boot.c:12981-12988). Whether that is 0 or a stale pool base for a group whose
  load failed was not traced. Either way, the root is not reached:
  - If it returns non-zero, `cw_load_slot` reads an empty or stale pool group (boot.c:13010-13022).
    This is a possible garbage-art case that the static read cannot settle.
  - If it returns 0, `cw_load_slot` runs `cw_wallfile_load` (boot.c:13013-13024). That calls
    `ua_open_art` (boot.c:3339), which opens the design file first (boot.c:3228), and then `l37aa`
    returns 0 for the missing set (boot.c:8870-8875).
- **Cache key (not traced to the end).** `l33ac` checks `jt464(namebuf)` **before** the design override
  (boot.c:86180). `jt464` creates the record before the load and does not remove it on failure
  (boot.c:85870-85889). So a per-id name that once missed may be treated as already present for the
  rest of the session. Whether a design switch flushes that cache was not traced (`jt465`/`jt461` not
  read).
- **Resident fallback buffer is size-capped.** The whole-file fallback reads `CW_FILEBUF_SZ = 327,680`
  bytes (boot.c:3168, 3341-3342). A design `8X8DB.CTL` larger than that is truncated on this path only.
  The PoR-converted 8x8db is 296,922 bytes (decisions.md:576-578), so it fits.
- **Dialog wait.** The omitted-set case enters the disk-retry dialog path (step 5). The bounded wait is
  documented at boot.c:85458-85475. A real-hardware test of an omitted set is therefore slow, not hung.

**Status of T4.1 Q1 / U7.** Answered from source: **no per-set root fallback for a partial whole-file
design library; omitted sets blank; present sets load.** The one thing this static read cannot settle is
what the pool holds for a failed group (the `jt468` return, caveat 1). A runtime test with a design
`8X8DB.CTL` holding sets 1..4 would settle it. That test needs a build and an emulator, so it is out of
scope here.

---

## 4. Pool and capacity limits that apply

From `src/engine/boot.c` and `docs/decisions.md` ADR-0011 (decisions.md:571-584).

| Limit | Value | Source |
|---|---|---|
| FC pool, Mac-faithful | 450 K (`450K` pool), "stage 4" | boot.c:3172-3173, 3321-3322 |
| Wall libraries, base | `8X8DB` about 296,414 B; `8X8DC` about 231,434 B; together 528 K, over the 450 K pool by themselves | boot.c:3321-3323; decisions.md:576-578 |
| PoR-converted 8X8DB | 296,922 B (larger than base 296,414 B) | decisions.md:576-578 |
| FC group table | 48 groups (`g_a5_9306 >= 48` -> compaction `l11ca`, else fatal "FCSetup: too many file groups") | boot.c:85871-85875 |
| Binder slots (`-18468`) | 10 slots of 6 bytes; overflow falls through to slot 10 = group 12 (documented as "never happens on the Mac") | boot.c:86119-86131 |
| Wall groups | 3 (`CW_SLOTS = 3`, one per Wall1..3) | boot.c:12416 |
| Per-set cost | about 24-38 K per group (about 34 K each); three groups about 100 K instead of 528 K | boot.c:12955-12957, 3328 |
| Per-item load | `jt104` loads only the requested item (set or picture) into the group, not the whole file | boot.c:85750-85784 (jt1016 call at 85775) |
| Resident fallback buffer | 327,680 B, lazily allocated, not pool memory | boot.c:3168, 3332-3336 |
| Event bigpic | about 165 KB per event/backdrop bigpic | boot.c:2552-2556 |
| Mono (B&W) synthesis | 41-53 s per wall master on ST at install time; never on the fly | decisions.md ADR-0014 (680-719) |
| ADR-0011 warning | a design library may be bigger than base; "two wall files cannot coexist in the Mac-sized 450 K budget" | decisions.md:576-579 |

Practical reading: a design's per-set override costs only that set's size in the pool. A whole-file
design `8X8DB.CTL` costs nothing in the pool up front, because each set is loaded by item (`jt104`),
but the file is re-opened for each set. A design that ships both DB and DC whole-file libraries sits at
the edge of the pool, as ADR-0011 warns.

---

## 5. Assumptions and not-traced items (summary)

- **Assumption:** `jt419(buf, "CTL"/"TLB", 1)` and `jt419(buf, "GLB", 0)` keep an existing `.CTL`/`.TLB`
  extension (used by `jt997`/`jt1014` for ALWAYS, FRAME, CBODY). Not read.
- **Assumption:** `BIGPIC` whole and per-id go through `l33ac` (A4). The `l579e` open site was not read
  past the STRS name.
- **Not traced:** `l541a` body (SPRIT, A5); `jt468` return for a failed group (section 3, caveat 1);
  `jt465`/`jt461` cache flush on design switch; `CHEAD` branch of `jt56` (A10); fonts (A11); ITEM icon
  art (A12); WILDCOM / RANDCOM (section 2).
- **Conflict:** wall piece flag low nibble (wall_extract.py:9 vs art_convert.py:43-47).
- **Not in source:** no `ICON` library and no `HEAD` library literal found by grep in `src/engine/`.
- The PoR palette is "assumed IBM EGA" (T4.1 §4; por-coverage-matrix). Not verified here.
- GoldBox files were read only. Nothing under `C:\Modding\GoldBox` or `G:\Games\` was written.

---

## 6. For converter authors (what a `NAME.DSN` can carry)

1. Whole-file override: `NAME.DSN/<NAME>.CTL` (GLIB, big-endian). Any class in A1, A4-A9 can be
   overridden this way. Whole-library overrides hide every set/picture the file omits (section 3).
2. Per-id override: `NAME.DSN/<base><digit><id:03>.ctl` (or the 8.3 `<base4><digit><id:03>.ctl`) for
   A2 wall sets, A3 CPIC, A5 PIC, A7 DUNGCOM1, A4 bigpics. This is the only route that gives per-set
   fallback to the root. Use it if a design should replace some sets and keep the root for the rest.
3. Write GLIB, not HLIB. Stride `W/8`. Colour tables big-endian in the same field layout as DOS
   (glib-format.md §4). An HLIB `.TLB` in a design converts on first touch but costs time (ADR-0014).
4. For walls, the piece model is FRUA's (48 mixed-shape pieces per set), not PoR's 8x8 tile. Per-set
   tile art is not a drop-in (section 2).
5. Keep to the pool budget in section 4. A design `8X8DB.CTL` at PoR size is fine; a design that also
   carries `8X8DC.CTL` at base size is at the pool edge.
