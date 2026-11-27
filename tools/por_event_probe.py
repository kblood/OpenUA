#!/usr/bin/env python3
"""OpenUA-local event probe for the Pool of Radiance DOSBox-X harness.

Status: PROBE. playable: false, observation_only: true, emulator_ram_edited: true.
Synthetic tests only in tests/test_por_event_probe.py: the tests never start, message or capture a real
DOSBox-X. The live runs were made by the orchestrator, outside the tests. --reload-each-cell was live-tested
2026-11-20/21 in 9 runs (plan T10.2 count: ev-reload1, ev-reload2, ev-geo2-9, ev-oos-ceiling, ev-geo1-18,
ev-e3-a, ev-e3-b, ev-t228q, ev-t97; the plan entries T2.9, T2.22b, T2.28 and T9.7 are among them), with no reload failures;
reloading restores the saved state including the fresh-area-entry state, so every cell then shows the
area-entry event first. --extra-poke was live-tested 2026-11-20 on 2 cells x 2 conditions (plan T2.22b;
the read-back and the byte after the step are in T2.23); allow-list 0x1B4B1 and the GEO buffer only.
The probe has not been validated for any other use.

Purpose: milestone M3, the text codec. For each event cell the orchestrator names, it records what the
ORIGINAL game shows on screen when the party steps into that cell, and the guest RAM at that moment, so
the on-screen event text can be checked against the bytes. The tool decodes no text itself.

What it does, per cell (block, x, y, facing) of the cells file, in file order. It EDITS THE RAM of the
emulator it started. The retail install and the save slot are read only.
  0. Validation, before anything starts (named CellRefused errors): the cells file; the block (a 1024-byte
     GEO block of the install); x and y 0..15; facing 0, 2, 4 or 6; at most 120 cells; the --after-keys
     names (host hotkeys refused); --after-keys-always only with --after-keys; --max-ram-dumps at least
     2 (3 with --after-keys-always). With --save-file, a <save>.json sidecar from tools/por_area_save.py
     (if it exists) must record the block of every cell (CellRefused otherwise; --allow-other-blocks
     skips this). The save's embedded script body belongs to that block; the sidecar's ecl_body entry,
     when present, says which body was written in, and that is not checked here. --extra-poke (optional,
     repeatable): at most 4, each ADDR:VAL with VAL one byte (0..255) and ADDR in the allow-list
     EXTRA_POKE_RANGES: 0x1B4B1 (one byte, the event-id candidate) or 0x3DA10..0x3DE0F (the GEO buffer).
     Any other ADDR is refused (CellRefused) with the allowed list in the message.
  1. The approach cell is the target minus the facing vector: N (0,-1), E (+1,0), S (0,+1), W (-1,0).
     If it lies off the 16x16 map the cell is recorded `skipped: no-approach-cell`: no pokes, no dumps.
  2. The cell's GEO body is poked into 0x3DA10, only when it differs from what the buffer holds.
  3. The approach position is poked: x, y and facing' = (facing + 2) mod 8 into 0x1B4AD..0x1B4AF; `left`
     turns it to facing; wait 1.0 s; read back. A mismatch is retried once; a second mismatch fails the
     cell (approach-readback) and that cell takes no RAM dump.
  4. BASELINE: the window PNG (shots/cellNNN-before.png), the 1 MiB guest RAM (ram/cellNNN-before.bin, with
     its sha256) and the menu ink mask, compared with por_explore's reference. An abnormal baseline (the
     mask differs) is cleared by the recovery chain and the cell fails (abnormal-baseline): `up` is never
     sent on an abnormal screen.
  4b. EXTRA POKES (only with --extra-poke), after the baseline dump so the baseline shows the game as it
     was, before `up`. Each ADDR:VAL in the order given is written with GameLink.poke and read back. A
     read-back mismatch is retried once; a second mismatch fails the cell (extra-poke-readback) and no `up`
     is sent. A poke into the GEO buffer makes the next cell re-poke its own body. Each cell record carries
     `extra_pokes`: [{addr, value, observed}] (present, possibly empty, on every cell the run reached with
     the flag; absent without it).
  5. `up` (enter the cell), wait 2.0 s; the window (shots/cellNNN-after.png), the 1 MiB guest RAM
     (ram/cellNNN-after.bin) and x, y, facing. moved = the position left the approach cell; reached = the
     position is the target cell.
  6. If the menu mask differs (abnormal: text, an encounter, a door prompt), the --after-keys (default none)
     are pressed ONCE, as one batch, then 1.0 s, and the window is saved as shots/cellNNN-after-keys.png.
     If the menu is back, no recovery runs. Otherwise por_explore's recovery chain runs unchanged
     (Explorer.recover: f/e rounds, shots/abnormal-NN*.png, capped at por_explore.MAX_RECOVERIES). A chain
     that cannot clear the screen fails the cell (abnormal-stuck).
     With --after-keys-always the batch is pressed ONCE after every successful `up`, even when the menu is
     normal (then 1.0 s, shots/cellNNN-after-keys.png and ram/cellNNN-after-keys.bin). A normal screen
     after the keys is recorded as ok; an abnormal one goes to the recovery chain as above. The after-keys
     record carries `trigger` ("abnormal" or "always") and `after_keys_always`.
  7. Five failed cells in a row stop the run (aborted-consecutive-failures, exit 1). The RAM dumps are capped
     by --max-ram-dumps (default 60: 30 cells at 2 dumps each; 20 cells at 3 each with --after-keys-always).
     A cell whose dumps would exceed the cap is not started and the run stops (max-ram-dumps, exit 0); the
     cells after it are recorded not-run.
     --probe does only the first cell in the file (even when that cell is skipped).

Every GameLink write goes through GameLink.poke, which refuses any range outside POKE_WINDOWS (por_gamelink).
Keys go through por_dosbox_ui.send_keys, as in por_explore. Start mode stops ONLY the PID it launched
(por_dosbox_run.cmd_stop), even on error.

Usage
  python tools/por_event_probe.py --out DIR --save a|j --install "G:/Games/Pool of Radiance/POOLRAD" \
      --cells FILE.json [--slot 1] [--after-keys KEYS] [--max-ram-dumps 60] [--dos-files-log PATH] \
      [--after-keys-always] [--reload-each-cell] [--extra-poke ADDR:VAL]... \
      [--save-file SAVE.DAT [--allow-other-blocks]] [--dry-run] [--probe]

cells.json: {"cells": [{"block": "GEO2.DAX/20", "x": 14, "y": 5, "facing": 2, "note": "..."}, ...]}
  The cell is the one the party should ENTER; facing is the facing of that move. "note" is optional (a
  string of at most 200 characters). At most 120 cells. Unknown or missing keys are refused.
  --after-keys: comma-separated key specs (e.g. "space" or "e,space"), pressed once as one batch.

Exit codes: 0 complete, probe or max-ram-dumps; 1 error (or 5 consecutive failures); 2 refused (arguments,
cells, after-keys, install, out dir, preflight); 3 load-state finished but the image did not change.

The out dir must not exist. events.json is written in every run that got past argument validation, even on
error. The RAM dumps are large (1 MiB each): the report states the cap and the count taken.

--reload-each-cell (default off; live-tested 2026-11-20/21 in 9 runs, plan T10.2; see the status above): before every cell that has an approach cell, except the
first such cell, the probe restores the pristine saved state through the same load-state and settle the
start-up path uses (ui.load_state on --slot, then the save letter's preamble keys with their waits). One
stuck encounter then cannot poison the next cell. A reload whose image does not change fails THAT cell as
`reload-failed` (it counts toward the five-in-a-row stop) and the next cell still reloads. The report
carries `reloads` and `reload_failures`; reloads take no RAM dumps. Limits: each reload costs about 6
seconds (5 s of preamble settle, the slot select and the first load poll); the state is restored from the
save slot, never from the retail files; the recovery cap (por_explore.MAX_RECOVERIES) is still per run.

--extra-poke ADDR:VAL (default none, repeatable, at most 4; live-tested 2026-11-20 on 2 cells x 2 conditions): writes one byte of guest RAM before
`up` in every cell that reaches that step, after the baseline dump (step 4b). Refused unless ADDR is 0x1B4B1 or
inside the GEO buffer 0x3DA10..0x3DE0F; VAL is 0..255. Use it to test whether a byte changes what `up` shows; it
edits emulator RAM only. Compatible with the other options.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

import por_dosbox_run as run
import por_dosbox_ui as ui
import por_explore as ex
import por_gamelink as gl
import por_m1_capture as m1
import por_map as pm
import por_survey as survey
import por_synth_survey as ss

TOOL_VERSION = "por_event_probe/1"
SCHEMA = "openua.por-event-probe"
SCHEMA_VERSION = 1
AREA_SAVE_SCHEMA = "openua.por-area-save"     # the sidecar written by tools/por_area_save.py
MAX_CELLS = 120
DEFAULT_MAX_RAM_DUMPS = 60
RAM_DUMPS_PER_CELL = 2                   # before and after `up`
RAM_LENGTH = m1.RAM_DUMP_LENGTH          # 0x100000: the same 1 MiB dump as por_m1_capture
APPROACH_WAIT_S = ss.SURVEY_WAIT_S       # 1.0 s after the approach `left`
UP_WAIT_S = 2.0                          # after `up` (enter the cell)
AFTER_KEYS_WAIT_S = 1.0                  # after the --after-keys batch
RELOAD_COST_S = 6.0                      # one --reload-each-cell reload: 5.0 s preamble settle + slot select + first poll
REDO_ATTEMPTS = ss.REDO_ATTEMPTS         # the approach is tried at most twice
CONSECUTIVE_FAILURE_LIMIT = ss.CONSECUTIVE_FAILURE_LIMIT
NOTE_MAX = 200
EXTRA_POKE_MAX = 4
# The only guest-RAM bytes --extra-poke may write, as (start, length). Spelled out here rather than read from
# gl.POKE_WINDOWS, so a later window cannot widen this allow-list by accident.
EXTRA_POKE_RANGES = ((0x1B4B1, 1), (0x3DA10, 1024))
EXTRA_POKE_RE = re.compile(r"^(0[xX][0-9a-fA-F]+|[0-9]+):(0[xX][0-9a-fA-F]+|[0-9]+)$")
TOP_KEYS = frozenset({"cells"})
CELL_REQUIRED = frozenset({"block", "x", "y", "facing"})
CELL_KEYS = CELL_REQUIRED | {"note"}
FACING_VECTOR = {0: (0, -1), 2: (1, 0), 4: (0, 1), 6: (-1, 0)}   # N, E, S, W; y grows southwards
EXIT_OK, EXIT_ERROR, EXIT_REFUSED, EXIT_NOT_CHANGED = ex.EXIT_OK, ex.EXIT_ERROR, ex.EXIT_REFUSED, ex.EXIT_NOT_CHANGED
STOP_OK = frozenset({"complete", "probe", "max-ram-dumps"})


class CellRefused(ex.ExploreRefused):
    """Refused before or at the start (exit 2): the cells file, the after-keys, or the arguments."""


@dataclass(frozen=True)
class Cell:
    index: int          # 1-based position in the file
    block: str          # normalised "GEO2.DAX/20"
    x: int
    y: int
    facing: int
    note: Optional[str]

    def approach(self) -> Optional[Tuple[int, int]]:
        """The cell the party stands on before `up`: the target minus the facing vector, or None
        when that cell lies off the 16x16 map."""
        dx, dy = FACING_VECTOR[self.facing]
        ax, ay = self.x - dx, self.y - dy
        if 0 <= ax < ex.GRID and 0 <= ay < ex.GRID:
            return ax, ay
        return None


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------

def ram_dumps_per_cell(after_keys_always: bool) -> int:
    """RAM dumps reserved per cell: 2 (before and after `up`), plus the after-keys dump with
    --after-keys-always (that dump is taken after every `up`, normal screen or not)."""
    return RAM_DUMPS_PER_CELL + (1 if after_keys_always else 0)


def reload_problems(save: str) -> List[str]:
    """--reload-each-cell needs the save letter's preamble, the same settle the start-up path waits. The
    load-state itself is ui.load_state on the --slot the arguments check already validated."""
    preamble = ex.SAVE_PREAMBLES.get(save)
    if preamble is None or preamble not in survey.PREAMBLES:
        return [f"--reload-each-cell: no load-state settle (preamble) for save {save!r}"]
    return []


def load_saved_state(deps: m1.Deps, session: ui.Session, slot: int, save: str) -> ui.LoadResult:
    """The start-up sequence, shared by the first load and every --reload-each-cell reload: load-state on
    the slot, then, only when the image changed, the save letter's preamble keys with their waits."""
    load = ui.load_state(session, slot=slot, timeout=m1.LOAD_TIMEOUT_SECONDS)
    if load.changed:
        for pre in survey.PREAMBLES[ex.SAVE_PREAMBLES[save]]:
            ui.send_keys(session, pre["keys"], ui.DEFAULT_HOLD_MS, ui.DEFAULT_PACE_MS)
            deps.sleep(pre["wait_s"])
    return load


