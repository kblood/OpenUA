"""Tests for tools/por_gamelink.py (OpenUA-local DOSBox-X GameLink v4 client).

Everything here is synthetic. The default tests use an in-memory fake of the shared-memory
view and fake process lists, so they never open a mapping, never start DOSBox-X, never send
a key and never touch the retail install. The one Windows-only test creates its own private,
uniquely named mapping and mutex and talks to them through the real Win32 code path.
"""
import ctypes
import os
import struct
import sys
import uuid
import zlib
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_gamelink as gl  # noqa: E402


ONE = [(4242, "dosbox-x.exe")]
NONE: list = []
TWO = [(4242, "dosbox-x.exe"), (5151, "DOSBOX-X.EXE")]


def guard_sequence(*snapshots, expected_pid=None):
    """ProcessGuard whose n-th enumeration returns snapshots[n]; the last one repeats."""
    state = {"call": 0}

    def enumerate_fn():
        index = min(state["call"], len(snapshots) - 1)
        state["call"] += 1
        return list(snapshots[index])

    return gl.ProcessGuard(expected_pid=expected_pid, enumerate_fn=enumerate_fn)


def make_image(*, version=4, flags=0x03, program=b"TESTPROG", seq=1, width=2, height=1,
               fmt=1, ram_size=0x40, ram_bytes=b"", pixels=None):
    buf = bytearray(gl.RAM_DATA_OFFSET + ram_size)
    buf[0] = version
    buf[1] = flags
    buf[gl.PROGRAM_OFFSET:gl.PROGRAM_OFFSET + len(program)] = program
    struct.pack_into("<HHHBBHH", buf, gl.FRAME_OFFSET, seq, width, height, fmt, 0, 1, 1)
    if pixels is not None:
        buf[gl.FRAME_BUFFER_OFFSET:gl.FRAME_BUFFER_OFFSET + len(pixels)] = pixels
    struct.pack_into("<I", buf, gl.RAM_SIZE_OFFSET, ram_size)
    buf[gl.RAM_DATA_OFFSET:gl.RAM_DATA_OFFSET + len(ram_bytes)] = ram_bytes
    return buf


class FakeRegion:
    """In-memory stand-in for the mapped view. Mimics DOSBox-X consuming a key edge at once."""

    def __init__(self, buf, consume=True):
        self.buf = buf
        self.size = len(buf)
        self.consume = consume
        self.events = []      # key bitmaps snapshotted at each consumed input edge
        self.locks = 0
        self.after_read = None

    def lock(self, timeout):
        self.locks += 1

    def unlock(self):
        pass

    def read(self, offset, size):
        if offset < 0 or size < 0 or offset + size > self.size:
            raise gl.GameLinkError(f"fake read {offset:#x}+{size:#x} out of bounds")
        data = bytes(self.buf[offset:offset + size])
        if self.after_read is not None:
            self.after_read(self, offset)
        return data

    def write(self, offset, data):
        if offset < 0 or offset + len(data) > self.size:
            raise gl.GameLinkError(f"fake write {offset:#x} out of bounds")
        self.buf[offset:offset + len(data)] = data
        if offset == gl.INPUT_READY_OFFSET and data == b"\x01" and self.consume:
            self.events.append(bytes(self.buf[gl.INPUT_KEY_STATE_OFFSET:gl.INPUT_KEY_STATE_OFFSET + 32]))
            self.buf[gl.INPUT_READY_OFFSET] = 0

    def close(self):
        pass

    def key_bitmap(self):
        return bytes(self.buf[gl.INPUT_KEY_STATE_OFFSET:gl.INPUT_KEY_STATE_OFFSET + 32])


def make_link(buf, guard=None, consume=True):
    region = FakeRegion(buf, consume=consume)
    link = gl.GameLink(timeout=1.0, guard=guard or guard_sequence(ONE), region=region)
    return link, region


# ---------------------------------------------------------------------------
# Key encoding
# ---------------------------------------------------------------------------

