# PoR → FRUA event examples: Combat, Transfer and Message (T12.3)

**Status: host-side census and recipes only, not played.** Nothing here was run in
the engine or an emulator. `playable: false` until a recipe is loaded and driven in
Hatari or the Amiga port. The census tool is [tools/por_frua_event_census.py](../tools/por_frua_event_census.py)
(tests: [tests/test_por_frua_event_census.py](../tests/test_por_frua_event_census.py)).
Read-only on the install; it writes only a dump under `data/work/` (git-ignored).

Field names follow `tools/geo.py`, and the byte layout is in [geo-format.md](geo-format.md).
"Observed" means counted in the real designs. "Unverified" means nothing here shows the
engine does what a recipe assumes.

## 1. What was run

```
python tools/por_frua_event_census.py "<install>/HEIRS.DSN" "<install>/TUTORIAL.DSN" --install "<install>"
```

Per design the tool parses every `GEO<NNN>.DAT`, lists every non-empty event with its
decoded fields, re-encodes each event with the matching `set_*` into a fresh copy of its
area, classifies the result, derives per-byte field coverage from real events, maps each
cell hook, and resolves each combat monster id to a name. The full per-event dump (with
STRG text) is at `data/work/por-frua-census/<design>.txt`. Test result: 23 passed with
`OPENUA_FRUA_DOS` set (2 real-data tests), 21 passed and 2 skipped without it.

## 2. Event census (observed, real designs)

| design | areas | non-empty events | notes |
|---|---|---|---|
| HEIRS.DSN | 26 (GEO001–040, gaps) | 1331 | 0 parse errors |
| TUTORIAL.DSN | 1 (GEO040) | 1 | one within-area passage (type 34) |

HEIRS by type (count): type 2 Message 443; type 1 Combat 117; type 33 Combat 58;
type 11 Passage 71; type 34 Passage 80; type 5 Stairs 36; type 38 quest-flag 33; type 25
treasure 32; type 35 var-branch 21; type 3 treasure 21; type 8 Shop 15; type 9 Temple 12;
type 16 variable 11; type 36 yes/no question 4; type 14 conditional message 3; type 0
chain-only 291 (no body decoder: bytes 4–19 are unknown; the header bytes are read).

Type 33 is labelled "Combat (fixed)" in `EVENT_TYPES`, but `geo.py combat()` and
`geo-format.md` call type 33 the *random* pick and type 1 the fixed fight. See §8.

### Observed values (HEIRS, Combat type 1 and 33, n = 175)

- Groups per event: 1 (58), 2 (28), 3 (34), 4 (8), 5 (2), 6 (45). Units per event: 1–22.
- Condition byte `ev[1] >> 3`: always 130, percent (`ev[2]` = roll) 40, party class 3,
  facing 2. Once-only bit set in 107.
- `ev[4..5]` text id is 0 in 8 events; `ev[6]` picture is 0 in 41.
- `ev[7]` (not decoded): most common values `0xcb` (70), `0x4b` (31), `0xe4` (16), `0x64` (11).
- Slot-0 count byte `ev[8]`: high three bits (flags) nonzero in 62 of 175 events; values 0–5.
- Monster ids seen in combat: 83 distinct (see §5).

### Observed values (HEIRS, Passage type 11, n = 71; type 34 n = 80)

- Type 34 is always `dest_area` 0 (within-area move). Type 11 direct landings: dest areas
  1, 8, 10, 18, 19, 25. Type 11 marker landings (`ev[12]` bit0): many dests, 52 events.
- `ev[7]` (facing and flag bits): `0xb4` 17, `0xa4` 13, `0xb8` 12, `0x94` 9 (type 11).
  Facing is `(ev[7] & 0x0c) >> 1` in geo.py terms: values 0=N, 2=E, 4=S, 6=W.
- `ev[12]` (type 11): `0x01` marker 50, `0x09` marker 2, `0x00` direct 14, `0x04` direct 5.
- `ev[4]` (prompt text id) nonzero in 54 of 71 type-11 events; `ev[10]` nonzero in 110 of
  151 type 11/34 events; `ev[6]` picture nonzero in 15 of 71. None of these are decoded.

