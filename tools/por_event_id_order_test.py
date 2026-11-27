#!/usr/bin/env python3
"""Pool of Radiance event-id order test (rule O): read-only, pre-registered, playable: false.

Status: PRE-REGISTERED TEST. ``playable: false``, ``tier_c: not-run``. Label: hypothesis.

Rule O, as pre-registered in docs/por-event-id-prereg.md (section 1, fixed before any run; not
changed afterwards):

  Let B be the set of distinct picture block ids scored by rule R. For each block b in B:
  pos(b) = the minimum, over the R-scored events e whose matched block is b, of the walk offset
  of the nearest preceding SETUP_MONSTER of e; id(b) = the minimum plane-2 value among those
  events. A pair of blocks is concordant if pos and id order them the same way, and discordant
  otherwise. c = concordant pairs / all pairs. Rule O says the id order follows the ECL order.

Verdict (section 4 of the pre-registration), with h = number of held-out blocks, c_h and p_h the
concordance and exact permutation p over the held-out blocks:
  PASS:         h >= 5 AND c_h >= 0.9 AND p_h <= 0.05
  FAIL:         h >= 5 AND c_h < 0.5
  INCONCLUSIVE: everything else (including h < 5, which is the current state, h = 0).
The in-sample c and p are reported as descriptive values only and are not an input to the verdict.

Inputs (read only, no image is re-matched, no install is walked):
  --setup-rule-json  the R output por_setup_monster_picture_rule.json (schema
                     openua.por-setup-monster-picture-rule v1). Its per-unit fields give the
                     block, the nearest SETUP offset and the scored flag. Its recorded match-JSON
                     SHA-256 must equal the SHA-256 of --match-json.
  --match-json       the T9.4 match por_event_picture_match.json (schema
                     openua.por-event-picture-match v1). Used to confirm the unit list and the
                     SETUP offsets, and to classify rows with the same R rules.
  --held-out-json    optional. A new picture match for held-out blocks, in the same T9.4 schema
                     and written under the T9.4 method. Absent means h = 0.

Output: por_event_id_order.json and .md under --out (a folder named data; git-ignored). No
timestamps, no absolute paths.

Usage:
  python -I tools/por_event_id_order_test.py \\
      --setup-rule-json data/work/por-setup-monster-picture-rule/por_setup_monster_picture_rule.json \\
      --match-json data/work/por-event-picture-match/por_event_picture_match.json \\
      --out data/work/por-event-id-order

Exit: 0 written; 2 named refusal (bad JSON, schema or field mismatch, SHA mismatch, unsafe output,
bad arguments).
"""

from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import math
import sys
from pathlib import Path
from typing import Any, Optional

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import por_ecl as E  # noqa: E402
import por_setup_monster_picture_rule as R  # noqa: E402

SCHEMA = "openua.por-event-id-order"
SCHEMA_VERSION = 1
R_SCHEMA = R.SCHEMA
R_SCHEMA_VERSION = R.SCHEMA_VERSION
MATCH_SCHEMA = R.MATCH_SCHEMA
SETUP = R.SETUP
PRE = R.PRE
STATUS = "pre-registered test"
PLAYABLE = False
TIER_C = "not-run"
RULE_ID = "O"
JSON_NAME = "por_event_id_order.json"
MD_NAME = "por_event_id_order.md"

# Section 1 of the pre-registration: the block ids already named in the R note or the 130 and 143
# entries. A held-out block is any scored block whose id is not in this set.
NAMED_BLOCKS = frozenset({0, 2, 4, 6, 31})
MIN_HELD_OUT = 5
PASS_C = 0.9
FAIL_C = 0.5
PASS_P = 0.05

