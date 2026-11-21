#!/usr/bin/env python3
"""OpenUA-local survey driver for the Pool of Radiance harness: a repeatable scripted run.

Status: SURVEY DRIVER, UNTESTED LIVE. playable: false. Synthetic tests only in
tests/test_por_survey.py; nothing here was run against a real DOSBox-X by the tests.

What it does, in order (each step reuses an existing tool; nothing is shelled out):
  1. Validate the arguments and the script JSON. Refusals start nothing and write nothing.
  2. Refuse if OUT already holds files (evidence is never overwritten).
  3. Preflight. Start mode: por_dosbox_run.start_checks (refuses if any other dosbox* runs, the
     retail mount is not protected, etc.). Attach mode (--no-start --pid N): the PID must be our
     dosbox-x.exe (por_dosbox_ui.check_identity); it is never started and never stopped.
  4. Start mode: start a VISIBLE DOSBox-X we own (por_dosbox_run.start_process, optionally with
     the DOS FILES log), wait for GameLink and the menu bar (por_m1_capture waits).
  5. load-state for --slot (por_dosbox_ui). If the image did not change, the survey stops here.
  6. The preamble keys (see PREAMBLES), then each step: send its keys, wait, capture the window to
     OUT/<nn>-<label>.png, optionally dump guest RAM 0..1 MiB, and record the DOS FILES log size
     before and after the step.
  7. OUT/survey.json is written in every run that got past argument validation, even on error.
     Start mode stops ONLY the PID in pid.json (por_dosbox_run.cmd_stop), even on error.

Script JSON (every key is checked; unknown keys are refused):
  {"preamble": "none" | "load-save-a" | "load-save-j",
   "steps": [{"keys": ["left"], "wait_s": 1.0, "label": "turn-left", "ram": false}, ...]}
  keys: a list of key specs for tools/por_dosbox_ui.py (a-z, 0-9, arrows, f1-f12, shift+x).
  Host-hotkey chords (ctrl+f9, alt+f4, f11) are refused here, with no override.
  label: lower-case letters, digits and '-', starting with a letter or digit, at most 40 characters.

Usage
  python tools/por_survey.py --out DIR --script FILE.json [--slot 1] [--dry-run]
  python tools/por_survey.py --out DIR --script FILE.json --dos-files-log data/work/x/dos.log
  python tools/por_survey.py --out DIR --script FILE.json --no-start --pid N   (attach; never stops N)

Exit codes: 0 completed; 1 error (survey.json has an `error` field; a stop that failed also gives 1);
2 refused (arguments, script, out dir, preflight, a guard; nothing started unless noted in
survey.json); 3 load-state finished but the image did not change, so no steps were run.

Attach mode still runs load-state, which loads the slot inside the DOSBox-X you attached to. It
therefore replaces that process's current game state. Only attach to a window whose state you
can afford to lose.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

import por_dosbox_run as run
import por_dosbox_ui as ui
import por_gamelink as gl
import por_m1_capture as m1

TOOL_VERSION = "por_survey/1"
RAM_DUMP_LENGTH = 0x100000
LABEL_PATTERN = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
MAX_STEPS = 200
MAX_WAIT_S = 600.0
DEFAULT_WAIT_S = 1.0
STEP_KEYS = {"keys", "wait_s", "label", "ram"}
TOP_KEYS = {"preamble", "steps"}
# load-save-a: the verified route from the slot-1 state to the dungeon view (V8 in the harness doc).
# The 1.0 s between L and A is a choice made here (the live run did not record timing); the 4.0 s
# after A is the wait the orchestrator used before the dungeon view appeared.
PREAMBLES: Dict[str, Tuple[Dict[str, Any], ...]] = {
    "none": (),
    "load-save-a": (
        {"keys": ("l",), "wait_s": 1.0},
        {"keys": ("a",), "wait_s": 4.0},
    ),
    "load-save-j": (
        {"keys": ("l",), "wait_s": 1.0},
        {"keys": ("j",), "wait_s": 4.0},
    ),
}
EXIT_OK, EXIT_ERROR, EXIT_REFUSED, EXIT_NOT_CHANGED = 0, 1, 2, 3


class SurveyRefused(RuntimeError):
    """Refused by a guard (exit 2)."""


@dataclass(frozen=True)
class Step:
    index: int                 # 1-based position in the script
    keys: Tuple[str, ...]      # normalised key specs (ui.KeySpec.text)
    wait_s: float
    label: str
    ram: bool


@dataclass(frozen=True)
class Script:
    preamble: str
    steps: Tuple[Step, ...]
    document: Dict[str, Any]


# ---------------------------------------------------------------------------
# Script parsing (pure)
# ---------------------------------------------------------------------------

def _is_number(value: Any) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def parse_script(document: Any) -> Script:
    if not isinstance(document, dict):
        raise SurveyRefused("script must be a JSON object")
    unknown = set(document) - TOP_KEYS
    if unknown:
        raise SurveyRefused(f"script has unknown top-level keys: {sorted(unknown)}")
    preamble = document.get("preamble", "none")
    if preamble not in PREAMBLES:
        raise SurveyRefused(f"preamble must be one of {sorted(PREAMBLES)}, not {preamble!r}")
    raw_steps = document.get("steps")
    if not isinstance(raw_steps, list) or not raw_steps:
        raise SurveyRefused("steps must be a non-empty list")
    if len(raw_steps) > MAX_STEPS:
        raise SurveyRefused(f"at most {MAX_STEPS} steps, not {len(raw_steps)}")
    labels: List[str] = []
    steps: List[Step] = []
    for index, raw in enumerate(raw_steps, start=1):
        where = f"step {index}"
        if not isinstance(raw, dict):
            raise SurveyRefused(f"{where} must be a JSON object")
        unknown = set(raw) - STEP_KEYS
        if unknown:
            raise SurveyRefused(f"{where} has unknown keys: {sorted(unknown)}")
        label = raw.get("label")
        if not isinstance(label, str) or not LABEL_PATTERN.fullmatch(label):
            raise SurveyRefused(f"{where}: label must match {LABEL_PATTERN.pattern!r}, got {label!r}")
        if label in labels:
            raise SurveyRefused(f"{where}: label {label!r} is used more than once")
        labels.append(label)
        raw_keys = raw.get("keys", [])
        if not isinstance(raw_keys, list) or not all(isinstance(k, str) for k in raw_keys):
            raise SurveyRefused(f"{where}: keys must be a list of strings")
        specs: List[str] = []
        for text in raw_keys:
            try:
                spec = ui.parse_key_spec(text)
            except ui.UiRefused as exc:
                raise SurveyRefused(f"{where}: {exc}") from exc
            reason = ui.host_hotkey_reason(spec)
            if reason:
                raise SurveyRefused(f"{where}: {spec.text!r} refused: {reason} (no override here)")
            specs.append(spec.text)
        wait_s = raw.get("wait_s", DEFAULT_WAIT_S)
        if not _is_number(wait_s) or not 0 <= wait_s <= MAX_WAIT_S:
            raise SurveyRefused(f"{where}: wait_s must be a number from 0 to {MAX_WAIT_S:g}")
        ram = raw.get("ram", False)
        if not isinstance(ram, bool):
            raise SurveyRefused(f"{where}: ram must be true or false")
        steps.append(Step(index=index, keys=tuple(specs), wait_s=float(wait_s), label=label, ram=ram))
    return Script(preamble=preamble, steps=tuple(steps), document=document)


def load_script(path: Path) -> Tuple[Script, str]:
    """Read and parse the script. Returns (script, sha256 of the file bytes)."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise SurveyRefused(f"cannot read script {path}: {exc}") from exc
    try:
        document = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise SurveyRefused(f"script {path} is not valid UTF-8 JSON: {exc}") from exc
    return parse_script(document), hashlib.sha256(raw).hexdigest()


