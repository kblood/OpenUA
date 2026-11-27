# FRUA picture classes: what a PoR module can carry for portraits, icons and combat backdrops (TASK G3b)

**Status: read-only static study, 2026-11-24. Records no port result. `playable: false`, `tier_c: not-run`.**

Scope: how the FRUA/OpenUA engine names and loads portrait, body, icon, sprite, combat-background and
title pictures, and which of them a design folder (`<NAME>.DSN/`, ADR-0011) can carry. Companion to
`docs/gfx-frua-target-formats.md` (G3, the container and design-first rules). This note adds the
per-class name chains and the classes that have no FRUA slot.

Method: Grep and Read over `src/engine/boot.c`, `src/engine/a5_scalars.c`, `src/engine/str.c`,
`tools/art_convert.py` (naming and mono-family tables), `tools/dsn.py`, `docs/item-names.md`,
`docs/dax-format.md`, `docs/gfx-extraction-inventory.md`, `docs/gfx-picture-decode-check.md`.
Nothing was built, run, or written except this file. `C:\Modding\GoldBox` and `G:\Games` were not
touched. The `frua-reference` MCP server was not reachable this session (CONNECTION_CLOSED); it was not
needed for a static source read.

**Not available for this study:** the STRS string pool. `ua_strs_at(off)` (str.c:78) reads the
application's `STRS` resource, and `data/work/UnlimitedAdventures.rfork` is absent from this checkout.
Every string below is taken from the call-site comment that names it (for example
`/* "CPIC" */` at boot.c:35216), not from the pool bytes. Where a name depends on a runtime value,
that is stated.

---

## 0. The naming machinery (read first)

Every family below goes through one of three paths. The path decides whether a design can override it.

1. **Binder `l33ac`** (boot.c:86102-86292, called through the `jt110` wrapper at boot.c:36186-36191).
   Its name rule is strict: if the last character of the requested name is a digit `d`, the name is
   split into a base (`name` minus that digit) and a numeric id `kindB`:
   - per-id file: `<base><d><kindB:%03d>.ctl` (or `.tlb` in B&W), built at boot.c:86175-86177;
   - whole library: `<base>.ctl` (or `.tlb`), built at boot.c:86177 and loaded at boot.c:86291 as
     `jt987(kind, fullname, 0, jt104)`;
   - the design per-id override is opened first (boot.c:86210-86221), then the DOS 8.3 spelling
     `%.4s%d%03d` (boot.c:86240-86241), then the base library. A design per-id file that reads to EOF
     returns and skips the root.
   If the last character is **not** a digit, `l33ac` takes the plain-name branch (boot.c:86152) and calls
   `jt997` (boot.c:86084-86093). That builds `<name>.CTL` (or `.TLB`) at boot.c:86090 and hands off to
   `jt1014` (boot.c:86061-86080), which calls `jt987(kind, buf, 0, jt972)` (boot.c:86071). **The plain
   branch has a whole-file open only. No per-id file is ever probed for a plain name.**
2. **Direct whole-file open** `ua_open_art` (boot.c:3213-3308): used for `TITLE`, `BACK`, `MENU`, `FRAME`.
3. **Pool loader** `l17e2` (boot.c:85331). For mode 0 and a `.ctl`/`.tlb` name it probes
   `<design>:<name>` first and falls back to the root only when the design open fails
   (boot.c:85382-85395). The gate is `ua_ext_is(name,"ctl") || ua_ext_is(name,"tlb")`, so a `.DAT` name
   is not design-first on this path.

The format strings that build file names, with their lines:

