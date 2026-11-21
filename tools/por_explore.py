#!/usr/bin/env python3
"""OpenUA-local adaptive explorer for the Pool of Radiance DOSBox-X harness.

Status: EXPLORER, UNTESTED LIVE. playable: false, observation_only: true. Synthetic tests only in
tests/test_por_explore.py; nothing here was run against a real DOSBox-X by the tests.

What it does (every step reuses an existing tool; nothing is shelled out):
  1. Validate the arguments, the save letter and the install folder. Refusals start nothing.
     The GEO blocks of the install are indexed read-only BEFORE anything is started.
  2. Start mode: a visible DOSBox-X this tool launches (por_dosbox_run.start_process), waits for
     GameLink and the menu (por_m1_capture waits). Attach mode (--no-start --pid N): the PID must be
     our dosbox-x.exe (por_dosbox_ui.check_identity); it is never started and never stopped.
  3. load-state for --slot (por_dosbox_ui.load_state), then the preamble of por_survey.PREAMBLES for
     the save letter (a -> load-save-a, j -> load-save-j), with the same waits.
  4. Iterative DFS over the reachable cells of the area the save is in (no recursion). Each visited
     cell gets four first-person views, one per facing, read through GameLink (position at
     0x1B4AD, the decoded GEO block at 0x3DA10) and the window capture (por_view_tiles decodes the
     88x88 view at frame (24,24)). Facings are N=0, E=2, S=4, W=6; `left` turns (facing - 2 mod 8)
     and `up` moves one cell forward. The move deltas are MEASURED from the first successful move in
     each facing, not assumed. Every return is a verified move back onto the parent cell.
  5. Anomalies stop the walk at once (no further keys): position unreadable, a move that is not
     exactly one cell, a facing that is not the turn model, a position outside the 16x16 grid, a
     return that does not reach the parent, a turn whose facing never changes after TURN_ATTEMPTS
     presses of `left` (a dropped key is re-sent, a wrong facing is not), or a frame that cannot be
     decoded. A GEO block change stops the walk with status "area-change" (exit 0): the
     orchestrator decides what to do.
     Encounters: right after the preamble the bottom 8 EGA rows (192..199, the exploration menu
     "AREA CAST VIEW ENCAMP SEARCH LOOK") are kept as the reference, as an INK MASK (a pixel
     that is not index 0 is ink; the colours are ignored). After every `left` and `up` the same
     rows are compared again by mask. A different mask is an ABNORMAL screen (an encounter: the
     combat menu, a monster in the view; the arrow keys are ignored). Then the window is saved as
     shots/abnormal-NN.png (before any key). Then up to DISMISS_ROUNDS (3) rounds of the keys
     DISMISS_KEYS = (`f`, `e`), one press each, in that order: at most 6 presses. Each press is
     labelled key+round (f1, e1, f2, e2, f3, e3), followed by a wait (DISMISS_WAIT_S: 2.0 s after
     `f`, 3.0 s after `e`), a mask check and a capture saved as shots/abnormal-NN-after-LABEL.png.
     The chain STOPS at once when the menu is back, so no key is pressed on a normal screen (`e`
     there is ENCAMP). Per press, `changed[label]` says whether the screen changed by that press
     (its mask differs from the mask just before it), and mask_diff_after[label] is the number of
     differing ink-mask pixels against the menu. `f` (FLEE) that changed the screen ends an
     encounter (event encounter-flee); `e` (EXIT) that changed the screen ends a LOCKED DOOR prompt
     ("LOCKED.  BASH  PICK  EXIT": event locked-door-exit). One chain may give both events, in that
     order, with the same n and png. dismiss_keys lists the labels that changed the screen, in
     order. If no round restores the menu, the walk is an anomaly ("keys tried f1,e1,f2,e2,f3,e3").
     A chain counts as ONE recovery: at most 8 per run, the 9th abnormal screen is an anomaly. No
     view is captured on an abnormal screen. An `e` that changed the screen after a blocked `up` is
     a locked door: that up is a blocked edge and the cell and facing go to locked_doors (once per
     cell and facing); it is NOT re-probed (the re-probe would open the prompt again). A blocked
     `up` cleared only by `f` is sent once more (a re-probe) and that result is used.
  6. Caps: --max-views (checked before each capture) and --max-minutes (checked before each key,
     counted from the start of the walk, not from the load) stop the walk with exit 0.
  7. OUT/views.jsonl is appended as each view is captured. OUT/explore.json is written in every run
     that got past argument validation, even on error. OUT/map-ascii.txt and OUT/shots/ are written
     at the end. Start mode stops ONLY the PID in pid.json (por_dosbox_run.cmd_stop), even on error.

Usage
  python tools/por_explore.py --out DIR --save a|j --install "G:/Games/Pool of Radiance/POOLRAD" \
      [--slot 1] [--max-views 600] [--max-minutes 25] [--dos-files-log PATH] \
      [--no-start --pid N] [--dry-run]

Exit codes: 0 complete, max-views, max-minutes or area-change; 1 anomaly or error (explore.json says
which); 2 refused (arguments, save letter, install, out dir, preflight); 3 load-state finished but the
image did not change, so no walk was run.

The install folder is only read. The output directory must not exist and must not be inside it.
Attach mode still runs load-state, which replaces the game state of the DOSBox-X you attach to.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import re
import sys
import zlib
from collections import deque
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import por_dosbox_run as run
import por_dosbox_ui as ui
import por_gamelink as gl
import por_m1_capture as m1
import por_map as pm
import por_survey as survey
import por_view_tiles as vt

TOOL_VERSION = "por_explore/1"
SCHEMA = "openua.por-explore"
SCHEMA_VERSION = 1
POS_ADDRESS = 0x1B4AD          # x, y, facing: one byte each
POS_LENGTH = 3
GEO_ADDRESS = 0x3DA10          # decoded GEO map block in guest RAM: 4 planes of 256
GEO_LENGTH = 1024
GRID = 16
FACINGS = (0, 2, 4, 6)         # N, E, S, W; `left` moves -2 mod 8
# The order the four directions are probed in: each step is ONE `left` (N, W, S, E).
PROBE_ORDER = (0, 6, 4, 2)
FACING_NAMES = {0: "N", 2: "E", 4: "S", 6: "W"}
REDRAW_SECONDS = 0.8           # the game needs about this long to redraw after a key
# Encounters: the exploration menu is the bottom MENU_ROWS rows of the 200-row EGA frame.
MENU_TOP = 192
MENU_ROWS = 8
# The menu is compared by its INK MASK (pixel != 0 -> 1, pixel == 0 -> 0), not by its colours.
# Measured on real frames: after an encounter is fled the menu letters turn from white to green
# (the dungeon view is back, the menu is the same menu). Ink mask of rows 192..199 of the start
# menu vs the post-flee menu: 0 differing pixels. Start menu vs the COMBAT/WAIT/FLEE/PARLAY menu:
# 767 differing pixels. A mismatch tolerance of 0 therefore separates the two screens exactly.
MENU_MASK_TOLERANCE = 0        # the largest number of differing ink-mask pixels still "the menu"
FLEE_KEY = "f"                 # FLEE ends an encounter ("THE MONSTERS FLEE.")
EXIT_KEY = "e"                 # EXIT ends a locked-door prompt ("LOCKED.  BASH  PICK  EXIT")
# The keys pressed, per round, to clear an abnormal screen: `f` then `e`. A recovery is at most
# DISMISS_ROUNDS rounds (6 presses). The live finding: a locked-door prompt, exited by `e`, can be
# followed by an encounter, which only `f` ends; so one recovery can need `f`, `e`, `f`.
DISMISS_KEYS = ("f", "e")
DISMISS_ROUNDS = 3
# The wait after each dismiss key before the menu is read. `e` is 3.0 s: a locked-door prompt may
# need a second confirmation, and the live finding gave no evidence how long `e` takes to redraw.
DISMISS_WAIT_S = {"f": 2.0, "e": 3.0}
MAX_RECOVERIES = 8             # the 9th abnormal screen of a run is an anomaly (encounters + locks)
# A `left` that leaves the facing unchanged (position unchanged) is a dropped key: it is sent
# again, so one turn is at most this many presses. A wrong facing is never retried.
TURN_ATTEMPTS = 3
LINK_TIMEOUT = 10.0
DEFAULT_MAX_VIEWS = 600
DEFAULT_MAX_MINUTES = 25.0
SAVE_PREAMBLES = {"a": "load-save-a", "j": "load-save-j"}
VIEW_ORIGIN = vt.DEFAULT_VIEW  # (24, 24)
VIEW_SIZE = vt.VIEW_SIZE       # 88
VIEW_BYTES = VIEW_SIZE * VIEW_SIZE
SCRATCH_NAME = ".view-scratch.png"
RECENT_POSITIONS = 3
GEO_FILE_RE = re.compile(r"^GEO\d+\.DAX$", re.IGNORECASE)
EXIT_OK, EXIT_ERROR, EXIT_REFUSED, EXIT_NOT_CHANGED = 0, 1, 2, 3


class ExploreRefused(RuntimeError):
    """Refused by a guard before or at the start (exit 2)."""


class MenuReferenceUniform(ExploreRefused):
    """The ink mask of the bottom menu rows of the first frame has no ink or is all ink: there is
    no menu shape to compare with (exit 2)."""


class Anomaly(RuntimeError):
    """The walk saw something the turn/move model does not allow. Stops at once (exit 1).

    `attempts` is set only when a turn was re-sent and every attempt was dropped; `keys_tried`,
    `after_pngs`, `mask_diff_after` and `changed` only when an abnormal screen was not cleared by
    the dismiss keys."""

    def __init__(self, message: str, *, attempts: Optional[int] = None,
                 keys_tried: Optional[List[str]] = None, after_pngs: Optional[List[str]] = None,
                 mask_diff_after: Optional[Dict[str, int]] = None,
                 changed: Optional[Dict[str, bool]] = None):
        super().__init__(message)
        self.attempts = attempts
        self.keys_tried = keys_tried
        self.after_pngs = after_pngs
        self.mask_diff_after = mask_diff_after
        self.changed = changed


class AreaChange(RuntimeError):
    """The decoded GEO block in guest RAM changed. Stops with status area-change (exit 0)."""

    def __init__(self, old_name, new_name, old_sha, new_sha, pos):
        super().__init__(f"GEO block changed from {old_name} to {new_name}")
        self.old_name, self.new_name = old_name, new_name
        self.old_sha, self.new_sha = old_sha, new_sha
        self.pos = pos


class Budget(RuntimeError):
    """A cap was reached (exit 0). `status` is "max-views" or "max-minutes"."""

    def __init__(self, status: str):
        super().__init__(status)
        self.status = status


@dataclass(frozen=True)
class Pos:
    x: int
    y: int
    facing: int

    @property
    def xy(self) -> Tuple[int, int]:
        return (self.x, self.y)

    def as_json(self) -> Dict[str, int]:
        return {"x": self.x, "y": self.y, "facing": self.facing}


@dataclass
class _Frame:
    xy: Tuple[int, int]
    enter: Optional[int]   # facing used to step from the parent into this cell (None at the root)
    next: int = 0          # index into FACINGS of the next probe


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def turn_lefts(current: int, target: int) -> int:
    """Number of `left` presses (each facing -2 mod 8) from current to target."""
    return ((current - target) % 8) // 2


def reverse(facing: int) -> int:
    return (facing + 4) % 8


def left_of(facing: int) -> int:
    return (facing - 2) % 8


def view_bytes(frame: List[List[int]]) -> bytes:
    """The 88x88 first-person view as EGA indices, row-major, from a 320x200 frame."""
    vx, vy = VIEW_ORIGIN
    out = bytearray()
    for row in frame[vy:vy + VIEW_SIZE]:
        out += bytes(row[vx:vx + VIEW_SIZE])
    if len(out) != VIEW_BYTES:
        raise Anomaly(f"view is {len(out)} bytes, expected {VIEW_BYTES}")
    return bytes(out)


def menu_mask(frame: List[List[int]]) -> bytes:
    """The ink mask of the exploration-menu rows (EGA rows 192..199, all 320 columns) of a
    200x320 frame: one byte per pixel, 1 where the EGA index is not 0 (ink), else 0."""
    return bytes(1 if v else 0 for row in frame[MENU_TOP:MENU_TOP + MENU_ROWS] for v in row)


def menu_mask_diff(reference: bytes, mask: bytes) -> int:
    """How many ink-mask pixels differ between the reference and a later menu."""
    return sum(1 for a, b in zip(reference, mask) if a != b)


def menu_matches(reference: bytes, frame: List[List[int]]) -> bool:
    """True when the menu on `frame` has the reference's ink mask (within MENU_MASK_TOLERANCE)."""
    return menu_mask_diff(reference, menu_mask(frame)) <= MENU_MASK_TOLERANCE