RULE_TEXT = (
    "Let B be the set of distinct picture block ids scored by rule R. For each block b in B: "
    "pos(b) = the minimum, over the R-scored events e whose matched block is b, of the walk offset "
    "of the nearest preceding SETUP_MONSTER of e; id(b) = the minimum plane-2 value among those "
    "events. A pair of blocks (b, b') is concordant if pos and id order them the same way, and "
    "discordant otherwise. c = concordant pairs / all pairs. Rule O says the id order follows the "
    "ECL order: c is high. PASS: h >= 5 AND c_h >= 0.9 AND p_h <= 0.05. FAIL: h >= 5 AND c_h < 0.5. "
    "INCONCLUSIVE: everything else (including h < 5). h counts only blocks not in {0, 2, 4, 6, 31}; "
    "p is the exact permutation p by enumeration of all k! orderings."
)

UNIT_KEYS = ("plane2", "role", "block", "picture_class", "setup_offset", "setup_distance",
             "scored", "reason")

NOT_CLAIMED = [
    "no event-id mapping and no lookup from plane-2 value to ECL code",
    "no claim that the engine reads an id, a SETUP operand, or a picture block from the archive",
    "the in-sample c and p are descriptive: the four in-sample blocks fall in one order when read "
    "from the R table (pre-registration, disclosure), so they cannot support a PASS",
    "no result for the held-out test while h < 5",
    "playable: false, tier_c: not-run",
]

NOT_ESTABLISHED = [
    "that the scripts' value order is unrelated to authoring order (the rule's null does not model it)",
    "that a PASS on new blocks would show a mechanism (it would show only two orderings agreeing)",
    "that the nearest preceding SETUP_MONSTER is the instruction the game uses for the picture",
]

Refusal = R.Refusal


# --------------------------------------------------------------------------
# Input loading and field checks
# --------------------------------------------------------------------------


def load_json(path: Path, label: str) -> tuple[dict, str]:
    if not path.is_file():
        raise Refusal("%s not found" % label)
    raw = path.read_bytes()
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise Refusal("%s unreadable: %s" % (label, exc.__class__.__name__))
    if not isinstance(doc, dict):
        raise Refusal("%s is not a JSON object" % label)
    return doc, hashlib.sha256(raw).hexdigest()


def check_r_doc(doc: dict, match_sha: str) -> list[dict]:
    """Schema, field and SHA checks on the R output. Returns its units list."""
    if doc.get("schema") != R_SCHEMA or doc.get("schema_version") != R_SCHEMA_VERSION:
        raise Refusal("setup-rule JSON is not an %s v%d file" % (R_SCHEMA, R_SCHEMA_VERSION))
    units = doc.get("units")
    if not isinstance(units, list) or not units:
        raise Refusal("setup-rule JSON has no units list")
    for u in units:
        if not isinstance(u, dict) or any(k not in u for k in UNIT_KEYS):
            raise Refusal("setup-rule JSON unit lacks a required field (%s)" % ", ".join(UNIT_KEYS))
    recorded = (doc.get("match_json") or {}).get("sha256")
    if recorded != match_sha:
        raise Refusal("setup-rule JSON was built from a different match JSON (SHA-256 differs)")
    return units


def in_sample_events(units: list[dict]) -> tuple[list[dict], list[dict]]:
    """R-scored events (one per plane-2 value) and the R units that are not scored, with reasons."""
    scored: list[dict] = []
    excluded: list[dict] = []
    for u in units:
        if u["scored"]:
            if (u["picture_class"] != "pic" or not isinstance(u["block"], int)
                    or not isinstance(u["setup_offset"], int) or not isinstance(u["plane2"], int)):
                raise Refusal("a scored setup-rule unit lacks a picture block or SETUP offset")
            scored.append({"plane2": u["plane2"], "block": u["block"], "pos": u["setup_offset"],
                           "role": u["role"]})
        else:
            excluded.append({"plane2": u["plane2"], "picture_class": u["picture_class"],
                             "reason": u["reason"] or ""})
    return scored, excluded


