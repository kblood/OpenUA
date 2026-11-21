#!/usr/bin/env python3
"""Pool of Radiance event prelude compare (T9.3): read-only, HYPOTHESIS, playable: false.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.
Hypothesis P (from the T9.1 note, docs/por-ceiling-event-link.md): the dark ceiling colour
seen after stepping onto plane-2 129, 137 or 141 is set by opcodes in the event's own code
that those three events share and the white or cyan events do not.

This tool tests P statically on one ECL block (default ECL2.DAX block 20, GEO2/20). It
takes the ``spec-menus`` linear walk from ``tools/por_ecl_menu_walk.py`` (the walk is reused,
not re-decoded). For each event text it locates the one 0x80 string operand whose decoded
text starts with the event's first 40 characters (whitespace collapsed), takes the 15
instructions before and the 5 after that instruction in the same linear walk, and compares
the opcode, operand and word-reference sets across events.

Scored events (the colours are the T9.1 note's measured colours; no shot is re-read here):
  dark    129, 137, 141                 (the three the hypothesis says share the code)
  control white 128, 131, 132, 133, 135, 139, 144, 146 and cyan 17, 138, 142 (11 controls)
Unscored (no measured colour in the note): 130, 134, 136, 140, 143, 147 (two texts), 148.
They are listed, not scored.

Scopes (each compared on three families: mnem, insn, wordref):
  anchor             the instruction that carries the event string
  before             the 15 instructions before the anchor (linear)
  before-since-break the same, cut after the last EXIT, RETURN or GOTO inside the 15
  after              the 5 instructions after the anchor (linear)

Per scope, the sets of the three dark events are compared with the 11 controls:
  dark_common        features present in all three dark windows
  shared_all         features present in every scored window (excluded: not a discriminator)
  dark_discriminating  dark_common minus the union of the control windows
  control_discriminating  the same the other way round (present in all controls, no dark)

Verdict (rule in the JSON ``hypothesis.verdict_rule``): inconclusive when the windows are not
comparable (a scored event is missing or ambiguous, or a window is short or has a gap);
supported when a dark discriminator in the 15-instruction window also appears in the
since-break window; inconclusive when one appears in some scope only; contradicted when no
dark discriminator appears in any scope of comparable windows. The walk is linear and the
events may branch, so no verdict says anything about cause.

Inputs: an explicit ``ECL<n>.DAX`` (``--dax``) or ``ECL<n>.DAX`` in a PoR install folder or its
``POOLRAD`` subfolder (``--install DIR --ecl N``). Opened read-only. Outputs go to ``--out``
(under ``data/`` when inside the repository), as ``por_event_prelude_compare.json`` (schema
``openua.por-event-prelude-compare`` v1) and ``por_event_prelude_compare.md``. No timestamps,
no absolute paths.

Usage:
  python tools/por_event_prelude_compare.py --install "PATH/TO/POOLRAD" --ecl 2 --block 20 \\
      --out data/work/por-event-prelude-compare

Exit: 0 written; 2 named refusal (bad container, bad block, unsafe output, bad arguments).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Optional

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import por_ecl as E  # noqa: E402
import por_ecl_menu_walk as W  # noqa: E402

SCHEMA = "openua.por-event-prelude-compare"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
HYPOTHESIS_ID = "P"
BEFORE = 15
AFTER = 5
KEY_LEN = 40
FLOW_BREAKS = ("EXIT", "RETURN", "GOTO")
FAMILIES = ("mnem", "insn", "wordref")
SCOPES = ("anchor", "before", "before-since-break", "after")
JSON_NAME = "por_event_prelude_compare.json"
MD_NAME = "por_event_prelude_compare.md"
PRIMARY = "spec-menus"

# (plane-2 values, role, measured colour, scene tag, event text). Texts are the ones in the
# T9.1 note's text table (docs/por-ceiling-event-link.md, por-observed-text-table.md); only
# the first KEY_LEN characters are used for matching.
EVENTS = [
    {"plane2": [129], "role": "dark", "colour": "dark", "tag": "encounter",
     "text": "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS."},
    {"plane2": [137], "role": "dark", "colour": "dark", "tag": "encounter",
     "text": "A LARGE ORC RAISES HIS HEAD AND SNARLS, 'HOW DARE YOU BREAK INTO OUR HOME?'"},
    {"plane2": [141], "role": "dark", "colour": "dark", "tag": "encounter",
     "text": "GUARDS RUN TO INTERCEPT YOU."},
    {"plane2": [128], "role": "control", "colour": "white", "tag": "outdoor",
     "text": "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN."},
    {"plane2": [131], "role": "control", "colour": "white", "tag": "interior",
     "text": "YOU BURST INTO AN ELEGANTLY PANELLED ROOM."},
    {"plane2": [132], "role": "control", "colour": "white", "tag": "interior",
     "text": "THE ROOM IS DIRTY AND HAS A STRONG AND UNPLEASANT ODOR."},
    {"plane2": [133], "role": "control", "colour": "white", "tag": "interior",
     "text": "YOU HAVE ENTERED A VERY UNCLEAN STABLE."},
    {"plane2": [135], "role": "control", "colour": "white", "tag": "outdoor",
     "text": "YOU WANDER IN THE OLD HEMP MARKET."},
    {"plane2": [139], "role": "control", "colour": "white", "tag": "interior",
     "text": "YOU HAVE ENTERED A SMALL STORAGE ROOM."},
    {"plane2": [144], "role": "control", "colour": "white", "tag": "interior",
     "text": "THIS LARGE ROOM IS APPARENTLY EMPTY."},
    {"plane2": [146], "role": "control", "colour": "white", "tag": "interior",
     "text": "YOU HAVE ENTERED THE MYSTERIOUS BUILDING THAT WAS ONCE THE ROPE GUILD."},
    {"plane2": [17], "role": "control", "colour": "cyan", "tag": "outdoor",
     "text": "YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD."},
    {"plane2": [138], "role": "control", "colour": "cyan", "tag": "encounter",
     "text": "SOME HOBGOBLINS ARE ARGUING OVER A PILE OF GOLD."},
    {"plane2": [142], "role": "control", "colour": "cyan", "tag": "encounter",
     "text": "YOU INTRUDE ON A GATHERING OF MONSTER LEADERS."},
    {"plane2": [130], "role": "unscored", "colour": None, "tag": "encounter",
     "text": "A HEALTHY-LOOKING GOBLIN IS INSTRUCTING A GROUP OF YOUNG WARRIORS."},
    {"plane2": [134], "role": "unscored", "colour": None, "tag": "encounter",
     "text": "YOU INTERRUPT SOME FEEDING KOBOLDS."},
    {"plane2": [136], "role": "unscored", "colour": None, "tag": "other",
     "text": "SEATED AT A TABLE IS A RAGGED OLD WOMAN."},
    {"plane2": [140], "role": "unscored", "colour": None, "tag": "interior",
     "text": "YOU HAVE STUMBLED INTO A TREASURE ROOM."},
    {"plane2": [143], "role": "unscored", "colour": None, "tag": "encounter",
     "text": "YOU HAVE ALERTED THE GUARDS."},
    {"plane2": [147], "role": "unscored", "colour": None, "tag": "encounter",
     "text": "A MAN HURRIES FORWARD. 'I AM SORRY, NOBLE ONES, BUT I HAVE NOTHING TO SELL.'"},
    {"plane2": [147], "role": "unscored", "colour": None, "tag": "encounter",
     "text": "I AM SORRY, BUT I HAVE NOTHING TO SELL NOW."},
    {"plane2": [148], "role": "unscored", "colour": None, "tag": "encounter",
     "text": "SOME MONSTERS ARE TOSSING A SACK OF GRAIN."},
]

NOT_CLAIMED = [
    "no cause: the walk is linear and the events may branch; a shared opcode is not a mechanism",
    "no opcode semantics (mnemonics are the decoder's GoldBox-derived labels)",
    "no runtime reachability: a window is code before or after the string in the byte order",
    "no colour claim beyond the T9.1 note's measured colours, which are not re-read here",
    "no accepted or playable text: the event strings are candidate decodes matched by prefix",
]

NOT_ESTABLISHED = [
    "that the event entry runs the linear code around its string (no entry offset is known)",
    "that the 11 controls are the right comparison set (their colours come from in-sample runs)",
    "that a plane-2 value and its text can be separated (they are one-to-one in the runs)",
    "that the dark colour is set by any event code (the colour is only observed 2 s after a key)",
]


def norm(s: str) -> str:
    return " ".join(s.split())


def key_of(text: str) -> str:
    return norm(text)[:KEY_LEN]


def _walk_strings(insts: list[dict]) -> list[tuple[int, dict]]:
    out = []
    for k, i in enumerate(insts):
        for o in i["operands"] + i["count_operands"]:
            if o["code"] == "0x80":
                out.append((k, o))
    return out


def locate(insts: list[dict], text: str) -> tuple[str, list[dict]]:
    """Every 0x80 operand whose decoded text starts with the event's 40-character key."""
    key = key_of(text)
    hits = []
    for k, o in _walk_strings(insts):
        if o.get("candidate_status") != "candidate":
            continue
        if norm(o.get("candidate_text") or "").startswith(key):
            hits.append({"insn_index": k, "insn_offset": insts[k]["offset"],
                         "opcode_hex": insts[k]["opcode_hex"], "mnemonic": insts[k]["mnemonic"],
                         "operand_offset": o["offset"]})
    return key, hits


