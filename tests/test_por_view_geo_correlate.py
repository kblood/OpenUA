"""Tests for tools/por_view_geo_correlate.py (first-person view vs GEO geometry).

All fixtures are synthetic: a GEO block with known slot nibbles, a DAX container
around it, and an explore directory (views.jsonl + explore.json) written to
pytest's tmp_path. No retail data is read and no process is spawned.

These pin the geometry tuple (forward / left / right mapping, grid edge 'X',
observed-open passability, locked and unobserved stops), the grouping and the
determinism flag, the tile ids, the slot-effect table, minimal pairs, the holdout
count and the refusals. They do not prove that any GEO slot is a wall.
"""
import base64
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))
import por_view_geo_correlate as pvg  # noqa: E402
import por_view_tiles as pvt  # noqa: E402

GEO_REF = "GEO2.DAX/20"
DELTAS = [{"facing": 0, "name": "N", "dx": 0, "dy": -1},
          {"facing": 2, "name": "E", "dx": 1, "dy": 0},
          {"facing": 4, "name": "S", "dx": 0, "dy": 1},
          {"facing": 6, "name": "W", "dx": -1, "dy": 0}]


# ---- synthetic writers (test-only) -------------------------------------------

def rle_encode(data: bytes) -> bytes:
    """Signed-byte RLE: literal runs (control n-1, n <= 128) and repeat runs
    (control 256-n, n <= 128) for runs of three or more."""
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        run = 1
        while i + run < n and data[i + run] == data[i] and run < 128:
            run += 1
        if run >= 3:
            out += bytes((256 - run, data[i]))
            i += run
            continue
        j = i
        while j < n and j - i < 128 and not (j + 2 < n and data[j] == data[j + 1] == data[j + 2]):
            j += 1
        out += bytes((j - i - 1,)) + data[i:j]
        i = j
    return bytes(out)


def make_dax(blocks) -> bytes:
    toc = bytearray()
    body = bytearray()
    off = 0
    for bid, raw in blocks:
        comp = rle_encode(raw)
        toc += struct.pack("<BIHH", bid, off, len(raw), len(comp))
        body += comp
        off += len(comp)
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(body)


def cell(N=0, E=0, S=0, W=0):
    return {"N": N, "E": E, "S": S, "W": W}


def make_slots(over=None):
    """All 256 cells zero, then `over` ({(x, y): cell(...)}) applied."""
    slots = {(x, y): cell() for y in range(16) for x in range(16)}
    for xy, vals in (over or {}).items():
        slots[xy].update(vals)
    return slots


def make_geo_raw(slots) -> bytes:
    """1026-byte Gen1 block: size 1024, plane0 = N<<4|E, plane1 = S<<4|W, planes 2-3 zero."""
    p0 = bytearray(256)
    p1 = bytearray(256)
    for y in range(16):
        for x in range(16):
            s = slots[(x, y)]
            i = y * 16 + x
            p0[i] = (s["N"] << 4) | s["E"]
            p1[i] = (s["S"] << 4) | s["W"]
    return struct.pack("<H", 1024) + bytes(p0) + bytes(p1) + bytes(256) + bytes(256)


def view_bytes(cells=None) -> bytes:
    """88x88 EGA indices. Cell (cx, cy) gets pattern k = cells.get((cx,cy), 0); distinct k
    give distinct 8x8 patterns (k 0..10)."""
    cells = cells or {}
    out = bytearray(88 * 88)
    for cy in range(11):
        for cx in range(11):
            k = cells.get((cx, cy), 0)
            for r in range(8):
                for c in range(8):
                    out[(cy * 8 + r) * 88 + cx * 8 + c] = (k * 5 + r * 3 + c * 7) & 15
    return bytes(out)


def record(seq, x, y, f, cells=None, block=GEO_REF, sha=None):
    raw = view_bytes(cells)
    return {"seq": seq, "x": x, "y": y, "facing": f, "geo_block": block,
            "view_b64": base64.b64encode(zlib.compress(raw)).decode("ascii"),
            "view_sha256": sha or hashlib.sha256(raw).hexdigest()}


