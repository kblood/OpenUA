#!/usr/bin/env python3
"""Status: HYPOTHESIS (T9.8: event t97 live run, three checks). playable: false.

Live run ev-t97 (2026-11-21): three cells of GEO2.DAX/20 with a reload before each cell.
Cell 1 (3,10) and cell 2 (3,11) carry plane-2 143 and show 'YOU HAVE ALERTED THE GUARDS.' with a
picture in the left pane. Cell 3 (0,0) carries plane-2 140 and shows a FULL-SCREEN text
'THE PARTY HAS FOUND TREASURE! EACH CHARACTER RECEIVES 1173 EXPERIENCE POINTS.' Offline, read only,
stdlib only. Every helper is imported from its own tool; nothing is re-implemented except the
full-screen pixel test proposed in check 2.

Check 1, picture (T9.4/T9.5/T9.6 rules, imported from tools/por_event_picture_match.py)
  * Every BEFORE and AFTER shot of the run is decoded to the 320x200 frame and matched against
    every frame of every art archive (PIC, CPIC, HEAD, ...). Rules: bijective palette with at
    least MIN_COLOURS colours, at least MIN_AREA pixels, agreement at least AGREE_MIN, and the
    pane origin PANE_ORIGIN only (radius 0). The radius-2 search is reported for information and
    is not a verdict input.
  * Prediction T9.5: plane-2 143 -> PIC block 2. Confirmed when every matched shot of 143 names
    block 2 and at least one matches; contradicted when a match names another block.
  * Pictures are counted as distinct by a SHA-256 of the pane crop under the match (the block's own
    pixels). Two shots showing one picture are ONE distinct picture, even when the rest of the
    screen differs. Full frames are counted separately (SHA-256 of the 320x200 frame). Both counts
    are reported; the verdict reads the picture count.
Check 2, screen class (imported from tools/por_observed_screen_class.py)
  * Every shot of the run is classified by classify_frame. The classifier has no full-screen
    class; its result for the full-screen shot is reported as it is.
  * PROPOSED class 'fullscreen-text' (not implemented in the other tool): ring (red rope in the
    top rows 1..6, at least FULL_RED_MIN pixels in a row), no party-panel divider (the red rope
    rows 129..134 stay below FULL_RED_MIN pixels in every row), black interior (EGA 0 share over
    rows 8..119, columns 8..311, at least FULL_BLACK_MIN), text ink in the interior (non-black,
    non-red share at least FULL_INK_MIN), and no picture match at the pane origin.
  * Validation: hand-read labels (the operator looked at each image) plus a scan of every other
    run folder under the runs root. Identical frames are counted once. The four labels are the
    same shots the thresholds were fitted to, so they are in-sample; the out-of-sample evidence is
    the negatives in the scan. Every positive is tagged with the status of its record (events.json):
    the positives found so far are all on records that failed as abnormal-stuck.
Check 3, text (imported from tools/por_ecl_menu_walk.py and the run's RAM dumps)
  * ECL2/20 is walked (spec-menus framing) and every decoded string is searched for the award
    fragments. The instructions around 'YOU HAVE STUMBLED INTO A TREASURE ROOM.' are listed.
  * All ECL archives in the install are walked for the award fragments (negative check).
  * The cell-3 RAM dump is searched for the award text, case-sensitively and case-insensitively,
    for each part of the award line, and for the ASCII digits of the number. Every RAM lookup is
    by its own key and refuses on a missing key (a missing key is never read as zero). The gate's
    own exact matches for the three cells are read from the text-gate JSON (read only).

What it does NOT claim
  * A match is a picture identity in one screenshot, not a load path of the game.
  * A class is what the screen shows about 2 s after the key. Labels are hypotheses.
  * The award text is not shown to be an ECL string or an engine string: the walk does not
    interpret the TREASURE opcode (0x27) and the number source is not established.
  * One run, three cells. Nothing here establishes a rule of the game. playable: false.

Outputs (OUT must sit under a folder named data, outside the install and every run folder)
  por_event_t97_check.json   schema openua.por-event-t97-check v1, deterministic
  por_event_t97_check.md     the same results as tables

Usage
  python tools/por_event_t97_check.py --install <POOLRAD folder> [--runs-root data/work/por-text]
      [--run ev-t97] [--gate data/work/por-text/gate-t97/text-gate.json] --out data/work/por-event-t97-check
  (the install folder may come from OPENUA_POR_INSTALL instead of --install)

Exit: 0 written; 2 named refusal (bad install, bad run folder, unsafe output, bad arguments).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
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
import por_observed_screen_class as S  # noqa: E402
import por_pic_decode as pp  # noqa: E402

SCHEMA = "openua.por-event-t97-check"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
PLAYABLE = False
LABEL = "hypothesis"
INSTALL_LABEL = "Pool of Radiance (POOLRAD)"
JSON_NAME = "por_event_t97_check.json"
MD_NAME = "por_event_t97_check.md"
ENV_INSTALL = "OPENUA_POR_INSTALL"
DEFAULT_RUNS_ROOT = REPO / "data" / "work" / "por-text"
DEFAULT_RUN = "ev-t97"
DEFAULT_GATE = "gate-t97/text-gate.json"
GEO_BLOCK = "GEO2.DAX/20"
ECL_NUMBER = 2
ECL_BLOCK = 20
PREDICTED_VALUE = 143
PREDICTED_BLOCK = 2
PREDICTION_SOURCE = "docs/por-setup-monster-picture-rule.md (T9.5)"

# Full-screen test (proposed class 'fullscreen-text'). Thresholds are fitted to the shots below.
FULL_RED_MIN = 40                       # red pixels in a row that make a rope
RING_ROWS = range(1, 7)                 # top rope of the full frame
DIVIDER_ROWS = range(129, 135)          # party-panel rope between the pane and the message box
INTERIOR_ROWS = range(8, 120)
INTERIOR_COLS = range(8, 312)
FULL_BLACK_MIN = 0.80                   # EGA 0 share of the interior
FULL_INK_MIN = 0.01                     # text ink share of the interior
BLACK, GREY_IDX, RED_A, RED_B = 0, 8, 4, 12

# Hand-read labels for the full-screen test. The operator looked at each image.
KNOWN_FULLSCREEN = [
    ("ev-t97", "shots/cell003-after.png", True),
    ("ev-reload2", "shots/cell005-after.png", True),
    ("ev-geo2-9", "shots/cell012-after.png", True),
    ("ev-t97", "shots/cell001-after.png", False),
]

# Award fragments (the award screen is mixed case in RAM; the ECL decode is upper case).
AWARD_FRAGMENTS = ["FOUND TREASURE", "EXPERIENCE", "RECEIVES", "PARTY HAS"]
AWARD_HIT_TOKENS = ("FOUND TREASURE", "EXPERIENCE", "RECEIVES")
AWARD_RAM = [b"the party has found", b"found treasure!", b"each character receives",
             b"receives 1173", b"experience points", b"press <enter>/<return> to continue"]
STUMBLED = "YOU HAVE STUMBLED INTO A TREASURE ROOM."
AWARD_TEXT = "THE PARTY HAS FOUND TREASURE!"
NUMBER_TEXT = "1173"
# The award line split at the number, as it reads on the screen (the screen wraps after 'RECEIVES 1173').
AWARD_PARTS = [("line 1", "THE PARTY HAS FOUND TREASURE!"), ("line 2 (before the number)", "EACH CHARACTER RECEIVES "),
               ("the number", NUMBER_TEXT), ("line 3", "EXPERIENCE POINTS.")]
FULL_AWARD_LINE = "THE PARTY HAS FOUND TREASURE! EACH CHARACTER RECEIVES 1173 EXPERIENCE POINTS."
RECEIVES_NUMBER = "RECEIVES 1173"
PICTURE_RAM_CELL = "cell003-after"

NOT_CLAIMED = [
    "No causal claim: a picture match is an identity in one screenshot, not a load path of the game.",
    "playable: false. Labels are hypotheses; one run, three cells.",
    "The award text's source is not established: the walk does not interpret the TREASURE opcode (0x27).",
]
NOT_ESTABLISHED = [
    "Which archive the game loads for event 143 (PIC1 or PIC2 hold identical block 2).",
    "Whether the full-screen award is drawn from ECL text, an engine string or a runtime format.",
    "Where the number 1173 is computed and whether it is a word variable (TREASURE operand 0x02:w1000 at instruction 418 is unexplained).",
    "Whether the full-screen test holds on screens other than abnormal-stuck records (every positive so far is one).",
    "Whether the full-screen award frame is the stuck screen itself or a later event screen reached by the keys.",
]


class Refusal(Exception):
    """A named refusal: bad input, bad argument, or unsafe output location."""


# ---------------------------------------------------------------------------
# Check 1: picture (origin only, the T9.4 rules)
# ---------------------------------------------------------------------------

def _brief_match(c: Optional[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    if c is None:
        return None
    keys = ("file", "block_id", "toc_index", "frame", "w", "h", "anchor", "agree", "identity",
            "sources", "targets", "bijective", "match")
    out = {k: c[k] for k in keys}
    out["area"] = c["w"] * c["h"]
    return out


def picture_digest(rows: List[bytes], cand: Dict[str, Any]) -> str:
    """SHA-256 (first 16 hex) of the pane crop under one match: the picture's own pixels."""
    bx, by = cand["anchor"]
    return hashlib.sha256(M.crop(rows, bx, by, cand["w"], cand["h"])).hexdigest()[:16]


