#!/usr/bin/env python3
"""Pool of Radiance: ECL opcode 0x2D handler (GAME.OVR:0x3A15) control and dataflow probe.

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, playable: false, mappings: [].

Question this probe narrows (it does not answer it): what does the routine at GAME.OVR:0x3A15,
the handler the dispatcher reaches for compare value 0x2D, do, as control flow and dataflow,
from its prologue to its retf? It establishes control and dataflow facts only. It does not
map any callee, does not assign opcode semantics, and does not emit FRUA events.

What it measures, from the pinned GAME.OVR and START.EXE bytes only:

  * pinned sizes and SHA-256 of GAME.OVR and START.EXE (refused unless they match, or
    --allow-unpinned, which marks the output as not evidence);
  * exact byte checks at the routine, its epilogue and the dispatcher's case-0x2D arm;
  * a path walk of 0x3A15: every conditional arm is followed, every far call is recorded with
    the words pushed before it in the same path, every DS-direct read and write is recorded
    with its source, and AX is tracked as a value (a constant, a far-call return word plus an
    offset, or unknown). A compare with AX forks the path; the equal arm carries the condition
    on the callee's return word, which is an exact byte-level consequence of the code;
  * the far-call segment words and offset words, checked against the overlay fixup table of
    the GAME.OVR overlay that holds the routine (a bytes-level membership test), with the
    fixup probe's delta formula recorded as a CONDITIONAL only (its delta is not established);
  * the dispatcher's case-0x2D arm (compare, branch, push cs, near call), and the direct
    callers of 0x3A15, of the dispatcher, and of the dispatcher's own caller, by byte-led
    search with a decoded-boundary check. A byte match is not reachability; reachability from
    a PoR root is reported as not established unless the bytes show it;
  * a self-check that mutates two bytes IN MEMORY (never on disk) and shows that the facts
    change, so the trace is shown to read the bytes rather than to echo expectations.

Kept apart in every output:

  * fixup table      16-bit words after an overlay's code (fileofs + codesz); each names a code
                     word that holds a segment value. Entries are relative to the overlay's
                     fileofs (the convention tools/por_ecl_fixup_probe.py verified at 0x0E63E).
  * far literal      the seg:off in a 9A instruction, as the bytes write it (link-time value).
  * delta (cond.)    the fixup applier adds DI to each listed word, DI = word[DS:0x4422] + 0x10
                     (por_ecl_fixup_probe). Its value is NOT established, so no target is mapped.
  * dispatch key     [DS:0x6F7F], compared as AL by the dispatcher. Whether that key is the ECL
                     opcode byte is NOT established here; the probe only traces the bytes.

Greybox labels (the GoldBox dispatch-map route 0x2d -> 0x3a15, cited via
docs/por-geo-descriptor-probe.md G4) are used only as a cross-check of the route. They do not
name any opcode semantics and are not read into this probe's output.

Usage
  python tools/por_ecl_opcode2d_probe.py --install "PATH/TO/POOLRAD" \\
      -o data/work/por-ecl-opcode2d-probe/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_ecl_opcode2d_probe.json         schema openua.por-ecl-opcode2d-probe, playable: false
  por_ecl_opcode2d_probe_report.md    the readable summary

Exit codes
  0  pins match, every byte check passes, the control-flow trace is closed (every path reaches
     the retf, every instruction of the routine is on a path, no unmodelled opcode), the
     dispatcher's 0x2D arm calls 0x3A15 by bytes, and the self-check mutations change the facts
  1  output written, but a structural check failed (a byte check, a closure, the dispatch arm,
     or the mutation self-check), or a file failed its pin (only with --allow-unpinned)
  2  named refusal: missing or ambiguous install files, unsafe output location, or a file not
     matching its pin without --allow-unpinned
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_farcall_resolve as frs  # noqa: E402
import por_loadpieces_handler as dec  # noqa: E402

SCHEMA = "openua.por-ecl-opcode2d-probe"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_ecl_opcode2d_probe.py"

ENTRY = 0x3A15                       # handler for dispatch compare value 0x2D
RETF_EXPECTED = 0x3B18               # its single retf (bytes CB)
DISPATCH_ENTRY = 0x3C73              # ECL dispatcher (reads the key at [DS:0x6F7F])
DISPATCH_CASE_CMP = 0x3E1B           # cmp al,0x2d ; jnz ; push cs ; call near 0x3A15
DISPATCH_CALL = 0x3E20               # the e8 of that arm
KEY_ADDR = 0x6F7F
CASE_VALUE = 0x2D
DELTA_ADDR = 0x4422                  # fixup applier's delta base (por_ecl_fixup_probe)
DELTA_ADD = 0x10
DISPATCH_CALLER = 0x3EEB             # e8 to the dispatcher, inside the proc at 0x3EB7
PATH_LIMIT = 4096
STEP_LIMIT = 200000
PROLOGUE_WINDOW = 0x2000
PROLOGUES = (b"\x55\x89\xe5", b"\x55\x8b\xec")

BYTE_CHECKS = (
    (ENTRY, "55 89 e5 83 ec 04 b0 01 50 9a 2a 00 2b 00",
     "prologue; push AL=1; far call 0x002B:0x002A"),
    (0x3A3F, "3d 91 ac 75 5f",
     "cmp AX,0xAC91 ; jnz 0x3AA3"),
    (0x3A44, "a0 ad 6a 50 a0 ae 6a 50 9a 34 00 d5 03 a2 b1 6a",
     "push byte [0x6AAD]; push byte [0x6AAE]; far call 0x03D5:0x0034; store AL to [0x6AB1]"),
    (0x3B15, "89 ec 5d cb",
     "epilogue: mov sp,bp; pop bp; retf"),
    (DISPATCH_ENTRY, "55 89 e5 a0 7f 6f 3c 00 75 07 0e e8",
     "dispatcher: AL = [0x6F7F]; compare with 0 (case 0)"),
    (DISPATCH_CASE_CMP, "3c 2d 75 07 0e e8",
     "case arm: cmp AL,0x2D ; jnz +7 ; push cs ; call near"),
)

# The equal-arm return word of the 0x2B:0x004D call is the one the branch at 0x3A42 tests.
# Reported as data (computed from the bytes), never assumed.


class ProbeError(PorSourceError):
    """A named refusal (exit 2)."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _u16(data: bytes, off: int) -> int:
    return int.from_bytes(data[off:off + 2], "little")


