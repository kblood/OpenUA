#!/usr/bin/env python3
"""Pool of Radiance SETUP_MONSTER picture rule (T9.5): read-only, HYPOTHESIS, playable: false.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.

Rule R (pre-registered task T9.5). Written here, and in docs/por-setup-monster-picture-rule.md,
BEFORE the first run; not changed afterwards:

  For each live-observed event with a SETUP_MONSTER in its 15-instruction pre-window, the FIRST
  operand of the nearest preceding SETUP_MONSTER equals the PIC block id matched from the
  screenshots.
  Unit = event (plane-2 value) with a matched PIC-family block (PIC1/PIC2 identical blocks count
  as one; HEAD-family matches are out of scope for R).
  Chance baseline = for each event, the probability that a random block id drawn uniformly from
  the set of distinct SETUP_MONSTER first-operand values seen anywhere in the ECL2/20 walk equals
  the matched block; the expected number of equal events is the sum over scored events.
  SUPPORTED if at least 6 events are scored, at least 5/6 (>= 83 percent) are equal AND observed
  equals at least 3x the chance expectation.
  CONTRADICTED if at least 6 scored and fewer than 50 percent equal.
  Otherwise INCONCLUSIVE (including fewer than 6 scored events: the count is stated).

Decisions that follow from the wording (fixed before the run, same text in the doc):
  - The matched block is taken from the picture-match JSON (T9.4, por_event_picture_match.json).
    No image is re-matched here.
  - A event is a unit only when every matched frame of its plane-2 value is PIC family and all
    of them name ONE block id. A plane-2 value whose shots name two PIC block ids (conflict, 130)
    is not a unit and is listed. HEAD matches are out of scope for R and are listed.
  - "Live-observed" means the picture-match row has status ok (shots were measured).
  - The 15-instruction pre-window is the one of por_event_prelude_compare (P.BEFORE): the 15
    instructions before the event string in the linear spec-menus walk of ECL2/20 (block 20).
  - The "first operand" is the decoder token of operand 1: a literal (#n) or a word reference
    (wNNNN). A word reference is never equal to a block id.
  - The chance set is every distinct first-operand token (literal and word reference) seen in
    the walk's SETUP_MONSTER instructions; K is its size. A sensitivity value with the literal
    tokens only is also reported; it does not change the verdict.
  - Predictions are listed only for events whose matched picture status is not measured (no live
    shot). They are predictions for a later live check, not results.

Inputs: an install folder with ``ECL<n>.DAX`` (``--install``, or ``OPENUA_POR_INSTALL``) or an
explicit ``--dax``, read only; and the picture-match JSON (``--match-json``, schema
``openua.por-event-picture-match`` v1). Outputs go to ``--out`` (under ``data/`` when inside the
repository) as ``por_setup_monster_picture_rule.json`` (schema
``openua.por-setup-monster-picture-rule`` v1) and ``por_setup_monster_picture_rule.md``. No
timestamps, no absolute paths.

Usage:
  python tools/por_setup_monster_picture_rule.py --install "PATH/TO/POOLRAD" --ecl 2 --block 20 \\
      --match-json data/work/por-event-picture-match/por_event_picture_match.json \\
      --out data/work/por-setup-monster-picture-rule

Exit: 0 written; 2 named refusal (bad container, bad block, mismatched match JSON, unsafe
output, bad arguments).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Any, Optional

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import por_ecl as E  # noqa: E402
import por_ecl_menu_walk as W  # noqa: E402
import por_event_prelude_compare as P  # noqa: E402

SCHEMA = "openua.por-setup-monster-picture-rule"
SCHEMA_VERSION = 1
MATCH_SCHEMA = "openua.por-event-picture-match"
HYPOTHESIS_ID = "R"
STATUS = "hypothesis"
JSON_NAME = "por_setup_monster_picture_rule.json"
MD_NAME = "por_setup_monster_picture_rule.md"
SETUP = "SETUP_MONSTER"
PRE = P.BEFORE
MIN_SCORED = 6
SUPPORT_NUM, SUPPORT_DEN = 5, 6
CONTRA_FRAC = 0.5
CHANCE_FACTOR = 3

RULE_TEXT = (
    "For each live-observed event with a SETUP_MONSTER in its 15-instruction pre-window, the FIRST "
    "operand of the nearest preceding SETUP_MONSTER equals the PIC block id matched from the "
    "screenshots. Unit = event (plane-2 value) with a matched PIC-family block (PIC1/PIC2 identical "
    "blocks count as one; HEAD-family matches are out of scope for R). Chance baseline = for each "
    "event, the probability that a random block id drawn uniformly from the set of distinct "
    "SETUP_MONSTER first-operand values seen anywhere in the ECL2/20 walk equals the matched block "
    "(expected equal events = sum). SUPPORTED if at least 6 events are scored, at least 5/6 "
    "(>= 83 percent) are equal AND observed equals at least 3x the chance expectation. "
    "CONTRADICTED if at least 6 scored and fewer than 50 percent equal. Otherwise INCONCLUSIVE "
    "(including fewer than 6 scored events: the count is stated)."
)

NOT_CLAIMED = [
    "no cause: a SETUP_MONSTER operand naming a picture is a correlation on one walk, not a load path",
    "no opcode semantics: SETUP_MONSTER is the decoder's label, its operands are not named here",
    "no prediction is a result: predicted block ids are for a later live check only",
    "no re-match of images: the matched blocks come from the picture-match JSON as written",
]

NOT_ESTABLISHED = [
    "that the event entry runs the linear code before its string (no entry offset is known)",
    "that the nearest preceding SETUP_MONSTER is the one the game uses for the picture",
    "that the chance set (distinct walk operands) is the right reference distribution",
    "that the first operand is a block id rather than a monster or group index",
]


class Refusal(Exception):
    """A named refusal (exit 2)."""


# --------------------------------------------------------------------------
# Walk and operands (reuses the T9.3 walk and window)
# --------------------------------------------------------------------------


def family_of(file_name: str) -> str:
    return re.sub(r"\d+\.DAX$", "", file_name.upper())


def opnd_tok(o: dict) -> str:
    """Operand token: '#n' for a literal byte, 'wN' for a word reference, else the T9.3 token."""
    if o["code"] == "0x00":
        return "#%d" % o["high"]
    if o["code"] in ("0x01", "0x02", "0x81") and "word" in o:
        return "w%d" % o["word"]
    return P._opnd_tok(o)


def insn_text(insn: dict) -> str:
    return "%s(%s)" % (insn["mnemonic"], ",".join(opnd_tok(o) for o in insn["operands"]))


def first_token(insn: dict) -> Optional[str]:
    ops = insn["operands"]
    return opnd_tok(ops[0]) if ops else None


def literal_of(tok: Optional[str]) -> Optional[int]:
    m = re.fullmatch(r"#(\d+)", tok or "")
    return int(m.group(1)) if m else None


def nearest_setup(insts: list[dict], k: int) -> Optional[int]:
    """Index of the nearest SETUP_MONSTER before index k, within the pre-window, else None."""
    for j in range(k - 1, max(-1, k - 1 - PRE), -1):
        if insts[j]["mnemonic"] == SETUP:
            return j
    return None


def walk_setups(insts: list[dict]) -> list[str]:
    """Distinct first-operand tokens of every SETUP_MONSTER in the walk (sorted, literal first)."""
    toks = {first_token(i) for i in insts if i["mnemonic"] == SETUP and first_token(i)}
    return sorted(toks, key=lambda t: (literal_of(t) is None, literal_of(t) or 0, t))


# --------------------------------------------------------------------------
# Picture-match rows
# --------------------------------------------------------------------------


def classify(pm: dict) -> tuple[str, Optional[int]]:
    """(class, block id) for one picture-match row. Classes: pic, conflict, non-pic, no-picture,
    not-measured, not-observed."""
    status = pm.get("picture_status")
    if pm.get("status") != "ok" or status == "not-measured":
        return "not-measured", None
    matched = pm.get("matched") or []
    if status == "conflict":
        return "conflict", None
    if status == "no-picture" or not matched:
        return "no-picture", None
    fams = {family_of(m["file"]) for m in matched}
    blocks = {m["block_id"] for m in matched}
    if fams != {"PIC"}:
        return "non-pic", None
    if len(blocks) != 1:
        return "conflict", None
    return "pic", blocks.pop()


def check_match_rows(match: dict) -> dict[int, dict]:
    if match.get("schema") != MATCH_SCHEMA:
        raise Refusal("match JSON is not an %s file" % MATCH_SCHEMA)
    rows = {r["index"]: r for r in match.get("events", [])}
    for n, ev in enumerate(P.EVENTS):
        r = rows.get(n)
        if r is None or r.get("plane2") != ev["plane2"][0] or r.get("text") != ev["text"]:
            raise Refusal("match JSON event %d does not match the T9.3 event table" % n)
    return rows


# --------------------------------------------------------------------------
# Rule R
# --------------------------------------------------------------------------


def score_units(insts: list[dict], match_rows: dict[int, dict]) -> tuple[list[dict], list[str]]:
    """One record per plane-2 value (unit), in EVENTS order, and the walk's distinct tokens."""
    tokens = walk_setups(insts)
    rows: list[dict] = []
    for n, ev in enumerate(P.EVENTS):
        key, hits = P.locate(insts, ev["text"])
        pm = match_rows[n]
        cls, block = classify(pm)
        rec = {"index": n, "plane2": ev["plane2"][0], "role": ev["role"], "text": ev["text"],
               "picture_class": cls, "block": block, "walk_hits": len(hits),
               "setup_token": None, "setup_offset": None, "setup_distance": None}
        if len(hits) == 1:
            k = hits[0]["insn_index"]
            j = nearest_setup(insts, k)
            if j is not None:
                rec["setup_token"] = first_token(insts[j])
                rec["setup_offset"] = insts[j]["offset"]
                rec["setup_distance"] = k - j
        rows.append(rec)
    units: list[dict] = []
    for p in dict.fromkeys(r["plane2"] for r in rows):
        grp = [r for r in rows if r["plane2"] == p]
        classes = {r["picture_class"] for r in grp}
        blocks = {r["block"] for r in grp if r["block"] is not None}
        if classes == {"pic"} and len(blocks) == 1:
            cls, block = "pic", blocks.pop()
        elif "conflict" in classes or len(blocks) > 1:
            cls, block = "conflict", None
        elif "non-pic" in classes:
            cls, block = "non-pic", None
        elif classes <= {"no-picture"}:
            cls, block = "no-picture", None
        elif classes <= {"not-measured"}:
            cls, block = "not-measured", None
        else:
            cls, block = "not-observed", None
        setups = {r["setup_token"] for r in grp}
        src = next((r for r in grp if r["setup_token"] is not None), None)
        unit = {"plane2": p, "rows": [r["index"] for r in grp], "role": grp[0]["role"],
                "texts": [r["text"] for r in grp], "picture_class": cls, "block": block,
                "setup_token": src["setup_token"] if src else None,
                "setup_offset": src["setup_offset"] if src else None,
                "setup_distance": src["setup_distance"] if src else None,
                "scored": False, "equal": None, "chance_p": None, "reason": None}
        if cls != "pic":
            unit["reason"] = {"conflict": "two PIC block ids across shots (not a unit)",
                              "non-pic": "HEAD-family match (out of scope for R)",
                              "no-picture": "live shot shows no picture (nothing to match)",
                              "not-measured": "no ok shot (not live-observed)",
                              "not-observed": "no matched picture"}[cls]
        elif src is None:
            unit["reason"] = "no SETUP_MONSTER in the pre-window"
        elif len(setups) != 1 or None in setups:
            unit["reason"] = "rows of this value disagree on the nearest SETUP_MONSTER"
        else:
            unit["scored"] = True
            unit["equal"] = literal_of(src["setup_token"]) == block
        units.append(unit)
    return units, tokens