def test_scancodes_match_pc_set1_for_named_keys():
    assert gl.scan_codes_for("up") == [0xC8]
    assert gl.scan_codes_for("enter") == [0x1C]
    assert gl.scan_codes_for("esc") == [0x01]
    assert gl.scan_codes_for("f1") == [0x3B]
    assert gl.scan_codes_for("f9") == [0x43]
    assert gl.scan_codes_for("f10") == [0x44]
    assert gl.scan_codes_for("f11") == [0x57]
    assert gl.scan_codes_for("ctrl+f9") == [0x1D, 0x43]
    assert gl.scan_codes_for("1") == [0x02]
    assert gl.scan_codes_for("0") == [0x0B]
    assert gl.scan_codes_for("q") == [0x10]
    assert gl.scan_codes_for("a") == [0x1E]
    assert gl.scan_codes_for("s") == [0x1F]
    assert gl.scan_codes_for("z") == [0x2C]


def test_combination_and_case_are_normalised():
    assert gl.scan_codes_for("UP+S") == [0xC8, 0x1F]
    assert gl.scan_codes_for(" up + s ") == [0xC8, 0x1F]


@pytest.mark.parametrize("spec", ["", "up++s", "+up", "nosuchkey", "up+nope"])
def test_bad_key_specs_are_rejected(spec):
    with pytest.raises(ValueError):
        gl.scan_codes_for(spec)


def test_every_scancode_fits_the_256_bit_bitmap():
    assert max(gl.SCAN_CODES.values()) < 256
    assert min(gl.SCAN_CODES.values()) >= 1


def test_key_state_sets_and_clears_the_right_bit():
    states = [0] * 8
    on = gl.key_state_with(states, 0x1E, True)  # block 0, bit 30
    assert on[0] == 1 << 30 and on[1:] == [0] * 7
    off = gl.key_state_with(on, 0x1E, False)
    assert off == [0] * 8
    up = gl.key_state_with(states, 0xC8, True)  # block 6, bit 8
    assert up[6] == 1 << 8 and sum(up) == 1 << 8


def test_key_state_refuses_out_of_range_and_bad_shapes():
    with pytest.raises(ValueError):
        gl.key_state_with([0] * 8, 256, True)
    with pytest.raises(ValueError):
        gl.key_state_with([0] * 7, 0x1E, True)


def test_pressed_scancodes_decodes_the_bitmap():
    states = gl.key_state_with(gl.key_state_with([0] * 8, 0xC8, True), 0x1F, True)
    assert gl.pressed_scancodes(struct.pack("<8I", *states)) == [0x1F, 0xC8]
    with pytest.raises(ValueError):
        gl.pressed_scancodes(b"\x00" * 31)


# ---------------------------------------------------------------------------
# Header, frame and sequence parsing
# ---------------------------------------------------------------------------

def test_header_parses_version_flags_and_program_at_documented_offsets():
    raw = bytes(make_image(version=4, flags=0x03, program=b"COMMAND")[:gl.HEADER_SIZE])
    header = gl.parse_header(raw)
    assert header == {"version": 4, "flags": 3, "program": "COMMAND"}


def test_short_header_is_incomplete():
    with pytest.raises(gl.IncompleteFrame):
        gl.parse_header(b"\x04" * 10)


def test_version_must_be_four():
    gl.require_version({"version": 4})
    with pytest.raises(gl.GameLinkRefused):
        gl.require_version({"version": 3})


def test_frame_header_round_trip():
    raw = struct.pack("<HHHBBHH", 77, 640, 400, 1, 0, 1, 1)
    meta = gl.parse_frame_header(raw)
    assert meta == {"sequence": 77, "width": 640, "height": 400, "format": 1, "par_x": 1, "par_y": 1}
    assert gl.frame_problem(meta) is None
    assert gl.frame_payload_size(meta) == 640 * 400 * 4


@pytest.mark.parametrize("override, fragment", [
    ({"format": 2}, "format"),
    ({"width": 0}, "width"),
    ({"width": gl.FRAME_MAX_WIDTH + 1}, "width"),
    ({"height": 0}, "height"),
    ({"height": gl.FRAME_MAX_HEIGHT + 1}, "height"),
])
def test_incomplete_frame_headers_are_flagged(override, fragment):
    meta = {"sequence": 1, "width": 2, "height": 2, "format": 1, "par_x": 1, "par_y": 1, **override}
    problem = gl.frame_problem(meta)
    assert problem is not None and fragment in problem
    with pytest.raises(gl.IncompleteFrame):
        gl.frame_payload_size(meta)


