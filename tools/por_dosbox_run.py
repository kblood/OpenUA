#!/usr/bin/env python3
"""OpenUA-local DOSBox-X launcher for the Pool of Radiance GameLink harness (Windows only).

Status: LAUNCHER, LIVE MECHANISM VERIFIED BY HAND (2026-11-19), THIS SCRIPT UNTESTED LIVE.
playable: false. The synthetic tests in tests/test_por_dosbox_run.py never start or stop a
process; they use injected fakes.

Subcommands
  plan [--visible]     Print the exact command line, environment, working directory, config
                       path, pid-file path and every pre-launch check. Launches nothing.
  start [--visible] [--dry-run]
                       Run the checks; refuse on any failure. Otherwise launch our dosbox-x.exe
                       with GameLink master enabled, then write
                       data/work/dosbox-x/run/pid.json = {pid, command, started}.
                       Default (headless): hidden, SDL dummy video/audio, output=gamelink.
                       --visible: a visible window (no SDL dummy env, no output=gamelink, no
                       -noconsole), so the Win32 menu and PrintWindow are available to
                       por_dosbox_ui.py. Output stays overlay, so no GameLink frames are published.
  stop [--dry-run]     Read pid.json, look up that exact PID, and stop it ONLY if its image is
                       our dosbox-x.exe and it was created no later than our recorded launch.
                       Never stops by name. Never stops any other PID.

  plan|start ... --dos-files-log PATH
                       Also log DOS file opens (DOSBox-X [log] files=normal, fileio=true,
                       logfile=PATH) to PATH, a NEW file under data/work with no whitespace.
                       Given as -set options, so it works in both modes. See the harness doc.

There is no startup state-load flag. A save state is loaded through the DOSBox-X Win32 menu
(Capture > Select save slot, Capture > Load state) by tools/por_dosbox_ui.py, after start.
See docs/por-runtime-harness.md.

Refusals (exit 2): another dosbox* process is running; the exe or conf is missing; pid.json
already exists; a retail-install mount is not protected by an overlay whose write directory
is under data/work; for stop, the PID's image or creation time does not match our record.

Exit codes: 0 success (or dry-run with all checks passing); 1 usage or environment error
(no pid.json, unreadable conf, process listing failed); 2 refused by a guard.

Provenance. The argument forms come from the GoldBox probe (tools/dosbox_x_debugbox_probe.ps1
in GoldBox, read-only): -conf, -fastlaunch, -nopromptfolder, the SDL_VIDEODRIVER=dummy and
SDL_AUDIODRIVER=dummy environment, and a hidden launch. The -set form and the [sdl] key
"gamelink master" are confirmed as strings in dosbox-x.exe; see the doc for the confidence of
each. Nothing title-specific is used except the retail root path, which is pinned below.
"""

from __future__ import annotations

import argparse
import json
import ntpath
import os
import re
import subprocess
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]
DBX_DIR = REPO_ROOT / "data" / "work" / "dosbox-x"
WORK_ROOT = REPO_ROOT / "data" / "work"

TOOL_VERSION = "por_dosbox_run/3"
EXE_NAME = "dosbox-x.exe"
RETAIL_ROOT = r"G:\Games\Pool of Radiance"
SET_OPTIONS = ("sdl output=gamelink", "sdl gamelink master=true")
# Visible mode keeps GameLink master but not output=gamelink (headless, no menu bar).
# output=surface (GDI): PrintWindow then captures the window even when other windows cover it; the
# default overlay output captured as black whenever the window was occluded (observed 2026-11-20).
VISIBLE_SET_OPTIONS = ("sdl output=surface", "sdl gamelink master=true")
SW_HIDE = 0
SW_SHOWNOACTIVATE = 4  # visible without taking focus
DESKTOP_OPT_IN_ENV = "OPENUA_DOS_ON_USER_DESKTOP"  # "1" = the user allowed a visible window


OFFSCREEN_MARGIN = 200   # px beyond the right edge of the virtual screen (all monitors)


class DesktopWindowRefused(RuntimeError):
    """Kept for callers that catch it; launch_detached now places visible windows off-screen
    instead of refusing them."""