def chance_for(block: Optional[int], tokens: list[str]) -> float:
    """P(random block id from the distinct walk first-operand tokens equals block)."""
    if block is None or not tokens:
        return 0.0
    literal = {literal_of(t) for t in tokens if literal_of(t) is not None}
    return (1.0 / len(tokens)) if block in literal else 0.0


def verdict_of(scored: list[dict], expected: float) -> dict[str, Any]:
    n = len(scored)
    e = sum(1 for u in scored if u["equal"])
    frac = (e / n) if n else 0.0
    if n < MIN_SCORED:
        verdict = "INCONCLUSIVE"
        reason = "%d event(s) scored; the rule needs at least %d" % (n, MIN_SCORED)
    elif e * SUPPORT_DEN >= SUPPORT_NUM * n and e >= CHANCE_FACTOR * expected:
        verdict = "SUPPORTED"
        reason = "%d of %d scored events equal (%.0f percent); chance expectation %.2f, so %d is at least %dx"\
            % (e, n, 100 * frac, expected, e, CHANCE_FACTOR)
    elif n >= MIN_SCORED and frac < CONTRA_FRAC:
        verdict = "CONTRADICTED"
        reason = "%d of %d scored events equal (%.0f percent), below 50 percent" % (e, n, 100 * frac)
    else:
        verdict = "INCONCLUSIVE"
        reason = ("%d of %d scored events equal (%.0f percent); chance expectation %.2f; the "
                  "SUPPORTED test needs at least 5/6 equal and %dx chance, the CONTRADICTED test "
                  "fewer than 50 percent" % (e, n, 100 * frac, expected, CHANCE_FACTOR))
    return {"verdict": verdict, "scored": n, "equal": e, "differ": n - e,
            "chance_expected": round(expected, 4), "fraction_equal": round(frac, 4),
            "reason": reason}


