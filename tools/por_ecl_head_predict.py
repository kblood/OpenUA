#!/usr/bin/env python3
"""Pool of Radiance ECL head prediction (T3.12): a falsifiable static prediction.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.

Question. The live run (data/work/por-text/ev-geo1-18) showed the same plaza prompt, the
ECL1.DAX/18 menu at block offset 0x0138, at the first `up` in every one of 30 cells. Those cells
held 12 distinct plane-2 bytes. The head of ECL1.DAX/18 (offsets 0x0016..0x013F) has COMPARE
instructions that read word 0xC04F against 132 (@0x002D) and 138 (@0x003A) before the plaza menu,
and an AND with 0x7F reads 0xC04F at 0x01B9 (outside the head). This tool asks whether a simple,
documented straight-line evaluator of the head, with the plane-2 value placed in word 0xC04F,
predicts the live result. For each value it reports the path, the first inline string reached,
and whether that string is the plaza prompt, or why the evaluator cannot say.

Evaluator (the whole model; any situation it does not cover stops the path as ``undetermined``):
  * Start: block offset 22 (header slot 2, vaddr 0x9914 under base 0x98FE). As a labelled,
    conditional second start, offset 45 (assumes the path reaches the first 0xC04F compare).
  * Known memory: word 0xC04F only, holding the plane-2 value (word rule below). Every other
    memory word is unknown. Literal operands (codes 0x00, 0x02) are known.
  * COMPARE: flags = sign(left - right) when both operands are known. Otherwise flags are unknown.
  * IF_EQ..IF_GE: read the flags of the last COMPARE. Unknown flags stop the path. Known flags
    decide, by the polarity rule, whether the next instruction runs or is skipped.
  * GOTO: followed to its target under base 0x98FE (``(vaddr - 0x98FE) mod 65536``) when the target
    is an instruction start before 0x0140. A target at or past 0x0140 stops the path.
  * SAVE: no effect on known words, unless one of its operands names word 0xC04F (direction is
    unverified, so this stops the path).
  * EXIT, RETURN (subroutine end; the caller is not modelled), GOSUB (effects not modelled), any
    other opcode (semantics not modelled), a revisited offset (loop) and a walk end all stop the path.
  * An instruction with an inline 0x80 string operand ends the path. The first such string is the
    first string reached; it is the plaza prompt when its candidate text equals the plaza text.

Assumption sets (each one run separately; 2 x 2 x 2 = 8 per start):
  * word rule: ``raw`` (word 0xC04F holds the plane-2 byte) or ``mask7`` (it holds that byte & 0x7F).
  * IF polarity: ``exec-on-true`` (IF true runs the next instruction, false skips it) or
    ``skip-on-true`` (the inverse).
  * COMPARE operand order: ``mem-left`` (operand 0 is the left side) or ``lit-left``. Only LT/GT
    depend on it; the head's IF after each 0xC04F compare is IF_EQ.

Verdict rule (fixed here, before the run):
  * per (value, set): ``consistent`` if the path reaches a string whose text is the plaza prompt;
    ``contradicted`` if it reaches a different string; ``inconclusive`` if the path stops undetermined.
  * per value (over the primary start's sets): ``consistent`` if every set is consistent;
    ``contradicted`` if every set is contradicted; otherwise ``inconclusive``.
  * overall (primary start): ``consistent`` if some set has all 12 values consistent and no set has a
    contradicted value; ``contradicted`` if no set has all 12 consistent and every set has a
    contradicted value; otherwise ``inconclusive``. The conditional start (45) is reported
    separately and does not change the overall verdict.

Inputs: ``--install DIR`` (ECL1.DAX in DIR or DIR/POOLRAD) or ``--dax FILE``, read only. Optional
``--events FILE`` (an events.json from the live run) is read only to cross-check the value counts.
Optional ``--word NAME=VALUE`` (repeatable, T3.15) gives the evaluator initial memory for the other ECL
words, e.g. the values tools/por_ecl_word_reader.py reads from a RAM dump. It applies to all 12 values; word
0xC04F is never set this way (it is the swept plane-2 value). Without ``--word`` the output is unchanged.
Outputs (``-o OUT``): ``por_ecl_head_predict.json`` (schema ``openua.por-ecl-head-predict`` v1) and
``por_ecl_head_predict.md``. Deterministic: no timestamps, no absolute paths.

Usage:
  python tools/por_ecl_head_predict.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-head-predict \\
      --events data/work/por-text/ev-geo1-18/events.json
  python tools/por_ecl_head_predict.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-head-predict-word \\
      --word 0x4A34=0 --word 0x4A35=0 --word 0x4AE7=0 --word 0x6DD2=0

Exit: 0 written; 2 named refusal (bad container, bad arguments, unsafe output folder).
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

SCHEMA = "openua.por-ecl-head-predict"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
JSON_NAME = "por_ecl_head_predict.json"
MD_NAME = "por_ecl_head_predict.md"

BLOCK_ID = 18
ECL_NUMBER = 1
HEAD_START = 22          # header slot 2 (documented entry, vaddr 0x9914 under base 0x98FE)
HEAD_END = 0x0140        # listing and evaluator stop at this offset
MENU_OFFSET = 0x0138     # plaza VERTICAL_MENU (spec-menus framing)
TARGET_WORD = 0xC04F     # candidate word for the cell's plane-2 byte (por-ecl-var-refs.md)
MASK = 0x7F
VBASE = 0x98FE           # conditional base (docs/por-ecl-entry-origin-probe.md); GOTO targets only
CONDITIONAL_START = 45   # first 0xC04F compare; a labelled assumption, not an established entry
PLAZA_TEXT = "THE PLAZA AHEAD IS CROWDED WITH MONSTERS. HOW WILL YOU PROCEDE?"

# Live facts (data/work/por-text/ev-geo1-18/events.json, notes "plane2=N", 30 cells).
LIVE_COUNTS = [(1, 3), (3, 1), (5, 1), (11, 4), (128, 2), (130, 1), (132, 1), (134, 1),
               (135, 4), (136, 4), (137, 4), (138, 4)]
LIVE_VALUES = [v for v, _ in LIVE_COUNTS]
LIVE_CELLS = sum(c for _, c in LIVE_COUNTS)

ADDRESS_CODES = (0x01, 0x03, 0x81)
OPERAND_KIND = {0x00: "literal-imm8", 0x02: "literal-imm16", 0x01: "memory-ref-3byte",
                0x03: "memory-ref-3byte", 0x7F: "memory-ref-2byte", 0x81: "runtime-pointer",
                0x80: "string"}
COMPARE_OPS = (0x03, 0x14)                  # COMPARE, COMPARE_AND
IF_OPS = {0x16: "IF_EQ", 0x17: "IF_NE", 0x18: "IF_LT", 0x19: "IF_GT", 0x1A: "IF_LE", 0x1B: "IF_GE"}
BRANCH_JUMP_KINDS = {0x01: "goto", 0x02: "gosub", 0x25: "on_goto", 0x26: "on_gosub"}

WORD_RULES = ("raw", "mask7")
POLARITIES = ("exec-on-true", "skip-on-true")
ORDERS = ("mem-left", "lit-left")
STARTS = (
    {"id": "entry-22", "offset": HEAD_START, "role": "primary",
     "basis": "header slot 2 (vaddr 0x9914 = offset 22 under base 0x98FE; docs/por-ecl-event-dispatch.md)"},
    {"id": "from-45", "offset": CONDITIONAL_START, "role": "conditional",
     "basis": "ASSUMED: the path reaches the first 0xC04F compare at 0x002D; not established"},
)

NOT_CLAIMED = [
    "no control flow beyond the evaluator: a stop is a stop, not a proof of the path past it",
    "no opcode semantics: the evaluator models only literal compares, IF_* on known flags, GOTO targets and SAVE",
    "no identification of the event variable: the plane-2 value is placed in word 0xC04F by assumption",
    "no runtime reachability, no accepted or playable text, no FRUA event mapping, no module",
]
NOT_ESTABLISHED = [
    "that the plane-2 byte is the word the head compares (0xC04F), under either word rule",
    "that the head starts at offset 22 at the first up (the entry is the header slot, not a run)",
    "the direction of COMPARE operands, IF polarity, and SAVE (each enumerated as an assumption)",
    "that GOTO targets resolve under base 0x98FE (conditional; used only to follow jumps)",
    "that the plaza prompt is reached by the head at all (no decoded branch edge reaches 0x0138)",
    "what the unknown memory words hold (0x4A34, 0x4AE7 and others); the evaluator does not guess them",
]
LIMITS = [
    "The evaluator stops at the first decision that reads an unknown word. Under the primary start that is "
    "the COMPARE at 0x0016, so no value's path past it is determined.",
    "A stop is 'undetermined', never 'not plaza'. Only a determined path that reaches a different string "
    "is a contradiction.",
    "The masked-word set (mask7) is an assumption with no head evidence: the AND with 0x7F is at 0x01B9, after "
    "the head, and nothing in the head writes word 0xC04F.",
    "The events file is read only for the value counts; the 'first up' and the text itself are the live note's "
    "claims (the gate's exact strings), not re-measured here.",
    "Cell ev-geo1-18#10 (plane2=136) has record status 'failed' (undecodable-after). Its gate exact strings still "
    "include the plaza prompt, so it is counted as live-plaza, with this caveat.",
]


def _hex(v: Optional[int], width: int = 4) -> Optional[str]:
    return None if v is None else ("0x%0*X" % (width, v))


def _names_target(d: dict) -> bool:
    return d["code"] in ADDRESS_CODES and d.get("word") == TARGET_WORD


def _op_row(d: dict) -> dict:
    row = {"offset": d["offset"], "code": "0x%02X" % d["code"],
           "class": OPERAND_KIND.get(d["code"], "unknown-code")}
    if d["code"] == 0x00:
        row["value"] = d["high"]
    elif d["code"] == 0x02:
        row["value"] = d["word"]
    elif d["code"] in ADDRESS_CODES:
        row["word"] = _hex(d["word"])
    elif d["code"] == 0x7F:
        row["field"] = d["high"]
    elif d["code"] == E.STRING_CODE:
        rec = d.get("por_decoded", {})
        row["string_len"] = d.get("string_len")
        row["candidate_text"] = rec.get("candidate_text")
        row["candidate_status"] = rec.get("status")
    return row


def _op_text(r: dict) -> str:
    if "word" in r:
        return "%s %s" % (r["class"], r["word"])
    if "value" in r:
        return "%s %d" % (r["class"], r["value"])
    if "field" in r:
        return "%s %d" % (r["class"], r["field"])
    return "%s (%s chars)" % (r["class"], r.get("string_len"))


# --------------------------------------------------------------------------
# Listing and annotations
# --------------------------------------------------------------------------


def listing(insts: list) -> list[dict]:
    """Instructions whose start lies in [HEAD_START, HEAD_END), with operand classes and notes."""
    rows = []
    last_cmp = None
    for inst in insts:
        if not (HEAD_START <= inst.offset < HEAD_END):
            continue
        ops = [_op_row(d) for d in inst.operands]
        cnts = [_op_row(d) for d in inst.count_operands]
        notes = []
        if inst.opcode in COMPARE_OPS:
            reads = [k for k, d in enumerate(inst.operands) if _names_target(d)]
            if reads:
                notes.append("reads word 0xC04F at operand %s" % ",".join(str(k) for k in reads))
            lits = [d.get("high") if d["code"] == 0x00 else d.get("word")
                    for d in inst.operands if d["code"] in (0x00, 0x02)]
            if lits:
                notes.append("literal %s" % ", ".join(str(v) for v in lits))
            last_cmp = inst
        elif inst.opcode in IF_OPS:
            if last_cmp is None:
                notes.append("no COMPARE earlier in the listing")
            elif any(_names_target(d) for d in last_cmp.operands):
                notes.append("flags from COMPARE 0x%04X, which reads 0xC04F" % last_cmp.offset)
            else:
                notes.append("flags from COMPARE 0x%04X (no 0xC04F)" % last_cmp.offset)
        elif inst.opcode in (0x01, 0x02) and inst.operands:
            d = inst.operands[0]
            tgt = (d["word"] - VBASE) & 0xFFFF if d["code"] in (0x01, 0x02, 0x81) else None
            inside = tgt is not None and HEAD_START <= tgt < HEAD_END
            notes.append("target vaddr 0x%04X -> offset %s under base 0x98FE; %s" % (
                d["word"], _hex(tgt), "in head" if inside else "outside head"))
        elif inst.opcode in (0x25, 0x26) and inst.operands:
            sel = inst.operands[0]
            if _names_target(sel):
                notes.append("selector reads 0xC04F")
            elif sel["code"] in ADDRESS_CODES:
                notes.append("selector word 0x%04X (not 0xC04F)" % sel["word"])
        elif inst.opcode not in COMPARE_OPS and any(
                _names_target(d) for d in inst.operands + inst.count_operands):
            notes.append("names 0xC04F in a non-compare instruction (copy or write; direction unverified)")
        rows.append({"offset": inst.offset, "offset_hex": _hex(inst.offset),
                     "opcode": inst.opcode, "opcode_hex": "0x%02X" % inst.opcode,
                     "mnemonic": inst.mnemonic, "length": inst.length,
                     "operands": ops, "count_operands": cnts, "notes": notes,
                     "names_target": any(_names_target(d) for d in inst.operands + inst.count_operands)})
    return rows


def plaza_and_slots(block: bytes, insts: list, edges: list) -> dict:
    header = E.parse_header(block)
    slots = []
    for p in header["pointers"]:
        off = (p["vaddr"] - VBASE) & 0xFFFF
        slots.append({"slot": p["slot"], "vaddr": _hex(p["vaddr"]), "offset": off, "offset_hex": _hex(off)})
    incoming = []
    for e in edges:
        if e.target_vaddr is None:
            continue
        off = (e.target_vaddr - VBASE) & 0xFFFF
        if off == MENU_OFFSET:
            incoming.append({"source": e.source, "kind": e.kind, "target_vaddr": _hex(e.target_vaddr)})
    by_off = {i.offset: i for i in insts}
    preds = []
    for off in (MENU_OFFSET - 2, MENU_OFFSET - 1):
        i = by_off.get(off)
        if i is not None:
            preds.append({"offset": off, "offset_hex": _hex(off), "mnemonic": i.mnemonic})
    return {"header_slots": slots, "menu_offset": MENU_OFFSET, "menu_offset_hex": _hex(MENU_OFFSET),
            "incoming_decoded_edges": incoming, "predecessors": preds,
            "reading": "no decoded branch edge reaches the menu; it follows an EXIT that a preceding IF_NE "
                       "either runs or skips, so its reachability depends on that IF"
            if not incoming else "one or more decoded edges reach the menu (see list)"}


# --------------------------------------------------------------------------
# Evaluator
# --------------------------------------------------------------------------


def _undet(why: str, pc: int, detail: str) -> dict:
    return {"kind": "undetermined", "why": why, "offset": pc, "offset_hex": _hex(pc), "detail": detail}


def _value(d: dict, mem: dict):
    """(known, value, unknown_word). Literals are known; memory words only if in ``mem``."""
    code = d["code"]
    if code == 0x00:
        return True, d["high"], None
    if code == 0x02:
        return True, d["word"], None
    if code in ADDRESS_CODES:
        w = d["word"]
        if w in mem:
            return True, mem[w], None
        return False, None, w
    return False, None, None  # 0x7F (8-bit field) and 0x80 (string): not modelled


def _sign(a: int, b: int) -> int:
    return (a > b) - (a < b)


def _cond(mnemonic: str, f: int) -> bool:
    return {"IF_EQ": f == 0, "IF_NE": f != 0, "IF_LT": f < 0,
            "IF_GT": f > 0, "IF_LE": f <= 0, "IF_GE": f >= 0}[mnemonic]


def _describe_unknown(w: Optional[int]) -> str:
    return "memory word 0x%04X" % w if w is not None else "an operand class not modelled"


def evaluate(insts: list, idx_of: dict, value: int, rule: str, polarity: str, order: str,
             start: int, extra: Optional[dict] = None) -> dict:
    stored = value if rule == "raw" else (value & MASK)
    mem = dict(extra or {})          # initial memory from --word (default: none)
    mem[TARGET_WORD] = stored
    pc = start
    path: list[int] = []
    seen: set[int] = set()
    decisions: list[dict] = []
    flags: Optional[dict] = None
    stop: Optional[dict] = None
    while stop is None:
        if pc >= HEAD_END:
            stop = _undet("leaves-head", pc, "execution reaches 0x%04X, at or past 0x%04X (not modelled)"
                          % (pc, HEAD_END))
            break
        if pc not in idx_of:
            stop = _undet("not-instruction-start", pc, "no decoded instruction starts at 0x%04X" % pc)
            break
        if pc in seen:
            stop = _undet("loop", pc, "revisits 0x%04X (loop not modelled)" % pc)
            break
        seen.add(pc)
        path.append(pc)
        i = idx_of[pc]
        inst = insts[i]
        strings = [d for d in inst.operands + inst.count_operands if d["code"] == E.STRING_CODE]
        if strings:
            rec = strings[0].get("por_decoded", {})
            text = rec.get("candidate_text")
            stop = {"kind": "string-reached", "offset": pc, "offset_hex": _hex(pc),
                    "mnemonic": inst.mnemonic, "text": text, "is_plaza": text == PLAZA_TEXT,
                    "detail": "first inline string operand"}
            break
        op = inst.opcode
        if op == 0x03:  # COMPARE only; COMPARE_AND (0x14) is not modelled and stops below
            if len(inst.operands) < 2:
                stop = _undet("malformed", pc, "COMPARE without two operands")
                break
            vals = [_value(d, mem) for d in inst.operands[:2]]
            unknown = [v for v in vals if not v[0]]
            if unknown:
                flags = {"known": False, "at": pc, "word": unknown[0][2]}
            else:
                left, right = (vals[0][1], vals[1][1]) if order == "mem-left" else (vals[1][1], vals[0][1])
                flags = {"known": True, "at": pc, "sign": _sign(left, right)}
            pc = pc + inst.length
            continue
        if op in IF_OPS:
            if flags is None:
                stop = _undet("no-compare", pc, "%s at 0x%04X has no COMPARE before it in the head"
                              % (inst.mnemonic, pc))
                break
            if not flags["known"]:
                stop = _undet("unknown-flags", pc, "%s at 0x%04X branches on the flags of the COMPARE at "
                              "0x%04X, which reads %s (not modelled)" % (
                                  inst.mnemonic, pc, flags["at"], _describe_unknown(flags["word"])))
                break
            if i + 1 >= len(insts):
                stop = _undet("walk-end", pc, "the walk ends after the IF at 0x%04X" % pc)
                break
            cond = _cond(inst.mnemonic, flags["sign"])
            run_next = cond if polarity == "exec-on-true" else (not cond)
            nxt = insts[i + 1]
            decisions.append({"at": pc, "at_hex": _hex(pc), "mnemonic": inst.mnemonic,
                              "flags_from": flags["at"], "flags_from_hex": _hex(flags["at"]),
                              "condition": cond, "next": nxt.offset, "next_hex": _hex(nxt.offset),
                              "action": "runs next" if run_next else "skips next"})
            if run_next:
                pc = nxt.offset
            else:
                if i + 2 >= len(insts):
                    stop = _undet("walk-end", pc, "the walk ends while skipping after 0x%04X" % pc)
                    break
                pc = insts[i + 2].offset
            continue
        if op == 0x01:  # GOTO
            d = inst.operands[0] if inst.operands else None
            if d is None or d["code"] not in (0x01, 0x02, 0x81):
                stop = _undet("indirect-target", pc, "GOTO at 0x%04X has no resolvable target operand" % pc)
                break
            tgt = (d["word"] - VBASE) & 0xFFFF
            if tgt >= HEAD_END:
                stop = _undet("leaves-head", pc, "GOTO at 0x%04X targets offset 0x%04X (at or past 0x%04X)"
                              % (pc, tgt, HEAD_END))
                break
            if tgt not in idx_of:
                stop = _undet("not-instruction-start", pc, "GOTO at 0x%04X targets 0x%04X, not an instruction start"
                              % (pc, tgt))
                break
            pc = tgt
            continue
        if op == 0x09:  # SAVE
            if any(_names_target(d) for d in inst.operands + inst.count_operands):
                stop = _undet("tested-word-written", pc, "SAVE at 0x%04X names word 0xC04F (direction unverified)"
                              % pc)
                break
            pc = pc + inst.length
            continue
        if op in (0x00, 0x13):
            stop = _undet("subroutine-end", pc, "%s at 0x%04X ends a subroutine; the caller is not modelled"
                          % (inst.mnemonic, pc))
            break
        if op == 0x02:
            stop = _undet("gosub", pc, "GOSUB at 0x%04X: subroutine effects not modelled" % pc)
            break
        stop = _undet("opcode-not-modelled", pc, "%s (0x%02X) at 0x%04X: semantics not modelled"
                      % (inst.mnemonic, op, pc))
        break
    verdict, reason = _run_verdict(stop)
    return {"path": [_hex(p) for p in path], "decisions": decisions, "stop": stop,
            "first_string": stop if stop["kind"] == "string-reached" else None,
            "verdict": verdict, "reason": reason}


def _run_verdict(stop: dict) -> tuple[str, str]:
    if stop["kind"] == "string-reached":
        if stop["is_plaza"]:
            return "consistent", "first string is the plaza prompt at %s" % stop["offset_hex"]
        return "contradicted", "first string at %s is not the plaza prompt" % stop["offset_hex"]
    return "inconclusive", "undetermined (%s): %s" % (stop["why"], stop["detail"])


def set_id(start_id: str, rule: str, polarity: str, order: str) -> str:
    return "%s|%s|%s|%s" % (start_id, rule, polarity, order)


def assumption_sets() -> list[dict]:
    rows = []
    for st in STARTS:
        for rule in WORD_RULES:
            for pol in POLARITIES:
                for order in ORDERS:
                    rows.append({"id": set_id(st["id"], rule, pol, order), "start": st["id"],
                                 "start_offset": st["offset"], "start_offset_hex": _hex(st["offset"]),
                                 "role": st["role"], "word_rule": rule, "polarity": pol, "order": order,
                                 "stored_word_0xC04F": ("plane-2 byte" if rule == "raw"
                                                        else "plane-2 byte & 0x7F")})
    return rows


def run_all(insts: list, extra: Optional[dict] = None) -> dict:
    idx_of = {i.offset: k for k, i in enumerate(insts)}
    sets = assumption_sets()
    per_value = []
    for v in LIVE_VALUES:
        row = {"value": v, "runs": {}}
        for s in sets:
            res = evaluate(insts, idx_of, v, s["word_rule"], s["polarity"], s["order"], s["start_offset"],
                           extra=extra)
            row["runs"][s["id"]] = res
        per_value.append(row)
    return {"sets": sets, "per_value": per_value}


def set_verdict(runs_by_value: list[dict], set_ids: list[str]) -> dict:
    labels = []
    for sid in set_ids:
        lab = {row["value"]: row["runs"][sid]["verdict"] for row in runs_by_value}
        vals = list(lab.values())
        if all(x == "consistent" for x in vals):
            labels.append((sid, "consistent"))
        elif any(x == "contradicted" for x in vals):
            labels.append((sid, "contradicted"))
        else:
            labels.append((sid, "inconclusive"))
    return {sid: lab for sid, lab in labels}


def overall(sv: dict, per_set_values: dict) -> dict:
    """sv: set id -> set verdict (primary sets). per_set_values: set id -> list of value verdicts."""
    rep = [s for s, lab in sv.items() if lab == "consistent"]
    any_contra = any(lab == "contradicted" for lab in sv.values())
    n = len(sv)
    undet_runs = sum(1 for vals in per_set_values.values() for x in vals if x == "inconclusive")
    total_runs = sum(len(vals) for vals in per_set_values.values())
    if rep and not any_contra:
        return {"label": "consistent", "reason": "the live result is reproduced under %d of %d primary "
                "assumption sets: %s" % (len(rep), n, ", ".join(rep))}
    all_contra = all(any(x == "contradicted" for x in vals) for vals in per_set_values.values())
    if not rep and all_contra:
        return {"label": "contradicted", "reason": "every primary assumption set has a value whose first "
                "string is not the plaza prompt"}
    return {"label": "inconclusive", "reason": "%d of %d primary runs are undetermined; no assumption set "
            "determines the first string for all 12 values%s" % (
                undet_runs, total_runs,
                "; sets disagree" if (rep and any_contra) else "")}


def path_variants(per_value: list[dict], set_ids: list[str]) -> dict:
    out = {}
    for sid in set_ids:
        groups: dict[str, list[int]] = {}
        for row in per_value:
            r = row["runs"][sid]
            key = " ".join(r["path"]) + " -> " + (r["stop"]["why"] if r["stop"]["kind"] == "undetermined"
                                                   else r["stop"]["kind"])
            groups.setdefault(key, []).append(row["value"])
        out[sid] = [{"path_and_stop": k, "values": v} for k, v in groups.items()]
    return out


def v_dependent_decisions(per_value: list[dict], set_ids: list[str]) -> dict:
    out = {}
    for sid in set_ids:
        seen: dict[str, set] = {}
        for row in per_value:
            for d in row["runs"][sid]["decisions"]:
                seen.setdefault(d["at_hex"], set()).add((d["condition"], d["action"]))
        out[sid] = sorted(k for k, vals in seen.items() if len(vals) > 1)
    return out


# --------------------------------------------------------------------------
# Events cross-check and document
# --------------------------------------------------------------------------


def events_check(path: Optional[Path]) -> Optional[dict]:
    if path is None:
        return None
    data = path.read_bytes()
    doc = json.loads(data.decode("utf-8"))
    counts: dict[int, int] = {}
    for r in doc.get("records", []):
        note = r.get("note") or ""
        if note.startswith("plane2="):
            v = int(note.split("=", 1)[1].split()[0])
            counts[v] = counts.get(v, 0) + 1
    expected = dict(LIVE_COUNTS)
    mismatches = [{"value": v, "expected": expected.get(v), "found": counts.get(v, 0)}
                  for v in sorted(set(expected) | set(counts))
                  if expected.get(v, 0) != counts.get(v, 0)]
    return {"name": path.name, "sha256": hashlib.sha256(data).hexdigest(),
            "records": len(doc.get("records", [])), "plane2_counts_match": not mismatches,
            "mismatches": mismatches}


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _disp(sid: str) -> str:
    """Set id for display only: the JSON keeps the '|' form, tables need no pipes."""
    return sid.replace("|", " / ")


def _cell(r: dict) -> str:
    if r["verdict"] == "consistent":
        return "consistent: plaza at %s" % r["first_string"]["offset_hex"]
    if r["verdict"] == "contradicted":
        return "contradicted: '%s' at %s" % ((r["first_string"]["text"] or "")[:24], r["first_string"]["offset_hex"])
    return "undetermined @%s (%s)" % (r["stop"]["offset_hex"], r["stop"]["why"])


def render_md(doc: dict) -> str:
    L = []
    a = L.append
    a("# Pool of Radiance ECL head prediction (T3.12)")
    a("")
    a("Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`. "
      "Static straight-line evaluator; every stop is 'undetermined' unless a determined path reaches a string.")
    a("")
    a("- source: `%s` (sha256 `%s`, %d bytes); block id %d, ECL%d.DAX"
      % (doc["source"]["file"], doc["source"]["sha256"], doc["source"]["size"], BLOCK_ID, ECL_NUMBER))
    if doc["events"]:
        e = doc["events"]
        a("- events file (value counts only): `%s` (sha256 `%s`, %d records); counts match: **%s**"
          % (e["name"], e["sha256"], e["records"], "yes" if e["plane2_counts_match"] else "no"))
    a("")
    v = doc["overall"]
    a("## Verdict: %s" % v["label"])
    a("")
    a(v["reason"] + ".")
    a("")
    if "initial_memory" in doc:
        im = doc["initial_memory"]
        a("Initial memory (%s): %s. Word 0xC04F is still the plane-2 value per cell." % (
            im["source"], ", ".join("`%s` = `%s`" % (k, x) for k, x in im["words"].items())))
        a("")
    a("Per value (primary start, over its 8 sets): " + ", ".join(
        "%d %s" % (row["value"], row["verdict"]) for row in doc["per_value_verdict"]) + ".")
    a("")
    a("## Head listing (offsets 0x0016..0x013F, spec-menus walk)")
    a("")
    a("Operands: `class value`. `0x0138` is the plaza VERTICAL_MENU (its item strings follow it). Notes mark "
      "compares, IF_* (with the COMPARE they read), GOTO targets under base 0x98FE, and any instruction that names "
      "word 0xC04F.")
    a("")
    a("| offset | opcode | mnemonic | len | operands | count operands | notes |")
    a("| ---: | --- | --- | ---: | --- | --- | --- |")
    for r in doc["listing"]:
        a("| %s | %s | %s | %d | %s | %s | %s |" % (
            r["offset_hex"], r["opcode_hex"], r["mnemonic"], r["length"],
            _md("; ".join(_op_text(o) for o in r["operands"])) or "-",
            _md("; ".join(_op_text(o) for o in r["count_operands"])) or "-",
            _md("; ".join(r["notes"])) or "-"))
    a("")
    pl = doc["plaza"]
    a("Plaza menu at 0x0138: incoming decoded branch edges under base 0x98FE: %d. Header slots (offset): %s. "
      "Predecessors: %s." % (len(pl["incoming_decoded_edges"]),
                             ", ".join("%d = %s" % (s["slot"], s["offset_hex"]) for s in pl["header_slots"]),
                             ", ".join("%s %s" % (p["offset_hex"], p["mnemonic"]) for p in pl["predecessors"])))
    a("")
    a(pl["reading"] + ".")
    a("")
    a("## Assumption sets")
    a("")
    a("| id | start | word 0xC04F holds | IF polarity | COMPARE order |")
    a("| --- | --- | --- | --- | --- |")
    for s in doc["sets"]:
        a("| `%s` | %s (%s) | %s | %s | %s |" % (_disp(s["id"]), s["start"], s["start_offset_hex"], s["stored_word_0xC04F"],
                                                s["polarity"], s["order"]))
    a("")
    a("exec-on-true: an IF whose condition holds runs the next instruction, and one whose condition fails skips it. "
      "skip-on-true is the inverse. COMPARE order changes only LT and GT, and the head's IFs after the 0xC04F compares "
      "are IF_EQ, so the two orders give identical results here.")
    a("")
    a("## Table: 12 values x assumption sets (primary start, offset 22)")
    a("")
    prim = [s for s in doc["sets"] if s["role"] == "primary"]
    a("| value | " + " | ".join("`%s`" % _disp(s["id"].replace("entry-22|", "")) for s in prim) + " |")
    a("| --- | " + " | ".join("---" for _ in prim) + " |")
    for row in doc["per_value_table"]:
        a("| %d | " % row["value"] + " | ".join(_md(_cell(row["runs"][s["id"]])) for s in prim) + " |")
    a("")
    a("Set verdicts: " + ", ".join("`%s` %s" % (_disp(k.replace("entry-22|", "")), val)
                                  for k, val in doc["set_verdicts"].items()) + ".")
    a("")
    a("## Conditional start (offset 45, ASSUMED reached)")
    a("")
    a("Not part of the overall verdict. Path variants per set (values grouped by the path and the stop):")
    a("")
    for sid, groups in doc["path_variants"].items():
        if not sid.startswith("from-45"):
            continue
        a("- `%s`" % _disp(sid.replace("from-45|", "")))
        for g in groups:
            a("  - %s: values %s" % (g["path_and_stop"], ", ".join(str(x) for x in g["values"])))
    a("")
    vdd = doc["v_dependent_decisions"]
    a("Decisions whose outcome differs across the 12 values (offsets, per set):")
    a("")
    for sid, offs in vdd.items():
        a("- `%s`: %s" % (_disp(sid), ", ".join(offs) if offs else "none"))
    a("")
    a("## Hypothesis labels")
    a("")
    a("| Label | Meaning here |")
    a("| --- | --- |")
    a("| HP-HEAD | The head's first string, for each live value, is the plaza prompt. HYPOTHESIS, tested by the evaluator; not promoted. |")
    a("| H-REF (carried) | 0xC04F is a compare operand in the head (por-ecl-var-refs.md). A reference, not an identification. |")
    a("")
    a("## Limits")
    a("")
    for x in doc["limits"]:
        a("- " + x)
    a("")
    a("## Not claimed")
    a("")
    for x in doc["not_claimed"]:
        a("- " + x)
    a("")
    a("## Not established")
    a("")
    for x in doc["not_established"]:
        a("- " + x)
    a("")
    return "\n".join(L) + "\n"


def run(source: bytes, source_name: str, block_id: Optional[int], index: Optional[int],
        events: Optional[Path], words: Optional[dict] = None) -> dict:
    entries, data_base = E.parse_dax(source)
    entry = E.select_entry(entries, block_id, index)
    comp = source[data_base + entry.data_offset:data_base + entry.data_offset + entry.comp_size]
    block = E.rle_decode(comp, entry.raw_size)
    header = E.parse_header(block)
    insts, edges, stop = E.walk_block(block, "spec-menus", por_strings=True)
    res = run_all(insts, extra=words)
    sets = res["sets"]
    primary_ids = [s["id"] for s in sets if s["role"] == "primary"]
    cond_ids = [s["id"] for s in sets if s["role"] == "conditional"]
    sv = set_verdict(res["per_value"], primary_ids)
    per_set_values = {sid: [row["runs"][sid]["verdict"] for row in res["per_value"]] for sid in primary_ids}
    ov = overall(sv, per_set_values)
    per_value_verdict = []
    for row in res["per_value"]:
        labs = [row["runs"][sid]["verdict"] for sid in primary_ids]
        if all(x == "consistent" for x in labs):
            lab = "consistent"
        elif all(x == "contradicted" for x in labs):
            lab = "contradicted"
        else:
            lab = "inconclusive"
        per_value_verdict.append({"value": row["value"], "verdict": lab})
    per_value_table = [{"value": row["value"], "runs": {sid: row["runs"][sid] for sid in primary_ids}}
                       for row in res["per_value"]]
    ev = events_check(events)
    extra_doc = {}
    if words:
        extra_doc["initial_memory"] = {
            "source": "--word NAME=VALUE (T3.15); the same memory for all 12 values",
            "words": {_hex(k): _hex(v) for k, v in sorted(words.items())},
            "not_a_claim": "the values are read from a run's RAM dump at DS 0x14A0; they are not the ECL file's data"}
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "accepted": False, "runtime_verified": False,
        "source": {"file": source_name, "sha256": hashlib.sha256(source).hexdigest(), "size": len(source)},
        "block": {"toc_index": entry.index, "block_id": entry.block_id, "length": len(block),
                  "header_length": E.ECL_HEADER_LEN, "magic": "0x%04X" % header["magic"],
                  "walk_stop": {"kind": stop.kind, "offset": stop.offset, "offset_hex": _hex(stop.offset)}},
        "constants": {"head_start": HEAD_START, "head_end": HEAD_END, "menu_offset": MENU_OFFSET,
                      "target_word": _hex(TARGET_WORD), "mask": MASK, "vbase": _hex(VBASE),
                      "conditional_start": CONDITIONAL_START, "plaza_text": PLAZA_TEXT},
        "live": {"values": LIVE_VALUES, "counts": {str(v): c for v, c in LIVE_COUNTS},
                 "cells": LIVE_CELLS, "result": "the same plaza prompt at the first up in every cell",
                 "caveat": "cell ev-geo1-18#10 (plane2=136) has record status 'failed'"},
        "events": ev,
        "listing": listing(insts),
        "plaza": plaza_and_slots(block, insts, edges),
        "sets": sets,
        "per_value_table": per_value_table,
        "per_value_verdict": per_value_verdict,
        "set_verdicts": sv,
        "overall": ov,
        "path_variants": path_variants(res["per_value"], [s["id"] for s in sets]),
        "v_dependent_decisions": v_dependent_decisions(res["per_value"], [s["id"] for s in sets]),
        "conditional_sets": cond_ids,
        "limits": LIMITS,
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
        **extra_doc,
    }


def parse_word_arg(text: str) -> tuple[int, int]:
    """``NAME=VALUE`` for --word: both hex (0x..) or decimal, 16-bit, NAME is an ECL word address."""
    name, sep, val = text.partition("=")
    if not sep:
        raise ValueError("--word expects NAME=VALUE, got %r" % text)
    try:
        w, v = int(name.strip(), 0), int(val.strip(), 0)
    except ValueError:
        raise ValueError("--word values must be hex (0x..) or decimal: %r" % text)
    if not (0 <= w <= 0xFFFF and 0 <= v <= 0xFFFF):
        raise ValueError("--word NAME and VALUE must be 16-bit: %r" % text)
    if w == TARGET_WORD:
        raise ValueError("--word cannot set 0xC04F: the evaluator sweeps it over the 12 plane-2 values")
    return w, v


def words_from_args(items: Optional[list]) -> Optional[dict]:
    if not items:
        return None
    out: dict = {}
    for item in items:
        w, v = parse_word_arg(item)
        if w in out and out[w] != v:
            raise ValueError("--word gives 0x%04X two different values" % w)
        out[w] = v
    return out


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL head prediction (T3.12; playable: false).")
    ap.add_argument("--dax", help="explicit path to an ECL DAX file")
    ap.add_argument("--install", help="PoR install folder (ECL1.DAX here or in POOLRAD/)")
    ap.add_argument("--ecl", type=int, default=ECL_NUMBER, help="ECL archive number with --install (default 1)")
    ap.add_argument("--block", type=int, default=BLOCK_ID, help="block id (default 18)")
    ap.add_argument("--index", type=int, help="TOC index (required when the id repeats)")
    ap.add_argument("--events", help="optional events.json from the live run (value counts cross-check)")
    ap.add_argument("--word", action="append", metavar="NAME=VALUE",
                    help="initial memory for the evaluator, e.g. --word 0x4A34=0x0000 (hex or decimal, "
                         "repeatable; default none). Not 0xC04F: that word is swept over the plane-2 values.")
    ap.add_argument("-o", "--out", required=True, help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    try:
        words = words_from_args(args.word)
        src = E.resolve_source(args.dax, args.install, args.ecl)
        data = src.read_bytes()
        guards = ([Path(args.install)] if args.install else []) + [src.parent]
        out = Path(args.out)
        for folder in guards:
            out = E.validate_output_dir(folder, out)
        events = Path(args.events) if args.events else None
        if events is not None and not events.is_file():
            raise E.EclError("events file not found")
        doc = run(data, src.name, args.block, args.index, events, words=words)
    except (E.EclError, json.JSONDecodeError, KeyError, ValueError) as exc:
        print("por_ecl_head_predict: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    print("wrote %s and %s (%s, playable=false); overall %s"
          % (JSON_NAME, MD_NAME, STATUS, doc["overall"]["label"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