def is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def argument_problems(save: str, max_views: int, max_minutes: float, install: Path,
                      out_dir: Path) -> List[str]:
    problems = []
    if save not in SAVE_PREAMBLES:
        problems.append(f"--save must be a or j, not {save!r}")
    if max_views < 1:
        problems.append(f"--max-views must be at least 1, not {max_views}")
    if not max_minutes > 0:
        problems.append(f"--max-minutes must be positive, not {max_minutes:g}")
    if not install.is_dir():
        problems.append(f"--install {install} is not a folder")
    if out_dir.exists():
        problems.append(f"{out_dir} already exists; an exploration never overwrites earlier output")
    if install.is_dir() and is_within(out_dir, install):
        problems.append(f"--out {out_dir} is inside the install folder; refused")
    return problems


def render_map(visited: Set[Tuple[int, int]], start: Optional[Tuple[int, int]]) -> str:
    """16 rows (y), 16 columns (x): '#' unvisited, '.' visited, 'S' the start cell."""
    rows = []
    for y in range(GRID):
        chars = []
        for x in range(GRID):
            if start == (x, y):
                chars.append("S")
            elif (x, y) in visited:
                chars.append(".")
            else:
                chars.append("#")
        rows.append("".join(chars))
    return "\n".join(rows) + "\n"


