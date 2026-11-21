# PoR -> FRUA placement orientation (T4.8)

**Status: ORIENTATION CHECK, HYPOTHESIS. `playable: false`. Tier C: not-run.** Written 2026-11-20 as task T4.8 of [por-conversion-plan.md](por-conversion-plan.md). It validates the placement transform against the documented FRUA convention, on the bytes the converter writes. It runs no engine, reads no retail data, and shows no walking behaviour. `tools/por_orientation_check.py` is the check; `tests/test_por_orientation_check.py` pins it.

Evidence labels: **DOC** = stated in a cited repo doc. **CODE** = read in a cited source line (line numbers in `src/engine/boot.c` are from this checkout). **DERIVED** = my step from the two. **UNVERIFIED** = nothing in the repo settles it.

---

## 0. Short answer

The converter's transform is `PoR (x, y) -> FRUA (col = y, row = x)`, i.e. `geo.py`'s `cell(col, row)`. Derived from the documented FRUA conventions, that is **the orientation-preserving map**: PoR east stays FRUA east, PoR south stays FRUA south, and no edge is renamed. Calling it a "transpose" is accurate only in `geo.py`'s vocabulary, where `col` is the north-south axis. In geometry it is the identity.

| item | verdict (hypothesis) | basis |
|---|---|---|
| cell position | **consistent** with the documented FRUA convention (DERIVED from CODE + DOC) | FRUA's N-S coordinate is the multiplied index term (`col`), and its E-W coordinate is the added term (`row`). The compass step tables fix the sign. Section 2. |
| wall edges | **consistent, conditional**: the byte order N,E,S,W matches FRUA. Whether PoR's `N` label means compass north is **UNVERIFIED**. | DOC geo-format.md:113; CODE boot.c:14530-14532. Section 3. |
| start facing | **consistent, conditional** on the same PoR label premise. N0 E2 S4 W6 is the FRUA code set. | DOC geo-format.md:480-487; CODE boot.c:1523-1525. |
| event-hook cells | **consistent**: the hooks use the same `(col=y, row=x)` and the same index as the walls. | CODE por_observed_events.py:288, 341, 474. |
| non-live port helpers | **contradicted** by the documented formula, but **not on a live path**: `cell_edge` and `party_passable` index `x*h + y` with `x` = slot `-12288`. | CODE boot.c:12209, 12262. Section 5. |

Tier A cannot see any of this. A mirrored placement round-trips byte-for-byte through `geo.Geo.parse` and `build()`, as the test `test_mirrored_placement_round_trips_so_tier_a_cannot_see_it` shows. This is the T4.7b concern, and it holds.

---

## 1. What the FRUA docs and code fix

**1a. Cell index.** `cell_index = height * col + row`, `col` in `[0, width)`, `row` in `[0, height)`, six bytes per cell (DOC geo-format.md:73-78; `tools/geo.py:201-207`). The engine computes the same `(A * ds[3] + B) * 6` in `jt210` (CODE boot.c:14532) and in `jt201`/`jt212` (DOC coord-audit.md section 3, lines 115-130). `width = hdr[2]` bounds `col`; `height = hdr[3]` bounds `row` and is the stride (DOC geo-format.md:80-95).

**1b. Which axis is north-south (the load-bearing fact).** The FRUA "row" and "col" names are inconsistent across docs, so the geometry has to come from the step tables:

- Forward step, CODE boot.c:18151-18154: `-11693: N=-1 E=0 S=+1 W=0 (row)` and `-11684: N=0 E=+1 S=0 W=-1 (col)`. The Mac adds `-11693` to slot `-12287` (boot.c:18140-18145), so slot `-12287` moves north-south, with north decreasing and south increasing. Slot `-12288` moves east-west, with east increasing.
- View-step tables, CODE boot.c:11945-11946: `drow(-27862) = {0,1,1,1,0,-1,-1,-1}` and `dcol(-27853) = {-1,-1,0,1,1,1,0,-1}`, indexed by dir 0..7. At dir 0 = N, `dcol` is -1 and `drow` is 0. At dir 2 = E, `drow` is +1. These are a second copy of the same compass, and they agree with 1b's table (checked by `compass_tables_agree()` in the tool).
- Therefore `A` (= `-12287`, the multiplied term, = `geo.py` `col`) is the **north-south** coordinate, and `B` (= `-12288`, the added term, = `geo.py` `row`) is the **east-west** coordinate. This is DERIVED from CODE.

The docs call `A` "row" (coord-audit.md:142-148 and geo-format.md:94-96) and `geo.py` calls it "col" (geo-format.md:85). Both are self-consistent. The geometry is the one thing that is not a naming choice.

**1c. Entry point.** `st[15]` is `B` (east-west, the `row` argument of `cell`) and `st[14]` is `A` (north-south, the `col` argument), with `facing = st[16] & 7` (DOC geo-format.md:62-71; CODE boot.c:1523-1525: `g_a5_12288 = st[15]`, `g_a5_12287 = st[14]`). `geo.Geo.entry_point()` returns `(row, col, facing)` (`tools/geo.py:173-187`).

