#!/usr/bin/env python3
"""gfx_q8_route_replay.py -- replay a stored DOS key route on a design's wall bytes, statically (G-ART T-Q8).

Why this exists: tools/por_slice_route.py refuses the stored orc route R_A3_orc_fight_only
(data/work/gfx-T15b/keys/routes.json) at key 2 on the area-2 walls build (D5e, MEAS). Diagnosis (MEAS, scratch
replay, see docs/gfx-q8-route-replay.md section 2):

  * the walk's third key is `up` facing S from cell (col 4, row 14). That cell's S edge byte is 0x0F.
  * por_slice_route.wall_class() reads the HIGH nibble as the wall id and only accepts the whole byte 0 as "open";
    id 0 with a non-zero attribute (low nibble 15) is therefore class "unknown", so the edge is refused.
  * DOS walked that edge (the route ends at 13,1 and fires event 17, OBSERVED, D5e V1-06), so id 0 is open
    whatever its attribute. por_map.map_edge never writes id 0 with an attribute, so the converter never met it.
  * The turn rule is not the cause: `left` = facing-2 is the one that replays the whole route (the f+2 reading
    refuses at key 2 too).
  * The byte order is N,E,S,W (docs/geo-format.md, `edge/2`): the T15.8 "W,S,E,N" reading refuses at key 0.

This tool therefore has its own wall rule and does not import por_slice_route's wall model (that file is not
edited this round). Rule used here:

  readout (x, y) = (GEO row, GEO col).  Facing 0=N 2=E 4=S 6=W.  left = facing-2, right = facing+2.
  up = one step forward, allowed when the source cell's edge byte at index facing//2 (N0 E1 S2 W3) has wall id 0
  (open, any attribute) or id 1 (secret door: passed, and DOS swallows the NEXT key, OBSERVED T15e B02 per
  tools/gfx_p11_dos_route.py). Any other id (14 solid, 15 blocked, unknown) refuses the key.
  Dismiss keys (`enter`) do not move. Hooks: a cell's special byte N means event index N-1 (docs/geo-format.md).

Usage:
  python tools/gfx_q8_route_replay.py --design <folder with GEO010.DAT> --geo GEO010.DAT \
      --routes data/work/gfx-T15b/keys/routes.json --route R_A3_orc_fight_only
  python tools/gfx_q8_route_replay.py --design <folder> --geo GEO010.DAT --keys "up left up" [--start 15,4,6]
  Options: --order nesw|wsen (default nesw; wsen is the refuted T15.8 reading, for the record), --turn -2|2
  (left = facing+turn; default -2).
Exit codes: 0 replay done and, for a stored route, matches its recorded end and fires; 1 done but differs from the
recorded route (or a key refused); 2 refused (bad arguments or unreadable input).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import geo  # noqa: E402

DIR_STEP = {0: (0, -1), 2: (1, 0), 4: (0, 1), 6: (-1, 0)}   # (x = row, y = col); N=y-1, E=x+1, S=y+1, W=x-1
NAME = {0: "N", 2: "E", 4: "S", 6: "W"}
FACINGS = (0, 2, 4, 6)
OPEN_ID = 0
SECRET_ID = 1
ORDERS = {
	# edge byte index for each facing: geo-format N,E,S,W (`edge/2`)
	"nesw": {0: 0, 2: 1, 4: 2, 6: 3},
	# T15.8 hypothesis (POR6B1 shared-edge agreement); refuted on the walls build, kept for the record
	"wsen": {6: 0, 4: 1, 2: 2, 0: 3},
}
ROUTE_SCHEMA_KEYS = ("keys", "fires", "end_PoR_xy")
DEFAULT_ENTRY = 0


class Refusal(Exception):
	pass


def wall_id(byte: int) -> int:
	"""FRUA wall id = high nibble (geo-format.md; jt212). The low nibble is the wall attribute and is ignored here."""
	return (byte >> 4) & 15


def edge_byte(g: geo.Geo, x: int, y: int, f: int, order: str) -> int:
	return g.cell(y, x)[ORDERS[order][f]]    # cell(col, row) = cell(y, x)


def passable_id(wid: int) -> Optional[str]:
	"""'open', 'secret' or None (refused)."""
	if wid == OPEN_ID:
		return "open"
	if wid == SECRET_ID:
		return "secret"
	return None


def event_at(g: geo.Geo, x: int, y: int) -> Optional[int]:
	"""The event index of the cell's hook (special byte = index + 1), or None."""
	s = g.cell_special(y, x)
	return s - 1 if s else None


