#!/usr/bin/env python3
"""Pool of Radiance ECL cell-flow check (T12.22, hypothesis H-F; playable: false).

Question: how does an ECL script get from a map cell's plane-2 byte to that cell's handler?
This tool traces the data flow statically, predicts the handler text for each plane-2 value,
and then scores the predictions against strings observed on the original game.

TWO STAGES, ENFORCED IN CODE
  predict (Stage A) reads the install's ECL and GEO DAX files only. It has no option that
    names an observed-text source, and it never imports the observed-triple builder.
  score (Stage B) reads predictions.json. It refuses the file if its SHA-256 differs from the
    recorded one (the sidecar written by predict, or --expected-sha256), and refuses if any
    install DAX changed since predict ran. It builds the observed triples with the same
    builder and exclusion list as tools/por_ecl_cell_dispatch.py.

STAGE A RULE (pre-registered; written before any Stage B run)

A1 Decode. Recursive traversal from the five header entry vectors (vaddr -> offset with
   (vaddr - 0x98FE) mod 65536; the header is 22 bytes). Decoding uses tools/por_ecl.py operand
   reading and spec-menus framing. Successors: GOTO and GOSUB target; GOSUB and ON_GOSUB also the
   next instruction; ON_GOTO/ON_GOSUB every entry; IF_* both arms (i+1 and i+2). EXIT, NEWECL and
   RETURN have no static successor. A target that is out of block, in the header, indirect or not
   decodable is recorded and the path is frontier.

A2 Qualifying AND. An AND with exactly one of operands 0/1 an address word 0xC04F and the other a
   literal 0x7F. Its destination is operand 2 (variant A) and must be an address operand.

A3 Simulation (the def-use chain). From each qualifying AND, a breadth-first walk over
   (pc, known words, last compare flags, call stack) for each plane-2 byte b. The byte is seeded
   into [0xC04F] as TAINTED. Words hold (value or unknown, tainted). TAINT IS DATA OR CONTROL: a
   value written after a branch whose compare was tainted is tainted (control dependence; this is
   how a counter that is only incremented on the search path depends on V). Transfer rules:
   - SAVE src -> dst (operand 1): dst := src.
   - ADD a, b -> dst (operand 2): dst := a + b; unknown if either is unknown.
   - AND a, b -> dst (operand 2): dst := a & b (variant B: a qualifying AND writes [0xC04F] instead).
   - COMPARE a, b sets flags (a == b, a > b, a < b) with the taint of its operands; unknown if either
     operand is unknown.
   - COMPARE_AND: flags unknown (both IF arms explored).
   - IF_EQ/NE/LT/GT/LE/GE on known flags: the taken arm is i+1 when the condition holds and i+2
     otherwise (variant C swaps these). A tainted compare taints the rest of the path (CTL). Unknown
     flags: both arms explored.
   - ON_GOTO/ON_GOSUB with a TAINTED selector (data or control): a dispatch event (index = value, entry
     = the table target), or out-of-range if index >= count, or unknown-selector if the value is
     unknown. The path ends there. An UNTAINTED known selector is an ordinary jump. An UNTAINTED
     UNKNOWN selector is a path event (unknown-selector) and makes the outcome unresolved; the rule
     does not explore its entries (that over-approximation was tried in Stage A iteration 3 and was
     too slow; see below).
   - EXIT, NEWECL: exit event. RETURN: pop, or return-empty on an empty stack.
   - Any other opcode: every address operand is written with an unknown value, tainted if any
     operand or the path was tainted (conservative; roles not verified).
   A visited set on the full state, and a cap of 5000 states per start. Hitting the cap is unresolved.

A4 Outcome per b. The union of the events of all qualifying ANDs of the block.
   - any unresolved event (unknown-selector, unresolved-target, unresolved-entry, decode-stop,
     end-of-block, cap) gives UNRESOLVED. This is strict by design: an untainted unknown ON reached
     from an AND is not known to be off the cell path, so the outcome is not decided.
   - dispatch events: one distinct (ON offset, index, entry) and no out-of-range event gives
     DISPATCH; anything else with dispatch events gives AMBIGUOUS.
   - out-of-range events only gives NO-HANDLER (index-out-of-range).
   - exit or return-empty events only gives NO-HANDLER (exit).

A5 Function. Over V = 0..127 (b = V), the outcome gives an explicit function value -> index.
   Form: identity (index = V), constant offset (index = V + d), or other. Mask invariance
   f(b) = f(b & 0x7F) is checked on the plane-2 values present in the paired GEO block with b >= 128.
   A derivation trace records the longest shortest-path trace from the AND to a dispatch (over
   V = 0..127), with the selector word, counter writes (SAVE literal, ADD literal), and the match
   compare, when present. Pattern: direct (no writes to the selector), copied-selector, or
   bounded-search (a loop on the path and a literal counter).

A6 Predictions. For each block with a qualifying AND, the outcome for each V = 0..127 and for each
   plane-2 value present in the paired GEO block. Per table entry: the PRINT/PRINTCLEAR strings
   reached from the entry (follow every arm and every ON entry; stop at EXIT or at RETURN with an
   empty stack; visited set; stack depth 8; cap 4000 states), and the straight fall-through first
   string. Pairing (hypothesis): ECL<n>/<id> with GEO<n>/<id>, the same file number and block id,
   as the observed-text tables use. The cells of each plane-2 value of the paired GEO block are listed.

A7 Variants (decided here, before scoring). A = AND destination operand 2 (main). B = a qualifying
   AND writes [0xC04F] in place (the other reading of AND [0xC04F],0x7F -> var). C = IF arms swapped
   (the main reading with the opposite arm). Only A is the verdict; B and C are reported.

STAGE B RULE (pre-registered)

B1 Observed triples: tools/por_ecl_cell_dispatch.build_triples on the same sources and exclusion
   list (generic prompts excluded; value 135 in the partial group; no triple is scored unless its
   text occurs in its block's linear walk, or as the piece decode for GEO3/0).
B2 A triple is scoreable if its block is predicted with kind DISPATCH or NO-HANDLER for its value.
   AMBIGUOUS or UNRESOLVED is unscoreable (reason recorded).
B3 Hit: the observed text is among the strings reached from the predicted entry. A NO-HANDLER
   prediction is a scored MISS. The index k = b & 0x7F.
B4 First string matches: the straight fall-through first string of the predicted entry equals the
   observed text. Specificity of a hit: the number of other entries of the same table whose reached
   strings contain the text.
B5 Controls (same scoreable triples): index k+1, k-1, and the cyclic shift k -> (k + N//2) mod N.
   N is the count of the block's dispatch table. An out-of-range or unresolved control is a miss.
B6 VERDICT on the primary variant's scoreable triples (pre-registered):
   - supported: hits >= 90 % of scoreable, >= 5 distinct values over >= 2 blocks, and every control
     <= 30 %.
   - supported-one-block: in some single block, hits >= 90 %, >= 10 distinct values, and every
     control <= 30 %.
   - contradicted: hits <= 30 % on >= 5 scoreable.
   - inconclusive: otherwise, including zero scoreable.
B7 Held-out predictions: for each block and each paired GEO plane-2 value predicted DISPATCH with
   at least one reached string, and with no specific observed triple (any group) for that block and
   value. Listed with block, value, GEO cells, index, entry, and the predicted texts.
B8 Variants B and C are scored with the same rule and reported. They do not change the verdict.

NOTES ON THE RULE
- The observed triples existed before this rule was written (earlier notes). This test is NOT blind.
  The author may have seen observed strings in earlier notes. The Stage A rule was chosen from the
  ECL instruction structure (the AND, the counter search, the ON tables), not from scores.
- Stage A iterations, all before any Stage B run and all on ECL structure only (no scores, no
  observed text consulted): (1) a data-only taint missed the ECL2/20 counter search (the counter is
  incremented on the path, so it is control-dependent on V); fixed by control taint (A3).
  (2) an over-approximating walk through untainted unknown ONs ran too long (state explosion);
  reverted to the strict rule (A3, A4). (3) the derivation trace is the longest dispatch trace, so a
  loop shows (A5). (4) values computed for V = 0..127 and the paired GEO values only (A6), and the
  state cap is 5000. The first predict output that was kept is the one scored.
- Operand roles and the IF arms are hypotheses. Variants B and C are how the tool tests them.
- The base 0x98FE is conditional (docs/por-ecl-decoder.md), and it is the base the header entry
  pointers agree with (vaddr 0x9914 is block byte 22).

Usage:
    python tools/por_ecl_cell_flow.py predict --install "PATH/TO/POOLRAD" -o data/work/por-ecl-cell-flow
    python tools/por_ecl_cell_flow.py score --install "PATH/TO/POOLRAD" --observed-dir data/work \
        --predictions data/work/por-ecl-cell-flow/predictions.json -o data/work/por-ecl-cell-flow
    (or set OPENUA_POR_INSTALL). Outputs are refused inside the install folder, and inside the
    repository they must be under data/. The install is read only; its DAX hashes are checked.

Outputs (both hold retail text; git-ignored under data/):
    predictions.json, predictions.sha256 (predict); score.json, score.md (score).
    No timestamps, sorted keys, no absolute paths.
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
import por_map as pm  # noqa: E402
import por_ecl_cell_dispatch as cd  # noqa: E402  (finished tool; text decode, observed triples, install load)


TOOL = "tools/por_ecl_cell_flow.py"
SCHEMA = "openua.por-ecl-cell-flow"
VERSION = 1
REPO_ROOT = pe.REPO_ROOT
DATA_DIR = pe.DATA_DIR
ENV_INSTALL = "OPENUA_POR_INSTALL"
PREDICTIONS = "predictions.json"
SIDECAR = "predictions.sha256"
SCORE_JSON = "score.json"
SCORE_MD = "score.md"
OWN_FILES = frozenset({PREDICTIONS, SIDECAR, SCORE_JSON, SCORE_MD})

VBASE = pe.POR_VBASE
HDR = pe.ECL_HEADER_LEN
ADDR = (0x01, 0x03, 0x81)
TGT = (0x01, 0x02, 0x81)
STRING_CODE = 0x80
C04F = 0xC04F
LIT_MASK = 0x7F
MAX_SIM = 5000
MAX_WALK = 4000
MAX_STACK = 8
OP_EXIT, OP_GOTO, OP_GOSUB = 0x00, 0x01, 0x02
OP_COMPARE, OP_SAVE, OP_ADD, OP_AND = 0x03, 0x09, 0x04, 0x2F
OP_COMPARE_AND, OP_RETURN, OP_NEWECL = 0x14, 0x13, 0x20
OP_PRINT, OP_PRINTCLEAR = 0x11, 0x12
OP_ON_GOTO, OP_ON_GOSUB = 0x25, 0x26
IF_OPS = frozenset(range(0x16, 0x1C))
ON_OPS = frozenset({OP_ON_GOTO, OP_ON_GOSUB})
PRINT_OPS = frozenset({OP_PRINT, OP_PRINTCLEAR})
BRANCH_STOP = frozenset({OP_EXIT, OP_GOTO, OP_GOSUB, OP_RETURN, OP_NEWECL, OP_ON_GOTO, OP_ON_GOSUB})
NO_WRITE_OPS = frozenset({OP_PRINT, OP_PRINTCLEAR, OP_COMPARE, OP_COMPARE_AND, OP_EXIT, OP_GOTO,
                          OP_GOSUB, OP_RETURN, OP_NEWECL, OP_ON_GOTO, OP_ON_GOSUB}) | IF_OPS
UNRESOLVED_EVENTS = frozenset({"unknown-selector", "unresolved-target", "unresolved-entry",
                               "decode-stop", "end-of-block", "cap"})
HANDLER_EVENT = "dispatch"
NO_HANDLER_EVENTS = frozenset({"out-of-range", "exit", "return-empty"})

# Variant: (label, dest_mode, if_mode, primary). dest_mode: "op2" or "inplace". if_mode: "main" or "swap".
VARIANTS = (
    ("A-dest-op2", "op2", "main", True),
    ("B-dest-in-place", "inplace", "main", False),
    ("C-if-arms-swapped", "op2", "swap", False),
)
PRIMARY = "A-dest-op2"
FUNCTION_V = range(0, 128)
PLANE_VALUES = range(0, 256)
CONTROLS = ("index_plus_1", "index_minus_1", "cyclic_shift")
GEO_DAX_NUMBERS = range(1, 9)
ECL_DAX_NUMBERS = range(1, 9)


class ToolError(Exception):
    """A named refusal (exit 2, nothing written)."""


class Decode(Exception):
    """One instruction could not be decoded at an offset; the reason is named."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