# ---------------------------------------------------------------------------
# GEO block index (read-only): which decoded body is which GEO*.DAX block
# ---------------------------------------------------------------------------

@dataclass
class GeoIndex:
    names: Dict[str, str]     # sha256 of the 1024-byte body -> "GEO2.DAX/20" (first in order)
    files: List[str]
    blocks: int               # 1024-byte bodies decoded
    ambiguous: int            # bodies that appear under more than one name
    skipped: List[str]        # blocks or files that did not decode (named, not fatal)

    def name_for(self, body_sha: str) -> Optional[str]:
        return self.names.get(body_sha)

    def as_json(self) -> Dict[str, Any]:
        return {"files": self.files, "blocks": self.blocks, "named_blocks": len(self.names),
                "ambiguous": self.ambiguous, "skipped": self.skipped}


def geo_files(install: Path) -> List[Path]:
    """GEO*.DAX directly in install or in its POOLRAD subfolder (the GOG layout)."""
    found: List[Path] = []
    seen: Set[str] = set()
    for folder in (install, install / "POOLRAD"):
        if not folder.is_dir():
            continue
        for entry in folder.iterdir():
            if entry.is_file() and GEO_FILE_RE.fullmatch(entry.name):
                key = entry.name.upper()
                if key in seen:
                    raise ExploreRefused(f"{key} appears more than once under {install}")
                seen.add(key)
                found.append(entry)
    if not found:
        raise ExploreRefused(f"no GEO*.DAX under {install} or its POOLRAD subfolder")
    return sorted(found, key=lambda p: p.name.upper())


def index_geo_blocks(install: Path) -> GeoIndex:
    names: Dict[str, str] = {}
    name_sets: Dict[str, Set[str]] = {}
    files: List[str] = []
    skipped: List[str] = []
    blocks = 0
    try:
        paths = geo_files(install)
    except OSError as exc:
        raise ExploreRefused(f"cannot list {install}: {exc}") from exc
    for path in paths:
        label = path.name.upper()
        files.append(label)
        try:
            data = path.read_bytes()
            entries, base = pm.parse_dax(data)
        except (OSError, pm.PorMapError) as exc:
            skipped.append(f"{label}: {exc}")
            continue
        for entry in entries:
            start = base + entry.data_offset
            try:
                raw = pm.rle_decode(data[start:start + entry.comp_size], entry.raw_size)
            except pm.PorMapError as exc:
                skipped.append(f"{label}/{entry.block_id}: {exc}")
                continue
            body = raw[2:]  # the 2-byte size field is not part of the GEO map block in RAM
            if len(body) != GEO_LENGTH:
                continue
            blocks += 1
            sha = sha256_bytes(body)
            name = f"{label}/{entry.block_id}"
            name_sets.setdefault(sha, set()).add(name)
            names.setdefault(sha, name)
    ambiguous = sum(1 for named in name_sets.values() if len(named) > 1)
    return GeoIndex(names=names, files=files, blocks=blocks, ambiguous=ambiguous, skipped=skipped)


def _key_of(label: str) -> str:
    """The key of a dismiss label: `f2` -> `f` (the label is the key and its round number)."""
    return label[:-1]


# ---------------------------------------------------------------------------
# The walk
# ---------------------------------------------------------------------------

