"""Tests for tools/por_dosbox_run.py (OpenUA-local DOSBox-X launcher).

Everything here is synthetic. Each test builds its own temporary dbx/work tree with a fake exe
and a fake conf, and injects fake process listers, launchers and killers. An autouse fixture
makes any real subprocess call fail the test, so no DOSBox-X is started and no process is
stopped. The retail install path is only ever a string inside a fake conf.
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_dosbox_run as run  # noqa: E402


RETAIL = run.RETAIL_ROOT


@pytest.fixture(autouse=True)
def no_real_processes(monkeypatch):
    def refuse(*args, **kwargs):
        raise AssertionError("real subprocess call in a synthetic test")
    monkeypatch.setattr(subprocess, "Popen", refuse)
    monkeypatch.setattr(subprocess, "run", refuse)


class Recorder:
    def __init__(self, pid=4242):
        self.pid = pid
        self.calls = []
        self.visible_flags = []

    def launch(self, argv, env, cwd, log_path, visible=False):
        self.calls.append(("launch", list(argv), dict(env), Path(cwd), Path(log_path)))
        self.visible_flags.append(visible)
        return self.pid


class FakeOS:
    """Process table that a killer can mutate. Lister returns a copy."""

    def __init__(self, processes):
        self.table = list(processes)
        self.kills = []
        self.survive_graceful = False

    def lister(self):
        return list(self.table)

    def killer(self, pid, force):
        self.kills.append((pid, force))
        if force or not self.survive_graceful:
            self.table = [p for p in self.table if p.pid != pid]
        return 0


def make_tree(tmp_path, conf_text=None, make_exe=True):
    work = tmp_path / "data" / "work"
    dbx = work / "dosbox-x"
    dbx.mkdir(parents=True)
    if make_exe:
        (dbx / "dosbox-x.exe").write_bytes(b"MZ")
    if conf_text is None:
        conf_text = good_conf(dbx)
    (dbx / "pool-dosboxx.conf").write_text(conf_text, encoding="ascii")
    return run.Paths(dbx_dir=dbx, work_root=work, retail_root=RETAIL)


def good_conf(dbx):
    return (
        "[sdl]\noutput=overlay\n\n[dosbox]\nworking directory option=custom\n\n"
        "[autoexec]\n@echo off\n"
        f'mount c "{RETAIL}"\n'
        f'mount C "{dbx / "overlay"}" -t overlay\n'
        "c:\ncd POOLRAD\nstart\nexit\n"
    )


def proc(pid, name="dosbox-x.exe", path=None, created=None, paths=None):
    if path is None and paths is not None:
        path = str(paths.exe)
    return run.Process(pid=pid, name=name, path=path, created_epoch=created)


def write_record(paths, pid=4242, started=None):
    started = started or datetime.now(timezone.utc).isoformat(timespec="seconds")
    record = {"pid": pid, "command": ["x"], "started": started}
    paths.run_dir.mkdir(parents=True, exist_ok=True)
    paths.pid_file.write_text(json.dumps(record), encoding="utf-8")
    return record


def no_sleep(_seconds):
    return None


def fake_clock():
    state = {"t": 0.0}

    def clock():
        state["t"] += 1.0
        return state["t"]
    return clock


# ---------------------------------------------------------------- plan

def test_plan_prints_command_env_cwd_and_checks_without_launch(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder()
    code = run.main(["plan"], paths=paths, lister=lambda: [])
    out = capsys.readouterr().out
    assert code == 0
    assert "-conf" in out and "pool-dosboxx.conf" in out
    assert '-set "sdl output=gamelink"' in out
    assert '-set "sdl gamelink master=true"' in out
    assert "SDL_VIDEODRIVER=dummy" in out and "SDL_AUDIODRIVER=dummy" in out
    assert str(paths.dbx_dir) in out
    assert "nothing launched" in out
    assert "[PASS] retail mount protected" in out
    assert rec.calls == []


def test_plan_reports_failing_check_with_exit_2(tmp_path, capsys):
    paths = make_tree(tmp_path)
    procs = [proc(3316)]
    code = run.main(["plan"], paths=paths, lister=lambda: procs)
    out = capsys.readouterr().out
    assert code == 2
    assert "[FAIL] no other dosbox-x process" in out
    assert "PID 3316" in out


def test_build_argv_has_gamelink_master_and_no_state_flag(tmp_path):
    paths = make_tree(tmp_path)
    argv = run.build_argv(paths)
    assert argv[0] == str(paths.exe)
    assert argv[1:3] == ["-conf", str(paths.conf)]
    assert "sdl gamelink master=true" in argv
    assert "sdl output=gamelink" in argv
    assert not any("load" in a.lower() or "state" in a.lower() for a in argv)


# ---------------------------------------------------------------- start: refusals

def test_start_refuses_when_other_dosbox_runs_and_lists_it(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder()
    procs = [proc(3316), proc(5151, name="DOSBOX-X.EXE", path=r"C:\other\DOSBOX-X.EXE")]
    code = run.main(["start"], paths=paths, lister=lambda: procs, launcher=rec.launch)
    err = capsys.readouterr().err
    assert code == 2
    assert "PID 3316" in err and "PID 5151" in err
    assert rec.calls == []
    assert not paths.pid_file.exists()


def test_start_refuses_other_dosbox_prefixed_name(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder()
    code = run.main(["start"], paths=paths, lister=lambda: [proc(9, name="dosbox-staging.exe")],
                    launcher=rec.launch)
    assert code == 2
    assert rec.calls == []


def test_start_refuses_missing_exe(tmp_path, capsys):
    paths = make_tree(tmp_path, make_exe=False)
    rec = Recorder()
    code = run.main(["start"], paths=paths, lister=lambda: [], launcher=rec.launch)
    assert code == 2
    assert "exe present" in capsys.readouterr().err
    assert rec.calls == []


def test_start_refuses_missing_conf(tmp_path, capsys):
    paths = make_tree(tmp_path)
    paths.conf.unlink()
    rec = Recorder()
    code = run.main(["start"], paths=paths, lister=lambda: [], launcher=rec.launch)
    assert code == 2
    assert "conf present" in capsys.readouterr().err
    assert rec.calls == []


def test_start_refuses_existing_run_record(tmp_path, capsys):
    paths = make_tree(tmp_path)
    write_record(paths, pid=7)
    rec = Recorder()
    code = run.main(["start"], paths=paths, lister=lambda: [], launcher=rec.launch)
    assert code == 2
    assert rec.calls == []


def test_start_refuses_writable_retail_mount(tmp_path, capsys):
    conf = (
        "[autoexec]\n"
        f'mount c "{RETAIL}"\n'
        "c:\ncd POOLRAD\nstart\n"
    )
    paths = make_tree(tmp_path, conf_text=conf)
    rec = Recorder()
    code = run.main(["start"], paths=paths, lister=lambda: [], launcher=rec.launch)
    err = capsys.readouterr().err
    assert code == 2
    assert "retail mount protected" in err and "writable" in err
    assert rec.calls == []


def test_start_refuses_overlay_whose_write_dir_is_outside_data_work(tmp_path, capsys):
    conf = (
        "[autoexec]\n"
        f'mount c "{RETAIL}"\n'
        f'mount C "{tmp_path / "elsewhere"}" -t overlay\n'
        "c:\nexit\n"
    )
    paths = make_tree(tmp_path, conf_text=conf)
    rec = Recorder()
    code = run.main(["start"], paths=paths, lister=lambda: [], launcher=rec.launch)
    assert code == 2
    assert "outside" in capsys.readouterr().err
    assert rec.calls == []


def test_start_refuses_retail_root_on_a_non_mount_line(tmp_path, capsys):
    conf = (
        "[autoexec]\n"
        f'mount c "{RETAIL}"\n'
        f'mount C "{paths_overlay(tmp_path)}" -t overlay\n'
        f"echo {RETAIL}\n"
        "c:\nexit\n"
    )
    paths = make_tree(tmp_path, conf_text=conf)
    code = run.main(["start"], paths=paths, lister=lambda: [], launcher=Recorder().launch)
    assert code == 2


def paths_overlay(tmp_path):
    return tmp_path / "data" / "work" / "dosbox-x" / "overlay"


def test_overlay_protected_retail_mount_passes(tmp_path):
    paths = make_tree(tmp_path)
    checks = run.start_checks(paths, [])
    retail = [c for c in checks if c.name == "retail mount protected"][0]
    assert retail.ok, retail.detail


def test_retail_path_inside_comment_is_ignored(tmp_path):
    conf = (
        "[autoexec]\n"
        f"# mount c \"{RETAIL}\"\n"
        "exit\n"
    )
    paths = make_tree(tmp_path, conf_text=conf)
    checks = run.check_retail_protection(conf, paths)
    assert checks[0].ok


# ---------------------------------------------------------------- start: success and dry-run

def test_start_launches_once_and_writes_pid_record(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder(pid=4242)
    code = run.main(["start"], paths=paths, lister=lambda: [], launcher=rec.launch)
    assert code == 0
    assert len(rec.calls) == 1
    _, argv, env, cwd, log = rec.calls[0]
    assert env["SDL_VIDEODRIVER"] == "dummy"
    assert cwd == paths.dbx_dir
    record = json.loads(paths.pid_file.read_text(encoding="utf-8"))
    assert set(record) == {"pid", "command", "started"}
    assert record["pid"] == 4242
    assert record["command"] == argv
    datetime.fromisoformat(record["started"])


def test_start_dry_run_launches_nothing(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder()
    code = run.main(["start", "--dry-run"], paths=paths, lister=lambda: [], launcher=rec.launch)
    assert code == 0
    assert rec.calls == []
    assert not paths.pid_file.exists()
    assert "dry-run" in capsys.readouterr().out


# ---------------------------------------------------------------- stop

def test_stop_refuses_pid_whose_image_is_not_our_exe(tmp_path, capsys):
    paths = make_tree(tmp_path)
    started = datetime.now(timezone.utc)
    write_record(paths, pid=5151, started=started.isoformat(timespec="seconds"))
    fake = FakeOS([proc(5151, name="notepad.exe", path=r"C:\Windows\notepad.exe",
                        created=started.timestamp() - 10)])
    code = run.main(["stop"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 2
    assert fake.kills == []
    assert paths.pid_file.exists()
    assert "image is our dosbox-x.exe" in capsys.readouterr().err


def test_stop_refuses_same_name_at_other_path(tmp_path, capsys):
    paths = make_tree(tmp_path)
    started = datetime.now(timezone.utc)
    write_record(paths, pid=5151, started=started.isoformat(timespec="seconds"))
    fake = FakeOS([proc(5151, path=r"C:\somewhere\dosbox-x.exe", created=started.timestamp() - 5)])
    code = run.main(["stop"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 2
    assert fake.kills == []


def test_stop_refuses_pid_created_after_our_launch(tmp_path, capsys):
    paths = make_tree(tmp_path)
    started = datetime.now(timezone.utc)
    write_record(paths, pid=5151, started=started.isoformat(timespec="seconds"))
    later = started.timestamp() + 3600
    fake = FakeOS([proc(5151, paths=paths, created=later)])
    code = run.main(["stop"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 2
    assert fake.kills == []
    assert "created no later" in capsys.readouterr().err


def test_stop_refuses_when_creation_time_unknown(tmp_path):
    paths = make_tree(tmp_path)
    write_record(paths, pid=5151)
    fake = FakeOS([proc(5151, paths=paths, created=None)])
    code = run.main(["stop"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 2
    assert fake.kills == []


def test_stop_kills_only_the_recorded_pid(tmp_path, capsys):
    paths = make_tree(tmp_path)
    started = datetime.now(timezone.utc)
    write_record(paths, pid=5151, started=started.isoformat(timespec="seconds"))
    other = proc(3316, paths=paths, created=started.timestamp() - 100)
    ours = proc(5151, paths=paths, created=started.timestamp() - 1)
    fake = FakeOS([other, ours])
    code = run.main(["stop"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 0
    assert fake.kills == [(5151, False)]
    assert not paths.pid_file.exists()
    assert any(p.pid == 3316 for p in fake.table)


def test_stop_escalates_to_forced_kill_only_for_same_pid(tmp_path):
    paths = make_tree(tmp_path)
    started = datetime.now(timezone.utc)
    write_record(paths, pid=5151, started=started.isoformat(timespec="seconds"))
    fake = FakeOS([proc(5151, paths=paths, created=started.timestamp() - 1),
                   proc(3316, paths=paths, created=started.timestamp() - 100)])
    fake.survive_graceful = True
    code = run.main(["stop"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 0
    assert fake.kills == [(5151, False), (5151, True)]


def test_stop_dry_run_kills_nothing(tmp_path, capsys):
    paths = make_tree(tmp_path)
    started = datetime.now(timezone.utc)
    write_record(paths, pid=5151, started=started.isoformat(timespec="seconds"))
    fake = FakeOS([proc(5151, paths=paths, created=started.timestamp() - 1)])
    code = run.main(["stop", "--dry-run"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 0
    assert fake.kills == []
    assert paths.pid_file.exists()


def test_stop_clears_record_when_pid_already_gone(tmp_path, capsys):
    paths = make_tree(tmp_path)
    write_record(paths, pid=5151)
    fake = FakeOS([])
    code = run.main(["stop"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 0
    assert fake.kills == []
    assert not paths.pid_file.exists()


def test_stop_without_record_is_an_error_and_kills_nothing(tmp_path, capsys):
    paths = make_tree(tmp_path)
    fake = FakeOS([proc(3316, paths=paths)])
    code = run.main(["stop"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 1
    assert fake.kills == []


def test_stop_never_matches_by_name(tmp_path):
    """Stop uses the recorded PID only; a second dosbox-x.exe with another PID survives."""
    paths = make_tree(tmp_path)
    started = datetime.now(timezone.utc)
    write_record(paths, pid=5151, started=started.isoformat(timespec="seconds"))
    fake = FakeOS([proc(3316, paths=paths, created=started.timestamp() - 1)])
    code = run.main(["stop"], paths=paths, lister=fake.lister, killer=fake.killer,
                    sleep=no_sleep, clock=fake_clock())
    assert code == 0  # recorded PID 5151 is absent, so the record is cleared
    assert fake.kills == []
    assert [p.pid for p in fake.table] == [3316]


# ---------------------------------------------------------------- parser unit checks

def test_parse_autoexec_mounts_reads_overlay_flag_and_quoted_paths(tmp_path):
    text = good_conf(tmp_path)
    mounts = run.parse_autoexec_mounts(text)
    assert [(m.letter, m.overlay) for m in mounts] == [("C", False), ("C", True)]
    assert mounts[0].path == RETAIL


# ---------------------------------------------------------------- headless default is unchanged

def test_headless_default_argv_and_env_are_unchanged(tmp_path):
    paths = make_tree(tmp_path)
    argv = run.build_argv(paths)
    assert "sdl output=gamelink" in argv and "sdl gamelink master=true" in argv
    assert "-noconsole" in argv and "-fastlaunch" in argv and "-nopromptfolder" in argv
    assert run.build_env_overrides() == {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}


def test_plan_no_longer_tells_the_user_to_press_f9(tmp_path, capsys):
    paths = make_tree(tmp_path)
    run.main(["plan"], paths=paths, lister=lambda: [])
    out = capsys.readouterr().out
    assert "press F9" not in out
    assert "por_dosbox_ui.py" in out


# ---------------------------------------------------------------- visible mode

def test_visible_argv_keeps_master_drops_output_gamelink_and_noconsole(tmp_path):
    paths = make_tree(tmp_path)
    argv = run.build_argv(paths, visible=True)
    assert argv[0] == str(paths.exe)
    assert argv[1:3] == ["-conf", str(paths.conf)]
    assert "sdl gamelink master=true" in argv
    assert "sdl output=gamelink" not in argv
    assert "-noconsole" not in argv
    assert "-fastlaunch" in argv and "-nopromptfolder" in argv


def test_visible_env_has_no_sdl_dummy_drivers():
    assert run.build_env_overrides(visible=True) == {}


def test_plan_visible_prints_mode_and_no_dummy_env(tmp_path, capsys):
    paths = make_tree(tmp_path)
    code = run.main(["plan", "--visible"], paths=paths, lister=lambda: [])
    out = capsys.readouterr().out
    assert code == 0
    assert "visible window" in out
    assert "env (added):  (none)" in out
    assert "SDL_VIDEODRIVER" not in out
    assert '-set "sdl output=gamelink"' not in out


def test_start_visible_passes_visible_flag_and_clean_env(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder(pid=4343)
    code = run.main(["start", "--visible"], paths=paths, lister=lambda: [], launcher=rec.launch)
    assert code == 0
    assert rec.visible_flags == [True]
    _, argv, env, cwd, _ = rec.calls[0]
    assert env == dict(os.environ)  # no overrides added for the visible child
    assert "sdl output=gamelink" not in argv
    record = json.loads(paths.pid_file.read_text(encoding="utf-8"))
    assert record["pid"] == 4343
    assert record["command"] == argv


def test_start_headless_does_not_pass_visible_flag(tmp_path):
    paths = make_tree(tmp_path)
    rec = Recorder()
    assert run.main(["start"], paths=paths, lister=lambda: [], launcher=rec.launch) == 0
    assert rec.visible_flags == [False]


def test_start_visible_still_refuses_another_dosbox(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder()
    code = run.main(["start", "--visible"], paths=paths, lister=lambda: [proc(22556)],
                    launcher=rec.launch)
    assert code == 2
    assert "PID 22556" in capsys.readouterr().err
    assert rec.calls == []
    assert not paths.pid_file.exists()


def test_start_visible_still_refuses_writable_retail_mount(tmp_path, capsys):
    conf = f'[autoexec]\nmount c "{RETAIL}"\nc:\nexit\n'
    paths = make_tree(tmp_path, conf_text=conf)
    rec = Recorder()
    assert run.main(["start", "--visible"], paths=paths, lister=lambda: [], launcher=rec.launch) == 2
    assert "retail mount protected" in capsys.readouterr().err
    assert rec.calls == []


def test_start_visible_still_refuses_existing_run_record(tmp_path, capsys):
    paths = make_tree(tmp_path)
    write_record(paths, pid=7)
    rec = Recorder()
    assert run.main(["start", "--visible"], paths=paths, lister=lambda: [], launcher=rec.launch) == 2
    assert rec.calls == []


def test_start_visible_dry_run_launches_nothing(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder()
    code = run.main(["start", "--visible", "--dry-run"], paths=paths, lister=lambda: [],
                    launcher=rec.launch)
    out = capsys.readouterr().out
    assert code == 0
    assert rec.calls == []
    assert not paths.pid_file.exists()
    assert "visible window" in out and "dry-run" in out


def test_start_process_returns_checks_and_no_record_when_refused(tmp_path):
    paths = make_tree(tmp_path)
    rec = Recorder()
    checks, record = run.start_process(paths, lambda: [proc(3316)], rec.launch, visible=True)
    assert record is None
    assert any(not c.ok and c.name == "no other dosbox-x process" for c in checks)
    assert rec.calls == []


def test_start_process_writes_record_and_returns_log(tmp_path):
    paths = make_tree(tmp_path)
    rec = Recorder(pid=5050)
    checks, record = run.start_process(paths, lambda: [], rec.launch, visible=True)
    assert record["pid"] == 5050
    assert set(record) == {"pid", "command", "log", "started"}
    assert Path(record["log"]).parent == paths.run_dir
    assert json.loads(paths.pid_file.read_text(encoding="utf-8"))["pid"] == 5050
    assert all(c.ok for c in checks)


def test_exe_identity_check_accepts_only_exact_image(tmp_path):
    paths = make_tree(tmp_path)
    assert run.exe_identity_check(proc(1, paths=paths), paths).ok
    assert not run.exe_identity_check(proc(1, path=r"C:\x\dosbox-x.exe"), paths).ok
    assert not run.exe_identity_check(proc(1, name="other.exe", paths=paths), paths).ok
    assert not run.exe_identity_check(proc(1, path=None), paths).ok


def test_launch_detached_visible_uses_show_noactivate_and_hidden_uses_sw_hide(tmp_path, monkeypatch):
    """Popen and STARTUPINFO are faked here; this test starts nothing."""
    seen = []

    class FakeStartup:
        def __init__(self):
            self.dwFlags = 0
            self.wShowWindow = None

    class FakeProc:
        pid = 777

    def fake_popen(argv, **kwargs):
        seen.append(kwargs)
        return FakeProc()

    monkeypatch.setattr(subprocess, "Popen", fake_popen)
    monkeypatch.setattr(subprocess, "STARTUPINFO", FakeStartup, raising=False)
    monkeypatch.setattr(subprocess, "STARTF_USESHOWWINDOW", 1, raising=False)
    monkeypatch.setenv(run.DESKTOP_OPT_IN_ENV, "1")
    log = tmp_path / "run" / "x.log"
    assert run.launch_detached(["x"], {}, tmp_path, log, visible=True) == 777
    assert run.launch_detached(["x"], {}, tmp_path, log) == 777
    assert seen[0]["startupinfo"].wShowWindow == run.SW_SHOWNOACTIVATE == 4
    assert seen[1]["startupinfo"].wShowWindow == run.SW_HIDE == 0

def test_launch_detached_puts_visible_window_off_screen(tmp_path, monkeypatch):
    """2026-12-05: visible windows on the user's screen coincided with frozen apps; place them off-screen."""
    seen = []

    class FakeProc:
        pid = 5

    monkeypatch.setattr(subprocess, "Popen", lambda argv, **k: seen.append(argv) or FakeProc())
    monkeypatch.setattr(run, "offscreen_position", lambda: (2760, 0))
    monkeypatch.delenv(run.DESKTOP_OPT_IN_ENV, raising=False)
    run.launch_detached(["x"], {}, tmp_path, tmp_path / "a.log", visible=True)
    run.launch_detached(["x"], {}, tmp_path, tmp_path / "b.log")
    monkeypatch.setenv(run.DESKTOP_OPT_IN_ENV, "1")
    run.launch_detached(["x"], {}, tmp_path, tmp_path / "c.log", visible=True)
    assert seen[0] == ["x", "-set", "sdl windowposition=2760,0"]
    assert seen[1] == ["x"]          # hidden: unchanged
    assert seen[2] == ["x"]          # user opted in to watch: DOSBox-X places it


