"""Tests for tools/por_wall_render_probe.py (WALLDEF -> 8X8D render path, static).

Synthetic fixtures for each rule (layout owner, pointer models, call and stride
candidates, the START.EXE CS model, refusals, determinism, source immutability)
with mutation checks that must fail. The retail anchor runs only when
OPENUA_POR_INSTALL names the local Pool of Radiance DOS install and is skipped
otherwise. Nothing here writes outside a temporary folder.
"""
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
sys.path.insert(0, TESTS)
import por_wall_render_probe as wp  # noqa: E402
from test_por_map import make_dax  # noqa: E402

ENV = "OPENUA_POR_INSTALL"


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _tree_hashes(root: Path) -> dict:
    out = {}
    for dirpath, _d, files in os.walk(root):
        for f in files:
            p = Path(dirpath) / f
            out[p.relative_to(root).as_posix()] = _sha(p.read_bytes())
    return out


# --------------------------------------------------------------------------
# Synthetic GAME.OVR-shaped fixture
# --------------------------------------------------------------------------

def ovr_fixture(*, ret=b"\xca\x06\x00", imm_delta=0, ptr_op=0x0E, name=b"\x07WALLDEF\x04.dax"):
    """A procedure P whose first retf (``ret``) ends exactly at the length byte of a
    Pascal ``WALLDEF`` piece; a pointer ``mov ax,imm; push cs`` (imm = the length byte
    + ``imm_delta``) after the piece; and one near call to P."""
    body = bytearray(b"\x90" * 16)
    p = len(body)
    body += b"\x55\x89\xe5" + b"\x80\x7e\x06\x01" + b"\x72\x02" + b"\x90\x90"
    body += b"\x89\xec\x5d" + ret
    block = len(body)
    body += name + b"\x90" * 4
    ptr_at = len(body)
    body += b"\xb8" + struct.pack("<H", block + imm_delta) + bytes([ptr_op]) + b"\x90" * 6
    call_at = len(body)
    body += b"\xe8" + struct.pack("<h", p - (call_at + 3)) + b"\x90" + b"\x90" * 8
    return bytes(body), {"proc": p, "block": block, "ptr": ptr_at, "call": call_at}


def _literal(data: bytes, text: str = "WALLDEF"):
    occ = [o for o in wp.name_literals(data)["occurrences"] if o["text"].upper() == text
           and o["pascal"]]
    assert occ, "no Pascal %s piece" % text
    return occ[0]


# --------------------------------------------------------------------------
# Name literals
# --------------------------------------------------------------------------

def test_name_literals_pascal_tail_and_bare_occurrence():
    data = b"\x90\x07WALLDEF\x04.dax" + b"\x00" + b"walldef" + b"\x90"
    rows = wp.name_literals(data)["occurrences"]
    pascal = [r for r in rows if r["pascal"]]
    bare = [r for r in rows if not r["pascal"]]
    assert len(pascal) == 1 and pascal[0]["block_start"] == 1
    assert pascal[0]["tail_extension"] == ".dax" and pascal[0]["family"] == "WALLDEF"
    assert len(bare) == 1 and bare[0]["block_start"] is None


def test_name_scan_reports_eight_x_eight_d_piece_with_digit_and_no_tail():
    data = b"\x90\x04" + b"8x8d" + b"\x13Unable to" + b"\x90"
    rows = wp.name_literals(data)["occurrences"]
    assert rows[0]["text"] == "8x8d" and rows[0]["pascal"] and rows[0]["tail_extension"] is None
    data2 = b"\x05" + b"8X8d1" + b"\x04.dax"
    r2 = wp.name_literals(data2)["occurrences"][0]
    assert r2["text"] == "8X8d1" and r2["tail_extension"] == ".dax" and r2["pascal"]


def test_name_scan_covers_every_offset():
    data, _ = ovr_fixture()
    out = wp.name_literals(data)
    assert out["scanned_bytes"] == len(data)


# --------------------------------------------------------------------------
# Layout owner
# --------------------------------------------------------------------------

def test_layout_owner_unique_at_literal_boundary():
    data, at = ovr_fixture()
    lit = _literal(data)
    own = wp.layout_owner(data, lit["block_start"])
    assert own["status"] == "layout-unique"
    assert own["owner"] == at["proc"]


