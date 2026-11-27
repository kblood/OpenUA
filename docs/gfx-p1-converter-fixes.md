# G-ART P1: converter picture fixes (byte 7, the binding table, the overland guard)

**Status: 2026-11-27. Static work only: no DOS run, no window, nothing committed. Default output of every
converter is unchanged (see section 5).** Workstream P1 of PLAN P (`docs/por-conversion-plan.md`).

Labels: **OBSERVED** = seen in a DOSBox-X run or read from code here (path given). **MEAS** = measured from a
file here. **ASSUME** = a reading, not checked. **HYPOTHESIS** = not settled by a run.

## 1. What changed

| file | change | default |
|---|---|---|
| `tools/geo.py` | `set_message` and `set_combat` take `picture`: a pic id 1..239 writes byte 6 = id and byte 7 bit 7 (`art_byte_for_picture`). New `ART_PIC_BIT`, `PIC_ID_MAX`. | `picture=0` writes byte 6 = 0 and byte 7 = 0, byte-identical to before |
| `tools/gfx_pic_binding.py` (new) | the binding table: load, validate, resolve, stock-id and per-id-file checks | no table = no picture |
| `tools/por_text_event.py` | `--pic-bindings FILE`, `--frua-install DIR`; `build_geo_bytes(..., picture=0)`; report key `pic_binding` and a `picture-bytes` check only when a binding applies | no `--pic-bindings` = unchanged |
| `tools/por_encounter_events.py` | `--pic-bindings FILE`; `apply_encounters(..., pic_table=None)`; `verify` now compares the picture and byte 7 to the record instead of "0"; report key `pic_binding` only when given; the loss line "Picture: picture = 0" is replaced only when a binding applies | no `--pic-bindings` = unchanged |
| `tools/por_to_frua.py` | `--dax-area N --frua-area M` (split form), `--allow-overland`; `--area` keeps its meaning and output; the overland guard | `--area N` = unchanged output |
| `tests/test_gfx_p1_converter.py` (new) | 64 synthetic tests (section 6) | - |

Not changed: `tools/por_game_module.py` (see section 7), `tools/gfx_event_picture.py`, `docs/geo-format.md`.

## 2. The byte-7 rule (the arm)

Event byte 6 is the picture id (0 none; 1..239 a PIC id; 240 and up a bigpic). Byte 7 bit 7 selects the arm
in `l442e` (`src/engine/boot.c`):

- bit 7 **set** (byte 7 = 128 for a plain picture): the id goes to the PIC slot and loads `PIC%c1%03d.TLB`.
- bit 7 **clear** (byte 7 = 0): the id goes to the SPRIT slot and loads root `SPRIT.TLB`.

**OBSERVED (W1, W2, W-S1 in `docs/gfx-a4h-event-picture-arm.md`):** a picture with byte 7 = 128 is drawn;
a byte-7 = 0 event with byte 6 = 1 draws a sprite. **MEAS:** before this change every converted event had
byte 6 = 0 and byte 7 = 0, so no converted picture could reach the PIC arm.

`geo.art_byte_for_picture(picture, art_byte)`: bit 7 is set for 1..239, bits 0-6 are kept, and a picture of
240 or more does not set the bit (a bigpic is another path, not bound here). Ids 240..255 are refused by the
binding table.

## 3. The binding table (`openua.pic-bindings`, version 1)

JSON object. Top-level keys: `schema` (must be `"openua.pic-bindings"`), `version` (must be `1`),
`bindings` (a list), optional `description`. No other top-level key is accepted.

```json
{
  "schema": "openua.pic-bindings",
  "version": 1,
  "bindings": [
    {"text": "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.", "pic": 235, "note": "PoR block 4, DOS form"},
    {"encounter": "orc-129-11-0", "pic": 236},
    {"event": 7, "pic": 237}
  ]
}
```

Each binding has **exactly one** event key and a `pic`:

| key | matches | how |
|---|---|---|
| `text` | a text (message) event | the PoR text the converter decoded from the install; compared upper-case with whitespace collapsed |
| `encounter` | an encounter (combat) event | the `id` of the encounter manifest entry (`tools/por_encounter_events.py`) |
| `event` | the GEO event slot the converter writes | integer 0..99 (the slot index in that GEO) |

`pic` is an integer **1..239**. Refused: 0 (leave the row out instead), 240..255 (bigpics), booleans, floats,
strings. `note` (optional) is kept in the report. Unknown keys are refused.