def frame_sha(frame: List[List[int]]) -> str:
    """sha256 of a decoded 200x320 EGA frame (row-major indices): independent of the PNG encoding."""
    return ex.sha256_bytes(b"".join(bytes(row) for row in frame))


def dismiss_labels(presses: int) -> List[str]:
    """The labels of the first `presses` dismiss presses of por_explore's chain: f1, e1, f2, e2, f3, e3."""
    labels = [f"{key}{round_no}" for round_no in range(1, ex.DISMISS_ROUNDS + 1) for key in ex.DISMISS_KEYS]
    return labels[:presses]


def parse_after_keys(text: Optional[str]) -> Tuple[str, ...]:
    """--after-keys: comma-separated key specs. Empty means none. Host hotkeys are refused here."""
    if text is None or not text.strip():
        return ()
    keys: List[str] = []
    for part in text.split(","):
        spec = part.strip()
        if not spec:
            raise CellRefused(f"CellRefused: --after-keys {text!r} has an empty key")
        try:
            parsed = ui.parse_key_spec(spec)
        except ui.UiRefused as exc:
            raise CellRefused(f"CellRefused: --after-keys: {exc}") from exc
        reason = ui.host_hotkey_reason(parsed)
        if reason is not None:
            raise CellRefused(f"CellRefused: --after-keys {spec!r} is refused: {reason}")
        keys.append(spec)
    return tuple(keys)