class Explorer:
    """Owns the walk state. One instance per run; never reused."""

    def __init__(self, *, session: ui.Session, link: Any, deps: m1.Deps, out_dir: Path,
                 index: GeoIndex, views_file, max_views: int, max_minutes: float):
        self.session = session
        self.link = link
        self.deps = deps
        self.out_dir = out_dir
        self.shots_dir = out_dir / "shots"
        self.index = index
        self.views_file = views_file
        self.max_views = max_views
        self.max_minutes = max_minutes
        self.cur: Optional[Pos] = None
        self.area_sha: Optional[str] = None
        self.area_name: Optional[str] = None
        self.start: Optional[Tuple[int, int]] = None
        self.start_pos: Optional[Pos] = None
        self.recent: deque = deque(maxlen=RECENT_POSITIONS)
        self.dirs: Dict[int, Tuple[int, int]] = {}      # facing -> measured (dx, dy)
        self.visited: Set[Tuple[int, int]] = set()
        self.views: List[Dict[str, Any]] = []
        self.edges: List[List[Any]] = []
        self.events: List[Dict[str, Any]] = []
        self.anomaly: Optional[Dict[str, Any]] = None
        self.area_change: Optional[Dict[str, Any]] = None
        self.error: Optional[str] = None
        self.keys_sent = 0
        self.turns = 0
        self.turn_retries = 0                           # extra `left` keys sent for dropped turns
        self.retry_events: List[List[int]] = []         # [x, y, facing_before, attempt_dropped]
        self.returns = 0
        self.menu_ref: Optional[bytes] = None           # menu ink mask after the preamble
        self.recoveries = 0                             # abnormal screens cleared (one chain each)
        self.last_mask: Optional[bytes] = None          # ink mask of the most recent capture
        self.locked_doors: List[List[int]] = []         # [x, y, facing] of blocked ups an `e` cleared
        self.reprobes = 0                               # blocked `up`s re-sent after an `f` recovery
        self.t0 = 0.0
        self.elapsed = 0.0
        self.status = "not-run"
        self.exit_code = EXIT_ERROR

    # -- budget and keys --------------------------------------------------

    def _check_minutes(self) -> None:
        if self.deps.clock() - self.t0 >= self.max_minutes * 60.0:
            raise Budget("max-minutes")

    def _send(self, key: str, wait: float) -> None:
        self._check_minutes()
        ui.send_keys(self.session, (key,), ui.DEFAULT_HOLD_MS, ui.DEFAULT_PACE_MS)
        self.keys_sent += 1
        self.deps.sleep(wait)

    def press(self, key: str) -> None:
        self._send(key, REDRAW_SECONDS)

    # -- reads ------------------------------------------------------------

    def read_state(self) -> Pos:
        try:
            raw_pos = self.link.peek(POS_ADDRESS, POS_LENGTH)
            raw_geo = self.link.peek(GEO_ADDRESS, GEO_LENGTH)
        except (gl.GameLinkError, ValueError, OSError) as exc:
            raise Anomaly(f"position or GEO block unreadable: {exc}") from exc
        if len(raw_pos) != POS_LENGTH or len(raw_geo) != GEO_LENGTH:
            raise Anomaly(f"short GameLink read: position {len(raw_pos)} bytes, "
                          f"GEO {len(raw_geo)} bytes")
        pos = Pos(raw_pos[0], raw_pos[1], raw_pos[2])
        self.recent.append(pos)
        sha = sha256_bytes(raw_geo)
        if self.area_sha is None:
            self.area_sha = sha
            self.area_name = self.index.name_for(sha)
        elif sha != self.area_sha:
            raise AreaChange(self.area_name, self.index.name_for(sha), self.area_sha, sha, pos)
        if pos.x >= GRID or pos.y >= GRID:
            raise Anomaly(f"position ({pos.x},{pos.y}) is outside the {GRID}x{GRID} grid")
        if pos.facing not in FACINGS:
            raise Anomaly(f"facing {pos.facing} at ({pos.x},{pos.y}) is not N/E/S/W (0,2,4,6)")
        return pos

    # -- moves ------------------------------------------------------------

    def turn_left(self) -> None:
        """One left turn. The game can drop a key after a blocked move: then the facing is
        unchanged and the position too, and the same `left` is sent again (TURN_ATTEMPTS in
        all). A facing that is neither unchanged nor the left turn is an anomaly at once.
        On an abnormal screen (an encounter swallowed the key) the encounter is cleared first and
        the same turn is sent again; that is a recovery, not a dropped-key retry."""
        before = self.cur
        dropped = 0
        while True:
            self.press("left")
            after = self.read_state()
            if after.xy != before.xy:
                raise Anomaly(f"left moved the player from {before.xy} to {after.xy}")
            png = self.abnormal_png()
            if png is not None:
                self.recover(png, after)
                if self.cur.facing == left_of(before.facing):
                    self.turns += 1
                    return
                if self.cur.facing != before.facing:
                    raise Anomaly(f"left from facing {before.facing} gave facing {self.cur.facing}, "
                                  f"expected {left_of(before.facing)}")
                continue                       # the encounter swallowed this turn: send it again
            if after.facing == left_of(before.facing):
                self.cur = after
                self.turns += 1
                return
            if after.facing != before.facing:
                raise Anomaly(f"left from facing {before.facing} gave facing {after.facing}, "
                              f"expected {left_of(before.facing)}")
            dropped += 1
            if dropped < TURN_ATTEMPTS:
                self.turn_retries += 1
                self.retry_events.append([before.x, before.y, before.facing, dropped])
                continue
            raise Anomaly(f"left from facing {before.facing} gave facing {before.facing}, "
                          f"expected {left_of(before.facing)}", attempts=TURN_ATTEMPTS)

    def turn_to(self, target: int) -> None:
        for _ in range(turn_lefts(self.cur.facing, target)):
            self.turn_left()
        if self.cur.facing != target:
            raise Anomaly(f"turn to facing {target} ended at facing {self.cur.facing}")

    def _up_once(self, before: Pos) -> Tuple[bool, Optional[bytes]]:
        """Press up once. Returns (moved, PNG of the window if the screen is abnormal else None).
        The facing and one-cell checks run before the screen check; an anomaly stops here."""
        self.press("up")
        after = self.read_state()
        if after.facing != before.facing:
            raise Anomaly(f"up at ({before.x},{before.y}) changed facing {before.facing} -> "
                          f"{after.facing}")
        self.cur = after
        dx, dy = after.x - before.x, after.y - before.y
        moved = (dx, dy) != (0, 0)
        if moved:
            if abs(dx) + abs(dy) != 1:
                raise Anomaly(f"up from ({before.x},{before.y}) facing {before.facing} moved the "
                              f"player by ({dx},{dy}): not one cell")
            known = self.dirs.get(before.facing)
            if known is None:
                if (dx, dy) in self.dirs.values():
                    raise Anomaly(f"facing {before.facing} moved ({dx},{dy}), already the direction "
                                  f"of another facing")
                self.dirs[before.facing] = (dx, dy)
            elif known != (dx, dy):
                raise Anomaly(f"facing {before.facing} moved ({dx},{dy}); the measured move was "
                              f"{known}")
        return moved, self.abnormal_png()

    def step_up(self) -> bool:
        """Press up. Returns False if blocked (position unchanged), True if moved one cell.
        An abnormal screen after the press is cleared before returning, and a move that came
        with it is recorded as a move. A blocked press on an abnormal screen is NOT a verdict:
        if no `e` changed the screen (an encounter, cleared by `f`), `up` is sent once more (a
        re-probe) and that result is used. If an `e` changed it, the press was a locked door: it is
        blocked and is NOT re-probed."""
        before = self.cur
        moved, png = self._up_once(before)
        if moved:
            if png is not None:
                self.recover(png, self.cur)
            return True
        if png is None:
            return False
        if self.recover(png, self.cur, up_from=before):
            return False
        self.reprobes += 1
        moved, png = self._up_once(before)
        if moved:
            if png is not None:
                self.recover(png, self.cur)
            return True
        if png is not None:
            raise Anomaly(f"up at ({before.x},{before.y}) facing {before.facing} is still blocked "
                          f"on an abnormal screen after the re-probe; no blocked edge recorded")
        return False

    def go_back(self, parent: Tuple[int, int], facing: int) -> None:
        """Turn to `facing` (the way back), step up, and verify the walk is on the parent cell."""
        self.turn_to(facing)
        moved = self.step_up()
        if not moved or self.cur.xy != parent:
            raise Anomaly(f"return toward {parent} facing {facing} ended at {self.cur.xy} "
                          f"(moved: {moved}); expected the parent cell")
        self.returns += 1

    def expect_at(self, xy: Tuple[int, int]) -> None:
        if self.cur.xy != xy:
            raise Anomaly(f"walk is at {self.cur.xy}, expected {xy}")

    # -- views ------------------------------------------------------------

    # -- the screen: the exploration menu must be on it ----------------------

    def _grab(self) -> Tuple[bytes, List[List[int]]]:
        """One window capture: the full PNG and the decoded 200x320 EGA frame. The PNG goes
        through OUT/.view-scratch.png (removed again), because por_view_tiles reads files."""
        hwnd = self.session.window()
        width, height, pixels = self.session.win32.capture(hwnd)
        png = gl.png_bytes(width, height, pixels)
        scratch = self.out_dir / SCRATCH_NAME
        scratch.write_bytes(png)
        try:
            _, _, rows = vt.read_png(scratch)
            frame = vt.to_ega_frame(rows)
        except vt.PorViewError as exc:
            raise Anomaly(f"window frame cannot be decoded: {exc}") from exc
        finally:
            if scratch.exists():
                scratch.unlink()
        return png, frame

    def take_menu_reference(self) -> None:
        """The exploration menu's ink mask as it is right after the preamble. A mask with no ink,
        or all ink, cannot tell an encounter from the menu, so it refuses (exit 2)."""
        _, frame = self._grab()
        mask = menu_mask(frame)
        if not any(mask) or all(mask):
            raise MenuReferenceUniform(
                f"MenuReferenceUniform: the ink mask of the bottom {MENU_ROWS} EGA rows (from row "
                f"{MENU_TOP}) has no ink or is all ink; there is no exploration menu shape to "
                f"compare with")
        self.menu_ref = mask

    def _screen(self) -> Tuple[bytes, bytes, int]:
        """The window PNG, its ink mask, and the number of mask pixels that differ from the menu
        reference right now (0 = the exploration menu is on the screen). The mask is also kept as
        last_mask: recover() takes the abnormal screen's mask from it, so it must be called right
        after abnormal_png() with no key in between."""
        if self.menu_ref is None:
            raise Anomaly("no menu reference: the walk started before the reference was taken")
        png, frame = self._grab()
        mask = menu_mask(frame)
        self.last_mask = mask
        return png, mask, menu_mask_diff(self.menu_ref, mask)

    def abnormal_png(self) -> Optional[bytes]:
        """None while the exploration menu is on the screen; else the window PNG of the screen."""
        png, _, diff = self._screen()
        if diff <= MENU_MASK_TOLERANCE:
            return None
        return png

    def _dismiss(self, label: str, key: str, number: int, after: Dict[str, Any]) -> Tuple[bytes, int]:
        """Press `key` (labelled `label` in the output), wait, capture the window and save it as
        shots/abnormal-NN-after-LABEL.png whether or not the menu is back. `after` collects the
        file name list (after_pngs) and the mask diff per label (mask_diff_after). Returns the
        mask after the press and its diff to the menu (0 = the menu is back)."""
        self._send(key, DISMISS_WAIT_S[key])
        png, mask, diff = self._screen()
        rel = f"shots/abnormal-{number:02d}-after-{label}.png"
        (self.out_dir / rel).write_bytes(png)
        after["after_pngs"].append(rel)
        after["mask_diff_after"][label] = diff
        return mask, diff

    def recover(self, png: bytes, pos: Pos, *, up_from: Optional[Pos] = None) -> bool:
        """An abnormal screen took the window (png; its mask is last_mask). Save it, then run up
        to DISMISS_ROUNDS rounds of DISMISS_KEYS (`f`, `e`), one press at a time. Each press is
        labelled key+round (f1, e1, f2, ...), waited for, captured and saved as after-LABEL.png.
        The chain stops at once when the menu is back, so no key is pressed on a normal screen.
        changed[label] compares the mask after a press with the one just before it. A press of
        `f` that changed the screen ends an encounter (event encounter-flee); a press of `e` that
        changed it ends a locked-door prompt (event locked-door-exit). Both events may come from
        one chain, locked-door-exit first. `up_from` is the cell and facing of a BLOCKED up that
        caused the screen; when an `e` changed the screen it is recorded in locked_doors (once).
        Returns True when an `e` changed the screen. The 9th abnormal screen of a run is an
        anomaly, sent before any key."""
        number = self.recoveries + 1
        where = f"({pos.x},{pos.y}) facing {pos.facing}"
        rel = f"shots/abnormal-{number:02d}.png"
        self.shots_dir.mkdir(parents=True, exist_ok=True)
        (self.out_dir / rel).write_bytes(png)
        if self.recoveries >= MAX_RECOVERIES:
            raise Anomaly(f"encounter {number} at {where}: the cap of {MAX_RECOVERIES} recoveries "
                          f"is reached; stuck on abnormal screen")
        before = self.last_mask
        labels: List[str] = []
        after: Dict[str, Any] = {"after_pngs": [], "mask_diff_after": {}, "changed": {}}
        restored = False
        for round_no in range(1, DISMISS_ROUNDS + 1):
            for key in DISMISS_KEYS:
                label = f"{key}{round_no}"
                labels.append(label)
                mask, diff = self._dismiss(label, key, number, after)
                after["changed"][label] = mask != before
                before = mask
                if diff <= MENU_MASK_TOLERANCE:
                    restored = True
                    break
            if restored:
                break
        if not restored:
            raise Anomaly(f"stuck on abnormal screen at {where}: keys tried {','.join(labels)}; "
                          f"none restored the menu", keys_tried=labels,
                          after_pngs=after["after_pngs"], mask_diff_after=after["mask_diff_after"],
                          changed=after["changed"])
        dismiss_keys = [label for label in labels if after["changed"][label]]
        exited = any(_key_of(label) == EXIT_KEY for label in dismiss_keys)
        fled = any(_key_of(label) == FLEE_KEY for label in dismiss_keys)
        now = self.read_state()
        if now.xy != pos.xy:
            raise Anomaly(f"the recovery moved the player from {pos.xy} to {now.xy}")
        self.cur = now
        self.recoveries += 1
        shared = {"x": pos.x, "y": pos.y, "facing": pos.facing, "n": number, "png": rel,
                  "dismiss_keys": dismiss_keys, "after_pngs": after["after_pngs"],
                  "mask_diff_after": after["mask_diff_after"], "changed": after["changed"]}
        if exited:
            self.events.append({"event": "locked-door-exit", **shared})
            if up_from is not None:
                door = [up_from.x, up_from.y, up_from.facing]
                if door not in self.locked_doors:
                    self.locked_doors.append(door)
        if fled:
            self.events.append({"event": "encounter-flee", **shared})
        return exited

    # -- views ------------------------------------------------------------

    def capture(self, first: bool) -> None:
        if len(self.views) >= self.max_views:
            raise Budget("max-views")
        pos = self.cur
        png, frame = self._grab()
        if not menu_matches(self.menu_ref, frame):
            raise Anomaly(f"view at ({pos.x},{pos.y}) facing {pos.facing} requested on an "
                          f"abnormal screen")
        if first:
            self.shots_dir.mkdir(parents=True, exist_ok=True)
            target = self.shots_dir / f"x{pos.x:02d}y{pos.y:02d}f{pos.facing}.png"
            target.write_bytes(png)
        view = view_bytes(frame)
        record = {
            "seq": len(self.views) + 1,
            "x": pos.x,
            "y": pos.y,
            "facing": pos.facing,
            "geo_block": self.area_name,
            "view_b64": base64.b64encode(zlib.compress(view)).decode("ascii"),
            "view_sha256": sha256_bytes(view),
        }
        self.views_file.write(json.dumps(record) + "\n")
        self.views_file.flush()
        self.views.append({"seq": record["seq"], "x": pos.x, "y": pos.y, "facing": pos.facing})

    def sweep(self) -> None:
        """Four views of the current cell, one per facing, back where it started."""
        start = self.cur
        for index in range(len(FACINGS)):
            self.capture(first=(index == 0))
            self.turn_left()
        self.expect_at(start.xy)
        if self.cur.facing != start.facing:
            raise Anomaly(f"sweep ended at facing {self.cur.facing}, expected {start.facing}")

    # -- the walk ---------------------------------------------------------

    def explore(self) -> None:
        self.cur = self.read_state()
        self.start = self.cur.xy
        self.start_pos = self.cur
        self.sweep()
        self.visited.add(self.start)
        stack: List[_Frame] = [_Frame(xy=self.start, enter=None)]
        while stack:
            top = stack[-1]
            if top.next >= len(PROBE_ORDER):
                stack.pop()
                if top.enter is None:
                    break
                self.go_back(stack[-1].xy, reverse(top.enter))
                continue
            facing = PROBE_ORDER[top.next]
            top.next += 1
            self.expect_at(top.xy)
            self.turn_to(facing)
            if not self.step_up():
                self.edges.append([top.xy[0], top.xy[1], facing, "blocked"])
                continue
            target = self.cur.xy
            self.edges.append([top.xy[0], top.xy[1], facing, "open"])
            if target in self.visited:
                self.go_back(top.xy, reverse(facing))
                continue
            self.sweep()
            self.visited.add(target)
            stack.append(_Frame(xy=target, enter=facing))

    def run(self) -> Tuple[str, int]:
        """Run the walk and map every outcome to (status, exit code). Never raises."""
        self.t0 = self.deps.clock()
        try:
            self.explore()
            status, code = "complete", EXIT_OK
        except Budget as exc:
            status, code = exc.status, EXIT_OK
        except AreaChange as exc:
            self.area_change = {"old_block": exc.old_name, "new_block": exc.new_name,
                                "old_block_sha256": exc.old_sha, "new_block_sha256": exc.new_sha,
                                "cell": [exc.pos.x, exc.pos.y], "facing": exc.pos.facing,
                                "views_before": len(self.views)}
            self.events.append({"event": "area-change", **self.area_change})
            status, code = "area-change", EXIT_OK
        except Anomaly as exc:
            self.anomaly = {"description": str(exc),
                            "last_positions": [p.as_json() for p in self.recent]}
            if exc.attempts is not None:
                self.anomaly["attempts"] = exc.attempts
            if exc.keys_tried is not None:
                self.anomaly["keys_tried"] = exc.keys_tried
                self.anomaly["after_pngs"] = exc.after_pngs
                self.anomaly["mask_diff_after"] = exc.mask_diff_after
                self.anomaly["changed"] = exc.changed
            self.events.append({"event": "anomaly", **self.anomaly})
            status, code = "anomaly", EXIT_ERROR
        except Exception as exc:  # reported, not swallowed: explore.json records it
            self.error = f"{type(exc).__name__}: {exc}"
            status, code = "error", EXIT_ERROR
        self.elapsed = self.deps.clock() - self.t0
        self.status, self.exit_code = status, code
        return status, code

    def measured_deltas(self) -> List[Dict[str, Any]]:
        return [{"facing": f, "name": FACING_NAMES[f], "dx": self.dirs[f][0], "dy": self.dirs[f][1]}
                for f in sorted(self.dirs)]


