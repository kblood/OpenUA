#!/usr/bin/env python3
"""Pool of Radiance ECL cell-dispatch check (T12.19, hypothesis H-T; playable: false).

PRE-REGISTRATION. This docstring was written before the first run of this tool on the install.
The rule below and the settings after it are fixed; they are not changed after seeing results.
A variant that is reported is labelled post-hoc and never changes the primary verdict.

Pre-registered rule, verbatim:

H-T: In an ECL block, find every AND reading word 0xC04F with literal 0x7F; let V be its destination variable. The "cell dispatch" is an ON_GOTO or ON_GOSUB whose selector operand is V, reachable from that AND by fall-through/branches without V being overwritten. For a cell whose GEO plane-2 byte is b, the handler is table entry index (b & 0x7F), 0-based. Prediction: walking control flow from that handler entry (follow GOTO, GOSUB/RETURN, both arms of IF_* conditionals, all ON_GOTO/ON_GOSUB entries, menus fall through; stop a path at EXIT or at RETURN with empty call stack; bound the walk by a visited-set and an instruction cap), the observed on-screen string for value b is among the PRINT/PRINTCLEAR inline strings reached. Also record whether it is the FIRST string reached on the straight fall-through path.

Settings fixed with the rule (before the run):

1. Decoder: tools/por_ecl.py walk_block, spec-menus framing, linear walk from the header end. Its
   instruction starts are the only valid nodes. Nothing is re-decoded from a target.
2. Jump-target base: 0x98FE, offset = (vaddr - 0x98FE) mod 65536. This base is CONDITIONAL
   (docs/por-ecl-decoder.md, not promoted). A target that is not a linear instruction start is
   refused and reported as unresolved (not-instruction-start, beyond-decoded-region, in-header,
   out-of-block, indirect-operand). A path that reaches an unresolved target is recorded as frontier.
3. IF_* (0x16..0x1B): HYPOTHESIS. The decoder labels IF_* with no operands, and docs/por-ecl-masked-
   dispatch.md reads an IF_* as followed by a GOTO. The two arms are therefore the next instruction
   (i+1, the action, taken when the condition holds) and the one after it (i+2, taken when it fails).
   Neither arm is verified.
4. V is the AND's operand 2 (destination). The brief reads "AND [0xC04F], 0x7F -> variable"; the
   decoder labels no roles, so this is a hypothesis, consistent with ECL1/18 (the ON_GOTO at 0x01C2
   selects on [0x6E79], the AND's operand 2). Operands 0 and 1 must be {address word 0xC04F,
   literal 0x7F} in either order. Address-like operands are codes 0x01, 0x03, 0x81 (as in
   tools/por_ecl_var_refs.py). A qualifying AND whose operand 2 is not address-like is recorded as
   destination-not-address and is not used.
5. Overwrite: a node on the path after the AND whose opcode is not in READ_ONLY_OPS and has an
   address-like operand equal to V (any position) overwrites V. The node is not expanded. READ_ONLY_OPS
   is EXIT, GOTO, GOSUB, RETURN, PRINT, PRINTCLEAR, COMPARE, COMPARE_AND, IF_*, ON_GOTO, ON_GOSUB. The
   rule is conservative because operand roles are unknown; a read-only opcode is not treated as a write.
   The AND itself, re-reached in a loop, does not count (it writes V with the same result).
6. Dispatch search: stackless walk from the AND's successors (GOSUB: target and next; RETURN: not
   followed; IF_*: both arms; ON_*: all entries). A qualifying dispatch is an ON_GOTO or ON_GOSUB whose
   selector is address-like with word V.
   PRIMARY = the qualifying dispatch with the smallest (ON offset - AND offset) among those with
   ON offset > AND offset. Every qualifying dispatch is also scored and reported.
7. Handler walk: state = (instruction index, call stack). GOTO follows its target. GOSUB pushes its
   return index and follows the target. RETURN pops; RETURN with an empty stack ends that path
   (terminal return-empty-stack). ON_GOTO follows all entries. ON_GOSUB pushes the return index for each
   entry. IF_* follows both arms. EXIT and NEWECL end the path. Menus (0x15, 0x2B) fall through. Bounds:
   a visited-set of states and a cap of 4000 states, call-stack depth 8.
8. Strings: operand 0 of PRINT (0x11) and PRINTCLEAR (0x12) with code 0x80, decoded with the PoR 6-bit
   codec (tools/por_ecl.py por_6bit_values and por_char; zero values skipped). Menu items are NOT counted
   in the primary rule; a menu-inclusive variant is reported post-hoc only.
9. Straight fall-through path: from the handler entry, follow only the next instruction; stop at GOTO,
   GOSUB, ON_GOTO, ON_GOSUB, RETURN, EXIT, NEWECL. Record the first PRINT/PRINTCLEAR string on it.
   IF_* is passed through on this path (the true arm), which is part of the hypothesis in item 3.
10. Index: k = b & 0x7F. If k is at or beyond the table's count, the rule predicts no handler and the
    result is a MISS (scored, not dropped). If the entry at k is unresolved, the triple is UNSCOREABLE
    (refused), because the rule has no handler to walk.
11. Match: exact equality after collapsing runs of whitespace. Observed text and decoded text are
    both normalised the same way.
12. Observed triples: distinct (ECL block, plane-2 value, text) from three existing sources, read as
    written: data/work/por-observed-text-table/observed-text-table.json (GEO2.DAX/20, block ECL2/20);
    data/work/por-observed-text-table-a1/observed-text-table-a1.json (GEO1.DAX/18, block ECL1/18);
    data/work/por-newphlan-events/run1/newphlan-events.json (GEO3/0, the block of each recorded
    piece). A triple is scoreable only if its text occurs in its block: in the block's linear walk for
    the two tables, or as the piece decode at the recorded offset for GEO3/0. Generic prompts (the
    rules named in the sources) are excluded and listed. Value 135 (GEO3/0) is a PARTIAL observation
    and is reported in its own group, not in the primary verdict.
13. Controls (same scoreable triples): index k+1; index k-1 (below 0 is a miss); a fixed cyclic shift
    of the table, k -> (k + N//2) mod N with N the count (no fixed point for N >= 2). A control whose
    entry is unresolved is a miss.
14. Specificity of each primary hit: the number of the table's other entries whose reached strings
    contain the same text.
15. Notes known before this rule was written: the triples above were observed before the rule (T2.14,
    T12.14 and the observed-text tables). This is therefore NOT a blind test.

VERDICT (pre-registered):
- supported: hits >= 90% of the scoreable PRIMARY triples, with >= 5 distinct values over >= 2 blocks,
  and every control <= 30%.
- contradicted: hits <= 30% on >= 5 scoreable PRIMARY triples.
- inconclusive: otherwise (including zero scoreable triples).

Unscoreable reasons per triple: block-missing, string-not-in-block, no-and (no AND reads 0xC04F with
literal 0x7F), destination-not-address, no-qualifying-on (no ON_GOTO/ON_GOSUB selected by V reached from
an AND without overwrite), no-following-on, handler-unresolved:<reason>.

Scope and limits (stated, not tested here): no operand role is verified; the base 0x98FE is conditional;
IF_* semantics are a hypothesis; the walk is static; it shows reach, not that the game takes a path; it
says nothing about FRUA events, a module or playability. Pool of Radiance evidence only: no other Gold
Box title is evidence here.

Usage:
    python tools/por_ecl_cell_dispatch.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-cell-dispatch
    (or set OPENUA_POR_INSTALL). Output is refused inside the install folder; in the repository it must
    be under data/. The install is read only; its ECL files are hashed before and after the run.

Outputs in OUT: por_ecl_cell_dispatch.json and por_ecl_cell_dispatch.md (both hold retail text; both are
git-ignored under data/). No timestamps; keys are sorted; no absolute paths.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import deque
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as pe  # noqa: E402


TOOL = "tools/por_ecl_cell_dispatch.py"
SCHEMA = "openua.por-ecl-cell-dispatch"
VERSION = 1
REPO_ROOT = pe.REPO_ROOT
DATA_DIR = pe.DATA_DIR
DEFAULT_OBSERVED = DATA_DIR / "work"
ENV_INSTALL = "OPENUA_POR_INSTALL"

VBASE = pe.POR_VBASE
MAX_STATES = 4000
MAX_STACK = 8
ADDR_CODES = (0x01, 0x03, 0x81)
TARGET_CODES = (0x01, 0x02, 0x81)
STRING_CODE = 0x80
C04F = 0xC04F
LIT = 0x7F
OP_EXIT, OP_GOTO, OP_GOSUB = 0x00, 0x01, 0x02
OP_AND, OP_RETURN, OP_NEWECL = 0x2F, 0x13, 0x20
OP_PRINT, OP_PRINTCLEAR = 0x11, 0x12
OP_ON_GOTO, OP_ON_GOSUB = 0x25, 0x26
IF_OPS = frozenset(range(0x16, 0x1C))
MENU_OPS = frozenset({0x15, 0x2B})
PRINT_OPS = frozenset({OP_PRINT, OP_PRINTCLEAR})
ON_OPS = frozenset({OP_ON_GOTO, OP_ON_GOSUB})
READ_ONLY_OPS = frozenset({OP_EXIT, OP_GOTO, OP_GOSUB, OP_RETURN, OP_PRINT, OP_PRINTCLEAR,
                           0x03, 0x14, OP_ON_GOTO, OP_ON_GOSUB}) | IF_OPS
BRANCH_STOP = frozenset({OP_EXIT, OP_GOTO, OP_GOSUB, OP_RETURN, OP_NEWECL, OP_ON_GOTO, OP_ON_GOSUB})
CONTROLS = ("index_plus_1", "index_minus_1", "cyclic_shift")
SOURCE_TABLE_GEO2 = "por-observed-text-table/observed-text-table.json"
SOURCE_TABLE_A1 = "por-observed-text-table-a1/observed-text-table-a1.json"
SOURCE_NEWPHLAN = "por-newphlan-events/run1/newphlan-events.json"
GEO2_BLOCK = "ECL2/20"
A1_BLOCK = "ECL1/18"
NEWPHLAN_DAX = 3


class ToolError(Exception):
    """A named refusal (exit 2, nothing written)."""


# --------------------------------------------------------------------------
# Operand helpers (same field meanings as tools/por_ecl.py operand_dict)
# --------------------------------------------------------------------------

def norm(text: str) -> str:
    return " ".join(text.split())


def _is_addr(o: dict) -> bool:
    return o.get("code") in ADDR_CODES


def _lit(o: dict) -> Optional[int]:
    if o.get("code") == 0x00:
        return o["high"]
    if o.get("code") == 0x02:
        return o["word"]
    return None


def decode_text(payload: bytes) -> str:
    """PoR 6-bit codec, identical to tools/por_ecl.por_string_record (zero values skipped)."""
    codes = [pe.por_char(v) for v in pe.por_6bit_values(payload) if v != 0]
    return norm("".join(chr(c) if 0x20 <= c <= 0x7E else "\\x%02X" % c for c in codes))


# --------------------------------------------------------------------------
# One decoded ECL block: linear instruction list, targets, flow, walks
# --------------------------------------------------------------------------

class Program:
    def __init__(self, block: bytes, framing: str = "spec-menus"):
        self.block = bytes(block)
        self.header = pe.parse_header(self.block)
        insts, _edges, stop = pe.walk_block(self.block, framing)
        self.insts = insts
        self.stop = stop
        self.n = len(insts)
        self.idx_of = {ins.offset: i for i, ins in enumerate(insts)}
        self.decoded_end = pe.ECL_HEADER_LEN + sum(ins.length for ins in insts)
        self.tail = "end-of-block" if stop.kind == "end-of-block" else "decode-stop"
        self._walks: dict = {}
        self._straight: dict = {}
        self._all_strings: Optional[set] = None

    # -- strings ----------------------------------------------------------
    def operand_text(self, o: dict) -> Optional[str]:
        if o.get("code") != STRING_CODE or o.get("string_len") is None:
            return None
        start = o["offset"] + 2
        return decode_text(self.block[start:start + o["string_len"]])

    def string_text(self, ins: pe.Instruction) -> Optional[str]:
        return self.operand_text(ins.operands[0]) if ins.operands else None

    def all_strings(self) -> set:
        if self._all_strings is None:
            out = set()
            for ins in self.insts:
                for o in ins.operands + ins.count_operands:
                    t = self.operand_text(o)
                    if t is not None:
                        out.add(t)
            self._all_strings = out
        return self._all_strings

    # -- targets ----------------------------------------------------------
    def target(self, o: dict) -> dict:
        if o.get("code") not in TARGET_CODES:
            return {"vaddr": None, "offset": None, "idx": None, "reason": "indirect-operand"}
        vaddr = o["word"]
        off = (vaddr - VBASE) & 0xFFFF
        if off < pe.ECL_HEADER_LEN:
            reason = "in-header"
        elif off >= len(self.block):
            reason = "out-of-block"
        elif off in self.idx_of:
            return {"vaddr": vaddr, "offset": off, "idx": self.idx_of[off], "reason": "instruction-start"}
        elif off < self.decoded_end:
            reason = "not-instruction-start"
        else:
            reason = "beyond-decoded-region"
        return {"vaddr": vaddr, "offset": off, "idx": None, "reason": reason}

    def flow(self, i: int) -> dict:
        ins = self.insts[i]
        op = ins.opcode
        nxt = i + 1 if i + 1 < self.n else None
        if op in (OP_EXIT, OP_NEWECL):
            return {"kind": "terminal", "why": ins.mnemonic, "targets": [], "fall": None, "arms": []}
        if op == OP_RETURN:
            return {"kind": "return", "why": ins.mnemonic, "targets": [], "fall": None, "arms": []}
        if op == OP_GOTO:
            return {"kind": "goto", "targets": [self.target(ins.operands[0])], "fall": None, "arms": []}
        if op == OP_GOSUB:
            return {"kind": "call", "targets": [self.target(ins.operands[0])], "fall": nxt, "arms": []}
        if op == OP_ON_GOTO:
            return {"kind": "table", "targets": [self.target(o) for o in ins.count_operands],
                    "fall": None, "arms": []}
        if op == OP_ON_GOSUB:
            return {"kind": "table-call", "targets": [self.target(o) for o in ins.count_operands],
                    "fall": nxt, "arms": []}
        if op in IF_OPS:
            nxt2 = i + 2 if i + 2 < self.n else None
            return {"kind": "if", "targets": [], "fall": None, "arms": [nxt, nxt2]}
        return {"kind": "fall", "targets": [], "fall": nxt, "arms": []}

    def _succ_stackless(self, i: int) -> list:
        fl = self.flow(i)
        k = fl["kind"]
        if k in ("terminal", "return"):
            return []
        if k in ("goto", "table"):
            out = [t["idx"] for t in fl["targets"]]
        elif k in ("call", "table-call"):
            out = [t["idx"] for t in fl["targets"]] + [fl["fall"]]
        elif k == "if":
            out = list(fl["arms"])
        else:
            out = [fl["fall"]]
        return [j for j in out if j is not None]

    # -- dispatch structure -----------------------------------------------
    def dispatch(self) -> dict:
        ands = []
        for i, ins in enumerate(self.insts):
            if ins.opcode != OP_AND or len(ins.operands) != 3:
                continue
            ops = ins.operands
            c = [k for k in (0, 1) if _is_addr(ops[k]) and ops[k]["word"] == C04F]
            if len(c) != 1 or _lit(ops[1 - c[0]]) != LIT:
                continue
            rec = {"offset": ins.offset, "idx": i, "destination_code": ops[2]["code"]}
            if not _is_addr(ops[2]):
                rec.update(qualifying=False, reason="destination-not-address")
            else:
                rec.update(qualifying=True, V=ops[2]["word"], overwritten_at=[])
            ands.append(rec)
        pairs = []
        for a in ands:
            if not a["qualifying"]:
                continue
            V = a["V"]
            seen = {a["idx"]}
            q = deque(self._succ_stackless(a["idx"]))
            ons = []
            while q:
                j = q.popleft()
                if j is None or j in seen:
                    continue
                seen.add(j)
                ins = self.insts[j]
                written = ins.opcode not in READ_ONLY_OPS and any(
                    _is_addr(o) and o["word"] == V for o in ins.operands + ins.count_operands)
                if written:
                    a["overwritten_at"].append(ins.offset)
                    continue
                if ins.opcode in ON_OPS and _is_addr(ins.operands[0]) and ins.operands[0]["word"] == V:
                    ons.append(j)
                q.extend(self._succ_stackless(j))
            for j in ons:
                ins = self.insts[j]
                pairs.append({
                    "and_offset": a["offset"], "on_offset": ins.offset, "on_mnemonic": ins.mnemonic,
                    "selector_word": V, "count": len(ins.count_operands),
                    "entries": [self.target(o) for o in ins.count_operands],
                })
        return {"ands": ands, "pairs": pairs}

    # -- handler walk (stack model, pre-registered item 7) -------------------
    def walk(self, entry: int) -> dict:
        if entry in self._walks:
            return self._walks[entry]
        seen: set = set()
        q = deque([(entry, ())])
        texts: dict = {}
        menu: dict = {}
        frontier: list = []
        terminals: list = []
        cap = False

        def push(target: dict, st: tuple, src: int) -> None:
            if target["idx"] is None:
                frontier.append({"offset": src, "reason": target["reason"], "vaddr": target["vaddr"]})
            else:
                q.append((target["idx"], st))

        def tail(src: int) -> None:
            if self.tail == "decode-stop":
                frontier.append({"offset": src, "reason": "decode-stop"})
            else:
                terminals.append({"offset": src, "why": "end-of-block"})

        while q:
            if len(seen) >= MAX_STATES:
                cap = True
                break
            i, st = q.popleft()
            if (i, st) in seen:
                continue
            seen.add((i, st))
            ins = self.insts[i]
            if ins.opcode in PRINT_OPS:
                t = self.string_text(ins)
                if t is not None:
                    texts.setdefault(t, ins.offset)
            elif ins.opcode in MENU_OPS:
                # post-hoc variant only: the menu prompt (a fixed string operand) and its choices
                for o in ins.operands + ins.count_operands:
                    t = self.operand_text(o)
                    if t is not None:
                        menu.setdefault(t, ins.offset)
            fl = self.flow(i)
            k = fl["kind"]
            if k == "terminal":
                terminals.append({"offset": ins.offset, "why": fl["why"]})
            elif k == "return":
                if not st:
                    terminals.append({"offset": ins.offset, "why": "return-empty-stack"})
                elif st[-1] is None:
                    terminals.append({"offset": ins.offset, "why": "return-past-end"})
                else:
                    q.append((st[-1], st[:-1]))
            elif k == "goto":
                push(fl["targets"][0], st, ins.offset)
            elif k == "call":
                if len(st) >= MAX_STACK:
                    frontier.append({"offset": ins.offset, "reason": "stack-depth"})
                else:
                    push(fl["targets"][0], st + (fl["fall"],), ins.offset)
            elif k == "table":
                if not fl["targets"]:
                    terminals.append({"offset": ins.offset, "why": "empty-table"})
                for t in fl["targets"]:
                    push(t, st, ins.offset)
            elif k == "table-call":
                if len(st) >= MAX_STACK:
                    frontier.append({"offset": ins.offset, "reason": "stack-depth"})
                else:
                    for t in fl["targets"]:
                        push(t, st + (fl["fall"],), ins.offset)
            elif k == "if":
                for arm in fl["arms"]:
                    if arm is None:
                        tail(ins.offset)
                    else:
                        q.append((arm, st))
            else:
                if fl["fall"] is None:
                    tail(ins.offset)
                else:
                    q.append((fl["fall"], st))
        res = {"texts": texts, "menu_texts": menu, "states": len(seen), "cap_hit": cap,
               "frontier": frontier, "terminals": terminals}
        self._walks[entry] = res
        return res

    def straight(self, entry: int) -> dict:
        """Pre-registered item 9: first PRINT/PRINTCLEAR string on the straight fall-through path."""
        if entry in self._straight:
            return self._straight[entry]
        i = entry
        res = None
        steps = 0
        while i is not None and steps < MAX_STATES:
            steps += 1
            ins = self.insts[i]
            if ins.opcode in PRINT_OPS:
                t = self.string_text(ins)
                if t is not None:
                    res = {"text": t, "offset": ins.offset, "stop": "string"}
                    break
            if ins.opcode in BRANCH_STOP:
                res = {"text": None, "offset": ins.offset, "stop": "branch:" + ins.mnemonic}
                break
            i = i + 1 if i + 1 < self.n else None
        if res is None:
            res = {"text": None, "offset": None,
                   "stop": "decode-stop" if self.tail == "decode-stop" else "end-of-block"}
        self._straight[entry] = res
        return res


# --------------------------------------------------------------------------
# Scoring (pre-registered)
# --------------------------------------------------------------------------

def cyclic_shift(k: int, n: int) -> int:
    return (k + n // 2) % n


def control_index(name: str, k: int, n: int) -> Optional[int]:
    if name == "index_plus_1":
        j = k + 1
    elif name == "index_minus_1":
        j = k - 1
    else:
        j = cyclic_shift(k, n) if n >= 2 else k
    return j if 0 <= j < n else None


def score_entry(prog: Program, pair: dict, index: Optional[int], text: str) -> dict:
    """Hit / miss / unscoreable for one table index of one dispatch."""
    n = len(pair["entries"])
    if index is None or index >= n or index < 0:
        return {"result": "miss", "reason": "index-out-of-range"}
    t = pair["entries"][index]
    if t["idx"] is None:
        return {"result": "unscoreable", "reason": "handler-unresolved:" + t["reason"]}
    w = prog.walk(t["idx"])
    return {"result": "hit" if text in w["texts"] else "miss", "reason": None,
            "entry_offset": t["offset"], "reached": len(w["texts"])}


def score_triple(prog: Program, pairs: list, triple: dict, dispatch_key: Optional[dict]) -> dict:
    text, b = triple["text"], triple["value"]
    k = b & 0x7F
    rec = {"status": "scoreable", "reason": None}
    if dispatch_key is None:
        return dict(rec, status="unscoreable", reason=triple.get("_no_dispatch_reason", "no-qualifying-on"))
    pair = dispatch_key
    n = len(pair["entries"])
    main_res = score_entry(prog, pair, k, text)
    if main_res["result"] == "unscoreable":
        return dict(rec, status="unscoreable", reason=main_res["reason"], index=k, count=n,
                    on_offset=pair["on_offset"], and_offset=pair["and_offset"])
    hit = main_res["result"] == "hit"
    controls = {}
    for name in CONTROLS:
        ci = control_index(name, k, n)
        cres = score_entry(prog, pair, ci, text)
        # an unresolved or out-of-range control is a prediction that reaches nothing: a miss, never dropped
        controls[name] = {"index": ci, "result": "hit" if cres["result"] == "hit" else "miss"}
    base = dict(rec, index=k, count=n, on_offset=pair["on_offset"], and_offset=pair["and_offset"],
                hit=hit, specificity_of=max(n - 1, 0), controls=controls)
    if k >= n:
        # the rule predicts no handler for this value: a scored miss, with nothing reached
        return dict(base, entry_offset=None, reached_strings=0, frontier=0, cap_hit=False,
                    specificity_other_entries=0, straight_first_text=None, straight_stop="no-entry",
                    straight_first_is_observed=False, menu_variant_hit=False,
                    reason="index-out-of-range")
    walk = prog.walk(pair["entries"][k]["idx"])
    straight = prog.straight(pair["entries"][k]["idx"])
    spec = 0
    for j in range(n):
        if j == k or pair["entries"][j]["idx"] is None:
            continue
        if text in prog.walk(pair["entries"][j]["idx"])["texts"]:
            spec += 1
    menu_hit = text in walk["texts"] or text in walk["menu_texts"]
    return dict(base, entry_offset=pair["entries"][k]["offset"],
                reached_strings=len(walk["texts"]), frontier=len(walk["frontier"]),
                cap_hit=bool(walk["cap_hit"]), specificity_other_entries=spec,
                straight_first_text=straight["text"], straight_stop=straight["stop"],
                straight_first_is_observed=(straight["text"] == text),
                menu_variant_hit=menu_hit, reason=None)


def choose_primary(pairs: list) -> Optional[dict]:
    """Pre-registered item 6: nearest following ON node after its AND."""
    cand = [p for p in pairs if p["on_offset"] > p["and_offset"]]
    if not cand:
        return None
    return min(cand, key=lambda p: (p["on_offset"] - p["and_offset"], p["on_offset"]))


def verdict_of(scored: list) -> dict:
    """Pre-registered VERDICT over the primary, scoreable triples."""
    sc = [r for r in scored if r["status"] == "scoreable"]
    n = len(sc)
    hits = sum(1 for r in sc if r["hit"])
    values = sorted({r["value"] for r in sc})
    blocks = sorted({r["block"] for r in sc})
    ctrl = {}
    for name in CONTROLS:
        ch = sum(1 for r in sc if r["controls"][name]["result"] == "hit")
        ctrl[name] = {"hits": ch, "scoreable": n, "fraction": round(ch / n, 4) if n else None}
    frac = hits / n if n else None
    if n and frac >= 0.9 and len(values) >= 5 and len(blocks) >= 2 and \
            all(c["fraction"] is not None and c["fraction"] <= 0.3 for c in ctrl.values()):
        label = "supported"
    elif n >= 5 and frac <= 0.3:
        label = "contradicted"
    else:
        label = "inconclusive"
    return {"verdict": label, "hits": hits, "scoreable": n,
            "fraction": round(frac, 4) if frac is not None else None,
            "distinct_values": len(values), "values": values, "blocks": blocks,
            "controls": ctrl}


# --------------------------------------------------------------------------
# Install and observed sources
# --------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_install(install: Path) -> tuple[dict, dict, dict, dict]:
    """Decode every block of ECL1..ECL8. Returns (blocks, dax_info, failures, paths)."""
    blocks: dict = {}
    dax_info: dict = {}
    failures: list = []
    paths: dict = {}
    for dax_no in range(1, 9):
        path = pe.resolve_source(None, str(install), dax_no)
        data = path.read_bytes()
        paths[path.name] = path
        dax_info[path.name] = {"sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data)}
        entries, data_base = pe.parse_dax(data)
        for e in entries:
            key = "ECL%d/%d" % (dax_no, e.block_id)
            comp = data[data_base + e.data_offset:data_base + e.data_offset + e.comp_size]
            try:
                block = pe.rle_decode(comp, e.raw_size)
                prog = Program(block)
            except pe.EclError as exc:
                failures.append({"block": key, "reason": str(exc)})
                continue
            blocks[key] = {"prog": prog, "dax": path.name, "toc_index": e.index,
                           "block_id": e.block_id, "raw_size": e.raw_size}
    return blocks, dax_info, failures, paths


def _load_json(path: Path) -> dict:
    if not path.is_file():
        raise ToolError("observed-text source missing: %s" % path)
    return json.loads(path.read_text(encoding="utf-8"))


def build_triples(observed_dir: Path, blocks: dict) -> tuple[list, list, dict]:
    """Returns (scoreable-group triples, excluded rows, source hashes)."""
    p2 = observed_dir / SOURCE_TABLE_GEO2
    pa = observed_dir / SOURCE_TABLE_A1
    pn = observed_dir / SOURCE_NEWPHLAN
    g2 = _load_json(p2)
    a1 = _load_json(pa)
    nw = _load_json(pn)
    hashes = {"geo2_table": hashlib.sha256(p2.read_bytes()).hexdigest(),
              "a1_table": hashlib.sha256(pa.read_bytes()).hexdigest(),
              "newphlan": hashlib.sha256(pn.read_bytes()).hexdigest()}
    generic = {norm(x) for x in g2["rules"]["doc"]} | {norm(a1["rules"]["generic_prompt"])}
    triples: list = []
    excluded: list = []

    def add(source, group, block, value, text, **extra):
        t = {"source": source, "group": group, "block": block, "value": value, "text": text}
        t.update(extra)
        triples.append(t)

    for v in g2["blocks"]["GEO2.DAX/20"]["values"]:
        val = v["value"]
        if v["status"] != "specific":
            excluded.append({"source": "geo2-20-table", "block": GEO2_BLOCK, "value": val,
                             "text": None, "reason": "status %s (no specific text)" % v["status"]})
            continue
        for s in v["strings"]:
            t = norm(s["text"])
            if t in generic or s.get("generic_prompt"):
                excluded.append({"source": "geo2-20-table", "block": GEO2_BLOCK, "value": val,
                                 "text": t, "reason": "generic prompt (rule of the source table)"})
                continue
            add("geo2-20-table", "primary", GEO2_BLOCK, val, t, cells=s["cells"],
                thin=bool(v.get("thin")), within_cell_conflict=bool(v.get("within_cell_conflict")),
                evidence="linear-walk")

    for v in a1["values"]:
        val = v["value"]
        if v["status"] != "own-specific":
            excluded.append({"source": "a1-table", "block": A1_BLOCK, "value": val, "text": None,
                             "reason": "status %s (no own specific text)" % v["status"]})
            continue
        for s in v["strings"]:
            t = norm(s["text"])
            if t in generic:
                excluded.append({"source": "a1-table", "block": A1_BLOCK, "value": val,
                                 "text": t, "reason": "generic prompt (rule of the source table)"})
                continue
            add("a1-table", "primary", A1_BLOCK, val, t, cells=s["cells"],
                thin=bool(v.get("thin")), evidence="linear-walk")

    events_text = {e["value"]: norm(e["string"]) for e in nw["events"]}
    declared: dict = {}
    ram_kind: dict = {}
    for pr in nw["pairs"]:
        for h in pr["hits"]:
            key = (h["block_id"], h["operand_offset"])
            declared.setdefault(key, set()).add(h["declared_length"])
            ram_kind.setdefault(key, set()).add(h["kind"])
    for verdict in nw["verdicts"]:
        val = verdict["value"]
        group = "primary" if verdict["status"] == "full" else "partial"
        for blk, off in verdict["pieces"]:
            key = (blk, off)
            if key not in declared or len(declared[key]) != 1:
                raise ToolError("newphlan piece %s has no single declared length" % (key,))
            n_bytes = next(iter(declared[key]))
            prog_key = "ECL%d/%d" % (NEWPHLAN_DAX, blk)
            if prog_key not in blocks:
                raise ToolError("ECL block %s not in the install" % prog_key)
            block = blocks[prog_key]["prog"].block
            if block[off] != STRING_CODE or block[off + 1] != n_bytes:
                raise ToolError("newphlan piece %s is not a 0x80 header of length %d" % (key, n_bytes))
            text = decode_text(block[off + 2:off + 2 + n_bytes])
            t = norm(text)
            kinds = sorted(ram_kind.get(key, []))
            extra = {"piece_offset": off, "piece_declared_bytes": n_bytes,
                     "ram_kinds_seen": kinds, "evidence": "piece"}
            if val in events_text and val != 135:
                # 135's event string is the joined two-piece text, so only the single-piece values are compared
                extra["agrees_with_event_string"] = events_text.get(val) == t
            if group == "partial":
                extra["partial_reason"] = "value 135: first sentence observed in part, question in full"
            add("newphlan-events", group, prog_key, val, t, **extra)
    return triples, excluded, hashes


# --------------------------------------------------------------------------
# Run
# --------------------------------------------------------------------------

def analyse_blocks(blocks: dict) -> dict:
    out = {}
    for key in sorted(blocks):
        prog = blocks[key]["prog"]
        d = prog.dispatch()
        out[key] = {
            "dax": blocks[key]["dax"], "block_id": blocks[key]["block_id"],
            "toc_index": blocks[key]["toc_index"], "raw_size": blocks[key]["raw_size"],
            "linear_instructions": prog.n, "linear_stop": prog.stop.kind,
            "stop_offset": prog.stop.offset, "decoded_end": prog.decoded_end,
            # ANDs matching the rule's pattern: word 0xC04F and literal 0x7F in operands 0/1
            "and_pattern": len(d["ands"]),
            "ands": [{k: v for k, v in a.items() if k != "idx"} for a in d["ands"]],
            "qualifying_ands": sum(1 for a in d["ands"] if a["qualifying"]),
            "pairs": d["pairs"],
        }
    return out


def post_hoc_scan(blocks: dict, scored: list) -> dict:
    """POST-HOC, DESCRIPTIVE ONLY (not the pre-registered rule; never changes a verdict).

    Where in the whole install can each observed text be reached (PRINT/PRINTCLEAR strings, and menu
    prompts and choices as the post-hoc variant)? Every ON_GOTO/ON_GOSUB in
    every block, whatever its selector, is walked entry by entry (same walk as the rule), and every
    header entry slot is walked as a root. This answers "which block dispatches these strings" without
    assuming the block, and it shows how many places reach each text (specificity across the install).
    """
    texts = sorted({r["text"] for r in scored})
    hits_by_text: dict = {t: [] for t in texts}
    slot_hits: dict = {t: [] for t in texts}
    for key in sorted(blocks):
        prog = blocks[key]["prog"]
        for i, ins in enumerate(prog.insts):
            if ins.opcode not in ON_OPS:
                continue
            for k, o in enumerate(ins.count_operands):
                t = prog.target(o)
                if t["idx"] is None:
                    continue
                wk = prog.walk(t["idx"])
                for text in texts:
                    if text in wk["texts"] or text in wk["menu_texts"]:
                        hits_by_text[text].append({
                            "block": key, "on_offset": ins.offset, "on_mnemonic": ins.mnemonic,
                            "selector": (ins.operands[0]["word"] if _is_addr(ins.operands[0])
                                         else ins.operands[0].get("high")),
                            "index": k, "count": len(ins.count_operands), "entry_offset": t["offset"]})
        for ptr in prog.header["pointers"]:
            off = (ptr["vaddr"] - VBASE) & 0xFFFF
            if off not in prog.idx_of:
                continue
            wk = prog.walk(prog.idx_of[off])
            for text in texts:
                if text in wk["texts"] or text in wk["menu_texts"]:
                    slot_hits[text].append({"block": key, "slot": ptr["slot"], "entry_offset": off})
    out = []
    for text in texts:
        ids = sorted({r["id"] for r in scored if r["text"] == text})
        h = hits_by_text[text]
        out.append({"text_ids": ids, "value": sorted({r["value"] for r in scored if r["text"] == text}),
                    "on_dispatch_hits": len(h),
                    "on_dispatch_blocks": sorted({x["block"] for x in h}),
                    "on_dispatch_first": h[:12],
                    "header_slot_hits": slot_hits[text]})
    return {"label": "post-hoc, descriptive; not the pre-registered rule; never changes a verdict",
            "texts": out}


def _unscoreable_reason(block_info: dict, has_block: bool, text_in_block: bool) -> Optional[str]:
    """First failed precondition, in the order the rule needs them. None means scoreable."""
    if not has_block:
        return "block-missing"
    if not text_in_block:
        return "string-not-in-block"
    if block_info["and_pattern"] == 0:
        return "no-and"
    if block_info["qualifying_ands"] == 0:
        return "destination-not-address"
    if not block_info["pairs"]:
        return "no-qualifying-on"
    return None


def run(install: Path, observed_dir: Path) -> dict:
    blocks, dax_info, failures, paths = load_install(install)
    before = {name: info["sha256"] for name, info in dax_info.items()}
    binfo = analyse_blocks(blocks)
    triples, excluded, src_hashes = build_triples(observed_dir, blocks)
    scored = []
    per_pair: dict = {}
    empty = {"ands": [], "pairs": [], "and_pattern": 0, "qualifying_ands": 0}
    for tr in triples:
        key = tr["block"]
        has = key in blocks
        prog = blocks[key]["prog"] if has else None
        in_linear = bool(has and tr["text"] in prog.all_strings())
        in_block = has and (tr.get("evidence") == "piece" or in_linear)
        info = binfo.get(key, empty)
        reason = _unscoreable_reason(info, has, in_block)
        rec = {"id": None, "source": tr["source"], "group": tr["group"], "block": key,
               "value": tr["value"], "text": tr["text"], "in_block_linear_walk": in_linear,
               "evidence": tr.get("evidence"), "status": "unscoreable", "reason": reason}
        for extra in ("cells", "thin", "within_cell_conflict", "piece_offset", "piece_declared_bytes",
                      "ram_kinds_seen", "agrees_with_event_string", "partial_reason"):
            if extra in tr:
                rec[extra] = tr[extra]
        if reason is None:
            primary = choose_primary(info["pairs"])
            if primary is None:
                rec["reason"] = "no-following-on"
            else:
                rec.update(score_triple(prog, info["pairs"], dict(tr), primary))
        # every qualifying dispatch in the block, scored separately (reported; not in the verdict)
        if reason is None:
            for p in info["pairs"]:
                dkey = "%s@%04X->%04X" % (key, p["and_offset"], p["on_offset"])
                res = score_triple(prog, info["pairs"], dict(tr), p)
                entry = per_pair.setdefault(dkey, {"block": key, "and_offset": p["and_offset"],
                                                   "on_offset": p["on_offset"],
                                                   "count": len(p["entries"]), "rows": []})
                entry["rows"].append({"text": tr["text"], "value": tr["value"], "group": tr["group"],
                                      "status": res["status"], "hit": res.get("hit"),
                                      "reason": res.get("reason")})
        scored.append(rec)
    scored.sort(key=lambda r: (r["group"], r["block"], r["value"], r["text"]))
    for i, r in enumerate(scored, 1):
        r["id"] = "T%03d" % i
    id_of = {(r["block"], r["value"], r["text"], r["group"]): r["id"] for r in scored}
    for entry in per_pair.values():
        for row in entry["rows"]:
            row["id"] = id_of.get((entry["block"], row["value"], row["text"], row["group"]))
        entry["rows"].sort(key=lambda x: (x["group"], x["value"], x["text"]))
    primary_rows = [r for r in scored if r["group"] == "primary"]
    partial_rows = [r for r in scored if r["group"] == "partial"]
    ver = verdict_of(primary_rows)
    partial_ver = verdict_of(partial_rows)
    after = {name: sha256_file(path) for name, path in paths.items()}
    if after != before:
        raise ToolError("an ECL archive changed during analysis")
    posthoc = post_hoc_scan(blocks, scored)
    unscoreable_counts: dict = {}
    for r in scored:
        if r["status"] == "unscoreable":
            unscoreable_counts[r["reason"]] = unscoreable_counts.get(r["reason"], 0) + 1
    menu_hits = sum(1 for r in primary_rows if r.get("status") == "scoreable" and r.get("menu_variant_hit"))
    return {
        "schema": SCHEMA, "version": VERSION, "tool": TOOL,
        "status": "hypothesis-static", "playable": False, "accepted": False, "runtime_verified": False,
        "install": "Pool of Radiance (POOLRAD), read only",
        "rule": "H-T (pre-registered; see the tool docstring)",
        "vbase": {"value": "0x%04X" % VBASE, "evidence": "conditional (docs/por-ecl-decoder.md)"},
        "dax_sha256": dax_info, "observed_sha256": src_hashes,
        "decode_failures": failures,
        "blocks": binfo,
        "triples": scored,
        "excluded": sorted(excluded, key=lambda x: (x["block"], x["value"], x["text"] or "")),
        "primary_verdict": ver,
        "partial_verdict": partial_ver,
        "per_dispatch": sorted(per_pair.values(), key=lambda x: (x["block"], x["and_offset"], x["on_offset"])),
        "unscoreable_reasons": dict(sorted(unscoreable_counts.items())),
        "post_hoc_menu_variant": {"label": "post-hoc, not the pre-registered rule",
                                   "primary_scoreable_hits_with_menu_items": menu_hits},
        "post_hoc_any_dispatch": posthoc,
        "not_established": [
            "operand roles: that AND operand 2 is the destination (brief reading; decoder labels no roles)",
            "IF_* semantics (hypothesis: IF_* arms are i+1 and i+2)",
            "that the base 0x98FE is the runtime jump base (conditional)",
            "that the game takes any path the walk reaches, or that a cell reaches a dispatch at all",
            "that the GEO-to-ECL block pairing beyond the text presence check holds",
            "FRUA events, a module, runtime reachability, playability",
        ],
    }


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def _md(text) -> str:
    return "" if text is None else str(text).replace("|", "\\|")


def render_md(res: dict) -> str:
    v = res["primary_verdict"]
    lines = [
        "# Pool of Radiance ECL cell-dispatch check (T12.19, H-T)",
        "",
        "Status: HYPOTHESIS, static, read only. Verdict: **%s**. `playable: false`." % v["verdict"],
        "",
        "Primary: %d hits of %d scoreable triples (%s); %d distinct values over %d blocks."
        % (v["hits"], v["scoreable"], "n/a" if v["fraction"] is None else "%.1f%%" % (100 * v["fraction"]),
           v["distinct_values"], len(v["blocks"])),
        "",
        "## Controls (same scoreable triples)",
        "",
        "| control | hits | scoreable | fraction |",
        "|---|---:|---:|---:|",
    ]
    for name in CONTROLS:
        c = v["controls"][name]
        lines.append("| %s | %d | %d | %s |" % (name, c["hits"], c["scoreable"],
                                              "n/a" if c["fraction"] is None else "%.3f" % c["fraction"]))
    lines += ["", "## Blocks with an AND of the rule's pattern (C04F + 7F)", "",
              "| block | dax | linear instructions | stop | AND pattern | qualifying AND | qualifying dispatches |",
              "|---|---|---:|---|---:|---:|---:|"]
    for k, b in res["blocks"].items():
        if b["and_pattern"] == 0:
            continue
        lines.append("| %s | %s | %d | %s@%s | %d | %d | %d |" % (
            k, b["dax"], b["linear_instructions"], b["linear_stop"],
            "%04X" % b["stop_offset"] if b["stop_offset"] is not None else "-",
            b["and_pattern"], b["qualifying_ands"], len(b["pairs"])))
    lines += ["", "## Triples (primary and partial)", "",
              "| id | group | block | value | status | reason | index | entry | hit | straight first = observed | spec | text |",
              "|---|---|---|---:|---|---|---:|---|---|---|---:|---|"]
    for r in res["triples"]:
        hit = "" if "hit" not in r else ("yes" if r["hit"] else "no")
        lines.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s |" % (
            r["id"], r["group"], r["block"], r["value"], r["status"], _md(r["reason"]),
            _md(r.get("index", "")), _md("%s" % hex(r["entry_offset"]) if r.get("entry_offset") is not None else ""),
            hit, "" if "straight_first_is_observed" not in r else ("yes" if r["straight_first_is_observed"] else "no"),
            _md(r.get("specificity_other_entries", "")), _md(r["text"])))
    lines += ["", "## Excluded triples (not scored)", "", "| block | value | text | reason |", "|---|---:|---|---|"]
    for x in res["excluded"]:
        lines.append("| %s | %s | %s | %s |" % (x["block"], x["value"], _md(x["text"]), _md(x["reason"])))
    lines += ["", "## Unscoreable reasons", ""]
    for k, c in res["unscoreable_reasons"].items():
        lines.append("- %s: %d" % (k, c))
    lines += ["", "## Partial (135) verdict, reported separately", "",
              "- %s: %d hits of %d" % (res["partial_verdict"]["verdict"], res["partial_verdict"]["hits"],
                                       res["partial_verdict"]["scoreable"]), "",
              "## Post-hoc variant (not the rule)", "",
              "- %s" % res["post_hoc_menu_variant"]["label"],
              "- primary scoreable hits if menu items also count: %d" %
              res["post_hoc_menu_variant"]["primary_scoreable_hits_with_menu_items"], "",
              "## Post-hoc, descriptive: where each observed text is reachable in the install", "",
              "- %s" % res["post_hoc_any_dispatch"]["label"], "",
              "| text ids | value | ON dispatches reaching it (count, blocks) | header slots reaching it | text |",
              "|---|---:|---|---|---|"]
    for t in res["post_hoc_any_dispatch"]["texts"]:
        lines.append("| %s | %s | %d; %s | %s | %s |" % (
            ",".join(t["text_ids"]), ",".join(str(v) for v in t["value"]), t["on_dispatch_hits"],
            ", ".join(t["on_dispatch_blocks"]) or "-",
            ", ".join("%s slot %d" % (x["block"], x["slot"]) for x in t["header_slot_hits"]) or "-",
            "%s" % _md(t["text_ids"] and next((r["text"] for r in res["triples"] if r["id"] == t["text_ids"][0]), ""))))
    lines += ["", "## Not established", ""]
    for x in res["not_established"]:
        lines.append("- %s" % x)
    return "\n".join(lines) + "\n"


def validate_output(install: Path, out: Path) -> Path:
    dst = Path(out).resolve()
    inst = Path(install).resolve()
    if dst == inst or dst.is_relative_to(inst):
        raise ToolError("output folder must not be inside the install folder")
    repo = REPO_ROOT.resolve()
    if dst.is_relative_to(repo) and not dst.is_relative_to(DATA_DIR.resolve()):
        raise ToolError("output folder inside the repository must be under data/ (git-ignored)")
    if dst.exists() and any(dst.iterdir()):
        raise ToolError("output folder must be new or empty")
    return dst


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL cell-dispatch check (H-T; playable: false)")
    ap.add_argument("--install", help="PoR install folder (default: OPENUA_POR_INSTALL)")
    ap.add_argument("--observed-dir", default=str(DEFAULT_OBSERVED),
                    help="folder holding por-observed-text-table*, por-newphlan-events (default data/work)")
    ap.add_argument("-o", "--out", required=True)
    args = ap.parse_args(argv)
    install_text = args.install or os.environ.get(ENV_INSTALL)
    if not install_text:
        print("por_ecl_cell_dispatch: error: give --install or set %s" % ENV_INSTALL, file=sys.stderr)
        return 2
    try:
        install = Path(install_text)
        if not install.is_dir():
            raise ToolError("install folder not found")
        out = validate_output(install, Path(args.out))
        res = run(install, Path(args.observed_dir))
        out.mkdir(parents=True, exist_ok=True)
        (out / "por_ecl_cell_dispatch.json").write_text(
            json.dumps(res, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        (out / "por_ecl_cell_dispatch.md").write_text(render_md(res), encoding="utf-8", newline="\n")
    except (pe.EclError, ToolError, OSError, ValueError, KeyError) as exc:
        print("por_ecl_cell_dispatch: error: %s" % exc, file=sys.stderr)
        return 2
    v = res["primary_verdict"]
    print("verdict=%s hits=%d scoreable=%d values=%d blocks=%d playable=false" % (
        v["verdict"], v["hits"], v["scoreable"], v["distinct_values"], len(v["blocks"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
