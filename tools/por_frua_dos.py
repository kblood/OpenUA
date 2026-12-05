#!/usr/bin/env python3
"""OpenUA-local runner: the ORIGINAL DOS "Forgotten Realms: Unlimited Adventures" (Windows only),
used to run a generated FRUA design as a runtime check ("Tier C-DOS"). Not OpenUA.

Status: LAUNCHER AND WORK-AREA TOOL, UNTESTED LIVE. playable: false. The synthetic tests in
tests/test_por_frua_dos.py replace every process and window call with a fake; nothing here was
run against a real DOSBox-X process or window by the tests.

What it does
  The retail install (G:\\Games\\Unlimited Adventures) is READ, never written. `prepare` copies it,
  minus the DOSBOX\\ folder and the GOG extras, into a work area under data/work. It places one
  design folder (an 8.3 NAME.DSN) beside HEIRS.DSN and TUTORIAL.DSN, and writes a DOSBox-X conf
  that mounts the copy as C: and runs START.BAT (the GOG launch line: ckit SB220 SI7 RB330).
  The work area is a COPY, not a DOSBox-X overlay: the copy is about 52 MB, the game can write its
  own files freely, and the retail folder never appears in any conf.

Subcommands (--out defaults to data/work/frua-dos; --install defaults to the retail folder)
  plan [--design DIR] [--out DIR] [--install DIR] [--replace]
                        Print what prepare would copy, refuse and write, and the conf text. It
                        writes nothing and lists or starts no process.
  prepare --design DIR [--out DIR] [--install DIR] [--replace]
                        Build the work area. Refuses a non-empty target unless --replace, and
                        --replace only works on a work area that carries this tool's marker file.
                        --replace deletes ONLY what prepare wrote (the owned set). Unknown files
                        and folders (screenshots, logs, notes) are kept in place; non-design files
                        inside a design folder are moved to replaced-extras-<timestamp>\\. SAVE\\
                        contents are moved aside and restored. Each design folder gets an empty
                        SAVE\\; retail SAVE\\ folders are never copied.
  start [--out DIR] [--visible] [--dry-run]
                        Run the checks (one DOSBox-X at a time), then launch with the work conf.
                        Default headless: no window at all, output=gamelink + GameLink master.
                        --visible opens a window, placed off-screen by launch_detached (it then
                        renders black for PrintWindow, so prefer headless).
  screenshot OUT.png [--out DIR]
                        Headless: the GameLink frame (por_gamelink). Visible: PrintWindow.
  keys KEY... [--out DIR] [--hold-ms N] [--pace-ms N] [--allow-host-hotkeys]
                        Headless: GameLink guest keys. Visible: PostMessage via por_dosbox_ui.
  stop [--out DIR] [--dry-run]
                        Stop only the PID in the run record, and only if that record was written
                        for THIS work area's conf.

Protection. The GOG autoexec shows a copy-protection notice that asks for an answer typed in-game.
This tool NEVER types a code word or a protection answer. `keys` sends only what the caller passes
on the command line. A person types any protection answer, at the keyboard or in a visible window.

Exit codes: 0 success or dry-run passed; 1 usage or environment error; 2 refused by a guard.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import os
import re
import shutil
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Set, Tuple

import por_dosbox_run as run
import por_dosbox_ui as ui
import por_gamelink as gl

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_ROOT = REPO_ROOT / "data"
DEFAULT_WORK = DATA_ROOT / "work" / "frua-dos"
FRUA_RETAIL_ROOT = r"G:\Games\Unlimited Adventures"
POR_RETAIL_ROOT = run.RETAIL_ROOT
TOOL_VERSION = "por_frua_dos/1"
MARKER_NAME = ".frua-dos-workarea.json"
MARKER_KIND = "por_frua_dos work area"
GAME_DIR_NAME = "game"
SAVE_NAME = "SAVE"
CONF_NAME = "frua-dos.conf"
# OWNED SET: what prepare writes into the work area. `prepare --replace` deletes exactly these and
# nothing else. Paths are work-relative, posix separators.
#   OWNED_TOP_FILES / OWNED_TOP_DIRS: the fixed top-level names prepare always writes.
#   Under game\ prepare records its own list in the marker ("owned_files" = the install files it
#   copied and the placed design's files; "owned_dirs" = the folders it created, including the
#   empty SAVE\ folders). A marker from before those lists existed falls back to recomputing them
#   (see owned_set). SAVE\ contents are never deleted: they are moved aside and restored.
# Everything else in the work area (screenshots, logs, notes, unknown files and folders) is kept in
# place and listed by `plan --replace`. A non-owned file inside a design folder (other than SAVE\)
# is moved to replaced-extras-<timestamp>\ instead of being deleted.
OWNED_TOP_FILES = (MARKER_NAME, CONF_NAME)
# START.DAT (game\START.DAT): the game's pointer to the design it loads. Same record as dsn.set_current:
# the design's NAME.DSN in mac-roman, zero padded to 34 bytes, then one flag byte (35 bytes). prepare
# writes it for the design it places, so a design is loaded without a hand-written pointer.
START_DAT_NAME = "START.DAT"
START_DAT_NAME_BYTES = 34
OWNED_TOP_DIRS = (GAME_DIR_NAME,)
EXTRAS_PREFIX = "replaced-extras-"
REQUIRED_INSTALL_ENTRIES = ("START.BAT", "CKIT.EXE", "ART", "DISK1", "HEIRS.DSN")
EXCLUDED_DIRS = ("DOSBOX", "__support", "cloud_saves")
EXCLUDED_FILES: Tuple[Tuple[str, str], ...] = (
    ("Manual.pdf", "manual (not needed to run)"),
    ("Refcard.pdf", "reference card (not needed to run)"),
    ("*.ico", "GOG icon"),
    ("goggame-*", "GOG Galaxy metadata"),
    ("*.hashdb", "GOG Galaxy metadata"),
    ("goglog.ini", "GOG metadata"),
    ("unins000.*", "GOG uninstaller"),
    ("*.lnk", "GOG shortcut"),
    ("dosbox_ua*.conf", "GOG DOSBox conf (this tool writes its own)"),
)
DESIGN_NAME = re.compile(r"^[A-Za-z0-9_\-]{1,8}\.DSN$", re.IGNORECASE)
DOS_FILE_NAME = re.compile(r"^[A-Za-z0-9_\-]{1,8}(\.[A-Za-z0-9_]{1,3})?$")

CONF_TEMPLATE = """[sdl]
fullscreen=false
fulldouble=false
windowresolution=original
output=surface
autolock=false
[dosbox]
language=
machine=svga_s3
captures=capture
memsize=16
working directory option=custom
working directory default={state}
saveslot=1
[render]
frameskip=0
aspect=true
scaler=normal2x
[cpu]
core=auto
cputype=auto
cycles=auto
[mixer]
nosound={nosound}
rate=44100
blocksize=1024
prebuffer=25
[midi]
mpu401=intelligent
mididevice={mididevice}
midiconfig=
[sblaster]
sbtype=sb16
sbbase=220
irq=7
dma=1
hdma=5
sbmixer=true
oplmode=auto
oplemu=default
oplrate=44100
[speaker]
pcspeaker=true
pcrate=44100
tandy=auto
disney=true
[joystick]
joysticktype=auto
timed=true
autofire=false
swap34=false
buttonwrap=false
[serial]
serial1=dummy
serial2=dummy
serial3=disabled
serial4=disabled
[dos]
xms=true
ems=true
umb=true
keyboardlayout=auto
[autoexec]
@echo off
mount c "{game}"
c:
START.BAT
"""


class Refused(Exception):
    """A guard said no. Nothing has been written, launched or stopped."""


@dataclass(frozen=True)
class FruaPaths(run.Paths):
    """run.Paths with the FRUA conf and work area. Exe, run dir and pid file are shared with
    por_dosbox_run, so only one DOSBox-X runs at a time across both harnesses."""

    retail_root: str = FRUA_RETAIL_ROOT
    data_root: Path = DATA_ROOT
    work_dir: Path = DEFAULT_WORK

    @property
    def conf(self) -> Path:
        return self.work_dir / CONF_NAME

    @property
    def game_dir(self) -> Path:
        return self.work_dir / GAME_DIR_NAME

    @property
    def marker(self) -> Path:
        return self.work_dir / MARKER_NAME


# ---------------------------------------------------------------- path helpers

def _norm(path) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(str(path))))


def _inside(child, parent) -> bool:
    c, p = _norm(child), _norm(parent)
    return c == p or c.startswith(p.rstrip("\\/") + os.sep)


def _is_link(path: Path) -> bool:
    is_junction = getattr(os.path, "isjunction", lambda _p: False)
    return os.path.islink(str(path)) or is_junction(str(path))


def _mb(n: int) -> str:
    return f"{n / 1048576:.1f} MB"


def _read_marker(paths: FruaPaths) -> Optional[dict]:
    """The marker dict, only if this tool wrote it (kind string checked, not just existence)."""
    if not paths.marker.is_file():
        return None
    try:
        data = json.loads(paths.marker.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("kind") == MARKER_KIND else None


def _marker_ok(paths: FruaPaths) -> bool:
    return _read_marker(paths) is not None


# ---------------------------------------------------------------- guards (no writes)

def work_dir_checks(paths: FruaPaths, roots: Sequence[object] = ()) -> List[run.Check]:
    work = paths.work_dir
    retail = [paths.retail_root, POR_RETAIL_ROOT, *roots]
    checks = [run.Check(
        "work dir under the data folder",
        _inside(work, paths.data_root) and _norm(work) != _norm(paths.data_root),
        f"{work} (must be inside {paths.data_root})")]
    hits = [str(r) for r in retail if _inside(work, r) or _inside(r, work)]
    checks.append(run.Check("work dir not inside or around a retail folder", not hits,
                            "ok" if not hits else "overlaps: " + "; ".join(hits)))
    checks.append(run.Check("work dir is not a link", not _is_link(work), str(work)))
    return checks


def design_checks(design: Path, install: Path) -> List[run.Check]:
    name = design.name
    checks = [run.Check("design is a folder", design.is_dir(), str(design))]
    checks.append(run.Check("design name is 8.3 NAME.DSN", bool(DESIGN_NAME.match(name)), name))
    clash = install.is_dir() and any(e.name.upper() == name.upper() for e in install.iterdir())
    checks.append(run.Check("design name does not clash with a base game folder", not clash,
                            name if not clash else f"{name} exists in the install"))
    if design.is_dir():
        entries = list(design.iterdir())
        files = [e for e in entries if e.is_file()]
        subdirs = [e for e in entries if e.is_dir()]
        bad = [e.name for e in files if not DOS_FILE_NAME.match(e.name)]
        ok = bool(files) and not subdirs and not bad
        checks.append(run.Check(
            "design is flat 8.3 files", ok,
            f"{len(files)} files, {sum(e.stat().st_size for e in files)} bytes"
            + (f"; subfolders: {[e.name for e in subdirs]}" if subdirs else "")
            + (f"; non-8.3 names: {bad}" if bad else "")))
    return checks


def install_checks(install: Path) -> List[run.Check]:
    if not install.is_dir():
        return [run.Check("retail install is a folder", False, str(install))]
    missing = [n for n in REQUIRED_INSTALL_ENTRIES if not (install / n).exists()]
    return [run.Check("retail install has the game files", not missing,
                      "all present" if not missing else "missing: " + ", ".join(missing))]


def prepare_checks(paths: FruaPaths, install: Path, design: Path, replace: bool) -> List[run.Check]:
    checks = install_checks(install)
    checks += design_checks(design, install)
    checks += work_dir_checks(paths, roots=(install,))
    work = paths.work_dir
    if work.exists() and not work.is_dir():
        checks.append(run.Check("work dir is a folder", False, str(work)))
        return checks
    nonempty = work.is_dir() and any(work.iterdir())
    if not nonempty:
        checks.append(run.Check("work dir is new or empty", True, str(work)))
    elif not replace:
        checks.append(run.Check("work dir is new or empty", False,
                                f"{work} is not empty; pass --replace to rebuild our own work area"))
    elif _marker_ok(paths):
        checks.append(run.Check("--replace only on our work area", True,
                                f"marker {MARKER_NAME} present"))
    else:
        checks.append(run.Check("--replace only on our work area", False,
                                f"no {MARKER_NAME} from this tool in {work}; refusing to delete"))
    checks.append(run.Check("install and work dir do not overlap",
                            not (_inside(install, work) or _inside(work, install)),
                            f"{install} / {work}"))
    clashes = _save_clashes(paths)
    checks.append(run.Check(
        "kept SAVE folders do not clash with the work copy", not clashes,
        "ok" if not clashes else
        f"already kept in {saves_dir_for(work)}: {clashes}; move them away first"))
    return checks


# ---------------------------------------------------------------- install scan and conf

@dataclass(frozen=True)
class CopyPlan:
    dirs: Tuple[str, ...]
    files: Tuple[Tuple[str, int], ...]
    excluded: Tuple[Tuple[str, str], ...]

    @property
    def total_bytes(self) -> int:
        return sum(size for _, size in self.files)


def _excluded_reason(name: str) -> Optional[str]:
    upper = name.upper()
    for pattern, reason in EXCLUDED_FILES:
        if fnmatch.fnmatchcase(upper, pattern.upper()):
            return reason
    return None


def scan_install(install: Path) -> CopyPlan:
    """Read-only walk of the install. Top-level DOSBOX/, __support/, cloud_saves/ and the GOG
    extras are excluded; everything else is copied, so an unknown file is kept, not dropped."""
    dirs: List[str] = []
    files: List[Tuple[str, int]] = []
    excluded: List[Tuple[str, str]] = []
    excluded_dirs = {d.upper() for d in EXCLUDED_DIRS}
    for root, subdirs, names in os.walk(install):
        here = Path(root)
        at_top = here == install
        keep: List[str] = []
        for d in sorted(subdirs):
            src = here / d
            rel = src.relative_to(install).as_posix()
            if _is_link(src):
                raise Refused(f"link in install, refusing to copy: {src}")
            if at_top and d.upper() in excluded_dirs:
                excluded.append((rel + "/", "GOG/DOSBox extra folder"))
                continue
            if d.upper() == SAVE_NAME:
                excluded.append((rel + "/", "retail save folder: never copied"))
                continue
            keep.append(d)
            dirs.append(rel)
        subdirs[:] = keep
        for f in sorted(names):
            src = here / f
            rel = src.relative_to(install).as_posix()
            if _is_link(src):
                raise Refused(f"link in install, refusing to copy: {src}")
            reason = _excluded_reason(f) if at_top else None
            if reason:
                excluded.append((rel, reason))
            else:
                files.append((rel, src.stat().st_size))
    return CopyPlan(tuple(dirs), tuple(files), tuple(excluded))


def saves_dir_for(work_dir: Path) -> Path:
    """Where `prepare --replace` keeps the SAVE\\ contents of the work copy while it rebuilds.
    A sibling of the work area (like the state folder), so --replace never deletes it. Content
    kept here goes back into the design folder of the same name on the next prepare."""
    return work_dir.parent / (work_dir.name + "-saves")


def design_folders(game: Path) -> List[Path]:
    if not game.is_dir():
        return []
    found = [e for e in game.iterdir() if e.is_dir() and DESIGN_NAME.match(e.name)]
    return sorted(found, key=lambda p: p.name.upper())


def save_folders_for(plan: "CopyPlan", design_name: Optional[str]) -> List[str]:
    """Design folders that prepare gives an empty SAVE\\: the top-level NAME.DSN folders of the
    install, plus the design being placed."""
    names = [d for d in plan.dirs if "/" not in d and DESIGN_NAME.match(d)]
    if design_name and DESIGN_NAME.match(design_name):
        names.append(design_name)
    return sorted(set(names), key=str.upper)


def ensure_save_folders(game: Path) -> List[str]:
    """An empty SAVE\\ in every design folder. Nothing is copied into it from the retail install."""
    for d in design_folders(game):
        (d / SAVE_NAME).mkdir(exist_ok=True)
    return [d.name for d in design_folders(game)]


def _save_clashes(paths: "FruaPaths") -> List[str]:
    """Design names whose SAVE\\ is in the work copy AND is already kept aside by an earlier --replace."""
    keep = saves_dir_for(paths.work_dir)
    return [d.name for d in design_folders(paths.game_dir)
            if (d / SAVE_NAME).is_dir() and (keep / d.name / SAVE_NAME).exists()]


def state_dir_for(work_dir: Path) -> Path:
    """DOSBox-X working directory for this work area (save states land in its save/ folder).
    A sibling of the work area, so `prepare --replace` never deletes a user-made state, and separate
    from the PoR harness folder, so FRUA slot 1 cannot overwrite the PoR slot-1 state."""
    return work_dir.parent / (work_dir.name + "-state")


# AUDIO. The default ("mute") is silent: DOSBox-X still EMULATES the sound card and MIDI device
# (nosound: "sound is still emulated though"; the game's sound-card detection and timing are
# unchanged), only the host output is dropped. "on" is the old conf: host sound and the Windows
# MIDI synth. Every other line of the conf is the same in both modes.
AUDIO_MODES = ("mute", "on")
AUDIO_VALUES = {
    "mute": {"nosound": "true", "mididevice": "none"},
    "on": {"nosound": "false", "mididevice": "default"},
}


def render_conf(game_dir: Path, audio: str = "mute") -> str:
    if audio not in AUDIO_VALUES:
        raise ValueError(f"audio must be one of {AUDIO_MODES}, not {audio!r}")
    text = CONF_TEMPLATE.format(game=str(game_dir), state=str(state_dir_for(game_dir.parent)),
                                **AUDIO_VALUES[audio])
    return text.replace("\n", "\r\n")


def autoexec_lines(text: str) -> List[str]:
    lines: List[str] = []
    in_section = False
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("["):
            in_section = line.lower() == "[autoexec]"
            continue
        if in_section and line and line[0] not in "#;":
            lines.append(line)
    return lines


def conf_checks(paths: FruaPaths) -> List[run.Check]:
    if not paths.conf.is_file():
        return [run.Check("work conf autoexec is the generated one", False,
                          f"{paths.conf} missing")]
    text = paths.conf.read_text(encoding="utf-8", errors="replace")
    expected = autoexec_lines(render_conf(paths.game_dir))
    actual = autoexec_lines(text)
    checks = [run.Check(
        "work conf autoexec is the generated one (mount, c:, START.BAT only)",
        actual == expected,
        "matches" if actual == expected else f"autoexec is {actual!r}")]
    mentions = [r for r in (paths.retail_root, POR_RETAIL_ROOT)
                if r.lower() in text.lower()]
    checks.append(run.Check("work conf never names a retail folder", not mentions,
                            "ok" if not mentions else "names: " + "; ".join(mentions)))
    return checks


def start_checks(paths: FruaPaths, processes: Sequence[run.Process]) -> List[run.Check]:
    checks = run.start_checks(paths, list(processes))
    checks += work_dir_checks(paths)
    checks.append(run.Check("work area marker from this tool", _marker_ok(paths), str(paths.marker)))
    checks.append(run.Check("game folder present", paths.game_dir.is_dir(), str(paths.game_dir)))
    checks += conf_checks(paths)
    return checks


# ---------------------------------------------------------------- prepare

@dataclass(frozen=True)
class ReplacePlan:
    """What `prepare --replace` does to the work area. Computed read-only; `plan` prints it and
    `_execute_replace` carries it out, so the two cannot disagree."""
    delete_files: Tuple[str, ...]   # owned files: deleted
    delete_dirs: Tuple[str, ...]    # owned or extra folders: removed once empty, deepest first
    saves: Tuple[str, ...]          # SAVE\ files: moved aside and restored, never deleted
    extras: Tuple[str, ...]         # non-owned files inside a design folder: moved to the extras folder
    extra_dirs: Tuple[str, ...]     # non-owned folders inside a design folder (emptied by the move)
    kept: Tuple[str, ...]           # unknown files: left in place
    kept_dirs: Tuple[str, ...]      # unknown folders: left in place
    legacy: bool                    # marker had no owned lists; the owned set was recomputed


def _under(rel: str, base: str) -> bool:
    return rel == base or rel.startswith(base + "/")


def _work_entries(work: Path) -> Tuple[Set[str], Set[str]]:
    """Every file and folder under the work area, work-relative. Read only."""
    files: Set[str] = set()
    dirs: Set[str] = set()
    if not work.is_dir():
        return files, dirs
    for root, subdirs, names in os.walk(work):
        here = Path(root)
        dirs.update((here / d).relative_to(work).as_posix() for d in subdirs)
        files.update((here / f).relative_to(work).as_posix() for f in names)
    return files, dirs


def start_dat_bytes(design_name: str) -> bytes:
    """The START.DAT record that makes the game load design_name (a NAME.DSN folder in the work copy)."""
    name = design_name.encode("mac-roman", "replace")
    if not name or len(name) > START_DAT_NAME_BYTES:
        raise ValueError("design name %r does not fit START.DAT" % design_name)
    return name + b"\x00" * (START_DAT_NAME_BYTES - len(name)) + b"\x00"


def owned_set(paths: FruaPaths, install: Path, design: Optional[Path]) -> Tuple[Set[str], Set[str], bool]:
    """(owned files, owned folders, legacy) as work-relative posix paths. Read only.
    The marker's lists are what prepare wrote. A marker without them (built before the lists were
    recorded) gets the same lists recomputed from the install and the design, which is what
    prepare would write today."""
    marker = _read_marker(paths) or {}
    files = marker.get("owned_files")
    dirs = marker.get("owned_dirs")
    legacy = not (isinstance(files, list) and isinstance(dirs, list))
    if legacy:
        plan = scan_install(install) if install.is_dir() else CopyPlan((), (), ())
        files = [f"{GAME_DIR_NAME}/{rel}" for rel, _ in plan.files]
        if design is not None:
            files += [f"{GAME_DIR_NAME}/{START_DAT_NAME}"]
        dirs = [GAME_DIR_NAME] + [f"{GAME_DIR_NAME}/{d}" for d in plan.dirs]
        if design is not None and design.is_dir():
            files += [f"{GAME_DIR_NAME}/{design.name}/{e.name}"
                      for e in design.iterdir() if e.is_file()]
            dirs += [f"{GAME_DIR_NAME}/{design.name}"]
        dirs += [f"{GAME_DIR_NAME}/{n}/{SAVE_NAME}" for n in save_folders_for(
            plan, design.name if design is not None else None)]
    return (set(files) | set(OWNED_TOP_FILES), set(dirs) | set(OWNED_TOP_DIRS), legacy)


def replace_plan(paths: FruaPaths, install: Path, design: Path) -> ReplacePlan:
    """Decide what --replace deletes, keeps and moves. Reads the work area and the marker only."""
    work = paths.work_dir
    files, dirs = _work_entries(work)
    owned_files, owned_dirs, legacy = owned_set(paths, install, design)
    tops = [f"{GAME_DIR_NAME}/{d.name}" for d in design_folders(paths.game_dir)]
    save_bases = [f"{t}/{SAVE_NAME}" for t in tops]

    def in_save(rel: str) -> bool:
        return any(_under(rel.upper(), b.upper()) for b in save_bases)

    saves = sorted(f for f in files if in_save(f))
    save_dirs = {d for d in dirs if in_save(d)}
    extras: Set[str] = set()
    extra_dirs: Set[str] = set()
    for t in tops:  # every top-level NAME.DSN folder is a design folder, as ensure_save_folders sees it
        extras.update(f for f in files
                      if _under(f, t) and not in_save(f) and f not in owned_files)
        extra_dirs.update(d for d in dirs
                          if d != t and _under(d, t) and not in_save(d) and d not in owned_dirs)
    delete_files = sorted(f for f in files if f in owned_files and not in_save(f))
    gone_files = set(delete_files) | extras | set(saves)
    kept = sorted(files - gone_files)

    # A folder goes only when it is empty after the files above are gone. Simulate it, deepest first.
    children: Dict[str, List[str]] = {}
    for e in files | dirs:
        children.setdefault(e.rsplit("/", 1)[0] if "/" in e else "", []).append(e)
    gone_dirs = set(save_dirs)
    candidates = {d for d in dirs if (d in owned_dirs or d in extra_dirs) and d not in save_dirs}
    for d in sorted(candidates, key=lambda p: p.count("/"), reverse=True):
        if all(k in gone_files or k in gone_dirs for k in children.get(d, [])):
            gone_dirs.add(d)
    delete_dirs = sorted(gone_dirs - save_dirs, key=lambda p: (-p.count("/"), p))
    kept_dirs = sorted(d for d in dirs - gone_dirs if d not in owned_dirs)
    return ReplacePlan(
        delete_files=tuple(delete_files), delete_dirs=tuple(delete_dirs),
        saves=tuple(saves), extras=tuple(sorted(extras)), extra_dirs=tuple(sorted(extra_dirs)),
        kept=tuple(kept), kept_dirs=tuple(kept_dirs), legacy=legacy)


def _execute_replace(paths: FruaPaths, rp: ReplacePlan) -> dict:
    """Carry out a ReplacePlan: SAVE\\ moved aside, non-owned design files moved to the extras
    folder, owned files deleted, owned folders removed only if empty. Nothing else is touched."""
    work = paths.work_dir
    stashed = _stash_saves(paths.game_dir, saves_dir_for(work))
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    extras_dir = work / f"{EXTRAS_PREFIX}{stamp}" if rp.extras else None
    for rel in rp.extras:
        dst = extras_dir / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(work / rel), str(dst))
    for rel in rp.delete_files:
        (work / rel).unlink()
    not_empty: List[str] = []
    for rel in rp.delete_dirs:
        folder = work / rel
        if folder.is_dir():
            try:
                folder.rmdir()
            except OSError:
                not_empty.append(rel)
    return {"saves_moved_aside": stashed,
            "extras_folder": str(extras_dir) if extras_dir else None,
            "extras_moved": list(rp.extras),
            "deleted_files": len(rp.delete_files),
            "deleted_dirs": [d for d in rp.delete_dirs if d not in not_empty],
            "kept_in_place": list(rp.kept),
            "kept_dirs_in_place": list(rp.kept_dirs),
            "owned_folders_not_empty": not_empty}


def prepare(paths: FruaPaths, install: Path, design: Path, replace: bool,
            audio: str = "mute") -> dict:
    checks = prepare_checks(paths, install, design, replace)
    bad = run.failed(checks)
    if bad:
        raise Refused("; ".join(f"{c.name}: {c.detail}" for c in bad))
    plan = scan_install(install)
    work = paths.work_dir
    keep = saves_dir_for(work)
    design_files = sorted(e for e in design.iterdir() if e.is_file())
    removed = {"saves_moved_aside": [], "extras_folder": None, "extras_moved": [],
               "deleted_files": 0, "deleted_dirs": [], "kept_in_place": [],
               "kept_dirs_in_place": [], "owned_folders_not_empty": []}
    if work.is_dir() and any(work.iterdir()):
        if not _marker_ok(paths):  # re-checked at the moment of deletion
            raise Refused(f"no marker from this tool in {work}; refusing to delete")
        removed = _execute_replace(paths, replace_plan(paths, install, design))
    work.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).isoformat(timespec="seconds")
    owned_files = sorted([f"{GAME_DIR_NAME}/{rel}" for rel, _ in plan.files]
                         + [f"{GAME_DIR_NAME}/{design.name}/{f.name}" for f in design_files]
                         + [f"{GAME_DIR_NAME}/{START_DAT_NAME}"])
    owned_dirs = sorted({GAME_DIR_NAME, f"{GAME_DIR_NAME}/{design.name}"}
                        | {f"{GAME_DIR_NAME}/{d}" for d in plan.dirs})
    marker = {"kind": MARKER_KIND, "tool": TOOL_VERSION, "status": "preparing",
              "created": stamp, "design": design.name, "install_source": str(install),
              "copied_files": len(plan.files), "copied_bytes": plan.total_bytes,
              "excluded": [{"path": p, "reason": r} for p, r in plan.excluded],
              "owned_files": owned_files, "owned_dirs": owned_dirs}
    paths.marker.write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
    game = paths.game_dir
    game.mkdir(parents=True, exist_ok=True)
    for rel in plan.dirs:
        (game / rel).mkdir(parents=True, exist_ok=True)
    for rel, _size in plan.files:
        shutil.copyfile(install / rel, game / rel)  # new file: writable, no read-only copy
    target = game / design.name
    target.mkdir()
    for src in design_files:
        shutil.copyfile(src, target / src.name)
    (game / START_DAT_NAME).write_bytes(start_dat_bytes(design.name))
    save_folders = ensure_save_folders(game)
    restored, kept_aside = _restore_saves(game, keep)
    state_dir_for(work).mkdir(parents=True, exist_ok=True)
    paths.conf.write_bytes(render_conf(game, audio).encode("utf-8"))
    marker.update(status="ready", design_files=len(design_files),
                  design_bytes=sum(f.stat().st_size for f in design_files),
                  save_folders=save_folders,
                  owned_dirs=sorted(set(owned_dirs) | {f"{GAME_DIR_NAME}/{n}/{SAVE_NAME}"
                                                      for n in save_folders}))
    paths.marker.write_text(json.dumps(marker, indent=2) + "\n", encoding="utf-8")
    result = {"work_dir": str(work), "conf": str(paths.conf), "game_dir": str(game),
              "audio": audio,
              "design": str(target), "copied_files": len(plan.files),
              "copied_bytes": plan.total_bytes, "copied_size": _mb(plan.total_bytes),
              "design_files": len(design_files), "excluded": list(plan.excluded),
              "save_folders": save_folders, "saves_restored": restored,
              "saves_still_kept_aside": kept_aside}
    result.update(removed)
    return result


def _stash_saves(game: Path, keep: Path) -> List[str]:
    """Move each SAVE\\ of the work copy into the keep folder, under its design name."""
    moved: List[str] = []
    for d in design_folders(game):
        src = d / SAVE_NAME
        if src.is_dir():
            (keep / d.name).mkdir(parents=True, exist_ok=True)
            shutil.move(str(src), str(keep / d.name / SAVE_NAME))
            moved.append(d.name)
    return moved


def _restore_saves(game: Path, keep: Path) -> Tuple[List[str], List[str]]:
    """Put kept SAVE contents back into the design folder of the same name. A kept SAVE with no
    matching design folder stays in the keep folder and is reported; nothing is deleted."""
    restored: List[str] = []
    left: List[str] = []
    if not keep.is_dir():
        return restored, left
    for d in sorted(keep.iterdir(), key=lambda p: p.name.upper()):
        kept = d / SAVE_NAME
        if not (d.is_dir() and kept.is_dir()):
            continue
        design_dir = game / d.name
        if design_dir.is_dir() and DESIGN_NAME.match(d.name):
            target = design_dir / SAVE_NAME
            target.mkdir(exist_ok=True)
            for child in kept.iterdir():
                shutil.move(str(child), str(target / child.name))
            kept.rmdir()
            if not any(d.iterdir()):
                d.rmdir()
            restored.append(d.name)
        else:
            left.append(str(kept))
    if keep.is_dir() and not any(keep.iterdir()):
        keep.rmdir()
    return restored, left


# ---------------------------------------------------------------- run record and process

def owned_record(paths: FruaPaths) -> dict:
    """The run record, but only if it was written for THIS work area's conf."""
    if not paths.pid_file.is_file():
        raise FileNotFoundError(f"no run record at {paths.pid_file}")
    record = json.loads(paths.pid_file.read_text(encoding="utf-8"))
    if not isinstance(record, dict) or _norm(record.get("conf", "")) != _norm(paths.conf):
        raise Refused(f"{paths.pid_file} was not written for {paths.conf}; not ours to touch")
    return record


