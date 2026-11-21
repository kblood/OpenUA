#!/usr/bin/env python3
"""Status: OBSERVATION-ONLY. Labels screenshots; binds nothing; playable: false.

Classifies every window screenshot of the observed-text event-probe runs (data/work/por-text)
into a screen class, then aggregates the classes per plane-2 value. Question: which of the 19
observed plane-2 values lead into a COMBAT screen or a MENU, and not only a message?

What it does
  * Reads each run's events.json (schema openua.por-event-probe). Each record's BEFORE, AFTER and
    AFTER-KEYS PNGs are read through tools/por_ceiling_walked.py (load_run, read_shot), which
    checks the SHA-256 in events.json. The abnormal-NN.png and abnormal-NN-after-LABEL.png files
    are not named in events.json. They are attributed to the OWNER record decided by
    tools/por_abnormal_shot_owner.py (imported, not copied): a failed recovery chain overwrites the
    names of earlier chains, so the owner is not always the first abnormal record (T9.10). A file
    whose owner is undecidable is kept with attributed false, is listed separately, and is left out
    of the per-value counts.
  * Plane-2 of a cell comes from the GEO block in the install (tools/por_ceiling_walked.geo_body and
    plane2_of, read only). The note's "plane2=N" text is compared and disagreements are counted.
  * Decodes each PNG to the 320x200 EGA frame with tools/por_view_tiles (read_png, to_ega_frame at
    the client origin (8, 51)). Then it classifies the frame by three cues:
      bottom bar    frame rows 192..199. The bar's ink mask (pixels not equal to the bar's most
                    common colour) is compared with four reference masks cut from known shots:
                    AREA (normal command bar), MOVE (combat bar), CMD (encounter command bar),
                    PRESS (continue prompt). The nearest reference within BAR_TOLERANCE names the
                    bar; otherwise the bar is unknown.
      grey share    share of EGA 8 (dark grey) in the combat panes (the right-hand character panel
                    and the message pane). A combat screen has a dark-grey ground there; a normal
                    screen has black.
      message ink   share of text ink in the message pane interior (pixels that are neither black
                    nor the red border colours 4 and 12).
    Classes, in order:
      combat    grey share >= GREY_CUT, or the MOVE bar (grey battlefield, MOVE VIEW AIM ... DONE)
      menu      the CMD bar (encounter command menu: COMBAT WAIT FLEE ADVANCE)
      message   the AREA bar with text ink in the pane, or the PRESS bar (continue prompt)
      map-view  the AREA bar with an empty message pane (3D view only)
      other     anything else, including an undecodable PNG or an unknown bar
  * Aggregates by plane-2 value over all runs: class counts over all shots, the count of after
    screens (after, after-keys, abnormal-after) that are combat or menu, and a FLAG for each value
    with any such screen. Writes JSON and Markdown under --out.

What it does NOT claim
  * A class is what the screenshot shows at the moment of capture (2 s after the key, when text may
    still be printing). It asserts no cause and no game rule.
  * The "(WHAT DO YOU DO?)" prompt is NOT separated from a message: no pixel test here reads the
    message text, and no run shows that prompt printed in full. A value shown as "message" may still
    end at that prompt.
  * The four bar references and the thresholds are fitted to a few known shots (see KNOWN_SHOTS and
    the validation numbers in the Markdown). They are not constants of the game.
  * Playable: false. Labels are hypotheses.

Usage
  python tools/por_observed_screen_class.py --install "<install folder>" \\
      [--data data/work/por-text] [--out data/work/por-observed-screen-class] \\
      [--text-table data/work/por-observed-text-table/observed-text-table.json]

Output: OUT/observed-screen-class.json (schema openua.por-observed-screen-class v1) and
OUT/observed-screen-class.md. OUT must have an ancestor folder named data and must not be inside a
run folder or the install. Deterministic: sorted keys, no timestamps, no absolute paths. Exit codes:
0 ok; 2 refused. Stdlib only, plus the repo's own tools/ modules.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import por_ceiling_walked as pcw  # noqa: E402
import por_view_geo_correlate as pvg  # noqa: E402
import por_view_tiles as vt  # noqa: E402

SCHEMA = "openua.por-observed-screen-class"
SCHEMA_VERSION = 1
TOOL = "tools/por_observed_screen_class.py"
PLAYABLE = False
LABEL = "hypothesis"
INSTALL_LABEL = "Pool of Radiance (POOLRAD)"
JSON_NAME = "observed-screen-class.json"
MD_NAME = "observed-screen-class.md"

# The runs read by default, in order. Each folder must hold events.json and a shots/ folder.
DEFAULT_RUNS = ["ev-reload1", "ev-reload2", "ev-geo2-9", "ev-oos-ceiling", "ev-t227", "ev-t227b",
                "ev-t228p", "ev-t228q"]
GEO_BLOCK = "GEO2.DAX/20"

FRAME_W = 320
FRAME_H = 200
BAR_ROWS = range(192, 200)              # bottom command bar
MSG_ROWS = range(136, 180)              # message pane interior
MSG_COLS = range(8, 312)
RIGHT_ROWS = range(4, 120)              # character panel, right-hand side
RIGHT_COLS = range(160, 316)
BORDER_COLOURS = (0, 4, 12)             # black ground and the red border ropes
GREY = 8                                # EGA dark grey: the combat ground
GREY_CUT = 0.5                          # combat when the panes are at least this share dark grey
BAR_TOLERANCE = 0                       # ink-mask differences still "the same bar"
MESSAGE_INK_CUT = 0.015                 # text ink share of the message pane at or above this (gap 0.004..0.026)

CLASSES = ("message", "menu", "combat", "map-view", "other")
AFTER_KINDS = ("after", "after-keys", "abnormal-after")
# (reference name, run, shot, expected reading). Cut from shots the operator read by eye.
REFERENCE_SHOTS = [
    ("AREA", "ev-reload2", "shots/cell001-after.png", "normal command bar, empty message pane"),
    ("MOVE", "ev-t228p", "shots/abnormal-01-after-e3.png", "combat: grey battlefield, MOVE bar"),
    ("CMD", "ev-t227b", "shots/cell004-after.png", "encounter command bar COMBAT WAIT FLEE ADVANCE"),
    ("PRESS", "ev-reload1", "shots/abnormal-01.png", "PRESS <ENTER>/<RETURN> TO CONTINUE"),
]
# Hand-read labels used for validation. Each is a shot the operator looked at as an image.
KNOWN_SHOTS = [
    ("ev-t228p", "shots/abnormal-01-after-e3.png", "combat"),
    ("ev-t228q", "shots/abnormal-01-after-e1.png", "combat"),
    ("ev-t228q", "shots/abnormal-01.png", "combat"),
    ("ev-reload1", "shots/abnormal-01.png", "message"),
    ("ev-t227b", "shots/cell004-after.png", "menu"),
    ("ev-t227b", "shots/abnormal-01-after-f1.png", "message"),
    ("ev-reload1", "shots/cell030-after.png", "message"),
    ("ev-reload2", "shots/cell001-after.png", "map-view"),
]


class Refusal(Exception):
    """A named refusal: an argument, an output folder, a reference shot or a missing input."""


# ---------------------------------------------------------------------------
# Frame features (pure functions over the 200 x 320 EGA frame)
# ---------------------------------------------------------------------------

def bar_bytes(frame: Sequence[Sequence[int]]) -> Tuple[bytes, int]:
    """Ink mask of the bottom bar (1 where the pixel differs from the bar's most common colour)
    and that colour."""
    cells = [frame[y][x] for y in BAR_ROWS for x in range(FRAME_W)]
    bg = min(Counter(cells).items(), key=lambda kv: (-kv[1], kv[0]))[0]
    return bytes(1 if c != bg else 0 for c in cells), bg


def mask_distance(a: bytes, b: bytes) -> int:
    """Number of differing mask pixels (both masks cover the same bar rows)."""
    return sum(1 for p, q in zip(a, b) if p != q)


def name_bar(mask: bytes, refs: Dict[str, bytes]) -> Tuple[Optional[str], int]:
    """The nearest reference bar (ties to the name that sorts first) and its distance."""
    best = min(((mask_distance(mask, ref), name) for name, ref in sorted(refs.items())))
    dist, name = best
    return (name if dist <= BAR_TOLERANCE else None), dist


def grey_share(frame: Sequence[Sequence[int]]) -> float:
    """Share of EGA dark grey over the combat panes: the right-hand panel and the message pane."""
    cells = [frame[y][x] for y in RIGHT_ROWS for x in RIGHT_COLS]
    cells += [frame[y][x] for y in MSG_ROWS for x in MSG_COLS]
    return sum(1 for c in cells if c == GREY) / float(len(cells))


def message_ink(frame: Sequence[Sequence[int]]) -> float:
    """Share of the message pane interior that is text ink (neither black nor a border red)."""
    cells = [frame[y][x] for y in MSG_ROWS for x in MSG_COLS]
    return sum(1 for c in cells if c not in BORDER_COLOURS) / float(len(cells))


def classify_frame(frame: Sequence[Sequence[int]], refs: Dict[str, bytes]) -> Dict[str, Any]:
    """Class of one decoded frame, with the three cues it was decided from."""
    mask, bg = bar_bytes(frame)
    bar, dist = name_bar(mask, refs)
    grey = round(grey_share(frame), 4)
    ink = round(message_ink(frame), 4)
    if grey >= GREY_CUT and bar == "MOVE":
        cls, why = "combat", "grey-battlefield-move-bar"
    elif grey >= GREY_CUT:
        cls, why = "combat", "grey-no-known-bar"
    elif bar == "MOVE":
        cls, why = "combat", "move-bar"
    elif bar == "CMD":
        cls, why = "menu", "encounter-command-bar"
    elif bar == "PRESS":
        cls, why = "message", "press-prompt"
    elif bar == "AREA" and ink >= MESSAGE_INK_CUT:
        cls, why = "message", "text-in-pane"
    elif bar == "AREA":
        cls, why = "map-view", "empty-pane"
    else:
        cls, why = "other", "unknown-bar"
    return {"class": cls, "reason": why, "bar": bar or "unknown", "bar_distance": dist,
            "bar_bg": bg, "grey_share": grey, "message_ink": ink}


def decode_frame(path: Path) -> Optional[List[List[int]]]:
    """The EGA frame of one window PNG, or None when it does not decode (named in the caller)."""
    try:
        _, _, px = vt.read_png(path)
        return vt.to_ega_frame(px, vt.DEFAULT_ORIGIN)
    except (vt.PorViewError, ValueError, IndexError, OSError):
        return None


def build_refs(data: Path) -> Tuple[Dict[str, bytes], List[Dict[str, Any]]]:
    """Bar reference masks cut from the REFERENCE_SHOTS in the data folder. Refuses when one is missing."""
    refs: Dict[str, bytes] = {}
    meta: List[Dict[str, Any]] = []
    for name, run, rel, expect in REFERENCE_SHOTS:
        path = data / run / rel
        if not path.is_file():
            raise Refusal("reference shot %s/%s is missing" % (run, rel))
        frame = decode_frame(path)
        if frame is None:
            raise Refusal("reference shot %s/%s does not decode" % (run, rel))
        mask, bg = bar_bytes(frame)
        refs[name] = mask
        meta.append({"name": name, "run": run, "file": rel, "expect": expect,
                     "sha256": _sha_file(path), "bar_bg": bg, "ink_pixels": sum(mask)})
    return refs, meta


def _sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# ---------------------------------------------------------------------------
# Shots of the runs
# ---------------------------------------------------------------------------

def abnormal_first_record(records: List[Dict[str, Any]]) -> Optional[int]:
    """Index of the first record of a run that went abnormal, or None."""
    for rec in sorted(records, key=lambda r: r["index"]):
        status = str(rec.get("status") or "")
        if status.startswith("failed") and str(rec.get("reason") or "").startswith("abnormal"):
            return rec["index"]
        if status == "abnormal-recovered":
            return rec["index"]
        for key in ("after", "after_keys"):
            shot = rec.get(key)
            if isinstance(shot, dict) and shot.get("abnormal"):
                return rec["index"]
    return None


def run_shots(run: Path) -> List[Dict[str, Any]]:
    """Every window PNG of one run that the tool classifies, with its kind, plane-2 source and
    whether events.json names it. Shots named by events.json are SHA-checked (pcw.read_shot).

    Unnamed abnormal-*.png files take their owner from tools/por_abnormal_shot_owner.py (build_chains,
    list_abnormal, assign_files; read only). Each such dict also carries attribution_method, the
    first-abnormal record (the T9.8 rule, kept for comparison) and that record's cell. An undecidable
    owner gives index None and attributed False."""
    import por_abnormal_shot_owner as pogo  # lazy: that tool imports this module at load time
    data = pcw.load_run(run)
    records = data["records"]
    out: List[Dict[str, Any]] = []
    named = set()
    by_index = {rec["index"]: rec for rec in records}
    for rec in records:
        approach = pcw._approach_of(rec)
        for kind, key in (("before", "baseline"), ("after", "after"), ("after-keys", "after_keys")):
            png = pcw._png_of(rec, key)
            if png is None:
                continue
            shot = pcw.read_shot(run, png)
            named.add(shot["file"])
            # BEFORE is taken with the party at the approach cell, not the target cell.
            cell = approach if kind == "before" else {"x": rec["x"], "y": rec["y"]}
            out.append({"kind": kind, "index": rec["index"], "block": rec["block"],
                        "x": cell["x"] if cell else None, "y": cell["y"] if cell else None,
                        "note": rec.get("note") or "" if kind != "before" else "",
                        "file": shot["file"], "path": shot["path"], "attributed": False})
    first = abnormal_first_record(records)
    first_rec = by_index.get(first) if first is not None else None
    files = pogo.list_abnormal(run)
    chains = pogo.build_chains(run, records)
    pogo.assign_files(files, chains)
    from_baseline = {c["record"] for c in chains if c["start"] and c["start"]["source"] == "baseline"}
    for f in files:
        if f["file"] in named:
            continue
        kind = "abnormal-after" if "-after-" in f["file"] else "abnormal-before"
        common = {"kind": kind, "file": f["file"], "path": run / f["file"], "note": "",
                  "attribution_method": f["method"], "first_abnormal_record": first,
                  "first_block": first_rec["block"] if first_rec else None,
                  "first_x": first_rec["x"] if first_rec else None,
                  "first_y": first_rec["y"] if first_rec else None}
        owner = f["owner_record"]
        rec = by_index.get(owner) if owner is not None else None
        if rec is None:
            out.append(dict(common, index=None, block=None, x=None, y=None, attributed=False))
            continue
        # A head file of a chain that started on the BEFORE shot shows the approach cell, as the
        # named BEFORE shot does. Label files are taken after the keys, at the target cell.
        if f["label"] is None and owner in from_baseline:
            cell = pcw._approach_of(rec)
        else:
            cell = {"x": rec["x"], "y": rec["y"]}
        if cell is None:
            out.append(dict(common, index=None, block=None, x=None, y=None, attributed=False,
                            attribution_method="owner-record-has-no-approach-cell"))
            continue
        out.append(dict(common, index=owner, block=rec["block"], x=cell["x"], y=cell["y"],
                        note=rec.get("note") or "", attributed=True))
    return out


# ---------------------------------------------------------------------------
# Plane-2 of a cell
# ---------------------------------------------------------------------------

class Plane2:
    """Plane-2 bytes of GEO blocks read from the install through por_ceiling_walked (read only)."""

    def __init__(self, install: str):
        self.install = install
        self._cache: Dict[str, bytes] = {}

    def body(self, block: str) -> bytes:
        if block not in self._cache:
            self._cache[block] = pcw.geo_body(self.install, block)
        return self._cache[block]

    def value(self, block: str, x: int, y: int) -> int:
        return pcw.plane2_of(self.body(block), x, y)


def note_plane2(note: str) -> Optional[int]:
    m = re.search(r"plane2=(\d+)", note or "")
    return int(m.group(1)) if m else None


# ---------------------------------------------------------------------------
# Aggregation
# ---------------------------------------------------------------------------

def _is_after(kind: str) -> bool:
    return kind in AFTER_KINDS


def aggregate(rows: List[Dict[str, Any]], strings: Dict[int, str]) -> Dict[str, Any]:
    values = sorted({r["value"] for r in rows if r["value"] is not None})
    table = []
    for v in values:
        vr = [r for r in rows if r["value"] == v]
        counts = {c: sum(1 for r in vr if r["class"] == c) for c in CLASSES}
        counts["undecodable"] = sum(1 for r in vr if r["class"] is None)
        flagged = [r for r in vr if _is_after(r["kind"]) and r["class"] in ("combat", "menu")]
        episodes = sorted({(r["run"], r["index"], r["block"], r["x"], r["y"], r["class"], r["reason"])
                           for r in flagged if r["index"] is not None})
        table.append({
            "value": v,
            "string": strings.get(v, ""),
            "shots": len(vr),
            "classes": counts,
            "after_shots": sum(1 for r in vr if _is_after(r["kind"])),
            "after_combat_or_menu": len(flagged),
            "after_combat": sum(1 for r in flagged if r["class"] == "combat"),
            "after_menu": sum(1 for r in flagged if r["class"] == "menu"),
            "flag": bool(flagged),
            "flagged_episodes": [{"run": e[0], "index": e[1], "cell": "%s (%d,%d)" % (e[2], e[3], e[4]),
                                  "class": e[5], "reason": e[6]} for e in episodes],
            "geo2_20_shots": sum(1 for r in vr if r["block"] == GEO_BLOCK),
            "geo2_20_classes": {c: sum(1 for r in vr if r["block"] == GEO_BLOCK and r["class"] == c)
                                for c in CLASSES},
            "geo2_20_flag": any(_is_after(r["kind"]) and r["class"] in ("combat", "menu")
                                and r["block"] == GEO_BLOCK for r in vr),
            "blocks": sorted({r["block"] for r in vr if r["block"]}),
        })
    return {"values": table, "flagged_values": [t["value"] for t in table if t["flag"]],
            "unattributed_shots": sum(1 for r in rows if r["value"] is None)}


def cue_agreement(rows: List[Dict[str, Any]]) -> Dict[str, int]:
    """Over all decoded shots: the grey cue against the MOVE bar. Both say combat on a battlefield."""
    ok = [r for r in rows if r["class"] is not None]
    grey = {id(r) for r in ok if r["grey_share"] >= GREY_CUT}
    move = {id(r) for r in ok if r["bar"] == "MOVE"}
    return {"grey_and_move": len(grey & move), "grey_only": len(grey - move),
            "move_only": len(move - grey), "neither": len(ok) - len(grey | move)}


def validation(known_rows: List[Dict[str, Any]], cues: Dict[str, int]) -> Dict[str, Any]:
    """Confusion of the classifier against the hand-read labels in KNOWN_SHOTS."""
    labels = [c for c in CLASSES]
    matrix = {t: {p: 0 for p in labels} for t in labels}
    wrong = []
    for r in known_rows:
        pred = r["class"] if r["class"] in labels else "other"
        matrix[r["expect"]][pred] += 1
        if pred != r["expect"]:
            wrong.append({"run": r["run"], "file": r["file"], "expect": r["expect"], "got": pred})
    correct = sum(matrix[t][t] for t in labels)
    ref_files = {(run, rel) for _, run, rel, _ in REFERENCE_SHOTS}
    independent = [r for r in known_rows if (r["run"], r["file"]) not in ref_files]
    return {"n": len(known_rows), "correct": correct, "confusion": matrix, "wrong": wrong,
            "independent_n": len(independent),
            "independent_correct": sum(1 for r in independent if r["class"] == r["expect"]),
            "known": [{"run": r["run"], "file": r["file"], "expect": r["expect"], "got": r["class"],
                       "reference_shot": (r["run"], r["file"]) in ref_files} for r in known_rows],
            "cue_agreement": cues}


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def _is_within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def check_out(out: Path, data: Path, install: Path) -> None:
    if not any(p.name == "data" for p in out.resolve().parents):
        raise Refusal("--out must have an ancestor folder named data")
    if _is_within(out, install):
        raise Refusal("--out must not be inside the install")
    for run in DEFAULT_RUNS:
        if _is_within(out, data / run):
            raise Refusal("--out must not be inside a run folder")


def load_strings(path: Optional[Path]) -> Dict[int, str]:
    """Per plane-2 value, the literal strings of GEO2/20 from the observed-text table JSON.
    Missing file: no strings (the Markdown says so). Only the GEO2/20 block is read."""
    if path is None or not path.is_file():
        return {}
    doc = json.loads(path.read_text(encoding="utf-8"))
    block = (doc.get("blocks") or {}).get(GEO_BLOCK) or {}
    out: Dict[int, str] = {}
    for v in block.get("values", []):
        texts = [s["text"] for s in v.get("strings", []) if not s.get("generic_prompt")]
        if texts:
            out[int(v["value"])] = " / ".join(texts)
    return out


def render_md(doc: Dict[str, Any]) -> str:
    lines = [
        "# Observed screen class per plane-2 value (GEO2/20 events)", "",
        "Status: OBSERVATION-ONLY. `playable: false`. Date of the runs: 2026-11-20/21.", "",
        "Tool: `tools/por_observed_screen_class.py`. Test: `tests/test_por_observed_screen_class.py`.",
        "Output (git-ignored): the `--out` folder, holding `observed-screen-class.json` and `.md`.", "",
        "Each window screenshot of the eight event-probe runs is classified from the 320x200 EGA frame. "
        "Plane-2 comes from the GEO block read from the install. Labels are hypotheses; "
        "the class is what the screen shows about 2 s after the key.", "",
        "## Classes", "",
        "- **combat**: dark-grey panes (grey share >= %.2f) or the MOVE bar (MOVE VIEW AIM USE CAST QUICK DONE)." % GREY_CUT,
        "- **menu**: the encounter command bar (COMBAT WAIT FLEE ADVANCE). The `(WHAT DO YOU DO?)` prompt is **not** separated from a message (see limits).",
        "- **message**: the normal bar with text in the message pane, or the PRESS prompt bar.",
        "- **map-view**: the normal bar with an empty message pane (3D view only).",
        "- **other**: unknown bar, or the PNG does not decode.", "",
        "## Per plane-2 value", "",
        "| value | string (GEO2/20 table) | shots | message | menu | combat | map-view | other | after combat or menu | flag |",
        "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for t in doc["values"]:
        c = t["classes"]
        lines.append("| %d | %s | %d | %d | %d | %d | %d | %d | %d (combat %d, menu %d) | %s |" % (
            t["value"], _cell(t["string"]) or "-", t["shots"], c["message"], c["menu"], c["combat"],
            c["map-view"], c["other"] + c["undecodable"], t["after_combat_or_menu"], t["after_combat"],
            t["after_menu"], "**COMBAT/MENU**" if t["flag"] else "-"))
    lines += ["", "Values flagged (any after-screen combat or menu): %s." % (
        ", ".join(str(v) for v in doc["flagged_values"]) or "none"), "",
        "Flagged episodes (one record each; a record can own several shots of the same screen):", ""]
    for t in doc["values"]:
        for e in t["flagged_episodes"]:
            lines.append("- value %d: %s record %d at %s, class %s (%s)." % (
                t["value"], e["run"], e["index"], e["cell"], e["class"], e["reason"]))
    lines += ["", "## GEO2/20 only (the observed-text block)", "",
              "| value | string (GEO2/20 table) | GEO2/20 shots | message | menu | combat | map-view | other | flag |",
              "| ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |"]
    g20 = [t for t in doc["values"] if t["geo2_20_shots"]]
    for t in g20:
        c = t["geo2_20_classes"]
        lines.append("| %d | %s | %d | %d | %d | %d | %d | %d | %s |" % (
            t["value"], _cell(t["string"]) or "-", t["geo2_20_shots"], c["message"], c["menu"], c["combat"],
            c["map-view"], c["other"], "**COMBAT/MENU**" if t["geo2_20_flag"] else "-"))
    lines += ["", "GEO2/20 values with a shot: %d. Flagged on GEO2/20: %s." % (
        len(g20), ", ".join(str(t["value"]) for t in g20 if t["geo2_20_flag"]) or "none"), ""]
    att = doc["attribution"]
    lines += ["Shots not attributed to a value: %d (the unattributed abnormal frames below; they are excluded "
              "from every per-value count)." % doc["unattributed_shots"], ""]
    lines += ["## Attribution of the unnamed abnormal-NN files (T9.10)", "",
              "Owner = the record decided by `tools/por_abnormal_shot_owner.py` (imported). The first-abnormal "
              "rule of T9.8 is shown for comparison. Abnormal files: %d; attributed %d; unattributed %d. "
              "Runs whose owner changed: %s." % (
                  att["abnormal_files"], att["attributed"], att["unattributed"],
                  ", ".join(att["runs_changed"]) or "none"), "",
              "| run | abnormal files | attributed | unattributed | owner changed | plane-2 value changed |",
              "| --- | ---: | ---: | ---: | ---: | ---: |"]
    for r, s in att["runs"].items():
        lines.append("| %s | %d | %d | %d | %d | %d |" % (r, s["abnormal_files"], s["attributed"],
                                                     s["unattributed"], s["owner_changed"], s["value_changed"]))
    lines += ["", "Owner method counts: " + ("; ".join("%s: %d" % kv for kv in att["by_method"].items()) or "none") + ".", ""]
    if att["files_changed"]:
        lines += ["Files whose owner differs from the first-abnormal record:", "",
                  "| run | file | first abnormal record | owner | plane-2 first | plane-2 owner | method |",
                  "| --- | --- | ---: | --- | ---: | ---: | --- |"]
        for e in att["files_changed"]:
            lines.append("| %s | %s | %s | %s | %s | %s | %s |" % (
                e["run"], e["file"], e["first_abnormal_record"],
                "record %s" % e["owner_record"] if e["owner_record"] is not None else "none",
                e["value_first"], e["value_owner"] if e["value_owner"] is not None else "-", e["method"]))
        lines.append("")
    lines += ["Unattributed abnormal frames (owner undecidable; not in any per-value count): %d." % att["unattributed"], ""]
    for e in att["unattributed_files"]:
        lines.append("- %s %s (%s): %s." % (e["run"], e["file"], e["class"] or "undecodable", e["method"]))
    if att["unattributed_files"]:
        lines.append("")
    lines += ["## Validation on known shots", "",
              "Hand-read labels (the operator looked at each image). Confusion: rows are the label, columns the class.", "",
              "| label | " + " | ".join(CLASSES) + " |", "| --- |" + " ---: |" * len(CLASSES)]
    for label in CLASSES:
        row = doc["validation"]["confusion"][label]
        lines.append("| %s | %s |" % (label, " | ".join(str(row[p]) for p in CLASSES)))
    v = doc["validation"]
    lines += ["", "Correct: %d of %d known shots. %d of these are reference shots that the bar masks were cut from; "
              "the other %d are independent of the bar fit, and %d of those are correct." % (
                  v["correct"], v["n"], v["n"] - v["independent_n"], v["independent_n"],
                  v["independent_correct"]), ""]
    ca = v["cue_agreement"]
    lines += ["Cue agreement over all decoded shots: grey share >= %.2f and the MOVE bar on %d shots; grey only on %d "
              "(blank grey screens with no bar); MOVE bar only on %d; neither on %d." % (
                  GREY_CUT, ca["grey_and_move"], ca["grey_only"], ca["move_only"], ca["neither"]), ""]
    if doc["validation"]["wrong"]:
        lines += ["Wrong: " + "; ".join("%s %s (label %s, got %s)" % (w["run"], w["file"], w["expect"], w["got"])
                                       for w in doc["validation"]["wrong"]), ""]
    lines += ["Reference bars (cut from these shots; the MOVE and CMD shots are also in the known set):", ""]
    for ref in doc["references"]:
        lines.append("- %s: %s/%s (%s), %d ink pixels." % (ref["name"], ref["run"], ref["file"], ref["expect"], ref["ink_pixels"]))
    lines += ["", "## Limits", ""]
    lines += ["- Pixel heuristics fitted to a handful of shots. The grey cut, the message-ink cut and the bar masks are not game constants.",
              "- Shots are taken 2 s after `up` (or the key). Text may still be printing, so a message or a prompt can read as a shorter screen.",
              "- The `(WHAT DO YOU DO?)` prompt cannot be read from pixels here. A value shown as message may still end at that prompt.",
              "- Abnormal-episode shots are not named in events.json. They are attributed to the owner record of "
              "tools/por_abnormal_shot_owner.py; an undecidable owner leaves the frame unattributed (see the attribution section).",
              "- Counts are shots, not cells: a cell can have a before, an after and an after-keys shot.",
              "- Labels are observations of screens. Nothing here establishes a rule of the game or a conversion. playable: false.", ""]
    empty = [t for t in doc["values"] if t["string"] and t["shots"] >= 5 and t["classes"]["map-view"] >= 0.8 * t["shots"]]
    if empty:
        lines += ["- map-view means only \"the normal bar and an empty message pane, 2 s after the key\". It does not mean "
                  "no message: " + "; ".join("value %d has %d of %d shots with an empty pane although its table string "
                                             "is recorded" % (t["value"], t["classes"]["map-view"], t["shots"])
                                             for t in empty) + ".", ""]
    return "\n".join(lines) + "\n"


def _cell(text: str) -> str:
    return (text or "").replace("|", "\\|").replace("\n", " ")


def write_outputs(doc: Dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, sort_keys=True, indent=2) + "\n", encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")


# ---------------------------------------------------------------------------
# Build
# ---------------------------------------------------------------------------

def attribution_entry(run: str, shot: Dict[str, Any], row: Dict[str, Any], p2: Plane2) -> Dict[str, Any]:
    """One unnamed abnormal file: the owner now, the first-abnormal record of the T9.8 rule, and the
    plane-2 value under each. A file whose owner is undecidable has owner None and value None."""
    first_value = None
    if shot["first_block"] is not None and shot["first_x"] is not None:
        first_value = p2.value(shot["first_block"], int(shot["first_x"]), int(shot["first_y"]))
    owner = shot["index"]
    return {"run": run, "file": shot["file"], "kind": shot["kind"], "method": shot["attribution_method"],
            "first_abnormal_record": shot["first_abnormal_record"], "owner_record": owner,
            "attributed": shot["attributed"], "changed": owner != shot["first_abnormal_record"],
            "value_first": first_value, "value_owner": row["value"],
            "value_changed": first_value != row["value"], "class": row["class"], "reason": row["reason"]}


def attribution_summary(entries: List[Dict[str, Any]], run_names: Sequence[str]) -> Dict[str, Any]:
    """Counts of attributed and unattributed abnormal files, per run and in all, and the files
    whose owner differs from the first-abnormal record. Unattributed files are listed separately."""
    per_run: Dict[str, Dict[str, Any]] = {}
    for r in run_names:
        mine = [e for e in entries if e["run"] == r]
        per_run[r] = {"abnormal_files": len(mine),
                      "attributed": sum(1 for e in mine if e["attributed"]),
                      "unattributed": sum(1 for e in mine if not e["attributed"]),
                      "owner_changed": sum(1 for e in mine if e["changed"]),
                      "value_changed": sum(1 for e in mine if e["value_changed"])}
    by_method: Dict[str, int] = {}
    for e in entries:
        by_method[e["method"]] = by_method.get(e["method"], 0) + 1
    return {
        "rule": ("Unnamed abnormal-*.png files take the owner record decided by "
                 "tools/por_abnormal_shot_owner.py. The T9.8 rule (the first abnormal record of the run) "
                 "is kept as first_abnormal_record for comparison. Undecidable owners are unattributed "
                 "and excluded from the per-value counts."),
        "abnormal_files": len(entries),
        "attributed": sum(1 for e in entries if e["attributed"]),
        "unattributed": sum(1 for e in entries if not e["attributed"]),
        "by_method": dict(sorted(by_method.items())),
        "runs": per_run,
        "runs_changed": sorted(r for r in run_names if per_run[r]["owner_changed"]),
        "files_changed": [e for e in entries if e["changed"]],
        "unattributed_files": [e for e in entries if not e["attributed"]],
        "files": entries,
    }


def build(install: Path, data: Path, run_names: Sequence[str], strings: Dict[int, str]) -> Dict[str, Any]:
    runs = {r: data / r for r in run_names}
    for r, folder in runs.items():
        if not folder.is_dir():
            raise Refusal("run folder %s is missing" % r)
    refs, ref_meta = build_refs(data)
    p2 = Plane2(str(install))
    rows: List[Dict[str, Any]] = []
    attr: List[Dict[str, Any]] = []
    mismatches = 0
    inputs = []
    refusals: List[str] = []
    for r in run_names:
        folder = runs[r]
        ev = folder / "events.json"
        inputs.append({"run": r, "events_sha256": _sha_file(ev)})
        for shot in run_shots(folder):
            frame = decode_frame(shot["path"])
            row = {"run": r, "file": shot["file"], "kind": shot["kind"], "index": shot["index"],
                   "block": shot["block"], "x": shot["x"], "y": shot["y"],
                   "attributed": shot["attributed"], "value": None, "note_value": None}
            if shot["block"] is not None and shot["x"] is not None:
                value = p2.value(shot["block"], int(shot["x"]), int(shot["y"]))
                row["value"] = value
                nv = note_plane2(shot["note"])
                row["note_value"] = nv
                if nv is not None and nv != value:
                    mismatches += 1
            if frame is None:
                row.update({"class": None, "reason": "undecodable", "bar": None, "bar_distance": None,
                            "bar_bg": None, "grey_share": None, "message_ink": None})
                refusals.append("%s/%s does not decode" % (r, shot["file"]))
            else:
                row.update(classify_frame(frame, refs))
            rows.append(row)
            if "attribution_method" in shot:
                attr.append(attribution_entry(r, shot, row, p2))
    known = []
    for run, rel, expect in KNOWN_SHOTS:
        path = data / run / rel
        frame = decode_frame(path) if path.is_file() else None
        if frame is None:
            raise Refusal("known shot %s/%s is missing or does not decode" % (run, rel))
        known.append({"run": run, "file": rel, "expect": expect, **classify_frame(frame, refs)})
    agg = aggregate(rows, strings)
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL,
        "playable": PLAYABLE, "label": LABEL, "install": INSTALL_LABEL,
        "status": "observation-only",
        "thresholds": {"bar_tolerance": BAR_TOLERANCE, "grey_cut": GREY_CUT,
                       "message_ink_cut": MESSAGE_INK_CUT, "frame": "320x200 EGA, client origin 8,51"},
        "runs": run_names, "inputs": inputs, "references": ref_meta,
        "geo_block": GEO_BLOCK, "plane2_note_mismatches": mismatches,
        "shots_total": len(rows), "shots_undecodable": sum(1 for r in rows if r["class"] is None),
        "values": agg["values"], "flagged_values": agg["flagged_values"],
        "unattributed_shots": agg["unattributed_shots"],
        "attribution": attribution_summary(attr, run_names),
        "validation": validation(known, cue_agreement(rows)), "shots": rows, "refusals": refusals,
    }


def _from_root(text: str) -> Path:
    """A relative path is taken from the repo root, not from the current folder."""
    path = Path(text)
    return path if path.is_absolute() else ROOT / path


def main(argv: Optional[List[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Classify observed-text screens per plane-2 value.")
    ap.add_argument("--install", required=True, help="retail install folder (read only)")
    ap.add_argument("--data", default="data/work/por-text", help="folder holding the run folders")
    ap.add_argument("--out", default="data/work/por-observed-screen-class", help="output folder")
    ap.add_argument("--text-table", default="data/work/por-observed-text-table/observed-text-table.json",
                    help="observed-text table JSON, for the string column (optional)")
    ap.add_argument("--runs", nargs="*", default=DEFAULT_RUNS, help="run folder names")
    args = ap.parse_args(argv)
    install = Path(args.install)
    data = _from_root(args.data)
    out = _from_root(args.out)
    try:
        if not install.is_dir():
            raise Refusal("install folder not found")
        check_out(out, data, install)
        strings = load_strings(_from_root(args.text_table) if args.text_table else None)
        doc = build(install, data, list(args.runs), strings)
    except (Refusal, pcw.Refusal, pvg.Refusal) as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    print("wrote %s and %s: %d shots, %d values, flagged %s" % (
        JSON_NAME, MD_NAME, doc["shots_total"], len(doc["values"]), doc["flagged_values"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
