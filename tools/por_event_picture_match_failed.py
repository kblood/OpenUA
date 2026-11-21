#!/usr/bin/env python3
"""Status: HYPOTHESIS (picture of FAILED event records, hypothesis Q, T9.6). playable: false.

Question: the event-probe runs left some event cells FAILED (abnormal-stuck, undecodable-after,
approach-readback). Their screenshots may still show the event picture in the left pane. Do they
show the picture the SETUP_MONSTER prediction names (value 143 -> PIC block 2, from
docs/por-setup-monster-picture-rule.md), and for the other failed values, does the matched block
equal the nearest preceding SETUP_MONSTER first operand? Offline, read only, stdlib only.

What it does
  * Failed records are the records with status failed and reason in FAILED_REASONS. Their AFTER
    shot (and AFTER-KEYS shot when listed) is taken, but only when events.json lists it and its
    SHA-256 matches (tools/por_ceiling_walked.read_shot). The BEFORE shot is not used: it is the
    approach cell, not the event. Abnormal-NN shots that events.json does not list are not used.
  * The plane-2 value of every record comes from the install GEO block through
    tools/por_map.decode_gen1_geo (plane 2 of cell y*16+x), cross-checked against
    tools/por_ceiling_walked.plane2_of. The probe note is compared, never used.
  * Matching is imported from tools/por_event_picture_match: load_blocks, load_shot_rows,
    judge_shot (origin, then the radius-2 fallback), and is_match (bijective palette of at least
    MIN_COLOURS colours, at least MIN_AREA pixels, agreement at least AGREE_MIN).
  * Staleness (pre-registered, the task's rule): an AFTER shot is marked stale when the decodable
    AFTER shot just before it in the same run has a different plane-2 value and shows the same
    matched picture (digest) or the same full screen (SHA-256 of the 320x200 index rows).
  * Repeats (informational, not excluded by the main verdict): any earlier decodable AFTER shot of
    the same run, with a different plane-2 value, that shows the same matched picture. A sensitivity
    verdict on the prediction also excludes repeats. Stale shots are kept in the tables but
    excluded from every verdict. The AFTER-KEYS shot of a record inherits its record's flag.
  * Verdict on the prediction: confirmed (every usable PIC match of 143 is block 2), contradicted
    (none is block 2), inconclusive-conflict (both), or no-matched-picture-visible.
  * The SETUP comparison uses tools/por_event_prelude_compare (EVENTS, locate, window with
    BEFORE = 15). The nearest SETUP_MONSTER before the event string is taken; its first operand
    is a literal (#n) or a word reference (wN). A word reference is never equal to a block id.

What it does NOT claim
  * A MATCH is a picture identity in one screenshot. It is not a claim about how the game loads
    a picture or about which picture an event loaded.
  * Failed records are abnormal: the game was stuck or the shot was not taken at the event. A
    matched picture on a failed shot is evidence only of what the pane showed at that moment.
  * Stale detection is a heuristic. A shared picture (the dark group shares PIC block 4) is not
    stale by the pre-registered rule; it is reported as a repeat and tested in the sensitivity verdict.

Outputs (OUT must sit under a folder named data, outside the install and every run folder)
  por_event_picture_match_failed.json   schema openua.por-event-picture-match-failed v1
  por_event_picture_match_failed.md     the same results as tables

Usage
  python tools/por_event_picture_match_failed.py --install POOLRAD [--runs-root data/work/por-text]
      [--run NAME ...] --out data/work/por-event-picture-match-failed
  (the install may come from OPENUA_POR_INSTALL instead of --install)

Exit: 0 written; 2 named refusal (bad install, bad run folder, unsafe output, bad arguments).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

TOOLS = Path(__file__).resolve().parent
REPO = TOOLS.parent
sys.path.insert(0, str(TOOLS))

import por_ecl as E  # noqa: E402
import por_ceiling_walked as cw  # noqa: E402
import por_ecl_menu_walk as W  # noqa: E402
import por_event_picture_match as M  # noqa: E402
import por_event_prelude_compare as P  # noqa: E402
import por_map as PM  # noqa: E402
import por_pic_decode as pp  # noqa: E402
import por_view_geo_correlate as pvg  # noqa: E402

SCHEMA = "openua.por-event-picture-match-failed"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
HYPOTHESIS_ID = "Q-failed"
JSON_NAME = "por_event_picture_match_failed.json"
MD_NAME = "por_event_picture_match_failed.md"
ECL_NUMBER = M.ECL_NUMBER
BLOCK_ID = M.BLOCK_ID
DEFAULT_RUNS_ROOT = REPO / "data" / "work" / "por-text"
FAILED_REASONS = ("abnormal-stuck", "undecodable-after", "approach-readback")
PIC_FAMILY = "PIC"
GEO_ROW = 16
# Prediction carried over from docs/por-setup-monster-picture-rule.md (T9.5), fixed before this run.
# The walk's own nearest SETUP_MONSTER is also reported, so a disagreement with the note shows up.
PREDICTIONS = {143: {"block": 2, "source": "docs/por-setup-monster-picture-rule.md (T9.5)"}}
PREDICTED_VALUE = 143
NO_PREDICTION_VALUES = (140,)
PARAMETERS = dict(M.PARAMETERS, failed_reasons=list(FAILED_REASONS), prediction_value=PREDICTED_VALUE,
                  stale_rule="the decodable AFTER shot just before, in the same run, with a different plane-2 "
                             "value and the same matched digest or the same full screen")
NOT_CLAIMED = [
    "No causal claim: a match is a picture identity in one screenshot, not a load path of the game.",
    "playable: false. Failed records are abnormal; nothing here establishes a rule of the game.",
    "Stale flags are a heuristic and are conservative: a repeated picture is excluded, not counted.",
]
NOT_ESTABLISHED = [
    "Whether a failed event screen shows the picture its event loads, or a leftover from an earlier "
    "screen, is only partly separated by the stale rule.",
    "The pane crop is assumed at the view origin with a radius-2 fallback (inherited from T9.4).",
    "Two failed cells carry 143; the prediction rests on at most those shots.",
]


class Refusal(Exception):
    """A named refusal: bad input, bad argument, or unsafe output location."""


def _sha_rows(rows: Sequence[bytes]) -> str:
    return hashlib.sha256(b"".join(rows)).hexdigest()[:16]


# ---------------------------------------------------------------------------
# Records and plane 2
# ---------------------------------------------------------------------------

def geo_planes(install: Path, block: str, cache: Dict[str, List[int]]) -> List[int]:
    """Plane-2 values of a GEO block, row-major (index y*16+x), from decode_gen1_geo."""
    if block not in cache:
        try:
            raw, _ = pvg.load_geo_block(install, block)
            cells = PM.decode_gen1_geo(raw)
        except (pvg.Refusal, PM.PorMapError, OSError) as exc:
            raise Refusal("cannot read GEO block %s from the install: %s" % (block, exc))
        body = raw[2:]
        p2 = []
        for i, c in enumerate(cells):
            if c["x"] != i % GEO_ROW or c["y"] != i // GEO_ROW:
                raise Refusal("GEO block %s: cell %d is not at (%d,%d)" % (block, i, i % GEO_ROW, i // GEO_ROW))
            if c["planes"][2] != cw.plane2_of(body, c["x"], c["y"]):
                raise Refusal("GEO block %s: plane 2 disagrees with ceiling-walked at (%d,%d)"
                              % (block, c["x"], c["y"]))
            p2.append(c["planes"][2])
        cache[block] = p2
    return cache[block]


def load_records(run: Path, install: Path, geo: Dict[str, List[int]]) -> List[Dict[str, Any]]:
    data = cw.load_run(run)
    recs: List[Dict[str, Any]] = []
    for rec in data["records"]:
        block = rec.get("block")
        if not isinstance(block, str) or not block:
            raise Refusal("run %s: record %s names no GEO block" % (run.name, rec.get("index")))
        x, y = int(rec["x"]), int(rec["y"])
        p2 = geo_planes(install, block, geo)[y * GEO_ROW + x]
        recs.append({
            "run": run.name, "run_dir": run, "index": rec.get("index"), "block": block, "x": x, "y": y,
            "status": rec.get("status"), "reason": rec.get("reason"), "plane2": p2,
            "note_plane2": cw._note_plane2(rec.get("note")),
            "after_png": cw._png_of(rec, "after"), "after_keys_png": cw._png_of(rec, "after_keys"),
            "target": rec.get("status") == "failed" and rec.get("reason") in FAILED_REASONS,
            "shots": {}, "stale": None,
        })
    recs.sort(key=lambda r: r["index"] if isinstance(r["index"], int) else 0)
    return recs


def is_target(rec: Dict[str, Any]) -> bool:
    return bool(rec["target"])


# ---------------------------------------------------------------------------
# Shots: decode, match, stale
# ---------------------------------------------------------------------------

def judge_png(run: Path, png: Dict[str, Any], pics: Sequence[M.Pic], cache: Dict[Tuple[str, str], Dict[str, Any]]) -> Dict[str, Any]:
    key = (run.name, png["file"])
    if key not in cache:
        rows, err = M.load_shot_rows(run, png)
        if rows is None:
            res: Dict[str, Any] = {"decoded": False, "error": err, "screen_sha": None, "judge": None}
        else:
            res = {"decoded": True, "error": None, "screen_sha": _sha_rows(rows),
                   "judge": M.judge_shot(rows, pics)}
        res["file"] = png["file"]
        cache[key] = res
    return cache[key]


def best_of(shot: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    """The best MATCH of a decoded shot (judge_shot only keeps matches as best), or None."""
    if not shot or not shot["decoded"]:
        return None
    return shot["judge"]["best"]


def mark_stale(recs: List[Dict[str, Any]]) -> None:
    """Pre-registered rule: a record's AFTER shot is STALE when the decodable AFTER shot just before
    it in the same run (the nearest earlier record whose AFTER shot decodes) has a different plane-2
    value and shows the same matched picture or the same full screen.

    Informational, not excluded: REPEAT lists every earlier decodable AFTER shot of the same run with
    a different plane-2 value and the same matched picture. A picture can be shared by design (the
    dark group 129/137/141 all show PIC block 4), so a repeat is not proof of staleness; the
    sensitivity verdict in the output excludes repeats as well."""
    seen: List[Dict[str, Any]] = []          # earlier decodable AFTER records, in index order
    for r in recs:
        r["stale"] = None
        r["repeat_of"] = []
        a = r["shots"].get("after")
        if a is None or not a["decoded"]:
            continue
        ab = best_of(a)
        if ab is not None:
            for prev in seen:
                pb = best_of(prev["shots"]["after"])
                if prev["plane2"] != r["plane2"] and pb and pb["digest"] == ab["digest"]:
                    r["repeat_of"].append({"of_index": prev["index"], "of_plane2": prev["plane2"],
                                           "records_back": sum(1 for x in recs if prev["index"] < x["index"] <= r["index"])})
        if seen:
            prev = seen[-1]
            if prev["plane2"] != r["plane2"]:
                pa = prev["shots"]["after"]
                pb = best_of(pa)
                same_pic = bool(pb and ab and pb["digest"] == ab["digest"])
                same_screen = pa["screen_sha"] == a["screen_sha"]
                if same_pic or same_screen:
                    r["stale"] = {"of_index": prev["index"], "of_plane2": prev["plane2"],
                                  "records_back": sum(1 for x in recs if prev["index"] < x["index"] <= r["index"]),
                                  "same_picture": same_pic, "same_screen": same_screen}
        seen.append(r)


def judge_run_records(recs: List[Dict[str, Any]], pics: Sequence[M.Pic],
                      cache: Dict[Tuple[str, str], Dict[str, Any]]) -> None:
    """AFTER shots of every record (needed as stale context), AFTER-KEYS only for targets."""
    for r in recs:
        if r["after_png"] is not None:
            r["shots"]["after"] = judge_png(r["run_dir"], r["after_png"], pics, cache)
        if r["after_keys_png"] is not None and is_target(r):
            r["shots"]["after_keys"] = judge_png(r["run_dir"], r["after_keys_png"], pics, cache)
    mark_stale(recs)


def target_shot_rows(recs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    for r in recs:
        if not is_target(r):
            continue
        for key in ("after", "after_keys"):
            s = r["shots"].get(key)
            if s is None:
                continue
            b = best_of(s)
            row: Dict[str, Any] = {
                "run": r["run"], "index": r["index"], "reason": r["reason"], "block": r["block"],
                "x": r["x"], "y": r["y"], "plane2": r["plane2"], "shot": key, "file": s["file"],
                "decoded": s["decoded"], "decode_error": s["error"], "stale": r["stale"],
                "repeat_of": r["repeat_of"],
                "best": b, "family": M._family_of(b["file"]) if b else None,
                "block_id": b["block_id"] if b else None,
                "anchor_search": None, "matches": 0, "identical": [], "margin": None,
            }
            if s["decoded"]:
                j = s["judge"]
                row.update({"anchor_search": j["anchor_search"], "matches": j["matches"],
                            "identical": [list(x) for x in j["identical"]], "margin": j["margin"]})
            rows.append(row)
    return rows


def run_sequence(recs: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Every record of a judged run in index order: its AFTER picture (any status), for context."""
    out = []
    for r in recs:
        a = r["shots"].get("after")
        b = best_of(a)
        out.append({"run": r["run"], "index": r["index"], "plane2": r["plane2"], "status": r["status"],
                    "reason": r["reason"], "after": None if a is None else a["file"],
                    "decoded": None if a is None else a["decoded"],
                    "picture": None if b is None else "%s/%d f%d" % (b["file"], b["block_id"], b["frame"]),
                    "family": None if b is None else M._family_of(b["file"]),
                    "block_id": None if b is None else b["block_id"],
                    "stale_of": None if r["stale"] is None else r["stale"]["of_index"],
                    "stale_plane2": None if r["stale"] is None else r["stale"]["of_plane2"],
                    "repeats": ["%d (p2 %d)" % (x["of_index"], x["of_plane2"]) for x in r["repeat_of"]]})
    return out