# --------------------------------------------------------------------------
# Operands and recursive decode (Stage A, decode half)
# --------------------------------------------------------------------------

def is_addr(o) -> bool:
    return o.code in ADDR


def lit_of(o) -> Optional[int]:
    if o.code == 0x00:
        return o.high
    if o.code == 0x02:
        return o.word
    return None


def target_offset(o) -> tuple:
    """(offset or None, reason). Offset = (vaddr - 0x98FE) mod 65536 (conditional base)."""
    if o.code not in TGT:
        return None, "indirect-target"
    off = (o.word - VBASE) & 0xFFFF
    return off, None


class Ins:
    __slots__ = ("off", "op", "mnem", "ops", "cnt", "length")

    def __init__(self, off, op, mnem, ops, cnt, length):
        self.off = off
        self.op = op
        self.mnem = mnem
        self.ops = ops
        self.cnt = cnt
        self.length = length

    @property
    def nxt(self) -> int:
        return self.off + self.length


def decode_at(block: bytes, off: int) -> Ins:
    if off < HDR:
        raise Decode("in-header")
    if off >= len(block):
        raise Decode("out-of-block")
    op = block[off]
    if op not in pe.OPCODES:
        raise Decode("unknown-opcode-0x%02X" % op)
    mnem, nwords, count_at = pe.OPCODES[op]
    if op in pe.SPEC_MENU_FRAMING:
        mnem, nwords, count_at = pe.SPEC_MENU_FRAMING[op]
    pos = off + 1
    ops: list = []
    cnt: list = []
    try:
        for _ in range(nwords):
            o = pe.read_operand(block, pos)
            ops.append(o)
            pos += o.size
        if count_at is not None:
            src = ops[count_at]
            if src.code not in (0x00, 0x02):
                raise Decode("ambiguous-count")
            n = src.word if src.code == 0x02 else src.high
            for _ in range(n):
                o = pe.read_operand(block, pos)
                cnt.append(o)
                pos += o.size
    except pe.EclError:
        raise Decode("truncated-operand")
    return Ins(off, op, mnem, ops, cnt, pos - off)


