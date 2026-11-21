"""Tests for tools/por_survey.py (scripted survey driver for the DOSBox-X harness).

Everything here is synthetic. Each test builds a temporary data/work tree with a fake exe and
conf, a fake process table, a fake Win32 layer (menu, captures, key posts), a fake GameLink link,
and fake launcher, killer, sleep and clock. An autouse fixture makes any subprocess call, any
real ctypes WinDLL/windll call, and any real process listing fail the test. No DOSBox-X is
started, messaged, captured or stopped; the user's own DOSBox-X is never touched.
"""
import ctypes
import hashlib
import json
import os
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_dosbox_run as run  # noqa: E402
import por_dosbox_ui as ui  # noqa: E402
import por_m1_capture as m1  # noqa: E402
import por_survey as survey  # noqa: E402

OUR_PID = 4711
USER_PID = 22556
RETAIL = run.RETAIL_ROOT
NOW = datetime(2026, 11, 19, 20, 0, 0, tzinfo=timezone.utc)
RAM = bytes(range(256)) * 4096  # 1 MiB
FRAME_A = bytes([1]) * 16
FRAME_B = bytes([2]) * 16
# Set-1 scancodes for the keys these tests use (the fake MapVirtualKey table).
SCAN = {0x10: 0x2A, 0x11: 0x1D, 0x12: 0x38, 0x41: 0x1E, 0x4C: 0x26, 0x58: 0x2D,
        0x78: 0x43, 0x7A: 0x57, 0x73: 0x3E, 0x25: 0x4B, 0x26: 0x48, 0x27: 0x4D, 0x28: 0x50,
        0x0D: 0x1C, 0x70: 0x3B}
MENU = [
    ("&File", [("Quit from DOSBox-X\tCtrl+F9", 4100)]),
    ("&Capture", [
        ("Save state\tF11+S", 5203),
        ("Load state\tF11+L", 5204),
        ("Select save slot", [(f"Slot {n} [Program: START]", 4347 + n) for n in range(1, 11)]),
    ]),
]


@pytest.fixture(autouse=True)
def no_real_os_calls(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("real OS call in a synthetic test")
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)
    monkeypatch.setattr(ctypes, "WinDLL", refuse, raising=False)
    monkeypatch.setattr(ctypes, "windll", refuse, raising=False)


# ---------------------------------------------------------------- fakes

class FakeWin32:
    """The parts of ui.Win32 that the survey touches. Handles are small ints."""

    def __init__(self, pid=OUR_PID, hwnd=0x5150, frames=None):
        self.pid, self.hwnd = pid, hwnd
        self.menus = {}
        self._next = 100
        self.root = self._add(MENU)
        self.frames = list(frames) if frames is not None else [FRAME_A, FRAME_B]
        self.captures = 0
        self.capture_fail_at = None  # the Nth capture raises UiError
        self.commands = []
        self.keys = []               # ("down"|"up", vk, lparam)
        self.dos_log = None          # a key down appends one byte here (a DOS open, simulated)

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
        return True

    def post_key_down(self, hwnd, vk, lparam):
        self.keys.append(("down", vk, lparam))
        if self.dos_log is not None:
            with open(self.dos_log, "ab") as handle:
                handle.write(b"x")
        return True

    def post_key_up(self, hwnd, vk, lparam):
        self.keys.append(("up", vk, lparam))
        return True

    def map_virtual_key(self, vk):
        return SCAN.get(vk, 0)

    def capture(self, hwnd):
        self.captures += 1
        if self.capture_fail_at is not None and self.captures == self.capture_fail_at:
            raise ui.UiError("capture failed (test)")
        index = min(self.captures - 1, len(self.frames) - 1)
        return 2, 2, self.frames[index]


class FakeLink:
    def __init__(self, world):
        self.world = world

    def status(self):
        return {"version": 4, "program": "START", "ram_size": 16777216}

    def dump_memory(self, start, length):
        self.world.dumps.append((start, length))
        return RAM[start:start + length] if start == 0 else bytes(length)

    def close(self):
        pass


