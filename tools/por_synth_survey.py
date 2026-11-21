#!/usr/bin/env python3
"""OpenUA-local synthetic-area survey for the Pool of Radiance DOSBox-X harness.

Status: SURVEY, UNTESTED LIVE. playable: false, observation_only: true, emulator_ram_edited: true.
Synthetic tests only in tests/test_por_synth_survey.py; nothing here was run against a real
DOSBox-X by the tests.

What it does. It tests a renderer hypothesis on maps the game did not play: for each sample
(a GEO block of the install, a cell and a facing) it EDITS THE RAM OF THE EMULATOR it started,
then asks the game to redraw the first-person view. Retail files are read only, and the save
slot state file is read only. The emulator is stopped at the end (it is our PID only).
  (a) poke the decoded 1024-byte GEO body (raw[2:] of the DAX block) into 0x3DA10, only when it
      differs from what the buffer holds now;
  (b) poke x, y and facing' = (facing + 2) mod 8 into 0x1B4AD..0x1B4AF;
  (c) press `left` (the game turns to facing) and wait SURVEY_WAIT_S (1.0 s);
  (d) read x, y, facing back with peek. They must equal (x, y, facing). If not, the sample is
      retried once; if still not, it is recorded as failed with the bytes observed;
  (e) capture the window and compare the exploration menu (por_explore's ink mask). An abnormal
      screen is saved as shots/abnormal-NN.png, cleared by por_explore's recovery chain (f, e keys),
      and the sample is redone once;
  (f) the 88x88 view (por_view_tiles' frame origin) is appended to views.jsonl in por_explore's
      schema, with geo_block = the sample's block and synthetic: true.
Five failed samples in a row stop the run. --probe does only the first sample and saves its
window as probe.png.

Every GameLink write goes through GameLink.poke, which refuses any range that is not inside
POKE_WINDOWS (por_gamelink; three windows since T2.22c). This survey itself pokes only 0x3DA10
and 0x1B4AD..0x1B4AF, never 0x1B4B1 (the event-id candidate byte, added for por_event_probe's
--extra-poke); its report's caps.poke_windows lists all three. Keys go through
por_dosbox_ui.send_keys, as in por_explore.

Usage
  python tools/por_synth_survey.py --out DIR --save a|j --install "G:/Games/Pool of Radiance/POOLRAD" \
      --samples FILE.json [--slot 1] [--dos-files-log PATH] [--dry-run] [--probe]

samples.json: {"samples": [{"block": "GEO2.DAX/9", "x": 3, "y": 5, "facing": 2}, ...]}
  block: a DAX file name, '/', and the block id, as the install's GEO*.DAX holds them.
  x, y: 0..15. facing: 0, 2, 4 or 6 (N, E, S, W). At most 400 samples. Malformed JSON, an unknown
  block, or any bad value is refused (exit 2) before anything starts.

Exit codes: 0 complete or probe; 1 error (or 5 consecutive failures); 2 refused (arguments, samples,
save letter, install, out dir, preflight); 3 load-state finished but the image did not change.

The out dir must not exist. Start mode stops ONLY the PID it launched (por_dosbox_run.cmd_stop),
even on error. synth.json is written in every run that got past argument validation.
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import re
import sys
import zlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import por_dosbox_run as run
import por_dosbox_ui as ui
import por_explore as ex
import por_gamelink as gl
import por_m1_capture as m1
import por_map as pm
import por_survey as survey
import por_view_tiles as vt

TOOL_VERSION = "por_synth_survey/1"
SCHEMA = "openua.por-synth-survey"
SCHEMA_VERSION = 1
MAX_SAMPLES = 400
SURVEY_WAIT_S = 1.0            # the wait after `left`, before the read-back (constant)
REDO_ATTEMPTS = 2              # a sample is tried at most this many times (one retry)
CONSECUTIVE_FAILURE_LIMIT = 5  # this many failed samples in a row stop the run
GEO_LENGTH = ex.GEO_LENGTH
GEO_FILE_LABEL = re.compile(r"^(GEO\d+\.DAX)/(\d+)$", re.IGNORECASE)
TOP_KEYS = frozenset({"samples"})
SAMPLE_KEYS = frozenset({"block", "x", "y", "facing"})
EXIT_OK, EXIT_ERROR, EXIT_REFUSED, EXIT_NOT_CHANGED = ex.EXIT_OK, ex.EXIT_ERROR, ex.EXIT_REFUSED, ex.EXIT_NOT_CHANGED


class SurveyRefused(ex.ExploreRefused):
    """Refused before or at the start (exit 2)."""


class SampleRefused(SurveyRefused):
    """The samples file is malformed, or names a block or value that is not allowed (exit 2)."""


@dataclass(frozen=True)
class Sample:
    index: int      # 1-based position in the file
    block: str      # normalised "GEO2.DAX/9"
    x: int
    y: int
    facing: int

    def expected(self) -> bytes:
        return bytes((self.x, self.y, self.facing))

    def pre_turn(self) -> bytes:
        """The position poked before `left`: facing' = facing + 2, so one left turn reaches facing."""
        return bytes((self.x, self.y, pre_turn_facing(self.facing)))