Rules:

- A row that matches no event in a run is listed under `unused` in the report. This is not an error: one
  table can serve several areas.
- Two rows that match the same event with different pictures are refused. With the same picture they are
  accepted.
- A duplicate key (the same text, encounter or event listed twice) is refused at load.

**Warnings (never refusals)**, in the report under `warnings`:

- **Stock id.** If the picture id is in a stock PIC master (`DISK2\PICA.TLB` .. `PICF.TLB`, id table read
  only), the PIC arm draws the **stock** picture. **OBSERVED (A4h W1):** stock PICA item 4 is drawn for
  byte 6 = 4, byte 7 = 128, with no per-id file. So a PoR picture bound to a stock id shows the wrong
  picture. The check runs only when the FRUA install is known: `--frua-install` or `OPENUA_FRUA_DOS`. Without
  it the report says `skipped: ...`.
- **Missing per-id file.** For a non-stock id, the design folder needs `PIC<letter>1<id:03d>.TLB` (band letter:
  A < 76, B < 138, C < 164, D < 193, E < 227, F otherwise). **OBSERVED (A4h W2):** a design-local
  `PICF1235.TLB` works in the PIC arm. **HYPOTHESIS:** without it a non-stock id fails in DOS. This check only
  warns when the design folder's file list is known (the converters know it).

Band 200..226 is not free: PICE and PICF hold it. Free ids in no stock master (A4h, MEAS): 1, 5, 6, 10..15,
18, 19, 21..25, 29, 31, 32, 35..38, 40, 42..45, 48, 50..56, 59..66, 68, 69, 72, 74, 76..79, 82..86, 89..91,
93, 95..97, 99, 100, 104, 107, 108, 110, 111, 114..116, 125, 127, 232..239. Choosing and converting the
ids is workstream P2, not this change.

## 4. How to run

```sh
# text (message) event, with an optional binding table
python tools/por_text_event.py --design <dir with POR<A>B<B>.DSN> --gate-json <text-gate.json> \
  --install "G:/Games/Pool of Radiance" --cell X,Y --out data/<new-dir> \
  --pic-bindings data/<pics>.json --frua-install "G:/Games/Unlimited Adventures"

# encounter (combat) events, with an optional binding table
python tools/por_encounter_events.py --design <dir with GEO<area>.DAT> --area 10 \
  --out data/<new-dir> --manifest <manifest.json> --pic-bindings data/<pics>.json

# one area, split: PoR GEO2.DAX written as FRUA area 6 (start area 6, design POR6B20.DSN)
python tools/por_to_frua.py --install "G:/Games/Pool of Radiance" --dax-area 2 --frua-area 6 \
  --block 20 --start 15,4,6 --out data/<new-dir>

# the single-number form, unchanged
python tools/por_to_frua.py --install "G:/Games/Pool of Radiance" --area 2 --block 20 --out data/<new-dir>
```

The output folder must be new or empty and lie inside a folder named `data`, as before. Without
`--pic-bindings` the event converters write exactly what they wrote before.

## 5. The area numbers and the overland guard

- **Split form** (`--dax-area N --frua-area M`): N is the PoR `GEO<N>.DAX` source; M is the FRUA area. The
  design is `POR<M>B<block>.DSN`, its file is `GEO<M>.DAT`, and GAME001's start area is M. The title is
  `PoR GEO<N> block <B> as area <M>`. `--area` cannot be combined with the split form, and the split form needs
  both options.
- **Guard**: a split M of 1..4 is refused, with the reason (overland; DOS fails at 0,0, as A4h observed),
  unless `--allow-overland` is given. A split M of 0 or above 999 is refused.
- **`--area N` (unchanged)**: the output is the same as before, including for N = 1..4 (the existing
  `--area 2` tests pin that). For N = 1..4 the command prints a warning on stderr. The warning is not added to
  the manifest, so `manifest-used.json` and the loss report are unchanged.

  This is a choice, not something the spec required: the brief asked for both "a guard when the chosen FRUA
  start area is < 5" and "`--area` keeps its current meaning and output". A refusal for `--area` would break
  the second. If the user wants `--area 1..4` refused too, that changes the output of `--area` and needs a
  decision.

## 6. Tests

