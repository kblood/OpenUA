"""Tests for tools/por_event_probe.py (event-cell probe: pokes a GEO body and an approach position into
the emulator's RAM, presses left, then up, and records the window and 1 MiB of guest RAM).

Everything here is synthetic. A fake Game stands in for the emulator: a 1 MiB guest-RAM buffer served
through the REAL por_gamelink.GameLink (its guard, mutex, bounds, read-back and RAM dump run for real),
a window whose view is a function of (GEO bytes, x, y, facing) read from that buffer on each redraw, and
a fake Win32 layer for menus, keys and captures. A fake process table, launcher, killer, sleep and clock
(the clock advances only with sleep) complete the Deps. An autouse fixture makes any subprocess call or
real ctypes WinDLL call fail the test. No DOSBox-X is started, messaged, captured or stopped.
"""
import ctypes
import hashlib
import json
import os
import re
import struct
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_dosbox_run as run  # noqa: E402
import por_event_probe as pe  # noqa: E402
import por_explore as ex  # noqa: E402
import por_gamelink as gl  # noqa: E402
import por_m1_capture as m1  # noqa: E402
import por_synth_survey as ss  # noqa: E402
import por_view_tiles as vt  # noqa: E402

OUR_PID = 4712
USER_PID = 22557
RETAIL = run.RETAIL_ROOT
NOW = datetime(2026, 11, 20, 9, 0, 0, tzinfo=timezone.utc)
POS_START, GEO_START = gl.POKE_WINDOWS[0][0], gl.POKE_WINDOWS[1][0]
GEO_LEN = 1024
RAM_BYTES = m1.RAM_DUMP_LENGTH              # the dump is 1 MiB, so the fake RAM is 1 MiB
START = (5, 5, 2)                           # the position the save starts at (x, y, facing)
W, H = 650, 455                             # the window that holds the 640x400 client at origin 8,51
MENU_TOP, MENU_ROWS = 192, 8
WHITE = 15
MENU = [
    ("&File", [("Quit from DOSBox-X\tCtrl+F9", 4100)]),
    ("&Capture", [
        ("Save state\tF11+S", 5203),
        ("Load state\tF11+L", 5204),
        ("Select save slot", [(f"Slot {n} [Program: START]", 4347 + n) for n in range(1, 11)]),
    ]),
]
SCAN = {0x10: 0x2A, 0x11: 0x1D, 0x12: 0x38, 0x41: 0x1E, 0x46: 0x21, 0x4A: 0x24, 0x4C: 0x26,
        0x58: 0x2D, 0x78: 0x43, 0x7A: 0x57, 0x73: 0x3E, 0x25: 0x4B, 0x26: 0x48, 0x27: 0x4D,
        0x28: 0x50, 0x0D: 0x1C, 0x70: 0x3B, 0x45: 0x12, 0x20: 0x39}
VK_LEFT, VK_UP, VK_F, VK_E, VK_SPACE = 0x25, 0x26, 0x46, 0x45, 0x20
VEC = {0: (0, -1), 2: (1, 0), 4: (0, 1), 6: (-1, 0)}
CONF = ("[sdl]\noutput=overlay\n\n[autoexec]\n"
        f'mount c "{RETAIL}"\n')
BLOCK_A = bytes((i * 7 + 3) % 251 for i in range(GEO_LEN))
BLOCK_B = bytes((i * 13 + 5) % 251 for i in range(GEO_LEN))
BLOCK_SHORT = bytes(range(256)) * 2          # 512 bytes: not a GEO map block, never a cell
PIXEL = {idx: bytes((rgb[2], rgb[1], rgb[0], 255))
         for rgb, idx in vt.EGA_RGB_TO_INDEX.items()}  # BGRA