def picture_rows(install: Path, run: Path, pics: Sequence[M.Pic]) -> List[Dict[str, Any]]:
    """BEFORE and AFTER shot of every record of the run, matched at the pane origin."""
    p2 = S.Plane2(str(install))
    rows: List[Dict[str, Any]] = []
    for rec in cw.load_run(run)["records"]:
        value = p2.value(rec["block"], int(rec["x"]), int(rec["y"]))
        for kind, key in (("before", "baseline"), ("after", "after")):
            png = cw._png_of(rec, key)
            if png is None:
                continue
            shot_rows, err = M.load_shot_rows(run, png)
            row: Dict[str, Any] = {"record": rec["index"], "status": rec.get("status"),
                                   "reason": rec.get("reason"), "kind": kind,
                                   "file": png["file"], "plane2": value,
                                   "cell": "%s (%d,%d)" % (rec["block"], rec["x"], rec["y"])}
            if shot_rows is None:
                row.update({"decode_error": err, "frame_sha": None, "picture_sha": None,
                            "origin_matches": 0, "matched_blocks": [],
                            "best": None,
                            "best_nonmatch": None, "radius_matches": None, "radius_best": None})
                rows.append(row)
                continue
            origin = M.search(shot_rows, pics, 0)
            matched = [c for c in origin if c["match"]]
            radius = M.search(shot_rows, pics, M.SEARCH_RADIUS)
            rmatched = [c for c in radius if c["match"]]
            # The picture itself: the pane crop under the best match. Two shots can show one picture
            # in different full frames (the rest of the screen differs), so pictures are counted by this.
            picture_sha = picture_digest(shot_rows, matched[0]) if matched else None
            row.update({
                "decode_error": None,
                "frame_sha": _frame_sha(shot_rows),
                "picture_sha": picture_sha,
                "origin_matches": len(matched),
                "matched_blocks": sorted({c["block_id"] for c in matched}),
                "best": _brief_match(matched[0]) if matched else None,
                "best_nonmatch": _brief_match(next((c for c in origin if not c["match"]), None)),
                "radius_matches": len(rmatched),
                "radius_best": _brief_match(rmatched[0]) if rmatched else None,
            })
            rows.append(row)
    return rows