def _s8(v: int) -> int:
    return v - 256 if v >= 128 else v


def _insn(data: bytes, off: int) -> Optional[dec.Insn]:
    """Decode one instruction, or None (a non-instruction is reported, never guessed)."""
    if off < 0 or off >= len(data):
        return None
    try:
        return dec.decode(data, off)
    except Exception:  # noqa: BLE001 - decoder failure is reported as unmodelled
        return None


# --- value model -----------------------------------------------------------------------------
# A byte is (value_or_None, label). AX is one of:
#   ("c", hi_byte, lo_byte)     a fully or partly known constant
#   ("ret", site, k)            the word returned by the far call at `site`, plus k (mod 2^16)
#   ("unk", label)              nothing known

def _ax_hi(ax: tuple) -> tuple:
    if ax[0] == "c":
        return ax[1]
    return (None, "AH of %s" % _ax_label(ax))


def _ax_label(ax: tuple) -> str:
    if ax[0] == "ret":
        return "return of far call 0x%05X" % ax[1]
    if ax[0] == "unk":
        return ax[1]
    return "constant"


def _byte_txt(b: tuple) -> str:
    if b[0] is None:
        return "unknown (%s)" % b[1]
    return "0x%02X (%s)" % (b[0], b[1])


def ax_txt(ax: tuple) -> str:
    if ax[0] == "c":
        return "AH=%s, AL=%s" % (_byte_txt(ax[1]), _byte_txt(ax[2]))
    if ax[0] == "ret":
        k = ax[2] if ax[2] < 0x8000 else ax[2] - 0x10000
        return "AX = far-call return 0x%05X %+d" % (ax[1], k)
    return "AX unknown (%s)" % ax[1]


def _push_txt(p: tuple) -> str:
    if p[0] == "ax":
        return "push AX: " + ax_txt(p[1])
    return "push word [0x%04X]" % p[1]


def _const_ax(imm: int, label: str) -> tuple:
    return ("c", ((imm >> 8) & 0xFF, label), (imm & 0xFF, label))


def _known_value(ax: tuple) -> Optional[int]:
    if ax[0] == "c" and ax[1][0] is not None and ax[2][0] is not None:
        return (ax[1][0] << 8) | ax[2][0]
    return None


# --- path walker -----------------------------------------------------------------------------

