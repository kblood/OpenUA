# FRUA event hook semantics for the observed-text design (T4.9, read-only study)

**Status: STUDY, read-only. `playable: false`.** Written 2026-11-20 as task T4.9 of
[por-conversion-plan.md](por-conversion-plan.md). It checks the assumptions that
[tools/por_observed_events.py](../tools/por_observed_events.py) (T4.7b,
[por-observed-events.md](por-observed-events.md)) makes about how an OpenUA/FRUA design
hooks a cell to a message event. It runs nothing, opens no emulator, and changes no tool or
test. Nothing here shows that a PoR module works or that any message appears in the game.

**Labels.** `Established` means a line of code or a cited doc states it (file and line given).
`Demo-only` means the only support is the `tools/dsn.py` demo. `Unknown` means the sources are
silent or the code read does not settle it. Hypothesis labels are used where a point is a
reading of code rather than a stated fact.

**Environment boundary.** Host-side reading only. I did not build or run the engine, did not
run `tools/por_observed_events.py`, and did not read any retail file. Line numbers are for the
files as they stand in this checkout (`src/engine/boot.c` is about 110,000 lines).

---

## Established

Each item is a fact from the sources, with the place it comes from.

### E1. The cell record is 6 bytes; byte 4 is the special (event hook)

- Each MAP cell is 6 bytes. Bytes 0..3 are the four edge walls (N, E, S, W). Byte 4 is
  `special`, "event index + 1 into ENCR (0 = no event on this cell)". Byte 5 is the zone and
  flags. [geo-format.md](geo-format.md) MAP section (line 73) and its cell-byte table (the `special` row is line 114).
- `tools/geo.py`: `set_cell` writes `special` to offset +4 of the 6-byte cell (lines 219-224);
  `cell_special` reads it (lines 226-227). `CELL_SIZE = 6` (line 36).
- Engine: `jt201(x, y)` returns `lvl[290 + (lvl[3]*y + x)*6 + 4]`, i.e. byte +4 of the cell
  record, with a bounds test (`src/engine/boot.c:4055-4064`). Its comment says jt948 and l709e
  use it "to apply the cell the party stands on".

### E2. The special is an ENCR index, 1-based, and 0 means none

- `geo-format.md` ENCR section (line 126-128): "A cell's `special` byte value *N* selects
  event `N-1`."
- Engine: `l709e` computes the event record as `g_a5_long(-13038) + ((idx & 0xff) - 1) * 20`
  (`src/engine/boot.c:4771`). Before the loop it sets the continue flag to `(idx & 0xff) != 0`
  (`boot.c:4710`) and breaks when that flag is 0 (`boot.c:4723`, the top of the loop).
  So index 0 dispatches nothing.
- The per-step caller says the same: "l709e is a no-op when there's no event table or
  special==0" (`boot.c:18254`).
- `tools/geo.py` writes 20-byte records at `MAX_EVENTS = 100` (lines 37-38).

### E3. The ENCR table is 100 events of 20 bytes

- `ENCR_SIZE = 0x7d0 = 2000`, `EVENT_SIZE = 20`, `MAX_EVENTS = 100` (`tools/geo.py:30, 37-38`).
- `geo-format.md` Container section (about lines 10-45): the GEO file is exactly 12962 bytes;
  `l7226` checks each chunk at its fixed size (ENCR 2000).
- The engine's `l709e` has no upper bound on the index beyond the 8-bit mask, and the 1-based
  pointer arithmetic reads `(idx-1)*20` with no `< 100` check (`boot.c:4704-4775`). Nothing in
  the code I read stops a special byte in 101..255 from reading past the table. The writer
  side (`geo.py`) refuses more than 100 events. See Unknown U4.

### E4. Event byte 0 is the type; type 2 is Message / Text

- `tools/geo.py` `EVENT_TYPES[2] = "Message / Text"` (line 53); type 14 is "Message (conditional)"
  (line 65). The type table is also in `geo-format.md` (event types table, about lines 150-170).
- Engine dispatch: `case 2: l4d26(ev); break;` (`src/engine/boot.c:4789`).

### E5. Message text ids are 1-based STRG indices

- `tools/geo.py` `strg_write` docstring: "Event text ids are 1-based (jt232 reads index
  num-1)" (line 684). `geo-format.md` Message section (lines 209-225): five text-id word slots at
  bytes 8, 10, 12, 14, 16, little-endian, "0 = no line", "ids are 1-based".
- Engine: `l4d26` walks the five slots (`boot.c:53757` onward). For each nonzero word it calls
  `jt1180` (byte swap) and then `jt232(STRG, d, ...)`. `jt232` calls `l4fbe(rec, num - 1, out)`
  (`boot.c:36926-36933`).
