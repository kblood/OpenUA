# PoR graphics -> FRUA module: port plan

**Status: PLAN, 2026-11-24. Records no result. `playable: false`, `tier_c: not-run`.**

Decision (user, 2026-11-24): the goal is to port the ORIGINAL Pool of Radiance (PoR) graphics into the FRUA
module (design-local art, ADR-0011). FRUA stand-in art (wall-art option A) is not the starting point.
Greybox (`C:\Modding\GoldBox`) claims are leads; each one that matters is tested against the retail bytes
or the existing OpenUA results before it is relied on.

Retail install (read only, never write): `G:\Games\Pool of Radiance\POOLRAD`.
Outputs of runs go under `data/work/gfx-*/` (git-ignored). Retail payloads are never committed.

## Naming rules (keep parallel agents from colliding)

- New tools: `tools/gfx_*.py`. New tests: `tests/test_gfx_*.py`. New notes: `docs/gfx-*.md`.
  Not `por_*` (the `por_*` tools and notes are enforced by overview and index tests).
- Each task owns its files. Nobody edits `docs/por-notes-index.md`, `docs/por-evidence-status.md`,
  `docs/por-conversion-plan.md` or another task's files; the orchestrator does the bookkeeping.
- Synthetic test data only; real-install tests skip when the install is absent.

## Graphics classes in the PoR install

| Class | DAX files | FRUA target (to confirm, task G3) |
|---|---|---|
| Wall tiles + walldefs | `8X8D1-8`, `WALLDEF1-8` | design `8X8DB/8X8DC.CTL` wall sets |
| Event / encounter pictures | `PIC1-8`, `CPIC1-8`, `FINAL5`, `TITLE` | `CPIC*`, `BIGPIC` |
| Portraits | `HEAD1-8`, `CHEAD`, `BODY1-8`, `CBODY` | party / NPC pictures |
| Sprites and icons | `SPRIT1-8`, `COMSPR`, `ICON`, `SQRPACI`, `BACPAC` | combat icons, backdrops |
| Items | `ITEM1-8` | item icons |
| Dungeon / wilderness / random combat maps | `DUNGCOM`, `WILDCOM`, `RANDCOM` | combat backdrops (to confirm) |

## Status

Each row gives the task, the note it wrote, the tool it used, and the result as that note states it.
These are study and converter results, not port results (`playable: false` throughout).

| ID | Task | Note | Tool | Result (from the note) |
|---|---|---|---|---|
| G1 | Extraction inventory: PoR class -> Greybox loader -> OpenUA tool | `docs/gfx-extraction-inventory.md` | none (read-only inventory) | Read-only inventory; no decoded result |
| G2 | Greybox wall/renderer claims -> claim list with a test per claim | `docs/gfx-greybox-wall-claims.md` | none | Claim list; no test run |
| G3 | FRUA target formats per class; partial-library fallback (T4.1 Q1) | `docs/gfx-frua-target-formats.md` | none (reads `src/engine/boot.c`) | Study; Q1 answered in its section 3 |
| G3b | Portrait, icon and picture class targets | `docs/gfx-frua-portrait-targets.md` | none (reads `tools/art_convert.py`, `tools/dsn.py`) | Study; no port result |
| G4 | Wall-library GLIB writer, with per-id mode and 37-entry palette padding | `tools/gfx_glib_writer.py` docstring (no separate note) | `tools/gfx_glib_writer.py` | Writer; per-id and padding rules are in its docstring |
| G5 | Picture decode check over every picture class | `docs/gfx-picture-decode-check.md` | `tools/por_pic_decode.py` (existing decoder) | Check result; visual confirmation partial |
| G6 | Palette model: EGA16 -> FRUA CLUT per class | `docs/gfx-palette-model.md` | none | Study; records no result |
| G7 | Event-id/ECL claims from Greybox -> tests for the pre-registration | `docs/gfx-greybox-ecl-event-claims.md` | `tools/por_ecl.py`, `tools/por_ecl_text_diagnostic.py` (cited) | Analysis only; no claim accepted |
| G8 | Event-count re-run | `docs/por-event-count.md` | `tools/por_observed_events.py`, `tools/por_observed_text_table.py` (cited) | Re-count of existing outputs |
| W2b | Palette tests T1 and T2 on existing captures | `docs/gfx-palette-tests.md` | `tools/por_render_view.py`, `tools/por_h2_orphans.py`, `tools/por_observed_screen_class.py` (existing) | T1 INCONCLUSIVE; T2 SUPPORTED (walls) |
| W2c | Does PoR program the EGA palette (static search) | `docs/gfx-palette-disasm.md` | throwaway `dec16.py` (`data/work/gfx-palette-disasm/`) | No palette programming found; 32 of 71 OUT sites unresolved |
| W2d | PIC frame check, anim-plain vs anim-xor | `docs/gfx-pic-frame-check.md` | throwaway `pic_frame_check.py` (`data/work/gfx-pic-frame-check/`); imports `tools/por_pic_decode.py` | INCONCLUSIVE |
| W2e | Depth remap hazard check | `docs/gfx-depth-remap-check.md` | `tests/test_gfx_depth_remap.py` (pure-Python model) | Hazard real in the code, narrower than the palette note said |
| P1 | Piece partition | `docs/gfx-piece-partition.md` | `tools/por_render_view.py`, `tools/por_view_predict.py` (cited) | Test results; hypothesis-test-observation only |
| P2 | FRUA piece geometry | `docs/gfx-frua-piece-geometry.md` | `tools/wall_extract.py` (cited) | Analysis |
| P3 | Tile census | `docs/gfx-tile-census.md` | `tools/por_8x8d.py`, `tools/por_wall_art_counts.py` (cited) | Census, not a result |
| C0 | View assembler validator | `docs/gfx-view-assemble.md` | `tools/gfx_view_assemble.py` | Validator tool |
| C1 | PoR region render aid | `docs/gfx-por-region.md` | `tools/gfx_por_region.py` | Render aid; no piece cut |
| C2 | Front-wall cutter from PoR slices | `docs/gfx-cut-front.md` | `tools/gfx_cut_front.py` | Prototype |
| C3 | Side-wall cutter from PoR slices | `docs/gfx-cut-side.md` | `tools/gfx_cut_side.py` | Prototype |
| PC1 | PoR event pictures -> FRUA picture | `docs/gfx-pic-convert.md` | `tools/gfx_pic_convert.py` | Converter; frame 0 only |
| PC2 | PoR combat pictures -> FRUA per-id picture | `docs/gfx-cpic-convert.md` | `tools/gfx_cpic_convert.py` | Converter; frame 0 only; layout fixed to `[picture, picture]` after the layout trace (F1); colour 0/8 swap SUPPORTED on one picture from one encounter |
| E1 | ON_GOTO map | `docs/ecl-ongoto-map.md` | `tools/ecl_ongoto_map.py` | Pre-registered rule PASS (skip-exit branch rule): 16 of 20 comparable values match, shuffle p = 0.0001; the branch rule is a heuristic, 4 values mismatch (131, 133, 138, 144); static only |
| EV1 | Static event table | `docs/ecl-static-events.md` | `tools/ecl_static_events.py` | Static table and counts |
| - | ON_GOTO tests | `docs/gfx-ecl-ongoto-test.md` | `tools/por_ecl.py` (cited) | Static only; not run in the game |
| - | Layout trace (PIC and CPIC item layout) | `docs/gfx-picture-item-layout.md` | reads `tools/artview.py`, `tools/prequant.py` | Static source reading; nothing run |