def write_dataset(root: Path, records, *, slots=None, edges=(), locked=(), deltas=None,
                  area_block=GEO_REF, area_sha=None, status="complete", raw_lines=None):
    """Writes install/GEO2.DAX (block 20) and explore/{views.jsonl,explore.json}."""
    install = root / "install"
    install.mkdir()
    slots = slots if slots is not None else make_slots()
    raw = make_geo_raw(slots)
    (install / "GEO2.DAX").write_bytes(make_dax([(20, raw)]))
    explore = root / "explore"
    explore.mkdir()
    body_sha = hashlib.sha256(raw[2:]).hexdigest()
    ex = {"status": status,
          "measured_deltas": DELTAS if deltas is None else deltas,
          "edges": [list(e) for e in edges],
          "locked_doors": [list(d) for d in locked],
          "area": {"block": area_block, "block_sha256": area_sha or body_sha}}
    (explore / "explore.json").write_text(json.dumps(ex), encoding="utf-8")
    if raw_lines is None:
        raw_lines = [json.dumps(r) for r in records]
    (explore / "views.jsonl").write_text("\n".join(raw_lines) + "\n", encoding="utf-8")
    return explore, install


def walk(slots, edges, locked, x, y, f):
    return pvg.walk_geometry(slots, {(e[0], e[1], e[2]): e[3] for e in edges},
                             frozenset(locked), x, y, f)


def run_main(argv, capsys):
    code = pvg.main(argv)
    out, err = capsys.readouterr()
    return code, out, err


# ---- geometry tuple ------------------------------------------------------------

@pytest.mark.parametrize("facing, expected", [
    (0, "142"),   # N: forward N=1, left W=4, right E=2
    (2, "213"),   # E: forward E=2, left N=1, right S=3
    (4, "324"),   # S: forward S=3, left E=2, right W=4
    (6, "431"),   # W: forward W=4, left S=3, right N=1
])
def test_tuple_forward_left_right_per_facing(facing, expected):
    slots = make_slots({(5, 5): cell(N=1, E=2, S=3, W=4)})
    g = walk(slots, [], [], 5, 5, facing)
    assert g.key == f"{expected} stop=0"
    assert g.stop == 0
    assert g.stop_status == "unobserved"
    assert g.stop_locked is False
    assert g.stop_outside is False


def test_left_right_names_follow_the_compass_rotation():
    assert pvg.LEFT_OF == {0: 6, 2: 0, 4: 2, 6: 4}      # left of N is W, E is N, S is E, W is S
    assert pvg.RIGHT_OF == {0: 2, 2: 4, 4: 6, 6: 0}     # right of N is E, E is S, S is W, W is N


def test_grid_edge_counts_as_outside_slot_x():
    slots = make_slots()
    g = walk(slots, [], [], 0, 0, 0)          # north row, facing N: c_1 is off the grid
    assert g.triples == (("0", "0", "0"), ("X", "X", "X"))
    assert g.stop == 1 and g.stop_outside is True and g.stop_status == "unobserved"
    g = walk(slots, [], [], 15, 15, 2)        # east column, facing E
    assert g.triples == (("0", "0", "0"), ("X", "X", "X")) and g.stop == 1
    g = walk(slots, [], [], 0, 3, 6)          # west column, facing W
    assert g.triples[1] == ("X", "X", "X") and g.stop == 1


def test_observed_open_edge_is_passable_and_blocked_stop_is_tagged():
    slots = make_slots({(5, 5): cell(E=3), (7, 5): cell(E=0xA)})
    g = walk(slots, [(5, 5, 2, "open"), (7, 5, 2, "blocked")], [], 5, 5, 2)
    assert g.triples == (("3", "0", "0"), ("0", "0", "0"), ("a", "0", "0"))
    assert g.stop == 2 and g.stop_status == "blocked" and g.stop_locked is False
    # Without the open observation the slot-3 edge stops the walk at distance 0.
    g = walk(slots, [], [], 5, 5, 2)
    assert g.stop == 0 and g.stop_status == "unobserved"


def test_locked_door_stop_is_flagged():
    slots = make_slots({(5, 5): cell(E=0), (7, 5): cell(E=0xA)})
    g = walk(slots, [(7, 5, 2, "blocked")], [(7, 5, 2)], 5, 5, 2)
    assert g.stop == 2 and g.stop_status == "blocked" and g.stop_locked is True