def test_offscreen_position_is_past_every_monitor():
    m = {76: -1920, 77: -200, 78: 4480, 79: 1640}
    assert run.offscreen_position(m.get) == (-1920 + 4480 + run.OFFSCREEN_MARGIN, -200)



# ---------------------------------------------------------------- --dos-files-log

def set_values(argv):
    return [argv[i + 1] for i, arg in enumerate(argv[:-1]) if arg == "-set"]


def without_set_pairs(argv):
    out, skip = [], False
    for arg in argv:
        if skip:
            skip = False
            continue
        if arg == "-set":
            skip = True
            continue
        out.append(arg)
    return out


def test_dos_files_log_options_are_the_probe_log_keys(tmp_path):
    log = tmp_path / "data" / "work" / "dos.log"
    assert run.dos_files_log_options(log) == (f"log logfile={log}", "log files=normal",
                                              "log fileio=true")


def test_build_argv_adds_dos_log_as_set_options_in_both_modes(tmp_path):
    paths = make_tree(tmp_path)
    log = paths.work_root / "por" / "dos.log"
    for visible in (False, True):
        argv = run.build_argv(paths, visible, log)
        base = run.build_argv(paths, visible)
        assert set_values(argv) == set_values(base) + [f"log logfile={log}", "log files=normal",
                                                       "log fileio=true"]
        assert without_set_pairs(argv) == without_set_pairs(base)
        last_set = max(i for i, arg in enumerate(argv) if arg == "-set")
        assert last_set < argv.index("-fastlaunch")


