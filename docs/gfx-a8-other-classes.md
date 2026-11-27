# G-ART A8 (P8): the other picture classes: portraits, item icons, title and ending, sprites, combat backdrops

**Status: STATIC research, 2026-11-27. `playable: false`. No DOS run, no window, no install written.** Nothing committed.

Tools and tests: `tools/gfx_a8_strings.py` (read-only extraction of the art file-name formats from the FRUA executables) and `tests/test_gfx_a8_strings.py` (12 tests, 12 passed, the real-install test ran). Output (git-ignored): `data/work/gfx-a8/strings/strings.json`.

Labels: **OBSERVED** = seen in a DOSBox-X run recorded in an earlier note (named). **MEAS** = read from a file in this study (method given). **ASSUME** = a reading not checked. **HYPOTHESIS** = a prediction for a DOS test below.

---

## 0. Answer in brief

1. **Only three classes can appear in the converted module today, and they are already covered elsewhere:** combat monsters (CPIC: ORC and KOBOLD fights), the combat room (DUNGCOM), and the walls and backdrop (8X8D, BACK). The converted slice binds **no** event picture: the encounter and transition reports say picture 0 (`data/work/por-slice/run-corrected/encounters/encounter-events.json`, `transitions/transition-events.json`; recorded as 'picture = 0' in `docs/gfx-a4-inventory.md` section 3). No character or NPC from PoR is converted (the module carries only `GAME001.DAT` and `GEO*.DAT`).
2. **No FRUA string names HEAD, CHEAD, ICON, RANDCOM, SQRPACI, BACPAC or FINAL5** (MEAS, `tools/gfx_a8_strings.py`, 0 hits in every printable run of CKIT.EXE, INSTALL.EXE and SOUND.EXE). A name the executable never builds has no FRUA reader, so those classes have **no FRUA slot** (HYPOTHESIS that no code path builds them from pieces; the strings are the evidence).
3. **Item icons have no FRUA slot.** FRUA's item names are text (`ITEMS.DAT`, name-word table); `boot.c:83745-83760` draws text only.
4. **The best new portrait route is the event picture, not a portrait library.** A PoR character portrait is a HEAD (88x40) over a BODY (88x48) (MEAS, below): together 88x88, the FRUA PIC size. A design-local per-id `PIC` file already works in DOS (OBSERVED, A4h W2). This is a HYPOTHESIS for what PoR shows, because no converted event binds HEAD in the repo.
5. **DOS combat backdrop (DUNGCOM) is the highest-visibility new class:** it is on screen in both converted fights. Its tiles are an exact-size match (25 tiles of 24x24), and its palette is root-only (OBSERVED, A4e). The per-id design route is untested.
6. **The DOS design rule, as observed so far (4 observations, labelled HYPOTHESIS as a rule):** DOS reads per-id `<NAME><digits>.TLB` files from the design folder, and reads whole-file masters only from the root. Predictions for the other classes follow from this (section 4).

---

## 1. Method

- `tools/gfx_a8_strings.py` reads `CKIT.EXE` (587,843 bytes, the FRUA game exe), `INSTALL.EXE` and `SOUND.EXE` (read only). It keeps printable runs that are identifier-like (no interior space) and either carry a `%` format, a literal `NAME.EXT`, or name an art family. Prose ("is beheaded", "Combat icon") is dropped; an earlier version counted it and was corrected before the run reported in section 2. **Result: 68 kept strings; 2,511 printable runs in CKIT.EXE.** The JSON records the file sha256 so the run can be matched later.
- PoR block headers: `por_ecl.parse_dax` and `por_ecl.rle_decode` (the codec `tools/por_pic_decode.py` uses), then `por_pic_decode._parse_frame17` on the first block of each DAX. Raw sizes are the DAX TOC `raw` field. **Block dimensions in section 3 are MEAS** from those headers.
- FRUA library counts: `tools/gfx_dos_tlb.read_master` (HLIB masters with an id table) and `tools/art_convert.parse` (TILE libraries, header `count` field). MEAS.
- Engine call sites: `src/engine/boot.c` by line, as in `docs/gfx-frua-portrait-targets.md`.
- Greybox (`C:\Modding\GoldBox`): a grep for DUNGCOM, WILDCOM, RANDCOM, SQRPACI, BACPAC, CPIC1 found **no** UA class names (excluding `node_modules`). Its `.TLB`/`CBODY` hits are catalogues of other games (Champions, Buck Rogers). Not used.
- Hackdocs (`D:\Modding\GoldBoxEditor\hackdocs`): `UAFILES.TXT` (file purposes, lines 78-175), `UAART.TXT` (lines 265-282: per-id names), `CKITFORM.TXT` (PIC?.TLB references, title display). Used for purpose only; these are 2003 notes, not authoritative.

