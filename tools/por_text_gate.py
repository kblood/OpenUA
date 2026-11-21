#!/usr/bin/env python3
"""Pool of Radiance on-screen text gate (M3): aggregate the RAM text diff over event runs.

Status: OBSERVATION-ONLY GATE EVALUATOR. ``playable: false``, ``accepted: false``. This
tool does not verify the 6-bit codec and does not map any text to a FRUA message. It
counts how many DISTINCT on-screen strings of the original are reproduced byte for byte
by candidate decodes of the ECL block that each event cell names, across several cells.
The M3 gate (docs/por-conversion-plan.md) is ``>= 20`` such strings from ``>= 5`` cells.

Inputs (read only, never written)
  * ``--install``: the Pool of Radiance install folder (``ECL<n>.DAX`` here or in POOLRAD).
    Read through ``tools/por_ram_text_diff.py`` (``block_payloads``), which reuses the
    census walk, and through ``tools/por_ecl_text_catalog.py`` for the framing labels.
  * ``--run DIR`` (repeatable): an event-probe run folder (``tools/por_event_probe.py``),
    schema ``openua.por-event-probe``. Its ``events.json`` ``records`` list is read, and
    for every record with a before and an after RAM dump the ``por_ram_text_diff``
    comparison is run against the ECL block of that cell's area/block.

ECL block assumption (explicit, overridable)
  A cell names a GEO block such as ``GEO2.DAX/20``. The working assumption is that the
  text lives in ``ECL<same area>.DAX`` block with the same id, i.e. ``ECL2.DAX/20``.
  ``--ecl-block-map FILE`` (JSON object ``{"GEO2.DAX/20": "ECL2.DAX/20", ...}``) overrides
  that rule for the listed blocks; unlisted blocks keep the default rule. The mapping used
  for every block seen is printed in the report.

Counting rules
  * A distinct string is a distinct DECODED text (case-sensitive) that has at least one
    EXACT match (``kind == exact``) with an overlap of at least ``--min-overlap`` characters
    (default 8) in a gate-eligible cell. A payload whose exact overlap is shorter than
    ``--min-overlap`` never counts.
  * A string that matched in several cells is counted once and listed with all its cells.
  * Case-insensitive-only matches are listed separately and never count toward the gate.
  * A cell is gate-eligible only when its record status is ``ok``. Failed or not-run cells
    are still compared and listed, but their matches are excluded (reason given).
  * Cells are counted as distinct by ``(block, x, y, facing)``, so a repeated position in
    two runs is one cell.
  * Cells lacking a before or after dump, a dump that fails its size or SHA-256 check, a
    cell with no ECL mapping, or an ECL block that cannot be decoded are skipped with a
    reason. Skipped cells are listed.

Verdict (top line)
  ``gate-met`` only if the distinct exact strings are >= 20 AND they come from >= 5
  distinct cells; otherwise ``gate-not-met`` with the counts (``have N of 20``). The
  counts are exact integers, never rounded.

Full vs fragment (per match, per string, per cell)
  An exact match is ``full`` when the WHOLE decoded payload text occurs inside a changed
  RAM run (the decode is the contained side, or the two are equal): overlap == decode
  length. It is a ``fragment`` when only part of the decode occurs in RAM (the RAM run is
  the contained, shorter side): overlap < decode length. A string is ``full`` if any of its
  cells matched it in full. The top verdict counts full and fragment strings alike. A
  second line, ``strict (full strings only)``, applies the same thresholds to full strings
  only, counting a cell for a string only when that cell's match of the string is full.

Outputs (under ``--out``, which must sit under a folder named ``data`` and must not be
inside a run folder or the install)
Cross-cell identity (diagnostic only; never changes a verdict)
  * Per string: ``shared_ram_slot`` is true when the string is found in >= 3 cells and >= 90 %
    of them at one RAM offset. That means one RAM slot was rewritten by many events. It does
    NOT show that one trigger fired. ``likely_area_wide_trigger`` is a DEPRECATED alias with
    the same value, kept for existing readers; use ``shared_ram_slot`` in new code.
  * Per gate: ``cell_string_set_identity`` is the share of contributing cells whose set of
    accepted exact strings equals the most common such set (rounded to 4 places). The gate
    also gives ``distinct_string_sets`` (distinct per-cell sets) and
    ``most_common_string_set_cells`` (cells holding the most common set).
  * ``text-gate.json``: schema ``openua.por-text-gate`` version 1. Deterministic (sorted
    keys, no timestamps, no absolute paths). Holds the full decoded strings, because it
    is the only place they go.
  * ``text-gate.md``: verdict first, then counts, mapping, cells, strings (each cut to 60
    characters), framings of the matched payloads, and caveats.
Both outputs hold copyrighted game text. Keep them under ``data/`` (git-ignored).

Exit codes: 0 outputs written (whatever the verdict); 2 named refusal, nothing written.

Usage
  python3 tools/por_text_gate.py --install "G:/Games/Pool of Radiance" \\
      --run data/work/por-survey/ev-full --out data/work/por-text/gate-evfull
  python3 tools/por_text_gate.py --install "G:/Games/Pool of Radiance" \\
      --run data/work/por-text/run-a --run data/work/por-text/run-b \\
      --ecl-block-map data/work/por-text/ecl-map.json --out data/work/por-text/gate
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as pe  # noqa: E402
import por_ecl_strings as ps  # noqa: E402
import por_ecl_text_catalog as cat  # noqa: E402
import por_ram_text_diff as rtd  # noqa: E402
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
from por_map import PorMapError  # noqa: E402
from por_walls import resolve_archive  # noqa: E402

SCHEMA = "openua.por-text-gate"
SCHEMA_VERSION = 1
STATUS = "observation-only"
TOOL = "tools/por_text_gate.py"
EVENT_SCHEMA = "openua.por-event-probe"
REQUIRED_STRINGS = 20
REQUIRED_CELLS = 5
MD_TEXT_CAP = 60
DEFAULT_MIN_OVERLAP = rtd.DEFAULT_MIN_OVERLAP
# Area-wide trigger flag (cross-cell identity): a string found in at least this many cells,
# and at least this percentage of them at one and the same RAM offset, is flagged.
AREA_WIDE_MIN_CELLS = 3
AREA_WIDE_SHARE_PCT = 90
VERDICT_MET = "gate-met"
VERDICT_NOT_MET = "gate-not-met"
MATCH_FULL = "full"
MATCH_FRAGMENT = "fragment"
UNKNOWN_FRAMING = "unknown"
REF_RE = re.compile(r"^(ECL|GEO)(\d+)\.DAX/(\d+)$", re.IGNORECASE)
BLOCK_ERRORS = (rtd.RamDiffError, PorSourceError, PorMapError, pe.EclError,
                ps.StringCensusError, OSError)

CAVEATS = [
    "The 6-bit codec and the framings are HYPOTHESES. A match shows that the RAM text equals "
    "a candidate decode of a payload, not that the codec is the retail one on all payloads.",
    "1471 of 1656 payloads exist only under the `spec-menus` framing (figure as quoted for "
    "this gate; not recomputed here). A match whose payload is `spec-menus-only` relies on "
    "a framing that is less certain than `conservative`.",
    "The ECL block for each cell is an assumption (GEO<n>.DAX/<id> -> ECL<n>.DAX/<id>) unless "
    "overridden with --ecl-block-map. The mapping is not verified against the game here.",
    "A changed RAM run is not shown to be the text the game displays for that event; the "
    "runtime binding is unshown.",
    "Only gate-eligible cells (record status ok) count. Failed and not-run cells are listed "
    "with their reason and do not contribute.",
    "Strings are counted by decoded text (case-sensitive); cells by (block, x, y, facing).",
    "A FULL match means the whole decoded payload text is in one changed RAM run. A FRAGMENT "
    "match means only part of the decode is in RAM (the RAM run is the shorter, contained "
    "side, e.g. one word-wrapped line of a longer string). A fragment shows that a piece of "
    "the decode is in RAM, not the whole string. The top verdict counts both; the strict "
    "verdict (full strings only) counts only full strings and full cell matches.",
]


class Refusal(Exception):
    """A named refusal: bad input, bad arguments, or unsafe output location."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _md_cell(text: str, cap: int = MD_TEXT_CAP) -> str:
    shown = text[:cap].replace("|", "\\|").replace("`", "'")
    if len(text) > cap:
        shown += " (%d chars; %d shown)" % (len(text), cap)
    return shown if shown else "(empty)"


