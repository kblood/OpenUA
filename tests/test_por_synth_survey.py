"""Tests for tools/por_synth_survey.py (synthetic-area survey: pokes the GEO block and position into
the emulator's RAM, presses left, reads the view back).

Everything here is synthetic. A fake Game stands in for the emulator: a guest-RAM buffer served
through the REAL por_gamelink.GameLink (its guard, mutex, bounds and read-back run for real), a
window whose view is a function of (GEO bytes, x, y, facing) read from that buffer when a `left`
key arrives, and a fake Win32 layer for menus, keys and captures. A fake process table, launcher,
killer, sleep and clock (the clock advances only with sleep) complete the Deps. An autouse fixture
makes any subprocess call or real ctypes WinDLL call fail the test. No DOSBox-X is started,
messaged, captured or stopped; the user's own DOSBox-X is never touched.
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
import por_synth_survey as ss  # noqa: E402
import por_view_tiles as vt  # noqa: E402

OUR_PID = 4711
USER_PID = 22556
RETAIL = run.RETAIL_ROOT
NOW = datetime(2026, 11, 20, 9, 0, 0, tzinfo=timezone.utc)
POS_START, GEO_START = gl.POKE_WINDOWS[0][0], gl.POKE_WINDOWS[1][0]
GEO_LEN = 1024
BIG_RAM = 0x40000             # covers both poke windows
START = (5, 5, 2)             # the position the save starts at (x, y, facing)
W, H = 650, 455               # the window that holds the 640x400 client at origin 8,51
SCAN = {0x10: 0x2A, 0x11: 0x1D, 0x12: 0x38, 0x41: 0x1E, 0x46: 0x21, 0x4A: 0x24, 0x4C: 0x26,
        0x58: 0x2D, 0x78: 0x43, 0x7A: 0x57, 0x73: 0x3E, 0x25: 0x4B, 0x26: 0x48, 0x27: 0x4D,
        0x28: 0x50, 0x0D: 0x1C, 0x70: 0x3B, 0x45: 0x12}
VK_LEFT, VK_F, VK_E = 0x25, 0x46, 0x45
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
CONF = ("[sdl]\noutput=overlay\n\n[autoexec]\n"
        f'mount c "{RETAIL}"\n')
BLOCK_A = bytes((i * 7 + 3) % 251 for i in range(GEO_LEN))
BLOCK_B = bytes((i * 13 + 5) % 251 for i in range(GEO_LEN))
BLOCK_SHORT = bytes(range(256)) * 2          # 512 bytes: not a GEO map block, never a sample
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


# The real window path (Explorer._grab) PNG-encodes and decodes in pure Python: about 100 ms per
# capture. The fake repeats identical windows, so the fast path memoises that round trip by the
# EXACT window pixels; a hit gives the same bytes and frame the real path would.
_REAL_GRAB = ex.Explorer._grab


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
    """The 88x88 view the fake game draws for a GEO block (by its sha256) and a position: EGA
    indices 0..15, a different stream for every distinct (block, x, y, facing)."""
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
    """The emulator's guest RAM (a buffer the real GameLink reads and writes) and a fake window.

    `left` arrives: the game reads the position bytes from RAM, turns (facing - 2 mod 8), reads the
    GEO block from RAM and REDRAWS the view from them. The window shows the last redraw. Flags:
    drop_lefts (the 1-based left presses that are dropped), drop_all, encounter_lefts (a left that
    turns and then starts an encounter), flee_works (`f` ends an encounter), load_works."""

    def __init__(self):
        self.buf = bytearray(gl.RAM_DATA_OFFSET + BIG_RAM)
        self.buf[0] = gl.PROTOCOL_VERSION
        self.buf[gl.PROGRAM_OFFSET:gl.PROGRAM_OFFSET + 5] = b"START"
        struct.pack_into("<I", self.buf, gl.RAM_SIZE_OFFSET, BIG_RAM)
        self.set_ram(POS_START, bytes(START))
        self.set_ram(GEO_START, BLOCK_A)
        self.loaded = False
        self.load_works = True
        self.encounter = False
        self.encounter_lefts = set()
        self.drop_lefts = set()
        self.drop_all = False
        self.flee_works = True
        self.peek_fails = False
        self.lefts = 0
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
            if self.drop_all or self.lefts in self.drop_lefts:
                return
            x, y, facing = self.ram(POS_START, 3)
            self.set_ram(POS_START, bytes((x, y, (facing - 2) % 8)))
            if self.lefts in self.encounter_lefts:
                self.encounter = True
            self._redraw()
        elif vk == VK_F and self.encounter and self.flee_works:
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
    """The mapped view, in memory. Only RAM writes are expected; each is logged with its offset
    inside guest RAM, so the tests can see exactly what was poked."""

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
    """The parts of ui.Win32 the survey touches. Menu, load, keys and captures."""

    def __init__(self, game, hwnd=0x5150):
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
        # The real GameLink, over the fake region; the process guard sees only OUR_PID.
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
    """A DAX file holding the given (block_id, body) blocks, literal RLE."""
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


def write_samples(base, doc, name="samples.json"):
    path = base / name
    path.write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")
    return path


def sample(block, x, y, facing):
    return {"block": block, "x": x, "y": y, "facing": facing}


def argv_for(out, install, samples, *extra):
    return ["--out", str(out), "--save", "a", "--install", str(install), "--samples", str(samples), *extra]


def survey_run(world, install, out, samples_path, *, probe=False, dry_run=False, dos_log=None):
    return ss.run_survey(out, "a", install, 1, samples_path, dos_log, probe, world.deps, dry_run=dry_run)


def read_views(out):
    text = (out / "views.jsonl").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines()] if text else []


def read_synth(out):
    return json.loads((out / "synth.json").read_text(encoding="utf-8"))


def decode_view(record):
    return zlib.decompress(base64.b64decode(record["view_b64"]))


def sha(body):
    return hashlib.sha256(body).digest()


THREE = [sample("GEO2.DAX/20", 3, 5, 2), sample("GEO2.DAX/20", 9, 1, 6), sample("GEO2.DAX/21", 0, 15, 4)]


# ---------------------------------------------------------------- pure helpers

def test_pre_turn_facing_is_plus_two_mod_eight():
    assert [ss.pre_turn_facing(f) for f in (0, 2, 4, 6)] == [2, 4, 6, 0]
    assert ss.Sample(1, "GEO2.DAX/20", 3, 5, 2).pre_turn() == bytes((3, 5, 4))
    assert ss.Sample(1, "GEO2.DAX/20", 3, 5, 6).pre_turn() == bytes((3, 5, 0))


def test_left_from_the_pre_turn_facing_reaches_the_sample_facing():
    # The game's left is facing - 2 mod 8: the pre-turn facing must lead back to the sample's.
    for facing in ex.FACINGS:
        assert (ss.pre_turn_facing(facing) - 2) % 8 == facing


def test_parse_samples_accepts_the_documented_shape_and_normalises_the_block():
    raw = json.dumps({"samples": [sample("geo2.dax/020", 0, 15, 6)]}).encode()
    out = ss.parse_samples(raw, {"GEO2.DAX/20"})
    assert out == [ss.Sample(1, "GEO2.DAX/20", 0, 15, 6)]


@pytest.mark.parametrize("bad, why", [
    (sample("GEO2.DAX/20", 1, 1, 3), "facing"),                  # not a facing
    (sample("GEO2.DAX/20", 1, 1, 8), "facing"),
    (sample("GEO2.DAX/20", 1, 1, True), "facing"),               # bool is not an int
    (sample("GEO2.DAX/20", 16, 1, 2), "x must"),
    (sample("GEO2.DAX/20", -1, 1, 2), "x must"),
    (sample("GEO2.DAX/20", 1, "3", 2), "y must"),
    (sample("GEO2.DAX/99", 1, 1, 2), "unknown block"),           # no such block id
    (sample("GEO9.DAX/20", 1, 1, 2), "unknown block"),           # no such file
    (sample("GEO2.DAX/22", 1, 1, 2), "unknown block"),           # decodes, but not 1024 bytes
    (sample("GEO2.DAX", 1, 1, 2), "is not DAXNAME/ID"),
    (sample("GEO2.DAX/x", 1, 1, 2), "is not DAXNAME/ID"),
    ({"block": "GEO2.DAX/20", "x": 1, "y": 1}, "exactly the keys"),
    ({"block": "GEO2.DAX/20", "x": 1, "y": 1, "facing": 2, "extra": 0}, "exactly the keys"),
])
def test_sample_values_are_refused_by_name(bad, why):
    with pytest.raises(ss.SampleRefused, match=why):
        ss.parse_samples(json.dumps({"samples": [bad]}).encode(), {"GEO2.DAX/20", "GEO2.DAX/21"})


@pytest.mark.parametrize("raw, why", [
    (b"{not json", "not valid JSON"),
    (b"\xff\xfe", "not valid JSON"),
    (b"[]", "exactly the key 'samples'"),
    (b'{"samples": [], "x": 1}', "exactly the key 'samples'"),
    (b'{"samples": []}', "non-empty list"),
    (b'{"samples": "no"}', "non-empty list"),
    (b'{"samples": [5]}', "must be an object"),
])
def test_malformed_samples_documents_are_refused(raw, why):
    with pytest.raises(ss.SampleRefused, match=why):
        ss.parse_samples(raw, {"GEO2.DAX/20"})


def test_the_sample_cap_is_400_and_401_is_refused():
    known = {"GEO2.DAX/20"}
    ok = {"samples": [sample("GEO2.DAX/20", 1, 1, 2)] * ss.MAX_SAMPLES}
    assert len(ss.parse_samples(json.dumps(ok).encode(), known)) == 400
    too_many = {"samples": [sample("GEO2.DAX/20", 1, 1, 2)] * (ss.MAX_SAMPLES + 1)}
    with pytest.raises(ss.SampleRefused, match="401 samples exceeds the cap of 400"):
        ss.parse_samples(json.dumps(too_many).encode(), known)


def test_geo_bodies_are_the_1024_byte_bodies_by_name(tmp_path):
    install = make_install(tmp_path)
    bodies = ss.geo_bodies(install)
    assert bodies == {"GEO2.DAX/20": BLOCK_A, "GEO2.DAX/21": BLOCK_B}


# ---------------------------------------------------------------- refusals start nothing

@pytest.mark.parametrize("doc", [
    {"samples": [sample("GEO2.DAX/20", 1, 1, 3)]},
    {"samples": [sample("GEO2.DAX/77", 1, 1, 2)]},
    {"samples": [sample("GEO2.DAX/20", 1, 1, 2)] * 401},
    "{not json",
])
def test_bad_samples_are_refused_before_anything_starts(tmp_path, capsys, doc):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    samples = write_samples(tmp_path, doc)
    assert ss.main(argv_for(out, install, samples), deps=world.deps) == 2
    assert "SampleRefused" in capsys.readouterr().err
    assert not out.exists()
    assert world.launches == [] and world.kills == []
    assert world.region.writes == [] and world.region.locks == 0


def test_out_dir_that_exists_is_refused_and_its_files_kept(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("earlier", encoding="utf-8")
    samples = write_samples(tmp_path, {"samples": THREE})
    assert ss.main(argv_for(out, install, samples), deps=world.deps) == 2
    assert "already exists" in capsys.readouterr().err
    assert (out / "keep.txt").read_text(encoding="utf-8") == "earlier"
    assert world.launches == [] and world.region.writes == []


def test_bad_slot_and_missing_samples_file_are_refused(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    samples = write_samples(tmp_path, {"samples": THREE})
    assert ss.main(argv_for(tmp_path / "a", install, samples, "--slot", "0"), deps=world.deps) == 2
    assert ss.main(argv_for(tmp_path / "b", install, tmp_path / "missing.json"), deps=world.deps) == 2
    assert world.launches == []


def test_dry_run_prints_the_plan_and_creates_nothing(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    samples = write_samples(tmp_path, {"samples": THREE})
    assert ss.main(argv_for(out, install, samples, "--dry-run", "--probe"), deps=world.deps) == 0
    text = capsys.readouterr().out
    assert "por_synth_survey plan" in text and "probe (first sample only" in text
    assert "3 from" in text and "poke windows" in text
    assert not out.exists()
    assert world.launches == [] and world.kills == [] and world.region.writes == []


def test_dry_run_accepts_exactly_400_samples(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    samples = write_samples(tmp_path, {"samples": [sample("GEO2.DAX/20", 1, 1, 2)] * 400})
    assert ss.main(argv_for(tmp_path / "out", install, samples, "--dry-run"), deps=world.deps) == 0
    assert "400 from" in capsys.readouterr().out


def test_dry_run_in_start_mode_refuses_when_another_dosbox_runs(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path, running=[user_running()])
    samples = write_samples(tmp_path, {"samples": THREE})
    assert ss.main(argv_for(tmp_path / "out", install, samples, "--dry-run"), deps=world.deps) == 2
    assert "FAIL" in capsys.readouterr().out
    assert world.launches == []


# ---------------------------------------------------------------- the survey itself

def test_each_sample_pokes_the_right_bytes_and_reads_the_right_view(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    samples = write_samples(tmp_path, {"samples": THREE})
    code, report = survey_run(world, install, out, samples)
    assert code == 0, report
    assert report["status"] == "complete"
    # Every write is one of the two windows, and nothing else was written.
    for off, data in world.region.writes:
        assert (off, len(data)) in {(POS_START, 3), (GEO_START, GEO_LEN)}
    # The position is poked as (x, y, facing + 2) for each sample, in order.
    assert world.pos_writes() == [bytes((3, 5, 4)), bytes((9, 1, 0)), bytes((0, 15, 6))]
    # The first sample's block is the buffer's start content, so only BLOCK_B is poked.
    assert world.geo_writes() == [BLOCK_B]
    views = read_views(out)
    assert len(views) == 3
    for record, s, body in zip(views, THREE, (BLOCK_A, BLOCK_A, BLOCK_B)):
        assert (record["x"], record["y"], record["facing"]) == (s["x"], s["y"], s["facing"])
        assert record["geo_block"] == s["block"]
        assert record["synthetic"] is True
        assert decode_view(record) == view_for_state(sha(body), s["x"], s["y"], s["facing"])
        assert record["view_sha256"] == hashlib.sha256(decode_view(record)).hexdigest()
        assert set(record) == {"seq", "x", "y", "facing", "geo_block", "view_b64", "view_sha256", "synthetic"}
    assert [r["seq"] for r in views] == [1, 2, 3]


def test_the_geo_block_is_poked_only_when_it_changes(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    samples = write_samples(tmp_path, {"samples": [sample("GEO2.DAX/21", 1, 1, 2)] * 3 +
                                        [sample("GEO2.DAX/20", 2, 2, 2)]})
    code, report = survey_run(world, install, tmp_path / "out", samples)
    assert code == 0
    assert world.geo_writes() == [BLOCK_B, BLOCK_A]
    assert report["counts"]["geo_pokes"] == 2 and report["counts"]["pos_pokes"] == 4


def test_a_dropped_left_is_retried_once_and_then_succeeds(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.drop_lefts = {2}                  # sample 2's first `left` is dropped
    out = tmp_path / "out"
    code, report = survey_run(world, install, out, write_samples(tmp_path, {"samples": THREE}))
    assert code == 0 and report["status"] == "complete"
    assert report["failed"] == []
    assert report["counts"]["attempts"] == 4 and report["counts"]["views"] == 3
    assert world.pos_writes().count(bytes((9, 1, 0))) == 2     # the retry poked the same bytes again


def test_a_sample_that_fails_twice_is_recorded_with_the_observed_bytes(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.drop_lefts = {2, 3}               # both presses for sample 2 are dropped
    out = tmp_path / "out"
    code, report = survey_run(world, install, out, write_samples(tmp_path, {"samples": THREE}))
    assert code == 0 and report["status"] == "complete"
    assert len(report["failed"]) == 1
    failed = report["failed"][0]
    assert failed["index"] == 2 and failed["attempts"] == 2 and failed["reason"] == "readback"
    assert failed["observed_hex"] == bytes((9, 1, 0)).hex()    # the pre-turn bytes, i.e. no turn
    assert [r["seq"] for r in read_views(out)] == [1, 2]
    assert [r["geo_block"] for r in read_views(out)] == ["GEO2.DAX/20", "GEO2.DAX/21"]
    assert (out / "shots" / "failed-002.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert (out / "shots" / "sample-001.png").exists()


def test_five_failed_samples_in_a_row_abort_the_run(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.drop_all = True                   # no left ever turns
    out = tmp_path / "out"
    samples = write_samples(tmp_path, {"samples": [sample("GEO2.DAX/20", i, 1, 2) for i in range(7)]})
    code, report = survey_run(world, install, out, samples)
    assert code == 1
    assert report["status"] == "aborted-consecutive-failures"
    assert len(report["failed"]) == ss.CONSECUTIVE_FAILURE_LIMIT == 5
    assert report["counts"]["samples_done"] == 5 and report["counts"]["views"] == 0
    assert report["counts"]["attempts"] == 10
    assert world.kills == [(OUR_PID, False)]


def test_a_success_resets_the_consecutive_failure_count(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.drop_lefts = set(range(1, 9))     # samples 1..4 fail (2 presses each), 5 and 6 succeed
    samples = write_samples(tmp_path, {"samples": [sample("GEO2.DAX/20", i, 1, 2) for i in range(6)]})
    code, report = survey_run(world, install, tmp_path / "out", samples)
    assert code == 0 and report["status"] == "complete"
    assert len(report["failed"]) == 4 and report["counts"]["views"] == 2


def test_probe_does_one_sample_and_saves_its_window(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    code, report = survey_run(world, install, out, write_samples(tmp_path, {"samples": THREE}), probe=True)
    assert code == 0 and report["status"] == "probe"
    assert report["counts"]["samples_done"] == 1 and report["counts"]["views"] == 1
    assert (out / "probe.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert len(read_views(out)) == 1
    assert world.pos_writes() == [bytes((3, 5, 4))]


def test_an_abnormal_screen_runs_the_recovery_chain_and_the_sample_is_redone(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.encounter_lefts = {1}             # the first sample's turn starts an encounter
    out = tmp_path / "out"
    samples = write_samples(tmp_path, {"samples": THREE[:2]})
    code, report = survey_run(world, install, out, samples)
    assert code == 0 and report["status"] == "complete", report
    assert report["failed"] == []
    assert report["counts"]["recoveries"] == 1 and report["counts"]["attempts"] == 3
    assert [e["event"] for e in report["events"]] == ["encounter-flee"]
    assert report["events"][0]["dismiss_keys"] == ["f1"]
    assert (out / "shots" / "abnormal-01.png").exists()
    assert (out / "shots" / "abnormal-01-after-f1.png").exists()
    views = read_views(out)
    assert len(views) == 2                       # the abnormal screen was never captured as a view
    assert decode_view(views[0]) == view_for_state(sha(BLOCK_A), 3, 5, 2)
    assert world.win32.keys.count(VK_F) == 1


def test_a_screen_that_no_key_clears_is_a_failed_sample_not_an_abort(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.encounter_lefts = {1}             # an encounter that `f` never ends
    world.game.flee_works = False
    out = tmp_path / "out"
    samples = write_samples(tmp_path, {"samples": THREE[:2]})
    code, report = survey_run(world, install, out, samples)
    # The chain (f, e x3) cannot clear it, so each attempt is a stuck abnormal screen. Both samples
    # fail, but a run is stopped only by five failures in a row, so it completes.
    assert code == 0 and report["status"] == "complete"
    assert [(f["index"], f["reason"]) for f in report["failed"]] == [(1, "abnormal-stuck"), (2, "abnormal-stuck")]
    assert "stuck on abnormal screen" in report["failed"][0]["detail"]
    assert report["counts"]["recoveries"] == 0
    assert (out / "shots" / "failed-001.png").exists()
    assert read_views(out) == []


def test_views_and_synth_json_are_deterministic_across_two_runs(tmp_path):
    install = make_install(tmp_path)
    samples = write_samples(tmp_path, {"samples": THREE}, name="s.json")
    outs = []
    for name in ("first", "second"):
        base = tmp_path / name
        base.mkdir()
        world = World(base)
        world.game.drop_lefts = {2}
        out = base / "out"
        survey_run(world, install, out, samples)
        outs.append(out)
    assert (outs[0] / "views.jsonl").read_bytes() == (outs[1] / "views.jsonl").read_bytes()
    first, second = read_synth(outs[0]), read_synth(outs[1])
    for key in ("started_utc", "finished_utc", "out_dir", "launch"):
        first.pop(key, None)
        second.pop(key, None)
    assert first == second


# ---------------------------------------------------------------- the report

def test_synth_json_carries_the_required_fields(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    out = tmp_path / "out"
    samples = write_samples(tmp_path, {"samples": THREE})
    code, _ = survey_run(world, install, out, samples)
    report = read_synth(out)
    assert report["schema"] == "openua.por-synth-survey" and report["schema_version"] == 1
    assert report["playable"] is False and report["observation_only"] is True
    assert report["emulator_ram_edited"] is True
    assert report["original_geo"] == {"sha256": hashlib.sha256(BLOCK_A).hexdigest(), "block": "GEO2.DAX/20",
                                      "length": GEO_LEN}
    assert report["samples"]["count"] == 3
    assert report["samples"]["sha256"] == hashlib.sha256(samples.read_bytes()).hexdigest()
    assert report["caps"]["max_samples"] == 400 and report["caps"]["survey_wait_s"] == 1.0
    assert report["caps"]["poke_windows"] == [[0x1B4AD, 3], [0x3DA10, 1024], [0x1B4B1, 1]]
    assert report["counts"]["samples"] == 3 and report["counts"]["views"] == 3
    assert report["started_utc"] and report["finished_utc"]
    assert report["versions"]["por_synth_survey"] == ss.TOOL_VERSION
    assert report["exit_code"] == 0 and report["stop_exit"] == 0


def test_output_is_written_for_an_error_too(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.peek_fails = True                 # the original GEO read fails
    out = tmp_path / "out"
    code, report = survey_run(world, install, out, write_samples(tmp_path, {"samples": THREE}))
    assert code == 1
    synth = read_synth(out)
    assert synth["status"] == "error" and "GameLinkError" in synth["error"]
    assert synth["stop_exit"] == 0


# ---------------------------------------------------------------- start mode and the PID

def test_start_mode_launches_visibly_and_stops_only_its_own_pid(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    code, report = survey_run(world, install, tmp_path / "out", write_samples(tmp_path, {"samples": THREE}))
    assert code == 0, report
    assert len(world.launches) == 1 and world.launches[0]["visible"] is True
    assert world.kills == [(OUR_PID, False)]
    assert report["stop_exit"] == 0 and not world.paths.pid_file.exists()


def test_another_dosbox_running_refuses_and_stops_nothing(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path, running=[user_running()])
    out = tmp_path / "out"
    samples = write_samples(tmp_path, {"samples": THREE})
    assert ss.main(argv_for(out, install, samples), deps=world.deps) == 2
    assert world.launches == [] and world.kills == []
    assert USER_PID not in [pid for pid, _ in world.kills]


def test_a_failure_mid_survey_still_stops_our_pid(tmp_path):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.drop_all = True
    samples = write_samples(tmp_path, {"samples": [sample("GEO2.DAX/20", i, 1, 2) for i in range(5)]})
    code, report = survey_run(world, install, tmp_path / "out", samples)
    assert code == 1 and report["status"] == "aborted-consecutive-failures"
    assert world.kills == [(OUR_PID, False)] and report["stop_exit"] == 0


def test_load_not_changed_runs_no_survey_and_exits_3(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    world.game.load_works = False
    out = tmp_path / "out"
    code, report = survey_run(world, install, out, write_samples(tmp_path, {"samples": THREE}))
    assert code == 3 and report["status"] == "load-not-changed"
    assert world.region.writes == []
    assert world.kills == [(OUR_PID, False)]
    assert read_views(out) == []


def test_an_unparseable_samples_file_launches_nothing_and_stops_nothing(tmp_path, capsys):
    # A bad samples file is refused before the launch, so there is no PID of ours to stop.
    install = make_install(tmp_path)
    world = World(tmp_path)
    assert ss.main(argv_for(tmp_path / "o", install, write_samples(tmp_path, "{x")), deps=world.deps) == 2
    assert world.kills == []


def test_cli_exit_codes_and_the_module_entry_are_wired(tmp_path, capsys):
    install = make_install(tmp_path)
    world = World(tmp_path)
    samples = write_samples(tmp_path, {"samples": THREE})
    assert ss.main(argv_for(tmp_path / "out", install, samples), deps=world.deps) == 0
    printed = capsys.readouterr().out
    # run.cmd_stop prints its own "stopped PID" line before the JSON, as por_explore's runs do.
    assert printed.startswith("stopped PID")
    assert json.loads(printed[printed.index("\n{") + 1:])["schema"] == "openua.por-synth-survey"