def test_mutation_owner_lost_when_return_moved_away_from_literal():
    # The retf is replaced by nops: no ret ends at the literal, so no owner may be claimed.
    data, _ = ovr_fixture(ret=b"\x90\x90\x90")
    lit = _literal(data)
    own = wp.layout_owner(data, lit["block_start"])
    assert own["status"] != "layout-unique"
    assert own["owner"] is None


def test_layout_owner_ambiguous_when_two_prologues_share_one_return():
    body = b"\x55\x89\xe5\x90\x90" + b"\x55\x89\xe5\x90\x90" + b"\x89\xec\x5d\xca\x06\x00"
    block = len(body)
    body += b"\x07WALLDEF\x04.dax"
    own = wp.layout_owner(body, block)
    assert own["status"] == "ambiguous" and own["owner"] is None
    assert len(own["matches"]) == 2


def test_layout_owner_walk_cap_is_reported_not_hidden(monkeypatch):
    data, _ = ovr_fixture()
    lit = _literal(data)
    monkeypatch.setattr(wp, "MAX_WALK", 5)
    own = wp.layout_owner(data, lit["block_start"])
    assert own["owner"] is None
    assert own["status"] == "no-decodable-owner"
    assert own["cut"]["walk-limit"] >= 1


def test_owner_facts_record_retf_width_and_arg_compare():
    data, at = ovr_fixture()
    facts = wp.proc_facts(data, at["proc"])
    assert facts["ret_flow"] == "retf" and facts["ret_imm"] == 6
    assert any(c["bp_disp"] == 6 and c["imm"] == 1 for c in facts["arg_compares"])
    assert facts["near_calls_out"] == 0


def test_sweep_reach_counts_prologues_that_reach_the_literal():
    data, at = ovr_fixture()
    lit = _literal(data)
    reach = wp.sweep_reach(data, lit["block_start"])
    assert reach["prologues"] >= 1
    assert reach["reach_block_start"] >= 1


# --------------------------------------------------------------------------
# Callers, pointer models, stride candidates
# --------------------------------------------------------------------------

def test_near_caller_to_owner_is_found_and_decode_checked():
    data, at = ovr_fixture()
    calls = wp.near_callers(data, at["proc"])
    assert [c["offset"] for c in calls] == [at["call"]]
    assert calls[0]["site_decode"] == "call"


def test_far_caller_literal_is_reported_with_its_segment():
    data = b"\x90" * 4 + b"\x9a" + struct.pack("<HH", 0x0100, 0x0ABC) + b"\x90" * 4
    rows = wp.far_callers(data, 0x0100)
    assert rows == [{"offset": 4, "segment_literal": "0x0abc"}]


def test_pointer_zero_base_positive_and_off_by_one_negative():
    data, at = ovr_fixture()
    lit = _literal(data)
    hits = wp.pointer_sites(data, {lit["block_start"]: "zero-base@length-byte"})
    assert [h["offset"] for h in hits["zero-base@length-byte"]] == [at["ptr"]]
    bad, _ = ovr_fixture(imm_delta=1)
    lit2 = _literal(bad)
    hits2 = wp.pointer_sites(bad, {lit2["block_start"]: "zero-base@length-byte"})
    assert hits2["zero-base@length-byte"] == []


def test_pointer_requires_push_cs_after_the_mov():
    data, at = ovr_fixture(ptr_op=0x90)
    lit = _literal(data)
    hits = wp.pointer_sites(data, {lit["block_start"]: "zero-base@length-byte"})
    assert hits["zero-base@length-byte"] == []


