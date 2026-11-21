"""Tests for tools/por_save_loader_trace.py (PoR save-loader trace, GAME.OVR:0x1F42C).

Synthetic cases assemble tiny routines from the exact retail encodings, so the
trace logic is checked without the install. The retail class runs only when the
local install is present and is skipped otherwise. Retail assertions are the
instruction facts in docs/por-save-loader-trace.md, nothing about save-file meaning.
"""
import hashlib
import json
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
import por_save_loader_trace as trace_tool  # noqa: E402

RETAIL = Path(os.environ.get("OPENUA_POR_INSTALL") or "G:/Games/Pool of Radiance/POOLRAD")
RETAIL_ENTRY = 0x1F42C
RETAIL_RETF = 0x1F562
RETAIL_LITERAL = 0x1F565

# push bp; mov bp,sp; les di,[bp+6]; mov byte es:[di+0xBF],0xFF;
# mov ax,[0x5D96]; mov [0x5D92],ax; retf 4
FIELD_ROUTINE = bytes.fromhex(
    "55 89 e5 c4 7e 06 26 c6 85 bf 00 ff a1 96 5d a3 92 5d ca 04 00")

# A flag-array fill and an indexed store, shaped like the retail owner:
# lea di,[bp-12]; push ss; push di; mov ax,N; push ax; mov al,0; push ax;
# call far 0000:0000; les di,[bp-4]; cmp byte es:[di+0xBF],8;
# mov byte [bp+di-12],1; mov sp,bp; pop bp; retf 4
def flag_routine(count: int) -> bytes:
    return bytes.fromhex(
        "55 89 e5 83 ec 10 8d 7e f4 16 57 b8 %02x 00 50 b0 00 50 9a 00 00 00 00"
        " c4 7e fc 26 80 bd bf 00 08 c6 43 f4 01 89 ec 5d ca 04 00" % count)


def routine_at(payload: bytes, base: int = 0x40) -> bytes:
    return b"\x00" * base + payload + b"\x00" * 16


def test_field_routine_fields_and_globals():
    data = routine_at(FIELD_ROUTINE)
    t = trace_tool.trace(data, 0x40)
    assert t["ends_at_retf"] is True
    assert t["last_off"] == 0x40 + len(FIELD_ROUTINE) - 3
    assert t["last_imm"] == 4
    assert t["diagnostics"] == []
    assert set(t["record_fields"]) == {"0xBF"}
    assert [r["access"] for r in t["record_fields"]["0xBF"]] == ["write"]
    assert set(t["dgroup_globals"]) == {"0x5D92", "0x5D96"}
    assert t["far_calls"] == []
    assert t["flag_store_hazards"] == []


def test_flag_store_index_8_aliases_bp_minus_4():
    data = routine_at(flag_routine(8))
    t = trace_tool.trace(data, 0x40)
    assert t["ends_at_retf"] is True
    assert t["slot_cap"] == 8
    assert len(t["far_calls"]) == 1
    assert t["far_calls"][0]["buffer_bp_disp"] == -12
    assert t["far_calls"][0]["buffer_count_imm"] == 8
    haz = t["flag_store_hazards"]
    assert len(haz) == 1
    assert haz[0]["index"] == 8 and haz[0]["bp_disp"] == -4
    # The aliased bytes are the locals referenced at bp-4 (the les cursor, in the retail owner).
    assert haz[0]["aliased_bp_refs"]


def test_hazard_disappears_when_buffer_covers_cap():
    # With a 9-byte buffer the index domain 0..8 stays in range.
    t = trace_tool.trace(routine_at(flag_routine(9)), 0x40)
    assert t["flag_store_hazards"] == []


def test_missing_retf_is_a_diagnostic():
    data = routine_at(bytes.fromhex("55 89 e5 90 90"))
    t = trace_tool.trace(data, 0x40)
    assert t["ends_at_retf"] is False
    assert any("did not reach" in d for d in t["diagnostics"])


def test_undecodable_opcode_is_a_diagnostic():
    data = routine_at(bytes.fromhex("55 0f 00"))
    t = trace_tool.trace(data, 0x40)
    assert any("decode-error" in d for d in t["diagnostics"])
    assert t["ends_at_retf"] is False


