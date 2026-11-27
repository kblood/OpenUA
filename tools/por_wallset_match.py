#!/usr/bin/env python3
"""Pool of Radiance wall types -> FRUA wall-set (set, facet) suggestions.

Status: AUTOMATIC SUGGESTION, NOT VISUALLY VERIFIED. playable: false. This tool binds
nothing. Every proposal it writes is labelled "automatic suggestion, not visually
verified", and every manifest is a candidate for `tools/por_to_frua.py --manifest`,
not a decision. Option A stands: the walls are FRUA's own art, and only the
PoR-slot -> FRUA-texture-nibble choice is suggested here.

What it does (read-only on both installs; writes only under --out)
  1. FRUA sets. `tools/art_convert.py` converts the DOS HLIB wall libraries
     (8X8DB.TLB = sets 1..9, 8X8DC.TLB = sets 10..16) to Mac GLIB in memory, and
     `tools/wall_extract.py` reads the GLIB. Set id = entry index (DB) or entry
     index + 9 (DC), as boot.c:13591-13598 (wallset_for_id). Item 0 of each set is
     its palette item (first colour, count, RGB triples). Items 1..47 are pieces.
     The five facet pieces are items 8, 18, 27, 36, 45 (boot.c:12428,
     g_cw_facet_piece), so FRUA facet f of set s is one piece.
  2. PoR wall types. A PoR wall type is (area, WALLDEF block B, record R, row t,
     set position s). One WALLDEF record is 780 bytes = 5 rows x 156 slots
     (por_view_predict.WALLDEF_RECORD). The record is relocated as set position s by
     `por_view_predict.relocate`, and each slot id N is tile index N - SYMBOL_SET_FIX[s]
     in the 8X8D bank paired with the record (`por_wall_binding._bank_block`,
     `por_view_predict.bank_for`). The 156 slot tiles of row t are drawn on a 12 x 13
     display grid. That grid is for display only: the real screen layout of a row is
     not established.
  3. Proposals. For each PoR wall type, every FRUA (set, facet) candidate is scored
     by the structure-only measure below. The best and second-best are kept.
  4. Manifests. Each area with a wall-set assignment gets a manifest
     `{"wall_bindings": {"S": N}}` in the form tools/por_to_frua.py accepts (only that
     key). The manifest is checked with `por_to_frua.load_manifest` before it is
     written.

The FRUA binding space. A manifest can only name texture nibbles 1..15 (por_to_frua
--manifest). A nibble n selects group (n-1)//5, which selects the root set through
ART_BLOCK (dsn.py:146: groups 0, 1, 2 -> sets 5, 8, 1), and facet (n-1)%5. So the
expressible FRUA candidates are sets 5, 8 and 1 with facets 0..4 (15 candidates).
Other sets are scored and reported, but they cannot be written by a manifest
without changing ART_BLOCK. They are marked `not-expressible`.

The slot to PoR-row link. GEO slot S selects wallset (S-1)//5 and row (S-1)%5 of the
relocated WALLDEF tables (por_view_predict.draw_3d_8x8_titles, lines 240-247). So the
PoR row for slot S is row (S-1)%5 of the record loaded as set (S-1)//5 + 1.
Which WALLDEF block each set position loads is NOT established. The only candidate
source in the repo is the LOAD_PIECES census (`tools/por_loadpieces_census.py`), and
it is labelled hypothesis-unverified. This tool follows the census rule below and
writes every alternative into the report. An area with no usable census occurrence
gets no manifest.

Assignment rule (per area A; the ECL-to-area match ECLA.DAX <-> area A is an
ASSUMPTION, and the census labels its CoK reading unverified):
  - occurrences with archive ECLA.DAX, conservative framing first, then spec-menus;
    within a framing, ascending ECL block id;
  - a set operand is "none" when the census gives no block for it (value 255, the
    "reset" case); the loader refuses 127 (docs/por-wall-art-delivery.md 2.4), so an
    occurrence whose used set names 127 is refused;
  - the first occurrence whose used sets all name WALLDEF blocks present in
    WALLDEF{A}.DAX is taken. The record used for set k is record 0 of that block
    (the call record, por_view_predict.load_walldef_records).

Similarity (structure only; palette free). For an image of opaque pixels:
  eq_h      share of horizontally adjacent opaque pairs with equal index
  eq_v      the same, vertically
  distinct  distinct opaque index values, divided by 16 and capped at 1
            (16 = EGA size, the smaller of the two index spaces)
  opaque    opaque pixels / all pixels
  aspect    clamp(0.5 + log2(w/h)/4, 0, 1)
  occ       8 x 8 grid of area-averaged opaque fraction (64 values)
  score = 1 - (|d eq_h| + |d eq_v| + |d distinct| + |d opaque| + |d aspect|
               + 2 * mean_over_64 |d occ|) / 7, in [0, 1].
Colour is NOT used. The PoR palette (EGA) is assumed by tools/por_8x8d.py, and the
FRUA set palette band (CLUT 32..68) is the set's own item 0. The shared level CLUT
is unresolved (docs/por-frua-target-mapping.md section 3). A score therefore says
how alike the textures' structure is, not how they look. Nothing here is validated
against a screenshot.

Inputs
  --install DIR   the Pool of Radiance folder or its POOLRAD subfolder (read only).
                  Default: env OPENUA_POR_INSTALL.
  --frua DIR      the folder holding 8X8DB.TLB and 8X8DC.TLB (read only).
                  Default: env OPENUA_FRUA_DOS.
  --loadpieces F  a por_loadpieces.json written by tools/por_loadpieces_census.py.
                  Without it, no manifest is written (the report says so).
  --out DIR       output folder. It must be new or empty, must not lie inside the
                  install, and should lie inside a folder named `data`.

Outputs (deterministic: sorted keys, no timestamps, no absolute paths)
  OUT/por-wallset-match.json    schema openua.por-wallset-match, all proposals
  OUT/por-wallset-match.md      readable summary, assumptions and alternatives
  OUT/frua/set-NN.png           one contact sheet per FRUA set (items 1..47)
  OUT/frua/facet-pieces.png     rows = sets 1..16, columns = facets 0..4
  OUT/por/area-A.png            rows = (block, record, set position), columns = rows t
  OUT/manifests/area-A.json     wall_bindings only, for por_to_frua --manifest

Per-area set choice (--choose-art-sets; OFF by default, the outputs above are unchanged
without it). A manifest's `art_sets` key [A, B, C] sets the GEO's HDR[4..6], so any three
wall sets can be named, not only 5, 8, 1. With the flag, each area takes the three distinct
sets from DESIGN_ART_IDS that maximise the sum, over its assigned wall rows, of the best
score of that row among those sets' facets (exhaustive over all 364 triples). The manifest
then carries `art_sets` and the nibbles of that triple. The ids are restricted to those the
shipped designs use (section 2b of docs/por-wallset-match.md). Output (use a new folder):
  python tools/por_wallset_match.py ... --choose-art-sets --out data/work/por-wallset-match-sets

Exit codes: 0 ok; 2 refused (named reason, nothing written).
"""
from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import struct
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))

import art_convert as ac                # DOS HLIB -> Mac GLIB (in memory only)
import dsn                              # ART_BLOCK (root sets for groups 0..2)
import por_8x8d as p8                   # EGA_PALETTE (assumed PoR colours)
import por_render_view as prv           # encode_png, stdlib PNG writer
import por_view_geo_correlate as pvg    # find_dax, Refusal
import por_view_predict as pvp          # relocate, SYMBOL_SET_FIX, load_8x8d, bank_for
import por_wall_binding as pwb          # read_walldef_blocks, _bank_block
import wall_extract as wx               # GLIB reader for FRUA sets
import por_wallset_roles as pwr         # curated FRUA wall-set roles (round 2, --role-facets)

SCHEMA = "openua.por-wallset-match"
SCHEMA_VERSION = 0
TOOL = "tools/por_wallset_match.py"
STATUS = "automatic-suggestion-not-visually-verified"
LABEL = "automatic suggestion, not visually verified"
LOAD_LABEL = "hypothesis-unverified-for-por"
DEFAULT_OUT = "data/work/por-wallset-match"
DATA_DIR_NAME = "data"
ENV_INSTALL = "OPENUA_POR_INSTALL"
ENV_FRUA = "OPENUA_FRUA_DOS"