class Prog:
    """One ECL block: the recursive decode from the header entries and all branch targets."""

    def __init__(self, block: bytes):
        self.block = bytes(block)
        self.header = pe.parse_header(self.block)
        self.dec: dict = {}
        self.err: dict = {}
        self.target_problems: list = []
        self.roots: list = []
        roots = []
        for p in self.header["pointers"]:
            off = (p["vaddr"] - VBASE) & 0xFFFF
            self.roots.append({"slot": p["slot"], "vaddr": "0x%04X" % p["vaddr"], "offset": off})
            roots.append(off)
        self._decode(roots)
        self.overlaps = self._overlaps()

    def _tgt(self, src: int, o) -> Optional[int]:
        t, why = target_offset(o)
        if t is None:
            self.target_problems.append({"src": src, "reason": why})
            return None
        if t < HDR:
            self.target_problems.append({"src": src, "reason": "in-header"})
            return None
        if t >= len(self.block):
            self.target_problems.append({"src": src, "reason": "out-of-block"})
            return None
        return t

    def _decode(self, roots: list) -> None:
        work = list(roots)
        while work:
            off = work.pop()
            if off in self.dec or off in self.err:
                continue
            try:
                ins = decode_at(self.block, off)
            except Decode as d:
                self.err[off] = d.reason
                continue
            self.dec[off] = ins
            nxt = ins.nxt
            op = ins.op
            if op in (OP_EXIT, OP_NEWECL, OP_RETURN):
                continue
            if op == OP_GOTO:
                t = self._tgt(off, ins.ops[0])
                if t is not None:
                    work.append(t)
            elif op == OP_GOSUB:
                t = self._tgt(off, ins.ops[0])
                if t is not None:
                    work.append(t)
                if nxt < len(self.block):
                    work.append(nxt)
            elif op in ON_OPS:
                for e in ins.cnt:
                    t = self._tgt(off, e)
                    if t is not None:
                        work.append(t)
                if op == OP_ON_GOSUB and nxt < len(self.block):
                    work.append(nxt)
            elif op in IF_OPS:
                if nxt < len(self.block):
                    work.append(nxt)
                    try:
                        work.append(nxt + decode_at(self.block, nxt).length)
                    except Decode:
                        pass
            else:
                if nxt < len(self.block):
                    work.append(nxt)

    def _overlaps(self) -> int:
        spans = sorted(self.dec.values(), key=lambda i: i.off)
        n = 0
        for a, b in zip(spans, spans[1:]):
            if a.nxt > b.off:
                n += 1
        return n


# --------------------------------------------------------------------------
# Qualifying ANDs (Stage A, A2)
# --------------------------------------------------------------------------

def is_pattern(ins: Ins) -> bool:
    if ins.op != OP_AND or len(ins.ops) != 3:
        return False
    a, b = ins.ops[0], ins.ops[1]
    return ((is_addr(a) and a.word == C04F and lit_of(b) == LIT_MASK) or
            (is_addr(b) and b.word == C04F and lit_of(a) == LIT_MASK))


def pattern_addr_index(ins: Ins) -> int:
    return 0 if (is_addr(ins.ops[0]) and ins.ops[0].word == C04F) else 1


# --------------------------------------------------------------------------
# Simulation (Stage A, A3)
# --------------------------------------------------------------------------

def _get(words: dict, o) -> tuple:
    lv = lit_of(o)
    if lv is not None:
        return (lv, False)
    if is_addr(o):
        return words.get(o.word, (None, False))
    return (None, False)


def _put(words: dict, o, vt: tuple) -> None:
    if is_addr(o):
        words[o.word] = vt


def _cond(op: int, flags: tuple) -> bool:
    eq, gt, lt = flags[:3]
    return {0x16: eq, 0x17: not eq, 0x18: lt, 0x19: gt, 0x1A: lt or eq, 0x1B: gt or eq}[op]


def _key(pc, words: dict, flags, stack: tuple) -> tuple:
    return (pc, tuple(sorted(words.items())), flags, stack)


CTL_KEY = -1  # words[-1] = (None, True) once the path has branched on a V-tainted compare


def _ctl(words: dict) -> bool:
    return words.get(CTL_KEY, (None, False))[1]


def _step(prog: Prog, ins: Ins, words: dict, flags, stack: tuple, dest_mode: str, if_mode: str):
    """Returns (children, events). A child is (pc or None, words, flags, stack).

    Taint is data OR control: a value written after a branch whose flags are tainted is tainted
    (CTL_KEY), so a counter incremented on the search path depends on the masked byte.
    """
    op = ins.op
    nxt = ins.nxt if ins.nxt < len(prog.block) else None
    ops = ins.ops
    ctl = _ctl(words)
    if op in (OP_EXIT, OP_NEWECL):
        return [], [("exit", {"pc": ins.off})]
    if op == OP_RETURN:
        if not stack:
            return [], [("return-empty", {"pc": ins.off})]
        return [(stack[-1], words, flags, stack[:-1])], []
    if op == OP_GOTO:
        t = prog._tgt(ins.off, ops[0])
        if t is None:
            return [], [("unresolved-target", {"pc": ins.off})]
        return [(t, words, flags, stack)], []
    if op == OP_GOSUB:
        t = prog._tgt(ins.off, ops[0])
        if t is None:
            return [], [("unresolved-target", {"pc": ins.off})]
        return [(t, words, flags, stack + (nxt,))], []
    if op in ON_OPS:
        v, tainted = _get(words, ops[0])
        tainted = tainted or ctl
        n = len(ins.cnt)
        if tainted:
            if v is None:
                return [], [("unknown-selector", {"pc": ins.off, "tainted": True})]
            if v < n:
                t = prog._tgt(ins.off, ins.cnt[v])
                if t is None:
                    return [], [("unresolved-entry", {"pc": ins.off, "index": v})]
                return [], [(HANDLER_EVENT, {"on": ins.off, "index": v, "count": n, "entry": t})]
            return [], [("out-of-range", {"on": ins.off, "index": v, "count": n})]
        if v is None:
            return [], [("unknown-selector", {"pc": ins.off, "tainted": False})]
        if v < n:
            t = prog._tgt(ins.off, ins.cnt[v])
            if t is None:
                return [], [("unresolved-entry", {"pc": ins.off, "index": v})]
            st = stack + (nxt,) if op == OP_ON_GOSUB else stack
            return [(t, words, flags, st)], []
        return [(nxt, words, flags, stack)], []
    if op in IF_OPS:
        arm1 = nxt
        arm2 = None
        if nxt is not None and nxt in prog.dec:
            a2 = nxt + prog.dec[nxt].length
            arm2 = a2 if a2 < len(prog.block) else None
        if flags is None:
            return [(arm1, words, flags, stack), (arm2, words, flags, stack)], []
        eq, gt, lt, ftaint = flags
        w2 = dict(words)
        if ftaint:
            w2[CTL_KEY] = (None, True)
        holds = _cond(op, flags)
        take_arm1 = holds if if_mode == "main" else (not holds)
        return [(arm1 if take_arm1 else arm2, w2, flags, stack)], []
    if op == OP_COMPARE:
        a = _get(words, ops[0])
        b = _get(words, ops[1])
        f = None if (a[0] is None or b[0] is None) else (a[0] == b[0], a[0] > b[0], a[0] < b[0],
                                                         a[1] or b[1])
        return [(nxt, words, f, stack)], []
    if op == OP_COMPARE_AND:
        return [(nxt, words, None, stack)], []
    if op in PRINT_OPS:
        return [(nxt, words, flags, stack)], []
    if op == OP_SAVE:
        v, t = _get(words, ops[0])
        _put(words, ops[1], (v, t or ctl))
        return [(nxt, words, flags, stack)], []
    if op == OP_ADD:
        a = _get(words, ops[0])
        b = _get(words, ops[1])
        v = (a[0] + b[0]) & 0xFFFF if (a[0] is not None and b[0] is not None) else None
        _put(words, ops[2], (v, a[1] or b[1] or ctl))
        return [(nxt, words, flags, stack)], []
    if op == OP_AND:
        a = _get(words, ops[0])
        b = _get(words, ops[1])
        v = (a[0] & b[0]) if (a[0] is not None and b[0] is not None) else None
        vt = (v, a[1] or b[1] or ctl)
        if dest_mode == "inplace" and is_pattern(ins):
            _put(words, ops[pattern_addr_index(ins)], vt)
        else:
            _put(words, ops[2], vt)
        return [(nxt, words, flags, stack)], []
    # every other opcode: its address operands are written with an unknown value, tainted if any
    # operand (or the path) was tainted (conservative; roles not verified)
    tainted = ctl or any(_get(words, o)[1] for o in ops)
    for o in ops:
        if is_addr(o):
            words[o.word] = (None, tainted)
    return [(nxt, words, flags, stack)], []


