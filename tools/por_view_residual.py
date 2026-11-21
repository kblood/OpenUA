#!/usr/bin/env python3
"""Status: HYPOTHESIS RESIDUAL ANALYSIS, observation-only. Binds no wall slot; playable: false.

Explains two residuals of the H1 first-person walk test in tools/por_view_predict.py:

  (a) Inconsistent predicted ids (verdict `inconsistent`: the top observed 8x8 cell
      covers less than 90 % of that id's occurrences). For each requested id, every
      occurrence is listed with the walk piece and slot that wrote it, the pass
      (Far / Mid / Near) and its distance, the party pose, the GEO edge the wall
      slot was read from (slot and door bits), and four bank checks of the observed
      cell. The occurrences are grouped by observed cell, and each candidate feature
      is scored by purity: the share of occurrences that the most common observed
      cell of that feature's value explains. Purity 1.0 means the feature makes the
      id a function.

  (b) Mispredicted non-uniform background: cells the walk predicts as empty (id 0)
      whose observed 8x8 cell holds more than one palette index. Each is put in
      exactly one category, tried in this order:
        tile-with-key          the cell equals some tile of the 8X8D archives when
                               colour 0xD in the tile is a wildcard (hypothesis H-key)
        near-predicted-drawn   an 8-neighbour is a predicted-drawn cell
        ceiling-floor-edge     the cell is in view row 0 or row 10
        other                  none of the above

Hypotheses (labelled as hypotheses in the output)
  H1 (inherited from tools/por_view_predict.py): the CoK/COAB Far -> Mid -> Near walk
     predicts the relocated WALLDEF id per view cell. Tested, not assumed.
  H-key (from docs/por-m2-first-view-analysis.md, orphan section): colour 0xD in a
     wall tile is a transparent key, so the view shows the background there.
  H-bg: the non-uniform background cells are tile art drawn with key 0xD, or edge
     effects of drawn cells. The categories above test this.

How the walk is traced without changing the predictor
  The predictor's own draw_far / draw_mid / draw_near and draw_3d_8x8_titles are
  called with a recording context (wall reads and piece writes are logged). The
  driver loop is the same three-pass loop as predict_ids. Each traced grid is compared
  with pp.predict_ids for both off-map modes; a difference is a named refusal.
  The piece and slot reported for a cell are the LAST piece write to that cell (the
  one on screen). The GEO edge is the most recent wall read before that piece write;
  for piece J (the far side cap) that read may be the look-behind wall, not the
  carried front wall.

Inputs (read-only): the explore directory (views.jsonl, explore.json), the GEO block,
the three WALLDEF tables and the 8X8D archives in the install folder. Every input
check, refusal and verdict comes from tools/por_view_predict.run; nothing is recomputed
from scratch there.

Usage
  python tools/por_view_residual.py EXPLORE_DIR --install DIR [--area 2] \\
      [--wd-set1 2 --wd-set2 4 --wd-set3 1] [--offmap wrap|open] [--piece9-start 154|1] \\
      [--ids 190,191] [--out-json F] [--out-md F]

  --ids defaults to every id the predictor labels `inconsistent` in the primary mode.

Exit codes: 0 ok; 2 refused (missing or malformed files, predictor refusals, tracer
disagreeing with the predictor, bad option, output inside the install folder).
Output is deterministic: sorted keys, no timestamps, no absolute paths.
Stdlib only, plus the tools named above.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_h2_orphans as h2o
import por_map as pm  # noqa: F401  (re-exported error type used in refusals)
import por_view_geo_correlate as pvg
import por_view_predict as pp
import por_view_tiles as pvt

SCHEMA = "openua.por-view-residual"
SCHEMA_VERSION = 1
STATUS = "hypothesis-residual-observation-only"
TOOL = "tools/por_view_residual.py"
CELLS = pp.CELLS                 # 11
LAST = CELLS - 1
KEY = 0xD                        # hypothesis H-key: transparent colour key in wall tiles
PASS_NAME = {2: "Far", 1: "Mid", 0: "Near"}
NEIGHBOUR_OFFSETS = (-2, -1, 1, 2)
FEATURES = ("distance", "pass", "facing", "piece", "slot", "table_index", "cell_col", "cell_row",
            "party_x", "party_y", "geo_side", "geo_slot", "geo_door", "geo_desc", "underlay", "writes")
BG_CATEGORIES = ("tile-with-key", "near-predicted-drawn", "ceiling-floor-edge", "other")
TOP_BG = 10
TABLE_CAP = 40
FEATURE_MD_CAP = 6
OCC_MD_CAP = 40
HYPOTHESIS_H1 = ("H1 (hypothesis, inherited from tools/por_view_predict.py): the CoK/COAB walk predicts the "
                 "relocated WALLDEF id per view cell. This tool asks why its inconsistent ids and its "
                 "non-uniform background misses happen; it does not assume H1 holds.")
HYPOTHESIS_KEY = ("H-key (hypothesis, docs/por-m2-first-view-analysis.md, orphan section): colour 0xD in a wall "
                  "tile is a transparent key; the view shows the background there. Tested as a wildcard match.")
HYPOTHESIS_BG = ("H-bg (hypothesis): non-uniform background cells are tile art drawn with key 0xD (tile-with-key), "
                 "or edge effects of drawn cells. The categories test this; they do not prove it.")
STATEMENT = ("Hypothesis residual analysis, observation-only, one area. A purity score is a correlation in one run, "
             "not a rule. Nothing here binds a wall slot or makes the game playable.")
PURITY_NOTE = ("Purity = (sum over feature values of the count of the most common observed cell) / occurrences. "
               "A feature with many values can reach purity 1.0 by fragmentation; the group count is reported "
               "beside it and ties go to fewer groups.")


class Refusal(pvg.Refusal):
    """A named refusal (exit 2)."""


# ---------------------------------------------------------------------------
# Traced walk: the predictor's own draw functions, with a recording context
# ---------------------------------------------------------------------------

def _clamp(v: int) -> int:
    if v > pp.GEO_W - 1:
        return 0
    if v < 0:
        return pp.GEO_W - 1
    return v


def _resolve(x: int, y: int, offmap: str) -> Optional[Tuple[int, int]]:
    """GEO cell a wall read at (x, y) came from, or None for an open off-map read."""
    if pp.is_valid(x, y):
        return (x, y)
    if offmap == "open":
        return None
    return (_clamp(x), _clamp(y))


class _Trace:
    """Recording context for pp.draw_far / draw_mid / draw_near (duck-typed: wall, piece)."""

    def __init__(self, geo, cells_by_xy, offmap: str, wd, piece9: int) -> None:
        self.geo = geo
        self.cells_by_xy = cells_by_xy
        self.offmap = offmap
        self.wd = wd
        self.piece9 = piece9
        self.grid = [[0] * CELLS for _ in range(CELLS)]
        self.writes = [[0] * CELLS for _ in range(CELLS)]
        self.owner: List[List[Optional[Dict[str, Any]]]] = [[None] * CELLS for _ in range(CELLS)]
        self.pass_name = ""
        self.distance = -1
        self._read: Optional[Tuple[int, int, int]] = None

    def wall(self, direction: int, y: int, x: int) -> int:
        v = pp.get_map_wall_type(self.geo, direction, y, x, self.offmap)
        self._read = (direction, y, x)
        return v

    def _source(self) -> Optional[Tuple[int, int, str]]:
        if self._read is None:
            return None
        direction, y, x = self._read
        res = _resolve(x, y, self.offmap)
        if res is None:
            return None
        return (res[0], res[1], pp.FACE_DIR_NAME[direction])

    def piece(self, piece: int, slot: int, row: int, col: int) -> None:
        scratch = [[0] * CELLS for _ in range(CELLS)]
        pp.draw_3d_8x8_titles(scratch, self.wd, piece, slot, row, col, self.piece9)
        idx0 = self.piece9 if piece == pp.PIECE_J else pp.IDX_OFFSET[piece]
        src = self._source()
        for r in range(CELLS):
            for c in range(CELLS):
                tile = scratch[r][c]
                if tile <= 0:
                    continue
                # the id the cell held before this write: what a transparent key would show over
                underlay = self.grid[r][c]
                self.grid[r][c] = tile
                self.writes[r][c] += 1
                self.owner[r][c] = {
                    "pass": self.pass_name, "distance": self.distance, "piece": piece, "slot": slot,
                    "table_index": idx0 + (r - row) * pp.COL_COUNT[piece] + (c - col),
                    "source": src, "underlay": underlay,
                }


def trace_predict(geo, cells_by_xy, x: int, y: int, facing: int, offmap: str, wd, piece9: int) -> _Trace:
    """Replays pp.predict_ids' driver loop on the recording context."""
    ctx = _Trace(geo, cells_by_xy, offmap, wd, piece9)
    left, right, behind = pp.left_of(facing), pp.right_of(facing), pp.behind_of(facing)
    dx = x + 2 * pp.XD[facing]
    dy = y + 2 * pp.YD[facing]
    for step in (2, 1, 0):
        ctx.pass_name, ctx.distance = PASS_NAME[step], step
        if step == 2:
            pp.draw_far(ctx, facing, left, right, dx, dy)
        elif step == 1:
            pp.draw_mid(ctx, facing, left, right, dx, dy)
        else:
            pp.draw_near(ctx, facing, left, right, dx, dy)
        dx += pp.XD[behind]
        dy += pp.YD[behind]
    return ctx