### Observed values (HEIRS, Message type 2, n = 443; type 14, n = 3)

- Lines per event: 1 (330), 2 (55), 3 (27), 4 (14), 5 (15), 0 (2).
- `ev[7]` (style mask, not decoded): `0x80` in 326 events.
- Confirm mask `ev[4]`: `0x1f` 196, `0x1e` 169, `0x3e` 24, `0x3f` 20.
- Sound `ev[18]`: 0 in 352.

## 3. Round-trip: decode → setter → compare

Each event is decoded with the geo.py getter, written back with the matching setter, and
compared against the original 20 bytes. Four outcomes matter:

- **exact**: identical bytes.
- **same-decode**: bytes differ, but every getter returns the same meaning. The difference
  lies in an unread byte, or in slots re-packed by the setter.
- **type-variant**: same meaning, but the setter writes a sibling type byte.
- **decode-changed**: a field the getter reads comes back different. This is a setter gap
  or a real getter/setter asymmetry, and it is the only outcome that means a bug.

Results (HEIRS; TUTORIAL is one `no-setter` event):

| type | n | exact | same-decode | type-variant | decode-changed | no-setter |
|---|---|---|---|---|---|---|
| 1 Combat | 117 | 0 | 117 | 0 | 0 | 0 |
| 33 Combat | 58 | 0 | 58 | 0 | 0 | 0 |
| 2 Message | 443 | 0 | 443 | 0 | 0 | 0 |
| 14 Message (cond.) | 3 | 0 | 0 | 3 | 0 | 0 |
| 11 Passage | 71 | 0 | 17 | 0 | **2** | 52 (marker) |
| 34 Passage | 80 | 0 | 0 | 0 | 0 | 80 (dest 0) |
| 5 Stairs | 36 | 0 | 0 | 0 | 0 | 36 (dest 0) |
| 3 / 25 Treasure | 21 / 32 | 18 / 30 | 3 / 2 | 0 | 0 | 0 |
| 16 Variable | 11 | 11 | 0 | 0 | 0 | 0 |
| 36 Question | 4 | 3 | 1 | 0 | 0 | 0 |
| 8 Shop / 9 Temple | 15 / 12 | 0 | 15 / 12 | 0 | 0 | 0 |

The two **decode-changed** events are both type 11 with `ev[7]` bit5 set. The keys that
change are `body.confirm`. `set_passage` has no confirm argument and always writes "no
prompt". This is a setter gap, not a misread. No other getter-read field changes in any
real event: **no getter/setter asymmetry was found in these designs.**

The **type-variant** events are type 14 (conditional message), which `set_message` writes
back as type 2. The 52 marker passages (type 11) and the 116 within-area passages (type 34 and
type 5, dest 0) have no setter at all: `set_passage` cannot write a marker landing,
and it refuses dest 0.

## 4. Field coverage: what the setters write and what stays unknown

Coverage comes from two measurements over the real events. A bit is **read** when flipping
it changes a getter's decoded result. A bit is **unknown** when the data sets it and no
getter reads it. Byte 7 in `event_info()` is returned raw as `flags`, but the census leaves
that out: a byte counts as read only when a named field depends on it.

### Combat (types 1 and 33)

| byte | covered by `set_combat` | unknown / not written |
|---|---|---|
| 0 | type 1/33 (`random`) | — |
| 1 | cond type, once-only | bit 2 (`0x04`) set in data, read by nothing |
| 2, 3 | `cond_param`, `chain` | — |
| 4–5 | `text_id` (LE) | — |
| 6 | `picture` | — |
| 7 | **not written** (zeroed) | whole byte: bit7 "picture is a sprite", bits0–6 combat config (`rec[27]`) |
| 8,10,…,18 | count (`& 0x1f`), monster id (odd bytes) | high 3 bits of each count byte (surprise, continue, range, picture base) |