- `l4fbe` treats an index outside 0..399 as the empty string (`boot.c:36899-36909`).
- Confirm mask: byte 4 of a message event, bit i, pauses after line i (`boot.c:53757` onward,
  `if (ev[4] & flag)`; `geo.py` `set_message` default `confirm_mask=0x1f`, line 510).

### E6. Condition default is "always", and once-only is a per-index bit

- Byte 1 of an event: bit 0 = once-only, bits 3..7 = condition type (`geo-format.md`, ENCR
  common header; `geo.py:255, 268`).
- `l694e` gate C: `if ((ev[1] & 0x01) && l42c2(idx)) goto done;` (`boot.c:4351-4352`).
- Condition type 0 is "always" (`boot.c:4356-4357`, `/* L7054 — always */`); `geo-format.md`
  condition table says the same.
- The once-only bit is kept in a per-level bitmap indexed by the event index, not by the cell:
  `bitpos = level*100 + (idx-1)`, stored at `rec[525 + bitpos/8]` (`boot.c:4441-4452` set in
  `l4336`; test in `l42c2` at about `boot.c:4290-4303`). So a once-only event that has fired
  is suppressed for every cell that points at it.

### E7. Fires on landing (a step onto a different cell), on fresh entry, and on Look

Three call sites, all in `src/engine/boot.c`:

1. **Step onto a new cell.** Guarded by `snapped` (set only for first-person move keys
   257..264 in dungeon mode, `boot.c:18118-18127`), by `!g_geo_editor_active`, and by the cell
   having changed: `(row, col) != (pre_row, pre_col)` (`boot.c:18257-18259`). The block reads
   `jt201(row, col)` into `special` and calls `l709e(special)` (`boot.c:18266-18268, 18434`).
   The block is labelled "GAP 1 — the per-STEP event trigger" (`boot.c:18248`).
   - A move that does not change the cell (a turn, a blocked step) does not fire it.
   - Re-entering a cell after leaving it is a new landing, so it fires again, unless the event
     is once-only (E6).
2. **Fresh area entry.** `L4b56` in the dungeon loop: when `h[134] == 0` (fresh entry), it
   reads the landing cell's special and calls `l709e(special)` (`boot.c:5151-5191`, the call at
   about line 5190). The call is compiled out only under the debug macro
   `FRUA_SKIP_ENTRY_EVENTS` (`boot.c:5190-5197`; the Makefile comment at `Makefile:893` says it is
   a debug switch, not a shipping path).
3. **Look.** The Look command arm reads the party cell's special and calls `l709e(special)`
   (`boot.c:5273` onward; the call is about line 5306-5310). The comment says the Mac does this
   for LOOK, and that it advances the clock.

Conflicting or stale text, recorded here and not resolved:

- [geo-format.md](geo-format.md) Passage section (lines 227-252): "the engine does **not** fire
  it on the party's *initial* placement (only on a move onto the cell), so a passage can't sit
  on the very start tile." That sentence is about passage cells. Point 2 above fires the
  landing-cell special on fresh entry for any event type. I did not find where a passage would
  be excluded from point 2.
- [play-loop-wall.md](play-loop-wall.md) lines 707-727 says Gap 1 (per-step trigger) is
  unwired and that Look is a TODO. The current code (`boot.c:18248-18270` and `5273`) has both.
  The doc is older than the code. The code is the reference here.

### E8. Demo and documented run

- `tools/dsn.py` `demo_design`: cell (3,3) of area 5 hooked to event 1 (a message), with the
  comment that the entry cell fires the welcome message. `_hook` writes `special = event index +
  1` (`tools/dsn.py`, `_hook` and `demo_design`). The demo gives each hooked cell its own event
  index, one per cell.
- [geo-format.md](geo-format.md) lines 407-409: "Verified end-to-end in Hatari: a generated
  dungeon loads via Play → Training Hall → Begin Adventuring, and the first-person view renders
  the generated walls with the party and event text." This is a statement in a doc. I did not
  find a saved transcript, log or test that shows it.
- [geo-format.md](geo-format.md) line 249 uses the same demo as its example of "cell -> event 2
  (special = idx+1)".

### E9. Plane 2 is kept raw by the PoR converter

- [por-frua-target-mapping.md](por-frua-target-mapping.md) line 208 and table row 278:
  PoR plane 2 is "a per-cell descriptor (event or backdrop key)", kept raw, meaning not
  established, and dropped from the FRUA output. [por-frua-target-mapping.md](por-frua-target-mapping.md) cites
  [por-converter.md](por-converter.md) lines 914-918 for the same point.