def offscreen_position(metrics: Optional[Callable[[int], int]] = None) -> Tuple[int, int]:
    """(x, y) just past the right edge of the virtual screen (the union of all monitors).
    GetSystemMetrics 76..79 = SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN, SM_CXVIRTUALSCREEN,
    SM_CYVIRTUALSCREEN. Read-only call; `metrics` is injectable for tests."""
    if metrics is None:  # pragma: no cover - Win32 only
        import ctypes
        metrics = ctypes.windll.user32.GetSystemMetrics
    vx, vy, vw = metrics(76), metrics(77), metrics(78)
    return vx + vw + OFFSCREEN_MARGIN, vy
STOP_WAIT_SECONDS = 10.0
FORCE_WAIT_SECONDS = 5.0
CREATED_SLACK_SECONDS = 5.0


@dataclass(frozen=True)
class Paths:
    dbx_dir: Path = DBX_DIR
    work_root: Path = WORK_ROOT
    retail_root: str = RETAIL_ROOT

    @property
    def exe(self) -> Path:
        return self.dbx_dir / EXE_NAME

    @property
    def conf(self) -> Path:
        return self.dbx_dir / "pool-dosboxx.conf"

    @property
    def run_dir(self) -> Path:
        return self.dbx_dir / "run"

    @property
    def pid_file(self) -> Path:
        return self.run_dir / "pid.json"


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str


@dataclass(frozen=True)
class Process:
    pid: int
    name: str
    path: Optional[str]
    created_epoch: Optional[float]


@dataclass
class Mount:
    letter: str
    path: str
    overlay: bool
    line: int
    extra: List[str] = field(default_factory=list)


Lister = Callable[[], List[Process]]
Launcher = Callable[..., int]  # (argv, env, cwd, log_path, visible=False) -> pid
Killer = Callable[[int, bool], int]


# ---------------------------------------------------------------- argv and environment

def dos_files_log_options(log_path: Path) -> Tuple[str, ...]:
    """The DOSBox-X [log] keys the GoldBox probe writes into its generated conf (logfile, files,
    fileio), passed here as -set options. Keys verified in dosbox-x.reference.full.conf ([log],
    lines 109-191) and the binary; the FILES message "file open command %X file %s" is in the binary."""
    return (f"log logfile={log_path}", "log files=normal", "log fileio=true")


def build_argv(paths: Paths, visible: bool = False, dos_files_log: Optional[Path] = None) -> List[str]:
    """Command line. -conf first, then -set overrides, as in the GoldBox probe.

    Headless (default): output=gamelink plus master, -noconsole, -fastlaunch, -nopromptfolder.
    Visible: master only (output stays overlay), and no -noconsole, because it hides the debug
    logging console (Windows debug builds only), not the game window. -fastlaunch only skips the
    BIOS logo and banner; -nopromptfolder stops a folder prompt from blocking a visible window.
    dos_files_log, when given, adds the [log] FILES options (see dos_files_log_options).
    """
    argv = [str(paths.exe), "-conf", str(paths.conf)]
    for option in (VISIBLE_SET_OPTIONS if visible else SET_OPTIONS):
        argv += ["-set", option]
    if dos_files_log is not None:
        for option in dos_files_log_options(dos_files_log):
            argv += ["-set", option]
    if visible:
        argv += ["-fastlaunch", "-nopromptfolder"]
    else:
        argv += ["-noconsole", "-fastlaunch", "-nopromptfolder"]
    return argv


def build_env_overrides(visible: bool = False) -> Dict[str, str]:
    """Child-scoped environment. Headless: SDL dummy drivers. Visible: none.
    Applied to the child only, never os.environ."""
    if visible:
        return {}
    return {"SDL_VIDEODRIVER": "dummy", "SDL_AUDIODRIVER": "dummy"}


def child_env(overrides: Dict[str, str]) -> Dict[str, str]:
    env = dict(os.environ)
    env.update(overrides)
    return env


# ---------------------------------------------------------------- config parsing

_TOKEN = re.compile(r'"([^"]*)"|(\S+)')


def _tokens(line: str) -> List[str]:
    out: List[str] = []
    for match in _TOKEN.finditer(line):
        quoted, bare = match.group(1), match.group(2)
        out.append(quoted if quoted is not None else bare)
    return out


def _norm(path: str) -> str:
    return ntpath.normcase(ntpath.normpath(path.strip()))