def test_unobserved_stop_at_distance_two():
    slots = make_slots({(7, 5): cell(E=0xA)})
    g = walk(slots, [], [], 5, 5, 2)
    assert g.stop == 2 and g.stop_status == "unobserved" and g.stop_locked is False


def test_no_stop_gives_four_entries_and_none():
    g = walk(make_slots(), [], [], 5, 5, 4)
    assert len(g.triples) == 4 and g.stop is None and g.stop_status is None
    assert g.key == "000,000,000,000 stop=none"
    assert g.stop_key == ("none", "none")


# ---- pipeline: grouping, determinism, passability conflicts -------------------

def test_grouping_flags_nondeterministic_group_and_counts_conflicts(tmp_path):
    recs = [record(1, 2, 2, 2),                       # all-zero walk, facing E
            record(2, 9, 9, 2),                       # same tuple, same view bytes
            record(3, 9, 9, 4, cells={(0, 0): 3}),    # same tuple, different view bytes
            record(4, 5, 5, 2),                       # stop at 0 on E=e
            record(5, 6, 6, 2)]                       # same tuple, same view bytes as seq 4
    slots = make_slots({(5, 5): cell(E=0xE), (6, 6): cell(E=0xE)})
    # Edge (2,2,E) observed blocked while its slot is 0: passable by definition, a conflict.
    explore, install = write_dataset(tmp_path, recs, slots=slots, edges=[(2, 2, 2, "blocked")])
    rep = pvg.correlate(explore, install)
    groups = {g["tuple"]: g for g in rep["tuple_groups"]}
    zero = groups["000,000,000,000 stop=none"]
    assert zero["views"] == 3 and zero["seqs"] == [1, 2, 3]
    assert zero["distinct_view_sha256"] == 2 and zero["deterministic"] is False
    det = groups["e00 stop=0"]
    assert det["seqs"] == [4, 5] and det["distinct_view_sha256"] == 1 and det["deterministic"] is True
    c = rep["counts"]
    assert c["tuple_groups"] == 2 and c["groups_multi_view"] == 2
    assert c["groups_multi_deterministic"] == 1 and c["groups_multi_nondeterministic"] == 1
    assert c["passability_conflicts"]["slot0_observed_blocked"] == 1
    assert c["stop_slot_values"] == ["e"]


def test_tile_ids_follow_first_appearance_in_seq_row_major(tmp_path):
    recs = [record(1, 2, 2, 2, cells={(0, 0): 3, (2, 0): 3, (3, 0): 5}),
            record(2, 2, 2, 4)]
    explore, install = write_dataset(tmp_path, recs)
    rep = pvg.correlate(explore, install)
    v1, v2 = rep["views"]
    assert v1["tile_grid"][0][:6] == ["t1", "t2", "t1", "t3", "t2", "t2"]
    assert v1["tile_grid"][1][0] == "t2"
    assert v2["tile_grid"][0][0] == "t2"
    assert set(rep["tile_ids"]) == {"t1", "t2", "t3"}

    def packed(k):
        return pvt.pack_cell(tuple((k * 5 + r * 3 + c * 7) & 15 for r in range(8) for c in range(8)))

    assert rep["tile_ids"]["t1"] == packed(3).hex()
    assert rep["tile_ids"]["t2"] == packed(0).hex()
    assert rep["tile_ids"]["t3"] == packed(5).hex()


def test_slot_effect_identical_and_varying(tmp_path):
    recs = [record(1, 5, 5, 2),                                   # e at distance 0, grid A
            record(2, 6, 6, 2),                                   # e at distance 0, grid A
            record(3, 2, 2, 2),                                   # 4 at distance 0, grid A
            record(4, 2, 7, 2, cells={(5, 3): 7})]                # 4 at distance 0, grid B
    slots = make_slots({(5, 5): cell(E=0xE), (6, 6): cell(E=0xE),
                        (2, 2): cell(E=4), (2, 7): cell(E=4)})
    explore, install = write_dataset(tmp_path, recs, slots=slots)
    rep = pvg.correlate(explore, install)
    rows = {(r["slot"], r["distance"]): r for r in rep["slot_effect"]}
    e0 = rows[("e", 0)]
    assert e0["views"] == 2 and e0["verdict"] == "identical" and e0["distinct_central_grids"] == 1
    four = rows[("4", 0)]
    assert four["views"] == 2 and four["verdict"] == "varies" and four["distinct_central_grids"] == 2
    assert len(four["id_sets"]) == 2
    assert rep["counts"]["slot_effect_identical_rows"] == 1
    assert rep["counts"]["slot_effect_varying_rows"] == 1