def run_start(prog: Prog, and_off: int, b: int, dest_mode: str, if_mode: str):
    """Breadth-first walk from one qualifying AND for plane-2 byte b. Returns (events, parent)."""
    start = _key(and_off, {C04F: (b, True)}, None, ())
    seen = {start}
    parent: dict = {start: None}
    q = deque([start])
    events: list = []
    while q:
        if len(seen) > MAX_SIM:
            events.append(("cap", {}, None))
            break
        key = q.popleft()
        pc, wk, flags, stack = key
        if pc is None:
            events.append(("end-of-block", {}, key))
            continue
        if pc not in prog.dec:
            events.append(("decode-stop", {"pc": pc, "reason": prog.err.get(pc, "not-decoded")}, key))
            continue
        words = dict(wk)
        children, evs = _step(prog, prog.dec[pc], words, flags, stack, dest_mode, if_mode)
        for kind, detail in evs:
            events.append((kind, detail, key))
        for (cpc, cw, cf, cs) in children:
            ck = _key(cpc, cw, cf, cs)
            if ck not in seen:
                seen.add(ck)
                parent[ck] = key
                q.append(ck)
    return events, parent


def resolve(events: list) -> dict:
    """Pre-registered A4: one outcome for one plane-2 byte, from the union of all starts."""
    kinds = {e[0] for e in events}
    bad = sorted(kinds & UNRESOLVED_EVENTS)
    if bad:
        return {"kind": "unresolved", "reason": ",".join(bad), "on": None, "index": None, "entry": None}
    disp = [e for e in events if e[0] == HANDLER_EVENT]
    oor = [e for e in events if e[0] == "out-of-range"]
    if disp:
        keys = {(e[1]["on"], e[1]["index"], e[1]["entry"]) for e in disp}
        if len(keys) == 1 and not oor:
            on, idx, ent = next(iter(keys))
            return {"kind": "dispatch", "reason": None, "on": on, "index": idx, "entry": ent}
        return {"kind": "ambiguous", "reason": "distinct-dispatch-outcomes=%d%s"
                % (len(keys), "+out-of-range" if oor else ""),
                "on": None, "index": None, "entry": None}
    if oor:
        d = oor[0][1]
        return {"kind": "no-handler", "reason": "index-out-of-range", "on": d["on"],
                "index": d["index"], "entry": None, "count": d["count"]}
    if kinds & NO_HANDLER_EVENTS:
        return {"kind": "no-handler", "reason": "exit", "on": None, "index": None, "entry": None}
    return {"kind": "unresolved", "reason": "no-events", "on": None, "index": None, "entry": None}


def _trace(parent: dict, key: tuple, prog: Prog) -> list:
    chain = []
    k = key
    while k is not None:
        chain.append(k[0])
        k = parent.get(k)
    chain.reverse()
    out = []
    for pc in chain:
        if pc is None:
            continue
        ins = prog.dec.get(pc)
        out.append({"off": "0x%04X" % pc, "mnem": ins.mnem if ins else "?"})
    return out


# --------------------------------------------------------------------------
# Handler walk (Stage A, A6)
# --------------------------------------------------------------------------

def _string_text(prog: Prog, o) -> Optional[str]:
    if o.code != STRING_CODE or o.string_len is None:
        return None
    payload = prog.block[o.offset + 2:o.offset + 2 + o.string_len]
    t = cd.decode_text(payload)
    return t if t else None


def walk_texts(prog: Prog, entry: int) -> dict:
    """Pre-registered A6 walk: every arm, every ON entry, stack model, cap 4000 states."""
    seen: set = set()
    q = deque([(entry, ())])
    texts: list = []
    frontier = 0
    cap = False
    while q:
        if len(seen) >= MAX_WALK:
            cap = True
            break
        pc, st = q.popleft()
        if (pc, st) in seen:
            continue
        seen.add((pc, st))
        if pc is None or pc not in prog.dec:
            frontier += 1
            continue
        ins = prog.dec[pc]
        op = ins.op
        nxt = ins.nxt if ins.nxt < len(prog.block) else None
        if op in PRINT_OPS and ins.ops:
            t = _string_text(prog, ins.ops[0])
            if t is not None and t not in texts:
                texts.append(t)
        if op in (OP_EXIT, OP_NEWECL):
            continue
        if op == OP_RETURN:
            if st and st[-1] is not None:
                q.append((st[-1], st[:-1]))
            continue
        if op == OP_GOTO:
            t = _tgt_quiet(prog, ins.ops[0])
            if t is None:
                frontier += 1
            else:
                q.append((t, st))
            continue
        if op == OP_GOSUB:
            t = _tgt_quiet(prog, ins.ops[0])
            if t is None or len(st) >= MAX_STACK:
                frontier += 1
            else:
                q.append((t, st + (nxt,)))
            continue
        if op in ON_OPS:
            for e in ins.cnt:
                t = _tgt_quiet(prog, e)
                if t is None:
                    frontier += 1
                elif op == OP_ON_GOSUB and len(st) >= MAX_STACK:
                    frontier += 1
                else:
                    q.append((t, st + (nxt,) if op == OP_ON_GOSUB else st))
            continue
        if op in IF_OPS:
            for arm in (nxt, (nxt + prog.dec[nxt].length) if (nxt is not None and nxt in prog.dec) else None):
                if arm is None:
                    frontier += 1
                else:
                    q.append((arm, st))
            continue
        if nxt is None:
            frontier += 1
        else:
            q.append((nxt, st))
    return {"texts": texts, "frontier": frontier, "cap": cap, "states": len(seen)}


def _tgt_quiet(prog: Prog, o) -> Optional[int]:
    t, _ = target_offset(o)
    if t is None or t < HDR or t >= len(prog.block):
        return None
    return t


def straight_first(prog: Prog, entry: int) -> Optional[str]:
    """Pre-registered A6: the first PRINT string on the straight fall-through path (IF: true arm)."""
    pc = entry
    steps = 0
    while pc is not None and pc in prog.dec and steps < MAX_WALK:
        steps += 1
        ins = prog.dec[pc]
        if ins.op in PRINT_OPS and ins.ops:
            t = _string_text(prog, ins.ops[0])
            if t is not None:
                return t
        if ins.op in BRANCH_STOP:
            return None
        pc = ins.nxt if ins.nxt < len(prog.block) else None
    return None


def build_table(prog: Prog, on_off: int) -> dict:
    ins = prog.dec[on_off]
    entries = []
    for i, e in enumerate(ins.cnt):
        t, why = target_offset(e)
        rec = {"index": i, "offset": None, "reason": None, "texts": [], "frontier": 0,
               "cap": False, "straight_first": None}
        if t is None:
            rec["reason"] = why
        elif t < HDR or t >= len(prog.block):
            rec["reason"] = "in-header" if t < HDR else "out-of-block"
        elif t not in prog.dec:
            rec["reason"] = prog.err.get(t, "not-instruction-start")
        else:
            w = walk_texts(prog, t)
            rec.update(offset="0x%04X" % t, reason="instruction-start", texts=w["texts"],
                       frontier=w["frontier"], cap=w["cap"], straight_first=straight_first(prog, t))
        entries.append(rec)
    return {"on": "0x%04X" % on_off, "mnem": ins.mnem, "selector": _sel_desc(ins),
            "count": len(ins.cnt), "entries": entries}