def walk(ovr: bytes, entry: int = ENTRY) -> dict:
    """Walk every path from ``entry`` to a retf. Forward branches only (checked)."""
    res = {"paths": [], "visited": set(), "unmodelled": [], "backward_branch": [],
           "limit_hit": False, "steps": 0}
    stack = [{"off": entry, "ax": ("unk", "AX at entry"), "slots": {}, "pend": [],
              "last": None, "conds": [], "ev": []}]
    while stack:
        st = stack.pop()
        while True:
            res["steps"] += 1
            if res["steps"] > STEP_LIMIT or len(res["paths"]) > PATH_LIMIT:
                res["limit_hit"] = True
                stack.clear()
                break
            off = st["off"]
            res["visited"].add(off)
            ins = _insn(ovr, off)
            if ins is None or ins.prefixes:
                st["ev"].append({"type": "unmodelled", "at": off})
                res["unmodelled"].append(off)
                res["paths"].append(_finish(st, closed=False))
                break
            raw = ins.raw
            op = raw[0]
            ln = ins.length
            nxt = off + ln
            ax = st["ax"]

            if op == 0x55 and ln == 1:                        # push bp (frame)
                st["off"] = nxt
                continue
            if op == 0x5D and ln == 1:                        # pop bp
                st["off"] = nxt
                continue
            if op == 0x89 and raw[1] == 0xE5:                 # mov bp,sp
                st["off"] = nxt
                continue
            if op == 0x89 and raw[1] == 0xEC:                 # mov sp,bp
                st["ev"].append({"type": "sp-from-bp", "at": off})
                st["off"] = nxt
                continue
            if op == 0x83 and raw[1] == 0xEC:                 # sub sp,imm8
                st["off"] = nxt
                continue
            if op == 0x89 and raw[1] == 0x46:                 # mov [bp+d8],ax
                st["slots"][_s8(raw[2])] = ax
                st["ev"].append({"type": "slot", "at": off, "disp": _s8(raw[2]), "dir": "write"})
                st["off"] = nxt
                continue
            if op == 0x8B and raw[1] == 0x46:                 # mov ax,[bp+d8]
                st["ax"] = st["slots"].get(_s8(raw[2]), ("unk", "stack slot bp%+d" % _s8(raw[2])))
                st["ev"].append({"type": "slot", "at": off, "disp": _s8(raw[2]), "dir": "read"})
                st["off"] = nxt
                continue
            if op == 0x50 and ln == 1:                        # push ax
                st["pend"].append(("ax", ax))
                st["off"] = nxt
                continue
            if op == 0xFF and raw[1] == 0x36:                 # push word [disp16]
                m = _u16(raw, 2)
                st["pend"].append(("mem16", m))
                st["ev"].append({"type": "read", "at": off, "addr": m, "size": 2})
                st["off"] = nxt
                continue
            if op == 0xB0:                                    # mov al,imm8
                st["ax"] = ("c", _ax_hi(ax), (raw[1], "imm 0x%02X" % raw[1]))
                st["off"] = nxt
                continue
            if op == 0xA0:                                    # mov al,[moffs8]
                m = _u16(raw, 1)
                st["ax"] = ("c", _ax_hi(ax), (None, "mem8 0x%04X" % m))
                st["ev"].append({"type": "read", "at": off, "addr": m, "size": 1})
                st["off"] = nxt
                continue
            if op == 0xA1:                                    # mov ax,[moffs16]
                m = _u16(raw, 1)
                st["ax"] = ("unk", "mem16 0x%04X" % m)
                st["ev"].append({"type": "read", "at": off, "addr": m, "size": 2})
                st["off"] = nxt
                continue
            if op == 0xA2:                                    # mov [moffs8],al
                m = _u16(raw, 1)
                st["ev"].append({"type": "write", "at": off, "addr": m, "size": 1,
                                 "source": _byte_txt(ax[2]) if ax[0] == "c" else "AL of " + ax_txt(ax)})
                st["off"] = nxt
                continue
            if op == 0xA3:                                    # mov [moffs16],ax
                m = _u16(raw, 1)
                st["ev"].append({"type": "write", "at": off, "addr": m, "size": 2,
                                 "source": ax_txt(ax)})
                st["off"] = nxt
                continue
            if op == 0xC6 and raw[1] == 0x06:                 # mov byte [disp16],imm8
                m = _u16(raw, 2)
                st["ev"].append({"type": "write", "at": off, "addr": m, "size": 1,
                                 "source": "imm 0x%02X" % raw[4]})
                st["off"] = nxt
                continue
            if op == 0x80 and raw[1] == 0x3E:                 # cmp byte [disp16],imm8
                m = _u16(raw, 2)
                st["last"] = ("mem8", m, raw[4])
                st["ev"].append({"type": "read", "at": off, "addr": m, "size": 1})
                st["off"] = nxt
                continue
            if op == 0x3D:                                    # cmp ax,imm16
                st["last"] = ("ax", _u16(raw, 1))
                st["off"] = nxt
                continue
            if op == 0x2D:                                    # sub ax,imm16
                imm = _u16(raw, 1)
                if ax[0] == "c" and _known_value(ax) is not None:
                    v = (_known_value(ax) - imm) & 0xFFFF
                    st["ax"] = _const_ax(v, "sub 0x%04X" % imm)
                elif ax[0] == "ret":
                    st["ax"] = ("ret", ax[1], (ax[2] - imm) & 0xFFFF)
                else:
                    st["ax"] = ("unk", "sub of " + _ax_label(ax))
                st["off"] = nxt
                continue
            if op == 0x9A:                                    # call far seg:off
                off_w = _u16(raw, 1)
                seg_w = _u16(raw, 3)
                st["ev"].append({"type": "call", "at": off, "seg": seg_w, "off": off_w,
                                 "args": [_push_txt(p) for p in st["pend"]],
                                 "conds_before": list(st["conds"]),
                                 "ax_before": ax_txt(ax)})
                st["pend"] = []
                st["ax"] = ("ret", off, 0)
                st["off"] = nxt
                continue
            if op == 0xEB:                                    # jmp short
                tgt = nxt + _s8(raw[1])
                if tgt <= off:
                    res["backward_branch"].append(off)
                    st["ev"].append({"type": "unmodelled", "at": off})
                    res["paths"].append(_finish(st, closed=False))
                    break
                st["ev"].append({"type": "branch", "at": off, "kind": "jmp", "target": tgt})
                st["off"] = tgt
                continue
            if op in (0x74, 0x75):                            # jz / jnz short
                tgt = nxt + _s8(raw[1])
                if tgt <= off:
                    res["backward_branch"].append(off)
                    st["ev"].append({"type": "unmodelled", "at": off})
                    res["paths"].append(_finish(st, closed=False))
                    break
                cmpk = st["last"]
                if cmpk is None:
                    st["ev"].append({"type": "unmodelled", "at": off})
                    res["unmodelled"].append(off)
                    res["paths"].append(_finish(st, closed=False))
                    break
                st["last"] = None
                taken_is_equal = (op == 0x74)                 # jz taken on equal; jnz on not equal
                arms = _branch_arms(st, cmpk, off, nxt, tgt, taken_is_equal)
                st["ev"].append({"type": "branch", "at": off, "kind": "jz" if op == 0x74 else "jnz",
                                 "compare": _cmp_txt(cmpk), "target": tgt,
                                 "arms": [a["label"] for a in arms]})
                # arms: list of (state, label, decided). Fork the feasible ones.
                feasible = [a for a in arms if a["state"] is not None]
                if not feasible:
                    break
                if len(feasible) == 1:
                    st = feasible[0]["state"]
                    continue
                st = feasible[1]["state"]
                stack.append(feasible[0]["state"])
                continue
            if op == 0xCB and ln == 1:                        # retf
                st["ev"].append({"type": "retf", "at": off, "ax": ax_txt(ax),
                                 "leftover_pushes": [_push_txt(p) for p in st["pend"]]})
                res["paths"].append(_finish(st, closed=True, retf=off))
                break
            st["ev"].append({"type": "unmodelled", "at": off})
            res["unmodelled"].append(off)
            res["paths"].append(_finish(st, closed=False))
            break
    return res


def _cmp_txt(cmpk: tuple) -> str:
    if cmpk[0] == "mem8":
        return "byte [0x%04X] vs 0x%02X" % (cmpk[1], cmpk[2])
    return "AX vs 0x%04X" % cmpk[1]