# ---------------------------------------------------------------------------
# Argument and output checks (pure, except for the output directory listing)
# ---------------------------------------------------------------------------

def argument_problems(slot: int, no_start: bool, pid: Optional[int],
                      dos_files_log: Optional[Path]) -> List[str]:
    problems = []
    if not ui.SLOT_MIN <= slot <= ui.SLOT_MAX:
        problems.append(f"slot must be {ui.SLOT_MIN}..{ui.SLOT_MAX}, not {slot}")
    if no_start and pid is None:
        problems.append("--no-start needs --pid N (the DOSBox-X to attach to)")
    if pid is not None and not no_start:
        problems.append("--pid is only used with --no-start (attach mode); start mode launches its own")
    if pid is not None and pid <= 0:
        problems.append(f"--pid must be a positive PID, not {pid}")
    if no_start and dos_files_log is not None:
        problems.append("--dos-files-log can only be enabled at start, not with --no-start")
    return problems


def output_problems(out_dir: Path) -> List[str]:
    if out_dir.exists() and not out_dir.is_dir():
        return [f"{out_dir} exists and is not a directory"]
    if out_dir.is_dir() and any(out_dir.iterdir()):
        return [f"{out_dir} is not empty; a survey never overwrites earlier output"]
    return []


def dos_log_size(path: Optional[Path]) -> Optional[int]:
    if path is None:
        return None
    return path.stat().st_size if path.is_file() else 0


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


