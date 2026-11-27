"""Tests for tools/gfx_a4_inventory.py (G-ART A4a, static inventory, read only).

Synthetic tests build their own DAX containers, FRUA root files, design folder and
event JSON under tmp_path; no retail data is needed for them. Output is written only
under a folder named data inside tmp_path. The real-install test reads the retail
Pool of Radiance install and SKIPS when it is absent. Nothing here writes to an install.
"""
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_a4_inventory as ga4  # noqa: E402

REAL_POR = Path("G:/Games/Pool of Radiance")
REAL_FRUA = Path("G:/Games/Unlimited Adventures")


def make_dax(blocks):
    """Build a DAX container: u16 TOC size, 9-byte entries, then contiguous block data.

    blocks: list of (block_id, raw_size, payload_bytes).
    """
    toc = bytearray()
    data = bytearray()
    for bid, raw, payload in blocks:
        toc += bytes([bid]) + struct.pack("<I", len(data)) + struct.pack("<H", raw) + struct.pack("<H", len(payload))
        data += payload
    return struct.pack("<H", len(toc)) + bytes(toc) + bytes(data)


def digest_tree(root: Path) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file():
            out[str(p.relative_to(root))] = hashlib.sha256(p.read_bytes()).hexdigest()
    return out


@pytest.fixture
def por_root(tmp_path):
    root = tmp_path / "Pool of Radiance"
    pool = root / "POOLRAD"
    pool.mkdir(parents=True)
    (pool / "PIC1.DAX").write_bytes(make_dax([(0, 10, b"\x01\x02"), (1, 12, b"\x03")]))
    (pool / "PIC2.DAX").write_bytes(make_dax([(5, 8, b"\xaa")]))
    (pool / "CPIC1.DAX").write_bytes(make_dax([(7, 4, b"\x00\x01")]))
    (pool / "8X8D1.DAX").write_bytes(make_dax([(9, 6, b"\x11"), (10, 6, b"\x12"), (11, 6, b"\x13")]))
    (pool / "MON1CHA.DAX").write_bytes(make_dax([(2, 2, b"\x09")]))
    (pool / "BACPAC.DAX").write_bytes(make_dax([(3, 4, b"\x44")]))
    (pool / "GAME.OVR").write_bytes(b"not a dax")
    (pool / "POOL.CFG").write_bytes(b"cfg")
    # a broken DAX: TOC size not a multiple of 9
    (pool / "HEAD1.DAX").write_bytes(struct.pack("<H", 5) + b"\x00" * 20)
    return root


@pytest.fixture
def frua_root(tmp_path):
    root = tmp_path / "Unlimited Adventures"
    (root / "DISK2").mkdir(parents=True)
    (root / "DISK3").mkdir()
    (root / "ART").mkdir()
    (root / "DISK2" / "8X8DB.TLB").write_bytes(b"x" * 100)
    (root / "DISK2" / "BACK.TLB").write_bytes(b"y" * 50)
    (root / "DISK3" / "CBODY.TLB").write_bytes(b"z" * 30)
    (root / "ART" / "TOWN.PCX").write_bytes(b"p" * 10)
    (root / "README.TXT").write_bytes(b"unrelated")
    return root


def test_parse_dax_toc_counts_blocks_and_bytes():
    toc = ga4.parse_dax_toc(make_dax([(1, 10, b"ab"), (2, 20, b"cde")]))
    assert toc["ok"] is True
    assert toc["blocks"] == 2
    assert toc["ids"] == [1, 2]
    assert toc["raw_bytes"] == 30
    assert toc["comp_bytes"] == 5


def test_parse_dax_toc_refuses_bad_toc_size():
    toc = ga4.parse_dax_toc(struct.pack("<H", 5) + b"\x00" * 20)
    assert toc["ok"] is False
    assert "multiple of 9" in toc["error"]


def test_parse_dax_toc_refuses_broken_chain():
    good = make_dax([(1, 4, b"ab"), (2, 4, b"cd")])
    # corrupt the second entry's data offset (bytes 2+9+1 .. +5)
    bad = bytearray(good)
    bad[2 + 9 + 1:2 + 9 + 5] = struct.pack("<I", 99)
    toc = ga4.parse_dax_toc(bytes(bad))
    assert toc["ok"] is False
    assert "not contiguous" in toc["error"]