- `tests/test_gfx_p1_converter.py`: **64 passed, 0 skipped** (one real-data test: the stock `PICA.TLB` holds id
  4, MEAS, skipped without the install). It covers: byte 6/7 of both setters (only bytes 6 and 7 change; the
  default is byte-identical); the table schema and its refusals; resolve by text, encounter and event; conflicts
  and duplicates; the stock-id and per-id-file warnings (synthetic HLIB masters); `--pic-bindings` in both
  converters, with the GEO diff limited to event 0 bytes 6-7 and the unused and warning reports; the split form,
  the overland refusal for 1..4 and `--allow-overland`; `--area` output unchanged; the option errors.
- Existing suites run with `OPENUA_FRUA_DOS` and `OPENUA_POR_INSTALL` set (one pytest run at a time):
  - the 10 suites that cover the touched files (`test_por_to_frua`, `test_por_text_event`,
    `test_por_encounter_events`, `test_geo`, `test_geo_axis`, `test_geo_editor_roundtrip`,
    `test_geo_sweeptest_guard`, `test_por_game_module`, `test_por_game_module_walls`,
    `test_gfx_a4g_event_pic`): before the change **416 passed, 4 skipped, 1 failed**; after the change
    **416 passed, 4 skipped, 1 failed** (the same counts), plus the new file: **480 passed, 4 skipped, 1 failed**.
    The one failure is `test_strg_reencode_is_byte_exact_vs_ssi` (section 8), which fails before and after.
  - a broader run of about 44 files (the above, plus `test_dsn`, the `gfx_a2b/a2c/a3e` tests, and the `test_por_*`
    files that import geo or the converters, including `test_por_frua_event_census` and
    `test_por_tools_overview`), with the new file included: **1603 passed, 5 skipped, 2 failed**. The two are
    `test_strg_reencode_is_byte_exact_vs_ssi` (pre-existing) and
    `test_por_group2_wall_census.py::test_real_porslice_areas_10_and_11_match_the_manifests` (section 8).
  - During the work, one assertion did break: `test_manifest_used_records_exactly_what_was_applied` failed
    because my first version added the legacy overland warning to the manifest's overrides. The warning now goes
    to stderr only, and that test passes again.

## 7. What is not done

- **`tools/por_game_module.py` does not consume the table.** Its only event writer is the observed-text path
  (`--observed-events`), which goes through `tools/por_observed_events.py` and `_a1.py`. Those are outside P1's
  owner files, so no picture is passed there. The binding reaches the module through the two event converters
  (`por_text_event`, `por_encounter_events`), which are what the module build layers on. The brief said
  "por_game_module or por_to_frua"; neither writes events itself, so this is the nearest fit, and it is a
  deviation to confirm.
- **`por_to_frua` takes no binding table** (it writes no events). The guard and the split are its change.
- **Not checked here:** whether the engine draws a converted PoR picture correctly (no DOS run); whether a
  PoR picture's palette is the right one (A4h section 4 is the only evidence, and A4g's five-index claim is
  not reconciled); which ids to use (P2).
- **`tools/gfx_event_picture.py`** already has the corrected byte-7 premise (T14.32). Not touched.
- **`docs/geo-format.md:191`** still says bit 7 = "sprite" (the A4h note; not in P1's files). Not touched.

## 8. Known failures in the existing suites (not caused by P1)

- `tests/test_geo.py::test_strg_reencode_is_byte_exact_vs_ssi`: fails before and after the change. It reads a
  real SSI area file of 12,804 bytes where `geo.py` expects 12,962. Not a P1 path.
- `tests/test_por_group2_wall_census.py::test_real_porslice_areas_10_and_11_match_the_manifests`: asserts the
  HDR art sets of the real work copy `data/work/frua-dos/game/PORSLICE.DSN/GEO010.DAT`, which reads
  `[14, 15, 16]` (expects `[5, 12, 16]`). That file was last written at 07:08 on 2026-11-27, before this change.
  P1 never writes under `data/`; its tests use `tmp_path`. It is a data-state failure from another workstream.
  Not run against the pre-change code (no stash or checkout allowed), so this rests on the file's mtime and
  the code path, not on a before/after run.

## 9. Files

- New: `tools/gfx_pic_binding.py`, `tests/test_gfx_p1_converter.py`, `docs/gfx-p1-converter-fixes.md` (this note).
- Changed: `tools/geo.py`, `tools/por_text_event.py`, `tools/por_encounter_events.py`, `tools/por_to_frua.py`.
- Not changed: the plan, index, overview and evidence docs; `data/` (git-ignored); no commit.
