"""Tests for tools/por_save_record_callees_probe.py (callees of GAME.OVR:0x1F42C).

Synthetic cases check the placement arithmetic, the residue law and the fill-shape regex
without the install. The retail class runs only when the local install is present and is
skipped otherwise. Retail assertions are the byte facts and the negative verdict in
docs/por-save-record-callees.md, nothing about save-file meaning.
"""
import os
import sys
from pathlib import Path

import pytest

TESTS = os.path.dirname(__file__)
TOOLS = os.path.join(TESTS, "..", "tools")
sys.path.insert(0, TOOLS)
import por_save_record_callees_probe as probe  # noqa: E402

RETAIL = Path(os.environ.get("OPENUA_POR_INSTALL") or "G:/Games/Pool of Radiance/POOLRAD")
HAVE_RETAIL = (RETAIL / "GAME.OVR").is_file() and (RETAIL / "START.EXE").is_file()

# mov bx,sp; ss les di,[bx+8]; ss mov cx,[bx+6]; ss mov al,[bx+4]; cld; rep stosb; retf 8
FILL_BODY = bytes.fromhex("8b dc 36 c4 7f 08 36 8b 4f 06 36 8a 47 04 fc f3 aa ca 08 00")


def test_window_placement_arithmetic():
    # 0AF8 + 0x0824 = 0x131C, the quoted routine-B CS, which sits at file 0xAC76.
    assert probe.window_file(0x0AF8, 0x16A8) == 0xAC76 + 0x16A8
    assert probe.window_file(0x0AF8, 0x023F) == 0xAEB5  # the ECL target probe's window address
    assert probe.window_file(0x00AC, 0x0025) == 0x07DB


def test_zero_skew_placement_arithmetic():
    assert probe.zero_skew_file(0x0AF8, 0x023F) == 0xB3BF
    assert probe.zero_skew_file(0x0AF8, 0x16A8) == 0xC828


def test_residue_law_is_offset_mod_16():
    # A paragraph-aligned placement keeps file mod 16 equal to the offset mod 16.
    assert probe.residue_ok(0xC828, 0x16A8)
    assert not probe.residue_ok(0xC31E, 0x16A8)  # the window fill: 0xE vs 0x8
    assert probe.window_file(0x0AF8, 0x16A8) - probe.zero_skew_file(0x0AF8, 0x16A8) == -0x50A


def test_memset_shape_regex_matches_fill_body_only():
    st = b"\x00" * 16 + FILL_BODY + b"\x00" * 8
    hits = probe.memset_candidates(st)["rep_stosb_retf8_bodies"]
    assert [h["start_candidate"] for h in hits] == [16]
    assert probe.memset_candidates(b"\x8b\xdc\x90\xca\x08\x00")["rep_stosb_retf8_bodies"] == []


def test_inspect_bytes_flags_prologue_and_stub():
    st = b"\x00" * 3 + b"\x55\x89\xe5" + b"\xcd\x3f\x00" + b"\xc3" + b"\x00" * 4
    assert probe.inspect_bytes(st, 3)["prologue"] is True
    assert probe.inspect_bytes(st, 6)["stub_cd3f"] is True
    assert probe.inspect_bytes(st, 10)["after_return"] is True


def test_refuses_output_inside_install(tmp_path):
    inst = tmp_path / "POOLRAD"
    inst.mkdir()
    assert probe._refuse_out(inst / "out", inst) == "output must not be inside or contain the install"


def test_refuses_output_outside_data_work(tmp_path):
    assert probe._refuse_out(tmp_path / "out", tmp_path / "install") == "output must be under data/work"


@pytest.mark.skipif(not HAVE_RETAIL, reason="retail PoR install not present")
class TestRetail:
    @pytest.fixture(scope="class")
    @classmethod
    def result(cls):
        out = probe.DATA_WORK / "por-save-record-callees" / "retail"
        doc, code = probe.probe(RETAIL, out)
        return doc, code

    def test_pins_and_unchanged_install(self, result):
        doc, _ = result
        assert all(doc["pins_match"].values())
        assert doc["install_unchanged"] is True

    def test_call_sites_bytes_and_fixup_listing(self, result):
        doc, _ = result
        for s in doc["result"]["sites"]:
            assert s["bytes_ok"] is True
            assert s["seg_word_fixup_listed"] is True

    def test_group_containing_entry(self, result):
        doc, _ = result
        g = doc["result"]["group"]
        assert g["fileofs"] == 0x1DFE6
        assert g["overlay_rel_entry"] == 0x1446

    def test_window_fill_candidate_is_memset_shape_but_fails_residue(self, result):
        doc, _ = result
        fill = doc["result"]["sites"][0]
        win = fill["candidates"][0]
        assert win["file"] == 0xC31E
        assert win["residue_ok"] is False
        assert win["target"]["bytes"].startswith("8b dc 36 c4 7f 08")
        assert doc["result"]["fill_verdict"]["window_candidate_is_memset_shape"] is True

    def test_no_residue_consistent_fill_body(self, result):
        doc, _ = result
        assert doc["result"]["fill_verdict"]["residue_consistent_memset_bodies"] == []

    def test_verdict_is_unresolved(self, result):
        doc, code = result
        assert doc["result"]["resolved"] is False
        assert code == 1
        assert doc["save_offsets_proven"] == []
        assert doc["playable"] is False

    def test_all_windows_fail_residue(self, result):
        doc, _ = result
        for s in doc["result"]["sites"]:
            assert s["candidates"][0]["residue_ok"] is False
