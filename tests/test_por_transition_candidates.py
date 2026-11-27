"""Tests for tools/por_transition_candidates.py (T12.6a census; T12.6c global ids, ties, probes).
Status under test: playable: false, accepted: false, runtime_verified: false.

Synthetic ECL and GEO DAX archives are built in memory (writers in the shape of
tests/test_por_ecl_var_refs.py). The real-install test runs only when OPENUA_POR_INSTALL names a
PoR install folder, and it is skipped otherwise.
"""
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_transition_candidates as T  # noqa: E402


# ---- synthetic writers (test-only) ------------------------------------------

def rle_literal(data: bytes) -> bytes:
    """Literal-only signed-byte RLE: control = run - 1 (< 0x80), then the bytes."""
    out = bytearray()
    for i in range(0, len(data), 128):
        chunk = data[i:i + 128]
        out += bytes([len(chunk) - 1]) + chunk
    return bytes(out)


def make_dax(blocks: list[tuple[int, bytes]]) -> bytes:
    """blocks: (block id, raw bytes). Returns a DAX with a TOC of 9-byte entries."""
    comps = [rle_literal(raw) for _bid, raw in blocks]
    toc = bytearray(struct.pack("<H", 9 * len(blocks)))
    offset = 0
    for (bid, raw), comp in zip(blocks, comps):
        toc += bytes([bid]) + struct.pack("<IHH", offset, len(raw), len(comp))
        offset += len(comp)
    return bytes(toc) + b"".join(comps)


def ecl_block(body: bytes) -> bytes:
    header = struct.pack("<H", 0x1388)
    for _ in range(5):
        header += struct.pack("<HH", 0x0101, 0x9000)
    assert len(header) == E.ECL_HEADER_LEN
    return header + body


def geo_block(plane2: dict | None = None) -> bytes:
    planes = [bytearray(256) for _ in range(4)]
    for i, v in (plane2 or {}).items():
        planes[2][i] = v
    return struct.pack("<H", 1024) + b"".join(bytes(p) for p in planes)


def lit8(v: int) -> bytes:
    return bytes([0x00, v & 0xFF])


def addr(word: int) -> bytes:
    return bytes([0x01, word & 0xFF, (word >> 8) & 0xFF])


def str80(payload: bytes) -> bytes:
    return bytes([0x80, len(payload)]) + payload


def load_geo(block: int) -> bytes:
    return bytes([0x21]) + lit8(block) + lit8(2) + lit8(255)


def newecl(block: int) -> bytes:
    return bytes([0x20]) + lit8(block)


def save_to(value: int, word: int) -> bytes:
    return bytes([0x09]) + lit8(value) + addr(word)


def printclear(text_bits: bytes) -> bytes:
    return bytes([0x12]) + str80(text_bits)


ABCD = (1 << 18 | 2 << 12 | 3 << 6 | 4).to_bytes(3, "big")   # 6-bit values 1..4 -> "ABCD"
EXIT = bytes([0x00])


def install(tmp_path: Path, ecl: dict, geo: dict) -> Path:
    """ecl/geo: area -> list of (block id, raw bytes)."""
    root = tmp_path / "POOLRAD"
    root.mkdir(parents=True)
    for area, blocks in ecl.items():
        (root / ("ECL%d.DAX" % area)).write_bytes(make_dax(blocks))
    for area, blocks in geo.items():
        (root / ("GEO%d.DAX" % area)).write_bytes(make_dax(blocks))
    return root


def run_of(tmp_path, ecl, geo):
    return T.run(install(tmp_path, ecl, geo))


def cands(doc, kind=None):
    return [c for c in doc["candidates"] if kind is None or c["type"] == kind]


# ---- pure helpers ------------------------------------------------------------

def test_operand_helpers_on_a_save_instruction():
    walk, _edges, _stop = E.walk_block(ecl_block(save_to(5, 0xC04D) + EXIT), "spec-menus")
    save = walk[0]
    assert save.mnemonic == "SAVE"
    assert T.literal_value(save.operands[0]) == 5
    assert T.literal_value(save.operands[1]) is None
    assert T.address_word(save.operands[1]) == 0xC04D
    view = T.operand_view("op2", save.operands[1])
    assert view["kind"] == "memory-ref-3byte"
    assert view["value"] == 0xC04D