| Format (C literal or STRS comment) | Where | Builds |
|---|---|---|
| `"%s%d%03d.ctl"` / `"%s%d%03d.tlb"` | boot.c:86175-86176 | per-id `<base><d><nnn>` |
| `"%s.ctl"` / `"%s.tlb"` | boot.c:86177 | whole `<base>` |
| `"%.4s%d%03d.ctl"` / `.tlb` | boot.c:86240-86241 | DOS 8.3 per-id |
| `"PIC%c1"` (0x736) | boot.c:96615 | PIC family, letter from id band |
| `"%s%s"` (0x73e) with type and `jt478(g_a5_byte(-23185))` | boot.c:96617, 96604 | SPRIT family (digit is the -23185 byte) |
| `"bigpi%c%d"` (0x752), letter `c` (id<248) or `x`, digit `g_a5_byte(-23185)` | boot.c:96491-96495 | BIGPIC per-id |
| `"CPIC1%03d.tlb"` / `"CPIC1%03d.ctl"` (0x2e8e / 0x2e9c) | boot.c:90038, 90045 | CPIC names for a dialog preview |
| `"CPIC1%03d.tlb"` (0x2ee4), `"PIC%c1%03d.tlb"` (0x2ec6), `"SPRI0%03d.tlb"`, `"BIGP0%03d.tlb"` | boot.c:88434-88470 (`l419e`, purge) | the same families, DOS spellings |
| `"%s%03d.dat"` (`GEO`) | boot.c:22990 | not art |

The `-23185` digit byte is read at boot.c:96495, 96604 and 96491-96495 and is **not assigned anywhere
that a grep for `g_a5_byte(-23185) =` finds**. So the SPRIT and BIGPIC digit is a runtime value whose
setter was not traced. Its value decides whether the SPRIT name is `SPRIT<d><nnn>` or the plain `SPRIT`.

---

## 1. Table: one row per PoR class

Column key. **(a) carrier**: the FRUA library or per-id file that can hold the class. **(b) name**:
the name the engine probes, with file:line. **(c) dims/depth**: what the engine asserts (source), and
what the mono converter table in `tools/art_convert.py` records for the DOS source. **(d) design-first**:
does a design folder override it, and by which path.

Depth: colour build reads `.CTL` (8bpp GLIB); B&W build reads `.TLB` (1bpp). The switch is `jt1200()==3`
(boot.c:86090, 86175). ADR-0011 applies to all rows.