def _branch_arms(st: dict, cmpk: tuple, off: int, nxt: int, tgt: int, taken_is_equal: bool) -> list:
    """Build the two arms of a conditional branch as states (None if infeasible)."""
    def copy_state(off_to: int, extra: Optional[str], new_ax: Optional[tuple]) -> dict:
        s = {"off": off_to, "ax": new_ax if new_ax is not None else st["ax"],
             "slots": dict(st["slots"]), "pend": list(st["pend"]), "last": None,
             "conds": list(st["conds"]) + ([extra] if extra else []),
             "ev": list(st["ev"])}
        return s

    if cmpk[0] == "mem8":
        m, imm = cmpk[1], cmpk[2]
        eq_txt = "[0x%04X] == 0x%02X" % (m, imm)
        ne_txt = "[0x%04X] != 0x%02X" % (m, imm)
        if taken_is_equal:
            return [{"label": eq_txt, "state": copy_state(tgt, eq_txt, None)},
                    {"label": ne_txt, "state": copy_state(nxt, ne_txt, None)}]
        return [{"label": ne_txt, "state": copy_state(tgt, ne_txt, None)},
                {"label": eq_txt, "state": copy_state(nxt, eq_txt, None)}]

    imm = cmpk[1]
    ax = st["ax"]
    known = _known_value(ax) if ax[0] == "c" else None
    if known is not None:
        # Fully known AX: exactly one arm is feasible, and no condition is added.
        is_eq = (known == imm)
        taken = is_eq == taken_is_equal          # the branch is taken on this value
        label = "AX == 0x%04X (decided: AX is 0x%04X)" % (imm, known)
        state = copy_state(tgt if taken else nxt, None, None)
        return [{"label": label, "state": state}]
    if ax[0] == "ret":
        want = (imm - ax[2]) & 0xFFFF
        eq_txt = "far call 0x%05X returns 0x%04X" % (ax[1], want)
        ne_txt = "far call 0x%05X returns != 0x%04X" % (ax[1], want)
    else:
        eq_txt = "AX (%s) == 0x%04X" % (_ax_label(ax), imm)
        ne_txt = "AX (%s) != 0x%04X" % (_ax_label(ax), imm)
    eq_ax = _const_ax(imm, "cmp-equal 0x%04X" % imm)
    if taken_is_equal:
        return [{"label": eq_txt, "state": copy_state(tgt, eq_txt, eq_ax)},
                {"label": ne_txt, "state": copy_state(nxt, ne_txt, None)}]
    return [{"label": ne_txt, "state": copy_state(tgt, ne_txt, None)},
            {"label": eq_txt, "state": copy_state(nxt, eq_txt, eq_ax)}]


def _finish(st: dict, closed: bool, retf: Optional[int] = None) -> dict:
    calls = [e for e in st["ev"] if e["type"] == "call"]
    return {
        "conds": list(st["conds"]),
        "events": list(st["ev"]),
        "calls": [{"at": c["at"], "seg": c["seg"], "off": c["off"], "args": c["args"],
                   "conds_before": c["conds_before"], "ax_before": c["ax_before"]} for c in calls],
        "retf": retf,
        "closed": closed,
    }


# --- routine facts -----------------------------------------------------------------------------

def linear_span(ovr: bytes, entry: int = ENTRY, limit: int = 512) -> list[int]:
    """Offsets of the straight linear decode from entry up to and including the first retf."""
    out: list[int] = []
    p = entry
    for _ in range(limit):
        ins = _insn(ovr, p)
        if ins is None:
            break
        out.append(p)
        if ins.flow == "retf":
            break
        p = p + ins.length
    return out


def listing(ovr: bytes, offs: list[int]) -> list[dict]:
    rows = []
    for p in offs:
        ins = _insn(ovr, p)
        rows.append({"at": p, "bytes": ovr[p:p + ins.length].hex(" "), "text": ins.text(),
                     "flow": ins.flow})
    return rows


def _merge_paths(res: dict) -> dict:
    calls: dict[int, dict] = {}
    reads: dict[int, dict] = {}
    writes: dict[int, dict] = {}
    for path in res["paths"]:
        for c in path["calls"]:
            ent = calls.setdefault(c["at"], {"at": c["at"], "seg": c["seg"], "off": c["off"],
                                             "arg_sets": [], "path_count": 0, "cond_sets": []})
            ent["path_count"] += 1
            if c["args"] not in ent["arg_sets"]:
                ent["arg_sets"].append(c["args"])
            if c["conds_before"] not in ent["cond_sets"]:
                ent["cond_sets"].append(list(c["conds_before"]))
        for e in path["events"]:
            if e["type"] == "read":
                r = reads.setdefault(e["addr"], {"addr": e["addr"], "size": e["size"], "at": [], "paths": 0})
                if e["at"] not in r["at"]:
                    r["at"].append(e["at"])
            if e["type"] == "write":
                w = writes.setdefault(e["addr"], {"addr": e["addr"], "size": e["size"], "at": [],
                                                  "sources": []})
                if e["at"] not in w["at"]:
                    w["at"].append(e["at"])
                if e["source"] not in w["sources"]:
                    w["sources"].append(e["source"])
    for ent in calls.values():
        ent["cond_sets"] = ent["cond_sets"][:12]
    return {
        "calls": [calls[k] for k in sorted(calls)],
        "reads": [reads[k] for k in sorted(reads)],
        "writes": [writes[k] for k in sorted(writes)],
    }