def test_observed_text_prefix_match():
    m = T._observed_text_match("GUARDS RUN TO INTERCEPT YOU.  MORE TEXT")
    assert m["observed_id"] == 141
    assert T._observed_text_match("UNRELATED") is None
    assert T._observed_text_match(None) is None


def test_gateway_text_is_reference_only_not_a_candidate_label():
    assert T._observed_text_match("YOU ARE BY THE GATEWAY TO THE UNSETTLED AREAS. THE CITY WATCH") is None
    assert T._observed_text_match("GUARDS RUN TO INTERCEPT YOU.")["observed_id"] == 141


def test_plane2_trigger_is_always_unknown():
    assert T.plane2_trigger()["status"] == "unknown"


def test_check_outdir_refuses_outside_data(tmp_path):
    inst = tmp_path / "inst"
    inst.mkdir()
    with pytest.raises(T.ToolError):
        T.check_outdir(inst, tmp_path / "not-data" / "out")


def test_check_outdir_accepts_data_folder(tmp_path):
    inst = tmp_path / "inst"
    inst.mkdir()
    out = T.check_outdir(inst, tmp_path / "data" / "work" / "x")
    assert out.name == "x"


# ---- candidate detection -----------------------------------------------------

def test_block_change_to_existing_geo_is_a_transition(tmp_path):
    doc = run_of(tmp_path,
                 ecl={2: [(20, ecl_block(load_geo(9) + EXIT))]},
                 geo={2: [(9, geo_block()), (20, geo_block())]})
    (c,) = cands(doc, "load-geo")
    assert c["destination"]["status"] == "exists"
    assert c["destination"]["pattern"] == "block-load"
    assert c["destination"]["block_id"] == 9
    assert c["destination"]["same_block"] is False
    assert T.dest_ok(c) is True
    assert doc["shortlist"][0]["destination"]["geo"] == "GEO2/9"


def test_absent_geo_destination_is_not_a_transition(tmp_path):
    doc = run_of(tmp_path,
                 ecl={2: [(20, ecl_block(load_geo(7) + EXIT))]},
                 geo={2: [(20, geo_block())]})
    (c,) = cands(doc, "load-geo")
    assert c["destination"]["status"] == "absent"
    assert T.dest_ok(c) is False


def test_self_load_is_not_an_area_change(tmp_path):
    doc = run_of(tmp_path,
                 ecl={2: [(20, ecl_block(load_geo(20) + EXIT))]},
                 geo={2: [(20, geo_block())]})
    (c,) = cands(doc, "load-geo")
    assert c["destination"]["same_block"] is True
    assert T.dest_ok(c) is False
    assert doc["shortlist"] == []
    assert doc["shortlist_shortfall"]["got"] == 0


def test_variable_block_id_is_not_static(tmp_path):
    body = bytes([0x21]) + addr(0x6E79) + lit8(2) + lit8(255) + EXIT
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(body))]}, geo={2: [(20, geo_block())]})
    (c,) = cands(doc, "load-geo")
    assert c["destination"]["status"] == "variable-block-id"
    assert T.dest_ok(c) is False


def test_newecl_same_archive_target(tmp_path):
    doc = run_of(tmp_path,
                 ecl={2: [(9, ecl_block(newecl(20) + EXIT)), (20, ecl_block(EXIT))]},
                 geo={2: [(9, geo_block()), (20, geo_block())]})
    (c,) = cands(doc, "new-ecl")
    assert c["destination"]["ecl"]["status"] == "exists"
    assert c["destination"]["ecl"]["same_archive"]["archive"] == "ECL2.DAX"


def test_party_write_near_load_gives_landing(tmp_path):
    body = load_geo(9) + save_to(5, 0xC04D) + EXIT
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(body))]},
                 geo={2: [(9, geo_block()), (20, geo_block())]})
    (c,) = cands(doc, "load-geo")
    assert c["landing"]["facing"] == 5
    assert c["landing"]["evidence"] == "static-candidate"
    assert c["position_writes_nearby"][0]["field"] == "facing"
    assert c["position_writes_nearby"][0]["direction"] == "unverified"
    pos = cands(doc, "position-set")
    assert len(pos) == 1 and pos[0]["field"] == "facing"


def test_nearest_text_is_candidate_codec(tmp_path):
    body = printclear(ABCD) + load_geo(9) + EXIT
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(body))]},
                 geo={2: [(9, geo_block()), (20, geo_block())]})
    (c,) = cands(doc, "load-geo")
    assert c["nearest_text"]["candidate_text"] == "ABCD"
    assert c["nearest_text"]["observed_match"] is None
    assert c["evidence"]["nearest_text"] == "static"