**1d. Facing.** Eight-point compass, `0=N 1=NE 2=E 3=SE 4=S 5=SW 6=W 7=NW` (DOC geo-format.md:480-487, from the `g_a5_27980` strings; `jt311` comment). The cardinals are N=0, E=2, S=4, W=6 (CODE `por_map.py:76`; DOC geo-format.md:235). Facing is an index into the same compass as 1b.

**1e. Wall bytes.** Bytes 0..3 of a cell are the edges **N, E, S, W** (DOC geo-format.md:113). `edge = (dir & 6) >> 1` in `jt210` (CODE boot.c:14530), with `dir` 0,2,4,6 = N,E,S,W (CODE boot.c:4944-4945 for the secret-door sweep). High nibble = passability, low nibble = texture (DOC geo-format.md:445-455). The trace that confirmed the order (DOC geo-format.md:118-122) covered **W only** (slot 3). N, E and S rest on the code reading.

**1f. Area size.** `width x height` is read from the HDR, not fixed. The limit is `width * height <= 576` (`tools/geo.py:36`, `boot.c:1337`, `FRUA_GEO_SWEEP_CELLS 576` at boot.c:22976). **24x24 is the maximum cell count, not a required size.** The 16x16 converter output is valid (DOC por-frua-target-mapping.md:100). SSI-authored areas are non-square (DOC geo-editor.md:99: `WD 19 HT 19`, `WD 28 HT 20`).

**1g. Square-map caveat.** A square area hides an axis swap in the **bounds** checks, because `width == height` (DOC geo-format.md:531-540, "a square map hides an axis swap"). The content check in section 4 does not depend on bounds, so a 16x16 area still detects a transpose in cell content.

---

## 2. The PoR side (what the converter is given)

- **`y` runs south, `x` runs east.** `y 0 = north` (CODE `por_map.py:189-214`; the docstring states it). `shared_edge_stats` pairs `S(x,y)` with `N(x,y+1)` and `E(x,y)` with `W(x+1,y)` (CODE `por_map.py:356-371`), so `E` is `x+1` and `S` is `y+1`.
- **The `N/E/S/W` labels are UNVERIFIED as compass labels.** `por_map.py:199-202` says so: "not established as PoR compass semantics". The target-mapping doc labels them UNKNOWN (DOC por-frua-target-mapping.md:207). The shared-edge check cannot separate them: a relabel that swaps `N` and `S` together with a reversal of `y` gives the same pairs.
- **Facing codes** `N0 E2 S4 W6` are the converter's assumption (`por_map.py:76`). They are the FRUA codes, but whether PoR's facing bits mean compass headings is the same UNVERIFIED premise.

---

## 3. What por_to_frua does (read from its code)

| step | code | what it writes |
|---|---|---|
| cell loop | `por_map.py:418-421`: `g.set_cell(c["y"], c["x"], walls=...)` | FRUA `col = PoR y`, `row = PoR x` |
| edge order | `por_map.py:419-420`: walls taken in `("N","E","S","W")` order | bytes 0..3 = PoR N,E,S,W (identity) |
| start cell | `por_to_frua.py:115-126` (`check_start`), `por_map.py:422-424`: `set_entry_point(0, row=ex, col=ey, facing)` | `row = PoR x`, `col = PoR y`, facing passed through |
| enclosed-start guard | `por_to_frua.py:224`: `cells[y * GRID + x]` | PoR index `y*16+x`, same as the cell loop's `index` |
| read-back | `por_to_frua.py:362-366`: `geo.entry_point(0)` compared with `(x, y, f)` | checks `(row, col) == (x, y)` |
| event hooks | `por_observed_events.py:288` `frua = [(y, x) ...]`; `:341` `targets[(g.height*col + row)*6 + 4]`; `:474` `frua_cells = [[y, x] ...]` | hook at `(col=y, row=x)`, the same cell as the walls |

`por_to_frua.build_area` (`por_to_frua.py:244-250`) is a pure function. It imports cleanly and has no side effects, so the check calls it directly and does not need a fake install.

`dsn.py` has **no GEO decoder**; it only writes (`Design` at `dsn.py:41`, helpers to `main` at `dsn.py:204`, no read function). The read-back in the check therefore uses `geo.Geo.parse`, which is the decoder `dsn` writes through.

---

## 4. The check and what it found

`tools/por_orientation_check.py` puts four synthetic markers on an otherwise empty 16x16 PoR grid:

- `M` at PoR `(3, 11)` with four distinct solid walls (slots 5, 6, 7, 8 on N, E, S, W).
- `C` at `(11, 3)`, the diagonal mirror of `M`, with its own distinct slots.
- `P` at `(4, 11)`, the PoR east neighbour of `M`, with one west wall (slot 13).
- `Q` at `(3, 12)`, the PoR south neighbour of `M`, with one north wall (slot 15).
- Start `(3, 10)` facing S.

The converter's output is read back with the engine index `(A * height + B) * 6`, written out in the tool and not taken from `geo.py`'s methods. Current output:

| marker | PoR (x, y) | landed (A, B) = (N-S, E-W) |
|---|---|---|
| M | (3, 11) | (11, 3) |
| C | (11, 3) | (3, 11) |
| P | (4, 11) | (11, 4) |
| Q | (3, 12) | (12, 3) |

