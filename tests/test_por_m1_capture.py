"""Tests for tools/por_m1_capture.py (the M1 gate script).

Everything here is synthetic. Deps is built from fakes: a temporary dbx tree with a fake exe and
conf, a process table that the fake launcher and killer mutate, a FakeWin32 menu with a frame
queue, a FakeLink for GameLink, and fake sleep/clock/now. An autouse fixture makes any real
subprocess, real ctypes DLL load or real process listing fail the test. No DOSBox-X is started,
no window is found or messaged, and no process is stopped.
"""
import ctypes
import json
import os
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_dosbox_run as run  # noqa: E402
import por_gamelink as gl  # noqa: E402
import por_m1_capture as m1  # noqa: E402

RETAIL = run.RETAIL_ROOT
USER_PID = 22556
NOW = datetime(2026, 11, 19, 20, 30, 0, tzinfo=timezone.utc)
STAMP = "20261119-203000"


@pytest.fixture(autouse=True)
def no_real_os_calls(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("real OS call in a synthetic test")
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(ctypes, "WinDLL", refuse, raising=False)
    monkeypatch.setattr(ctypes, "windll", refuse, raising=False)


# ---------------------------------------------------------------- fakes

MENU_SPEC = [
    ("&Capture", [
        ("Save state\tF11+S", 5203),
        ("Load state\tF11+L", 5204),
        ("Select save slot", [
            ("Slot 1 [Program: START] (2026-11-19 20:21) - PoR", 4348),
            ("Slot 2 [Empty slot]", 4349),
        ]),
    ]),
]


class FakeWin32:
    """Menu tree (Capture > Load state, Select save slot > Slot 1) plus a frame queue."""

    def __init__(self, frames=(b"\x01" * 16, b"\x02" * 16), menu=True, post_ok=True):
        self.frames = list(frames)
        self.menu = menu
        self.post_ok = post_ok
        self.posted = []
        self.captures = 0
        self.hwnd = 0x5150
        self.menus = {}
        self._next = 100
        self.root = self._add(MENU_SPEC)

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
        return [self.hwnd]

    def get_menu(self, hwnd):
        return self.root if self.menu else 0

    def menu_item_count(self, hmenu):
        return len(self.menus[hmenu])

    def menu_string(self, hmenu, pos):
        return self.menus[hmenu][pos][0]

    def sub_menu(self, hmenu, pos):
        return self.menus[hmenu][pos][2]

    def menu_item_id(self, hmenu, pos):
        return self.menus[hmenu][pos][1]

    def post_command(self, hwnd, item_id):
        self.posted.append(item_id)
        return self.post_ok

    def capture(self, hwnd):
        index = min(self.captures, len(self.frames) - 1)
        self.captures += 1
        return 2, 2, self.frames[index]


class FakeLink:
    def __init__(self, owner):
        self.owner = owner

    def status(self):
        if self.owner.status_failures > 0:
            self.owner.status_failures -= 1
            raise gl.GameLinkError("no GameLink mapping yet")
        return {"version": 4, "program": "START", "ram_size": 16 * 1024 * 1024, "flags": 4}

    def dump_memory(self, start, length):
        self.owner.dumps.append((start, length))
        return (bytes(range(256)) * (length // 256 + 1))[:length]

    def close(self):
        self.owner.closed += 1


class FakeMachine:
    """Process table + fake GameLink. The launcher adds our process; the killer removes it."""

    def __init__(self, paths, initial=()):
        self.paths = paths
        self.table = list(initial)
        self.launches = []
        self.kills = []
        self.status_failures = 0
        self.dumps = []
        self.closed = 0
        self.kill_ignored = False
        self.next_pid = 4711

    def lister(self):
        return list(self.table)

    def launcher(self, argv, env, cwd, log_path, visible=False):
        self.launches.append({"argv": list(argv), "env": dict(env), "visible": visible})
        pid = self.next_pid
        self.table.append(run.Process(pid=pid, name="dosbox-x.exe", path=str(self.paths.exe),
                                      created_epoch=time.time()))
        return pid

    def killer(self, pid, force):
        self.kills.append((pid, force))
        if not self.kill_ignored:
            self.table = [p for p in self.table if p.pid != pid]
        return 0

    def link_factory(self, pid, timeout):
        return FakeLink(self)


def make_paths(tmp_path):
    work = tmp_path / "data" / "work"
    dbx = work / "dosbox-x"
    dbx.mkdir(parents=True)
    (dbx / "dosbox-x.exe").write_bytes(b"MZ")
    conf = (
        "[sdl]\noutput=overlay\n[autoexec]\n"
        f'mount c "{RETAIL}"\n'
        f'mount C "{dbx / "overlay"}" -t overlay\n'
        "c:\nexit\n"
    )
    (dbx / "pool-dosboxx.conf").write_text(conf, encoding="ascii")
    return run.Paths(dbx_dir=dbx, work_root=work, retail_root=RETAIL)


def make_deps(tmp_path, win32=None, initial=(), **machine_flags):
    paths = make_paths(tmp_path)
    machine = FakeMachine(paths, initial=initial)
    for key, value in machine_flags.items():
        setattr(machine, key, value)
    clock_state = {"t": 0.0}

    def clock():
        clock_state["t"] += 1.0
        return clock_state["t"]

    deps = m1.Deps(
        paths=paths,
        lister=machine.lister,
        launcher=machine.launcher,
        killer=machine.killer,
        win32=win32 or FakeWin32(),
        link_factory=machine.link_factory,
        sleep=lambda seconds: None,
        clock=clock,
        now=lambda: NOW,
    )
    return deps, machine


def user_window():
    return run.Process(pid=USER_PID, name="dosbox-x.exe",
                       path=r"C:\Users\someone\dosbox-x\dosbox-x.exe", created_epoch=1.0)


def png_header(path):
    data = Path(path).read_bytes()
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return data


# ---------------------------------------------------------------- pure helpers

def test_slot_file_and_backup_names(tmp_path):
    paths = make_paths(tmp_path)
    assert m1.slot_file(paths, 1) == paths.dbx_dir / "work" / "save" / "1.sav"
    dest = m1.slot_file(paths, 1)
    assert m1.backup_path(dest, STAMP).name == f"1.sav.bak-{STAMP}"


def test_output_problems_refuses_existing_capture_files(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    assert m1.output_problems(out) == []
    (out / "capture.json").write_text("{}", encoding="utf-8")
    problems = m1.output_problems(out)
    assert len(problems) == 1 and "capture.json" in problems[0]


def test_state_source_problems_cover_missing_empty_and_self(tmp_path):
    paths = make_paths(tmp_path)
    dest = m1.slot_file(paths, 1)
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"slot")
    missing = tmp_path / "nope.sav"
    empty = tmp_path / "empty.sav"
    empty.write_bytes(b"")
    good = tmp_path / "good.sav"
    good.write_bytes(b"state")
    assert m1.state_source_problems(None, dest) == []
    assert "not a file" in m1.state_source_problems(missing, dest)[0]
    assert "empty" in m1.state_source_problems(empty, dest)[0]
    assert m1.state_source_problems(good, dest) == []
    assert "itself" in m1.state_source_problems(dest, dest)[0]


def test_apply_state_copy_backs_up_then_copies_and_verifies(tmp_path):
    paths = make_paths(tmp_path)
    dest = m1.slot_file(paths, 1)
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"OLD SLOT")
    source = tmp_path / "state.sav"
    source.write_bytes(b"NEW STATE")
    info = m1.apply_state_copy(source, dest, STAMP)
    assert dest.read_bytes() == b"NEW STATE"
    assert Path(info["backup"]).read_bytes() == b"OLD SLOT"
    assert info["backup_sha256"] == m1.sha256_bytes(b"OLD SLOT")
    assert info["source_sha256"] == m1.sha256_bytes(b"NEW STATE")


def test_apply_state_copy_without_existing_slot_makes_no_backup(tmp_path):
    paths = make_paths(tmp_path)
    dest = m1.slot_file(paths, 2)
    source = tmp_path / "state.sav"
    source.write_bytes(b"STATE")
    info = m1.apply_state_copy(source, dest, STAMP)
    assert info["backup"] is None and dest.read_bytes() == b"STATE"


def test_apply_state_copy_refuses_when_backup_name_already_exists(tmp_path):
    paths = make_paths(tmp_path)
    dest = m1.slot_file(paths, 1)
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"OLD")
    m1.backup_path(dest, STAMP).write_bytes(b"EARLIER BACKUP")
    source = tmp_path / "state.sav"
    source.write_bytes(b"NEW")
    with pytest.raises(m1.M1Refused, match="already exists"):
        m1.apply_state_copy(source, dest, STAMP)
    assert dest.read_bytes() == b"OLD"


def test_apply_state_copy_refuses_when_the_copy_does_not_verify(tmp_path, monkeypatch):
    paths = make_paths(tmp_path)
    dest = m1.slot_file(paths, 1)
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"OLD")
    source = tmp_path / "state.sav"
    source.write_bytes(b"NEW")

    def bad_copy(src, dst):
        Path(dst).write_bytes(b"CORRUPT")
    monkeypatch.setattr(m1.shutil, "copyfile", bad_copy)
    with pytest.raises(m1.M1Refused, match="did not verify"):
        m1.apply_state_copy(source, dest, STAMP)
    # the backup of the old slot is kept, so nothing is lost
    assert Path(m1.backup_path(dest, STAMP)).read_bytes() == b"OLD"