def test_source_geo_status_and_plane2_unknown(tmp_path):
    plane2 = {0: 128, 1: 0}
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(load_geo(9) + EXIT))]},
                 geo={2: [(9, geo_block(plane2)), (20, geo_block(plane2))]})
    (c,) = cands(doc, "load-geo")
    assert c["source_geo"]["status"] == "bound"
    assert c["source_geo"]["plane2_nonzero"] == 1
    assert c["plane2_trigger"]["status"] == "unknown"


def test_shortlist_shortfall_is_reported(tmp_path):
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(load_geo(9) + EXIT))]},
                 geo={2: [(9, geo_block()), (20, geo_block())]})
    assert len(doc["shortlist"]) == 1
    assert doc["shortlist_shortfall"] == {"wanted": 5, "got": 1,
                                          "why": doc["shortlist_shortfall"]["why"]}


def test_start_exit_probe_from_start_map(tmp_path):
    # GEO2/20 cell (15,4): plane 0 low nibble = E slot 11, plane 3 bits 2-3 = E door 1, so the
    # east map edge is a door-1 exit reachable from the start cell.
    cell = 4 * 16 + 15
    raw = bytearray(geo_block())
    raw[2 + cell] = 0x0B
    raw[2 + 3 * 256 + cell] = 1 << 2
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(EXIT))]}, geo={2: [(20, bytes(raw))]})
    ex = doc["start_exits"]
    assert any(e["x"] == 15 and e["y"] == 4 and e["facing"] == "E" and e["door"] == 1
               for e in ex)


def test_output_is_deterministic(tmp_path):
    args = dict(ecl={2: [(20, ecl_block(load_geo(9) + save_to(1, 0xC04B) + EXIT))]},
                geo={2: [(9, geo_block()), (20, geo_block())]})
    a = json.dumps(run_of(tmp_path / "a", **args), sort_keys=True)
    b = json.dumps(run_of(tmp_path / "b", **args), sort_keys=True)
    assert a == b


def test_markdown_states_status(tmp_path):
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(EXIT))]}, geo={2: [(20, geo_block())]})
    md = T.render_md(doc)
    assert "Status: candidate-census" in md
    assert "playable: false" in md
    assert "## Shortlist" in md


def test_ambiguous_block_id_geo_is_not_bound(tmp_path):
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(load_geo(9) + EXIT))]},
                 geo={2: [(9, geo_block()), (9, geo_block()), (20, geo_block())]})
    (c,) = cands(doc, "load-geo")
    assert c["destination"]["status"] == "ambiguous-block-id"
    assert T.dest_ok(c) is False


def newecl_block_zero(tmp_path):
    return run_of(tmp_path,
                  ecl={2: [(20, ecl_block(newecl(0) + EXIT))], 3: [(0, ecl_block(EXIT))]},
                  geo={2: [(20, geo_block())], 3: [(0, geo_block())]})


def test_newecl_block_zero_is_a_real_target_not_a_sentinel(tmp_path):
    # Live observation (docs/por-transition-live.md): block id 0 is a real block (area 3).
    doc = newecl_block_zero(tmp_path)
    (c,) = cands(doc, "new-ecl")
    assert c["destination"]["ecl"]["status"] == "exists-cross-archive"
    assert c["destination"]["ecl"]["area_of"] == 3
    assert c["destination"]["ecl"]["block_id"] == 0
    reasons = [f["why"] for f in doc["static_graph"]["frontier"]]
    assert not any("sentinel" in r for r in reasons)
    assert doc["static_graph"]["reached"]["3/0"] == 1


def test_newecl_sentinel_255_is_not_looked_up(tmp_path):
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(newecl(255) + EXIT))]},
                 geo={2: [(20, geo_block())]})
    (c,) = cands(doc, "new-ecl")
    assert c["destination"]["ecl"]["status"] == "sentinel"
    assert any("sentinel 255" in f["why"] for f in doc["static_graph"]["frontier"])


