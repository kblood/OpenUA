"""Tests for tools/por_explore.py (adaptive explorer for the DOSBox-X harness).

Everything here is synthetic. A fake Maze stands in for the game: a small grid with walls, a
position/GEO block served through a fake GameLink, and a window whose capture is a pixel-doubled
EGA frame that encodes (x, y, facing) and the forward wall. Each test builds a temporary data/work
tree with a fake exe and conf, a fake process table, a fake Win32 layer and fake launcher, killer,
sleep and clock (the clock advances only with sleep). A synthetic GEO*.DAX is built in tmp_path.
An autouse fixture makes any subprocess call, any real ctypes WinDLL/windll call fail the test.
No DOSBox-X is started, messaged, captured or stopped; the user's own DOSBox-X is never touched.
"""
import base64
import ctypes
import hashlib
import json
import os
import struct
import subprocess
import sys
import zlib
from datetime import datetime, timezone
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_dosbox_run as run  # noqa: E402
import por_dosbox_ui as ui  # noqa: E402
import por_explore as ex  # noqa: E402
import por_gamelink as gl  # noqa: E402
import por_m1_capture as m1  # noqa: E402
import por_survey as survey  # noqa: E402
import por_view_tiles as vt  # noqa: E402

OUR_PID = 4711
USER_PID = 22556
RETAIL = run.RETAIL_ROOT
NOW = datetime(2026, 11, 20, 9, 0, 0, tzinfo=timezone.utc)
POS_ADDR = 0x1B4AD
GEO_ADDR = 0x3DA10
W, H = 650, 455            # the smallest window that holds the 640x400 client at origin 8,51
# Set-1 scancodes for the keys these tests use (the fake MapVirtualKey table).
SCAN = {0x10: 0x2A, 0x11: 0x1D, 0x12: 0x38, 0x41: 0x1E, 0x46: 0x21, 0x4A: 0x24, 0x4C: 0x26,
        0x58: 0x2D, 0x78: 0x43, 0x7A: 0x57, 0x73: 0x3E, 0x25: 0x4B, 0x26: 0x48, 0x27: 0x4D,
        0x28: 0x50, 0x0D: 0x1C, 0x70: 0x3B, 0x45: 0x12}
KEYS = {0x25: "left", 0x26: "up", 0x46: "f", 0x45: "e"}   # the keys the fake game reacts to
MENU_TOP, MENU_ROWS = 192, 8                     # the exploration menu: EGA rows 192..199
MENU_NORMAL, MENU_ENCOUNTER, MENU_LOCKED = "normal", "encounter", "locked"
WHITE, LIGHT_GREEN = 15, 10                      # the normal menu's ink: white, then green after a flee