# --------------------------------------------------------------------------
# Block references and the ECL mapping
# --------------------------------------------------------------------------

def parse_ref(text: str) -> Optional[tuple[str, int, int]]:
    m = REF_RE.match(text.strip()) if isinstance(text, str) else None
    if m is None:
        return None
    return m.group(1).upper(), int(m.group(2)), int(m.group(3))


def canon(prefix: str, area: int, block_id: int) -> str:
    return "%s%d.DAX/%d" % (prefix, area, block_id)


def geo_key(block: str) -> Optional[str]:
    """Canonical GEO<n>.DAX/<id> for a cell block, or None if it is not one."""
    p = parse_ref(block)
    if p is None or p[0] != "GEO":
        return None
    return canon("GEO", p[1], p[2])


def default_ecl(block: str) -> Optional[str]:
    """The working assumption: GEO<n>.DAX/<id> -> ECL<n>.DAX/<id>."""
    key = geo_key(block)
    if key is None:
        return None
    p = parse_ref(key)
    return canon("ECL", p[1], p[2])


def load_ecl_map(path: Optional[Path]) -> tuple[dict[str, str], Optional[str]]:
    """Read the override map. Keys must be GEO refs, values ECL refs."""
    if path is None:
        return {}, None
    if not path.is_file():
        raise Refusal("ECL block map not found: %s" % path.name)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Refusal("ECL block map is not valid JSON: %s" % path.name)
    if not isinstance(raw, dict):
        raise Refusal("ECL block map must be a JSON object of GEO<n>.DAX/<id> -> ECL<n>.DAX/<id>")
    out: dict[str, str] = {}
    for key, value in sorted(raw.items()):
        kp = parse_ref(str(key))
        if kp is None or kp[0] != "GEO":
            raise Refusal("ECL block map key is not GEO<n>.DAX/<id>: %r" % key)
        vp = parse_ref(value) if isinstance(value, str) else None
        if vp is None or vp[0] != "ECL":
            raise Refusal("ECL block map value is not ECL<n>.DAX/<id>: %r" % (value,))
        out[canon("GEO", kp[1], kp[2])] = canon("ECL", vp[1], vp[2])
    return out, path.name


def resolve_ecl(block: str, overrides: dict[str, str]) -> tuple[Optional[str], str]:
    """(ECL ref or None, source) for one cell block. Source is override|default|none."""
    key = geo_key(block)
    if key is None:
        return None, "none"
    if key in overrides:
        return overrides[key], "override"
    ecl = default_ecl(key)
    return ecl, ("default" if ecl else "none")


# --------------------------------------------------------------------------
# Run folders and RAM dumps (read only)
# --------------------------------------------------------------------------