def predictions_for(insts: list[dict], units: list[dict]) -> list[dict]:
    """Unobserved events (no live shot) with a SETUP_MONSTER in the pre-window: the predicted
    block id is that SETUP's first operand, if it is a literal. Predictions, not results."""
    out = []
    for u in units:
        if u["picture_class"] != "not-measured":
            continue
        lit = literal_of(u["setup_token"])
        out.append({"plane2": u["plane2"], "texts": u["texts"],
                    "setup_token": u["setup_token"], "setup_offset": u["setup_offset"],
                    "predicted_block_id": lit,
                    "status": "prediction for a later live check; not a result"
                    if lit is not None else "no literal first operand: no prediction"
                    if u["setup_token"] else "no SETUP_MONSTER in pre-window: no prediction"})
    return out


def setup_census(insts: list[dict]) -> list[dict]:
    anchor = {}
    for n, ev in enumerate(P.EVENTS):
        key, hits = P.locate(insts, ev["text"])
        if len(hits) == 1:
            anchor[hits[0]["insn_index"]] = {"index": n, "plane2": ev["plane2"][0], "role": ev["role"]}
    out = []
    for k, i in enumerate(insts):
        if i["mnemonic"] != SETUP:
            continue
        toks = [opnd_tok(o) for o in i["operands"]]
        nxt = None
        for j in range(k + 1, min(k + 1 + PRE, len(insts))):
            if j in anchor:
                nxt = {"plane2": anchor[j]["plane2"], "index": anchor[j]["index"],
                       "role": anchor[j]["role"], "distance": j - k}
                break
        out.append({"offset": i["offset"], "insn": insn_text(i), "operands": toks,
                    "op2_equals_op1": toks[1:2] == toks[:1],
                    "op3_equals_op1": toks[2:3] == toks[:1],
                    "next_event_within_15": nxt})
    return out