def _sel_desc(ins: Ins) -> dict:
    o = ins.ops[0]
    if is_addr(o):
        return {"code": o.code, "word": "0x%04X" % o.word}
    return {"code": o.code, "literal": lit_of(o)}


# --------------------------------------------------------------------------
# Per-block analysis (Stage A)
# --------------------------------------------------------------------------

def _fit_form(func: dict) -> dict:
    disp = {v: r["index"] for v, r in func.items() if r["kind"] == "dispatch"}
    nohand = {v: r["reason"] for v, r in func.items() if r["kind"] == "no-handler"}
    unres = {v: r["reason"] for v, r in func.items() if r["kind"] in ("unresolved", "ambiguous")}
    out = {"dispatch_values": len(disp), "no_handler_values": len(nohand),
           "unresolved_values": len(unres)}
    if disp:
        diffs = {i - v for v, i in disp.items()}
        out["domain"] = [min(disp), max(disp)]
        if len(diffs) == 1:
            d = next(iter(diffs))
            out["form"] = "identity: index = V" if d == 0 else "offset: index = V %+d" % d
        else:
            out["form"] = "other: index is not V + constant"
    else:
        out["form"] = "no dispatch"
    if nohand:
        reasons = sorted({r for r in nohand.values()})
        out["no_handler_reasons"] = reasons
        out["no_handler_domain"] = [min(nohand), max(nohand)]
    if unres:
        out["unresolved_reasons"] = sorted({str(r) for r in unres.values()})
    return out


def _pattern_of(prog: Prog, trace_pcs: list, on_off: int) -> dict:
    """Derivation pattern from the trace of the first dispatch (A5): direct, copy or bounded-search."""
    ins = prog.dec[on_off]
    sel = ins.ops[0]
    info: dict = {"selector": "0x%04X" % sel.word if is_addr(sel) else None}
    pcs = [int(t["off"], 16) for t in trace_pcs]
    loop = len(set(pcs)) < len(pcs)
    info["loop_in_trace"] = loop
    if not is_addr(sel):
        info["pattern"] = "unclassified"
        return info
    S = sel.word
    writes, compares = [], []
    for pc in pcs:
        i = prog.dec.get(pc)
        if i is None:
            continue
        if i.op == OP_SAVE and is_addr(i.ops[1]) and i.ops[1].word == S:
            src = i.ops[0]
            if lit_of(src) is not None:
                writes.append({"off": "0x%04X" % pc, "mnem": "SAVE", "literal": lit_of(src)})
            elif is_addr(src):
                writes.append({"off": "0x%04X" % pc, "mnem": "SAVE", "copy_of": "0x%04X" % src.word})
        if i.op == OP_ADD and is_addr(i.ops[2]) and i.ops[2].word == S:
            lits = [lit_of(o) for o in i.ops[:2] if lit_of(o) is not None]
            writes.append({"off": "0x%04X" % pc, "mnem": "ADD", "literal": lits[0] if lits else None})
        if i.op == OP_COMPARE and any(is_addr(o) and o.word == S for o in i.ops[:2]):
            other = i.ops[1] if (is_addr(i.ops[0]) and i.ops[0].word == S) else i.ops[0]
            compares.append({"off": "0x%04X" % pc,
                             "other_literal": lit_of(other),
                             "other_word": ("0x%04X" % other.word) if is_addr(other) else None})
    info["selector_writes"] = writes
    info["selector_compares"] = compares
    if any(w.get("copy_of") for w in writes) and not loop:
        info["pattern"] = "copied-selector"
    elif loop and any(w.get("literal") is not None for w in writes):
        info["pattern"] = "bounded-search"
    elif not writes and not loop:
        info["pattern"] = "direct"
    else:
        info["pattern"] = "other"
    return info


def analyse_block(block: bytes, key: str, dax: str, block_id: int, pair_values=()) -> dict:
    prog = Prog(block)
    wanted = sorted(set(FUNCTION_V) | {int(v) for v in pair_values})
    ands = []
    for off in sorted(prog.dec):
        ins = prog.dec[off]
        if is_pattern(ins):
            ands.append({"offset": "0x%04X" % off, "dest_code": ins.ops[2].code,
                         "dest_is_address": is_addr(ins.ops[2]),
                         "dest": ("0x%04X" % ins.ops[2].word) if is_addr(ins.ops[2]) else None})
    out = {
        "key": key, "dax": dax, "block_id": block_id, "raw_size": len(block),
        "header_roots": prog.roots,
        "decoded_instructions": len(prog.dec),
        "decode_errors": {("0x%04X" % k): v for k, v in sorted(prog.err.items())},
        "overlaps": prog.overlaps,
        "target_problems": prog.target_problems,
        "pattern_ands": ands,
        "variants": {},
        "status": None,
    }
    qualifying = [a for a in ands if a["dest_is_address"]]
    if not ands:
        out["status"] = "no-and"
        out["reason"] = "no AND reads 0xC04F with literal 0x7F in the decoded graph"
        return out
    starts = [int(a["offset"], 16) for a in ands]
    if not starts:
        out["status"] = "unresolved"
        return out
    for vname, dest_mode, if_mode, primary in VARIANTS:
        starts_v = starts if dest_mode == "inplace" else [int(a["offset"], 16) for a in qualifying]
        if not starts_v:
            out["variants"][vname] = {"status": "unresolved", "reason": "destination-not-address",
                                      "values": {}, "tables": {}, "function": {}}
            continue
        results: dict = {}
        first_trace = None
        for b in wanted:
            events = []
            parents = []
            for s in starts_v:
                ev, parent = run_start(prog, s, b, dest_mode, if_mode)
                events.extend(ev)
                parents.append(parent)
            res = resolve(events)
            results[b] = res
            if res["kind"] == "dispatch" and b < 128:
                # the longest dispatch trace (ties: smallest b) shows any loop on the path
                for e in events:
                    if e[0] == HANDLER_EVENT and e[2] is not None:
                        found = None
                        for parent in parents:
                            if e[2] in parent:
                                found = _trace(parent, e[2], prog)
                                break
                        if found is not None and (first_trace is None or len(found) > len(first_trace["trace"])):
                            first_trace = {"b": b, "trace": found, "on": res["on"]}
                        break
        tables = {}
        for r in results.values():
            if r["kind"] == "dispatch" and r["on"] not in tables:
                tables[r["on"]] = build_table(prog, r["on"])
        func = {v: results[v] for v in FUNCTION_V}
        statuses = {r["kind"] for r in func.values()}
        if statuses <= {"dispatch", "no-handler"} and "dispatch" in statuses:
            vstatus = "resolved"
        elif statuses <= {"no-handler"}:
            vstatus = "resolved-no-dispatch"
        elif statuses & {"dispatch", "no-handler"}:
            vstatus = "partial"
        else:
            vstatus = "unresolved"
        mask_invariant = all(results[b] == results[b & LIT_MASK] for b in wanted if b >= 128)
        derivation = None
        if first_trace is not None:
            on_off = first_trace["on"]
            derivation = dict(_pattern_of(prog, first_trace["trace"], on_off),
                              example_value=first_trace["b"], trace=first_trace["trace"])
        values = {}
        for b in wanted:
            r = results[b]
            values[str(b)] = {"kind": r["kind"], "index": r.get("index"),
                              "on": r.get("on") and ("0x%04X" % r["on"] if isinstance(r["on"], int) else r["on"]),
                              "entry": ("0x%04X" % r["entry"]) if r.get("entry") is not None else None,
                              "reason": r.get("reason")}
        out["variants"][vname] = {
            "label": vname, "dest_mode": dest_mode, "if_mode": if_mode, "primary": primary,
            "status": vstatus, "mask_invariant": mask_invariant,
            "function": {str(v): {"kind": func[v]["kind"], "index": func[v].get("index"),
                                  "reason": func[v].get("reason")} for v in FUNCTION_V},
            "form": _fit_form(func), "derivation": derivation,
            "values": values, "tables": {("0x%04X" % k): t for k, t in tables.items()},
        }
    main = out["variants"].get(PRIMARY, {})
    out["status"] = main.get("status", "unresolved")
    return out