def test_short_frame_header_is_incomplete():
    with pytest.raises(gl.IncompleteFrame):
        gl.parse_frame_header(b"\x00" * 5)


def test_sequence_advance_is_forward_and_wraps():
    assert gl.sequence_advanced(5, 6)
    assert gl.sequence_advanced(65535, 0)
    assert gl.sequence_advanced(10, 10 + 0x7FFF)
    assert not gl.sequence_advanced(5, 5)        # same frame is stale
    assert not gl.sequence_advanced(6, 5)        # older frame is stale
    assert not gl.sequence_advanced(0, 0x8000)   # half the ring away: refuse to guess


# ---------------------------------------------------------------------------
# RAM range and PNG output
# ---------------------------------------------------------------------------

def test_ram_range_accepts_in_bounds_reads():
    gl.check_ram_range(0x10, 4, ram_size=0x40, mapped_size=gl.RAM_DATA_OFFSET + 0x40)


@pytest.mark.parametrize("address, length, ram_size, mapped, error", [
    (0x10, 0, 0x40, 10**9, ValueError),
    (0x3E, 4, 0x40, 10**9, gl.GameLinkError),
    (0, 4, 0, 10**9, gl.GameLinkError),
    (0xFFFFFFFF, 2, 0xFFFFFFFF, 10**9, ValueError),
    (0, 4, 0x40, gl.RAM_DATA_OFFSET + 2, gl.GameLinkError),
])
def test_ram_range_refusals(address, length, ram_size, mapped, error):
    with pytest.raises(error):
        gl.check_ram_range(address, length, ram_size, mapped)


def _decode_png(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    chunks = {}
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos:pos + 4])
        kind = data[pos + 4:pos + 8]
        body = data[pos + 8:pos + 8 + length]
        (crc,) = struct.unpack(">I", data[pos + 8 + length:pos + 12 + length])
        assert crc == zlib.crc32(kind + body) & 0xFFFFFFFF
        chunks.setdefault(kind, b"")
        chunks[kind] += body
        pos += 12 + length
    return chunks


def test_png_is_opaque_rgba_and_swaps_bgra_channels():
    # Two pixels, BGRA: (B=10,G=20,R=30,A=0) then (B=1,G=2,R=3,A=0).
    png = gl.png_bytes(2, 1, bytes([10, 20, 30, 0, 1, 2, 3, 0]))
    chunks = _decode_png(png)
    width, height, depth, color, _, _, _ = struct.unpack(">IIBBBBB", chunks[b"IHDR"])
    assert (width, height, depth, color) == (2, 1, 8, 6)
    raw = zlib.decompress(chunks[b"IDAT"])
    assert raw == bytes([0, 30, 20, 10, 255, 3, 2, 1, 255])


def test_png_rejects_mismatched_payload():
    with pytest.raises(ValueError):
        gl.png_bytes(2, 2, b"\x00" * 8)


def test_write_png_creates_parent_folders(tmp_path):
    out = tmp_path / "nested" / "frame.png"
    out.parent.mkdir(parents=True)
    out.write_bytes(gl.png_bytes(1, 1, b"\x00\x00\x00\x00"))
    assert out.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------------------
# Process guard (singleton hazard)
# ---------------------------------------------------------------------------

def test_dosbox_name_match_is_case_insensitive_and_narrow():
    entries = [(1, "dosbox-x.exe"), (2, "DOSBOX-X.EXE"), (3, "notepad.exe"), (4, "mydosbox.exe")]
    assert gl.dosbox_pids(entries) == [1, 2]


def test_zero_processes_refuses():
    with pytest.raises(gl.GameLinkRefused, match="no dosbox-x process"):
        gl.check_sole_dosbox([], None, "status")


def test_two_processes_refuse_even_without_a_pid():
    with pytest.raises(gl.GameLinkRefused, match="2 dosbox-x processes"):
        gl.check_sole_dosbox(TWO, None, "status")


def test_sole_process_passes_and_returns_its_pid():
    assert gl.check_sole_dosbox(ONE, None, "status") == 4242