def usable(row: Dict[str, Any]) -> bool:
    return bool(row["decoded"] and row["best"] is not None and row["stale"] is None)


def value_status(rows: Sequence[Dict[str, Any]]) -> str:
    """The picture status of one plane-2 value, from its usable (decoded, matched, not stale) shots."""
    if not rows:
        return "no-shot"
    if not any(r["decoded"] for r in rows):
        return "undecodable"
    use = [r for r in rows if usable(r)]
    pic = [r for r in use if r["family"] == PIC_FAMILY]
    if pic:
        return "picture" if len({r["block_id"] for r in pic}) == 1 else "picture-conflict"
    if use:
        return "non-pic-only"
    if any(r["decoded"] and r["best"] is not None for r in rows):
        return "stale-only"
    return "no-picture"


def pic_block_ids(rows: Sequence[Dict[str, Any]]) -> List[int]:
    return sorted({r["block_id"] for r in rows if usable(r) and r["family"] == PIC_FAMILY})


# ---------------------------------------------------------------------------
# SETUP_MONSTER operand, nearest before the event string (ECL2/20 walk)
# ---------------------------------------------------------------------------

def first_operand(inst: Dict[str, Any]) -> Optional[str]:
    ops = inst.get("operands") or []
    if not ops:
        return None
    o = ops[0]
    if o.get("code") == "0x00":
        return "#%d" % o["high"]
    if "word" in o:
        return "w%d" % o["word"]
    return P._opnd_tok(o)