class World:
    """One survey's fake world: a data/work tree, a process table and the fakes above."""

    def __init__(self, tmp_path, running=(), ours_running=False, dos_log=False, frames=None,
                 killer_survives=False):
        self.work = tmp_path / "data" / "work"
        self.dbx = self.work / "dosbox-x"
        self.dbx.mkdir(parents=True)
        (self.dbx / "dosbox-x.exe").write_bytes(b"MZ")
        (self.dbx / "pool-dosboxx.conf").write_text(
            "[sdl]\noutput=overlay\n\n[autoexec]\n"
            f'mount c "{RETAIL}"\n'
            f'mount C "{self.dbx / "overlay"}" -t overlay\n'
            "c:\nexit\n", encoding="ascii")
        self.paths = run.Paths(dbx_dir=self.dbx, work_root=self.work, retail_root=RETAIL)
        self.table = []
        for pid, name, path in running:
            self.table.append(run.Process(pid=pid, name=name, path=path, created_epoch=0.0))
        if ours_running:  # an attach target: our dosbox-x.exe already running as OUR_PID
            self.table.append(run.Process(pid=OUR_PID, name="dosbox-x.exe",
                                          path=str(self.paths.exe), created_epoch=0.0))
        self.win32 = FakeWin32(frames=frames)
        self.launches = []
        self.kills = []
        self.links = []
        self.dumps = []
        self.sleeps = []
        self.killer_survives = killer_survives
        self.dos_log = (self.work / "por-survey-test" / "dos.log") if dos_log else None
        self.win32.dos_log = self.dos_log
        self.clock_state = {"t": 0.0}
        self.deps = m1.Deps(paths=self.paths, lister=self.lister, launcher=self.launch,
                            killer=self.kill, win32=self.win32, link_factory=self.link,
                            sleep=self.sleep, clock=self.clock, now=lambda: NOW)

    def lister(self):
        return list(self.table)

    def launch(self, argv, env, cwd, log_path, visible=False):
        self.launches.append({"argv": list(argv), "env": dict(env), "visible": visible})
        if self.dos_log is not None:  # DOSBox-X creates its log at start (simulated)
            self.dos_log.parent.mkdir(parents=True, exist_ok=True)
            self.dos_log.write_bytes(b"12345")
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

    def clock(self):
        self.clock_state["t"] += 1.0
        return self.clock_state["t"]


def user_running():
    return (USER_PID, "dosbox-x.exe", r"C:\Users\someone\dosbox-x\dosbox-x.exe")


def write_script(tmp_path, document, name="script.json"):
    path = tmp_path / name
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def one_step(label="turn-left", keys=("left",), wait_s=1.0, ram=False):
    return {"keys": list(keys), "wait_s": wait_s, "label": label, "ram": ram}


def script_doc(steps=None, preamble="none"):
    return {"preamble": preamble, "steps": steps or [one_step()]}


# ---------------------------------------------------------------- script parsing

def test_valid_script_parses_and_normalises_keys():
    script = survey.parse_script({"preamble": "load-save-a",
                                  "steps": [{"keys": ["Left", "shift+X"], "wait_s": 0.5,
                                             "label": "turn-left", "ram": True},
                                            {"label": "wait-only"}]})
    assert script.preamble == "load-save-a"
    assert script.steps[0].keys == ("left", "shift+x")
    assert script.steps[0].ram is True and script.steps[0].wait_s == 0.5
    assert script.steps[1].keys == () and script.steps[1].wait_s == 1.0 and script.steps[1].ram is False


def test_default_preamble_is_none():
    assert survey.parse_script({"steps": [one_step()]}).preamble == "none"