def build_argv(paths: FruaPaths, visible: bool) -> List[str]:
    """Only -conf and the startup flags. Every other setting lives in the work conf."""
    argv = [str(paths.exe), "-conf", str(paths.conf)]
    if visible:
        argv += ["-fastlaunch", "-nopromptfolder"]
    else:
        argv += ["-noconsole", "-fastlaunch", "-nopromptfolder"]
        # Headless = no window at all (docs/dos-runs-desktop-safety.md). GameLink publishes the
        # frame and takes keys through shared memory, so screenshot and keys work without one.
        for option in run.SET_OPTIONS:
            argv += ["-set", option]
    return argv


def start_process(paths: FruaPaths, lister: Callable[[], List[run.Process]],
                  launcher: Callable[..., int], visible: bool) -> Tuple[List[run.Check], Optional[dict]]:
    checks = start_checks(paths, lister())
    if run.failed(checks):
        return checks, None
    argv = build_argv(paths, visible)
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    log_path = paths.run_dir / f"frua-dosbox-x-{stamp}.log"
    started = datetime.now(timezone.utc).isoformat(timespec="seconds")
    env = run.child_env(run.build_env_overrides(visible))
    pid = launcher(argv, env, paths.dbx_dir, log_path, visible=visible)
    record = {"pid": pid, "command": argv, "started": started, "conf": str(paths.conf),
              "work_dir": str(paths.work_dir), "visible": visible, "log": str(log_path),
              "tool": TOOL_VERSION}
    paths.run_dir.mkdir(parents=True, exist_ok=True)
    paths.pid_file.write_text(json.dumps(record, indent=2) + "\n", encoding="utf-8")
    return checks, {**record, "log": str(log_path)}