Residue: a slot with a count and monster id 0 is not a group. `combat()` drops it and
`set_combat` writes nothing there. Real data has such slots, so these bytes change but the
decode does not (same-decode).

### Passage (types 5, 11, 34)

| byte | covered by `set_passage` | unknown / not written |
|---|---|---|
| 0 | type 11 **only** (writes 11 for any passage) | 5 and 34 cannot be emitted |
| 1 | cond type, once-only | bit 2 (`0x04`) |
| 4 | not written | prompt text id (set when a yes/no is asked) |
| 6 | not written | picture (values 0, 185, 199, 207 seen) |
| 7 | facing `(ev[7]&0x0c)>>1`; bit5 **not writable** (confirm) | bit7 (`0x80`), bit4 (`0x10`) unknown; bit6 (`0x40`, "invert answer" per docs) never set in the type-11 data |
| 8, 9 | landing col (`y`), row (`x`) | — |
| 10 | not written | nonzero in 110 of 151 events, meaning unknown |
| 12 | bit0 (marker) only, direct written as 0 | bits 2–3 (`0x04`, `0x08`) |
| 13 | not written (marker index) | read only when `ev[12]` bit0 is set |
| 14 | dest area | — |

### Message (types 2 and 14)

| byte | covered by `set_message` | unknown / not written |
|---|---|---|
| 0 | type 2 only | type 14 cannot be emitted |
| 1 | cond type, once-only | bit 2 (`0x04`) |
| 4 | confirm mask | — |
| 5 | not written | nonzero in type 14 events |
| 6 | picture | — |
| 7 | **not written** | style mask (per-line style 3/7), `0x80` in 326 events |
| 8–16 | five text ids (LE) | — |
| 18 | sound | — |

### Others (round-trip only, for context)

Treasure, temple, shop, variable and question round-trip except for the bytes the
getters skip (for example temple `ev[4..5]`, `ev[8..9]`, `ev[12]`; shop `ev[7]`). These
are not needed for the two recipes.

## 5. Monster ids and where their names come from

Combat groups name monster ids 1–255. The name is looked up in this order (the engine
does the same, see below):

1. `MONSTnnn.DAT` in the design folder, by id. HEIRS ships four: ids 101 (`Khulzond`),
   102 (`mordroka`), 108 (`keremish`), 109 (`xelez-dar`). Each is 450 bytes, raw (not packed),
   with the name at +96 as in item 2.
2. The install's root library **`DISK2/MONST.GLB`**. It is an HLIB `DATA` bank with 128
   items. Item 0 is the `[id, index]` directory (first `u16` count, then `(u16 id,
   u16 index)` pairs). In this release the directory is `(k, k)` for k = 1..127. Item k
   holds the record for monster k. Each item is 83–125 bytes: a big-endian `u16` 450
   (the uncompressed length), then a Mac PackBits stream (`jt1171`, `_UnpackBits`) that
   expands to the 450-byte record. `tools/glb2glib.py` documents the same bank format.

   **The name** is the NUL-terminated C-string at **+96** of the expanded record. The
   engine reads it that way (`boot.c` `load_monsters`, `rec[96 + c]` up to a NUL, at
   most 22 bytes). `tools/por_frua_event_census.py` `monster_name` reads the same field.
   Evidence (T12.13): all 127 records expand to 450 bytes and give a printable name of
   3–15 characters ending in a NUL at +99..+111, with zeros from there to +111;
   KOBOLD is id 1, GOBLIN id 2, ORC id 3. The four design samples below agree.

The design-first, root-fallback order is what `src/engine/boot.c` does: the comment near
line 41544 says a design overrides individual files and an absent per-design file falls
through to the shared `MONST.GLB`, and the `.glb` fallback is at line 41585. This is the
same rule ADR-0011 sets for art.

Stock names observed in the root bank (ids 1–111 are monsters; ids 112–127 are named
records with personal-name-like labels that no HEIRS fight uses, so they are not called
monsters here):

