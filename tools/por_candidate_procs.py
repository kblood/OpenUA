#!/usr/bin/env python3
"""Pool of Radiance GAME.OVR far-call candidate procedures: stack and flow probe.

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, playable: false.

Companion to tools/por_farcall_resolve.py. That tool reports two 0x2b far-call
stub candidates for the 0x37 handler at GAME.OVR:0x19ba under an assumed
zero-skew image model. This tool takes those candidate target procedures and
the handler's call sites, and reports bytes-level facts about them:

  * the handler's call sites: the bytes pushed immediately before each far call
    (straight-line run, no branch target inside it), whether SP is restored
    after the call, and whether the call sits inside the handler's loop;
  * each candidate procedure: control-flow shape (complete walk, return forms,
    near and far calls, backedges) and its BP-relative stack accesses, by
    width and access kind, split into return frame, arguments, and locals;
  * an arity comparison between the callee's declared argument bytes (the
    retf/ret immediate) and the bytes the handler pushes, under two stack
    conventions (callee cleanup and caller cleanup);
  * a skew sweep (-8..+8) that applies the same comparison to every stub the
    call could land on under other skews. The sweep is a labelled sweep, not a
    resolution.

The operand parser at GAME.OVR:0x74d3 is reported only as a structural
reference. It is not a call target in the zero-skew model.

It does NOT decide which resolution model is true, does NOT give opcode 0x37 a
meaning, does NOT name any runtime callee, binds no WALLDEF block and emits no
module. The VROOMM stub path (the int 3Fh handler in START.EXE) is not decoded
here; the arity comparison assumes it leaves the caller's argument words in place.

Usage
  python3 tools/por_candidate_procs.py --install "PATH/TO/POOLRAD" \
      -o data/work/por-candidate-procs/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_candidate_procs.json        schema openua.por-candidate-procs, playable: false
  por_candidate_procs_report.md   call sites, candidate facts, arity table, sweep

Exit codes
  0  every walk was complete and every zero-skew call site resolved to a stub
  1  output written with a diagnostic (incomplete walk, or a call site without a
     zero-skew stub candidate)
  2  named refusal: bad install, a file not matching its pin (without
     --allow-unpinned), or unsafe output location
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
import por_farcall_resolve as farcall  # noqa: E402
import por_loadpieces_handler as handler  # noqa: E402

SCHEMA = "openua.por-candidate-procs"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_candidate_procs.py"
OVR_NAME = farcall.OVR_NAME
EXE_NAME = farcall.EXE_NAME
HANDLER_0X37 = handler.HANDLER_0X37
PARSER_ENTRY = handler.PARSER_ENTRY
CALL_SEG = 0x2B
SKEW_RANGE = range(-8, 9)
# A far callee's frame: [bp+0] saved BP, [bp+2] return IP, [bp+4] return CS,
# [bp+6] first argument byte/word. Arguments are read from ARG_BASE upward.
ARG_BASE = 6
REFERENCE_PUSH_BYTES = 2             # bytes pushed per handler call in the zero-skew reading


# ---------------------------------------------------------------------------
# Memory operands through BP
# ---------------------------------------------------------------------------

def mem_access(op: int, reg: int) -> tuple[int, str]:
    """Width in bytes and access kind of the r/m memory operand of one opcode.

    Access is ``read``, ``write``, ``rmw`` (read-modify-write), ``addr`` (lea, no
    access) or ``unknown`` (width 0). Only opcodes whose r/m operand is decoded
    here are listed; anything else is ``unknown``.
    """
    if op < 0x40 and (op & 7) < 4:
        width = 1 if op & 1 == 0 else 2
        if op >> 3 == 7:                      # cmp r/m, reg (0x38-0x3B)
            return width, "read"
        return width, ("rmw" if op & 2 == 0 else "read")
    if op in (0x80, 0x81, 0x82, 0x83):
        width = 1 if op in (0x80, 0x82) else 2
        return width, ("read" if reg == 7 else "rmw")
    if op in (0x84, 0x85):
        return (1 if op == 0x84 else 2), "read"
    if op in (0x86, 0x87):
        return (1 if op == 0x86 else 2), "rmw"
    if op in (0x88, 0x89):
        return (1 if op == 0x88 else 2), "write"
    if op in (0x8A, 0x8B):
        return (1 if op == 0x8A else 2), "read"
    if op == 0x8C:
        return 2, "write"
    if op == 0x8E:
        return 2, "read"
    if op == 0x8D:
        return 0, "addr"
    if op == 0x8F:
        return 2, "write"
    if op in (0x69, 0x6B):
        return 2, "read"
    if op in (0xC4, 0xC5):                    # les / lds load a far pointer
        return 4, "read"
    if op == 0xC6:
        return 1, "write"
    if op == 0xC7:
        return 2, "write"
    if op in (0xC0, 0xC1, 0xD0, 0xD1, 0xD2, 0xD3):
        return (1 if op in (0xC0, 0xD0, 0xD2) else 2), "rmw"
    if op in (0xF6, 0xF7):
        width = 1 if op == 0xF6 else 2
        if reg in (0, 1, 4, 5, 6, 7):
            return width, "read"
        return width, "rmw"                   # not (2) and neg (3)
    if op == 0xFE:
        return 1, "rmw"
    if op == 0xFF:
        if reg in (0, 1):
            return 2, "rmw"
        if reg in (3, 5):                     # call far / jmp far through memory
            return 4, "read"
        return 2, "read"                      # call / jmp near, push
    return 0, "unknown"


def bp_operand(ins: handler.Insn) -> Optional[tuple[int, bool]]:
    """(displacement, index_dependent) for a memory operand based on BP, else None.

    ``[bp+disp]`` is index-free. ``[bp+si]`` and ``[bp+di]`` (rm 2/3) are based on
    BP with an index register, so they are flagged rather than given a fixed slot.
    Direct addresses (mod 00, rm 110) are not stack accesses.
    """
    if ins.modrm is None:
        return None
    mod, _reg, rm = ins.modrm
    if mod == 3 or (mod == 0 and rm == 6) or rm not in (2, 3, 6):
        return None
    mi = len(ins.prefixes) + 1                # ModRM byte index within ins.raw
    if mod == 1:
        disp = int.from_bytes(ins.raw[mi + 1:mi + 2], "little", signed=True)
    elif mod == 2:
        disp = int.from_bytes(ins.raw[mi + 1:mi + 3], "little", signed=True)
    else:
        disp = 0
    return disp, rm in (2, 3)


def stack_access(ins: handler.Insn) -> Optional[dict]:
    bo = bp_operand(ins)
    if bo is None:
        return None
    disp, index_dep = bo
    width, access = mem_access(ins.op, ins.modrm[1])
    return {"at": ins.off, "disp": disp, "index_dependent": index_dep,
            "width": width, "access": access, "text": ins.text()}


# ---------------------------------------------------------------------------
# Procedure facts
# ---------------------------------------------------------------------------

def proc_facts(ovr: bytes, entry: int) -> dict:
    """Control-flow and BP-access facts for the procedure at file offset ``entry``."""
    w = handler.walk(ovr, entry)
    accesses: list[dict] = []
    for row in w["listing"]:
        acc = stack_access(handler.decode(ovr, row["at"]))
        if acc is not None:
            accesses.append(acc)
    rets = w["returns"]
    imms = [r["imm"] or 0 for r in rets]
    consistent = bool(imms) and len(set(imms)) == 1
    fixed_args = [a for a in accesses if not a["index_dependent"] and a["disp"] >= ARG_BASE]
    extent = max((a["disp"] + a["width"] for a in fixed_args if a["width"]), default=None)
    return {
        "entry": entry,
        "prologue_bytes": ovr[entry:entry + 3].hex(),
        "prologue_matches": ovr[entry:entry + 3] in farcall.PROLOGUES,
        "complete": w["complete"],
        "incomplete": w["incomplete"],
        "instruction_count": w["instruction_count"],
        "returns": [{"at": r["at"], "kind": r["kind"], "imm": r["imm"]} for r in rets],
        "return_forms_consistent": consistent,
        "declared_arg_bytes": imms[0] if consistent else None,
        "near_calls": [{"at": c["at"], "target": c["target"]} for c in w["near_calls"]],
        "far_calls": [{"at": c["at"], "seg": c["seg"], "off": c["off"]} for c in w["far_calls"]],
        "indirect": w["indirect"],
        "backedges": w["backedges"],
        "arg_accesses": fixed_args,
        "arg_extent": extent,
        "frame_accesses": [a for a in accesses
                           if 0 <= a["disp"] < ARG_BASE and not a["index_dependent"]],
        "local_accesses": [a for a in accesses if a["disp"] < 0 and not a["index_dependent"]],
        "index_dependent_accesses": [a for a in accesses if a["index_dependent"]],
    }


def arity(facts: dict, pushed: int, cleanup_after_call: bool) -> dict:
    """Compare a callee's declared argument bytes with the caller's pushed bytes.

    ``callee_cleanup_match``: the callee's retf/ret immediate equals the bytes
    pushed. ``caller_cleanup_match``: the callee has a plain return and the
    caller restores SP after the call. Each argument access that reaches past
    the pushed bytes is listed, split into reads and writes.
    """
    limit = ARG_BASE + pushed
    beyond = [a for a in facts["arg_accesses"] if a["disp"] + a["width"] > limit]
    declared = facts["declared_arg_bytes"]
    return {
        "pushed_bytes": pushed,
        "declared_arg_bytes": declared,
        "callee_cleanup_match": declared is not None and declared == pushed,
        "caller_cleanup_match": declared == 0 and cleanup_after_call,
        "args_read_beyond_pushed": [
            {"at": a["at"], "disp": a["disp"], "width": a["width"], "access": a["access"],
             "text": a["text"]}
            for a in beyond if a["access"] in ("read", "rmw")],
        "args_written_beyond_pushed": [
            {"at": a["at"], "disp": a["disp"], "width": a["width"], "access": a["access"],
             "text": a["text"]}
            for a in beyond if a["access"] in ("write", "rmw")],
    }


# ---------------------------------------------------------------------------
# Handler call sites
# ---------------------------------------------------------------------------

def call_sites(ovr: bytes, handler_entry: int, call_seg: int) -> list[dict]:
    """Far calls through ``call_seg`` in the handler, with the bytes pushed before each.

    The push run is the contiguous run of ``push`` instructions directly before
    the call in address order. It is reported as straight-line only when no
    conditional or unconditional jump lands inside the run or on the call.
    """
    h = handler.walk(ovr, handler_entry)
    rows = h["listing"]
    index = {r["at"]: i for i, r in enumerate(rows)}
    targets = set()
    for r in rows:
        if r["flow"] in ("jcc", "jmp"):
            t = handler.decode(ovr, r["at"]).target
            if t is not None:
                targets.add(t)
    sites: list[dict] = []
    for c in h["far_calls"]:
        if c["seg"] != call_seg:
            continue
        i = index[c["at"]]
        j = i - 1
        while j >= 0 and rows[j]["flow"] == "seq" and rows[j]["text"].startswith("push "):
            j -= 1
        run = rows[j + 1:i]
        run_start = run[0]["at"] if run else c["at"]
        straight = not any(run_start < t <= c["at"] for t in targets)
        after = [rows[k]["text"] for k in range(i + 1, min(i + 4, len(rows)))]
        loop = next((b for b in h["backedges"] if b["to"] <= c["at"] <= b["at"]), None)
        sites.append({
            "at": c["at"],
            "seg": c["seg"],
            "off": c["off"],
            "push_run": [r["text"] for r in run],
            "pushed_bytes": 2 * len(run),
            "straight_line_push_run": straight,
            "cleanup_after_call": any(t.startswith("add r4") for t in after),
            "after_call": after,
            "loop_backedge_at": None if loop is None else loop["at"],
        })
    return sites


# ---------------------------------------------------------------------------
# Analysis
# ---------------------------------------------------------------------------

def _stub_rows(exe: bytes, ovr: bytes, far_calls: list[dict]) -> dict:
    res = farcall.resolve(exe, ovr, [{"at": c["at"], "seg": c["seg"], "off": c["off"]}
                                     for c in far_calls])
    return {r["at"]: r for r in res["far_calls"]}, res


def analyze(ovr: bytes, exe: bytes, handler_entry: int = HANDLER_0X37,
            call_seg: int = CALL_SEG, parser_entry: int = PARSER_ENTRY) -> dict:
    sites = call_sites(ovr, handler_entry, call_seg)
    hdr = farcall.mz_image_base(exe)
    groups = farcall.scan_groups(exe, ovr)
    zero_rows, _ = _stub_rows(exe, ovr, sites)
    cache: dict[int, dict] = {}

    def facts(entry: int) -> dict:
        if entry not in cache:
            f = proc_facts(ovr, entry)
            stubs, _ = _stub_rows(exe, ovr, f["far_calls"])
            f["far_call_stub_rows"] = [
                {"at": c["at"], "seg": c["seg"], "off": c["off"],
                 "classification": stubs[c["at"]]["classification"],
                 "target": (stubs[c["at"]]["stub"]["gameovr_target"]
                            if stubs[c["at"]]["stub"] else None)}
                for c in f["far_calls"]]
            cache[entry] = f
        return cache[entry]

    diagnostics: list[dict] = []
    site_rows: list[dict] = []
    for s in sites:
        row = dict(s)
        zr = zero_rows.get(s["at"])
        if zr is None or zr["stub"] is None:
            row["zero_skew"] = None
            diagnostics.append({"code": "site-not-stub-under-zero-skew",
                                "message": "far call at 0x%x has no zero-skew stub candidate" % s["at"]})
        else:
            tgt = zr["stub"]["gameovr_target"]
            row["zero_skew"] = {
                "image_f": zr["image_f"],
                "stub_group_fileofs": zr["stub"]["group_fileofs"],
                "stub_index": zr["stub"]["index"],
                "proc_off": zr["stub"]["proc_off"],
                "target": tgt,
                "arity": arity(facts(tgt), s["pushed_bytes"], s["cleanup_after_call"]),
            }
        sweep = []
        for k in SKEW_RANGE:
            img = hdr + s["seg"] * 16 + s["off"] + k
            hit = farcall.group_for_stub(groups, img)
            if hit is None:
                continue
            g, idx = hit
            proc = g["procs"][idx]
            tgt = g["fileofs"] + proc
            f = facts(tgt)
            sweep.append({
                "skew": k,
                "image_f": img,
                "stub_group_fileofs": g["fileofs"],
                "stub_index": idx,
                "proc_off": proc,
                "target": tgt,
                "target_prologue": f["prologue_matches"],
                "complete": f["complete"],
                "declared_arg_bytes": f["declared_arg_bytes"],
                "arity": arity(f, s["pushed_bytes"], s["cleanup_after_call"]),
            })
        row["skew_sweep"] = sweep
        site_rows.append(row)

    candidates = {}
    for row in site_rows:
        if row["zero_skew"] is not None:
            tgt = row["zero_skew"]["target"]
            candidates[tgt] = facts(tgt)
    for entry, f in candidates.items():
        if not f["complete"]:
            diagnostics.append({"code": "candidate-walk-incomplete",
                                "message": "candidate 0x%x: %d incomplete point(s)"
                                % (entry, len(f["incomplete"]))})

    parser_facts = facts(parser_entry)
    parser_ref = {
        "facts": parser_facts,
        "arity_per_site": [arity(parser_facts, s["pushed_bytes"], s["cleanup_after_call"])
                           for s in sites],
    }
    return {
        "image_base": hdr,
        "call_seg": call_seg,
        "handler_entry": handler_entry,
        "call_sites": site_rows,
        "candidates": {"0x%x" % k: v for k, v in sorted(candidates.items())},
        "parser_reference": parser_ref,
        "diagnostics": diagnostics,
    }


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    ovr_path = farcall.find_file(install, OVR_NAME)
    exe_path = farcall.find_file(install, EXE_NAME)
    ovr = ovr_path.read_bytes()
    exe = exe_path.read_bytes()
    pin_status = {}
    for name, data in ((OVR_NAME, ovr), (EXE_NAME, exe)):
        size, sha = farcall.PINNED[name]
        ok = len(data) == size and _sha(data) == sha
        pin_status[name] = {"size": len(data), "sha256": _sha(data), "pin_match": ok}
        if not ok and not allow_unpinned:
            raise PorSourceError("%s does not match its pinned size and SHA-256 "
                                 "(use --allow-unpinned to probe it anyway; the output "
                                 "will not be retail evidence)" % name)
    result = analyze(ovr, exe)
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "source": {"pins": pin_status,
                   "all_pins_match": all(v["pin_match"] for v in pin_status.values())},
        "assumptions": [
            "Far-call seg:off resolves to hdr + seg*16 + off (zero skew), as in por_farcall_resolve.py. "
            "The skew sweep reports other skews and is not a resolution.",
            "A far callee's first argument is at [bp+6] (saved BP, return IP, return CS precede it).",
            "The VROOMM stub path leaves the caller's pushed argument words in place. The int 3Fh "
            "handler in START.EXE is not decoded here.",
            "Two stack conventions are compared: callee cleanup (retf/ret immediate = bytes pushed) "
            "and caller cleanup (plain return, SP restored after the call). Neither is shown to be the one used.",
        ],
        "established_by_bytes": [
            "The handler's bytes pushed before each call-site are listed (call_sites[*].push_run).",
            "Each candidate walks completely from its prologue and has the return form listed "
            "(candidates[*].returns).",
            "Each candidate's BP-relative accesses are listed with width and access kind "
            "(candidates[*].arg_accesses, local_accesses, frame_accesses).",
            "The arity comparison is arithmetic on the listed bytes, under the stated conventions "
            "(call_sites[*].zero_skew.arity, skew_sweep[*].arity).",
        ],
        "not_established": [
            "Which resolution model is correct. Zero skew is an assumption; the sweep is not a choice.",
            "That either candidate procedure is the callee of the handler's 2b calls at runtime.",
            "The meaning of opcode 0x37, the procedures' purpose, or what their arguments mean.",
            "The int 3Fh stack discipline in START.EXE, which is not decoded.",
            "Whether the handler runs at runtime for opcode 0x37.",
        ],
        **result,
    }
    return doc, (0 if not doc["diagnostics"] and pin_status and all(
        v["pin_match"] for v in pin_status.values()) else 1)


def _arity_cell(a: dict) -> str:
    if a["callee_cleanup_match"]:
        return "callee-clean match (%d)" % a["declared_arg_bytes"]
    if a["caller_cleanup_match"]:
        return "caller-clean match"
    if a["declared_arg_bytes"] is None:
        return "inconsistent returns"
    return "no match (declared %d, pushed %d)" % (a["declared_arg_bytes"], a["pushed_bytes"])


def _disp_list(accs: list[dict]) -> str:
    """Distinct displacements of a list of argument accesses, for a table cell."""
    ds = sorted({"%+d" % a["disp"] for a in accs}, key=lambda x: int(x))
    return ", ".join(ds) or "none"


def _distinct_accesses(accs: list[dict]) -> list[tuple]:
    """(disp, width, access, sample text) once per distinct triple, in address order."""
    seen: dict[tuple, str] = {}
    for a in accs:
        key = (a["disp"], a["width"], a["access"])
        seen.setdefault(key, a["text"])
    return [(d, w, acc, seen[(d, w, acc)]) for d, w, acc in sorted(seen)]


def render_report(doc: dict) -> str:
    L: list[str] = []
    add = L.append
    add("# PoR GAME.OVR candidate procedures: stack and flow probe")
    add("")
    add("> Generated by `%s`. Static probe only; playable: false. Under the zero-skew model "
        "these are the handler's far-call stub candidates, not confirmed callees." % TOOL)
    add("")
    add("## Pins")
    add("")
    for name, v in sorted(doc["source"]["pins"].items()):
        add("- `%s`: %d bytes, sha256 `%s`, pin match %s"
            % (name, v["size"], v["sha256"], str(v["pin_match"]).lower()))
    add("")
    add("## Handler call sites (`%s:0x%x` seg 0x%02x)" % ("GAME.OVR", doc["handler_entry"], doc["call_seg"]))
    add("")
    add("| site | seg:off | pushed before call | straight-line | SP restored after | in loop (backedge) |")
    add("| --- | --- | --- | --- | --- | --- |")
    for s in doc["call_sites"]:
        add("| `0x%x` | %x:%x | %d (%s) | %s | %s | %s |" % (
            s["at"], s["seg"], s["off"], s["pushed_bytes"], "; ".join(s["push_run"]) or "none",
            str(s["straight_line_push_run"]).lower(), str(s["cleanup_after_call"]).lower(),
            "0x%x" % s["loop_backedge_at"] if s["loop_backedge_at"] is not None else "no"))
    add("")
    add("## Zero-skew candidates")
    add("")
    add("| site | stub | target | prologue | complete | returns | arity vs pushed | reads past pushed | writes past pushed |")
    add("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for s in doc["call_sites"]:
        z = s["zero_skew"]
        if z is None:
            add("| `0x%x` | no stub | - | - | - | - | - | - | - |" % s["at"])
            continue
        f = doc["candidates"]["0x%x" % z["target"]]
        rets = ", ".join("retf %s" % (r["imm"] if r["imm"] is not None else "(plain)")
                         if r["kind"] == "retf" else "ret %s" % r["imm"] for r in f["returns"])
        add("| `0x%x` | group 0x%x idx %d proc 0x%x | 0x%x | %s | %s | %s | %s | %s | %s |" % (
            s["at"], z["stub_group_fileofs"], z["stub_index"], z["proc_off"], z["target"],
            str(f["prologue_matches"]).lower(), str(f["complete"]).lower(), rets,
            _arity_cell(z["arity"]), _disp_list(z["arity"]["args_read_beyond_pushed"]),
            _disp_list(z["arity"]["args_written_beyond_pushed"])))
    add("")
    add("## Candidate procedure detail")
    add("")
    for key, f in doc["candidates"].items():
        add("### `%s` (prologue `%s`, %d instructions, complete %s)"
            % (key, f["prologue_bytes"], f["instruction_count"], str(f["complete"]).lower()))
        add("")
        add("- Declared argument bytes: %s (returns consistent: %s)."
            % (f["declared_arg_bytes"], str(f["return_forms_consistent"]).lower()))
        add("- Argument accesses, distinct (fixed slots, from bp+%d): %s"
            % (ARG_BASE, "; ".join("%+d %s w%d (`%s`)" % (d, acc, w, t)
                                   for d, w, acc, t in _distinct_accesses(f["arg_accesses"]))
               or "none"))
        add("- Return-frame accesses: %s"
            % ("; ".join(a["text"] for a in f["frame_accesses"]) or "none"))
        add("- Locals (negative disp), fixed slots: %d access(es); index-dependent (bp+si/di): %d."
            % (len(f["local_accesses"]), len(f["index_dependent_accesses"])))
        add("- Near calls: %s." % (", ".join("0x%x -> 0x%x" % (c["at"], c["target"])
                                             for c in f["near_calls"]) or "none"))
        add("- Far calls: %d; stub under zero skew: %s."
            % (len(f["far_call_stub_rows"]),
               ", ".join("0x%x %x:%x %s" % (r["at"], r["seg"], r["off"],
                                            "stub" if r["classification"] == "stub-candidate" else "not-stub")
                         for r in f["far_call_stub_rows"]) or "none"))
        add("- Backedges: %s." % (len(f["backedges"])))
        add("")
    add("## Skew sweep (labelled sweep, not a resolution)")
    add("")
    add("| site | skew | stub | target | prologue | returns | arity vs pushed |")
    add("| --- | ---: | --- | --- | --- | --- | --- |")
    for s in doc["call_sites"]:
        for k in s["skew_sweep"]:
            rets = k["declared_arg_bytes"]
            add("| `0x%x` | %+d | group 0x%x idx %d proc 0x%x | 0x%x | %s | %s | %s |" % (
                s["at"], k["skew"], k["stub_group_fileofs"], k["stub_index"], k["proc_off"],
                k["target"], str(k["target_prologue"]).lower(),
                "declared %s" % rets if rets is not None else "plain/inconsistent",
                _arity_cell(k["arity"])))
    add("")
    add("## Parser reference (structural only)")
    add("")
    pf = doc["parser_reference"]["facts"]
    add("- Entry `0x%x`: declared argument bytes %s; complete %s; fixed argument accesses: %s."
        % (pf["entry"], pf["declared_arg_bytes"], str(pf["complete"]).lower(),
           "; ".join("%+d %s w%d" % (a["disp"], a["access"], a["width"]) for a in pf["arg_accesses"])
           or "none"))
    add("- Arity vs each handler call site: %s."
        % "; ".join(_arity_cell(a) for a in doc["parser_reference"]["arity_per_site"]))
    add("")
    add("## Assumptions")
    add("")
    for x in doc["assumptions"]:
        add("- " + x)
    add("")
    add("## Established by bytes")
    add("")
    for x in doc["established_by_bytes"]:
        add("- " + x)
    add("")
    add("## Not established")
    add("")
    for x in doc["not_established"]:
        add("- " + x)
    add("")
    add("## Diagnostics")
    add("")
    if doc["diagnostics"]:
        for d in doc["diagnostics"]:
            add("- `%s`: %s" % (d["code"], d["message"]))
    else:
        add("- none")
    add("")
    return "\n".join(L) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_candidate_procs.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "por_candidate_procs_report.md").write_text(
        render_report(doc), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance GAME.OVR far-call candidate procedure probe (read-only).")
    ap.add_argument("--install", required=True,
                    help="user-supplied PoR install folder (read-only)")
    ap.add_argument("-o", "--out", required=True, help="output folder (outside the install)")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="probe files that do not match the pinned size/SHA-256 (not retail evidence)")
    args = ap.parse_args(argv)
    try:
        out = validate_output_dir(Path(args.install), Path(args.out))
        doc, code = probe(Path(args.install), out, allow_unpinned=args.allow_unpinned)
        write_outputs(doc, out)
    except (PorSourceError, OSError, ValueError) as exc:
        print("por_candidate_procs: error: %s" % exc, file=sys.stderr)
        return 2
    print("wrote %s and %s (static-probe-only, playable=false; call sites %d; diagnostics %d)"
          % (out / "por_candidate_procs.json", out / "por_candidate_procs_report.md",
             len(doc["call_sites"]), len(doc["diagnostics"])))
    return code


if __name__ == "__main__":
    sys.exit(main())
