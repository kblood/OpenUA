"""Tests for tools/por_ecl_opcode_census.py (ECL opcode census, census only).

All fixtures are synthetic and built in the test: eight tiny ``ECL<n>.DAX``
archives written to tmp_path. Block A (id 1) is in every area; block B (id 2) is
in ECL1 only. Their walks are hand-counted in the comments below. The one real
install test runs only when ``G:/Games/Pool of Radiance`` is present, and asserts
structure only. Nothing under the install is written. Outputs go to tmp_path
under a folder named ``data``.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_ecl_opcode_census as oc  # noqa: E402

REAL_INSTALL = Path("G:/Games/Pool of Radiance")

# --------------------------------------------------------------------------
# Synthetic DAX packer (literal-only RLE, as in the other synthetic tests)
# --------------------------------------------------------------------------


def rle_literal(raw: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks: list[tuple[int, bytes]]) -> bytes:
    toc = bytearray()
    data = bytearray()
    off = 0
    for bid, raw in blocks:
        comp = rle_literal(raw)
        toc.append(bid)
        toc += off.to_bytes(4, "little")
        toc += len(raw).to_bytes(2, "little")
        toc += len(comp).to_bytes(2, "little")
        data += comp
        off += len(comp)
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


# --------------------------------------------------------------------------
# Hand-made blocks. Header: magic 0x1388 plus five 0x0101 pointers (22 bytes).
# --------------------------------------------------------------------------

HEADER = b"\x88\x13" + (b"\x01\x01\x00\x00" * 5)

# Block A, walks completely under both framings (no menus). Body = 13 bytes:
#   0D            APPROACH (no operands)
#   03 00 05 00 01  COMPARE (two two-byte operands)
#   11 80 02 AA BB  PRINT (one inline string, 2 payload bytes)
#   00            EXIT
#   0D            APPROACH
# Instructions per walk: 5. Offsets: 22, 23, 28, 33, 34.
BLOCK_A = HEADER + bytes([0x0D]) + bytes([0x03, 0x00, 0x05, 0x00, 0x01]) \
    + bytes([0x11, 0x80, 0x02, 0xAA, 0xBB]) + bytes([0x00]) + bytes([0x0D])
A_BODY = 13

# Block B, body = 11 bytes:
#   15 | 00 00 | 00 00 | 00 01 | 00 07   VERTICAL_MENU (3 fixed, count at op 2 = 1)
#   13                                    RETURN
#   41                                    not in the opcode table
# conservative: stops at the menu (ambiguous-framing) at offset 22, no instructions.
# spec-menus:   decodes 15 (9 bytes, offset 22) and 13 (offset 31), stops at 41
#               (unknown-opcode, offset 32).
BLOCK_B = HEADER + bytes([0x15, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x07,
                          0x13, 0x41])
B_BODY = 11

AREAS = tuple(range(1, 9))


def build_install(tmp: Path, overrides: dict[int, list[tuple[int, bytes]]] | None = None,
                  skip: tuple[int, ...] = ()) -> Path:
    """Eight archives. Default: ECL1 = [A id 1, B id 2]; ECL2..8 = [A id 1]."""
    install = tmp / "install"
    install.mkdir(parents=True, exist_ok=True)
    per_area = {n: [(1, BLOCK_A)] for n in AREAS}
    per_area[1] = [(1, BLOCK_A), (2, BLOCK_B)]
    per_area.update(overrides or {})
    for n, blocks in per_area.items():
        if n in skip:
            continue
        (install / ("ECL%d.DAX" % n)).write_bytes(make_dax(blocks))
    return install


def run_main(argv: list[str]) -> int:
    return oc.main(argv)


def census(tmp: Path, install: Path, name: str = "run1") -> tuple[int, Path]:
    out = tmp / "data" / name
    rc = run_main(["--install", str(install), "--out", str(out)])
    return rc, out


def load(out: Path) -> dict:
    return json.loads((out / "opcode-census.json").read_text(encoding="utf-8"))


@pytest.fixture
def result(tmp_path):
    install = build_install(tmp_path)
    rc, out = census(tmp_path, install)
    assert rc == 0
    return load(out)


def scope(res: dict, framing: str, key: str = "all") -> dict:
    return res["framings"][framing]["scopes"][key]


def op(res: dict, framing: str, label: str, key: str = "all") -> dict:
    return scope(res, framing, key)["opcodes"][label]


# --------------------------------------------------------------------------
# Counts and tables on the hand-made fixture
# --------------------------------------------------------------------------


def test_conservative_instruction_counts_by_hand(result):
    # 8 blocks x 5 instructions (block B contributes none under conservative)
    s = scope(result, "conservative")
    assert s["walk"]["instructions"] == 40
    assert s["walk"]["blocks_walked"] == 9
    assert op(result, "conservative", "0x0D")["instructions"] == 16
    assert op(result, "conservative", "0x03")["instructions"] == 8
    assert op(result, "conservative", "0x11")["instructions"] == 8
    assert op(result, "conservative", "0x00")["instructions"] == 8


def test_spec_menus_adds_menu_and_return_from_block_b(result):
    s = scope(result, "spec-menus")
    assert s["walk"]["instructions"] == 42
    assert s["distinct_opcodes"] == 6
    assert op(result, "spec-menus", "0x15")["instructions"] == 1
    assert op(result, "spec-menus", "0x13")["instructions"] == 1


def test_blocks_per_opcode_counted_by_area_and_toc(result):
    # 0x0D is in every A (8 blocks); 0x15 is in B only (1 block)
    assert op(result, "conservative", "0x0D")["blocks"] == 8
    assert op(result, "spec-menus", "0x15")["blocks"] == 1


def test_operand_count_distribution(result):
    assert op(result, "conservative", "0x0D")["operand_count_distribution"] == {"0": 16}
    assert op(result, "conservative", "0x03")["operand_count_distribution"] == {"2": 8}
    assert op(result, "conservative", "0x11")["operand_count_distribution"] == {"1": 8}
    # VERTICAL_MENU: three fixed operands plus one count-driven operand
    assert op(result, "spec-menus", "0x15")["operand_count_distribution"] == {"4": 1}


def test_operand_slot_classes_are_the_decoders_partition(result):
    assert op(result, "conservative", "0x11")["operand_slots"] == {
        "op[0]": {"string 0x80": 8}}
    assert op(result, "conservative", "0x03")["operand_slots"] == {
        "op[0]": {"two-byte 0x00": 8}, "op[1]": {"two-byte 0x00": 8}}
    assert op(result, "spec-menus", "0x15")["operand_slots"] == {
        "op[0]": {"two-byte 0x00": 1}, "op[1]": {"two-byte 0x00": 1},
        "op[2]": {"two-byte 0x00": 1}, "cnt[0]": {"two-byte 0x00": 1}}


def test_mnemonics_are_the_decoders_names(result):
    assert op(result, "conservative", "0x03")["mnemonic"] == "COMPARE"
    assert op(result, "conservative", "0x11")["mnemonic"] == "PRINT"
    assert op(result, "spec-menus", "0x15")["mnemonic"] == "VERTICAL_MENU"
    assert op(result, "spec-menus", "0x13")["mnemonic"] == "RETURN"


def test_walk_outcome_fractions(result):
    a = op(result, "spec-menus", "0x0D")
    assert a["walk_outcome"] == {"in_complete_walk": 16, "in_stopped_walk": 0,
                                 "fraction_complete": 1.0}
    b = op(result, "spec-menus", "0x13")
    assert b["walk_outcome"] == {"in_complete_walk": 0, "in_stopped_walk": 1,
                                 "fraction_complete": 0.0}


def test_successor_table(result):
    d = op(result, "conservative", "0x0D")
    # first 0x0D in A is followed by 0x03; the second is the last instruction
    assert d["following_top"] == [{"opcode": "0x03", "count": 8}]
    assert d["following_boundary"] == {"<end>": 8}
    full = {x["label"]: x["count"] for x in d["following_all"]}
    assert full == {"0x03": 8, "<end>": 8}


def test_predecessor_table(result):
    d = op(result, "conservative", "0x0D")
    assert d["preceding_top"] == [{"opcode": "0x00", "count": 8}]
    assert d["preceding_boundary"] == {"<start>": 8}


def test_context_across_the_stop_boundary(result):
    # In spec-menus block B the walk stops after 13, so its successor is <stop>
    r = op(result, "spec-menus", "0x13")
    assert r["following_boundary"] == {"<stop>": 1}
    assert r["preceding_top"] == [{"opcode": "0x15", "count": 1}]


def test_locators_are_first_occurrences(result):
    d = op(result, "conservative", "0x0D")
    assert d["locators"][0] == {"area": 1, "toc_index": 0, "block_id": 1, "offset": 22}
    menu = op(result, "spec-menus", "0x15")
    assert menu["locators"] == [{"area": 1, "toc_index": 1, "block_id": 2, "offset": 22}]
    ret = op(result, "spec-menus", "0x13")
    assert ret["locators"][0]["offset"] == 31


# --------------------------------------------------------------------------
# Framing dependence, rare opcodes, stops, coverage
# --------------------------------------------------------------------------


def test_framing_dependent_opcodes_flagged(result):
    fd = [x["opcode"] for x in result["framing_dependent_opcodes"]]
    assert fd == ["0x13", "0x15"]
    assert op(result, "spec-menus", "0x15")["framing_dependent"] is True
    assert op(result, "spec-menus", "0x0D")["framing_dependent"] is False


def test_conservative_never_reports_menus_or_their_tail(result):
    keys = set(scope(result, "conservative")["opcodes"])
    assert "0x15" not in keys
    assert "0x13" not in keys


def test_rare_listing_one_block_only(result):
    spec_rare = [r["opcode"] for r in result["framings"]["spec-menus"]["rare_opcodes"]]
    assert spec_rare == ["0x13", "0x15"]
    assert result["framings"]["conservative"]["rare_opcodes"] == []


def test_stop_reason_histogram_per_framing(result):
    assert scope(result, "conservative")["walk"]["stop_reasons"] == {
        "ambiguous-framing": 1, "end-of-block": 8}
    assert scope(result, "spec-menus")["walk"]["stop_reasons"] == {
        "end-of-block": 8, "unknown-opcode": 1}


def test_stop_opcodes_recorded_for_stopped_walks_only(result):
    assert scope(result, "conservative")["walk"]["stop_opcodes"] == {"0x15": 1}
    assert scope(result, "spec-menus")["walk"]["stop_opcodes"] == {"0x41": 1}


def test_coverage_per_area_by_hand(result):
    # area 1 conservative: A decodes 13 of 13; B decodes 0 of 11
    c1 = scope(result, "conservative", "1")["coverage"]
    assert c1 == {"body_bytes": A_BODY + B_BODY, "decoded_bytes": A_BODY,
                  "fraction": round(A_BODY / (A_BODY + B_BODY), 6)}
    # area 1 spec-menus: B decodes 9 + 1 = 10 of 11
    c1s = scope(result, "spec-menus", "1")["coverage"]
    assert c1s["decoded_bytes"] == A_BODY + 10
    # area 2 has only block A, fully decoded
    assert scope(result, "conservative", "2")["coverage"]["fraction"] == 1.0


def test_per_area_scope_counts(result):
    assert scope(result, "conservative", "1")["walk"]["instructions"] == 5
    assert scope(result, "spec-menus", "1")["walk"]["instructions"] == 7
    assert scope(result, "conservative", "1")["walk"]["blocks_walked"] == 2
    assert scope(result, "conservative", "2")["walk"]["blocks_walked"] == 1
    assert scope(result, "conservative", "1")["walk"]["complete_walks"] == 1


def test_all_eight_areas_present(result):
    for framing in oc.FRAMINGS:
        assert sorted(result["framings"][framing]["scopes"]) == sorted(
            ["all"] + [str(a) for a in AREAS])


def test_repeated_block_id_walked_by_toc_index(tmp_path):
    install = build_install(tmp_path, overrides={4: [(1, BLOCK_A), (1, BLOCK_A)]})
    rc, out = census(tmp_path, install)
    assert rc == 0
    res = load(out)
    assert res["framings"]["conservative"]["scopes"]["4"]["walk"]["blocks_walked"] == 2
    assert res["framings"]["conservative"]["scopes"]["4"]["walk"]["instructions"] == 10


def test_non_ecl_block_is_counted_not_walked(tmp_path):
    install = build_install(tmp_path, overrides={2: [(1, BLOCK_A), (3, b"\x00" * 30)]})
    rc, out = census(tmp_path, install)
    assert rc == 0
    res = load(out)
    arch = {a["archive"]: a for a in res["archives"]}
    assert arch["ECL2.DAX"]["block_status"] == {"non-ecl": 1, "ok": 1}
    assert res["framings"]["conservative"]["scopes"]["2"]["walk"]["blocks_walked"] == 1


# --------------------------------------------------------------------------
# Helpers
# --------------------------------------------------------------------------


def test_operand_class_partition():
    assert oc.operand_class(0x80) == "string"
    assert oc.operand_class(0x81) == "three-byte"
    assert oc.operand_class(0x01) == "three-byte"
    assert oc.operand_class(0x00) == "two-byte"
    assert oc.operand_class(0x07) == "two-byte"


def test_parse_opcode():
    assert oc.parse_opcode("0x1F") == 0x1F
    assert oc.parse_opcode("17") == 17
    with pytest.raises(oc.CensusError):
        oc.parse_opcode("0x100")
    with pytest.raises(oc.CensusError):
        oc.parse_opcode("zz")


# --------------------------------------------------------------------------
# Output shape and determinism
# --------------------------------------------------------------------------


def test_json_schema_keys(result):
    assert result["schema"] == "openua.por-ecl-opcode-census"
    assert result["schema_version"] == 1
    assert result["status"] == "census-only"
    assert result["playable"] is False
    assert result["runtime_verified"] is False
    assert result["assigns_semantics"] is False
    assert set(result["framings"]) == {"conservative", "spec-menus"}
    assert len(result["archives"]) == 8
    assert "caveats" in result and result["caveats"]


def test_md_sections_present(tmp_path):
    install = build_install(tmp_path)
    rc, out = census(tmp_path, install)
    assert rc == 0
    md = (out / "opcode-census.md").read_text(encoding="utf-8")
    assert "census only" in md
    assert "## Framing-dependent opcodes" in md
    assert "Top 40 opcodes by count: conservative" in md
    assert "## Rare opcodes" in md
    assert "## Coverage per area" in md
    assert "## Caveats" in md
    assert "| 0x15 | VERTICAL_MENU |" in md


def test_outputs_hold_no_payload_bytes(tmp_path):
    install = build_install(tmp_path)
    rc, out = census(tmp_path, install)
    assert rc == 0
    text = (out / "opcode-census.json").read_text(encoding="utf-8")
    assert "payload_hex" not in text
    assert "payload_base64" not in text
    assert "string_sha256" not in text
    assert str(tmp_path) not in text


def test_outputs_are_deterministic(tmp_path):
    install = build_install(tmp_path)
    rc1, out1 = census(tmp_path, install, "run1")
    rc2, out2 = census(tmp_path, install, "run2")
    assert rc1 == rc2 == 0
    for name in ("opcode-census.json", "opcode-census.md"):
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()


# --------------------------------------------------------------------------
# Refusals and read-only behaviour
# --------------------------------------------------------------------------


def test_refuse_output_outside_data(tmp_path, capsys):
    install = build_install(tmp_path)
    out = tmp_path / "census"
    rc = run_main(["--install", str(install), "--out", str(out)])
    assert rc == 2
    assert "data" in capsys.readouterr().err
    assert not out.exists()


def test_refuse_output_inside_install(tmp_path, capsys):
    install = build_install(tmp_path)
    rc = run_main(["--install", str(install), "--out", str(install / "data" / "x")])
    assert rc == 2
    assert not (install / "data").exists()


def test_install_is_never_written(tmp_path):
    install = build_install(tmp_path)

    def snapshot() -> dict:
        return {str(p.relative_to(install)): hashlib.sha256(p.read_bytes()).hexdigest()
                for p in sorted(install.rglob("*")) if p.is_file()}

    before = snapshot()
    rc, _out = census(tmp_path, install)
    assert rc == 0
    assert snapshot() == before


def test_refuse_missing_archive(tmp_path, capsys):
    install = build_install(tmp_path, skip=(5,))
    rc, out = census(tmp_path, install)
    assert rc == 2
    assert "ECL5.DAX" in capsys.readouterr().err
    assert not out.exists()


def test_refuse_bad_container(tmp_path, capsys):
    install = build_install(tmp_path)
    (install / "ECL3.DAX").write_bytes(b"\x07\x00garbage")
    rc, _out = census(tmp_path, install)
    assert rc == 2
    assert "container error" in capsys.readouterr().err


def test_refuse_missing_install(tmp_path, capsys):
    rc = run_main(["--install", str(tmp_path / "nope"), "--out",
                   str(tmp_path / "data" / "x")])
    assert rc == 2


def test_refuse_no_out_and_no_opcode(tmp_path, capsys):
    install = build_install(tmp_path)
    assert run_main(["--install", str(install)]) == 2


def test_refuse_area_without_opcode(tmp_path, capsys):
    install = build_install(tmp_path)
    assert run_main(["--install", str(install), "--area", "2",
                     "--out", str(tmp_path / "data" / "x")]) == 2
    assert not (tmp_path / "data" / "x").exists()


# --------------------------------------------------------------------------
# --opcode stdout query
# --------------------------------------------------------------------------


def test_opcode_query_prints_locators_and_framing_flag(tmp_path, capsys):
    install = build_install(tmp_path)
    assert run_main(["--install", str(install), "--opcode", "0x15"]) == 0
    text = capsys.readouterr().out
    assert "FRAMING-DEPENDENT" in text
    assert "[spec-menus]" in text
    assert "ECL1 toc 1 id 2 @0x0016" in text
    assert not (tmp_path / "data").exists()


def test_opcode_query_prints_context_tables(tmp_path, capsys):
    install = build_install(tmp_path)
    assert run_main(["--install", str(install), "--opcode", "0x0D"]) == 0
    text = capsys.readouterr().out
    assert "    0x03  8" in text
    assert "    <end>  8" in text
    assert "    <start>  8" in text


def test_opcode_query_area_filter(tmp_path, capsys):
    install = build_install(tmp_path)
    assert run_main(["--install", str(install), "--opcode", "0x0D", "--area", "1"]) == 0
    text = capsys.readouterr().out
    assert "scope area 1" in text
    assert "    0x03  1" in text
    assert "    <end>  1" in text


def test_opcode_query_absent_in_scope_says_so(tmp_path, capsys):
    install = build_install(tmp_path)
    assert run_main(["--install", str(install), "--opcode", "0x15", "--area", "2"]) == 0
    assert "not present in this scope" in capsys.readouterr().out


def test_opcode_query_with_out_also_writes(tmp_path, capsys):
    install = build_install(tmp_path)
    out = tmp_path / "data" / "both"
    assert run_main(["--install", str(install), "--out", str(out), "--opcode", "0x03"]) == 0
    assert (out / "opcode-census.json").is_file()
    assert "scope overall" in capsys.readouterr().out


# --------------------------------------------------------------------------
# Real install (structure only; skipped when the retail folder is absent)
# --------------------------------------------------------------------------


@pytest.mark.skipif(not REAL_INSTALL.is_dir(), reason="retail install not present")
def test_real_install_structure(tmp_path):
    rc, out = census(tmp_path, REAL_INSTALL, "real")
    assert rc == 0
    res = load(out)
    assert res["schema"] == "openua.por-ecl-opcode-census"
    assert res["playable"] is False
    assert [a["area"] for a in res["archives"]] == list(AREAS)
    for framing in oc.FRAMINGS:
        assert res["framings"][framing]["scopes"]["all"]["walk"]["instructions"] > 0
        for area in AREAS:
            s = res["framings"][framing]["scopes"][str(area)]
            assert s["walk"]["blocks_walked"] > 0
            assert s["walk"]["instructions"] > 0
    assert "framing_dependent_opcodes" in res