def cross_check(events: list[dict], match_rows: dict[int, dict]) -> None:
    """Each scored R event must agree with the match JSON on block and nearest SETUP offset."""
    for e in events:
        rows = [r for r in match_rows.values() if r["plane2"] == e["plane2"]]
        if not rows:
            raise Refusal("setup-rule unit %d has no row in the match JSON" % e["plane2"])
        for r in rows:
            cls, blk = R.classify(r)
            near = r.get("nearest") or {}
            if cls != "pic" or blk != e["block"] or near.get("offset") != e["pos"]:
                raise Refusal("setup-rule unit %d disagrees with the match JSON (block or SETUP offset)"
                              % e["plane2"])


def held_out_events(match_rows: dict[int, dict]) -> tuple[list[dict], list[dict]]:
    """Held-out events from a held-out match JSON, and the rows not used, with reasons.

    A row is a held-out event when it is PIC-class (R.classify), its block is not in NAMED_BLOCKS,
    and its nearest preceding instruction is a SETUP_MONSTER within the pre-window. Its pos is that
    SETUP offset and its id is the row's plane-2 value.
    """
    events: list[dict] = []
    excluded: list[dict] = []
    for n in sorted(match_rows):
        r = match_rows[n]
        cls, blk = R.classify(r)
        base = {"row": n, "plane2": r["plane2"], "picture_class": cls, "block": blk}
        if cls != "pic":
            excluded.append(dict(base, reason="not a PIC-family block match (%s)" % cls))
            continue
        if blk in NAMED_BLOCKS:
            excluded.append(dict(base, reason="named block (not held-out)"))
            continue
        near = r.get("nearest") or {}
        dist = near.get("distance")
        if (near.get("mnemonic") != SETUP or near.get("side") != "before"
                or not isinstance(near.get("offset"), int) or not isinstance(dist, int)
                or dist > PRE):
            excluded.append(dict(base, reason="no SETUP_MONSTER as the nearest preceding instruction "
                                              "within the pre-window (pos undefined)"))
            continue
        events.append({"row": n, "plane2": r["plane2"], "block": blk, "pos": near["offset"],
                       "role": r.get("role")})
    return events, excluded


def block_units(events: list[dict]) -> list[dict]:
    """Group scored events by block: pos = min SETUP offset, id = min plane-2 value."""
    groups: dict[int, list[dict]] = {}
    for e in events:
        groups.setdefault(e["block"], []).append(e)
    out = []
    for blk in sorted(groups):
        mem = groups[blk]
        out.append({"block": blk, "pos": min(e["pos"] for e in mem),
                    "id": min(e["plane2"] for e in mem),
                    "plane2_values": sorted(e["plane2"] for e in mem)})
    return out


# --------------------------------------------------------------------------
# Concordance and exact permutation p
# --------------------------------------------------------------------------


def concordance(units: list[dict]) -> dict[str, Any]:
    """Pairs of blocks: concordant if pos and id order them the same way (strictly), else discordant."""
    pairs = conc = pos_ties = 0
    for a, b in itertools.combinations(units, 2):
        pairs += 1
        dp = (a["pos"] > b["pos"]) - (a["pos"] < b["pos"])
        di = (a["id"] > b["id"]) - (a["id"] < b["id"])
        if dp == 0:
            pos_ties += 1
        if dp != 0 and dp == di:
            conc += 1
    c = (conc / pairs) if pairs else None
    return {"blocks": len(units), "pairs": pairs, "concordant": conc,
            "discordant": pairs - conc, "pos_ties": pos_ties,
            "c": None if c is None else round(c, 4), "p": exact_p(units)}


def exact_p(units: list[dict]) -> Optional[float]:
    """Share of all k! orderings with at least as many concordant pairs as observed.

    Under H0 the id ranks are a uniform random permutation of the pos ranks. None when there are
    fewer than two blocks, or when two blocks share a pos (the enumeration is then not defined).
    """
    k = len(units)
    if k < 2 or len({u["pos"] for u in units}) != k:
        return None
    order = sorted(units, key=lambda u: u["pos"])
    ids = [u["id"] for u in order]
    rank = {v: i for i, v in enumerate(sorted(ids))}
    r = [rank[v] for v in ids]
    obs = sum(1 for i in range(k) for j in range(i + 1, k) if r[i] < r[j])
    hits = 0
    for perm in itertools.permutations(range(k)):
        if sum(1 for i in range(k) for j in range(i + 1, k) if perm[i] < perm[j]) >= obs:
            hits += 1
    return round(hits / math.factorial(k), 6)