def parse_autoexec_mounts(text: str) -> List[Mount]:
    """Mount commands inside [autoexec]. Comments (# or ;) and other sections are ignored."""
    mounts: List[Mount] = []
    section = None
    for number, raw in enumerate(text.splitlines(), start=1):
        line = raw.strip()
        if not line or line[0] in "#;":
            continue
        if line.startswith("["):
            section = line.strip("[]").strip().lower()
            continue
        if section != "autoexec":
            continue
        tokens = _tokens(line)
        if len(tokens) < 3 or tokens[0].lower() != "mount":
            continue
        letter = tokens[1].rstrip(":").upper()
        overlay = any(t.lower() == "-t" for t in tokens) and any(
            t.lower() == "overlay" for t in tokens)
        mounts.append(Mount(letter=letter, path=tokens[2], overlay=overlay, line=number,
                            extra=tokens[3:]))
    return mounts


def _under(path: str, root: Path) -> bool:
    target = ntpath.normcase(ntpath.normpath(path))
    base = ntpath.normcase(ntpath.normpath(str(root)))
    return target == base or target.startswith(base.rstrip("\\") + "\\")


def _resolve_write_dir(path: str, base_dir: Path) -> str:
    if ntpath.isabs(path):
        return ntpath.normpath(path)
    return ntpath.normpath(ntpath.join(str(base_dir), path))


def check_retail_protection(conf_text: str, paths: Paths) -> List[Check]:
    """Retail install must only be mounted through an overlay whose write dir is under data/work.

    Rules (all must hold):
      - every line of the conf that names the retail root is a mount line in [autoexec];
      - each non-overlay mount of the retail root is replaced by an overlay mount of the same
        drive letter, and that overlay's write directory lies under work_root;
      - no retail mount is left pending at the end of [autoexec].
    """
    retail = _norm(paths.retail_root)
    mounts = parse_autoexec_mounts(conf_text)
    violations: List[str] = []

    # Any retail mention that is not a mount line is a violation.
    mount_lines = {m.line for m in mounts}
    for number, raw in enumerate(conf_text.splitlines(), start=1):
        line = raw.strip()
        if not line or line[0] in "#;" or line.startswith("["):
            continue
        if retail in _norm(line) and number not in mount_lines:
            violations.append(f"line {number}: retail root referenced outside a mount command")

    pending: Dict[str, Mount] = {}
    for mount in mounts:
        is_retail = _norm(mount.path) == retail or _norm(mount.path).startswith(retail + "\\")
        if mount.overlay:
            base = pending.pop(mount.letter, None)
            if base is None:
                continue
            write_dir = _resolve_write_dir(mount.path, paths.dbx_dir)
            if not _under(write_dir, paths.work_root):
                violations.append(
                    f"line {mount.line}: overlay for retail drive {mount.letter} writes to "
                    f"{write_dir}, which is outside {paths.work_root}")
        elif is_retail:
            pending[mount.letter] = mount
        else:
            pending.pop(mount.letter, None)

    for letter, mount in sorted(pending.items()):
        violations.append(
            f"line {mount.line}: retail install mounted on {letter} without an overlay "
            f"(writable)")

    if not violations:
        return [Check("retail mount protected", True,
                      "every retail mount is under an overlay with write dir in data/work")]
    return [Check("retail mount protected", False, "; ".join(violations))]


def check_dos_files_log(log_path: Optional[Path], paths: Paths) -> List[Check]:
    """The DOS FILES log must be a NEW file under data/work, with no whitespace in its path.
    (The -set form is only documented for paths without spaces; an existing file is refused so
    that an earlier log is never appended to or truncated by accident.)"""
    if log_path is None:
        return []
    text = str(log_path)
    problems: List[str] = []
    if not (ntpath.isabs(text) or os.path.isabs(text)):
        problems.append("path is not absolute")
    if not _under(text, paths.work_root):
        problems.append(f"path is not a file under {paths.work_root}")
    if any(ch.isspace() for ch in text):
        problems.append("path contains whitespace")
    if log_path.exists():
        problems.append("file already exists; choose a new name")
    return [Check("dos files log path", not problems,
                  text if not problems else "; ".join(problems))]


# ---------------------------------------------------------------- process inspection

def is_dosbox_name(name: str) -> bool:
    return name.lower().startswith("dosbox")