def test_build_argv_without_dos_log_is_unchanged(tmp_path):
    paths = make_tree(tmp_path)
    for visible in (False, True):
        argv = run.build_argv(paths, visible)
        assert not any(arg.startswith("log ") for arg in argv)
        assert run.build_argv(paths, visible, None) == argv


def test_dos_log_check_passes_for_a_new_file_under_data_work(tmp_path):
    paths = make_tree(tmp_path)
    (check,) = run.check_dos_files_log(paths.work_root / "por-survey" / "dos.log", paths)
    assert check.ok


def test_dos_log_check_is_absent_when_not_asked(tmp_path):
    paths = make_tree(tmp_path)
    assert run.check_dos_files_log(None, paths) == []
    assert not any(c.name == "dos files log path" for c in run.start_checks(paths, []))
    assert any(c.name == "dos files log path"
               for c in run.start_checks(paths, [], paths.work_root / "n" / "d.log"))


def test_dos_log_check_refuses_a_path_outside_data_work(tmp_path):
    paths = make_tree(tmp_path)
    (check,) = run.check_dos_files_log(tmp_path / "elsewhere" / "dos.log", paths)
    assert not check.ok and "not a file under" in check.detail


def test_dos_log_check_refuses_the_work_root_itself(tmp_path):
    paths = make_tree(tmp_path)
    (check,) = run.check_dos_files_log(paths.work_root, paths)
    assert not check.ok