def run(source: bytes, source_name: str, block_id: Optional[int], index: Optional[int],
        match: dict, match_name: str, match_sha: str) -> dict[str, Any]:
    match_rows = check_match_rows(match)
    res = W.run(source, source_name, block_id, index, expect=[])
    spec = res["spec_menus"]
    insts = spec["instructions"]
    units, tokens = score_units(insts, match_rows)
    literal_tokens = [t for t in tokens if literal_of(t) is not None]
    scored = [u for u in units if u["scored"]]
    for u in scored:
        u["chance_p"] = round(chance_for(u["block"], tokens), 4)
    expected = sum(chance_for(u["block"], tokens) for u in scored)
    expected_literal_only = sum(chance_for(u["block"], literal_tokens) for u in scored)
    verdict = verdict_of(scored, expected)
    census = setup_census(insts)
    op3_all = all(c["op3_equals_op1"] for c in census)
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "accepted": False,
        "runtime_verified": False,
        "hypothesis": {
            "id": HYPOTHESIS_ID,
            "label": "hypothesis",
            "statement": RULE_TEXT,
            "verdict": verdict["verdict"],
            "verdict_rule": RULE_TEXT,
            "reason": verdict["reason"],
        },
        "source": {"file": source_name, "sha256": hashlib.sha256(source).hexdigest(),
                   "size": len(source)},
        "block": res["block"],
        "match_json": {"file": match_name, "schema": match.get("schema"),
                       "schema_version": match.get("schema_version"), "sha256": match_sha},
        "walk": {"framing": P.PRIMARY, "instruction_count": len(insts),
                 "stop": spec["stop"], "walked_bytes": spec["stop"]["distance"]["walked_bytes"]},
        "parameters": {"pre_window": PRE, "min_scored": MIN_SCORED,
                       "support_fraction": "%d/%d" % (SUPPORT_NUM, SUPPORT_DEN),
                       "contradict_below_fraction": CONTRA_FRAC, "chance_factor": CHANCE_FACTOR},
        "chance": {"walk_first_operand_tokens": tokens, "K": len(tokens),
                   "literal_tokens": literal_tokens, "K_literal_only": len(literal_tokens),
                   "expected_equal": round(expected, 4),
                   "expected_equal_literal_only_sensitivity": round(expected_literal_only, 4),
                   "per_unit_p": {str(u["plane2"]): u["chance_p"] for u in scored}},
        "units": units,
        "verdict": verdict,
        "predictions": predictions_for(insts, units),
        "setup_monster_census": census,
        "structure": {"setup_monster_count": len(census),
                      "op3_equals_op1_for_every_setup": op3_all,
                      "setups_where_op3_differs": [c["insn"] for c in census if not c["op3_equals_op1"]],
                      "setups_where_op2_differs": [c["insn"] for c in census if not c["op2_equals_op1"]],
                      "op2_is_hash1_count": sum(1 for c in census if c["operands"][1] == "#1")},
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_md(doc: dict) -> str:
    v = doc["verdict"]
    lines = [
        "# Pool of Radiance SETUP_MONSTER picture rule (T9.5)",
        "",
        "Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.",
        "",
        "## Verdict on rule R: %s" % v["verdict"],
        "",
        "%s" % _md(v["reason"]),
        "",
        "- scored events: %d; equal: %d; differ: %d" % (v["scored"], v["equal"], v["differ"]),
        "- chance expectation (equal events): %.4f (K = %d walk first-operand tokens)"
        % (v["chance_expected"], doc["chance"]["K"]),
        "- literal-only sensitivity (not the verdict): %.4f (K = %d)"
        % (doc["chance"]["expected_equal_literal_only_sensitivity"], doc["chance"]["K_literal_only"]),
        "",
        "## Units (plane-2 values)",
        "",
        "| plane 2 | role | class | block | nearest SETUP first operand | distance | scored | equal | reason |",
        "| ---: | --- | --- | ---: | --- | ---: | --- | --- | --- |",
    ]
    for u in doc["units"]:
        lines.append("| %d | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            u["plane2"], u["role"], u["picture_class"],
            "-" if u["block"] is None else u["block"],
            _md(u["setup_token"] or "-"),
            "-" if u["setup_distance"] is None else u["setup_distance"],
            "yes" if u["scored"] else "no",
            "-" if u["equal"] is None else ("yes" if u["equal"] else "no"),
            _md(u["reason"] or "")))
    lines += ["", "## Predictions for unobserved events (not results)", ""]
    if doc["predictions"]:
        lines += ["| plane 2 | text | SETUP first operand | predicted block id | status |",
                  "| ---: | --- | --- | ---: | --- |"]
        for p in doc["predictions"]:
            lines.append("| %d | %s | %s | %s | %s |" % (
                p["plane2"], _md(" / ".join(p["texts"])), _md(p["setup_token"] or "-"),
                "-" if p["predicted_block_id"] is None else p["predicted_block_id"], _md(p["status"])))
    else:
        lines.append("None.")
    lines += ["", "## Every SETUP_MONSTER in the ECL2/20 walk", "",
              "| offset | instruction | op2 | op3 = op1 | next event string (within 15) |",
              "| ---: | --- | --- | --- | --- |"]
    for c in doc["setup_monster_census"]:
        nx = c["next_event_within_15"]
        nxs = "none" if nx is None else "plane %d (%s, distance %d)" % (nx["plane2"], nx["role"], nx["distance"])
        lines.append("| %d | %s | %s | %s | %s |" % (c["offset"], _md(c["insn"]), _md(c["operands"][1]),
                                                    "yes" if c["op3_equals_op1"] else "no", _md(nxs)))
    s = doc["structure"]
    lines += ["", "Operand 3 equals operand 1 for every SETUP_MONSTER: %s. Where it differs: %s."
              % ("yes" if s["op3_equals_op1_for_every_setup"] else "no",
                 ", ".join(s["setups_where_op3_differs"]) or "none"),
              "Operand 2 equals operand 1 in %d of %d SETUP_MONSTER instructions; operand 2 is `#1` in %d."
              % (s["setup_monster_count"] - len(s["setups_where_op2_differs"]), s["setup_monster_count"],
                 s["op2_is_hash1_count"]),
              "", "## Not claimed", ""]
    lines += ["- %s" % _md(x) for x in doc["not_claimed"]]
    lines += ["", "## Not established", ""]
    lines += ["- %s" % _md(x) for x in doc["not_established"]]
    lines += ["", "`playable: false`. Nothing here establishes a rule of the game.", ""]
    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def validate_out(source: Path, out: Path) -> Path:
    dst = E.validate_output_dir(source, out)
    if "data" not in dst.parts:
        raise Refusal("output folder must sit under a folder named data")
    return dst