def _int_literal(text: str) -> int:
    """0x.. hex or plain decimal (the EXTRA_POKE_RE shapes only)."""
    return int(text, 16) if text[:2].lower() == "0x" else int(text, 10)


def allowed_extra_poke_text() -> str:
    return ", ".join(f"{start:#x}..{start + size - 1:#x}" if size > 1 else f"{start:#x}"
                     for start, size in EXTRA_POKE_RANGES)


def parse_extra_pokes(items: Optional[Sequence[str]]) -> Tuple[Tuple[int, int], ...]:
    """--extra-poke ADDR:VAL, in the order given. Empty when none. Raises CellRefused, naming the first problem."""
    if not items:
        return ()
    if len(items) > EXTRA_POKE_MAX:
        raise CellRefused(f"CellRefused: at most {EXTRA_POKE_MAX} --extra-poke, not {len(items)}")
    pokes: List[Tuple[int, int]] = []
    for raw in items:
        match = EXTRA_POKE_RE.match(raw.strip())
        if match is None:
            raise CellRefused(f"CellRefused: --extra-poke {raw!r} is not ADDR:VAL (hex 0x.. or decimal)")
        addr, value = _int_literal(match.group(1)), _int_literal(match.group(2))
        if not any(start <= addr < start + size for start, size in EXTRA_POKE_RANGES):
            raise CellRefused(f"CellRefused: --extra-poke address {addr:#x} is not allowed; the allowed "
                              f"addresses are {allowed_extra_poke_text()}")
        if not 0 <= value <= 255:
            raise CellRefused(f"CellRefused: --extra-poke value {value} is not one byte (0..255)")
        pokes.append((addr, value))
    return tuple(pokes)


def parse_cells(raw: bytes, known_blocks: Set[str]) -> List[Cell]:
    """Validate a cells file. Raises CellRefused, naming the first problem found."""
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError) as exc:
        raise CellRefused(f"CellRefused: cells file is not valid JSON: {exc}") from exc
    if not isinstance(doc, dict) or set(doc) != TOP_KEYS:
        raise CellRefused("CellRefused: the top level must be an object with exactly the key 'cells'")
    items = doc["cells"]
    if not isinstance(items, list) or not items:
        raise CellRefused("CellRefused: 'cells' must be a non-empty list")
    if len(items) > MAX_CELLS:
        raise CellRefused(f"CellRefused: {len(items)} cells exceeds the cap of {MAX_CELLS}")
    out: List[Cell] = []
    for number, item in enumerate(items, start=1):
        where = f"CellRefused: cells[{number - 1}]"
        if not isinstance(item, dict):
            raise CellRefused(f"{where} must be an object (got {type(item).__name__})")
        missing = sorted(CELL_REQUIRED - set(item))
        extra = sorted(set(item) - CELL_KEYS)
        if missing:
            raise CellRefused(f"{where} is missing the keys {missing}")
        if extra:
            raise CellRefused(f"{where} has unknown keys {extra} (allowed: block, x, y, facing, note)")
        block = item["block"]
        match = ss.GEO_FILE_LABEL.match(block) if isinstance(block, str) else None
        if match is None:
            raise CellRefused(f"{where}: block {block!r} is not DAXNAME/ID (e.g. GEO2.DAX/20)")
        name = f"{match.group(1).upper()}/{int(match.group(2))}"
        if name not in known_blocks:
            raise CellRefused(f"{where}: unknown block {block!r}: not a 1024-byte GEO block of the install")
        x, y, facing = item["x"], item["y"], item["facing"]
        for key, value in (("x", x), ("y", y)):
            if not ss.is_int(value) or not 0 <= value < ex.GRID:
                raise CellRefused(f"{where}: {key} must be an integer 0..{ex.GRID - 1}, not {value!r}")
        if not ss.is_int(facing) or facing not in ex.FACINGS:
            raise CellRefused(f"{where}: facing must be one of {list(ex.FACINGS)}, not {facing!r}")
        note = item.get("note")
        if note is not None and (not isinstance(note, str) or len(note) > NOTE_MAX):
            raise CellRefused(f"{where}: note must be a string of at most {NOTE_MAX} characters")
        out.append(Cell(index=number, block=name, x=x, y=y, facing=facing, note=note))
    return out


def read_save_block(save_file: Optional[Path]) -> Optional[str]:
    """The GEO block a por_area_save copy was made for, from the <save>.json sidecar next to it, as
    "GEO2.DAX/20". None when no save file was given or it has no sidecar (the check does not apply).
    Raises CellRefused when the sidecar exists but is not a readable por_area_save sidecar."""
    if save_file is None:
        return None
    side = save_file.with_name(save_file.name + ".json")
    if not side.is_file():
        return None
    try:
        doc = json.loads(side.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, ValueError) as exc:
        raise CellRefused(f"CellRefused: sidecar {side} is not readable JSON: {exc}") from exc
    if not isinstance(doc, dict) or doc.get("schema") != AREA_SAVE_SCHEMA:
        raise CellRefused(f"CellRefused: {side.name} is not an {AREA_SAVE_SCHEMA} sidecar")
    area, block = doc.get("area"), doc.get("block")
    if not ss.is_int(area) or not ss.is_int(block):
        raise CellRefused(f"CellRefused: {side.name} has no integer area and block")
    return f"GEO{area}.DAX/{block}"