# ---------------------------------------------------------------------------
# Plan (dry run) and the run
# ---------------------------------------------------------------------------

def render_plan(out_dir: Path, slot: int, script_path: Path, script_sha: str, script: Script,
                mode: str, pid: Optional[int], dos_files_log: Optional[Path],
                checks: Sequence[run.Check]) -> str:
    lines = [
        "por_survey plan (nothing started, nothing written)",
        f"mode:          {'start (a visible DOSBox-X this tool launches and stops)' if mode == 'start' else f'attach (PID {pid}; never started, never stopped)'}",
        f"out dir:       {out_dir}",
        f"slot:          {slot} (load-state runs first)",
        f"script:        {script_path} (sha256 {script_sha})",
        f"dos files log: {dos_files_log if dos_files_log is not None else 'off'}",
        f"preamble:      {script.preamble}",
    ]
    for pre in PREAMBLES[script.preamble]:
        lines.append(f"  keys {list(pre['keys'])}, then wait {pre['wait_s']:g} s")
    lines.append("steps:")
    for step in script.steps:
        lines.append(f"  {step.index:02d} {step.label}: keys {list(step.keys)}, wait {step.wait_s:g} s, "
                     f"png, {'ram 1 MiB' if step.ram else 'no ram dump'}")
    lines.append("checks:")
    for c in checks:
        lines.append(f"  [{'PASS' if c.ok else 'FAIL'}] {c.name}: {c.detail}")
    return "\n".join(lines)


def _report_base(script_path: Path, script_sha: str, script: Script, mode: str, slot: int,
                 pid: Optional[int], dos_files_log: Optional[Path], out_dir: Path) -> dict:
    return {
        "tool": TOOL_VERSION,
        "versions": {"por_dosbox_run": run.TOOL_VERSION, "por_dosbox_ui": ui.TOOL_VERSION,
                     "por_m1_capture": m1.TOOL_VERSION, "por_gamelink_protocol": gl.PROTOCOL_VERSION},
        "mode": mode,
        "pid": pid,
        "slot": slot,
        "out_dir": str(out_dir),
        "script": {"path": str(script_path), "sha256": script_sha, "document": script.document},
        "dos_files_log": {"path": str(dos_files_log) if dos_files_log else None,
                          "enabled": dos_files_log is not None},
        "preamble": {"name": script.preamble,
                     "keys": [{"keys": list(p["keys"]), "wait_s": p["wait_s"]}
                              for p in PREAMBLES[script.preamble]]},
        "launch": None,
        "load": None,
        "steps": [],
        "status": "error",
        "exit_code": EXIT_ERROR,
    }


