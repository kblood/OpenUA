#!/usr/bin/env python3
"""Status: observation-only. Binds no wall slot; playable: false.

Correlates the Pool of Radiance first-person views captured by tools/por_explore.py
with the GEO map geometry at the view's cell and facing, and reports what the
88x88 view looks like as a function of that geometry.

What it does
  * Reads EXPLORE_DIR/views.jsonl and EXPLORE_DIR/explore.json. Every view must
    name the same GEO block ("GEO2.DAX/20"); the block is read from the install
    (read-only) with tools/por_map.py (parse_dax, rle_decode, decode_gen1_geo).
    A view's base64(zlib) payload must inflate to 88*88 bytes whose sha256 equals
    its view_sha256. The explore.json measured deltas must match N/E/S/W.
  * Geometry tuple per view (x, y, facing f): walk forward d = 0..3. At each cell
    c_d = (x,y) + d * delta(f) record FWD_d (the slot on c_d's edge in direction f),
    LEFT_d and RIGHT_d (c_d's edges left and right of f). A cell outside the 16x16
    grid contributes 'X' to all three. Stop at the first FWD_d that is not
    passable: passable = slot 0, or the observed edge is "open" in explore.json.
    The stop is tagged with its observed status (open / blocked / unobserved), and
    whether the edge is in explore.json's locked_doors. Slots are hex digits.
  * Groups views by tuple. Per group: view count, distinct view_sha256 count
    (1 = the view is a deterministic function of the tuple on this data; more =
    something else matters), and the seqs.
  * Tile signature per view: the 11x11 grid of 8x8 cells, each packed with
    tools/por_view_tiles.pack_cell (the 8X8D layout) and given a stable id t1, t2,
    ... in first-appearance order over the whole dataset (seq order, row-major).
    No install tile is looked up.
  * Slot-effect table (training views only): for each (stop slot value, stop
    distance), the central three columns (cx 4..6) of the id grid, and whether it
    is identical across views.
  * Minimal pairs (training views only): view pairs whose tuples have the same
    stop distance and differ in exactly one slot entry (FWD_d, LEFT_d or RIGHT_d),
    with the cells whose tile id differs.
  * Optional --holdout N: every Nth view by seq (seq % N == 0) is held out of the
    slot-effect and minimal-pair derivation; for each held-out view it counts
    whether its central grid equals ANY training view's central grid with the same
    (stop slot value, stop distance). Counts only: a crude predictiveness check.

What it does NOT claim
  * A pattern is not a rule until it predicts held-out views. Nothing here binds a
    GEO slot to a WALLDEF, an 8X8D tile, or a passability rule. Shared edges
    (E of one cell vs W of its neighbour) are read per cell and not cross-checked.

Usage
  python tools/por_view_geo_correlate.py EXPLORE_DIR --install DIR \\
      [--out-json F] [--out-md F] [--holdout N]

Exit codes: 0 ok; 2 refused (missing or malformed files, mixed GEO blocks, view
sha mismatch, GEO block mismatch, unusable arguments). Output is deterministic:
sorted keys, no timestamps, no absolute paths. Stdlib only.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import re
import sys
import zlib
from collections import Counter, OrderedDict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_map as pm
import por_view_tiles as pvt

SCHEMA = "openua.por-view-geo-correlate"
SCHEMA_VERSION = 1
STATUS = "observation-only"
TOOL = "tools/por_view_geo_correlate.py"
STATEMENT = ("Observation only: these are correlations in one explore run, not rules. "
             "A pattern is not a rule until it predicts held-out views. Binds no wall slot; "
             "playable: false.")

GRID = pm.GRID_W                       # 16
VIEW_SIZE = pvt.VIEW_SIZE              # 88
VIEW_BYTES = VIEW_SIZE * VIEW_SIZE
CELL = pvt.CELL                        # 8
CELLS = pvt.CELLS                      # 11
FACINGS = (0, 2, 4, 6)                 # N, E, S, W
FACE_NAME = {0: "N", 2: "E", 4: "S", 6: "W"}
VECTORS = {0: (0, -1), 2: (1, 0), 4: (0, 1), 6: (-1, 0)}
LEFT_OF = {f: (f - 2) % 8 for f in FACINGS}
RIGHT_OF = {f: (f + 2) % 8 for f in FACINGS}
DEPTH = 4                              # forward distances 0..3
OUTSIDE = "X"
CENTRE_COLUMNS = (4, 5, 6)
ENTRY_LABELS = ("FWD", "LEFT", "RIGHT")
GROUP_TABLE_CAP = 40
PAIR_TABLE_CAP = 200
GEO_REF_RE = re.compile(r"^(GEO\d+\.DAX)/(\d+)$", re.IGNORECASE)
EDGE_STATUSES = ("open", "blocked")


class Refusal(Exception):
    """A named refusal (exit 2). The message says which input or argument."""


# ---------------------------------------------------------------------------
# Inputs
# ---------------------------------------------------------------------------

@dataclass
class ExploreInfo:
    status: Optional[str]
    area_block: Optional[str]
    area_sha: Optional[str]
    edges: Dict[Tuple[int, int, int], str]
    locked: frozenset
    edge_records: int


def _is_int(v: Any) -> bool:
    return isinstance(v, int) and not isinstance(v, bool)


def load_explore(path: Path) -> ExploreInfo:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise Refusal(f"cannot read {path.name}: {exc}")
    except ValueError as exc:
        raise Refusal(f"{path.name} is not JSON: {exc}")
    if not isinstance(data, dict):
        raise Refusal(f"{path.name} is not a JSON object")

    deltas = data.get("measured_deltas")
    if not isinstance(deltas, list):
        raise Refusal(f"{path.name} has no measured_deltas list")
    by_facing: Dict[int, Tuple[Any, Any]] = {}
    for item in deltas:
        if not (isinstance(item, dict) and all(k in item for k in ("facing", "dx", "dy"))):
            raise Refusal(f"{path.name} measured_deltas entry is malformed: {item!r}")
        by_facing[item["facing"]] = (item["dx"], item["dy"])
    for f in FACINGS:
        if by_facing.get(f) != VECTORS[f]:
            raise Refusal(f"measured delta for facing {f} ({FACE_NAME[f]}) is "
                          f"{by_facing.get(f)}, expected {VECTORS[f]}")

    raw_edges = data.get("edges")
    if not isinstance(raw_edges, list):
        raise Refusal(f"{path.name} has no edges list")
    edges: Dict[Tuple[int, int, int], str] = {}
    for i, e in enumerate(raw_edges):
        if not (isinstance(e, list) and len(e) == 4 and all(_is_int(v) for v in e[:3])
                and e[3] in EDGE_STATUSES):
            raise Refusal(f"{path.name} edges[{i}] is malformed: {e!r}")
        key = (e[0], e[1], e[2])
        if key in edges and edges[key] != e[3]:
            raise Refusal(f"{path.name} records edge {key} as both {edges[key]} and {e[3]}")
        edges[key] = e[3]

    raw_locked = data.get("locked_doors") or []
    if not isinstance(raw_locked, list):
        raise Refusal(f"{path.name} locked_doors is not a list")
    locked = set()
    for i, d in enumerate(raw_locked):
        if not (isinstance(d, list) and len(d) == 3 and all(_is_int(v) for v in d)):
            raise Refusal(f"{path.name} locked_doors[{i}] is malformed: {d!r}")
        locked.add(tuple(d))

    area = data.get("area") if isinstance(data.get("area"), dict) else {}
    return ExploreInfo(
        status=data.get("status") if isinstance(data.get("status"), str) else None,
        area_block=area.get("block") if isinstance(area.get("block"), str) else None,
        area_sha=area.get("block_sha256") if isinstance(area.get("block_sha256"), str) else None,
        edges=edges, locked=frozenset(locked), edge_records=len(raw_edges))


def load_views(path: Path) -> List[Dict[str, Any]]:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError as exc:
        raise Refusal(f"cannot read {path.name}: {exc}")
    views: List[Dict[str, Any]] = []
    seen = set()
    for lineno, line in enumerate(lines, 1):
        if not line.strip():
            raise Refusal(f"{path.name} line {lineno} is blank")
        try:
            rec = json.loads(line)
        except ValueError as exc:
            raise Refusal(f"{path.name} line {lineno} is not JSON: {exc}")
        if not isinstance(rec, dict):
            raise Refusal(f"{path.name} line {lineno} is not a JSON object")
        for key, ok in (("seq", _is_int), ("x", _is_int), ("y", _is_int), ("facing", _is_int),
                        ("geo_block", lambda v: isinstance(v, str)),
                        ("view_b64", lambda v: isinstance(v, str)),
                        ("view_sha256", lambda v: isinstance(v, str))):
            if key not in rec or not ok(rec[key]):
                raise Refusal(f"{path.name} line {lineno}: field {key!r} is missing or has the wrong type")
        seq, x, y, f = rec["seq"], rec["x"], rec["y"], rec["facing"]
        if seq in seen:
            raise Refusal(f"{path.name} line {lineno}: seq {seq} appears twice")
        seen.add(seq)
        if not (0 <= x < GRID and 0 <= y < GRID):
            raise Refusal(f"{path.name} seq {seq}: position ({x},{y}) is outside the {GRID}x{GRID} grid")
        if f not in FACINGS:
            raise Refusal(f"{path.name} seq {seq}: facing {f} is not N/E/S/W (0,2,4,6)")
        try:
            raw = zlib.decompress(base64.b64decode(rec["view_b64"], validate=True))
        except (ValueError, zlib.error) as exc:
            raise Refusal(f"{path.name} seq {seq}: view_b64 does not decode and inflate: {exc}")
        if len(raw) != VIEW_BYTES:
            raise Refusal(f"{path.name} seq {seq}: view is {len(raw)} bytes, expected {VIEW_BYTES}")
        if hashlib.sha256(raw).hexdigest() != rec["view_sha256"]:
            raise Refusal(f"{path.name} seq {seq}: view_sha256 does not match the decompressed view bytes")
        if max(raw) > 15:
            raise Refusal(f"{path.name} seq {seq}: view holds an EGA index above 15")
        views.append({"seq": seq, "x": x, "y": y, "facing": f, "geo_block": rec["geo_block"],
                      "view_sha256": rec["view_sha256"], "raw": raw})
    views.sort(key=lambda v: v["seq"])
    return views


def find_dax(install: Path, fname: str) -> Path:
    if not install.is_dir():
        raise Refusal(f"--install {install} is not a folder")
    for folder in (install, install / "POOLRAD"):
        if folder.is_dir():
            for entry in sorted(folder.iterdir()):
                if entry.is_file() and entry.name.upper() == fname:
                    return entry
    raise Refusal(f"{fname} is not in the install folder or its POOLRAD subfolder")


def load_geo_block(install: Path, ref: str) -> Tuple[bytes, List[Dict[str, Any]]]:
    """Return (the 1026-byte raw block, the 256 decoded cells) for 'GEOn.DAX/ID'."""
    m = GEO_REF_RE.match(ref)
    if not m:
        raise Refusal(f"geo_block {ref!r} is not FILE.DAX/ID")
    fname, block_id = m.group(1).upper(), int(m.group(2))
    path = find_dax(install, fname)
    try:
        data = path.read_bytes()
        entries, base = pm.parse_dax(data)
    except (OSError, pm.PorMapError) as exc:
        raise Refusal(f"{fname}: {exc}")
    matches = [e for e in entries if e.block_id == block_id]
    if not matches:
        raise Refusal(f"{fname} has no block {block_id}")
    if len(matches) > 1:
        raise Refusal(f"{fname} has {len(matches)} blocks with id {block_id}; ambiguous")
    e = matches[0]
    start = base + e.data_offset
    try:
        raw = pm.rle_decode(data[start:start + e.comp_size], e.raw_size)
        cells = pm.decode_gen1_geo(raw)
    except pm.PorMapError as exc:
        raise Refusal(f"{fname} block {block_id}: {exc}")
    return raw, cells


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class Geometry:
    triples: Tuple[Tuple[str, str, str], ...]   # (FWD, LEFT, RIGHT) for d = 0..stop (or 0..3)
    stop: Optional[int]                          # first non-passable distance; None = none in 0..3
    stop_status: Optional[str]                   # open / blocked / unobserved
    stop_locked: bool
    stop_outside: bool
    checks: Tuple[Tuple[int, int, int, int, Optional[str]], ...]  # (cx, cy, facing, slot, observed)

    @property
    def key(self) -> str:
        stop = "none" if self.stop is None else str(self.stop)
        return ",".join(a + b + c for a, b, c in self.triples) + " stop=" + stop

    @property
    def stop_slot(self) -> Optional[str]:
        return None if self.stop is None else self.triples[self.stop][0]

    @property
    def stop_key(self) -> Tuple[str, str]:
        """(stop slot value, stop distance) as strings; ('none', 'none') when no stop."""
        if self.stop is None:
            return ("none", "none")
        return (self.triples[self.stop][0], str(self.stop))


def walk_geometry(slots: Dict[Tuple[int, int], Dict[str, int]], edges: Dict[Tuple[int, int, int], str],
                  locked, x: int, y: int, f: int) -> Geometry:
    dx, dy = VECTORS[f]
    fwd_name, left_name, right_name = FACE_NAME[f], FACE_NAME[LEFT_OF[f]], FACE_NAME[RIGHT_OF[f]]
    triples: List[Tuple[str, str, str]] = []
    checks: List[Tuple[int, int, int, int, Optional[str]]] = []
    for d in range(DEPTH):
        cx, cy = x + d * dx, y + d * dy
        if not (0 <= cx < GRID and 0 <= cy < GRID):
            triples.append((OUTSIDE, OUTSIDE, OUTSIDE))
            return Geometry(tuple(triples), d, "unobserved", False, True, tuple(checks))
        s = slots[(cx, cy)]
        fwd, left, right = s[fwd_name], s[left_name], s[right_name]
        triples.append((format(fwd, "x"), format(left, "x"), format(right, "x")))
        observed = edges.get((cx, cy, f))
        checks.append((cx, cy, f, fwd, observed))
        if fwd == 0 or observed == "open":
            continue
        return Geometry(tuple(triples), d, observed or "unobserved", (cx, cy, f) in locked, False,
                        tuple(checks))
    return Geometry(tuple(triples), None, None, False, False, tuple(checks))


# ---------------------------------------------------------------------------
# Tiles
# ---------------------------------------------------------------------------

def packed_grid(raw: bytes) -> List[List[bytes]]:
    """11x11 grid [cy][cx] of 32-byte 8X8D packed cells (por_view_tiles.pack_cell)."""
    rows = [raw[r * VIEW_SIZE:(r + 1) * VIEW_SIZE] for r in range(VIEW_SIZE)]
    grid = []
    for cy in range(CELLS):
        row = []
        for cx in range(CELLS):
            cell = tuple(rows[cy * CELL + r][cx * CELL + c] for r in range(CELL) for c in range(CELL))
            row.append(pvt.pack_cell(cell))
        grid.append(row)
    return grid


def central_grid(tile_grid: List[List[str]]) -> Tuple[Tuple[str, ...], ...]:
    return tuple(tuple(tile_grid[cy][cx] for cx in CENTRE_COLUMNS) for cy in range(CELLS))


def _stop_text(g: Geometry) -> str:
    return "none" if g.stop is None else str(g.stop)


# ---------------------------------------------------------------------------
# Correlation
# ---------------------------------------------------------------------------

def correlate(explore_dir: Path, install: Path, holdout: int = 0) -> Dict[str, Any]:
    """Run the whole analysis and return the report dict (deterministic, nothing written)."""
    if holdout < 0 or holdout == 1:
        raise Refusal(f"--holdout must be 0 (off) or at least 2, not {holdout}")
    explore_path = explore_dir / "explore.json"
    views_path = explore_dir / "views.jsonl"
    for p in (explore_path, views_path):
        if not p.is_file():
            raise Refusal(f"missing file {p.name} in the explore directory")
    info = load_explore(explore_path)
    views = load_views(views_path)
    if not views:
        raise Refusal("views.jsonl holds no views")

    blocks = sorted({v["geo_block"] for v in views})
    if len(blocks) > 1:
        raise Refusal(f"mixed GEO blocks in views.jsonl: {', '.join(blocks)}")
    block = blocks[0]
    if info.area_block is not None and info.area_block != block:
        raise Refusal(f"explore.json area block {info.area_block!r} differs from the views' {block!r}")
    raw_block, cells = load_geo_block(install, block)
    body_sha = hashlib.sha256(raw_block[2:]).hexdigest()
    if info.area_sha is not None and info.area_sha != body_sha:
        raise Refusal(f"GEO block {block} from the install does not match explore.json "
                      f"area.block_sha256")
    slots = {(c["x"], c["y"]): {k: c["edges"][k][0] for k in ("N", "E", "S", "W")} for c in cells}

    for v in views:
        v["geo"] = walk_geometry(slots, info.edges, info.locked, v["x"], v["y"], v["facing"])
        v["packed"] = packed_grid(v["raw"])

    # Tile ids: first appearance over the whole dataset, seq order, row-major.
    ids: Dict[bytes, str] = {}
    for v in views:
        for row in v["packed"]:
            for p in row:
                if p not in ids:
                    ids[p] = f"t{len(ids) + 1}"
        v["tile_grid"] = [[ids[p] for p in row] for row in v["packed"]]
        v["central"] = central_grid(v["tile_grid"])

    held = (lambda v: holdout > 0 and v["seq"] % holdout == 0)
    for v in views:
        v["held_out"] = held(v)
    training = [v for v in views if not v["held_out"]]

    groups = _tuple_groups(views)
    stop_counts = Counter(v["geo"].stop_slot for v in views if v["geo"].stop is not None)
    conflicts = _passability_conflicts(views)

    slot_effect = _slot_effect(training)
    pairs = _minimal_pairs(training)
    holdout_report = _holdout(views, holdout) if holdout else None

    multi = [g for g in groups if g["views"] >= 2]
    counts = {
        "views": len(views),
        "views_held_out": sum(1 for v in views if v["held_out"]),
        "views_training": len(training),
        "geo_block": block,
        "geo_block_sha256": body_sha,
        "tuple_groups": len(groups),
        "groups_single_view": len(groups) - len(multi),
        "groups_multi_view": len(multi),
        "groups_multi_deterministic": sum(1 for g in multi if g["deterministic"]),
        "groups_multi_nondeterministic": sum(1 for g in multi if not g["deterministic"]),
        "views_in_groups_single_view": sum(g["views"] for g in groups if g["views"] < 2),
        "stop_slot_values": sorted(stop_counts),
        "stop_distance_counts": {str(d): sum(1 for v in views if v["geo"].stop == d) for d in range(DEPTH)},
        "stop_none_views": sum(1 for v in views if v["geo"].stop is None),
        "stop_outside_grid_views": sum(1 for v in views if v["geo"].stop_outside),
        "stop_locked_views": sum(1 for v in views if v["geo"].stop_locked),
        "slot_effect_rows": len(slot_effect),
        "slot_effect_identical_rows": sum(1 for r in slot_effect if r["verdict"] == "identical"),
        "slot_effect_varying_rows": sum(1 for r in slot_effect if r["verdict"] == "varies"),
        "minimal_pairs": len(pairs),
        "minimal_pairs_zero_cell_diff": sum(1 for p in pairs if p["differing_cell_count"] == 0),
        "distinct_tile_ids": len(ids),
        "passability_conflicts": conflicts,
        "explore_status": info.status,
        "explore_edge_records": info.edge_records,
        "explore_locked_doors": len(info.locked),
    }
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "binds_wall_slot": False,
        "statement": STATEMENT,
        "notes": [
            "Passable = slot 0, or the observed edge is open. A stop is the first non-passable distance 0..3.",
            "Tile ids are assigned over every view in the dataset, held-out views included.",
            "Tuple groups use every view. Slot-effect and minimal pairs use training views only.",
            "Passability conflicts count edges where slot 0 is observed blocked, or slot non-zero is observed open.",
        ],
        "counts": counts,
        "holdout": holdout_report,
        "tuple_groups": groups,
        "slot_effect": slot_effect,
        "minimal_pairs": pairs,
        "tile_ids": {tid: p.hex() for p, tid in sorted(ids.items(), key=lambda kv: int(kv[1][1:]))},
        "views": [_view_record(v) for v in views],
    }


def _view_record(v: Dict[str, Any]) -> Dict[str, Any]:
    g: Geometry = v["geo"]
    return {
        "seq": v["seq"], "x": v["x"], "y": v["y"], "facing": v["facing"],
        "tuple": g.key, "stop": _stop_text(g), "stop_slot": g.stop_slot,
        "stop_status": g.stop_status, "stop_locked": g.stop_locked,
        "stop_outside_grid": g.stop_outside, "held_out": v["held_out"],
        "view_sha256": v["view_sha256"], "tile_grid": v["tile_grid"],
    }


def _tuple_groups(views: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    buckets: "OrderedDict[str, List[Dict[str, Any]]]" = OrderedDict()
    for v in views:
        buckets.setdefault(v["geo"].key, []).append(v)
    out = []
    for key, vs in buckets.items():
        shas = sorted({v["view_sha256"] for v in vs})
        g = vs[0]["geo"]
        out.append({
            "tuple": key, "stop": _stop_text(g), "stop_slot": g.stop_slot,
            "stop_status": g.stop_status, "stop_locked": g.stop_locked,
            "views": len(vs), "seqs": [v["seq"] for v in vs],
            "distinct_view_sha256": len(shas), "deterministic": len(shas) == 1,
            "view_sha256": shas,
        })
    out.sort(key=lambda r: (-r["views"], r["tuple"]))
    return out


def _passability_conflicts(views: List[Dict[str, Any]]) -> Dict[str, int]:
    seen = set()
    counts = {"slot0_observed_blocked": 0, "slot_nonzero_observed_open": 0}
    for v in views:
        for cx, cy, f, slot, observed in v["geo"].checks:
            if (cx, cy, f) in seen:
                continue
            seen.add((cx, cy, f))
            if slot == 0 and observed == "blocked":
                counts["slot0_observed_blocked"] += 1
            elif slot != 0 and observed == "open":
                counts["slot_nonzero_observed_open"] += 1
    return counts


def _slot_effect(training: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    buckets: Dict[Tuple[str, int], List[Dict[str, Any]]] = {}
    for v in training:
        g = v["geo"]
        if g.stop is None:
            continue
        buckets.setdefault((g.stop_slot, g.stop), []).append(v)
    rows = []
    for (slot, dist) in sorted(buckets, key=lambda k: (k[1], k[0])):
        vs = buckets[(slot, dist)]
        by_grid: "OrderedDict[Tuple[Tuple[str, ...], ...], List[int]]" = OrderedDict()
        for v in vs:
            by_grid.setdefault(v["central"], []).append(v["seq"])
        variants = []
        for grid, seqs in sorted(by_grid.items(), key=lambda kv: (-len(kv[1]), kv[1][0])):
            ids_in = sorted({tid for row in grid for tid in row})
            variants.append({"count": len(seqs), "seqs": seqs,
                             "central_ids": [list(row) for row in grid],
                             "id_set": ids_in})
        id_sets = Counter(tuple(var["id_set"]) for var in variants for _ in range(var["count"]))
        if len(vs) < 2:
            verdict = "single-view"
        elif len(by_grid) == 1:
            verdict = "identical"
        else:
            verdict = "varies"
        rows.append({
            "slot": slot, "distance": dist, "views": len(vs),
            "seqs": [v["seq"] for v in vs],
            "distinct_central_grids": len(by_grid),
            "verdict": verdict,
            "id_sets": [{"ids": list(s), "count": c}
                        for s, c in sorted(id_sets.items(), key=lambda kv: (-kv[1], kv[0]))],
            "grid_variants": variants,
        })
    return rows


def _minimal_pairs(training: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    by_key: "OrderedDict[str, List[Dict[str, Any]]]" = OrderedDict()
    for v in training:
        by_key.setdefault(v["geo"].key, []).append(v)
    keys = sorted(by_key)
    pairs: List[Dict[str, Any]] = []
    for i, ka in enumerate(keys):
        ga = by_key[ka][0]["geo"]
        for kb in keys[i + 1:]:
            gb = by_key[kb][0]["geo"]
            if ga.stop != gb.stop or len(ga.triples) != len(gb.triples):
                continue
            diffs = [(d, c) for d in range(len(ga.triples)) for c in range(3)
                     if ga.triples[d][c] != gb.triples[d][c]]
            if len(diffs) != 1:
                continue
            d, c = diffs[0]
            for va in by_key[ka]:
                for vb in by_key[kb]:
                    first, second = sorted((va, vb), key=lambda v: v["seq"])
                    cells = [[cx, cy] for cy in range(CELLS) for cx in range(CELLS)
                             if first["tile_grid"][cy][cx] != second["tile_grid"][cy][cx]]
                    pairs.append({
                        "seqs": [first["seq"], second["seq"]],
                        "entry": f"{ENTRY_LABELS[c]}_{d}",
                        "from": first["geo"].triples[d][c],
                        "to": second["geo"].triples[d][c],
                        "stop": _stop_text(first["geo"]),
                        "tuple_from": first["geo"].key,
                        "tuple_to": second["geo"].key,
                        "differing_cells": cells,
                        "differing_cell_count": len(cells),
                    })
    pairs.sort(key=lambda p: (p["differing_cell_count"], p["seqs"]))
    return pairs


def _holdout(views: List[Dict[str, Any]], n: int) -> Dict[str, Any]:
    held = [v for v in views if v["seq"] % n == 0]
    train = [v for v in views if v["seq"] % n != 0]
    analogs: Dict[Tuple[str, str], set] = {}
    for v in train:
        analogs.setdefault(v["geo"].stop_key, set()).add(v["central"])
    with_analog = matched = unmatched = no_analog = 0
    for v in held:
        grids = analogs.get(v["geo"].stop_key)
        if not grids:
            no_analog += 1
        else:
            with_analog += 1
            if v["central"] in grids:
                matched += 1
            else:
                unmatched += 1
    return {
        "every_nth": n,
        "held_out_views": len(held),
        "training_views": len(train),
        "held_out_seqs": [v["seq"] for v in held],
        "held_out_with_training_analog": with_analog,
        "central_grid_matches_an_analog": matched,
        "central_grid_matches_no_analog": unmatched,
        "held_out_without_training_analog": no_analog,
    }


# ---------------------------------------------------------------------------
# Markdown and output
# ---------------------------------------------------------------------------

def render_markdown(rep: Dict[str, Any]) -> str:
    c = rep["counts"]
    lines = [
        "# por_view_geo_correlate: first-person view vs GEO geometry",
        "",
        f"Status: `{rep['status']}`, playable: false, binds_wall_slot: false.",
        "",
        rep["statement"],
        "",
        "## Summary",
        "",
        f"- GEO block: `{c['geo_block']}` (body sha256 `{c['geo_block_sha256'][:16]}...`)",
        f"- explore status: `{c['explore_status']}` (partial or anomalous walks keep their views)",
        f"- views: {c['views']} ({c['views_training']} training, {c['views_held_out']} held out)",
        f"- tuple groups: {c['tuple_groups']} ({c['groups_multi_view']} with 2+ views, "
        f"{c['groups_single_view']} single-view; {c['views_in_groups_single_view']} views in single-view groups)",
        f"- multi-view groups: {c['groups_multi_deterministic']} deterministic (all views share one view sha256), "
        f"{c['groups_multi_nondeterministic']} non-deterministic (more than one view sha256)",
        f"- stop slot values seen: {', '.join(c['stop_slot_values']) or 'none'}",
        f"- stop distances: " + ", ".join(f"{d}: {n}" for d, n in c["stop_distance_counts"].items())
        + f", none: {c['stop_none_views']}",
        f"- stops outside the grid: {c['stop_outside_grid_views']}; stops on a locked door: {c['stop_locked_views']}",
        f"- slot-effect rows (training): {c['slot_effect_rows']} "
        f"({c['slot_effect_identical_rows']} identical, {c['slot_effect_varying_rows']} varying)",
        f"- minimal pairs (training): {c['minimal_pairs']} ({c['minimal_pairs_zero_cell_diff']} with zero differing cells)",
        f"- distinct tile ids: {c['distinct_tile_ids']}",
        f"- passability conflicts: slot 0 observed blocked {c['passability_conflicts']['slot0_observed_blocked']}, "
        f"slot non-zero observed open {c['passability_conflicts']['slot_nonzero_observed_open']}",
        "",
        "## Tuple groups (top %d by size)" % GROUP_TABLE_CAP,
        "",
        "| # | tuple | stop | views | distinct sha256 | deterministic | seqs |",
        "|---|---|---|---|---|---|---|",
    ]
    for i, g in enumerate(rep["tuple_groups"][:GROUP_TABLE_CAP], 1):
        seqs = ", ".join(str(s) for s in g["seqs"][:12]) + (" ..." if len(g["seqs"]) > 12 else "")
        lines.append(f"| {i} | `{g['tuple']}` | {g['stop']} | {g['views']} | "
                     f"{g['distinct_view_sha256']} | {'yes' if g['deterministic'] else '**no**'} | {seqs} |")
    nondet = [g for g in rep["tuple_groups"] if g["views"] >= 2 and not g["deterministic"]]
    lines += ["", "## Non-deterministic groups", ""]
    if not nondet:
        lines.append("None: every multi-view group has one view sha256 on this data.")
    for g in nondet:
        lines.append(f"- `{g['tuple']}`: {g['views']} views, {g['distinct_view_sha256']} distinct sha256; "
                     f"seqs {', '.join(str(s) for s in g['seqs'])}")
    lines += ["", "## Slot-effect table (training views)", "",
              "| stop slot | distance | views | distinct central grids | verdict | distinct id sets |",
              "|---|---|---|---|---|---|"]
    for r in rep["slot_effect"]:
        lines.append(f"| {r['slot']} | {r['distance']} | {r['views']} | {r['distinct_central_grids']} | "
                     f"{r['verdict']} | {len(r['id_sets'])} |")
    if not rep["slot_effect"]:
        lines.append("| - | - | - | - | - | - |")
    total_pairs = len(rep["minimal_pairs"])
    shown = rep["minimal_pairs"][:PAIR_TABLE_CAP]
    lines += ["", f"## Minimal pairs (training; {total_pairs} total, showing {len(shown)}; "
              "fewest differing cells first)", "",
              "| seqs | entry | from -> to | differing cells | cells (cx,cy) |",
              "|---|---|---|---|---|"]
    for p in shown:
        cells = " ".join(f"({cx},{cy})" for cx, cy in p["differing_cells"][:20])
        if len(p["differing_cells"]) > 20:
            cells += f" (+{len(p['differing_cells']) - 20} more)"
        lines.append(f"| {p['seqs'][0]}, {p['seqs'][1]} | {p['entry']} | '{p['from']}' -> '{p['to']}' | "
                     f"{p['differing_cell_count']} | {cells or '-'} |")
    if not shown:
        lines.append("| - | - | - | - | - |")
    lines += ["", "## Holdout check", ""]
    h = rep["holdout"]
    if h is None:
        lines.append("Not run (--holdout 0).")
    else:
        lines += [
            f"Every {h['every_nth']}th view held out: {h['held_out_views']} held out, {h['training_views']} training.",
            f"- held-out views with a training view of the same (stop slot, distance): {h['held_out_with_training_analog']}",
            f"  - central grid matches one of those analogs: {h['central_grid_matches_an_analog']}",
            f"  - central grid matches none of them: {h['central_grid_matches_no_analog']}",
            f"- held-out views with no training analog: {h['held_out_without_training_analog']}",
            "",
            "Counts only. A match is not a rule.",
        ]
    lines.append("")
    return "\n".join(lines)


def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def write_outputs(rep: Dict[str, Any], out_json: Optional[Path], out_md: Optional[Path]) -> None:
    if out_json is not None:
        out_json.write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    if out_md is not None:
        out_md.write_text(render_markdown(rep), encoding="utf-8", newline="\n")


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("explore_dir", type=Path, help="output directory of tools/por_explore.py")
    ap.add_argument("--install", type=Path, required=True,
                    help="Pool of Radiance install folder; read-only")
    ap.add_argument("--out-json", type=Path, default=None, help="JSON report path")
    ap.add_argument("--out-md", type=Path, default=None, help="Markdown report path")
    ap.add_argument("--holdout", type=int, default=0,
                    help="hold out every Nth view by seq (0 = off; 1 is refused)")
    args = ap.parse_args(argv)
    try:
        for out in (args.out_json, args.out_md):
            if out is not None and _is_within(out, args.install):
                raise Refusal(f"refusing to write {out.name} inside the install folder")
        rep = correlate(args.explore_dir, args.install, args.holdout)
        write_outputs(rep, args.out_json, args.out_md)
    except Refusal as exc:
        print(f"por_view_geo_correlate: refused: {exc}", file=sys.stderr)
        return 2
    except (OSError, pvt.PorViewError, pm.PorMapError) as exc:
        print(f"por_view_geo_correlate: refused: {exc}", file=sys.stderr)
        return 2
    c = rep["counts"]
    print(f"por_view_geo_correlate: {c['views']} views on {c['geo_block']}; {c['tuple_groups']} tuple groups "
          f"({c['groups_multi_deterministic']} multi-view deterministic, "
          f"{c['groups_multi_nondeterministic']} non-deterministic); "
          f"{c['minimal_pairs']} minimal pairs; observation only, binds no wall slot, playable: false")
    if args.out_json is not None:
        print(f"por_view_geo_correlate: wrote {args.out_json.name}")
    if args.out_md is not None:
        print(f"por_view_geo_correlate: wrote {args.out_md.name}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