def literal_of(inst: Dict[str, Any]) -> Optional[int]:
    ops = inst.get("operands") or []
    if not ops:
        return None
    o = ops[0]
    return o["high"] if o.get("code") == "0x00" else None


def setup_before(insts: List[Dict[str, Any]], text: str) -> Dict[str, Any]:
    _, hits = P.locate(insts, text)
    if len(hits) != 1:
        return {"event": "not-unique" if hits else "missing", "setup": None, "string_offset": None}
    k = hits[0]["insn_index"]
    before = P.window(insts, k)["before"]
    n = len(before)
    for j in range(n - 1, -1, -1):
        if before[j]["mnemonic"] == "SETUP_MONSTER":
            inst = before[j]
            return {"event": "ok", "string_offset": hits[0]["insn_offset"],
                    "setup": {"offset": inst["offset"], "distance": n - j,
                              "first_operand": first_operand(inst), "literal": literal_of(inst)}}
    return {"event": "ok", "string_offset": hits[0]["insn_offset"], "setup": None}


def setup_rows(insts: List[Dict[str, Any]], values: Sequence[int]) -> List[Dict[str, Any]]:
    out = []
    for n, ev in enumerate(P.EVENTS):
        if ev["plane2"][0] not in values:
            continue
        sb = setup_before(insts, ev["text"])
        out.append({"event_index": n, "plane2": ev["plane2"][0], "text": ev["text"], **sb})
    return out