def test_newecl_cross_archive_unique_id_is_followed_as_hypothesis(tmp_path):
    doc = run_of(tmp_path,
                 ecl={2: [(20, ecl_block(newecl(29) + EXIT))],
                      8: [(29, ecl_block(load_geo(32) + EXIT))]},
                 geo={2: [(20, geo_block())], 8: [(29, geo_block()), (32, geo_block())]})
    (c,) = cands(doc, "new-ecl")
    assert c["destination"]["ecl"]["status"] == "exists-cross-archive"
    assert c["destination"]["ecl"]["archive"] == "ECL8.DAX"
    assert doc["static_graph"]["reached"]["8/29"] == 1
    assert doc["static_graph"]["reached_hypothesis"]["8/29"] is True
    assert "HYPOTHESIS" in doc["static_graph"]["rule"]
    assert not any(f["kind"].startswith("new-ecl-cross") for f in doc["static_graph"]["frontier"])


def test_duplicate_global_id_is_refused_not_resolved(tmp_path):
    doc = run_of(tmp_path,
                 ecl={2: [(20, ecl_block(newecl(5) + EXIT))],
                      3: [(5, ecl_block(EXIT))], 4: [(5, ecl_block(EXIT))]},
                 geo={2: [(20, geo_block())]})
    (c,) = cands(doc, "new-ecl")
    assert c["destination"]["ecl"]["status"] == "refused-duplicate"
    assert c["destination"]["ecl"]["archives"] == ["ECL3.DAX", "ECL4.DAX"]
    assert "2/20" in doc["static_graph"]["reached"]
    assert "3/5" not in doc["static_graph"]["reached"]
    assert any(f["kind"] == "new-ecl-refused" for f in doc["static_graph"]["frontier"])
    assert doc["static_id_check"]["ECL"]["each_id_in_exactly_one_archive"] is False
    assert doc["static_id_check"]["static_fact_holds"] is False


def test_static_id_check_holds_for_unique_ids(tmp_path):
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(EXIT))], 3: [(0, ecl_block(EXIT))]},
                 geo={2: [(20, geo_block())], 3: [(0, geo_block())]})
    assert doc["static_id_check"]["static_fact_holds"] is True
    assert doc["static_id_check"]["ECL"]["ids"] == 2


def test_duplicate_global_geo_id_is_refused(tmp_path):
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(load_geo(9) + EXIT))]},
                 geo={2: [(20, geo_block())], 5: [(9, geo_block())], 6: [(9, geo_block())]})
    (c,) = cands(doc, "load-geo")
    assert c["destination"]["status"] == "refused-duplicate"
    assert T.dest_ok(c) is False
    assert any(f["kind"] == "load-geo-refused" for f in doc["static_graph"]["frontier"])


def test_load_geo_to_another_area_is_a_hypothesis_edge(tmp_path):
    doc = run_of(tmp_path,
                 ecl={2: [(20, ecl_block(load_geo(7) + EXIT))], 5: [(7, ecl_block(EXIT))]},
                 geo={2: [(20, geo_block())], 5: [(7, geo_block())]})
    (c,) = cands(doc, "load-geo")
    assert c["destination"]["status"] == "exists-cross-archive"
    assert c["destination"]["target_area"] == 5
    assert T.dest_ok(c) is True
    assert doc["static_graph"]["reached"]["5/7"] == 1
    assert doc["static_graph"]["reached_hypothesis"]["5/7"] is True


# ---- party-word ties -----------------------------------------------------------

def cmp_eq(word: int, value: int) -> bytes:
    return bytes([0x03]) + addr(word) + lit8(value)


def test_facing_tie_under_equal_sense_gives_edges_for_both_readings(tmp_path):
    body = cmp_eq(0xC04B, 15) + cmp_eq(0xC04C, 4) + cmp_eq(0xC04D, 2) + bytes([0x16]) + newecl(9)
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(body + EXIT))], 3: [(9, ecl_block(EXIT))]},
                 geo={2: [(20, geo_block())]})
    (c,) = cands(doc, "new-ecl")
    t = c["tie"]
    assert t["branch_sense"] == "equal"
    assert t["status"] == "cell"
    assert t["label"] == "static-candidate"
    # facing literal 2: byte reading E, index reading S
    got = {(e["x"], e["y"], e["facing"], e["reading"]) for e in t["edges"]}
    assert got == {(15, 4, "E", "byte"), (15, 4, "S", "index")}