def refuse_other_blocks(cells: List[Cell], saved_block: str, save_file: Path) -> None:
    """The embedded script body in a saved copy belongs to the block it was made for, so a cell on any
    other block would run the wrong script. Refuses the first such cell, by name."""
    for cell_ in cells:
        if cell_.block != saved_block:
            raise CellRefused(
                f"CellRefused: cells[{cell_.index - 1}] is on {cell_.block}, but {save_file.name} was made "
                f"for {saved_block}. The save embeds the script body of {saved_block} (bytes 5119..12797), "
                f"so text and events on {cell_.block} would come from the wrong script. Use cells on "
                f"{saved_block}, or pass --allow-other-blocks to probe them anyway.")


def render_plan(out_dir: Path, install: Path, save: str, slot: int, cells_path: Path,
                cells: Sequence[Cell], probe: bool, max_ram_dumps: int, after_keys: Sequence[str],
                dos_files_log: Optional[Path], checks: Sequence[run.Check],
                after_keys_always: bool = False, reload_each_cell: bool = False,
                extra_pokes: Sequence[Tuple[int, int]] = ()) -> str:
    preamble = ex.SAVE_PREAMBLES.get(save, "(refused)")
    per_cell = ram_dumps_per_cell(after_keys_always)
    blocks = sorted({c.block for c in cells})
    off_map = sum(1 for c in cells if c.approach() is None)
    lines = [
        "por_event_probe plan (nothing started, nothing written)",
        "mode:          start (a visible DOSBox-X this tool launches and stops, our PID only)",
        f"out dir:       {out_dir} (must not exist)",
        f"install:       {install} (read-only)",
        f"slot:          {slot} (load-state runs first)",
        f"save letter:   {save} -> preamble {preamble}",
    ]
    for pre in survey.PREAMBLES.get(preamble, ()):
        lines.append(f"  keys {list(pre['keys'])}, then wait {pre['wait_s']:g} s")
    lines += [
        f"cells:         {len(cells)} from {cells_path} ({len(blocks)} blocks, {off_map} with no approach cell)",
        f"reload each cell: {'yes' if reload_each_cell else 'no'}"
        + (f" (before each cell but the first: load-state on slot {slot}, then the preamble; "
           f"about {RELOAD_COST_S:g} s each; never the retail files)" if reload_each_cell else ""),
        "per cell:      poke GEO if changed; poke approach x,y,facing+2; press left; wait "
        f"{APPROACH_WAIT_S:g} s; read back (retry once); baseline window + RAM; "
        + ("extra pokes (read back, retry once); " if extra_pokes else "")
        + f"press up; wait {UP_WAIT_S:g} s; window + RAM; if abnormal: after-keys once, then the recovery chain",
        "extra pokes:  "
        + (", ".join(f"{addr:#x}={value:#04x}" for addr, value in extra_pokes)
           + " (after the baseline dump, before up, in this order)" if extra_pokes else "none"),
        f"after keys:    {', '.join(after_keys) if after_keys else 'none'}"
        f"{' (after every up: --after-keys-always)' if after_keys_always else ''}",
        f"mode flags:    {'probe (first cell only)' if probe else 'full run'}",
        f"poke windows:  {', '.join(f'[{a:#x}, {a + b:#x})' for a, b in gl.POKE_WINDOWS)}",
        f"caps:          {MAX_CELLS} cells, {max_ram_dumps} RAM dumps of {RAM_LENGTH:#x} bytes "
        f"({per_cell} per cell), {CONSECUTIVE_FAILURE_LIMIT} consecutive failures stop the run, "
        f"recovery cap {ex.MAX_RECOVERIES}",
        f"dos files log: {dos_files_log if dos_files_log is not None else 'off'}",
        "checks:",
    ]
    for c in checks:
        lines.append(f"  [{'PASS' if c.ok else 'FAIL'}] {c.name}: {c.detail}")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# The probe: por_synth_survey's Surveyor (the walk switched off, no GEO area check) plus the cell logic
# ---------------------------------------------------------------------------

def _new_record(cell: Cell) -> Dict[str, Any]:
    return {"index": cell.index, "block": cell.block, "x": cell.x, "y": cell.y, "facing": cell.facing,
            "note": cell.note, "status": None, "reason": None, "detail": None, "approach": None,
            "geo_poked": False, "approach_attempts": 0, "approach_observed_hex": None,
            "baseline": None, "after": None, "after_keys": None, "recovery": None}


def _not_run(cell: Cell, reason: str) -> Dict[str, Any]:
    record = _new_record(cell)
    record["status"], record["reason"] = "not-run", reason
    return record