# ---------------------------------------------------------------- commands

def _print_checks(checks: Sequence[run.Check]) -> None:
    for c in checks:
        print(f"  [{'PASS' if c.ok else 'FAIL'}] {c.name}: {c.detail}")


def cmd_plan(paths: FruaPaths, install: Path, design: Optional[Path], replace: bool,
             audio: str = "mute") -> int:
    print("por_frua_dos plan (nothing written, no process listed or started)")
    print(f"install (read only): {install}")
    print(f"work area:           {paths.work_dir}")
    print(f"conf:                {paths.conf}")
    print(f"game copy:           {paths.game_dir}")
    if install.is_dir():
        plan = scan_install(install)
        print(f"copy:                {len(plan.files)} files, {_mb(plan.total_bytes)} "
              f"({plan.total_bytes} bytes), {len(plan.dirs)} folders")
        for rel, reason in plan.excluded:
            print(f"  excluded: {rel} ({reason})")
    if design is None:
        checks = [run.Check("design", False, "not given (prepare needs --design DIR)")]
    else:
        checks = prepare_checks(paths, install, design, replace)
    print("prepare checks:")
    _print_checks(checks)
    print("start command (run by `start`, after its process checks):")
    print("  " + subprocess.list2cmdline(build_argv(paths, False)))
    print("  env (added): SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy (headless) / none (--visible)")
    print("conf written by prepare:")
    for line in render_conf(paths.game_dir, audio).splitlines():
        print("  " + line)
    if install.is_dir():
        folders = save_folders_for(scan_install(install),
                                   design.name if design is not None else None)
        print("SAVE folders:        empty SAVE\\ in each design folder: " + ", ".join(folders))
        print("                     nothing is copied from a retail SAVE\\ folder")
    print("--replace SAVE:      SAVE\\ contents in the work copy are moved to "
          f"{saves_dir_for(paths.work_dir)} and restored, never deleted")
    if replace:
        _print_replace_plan(paths, install, design)
    print("start checks (other DOSBox-X, run record, conf) are NOT run by plan.")
    return 0 if not run.failed(checks) else 2