def test_not_equal_branch_gives_no_facing_edge(tmp_path):
    body = cmp_eq(0xC04B, 15) + cmp_eq(0xC04C, 4) + cmp_eq(0xC04D, 2) + bytes([0x17]) + newecl(9)
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(body + EXIT))], 3: [(9, ecl_block(EXIT))]},
                 geo={2: [(20, geo_block())]})
    (c,) = cands(doc, "new-ecl")
    assert c["tie"]["branch_sense"] == "not-equal"
    assert c["tie"]["edges"] == []
    assert c["tie"]["status"] == "not-equal-facing"


def test_facing_tie_needs_the_facing_compare_to_govern(tmp_path):
    # the last compare before the instruction reads x, so the facing literal does not govern it
    body = cmp_eq(0xC04D, 2) + cmp_eq(0xC04B, 15) + bytes([0x16]) + newecl(9)
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(body + EXIT))], 3: [(9, ecl_block(EXIT))]},
                 geo={2: [(20, geo_block())]})
    (c,) = cands(doc, "new-ecl")
    assert c["tie"]["edges"] == []
    assert c["tie"]["status"] == "partial"


def test_observed_live_pairs_are_exact_and_only_two(tmp_path):
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(newecl(0) + EXIT))], 3: [(0, ecl_block(EXIT))]},
                 geo={2: [(20, geo_block())], 3: [(0, geo_block())]})
    pairs = doc["observed_live_transitions"]
    assert len(pairs) == 2
    assert pairs[0]["from"] == {"area": 2, "block_id": 20, "x": 15, "y": 4, "facing": "E"}
    assert pairs[1]["from"] == {"area": 3, "block_id": 0, "x": 0, "y": 4, "facing": "W"}
    # the instruction that ran is not observed
    (c,) = cands(doc, "new-ecl")
    assert c["evidence"]["transition_observed"] == "unknown"


# ---- routes inside one map -----------------------------------------------------

WALL = {"N": (1, 0), "E": (1, 0), "S": (1, 0), "W": (1, 0)}


def encode_geo(cells: dict, plane2: dict | None = None) -> bytes:
    """cells: (x, y) -> {dir: (slot, door)}; unlisted cells are solid walls; plane2: (x, y) -> value.
    Inverse of por_map.decode_gen1_geo (the Gen1 packing used by the tool)."""
    planes = [bytearray(256) for _ in range(4)]
    for y in range(16):
        for x in range(16):
            e = cells.get((x, y), WALL)
            i = y * 16 + x
            planes[0][i] = (e["N"][0] << 4) | (e["E"][0] & 15)
            planes[1][i] = (e["S"][0] << 4) | (e["W"][0] & 15)
            planes[2][i] = (plane2 or {}).get((x, y), 0)
            planes[3][i] = ((e["N"][1] & 3) | ((e["E"][1] & 3) << 2)
                            | ((e["S"][1] & 3) << 4) | ((e["W"][1] & 3) << 6))
    return struct.pack("<H", 1024) + b"".join(bytes(p) for p in planes)


def corridor_cells(extra: dict | None = None) -> dict:
    """Row 4: cells (0..3, 4) joined east-west; (0,4) W is the door-1 gateway."""
    cells = {}
    for x in range(4):
        cells[(x, 4)] = {"N": (1, 0), "E": (0, 0) if x < 3 else (1, 0),
                         "S": (1, 0), "W": (0, 0) if x > 0 else (1, 1)}
    cells.update(extra or {})
    return cells


def cells_of(raw: bytes) -> list[dict]:
    return T.pm.decode_gen1_geo(raw)


def test_event_cells_are_walked_onto_with_the_nearest_arrival():
    cells = cells_of(encode_geo(corridor_cells(), plane2={(2, 4): 26, (0, 4): 25}))
    found = T.route_search(cells, (0, 4, 2))
    ev = {(e["x"], e["y"]): e for e in found["events"]}
    assert (0, 4) not in ev                  # the arrival cell is not probed as an event
    assert ev[(2, 4)]["keys"] == ["up", "up"] and ev[(2, 4)]["plane2"] == 26
    assert ev[(2, 4)]["facing"] == "E"


def test_probe_kinds_are_events_then_bumps(tmp_path):
    start = {(15, 4): {"N": (1, 0), "E": (11, 1), "S": (1, 0), "W": (0, 0)}}
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(EXIT))], 3: [(0, ecl_block(EXIT))]},
                 geo={2: [(20, encode_geo(start))],
                      3: [(0, encode_geo(corridor_cells(), plane2={(2, 4): 26}))]})
    kinds = [pr["kind"] for pr in doc["next_live_probes"]["probes"]]
    assert kinds[0] == "event" and kinds.count("bump") >= 1
    ev = [pr for pr in doc["next_live_probes"]["probes"] if pr["kind"] == "event"][0]
    assert ev["exit"]["x"] == 2 and ev["what_the_probe_tests"].startswith("walks onto a cell with plane-2")