def other_dosbox(processes: Sequence[Process], own_pid: Optional[int] = None) -> List[Process]:
    return [p for p in processes if is_dosbox_name(p.name) and p.pid != own_pid]


def _fmt_proc(p: Process) -> str:
    return f"PID {p.pid} {p.name} {p.path or '(path unknown)'}"


def start_checks(paths: Paths, processes: Sequence[Process],
                 dos_files_log: Optional[Path] = None) -> List[Check]:
    checks: List[Check] = []
    checks.append(Check("exe present", paths.exe.is_file(), str(paths.exe)))
    checks.append(Check("conf present", paths.conf.is_file(), str(paths.conf)))
    others = other_dosbox(processes)
    checks.append(Check(
        "no other dosbox-x process",
        not others,
        "none" if not others else "running: " + "; ".join(_fmt_proc(p) for p in others),
    ))
    checks.append(Check(
        "no existing run record",
        not paths.pid_file.exists(),
        str(paths.pid_file) if paths.pid_file.exists() else "none",
    ))
    if paths.conf.is_file():
        text = paths.conf.read_text(encoding="utf-8", errors="replace")
        checks.extend(check_retail_protection(text, paths))
    else:
        checks.append(Check("retail mount protected", False, "conf missing"))
    checks.extend(check_dos_files_log(dos_files_log, paths))
    return checks


def failed(checks: Sequence[Check]) -> List[Check]:
    return [c for c in checks if not c.ok]


def list_processes_windows() -> List[Process]:
    """All processes via Win32_Process. Fails closed: any error propagates."""
    script = (
        "Get-CimInstance Win32_Process | ForEach-Object { [pscustomobject]@{ "
        "pid = [int]$_.ProcessId; name = [string]$_.Name; path = $_.ExecutablePath; "
        "created_epoch = if ($_.CreationDate) { ([DateTimeOffset]$_.CreationDate)"
        ".ToUnixTimeMilliseconds() / 1000.0 } else { $null } } } | ConvertTo-Json -Compress"
    )
    done = subprocess.run(
        ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
        capture_output=True, text=True, timeout=120,
    )
    if done.returncode != 0:
        raise RuntimeError(f"process listing failed: {done.stderr.strip()[:300]}")
    out = done.stdout.strip()
    if not out:
        return []
    data = json.loads(out)
    if isinstance(data, dict):
        data = [data]
    return [Process(pid=int(d["pid"]), name=str(d["name"]), path=d.get("path"),
                    created_epoch=d.get("created_epoch")) for d in data]


def launch_detached(argv: List[str], env: Dict[str, str], cwd: Path, log_path: Path,
                    visible: bool = False) -> int:
    """Start dosbox-x.exe detached with no console. Returns the child PID; never waits.
    Hidden by default; visible shows the window without activating it (no focus steal).

    A visible window is placed OFF-SCREEN (beyond the right edge of every monitor, via
    `-set "sdl windowposition=X,Y"`), so it never covers or sits under the user's mouse. On
    2026-12-05 the user's other apps (Opera, Brave, the taskbar, Discord) stopped taking mouse
    clicks during visible runs placed on their screen (docs/dos-runs-desktop-safety.md). Only
    OPENUA_DOS_ON_USER_DESKTOP=1 (set when the user asks to watch) keeps DOSBox-X's own placement.
    PrintWindow still captures the off-screen window (output=surface), and keys go by PostMessage,
    so neither needs the window on screen or focused."""
    if visible and os.environ.get(DESKTOP_OPT_IN_ENV) != "1":
        argv = list(argv) + ["-set", "sdl windowposition=%d,%d" % offscreen_position()]
    detached_process = 0x00000008
    create_new_group = 0x00000200
    startup = subprocess.STARTUPINFO()
    startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startup.wShowWindow = SW_SHOWNOACTIVATE if visible else SW_HIDE
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with open(log_path, "ab") as log:
        proc = subprocess.Popen(
            argv, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL, stdout=log,
            stderr=subprocess.STDOUT, creationflags=detached_process | create_new_group,
            startupinfo=startup, close_fds=True,
        )
    return proc.pid


def kill_pid(pid: int, force: bool) -> int:
    """taskkill on one exact PID. No /T, so children are not touched. /F only on fallback."""
    cmd = ["taskkill", "/PID", str(pid)] + (["/F"] if force else [])
    return subprocess.run(cmd, capture_output=True, text=True, timeout=60).returncode


