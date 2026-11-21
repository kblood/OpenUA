# tools/

Host-side tooling for the FRUA port. These run on the build host, not the
Atari.

## Python tooling

Most tools are pure standard library; `hfs_extract.py` needs `machfs`, and
`dis68k.py` shells out to `m68k-atari-mint-objdump`.

| Tool             | Needs           | Purpose                                |
|------------------|-----------------|----------------------------------------|
| `hfs_extract.py` | venv (machfs)   | List / extract a classic HFS volume.   |
| `dd_unsplit.py`  | --              | Reassemble a DiskDoubler split archive.|
| `appledouble.py` | --              | Extract a fork from AppleSingle/Double.|
| `rsrc_list.py`   | --              | List a Mac resource fork's contents.   |
| `dis68k.py`      | objdump         | Disassemble & annotate the CODE segments. |
| `rsrcpack.py`    | --              | Pack a resource fork into the FRSC archive. |
| `por_convert.py` | --              | Pool of Radiance source inventory, slice 1: read-only, not a playable conversion. See `docs/por-converter.md`. |
| `por_map.py`     | --              | Pool of Radiance GEO block -> normalized map + MAP-ONLY `.DSN` (geometry, no events/text/art), slice 2. See `docs/por-converter.md`. |
| `por_ecl.py`     | --              | Pool of Radiance ECL block framing decoder, slice 3: no semantics or event mapping. See `docs/por-ecl-decoder.md`. |
| `por_ecl_length_xref.py` | -- | Pool of Radiance ECL 0x80 length column: static cross-reference search over pinned GAME.OVR/START.EXE; reached writer of DGROUP 0x7085 is GAME.OVR:0x07526; static only, `playable: false`. See `docs/por-ecl-length-xref.md`. |
| `por_ecl_text_diagnostic.py` | -- | Pool of Radiance ECL 0x80 payload diagnostic using the PoR-retail-verified 6-bit codec; framing and screen-text binding remain unresolved (the byte count is code-evidenced). `playable: false`. See `docs/por-ecl-text-diagnostic.md`. |
| `por_ram_text_diff.py` | -- | Pool of Radiance RAM text diff, M3 observation only: NEW printable runs between two 1 MiB guest RAM dumps matched against the candidate 6-bit decodes of one ECL block; a hypothesis check, not a verified codec, `playable: false`. Outputs hold copyrighted game text: write them under `data/` only. See `tests/test_por_ram_text_diff.py`. |
| `por_walls.py`   | --              | Pool of Radiance wall census, slice 4: GEO slots x WALLDEF x 8X8D; every slot unresolved, no art binding. See `docs/por-converter.md`. |
| `por_loadpieces_census.py` | --    | Pool of Radiance LOAD_PIECES (0x37) batch census over ECL1-8, read-only, census only; no WALLDEF binding. See `docs/por-loadpieces-census.md`. |
| `por_loadpieces_trace.py` | --   | Pool of Radiance LOAD_PIECES (0x37) operand trace over ECL1-8, read-only, trace only: raw bytes, operand kinds, control-flow predecessors and block-local dataflow under a candidate base; no WALLDEF binding, playable: false. See `docs/por-loadpieces-trace.md`. |
| `por_loadpieces_handler.py` | --  | Pool of Radiance GAME.OVR 0x37 dispatch, handler and operand-parser static probe (stdlib 8086 decoder, pinned GAME.OVR hash): structure only, no opcode semantics; see companion far-call resolver, playable: false. See `docs/por-loadpieces-handler.md`. |
| `por_farcall_resolve.py` | --     | Pool of Radiance GAME.OVR far-call to VROOMM stub probe using pinned START.EXE/GAME.OVR: two 0x2b stub candidates under an unverified address model; parser linkage unproven, playable: false. See `docs/por-farcall-resolution.md`. |
| `por_gamelink.py` | -- | OpenUA-local DOSBox-X GameLink v4 status, key, framebuffer and guest-memory client; single-process guard, no emulator launch, guest-memory writes only via the guarded `poke` (two fixed windows, flag-gated CLI), no live PoR capture, playable: false. See `docs/por-gamelink-client.md`. |
| `por_dosbox_run.py` | -- | OpenUA-local launcher for the DOSBox-X copy: `plan`, `start`, `stop` with refusals (other dosbox-x running, writable retail mount, foreign PID). Untested against a live run; headless mode cannot load a state. See `docs/por-runtime-harness.md`. |
| `por_dosbox_ui.py` | -- | OpenUA-local DOSBox-X Win32 menu driver (`menu`, `command`, `select-slot`, `load-state`, `window-shot`) for one PID: identity-checked, menu ids looked up by text, dangerous items refused, no focus needed. Untested live; synthetic tests only. See `docs/por-runtime-harness.md`. |
| `por_m1_capture.py` | -- | M1 gate: visible DOSBox-X start, load a save state through the menu, capture window and guest RAM, stop only our PID, honest `capture.json` (loaded true/false). Untested live until the orchestrator runs it. See `docs/por-runtime-harness.md`. |
| `por_survey.py` | -- | OpenUA-local scripted survey for the DOSBox-X harness: starts a visible DOSBox-X we own (or attaches with `--no-start --pid`), loads the slot, sends keys by PostMessage, writes a window PNG and optional 1 MiB RAM dump per step plus `survey.json`; stops only its own PID. Untested live; synthetic tests only. See `docs/por-runtime-harness.md`. |
| `por_coverage_matrix.py` | -- | Read-only inventory of every retail PoR file (DAX blocks decoded or failing), with decoder, status and milestone per row. Inventory only, playable: false. See `docs/por-coverage-matrix.md`. |
| `por_candidate_procs.py` | --     | Pool of Radiance GAME.OVR far-call candidate procedures: control flow, BP-relative stack accesses, handler push counts and arity against the zero-skew targets and a labelled ±8 skew sweep; pinned GAME.OVR/START.EXE, no resolution, playable: false. See `docs/por-candidate-procs.md`. |
| `por_int3f_handler.py` | --     | Pool of Radiance START.EXE INT 3Fh install-site locator: the two vector-set sites, their handler offsets and enclosing routines; handler CS base and stack effect not established, arity verdict conditional, pinned START.EXE/GAME.OVR, playable: false. See `docs/por-int3f-handler.md`. |
| `por_int3f_runtime_capture.py` | -- | Verify a DOSBox-X INT 3Fh runtime capture against pinned PoR START.EXE, place captured windows with relocation handling, and decode handlers; startup only, no ECL dispatch or gameplay claim. See `docs/por-int3f-runtime-capture.md`. |
| `por_int3f_live_probe.py` | -- | Verify DOSBox-X snapshots of live START.EXE INT 3Fh handler entries and far-call targets against pinned PoR files; current startup calls reach a `retf` stub, with no `0x37` dispatch claim. See `docs/por-int3f-live-dispatch.md`. |
| `por_runtime_capture_plan.py` | -- | Pool of Radiance DOSBox-X runtime-capture readiness and CS:IP plan; static checks only, never launches the emulator, performed: false, playable: false. See `docs/por-runtime-capture-assessment.md`. |
| `por_8x8d.py`    | --              | Pool of Radiance 8X8D block format check (DAX standard frame, item count) and palette-index decode, slice 5: passing blocks only, playable: false, no tile binding. See `docs/por-8x8d-blocks.md`. |
| `por_wall_candidates.py` | --      | Pool of Radiance WALLDEF candidate previews, slice 6: CoK `B*10+k` pairing and raw-index reading only; HYPOTHESIS-UNVERIFIED, playable: false, out-of-range indices reported. See `docs/por-wall-candidates.md`. |
| `por_index_relation.py` | --       | Pool of Radiance WALLDEF -> 8X8D index relation, slice 7: scores raw, CoK set-offset and naive-subtraction readings against the paired 8X8D block; HYPOTHESIS-COMPARISON-UNVERIFIED, selects no reading, playable: false, no previews. See `docs/por-index-relation.md`. |
| `por_mapping_gate.py` | --         | Pool of Radiance WALLDEF -> 8X8D mapping gate, slice 8: evaluates explicit validity gates over slice-7 hypotheses; unresolved on current evidence, binds no art, playable: false. See `docs/por-mapping-gate.md`. |
| `por_pipeline.py` | --         | Pool of Radiance one-run pipeline over a user install: GEO map-only designs from an explicit plan, and optional `--with-ecl-text` ECL census + unaccepted text diagnostic; playable: false. See `docs/por-converter.md`. |
| `por_dsn_load_smoke.py` | -- | Loader-equivalent host checks for a generated `.DSN` folder (required files, start-area addressability, exact GEO size and parser acceptance); the Atari engine is not run, so runtime load is not claimed. See `docs/por-dsn-load-smoke.md`. |
| `por_save_state_probe.py` | -- | PoR-only byte observations from the two pinned SAVGAM saves; candidate fields and CHRDAT sidecar names only, not a full save schema, new-game start, runtime state or GEO mapping. See `docs/por-save-state-probe.md`. |
| `por_area_evidence.py` | --   | Pool of Radiance GEO map-load evidence probe: GEO literal's layout owner located (GAME.OVR:0x2F6FF, the WALLDEF wrapper, not a GEO loader; the GEO fill at 0x2F9BE reads the literal); WALLDEF layout owner at 0x2EEF4 is a layout candidate only; block-to-area and start entry not established, no mapping, playable: false. See `docs/por-area-evidence.md`. |
| `por_ecl_opcode2d_probe.py` | -- | Pool of Radiance ECL 0x2D handler at GAME.OVR:0x3A15: static control and dataflow trace only; far callees unresolved, dispatch-key and opcode semantics not established, no events or mappings, playable: false. Greybox route label is a cross-check only. See `docs/por-ecl-opcode2d-probe.md`. |
| `por_ecl_fixup_entry_probe.py` | -- | Pool of Radiance START.EXE caller/entry probe for the overlay fixup loader (0xA97E) and ES at the store 0xAC7B: partly byte-exact chain, ES and delta unestablished, 0x0824 hypothesis only, no mappings, playable: false. See `docs/por-ecl-fixup-entry-probe.md`. |
| `por_wall_render_probe.py` | -- | Pool of Radiance WALLDEF/8X8D render-path static probe: name literals, layout owners and 780/156 record-size immediates only; no renderer caller, slot-to-8X8D index, set/bank or relocation established, no wall mapping, playable: false. See `docs/por-wall-render-probe.md`. |
| `por_view_tiles.py` | -- | Pool of Radiance DOSBox-X view screenshot -> 320x200 EGA frame -> 11x11 cells of the first-person view, each cell reported against exact 8X8D tile bytes (observation only: binds no wall slot, playable: false; flat cells matching many tiles are not evidence of a binding). |
| `por_explore.py` | -- | OpenUA-local adaptive explorer for the DOSBox-X harness: walks the reachable cells of the loaded save's area (DFS, position and GEO block via GameLink), records the 88x88 first-person view per (cell, facing) to `views.jsonl`, measures the N/E/S/W move deltas and stops on any anomaly; observation-only, playable: false, synthetic tests only. See `docs/por-runtime-harness.md`. |
| `por_synth_survey.py` | -- | OpenUA-local synthetic-area survey for the DOSBox-X harness: starts a visible DOSBox-X we own, loads the slot, and for each sample (a GEO block, a cell, a facing) pokes the block and the position into the emulator's RAM (GameLink poke, only inside POKE_WINDOWS, read back; the survey itself pokes only 0x3DA10 and 0x1B4AD..0x1B4AF, never 0x1B4B1, although its report's `caps.poke_windows` lists all three windows), presses `left` and reads the view into `views.jsonl` (por_explore schema, plus `geo_block` = the sample's block and `synthetic: true`); edits emulator RAM, playable: false, observation_only, synthetic tests only. See `docs/por-runtime-harness.md`. |
| `por_event_probe.py` | -- | OpenUA-local event probe for the DOSBox-X harness (milestone M3, text codec): for each cell of a cells JSON (block, x, y, facing) it pokes the GEO body and an approach position into the emulator's RAM (GameLink poke, only inside POKE_WINDOWS, which has three windows since T2.22c: the third, 0x1B4B1, is the event-id candidate byte added for `--extra-poke`; read back), presses `left` then `up`, and records the window PNG and the 1 MiB guest RAM before and after into `events.json`, `shots/` and `ram/` (default cap 60 dumps); an abnormal screen gets `--after-keys` once, then por_explore's recovery chain; `--after-keys-always` presses them once after every successful `up` too (3 dumps per cell, for encounter screens that look normal to the menu-mask check); PROBE, edits emulator RAM, playable: false, observation_only; synthetic tests only (live runs were made by the orchestrator, outside the tests; `--reload-each-cell` live-tested 2026-11-20/21, about 10 runs, no reload failures; `--extra-poke` live-tested 2026-11-20 on 2 cells x 2 conditions, allow-list 0x1B4B1 and the GEO buffer only; not validated for any other use). See `docs/por-runtime-harness.md`. |
| `por_area_save.py` | -- | Pool of Radiance save patcher, OBSERVED-LIVE for area 2 -> area 4 only: writes a COPY of the retail SAVGAMA/J.DAT (+ `.json` sidecar) with the area digit, GEO block, WALLDEF sets, embedded ECL init and party pose patched; the template is verified byte-for-byte and the install is read-only; playable: false. See the tool docstring. |
| `por_view_geo_correlate.py` | -- | Observation-only: correlates `por_explore.py` views with the GEO walk geometry at each cell and facing (forward/left/right slots, first non-passable stop); reports tuple groups and their determinism, 8x8 tile ids, slot-effect tables, minimal pairs and an optional held-out count. Binds no wall slot, playable: false. |
| `por_view_predict.py` | -- | Hypothesis test, observation-only: transcribes the CoK/COAB Far-Mid-Near wall walk and predicts the relocated WALLDEF tile id per view cell from GEO + WALLDEF, then scores predicted ids against observed 8x8 cells (both off-map modes; H2 routing checks against 8X8D). Binds no wall slot, playable: false. Multi-record WALLDEF blocks need `--wd-spill` (default off; hypothesis from CoK note section 3.2); `--wd-setN none` leaves a set empty. |
| `por_h2_shift.py` | -- | Hypothesis, observation-only: for each symbol set, the histogram of `id - tile index` over the function-verdict ids that have a candidate in the paired 8X8D bank block (modal shift vs the predictor's `SYMBOL_SET_FIX`), with out-of-bank and no-candidate ids listed apart. Binds no wall slot, playable: false. |
| `por_h2_orphans.py` | -- | Hypothesis, observation-only: for each no-candidate (orphan) function id of por_h2_shift, compares the observed 8x8 cell pixel by pixel with the predicted bank tile (`id - SYMBOL_SET_FIX[s]`) and tests whether one colour key explains every differing pixel; zero-difference control on in-bank ids. Binds no wall slot, playable: false. |
| `por_view_residual.py` | -- | Hypothesis, observation-only: explains the two residuals of the walk test. For each inconsistent predicted id, lists every occurrence with the walk piece/slot, pass, distance, GEO edge (slot/door), party pose and bank checks (0xD wildcard, neighbour ids, any tile), and scores each feature by purity; for the mispredicted non-uniform background cells, classifies them (tile-with-key, near-predicted-drawn, ceiling-floor-edge, other). Binds no wall slot, playable: false. |
| `por_wall_binding.py` | -- | Candidate table, observation-linked (M2): one row per record x set position (1..3) x slot over every WALLDEF{1..8} block, with relocated id, tile index into the paired 8X8D bank, and a rule status (empty / in-bank / out-of-bank / no-bank); surveys (`--survey DIR:AREA:S1,S2,S3[:spill]`) add per-row observed status (consistent / mismatch / inconsistent / unobserved). Binds no wall slot, playable: false. |
| `por_render_view.py` | -- | Hypothesis renderer, observation-only (M4): draws the 88x88 first-person view from GEO, party pose, the three WALLDEF sets, the 8X8D banks and a learned per-row background (H1 walk, H2 id-to-tile routing, H3 0xD underlay, H4 background), then pixel-diffs each view against the capture (exact-view, cell and pixel match; mismatch classes; worst views; optional side-by-side PNGs). Binds no wall slot, playable: false. |

`macrsrc.py` (resource-fork reader) and `mactraps.py` (A-line trap names) are
shared modules, imported by the tools above rather than run directly.

Set up the virtualenv once — `machfs` for `hfs_extract.py`, `pytest` for the
test suite (`make test`):

```sh
python3 -m venv tools/.venv
tools/.venv/bin/pip install machfs pytest
```

Run venv tools with `tools/.venv/bin/python3`; the rest with plain `python3`.
`tools/.venv/` is git-ignored. The suite under `tests/` builds synthetic
fixtures, so it needs no real game data; run it with `make test`.

`docs/mac-release.md` covers how the unpacking tools chain together;
`docs/decompilation.md` covers `dis68k.py` and the disassembly model.

## rsrcpack

`rsrcpack.py` packs a Mac resource fork into the flat FRSC archive the
Resource Manager shim (`compat/resources.c`) reads at runtime (ADR-0007).
`appledouble.py` unwraps the fork from an AppleDouble file upstream.

```
rsrcpack.py <resource-fork> -o frua.rsc
```

## FRSC archive format

Version 1. All multi-byte fields are **big-endian** (matches 68k and the
original Mac resource data, so resource bodies are copied verbatim).

```
Header (16 bytes)
  +0   char[4]   magic  "FRSC"
  +4   uint16    format version (1)
  +6   uint16    entry count N
  +8   uint32    offset to the entry table
  +12  uint32    reserved (0)

Entry table  —  N x 16 bytes, sorted by (type, id) for binary search
  +0   char[4]   resource type   (e.g. 'DLOG')
  +4   int16     resource id
  +6   uint16    attributes      (resource flags from the fork)
  +8   uint32    data offset     (from start of file)
  +12  uint32    data length

Resource data
  Raw resource bodies, concatenated in entry-table order.
```

Resource *names* (Mac resources may be named as well as numbered) are not
stored in version 1. If a named lookup turns out to be needed, append a name
table and bump the version.