@pytest.mark.parametrize("doc, why", [
    ([], "must be a JSON object"),
    ({"steps": [one_step()], "extra": 1}, "unknown top-level"),
    ({"preamble": "load-everything", "steps": [one_step()]}, "preamble must be one of"),
    ({"steps": []}, "non-empty list"),
    ({"steps": "left"}, "non-empty list"),
    ({"steps": [one_step(label="x"), "not-a-dict"]}, "must be a JSON object"),
    ({"steps": [dict(one_step(), typo=1)]}, "unknown keys"),
    ({"steps": [one_step(label="../escape")]}, "label must match"),
    ({"steps": [one_step(label="Turn Left")]}, "label must match"),
    ({"steps": [one_step(label="")]}, "label must match"),
    ({"steps": [one_step(label="a" * 41)]}, "label must match"),
    ({"steps": [one_step(label="same"), one_step(label="same")]}, "used more than once"),
    ({"steps": [dict(one_step(), keys="left")]}, "keys must be a list"),
    ({"steps": [dict(one_step(), keys=[1])]}, "keys must be a list"),
    ({"steps": [dict(one_step(), keys=["f13"])]}, "unknown key name"),
    ({"steps": [dict(one_step(), keys=["meta+x"])]}, "unknown modifier"),
    ({"steps": [dict(one_step(), keys=["ctrl+f9"])]}, "Quit from DOSBox-X"),
    ({"steps": [dict(one_step(), keys=["alt+f4"])]}, "closes the window"),
    ({"steps": [dict(one_step(), keys=["f11"])]}, "host key"),
    ({"steps": [dict(one_step(), keys=["shift+f11"])]}, "host key"),
    ({"steps": [dict(one_step(), wait_s=-1)]}, "wait_s must be a number"),
    ({"steps": [dict(one_step(), wait_s=True)]}, "wait_s must be a number"),
    ({"steps": [dict(one_step(), wait_s="1")]}, "wait_s must be a number"),
    ({"steps": [dict(one_step(), wait_s=601)]}, "wait_s must be a number"),
    ({"steps": [dict(one_step(), ram="yes")]}, "ram must be true or false"),
])
def test_bad_scripts_are_refused(doc, why):
    with pytest.raises(survey.SurveyRefused, match=why):
        survey.parse_script(doc)


def test_too_many_steps_refused():
    steps = [one_step(label=f"s{n}") for n in range(survey.MAX_STEPS + 1)]
    with pytest.raises(survey.SurveyRefused, match="at most"):
        survey.parse_script({"steps": steps})


def test_load_script_reads_file_and_hashes_bytes(tmp_path):
    path = write_script(tmp_path, script_doc())
    script, sha = survey.load_script(path)
    assert sha == hashlib.sha256(path.read_bytes()).hexdigest()
    assert script.steps[0].label == "turn-left"


def test_load_script_refuses_missing_and_bad_json(tmp_path):
    with pytest.raises(survey.SurveyRefused, match="cannot read"):
        survey.load_script(tmp_path / "absent.json")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    with pytest.raises(survey.SurveyRefused, match="not valid UTF-8 JSON"):
        survey.load_script(bad)
    binary = tmp_path / "binary.json"
    binary.write_bytes(b"\xff\xfe\x00")
    with pytest.raises(survey.SurveyRefused, match="not valid UTF-8 JSON"):
        survey.load_script(binary)


# ---------------------------------------------------------------- argument problems

def test_argument_problems_cover_each_combination():
    assert survey.argument_problems(1, False, None, None) == []
    assert survey.argument_problems(1, True, OUR_PID, None) == []
    assert any("slot must be" in p for p in survey.argument_problems(11, False, None, None))
    assert any("needs --pid" in p for p in survey.argument_problems(1, True, None, None))
    assert any("only used with --no-start" in p for p in survey.argument_problems(1, False, OUR_PID, None))
    assert any("positive PID" in p for p in survey.argument_problems(1, True, 0, None))
    assert any("only be enabled at start" in p
               for p in survey.argument_problems(1, True, OUR_PID, Path("data/work/x.log")))