class ProbeRun:
    """Runs the cells against one Surveyor. Owns the RAM bookkeeping, the failure list and the records."""

    def __init__(self, *, explorer: ss.Surveyor, link: Any, bodies: Dict[str, bytes], out_dir: Path,
                 original_sha: str, max_ram_dumps: int, after_keys: Sequence[str],
                 after_keys_always: bool = False, reload_each_cell: bool = False,
                 reload_fn: Optional[Callable[[], ui.LoadResult]] = None,
                 extra_pokes: Sequence[Tuple[int, int]] = ()):
        self.explorer = explorer
        self.extra_pokes = tuple(extra_pokes)
        self.link = link
        self.bodies = bodies
        self.out_dir = out_dir
        self.original_sha = original_sha
        self.current_sha = original_sha     # what the GEO buffer holds now
        self.max_ram_dumps = max_ram_dumps
        self.after_keys = tuple(after_keys)
        self.after_keys_always = after_keys_always
        self.dumps_per_cell = ram_dumps_per_cell(after_keys_always)
        self.reload_each_cell = reload_each_cell
        self.reload_fn = reload_fn          # restores the saved state (load_saved_state, bound by the run)
        self.touched = False                # a cell with an approach has started: the game is no longer pristine
        self.reloads = 0
        self.reload_failures = 0
        self.geo_pokes = 0
        self.pos_pokes = 0
        self.attempts = 0
        self.ram_dumps = 0
        self.ram_bytes = 0
        self.records: List[Dict[str, Any]] = []
        self.failed: List[Dict[str, Any]] = []
        self.consecutive = 0
        self.stop_status: Optional[str] = None

    # -- files -----------------------------------------------------------

    def _save_png(self, rel: str, png: bytes) -> Dict[str, Any]:
        target = self.out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(png)
        return {"file": rel, "bytes": len(png), "sha256": ex.sha256_bytes(png)}

    def _record_file(self, rel: str) -> Dict[str, Any]:
        target = self.out_dir / rel
        if not target.is_file():
            return {"file": rel, "bytes": None, "sha256": None}
        data = target.read_bytes()
        return {"file": rel, "bytes": len(data), "sha256": ex.sha256_bytes(data)}

    def _dump(self, rel: str) -> Dict[str, Any]:
        if self.ram_dumps >= self.max_ram_dumps:
            raise RuntimeError("RAM dump cap exceeded (the cell loop checks the cap before a cell)")
        data = self.link.dump_memory(0, RAM_LENGTH)
        if len(data) != RAM_LENGTH:
            raise gl.GameLinkError(f"short RAM dump: {len(data)} bytes, expected {RAM_LENGTH}")
        target = self.out_dir / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(data)
        self.ram_dumps += 1
        self.ram_bytes += len(data)
        return {"file": rel, "bytes": len(data), "sha256": ex.sha256_bytes(data)}

    # -- recovery (por_explore's chain, reused) ----------------------------

    def _recover(self, rec: Dict[str, Any], png: bytes, pos: ex.Pos) -> Optional[str]:
        """Run por_explore's recovery chain on an abnormal screen. Returns None when it cleared the
        screen, else the detail of the anomaly it raised."""
        explorer = self.explorer
        number = explorer.recoveries + 1
        keys_before = explorer.keys_sent
        events_before = len(explorer.events)
        try:
            explorer.recover(png, pos)
        except ex.Anomaly as exc:
            rec["recovery"] = {"n": number, "ok": False,
                               "presses": dismiss_labels(explorer.keys_sent - keys_before),
                               "detail": str(exc)}
            return str(exc)
        labels = dismiss_labels(explorer.keys_sent - keys_before)
        rel = f"shots/abnormal-{number:02d}.png"
        rec["recovery"] = {
            "n": number, "ok": True, "png": self._record_file(rel),
            "presses": labels,
            "after_pngs": [self._record_file(f"shots/abnormal-{number:02d}-after-{label}.png") for label in labels],
            "events": explorer.events[events_before:],
            "pos_after": explorer.cur.as_json(),
        }
        return None

    def _fail(self, rec: Dict[str, Any], reason: str, detail: Optional[str]) -> Dict[str, Any]:
        rec["status"], rec["reason"], rec["detail"] = "failed", reason, detail
        self.failed.append({"index": rec["index"], "block": rec["block"], "x": rec["x"], "y": rec["y"],
                            "facing": rec["facing"], "reason": reason, "detail": detail})
        return rec

    # -- one cell ----------------------------------------------------------

    def _cell(self, cell: Cell) -> Dict[str, Any]:
        rec = _new_record(cell)
        approach = cell.approach()
        if approach is None:
            rec["status"], rec["reason"] = "skipped", "no-approach-cell"
            return rec
        ax, ay = approach
        expected = bytes((ax, ay, cell.facing))
        rec["approach"] = {"x": ax, "y": ay, "facing": cell.facing}
        if self.extra_pokes:
            rec["extra_pokes"] = []
        n = cell.index
        tol = ex.MENU_MASK_TOLERANCE

        # (2) the cell's map body, only when it differs from the buffer
        body = self.bodies[cell.block]
        sha = ex.sha256_bytes(body)
        if sha != self.current_sha:
            self.link.poke(ex.GEO_ADDRESS, body)
            self.current_sha = sha
            self.geo_pokes += 1
            rec["geo_poked"] = True

        # (3) the approach position, turned to the move's facing; one retry
        observed = b""
        for attempt in range(1, REDO_ATTEMPTS + 1):
            self.link.poke(ex.POS_ADDRESS, bytes((ax, ay, ss.pre_turn_facing(cell.facing))))
            self.pos_pokes += 1
            self.explorer._send("left", APPROACH_WAIT_S)
            self.attempts += 1
            observed = self.link.peek(ex.POS_ADDRESS, ex.POS_LENGTH)
            rec["approach_attempts"] = attempt
            if observed == expected:
                break
        rec["approach_observed_hex"] = observed.hex()
        if observed != expected:
            return self._fail(rec, "approach-readback",
                              f"observed {observed.hex()}, expected {expected.hex()} after "
                              f"{rec['approach_attempts']} attempt(s)")

        # (4) BASELINE: window, RAM, menu mask
        try:
            png0, frame0 = self.explorer._grab()
        except ex.Anomaly as exc:
            return self._fail(rec, "undecodable-before", str(exc))
        mask0 = ex.menu_mask(frame0)
        self.explorer.last_mask = mask0
        diff0 = ex.menu_mask_diff(self.explorer.menu_ref, mask0)
        rec["baseline"] = {
            "pos": ex.Pos(ax, ay, cell.facing).as_json(),
            "png": self._save_png(f"shots/cell{n:03d}-before.png", png0),
            "ram": self._dump(f"ram/cell{n:03d}-before.bin"),
            "frame_sha256": frame_sha(frame0),
            "mask_diff": diff0,
            "abnormal": diff0 > tol,
        }
        if diff0 > tol:
            detail = self._recover(rec, png0, ex.Pos(ax, ay, cell.facing))
            if detail is not None:
                return self._fail(rec, "abnormal-stuck", detail)
            return self._fail(rec, "abnormal-baseline",
                              "the screen was abnormal before `up`; the recovery chain cleared it")

        # (4b) EXTRA POKES, in the order given, after the baseline dump and before `up`. Each is read back;
        # a mismatch is retried once (as the approach poke is), then the cell fails and takes no `up`.
        for addr, value in self.extra_pokes:
            if ex.GEO_ADDRESS <= addr < ex.GEO_ADDRESS + ex.GEO_LENGTH:
                self.current_sha = None         # the buffer no longer holds the cell's body: re-poke it next cell
            entry: Dict[str, Any] = {"addr": addr, "value": value, "observed": None}
            rec["extra_pokes"].append(entry)
            attempts = 0
            for attempt in range(1, REDO_ATTEMPTS + 1):
                attempts = attempt
                try:
                    back = self.link.poke(addr, bytes((value,)))
                except gl.GameLinkReadBackError as exc:
                    back = exc.observed
                entry["observed"] = back[0]
                if back[0] == value:
                    break
            if entry["observed"] != value:
                return self._fail(rec, "extra-poke-readback",
                                  f"observed {entry['observed']:#04x} at {addr:#x}, expected {value:#04x} "
                                  f"after {attempts} attempt(s)")

        # (5) `up`: enter the cell; window, RAM, position
        self.explorer._send("up", UP_WAIT_S)
        grab_error: Optional[str] = None
        try:
            png1, frame1 = self.explorer._grab()
        except ex.Anomaly as exc:
            png1, frame1, grab_error = None, None, str(exc)
        pos = self.explorer.read_state()
        ram1 = self._dump(f"ram/cell{n:03d}-after.bin")
        if frame1 is None:
            rec["after"] = {"pos": pos.as_json(), "moved": pos.xy != (ax, ay), "reached": pos.xy == (cell.x, cell.y),
                            "abnormal": None, "mask_diff": None, "frame_sha256": None, "png": None,
                            "ram": ram1}
            return self._fail(rec, "undecodable-after", grab_error)
        mask1 = ex.menu_mask(frame1)
        self.explorer.last_mask = mask1
        diff1 = ex.menu_mask_diff(self.explorer.menu_ref, mask1)
        abnormal = diff1 > tol
        rec["after"] = {"pos": pos.as_json(), "moved": pos.xy != (ax, ay), "reached": pos.xy == (cell.x, cell.y),
                        "abnormal": abnormal, "mask_diff": diff1, "frame_sha256": frame_sha(frame1),
                        "png": self._save_png(f"shots/cell{n:03d}-after.png", png1), "ram": ram1}

        # (6) after-keys: pressed ONCE, as one batch, on an abnormal screen; with --after-keys-always after
        # every `up`, normal screen or not. Then the recovery chain only if the screen is still abnormal.
        pressing = bool(self.after_keys) and (abnormal or self.after_keys_always)
        if not pressing and not abnormal:
            rec["status"] = "ok"
            return rec
        recover_png, recover_pos = png1, pos
        if pressing:
            ui.send_keys(self.explorer.session, self.after_keys, ui.DEFAULT_HOLD_MS, ui.DEFAULT_PACE_MS)
            self.explorer.keys_sent += len(self.after_keys)
            self.explorer.deps.sleep(AFTER_KEYS_WAIT_S)
            try:
                png2, frame2 = self.explorer._grab()
            except ex.Anomaly as exc:
                return self._fail(rec, "undecodable-after-keys", str(exc))
            mask2 = ex.menu_mask(frame2)
            self.explorer.last_mask = mask2
            diff2 = ex.menu_mask_diff(self.explorer.menu_ref, mask2)
            pos2 = self.explorer.read_state()
            ram2 = self._dump(f"ram/cell{n:03d}-after-keys.bin") if self.after_keys_always else None
            rec["after_keys"] = {"keys": list(self.after_keys), "trigger": "abnormal" if abnormal else "always",
                                 "after_keys_always": self.after_keys_always,
                                 "png": self._save_png(f"shots/cell{n:03d}-after-keys.png", png2),
                                 "ram": ram2, "mask_diff": diff2, "abnormal": diff2 > tol,
                                 "frame_sha256": frame_sha(frame2), "pos": pos2.as_json()}
            if diff2 <= tol:
                # The keys left a normal screen: por_explore's chain must not run on it.
                if abnormal:
                    rec["recovery"] = {"ok": True, "by": "after-keys", "presses": []}
                rec["status"] = "abnormal-recovered" if abnormal else "ok"
                return rec
            recover_png, recover_pos = png2, pos2
        detail = self._recover(rec, recover_png, recover_pos)
        if detail is not None:
            return self._fail(rec, "abnormal-stuck", detail)
        rec["status"] = "abnormal-recovered"
        return rec

    # -- the loop ----------------------------------------------------------

    # -- reload (--reload-each-cell) ----------------------------------------

    def _reload(self) -> Dict[str, Any]:
        """Restore the pristine saved state through reload_fn (the start-up load and settle). A load whose
        image does not change, or a GameLink/UI error, is a failed reload. Only a successful reload resets
        what the GEO buffer holds to the original body."""
        self.reloads += 1
        try:
            load = self.reload_fn()
        except (ui.UiError, gl.GameLinkError) as exc:
            self.reload_failures += 1
            return {"ok": False, "load": None, "detail": f"{type(exc).__name__}: {exc}"}
        if not load.changed:
            self.reload_failures += 1
            return {"ok": False, "load": load.as_json(),
                    "detail": "load-state finished but the image did not change"}
        self.current_sha = self.original_sha
        return {"ok": True, "load": load.as_json(), "detail": None}

    def run(self, cells: Sequence[Cell], probe: bool) -> str:
        """Returns the status: complete, probe, max-ram-dumps or aborted-consecutive-failures. Every
        cell gets a record; cells after a stop are recorded not-run with the reason."""
        for cell in cells:
            if (self.stop_status is None and cell.approach() is not None
                    and self.ram_dumps + self.dumps_per_cell > self.max_ram_dumps):
                self.stop_status = "max-ram-dumps"
            if self.stop_status is not None:
                self.records.append(_not_run(cell, self.stop_status))
                continue
            reload: Optional[Dict[str, Any]] = None
            if self.reload_each_cell and cell.approach() is not None:
                if self.touched:               # the first cell starts from the pristine state: no reload
                    reload = self._reload()
                self.touched = True
            if reload is not None and not reload["ok"]:
                # The cell is never started on a state that could not be restored; the next cell reloads again.
                record = _new_record(cell)
                record["reload"] = reload
                self._fail(record, "reload-failed", reload["detail"])
            else:
                record = self._cell(cell)
                if reload is not None:
                    record["reload"] = reload
            self.records.append(record)
            if record["status"] == "failed":
                self.consecutive += 1
                if self.consecutive >= CONSECUTIVE_FAILURE_LIMIT:
                    self.stop_status = "aborted-consecutive-failures"
            elif record["status"] in ("ok", "abnormal-recovered"):
                self.consecutive = 0
            if probe and self.stop_status is None:
                self.stop_status = "probe"
        return self.stop_status or "complete"


