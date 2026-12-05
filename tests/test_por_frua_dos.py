"""Tests for tools/por_frua_dos.py (DOS FRUA runner: work area, conf, guarded start/stop).

Everything here is synthetic. A temporary "retail" install, a temporary data folder and a
temporary DOSBox-X folder (with a fake exe) are built per test. Process listing, launching and
killing are injected fakes, and an autouse fixture makes any real subprocess call fail. The real
G:\\ install is never read, and the real data/work/dosbox-x run record is never touched: main()
receives dbx_dir and data_root overrides in every test.
"""
import json
import os
import subprocess
import sys
import time
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_dosbox_run as run  # noqa: E402
import por_dosbox_ui as ui  # noqa: E402
import por_frua_dos as frua  # noqa: E402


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

    def launch(self, argv, env, cwd, log_path, visible=False):
        self.calls.append({"argv": list(argv), "env": dict(env), "cwd": Path(cwd),
                           "log": Path(log_path), "visible": visible})
        return self.pid


class FakeOS:
    """Process table. The killer removes the PID; the lister returns a copy."""

    def __init__(self, processes):
        self.table = list(processes)
        self.kills = []

    def lister(self):
        return list(self.table)

    def killer(self, pid, force):
        self.kills.append((pid, force))
        self.table = [p for p in self.table if p.pid != pid]
        return 0


def _no_clock_wait(*_):
    return None


def _tick():
    return 0.0


def _boom(*_a, **_k):
    raise AssertionError("must not be called")


@pytest.fixture
def tree(tmp_path):
    """Temporary install, design, data root and DOSBox-X folder. Nothing real."""
    install = tmp_path / "install"
    (install / "START.BAT").parent.mkdir(parents=True)
    (install / "START.BAT").write_bytes(b"echo off\r\nckit SB220 SI7 RB330\r\nexit\r\n")
    (install / "CKIT.EXE").write_bytes(b"MZ-ckit")
    (install / "UAHELP.TXT").write_bytes(b"help")
    (install / "ART").mkdir()
    (install / "ART" / "PIC001.ART").write_bytes(b"art")
    (install / "DISK1").mkdir()
    (install / "DISK1" / "CKIT.CFG").write_bytes(b"cfg")
    (install / "HEIRS.DSN").mkdir()
    (install / "HEIRS.DSN" / "GAME001.DAT").write_bytes(b"heirs")
    (install / "TUTORIAL.DSN").mkdir()
    (install / "TUTORIAL.DSN" / "GAME001.DAT").write_bytes(b"tut")
    # GOG extras and the DOSBox folder: all must be excluded.
    (install / "DOSBOX").mkdir()
    (install / "DOSBOX" / "DOSBox.exe").write_bytes(b"dosbox")
    (install / "__support").mkdir()
    (install / "__support" / "x.dat").write_bytes(b"x")
    (install / "cloud_saves").mkdir()
    (install / "Manual.pdf").write_bytes(b"pdf")
    (install / "goggame-1.hashdb").write_bytes(b"h")
    (install / "goggame-galaxyFileList.ini").write_bytes(b"g")
    (install / "gog.ico").write_bytes(b"i")
    (install / "unins000.dat").write_bytes(b"u")
    (install / "dosbox_ua.conf").write_bytes(b"[sdl]\r\n")
    (install / "Launch Unlimited Adventures.lnk").write_bytes(b"lnk")

    design = tmp_path / "design" / "POR2B20.DSN"
    design.mkdir(parents=True)
    (design / "GAME001.DAT").write_bytes(b"design-game")
    (design / "GEO002.DAT").write_bytes(b"design-geo")

    data = tmp_path / "repo" / "data"
    data.mkdir(parents=True)
    dbx = tmp_path / "dbx"
    dbx.mkdir()
    (dbx / "dosbox-x.exe").write_bytes(b"MZ-fake")
    work = data / "work" / "frua-dos"
    return {"tmp": tmp_path, "install": install, "design": design, "data": data,
            "dbx": dbx, "work": work}


def _args(tree, *extra, out=None):
    """--install is accepted only by plan and prepare; start, stop, screenshot and keys take
    --out alone."""
    argv = [*extra, "--out", str(out or tree["work"])]
    if extra[0] in ("plan", "prepare"):
        argv += ["--install", str(tree["install"])]
    return argv


def _prepare(tree, *, replace=False):
    argv = ["prepare", "--design", str(tree["design"])] + (["--replace"] if replace else [])
    return frua.main(_args(tree, *argv), dbx_dir=tree["dbx"], data_root=tree["data"],
                     lister=lambda: [], launcher=Recorder().launch)


def _paths(tree):
    return frua.FruaPaths(dbx_dir=tree["dbx"], data_root=tree["data"],
                          retail_root=str(tree["install"]), work_dir=tree["work"])


def _exe_process(tree, pid=4242, created=None):
    return run.Process(pid=pid, name="dosbox-x.exe", path=str(tree["dbx"] / "dosbox-x.exe"),
                       created_epoch=time.time() - 1 if created is None else created)


# ---------------------------------------------------------------- plan

def test_plan_writes_nothing_and_lists_no_processes(tree, capsys):
    rc = frua.main(_args(tree, "plan", "--design", str(tree["design"])),
                   dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=_boom, launcher=_boom, killer=_boom)
    out = capsys.readouterr().out
    assert rc == 0
    assert not tree["work"].exists()
    assert "nothing written, no process listed or started" in out
    assert "start checks" in out and "NOT run by plan" in out
    assert "mount c" in out