# --------------------------------------------------------------------------
# Install reading (Stage A and Stage B: read only)
# --------------------------------------------------------------------------

def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_ecl(install: Path) -> tuple:
    """Returns ({key: {dax, block_id, block}}, {dax_name: sha256})."""
    blocks: dict = {}
    hashes: dict = {}
    for n in ECL_DAX_NUMBERS:
        path = pe.resolve_source(None, str(install), n)
        data = path.read_bytes()
        hashes[path.name] = hashlib.sha256(data).hexdigest()
        entries, base = pe.parse_dax(data)
        for e in entries:
            comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
            key = "ECL%d/%d" % (n, e.block_id)
            if key in blocks:
                raise ToolError("ECL block id %s repeats in %s" % (key, path.name))
            blocks[key] = {"dax": path.name, "block_id": e.block_id,
                           "block": pe.rle_decode(comp, e.raw_size)}
    return blocks, hashes


def load_geo(install: Path) -> tuple:
    """Returns ({key: {"cells": {value: [[x, y], ...]}}}, {dax_name: sha256}) for GEO1..GEO8."""
    geo: dict = {}
    hashes: dict = {}
    for n in GEO_DAX_NUMBERS:
        try:
            path = pm.resolve_geo(install, n)
        except pm.PorMapError:
            continue
        data = path.read_bytes()
        hashes[path.name] = hashlib.sha256(data).hexdigest()
        entries, base = pm.parse_dax(data)
        for e in entries:
            comp = data[base + e.data_offset:base + e.data_offset + e.comp_size]
            raw = pm.rle_decode(comp, e.raw_size)
            cells = pm.decode_gen1_geo(raw)
            by_value: dict = {}
            for c in cells:
                v = c["planes"][2]
                by_value.setdefault(v, []).append([c["x"], c["y"]])
            geo["GEO%d/%d" % (n, e.block_id)] = {"cells": {str(v): by_value[v] for v in sorted(by_value)}}
    return geo, hashes


