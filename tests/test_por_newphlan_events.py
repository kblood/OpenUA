"""Tests for tools/por_newphlan_events.py (T12.14: New Phlan GEO3/0 observed text -> FRUA message
events, area 11).

Synthetic data only, except the real-data test at the end. That test needs the Pool of Radiance
install (OPENUA_POR_INSTALL) and the run folders under data/work/por-transition-live; it skips
otherwise. Every output goes under a folder named `data` inside pytest's tmp_path. Nothing is
launched, and nothing is written under the repository or an install.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_ecl_text_diagnostic as diag  # noqa: E402
import por_newphlan_events as nl  # noqa: E402
import por_ram_text_diff as rtd  # noqa: E402
import por_transition_events as tte  # noqa: E402
from geo import Geo  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
RUNS = REPO / "data" / "work" / "por-transition-live"
REAL_DESIGN = REPO / "data" / "work" / "por-transition-events" / "run2" / "PORGAME.DSN"
ENV = "OPENUA_POR_INSTALL"
INSTALL = os.environ.get(ENV)
REAL_READY = (INSTALL is not None and Path(INSTALL).is_dir() and REAL_DESIGN.is_dir()
			  and (RUNS / "run2-newphlan" / "records.json").is_file()
			  and (RUNS / "run3-newphlan" / "records.json").is_file()
			  and (RUNS / "run1" / "03-after.bin").is_file())


# ---- helpers -----------------------------------------------------------------------

def pack_text(text: str) -> bytes:
	"""Inverse of the 6-bit zero-skip decode, for the codec round trip (letters 1..26 as
	value+0x40, space and punctuation 32..63 as themselves)."""
	vals = []
	for ch in text:
		c = ord(ch)
		if 0x41 <= c <= 0x5A:
			vals.append(c - 0x40)
		else:
			vals.append(c)
	bits = "".join(format(v, "06b") for v in vals)
	bits += "0" * (-len(bits) % 8)
	return bytes(int(bits[i:i + 8], 2) for i in range(0, len(bits), 8))


def cand(block: int, off: int, text: str) -> dict:
	return {"block_id": block, "operand_offset": off, "declared_length": 0, "text": text,
			"payload_sha256": "0" * 64, "framing": "test", "census_agrees": None}


def hit(block, off, kind, piece_chars, present=False):
	return {"kind": kind, "block_id": block, "operand_offset": off, "declared_length": 0,
			"piece_chars": piece_chars, "decode_chars": piece_chars, "run_offset": 0,
			"run_chars": piece_chars, "present_before": present, "framing": "test"}


def write_run(root: Path, name: str, shots: list[tuple]) -> None:
	"""A records.json run folder: shots are (shot, x, y, facing, plane2)."""
	d = root / name
	d.mkdir(parents=True, exist_ok=True)
	recs = []
	for shot, x, y, f, v in shots:
		recs.append({"shot": shot, "x": x, "y": y, "facing": f, "map": [3, 0], "map_diff": 0,
					 "byte_1b4b1": v, "cell_plane2": v, "ram_sha256": "ab" * 32})
	(d / "records.json").write_text(json.dumps(recs), encoding="utf-8")


def passage_design() -> Geo:
	"""A blank 16x16 area 11 with the transition passage on FRUA (col 4, row 0) = PoR (0,4)."""
	g = Geo.blank(16, 16)
	g.set_passage(0, dest_area=10, x=15, y=4, facing=2)
	g.set_cell(4, 0, walls=(0, 0, 0, 0), special=1, zone=0, flags=0)
	return g


# ---- codec and matching ----------------------------------------------------------

def test_codec_round_trip_matches_the_retail_decode():
	text = "YOU ARE OUTSIDE THE CITY HALL. THE CITY CLERK WAITS."
	assert diag.decode_payload(pack_text(text))["text"] == text


def test_match_run_full_when_decode_inside_run():
	t = "YOU ENTER THE CITY HALL.  AS YOU FACE DOWN THE HALLWAY."
	hits = nl.match_run("TYOU ENTER THE CITY HALL.  AS YOU FACE DOWN THE HALLWAY.SLY", [cand(0, 1, t)])
	assert [(h["kind"], h["piece"]) for h in hits] == [(nl.KIND_FULL, t)]


def test_match_run_fragment_is_the_longest_common_piece():
	t = "YOU ARE WELCOMED BY PRIESTESS JOY OF SUNE."
	run = "' DO YOU SEEK HEALING?'ESTESS JOY OF SUNE.EAS"
	hits = nl.match_run(run, [cand(0, 1, t)])
	assert len(hits) == 1
	assert hits[0]["kind"] == nl.KIND_FRAGMENT
	assert hits[0]["piece"] == "ESTESS JOY OF SUNE."


def test_match_run_needs_the_minimum_overlap():
	t = "YOU ARE WELCOMED BY PRIESTESS JOY OF SUNE."
	assert nl.match_run("XX PRIEST XX", [cand(0, 1, t)]) == []     # 6 shared characters
	assert nl.match_run("UNRELATED TEXT ENTIRELY HERE", [cand(0, 1, t)]) == []


def test_pair_hits_new_text_is_not_present_before():
	text = "YOU ARE OUTSIDE THE CITY HALL. THE CITY CLERK WAITS INSIDE."
	before = b"\x00" * 16 + b"\x00" * 8
	after = b"\x00" * 16 + text.encode("ascii") + b"\x00" * 8
	hits, summary = nl.pair_hits(before, after, [cand(0, 0x12D8, text)])
	assert summary["changed_runs"] == 1
	assert [(h["kind"], h["present_before"], h["piece_chars"]) for h in hits] == [
		(nl.KIND_FULL, False, len(text))]
	# The same text already in the before dump is not new.
	hits2, _ = nl.pair_hits(after, after, [cand(0, 0x12D8, text)])
	assert hits2 == []


# ---- values ----------------------------------------------------------------------

def test_verify_value_full_fragment_and_not_matched(monkeypatch):
	monkeypatch.setitem(nl.PIECES, 7, [(0, 0x20), (0, 0x30)])
	full = [hit(0, 0x20, nl.KIND_FULL, 40), hit(0, 0x30, nl.KIND_FULL, 30)]
	frag = [hit(0, 0x20, nl.KIND_FULL, 40), hit(0, 0x30, nl.KIND_FRAGMENT, 19)]
	none = [hit(0, 0x20, nl.KIND_FULL, 40)]
	stale = [hit(0, 0x20, nl.KIND_FULL, 40, present=True), hit(0, 0x30, nl.KIND_FULL, 30)]
	assert nl.verify_value(7, [(3, full)])["status"] == nl.ST_FULL
	assert nl.verify_value(7, [(3, frag)])["status"] == nl.ST_FRAGMENT
	assert nl.verify_value(7, [(3, none)])["status"] == nl.ST_NONE
	assert nl.verify_value(7, [(3, stale)])["status"] == nl.ST_NONE
	v = nl.verify_value(7, [(3, frag), (4, full)])
	assert v["status"] == nl.ST_FULL and [p["pair_index"] for p in v["pairs"]] == [3, 4]


def test_verify_value_piece_below_evidence_is_not_matched(monkeypatch):
	monkeypatch.setitem(nl.PIECES, 7, [(0, 0x20)])
	short = [hit(0, 0x20, nl.KIND_FRAGMENT, nl.MIN_EVIDENCE - 1)]
	assert nl.verify_value(7, [(0, short)])["status"] == nl.ST_NONE


# ---- building events ---------------------------------------------------------------

def _index(pieces: dict) -> dict:
	by_key = {}
	for (block, off), text in pieces.items():
		by_key[(block, off)] = {"block_id": block, "operand_offset": off,
								"declared_length": len(text), "text": text,
								"payload_sha256": "0" * 64, "framing": "test"}
	return {"by_key": by_key}


def test_build_events_keeps_passage_and_skips_reserved(monkeypatch):
	monkeypatch.setattr(nl, "PIECES", {25: [(0, 0x20)], 26: [(0, 0x30)]})
	base = passage_design()
	base_bytes = base.build()
	index = _index({(0, 0x20): "YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS.",
					(0, 0x30): "YOU ARE OUTSIDE THE CITY HALL."})
	verdicts = {25: {"status": nl.ST_FULL}, 26: {"status": nl.ST_FULL}}
	by_value = {25: [(0, 4)], 26: [(3, 4), (4, 3)]}
	reserved = nl.reserved_cells(base)
	assert (0, 4) in reserved
	observed = {25: [(0, 4)], 26: [(3, 4)]}
	built = nl.build_events(base_bytes, index, verdicts, by_value, reserved, observed)
	g = Geo.parse(built["bytes"])
	# The passage keeps its hook and its event.
	assert g.cell_special(4, 0) == 1 and g.event_type(0) == 11
	# Value 25's only cell is reserved: no event for it, reported as not converted.
	assert [nc["value"] for nc in built["not_converted"]] == [25]
	assert built["skipped_cells"][0]["por_cell"] == [0, 4]
	# Value 26 hooks its two cells (PoR (3,4) and (4,3) = FRUA (4,3) and (3,4)).
	assert len(built["events"]) == 1
	e = built["events"][0]
	assert e["index"] == 1 and e["value"] == 26
	assert sorted(map(tuple, e["frua_cells"])) == [(3, 4), (4, 3)]
	assert g.cell_special(3, 4) == 2 and g.cell_special(4, 3) == 2
	assert g.message(1)["lines"] == [e["text_id"]]
	assert g.strg_read()[e["string_index"]] == e["string"]


def test_build_events_is_deterministic(monkeypatch):
	monkeypatch.setattr(nl, "PIECES", {26: [(0, 0x30)]})
	base = passage_design().build()
	index = _index({(0, 0x30): "YOU ARE OUTSIDE THE CITY HALL."})
	args = ({26: {"status": nl.ST_FRAGMENT}}, {26: [(3, 4)]}, nl.reserved_cells(Geo.parse(base)),
			{26: [(3, 4)]})
	a = nl.build_events(base, index, args[0], args[1], args[2], args[3])["bytes"]
	b = nl.build_events(base, index, args[0], args[1], args[2], args[3])["bytes"]
	assert a == b


def test_reserved_cells_include_passage_and_transition_landing():
	res = nl.reserved_cells(passage_design())
	assert res[(0, 4)].startswith("already hooked") or res[(0, 4)].startswith("transition")
	# The module's gateway landing is PoR (0,4) in area 11 (tools/por_transition_events).
	landings = [tr["to"]["landing"] for tr in tte.DEFAULT_MANIFEST["transitions"]
				if tr["to"]["por_geo"] == 3]
	assert landings == [[0, 4]]


# ---- runs and dumps ---------------------------------------------------------------

def test_record_pairs_from_records_and_explicit_run1(tmp_path):
	write_run(tmp_path, "run2-newphlan", [
		("A-00-arrival", 0, 4, 2, 25), ("A-01-up", 1, 4, 2, 0), ("A-02-left", 1, 4, 0, 0),
		("A-03-up", 1, 3, 0, 135), ("A-04-up", 1, 3, 0, 135)])
	write_run(tmp_path, "run3-newphlan", [
		("B-00-arrival", 0, 4, 2, 25), ("B-01-up", 1, 4, 2, 0), ("B-02-up", 2, 4, 2, 0),
		("B-03-up", 3, 4, 2, 26)])
	pairs = nl.record_pairs(tmp_path)
	got = [(p["run"], p["before"], p["after"], p["value"]) for p in pairs]
	assert ("run1", "02-before.bin", "03-after.bin", 25) in got
	assert ("run2-newphlan", "A-02-left.bin", "A-03-up.bin", 135) in got
	assert ("run3-newphlan", "B-02-up.bin", "B-03-up.bin", 26) in got
	# No pair for a repeated value, none into zero, none across a walk boundary.
	assert not any(p["before"] == "A-03-up.bin" for p in pairs)
	assert not any(p["value"] == 0 for p in pairs)
	assert not any(p["before"].startswith("A-") and p["after"].startswith("B-") for p in pairs)


def test_load_dump_refuses_wrong_size_and_sha(tmp_path):
	(tmp_path / "small.bin").write_bytes(b"\x00" * 10)
	with pytest.raises(nl.Refusal):
		nl.load_dump(tmp_path, "small.bin", None)
	big = b"\x01" * rtd.DUMP_SIZE
	(tmp_path / "big.bin").write_bytes(big)
	with pytest.raises(nl.Refusal):
		nl.load_dump(tmp_path, "big.bin", "00" * 32)
	assert nl.load_dump(tmp_path, "big.bin", nl._sha(big)) == big


def test_check_out_refusals(tmp_path):
	design = tmp_path / "data" / "design"
	design.mkdir(parents=True)
	install = tmp_path / "install"
	install.mkdir()
	with pytest.raises(nl.Refusal, match="inside a folder named"):
		nl.check_out(tmp_path / "out", design, install)
	with pytest.raises(nl.Refusal, match="inside the design"):
		nl.check_out(design / "x", design, install)
	ok = tmp_path / "data" / "out"
	assert nl.check_out(ok, design, install) == ok.resolve()
	ok.mkdir()
	(ok / "f").write_text("x")
	with pytest.raises(nl.Refusal, match="not empty"):
		nl.check_out(ok, design, install)


def test_main_refuses_without_an_install(monkeypatch, tmp_path, capsys):
	monkeypatch.delenv(ENV, raising=False)
	code = nl.main(["--out", str(tmp_path / "data" / "out")])
	assert code == 2
	assert "no install" in capsys.readouterr().err


def test_frua_cell_placement_is_transposed():
	# PoR (x, y) -> FRUA (col, row) = (y, x): the passage PoR (0,4) is FRUA (col 4, row 0).
	assert tte.frua_cell((0, 4)) == (4, 0)


# ---- real data (skipped unless the install and the run folders are present) ---------

@pytest.mark.skipif(not REAL_READY,
					reason="needs OPENUA_POR_INSTALL, the run2/run3 newphlan records, run1 and "
						   "the transition design run2 under data/work")
def test_real_run_matches_and_writes_events(tmp_path):
	out = tmp_path / "data" / "out"
	doc = nl.run(Path(INSTALL), REAL_DESIGN, RUNS, out)
	assert doc["verdict"] == nl.PASS, [c for c in doc["checks"] if c["status"] != "pass"]
	status = {v["value"]: v["status"] for v in doc["verdicts"]}
	assert status[25] == nl.ST_FULL and status[26] == nl.ST_FULL
	assert status[155] == nl.ST_FULL and status[156] == nl.ST_FULL
	assert status[135] == nl.ST_FRAGMENT
	assert sorted(e["value"] for e in doc["events"]) == [26, 135, 155, 156]
	assert [nc["value"] for nc in doc["not_converted"]] == [25]
	g = Geo.parse((out / REAL_DESIGN.name / "GEO011.DAT").read_bytes())
	assert g.cell_special(4, 0) == 1 and g.event_type(0) == 11
	again = nl.run(Path(INSTALL), REAL_DESIGN, RUNS, tmp_path / "data" / "out2")
	assert (tmp_path / "data" / "out2" / REAL_DESIGN.name / "GEO011.DAT").read_bytes() == \
		(out / REAL_DESIGN.name / "GEO011.DAT").read_bytes()
	assert again["verdict"] == nl.PASS