def picture_verdict(rows: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Confirmed when every AFTER shot of plane-2 143 that matches at the origin matches block 2 only,
    and at least one does. Shots are counted as files; distinct frames are counted by SHA-256."""
    pred = [r for r in rows if r["plane2"] == PREDICTED_VALUE and r["kind"] == "after"]
    before = [r for r in rows if r["plane2"] == PREDICTED_VALUE and r["kind"] == "before"]
    matched = [r for r in pred if r["origin_matches"] > 0]
    blocks = sorted({b for r in matched for b in r["matched_blocks"]})
    pictures = sorted({r["picture_sha"] for r in matched if r["picture_sha"]})
    full_frames = sorted({r["frame_sha"] for r in matched if r["frame_sha"]})
    before_hits = sum(r["origin_matches"] for r in before)
    if not pred:
        verdict, why = "no-prediction-shot", "no AFTER shot of plane-2 %d in the run" % PREDICTED_VALUE
    elif not matched:
        verdict, why = "no-match", "no AFTER shot of plane-2 %d matched at the origin" % PREDICTED_VALUE
    elif blocks == [PREDICTED_BLOCK]:
        verdict = "confirmed"
        why = ("%d AFTER shot(s) of plane-2 %d match block %d at the origin and no other block. The matched "
               "pictures are %d distinct picture(s) (pane crops compared by digest), in %d distinct full frame(s). "
               "BEFORE shots of plane-2 %d match %d picture(s) at the origin." % (
                   len(matched), PREDICTED_VALUE, PREDICTED_BLOCK, len(pictures), len(full_frames),
                   PREDICTED_VALUE, before_hits))
    else:
        verdict = "contradicted" if PREDICTED_BLOCK not in blocks else "conflict"
        why = "matched blocks for plane-2 %d: %s" % (PREDICTED_VALUE, ", ".join(str(b) for b in blocks))
    return {"prediction": {"plane2": PREDICTED_VALUE, "block": PREDICTED_BLOCK, "source": PREDICTION_SOURCE},
            "verdict": verdict, "reason": why, "matched_blocks": blocks,
            "matched_shots": len(matched), "distinct_pictures": len(pictures), "picture_sha": pictures,
            "distinct_full_frames": len(full_frames), "frame_sha": full_frames,
            "before_origin_matches": before_hits,
            "scope": "one run, %d AFTER shot(s) of plane-2 %d (%s)" % (
                len(pred), PREDICTED_VALUE, "; ".join("record %d %s" % (r["record"], r["status"]) for r in pred))}


# ---------------------------------------------------------------------------
# Check 2: screen class and the proposed full-screen class
# ---------------------------------------------------------------------------

def _red_in_row(f: Sequence[Sequence[int]], y: int) -> int:
    return sum(1 for v in f[y] if v in (RED_A, RED_B))


def frame_features(f: Sequence[Sequence[int]]) -> Dict[str, Any]:
    ring = max(_red_in_row(f, y) for y in RING_ROWS)
    divider = max(_red_in_row(f, y) for y in DIVIDER_ROWS)
    interior = [f[y][x] for y in INTERIOR_ROWS for x in INTERIOR_COLS]
    n = float(len(interior))
    return {"ring_red_max": ring, "divider_red_max": divider,
            "interior_black": round(sum(1 for v in interior if v == BLACK) / n, 4),
            "interior_grey": round(sum(1 for v in interior if v == GREY_IDX) / n, 4),
            "interior_ink": round(sum(1 for v in interior if v not in (BLACK, RED_A, RED_B)) / n, 4)}


def fullscreen_test(feat: Dict[str, Any]) -> bool:
    """Features (a) to (d) of the proposed class. The picture test (e) is applied separately."""
    return (feat["ring_red_max"] >= FULL_RED_MIN and feat["divider_red_max"] < FULL_RED_MIN
            and feat["interior_black"] >= FULL_BLACK_MIN and feat["interior_ink"] >= FULL_INK_MIN)


def _fullscreen_reason(feat: Dict[str, Any]) -> str:
    if feat["ring_red_max"] < FULL_RED_MIN:
        return "no-top-rope"
    if feat["divider_red_max"] >= FULL_RED_MIN:
        return "party-panel-divider"
    if feat["interior_black"] < FULL_BLACK_MIN:
        return "not-black-ground"
    if feat["interior_ink"] < FULL_INK_MIN:
        return "no-text-ink"
    return "fullscreen-text"


def _frame_sha(f: Sequence[Sequence[int]]) -> str:
    return hashlib.sha256(b"".join(bytes(r) for r in f)).hexdigest()[:16]


def scan_runs(runs: Sequence[Path], refs: Dict[str, bytes], pics: Sequence[M.Pic],
              origin_check: bool) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
    """Every window shot of every run, classified. Identical frames are counted once."""
    shots: List[Dict[str, Any]] = []
    skipped: List[Dict[str, Any]] = []
    seen: Dict[str, Dict[str, Any]] = {}
    for run in runs:
        try:
            listing = S.run_shots(run)
        except (cw.Refusal, S.Refusal, OSError, KeyError, ValueError) as exc:
            skipped.append({"run": run.name, "reason": str(exc)})
            continue
        status_of = {r["index"]: r.get("status") for r in cw.load_run(run)["records"]}
        for sh in listing:
            f = S.decode_frame(sh["path"])
            name = "%s/%s" % (run.name, sh["file"])
            # The record the shot is named for: an events.json shot, or the OWNER record of an abnormal-*
            # file as run_shots assigns it (por_abnormal_shot_owner rule; attributed True). Not the first
            # abnormal record of the run (that rule is superseded, see docs/por-event-t97-check.md).
            rec_status = status_of.get(sh["index"]) if sh.get("index") is not None else None
            if f is None:
                shots.append({"run": run.name, "file": sh["file"], "kind": sh["kind"], "decodes": False,
                              "record_status": rec_status, "attributed": sh.get("attributed", False)})
                continue
            digest = _frame_sha(f)
            if digest in seen:
                seen[digest]["same_frame_as"].append(name)
                continue
            feat = frame_features(f)
            cls = S.classify_frame(f, refs)
            row = {"run": run.name, "file": sh["file"], "kind": sh["kind"], "decodes": True,
                   "frame_sha": digest, "features": feat, "reason": _fullscreen_reason(feat),
                   "classifier": cls["class"], "classifier_reason": cls["reason"],
                   "fullscreen": fullscreen_test(feat), "picture_origin_matches": None,
                   "record_status": rec_status, "attributed": sh.get("attributed", False),
                   "same_frame_as": []}
            if row["fullscreen"] and origin_check:
                row["picture_origin_matches"] = sum(1 for c in M.search(M.screen_rows(f), pics, 0) if c["match"])
                if row["picture_origin_matches"]:
                    row["fullscreen"] = False
                    row["reason"] = "picture-in-pane"
            seen[digest] = row
            shots.append(row)
    return shots, skipped


def class_verdict(shots: List[Dict[str, Any]], known: List[Dict[str, Any]]) -> Dict[str, Any]:
    decoded = [s for s in shots if s["decodes"]]
    positives = [s for s in decoded if s["fullscreen"]]
    counts = Counter(s["reason"] for s in decoded)
    known_ok = sum(1 for k in known if k["got"] == k["expect"])
    known_true = {(k["run"], k["file"]) for k in known if k["expect"]}

    def is_known(s: Dict[str, Any]) -> bool:
        names = [(s["run"], s["file"])] + [tuple(n.split("/", 1)) for n in s["same_frame_as"]]
        return any(n in known_true for n in names)

    fp = [s for s in positives if not is_known(s)]
    fn = [k for k in known if k["expect"] and not k["got"]]
    failed = [s for s in positives if str(s.get("record_status") or "").startswith("failed")]
    return {"unique_frames": len(decoded), "undecodable": sum(1 for s in shots if not s["decodes"]),
            "fullscreen_positives": [{"run": s["run"], "file": s["file"], "kind": s["kind"],
                                      "record_status": s.get("record_status"), "attributed": s.get("attributed"),
                                      "same_frame_as": s["same_frame_as"]} for s in positives],
            "fullscreen_files": len(positives) + sum(len(s["same_frame_as"]) for s in positives),
            "fullscreen_distinct_frames": len(positives),
            "fullscreen_distinct_on_failed_records": len(failed),
            "fullscreen_distinct_on_ok_records": len(positives) - len(failed),
            "reason_counts": dict(sorted(counts.items())),
            "known_correct": known_ok, "known_total": len(known),
            "known": known,
            "false_positives_outside_known": len(fp), "missed_known": len(fn),
            "classifier_on_positives": dict(Counter(s["classifier"] for s in positives))}


def class_block(install: Path, runs_root: Path, run: Path, scan: Sequence[Path],
                pics: Sequence[M.Pic]) -> Dict[str, Any]:
    refs, ref_meta = S.build_refs(runs_root)
    target_rows = S.run_shots(run)
    status_of = {r["index"]: r.get("status") for r in cw.load_run(run)["records"]}
    target = []
    for sh in target_rows:
        rec_status = status_of.get(sh["index"]) if sh.get("index") is not None else None
        f = S.decode_frame(sh["path"])
        if f is None:
            target.append({"kind": sh["kind"], "file": sh["file"], "class": None, "record_status": rec_status})
            continue
        feat = frame_features(f)
        cls = S.classify_frame(f, refs)
        target.append({"kind": sh["kind"], "file": sh["file"], "class": cls["class"],
                       "classifier_reason": cls["reason"], "bar": cls["bar"],
                       "message_ink": cls["message_ink"], "features": feat,
                       "reason": _fullscreen_reason(feat), "record_status": rec_status})
    shots, skipped = scan_runs(scan, refs, pics, origin_check=True)
    known = []
    for run_name, rel, expect in KNOWN_FULLSCREEN:
        path = runs_root / run_name / rel
        f = S.decode_frame(path) if path.is_file() else None
        if f is None:
            raise Refusal("known full-screen shot %s/%s is missing or does not decode" % (run_name, rel))
        feat = frame_features(f)
        got = fullscreen_test(feat)
        if got:
            got = sum(1 for c in M.search(M.screen_rows(f), pics, 0) if c["match"]) == 0
        known.append({"run": run_name, "file": rel, "expect": expect, "got": got,
                      "reason": _fullscreen_reason(feat), "hand_read": True})
    verdict = class_verdict(shots, known)
    return {"reference_shots": ref_meta, "target": target, "scan": verdict, "shots": shots,
            "scan_runs": sorted(r.name for r in scan), "skipped_runs": skipped,
            "thresholds": {"full_red_min": FULL_RED_MIN, "ring_rows": [RING_ROWS.start, RING_ROWS.stop - 1],
                           "divider_rows": [DIVIDER_ROWS.start, DIVIDER_ROWS.stop - 1],
                           "interior_rows": [INTERIOR_ROWS.start, INTERIOR_ROWS.stop - 1],
                           "interior_cols": [INTERIOR_COLS.start, INTERIOR_COLS.stop - 1],
                           "full_black_min": FULL_BLACK_MIN, "full_ink_min": FULL_INK_MIN}}


# ---------------------------------------------------------------------------
# Check 3: text (walk, all archives, RAM, gate)
# ---------------------------------------------------------------------------

def _op_tokens(inst: Dict[str, Any]) -> str:
    return P.insn_tok(inst)


def walk_strings(insts: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    out = []
    for k, i in enumerate(insts):
        for o in i["operands"] + i["count_operands"]:
            if o["code"] == "0x80" and o.get("candidate_status") == "candidate":
                out.append({"insn_index": k, "offset": i["offset"], "mnemonic": i["mnemonic"],
                            "text": o.get("candidate_text") or ""})
    return out


def ecl2_text(source: bytes, source_name: str) -> Dict[str, Any]:
    res = W.run(source, source_name, ECL_BLOCK, None, expect=[])
    insts = res["spec_menus"]["instructions"]
    strings = walk_strings(insts)
    hits = [s for s in strings if any(f in s["text"].upper() for f in AWARD_FRAGMENTS)]  # wider net, ECL2/20 only
    stumbled = next((s for s in strings if s["text"] == STUMBLED), None)
    window: List[Dict[str, Any]] = []
    if stumbled is not None:
        k = stumbled["insn_index"]
        for j in range(max(0, k - 6), min(len(insts), k + 5)):
            i = insts[j]
            window.append({"insn_index": j, "offset": i["offset"], "mnemonic": i["mnemonic"],
                           "tokens": _op_tokens(i), "anchor": j == k})
    stop = res["spec_menus"].get("stop") or {}
    return {"block": "%s/%d" % (source_name, ECL_BLOCK), "walk_stop": stop.get("kind"),
            "walk_stop_offset": stop.get("offset"),
            "walk_unwalked_bytes": (stop.get("distance") or {}).get("unwalked_bytes"),
            "block_length": (stop.get("distance") or {}).get("block_length"),
            "instructions": len(insts), "strings": len(strings),
            "award_fragment_hits": hits, "stumbled": stumbled, "window": window,
            "treasure_opcodes": [{"insn_index": k, "offset": i["offset"], "tokens": _op_tokens(i)}
                                 for k, i in enumerate(insts) if i["mnemonic"] == "TREASURE"]}


def all_archives_scan(install: Path) -> Dict[str, Any]:
    per: List[Dict[str, Any]] = []
    total_blocks = 0
    failed = 0
    hits: List[Dict[str, Any]] = []
    for path in sorted(install.glob("ECL*.DAX")):
        src = path.read_bytes()
        entries, _ = E.parse_dax(src)
        walked = 0
        for e in entries:
            total_blocks += 1
            try:
                res = W.run(src, path.name, e.block_id, None, expect=[])
            except Exception:  # a block the walk cannot read is counted, not hidden
                failed += 1
                continue
            walked += 1
            for s in walk_strings(res["spec_menus"]["instructions"]):
                if any(f in s["text"].upper() for f in AWARD_HIT_TOKENS):
                    hits.append({"archive": path.name, "block_id": e.block_id, "text": s["text"][:90]})
        per.append({"archive": path.name, "blocks": len(entries), "walked": walked})
    return {"archives": per, "blocks": total_blocks, "blocks_unwalkable": failed,
            "award_hits": hits}


def _find(data: bytes, text: str) -> Dict[str, Any]:
    pat = re.escape(text.encode("ascii"))
    cs = [m.start() for m in re.finditer(pat, data)]
    ci = [m.start() for m in re.finditer(pat, data, re.I)]
    return {"case_sensitive": len(cs), "case_insensitive": len(ci), "first_offsets": ci[:4],
            "first_offsets_cs": cs[:4]}


def ram_search(data: bytes) -> Dict[str, Any]:
    """Every searched text, keyed by its own text (the key a verdict looks up)."""
    keys = [p.decode("ascii") for p in AWARD_RAM] + [NUMBER_TEXT, RECEIVES_NUMBER, STUMBLED, AWARD_TEXT,
                                                     FULL_AWARD_LINE]
    return {k: _find(data, k) for k in keys}


def _ram_count(search: Dict[str, Any], text: str, field: str) -> int:
    """One count from the RAM search, by its exact key. A missing key refuses; it is never read as 0."""
    if text not in search:
        raise Refusal("RAM search has no entry for %r (refusing rather than reading it as zero)" % text)
    return int(search[text][field])


def award_parts_of(data: bytes) -> List[Dict[str, Any]]:
    out = []
    for label, text in AWARD_PARTS:
        f = _find(data, text)
        out.append({"label": label, "text": text, "case_sensitive": f["case_sensitive"],
                    "case_insensitive": f["case_insensitive"], "first_offsets_ci": f["first_offsets"]})
    return out


def _ctrl_view(seg: bytes) -> str:
    return "".join(chr(b) if 32 <= b < 127 else "<%02X>" % b for b in seg)


def award_context(data: bytes) -> List[Dict[str, Any]]:
    out = []
    for m in re.finditer(rb"the party has found", data, re.I):
        seg = data[m.start():m.start() + 160]
        out.append({"offset": m.start(), "view": _ctrl_view(seg)[:160]})
    return out[:3]


def text_block(install: Path, run: Path, gate: Optional[Path]) -> Dict[str, Any]:
    src = P.resolve_source(None, str(install), ECL_NUMBER)
    walk = ecl2_text(src.read_bytes(), src.name)
    scan = all_archives_scan(install)
    events = cw.load_run(run)["records"]
    cell3 = next((r for r in events if r["index"] == 3), None)
    ram_rec = {}
    if cell3 is not None and cell3.get("after") and cell3["after"].get("ram"):
        ram_path = run / cell3["after"]["ram"]["file"]
        data = ram_path.read_bytes()
        ram_rec = {"file": cell3["after"]["ram"]["file"], "bytes": len(data),
                   "search": ram_search(data), "award_context": award_context(data),
                   "award_parts": award_parts_of(data)}
    gate_cells: List[Dict[str, Any]] = []
    gate_sha = None
    if gate is not None and gate.is_file():
        gate_sha = hashlib.sha256(gate.read_bytes()).hexdigest()
        g = json.loads(gate.read_text(encoding="utf-8"))
        for c in g.get("cells", []):
            gate_cells.append({"cell": c.get("cell"), "status": c.get("status"),
                               "gate_eligible": c.get("gate_eligible"), "x": c.get("x"), "y": c.get("y"),
                               "exact_matches": [{"text": m["text"], "match": m["match"],
                                                  "overlap": m["overlap"]} for m in c.get("exact_matches", [])],
                               "new_text_strings": c.get("new_text_strings", [])})
    return {"ecl2_20": walk, "all_archives": scan, "ram": ram_rec, "gate": {"sha256": gate_sha, "cells": gate_cells}}


def text_verdict(tb: Dict[str, Any]) -> Dict[str, Any]:
    walk = tb["ecl2_20"]
    award_in_walk = [h for h in walk["award_fragment_hits"] if "FOUND" in h["text"].upper()
                     or "EXPERIENCE" in h["text"].upper()]
    award_any = [h for h in tb["all_archives"]["award_hits"]
                 if "FOUND" in h["text"].upper() or "EXPERIENCE" in h["text"].upper()]
    ram = tb.get("ram") or {}
    search = ram.get("search") or {}
    if not search:
        raise Refusal("cell 3 has no AFTER RAM dump in events.json; the text check cannot run")
    stumbled_cs = _ram_count(search, STUMBLED, "case_sensitive")
    award_cs = _ram_count(search, AWARD_TEXT, "case_sensitive")
    award_ci = _ram_count(search, AWARD_TEXT, "case_insensitive")
    line_ci = _ram_count(search, FULL_AWARD_LINE, "case_insensitive")
    number_ci = _ram_count(search, NUMBER_TEXT, "case_insensitive")
    recv_num_ci = _ram_count(search, RECEIVES_NUMBER, "case_insensitive")
    parts = ram.get("award_parts", [])
    n_blocks = tb["all_archives"]["blocks"]
    if award_in_walk:
        verdict = "ecl-string-present"
        reason = "the walk holds an award-like string; compare it with the RAM copy"
    else:
        verdict = "no-ecl-string-for-award"
        reason = ("no decoded ECL string holds the award line (not in ECL2/20, nor in any of the %d ECL blocks "
                  "walked): the gate matches only decoded ECL strings, so it has nothing to compare it with. In RAM "
                  "line 1 is mixed case (case-insensitive %d, case-sensitive %d). The whole line with the number "
                  "occurs %d times, so it is never one contiguous span. The digits follow 'RECEIVES ' (case-insensitive "
                  "'RECEIVES 1173' %d) and 'EXPERIENCE POINTS.' is not in that span." % (
                      n_blocks, award_ci, award_cs, line_ci, recv_num_ci))
    return {
        "stumbled_in_walk": walk["stumbled"] is not None,
        "stumbled_in_ram_case_sensitive": stumbled_cs,
        "award_text_in_ecl2_20_walk": len(award_in_walk),
        "award_text_in_any_archive_walk": len(award_any),
        "award_text_exact_in_ram": award_cs,
        "award_text_case_insensitive_in_ram": award_ci,
        "full_line_case_insensitive_in_ram": line_ci,
        "number_case_insensitive_in_ram": number_ci,
        "receives_number_case_insensitive_in_ram": recv_num_ci,
        "award_parts": parts,
        "verdict": verdict,
        "reason": reason,
    }


# ---------------------------------------------------------------------------
# Build and output
# ---------------------------------------------------------------------------

def _rel(path: Path, base: Path) -> str:
    try:
        return path.relative_to(base).as_posix()
    except ValueError:
        return path.name


def build(install: Path, runs_root: Path, run: Path, scan: Sequence[Path], gate: Optional[Path]) -> Dict[str, Any]:
    if not run.is_dir() or not (run / "events.json").is_file():
        raise Refusal("run folder %s has no events.json" % run.name)
    pics, archives = M.load_blocks(install)
    pic_rows = picture_rows(install, run, pics)
    pic_v = picture_verdict(pic_rows)
    cls = class_block(install, runs_root, run, scan, pics)
    text = text_block(install, run, gate)
    text_v = text_verdict(text)
    events_sha = hashlib.sha256((run / "events.json").read_bytes()).hexdigest()
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
        "playable": PLAYABLE, "label": LABEL, "install": INSTALL_LABEL,
        "run": run.name, "run_events_sha256": events_sha,
        "gate_sha256": text["gate"]["sha256"],
        "checks": {
            "picture": {"label": "hypothesis", "rows": pic_rows, "verdict": pic_v,
                        "archives_decoded": sum(1 for a in archives if a.get("status") == "decoded"),
                        "frames": len(pics), "rule": {"min_colours": M.MIN_COLOURS, "min_area": M.MIN_AREA,
                                                      "agree_min": M.AGREE_MIN, "origin": list(M.PANE_ORIGIN)}},
            "screen_class": dict(cls, label="hypothesis", proposed_class="fullscreen-text"),
            "text": {"label": "hypothesis", "verdict": text_v, "detail": text},
        },
        "not_claimed": NOT_CLAIMED, "not_established": NOT_ESTABLISHED,
        "limits": [
            "One run (ev-t97), three cells; cell 1 and cell 3 are failed (abnormal-stuck), cell 2 is ok.",
            "Picture for 143: the two AFTER shots show one distinct picture (the pane crops are identical; cell 1 is abnormal-stuck, cell 2 is ok). The full frames differ outside the picture, so they are two frames and one identity.",
            "The full-screen test is fitted to the four labelled shots (the award frame in three run folders, which is one distinct frame, and one party-screen negative). Those labels are in-sample; the out-of-sample evidence is the negatives in the other run folders.",
            "The only full-screen award frame found sits on records that failed as abnormal-stuck, so 'fullscreen-text' is not separated from a stuck screen by this run.",
            "The picture rule is the T9.4 rule at the origin only; the radius-2 search is reported, not used.",
            "The ECL2/20 walk stops at a truncated operand with a few bytes unread at the end of the block; the award-absence claim covers the walked bytes.",
            "The gate JSON is read as it is; its cell 3 is excluded (failed), so it does not count toward the gate.",
        ],
    }


def _cell(text: Any) -> str:
    return str(text if text is not None else "-").replace("|", "\\|").replace("\n", " ")


def render_md(doc: Dict[str, Any]) -> str:
    c = doc["checks"]
    pic = c["picture"]
    pv = pic["verdict"]
    cls = c["screen_class"]
    sc = cls["scan"]
    txt = c["text"]
    tv = txt["verdict"]
    td = txt["detail"]
    e2 = td["ecl2_20"]
    aa = td["all_archives"]
    ram = td["ram"]
    stumbled = e2.get("stumbled") or {}
    anchor_mn = next((w["mnemonic"] for w in e2["window"] if w["anchor"]), "-")
    near_treasure = "none"
    if e2["treasure_opcodes"] and stumbled:
        near = min(e2["treasure_opcodes"], key=lambda t: abs(t["insn_index"] - stumbled["insn_index"]))
        near_treasure = str(near["insn_index"])
    L: List[str] = [
        "# Event t97 check (T9.8)", "",
        "Status: HYPOTHESIS. `playable: false`. Run `%s`, three cells of GEO2.DAX/20 (one run). "
        "Tool: `tools/por_event_t97_check.py`. Output under `data/` (git-ignored); copyrighted game "
        "text is in the output, so keep it local." % doc["run"], "",
        "## 1. Picture (T9.5 prediction 143 -> PIC block 2)", "",
        "Verdict: **%s**. %s" % (pv["verdict"], pv["reason"]), "",
    ]
    if pv["matched_shots"]:
        same_note = ("Files that show the same picture are ONE identity, not independent validations: they "
                     "differ only outside the picture." if pv["distinct_pictures"] < pv["matched_shots"]
                     else "Each matched file shows a different picture.")
        L += ["Distinct pictures: **%d** (pane crop under the match, compared by digest). Distinct full frames: "
              "**%d**. Matched AFTER files: %d. %s" % (pv["distinct_pictures"], pv["distinct_full_frames"],
                                                      pv["matched_shots"], same_note), ""]
    L += ["| record | status | kind | cell | plane-2 | file | origin matches | matched blocks | best block | toc | frame | agree | identity | colours | area | picture sha | full frame sha | radius-2 matches |",
          "| ---: | --- | --- | --- | ---: | --- | ---: | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- | --- | ---: |"]
    for r in pic["rows"]:
        b = r["best"]
        L.append("| %d | %s | %s | %s | %d | %s | %d | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["record"], _cell(r["status"]), r["kind"], _cell(r["cell"]), r["plane2"], _cell(r["file"]),
            r["origin_matches"], _cell(", ".join(str(x) for x in r["matched_blocks"]) or "-"),
            _cell(b and b["block_id"]), _cell(b and b["toc_index"]), _cell(b and b["frame"]),
            _cell(b and b["agree"]), _cell(b and b["identity"]), _cell(b and b["sources"]),
            _cell(b and b["area"]), _cell(r["picture_sha"] or "-"), _cell((r["frame_sha"] or "-")[:12]),
            _cell(r["radius_matches"])))
    L += ["", "Scope: %s. The prediction is checked against block 2 only; PIC1 and PIC2 both hold block 2 "
          "(toc 3 and 4), so one match names two archive entries of one block." % pv["scope"], "",
          "## 2. Screen class", "",
          "The classifier has no full-screen class. Cell 3 (AFTER) is classified as **%s** (reason `%s`, "
          "bar %s, message ink %s): the PRESS prompt bar is the only cue, so the award screen is "
          "counted as a message." % (
              next((t["class"] for t in cls["target"] if t["kind"] == "after" and t["file"] == "shots/cell003-after.png"), "-"),
              next((t["classifier_reason"] for t in cls["target"] if t["file"] == "shots/cell003-after.png"), "-"),
              next((t["bar"] for t in cls["target"] if t["file"] == "shots/cell003-after.png"), "-"),
              next((t["message_ink"] for t in cls["target"] if t["file"] == "shots/cell003-after.png"), "-")), "",
          "Proposed class **fullscreen-text** (not implemented in `tools/por_observed_screen_class.py`): "
          "a red top rope (rows 1-6), no party-panel divider (rows 129-134 hold fewer than %d red pixels in "
          "every row), a black interior (EGA 0 share at least %.2f over rows 8-119, columns 8-311), text ink in "
          "the interior (at least %.2f), and no picture match at the pane origin." % (
              FULL_RED_MIN, FULL_BLACK_MIN, FULL_INK_MIN), "",
          "Validation: %d of %d hand-read labels correct, but the thresholds were fitted to those same shots "
          "(in-sample). %d unique frames scanned in %d run folders (identical frames counted once)." % (
              sc["known_correct"], sc["known_total"], sc["unique_frames"], len(cls["scan_runs"])), "",
          "**The passing files are one distinct frame.** The test passes %d distinct frame(s), which occur in %d "
          "files across %d run folders. Those %d files are one frame, not %d independent validations. "
          "Of the distinct positives, %d sit on records that failed as abnormal-stuck and %d on records that were ok." % (
              sc["fullscreen_distinct_frames"], sc["fullscreen_files"],
              len({p["run"] for p in sc["fullscreen_positives"]} | {f.split("/")[0] for p in sc["fullscreen_positives"] for f in p["same_frame_as"]}),
              sc["fullscreen_files"], sc["fullscreen_files"],
              sc["fullscreen_distinct_on_failed_records"], sc["fullscreen_distinct_on_ok_records"]), "",
          "Out-of-sample negatives: false positives outside the hand-read set: %d. Labelled positives missed: %d. "
          "Reason counts: %s." % (sc["false_positives_outside_known"], sc["missed_known"],
                                 ", ".join("%s %d" % (k, v) for k, v in sc["reason_counts"].items())), "",
          "| run | file | kind | record status | attributed | same frame as | test |",
          "| --- | --- | --- | --- | --- | --- | --- |"]
    for p in sc["fullscreen_positives"]:
        same = p["same_frame_as"]
        shown = ", ".join(same[:3]) + (" and %d more" % (len(same) - 3) if len(same) > 3 else "")
        L.append("| %s | %s | %s | %s | %s | %d files: %s | pass |" % (
            p["run"], _cell(p["file"]), p["kind"], _cell(p["record_status"]),
            "yes (owner record)" if p["attributed"] else "no", len(same), _cell(shown or "-")))
    L += ["", "The abnormal-* files are not named by events.json: `run_shots` attributes them to their owner record "
              "(the chain whose start shot they match by bytes, else by mtime, per `por_abnormal_shot_owner`), so "
              "their status column is that owner record's status.", "",
          "Classifier on the passing shots: %s." % (", ".join(
              "%s %d" % (k, v) for k, v in sorted(sc["classifier_on_positives"].items())) or "none"), "",
          "## 3. Text (cell 3: why the gate sees STUMBLED but not line 1)", "",
          "Verdict: **%s**. %s" % (tv["verdict"], tv["reason"]), "",
          "ECL2/20 walk (`%s`, %d instructions, %d candidate strings; walk stop `%s` at offset %s, %s of %s bytes "
          "unread): `%s` is at instruction %d (offset %d). Instructions around it:" % (
              e2["block"], e2["instructions"], e2["strings"], e2.get("walk_stop"), e2.get("walk_stop_offset"),
              e2.get("walk_unwalked_bytes"), e2.get("block_length"), STUMBLED,
              stumbled.get("insn_index", -1), stumbled.get("offset", -1)), "",
          "| insn | offset | mnemonic | tokens | anchor |", "| ---: | ---: | --- | --- | --- |"]
    for w in e2["window"]:
        L.append("| %d | %d | %s | %s | %s |" % (w["insn_index"], w["offset"], w["mnemonic"],
                                               _cell(w["tokens"]), "yes" if w["anchor"] else ""))
    L += ["", "Award fragments in ECL2/20 walk: %d. In any ECL archive walk: %d. Blocks walked across all "
              "ECL archives: %d of %d (unreadable: %d)." % (
                  tv["award_text_in_ecl2_20_walk"], tv["award_text_in_any_archive_walk"],
                  aa["blocks"] - aa["blocks_unwalkable"], aa["blocks"], aa["blocks_unwalkable"]), "",
          "TREASURE opcodes in ECL2/20: %s." % (", ".join("%d (%s)" % (t["insn_index"], t["tokens"])
                                                          for t in e2["treasure_opcodes"]) or "none"), "",
          "RAM (cell 3 AFTER, %s, %s bytes):" % (ram.get("file", "-"), ram.get("bytes", "-")), "",
          "| search | case-sensitive | case-insensitive | first offsets (ci) |", "| --- | ---: | ---: | --- |"]
    for k, v in ram.get("search", {}).items():
        L.append("| %s | %d | %d | %s |" % (_cell(k), v["case_sensitive"], v["case_insensitive"],
                                           _cell(", ".join(str(o) for o in v["first_offsets"]) or "-")))
    L += ["", "Award line split at the number (RAM, control bytes not shown):", "",
          "| part | text | case-sensitive | case-insensitive | first offsets (ci) |", "| --- | --- | ---: | ---: | --- |"]
    for p in ram.get("award_parts", []):
        L.append("| %s | %s | %d | %d | %s |" % (_cell(p["label"]), _cell(p["text"]), p["case_sensitive"],
                                                 p["case_insensitive"],
                                                 _cell(", ".join(str(o) for o in p["first_offsets_ci"]) or "-")))
    L += ["", "Award context in RAM (control bytes shown as `<NN>`):", ""]
    for ctx in ram.get("award_context", []):
        L.append("- offset %d: `%s`" % (ctx["offset"], ctx["view"]))
    L += ["", "Why the gate sees STUMBLED but not line 1:", "",
          "- STUMBLED is a decoded ECL2/20 string (instruction %d, operand of %s). The RAM holds it exactly "
          "once (case-sensitive %d). The gate matches changed RAM against decoded ECL strings of the mapped block, "
          "so it has an exact candidate here. Cell 3 is failed, so the gate does not count it." % (
              stumbled.get("insn_index", -1), anchor_mn, tv["stumbled_in_ram_case_sensitive"]),
          "- Line 1 (`%s`) is not a decoded string of ECL2/20 or of any other walked ECL block, so the gate has no "
          "candidate for it. Its RAM copy is mixed case with control bytes (case-insensitive %d, case-sensitive %d)." % (
              AWARD_TEXT, tv["award_text_case_insensitive_in_ram"], tv["award_text_exact_in_ram"]),
          "- The number: the digits follow `RECEIVES ` (`RECEIVES 1173` case-insensitive %d) and `EXPERIENCE POINTS.` "
          "is elsewhere; the full line with the number occurs %d times. The number is runtime text, not an ECL "
          "literal as the walk prints it. The nearest TREASURE opcode (instruction %s) is the candidate source; how "
          "it forms 1173 is not established." % (
              tv["receives_number_case_insensitive_in_ram"], tv["full_line_case_insensitive_in_ram"], near_treasure), "",
          "Gate (`text-gate.json`, read only):", "",
          "| cell | status | gate-eligible | exact matches |", "| --- | --- | --- | --- |"]
    for g in td["gate"]["cells"]:
        L.append("| %s | %s | %s | %s |" % (_cell(g["cell"]), _cell(g["status"]), _cell(g["gate_eligible"]),
                                            _cell("; ".join("%s (%s, %d)" % (m["text"], m["match"], m["overlap"])
                                                            for m in g["exact_matches"]) or "-")))
    L += ["", "## Limits", ""]
    L += ["- %s" % x for x in doc["limits"]]
    L += ["", "## Not claimed", ""] + ["- %s" % x for x in doc["not_claimed"]]
    L += ["", "## Not established", ""] + ["- %s" % x for x in doc["not_established"]]
    return "\n".join(L) + "\n"


def check_out(out: Path, install: Path, runs: Sequence[Path]) -> Path:
    dst = out.resolve()
    if "data" not in [p.name for p in dst.parents] and dst.name != "data":
        raise Refusal("--out must sit under a folder named data (git-ignored): %s" % out)
    for other in [install.resolve()] + [r.resolve() for r in runs]:
        if dst == other or other in dst.parents:
            raise Refusal("--out must not be inside the install or a run folder")
    return dst


def resolve_install(arg: Optional[str]) -> Path:
    raw = arg or os.environ.get(ENV_INSTALL)
    if not raw:
        raise Refusal("no install folder: pass --install or set %s" % ENV_INSTALL)
    p = Path(raw)
    if not p.is_dir():
        raise Refusal("the install folder is not a folder")
    return p


def _from_root(text: str) -> Path:
    p = Path(text)
    return p if p.is_absolute() else REPO / p


def main(argv: Optional[Sequence[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance event t97 live check (T9.8).")
    ap.add_argument("--install", help="PoR POOLRAD folder (read only); or set %s" % ENV_INSTALL)
    ap.add_argument("--runs-root", default=str(DEFAULT_RUNS_ROOT), help="folder of event-probe run folders")
    ap.add_argument("--run", default=DEFAULT_RUN, help="the live run folder (default %s)" % DEFAULT_RUN)
    ap.add_argument("--gate", default=None, help="text-gate JSON (default <runs-root>/%s)" % DEFAULT_GATE)
    ap.add_argument("--out", required=True, help="output folder (under data/)")
    args = ap.parse_args(argv)
    try:
        install = resolve_install(args.install)
        runs_root = _from_root(args.runs_root)
        run = runs_root / args.run
        gate = _from_root(args.gate) if args.gate else runs_root / DEFAULT_GATE
        scan = sorted(p for p in runs_root.iterdir() if (p / "events.json").is_file()) if runs_root.is_dir() else []
        if not scan:
            raise Refusal("no event-probe run folder (events.json) under the runs root")
        out = check_out(_from_root(args.out), install, scan)
        doc = build(install, runs_root, run, scan, gate)
    except (Refusal, E.EclError, cw.Refusal, pp.Refusal, S.Refusal, M.Refusal) as exc:
        print("por_event_t97_check: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    print("wrote %s and %s (picture %s, screen class %s, text %s, playable=false)" % (
        JSON_NAME, MD_NAME, doc["checks"]["picture"]["verdict"]["verdict"],
        "fullscreen positives %d" % len(doc["checks"]["screen_class"]["scan"]["fullscreen_positives"]),
        doc["checks"]["text"]["verdict"]["verdict"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