# ---------------------------------------------------------------- dry-run and refusals

def test_dry_run_prints_plan_and_touches_nothing(tmp_path, capsys):
    deps, machine = make_deps(tmp_path)
    out = tmp_path / "out"
    code = m1.main(["--out", str(out), "--dry-run"], deps=deps)
    text = capsys.readouterr().out
    assert code == 0
    assert "nothing started, nothing written" in text
    assert "visible" in text and "state copy:   none" in text
    assert "[PASS] no other dosbox-x process" in text
    assert not out.exists()
    assert machine.launches == [] and machine.kills == []


def test_dry_run_with_state_file_shows_backup_and_copy(tmp_path, capsys):
    deps, machine = make_deps(tmp_path)
    dest = m1.slot_file(deps.paths, 1)
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"OLD")
    state = tmp_path / "state.sav"
    state.write_bytes(b"NEW")
    code = m1.main(["--out", str(tmp_path / "out"), "--state-file", str(state), "--dry-run"],
                   deps=deps)
    text = capsys.readouterr().out
    assert code == 0
    assert f"{state} -> {dest}" in text
    assert "backup first:" in text and f"1.sav.bak-{STAMP}" in text
    assert dest.read_bytes() == b"OLD"  # untouched


def test_refuses_when_another_dosbox_runs_and_starts_nothing(tmp_path, capsys):
    deps, machine = make_deps(tmp_path, initial=[user_window()])
    out = tmp_path / "out"
    code = m1.main(["--out", str(out)], deps=deps)
    assert code == 2
    assert "no other dosbox-x process" in capsys.readouterr().err
    assert machine.launches == [] and machine.kills == []
    assert not out.exists()


