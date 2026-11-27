"""P11/D3b: the DOS-frame route planner (tools/gfx_p11_dos_route.py). Synthetic grids need nothing; the real
check replays the exact route that walked area 5 to 0,5 W in DOS (T15e session A, readout confirmed)."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import geo  # noqa: E402
import gfx_p11_dos_route as rt  # noqa: E402


def _open_grid() -> geo.Geo:
	g = geo.Geo.blank(16, 16)
	return g


def _replay(g, start, keys):
	x, y, f = start
	for k in keys:
		if k == "left":
			f = (f - 2) % 8
		elif k == "right":
			f = (f + 2) % 8
		else:
			st = rt.step(g, x, y, f)
			if st is not None:
				x, y = st
	return x, y, f


def test_open_grid_walks_straight_south():
	g = _open_grid()
	keys = rt.leg(g, (0, 0, 4), (0, 2, 4))
	assert keys == ["up", "up"]


def test_facing_is_turned_at_the_end():
	g = _open_grid()
	keys = rt.leg(g, (0, 0, 4), (0, 2, 6))          # arrive facing W: two keys of turn after the moves
	assert _replay(g, (0, 0, 4), keys) == (0, 2, 6)


def test_a_solid_wall_forces_a_detour_that_replays_to_the_target():
	g = _open_grid()
	# solid S edge (byte 2, slot 3: a real solid wall) on cell (col=1, row=0), i.e. readout (0,1): blocks (0,1)->(0,2)
	g.set_cell(1, 0, walls=(0, 0, 0xE3, 0))
	keys = rt.leg(g, (0, 0, 4), (0, 2, 4))
	assert "up" in keys and keys != ["up", "up"]
	assert _replay(g, (0, 0, 4), keys)[:2] == (0, 2)


def test_no_route_is_refused():
	g = _open_grid()
	for col in range(16):                           # a solid wall (slot 3) on every edge: no move is possible
		for row in range(16):
			g.set_cell(col, row, walls=(0xE3, 0xE3, 0xE3, 0xE3))
	with pytest.raises(rt.Refusal):
		rt.leg(g, (0, 0, 4), (5, 5, 4))


def test_arguments_are_checked():
	assert rt.parse_xyf("0,5,6") == (0, 5, 6)
	for bad in ("0,5", "16,0,4", "0,0,1", "a,b,c"):
		with pytest.raises(rt.Refusal):
			rt.parse_xyf(bad)


def test_real_area5_leg_matches_the_route_that_walked_dos_to_0_5_w():
	"""Session A of T15e: from the observed 2,4 W the planner's keys walked the DOS game to readout 0,5 W."""
	folder = ROOT / "data" / "work" / "gfx-p11" / "5" / "POR5B4.DSN"
	if not (folder / "GEO005.DAT").is_file():
		pytest.skip("P11 area-5 design not built here")
	g = geo.Geo.parse((folder / "GEO005.DAT").read_bytes())
	keys = rt.leg(g, (2, 4, 6), (0, 5, 6))
	assert " ".join(keys) == "left up left up right up right up left up right up up right up up left"