def _opnd_tok(o: dict) -> str:
    if o["code"] == "0x80":
        return "S"
    if "word" in o and o["code"] in ("0x01", "0x02", "0x81"):
        return "%s:w%d" % (o["code"], o["word"])
    return "%s:#%d" % (o["code"], o["high"])


def insn_tok(i: dict) -> str:
    s = "%s(%s)" % (i["mnemonic"], ",".join(_opnd_tok(o) for o in i["operands"]))
    if i["count_operands"]:
        s += "[%s]" % ",".join(_opnd_tok(o) for o in i["count_operands"])
    return s


def feature_set(insts: list[dict], family: str) -> set[str]:
    out: set[str] = set()
    for i in insts:
        if family == "mnem":
            out.add("M:" + i["mnemonic"])
        elif family == "insn":
            out.add(insn_tok(i))
        elif family == "wordref":
            for o in i["operands"] + i["count_operands"]:
                if o["code"] in ("0x01", "0x81") and "word" in o:
                    out.add("W:%d" % o["word"])
    return out


def window(insts: list[dict], k: int) -> dict:
    """The three windows around the anchor at index k, with walk-gap and flow-break notes."""
    lo = max(0, k - BEFORE)
    before = insts[lo:k]
    after = insts[k + 1:k + 1 + AFTER]
    brk = None
    for j in range(len(before) - 1, -1, -1):
        if before[j]["mnemonic"] in FLOW_BREAKS:
            brk = j
            break
    since = before[brk + 1:] if brk is not None else before
    span = insts[lo:k + 1 + AFTER]
    gaps = sum(1 for a, b in zip(span, span[1:]) if a["offset"] + a["length"] != b["offset"])
    breaks_before = [j for j in range(len(before)) if before[j]["mnemonic"] in FLOW_BREAKS]
    return {
        "anchor": [insts[k]],
        "before": before,
        "before_since_break": since,
        "after": after,
        "before_count": len(before),
        "after_count": len(after),
        "full": len(before) == BEFORE and len(after) == AFTER,
        "gaps": gaps,
        "flow_breaks_before": len(breaks_before),
        "since_break_count": len(since),
        "break_mnemonic": before[brk]["mnemonic"] if brk is not None else None,
    }