def _check_tracer(ctx: _Trace, geo, x: int, y: int, facing: int, offmap: str, wd, piece9: int, seq: int) -> None:
    ref = pp.predict_ids(geo, x, y, facing, offmap, wd=wd, piece9_start=piece9)
    if ref != ctx.grid:
        raise Refusal(f"traced walk disagrees with por_view_predict.predict_ids at seq {seq} ({offmap})")


# ---------------------------------------------------------------------------
# Bank checks and background classification
# ---------------------------------------------------------------------------

def _wild(tile_px: List[int], obs_px: List[int]) -> bool:
    """Tile pixels equal the observed pixels, or are the key. Needs one non-key tile pixel."""
    if all(t == KEY for t in tile_px):
        return False
    return all(t == KEY or t == o for t, o in zip(tile_px, obs_px))


def _own_check(pid: int, obs_px: List[int], banks) -> Dict[str, Any]:
    s = pp.symbol_set_of(pid)
    if s == 0:
        return {"set": 0, "status": "no-bank", "index": None, "exact": False, "wild": False}
    status, tiles = banks[s]
    idx = pid - pp.SYMBOL_SET_FIX[s]
    if tiles is None:
        return {"set": s, "status": status, "index": idx, "exact": False, "wild": False}
    if not 0 <= idx < len(tiles):
        return {"set": s, "status": "index-out-of-bank", "index": idx, "exact": False, "wild": False}
    tp = h2o.unpack_cell(tiles[idx])
    return {"set": s, "status": "ok", "index": idx, "exact": tp == obs_px, "wild": _wild(tp, obs_px)}