def routine_facts(ovr: bytes, entry: int = ENTRY, retf_expected: int = RETF_EXPECTED) -> dict:
    res = walk(ovr, entry)
    merged = _merge_paths(res)
    span = linear_span(ovr, entry)
    unreached = [p for p in span if p not in res["visited"]]
    retfs = sorted({p["retf"] for p in res["paths"] if p["retf"] is not None})
    closed_paths = all(p["closed"] for p in res["paths"]) and res["paths"] != []
    closed = (closed_paths and not res["unmodelled"] and not res["backward_branch"]
              and not res["limit_hit"] and not unreached and retfs == [retf_expected])
    sp_restored = bool(res["paths"]) and all(
        any(e["type"] == "sp-from-bp" for e in p["events"]) for p in res["paths"])
    stack_slots = sorted({e["disp"] for p in res["paths"] for e in p["events"] if e["type"] == "slot"})
    return {
        "entry": entry,
        "retf_offsets": retfs,
        "retf_form": "retf (CB, no imm16): the routine pops no argument bytes"
        if ovr[retf_expected] == 0xCB else "not retf",
        "sp_restored_before_retf_on_all_paths": sp_restored,
        "stack_slots_bp_relative": stack_slots,
        "path_count": len(res["paths"]),
        "steps": res["steps"],
        "linear_span": {"start": span[0] if span else None, "end": span[-1] if span else None,
                        "count": len(span)},
        "unmodelled": sorted(set(res["unmodelled"])),
        "backward_branches": sorted(set(res["backward_branch"])),
        "limit_hit": res["limit_hit"],
        "unreached_in_span": unreached,
        "control_dataflow_closed": closed,
        "paths": res["paths"],
        "far_calls": merged["calls"],
        "reads": merged["reads"],
        "writes": merged["writes"],
        "listing": listing(ovr, span),
    }


def call_by_site(facts: dict, site: int) -> Optional[dict]:
    return next((c for c in facts["far_calls"] if c["at"] == site), None)


def paths_calling(facts: dict, seg: int, off: int) -> list[dict]:
    return [p for p in facts["paths"] if any(c["seg"] == seg and c["off"] == off for c in p["calls"])]


# --- far-call fixup membership (bytes) and the conditional formula -----------------------------

def far_call_fixup_facts(far_calls: list[dict], fileofs: int, codesz: int, fixup_rel: set[int]) -> list[dict]:
    rows = []
    for c in far_calls:
        seg_rel = c["at"] + 3 - fileofs
        off_rel = c["at"] + 1 - fileofs
        in_code = fileofs <= c["at"] < fileofs + codesz
        rows.append({
            "at": c["at"],
            "literal": "0x%04X:0x%04X" % (c["seg"], c["off"]),
            "seg_word_at": c["at"] + 3,
            "off_word_at": c["at"] + 1,
            "inside_overlay_code": in_code,
            "seg_word_listed": seg_rel in fixup_rel,
            "off_word_listed": off_rel in fixup_rel,
            "conditional": {
                "formula": "loaded_seg = literal_seg + DI, DI = word[DS:0x%04X] + 0x%02X "
                           "(por_ecl_fixup_probe); applied only when the seg word is listed"
                           % (DELTA_ADDR, DELTA_ADD),
                "delta_established": False,
                "loaded_seg": None,
                "target_mapped": False,
            },
        })
    return rows


# --- callers and dispatch ----------------------------------------------------------------------

def _enclosing_prologue(data: bytes, site: int) -> Optional[int]:
    lo = max(0, site - PROLOGUE_WINDOW)
    for p in range(site, lo - 1, -1):
        if data[p:p + 3] in PROLOGUES:
            return p
    return None


def _boundary(data: bytes, site: int) -> Optional[bool]:
    p = _enclosing_prologue(data, site)
    if p is None:
        return None
    q = p
    while q < site:
        ins = _insn(data, q)
        if ins is None:
            return None
        q += ins.length
    return q == site


def near_callers(ovr: bytes, target: int) -> list[dict]:
    out = []
    for p in range(len(ovr) - 2):
        if ovr[p] != 0xE8:
            continue
        rel = int.from_bytes(ovr[p + 1:p + 3], "little", signed=True)
        if (p + 3 + rel) & 0xFFFF != target & 0xFFFF:
            continue
        out.append({"site": p, "boundary_checked": _boundary(ovr, p),
                    "enclosing_prologue": _enclosing_prologue(ovr, p)})
    return out


def far_literal_callers(blobs: dict[str, bytes], target: int) -> list[dict]:
    """9A whose offset word names target, any segment word (byte pattern, not reachability)."""
    out = []
    for name, data in blobs.items():
        for p in range(len(data) - 4):
            if data[p] == 0x9A and _u16(data, p + 1) == target:
                out.append({"file": name, "site": p, "seg": _u16(data, p + 3)})
    return out


def dispatch_facts(ovr: bytes, ent_entry: int = DISPATCH_ENTRY) -> dict:
    import por_loadpieces_handler as h  # local: the decoder's own dispatch reader, for a cross-check

    key_ins = _insn(ovr, DISPATCH_ENTRY + 3)
    cmp_ins = _insn(ovr, DISPATCH_CASE_CMP)
    jnz_ins = _insn(ovr, DISPATCH_CASE_CMP + 2)
    push_ins = _insn(ovr, DISPATCH_CASE_CMP + 4)
    call_ins = _insn(ovr, DISPATCH_CALL)
    case_value = ovr[DISPATCH_CASE_CMP + 1] if cmp_ins else None
    call_target = (DISPATCH_CALL + call_ins.length + int.from_bytes(ovr[DISPATCH_CALL + 1:DISPATCH_CALL + 3],
                                                                      "little", signed=True)) \
        if call_ins else None
    try:
        cross = h.dispatch_cases(ovr)
        cross_case = next((c for c in cross.get("cases", []) if c.get("case") == case_value), None)
    except Exception:  # noqa: BLE001 - the cross-check is advisory; a failure is reported
        cross_case = {"error": "dispatch_cases raised"}
    return {
        "dispatcher_entry": DISPATCH_ENTRY,
        "key_addr": KEY_ADDR,
        "key_load": {"at": DISPATCH_ENTRY + 3, "bytes": ovr[DISPATCH_ENTRY + 3:DISPATCH_ENTRY + 6].hex(" "),
                     "text": key_ins.text() if key_ins else None},
        "case_compare_at": DISPATCH_CASE_CMP,
        "case_value": case_value,
        "case_value_is_expected": case_value == CASE_VALUE,
        "jnz": {"at": DISPATCH_CASE_CMP + 2, "target": (DISPATCH_CASE_CMP + 4 + _s8(ovr[DISPATCH_CASE_CMP + 3]))
                if jnz_ins else None},
        "push_cs_at": DISPATCH_CASE_CMP + 4 if push_ins and push_ins.text().startswith("push cs") else None,
        "near_call_at": DISPATCH_CALL,
        "near_call_target": call_target,
        "near_call_is_entry": call_target == ENTRY,
        "cross_check_dispatch_cases": cross_case,
        "key_writers_bytes": _pattern_hits(ovr, b"\xa2\x7f\x6f"),
        "key_writers_note": "byte-pattern inventory of 'mov [0x6F7F],al'; not reachability",
        "key_readers_bytes": _pattern_hits(ovr, b"\xa0\x7f\x6f"),
        "key_origin": "not-established: the key is written from an ES:[DI+0x6700] read in the "
                      "caller at 0x3EB7 (bytes), whose source pointer is not traced here",
        "ecl_opcode_identity": "not-established",
    }