def test_supplied_pid_must_be_the_sole_process():
    assert gl.check_sole_dosbox(ONE, 4242, "status") == 4242
    with pytest.raises(gl.GameLinkRefused, match="not PID 9999"):
        gl.check_sole_dosbox(ONE, 9999, "status")


def test_guard_refuses_before_any_shared_memory_access():
    buf = make_image()
    link, region = make_link(buf, guard=gl.ProcessGuard(enumerate_fn=lambda: NONE))
    with pytest.raises(gl.GameLinkRefused):
        link.status()
    with pytest.raises(gl.GameLinkRefused):
        link.peek(0, 1)
    with pytest.raises(gl.GameLinkRefused):
        link.frame()
    with pytest.raises(gl.GameLinkRefused):
        link.press("up")
    assert region.locks == 0
    assert region.events == []


def test_guard_refuses_input_when_no_single_process_is_running():
    buf = make_image()
    link, region = make_link(buf, guard=guard_sequence(NONE))
    with pytest.raises(gl.GameLinkRefused):
        link.press("up")
    assert region.events == []
    assert region.key_bitmap() == bytes(32)


def test_second_process_mid_press_stops_input_and_reports_the_held_key():
    buf = make_image()
    # The down edge goes out under one process; the release finds two. The release is refused,
    # so the client reports the bit it could not clear rather than sending anything more.
    link, region = make_link(buf, guard=guard_sequence(ONE, TWO))
    with pytest.raises(gl.GameLinkRefused):
        link.press("up", hold=0)
    assert gl.pressed_scancodes(region.key_bitmap()) == [0xC8]
    assert link.held_after_failure == [0xC8]


def test_read_is_discarded_when_a_foreign_process_appears_during_it():
    buf = make_image(program=b"GAMEX")
    # First check (before the read) sees one process; the post-read check sees two.
    link, _ = make_link(buf, guard=guard_sequence(ONE, TWO))
    with pytest.raises(gl.GameLinkRefused, match="after read"):
        link.status()


def test_wrong_pid_refuses_status():
    buf = make_image()
    link, region = make_link(buf, guard=gl.ProcessGuard(expected_pid=9999, enumerate_fn=lambda: ONE))
    with pytest.raises(gl.GameLinkRefused):
        link.status()
    assert region.locks == 0


def test_platform_gate_refuses_non_windows():
    with pytest.raises(gl.GameLinkRefused, match="refusing on platform 'linux'"):
        gl.require_windows("linux")
    gl.require_windows("win32")


def test_cli_refuses_with_exit_2_when_no_dosbox_is_running(monkeypatch, capsys):
    monkeypatch.setattr(gl, "list_process_entries", lambda: NONE)
    assert gl.main(["status"]) == 2
    assert "refused" in capsys.readouterr().err


def test_cli_refuses_when_pid_does_not_match(monkeypatch, capsys):
    monkeypatch.setattr(gl, "list_process_entries", lambda: ONE)
    assert gl.main(["--pid", "9999", "status"]) == 2
    assert "9999" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Client operations over the fake view
# ---------------------------------------------------------------------------

def test_status_reports_header_frame_and_ram_size():
    buf = make_image(program=b"COMMAND", seq=9, width=2, height=2, ram_size=0x40)
    link, _ = make_link(buf)
    status = link.status()
    assert status["version"] == 4
    assert status["program"] == "COMMAND"
    assert status["flags_hex"] == "0x03"
    assert status["ram_size"] == 0x40
    assert status["frame"]["sequence"] == 9
    assert status["frame_problem"] is None


def test_status_reports_an_incomplete_frame_without_raising():
    link, _ = make_link(make_image(width=0))
    assert link.status()["frame_problem"] is not None


def test_status_refuses_wrong_protocol_version():
    link, _ = make_link(make_image(version=3))
    with pytest.raises(gl.GameLinkRefused, match="version 3"):
        link.status()


def test_press_sends_edges_in_order_and_releases_in_reverse():
    link, region = make_link(make_image())
    link.press("up+s", hold=0)
    events = [gl.pressed_scancodes(e) for e in region.events]
    assert events == [[0xC8], [0x1F, 0xC8], [0xC8], []]
    assert region.key_bitmap() == bytes(32)
    assert link.held_after_failure == []