- `1` KOBOLD, `2` GOBLIN, `3` ORC, `4` HOBGOBLIN, `7` GNOLL, `8` OGRE, `9` TROLL, …

HEIRS combat uses 83 distinct ids. ORC (3) appears in 3 events, 52 units, area 001.
GOBLIN (2) appears in 2 events, 35 units, areas 001 and 011. **KOBOLD (1) is not used in
HEIRS or TUTORIAL**, so its name comes only from the root bank; no real event exercises
that id.

Note: `tools/mk_kobold_design.py`'s docstring says a design "ships no monster table of its
own — HEIRS.DSN is GAME001 + GEO*.DAT and nothing else". That is out of date: HEIRS also
ships MONST101/102/108/109.DAT. Not edited here.

## 6. Cell hooks and chain

- A MAP cell's byte +4 is the event index + 1 (0 = none). `geo.py` `set_cell(…, special=N)`
  writes it, and `cell_special()` reads it. Cell address: byte offset `(height*col + row)*6`.
- HEIRS: 533 hooked cells across 26 areas; **0 dangling** references; hooked event types
  are message 256, passage (type 11/34) 108, stairs (type 5) 30, combat (type 1) 38,
  combat (type 33) 9, and smaller counts for the rest.
- 798 events have no cell hook. 375 of them are the target of a chain link (ev[3]) from
  another event. The rest are reached by some other path (yes/no question or variable
  branch), not traced here.
- Chain (ev[3]): 378 events chain. Target non-empty under a 1-based reading (idx = chain−1):
  378/378; under 0-based (idx = chain): 376/378. This favours 1-based, but it is weak
  evidence and was not confirmed in the engine.
- Firing rules conflict in the repo notes and are not settled here: geo-format.md says a
  passage is not fired on the party's initial placement, while
  [por-frua-event-hook.md](por-frua-event-hook.md) (E7) says fresh entry fires the landing
  cell's event. Neither was checked in the engine.

## 7. Recipes

Both recipes are emitted with `tools/geo.py` setters. Set the event index (`idx`) first,
then hook a cell to it with `special = idx + 1`. Use `dsn.py`'s `_hook` pattern so the
existing walls stay.

### (a) Combat with N kobolds or orcs, stock monsters

Monster id: **KOBOLD = 1**, **ORC = 3** (root `MONST.GLB`). Check the design folder has no
`MONST001.DAT` / `MONST003.DAT`, or that file overrides the stock record.

```python
g.set_combat(idx, [(1, N)], text_id=T, picture=0, random=False)   # N kobolds, 1..31
g.set_combat(idx, [(3, N)], text_id=T, picture=0, random=False)   # N orcs
# N > 31: split, e.g. [(3, 31), (3, N - 31)] (max 6 groups)
g.set_cell(col, row, walls=existing_walls, special=idx + 1)
```

Field values written for one group of N kobolds:

| byte | value | note |
|---|---|---|
| 0 | `0x01` (`0x21` for random) | type 1 fixed fight; 33 picks one group |
| 1 | `0x00` | always; not once-only |
| 2, 3 | `0x00` | no condition parameter, no chain |
| 4–5 | `T` little-endian | 0 is valid (8 of 175 real fights) |
| 6 | `0x00` | picture 0 is valid (41 of 175) |
| 7 | `0x00` | config is **not** written by geo.py; real fights use 0xcb, 0x4b, … (unverified that 0 gives a normal fight) |
| 8 | `N` (`0x01`–`0x1f`) | count; high flag bits 0 |
| 9 | `0x01` (`0x03` for orcs) | monster id |
| 10–19 | `0x00` | no more groups |

Observed for comparison: ORC (3) is in real HEIRS fights (3 events, 52 units). KOBOLD (1)
is not in any real fight here, so this is the untested end of the recipe.

### (b) Transfer to area M, cell (col = x, row = y), facing f