def _pattern_hits(data: bytes, pat: bytes) -> list[int]:
    out = []
    p = data.find(pat)
    while p != -1:
        out.append(p)
        p = data.find(pat, p + 1)
    return out


def callers_facts(ovr: bytes, start: bytes) -> dict:
    blobs = {"GAME.OVR": ovr, "START.EXE": start}
    return {
        "to_entry_0x3A15": {"near_e8": near_callers(ovr, ENTRY),
                            "far_9a_offset_match": far_literal_callers(blobs, ENTRY)},
        "to_dispatcher_0x3C73": {"near_e8": near_callers(ovr, DISPATCH_ENTRY),
                                 "far_9a_offset_match": far_literal_callers(blobs, DISPATCH_ENTRY)},
        "to_dispatch_caller_0x3EB7": {"near_e8": near_callers(ovr, _enclosing_prologue(ovr, DISPATCH_CALLER)
                                                              or DISPATCH_CALLER),
                                      "far_9a_offset_match": far_literal_callers(
                                          blobs, _enclosing_prologue(ovr, DISPATCH_CALLER) or DISPATCH_CALLER)},
        "reachability_from_root": "not-established",
        "reachability_note": "Byte-led caller lists are inventory. A caller's own callers are not "
                             "traced to a PoR root: far callers are unresolved (see far_calls), so "
                             "no closure from a root is shown.",
    }


# --- byte checks and self-check ----------------------------------------------------------------

def byte_checks(ovr: bytes) -> list[dict]:
    rows = []
    for off, hexs, label in BYTE_CHECKS:
        want = bytes.fromhex(hexs.replace(" ", ""))
        got = ovr[off:off + len(want)]
        rows.append({"at": off, "expected": hexs, "actual": got.hex(" "), "ok": got == want,
                     "label": label})
    rows.append({"at": RETF_EXPECTED, "expected": "cb", "actual": ovr[RETF_EXPECTED:RETF_EXPECTED + 1].hex(" "),
                 "ok": ovr[RETF_EXPECTED] == 0xCB, "label": "retf at the routine end"})
    rows.append({"at": DISPATCH_CALL, "expected": "e8", "actual": ovr[DISPATCH_CALL:DISPATCH_CALL + 1].hex(" "),
                 "ok": ovr[DISPATCH_CALL] == 0xE8, "label": "near call of the 0x2D arm"})
    return rows


def _branch_a_summary(facts: dict) -> dict:
    """Preconditions (conditions before the call) and pushed words of the 0x3D5:0x34 call.

    Every path that reaches the call contributes its conditions up to that call; conditions
    tested after the call (the 0x4431 and 0x84E0.. ladder) are not preconditions and are excluded.
    """
    sets: list[list[str]] = []
    args: list[list[str]] = []
    n = 0
    for p in facts["paths"]:
        for c in p["calls"]:
            if c["seg"] == 0x03D5 and c["off"] == 0x0034:
                n += 1
                if c["conds_before"] not in sets:
                    sets.append(c["conds_before"])
                if c["args"] not in args:
                    args.append(c["args"])
    if not n:
        return {"reached": False}
    return {"reached": True, "path_count": n, "precondition_sets": sets, "arg_sets": args}


def self_check(ovr: bytes, base: dict) -> dict:
    """Mutate two bytes in memory and show the facts change. Never writes to disk."""
    m1 = bytearray(ovr)
    m1[0x3A41] = 0xAD                         # cmp AX,0xAC91 -> cmp AX,0xAD91 (the imm high byte)
    f1 = routine_facts(bytes(m1))
    a_base = _branch_a_summary(base)
    a_mut = _branch_a_summary(f1)
    m2 = bytearray(ovr)
    m2[DISPATCH_CASE_CMP + 1] = 0x2E          # cmp AL,0x2D -> cmp AL,0x2E
    d_mut = dispatch_facts(bytes(m2))
    d_base = dispatch_facts(ovr)
    return {
        "mutation_1": {"what": "0x3A41: cmp AX imm high byte 0xAC -> 0xAD",
                       "baseline": a_base, "mutant": a_mut,
                       "changed": a_base != a_mut},
        "mutation_2": {"what": "0x3E1C: dispatcher compare value 0x2D -> 0x2E",
                       "baseline_case_value": d_base["case_value"],
                       "mutant_case_value": d_mut["case_value"],
                       "changed": d_base["case_value"] != d_mut["case_value"]},
        "discriminates": (a_base != a_mut) and (d_base["case_value"] != d_mut["case_value"]),
        "on_disk_writes": 0,
    }