def test_plan_refuses_without_design_without_failing_loudly(tree, capsys):
    rc = frua.main(_args(tree, "plan"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=_boom, launcher=_boom)
    assert rc == 2
    assert "prepare needs --design" in capsys.readouterr().out


# ---------------------------------------------------------------- copy scope

def test_scan_excludes_dosbox_and_gog_extras(tree):
    plan = frua.scan_install(tree["install"])
    rels = {rel for rel, _ in plan.files}
    assert "START.BAT" in rels and "CKIT.EXE" in rels
    assert "ART/PIC001.ART" in rels and "HEIRS.DSN/GAME001.DAT" in rels
    excluded = dict(plan.excluded)
    for name in ("DOSBOX/", "__support/", "cloud_saves/", "Manual.pdf", "goggame-1.hashdb",
                 "goggame-galaxyFileList.ini", "gog.ico", "unins000.dat", "dosbox_ua.conf",
                 "Launch Unlimited Adventures.lnk"):
        assert name in excluded, name
    assert not any(rel.startswith("DOSBOX") for rel in rels)


def test_scan_keeps_unknown_root_file(tree):
    (tree["install"] / "EXTRA.TXT").write_bytes(b"keep me")
    rels = {rel for rel, _ in frua.scan_install(tree["install"]).files}
    assert "EXTRA.TXT" in rels


def test_scan_reports_total_bytes(tree):
    plan = frua.scan_install(tree["install"])
    assert plan.total_bytes == sum(size for _, size in plan.files)
    assert plan.total_bytes > 0


# ---------------------------------------------------------------- prepare

def test_prepare_builds_work_copy_and_leaves_install_alone(tree, capsys):
    before = {p.relative_to(tree["install"]).as_posix(): p.read_bytes()
              for p in tree["install"].rglob("*") if p.is_file()}
    rc = _prepare(tree)
    assert rc == 0
    game = tree["work"] / "game"
    assert (game / "START.BAT").is_file()
    assert (game / "POR2B20.DSN" / "GEO002.DAT").read_bytes() == b"design-geo"
    assert not (game / "DOSBOX").exists()
    assert not (game / "Manual.pdf").exists()
    marker = json.loads((tree["work"] / frua.MARKER_NAME).read_text(encoding="utf-8"))
    assert marker["kind"] == frua.MARKER_KIND and marker["status"] == "ready"
    assert marker["design_files"] == 2
    after = {p.relative_to(tree["install"]).as_posix(): p.read_bytes()
             for p in tree["install"].rglob("*") if p.is_file()}
    assert after == before, "the install folder must not change"


def test_prepare_reports_size_that_matches_scan(tree, capsys):
    _prepare(tree)
    out = capsys.readouterr().out
    assert str(frua.scan_install(tree["install"]).total_bytes) in out.replace(",", "")


def test_conf_mounts_only_the_work_copy_and_runs_start_bat(tree):
    _prepare(tree)
    text = (tree["work"] / frua.CONF_NAME).read_text(encoding="utf-8")
    mounts = run.parse_autoexec_mounts(text)
    assert len(mounts) == 1
    assert mounts[0].letter == "C" and not mounts[0].overlay
    assert Path(mounts[0].path) == tree["work"] / "game"
    assert frua.autoexec_lines(text) == [
        "@echo off", f'mount c "{tree["work"] / "game"}"', "c:", "START.BAT"]
    assert str(tree["install"]).lower() not in text.lower()
    assert "output=surface" in text and "gamelink" not in text.lower()


def test_prepare_refuses_work_dir_outside_data(tree, capsys):
    outside = tree["tmp"] / "elsewhere" / "frua-dos"
    rc = frua.main(_args(tree, "prepare", "--design", str(tree["design"]), out=outside),
                   dbx_dir=tree["dbx"], data_root=tree["data"], lister=_boom)
    assert rc == 2
    assert not outside.exists()
    assert "work dir under the data folder" in capsys.readouterr().err


def test_prepare_refuses_work_dir_inside_install(tree, capsys):
    data = tree["install"] / "data"
    work = data / "work" / "frua-dos"
    rc = frua.main(_args(tree, "prepare", "--design", str(tree["design"]), out=work),
                   dbx_dir=tree["dbx"], data_root=data, lister=_boom)
    assert rc == 2
    assert not work.exists()
    assert "retail folder" in capsys.readouterr().err


def test_prepare_refuses_non_empty_target_without_replace(tree, capsys):
    assert _prepare(tree) == 0
    marker_before = (tree["work"] / frua.MARKER_NAME).read_bytes()
    rc = _prepare(tree)
    assert rc == 2
    assert "pass --replace" in capsys.readouterr().err
    assert (tree["work"] / frua.MARKER_NAME).read_bytes() == marker_before


def test_replace_refuses_folder_without_our_marker(tree, capsys):
    tree["work"].mkdir(parents=True)
    keep = tree["work"] / "keep.txt"
    keep.write_text("not ours", encoding="utf-8")
    rc = _prepare(tree, replace=True)
    assert rc == 2
    assert keep.read_text(encoding="utf-8") == "not ours"
    assert "refusing to delete" in capsys.readouterr().err


def test_replace_rebuilds_only_our_work_area(tree):
    assert _prepare(tree) == 0
    stray = tree["work"] / "game" / "STRAY.TMP"
    stray.write_bytes(b"left over")
    sibling = tree["data"] / "work" / "other-run.txt"
    sibling.write_text("another tool's data", encoding="utf-8")
    assert _prepare(tree, replace=True) == 0
    # ADAPTED: this asserted the old rmtree behaviour (stray deleted). Unknown files now stay.
    assert stray.read_bytes() == b"left over"
    assert sibling.read_text(encoding="utf-8") == "another tool's data"
    assert (tree["work"] / "game" / "POR2B20.DSN" / "GAME001.DAT").is_file()


@pytest.mark.parametrize("name, ok", [
    ("POR2B20.DSN", True),
    ("TOOLONGNAME.DSN", False),   # base name over 8 characters
    ("POR.DAT", False),           # not a .DSN folder
    ("BAD NAME.DSN", False),      # space is not 8.3
])
def test_design_name_must_be_8_3_dsn(tree, name, ok):
    design = tree["tmp"] / "designs" / name
    design.mkdir(parents=True)
    (design / "GAME001.DAT").write_bytes(b"x")
    checks = frua.design_checks(design, tree["install"])
    name_check = [c for c in checks if c.name == "design name is 8.3 NAME.DSN"][0]
    assert name_check.ok is ok


def test_design_clashing_with_base_game_is_refused(tree):
    design = tree["tmp"] / "designs" / "HEIRS.DSN"
    design.mkdir(parents=True)
    (design / "GAME001.DAT").write_bytes(b"x")
    checks = frua.design_checks(design, tree["install"])
    clash = [c for c in checks if c.name.startswith("design name does not clash")][0]
    assert clash.ok is False


def test_design_with_subfolder_or_long_file_is_refused(tree):
    design = tree["tmp"] / "designs" / "NESTED.DSN"
    (design / "SUB").mkdir(parents=True)
    (design / "LONGFILENAME.DAT").write_bytes(b"x")
    flat = [c for c in frua.design_checks(design, tree["install"])
            if c.name == "design is flat 8.3 files"][0]
    assert flat.ok is False


# ---------------------------------------------------------------- start

def test_start_launches_once_with_work_conf_and_writes_record(tree):
    assert _prepare(tree) == 0
    rec = Recorder()
    rc = frua.main(_args(tree, "start"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=lambda: [], launcher=rec.launch)
    assert rc == 0
    assert len(rec.calls) == 1
    call = rec.calls[0]
    argv = call["argv"]
    assert argv[0] == str(tree["dbx"] / "dosbox-x.exe")
    assert argv[1:3] == ["-conf", str(tree["work"] / frua.CONF_NAME)]
    sets = [argv[i + 1] for i, a in enumerate(argv) if a == "-set"]
    assert sets == ["sdl output=gamelink", "sdl gamelink master=true"]
    assert "-noconsole" in argv and call["visible"] is False
    assert call["env"].get("SDL_VIDEODRIVER") == "dummy"
    record = json.loads((tree["dbx"] / "run" / "pid.json").read_text(encoding="utf-8"))
    assert record["pid"] == 4242
    assert Path(record["conf"]) == tree["work"] / frua.CONF_NAME


def test_visible_start_has_no_sdl_dummy_and_no_noconsole(tree):
    assert _prepare(tree) == 0
    rec = Recorder()
    rc = frua.main(_args(tree, "start", "--visible"), dbx_dir=tree["dbx"],
                   data_root=tree["data"], lister=lambda: [], launcher=rec.launch)
    assert rc == 0
    call = rec.calls[0]
    assert call["visible"] is True
    assert "-noconsole" not in call["argv"]
    assert call["env"].get("SDL_VIDEODRIVER") != "dummy"


def test_start_refuses_when_another_dosbox_is_running(tree, capsys):
    assert _prepare(tree) == 0
    rec = Recorder()
    other = run.Process(pid=7, name="DOSBox-X.exe", path=r"C:\other\dosbox-x.exe",
                        created_epoch=None)
    rc = frua.main(_args(tree, "start"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=lambda: [other], launcher=rec.launch)
    assert rc == 2
    assert rec.calls == []
    assert "no other dosbox-x process" in capsys.readouterr().err


def test_start_refuses_existing_run_record(tree):
    assert _prepare(tree) == 0
    (tree["dbx"] / "run").mkdir()
    (tree["dbx"] / "run" / "pid.json").write_text("{}", encoding="utf-8")
    rec = Recorder()
    rc = frua.main(_args(tree, "start"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=lambda: [], launcher=rec.launch)
    assert rc == 2 and rec.calls == []


def test_start_refuses_without_our_marker(tree):
    assert _prepare(tree) == 0
    (tree["work"] / frua.MARKER_NAME).unlink()
    rec = Recorder()
    rc = frua.main(_args(tree, "start"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=lambda: [], launcher=rec.launch)
    assert rc == 2 and rec.calls == []


def test_start_refuses_a_conf_with_an_extra_autoexec_line(tree):
    assert _prepare(tree) == 0
    conf = tree["work"] / frua.CONF_NAME
    conf.write_bytes(conf.read_bytes() + b"ECHO ANSWER\r\n")
    rec = Recorder()
    rc = frua.main(_args(tree, "start"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=lambda: [], launcher=rec.launch)
    assert rc == 2 and rec.calls == []


def test_start_dry_run_launches_nothing(tree):
    assert _prepare(tree) == 0
    rec = Recorder()
    rc = frua.main(_args(tree, "start", "--dry-run"), dbx_dir=tree["dbx"],
                   data_root=tree["data"], lister=lambda: [], launcher=rec.launch)
    assert rc == 0 and rec.calls == []
    assert not (tree["dbx"] / "run" / "pid.json").exists()


def test_start_never_sends_keys(tree, monkeypatch):
    """The tool types nothing on its own: start, dry-run and prepare never reach the key path."""
    assert _prepare(tree) == 0
    monkeypatch.setattr(ui, "main", _boom)
    rec = Recorder()
    rc = frua.main(_args(tree, "start"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=lambda: [], launcher=rec.launch)
    assert rc == 0


# ---------------------------------------------------------------- stop

def test_stop_stops_only_the_pid_it_started(tree):
    assert _prepare(tree) == 0
    rec = Recorder(pid=4242)
    assert frua.main(_args(tree, "start"), dbx_dir=tree["dbx"], data_root=tree["data"],
                     lister=lambda: [], launcher=rec.launch) == 0
    fake = FakeOS([_exe_process(tree, pid=4242), _exe_process(tree, pid=9999)])
    rc = frua.main(_args(tree, "stop"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=fake.lister, killer=fake.killer, sleep=_no_clock_wait, clock=_tick)
    assert rc == 0
    assert fake.kills == [(4242, False)]
    assert [p.pid for p in fake.table] == [9999]
    assert not (tree["dbx"] / "run" / "pid.json").exists()


def test_stop_refuses_a_record_written_for_another_harness(tree, capsys):
    assert _prepare(tree) == 0
    (tree["dbx"] / "run").mkdir()
    (tree["dbx"] / "run" / "pid.json").write_text(json.dumps(
        {"pid": 4242, "started": "2026-11-25T08:00:00+00:00",
         "command": ["dosbox-x.exe", "-conf", "pool-dosboxx.conf"]}), encoding="utf-8")
    fake = FakeOS([_exe_process(tree, pid=4242)])
    rc = frua.main(_args(tree, "stop"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=fake.lister, killer=fake.killer, sleep=_no_clock_wait, clock=_tick)
    assert rc == 2
    assert fake.kills == []
    assert "not ours" in capsys.readouterr().err


def test_stop_with_no_record_exits_1(tree):
    assert _prepare(tree) == 0
    fake = FakeOS([])
    rc = frua.main(_args(tree, "stop"), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=fake.lister, killer=fake.killer, sleep=_no_clock_wait, clock=_tick)
    assert rc == 1 and fake.kills == []


# ---------------------------------------------------------------- screenshot and keys

def _record_ui(monkeypatch):
    calls = []

    def fake_main(argv, *, paths=None, lister=None, **_kw):
        calls.append(list(argv))
        return 0
    monkeypatch.setattr(ui, "main", fake_main)
    return calls


def _write_our_record(tree, pid=4242):
    (tree["dbx"] / "run").mkdir(parents=True, exist_ok=True)
    (tree["dbx"] / "run" / "pid.json").write_text(json.dumps(
        {"pid": pid, "started": "2026-11-25T08:00:00+00:00",
         "command": ["x"], "conf": str(tree["work"] / frua.CONF_NAME)}), encoding="utf-8")


def test_screenshot_forwards_our_pid_to_the_ui_driver(tree, monkeypatch):
    assert _prepare(tree) == 0
    _write_our_record(tree)
    calls = _record_ui(monkeypatch)
    out = tree["tmp"] / "shot.png"
    rc = frua.main(["screenshot", str(out), "--out", str(tree["work"])],
                   dbx_dir=tree["dbx"], data_root=tree["data"], lister=lambda: [])
    assert rc == 0
    assert calls == [["--pid", "4242", "window-shot", str(out)]]


def test_screenshot_refuses_non_png_and_foreign_record(tree, monkeypatch, capsys):
    assert _prepare(tree) == 0
    calls = _record_ui(monkeypatch)
    assert frua.main(["screenshot", str(tree["tmp"] / "shot.bmp"), "--out", str(tree["work"])],
                     dbx_dir=tree["dbx"], data_root=tree["data"], lister=lambda: []) == 2
    assert frua.main(["screenshot", str(tree["tmp"] / "shot.png"), "--out", str(tree["work"])],
                     dbx_dir=tree["dbx"], data_root=tree["data"], lister=lambda: []) == 1
    assert calls == []


def test_keys_forward_only_what_was_given(tree, monkeypatch):
    assert _prepare(tree) == 0
    _write_our_record(tree)
    calls = _record_ui(monkeypatch)
    rc = frua.main(["keys", "enter", "left", "--out", str(tree["work"])],
                   dbx_dir=tree["dbx"], data_root=tree["data"], lister=lambda: [])
    assert rc == 0
    argv = calls[0]
    assert argv[:4] == ["--pid", "4242", "key", "enter"]
    assert "left" in argv
    assert "--allow-host-hotkeys" not in argv


def test_keys_host_hotkeys_only_on_explicit_flag(tree, monkeypatch):
    assert _prepare(tree) == 0
    _write_our_record(tree)
    calls = _record_ui(monkeypatch)
    frua.main(["keys", "f11", "--allow-host-hotkeys", "--out", str(tree["work"])],
              dbx_dir=tree["dbx"], data_root=tree["data"], lister=lambda: [])
    assert "--allow-host-hotkeys" in calls[0]


def test_keys_refuse_a_record_that_is_not_ours(tree, monkeypatch):
    assert _prepare(tree) == 0
    (tree["dbx"] / "run").mkdir()
    (tree["dbx"] / "run" / "pid.json").write_text(json.dumps(
        {"pid": 4242, "started": "2026-11-25T08:00:00+00:00", "command": ["x"]}),
        encoding="utf-8")
    calls = _record_ui(monkeypatch)
    rc = frua.main(["keys", "enter", "--out", str(tree["work"])],
                   dbx_dir=tree["dbx"], data_root=tree["data"], lister=lambda: [])
    assert rc == 2 and calls == []


def _record_gamelink(monkeypatch):
    calls = []

    def fake_main(argv=None):
        calls.append(list(argv))
        return 0
    monkeypatch.setattr(frua.gl, "main", fake_main)
    return calls


def _write_headless_record(tree, pid=4242):
    _write_our_record(tree, pid)
    path = tree["dbx"] / "run" / "pid.json"
    record = json.loads(path.read_text(encoding="utf-8"))
    record["visible"] = False
    path.write_text(json.dumps(record), encoding="utf-8")


def test_headless_screenshot_and_keys_go_through_gamelink(tree, monkeypatch):
    assert _prepare(tree) == 0
    _write_headless_record(tree)
    gl_calls = _record_gamelink(monkeypatch)
    ui_calls = _record_ui(monkeypatch)
    out = tree["tmp"] / "shot.png"
    assert frua.main(["screenshot", str(out), "--out", str(tree["work"])],
                     dbx_dir=tree["dbx"], data_root=tree["data"], lister=lambda: []) == 0
    assert frua.main(["keys", "t", "enter", "--hold-ms", "100", "--pace-ms", "250",
                      "--out", str(tree["work"])],
                     dbx_dir=tree["dbx"], data_root=tree["data"], lister=lambda: []) == 0
    assert ui_calls == []
    assert gl_calls == [["--pid", "4242", "screenshot", str(out)],
                        ["--pid", "4242", "press", "t", "enter", "--hold", "0.1", "--pace", "0.25"]]


# ---------------------------------------------------------------- argv and guards

def test_build_argv_is_conf_plus_startup_flags_only(tree):
    paths = _paths(tree)
    argv = frua.build_argv(paths, visible=True)
    assert argv == [str(tree["dbx"] / "dosbox-x.exe"), "-conf", str(paths.conf),
                    "-fastlaunch", "-nopromptfolder"]


def test_owned_record_requires_matching_conf(tree):
    paths = _paths(tree)
    _write_our_record(tree)
    assert frua.owned_record(paths)["pid"] == 4242
    other = frua.FruaPaths(dbx_dir=tree["dbx"], data_root=tree["data"],
                           work_dir=tree["tmp"] / "data" / "work" / "elsewhere")
    with pytest.raises(frua.Refused):
        frua.owned_record(other)


def test_work_dir_checks_refuse_retail_roots(tree):
    paths = frua.FruaPaths(dbx_dir=tree["dbx"], data_root=tree["data"],
                           retail_root=str(tree["install"]),
                           work_dir=tree["install"] / "x")
    failed = {c.name for c in run.failed(frua.work_dir_checks(paths))}
    assert "work dir not inside or around a retail folder" in failed


def test_scan_of_a_clean_tree_copies_files_without_refusal(tree):
    assert frua.scan_install(tree["install"]).files


def test_save_states_go_to_a_sibling_folder_that_replace_keeps(tmp_path):
    work = tmp_path / "data" / "work" / "frua-dos"
    state = frua.state_dir_for(work)
    assert state.parent == work.parent and state.name == "frua-dos-state"
    text = frua.render_conf(work / frua.GAME_DIR_NAME)
    assert "working directory option=custom" in text
    assert f"working directory default={state}" in text
    assert "saveslot=1" in text


# ---------------------------------------------------------------- audio (silent by default)
#
# DOSBox-X [mixer] nosound: "Enable silent mode, sound is still emulated though." [midi]
# mididevice=none: no MIDI output. Both are emulation-neutral: the same devices stay in the conf
# (sbtype=sb16, pcspeaker=true, mpu401=intelligent), so the game still detects them. Only the
# host output changes. `--audio on` writes the old values.

def _conf_lines(text):
    return text.replace("\r\n", "\n").splitlines()


def test_conf_is_silent_by_default_and_keeps_every_device(tmp_path):
    lines = _conf_lines(frua.render_conf(tmp_path / "game"))
    assert "nosound=true" in lines
    assert "mididevice=none" in lines
    assert "nosound=false" not in lines and "mididevice=default" not in lines
    for kept in ("sbtype=sb16", "pcspeaker=true", "mpu401=intelligent", "disney=true", "oplmode=auto"):
        assert kept in lines


def test_audio_on_restores_the_old_sound_values(tmp_path):
    lines = _conf_lines(frua.render_conf(tmp_path / "game", audio="on"))
    assert "nosound=false" in lines
    assert "mididevice=default" in lines
    assert "nosound=true" not in lines and "mididevice=none" not in lines


def test_audio_modes_differ_only_in_the_two_audio_lines(tmp_path):
    game = tmp_path / "game"
    mute = _conf_lines(frua.render_conf(game))
    on = _conf_lines(frua.render_conf(game, audio="on"))
    assert len(mute) == len(on)
    differ = [(m, o) for m, o in zip(mute, on) if m != o]
    assert differ == [("nosound=true", "nosound=false"), ("mididevice=none", "mididevice=default")]
    assert frua.render_conf(game) == frua.render_conf(game, audio="mute")


def test_render_conf_refuses_an_unknown_audio_mode(tmp_path):
    with pytest.raises(ValueError):
        frua.render_conf(tmp_path / "game", audio="loud")


def test_prepare_writes_the_silent_conf_by_default(tree):
    assert _prepare(tree) == 0
    lines = _conf_lines(_paths(tree).conf.read_text(encoding="utf-8"))
    assert "nosound=true" in lines and "mididevice=none" in lines


def test_prepare_audio_on_writes_the_old_conf(tree):
    argv = ["prepare", "--design", str(tree["design"]), "--audio", "on"]
    rc = frua.main(_args(tree, *argv), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=lambda: [], launcher=Recorder().launch)
    assert rc == 0
    lines = _conf_lines(_paths(tree).conf.read_text(encoding="utf-8"))
    assert "nosound=false" in lines and "mididevice=default" in lines


def test_prepare_refuses_an_unknown_audio_value(tree):
    argv = _args(tree, "prepare", "--design", str(tree["design"]), "--audio", "loud")
    with pytest.raises(SystemExit):
        frua.main(argv, dbx_dir=tree["dbx"], data_root=tree["data"],
                  lister=lambda: [], launcher=Recorder().launch)
    assert not _paths(tree).conf.exists()


def test_plan_shows_the_conf_for_the_chosen_audio_mode(tree, capsys):
    rc = frua.main(_args(tree, "plan", "--design", str(tree["design"]), "--audio", "on"),
                   dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=_boom, launcher=_boom, killer=_boom)
    out = capsys.readouterr().out
    assert rc == 0
    assert "nosound=false" in out and "mididevice=default" in out
    assert not tree["work"].exists()


# ---------------------------------------------------------------- SAVE folders (observed in one live run)
#
# One live run: the placed design had no SAVE\ folder, and Add Character showed PLEASE INSERT SAVE
# DISK until one was created by hand. The cause is NOT confirmed. These tests pin what this tool
# does about it: an empty SAVE\ per design folder, no retail SAVE\ content, and --replace keeps
# SAVE\ contents of the work copy.

def _prepare_design(tree, design, *, replace=False):
    argv = ["prepare", "--design", str(design)] + (["--replace"] if replace else [])
    return frua.main(_args(tree, *argv), dbx_dir=tree["dbx"], data_root=tree["data"],
                     lister=lambda: [], launcher=Recorder().launch)


def _add_retail_saves(tree):
    """Retail-style save files under HEIRS.DSN\\SAVE. They must never be copied."""
    saves = tree["install"] / "HEIRS.DSN" / "SAVE"
    saves.mkdir()
    (saves / "SAVGAMA.CSV").write_bytes(b"retail save csv")
    (saves / "VAULTA.DAT").write_bytes(b"retail vault")


def test_prepare_creates_an_empty_save_folder_in_every_design_folder(tree):
    assert _prepare(tree) == 0
    game = tree["work"] / "game"
    for name in ("HEIRS.DSN", "TUTORIAL.DSN", "POR2B20.DSN"):
        save = game / name / "SAVE"
        assert save.is_dir(), name
        assert list(save.iterdir()) == [], name
    marker = json.loads((tree["work"] / frua.MARKER_NAME).read_text(encoding="utf-8"))
    assert marker["save_folders"] == ["HEIRS.DSN", "POR2B20.DSN", "TUTORIAL.DSN"]


def test_retail_save_content_is_never_copied(tree):
    _add_retail_saves(tree)
    assert _prepare(tree) == 0
    work_names = {p.name.upper() for p in tree["work"].rglob("*") if p.is_file()}
    assert "SAVGAMA.CSV" not in work_names and "VAULTA.DAT" not in work_names
    assert (tree["work"] / "game" / "HEIRS.DSN" / "SAVE").is_dir()
    assert list((tree["work"] / "game" / "HEIRS.DSN" / "SAVE").iterdir()) == []
    plan = frua.scan_install(tree["install"])
    assert not any("SAVE/" in rel for rel, _ in plan.files)
    assert dict(plan.excluded)["HEIRS.DSN/SAVE/"] == "retail save folder: never copied"


def test_replace_keeps_files_inside_save(tree):
    assert _prepare(tree) == 0
    save = tree["work"] / "game" / "POR2B20.DSN" / "SAVE"
    (save / "TESTA.CCH").write_bytes(b"character A")
    (save / "TESTB.CCH").write_bytes(b"character B")
    (save / "nested").mkdir()
    (save / "nested" / "NOTE.TXT").write_bytes(b"kept too")
    stray = tree["work"] / "game" / "STRAY.TMP"
    stray.write_bytes(b"not ours to keep")

    assert _prepare(tree, replace=True) == 0

    # ADAPTED: --replace used to rmtree the whole work area, so this stray file was deleted. An
    # unknown file is not one prepare wrote, so it is kept in place now.
    assert stray.read_bytes() == b"not ours to keep"
    new_save = tree["work"] / "game" / "POR2B20.DSN" / "SAVE"
    assert (new_save / "TESTA.CCH").read_bytes() == b"character A"
    assert (new_save / "TESTB.CCH").read_bytes() == b"character B"
    assert (new_save / "nested" / "NOTE.TXT").read_bytes() == b"kept too"
    assert not (tree["data"] / "work" / "frua-dos-saves").exists(), "nothing left aside"


def test_replace_keeps_save_of_a_design_that_is_no_longer_placed(tree, capsys):
    assert _prepare(tree) == 0
    capsys.readouterr()  # drop the first prepare's report
    (tree["work"] / "game" / "POR2B20.DSN" / "SAVE" / "TESTA.CCH").write_bytes(b"A")
    other = tree["tmp"] / "design" / "ALTDESGN.DSN"
    other.mkdir()
    (other / "GAME001.DAT").write_bytes(b"alt")

    assert _prepare_design(tree, other, replace=True) == 0

    kept = tree["data"] / "work" / "frua-dos-saves" / "POR2B20.DSN" / "SAVE" / "TESTA.CCH"
    assert kept.read_bytes() == b"A", "the save is moved aside, not deleted"
    assert not (tree["work"] / "game" / "POR2B20.DSN").exists()
    out = capsys.readouterr().out
    report = json.loads(out[: out.rindex("}") + 1])
    assert report["saves_still_kept_aside"] == [str(kept.parent)]
    assert report["saves_restored"] == ["HEIRS.DSN", "TUTORIAL.DSN"]


def test_replace_refuses_when_a_kept_save_would_be_overwritten(tree, capsys):
    assert _prepare(tree) == 0
    (tree["work"] / "game" / "POR2B20.DSN" / "SAVE" / "NEW.CCH").write_bytes(b"new")
    kept_save = tree["data"] / "work" / "frua-dos-saves" / "POR2B20.DSN" / "SAVE"
    kept_save.mkdir(parents=True)
    (kept_save / "OLD.CCH").write_bytes(b"old")

    rc = _prepare(tree, replace=True)

    assert rc == 2
    assert "kept SAVE folders do not clash" in capsys.readouterr().err
    assert (tree["work"] / "game" / "POR2B20.DSN" / "SAVE" / "NEW.CCH").read_bytes() == b"new"
    assert (kept_save / "OLD.CCH").read_bytes() == b"old"


def test_plan_mentions_save_folders_and_writes_nothing(tree, capsys):
    _add_retail_saves(tree)
    assert _prepare(tree) == 0
    save = tree["work"] / "game" / "POR2B20.DSN" / "SAVE"
    (save / "TESTA.CCH").write_bytes(b"keep")
    before = sorted(p.relative_to(tree["data"]).as_posix() for p in tree["data"].rglob("*"))

    rc = frua.main(_args(tree, "plan", "--design", str(tree["design"]), "--replace"),
                   dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=_boom, launcher=_boom, killer=_boom)

    out = capsys.readouterr().out
    assert rc == 0
    assert "empty SAVE" in out and "POR2B20.DSN" in out and "HEIRS.DSN" in out
    assert "never copied" in out and "never deleted" in out
    assert "HEIRS.DSN/SAVE/" in out
    after = sorted(p.relative_to(tree["data"]).as_posix() for p in tree["data"].rglob("*"))
    assert after == before, "plan must not move, create or delete anything"
    assert (save / "TESTA.CCH").read_bytes() == b"keep"


# ---------------------------------------------------------------- replace: owned set only

def _snapshot(root: Path):
    """Every file (bytes) and folder under root, relative posix. For 'nothing written' checks."""
    files = {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file()}
    dirs = {p.relative_to(root).as_posix() for p in root.rglob("*") if p.is_dir()}
    return files, dirs


def _replace_plan_argv(tree):
    return _args(tree, "plan", "--design", str(tree["design"]), "--replace")


def test_replace_keeps_unknown_files_and_folders(tree):
    assert _prepare(tree) == 0
    work = tree["work"]
    unknown = {
        work / "shots" / "t3-boot.png": b"evidence png",
        work / "run.log": b"log",
        work / "game" / "cap.png": b"top of game",
        work / "game" / "NOTES" / "todo.txt": b"notes folder inside game",
        work / "game" / "ART" / "EVIDENCE.PNG": b"unknown file inside an owned folder",
    }
    for path, data in unknown.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    assert _prepare(tree, replace=True) == 0

    for path, data in unknown.items():
        assert path.read_bytes() == data, path
    assert (work / "game" / "ART" / "PIC001.ART").is_file(), "owned file rebuilt"


def test_replace_deletes_only_owned_and_rebuilds_them(tree):
    assert _prepare(tree) == 0
    game = tree["work"] / "game"
    (game / "START.BAT").write_bytes(b"edited by someone")       # owned: rebuilt from the install
    (game / "POR2B20.DSN" / "GEO002.DAT").write_bytes(b"edited")  # owned design file: rebuilt
    marker = json.loads((tree["work"] / frua.MARKER_NAME).read_text(encoding="utf-8"))
    assert "game/START.BAT" in marker["owned_files"]
    assert "game/POR2B20.DSN/GEO002.DAT" in marker["owned_files"]
    assert "game/POR2B20.DSN" in marker["owned_dirs"]

    assert _prepare(tree, replace=True) == 0

    assert (game / "START.BAT").read_bytes() == (tree["install"] / "START.BAT").read_bytes()
    assert (game / "POR2B20.DSN" / "GEO002.DAT").read_bytes() == b"design-geo"
    assert not (game / "DOSBOX").exists() and not (game / "Manual.pdf").exists()


def test_replace_moves_non_design_extras_out_of_design_folders(tree):
    assert _prepare(tree) == 0
    design_dir = tree["work"] / "game" / "POR2B20.DSN"
    (design_dir / "EXTRA.DAT").write_bytes(b"not from the design")
    (design_dir / "sub").mkdir()
    (design_dir / "sub" / "X.TXT").write_bytes(b"nested extra")
    (design_dir / "SAVE" / "TESTA.CCH").write_bytes(b"character")  # SAVE\ is never an extra

    assert _prepare(tree, replace=True) == 0

    extras = list(tree["work"].glob(frua.EXTRAS_PREFIX + "*"))
    assert len(extras) == 1, "one extras folder, next to the game copy"
    moved = extras[0] / "game" / "POR2B20.DSN"
    assert (moved / "EXTRA.DAT").read_bytes() == b"not from the design"
    assert (moved / "sub" / "X.TXT").read_bytes() == b"nested extra"
    assert not (tree["work"] / "game" / "POR2B20.DSN" / "EXTRA.DAT").exists()
    assert not (tree["work"] / "game" / "POR2B20.DSN" / "sub").exists()
    assert (tree["work"] / "game" / "POR2B20.DSN" / "SAVE" / "TESTA.CCH").read_bytes() == b"character"
    assert (tree["work"] / "game" / "POR2B20.DSN" / "GEO002.DAT").read_bytes() == b"design-geo"


def test_plan_lists_delete_keep_move_sets_and_writes_nothing(tree, capsys):
    assert _prepare(tree) == 0
    work = tree["work"]
    (work / "shots").mkdir()
    (work / "shots" / "t5-keys.png").write_bytes(b"png")
    (work / "game" / "POR2B20.DSN" / "SAVE" / "TESTA.CCH").write_bytes(b"save")
    (work / "game" / "POR2B20.DSN" / "EXTRA.DAT").write_bytes(b"extra")
    before = _snapshot(tree["data"])
    capsys.readouterr()

    rc = frua.main(_replace_plan_argv(tree), dbx_dir=tree["dbx"], data_root=tree["data"],
                   lister=_boom, launcher=_boom, killer=_boom)

    out = capsys.readouterr().out
    assert rc == 0
    assert _snapshot(tree["data"]) == before, "plan must not write, move or delete anything"
    assert "--replace plan" in out
    assert "DELETE (owned by prepare):" in out and "game/START.BAT" in out
    assert "game/POR2B20.DSN/GEO002.DAT" in out
    assert "KEEP SAVE contents (moved aside, then restored): 1 files" in out
    assert "game/POR2B20.DSN/SAVE/TESTA.CCH" in out
    assert "KEEP in place (unknown, not made by prepare): 1 files" in out
    assert "shots/t5-keys.png" in out
    assert "MOVE to " + str(work / "replaced-extras-<timestamp>") in out
    assert "game/POR2B20.DSN/EXTRA.DAT" in out


def test_plan_predicts_what_replace_does(tree):
    assert _prepare(tree) == 0
    work = tree["work"]
    (work / "shots").mkdir()
    (work / "shots" / "keep.png").write_bytes(b"png")
    (work / "game" / "POR2B20.DSN" / "EXTRA.DAT").write_bytes(b"extra")
    (work / "game" / "POR2B20.DSN" / "SAVE" / "TESTA.CCH").write_bytes(b"save")
    rp = frua.replace_plan(_paths(tree), tree["install"], tree["design"])
    owned_before = set(json.loads((work / frua.MARKER_NAME).read_text(encoding="utf-8"))["owned_files"])

    assert _prepare(tree, replace=True) == 0

    assert set(rp.delete_files) <= owned_before | set(frua.OWNED_TOP_FILES)
    assert "shots/keep.png" in rp.kept and (work / "shots" / "keep.png").read_bytes() == b"png"
    assert rp.extras == ("game/POR2B20.DSN/EXTRA.DAT",)
    assert rp.saves == ("game/POR2B20.DSN/SAVE/TESTA.CCH",)
    for rel in rp.delete_files:
        assert (work / rel).is_file(), "owned files are rebuilt, so the same path exists again"
    assert not any(e.startswith("game/") and "EXTRA" in e for e in rp.kept)


def test_legacy_marker_without_owned_lists_replaces_safely(tree):
    assert _prepare(tree) == 0
    marker_path = tree["work"] / frua.MARKER_NAME
    marker = json.loads(marker_path.read_text(encoding="utf-8"))
    del marker["owned_files"], marker["owned_dirs"]   # a work area from before the lists existed
    marker_path.write_text(json.dumps(marker), encoding="utf-8")
    (tree["work"] / "shots").mkdir()
    (tree["work"] / "shots" / "old.png").write_bytes(b"evidence")

    rp = frua.replace_plan(_paths(tree), tree["install"], tree["design"])
    assert rp.legacy is True
    assert _prepare(tree, replace=True) == 0

    assert (tree["work"] / "shots" / "old.png").read_bytes() == b"evidence"
    assert (tree["work"] / "game" / "START.BAT").is_file()
    assert (tree["work"] / "game" / "POR2B20.DSN" / "GEO002.DAT").is_file()


def test_screenshot_refuses_a_path_inside_game(tree, monkeypatch, capsys):
    assert _prepare(tree) == 0
    _write_our_record(tree)
    calls = _record_ui(monkeypatch)
    inside = tree["work"] / "game" / "shot.png"
    rc = frua.main(["screenshot", str(inside), "--out", str(tree["work"])],
                   dbx_dir=tree["dbx"], data_root=tree["data"], lister=lambda: [])
    assert rc == 2
    assert calls == [], "the UI driver must not be called"
    assert "frua-dos-shots" in capsys.readouterr().err
    assert not inside.exists()


def test_prepare_writes_start_dat_naming_the_design_in_dsn_format(tree, capsys, tmp_path):
    """prepare writes game/START.DAT for the design it places, in the record dsn.set_current writes, and
    owns it (so --replace and the restore semantics see it). Before this, START.DAT was a hand-written file."""
    import dsn
    assert _prepare(tree) == 0
    start = (tree["work"] / "game" / "START.DAT").read_bytes()
    assert len(start) == 35 and start[:11] == b"POR2B20.DSN" and start[11:] == b"\x00" * 24
    assert frua.start_dat_bytes("POR2B20.DSN") == start
    dsn.Design("POR2B20.DSN").set_current(tmp_path)
    assert (tmp_path / "start.dat").read_bytes() == start
    marker = json.loads((tree["work"] / frua.MARKER_NAME).read_text(encoding="utf-8"))
    assert "game/START.DAT" in marker["owned_files"]


def test_start_dat_refuses_a_name_that_does_not_fit():
    import pytest
    assert len(frua.start_dat_bytes("A" * 30 + ".DSN")) == 35
    with pytest.raises(ValueError):
        frua.start_dat_bytes("A" * 40 + ".DSN")