def test_output_problems_refuse_a_non_empty_directory(tmp_path):
    out = tmp_path / "out"
    assert survey.output_problems(out) == []
    out.mkdir()
    assert survey.output_problems(out) == []
    (out / "survey.json").write_text("{}", encoding="utf-8")
    assert survey.output_problems(out)
    afile = tmp_path / "afile"
    afile.write_text("x", encoding="utf-8")
    assert survey.output_problems(afile)


# ---------------------------------------------------------------- dry run

def test_dry_run_prints_plan_and_writes_nothing(tmp_path):
    world = World(tmp_path)
    script = write_script(tmp_path, script_doc(preamble="load-save-a"))
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, False, None, None, world.deps, dry_run=True)
    assert code == 0
    assert report["dry_run"] is True
    assert "por_survey plan (nothing started, nothing written)" in report["plan"]
    assert "preamble:      load-save-a" in report["plan"]
    assert "01 turn-left" in report["plan"]
    assert not out.exists()
    assert world.launches == [] and world.kills == [] and world.sleeps == []


def test_dry_run_refuses_when_another_dosbox_runs_and_still_writes_nothing(tmp_path):
    world = World(tmp_path, running=[user_running()])
    script = write_script(tmp_path, script_doc())
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, False, None, None, world.deps, dry_run=True)
    assert code == 2
    assert "FAIL" in report["plan"] and "no other dosbox-x process" in report["plan"]
    assert not out.exists()


def test_dry_run_attach_checks_identity_without_touching_the_process(tmp_path):
    world = World(tmp_path, running=[user_running()])
    script = write_script(tmp_path, script_doc())
    code, report = survey.run_survey(tmp_path / "out", script, 1, True, USER_PID, None,
                                     world.deps, dry_run=True)
    assert code == 2
    assert "FAIL" in report["plan"]
    assert world.kills == [] and world.launches == []


# ---------------------------------------------------------------- refusals that start nothing

def test_non_empty_output_directory_is_refused_before_anything(tmp_path):
    world = World(tmp_path)
    script = write_script(tmp_path, script_doc())
    out = tmp_path / "out"
    out.mkdir()
    (out / "keep.txt").write_text("evidence", encoding="utf-8")
    with pytest.raises(survey.SurveyRefused, match="not empty"):
        survey.run_survey(out, script, 1, False, None, None, world.deps)
    assert world.launches == []
    assert (out / "keep.txt").read_text(encoding="utf-8") == "evidence"
    assert not (out / "survey.json").exists()


def test_start_refused_when_another_dosbox_runs_and_survey_json_says_so(tmp_path):
    world = World(tmp_path, running=[user_running()])
    script = write_script(tmp_path, script_doc())
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, False, None, None, world.deps)
    assert code == 2
    assert report["status"] == "refused"
    assert "no other dosbox-x process" in report["refused"]
    assert world.launches == [] and world.kills == [] and world.links == []
    saved = json.loads((out / "survey.json").read_text(encoding="utf-8"))
    assert saved["status"] == "refused" and saved["exit_code"] == 2
    assert saved["launch"] is None and saved["steps"] == []


def test_start_refused_when_the_dos_log_file_already_exists(tmp_path):
    world = World(tmp_path)
    log = world.work / "old" / "dos.log"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"earlier evidence")
    script = write_script(tmp_path, script_doc())
    code, report = survey.run_survey(tmp_path / "out", script, 1, False, None, log, world.deps)
    assert code == 2
    assert "already exists" in report["refused"]
    assert world.launches == []
    assert log.read_bytes() == b"earlier evidence"


def test_dos_log_outside_data_work_is_refused(tmp_path):
    world = World(tmp_path)
    script = write_script(tmp_path, script_doc())
    outside = tmp_path / "elsewhere" / "dos.log"
    code, report = survey.run_survey(tmp_path / "out", script, 1, False, None, outside, world.deps)
    assert code == 2
    assert "not a file under" in report["refused"]
    assert world.launches == []


