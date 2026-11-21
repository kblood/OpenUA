"""Tests for tools/por_geo_descriptor_probe.py (PoR GEO plane-2 consumer probe).

Synthetic tests build tiny real-mode code and DAX containers in tmp_path; they
check the decoder pairing, the census offset, the read/write classes and the
refusals. Nothing here proves a retail plane-2 consumer; the probe reports the
consumer as not established.

The retail anchor runs only when OPENUA_POR_INSTALL names the PoR install
folder (for example G:\\Games\\Pool of Radiance\\POOLRAD). It is read-only.
"""
import hashlib
import json
import os
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_geo_descriptor_probe as gp  # noqa: E402
import por_farcall_resolve as fc  # noqa: E402
import por_area_evidence as area  # noqa: E402
import por_map as pm  # noqa: E402
from por_convert import PorSourceError  # noqa: E402

GETTER = gp.GETTER_ENTRY          # 0x82df
WRITER = 0x1000


# --------------------------------------------------------------------------
# Synthetic builders
# --------------------------------------------------------------------------

def make_ovr() -> bytearray:
    """A GAME.OVR-sized buffer with a getter at 0x82DF and a writer at 0x1000.

    Getter: push bp; mov bp,sp; cmp ax,4; mov al,[0x6ab1]; xor ah,ah; pop bp; retf 2
    Writer: push bp; mov bp,sp; mov al,[0x6aad]; push ax; mov al,[0x6aae]; push ax;
            call far 0x03d5:0x0034; mov [0x6ab1],al; cmp [0x6ab1],0x7f; jbe +2;
            pop bp; retf
    """
    ovr = bytearray(0x9000)
    getter = bytes([0x55, 0x89, 0xE5,
                    0x3D, 0x04, 0x00,
                    0xA0, 0xB1, 0x6A,
                    0x30, 0xE4,
                    0x5D, 0xCA, 0x02, 0x00])
    ovr[GETTER:GETTER + len(getter)] = getter
    writer = bytes([0x55, 0x89, 0xE5,
                    0xA0, 0xAD, 0x6A, 0x50,
                    0xA0, 0xAE, 0x6A, 0x50,
                    0x9A, 0x34, 0x00, 0xD5, 0x03,
                    0xA2, 0xB1, 0x6A,
                    0x80, 0x3E, 0xB1, 0x6A, 0x7F,
                    0x76, 0x02,
                    0x5D, 0xCB])
    ovr[WRITER:WRITER + len(writer)] = writer
    return ovr


def make_start() -> bytes:
    """A minimal MZ header with paragraph count 0x20, so the image base is 0x200.
    No overlay stubs are present, so every far call is 'not-a-stub'."""
    start = bytearray(0x200)
    start[0:2] = b"MZ"
    struct.pack_into("<H", start, 0x08, 0x20)
    return bytes(start)


def encode_rle(raw: bytes) -> bytes:
    """Signed-byte RLE using literal runs only (control c < 0x80 copies c+1)."""
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def geo_raw(plane2: bytes) -> bytes:
    assert len(plane2) == 256
    return struct.pack("<H", 1024) + bytes(256) + bytes(256) + plane2 + bytes(256)


def make_dax(blocks: list[tuple[int, bytes]]) -> bytes:
    """A DAX container of GEO blocks: TOC of (id, offset, raw, comp) entries,
    contiguous data chain, data section ends at EOF."""
    comps = [encode_rle(raw) for _bid, raw in blocks]
    toc = bytearray()
    off = 0
    for (bid, raw), comp in zip(blocks, comps):
        toc += struct.pack("<BIHH", bid, off, len(raw), len(comp))
        off += len(comp)
    return struct.pack("<H", len(toc)) + bytes(toc) + b"".join(comps)


def plane2_with(cells: dict[tuple[int, int], int]) -> bytes:
    p = bytearray(256)
    for (x, y), v in cells.items():
        p[y * 16 + x] = v
    return bytes(p)