def compare_setup(row: Dict[str, Any], status: str, pic_ids: List[int]) -> Dict[str, Any]:
    if row["event"] != "ok":
        result = "event-" + row["event"]
    elif row["setup"] is None:
        result = "no-setup-before"
    elif status == "picture":
        lit = row["setup"]["literal"]
        if lit is None:
            result = "non-literal"
        else:
            result = "equal" if lit == pic_ids[0] else "differs"
    elif status == "picture-conflict":
        result = "picture-conflict"
    elif status == "non-pic-only":
        result = "non-pic-match-not-compared"
    else:
        result = "no-picture-to-compare"
    return {**row, "picture_status": status, "pic_block_ids": pic_ids, "result": result}


# ---------------------------------------------------------------------------
# Prediction
# ---------------------------------------------------------------------------

def _verdict_over(use_pic: Sequence[Dict[str, Any]], want: int) -> Tuple[str, str, List[int]]:
    ids = sorted({r["block_id"] for r in use_pic})
    if not use_pic:
        return "no-matched-picture-visible", "no usable PIC-family match", ids
    if ids == [want]:
        return "confirmed", "every usable PIC match (%d shot(s)) is block %d" % (len(use_pic), want), ids
    if want not in ids:
        return ("contradicted", "usable PIC matches name block(s) %s, not %d"
                % (", ".join(str(i) for i in ids), want), ids)
    return ("inconclusive-conflict", "usable PIC matches name both block %d and %s"
            % (want, ", ".join(str(i) for i in ids if i != want)), ids)