def test_refuses_existing_output_without_touching_it(tmp_path, capsys):
    deps, machine = make_deps(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "capture.json").write_text("{\"old\": true}", encoding="utf-8")
    code = m1.main(["--out", str(out)], deps=deps)
    assert code == 2
    assert (out / "capture.json").read_text(encoding="utf-8") == "{\"old\": true}"
    assert machine.launches == []


def test_refuses_bad_slot_number(tmp_path):
    deps, machine = make_deps(tmp_path)
    assert m1.main(["--out", str(tmp_path / "out"), "--slot", "11"], deps=deps) == 2
    assert machine.launches == []


def test_refuses_missing_state_file_and_does_not_start(tmp_path, capsys):
    deps, machine = make_deps(tmp_path)
    code = m1.main(["--out", str(tmp_path / "out"), "--state-file", str(tmp_path / "absent.sav")],
                   deps=deps)
    assert code == 2
    assert "not a file" in capsys.readouterr().err
    assert machine.launches == []


def test_refuses_when_backup_would_overwrite(tmp_path, capsys):
    deps, machine = make_deps(tmp_path)
    dest = m1.slot_file(deps.paths, 1)
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"OLD")
    m1.backup_path(dest, STAMP).write_bytes(b"X")
    state = tmp_path / "state.sav"
    state.write_bytes(b"NEW")
    code = m1.main(["--out", str(tmp_path / "out"), "--state-file", str(state)], deps=deps)
    assert code == 2
    assert dest.read_bytes() == b"OLD"
    assert machine.launches == []