# --------------------------------------------------------------------------
# Verdict (section 4)
# --------------------------------------------------------------------------


def verdict_of(h: int, c_h: Optional[float], p_h: Optional[float]) -> tuple[str, str]:
    if h < MIN_HELD_OUT:
        return ("INCONCLUSIVE", "h = %d held-out block(s); the rule needs at least %d before a PASS "
                "or FAIL can be read" % (h, MIN_HELD_OUT))
    if c_h is None:
        return "INCONCLUSIVE", "h = %d but no pair of held-out blocks exists" % h
    if c_h >= PASS_C and p_h is not None and p_h <= PASS_P:
        return ("PASS", "h = %d, c_h = %.3f (>= %.1f), p_h = %.4f (<= %.2f)"
                % (h, c_h, PASS_C, p_h, PASS_P))
    if c_h < FAIL_C:
        return "FAIL", "h = %d, c_h = %.3f (< %.1f)" % (h, c_h, FAIL_C)
    p_txt = "undefined (tied positions)" if p_h is None else "%.4f" % p_h
    return ("INCONCLUSIVE", "h = %d, c_h = %.3f, p_h = %s: outside the PASS and FAIL conditions"
            % (h, c_h, p_txt))


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------


def run(r_doc: dict, r_name: str, r_sha: str, match_doc: dict, match_name: str, match_sha: str,
        held_doc: Optional[dict], held_name: Optional[str], held_sha: Optional[str]) -> dict[str, Any]:
    units = check_r_doc(r_doc, match_sha)
    match_rows = R.check_match_rows(match_doc)
    events, r_excluded = in_sample_events(units)
    cross_check(events, match_rows)
    in_units = block_units(events)
    in_stats = concordance(in_units)

    if held_doc is None:
        held_units: list[dict] = []
        held_excl: list[dict] = []
    else:
        held_rows = R.check_match_rows(held_doc)
        held_events, held_excl = held_out_events(held_rows)
        held_units = block_units(held_events)
    held_stats = concordance(held_units)
    h = len(held_units)
    verdict, reason = verdict_of(h, held_stats["c"], held_stats["p"])

    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": PLAYABLE,
        "tier_c": TIER_C,
        "hypothesis": {"id": RULE_ID, "label": "hypothesis", "statement": RULE_TEXT,
                       "verdict": verdict, "reason": reason},
        "inputs": {
            "setup_rule_json": {"file": r_name, "schema": R_SCHEMA, "sha256": r_sha},
            "match_json": {"file": match_name, "schema": MATCH_SCHEMA, "sha256": match_sha},
            "held_out_json": (None if held_doc is None else
                              {"file": held_name, "schema": MATCH_SCHEMA, "sha256": held_sha}),
        },
        "parameters": {"named_blocks": sorted(NAMED_BLOCKS), "min_held_out": MIN_HELD_OUT,
                       "pass_c": PASS_C, "fail_c": FAIL_C, "pass_p": PASS_P,
                       "pre_window": PRE},
        "in_sample": {"units": in_units, "stats": in_stats,
                      "note": "descriptive only; not an input to the verdict"},
        "held_out": {"h": h, "units": held_units, "stats": held_stats, "excluded": held_excl},
        "excluded_from_in_sample": r_excluded,
        "verdict": {"verdict": verdict, "h": h, "c_h": held_stats["c"], "p_h": held_stats["p"],
                    "reason": reason},
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _units_table(units: list[dict]) -> list[str]:
    lines = ["| block | pos (SETUP offset) | id (min plane 2) | plane-2 values |",
             "| ---: | ---: | ---: | --- |"]
    for u in units:
        lines.append("| %d | %d | %d | %s |" % (u["block"], u["pos"], u["id"],
                                                  ", ".join(str(p) for p in u["plane2_values"])))
    return lines