def _own_tile_info(pid: int, banks) -> Dict[str, Any]:
    """The bank tile the id routes to, and how many of its pixels are not the key.

    A wildcard match is only as strong as the number of non-key pixels it checks."""
    s = pp.symbol_set_of(pid)
    if s == 0:
        return {"set": 0, "status": "no-bank", "index": None, "nonkey_pixels": None}
    status, tiles = banks[s]
    idx = pid - pp.SYMBOL_SET_FIX[s]
    if tiles is None:
        return {"set": s, "status": status, "index": idx, "nonkey_pixels": None}
    if not 0 <= idx < len(tiles):
        return {"set": s, "status": "index-out-of-bank", "index": idx, "nonkey_pixels": None}
    tp = h2o.unpack_cell(tiles[idx])
    return {"set": s, "status": "ok", "index": idx, "nonkey_pixels": sum(1 for t in tp if t != KEY)}


def _neighbour_check(pid: int, obs_px: List[int], banks) -> Dict[str, List[int]]:
    wild, exact = [], []
    for d in NEIGHBOUR_OFFSETS:
        nid = pid + d
        if not 1 <= nid <= 255:
            continue
        s = pp.symbol_set_of(nid)
        if s == 0:
            continue
        _, tiles = banks[s]
        if tiles is None:
            continue
        idx = nid - pp.SYMBOL_SET_FIX[s]
        if not 0 <= idx < len(tiles):
            continue
        tp = h2o.unpack_cell(tiles[idx])
        if tp == obs_px:
            exact.append(d)
        if _wild(tp, obs_px):
            wild.append(d)
    return {"wild": wild, "exact": exact}


def _near_drawn(grid: List[List[int]], cx: int, cy: int) -> bool:
    for yy in range(cy - 1, cy + 2):
        for xx in range(cx - 1, cx + 2):
            if (xx, yy) != (cx, cy) and 0 <= xx < CELLS and 0 <= yy < CELLS and grid[yy][xx] > 0:
                return True
    return False


def classify_background(cx: int, cy: int, grid: List[List[int]], tile_key_match: bool) -> str:
    """One category for a predicted-empty, non-uniform observed cell (order fixed, first match wins)."""
    if tile_key_match:
        return "tile-with-key"
    if _near_drawn(grid, cx, cy):
        return "near-predicted-drawn"
    if cy in (0, LAST):
        return "ceiling-floor-edge"
    return "other"


def _geo_fields(src: Optional[Tuple[int, int, str]], cells_by_xy) -> Dict[str, Any]:
    if src is None:
        return {"geo_side": "off-map", "geo_slot": -1, "geo_door": -1, "geo_desc": -1, "geo_cell": None}
    sx, sy, dname = src
    c = cells_by_xy[(sx, sy)]
    slot, door = c["edges"][dname]
    return {"geo_side": dname, "geo_slot": slot, "geo_door": door, "geo_desc": c["planes"][2],
            "geo_cell": [sx, sy]}