def test_start_resident_model_is_cs_relative_and_refuses_outside_segment():
    start = bytearray(b"\x90" * 0x200)
    start[0:2] = b"MZ"
    struct.pack_into("<H", start, 0x08, 2)          # header: 2 paragraphs = image base 0x20
    struct.pack_into("<H", start, 0x16, 0)          # CS = 0: segment starts at the image
    x = 0x60
    start[x:x + 1 + 5 + 5] = b"\x05" + b"8X8d1" + b"\x04.dax"
    start[0x100:0x104] = b"\xb8" + struct.pack("<H", x - 0x20) + b"\x0e"
    start = bytes(start)
    lit = _literal(start, "8X8D1")  # text match is case-insensitive
    rec = wp._literal_record(start, wp.EXE_NAME, lit, start, [], 0x20, 0)
    model = rec["pointer_models"]["start-cs-resident"]
    assert model["start-cs-resident@length-byte"] and model["start-cs-resident@length-byte"][0]["offset"] == 0x100
    outside = wp._literal_record(start, wp.EXE_NAME, lit, start, [], 0x20, 0x100)
    assert outside["pointer_models"]["start-cs-resident"]["status"] == "not-in-cs-segment"


def test_stride_detects_780_and_refuses_a_neighbour_immediate():
    data = b"\x90" + b"\xb8" + struct.pack("<H", 780) + b"\x90"
    sites = wp.stride_sites(data)
    assert [s["offset"] for s in sites] == [1] and sites[0]["meaning_candidate"] == "walldef-record"
    data2 = b"\x90" + b"\xb8" + struct.pack("<H", 1036) + b"\x90"
    assert wp.stride_sites(data2) == []


def test_count_classes_groups_owner_walk_classes():
    sites = [{"owner_walk_class": "outside-owner-range"}, {"owner_walk_class": "outside-owner-range"},
             {"owner_walk_class": "instruction-start-in-owner-walk"}]
    assert wp._count_classes(sites) == {"outside-owner-range": 2,
                                        "instruction-start-in-owner-walk": 1}


# --------------------------------------------------------------------------
# Probe-level synthetic install: outputs, refusals, determinism, immutability
# --------------------------------------------------------------------------

def make_install(root: Path, ovr: bytes, *, sub="POOLRAD") -> Path:
    install = root / "install"
    folder = install / sub
    folder.mkdir(parents=True)
    (folder / "GAME.OVR").write_bytes(ovr)
    start = bytearray(b"\x90" * 0x200)
    start[0:2] = b"MZ"
    struct.pack_into("<H", start, 0x08, 2)
    (folder / "START.EXE").write_bytes(bytes(start))
    for n in range(1, 9):
        (folder / ("WALLDEF%d.DAX" % n)).write_bytes(make_dax([(1, bytes(780))]))
        (folder / ("8X8D%d.DAX" % n)).write_bytes(make_dax([(70, bytes(2240))]))
    return install