def render_md(doc: dict) -> str:
    v = doc["verdict"]
    ins = doc["in_sample"]["stats"]
    held = doc["held_out"]["stats"]
    lines = [
        "# Pool of Radiance event-id order test (rule O)",
        "",
        "Status: PRE-REGISTERED TEST (docs/por-event-id-prereg.md). `playable: false`, "
        "`tier_c: not-run`. Label: hypothesis.",
        "",
        "## Verdict on rule O: %s" % v["verdict"],
        "",
        "%s" % _md(v["reason"]),
        "",
        "- held-out blocks h = %d; c_h = %s; p_h = %s"
        % (v["h"], "-" if v["c_h"] is None else "%.4f" % v["c_h"],
           "-" if v["p_h"] is None else "%.6f" % v["p_h"]),
        "",
        "## In-sample units (R-scored blocks; descriptive only)",
        "",
    ]
    lines += _units_table(doc["in_sample"]["units"])
    lines += [
        "",
        "- blocks n = %d; pairs %d; concordant %d; discordant %d; c = %s; exact p = %s"
        % (ins["blocks"], ins["pairs"], ins["concordant"], ins["discordant"],
           "-" if ins["c"] is None else "%.4f" % ins["c"],
           "-" if ins["p"] is None else "%.6f" % ins["p"]),
        "- in-sample values are not an input to the verdict (pre-registration, section 4).",
        "",
        "## Held-out blocks",
        "",
    ]
    if doc["held_out"]["units"]:
        lines += _units_table(doc["held_out"]["units"])
        lines += ["", "- pairs %d; concordant %d; discordant %d; c_h = %s; p_h = %s"
                  % (held["pairs"], held["concordant"], held["discordant"],
                     "-" if held["c"] is None else "%.4f" % held["c"],
                     "-" if held["p"] is None else "%.6f" % held["p"])]
    else:
        lines.append("None. h = 0: no held-out block is in the input.")
    if doc["held_out"]["excluded"]:
        lines += ["", "Held-out rows not used:", "",
                  "| row | plane 2 | class | block | reason |", "| ---: | ---: | --- | ---: | --- |"]
        for x in doc["held_out"]["excluded"]:
            lines.append("| %d | %d | %s | %s | %s |" % (
                x["row"], x["plane2"], x["picture_class"],
                "-" if x["block"] is None else x["block"], _md(x["reason"])))
    lines += ["", "## Excluded from the in-sample set (R, with reasons)", "",
              "| plane 2 | class | reason |", "| ---: | --- | --- |"]
    for x in doc["excluded_from_in_sample"]:
        lines.append("| %d | %s | %s |" % (x["plane2"], x["picture_class"], _md(x["reason"])))
    lines += ["", "## Not claimed", ""]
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


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance event-id order test (rule O).")
    ap.add_argument("--setup-rule-json", required=True,
                    help="R output por_setup_monster_picture_rule.json")
    ap.add_argument("--match-json", required=True, help="T9.4 picture-match JSON")
    ap.add_argument("--held-out-json", help="optional held-out picture-match JSON (T9.4 schema)")
    ap.add_argument("--out", required=True, help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    r_path = Path(args.setup_rule_json)
    m_path = Path(args.match_json)
    h_path = Path(args.held_out_json) if args.held_out_json else None
    try:
        out = validate_out(r_path.parent, Path(args.out))
        r_doc, r_sha = load_json(r_path, "setup-rule JSON")
        match_doc, match_sha = load_json(m_path, "match JSON")
        held_doc, held_sha = (None, None)
        if h_path is not None:
            held_doc, held_sha = load_json(h_path, "held-out JSON")
        doc = run(r_doc, r_path.name, r_sha, match_doc, m_path.name, match_sha,
                  held_doc, h_path.name if h_path else None, held_sha)
    except (E.EclError, Refusal) as exc:
        print("por_event_id_order_test: error: %s" % exc, file=sys.stderr)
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
