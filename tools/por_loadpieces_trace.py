#!/usr/bin/env python3
"""Pool of Radiance LOAD_PIECES (0x37) operand trace: read-only, trace-only.

Status: TRACE-ONLY. This tool does NOT bind any WALLDEF block to a PoR wall slot,
does NOT change ``tools/por_walls.py``, does NOT emit a module, and does NOT
claim that any operand is a verified WALLDEF block id. It extends the batch
census (``tools/por_loadpieces_census.py``) by annotating every decoded 0x37 with
the evidence needed to decide whether its set/block arguments can be resolved:

  * the instruction's raw bytes, source offsets and operand records (code, kind,
    literal value or memory address, operand offset and raw bytes);
  * control-flow predecessors: the fall-through predecessor and the jump edges
    that target the instruction under a CANDIDATE base (see below);
  * a block-local dataflow pass: every memory write in the decoded prefix, its
    destination, whether a literal value is known, and whether it dominates the
    0x37 on the decoded-prefix control-flow graph;
  * three separate fields per occurrence: ``resolved`` (facts from the decoded
    bytes under the framing), ``candidate`` (readings that need an unverified
    base, dataflow or semantics) and ``unknown`` (the evidence still missing).

Both framings (``conservative`` and ``spec-menus``) are traced separately and
are never merged or chosen by coverage. Nothing here is a PoR semantic.

Base handling. Jump targets are vaddrs. ``tools/por_ecl.py`` never resolves them
without ``--vbase``. This tool resolves them only under one of:
  * ``user-supplied``: the ``--vbase`` option, applied to every block; or
  * ``candidate:header-slot0-minus-22``: slot 0's vaddr minus the 22-byte header,
    per block. ``docs/por-ecl-decoder.md`` calls this a best fit, not proof.
Every control-flow and dominance output names its base source. Under a candidate
base nothing is ``resolved``.

Dominance scope. The graph covers the decoded prefix only. A stopped walk has an
undecoded tail, and code there may re-enter the prefix; that is recorded as
``tail_reentry_unknown`` and dominance is labelled ``decoded-prefix-paths-only``.
A graph with an indirect jump, an unresolved target, or a header entry that is not
an instruction start is ``incomplete`` and claims no dominance.

WALLDEF presence. For each literal set argument, the tool reports which
``WALLDEF<n>.DAX`` archives contain that value as a TOC block id (TOC read only).
This is a plausibility check on the decoded value. It is not a set binding, and
it does not choose an archive for any set.

Usage
  python3 tools/por_loadpieces_trace.py --install "G:/Games/Pool of Radiance/POOLRAD" \
      -o data/work/por-loadpieces-trace/retail
  python3 tools/por_loadpieces_trace.py --install PATH -o OUT --vbase 0x98FE

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths, no
string text, tail and instruction bytes only as hex of opcode/operand bytes):
  por_loadpieces_trace.json        schema openua.por-loadpieces-trace, playable: false
  por_loadpieces_trace_report.md   human-readable trace and limits

Exit codes
  0  trace written; every archive present, every block decoded
  1  trace written, with diagnostics (absent archive, container/RLE/header error)
  2  named refusal: bad install, bad --vbase, unsafe output location

The source is opened "rb" and never written. Stdlib only, plus helpers in
``tools/por_ecl.py``, ``tools/por_loadpieces_census.py``, ``tools/por_walls.py``
and ``tools/por_convert.py``.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import deque
from pathlib import Path
from typing import Optional

import por_ecl as pe
import por_loadpieces_census as lc
from por_convert import PorSourceError, validate_output_dir
from por_map import PorMapError
from por_walls import resolve_archive

SCHEMA = "openua.por-loadpieces-trace"
SCHEMA_VERSION = 1
STATUS = "trace-only"
TOOL = "tools/por_loadpieces_trace.py"
OPCODE = lc.OPCODE
FRAMINGS = pe.FRAMINGS
END_OF_BLOCK = "end-of-block"
WALLDEF_STEM = "WALLDEF"
WALLDEF_ARCHIVES = tuple(range(1, 9))
GEO_STEM = "GEO"
GEO_ARCHIVES = tuple(range(1, 9))
LOAD_FILES = 0x21  # GEO map load in CoK: operand 0 is the GEO id (candidate only for PoR)

# Operand indices written by each opcode (destination addrOf(a[i]), per
# docs/engine/research/ecl-opcode-spec-for-asm.md section 4, IMPLEMENTED rows).
DEST_OPERANDS: dict[int, tuple[int, ...]] = {
    0x04: (2,), 0x05: (2,), 0x06: (2,), 0x07: (2,),  # ADD SUBTRACT DIVIDE MULTIPLY
    0x08: (1,), 0x09: (1,),                          # RANDOM, SAVE
    0x15: (0,), 0x2B: (0,),                          # VERTICAL / HORIZONTAL MENU
    0x2A: (2,), 0x2C: (5,), 0x2F: (2,), 0x30: (2,),  # GETTABLE, PARLAY, AND, OR
    0x39: (0,), 0x3B: (1, 2),                        # WHO, SPELL
}
SAVE = 0x09
SAVE_TABLE = 0x35          # writes memory[addrOf(a[1]) + rvalue(a[2])]: indirect
SURPRISE = 0x23            # writes memory[0x02CB] (spec row 0x23)
SURPRISE_ADDR = 0x02CB
SET_ROLES = ("set1_var3", "set2_var2", "set3_var1")  # operand 0, 1, 2 (CoK order)
UNCONDITIONAL = {0x00, 0x01, 0x13}  # EXIT, GOTO, RETURN do not fall through
COK_FLAG_ADDRESSES = (0x4BE7, 0x4BE8)  # CoK addresses: coincidence check only

NOT_CLAIMED = [
    "no WALLDEF block is bound to a PoR wall slot or to a set",
    "no change to tools/por_walls.py bindings; no module; no FRUA equivalence",
    "a literal set argument is decoded bytes under a framing, not a verified WALLDEF id",
    "a candidate base is not a vbase; control-flow and dominance under it are candidates",
    "dominance is over the decoded prefix only; undecoded tails are not modelled",
    "the PoR two-set flag addresses are not established; CoK 0x4BE7/0x4BE8 are not assumed",
    "block-entry memory state is unknown; writes by other blocks (NEWECL, GOSUB chains) are not modelled",
    "a value of 0x7F or 0xFF is not read as a sentinel for PoR",
    "the framing of the bytes before each occurrence is not validated; a decoded 0x37 is not proof of a load",
]


class TraceError(Exception):
    """A named refusal for the whole trace (bad install or arguments)."""


def _word(od: dict) -> int:
    """addrOf(a) = a.word (spec 2.3). Two-byte operands have no word; word = high."""
    return od["word"] if "word" in od else od["high"]


def _hex_bytes(b: bytes) -> str:
    return " ".join("%02X" % x for x in b)


def _operand_raw(block: bytes, od: dict) -> str:
    """Raw header bytes of one operand. A code 0x80 string keeps its header and a
    length/hash label only; its packed payload is never written out."""
    header = 3 if "val" in od else 2
    text = _hex_bytes(block[od["offset"]:od["offset"] + header])
    if od.get("string_len") is not None:
        text += " [string payload: %d bytes, sha256 %s]" % (od["string_len"], od["string_sha256"])
    return text


def _raw_masked(block: bytes, start: int, length: int, operands: list[dict]) -> str:
    """Instruction bytes in hex, with each string payload replaced by its label."""
    parts = [_hex_bytes(block[start:start + 1])]
    pos = start + 1
    for od in operands:
        if od["offset"] > pos:
            parts.append(_hex_bytes(block[pos:od["offset"]]))
        parts.append(_operand_raw(block, od))
        pos = od["offset"] + od["size"]
    if start + length > pos:
        parts.append(_hex_bytes(block[pos:start + length]))
    return " ".join(p for p in parts if p)


def _hex(v: Optional[int]) -> Optional[str]:
    return None if v is None else "0x%04X" % v


# --------------------------------------------------------------------------
# Operand kinds (mechanical, from docs/engine/research/ecl-opcode-spec-for-asm.md 2.2-2.3)
# --------------------------------------------------------------------------


def operand_kind(od: dict) -> dict:
    """Kind, literal value and memory address, from the decoded operand record.

    literal-imm8  (0x00): value = high. literal-imm16 (0x02): value = word.
    memory-ref-3byte (0x01, 0x03): rvalue dereferences memory[word]; address = word.
    memory-ref-2byte (0x7F): rvalue dereferences memory[word]; word = high (spec 2.2).
    runtime-pointer (0x81): value = word, not dereferenced.
    string (0x80): packed text; length and hash only.
    unknown-code: any other code; not interpreted.
    """
    code = od["code"]
    if code == 0x00:
        return {"kind": "literal-imm8", "value": od["high"], "address": None}
    if code == 0x02:
        return {"kind": "literal-imm16", "value": od["word"], "address": None}
    if code in (0x01, 0x03):
        return {"kind": "memory-ref-3byte", "value": None, "address": od["word"]}
    if code == 0x7F:
        return {"kind": "memory-ref-2byte", "value": None, "address": od["high"]}
    if code == 0x81:
        return {"kind": "runtime-pointer", "value": None, "address": None,
                "pointer": od["word"]}
    if code == 0x80:
        return {"kind": "string", "value": None, "address": None}
    return {"kind": "unknown-code", "value": None, "address": None}


def _literal_value(od: dict) -> Optional[int]:
    k = operand_kind(od)
    return k["value"] if k["kind"] in ("literal-imm8", "literal-imm16") else None


# --------------------------------------------------------------------------
# Memory writes (block-local dataflow)
# --------------------------------------------------------------------------


def write_records(insts: list) -> list[dict]:
    """Every instruction in the decoded prefix that writes memory, with its
    destination and, where the spec makes it decidable, a literal value.
    Only SAVE with a literal source is evaluated; arithmetic and other writers
    are recorded with value ``None`` and ``value_basis`` ``not-evaluated``."""
    out = []
    for i in insts:
        if i.opcode == SAVE_TABLE:
            base_op = i.operands[1]
            out.append({"offset": i.offset, "opcode": "0x35", "mnemonic": i.mnemonic,
                        "dest": {"kind": "indirect", "base_address": _hex(_word(base_op))},
                        "value": None, "value_basis": "indirect-write-not-evaluated"})
            continue
        if i.opcode == SURPRISE:
            out.append({"offset": i.offset, "opcode": "0x23", "mnemonic": i.mnemonic,
                        "dest": {"kind": "fixed", "address": _hex(SURPRISE_ADDR)},
                        "value": None, "value_basis": "not-evaluated"})
            continue
        for idx in DEST_OPERANDS.get(i.opcode, ()):
            if idx >= len(i.operands):
                continue
            dest = i.operands[idx]
            rec = {"offset": i.offset, "opcode": "0x%02X" % i.opcode,
                   "mnemonic": i.mnemonic,
                   "dest": {"kind": "address", "address": _hex(_word(dest)),
                            "operand": idx, "dest_code": "0x%02X" % dest["code"]},
                   "value": None, "value_basis": "not-evaluated"}
            if i.opcode == SAVE:
                v = _literal_value(i.operands[0])
                if v is not None:
                    rec["value"] = v
                    rec["value_basis"] = "SAVE of a literal operand (decoded bytes)"
                else:
                    rec["value_basis"] = "SAVE of a non-literal operand (value depends on memory)"
            out.append(rec)
    return out


# --------------------------------------------------------------------------
# Control-flow graph over the decoded prefix, under one base
# --------------------------------------------------------------------------


def _classify_target(t: int, block_len: int, decoded_end: int, starts: set[int]) -> str:
    if t in starts:
        return "instruction-start"
    if t < 0 or t >= block_len:
        return "out-of-block"
    if t >= decoded_end:
        return "undecoded-tail"
    return "mid-instruction"


def build_graph(block: bytes, insts: list, edges: list, stop: pe.Stop,
                base: Optional[int], header: dict) -> dict:
    """Successor map over decoded instruction starts, under one base.

    ``unknown_sources`` holds the offsets of instructions with an edge that cannot
    be resolved to a decoded instruction start (indirect, out-of-block,
    undecoded-tail or mid-instruction target). ``unresolved_entries`` holds header
    slots that are not instruction starts. ``reasons`` lists every gap for display.
    Dominance (see ``dominating_writes``) is blocked only by unknown sources that
    are reachable from an entry, and by any unresolved entry."""
    starts = {i.offset for i in insts}
    decoded_end = pe.ECL_HEADER_LEN + sum(i.length for i in insts)
    edges_by_src: dict[int, list] = {}
    for e in edges:
        edges_by_src.setdefault(e.source, []).append(e)
    reasons: list[str] = []
    unknown_sources: set[int] = set()
    succ: dict[int, list[int]] = {}
    if base is None:
        reasons.append("no base: jump targets cannot be resolved")
    for i in insts:
        out_list: list[int] = []
        for e in edges_by_src.get(i.offset, []):
            if base is None:
                unknown_sources.add(i.offset)
                continue
            if e.indirect:
                reasons.append("indirect jump target at offset %d" % i.offset)
                unknown_sources.add(i.offset)
                continue
            t = e.target_vaddr - base
            kind = _classify_target(t, len(block), decoded_end, starts)
            if kind == "instruction-start":
                out_list.append(t)
            else:
                reasons.append("jump at offset %d targets offset %d (%s)" % (i.offset, t, kind))
                unknown_sources.add(i.offset)
        if i.opcode not in UNCONDITIONAL:
            nxt = i.offset + i.length
            if nxt in starts:
                out_list.append(nxt)
        succ[i.offset] = sorted(set(out_list))
    entries = [pe.ECL_HEADER_LEN] if pe.ECL_HEADER_LEN in starts else []
    if pe.ECL_HEADER_LEN not in starts:
        reasons.append("the header end (offset 22) is not an instruction start")
    entry_slots = []
    unresolved_entries: list[int] = []
    if base is not None:
        for p in header["pointers"]:
            t = p["vaddr"] - base
            on = t in starts
            entry_slots.append({"slot": p["slot"], "vaddr": "0x%04X" % p["vaddr"],
                                "offset": t, "on_instruction_start": on})
            if on:
                if t not in entries:
                    entries.append(t)
            else:
                unresolved_entries.append(p["slot"])
                reasons.append("header slot %d (vaddr 0x%04X) is not an instruction start"
                               % (p["slot"], p["vaddr"]))
    if not entries:
        reasons.append("no entry on an instruction start")
    tail_reentry = stop.kind != END_OF_BLOCK
    return {
        "succ": succ,
        "entries": sorted(entries),
        "entry_slots": entry_slots,
        "reasons": sorted(set(reasons)),
        "unknown_sources": sorted(unknown_sources),
        "unresolved_entries": unresolved_entries,
        "scope": "decoded-prefix-paths-only" if tail_reentry else "complete-block-walk",
        "tail_reentry_unknown": tail_reentry,
        "base_resolved": base is not None,
    }


def reachable(graph: dict, skip: Optional[int] = None) -> set[int]:
    """Offsets reachable from the entries over resolved edges, optionally with one
    instruction removed (used for dominance)."""
    seen: set[int] = set()
    dq = deque(e for e in graph["entries"] if e != skip)
    seen.update(dq)
    while dq:
        x = dq.popleft()
        for y in graph["succ"].get(x, []):
            if y == skip or y in seen:
                continue
            seen.add(y)
            dq.append(y)
    return seen


def dominance_status(graph: dict, target: int) -> tuple[str, set[int]]:
    """Whether dominance claims are allowed for ``target`` and the reachable set.

    ``computed`` only when there is a base, every header entry resolves, the
    target is reachable, and no unresolved edge starts at a reachable instruction.
    Otherwise a reason string explains why no dominance is claimed."""
    if not graph["base_resolved"]:
        return "not-computed: no base", set()
    if graph["unresolved_entries"]:
        return ("not-computed: header slot(s) %s are not instruction starts"
                % ", ".join(str(s) for s in graph["unresolved_entries"])), set()
    reach = reachable(graph)
    if target not in reach:
        return "not-computed: occurrence not reachable from an entry on resolved edges", reach
    blockers = sorted(set(graph["unknown_sources"]) & reach)
    if blockers:
        return ("not-computed: unresolved edge(s) from reachable offset(s) %s"
                % ", ".join(str(b) for b in blockers)), reach
    return "computed", reach


def dominating_writes(graph: dict, writes: list[dict], target: int) -> tuple[str, list[dict], list[dict]]:
    """Writes on every entry-to-target path over resolved edges (dominators), the
    other prior writes, and the status. Empty lists when dominance is not computed."""
    status, _reach = dominance_status(graph, target)
    dom, other = [], []
    if status != "computed":
        return status, dom, other
    for w in writes:
        if w["offset"] == target:
            continue
        if target in reachable(graph, skip=w["offset"]):
            other.append(w)
        else:
            dom.append(w)
    return status, dom, other


# --------------------------------------------------------------------------
# Walk one block in one framing and annotate its occurrences
# --------------------------------------------------------------------------


def _base_for_block(header: dict, user_base: Optional[int]) -> tuple[Optional[int], str]:
    if user_base is not None:
        return user_base, "user-supplied"
    slot0 = header["pointers"][0]["vaddr"]
    if slot0 < pe.ECL_HEADER_LEN:
        return None, "none: slot 0 is below the header length"
    return slot0 - pe.ECL_HEADER_LEN, "candidate:header-slot0-minus-22"


def _fmt_writer(w: dict) -> dict:
    d = {"offset": w["offset"], "opcode": w["opcode"], "mnemonic": w["mnemonic"],
         "dest": w["dest"], "value": w["value"], "value_basis": w["value_basis"]}
    return d


def trace_block(block: bytes, framing: str, archive: str, toc_index: int, block_id: int,
                user_base: Optional[int], ids: tuple[dict, dict]) -> tuple[dict, list[dict]]:
    insts, edges, stop = pe.walk_block(block, framing)
    header = pe.parse_header(block)
    base, base_source = _base_for_block(header, user_base)
    graph = build_graph(block, insts, edges, stop, base, header)
    writes = write_records(insts)
    decoded_end = pe.ECL_HEADER_LEN + sum(i.length for i in insts)
    indirect_edges = sum(1 for e in edges if e.indirect)
    indirect_writes = sum(1 for w in writes if w["dest"]["kind"] == "indirect")
    block_rec = {
        "framing": framing,
        "base": _hex(base),
        "base_source": base_source,
        "stop": {"kind": stop.kind, "offset": stop.offset,
                 "opcode": None if stop.opcode is None else "0x%02X" % stop.opcode,
                 "detail": stop.detail},
        "decoded_end": decoded_end,
        "instructions": len(insts),
        "indirect_jump_edges": indirect_edges,
        "indirect_memory_writes": indirect_writes,
        "graph": {
            "status": "complete" if not graph["reasons"] else "gaps-recorded",
            "reasons": graph["reasons"],
            "unknown_source_offsets": graph["unknown_sources"],
            "unresolved_entry_slots": graph["unresolved_entries"],
            "scope": graph["scope"],
            "tail_reentry_unknown": graph["tail_reentry_unknown"],
            "entries": graph["entries"],
            "header_slots": graph["entry_slots"],
        },
    }
    occs: list[dict] = []
    for idx, i in enumerate(insts):
        if i.opcode != OPCODE:
            continue
        ops = [dict(o, **operand_kind(o)) for o in i.operands]
        occs.append(_occurrence(block, insts, edges, graph, writes, i, idx, ops, framing,
                                archive, toc_index, block_id, base, base_source, stop,
                                indirect_edges, indirect_writes, ids))
    return block_rec, occs


def _occurrence(block, insts, edges, graph, writes, i, idx, ops, framing, archive,
                toc_index, block_id, base, base_source, stop, indirect_edges,
                indirect_writes, ids) -> dict:
    wd_index, geo_index = ids
    o = i.offset
    # --- resolved: decoded facts under this framing ---
    literal = {}
    for role, od in zip(SET_ROLES, ops):
        literal[role] = od["value"] if od["kind"] in ("literal-imm8", "literal-imm16") else None
    resolved = {
        "offset": o,
        "length": i.length,
        "raw_hex": _raw_masked(block, o, i.length, i.operands),
        "operands": [{
            "role": SET_ROLES[k],
            "offset": od["offset"],
            "code": "0x%02X" % od["code"],
            "raw_hex": _operand_raw(block, od),
            "string_len": od.get("string_len"),
            "string_sha256": od.get("string_sha256"),
            "size": od["size"],
            "kind": od["kind"],
            "value": od["value"],
            "address": _hex(od["address"]),
        } for k, od in enumerate(ops)],
        "literal_set_arguments": literal,
        "basis": "decoded bytes under this framing; not a dataflow or semantic result",
    }
    # --- control-flow predecessors ---
    prev = insts[idx - 1] if idx > 0 else None
    fall = None
    if prev is not None and prev.offset + prev.length == o:
        fall = {"offset": prev.offset, "opcode": "0x%02X" % prev.opcode,
                "mnemonic": prev.mnemonic, "falls_through": prev.opcode not in UNCONDITIONAL,
                "raw_hex": _raw_masked(block, prev.offset, prev.length, prev.operands),
                "operand_kinds": [operand_kind(od) | {"code": "0x%02X" % od["code"]}
                                  for od in prev.operands]}
    jumps = []
    if base is not None:
        for e in edges:
            if e.indirect:
                continue
            if e.target_vaddr - base == o:
                jumps.append({"source": e.source, "kind": e.kind,
                              "operand_offset": e.operand_offset})
    is_entry = o in graph["entries"]
    load_files = None
    if fall is not None and fall["opcode"] == "0x%02X" % LOAD_FILES and fall["falls_through"]:
        arg0 = prev.operands[0] if prev.operands else None
        arg0_val = _literal_value(arg0) if arg0 is not None else None
        load_files = {
            "offset": prev.offset,
            "arg0_kind": operand_kind(arg0)["kind"] if arg0 is not None else None,
            "arg0_value": arg0_val,
            "cok_reading": "arg0 is a GEO map id (docs/engine/research/firstperson-wall-walk-cok.md)",
            "status": "candidate: CoK reading, not verified for PoR",
            "geo_archives_with_block_id": (geo_index.get(arg0_val, []) if arg0_val is not None
                                           else None),
        }
    dom_status, dom, other = dominating_writes(graph, writes, o)
    reach_ok = dom_status == "computed"
    scope_txt = ("decoded-prefix paths only (tail re-entry unknown)"
                 if graph["tail_reentry_unknown"] else "complete block walk")
    cfg_status = dom_status if not reach_ok else "computed; " + scope_txt
    control = {
        "base": _hex(base),
        "base_source": base_source,
        "fallthrough_predecessor": fall,
        "jump_predecessors": jumps,
        "is_header_entry": is_entry,
        "cfg_status": cfg_status,
        "reachable_from_entry": (o in reachable(graph)) if base is not None else None,
        "preceding_load_files": load_files,
    }
    # --- dataflow: writes that dominate this occurrence ---
    prior_writes = [w for w in writes if w["offset"] != o]
    cok_hits = [w for w in dom if w["dest"]["kind"] == "address"
                and _addr(w["dest"]["address"]) in COK_FLAG_ADDRESSES]
    cok_any = [w for w in prior_writes if w["dest"]["kind"] == "address"
               and _addr(w["dest"]["address"]) in COK_FLAG_ADDRESSES]
    dataflow = {
        "status": dom_status,
        "scope": graph["scope"],
        "dominating_writes": [_fmt_writer(w) for w in dom] if reach_ok else [],
        "non_dominating_writes": [_fmt_writer(w) for w in other] if reach_ok else [],
        "all_prior_writes_in_prefix": len(prior_writes),
        "indirect_writes_in_prefix": indirect_writes_in(writes),
        "cok_flag_address_coincidence": {
            "note": "address-coincidence check only; PoR flag addresses are not established",
            "dominating_hits": [_fmt_writer(w) for w in cok_hits],
            "any_in_prefix": [_fmt_writer(w) for w in cok_any],
        },
    }
    # --- candidate: set arguments (memory-ref dataflow), WALLDEF readings, CoK reading ---
    set_candidates = {}
    for role, od in zip(SET_ROLES, ops):
        entry = {"value_candidate": None, "basis": None}
        if od["kind"].startswith("memory-ref"):
            if not reach_ok:
                entry["basis"] = dom_status
            else:
                writers = [w for w in dom if w["dest"]["kind"] == "address"
                           and _addr(w["dest"]["address"]) == od["address"]]
                if len(writers) == 1 and writers[0]["value"] is not None and not indirect_writes:
                    entry["value_candidate"] = writers[0]["value"]
                    entry["basis"] = ("single dominating literal SAVE at offset %d (candidate base, "
                                      "decoded-prefix paths)" % writers[0]["offset"])
                else:
                    entry["basis"] = ("no single dominating literal writer (%d dominating, "
                                      "indirect writes in prefix: %d)"
                                      % (len(writers), indirect_writes))
        set_candidates[role] = entry
    walldef = {}
    for role, v in literal.items():
        if v is None:
            walldef[role] = None
        else:
            hits = wd_index.get(v, [])
            walldef[role] = {"value": v,
                             "archives_with_block_id": hits,
                             "present_in_any_walldef": bool(hits)}
    cok = lc.cok_hypothesis([lc.classify_operand(od) for od in ops])
    candidate = {
        "set_arguments_from_dataflow": set_candidates,
        "walldef_block_id_presence": walldef,
        "cok_branch_reading": cok,
        "control_flow": control,
        "dataflow": dataflow,
    }
    # --- unknown: evidence still missing ---
    unknown = [
        "PoR two-set flag addresses and their values at this offset (CoK 0x4BE7/0x4BE8 not assumed)",
        "memory state at block entry (NEWECL chains, GOSUB from other blocks, persistent memory)",
        "which WALLDEF archive holds each set's block (no PoR area or set binding)",
        "framing validity of all bytes before offset %d under %s framing (stop: %s at %d)"
        % (o, framing, stop.kind, stop.offset),
    ]
    if base is None or base_source != "user-supplied":
        unknown.append("vbase for PoR: candidate only; control flow and dominance depend on it")
    if graph["tail_reentry_unknown"]:
        unknown.append("undecoded tail from offset %d: paths that re-enter the prefix"
                       % stop.offset)
    if indirect_edges:
        unknown.append("%d indirect jump edge(s) in the block; their targets are unknown"
                       % indirect_edges)
    if indirect_writes:
        unknown.append("%d indirect memory write(s) (SAVE_TABLE) in the prefix" % indirect_writes)
    if any(od["kind"] == "memory-ref-2byte" for od in ops):
        unknown.append("address width of 2-byte variable operands (code 0x7F word = high) "
                       "is a spec reading, not checked on PoR")
    if any(od["kind"] in ("unknown-code", "runtime-pointer", "string") for od in ops):
        unknown.append("operand code(s) not interpreted for set arguments")
    return {
        "archive": archive,
        "toc_index": toc_index,
        "block_id": block_id,
        "framing": framing,
        "resolved": resolved,
        "candidate": candidate,
        "unknown": unknown,
    }


def indirect_writes_in(writes: list[dict]) -> int:
    return sum(1 for w in writes if w["dest"]["kind"] == "indirect")


def _addr(s: Optional[str]) -> Optional[int]:
    return None if s is None else int(s, 16)


# --------------------------------------------------------------------------
# Block-id presence (TOC read only)
# --------------------------------------------------------------------------


def block_index(install: Path, stem: str, numbers: tuple[int, ...]) -> tuple[dict, list[dict]]:
    """Map each TOC block id of ``<stem><n>.DAX`` to the archives that contain it."""
    index: dict[int, list[str]] = {}
    diags: list[dict] = []
    for n in numbers:
        name = "%s%d.DAX" % (stem, n)
        path = resolve_archive(install, stem, n)
        if path is None:
            diags.append({"archive": name, "code": "archive-absent",
                          "message": "%s archive not found" % stem})
            continue
        try:
            entries, _base = pe.parse_dax(path.read_bytes())
        except pe.EclError as exc:
            diags.append({"archive": name, "code": "container-error", "message": str(exc)})
            continue
        for e in entries:
            index.setdefault(e.block_id, []).append(name)
    return {k: sorted(v) for k, v in index.items()}, diags


# --------------------------------------------------------------------------
# Whole trace
# --------------------------------------------------------------------------


def trace_archive(path: Path, name: str, user_base: Optional[int],
                  ids: tuple[dict, dict]) -> tuple[dict, list[dict], list[dict]]:
    data = path.read_bytes()
    rec: dict = {"archive": name, "present": True, "file_bytes": len(data),
                 "file_sha256": lc._sha(data), "container": "ok", "blocks": []}
    diags: list[dict] = []
    occs: list[dict] = []
    try:
        entries, base = pe.parse_dax(data)
    except pe.EclError as exc:
        rec["container"] = "error"
        rec["container_error"] = str(exc)
        diags.append({"archive": name, "code": "container-error", "message": str(exc)})
        return rec, occs, diags
    for e in entries:
        start = base + e.data_offset
        comp = data[start:start + e.comp_size]
        brec: dict = {"toc_index": e.index, "block_id": e.block_id, "raw_size": e.raw_size,
                      "comp_size": e.comp_size}
        rec["blocks"].append(brec)
        try:
            block = pe.rle_decode(comp, e.raw_size)
        except pe.EclError as exc:
            brec["status"] = "rle-error"
            brec["error"] = str(exc)
            diags.append({"archive": name, "toc_index": e.index, "code": "rle-error",
                          "message": str(exc)})
            continue
        brec["decoded_sha256"] = lc._sha(block)
        if len(block) < 2 or int.from_bytes(block[0:2], "little") != pe.ECL_MAGIC:
            brec["status"] = "non-ecl"
            diags.append({"archive": name, "toc_index": e.index, "code": "non-ecl-block",
                          "message": "block does not start with the ECL magic word"})
            continue
        try:
            pe.parse_header(block)
        except pe.EclError as exc:
            brec["status"] = "header-error"
            brec["error"] = str(exc)
            diags.append({"archive": name, "toc_index": e.index, "code": "header-error",
                          "message": str(exc)})
            continue
        brec["status"] = "ok"
        brec["walks"] = {}
        for framing in FRAMINGS:
            block_rec, block_occs = trace_block(block, framing, name, e.index, e.block_id,
                                                user_base, ids)
            brec["walks"][framing] = block_rec
            occs.extend(block_occs)
    return rec, occs, diags


def summarize(occurrences: list[dict], archives: list[dict]) -> dict:
    """Counts only. Every number is a count of records, never a semantic claim."""
    per_framing: dict[str, dict] = {}
    for fr in FRAMINGS:
        occs = [o for o in occurrences if o["framing"] == fr]
        status_counts: dict[str, int] = {}
        for o in occs:
            key = o["candidate"]["dataflow"]["status"]
            key = key.split(":")[0] if key.startswith("not-computed") else key
            status_counts[key] = status_counts.get(key, 0) + 1
        per_framing[fr] = {
            "occurrences": len(occs),
            "dominance_status_counts": dict(sorted(status_counts.items())),
            "all_literal_set_arguments": sum(
                1 for o in occs if all(v is not None
                                       for v in o["resolved"]["literal_set_arguments"].values())),
            "fallthrough_load_files": sum(
                1 for o in occs if o["candidate"]["control_flow"]["preceding_load_files"]),
            "jump_predecessor_occurrences": sum(
                1 for o in occs if o["candidate"]["control_flow"]["jump_predecessors"]),
        }
    lf = [o["candidate"]["control_flow"]["preceding_load_files"] for o in occurrences]
    lf = [x for x in lf if x is not None]
    own_id = 0
    geo_hit = 0
    for o in occurrences:
        x = o["candidate"]["control_flow"]["preceding_load_files"]
        if x and x["arg0_value"] is not None and x["arg0_value"] == o["block_id"]:
            own_id += 1
        if x and x["geo_archives_with_block_id"]:
            geo_hit += 1
    return {
        "archives_present": sum(1 for a in archives if a["present"]),
        "blocks_ok": sum(1 for a in archives for b in a["blocks"] if b.get("status") == "ok"),
        "per_framing": per_framing,
        "preceding_load_files_records": len(lf),
        "preceding_load_files_arg0_equals_ecl_block_id": own_id,
        "preceding_load_files_arg0_has_geo_block_id": geo_hit,
        "reading": ("A LOAD_FILES arg0 equal to the ECL block id is a pattern to verify "
                    "(it may be a block-to-GEO pairing), not an area binding. Area is not inferred here."),
    }


def trace(install: Path, out: Path, user_base: Optional[int]) -> tuple[dict, int]:
    if not install.is_dir():
        raise TraceError("install folder not found")
    out = validate_output_dir(install, out)
    wd_index, wd_diags = block_index(install, WALLDEF_STEM, WALLDEF_ARCHIVES)
    geo_index, geo_diags = block_index(install, GEO_STEM, GEO_ARCHIVES)
    wd_diags = wd_diags + geo_diags
    archives, occurrences, diagnostics = [], [], list(wd_diags)
    for n in lc.ARCHIVES:
        name = "%s%d.DAX" % (lc.ARCHIVE_STEM, n)
        path = resolve_archive(install, lc.ARCHIVE_STEM, n)
        if path is None:
            archives.append({"archive": name, "present": False, "blocks": []})
            diagnostics.append({"archive": name, "code": "archive-absent",
                                "message": "archive not found in install or POOLRAD"})
            continue
        rec, occs, diags = trace_archive(path, name, user_base, (wd_index, geo_index))
        archives.append(rec)
        occurrences.extend(occs)
        diagnostics.extend(diags)
    result = {
        "schema": SCHEMA,
        "version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "tool": TOOL,
        "base_policy": ("user-supplied --vbase for every block" if user_base is not None
                        else "candidate per block: header slot 0 vaddr minus 22 (not proof)"),
        "scope": {"opcode": "0x%02X" % OPCODE, "mnemonic": lc.MNEMONIC,
                  "archives": ["%s%d.DAX" % (lc.ARCHIVE_STEM, n) for n in lc.ARCHIVES],
                  "framings": list(FRAMINGS),
                  "walldef_archives": ["%s%d.DAX" % (WALLDEF_STEM, n) for n in WALLDEF_ARCHIVES],
                  "geo_archives": ["%s%d.DAX" % (GEO_STEM, n) for n in GEO_ARCHIVES]},
        "walldef_block_ids": {str(k): v for k, v in sorted(wd_index.items())},
        "geo_block_ids": {str(k): v for k, v in sorted(geo_index.items())},
        "summary": summarize(occurrences, archives),
        "archives": archives,
        "load_pieces": occurrences,
        "diagnostics": diagnostics,
        "not_claimed": NOT_CLAIMED,
    }
    return result, (1 if diagnostics else 0)


# --------------------------------------------------------------------------
# Markdown report
# --------------------------------------------------------------------------


def render_report(result: dict) -> str:
    lines: list[str] = []
    a = lines.append
    a("# Pool of Radiance LOAD_PIECES (0x37) operand trace")
    a("")
    a("**Status: TRACE-ONLY. `playable: false`.** Annotates every decoded 0x37 with its raw")
    a("bytes, operand kinds, control-flow predecessors and block-local dataflow. Nothing here")
    a("binds a WALLDEF block to a set or a wall. See `docs/por-loadpieces-trace.md`.")
    a("")
    a("Base policy: %s." % result["base_policy"])
    a("")
    a("## Archives")
    a("")
    a("| Archive | Present | Bytes | SHA-256 | Container | Blocks |")
    a("|---|---|---|---|---|---|")
    for ar in result["archives"]:
        if not ar["present"]:
            a("| %s | no | - | - | - | - |" % ar["archive"])
            continue
        a("| %s | yes | %d | `%s` | %s | %d |" % (ar["archive"], ar["file_bytes"],
                                                 ar["file_sha256"], ar["container"],
                                                 len(ar["blocks"])))
    a("")
    a("## Block walks and graph status")
    a("")
    a("| Archive | TOC | Block | Framing | Stop | Offset | Base (source) | Graph | Scope | Header slots on starts | Indirect edges |")
    a("|---|---|---|---|---|---|---|---|---|---|---|")
    for ar in result["archives"]:
        for b in ar["blocks"]:
            if b.get("status") != "ok":
                a("| %s | %d | %d | - | %s | - | - | - | - | - | - |"
                  % (ar["archive"], b["toc_index"], b["block_id"], b.get("status")))
                continue
            for fr in result["scope"]["framings"]:
                w = b["walks"][fr]
                on = sum(1 for s in w["graph"]["header_slots"] if s["on_instruction_start"])
                base = "%s (%s)" % (w["base"] or "none", w["base_source"])
                a("| %s | %d | %d | %s | %s | %d | %s | %s | %s | %d/%d | %d |"
                  % (ar["archive"], b["toc_index"], b["block_id"], fr,
                     w["stop"]["kind"], w["stop"]["offset"], base,
                     w["graph"]["status"], w["graph"]["scope"], on,
                     len(w["graph"]["header_slots"]), w["indirect_jump_edges"]))
    a("")
    a("## LOAD_PIECES occurrences")
    a("")
    if not result["load_pieces"]:
        a("No 0x37 was decoded in any walk.")
    else:
        a("| Archive | TOC | Block | Framing | Offset | Raw bytes | Literal set args | Fall-through pred | Jump preds | CFG | Dominating writes | WALLDEF ids present |")
        a("|---|---|---|---|---|---|---|---|---|---|---|---|")
        for o in result["load_pieces"]:
            r = o["resolved"]
            c = o["candidate"]
            cf = c["control_flow"]
            fp = cf["fallthrough_predecessor"]
            lit = r["literal_set_arguments"]
            lit_s = ", ".join("%s=%s" % (k.split("_")[0], "-" if v is None else v)
                              for k, v in lit.items())
            wd = c["walldef_block_id_presence"]
            present = ", ".join("%s:%s" % (k.split("_")[0],
                                           "yes" if (v and v["present_in_any_walldef"]) else "no")
                                for k, v in wd.items() if v is not None)
            dom_n = len(c["dataflow"]["dominating_writes"])
            a("| %s | %d | %d | %s | %d | %s | %s | %s | %d | %s | %s | %s |"
              % (o["archive"], o["toc_index"], o["block_id"], o["framing"], r["offset"],
                 r["raw_hex"], lit_s,
                 "-" if fp is None else "%d (%s)" % (fp["offset"], fp["mnemonic"]),
                 len(cf["jump_predecessors"]), cf["cfg_status"],
                 dom_n if c["dataflow"]["status"] == "computed" else "n/a",
                 present or "-"))
    a("")
    a("## Diagnostics")
    a("")
    if not result["diagnostics"]:
        a("None.")
    else:
        for d in result["diagnostics"]:
            where = d["archive"] + ("" if "toc_index" not in d else " TOC %d" % d["toc_index"])
            a("- %s: `%s`: %s" % (where, d["code"], d["message"]))
    a("")
    a("## WALLDEF block ids (TOC only)")
    a("")
    a("| Block id | WALLDEF archives |")
    a("|---|---|")
    for k, v in result["walldef_block_ids"].items():
        a("| %s | %s |" % (k, ", ".join(v)))
    a("")
    a("## Not claimed")
    a("")
    for item in result["not_claimed"]:
        a("- %s" % item)
    a("")
    return "\n".join(lines)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def write_outputs(result: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_loadpieces_trace.json").write_text(
        json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "por_loadpieces_trace_report.md").write_text(
        render_report(result), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance LOAD_PIECES (0x37) operand trace across ECL1..ECL8 (read-only).")
    ap.add_argument("--install", required=True,
                    help="PoR install folder (ECL<n>.DAX and WALLDEF<n>.DAX here or in POOLRAD/)")
    ap.add_argument("-o", "--out", required=True,
                    help="output folder (outside the install; inside the repo only under data/)")
    ap.add_argument("--vbase", help="user-supplied vbase for jump resolution (hex or decimal); "
                                    "default: per-block candidate, not proof")
    args = ap.parse_args(argv)
    out = Path(args.out)
    try:
        user_base = pe.parse_vbase(args.vbase)
        result, code = trace(Path(args.install), out, user_base)
        write_outputs(result, out)
    except (TraceError, PorSourceError, PorMapError, pe.EclError) as exc:
        print("por_loadpieces_trace: error: %s" % exc, file=sys.stderr)
        return 2
    print("wrote %s and %s (%s, playable=false; %d LOAD_PIECES traced; %d diagnostics)"
          % (out / "por_loadpieces_trace.json", out / "por_loadpieces_trace_report.md",
             STATUS, len(result["load_pieces"]), len(result["diagnostics"])))
    return code


if __name__ == "__main__":
    sys.exit(main())