def dump_ram(deps: m1.Deps, pid: int) -> bytes:
    link = deps.link_factory(pid, 10.0)
    try:
        data = link.dump_memory(0, RAM_DUMP_LENGTH)
    finally:
        link.close()
    if len(data) != RAM_DUMP_LENGTH:
        raise m1.M1Error(f"short RAM dump: {len(data)} bytes")
    return data


def run_step(session: ui.Session, deps: m1.Deps, pid: int, step: Step, out_dir: Path,
             dos_files_log: Optional[Path]) -> dict:
    entry: Dict[str, Any] = {"step": step.index, "label": step.label, "keys": list(step.keys),
                             "wait_s": step.wait_s, "ram_requested": step.ram}
    before = dos_log_size(dos_files_log)
    if step.keys:
        ui.send_keys(session, step.keys, ui.DEFAULT_HOLD_MS, ui.DEFAULT_PACE_MS)
    deps.sleep(step.wait_s)
    hwnd = session.window()
    width, height, pixels = session.win32.capture(hwnd)
    png = gl.png_bytes(width, height, pixels)
    png_name = f"{step.index:02d}-{step.label}.png"
    (out_dir / png_name).write_bytes(png)
    entry.update({"png_file": png_name, "png_sha256": sha256_bytes(png),
                  "png_width": width, "png_height": height})
    if step.ram:
        ram = dump_ram(deps, pid)
        ram_name = f"{step.index:02d}-{step.label}-ram-1mib.bin"
        (out_dir / ram_name).write_bytes(ram)
        entry.update({"ram_file": ram_name, "ram_sha256": sha256_bytes(ram)})
    else:
        entry.update({"ram_file": None, "ram_sha256": None})
    if dos_files_log is None:
        entry["dos_files_log"] = None
    else:
        entry["dos_files_log"] = {"path": str(dos_files_log), "offset_before": before,
                                  "offset_after": dos_log_size(dos_files_log)}
    return entry