def test_class_of_stem_maps_the_pool_names():
    assert ga4.class_of_stem("PIC3") == "PIC"
    assert ga4.class_of_stem("cpic8") == "CPIC"
    assert ga4.class_of_stem("CHEAD") == "CHEAD"
    assert ga4.class_of_stem("BODY1") == "BODY"
    assert ga4.class_of_stem("MON2SPC") == "MON"
    assert ga4.class_of_stem("WALLDEF1") == "WALLDEF"
    assert ga4.class_of_stem("8X8D7") == "8X8D"
    assert ga4.class_of_stem("FINAL5") == "FINAL5"
    assert ga4.class_of_stem("GAME") is None
    assert ga4.class_of_stem("PIC9") is None  # no PIC9 in the install


def test_scan_por_counts_per_class_and_flags_bad_files(por_root):
    pool = por_root / "POOLRAD"
    por = ga4.scan_por(pool)
    assert por["per_class"]["PIC"] == {"files": 2, "blocks": 3, "raw_bytes": 30, "bad_files": 0}
    assert por["per_class"]["CPIC"]["blocks"] == 1
    assert por["per_class"]["8X8D"]["blocks"] == 3
    assert por["per_class"]["MON"]["blocks"] == 1
    assert por["per_class"]["BACPAC"]["blocks"] == 1
    # the broken HEAD1 is listed, counted as a bad file, and adds no blocks
    assert por["per_class"]["HEAD"]["bad_files"] == 1
    assert por["per_class"]["HEAD"]["blocks"] == 0
    # non-DAX files are not scanned
    names = [f["file"] for f in por["files"]]
    assert "GAME.OVR" not in names and "POOL.CFG" not in names


def test_resolve_install_accepts_game_root_or_pool_folder(por_root):
    assert ga4.resolve_install(str(por_root), "POOLRAD") == por_root / "POOLRAD"
    assert ga4.resolve_install(str(por_root / "POOLRAD"), "POOLRAD") == por_root / "POOLRAD"


def test_scan_frua_roles_and_ignores_unknown_files(frua_root):
    rows = {r["file"]: r for r in ga4.scan_frua(frua_root)}
    assert rows["8X8DB.TLB"]["role"].startswith("3-D wall sets")
    assert rows["BACK.TLB"]["bytes"] == 50
    assert rows["CBODY.TLB"]["folder"] == "DISK3"
    assert rows["TOWN.PCX"]["role"].startswith("stock screen image")
    assert "README.TXT" not in rows


def test_scan_design_reports_art_and_geo(tmp_path):
    d = tmp_path / "PORSLICE.DSN"
    d.mkdir()
    (d / "GAME001.DAT").write_bytes(b"g")
    (d / "GEO005.DAT").write_bytes(b"h")
    empty = ga4.scan_design(d)
    assert empty["art_files"] == []
    assert empty["geo_files"] == ["GEO005.DAT"]
    (d / "8X8DB.CTL").write_bytes(b"a")
    with_art = ga4.scan_design(d)
    assert with_art["art_files"] == ["8X8DB.CTL"]
    assert ga4.scan_design(tmp_path / "missing")["present"] is False


def test_scan_events_reads_monsters_and_sibling_picture_line(tmp_path):
    enc = tmp_path / "encounter-events.json"
    enc.write_text(json.dumps({"encounters": [{"id": "orc", "monsters": [{"id": 3, "name": "ORC", "count": 4}]}]}),
                   encoding="utf-8")
    (tmp_path / "encounter-events.md").write_text(
        "# Encounter\n- Picture: picture = 0, so no monster picture is bound to the event.\n", encoding="utf-8")
    ev = ga4.scan_events(enc, None)["encounters_json"]
    assert ev["encounters"] == 1
    assert ev["picture_field_in_json"] is False
    assert ev["monsters"] == [{"id": 3, "name": "ORC", "count": 4}]
    assert any("picture = 0" in ln for ln in ev["report_picture_lines"])


