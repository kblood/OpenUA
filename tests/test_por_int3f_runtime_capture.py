"""Tests for tools/por_int3f_runtime_capture.py (PoR INT 3Fh runtime-capture verifier).

The default suite uses synthetic blobs and synthetic debugger snapshot text. It does not contain
retail bytes, live memory, or captured game data. The retail test runs only when
OPENUA_POR_INSTALL names a PoR install folder; it checks the static file offsets that the live
capture was matched against, and it does not require a DOSBox-X run.
"""
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_int3f_runtime_capture as t  # noqa: E402
import por_loadpieces_handler as h  # noqa: E402

LOAD_SEG = 0x0824
LIVE_SEG = 0x131C
# A window of code the live memory holds: mov dx,imm16 (relocated segment immediate), ...
FILE_CODE = bytes.fromhex(
    "90 90 90 BA 7C 0C 8E DA FB"       # mov dx,0C7C (segment literal, relocated by LOAD_SEG)
    "B8 D0 00 83 C4 06 CF 90 90"       # mov ax,0D0 / add sp,6 / iret
)


def _snapshot(seg: int, base: int, data: bytes) -> str:
    rows = []
    for off in range(0, len(data), 16):
        chunk = data[off:off + 16]
        hexes = " ".join("%02X" % b for b in chunk)
        rows.append("%04X:%08X %s  %s" % (seg, base + off, hexes, "." * len(chunk)))
    return "----Data view (segmented)----\n" + "\n".join(rows) + "\n----Code Overview----\n"


def _start_blob(code_at: int) -> bytes:
    blob = bytearray(b"\x00" * t.START_PIN["size"])
    blob[code_at:code_at + len(FILE_CODE)] = FILE_CODE
    return bytes(blob)


def test_parse_snapshot_window_reads_only_the_requested_segment():
    text = _snapshot(LIVE_SEG, 0xD0, bytes(range(16))) + _snapshot(0x0000, 0xF0, bytes(16))
    window = t.parse_snapshot_window(text, LIVE_SEG)
    assert sorted(window) == list(range(0xD0, 0xE0))
    assert window[0xD0] == 0x00 and window[0xDF] == 0x0F


def test_parse_snapshot_window_refuses_missing_segment():
    with pytest.raises(t.CaptureError):
        t.parse_snapshot_window(_snapshot(0x1234, 0, bytes(16)), LIVE_SEG)


def test_ivt_target_is_little_endian_offset_then_segment():
    # Live IVT 3Fh after routine B's install in the retail capture shape: D7 00 1C 13 -> 131C:00D7.
    assert t.ivt_target(bytes.fromhex("D7001C13")) == (0x131C, 0x00D7)  # (segment, offset)


def test_place_window_matches_with_load_segment_relocation_and_is_unique():
    code_at = 0x400
    start = _start_blob(code_at)
    live_bytes = bytearray(FILE_CODE)
    # The loader adds the load segment to the segment-literal immediate of mov dx,imm16 (bytes 4-5).
    live_word = (0x0C7C + LOAD_SEG) & 0xFFFF
    live_bytes[4:6] = bytes([live_word & 0xFF, live_word >> 8])
    live = {0x100 + i: b for i, b in enumerate(live_bytes)}  # live segment offset 0x100 is the window start
    placed = t.place_window(start, live, LOAD_SEG)
    # File offset code_at corresponds to live offset 0x100, so the segment base is code_at - 0x100.
    assert placed["file_base_candidates"] == [code_at - 0x100]


def test_place_window_rejects_unexplained_difference():
    code_at = 0x400
    start = _start_blob(code_at)
    live = {0x100 + i: b for i, b in enumerate(FILE_CODE)}
    live[0x100 + 8] ^= 0x01  # a byte that is not a relocated immediate
    placed = t.place_window(start, live, LOAD_SEG)
    assert placed["file_base_candidates"] == []


def test_run_refuses_unpinned_start_by_default(tmp_path):
    start_path = tmp_path / "START.EXE"
    start_path.write_bytes(b"MZ" + b"\x00" * 100)
    with pytest.raises(t.CaptureError):
        t.load_start(start_path, allow_unpinned=False)
    data, pinned = t.load_start(start_path, allow_unpinned=True)
    assert pinned is False and data.startswith(b"MZ")


def test_decode_handler_reports_instructions_with_flow():
    rows = t.decode_handler(bytes.fromhex("B8D000") + bytes.fromhex("CF"), 0, 2)
    assert rows[0]["text"].startswith("mov ax")
    assert rows[1]["flow"] == "ret"  # the shared decoder marks IRET as a return flow


def test_load_segment_from_entry_cs():
    # Retail entry: the image-relative entry CS is 0x0F72; the live entry CS is 0x1796.
    assert (0x1796 - t.IMAGE_ENTRY_CS) == LOAD_SEG


RETAIL = os.environ.get("OPENUA_POR_INSTALL")


@pytest.mark.skipif(not RETAIL, reason="OPENUA_POR_INSTALL not set")
def test_retail_static_sites_match_runtime_placement():
    # The runtime capture placed routine B's window at file base 0xAC76 and routine A's at 0xA716.
    # Pin the static bytes at the install sites and the decoded handler start, not the live bytes.
    start = (Path(RETAIL) / "START.EXE").read_bytes()
    assert t.sha256(start) == t.START_PIN["sha256"]
    assert start[0xACED:0xACF5] == bytes.fromhex("BAD700B83F25CD21")   # routine B: mov dx,00D7 ...
    assert start[0xAD4D:0xAD50] == bytes.fromhex("B8D000")             # routine B handler at 00D7
    insns, err = h.linear(start, 0xA9FC, 1, stop_on_ret=False)        # routine A handler at 02E6
    assert err is None and insns[0].raw == b"\x55"                    # push bp