---

## 2. What the FRUA executable builds (MEAS: `tools/gfx_a8_strings.py`, CKIT.EXE)

Art formats and literals present (offset from the file start):

| string | offset | what it builds | family |
|---|---|---|---|
| `%s.tlb`, `%s%d%03d.tlb` | 0x86caa, 0x86cb1 | the generic whole and per-id library names (base, digit, id) | none |
| `%s.glb`, `%s%03d.dat`, `%s%d.XMI` | 0x8aaf6, 0x8aaeb, 0x87412 | data and music names | none |
| `CPIC1%03d.tlb` | 0x8e286 | combat/monster picture per id | CPIC |
| `PIC%c1%03d.tlb`, `PIC%c1` | 0x8e246, 0x8ab30 | event picture per id (letter from id band) | PIC |
| `SPRI0%03d.tlb` | 0x8e255 | sprite per id (sprite arm) | SPRIT |
| `BIGP0%03d.tlb`, `bigpi%c%d` | 0x8e294, 0x8ab3c | big picture per id | BIGPIC |
| `8x8d%c%d` | 0x8d95b | wall set (`b`/`c`, digit) | 8X8D |
| `back1`, `back2` | 0x8d955, 0x8af23 | backdrop and area-map icon | BACK |
| `DungCom1`, `DUNGCOM1` | 0x8aa09, 0x8c139, 0x8de74, 0x8df6e | combat room library base (digit 1) | DUNGCOM |
| `WildCom1` | 0x8aa00, 0x8df77 | wilderness combat library base | WILDCOM |
| `CBODYS`, `CBODY` | 0x8ae39, 0x88942 | party body icon (whole) | CBODY |
| `COMSPR` | 0x88939, 0x8c179, 0x8a9f7 | combat effect sprites (whole) | COMSPR |
| `title`, `always`, `TopView` | 0x8bc22, 0x8bc05, 0x8d94d | title screens, engine chrome, top view | TITLE, ALWAYS, TOPVIEW |
| `ITEMS.DAT`, `item.dat` | 0x8bc0c, 0x8bc16 | item records (data, not art) | ITEM |

**Absent (MEAS, 0 hits in all printable runs):** HEAD, CHEAD, ICON, RANDCOM, SQRPACI, BACPAC, FINAL5, and a standalone BODY (only `CBODY` contains the letters). Prose hits removed: "beheaded", "Bad Lib Header", "Combat icon", "is this icon ok?".

Reading: the base-name literals (`DungCom1`, `WildCom1`, `CBODYS`, `CPIC`) are passed to the binder that appends the digit and id (`boot.c:86175-86177`, per `docs/gfx-frua-portrait-targets.md` section 0). The DOS 8.3 spelling is the constraint: a name must be at most 8 characters before `.TLB` (see the unknowns, section 8).

---

## 3. The classes: PoR source, FRUA carrier, DOS rule, visibility

### 3.1 PoR side (MEAS: DAX TOC counts and first-block headers)