def _print_replace_plan(paths: FruaPaths, install: Path, design: Optional[Path]) -> None:
    """What `prepare --replace` would delete, keep and move. Read only; nothing is written."""
    work = paths.work_dir
    print("--replace plan (read only; deletes only what prepare wrote, keeps everything else):")
    files, dirs = _work_entries(work)
    if not files and not dirs:
        print("  work area is empty or missing: nothing to replace")
        return
    if design is None or not install.is_dir():
        print("  not shown: needs --design DIR and the retail install")
        return
    if not _marker_ok(paths):
        print(f"  not shown: no {MARKER_NAME} from this tool in {work}; prepare would refuse")
        return
    rp = replace_plan(paths, install, design)
    print("  owned set: " + ("recomputed (marker predates the owned lists)" if rp.legacy
                             else "from the marker's owned_files / owned_dirs"))
    print(f"  DELETE (owned by prepare): {len(rp.delete_files)} files, {len(rp.delete_dirs)} folders")
    for rel in rp.delete_files:
        print("    " + rel)
    for rel in rp.delete_dirs:
        print("    " + rel + "/  (folder, only once empty)")
    print(f"  KEEP SAVE contents (moved aside, then restored): {len(rp.saves)} files")
    for rel in rp.saves:
        print("    " + rel)
    print(f"  KEEP in place (unknown, not made by prepare): {len(rp.kept)} files, "
          f"{len(rp.kept_dirs)} folders")
    for rel in rp.kept:
        print("    " + rel)
    for rel in rp.kept_dirs:
        print("    " + rel + "/")
    if rp.extras or rp.extra_dirs:
        print(f"  MOVE to {work / (EXTRAS_PREFIX + '<timestamp>')} "
              f"(not design files, inside a design folder): {len(rp.extras)} files, "
              f"{len(rp.extra_dirs)} folders")
        for rel in rp.extras:
            print("    " + rel)
        for rel in rp.extra_dirs:
            print("    " + rel + "/")
    else:
        print("  MOVE to the extras folder: nothing")