def test_trace_is_deterministic():
    data = routine_at(flag_routine(8))
    a = json.dumps(trace_tool.trace(data, 0x40), sort_keys=True)
    b = json.dumps(trace_tool.trace(data, 0x40), sort_keys=True)
    assert a == b


def test_no_save_claims_in_synthetic_output():
    doc = {"trace": trace_tool.trace(routine_at(FIELD_ROUTINE), 0x40)}
    text = trace_tool.render_report({
        **doc, "status": trace_tool.STATUS, "install_unchanged": True,
        "pins_match": {"GAME.OVR": True}, "literal_block": {}, "diagnostics": [],
    })
    assert "No save-file offset or length" in text
    assert "playable" in text


def test_refuses_output_outside_data_work(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    rc = trace_tool.main(["--install", str(install), "-o", str(tmp_path / "out")])
    assert rc == 2


def test_refuses_output_inside_install(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    rc = trace_tool.main(["--install", str(install), "-o", str(install / "out")])
    assert rc == 2


def test_refuses_unpinned_install(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    for name in trace_tool.PINS:
        (install / name).write_bytes(b"not the retail bytes")
    out = trace_tool.DATA_WORK / "por-save-loader-trace" / "pytest-refusal"
    rc = trace_tool.main(["--install", str(install), "-o", str(out)])
    assert rc == 2
    assert not out.exists()


@pytest.fixture(scope="module")
def retail_doc(tmp_path_factory):
    if not (RETAIL / "GAME.OVR").is_file():
        pytest.skip("retail PoR install not present (set OPENUA_POR_INSTALL)")
    out = tmp_path_factory.mktemp("por-save-loader-trace")
    d, code = trace_tool.probe(RETAIL, out)
    trace_tool.write_outputs(d, out)
    assert code == 0
    return d


@pytest.fixture(scope="module")
def doc(retail_doc):
    return retail_doc


class TestRetail:
    def test_pins_and_install_unchanged(self, doc):
        assert all(doc["pins_match"].values())
        assert doc["install_unchanged"] is True
        assert doc["hashes_before"] == doc["hashes_after"]

    def test_claims_are_negative(self, doc):
        assert doc["playable"] is False
        assert doc["mappings"] == []
        assert doc["save_offsets_proven"] == []
        assert doc["save_lengths_proven"] == []
        assert doc["area_fields"] == "unknown"

    def test_routine_decodes_to_retf4(self, doc):
        t = doc["trace"]
        assert t["entry"] == RETAIL_ENTRY
        assert t["ends_at_retf"] is True
        assert t["last_off"] == RETAIL_RETF
        assert t["last_imm"] == 4
        assert t["instruction_count"] == 99
        assert t["diagnostics"] == []

    def test_literal_block_bytes_and_no_reference(self):
        data = (RETAIL / "GAME.OVR").read_bytes()
        assert data[RETAIL_LITERAL:RETAIL_LITERAL + 7] == b"\x06savgam"
        t = trace_tool.trace(data, RETAIL_ENTRY)
        assert t["literal_block_refs"] == []
        assert t["string_cs_imm"] == 0x1426

    def test_three_far_calls_with_literals(self, doc):
        calls = [(c["off"], c["seg"], c["off16"]) for c in doc["trace"]["far_calls"]]
        assert calls == [(0x1F4B0, 0x0AF8, 0x16A8), (0x1F4D8, 0x0AF8, 0x0DC0), (0x1F55A, 0x00AC, 0x0025)]
        assert all(c["resolution"].startswith("unresolved") for c in doc["trace"]["far_calls"])

    def test_record_fields_and_globals(self, doc):
        t = doc["trace"]
        assert set(t["record_fields"]) == {"0xBF", "0x104", "0x106", "0x67C"}
        assert set(t["dgroup_globals"]) >= {"0x5D92", "0x5D96", "0x49D6"}

    def test_flag_store_hazard_at_index_8(self, doc):
        haz = doc["trace"]["flag_store_hazards"]
        assert [(h["store_off"], h["index"], h["bp_disp"]) for h in haz] == [(0x1F4EB, 8, -4)]
        assert doc["trace"]["slot_cap"] == 8

    def test_snapshot_hashes_match_pins(self, doc):
        for name, (size, sha) in trace_tool.PINS.items():
            assert doc["hashes_after"][name]["size"] == size
            assert doc["hashes_after"][name]["sha256"] == sha