def load_run(run_dir: Path) -> dict:
    if not run_dir.is_dir():
        raise Refusal("run folder not found: %s" % run_dir.name)
    ev = run_dir / "events.json"
    if not ev.is_file():
        raise Refusal("events.json not found in run folder %s" % run_dir.name)
    try:
        doc = json.loads(ev.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        raise Refusal("events.json is not valid JSON in run folder %s" % run_dir.name)
    if not isinstance(doc, dict) or doc.get("schema") != EVENT_SCHEMA:
        raise Refusal("run folder %s is not an event-probe run (schema is not %s)"
                      % (run_dir.name, EVENT_SCHEMA))
    if not isinstance(doc.get("records"), list):
        raise Refusal("events.json in %s has no records list" % run_dir.name)
    return doc


def _ram_of(obj: object) -> Optional[dict]:
    if isinstance(obj, dict) and isinstance(obj.get("ram"), dict):
        return obj["ram"]
    return None


def read_dump(run_dir: Path, ram: dict, label: str) -> tuple[Optional[bytes], Optional[str]]:
    rel = ram.get("file")
    if not isinstance(rel, str) or not rel:
        return None, "dump-%s-not-recorded" % label
    base = run_dir.resolve()
    path = (run_dir / rel).resolve()
    if not path.is_relative_to(base):
        return None, "dump-%s-outside-run-folder" % label
    if not path.is_file():
        return None, "dump-%s-file-missing" % label
    data = path.read_bytes()
    if len(data) != rtd.DUMP_SIZE:
        return None, "dump-%s-size-%d" % (label, len(data))
    want = ram.get("sha256")
    if isinstance(want, str) and want and _sha(data) != want:
        return None, "dump-%s-sha-mismatch" % label
    return data, None


# --------------------------------------------------------------------------
# Per-cell comparison
# --------------------------------------------------------------------------

def _block_for(ctx: dict, install: Path, area: int, block_id: int) -> tuple:
    """Cached (provenance, payloads) of one ECL block, or ('error', message)."""
    key = (area, block_id)
    if key not in ctx["blocks"]:
        try:
            ctx["blocks"][key] = ("ok",) + rtd.block_payloads(install, area, block_id)
        except BLOCK_ERRORS as exc:
            ctx["blocks"][key] = ("error", str(exc))
    return ctx["blocks"][key]


def _framing_of(ctx: dict, install: Path, area: int, block_id: int, offset: int,
                payload_sha: str) -> dict:
    """The catalogue's framing label for one payload (keyed by block id and offset)."""
    if area not in ctx["cat"]:
        index: dict[tuple[int, int], dict] = {}
        path = resolve_archive(install, "ECL", area)
        if path is not None:
            try:
                _arch, blocks, _msgs = cat.catalog_archive(path, path.name, area)
                for b in blocks:
                    for p in b["payloads"]:
                        index[(b["block_id"], p["operand_offset"])] = p
            except BLOCK_ERRORS:
                index = {}
        ctx["cat"][area] = index
    cp = ctx["cat"][area].get((block_id, offset))
    if cp is None:
        return {"framing": UNKNOWN_FRAMING, "framings": [], "note": "payload not in catalogue"}
    if cp["payload_sha256"] != payload_sha:
        return {"framing": UNKNOWN_FRAMING, "framings": [], "note": "sha mismatch with catalogue"}
    return {"framing": cp["framing"], "framings": list(cp["framings"]), "note": None}


def compare_cell(run_name: str, run_dir: Path, rec: dict, install: Path,
                 overrides: dict[str, str], ctx: dict, min_overlap: int) -> tuple[dict, list, list]:
    idx = rec.get("index")
    block = rec.get("block") if isinstance(rec.get("block"), str) else ""
    status = rec.get("status")
    cell = {
        "cell": "%s#%s" % (run_name, idx),
        "run": run_name,
        "index": idx,
        "block": block,
        "x": rec.get("x"),
        "y": rec.get("y"),
        "facing": rec.get("facing"),
        "status": status,
        "reason": rec.get("reason"),
        "ecl_block": None,
        "ecl_mapping": "none",
        "dumps": {"before": False, "after": False},
        "compared": False,
        "skipped": None,
        "gate_eligible": False,
        "gate_excluded": None,
        "changed_runs": 0,
        "exact_hits": 0,
        "ci_hits": 0,
        "exact_strings": [],
        "exact_matches": [],
        "ci_strings": [],
        "new_text_strings": [],
        "present_before_strings": [],
    }
    coord ="%s@%s,%s,f%s" % (block, rec.get("x"), rec.get("y"), rec.get("facing"))
    before_ram = _ram_of(rec.get("baseline"))
    after_ram = _ram_of(rec.get("after"))
    cell["dumps"] = {"before": before_ram is not None, "after": after_ram is not None}
    ecl, source = resolve_ecl(block, overrides)
    cell["ecl_block"], cell["ecl_mapping"] = ecl, source
    if before_ram is None or after_ram is None:
        missing = [n for n, r in (("before", before_ram), ("after", after_ram)) if r is None]
        cell["skipped"] = "missing-dump-%s" % "-and-".join(missing)
        return cell, [], []

    if ecl is None:
        cell["skipped"] = "no-ecl-mapping: block %r" % block
        return cell, [], []
    ep = parse_ref(ecl)
    area, block_id = ep[1], ep[2]
    if area not in rtd.AREAS or not 0 <= block_id <= rtd.BLOCK_ID_MAX:
        cell["skipped"] = "no-ecl-mapping: %s out of range" % ecl
        return cell, [], []

    before, why = read_dump(run_dir, before_ram, "before")
    if why:
        cell["skipped"] = why
        return cell, [], []
    after, why = read_dump(run_dir, after_ram, "after")
    if why:
        cell["skipped"] = why
        return cell, [], []

    entry = _block_for(ctx, install, area, block_id)
    if entry[0] != "ok":
        cell["skipped"] = "ecl-block-unavailable: %s" % entry[1]
        return cell, [], []
    _kind, prov, payloads = entry
    archive = prov["archive"]

    cls = rtd.classify_changes(before, after, rtd.DEFAULT_MIN_LEN, False)
    rtd.match_changes(cls["changed"], payloads, min_overlap)
    exact: list[dict] = []
    ci: list[dict] = []
    for run in cls["changed"]:
        for h in run["matches"]:
            if h["overlap"] < min_overlap:
                continue
            p = payloads[h["payload_index"]]
            info = _framing_of(ctx, install, area, block_id, h["payload_operand_offset"],
                               p["payload_sha256"])
            # The RAM evidence of the match is the shorter side (the overlap). It is already
            # on screen before entry when those bytes occur anywhere in the BEFORE dump.
            piece = h["decoded_text"] if len(h["decoded_text"]) < len(run["text"]) else run["text"]
            hit = {
                "present_before": piece.encode("ascii", "replace") in before,
                "text": h["decoded_text"],
                "archive": archive,
                "block_id": block_id,
                "operand_offset": h["payload_operand_offset"],
                "variant": h["variant"],
                "overlap": h["overlap"],
                "text_length": len(h["decoded_text"]),
                "match": match_kind(h["overlap"], h["decoded_text"]),
                "framing": info["framing"],
                "framings": info["framings"],
                "framing_note": info["note"],
                "cell": cell["cell"],
                "coord": coord,
                # Where the match sits in the AFTER dump: the first byte of the matched text
                # inside its changed run. A changed run can begin with printable bytes that
                # precede the text, so the run start is not the anchor. When the RAM run is the
                # shorter side (no position of the decode inside it), the run start is used.
                "ram_offset": run["offset"] + max(run["text"].casefold().find(
                    h["decoded_text"].casefold()), 0),
            }
            (exact if h["kind"] == rtd.KIND_EXACT else ci).append(hit)

    cell.update({
        "compared": True,
        "changed_runs": len(cls["changed"]),
        "exact_hits": len(exact),
        "ci_hits": len(ci),
        "exact_strings": sorted({h["text"] for h in exact}),
        "exact_matches": match_rows(exact),
        "ci_strings": sorted({h["text"] for h in ci}),
        "new_text_strings": sorted({h["text"] for h in exact if not h["present_before"]}),
        "present_before_strings": sorted({h["text"] for h in exact if h["present_before"]}),
    })
    if status == "ok":
        cell["gate_eligible"] = True
    else:
        cell["gate_excluded"] = "cell status %s" % (status,)
    return cell, exact, ci


# --------------------------------------------------------------------------
# Aggregation and verdict
# --------------------------------------------------------------------------

def gate_reason(n_str: int, n_cells: int) -> str:
    text = "have %d of %d distinct exact strings from %d of %d required distinct cells" % (
        n_str, REQUIRED_STRINGS, n_cells, REQUIRED_CELLS)
    if n_str >= REQUIRED_STRINGS and n_cells < REQUIRED_CELLS:
        text += "; the string count is reached but the cell count is not"
    return text


def strict_reason(n_str: int, n_cells: int) -> str:
    text = ("full strings only: have %d of %d distinct full strings from %d of %d required "
            "distinct cells (full matches)") % (n_str, REQUIRED_STRINGS, n_cells, REQUIRED_CELLS)
    if n_str >= REQUIRED_STRINGS and n_cells < REQUIRED_CELLS:
        text += "; the string count is reached but the cell count is not"
    return text


def match_kind(overlap: int, decoded: str) -> str:
    """``full`` when the whole decoded text is inside the RAM run (overlap == decode length),
    ``fragment`` when only a part of it is (the RAM run is the shorter, contained side)."""
    return MATCH_FULL if overlap >= len(decoded) else MATCH_FRAGMENT


def match_rows(hits: list[dict]) -> list[dict]:
    """One row per distinct text in a cell: best overlap, and full if any hit is full."""
    best: dict[str, dict] = {}
    for h in hits:
        e = best.setdefault(h["text"], {"text": h["text"], "text_length": h["text_length"],
                                        "overlap": 0, "match": MATCH_FRAGMENT})
        e["overlap"] = max(e["overlap"], h["overlap"])
        if h["match"] == MATCH_FULL:
            e["match"] = MATCH_FULL
    return [best[t] for t in sorted(best)]


def area_wide_stats(offsets: dict[int, set]) -> dict:
    """Cross-cell identity of one string. ``offsets`` maps each RAM offset to the cells (coords)
    where the string was found there. The share is the cells at the most common offset over
    all the string's cells. The flag needs >= AREA_WIDE_MIN_CELLS cells and a share of
    >= AREA_WIDE_SHARE_PCT percent (compared in integers, so no rounding decides it).

    ``shared_ram_slot`` is the flag. It means one RAM slot was rewritten by many cells, NOT
    that one trigger fired. ``likely_area_wide_trigger`` is a DEPRECATED alias with the same
    value, kept for existing readers."""
    cells = set().union(*offsets.values())
    n = len(cells)
    ranked = sorted(offsets, key=lambda o: (-len(offsets[o]), o))
    top = ranked[0]
    top_n = len(offsets[top])
    flagged = n >= AREA_WIDE_MIN_CELLS and top_n * 100 >= n * AREA_WIDE_SHARE_PCT
    return {
        "ram_offsets_seen": len(offsets),
        "most_common_offset": top,
        "cell_independent_share": round(top_n / n, 4),
        "shared_ram_slot": flagged,
        "likely_area_wide_trigger": flagged,  # deprecated alias of shared_ram_slot
        "ram_offsets": [{"offset": o, "cells": len(offsets[o])} for o in ranked],
    }


def aggregate(results: list[tuple[dict, list, list]]) -> dict:
    strings: dict[str, dict] = {}
    contributing: set[str] = set()
    coord_texts: dict[str, set[str]] = {}
    strict_coords: set[str] = set()
    ci_only: dict[str, dict] = {}
    exact_texts_all: set[str] = set()
    new_coords_all: set[str] = set()
    for cell, exact, _ci in results:
        if not cell["gate_eligible"]:
            continue
        for h in exact:
            exact_texts_all.add(h["text"])
            e = strings.setdefault(h["text"], {"cells": set(), "coords": set(), "sources": {},
                                               "full_cells": set(), "full_coords": set(),
                                               "overlap": 0, "text_length": h["text_length"],
                                               "new_coords": set(), "new_cells": set(),
                                               "offsets": {}})
            e["cells"].add(h["cell"])
            e["coords"].add(h["coord"])
            e["offsets"].setdefault(h["ram_offset"], set()).add(h["coord"])
            coord_texts.setdefault(h["coord"], set()).add(h["text"])
            if not h["present_before"]:
                e["new_coords"].add(h["coord"])
                e["new_cells"].add(h["cell"])
                new_coords_all.add(h["coord"])
            e["overlap"] = max(e["overlap"], h["overlap"])
            if h["match"] == MATCH_FULL:
                e["full_cells"].add(h["cell"])
                e["full_coords"].add(h["coord"])
                strict_coords.add(h["coord"])
            # One source row per payload; the best (largest overlap) match of that payload wins,
            # so a source's match agrees with the string's best match.
            key = (h["archive"], h["block_id"], h["operand_offset"])
            prev = e["sources"].get(key)
            if prev is None or h["overlap"] > prev["overlap"]:
                e["sources"][key] = {
                    "archive": h["archive"],
                    "block_id": h["block_id"],
                    "operand_offset": h["operand_offset"],
                    "variant": h["variant"],
                    "overlap": h["overlap"],
                    "text_length": h["text_length"],
                    "match": h["match"],
                    "framing": h["framing"],
                    "framings": h["framings"],
                    "framing_note": h["framing_note"],
                }
            contributing.add(h["coord"])
    for cell, _exact, ci in results:
        if not cell["gate_eligible"]:
            continue
        for h in ci:
            if h["text"] in exact_texts_all:
                continue
            e = ci_only.setdefault(h["text"], {"cells": set()})
            e["cells"].add(h["cell"])

    str_rows = []
    for text in sorted(strings):
        e = strings[text]
        framing = sorted({s["framing"] for s in e["sources"].values()})
        str_rows.append({
            "text": text,
            "text_length": len(text),
            "match": MATCH_FULL if e["full_coords"] else MATCH_FRAGMENT,
            "overlap": e["overlap"],
            "cells": sorted(e["cells"]),
            "cell_count": len(e["coords"]),
            "full_cells": sorted(e["full_cells"]),
            "full_cell_count": len(e["full_coords"]),
            "framing": "+".join(framing),
            "sources": [e["sources"][k] for k in sorted(e["sources"])],
            # Cell independence (added): a cell where this string's RAM evidence is absent from
            # that cell's BEFORE dump is a NEW-text cell for it. Present before entry means
            # every cell that matched it already had that evidence on screen.
            "present_before_entry": not e["new_coords"],
            "cells_where_new": len(e["new_coords"]),
            "new_cells": sorted(e["new_cells"]),
            **area_wide_stats(e["offsets"]),
        })
    # Cells that contribute at least one accepted string NOT flagged area-wide.
    area_wide = {r["text"] for r in str_rows if r["shared_ram_slot"]}
    excluding = {c for c, texts in coord_texts.items() if texts - area_wide}
    n_str = len(str_rows)
    n_cells = len(contributing)
    met = n_str >= REQUIRED_STRINGS and n_cells >= REQUIRED_CELLS
    n_full = sum(1 for r in str_rows if r["match"] == MATCH_FULL)
    n_strict_cells = len(strict_coords)
    strict_met = n_full >= REQUIRED_STRINGS and n_strict_cells >= REQUIRED_CELLS
    framing_counts = Counter(r["framing"] for r in str_rows)
    # Cell string-set identity: each contributing cell's set of accepted exact strings
    # (coord_texts holds exact hits of gate-eligible cells only).
    set_counts = Counter(frozenset(t) for t in coord_texts.values())
    n_set_cells = len(coord_texts)
    most_common_set_cells = set_counts.most_common(1)[0][1] if set_counts else 0
    return {
        "result": VERDICT_MET if met else VERDICT_NOT_MET,
        "required_strings": REQUIRED_STRINGS,
        "required_cells": REQUIRED_CELLS,
        "distinct_exact_strings": n_str,
        "distinct_cells": n_cells,
        "reason": gate_reason(n_str, n_cells),
        "distinct_exact_strings_full": n_full,
        "distinct_exact_strings_fragment_only": n_str - n_full,
        "distinct_cells_with_new_text": len(new_coords_all),
        "distinct_cells_excluding_area_wide": len(excluding),
        "strings_likely_area_wide": len(area_wide),
        "cell_string_set_identity": (round(most_common_set_cells / n_set_cells, 4)
                                     if n_set_cells else None),
        "distinct_string_sets": len(set_counts),
        "most_common_string_set_cells": most_common_set_cells,
        "strict": {
            "label": "strict (full strings only)",
            "result": VERDICT_MET if strict_met else VERDICT_NOT_MET,
            "required_strings": REQUIRED_STRINGS,
            "required_cells": REQUIRED_CELLS,
            "distinct_exact_strings": n_full,
            "distinct_cells": n_strict_cells,
            "reason": strict_reason(n_full, n_strict_cells),
        },
        "strings": str_rows,
        "case_insensitive_only": [
            {"text": t, "text_length": len(t), "cells": sorted(v["cells"])}
            for t, v in sorted(ci_only.items())],
        "framing_summary": {k: framing_counts[k] for k in sorted(framing_counts)},
    }


def block_label(cell: dict) -> str:
    return cell["ecl_block"] or "none"


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def check_out(out: Path, install: Path, runs: list[Path]) -> Path:
    dst = out.resolve()
    if not any(p.name.lower() == "data" for p in dst.parents):
        raise Refusal("output folder must have an ancestor folder named data: %s" % out.name)
    if dst.exists() and not dst.is_dir():
        raise Refusal("output path is a file, not a folder: %s" % out.name)
    for r in runs:
        rr = r.resolve()
        if dst == rr or dst.is_relative_to(rr):
            raise Refusal("output folder must not be inside a run folder (%s)" % r.name)
    try:
        validate_output_dir(install, dst)
    except PorSourceError as exc:
        raise Refusal(str(exc))
    return dst


def build_doc(install: Path, map_name: Optional[str], overrides: dict[str, str],
              runs: list[dict], cells: list[dict], gate: dict, min_overlap: int) -> dict:
    mapping = {}
    for c in cells:
        if c["block"] and c["block"] not in mapping:
            mapping[c["block"]] = {"geo_block": c["block"], "ecl_block": c["ecl_block"],
                                   "source": c["ecl_mapping"]}
    return {
        "schema": SCHEMA,
        "version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "accepted": False,
        "tool": TOOL,
        "copyright_note": "outputs hold copyrighted game text; keep them under data/",
        "gate": {
            "result": gate["result"],
            "required_strings": REQUIRED_STRINGS,
            "required_cells": REQUIRED_CELLS,
            "distinct_exact_strings": gate["distinct_exact_strings"],
            "distinct_cells": gate["distinct_cells"],
            "min_overlap": min_overlap,
            "reason": gate["reason"],
            "distinct_exact_strings_full": gate["distinct_exact_strings_full"],
            "distinct_exact_strings_fragment_only": gate["distinct_exact_strings_fragment_only"],
            "distinct_cells_with_new_text": gate["distinct_cells_with_new_text"],
            "distinct_cells_excluding_area_wide": gate["distinct_cells_excluding_area_wide"],
            "strings_likely_area_wide": gate["strings_likely_area_wide"],
            "cell_string_set_identity": gate["cell_string_set_identity"],
            "distinct_string_sets": gate["distinct_string_sets"],
            "most_common_string_set_cells": gate["most_common_string_set_cells"],
            "strict": gate["strict"],
        },
        "inputs": {
            "install": install.name,
            "min_overlap": min_overlap,
            "ecl_block_rule": "GEO<n>.DAX/<id> -> ECL<n>.DAX/<id> (default)",
            "ecl_block_map": {"file": map_name, "overrides": dict(sorted(overrides.items()))},
            "runs": runs,
        },
        "ecl_block_mapping": [mapping[k] for k in sorted(mapping)],
        "counts": {
            "cells": len(cells),
            "cells_with_both_dumps": sum(1 for c in cells if c["dumps"]["before"]
                                         and c["dumps"]["after"]),
            "cells_compared": sum(1 for c in cells if c["compared"]),
            "cells_gate_eligible": sum(1 for c in cells if c["gate_eligible"]),
            "cells_skipped": sum(1 for c in cells if c["skipped"]),
            "case_insensitive_only_strings": len(gate["case_insensitive_only"]),
        },
        "gate_verdict_detail": {
            "strings_by_framing": gate["framing_summary"],
        },
        "cells": cells,
        "skipped": [{"cell": c["cell"], "reason": c["skipped"]} for c in cells if c["skipped"]],
        "excluded": [{"cell": c["cell"], "reason": c["gate_excluded"]}
                     for c in cells if c["gate_excluded"]],
        "strings": gate["strings"],
        "case_insensitive_only": gate["case_insensitive_only"],
        "caveats": list(CAVEATS),
    }


def render_md(doc: dict) -> str:
    g = doc["gate"]
    c = doc["counts"]
    st = g["strict"]
    lines = [
        "# Pool of Radiance on-screen text gate (M3, observation only)",
        "",
        "**Verdict: `%s`** - %s." % (g["result"], g["reason"]),
        "",
        "**Verdict, %s: `%s`** - %s." % (st["label"], st["result"], st["reason"]),
        "",
        "**Status: observation-only. `playable: false`, `accepted: false`.** Counts the distinct "
        "exact strings (decoded text, byte for byte) reproduced from DAX data across cells. "
        "The codec is a hypothesis. Each string is cut to %d characters below." % MD_TEXT_CAP,
        "",
        "## Gate",
        "",
        "| Quantity | Value |",
        "|---|---:|",
        "| distinct exact strings | %d (required %d) |" % (g["distinct_exact_strings"],
                                                         g["required_strings"]),
        "| distinct cells contributing | %d (required %d) |" % (g["distinct_cells"],
                                                             g["required_cells"]),
        "| distinct cells with new text (an accepted string absent from the before dump) | %d |"
        % g["distinct_cells_with_new_text"],
        "| distinct cells excluding area-wide strings (see Cross-cell identity) | %d |"
        % g["distinct_cells_excluding_area_wide"],
        "| distinct exact strings, full / fragment-only | %d / %d |" % (
            g["distinct_exact_strings_full"], g["distinct_exact_strings_fragment_only"]),
        "| strict (full strings only): strings / cells | %d / %d |" % (
            st["distinct_exact_strings"], st["distinct_cells"]),
        "| case-insensitive-only strings (never counted) | %d |" % c["case_insensitive_only_strings"],
        "| minimum exact overlap (characters) | %d |" % g["min_overlap"],
        "| cells in the runs | %d |" % c["cells"],
        "| cells with both dumps | %d |" % c["cells_with_both_dumps"],
        "| cells compared | %d |" % c["cells_compared"],
        "| cells gate-eligible (status ok) | %d |" % c["cells_gate_eligible"],
        "| cells skipped | %d |" % c["cells_skipped"],
        "",
        "## ECL block mapping (assumption; override with --ecl-block-map)",
        "",
        "Rule: `GEO<n>.DAX/<id>` -> `ECL<n>.DAX/<id>`. Override file: %s (%d entries)."
        % (doc["inputs"]["ecl_block_map"]["file"] or "none",
           len(doc["inputs"]["ecl_block_map"]["overrides"])),
        "",
        "| Cell block | ECL block used | Source |",
        "|---|---|---|",
    ]
    for m in doc["ecl_block_mapping"]:
        lines.append("| %s | %s | %s |" % (m["geo_block"], m["ecl_block"] or "none", m["source"]))
    lines += ["", "## Runs", "", "| Run | Events status | Records | Compared | Skipped |",
              "|---|---|---:|---:|---:|"]
    for r in doc["inputs"]["runs"]:
        lines.append("| %s | %s | %d | %d | %d |" % (r["name"], r["events_status"], r["records"],
                                                    r["compared"], r["skipped"]))
    lines += ["", "## Cells", "",
              "| Cell | Block | x,y,facing | Record status (reason) | Dumps (before/after) | "
              "ECL block | Exact strings | Matches exact / CI | Skipped or excluded |",
              "|---|---|---|---|---|---|---:|---:|---|"]
    for cell in doc["cells"]:
        rs = cell["status"] or "-"
        if cell["reason"]:
            rs += " (%s)" % cell["reason"]
        note = cell["skipped"] or cell["gate_excluded"] or "-"
        lines.append("| %s | %s | %s,%s,%s | %s | %s/%s | %s (%s) | %d | %d / %d | %s |" % (
            cell["cell"], cell["block"] or "-", cell["x"], cell["y"], cell["facing"], rs,
            "yes" if cell["dumps"]["before"] else "no", "yes" if cell["dumps"]["after"] else "no",
            block_label(cell), cell["ecl_mapping"], len(cell["exact_strings"]),
            cell["exact_hits"], cell["ci_hits"], _md_cell(note, 200)))
    lines += ["", "## Matched strings (exact, byte for byte; counted)", "",
              "| # | Text (capped) | Chars | Match (overlap / length) | Cells | Full cells | "
              "Payload sources (archive, block, offset, framing) |",
              "|---:|---|---:|---|---|---:|---|"]
    if not doc["strings"]:
        lines.append("| - | None. | - | - | - | - | - |")
    for i, s in enumerate(doc["strings"], 1):
        srcs = "; ".join("%s block %d 0x%04X %s" % (x["archive"], x["block_id"],
                                                  x["operand_offset"], x["framing"])
                         for x in s["sources"])
        lines.append("| %d | %s | %d | %s (%d / %d) | %s | %d | %s |" % (
            i, _md_cell(s["text"]), s["text_length"], s["match"], s["overlap"],
            s["text_length"], ", ".join(s["cells"]), s["full_cell_count"], srcs))
    lines += ["", "## Cell independence", "",
              "A string is `present before entry` when its RAM evidence (the overlap with the "
              "decode) already occurs in the cell's BEFORE dump. A cell has `new text` when at "
              "least one accepted string is absent from that cell's before dump. Cells are "
              "counted by (block, x, y, facing), as in the gate.", "",
              "- Distinct cells with new text: %d of %d contributing cells."
              % (g["distinct_cells_with_new_text"], g["distinct_cells"]),
              "- Strings present before entry in every cell that matched them: %d of %d."
              % (sum(1 for s in doc["strings"] if s["present_before_entry"]),
                 len(doc["strings"])), ""]
    if doc["strings"]:
        lines += ["| # | Text (capped) | Cells where new | Present before entry | New in cells |",
                  "|---:|---|---:|---|---|"]
        for i, s in enumerate(doc["strings"], 1):
            lines.append("| %d | %s | %d | %s | %s |" % (
                i, _md_cell(s["text"]), s["cells_where_new"],
                "yes" if s["present_before_entry"] else "no", ", ".join(s["new_cells"]) or "-"))
    else:
        lines.append("None.")
    lines += ["", "## Cross-cell identity", "",
              "A string is a `shared RAM slot (not proof of one trigger)` when it is found in at "
              "least %d cells and at least %d%% of them at one and the same RAM offset (the first "
              "byte of the matched text in the AFTER dump). The same slot rewritten by many events "
              "does not show that one trigger fired. Its cells are NOT counted toward the distinct "
              "cells excluding area-wide strings. The cell-independent share is the cells at the "
              "most common offset over all the string's cells. The JSON key `likely_area_wide_trigger` "
              "is a DEPRECATED alias of `shared_ram_slot` (same value)."
              % (AREA_WIDE_MIN_CELLS, AREA_WIDE_SHARE_PCT), "",
              "- Strings flagged as a shared RAM slot (not proof of one trigger): %d of %d."
              % (g["strings_likely_area_wide"], len(doc["strings"])),
              "- Distinct cells excluding area-wide strings: %d of %d contributing cells."
              % (g["distinct_cells_excluding_area_wide"], g["distinct_cells"]), ""]
    if doc["strings"]:
        lines += ["| # | Text (capped) | Cells | RAM offsets seen | Most common offset (cells) | "
                  "Cell-independent share | Shared RAM slot (not proof of one trigger) |",
                  "|---:|---|---:|---:|---|---:|---|"]
        for i, s in enumerate(doc["strings"], 1):
            top_cells = next(x["cells"] for x in s["ram_offsets"]
                             if x["offset"] == s["most_common_offset"])
            lines.append("| %d | %s | %d | %d | %d (0x%X), %d cells | %.4f | %s |" % (
                i, _md_cell(s["text"]), s["cell_count"], s["ram_offsets_seen"],
                s["most_common_offset"], s["most_common_offset"], top_cells,
                s["cell_independent_share"], "yes" if s["shared_ram_slot"] else "no"))
    else:
        lines.append("None.")
    ident = g["cell_string_set_identity"]
    lines += ["", "## Cell string-set identity", "",
              "Each contributing cell has a set of accepted exact strings. Identity is the share "
              "of contributing cells whose set equals the most common set. Diagnostic only; the "
              "verdict does not use it.", "",
              "- Cell string-set identity: %s (%d of %d contributing cells hold the most common "
              "set); distinct string sets: %d."
              % ("n/a" if ident is None else "%.4f" % ident, g["most_common_string_set_cells"],
                 g["distinct_cells"], g["distinct_string_sets"]), ""]
    lines += ["## Full vs fragment", "",
              "A `full` match: the whole decoded text is inside one changed RAM run. A `fragment` "
              "match: only part of the decode is in RAM (overlap shorter than the decode). Strings "
              "are `full` when any cell matched them in full. The strict verdict counts full strings "
              "and full cell matches only.", ""]
    lines += ["## Framings of the matched payloads", ""]
    if doc["gate_verdict_detail"]["strings_by_framing"]:
        for k, v in doc["gate_verdict_detail"]["strings_by_framing"].items():
            lines.append("- `%s`: %d distinct strings" % (k, v))
    else:
        lines.append("- None.")
    lines += ["", "Framing labels come from `tools/por_ecl_text_catalog.py` (`conservative`, "
              "or `spec-menus-only` when the payload appears only under the spec-menus walk). "
              "A string whose label is `spec-menus-only` rests on that framing alone.", "",
              "## Case-insensitive only (listed, never counted)", ""]
    if doc["case_insensitive_only"]:
        lines += ["| Text (capped) | Chars | Cells |", "|---|---:|---|"]
        for s in doc["case_insensitive_only"]:
            lines.append("| %s | %d | %s |" % (_md_cell(s["text"]), s["text_length"],
                                              ", ".join(s["cells"])))
    else:
        lines.append("None.")
    lines += ["", "## Skipped cells", ""]
    if doc["skipped"]:
        lines += ["| Cell | Reason |", "|---|---|"]
        lines += ["| %s | %s |" % (s["cell"], s["reason"]) for s in doc["skipped"]]
    else:
        lines.append("None.")
    lines += ["", "## Caveats", ""]
    lines += ["- " + t for t in doc["caveats"]]
    lines.append("")
    return "\n".join(lines)


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "text-gate.json").write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                        encoding="utf-8", newline="\n")
    (out / "text-gate.md").write_text(render_md(doc), encoding="utf-8", newline="\n")