# ---------------------------------------------------------------------------
# The run
# ---------------------------------------------------------------------------

def _report_base(install: Path, out_dir: Path, save: str, slot: int, pid: Optional[int],
                 cells_path: Path, cells_sha: str, cells: Sequence[Cell], probe: bool,
                 max_ram_dumps: int, after_keys: Sequence[str], dos_files_log: Optional[Path],
                 index: Optional[ex.GeoIndex], after_keys_always: bool = False) -> Dict[str, Any]:
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL_VERSION,
        "versions": {"por_event_probe": TOOL_VERSION, "por_synth_survey": ss.TOOL_VERSION,
                     "por_explore": ex.TOOL_VERSION, "por_dosbox_run": run.TOOL_VERSION,
                     "por_dosbox_ui": ui.TOOL_VERSION, "por_m1_capture": m1.TOOL_VERSION,
                     "por_survey": survey.TOOL_VERSION, "por_map": pm.SCHEMA,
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
        "caps": {"max_cells": MAX_CELLS,
                 "max_ram_dumps": max_ram_dumps,
                 "ram_dumps_per_cell": ram_dumps_per_cell(after_keys_always),
                 "after_keys_always": after_keys_always,
                 "ram_dump_length": RAM_LENGTH,
                 "approach_wait_s": APPROACH_WAIT_S,
                 "up_wait_s": UP_WAIT_S,
                 "after_keys_wait_s": AFTER_KEYS_WAIT_S,
                 "redo_attempts": REDO_ATTEMPTS,
                 "consecutive_failure_limit": CONSECUTIVE_FAILURE_LIMIT,
                 "recovery_cap": ex.MAX_RECOVERIES,
                 "poke_windows": [[start, size] for start, size in gl.POKE_WINDOWS]},
        "after_keys": list(after_keys),
        "after_keys_always": after_keys_always,
        "install": str(install),
        "out_dir": str(out_dir),
        "cells": {"path": str(cells_path), "sha256": cells_sha, "count": len(cells), "probe": probe},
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
        "ram_dumps": None,
        "records": [],
        "failed": [],
        "events": [],
        "stop_exit": None,
        "link_close_error": None,
        "started_utc": None,
        "finished_utc": None,
    }