# ---------------------------------------------------------------------------
# Plan (dry run) and the run
# ---------------------------------------------------------------------------

def render_plan(out_dir: Path, install: Path, save: str, slot: int, max_views: int,
                max_minutes: float, mode: str, pid: Optional[int],
                dos_files_log: Optional[Path], checks: Sequence[run.Check]) -> str:
    preamble = SAVE_PREAMBLES.get(save, "(refused)")
    lines = [
        "por_explore plan (nothing started, nothing written)",
        f"mode:          {'start (a visible DOSBox-X this tool launches and stops)' if mode == 'start' else f'attach (PID {pid}; never started, never stopped)'}",
        f"out dir:       {out_dir} (must not exist)",
        f"install:       {install} (read-only)",
        f"slot:          {slot} (load-state runs first)",
        f"save letter:   {save} -> preamble {preamble}",
    ]
    for pre in survey.PREAMBLES.get(preamble, ()):
        lines.append(f"  keys {list(pre['keys'])}, then wait {pre['wait_s']:g} s")
    lines += [
        f"caps:          max views {max_views}, max minutes {max_minutes:g}",
        f"dos files log: {dos_files_log if dos_files_log is not None else 'off'}",
        "walk:          iterative DFS over reachable cells, 4 views per cell, N/E/S/W deltas measured",
        "checks:",
    ]
    for c in checks:
        lines.append(f"  [{'PASS' if c.ok else 'FAIL'}] {c.name}: {c.detail}")
    return "\n".join(lines)