def _view(i: dict) -> dict:
    return {"offset": i["offset"], "opcode_hex": i["opcode_hex"], "mnemonic": i["mnemonic"],
            "insn": insn_tok(i)}


def scored(events: list[dict]) -> list[dict]:
    return [e for e in events if e["role"] in ("dark", "control")]


def discriminate(events: list[dict], family: str, scope: str) -> dict:
    """Shared-by-all, dark-common, dark-discriminating and control-discriminating sets."""
    sc = scored(events)
    sets = {e["key"]: feature_set(e["windows"][scope], family) for e in sc}
    darks = [e["key"] for e in sc if e["role"] == "dark"]
    ctrls = [e["key"] for e in sc if e["role"] == "control"]
    shared = set.intersection(*[sets[k] for k in sets]) if sets else set()
    dark_common = set.intersection(*[sets[k] for k in darks]) if darks else set()
    ctrl_common = set.intersection(*[sets[k] for k in ctrls]) if ctrls else set()
    dark_union = set.union(*[sets[k] for k in darks]) if darks else set()
    ctrl_union = set.union(*[sets[k] for k in ctrls]) if ctrls else set()
    dark_disc = dark_common - ctrl_union
    ctrl_disc = ctrl_common - dark_union
    dark_partial = {f for f in dark_union - ctrl_union
                    if sum(1 for k in darks if f in sets[k]) in (1, 2)}
    union = set.union(*[sets[k] for k in sets]) if sets else set()
    return {
        "family": family,
        "scope": scope,
        "search_space": len(union),
        "shared_all_count": len(shared),
        "shared_all_sample": sorted(shared)[:12],
        "dark_common_count": len(dark_common),
        "dark_discriminating": sorted(dark_disc),
        "control_discriminating": sorted(ctrl_disc),
        "dark_partial_exclusive_count": len(dark_partial),
        "dark_partial_exclusive_sample": sorted(dark_partial)[:12],
        "jaccard": _jaccard(sets, darks, ctrls),
    }