# --- probe driver -------------------------------------------------------------------------------

def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    ovr_path = frs.find_file(install, frs.OVR_NAME)
    exe_path = frs.find_file(install, frs.EXE_NAME)
    ovr = ovr_path.read_bytes()
    start = exe_path.read_bytes()
    pins = {}
    for name, data in ((frs.OVR_NAME, ovr), (frs.EXE_NAME, start)):
        size, sha = frs.PINNED[name]
        ok = len(data) == size and _sha(data) == sha
        pins[name] = {"size": len(data), "sha256": _sha(data), "pin_match": ok}
        if not ok and not allow_unpinned:
            raise ProbeError("%s does not match its pinned size and SHA-256 "
                             "(use --allow-unpinned to probe it anyway; the output "
                             "will not be retail evidence)" % name)
    all_pins = all(v["pin_match"] for v in pins.values())

    checks = byte_checks(ovr)
    facts = routine_facts(ovr)
    groups = frs.scan_groups(start, ovr)
    group = frs.group_containing_code(groups, ENTRY)
    if group is None:
        raise ProbeError("no overlay descriptor covers 0x%05X in GAME.OVR" % ENTRY)
    fixup = frs.fixup_table(ovr, group)
    fixup_rows = far_call_fixup_facts(facts["far_calls"], group["fileofs"], group["codesz"], fixup)
    dispatch = dispatch_facts(ovr)
    callers = callers_facts(ovr, start)
    selfcheck = self_check(ovr, facts)

    arm_ok = (dispatch["case_value_is_expected"] and dispatch["near_call_is_entry"]
              and dispatch["cross_check_dispatch_cases"] is not None
              and isinstance(dispatch["cross_check_dispatch_cases"], dict)
              and dispatch["cross_check_dispatch_cases"].get("call_target") == ENTRY)
    checks_ok = all(c["ok"] for c in checks)
    closed = facts["control_dataflow_closed"]
    code = 0 if (all_pins and checks_ok and closed and arm_ok and selfcheck["discriminates"]) else 1

    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "mappings": [],
        "source": {"pins": pins, "all_pins_match": all_pins,
                   "overlay": {"fileofs": group["fileofs"], "codesz": group["codesz"],
                               "fixupsz": group["fixupsz"], "fixup_entries": len(fixup)},
                   "dax_read": False,
                   "dax_note": "no ECL or GEO DAX bytes were read: the routine's control and dataflow "
                               "close on GAME.OVR bytes alone"},
        "byte_checks": checks,
        "all_byte_checks_pass": checks_ok,
        "routine": {k: v for k, v in facts.items() if k not in ("paths", "far_calls", "reads",
                                                                  "writes", "listing")},
        "listing": facts["listing"],
        "paths": facts["paths"],
        "far_calls": facts["far_calls"],
        "far_call_fixup": fixup_rows,
        "reads": facts["reads"],
        "writes": facts["writes"],
        "branch_a": _branch_a_summary(facts),
        "dispatch": dispatch,
        "callers": callers,
        "self_check": selfcheck,
        "verdict": {
            "control_dataflow_closed": closed,
            "closed_basis": "every path from 0x3A15 reaches the retf at 0x3B18; every linear "
                            "instruction is on a path; no unmodelled opcode; no backward branch",
            "callee_targets_established": False,
            "far_callee_resolution": "conditional formula only; no target mapped",
            "opcode_semantics_established": False,
            "dispatch_key_is_ecl_opcode": "not-established",
            "reachability_from_root": "not-established",
            "events_emitted": 0,
        },
        "not_established": [
            "What any far callee (2B:002A, 2B:004D, 3D5:0034, 3D5:002A, 3CA:0025, BA:290B, 2B:007A, "
            "8AE:00DC, 2B:007F) does. Their segment words are fixup-listed; the delta is not established.",
            "Whether the dispatch key [0x6F7F] is the ECL opcode byte. Its origin is a caller read.",
            "Whether any path from a PoR root reaches the dispatcher. The far-call graph is unresolved.",
            "What the routine's stores mean to the game. Stores are recorded as bytes only.",
        ],
    }
    write_outputs(doc, out)
    return doc, code