def test_scan_events_finds_picture_field_when_present(tmp_path):
    tr = tmp_path / "transition-events.json"
    tr.write_text(json.dumps({"transitions": [{"id": "t1", "picture": 6}]}), encoding="utf-8")
    t = ga4.scan_events(None, tr)["transitions_json"]
    assert t["picture_field_in_json"] is True
    assert t["picture_values"] == ["6"]


def test_output_refused_inside_install_or_outside_data(por_root, frua_root, tmp_path):
    forbidden = [por_root / "POOLRAD", frua_root]
    assert ga4.out_is_allowed(tmp_path / "data" / "out", forbidden) is None
    assert "data" in ga4.out_is_allowed(tmp_path / "out", forbidden)
    assert "inside an install" in ga4.out_is_allowed(por_root / "POOLRAD" / "data", forbidden)


def test_main_writes_json_and_md_and_leaves_installs_unchanged(por_root, frua_root, tmp_path):
    before_por = digest_tree(por_root)
    before_frua = digest_tree(frua_root)
    out = tmp_path / "data" / "gfx-a4"
    rc = ga4.main(["--install", str(por_root), "--frua", str(frua_root),
                   "--design", str(tmp_path / "nope"), "--out", str(out)])
    assert rc == 0
    rep = json.loads((out / "inventory.json").read_text(encoding="utf-8"))
    assert rep["schema"] == "openua.gfx-a4-inventory"
    assert rep["playable"] is False and rep["tier_c"] == "not-run"
    assert rep["design"]["present"] is False
    ids = [r["id"] for r in rep["rows"]]
    assert ids == ["R01", "R02", "R03", "R04", "R05", "R06", "R07", "R08", "R09", "R10"]
    md = (out / "inventory.md").read_text(encoding="utf-8")
    assert "# G-ART A4a" in md and "| rank |" in md
    assert digest_tree(por_root) == before_por
    assert digest_tree(frua_root) == before_frua


def test_main_refuses_output_outside_data(por_root, frua_root, tmp_path):
    rc = ga4.main(["--install", str(por_root), "--frua", str(frua_root), "--out", str(tmp_path / "out")])
    assert rc == 2
    assert not (tmp_path / "out").exists()


def test_main_refuses_output_inside_install(por_root, frua_root):
    rc = ga4.main(["--install", str(por_root), "--frua", str(frua_root),
                   "--out", str(por_root / "POOLRAD" / "data")])
    assert rc == 2


def test_row_counts_sum_the_listed_classes(por_root):
    por = ga4.scan_por(por_root / "POOLRAD")
    rows = {r["id"]: r for r in ga4.build_rows(por)}
    # R02 = 8X8D + WALLDEF; no WALLDEF here, so 3 blocks
    assert rows["R02"]["por_blocks"] == 3
    # R04 = PIC; 3 blocks in two files
    assert rows["R04"]["por_blocks"] == 3 and rows["R04"]["por_files"] == 2
    # R03 = CPIC + SPRIT + COMSPR + CBODY; only CPIC here
    assert rows["R03"]["por_blocks"] == 1


def test_doc_check_flags_disagreement(por_root):
    por = ga4.scan_por(por_root / "POOLRAD")
    check = {c["class"]: c for c in ga4.doc_check(por)}
    assert check["PIC"]["meas_blocks"] == 3
    assert check["PIC"]["agree"] is False  # the note says 92 on the real install


@pytest.mark.skipif(not (REAL_POR / "POOLRAD").is_dir(), reason="Pool of Radiance install absent")
def test_real_install_block_counts_agree_with_notes():
    por = ga4.scan_por(REAL_POR / "POOLRAD")
    failing = [c for c in ga4.doc_check(por) if not c["agree"]]
    assert failing == [], failing
    assert all(v["bad_files"] == 0 for v in por["per_class"].values())
    assert por["per_class"]["8X8D"]["blocks"] == 45
    assert por["per_class"]["WALLDEF"]["blocks"] == 38