def install_hashes(install: Path) -> dict:
    out = {}
    for n in ECL_DAX_NUMBERS:
        p = pe.resolve_source(None, str(install), n)
        out[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    for n in GEO_DAX_NUMBERS:
        try:
            p = pm.resolve_geo(install, n)
        except pm.PorMapError:
            continue
        out[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    return dict(sorted(out.items()))


# --------------------------------------------------------------------------
# Stage A: predict
# --------------------------------------------------------------------------

def predict(install: Path) -> dict:
    """Stage A. Reads ECL and GEO only. No parameter names an observed-text source."""
    ecl, ecl_hash = load_ecl(install)
    geo, geo_hash = load_geo(install)
    before = install_hashes(install)
    blocks_out: dict = {}
    for key in sorted(ecl, key=lambda k: (int(k[3:].split("/")[0]), int(k.split("/")[1]))):
        info = ecl[key]
        n = int(key[3:].split("/")[0])
        geo_key = "GEO%d/%d" % (n, info["block_id"])
        pair_vals = list(geo[geo_key]["cells"]) if geo_key in geo else []
        rec = analyse_block(info["block"], key, info["dax"], info["block_id"], pair_vals)
        rec["pair_geo"] = geo_key if geo_key in geo else None
        rec["pairing"] = "hypothesis: same file number and block id"
        blocks_out[key] = rec
    after = install_hashes(install)
    if after != before:
        raise ToolError("an install DAX changed during predict")
    variants = {}
    for vname, dest_mode, if_mode, primary in VARIANTS:
        vb = {}
        for key, rec in blocks_out.items():
            v = rec["variants"].get(vname)
            if v is None:
                continue
            vb[key] = {"status": v["status"], "mask_invariant": v.get("mask_invariant"),
                       "form": v.get("form"), "derivation": v.get("derivation"),
                       "function": v.get("function"), "values": v.get("values"),
                       "tables": v.get("tables"), "reason": v.get("reason")}
        variants[vname] = {"dest_mode": dest_mode, "if_mode": if_mode, "primary": primary, "blocks": vb}
    pred = {
        "schema": SCHEMA + ".predictions", "version": VERSION, "tool": TOOL,
        "status": "hypothesis-static", "playable": False, "accepted": False, "runtime_verified": False,
        "stage": "A-predict (no observed input)",
        "install": "Pool of Radiance (POOLRAD), read only",
        "vbase": {"value": "0x%04X" % VBASE, "evidence": "conditional (docs/por-ecl-decoder.md)"},
        "pairing": "ECL<n>/<id> with GEO<n>/<id> (hypothesis)",
        "primary_variant": PRIMARY,
        "input_sha256": {"ecl": ecl_hash, "geo": geo_hash},
        "geo": geo,
        "blocks": {k: {kk: vv for kk, vv in rec.items() if kk != "variants"} for k, rec in blocks_out.items()},
        "variants": variants,
    }
    return pred


def pred_sha(pred: dict) -> str:
    return hashlib.sha256(_dump(pred).encode("utf-8")).hexdigest()


def _dump(obj) -> str:
    return json.dumps(obj, indent=2, sort_keys=True) + "\n"


# --------------------------------------------------------------------------
# Stage B: score
# --------------------------------------------------------------------------

def _load_predictions(path: Path, expected: Optional[str]) -> tuple:
    if not path.is_file():
        raise ToolError("predictions file missing: %s" % path)
    raw = path.read_bytes()
    got = hashlib.sha256(raw).hexdigest()
    if expected is None:
        side = path.with_name(SIDECAR)
        if not side.is_file():
            raise ToolError("no recorded hash: give --expected-sha256 or keep %s next to it" % SIDECAR)
        expected = side.read_text(encoding="utf-8").split()[0]
    if got != expected:
        raise ToolError("predictions.json hash %s differs from the recorded %s; refused" % (got, expected))
    pred = json.loads(raw.decode("utf-8"))
    if pred.get("schema") != SCHEMA + ".predictions":
        raise ToolError("not a cell-flow predictions file")
    return pred, got


def score_variant(pred: dict, variant: str, triples: list, in_block: dict) -> dict:
    vv = pred["variants"][variant]["blocks"]
    rows = []
    for tr in triples:
        blk = tr["block"]
        b = tr["value"]
        base = {"id": tr["id"], "group": tr["group"], "block": blk, "value": b, "text": tr["text"]}
        if not in_block.get(tr["id"], False):
            rows.append(dict(base, status="unscoreable", reason="string-not-in-block"))
            continue
        vb = vv.get(blk)
        if vb is None or not vb.get("values"):
            rows.append(dict(base, status="unscoreable", reason="block-not-predicted"))
            continue
        val = vb["values"].get(str(b))
        if val is None:
            rows.append(dict(base, status="unscoreable", reason="value-not-predicted"))
            continue
        if val["kind"] in ("ambiguous", "unresolved"):
            rows.append(dict(base, status="unscoreable", reason="%s:%s" % (val["kind"], val["reason"])))
            continue
        k = b & LIT_MASK
        # the main dispatch table of the block, for controls and specificity
        tables = vb.get("tables") or {}
        table = None
        if len(tables) == 1:
            table = next(iter(tables.values()))
        elif tables and val.get("on") in tables:
            table = tables[val["on"]]
        if val["kind"] == "dispatch" and table is not None:
            idx = val["index"]
            entries = table["entries"]
            ent = entries[idx] if idx < len(entries) else None
            hit = ent is not None and tr["text"] in ent["texts"]
            spec = sum(1 for j, e in enumerate(entries) if j != idx and tr["text"] in e["texts"])
            first = bool(ent is not None and ent["straight_first"] == tr["text"])
            main_entry = ent["offset"] if ent else None
            k = idx
        else:
            # no-handler: the rule predicts nothing reached, so a scored miss
            entries = table["entries"] if table is not None else []
            hit, spec, first, main_entry = False, 0, False, None
        controls = {}
        n = len(entries)
        for name in CONTROLS:
            if name == "index_plus_1":
                ci = k + 1
            elif name == "index_minus_1":
                ci = k - 1
            else:
                ci = (k + n // 2) % n if n >= 2 else k
            if 0 <= ci < n and entries[ci]["texts"]:
                controls[name] = {"index": ci, "hit": tr["text"] in entries[ci]["texts"]}
            else:
                controls[name] = {"index": ci if 0 <= ci < n else None, "hit": False}
        rows.append(dict(base, status="scoreable", reason=None, kind=val["kind"], index=k,
                         predicted_entry=main_entry, hit=bool(hit), first_string_matches=first,
                         specificity_other_entries=spec, controls=controls,
                         reach=len(ent["texts"]) if val["kind"] == "dispatch" and ent else None))
    return {"rows": rows, "verdict": verdict_of(rows)}


def verdict_of(rows: list) -> dict:
    sc = [r for r in rows if r["status"] == "scoreable" and r["group"] == "primary"]
    n = len(sc)
    hits = sum(1 for r in sc if r["hit"])
    frac = hits / n if n else None
    values = sorted({r["value"] for r in sc})
    blocks = sorted({r["block"] for r in sc})
    ctrl = {}
    for name in CONTROLS:
        ch = sum(1 for r in sc if r["controls"][name]["hit"])
        ctrl[name] = {"hits": ch, "scoreable": n, "fraction": round(ch / n, 4) if n else None}
    ctrl_ok = all(c["fraction"] is not None and c["fraction"] <= 0.3 for c in ctrl.values())
    label = "inconclusive"
    one_block = None
    if n and frac >= 0.9 and len(values) >= 5 and len(blocks) >= 2 and ctrl_ok:
        label = "supported"
    else:
        for blk in blocks:
            bs = [r for r in sc if r["block"] == blk]
            bh = sum(1 for r in bs if r["hit"])
            bvals = {r["value"] for r in bs}
            bc_ok = all(sum(1 for r in bs if r["controls"][nm]["hit"]) / len(bs) <= 0.3 for nm in CONTROLS)
            if bs and bh / len(bs) >= 0.9 and len(bvals) >= 10 and bc_ok:
                one_block = blk
                label = "supported-one-block"
                break
        if label == "inconclusive" and n >= 5 and frac <= 0.3:
            label = "contradicted"
    return {"verdict": label, "one_block": one_block, "hits": hits, "scoreable": n,
            "fraction": round(frac, 4) if frac is not None else None,
            "distinct_values": len(values), "values": values, "blocks": blocks, "controls": ctrl,
            "first_string_matches": sum(1 for r in sc if r.get("first_string_matches")),
            "per_block": {blk: {"hits": sum(1 for r in sc if r["block"] == blk and r["hit"]),
                                "scoreable": sum(1 for r in sc if r["block"] == blk)} for blk in blocks}}


def reach_breakdown(rows: list) -> dict:
    """POST-HOC, DESCRIPTIVE ONLY (not the pre-registered verdict; never changes it).
    Splits the primary-variant hits by how many strings the predicted entry reaches.
    'small' = 1 to 4 strings; 'saturated' = 32 or more (a shared region reached from many entries)."""
    out = {}
    for label, pick in (("small (1-4)", lambda r: 1 <= r["reach"] <= 4),
                        ("middle (5-31)", lambda r: 5 <= r["reach"] <= 31),
                        ("saturated (32+)", lambda r: r["reach"] >= 32)):
        rs = [r for r in rows if r["status"] == "scoreable" and r["group"] == "primary"
              and r.get("reach") is not None and pick(r)]
        out[label] = {"scoreable": len(rs), "hits": sum(1 for r in rs if r["hit"]),
                      "distinct_values": len({r["value"] for r in rs}),
                      "blocks": sorted({r["block"] for r in rs}),
                      "mean_specificity_other_entries": round(sum(r["specificity_other_entries"] for r in rs) / len(rs), 2) if rs else None}
    return out


def held_out(pred: dict, triples: list) -> list:
    observed = {(t["block"], t["value"]) for t in triples}
    out = []
    vv = pred["variants"][PRIMARY]["blocks"]
    for blk in sorted(vv):
        rec = pred["blocks"][blk]
        geo_key = rec.get("pair_geo")
        if not geo_key:
            continue
        cells_map = pred["geo"][geo_key]["cells"]
        tables = vv[blk].get("tables") or {}
        for vs, cells in sorted(cells_map.items(), key=lambda kv: int(kv[0])):
            b = int(vs)
            val = vv[blk]["values"][vs]
            if val["kind"] != "dispatch":
                continue
            if (blk, b) in observed:
                continue
            table = tables.get(val["on"])
            ent = table["entries"][val["index"]]
            if not ent["texts"]:
                continue
            out.append({"block": blk, "geo": geo_key, "value": b, "cells_xy": cells,
                        "index": val["index"], "entry": ent["offset"], "reach": len(ent["texts"]),
                        "predicted_texts": ent["texts"],
                        "straight_first": ent["straight_first"]})
    return out


def score(install: Path, observed_dir: Path, pred_path: Path, expected: Optional[str]) -> dict:
    pred, got_sha = _load_predictions(pred_path, expected)
    if pred.get("playable") is not False:
        raise ToolError("predictions file does not carry playable: false")
    now = install_hashes(install)
    rec_in = pred["input_sha256"]
    for name, h in list(rec_in["ecl"].items()) + list(rec_in["geo"].items()):
        if now.get(name) != h:
            raise ToolError("install file %s changed since predict ran; refused" % name)
    blocks, ecl_dax, failures, paths = cd.load_install(install)
    triples, excluded, src_hashes = cd.build_triples(observed_dir, blocks)
    in_block = {}
    scored_ids = []
    for i, tr in enumerate(triples, 1):
        tr["id"] = "T%03d" % i
        blk = tr["block"]
        ok = blk in blocks and (tr.get("evidence") == "piece" or
                                tr["text"] in blocks[blk]["prog"].all_strings())
        in_block[tr["id"]] = bool(ok)
    variant_results = {}
    for vname in pred["variants"]:
        variant_results[vname] = score_variant(pred, vname, triples, in_block)
    prim = variant_results[PRIMARY]
    ho = held_out(pred, triples)
    return {
        "schema": SCHEMA + ".score", "version": VERSION, "tool": TOOL,
        "status": "hypothesis-static", "playable": False, "accepted": False, "runtime_verified": False,
        "predictions_sha256": got_sha,
        "primary_variant": PRIMARY,
        "rule": "H-F (pre-registered; see the tool docstring, Stage B)",
        "observed_sha256": src_hashes,
        "triples": prim["rows"],
        "excluded": sorted(excluded, key=lambda x: (x["block"], x["value"], x["text"] or "")),
        "verdict": prim["verdict"],
        "variants": {vn: {"verdict": vr["verdict"], "rows": vr["rows"]} for vn, vr in variant_results.items()},
        "held_out": ho,
        "post_hoc_reach_breakdown": {"label": "post-hoc, descriptive; not the pre-registered verdict; never changes it",
                                     "primary_variant": reach_breakdown(prim["rows"]),
                                     "hits_via_saturated_entries": {
                                         vn: {"hits": sum(1 for r in vr["rows"] if r["status"] == "scoreable"
                                                          and r["group"] == "primary" and r["hit"]),
                                              "hits_with_reach_32_plus": sum(
                                                  1 for r in vr["rows"] if r["status"] == "scoreable"
                                                  and r["group"] == "primary" and r["hit"]
                                                  and (r.get("reach") or 0) >= 32)}
                                         for vn, vr in variant_results.items()}},
        "block_status": {k: pred["variants"][PRIMARY]["blocks"][k]["status"]
                         for k in sorted(pred["variants"][PRIMARY]["blocks"])},
        "not_established": [
            "operand roles (dest = operand 2) and IF arm semantics: tested as variants B and C only",
            "that the GEO-to-ECL pairing (same file number and block id) holds beyond the text check",
            "that the ON_GOTO index is 0-based and out-of-range falls through (out-of-range is scored as a miss)",
            "that any cell reaches the dispatch at run time, or any FRUA event, module or playability",
        ],
    }


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def _md(text) -> str:
    return "" if text is None else str(text).replace("|", "\\|").replace("\n", " ")


def render_score_md(res: dict) -> str:
    v = res["verdict"]
    lines = [
        "# Pool of Radiance ECL cell-flow check (T12.22, H-F)",
        "",
        "Status: HYPOTHESIS, static, read only. Verdict: **%s**%s. `playable: false`." %
        (v["verdict"], (" (block %s)" % v["one_block"]) if v.get("one_block") else ""),
        "",
        "Primary (%s): %d hits of %d scoreable (%s); %d distinct values over %d blocks."
        % (res["primary_variant"], v["hits"], v["scoreable"],
           "n/a" if v["fraction"] is None else "%.1f%%" % (100 * v["fraction"]),
           v["distinct_values"], len(v["blocks"])),
        "First string matches: %d. Predictions SHA-256 `%s`." % (v["first_string_matches"],
                                                              res["predictions_sha256"]),
        "",
        "## Controls (same scoreable triples)", "",
        "| control | hits | scoreable | fraction |", "|---|---:|---:|---:|",
    ]
    for name in CONTROLS:
        c = v["controls"][name]
        lines.append("| %s | %d | %d | %s |" % (name, c["hits"], c["scoreable"],
                                              "n/a" if c["fraction"] is None else "%.3f" % c["fraction"]))
    lines += ["", "## Per block", "", "| block | hits | scoreable | status |", "|---|---:|---:|---|"]
    for blk in sorted(res["block_status"]):
        pb = v["per_block"].get(blk, {"hits": 0, "scoreable": 0})
        lines.append("| %s | %d | %d | %s |" % (blk, pb["hits"], pb["scoreable"], res["block_status"][blk]))
    lines += ["", "## Post-hoc: hits by reach of the predicted entry (descriptive; not the verdict)", "",
              "| reach class | scoreable | hits | distinct values | blocks | mean other entries reaching the text |",
              "|---|---:|---:|---:|---|---:|"]
    for label, rb in res["post_hoc_reach_breakdown"]["primary_variant"].items():
        lines.append("| %s | %d | %d | %d | %s | %s |" % (label, rb["scoreable"], rb["hits"],
                                                     rb["distinct_values"], ", ".join(rb["blocks"]) or "-",
                                                     "n/a" if rb["mean_specificity_other_entries"] is None
                                                     else "%.2f" % rb["mean_specificity_other_entries"]))
    lines += ["", "## Variants (reported, not the verdict)", ""]
    for vn in sorted(res["variants"]):
        lines.append("- %s: %s" % (vn, res["variants"][vn]["verdict"]["verdict"]))
    lines += ["", "## Held-out predictions (value not in any observed source)", "",
              "%d held-out values. Full list (cells, entry, every predicted text) in score.json." % len(res["held_out"]),
              "Rows with reach 32 or more are a shared region, not a specific prediction.", "",
              "| block | value | GEO cells (first 3) | index | entry | reach | predicted first text |",
              "|---|---:|---|---:|---|---:|---|"]
    for h in res["held_out"]:
        cells = ", ".join("(%d,%d)" % (x, y) for x, y in h["cells_xy"][:3])
        lines.append("| %s | %d | %s | %d | %s | %d | %s |" % (h["block"], h["value"], cells, h["index"],
                                                           h["entry"], h["reach"],
                                                           _md(h["straight_first"] or h["predicted_texts"][0])))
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
    if dst.exists():
        foreign = [p.name for p in dst.iterdir() if p.name not in OWN_FILES]
        if foreign:
            raise ToolError("output folder holds files this tool did not write: %s" % ", ".join(sorted(foreign)))
    return dst


def run_predict(install: Path, out: Path) -> dict:
    dst = validate_output(install, out)
    pred = predict(install)
    text = _dump(pred)
    dst.mkdir(parents=True, exist_ok=True)
    (dst / PREDICTIONS).write_text(text, encoding="utf-8", newline="\n")
    digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
    (dst / SIDECAR).write_text("%s  %s\n" % (digest, PREDICTIONS), encoding="utf-8", newline="\n")
    return {"sha256": digest, "dir": dst}


def run_score(install: Path, observed_dir: Path, pred_path: Path, expected: Optional[str], out: Path) -> dict:
    dst = validate_output(install, out)
    res = score(install, observed_dir, pred_path, expected)
    dst.mkdir(parents=True, exist_ok=True)
    (dst / SCORE_JSON).write_text(_dump(res), encoding="utf-8", newline="\n")
    (dst / SCORE_MD).write_text(render_score_md(res), encoding="utf-8", newline="\n")
    return res


def _install_arg(text: Optional[str]) -> Path:
    text = text or os.environ.get(ENV_INSTALL)
    if not text:
        raise ToolError("give --install or set %s" % ENV_INSTALL)
    p = Path(text)
    if not p.is_dir():
        raise ToolError("install folder not found")
    return p


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL cell-flow check (H-F; playable: false)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    pa = sub.add_parser("predict", help="Stage A: ECL and GEO only; takes no observed input")
    pa.add_argument("--install")
    pa.add_argument("-o", "--out", required=True)
    pb = sub.add_parser("score", help="Stage B: predictions.json against the observed triples")
    pb.add_argument("--install")
    pb.add_argument("--observed-dir", default=str(DATA_DIR / "work"))
    pb.add_argument("--predictions", required=True)
    pb.add_argument("--expected-sha256", default=None)
    pb.add_argument("-o", "--out", required=True)
    args = ap.parse_args(argv)
    try:
        install = _install_arg(args.install)
        if args.cmd == "predict":
            r = run_predict(install, Path(args.out))
            print("predict: wrote predictions.json sha256=%s playable=false" % r["sha256"])
            return 0
        res = run_score(install, Path(args.observed_dir), Path(args.predictions), args.expected_sha256,
                        Path(args.out))
        v = res["verdict"]
        print("verdict=%s hits=%d scoreable=%d values=%d blocks=%d playable=false" % (
            v["verdict"], v["hits"], v["scoreable"], v["distinct_values"], len(v["blocks"])))
        return 0
    except (pe.EclError, pm.PorMapError, ToolError, cd.ToolError, OSError, ValueError, KeyError) as exc:
        print("por_ecl_cell_flow: error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