| PoR class | DAX | blocks | first-block header (MEAS) | raw size (check) | what it is (viewed in `docs/gfx-picture-decode-check.md`) |
|---|---|---:|---|---|---|
| HEAD1-8 | HEAD1..8.DAX | 63 | 88 x 40, 4bpp (wd 11, h 40) | 1777 = 17 + 1760 | faces (HEAD3 viewed: recognisable) |
| BODY1-8 | BODY1..8.DAX | 46 | 88 x 48, 4bpp (wd 11, h 48) | 2129 = 17 + 2112 | torsos (BODY1 viewed) |
| CHEAD | CHEAD.DAX | 56 | 24 x 10, 4bpp | 137 = 17 + 120 | small heads, too small to judge |
| CBODY | CBODY.DAX | 128 | 24 x 24, 4bpp | 305 | full-body figures (sheet 1 viewed) |
| ICON | ICON.DAX | 6 | 24 x 24 | 305 | tiny figure sprites |
| COMSPR | COMSPR.DAX | 26 | 24 x 24 | 305 | weapon and spell effect icons: swords, arrows, bolts, explosion, skull |
| SPRIT1-8 | SPRIT1..8.DAX | 88 | animation: numFrames 3 in block 0 (`anim-plain`) | 3612 (block 0) | creatures (SPRIT2, SPRIT5 viewed) |
| DUNGCOM | DUNGCOM.DAX | 1 | 24 x 24, **25 items** (tileset) | 7217 = 17 + 25 x 288 | dungeon combat room tiles |
| WILDCOM | WILDCOM.DAX | 1 | 24 x 24, **34 items** | 9809 = 17 + 34 x 288 | wilderness combat tiles |
| RANDCOM | RANDCOM.DAX | 1 | 24 x 24, **6 items** | 1745 = 17 + 6 x 288 | random combat map (no viewed image) |
| BACPAC | BACPAC.DAX | 1 | 24 x 24, **40 items** | 11537 = 17 + 40 x 288 | backdrop tiles, "plausible", seams unchecked |
| SQRPACI | SQRPACI.DAX | 2 | 24 x 24, **128 items** each | 36881 = 17 + 128 x 288 | earlier "noise" verdict came from a 7164-px side-by-side render; the header is a 128-tile set (MEAS) |
| TITLE | TITLE.DAX | 2 | **320 x 200**, 4bpp | 32017 = 17 + 32000 | SSI title, legible (strongest decode) |
| FINAL5 | FINAL5.DAX | 8 | block 0: 120 x 120; 3 of 8 unmatched | 7217 (block 0) | corridor view, two figures; 3 blocks undecoded |
| ITEM1-8 | ITEM1..8.DAX | 46 | not images (text); block 0 raw 63 | 63 (block 0) | item names |

The 4bpp rule `w*h/2` holds for every single-frame row: `17 + w*h/2`. Palette: the PoR colours are not decoded (every viewed sheet used the EGA default; ASSUME).

### 3.2 FRUA side (MEAS: library headers, read only)

| FRUA library | where | container | items / sets (MEAS) | bytes | matches PoR? |
|---|---|---|---|---:|---|
| `DISK2/DUNGCOM.TLB` | root | HLIB master | 5 sets (ids 1-5), 27 items each (MEAS) | 80,034 | PoR has 25 tiles; 2 extra items unexplained |
| `DISK2/WILDCOM.TLB` | root | HLIB master | 4 sets (ids 1-4), 41 items each | 96,954 | PoR has 34 tiles; 7 extra unexplained |
| `DISK2/COMSPR.TLB` | root | TILE, whole | 48 items | 28,518 | PoR 26 |
| `DISK3/CBODY.TLB` | root | TILE, whole | 100 items | 63,958 | PoR 128 (count mismatch) |
| `DISK2/CPIC.TLB` | root | TILE, whole | 256 items | 235,990 | PoR 218 |
| `DISK2/SPRIT.TLB` | root | HLIB master | 38 sets, **sparse ids** (1, 10, 11, 13, 19, 22, ... 239; no id 4) | 199,812 | PoR 88 blocks, multi-frame |
| `DISK1/TITLE.TLB` | root | HLIB master | 6 sets (ids 1-6), 2-3 items each | 177,872 | PoR 2 blocks, 320x200 |
| `DISK2/BACK.TLB` | root | HLIB master | 19 sets (ids 1-13, 32-37), 2 items each | 149,974 | PoR BACPAC 40 tiles |
| `DISK1/ALWAYS.TLB` | root | TILE | 27 items (the hackdoc says 26) | 5,368 | engine chrome, not module content |

Reading: the TILE counts are the header `count` field; the HLIB counts are the set ids and item lists from `read_master`. The `27` vs `26` discrepancy for ALWAYS is noted, not resolved.

### 3.3 Where the engine reads each class (boot.c, from `docs/gfx-frua-portrait-targets.md` and this study)