def test_press_times_out_when_the_guest_never_consumes_input():
    buf = make_image()
    link, region = make_link(buf, consume=False)  # guest never clears the ready flag
    with pytest.raises(gl.GameLinkTimeout):
        link.press("up", hold=0)
    # Release was attempted and also not consumed; the client reports the key as possibly held.
    assert link.held_after_failure == [0xC8]


def test_press_refused_mid_combo_reports_the_key_left_held():
    buf = make_image()
    # Up is sent under the sole process; the next check (for s) finds no process.
    link, region = make_link(buf, guard=guard_sequence(ONE, NONE))
    with pytest.raises(gl.GameLinkRefused):
        link.press("up+s", hold=0)
    # The release of up was refused too, so the bit is still set. The client says so.
    assert gl.pressed_scancodes(region.key_bitmap()) == [0xC8]
    assert link.held_after_failure == [0xC8]


def test_frame_returns_metadata_and_pixels():
    pixels = bytes([1, 2, 3, 0, 4, 5, 6, 0])
    link, _ = make_link(make_image(seq=3, width=2, height=1, pixels=pixels))
    meta, got = link.frame()
    assert meta == {"sequence": 3, "width": 2, "height": 1, "par_x": 1, "par_y": 1, "format": 1}
    assert got == pixels


def test_frame_waits_for_a_newer_sequence_and_refuses_stale_ones():
    link, region = make_link(make_image(seq=5))
    with pytest.raises(gl.StaleFrame):
        link.frame(after_sequence=5, wait=0)
    region.buf[gl.FRAME_OFFSET:gl.FRAME_OFFSET + 2] = struct.pack("<H", 6)
    meta, _ = link.frame(after_sequence=5, wait=0)
    assert meta["sequence"] == 6


def test_frame_refuses_incomplete_frames():
    link, _ = make_link(make_image(fmt=2))
    with pytest.raises(gl.IncompleteFrame, match="format"):
        link.frame()


def test_frame_retries_are_refused_when_sequence_moves_during_the_read():
    link, region = make_link(make_image(seq=1, width=1, height=1, pixels=b"\x00" * 4))
    bumps = {"n": 0}

    def bump_after_first_header_read(view, offset):
        if offset == gl.FRAME_OFFSET:
            bumps["n"] += 1
            if bumps["n"] == 1:
                struct.pack_into("<H", view.buf, gl.FRAME_OFFSET, 2)

    region.after_read = bump_after_first_header_read
    with pytest.raises(gl.IncompleteFrame, match="changed"):
        link.frame()


def test_peek_reads_guest_ram_bytes():
    link, _ = make_link(make_image(ram_size=0x40, ram_bytes=b"\xde\xad\xbe\xef"))
    assert link.peek(0, 4) == b"\xde\xad\xbe\xef"


def test_peek_refuses_ranges_beyond_reported_ram():
    link, _ = make_link(make_image(ram_size=0x40))
    with pytest.raises(gl.GameLinkError, match="exceeds"):
        link.peek(0x3E, 4)


def test_dump_memory_defaults_to_the_rest_of_ram_and_chunks_correctly():
    pattern = bytes(range(0x40))
    link, _ = make_link(make_image(ram_size=0x40, ram_bytes=pattern))
    assert link.dump_memory(0x10) == pattern[0x10:]
    assert link.dump_memory(0, chunk=7) == pattern


def test_dump_memory_refuses_when_start_is_beyond_ram():
    link, _ = make_link(make_image(ram_size=0x40))
    with pytest.raises(ValueError):
        link.dump_memory(0x40)


def test_dump_memory_aborts_when_ram_size_changes_mid_dump():
    pattern = bytes(range(0x40))
    buf = make_image(ram_size=0x40, ram_bytes=pattern)
    link, region = make_link(buf)
    fired = {"done": False}

    def grow_ram_after_first_data_read(view, offset):
        if offset >= gl.RAM_DATA_OFFSET and not fired["done"]:
            fired["done"] = True
            struct.pack_into("<I", view.buf, gl.RAM_SIZE_OFFSET, 0x41)

    region.after_read = grow_ram_after_first_data_read
    with pytest.raises(gl.IncompleteFrame, match="changed"):
        link.dump_memory(0, 8, chunk=4)