def test_route_search_keys_exit_and_bump_on_a_corridor():
    cells = cells_of(encode_geo(corridor_cells()))
    found = T.route_search(cells, (0, 4, 2))
    assert found["reached_cells"] == 4
    exits = [(e["x"], e["y"], e["facing"], e["keys"]) for e in found["exits"]]
    assert exits == [(0, 4, "W", ["left", "left", "up"])]
    assert found["exits"][0]["edge"].startswith("door-1")
    bumps = {(b["x"], b["y"], b["facing"]): b["keys"] for b in found["bumps"]}
    assert bumps[(3, 4, "E")] == ["up", "up", "up", "up"]
    assert all(b["map_edge"] is False for b in found["bumps"] if (b["x"], b["y"]) == (3, 4))


def test_route_search_records_door1_crossed_on_the_path():
    cells = cells_of(encode_geo(corridor_cells({(1, 4): {"N": (1, 0), "E": (3, 1),
                                                       "S": (1, 0), "W": (0, 0)}})))
    found = T.route_search(cells, (0, 4, 2))
    bump = [b for b in found["bumps"] if (b["x"], b["y"], b["facing"]) == (3, 4, "E")]
    assert bump and bump[0]["doors_on_path"] == [
        {"from": "(1,4) E", "edge": "door-1 (secret/auto door; passable by the rule)"}]


def test_route_search_does_not_cross_door2_or_walls():
    cells = cells_of(encode_geo(corridor_cells({(1, 4): {"N": (1, 0), "E": (3, 2),
                                                       "S": (1, 0), "W": (0, 0)}})))
    found = T.route_search(cells, (0, 4, 2))
    assert found["reached_cells"] == 2          # (0,4) and (1,4); the door-2 edge is blocked
    assert any(b["x"] == 1 and b["facing"] == "E" and b["edge"].startswith("blocked: slot 3 door 2")
               for b in found["bumps"])


def test_turn_left_order_is_w_s_e_n():
    # Start at (5,5) facing W, every edge a wall. Each bump key sequence shows the facing reached
    # by 'left' turns: one left from W is S, two is E, three is N (W->S->E->N).
    cells = cells_of(encode_geo({}))
    found = T.route_search(cells, (5, 5, 6))
    bumps = {b["facing"]: b["keys"] for b in found["bumps"] if (b["x"], b["y"]) == (5, 5)}
    assert bumps["W"] == ["up"]
    assert bumps["E"] == ["left", "left", "up"]
    assert bumps["N"] == ["left", "left", "left", "up"]


def test_gateway_probe_prefix_and_bump_probes_from_run(tmp_path):
    # GEO2/20: the start cell (15,4) E is the door-1 gateway, as in the live observation.
    start = {(15, 4): {"N": (1, 0), "E": (11, 1), "S": (1, 0), "W": (0, 0)}}
    gate = corridor_cells()
    doc = run_of(tmp_path,
                 ecl={2: [(20, ecl_block(EXIT))], 3: [(0, ecl_block(EXIT))]},
                 geo={2: [(20, encode_geo(start))], 3: [(0, encode_geo(gate))]})
    p = doc["next_live_probes"]
    assert p["prefix_keys"] == ["left", "left", "up"]
    assert p["arrival"]["observed_live"] is True
    assert p["passable_exits_besides_gateway"] == 0
    assert p["bump_tests_available"] >= 1
    assert p["probes"] and all(pr["observed_live"] is False for pr in p["probes"])
    assert all(pr["keys_from_save"][:3] == ["left", "left", "up"] for pr in p["probes"])
    assert all(pr["predicted_destination"] is None for pr in p["probes"])


def _predict_run(tmp_path, branch: int):
    gate = corridor_cells()
    body = cmp_eq(0xC04B, 3) + cmp_eq(0xC04C, 4) + cmp_eq(0xC04D, 2) + bytes([branch]) + newecl(9)
    return run_of(tmp_path,
                  ecl={2: [(20, ecl_block(EXIT))], 3: [(0, ecl_block(body + EXIT)), (9, ecl_block(EXIT))]},
                  geo={2: [(20, encode_geo({(15, 4): {"N": (1, 0), "E": (11, 1), "S": (1, 0),
                                                      "W": (0, 0)}}))],
                       3: [(0, encode_geo(gate))]})


