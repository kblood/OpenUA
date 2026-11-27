#!/usr/bin/env python3
"""gfx_p11_dos_route.py -- key routes for a DOS walk on a design, in the DOS frame (P11 / D3b).

Why this exists: tools/por_slice_route.py plans on the PoR-side coordinate frame. On the P11 area-5 design its
route from the start 8,8 S ended at 3,4 N in DOS (OBSERVED, T15e session A): the planner's W/E axis is not the
game's readout axis. This planner works in the DOS readout frame, checked by probe moves in DOS:

  readout (x, y) = (GEO row, GEO col).  Facing 0=N 2=E 4=S 6=W.  left = facing-2, right = facing+2.
  up = one step forward:  N (0,-1)  E (+1,0)  S (0,+1)  W (-1,0), allowed when the wall byte on the facing
  edge (cell byte index facing//2: N0 E1 S2 W3) is passable (por_slice_route.wall_passable: high nibble 0 =
  open). Probes: from 3,4 N the N byte e3 blocked a forward move (OBSERVED); left+up from 3,4 N gave 2,4 W
  (OBSERVED). Secret doors are treated as passable by wall_passable and DO stop a key in DOS ("A SECRET DOOR!"
  swallowed the next key, OBSERVED T15e B02): a route through one needs a re-plan from the readout.

Usage:
  python tools/gfx_p11_dos_route.py --design <folder with GAME001.DAT and GEO<NNN>.DAT> --geo GEO005.DAT \
      --start 8,8,4 --to 0,5,6 [--to 4,10,4 ...]
  Each --to is x,y,f. The legs chain: each starts where the previous ended (plan again from the readout if a
  leg fails in DOS). Output: one line per leg, keys separated by spaces, for tools/por_frua_dos.py keys.
Exit codes: 0 routes printed; 2 refused (no route, bad arguments).
"""
from __future__ import annotations

import argparse
import sys
from collections import deque
from pathlib import Path
from typing import Callable, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import geo  # noqa: E402
import por_slice_route as psr  # noqa: E402

VEC = {0: (0, -1), 2: (1, 0), 4: (0, 1), 6: (-1, 0)}
FACINGS = (0, 2, 4, 6)
NAME = {0: "N", 2: "E", 4: "S", 6: "W"}


class Refusal(Exception):
	pass


def passable(g: geo.Geo, x: int, y: int, f: int) -> bool:
	return bool(psr.wall_passable(g.cell(y, x)[f // 2]))


def step(g: geo.Geo, x: int, y: int, f: int) -> Optional[Tuple[int, int]]:
	dx, dy = VEC[f]
	nx, ny = x + dx, y + dy
	if not (0 <= nx < 16 and 0 <= ny < 16) or not passable(g, x, y, f):
		return None
	return nx, ny


def search(g: geo.Geo, start: Tuple[int, int, int], goal: Callable[[int, int, int], bool]) -> Optional[list]:
	"""Breadth-first over (x, y, facing); turns cost one key like moves. Returns the key list or None."""
	prev = {start: None}
	q = deque([start])
	while q:
		s = q.popleft()
		x, y, f = s
		if goal(x, y, f):
			keys = []
			while prev[s] is not None:
				p, k = prev[s]
				keys.append(k)
				s = p
			return list(reversed(keys))
		for k, nxt in (("left", (x, y, (f - 2) % 8)), ("right", (x, y, (f + 2) % 8))):
			if nxt not in prev:
				prev[nxt] = (s, k)
				q.append(nxt)
		st = step(g, x, y, f)
		if st is not None:
			nxt = (st[0], st[1], f)
			if nxt not in prev:
				prev[nxt] = (s, "up")
				q.append(nxt)
	return None


def leg(g: geo.Geo, start: Tuple[int, int, int], target: Tuple[int, int, int]) -> list:
	"""Reach the target cell, then turn to the wanted facing (turns appended, not searched)."""
	tx, ty, tf = target
	keys = search(g, start, lambda x, y, f: (x, y) == (tx, ty))
	if keys is None:
		raise Refusal("no route from %s to %s on this design" % (start, target))
	cur = start[2]
	for k in keys:
		if k == "left":
			cur = (cur - 2) % 8
		elif k == "right":
			cur = (cur + 2) % 8
	d = (tf - cur) % 8
	if d == 2:
		keys.append("right")
	elif d == 6:
		keys.append("left")
	elif d == 4:
		keys += ["right", "right"]
	return keys


def parse_xyf(text: str) -> Tuple[int, int, int]:
	try:
		x, y, f = (int(v) for v in text.split(","))
	except ValueError:
		raise Refusal("expected x,y,f: %r" % text)
	if not (0 <= x <= 15 and 0 <= y <= 15 and f in FACINGS):
		raise Refusal("%r: x, y in 0..15, facing in 0,2,4,6" % text)
	return x, y, f


def chain(g: geo.Geo, start: Tuple[int, int, int], targets: Sequence[Tuple[int, int, int]]) -> list:
	out, cur = [], start
	for t in targets:
		ks = leg(g, cur, t)
		out.append((t, ks))
		cur = t
	return out


def main(argv: Optional[Sequence[str]] = None) -> int:
	ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
	ap.add_argument("--design", type=Path, required=True)
	ap.add_argument("--geo", required=True, help="GEO file name in the design folder, e.g. GEO005.DAT")
	ap.add_argument("--start", required=True, help="x,y,f (readout frame)")
	ap.add_argument("--to", action="append", required=True, help="target x,y,f (repeatable; legs chain)")
	args = ap.parse_args(argv)
	try:
		gp = args.design / args.geo
		if not gp.is_file():
			raise Refusal("no %s in %s" % (args.geo, args.design))
		g = geo.Geo.parse(gp.read_bytes())
		start = parse_xyf(args.start)
		targets = [parse_xyf(t) for t in args.to]
		for t, ks in chain(g, start, targets):
			print("%d,%d %s | %s" % (t[0], t[1], NAME[t[2]], " ".join(ks)))
	except (Refusal, geo.GeoError) as exc:
		print("gfx_p11_dos_route: refused: %s" % exc, file=sys.stderr)
		return 2
	return 0


if __name__ == "__main__":
	sys.exit(main())
