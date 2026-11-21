#!/usr/bin/env python3
"""M1 gate: start DOSBox-X visibly, load a user-made save state, capture window and guest RAM.

Status: M1 CAPTURE SCRIPT, UNTESTED LIVE. playable: false. The mechanism (GameLink master in a
visible window, Win32 menu load, PrintWindow capture) was verified by hand on 2026-11-19; this
end-to-end script has only synthetic tests. The orchestrator runs it live. Nothing here claims
a successful capture until the orchestrator has looked at window.png.

Sequence (every step reuses an existing tool; nothing is shelled out blindly):
  1. Preflight (por_dosbox_run.start_checks): no other dosbox* process, exe and conf present,
     no existing pid.json, retail mount protected. Refuses (exit 2) otherwise.
  2. --state-file only: back up the existing save/<slot>.sav with a timestamp suffix (verified
     copy), then copy the state file over it. Refuses if the backup cannot be made and verified.
  3. Start visible with GameLink master (por_dosbox_run.start_process, visible=True). Writes
     data/work/dosbox-x/run/pid.json for our PID.
  4. Wait until GameLink answers status for exactly our PID (por_gamelink, guarded).
  5. Wait for the DOSBox-X menu bar, then load-state (por_dosbox_ui: select slot, post Load
     state, poll captures for a change).
  6. Write DIR/window.png (the last capture; written in both outcomes, for inspection).
     If the image changed, also write DIR/ram-1mib.bin (guest RAM 0..1 MiB) and
     DIR/vga-a0000-64k.bin (guest RAM 0xA0000..0xAFFFF).
  7. Always: stop ONLY the PID recorded in pid.json (por_dosbox_run.cmd_stop), even on error.
  8. Always (once started or refused past preflight): DIR/capture.json with pids, hashes,
     timestamps, tool versions, the slot-file sha256, and an honest "loaded" flag.

Usage
  python tools/por_m1_capture.py --out DIR [--slot N] [--state-file PATH] [--dry-run]

Exit codes: 0 loaded and captured; 1 error (including a stop that failed); 2 refused (preflight,
an existing output file, a bad state file, a guard); 3 the state was started but the image did
not change (capture.json says loaded=false; do not treat it as a loaded state).

Safety. Never stops by name. Never sends the Ctrl+F9 quit key. The retail install is read-only
(enforced by por_dosbox_run's conf checks). The save slot is only written when --state-file is
given, and then only after the backup is verified.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, List, Optional, Sequence

import por_dosbox_run as run
import por_dosbox_ui as ui
import por_gamelink as gl

TOOL_VERSION = "por_m1_capture/1"
SLOT_MIN, SLOT_MAX = ui.SLOT_MIN, ui.SLOT_MAX
RAM_DUMP_LENGTH = 0x100000
VGA_START = 0xA0000
VGA_LENGTH = 0x10000
GAMELINK_WAIT_SECONDS = 60.0
WINDOW_WAIT_SECONDS = 60.0
LOAD_TIMEOUT_SECONDS = 20.0
POLL_SECONDS = 1.0
OUTPUT_FILES = ("window.png", "ram-1mib.bin", "vga-a0000-64k.bin", "capture.json")


class M1Refused(RuntimeError):
    """Refused before or during the run by a guard (exit 2)."""


class M1Error(RuntimeError):
    """A failure in the run (exit 1)."""


@dataclass
class Deps:
    """Everything that touches the OS. Tests replace each field with a fake."""
    paths: run.Paths
    lister: Callable[[], List[run.Process]]
    launcher: Callable[..., int]
    killer: Callable[[int, bool], int]
    win32: Any
    link_factory: Callable[[int, float], Any]  # (pid, timeout) -> GameLink-like object
    sleep: Callable[[float], None]
    clock: Callable[[], float]
    now: Callable[[], datetime]


def default_deps() -> Deps:
    return Deps(
        paths=run.Paths(),
        lister=run.list_processes_windows,
        launcher=run.launch_detached,
        killer=run.kill_pid,
        win32=ui.Win32(),
        link_factory=lambda pid, timeout: gl.GameLink(timeout, guard=gl.ProcessGuard(pid)),
        sleep=time.sleep,
        clock=time.monotonic,
        now=lambda: datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def save_dir(paths: run.Paths) -> Path:
    """DOSBox-X writes slot saves under the pinned working directory (work/save)."""
    return paths.dbx_dir / "work" / "save"


def slot_file(paths: run.Paths, slot: int) -> Path:
    return save_dir(paths) / f"{slot}.sav"


def backup_path(dest: Path, stamp: str) -> Path:
    return dest.with_name(f"{dest.name}.bak-{stamp}")


def output_problems(out_dir: Path) -> List[str]:
    """Refuse to overwrite evidence: any existing capture output is a problem."""
    return [f"{out_dir / name} already exists" for name in OUTPUT_FILES if (out_dir / name).exists()]


def state_source_problems(source: Optional[Path], dest: Path) -> List[str]:
    if source is None:
        return []
    problems = []
    if not source.is_file():
        problems.append(f"state file {source} is not a file")
    elif source.stat().st_size == 0:
        problems.append(f"state file {source} is empty")
    if source.exists() and dest.exists() and source.resolve() == dest.resolve():
        problems.append("state file is the slot file itself; nothing to copy")
    return problems


def apply_state_copy(source: Path, dest: Path, stamp: str) -> dict:
    """Back up dest (verified), then copy source over it (verified). Never overwrites unbacked."""
    backup: Optional[Path] = None
    backup_sha: Optional[str] = None
    if dest.exists():
        backup = backup_path(dest, stamp)
        if backup.exists():
            raise M1Refused(f"backup {backup} already exists; refusing to overwrite {dest}")
        shutil.copy2(dest, backup)
        backup_sha = sha256_file(backup)
        if backup_sha != sha256_file(dest):
            raise M1Refused(f"backup of {dest} did not verify; slot file not overwritten")
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(source, dest)
    source_sha = sha256_file(source)
    if sha256_file(dest) != source_sha:
        raise M1Refused(f"copy to {dest} did not verify")
    return {"source": str(source), "source_sha256": source_sha, "slot_file": str(dest),
            "backup": str(backup) if backup else None, "backup_sha256": backup_sha}


def render_plan(out_dir: Path, slot: int, state_source: Optional[Path], deps: Deps,
                checks: Sequence[run.Check], stamp: str) -> str:
    dest = slot_file(deps.paths, slot)
    lines = [
        "por_m1_capture plan (nothing started, nothing written)",
        f"out dir:      {out_dir}",
        f"slot:         {slot}",
        f"slot file:    {dest}",
    ]
    if state_source is None:
        lines.append("state copy:   none (the slot file is used as it is)")
    else:
        backup = backup_path(dest, stamp) if dest.exists() else None
        lines.append(f"state copy:   {state_source} -> {dest}")
        lines.append("backup first: " + (str(backup) if backup else "not needed (no existing slot file)"))
    argv = run.build_argv(deps.paths, visible=True)
    lines.append("launch (visible): " + subprocess.list2cmdline(argv))
    lines.append("env (added):    (none; visible mode)")
    lines.append("steps: GameLink status -> wait for menu -> select slot -> Load state -> "
                 "window.png -> RAM dumps if changed -> stop our PID -> capture.json")
    lines.append("checks:")
    for c in checks:
        lines.append(f"  [{'PASS' if c.ok else 'FAIL'}] {c.name}: {c.detail}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Waits (guarded; each has a deadline and reports the last failure)
# ---------------------------------------------------------------------------

def wait_for_gamelink(deps: Deps, pid: int, timeout: float) -> dict:
    deadline = deps.clock() + timeout
    last: Optional[Exception] = None
    while True:
        try:
            link = deps.link_factory(pid, 2.0)
            try:
                return link.status()
            finally:
                link.close()
        except gl.GameLinkRefused:
            raise
        except gl.GameLinkError as exc:
            last = exc
        if deps.clock() >= deadline:
            raise M1Error(f"GameLink did not answer for PID {pid} within {timeout:g}s: {last}")
        deps.sleep(POLL_SECONDS)


def wait_for_menu(deps: Deps, session: ui.Session, timeout: float) -> int:
    deadline = deps.clock() + timeout
    last: Optional[Exception] = None
    while True:
        try:
            return session.window()
        except ui.UiRefused:
            raise
        except ui.UiError as exc:
            last = exc
        if deps.clock() >= deadline:
            raise M1Error(f"no DOSBox-X menu bar within {timeout:g}s: {last}")
        deps.sleep(POLL_SECONDS)


def dump_guest_memory(deps: Deps, pid: int) -> tuple[bytes, bytes]:
    link = deps.link_factory(pid, 10.0)
    try:
        ram = link.dump_memory(0, RAM_DUMP_LENGTH)
        vga = link.dump_memory(VGA_START, VGA_LENGTH)
    finally:
        link.close()
    if len(ram) != RAM_DUMP_LENGTH or len(vga) != VGA_LENGTH:
        raise M1Error(f"short dump: ram {len(ram)} bytes, vga {len(vga)} bytes")
    return ram, vga


def write_outputs(out_dir: Path, files: dict[str, bytes]) -> dict:
    record = {}
    for name, data in files.items():
        target = out_dir / name
        target.write_bytes(data)
        record[name] = {"bytes": len(data), "sha256": sha256_bytes(data)}
    return record


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------

def run_capture(out_dir: Path, slot: int, state_source: Optional[Path], deps: Deps,
                dry_run: bool = False) -> tuple[int, dict]:
    if not SLOT_MIN <= slot <= SLOT_MAX:
        raise M1Refused(f"slot must be {SLOT_MIN}..{SLOT_MAX}, not {slot}")
    stamp = deps.now().strftime("%Y%m%d-%H%M%S")
    checks = run.start_checks(deps.paths, deps.lister())
    problems = [f"{c.name}: {c.detail}" for c in run.failed(checks)]
    problems += output_problems(out_dir)
    dest = slot_file(deps.paths, slot)
    problems += state_source_problems(state_source, dest)
    if problems:
        return 2, {"refused": problems}
    if dry_run:
        return 0, {"dry_run": True, "plan": render_plan(out_dir, slot, state_source, deps, checks, stamp)}

    started = deps.now().isoformat(timespec="seconds")
    report: dict = {
        "tool": TOOL_VERSION,
        "versions": {"por_dosbox_run": run.TOOL_VERSION, "por_dosbox_ui": ui.TOOL_VERSION,
                     "por_gamelink_protocol": gl.PROTOCOL_VERSION},
        "started_utc": started,
        "slot": slot,
        "loaded": False,
    }
    code = 1
    record: Optional[dict] = None
    out_dir.mkdir(parents=True, exist_ok=True)
    try:
        if state_source is not None:
            report["state_copy"] = apply_state_copy(state_source, dest, stamp)
        report["slot_file"] = {"path": str(dest),
                               "sha256": sha256_file(dest) if dest.is_file() else None}
        _, record = run.start_process(deps.paths, deps.lister, deps.launcher, visible=True)
        if record is None:
            raise M1Refused("start refused at the last moment (another dosbox-x appeared?)")
        report["launch"] = record
        pid = int(record["pid"])
        report["gamelink_status"] = wait_for_gamelink(deps, pid, GAMELINK_WAIT_SECONDS)
        session = ui.Session(pid=pid, win32=deps.win32, paths=deps.paths, lister=deps.lister,
                             sleep=deps.sleep, clock=deps.clock)
        wait_for_menu(deps, session, WINDOW_WAIT_SECONDS)
        result = ui.load_state(session, slot=slot, timeout=LOAD_TIMEOUT_SECONDS)
        report["load"] = result.as_json()
        files = {"window.png": gl.png_bytes(result.width, result.height, result.frame)}
        if result.changed:
            ram, vga = dump_guest_memory(deps, pid)
            files["ram-1mib.bin"] = ram
            files["vga-a0000-64k.bin"] = vga
            report["loaded"] = True
            code = 0
        else:
            code = 3
        report["files"] = write_outputs(out_dir, files)
        report["dosbox_pids_at_capture"] = [p.pid for p in deps.lister()
                                            if run.is_dosbox_name(p.name)]
    except M1Refused as exc:
        code = 2
        report["refused"] = str(exc)
    except ui.UiRefused as exc:
        code = 2
        report["refused"] = str(exc)
    except gl.GameLinkRefused as exc:
        code = 2
        report["refused"] = str(exc)
    except Exception as exc:  # reported, not swallowed: capture.json records it
        code = 1
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        # Preflight refused any existing pid.json, so one present now is ours, even if the
        # launch returned after the record was written but before this variable was set.
        if record is not None or deps.paths.pid_file.exists():
            stop_code = run.cmd_stop(deps.paths, deps.lister, deps.killer, dry_run=False,
                                     sleep=deps.sleep, clock=deps.clock)
            report["stop_exit"] = stop_code
            if stop_code != 0 and code == 0:
                code = 1
        report["finished_utc"] = deps.now().isoformat(timespec="seconds")
        report["exit_code"] = code
        (out_dir / "capture.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return code, report


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="output directory for the capture")
    parser.add_argument("--slot", type=int, default=1, help=f"save slot {SLOT_MIN}..{SLOT_MAX} (default 1)")
    parser.add_argument("--state-file", type=Path, default=None,
                        help="copy this state over save/<slot>.sav, after a verified timestamped backup")
    parser.add_argument("--dry-run", action="store_true", help="print the plan; start nothing, write nothing")
    return parser


def main(argv: Optional[Sequence[str]] = None, *, deps: Optional[Deps] = None) -> int:
    args = build_parser().parse_args(argv)
    deps = deps or default_deps()
    try:
        code, report = run_capture(args.out, args.slot, args.state_file, deps, dry_run=args.dry_run)
    except M1Refused as exc:
        print(json.dumps({"refused": str(exc)}, indent=2), file=sys.stderr)
        return 2
    except (OSError, ValueError, RuntimeError) as exc:  # RuntimeError: process listing failed
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return 1
    if report.get("dry_run"):
        print(report["plan"])
        return code
    if code == 2:
        print(json.dumps(report, indent=2), file=sys.stderr)
        return code
    print(json.dumps(report, indent=2))
    if code == 3:
        print("state did not visibly change; capture.json says loaded=false", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
