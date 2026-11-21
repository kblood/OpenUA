"""Tests for tools/por_ecl_getter_decode.py (PoR ECL getter, non-DGROUP branch).

Synthetic tests check the 16-bit decoder forms (byte strings), the refusal on an
unknown opcode, the recursive walk, the path evaluator on a tiny function laid
out like the getter, and the exit codes. Nothing here is a retail result.

The retail anchor runs only when OPENUA_POR_INSTALL names the PoR install folder
(for example G:\\Games\\Pool of Radiance\\POOLRAD). It is read-only and it asserts
the documented getter facts and the head-word results that the tool reports.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl_getter_decode as gd  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
RETAIL = os.environ.get("OPENUA_POR_INSTALL")
retail_only = pytest.mark.skipif(
    not (RETAIL and (Path(RETAIL) / gd.OVR_NAME).is_file()),
    reason="OPENUA_POR_INSTALL not set to a PoR install folder holding GAME.OVR")


def _dec(hexbytes: str, at: int = 0):
    """Decode one instruction whose bytes are ``hexbytes``, placed at file offset ``at``."""
    raw = bytes.fromhex(hexbytes.replace(" ", ""))
    data = bytes(at) + raw + bytes(8)
    return gd.decode(data, at)


# --------------------------------------------------------------------------
# Decoder forms (synthetic byte strings)
# --------------------------------------------------------------------------

@pytest.mark.parametrize("hexbytes, text", [
    ("55", "push bp"),
    ("89 e5", "mov bp, sp"),
    ("8b 46 06", "mov ax, [bp+0x6]"),
    ("81 7e 06 4b c0", "cmp [bp+0x6], 0xc04b"),
    ("a0 ad 6a", "mov al, [0x6aad]"),
    ("26 8b 85 00 6e", "mov ax, es:[di+0x6e00]"),
    ("c4 3e d2 49", "les di, [0x49d2]"),
    ("d1 e0", "shl ax, 0x1"),
    ("d1 e8", "shr ax, 0x1"),
    ("ca 02 00", "retf 0x2"),
    ("ff 76 06", "push [bp+0x6]"),
    ("0e", "push cs"),
    ("30 e4", "xor ah, ah"),
    ("3c 04", "cmp al, 0x4"),
    ("80 7e fc 00", "cmp [bp-0x4], 0x0"),
    ("c6 46 fc 00", "mov [bp-0x4], 0x0"),
    ("83 ec 06", "sub sp, 0x6"),
    ("98", "cbw"),
    ("8d 7e fc", "lea di, [bp-0x4]"),
    ("c9", "leave"),
    ("5d", "pop bp"),
])
def test_decoder_text_for_each_form(hexbytes, text):
    assert _dec(hexbytes).text() == text


def test_branch_targets_are_file_offsets():
    ins = _dec("73 40", at=0x837F)
    assert ins.name == "jnb" and ins.kind == "jcc"
    assert ins.target == 0x837F + 2 + 0x40 == 0x83C1


def test_near_call_target_matches_the_getter_listing():
    # call near at 0x82E9 with rel16 0xF8E2 (-0x71E) lands on the type selector 0x7BCE.
    ins = _dec("e8 e2 f8", at=0x82E9)
    assert ins.kind == "call" and ins.target == 0x7BCE


def test_memory_operand_segments():
    bp_read = _dec("8b 46 06")
    assert bp_read.ops[1].seg == "ss" and bp_read.ops[1].base == "bp"
    direct = _dec("a0 ad 6a")
    assert direct.ops[1].seg == "ds" and direct.ops[1].base is None and direct.ops[1].disp == 0x6AAD
    over = _dec("26 8b 85 00 6e")
    assert over.ops[1].seg == "es" and over.ops[1].ovr == "es"


@pytest.mark.parametrize("hexbytes", [
    "0f 00",        # two-byte opcode prefix: not in the 8086 table
    "82 c0 01",     # 0x82 alias of group 1: refused on purpose
    "ff 38",        # group 5 /7: not handled
    "c6 0e 00 00 00",  # group 11 with reg field 1: not handled
])
def test_unknown_forms_are_refused(hexbytes):
    with pytest.raises(gd.DecodeError):
        _dec(hexbytes)


def test_truncated_instruction_is_refused():
    # ModRM and displacement cut off at the end of the file: no padding here.
    with pytest.raises(gd.DecodeError):
        gd.decode(bytes.fromhex("81 7e"), 0)


def test_walk_follows_jumps_and_skips_unreachable_bytes():
    # 0: cmp al,0   2: jnz +2 (to 6)   4: ret   5: nop (unreachable)   6: retf 0
    data = bytes.fromhex("3c 00 75 02 c3 90 ca 00 00") + bytes(16)
    got = gd.walk(data, 0)
    assert sorted(got) == [0, 2, 4, 6]
    assert got[2].kind == "jcc" and got[2].target == 6
    assert got[6].kind == "retf"


# --------------------------------------------------------------------------
# Path evaluator on a tiny function laid out like the getter
# --------------------------------------------------------------------------

def _laid(code_hex: str, at: int = 0x100) -> bytes:
    raw = bytes.fromhex(code_hex.replace(" ", ""))
    return bytes(at) + raw + bytes(0x200)


def test_path_evaluator_symbolic_table_read():
    # push bp; mov bp,sp; mov ax,[bp+6]; shl ax,1; les di,[0x10]; add di,ax;
    # mov ax,es:[di+0x20]; mov sp,bp; pop bp; retf 2
    code = "55 89 e5 8b 46 06 d1 e0 c4 3e 10 00 03 f8 26 8b 85 20 00 89 ec 5d ca 02 00"
    data = _laid(code)
    res = gd.run_getter(data, {}, 0x30, type_store_at=-1, entry=0x100)
    assert res["status"] == "returned"
    reads = [a for a in res["accesses"] if a["kind"] == "load" and a["offset_base"]]
    assert len(reads) == 1
    assert reads[0]["offset_base"] == "DS:0x10"
    assert reads[0]["segment"] == "DS:0x12"
    assert reads[0]["offset_const"] == 2 * 0x30 + 0x20          # offset = P + 2w + 0x20
    assert res["result"] == "DS:0x12:[DS:0x10+0x80]"
    assert res["result_is_symbolic"] is True


def test_path_evaluator_reports_branch_on_symbol_as_undetermined():
    # cmp word [0x10],5 reads a DS cell the file does not hold; jz then depends on it.
    code = "55 89 e5 81 3e 10 00 05 00 74 00 5d ca 02 00"
    res = gd.run_getter(_laid(code), {}, 0x30, type_store_at=-1, entry=0x100)
    assert res["status"] == "undetermined"
    assert "symbolic" in res["reason"]


def test_path_evaluator_uninitialized_frame_slot_is_named_relative_to_bp():
    # push bp; mov bp,sp; sub sp,2; mov ax,[bp-2]; mov sp,bp; pop bp; retf 2
    code = "55 89 e5 83 ec 02 8b 46 fe 89 ec 5d ca 02 00"
    res = gd.run_getter(_laid(code), {}, 0x30, type_store_at=-1, entry=0x100)
    assert res["status"] == "returned"
    assert res["result"] == "SS:[bp-2] (uninitialized)"


# --------------------------------------------------------------------------
# Exit codes and refusals (synthetic installs in tmp_path)
# --------------------------------------------------------------------------

def _synthetic_install(tmp_path: Path, fill: bytes, extra: dict) -> Path:
    inst = tmp_path / "install"
    inst.mkdir()
    img = bytearray(fill * 0x8500)
    for off, code in extra.items():
        img[off:off + len(code)] = code
    (inst / gd.OVR_NAME).write_bytes(bytes(img))
    return inst


def test_missing_game_ovr_is_refused(tmp_path):
    inst = tmp_path / "empty"
    inst.mkdir()
    out = tmp_path / "out"
    assert gd.main(["--install", str(inst), "--out", str(out)]) == 2
    assert not out.exists()


def test_unknown_opcode_at_the_entry_is_refused(tmp_path):
    inst = _synthetic_install(tmp_path, b"\x0f", {})
    out = tmp_path / "out"
    assert gd.main(["--install", str(inst), "--out", str(out)]) == 2


def test_failed_self_check_exits_1_and_says_so(tmp_path):
    # nop...; ret at the entry and at both callees: every walk decodes, no fact matches.
    extra = {gd.GETTER_ENTRY + 1: b"\xc3", gd.TYPE_SELECTOR: b"\xc3", gd.TYPE1_HELPER: b"\xc3"}
    inst = _synthetic_install(tmp_path, b"\x90", extra)
    out = tmp_path / "out"
    assert gd.main(["--install", str(inst), "--out", str(out)]) == 1
    doc = json.loads((out / "por_ecl_getter_decode.json").read_text(encoding="utf-8"))
    assert doc["status"] == "self-check-failed"
    assert doc["self_check"]["ok"] is False
    assert doc["playable"] is False
    assert "FAILED" in (out / "por_ecl_getter_decode.md").read_text(encoding="utf-8")


def test_output_inside_repo_outside_data_is_refused(tmp_path):
    inst = _synthetic_install(tmp_path, b"\x90", {})
    bad = REPO / "tests" / "_getter_decode_refused_out"
    assert gd.main(["--install", str(inst), "--out", str(bad)]) == 2
    assert not bad.exists()


# --------------------------------------------------------------------------
# Retail anchor (gated on OPENUA_POR_INSTALL)
# --------------------------------------------------------------------------

@retail_only
def test_retail_self_check_and_head_words(tmp_path):
    install = Path(RETAIL)
    out = tmp_path / "out"
    assert gd.main(["--install", str(install), "--out", str(out)]) == 0
    doc = json.loads((out / "por_ecl_getter_decode.json").read_text(encoding="utf-8"))
    assert doc["status"] == "decoded"
    assert doc["self_check"]["ok"] is True
    ids = {c["id"]: c for c in doc["self_check"]["checks"]}
    for k in ("D1", "D2", "D3", "D4", "D5", "D6", "D7", "D8", "D9"):
        assert ids[k]["ok"] is True, k
    assert [h["class"] for h in doc["head_words"]] == [0, 0, 0, 1]
    results = {h["word"]: h["result"] for h in doc["head_words"]}
    assert results["0x4a34"] == "DS:0x49d4:[DS:0x49d2+0x268]"
    assert results["0x4a35"] == "DS:0x49d4:[DS:0x49d2+0x26a]"
    assert results["0x4ae7"] == "DS:0x49d4:[DS:0x49d2+0x3ce]"
    assert results["0x6dd2"] == "DS:0x49d8:[DS:0x49d6+0x5a4]"
    fits = {t["class"]: t["fit"] for t in doc["table_fits"]}
    assert fits[0]["constant"] == "0x6e00" and fits[0]["k"] == 2
    assert fits[1]["constant"] == "0x2a00" and fits[1]["k"] == 2
    assert fits[3]["constant"] == "0x6700" and fits[3]["k"] == 1
    v = doc["verdict"]
    assert v["H1"]["verdict"] == "not supported"
    assert v["H2"]["verdict"] == "fits the decoded code in shape"
    assert doc["playable"] is False


@retail_only
def test_retail_outputs_carry_no_absolute_paths(tmp_path):
    install = Path(RETAIL)
    out = tmp_path / "out"
    gd.main(["--install", str(install), "--out", str(out)])
    text = (out / "por_ecl_getter_decode.json").read_text(encoding="utf-8")
    text += (out / "por_ecl_getter_decode.md").read_text(encoding="utf-8")
    assert str(install) not in text
    assert str(install.resolve()) not in text
    assert str(REPO) not in text