## Still open

- **Tier C.** Not run. Gated on a machine with the build tools and the Mac release data.
- **PIC frames after 0.** Frame order and the XOR rule are unverified (`docs/gfx-pic-frame-check.md`).
- **Palette order, title and character-sheet captures.** None exist (`docs/gfx-palette-tests.md`, T1;
  `docs/gfx-palette-model.md` U1, U7).
- **Slice-choice assumption (claim 47).** Facet = slice is ASSUMED, and claim 47 is open
  (`docs/gfx-cut-side.md`, A1; `docs/gfx-piece-partition.md`, item 3b).
- **Facet 1-4 pieces and NONE pieces.** Facets 1-4 vary by set (`docs/gfx-frua-piece-geometry.md`, item 57).
  The cut notes write EMPTY placeholders (height 0, width 8) at unused indices (`docs/gfx-cut-side.md`).
- **Per-id wall id and picture id schemes.** The wall key is the wall id 1..16 (`docs/gfx-frua-target-formats.md`,
  section 1 notes). The picture id is a block-id placeholder (`docs/gfx-pic-convert.md`, item 1). CPIC ids
  repeat across files (`docs/gfx-cpic-convert.md`, conflict 3).
- **Branch rule for IF in the ON_GOTO walk.** The IF branch rule is a heuristic and changes the outcome
  (`docs/ecl-ongoto-map.md`, section 3.2).
- **CPIC opaque vs keyed, and the combat CLUT window.** Not settled (`docs/gfx-picture-item-layout.md`,
  sections 5 and 6).
- **Engine behaviour with partial piece sets.** A partial whole-file library blanks the omitted sets by static
  reading (`docs/gfx-frua-target-formats.md`, section 3). No runtime test has been run.

## Status 2026-11-28 (combat room, title, portrait in DOS FRUA)

Recorded in `docs/por-conversion-plan.md` T15.16-T15.20. Labels: OBSERVED = seen on a DOS screenshot; MEAS = measured on the files; HYPOTHESIS = not settled.

- **Combat room tiles (OBSERVED).** `DUNG1001.TLB` in the design folder draws PoR's combat room. The tile payload is planar by 4. The 0 and 8 palette entries are swapped for tiles (the 'swap' variant): with the identity map the field draws black, and with the swap it draws dark grey, which is closer to PoR's screen (82 % against 59 % of the box; the proportions still differ). Sets 2-5 reuse the same tiles (ASSUME; only set 1 is seen). `docs/gfx-d5-dungcom.md`, `docs/gfx-d5b-dungcom-dos.md`, `docs/gfx-d5c-combat-palette.md`.
- **Monster colours (MEAS).** The green figures in the swap runs are the PoR orc (`CPIC1003`), not stock monsters. Stock monsters are root `CPIC.TLB` (sha 425db34d). Whether the orc's colours come from its own palette or the root patch is not separated (HYPOTHESIS).
- **Title (OBSERVED).** PoR's title block (set 1 of `TITLE.TLB`) replaces the boot art in the work copy. It is a root file, so it belongs in the DOS root package, not in a design folder. `docs/gfx-d5d-title-portrait-dos.md`.
- **Portrait (OBSERVED).** The HEAD-over-BODY composite (`PICF1233`/`PICF1235`) draws on its event (text 131, the man with the pen). The earlier failure was a wrong event index (0-based 17 fires; the D5d binding used 2 and 18), not the file. `docs/gfx-d5e-portrait-cause.md`. Palette by eye only; the woman (text 136) is not tested.
- **Tool gap.** `tools/por_slice_route.py` cannot replay the stored orc route on the walls build (it refuses at key 2). Runs start on the event hook instead. Not fixed.

Still open for G-ART: party icons (CBODY), item icons (no FRUA slot), sprites, other monsters in DOS, combat sets 2-5 in DOS, the orc palette question above, and the area-7 wall residual.