def _fill_report(report: Dict[str, Any], explorer: Optional[ss.Surveyor], pr: Optional[ProbeRun],
                 cell_count: int, reload_each_cell: bool = False) -> None:
    records = pr.records if pr else []
    by_status: Dict[str, int] = {}
    for record in records:
        by_status[record["status"]] = by_status.get(record["status"], 0) + 1
    after = [r["after"] for r in records if r.get("after")]
    report["counts"] = {
        "cells": cell_count,
        "cells_processed": sum(1 for r in records if r["status"] != "not-run"),
        "ok": by_status.get("ok", 0),
        "abnormal_recovered": by_status.get("abnormal-recovered", 0),
        "failed": by_status.get("failed", 0),
        "skipped": by_status.get("skipped", 0),
        "not_run": by_status.get("not-run", 0),
        "moved": sum(1 for a in after if a["moved"]),
        "reached": sum(1 for a in after if a["reached"]),
        "abnormal_after_up": sum(1 for a in after if a["abnormal"]),
        "approach_attempts": pr.attempts if pr else 0,
        "geo_pokes": pr.geo_pokes if pr else 0,
        "pos_pokes": pr.pos_pokes if pr else 0,
        "keys_sent": explorer.keys_sent if explorer else 0,
        "recoveries": explorer.recoveries if explorer else 0,
    }
    report["ram_dumps"] = {"count": pr.ram_dumps if pr else 0, "cap": pr.max_ram_dumps if pr else None,
                           "bytes_each": RAM_LENGTH, "total_bytes": pr.ram_bytes if pr else 0}
    report["records"] = records
    report["failed"] = pr.failed if pr else []
    report["events"] = explorer.events if explorer else []
    if reload_each_cell:    # written only with the flag, so a run without it keeps the same events.json
        report["reload_each_cell"] = True
        report["reloads"] = pr.reloads if pr else 0
        report["reload_failures"] = pr.reload_failures if pr else 0