| class | FRUA reader (boot.c) | name built (source) | HYPOTHESIS for DOS carrier |
|---|---|---|---|
| CPIC (monster / NPC portrait, combat) | 35181, 43634 (overland party member, `m[147]>=128`), 51303, 51440 (NPC id) | `CPIC1<id:%03d>` per id | design per id (OBSERVED, A4e test 2) |
| DUNGCOM (combat room) | 88571, 83067, 88791, 89934 (`jt54("DungCom1", set)`); char-gen grid 36258 | `DungCom1<set>` (per id) and `DUNGCOM` (whole) | palette root (OBSERVED, A4e); per-id design UNTESTED |
| WILDCOM (overland combat) | 55846, 55860, 88786 (`WildCom1`, set from `l3f24`) | `WildCom1<id>` | UNTESTED |
| CBODY (party icon, combat row) | 35266, 43566 (`CBODYS`) | whole `CBODY.ctl` (plain name, no per-id probe, boot.c:86090) | root only (predicted by the whole-master rule) |
| COMSPR (effect sprites) | 100102 (whole, plain name) | whole `COMSPR` | root only (predicted) |
| SPRIT (sprite arm, monster 3D preview) | 96604-96619 (sprite arm, event byte 7 = 0), 88659 | `SPRI0%03d` (CKIT format) per id; the sprite arm reads root `SPRIT.TLB` (OBSERVED, A4h) | per-id design UNTESTED |
| TITLE (boot screens; Training Hall 2-6) | 30302 (raw whole read), 68576 (`title1<i>` per id) | whole `TITLE`; per-id `title1<i>` | whole root (predicted); per-id UNTESTED |
| BACK (3-D backdrop) | 13322, 3213-3308 | whole `BACK` | root only (OBSERVED, A4b) |
| PIC (event picture) | 96606-96619 (PIC arm, byte 7 = 128) | `PIC%c1%03d` per id | design per id (OBSERVED, A4h W2) |
| HEAD, BODY, CHEAD, ICON, RANDCOM, SQRPACI, BACPAC (as a class), FINAL5, item icons | none (no literal in CKIT.EXE, section 2) | none | no FRUA slot |

---

## 4. The DOS design rule (HYPOTHESIS, 4 observations)

| observation | file | where it was read | source |
|---|---|---|---|
| whole master in design: ignored | `8X8DC.TLB`, `BACK.TLB` | root only | A4b (OBSERVED) |
| whole master in design: ignored | `CPIC.TLB` | root only | A4d (OBSERVED) |
| per-id in design: read | `CPIC1003.TLB` | design | A4e test 2 (OBSERVED) |
| per-id in design: read | `PICF1235.TLB` | design | A4h W2 (OBSERVED) |
| per-id in root: NOT read | `CPIC1003.TLB` (root) | not read | A4e test 3 (OBSERVED) |
| whole master in root: read | `DUNGCOM.TLB` palette, `PICA.TLB` item 4 | root | A4e, A4h W1 (OBSERVED) |

Working rule: **DOS reads per-id art from the design folder and whole masters from the root.** Predictions used in section 6: per-id design files for DUNGCOM, WILDCOM, SPRIT and TITLE are read (same name family as CPIC and PIC); whole files (CBODY, COMSPR, TITLE, DUNGCOM palette) are root only. ADR-0011 (design-first, OpenUA engine) is a different rule; it does not describe DOS.

---

## 5. Prioritised table (visibility x effort)

Visibility is what the **converted module** shows now or after the planned work. Effort: S = a converter exists and a DOS form is observed; M = a decoder exists or the format is exact, a writer is needed; L = format, palette or animation unresolved.