def run(install_arg: str, run_args: list[str], out_arg: str, min_overlap: int,
        map_arg: Optional[str]) -> dict:
    if min_overlap < 1:
        raise Refusal("--min-overlap must be at least 1")
    if not run_args:
        raise Refusal("at least one --run folder is required")
    install = Path(install_arg)
    if not install.is_dir():
        raise Refusal("install folder not found")
    runs = [Path(r) for r in run_args]
    names = [r.name.lower() for r in runs]
    if len(set(names)) != len(names):
        raise Refusal("run folders must have distinct names")
    loaded = sorted(((r, load_run(r)) for r in runs), key=lambda t: t[0].name.lower())
    out = check_out(Path(out_arg), install, runs)
    overrides, map_name = load_ecl_map(Path(map_arg) if map_arg else None)

    ctx: dict = {"blocks": {}, "cat": {}}
    results: list[tuple[dict, list, list]] = []
    run_rows = []
    for r, doc in loaded:
        before_n = len(results)
        for rec in doc["records"]:
            if not isinstance(rec, dict):
                continue
            results.append(compare_cell(r.name, r, rec, install, overrides, ctx, min_overlap))
        cells_here = [c for c, _e, _i in results[before_n:]]
        run_rows.append({
            "name": r.name,
            "events_status": doc.get("status"),
            "records": len(cells_here),
            "with_dumps": sum(1 for c in cells_here if c["dumps"]["before"] and c["dumps"]["after"]),
            "compared": sum(1 for c in cells_here if c["compared"]),
            "skipped": sum(1 for c in cells_here if c["skipped"]),
        })
    cells = sorted((c for c, _e, _i in results),
                   key=lambda c: (c["run"].lower(), c["index"] if isinstance(c["index"], int) else 0))
    gate = aggregate(results)
    doc = build_doc(install, map_name, overrides, run_rows, cells, gate, min_overlap)
    write_outputs(doc, out)
    return doc


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance on-screen text gate (M3): count the distinct exact strings "
                    "reproduced byte for byte from ECL data across event-probe cells "
                    "(observation only; needs >= 20 strings from >= 5 cells).")
    ap.add_argument("--install", required=True,
                    help="PoR install folder (ECL<n>.DAX here or in POOLRAD); read only")
    ap.add_argument("--run", action="append", required=True, default=[],
                    help="event-probe run folder (repeatable); read only")
    ap.add_argument("--out", required=True,
                    help="output folder (must be under a folder named data; not in a run or the install)")
    ap.add_argument("--min-overlap", type=int, default=DEFAULT_MIN_OVERLAP,
                    help="minimum exact overlap in characters (default %d)" % DEFAULT_MIN_OVERLAP)
    ap.add_argument("--ecl-block-map",
                    help='JSON object overriding the GEO->ECL block rule, e.g. {"GEO2.DAX/20": "ECL2.DAX/20"}')
    args = ap.parse_args(argv)
    try:
        doc = run(args.install, args.run, args.out, args.min_overlap, args.ecl_block_map)
    except (Refusal, OSError) as exc:
        print("por_text_gate: refused: %s" % exc, file=sys.stderr)
        return 2
    g = doc["gate"]
    print("verdict %s: %d distinct exact strings from %d distinct cells (required %d and %d); %s"
          % (g["result"], g["distinct_exact_strings"], g["distinct_cells"],
             g["required_strings"], g["required_cells"], g["reason"]))
    print("wrote %s and %s" % ("text-gate.json", "text-gate.md"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