- Of the eight symmetries of the square, **only `transpose` maps every marker**, meaning `(A, B) = (y, x)`.
- The compass check: PoR `E` (P relative to M) becomes `+B` (`(0,+1)`), and PoR `S` (Q relative to M) becomes `+A` (`(+1,0)`). Both match the documented table (section 1b). A direct, non-mirrored write would give `S` as `+B`, and the check would reject it (test `test_direct_orientation_is_contradicted`).
- Wall bytes read back in `N, E, S, W` order, so no edge is renamed. Renaming N and W is detected (test `test_renamed_edges_are_contradicted`).
- The start reads back as `A = 10 = y`, `B = 3 = x`, facing 4. `geo.entry_point` reports it as `(row=3, col=10, 4)`, which matches the converter's own read-back.
- The hook offset `(height*col + row)*6 + 4` with `col = y`, `row = x` lands on `M`'s cell.

**Effective transform:** in index space, `(A, B) = (y, x)`. In compass space, `N-S = y` and `E-W = x`, which is the identity. The converter's own comment "source x -> OpenUA row, source y -> OpenUA column" is therefore right about the labels and does not describe a geometric reflection.

---

## 5. The port helpers that do not match (flagged, not live)

Three port-side formulas index the map differently from the documented one.

| site | formula | live? |
|---|---|---|
| `jt210` (CODE boot.c:14532, 14831) | `(col * ds[3] + row) * 6` (= `A*h + B`, documented) | **yes**: the play gate `play_can_pass` (boot.c:18078) and the step `jt297` (boot.c:18206, 18225) |
| `render_3d_faithful` via `jt199` (CODE boot.c:15476; default renderer, comment at boot.c:17151, `#if` chain at boot.c:17163-17168) | through `jt199` and the `jt210` family | **yes**: the default first-person view |
| `cell_edge` (CODE boot.c:12262): `(x * h + y)` | transposed: `x` is slot `-12288`, which is `B` | **no**: only the `FRUA_CORRIDOR` fallback (boot.c:17163-17168) |
| `party_passable` (CODE boot.c:12209): `(x * hh + y)` | transposed, same reason | **no**: boot-time demo (`party_step`, boot.c:2400); `play-vs-edit-audit.md:26, 76` marks it "deletion candidate, do not reuse" |

So the live play path, and the default 3D view, use the documented `A*h + B`. The transposed read is a defect in dead or optional code. DERIVED, not run: a PoR area built with `-DFRUA_CORRIDOR` would show walls from the mirror cell. This is the only point where the engine disagrees with the documented convention, and it is out of scope for the converter.

The one-route fit in `por-converter.md:828-849` ran through the live path (the flag-2 door route, `jt297` and `play_can_pass`), so the fit is consistent with the documented convention. It is still one route, and the coordinates it reports come from the HUD readout that `geo-format.md` warns against using as proof.

---

## 6. Verdicts and what would settle the rest

- **Cell position: consistent (DERIVED, HYPOTHESIS).** It rests on the step-table signs (CODE boot.c:18153-18154, cross-checked at boot.c:11945-11946) and the cell index (CODE boot.c:14532). It has not been checked against a DATA table: the repo has no `data/`, and the signs are taken from code comments written from the asm. A raw-byte check of the table in the Mac DATA image would close that.
- **Wall edges: consistent, conditional.** The order is FRUA's. Whether PoR's `N` is compass north is UNVERIFIED, and the repo's evidence cannot separate a label swap. What would settle it: one retail route through a wall whose side is known, read against the GEO byte on the named side. The existing W trace (geo-format.md:118-122) is the only observation.
- **Start facing: consistent, conditional** on the same premise. What would settle it: the same route check, with a party entering facing a known direction.
- **Event hooks: consistent.** They use the wall formula. Nothing additional is needed.
- **Tier C (what would settle the whole transform on a live engine).** One asymmetric corridor, in an SSI-authored non-square area, walked on the live engine (`run-falcon-port`). The check is: entry `(row, col)` and facing, then a forward step, which must change `row` for E and `col` for S. HEIRS GEO005 would serve: its entry reads `(10, 8)`, and one step forward lands on `(11, 8)` (DOC geo-format.md:546-549). **The facing of that entry is not recorded in the docs**, so the step's direction is unknown from the text. Reading the entry's facing from the GEO file (`HDR[16] & 7`) settles it. That needs `data/work/gamedata`, which is absent in this checkout.
- **Not settled by a generated fixture.** Any area this converter or `geo.py` writes inherits the labelling (geo-format.md:531-540). Only an SSI-authored area can settle the axis.

---

## 7. Limits

- Hypothesis labels only. `playable: false`. No runtime was run, no emulator, no retail file was read.
- The compass signs come from code comments that cite the asm. They were not re-read from the DATA image, because `data/` is absent.
- The check covers the converter's bytes, not the engine's walking. The port helpers in section 5 are a separate finding.
- The 16x16 square output hides bounds-level swaps (section 1g). The content check does not depend on bounds.