def _report_base(install: Path, out_dir: Path, save: str, slot: int, mode: str,
                 pid: Optional[int], max_views: int, max_minutes: float,
                 dos_files_log: Optional[Path], index: Optional[GeoIndex]) -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL_VERSION,
        "versions": {"por_dosbox_run": run.TOOL_VERSION, "por_dosbox_ui": ui.TOOL_VERSION,
                     "por_m1_capture": m1.TOOL_VERSION, "por_survey": survey.TOOL_VERSION,
                     "por_view_tiles": vt.SCHEMA, "por_map": pm.SCHEMA,
                     "por_gamelink_protocol": gl.PROTOCOL_VERSION},
        "playable": False,
        "observation_only": True,
        "status": "error",
        "exit_code": EXIT_ERROR,
        "mode": mode,
        "pid": pid,
        "slot": slot,
        "save": {"letter": save, "preamble": SAVE_PREAMBLES.get(save),
                 "keys": [{"keys": list(p["keys"]), "wait_s": p["wait_s"]}
                          for p in survey.PREAMBLES.get(SAVE_PREAMBLES.get(save, ""), ())]},
        "caps": {"max_views": max_views, "max_minutes": max_minutes},
        "install": str(install),
        "out_dir": str(out_dir),
        "dos_files_log": {"path": str(dos_files_log) if dos_files_log else None,
                          "enabled": dos_files_log is not None},
        "geo_index": index.as_json() if index is not None else None,
        "launch": None,
        "gamelink_status": None,
        "load": None,
        "start": None,
        "area": None,
        "area_change": None,
        "anomaly": None,
        "error": None,
        "counts": None,
        "measured_deltas": [],
        "edges": [],
        "locked_doors": [],
        "retry_events": [],
        "events": [],
        "started_utc": None,
        "finished_utc": None,
    }