The question's "(x,y)" is a *cell*. In geo.py's `cell(col, row)` convention, x is the
column. The event's landing bytes, though, are named the other way round in geo.py:
`ev[8]` is the column and `ev[9]` is the row, and `set_passage(x=…, y=…)` writes `x` to
`ev[9]` and `y` to `ev[8]`. The census confirms the bytes: all 135 direct landings in the
real designs fit `ev[8] < width` and `ev[9] < height` (135/135, against 122/135 when the
two are swapped). So to land on cell (col, row), call:

```python
g.set_passage(idx, dest_area=M, x=row, y=col, facing=f)   # f = 0 N, 2 E, 4 S, 6 W
g.set_cell(src_col, src_row, walls=existing_walls, special=idx + 1)
```

Field values:

| byte | value | note |
|---|---|---|
| 0 | `0x0b` | type 11 (level change); 5 and 34 are not writable |
| 1 | `0x00` | always; no once-only |
| 2, 3 | `0x00` | no condition, no chain |
| 4 | `0x00` | no prompt text (unverified; real type 11 events often set it) |
| 6 | `0x00` | picture not decoded (unverified that 0 is safe) |
| 7 | facing bits `N 0x00, E 0x04, S 0x08, W 0x0c`; bit5 **0** | bit5 = confirm prompt, not writable |
| 8 | `col` | landing column |
| 9 | `row` | landing row |
| 10 | `0x00` | not written; nonzero in 110 real events, meaning unknown |
| 12 | `0x00` | bit0 clear = direct landing (not a marker) |
| 13 | `0x00` | marker index, unused for a direct landing |
| 14 | `M` (1..255) | target area; `GEO<M>.DAT` must exist in the design |

Check before emitting: `M` is in the design, and `col < width(M)`, `row < height(M)`, and
the target cell is open in area M. The census checks only the bounds.

## 8. Unknowns and open questions

1. **Combat ev[7]** (sprite bit, config bits 0–6, `rec[27]`): unknown beyond its position.
   `set_combat` writes 0. Real fights use 0xcb in 70 events.
2. **Combat count-byte high bits** (surprise, continue, range, picture base): read by no
   getter; the setter writes 0.
3. **Type 33 naming**: `EVENT_TYPES[33] = "Combat (fixed)"` disagrees with `combat()` and
   `geo-format.md`, which say 33 picks one group at random. The census uses the docs'
   reading. Needs an engine check.
4. **Passage ev[4], ev[6], ev[10]**: prompt text, picture and an unknown byte. None is
   decoded; real events set them.
5. **Passage confirm** (ev[7] bit5, prompt before transfer) cannot be written by
   `set_passage`. Two HEIRS events need it.
6. **Passage ev[12] bits 2–3** and the marker landing (ev[12] bit0 with ev[13]):
   `set_passage` cannot emit a marker landing.
7. **Message ev[7]** (style mask) and **type 14** (`set_message` cannot emit it).
8. **Chain base** (ev[3]): 1-based favoured, not confirmed in the engine.
9. **Unhooked events** not reached by chain (423 of 798 in HEIRS) are not traced: they are
   likely yes/no question or variable-branch targets.

## 9. What geo.py gets wrong (reported, not fixed)

- No getter/setter asymmetry: every field the getters read round-trips in the real data.
  The only decode-changed events are the two confirm-prompt passages (setter gap).
- `EVENT_TYPES[33]` label conflicts with `combat()` (§8.3).
- `set_passage` always writes type 11, refuses dest 0, and has no marker or confirm
  parameter. `set_message` always writes type 2. These are API limits, not silent bugs,
  but a caller can lose a field without noticing. Consider raising instead.
- `set_combat` writes ev[7] and count-byte flag bits as 0 without a warning.
- `mk_kobold_design.py`'s docstring is stale (§5).

## 10. Reproducing

```
python tools/por_frua_event_census.py "<install>/HEIRS.DSN" "<install>/TUTORIAL.DSN" --install "<install>"
python -m pytest tests/test_por_frua_event_census.py   # set OPENUA_FRUA_DOS for the real-data pins
```

The dump lists every event (with decoded text), every hook, every bit's read/unknown
status, and each monster's source file.