def load_match(path: Path) -> tuple[dict, str]:
    if not path.is_file():
        raise Refusal("match JSON not found")
    raw = path.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Refusal("match JSON unreadable: %s" % exc.__class__.__name__)
    if not isinstance(doc, dict):
        raise Refusal("match JSON is not an object")
    return doc, hashlib.sha256(raw).hexdigest()


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance SETUP_MONSTER picture rule (T9.5).")
    ap.add_argument("--dax", help="explicit path to an ECL DAX file")
    ap.add_argument("--install", help="PoR install folder (ECL<n>.DAX here or in POOLRAD/); "
                                      "or set OPENUA_POR_INSTALL")
    ap.add_argument("--ecl", type=int, default=2, help="ECL archive number (default 2)")
    ap.add_argument("--block", type=int, default=20, help="block id (default 20, GEO2/20)")
    ap.add_argument("--index", type=int, help="TOC index (only when the id repeats)")
    ap.add_argument("--match-json", required=True, help="picture-match JSON (T9.4)")
    ap.add_argument("--out", required=True, help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    install = args.install or (None if args.dax else os.environ.get("OPENUA_POR_INSTALL"))
    try:
        src = E.resolve_source(args.dax, install, args.ecl if install else None)
        out = validate_out(src, Path(args.out))
        match, match_sha = load_match(Path(args.match_json))
        data = src.read_bytes()
        doc = run(data, src.name, args.block, args.index, match,
                  Path(args.match_json).name, match_sha)
    except (E.EclError, Refusal) as exc:
        print("por_setup_monster_picture_rule: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    print("wrote %s and %s (verdict %s, playable=false)"
          % (out / JSON_NAME, out / MD_NAME, doc["verdict"]["verdict"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