| rank | class | visible in converted module? | visibility | effort | DOS carrier (HYPOTHESIS unless marked) | next step |
|---:|---|---|---|---|---|---|
| 1 | **DUNGCOM combat room** (25 tiles 24x24) | YES: both fights (ORC x4, KOBOLD x12) are in dungeon rooms; the room is on screen | **high** | M (exact size 7217; per-id writer needed) | per-id design `DUNG1nnn`/`DUNGCOM1nnn` (untested) + root DUNGCOM palette (OBSERVED) | DOS test D5-2 and D5-3 |
| 2 | **CPIC monster pictures** (ORC, KOBOLD) | YES: ORC CPIC1003 OBSERVED (A4e); KOBOLD id 1 ASSUME CPIC1001 | **high** | S (CPIC converter exists, A4c-A4e) | per-id design (OBSERVED) | already plan P3; no P8 work |
| 3 | **BACPAC backdrop tiles** (40 tiles) | YES: the 3-D backdrop is on every step | **high** | M (tile layout into the 88x88 BACK; seams unchecked) | root `BACK.TLB` (OBSERVED: design ignored, A4b) | A4 rank 1; not P8 scope |
| 4 | **HEAD over BODY composite** (88x40 + 88x48 = 88x88), a portrait for an event pane | NOT YET: no converted event binds HEAD; the user's events 131/136 have no binding in the repo (searched `tools/por_*.py` and `docs/`, none found) | **unknown** (L until bound) | M (two decodes, compose, PIC per-id writer; PIC arm works, OBSERVED) | design per-id `PICx1nnn` (PIC arm OBSERVED, A4h W2) | DOS test D5-5 once an event binds the id |
| 5 | **TITLE** (320x200, 4bpp; 2 blocks) | every launch (boot only) | high, but cosmetic | M (4bpp to FRUA 8bpp + palette) | whole `TITLE.TLB` root (predicted); per-id `title1<i>` (untested) | DOS test D5-4 |
| 6 | **SPRIT creatures** (88 blocks, multi-frame) | NO: no converted event binds a picture (ev[6] = 0 in the slice), so no sprite is drawn | low now | L (animation; frame 0 only; no writer) | per-id `SPRI0nnn` (format in CKIT; untested) | DOS test D5-1 (1 window, cheap; resolves the missing id 4) |
| 7 | **CBODY party icons** (128 blocks 24x24 vs FRUA 100) | only if the module's party is PoR's; the slice has none | low | M (count mismatch 128 vs 100; composite index table, `art_convert.py:544-556`) | root `CBODY.TLB` (whole) | defer; decide the party first |
| 8 | **COMSPR effect icons** (26 blocks vs FRUA 48) | only in missile or spell fights; none in the slice | low | M (frame17-single exact, no writer) | root `COMSPR.TLB` (whole) | defer |
| 9 | **WILDCOM overland tiles** (34 tiles, 4 sets) | only in overland fights (areas 1-4); none in the slice | low | M (exact size 9809) | per-id `WILD1nnn` (untested) | defer; needs an overland encounter |
| 10 | ICON, CHEAD, SQRPACI, RANDCOM, FINAL5 | no FRUA reader (section 2) | none | - | no slot | record as "no slot" |
| 11 | item icons | no FRUA art (text only, `boot.c:83745`) | none | - | no slot | no DOS test |

Reading the table: the high-visibility, low-to-medium effort work is **DUNGCOM (rank 1)** and the already-planned CPIC (rank 2). **HEAD+BODY (rank 4)** is the cheapest real portrait route, but its visibility is unknown until a PoR event binds HEAD. **TITLE (rank 5)** is visible but cosmetic. Everything from rank 6 down is either not shown by the module now or has no FRUA slot.

---

## 6. DOS test list (ordered; one DOS agent at a time; each test is one DOSBox-X window unless stated)