def test_client_has_no_mouse_or_input_path_beyond_press_and_poke():
    # Deliberate scope: guest-RAM writes exist ONLY through the guarded, windowed poke (see the
    # poke tests below); there is still no mouse or other input path.
    assert gl.GameLink.poke is not None
    assert not hasattr(gl.GameLink, "click")
    assert not hasattr(gl.GameLink, "move_mouse")


# ---------------------------------------------------------------------------
# poke: guarded, windowed guest-RAM write (synthetic; no process or mapping is touched)
# ---------------------------------------------------------------------------

POS_START, POS_LEN = 0x1B4AD, 3
GEO_START, GEO_LEN = 0x3DA10, 1024
BIG_RAM = 0x40000   # large enough for both windows; the fake view is a few MB at most


def _poke_link(guard=None, region_cls=FakeRegion):
    buf = make_image(ram_size=BIG_RAM)
    region = region_cls(buf)
    link = gl.GameLink(timeout=1.0, guard=guard or guard_sequence(ONE), region=region)
    return link, region


def _ram(region, address, length):
    return bytes(region.buf[gl.RAM_DATA_OFFSET + address:gl.RAM_DATA_OFFSET + address + length])


def test_poke_windows_are_exactly_the_position_bytes_the_geo_block_and_the_event_byte():
    assert gl.POKE_WINDOWS == ((0x1B4AD, 3), (0x3DA10, 1024), (0x1B4B1, 1))


@pytest.mark.parametrize("address,length", [
    (POS_START, POS_LEN),                 # the whole position window
    (POS_START + 2, 1),                   # its last byte
    (GEO_START, GEO_LEN),                 # the whole GEO buffer
    (GEO_START + GEO_LEN - 1, 1),         # its last byte
    (GEO_START + 10, 20),                 # a span inside the buffer
    (0x1B4B1, 1),                         # the event-id byte (the whole of its window)
])
def test_poke_allowed_ranges_are_written_and_read_back(address, length):
    link, region = _poke_link()
    data = bytes((i * 37 + 5) % 256 for i in range(length))
    assert link.poke(address, data) == data
    assert _ram(region, address, length) == data


@pytest.mark.parametrize("address,length", [
    (POS_START - 1, 1),                   # one before the position window
    (POS_START + 1, 3),                   # crosses the end of the position window
    (POS_START + POS_LEN, 1),             # first byte after it
    (GEO_START - 1, 2),                   # starts one before the GEO buffer
    (GEO_START + GEO_LEN - 1, 2),         # crosses the end of the GEO buffer
    (GEO_START + GEO_LEN, 1),             # first byte after it
    (POS_START, GEO_START - POS_START + 1),  # spans the gap between the two windows
    (0, 1),                               # guest IVT, not allowed
    (BIG_RAM - 1, 1),                     # inside RAM but outside the windows
    (0x1B4B0, 1),                         # the byte before the event-id byte
    (0x1B4B2, 1),                         # the byte after it
    (0x1B4B0, 2),                         # spans into the event-id byte from before it
    (0x1B4B1, 2),                         # spans out of it
])
def test_poke_refuses_ranges_not_inside_one_window(address, length):
    link, region = _poke_link(guard=gl.ProcessGuard(enumerate_fn=lambda: pytest.fail("guard reached")))
    before = bytes(region.buf)
    with pytest.raises(gl.GameLinkRefused, match="not entirely inside one allowed window"):
        link.poke(address, b"\xee" * length)
    assert bytes(region.buf) == before
    assert region.locks == 0


def test_poke_refuses_empty_data_before_any_access():
    link, region = _poke_link(guard=gl.ProcessGuard(enumerate_fn=lambda: pytest.fail("guard reached")))
    with pytest.raises(gl.GameLinkRefused, match="empty data"):
        link.poke(POS_START, b"")
    assert region.locks == 0


@pytest.mark.parametrize("snapshots", [NONE, TWO])
def test_poke_guard_refuses_before_the_mutex_and_writes_nothing(snapshots):
    link, region = _poke_link(guard=guard_sequence(snapshots))
    before = bytes(region.buf)
    with pytest.raises(gl.GameLinkRefused):
        link.poke(POS_START, b"\x01\x02\x03")
    assert region.locks == 0
    assert bytes(region.buf) == before