DB_FILE = "8X8DB.TLB"
DC_FILE = "8X8DC.TLB"
DB_IDS_OFFSET = 0          # DB entry i = set i (1..9)
DC_IDS_OFFSET = 9          # DC entry j = set j + 9 (10..16)
SET_IDS = tuple(range(1, 17))
FACET_ITEMS = (8, 18, 27, 36, 45)     # boot.c:12428 g_cw_facet_piece
N_FACETS = len(FACET_ITEMS)
N_PIECES = 47                         # items 1..47; item 0 is the palette item
PAL_ITEM = 0
FRUA_TRANSPARENT = 255                # wall_extract.py: 255 = transparent
ART_SETS = tuple(int(v) for v in dsn.ART_BLOCK[:3])   # (5, 8, 1)
N_NIBBLES = 15
NIBBLE_OK = tuple(range(1, N_NIBBLES + 1))
# Wall-set ids that shipped FRUA designs name in HDR[4..6] (scanned 2026-11-25 over HEIRS.DSN
# GEO001..040 and TUTORIAL.DSN GEO040: 1, 2, 4, 5, 6, 7, 8 and 10..16; 255 = overland, not a
# wall set). Ids 3 and 9 are valid to the engine (boot.c wallset_for_id) but no shipped design
# uses them, so the per-area choice does not offer them. Test: test_por_wallset_match.py.
DESIGN_ART_IDS = (1, 2, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 15, 16)
ART_SET_COUNT = 3                                     # HDR[4..6] = Wall1..3
CHOICE_RULE = ("exhaustive over the 3-subsets of DESIGN_ART_IDS; per area, maximise the sum of each "
			   "wall row's best facet score within the triple; ties go to the smaller triple (sorted)")

WALLDEF_ROWS = 5                      # facets / rows per record
ROW_SLOTS = 156                       # slots per row
RECORD = pvp.WALLDEF_RECORD           # 780
MOSAIC_COLS = 12
MOSAIC_ROWS = 13                      # 12 x 13 = 156 display cells
TILE = 8
MOS_W = MOSAIC_COLS * TILE            # 96
MOS_H = MOSAIC_ROWS * TILE            # 104
POR_EMPTY = 255                       # slot id 0: nothing drawn
POR_OUT = 254                         # id outside the bank: magenta
SET_POSITIONS = (1, 2, 3)
DISTINCT_CAP = 16
MAGENTA = (255, 0, 255)
BG_EMPTY = (40, 40, 40)
EXPRESSIBLE_SETS = ART_SETS

SHEET_SCALE_FRUA = 4
SHEET_CELL = 112
SHEET_COLS = 8
SHEET_GAP = 4
PORSCALE = 1
PORGAP = 4

FAIL_REFUSAL = 2


class Refusal(Exception):
	"""A named refusal. Nothing is written when it is raised before the outputs."""


# --------------------------------------------------------------------------
# FRUA wall sets (read only, in-memory conversion)
# --------------------------------------------------------------------------

def _fold_piece(sub: bytes, j: int) -> Optional[Dict[str, Any]]:
	"""Item j of a set GLIB as {w, h, px}, or None for an empty or short item."""
	p = wx.piece(sub, j)
	if p is None:
		return None
	w, h = p["w"], p["h"]
	if w == 0 or h == 0:
		return {"w": w, "h": h, "px": b"", "flags": p["flags"]}
	if len(p["px"]) < w * h:
		raise Refusal("set item %d: %d body bytes for %dx%d" % (j, len(p["px"]), w, h))
	return {"w": w, "h": h, "px": bytes(p["px"][:w * h]), "flags": p["flags"]}


def parse_frua_library(data: bytes, id_offset: int, label: str) -> Dict[int, Dict[str, Any]]:
	"""Every wall set of one DOS wall library, keyed by set id (1..16)."""
	try:
		glib = ac.convert(data, to=ac.GLIB)
	except ac.UnsupportedPiece as exc:
		raise Refusal("%s: art_convert refused an entry: %s" % (label, exc))
	except (ac.BadContainer, ValueError, struct.error) as exc:
		raise Refusal("%s: not a readable HLIB container: %s" % (label, exc))
	try:
		top = wx.glib_entries(glib)
	except ValueError as exc:
		raise Refusal("%s: converted container is not a GLIB: %s" % (label, exc))
	sets: Dict[int, Dict[str, Any]] = {}
	for i in range(1, len(top)):
		o, e = top[i]
		sub = glib[o:e]
		if sub[:4] != b"GLIB":
			continue                      # the word-table entry 0 is not a set
		sid = i + id_offset
		pal = _palette(sub)
		items = {j: _fold_piece(sub, j) for j in range(1, N_PIECES + 1)}
		sets[sid] = {"set": sid, "entry": i, "palette": pal, "items": items,
					 "item_count": len(wx.glib_entries(sub))}
	return sets


def _palette(sub: bytes) -> Dict[str, Any]:
	"""Item 0: 8-byte entry header (rows, xhot = first colour, yhot = count, stride, flags),
	then count RGB triplets. The band is [first, first + count)."""
	o, e = wx.glib_entries(sub)[PAL_ITEM]
	body = sub[o:e]
	if len(body) < 8:
		raise Refusal("palette item is %d bytes, shorter than its header" % len(body))
	_rows, first, count = struct.unpack_from(">Hhh", body, 0)
	if count <= 0 or 8 + 3 * count > len(body):
		raise Refusal("palette item: count %d does not fit %d bytes" % (count, len(body)))
	rgb = [tuple(body[8 + 3 * k: 8 + 3 * k + 3]) for k in range(count)]
	return {"first": first, "count": count, "rgb": rgb}


def load_frua(frua: Path) -> Dict[int, Dict[str, Any]]:
	"""`frua` is the folder holding the wall libraries, or the install root (its DISK2)."""
	if not (frua / DB_FILE).is_file() and (frua / "DISK2" / DB_FILE).is_file():
		frua = frua / "DISK2"
	sets: Dict[int, Dict[str, Any]] = {}
	for name, off in ((DB_FILE, DB_IDS_OFFSET), (DC_FILE, DC_IDS_OFFSET)):
		path = frua / name
		if not path.is_file():
			raise Refusal("%s not found in %s" % (name, frua.name))
		sets.update(parse_frua_library(path.read_bytes(), off, name))
	missing = [s for s in SET_IDS if s not in sets]
	if missing:
		raise Refusal("FRUA wall sets missing: %s" % missing)
	return sets


def frua_candidates(sets: Dict[int, Dict[str, Any]]) -> List[Dict[str, Any]]:
	"""Every (set, facet) candidate for sets 1..16, with its item and expressibility."""
	cands: List[Dict[str, Any]] = []
	for sid in SET_IDS:
		s = sets[sid]
		for f in range(N_FACETS):
			item = s["items"].get(FACET_ITEMS[f])
			# A facet is usable only if it has at least one opaque pixel: an all-transparent
			# piece draws nothing (set 12 facet 0 is 8x1, 100% transparent; docs/por-group2-walls.md).
			ok = item is not None and item["w"] > 0 and item["h"] > 0 \
				and any(px != FRUA_TRANSPARENT for px in item["px"][: item["w"] * item["h"]])
			cand ={"set": sid, "facet": f, "item": FACET_ITEMS[f], "usable": ok,
					"expressible": sid in EXPRESSIBLE_SETS,
					"nibble": nibble_for(sid, f) if sid in EXPRESSIBLE_SETS else None}
			if ok:
				cand["w"], cand["h"] = item["w"], item["h"]
				cand["features"] = image_features(item["px"], item["w"], item["h"], {FRUA_TRANSPARENT})
			cands.append(cand)
	return cands


def nibble_for(set_id: int, facet: int) -> int:
	"""The manifest nibble that names (set, facet): group g = index of set in ART_SETS,
	nibble = 5g + facet + 1 (por_to_frua.wall_line, boot.c:13605-13625)."""
	if set_id not in ART_SETS:
		raise Refusal("set %d is not reachable by a manifest (ART_BLOCK names %s)"
					  % (set_id, ", ".join(str(v) for v in ART_SETS)))
	g = ART_SETS.index(set_id)
	return 5 * g + facet + 1


# --------------------------------------------------------------------------
# PoR wall types (read only)
# --------------------------------------------------------------------------