# ---------------------------------------------------------------- the run

def test_happy_path_writes_all_outputs_and_stops_only_our_pid(tmp_path, capsys):
    deps, machine = make_deps(tmp_path)
    out = tmp_path / "out"
    code = m1.main(["--out", str(out)], deps=deps)
    assert code == 0
    assert len(machine.launches) == 1
    assert machine.launches[0]["visible"] is True
    assert "sdl output=gamelink" not in machine.launches[0]["argv"]
    assert machine.kills == [(4711, False)]  # only our PID; graceful kill succeeded
    assert not deps.paths.pid_file.exists()
    png = png_header(out / "window.png")
    assert len(png) > 40
    assert len((out / "ram-1mib.bin").read_bytes()) == 0x100000
    assert len((out / "vga-a0000-64k.bin").read_bytes()) == 0x10000
    assert machine.dumps == [(0, 0x100000), (0xA0000, 0x10000)]
    report = json.loads((out / "capture.json").read_text(encoding="utf-8"))
    assert report["loaded"] is True and report["exit_code"] == 0
    assert report["launch"]["pid"] == 4711
    assert report["load"]["changed"] is True
    assert report["load"]["before_sha256"] != report["load"]["after_sha256"]
    assert report["stop_exit"] == 0
    assert report["dosbox_pids_at_capture"] == [4711]
    assert set(report["files"]) == {"window.png", "ram-1mib.bin", "vga-a0000-64k.bin"}
    assert report["files"]["ram-1mib.bin"]["sha256"] == m1.sha256_bytes(
        (out / "ram-1mib.bin").read_bytes())
    assert report["versions"]["por_gamelink_protocol"] == gl.PROTOCOL_VERSION
    assert report["tool"] == m1.TOOL_VERSION


def test_unchanged_image_exits_3_and_records_loaded_false(tmp_path, capsys):
    deps, machine = make_deps(tmp_path, win32=FakeWin32(frames=[b"\x07" * 16]))
    out = tmp_path / "out"
    code = m1.main(["--out", str(out)], deps=deps)
    assert code == 3
    assert "loaded=false" in capsys.readouterr().err
    report = json.loads((out / "capture.json").read_text(encoding="utf-8"))
    assert report["loaded"] is False and report["load"]["changed"] is False
    assert not (out / "ram-1mib.bin").exists()
    assert machine.dumps == []
    assert (out / "window.png").exists()  # kept for inspection
    assert machine.kills == [(4711, False)]  # still stopped