def test_poke_guard_refusal_after_the_write_says_the_write_may_have_happened():
    link, region = _poke_link(guard=guard_sequence(ONE, TWO))   # clean before, foreign process after
    with pytest.raises(gl.GameLinkRefused, match="may already have happened"):
        link.poke(POS_START, b"\x09\x08\x07")
    assert _ram(region, POS_START, POS_LEN) == b"\x09\x08\x07"


class _StubbornRegion(FakeRegion):
    """A view whose RAM writes do not stick: the read-back must catch it."""

    def write(self, offset, data):
        if offset < gl.RAM_DATA_OFFSET:
            super().write(offset, data)


def test_poke_read_back_mismatch_is_an_error():
    link, _ = _poke_link(region_cls=_StubbornRegion)
    with pytest.raises(gl.GameLinkError, match="verification failed"):
        link.poke(POS_START, b"\x01\x02\x03")


def test_poke_read_back_mismatch_carries_what_was_read_back():
    link, _ = _poke_link(region_cls=_StubbornRegion)
    with pytest.raises(gl.GameLinkReadBackError) as info:
        link.poke(0x1B4B1, b"\x2a")
    assert info.value.address == 0x1B4B1 and info.value.wrote == b"\x2a"
    assert info.value.observed == b"\x00"              # the stuck write left the old byte in place
    assert isinstance(info.value, gl.GameLinkError) and not isinstance(info.value, gl.GameLinkRefused)


def test_poke_respects_the_reported_ram_size():
    buf = make_image(ram_size=0x20000)      # too small for the GEO window (ends at 0x3DE10)
    link = gl.GameLink(timeout=1.0, guard=guard_sequence(ONE), region=FakeRegion(buf))
    with pytest.raises(gl.GameLinkError, match="exceeds reported guest RAM"):
        link.poke(GEO_START, b"\x00" * GEO_LEN)


def test_poke_problem_is_pure_and_names_the_windows():
    assert gl.poke_problem(POS_START, POS_LEN) is None
    assert gl.poke_problem(GEO_START, GEO_LEN) is None
    message = gl.poke_problem(0, 1)
    assert "0x1b4ad" in message and "0x3da10" in message
    assert gl.poke_problem(0, 0) == "poke refused: empty data; nothing to write"