def test_minimal_pairs_single_difference_only(tmp_path):
    # P: stop at distance 1, LEFT_1 = '0'.  Q: same but LEFT_1 = 'e'.  R: LEFT_1 = 'e' and RIGHT_1 = '3'.
    # P-Q differ in LEFT_1 only; Q-R in RIGHT_1 only; P-R in two entries (no pair).
    slots = make_slots({(6, 5): cell(E=0xA, N=0), (10, 9): cell(E=0xA, N=0xE),
                        (3, 2): cell(E=0xA, N=0xE, S=3)})
    recs = [record(1, 5, 5, 2),
            record(2, 9, 9, 2, cells={(2, 3): 7, (4, 4): 9}),
            record(3, 2, 2, 2, cells={(2, 3): 7, (4, 4): 9})]
    explore, install = write_dataset(tmp_path, recs, slots=slots)
    rep = pvg.correlate(explore, install)
    pairs = rep["minimal_pairs"]
    assert len(pairs) == 2
    pq = [p for p in pairs if p["seqs"] == [1, 2]][0]
    assert pq["entry"] == "LEFT_1" and pq["from"] == "0" and pq["to"] == "e"
    assert pq["differing_cells"] == [[2, 3], [4, 4]] and pq["differing_cell_count"] == 2
    qr = [p for p in pairs if p["seqs"] == [2, 3]][0]
    assert qr["entry"] == "RIGHT_1" and qr["from"] == "0" and qr["to"] == "3"
    assert qr["differing_cell_count"] == 0       # same grid, so no cell differs
    assert pairs[0]["differing_cell_count"] <= pairs[1]["differing_cell_count"]


def test_holdout_counts_are_reported(tmp_path):
    recs = [record(1, 5, 5, 2),                       # training, grid A
            record(2, 6, 6, 2),                       # held out, grid A: analog A exists
            record(3, 5, 8, 2, cells={(5, 3): 7}),    # training, grid B
            record(4, 2, 2, 2, cells={(5, 3): 9})]    # held out, grid C: analogs exist, none equal
    slots = make_slots({(5, 5): cell(E=0xE), (6, 6): cell(E=0xE),
                        (5, 8): cell(E=0xE), (2, 2): cell(E=0xE)})
    explore, install = write_dataset(tmp_path, recs, slots=slots)
    rep = pvg.correlate(explore, install, holdout=2)
    h = rep["holdout"]
    assert h["every_nth"] == 2 and h["held_out_views"] == 2 and h["training_views"] == 2
    assert h["held_out_seqs"] == [2, 4]
    assert h["held_out_with_training_analog"] == 2
    assert h["central_grid_matches_an_analog"] == 1
    assert h["central_grid_matches_no_analog"] == 1
    assert h["held_out_without_training_analog"] == 0
    assert rep["counts"]["views_held_out"] == 2


def test_holdout_off_reports_null(tmp_path):
    explore, install = write_dataset(tmp_path, [record(1, 2, 2, 2)])
    assert pvg.correlate(explore, install)["holdout"] is None


# ---- refusals ------------------------------------------------------------------

def test_sha_mismatch_is_refused(tmp_path, capsys):
    recs = [record(1, 2, 2, 2, sha="00" * 32)]
    explore, install = write_dataset(tmp_path, recs)
    code, _, err = run_main([str(explore), "--install", str(install)], capsys)
    assert code == 2 and "view_sha256" in err and "seq 1" in err


def test_mixed_blocks_are_refused(tmp_path, capsys):
    recs = [record(1, 2, 2, 2), record(2, 2, 2, 4, block="GEO2.DAX/21")]
    explore, install = write_dataset(tmp_path, recs)
    code, _, err = run_main([str(explore), "--install", str(install)], capsys)
    assert code == 2 and "mixed GEO blocks" in err