def replay(g: geo.Geo, start: Tuple[int, int, int], keys: Sequence[str], order: str = "nesw",
		   turn: int = -2) -> dict:
	"""Replay key tokens on the design. Returns status, end state, a per-key trace and the hooked cells entered.
	A refused `up` stops the replay (status 'refused', with the key index); the keys before it are kept."""
	if order not in ORDERS:
		raise Refusal("order must be one of %s" % sorted(ORDERS))
	if turn not in (-2, 2):
		raise Refusal("turn must be -2 or 2")
	x, y, f = start
	trace: List[dict] = []
	fires: List[dict] = []
	swallow_next = False
	status = "end"
	refused_at = None
	for i, k in enumerate(keys):
		rec = {"n": i, "key": k, "from": [x, y, f]}
		if swallow_next:
			rec["swallowed"] = True          # DOS: the key after a secret door is lost (OBSERVED T15e B02)
			swallow_next = False
			trace.append(rec)
			continue
		if k == "left":
			f = (f + turn) % 8
		elif k == "right":
			f = (f - turn) % 8
		elif k == "enter":
			pass                              # dismiss: no move
		elif k == "up":
			b = edge_byte(g, x, y, f, order)
			cls = passable_id(wall_id(b))
			rec["wall_byte"] = b
			if cls is None:
				status = "refused"
				refused_at = i
				rec["refused"] = "wall id %d (byte %#04x) facing %s" % (wall_id(b), b, NAME[f])
				trace.append(rec)
				break
			dx, dy = DIR_STEP[f]
			nx, ny = x + dx, y + dy
			if not (0 <= nx < g.width and 0 <= ny < g.height):
				status = "refused"
				refused_at = i
				rec["refused"] = "off the grid"
				trace.append(rec)
				break
			x, y = nx, ny
			rec["edge"] = cls
			ev = event_at(g, x, y)
			if ev is not None:
				fires.append({"cell_PoR_xy": [x, y], "event": ev, "type": g.event(ev)[0], "key": i})
			if cls == "secret":
				swallow_next = True
		else:
			status = "refused"
			refused_at = i
			rec["refused"] = "unknown key %r" % k
			trace.append(rec)
			break
		rec["to"] = [x, y, f]
		trace.append(rec)
	return {"status": status, "refused_at": refused_at, "end": [x, y, f], "end_PoR_xy": [x, y],
			"fires": fires, "trace": trace, "order": order, "turn": turn, "start": list(start)}


def opposite_check(g: geo.Geo, trace: List[dict], order: str) -> List[dict]:
	"""Diagnostic only: for each moved edge, the byte on the far side. Not used to refuse."""
	out = []
	for rec in trace:
		if rec.get("key") != "up" or "to" not in rec or rec.get("refused"):
			continue
		x, y, f = rec["from"]
		nx, ny, _ = rec["to"]
		far = (f + 4) % 8
		b = edge_byte(g, nx, ny, far, order)
		out.append({"n": rec["n"], "far_id": wall_id(b), "far_byte": b, "agrees": passable_id(wall_id(b)) is not None})
	return out


def parse_xyf(text: str) -> Tuple[int, int, int]:
	try:
		x, y, f = (int(v) for v in text.split(","))
	except ValueError:
		raise Refusal("expected x,y,f: %r" % text)
	if not (0 <= x <= 15 and 0 <= y <= 15 and f in FACINGS):
		raise Refusal("%r: x, y in 0..15, facing in 0,2,4,6" % text)
	return x, y, f


