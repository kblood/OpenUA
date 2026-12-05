# G-ART T-Q8: static replay of the stored orc route on the walls build (round Q)

**Status: option (a) done, static only. No DOS run, no window touched, nothing committed. `playable: false`.**
`tools/por_slice_route.py` is NOT edited (por_* file, not owned this round).

Labels: **OBSERVED** = seen in a DOS screenshot or log (path given); **MEAS** = computed from a file here;
**ASSUME** = taken without proof; **HYPOTHESIS** = not settled.

## 1. Result in brief

1. **MEAS.** The refusal is a wall-id rule in `por_slice_route.wall_class`, not the turn rule and not the byte order.
   A wall byte whose high nibble is 0 but whose low nibble (attribute) is non-zero is class `unknown`, so the
   edge is refused. The walls build has such a byte on the S edge of cell (col 4, row 14), which the stored route
   walks on key 2.
2. **MEAS.** A replay that treats wall id 0 as open (whatever its attribute), with bytes read in geo-format order
   N,E,S,W and `left` = facing-2, walks `R_A3_orc_fight_only` (25 keys) from the area-2 start (readout 15,4 W)
   to **13,1 facing W** and fires **only event 17** (type 1, combat). Both match `routes.json` exactly.
3. **OBSERVED (the anchor, from D5e, not re-run here).** DOS reached 13,1 and fired the orc combat with this route
   (`data\work\frua-dos-shots\D5e\V1-06-after-route.png`, D5e section 4).
4. **Tool written:** `tools/gfx_q8_route_replay.py` (self-contained; its own wall rule; `geo.py` only).
   **Tests:** `tests/test_gfx_q8_route_replay.py`, **19 passed** (16 synthetic + real-data, none skipped).
5. **Not fixed, found on the way:** `tools/gfx_p11_dos_route.py` uses the same `psr.wall_passable`, so it refuses
   the same edge (section 5). Its docstring says "high nibble 0 = open", which its code does not do.
6. **Does not replay:** the stored route `R1_orc_text_then_orc_fight` (90 keys) refuses at key 22 on a wall id 15 edge
   (section 4). The cause is not settled.

## 2. Why `por_slice_route.py` refuses (MEAS, scratch replay outside the repo)

Start: entry point 0 of the walls build GEO010 (sha 63ef63de, `data\work\frua-dos-backup-D5e\PORSLICE.DSN\GEO010.DAT`)
is (row 15, col 4, facing 6), i.e. readout (x=15, y=4) facing W, which is `START` of `por_slice_route` (`START_frua` (4,15,6)).
The stored route is `data\work\gfx-T15b\keys\routes.json`, `R_A3_orc_fight_only`, keys `up left up up up left left left up left left left up up up up up left left left up left up left up`.

| key | token | at (col,row,facing) | edge byte read | `por_slice` says | DOS |
|---|---|---|---|---|---|
| 0 | up (W) | (4,15,W) | 0x00 (id 0) | open, moves to (4,14) | moves (route) |
| 1 | left | (4,14,W) -> S | - | turn | turn |
| 2 | up (S) | (4,14,S) | **0x0F** (id 0, attribute 15) | **refused**: class `unknown` | moves to (5,14) |

`por_slice_route.wall_class(0x0F)` returns `unknown`, and `wall_passable(0x0F)` is False (MEAS, re-run here).
`wall_class` reads the high nibble as the wall id, but accepts only the whole byte 0 as "open". So id 0 with any
attribute is "unknown". The refusal at key 2 under both turn rules follows from this byte alone (under `f+2` the
walk faces N at (4,14), whose N byte is 0xEB, and refuses there at key 2 as well).

Alternatives checked, both refuted by this route:

- **Turn rule.** `left` = facing-2 replays the whole route; `left` = facing+2 refuses at key 2 (N edge 0xEB).
- **Byte order.** The T15.8 reading (W,S,E,N, from the POR6B1 GEO006 shared-edge agreement) refuses at key 0 on
  the walls build (W byte 0xEB). The geo-format order N,E,S,W (`docs/geo-format.md`, `edge/2`) is the one that works.
  The T15.8 reading was a hypothesis about a PoR design and is not contradicted for GEO006; it is refuted here for GEO010 only.

Other reasons a `por_slice` replay could still fail on this build (checked, **none occurs on this route**):
the edge on the far side of every step is passable (13 of 13 far-side checks agree, section 3); no id-1 secret
door, no id-14/15 edge is crossed on the route.

## 3. The rule the replay uses (`tools/gfx_q8_route_replay.py`)