# ---------------------------------------------------------------------------
# Purity of features for one id
# ---------------------------------------------------------------------------

def _sort_key(v: Any) -> Tuple[int, Any]:
    return (1, v) if isinstance(v, str) else (0, v)


def feature_purity(occ: List[Dict[str, Any]], name: str) -> Dict[str, Any]:
    groups: Dict[Any, Counter] = defaultdict(Counter)
    for o in occ:
        groups[o[name]][o["observed"]] += 1
    total = len(occ)
    best_sum = sum(max(c.values()) for c in groups.values())
    purity = best_sum / total if total else 0.0
    return {"feature": name, "groups": len(groups), "purity": round(purity, 4),
            "is_function": best_sum == total and total > 0, "_groups": groups}


def rank_features(occ: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    scored = [feature_purity(occ, name) for name in FEATURES]
    scored.sort(key=lambda r: (-r["purity"], r["groups"], r["feature"]))
    return scored


def feature_table(groups: Dict[Any, Counter]) -> List[Dict[str, Any]]:
    rows = []
    for val in sorted(groups, key=_sort_key):
        c = groups[val]
        total = sum(c.values())
        top_cid = sorted(c, key=lambda k: (-c[k], _cid_num(k)))[0]
        rows.append({"value": val, "occurrences": total, "distinct_observed": len(c),
                     "top_observed": top_cid, "top_share": round(c[top_cid] / total, 4)})
    return rows


def _cid_num(cid: str) -> int:
    return int(cid[1:])


# ---------------------------------------------------------------------------
# Whole run
# ---------------------------------------------------------------------------

def _check_options(area: int, wd_sets: Dict[int, int], offmap: str, piece9: int) -> None:
    if not isinstance(area, int) or isinstance(area, bool) or area not in pp.SUPPORTED_AREAS:
        raise Refusal(f"--area must be 1..8, not {area}")
    for s, bid in wd_sets.items():
        if not isinstance(bid, int) or isinstance(bid, bool) or not 0 <= bid <= 255:
            raise Refusal(f"--wd-set{s} must be a block id 0..255, not {bid}")
    if offmap not in pp.OFFMAP_MODES:
        raise Refusal(f"--offmap must be wrap or open, not {offmap}")
    if piece9 not in pp.PIECE9_STARTS:
        raise Refusal(f"--piece9-start must be 154 or 1, not {piece9}")


def run(explore_dir: Path, install: Path, area: int, wd_sets: Dict[int, int], offmap: str,
        piece9: int = pp.PIECE9_START_TABLE, ids_req: Optional[Sequence[int]] = None) -> Dict[str, Any]:
    _check_options(area, wd_sets, offmap, piece9)
    if ids_req is not None:
        for v in ids_req:
            if not 1 <= v <= 255:
                raise Refusal(f"--ids entries must be 1..255, not {v}")
    # the predictor validates every input and yields the verdicts (refusals propagate)
    pred = pp.run(explore_dir, install, area, wd_sets, offmap, piece9)
    verdict_rows = {r["id"]: r for r in pred["modes"][offmap]["ids"]}
    ids = sorted(set(ids_req)) if ids_req is not None else sorted(
        r["id"] for r in pred["modes"][offmap]["ids"] if r["verdict"] == "inconsistent")
    id_set = set(ids)

    views = pvg.load_views(explore_dir / "views.jsonl")
    block = pred["inputs"]["geo_block"]
    _, cells = pvg.load_geo_block(install, block)
    geo = {(c["x"], c["y"]): {k: c["edges"][k][0] for k in ("N", "E", "S", "W")} for c in cells}
    cells_by_xy = {(c["x"], c["y"]): c for c in cells}
    wd = [pp.load_wallset(install, area, wd_sets[s], s)[0] for s in (1, 2, 3)]
    archives = [pp.load_8x8d(pvg.find_dax(install, name)) for name in sorted({f"8X8D{area}.DAX", "8X8D1.DAX"})]
    own = next(a for a in archives if a["file"] == f"8X8D{area}.DAX")
    banks = {s: pp.bank_for(own, wd_sets[s]) for s in (1, 2, 3)}

    # every decoded tile of both archives, in a fixed order, with its wildcard informativeness
    all_tiles: List[Tuple[str, int, int, List[int], bytes]] = []
    exact_first: Dict[bytes, Tuple[str, int, int]] = {}
    for a in archives:
        for bid in sorted(a["blocks"]):
            for rec in a["blocks"][bid]:
                if rec["status"] != "ok":
                    continue
                for t, tile in enumerate(rec["tiles"]):
                    all_tiles.append((a["file"], bid, t, h2o.unpack_cell(tile), tile))
                    exact_first.setdefault(tile, (a["file"], bid, t))
    tile_hit_cache: Dict[bytes, Optional[Tuple[str, int, int]]] = {}

    def first_wild(packed: bytes, obs_px: List[int]) -> Optional[Tuple[str, int, int]]:
        if packed not in tile_hit_cache:
            hit = None
            for fname, bid, t, tp, _ in all_tiles:
                if _wild(tp, obs_px):
                    hit = (fname, bid, t)
                    break
            tile_hit_cache[packed] = hit
        return tile_hit_cache[packed]

    for v in views:
        v["packed"] = pvg.packed_grid(v["raw"])
    cid_of, bytes_of = pp.assign_cell_ids(views)

    occ_by_id: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    bg_total = flat = nonuniform = 0
    bg_cat: Counter = Counter()
    bg_by_cid: Dict[str, Dict[str, Any]] = {}
    check_cache: Dict[Tuple[int, bytes], Tuple[Dict[str, Any], Dict[str, List[int]]]] = {}

    for v in views:
        seq, x, y, f = v["seq"], v["x"], v["y"], v["facing"]
        ctx_p = trace_predict(geo, cells_by_xy, x, y, f, offmap, wd, piece9)
        _check_tracer(ctx_p, geo, x, y, f, offmap, wd, piece9, seq)
        for other in pp.OFFMAP_MODES:
            if other != offmap:
                _check_tracer(trace_predict(geo, cells_by_xy, x, y, f, other, wd, piece9),
                              geo, x, y, f, other, wd, piece9, seq)
        grid = ctx_p.grid
        for cy in range(CELLS):
            for cx in range(CELLS):
                packed = v["packed"][cy][cx]
                cid = cid_of[packed]
                pid = grid[cy][cx]
                if pid > 0:
                    if pid not in id_set:
                        continue
                    owner = ctx_p.owner[cy][cx]
                    assert owner is not None
                    obs_px = h2o.unpack_cell(packed)
                    key = (pid, packed)
                    if key not in check_cache:
                        check_cache[key] = (_own_check(pid, obs_px, banks), _neighbour_check(pid, obs_px, banks))
                    own_c, nb_c = check_cache[key]
                    any_exact = packed in exact_first
                    rec = {
                        "seq": seq, "cell": [cx, cy], "observed": cid,
                        "observed_sha256_12": hashlib.sha256(bytes_of[cid]).hexdigest()[:12],
                        "party": [x, y], "facing": f,
                        "pass": owner["pass"], "distance": owner["distance"],
                        "piece": chr(ord("A") + owner["piece"]), "piece_name": pp.PIECE_NAME[owner["piece"]],
                        "slot": owner["slot"], "table_index": owner["table_index"],
                        "writes": ctx_p.writes[cy][cx], "underlay": owner["underlay"],
                        "cell_col": cx, "cell_row": cy, "party_x": x, "party_y": y,
                        **_geo_fields(owner["source"], cells_by_xy),
                        "own_bank": own_c, "neighbour_bank": nb_c, "any_tile_exact": any_exact,
                        "exact_tile": ("%s/%d/%d" % exact_first[packed]) if any_exact else None,
                    }
                    occ_by_id[pid].append(rec)
                else:
                    bg_total += 1
                    if not pp.cell_nonuniform(packed):
                        flat += 1
                        continue
                    nonuniform += 1
                    obs_px = h2o.unpack_cell(packed)
                    hit = first_wild(packed, obs_px)
                    cat = classify_background(cx, cy, grid, hit is not None)
                    bg_cat[cat] += 1
                    ent = bg_by_cid.setdefault(cid, {"count": 0, "categories": Counter(), "rows": Counter(),
                                                     "packed": packed, "wild_hit": hit,
                                                     "exact_hit": exact_first.get(packed)})
                    ent["count"] += 1
                    ent["categories"][cat] += 1
                    ent["rows"][cy] += 1

    id_rows = []
    for pid in ids:
        occ = sorted(occ_by_id.get(pid, []), key=lambda o: (o["seq"], o["cell"][1], o["cell"][0]))
        ranked = rank_features(occ) if occ else []
        # observed colours at the key positions of the own tile (what shows through the key)
        key_hist: Counter = Counter()
        oti = _own_tile_info(pid, banks)
        if oti["status"] == "ok":
            tp = h2o.unpack_cell(banks[oti["set"]][1][oti["index"]])
            for o in occ:
                obs = h2o.unpack_cell(bytes_of[o["observed"]])
                for i, t in enumerate(tp):
                    if t == KEY:
                        key_hist[obs[i]] += 1
        best = ranked[0] if ranked else None
        best_table = feature_table(next(r["_groups"] for r in ranked if r["feature"] == best["feature"])) \
            if best else []
        clean = [{k: val for k, val in r.items() if k != "_groups"} for r in ranked]
        own_wild = sum(1 for o in occ if o["own_bank"]["wild"])
        own_exact = sum(1 for o in occ if o["own_bank"]["exact"])
        own_unres = sum(1 for o in occ if o["own_bank"]["status"] != "ok")
        nb_any = sum(1 for o in occ if o["neighbour_bank"]["wild"])
        any_exact = sum(1 for o in occ if o["any_tile_exact"])
        vr = verdict_rows.get(pid)
        id_rows.append({
            "id": pid, "hex": "0x%02X" % pid, "set": pp.symbol_set_of(pid),
            "own_tile": oti,
            "key_position_colours": [[c, key_hist[c]] for c in sorted(key_hist)],
            "predictor_verdict": None if vr is None else vr["verdict"],
            "predictor_occurrences": 0 if vr is None else vr["occurrences"],
            "occurrences": len(occ),
            "distinct_observed": len({o["observed"] for o in occ}),
            "bank_checks": {"own_bank_wild": own_wild, "own_bank_exact": own_exact,
                            "own_bank_unresolved": own_unres, "neighbour_wild_any": nb_any,
                            "any_tile_exact": any_exact},
            "features": clean,
            "best_feature": None if best is None else best["feature"],
            "best_purity": None if best is None else best["purity"],
            "features_with_purity_1": [r["feature"] for r in clean if r["is_function"]],
            "best_table": best_table,
            "occurrence_list": occ,
        })

    top = []
    for cid, ent in sorted(bg_by_cid.items(), key=lambda kv: (-kv[1]["count"], _cid_num(kv[0])))[:TOP_BG]:
        hit = ent["wild_hit"]
        top.append({"observed": cid, "observed_sha256_12": hashlib.sha256(ent["packed"]).hexdigest()[:12],
                    "count": ent["count"],
                    "categories": {k: ent["categories"][k] for k in BG_CATEGORIES if ent["categories"][k]},
                    "view_rows": {str(r): ent["rows"][r] for r in sorted(ent["rows"])},
                    "tile_key_match": None if hit is None else "%s/%d/%d" % hit,
                    "exact_match": None if ent["exact_hit"] is None else "%s/%d/%d" % ent["exact_hit"]})

    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "hypothesis": True,
        "playable": False,
        "binds_wall_slot": False,
        "hypothesis_statements": [HYPOTHESIS_H1, HYPOTHESIS_KEY, HYPOTHESIS_BG],
        "statement": STATEMENT,
        "inputs": {
            "views": len(views), "geo_block": block, "area": area, "primary_offmap": offmap,
            "piece9_start": piece9, "wallset_blocks": {str(s): pred["inputs"]["wallset_blocks"][str(s)]["block"]
                                                       for s in (1, 2, 3)},
            "bank_file": f"8X8D{area}.DAX",
            "bank_blocks": pred["inputs"]["bank_blocks"],
            "predictor_explained_fraction": pred["modes"][offmap]["summary"]["explained_fraction"],
            "ids_analysed": ids,
            "ids_source": "requested" if ids_req is not None else "predictor inconsistent (primary mode)",
        },
        "ids": {str(r["id"]): r for r in id_rows},
        "background": {
            "mode": offmap,
            "cells_predicted_empty": bg_total,
            "flat": flat,
            "nonuniform": nonuniform,
            "distinct_nonuniform_cells": len(bg_by_cid),
            "categories": {k: bg_cat.get(k, 0) for k in BG_CATEGORIES},
            "top": top,
        },
        "notes": [
            "Traced walk reproduces por_view_predict.predict_ids for both off-map modes (checked per view).",
            "Piece and slot are the last piece write to the cell; the GEO edge is the last wall read before it.",
            "tile-with-key: some tile of 8X8D{area}.DAX or 8X8D1.DAX matches with colour 0xD as a wildcard.",
            "Background categories are tried in order: tile-with-key, near-predicted-drawn, ceiling-floor-edge, other.",
            "Neighbour bank checks use ids id-2, id-1, id+1, id+2 with their own symbol-set bank; set 0 has no bank here.",
            PURITY_NOTE,
        ],
    }