def run_event_probe(out_dir: Path, save: str, install: Path, slot: int, cells_path: Path,
                    after_keys_text: Optional[str], max_ram_dumps: int, probe: bool,
                    dos_files_log: Optional[Path], deps: m1.Deps,
                    dry_run: bool = False, after_keys_always: bool = False,
                    reload_each_cell: bool = False, save_file: Optional[Path] = None,
                    allow_other_blocks: bool = False,
                    extra_poke_args: Optional[Sequence[str]] = None) -> Tuple[int, Dict[str, Any]]:
    problems = survey.argument_problems(slot, False, None, dos_files_log)
    problems += ex.argument_problems(save, ex.DEFAULT_MAX_VIEWS, ex.DEFAULT_MAX_MINUTES, install, out_dir)
    if not cells_path.is_file():
        problems.append(f"--cells {cells_path} is not a file")
    if after_keys_always and not (after_keys_text or "").strip():
        problems.append("--after-keys-always needs --after-keys (the keys it presses after every up)")
    per_cell = ram_dumps_per_cell(after_keys_always)
    if max_ram_dumps < per_cell:
        note = " with --after-keys-always" if after_keys_always else ""
        problems.append(f"--max-ram-dumps must be at least {per_cell} (one cell{note}), not {max_ram_dumps}")
    if reload_each_cell:
        problems += reload_problems(save)
    if problems:
        raise CellRefused("; ".join(problems))
    after_keys = parse_after_keys(after_keys_text)
    extra_pokes = parse_extra_pokes(extra_poke_args)

    # Everything below is read-only and runs before anything is started or written.
    index = ex.index_geo_blocks(install)
    bodies = ss.geo_bodies(install)
    try:
        raw = cells_path.read_bytes()
    except OSError as exc:
        raise CellRefused(f"CellRefused: cannot read {cells_path}: {exc}") from exc
    cells = parse_cells(raw, set(bodies))
    if save_file is not None and not allow_other_blocks:
        saved_block = read_save_block(save_file)
        if saved_block is not None:
            refuse_other_blocks(cells, saved_block, save_file)
    cells_sha = ex.sha256_bytes(raw)

    if dry_run:
        checks = run.start_checks(deps.paths, deps.lister(), dos_files_log)
        plan = render_plan(out_dir, install, save, slot, cells_path, cells, probe, max_ram_dumps,
                           after_keys, dos_files_log, checks, after_keys_always, reload_each_cell,
                           extra_pokes)
        return (EXIT_OK if not run.failed(checks) else EXIT_REFUSED), {"dry_run": True, "plan": plan}

    out_dir.mkdir(parents=True)
    (out_dir / "shots").mkdir()
    (out_dir / "ram").mkdir()
    report = _report_base(install, out_dir, save, slot, None, cells_path, cells_sha, cells, probe,
                          max_ram_dumps, after_keys, dos_files_log, index, after_keys_always)
    report["started_utc"] = deps.now().isoformat(timespec="seconds")
    code = EXIT_ERROR
    we_started = False       # set only after the preflight passes, so a foreign pid.json is never ours
    link: Any = None
    explorer: Optional[ss.Surveyor] = None
    pr: Optional[ProbeRun] = None
    status = "error"
    try:
        checks = run.start_checks(deps.paths, deps.lister(), dos_files_log)
        if run.failed(checks):
            raise CellRefused("; ".join(f"{c.name}: {c.detail}" for c in run.failed(checks)))
        we_started = True
        _, record = run.start_process(deps.paths, deps.lister, deps.launcher, visible=True,
                                      dos_files_log=dos_files_log)
        if record is None:
            raise CellRefused("start refused at the last moment (another dosbox-x appeared?)")
        report["launch"] = record
        pid = int(record["pid"])
        report["pid"] = pid
        report["gamelink_status"] = m1.wait_for_gamelink(deps, pid, m1.GAMELINK_WAIT_SECONDS)
        session = ui.Session(pid=pid, win32=deps.win32, paths=deps.paths, lister=deps.lister,
                             sleep=deps.sleep, clock=deps.clock)
        m1.wait_for_menu(deps, session, m1.WINDOW_WAIT_SECONDS)
        load = load_saved_state(deps, session, slot, save)
        report["load"] = load.as_json()
        if not load.changed:
            status = "load-not-changed"
            code = EXIT_NOT_CHANGED
        else:
            link = deps.link_factory(pid, ex.LINK_TIMEOUT)
            explorer = ss.Surveyor(session=session, link=link, deps=deps, out_dir=out_dir, index=index,
                                   views_file=None, max_views=MAX_CELLS,
                                   max_minutes=ex.DEFAULT_MAX_MINUTES)
            explorer.take_menu_reference()   # refuses (exit 2) when the menu's ink mask is empty or full
            original = link.peek(ex.GEO_ADDRESS, ex.GEO_LENGTH)
            original_sha = ex.sha256_bytes(original)
            report["original_geo"] = {"sha256": original_sha, "block": index.name_for(original_sha),
                                      "length": len(original)}
            pr = ProbeRun(explorer=explorer, link=link, bodies=bodies, out_dir=out_dir,
                          original_sha=original_sha, max_ram_dumps=max_ram_dumps, after_keys=after_keys,
                          after_keys_always=after_keys_always, reload_each_cell=reload_each_cell,
                          reload_fn=((lambda: load_saved_state(deps, session, slot, save))
                                     if reload_each_cell else None),
                          extra_pokes=extra_pokes)
            status = pr.run(cells, probe)
            code = EXIT_OK if status in STOP_OK else EXIT_ERROR
    except CellRefused as exc:
        code, status = EXIT_REFUSED, "refused"
        report["refused"] = str(exc)
    except (ui.UiRefused, gl.GameLinkRefused) as exc:
        code, status = EXIT_REFUSED, "refused"
        report["refused"] = str(exc)
    except Exception as exc:  # reported, not swallowed: events.json records it
        code, status = EXIT_ERROR, "error"
        report["error"] = f"{type(exc).__name__}: {exc}"
    finally:
        try:
            if link is not None:
                link.close()
        except Exception as exc:  # a failed close is reported, never hides the outcome
            report["link_close_error"] = f"{type(exc).__name__}: {exc}"
        scratch = out_dir / ex.SCRATCH_NAME
        if scratch.exists():
            scratch.unlink()
        if we_started and deps.paths.pid_file.exists():
            stop_code = run.cmd_stop(deps.paths, deps.lister, deps.killer, dry_run=False,
                                     sleep=deps.sleep, clock=deps.clock)
            report["stop_exit"] = stop_code
            if stop_code != 0:  # a probe that cannot stop its own process is an error
                code, status = EXIT_ERROR, "error"
                stop_message = f"stop of our PID failed (exit {stop_code}); pid.json kept"
                report["error"] = (f"{report['error']}; {stop_message}" if report.get("error")
                                   else stop_message)
        _fill_report(report, explorer, pr, len(cells), reload_each_cell=reload_each_cell)
        report["status"] = status
        report["exit_code"] = code
        report["finished_utc"] = deps.now().isoformat(timespec="seconds")
        (out_dir / "events.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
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
    parser.add_argument("--cells", type=Path, required=True, help="cells JSON (see the module doc)")
    parser.add_argument("--slot", type=int, default=1, help=f"save slot {ui.SLOT_MIN}..{ui.SLOT_MAX} (default 1)")
    parser.add_argument("--after-keys", type=str, default="",
                        help="comma-separated keys pressed once, as one batch, on an abnormal screen (default none)")
    parser.add_argument("--after-keys-always", action="store_true",
                        help="also press --after-keys once after every successful `up`, even on a normal "
                             "screen (needs --after-keys; 3 RAM dumps per cell)")
    parser.add_argument("--reload-each-cell", action="store_true",
                        help="restore the saved state (load-state, then the save preamble) before every cell "
                             "except the first; a failed reload fails that cell (live-tested 2026-11-20/21, about 10 runs, no reload failures)")
    parser.add_argument("--extra-poke", action="append", default=None, metavar="ADDR:VAL", dest="extra_poke",
                        help="write one byte (VAL 0..255, hex or decimal) at ADDR before `up` in every cell, after "
                             "the baseline dump; ADDR must be 0x1B4B1 or 0x3DA10..0x3DE0F; repeatable, at most "
                             f"{EXTRA_POKE_MAX} (live-tested 2026-11-20 on 2 cells x 2 conditions)")
    parser.add_argument("--max-ram-dumps", type=int, default=DEFAULT_MAX_RAM_DUMPS,
                        help=f"cap on 1 MiB RAM dumps; 2 per cell, 3 with --after-keys-always "
                             f"(default {DEFAULT_MAX_RAM_DUMPS})")
    parser.add_argument("--dos-files-log", type=Path, default=None,
                        help="log DOS file opens to this NEW file under data/work")
    parser.add_argument("--save-file", type=Path, default=None,
                        help="the SAVGAM?.DAT copy that is loaded; if <save-file>.json (a por_area_save sidecar) "
                             "exists, every cell must be on the block it records")
    parser.add_argument("--allow-other-blocks", action="store_true",
                        help="skip the --save-file block check (cells on other blocks run the saved copy's "
                             "embedded script body, which belongs to the sidecar's block)")
    parser.add_argument("--dry-run", action="store_true", help="print the plan; start nothing, write nothing")
    parser.add_argument("--probe", action="store_true", help="process only the first cell")
    return parser


def main(argv: Optional[Sequence[str]] = None, *, deps: Optional[m1.Deps] = None) -> int:
    args = build_parser().parse_args(argv)
    deps = deps or m1.default_deps()
    out_dir = Path(os.path.abspath(args.out))
    install = Path(os.path.abspath(args.install))
    cells_path = Path(os.path.abspath(args.cells))
    dos_log = Path(os.path.abspath(args.dos_files_log)) if args.dos_files_log else None
    try:
        code, report = run_event_probe(out_dir, args.save, install, args.slot, cells_path, args.after_keys,
                                       args.max_ram_dumps, args.probe, dos_log, deps,
                                       dry_run=args.dry_run, after_keys_always=args.after_keys_always,
                                       reload_each_cell=args.reload_each_cell,
                                       save_file=Path(os.path.abspath(args.save_file)) if args.save_file else None,
                                       allow_other_blocks=args.allow_other_blocks,
                                       extra_poke_args=args.extra_poke)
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
        print("load-state: the image did not change; no probe was run", file=sys.stderr)
    return code


if __name__ == "__main__":
    sys.exit(main())
