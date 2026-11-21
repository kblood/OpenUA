#!/usr/bin/env python3
"""Status: HYPOTHESIS (T9.9: which record owns each abnormal-NN shot file). playable: false.

Offline, read only, stdlib plus tools/por_observed_screen_class (imported by name). Question: the
event-probe run folders (data/work/por-text) name their recovery shots shots/abnormal-NN.png and
shots/abnormal-NN-after-LABEL.png, with no record index in the name. Which record of the run does
each file belong to? Found in the probe code (tools/por_event_probe.py, tools/por_explore.py):

  * NN is `Explorer.recoveries + 1`. The counter is per RUN (one Explorer for all cells) and is
    advanced only when a chain SUCCEEDS. A failed chain (abnormal-stuck) leaves it where it was, so
    the next abnormal record writes the SAME names. Every failed chain of a run reports n = 1.
  * The chain writes abnormal-NN.png first, from the same PNG bytes the record saved as its start
    shot (cellNNN-after.png, cellNNN-after-keys.png or cellNNN-before.png), then one file per key
    try, abnormal-NN-after-LABEL.png. Later chains overwrite the files of earlier ones.
  * The start shot is chosen in the order of `_cell` in por_event_probe: after-keys when the keys
    were pressed and the screen was still abnormal, else the AFTER shot when it was abnormal, else
    the BEFORE shot.

Attribution used here, per file (the evidence is reported for each file, not only the verdict):
  1. byte identity: abnormal-NN.png against the start shot of each chain with the same number. A
     chain whose start shot has the same bytes is a candidate; the file's bytes are the chain's
     start screen.
  2. mtime order: among the candidates, the chain whose start shot was written last before the file
     is the owner (a file is written after its chain's start shot and before any later chain starts).
  3. label files: the latest chain that pressed the same label and started before the file.
Where two chains share identical start bytes, byte identity cannot separate them and the mtime
order decides; that is reported as a separate method, not as a byte match.

What it does NOT claim
  * A key press that changed nothing is not evidence of a rule. Frames are classified as they are.
  * The classifier labels are hypotheses (see tools/por_observed_screen_class.py).
  * One folder per run, read only. Nothing here runs the game or the emulator. playable: false.

Outputs (OUT must sit under a folder named data, outside every run folder)
  por_abnormal_shot_owner.json   schema openua.por-abnormal-shot-owner v1
  por_abnormal_shot_owner.md     the same results as tables

Usage
  python tools/por_abnormal_shot_owner.py [--runs-root data/work/por-text] [--run NAME ...]
      --out data/work/por-abnormal-shot-owner
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))

import por_observed_screen_class as pocs  # noqa: E402

SCHEMA = "openua.por-abnormal-shot-owner"
SCHEMA_VERSION = 1
TOOL = "tools/por_abnormal_shot_owner.py"
PLAYABLE = False
LABEL = "hypothesis"
JSON_NAME = "por_abnormal_shot_owner.json"
MD_NAME = "por_abnormal_shot_owner.md"
DEFAULT_RUNS_ROOT = ROOT / "data" / "work" / "por-text"
DEFAULT_OUT = ROOT / "data" / "work" / "por-abnormal-shot-owner"
# The seven runs of T9.9 (same layout: records with recovery chains, abnormal-NN shots).
DEFAULT_RUNS = ["ev-t97", "ev-t227", "ev-t228p", "ev-t228q", "ev-t227b", "ev-t316", "ev-t318"]
RED = 4                                    # EGA red: the border rope colour
RED_TOP_ROWS = range(1, 7)                 # the top rope of the full-screen award frame

ABNORMAL_RE = re.compile(r"^abnormal-(\d{2})(?:-after-([ef]\d+))?\.png$")


class Refusal(Exception):
    """A named refusal: an argument, an output folder, a missing run or a missing reference shot."""


# ---------------------------------------------------------------------------
# Small helpers
# ---------------------------------------------------------------------------

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _short(digest: Optional[str]) -> Optional[str]:
    return digest[:16] if digest else None


def _within(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def read_events(run: Path) -> Dict[str, Any]:
    """events.json of one run folder. Refuses on a missing folder, file, or a document without records."""
    if not run.is_dir():
        raise Refusal("run folder %s is missing" % run.name)
    path = run / "events.json"
    if not path.is_file():
        raise Refusal("run folder %s has no events.json" % run.name)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Refusal("run folder %s: events.json does not parse (%s)" % (run.name, exc))
    if not isinstance(doc, dict) or not isinstance(doc.get("records"), list) or not doc["records"]:
        raise Refusal("run folder %s: events.json has no records list" % run.name)
    return doc


# ---------------------------------------------------------------------------
# The probe's own rules, read from the record (tools/por_event_probe.py _cell and _recover)
# ---------------------------------------------------------------------------

def chain_start(rec: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    """The shot a recovery chain started on, or None when the record ran no chain. Mirrors the
    branch order of _cell: after-keys (only when they were abnormal), else the AFTER shot when it
    was abnormal and no keys were pressed, else the BEFORE shot (abnormal-baseline)."""
    keys = rec.get("after_keys")
    if isinstance(keys, dict):
        if keys.get("abnormal") and isinstance(keys.get("png"), dict):
            return {"source": "after-keys", "png": keys["png"]}
        return None                          # the keys left a normal screen: no chain
    after = rec.get("after")
    if isinstance(after, dict) and after.get("abnormal") and isinstance(after.get("png"), dict):
        return {"source": "after", "png": after["png"]}
    base = rec.get("baseline")
    if isinstance(base, dict) and base.get("abnormal") and isinstance(base.get("png"), dict):
        return {"source": "baseline", "png": base["png"]}
    return None


def _outcome(recovery: Optional[Dict[str, Any]]) -> str:
    if recovery is None:
        return "no-chain"
    if recovery.get("ok") is False:
        return "failed"
    if recovery.get("by") == "after-keys":
        return "cleared-by-after-keys"
    return "recovered"


def _stat(run: Path, rel: str, recorded: Optional[str]) -> Dict[str, Any]:
    """Name, presence, mtime (ns), digest of the file on disk, and whether it matches the record."""
    path = run / rel
    if not path.is_file():
        return {"file": rel, "present": False, "mtime_ns": None, "bytes": None, "sha256": None,
                "recorded_sha256": recorded, "sha_matches_record": None}
    data = path.read_bytes()
    digest = _sha(data)
    return {"file": rel, "present": True, "mtime_ns": os.stat(path).st_mtime_ns, "bytes": len(data),
            "sha256": digest, "recorded_sha256": recorded,
            "sha_matches_record": (digest == recorded) if recorded else None}


def build_chains(run: Path, records: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    chains: List[Dict[str, Any]] = []
    for rec in sorted(records, key=lambda r: int(r.get("index", 0))):
        start = chain_start(rec)
        recovery = rec.get("recovery") if isinstance(rec.get("recovery"), dict) else None
        if start is None and recovery is None:
            continue
        presses = list(recovery.get("presses") or []) if recovery else []
        n = recovery.get("n") if recovery else None
        start_stat = _stat(run, start["png"]["file"], start["png"].get("sha256")) if start else None
        recorded_after = {}
        if recovery:
            for item in recovery.get("after_pngs") or []:
                if isinstance(item, dict) and item.get("file"):
                    recorded_after[item["file"]] = item.get("sha256")
        chains.append({
            "record": rec.get("index"), "block": rec.get("block"), "x": rec.get("x"), "y": rec.get("y"),
            "plane2": pocs.note_plane2(rec.get("note") or ""), "status": rec.get("status"),
            "reason": rec.get("reason"), "n": n, "outcome": _outcome(recovery),
            "presses": presses, "recovery_detail": recovery.get("detail") if recovery else None,
            "start": None if start_stat is None else dict(start_stat, source=start["source"]),
            "recorded_after": recorded_after,
            "recorded_head_sha256": (recovery.get("png") or {}).get("sha256") if recovery else None,
        })
    return chains


# ---------------------------------------------------------------------------
# The abnormal-NN files and their owners
# ---------------------------------------------------------------------------

def list_abnormal(run: Path) -> List[Dict[str, Any]]:
    out: List[Dict[str, Any]] = []
    for path in sorted((run / "shots").glob("abnormal-*.png")):
        m = ABNORMAL_RE.match(path.name)
        rel = "shots/" + path.name
        data = path.read_bytes()
        out.append({"file": rel, "nn": int(m.group(1)) if m else None,
                    "label": (m.group(2) if m and m.group(2) else None) if m else None,
                    "mtime_ns": os.stat(path).st_mtime_ns, "bytes": len(data), "sha256": _sha(data)})
    return out


def _latest(chains: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """The chains with the latest start time (ties kept, so the caller can refuse them)."""
    top = max(c["start"]["mtime_ns"] for c in chains)
    return [c for c in chains if c["start"]["mtime_ns"] == top]


def owner_of_head(f: Dict[str, Any], chains: List[Dict[str, Any]]) -> Tuple[Optional[int], str, List[int]]:
    """Owner of abnormal-NN.png: (record or None, method, candidate records)."""
    cands = [c for c in chains if c["n"] == f["nn"] and c["start"] and c["start"]["present"]]
    cand_recs = [c["record"] for c in cands]
    if not cands:
        return None, "no-chain-claims-this-number", cand_recs
    before = [c for c in cands if c["start"]["mtime_ns"] <= f["mtime_ns"]]
    if not before:
        return None, "file-older-than-every-candidate-start", cand_recs
    same = [c for c in before if c["start"]["sha256"] == f["sha256"]]
    pool = same if same else before
    tied = _latest(pool)
    if len(tied) > 1:
        return None, "tied-start-times", [c["record"] for c in tied]
    owner = tied[0]
    if not same:
        method = "no-byte-match: mtime order only (unconfirmed)"
    elif len(same) == 1:
        method = "byte-identical-start"
    else:
        method = "identical-start-bytes-shared: mtime order decides"
    return owner["record"], method, cand_recs


def owner_of_label(f: Dict[str, Any], chains: List[Dict[str, Any]]) -> Tuple[Optional[int], str, List[int]]:
    """Owner of abnormal-NN-after-LABEL.png: the latest chain that pressed LABEL and started before it."""
    cands = [c for c in chains if c["n"] == f["nn"] and f["label"] in c["presses"]
             and c["start"] and c["start"]["present"]]
    cand_recs = [c["record"] for c in cands]
    before = [c for c in cands if c["start"]["mtime_ns"] <= f["mtime_ns"]]
    if not before:
        return None, "file-older-than-every-chain-that-pressed-this-key", cand_recs
    tied = _latest(before)
    if len(tied) > 1:
        return None, "tied-start-times", [c["record"] for c in tied]
    owner = tied[0]
    recorded = owner["recorded_after"].get(f["file"])
    if recorded is None:
        check = "no-recorded-digest (failed chains keep no per-key digest)"
    elif recorded == f["sha256"]:
        check = "recorded-digest-match"
    else:
        check = "recorded-digest-differs (overwritten after the record)"
    return owner["record"], "latest-chain-that-pressed-key: mtime order; " + check, cand_recs


def assign_files(files: List[Dict[str, Any]], chains: List[Dict[str, Any]]) -> None:
    """Fill owner_record, method and candidates on every abnormal file (in place)."""
    for f in files:
        if f["nn"] is None:
            f.update(owner_record=None, method="unrecognised-name", candidates=[])
            continue
        if f["label"] is None:
            owner, method, cands = owner_of_head(f, chains)
        else:
            owner, method, cands = owner_of_label(f, chains)
        f.update(owner_record=owner, method=method, candidates=cands)


# ---------------------------------------------------------------------------
# Frames of one episode (classifier by import)
# ---------------------------------------------------------------------------

def frame_row(run: Path, label: str, rel: str, refs: Dict[str, bytes]) -> Dict[str, Any]:
    path = run / rel
    data = path.read_bytes()
    row: Dict[str, Any] = {"label": label, "file": rel, "sha256": _short(_sha(data))}
    frame = pocs.decode_frame(path)
    if frame is None:
        row.update(undecodable=True, description="undecodable PNG")
        return row
    cls = pocs.classify_frame(frame, refs)
    red_top = sum(1 for y in RED_TOP_ROWS for x in range(pocs.FRAME_W) if frame[y][x] == RED)
    flat = bytes(v for line in frame for v in line)
    row.update(undecodable=False, frame_sha256=_short(_sha(flat)), classifier=cls["class"],
               reason=cls["reason"], bar=cls["bar"], grey_share=cls["grey_share"],
               message_ink=cls["message_ink"], red_top_px=red_top,
               description="%s (%s); bar %s; message ink %s; red top rope %d px"
               % (cls["class"], cls["reason"], cls["bar"], cls["message_ink"], red_top))
    return row


def episode_frames(run: Path, chain: Dict[str, Any], by_name: Dict[str, Dict[str, Any]],
                   refs: Dict[str, bytes]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    start = chain["start"]
    if start and start["present"]:
        row = frame_row(run, "before-keys", start["file"], refs)
        row.update(source=start["source"], owner_record=None, shown_for_this_episode=True)
        rows.append(row)
    for label in chain["presses"]:
        nn = chain["n"]
        rel = "shots/abnormal-%02d-after-%s.png" % (nn, label)
        meta = by_name.get(rel)
        if meta is None:
            rows.append({"label": label, "file": rel, "present": False, "owner_record": None,
                         "shown_for_this_episode": False, "description": "not on disk"})
            continue
        row = frame_row(run, label, rel, refs)
        row.update(present=True, owner_record=meta["owner_record"],
                   shown_for_this_episode=(meta["owner_record"] == chain["record"]))
        rows.append(row)
    # Frame identity against the start of this episode, for the rows that show this episode's frames.
    if rows and rows[0]["label"] == "before-keys":
        base = rows[0].get("frame_sha256")
        for row in rows[1:]:
            if row.get("frame_sha256") is not None and base is not None:
                row["same_frame_as_start"] = row["frame_sha256"] == base
    return rows


# ---------------------------------------------------------------------------
# One run
# ---------------------------------------------------------------------------

def analyse_run(runs_root: Path, name: str, refs: Dict[str, bytes]) -> Dict[str, Any]:
    run = runs_root / name
    doc = read_events(run)
    records = doc["records"]
    chains = build_chains(run, records)
    files = list_abnormal(run)
    assign_files(files, chains)
    by_name = {f["file"]: f for f in files}
    classifier_first = pocs.abnormal_first_record(records)

    episodes = []
    for chain in chains:
        frames = episode_frames(run, chain, by_name, refs)
        surviving = [r for r in frames if r.get("owner_record") not in (None, chain["record"])
                     and r.get("present")]
        episodes.append({
            "record": chain["record"], "block": chain["block"], "cell": [chain["x"], chain["y"]],
            "plane2": chain["plane2"], "status": chain["status"], "reason": chain["reason"],
            "nn": chain["n"], "outcome": chain["outcome"], "presses": chain["presses"],
            "recovery_detail": chain["recovery_detail"],
            "start": {k: chain["start"][k] for k in ("source", "file", "present", "mtime_ns", "sha256",
                                                      "recorded_sha256", "sha_matches_record")}
                     if chain["start"] else None,
            "head_sha_matches_start": (None if not chain["start"] or chain["recorded_head_sha256"] is None
                                       else chain["recorded_head_sha256"] == chain["start"]["sha256"]),
            "frames": frames,
            "key_frames_overwritten_by_other_records": sorted({r["owner_record"] for r in surviving}),
        })

    groups: Dict[int, Dict[str, Any]] = {}
    for f in files:
        if f["nn"] is None:
            continue
        g = groups.setdefault(f["nn"], {"nn": f["nn"], "head_owner": None, "head_method": None,
                                        "head_candidates": [], "label_owners": {}, "files": []})
        g["files"].append(f["file"])
        if f["label"] is None:
            g["head_owner"], g["head_method"], g["head_candidates"] = (
                f["owner_record"], f["method"], f["candidates"])
        else:
            g["label_owners"][f["label"]] = f["owner_record"]
    for g in groups.values():
        g["files"].sort()
        g["label_owners"] = dict(sorted(g["label_owners"].items()))
        g["label_owners_all_head_owner"] = all(v == g["head_owner"] for v in g["label_owners"].values())

    timeline = []
    for f in files:
        timeline.append({"name": f["file"], "mtime_ns": f["mtime_ns"], "kind": "abnormal-file",
                         "owner_record": f["owner_record"]})
    for path in sorted((run / "shots").glob("cell*.png")):
        m = re.match(r"^cell(\d{3})-(before|after|after-keys)\.png$", path.name)
        if m:
            timeline.append({"name": "shots/" + path.name, "mtime_ns": os.stat(path).st_mtime_ns,
                             "kind": "cell-shot", "record": int(m.group(1))})
    timeline.sort(key=lambda t: (t["mtime_ns"], t["name"]))

    n_seq = [{"record": c["record"], "n": c["n"], "outcome": c["outcome"]} for c in chains if c["n"] is not None]
    owners: Dict[str, int] = {}
    for f in files:
        key = "unassigned" if f["owner_record"] is None else "record-%d" % f["owner_record"]
        owners[key] = owners.get(key, 0) + 1
    disagree = [f["file"] for f in files if f["owner_record"] is not None and classifier_first is not None
                and f["owner_record"] != classifier_first]
    return {
        "run": name, "records": len(records), "record_indices": [r.get("index") for r in records],
        "episodes": episodes, "files": files, "groups": [groups[k] for k in sorted(groups)],
        "timeline": timeline, "n_sequence": n_seq,
        # Only informative with two or more chains: a single chain that is record 1 matches by chance.
        "n_equals_record_index_for_every_chain": (all(c["n"] == c["record"] for c in chains)
                                                   if len(chains) >= 2 else None),
        "classifier_first_abnormal_record": classifier_first,
        "files_by_owner": dict(sorted(owners.items())),
        "files_disagreeing_with_classifier_attribution": disagree,
    }


def build(runs_root: Path, run_names: Sequence[str]) -> Dict[str, Any]:
    refs, meta = pocs.build_refs(runs_root)
    runs = [analyse_run(runs_root, name, refs) for name in run_names]
    return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "label": LABEL,
            "status": "HYPOTHESIS", "playable": PLAYABLE,
            "question": ("Which record of an event-probe run does each shots/abnormal-NN*.png file "
                         "belong to? NN is a per-run counter advanced only by successful chains."),
            "reference_shots": meta, "runs": runs}


# ---------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------

def render_md(doc: Dict[str, Any]) -> str:
    lines = [
        "# Abnormal-shot owner (T9.9): which record each abnormal-NN file belongs to",
        "",
        "Status: HYPOTHESIS. `playable: false`. Written by `%s`; schema `%s` v%d." % (TOOL, SCHEMA, SCHEMA_VERSION),
        "",
        "Question: %s" % doc["question"],
        "",
        "Digests are the first 16 hex digits of SHA-256. `mtime` is the last write of the file.",
        "",
    ]
    for run in doc["runs"]:
        lines += ["## Run %s" % run["run"], "",
                  "Records %d; classifier attribution (first abnormal record of the run, applied to every "
                  "abnormal file by name): %s. NN equals the record index for every chain: %s. "
                  "Files by owner: %s."
                  % (run["records"],
                     "record %s" % run["classifier_first_abnormal_record"]
                     if run["classifier_first_abnormal_record"] is not None else "none",
                     run["n_equals_record_index_for_every_chain"],
                     ", ".join("%s %d" % (k, v) for k, v in run["files_by_owner"].items()) or "none"),
                  ""]
        if not run["episodes"]:
            lines += ["No recovery chain in this run (no abnormal record, or every abnormal screen was "
                      "cleared by a key without a chain).", ""]
        if run["episodes"]:
            lines += ["| record | cell | plane-2 | status | NN | outcome | start shot | start sha | keys tried |",
                      "| --- | --- | ---: | --- | ---: | --- | --- | --- | --- |"]
            for e in run["episodes"]:
                st = e["start"] or {}
                lines.append("| %d | (%s,%s) | %s | %s | %s | %s | %s | %s | %s |" % (
                    e["record"], e["cell"][0], e["cell"][1], e["plane2"], e["status"], e["nn"], e["outcome"],
                    ("%s (%s)" % (st.get("file"), st.get("source"))) if st else "-",
                    _short(st.get("sha256")) or "-", ", ".join(e["presses"]) or "none"))
            lines.append("")
        if run["groups"]:
            lines += ["| NN | files | owner of abnormal-NN.png | method | candidates | key-file owners |",
                      "| ---: | --- | --- | --- | --- | --- |"]
            for g in run["groups"]:
                lines.append("| %d | %d | record %s | %s | %s | %s |" % (
                    g["nn"], len(g["files"]), g["head_owner"], g["head_method"],
                    ", ".join(str(c) for c in g["head_candidates"]) or "-",
                    ", ".join("%s: %s" % (k, v) for k, v in g["label_owners"].items()) or "-"))
            lines.append("")
        for e in run["episodes"]:
            lines += ["### Record %d (cell (%s,%s), plane-2 %s): frames" % (
                e["record"], e["cell"][0], e["cell"][1], e["plane2"]), "",
                "| frame | file | owner of this file | digest | same frame as start | classifier reading |",
                "| --- | --- | --- | --- | --- | --- |"]
            for r in e["frames"]:
                owner = "-" if r.get("owner_record") is None else "record %s" % r["owner_record"]
                if r["label"] != "before-keys" and not r.get("shown_for_this_episode") and r.get("present"):
                    owner += " (not this record)"
                desc = r.get("description", "-")
                lines.append("| %s | %s | %s | %s | %s | %s |" % (
                    r["label"], r["file"], owner, r.get("sha256") or "-",
                    ("yes" if r.get("same_frame_as_start") else "no") if "same_frame_as_start" in r else "-",
                    desc))
            lines.append("")
        if run["files"]:
            lines += ["| file | owner | method | candidates |", "| --- | --- | --- | --- |"]
            for f in run["files"]:
                lines.append("| %s | %s | %s | %s |" % (
                    f["file"], "record %s" % f["owner_record"] if f["owner_record"] is not None else "none",
                    f["method"], ", ".join(str(c) for c in f["candidates"]) or "-"))
            lines.append("")
        if run["timeline"]:
            t0 = run["timeline"][0]["mtime_ns"]
            lines += ["Mtime order (ms after the run's first written file; a record start and the abnormal "
                      "files it wrote are listed in write order):", "",
                      "| ms | file | kind | owner or record |", "| ---: | --- | --- | --- |"]
            for t in run["timeline"]:
                who = t.get("record") if t["kind"] in ("record-start", "cell-shot") else t.get("owner_record")
                lines.append("| %.1f | %s | %s | %s |" % ((t["mtime_ns"] - t0) / 1e6, t["name"], t["kind"],
                                                       "-" if who is None else "record %s" % who))
            lines.append("")
    lines += ["## Limits", "",
              "- A digest match says the file holds the same bytes as a start shot; it does not say which "
              "key caused them.",
              "- Where two records share identical start bytes, the owner is decided by mtime order. That "
              "is a timing inference, not a byte match.",
              "- The classifier labels are hypotheses from the shared screen classifier.",
              "- Nothing here is a game rule. playable: false.", ""]
    return "\n".join(lines)


def write_outputs(doc: Dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8")


def check_out(out: Path, runs_root: Path) -> None:
    if not any(p.name == "data" for p in out.resolve().parents):
        raise Refusal("OUT must sit under a folder named data")
    if _within(out, runs_root):
        raise Refusal("OUT must not be inside the runs folder")


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Which record owns each abnormal-NN shot file (T9.9).")
    parser.add_argument("--runs-root", default=str(DEFAULT_RUNS_ROOT))
    parser.add_argument("--run", action="append", default=None, help="run folder name (repeatable)")
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    runs_root = Path(args.runs_root)
    out = Path(args.out)
    names = args.run or DEFAULT_RUNS
    try:
        check_out(out, runs_root)
        doc = build(runs_root, names)
    except (Refusal, pocs.Refusal) as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    for run in doc["runs"]:
        print("%s: %d records, %d chains, %d abnormal files, owners %s" % (
            run["run"], run["records"], len(run["episodes"]), len(run["files"]), run["files_by_owner"]))
    print("wrote %s and %s" % (JSON_NAME, MD_NAME))
    return 0


if __name__ == "__main__":
    sys.exit(main())
