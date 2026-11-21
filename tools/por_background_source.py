#!/usr/bin/env python3
"""Status: OBSERVATION-ONLY. Binds no wall slot; playable: false.

Where does the Pool of Radiance background pattern come from? This tool takes the
background cells that tools/por_render_view.py LEARNS from captured first-person
views (one fixed 8x8 cell per view row, per survey) and searches the game's own
data for them, without deciding what they are.

Searched sources (each reported separately, per distinct learned cell)
  (a) every tile of every 8X8D*.DAX block, decoded with tools/por_view_tiles
      (build_tile_index: 4 bits per pixel, high nibble = even x, 32 bytes per tile);
  (b) every decoded block of every WALLDEF*.DAX (RLE-decoded with tools/por_map,
      no header check, so non-tile blocks are searched too);
  (c) GAME.OVR and START.EXE, raw bytes;
  (d) guest RAM dumps (1 MiB, the *ram*.bin files of the captured folders);
  (e) VGA dumps (vga*.bin). A dump whose bytes are all one value carries no
      information and is reported as such, not searched.

Forms searched for an EXACT match: the 32-byte 8X8D packed layout (high nibble first),
the same bytes with the nibbles swapped (low nibble first), and the 64-byte
one-byte-per-pixel expansion. Tiles are searched in the packed layout only.

NEAR match: a 32-byte window (packed layout, every byte offset, for the non-tile
sources) whose pixel-wise difference from the learned cell is at most
--near-threshold pixels (default 8). The reported distance is the number of
differing pixels out of 64. Every near search is a full sliding scan with early
exit; limits are written into the report.

What it does NOT claim
  * A hit is a byte-equal (or pixel-near) window. It does not say that the engine
    draws that window there, nor which wall, area or palette it belongs to.
  * The learned background is itself a hypothesis (tools/por_render_view.py H4); this
    tool searches for it and does not validate it.
  * The surveys' WALLDEF sets are the ones recorded in their render reports.

Usage
  python tools/por_background_source.py --install "G:/Games/Pool of Radiance/POOLRAD" \\
      --out data/work/por-background [--survey LABEL=DIR:AREA:W1,W2,W3 ...] \\
      [--ram FILE ...] [--near-threshold N]

  Without --survey the three surveys in DEFAULT_SURVEYS are used (area 1, area 2, area 8).
  Without --ram the *ram*.bin and vga*.bin files of DEFAULT_DUMP_DIRS are used.

  OUT must sit under a folder named "data" and must not be inside the install folder;
  otherwise the run is refused (exit 2) before anything is written. The install is
  opened read-only. Writes OUT/background-source.json and OUT/background-source.md.

Output: schema openua.por-background-source, schema_version 1, deterministic (sorted
keys, no timestamps, no absolute paths). Exit 0 on success; 2 on a named refusal.

Stdlib only. Uses tools/por_render_view (learn_background), tools/por_view_tiles
(tile decode and index), tools/por_map (DAX container and RLE) and tools/por_h2_orphans
(unpack_cell, the same unpacking the renderer uses for its background).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import struct
import sys
import time
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

import por_h2_orphans as h2o
import por_map as pm
import por_render_view as prv
import por_view_geo_correlate as pvg
import por_view_predict as pp
import por_view_tiles as pvt

SCHEMA = "openua.por-background-source"
SCHEMA_VERSION = 1
STATUS = "observation-only"
TOOL = "tools/por_background_source.py"
JSON_NAME = "background-source.json"
MD_NAME = "background-source.md"

PIXELS = 64
PACKED = 32
DEFAULT_NEAR_THRESHOLD = 8
DEFAULT_NEAR_DUMPS = 1   # near scans on the first RAM dump only (about 3 s per target each)
NEAR_CAP = 6          # near windows listed per target per source
EXACT_CAP = 4         # exact offsets listed per form per source
TILE_HIT_CAP = 6
WALLDEF_RE = re.compile(r"^WALLDEF\d*\.DAX$", re.IGNORECASE)
EXE_NAMES = ("GAME.OVR", "START.EXE")
REPO = Path(__file__).resolve().parent.parent

# label, survey folder (relative to the repo), area, WALLDEF sets (1, 2, 3).
DEFAULT_SURVEYS = [
    ("area1", "data/work/por-survey/synth-area1-GEO1_18", 1, (1, 3, 5)),
    ("area2", "data/work/por-survey/explore1", 2, (2, 4, 1)),
    ("area8", "data/work/por-survey/synth-area8-GEO8_16", 8, (9, 20, 23)),
]
DEFAULT_DUMP_DIRS = [
    "data/work/por-m1-20261119",
    "data/work/por-m1-20261119-run2",
    "data/work/por-survey/run1",
]

# Pixel-difference table for two packed bytes: NIB[(a << 8) | b] = differing pixels
# between the two bytes (two nibbles, one pixel each).
NIB = [0] * 65536
for _a in range(256):
	for _b in range(256):
		NIB[(_a << 8) | _b] = int((_a >> 4) != (_b >> 4)) + int((_a & 15) != (_b & 15))


class Refusal(Exception):
	"""A named refusal (exit 2): an argument, a folder, or an output location."""


# --------------------------------------------------------------------------
# Pixel forms
# --------------------------------------------------------------------------

def swap_nibbles(packed: bytes) -> bytes:
	return bytes(((b & 15) << 4) | (b >> 4) for b in packed)


def expand64(packed: bytes) -> bytes:
	"""64 bytes, one EGA index per byte, row-major (the renderer's own unpacking)."""
	return bytes(h2o.unpack_cell(packed))


def forms_of(packed: bytes) -> Dict[str, bytes]:
	return {
		"packed-4bpp": packed,
		"packed-4bpp-low-nibble-first": swap_nibbles(packed),
		"one-byte-per-pixel": expand64(packed),
	}


def pixel_hex(pixels: Sequence[int]) -> str:
	return "".join("%x" % (p & 15) for p in pixels)


def uniform_candidate(pixels: Sequence[int]) -> Dict[str, Any]:
	"""The single colour c whose uniform fill differs from the cell in the fewest pixels
	(ties to the smaller index). A flat cell gives distance 0."""
	best = None
	for c in range(16):
		d = sum(1 for p in pixels if p != c)
		if best is None or d < best[1]:
			best = (c, d)
	return {"colour": best[0], "distance": best[1], "flat_tile_hits": None}


# --------------------------------------------------------------------------
# Search primitives
# --------------------------------------------------------------------------

def exact_offsets(data: bytes, needle: bytes, cap: int = EXACT_CAP) -> Dict[str, Any]:
	offs, total = pvt.find_offsets(data, needle, cap)
	return {"count": total, "offsets": offs}


def nearest(windows: Iterable[Tuple[Any, bytes]], targets: Sequence[bytes], threshold: int,
            cap: int = NEAR_CAP) -> List[Dict[str, Any]]:
	"""For each target (a 32-byte packed cell), the best window by pixel distance, and the
	number of windows within `threshold` differing pixels (the first `cap` listed).

	Exact for every window whose distance is at most max(best so far, threshold): a
	window is abandoned only once its running distance reaches that limit, which cannot
	change the minimum or the within-threshold count."""
	n = len(targets)
	best = [PIXELS + 1] * n
	best_ref: List[Any] = [None] * n
	within = [0] * n
	within_refs: List[List[Tuple[int, Any]]] = [[] for _ in range(n)]
	for ref, w in windows:
		if len(w) != PACKED:
			continue
		for k in range(n):
			b = best[k]
			lim = b if b > threshold else threshold + 1
			t = targets[k]
			d = 0
			for i in range(PACKED):
				d += NIB[(w[i] << 8) | t[i]]
				if d >= lim:
					break
			else:
				if d < b:
					best[k] = d
					best_ref[k] = ref
				if d <= threshold:
					within[k] += 1
					if len(within_refs[k]) < cap:
						within_refs[k].append((d, ref))
	return [{"best": best[k], "best_ref": best_ref[k], "within": within[k],
	         "within_refs": within_refs[k]} for k in range(n)]


def scan_buffer(data: bytes, targets: Sequence[bytes], threshold: int, near: bool = True) -> List[Dict[str, Any]]:
	"""Exact (three forms) and near (sliding, every byte offset) search of one buffer for each
	target. Returns one dict per target, in order."""
	out: List[Dict[str, Any]] = []
	for packed in targets:
		ex = {name: exact_offsets(data, needle) for name, needle in forms_of(packed).items()}
		out.append({"exact": ex})
	if near:
		res = nearest(((o, data[o:o + PACKED]) for o in range(len(data) - PACKED + 1)),
		              targets, threshold)
		for rec, r in zip(out, res):
			rec["near"] = {"best": r["best"], "best_offset": r["best_ref"], "within": r["within"],
			               "within_offsets": [[d, o] for d, o in r["within_refs"]]}
	return out


# --------------------------------------------------------------------------
# Sources
# --------------------------------------------------------------------------

def tile_source(install: Path, targets: Sequence[bytes], threshold: int) -> Dict[str, Any]:
	"""(a) Every 8X8D tile, decoded by tools/por_view_tiles (its own index and skip rules)."""
	stats: Dict[str, Any] = {}
	index = pvt.build_tile_index(install, stats)
	exact = []
	for packed in targets:
		hits = index.get(packed, [])
		exact.append({"count": len(hits),
		              "hits": [{"file": f, "block": b, "tile": t} for f, b, t in hits[:TILE_HIT_CAP]]})
	res = nearest(((k, k) for k in index), targets, threshold)
	near = []
	for r in res:
		ref = r["best_ref"]
		near.append({"best": r["best"],
		             "best_hits": [] if ref is None else
		             [{"file": f, "block": b, "tile": t} for f, b, t in index[ref][:TILE_HIT_CAP]],
		             "within": r["within"]})
	summary = {"files": stats["files"], "files_failed": stats["files_failed"],
	           "blocks_total": stats["blocks_total"], "blocks_indexed": stats["blocks_indexed"],
	           "blocks_skipped": len(stats["blocks_skipped"]), "tiles_indexed": stats["tiles_indexed"],
	           "distinct_tiles": len(index)}
	return {"summary": summary, "exact": exact, "near": near, "index": index}


def walldef_blocks(install: Path) -> Tuple[List[Tuple[str, int, int, bytes]], Dict[str, Any]]:
	"""(b) Every RLE-decoded block of every WALLDEF*.DAX. Returns (file, block_id, index, raw)."""
	blocks: List[Tuple[str, int, int, bytes]] = []
	report: Dict[str, Any] = {"files": [], "files_failed": [], "blocks_total": 0, "blocks_decoded": 0,
	                          "blocks_failed": []}
	names = sorted(n for n in os.listdir(install) if WALLDEF_RE.match(n))
	for name in names:
		report["files"].append(name)
		try:
			data = (install / name).read_bytes()
			entries, base = pm.parse_dax(data)
		except (OSError, pm.PorMapError, struct.error) as exc:
			report["files_failed"].append({"file": name, "detail": str(exc)})
			continue
		for e in entries:
			report["blocks_total"] += 1
			try:
				comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
				raw = pm.rle_decode(comp, e.raw_size)
			except (pm.PorMapError, struct.error, IndexError, ValueError) as exc:
				report["blocks_failed"].append({"file": name, "block": e.block_id, "detail": str(exc)})
				continue
			report["blocks_decoded"] += 1
			blocks.append((name, e.block_id, e.index, raw))
	return blocks, report


def walldef_source(install: Path, targets: Sequence[bytes], threshold: int) -> Dict[str, Any]:
	blocks, report = walldef_blocks(install)
	exact: List[Dict[str, Any]] = [{} for _ in targets]
	for k, packed in enumerate(targets):
		for name, needle in forms_of(packed).items():
			hits = []
			total = 0
			for fname, bid, idx, raw in blocks:
				offs, n = pvt.find_offsets(raw, needle, EXACT_CAP)
				total += n
				for o in offs:
					if len(hits) < EXACT_CAP:
						hits.append({"file": fname, "block": bid, "toc_index": idx, "offset": o})
			exact[k][name] = {"count": total, "hits": hits}
	windows = (((fname, bid, o), raw[o:o + PACKED])
	           for fname, bid, idx, raw in blocks for o in range(len(raw) - PACKED + 1))
	res = nearest(windows, targets, threshold)
	near = []
	for r in res:
		ref = r["best_ref"]
		near.append({"best": r["best"],
		             "best_at": None if ref is None else {"file": ref[0], "block": ref[1], "offset": ref[2]},
		             "within": r["within"],
		             "within_at": [{"distance": d, "file": ref2[0], "block": ref2[1], "offset": ref2[2]}
		                           for d, ref2 in r["within_refs"]]})
	return {"summary": report, "exact": exact, "near": near}


def exe_source(install: Path, targets: Sequence[bytes], threshold: int) -> Dict[str, Any]:
	"""(c) GAME.OVR and START.EXE, raw bytes, from the install folder (read-only)."""
	present = {n.upper(): n for n in os.listdir(install)}
	out: Dict[str, Any] = {}
	for want in EXE_NAMES:
		real = present.get(want)
		if real is None:
			out[want] = {"present": False}
			continue
		data = (install / real).read_bytes()
		out[want] = {"present": True, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
		             "per_target": scan_buffer(data, targets, threshold)}
	return out


def dump_source(paths: Sequence[Path], targets: Sequence[bytes], threshold: int,
                near_dumps: int) -> List[Dict[str, Any]]:
	"""RAM dumps: exact on all of them, near only on the first `near_dumps` (time budget)."""
	out = []
	for i, p in enumerate(paths):
		data = p.read_bytes()
		out.append({"name": _label(p), "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest(),
		            "near_searched": i < near_dumps,
		            "per_target": scan_buffer(data, targets, threshold, near=i < near_dumps)})
	return out


def vga_source(paths: Sequence[Path], targets: Sequence[bytes]) -> List[Dict[str, Any]]:
	"""(e) VGA dumps. A dump that is a single repeated byte is reported as uninformative and
	not searched; any other dump gets the exact forms only (no planar layout is assumed)."""
	out = []
	for p in paths:
		data = p.read_bytes()
		distinct = len(set(data))
		rec: Dict[str, Any] = {"name": _label(p), "bytes": len(data), "distinct_byte_values": distinct,
		                       "sha256": hashlib.sha256(data).hexdigest()}
		if distinct <= 1:
			rec["status"] = "uninformative: every byte is %s" % ("0x%02X" % data[0] if data else "absent")
			rec["per_target"] = None
		else:
			rec["status"] = "searched (exact forms only)"
			rec["per_target"] = scan_buffer(data, targets, 0, near=False)
		out.append(rec)
	return out


def _label(p: Path) -> str:
	return "%s/%s" % (p.parent.name, p.name)


# --------------------------------------------------------------------------
# Surveys (learned background, read-only)
# --------------------------------------------------------------------------

def learn_survey(label: str, explore_dir: Path, install: Path, area: int,
                 wd_sets: Dict[int, Optional[int]]) -> Dict[str, Any]:
	inp = prv.load_inputs(explore_dir, install, area, wd_sets, False)
	rows = prv.learn_background(inp["views"], inp["geo"], inp["tables"])
	return {
		"label": label,
		"survey": explore_dir.name,
		"area": area,
		"geo_block": inp["block"],
		"views": len(inp["views"]),
		"wd_sets": {str(k): v for k, v in sorted(wd_sets.items())},
		"rows": [{"row": r["row"], "packed_hex": None if r["packed"] is None else r["packed"].hex(),
		          "pixels_hex": pixel_hex(r["pixels"]), "pixels": list(r["pixels"]),
		          "count": r["count"], "candidates": r["candidates"], "share": r["share"],
		          "flat": r["flat"], "colours": r["colours"], "note": r["note"]}
		         for r in rows],
	}


def build_targets(surveys: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
	"""One target per distinct learned packed cell, in first-appearance order."""
	by_packed: Dict[str, Dict[str, Any]] = {}
	order: List[str] = []
	for s in surveys:
		for r in s["rows"]:
			if r["packed_hex"] is None:
				continue
			key = r["packed_hex"]
			if key not in by_packed:
				by_packed[key] = {"packed_hex": key, "pixels_hex": r["pixels_hex"], "pixels": r["pixels"],
				                  "colours": r["colours"], "flat": r["flat"], "uses": []}
				order.append(key)
			by_packed[key]["uses"].append({"survey": s["label"], "area": s["area"], "row": r["row"],
			                               "share": r["share"], "count": r["count"]})
	targets = []
	for i, key in enumerate(order, 1):
		t = by_packed[key]
		t["id"] = "T%d" % i
		t["uniform"] = uniform_candidate(t["pixels"])
		targets.append(t)
	return targets


# --------------------------------------------------------------------------
# Analysis
# --------------------------------------------------------------------------

def check_out(out_dir: Path, install: Path) -> Path:
	"""Refuse unless the output folder sits under a folder named "data" and is not inside the install."""
	resolved = out_dir.resolve()
	if "data" not in [p.name for p in resolved.parents]:
		raise Refusal("refusing to write outputs: %s has no parent folder named data" % out_dir.name)
	if _is_within(resolved, install.resolve()):
		raise Refusal("refusing to write outputs inside the install folder")
	return resolved


def _is_within(child: Path, parent: Path) -> bool:
	try:
		child.relative_to(parent)
		return True
	except ValueError:
		return False


def parse_survey(spec: str) -> Tuple[str, Path, int, Dict[int, Optional[int]]]:
	"""LABEL=DIR:AREA:W1,W2,W3 (W may be 'none' for sets 2 and 3)."""
	if "=" not in spec:
		raise Refusal("survey spec must be LABEL=DIR:AREA:W1,W2,W3, got %r" % spec)
	label, rest = spec.split("=", 1)
	parts = rest.rsplit(":", 2)
	if len(parts) != 3:
		raise Refusal("survey spec must be LABEL=DIR:AREA:W1,W2,W3, got %r" % spec)
	folder, area_text, wd_text = parts
	try:
		area = int(area_text)
	except ValueError:
		raise Refusal("survey area must be an integer in %r" % spec)
	wds = wd_text.split(",")
	if len(wds) != 3:
		raise Refusal("survey needs three WALLDEF sets in %r" % spec)
	sets: Dict[int, Optional[int]] = {}
	for i, w in enumerate(wds, 1):
		if w.strip().lower() == "none":
			sets[i] = None
		else:
			try:
				sets[i] = int(w)
			except ValueError:
				raise Refusal("WALLDEF set must be an integer or none in %r" % spec)
	return label.strip(), Path(folder), area, sets


def default_surveys() -> List[Tuple[str, Path, int, Dict[int, Optional[int]]]]:
	out = []
	for label, folder, area, wds in DEFAULT_SURVEYS:
		out.append((label, REPO / folder, area, {1: wds[0], 2: wds[1], 3: wds[2]}))
	return out


def default_dumps() -> Tuple[List[Path], List[Path]]:
	ram: List[Path] = []
	vga: List[Path] = []
	for d in DEFAULT_DUMP_DIRS:
		folder = REPO / d
		if not folder.is_dir():
			continue
		for p in sorted(folder.iterdir()):
			if not p.is_file():
				continue
			name = p.name.lower()
			if name.startswith("vga") and name.endswith(".bin"):
				vga.append(p)
			elif "ram" in name and name.endswith(".bin"):
				ram.append(p)
	return ram, vga


def analyse(install: Path, survey_specs, ram_paths: List[Path], vga_paths: List[Path],
            threshold: int, near_dumps: int = DEFAULT_NEAR_DUMPS) -> Dict[str, Any]:
	if not install.is_dir():
		raise Refusal("install folder not found or not a directory: %s" % install.name)
	surveys = [learn_survey(label, folder, install, area, wds) for label, folder, area, wds in survey_specs]
	targets = build_targets(surveys)
	packed = [bytes.fromhex(t["packed_hex"]) for t in targets]

	timings: Dict[str, float] = {}
	t0 = time.perf_counter()
	tiles = tile_source(install, packed, threshold)
	timings["tiles"] = round(time.perf_counter() - t0, 2)
	t0 = time.perf_counter()
	walldef = walldef_source(install, packed, threshold)
	timings["walldef"] = round(time.perf_counter() - t0, 2)
	t0 = time.perf_counter()
	exes = exe_source(install, packed, threshold)
	timings["exe"] = round(time.perf_counter() - t0, 2)
	t0 = time.perf_counter()
	rams = dump_source(ram_paths, packed, threshold, near_dumps)
	timings["ram"] = round(time.perf_counter() - t0, 2)
	vgas = vga_source(vga_paths, packed)

	index = tiles["index"]
	for i, t in enumerate(targets):
		exact_where = []
		near_where = []
		hit = tiles["exact"][i]
		if hit["count"]:
			exact_where.append({"source": "tiles", "count": hit["count"], "hits": hit["hits"]})
		if walldef["exact"][i]:
			for form, rec in walldef["exact"][i].items():
				if rec["count"]:
					exact_where.append({"source": "walldef", "form": form, "count": rec["count"],
					                    "hits": rec["hits"]})
		for name, ex in _per_buffer(exes, i):
			for form, rec in ex["exact"].items():
				if rec["count"]:
					exact_where.append({"source": "exe", "name": name, "form": form,
					                    "count": rec["count"], "offsets": rec["offsets"]})
		for rec in rams:
			for form, r2 in rec["per_target"][i]["exact"].items():
				if r2["count"]:
					exact_where.append({"source": "ram", "name": rec["name"], "form": form,
					                    "count": r2["count"], "offsets": r2["offsets"]})
		for rec in vgas:
			if rec["per_target"] is None:
				continue
			for form, r2 in rec["per_target"][i]["exact"].items():
				if r2["count"]:
					exact_where.append({"source": "vga", "name": rec["name"], "form": form,
					                    "count": r2["count"], "offsets": r2["offsets"]})
		near_where.append({"source": "tiles", "best": tiles["near"][i]["best"],
		                   "within": tiles["near"][i]["within"], "best_hits": tiles["near"][i]["best_hits"]})
		near_where.append({"source": "walldef", "best": walldef["near"][i]["best"],
		                   "within": walldef["near"][i]["within"], "best_at": walldef["near"][i]["best_at"]})
		for name, ex in _per_buffer(exes, i):
			near_where.append({"source": "exe", "name": name, "best": ex["near"]["best"],
			                   "within": ex["near"]["within"], "best_offset": ex["near"]["best_offset"]})
		for rec in rams:
			if "near" not in rec["per_target"][i]:
				continue
			nr = rec["per_target"][i]["near"]
			near_where.append({"source": "ram", "name": rec["name"], "best": nr["best"],
			                   "within": nr["within"], "best_offset": nr["best_offset"]})
		t["exact"] = exact_where
		t["near"] = near_where
		t["status"] = _status(exact_where, near_where, threshold, t["flat"])
		t["caveat"] = FLAT_CAVEAT if t["flat"] else ""
		# Uniform fill: is the best uniform colour's own 32-byte tile present in a bank?
		uni = pvt.pack_cell([t["uniform"]["colour"]] * PIXELS)
		uhits = index.get(uni, [])
		t["uniform"]["flat_tile_hits"] = {
			"count": len(uhits),
			"hits": [{"file": f, "block": b, "tile": tt} for f, b, tt in uhits[:TILE_HIT_CAP]]}

	palette = sorted(_label(p) for folder in dump_dirs(ram_paths, vga_paths)
	                 for p in folder.iterdir() if p.is_file() and "pal" in p.name.lower())
	return {"surveys": surveys, "targets": targets, "_timings_s": timings,
	        "sources": {"tiles": tiles["summary"], "walldef": walldef["summary"],
	                    "exe": {k: {kk: vv for kk, vv in v.items() if kk != "per_target"}
	                            for k, v in exes.items()},
	                    "ram": [{"name": r["name"], "bytes": r["bytes"], "sha256": r["sha256"],
	                             "near_searched": r["near_searched"]} for r in rams],
	                    "vga": [{k: v for k, v in r.items() if k != "per_target"} for r in vgas],
	                    "palette_files": palette}}


def dump_dirs(ram_paths: Sequence[Path], vga_paths: Sequence[Path]) -> List[Path]:
	"""The folders the dumps came from (each once), for the palette-file census."""
	seen: List[Path] = []
	for p in list(ram_paths) + list(vga_paths):
		if p.parent not in seen:
			seen.append(p.parent)
	return seen


def _per_buffer(exes: Dict[str, Any], i: int):
	for name, rec in exes.items():
		if rec.get("present"):
			yield name, rec["per_target"][i]


FLAT_CAVEAT = ("Flat cell (one colour): a byte-equal window is any run of that byte, so RAM, EXE, WALLDEF "
               "and VGA hits are not evidence. Only a named tile hit is a concrete object, and even that does "
               "not show the background comes from it.")


def _status(exact_where, near_where, threshold, flat: bool = False) -> Dict[str, Any]:
	tile_exact = any(e["source"] == "tiles" for e in exact_where)
	if exact_where and (not flat or tile_exact):
		kind = "exact"
	elif exact_where:
		kind = "exact-uninformative-flat"
	else:
		cands = [n["best"] for n in near_where if n.get("best") is not None]
		best = min(cands) if cands else None
		kind = "near" if best is not None and best <= threshold else "none"
	best_near = None
	for n in near_where:
		if n.get("best") is None:
			continue
		if best_near is None or n["best"] < best_near["best"]:
			best_near = {"source": n["source"], "best": n["best"]}
	return {"kind": kind, "best_near": best_near}


# --------------------------------------------------------------------------
# Report
# --------------------------------------------------------------------------

QUESTION = ("Where does the background pattern that tools/por_render_view.py learns from the "
            "captured views come from in the game's data?")
NOTES = [
	"Observation only. Binds no wall slot, asserts no WALLDEF or 8X8D mapping, and is not a "
	"playable artifact (playable: false).",
	"An exact hit means the learned cell's bytes occur at that place in that source. It does not "
	"say the engine draws the cell from there.",
	"A near hit is a window differing from the learned cell in `distance` of the 64 pixels. Near "
	"hits are candidates, not sources.",
	"The learned cells are themselves hypotheses (H4 in tools/por_render_view.py). This tool "
	"searches for them; it does not validate them.",
]


def _strip(rows: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
	return [{k: v for k, v in r.items() if k != "pixels"} for r in rows]


def build_report(res: Dict[str, Any], install: Path, threshold: int, ram_paths: Sequence[Path],
                 vga_paths: Sequence[Path], near_dumps: int = DEFAULT_NEAR_DUMPS) -> Dict[str, Any]:
	targets = res["targets"]
	kinds = [t["status"]["kind"] for t in targets]
	for t in targets:
		for u in t["uses"]:
			u["positions"] = "x=0..%d, y=%d" % (prv.CELLS - 1, u["row"])
	surveys = []
	for s in res["surveys"]:
		surveys.append({"label": s["label"], "survey": s["survey"], "area": s["area"],
		                "geo_block": s["geo_block"], "views": s["views"], "wd_sets": s["wd_sets"],
		                "rows": _strip(s["rows"])})
	tgt = []
	for t in targets:
		tgt.append({"id": t["id"], "packed_hex": t["packed_hex"], "pixels_hex": t["pixels_hex"],
		            "colours": t["colours"], "flat": t["flat"], "uses": t["uses"],
		            "uniform": t["uniform"], "status": t["status"], "caveat": t["caveat"],
		            "exact": t["exact"], "near": t["near"]})
	return {
		"schema": SCHEMA,
		"schema_version": SCHEMA_VERSION,
		"tool": TOOL,
		"status": STATUS,
		"playable": False,
		"binds_wall_slot": False,
		"question": QUESTION,
		"notes": NOTES,
		"install": {"folder": install.name},
		"near_threshold_pixels": threshold,
		"near_cap": NEAR_CAP,
		"search": {
			"exact_forms": ["packed-4bpp", "packed-4bpp-low-nibble-first", "one-byte-per-pixel"],
			"tiles_exact_forms": ["packed-4bpp"],
			"ram_dumps": [_label(p) for p in ram_paths],
			"vga_dumps": [_label(p) for p in vga_paths],
			"limits": [
				"Near search: sliding 32-byte window at every byte offset, early exit at the running "
				"distance limit. Exact for every window within the threshold.",
				"Near search on tiles covers the distinct tile patterns of the banks, not each block.",
				"Near search on RAM covers only the first %d dump(s) (%s); the others are searched "
				"exactly (time budget, about 3 s per target per 1 MiB dump; --near-ram-dumps)."
				% (near_dumps, ", ".join(_label(p) for p in ram_paths[:near_dumps]) or "none"),
				"VGA dumps: no planar layout is assumed; exact forms only, and only if the dump is not "
				"a single repeated byte.",
				"Palette: the searched folders are scanned for file names containing 'pal'; none "
				"is a palette or DAC dump unless listed under sources.palette_files.",
			],
		},
		"surveys": surveys,
		"targets": tgt,
		"summary": {"targets": len(targets), "exact": kinds.count("exact"),
		            "exact_uninformative_flat": kinds.count("exact-uninformative-flat"),
		            "near_only": kinds.count("near"), "none": kinds.count("none")},
		"sources": res["sources"],
	}


def render_markdown(rep: Dict[str, Any]) -> str:
	L: List[str] = []
	L.append("# Pool of Radiance: source of the learned background")
	L.append("")
	L.append("**Status: OBSERVATION-ONLY. Binds no wall slot. `playable: false`.** "
	         "Generated by `%s`; schema `%s` v%d." % (TOOL, SCHEMA, SCHEMA_VERSION))
	L.append("")
	L.append("Question: %s" % QUESTION)
	L.append("")
	for n in NOTES:
		L.append("- %s" % n)
	L.append("")
	s = rep["summary"]
	L.append("Distinct learned cells: %d. Exact source match: %d. Flat cell matched only as byte runs "
	         "(uninformative): %d. Near only (<= %d px): %d. None: %d."
	         % (s["targets"], s["exact"], s["exact_uninformative_flat"], rep["near_threshold_pixels"],
	            s["near_only"], s["none"]))
	L.append("")
	L.append("## Learned rows (per survey)")
	L.append("")
	L.append("| survey | area | GEO block | WALLDEF sets | row | cell id | share | colours | pixels (row-major hex) |")
	L.append("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
	ids = {t["packed_hex"]: t["id"] for t in rep["targets"]}
	for sv in rep["surveys"]:
		wd = ",".join("%s" % sv["wd_sets"][k] for k in sorted(sv["wd_sets"]))
		for r in sv["rows"]:
			cid = ids.get(r["packed_hex"], "-") if r["packed_hex"] else "-"
			share = "-" if r["share"] is None else "%.2f" % r["share"]
			L.append("| %s | %d | %s | %s | %d | %s | %s | %s | `%s` |"
			         % (sv["survey"], sv["area"], sv["geo_block"], wd, r["row"], cid, share,
			            ",".join(str(c) for c in r["colours"]), r["pixels_hex"]))
	L.append("")
	L.append("## Distinct cells: where each one is (or is not) found")
	L.append("")
	for t in rep["targets"]:
		L.append("### %s: `%s`" % (t["id"], t["pixels_hex"]))
		L.append("")
		uses = "; ".join("%s row %d (%s)" % (u["survey"], u["row"], u["positions"]) for u in t["uses"])
		L.append("- Used as the background of: %s." % uses)
		L.append("- Colours %s, flat: %s. Status: **%s**." % (
			",".join(str(c) for c in t["colours"]), "yes" if t["flat"] else "no", t["status"]["kind"]))
		if t["caveat"]:
			L.append("- Caveat: %s" % t["caveat"])
		u = t["uniform"]
		ft = u["flat_tile_hits"]
		L.append("- Best uniform fill: colour %d, %d of 64 pixels differ. Its 32-byte tile in the banks: %s."
		         % (u["colour"], u["distance"],
		            "%d hit(s) %s" % (ft["count"], ", ".join("%s block %d tile %d" % (h["file"], h["block"], h["tile"])
		                                                     for h in ft["hits"])) if ft["count"] else "none"))
		if t["exact"]:
			for e in t["exact"]:
				L.append("- EXACT: %s" % _exact_text(e))
		else:
			L.append("- EXACT: none in tiles, WALLDEF blocks, GAME.OVR, START.EXE, RAM dumps or VGA dumps.")
		best = t["status"]["best_near"]
		if best is not None:
			L.append("- Best near (any source): %s, distance %d." % (best["source"], best["best"]))
		L.append("")
	L.append("## Sources searched")
	L.append("")
	src = rep["sources"]
	ts = src["tiles"]
	L.append("- 8X8D tiles: %d files, %d blocks indexed (%d tiles, %d distinct), %d blocks skipped, %d files failed."
	         % (len(ts["files"]) if isinstance(ts["files"], list) else ts["files"], ts["blocks_indexed"],
	            ts["tiles_indexed"], ts["distinct_tiles"], ts["blocks_skipped"], len(ts["files_failed"])))
	wd = src["walldef"]
	L.append("- WALLDEF blocks: %d files, %d blocks decoded of %d, %d failed."
	         % (len(wd["files"]), wd["blocks_decoded"], wd["blocks_total"], len(wd["blocks_failed"])))
	for name, rec in src["exe"].items():
		if rec.get("present"):
			L.append("- %s: %d bytes, sha256 %s." % (name, rec["bytes"], rec["sha256"][:16]))
		else:
			L.append("- %s: not present in the install." % name)
	for r in src["ram"]:
		L.append("- RAM dump %s: %d bytes." % (r["name"], r["bytes"]))
	for v in src["vga"]:
		L.append("- VGA dump %s: %d bytes, %d distinct byte value(s): %s." % (
			v["name"], v["bytes"], v["distinct_byte_values"], v["status"]))
	L.append("- Palette files in the searched folders: %s."
	         % (", ".join(src["palette_files"]) if src["palette_files"] else "none"))
	L.append("")
	L.append("## Limits")
	L.append("")
	for line in rep["search"]["limits"]:
		L.append("- %s" % line)
	L.append("")
	return "\n".join(L)


def _exact_text(e: Dict[str, Any]) -> str:
	if e["source"] == "tiles":
		return "tiles, %d hit(s): %s" % (e["count"], ", ".join(
			"%s block %d tile %d" % (h["file"], h["block"], h["tile"]) for h in e["hits"]))
	if e["source"] == "walldef":
		return "WALLDEF %s, %d hit(s): %s" % (e["form"], e["count"], ", ".join(
			"%s block %d offset %d" % (h["file"], h["block"], h["offset"]) for h in e["hits"]))
	if e["source"] == "exe":
		return "%s %s, %d hit(s) at offsets %s" % (e["name"], e["form"], e["count"], e["offsets"])
	return "%s %s, %d hit(s) at offsets %s" % (e["source"] + " " + e["name"], e["form"], e["count"], e["offsets"])


def write_outputs(rep: Dict[str, Any], out_dir: Path) -> List[Path]:
	out_dir.mkdir(parents=True, exist_ok=True)
	jp = out_dir / JSON_NAME
	mp = out_dir / MD_NAME
	jp.write_text(json.dumps(rep, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
	mp.write_text(render_markdown(rep), encoding="utf-8", newline="\n")
	return [jp, mp]


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(
		description="Search the game's data for the learned background cells (observation only, playable: false).")
	ap.add_argument("--install", type=Path, required=True, help="Pool of Radiance POOLRAD folder; read-only")
	ap.add_argument("--out", type=Path, required=True,
	                help="output folder; must sit under a folder named data and outside the install")
	ap.add_argument("--survey", action="append", default=None,
	                help="LABEL=DIR:AREA:W1,W2,W3 (repeatable; default: area1, area2, area8)")
	ap.add_argument("--ram", action="append", default=None,
	                help="RAM dump to search (repeatable; default: the *ram*.bin files of the captured folders)")
	ap.add_argument("--vga", action="append", default=None,
	                help="VGA dump to search (repeatable; default: the vga*.bin files of the captured folders)")
	ap.add_argument("--near-threshold", type=int, default=DEFAULT_NEAR_THRESHOLD,
	                help="near match: at most this many differing pixels (default %d)" % DEFAULT_NEAR_THRESHOLD)
	ap.add_argument("--near-ram-dumps", type=int, default=DEFAULT_NEAR_DUMPS,
	                help="near-search this many RAM dumps (the first ones); the rest are exact only (default %d)"
	                % DEFAULT_NEAR_DUMPS)
	args = ap.parse_args(argv)
	try:
		if args.near_threshold < 0 or args.near_threshold > PIXELS:
			raise Refusal("--near-threshold must be 0..%d" % PIXELS)
		if args.near_ram_dumps < 0:
			raise Refusal("--near-ram-dumps must be 0 or more")
		install = args.install
		out_dir = check_out(args.out, install)
		specs = [parse_survey(s) for s in args.survey] if args.survey else default_surveys()
		default_ram, default_vga = default_dumps()
		ram = [Path(p) for p in args.ram] if args.ram else default_ram
		vga = [Path(p) for p in args.vga] if args.vga else default_vga
		for p in ram + vga:
			if not p.is_file():
				raise Refusal("dump not found: %s" % p.name)
		res = analyse(install, specs, ram, vga, args.near_threshold, args.near_ram_dumps)
		timings = res.pop("_timings_s")
		rep = build_report(res, install, args.near_threshold, ram, vga, args.near_ram_dumps)
		paths = write_outputs(rep, out_dir)
	except (Refusal, pvg.Refusal, pvt.PorViewError, pm.PorMapError, ValueError, OSError) as exc:
		print("por_background_source: refused: %s" % exc, file=sys.stderr)
		return 2
	s = rep["summary"]
	print("por_background_source: %d distinct learned cells from %d survey(s); exact %d, near only %d, none %d"
	      % (s["targets"], len(rep["surveys"]), s["exact"], s["near_only"], s["none"]))
	print("por_background_source: scan seconds %s; observation only, binds no wall slot, playable: false"
	      % ", ".join("%s %.1f" % (k, v) for k, v in timings.items()))
	for p in paths:
		print("por_background_source: wrote %s" % p.name)
	return 0


if __name__ == "__main__":
	sys.exit(main())