@dataclass
class Attempt:
    kind: str                       # ok | readback | abnormal | abnormal-stuck | undecodable
    observed: bytes                 # the position read back after `left`
    png: Optional[bytes]            # the window, when one was captured
    view: Optional[bytes]           # the 88x88 view, when kind is ok
    detail: Optional[str] = None


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def pre_turn_facing(facing: int) -> int:
    return (facing + 2) % 8


def is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def parse_samples(raw: bytes, known_blocks: Set[str]) -> List[Sample]:
    """Validate a samples file. Raises SampleRefused, naming the first problem found."""
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise SampleRefused(f"SampleRefused: samples file is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict) or set(doc) != TOP_KEYS:
        raise SampleRefused("SampleRefused: the top level must be an object with exactly the key 'samples'")
    items = doc["samples"]
    if not isinstance(items, list) or not items:
        raise SampleRefused("SampleRefused: 'samples' must be a non-empty list")
    if len(items) > MAX_SAMPLES:
        raise SampleRefused(f"SampleRefused: {len(items)} samples exceeds the cap of {MAX_SAMPLES}")
    out: List[Sample] = []
    for number, item in enumerate(items, start=1):
        where = f"SampleRefused: samples[{number - 1}]"
        if not isinstance(item, dict) or set(item) != SAMPLE_KEYS:
            keys = sorted(item) if isinstance(item, dict) else type(item).__name__
            raise SampleRefused(f"{where} must be an object with exactly the keys block, x, y, facing (got {keys})")
        block = item["block"]
        match = GEO_FILE_LABEL.match(block) if isinstance(block, str) else None
        if match is None:
            raise SampleRefused(f"{where}: block {block!r} is not DAXNAME/ID (e.g. GEO2.DAX/9)")
        name = f"{match.group(1).upper()}/{int(match.group(2))}"
        if name not in known_blocks:
            raise SampleRefused(f"{where}: unknown block {block!r}: not a 1024-byte GEO block of the install")
        x, y, facing = item["x"], item["y"], item["facing"]
        for key, value in (("x", x), ("y", y)):
            if not is_int(value) or not 0 <= value < ex.GRID:
                raise SampleRefused(f"{where}: {key} must be an integer 0..{ex.GRID - 1}, not {value!r}")
        if not is_int(facing) or facing not in ex.FACINGS:
            raise SampleRefused(f"{where}: facing must be one of {list(ex.FACINGS)}, not {facing!r}")
        out.append(Sample(index=number, block=name, x=x, y=y, facing=facing))
    return out


def geo_bodies(install: Path) -> Dict[str, bytes]:
    """Every 1024-byte GEO body of the install, by 'GEO2.DAX/9'. Read-only; a block that does not
    decode, or whose body is not 1024 bytes, is left out (so a sample naming it is refused)."""
    bodies: Dict[str, bytes] = {}
    for path in ex.geo_files(install):
        label = path.name.upper()
        try:
            data = path.read_bytes()
            entries, base = pm.parse_dax(data)
        except (OSError, pm.PorMapError):
            continue
        for entry in entries:
            start = base + entry.data_offset
            try:
                raw = pm.rle_decode(data[start:start + entry.comp_size], entry.raw_size)
            except pm.PorMapError:
                continue
            body = raw[2:]
            if len(body) == GEO_LENGTH:
                bodies.setdefault(f"{label}/{entry.block_id}", body)
    return bodies


def render_plan(out_dir: Path, install: Path, save: str, slot: int, samples_path: Path,
                samples: Sequence[Sample], probe: bool, dos_files_log: Optional[Path],
                checks: Sequence[run.Check]) -> str:
    preamble = ex.SAVE_PREAMBLES.get(save, "(refused)")
    blocks = sorted({s.block for s in samples})
    lines = [
        "por_synth_survey plan (nothing started, nothing written)",
        "mode:          start (a visible DOSBox-X this tool launches and stops, our PID only)",
        f"out dir:       {out_dir} (must not exist)",
        f"install:       {install} (read-only)",
        f"slot:          {slot} (load-state runs first)",
        f"save letter:   {save} -> preamble {preamble}",
    ]
    for pre in survey.PREAMBLES.get(preamble, ()):
        lines.append(f"  keys {list(pre['keys'])}, then wait {pre['wait_s']:g} s")
    lines += [
        f"samples:       {len(samples)} from {samples_path} ({len(blocks)} blocks)",
        f"per sample:    poke GEO body if changed; poke x,y,facing+2; press left; wait {SURVEY_WAIT_S:g} s; "
        f"read back; retry once; menu check",
        f"mode flags:    {'probe (first sample only, writes probe.png)' if probe else 'full run'}",
        f"poke windows:  {', '.join(f'[{a:#x}, {a + b:#x})' for a, b in gl.POKE_WINDOWS)}",
        f"caps:          {MAX_SAMPLES} samples, {CONSECUTIVE_FAILURE_LIMIT} consecutive failures stop the run",
        f"dos files log: {dos_files_log if dos_files_log is not None else 'off'}",
        "checks:",
    ]
    for c in checks:
        lines.append(f"  [{'PASS' if c.ok else 'FAIL'}] {c.name}: {c.detail}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# The survey: an Explorer for its screen logic, with the walk switched off
# ---------------------------------------------------------------------------

class Surveyor(ex.Explorer):
    """por_explore's screen logic (menu reference, abnormal-screen detection, recovery chain,
    capture of the window) with the walk removed. A survey changes the GEO block on purpose, so
    the area-change check is off, and there is no minutes cap (the samples are the budget)."""

    def _check_minutes(self) -> None:
        return None

    def read_state(self) -> ex.Pos:
        raw = self.link.peek(ex.POS_ADDRESS, ex.POS_LENGTH)
        if len(raw) != ex.POS_LENGTH:
            raise ex.Anomaly(f"short position read: {len(raw)} bytes")
        return ex.Pos(raw[0], raw[1], raw[2])


class SurveyRun:
    """Runs the samples against one Surveyor. Owns the GEO bookkeeping and the failure list."""

    def __init__(self, *, explorer: Surveyor, link: Any, bodies: Dict[str, bytes], out_dir: Path,
                 views_file, original_sha: str):
        self.explorer = explorer
        self.link = link
        self.bodies = bodies
        self.out_dir = out_dir
        self.views_file = views_file
        self.current_sha = original_sha   # what the GEO buffer holds now
        self.geo_pokes = 0
        self.pos_pokes = 0
        self.attempts = 0
        self.samples_done = 0
        self.views = 0
        self.failed: List[Dict[str, Any]] = []
        self.consecutive = 0

    # -- one attempt -----------------------------------------------------

    def _one_attempt(self, sample: Sample) -> Attempt:
        body = self.bodies[sample.block]
        sha = ex.sha256_bytes(body)
        if sha != self.current_sha:
            self.link.poke(ex.GEO_ADDRESS, body)
            self.current_sha = sha
            self.geo_pokes += 1
        self.link.poke(ex.POS_ADDRESS, sample.pre_turn())
        self.pos_pokes += 1
        self.explorer._send("left", SURVEY_WAIT_S)
        observed = self.link.peek(ex.POS_ADDRESS, ex.POS_LENGTH)
        if observed != sample.expected():
            return Attempt("readback", observed, None, None)
        try:
            png, frame = self.explorer._grab()
            mask = ex.menu_mask(frame)
            self.explorer.last_mask = mask
            abnormal = ex.menu_mask_diff(self.explorer.menu_ref, mask) > ex.MENU_MASK_TOLERANCE
            if not abnormal:
                return Attempt("ok", observed, png, ex.view_bytes(frame))
        except ex.Anomaly as exc:
            return Attempt("undecodable", observed, None, None, str(exc))
        try:
            self.explorer.recover(png, ex.Pos(sample.x, sample.y, sample.facing))
        except ex.Anomaly as exc:
            return Attempt("abnormal-stuck", observed, png, None, str(exc))
        return Attempt("abnormal", observed, png, None)

    # -- outputs ---------------------------------------------------------

    def _write_view(self, sample: Sample, view: bytes) -> None:
        record = {
            "seq": self.views + 1,
            "x": sample.x,
            "y": sample.y,
            "facing": sample.facing,
            "geo_block": sample.block,
            "view_b64": base64.b64encode(zlib.compress(view)).decode("ascii"),
            "view_sha256": ex.sha256_bytes(view),
            "synthetic": True,
        }
        self.views_file.write(json.dumps(record) + "\n")
        self.views_file.flush()
        self.views += 1

    def _window_png(self) -> Optional[bytes]:
        try:
            png, _ = self.explorer._grab()
            return png
        except ex.Anomaly:
            return None

    def _save(self, rel: str, png: Optional[bytes]) -> None:
        if png is None:
            return
        target = self.out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(png)

    # -- the loop --------------------------------------------------------

    def run(self, samples: Sequence[Sample], probe: bool) -> str:
        """Returns the status: complete, probe, or aborted-consecutive-failures."""
        for sample in samples:
            attempt: Optional[Attempt] = None
            used = 0
            for _ in range(REDO_ATTEMPTS):
                attempt = self._one_attempt(sample)
                used += 1
                self.attempts += 1
                if attempt.kind == "ok":
                    break
            assert attempt is not None
            self.samples_done += 1
            if attempt.kind == "ok":
                self._write_view(sample, attempt.view)
                self.consecutive = 0
                png = attempt.png
            else:
                png = self._window_png() or attempt.png
                self.failed.append({"index": sample.index, "block": sample.block, "x": sample.x,
                                    "y": sample.y, "facing": sample.facing, "attempts": used,
                                    "reason": attempt.kind, "observed_hex": attempt.observed.hex(),
                                    "detail": attempt.detail})
                self._save(f"shots/failed-{sample.index:03d}.png", png)
                self.consecutive += 1
            if sample.index == 1:
                self._save("shots/sample-001.png", png)
            if probe:
                self._save("probe.png", png)
                return "probe"
            if self.consecutive >= CONSECUTIVE_FAILURE_LIMIT:
                return "aborted-consecutive-failures"
        return "complete"


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------

def _report_base(install: Path, out_dir: Path, save: str, slot: int, pid: Optional[int],
                 samples_path: Path, samples_sha: str, sample_count: int, probe: bool,
                 dos_files_log: Optional[Path], index: Optional[ex.GeoIndex]) -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL_VERSION,
        "versions": {"por_synth_survey": TOOL_VERSION, "por_explore": ex.TOOL_VERSION,
                     "por_dosbox_run": run.TOOL_VERSION, "por_dosbox_ui": ui.TOOL_VERSION,
                     "por_m1_capture": m1.TOOL_VERSION, "por_survey": survey.TOOL_VERSION,
                     "por_view_tiles": vt.SCHEMA, "por_map": pm.SCHEMA,
                     "por_gamelink_protocol": gl.PROTOCOL_VERSION},
        "playable": False,
        "observation_only": True,
        "emulator_ram_edited": True,
        "status": "error",
        "exit_code": EXIT_ERROR,
        "mode": "start",
        "pid": pid,
        "slot": slot,
        "save": {"letter": save, "preamble": ex.SAVE_PREAMBLES.get(save),
                 "keys": [{"keys": list(p["keys"]), "wait_s": p["wait_s"]}
                          for p in survey.PREAMBLES.get(ex.SAVE_PREAMBLES.get(save, ""), ())]},
        "caps": {"max_samples": MAX_SAMPLES, "redo_attempts": REDO_ATTEMPTS,
                 "consecutive_failure_limit": CONSECUTIVE_FAILURE_LIMIT,
                 "survey_wait_s": SURVEY_WAIT_S,
                 "poke_windows": [[start, size] for start, size in gl.POKE_WINDOWS]},
        "install": str(install),
        "out_dir": str(out_dir),
        "samples": {"path": str(samples_path), "sha256": samples_sha, "count": sample_count,
                    "probe": probe},
        "dos_files_log": {"path": str(dos_files_log) if dos_files_log else None,
                          "enabled": dos_files_log is not None},
        "geo_index": index.as_json() if index is not None else None,
        "original_geo": None,
        "launch": None,
        "gamelink_status": None,
        "load": None,
        "start": None,
        "refused": None,
        "error": None,
        "counts": None,
        "failed": [],
        "events": [],
        "stop_exit": None,
        "link_close_error": None,
        "started_utc": None,
        "finished_utc": None,
    }


def _fill_report(report: Dict[str, Any], explorer: Optional[Surveyor], sr: Optional[SurveyRun],
                 sample_count: int) -> None:
    report["counts"] = {
        "samples": sample_count,
        "samples_done": sr.samples_done if sr else 0,
        "views": sr.views if sr else 0,
        "failed": len(sr.failed) if sr else 0,
        "attempts": sr.attempts if sr else 0,
        "geo_pokes": sr.geo_pokes if sr else 0,
        "pos_pokes": sr.pos_pokes if sr else 0,
        "keys_sent": explorer.keys_sent if explorer else 0,
        "recoveries": explorer.recoveries if explorer else 0,
    }
    report["failed"] = sr.failed if sr else []
    report["events"] = explorer.events if explorer else []


def run_survey(out_dir: Path, save: str, install: Path, slot: int, samples_path: Path,
               dos_files_log: Optional[Path], probe: bool, deps: m1.Deps,
               dry_run: bool = False) -> Tuple[int, Dict[str, Any]]:
    problems = survey.argument_problems(slot, False, None, dos_files_log)
    problems += ex.argument_problems(save, ex.DEFAULT_MAX_VIEWS, ex.DEFAULT_MAX_MINUTES, install, out_dir)
    if not samples_path.is_file():
        problems.append(f"--samples {samples_path} is not a file")
    if problems:
        raise SurveyRefused("; ".join(problems))

    # Everything below is read-only and runs before anything is started or written.
    index = ex.index_geo_blocks(install)
    bodies = geo_bodies(install)
    try:
        raw = samples_path.read_bytes()
    except OSError as exc:
        raise SampleRefused(f"SampleRefused: cannot read {samples_path}: {exc}") from exc
    samples = parse_samples(raw, set(bodies))
    samples_sha = ex.sha256_bytes(raw)

    if dry_run:
        checks = run.start_checks(deps.paths, deps.lister(), dos_files_log)
        plan = render_plan(out_dir, install, save, slot, samples_path, samples, probe, dos_files_log, checks)
        return (EXIT_OK if not run.failed(checks) else EXIT_REFUSED), {"dry_run": True, "plan": plan}

    out_dir.mkdir(parents=True)
    (out_dir / "shots").mkdir()
    report = _report_base(install, out_dir, save, slot, None, samples_path, samples_sha, len(samples),
                          probe, dos_files_log, index)
    report["started_utc"] = deps.now().isoformat(timespec="seconds")
    code = EXIT_ERROR
    we_started = False       # set only after the preflight passes, so a foreign pid.json is never ours
    link: Any = None
    explorer: Optional[Surveyor] = None
    sr: Optional[SurveyRun] = None
    status = "error"
    views_file = (out_dir / "views.jsonl").open("w", encoding="utf-8", newline="\n")
    try:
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
        session = ui.Session(pid=pid, win32=deps.win32, paths=deps.paths, lister=deps.lister,
                             sleep=deps.sleep, clock=deps.clock)
        m1.wait_for_menu(deps, session, m1.WINDOW_WAIT_SECONDS)
        load = ui.load_state(session, slot=slot, timeout=m1.LOAD_TIMEOUT_SECONDS)
        report["load"] = load.as_json()
        if not load.changed:
            status = "load-not-changed"
            code = EXIT_NOT_CHANGED
        else:
            for pre in survey.PREAMBLES[ex.SAVE_PREAMBLES[save]]:
                ui.send_keys(session, pre["keys"], ui.DEFAULT_HOLD_MS, ui.DEFAULT_PACE_MS)
                deps.sleep(pre["wait_s"])
            link = deps.link_factory(pid, ex.LINK_TIMEOUT)
            explorer = Surveyor(session=session, link=link, deps=deps, out_dir=out_dir, index=index,
                                views_file=views_file, max_views=MAX_SAMPLES,
                                max_minutes=ex.DEFAULT_MAX_MINUTES)
            explorer.take_menu_reference()   # refuses (exit 2) when the menu's ink mask is empty or full
            original = link.peek(ex.GEO_ADDRESS, ex.GEO_LENGTH)
            original_sha = ex.sha256_bytes(original)
            report["original_geo"] = {"sha256": original_sha, "block": index.name_for(original_sha),
                                      "length": len(original)}
            sr = SurveyRun(explorer=explorer, link=link, bodies=bodies, out_dir=out_dir,
                           views_file=views_file, original_sha=original_sha)
            status = sr.run(samples, probe)
            code = EXIT_OK if status in ("complete", "probe") else EXIT_ERROR
    except SurveyRefused as exc:
        code, status = EXIT_REFUSED, "refused"
        report["refused"] = str(exc)
    except (ui.UiRefused, gl.GameLinkRefused) as exc:
        code, status = EXIT_REFUSED, "refused"
        report["refused"] = str(exc)
    except Exception as exc:  # reported, not swallowed: synth.json records it
        code, status = EXIT_ERROR, "error"
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            if link is not None:
                link.close()
        except Exception as exc:  # a failed close is reported, never hides the outcome
            report["link_close_error"] = f"{type(exc).__name__}: {exc}"
        views_file.close()
        scratch = out_dir / ex.SCRATCH_NAME
        if scratch.exists():
            scratch.unlink()
        if we_started and deps.paths.pid_file.exists():
            stop_code = run.cmd_stop(deps.paths, deps.lister, deps.killer, dry_run=False,
                                     sleep=deps.sleep, clock=deps.clock)
            report["stop_exit"] = stop_code
            if stop_code != 0:  # a survey that cannot stop its own process is an error
                code, status = EXIT_ERROR, "error"
                stop_message = f"stop of our PID failed (exit {stop_code}); pid.json kept"
                report["error"] = (f"{report['error']}; {stop_message}" if report.get("error")
                                   else stop_message)
        _fill_report(report, explorer, sr, len(samples))
        report["status"] = status
        report["exit_code"] = code
        report["finished_utc"] = deps.now().isoformat(timespec="seconds")
        (out_dir / "synth.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return code, report


# ---------------------------------------------------------------------------
# Command line
# ---------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, required=True, help="new output directory (must not exist)")
    parser.add_argument("--save", type=str, required=True, help="save letter: a or j")
    parser.add_argument("--install", type=Path, required=True,
                        help="the Pool of Radiance install folder (read-only)")
    parser.add_argument("--samples", type=Path, required=True, help="samples JSON (see the module doc)")
    parser.add_argument("--slot", type=int, default=1, help=f"save slot {ui.SLOT_MIN}..{ui.SLOT_MAX} (default 1)")
    parser.add_argument("--dos-files-log", type=Path, default=None,
                        help="log DOS file opens to this NEW file under data/work")
    parser.add_argument("--dry-run", action="store_true", help="print the plan; start nothing, write nothing")
    parser.add_argument("--probe", action="store_true",
                        help="process only the first sample and save its window as probe.png")
    return parser


def main(argv: Optional[Sequence[str]] = None, *, deps: Optional[m1.Deps] = None) -> int:
    args = build_parser().parse_args(argv)
    deps = deps or m1.default_deps()
    out_dir = Path(os.path.abspath(args.out))
    install = Path(os.path.abspath(args.install))
    samples_path = Path(os.path.abspath(args.samples))
    dos_log = Path(os.path.abspath(args.dos_files_log)) if args.dos_files_log else None
    try:
        code, report = run_survey(out_dir, args.save, install, args.slot, samples_path, dos_log,
                                  args.probe, deps, dry_run=args.dry_run)
    except (ex.ExploreRefused, ui.UiRefused) as exc:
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
        print("load-state: the image did not change; no survey was run", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