# ---------------------------------------------------------------- plan / start / stop

def render_plan(paths: Paths, argv: List[str], checks: Sequence[Check],
                visible: bool = False, dos_files_log: Optional[Path] = None) -> str:
    env = build_env_overrides(visible)
    lines = [
        "por_dosbox_run plan (nothing launched)",
        f"mode:         {'visible window' if visible else 'headless (hidden, SDL dummy)'}",
        f"exe:          {paths.exe}",
        f"working dir:  {paths.dbx_dir}",
        f"conf:         {paths.conf}",
        f"pid file:     {paths.pid_file}",
        "command:      " + subprocess.list2cmdline(argv),
        "env (added):  " + (" ".join(f"{k}={v}" for k, v in env.items()) or "(none)"),
        "dos files log: " + (str(dos_files_log) if dos_files_log is not None else "off"),
        "state load:   not a startup flag; after start, por_dosbox_ui.py load-state "
        "(Win32 menu) loads the slot (see docs/por-runtime-harness.md 1b)",
        "checks:",
    ]
    for c in checks:
        lines.append(f"  [{'PASS' if c.ok else 'FAIL'}] {c.name}: {c.detail}")
    return "\n".join(lines)


def cmd_plan(paths: Paths, lister: Lister, visible: bool = False,
             dos_files_log: Optional[Path] = None) -> int:
    checks = start_checks(paths, lister(), dos_files_log)
    argv = build_argv(paths, visible, dos_files_log)
    print(render_plan(paths, argv, checks, visible, dos_files_log))
    return 0 if not failed(checks) else 2


def start_process(paths: Paths, lister: Lister, launcher: Launcher,
                  visible: bool = False,
                  dos_files_log: Optional[Path] = None) -> tuple[List[Check], Optional[dict]]:
    """Run the start checks; if all pass, launch once and write pid.json.

    Returns (checks, record). record is {pid, command, started, log} on success (plus
    dos_files_log when it is on), None when a check failed. Shared by `start` and by
    tools/por_m1_capture.py (no shell-out).
    """
    argv = build_argv(paths, visible, dos_files_log)
    checks = start_checks(paths, lister(), dos_files_log)
    if failed(checks):
        return checks, None
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = paths.run_dir / f"dosbox-x-{stamp}.log"
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    env = child_env(build_env_overrides(visible))
    if dos_files_log is not None:
        dos_files_log.parent.mkdir(parents=True, exist_ok=True)
    if visible:
        pid = launcher(argv, env, paths.dbx_dir, log_path, visible=True)
    else:
        pid = launcher(argv, env, paths.dbx_dir, log_path)
    record = {"pid": pid, "command": argv, "started": started}
    if dos_files_log is not None:
        record["dos_files_log"] = str(dos_files_log)
    paths.run_dir.mkdir(parents=True, exist_ok=True)
    paths.pid_file.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return checks, {**record, "log": str(log_path)}


def cmd_start(paths: Paths, lister: Lister, launcher: Launcher, dry_run: bool,
              visible: bool = False, dos_files_log: Optional[Path] = None) -> int:
    argv = build_argv(paths, visible, dos_files_log)
    if dry_run:
        checks = start_checks(paths, lister(), dos_files_log)
        if failed(checks):
            for c in failed(checks):
                print(f"refused: {c.name}: {c.detail}", file=sys.stderr)
            return 2
        print(render_plan(paths, argv, checks, visible, dos_files_log))
        print("dry-run: not launched, no pid.json written")
        return 0
    checks, record = start_process(paths, lister, launcher, visible, dos_files_log)
    if record is None:
        for c in failed(checks):
            print(f"refused: {c.name}: {c.detail}", file=sys.stderr)
        return 2
    print(json.dumps(record, indent=2))
    return 0


def _started_epoch(record: dict) -> float:
    return datetime.fromisoformat(str(record["started"])).timestamp()


def exe_identity_check(proc: Process, paths: Paths) -> Check:
    """True only for our dosbox-x.exe: exact image name and full path (case-insensitive)."""
    exe_ok = (proc.name.lower() == EXE_NAME
              and proc.path is not None
              and ntpath.normcase(proc.path) == ntpath.normcase(str(paths.exe)))
    return Check("image is our dosbox-x.exe", exe_ok,
                 f"{proc.name} at {proc.path or '(unknown)'}")