def test_cli_poke_refuses_without_the_flag_and_builds_no_link(monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("no GameLink may be built without the flag")
    monkeypatch.setattr(gl, "GameLink", boom)
    monkeypatch.setattr(gl, "list_process_entries", boom)
    assert gl.main(["poke", "0x1B4AD", "010203"]) == 2
    err = capsys.readouterr().err
    assert "refused" in err and gl.POKE_FLAG in err


def test_cli_poke_refuses_outside_the_windows_before_any_access(monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("no GameLink may be built for a refused poke")
    monkeypatch.setattr(gl, "GameLink", boom)
    assert gl.main(["poke", "0x1B4AE", "010203", gl.POKE_FLAG]) == 2   # crosses the window end
    assert "not entirely inside one allowed window" in capsys.readouterr().err


def test_cli_poke_refuses_empty_and_non_hex_data(monkeypatch, capsys):
    def boom(*a, **k):
        raise AssertionError("no GameLink may be built for a refused poke")
    monkeypatch.setattr(gl, "GameLink", boom)
    assert gl.main(["poke", "0x1B4AD", "", gl.POKE_FLAG]) == 2
    assert gl.main(["poke", "0x1B4AD", "zz", gl.POKE_FLAG]) == 2
    err = capsys.readouterr().err
    assert "empty data" in err and "not a hex byte string" in err


def test_cli_poke_writes_with_the_flag_and_reports_the_verified_bytes(monkeypatch, capsys):
    buf = make_image(ram_size=BIG_RAM)
    region = FakeRegion(buf)
    monkeypatch.setattr(gl, "list_process_entries", lambda: ONE)
    monkeypatch.setattr(gl, "_Win32Region", lambda *a, **k: region)
    assert gl.main(["poke", "0x1B4AD", "0a0b0c", gl.POKE_FLAG]) == 0
    assert _ram(region, POS_START, POS_LEN) == b"\x0a\x0b\x0c"
    out = capsys.readouterr().out
    assert '"written_hex": "0a0b0c"' in out and '"verified_by_read_back": true' in out


def test_cli_poke_with_flag_still_refused_when_two_dosboxes_run(monkeypatch, capsys):
    buf = make_image(ram_size=BIG_RAM)
    region = FakeRegion(buf)
    before = bytes(buf)
    monkeypatch.setattr(gl, "list_process_entries", lambda: TWO)
    monkeypatch.setattr(gl, "_Win32Region", lambda *a, **k: region)
    assert gl.main(["poke", "0x1B4AD", "0a0b0c", gl.POKE_FLAG]) == 2
    assert bytes(buf) == before


def test_cli_screenshot_writes_png_from_fake_region(monkeypatch, tmp_path):
    pixels = bytes([9, 8, 7, 0])
    buf = make_image(seq=4, width=1, height=1, pixels=pixels)
    region = FakeRegion(buf)
    monkeypatch.setattr(gl, "list_process_entries", lambda: ONE)
    monkeypatch.setattr(gl, "_Win32Region", lambda *a, **k: region)
    out = tmp_path / "shots" / "frame.png"
    assert gl.main(["screenshot", str(out)]) == 0
    assert _decode_png(out.read_bytes())[b"IHDR"][:8] == struct.pack(">II", 1, 1)


def test_cli_stale_frame_exits_3(monkeypatch, tmp_path, capsys):
    region = FakeRegion(make_image(seq=4, width=1, height=1, pixels=b"\x00" * 4))
    monkeypatch.setattr(gl, "list_process_entries", lambda: ONE)
    monkeypatch.setattr(gl, "_Win32Region", lambda *a, **k: region)
    assert gl.main(["screenshot", str(tmp_path / "f.png"), "--after-sequence", "4"]) == 3
    assert "StaleFrame" in capsys.readouterr().err


# ---------------------------------------------------------------------------
# Windows-only: real Win32 path against a private mapping (no DOSBox-X involved)
# ---------------------------------------------------------------------------

@pytest.mark.skipif(sys.platform != "win32", reason="Win32 shared memory only")
def test_win32_path_reads_a_private_mapping_it_created():
    k = ctypes.WinDLL("kernel32", use_last_error=True)
    vp = ctypes.c_void_p
    k.CreateFileMappingW.argtypes = [vp, vp, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_wchar_p]
    k.CreateFileMappingW.restype = vp
    k.CreateMutexW.argtypes = [vp, ctypes.c_int, ctypes.c_wchar_p]
    k.CreateMutexW.restype = vp
    k.MapViewOfFile.argtypes = [vp, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]
    k.MapViewOfFile.restype = vp
    k.UnmapViewOfFile.argtypes = [vp]
    k.CloseHandle.argtypes = [vp]

    tag = uuid.uuid4().hex
    map_name = f"OPENUA_TEST_GAMELINK_MAP_{tag}"
    mutex_name = f"OPENUA_TEST_GAMELINK_MUTEX_{tag}"
    image = bytes(make_image(program=b"PRIVATE", seq=12, width=1, height=1,
                             pixels=b"\x01\x02\x03\x00", ram_size=0x40, ram_bytes=b"\xaa\xbb"))
    mapping = k.CreateFileMappingW(gl.INVALID_HANDLE_VALUE, None, 0x04, 0, len(image), map_name)
    mutex = k.CreateMutexW(None, False, mutex_name)
    assert mapping and mutex
    view = k.MapViewOfFile(mapping, 0xF001F, 0, 0, 0)
    assert view
    try:
        ctypes.memmove(view, image, len(image))
        guard = gl.ProcessGuard(enumerate_fn=lambda: ONE)
        with gl.GameLink(timeout=2.0, guard=guard, mapping_name=map_name, mutex_name=mutex_name) as link:
            assert link.region.size >= len(image)
            status = link.status()
            assert status["program"] == "PRIVATE" and status["ram_size"] == 0x40
            assert link.peek(0, 2) == b"\xaa\xbb"
            meta, pixels = link.frame()
            assert meta["sequence"] == 12 and pixels == b"\x01\x02\x03\x00"
    finally:
        k.UnmapViewOfFile(view)
        k.CloseHandle(mapping)
        k.CloseHandle(mutex)