def predict(value: int, rows: Sequence[Dict[str, Any]], status: str, setup: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    spec = PREDICTIONS[value]
    want = spec["block"]
    use_pic = [r for r in rows if usable(r) and r["family"] == PIC_FAMILY]
    stale_pic = [r for r in rows if r["decoded"] and r["best"] is not None and r["stale"] is not None
                 and r["family"] == PIC_FAMILY]
    nonpic = [r for r in rows if usable(r) and r["family"] != PIC_FAMILY]
    strict = [r for r in use_pic if not r["repeat_of"]]
    verdict, why, ids = _verdict_over(use_pic, want)
    reason = why
    if not rows:
        reason = "no AFTER shot of a failed record for %d" % value
    elif not use_pic:
        if stale_pic:
            reason += "; %d PIC match(es) are stale (the picture just before is the same, for a different value)" % len(stale_pic)
        if nonpic:
            reason += "; %d non-PIC match(es) do not count for this prediction" % len(nonpic)
    s_verdict, s_why, s_ids = _verdict_over(strict, want)
    walk_lit = setup["literal"] if setup else None
    return {"value": value, "predicted_block": want, "source": spec["source"],
            "walk_nearest_before": setup, "walk_agrees_with_note": walk_lit == want,
            "shots": len(rows), "usable_pic_shots": len(use_pic), "stale_pic_shots": len(stale_pic),
            "usable_nonpic_shots": len(nonpic), "usable_pic_blocks": ids,
            "stale_pic_blocks": sorted({r["block_id"] for r in stale_pic}),
            "repeat_shots": sum(1 for r in use_pic if r["repeat_of"]),
            "repeat_detail": sorted({(x["of_index"], x["of_plane2"], x["records_back"]): x
                                     for r in use_pic for x in r["repeat_of"]}.values(),
                                    key=lambda x: x["of_index"]),
            "verdict": verdict, "reason": reason, "picture_status": status,
            "sensitivity_excluding_repeats": {"verdict": s_verdict, "reason": s_why,
                                              "usable_pic_shots": len(strict), "usable_pic_blocks": s_ids}}


# ---------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------

def walk_insts(source: bytes, source_name: str) -> Tuple[List[Dict[str, Any]], Dict[str, Any]]:
    res = W.run(source, source_name, BLOCK_ID, None, expect=[])
    spec = res["spec_menus"]
    return spec["instructions"], {"instruction_count": len(spec["instructions"]), "stop": spec["stop"]}


def run(install: Path, runs: Sequence[Path], source: bytes, source_name: str) -> Dict[str, Any]:
    pics, archives = M.load_blocks(install)
    geo: Dict[str, List[int]] = {}
    per_run: Dict[str, List[Dict[str, Any]]] = {}
    for r in runs:
        recs = load_records(r, install, geo)
        if any(is_target(x) for x in recs):
            per_run[r.name] = recs
    cache: Dict[Tuple[str, str], Dict[str, Any]] = {}
    shot_rows: List[Dict[str, Any]] = []
    sequence: List[Dict[str, Any]] = []
    for name in sorted(per_run):
        recs = per_run[name]
        judge_run_records(recs, pics, cache)
        shot_rows.extend(target_shot_rows(recs))
        sequence.extend(run_sequence(recs))
    targets = [x for recs in per_run.values() for x in recs if is_target(x)]
    values = sorted({x["plane2"] for x in targets})
    by_value: Dict[int, List[Dict[str, Any]]] = {}
    for row in shot_rows:
        by_value.setdefault(row["plane2"], []).append(row)
    insts, walk_meta = walk_insts(source, source_name)
    setups = setup_rows(insts, values)
    value_rows = []
    compare_rows = []
    status_of: Dict[int, str] = {}
    pic_of: Dict[int, List[int]] = {}
    for v in values:
        rows = by_value.get(v, [])
        st = value_status(rows)
        status_of[v] = st
        pic_of[v] = pic_block_ids(rows)
        tv = [x for x in targets if x["plane2"] == v]
        value_rows.append({
            "plane2": v, "status": st, "target_records": len(tv),
            "reasons": dict(sorted(Counter(x["reason"] for x in tv).items())),
            "shots": len(rows), "decoded": sum(1 for r in rows if r["decoded"]),
            "matched": sum(1 for r in rows if r["best"] is not None),
            "stale": sum(1 for r in rows if r["stale"] is not None and r["best"] is not None),
            "usable": sum(1 for r in rows if usable(r)),
            "usable_pic_blocks": dict(sorted(Counter(r["block_id"] for r in rows if usable(r) and r["family"] == PIC_FAMILY).items())),
            "stale_pic_blocks": sorted({r["block_id"] for r in rows if r["stale"] is not None and r["best"] is not None and r["family"] == PIC_FAMILY}),
        })
    for s in setups:
        compare_rows.append(compare_setup(s, status_of.get(s["plane2"], "no-shot"), pic_of.get(s["plane2"], [])))
    pred_docs = []
    for v in sorted(PREDICTIONS):
        if v not in values:
            pred_docs.append({"value": v, "verdict": "no-failed-record", "reason": "no failed record carries %d" % v})
            continue
        setup = next((s["setup"] for s in setups if s["plane2"] == v and s["setup"]), None)
        pred_docs.append(predict(v, by_value.get(v, []), status_of[v], setup))
    scanned = sorted(r.name for r in runs)
    judged = sorted(per_run)
    stale_n = sum(1 for s in shot_rows if s["stale"] is not None)
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "accepted": False, "runtime_verified": False,
        "hypothesis": {"id": HYPOTHESIS_ID, "label": "hypothesis",
                       "statement": "the AFTER screenshot of a FAILED event record shows the event's "
                                    "picture in the left pane; for 143 that picture is PIC block 2",
                       "prediction": pred_docs},
        "parameters": PARAMETERS,
        "install": install.name,
        "runs_scanned": scanned,
        "runs_judged": judged,
        "selection": {
            "target_records": len(targets),
            "target_by_reason": dict(sorted(Counter(x["reason"] for x in targets).items())),
            "target_with_after_shot": sum(1 for x in targets if x["after_png"] is not None),
            "target_without_shot": sum(1 for x in targets if x["after_png"] is None),
            "shots": len(shot_rows), "decoded": sum(1 for s in shot_rows if s["decoded"]),
            "matched": sum(1 for s in shot_rows if s["best"] is not None),
            "stale": stale_n,
            "note_mismatches_targets": sum(1 for x in targets if x["note_plane2"] is not None and x["note_plane2"] != x["plane2"]),
        },
        "walk": {"framing": P.PRIMARY, "ecl": ECL_NUMBER, "block": BLOCK_ID,
                 "instruction_count": walk_meta["instruction_count"], "stop": walk_meta["stop"]},
        "archives": archives,
        "values": value_rows,
        "setup_compare": compare_rows,
        "shots": shot_rows,
        "sequence": sequence,
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


# ---------------------------------------------------------------------------
# Markdown
# ---------------------------------------------------------------------------

def _c(v: Any) -> str:
    if v is None:
        return "-"
    if isinstance(v, bool):
        return "yes" if v else "no"
    if isinstance(v, dict):
        return ", ".join("%s x%s" % (k, val) for k, val in v.items()) or "-"
    if isinstance(v, list):
        return ", ".join(str(x) for x in v) or "-"
    return str(v).replace("|", "/").replace("\n", " ")


def _row(cells: Sequence[Any]) -> str:
    return "| " + " | ".join(_c(c) for c in cells) + " |"


def render_md(doc: Dict[str, Any]) -> str:
    pred = doc["hypothesis"]["prediction"]
    lines = [
        "# Failed-record event pictures (T9.6): do failed event screens show the predicted picture?",
        "",
        "Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.",
        "Tool: `tools/por_event_picture_match_failed.py`. Output (git-ignored): `data/work/por-event-picture-match-failed/`.",
        "",
        "## Prediction check",
        "",
    ]
    for p in pred:
        if "predicted_block" not in p:
            lines.append("- %s: %s (%s)." % (p["value"], p["verdict"], p["reason"]))
            continue
        sens = p["sensitivity_excluding_repeats"]
        lines.append("- Value %d (predicted PIC block %d, %s): **%s**. %s. Walk nearest SETUP_MONSTER "
                     "first operand %s (agrees with the note: %s). Shots %d, usable PIC shots %d, stale PIC shots %d, "
                     "PIC shots that repeat an earlier different value's picture %d."
                     % (p["value"], p["predicted_block"], p["source"], p["verdict"].upper(), p["reason"],
                        (p["walk_nearest_before"] or {}).get("first_operand", "-"),
                        "yes" if p["walk_agrees_with_note"] else "no",
                        p["shots"], p["usable_pic_shots"], p["stale_pic_shots"], p["repeat_shots"]))
        lines.append("  - Sensitivity, repeats also excluded: **%s** (%s; usable PIC shots %d)."
                     % (sens["verdict"].upper(), sens["reason"], sens["usable_pic_shots"]))
        for x in p["repeat_detail"]:
            lines.append("  - Repeat: picture also shown at index %d (plane 2 %d), %d record(s) back."
                         % (x["of_index"], x["of_plane2"], x["records_back"]))
    sel = doc["selection"]
    lines += [
        "",
        "## Selection",
        "",
        "Failed target records: %d (%s). With an AFTER shot listed in events.json: %d; without: %d. Shots judged: %d; decoded: %d; matched: %d; stale: %d."
        % (sel["target_records"], _c(sel["target_by_reason"]), sel["target_with_after_shot"],
           sel["target_without_shot"], sel["shots"], sel["decoded"], sel["matched"], sel["stale"]),
        "Runs with a target record (judged): %s. Runs scanned: %d." % (_c(doc["runs_judged"]), len(doc["runs_scanned"])),
        "Probe note disagreeing with the GEO plane 2 on target records: %d (the note is not used)." % sel["note_mismatches_targets"],
        "",
        "## Per plane-2 value (failed records)",
        "",
        _row(["plane 2", "status", "target records", "reasons", "shots", "decoded", "matched", "stale",
              "usable", "usable PIC blocks", "stale PIC blocks"]),
        _row(["---:", "---", "---:", "---", "---:", "---:", "---:", "---:", "---:", "---", "---"]),
    ]
    for v in doc["values"]:
        lines.append(_row([v["plane2"], v["status"], v["target_records"], v["reasons"], v["shots"], v["decoded"],
                           v["matched"], v["stale"], v["usable"], v["usable_pic_blocks"], v["stale_pic_blocks"]]))
    lines += ["", "## SETUP_MONSTER before the event string (nearest, 15-instruction window)", "",
              _row(["event index", "plane 2", "text (40 chars)", "event", "nearest SETUP_MONSTER",
                    "distance", "first operand", "picture status", "picture block ids", "result"]),
              _row(["---:", "---:", "---", "---", "---", "---:", "---", "---", "---", "---"])]
    for s in doc["setup_compare"]:
        st = s["setup"]
        lines.append(_row([s["event_index"], s["plane2"], s["text"][:40], s["event"],
                           "yes" if st else "-", st["distance"] if st else None,
                           st["first_operand"] if st else None, s["picture_status"],
                           s["pic_block_ids"], s["result"]]))
    lines += ["", "## Shots (failed target records)", "",
              _row(["run", "index", "plane 2", "reason", "shot", "file", "decoded", "anchor", "matches",
                    "best (archive/block f frame)", "agree", "identity", "margin", "identical archives", "stale"]),
              _row(["---", "---:", "---:", "---", "---", "---", "---", "---", "---:", "---", "---:", "---:", "---:", "---", "---"])]
    for s in doc["shots"]:
        b = s["best"]
        stale = s["stale"]
        stale_s = "-" if stale is None else "yes (of %s p2=%s; pic %s, screen %s)" % (
            stale["of_index"], stale["of_plane2"], "same" if stale["same_picture"] else "differs",
            "same" if stale["same_screen"] else "differs")
        if b is None:
            lines.append(_row([s["run"], s["index"], s["plane2"], s["reason"], s["shot"], s["file"],
                               "yes" if s["decoded"] else "no (%s)" % (s["decode_error"] or "?"),
                               s["anchor_search"], s["matches"], "-", "-", "-", "-", "-", stale_s]))
            continue
        ident = ", ".join("%s/%d" % (f, bid) for f, bid, _ in s["identical"])
        lines.append(_row([s["run"], s["index"], s["plane2"], s["reason"], s["shot"], s["file"], "yes",
                           s["anchor_search"], s["matches"],
                           "%s/%d f%d" % (b["file"], b["block_id"], b["frame"]), b["agree"], b["identity"],
                           s["margin"], ident, stale_s]))
    lines += ["", "## Run sequence (AFTER picture of every record in the judged runs, for context)", "",
              _row(["run", "index", "plane 2", "status", "reason", "AFTER picture", "stale (just before)",
                    "repeats (earlier index, plane 2)"]),
              _row(["---", "---:", "---:", "---", "---", "---", "---", "---"])]
    for q in doc["sequence"]:
        pic = q["picture"] or ("none" if q["decoded"] else ("no shot" if q["after"] is None else "undecodable"))
        stale_s = "-" if q["stale_of"] is None else "%s (p2 %s)" % (q["stale_of"], q["stale_plane2"])
        lines.append(_row([q["run"], q["index"], q["plane2"], q["status"], q["reason"], pic, stale_s,
                           ", ".join(q["repeats"]) or "-"]))
    lines += ["", "## Scores", "",
              "Agreement is the pixel agreement under the best per-index mapping (MATCH at %.2f or more, at least "
              "%d colours, at least %d pixels, bijective). Identity is the share of pixels where screen index equals "
              "block index. Margin is the agreement gap to the best match with a different digest." % (
                  M.AGREE_MIN, M.MIN_COLOURS, M.MIN_AREA), ""]
    lines += ["## Archives decoded", "", _row(["file", "status", "layout", "toc entries", "blocks", "frames"]),
              _row(["---", "---", "---", "---:", "---:", "---:"])]
    for a in doc["archives"]:
        lines.append(_row([a["file"], a["status"], a.get("layout"), a.get("toc_entries"), a.get("blocks"), a.get("frames")]))
    wk = doc["walk"]
    lines += ["", "ECL2/20 walk, spec-menus framing, %d instructions, stop: %s." % (
        wk["instruction_count"], _c(wk["stop"].get("kind") if isinstance(wk["stop"], dict) else wk["stop"])), ""]
    lines += ["## Not claimed", ""] + ["- " + t for t in doc["not_claimed"]]
    lines += ["", "## Not established", ""] + ["- " + t for t in doc["not_established"]]
    lines += ["", "`playable: false`. Nothing here establishes a rule of the game.", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance failed-record event pictures vs operand (T9.6).")
    ap.add_argument("--install", help="PoR POOLRAD folder (read only); or set %s" % M.ENV_INSTALL)
    ap.add_argument("--runs-root", default=str(DEFAULT_RUNS_ROOT), help="folder of event-probe run folders")
    ap.add_argument("--run", action="append", help="run folder name under --runs-root (repeatable)")
    ap.add_argument("--out", required=True, help="output folder (under data/)")
    args = ap.parse_args(argv)
    try:
        install = M.resolve_install(args.install)
        runs = M.resolve_runs(Path(args.runs_root), args.run)
        out = M.validate_out(Path(args.out), install, runs)
        src = P.resolve_source(None, str(install), ECL_NUMBER)
        doc = run(install, runs, src.read_bytes(), src.name)
    except (Refusal, M.Refusal, E.EclError, cw.Refusal, pp.Refusal, pvg.Refusal) as exc:
        print("por_event_picture_match_failed: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    print("wrote %s and %s (playable=false)" % (out / JSON_NAME, out / MD_NAME))
    return 0


if __name__ == "__main__":
    sys.exit(main())