- Readout frame: (x = row, y = col); facing 0=N 2=E 4=S 6=W; `up` = one step forward, `left` = facing-2,
  `right` = facing+2 (the `gfx_p11_dos_route.py` frame, checked against DOS by that tool's own probes, OBSERVED there).
- Wall byte for the facing: `cell(col, row)[facing // 2]`, order N,E,S,W (`--order nesw`, default).
- Wall id = high nibble. **id 0 = open (any attribute).** id 1 = secret door: passed, and DOS then loses the next
  key (`A SECRET DOOR!` swallowed the next key, OBSERVED T15e B02, as cited in `tools/gfx_p11_dos_route.py`).
  Any other id (14 solid, 15 blocked, unseen ids) refuses the key, and the replay stops with the key index.
- `enter` is a dismiss and does not move. A hook is special byte N = event index N-1 (`docs/geo-format.md`).
- Diagnostic only, not used to refuse: the far-side byte of each moved edge must also be passable.

## 4. Results (MEAS; DOS anchor OBSERVED in D5e)

| route | result on the walls build | recorded | match |
|---|---|---|---|
| `R_A3_orc_fight_only` (25 keys, nesw, left=f-2) | end (13,1) facing W; fires event 17 type 1 at (13,1), key 24 | end 13,1; fires event 17 at 13,1 | **yes** |
| `R_A3`, `--order wsen` | refused at key 0 (wall id 14, byte 0xEB) | - | refuted |
| `R_A3`, `left` = facing+2 | refused at key 2 (wall id 14, byte 0xEB, facing N) | - | refuted |
| `R1_orc_text_then_orc_fight` (90 keys) | refused at key 22: (9,2) facing W, wall id 15 (byte 0xFF) | end 13,1; fires events 4,5,5,9,5,5,4,17 | **no** |

The R1 cause is **not settled**. Either the R1 keys were recorded on a different geometry (the T15b route may have
come from a different design), or the id-15 edge is a real block that R1 crossed in a build with different walls.
HYPOTHESIS, not tested. Only
`R_A3_orc_fight_only` is needed for the orc combat; R1 is left as a documented non-replay.

## 5. Finding outside T-Q8's files: `tools/gfx_p11_dos_route.py` has the same defect (MEAS)

Its `passable(g, x, y, f)` calls `psr.wall_passable(g.cell(y, x)[f // 2])`. So it refuses the same id-0-with-attribute
edges: `p11.passable(g, 14, 4, 4)` is False on the walls build (the byte 0x0F), while `tools/gfx_q8_route_replay.py`
treats it as open and walks it in DOS. Consequence: planned routes from `gfx_p11_dos_route.py` can detour around, or
fail on, edges the game allows. Not edited this round: it is an existing tool with defaults that other designs rely on,
and changing `passable` changes its output. **Decision for the orchestrator:** either (i) make `gfx_p11_dos_route.passable`
use the id-0 rule (with covering tests and the P11 route tests green), or (ii) keep it and use
`gfx_q8_route_replay.py` for replays on the walls build.

## 6. Not done, and limits

- **No DOS, no window, no stop** (0 used). The DOS anchor is D5e's observation (section 1, item 3); this task did not re-run it.
- Option (b) (a DOS recorder) is **not needed**: the static replay reproduces the stored route. No recorder was written.
- The replay checks a stored key list. It does not re-plan from a DOS readout, and no planner was built on the new rule
  (section 5 is the planner's status).
- The secret-door swallow rule is coded from the earlier observation (T15e B02) and is **not exercised** by any route
  here, because no id-1 edge is crossed.
- Event 17's record at (13,1) is the combat; the type check is `geo.event(17)[0] == 1` (MEAS).
- `tools/por_slice_route.py` still refuses this route. Its `wall_class` is unchanged. A fix there is a por_* edit
  (not this round) and would need `tests/test_por_slice_route.py` to stay green; the pinned-cause test here
  (`test_pinned_cause_por_slice_wall_class_refuses_0x0f`) will fail if that is changed, which is the intent.

## 7. Commands and tests

    python tools/gfx_q8_route_replay.py --design data/work/frua-dos-backup-D5e/PORSLICE.DSN --geo GEO010.DAT \
        --routes data/work/gfx-T15b/keys/routes.json --route R_A3_orc_fight_only
    # exit 0; ends 13,1 facing W; fires event 17 type 1 at 13,1; recorded end and fires match
    python tools/gfx_q8_route_replay.py --design data/work/frua-dos-backup-D5e/PORSLICE.DSN --geo GEO010.DAT \
        --routes data/work/gfx-T15b/keys/routes.json --route R_A3_orc_fight_only --order wsen
    # exit 1; refused at key 0

    OPENUA_FRUA_DOS="G:/Games/Unlimited Adventures" OPENUA_POR_INSTALL="G:/Games/Pool of Radiance" \
        python -m pytest tests/test_gfx_q8_route_replay.py -q     # 19 passed, 0 skipped

Files: `tools/gfx_q8_route_replay.py`, `tests/test_gfx_q8_route_replay.py`, `docs/gfx-q8-route-replay.md` (this file).
Read only: `tools/por_slice_route.py`, `tools/gfx_p11_dos_route.py`, `tools/geo.py`, `docs/gfx-d5e-portrait-cause.md`,
`data\work\gfx-T15b\keys\routes.json`, `data\work\frua-dos-backup-D5e\PORSLICE.DSN\GEO010.DAT`.