def _ink_normal(r, c):
    """The normal menu's ink pattern (index 0 elsewhere is paper)."""
    return ((c // 4) + 3 * r) % 5 < 2


def _ink_shifted(r, c):
    """The same menu drawn as a different SHAPE (the normal pattern moved one column group)."""
    return ((c // 4) + 3 * r + 1) % 5 < 2


def _ink_encounter(r, c):
    """The combat menu's ink pattern: a different shape from the normal menu."""
    return ((c // 5) + 2 * r) % 3 == 0


def _ink_locked(r, c):
    """The locked-door prompt ("LOCKED.  BASH  PICK  EXIT"): a third shape, not the normal menu
    and not the combat menu."""
    return ((c // 6) + r) % 4 == 0


MENU = [
    ("&File", [("Quit from DOSBox-X\tCtrl+F9", 4100)]),
    ("&Capture", [
        ("Save state\tF11+S", 5203),
        ("Load state\tF11+L", 5204),
        ("Select save slot", [(f"Slot {n} [Program: START]", 4347 + n) for n in range(1, 11)]),
    ]),
]
CONF = ("[sdl]\noutput=overlay\n\n[autoexec]\n"
        f'mount c "{RETAIL}"\n')
DIRS = {0: (0, -1), 2: (1, 0), 4: (0, 1), 6: (-1, 0)}        # N, E, S, W
ROTATED = {0: (1, 0), 2: (0, 1), 4: (-1, 0), 6: (0, -1)}     # a rotated, still consistent model
ROOM = frozenset((x, y) for x in range(5, 8) for y in range(5, 8))
WALL_IN_ROOM = [((6, 5), (6, 6))]   # an interior wall: blocks two directed edges
BLOCK_A = bytes((i * 7 + 3) % 251 for i in range(1024))
BLOCK_B = bytes((i * 13 + 5) % 251 for i in range(1024))
BLOCK_UNKNOWN = bytes((i * 3 + 1) % 247 for i in range(1024))
RGB_OF = {idx: rgb for rgb, idx in vt.EGA_RGB_TO_INDEX.items()}
PIXEL = {idx: bytes((rgb[2], rgb[1], rgb[0], 255)) for idx, rgb in RGB_OF.items()}  # BGRA


@pytest.fixture(autouse=True)
def no_real_os_calls(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("real OS call in a synthetic test")
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(ctypes, "WinDLL", refuse, raising=False)
    monkeypatch.setattr(ctypes, "windll", refuse, raising=False)


# The real window path (Explorer._grab) PNG-encodes the capture and PNG-decodes it again in pure
# Python: about 100 ms per capture, and a run captures hundreds of times. The fake repeats
# identical windows, so the fast path memoises that round trip by the EXACT window pixels: a hit is
# the same bytes and the same frame the real path would produce. Only the real_png fixture (used by
# one test) puts the real path back.
_REAL_GRAB = ex.Explorer._grab


def _decode_pixels(out_dir, width, height, pixels):
    """The real PNG round trip of one capture, as Explorer._grab does it."""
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


@pytest.fixture
def real_png(monkeypatch):
    """Undo the memo: the window goes through the real PNG encode and decode of Explorer._grab."""
    monkeypatch.setattr(ex.Explorer, "_grab", _REAL_GRAB)


# ---------------------------------------------------------------- the fake game

class Maze:
    """A 16x16 area with open cells, walls between neighbours and a facing convention (dirs).

    The window shows the position in the first-person view (see dungeon()), so the explorer's
    views can be checked against the world it walked through."""

    def __init__(self, open_cells=ROOM, walls=(), start=(5, 5), facing=2, dirs=DIRS, geo=BLOCK_A):
        self.open = set(open_cells)
        self.walls = {frozenset(w) for w in walls}
        self.x, self.y = start
        self.facing = facing
        self.dirs = dict(dirs)
        self.geo = geo
        self.loaded = False
        self.load_works = True
        self.turn_bug = False       # a left turn adds 2 instead of subtracting 2
        self.peek_fails = False
        self.swallow_after_block = False  # the first key after a blocked `up` is dropped
        self.swallow_turns = False        # every `left` is dropped (the facing never changes)
        self.swallow_next = False
        self.keys = []              # keys pressed, in order (arrows and f)
        self.hook = None            # callable(maze) run after every key
        # Encounters (the live finding): while one is on, the arrow keys do nothing and the
        # bottom menu rows show the combat menu; `f` ends it (unless flee_works is False).
        self.encounter = False
        self.encounters = 0         # encounters started
        self.flee_works = True
        self.encounter_bumps = frozenset()   # start one after the Nth blocked `up` (1-based)
        self.encounter_lefts = frozenset()   # start one at the Nth `left` press (1-based)
        self.encounter_cells = frozenset()   # start one on the first entry into each of these
        self.fired = set()
        self.bumps = 0
        self.lefts = 0
        self.menu_blank = False     # the menu rows are all index 0 (no reference possible)
        self.flees = 0              # encounters ended by a flee: the normal menu turns green
        self.shape_after_flee = False   # after a flee the normal menu is a different SHAPE too
        # Locked doors (the live finding): an `up` from a (x, y, facing) in locked_doors does not
        # move and shows the LOCKED prompt; a `left` from a (x, y, facing) in lock_lefts is
        # swallowed by it (once). While the prompt is on, the arrows are swallowed and `f` does
        # nothing; `e` clears it, unless unlock_works is False.
        self.locked = False
        self.locked_doors = frozenset()
        self.lock_lefts = frozenset()
        self.lock_fired = set()
        self.unlock_works = True
        self.unlock_needs = 1       # `e` presses that clear the prompt (2: a second confirmation)
        self.unlock_presses = 0     # `e` presses so far on the current prompt
        self.encounter_on_unlock = False  # the `e` that clears the prompt starts an encounter
        self._frames = {}           # rendered windows by world state (they only change with it)

    def ahead(self):
        dx, dy = self.dirs[self.facing]
        target = (self.x + dx, self.y + dy)
        if target in self.open and frozenset({(self.x, self.y), target}) not in self.walls:
            return target
        return None

    def start_encounter(self):
        self.encounter = True
        self.encounters += 1

    def press(self, key):
        self.keys.append(key)
        if key == "f":
            if self.encounter and self.flee_works:
                self.encounter = False
                self.flees += 1
        elif key == "e":
            if self.locked and self.unlock_works:
                self.unlock_presses += 1        # a prompt that needs two `e`s stays up after one
                if self.unlock_presses >= self.unlock_needs:
                    self.locked = False         # EXIT leaves the prompt; the position is unchanged
                    self.unlock_presses = 0
                    if self.encounter_on_unlock:
                        self.start_encounter()  # the monster arrives as the prompt goes
        else:
            dropped = self.swallow_next or (self.swallow_turns and key == "left") or self.locked
            self.swallow_next = False
            if key == "left":
                self.lefts += 1
                if self.lefts in self.encounter_lefts:
                    self.start_encounter()          # this left is swallowed by the encounter
                here = (self.x, self.y, self.facing)
                if here in self.lock_lefts and here not in self.lock_fired and not dropped \
                        and not self.encounter:
                    self.lock_fired.add(here)
                    self.locked = True              # this left is swallowed by a locked-door prompt
            if dropped or self.encounter or self.locked:
                pass
            elif key == "left":
                self.facing = (self.facing + (2 if self.turn_bug else -2)) % 8
            elif key == "up":
                here = (self.x, self.y, self.facing)
                target = self.ahead()
                if here in self.locked_doors:
                    self.locked = True              # the locked door: no move, the prompt shows
                elif target is not None:
                    self.x, self.y = target
                    if target in self.encounter_cells and target not in self.fired:
                        self.fired.add(target)
                        self.start_encounter()      # an encounter on arrival: the move counts
                else:
                    self.bumps += 1
                    if self.swallow_after_block:
                        self.swallow_next = True
                    if self.bumps in self.encounter_bumps:
                        self.start_encounter()
        if self.hook is not None:
            self.hook(self)

    def position_bytes(self):
        return bytes((self.x, self.y, self.facing))

    def dungeon(self):
        frame = [[0] * 320 for _ in range(200)]
        for vy in range(24, 112):
            for vx in range(24, 112):
                frame[vy][vx] = 7
        frame[24][24] = self.x                 # header: x, y and facing // 2 (EGA indices)
        frame[24][25] = self.y
        frame[24][26] = self.facing // 2
        frame[60][60] = 9 if self.ahead() is None else 10   # the forward wall marker
        return frame

    def menu_state(self):
        if self.menu_blank:
            return "blank"
        if self.locked:
            return MENU_LOCKED
        return MENU_ENCOUNTER if self.encounter else MENU_NORMAL

    def draw_menu(self, frame):
        """The bottom 8 EGA rows: index 0 is paper, anything else is ink. The normal menu's ink is
        white until the first flee and green after it (a COLOUR change, same shape); with
        shape_after_flee the normal menu after a flee has a different SHAPE. The combat menu has
        a shape of its own."""
        state = self.menu_state()
        green = self.flees > 0
        shifted = self.shape_after_flee and green
        for r in range(MENU_ROWS):
            for c in range(320):
                if state == "blank":
                    value = 0
                elif state == MENU_ENCOUNTER:
                    value = (11 + (c // 5 + 2 * r) % 5) if _ink_encounter(r, c) else 0
                elif state == MENU_LOCKED:
                    value = 14 if _ink_locked(r, c) else 0
                else:
                    ink = _ink_shifted(r, c) if shifted else _ink_normal(r, c)
                    value = (LIGHT_GREEN if green else WHITE) if ink else 0
                frame[MENU_TOP + r][c] = value

    def render_bgra(self):
        key = (self.loaded, self.x, self.y, self.facing, self.ahead() is None,
               self.menu_state(), self.flees, self.shape_after_flee)
        if key not in self._frames:
            frame = [[1] * 320 for _ in range(200)] if not self.loaded else self.dungeon()
            self.draw_menu(frame)
            black = PIXEL[0]
            rows = [black * W] * 51
            for fy in range(200):
                line = black * 8 + b"".join(PIXEL[i] * 2 for i in frame[fy]) + black * 2
                rows += [line, line]
            rows += [black * W] * 4
            self._frames[key] = (W, H, b"".join(rows))
        return self._frames[key]


class FakeWin32:
    """The parts of ui.Win32 that the explorer touches. Handles are small ints."""

    def __init__(self, world, pid=OUR_PID, hwnd=0x5150):
        self.world = world
        self.pid, self.hwnd = pid, hwnd
        self.menus = {}
        self._next = 100
        self.root = self._add(MENU)
        self.captures = 0
        self.fail_after = None      # captures after this many raise UiError
        self.commands = []
        self.keys = []              # ("down"|"up", vk, lparam)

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
        return [self.hwnd] if pid == self.pid else []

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
        self.commands.append(item_id)
        if item_id == 5204 and self.world.maze.load_works:
            self.world.maze.loaded = True
        return True

    def post_key_down(self, hwnd, vk, lparam):
        self.keys.append(("down", vk, lparam))
        name = KEYS.get(vk)
        if name is not None and self.world.maze.loaded:
            self.world.maze.press(name)
        return True

    def post_key_up(self, hwnd, vk, lparam):
        self.keys.append(("up", vk, lparam))
        return True

    def map_virtual_key(self, vk):
        return SCAN.get(vk, 0)

    def capture(self, hwnd):
        self.captures += 1
        if self.fail_after is not None and self.captures > self.fail_after:
            raise ui.UiError("capture failed (test)")
        return self.world.maze.render_bgra()


class FakeLink:
    def __init__(self, world):
        self.world = world

    def status(self):
        return {"version": 4, "program": "START", "ram_size": 16777216}

    def peek(self, address, length):
        maze = self.world.maze
        if maze.peek_fails:
            raise gl.GameLinkError("peek refused (test)")
        if address == POS_ADDR and length == 3:
            return maze.position_bytes()
        if address == GEO_ADDR and length == 1024:
            return maze.geo
        raise AssertionError(f"unexpected peek {address:#x} length {length}")

    def close(self):
        self.world.link_closes += 1


class World:
    """One run's fake world: a data/work tree, a process table and the fakes above."""

    def __init__(self, base, maze=None, running=(), ours_running=False, killer_survives=False):
        self.work = base / "data" / "work"
        self.dbx = self.work / "dosbox-x"
        self.dbx.mkdir(parents=True)
        (self.dbx / "dosbox-x.exe").write_bytes(b"MZ")
        (self.dbx / "pool-dosboxx.conf").write_text(
            CONF + f'mount C "{self.dbx / "overlay"}" -t overlay\n' + "c:\nexit\n", encoding="ascii")
        self.paths = run.Paths(dbx_dir=self.dbx, work_root=self.work, retail_root=RETAIL)
        self.table = []
        for pid, name, path in running:
            self.table.append(run.Process(pid=pid, name=name, path=path, created_epoch=0.0))
        if ours_running:  # an attach target: our dosbox-x.exe already running as OUR_PID
            self.table.append(run.Process(pid=OUR_PID, name="dosbox-x.exe",
                                          path=str(self.paths.exe), created_epoch=0.0))
        self.maze = maze if maze is not None else Maze()
        self.win32 = FakeWin32(self)
        self.launches = []
        self.kills = []
        self.links = []
        self.link_closes = 0
        self.sleeps = []
        self.killer_survives = killer_survives
        self.clock_state = {"t": 0.0}
        self.deps = m1.Deps(paths=self.paths, lister=self.lister, launcher=self.launch,
                            killer=self.kill, win32=self.win32, link_factory=self.link,
                            sleep=self.sleep, clock=self.clock, now=lambda: NOW)

    def lister(self):
        return list(self.table)

    def launch(self, argv, env, cwd, log_path, visible=False):
        self.launches.append({"argv": list(argv), "env": dict(env), "visible": visible})
        self.table.append(run.Process(pid=OUR_PID, name="dosbox-x.exe",
                                      path=str(self.paths.exe), created_epoch=0.0))
        return OUR_PID

    def kill(self, pid, force):
        self.kills.append((pid, force))
        if not self.killer_survives:  # a stubborn process survives even the forced kill
            self.table = [p for p in self.table if p.pid != pid]
        return 0

    def link(self, pid, timeout):
        self.links.append(pid)
        return FakeLink(self)

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.clock_state["t"] += seconds

    def clock(self):
        return self.clock_state["t"]


def user_running():
    return (USER_PID, "dosbox-x.exe", r"C:\Users\someone\dosbox-x\dosbox-x.exe")


# ---------------------------------------------------------------- GEO fixtures

def literal_rle(raw):
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks):
    """A DAX file holding the given (block_id, 1024-byte body) GEO blocks, literal RLE."""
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
    (poolrad / "GEO2.DAX").write_bytes(make_dax([(20, BLOCK_A), (21, BLOCK_B)]))
    (install / "GEO3.DAX").write_bytes(b"junk")       # not a DAX: skipped, not fatal
    (install / "DATA.DAX").write_bytes(b"not indexed")
    return install


def tree_digest(folder):
    out = []
    for path in sorted(folder.rglob("*")):
        if path.is_file():
            out.append((path.relative_to(folder).as_posix(), hashlib.sha256(path.read_bytes()).hexdigest()))
    return out


# ---------------------------------------------------------------- helpers

def explore_run(world, install, out, *, attach=True, save="a", slot=1, max_views=600,
                max_minutes=25.0, dry_run=False, dos_log=None):
    return ex.run_explore(out, save, install, slot, max_views, max_minutes, attach,
                          OUR_PID if attach else None, dos_log, world.deps, dry_run=dry_run)


def read_views(out):
    text = (out / "views.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()]


def read_explore(out):
    return json.loads((out / "explore.json").read_text(encoding="utf-8"))


def decode_view(record):
    return zlib.decompress(base64.b64decode(record["view_b64"]))


def truth_edges(open_cells=ROOM, walls=WALL_IN_ROOM, dirs=DIRS):
    wall_set = {frozenset(w) for w in walls}
    edges = []
    for x, y in sorted(open_cells):
        for facing in (0, 2, 4, 6):
            dx, dy = dirs[facing]
            target = (x + dx, y + dy)
            is_open = target in open_cells and frozenset({(x, y), target}) not in wall_set
            edges.append([x, y, facing, "open" if is_open else "blocked"])
    return edges


def assert_view_round_trip(out):
    for record in read_views(out):
        data = decode_view(record)
        assert len(data) == 88 * 88 == 7744
        assert hashlib.sha256(data).hexdigest() == record["view_sha256"]


# ---------------------------------------------------------------- pure helpers

@pytest.mark.parametrize("current, target, lefts", [
    (0, 0, 0), (0, 6, 1), (0, 4, 2), (0, 2, 3), (6, 4, 1), (2, 0, 1), (4, 6, 3),
])
def test_turn_lefts_counts_left_presses_mod_8(current, target, lefts):
    assert ex.turn_lefts(current, target) == lefts
    facing = current
    for _ in range(lefts):
        facing = ex.left_of(facing)
    assert facing == target


def test_reverse_and_left_of():
    assert [ex.reverse(f) for f in (0, 2, 4, 6)] == [4, 6, 0, 2]
    assert [ex.left_of(f) for f in (0, 2, 4, 6)] == [6, 0, 2, 4]


def test_render_map_marks_unvisited_visited_and_start():
    text = ex.render_map({(5, 5), (6, 5)}, (5, 5))
    lines = text.splitlines()
    assert len(lines) == 16 and all(len(line) == 16 for line in lines)
    assert lines[5] == "#" * 5 + "S" + "." + "#" * 9
    assert sum(line.count(".") for line in lines) == 1
    assert sum(line.count("#") for line in lines) == 254
    assert ex.render_map(set(), None).count("#") == 256


def test_is_within_is_true_only_for_descendants(tmp_path):
    parent = tmp_path / "install"
    assert ex.is_within(parent / "a" / "b", parent)
    assert ex.is_within(parent, parent)
    assert not ex.is_within(tmp_path / "install2", parent)
    assert not ex.is_within(tmp_path / "out", parent)


def test_index_names_blocks_and_skips_undecodable_files(tmp_path):
    install = make_install(tmp_path)
    index = ex.index_geo_blocks(install)
    assert index.files == ["GEO2.DAX", "GEO3.DAX"]
    assert index.blocks == 2 and index.ambiguous == 0
    assert index.name_for(hashlib.sha256(BLOCK_A).hexdigest()) == "GEO2.DAX/20"
    assert index.name_for(hashlib.sha256(BLOCK_B).hexdigest()) == "GEO2.DAX/21"
    assert index.name_for(hashlib.sha256(BLOCK_UNKNOWN).hexdigest()) is None
    assert any(s.startswith("GEO3.DAX") for s in index.skipped)


def test_index_refuses_a_geo_file_in_both_folders_and_an_empty_install(tmp_path):
    install = make_install(tmp_path)
    (install / "GEO2.DAX").write_bytes(make_dax([(1, BLOCK_A)]))
    with pytest.raises(ex.ExploreRefused, match="more than once"):
        ex.index_geo_blocks(install)
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ex.ExploreRefused, match="no GEO"):
        ex.index_geo_blocks(empty)


def test_index_is_read_only(tmp_path):
    install = make_install(tmp_path)
    before = tree_digest(install)
    ex.index_geo_blocks(install)
    assert tree_digest(install) == before


# ---------------------------------------------------------------- refusals that start nothing

@pytest.mark.parametrize("save", ["x", "A", "", "aa", "1"])
def test_bad_save_letter_is_refused_and_nothing_starts(tmp_path, save, capsys):
    world = World(tmp_path, ours_running=True)
    install = make_install(tmp_path)
    out = tmp_path / "out"
    code = ex.main(["--out", str(out), "--save", save, "--install", str(install),
                    "--no-start", "--pid", str(OUR_PID)], deps=world.deps)
    assert code == 2
    assert "--save must be a or j" in capsys.readouterr().err
    assert not out.exists() and world.kills == [] and world.links == [] and world.maze.keys == []


def test_existing_out_is_refused_and_its_files_kept(tmp_path, capsys):
    world = World(tmp_path, ours_running=True)
    install = make_install(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("evidence", encoding="utf-8")
    code = ex.main(["--out", str(out), "--save", "a", "--install", str(install),
                    "--no-start", "--pid", str(OUR_PID)], deps=world.deps)
    assert code == 2
    assert "already exists" in capsys.readouterr().err
    assert (out / "keep.txt").read_text(encoding="utf-8") == "evidence"
    assert not (out / "explore.json").exists()
    assert world.kills == [] and world.maze.keys == [] and world.links == []


def test_out_inside_the_install_is_refused(tmp_path, capsys):
    world = World(tmp_path, ours_running=True)
    install = make_install(tmp_path)
    out = install / "out"
    code = ex.main(["--out", str(out), "--save", "a", "--install", str(install),
                    "--no-start", "--pid", str(OUR_PID)], deps=world.deps)
    assert code == 2
    assert "inside the install folder" in capsys.readouterr().err
    assert not out.exists()


@pytest.mark.parametrize("extra, why", [
    (["--slot", "0"], "slot must be"),
    (["--max-views", "0"], "--max-views must be at least 1"),
    (["--max-minutes", "0"], "--max-minutes must be positive"),
    (["--dos-files-log", "data/work/x.log"], "only be enabled at start"),
])
def test_bad_arguments_are_refused_with_exit_2(tmp_path, capsys, extra, why):
    world = World(tmp_path, ours_running=True)
    install = make_install(tmp_path)
    out = tmp_path / "out"
    code = ex.main(["--out", str(out), "--save", "a", "--install", str(install),
                    "--no-start", "--pid", str(OUR_PID)] + extra, deps=world.deps)
    assert code == 2
    assert why in capsys.readouterr().err
    assert not out.exists() and world.kills == []


def test_missing_install_is_refused(tmp_path, capsys):
    world = World(tmp_path, ours_running=True)
    out = tmp_path / "out"
    code = ex.main(["--out", str(out), "--save", "a", "--install", str(tmp_path / "nope"),
                    "--no-start", "--pid", str(OUR_PID)], deps=world.deps)
    assert code == 2
    assert "is not a folder" in capsys.readouterr().err
    assert not out.exists()


def test_attach_refused_for_a_pid_that_is_not_our_exe(tmp_path):
    world = World(tmp_path, running=[user_running()])
    install = make_install(tmp_path)
    out = tmp_path / "out"
    code, report = ex.run_explore(out, "a", install, 1, 600, 25.0, True, USER_PID, None,
                                  world.deps)
    assert code == 2
    assert report["status"] == "refused"
    assert f"refused PID {USER_PID}" in report["refused"]
    assert world.kills == [] and world.maze.keys == [] and world.win32.keys == []
    assert read_explore(out)["status"] == "refused"


# ---------------------------------------------------------------- dry run

def test_dry_run_prints_plan_and_creates_nothing(tmp_path, capsys):
    world = World(tmp_path, ours_running=True)
    install = make_install(tmp_path)
    out = tmp_path / "out"
    before = tree_digest(install)
    code = ex.main(["--out", str(out), "--save", "j", "--install", str(install),
                    "--no-start", "--pid", str(OUR_PID), "--dry-run"], deps=world.deps)
    assert code == 0
    printed = capsys.readouterr().out
    assert "por_explore plan (nothing started, nothing written)" in printed
    assert "load-save-j" in printed and "[PASS] attach target is our dosbox-x.exe" in printed
    assert not out.exists()
    assert world.kills == [] and world.links == [] and world.maze.keys == [] and world.sleeps == []
    assert tree_digest(install) == before


def test_dry_run_in_start_mode_refuses_when_another_dosbox_runs(tmp_path):
    world = World(tmp_path, running=[user_running()])
    install = make_install(tmp_path)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out, attach=False, dry_run=True)
    assert code == 2
    assert "FAIL" in report["plan"] and "no other dosbox-x process" in report["plan"]
    assert not out.exists() and world.launches == []
    assert not world.paths.pid_file.exists()


# ---------------------------------------------------------------- the walk

def test_three_by_three_room_with_a_wall_is_fully_explored(tmp_path):
    install = make_install(tmp_path)
    before = tree_digest(install)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete"
    assert report["counts"]["cells_visited"] == 9
    assert report["counts"]["views"] == 36
    assert report["counts"]["open_edges"] == 22 and report["counts"]["blocked_edges"] == 14
    assert report["counts"]["returns"] == 22          # one return per open probe
    assert report["counts"]["keys_sent"] == len(world.maze.keys)
    assert report["counts"]["turns"] == world.maze.keys.count("left")
    assert sorted(report["edges"]) == sorted(truth_edges())
    assert [(d["facing"], d["dx"], d["dy"]) for d in report["measured_deltas"]] == \
        [(0, 0, -1), (2, 1, 0), (4, 0, 1), (6, -1, 0)]
    assert report["start"] == {"x": 5, "y": 5, "facing": 2}
    assert report["area"]["block"] == "GEO2.DAX/20"
    assert set(world.maze.keys) == {"left", "up"}
    # the walk ends where it started, facing the way it started
    assert (world.maze.x, world.maze.y) == (5, 5)
    assert report["playable"] is False and report["observation_only"] is True
    assert report["schema"] == "openua.por-explore" and report["tool"] == "por_explore/1"
    assert report["exit_code"] == 0 and world.kills == []
    assert "stop_exit" not in report
    assert tree_digest(install) == before                # the install was only read


def test_views_match_the_world_and_round_trip(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
    out = tmp_path / "out"
    code, _ = explore_run(world, install, out)
    assert code == 0
    records = read_views(out)
    assert [r["seq"] for r in records] == list(range(1, 37))
    assert {(r["x"], r["y"], r["facing"]) for r in records} == \
        {(x, y, f) for x, y in ROOM for f in (0, 2, 4, 6)}
    for record in records:
        assert record["geo_block"] == "GEO2.DAX/20"
        data = decode_view(record)
        assert len(data) == 7744
        assert hashlib.sha256(data).hexdigest() == record["view_sha256"]
        assert (data[0], data[1], data[2]) == (record["x"], record["y"], record["facing"] // 2)
        probe = Maze(walls=WALL_IN_ROOM)
        probe.x, probe.y, probe.facing = record["x"], record["y"], record["facing"]
        assert data[36 * 88 + 36] == (9 if probe.ahead() is None else 10)


def test_first_view_of_each_cell_is_saved_as_a_window_png(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
    out = tmp_path / "out"
    code, _ = explore_run(world, install, out)
    assert code == 0
    records = read_views(out)
    first = {}
    for record in records:
        first.setdefault((record["x"], record["y"]), record)
    expected = {f"x{x:02d}y{y:02d}f{r['facing']}.png" for (x, y), r in first.items()}
    assert {p.name for p in (out / "shots").iterdir()} == expected
    for name in expected:
        assert (out / "shots" / name).read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert not (out / ".view-scratch.png").exists()


def test_map_ascii_and_explore_json_agree(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
    out = tmp_path / "out"
    explore_run(world, install, out)
    lines = (out / "map-ascii.txt").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 16 and all(len(line) == 16 for line in lines)
    assert lines[5][5] == "S"
    for x, y in ROOM - {(5, 5)}:
        assert lines[y][x] == "."
    assert sum(line.count(".") + line.count("S") for line in lines) == 9
    assert sum(line.count("#") for line in lines) == 256 - 9


def test_every_backtrack_lands_on_the_dfs_parent(tmp_path, monkeypatch):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
    landed = []
    original = ex.Explorer.go_back

    def checked(self, parent, facing):
        original(self, parent, facing)
        landed.append((parent, (world.maze.x, world.maze.y), facing, world.maze.facing))

    monkeypatch.setattr(ex.Explorer, "go_back", checked)
    code, report = explore_run(world, install, tmp_path / "out")
    assert code == 0 and report["status"] == "complete"
    assert len(landed) == report["counts"]["returns"] == 22
    for parent, actual, facing, facing_after in landed:
        assert actual == parent                   # the world is on the parent cell
        assert facing_after == facing             # and facing the way it was told to


def test_unknown_geo_block_is_recorded_as_null(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(open_cells={(5, 5), (6, 5)}, geo=BLOCK_UNKNOWN),
                  ours_running=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0 and report["status"] == "complete"
    assert report["counts"]["cells_visited"] == 2 and report["counts"]["views"] == 8
    assert all(r["geo_block"] is None for r in read_views(out))
    assert report["area"]["block"] is None
    assert_view_round_trip(out)


def test_rotated_facing_convention_is_measured_not_assumed(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM, dirs=ROTATED), ours_running=True)
    code, report = explore_run(world, install, tmp_path / "out")
    assert code == 0 and report["status"] == "complete"
    assert [(d["facing"], d["dx"], d["dy"]) for d in report["measured_deltas"]] == \
        [(0, 1, 0), (2, 0, 1), (4, -1, 0), (6, 0, -1)]
    assert sorted(report["edges"]) == sorted(truth_edges(walls=WALL_IN_ROOM, dirs=ROTATED))


def test_views_jsonl_round_trips_on_a_corridor(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(open_cells={(5, 5), (6, 5)}), ours_running=True)
    out = tmp_path / "out"
    code, _ = explore_run(world, install, out)
    assert code == 0
    assert len(read_views(out)) == 8
    assert_view_round_trip(out)


def test_output_is_deterministic_across_two_runs(tmp_path):
    install = make_install(tmp_path)

    def run_once(name):
        world = World(tmp_path / name, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
        out = tmp_path / name / "out"
        code, report = explore_run(world, install, out)
        assert code == 0
        report.pop("out_dir")
        shots = {p.name: p.read_bytes() for p in (out / "shots").iterdir()}
        return ((out / "views.jsonl").read_bytes(), (out / "map-ascii.txt").read_bytes(),
                shots, report)

    first = run_once("one")
    second = run_once("two")
    assert first[0] == second[0]
    assert first[1] == second[1]
    assert first[2] == second[2]
    assert first[3] == second[3]


def test_a_1_by_1_room_needs_no_moves_but_the_sweep(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(open_cells={(5, 5)}), ours_running=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0 and report["status"] == "complete"
    assert report["counts"]["views"] == 4 and report["counts"]["open_edges"] == 0
    assert report["counts"]["blocked_edges"] == 4
    # 4 lefts for the sweep, then one left between each of the four probes (N, W, S, E)
    assert world.maze.keys == ["left", "left", "left", "left", "left", "up",
                               "left", "up", "left", "up", "left", "up"]


# ---------------------------------------------------------------- dropped keys

def dropped_key_world(tmp_path, **flags):
    maze = Maze(walls=WALL_IN_ROOM)
    for name, value in flags.items():
        setattr(maze, name, value)
    return World(tmp_path, maze=maze, ours_running=True)


def test_a_key_dropped_after_a_blocked_move_is_resent_and_the_walk_completes(tmp_path):
    install = make_install(tmp_path)
    world = dropped_key_world(tmp_path, swallow_after_block=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete" and report["anomaly"] is None
    assert report["counts"]["cells_visited"] == 9
    assert report["counts"]["views"] == 36
    assert sorted(report["edges"]) == sorted(truth_edges())
    assert report["counts"]["turn_retries"] > 0
    assert report["counts"]["turn_retries"] == len(report["retry_events"])
    for x, y, facing, attempt in report["retry_events"]:
        assert (x, y) in ROOM and facing in (0, 2, 4, 6) and attempt in (1, 2)
    # every `left` sent is either a turn that landed or a retry
    assert world.maze.keys.count("left") == report["counts"]["turns"] + report["counts"]["turn_retries"]
    assert report["counts"]["keys_sent"] == len(world.maze.keys)
    assert (world.maze.x, world.maze.y) == (5, 5)
    assert world.maze.facing == 6      # where the DFS's last probe leaves it, as without drops


def test_every_turn_key_dropped_is_an_anomaly_after_exactly_three_attempts(tmp_path):
    install = make_install(tmp_path)
    world = dropped_key_world(tmp_path, swallow_turns=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 1
    assert report["status"] == "anomaly" and report["exit_code"] == 1
    assert "left from facing 2 gave facing 2, expected 0" in report["anomaly"]["description"]
    assert report["anomaly"]["attempts"] == 3
    assert report["events"][-1]["attempts"] == 3
    assert world.maze.keys == ["left", "left", "left"]          # no key after the third attempt
    assert report["counts"]["turn_retries"] == 2
    assert report["retry_events"] == [[5, 5, 2, 1], [5, 5, 2, 2]]
    assert report["counts"]["keys_sent"] == 3
    assert len(read_views(out)) == 1                             # only the first sweep view
    assert world.kills == []


def test_a_turn_to_the_wrong_facing_is_an_immediate_anomaly_with_no_retry(tmp_path):
    install = make_install(tmp_path)
    maze = Maze(walls=WALL_IN_ROOM)
    maze.turn_bug = True
    world = World(tmp_path, maze=maze, ours_running=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 1 and report["status"] == "anomaly"
    assert "left from facing 2 gave facing 4, expected 0" in report["anomaly"]["description"]
    assert "attempts" not in report["anomaly"]
    assert maze.keys == ["left"]                                 # a wrong turn is not re-sent
    assert report["counts"]["turn_retries"] == 0 and report["retry_events"] == []


def test_retries_never_add_views_or_recorded_cells(tmp_path):
    install = make_install(tmp_path)
    world = dropped_key_world(tmp_path, swallow_after_block=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0 and report["counts"]["turn_retries"] > 0
    records = read_views(out)
    assert len(records) == report["counts"]["views"] == 4 * report["counts"]["cells_visited"] == 36
    assert [r["seq"] for r in records] == list(range(1, 37))
    assert {(r["x"], r["y"], r["facing"]) for r in records} ==         {(x, y, f) for x, y in ROOM for f in (0, 2, 4, 6)}
    assert len(list((out / "shots").iterdir())) == 9
    assert_view_round_trip(out)


def test_dropped_key_output_is_deterministic_across_two_runs(tmp_path):
    install = make_install(tmp_path)

    def run_once(name):
        world = dropped_key_world(tmp_path / name, swallow_after_block=True)
        out = tmp_path / name / "out"
        code, report = explore_run(world, install, out)
        assert code == 0
        report.pop("out_dir")
        return ((out / "views.jsonl").read_bytes(), (out / "map-ascii.txt").read_bytes(), report)

    first = run_once("one")
    second = run_once("two")
    assert first[0] == second[0] and first[1] == second[1]
    assert first[2] == second[2]
    assert first[2]["retry_events"]                              # the retries are in the report


# ---------------------------------------------------------------- anomalies and budgets

def test_turn_model_violation_is_an_anomaly_with_partial_output(tmp_path, capsys):
    install = make_install(tmp_path)
    maze = Maze(walls=WALL_IN_ROOM)
    maze.turn_bug = True
    world = World(tmp_path, maze=maze, ours_running=True)
    out = tmp_path / "out"
    code = ex.main(["--out", str(out), "--save", "a", "--install", str(install),
                    "--no-start", "--pid", str(OUR_PID)], deps=world.deps)
    assert code == 1
    report = read_explore(out)
    assert report["status"] == "anomaly" and report["exit_code"] == 1
    assert "left from facing 2 gave facing 4, expected 0" in report["anomaly"]["description"]
    assert [e["event"] for e in report["events"]] == ["anomaly"]
    assert len(report["anomaly"]["last_positions"]) >= 1
    assert len(read_views(out)) == 1                  # the first view, captured before the turn
    assert (out / "map-ascii.txt").is_file()
    assert maze.keys == ["left"]                      # no key after the anomaly
    assert world.kills == []                          # attach never stops anything


def test_teleport_by_two_cells_is_an_anomaly_and_no_further_key_is_sent(tmp_path):
    install = make_install(tmp_path)
    maze = Maze(walls=WALL_IN_ROOM)
    fired = []

    def teleport(m):
        if m.keys[-1] == "up" and not fired:
            fired.append(True)
            m.x += 2

    maze.hook = teleport
    world = World(tmp_path, maze=maze, ours_running=True)
    code, report = explore_run(world, install, tmp_path / "out")
    assert code == 1 and report["status"] == "anomaly"
    assert "moved the player by (2,0): not one cell" in report["anomaly"]["description"]
    assert maze.keys[-1] == "up"
    assert report["counts"] is not None and report["counts"]["views"] == 4


def test_a_return_that_misses_the_parent_is_an_anomaly(tmp_path):
    install = make_install(tmp_path)
    maze = Maze(walls=WALL_IN_ROOM)

    def add_wall_behind_child(m):
        # The first child of the start cell (5,5) is (5,6), entered facing S (N and W are walls
        # of the room). Once the walk is on (5,6) the way back to (5,5) is walled: no return.
        if (m.x, m.y) == (5, 6):
            m.walls.add(frozenset({(5, 5), (5, 6)}))

    maze.hook = add_wall_behind_child
    world = World(tmp_path, maze=maze, ours_running=True)
    code, report = explore_run(world, install, tmp_path / "out")
    assert code == 1 and report["status"] == "anomaly"
    assert "return toward (5, 5)" in report["anomaly"]["description"]


def test_an_unreadable_position_is_an_anomaly_before_any_key(tmp_path):
    install = make_install(tmp_path)
    maze = Maze(walls=WALL_IN_ROOM)
    maze.peek_fails = True
    world = World(tmp_path, maze=maze, ours_running=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 1 and report["status"] == "anomaly"
    assert "unreadable" in report["anomaly"]["description"]
    assert maze.keys == [] and read_views(out) == []
    assert (out / "map-ascii.txt").is_file()


def test_geo_block_change_stops_with_area_change_and_exit_0(tmp_path):
    install = make_install(tmp_path)
    maze = Maze(walls=WALL_IN_ROOM)

    def swap_area(m):
        if len(m.keys) == 6:
            m.geo = BLOCK_B

    maze.hook = swap_area
    world = World(tmp_path, maze=maze, ours_running=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0
    assert report["status"] == "area-change" and report["anomaly"] is None
    event = report["events"][0]
    assert event["event"] == "area-change"
    assert event["old_block"] == "GEO2.DAX/20" and event["new_block"] == "GEO2.DAX/21"
    assert len(event["cell"]) == 2 and event["facing"] in (0, 2, 4, 6)
    assert len(maze.keys) == 6                         # no key after the change
    assert len(read_views(out)) < 36


def test_max_views_cap_stops_with_max_views_and_exit_0(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out, max_views=5)
    assert code == 0 and report["status"] == "max-views"
    assert report["counts"]["views"] == 5 and len(read_views(out)) == 5


def test_max_minutes_cap_counts_walk_time_and_stops_with_exit_0(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
    out = tmp_path / "out"
    # each key costs 0.12 s hold + 0.8 s redraw = 0.92 s on the fake clock; the cap is 1.2 s
    code, report = explore_run(world, install, out, max_minutes=0.02)
    assert code == 0 and report["status"] == "max-minutes"
    assert report["counts"]["keys_sent"] == 2
    assert len(read_views(out)) == 3 and report["caps"]["max_minutes"] == 0.02


def test_load_not_changed_runs_no_walk_and_exits_3(tmp_path):
    install = make_install(tmp_path)
    maze = Maze(walls=WALL_IN_ROOM)
    maze.load_works = False
    world = World(tmp_path, maze=maze, ours_running=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 3 and report["status"] == "load-not-changed"
    assert report["load"]["changed"] is False and maze.keys == []
    assert read_views(out) == [] and report["counts"] is None


def test_preamble_keys_go_out_before_the_walk(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
    code, report = explore_run(world, install, tmp_path / "out", save="j")
    assert code == 0
    downs = [vk for kind, vk, _ in world.win32.keys if kind == "down"]
    assert downs[:2] == [0x4C, 0x4A]                  # l, then j
    assert report["save"]["preamble"] == "load-save-j"
    assert report["save"]["keys"][0] == {"keys": ["l"], "wait_s": 1.0}
    assert report["save"]["keys"][1] == {"keys": ["j"], "wait_s": 4.0}
    assert 4.0 in world.sleeps and 1.0 in world.sleeps


# ---------------------------------------------------------------- lifecycle (start mode)

def test_start_mode_launches_visibly_walks_and_stops_only_its_pid(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM))
    out = tmp_path / "out"
    code, report = explore_run(world, install, out, attach=False)
    assert code == 0, report
    assert len(world.launches) == 1 and world.launches[0]["visible"] is True
    assert report["launch"]["pid"] == OUR_PID and report["pid"] == OUR_PID
    assert world.kills == [(OUR_PID, False)]
    assert report["stop_exit"] == 0 and not world.paths.pid_file.exists()
    assert report["status"] == "complete"


def test_start_mode_stops_its_pid_when_the_capture_fails(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM))
    world.win32.fail_after = 2     # the two load captures pass; the first walk capture fails
    out = tmp_path / "out"
    code, report = explore_run(world, install, out, attach=False)
    assert code == 1 and report["status"] == "error"
    assert "capture failed" in report["error"]
    assert report["stop_exit"] == 0
    assert world.kills == [(OUR_PID, False)]
    assert not world.paths.pid_file.exists()
    assert read_explore(out)["exit_code"] == 1
    assert world.link_closes == len(world.links) == 2   # the GameLink wait's link, and the walk's


def test_start_mode_stops_its_pid_after_an_anomaly(tmp_path):
    install = make_install(tmp_path)
    maze = Maze(walls=WALL_IN_ROOM)
    maze.turn_bug = True
    world = World(tmp_path, maze=maze)
    code, report = explore_run(world, install, tmp_path / "out", attach=False)
    assert code == 1 and report["status"] == "anomaly"
    assert world.kills == [(OUR_PID, False)]
    assert report["stop_exit"] == 0


def test_a_stop_that_fails_is_an_error_and_keeps_pid_json(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), killer_survives=True)
    code, report = explore_run(world, install, tmp_path / "out", attach=False)
    assert code == 1 and report["status"] == "error"
    assert report["stop_exit"] == 1
    assert "stop of our PID failed" in report["error"]
    assert world.paths.pid_file.exists()
    assert world.kills == [(OUR_PID, False), (OUR_PID, True)]


def test_dos_files_log_is_passed_to_the_launch_in_start_mode(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(open_cells={(5, 5)}))
    log = world.work / "por-explore-test" / "dos.log"
    code, report = explore_run(world, install, tmp_path / "out", attach=False, dos_log=log)
    assert code == 0, report
    assert f"log logfile={log}" in world.launches[0]["argv"]
    assert report["dos_files_log"] == {"path": str(log), "enabled": True}


def test_attach_never_stops_even_when_the_walk_is_complete(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(open_cells={(5, 5)}), ours_running=True)
    code, report = explore_run(world, install, tmp_path / "out")
    assert code == 0 and "stop_exit" not in report
    assert world.kills == [] and world.launches == []


# ---------------------------------------------------------------- encounters

def encounter_world(tmp_path, *, open_cells=ROOM, walls=WALL_IN_ROOM, **flags):
    maze = Maze(open_cells=open_cells, walls=walls)
    for name, value in flags.items():
        setattr(maze, name, value)
    return World(tmp_path, maze=maze, ours_running=True), maze


def flee_events(report):
    return [e for e in report["events"] if e["event"] == "encounter-flee"]


SIX_LABELS = ["f1", "e1", "f2", "e2", "f3", "e3"]    # a recovery that uses every press


def assert_failed_recovery_pngs(out, report, labels):
    """A recovery that no key cleared: one window PNG per key tried, saved whether or not the menu
    came back, and a mask diff per key that is still non-zero (the screen stayed abnormal)."""
    names = [f"shots/abnormal-01-after-{label}.png" for label in labels]
    assert report["anomaly"]["after_pngs"] == names
    assert report["anomaly"]["mask_diff_after"].keys() == set(labels)
    assert all(report["anomaly"]["mask_diff_after"][label] > 0 for label in labels)
    assert report["anomaly"]["changed"] == dict.fromkeys(labels, False)   # nothing moved the screen
    for name in names:
        assert (out / name).read_bytes()[:8] == PNG_SIGNATURE


def record_menu_before_each_key(maze):
    """Wrap maze.press so that every key is logged with the fake's menu state BEFORE the key:
    the list of (key, state) for f and e is the proof that no dismiss key was sent on a normal
    screen."""
    pressed = []
    press = maze.press

    def recording(key):
        pressed.append((key, maze.menu_state()))
        press(key)

    maze.press = recording
    return pressed


def test_without_encounters_the_counts_are_zero_and_no_event_is_written(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path, maze=Maze(walls=WALL_IN_ROOM), ours_running=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0 and report["status"] == "complete"
    assert report["counts"]["recoveries"] == 0 and report["counts"]["reprobes"] == 0
    assert report["events"] == [] and "f" not in world.maze.keys
    assert not (out / "shots" / "abnormal-01.png").exists()


def test_encounter_after_a_bump_is_cleared_and_the_bumped_edge_is_reprobed(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, encounter_bumps=frozenset({1}))
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete" and report["anomaly"] is None
    assert sorted(report["edges"]) == sorted(truth_edges())   # the bumped edge: blocked, re-probed
    assert report["counts"]["views"] == 36 == 4 * report["counts"]["cells_visited"]
    assert report["counts"]["recoveries"] == 1 and report["counts"]["reprobes"] == 1
    assert maze.encounters == 1 and maze.encounter is False
    flee_at = maze.keys.index("f")
    assert maze.keys[flee_at - 1] == "up" and maze.keys[flee_at + 1] == "up"   # bump, f, re-probe
    assert flee_events(report) == [{"event": "encounter-flee", "x": 5, "y": 5, "facing": 0, "n": 1,
                                    "png": "shots/abnormal-01.png", "dismiss_keys": ["f1"],
                                    "after_pngs": ["shots/abnormal-01-after-f1.png"],
                                    "mask_diff_after": {"f1": 0}, "changed": {"f1": True}}]
    assert (out / "shots" / "abnormal-01-after-f1.png").read_bytes()[:8] == PNG_SIGNATURE
    assert (out / "shots" / "abnormal-01.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert world.sleeps.count(ex.DISMISS_WAIT_S["f"]) == 1
    assert_view_round_trip(out)


def test_encounter_on_arrival_records_the_move_then_clears_it(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, encounter_cells=frozenset({(6, 5)}))
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete"
    assert sorted(report["edges"]) == sorted(truth_edges())   # the move onto (6,5) is open
    assert len(flee_events(report)) == 1
    assert (flee_events(report)[0]["x"], flee_events(report)[0]["y"]) == (6, 5)
    assert report["counts"]["recoveries"] == 1 and report["counts"]["reprobes"] == 0
    assert maze.keys.count("f") == 1 and report["counts"]["views"] == 36
    assert (out / "shots" / "abnormal-01.png").is_file()


def test_an_encounter_that_swallows_a_left_is_cleared_and_the_turn_is_sent_again(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, encounter_lefts=frozenset({1}))
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete" and sorted(report["edges"]) == sorted(truth_edges())
    assert maze.keys[:3] == ["left", "f", "left"]     # the swallowed turn, the flee, the turn again
    assert report["counts"]["recoveries"] == 1 and report["counts"]["reprobes"] == 0
    assert report["counts"]["turn_retries"] == 0      # a recovery, not a dropped-key retry
    assert flee_events(report)[0]["x"] == 5 and flee_events(report)[0]["facing"] == 2
    assert_view_round_trip(out)


def test_f_that_never_ends_the_encounter_is_an_anomaly_after_f_and_e(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, encounter_bumps=frozenset({1}), flee_works=False)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 1 and report["status"] == "anomaly" and report["exit_code"] == 1
    assert "stuck on abnormal screen" in report["anomaly"]["description"]
    assert "keys tried f1,e1,f2,e2,f3,e3" in report["anomaly"]["description"]
    assert report["anomaly"]["keys_tried"] == SIX_LABELS
    assert maze.keys[-7:] == ["up", "f", "e", "f", "e", "f", "e"] and maze.keys.count("f") == 3
    assert world.sleeps.count(ex.DISMISS_WAIT_S["f"]) == 3
    assert world.sleeps.count(ex.DISMISS_WAIT_S["e"]) == 3     # three rounds of f, e
    assert report["counts"]["recoveries"] == 0 and report["counts"]["reprobes"] == 0
    assert len(read_views(out)) == 4                  # the start cell's sweep, nothing after
    assert (out / "shots" / "abnormal-01.png").is_file()
    assert_failed_recovery_pngs(out, report, SIX_LABELS)
    assert (out / "map-ascii.txt").is_file() and read_explore(out)["status"] == "anomaly"
    assert read_explore(out)["events"][-1]["event"] == "anomaly"
    assert world.kills == []


def test_the_ninth_encounter_is_an_anomaly_and_sends_no_flee(tmp_path):
    install = make_install(tmp_path)
    corridor = frozenset((x, 5) for x in range(5, 15))
    cells = frozenset((x, 5) for x in range(6, 15))  # nine first entries: nine encounters
    world, maze = encounter_world(tmp_path, open_cells=corridor, walls=(), encounter_cells=cells)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 1 and report["status"] == "anomaly"
    assert "encounter 9" in report["anomaly"]["description"]
    assert "cap of 8 recoveries" in report["anomaly"]["description"]
    assert maze.encounters == 9 and maze.encounter is True
    assert maze.keys.count("f") == 8 and maze.keys[-1] == "up"
    assert report["counts"]["recoveries"] == 8
    assert len(flee_events(report)) == 8
    assert (out / "shots" / "abnormal-09.png").is_file()


def test_a_uniform_menu_reference_is_refused_before_any_key(tmp_path, capsys):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, menu_blank=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 2 and report["status"] == "refused"
    assert "MenuReferenceUniform" in report["refused"]
    assert "has no ink or is all ink" in report["refused"]
    assert maze.keys == [] and read_views(out) == [] and world.kills == []
    assert read_explore(out)["status"] == "refused"


def test_encounter_output_is_deterministic_across_two_runs(tmp_path):
    install = make_install(tmp_path)

    def run_once(name):
        world, _ = encounter_world(tmp_path / name, encounter_bumps=frozenset({1}),
                                   encounter_cells=frozenset({(6, 5)}))
        out = tmp_path / name / "out"
        code, report = explore_run(world, install, out)
        assert code == 0, report
        report.pop("out_dir")
        shots = {p.name: p.read_bytes() for p in (out / "shots").iterdir()}
        return ((out / "views.jsonl").read_bytes(), (out / "map-ascii.txt").read_bytes(),
                shots, report)

    first = run_once("one")
    second = run_once("two")
    assert first[0] == second[0] and first[1] == second[1]
    assert first[2] == second[2] and first[3] == second[3]
    assert "abnormal-01.png" in first[2] and "abnormal-02.png" in first[2]


def menu_frame(maze):
    """The 200x320 frame the fake draws for the current state (the menu rows are what matter)."""
    frame = maze.dungeon() if maze.loaded else [[1] * 320 for _ in range(200)]
    maze.draw_menu(frame)
    return frame


def test_the_menu_mask_ignores_colour_and_sees_shape():
    maze = Maze()
    maze.loaded = True
    start = menu_frame(maze)
    reference = ex.menu_mask(start)
    assert 0 < sum(reference) < len(reference)          # some ink and some paper: a usable mask

    maze.flees = 1                                       # the same menu, its ink now green
    green = menu_frame(maze)
    assert green[MENU_TOP] != start[MENU_TOP]            # the colours changed ...
    assert ex.menu_mask(green) == reference              # ... the ink mask did not
    assert ex.MENU_MASK_TOLERANCE == 0 and ex.menu_mask_diff(reference, ex.menu_mask(green)) == 0
    assert ex.menu_matches(reference, green)

    maze.shape_after_flee = True                         # the same menu drawn in another shape
    shifted = menu_frame(maze)
    assert ex.menu_mask_diff(reference, ex.menu_mask(shifted)) > 0
    assert not ex.menu_matches(reference, shifted)

    maze.shape_after_flee = False
    maze.encounter = True                                # the combat menu: a shape of its own
    combat = menu_frame(maze)
    assert ex.menu_mask_diff(reference, ex.menu_mask(combat)) > 0
    assert not ex.menu_matches(reference, combat)


def test_a_menu_whose_colour_turned_green_after_a_flee_is_still_the_menu(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, encounter_bumps=frozenset({1}))
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert maze.flees == 1 and maze.encounter is False
    assert LIGHT_GREEN in menu_frame(maze)[MENU_TOP]     # the menu really is green from here on
    assert maze.keys.count("f") == 1                     # no second `f`: the green menu is the menu
    assert report["status"] == "complete" and report["anomaly"] is None
    assert report["counts"]["recoveries"] == 1 and report["counts"]["reprobes"] == 1
    assert report["counts"]["views"] == 36 == 4 * report["counts"]["cells_visited"]
    assert sorted(report["edges"]) == sorted(truth_edges())
    assert world.sleeps.count(ex.DISMISS_WAIT_S["f"]) == 1
    assert len(flee_events(report)) == 1


def test_a_menu_that_changes_shape_after_a_flee_is_still_abnormal(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, encounter_bumps=frozenset({1}), shape_after_flee=True)
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 1 and report["status"] == "anomaly"
    assert "stuck on abnormal screen" in report["anomaly"]["description"]
    assert maze.flees == 1                               # f1 ended the encounter; the rest do nothing
    assert maze.keys[-7:] == ["up", "f", "e", "f", "e", "f", "e"]
    assert report["anomaly"]["keys_tried"] == SIX_LABELS
    assert report["anomaly"]["changed"] == dict(dict.fromkeys(SIX_LABELS, False), f1=True)
    assert report["counts"]["recoveries"] == 0 and report["counts"]["reprobes"] == 0
    assert len(read_views(out)) == 4                     # the start cell's sweep, nothing after
    assert (out / "shots" / "abnormal-01.png").is_file()
    assert world.kills == []


def test_the_real_png_round_trip_decodes_the_fake_frames_exactly(tmp_path, real_png):
    assert ex.Explorer._grab is _REAL_GRAB               # this run goes through the real PNG path
    install = make_install(tmp_path)
    cell = frozenset({(5, 5)})
    world, maze = encounter_world(tmp_path, open_cells=cell, walls=(), encounter_bumps=frozenset({1}))
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete" and report["counts"]["recoveries"] == 1
    assert sorted(report["edges"]) == sorted(truth_edges(open_cells=cell, walls=()))
    assert (out / "shots" / "abnormal-01.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert not (out / ex.SCRATCH_NAME).exists()
    views = read_views(out)
    assert len(views) == 4
    for record in views:                                 # each recorded view is the fake's own view
        maze.x, maze.y, maze.facing, maze.loaded = record["x"], record["y"], record["facing"], True
        assert decode_view(record) == ex.view_bytes(maze.dungeon())


# ---------------------------------------------------------------- locked doors (the `e` prompt)

LOCKED_EDGE = (6, 5, 0)     # the north edge of the room's middle-top cell: an `up` here is locked
PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"


def test_the_fake_locked_prompt_swallows_arrows_ignores_f_and_clears_on_e():
    maze = Maze()
    maze.loaded = True
    maze.locked_doors = frozenset({(5, 5, 2)})          # the start cell, facing E
    maze.press("up")
    assert maze.locked and (maze.x, maze.y) == (5, 5) and maze.menu_state() == MENU_LOCKED
    maze.press("left")
    maze.press("up")
    assert maze.facing == 2 and (maze.x, maze.y) == (5, 5)   # the arrows do nothing
    maze.press("f")
    assert maze.locked                                       # f does nothing here
    maze.press("e")
    assert not maze.locked and (maze.x, maze.y, maze.facing) == (5, 5, 2)


def test_the_locked_prompt_is_a_third_menu_shape():
    maze = Maze()
    maze.loaded = True
    reference = ex.menu_mask(menu_frame(maze))
    maze.encounter = True
    combat = ex.menu_mask(menu_frame(maze))
    maze.encounter = False
    maze.locked = True
    locked_frame = menu_frame(maze)
    mask = ex.menu_mask(locked_frame)
    assert 0 < sum(mask) < len(mask)
    assert ex.menu_mask_diff(reference, mask) > 0 and ex.menu_mask_diff(combat, mask) > 0
    assert not ex.menu_matches(reference, locked_frame)


def test_a_locked_door_is_exited_with_e_recorded_and_never_reprobed(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, locked_doors=frozenset({LOCKED_EDGE}))
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete" and report["anomaly"] is None
    assert sorted(report["edges"]) == sorted(truth_edges())    # the locked edge is blocked
    assert [6, 5, 0, "blocked"] in report["edges"]
    assert report["locked_doors"] == [[6, 5, 0]] and report["counts"]["locked_doors"] == 1
    event = report["events"][0]
    assert len(report["events"]) == 1 and event["event"] == "locked-door-exit"
    assert {k: event[k] for k in ("x", "y", "facing", "n", "png", "dismiss_keys", "after_pngs")} == {
        "x": 6, "y": 5, "facing": 0, "n": 1, "png": "shots/abnormal-01.png", "dismiss_keys": ["e1"],
        "after_pngs": ["shots/abnormal-01-after-f1.png", "shots/abnormal-01-after-e1.png"]}
    assert event["mask_diff_after"]["f1"] > 0 and event["mask_diff_after"]["e1"] == 0  # f1: no effect
    assert event["changed"] == {"f1": False, "e1": True}
    assert report["counts"]["reprobes"] == 0 and report["counts"]["recoveries"] == 1
    assert report["counts"]["views"] == 36 == 4 * report["counts"]["cells_visited"]
    prompt = maze.keys.index("e")
    assert maze.keys[prompt - 2:prompt + 1] == ["up", "f", "e"]   # the bump, f (no effect), e
    assert maze.keys.count("e") == 1 and not maze.locked
    assert (maze.x, maze.y) == (5, 5)
    assert world.sleeps.count(ex.DISMISS_WAIT_S["f"]) == 1
    assert world.sleeps.count(ex.DISMISS_WAIT_S["e"]) == 1          # f, then e: a wait after each
    for name in ("abnormal-01.png", "abnormal-01-after-f1.png", "abnormal-01-after-e1.png"):
        assert (out / "shots" / name).read_bytes()[:8] == PNG_SIGNATURE
    assert_view_round_trip(out)


def test_a_locked_door_that_e_never_clears_is_an_anomaly_after_f_and_e(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, locked_doors=frozenset({LOCKED_EDGE}),
                                  unlock_works=False)
    out = tmp_path / "out"
    png_before_first_key = []

    def check_png_saved_first(m):
        if m.keys[-1] == "f" and not png_before_first_key:
            png_before_first_key.append((out / "shots" / "abnormal-01.png").is_file())

    maze.hook = check_png_saved_first
    code, report = explore_run(world, install, out)
    assert code == 1 and report["status"] == "anomaly" and report["exit_code"] == 1
    assert "stuck on abnormal screen" in report["anomaly"]["description"]
    assert "keys tried f1,e1,f2,e2,f3,e3" in report["anomaly"]["description"]
    assert report["anomaly"]["keys_tried"] == SIX_LABELS
    assert maze.keys[-7:] == ["up", "f", "e", "f", "e", "f", "e"] and maze.keys.count("e") == 3
    assert world.sleeps.count(ex.DISMISS_WAIT_S["f"]) == 3
    assert world.sleeps.count(ex.DISMISS_WAIT_S["e"]) == 3
    assert png_before_first_key == [True]                # the window was saved before any key
    assert (out / "shots" / "abnormal-01.png").read_bytes()[:8] == PNG_SIGNATURE
    assert_failed_recovery_pngs(out, report, SIX_LABELS)
    assert report["locked_doors"] == [] and report["counts"]["recoveries"] == 0
    assert [e["event"] for e in report["events"]] == ["anomaly"]
    assert (out / "map-ascii.txt").is_file() and read_explore(out)["status"] == "anomaly"
    assert world.kills == []


def test_an_encounter_is_cleared_by_f_and_e_is_never_pressed(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, encounter_bumps=frozenset({1}),
                                  encounter_lefts=frozenset({3}))
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete" and sorted(report["edges"]) == sorted(truth_edges())
    assert maze.keys.count("e") == 0 and maze.keys.count("f") == 2
    assert report["counts"]["recoveries"] == 2 and report["counts"]["reprobes"] == 1
    assert [e["dismiss_keys"] for e in flee_events(report)] == [["f1"], ["f1"]]
    assert [e["event"] for e in report["events"]] == ["encounter-flee", "encounter-flee"]
    assert report["locked_doors"] == [] and report["counts"]["locked_doors"] == 0


def test_a_locked_prompt_after_a_left_is_cleared_with_e_and_the_turn_is_sent_again(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, lock_lefts=frozenset({(5, 5, 2)}))
    out = tmp_path / "out"
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete" and sorted(report["edges"]) == sorted(truth_edges())
    assert maze.keys[:4] == ["left", "f", "e", "left"]   # the swallowed turn, f1, e1, the turn again
    event = report["events"][0]
    assert len(report["events"]) == 1 and event["event"] == "locked-door-exit"
    assert {k: event[k] for k in ("x", "y", "facing", "n", "png", "dismiss_keys", "after_pngs")} == {
        "x": 5, "y": 5, "facing": 2, "n": 1, "png": "shots/abnormal-01.png", "dismiss_keys": ["e1"],
        "after_pngs": ["shots/abnormal-01-after-f1.png", "shots/abnormal-01-after-e1.png"]}
    assert event["mask_diff_after"]["e1"] == 0 and event["mask_diff_after"]["f1"] > 0
    assert event["changed"] == {"f1": False, "e1": True}
    assert report["locked_doors"] == []                  # a left is not a blocked up: no door
    assert report["counts"]["recoveries"] == 1 and report["counts"]["reprobes"] == 0
    assert report["counts"]["turn_retries"] == 0         # a recovery, not a dropped-key retry
    assert report["counts"]["views"] == 36


def test_a_locked_prompt_that_needs_two_e_presses_is_cleared_by_f1_e1_f2_e2(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, locked_doors=frozenset({LOCKED_EDGE}), unlock_needs=2)
    out = tmp_path / "out"
    pressed = record_menu_before_each_key(maze)
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete" and report["anomaly"] is None
    assert sorted(report["edges"]) == sorted(truth_edges())
    assert [6, 5, 0, "blocked"] in report["edges"] and report["locked_doors"] == [[6, 5, 0]]
    assert report["counts"]["reprobes"] == 0 and report["counts"]["recoveries"] == 1
    assert report["counts"]["views"] == 36 == 4 * report["counts"]["cells_visited"]
    first_e = maze.keys.index("e")
    assert maze.keys[first_e - 2:first_e + 3] == ["up", "f", "e", "f", "e"]   # bump, f1, e1, f2, e2
    assert maze.keys.count("e") == 2 and not maze.locked and maze.unlock_presses == 0
    assert [(k, s) for k, s in pressed if k in ("f", "e")] == [
        ("f", MENU_LOCKED), ("e", MENU_LOCKED), ("f", MENU_LOCKED), ("e", MENU_LOCKED)]
    assert (maze.x, maze.y) == (5, 5)                    # the walk is back at the start cell
    event = report["events"][0]
    assert len(report["events"]) == 1 and event["event"] == "locked-door-exit"
    assert event["dismiss_keys"] == ["e2"] and event["n"] == 1
    assert event["after_pngs"] == ["shots/abnormal-01-after-f1.png",
                                   "shots/abnormal-01-after-e1.png",
                                   "shots/abnormal-01-after-f2.png",
                                   "shots/abnormal-01-after-e2.png"]
    assert event["changed"] == {"f1": False, "e1": False, "f2": False, "e2": True}
    assert all(event["mask_diff_after"][k] > 0 for k in ("f1", "e1", "f2"))
    assert event["mask_diff_after"]["e2"] == 0          # the menu is back after the second e
    assert world.sleeps.count(ex.DISMISS_WAIT_S["f"]) == 2
    assert world.sleeps.count(ex.DISMISS_WAIT_S["e"]) == 2   # e1 and e2: 3.0 s each
    for name in ("abnormal-01.png", "abnormal-01-after-f1.png", "abnormal-01-after-e1.png",
                 "abnormal-01-after-f2.png", "abnormal-01-after-e2.png"):
        assert (out / "shots" / name).read_bytes()[:8] == PNG_SIGNATURE
    assert_view_round_trip(out)


def test_a_locked_exit_that_starts_an_encounter_is_cleared_by_f1_e1_f2(tmp_path):
    """The live finding: the locked prompt is exited by `e` and a monster arrives with it. The
    chain is f1 (no effect on the prompt), e1 (exit, the encounter starts), f2 (flee). Both events
    come from the one chain, in order; the door is recorded once and not re-probed."""
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, locked_doors=frozenset({LOCKED_EDGE}),
                                  encounter_on_unlock=True)
    out = tmp_path / "out"
    pressed = record_menu_before_each_key(maze)
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert report["status"] == "complete" and report["anomaly"] is None
    assert sorted(report["edges"]) == sorted(truth_edges())
    assert [6, 5, 0, "blocked"] in report["edges"]
    # the dismiss keys in the order pressed, each with the menu state it was pressed on
    assert [(k, s) for k, s in pressed if k in ("f", "e")] == [
        ("f", MENU_LOCKED), ("e", MENU_LOCKED), ("f", MENU_ENCOUNTER)]
    first_e = maze.keys.index("e")
    assert maze.keys[first_e - 2:first_e + 2] == ["up", "f", "e", "f"]
    assert maze.keys.count("e") == 1 and maze.keys.count("f") == 2   # no e on a normal screen
    assert maze.encounters == 1 and maze.encounter is False and not maze.locked
    assert [e["event"] for e in report["events"]] == ["locked-door-exit", "encounter-flee"]
    for event in report["events"]:
        assert event["n"] == 1 and event["png"] == "shots/abnormal-01.png"
        assert event["dismiss_keys"] == ["e1", "f2"]
        assert event["after_pngs"] == ["shots/abnormal-01-after-f1.png",
                                       "shots/abnormal-01-after-e1.png",
                                       "shots/abnormal-01-after-f2.png"]
        assert event["changed"] == {"f1": False, "e1": True, "f2": True}
        assert event["mask_diff_after"]["f1"] > 0 and event["mask_diff_after"]["e1"] > 0
        assert event["mask_diff_after"]["f2"] == 0
    assert report["locked_doors"] == [[6, 5, 0]] and report["counts"]["locked_doors"] == 1
    assert report["counts"]["recoveries"] == 1 and report["counts"]["reprobes"] == 0
    assert report["counts"]["views"] == 36 == 4 * report["counts"]["cells_visited"]
    assert world.sleeps.count(ex.DISMISS_WAIT_S["f"]) == 2
    assert world.sleeps.count(ex.DISMISS_WAIT_S["e"]) == 1
    for name in ("abnormal-01.png", "abnormal-01-after-f1.png", "abnormal-01-after-e1.png",
                 "abnormal-01-after-f2.png"):
        assert (out / "shots" / name).read_bytes()[:8] == PNG_SIGNATURE
    assert_view_round_trip(out)


def test_a_plain_encounter_is_one_f1_press_and_one_event(tmp_path):
    install = make_install(tmp_path)
    world, maze = encounter_world(tmp_path, encounter_bumps=frozenset({1}))
    out = tmp_path / "out"
    pressed = record_menu_before_each_key(maze)
    code, report = explore_run(world, install, out)
    assert code == 0, report
    assert [(k, s) for k, s in pressed if k in ("f", "e")] == [("f", MENU_ENCOUNTER)]
    assert maze.keys.count("e") == 0
    assert [e["event"] for e in report["events"]] == ["encounter-flee"]
    event = report["events"][0]
    assert event["dismiss_keys"] == ["f1"] and event["changed"] == {"f1": True}
    assert event["after_pngs"] == ["shots/abnormal-01-after-f1.png"]
    assert report["locked_doors"] == [] and report["counts"]["reprobes"] == 1


def test_a_locked_exit_chain_is_deterministic_across_two_runs(tmp_path):
    install = make_install(tmp_path)

    def run_once(name):
        world, _ = encounter_world(tmp_path / name, locked_doors=frozenset({LOCKED_EDGE}),
                                   encounter_on_unlock=True)
        out = tmp_path / name / "out"
        code, report = explore_run(world, install, out)
        assert code == 0, report
        report.pop("out_dir")
        shots = {p.name: p.read_bytes() for p in (out / "shots").iterdir()}
        return ((out / "views.jsonl").read_bytes(), (out / "map-ascii.txt").read_bytes(),
                shots, report)

    first = run_once("one")
    second = run_once("two")
    assert first[0] == second[0] and first[1] == second[1]
    assert first[2] == second[2] and first[3] == second[3]
    assert [e["event"] for e in first[3]["events"]] == ["locked-door-exit", "encounter-flee"]


def test_locked_door_output_is_deterministic_across_two_runs(tmp_path):
    install = make_install(tmp_path)

    def run_once(name):
        world, _ = encounter_world(tmp_path / name, locked_doors=frozenset({LOCKED_EDGE}),
                                   lock_lefts=frozenset({(5, 5, 2)}))
        out = tmp_path / name / "out"
        code, report = explore_run(world, install, out)
        assert code == 0, report
        report.pop("out_dir")
        shots = {p.name: p.read_bytes() for p in (out / "shots").iterdir()}
        return ((out / "views.jsonl").read_bytes(), (out / "map-ascii.txt").read_bytes(),
                shots, report)

    first = run_once("one")
    second = run_once("two")
    assert first[0] == second[0] and first[1] == second[1]
    assert first[2] == second[2] and first[3] == second[3]
    assert first[3]["locked_doors"] == [[6, 5, 0]]
    assert "abnormal-01.png" in first[2] and "abnormal-02.png" in first[2]