Standing rules (plan P, common rules): `tools/por_frua_dos.py` without `-I`, `start --visible`; back up SAVE, START.DAT and the design folder first; stop only our recorded PID; screenshots under `data\work\frua-dos-shots\<tag>\`; at the UA copy-protection prompt type an arbitrary word (`TEST`). The area-2 walls build is restored at the end.

| step | test | where the file goes | expected if the HYPOTHESIS holds | expected if it fails | window stops | screen |
|---|---|---|---|---|---:|---|
| D5-1 | **SPRIT per id**: sprite arm, byte 6 = 4 (the id absent from root), byte 7 = 0 (the A4h setup) | design `SPRI0004.TLB` (one marker set, HLIB TILE) ; root `SPRIT.TLB` untouched | no `DISK READ ERROR`; the marker sprite draws | the error stays: per-id SPRIT not read (the rule in section 4 is wrong for SPRIT) | 1 | event screen, sprite pane (A4h W-S1 setup) |
| D5-2 | **DUNGCOM per id, name form and set id**: marker colour per set, five sets | design `DUNG1001.TLB` … `DUNG1005.TLB` (8.3 form), root untouched | the combat room turns the marker colour of the one set the room asks for (also reveals the set id) | no change: per-id DungCom not read in DOS, or the 8.3 name is wrong; go to D5-2b | 1 | ORC or KOBOLD combat (the A4e combat screen) |
| D5-2b | same, long name form | design `DUNGCOM1001.TLB` … `DUNGCOM1005.TLB` | as D5-2 | as D5-2 | 0-1 (only if D5-2 failed) | same |
| D5-3 | **PoR combat room**: the PoR 25 tiles in per-id set k, root DUNGCOM palette set to the A4e window RGB | design `DUNG1k` (k from D5-2); root `DUNGCOM.TLB` (backup first) | the PoR room tiles in the combat screen with PoR colours | the palette is wrong (A4e: the root palette is the one the screen takes) | 1 | ORC combat; compare with a PoR combat shot (none in the repo yet: take one first, 0 stops, if a PoR combat run exists) |
| D5-4a | **TITLE whole, design**: marker set 1 in design `TITLE.TLB`, root untouched | design `TITLE.TLB` | no change at boot (rule: whole design masters ignored) | the marker shows: whole design masters read for TITLE | 1 | boot title (before copy protection) |
| D5-4b | **TITLE whole, root**: PoR title in root set 1 (only if D5-4a showed no change) | root `TITLE.TLB` set 1 (backup) | the PoR 320x200 title on boot | no change: TITLE read from elsewhere (ua_open_art path, untested) | 1 | boot title |
| D5-5 | **HEAD over BODY, PIC arm**: an 88x88 composite (PoR HEAD 88x40 above BODY 88x48) as a per-id PIC design file, with the A4h W2 event setup (byte 6 = 235, byte 7 = 128) | design `PICF1235.TLB` (composite, own palette) | the composite in the event pane, no error | error or wrong frame: PIC per-id name or palette rule differs | 1 | event screen (A4h W2 setup) |
| D5-6 | COMSPR root, CBODY root, WILDCOM per id | root or design per the rules | as section 3.3 | - | 2 or more; deferred | combat, party row, overland combat |
| D5-7 | ICON, CHEAD, SQRPACI, RANDCOM, FINAL5, item icons | none | no slot | no DOS test (the absent strings are the evidence) | 0 | - |

Core cost: **D5-1, D5-2 (+2b), D5-3, D5-4a/b (2 boots), D5-5: about 6 to 8 window stops.** Ordering rationale: D5-1 is the cheapest and settles the per-id rule for SPRIT, which D5-2 relies on. D5-2 must come before D5-3 because D5-3 needs the set id. D5-5 can run any time; it reuses the A4h setup.

---

## 7. What P8 does not establish

- Whether any PoR event shows a HEAD or BODY (events 131/136 named in the brief). No binding is in the repo; this needs the PoR event data, not art.
- The palette of PoR HEAD, BODY, CBODY, TITLE, DUNGCOM and COMSPR: every viewed sheet is the EGA default (ASSUME). The PoR palette is a separate question (plan P, `docs/gfx-palette-model.md`).
- Frames: SPRIT and PIC are animations; only frame 0 is written by any converter (`docs/gfx-cpic-convert.md`, `docs/gfx-a4-inventory.md` section 6).
- Item icons: no FRUA art and no PoR icon source identified. ICON (6 tiny figures) is not an item icon.

---

## 8. Unknowns

1. **The DOS 8.3 form of a per-id name.** The DOS binary has the full formats `CPIC1%03d.tlb` and `PIC%c1%03d.tlb` (both 8 characters). For `DungCom`, `WildCom` and `title` the binary has no full per-id literal, only the generic `%s%d%03d.tlb` and the base literal. A name longer than 8 characters cannot exist on DOS, so the 8.3 truncation of the base (`%.4s`, `boot.c:86240`: `DUNG1nnn`, `WILD1nnn`, `TITL1nnn`) is the likely form. Not settled; D5-2 and D5-2b test it.
2. **Which DUNGCOM set a room asks for.** The call is `jt54("DungCom1", set)`; the set value is not traced here.
3. **The FRUA set item counts**: DUNGCOM 27 vs PoR 25, WILDCOM 41 vs PoR 34, CBODY 100 vs PoR 128. The extra items are not identified.
4. **SPRIT digit.** The `-23185` byte that chooses `SPRIT<d>` vs `SPRI0` was not traced (`docs/gfx-frua-portrait-targets.md` section 4).
5. **SQRPACI**: its 128-tile header is MEAS; its content is not viewed.
6. **FINAL5**: 3 of 8 blocks undecoded; no FRUA reader.
7. **ALWAYS.TLB**: 27 items in the header, 26 in the hackdoc.
8. **Greybox** has no UA combat or title names; this study did not find a second reader to compare.

---

## 9. Files

- `tools/gfx_a8_strings.py`: read-only extraction and classification of art names in the FRUA executables; JSON to stdout or `--out` (refused inside the install).
- `tests/test_gfx_a8_strings.py`: 12 tests (synthetic exes, prose filtering, offsets, refusal inside the install, a real-install test on CKIT.EXE). **12 passed**, 0 skipped.
- `docs/gfx-a8-other-classes.md`: this note.
- `data/work/gfx-a8/strings/strings.json`: the real-install output (git-ignored).

Run:

    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" python tools/gfx_a8_strings.py --out data/work/gfx-a8/strings/strings.json
    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" python -m pytest tests/test_gfx_a8_strings.py -q