def _jaccard(sets: dict, darks: list, ctrls: list) -> dict:
    def mean(pairs):
        vals = []
        for a, b in pairs:
            u = sets[a] | sets[b]
            vals.append(len(sets[a] & sets[b]) / len(u) if u else 1.0)
        return round(sum(vals) / len(vals), 4) if vals else None
    dd = [(a, b) for idx, a in enumerate(darks) for b in darks[idx + 1:]]
    cc = [(a, b) for idx, a in enumerate(ctrls) for b in ctrls[idx + 1:]]
    dc = [(a, b) for a in darks for b in ctrls]
    return {"dark_dark": mean(dd), "control_control": mean(cc), "dark_control": mean(dc)}


def verdict_of(events: list[dict], analyses: list[dict]) -> dict:
    sc = scored(events)
    problems = []
    for e in sc:
        if e["status"] != "ok":
            problems.append("%s: %s" % (e["key"], e["status"]))
        elif not e["window_info"]["full"] or e["window_info"]["gaps"]:
            problems.append("%s: window short or gapped" % e["key"])
    comparable = not problems
    by = {(a["family"], a["scope"]): a for a in analyses}
    robust, candidates = [], []
    for fam in FAMILIES:
        for scope in SCOPES:
            for tok in by[(fam, scope)]["dark_discriminating"]:
                if scope == "before" and tok in by[(fam, "before-since-break")]["dark_discriminating"]:
                    robust.append({"family": fam, "token": tok})
                if scope in ("before", "before-since-break", "after", "anchor"):
                    candidates.append({"family": fam, "scope": scope, "token": tok})
    if not comparable:
        verdict, reason = "inconclusive", "windows not comparable: " + "; ".join(problems)
    elif robust:
        verdict = "supported"
        reason = "%d dark discriminator(s) in the 15-instruction window also in the since-break " \
                 "window; static association only" % len(robust)
    elif candidates:
        verdict = "inconclusive"
        reason = "dark discriminator(s) in some scope only, none in both the 15-instruction and " \
                 "since-break windows"
    else:
        verdict = "contradicted"
        reason = "no opcode, operand or word reference is present in all three dark windows and " \
                 "in no control window, in any scope, with all windows comparable"
    return {"verdict": verdict, "reason": reason, "comparable": comparable,
            "problems": problems, "robust": robust, "candidates": candidates[:40],
            "candidate_count": len(candidates)}


def _unscored_check(events: list[dict], verdict: dict) -> list[dict]:
    """A prediction for the unscored events, not a test: a window that holds the dark
    discriminator (the robust tokens, before scope) would be predicted dark. No colour is
    measured for these texts, so the prediction is only checkable on a future run."""
    robust = {r["token"] for r in verdict["robust"] if r["family"] == "insn"}
    out = []
    for e in events:
        if e["role"] != "unscored" or e["windows"] is None:
            continue
        here = sorted(robust & feature_set(e["windows"]["before"], "insn"))
        out.append({"plane2": e["plane2"], "key": e["key"], "text_matched_at": e["hits"][0]["insn_offset"],
                    "discriminator_in_before_window": here,
                    "predicted_dark": bool(here)})
    return out