def render_report(doc: dict) -> str:
    L = ["# PoR ECL opcode 0x2D handler (GAME.OVR:0x3A15): control and dataflow", "",
         "**Status: STATIC-PROBE-ONLY. `playable: false`. `mappings: []`.**", "",
         "Tool: `%s`. Control and dataflow facts only; no callee is mapped, no opcode semantics assigned." % TOOL,
         "", "## Pins", "", "| File | Size | SHA-256 | Pin |", "| --- | ---: | --- | --- |"]
    for name, p in doc["source"]["pins"].items():
        L.append("| `%s` | %d | `%s` | %s |" % (name, p["size"], p["sha256"], "match" if p["pin_match"] else "MISMATCH"))
    L += ["", "## Byte checks", "", "| Offset | Expected | Actual | OK | Meaning |", "| ---: | --- | --- | --- | --- |"]
    for c in doc["byte_checks"]:
        L.append("| 0x%05X | `%s` | `%s` | %s | %s |" % (c["at"], c["expected"], c["actual"], "yes" if c["ok"] else "NO", c["label"]))
    r = doc["routine"]
    L += ["", "## Routine trace", "",
          "- Paths from 0x%05X: %d. retf at %s. Linear span 0x%05X..0x%05X (%d instructions)."
          % (r["entry"], r["path_count"], ", ".join("0x%05X" % x for x in r["retf_offsets"]),
             r["linear_span"]["start"], r["linear_span"]["end"], r["linear_span"]["count"]),
          "- Control and dataflow closed: **%s**. Unmodelled: %s. Unreached instructions: %s."
          % ("yes" if r["control_dataflow_closed"] else "NO",
             ", ".join("0x%05X" % x for x in r["unmodelled"]) or "none",
             ", ".join("0x%05X" % x for x in r["unreached_in_span"]) or "none"),
          "- `mov sp,bp` before the retf on every path: **%s**. %s. BP-relative slots used: %s."
          % ("yes" if r["sp_restored_before_retf_on_all_paths"] else "NO", r["retf_form"],
             ", ".join("%+d" % x for x in r["stack_slots_bp_relative"]) or "none"), "",
          "## Far calls and the fixup table (conditional formula only)", "",
          "| Site | Literal | Seg word listed | Off word listed | Path count | Words pushed before the call (per path set) |",
          "| ---: | --- | --- | --- | ---: | --- |"]
    fx = {row["at"]: row for row in doc["far_call_fixup"]}
    for c in doc["far_calls"]:
        row = fx[c["at"]]
        args = " / ".join("[%s]" % "; ".join(a) for a in c["arg_sets"]) if c["arg_sets"] else "none"
        L.append("| 0x%05X | `0x%04X:0x%04X` | %s | %s | %d | %s |" % (
            c["at"], c["seg"], c["off"], "yes" if row["seg_word_listed"] else "no",
            "yes" if row["off_word_listed"] else "no", c["path_count"], args))
    L += ["", "Target mapping: none. The fixup applier's delta (`DI = word[DS:0x4422] + 0x10`) is not "
          "established, so `loaded_seg = literal + DI` is recorded as a condition, not evaluated.", "",
          "## Dispatcher arm for compare value 0x2D", ""]
    d = doc["dispatch"]
    L += ["- Key: `%s` at 0x%05X (`%s`). Origin not established." % (
        "mov al,[0x6F7F]", d["key_load"]["at"], d["key_load"]["bytes"]),
          "- Compare at 0x%05X: value 0x%02X (expected 0x%02X: %s). Near call at 0x%05X to 0x%05X (entry: %s)."
          % (d["case_compare_at"], d["case_value"], CASE_VALUE, "yes" if d["case_value_is_expected"] else "no",
             d["near_call_at"], d["near_call_target"], "yes" if d["near_call_is_entry"] else "no"),
          "- Cross-check (`por_loadpieces_handler.dispatch_cases`): %s" % (
              "case 0x2D -> 0x%05X" % d["cross_check_dispatch_cases"]["call_target"]
              if isinstance(d["cross_check_dispatch_cases"], dict) and "call_target" in d["cross_check_dispatch_cases"]
              else "unavailable"),
          "", "## Callers (byte-led inventory; reachability not established)", ""]
    for key in ("to_entry_0x3A15", "to_dispatcher_0x3C73", "to_dispatch_caller_0x3EB7"):
        cl = doc["callers"][key]
        near = ", ".join("0x%05X (boundary %s)" % (x["site"], x["boundary_checked"]) for x in cl["near_e8"]) or "none"
        far = ", ".join("%s@0x%05X seg 0x%04X" % (x["file"], x["site"], x["seg"]) for x in cl["far_9a_offset_match"]) or "none"
        L.append("- `%s`: near e8 from %s; far 9A with this offset: %s." % (key, near, far))
    s = doc["self_check"]
    L += ["", "## Self-check (in-memory mutations; no disk writes)", "",
          "- Mutation 1 (%s): preconditions of the 0x3D5:0x0034 call, baseline `%s`, mutant `%s`." % (
              s["mutation_1"]["what"],
              " | ".join("; ".join(x) for x in s["mutation_1"]["baseline"].get("precondition_sets", [])) or "n/a",
              " | ".join("; ".join(x) for x in s["mutation_1"]["mutant"].get("precondition_sets", [])) or "n/a"),
          "- Mutation 2 (%s): case value baseline 0x%02X, mutant 0x%02X." % (
              s["mutation_2"]["what"], s["mutation_2"]["baseline_case_value"], s["mutation_2"]["mutant_case_value"]),
          "- Discriminates: **%s**." % ("yes" if s["discriminates"] else "NO"), "",
          "## Verdict", ""]
    v = doc["verdict"]
    L += ["- Control and dataflow closed: **%s** (%s)." % ("yes" if v["control_dataflow_closed"] else "NO", v["closed_basis"]),
          "- Callee targets established: no. Opcode semantics established: no. Events emitted: %d." % v["events_emitted"],
          "- Dispatch key is the ECL opcode: %s. Reachability from a root: %s." % (
              v["dispatch_key_is_ecl_opcode"], v["reachability_from_root"]), "",
          "### Not established", ""]
    L += ["- " + x for x in doc["not_established"]]
    return "\n".join(L) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_ecl_opcode2d_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True, default=str) + "\n", encoding="utf-8")
    (out / "por_ecl_opcode2d_probe_report.md").write_text(render_report(doc), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="PoR ECL opcode 0x2D handler control/dataflow probe (static).")
    ap.add_argument("--install", required=True, help="PoR install folder (read-only)")
    ap.add_argument("-o", "--out", required=True, help="output folder (must not be inside the install)")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="probe files that do not match their pins (output is not evidence)")
    args = ap.parse_args(argv)
    try:
        out = validate_output_dir(Path(args.install), Path(args.out))
        doc, code = probe(Path(args.install), out, allow_unpinned=args.allow_unpinned)
    except PorSourceError as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    print("pins match: %s; byte checks: %s; control/dataflow closed: %s; discriminates: %s"
          % (doc["source"]["all_pins_match"], doc["all_byte_checks_pass"],
             doc["verdict"]["control_dataflow_closed"], doc["self_check"]["discriminates"]))
    print("wrote %s" % (out / "por_ecl_opcode2d_probe.json"))
    return code


if __name__ == "__main__":
    sys.exit(main())