def make_install(folder: Path, ovr: bytes, start: bytes, geo: dict[int, bytes]) -> Path:
    """A synthetic install folder: GAME.OVR, START.EXE and GEO1..8.DAX. ``geo``
    maps a GEO number to its DAX bytes; missing archives get one empty block."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "GAME.OVR").write_bytes(ovr)
    (folder / "START.EXE").write_bytes(start)
    for n in range(1, 9):
        data = geo.get(n)
        if data is None:
            data = make_dax([(0, geo_raw(bytes(256)))])
        (folder / ("GEO%d.DAX" % n)).write_bytes(data)
    return folder


def retail_like_geo() -> dict[int, bytes]:
    """Synthetic blocks that carry the same cell values the Greybox claims name,
    so the greybox checks can be exercised without the retail install."""
    g1 = plane2_with({(14, 8): 0x86})
    g2 = plane2_with({(13, 10): 0x83, (1, 5): 0x8E})
    g8 = plane2_with({(7, 8): 0x02, (7, 7): 0x01})
    return {
        1: make_dax([(18, geo_raw(g1))]),
        2: make_dax([(20, geo_raw(g2))]),
        8: make_dax([(29, geo_raw(g8))]),
    }


def synth_pins(monkeypatch, ovr: bytes, start: bytes, geo: dict[int, bytes]) -> None:
    """Replace the pinned sizes and hashes with the synthetic files'. Every
    replacement goes through monkeypatch, so it is undone after the test."""
    sha = lambda d: hashlib.sha256(d).hexdigest()
    monkeypatch.setitem(fc.PINNED, "GAME.OVR", (len(ovr), sha(ovr)))
    monkeypatch.setitem(fc.PINNED, "START.EXE", (len(start), sha(start)))
    for n in range(1, 9):
        data = geo.get(n) or make_dax([(0, geo_raw(bytes(256)))])
        monkeypatch.setitem(area.GEO_PINS, "GEO%d.DAX" % n, (len(data), sha(data)))


# --------------------------------------------------------------------------
# Decoder-level facts (no install needed)
# --------------------------------------------------------------------------

def test_getter_reads_0x6ab1_under_case_4():
    facts = gp.getter_facts(bytes(make_ovr()))
    assert facts["status"] == "decoded"
    refs = [r for r in facts["dgroup_refs"] if r["dgroup"] == "0x6ab1"]
    assert len(refs) == 1
    assert refs[0]["class"] == "read"
    assert refs[0]["ecl_address"] == "0xc04f"
    assert refs[0]["case_imm"] == "0x4"
    assert refs[0]["raw"] == "a0b16a"
    assert facts["reads_0x6ab1"] is True


def test_writer_pairs_store_with_its_far_call_and_args():
    ovr = bytes(make_ovr())
    start = make_start()
    inv = gp.dgroup_inventory(ovr)
    writers = gp.writers_of(inv, ovr, start)
    assert [w["proc"] for w in writers] == [WRITER]
    w = writers[0]
    assert w["raw"] == "a2b16a"
    assert w["args"] == ["0x6aad", "0x6aae"]
    assert w["call"]["seg"] == "0x03d5"
    assert w["call"]["off"] == "0x0034"
    assert w["call"]["raw"] == "9a3400d503"
    assert w["call"]["stub"]["classification"] == "not-a-stub"


def test_post_compare_after_store_is_recorded_not_interpreted():
    ovr = bytes(make_ovr())
    w = gp.writers_of(gp.dgroup_inventory(ovr), ovr, make_start())[0]
    assert w["post_compare"] is not None
    assert w["post_compare"]["imm"] == "0x7f"
    assert w["post_compare"]["next_branch"] == "jbe"


def test_store_without_a_far_call_has_no_args():
    ovr = bytearray(0x9000)
    ovr[0x2000:0x2008] = bytes([0x55, 0x89, 0xE5, 0xA2, 0xB1, 0x6A, 0x5D, 0xCB])
    ovr = bytes(ovr)
    writers = gp.writers_of(gp.dgroup_inventory(ovr), ovr, make_start())
    assert len(writers) == 1
    assert writers[0]["call"] is None
    assert writers[0]["args"] == []


def test_inventory_counts_direct_refs_and_is_scoped_as_inventory():
    inv = gp.dgroup_inventory(bytes(make_ovr()))
    # One read (getter), one store and one compare (writer): three direct operands.
    assert inv["per_address"]["0x6ab1"] == 3
    assert "inventory" in inv["scope"]
    rows = [r for r in inv["rows"] if r["dgroup"] == 0x6AB1]
    assert {r["class"] for r in rows} == {"read", "write", "compare"}


def test_unique_low7_matches_finds_the_single_cell():
    p2 = plane2_with({(14, 8): 0x86, (2, 2): 0x05})
    assert gp.unique_low7_matches(p2, 6) == [{"x": 14, "y": 8, "raw": "0x86"}]


def test_plane2_offset_is_the_planes_2_slice():
    # Plane 2 is the third 256-byte plane, after the size word and planes 0 and 1.
    assert gp.PLANE2_OFF == 514
    raw = geo_raw(plane2_with({(3, 4): 0x9A}))
    assert raw[gp.PLANE2_OFF + 4 * 16 + 3] == 0x9A


def test_callee_hypothesis_is_tested_and_reported_either_way():
    ovr = bytes(make_ovr())
    writers = gp.writers_of(gp.dgroup_inventory(ovr), ovr, make_start())
    rows = gp.callee_offset_hypothesis(ovr, writers)
    # No overlay stub covers the synthetic call, so the hypothesis is untested.
    assert rows[0]["tested"] is False


# --------------------------------------------------------------------------
# Census on synthetic GEO archives
# --------------------------------------------------------------------------

def test_census_reads_plane2_from_a_synthetic_block(tmp_path):
    folder = make_install(tmp_path / "poolrad", bytes(make_ovr()), make_start(), retail_like_geo())
    archives, blocks, problems = gp.plane2_census(folder, allow_unpinned=True)
    assert problems == []
    # Eight archives, one block each: three carry the claimed cells, five are filler.
    assert len(blocks) == 8
    assert {(b["geo"], b["block_id"]) for b in blocks} >= {(1, 18), (2, 20), (8, 29)}
    g1 = [b for b in blocks if b["geo"] == 1][0]
    assert g1["block_id"] == 18
    assert g1["nonzero"] == 1
    assert g1["high_bit_set"] == 1
    assert g1["distinct_raw"] == 2                   # the 0x86 cell and zero
    assert g1["distinct_low7"] == 2


def test_block_plane2_selects_by_unique_block_id(tmp_path):
    folder = make_install(tmp_path / "poolrad", bytes(make_ovr()), make_start(), retail_like_geo())
    p = gp._block_plane2(folder, 2, 20)
    assert p[10 * 16 + 13] == 0x83
    with pytest.raises(gp.ProbeError):
        gp._block_plane2(folder, 2, 99)


# --------------------------------------------------------------------------
# End-to-end on a synthetic install (pins replaced by synthetic hashes)
# --------------------------------------------------------------------------

def test_probe_end_to_end_is_not_established_and_maps_nothing(tmp_path, monkeypatch):
    ovr = bytes(make_ovr())
    start = make_start()
    geo = retail_like_geo()
    install = make_install(tmp_path / "poolrad", ovr, start, geo)
    synth_pins(monkeypatch, ovr, start, geo)
    out = tmp_path / "out"
    doc, code = gp.probe(install, out)
    assert doc["mappings"] == []
    assert doc["playable"] is False
    assert doc["consumer_established"] is False
    assert doc["source"]["install_unchanged"] is True
    assert doc["source"]["all_pins_match"] is True
    statuses = {c["link"]: c["status"] for c in doc["consumer_chain"]}
    assert statuses["GEO plane 2 byte -> callee return value"] == "not-established"
    assert statuses["callee return value -> DGROUP 0x6AB1"] == "established-by-retail-bytes"
    assert statuses["callee identity (seg 0x03D5, off 0x0034)"] == "unknown"
    # The synthetic dispatcher is not PoR code, so the Greybox case-45 check fails
    # and the run reports it, rather than passing it silently.
    greybox = {g["id"]: g["consistent"] for g in doc["greybox_checks"]}
    assert greybox["G4"] is False
    assert greybox["G1"] is True and greybox["G2"] is True
    assert code == 1
    assert (out / "por_geo_descriptor_probe.json").is_file()
    assert (out / "por_geo_descriptor_probe_report.md").is_file()


def test_unpinned_install_is_refused_without_the_flag(tmp_path):
    install = make_install(tmp_path / "poolrad", bytes(make_ovr()), make_start(), retail_like_geo())
    with pytest.raises(PorSourceError):
        gp.probe(install, tmp_path / "out")
    assert gp.main(["--install", str(install), "-o", str(tmp_path / "out2")]) == 2


def test_missing_archive_is_refused(tmp_path, monkeypatch):
    ovr = bytes(make_ovr())
    start = make_start()
    geo = retail_like_geo()
    install = make_install(tmp_path / "poolrad", ovr, start, geo)
    synth_pins(monkeypatch, ovr, start, geo)
    (install / "GEO5.DAX").unlink()
    with pytest.raises(PorSourceError):
        gp.probe(install, tmp_path / "out")


def test_output_inside_the_install_is_refused(tmp_path, monkeypatch):
    ovr = bytes(make_ovr())
    start = make_start()
    geo = retail_like_geo()
    install = make_install(tmp_path / "poolrad", ovr, start, geo)
    synth_pins(monkeypatch, ovr, start, geo)
    with pytest.raises(PorSourceError):
        gp.probe(install, install / "out")


def test_outputs_are_deterministic_and_hold_no_absolute_path(tmp_path, monkeypatch):
    ovr = bytes(make_ovr())
    start = make_start()
    geo = retail_like_geo()
    install = make_install(tmp_path / "poolrad", ovr, start, geo)
    synth_pins(monkeypatch, ovr, start, geo)
    gp.probe(install, tmp_path / "a")
    gp.probe(install, tmp_path / "b")
    for name in ("por_geo_descriptor_probe.json", "por_geo_descriptor_probe_report.md"):
        assert (tmp_path / "a" / name).read_bytes() == (tmp_path / "b" / name).read_bytes()
    text = (tmp_path / "a" / "por_geo_descriptor_probe.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    json.loads(text)


def test_install_is_not_modified(tmp_path, monkeypatch):
    ovr = bytes(make_ovr())
    start = make_start()
    geo = retail_like_geo()
    install = make_install(tmp_path / "poolrad", ovr, start, geo)
    synth_pins(monkeypatch, ovr, start, geo)
    before = {p.name: p.read_bytes() for p in install.iterdir()}
    gp.probe(install, tmp_path / "out")
    after = {p.name: p.read_bytes() for p in install.iterdir()}
    assert before == after
    assert sorted(p.name for p in install.iterdir()) == sorted(before)


# --------------------------------------------------------------------------
# Retail anchor (gated on OPENUA_POR_INSTALL)
# --------------------------------------------------------------------------

RETAIL = os.environ.get("OPENUA_POR_INSTALL")
retail_only = pytest.mark.skipif(
    not RETAIL or not Path(RETAIL).is_dir(),
    reason="OPENUA_POR_INSTALL not set to an existing PoR install folder")


@retail_only
def test_retail_anchor_descriptor_consumer_is_not_established(tmp_path):
    install = Path(RETAIL)
    out = tmp_path / "retail"
    doc, code = gp.probe(install, out)

    # Pins and the read-only contract.
    assert code == 0, doc["diagnostics"]
    assert doc["source"]["all_pins_match"] is True
    assert doc["source"]["install_unchanged"] is True
    assert doc["source"]["pins"]["GAME.OVR"]["sha256"] == fc.PINNED["GAME.OVR"][1]
    assert doc["source"]["pins"]["START.EXE"]["sha256"] == fc.PINNED["START.EXE"][1]

    # Plane-2 census: 29 blocks, all decoded, no transform recorded.
    assert doc["plane2_census"]["block_count"] == 29
    assert all(b["plane2_sha256"] for b in doc["plane2_census"]["blocks"])

    # Greybox claims that the retail bytes can check are consistent.
    checks = {g["id"]: g for g in doc["greybox_checks"]}
    assert checks["G1"]["consistent"] is True
    assert checks["G2"]["consistent"] is True
    assert checks["G3"]["consistent"] is True
    assert checks["G4"]["consistent"] is True
    assert checks["G5"]["consistent"] is None
    assert checks["O1"]["consistent"] is True

    # Code path from the getter: ECL 0xC04F reads DGROUP 0x6AB1 at 0x840E.
    getter = doc["code_roots"]["getter"]
    assert getter["status"] == "decoded"
    assert getter["reads_0x6ab1"] is True
    row = [r for r in getter["dgroup_refs"] if r["dgroup"] == "0x6ab1"][0]
    assert row["file_offset"] == 0x840E
    assert row["raw"] == "a0b16a"
    assert row["case_imm"] == "0x4"

    # Dispatcher: opcode 0x2D (decimal 45) calls the writer at 0x3A15.
    cases = doc["code_roots"]["dispatcher"]["cases_calling_writers_or_getter"]
    assert {(c["opcode"], c["call_target"]) for c in cases} == {("0x2d", "0x3a15")}
    assert doc["code_roots"]["dispatcher"]["key_source"] == "mov al, [0x6f7f]"

    # Stores into 0x6AB1: five, each after the same far call with 0x6AAD/0x6AAE args.
    writers = doc["writers_of_0x6ab1"]
    assert sorted(w["proc"] for w in writers) == sorted([0x3A15, 0x3EFA, 0x8EAE, 0x16E06, 0x2DCF4])
    assert {w["call"]["raw"] for w in writers} == {"9a3400d503"}
    assert all(w["args"] == ["0x6aad", "0x6aae"] for w in writers)
    assert all(w["call"]["stub"]["classification"] == "not-a-stub" for w in writers)
    assert all(w["call"]["stub"]["seg_word_in_overlay_fixup_table"] in (True, None)
               for w in writers)
    post = [w for w in writers if w["post_compare"]]
    assert len(post) == 1 and post[0]["post_compare"]["imm"] == "0x7f"

    # The consumer question stays open.
    assert doc["consumer_established"] is False
    assert doc["mappings"] == []
    statuses = {c["link"]: c["status"] for c in doc["consumer_chain"]}
    assert statuses["GEO plane 2 byte -> callee return value"] == "not-established"
    assert statuses["callee identity (seg 0x03D5, off 0x0034)"] == "unknown"

    # Outputs hold no absolute path to the install.
    text = (out / "por_geo_descriptor_probe.json").read_text(encoding="utf-8")
    assert str(install) not in text