def cmd_prepare(paths: FruaPaths, install: Path, design: Path, replace: bool,
                audio: str = "mute") -> int:
    result = prepare(paths, install, design, replace, audio)
    print(json.dumps(result, indent=2, default=str))
    print("prepared. Protection: a person types any code word in-game; this tool never does.")
    return 0


def cmd_start(paths: FruaPaths, lister, launcher, dry_run: bool, visible: bool) -> int:
    if dry_run:
        checks = start_checks(paths, lister())
        print("start checks:")
        _print_checks(checks)
        if run.failed(checks):
            return 2
        print("dry-run: would launch: " + subprocess.list2cmdline(build_argv(paths, visible)))
        print("dry-run: nothing launched, no run record written")
        return 0
    try:
        checks, record = start_process(paths, lister, launcher, visible)
    except run.DesktopWindowRefused as exc:
        print(str(exc), file=sys.stderr)
        return 2
    if record is None:
        for c in run.failed(checks):
            print(f"refused: {c.name}: {c.detail}", file=sys.stderr)
        return 2
    print(json.dumps(record, indent=2))
    return 0


def _inside_retail(out: Path, roots: Sequence[str]) -> Optional[str]:
    for root in roots:
        if _inside(out, root):
            return f"{out} is inside a retail folder ({root})"
    return None