def test_equal_sense_tie_predicts_the_matching_bump(tmp_path):
    # ECL3/0 runs NEWECL 9 when facing == E (2) at (3,4): that is the east bump of the corridor.
    p = _predict_run(tmp_path, 0x16)["next_live_probes"]
    hit = [pr for pr in p["probes"] if (pr["exit"]["x"], pr["exit"]["y"], pr["exit"]["facing"]) == (3, 4, "E")]
    assert hit and hit[0]["predicted_destination"]["block"] == "ECL3/9"
    assert hit[0]["prediction_basis"].startswith("static-candidate")


def test_not_equal_sense_tie_predicts_nothing(tmp_path):
    p = _predict_run(tmp_path, 0x17)["next_live_probes"]
    assert all(pr["predicted_destination"] is None for pr in p["probes"])


def test_markdown_has_probe_and_id_sections(tmp_path):
    doc = run_of(tmp_path, ecl={2: [(20, ecl_block(newecl(0) + EXIT))], 3: [(0, ecl_block(EXIT))]},
                 geo={2: [(20, geo_block())], 3: [(0, geo_block())]})
    md = T.render_md(doc)
    assert "## Static id check" in md
    assert "## Next live probes" in md
    assert "## Per-block edges" in md
    assert "Observed live (exact pairs only)" in md


# ---- real install (skipped without OPENUA_POR_INSTALL) -----------------------

REAL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not REAL, reason="OPENUA_POR_INSTALL not set")
def test_real_install_census_counts():
    doc = T.run(Path(REAL))
    assert doc["playable"] is False
    s = doc["summary"]
    assert s["candidates_total"] == 282
    assert s["by_type"] == {"load-geo": 42, "new-ecl": 68, "position-set": 172}
    assert len(doc["shortlist"]) == 4
    assert doc["shortlist_shortfall"]["got"] == 4
    assert doc["shortlist"][0]["block_id"] == 29
    assert len(doc["start_exits"]) == 1


@pytest.mark.skipif(not REAL, reason="OPENUA_POR_INSTALL not set")
def test_real_install_global_ids_ties_and_probes():
    doc = T.run(Path(REAL))
    # static fact (docs/por-transition-live.md): each ECL and GEO id in exactly one archive
    assert doc["static_id_check"]["static_fact_holds"] is True
    assert doc["static_id_check"]["ECL"]["ids"] == 29 and doc["static_id_check"]["ECL"]["max_id"] == 29
    assert doc["static_id_check"]["GEO"]["ids"] == 29 and doc["static_id_check"]["GEO"]["max_id"] == 32
    # ECL2/20 NEWECL 0 (0x005F): equal-sense facing E under the index reading; no cell bound
    cands = {c["id"]: c for c in doc["candidates"]}
    t = cands["ECL2.DAX#2/20@0x005F"]["tie"]
    assert t["status"] == "facing-only" and t["branch_sense"] == "equal"
    assert t["facing_index_reading"] == "E" and t["edges"] == []
    # NEWECL 29 (0x006A) runs when facing is not E (index reading)
    assert cands["ECL2.DAX#2/20@0x006A"]["tie"]["status"] == "not-equal-facing"
    # block 0 is followed to ECL3/0 (hypothesis); the reverse NEWECL 20 is in ECL3/0 (0x0064)
    assert doc["static_graph"]["reached"]["3/0"] == 1
    assert doc["static_graph"]["reached_hypothesis"]["3/0"] is True
    assert cands["ECL3.DAX#0/0@0x0064"]["destination"]["ecl"]["status"] == "exists-cross-archive"
    # the arrival region of GEO3/0 has no passable exit besides the gateway: bump tests only
    p = doc["next_live_probes"]
    assert p["reached_cells"] == 223
    assert p["passable_exits_besides_gateway"] == 0
    assert len(p["probes"]) == 8
    kinds = [pr["kind"] for pr in p["probes"]]
    assert kinds == ["event"] * 4 + ["bump"] * 4
    assert p["event_cells_reached"] == 91 and p["bump_tests_available"] == 89
    assert all(pr["predicted_destination"] is None for pr in p["probes"])
    assert [pr["rank"] for pr in p["probes"]] == list(range(1, 9))
