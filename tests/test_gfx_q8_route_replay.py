"""G-ART T-Q8: static replay of a stored DOS key route on a design's wall bytes (tools/gfx_q8_route_replay.py).

Synthetic grids check the rule. The real-data tests replay R_A3_orc_fight_only on the area-2 walls build
(GEO010 sha 63ef63de, D5e backup) and need data/ (git-ignored): they skip when it is absent. One test pins the
cause of the por_slice_route refusal (wall_class of byte 0x0F is 'unknown') so the diagnosis cannot drift silently.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import geo  # noqa: E402
import gfx_q8_route_replay as rp  # noqa: E402
import por_slice_route as psr  # noqa: E402

DESIGN = ROOT / "data" / "work" / "frua-dos-backup-D5e" / "PORSLICE.DSN"
GEO_PATH = DESIGN / "GEO010.DAT"
ROUTES = ROOT / "data" / "work" / "gfx-T15b" / "keys" / "routes.json"
WALLS_SHA_PREFIX = "63ef63de"
needs_data = pytest.mark.skipif(not (GEO_PATH.is_file() and ROUTES.is_file()),
								reason="walls-build GEO010 or routes.json not in data/work (git-ignored)")


def _blank(walls_at=None, special_at=None) -> geo.Geo:
	"""A 16x16 grid. walls_at: {(col,row): (N,E,S,W) bytes}. special_at: {(col,row): event index}."""
	g = geo.Geo.blank(16, 16)
	for (c, r), w in (walls_at or {}).items():
		g.set_cell(c, r, walls=w)
	for (c, r), idx in (special_at or {}).items():
		g.set_cell(c, r, walls=g.cell(c, r)[:4], special=idx + 1)
	return g


# ---- the rule ------------------------------------------------------------------------------------

def test_id0_is_open_whatever_the_attribute():
	assert rp.passable_id(rp.wall_id(0x00)) == "open"
	assert rp.passable_id(rp.wall_id(0x0F)) == "open"      # the byte that stopped por_slice_route (id 0, attribute 15)
	assert rp.passable_id(rp.wall_id(0x0D)) == "open"


def test_id1_is_secret_and_ids_14_15_refuse():
	assert rp.passable_id(rp.wall_id(0x1B)) == "secret"
	assert rp.passable_id(rp.wall_id(0xEB)) is None        # id 14, solid
	assert rp.passable_id(rp.wall_id(0xFF)) is None        # id 15, blocked
	assert rp.passable_id(rp.wall_id(0x50)) is None        # id 5: not a class the walls build uses; refused, not guessed


def test_pinned_cause_por_slice_wall_class_refuses_0x0f():
	# The diagnosis (docs/gfx-q8-route-replay.md section 2): por_slice_route treats 0x0F as 'unknown'.
	assert psr.wall_class(0x0F) == "unknown"
	assert psr.wall_passable(0x0F) is False
	assert psr.wall_class(0x00) == "open"


def test_nesw_order_blocks_only_the_facing_edge():
	# S byte (index 2) solid; the others open. Facing S is refused; facing E is not.
	g = _blank({(4, 4): (0x00, 0x00, 0xEB, 0x00)})
	assert rp.edge_byte(g, 4, 4, 4, "nesw") == 0xEB     # cell(col=4,row=4): readout (x=4,y=4)
	assert rp.edge_byte(g, 4, 4, 2, "nesw") == 0x00
	r = rp.replay(g, (4, 4, 4), ["up"])
	assert r["status"] == "refused" and r["refused_at"] == 0


def test_wsen_order_reads_a_different_byte():
	g = _blank({(4, 4): (0x00, 0x00, 0xEB, 0x00)})
	assert rp.edge_byte(g, 4, 4, 4, "wsen") == 0x00     # S is index 1 under W,S,E,N
	r = rp.replay(g, (4, 4, 4), ["up"], order="wsen")
	assert r["status"] == "end" and r["end"] == [4, 5, 4]


def test_up_moves_one_cell_in_readout_axes():
	g = _blank()
	assert rp.replay(g, (5, 5, 0), ["up"])["end"] == [5, 4, 0]     # N: y-1
	assert rp.replay(g, (5, 5, 2), ["up"])["end"] == [6, 5, 2]     # E: x+1
	assert rp.replay(g, (5, 5, 4), ["up"])["end"] == [5, 6, 4]     # S: y+1
	assert rp.replay(g, (5, 5, 6), ["up"])["end"] == [4, 5, 6]     # W: x-1


def test_left_is_facing_minus_two_by_default_and_right_is_plus_two():
	g = _blank()
	assert rp.replay(g, (5, 5, 6), ["left"])["end"][2] == 4        # W -> S
	assert rp.replay(g, (5, 5, 6), ["right"])["end"][2] == 0       # W -> N
	assert rp.replay(g, (5, 5, 6), ["left"], turn=2)["end"][2] == 0


def test_enter_is_a_dismiss_and_does_not_move():
	g = _blank()
	r = rp.replay(g, (5, 5, 0), ["enter", "up"])
	assert r["end"] == [5, 4, 0] and r["status"] == "end"


def test_hooked_cell_fires_its_event_on_entry():
	# A message event (type 2, index 3) hooked on the cell the walk enters.
	g = _blank(special_at={(4, 5): 3})   # (col, row) of readout (x=5, y=4)
	g.set_event_header(3, 2)
	r = rp.replay(g, (5, 5, 0), ["up"])
	assert [f["event"] for f in r["fires"]] == [3]
	assert r["fires"][0]["cell_PoR_xy"] == [5, 4]


def test_secret_door_swallows_the_next_key():
	# Edge 0x1B (secret, id 1) on the E side of (5,5): crossing it, the next key is lost (DOS, T15e B02).
	g = _blank({(5, 5): (0x00, 0x1B, 0x00, 0x00)})
	r = rp.replay(g, (5, 5, 2), ["up", "up"])
	assert r["status"] == "end"
	assert r["end"] == [6, 5, 2]                      # the second `up` was swallowed, not applied
	assert r["trace"][1].get("swallowed") is True


def test_refusal_keeps_the_keys_before_it():
	# Facing W from (5,5) the W byte is solid: the first `up` is refused, and the `left` before it stays applied.
	g = _blank({(5, 5): (0x00, 0x00, 0x00, 0xEB)})
	r = rp.replay(g, (5, 5, 0), ["left", "up", "up"])  # N -> W by `left`, then refused at key 1
	assert r["status"] == "refused" and r["refused_at"] == 1
	assert r["end"] == [5, 5, 6]
	assert [t["n"] for t in r["trace"]] == [0, 1]


def test_unknown_key_refuses():
	r = rp.replay(_blank(), (5, 5, 0), ["jump"])
	assert r["status"] == "refused" and r["refused_at"] == 0


def test_bad_arguments_refuse():
	with pytest.raises(rp.Refusal):
		rp.replay(_blank(), (5, 5, 0), [], order="xyz")
	with pytest.raises(rp.Refusal):
		rp.replay(_blank(), (5, 5, 0), [], turn=4)
	with pytest.raises(rp.Refusal):
		rp.parse_xyf("1,2,3")


def test_cli_refuses_without_route_or_keys(tmp_path):
	assert rp.main(["--design", str(tmp_path), "--geo", "GEO010.DAT", "--keys", "up"]) == 2  # no GEO file
	assert rp.main(["--design", str(tmp_path), "--geo", "x.DAT"]) == 2


# ---- real data: the walls build and the stored route --------------------------------------------

@needs_data
def test_walls_build_is_the_d5e_file():
	sha = hashlib.sha256(GEO_PATH.read_bytes()).hexdigest()
	assert sha.startswith(WALLS_SHA_PREFIX)


@needs_data
def test_stored_orc_route_replays_to_13_1_and_event_17():
	g = geo.Geo.parse(GEO_PATH.read_bytes())
	route = json.loads(ROUTES.read_text(encoding="utf-8"))["R_A3_orc_fight_only"]
	start = g.entry_point(0)                              # readout (row, col, facing) = (15, 4, 6)
	assert start == (15, 4, 6)
	r = rp.replay(g, start, route["keys"])
	assert r["status"] == "end"
	assert r["end_PoR_xy"] == [13, 1] and r["end"][2] == 6
	assert [(f["cell_PoR_xy"], f["event"], f["type"]) for f in r["fires"]] == [([13, 1], 17, 1)]
	cmp_ = rp.compare_with_record(r, route)
	assert cmp_["end_ok"] and cmp_["fires_ok"]


@needs_data
def test_stored_orc_route_passes_every_far_edge_check():
	g = geo.Geo.parse(GEO_PATH.read_bytes())
	route = json.loads(ROUTES.read_text(encoding="utf-8"))["R_A3_orc_fight_only"]
	r = rp.replay(g, g.entry_point(0), route["keys"])
	far = rp.opposite_check(g, r["trace"], "nesw")
	assert len(far) == 13 and all(o["agrees"] for o in far)


@needs_data
def test_wsen_reading_refuses_the_route_at_key_0():
	g = geo.Geo.parse(GEO_PATH.read_bytes())
	route = json.loads(ROUTES.read_text(encoding="utf-8"))["R_A3_orc_fight_only"]
	r = rp.replay(g, g.entry_point(0), route["keys"], order="wsen")
	assert r["status"] == "refused" and r["refused_at"] == 0


@needs_data
def test_cli_exit_0_on_the_stored_route(capsys):
	rc = rp.main(["--design", str(DESIGN), "--geo", "GEO010.DAT", "--routes", str(ROUTES),
				  "--route", "R_A3_orc_fight_only"])
	out = capsys.readouterr().out
	assert rc == 0
	assert "match True; recorded fires match True" in out