def test_attach_refused_for_a_pid_that_is_not_our_exe(tmp_path):
    world = World(tmp_path, running=[user_running()])
    script = write_script(tmp_path, script_doc())
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, True, USER_PID, None, world.deps)
    assert code == 2
    assert report["status"] == "refused"
    assert f"refused PID {USER_PID}" in report["refused"]
    assert world.win32.keys == [] and world.win32.commands == []
    assert world.kills == [] and world.launches == []
    assert (out / "survey.json").is_file()


def test_attach_refused_when_the_pid_is_not_running(tmp_path):
    world = World(tmp_path)
    script = write_script(tmp_path, script_doc())
    code, report = survey.run_survey(tmp_path / "out", script, 1, True, OUR_PID, None, world.deps)
    assert code == 2
    assert "is not running" in report["refused"]
    assert world.kills == []


# ---------------------------------------------------------------- happy paths

def test_attach_mode_runs_steps_and_never_stops_the_process(tmp_path):
    world = World(tmp_path, ours_running=True, frames=[FRAME_A, FRAME_B])
    script = write_script(tmp_path, {"steps": [one_step("turn-left", ("left",), 0.5),
                                               one_step("look", (), 1.0)]})
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, True, OUR_PID, None, world.deps)
    assert code == 0
    assert report["status"] == "ok" and report["mode"] == "attach"
    assert report["load"]["changed"] is True
    assert [s["label"] for s in report["steps"]] == ["turn-left", "look"]
    assert world.kills == [] and world.launches == []
    assert world.win32.commands == [4347 + 1, 5204]  # select slot 1, then Load state
    png = out / "01-turn-left.png"
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
    assert report["steps"][0]["png_sha256"] == hashlib.sha256(png.read_bytes()).hexdigest()
    assert report["steps"][0]["ram_file"] is None and report["steps"][0]["ram_sha256"] is None
    assert report["steps"][0]["dos_files_log"] is None
    assert (out / "02-look.png").is_file()
    saved = json.loads((out / "survey.json").read_text(encoding="utf-8"))
    assert saved["exit_code"] == 0 and len(saved["steps"]) == 2
    assert "stop_exit" not in saved


def test_start_mode_launches_visibly_steps_and_stops_only_its_pid(tmp_path):
    world = World(tmp_path, frames=[FRAME_A, FRAME_B])
    script = write_script(tmp_path, script_doc())
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, False, None, None, world.deps)
    assert code == 0, report
    assert len(world.launches) == 1
    launch = world.launches[0]
    assert launch["visible"] is True
    assert "output=gamelink" not in " ".join(launch["argv"])
    assert "-fastlaunch" in launch["argv"]
    assert report["launch"]["pid"] == OUR_PID and report["pid"] == OUR_PID
    assert world.kills == [(OUR_PID, False)]  # cmd_stop: graceful, then done
    assert report["stop_exit"] == 0
    assert not world.paths.pid_file.exists()
    assert report["status"] == "ok"


def test_preamble_keys_are_posted_before_the_first_step(tmp_path):
    world = World(tmp_path, ours_running=True, frames=[FRAME_A, FRAME_B])
    script = write_script(tmp_path, script_doc(steps=[one_step("first", ("up",), 0.0)],
                                               preamble="load-save-a"))
    code, report = survey.run_survey(tmp_path / "out", script, 1, True, OUR_PID, None, world.deps)
    assert code == 0
    posted_vks = [vk for kind, vk, _ in world.win32.keys if kind == "down"]
    # preamble: l then a, then the step's up arrow
    assert posted_vks == [0x4C, 0x41, 0x26]
    assert report["preamble"]["name"] == "load-save-a"
    assert 4.0 in world.sleeps and 1.0 in world.sleeps  # the preamble waits


def test_keys_go_out_as_key_down_then_key_up_with_documented_lparams(tmp_path):
    world = World(tmp_path, ours_running=True, frames=[FRAME_A, FRAME_B])
    script = write_script(tmp_path, script_doc(steps=[one_step("left-arrow", ("left",), 0.0)]))
    code, _ = survey.run_survey(tmp_path / "out", script, 1, True, OUR_PID, None, world.deps)
    assert code == 0
    down = [e for e in world.win32.keys if e[0] == "down" and e[1] == 0x25][-1]
    up = [e for e in world.win32.keys if e[0] == "up" and e[1] == 0x25][-1]
    assert down[2] == 1 | (0x4B << 16) | (1 << 24)      # extended bit for arrows
    assert up[2] == down[2] | (1 << 30) | (1 << 31)