def test_probe_synthetic_outputs_flags_and_no_mapping(tmp_path):
    ovr, _ = ovr_fixture()
    install = make_install(tmp_path, ovr)
    out = tmp_path / "out"
    doc, code = wp.probe(install, out, allow_unpinned=True)
    assert code == 1 and doc["diagnostics"]          # synthetic pins do not match
    assert doc["mappings"] == [] and doc["playable"] is False and doc["events_emitted"] == 0
    assert doc["answer"] == "not-established"
    assert doc["source_unchanged"] is True
    jtxt = (out / "por_wall_render_probe.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in jtxt and str(install) not in jtxt
    assert (out / "por_wall_render_probe_report.md").is_file()


def test_probe_is_deterministic(tmp_path):
    ovr, _ = ovr_fixture()
    install = make_install(tmp_path, ovr)
    wp.main(["--install", str(install), "-o", str(tmp_path / "a"), "--allow-unpinned"])
    wp.main(["--install", str(install), "-o", str(tmp_path / "b"), "--allow-unpinned"])
    for name in ("por_wall_render_probe.json", "por_wall_render_probe_report.md"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()


def test_probe_refuses_unpinned_without_flag(tmp_path, capsys):
    ovr, _ = ovr_fixture()
    install = make_install(tmp_path, ovr)
    assert wp.main(["--install", str(install), "-o", str(tmp_path / "out")]) == 2
    assert "refused" in capsys.readouterr().err


def test_probe_refuses_output_inside_install(tmp_path):
    ovr, _ = ovr_fixture()
    install = make_install(tmp_path, ovr)
    assert wp.main(["--install", str(install), "-o", str(install / "POOLRAD" / "x"),
                    "--allow-unpinned"]) == 2


def test_probe_refuses_missing_archive(tmp_path):
    ovr, _ = ovr_fixture()
    install = make_install(tmp_path, ovr)
    (install / "POOLRAD" / "8X8D5.DAX").unlink()
    assert wp.main(["--install", str(install), "-o", str(tmp_path / "out"),
                    "--allow-unpinned"]) == 2


def test_source_bytes_unchanged_by_the_run(tmp_path):
    ovr, _ = ovr_fixture()
    install = make_install(tmp_path, ovr)
    before = _tree_hashes(install)
    wp.probe(install, tmp_path / "out", allow_unpinned=True)
    assert _tree_hashes(install) == before


def test_mappings_are_always_empty_in_synthetic_output(tmp_path):
    ovr, _ = ovr_fixture()
    install = make_install(tmp_path, ovr)
    wp.probe(install, tmp_path / "out", allow_unpinned=True)
    doc = json.loads((tmp_path / "out" / "por_wall_render_probe.json").read_text(encoding="utf-8"))
    assert doc["mappings"] == []
    assert all(e["status"] != "mapped" for e in doc["unresolved_edges"])


# --------------------------------------------------------------------------
# Retail anchor (skipped unless OPENUA_POR_INSTALL is set)
# --------------------------------------------------------------------------

RETAIL = os.environ.get(ENV)
needs_retail = pytest.mark.skipif(not RETAIL, reason="set %s to the PoR DOS install" % ENV)


@needs_retail
def test_retail_pins_owners_and_unresolved_edges(tmp_path):
    install = Path(RETAIL)
    folder = install / "POOLRAD" if (install / "POOLRAD").is_dir() else install
    watched = [folder / n for n in ("GAME.OVR", "START.EXE")] + \
        [folder / n for n in list(wp.WALLDEF_PINS) + list(wp.X8D_PINS)]
    before = {p.name: _sha(p.read_bytes()) for p in watched}
    doc, code = wp.probe(install, tmp_path / "retail", allow_unpinned=False)
    after = {p.name: _sha(p.read_bytes()) for p in watched}
    assert before == after, "retail source changed during the run"
    assert doc["source_unchanged"] is True
    assert code == 0 and doc["diagnostics"] == []
    assert all(v["pin_match"] for v in doc["pins"].values())
    assert all(v["pin_match"] for v in doc["archives"].values())
    assert doc["mappings"] == [] and doc["playable"] is False and doc["events_emitted"] == 0

    lits = {(l["file"], l["block_start"]): l for l in doc["literals"]}
    walldef = lits[("GAME.OVR", 0x2F6AB)]
    assert walldef["owner"]["status"] == "layout-unique"
    assert walldef["owner"]["owner"] == 0x2EEF4
    assert walldef["sweep_reach"]["reach_block_start"] == 12
    assert walldef["sweep_reach"]["prologues"] == 33
    assert walldef["near_callers"] == [] and walldef["far_callers"] == []
    assert walldef["pointer_models"]["zero-base"]["zero-base@length-byte"] == []
    assert walldef["pointer_models"]["zero-base"]["zero-base@text"] == []
    assert walldef["pointer_models"]["overlay-group"]["covering-group"] == "uncovered"

    x8 = lits[("GAME.OVR", 0x32255)]
    assert x8["owner"]["status"] == "no-layout-match"
    assert x8["sweep_reach"]["reach_block_start"] == 0
    assert x8["sweep_reach"]["decode_error_before_block"] == 33

    start = lits[("START.EXE", 0x723A)]
    assert start["owner"]["status"] == "layout-unique" and start["owner"]["owner"] == 0x7180
    assert len(start["near_callers"]) == 4
    assert start["pointer_models"]["start-cs-resident"]["status"] == "not-in-cs-segment"
    assert start["pointer_models"]["start-cs-resident"]["cs_base_file_offset"] == 0xF920

    strides = doc["stride_candidates"]
    assert strides["GAME.OVR"]["count"] == 19
    assert strides["GAME.OVR"]["classes"] == {
        "inside-owner-range-not-an-instruction-start": 6, "outside-owner-range": 13}
    assert strides["START.EXE"]["count"] == 0
    assert doc["answer"] == "not-established"