def cmd_screenshot(paths: FruaPaths, out: Path, lister) -> int:
    if out.suffix.lower() != ".png":
        print("refused: screenshot output must end in .png", file=sys.stderr)
        return 2
    reason = _inside_retail(out, (paths.retail_root, POR_RETAIL_ROOT))
    if reason:
        print(f"refused: {reason}", file=sys.stderr)
        return 2
    if _inside(out, paths.game_dir):
        print(f"refused: {out} is inside {paths.game_dir}, the copy that --replace rewrites. "
              f"Keep evidence outside the work area, e.g. data/work/frua-dos-shots/",
              file=sys.stderr)
        return 2
    record = owned_record(paths)
    if record.get("visible") is False:   # headless run: GameLink
        return gl.main(["--pid", str(record["pid"]), "screenshot", str(out)])
    return ui.main(["--pid", str(record["pid"]), "window-shot", str(out)],
                   paths=paths, lister=lister)


def cmd_keys(paths: FruaPaths, keys: Sequence[str], hold_ms: float, pace_ms: float,
             allow_host_hotkeys: bool, lister) -> int:
    record = owned_record(paths)
    if record.get("visible") is False:   # headless run: GameLink
        # GameLink keys reach the guest only; they cannot press a DOSBox-X host hotkey
        # (docs/por-runtime-harness.md V1), so --allow-host-hotkeys has nothing to allow here.
        return gl.main(["--pid", str(record["pid"]), "press", *keys,
                        "--hold", str(hold_ms / 1000.0), "--pace", str(pace_ms / 1000.0)])
    argv = ["--pid", str(record["pid"]), "key", *keys,
            "--hold-ms", str(hold_ms), "--pace-ms", str(pace_ms)]
    if allow_host_hotkeys:
        argv.append("--allow-host-hotkeys")
    return ui.main(argv, paths=paths, lister=lister)