def test_dos_log_check_refuses_a_dotdot_escape_out_of_data_work(tmp_path):
    paths = make_tree(tmp_path)
    escape = Path(str(paths.work_root) + os.sep + ".." + os.sep + ".." + os.sep + "x.log")
    (check,) = run.check_dos_files_log(escape, paths)
    assert not check.ok and "not a file under" in check.detail


def test_dos_log_check_refuses_whitespace_relative_paths_and_existing_files(tmp_path):
    paths = make_tree(tmp_path)
    (spaced,) = run.check_dos_files_log(paths.work_root / "my logs" / "dos.log", paths)
    assert not spaced.ok and "whitespace" in spaced.detail
    (relative,) = run.check_dos_files_log(Path("data/work/dos.log"), paths)
    assert not relative.ok and "not absolute" in relative.detail
    existing = paths.work_root / "dos.log"
    existing.write_bytes(b"earlier")
    (taken,) = run.check_dos_files_log(existing, paths)
    assert not taken.ok and "already exists" in taken.detail


def test_plan_with_dos_log_prints_the_options_passes_and_writes_nothing(tmp_path, capsys):
    paths = make_tree(tmp_path)
    log = paths.work_root / "por" / "dos.log"
    code = run.main(["plan", "--visible", "--dos-files-log", str(log)], paths=paths,
                    lister=lambda: [])
    out = capsys.readouterr().out
    assert code == 0
    assert f"dos files log: {log}" in out
    assert f"log logfile={log}" in out
    assert "[PASS] dos files log path" in out
    assert not log.parent.exists()