def run_survey(out_dir: Path, script_path: Path, slot: int, no_start: bool, pid: Optional[int],
               dos_files_log: Optional[Path], deps: m1.Deps,
               dry_run: bool = False) -> Tuple[int, dict]:
    problems = argument_problems(slot, no_start, pid, dos_files_log)
    problems += output_problems(out_dir)
    if problems:
        raise SurveyRefused("; ".join(problems))
    script, script_sha = load_script(script_path)
    mode = "attach" if no_start else "start"

    if dry_run:
        if mode == "start":
            checks = run.start_checks(deps.paths, deps.lister(), dos_files_log)
        else:
            checks = [run.Check("attach target is our dosbox-x.exe", True, f"PID {pid}")]
            try:
                ui.check_identity(pid, deps.paths, deps.lister)
            except ui.UiRefused as exc:
                checks = [run.Check("attach target is our dosbox-x.exe", False, str(exc))]
        plan = render_plan(out_dir, slot, script_path, script_sha, script, mode, pid,
                           dos_files_log, checks)
        return (EXIT_OK if not run.failed(checks) else EXIT_REFUSED), {"dry_run": True, "plan": plan}

    out_dir.mkdir(parents=True)
    report = _report_base(script_path, script_sha, script, mode, slot, pid, dos_files_log, out_dir)
    report["started_utc"] = deps.now().isoformat(timespec="seconds")
    code = EXIT_ERROR
    we_started = False  # set only after the preflight passes, so a foreign pid.json is never ours
    record: Optional[dict] = None
    try:
        if mode == "start":
            checks = run.start_checks(deps.paths, deps.lister(), dos_files_log)
            if run.failed(checks):
                raise SurveyRefused("; ".join(f"{c.name}: {c.detail}" for c in run.failed(checks)))
            we_started = True
            _, record = run.start_process(deps.paths, deps.lister, deps.launcher, visible=True,
                                          dos_files_log=dos_files_log)
            if record is None:
                raise SurveyRefused("start refused at the last moment (another dosbox-x appeared?)")
            report["launch"] = record
            pid = int(record["pid"])
            report["pid"] = pid
            report["gamelink_status"] = m1.wait_for_gamelink(deps, pid, m1.GAMELINK_WAIT_SECONDS)
        else:
            ui.check_identity(pid, deps.paths, deps.lister)  # refuses unless it is our dosbox-x.exe

        session = ui.Session(pid=pid, win32=deps.win32, paths=deps.paths, lister=deps.lister,
                             sleep=deps.sleep, clock=deps.clock)
        m1.wait_for_menu(deps, session, m1.WINDOW_WAIT_SECONDS)
        load = ui.load_state(session, slot=slot, timeout=m1.LOAD_TIMEOUT_SECONDS)
        report["load"] = load.as_json()
        if not load.changed:
            report["status"] = "load-not-changed"
            code = EXIT_NOT_CHANGED
        else:
            for pre in PREAMBLES[script.preamble]:
                ui.send_keys(session, pre["keys"], ui.DEFAULT_HOLD_MS, ui.DEFAULT_PACE_MS)
                deps.sleep(pre["wait_s"])
            for step in script.steps:
                report["steps"].append(run_step(session, deps, pid, step, out_dir, dos_files_log))
            report["status"] = "ok"
            code = EXIT_OK
    except (SurveyRefused, ui.UiRefused, gl.GameLinkRefused) as exc:
        code = EXIT_REFUSED
        report["status"] = "refused"
        report["refused"] = str(exc)
    except Exception as exc:  # reported, not swallowed: survey.json records it
        code = EXIT_ERROR
        report["status"] = "error"
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        if we_started and deps.paths.pid_file.exists():
            stop_code = run.cmd_stop(deps.paths, deps.lister, deps.killer, dry_run=False,
                                     sleep=deps.sleep, clock=deps.clock)
            report["stop_exit"] = stop_code
            if stop_code != 0:  # a survey that cannot stop its own process is an error, whatever else happened
                code = EXIT_ERROR
                report["status"] = "error"
                report["error"] = f"stop of our PID failed (exit {stop_code}); pid.json kept"
        report["finished_utc"] = deps.now().isoformat(timespec="seconds")
        report["exit_code"] = code
        (out_dir / "survey.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return code, report


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="new output directory (never overwritten)")
    parser.add_argument("--script", type=Path, required=True, help="survey script JSON")
    parser.add_argument("--slot", type=int, default=1, help=f"save slot {ui.SLOT_MIN}..{ui.SLOT_MAX} (default 1)")
    parser.add_argument("--no-start", action="store_true",
                        help="attach to a running DOSBox-X (needs --pid); never started or stopped")
    parser.add_argument("--pid", type=int, default=None, help="PID of our dosbox-x.exe (with --no-start)")
    parser.add_argument("--dos-files-log", type=Path, default=None,
                        help="log DOS file opens to this NEW file under data/work (start mode only)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan; start nothing, write nothing")
    return parser


def main(argv: Optional[Sequence[str]] = None, *, deps: Optional[m1.Deps] = None) -> int:
    args = build_parser().parse_args(argv)
    deps = deps or m1.default_deps()
    out_dir = Path(os.path.abspath(args.out))
    dos_log = Path(os.path.abspath(args.dos_files_log)) if args.dos_files_log else None
    try:
        code, report = run_survey(out_dir, Path(args.script), args.slot, args.no_start, args.pid,
                                  dos_log, deps, dry_run=args.dry_run)
    except (SurveyRefused, ui.UiRefused) as exc:
        print(json.dumps({"refused": str(exc)}, indent=2), file=sys.stderr)
        return EXIT_REFUSED
    except (OSError, ValueError, RuntimeError) as exc:  # RuntimeError: process listing failed
        print(json.dumps({"error": str(exc)}, indent=2), file=sys.stderr)
        return EXIT_ERROR
    if report.get("dry_run"):
        print(report["plan"])
        return code
    if code == EXIT_REFUSED:
        print(json.dumps(report, indent=2), file=sys.stderr)
        return code
    print(json.dumps(report, indent=2))
    if code == EXIT_NOT_CHANGED:
        print("load-state: the image did not change; no steps were run", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
