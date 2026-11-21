#!/usr/bin/env python3
"""OpenUA-local DOSBox-X GameLink v4 client: status, key presses, framebuffer PNG, memory peek/dump.

Status: CLIENT ONLY. playable: false. This tool never launches DOSBox-X and never opens the
retail install. It sends a key only when the `press` subcommand is run explicitly. It writes
guest RAM only through `poke`, and `poke` is refused unless the target lies entirely inside one
of POKE_WINDOWS (the party position bytes, the decoded GEO map buffer and the event-id byte 0x1B4B1). Every poke is
read back and verified. The `poke` subcommand also needs --i-know-this-edits-emulator-ram.
This edits emulator memory of a running session only; it never touches a file on disk.

Provenance. The shared-memory and mutex names, the revision-4 record layout, the scancode
bitmap and the framebuffer format are generic DOSBox-X GameLink v4 facts. They are taken
from the read-only GoldBox client GoldBox/tools/dosbox_gamelink.py, which cites upstream
src/gamelink/gamelink.h at tag dosbox-x-v2026.07.02. Nothing title-specific (no route, no
key sequence, no program name, no frame size, no address) is used here.

Singleton hazard (read docs/por-gamelink-client.md before using this for a capture).
The mapping and mutex names are hard-coded literals, so every DOSBox-X process on the
machine shares one channel. Every read and every input operation therefore goes through
a ProcessGuard that refuses unless exactly one dosbox-x process is running (and, when
--pid is given, that process is the sole one). This narrows the risk; it does NOT prove
that the mapping belongs to that process.

Exit codes: 0 success; 1 other error; 2 refused by a guard (process count, PID, platform,
protocol version); 3 stale or incomplete frame, or a timeout waiting for the emulator.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import re
import struct
import sys
import time
import zlib
from pathlib import Path
from typing import Callable, Iterable, Optional

MAPPING_NAME = "DWD_GAMELINK_MMAP_R4"
MUTEX_NAME = "DWD_GAMELINK_MUTEX_R4"
PROTOCOL_VERSION = 4

# Frame formats: GoldBox accepts format 1 only. Its PNG writer reads each 4-byte pixel as
# B, G, R, A. That byte order is what the upstream README describes, but it has not been
# checked against upstream source in this checkout (see the claim boundary in the doc).
IMAGE_FMT_RGBA = 1
FRAME_MAX_WIDTH = 1280
FRAME_MAX_HEIGHT = 1024
FRAME_PAYLOAD = FRAME_MAX_WIDTH * FRAME_MAX_HEIGHT * 4

HEADER_SIZE = 1 + 1 + 64 + 260 + 16
PROGRAM_OFFSET = 66
PROGRAM_SIZE = 260
FRAME_OFFSET = HEADER_SIZE
FRAME_HEADER_SIZE = 12
FRAME_BUFFER_OFFSET = FRAME_OFFSET + FRAME_HEADER_SIZE
INPUT_OFFSET = FRAME_BUFFER_OFFSET + FRAME_PAYLOAD
INPUT_READY_OFFSET = INPUT_OFFSET + 8
INPUT_KEY_STATE_OFFSET = INPUT_OFFSET + 10
KEY_STATE_BYTES = 32  # 256 scancodes as eight little-endian uint32 blocks
PEEK_OFFSET = INPUT_OFFSET + 42
PEEK_LIMIT = 16 * 1024
PEEK_ADDRESS_OFFSET = PEEK_OFFSET + 4
PEEK_DATA_OFFSET = PEEK_ADDRESS_OFFSET + PEEK_LIMIT * 4
BUFFER_RECORD_SIZE = 2 + 64 * 1024
RAM_SIZE_OFFSET = PEEK_DATA_OFFSET + PEEK_LIMIT + BUFFER_RECORD_SIZE * 2 + 2
RAM_DATA_OFFSET = RAM_SIZE_OFFSET + 4

DUMP_CHUNK = 64 * 1024
ADDRESS_LIMIT = 0x1_0000_0000
# Guest-RAM ranges a poke may write, as (start, length). Three: the party position (x, y, facing
# bytes), the decoded GEO map block of the current area, and the single event-id candidate byte
# 0x1B4B1 (T2.17; written only through por_event_probe's --extra-poke). A poke must lie entirely
# inside ONE window. Anything else is refused before the process guard or the mutex is touched.
POKE_WINDOWS = ((0x1B4AD, 3), (0x3DA10, 1024), (0x1B4B1, 1))
POKE_FLAG = "--i-know-this-edits-emulator-ram"

SCAN_CODES = {
    "backspace": 0x0E, "esc": 0x01, "shift": 0x2A, "ctrl": 0x1D, "alt": 0x38,
    "enter": 0x1C, "space": 0x39, "semicolon": 0x27, "backslash": 0x2B,
    "kp_enter": 0x9C, "kp_0": 0x52, "kp_1": 0x4F, "kp_2": 0x50, "kp_3": 0x51,
    "kp_4": 0x4B, "kp_5": 0x4C, "kp_6": 0x4D, "kp_7": 0x47, "kp_8": 0x48,
    "kp_9": 0x49, "kp_period": 0x53, "insert": 0xD2, "up": 0xC8, "left": 0xCB,
    "right": 0xCD, "down": 0xD0,
}
for _index, _key in enumerate("1234567890", start=0x02):
    SCAN_CODES[_key] = _index
for _key, _scan in zip("qwertyuiop", range(0x10, 0x1A)):
    SCAN_CODES[_key] = _scan
for _key, _scan in zip("asdfghjkl", range(0x1E, 0x27)):
    SCAN_CODES[_key] = _scan
for _key, _scan in zip("zxcvbnm", range(0x2C, 0x33)):
    SCAN_CODES[_key] = _scan

# Function keys (set-1 scancodes). Needed for DOSBox-X mapper hotkeys such as the
# save/load-state keys, which GameLink delivers as mapper events in output=gamelink mode.
for _n, _scan in enumerate(range(0x3B, 0x45), start=1):
    SCAN_CODES[f"f{_n}"] = _scan
SCAN_CODES["f11"] = 0x57
SCAN_CODES["f12"] = 0x58

DOSBOX_PROCESS_PATTERN = re.compile(r"^dosbox.*\.exe$", re.IGNORECASE)


class GameLinkError(RuntimeError):
    """Any failure talking to GameLink."""


class GameLinkReadBackError(GameLinkError):
    """A poke whose read-back differs from the bytes written. `observed` is what the read-back found."""

    def __init__(self, address: int, wrote: bytes, observed: bytes):
        super().__init__(f"poke verification failed at {address:#x}: wrote {wrote.hex()}, "
                         f"read back {observed.hex()}")
        self.address = address
        self.wrote = wrote
        self.observed = observed


class GameLinkRefused(GameLinkError):
    """A guard refused the operation (platform, process count, PID, protocol version)."""


class IncompleteFrame(GameLinkError):
    """A frame header or payload is absent, malformed, or changed while it was read."""


class StaleFrame(GameLinkError):
    """No frame newer than the requested sequence arrived within the wait."""


class GameLinkTimeout(GameLinkError):
    """The mutex, the channel, or input consumption did not complete in time."""


# ---------------------------------------------------------------------------
# Pure helpers (no OS access; covered by the synthetic unit tests)
# ---------------------------------------------------------------------------

def require_windows(platform: Optional[str] = None) -> None:
    current = sys.platform if platform is None else platform
    if current != "win32":
        raise GameLinkRefused(f"GameLink is a Windows shared-memory channel; refusing on platform {current!r}")


def scan_codes_for(spec: str) -> list[int]:
    """Translate 'up', 'a', or a combination such as 'up+s' into PC scancodes."""
    names = [part.strip().lower() for part in spec.split("+")]
    if any(not name for name in names):
        raise ValueError(f"invalid key combination: {spec!r}")
    codes = []
    for name in names:
        if name not in SCAN_CODES:
            raise ValueError(f"unsupported key {name!r}; supported: {', '.join(sorted(SCAN_CODES))}")
        codes.append(SCAN_CODES[name])
    return codes


def key_state_with(states: list[int], scan_code: int, pressed: bool) -> list[int]:
    """Return a copy of the eight-block key bitmap with one scancode set or cleared."""
    if not 0 <= scan_code < 256:
        raise ValueError(f"scan code outside GameLink bitmap: {scan_code:#x}")
    if len(states) != 8:
        raise ValueError("key bitmap must have eight uint32 blocks")
    block, bit = divmod(scan_code, 32)
    out = list(states)
    mask = 1 << bit
    if pressed:
        out[block] = (out[block] | mask) & 0xFFFFFFFF
    else:
        out[block] = out[block] & ~mask & 0xFFFFFFFF
    return out


def pressed_scancodes(key_state: bytes) -> list[int]:
    """Decode a 32-byte key bitmap into the sorted list of set scancodes."""
    if len(key_state) != KEY_STATE_BYTES:
        raise ValueError("key bitmap must be 32 bytes")
    blocks = struct.unpack("<8I", key_state)
    return [block * 32 + bit for block, word in enumerate(blocks) for bit in range(32) if word >> bit & 1]


def parse_header(raw: bytes) -> dict:
    if len(raw) < HEADER_SIZE:
        raise IncompleteFrame(f"GameLink header is {len(raw)} bytes; need {HEADER_SIZE}")
    version, flags = struct.unpack_from("<BB", raw, 0)
    program_field = raw[PROGRAM_OFFSET:PROGRAM_OFFSET + PROGRAM_SIZE]
    program = program_field.split(b"\0", 1)[0].decode("ascii", errors="replace")
    return {"version": version, "flags": flags, "program": program}


def require_version(header: dict) -> None:
    if header["version"] != PROTOCOL_VERSION:
        raise GameLinkRefused(
            f"GameLink protocol version {header['version']} is not {PROTOCOL_VERSION}; refusing to read or send input"
        )


def parse_frame_header(raw: bytes) -> dict:
    if len(raw) < FRAME_HEADER_SIZE:
        raise IncompleteFrame(f"frame header is {len(raw)} bytes; need {FRAME_HEADER_SIZE}")
    seq, width, height, image_fmt, _reserved, par_x, par_y = struct.unpack("<HHHBBHH", raw[:FRAME_HEADER_SIZE])
    return {
        "sequence": seq,
        "width": width,
        "height": height,
        "format": image_fmt,
        "par_x": par_x,
        "par_y": par_y,
    }


def frame_problem(meta: dict) -> Optional[str]:
    """Return why a frame header cannot be a complete frame, or None if it can."""
    if meta["format"] != IMAGE_FMT_RGBA:
        return f"frame format {meta['format']} is not {IMAGE_FMT_RGBA}; no frame is published"
    if not 1 <= meta["width"] <= FRAME_MAX_WIDTH:
        return f"frame width {meta['width']} is outside 1..{FRAME_MAX_WIDTH}"
    if not 1 <= meta["height"] <= FRAME_MAX_HEIGHT:
        return f"frame height {meta['height']} is outside 1..{FRAME_MAX_HEIGHT}"
    return None


def frame_payload_size(meta: dict) -> int:
    problem = frame_problem(meta)
    if problem is not None:
        raise IncompleteFrame(problem)
    return meta["width"] * meta["height"] * 4


def sequence_advanced(previous: int, current: int) -> bool:
    """True when the uint16 frame sequence moved forward (wrap-aware, tiny steps only)."""
    delta = (current - previous) & 0xFFFF
    return 0 < delta < 0x8000


def check_ram_range(address: int, length: int, ram_size: int, mapped_size: int) -> None:
    if length < 1:
        raise ValueError("length must be positive")
    if not 0 <= address < ADDRESS_LIMIT:
        raise ValueError(f"address outside uint32: {address:#x}")
    if address + length > ADDRESS_LIMIT:
        raise ValueError("range exceeds uint32 address space")
    if ram_size == 0:
        raise GameLinkError("GameLink reports no guest RAM size; refusing to read")
    if address + length > ram_size:
        raise GameLinkError(f"range exceeds reported guest RAM size {ram_size:#x}")
    if RAM_DATA_OFFSET + address + length > mapped_size:
        raise GameLinkError("range extends past the mapped GameLink view; mapping is incomplete")


def poke_problem(address: int, length: int) -> Optional[str]:
    """Why a poke of `length` bytes at `address` is refused, or None if it lies entirely inside
    one POKE_WINDOWS entry. Pure: no OS access."""
    if length < 1:
        return "poke refused: empty data; nothing to write"
    for start, size in POKE_WINDOWS:
        if start <= address and address + length <= start + size:
            return None
    windows = ", ".join(f"[{start:#x}, {start + size:#x})" for start, size in POKE_WINDOWS)
    return (f"poke refused: [{address:#x}, {address + length:#x}) is not entirely inside one allowed "
            f"window ({windows})")


def png_bytes(width: int, height: int, bgra: bytes) -> bytes:
    """Encode a BGRA framebuffer as an opaque RGBA PNG using only the standard library."""
    stride = width * 4
    if width < 1 or height < 1 or len(bgra) != stride * height:
        raise ValueError("BGRA payload length does not match width and height")
    rows = bytearray()
    for y in range(height):
        row = bgra[y * stride:(y + 1) * stride]
        rgba = bytearray(stride)
        rgba[0::4] = row[2::4]  # R
        rgba[1::4] = row[1::4]  # G
        rgba[2::4] = row[0::4]  # B
        rgba[3::4] = b"\xff" * width  # opaque: GameLink leaves alpha zeroed
        rows.append(0)
        rows += rgba
    header = struct.pack(">IIBBBBB", width, height, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", header)
        + _png_chunk(b"IDAT", zlib.compress(bytes(rows)))
        + _png_chunk(b"IEND", b"")
    )


def _png_chunk(kind: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF)


def dosbox_pids(entries: Iterable[tuple[int, str]]) -> list[int]:
    return sorted(pid for pid, name in entries if DOSBOX_PROCESS_PATTERN.match(name))


def check_sole_dosbox(entries: Iterable[tuple[int, str]], expected_pid: Optional[int], context: str) -> int:
    pids = dosbox_pids(entries)
    if not pids:
        raise GameLinkRefused(f"{context} refused: no dosbox-x process is running, so the GameLink mapping may be stale")
    if len(pids) > 1:
        raise GameLinkRefused(
            f"{context} refused: {len(pids)} dosbox-x processes {pids}; GameLink's shared memory is one "
            "machine-wide singleton, so their channels collide"
        )
    if expected_pid is not None and pids[0] != expected_pid:
        raise GameLinkRefused(f"{context} refused: the sole dosbox-x process is PID {pids[0]}, not PID {expected_pid}")
    return pids[0]


# ---------------------------------------------------------------------------
# Windows access (ctypes only; resolved lazily so the module imports anywhere)
# ---------------------------------------------------------------------------

FILE_MAP_ALL_ACCESS = 0xF001F
SYNCHRONIZE = 0x00100000
MUTEX_MODIFY_STATE = 0x0001
WAIT_OBJECT_0 = 0
WAIT_ABANDONED_0 = 0x80
WAIT_TIMEOUT = 0x102
TH32CS_SNAPPROCESS = 0x00000002
ERROR_NO_MORE_FILES = 18
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value


class _ProcessEntry32W(ctypes.Structure):
    _fields_ = [
        ("dwSize", ctypes.c_uint32),
        ("cntUsage", ctypes.c_uint32),
        ("th32ProcessID", ctypes.c_uint32),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", ctypes.c_uint32),
        ("cntThreads", ctypes.c_uint32),
        ("th32ParentProcessID", ctypes.c_uint32),
        ("pcPriClassBase", ctypes.c_int32),
        ("dwFlags", ctypes.c_uint32),
        ("szExeFile", ctypes.c_wchar * 260),
    ]


class _MemoryBasicInformation(ctypes.Structure):
    _fields_ = [
        ("BaseAddress", ctypes.c_void_p),
        ("AllocationBase", ctypes.c_void_p),
        ("AllocationProtect", ctypes.c_uint32),
        ("PartitionId", ctypes.c_uint16),
        ("RegionSize", ctypes.c_size_t),
        ("State", ctypes.c_uint32),
        ("Protect", ctypes.c_uint32),
        ("Type", ctypes.c_uint32),
    ]


_KERNEL32 = None


def _kernel32():
    global _KERNEL32
    require_windows()
    if _KERNEL32 is None:
        k = ctypes.WinDLL("kernel32", use_last_error=True)
        vp = ctypes.c_void_p
        k.OpenFileMappingW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
        k.OpenFileMappingW.restype = vp
        k.MapViewOfFile.argtypes = [vp, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_uint32, ctypes.c_size_t]
        k.MapViewOfFile.restype = vp
        k.UnmapViewOfFile.argtypes = [vp]
        k.VirtualQuery.argtypes = [vp, ctypes.POINTER(_MemoryBasicInformation), ctypes.c_size_t]
        k.VirtualQuery.restype = ctypes.c_size_t
        k.OpenMutexW.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_wchar_p]
        k.OpenMutexW.restype = vp
        k.WaitForSingleObject.argtypes = [vp, ctypes.c_uint32]
        k.WaitForSingleObject.restype = ctypes.c_uint32
        k.ReleaseMutex.argtypes = [vp]
        k.ReleaseMutex.restype = ctypes.c_int
        k.CloseHandle.argtypes = [vp]
        k.CreateToolhelp32Snapshot.argtypes = [ctypes.c_uint32, ctypes.c_uint32]
        k.CreateToolhelp32Snapshot.restype = vp
        k.Process32FirstW.argtypes = [vp, ctypes.POINTER(_ProcessEntry32W)]
        k.Process32FirstW.restype = ctypes.c_int
        k.Process32NextW.argtypes = [vp, ctypes.POINTER(_ProcessEntry32W)]
        k.Process32NextW.restype = ctypes.c_int
        _KERNEL32 = k
    return _KERNEL32


def list_process_entries() -> list[tuple[int, str]]:
    """Snapshot (pid, exe name) for every process. Refuses if the snapshot is incomplete."""
    k = _kernel32()
    snapshot = k.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if snapshot is None or snapshot == INVALID_HANDLE_VALUE:
        raise GameLinkRefused(f"cannot enumerate processes (Win32 error {ctypes.get_last_error()})")
    try:
        entry = _ProcessEntry32W()
        entry.dwSize = ctypes.sizeof(entry)
        entries: list[tuple[int, str]] = []
        ok = k.Process32FirstW(snapshot, ctypes.byref(entry))
        while ok:
            entries.append((entry.th32ProcessID, entry.szExeFile))
            ok = k.Process32NextW(snapshot, ctypes.byref(entry))
        error = ctypes.get_last_error()
        if error != ERROR_NO_MORE_FILES:
            raise GameLinkRefused(f"process enumeration ended early (Win32 error {error}); refusing")
        return entries
    finally:
        k.CloseHandle(snapshot)


class ProcessGuard:
    """Refuses unless exactly one dosbox-x process runs (and is expected_pid, when given)."""

    def __init__(self, expected_pid: Optional[int] = None,
                 enumerate_fn: Optional[Callable[[], list[tuple[int, str]]]] = None):
        self.expected_pid = expected_pid
        self._enumerate = enumerate_fn if enumerate_fn is not None else list_process_entries

    def check(self, context: str) -> int:
        return check_sole_dosbox(self._enumerate(), self.expected_pid, context)


class _Win32Region:
    """The live GameLink mapping and mutex. Bounds come from VirtualQuery on the view."""

    def __init__(self, mapping_name: str, mutex_name: str, timeout: float):
        k = _kernel32()
        deadline = time.monotonic() + timeout
        self.mapping = None
        self.mutex = None
        self.view = None
        attempts = 0
        while time.monotonic() < deadline:
            attempts += 1
            self.mapping = k.OpenFileMappingW(FILE_MAP_ALL_ACCESS, False, mapping_name)
            self.mutex = k.OpenMutexW(SYNCHRONIZE | MUTEX_MODIFY_STATE, False, mutex_name)
            if self.mapping and self.mutex:
                break
            self.close()
            time.sleep(0.05)
        if not self.mapping or not self.mutex:
            self.close()
            raise GameLinkTimeout(
                f"GameLink IPC unavailable after {timeout:g}s/{attempts} attempts: "
                f"mapping {mapping_name!r} or mutex {mutex_name!r} not open (no DOSBox-X GameLink master?)"
            )
        self.view = k.MapViewOfFile(self.mapping, FILE_MAP_ALL_ACCESS, 0, 0, 0)
        if not self.view:
            error = ctypes.get_last_error()
            self.close()
            raise GameLinkError(f"MapViewOfFile failed (Win32 error {error})")
        info = _MemoryBasicInformation()
        if not k.VirtualQuery(self.view, ctypes.byref(info), ctypes.sizeof(info)):
            error = ctypes.get_last_error()
            self.close()
            raise GameLinkError(f"VirtualQuery failed (Win32 error {error})")
        self.size = int(info.RegionSize)
        self.timeout = timeout

    def lock(self, timeout: float) -> None:
        k = _kernel32()
        ms = max(1, min(round(timeout * 1000), 0xFFFFFFFE))
        result = k.WaitForSingleObject(self.mutex, ms)
        if result in (WAIT_OBJECT_0, WAIT_ABANDONED_0):
            return
        if result == WAIT_TIMEOUT:
            raise GameLinkTimeout(f"timed out after {timeout:g}s acquiring the GameLink mutex")
        raise GameLinkError(f"failed to acquire the GameLink mutex (wait result {result:#x})")

    def unlock(self) -> None:
        if not _kernel32().ReleaseMutex(self.mutex):
            raise GameLinkError(f"ReleaseMutex failed (Win32 error {ctypes.get_last_error()})")

    def read(self, offset: int, size: int) -> bytes:
        self._bounds(offset, size)
        return ctypes.string_at(self.view + offset, size)

    def write(self, offset: int, data: bytes) -> None:
        self._bounds(offset, len(data))
        ctypes.memmove(self.view + offset, data, len(data))

    def _bounds(self, offset: int, size: int) -> None:
        if offset < 0 or size < 0 or offset + size > self.size:
            raise GameLinkError(f"access {offset:#x}+{size:#x} is outside the mapped view ({self.size:#x} bytes)")

    def close(self) -> None:
        k = _kernel32()
        if getattr(self, "view", None):
            k.UnmapViewOfFile(self.view)
            self.view = None
        if getattr(self, "mapping", None):
            k.CloseHandle(self.mapping)
            self.mapping = None
        if getattr(self, "mutex", None):
            k.CloseHandle(self.mutex)
            self.mutex = None


# ---------------------------------------------------------------------------
# The client
# ---------------------------------------------------------------------------

class GameLink:
    """Guarded GameLink v4 client. Every read and input operation checks the process guard
    before and after it touches shared memory. ``region`` is injectable for tests."""

    def __init__(self, timeout: float = 10.0, guard: Optional[ProcessGuard] = None,
                 region=None, mapping_name: str = MAPPING_NAME, mutex_name: str = MUTEX_NAME):
        if timeout <= 0:
            raise ValueError("GameLink timeout must be positive")
        self.timeout = timeout
        self.guard = guard if guard is not None else ProcessGuard()
        self.held_after_failure: list[int] = []
        if region is None:
            self.guard.check("open")
            region = _Win32Region(mapping_name, mutex_name, timeout)
        self.region = region

    def close(self) -> None:
        self.region.close()

    def __enter__(self) -> "GameLink":
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    # -- locking helpers ----------------------------------------------------

    def _with_lock(self, fn: Callable[[], object]):
        self.region.lock(self.timeout)
        try:
            return fn()
        finally:
            self.region.unlock()

    def _read_guarded(self, context: str, fn: Callable[[], object]):
        """Guard, read under the mutex, then guard again so a foreign process that appeared
        mid-read invalidates the result instead of leaking it."""
        self.guard.check(context)
        value = self._with_lock(fn)
        self.guard.check(f"{context} (after read)")
        return value

    def _header(self) -> dict:
        header = parse_header(self.region.read(0, HEADER_SIZE))
        require_version(header)
        return header

    # -- operations ---------------------------------------------------------

    def status(self) -> dict:
        def read():
            header = self._header()
            frame = parse_frame_header(self.region.read(FRAME_OFFSET, FRAME_HEADER_SIZE))
            ram_size = struct.unpack("<I", self.region.read(RAM_SIZE_OFFSET, 4))[0]
            return {
                "version": header["version"],
                "flags": header["flags"],
                "flags_hex": f"{header['flags']:#04x}",
                "program": header["program"],
                "ram_size": ram_size,
                "frame": frame,
                "frame_problem": frame_problem(frame),
            }
        return self._read_guarded("status", read)

    def _set_key(self, scan_code: int, pressed: bool) -> None:
        self.guard.check("press")

        def write():
            self._header()
            states = list(struct.unpack("<8I", self.region.read(INPUT_KEY_STATE_OFFSET, KEY_STATE_BYTES)))
            states = key_state_with(states, scan_code, pressed)
            self.region.write(INPUT_KEY_STATE_OFFSET, struct.pack("<8I", *states))
            self.region.write(INPUT_READY_OFFSET, b"\x01")

        self._with_lock(write)

    def _wait_consumed(self, timeout: float = 1.0) -> None:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self._with_lock(lambda: self.region.read(INPUT_READY_OFFSET, 1)) == b"\x00":
                return
            time.sleep(0.005)
        raise GameLinkTimeout("DOSBox-X did not consume GameLink input within 1s")

    def press(self, spec: str, hold: float = 0.15) -> None:
        """Press one key or a '+' combination, holding each scancode until it is consumed."""
        codes = scan_codes_for(spec)
        pressed: list[int] = []
        try:
            for code in codes:
                self._set_key(code, True)
                pressed.append(code)
                self._wait_consumed()
            time.sleep(hold)
        except BaseException:
            self._release(pressed, raise_errors=False)
            raise
        self._release(pressed, raise_errors=True)

    def _release(self, pressed: list[int], raise_errors: bool) -> None:
        failure: Optional[Exception] = None
        still_held: list[int] = []
        for code in reversed(pressed):
            try:
                self._set_key(code, False)
                self._wait_consumed()
            except Exception as exc:  # release every key before surfacing an error
                still_held.append(code)
                if failure is None:
                    failure = exc
        self.held_after_failure = still_held
        if failure is not None and raise_errors:
            raise failure

    def frame(self, after_sequence: Optional[int] = None, wait: float = 0.0) -> tuple[dict, bytes]:
        """Return (metadata, BGRA pixels). With after_sequence, wait up to ``wait`` seconds for a
        newer frame and raise StaleFrame if none arrives."""
        deadline = time.monotonic() + max(0.0, wait)
        while True:
            meta, pixels = self._read_frame_once()
            if after_sequence is None or sequence_advanced(after_sequence, meta["sequence"]):
                return meta, pixels
            if time.monotonic() >= deadline:
                raise StaleFrame(
                    f"no frame newer than sequence {after_sequence} (current {meta['sequence']}) within {wait:g}s"
                )
            time.sleep(0.05)

    def _read_frame_once(self) -> tuple[dict, bytes]:
        def read():
            self._header()
            first = parse_frame_header(self.region.read(FRAME_OFFSET, FRAME_HEADER_SIZE))
            size = frame_payload_size(first)
            pixels = self.region.read(FRAME_BUFFER_OFFSET, size)
            second = parse_frame_header(self.region.read(FRAME_OFFSET, FRAME_HEADER_SIZE))
            if second["sequence"] != first["sequence"]:
                raise IncompleteFrame("frame sequence changed while the frame was read; retry")
            return first, pixels
        return self._read_guarded("screenshot", read)

    def peek(self, address: int, length: int) -> bytes:
        def read():
            self._header()
            ram_size = struct.unpack("<I", self.region.read(RAM_SIZE_OFFSET, 4))[0]
            check_ram_range(address, length, ram_size, self.region.size)
            return self.region.read(RAM_DATA_OFFSET + address, length)
        return self._read_guarded("peek", read)

    def dump_memory(self, start: int = 0, length: Optional[int] = None, chunk: int = DUMP_CHUNK) -> bytes:
        """Read guest RAM in chunks. Each chunk is a separate guarded read, so the dump is NOT an
        atomic snapshot: the guest runs between chunks. A RAM-size change aborts the dump."""
        if chunk < 1:
            raise ValueError("chunk must be positive")
        expected_size = self.status()["ram_size"]
        if length is None:
            length = expected_size - start
        if length < 1:
            raise ValueError("dump length must be positive (start is at or beyond reported RAM size)")
        out = bytearray()
        while len(out) < length:
            address = start + len(out)
            size = min(chunk, length - len(out))

            def read(address=address, size=size):
                self._header()
                ram_size = struct.unpack("<I", self.region.read(RAM_SIZE_OFFSET, 4))[0]
                if ram_size != expected_size:
                    raise IncompleteFrame(f"guest RAM size changed from {expected_size:#x} to {ram_size:#x} mid-dump")
                check_ram_range(address, size, ram_size, self.region.size)
                return self.region.read(RAM_DATA_OFFSET + address, size)

            out += self._read_guarded("dump-memory", read)
        return bytes(out)

    def poke(self, address: int, data: bytes) -> bytes:
        """Write `data` into guest RAM at `address` and read it back. Refused (GameLinkRefused)
        before the guard or the mutex is touched unless the range lies inside one POKE_WINDOWS
        entry. The write runs under the mutex with the same guard checks as a read. The read-back
        must equal what was written, or GameLinkError is raised. A guard refusal AFTER the write
        says the write may already have happened. Returns the verified bytes."""
        data = bytes(data)
        problem = poke_problem(address, len(data))
        if problem is not None:
            raise GameLinkRefused(problem)

        def write():
            self._header()
            ram_size = struct.unpack("<I", self.region.read(RAM_SIZE_OFFSET, 4))[0]
            check_ram_range(address, len(data), ram_size, self.region.size)
            self.region.write(RAM_DATA_OFFSET + address, data)
            back = self.region.read(RAM_DATA_OFFSET + address, len(data))
            if back != data:
                raise GameLinkReadBackError(address, data, back)
            return back

        self.guard.check("poke")
        value = self._with_lock(write)
        try:
            self.guard.check("poke (after write)")
        except GameLinkRefused as exc:
            raise GameLinkRefused(f"{exc}; the write of {len(data)} bytes at {address:#x} may already "
                                  "have happened") from exc
        return value


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--timeout", type=float, default=10.0, help="seconds to wait for the GameLink channel")
    parser.add_argument("--pid", type=int, default=None,
                        help="require this PID to be the sole dosbox-x process; refuse otherwise")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("status", help="show protocol version, program, RAM size and frame header")
    press = sub.add_parser("press", help="press keys in order (sends input to the running guest)")
    press.add_argument("keys", nargs="+", help="e.g. up up s, or up+shift")
    press.add_argument("--pace", type=float, default=0.25)
    press.add_argument("--hold", type=float, default=0.15)
    shot = sub.add_parser("screenshot", help="write the framebuffer as an opaque RGBA PNG")
    shot.add_argument("output", type=Path)
    shot.add_argument("--after-sequence", type=int, default=None,
                      help="require a frame whose sequence advanced past this value")
    shot.add_argument("--wait", type=float, default=0.0, help="seconds to wait for --after-sequence")
    peek = sub.add_parser("peek", help="read guest RAM bytes as hex")
    peek.add_argument("address", type=lambda value: int(value, 0))
    peek.add_argument("length", type=lambda value: int(value, 0))
    poke = sub.add_parser("poke", help="write guest RAM bytes (only inside POKE_WINDOWS; edits emulator RAM)")
    poke.add_argument("address", type=lambda value: int(value, 0))
    poke.add_argument("hexbytes", help="bytes to write as hex, e.g. 0a0b0c")
    poke.add_argument(POKE_FLAG, dest="i_know", action="store_true",
                      help="required: acknowledges that this edits the emulator's RAM")
    dump = sub.add_parser("dump-memory", help="write guest RAM to a file (chunked; not atomic)")
    dump.add_argument("output", type=Path)
    dump.add_argument("--start", type=lambda value: int(value, 0), default=0)
    dump.add_argument("--length", type=lambda value: int(value, 0), default=None)
    return parser


def run_command(link: GameLink, args: argparse.Namespace) -> dict:
    if args.command == "status":
        return {"guard": "one dosbox-x process", **link.status()}
    if args.command == "press":
        for index, key in enumerate(args.keys):
            link.press(key, args.hold)
            if index + 1 < len(args.keys):
                time.sleep(args.pace)
        return {"pressed": args.keys, "mechanism": "GameLink v4 shared memory"}
    if args.command == "screenshot":
        meta, pixels = link.frame(args.after_sequence, args.wait)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(png_bytes(meta["width"], meta["height"], pixels))
        return {"output": str(args.output), **meta}
    if args.command == "peek":
        data = link.peek(args.address, args.length)
        return {"address": args.address, "length": len(data), "hex": data.hex()}
    if args.command == "poke":
        data = bytes.fromhex(args.hexbytes)
        written = link.poke(args.address, data)
        return {"address": args.address, "length": len(written), "written_hex": written.hex(),
                "verified_by_read_back": True}
    if args.command == "dump-memory":
        data = link.dump_memory(args.start, args.length)
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_bytes(data)
        return {"output": str(args.output), "start": args.start, "length": len(data), "atomic": False}
    raise ValueError(f"unknown command {args.command}")


def poke_cli_refusal(args: argparse.Namespace) -> Optional[str]:
    """Refusals for `poke` that need no OS access: the flag, the hex, the window. Checked before
    any GameLink is constructed."""
    if not args.i_know:
        return f"poke refused: pass {POKE_FLAG} to write the emulator's RAM"
    try:
        data = bytes.fromhex(args.hexbytes)
    except ValueError:
        return f"poke refused: {args.hexbytes!r} is not a hex byte string"
    return poke_problem(args.address, len(data))


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    link: Optional[GameLink] = None
    if args.command == "poke":
        refusal = poke_cli_refusal(args)
        if refusal is not None:
            print(json.dumps({"refused": refusal}, indent=2), file=sys.stderr)
            return 2
    try:
        link = GameLink(args.timeout, guard=ProcessGuard(args.pid))
        result = run_command(link, args)
    except GameLinkRefused as exc:
        print(json.dumps({"refused": str(exc)}, indent=2), file=sys.stderr)
        return 2
    except (StaleFrame, IncompleteFrame, GameLinkTimeout) as exc:
        print(json.dumps({"error": str(exc), "kind": type(exc).__name__}, indent=2), file=sys.stderr)
        return 3
    except (GameLinkError, ValueError) as exc:
        detail = {"error": str(exc)}
        if link is not None and link.held_after_failure:
            detail["keys_possibly_still_held_scancodes"] = link.held_after_failure
        print(json.dumps(detail, indent=2), file=sys.stderr)
        return 1
    finally:
        if link is not None:
            link.close()
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