def setup_monster_census(insts: list[dict], events: list[dict]) -> list[dict]:
    """Every SETUP_MONSTER in the walk, its literal operands, the next instruction, and the
    matched event string (if any) within the next three instructions."""
    anchor_at = {e["hits"][0]["insn_index"]: e for e in events if len(e["hits"]) == 1}
    out = []
    for k, i in enumerate(insts):
        if i["mnemonic"] != "SETUP_MONSTER":
            continue
        near = [anchor_at[j] for j in range(k + 1, min(k + 4, len(insts))) if j in anchor_at]
        out.append({"offset": i["offset"], "insn": insn_tok(i),
                    "next_mnemonic": insts[k + 1]["mnemonic"] if k + 1 < len(insts) else None,
                    "event_within_3": [{"plane2": e["plane2"], "role": e["role"]} for e in near]})
    return out


def run(source: bytes, source_name: str, block_id: Optional[int], index: Optional[int]) -> dict:
    res = W.run(source, source_name, block_id, index, expect=[])
    spec = res["spec_menus"]
    insts = spec["instructions"]
    events = []
    for n, ev in enumerate(EVENTS):
        key, hits = locate(insts, ev["text"])
        rec = {"index": n, "plane2": ev["plane2"], "role": ev["role"], "colour": ev["colour"],
               "tag": ev["tag"], "key": key, "hits": hits}
        if len(hits) == 1:
            rec["status"] = "ok"
            k = hits[0]["insn_index"]
            w = window(insts, k)
            rec["windows"] = {"anchor": w["anchor"], "before": w["before"],
                              "before-since-break": w["before_since_break"],
                              "after": w["after"]}
            rec["window_info"] = {x: w[x] for x in ("before_count", "after_count", "full", "gaps",
                                                    "flow_breaks_before", "since_break_count",
                                                    "break_mnemonic")}
        else:
            rec["status"] = "missing" if not hits else "ambiguous"
            rec["windows"] = None
            rec["window_info"] = None
        events.append(rec)
    # Analyses use every event that has a unique window. A scored event that is missing or
    # ambiguous makes the verdict inconclusive (see verdict_of), so its absence is labelled.
    ready = [e for e in events if e["windows"] is not None]
    analyses = []
    for fam in FAMILIES:
        for scope in SCOPES:
            analyses.append(discriminate(ready, fam, scope))
    verdict = verdict_of(events, analyses)
    predictions = _unscored_check(events, verdict)
    census = setup_monster_census(insts, events)
    listing = []
    for e in events:
        row = {"index": e["index"], "plane2": e["plane2"], "role": e["role"],
               "colour": e["colour"], "tag": e["tag"], "key": e["key"], "status": e["status"],
               "hits": e["hits"], "window_info": e["window_info"]}
        if e["windows"] is not None:
            row["before"] = [_view(i) for i in e["windows"]["before"]]
            row["after"] = [_view(i) for i in e["windows"]["after"]]
            row["anchor"] = [_view(i) for i in e["windows"]["anchor"]]
        listing.append(row)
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
            "statement": "the dark ceiling colour (plane-2 129, 137, 141) is set by opcodes or "
                         "operands in the event's own code that those three share and the "
                         "white and cyan events do not",
            "verdict": verdict["verdict"],
            "verdict_rule": "inconclusive when the windows are not comparable (a scored event "
                            "missing or ambiguous, or a window short or gapped); supported when a "
                            "dark discriminator in the 15-instruction window also appears in the "
                            "since-break window; inconclusive when one appears in some scope only; "
                            "contradicted when no dark discriminator appears in any scope of "
                            "comparable windows",
            "reason": verdict["reason"],
        },
        "source": {"file": source_name, "sha256": hashlib.sha256(source).hexdigest(),
                   "size": len(source)},
        "block": res["block"],
        "walk": {"framing": PRIMARY, "instruction_count": len(insts),
                 "stop": spec["stop"], "walked_bytes": spec["stop"]["distance"]["walked_bytes"]},
        "windows": {"before": BEFORE, "after": AFTER, "key_length": KEY_LEN,
                    "flow_breaks": list(FLOW_BREAKS)},
        "events": listing,
        "analyses": analyses,
        "verdict": verdict,
        "unscored_prediction": predictions,
        "setup_monster_census": census,
        "scored_ok": sum(1 for e in ready if e["role"] in ("dark", "control")),
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _seq(insts: list[dict]) -> str:
    return " ".join(i["mnemonic"] for i in insts) or "(none)"