def _fill_report(report: Dict[str, Any], explorer: Explorer) -> None:
    open_edges = sum(1 for e in explorer.edges if e[3] == "open")
    report["counts"] = {
        "cells_visited": len(explorer.visited),
        "views": len(explorer.views),
        "open_edges": open_edges,
        "blocked_edges": len(explorer.edges) - open_edges,
        "keys_sent": explorer.keys_sent,
        "turns": explorer.turns,
        "returns": explorer.returns,
        "turn_retries": explorer.turn_retries,
        "recoveries": explorer.recoveries,
        "reprobes": explorer.reprobes,
        "locked_doors": len(explorer.locked_doors),
    }
    report["retry_events"] = explorer.retry_events
    report["locked_doors"] = explorer.locked_doors
    report["measured_deltas"] = explorer.measured_deltas()
    report["edges"] = explorer.edges
    report["events"] = explorer.events
    report["anomaly"] = explorer.anomaly
    report["area_change"] = explorer.area_change
    report["explore_elapsed_seconds"] = round(explorer.elapsed, 3)
    if explorer.start_pos is not None:
        report["start"] = explorer.start_pos.as_json()
    report["area"] = {"block": explorer.area_name, "block_sha256": explorer.area_sha}


def run_explore(out_dir: Path, save: str, install: Path, slot: int, max_views: int,
                max_minutes: float, no_start: bool, pid: Optional[int],
                dos_files_log: Optional[Path], deps: m1.Deps,
                dry_run: bool = False) -> Tuple[int, Dict[str, Any]]:
    problems = survey.argument_problems(slot, no_start, pid, dos_files_log)
    problems += argument_problems(save, max_views, max_minutes, install, out_dir)
    if problems:
        raise ExploreRefused("; ".join(problems))
    mode = "attach" if no_start else "start"

    if dry_run:
        if mode == "start":
            checks = run.start_checks(deps.paths, deps.lister(), dos_files_log)
        else:
            try:
                ui.check_identity(pid, deps.paths, deps.lister)
                checks = [run.Check("attach target is our dosbox-x.exe", True, f"PID {pid}")]
            except ui.UiRefused as exc:
                checks = [run.Check("attach target is our dosbox-x.exe", False, str(exc))]
        plan = render_plan(out_dir, install, save, slot, max_views, max_minutes, mode, pid,
                           dos_files_log, checks)
        return (EXIT_OK if not run.failed(checks) else EXIT_REFUSED), {"dry_run": True, "plan": plan}

    index = index_geo_blocks(install)   # read-only, before anything is started or written
    out_dir.mkdir(parents=True)
    (out_dir / "shots").mkdir()
    report = _report_base(install, out_dir, save, slot, mode, pid, max_views, max_minutes,
                          dos_files_log, index)
    report["started_utc"] = deps.now().isoformat(timespec="seconds")
    code = EXIT_ERROR
    we_started = False  # set only after the preflight passes, so a foreign pid.json is never ours
    record: Optional[dict] = None
    link: Any = None
    views_file = (out_dir / "views.jsonl").open("w", encoding="utf-8", newline="\n")
    explorer: Optional[Explorer] = None
    try:
        if mode == "start":
            checks = run.start_checks(deps.paths, deps.lister(), dos_files_log)
            if run.failed(checks):
                raise ExploreRefused("; ".join(f"{c.name}: {c.detail}" for c in run.failed(checks)))
            we_started = True
            _, record = run.start_process(deps.paths, deps.lister, deps.launcher, visible=True,
                                          dos_files_log=dos_files_log)
            if record is None:
                raise ExploreRefused("start refused at the last moment (another dosbox-x appeared?)")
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
            for pre in survey.PREAMBLES[SAVE_PREAMBLES[save]]:
                ui.send_keys(session, pre["keys"], ui.DEFAULT_HOLD_MS, ui.DEFAULT_PACE_MS)
                deps.sleep(pre["wait_s"])
            link = deps.link_factory(pid, LINK_TIMEOUT)
            explorer = Explorer(session=session, link=link, deps=deps, out_dir=out_dir,
                                index=index, views_file=views_file, max_views=max_views,
                                max_minutes=max_minutes)
            explorer.take_menu_reference()   # refuses (exit 2) when the menu's ink mask is empty or full
            status, code = explorer.run()
            report["status"] = status
            if explorer.error is not None:
                report["error"] = explorer.error
    except (ExploreRefused, ui.UiRefused, gl.GameLinkRefused) as exc:
        code = EXIT_REFUSED
        report["status"] = "refused"
        report["refused"] = str(exc)
    except Exception as exc:  # reported, not swallowed: explore.json records it
        code = EXIT_ERROR
        report["status"] = "error"
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            if link is not None:
                link.close()
        except Exception as exc:  # a failed close is reported, never hides the outcome
            report["link_close_error"] = f"{type(exc).__name__}: {exc}"
        views_file.close()
        scratch = out_dir / SCRATCH_NAME
        if scratch.exists():
            scratch.unlink()
        if we_started and deps.paths.pid_file.exists():
            stop_code = run.cmd_stop(deps.paths, deps.lister, deps.killer, dry_run=False,
                                     sleep=deps.sleep, clock=deps.clock)
            report["stop_exit"] = stop_code
            if stop_code != 0:  # an exploration that cannot stop its own process is an error
                code = EXIT_ERROR
                report["status"] = "error"
                stop_message = f"stop of our PID failed (exit {stop_code}); pid.json kept"
                report["error"] = (f"{report['error']}; {stop_message}" if report.get("error")
                                   else stop_message)
        if explorer is not None:
            _fill_report(report, explorer)
            (out_dir / "map-ascii.txt").write_text(render_map(explorer.visited, explorer.start),
                                                   encoding="utf-8")
        else:
            (out_dir / "map-ascii.txt").write_text(render_map(set(), None), encoding="utf-8")
        report["finished_utc"] = deps.now().isoformat(timespec="seconds")
        report["exit_code"] = code
        (out_dir / "explore.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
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
    parser.add_argument("--slot", type=int, default=1, help=f"save slot {ui.SLOT_MIN}..{ui.SLOT_MAX} (default 1)")
    parser.add_argument("--max-views", type=int, default=DEFAULT_MAX_VIEWS,
                        help=f"stop after this many views (default {DEFAULT_MAX_VIEWS})")
    parser.add_argument("--max-minutes", type=float, default=DEFAULT_MAX_MINUTES,
                        help=f"stop after this many minutes of walking (default {DEFAULT_MAX_MINUTES:g})")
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
    install = Path(os.path.abspath(args.install))
    dos_log = Path(os.path.abspath(args.dos_files_log)) if args.dos_files_log else None
    try:
        code, report = run_explore(out_dir, args.save, install, args.slot, args.max_views,
                                   args.max_minutes, args.no_start, args.pid, dos_log, deps,
                                   dry_run=args.dry_run)
    except (ExploreRefused, ui.UiRefused) as exc:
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
        print("load-state: the image did not change; no walk was run", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