def cmd_stop(paths: FruaPaths, lister, killer, dry_run: bool,
             sleep: Callable[[float], None], clock: Callable[[], float]) -> int:
    if not paths.pid_file.is_file():
        print(f"no run record at {paths.pid_file}; nothing to stop", file=sys.stderr)
        return 1
    owned_record(paths)  # refuses a record written by another harness
    return run.cmd_stop(paths, lister, killer, dry_run, sleep=sleep, clock=clock)


# ---------------------------------------------------------------- CLI

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = parser.add_subparsers(dest="command", required=True)

    def work(p: argparse.ArgumentParser) -> None:
        p.add_argument("--out", metavar="DIR", default=str(DEFAULT_WORK),
                       help=f"work area (default {DEFAULT_WORK}); must be inside data/")

    def audio(p: argparse.ArgumentParser) -> None:
        p.add_argument("--audio", choices=AUDIO_MODES, default="mute",
                       help="mute (default): silent output, sound still emulated; "
                            "on: the old conf with host sound and the Windows MIDI synth")

    def install(p: argparse.ArgumentParser) -> None:
        p.add_argument("--install", metavar="DIR", default=FRUA_RETAIL_ROOT,
                       help="retail install, read only (default: the GOG folder)")

    plan = sub.add_parser("plan", help="print what would be done; writes nothing, starts nothing")
    work(plan)
    install(plan)
    plan.add_argument("--design", metavar="DIR", default=None)
    plan.add_argument("--replace", action="store_true",
                      help="also list exactly what prepare --replace would delete, keep and move")
    audio(plan)
    prep = sub.add_parser("prepare", help="build the isolated work area")
    work(prep)
    install(prep)
    prep.add_argument("--design", metavar="DIR", required=True,
                      help="design folder NAME.DSN (8.3 name)")
    prep.add_argument("--replace", action="store_true",
                      help="rebuild the owned files only; unknown files are kept (see plan --replace)")
    audio(prep)
    start = sub.add_parser("start", help="launch DOSBox-X with the work conf, after checks")
    work(start)
    start.add_argument("--visible", action="store_true",
                       help="visible window, placed off-screen (no SDL dummy). Default headless: "
                            "no window; screenshot and keys go through GameLink")
    start.add_argument("--dry-run", action="store_true")
    shot = sub.add_parser("screenshot", help="GameLink frame (headless) or PrintWindow (visible) to a PNG")
    shot.add_argument("output", type=Path)
    work(shot)
    keys = sub.add_parser("keys", help="post the given keys to our window (never a code word)")
    keys.add_argument("keys", nargs="+", metavar="KEY", help="e.g. enter, left, a")
    work(keys)
    keys.add_argument("--hold-ms", type=float, default=ui.DEFAULT_HOLD_MS)
    keys.add_argument("--pace-ms", type=float, default=ui.DEFAULT_PACE_MS)
    keys.add_argument("--allow-host-hotkeys", action="store_true",
                      help="allow DOSBox-X host keys (ctrl+f9, alt+f4, f11); off by default")
    stop = sub.add_parser("stop", help="stop only the PID recorded for this work area")
    work(stop)
    stop.add_argument("--dry-run", action="store_true")
    return parser