# ---------------------------------------------------------------------------
# Rendering and writing
# ---------------------------------------------------------------------------

def render_markdown(rep: Dict[str, Any]) -> str:
    inp = rep["inputs"]
    lines = [
        "# Pool of Radiance view residuals (hypothesis)",
        "",
        f"Status: {rep['status']}. playable: false, binds_wall_slot: false, hypothesis: true.",
        "",
        *[f"- {s}" for s in rep["hypothesis_statements"]],
        "",
        rep["statement"],
        "",
        f"Views: {inp['views']} on {inp['geo_block']} (area {inp['area']}), mode {inp['primary_offmap']}, "
        f"piece-9 start {inp['piece9_start']}. Predictor explained fraction: "
        f"{inp['predictor_explained_fraction']}. Ids analysed ({inp['ids_source']}): "
        + (", ".join("0x%02X" % i for i in inp["ids_analysed"]) or "none") + ".",
        "",
        "## (a) Inconsistent ids: summary",
        "",
        "| id | set | predictor verdict | occurrences | distinct observed | best feature | purity | features at purity 1 |",
        "|---:|---:|---|---:|---:|---|---:|---|",
    ]
    for key in sorted(rep["ids"], key=int):
        r = rep["ids"][key]
        bp = "n/a" if r["best_purity"] is None else f"{r['best_purity']:.4f}"
        lines.append(f"| {r['hex']} | {r['set']} | {r['predictor_verdict']} | {r['occurrences']} | "
                     f"{r['distinct_observed']} | {r['best_feature']} | {bp} | "
                     f"{', '.join(r['features_with_purity_1']) or 'none'} |")
    lines += ["", PURITY_NOTE, ""]
    for key in sorted(rep["ids"], key=int):
        r = rep["ids"][key]
        bc = r["bank_checks"]
        lines += [f"### {r['hex']} (set {r['set']}): {r['occurrences']} occurrences, {r['distinct_observed']} "
                  "observed cells",
                  "",
                  f"Own bank tile: index {r['own_tile']['index']} ({r['own_tile']['status']}), "
                  f"{r['own_tile']['nonkey_pixels']} of 64 pixels not the key 0xD. Observed colours at the key "
                  "positions: " + (", ".join(f"0x{c:X} x{n}" for c, n in r["key_position_colours"]) or "none") + ". "
                  f"Bank checks (own bank index id-shift, colour 0xD wildcard): exact {bc['own_bank_exact']}, "
                  f"wildcard {bc['own_bank_wild']}, unresolved {bc['own_bank_unresolved']}. Neighbour bank "
                  f"(id-2..id+2) wildcard match in {bc['neighbour_wild_any']} occurrences. Any 8X8D tile exact: "
                  f"{bc['any_tile_exact']}.",
                  "",
                  "| feature | groups | purity | is a function |",
                  "|---|---:|---:|---|"]
        for f in r["features"][:FEATURE_MD_CAP]:
            lines.append(f"| {f['feature']} | {f['groups']} | {f['purity']:.4f} | {'yes' if f['is_function'] else 'no'} |")
        if r["best_feature"] is not None:
            lines += ["", f"Best feature `{r['best_feature']}`: value -> distinct observed cells.", "",
                      "| value | occurrences | distinct observed | top observed | top share |",
                      "|---:|---:|---:|---|---:|"]
            for row in r["best_table"][:TABLE_CAP]:
                lines.append(f"| {row['value']} | {row['occurrences']} | {row['distinct_observed']} | "
                             f"{row['top_observed']} | {row['top_share']:.2f} |")
        lines += ["", f"First {OCC_MD_CAP} occurrences (full list in the JSON):", "",
                  "| seq | cell (cx,cy) | observed | party (x,y,facing) | pass/dist | piece/slot | table idx | "
                  "GEO edge (slot/door) | own bank | neighbour wild |",
                  "|---:|---|---|---|---|---|---:|---|---|---|"]
        for o in r["occurrence_list"][:OCC_MD_CAP]:
            ob = o["own_bank"]
            ownt = "exact" if ob["exact"] else ("wild" if ob["wild"] else ob["status"])
            nbw = ",".join(str(d) for d in o["neighbour_bank"]["wild"]) or "-"
            lines.append(f"| {o['seq']} | ({o['cell'][0]},{o['cell'][1]}) | {o['observed']} | "
                         f"({o['party'][0]},{o['party'][1]},{o['facing']}) | {o['pass']}/{o['distance']} | "
                         f"{o['piece']}/{o['slot']} | {o['table_index']} | "
                         f"{o['geo_side']} {o['geo_slot']}/{o['geo_door']} | {ownt} | {nbw} |")
        lines.append("")
    bg = rep["background"]
    lines += ["## (b) Mispredicted non-uniform background", "",
              f"Mode {bg['mode']}. Cells predicted empty: {bg['cells_predicted_empty']}; flat fills: {bg['flat']}; "
              f"non-uniform: {bg['nonuniform']} ({bg['distinct_nonuniform_cells']} distinct observed cells).", "",
              "| category | cells |", "|---|---:|"]
    for k in BG_CATEGORIES:
        lines.append(f"| {k} | {bg['categories'][k]} |")
    lines += ["", f"Top {TOP_BG} non-uniform observed cells by frequency:", "",
              "| observed | sha256/12 | count | categories | view rows (cy: count) | tile-with-key match (file/block/index) | exact match |",
              "|---|---|---:|---|---|---|---|"]
    for t in bg["top"]:
        cats = ", ".join(f"{k} {n}" for k, n in t["categories"].items())
        rows = ", ".join(f"{k}: {n}" for k, n in t["view_rows"].items())
        lines.append(f"| {t['observed']} | {t['observed_sha256_12']} | {t['count']} | {cats} | {rows} | "
                     f"{t['tile_key_match'] or 'none'} | {t['exact_match'] or 'none'} |")
    lines += ["", "## Notes", ""] + [f"- {n}" for n in rep["notes"]] + ["", STATEMENT, ""]
    return "\n".join(lines)


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def write_outputs(rep: Dict[str, Any], out_json: Optional[Path], out_md: Optional[Path]) -> None:
    if out_json is not None:
        out_json.write_text(json.dumps(rep, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    if out_md is not None:
        out_md.write_text(render_markdown(rep) + "\n", encoding="utf-8", newline="\n")


def _parse_ids(text: str) -> List[int]:
    out = []
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            out.append(int(part, 0))
        except ValueError:
            raise Refusal(f"--ids entry {part!r} is not an integer")
    if not out:
        raise Refusal("--ids is empty")
    return out


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("explore_dir", type=Path, help="output directory of tools/por_explore.py")
    ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance install folder; read-only")
    ap.add_argument("--area", type=int, default=2, help="game area digit for WALLDEF{n}/8X8D{n} (default 2)")
    ap.add_argument("--wd-set1", type=int, default=2, help="WALLDEF block for symbol set 1 (default 2)")
    ap.add_argument("--wd-set2", type=int, default=4, help="WALLDEF block for symbol set 2 (default 4)")
    ap.add_argument("--wd-set3", type=int, default=1, help="WALLDEF block for symbol set 3 (default 1)")
    ap.add_argument("--offmap", choices=pp.OFFMAP_MODES, default=pp.PRIMARY_DEFAULT,
                    help="off-map mode analysed (default wrap)")
    ap.add_argument("--piece9-start", type=int, choices=pp.PIECE9_STARTS, default=pp.PIECE9_START_TABLE,
                    help="piece-9 start index: 154 (table, default) or 1")
    ap.add_argument("--ids", type=str, default=None,
                    help="comma list of relocated ids (decimal or 0x hex); default: every inconsistent id")
    ap.add_argument("--out-json", type=Path, default=None, help="JSON report path")
    ap.add_argument("--out-md", type=Path, default=None, help="Markdown report path")
    args = ap.parse_args(argv)
    try:
        for out in (args.out_json, args.out_md):
            if out is not None and _is_within(out, args.install):
                raise Refusal(f"refusing to write {out.name} inside the install folder")
        wd_sets = {1: args.wd_set1, 2: args.wd_set2, 3: args.wd_set3}
        ids_req = None if args.ids is None else _parse_ids(args.ids)
        rep = run(args.explore_dir, args.install, args.area, wd_sets, args.offmap, args.piece9_start, ids_req)
        write_outputs(rep, args.out_json, args.out_md)
    except pvg.Refusal as exc:
        print(f"por_view_residual: refused: {exc}", file=sys.stderr)
        return 2
    except (OSError, pvt.PorViewError, pm.PorMapError, ValueError) as exc:
        print(f"por_view_residual: refused: {exc}", file=sys.stderr)
        return 2
    ids = rep["inputs"]["ids_analysed"]
    summary = ", ".join(f"0x{i:02X} {rep['ids'][str(i)]['occurrences']} occ best={rep['ids'][str(i)]['best_feature']}"
                        for i in ids) or "no ids"
    print(f"por_view_residual: {rep['inputs']['views']} views on {rep['inputs']['geo_block']}; {summary}; "
          f"background non-uniform {rep['background']['nonuniform']}; hypothesis residual analysis, "
          f"observation only, binds no wall slot, playable: false")
    if args.out_json is not None:
        print(f"por_view_residual: wrote {args.out_json.name}")
    if args.out_md is not None:
        print(f"por_view_residual: wrote {args.out_md.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