- [por-converter.md](por-converter.md) line 784 gives the plane 2 offset in the GEO block
  (`raw[514:770]`).

---

## Assumed by T4.7b

From [por-observed-events.md](por-observed-events.md) (Doubts list, lines 62-80 of that doc)
and [tools/por_observed_events.py](../tools/por_observed_events.py) (`write_event`, lines
275-300; `build_doc` and the checks, lines 321-390):

- **(a)** Byte 4 of the cell record holds event index + 1. (The doc writes "4-byte(?) cell
  record". The record is 6 bytes, and byte 4 is the fifth byte, index 4.)
- **(b)** A special of 0 means no event on the cell.
- **(c)** One event may be referenced by many cells (up to 72 here).
- **(d)** The event fires when the party enters the cell, and each entry fires it again
  (the tool's default is no once-only flag, condition always).
- **(e)** A message event type exists (type 2), and its text ids are 1-based STRG indices into
  the area string table.
- **(f)** Limits: 400 string slots, 337 characters per string, 6,762 STRG body bytes, 2,000
  ENCR bytes (100 events).
- **(g)** Event chain byte (byte 3) is 0, so no follow-on event runs. (The tool writes
  `set_message` with the default chain, 0.)

---

## Verdict (per assumption)

| # | Assumption | Verdict | Support | Notes |
|---|---|---|---|---|
| (a) | Byte 4 = event index + 1 | **Established** (code + docs) | E1, E2: `boot.c:4055-4064`, `4704-4775`; `geo-format.md:108-116, 126-128`; `geo.py:219-227` | Not from the demo alone. The record is 6 bytes, not 4. |
| (b) | 0 = no event | **Established** (code + docs) | E2: `boot.c:4707, 4722-4724, 18254`; `geo-format.md:114` | Dispatch of index 0 is a no-op. |
| (c) | Many cells share one event | **Unknown** | No doc or test says either way. Code read: the index is used as-is, with no uniqueness check (E2). The once-only bit is per index (E6), so sharing interacts with once-only. | Not forbidden by anything I read; not shown to work. The demo never shares. |
| (d) | Fires when the party enters the cell; fires on each entry | **Established for the code paths, with caveats.** | E7: step-landing `boot.c:18118-18127, 18248-18270, 18434`; fresh entry `boot.c:5151-5191`; Look `boot.c:5273-5310`. Repeats on each landing unless once-only (E6). | Caveats: the step path needs a first-person move key (257..264) and a changed cell. The passage-doc sentence conflicts with the fresh-entry call (E7). The "verified in Hatari" note for the demo is doc-only (E8). |
| (e) | Message type exists; text ids 1-based STRG indices | **Established** (code + docs) | E4, E5: `geo.py:53, 510, 684`; `boot.c:4789, 53757` (`l4d26`), `36899-36933` (`l4fbe`, `jt232` uses `num-1`); `geo-format.md:209-225` | Byte order: docs and `geo.py` say little-endian on disk; the engine applies `jt1180`. I did not check the swap direction against a real file. |
| (f1) | 400 string slots | **Established** (writer + engine range) | `geo.py:809`, writer refuses > 400 (`geo.py:690-691`); engine `l4fbe` treats index >= 400 as empty (`boot.c:36907`) | |
| (f2) | 6,762 STRG body bytes | **Established** (writer) | `geo.py:807-810, 715-716`; STRG chunk fixed 7168 (`geo.py:31`) | The engine's own body bound is not traced. |
| (f3) | 337 characters per string | **Established** (writer), engine formula consistent | `geo.py:700-713`: packed string = codes + NUL, cap 254 bytes; 254 bytes hold 338 six-bit codes, so 337 printable. Engine count `lt*4/3` in `l4fbe` (`boot.c:36899` onward). | The 254-byte cap is a writer rule; no separate engine check found. |
| (f4) | 2,000 ENCR bytes (100 events) | **Established** (writer + container) | `geo.py:30, 37-38`; `geo-format.md` container, `l7226` size check (Container section, about lines 10-45) | Engine behaviour for a special > 100 is **Unknown** (U4). |
| (g) | Chain byte 0, so no follow-on event | **Established** (code) | `boot.c:4870-4880` (`l709e` convergence and auto-chain; the chain link is `ev[3]`, and the default is 0); `geo.py` header chain default 0 (`geo.py:264, 296`) | Read from the dispatcher, not from a test. |

**Demo-only items.** Nothing in the list above rests on the demo alone. The demo's claim that
its message shows on entry is supported by the code (E7) and by a doc statement (E8). The
demo's one-event-per-cell layout is a demo choice, not a rule.

**Summary.** Supported by FRUA/OpenUA code and docs: (a), (b), (d) for the paths listed, (e),
(f1)-(f4), and (g). Unknown: (c), the many-cells-one-event case. Partly unknown: the engine
behaviour for a special past 100 (U4), and whether the message actually displays in play for
the 72-cell design (no run).

---

## Unknown or unresolved (what the sources do not settle)

- **U1. Shared events (c).** No doc, test or code comment states that one ENCR index may be
  used by several cells, or that it may not. The code reads the index without a uniqueness
  check. The interaction with once-only (E6) means a shared once-only event fires once for all
  its cells.
- **U2. Passage and fresh entry.** The passage doc (E7) and the fresh-entry call disagree on
  whether a special on the start cell fires at area entry. Not resolved.
- **U3. Display in play.** Whether the message box shows the text correctly for every value,
  including 186-character strings and the `^` name substitution in `jt232`, is not shown by any
  run in the repo.
- **U4. Specials past 100.** Whether the engine ignores, clamps or reads past the table for a
  special byte of 101..255. The writer refuses; the engine is not checked.
- **U5. Placement.** The PoR-to-FRUA cell placement used by the tool is a fit (T4.7b, Doubts 6).
  This study does not test it.
- **U6. Stale doc.** [play-loop-wall.md](play-loop-wall.md) says Gap 1 and Look are unwired. The
  code says otherwise. Which one is current in the shipped build is not checked here.

---

## Tier C check (smallest in-engine check; not run)

The smallest check that settles U1 and most of (d), without any PoR data. It needs OpenUA
built and run in an emulator, which this study did not do. Run it only with the user's go-ahead
and the emulator policy in force.

**What to build (a synthetic design, from `tools/geo.py` and `tools/dsn.py`'s helpers):**

- One area, 4 x 4 or larger, with walls from `dsn.py`'s `_walled_room` pattern (so the first-person
  view has geometry), the `ART_BLOCK` art binding, and an entry point at a cell with no hook.
- Event 1: a message, `set_message(0, text_ids=[k])`, condition default, once-only **off**.
- Event 2: a second message with different text, once-only **off**.
- Event 3: a message with once-only **on** (`set_event` header with `once_only=True`).
- Cells A and B both hooked to event 1 (`special = 1`). Cell C hooked to event 2. Cell D hooked
  to event 3. Party starts on a fourth, unhooked cell.
- Optional, for U4 only: a second design with one cell's special set to 101, to see whether the
  engine reads past ENCR.

**The walk, and what each step tests:**

1. Walk onto A. Expect event 1's text. (tests (a), (d), (e))
2. Walk onto B. Expect event 1's text again. (tests (c): sharing)
3. Walk back onto A. Expect event 1's text again. (tests (d): fires on every entry)
4. Walk onto C. Expect event 2's text. (tests (a) with a second index)
5. Walk onto D twice, leaving between. Expect the text once, then nothing on the second landing.
   (tests the once-only bit, E6)
6. Stand on C and use Look. Expect event 2's text again. (tests the Look arm, E7)
7. Repeat step 1 with the start cell itself hooked. Expect the text at Play entry. (tests the
   fresh-entry call, E7 point 2; resolves U2 for the start cell)

**What to look at, without adding code:**

- The existing debug probes. `FRUA_CELLSCAN` logs `STEP row*100+col`, `special`, `facing`, and
  the event type for each special cell (`src/engine/boot.c:18349` onward). `FRUA_EVTPROBE` logs
  the event type and sound ids inside `l709e` (`boot.c:4778`). Build with those macros set
  (the debug log only prints under the macro).
- The message box text on screen, compared with the STRG text the tool wrote, for steps 1-7.
- For U4 only: the probe log for the 101 special, and whether it shows an event type read from
  beyond the table.

**Pass criteria, written before any run:**

- (c) passes if steps 1-3 each show event 1's text, with no error and no fallback text.
- (d) passes if step 3 shows the text again.
- The once-only check passes if step 5 shows nothing on the second landing.
- (e) passes if the text shown equals the STRG entry at `text_id - 1`.
- U2 is answered by step 7 for the start cell only. The passage case needs its own check.

A failed step does not prove the tool's model wrong. It may be a stale doc (U6), a display
fault (U3), or a placement fault (U5). Each would need its own check.

**Not covered by this check:** whether the PoR original shows the same text in the same cell
(N1, N4, N5 of [por-event-conversion-options.md](por-event-conversion-options.md)). That needs
a DOSBox-X comparison, which the user must approve first.

---

## Reproduce

No command is run by this study. Read-only references: the files named above. The test
`tests/test_por_frua_event_hook.py` checks that this note exists, has its required headings,
and that its relative links resolve. It does not check the engine claims.

`playable: false`.