def test_plan_refuses_a_dos_log_outside_data_work(tmp_path, capsys):
    paths = make_tree(tmp_path)
    code = run.main(["plan", "--dos-files-log", str(tmp_path / "x.log")], paths=paths,
                    lister=lambda: [])
    assert code == 2
    assert "[FAIL] dos files log path" in capsys.readouterr().out


def test_relative_dos_log_path_is_made_absolute_then_guarded(tmp_path, monkeypatch, capsys):
    paths = make_tree(tmp_path)
    monkeypatch.chdir(tmp_path)
    code = run.main(["plan", "--dos-files-log", "data/work/por/dos.log"], paths=paths,
                    lister=lambda: [])
    assert code == 0
    assert str(tmp_path / "data" / "work" / "por" / "dos.log") in capsys.readouterr().out


def test_dotdot_dos_log_path_is_refused_after_normalising(tmp_path, monkeypatch, capsys):
    paths = make_tree(tmp_path)
    monkeypatch.chdir(tmp_path)
    code = run.main(["plan", "--dos-files-log", "data/work/../../x.log"], paths=paths,
                    lister=lambda: [])
    assert code == 2


def test_start_visible_with_dos_log_records_it_and_passes_the_options(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder()
    log = paths.work_root / "por" / "dos.log"
    code = run.main(["start", "--visible", "--dos-files-log", str(log)], paths=paths,
                    lister=lambda: [], launcher=rec.launch)
    assert code == 0
    _, argv, env, _, _ = rec.calls[0]
    assert set_values(argv)[-3:] == [f"log logfile={log}", "log files=normal", "log fileio=true"]
    assert run.build_env_overrides(True) == {}  # visible: no SDL dummy environment added
    assert rec.visible_flags == [True]
    record = json.loads(paths.pid_file.read_text(encoding="utf-8"))
    assert record["dos_files_log"] == str(log)
    assert log.parent.is_dir() and not log.exists()  # the directory is made; the file is DOSBox-X's


def test_start_headless_with_dos_log_keeps_headless_options(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder()
    log = paths.work_root / "por" / "dos.log"
    code = run.main(["start", "--dos-files-log", str(log)], paths=paths, lister=lambda: [],
                    launcher=rec.launch)
    assert code == 0
    _, argv, env, _, _ = rec.calls[0]
    assert "sdl output=gamelink" in set_values(argv)
    assert f"log logfile={log}" in set_values(argv)
    assert env.get("SDL_VIDEODRIVER") == "dummy" and env.get("SDL_AUDIODRIVER") == "dummy"
    assert rec.visible_flags == [False]


def test_start_with_dos_log_refuses_an_existing_file_and_launches_nothing(tmp_path, capsys):
    paths = make_tree(tmp_path)
    log = paths.work_root / "por" / "dos.log"
    log.parent.mkdir(parents=True)
    log.write_bytes(b"earlier evidence")
    rec = Recorder()
    code = run.main(["start", "--visible", "--dos-files-log", str(log)], paths=paths,
                    lister=lambda: [], launcher=rec.launch)
    assert code == 2
    assert rec.calls == []
    assert log.read_bytes() == b"earlier evidence"
    assert not paths.pid_file.exists()


def test_start_dry_run_with_dos_log_launches_nothing_and_creates_nothing(tmp_path, capsys):
    paths = make_tree(tmp_path)
    rec = Recorder()
    log = paths.work_root / "por" / "dos.log"
    code = run.main(["start", "--dry-run", "--visible", "--dos-files-log", str(log)], paths=paths,
                    lister=lambda: [], launcher=rec.launch)
    assert code == 0
    assert rec.calls == []
    assert not paths.pid_file.exists() and not log.parent.exists()


def test_start_process_default_signature_is_unchanged_for_the_capture_tool(tmp_path):
    paths = make_tree(tmp_path)
    rec = Recorder()
    checks, record = run.start_process(paths, lambda: [], rec.launch, visible=True)
    assert record is not None and "dos_files_log" not in record
    assert not any(c.name == "dos files log path" for c in checks)