def test_ram_dump_is_written_with_its_hash(tmp_path):
    world = World(tmp_path, ours_running=True, frames=[FRAME_A, FRAME_B])
    script = write_script(tmp_path, script_doc(steps=[one_step("dump", (), 0.0, ram=True)]))
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, True, OUR_PID, None, world.deps)
    assert code == 0
    step = report["steps"][0]
    ram_path = out / "01-dump-ram-1mib.bin"
    assert ram_path.stat().st_size == survey.RAM_DUMP_LENGTH
    assert step["ram_file"] == "01-dump-ram-1mib.bin"
    assert step["ram_sha256"] == hashlib.sha256(ram_path.read_bytes()).hexdigest()
    assert world.dumps == [(0, survey.RAM_DUMP_LENGTH)]


def test_dos_files_log_offsets_are_recorded_before_and_after_each_step(tmp_path):
    world = World(tmp_path, dos_log=True, frames=[FRAME_A, FRAME_B])
    script = write_script(tmp_path, {"steps": [one_step("left", ("left",), 0.0),
                                               one_step("idle", (), 0.0)]})
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, False, None, world.dos_log, world.deps)
    assert code == 0, report
    first, second = report["steps"]
    # The launcher wrote 5 bytes; each key down adds 1 (simulated DOS open).
    assert first["dos_files_log"] == {"path": str(world.dos_log), "offset_before": 5,
                                      "offset_after": 6}
    assert second["dos_files_log"] == {"path": str(world.dos_log), "offset_before": 6,
                                       "offset_after": 6}
    assert report["dos_files_log"] == {"path": str(world.dos_log), "enabled": True}
    assert report["launch"]["dos_files_log"] == str(world.dos_log)
    assert "-set" in world.launches[0]["argv"]
    assert f"log logfile={world.dos_log}" in world.launches[0]["argv"]


# ---------------------------------------------------------------- outcomes that are not success

def test_unchanged_load_runs_no_steps_and_exits_3(tmp_path):
    world = World(tmp_path, frames=[FRAME_A])  # the image never changes
    script = write_script(tmp_path, script_doc())
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, False, None, None, world.deps)
    assert code == survey.EXIT_NOT_CHANGED
    assert report["status"] == "load-not-changed"
    assert report["load"]["changed"] is False
    assert report["steps"] == []
    assert not any(p.suffix == ".png" for p in out.iterdir())
    assert world.kills == [(OUR_PID, False)]  # our own process is still stopped


def test_a_failing_capture_mid_survey_exits_1_keeps_earlier_steps_and_stops_our_pid(tmp_path):
    world = World(tmp_path, frames=[FRAME_A, FRAME_B])
    world.win32.capture_fail_at = 4  # load uses 2 captures; step 1 uses the 3rd; step 2 fails
    script = write_script(tmp_path, {"steps": [one_step("one", (), 0.0),
                                               one_step("two", (), 0.0)]})
    out = tmp_path / "out"
    code, report = survey.run_survey(out, script, 1, False, None, None, world.deps)
    assert code == survey.EXIT_ERROR
    assert report["status"] == "error" and "capture failed" in report["error"]
    assert [s["label"] for s in report["steps"]] == ["one"]
    assert (out / "01-one.png").is_file() and not (out / "02-two.png").exists()
    assert report["stop_exit"] == 0
    assert world.kills == [(OUR_PID, False)]
    assert json.loads((out / "survey.json").read_text(encoding="utf-8"))["exit_code"] == 1