def main(argv: Optional[Sequence[str]] = None, *,
         dbx_dir: Optional[Path] = None, data_root: Optional[Path] = None,
         lister: Optional[Callable[[], List[run.Process]]] = None,
         launcher: Optional[Callable[..., int]] = None,
         killer: Optional[Callable[[int, bool], int]] = None,
         sleep: Callable[[float], None] = time.sleep,
         clock: Callable[[], float] = time.monotonic) -> int:
    """dbx_dir and data_root default to the repo's; tests pass temporary folders so that no real
    DOSBox-X run record or data folder is ever read or written."""
    args = build_parser().parse_args(argv)
    lister = lister or run.list_processes_windows
    launcher = launcher or run.launch_detached
    killer = killer or run.kill_pid
    paths = FruaPaths(dbx_dir=Path(os.path.abspath(dbx_dir)) if dbx_dir else run.DBX_DIR,
                      data_root=Path(os.path.abspath(data_root)) if data_root else DATA_ROOT,
                      work_dir=Path(os.path.abspath(args.out)))
    install = Path(os.path.abspath(getattr(args, "install", FRUA_RETAIL_ROOT)))
    try:
        if args.command == "plan":
            design = Path(os.path.abspath(args.design)) if args.design else None
            return cmd_plan(paths, install, design, args.replace, args.audio)
        if args.command == "prepare":
            return cmd_prepare(paths, install, Path(os.path.abspath(args.design)), args.replace,
                               args.audio)
        if args.command == "start":
            return cmd_start(paths, lister, launcher, args.dry_run, args.visible)
        if args.command == "screenshot":
            return cmd_screenshot(paths, Path(os.path.abspath(args.output)), lister)
        if args.command == "keys":
            return cmd_keys(paths, args.keys, args.hold_ms, args.pace_ms,
                            args.allow_host_hotkeys, lister)
        if args.command == "stop":
            return cmd_stop(paths, lister, killer, args.dry_run, sleep, clock)
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    except FileNotFoundError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    except (RuntimeError, OSError, ValueError, KeyError, shutil.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    sys.exit(main())