def render_md(doc: dict) -> str:
    h = doc["hypothesis"]
    v = doc["verdict"]
    lines = [
        "# Event prelude compare (T9.3): is the dark ceiling a property of the event's opcodes?",
        "",
        "Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.",
        "Tool: [`tools/por_event_prelude_compare.py`](../tools/por_event_prelude_compare.py). "
        "Test: `tests/test_por_event_prelude_compare.py`. Output (git-ignored): "
        "`data/work/por-event-prelude-compare/por_event_prelude_compare.{json,md}`.",
        "",
        "Hypothesis P: " + h["statement"] + ". Association only; no cause is claimed.",
        "",
        "## Verdict on P: %s" % v["verdict"].upper(),
        "",
        "%s" % _md(v["reason"]),
        "",
        "Rule: %s." % _md(h["verdict_rule"]),
        "",
        "## Method",
        "",
        "- Source: `%s` (ECL block %d, TOC index %d), walk framing `%s` from byte 22. The walk "
        "is reused from `tools/por_ecl_menu_walk.py`. It reaches %d instructions and stops at "
        "`%s` at offset %d (%.4f of the block; the rest is undecoded)."
        % (doc["source"]["file"], doc["block"]["block_id"], doc["block"]["toc_index"],
           doc["walk"]["framing"], doc["walk"]["instruction_count"], doc["walk"]["stop"]["kind"],
           doc["walk"]["stop"]["offset"],
           doc["walk"]["stop"]["distance"]["share_of_block_length"]),
        "- Each event string is found by its first %d characters (whitespace collapsed); it must "
        "match exactly one 0x80 operand. The anchor is the instruction that carries that operand. "
        "Windows: the %d instructions before and the %d after, in the same linear walk."
        % (doc["windows"]["key_length"], doc["windows"]["before"], doc["windows"]["after"]),
        "- Scopes: `anchor`, `before`, `before-since-break` (cut after the last EXIT, RETURN or "
        "GOTO in the 15), `after`. Families: `mnem` (mnemonic), `insn` (mnemonic with operand "
        "classes and values), `wordref` (word addresses referenced).",
        "- Shared by all scored windows is excluded: a feature in every window cannot separate "
        "the dark three from the controls.",
        "",
        "## Listing",
        "",
        "Scored rows are the dark three and the 11 measured controls; the rest are unscored. "
        "`last 3 before` are the three instructions straight before the anchor, as "
        "`mnemonic(operands)`. `15 before` and `5 after` are mnemonics only (the full operands "
        "are in the JSON).",
        "",
        "| plane 2 | role | colour (T9.1) | text key (40) | status | anchor offset | operand offset | "
        "last 3 before | 15 before (mnemonics) | 5 after (mnemonics) | gaps | flow breaks in 15 |",
        "| ---: | --- | --- | --- | --- | ---: | ---: | --- | --- | --- | ---: | ---: |",
    ]
    for row in doc["events"]:
        hit = row["hits"][0] if len(row["hits"]) == 1 else None
        wi = row["window_info"] or {}
        before = row.get("before")
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            ",".join(str(p) for p in row["plane2"]), row["role"], row["colour"] or "-",
            _md(row["key"]), row["status"],
            "%d" % hit["insn_offset"] if hit else "-",
            "%d" % hit["operand_offset"] if hit else "-",
            _md(" ; ".join(v["insn"] for v in before[-3:]) if before else "-"),
            _md(_seq(_inst_from_views(before)) if before is not None else "-"),
            _md(_seq(_inst_from_views(row["after"])) if "after" in row else "-"),
            wi.get("gaps", "-"), wi.get("flow_breaks_before", "-")))
    lines += ["", "## Discriminating features", "",
              "`search space` is the number of distinct features across the scored windows in "
              "that family and scope: the size of the set the dark-only test ran over.", ""]
    lines += ["| family | scope | search space | dark common | shared by all (excluded) | "
              "dark-discriminating | control-discriminating | dark partial (1-2 of 3, no control) |",
              "| --- | --- | ---: | ---: | ---: | --- | --- | ---: |"]
    for a in doc["analyses"]:
        lines.append("| %s | %s | %d | %d | %d | %s | %s | %d |" % (
            a["family"], a["scope"], a["search_space"], a["dark_common_count"],
            a["shared_all_count"], _md(", ".join(a["dark_discriminating"]) or "none"),
            _md(", ".join(a["control_discriminating"]) or "none"),
            a["dark_partial_exclusive_count"]))
    lines += ["", "Robust discriminators (in the 15-instruction window and in the since-break "
              "window): " + (_md("; ".join("%s (%s)" % (r["token"], r["family"])
                                          for r in v["robust"])) if v["robust"] else "none") + ".",
              ""]
    lines += ["## Unscored events: prediction, not a test", "",
              "| plane 2 | text key (40) | discriminator in the 15-instruction window | "
              "predicted dark |", "| ---: | --- | --- | --- |"]
    for p in doc["unscored_prediction"]:
        lines.append("| %s | %s | %s | %s |" % (
            ",".join(str(x) for x in p["plane2"]), _md(p["key"]),
            _md(", ".join(p["discriminator_in_before_window"]) or "none"),
            "yes" if p["predicted_dark"] else "no"))
    lines += ["", "No colour is measured for these texts in the T9.1 note, so this table can only "
              "be checked by a later walk that measures them.", ""]
    lines += ["## SETUP_MONSTER census (every SETUP_MONSTER in the walk)",
              "", "| offset | instruction | next | event string within 3 instructions |",
              "| ---: | --- | --- | --- |"]
    for c in doc["setup_monster_census"]:
        ev = ", ".join("%s (%s)" % (",".join(str(x) for x in e["plane2"]), e["role"])
                       for e in c["event_within_3"]) or "none"
        lines.append("| %d | %s | %s | %s |" % (c["offset"], _md(c["insn"]),
                                               _md(c["next_mnemonic"] or "-"), _md(ev)))
    lines.append("")
    lines += ["", "Mean Jaccard of the window sets (insn family, before scope): "
              "dark with dark %s, dark with control %s, control with control %s."
              % (_fmt(_ja(doc, "insn", "before", "dark_dark")),
                 _fmt(_ja(doc, "insn", "before", "dark_control")),
                 _fmt(_ja(doc, "insn", "before", "control_control"))), ""]
    lines += ["## Limits", ""]
    for t in doc["not_claimed"] + doc["not_established"]:
        lines.append("- " + t + ".")
    lines += ["", "`playable: false`. Nothing here establishes a rule of the game.", ""]
    return "\n".join(lines)


