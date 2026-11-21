"""Tests for tools/por_string_context.py (on-screen string -> owning opcode, observation only).

All ECL fixtures are synthetic and built in the test: one ``ECL7.DAX`` archive in
tmp_path holding a hand-made instruction stream (block 7), plus a duplicate block id 9.
The stream is laid out in the comment on ``BODY_C``; every expected offset below is
read off that layout. Gate JSON files are synthetic too. The one real-data test runs
only when the retail install and the gate JSON are present, and asserts structure only.
Nothing under the install is written. Outputs go to tmp_path under a folder named
``data``.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_string_context as sc  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
REAL_INSTALL = Path("G:/Games/Pool of Radiance")
REAL_GATE = REPO / "data" / "work" / "por-text" / "gate-reload1" / "text-gate.json"

CONS, SPEC = "conservative", "spec-menus"
ARCH = "ECL7.DAX"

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


def ecl_block(body: bytes) -> bytes:
    """22-byte ECL header (magic 0x1388, five 0x0101 pointers) plus the body."""
    head = bytearray(b"\x88\x13")
    for k in range(5):
        head += b"\x01\x01" + (0x8000 + 22 + k).to_bytes(2, "little")
    return bytes(head) + body


# --------------------------------------------------------------------------
# Block C (block id 7). Body starts at byte 22. Layout:
#   22  0D                      APPROACH
#   23  11 80 02 AA BB          PRINT, string operand @24 (payload 26..27), length 5
#   28  15 00 00 00 00 00 01    VERTICAL_MENU: 3 fixed operands (29, 31, 33),
#       80 01 CC                count = 1, count string operand @35 (payload 37)
#   38  11 80 01 DD             PRINT, string operand @39 (payload 41), length 4
#   42  00                      EXIT
# Block length 43.
# conservative walk: 0D@22, 11@23, stops at 28 (ambiguous-framing, opcode 0x15).
# spec-menus walk:   0D@22, 11@23, 15@28, 11@38, 00@42, end-of-block.
# --------------------------------------------------------------------------

BODY_C = bytes([0x0D]) \
    + bytes([0x11, 0x80, 0x02, 0xAA, 0xBB]) \
    + bytes([0x15, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x80, 0x01, 0xCC]) \
    + bytes([0x11, 0x80, 0x01, 0xDD]) \
    + bytes([0x00])
BLOCK_C = ecl_block(BODY_C)
OFF_PRINT = 24        # string under PRINT@23 (operand slot 0)
OFF_INSIDE = 27       # payload byte inside PRINT@23 (not an operand start)
OFF_MENU_FIXED0 = 29  # operand 0 of VERTICAL_MENU@28, code 0x00 (not a string)
OFF_MENU_COUNT = 35   # count string of VERTICAL_MENU@28 (spec only)
OFF_PRINT2 = 39       # string under PRINT@38 (spec only)
OFF_EXIT = 42

TEXT_A = "ALPHA ONE"
TEXT_B = "BETA COUNT"
TEXT_C = "GAMMA PRINT"
TEXT_D = "INSIDE"
TEXT_E = "NOT A STRING"


def install_with(tmp: Path, blocks: list[tuple[int, bytes]], name: str = "ECL7.DAX") -> Path:
    install = tmp / "data" / "install"
    install.mkdir(parents=True, exist_ok=True)
    (install / name).write_bytes(make_dax(blocks))
    return install


def base_install(tmp: Path) -> Path:
    return install_with(tmp, [(7, BLOCK_C)])


def gate_doc(strings: list[dict], schema: str = "openua.por-text-gate") -> dict:
    return {"schema": schema, "accepted": False, "playable": False, "strings": strings}


def gstr(text: str, off: int, block: int = 7, archive: str = ARCH, cells=("ev#1",),
         framing: str = "spec-menus-only") -> dict:
    return {"text": text, "framing": framing, "cells": list(cells),
            "sources": [{"archive": archive, "block_id": block, "operand_offset": off,
                         "framing": framing, "framings": ["spec-menus"]}]}


def write_gate(path: Path, strings: list[dict], schema: str = "openua.por-text-gate") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(gate_doc(strings, schema)), encoding="utf-8")
    return path


def default_gate(tmp: Path) -> Path:
    """Five strings: A (PRINT, both framings), B (menu count, spec only), C (PRINT2,
    spec only), D (inside an instruction), E (menu operand that is not a string)."""
    return write_gate(tmp / "data" / "gate" / "g1.json", [
        gstr(TEXT_A, OFF_PRINT, framing="conservative"),
        gstr(TEXT_B, OFF_MENU_COUNT),
        gstr(TEXT_C, OFF_PRINT2),
        gstr(TEXT_D, OFF_INSIDE),
        gstr(TEXT_E, OFF_MENU_FIXED0),
    ])


def run_main(argv: list[str]) -> int:
    return sc.main(argv)


def run_default(tmp: Path, name: str = "run1") -> tuple[int, Path]:
    out = tmp / "data" / name
    rc = run_main(["--install", str(base_install(tmp)),
                   "--gate-json", str(default_gate(tmp)), "--out", str(out)])
    return rc, out


def load(out: Path) -> dict:
    return json.loads((out / "string-context.json").read_text(encoding="utf-8"))


def unit(doc: dict, off: int, block: int = 7) -> dict:
    return next(u for u in doc["strings"] if u["operand_offset"] == off and u["block_id"] == block)


@pytest.fixture
def doc(tmp_path):
    rc, out = run_default(tmp_path)
    assert rc == 0
    return load(out)


def walk_rec(u: dict, framing: str) -> dict:
    return u["by_framing"][framing]


# --------------------------------------------------------------------------
# Owner and neighbours under both framings
# --------------------------------------------------------------------------


def test_print_string_owner_is_the_same_under_both_framings(doc):
    u = unit(doc, OFF_PRINT)
    for f in (CONS, SPEC):
        r = walk_rec(u, f)
        assert r["status"] == "owned"
        assert r["owner"]["opcode"] == "0x11"
        assert r["owner"]["mnemonic"] == "PRINT"
        assert r["owner"]["offset"] == 23
        assert r["slot"] == {"kind": "operand", "index": 0}


def test_operand_header_bytes_and_declared_length(doc):
    r = walk_rec(unit(doc, OFF_PRINT), CONS)
    assert r["operand"]["offset"] == 24
    assert r["operand"]["header_hex"] == "80 02"
    assert r["operand"]["declared_length"] == 2


def test_neighbours_under_conservative_stop_reason_is_named(doc):
    r = walk_rec(unit(doc, OFF_PRINT), CONS)
    assert r["before"]["opcode"] == "0x0D" and r["before"]["mnemonic"] == "APPROACH"
    assert r["before"]["offset"] == 22
    assert r["after"]["reached"] is False
    assert "ambiguous-framing" in r["after"]["reason"]
    assert "28" in r["after"]["reason"] and "0x15" in r["after"]["reason"]


def test_neighbours_under_spec_menus_after_is_the_menu(doc):
    r = walk_rec(unit(doc, OFF_PRINT), SPEC)
    assert r["before"]["opcode"] == "0x0D"
    assert r["after"]["opcode"] == "0x15"
    assert r["after"]["mnemonic"] == "VERTICAL_MENU"
    assert r["after"]["offset"] == 28


def test_count_string_is_owned_by_the_menu_only_under_spec(doc):
    u = unit(doc, OFF_MENU_COUNT)
    r = walk_rec(u, SPEC)
    assert r["status"] == "owned"
    assert r["owner"]["opcode"] == "0x15"
    assert r["owner"]["mnemonic"] == "VERTICAL_MENU"
    assert r["owner"]["offset"] == 28
    assert r["slot"] == {"kind": "count", "index": 0}
    assert r["operand"]["header_hex"] == "80 01"


def test_string_past_the_conservative_walk_stop_is_not_reached(doc):
    r = walk_rec(unit(doc, OFF_MENU_COUNT), CONS)
    assert r["status"] == "not-reached"
    assert r["walk"]["stop_kind"] == "ambiguous-framing"
    assert r["walk"]["stop_offset"] == 28
    assert r["walk"]["stop_opcode"] == "0x15"
    assert "owner" not in r or r["owner"] is None


def test_string_under_a_later_print_has_menu_before_and_exit_after(doc):
    u = unit(doc, OFF_PRINT2)
    assert walk_rec(u, CONS)["status"] == "not-reached"
    r = walk_rec(u, SPEC)
    assert r["status"] == "owned"
    assert r["owner"]["opcode"] == "0x11" and r["owner"]["offset"] == 38
    assert r["before"]["opcode"] == "0x15" and r["before"]["offset"] == 28
    assert r["after"]["opcode"] == "0x00" and r["after"]["mnemonic"] == "EXIT"
    assert r["after"]["offset"] == OFF_EXIT


def test_offset_inside_an_instruction_is_not_an_owner(doc):
    u = unit(doc, OFF_INSIDE)
    for f in (CONS, SPEC):
        r = walk_rec(u, f)
        assert r["status"] == "inside-instruction"
        assert r["owner"]["opcode"] == "0x11" and r["owner"]["offset"] == 23
        assert r["slot"] is None


def test_menu_operand_that_is_not_a_string_is_reported_as_such(doc):
    u = unit(doc, OFF_MENU_FIXED0)
    r = walk_rec(u, SPEC)
    assert r["status"] == "operand-not-string"
    assert r["owner"]["opcode"] == "0x15"
    assert r["slot"] == {"kind": "operand", "index": 0}
    assert walk_rec(u, CONS)["status"] == "not-reached"


def test_status_counts_per_framing(doc):
    c = doc["counts"]["status"]
    assert c[CONS] == {"owned": 1, "inside-instruction": 1, "not-reached": 3}
    assert c[SPEC] == {"owned": 3, "inside-instruction": 1, "operand-not-string": 1}


# --------------------------------------------------------------------------
# Bytes shown: 12 before, masked payloads and undecoded bytes, no payload hex
# --------------------------------------------------------------------------


def test_window_masks_payload_bytes_and_shows_undecoded_as_question_marks(doc):
    u = unit(doc, OFF_MENU_COUNT)
    # spec: bytes 23..34. 26 and 27 are PRINT@23's payload (AA BB) -> "--".
    assert walk_rec(u, SPEC)["window_before"] == \
        "11 80 02 -- -- 15 00 00 00 00 00 01"
    # conservative: decoded region ends at 28, so 28..34 are not walked -> "??".
    assert walk_rec(u, CONS)["window_before"] == \
        "11 80 02 -- -- ?? ?? ?? ?? ?? ?? ??"


def test_window_is_exactly_twelve_bytes(doc):
    for f in (CONS, SPEC):
        for u in doc["strings"]:
            r = walk_rec(u, f)
            if "window_before" in r:
                assert len(r["window_before"].split()) == 12


def test_no_payload_bytes_appear_in_any_window(doc):
    # The payloads are AA BB, CC and DD. None may appear as a hex token in a window.
    for u in doc["strings"]:
        for f in (CONS, SPEC):
            win = walk_rec(u, f).get("window_before", "")
            for tok in win.split():
                assert tok not in ("aa", "bb", "cc", "dd")


def test_header_bytes_are_only_the_code_byte_and_declared_length(doc):
    r = walk_rec(unit(doc, OFF_PRINT2), SPEC)
    assert r["operand"]["header_hex"] == "80 01"
    assert r["operand"]["declared_length"] == 1


# --------------------------------------------------------------------------
# Summary, grouping and owner differences
# --------------------------------------------------------------------------


def test_summary_table_counts(doc):
    rows = {r["opcode"]: r for r in doc["opcode_table"]}
    assert set(rows) == {"0x11", "0x15"}
    p = rows["0x11"]
    assert p["mnemonic"] == "PRINT"
    assert p["strings_owned"] == 2          # A (both) and C (spec only)
    assert p["distinct_blocks"] == 1
    assert p["per_framing"] == {CONS: 1, SPEC: 2}
    assert p["framings_reaching"] == [CONS, SPEC]
    m = rows["0x15"]
    assert m["mnemonic"] == "VERTICAL_MENU"
    assert m["strings_owned"] == 1
    assert m["per_framing"] == {CONS: 0, SPEC: 1}
    assert m["framings_reaching"] == [SPEC]


def test_strings_owned_by_different_opcodes_are_listed_separately(tmp_path):
    rc, out = run_default(tmp_path)
    assert rc == 0
    d = load(out)
    ops = {u["operand_offset"]: walk_rec(u, SPEC).get("owner", {}).get("opcode")
           for u in d["strings"]}
    assert ops[OFF_PRINT] == "0x11"
    assert ops[OFF_MENU_COUNT] == "0x15"
    md = (out / "string-context.md").read_text(encoding="utf-8")
    assert "| 0x11 | PRINT |" in md and "| 0x15 | VERTICAL_MENU |" in md
    assert md.index("| 0x11 | PRINT |") < md.index("| 0x15 | VERTICAL_MENU |")


def test_owner_differs_lists_exactly_the_units_with_different_owners(doc):
    assert doc["owner_differs"] == [
        "ECL7.DAX/7@%d" % OFF_MENU_FIXED0,
        "ECL7.DAX/7@%d" % OFF_MENU_COUNT,
        "ECL7.DAX/7@%d" % OFF_PRINT2,
    ]
    u = unit(doc, OFF_PRINT)
    assert u["owner_differs"] is False and u["owner_difference"] is None
    assert unit(doc, OFF_INSIDE)["owner_differs"] is False


def test_owner_difference_text_names_both_framings(doc):
    text = unit(doc, OFF_MENU_COUNT)["owner_difference"]
    assert "conservative: not-reached" in text
    assert "spec-menus: 0x15 VERTICAL_MENU @28" in text


def test_summary_counts_in_json(doc):
    c = doc["counts"]
    assert c["units"] == 5
    assert c["distinct_texts"] == 5
    assert c["owner_differs"] == 3


# --------------------------------------------------------------------------
# Gate union, conflicts and schema refusals
# --------------------------------------------------------------------------


def test_union_over_two_gate_files_deduplicates_the_same_key(tmp_path):
    g1 = write_gate(tmp_path / "data" / "gate" / "g1.json",
                    [gstr(TEXT_A, OFF_PRINT, cells=("ev#1",))])
    g2 = write_gate(tmp_path / "data" / "gate" / "g2.json",
                    [gstr(TEXT_A, OFF_PRINT, cells=("ev#9",)),
                     gstr(TEXT_C, OFF_PRINT2, cells=("ev#9",))])
    out = tmp_path / "data" / "union"
    rc = run_main(["--install", str(base_install(tmp_path)), "--gate-json", str(g1),
                   "--gate-json", str(g2), "--out", str(out)])
    assert rc == 0
    d = load(out)
    assert d["counts"]["units"] == 2
    assert d["counts"]["distinct_texts"] == 2
    a = unit(d, OFF_PRINT)
    assert a["cells"] == ["ev#1", "ev#9"]
    assert a["gate_files"] == ["g1.json", "g2.json"]
    assert [f["file"] for f in d["inputs"]["gate_json"]] == ["g1.json", "g2.json"]


def test_same_key_with_two_texts_across_gate_files_is_refused(tmp_path):
    g1 = write_gate(tmp_path / "data" / "gate" / "g1.json", [gstr(TEXT_A, OFF_PRINT)])
    g2 = write_gate(tmp_path / "data" / "gate" / "g2.json", [gstr(TEXT_B, OFF_PRINT)])
    out = tmp_path / "data" / "conflict"
    rc = run_main(["--install", str(base_install(tmp_path)), "--gate-json", str(g1),
                   "--gate-json", str(g2), "--out", str(out)])
    assert rc == 2
    assert not out.exists()


def test_wrong_gate_schema_is_refused(tmp_path):
    g = write_gate(tmp_path / "data" / "gate" / "g.json", [gstr(TEXT_A, OFF_PRINT)],
                   schema="openua.something-else")
    out = tmp_path / "data" / "o"
    assert run_main(["--install", str(base_install(tmp_path)), "--gate-json", str(g),
                     "--out", str(out)]) == 2
    assert not out.exists()


def test_bad_archive_name_in_gate_is_refused(tmp_path):
    g = write_gate(tmp_path / "data" / "gate" / "g.json",
                   [gstr(TEXT_A, OFF_PRINT, archive="ECL9.DAX")])
    out = tmp_path / "data" / "o"
    assert run_main(["--install", str(base_install(tmp_path)), "--gate-json", str(g),
                     "--out", str(out)]) == 2


def test_string_without_sources_is_refused(tmp_path):
    bad = {"text": TEXT_A, "framing": "conservative", "cells": [], "sources": []}
    g = write_gate(tmp_path / "data" / "gate" / "g.json", [bad])
    out = tmp_path / "data" / "o"
    assert run_main(["--install", str(base_install(tmp_path)), "--gate-json", str(g),
                     "--out", str(out)]) == 2


def test_missing_gate_json_is_refused(tmp_path):
    out = tmp_path / "data" / "o"
    rc = run_main(["--install", str(base_install(tmp_path)),
                   "--gate-json", str(tmp_path / "data" / "gate" / "nope.json"),
                   "--out", str(out)])
    assert rc == 2 and not out.exists()


# --------------------------------------------------------------------------
# Install, archive and block refusals
# --------------------------------------------------------------------------


def test_missing_archive_for_a_gate_area_is_refused(tmp_path):
    install = install_with(tmp_path, [(7, BLOCK_C)], name="ECL2.DAX")
    out = tmp_path / "data" / "o"
    rc = run_main(["--install", str(install), "--gate-json", str(default_gate(tmp_path)),
                   "--out", str(out)])
    assert rc == 2 and not out.exists()


def test_missing_install_folder_is_refused(tmp_path):
    out = tmp_path / "data" / "o"
    rc = run_main(["--install", str(tmp_path / "data" / "nope"),
                   "--gate-json", str(default_gate(tmp_path)), "--out", str(out)])
    assert rc == 2 and not out.exists()


def test_corrupt_container_is_refused_not_crashed(tmp_path):
    install = tmp_path / "data" / "install"
    install.mkdir(parents=True)
    (install / "ECL7.DAX").write_bytes(b"\x03\x00garbage-not-a-dax")
    out = tmp_path / "data" / "o"
    rc = run_main(["--install", str(install), "--gate-json", str(default_gate(tmp_path)),
                   "--out", str(out)])
    assert rc == 2 and not out.exists()


def test_ambiguous_block_id_is_a_unit_status_not_a_crash(tmp_path):
    install = install_with(tmp_path, [(7, BLOCK_C), (9, BLOCK_C), (9, BLOCK_C)])
    g = write_gate(tmp_path / "data" / "gate" / "g.json",
                   [gstr(TEXT_A, OFF_PRINT), gstr(TEXT_B, 24, block=9)])
    out = tmp_path / "data" / "amb"
    assert run_main(["--install", str(install), "--gate-json", str(g), "--out", str(out)]) == 0
    d = load(out)
    bad = unit(d, 24, block=9)
    assert bad["block_status"] == "block-undecodable"
    assert "ambiguous" in bad["block_reason"]
    assert walk_rec(bad, CONS)["status"] == "block-undecodable"
    assert walk_rec(unit(d, OFF_PRINT), SPEC)["status"] == "owned"


# --------------------------------------------------------------------------
# Output location refusals
# --------------------------------------------------------------------------


def test_output_without_a_data_ancestor_is_refused(tmp_path):
    out = tmp_path / "results"
    rc = run_main(["--install", str(base_install(tmp_path)),
                   "--gate-json", str(default_gate(tmp_path)), "--out", str(out)])
    assert rc == 2 and not out.exists()


def test_output_inside_the_install_is_refused(tmp_path):
    install = base_install(tmp_path)
    out = install / "inside"
    rc = run_main(["--install", str(install), "--gate-json", str(default_gate(tmp_path)),
                   "--out", str(out)])
    assert rc == 2 and not out.exists()


def test_output_inside_the_gate_json_folder_is_refused(tmp_path):
    gate = default_gate(tmp_path)
    out = gate.parent / "run-out"
    rc = run_main(["--install", str(base_install(tmp_path)), "--gate-json", str(gate),
                   "--out", str(out)])
    assert rc == 2 and not out.exists()


def test_gate_json_is_required_by_the_argument_parser(tmp_path):
    with pytest.raises(SystemExit):
        run_main(["--install", str(base_install(tmp_path)), "--out",
                  str(tmp_path / "data" / "o")])


# --------------------------------------------------------------------------
# Outputs: schema, markdown, determinism, install untouched
# --------------------------------------------------------------------------


def test_json_schema_status_and_playable_false(doc):
    assert doc["schema"] == "openua.por-string-context"
    assert doc["version"] == 1
    assert doc["status"] == "observation-only"
    assert doc["playable"] is False
    assert doc["accepted"] is False
    assert doc["runtime_verified"] is False
    assert doc["inputs"]["framings"] == [CONS, SPEC]


def test_markdown_status_line_caveats_and_table_headers(tmp_path):
    rc, out = run_default(tmp_path)
    md = (out / "string-context.md").read_text(encoding="utf-8")
    assert "OBSERVATION-ONLY EVIDENCE TABLE" in md
    assert "playable: false" in md
    assert "| opcode | mnemonic | strings owned | distinct blocks | framing(s) reaching it |" in md
    assert "NOT proof of the opcode's semantics" in md
    assert "shows that the framing is wrong" in md
    assert "not-reached" in md
    assert "| 0x11 | PRINT | 2 | 1 | conservative 1, spec-menus 2 |" in md
    assert "| 0x15 | VERTICAL_MENU | 1 | 1 | spec-menus 1 |" in md


def test_markdown_cuts_text_to_forty_and_json_keeps_it_all(tmp_path):
    long_text = "THIS IS A DELIBERATELY LONG STRING OF SIXTY CHARACTERS OR MORE HERE!"
    assert len(long_text) > 40
    g = write_gate(tmp_path / "data" / "gate" / "g.json", [gstr(long_text, OFF_PRINT)])
    out = tmp_path / "data" / "long"
    assert run_main(["--install", str(base_install(tmp_path)), "--gate-json", str(g),
                     "--out", str(out)]) == 0
    md = (out / "string-context.md").read_text(encoding="utf-8")
    assert long_text not in md
    assert long_text[:40] in md
    assert load(out)["strings"][0]["text"] == long_text


def test_outputs_are_deterministic_and_path_free(tmp_path):
    rc1, out1 = run_default(tmp_path, "a")
    rc2, out2 = run_default(tmp_path, "b")
    assert rc1 == rc2 == 0
    j1 = (out1 / "string-context.json").read_bytes()
    j2 = (out2 / "string-context.json").read_bytes()
    m1 = (out1 / "string-context.md").read_bytes()
    m2 = (out2 / "string-context.md").read_bytes()
    assert j1 == j2 and m1 == m2
    root = str(tmp_path)
    assert root.encode() not in j1 and root.encode() not in m1
    assert b"\\\\" not in j1
    assert b"G:" not in j1


def test_install_is_never_written(tmp_path):
    install = base_install(tmp_path)

    def snap():
        return {p.name: (p.read_bytes(), p.stat().st_mtime_ns)
                for p in sorted(install.rglob("*")) if p.is_file()}

    before = snap()
    rc = run_main(["--install", str(install), "--gate-json", str(default_gate(tmp_path)),
                   "--out", str(tmp_path / "data" / "clean")])
    assert rc == 0
    assert snap() == before


def test_raw_json_carries_no_payload_bytes_except_windows(doc):
    # The only raw-byte fields are window_before (masked) and operand header_hex.
    text = json.dumps(doc)
    assert '"aa bb"' not in text and "aa bb" not in text.lower().replace("-- --", "")


# --------------------------------------------------------------------------
# Real data (skips without the install and the gate JSON). Structure only.
# --------------------------------------------------------------------------


@pytest.mark.skipif(not REAL_INSTALL.is_dir() or not REAL_GATE.is_file(),
                    reason="retail install or gate-reload1 text-gate.json not present")
def test_real_gate_accounts_for_fourteen_strings(tmp_path):
    out = tmp_path / "data" / "real"
    rc = run_main(["--install", str(REAL_INSTALL), "--gate-json", str(REAL_GATE),
                   "--out", str(out)])
    assert rc == 0
    d = load(out)
    assert d["counts"]["distinct_texts"] == 14
    assert d["counts"]["units"] == 14
    for u in d["strings"]:
        assert set(u["by_framing"]) == {CONS, SPEC}