def load_route(path: Path, name: str) -> dict:
	if not path.is_file():
		raise Refusal("routes file not found: %s" % path)
	try:
		doc = json.loads(path.read_text(encoding="utf-8"))
	except (UnicodeDecodeError, json.JSONDecodeError) as exc:
		raise Refusal("routes file is not JSON: %s" % exc)
	if name not in doc:
		raise Refusal("route %r not in %s (have: %s)" % (name, path.name, ", ".join(sorted(doc))))
	route = doc[name]
	for k in ROUTE_SCHEMA_KEYS:
		if k not in route:
			raise Refusal("route %r lacks %r" % (name, k))
	return route


def compare_with_record(result: dict, route: dict) -> dict:
	"""Compare with the DOS-recorded route: end cell and the hooked cells entered (cell, event, type)."""
	rec_fires = [(tuple(f["cell_PoR_xy"]), f["event"], f["type"]) for f in route["fires"]]
	got_fires = [(tuple(f["cell_PoR_xy"]), f["event"], f["type"]) for f in result["fires"]]
	return {"end_ok": result["end_PoR_xy"] == route["end_PoR_xy"],
			"fires_ok": got_fires == rec_fires,
			"recorded_fires": [[list(c), e, t] for c, e, t in rec_fires],
			"replayed_fires": [[list(c), e, t] for c, e, t in got_fires]}


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	ap.add_argument("--design", type=Path, required=True, help="folder holding the GEO file")
	ap.add_argument("--geo", required=True, help="GEO file name, e.g. GEO010.DAT")
	ap.add_argument("--routes", type=Path, help="routes.json with stored routes (needed with --route)")
	ap.add_argument("--route", help="name of a stored route to replay")
	ap.add_argument("--keys", help="explicit key tokens, space separated (instead of --route)")
	ap.add_argument("--start", help="x,y,f readout start; default: entry point 0 of the GEO (row, col, facing)")
	ap.add_argument("--order", default="nesw", choices=sorted(ORDERS))
	ap.add_argument("--turn", type=int, default=-2, choices=(-2, 2))
	args = ap.parse_args(argv)
	try:
		gp = args.design / args.geo
		if not gp.is_file():
			raise Refusal("no %s in %s" % (args.geo, args.design))
		g = geo.Geo.parse(gp.read_bytes())
		if args.start:
			start = parse_xyf(args.start)
		else:
			row, col, f = g.entry_point(DEFAULT_ENTRY)
			start = (row, col, f)           # readout frame: x = row, y = col
		if bool(args.route) == bool(args.keys):
			raise Refusal("give exactly one of --route or --keys")
		route = None
		if args.route:
			if not args.routes:
				raise Refusal("--route needs --routes")
			route = load_route(args.routes, args.route)
			keys = route["keys"]
		else:
			keys = args.keys.split()
		res = replay(g, start, keys, order=args.order, turn=args.turn)
	except (Refusal, geo.GeoError) as exc:
		print("gfx_q8_route_replay: refused: %s" % exc, file=sys.stderr)
		return 2
	for rec in res["trace"]:
		tail = rec.get("refused") or ("swallowed" if rec.get("swallowed") else "")
		print("%3d %-5s from %s to %s %s" % (rec["n"], rec["key"], rec["from"], rec.get("to", "-"), tail))
	print("status %s  end readout(x=row,y=col) %s facing %s  order %s  turn %+d" % (
		res["status"], res["end_PoR_xy"], NAME[res["end"][2]], res["order"], res["turn"]))
	for f in res["fires"]:
		print("fires event %d type %d at %s (key %d)" % (f["event"], f["type"], f["cell_PoR_xy"], f["key"]))
	far = opposite_check(g, res["trace"], args.order)
	print("far-side edges checked %d, disagreeing %d (diagnostic only; not used to refuse)" % (
		len(far), sum(1 for o in far if not o["agrees"])))
	ok = res["status"] == "end"
	if route is not None:
		cmp_ = compare_with_record(res, route)
		print("recorded end %s match %s; recorded fires match %s" % (route["end_PoR_xy"], cmp_["end_ok"], cmp_["fires_ok"]))
		ok = ok and cmp_["end_ok"] and cmp_["fires_ok"]
	return 0 if ok else 1


if __name__ == "__main__":
	sys.exit(main())