def stop_checks(record: dict, proc: Process, paths: Paths) -> List[Check]:
    created_ok = (proc.created_epoch is not None
                  and proc.created_epoch <= _started_epoch(record) + CREATED_SLACK_SECONDS)
    return [
        exe_identity_check(proc, paths),
        Check("created no later than our launch", created_ok,
              f"created_epoch={proc.created_epoch} started={record.get('started')}"),
    ]


def cmd_stop(paths: Paths, lister: Lister, killer: Killer, dry_run: bool,
             sleep: Callable[[float], None] = time.sleep,
             clock: Callable[[], float] = time.monotonic) -> int:
    if not paths.pid_file.is_file():
        print(f"no run record at {paths.pid_file}; nothing to stop", file=sys.stderr)
        return 1
    record = json.loads(paths.pid_file.read_text(encoding="utf-8"))
    pid = int(record["pid"])
    match = [p for p in lister() if p.pid == pid]
    if not match:
        print(f"PID {pid} is not running; clearing run record")
        if not dry_run:
            paths.pid_file.unlink()
        return 0
    proc = match[0]
    checks = stop_checks(record, proc, paths)
    if failed(checks):
        for c in failed(checks):
            print(f"refused to stop PID {pid}: {c.name}: {c.detail}", file=sys.stderr)
        return 2
    if dry_run:
        print(f"dry-run: would stop exactly PID {pid} ({proc.name}); nothing stopped")
        return 0

    killer(pid, False)
    if _wait_gone(pid, lister, sleep, clock, STOP_WAIT_SECONDS):
        paths.pid_file.unlink()
        print(f"stopped PID {pid}")
        return 0
    killer(pid, True)
    if _wait_gone(pid, lister, sleep, clock, FORCE_WAIT_SECONDS):
        paths.pid_file.unlink()
        print(f"stopped PID {pid} (forced)")
        return 0
    print(f"PID {pid} still running after forced stop; record kept", file=sys.stderr)
    return 1


def _wait_gone(pid: int, lister: Lister, sleep: Callable[[float], None],
               clock: Callable[[], float], budget: float) -> bool:
    deadline = clock() + budget
    while True:
        if not any(p.pid == pid for p in lister()):
            return True
        if clock() >= deadline:
            return False
        sleep(0.5)


# ---------------------------------------------------------------- CLI

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="print the launch plan and checks; launches nothing")
    plan.add_argument("--visible", action="store_true",
                      help="plan a visible window (no SDL dummy, no output=gamelink)")
    plan.add_argument("--dos-files-log", metavar="PATH", default=None,
                      help="log DOS file opens to PATH (new file under data/work)")
    start = sub.add_parser("start", help="launch with GameLink master, after checks")
    start.add_argument("--dry-run", action="store_true")
    start.add_argument("--visible", action="store_true",
                       help="visible window, no SDL dummy env, no output=gamelink")
    start.add_argument("--dos-files-log", metavar="PATH", default=None,
                       help="log DOS file opens to PATH (new file under data/work)")
    stop = sub.add_parser("stop", help="stop only the PID in pid.json, after checks")
    stop.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None, *, paths: Optional[Paths] = None,
         lister: Optional[Lister] = None, launcher: Optional[Launcher] = None,
         killer: Optional[Killer] = None, sleep: Callable[[float], None] = time.sleep,
         clock: Callable[[], float] = time.monotonic) -> int:
    args = build_parser().parse_args(argv)
    paths = paths or Paths()
    lister = lister or list_processes_windows
    launcher = launcher or launch_detached
    killer = killer or kill_pid
    dos_log = None
    if getattr(args, "dos_files_log", None):
        dos_log = Path(os.path.abspath(args.dos_files_log))  # normalised before the guard
    try:
        if args.command == "plan":
            return cmd_plan(paths, lister, visible=args.visible, dos_files_log=dos_log)
        if args.command == "start":
            return cmd_start(paths, lister, launcher, args.dry_run, visible=args.visible,
                             dos_files_log=dos_log)
        if args.command == "stop":
            return cmd_stop(paths, lister, killer, args.dry_run, sleep=sleep, clock=clock)
    except (RuntimeError, OSError, ValueError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