def unpack_tile(packed: bytes) -> bytes:
	"""One 32-byte packed 8x8 tile -> 64 indices, row-major (high nibble = even x)."""
	out = bytearray(TILE * TILE)
	for y in range(TILE):
		for x in range(TILE):
			b = packed[y * 4 + x // 2]
			out[y * TILE + x] = (b >> 4) if x % 2 == 0 else (b & 0x0F)
	return bytes(out)


def por_row_mosaic(table: Sequence[int], row: int, tiles: Optional[List[bytes]],
				   set_pos: int) -> Tuple[bytes, Dict[str, int]]:
	"""Row t of a relocated table drawn as a 12 x 13 grid of tiles (display layout).
	Slot id 0 -> POR_EMPTY; id outside the bank -> POR_OUT; else the tile's index."""
	stats = {"slots": ROW_SLOTS, "empty": 0, "in_bank": 0, "out_of_bank": 0}
	px = bytearray([POR_EMPTY]) * (MOS_W * MOS_H)
	ids = table[row * ROW_SLOTS:(row + 1) * ROW_SLOTS]
	fix = pvp.SYMBOL_SET_FIX[set_pos]
	for pos, nid in enumerate(ids):
		cx, cy = (pos % MOSAIC_COLS) * TILE, (pos // MOSAIC_COLS) * TILE
		if nid == 0:
			stats["empty"] += 1
			continue
		idx = nid - fix
		if tiles is None or not (0 <= idx < len(tiles)):
			stats["out_of_bank"] += 1
			for y in range(TILE):
				o = (cy + y) * MOS_W + cx
				px[o:o + TILE] = bytes([POR_OUT]) * TILE
			continue
		stats["in_bank"] += 1
		t = unpack_tile(tiles[idx])
		for y in range(TILE):
			o = (cy + y) * MOS_W + cx
			px[o:o + TILE] = t[y * TILE:(y + 1) * TILE]
	return bytes(px), stats


def load_por_bank(install: Path, area: int) -> Dict[str, Any]:
	try:
		path = pvg.find_dax(install, "8X8D%d.DAX" % area)
		return pvp.load_8x8d(path)
	except (pvg.Refusal, OSError) as exc:
		raise Refusal("area %d: 8X8D bank unreadable: %s" % (area, exc))


def walldef_blocks(install: Path, area: int) -> List[Dict[str, Any]]:
	try:
		return pwb.read_walldef_blocks(install, area)
	except pwb.Refusal as exc:
		raise Refusal("area %d: %s" % (area, exc))


def por_types(install: Path, area: int, blocks: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
	"""Every (block, record, set position, row) PoR wall type of one area, with its mosaic."""
	bank = load_por_bank(install, area)
	out: List[Dict[str, Any]] = []
	for blk in blocks:
		if blk["flag"] is not None or not blk["raw"]:
			continue
		raw = blk["raw"]
		k = len(raw) // RECORD
		for i in range(k):
			rec = raw[i * RECORD:(i + 1) * RECORD]
			bank_block = pwb._bank_block(blk["block"], k, i)
			status, tiles = pvp.bank_for(bank, bank_block)
			for s in SET_POSITIONS:
				table, _wraps = pvp.relocate(rec, s)
				for t in range(WALLDEF_ROWS):
					px, stats = por_row_mosaic(table, t, tiles, s)
					key = "A%d-B%d-R%d-s%d-t%d" % (area, blk["block"], i, s, t)
					entry = {"key": key, "area": area, "block": blk["block"], "record": i,
							 "records_in_block": k, "set_pos": s, "row": t,
							 "bank_block": bank_block, "bank_status": status,
							 "px": px, "stats": stats}
					entry["features"] = image_features(px, MOS_W, MOS_H, {POR_EMPTY, POR_OUT})
					out.append(entry)
	return out


# --------------------------------------------------------------------------
# Structure-only similarity
# --------------------------------------------------------------------------

def _clamp(v: float) -> float:
	return 0.0 if v < 0.0 else (1.0 if v > 1.0 else v)


def image_features(px: bytes, w: int, h: int, transparent: set) -> Dict[str, Any]:
	"""The structure features of one image. `transparent` lists the index values that
	are not opaque (FRUA: {255}; PoR mosaic: {254, 255})."""
	n = w * h
	px = px[:n]
	op = [v not in transparent for v in px]
	n_op = sum(op)
	eq_h = pairs_h = eq_v = pairs_v = 0
	for y in range(h):
		row = y * w
		for x in range(w - 1):
			a = row + x
			if op[a] and op[a + 1]:
				pairs_h += 1
				eq_h += px[a] == px[a + 1]
	for y in range(h - 1):
		for x in range(w):
			a = y * w + x
			if op[a] and op[a + w]:
				pairs_v += 1
				eq_v += px[a] == px[a + w]
	distinct = len({px[i] for i in range(n) if op[i]})
	occ: List[float] = []
	for gy in range(8):
		y0, y1 = gy * h // 8, max(gy * h // 8 + 1, (gy + 1) * h // 8)
		for gx in range(8):
			x0, x1 = gx * w // 8, max(gx * w // 8 + 1, (gx + 1) * w // 8)
			cnt = tot = 0
			for y in range(y0, min(y1, h)):
				for x in range(x0, min(x1, w)):
					tot += 1
					cnt += op[y * w + x]
			occ.append(cnt / tot if tot else 0.0)
	return {"eq_h": eq_h / pairs_h if pairs_h else 0.0,
			"eq_v": eq_v / pairs_v if pairs_v else 0.0,
			"distinct": min(1.0, distinct / DISTINCT_CAP),
			"opaque": n_op / n if n else 0.0,
			"aspect": _clamp(0.5 + math.log2(w / h) / 4) if w and h else 0.0,
			"occ": occ}


def similarity(a: Dict[str, Any], b: Dict[str, Any]) -> float:
	scal = (abs(a["eq_h"] - b["eq_h"]) + abs(a["eq_v"] - b["eq_v"])
			+ abs(a["distinct"] - b["distinct"]) + abs(a["opaque"] - b["opaque"])
			+ abs(a["aspect"] - b["aspect"]))
	occ = sum(abs(x - y) for x, y in zip(a["occ"], b["occ"])) / 64.0
	return 1.0 - (scal + 2.0 * occ) / 7.0


def rank(poi: Dict[str, Any], cands: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
	"""Usable candidates ranked by score (desc), then set, then facet. Deterministic."""
	scored = []
	for c in cands:
		if not c["usable"]:
			continue
		scored.append({"set": c["set"], "facet": c["facet"], "item": c["item"],
					   "expressible": c["expressible"], "nibble": c["nibble"],
					   "score": round(similarity(poi["features"], c["features"]), 4)})
	scored.sort(key=lambda r: (-r["score"], r["set"], r["facet"]))
	return scored


def proposal(poi: Dict[str, Any], cands: List[Dict[str, Any]]) -> Dict[str, Any]:
	ranked = rank(poi, cands)
	expr = [r for r in ranked if r["expressible"]]
	out = {"label": LABEL,
		   "best": ranked[0] if ranked else None,
		   "second": ranked[1] if len(ranked) > 1 else None,
		   "best_expressible": expr[0] if expr else None,
		   "second_expressible": expr[1] if len(expr) > 1 else None}
	return out


# --------------------------------------------------------------------------
# Per-area set choice (--choose-art-sets). Scores are kept in milli-units so the totals
# and the tie-break are exact integers.
# --------------------------------------------------------------------------

def score_table(poi: Dict[str, Any], cands: List[Dict[str, Any]]) -> Dict[Tuple[int, int], int]:
	"""(set, facet) -> score in milli-units, for every usable candidate (rank's rounded score)."""
	return {(r["set"], r["facet"]): int(round(r["score"] * 1000)) for r in rank(poi, cands)}


def triple_best(table: Dict[Tuple[int, int], int], triple: Sequence[int]) -> Optional[Dict[str, Any]]:
	"""The best (set, facet) of one wall row over the sets of a triple. Ties: lower set, then
	lower facet (the same order as rank). None when no facet of the triple is usable."""
	best = None
	for i, s in enumerate(triple):
		for f in range(N_FACETS):
			sc = table.get((s, f))
			if sc is None:
				continue
			key = (sc, -s, -f)
			if best is None or key > best[0]:
				best = (key, {"set": s, "facet": f, "group": i, "score_milli": sc})
	return None if best is None else best[1]


# Role-based binding (--role-facets). A solid wall (PoR door flag 0) takes the PLAIN WALL facet
# (facet 0) of the group whose facet 0 scores best; an edge with door flag >= 1 takes the DOOR
# facet (facet 4) of the group whose facet 4 scores best. Facets 3 then 1 are used only when no
# facet 4 of the triple is usable (transparent facets are excluded by frua_candidates).
SOLID_FACET = 0
DOOR_FACET = 4
DOOR_FALLBACK_FACETS = (3, 1)


def triple_best_facet(table: Dict[Tuple[int, int], int], triple: Sequence[int],
					  facet: int, allowed: Optional[Sequence[int]] = None) -> Optional[Dict[str, Any]]:
	"""triple_best restricted to one facet: the best group of the triple for that facet.
	Ties: lower set. None when no set of the triple has that facet usable. `allowed`
	(optional) restricts the sets considered to those ids."""
	best = None
	for i, s in enumerate(triple):
		if allowed is not None and s not in allowed:
			continue
		sc = table.get((s, facet))
		if sc is None:
			continue
		key = (sc, -s)
		if best is None or key > best[0]:
			best = (key, {"set": s, "facet": facet, "group": i, "score_milli": sc})
	return None if best is None else best[1]


def role_choice_curated(table: Dict[Tuple[int, int], int], triple: Sequence[int],
						curation: Dict[str, Any]) -> Dict[str, Any]:
	"""role_choice under the curated roles (tools/por_wallset_roles.py; see role_curation).
	solid: facet 0 of a set in curation["solid"]. door: facet 4 of a set in curation["door"].
	Fallbacks are named in "source" and counted by the caller: facet 3 of a set in
	curation["gate"], then facet 1 of any set, and for solid only, the best facet of any set.
	A binding whose source does not start with "curated" is a fallback."""
	def named(b: Optional[Dict[str, Any]], source: Optional[str]) -> Optional[Dict[str, Any]]:
		if b is None:
			return None
		return {"set": b["set"], "facet": b["facet"], "nibble": 5 * b["group"] + b["facet"] + 1,
				"score": b["score_milli"] / 1000.0, "score_milli": b["score_milli"],
				"fallback": not source.startswith("curated"), "source": source}
	solid, s_src = triple_best_facet(table, triple, SOLID_FACET, curation["solid"]), "curated-solid-facet0"
	if solid is None:
		solid, s_src = triple_best_facet(table, triple, SOLID_FACET), "fallback-any-set-facet0"
	if solid is None:
		solid, s_src = triple_best(table, triple), "fallback-any-facet"
	door, d_src = triple_best_facet(table, triple, DOOR_FACET, curation["door"]), "curated-door-facet4"
	if door is None:
		door, d_src = triple_best_facet(table, triple, DOOR_FALLBACK_FACETS[0], curation["gate"]), \
			"fallback-gate-facet3"
	if door is None:
		door, d_src = triple_best_facet(table, triple, DOOR_FALLBACK_FACETS[1]), \
			"fallback-arch-facet1-uncurated"
	return {"solid": named(solid, s_src), "door": named(door, d_src)}


def role_choice(table: Dict[Tuple[int, int], int], triple: Sequence[int],
				curation: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
	"""The solid and door bindings of one wall row over a triple. solid: facet 0, or (only when
	no facet 0 of the triple is usable) the best facet of the triple, flagged. door: facet 4,
	or facets 3, 1 in turn when no facet 4 is usable, flagged. Each binding carries its nibble
	5*group + facet + 1. A missing binding is None. With `curation` (round 2) the rule is
	role_choice_curated; without it, the round-1 rule below, unchanged."""
	if curation is not None:
		return role_choice_curated(table, triple, curation)
	solid = triple_best_facet(table, triple, SOLID_FACET)
	solid_fallback = False
	if solid is None:
		solid = triple_best(table, triple)
		solid_fallback = solid is not None
	door, door_fallback = None, False
	for n, f in enumerate((DOOR_FACET,) + DOOR_FALLBACK_FACETS):
		door = triple_best_facet(table, triple, f)
		if door is not None:
			door_fallback = n > 0
			break
	def named(b: Optional[Dict[str, Any]], fallback: bool) -> Optional[Dict[str, Any]]:
		if b is None:
			return None
		return {"set": b["set"], "facet": b["facet"], "nibble": 5 * b["group"] + b["facet"] + 1,
				"score": b["score_milli"] / 1000.0, "fallback": fallback}
	return {"solid": named(solid, solid_fallback), "door": named(door, door_fallback)}


def choose_art_sets(tables: List[Dict[Tuple[int, int], int]],
					allowed: Sequence[int] = DESIGN_ART_IDS) -> Dict[str, Any]:
	"""The triple (ascending) that maximises the summed best score over the wall rows, and
	the baseline (5, 8, 1). Exhaustive: C(len(allowed), 3) triples."""
	def total_for(triple: Sequence[int]) -> int:
		t = 0
		for tb in tables:
			b = triple_best(tb, triple)
			t += b["score_milli"] if b else 0
		return t

	best_triple, best_total = None, -1
	for triple in itertools.combinations(sorted(allowed), ART_SET_COUNT):
		total = total_for(triple)
		if total > best_total:          # strictly greater: the first (smallest) triple wins a tie
			best_triple, best_total = triple, total
	base_total = total_for(ART_SETS)
	return {"sets": list(best_triple), "total_milli": best_total,
			"baseline_sets": list(ART_SETS), "baseline_total_milli": base_total,
			"gain_milli": best_total - base_total,
			"triples_searched": math.comb(len(allowed), ART_SET_COUNT),
			"allowed": list(allowed), "rule": CHOICE_RULE}


# --------------------------------------------------------------------------
# Curated role choice (round 2, --role-facets). The roles come from tools/por_wallset_roles.py
# (visual evidence, 2026-11-27). A solid edge takes facet 0 of a curated solid set (theme in
# --solid-themes and facet 0 >= 90% opaque); a door edge takes facet 4 of a door=yes set. A triple
# is eligible only if it holds both, so the fallbacks never fire for an eligible triple.
ROLE_CHOICE_RULE = ("exhaustive over the 3-subsets of DESIGN_ART_IDS that hold a curated solid set "
					"(facet 0) and a curated door set (facet 4); per area, maximise the sum over the "
					"wall rows of the best solid score and the best door score among those sets; "
					"ties go to the smaller triple (sorted). Fallbacks are recorded, never silent.")


def role_curation(solid_themes: Optional[Sequence[str]] = None) -> Dict[str, Any]:
	"""The curated role sets for --role-facets. Refuses unknown theme names."""
	try:
		themes = pwr.check_themes(tuple(solid_themes) if solid_themes else pwr.SOLID_THEMES_DEFAULT)
	except ValueError as exc:
		raise Refusal(str(exc))
	return {"solid": list(pwr.solid_sets(themes)), "door": list(pwr.door_sets()),
			"gate": list(pwr.gate_sets()), "solid_themes": list(themes),
			"solid_min_opaque_pct": pwr.SOLID_MIN_OPAQUE_PCT}


def role_curation_doc(cur: Dict[str, Any]) -> Dict[str, Any]:
	"""The curation as written to the JSON report: the sets used and the per-set tags."""
	return {"table": "tools/por_wallset_roles.py", "evidence": pwr.EVIDENCE,
			"solid_themes": cur["solid_themes"], "solid_min_opaque_pct": cur["solid_min_opaque_pct"],
			"solid_sets": cur["solid"], "door_sets": cur["door"], "gate_sets": cur["gate"],
			"fallback_order": ["solid: any set facet 0", "door: gate sets facet 3",
							   "door: any set facet 1 (arch, uncurated)"],
			"roles": {str(s): {"theme": r["theme"], "door": r["door"], "gate": r["gate"],
							   "f0_opaque_pct": r["f0_opaque_pct"], "f4_opaque_pct": r["f4_opaque_pct"]}
					  for s, r in sorted(pwr.ROLES.items())}}


def triple_eligible(triple: Sequence[int], cur: Dict[str, Any]) -> bool:
	"""A triple can bind every curated edge only if it holds a solid set and a door set."""
	return bool(set(triple) & set(cur["solid"])) and bool(set(triple) & set(cur["door"]))


def _role_total(tables: List[Dict[Tuple[int, int], int]], triple: Sequence[int],
				cur: Dict[str, Any]) -> int:
	t = 0
	for tb in tables:
		rc = role_choice_curated(tb, triple, cur)
		for k in ("solid", "door"):
			if rc[k] is not None and not rc[k]["fallback"]:
				t += rc[k]["score_milli"]
	return t


def choose_role_sets(tables: List[Dict[Tuple[int, int], int]], cur: Dict[str, Any],
					 allowed: Sequence[int] = DESIGN_ART_IDS) -> Dict[str, Any]:
	"""The eligible triple (ascending) of `allowed` that maximises the curated role total over
	the wall rows (ROLE_CHOICE_RULE). Refuses when no triple is eligible."""
	best_triple, best_total, eligible = None, -1, 0
	for triple in itertools.combinations(sorted(allowed), ART_SET_COUNT):
		if not triple_eligible(triple, cur):
			continue
		eligible += 1
		total = _role_total(tables, triple, cur)
		if total > best_total:          # strictly greater: the smaller triple wins a tie
			best_triple, best_total = triple, total
	if best_triple is None:
		raise Refusal("no triple of %s holds both a curated solid set (%s) and a curated door set (%s)"
					  % (", ".join(str(v) for v in allowed), ", ".join(str(v) for v in cur["solid"]),
						 ", ".join(str(v) for v in cur["door"])))
	base = _role_total(tables, ART_SETS, cur) if triple_eligible(ART_SETS, cur) else None
	return {"sets": list(best_triple), "total_milli": best_total,
			"baseline_sets": list(ART_SETS), "baseline_total_milli": base,
			"gain_milli": None if base is None else best_total - base,
			"triples_searched": math.comb(len(allowed), ART_SET_COUNT),
			"eligible_triples": eligible, "allowed": list(allowed), "rule": ROLE_CHOICE_RULE}


# --------------------------------------------------------------------------
# Census-based set assignment (per area; hypothesis, labelled)
# --------------------------------------------------------------------------

def _set_block(text: Any) -> Tuple[Optional[int], Optional[str]]:
	"""The census's set text -> (block id, None) or (None, reason)."""
	if not isinstance(text, str):
		return None, "no census set mapping"
	if text.startswith("load-walldef-block-"):
		try:
			return int(text.rsplit("-", 1)[1]), None
		except ValueError:
			return None, "unreadable census set %r" % text
	return None, text          # "reset", "skipped", ...


def area_assignment(area: int, census: Optional[Dict[str, Any]],
					valid_blocks: Dict[int, int]) -> Dict[str, Any]:
	"""The set->WALLDEF-block assignment for one area, from the LOAD_PIECES census.
	Returns {source, sets:{1,2,3: block|None}, chosen, alternatives, refused}."""
	res: Dict[str, Any] = {"area": area, "source": "none", "chosen": None,
						   "sets": {"1": None, "2": None, "3": None},
						   "alternatives": [], "refused": []}
	if census is None:
		res["refused"].append("no LOAD_PIECES census supplied")
		return res
	arch = "ECL%d.DAX" % area
	occ = [o for o in census.get("load_pieces", []) if o.get("archive") == arch]
	if not occ:
		res["refused"].append("no LOAD_PIECES occurrence in %s (ECL%d <-> area %d is an assumption)"
							  % (arch, area, area))
		return res
	order = {"conservative": 0, "spec-menus": 1}
	occ.sort(key=lambda o: (order.get(o.get("framing"), 2), o.get("block_id", -1)))
	for o in occ:
		hyp = o.get("hypothesis", {})
		sets3 = hyp.get("sets_if_normal_three_set")
		desc = {"archive": arch, "block": o.get("block_id"), "framing": o.get("framing"),
				"sets": {}}
		if not isinstance(sets3, dict):
			desc["reason"] = "census gives no three-set mapping (operands %s)" % (
				[x.get("value") for x in o.get("operands", [])])
			res["refused"].append(desc)
			continue
		sets: Dict[str, Optional[int]] = {}
		reason = None
		for k in ("1", "2", "3"):
			blk, why = _set_block(sets3.get(k))
			if blk is None:
				sets[k] = None
				continue
			if blk not in valid_blocks:
				reason = "set %s names WALLDEF%d block %d, not present" % (k, area, blk)
				break
			sets[k] = blk
		if reason is None and not any(v is not None for v in sets.values()):
			reason = "no set names a block"
		desc["sets"] = sets
		if reason:
			desc["reason"] = reason
			res["refused"].append(desc)
			continue
		if res["chosen"] is None:
			res["chosen"] = desc
			res["source"] = "ecl-occurrence"
			res["sets"] = sets
		else:
			res["alternatives"].append(desc)
	if res["chosen"] is None:
		res["refused"].append("no occurrence in %s gives usable sets" % arch)
	return res


# --------------------------------------------------------------------------
# Manifests and sheets
# --------------------------------------------------------------------------

def manifest_doc(slot_nibbles: Dict[int, int],
				 art_sets: Optional[Sequence[int]] = None,
				 door_nibbles: Optional[Dict[int, int]] = None) -> Dict[str, Any]:
	doc: Dict[str, Any] = {"wall_bindings": {str(s): int(n) for s, n in sorted(slot_nibbles.items())}}
	if art_sets is not None:                      # only with --choose-art-sets
		doc["art_sets"] = [int(v) for v in art_sets]
	if door_nibbles is not None:                  # only with --role-facets
		doc["door_bindings"] = {str(s): int(n) for s, n in sorted(door_nibbles.items())}
	return doc


def check_manifest(path: Path) -> None:
	"""The emitted manifest must pass the consumer's own check."""
	import por_to_frua as pt
	try:
		pt.load_manifest(path)
	except pt.Refusal as exc:
		raise Refusal("manifest %s refused by por_to_frua: %s" % (path.name, exc))


class Canvas:
	def __init__(self, w: int, h: int, bg: Tuple[int, int, int] = (24, 24, 24)) -> None:
		self.w, self.h = w, h
		self.buf = bytearray(bytes(bg) * (w * h))

	def put(self, x0: int, y0: int, w: int, h: int, px: bytes, lut: List[bytes],
			scale: int = 1) -> None:
		for y in range(h):
			row = b"".join(lut[v] for v in px[y * w:(y + 1) * w])
			if scale != 1:
				row = b"".join(row[i:i + 3] * scale for i in range(0, len(row), 3))
			for dy in range(scale):
				yy = y0 + y * scale + dy
				if 0 <= yy < self.h:
					o = (yy * self.w + x0) * 3
					seg = row[:max(0, (self.w - x0) * 3)]
					self.buf[o:o + len(seg)] = seg

	def png(self) -> bytes:
		rows = [bytes(self.buf[y * self.w * 3:(y + 1) * self.w * 3]) for y in range(self.h)]
		return prv.encode_png(self.w, self.h, rows)


def frua_lut(s: Dict[str, Any]) -> List[bytes]:
	pal = s["palette"]
	lut = []
	for v in range(256):
		if v == FRUA_TRANSPARENT:
			lut.append(bytes(MAGENTA))
		elif pal["first"] <= v < pal["first"] + pal["count"]:
			lut.append(bytes(pal["rgb"][v - pal["first"]]))
		else:
			lut.append(bytes((v, v, v)))          # out of the band: index as grey
	return lut


POR_LUT = [bytes(p8.EGA_PALETTE[v]) if v < 16 else (bytes(MAGENTA) if v == POR_OUT
		   else bytes(BG_EMPTY)) for v in range(256)]


def write_frua_sheets(sets: Dict[int, Dict[str, Any]], cands: List[Dict[str, Any]],
					  out: Path) -> List[str]:
	written = []
	(out / "frua").mkdir(parents=True, exist_ok=True)
	for sid in SET_IDS:
		s = sets[sid]
		lut = frua_lut(s)
		rows = (N_PIECES + SHEET_COLS - 1) // SHEET_COLS
		W = SHEET_COLS * (SHEET_CELL + SHEET_GAP) + SHEET_GAP
		H = rows * (SHEET_CELL + SHEET_GAP) + SHEET_GAP
		cv = Canvas(W, H)
		for j in range(1, N_PIECES + 1):
			it = s["items"][j]
			if it is None or not it["w"] or not it["h"]:
				continue
			pos = j - 1
			x0 = SHEET_GAP + (pos % SHEET_COLS) * (SHEET_CELL + SHEET_GAP)
			y0 = SHEET_GAP + (pos // SHEET_COLS) * (SHEET_CELL + SHEET_GAP)
			sc = max(1, min(SHEET_SCALE_FRUA, (SHEET_CELL - 2) // max(it["w"], it["h"])))
			if j in FACET_ITEMS:
				for k in range(SHEET_CELL + 2):
					for xx in (x0 - 1, x0 + SHEET_CELL):
						if 0 <= xx < W and 0 <= y0 - 1 + k < H:
							o = ((y0 - 1 + k) * W + xx) * 3
							cv.buf[o:o + 3] = bytes((255, 255, 0))
					for yy in (y0 - 1, y0 + SHEET_CELL):
						if 0 <= yy < H and 0 <= x0 - 1 + k < W:
							o = (yy * W + x0 - 1 + k) * 3
							cv.buf[o:o + 3] = bytes((255, 255, 0))
			cv.put(x0, y0, it["w"], it["h"], it["px"], lut, sc)
		name = "frua/set-%02d.png" % sid
		(out / name).write_bytes(cv.png())
		written.append(name)
	# facet overview: rows = sets 1..16, columns = facets 0..4 (native scale 1)
	cell = 64
	W = N_FACETS * (cell + SHEET_GAP) + SHEET_GAP
	H = len(SET_IDS) * (cell + SHEET_GAP) + SHEET_GAP
	cv = Canvas(W, H)
	for r, sid in enumerate(SET_IDS):
		lut = frua_lut(sets[sid])
		for f in range(N_FACETS):
			it = sets[sid]["items"][FACET_ITEMS[f]]
			if it is None or not it["w"] or not it["h"]:
				continue
			cv.put(SHEET_GAP + f * (cell + SHEET_GAP), SHEET_GAP + r * (cell + SHEET_GAP),
				   it["w"], it["h"], it["px"], lut, 1)
	(out / "frua/facet-pieces.png").write_bytes(cv.png())
	written.append("frua/facet-pieces.png")
	return written


def write_por_sheets(area: int, types: List[Dict[str, Any]], out: Path) -> str:
	(out / "por").mkdir(parents=True, exist_ok=True)
	groups: List[Tuple[int, int, int]] = []
	seen = set()
	for e in types:
		g = (e["block"], e["record"], e["set_pos"])
		if g not in seen:
			seen.add(g)
			groups.append(g)
	W = WALLDEF_ROWS * (MOS_W + PORGAP) + PORGAP
	H = len(groups) * (MOS_H + PORGAP) + PORGAP
	cv = Canvas(W, H, bg=(12, 12, 12))
	index = {(e["block"], e["record"], e["set_pos"], e["row"]): e for e in types}
	for r, g in enumerate(groups):
		for t in range(WALLDEF_ROWS):
			e = index[(g[0], g[1], g[2], t)]
			cv.put(PORGAP + t * (MOS_W + PORGAP), PORGAP + r * (MOS_H + PORGAP),
				   MOS_W, MOS_H, e["px"], POR_LUT, PORSCALE)
	name = "por/area-%d.png" % area
	(out / name).write_bytes(cv.png())
	return name


# --------------------------------------------------------------------------
# The run
# --------------------------------------------------------------------------

def check_out(install: Path, out: Path) -> Path:
	"""New or empty, outside the install, and inside a folder named `data` (git-ignored):
	decoded FRUA art must stay under data/."""
	resolved = Path(out).resolve()
	inst = Path(install).resolve()
	if resolved == inst or resolved.is_relative_to(inst):
		raise Refusal("--out must not be inside the install folder")
	if DATA_DIR_NAME not in [p.name for p in resolved.parents]:
		raise Refusal("--out must lie inside a folder named %r (git-ignored)" % DATA_DIR_NAME)
	if out.exists():
		if not out.is_dir():
			raise Refusal("--out exists and is not a folder")
		if any(out.iterdir()):
			raise Refusal("--out is not empty; choose a new or empty folder")
	return resolved


def load_census(path: Optional[Path]) -> Optional[Dict[str, Any]]:
	if path is None:
		return None
	try:
		doc = json.loads(Path(path).read_bytes().decode("utf-8"))
	except (OSError, ValueError) as exc:
		raise Refusal("--loadpieces unreadable: %s" % exc)
	if not isinstance(doc, dict) or "load_pieces" not in doc:
		raise Refusal("--loadpieces is not a por_loadpieces.json document")
	return doc


def run(install: Path, frua: Path, out: Path, census_path: Optional[Path],
		choose_sets: bool = False, role_facets: bool = False,
		solid_themes: Optional[Sequence[str]] = None) -> Dict[str, Any]:
	if not install.is_dir():
		raise Refusal("--install is not a folder")
	if not frua.is_dir():
		raise Refusal("--frua is not a folder")
	if solid_themes and not role_facets:
		raise Refusal("--solid-themes needs --role-facets")
	role_cur = role_curation(solid_themes) if role_facets else None
	out_abs = check_out(install, out)
	census = load_census(census_path)
	sets = load_frua(frua)
	cands = frua_candidates(sets)
	unusable = [(c["set"], c["facet"]) for c in cands if not c["usable"]]

	out_abs.mkdir(parents=True, exist_ok=True)
	frua_files = write_frua_sheets(sets, cands, out_abs)

	per_area: Dict[str, Any] = {}
	all_types: List[Dict[str, Any]] = []
	por_files: List[str] = []
	manifest_files: List[str] = []
	(out_abs / "manifests").mkdir(parents=True, exist_ok=True)
	for area in range(1, 9):
		try:
			blocks = walldef_blocks(install, area)
		except Refusal as exc:
			per_area[str(area)] = {"area": area, "refused": [str(exc)]}
			continue
		valid = {b["block"]: b["records"] for b in blocks if b["flag"] is None and b["records"] > 0}
		types = por_types(install, area, blocks)
		all_types.extend(types)
		if types:
			por_files.append(write_por_sheets(area, types, out_abs))
		assign = area_assignment(area, census, valid)
		slot_rows: List[Dict[str, Any]] = []
		slot_nibbles: Dict[int, int] = {}
		wall_tables: List[Tuple[int, Dict[Tuple[int, int], int]]] = []   # (slot, score table)
		for k in (1, 2, 3):
			blk = assign["sets"][str(k)]
			if blk is None:
				continue
			for t in range(WALLDEF_ROWS):
				slot = WALLDEF_ROWS * (k - 1) + t + 1
				match = [e for e in types if e["block"] == blk and e["record"] == 0
						 and e["set_pos"] == k and e["row"] == t]
				if not match:
					slot_rows.append({"slot": slot, "set_pos": k, "block": blk, "row": t,
									  "proposal": None, "note": "no WALLDEF row"})
					continue
				e = match[0]
				prop = proposal(e, cands)
				slot_rows.append({"slot": slot, "set_pos": k, "block": blk, "row": t,
								  "bank_status": e["bank_status"], "stats": e["stats"],
								  "proposal": prop})
				best = prop["best_expressible"]
				if best is not None:
					slot_nibbles[slot] = best["nibble"]
				if choose_sets or role_facets:
					wall_tables.append((slot, score_table(e, cands)))
		entry = {"area": area, "walldef_blocks": len(blocks),
				 "rowed_blocks": sum(1 for b in blocks if b["flag"] is None),
				 "types": len(types), "assignment": assign, "slots": slot_rows,
				 "manifest": None}
		art_triple = None
		if role_facets and choose_sets and wall_tables:
			# Round 2: the triple is chosen under the curated roles (eligible triples only).
			choice = choose_role_sets([tb for _, tb in wall_tables], role_cur)
			art_triple = tuple(choice["sets"])
			entry["art_choice"] = choice
		if choose_sets and wall_tables and not role_facets:
			choice = choose_art_sets([tb for _, tb in wall_tables])
			art_triple = tuple(choice["sets"])
			slot_nibbles = {}
			by_slot = {r["slot"]: r for r in slot_rows}
			for slot, tb in wall_tables:
				b = triple_best(tb, art_triple)
				base = triple_best(tb, ART_SETS)
				row = by_slot[slot]
				row["art_choice"] = None if b is None else {
					"set": b["set"], "facet": b["facet"], "nibble": 5 * b["group"] + b["facet"] + 1,
					"score": b["score_milli"] / 1000.0}
				row["art_baseline"] = None if base is None else {
					"set": base["set"], "facet": base["facet"], "score": base["score_milli"] / 1000.0}
				if b is not None:
					slot_nibbles[slot] = 5 * b["group"] + b["facet"] + 1
			entry["art_choice"] = choice
		door_nibbles = None
		if role_facets and wall_tables:
			# Role-based binding (--role-facets): the solid (facet 0) binding replaces the
			# per-slot nibble above, and the door (facet 4) binding is added per slot.
			triple = art_triple if art_triple is not None else ART_SETS
			if not triple_eligible(triple, role_cur):
				raise Refusal("area %d: the fixed set triple %s holds no curated solid set (%s) "
							  "or no curated door set (%s); use --choose-art-sets"
							  % (area, "/".join(str(v) for v in triple),
								 ", ".join(str(v) for v in role_cur["solid"]),
								 ", ".join(str(v) for v in role_cur["door"])))
			by_slot = {r["slot"]: r for r in slot_rows}
			slot_nibbles, door_nibbles = {}, {}
			fallbacks: List[str] = []
			for slot, tb in wall_tables:
				rc = role_choice(tb, triple, role_cur)
				by_slot[slot]["role_choice"] = rc
				if rc["solid"] is not None:
					slot_nibbles[slot] = rc["solid"]["nibble"]
					if rc["solid"]["fallback"]:
						fallbacks.append("slot %d solid: %s" % (slot, rc["solid"]["source"]))
				if rc["door"] is not None:
					door_nibbles[slot] = rc["door"]["nibble"]
					if rc["door"]["fallback"]:
						fallbacks.append("slot %d door: %s" % (slot, rc["door"]["source"]))
			entry["role_triple"] = list(triple)
			entry["role_fallbacks"] = fallbacks
		if slot_nibbles:
			mpath = out_abs / "manifests" / ("area-%d.json" % area)
			doc = manifest_doc(slot_nibbles, art_triple, door_nibbles)
			mpath.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
			check_manifest(mpath)
			entry["manifest"] = "manifests/area-%d.json" % area
			entry["wall_bindings"] = doc["wall_bindings"]
			if door_nibbles is not None:
				entry["door_bindings"] = doc["door_bindings"]
			if art_triple is not None:
				entry["art_sets"] = doc["art_sets"]
			manifest_files.append(entry["manifest"])
		per_area[str(area)] = entry

	type_rows = []
	for e in all_types:
		prop = proposal(e, cands)
		type_rows.append({"key": e["key"], "area": e["area"], "block": e["block"],
						  "record": e["record"], "records_in_block": e["records_in_block"],
						  "set_pos": e["set_pos"], "row": e["row"],
						  "bank_status": e["bank_status"], "stats": e["stats"],
						  "proposal": prop})

	doc = {
		"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL,
		"status": STATUS, "label": LABEL, "playable": False, "binds_wall_slot": False,
		"loadpieces_status": LOAD_LABEL if census else "not-supplied",
		"similarity": {"measure": "structure-only (see module docstring)",
					   "colour_used": False},
		"binding_space": {"expressible_sets": list(EXPRESSIBLE_SETS),
						  "art_block": [int(v) for v in dsn.ART_BLOCK[:3]],
						  "nibbles": list(NIBBLE_OK),
						  "nibble_rule": "5*group + facet + 1; group = index of set in art_block"},
		"frua": {"sets": {str(s): {"entry": sets[s]["entry"],
								   "items": sets[s]["item_count"],
								   "palette_first": sets[s]["palette"]["first"],
								   "palette_count": sets[s]["palette"]["count"]}
						  for s in SET_IDS},
				 "facet_items": list(FACET_ITEMS),
				 "unusable_candidates": [{"set": s, "facet": f} for s, f in unusable],
				 "sheets": frua_files},
		"areas": per_area,
		"types": type_rows,
		"manifests": manifest_files,
		"por_sheets": por_files,
	}
	if role_facets:                       # only with --role-facets
		doc["role_facets"] = {
			"label": LABEL, "hypothesis": True,
			"rule": ("solid (door flag 0) -> facet %d (plain wall); door flag >= 1 -> facet %d "
					 "(door), fallback facets %s only when no facet %d of the triple is usable; "
					 "group per slot = best score over the triple's sets for that facet"
					 % (SOLID_FACET, DOOR_FACET, ", ".join(str(f) for f in DOOR_FALLBACK_FACETS),
						DOOR_FACET)),
			"manifest_keys": ["wall_bindings (solid)", "door_bindings (door flag >= 1)"],
		}
	if role_cur is not None:              # only with --role-facets (round 2 curation)
		doc["role_facets"]["curation"] = role_curation_doc(role_cur)
		doc["role_facets"]["fallbacks_total"] = sum(
			len(e.get("role_fallbacks", [])) for e in per_area.values())
	if choose_sets:                       # only with --choose-art-sets
		doc["art_set_search"] = {"mode": "choose-per-area", "label": LABEL, "hypothesis": True,
								 "allowed": list(DESIGN_ART_IDS), "rule": CHOICE_RULE,
								 "baseline_sets": list(ART_SETS),
								 "evidence": "ids used by the shipped HEIRS/TUTORIAL designs (section 2b)"}
	(out_abs / "por-wallset-match.json").write_text(
		json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
	(out_abs / "por-wallset-match.md").write_text(render_md(doc, census is not None),
												  encoding="utf-8")
	return doc


def _fmt_prop(p: Optional[Dict[str, Any]]) -> str:
	if not p or not p.get("best"):
		return "none"
	b = p["best"]
	s = "set %d facet %d (score %.3f, nibble %s)" % (
		b["set"], b["facet"], b["score"], b["nibble"] if b["nibble"] is not None else "not-expressible")
	sec = p.get("second")
	if sec:
		s += "; second set %d facet %d (%.3f)" % (sec["set"], sec["facet"], sec["score"])
	be = p.get("best_expressible")
	if be:
		s += "; best expressible set %d facet %d -> nibble %d (%.3f)" % (
			be["set"], be["facet"], be["nibble"], be["score"])
	return s


def _choice_lines(doc: Dict[str, Any]) -> List[str]:
	"""The per-area art set choice (--choose-art-sets only). Automatic suggestion, not verified."""
	s = doc["art_set_search"]
	L: List[str] = ["## Per-area art set choice (--choose-art-sets)", ""]
	L.append("Label: %s. Hypothesis: the same HDR[4..6] applies to every block of the GEO, and the"
			 " slot-to-row link is as in section 3. Search: %s (%d triples over allowed ids %s)."
			 % (LABEL, s["rule"], math.comb(len(s["allowed"]), ART_SET_COUNT),
				", ".join(str(v) for v in s["allowed"])))
	L.append("")
	L.append("| area | chosen sets (HDR[4..6]) | baseline 5/8/1 | total (chosen / baseline) | gain | wall rows bound | manifest |")
	L.append("|---|---|---|---|---|---|---|")
	for a in range(1, 9):
		e = doc["areas"].get(str(a), {})
		ch = e.get("art_choice")
		if ch is None:
			no_block = e.get("assignment", {}).get("chosen") is None
			L.append("| %d | - | - | - | - | - | %s |" % (a, "no census assignment, so no wall rows"
														   if no_block else "no wall rows"))
			continue
		bound = sum(1 for r in e.get("slots", []) if r.get("art_choice") or r.get("role_choice"))
		# Round 2 (curated): the baseline 5/8/1 may be ineligible, so its total is None.
		base = ch["baseline_total_milli"]
		base_txt = "n/a (not eligible)" if base is None else "%.3f" % (base / 1000.0)
		gain_txt = "n/a" if ch["gain_milli"] is None else "%+.3f" % (ch["gain_milli"] / 1000.0)
		L.append("| %d | %s | %s | %.3f / %s | %s | %d | %s |" % (
			a, "/".join(str(v) for v in ch["sets"]), "/".join(str(v) for v in ch["baseline_sets"]),
			ch["total_milli"] / 1000.0, base_txt, gain_txt,
			bound, e.get("manifest") or "-"))
	L.append("")
	L.append("Scores are the structure-only similarity (section 3); a gain is a change in that score,"
			 " not a visual improvement. Not visually verified.")
	L.append("")
	return L


def render_md(doc: Dict[str, Any], census_given: bool) -> str:
	L: List[str] = []
	L.append("# Pool of Radiance wall types -> FRUA wall-set suggestions")
	L.append("")
	L.append("Status: %s. playable: false. binds_wall_slot: false." % STATUS)
	L.append("")
	L.append("Every proposal below is labelled **%s**. Nothing here is a decision; each manifest is a"
			 " candidate for `tools/por_to_frua.py --manifest`." % LABEL)
	L.append("")
	L.append("## FRUA sets (decoded)")
	L.append("")
	L.append("| set | DOS file entry | items | palette band (first, count) | facet items usable |")
	L.append("|---|---|---|---|---|")
	unusable = {(u["set"], u["facet"]) for u in doc["frua"]["unusable_candidates"]}
	for sid in SET_IDS:
		s = doc["frua"]["sets"][str(sid)]
		facets = ", ".join(str(f) for f in range(N_FACETS) if (sid, f) not in unusable)
		L.append("| %d | %d | %d | %d, %d | %s |" % (sid, s["entry"], s["items"],
													 s["palette_first"], s["palette_count"], facets))
	L.append("")
	L.append("Sheets: `frua/set-NN.png` (items 1..47, facet items outlined in yellow) and"
			 " `frua/facet-pieces.png` (rows = sets, columns = facets 0..4).")
	L.append("Colour: index in the set's own palette band is drawn in that palette; other"
			 " indices are grey by index value; index 255 is magenta (transparent). The shared"
			 " level CLUT is unresolved, so colour is a view aid, not evidence.")
	L.append("")
	L.append("## Binding space")
	L.append("")
	if doc.get("art_set_search"):
		L.append("A manifest names nibbles 1..15. Nibble n selects group (n-1)//5 and facet (n-1)%5. The"
				 " group selects the set in the manifest's `art_sets` (HDR[4..6]), which is chosen per area"
				 " from the ids the shipped designs use (see the choice section). Sets outside a manifest's"
				 " triple are scored for information only.")
	else:
		L.append("A manifest can name nibbles 1..15 only. Nibble n selects group (n-1)//5 and facet"
				 " (n-1)%5. ART_BLOCK fixes the group to root sets 5 (group 0), 8 (group 1) and 1 (group 2)."
				 " So the expressible FRUA candidates are sets 5, 8, 1 with facets 0..4. Sets 2..4, 6, 7 and"
				 " 9..16 are scored for information only.")
	L.append("")
	L.append("## PoR sheets")
	L.append("")
	L.append("`por/area-A.png`: one group of five tiles per (block, record, set position), columns"
			 " = rows t 0..4. Each tile is a 12 x 13 display grid of the 156 slot tiles of that row"
			 " (layout for display only). Dark = nothing drawn (id 0); magenta = id outside the bank.")
	L.append("")
	L.append("## Set assignment per area (hypothesis, labelled)")
	L.append("")
	if not census_given:
		L.append("No `--loadpieces` census was supplied, so no area has an assignment and no manifest was written.")
		L.append("")
	L.append("The ECL-to-area match (ECLn.DAX <-> area n) is an assumption, and the census labels"
			 " its LOAD_PIECES reading unverified (docs/por-wall-art-delivery.md 2.4).")
	L.append("")
	L.append("| area | source | chosen (ECL archive, block, framing) | sets 1/2/3 (WALLDEF block) | manifest | refused / alternatives |")
	L.append("|---|---|---|---|---|---|")
	for a in range(1, 9):
		e = doc["areas"].get(str(a), {})
		if "assignment" not in e:
			L.append("| %d | none | - | - | - | %s |" % (a, "; ".join(e.get("refused", []))))
			continue
		asg = e["assignment"]
		ch = asg["chosen"]
		chosen = ("ECL%d.DAX block %s, %s" % (a, ch["block"], ch["framing"])) if ch else "-"
		sets = "/".join("-" if asg["sets"][k] is None else str(asg["sets"][k]) for k in ("1", "2", "3"))
		alt = []
		for r in asg["refused"]:
			alt.append("refused: " + (r if isinstance(r, str) else "%s block %s %s: %s" % (
				r.get("archive"), r.get("block"), r.get("framing"), r.get("reason"))))
		for r in asg["alternatives"]:
			alt.append("alt: block %s %s sets %s" % (r["block"], r["framing"],
													 "/".join(str(r["sets"].get(k)) for k in ("1", "2", "3"))))
		L.append("| %d | %s | %s | %s | %s | %s |" % (
			a, asg["source"], chosen, sets, e.get("manifest") or "-", "; ".join(alt) or "-"))
	L.append("")
	L.append("## Per-slot proposals (assigned slots only)")
	L.append("")
	for a in range(1, 9):
		e = doc["areas"].get(str(a), {})
		rows = e.get("slots")
		if not rows:
			continue
		L.append("### Area %d" % a)
		L.append("")
		for r in rows:
			if r["proposal"] is None:
				L.append("- slot %d (set position %d, block %d, row %d): %s" % (
					r["slot"], r["set_pos"], r["block"], r["row"], r.get("note", "no proposal")))
				continue
			L.append("- slot %d (set position %d, block %d, row %d; bank %s): %s"
					 % (r["slot"], r["set_pos"], r["block"], r["row"],
						r.get("bank_status"), _fmt_prop(r["proposal"])))
		L.append("")
	L.append("## Manifests")
	L.append("")
	if doc["manifests"]:
		for m in doc["manifests"]:
			L.append("- `%s`" % m)
	else:
		L.append("- none")
	L.append("")
	L.append("Use one (example, area 1; the GEO block id is the caller's choice):")
	L.append("")
	L.append("    python tools/por_to_frua.py --install \"G:/Games/Pool of Radiance/POOLRAD\" --area 1 --block <GEO block> --out data/work/por-to-frua/area1-wallset --manifest data/work/por-wallset-match/manifests/area-1.json")
	L.append("")
	if doc.get("art_set_search"):
		L += _choice_lines(doc)
	L.append("## Limits")
	L.append("")
	L.append("- The similarity measure is structure only and not validated. Scores rank texture"
			 " structure, not appearance.")
	L.append("- The set-to-block assignment is a census hypothesis (unverified for PoR); the ECL-to-area"
			 " match is an assumption; the slot-to-row arithmetic follows draw_3d_8x8_titles, which is a"
			 " transcription, not a runtime check.")
	L.append("- The PoR display grid (12 x 13) is an arbitrary layout; the true screen layout of a row is"
			 " not established.")
	L.append("- Nothing was loaded in OpenUA or DOSBox. tier: structural only.")
	L.append("")
	return "\n".join(L)


def main(argv: Optional[List[str]] = None) -> int:
	ap = argparse.ArgumentParser(
		description="Pool of Radiance wall types -> FRUA (set, facet) suggestions "
					"(automatic suggestion, not visually verified; playable: false).")
	ap.add_argument("--install", type=Path, default=None,
					help="the Pool of Radiance folder or its POOLRAD subfolder (read only); "
						 "default env %s" % ENV_INSTALL)
	ap.add_argument("--frua", type=Path, default=None,
					help="folder holding 8X8DB.TLB and 8X8DC.TLB (read only); default env %s" % ENV_FRUA)
	ap.add_argument("--loadpieces", type=Path, default=None,
					help="por_loadpieces.json from tools/por_loadpieces_census.py (needed for manifests)")
	ap.add_argument("--out", type=Path, default=Path(DEFAULT_OUT),
					help="new or empty output folder (default %s)" % DEFAULT_OUT)
	ap.add_argument("--role-facets", action="store_true",
					help="role-based binding: solid walls (door flag 0) take facet 0 and door "
						 "edges (flag >= 1) take facet 4 of the best-scoring group; the manifest "
						 "gets door_bindings. Default off: outputs unchanged.")
	ap.add_argument("--choose-art-sets", action="store_true",
					help="choose each area's three FRUA wall sets (manifest key art_sets) from the "
						 "ids the shipped designs use, instead of the fixed 5, 8, 1")
	ap.add_argument("--solid-themes", default=None,
					help="with --role-facets: comma-separated facet-0 themes that a solid wall may use "
						 "(default grey-brick,red-brick,stone; also needs facet 0 >= 90%% opaque)")
	args = ap.parse_args(argv)
	solid_themes = args.solid_themes.split(",") if args.solid_themes is not None else None
	install = args.install or (Path(os.environ[ENV_INSTALL]) if os.environ.get(ENV_INSTALL) else None)
	frua = args.frua or (Path(os.environ[ENV_FRUA]) if os.environ.get(ENV_FRUA) else None)
	try:
		if install is None:
			raise Refusal("no install: pass --install or set %s" % ENV_INSTALL)
		if frua is None:
			raise Refusal("no FRUA folder: pass --frua or set %s" % ENV_FRUA)
		doc = run(install, frua, args.out, args.loadpieces, choose_sets=args.choose_art_sets,
				  role_facets=args.role_facets, solid_themes=solid_themes)
	except Refusal as exc:
		print("por_wallset_match: refused: %s" % exc, file=sys.stderr)
		return FAIL_REFUSAL
	print("por_wallset_match: wrote %s (status %s; playable false)" % (args.out, doc["status"]))
	print("manifests: %s" % (", ".join(doc["manifests"]) or "none"))
	return 0


if __name__ == "__main__":
	sys.exit(main())