def test_geo_block_sha_mismatch_is_refused(tmp_path, capsys):
    explore, install = write_dataset(tmp_path, [record(1, 2, 2, 2)], area_sha="11" * 32)
    code, _, err = run_main([str(explore), "--install", str(install)], capsys)
    assert code == 2 and "block_sha256" in err


def test_malformed_line_is_refused_with_its_number(tmp_path, capsys):
    good = json.dumps(record(1, 2, 2, 2))
    explore, install = write_dataset(tmp_path, [], raw_lines=[good, "{not json"])
    code, _, err = run_main([str(explore), "--install", str(install)], capsys)
    assert code == 2 and "line 2" in err


def test_missing_explore_file_is_refused(tmp_path, capsys):
    explore, install = write_dataset(tmp_path, [record(1, 2, 2, 2)])
    (explore / "explore.json").unlink()
    code, _, err = run_main([str(explore), "--install", str(install)], capsys)
    assert code == 2 and "explore.json" in err


def test_wrong_measured_delta_is_refused(tmp_path, capsys):
    bad = [dict(DELTAS[0], dy=1)] + DELTAS[1:]
    explore, install = write_dataset(tmp_path, [record(1, 2, 2, 2)], deltas=bad)
    code, _, err = run_main([str(explore), "--install", str(install)], capsys)
    assert code == 2 and "facing 0" in err


def test_holdout_of_one_is_refused(tmp_path, capsys):
    explore, install = write_dataset(tmp_path, [record(1, 2, 2, 2)])
    code, _, err = run_main([str(explore), "--install", str(install), "--holdout", "1"], capsys)
    assert code == 2 and "--holdout" in err


def test_output_inside_install_is_refused(tmp_path, capsys):
    explore, install = write_dataset(tmp_path, [record(1, 2, 2, 2)])
    code, _, err = run_main([str(explore), "--install", str(install),
                             "--out-json", str(install / "x.json")], capsys)
    assert code == 2 and not (install / "x.json").exists()


# ---- outputs -------------------------------------------------------------------

def _argv(explore, install, tmp_path, tag, holdout="0"):
    return [str(explore), "--install", str(install), "--holdout", holdout,
            "--out-json", str(tmp_path / f"{tag}.json"), "--out-md", str(tmp_path / f"{tag}.md")]


def test_outputs_written_with_flags_and_schema(tmp_path, capsys):
    recs = [record(1, 5, 5, 2), record(2, 6, 6, 2), record(3, 2, 2, 2, cells={(5, 3): 7})]
    slots = make_slots({(5, 5): cell(E=0xE), (6, 6): cell(E=0xE), (2, 2): cell(E=0xE)})
    explore, install = write_dataset(tmp_path, recs, slots=slots)
    code, out, _ = run_main(_argv(explore, install, tmp_path, "rep", holdout="2"), capsys)
    assert code == 0
    rep = json.loads((tmp_path / "rep.json").read_text(encoding="utf-8"))
    assert rep["schema"] == "openua.por-view-geo-correlate"
    assert rep["playable"] is False and rep["binds_wall_slot"] is False
    assert rep["status"] == "observation-only"
    assert "not a rule until it predicts held-out views" in rep["statement"]
    md = (tmp_path / "rep.md").read_text(encoding="utf-8")
    for heading in ("## Tuple groups", "## Slot-effect table", "## Minimal pairs", "## Holdout check"):
        assert heading in md
    assert "observation" in md.lower() and "rule" in md.lower()
    assert "por_view_geo_correlate:" in out


def test_output_is_deterministic_and_has_no_absolute_paths(tmp_path, capsys):
    recs = [record(1, 5, 5, 2), record(2, 9, 9, 2, cells={(1, 1): 4}), record(3, 2, 2, 2)]
    slots = make_slots({(5, 5): cell(E=0xE)})
    explore, install = write_dataset(tmp_path, recs, slots=slots)
    assert run_main(_argv(explore, install, tmp_path, "a", holdout="2"), capsys)[0] == 0
    assert run_main(_argv(explore, install, tmp_path, "b", holdout="2"), capsys)[0] == 0
    for ext in ("json", "md"):
        a = (tmp_path / f"a.{ext}").read_bytes()
        b = (tmp_path / f"b.{ext}").read_bytes()
        assert a == b
        assert str(tmp_path).encode() not in a
        assert b"\\\\" not in a