@pytest.fixture(autouse=True)
def no_real_os_calls(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("real OS call in a synthetic test")
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(ctypes, "WinDLL", refuse, raising=False)
    monkeypatch.setattr(ctypes, "windll", refuse, raising=False)


# The real window path (Explorer._grab) PNG-encodes and decodes in pure Python. The fake repeats
# identical windows, so the fast path memoises that round trip by the EXACT window pixels.
def _decode_pixels(out_dir, width, height, pixels):
    png = gl.png_bytes(width, height, pixels)
    scratch = out_dir / ex.SCRATCH_NAME
    scratch.write_bytes(png)
    try:
        _, _, rows = vt.read_png(scratch)
        frame = vt.to_ega_frame(rows)
    except vt.PorViewError as exc:
        raise ex.Anomaly(f"window frame cannot be decoded: {exc}") from exc
    finally:
        if scratch.exists():
            scratch.unlink()
    return png, frame


@pytest.fixture(autouse=True)
def memoised_window_decode(monkeypatch):
    memo = {}

    def grab(self):
        hwnd = self.session.window()
        width, height, pixels = self.session.win32.capture(hwnd)
        key = (width, height, hashlib.sha256(pixels).digest())
        if key not in memo:
            memo[key] = _decode_pixels(self.out_dir, width, height, pixels)
        return memo[key]

    monkeypatch.setattr(ex.Explorer, "_grab", grab)


# ---------------------------------------------------------------- the fake game

def view_for_state(geo_sha: bytes, x: int, y: int, facing: int) -> bytes:
    raw = hashlib.shake_256(geo_sha + bytes((x, y, facing))).digest(vt.VIEW_SIZE * vt.VIEW_SIZE)
    return bytes(b & 0x0F for b in raw)


def _ink_normal(r, c):
    return ((c // 4) + 3 * r) % 5 < 2


def _ink_encounter(r, c):
    return ((c // 5) + 2 * r) % 3 == 0


def window_bgra(frame):
    black = PIXEL[0]
    rows = [black * W] * 51
    for fy in range(200):
        line = black * 8 + b"".join(PIXEL[i] * 2 for i in frame[fy]) + black * 2
        rows += [line, line]
    rows += [black * W] * 4
    return W, H, b"".join(rows)


class Game:
    """Guest RAM (a buffer the real GameLink reads and writes) and a fake window.

    A `left` turns (facing - 2 mod 8) and REDRAWS from the RAM; an `up` moves one cell forward (unless
    blocked) and REDRAWS. The window shows the last redraw. Presses are counted from 1 per key. During an
    encounter the arrow keys are ignored (as the real game ignores them); `f` ends it unless flee_works is
    False; `space` ends it when space_clears is set."""

    def __init__(self):
        self.buf = bytearray(gl.RAM_DATA_OFFSET + RAM_BYTES)
        self.buf[0] = gl.PROTOCOL_VERSION
        self.buf[gl.PROGRAM_OFFSET:gl.PROGRAM_OFFSET + 5] = b"START"
        struct.pack_into("<I", self.buf, gl.RAM_SIZE_OFFSET, RAM_BYTES)
        self.set_ram(POS_START, bytes(START))
        self.set_ram(GEO_START, BLOCK_A)
        self.loaded = False
        self.load_works = True
        self.encounter = False
        self.encounter_lefts = set()   # 1-based `left` presses that start an encounter
        self.encounter_ups = set()     # 1-based `up` presses that start an encounter
        self.blocked_ups = set()       # 1-based `up` presses that do not move the party
        self.drop_lefts = set()
        self.drop_all = False
        self.flee_works = True
        self.space_clears = False
        self.peek_fails = False
        self.lefts = 0
        self.ups = 0
        self.shown = None
        self._frames = {}

    def ram(self, address, length):
        base = gl.RAM_DATA_OFFSET + address
        return bytes(self.buf[base:base + length])

    def set_ram(self, address, data):
        base = gl.RAM_DATA_OFFSET + address
        self.buf[base:base + len(data)] = data

    def _redraw(self):
        x, y, facing = self.ram(POS_START, 3)
        geo_sha = hashlib.sha256(self.ram(GEO_START, GEO_LEN)).digest()
        self.shown = (x, y, facing, geo_sha)

    def load(self):
        self.loaded = True
        self._redraw()

    def key(self, vk):
        if not self.loaded:
            return
        if vk == VK_LEFT:
            self.lefts += 1
            if self.encounter or self.drop_all or self.lefts in self.drop_lefts:
                return
            x, y, facing = self.ram(POS_START, 3)
            self.set_ram(POS_START, bytes((x, y, (facing - 2) % 8)))
            if self.lefts in self.encounter_lefts:
                self.encounter = True
            self._redraw()
        elif vk == VK_UP:
            self.ups += 1
            if self.encounter or self.ups in self.blocked_ups:
                return
            x, y, facing = self.ram(POS_START, 3)
            dx, dy = VEC[facing]
            nx, ny = x + dx, y + dy
            if 0 <= nx < ex.GRID and 0 <= ny < ex.GRID:
                self.set_ram(POS_START, bytes((nx, ny, facing)))
            if self.ups in self.encounter_ups:
                self.encounter = True
            self._redraw()
        elif vk == VK_F and self.encounter and self.flee_works:
            self.encounter = False
        elif vk == VK_SPACE and self.encounter and self.space_clears:
            self.encounter = False

    def window(self):
        key = (self.loaded, self.shown, self.encounter)
        if key not in self._frames:
            frame = [[0] * 320 for _ in range(200)] if self.loaded else [[1] * 320 for _ in range(200)]
            if self.loaded:
                x, y, facing, geo_sha = self.shown
                view = view_for_state(geo_sha, x, y, facing)
                for r in range(vt.VIEW_SIZE):
                    row = view[r * vt.VIEW_SIZE:(r + 1) * vt.VIEW_SIZE]
                    frame[24 + r][24:24 + vt.VIEW_SIZE] = list(row)
            for r in range(MENU_ROWS):
                for c in range(320):
                    if self.encounter:
                        value = (11 + (c // 5 + 2 * r) % 5) if _ink_encounter(r, c) else 0
                    else:
                        value = WHITE if _ink_normal(r, c) else 0
                    frame[MENU_TOP + r][c] = value
            self._frames[key] = window_bgra(frame)
        return self._frames[key]


class FakeRegion:
    """The mapped view, in memory. Every RAM write is logged with its offset inside guest RAM."""

    def __init__(self, game):
        self.game = game
        self.buf = game.buf
        self.size = len(self.buf)
        self.writes = []
        self.locks = 0

    def lock(self, timeout):
        self.locks += 1

    def unlock(self):
        pass

    def read(self, offset, size):
        if self.game.peek_fails and offset >= gl.RAM_DATA_OFFSET:
            raise gl.GameLinkError("peek refused (test)")
        if offset < 0 or size < 0 or offset + size > self.size:
            raise gl.GameLinkError(f"fake read {offset:#x}+{size:#x} out of bounds")
        return bytes(self.buf[offset:offset + size])

    def write(self, offset, data):
        if offset < gl.RAM_DATA_OFFSET:
            raise AssertionError(f"a write outside guest RAM was attempted at {offset:#x}")
        if offset + len(data) > self.size:
            raise gl.GameLinkError(f"fake write {offset:#x} out of bounds")
        self.writes.append((offset - gl.RAM_DATA_OFFSET, bytes(data)))
        self.buf[offset:offset + len(data)] = data

    def close(self):
        pass


class FakeWin32:
    """The parts of ui.Win32 the probe touches: menu, load, keys and captures."""

    def __init__(self, game, hwnd=0x5151):
        self.game = game
        self.hwnd = hwnd
        self.menus = {}
        self._next = 100
        self.root = self._add(MENU)
        self.keys = []

    def _add(self, spec):
        handle = self._next
        self._next += 1
        items = []
        for text, value in spec:
            if isinstance(value, list):
                items.append((text, -1, self._add(value)))
            else:
                items.append((text, value, 0))
        self.menus[handle] = items
        return handle

    def windows_for_pid(self, pid):
        return [self.hwnd] if pid == OUR_PID else []

    def get_menu(self, hwnd):
        return self.root if hwnd == self.hwnd else 0

    def menu_item_count(self, hmenu):
        return len(self.menus[hmenu])

    def menu_string(self, hmenu, pos):
        return self.menus[hmenu][pos][0]

    def sub_menu(self, hmenu, pos):
        return self.menus[hmenu][pos][2]

    def menu_item_id(self, hmenu, pos):
        return self.menus[hmenu][pos][1]

    def post_command(self, hwnd, item_id):
        if item_id == 5204 and self.game.load_works:
            self.game.load()
        return True

    def post_key_down(self, hwnd, vk, lparam):
        self.keys.append(vk)
        self.game.key(vk)
        return True

    def post_key_up(self, hwnd, vk, lparam):
        return True

    def map_virtual_key(self, vk):
        return SCAN.get(vk, 0)

    def capture(self, hwnd):
        return self.game.window()


class World:
    """One run's fake world: a data/work tree, a process table, the game and the Deps."""

    def __init__(self, base, *, running=()):
        self.work = base / "data" / "work"
        self.dbx = self.work / "dosbox-x"
        self.dbx.mkdir(parents=True)
        (self.dbx / "dosbox-x.exe").write_bytes(b"MZ")
        (self.dbx / "pool-dosboxx.conf").write_text(
            CONF + f'mount C "{self.dbx / "overlay"}" -t overlay\n' + "c:\nexit\n", encoding="ascii")
        self.paths = run.Paths(dbx_dir=self.dbx, work_root=self.work, retail_root=RETAIL)
        self.table = [run.Process(pid=pid, name=name, path=path, created_epoch=0.0)
                      for pid, name, path in running]
        self.game = Game()
        self.region = FakeRegion(self.game)
        self.win32 = FakeWin32(self.game)
        self.launches = []
        self.kills = []
        self.clock_state = {"t": 0.0}
        self.deps = m1.Deps(paths=self.paths, lister=self.lister, launcher=self.launch,
                            killer=self.kill, win32=self.win32, link_factory=self.link,
                            sleep=self.sleep, clock=self.clock, now=lambda: NOW)

    def lister(self):
        return list(self.table)

    def launch(self, argv, env, cwd, log_path, visible=False):
        self.launches.append({"argv": list(argv), "visible": visible})
        self.table.append(run.Process(pid=OUR_PID, name="dosbox-x.exe",
                                      path=str(self.paths.exe), created_epoch=0.0))
        return OUR_PID

    def kill(self, pid, force):
        self.kills.append((pid, force))
        self.table = [p for p in self.table if p.pid != pid]
        return 0

    def link(self, pid, timeout):
        return gl.GameLink(timeout, guard=gl.ProcessGuard(pid, enumerate_fn=lambda: [(OUR_PID, "dosbox-x.exe")]),
                           region=self.region)

    def sleep(self, seconds):
        self.clock_state["t"] += seconds

    def clock(self):
        return self.clock_state["t"]

    def pos_writes(self):
        return [data for off, data in self.region.writes if off == POS_START]

    def geo_writes(self):
        return [data for off, data in self.region.writes if off == GEO_START]


def user_running():
    return (USER_PID, "dosbox-x.exe", r"C:\Users\someone\dosbox-x\dosbox-x.exe")


# ---------------------------------------------------------------- fixtures and helpers

def literal_rle(raw):
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks):
    entries = b""
    data = b""
    offset = 0
    for block_id, body in blocks:
        raw = struct.pack("<H", len(body)) + body
        comp = literal_rle(raw)
        entries += struct.pack("<BIHH", block_id, offset, len(raw), len(comp))
        data += comp
        offset += len(comp)
    return struct.pack("<H", len(entries)) + entries + data


def make_install(base):
    install = base / "install"
    poolrad = install / "POOLRAD"
    poolrad.mkdir(parents=True)
    (poolrad / "GEO2.DAX").write_bytes(make_dax([(20, BLOCK_A), (21, BLOCK_B), (22, BLOCK_SHORT)]))
    (install / "GEO3.DAX").write_bytes(b"junk")       # not a DAX: skipped, not fatal
    return install


def cell(block, x, y, facing, note=None):
    doc = {"block": block, "x": x, "y": y, "facing": facing}
    if note is not None:
        doc["note"] = note
    return doc


def write_cells(base, doc, name="cells.json"):
    path = base / name
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
    return path


def argv_for(out, install, cells_path, *extra):
    return ["--out", str(out), "--save", "a", "--install", str(install), "--cells", str(cells_path), *extra]


def probe_run(world, install, out, cells_path, *, probe=False, dry_run=False, dos_log=None,
              after_keys="", max_ram_dumps=pe.DEFAULT_MAX_RAM_DUMPS, after_keys_always=False,
              reload_each_cell=False):
    return pe.run_event_probe(out, "a", install, 1, cells_path, after_keys, max_ram_dumps, probe,
                              dos_log, world.deps, dry_run=dry_run, after_keys_always=after_keys_always,
                              reload_each_cell=reload_each_cell)


def read_events(out):
    return json.loads((out / "events.json").read_text(encoding="utf-8"))


def sha(body):
    return hashlib.sha256(body).hexdigest()


C1 = cell("GEO2.DAX/20", 3, 5, 2)     # approach (2,5), move E;  pre-turn (2,5,4)
C2 = cell("GEO2.DAX/21", 9, 1, 4)     # approach (9,0), move S;  pre-turn (9,0,6)
C3 = cell("GEO2.DAX/20", 0, 15, 6)    # approach (1,15), move W; pre-turn (1,15,0)
THREE = [C1, C2, C3]


# ---------------------------------------------------------------- pure helpers

@pytest.mark.parametrize("x, y, facing, approach", [
    (3, 5, 2, (2, 5)),      # E: the approach is to the west
    (5, 5, 0, (5, 6)),      # N: the approach is to the south
    (5, 5, 4, (5, 4)),      # S: the approach is to the north
    (5, 5, 6, (6, 5)),      # W: the approach is to the east
    (0, 0, 0, (0, 1)),      # corner, N: still on the map
    (0, 0, 6, (1, 0)),      # corner, W: still on the map
    (15, 15, 2, (14, 15)),  # corner, E
    (15, 15, 4, (15, 14)),  # corner, S
])
def test_approach_cell_is_the_target_minus_the_facing_vector(x, y, facing, approach):
    assert pe.Cell(1, "GEO2.DAX/20", x, y, facing, None).approach() == approach


@pytest.mark.parametrize("x, y, facing", [
    (0, 5, 2),              # E from column 0: the approach would be x = -1
    (5, 0, 4),              # S from row 0: the approach would be y = -1
    (15, 5, 6),             # W from column 15: the approach would be (16, 5)
    (5, 15, 0),             # N from row 15: y = 16
])
def test_an_approach_cell_off_the_map_is_none(x, y, facing):
    assert pe.Cell(1, "GEO2.DAX/20", x, y, facing, None).approach() is None


def test_pre_turn_position_turns_left_to_the_move_facing():
    # The approach is poked with facing + 2; one left (facing - 2) must reach the move's facing.
    for facing in ex.FACINGS:
        assert (ss.pre_turn_facing(facing) - 2) % 8 == facing


def test_dismiss_labels_follow_the_explorer_chain_order():
    assert pe.dismiss_labels(0) == []
    assert pe.dismiss_labels(1) == ["f1"]
    assert pe.dismiss_labels(2) == ["f1", "e1"]
    assert pe.dismiss_labels(6) == ["f1", "e1", "f2", "e2", "f3", "e3"]
    assert pe.dismiss_labels(9) == ["f1", "e1", "f2", "e2", "f3", "e3"]


def test_after_keys_default_is_none_and_a_list_is_split_on_commas():
    assert pe.parse_after_keys("") == ()
    assert pe.parse_after_keys(None) == ()
    assert pe.parse_after_keys("space") == ("space",)
    assert pe.parse_after_keys(" e , space ") == ("e", "space")


@pytest.mark.parametrize("text, why", [
    ("ctrl+f9", "Quit from DOSBox-X"),       # host hotkey
    ("alt+f4", "closes the window"),
    ("f11", "host key"),
    ("bogus", "unknown key name"),
    ("space,,left", "empty key"),
])
def test_bad_after_keys_are_refused(text, why):
    with pytest.raises(pe.CellRefused, match=re.escape(why)):
        pe.parse_after_keys(text)


def test_parse_cells_accepts_the_documented_shape_and_keeps_the_note():
    raw = json.dumps({"cells": [cell("geo2.dax/020", 14, 5, 2, note="door")]}).encode()
    out = pe.parse_cells(raw, {"GEO2.DAX/20"})
    assert out == [pe.Cell(1, "GEO2.DAX/20", 14, 5, 2, "door")]
    assert pe.parse_cells(json.dumps({"cells": [cell("GEO2.DAX/20", 1, 1, 2)]}).encode(),
                          {"GEO2.DAX/20"})[0].note is None


@pytest.mark.parametrize("bad, why", [
    (cell("GEO2.DAX/20", 1, 1, 3), "facing must be"),
    (cell("GEO2.DAX/20", 1, 1, 8), "facing must be"),
    (cell("GEO2.DAX/20", 1, 1, True), "facing must be"),        # bool is not an int
    (cell("GEO2.DAX/20", 16, 1, 2), "x must be"),
    (cell("GEO2.DAX/20", -1, 1, 2), "x must be"),
    (cell("GEO2.DAX/20", 1, "3", 2), "y must be"),
    (cell("GEO2.DAX/99", 1, 1, 2), "unknown block"),
    (cell("GEO9.DAX/20", 1, 1, 2), "unknown block"),
    (cell("GEO2.DAX/22", 1, 1, 2), "unknown block"),            # decodes, but not 1024 bytes
    (cell("GEO2.DAX", 1, 1, 2), "is not DAXNAME/ID"),
    ({"block": "GEO2.DAX/20", "x": 1, "y": 1}, "missing the keys ['facing']"),
    (dict(cell("GEO2.DAX/20", 1, 1, 2), extra=0), "unknown keys ['extra']"),
    (cell("GEO2.DAX/20", 1, 1, 2, note=5), "note must be"),
    (cell("GEO2.DAX/20", 1, 1, 2, note="x" * 201), "note must be"),
    (5, "must be an object"),
])
def test_cell_values_are_refused_by_name(bad, why):
    with pytest.raises(pe.CellRefused, match=re.escape(why)):
        pe.parse_cells(json.dumps({"cells": [bad]}).encode(), {"GEO2.DAX/20", "GEO2.DAX/21"})


@pytest.mark.parametrize("raw, why", [
    (b"{not json", "not valid JSON"),
    (b"[]", "exactly the key 'cells'"),
    (b'{"cells": [], "x": 1}', "exactly the key 'cells'"),
    (b'{"cells": []}', "non-empty list"),
])
def test_malformed_cells_documents_are_refused(raw, why):
    with pytest.raises(pe.CellRefused, match=re.escape(why)):
        pe.parse_cells(raw, {"GEO2.DAX/20"})


def test_the_cell_cap_is_120_and_121_is_refused():
    known = {"GEO2.DAX/20"}
    ok = {"cells": [cell("GEO2.DAX/20", 1, 1, 2)] * pe.MAX_CELLS}
    assert len(pe.parse_cells(json.dumps(ok).encode(), known)) == 120
    too_many = {"cells": [cell("GEO2.DAX/20", 1, 1, 2)] * (pe.MAX_CELLS + 1)}
    with pytest.raises(pe.CellRefused, match="121 cells exceeds the cap of 120"):
        pe.parse_cells(json.dumps(too_many).encode(), known)


def test_default_ram_dump_cap_is_60_on_the_command_line():
    args = pe.build_parser().parse_args(argv_for(Path("o"), Path("i"), Path("c.json")))
    assert args.max_ram_dumps == 60 and pe.DEFAULT_MAX_RAM_DUMPS == 60
    assert args.after_keys == "" and args.probe is False and args.dry_run is False


# ---------------------------------------------------------------- refusals start nothing

@pytest.mark.parametrize("doc", [
    {"cells": [cell("GEO2.DAX/77", 1, 1, 2)]},
    {"cells": [cell("GEO2.DAX/20", 1, 1, 3)]},
    {"cells": [cell("GEO2.DAX/20", 16, 1, 2)]},
    {"cells": [cell("GEO2.DAX/20", 1, 1, 2)] * 121},
    "{not json",
])
def test_bad_cells_are_refused_before_anything_starts(tmp_path, capsys, doc):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    assert pe.main(argv_for(out, install, write_cells(tmp_path, doc)), deps=world.deps) == 2
    assert "CellRefused" in capsys.readouterr().err
    assert not out.exists()
    assert world.launches == [] and world.kills == [] and world.region.writes == []


@pytest.mark.parametrize("extra, why", [
    (["--after-keys", "ctrl+f9"], "Quit from DOSBox-X"),
    (["--after-keys", "nonsense"], "unknown key name"),
    (["--max-ram-dumps", "1"], "must be at least 2"),
])
def test_bad_options_are_refused_before_anything_starts(tmp_path, capsys, extra, why):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": THREE}), *extra),
                   deps=world.deps) == 2
    assert why in capsys.readouterr().err
    assert not out.exists() and world.launches == [] and world.region.writes == []


def test_out_dir_that_exists_is_refused_and_its_files_kept(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("earlier", encoding="utf-8")
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": THREE})), deps=world.deps) == 2
    assert "already exists" in capsys.readouterr().err
    assert (out / "keep.txt").read_text(encoding="utf-8") == "earlier"
    assert world.launches == [] and world.region.writes == []


def test_dry_run_prints_the_plan_and_creates_nothing(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    cells = write_cells(tmp_path, {"cells": THREE + [cell("GEO2.DAX/20", 0, 5, 2)]})
    assert pe.main(argv_for(out, install, cells, "--dry-run", "--probe", "--after-keys", "space"),
                   deps=world.deps) == 0
    text = capsys.readouterr().out
    assert "por_event_probe plan" in text and "probe (first cell only)" in text
    assert "4 from" in text and "1 with no approach cell" in text
    assert "after keys:    space" in text and "poke windows" in text
    assert not out.exists()
    assert world.launches == [] and world.kills == [] and world.region.writes == []


def test_dry_run_in_start_mode_refuses_when_another_dosbox_runs(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path, running=[user_running()])
    out = tmp_path / "out"
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": THREE}), "--dry-run"),
                   deps=world.deps) == 2
    assert "FAIL" in capsys.readouterr().out
    assert world.launches == [] and not out.exists()


# ---------------------------------------------------------------- the probe itself

def test_pokes_hit_only_the_two_windows_and_the_approach_positions(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": THREE}))
    assert code == 0, report
    assert report["status"] == "complete"
    for off, data in world.region.writes:
        assert (off, len(data)) in {(POS_START, 3), (GEO_START, GEO_LEN)}
    # The approach position is poked as (approach, facing + 2) for each cell, in order.
    assert world.pos_writes() == [bytes((2, 5, 4)), bytes((9, 0, 6)), bytes((1, 15, 0))]
    # BLOCK_A is in RAM from the start, so only cell 2's block (B) and then cell 3's (A) are poked.
    assert world.geo_writes() == [BLOCK_B, BLOCK_A]
    assert report["counts"]["geo_pokes"] == 2 and report["counts"]["pos_pokes"] == 3


def test_a_cell_whose_approach_is_off_the_map_is_skipped_with_no_pokes_and_no_dumps(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    cells = [cell("GEO2.DAX/21", 0, 5, 2), C1]          # the first would need the approach (-1,5)
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": cells}))
    assert code == 0
    first, second = report["records"]
    assert first["status"] == "skipped" and first["reason"] == "no-approach-cell"
    assert first["approach"] is None and first["baseline"] is None
    assert second["status"] == "ok"
    assert world.pos_writes() == [bytes((2, 5, 4))]
    assert world.geo_writes() == []                     # the skipped cell's block was never poked in
    assert report["counts"]["skipped"] == 1 and report["ram_dumps"]["count"] == 2
    assert report["failed"] == []


def test_a_dropped_approach_turn_is_retried_once_and_then_succeeds(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.drop_lefts = {1}
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": [C1]}))
    assert code == 0 and report["status"] == "complete"
    record = report["records"][0]
    assert record["status"] == "ok" and record["approach_attempts"] == 2
    assert world.pos_writes() == [bytes((2, 5, 4))] * 2  # the retry poked the same bytes again


def test_an_approach_that_fails_twice_is_failed_with_no_dumps_for_that_cell(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.drop_lefts = {1, 2}
    out = tmp_path / "out"
    code, report = probe_run(world, install, out, write_cells(tmp_path, {"cells": [C1, C2]}))
    assert code == 0 and report["status"] == "complete"
    first, second = report["records"]
    assert first["status"] == "failed" and first["reason"] == "approach-readback"
    assert first["approach_observed_hex"] == bytes((2, 5, 4)).hex()     # no turn happened
    assert first["baseline"] is None and first["after"] is None
    assert second["status"] == "ok"
    assert report["ram_dumps"]["count"] == 2                             # cell 2's pair only
    assert not (out / "ram" / "cell001-before.bin").exists()
    assert (out / "ram" / "cell002-before.bin").exists()
    assert [f["reason"] for f in report["failed"]] == ["approach-readback"]


def test_ram_dumps_are_written_at_one_mebibyte_and_hashed(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    snapshot = {p.relative_to(install).as_posix(): p.read_bytes() for p in install.rglob("*") if p.is_file()}
    code, report = probe_run(world, install, out, write_cells(tmp_path, {"cells": [C1]}))
    assert code == 0, report
    before = (out / "ram" / "cell001-before.bin").read_bytes()
    after = (out / "ram" / "cell001-after.bin").read_bytes()
    assert len(before) == len(after) == RAM_BYTES == 0x100000
    rec = report["records"][0]
    assert rec["baseline"]["ram"] == {"file": "ram/cell001-before.bin", "bytes": RAM_BYTES,
                                      "sha256": sha(before)}
    assert rec["after"]["ram"] == {"file": "ram/cell001-after.bin", "bytes": RAM_BYTES, "sha256": sha(after)}
    # The dump is the whole RAM: the approach position and GEO body are where the poke put them.
    assert before[POS_START:POS_START + 3] == bytes((2, 5, 2))
    assert before[GEO_START:GEO_START + GEO_LEN] == BLOCK_A
    assert after[POS_START:POS_START + 3] == bytes((3, 5, 2))            # the up moved the party
    assert report["ram_dumps"] == {"count": 2, "cap": 60, "bytes_each": RAM_BYTES, "total_bytes": 2 * RAM_BYTES}
    # The retail install was only read.
    assert {p.relative_to(install).as_posix(): p.read_bytes() for p in install.rglob("*") if p.is_file()} == snapshot


def test_moved_and_reached_are_measured_from_the_position_after_up(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.blocked_ups = {1}                         # the first up does not move the party
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": [C1, C2]}))
    assert code == 0
    blocked, moved = report["records"]
    assert blocked["after"]["moved"] is False and blocked["after"]["reached"] is False
    assert blocked["status"] == "ok"
    assert moved["after"]["moved"] is True and moved["after"]["reached"] is True
    assert moved["after"]["pos"] == {"x": 9, "y": 1, "facing": 4}
    assert report["counts"]["moved"] == 1 and report["counts"]["reached"] == 1


def test_an_abnormal_screen_after_up_is_recovered_by_the_explorer_chain_and_no_after_keys_are_pressed(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.encounter_ups = {1}                       # the up enters the cell with an encounter
    out = tmp_path / "out"
    code, report = probe_run(world, install, out, write_cells(tmp_path, {"cells": [C1]}))
    assert code == 0, report
    rec = report["records"][0]
    assert rec["status"] == "abnormal-recovered"
    assert rec["after"]["abnormal"] is True and rec["after"]["reached"] is True
    assert rec["after_keys"] is None
    assert rec["recovery"]["ok"] is True and rec["recovery"]["presses"] == ["f1"]
    assert rec["recovery"]["png"]["file"] == "shots/abnormal-01.png"
    assert rec["recovery"]["after_pngs"][0]["sha256"] is not None
    assert [e["event"] for e in report["events"]] == ["encounter-flee"]
    assert (out / "shots" / "cell001-after.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert world.win32.keys.count(VK_SPACE) == 0
    assert world.win32.keys.count(VK_F) == 1
    assert report["counts"]["recoveries"] == 1 and report["failed"] == []


def test_after_keys_are_pressed_once_as_one_batch_on_an_abnormal_screen(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.encounter_ups = {1}
    out = tmp_path / "out"
    code, report = probe_run(world, install, out, write_cells(tmp_path, {"cells": [C1]}), after_keys="space")
    assert code == 0, report
    rec = report["records"][0]
    assert world.win32.keys.count(VK_SPACE) == 1                         # once, not once per round
    assert rec["after_keys"]["keys"] == ["space"] and rec["after_keys"]["abnormal"] is True
    assert (out / "shots" / "cell001-after-keys.png").exists()
    assert rec["recovery"]["presses"] == ["f1"]                          # the chain then ran as usual
    assert rec["status"] == "abnormal-recovered"
    assert report["counts"]["keys_sent"] == 4                            # left, up, space, f1: one each


def test_after_keys_that_clear_the_screen_skip_the_recovery_chain(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.encounter_ups = {1}
    world.game.space_clears = True
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": [C1]}),
                             after_keys="space")
    assert code == 0
    rec = report["records"][0]
    assert rec["status"] == "abnormal-recovered"
    assert rec["after_keys"]["abnormal"] is False
    assert rec["recovery"] == {"ok": True, "by": "after-keys", "presses": []}
    assert world.win32.keys.count(VK_F) == 0                             # the chain never ran on a normal screen


def test_a_screen_no_chain_clears_fails_the_cell_and_the_next_cell_is_started_anyway(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.encounter_ups = {1}
    world.game.flee_works = False                        # `f` never ends the encounter
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": [C1, C2]}))
    assert code == 0 and report["status"] == "complete"  # two failures in a row is below the limit of five
    first, second = report["records"]
    assert first["status"] == "failed" and first["reason"] == "abnormal-stuck"
    assert "stuck on abnormal screen" in first["detail"]
    assert first["recovery"]["ok"] is False and first["recovery"]["presses"] == pe.dismiss_labels(6)
    assert second["status"] == "failed" and second["reason"] == "approach-readback"
    assert report["counts"]["recoveries"] == 0


def test_the_recovery_cap_is_the_explorer_cap_and_it_fails_the_cell_before_any_key(tmp_path, monkeypatch):
    monkeypatch.setattr(ex, "MAX_RECOVERIES", 0)
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.encounter_ups = {1}
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": [C1]}))
    assert code == 0
    rec = report["records"][0]
    assert rec["status"] == "failed" and rec["reason"] == "abnormal-stuck"
    assert "cap of 0 recoveries" in rec["detail"]
    assert rec["recovery"]["presses"] == []
    assert world.win32.keys.count(VK_F) == 0


def test_an_abnormal_baseline_is_recovered_and_the_cell_fails_without_pressing_up(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.encounter_lefts = {1}                     # the approach turn starts an encounter
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": [C1]}))
    assert code == 0
    rec = report["records"][0]
    assert rec["status"] == "failed" and rec["reason"] == "abnormal-baseline"
    assert rec["baseline"]["abnormal"] is True and rec["after"] is None
    assert world.win32.keys.count(VK_UP) == 0                            # `up` is never sent on an abnormal screen
    assert world.win32.keys.count(VK_F) == 1
    assert report["ram_dumps"]["count"] == 1                             # only the baseline pair's first dump


def test_the_ram_dump_cap_stops_the_run_before_a_cell_that_would_exceed_it(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": THREE}),
                             max_ram_dumps=2)
    assert code == 0 and report["status"] == "max-ram-dumps"
    assert [r["status"] for r in report["records"]] == ["ok", "not-run", "not-run"]
    assert report["records"][1]["reason"] == "max-ram-dumps"
    assert report["ram_dumps"]["count"] == 2 and report["ram_dumps"]["cap"] == 2
    assert world.kills == [(OUR_PID, False)]


def test_probe_does_only_the_first_cell_and_saves_its_window(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    code, report = probe_run(world, install, out, write_cells(tmp_path, {"cells": THREE}), probe=True)
    assert code == 0 and report["status"] == "probe"
    assert [r["status"] for r in report["records"]] == ["ok", "not-run", "not-run"]
    assert report["records"][1]["reason"] == "probe"
    assert world.pos_writes() == [bytes((2, 5, 4))]
    assert (out / "shots" / "cell001-before.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert (out / "shots" / "cell001-after.png").exists()


def test_five_failed_cells_in_a_row_abort_the_run_and_stop_our_pid(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.drop_all = True                           # no turn ever happens
    cells = [cell("GEO2.DAX/20", x, 5, 2) for x in range(1, 8)]
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": cells}))
    assert code == 1 and report["status"] == "aborted-consecutive-failures"
    assert [r["status"] for r in report["records"]].count("failed") == ss.CONSECUTIVE_FAILURE_LIMIT == 5
    assert report["records"][-1]["reason"] == "aborted-consecutive-failures"
    assert world.kills == [(OUR_PID, False)] and report["stop_exit"] == 0


def test_the_geo_body_is_poked_only_when_it_changes(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    cells = [cell("GEO2.DAX/21", 1, 1, 2), cell("GEO2.DAX/21", 2, 2, 2)]
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": cells}))
    assert code == 0
    assert world.geo_writes() == [BLOCK_B]
    assert [r["geo_poked"] for r in report["records"]] == [True, False]


# ---------------------------------------------------------------- the report

def test_events_json_carries_the_required_fields(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    cells_path = write_cells(tmp_path, {"cells": THREE})
    code, _ = probe_run(world, install, out, cells_path, after_keys="space")
    report = read_events(out)
    assert report["schema"] == "openua.por-event-probe" and report["schema_version"] == 1
    assert report["playable"] is False and report["observation_only"] is True
    assert report["emulator_ram_edited"] is True
    assert report["original_geo"] == {"sha256": sha(BLOCK_A), "block": "GEO2.DAX/20", "length": GEO_LEN}
    assert report["cells"] == {"path": str(cells_path), "sha256": ex.sha256_bytes(cells_path.read_bytes()),
                               "count": 3, "probe": False}
    assert report["after_keys"] == ["space"]
    assert report["caps"]["max_cells"] == 120 and report["caps"]["max_ram_dumps"] == 60
    assert report["caps"]["up_wait_s"] == 2.0 and report["caps"]["approach_wait_s"] == 1.0
    assert report["caps"]["recovery_cap"] == ex.MAX_RECOVERIES
    assert report["caps"]["poke_windows"] == [[0x1B4AD, 3], [0x3DA10, 1024], [0x1B4B1, 1]]
    assert set(report["counts"]) == {"cells", "cells_processed", "ok", "abnormal_recovered", "failed", "skipped",
                                     "not_run", "moved", "reached", "abnormal_after_up", "approach_attempts",
                                     "geo_pokes", "pos_pokes", "keys_sent", "recoveries"}
    assert report["counts"]["cells"] == 3 and report["counts"]["ok"] == 3
    assert report["versions"]["por_event_probe"] == pe.TOOL_VERSION
    assert report["started_utc"] and report["finished_utc"]
    assert report["exit_code"] == 0 and report["stop_exit"] == 0 and report["status"] == "complete"
    first = report["records"][0]
    assert set(first["baseline"]) == {"pos", "png", "ram", "frame_sha256", "mask_diff", "abnormal"}
    assert set(first["after"]) == {"pos", "moved", "reached", "abnormal", "mask_diff", "frame_sha256", "png", "ram"}
    assert first["baseline"]["png"]["file"] == "shots/cell001-before.png"
    assert first["after"]["png"]["sha256"] == ex.sha256_bytes((out / "shots" / "cell001-after.png").read_bytes())
    assert first["after"]["ram"]["sha256"] == ex.sha256_bytes((out / "ram" / "cell001-after.bin").read_bytes())
    assert report["ram_dumps"]["count"] == 6 and report["ram_dumps"]["total_bytes"] == 6 * RAM_BYTES


def test_events_json_is_written_for_an_error_too(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.peek_fails = True                         # the original GEO read fails
    out = tmp_path / "out"
    code, _ = probe_run(world, install, out, write_cells(tmp_path, {"cells": THREE}))
    assert code == 1
    report = read_events(out)
    assert report["status"] == "error" and "GameLinkError" in report["error"]
    assert report["stop_exit"] == 0
    assert world.kills == [(OUR_PID, False)]


def test_events_json_is_deterministic_across_two_runs_except_timestamps(tmp_path):
    install = make_install(tmp_path)
    cells = write_cells(tmp_path, {"cells": THREE}, name="c.json")
    outs = []
    for name in ("first", "second"):
        base = tmp_path / name
        base.mkdir()
        world = World(base)
        world.game.drop_lefts = {1}
        world.game.encounter_ups = {2}
        out = base / "out"
        probe_run(world, install, out, cells, after_keys="space")
        outs.append(out)
    for rel in ("ram/cell001-before.bin", "ram/cell002-after.bin", "shots/cell002-after.png",
                "shots/cell002-after-keys.png", "shots/abnormal-01.png"):
        assert (outs[0] / rel).read_bytes() == (outs[1] / rel).read_bytes(), rel
    first, second = read_events(outs[0]), read_events(outs[1])
    for key in ("started_utc", "finished_utc", "out_dir", "launch"):
        first.pop(key, None)
        second.pop(key, None)
    assert first == second


def test_only_our_pid_is_stopped_and_a_user_dosbox_is_refused_untouched(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    assert pe.main(argv_for(tmp_path / "out", install, write_cells(tmp_path, {"cells": THREE})),
                   deps=world.deps) == 0
    assert world.kills == [(OUR_PID, False)]
    other = World(tmp_path / "other", running=[user_running()])
    out2 = tmp_path / "out2"
    assert pe.main(argv_for(out2, install, write_cells(tmp_path / "other", {"cells": THREE})),
                   deps=other.deps) == 2
    assert other.launches == [] and other.kills == []
    assert USER_PID not in [pid for pid, _ in other.kills]


def test_the_cli_run_prints_the_report_and_the_stop_line(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    assert pe.main(argv_for(tmp_path / "out", install, write_cells(tmp_path, {"cells": [C1]})),
                   deps=world.deps) == 0
    printed = capsys.readouterr().out
    # run.cmd_stop prints its own "stopped PID" line before the JSON, as the other probes' runs do.
    assert printed.startswith("stopped PID")
    assert '"schema": "openua.por-event-probe"' in printed


# ---------------------------------------------------------------- --after-keys-always

def test_ram_dumps_per_cell_is_two_and_three_with_after_keys_always():
    assert pe.ram_dumps_per_cell(False) == 2 and pe.ram_dumps_per_cell(True) == 3


def test_flag_off_presses_no_extra_keys_on_a_normal_screen(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    code, report = probe_run(world, install, out, write_cells(tmp_path, {"cells": [C1]}), after_keys="space")
    assert code == 0, report
    rec = report["records"][0]
    assert rec["status"] == "ok" and rec["after_keys"] is None and rec["recovery"] is None
    assert world.win32.keys.count(VK_SPACE) == 0
    assert report["counts"]["keys_sent"] == 2                        # left, up
    assert not (out / "shots" / "cell001-after-keys.png").exists()
    assert not (out / "ram" / "cell001-after-keys.bin").exists()
    assert report["ram_dumps"]["count"] == 2 and report["caps"]["ram_dumps_per_cell"] == 2
    assert report["caps"]["after_keys_always"] is False and report["after_keys_always"] is False


def test_flag_on_presses_the_keys_once_on_a_normal_screen_and_records_png_and_ram(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    code, report = probe_run(world, install, out, write_cells(tmp_path, {"cells": [C1]}), after_keys="space",
                             after_keys_always=True)
    assert code == 0, report
    rec = report["records"][0]
    assert rec["status"] == "ok" and rec["recovery"] is None        # a normal screen never runs the chain
    assert world.win32.keys.count(VK_SPACE) == 1                     # once, after the up
    assert report["counts"]["keys_sent"] == 3                        # left, up, space
    after_keys = rec["after_keys"]
    assert after_keys["keys"] == ["space"] and after_keys["trigger"] == "always"
    assert after_keys["after_keys_always"] is True and after_keys["abnormal"] is False
    png = out / "shots" / "cell001-after-keys.png"
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert after_keys["png"]["sha256"] == ex.sha256_bytes(png.read_bytes())
    dump = out / "ram" / "cell001-after-keys.bin"
    assert dump.stat().st_size == RAM_BYTES
    assert after_keys["ram"] == {"file": "ram/cell001-after-keys.bin", "bytes": RAM_BYTES,
                                 "sha256": ex.sha256_bytes(dump.read_bytes())}
    assert report["ram_dumps"]["count"] == 3 and report["ram_dumps"]["total_bytes"] == 3 * RAM_BYTES
    assert report["counts"]["recoveries"] == 0


def test_flag_on_with_an_abnormal_screen_presses_once_and_takes_the_extra_dump_too(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.encounter_ups = {1}
    world.game.space_clears = True
    out = tmp_path / "out"
    code, report = probe_run(world, install, out, write_cells(tmp_path, {"cells": [C1]}), after_keys="space",
                             after_keys_always=True)
    assert code == 0, report
    rec = report["records"][0]
    assert rec["status"] == "abnormal-recovered"
    assert world.win32.keys.count(VK_SPACE) == 1 and world.win32.keys.count(VK_F) == 0
    assert rec["after_keys"]["trigger"] == "abnormal" and rec["after_keys"]["abnormal"] is False
    assert rec["recovery"] == {"ok": True, "by": "after-keys", "presses": []}
    assert (out / "ram" / "cell001-after-keys.bin").exists()
    assert report["ram_dumps"]["count"] == 3


@pytest.mark.parametrize("max_ram_dumps, statuses, dumps", [
    (6, ["ok", "ok", "not-run"], 6),          # two 3-dump cells fit exactly; the third is not started
    (5, ["ok", "not-run", "not-run"], 3),     # 5 < 6: the second cell would need 6 dumps in all
    (3, ["ok", "not-run", "not-run"], 3),     # exactly one cell
])
def test_the_dump_cap_counts_three_per_cell_with_after_keys_always(tmp_path, max_ram_dumps, statuses, dumps):
    install = make_install(tmp_path)
    world = World(tmp_path)
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": THREE}),
                             after_keys="space", after_keys_always=True, max_ram_dumps=max_ram_dumps)
    assert code == 0, report
    assert [r["status"] for r in report["records"]] == statuses
    assert report["status"] == "max-ram-dumps"
    assert report["ram_dumps"]["count"] == dumps and report["ram_dumps"]["cap"] == max_ram_dumps
    assert report["caps"]["ram_dumps_per_cell"] == 3 and report["caps"]["max_ram_dumps"] == max_ram_dumps
    first_not_run = next(r for r in report["records"] if r["status"] == "not-run")
    assert first_not_run["reason"] == "max-ram-dumps"
    assert world.kills == [(OUR_PID, False)]


@pytest.mark.parametrize("extra, why", [
    (["--after-keys-always"], "--after-keys-always needs --after-keys"),
    (["--after-keys-always", "--after-keys", "  "], "--after-keys-always needs --after-keys"),
    (["--after-keys-always", "--after-keys", "space", "--max-ram-dumps", "2"],
     "must be at least 3 (one cell with --after-keys-always), not 2"),
])
def test_after_keys_always_is_refused_without_keys_or_a_cap_of_three(tmp_path, capsys, extra, why):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": THREE}), *extra),
                   deps=world.deps) == 2
    assert why in capsys.readouterr().err
    assert not out.exists() and world.launches == [] and world.region.writes == []


def test_after_keys_always_is_recorded_in_the_events_json_caps_and_args(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    code, _ = probe_run(world, install, out, write_cells(tmp_path, {"cells": [C1]}), after_keys="space",
                        after_keys_always=True)
    assert code == 0
    report = read_events(out)
    assert report["after_keys_always"] is True and report["after_keys"] == ["space"]
    assert report["caps"]["after_keys_always"] is True and report["caps"]["ram_dumps_per_cell"] == 3
    assert report["records"][0]["after_keys"]["after_keys_always"] is True


# ---------------------------------------------------------------- --reload-each-cell

SLOT1_ITEM, LOAD_ITEM = 4347 + 1, 5204      # the slot-1 menu entry and the "Load state" command
VK_L, VK_A = 0x4C, 0x41                     # the save preamble: `l`, then the save letter `a`


def record_calls(world):
    """Wraps the fake Win32 so the probe's menu commands and key presses are logged in order."""
    calls = []
    real_menu, real_key = world.win32.post_command, world.win32.post_key_down

    def menu(hwnd, item_id):
        calls.append(("menu", item_id))
        return real_menu(hwnd, item_id)

    def key(hwnd, vk, lparam):
        calls.append(("key", vk))
        return real_key(hwnd, vk, lparam)

    world.win32.post_command = menu
    world.win32.post_key_down = key
    return calls


def restore_on_load(world):
    """A load puts the RAM back to the saved state, as the real save slot does. Without this the fake's RAM
    would keep the last cell's bytes and a reload could not be told apart from no reload at all."""
    saved = bytes(world.game.buf)
    real_load = world.game.load

    def load():
        world.game.buf[:] = saved
        world.game.encounter = False
        real_load()

    world.game.load = load


def drop_loads(world, attempts, error=None):
    """The load-state commands numbered in `attempts` (1-based; the start-up load is 1) do not load: the
    image stays as it was. With `error`, the menu post raises instead."""
    real = world.win32.post_command
    count = {"n": 0}

    def post(hwnd, item_id):
        if item_id == LOAD_ITEM:
            count["n"] += 1
            if count["n"] in attempts:
                if error is not None:
                    raise error
                return True
        return real(hwnd, item_id)

    world.win32.post_command = post


def test_flag_off_the_call_sequence_is_the_start_up_then_each_cell_without_any_reload(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    calls = record_calls(world)
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": THREE}))
    assert code == 0, report
    one_cell = [("key", VK_LEFT), ("key", VK_UP)]
    assert calls == [("menu", SLOT1_ITEM), ("menu", LOAD_ITEM), ("key", VK_L), ("key", VK_A)] + one_cell * 3
    assert "reloads" not in report and "reload_each_cell" not in report
    assert all("reload" not in r for r in report["records"])


def test_flag_on_inserts_exactly_one_reload_before_each_cell_but_the_first(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    restore_on_load(world)                                    # the reload puts the saved RAM back
    calls = record_calls(world)
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": THREE}),
                             reload_each_cell=True)
    assert code == 0, report
    start_up = [("menu", SLOT1_ITEM), ("menu", LOAD_ITEM), ("key", VK_L), ("key", VK_A)]
    cell_keys = [("key", VK_LEFT), ("key", VK_UP)]
    # The reload is the start-up sequence again: slot, load, then the preamble `l`, `a`.
    assert calls == start_up + cell_keys + start_up + cell_keys + start_up + cell_keys
    assert report["reloads"] == 2 and report["reload_failures"] == 0 and report["reload_each_cell"] is True
    assert "reload" not in report["records"][0]
    assert [r["reload"]["ok"] for r in report["records"][1:]] == [True, True]
    assert report["ram_dumps"]["count"] == 6                  # a reload takes no RAM dump


def test_a_reload_puts_the_geo_body_back_so_the_same_block_is_poked_again(tmp_path):
    install = make_install(tmp_path)
    same_block = [cell("GEO2.DAX/21", 1, 1, 2), cell("GEO2.DAX/21", 2, 2, 2)]
    world = World(tmp_path / "on")
    restore_on_load(world)
    code, report = probe_run(world, install, tmp_path / "on-out", write_cells(tmp_path, {"cells": same_block}),
                             reload_each_cell=True)
    assert code == 0, report
    # The reload restored the original block (BLOCK_A), so cell 2 must poke BLOCK_B again.
    assert world.geo_writes() == [BLOCK_B, BLOCK_B]
    assert report["counts"]["geo_pokes"] == 2
    off = World(tmp_path / "off")
    restore_on_load(off)
    code, report = probe_run(off, install, tmp_path / "off-out", write_cells(tmp_path, {"cells": same_block}))
    assert code == 0 and off.geo_writes() == [BLOCK_B]        # without a reload the buffer already holds it


def test_a_reload_whose_image_does_not_change_fails_that_cell_and_the_next_cell_still_reloads(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    restore_on_load(world)
    drop_loads(world, {2})                                    # the reload before cell 2 does not load
    out = tmp_path / "out"
    code, report = probe_run(world, install, out, write_cells(tmp_path, {"cells": THREE}), reload_each_cell=True)
    assert code == 0 and report["status"] == "complete"
    first, second, third = report["records"]
    assert [r["status"] for r in report["records"]] == ["ok", "failed", "ok"]
    assert second["reason"] == "reload-failed"
    assert second["reload"]["ok"] is False and "did not change" in second["reload"]["detail"]
    assert second["baseline"] is None and second["after"] is None    # the cell never started
    assert third["reload"]["ok"] is True
    assert report["reloads"] == 2 and report["reload_failures"] == 1
    assert [f["reason"] for f in report["failed"]] == ["reload-failed"]
    assert report["ram_dumps"]["count"] == 4                  # cells 1 and 3 only: the failed cell dumps nothing
    assert not (out / "ram" / "cell002-before.bin").exists()
    assert (out / "ram" / "cell003-before.bin").exists()


def test_a_reload_that_raises_is_a_failed_reload_not_a_crash(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    restore_on_load(world)
    drop_loads(world, {2}, error=pe.ui.UiError("menu bar gone (test)"))
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": THREE}),
                             reload_each_cell=True)
    assert code == 0 and report["status"] == "complete"
    assert report["records"][1]["reason"] == "reload-failed"
    assert report["records"][1]["reload"]["detail"] == "UiError: menu bar gone (test)"
    assert report["records"][2]["status"] == "ok" and report["reload_failures"] == 1


def test_five_reload_failures_in_a_row_abort_the_run_and_stop_our_pid(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    restore_on_load(world)
    drop_loads(world, set(range(2, 100)))                     # every reload after the first fails
    cells = [cell("GEO2.DAX/20", x, 5, 2) for x in range(1, 9)]
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": cells}),
                             reload_each_cell=True)
    assert code == 1 and report["status"] == "aborted-consecutive-failures"
    assert [r["status"] for r in report["records"]] == ["ok"] + ["failed"] * 5 + ["not-run"] * 2
    assert [r["reason"] for r in report["records"][1:6]] == ["reload-failed"] * 5
    assert report["reloads"] == 5 and report["reload_failures"] == 5
    assert world.kills == [(OUR_PID, False)] and report["stop_exit"] == 0


def test_a_cell_with_no_approach_cell_does_not_reload(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    restore_on_load(world)
    cells = [cell("GEO2.DAX/21", 0, 5, 2), C1, C2]           # the first is skipped: nothing touched yet
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": cells}),
                             reload_each_cell=True)
    assert code == 0
    assert [r["status"] for r in report["records"]] == ["skipped", "ok", "ok"]
    assert report["reloads"] == 1                             # only before C2, the first cell that touched the game


def test_probe_with_the_reload_flag_does_only_the_first_cell_and_reloads_nothing(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    code, report = probe_run(world, install, tmp_path / "out", write_cells(tmp_path, {"cells": THREE}),
                             probe=True, reload_each_cell=True)
    assert code == 0 and report["status"] == "probe"
    assert [r["status"] for r in report["records"]] == ["ok", "not-run", "not-run"]
    assert report["reloads"] == 0


def test_the_reload_flag_is_parsed_and_off_by_default():
    base = argv_for(Path("o"), Path("i"), Path("c.json"))
    assert pe.build_parser().parse_args(base).reload_each_cell is False
    assert pe.build_parser().parse_args(base + ["--reload-each-cell"]).reload_each_cell is True


def test_dry_run_plan_says_reload_each_cell_yes_or_no(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    cells = write_cells(tmp_path, {"cells": THREE})
    assert pe.main(argv_for(out, install, cells, "--dry-run", "--reload-each-cell"), deps=world.deps) == 0
    text = capsys.readouterr().out
    assert "reload each cell: yes" in text and "about 6 s each" in text
    assert pe.main(argv_for(out, install, cells, "--dry-run"), deps=world.deps) == 0
    assert "reload each cell: no" in capsys.readouterr().out
    assert not out.exists() and world.launches == [] and world.region.writes == []


def test_reload_is_refused_before_anything_starts_when_the_save_settle_is_unknown(tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(pe.survey, "PREAMBLES", {})           # no settle known for save `a`
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": THREE}), "--reload-each-cell"),
                   deps=world.deps) == 2
    assert "no load-state settle" in capsys.readouterr().err
    assert not out.exists() and world.launches == [] and world.region.writes == []


def test_events_json_carries_the_reload_counters_only_with_the_flag(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path / "on")
    restore_on_load(world)
    drop_loads(world, {2})
    out = tmp_path / "on-out"
    probe_run(world, install, out, write_cells(tmp_path, {"cells": THREE}), reload_each_cell=True)
    report = read_events(out)
    assert report["reload_each_cell"] is True and report["reloads"] == 2 and report["reload_failures"] == 1
    plain_world = World(tmp_path / "off")
    plain_out = tmp_path / "off-out"
    probe_run(plain_world, install, plain_out, write_cells(tmp_path, {"cells": THREE}))
    plain = read_events(plain_out)
    assert "reloads" not in plain and "reload_failures" not in plain and "reload_each_cell" not in plain


# ---------------------------------------------------------------- --save-file: the sidecar's block

def saved_copy(base, *, area=2, block=21, schema="openua.por-area-save", name="SAVGAMA.DAT"):
    """A save file plus its por_area_save sidecar next to it (the save bytes are never read here)."""
    save = base / name
    save.write_bytes(b"\x00" * 13137)
    doc = {"schema": schema, "schema_version": 1, "area": area, "block": block, "playable": False}
    save.with_name(name + ".json").write_text(json.dumps(doc), encoding="utf-8")
    return save


def check_run(world, install, cells_path, save_file, *, allow=False, out=None):
    return pe.run_event_probe(out or world.work.parent / "out", "a", install, 1, cells_path, "",
                              pe.DEFAULT_MAX_RAM_DUMPS, False, None, world.deps, dry_run=True,
                              save_file=save_file, allow_other_blocks=allow)


def test_read_save_block_is_none_without_a_save_file_or_a_sidecar(tmp_path):
    assert pe.read_save_block(None) is None
    bare = tmp_path / "SAVGAMA.DAT"
    bare.write_bytes(b"\x00")
    assert pe.read_save_block(bare) is None


def test_read_save_block_reads_area_and_block_from_the_sidecar(tmp_path):
    assert pe.read_save_block(saved_copy(tmp_path, area=2, block=21)) == "GEO2.DAX/21"


@pytest.mark.parametrize("kwargs, why", [
    ({"schema": "openua.something-else"}, "is not an openua.por-area-save sidecar"),
    ({"area": "2"}, "has no integer area and block"),
    ({"block": None}, "has no integer area and block"),
    ({"block": True}, "has no integer area and block"),
])
def test_a_sidecar_that_is_not_a_readable_area_save_sidecar_is_refused(tmp_path, kwargs, why):
    with pytest.raises(pe.CellRefused, match=re.escape(why)):
        pe.read_save_block(saved_copy(tmp_path, **kwargs))


def test_a_sidecar_that_is_not_json_is_refused(tmp_path):
    save = tmp_path / "SAVGAMA.DAT"
    save.write_bytes(b"\x00")
    save.with_name("SAVGAMA.DAT.json").write_text("{not json", encoding="utf-8")
    with pytest.raises(pe.CellRefused, match="is not readable JSON"):
        pe.read_save_block(save)


def test_a_cell_on_another_block_is_refused_by_name_and_nothing_starts(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    save = saved_copy(tmp_path, area=2, block=21)
    cells = write_cells(tmp_path, {"cells": [cell("GEO2.DAX/21", 1, 1, 2), cell("GEO2.DAX/20", 3, 5, 2)]})
    assert pe.main(argv_for(out, install, cells, "--save-file", str(save)), deps=world.deps) == 2
    err = capsys.readouterr().err
    assert "CellRefused" in err and "cells[1] is on GEO2.DAX/20" in err
    assert "was made for GEO2.DAX/21" in err and "5119..12797" in err and "--allow-other-blocks" in err
    assert not out.exists() and world.launches == [] and world.region.writes == []


def test_cells_on_the_saved_block_pass_the_check(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    save = saved_copy(tmp_path, area=2, block=21)
    cells = write_cells(tmp_path, {"cells": [cell("GEO2.DAX/21", 1, 1, 2), cell("GEO2.DAX/21", 9, 1, 4)]})
    code, report = check_run(world, install, cells, save)
    assert code == 0 and report["dry_run"] is True


def test_allow_other_blocks_skips_the_check(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    save = saved_copy(tmp_path, area=2, block=21)
    cells = write_cells(tmp_path, {"cells": [cell("GEO2.DAX/20", 3, 5, 2)]})
    with pytest.raises(pe.CellRefused):
        check_run(world, install, cells, save)
    code, report = check_run(world, install, cells, save, allow=True)
    assert code == 0 and report["dry_run"] is True


def test_no_sidecar_keeps_the_current_behaviour(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    save = tmp_path / "SAVGAMA.DAT"
    save.write_bytes(b"\x00" * 13137)
    cells = write_cells(tmp_path, {"cells": [cell("GEO2.DAX/20", 3, 5, 2), cell("GEO2.DAX/21", 1, 1, 2)]})
    code, _ = check_run(world, install, cells, save)
    assert code == 0


def test_parser_takes_save_file_and_allow_other_blocks_and_defaults_off():
    args = pe.build_parser().parse_args(argv_for(Path("o"), Path("i"), Path("c.json")))
    assert args.save_file is None and args.allow_other_blocks is False
    args = pe.build_parser().parse_args(
        argv_for(Path("o"), Path("i"), Path("c.json"), "--save-file", "S.DAT", "--allow-other-blocks"))
    assert args.save_file == Path("S.DAT") and args.allow_other_blocks is True


# ---------------------------------------------------------------- --extra-poke (T2.22a)

EVENT_BYTE = 0x1B4B1


def watch_writes(world, calls, stuck_address=None, stuck_times=0):
    """Logs every RAM write into `calls` as ("write", offset, data), in order with the key presses that
    record_calls logs. The first `stuck_times` writes to `stuck_address` do not reach the RAM, so the
    read-back finds the old byte: a read-back mismatch."""
    real = world.region.write
    stuck = {"left": stuck_times}

    def write(offset, data):
        off = offset - gl.RAM_DATA_OFFSET
        calls.append(("write", off, bytes(data)))
        if off == stuck_address and stuck["left"] > 0:
            stuck["left"] -= 1
            return None
        return real(offset, data)

    world.region.write = write


def extra_writes(calls, address):
    return [c for c in calls if c[0] == "write" and c[1] == address]


def test_extra_pokes_are_written_after_the_baseline_and_before_up_in_the_order_given(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    calls = record_calls(world)
    watch_writes(world, calls)
    cells = write_cells(tmp_path, {"cells": [C1]})
    assert pe.main(argv_for(out, install, cells, "--extra-poke", "0x1B4B1:0x2A",
                            "--extra-poke", f"{0x3DA10 + 5}:7"), deps=world.deps) == 0
    report = read_events(out)
    record = report["records"][0]
    assert record["status"] == "ok" and report["status"] == "complete"
    assert record["extra_pokes"] == [{"addr": 0x1B4B1, "value": 0x2A, "observed": 0x2A},
                                     {"addr": 0x3DA15, "value": 7, "observed": 7}]
    # the baseline dump is taken before the pokes: the event byte is still 0 in it, 0x2A in the after dump
    before = (out / "ram" / "cell001-before.bin").read_bytes()
    after = (out / "ram" / "cell001-after.bin").read_bytes()
    assert before[EVENT_BYTE] == 0 and after[EVENT_BYTE] == 0x2A
    # the order of the calls: left (the approach turn), the event byte, the GEO byte, then up
    left_at = calls.index(("key", VK_LEFT))
    first = calls.index(("write", EVENT_BYTE, b"\x2a"))
    second = calls.index(("write", 0x3DA15, b"\x07"))
    up_at = calls.index(("key", VK_UP))
    assert left_at < first < second < up_at
    assert world.game.ups == 1
    assert len(extra_writes(calls, EVENT_BYTE)) == 1      # a clean readback is not retried


def test_an_extra_poke_that_misreads_once_is_retried_once_and_then_applied(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    calls = record_calls(world)
    watch_writes(world, calls, stuck_address=EVENT_BYTE, stuck_times=1)
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": [C1]}),
                            "--extra-poke", "0x1B4B1:0x2A"), deps=world.deps) == 0
    record = read_events(out)["records"][0]
    assert record["status"] == "ok"
    assert record["extra_pokes"] == [{"addr": EVENT_BYTE, "value": 0x2A, "observed": 0x2A}]
    assert len(extra_writes(calls, EVENT_BYTE)) == 2 and world.game.ups == 1


def test_an_extra_poke_that_never_reads_back_fails_the_cell_before_up(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    calls = record_calls(world)
    watch_writes(world, calls, stuck_address=EVENT_BYTE, stuck_times=99)
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": [C1]}),
                            "--extra-poke", "0x1B4B1:0x2A"), deps=world.deps) == 0
    report = read_events(out)
    record = report["records"][0]
    assert record["status"] == "failed" and record["reason"] == "extra-poke-readback"
    assert record["extra_pokes"] == [{"addr": EVENT_BYTE, "value": 0x2A, "observed": 0}]
    assert record["baseline"] is not None and record["after"] is None     # no up followed
    assert world.game.ups == 0
    assert len(extra_writes(calls, EVENT_BYTE)) == pe.REDO_ATTEMPTS
    assert [f["reason"] for f in report["failed"]] == ["extra-poke-readback"]
    assert "observed 0x00" in report["failed"][0]["detail"] and "2 attempt(s)" in report["failed"][0]["detail"]
    assert report["ram_dumps"]["count"] == 1                              # the baseline dump only


def test_a_poke_into_the_geo_buffer_makes_the_next_cell_repoke_its_own_body(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    cells = write_cells(tmp_path, {"cells": [C1, C3]})   # both on GEO2.DAX/20, whose body is already in RAM
    assert pe.main(argv_for(out, install, cells, "--extra-poke", "0x3DA10:0x07"), deps=world.deps) == 0
    report = read_events(out)
    assert [r["status"] for r in report["records"]] == ["ok", "ok"]
    assert report["records"][1]["geo_poked"] is True     # the byte made the buffer differ from block 20
    # cell 1: the extra byte only. cell 2: its own body is poked again (the buffer no longer holds it), then the
    # extra byte, which every cell gets.
    assert world.geo_writes() == [b"\x07", BLOCK_A, b"\x07"]


def test_extra_poke_addresses_outside_the_allow_list_are_refused_by_name(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": THREE}),
                            "--extra-poke", "0x1B4B2:1"), deps=world.deps) == 2
    err = capsys.readouterr().err
    assert "not allowed" in err and "0x1b4b1" in err and "0x3da10..0x3de0f" in err
    assert not out.exists() and world.launches == [] and world.region.writes == []


@pytest.mark.parametrize("extra, why", [
    (("--extra-poke", "0x1B4B2:1"), "not allowed"),           # one byte after the event byte
    (("--extra-poke", "0x1B4B0:1"), "not allowed"),           # one byte before it
    (("--extra-poke", "0x3DE10:1"), "not allowed"),           # first byte after the GEO buffer
    (("--extra-poke", "0x1B4AD:1"), "not allowed"),           # the party position, not on the list
    (("--extra-poke", "0x1B4B1:256"), "not one byte"),
    (("--extra-poke", "0x1B4B1:-1"), "is not ADDR:VAL"),
    (("--extra-poke", "0x1B4B1"), "is not ADDR:VAL"),
    (("--extra-poke", "0x1B4B1:0x05:1"), "is not ADDR:VAL"),
    (("--extra-poke", "xyz:1"), "is not ADDR:VAL"),
    (("--extra-poke", "0x1B4B1:"), "is not ADDR:VAL"),
    (("--extra-poke", "0x1B4B1:1", "--extra-poke", "0x1B4B1:2", "--extra-poke", "0x1B4B1:3",
      "--extra-poke", "0x1B4B1:4", "--extra-poke", "0x1B4B1:5"), "at most 4"),
])
def test_bad_extra_pokes_are_refused_before_anything_starts(tmp_path, capsys, extra, why):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": THREE}), *extra),
                   deps=world.deps) == 2
    assert why in capsys.readouterr().err
    assert not out.exists() and world.launches == [] and world.region.writes == []


@pytest.mark.parametrize("items, pokes", [
    (None, ()),
    ([], ()),
    (["0x1B4B1:0x05"], ((0x1B4B1, 5),)),
    ([f"{0x1B4B1}:255"], ((0x1B4B1, 255),)),                  # decimal form
    (["0X1b4b1:0X10"], ((0x1B4B1, 16),)),
    (["0x3DA10:0"], ((0x3DA10, 0),)),
    (["0x3DE0F:0x7f"], ((0x3DE0F, 127),)),                    # the last GEO byte
    (["0x1B4B1:1", "0x3DA10:2", "0x3DA11:3", "0x1B4B1:4"],
     ((0x1B4B1, 1), (0x3DA10, 2), (0x3DA11, 3), (0x1B4B1, 4))),
])
def test_parse_extra_pokes_accepts_the_allowed_shapes_in_order(items, pokes):
    assert pe.parse_extra_pokes(items) == pokes


def test_extra_poke_allow_list_is_the_event_byte_and_the_geo_buffer_and_matches_the_windows():
    assert pe.EXTRA_POKE_RANGES == ((0x1B4B1, 1), (0x3DA10, 1024))
    assert pe.EXTRA_POKE_RANGES[1] == gl.POKE_WINDOWS[1]
    assert pe.EXTRA_POKE_MAX == 4


def test_extra_poke_is_repeatable_and_off_by_default_on_the_command_line():
    base = argv_for(Path("o"), Path("i"), Path("c.json"))
    assert pe.build_parser().parse_args(base).extra_poke is None
    args = pe.build_parser().parse_args(base + ["--extra-poke", "0x1B4B1:5", "--extra-poke", "0x3DA10:6"])
    assert args.extra_poke == ["0x1B4B1:5", "0x3DA10:6"]


def test_dry_run_plan_prints_the_extra_pokes_and_creates_nothing(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    cells = write_cells(tmp_path, {"cells": THREE})
    assert pe.main(argv_for(out, install, cells, "--dry-run", "--extra-poke", "0x1B4B1:0x05",
                            "--extra-poke", "0x3DA10:7"), deps=world.deps) == 0
    text = capsys.readouterr().out
    assert "extra pokes:  0x1b4b1=0x05, 0x3da10=0x07 (after the baseline dump, before up" in text
    assert "poke windows:  [0x1b4ad, 0x1b4b0), [0x3da10, 0x3de10), [0x1b4b1, 0x1b4b2)" in text
    assert not out.exists() and world.launches == [] and world.region.writes == []


def test_default_runs_carry_no_extra_pokes_key_and_write_no_event_byte(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    calls = record_calls(world)
    watch_writes(world, calls)
    assert pe.main(argv_for(out, install, write_cells(tmp_path, {"cells": THREE})), deps=world.deps) == 0
    report = read_events(out)
    assert all("extra_pokes" not in record for record in report["records"])
    assert extra_writes(calls, EVENT_BYTE) == []
    assert pe.main(argv_for(tmp_path / "plan", install, write_cells(tmp_path, {"cells": THREE}), "--dry-run"),
                   deps=world.deps) == 0
    assert "extra pokes:  none" in capsys.readouterr().out