| PoR class | (a) FRUA carrier | (b) engine name (file:line) | (c) dims / depth | (d) design-first |
|---|---|---|---|---|
| **HEAD1-8** (face portrait) | **NONE.** No FRUA library. | **NOT FOUND.** No `"HEAD"` literal in `src/engine`. The only `HEAD` text is a debug string (boot.c:60611). | not applicable | not applicable |
| **CHEAD** (combat head icon) | none in use. The `jt56` CH branch exists but no caller passes a CH name. | No call site. `jt56` strips the last character of a `CH*`/`CB*` name (boot.c:35214). Only callers: `"CPIC"` (boot.c:35181, 43634, 51303, 51440, 83073, 88608) and `"CBODYS"` (boot.c:35266, 43566). **If a caller passed `"CHEAD"` (5 chars), `jt482(name,1,4)` would yield `"CHEA"`, not `"CHEAD"` (boot.c:35214, 53959-53971).** A caller would need `"CHEADS"`, which stripped gives `"CHEAD"` and then the plain name `CHEAD.CTL` (boot.c:35238-35239). No such caller exists. | not applicable | Would be plain-name whole-file only (`jt997`, boot.c:86090) if a caller were added. Not in use. |
| **BODY1-8** (body picture) | **NONE by that name.** The FRUA body picture is `CBODY`. | **NOT FOUND.** No `"BODY"` literal. `BODYTEST` at boot.c:98097 is a test-only name. | not applicable | not applicable |
| **CBODY** (combat/party body icon) | `CBODY.CTL` / `CBODY.TLB`, **whole library only** | `jt56("CBODYS")` (boot.c:35266 via `jt593`, and 43566 via `l03d2`) strips the trailing `S` (boot.c:35214) to `CBODY`. The non-CPIC branch calls `l33ac("CBODY",-1,1,0)` (boot.c:35239). That is the plain branch: `jt997` builds `CBODY.CTL` (86090), then `jt1014` -> `jt987` -> `l17e2`. The item index is `a = rec[188]` (composite body index 0..127) with the second half at `a+128`, and the two blits go to slots `b` and `b+38` (boot.c:35240-35249, rec[188]/[189] from 43566 and 35266). | Item 0 is a `u16` composite-index table (art_convert.py:544-556, "TYPE-128 TABLE (CBODY/COMSPR item 0)"). Pixel size is from the leaf header; the engine derives cell metrics at run time (jt53, boot.c:76399-76417, which divides the bounds by 12, or by 10 at depth 3). DOS mono family `cbod` is 24x24 -> 32x32 (art_convert.py:809). Colour 8bpp (`.CTL`), B&W 1bpp (`.TLB`). | **YES, whole-file only.** The plain-name branch has no per-id probe. Design `CBODY.CTL` is probed first by `l17e2` (boot.c:85382-85392). Not traced: what happens to items the design file omits (the `jt972` callback is not read). Assumption: `jt419` keeps `.CTL` (boot.c:86090). |
| **CPIC1-8** (monster/NPC picture; the engine's "portrait") | `CPIC1<nnn>.ctl` per id, and `CPIC.CTL` whole | `jt56("CPIC", a, b)` -> numbered `l33ac("CPIC1", a, 3, sub)` (boot.c:35227-35230). Per-id name `CPIC1<a:%03d>.ctl` (boot.c:86175-86177). `a` is the picture id: monster code (boot.c:35181, 43634 with `m[181]`), NPC id (51440), or `type2` (51303). Whole name `CPIC.ctl` (boot.c:86177, loaded at 86291). 8.3 `CPIC1<nnn>` form at boot.c:86240. | Items: pieces `b` and `b+38` of the -27866 overlay group (boot.c:35231-35235). Colour 8bpp. DOS mono family `cpic` 24x24 -> 32x32 (art_convert.py:804, comment at 774). | **YES, per-id and whole.** Per-id is probed first (boot.c:86180-86221), then the 8.3 spelling (86240), then the root. Whole is design-first via `l17e2` (85382). |
| **PIC1-8** (event picture; not a portrait) | `PIC<A-F>1<nnn>.ctl` per id, and `PIC<A-F>1.ctl` whole | `l541a("PIC",...)`: letter from the id band `A<76, B<138, C<164, D<193, E<227, F` (boot.c:96606-96614), name `"PIC%c1"` (boot.c:96615), then `l33ac(name, id, 0, 0)` (boot.c:96619). Per-id `PIC<L>1<id:%03d>.ctl`. | Colour 8bpp. DOS mono family `pic` is 88x88 -> 176x176 (art_convert.py:774, 803). Palette range 32..255 (`l3f3c(32,255)`, boot.c:96622). | **YES, per-id and whole** (through `l33ac`). |
| **SPRIT1-8** (sprite) | `SPRIT<d><nnn>.ctl` per id (formula only) | `l541a` with a non-PIC type: name `jt488("%s%s", "SPRIT", jt478(g_a5_byte(-23185)))` (boot.c:96617, 96604), then `l33ac(name, id, 0, 0)` (96619). With digit `d` the per-id is `SPRIT<d><nnn>.ctl` (boot.c:86175-86177; art_convert.py:967). **If the -23185 digit yields an empty string, the name is the plain `SPRIT` and takes the whole-file branch.** Caller: the monster 3D preview `l541a("SPRIT", spr, ...)` (boot.c:88659). | The -23185 digit value and its setter were not traced. DOS mono family `spri` uses 4/3 scale (art_convert.py:805). | **YES in form**, because the name goes through `l33ac`. The live name depends on the untraced -23185 value. |
| **COMSPR** (combat sprite sheet) | `COMSPR.CTL` (whole) | `l33ac("COMSPR", -1, 1, 0, &comspr)` at boot.c:100102 (combat init). Plain name, so `jt997` builds `COMSPR.CTL` (86090). Items used: 0..22 mapped to slots 15..37 (`jt111(comspr, i-15, ...)`), and 128..150 mapped to slots 53..75 (`jt111(comspr, i+113, ...)`, boot.c:100103-100109). `jt56` kind 49 (boot.c:35218). | Colour 8bpp. DOS mono family `coms` 24x24 -> 32x32 (art_convert.py:810). Item 0 is the TYPE-128 table, same as CBODY. | **YES, whole-file only** (plain name). No per-id probe. |
| **ICON** (small icon) | **NONE.** No `ICON` library. | **NOT FOUND.** No `"ICON"` literal in `src/engine`. The char-gen body-icon grid is DUNGCOM1 (boot.c:36181, 36258; see DUNGCOM row). The 20-item icon+name grid draws text only: `jt28` + `jt1089` with `"%s"` (boot.c:83745-83760). It loads no item art. | not applicable | not applicable |
| **SQRPACI** | **NONE.** | **NOT FOUND** in `src/engine`. PoR side: DOS file not found (`docs/gfx-extraction-inventory.md:47`). | not applicable | not applicable |
| **BACPAC** (backdrop tiles) | **NONE.** `BACK.CTL` is the nearest FRUA class, by analogy only. | **NOT FOUND** in `src/engine` for BACPAC. The FRUA backdrop names are `BACK.CTL` (boot.c:13322, whole, via `ua_open_art`), `back1<id>` per id (boot.c:3731, `l6ea2`), and `back2<n>` for area-map icons (boot.c:74962, `l7490`). BACK is 88x88 8bpp (boot.c:13266-13267). PoR BACPAC decodes only as a tileset (`docs/gfx-picture-decode-check.md:31`). | BACK: 88x88, 8bpp colour, 1bpp B&W (art_convert.py:802 `back` pack family). | `BACK.CTL` whole: YES (`ua_open_art`, boot.c:3213-3308). `back1<id>` per id: YES through `l33ac`. BACPAC itself: no slot. |
| **DUNGCOM** (dungeon combat tiles; also the char-gen icon grid) | `DUNGCOM1<nnn>.ctl` per id, and `DUNGCOM.CTL` whole | `jt110(&handle,0,0,1,"DUNGCOM1")` in `l09dc` (boot.c:36258) -> `l33ac("DUNGCOM1",1,0,0)`. Per-id `DUNGCOM1001.ctl` (base `DUNGCOM`, digit 1, id 1) and whole `DUNGCOM.ctl`. Combat: `jt54("DungCom1", set, ...)` (boot.c:88571, 83067, 88791, 89934), which calls `l33ac(name, set, 0, 0)` (boot.c:100181-100185), so per-id `DungCom1<set:%03d>.ctl` and whole `DungCom.ctl`. Comment: the 7x7 grid is "all 49 shapes" (boot.c:36181-36183). | 8bpp colour, 1bpp B&W. DOS mono `dung` 24x24 -> 32x32 (art_convert.py:807). Combat-only, never the 3D view (boot.c:16602-16604). | **YES, per-id and whole** through `l33ac`. |
| **WILDCOM** (wilderness combat tiles) | `WildCom1<id:%03d>.ctl` per id, and `WildCom.ctl` whole | `jt54("WildCom1", id, ...)` at boot.c:55846, 55860, 88786. Library id from `l3f24` (boot.c:55827): `ds[12]` in the dungeon walk, `ds[264]` overland, 1 by default. Whole file has ids 1..4 (boot.c:23080, 55823). | 8bpp colour, 1bpp B&W. DOS mono `wild` 24x24 -> 32x32 (art_convert.py:808). | **YES, per-id and whole.** |
| **RANDCOM** (random combat map) | **NONE.** | **NOT FOUND** in `src/engine`. PoR side: classified only (`tools/por_dax_catalog.py:104`). | not applicable | not applicable |
| **ITEM1-8** (item name text) | **NONE for text.** Names come from the application's name-word table, not from a design file. | Item names are composed from name-word indices at ITEM bytes `[1]`, `[2]`, `[3]` into the A5 `-13628` table, which points into the application's `STRS` pool (`docs/item-names.md`, "Built-in item name-word list"). The item records load as `ITEMS.DAT` via `jt987(49, "ITEMS.DAT")` (boot.c:100113). | not applicable (text) | `ITEMS.DAT` is a `.DAT` name, so it is outside the `l17e2` design-first gate (boot.c:85382). **Not traced** whether the design folder is probed for it by another route. Item icon art: **NOT FOUND**. |
| **TITLE** (title screens) | `TITLE.CTL` (whole, GLIB of 7 sets), `TITLE.TLB` (B&W) | Whole-file raw read: `ua_open_art("\011TITLE.CTL")` (boot.c:30302; 200000-byte buffer, 30306). The file is a GLIB of 7 sets: set 0 is the screen order, sets 1..6 are one screen each, item 0 of a set is its 256-entry RGB palette (boot.c:30159-30164). Training Hall portraits 2..6 go through the binder: `l19d4("title", i, 1, 1)` (boot.c:68576) -> `l33ac("title1", ...)`, per-id `title1<i:%03d>.ctl` (first load kind 1 at boot.c:68436; reload with `mode = i` at 68456), whole `title.ctl` (boot.c:86291). | Full screen 320x200 8bpp (dax-format.md §4a; boot.c:30306 buffer). Palette is set item 0. | **YES.** Whole file via `ua_open_art` (boot.c:3213-3308). Per-id `title1<nnn>` via `l33ac`. |
| **FINAL5** (ending picture) | **NONE.** | **NOT FOUND** in `src/engine` (no `FINAL` picture literal; the grep hits are prose). PoR side: 3 of 8 blocks unmatched and undecoded (`docs/gfx-picture-decode-check.md:30`). | not applicable | not applicable |

---

## 2. What a PoR -> FRUA module can carry today

Each item is a design-folder file the engine probes first (ADR-0011). Only the picture-class names that
go through `l33ac` or `ua_open_art` are listed. Names are from section 1.

- **Monster and NPC pictures, per id:** `CPIC1<nnn>.ctl` (boot.c:86175-86177; the picture id is the
  monster code or NPC id). Per-id, design-first, with an 8.3 fallback (boot.c:86240). This is the
  only true per-id portrait slot.
- **Monster and NPC pictures, whole:** `CPIC.CTL`. Hides every id the file omits.
- **Party body icons and dungeon bodies, whole:** `CBODY.CTL`. Item 0 must be the composite-index
  table (art_convert.py:544-556). Items are `rec[188]` and `rec[188]+128`. Whole-file only; no per-id.
- **Combat sprite sheet, whole:** `COMSPR.CTL` (items 0..22 and 128..150). Whole-file only.
- **Event pictures, per id or whole:** `PIC<A-F>1<nnn>.ctl` (boot.c:96606-96619). Not portraits.
- **Dungeon and wilderness combat tiles, per id or whole:** `DUNGCOM1<nnn>.ctl` / `DUNGCOM.CTL`
  (boot.c:36258, 86175-86177), `DungCom1<nnn>` (boot.c:88571), `WildCom1<nnn>` (boot.c:88786). The
  DUNGCOM1 library also carries the character-generation body-icon grid (boot.c:36181-36183).
- **Backdrop, whole:** `BACK.CTL` (88x88, boot.c:13322), and per-id `back1<id>` (boot.c:3731).
  Area-map icons: `back2<n>` (boot.c:74962).
- **Title screens and Training Hall portraits:** `TITLE.CTL` (7-set GLIB, boot.c:30159-30164) and
  per-id `title1<i>` (boot.c:68436, 68456). Sets 2..6 are the Training Hall portraits.
- **Sprites (conditional):** `SPRIT<d><nnn>.ctl` is design-first **in form**, but the digit `d` comes
  from the untraced -23185 byte (boot.c:96604), so its live name is not settled.

## 3. What cannot be carried (no FRUA slot)

- **HEAD1-8 (face portraits).** No library, no name literal (section 1, HEAD row). The FRUA portrait
  is the CPIC monster/NPC picture or the CBODY body icon, not a face.
- **CHEAD (combat head icon).** The `jt56` CH branch exists (boot.c:35214, 35238-35249), but no caller
  passes a CH name. Adding one would also need the `"CHEAD"` vs `"CHEADS"` spelling settled, since
  `"CHEAD"` strips to `"CHEA"`.
- **BODY1-8 (body picture, as a separate class).** No FRUA name. The body art in FRUA is `CBODY`.
- **ICON (small icon).** No library and no item-icon art load (boot.c:83745-83760 draws text only).
- **SQRPACI.** No FRUA class.
- **BACPAC.** No FRUA slot. `BACK.CTL` is an analogy only, and the PoR BACPAC decode is a tileset
  (`docs/gfx-picture-decode-check.md:31`).
- **RANDCOM.** No FRUA slot.
- **FINAL5.** No FRUA slot.
- **Item name text.** Names are composed from the application's name-word table (`docs/item-names.md`).
  A design folder cannot add new name words. The item records (`ITEMS.DAT`) carry only the indices.
  Item icon art has no slot.

## 4. Conflicts and untraced items

- **SPRIT digit.** The -23185 byte is read at boot.c:96495, 96604, and 96491-96495 (BIGPIC). Its setter
  was not found by grep for `g_a5_byte(-23185) =`. Until it is traced, the SPRIT and BIGPIC per-id
  names are a formula, not a fact.
- **CBODY and COMSPR whole-file items.** Their plain-name branch (boot.c:86152 -> `jt997` ->
  `jt1014`) uses the `jt972` callback, which was not read. So what happens to items a design
  `CBODY.CTL` omits is not established. The per-id-fallback result from G3 (section 3 of
  `docs/gfx-frua-target-formats.md`) is for `l33ac`'s numbered path and does not carry over.
- **`jt419` extension rule.** The plain-name path assumes `jt419(buf,"CTL",1)` keeps an existing
  `.CTL` extension (boot.c:86090). Not read. Inherited assumption from G3.
- **TITLE: two readers, one file.** `port_show_intro` reads `TITLE.CTL` raw (boot.c:30302). The binder
  reads it as a GLIB of sets (`title.ctl`, boot.c:68436-68456, 86291). Both are consistent with the
  30159-30164 comment, but the raw whole-file read has no set-level parse in view. Not resolved.
- **STRS pool absent.** Every string value comes from the call-site comment. The exact bytes of the
  pool, including `"CHEAD"`/`"HEAD"` if they exist there, were not read (the `.rfork` is absent).
- **Live `CBODYS` vs `CBODY` strip.** `jt482` is the only strip (boot.c:35214). The `"CBODYS"` string is
  the value from its comment (0x4c7a). Not confirmed against the pool bytes.
- **Not built, not run.** No emulator run confirms any row. The design-first answers are from the
  source reading of `l33ac` and `l17e2`.

## 5. Sources read (for re-checking)

- `src/engine/boot.c`: 3213-3308 (`ua_open_art`), 3728-3731 (`l6ea2`), 13266-13322 (`load_backdrop`),
  30159-30164 and 30302-30306 (TITLE), 35181-35266 (`jt592`, `jt56`, `jt593`), 36181-36258 (`jt110`,
  `l09dc`), 43559-43634 (`l03d2`), 51303, 51440, 55827 (`l3f24`), 55846-55860 (WildCom), 68399-68456
  (`l19d4`), 68576 (`jt919`), 74954-74962 (`l7490`), 76399-76417 (`jt53`), 83067-83076, 83745-83760
  (item grid), 85331-85395 (`l17e2`), 86061-86093 (`jt1014`, `jt997`), 86102-86292 (`l33ac`), 88434-88470
  (`l419e`), 88571, 88659, 88786-88791, 88608, 90038-90045, 96491-96495 (BIGPIC), 96573-96628 (`l541a`),
  100102-100116 (COMSPR init), 100113 (ITEMS.DAT), 100180-100185 (`jt54`).
- `src/engine/str.c:78-85` (`ua_strs_at`).
- `tools/art_convert.py`: 20-50 (GLIB/HLIB entry header), 544-556 (TYPE-128 table), 757-760 (8.3
  naming), 773-810 (`MONO_FAMILIES`), 940-1010 (`mac_name` STEM AUDIT table).
- `tools/dsn.py`: no portrait or icon class names; not used for the per-class rows.
- `docs/gfx-frua-target-formats.md` (G3), `docs/gfx-port-plan.md`, `docs/item-names.md`,
  `docs/dax-format.md` (CHEAD 24x10 at line 112), `docs/gfx-extraction-inventory.md` (lines 43-52,
  139-150), `docs/gfx-picture-decode-check.md` (lines 23-32), `docs/decisions.md` (ADR-0011 at 529-584).