def _ja(doc, fam, scope, key):
    for a in doc["analyses"]:
        if a["family"] == fam and a["scope"] == scope:
            return a["jaccard"][key]
    return None


def _fmt(x) -> str:
    return "n/a" if x is None else "%.3f" % x


def _inst_from_views(views: list[dict]) -> list[dict]:
    return [{"mnemonic": v["mnemonic"]} for v in views]


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def resolve_source(dax: Optional[str], install: Optional[str], ecl: Optional[int]) -> Path:
    return E.resolve_source(dax, install, ecl)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance event prelude compare (T9.3).")
    ap.add_argument("--dax", help="explicit path to an ECL DAX file")
    ap.add_argument("--install", help="PoR install folder (ECL<n>.DAX here or in POOLRAD/)")
    ap.add_argument("--ecl", type=int, default=2, help="ECL archive number (default 2)")
    ap.add_argument("--block", type=int, default=20, help="block id (default 20, GEO2/20)")
    ap.add_argument("--index", type=int, help="TOC index (only when the id repeats)")
    ap.add_argument("--out", required=True, help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    try:
        src = resolve_source(args.dax, args.install, args.ecl if args.install else None)
        out = E.validate_output_dir(src, Path(args.out))
        data = src.read_bytes()
        doc = run(data, src.name, args.block, args.index)
    except E.EclError as exc:
        print("por_event_prelude_compare: error: %s" % exc, file=sys.stderr)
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