def test_state_file_is_backed_up_then_copied_and_recorded(tmp_path, capsys):
    deps, machine = make_deps(tmp_path)
    dest = m1.slot_file(deps.paths, 1)
    dest.parent.mkdir(parents=True)
    dest.write_bytes(b"OLD SLOT")
    state = tmp_path / "user-state.sav"
    state.write_bytes(b"USER STATE")
    out = tmp_path / "out"
    code = m1.main(["--out", str(out), "--state-file", str(state)], deps=deps)
    assert code == 0
    assert dest.read_bytes() == b"USER STATE"
    backup = m1.backup_path(dest, STAMP)
    assert backup.read_bytes() == b"OLD SLOT"
    report = json.loads((out / "capture.json").read_text(encoding="utf-8"))
    assert report["state_copy"]["backup"] == str(backup)
    assert report["slot_file"]["sha256"] == m1.sha256_bytes(b"USER STATE")


def test_gamelink_never_answering_is_an_error_and_still_stops_our_pid(tmp_path, capsys):
    deps, machine = make_deps(tmp_path, status_failures=10**9)
    out = tmp_path / "out"
    code = m1.main(["--out", str(out)], deps=deps)
    assert code == 1
    report = json.loads((out / "capture.json").read_text(encoding="utf-8"))
    assert "GameLink did not answer" in report["error"]
    assert report["loaded"] is False
    assert machine.kills == [(4711, False)]
    assert not deps.paths.pid_file.exists()


def test_no_menu_bar_is_an_error_and_still_stops_our_pid(tmp_path):
    deps, machine = make_deps(tmp_path, win32=FakeWin32(menu=False))
    out = tmp_path / "out"
    assert m1.main(["--out", str(out)], deps=deps) == 1
    report = json.loads((out / "capture.json").read_text(encoding="utf-8"))
    assert "no DOSBox-X menu bar" in report["error"]
    assert machine.kills == [(4711, False)]


def test_failed_post_is_an_error_and_still_stops_our_pid(tmp_path):
    deps, machine = make_deps(tmp_path, win32=FakeWin32(post_ok=False))
    out = tmp_path / "out"
    assert m1.main(["--out", str(out)], deps=deps) == 1
    report = json.loads((out / "capture.json").read_text(encoding="utf-8"))
    assert "PostMessage" in report["error"]
    assert machine.kills == [(4711, False)]


def test_stop_that_fails_turns_a_loaded_run_into_exit_1(tmp_path):
    deps, machine = make_deps(tmp_path, kill_ignored=True)
    out = tmp_path / "out"
    code = m1.main(["--out", str(out)], deps=deps)
    assert code == 1
    report = json.loads((out / "capture.json").read_text(encoding="utf-8"))
    assert report["loaded"] is True and report["stop_exit"] == 1
    assert deps.paths.pid_file.exists()  # the record is kept so the PID can be found again


def test_start_is_visible_and_uses_the_launch_checks(tmp_path):
    deps, machine = make_deps(tmp_path)
    assert m1.main(["--out", str(tmp_path / "out")], deps=deps) == 0
    argv = machine.launches[0]["argv"]
    assert "sdl gamelink master=true" in argv
    assert "-noconsole" not in argv
    assert machine.launches[0]["env"] == dict(os.environ)  # no SDL dummy overrides added


def test_process_listing_failure_is_exit_1_and_starts_nothing(tmp_path, capsys):
    deps, machine = make_deps(tmp_path)

    def broken_lister():
        raise RuntimeError("process listing failed: simulated")
    deps = m1.Deps(**{**deps.__dict__, "lister": broken_lister})
    code = m1.main(["--out", str(tmp_path / "out")], deps=deps)
    assert code == 1
    assert "process listing failed" in capsys.readouterr().err
    assert machine.launches == []


def test_default_deps_wire_the_real_tools_and_inject_nothing_at_import():
    """Construction only: it must not list processes, load user32 or start anything."""
    deps = m1.default_deps()
    assert deps.lister is run.list_processes_windows
    assert deps.launcher is run.launch_detached
    assert deps.killer is run.kill_pid
    assert callable(deps.link_factory)