def test_a_stop_that_fails_is_an_error_and_keeps_pid_json(tmp_path):
    world = World(tmp_path, frames=[FRAME_A, FRAME_B], killer_survives=True)
    script = write_script(tmp_path, script_doc())
    code, report = survey.run_survey(tmp_path / "out", script, 1, False, None, None, world.deps)
    assert code == survey.EXIT_ERROR
    assert report["stop_exit"] == 1
    assert "stop of our PID failed" in report["error"]
    assert world.paths.pid_file.exists()  # kept, so the operator can see what to stop
    assert world.kills == [(OUR_PID, False), (OUR_PID, True)]


def test_no_stop_is_attempted_when_attached(tmp_path):
    world = World(tmp_path, ours_running=True, frames=[FRAME_A, FRAME_B])
    code, report = survey.run_survey(tmp_path / "out", write_script(tmp_path, script_doc()),
                                     1, True, OUR_PID, None, world.deps)
    assert code == 0
    assert "stop_exit" not in report
    assert world.kills == []


# ---------------------------------------------------------------- command line

def run_cli(argv, deps):
    return survey.main(argv, deps=deps)


def test_cli_refusals_exit_2_with_json_on_stderr(tmp_path, capsys):
    world = World(tmp_path)
    script = str(write_script(tmp_path, script_doc()))
    assert run_cli(["--out", str(tmp_path / "o1"), "--script", script, "--no-start"], world.deps) == 2
    assert run_cli(["--out", str(tmp_path / "o2"), "--script", script, "--pid", str(OUR_PID)], world.deps) == 2
    assert run_cli(["--out", str(tmp_path / "o3"), "--script", script, "--slot", "0"], world.deps) == 2
    assert run_cli(["--out", str(tmp_path / "o4"), "--script", script, "--no-start", "--pid",
                    str(OUR_PID), "--dos-files-log", str(world.work / "x.log")], world.deps) == 2
    err = capsys.readouterr().err
    assert '"refused"' in err
    assert not (tmp_path / "o1").exists() and not (tmp_path / "o4").exists()
    assert world.launches == [] and world.kills == []


def test_cli_bad_script_is_refused_with_exit_2(tmp_path, capsys):
    world = World(tmp_path)
    script = write_script(tmp_path, {"steps": [{"keys": ["ctrl+f9"], "label": "quit"}]})
    assert run_cli(["--out", str(tmp_path / "out"), "--script", str(script)], world.deps) == 2
    assert "Quit from DOSBox-X" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_cli_dry_run_exit_0_and_plan_on_stdout(tmp_path, capsys):
    world = World(tmp_path)
    script = str(write_script(tmp_path, script_doc()))
    assert run_cli(["--out", str(tmp_path / "out"), "--script", script, "--dry-run"], world.deps) == 0
    assert "por_survey plan" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def test_cli_attach_success_prints_survey_json(tmp_path, capsys):
    world = World(tmp_path, ours_running=True, frames=[FRAME_A, FRAME_B])
    script = str(write_script(tmp_path, script_doc()))
    out = tmp_path / "out"
    code = run_cli(["--out", str(out), "--script", script, "--no-start", "--pid", str(OUR_PID)],
                   world.deps)
    assert code == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["status"] == "ok" and printed["mode"] == "attach"


def test_cli_unchanged_load_exit_3_and_message(tmp_path, capsys):
    world = World(tmp_path, frames=[FRAME_A])
    script = str(write_script(tmp_path, script_doc()))
    code = run_cli(["--out", str(tmp_path / "out"), "--script", script], world.deps)
    assert code == 3
    assert "no steps were run" in capsys.readouterr().err


def test_parser_defaults_and_flags():
    args = survey.build_parser().parse_args(["--out", "o", "--script", "s.json"])
    assert args.slot == 1 and args.no_start is False and args.pid is None
    assert args.dos_files_log is None and args.dry_run is False
    args = survey.build_parser().parse_args(["--out", "o", "--script", "s.json", "--no-start",
                                             "--pid", "42", "--slot", "3", "--dry-run"])
    assert args.no_start and args.pid == 42 and args.slot == 3 and args.dry_run

