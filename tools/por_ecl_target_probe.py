#!/usr/bin/env python3
"""Pool of Radiance ECL far-target probe: GAME.OVR:0x0E63B -> 0x0AF8:0x023F.

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, playable: false.

The ECL loader calls ``9A 3F 02 F8 0A`` at GAME.OVR file offset 0x0E63B: a far
call to the literal ``0x0AF8:0x023F``. This probe asks what the pinned retail
START.EXE bytes support for mapping that target into the resident image, and what
the bytes at each candidate establish. It does not name the target's routine,
does not decide that it is an interrupt handler, allocator, reader or writer, and
does not interpret the returned DX:AX.

Conventions kept apart in the output (each value is labelled with one of them):

  * raw literal          the seg:off words as written in the call (0x0AF8:0x023F);
  * relocation / fixup   the overlay's fixup table lists the seg word (GAME.OVR
                         bytes); START's header reports its relocation count, which
                         is recorded in the output but not used to relocate anything;
  * load segment         the runtime segment the resident image is loaded at. The
                         START entry CS (live 0x1796, quoted from the runtime capture)
                         less the file's entry CS gives 0x0824; that is quoted, not
                         fixed by the static bytes alone;
  * file offset          a byte position in START.EXE (or GAME.OVR).

Candidate mappings (file offsets in START.EXE) are enumerated and checked; nothing
else is tried:

  zero-skew-mz-load        hdr + seg*16 + off   (the assumption por_farcall_resolve.py
                           records; defensible as an assumption, not proven here)
  conditional-routine-b-cs file_base(0x131C) + off, where file_base is the byte-window
                           base the runtime capture matched for routine B. Applies only
                           if seg + load segment equals routine B's live CS 0x131C.
                           CONDITIONAL: rests on premises not captured here (see the
                           verdict). It is never promoted, and it is not a runtime
                           resolution.
  excluded: -1 skew        the GoldBox CoK comparator (Greybox import); PoR's own stub
                           test rejected it, so it is reported, not used
  excluded: no MZ base     seg*16 + off       contradicts the MZ image base
  excluded: segment dropped  hdr + off        discards the literal segment word

For each candidate it reports the bytes, whether the offset is a VROOMM ``CD 3F``
stub, whether it begins a Borland prologue, and whether it is an instruction start
after the nearest preceding return (an inferred routine boundary, not a proof). It
also reports a bounded linear walk from the candidate to the first return; branches
are not followed.

The verdict keeps three things apart:

  * clean_code_identification  a DEFENSIBLE candidate identifies code (stub, prologue,
                               or instruction start after a return);
  * promising_conditional_candidates  a CONDITIONAL candidate identifies code. This is
                               a lead, not a resolution;
  * runtime_target_resolved    always false here. Static bytes do not show the overlay
                               fixup delta or that the call at 0x0E63B runs.

Usage
  python3 tools/por_ecl_target_probe.py --install "PATH/TO/POOLRAD" \
      -o data/work/por-ecl-target-probe/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_ecl_target_probe.json        schema openua.por-ecl-target-probe, playable: false
  por_ecl_target_probe_report.md   the candidate table and the verdict

Exit codes
  0  a defensible mapping cleanly identifies code (stub, prologue or instruction start)
  1  output written; no defensible mapping cleanly identifies code. A promising
     conditional candidate does NOT change this to 0: it is not a resolved target.
  2  named refusal: bad install, a file not matching its pin (without
     --allow-unpinned), a call site whose bytes are not 9A 3F 02 F8 0A, or unsafe output
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_farcall_resolve as frs  # noqa: E402
import por_loadpieces_handler as dec  # noqa: E402

SCHEMA = "openua.por-ecl-target-probe"
SCHEMA_VERSION = 2
STATUS = "static-probe-only"
TOOL = "tools/por_ecl_target_probe.py"

CALL_SITE = 0x0E63B                       # GAME.OVR file offset of the 9A
CALL_BYTES = bytes.fromhex("9a 3f 02 f8 0a")
LIT_OFF = 0x023F
LIT_SEG = 0x0AF8

# Runtime facts quoted from docs/por-int3f-runtime-capture.md (not re-derived here).
LIVE_ENTRY_CS = 0x1796                    # first debugger stop: CS:IP 1796:0012
LOAD_SEG_QUOTED = 0x0824                  # 0x1796 - 0x0F72 (file entry CS)
ROUTINE_B = {
    "live_cs": 0x131C,
    "file_base": 0xAC76,                  # byte-window match, unique
    "window_cs_offsets": (0x00D0, 0x0150),  # 131C:00D0..014F, the only verified range
    "handler_ip": 0x00D7,
    "handler_file": 0xAD4D,
}
# Routine A: the live INT 3Fh handler CS:IP 12C6:02E6 is at file 0xA9FC.
RUNTIME_HANDLER_IP = 0x02E6
RUNTIME_HANDLER_FILE = 0xA9FC
ROUTINE_A_CS = 0x12C6

BACK_SEARCH = 16                          # bytes searched backwards for a preceding return
WALK_LIMIT = 64

CONDITIONAL_ID = "conditional-routine-b-cs"


def _dec(data: bytes, p: int) -> Optional[dec.Insn]:
    """Decode one instruction, or None. Catches every decoder failure (the 8086
    decoder can raise IndexError for an invalid mov-sreg encoding)."""
    if p < 0 or p >= len(data):
        return None
    try:
        return dec.decode(data, p)
    except Exception:  # noqa: BLE001 - any decode failure is a non-instruction here
        return None


def _walk(data: bytes, off: int, limit: int) -> tuple[list[dec.Insn], Optional[str]]:
    """Linear walk from ``off``, stopping after the first ret/retf or ``limit``."""
    out: list[dec.Insn] = []
    p = off
    while len(out) < limit:
        ins = _dec(data, p)
        if ins is None:
            return out, "undecodable at file offset 0x%05x" % p
        out.append(ins)
        p = ins.end
        if ins.flow in ("ret", "retf"):
            break
    return out, None


def literal_at(ovr: bytes, at: int) -> dict:
    """Check the call bytes at ``at`` and return the raw literal and its positions."""
    got = ovr[at:at + 5]
    if got != CALL_BYTES:
        raise PorSourceError("GAME.OVR call site 0x%05x is %s, not %s"
                             % (at, got.hex(" "), CALL_BYTES.hex(" ")))
    off = int.from_bytes(ovr[at + 1:at + 3], "little")
    seg = int.from_bytes(ovr[at + 3:at + 5], "little")
    return {
        "file_offset": at,
        "bytes_hex": got.hex(" "),
        "seg": seg,
        "off": off,
        "seg_word_file_offset": at + 3,
        "off_word_file_offset": at + 1,
    }


def push_before(ovr: bytes, at: int) -> dict:
    """The word pushed immediately before the call, and the bytes that follow it.

    Only the simple shape ``mov ax,imm16 ; push ax ; call`` is recognised.
    ``immediate_sp_adjust_follows`` says only that the next instruction bytes are an
    ``add sp,imm`` (83 C4 / 81 C4). It does NOT say whether the caller cleans up the
    pushed word anywhere else: that needs the whole routine, which is not inspected.
    """
    pre = ovr[at - 4:at]
    pushed = None
    if len(pre) == 4 and pre[0] == 0xB8 and pre[3] == 0x50:
        pushed = int.from_bytes(pre[1:3], "little")
    nxt = ovr[at + 5:at + 7]
    return {
        "bytes_before_hex": pre.hex(" "),
        "pushed_word": pushed,
        "pushed_word_hex": ("0x%04x" % pushed) if pushed is not None else None,
        "next_bytes_hex": ovr[at + 5:at + 10].hex(" "),
        "immediate_sp_adjust_follows": nxt in (b"\x83\xc4", b"\x81\xc4"),
    }


def preceding_return(data: bytes, f: int, back: int = BACK_SEARCH) -> Optional[dict]:
    """Nearest ret/retf that ends at or before ``f``, searched backwards from f.

    The byte after such a return is taken as an inferred routine boundary. That is
    an assumption about layout, recorded as one, not a proof.
    """
    for k in range(1, back + 1):
        p = f - k
        ins = _dec(data, p)
        if ins is not None and ins.flow in ("ret", "retf") and ins.end <= f:
            return {"ret_at": p, "ret_text": ins.text(), "boundary": ins.end}
    return None


def chain_facts(data: bytes, f: int) -> dict:
    """Whether ``f`` is an instruction start in the walk from the inferred boundary."""
    pr = preceding_return(data, f)
    if pr is None:
        return {"preceding_return": None, "instruction_start": False,
                "covered_by_chain": False, "straddling": None, "chain_reaches_return": False,
                "chain_starts": []}
    insns, err = _walk(data, pr["boundary"], WALK_LIMIT)
    starts = [i.off for i in insns]
    last_end = insns[-1].end if insns else pr["boundary"]
    covered = pr["boundary"] <= f < last_end
    straddle = next((i for i in insns if i.off < f < i.end), None)
    return {
        "preceding_return": pr,
        "instruction_start": f in starts,
        "covered_by_chain": covered,
        "straddling": None if straddle is None else {
            "file_offset": straddle.off, "bytes_hex": straddle.raw.hex(" "), "text": straddle.text()},
        "chain_reaches_return": bool(insns) and insns[-1].flow in ("ret", "retf"),
        "chain_error": err,
        "chain_starts": starts,
    }


def walk_summary(data: bytes, off: int, limit: int = WALK_LIMIT) -> dict:
    """Bounded linear facts from ``off`` to the first return (or the limit).

    Branches are not followed, so this is a straight-line walk, not a function
    analysis.
    """
    insns, err = _walk(data, off, limit)
    last = insns[-1] if insns else None
    is_ret = last is not None and last.flow in ("ret", "retf")
    return {
        "start": off,
        "count": len(insns),
        "reaches_return": is_ret,
        "return_flow": last.flow if is_ret else None,
        "return_file_offset": last.off if is_ret else None,
        "return_imm": last.imm if is_ret else None,
        "push_ds": sum(1 for i in insns if i.op == 0x1E and not i.prefixes),
        "pop_ds": sum(1 for i in insns if i.op == 0x1F and not i.prefixes),
        "int_vectors": [i.imm for i in insns if i.op == 0xCD and i.imm is not None],
        "far_calls": [i.far for i in insns if i.flow == "call_far" and i.far is not None],
        "error": err,
        "instructions": [{"off": i.off, "bytes_hex": i.raw.hex(" "), "text": i.text(), "flow": i.flow}
                         for i in insns],
    }


def conditional_routine_b(seg: int, off: int, load_seg: int) -> dict:
    """The routine-B segment candidate. Conditional on the premises listed in the reason.

    Its file offset is the byte-window base the runtime capture matched for routine B,
    plus the same-CS offset. The window matched CS offsets 0x00D0..0x014F only, so the
    base is applied outside its verified range. The CS match only says the raw literal
    and the load segment land on routine B's live CS; it says nothing about the overlay
    fixup having been applied.
    """
    cs = (seg + load_seg) & 0xFFFF
    cs_match = cs == ROUTINE_B["live_cs"]
    load_ok = load_seg == LOAD_SEG_QUOTED
    lo, hi = ROUTINE_B["window_cs_offsets"]
    viable = cs_match and load_ok
    return {
        "id": CONDITIONAL_ID,
        "formula": "file_base(0x131C) + off, if (seg + load segment) == 0x131C",
        "file_offset": ROUTINE_B["file_base"] + off,
        "status": "conditional" if viable else "excluded",
        "live_cs": cs,
        "cs_match": cs_match,
        "load_segment": load_seg,
        "load_segment_matches_capture": load_ok,
        "window_cs_offsets": [lo, hi],
        "outside_verified_window": not (lo <= off < hi),
        "reason": (
            "Raw seg 0x%04X plus load segment 0x%04X gives 0x%04X, routine B's live CS in "
            "docs/por-int3f-runtime-capture.md. That capture matched routine B's bytes at file "
            "base 0x%05X over CS offsets 0x%04X..0x%04X only, and the base is applied to offset "
            "0x%04X, outside that window. CONDITIONAL on (a) the overlay fixup adding the load "
            "segment to the listed seg word, not captured; (b) the window base covering the whole "
            "segment, not captured; (c) the call at 0x0E63B running, not traced. Not a resolved "
            "runtime target; not promoted."
            % (seg, load_seg, cs, ROUTINE_B["file_base"], lo, hi - 1, off)
            if viable else
            "Load segment or CS does not match routine B's capture (CS 0x%04X); not used." % cs),
    }


def candidates(hdr: int, seg: int, off: int, load_seg: int = LOAD_SEG_QUOTED) -> list[dict]:
    rel = seg * 16 + off
    return [
        {"id": "zero-skew-mz-load", "formula": "hdr + seg*16 + off", "file_offset": hdr + rel,
         "status": "defensible-assumption",
         "reason": "MZ load module begins at hdr (cparhdr = 32, nreloc = 0); the literal segment "
                   "is taken relative to that base. This is the assumption por_farcall_resolve.py "
                   "records; it is not proven by these bytes. It is the direct MZ map, so it "
                   "carries the contiguity assumption discussed in the runtime cross-check."},
        {"id": "excluded-cok-minus-1", "formula": "hdr + seg*16 + off - 1",
         "file_offset": hdr + rel - 1, "status": "excluded",
         "reason": "GoldBox CoK skew (Greybox import, not PoR evidence). PoR's own stub test "
                   "rejected the -1 skew for both handler 2b calls (por-farcall-resolution item 6). "
                   "Reported as a comparator only."},
        {"id": "excluded-no-mz-base", "formula": "seg*16 + off", "file_offset": rel,
         "status": "excluded",
         "reason": "Treats the literal as a file offset with no MZ base. Contradicts the MZ "
                   "load-module model (image starts at hdr)."},
        {"id": "excluded-segment-dropped", "formula": "hdr + off", "file_offset": hdr + off,
         "status": "excluded",
         "reason": "Drops the literal segment word, which the overlay fixup table lists as a "
                   "loader-fixed selector. No basis to discard it."},
        conditional_routine_b(seg, off, load_seg),
    ]


def evaluate(start: bytes, groups: list[dict], cand: dict) -> dict:
    f = cand["file_offset"]
    row = dict(cand)
    row["in_image"] = 0 <= f < len(start)
    if not row["in_image"]:
        row.update({"bytes_hex": None, "stub": None, "prologue": False, "chain": None,
                    "identification": None, "clean": False})
        return row
    row["bytes_hex"] = start[f:f + 12].hex(" ")
    hit = frs.group_for_stub(groups, f)
    row["stub"] = None if hit is None else {
        "group_fileofs": hit[0]["fileofs"], "index": hit[1], "proc_off": hit[0]["procs"][hit[1]]}
    row["prologue"] = start[f:f + 3] in frs.PROLOGUES
    row["chain"] = chain_facts(start, f)
    if row["stub"] is not None:
        ident = "vroom-stub"
    elif row["prologue"]:
        ident = "prologue-entry"
    elif row["chain"]["instruction_start"] and row["chain"]["chain_reaches_return"]:
        ident = "instruction-start-after-return"
    else:
        ident = None
    row["identification"] = ident
    row["clean"] = ident is not None
    return row


def runtime_alignment(hdr: int) -> dict:
    """Quoted runtime bases and their residue mod 16 relative to hdr.

    The residue is only meaningful under an EXTRA assumption, which this probe does not
    make on the runtime capture's behalf: that START is a contiguous MZ map starting at
    hdr, with each segment paragraph-aligned, so file = hdr + (CS - load segment)*16 + off.
    Under that assumption the residue should be 0. The byte matches themselves are not
    affected by it: they were made at the stated base.
    """
    base_a = RUNTIME_HANDLER_FILE - RUNTIME_HANDLER_IP
    base_b = ROUTINE_B["file_base"]
    direct_b = hdr + (ROUTINE_B["live_cs"] - LOAD_SEG_QUOTED) * 16
    return {
        "source": "docs/por-int3f-runtime-capture.md (quoted, not re-derived here)",
        "extra_assumption": "contiguous paragraph-aligned MZ map: file = hdr + (CS - load segment)*16 + off",
        "routine_a": {
            "live_cs": ROUTINE_A_CS,
            "implied_cs_file_base": base_a,
            "residue_mod_16": (base_a - hdr) % 16,
        },
        "routine_b": {
            "live_cs": ROUTINE_B["live_cs"],
            "byte_window_file_base": base_b,
            "byte_window_cs_offsets": list(ROUTINE_B["window_cs_offsets"]),
            "residue_mod_16": (base_b - hdr) % 16,
        },
        "direct_map_base_routine_b": direct_b,
        "difference_direct_minus_window_base": direct_b - base_b,
        "note": ("Under the extra contiguous-map assumption, the residue is 0 and the direct map "
                 "places routine B's CS at direct_map_base_routine_b, not at the byte-window base. "
                 "That is a conflict between the assumption and the window match. It is not a "
                 "refutation of the capture, which matched its bytes at the window base. The probe "
                 "does not choose a mapping from it."),
    }


def analyze(start: bytes, ovr: bytes, at: int = CALL_SITE) -> dict:
    """Pure function over the two byte strings. Raises PorSourceError on a bad call site."""
    hdr = frs.mz_image_base(start)
    entry_cs = struct.unpack_from("<H", start, 0x16)[0]
    nreloc = struct.unpack_from("<H", start, 0x06)[0]
    load_seg_hdr = (LIVE_ENTRY_CS - entry_cs) & 0xFFFF
    groups = frs.scan_groups(start, ovr)
    lit = literal_at(ovr, at)
    seg, off = lit["seg"], lit["off"]
    overlay = frs.group_containing_code(groups, at)
    if overlay is None:
        seg_listed = None
        off_listed = None
        overlay_doc = None
    else:
        table = frs.fixup_table(ovr, overlay)
        seg_listed = (lit["seg_word_file_offset"] - overlay["fileofs"]) in table
        off_listed = (lit["off_word_file_offset"] - overlay["fileofs"]) in table
        overlay_doc = {"fileofs": overlay["fileofs"], "codesz": overlay["codesz"],
                       "fixupsz": overlay["fixupsz"]}
    rows = [evaluate(start, groups, c) for c in candidates(hdr, seg, off, load_seg_hdr)]
    defensible = [r["id"] for r in rows if r["status"] == "defensible-assumption"]
    clean = [r["id"] for r in rows if r["status"] == "defensible-assumption" and r["clean"]]
    conditional = [r["id"] for r in rows if r["status"] == "conditional"]
    promising = [r["id"] for r in rows if r["status"] == "conditional" and r["clean"]]
    zero = next(r for r in rows if r["id"] == "zero-skew-mz-load")
    cond = next(r for r in rows if r["id"] == CONDITIONAL_ID)
    zero_walk = walk_summary(start, zero["file_offset"]) if zero["in_image"] else None
    cond_walk = walk_summary(start, cond["file_offset"]) if cond["in_image"] else None
    chain_start = zero["chain"]["preceding_return"]["boundary"] if (
        zero["in_image"] and zero["chain"]["preceding_return"]) else None
    chain_walk = walk_summary(start, chain_start) if chain_start is not None else None
    diagnostics = []
    if not clean:
        diagnostics.append("no defensible mapping cleanly identifies code at the far target")
    for pid in promising:
        r = next(x for x in rows if x["id"] == pid)
        diagnostics.append("conditional candidate %s identifies code (%s) at file 0x%05x; conditional "
                           "on the overlay fixup delta and on the call running, neither captured; "
                           "not promoted" % (pid, r["identification"], r["file_offset"]))
    if zero["in_image"] and zero_walk and zero_walk["pop_ds"] and not zero_walk["push_ds"]:
        diagnostics.append("the walk from the zero-skew target pops DS with no push in the walk")
    if zero["chain"] and zero["chain"]["straddling"]:
        diagnostics.append("the zero-skew target lies inside an instruction of the chain that "
                           "follows the nearest preceding return")
    rt = runtime_alignment(hdr)
    if rt["routine_a"]["residue_mod_16"] or rt["routine_b"]["residue_mod_16"]:
        diagnostics.append("under the extra contiguous-MZ-map assumption the runtime byte-window "
                           "bases have residue %d mod 16 (not 0), and the direct map places CS 0x%04X "
                           "%d bytes away from the window base; the probe does not choose a mapping "
                           "from this" % (rt["routine_b"]["residue_mod_16"], ROUTINE_B["live_cs"],
                                          rt["difference_direct_minus_window_base"]))
    if clean:
        statement = ("A defensible mapping cleanly identifies code (%s). The bounded facts below "
                     "are control-flow facts only, not a routine name." % ", ".join(clean))
    elif promising:
        statement = ("No defensible mapping cleanly identifies code at the far target. A conditional "
                     "candidate (%s) is promising: it identifies code cleanly, but it rests on premises "
                     "not captured here. It is not a resolved runtime target, and nothing is promoted."
                     % ", ".join(promising))
    else:
        statement = ("No defensible mapping cleanly identifies code at the far target. The "
                     "zero-skew target is in-image but is not a stub, not a prologue, and not an "
                     "instruction start after the nearest preceding return.")
    return {
        "image": {"hdr": hdr, "file_len": len(start), "gameovr_len": len(ovr),
                  "entry_cs": entry_cs, "nreloc": nreloc,
                  "load_segment_from_header": load_seg_hdr},
        "call_site": {
            **lit,
            "push": push_before(ovr, at),
            "overlay": overlay_doc,
            "seg_word_in_fixup_table": seg_listed,
            "off_word_in_fixup_table": off_listed,
        },
        "conventions": [
            {"label": "raw literal", "value": "0x%04x:0x%04x" % (seg, off)},
            {"label": "relocation / fixup", "value": "seg word listed in overlay fixup table: %s"
             % seg_listed},
            {"label": "load segment", "value": "0x%04X from the runtime capture (START entry CS 0x%04X "
             "less file entry CS 0x%04X); quoted, not fixed by the static bytes alone"
             % (LOAD_SEG_QUOTED, LIVE_ENTRY_CS, entry_cs)},
            {"label": "file offset", "value": "hdr = %d; candidates below are START.EXE file offsets"
             % hdr},
            {"label": "conditional candidate", "value": "rests on premises not captured here; "
             "never promoted"},
        ],
        "candidates": rows,
        "zero_skew_walk": zero_walk,
        "conditional_walk": cond_walk,
        "chain_walk": chain_walk,
        "verdict": {
            "defensible_candidates": defensible,
            "clean_defensible_candidates": clean,
            "clean_code_identification": bool(clean),
            "conditional_candidates": conditional,
            "promising_conditional_candidates": promising,
            "runtime_target_resolved": False,
            "runtime_target_resolved_reason": "Static bytes do not establish the overlay fixup delta "
            "or that the call at 0x0E63B runs; no runtime trace was taken.",
            "promoted_targets": [],
            "statement": statement,
        },
        "runtime_alignment": rt,
        "diagnostics": diagnostics,
    }


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    ovr_path = frs.find_file(install, frs.OVR_NAME)
    exe_path = frs.find_file(install, frs.EXE_NAME)
    ovr = ovr_path.read_bytes()
    start = exe_path.read_bytes()
    pin_status = {}
    for name, data in ((frs.OVR_NAME, ovr), (frs.EXE_NAME, start)):
        size, sha = frs.PINNED[name]
        ok = len(data) == size and hashlib.sha256(data).hexdigest() == sha
        pin_status[name] = {"size": len(data), "sha256": hashlib.sha256(data).hexdigest(),
                            "pin_match": ok}
        if not ok and not allow_unpinned:
            raise PorSourceError("%s does not match its pinned size and SHA-256 "
                                 "(use --allow-unpinned to probe it anyway; the output "
                                 "will not be retail evidence)" % name)
    try:
        result = analyze(start, ovr)
    except ValueError as exc:
        raise PorSourceError(str(exc)) from exc
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "source": {"pins": pin_status,
                   "all_pins_match": all(v["pin_match"] for v in pin_status.values())},
        "assumptions": [
            "The MZ load module begins at the header size (cparhdr * 16).",
            "The zero-skew candidate takes the far literal segment relative to that base, as in "
            "por_farcall_resolve.py.",
            "An instruction start after a preceding ret/retf is an inferred routine boundary.",
            "The conditional routine-B candidate applies the byte-window base 0x0AC76 to same-CS "
            "offset 0x023F, outside the window the capture verified (CS 0x00D0..0x014F). It assumes "
            "the segment is one contiguous file region.",
            "The conditional candidate assumes the overlay fixup adds the load segment 0x0824 to the "
            "listed seg word. This is not captured.",
        ],
        "not_established": [
            "Which candidate is the true image address of 0x0AF8:0x023F, if any. The conditional "
            "candidate is a lead, not a resolution.",
            "Whether the overlay fixup adds the load segment to the seg word at GAME.OVR 0x0E63E.",
            "Whether routine B's byte window extends to CS offset 0x023F.",
            "How the single relocated literal in the routine-B window (131C:00F4) is adjusted by the "
            "loader, given the START header's relocation count (image.nreloc).",
            "The meaning of the pushed word (0x1E00 at the call site) or of the returned DX:AX.",
            "Whether the call at 0x0E63B runs at runtime; no trace was taken.",
            "What the target routine does, or whether it allocates, reads or writes anything.",
        ],
        **result,
    }
    write_outputs(doc, out)
    if doc["diagnostics"] or not doc["source"]["all_pins_match"] or not doc["verdict"]["clean_code_identification"]:
        return doc, 1
    return doc, 0


def _walk_lines(w: dict) -> list[str]:
    return ["- `%05x` `%s` %s" % (i["off"], i["bytes_hex"], i["text"]) for i in w["instructions"]]


def render_report(doc: dict) -> str:
    cs = doc["call_site"]
    v = doc["verdict"]
    lines = [
        "# PoR ECL far target probe (GAME.OVR:0x%05X -> 0x%04X:0x%04X)" % (
            cs["file_offset"], cs["seg"], cs["off"]),
        "",
        "Status: %s, playable: %s." % (doc["status"], str(doc["playable"]).lower()),
        "",
        "## Pins",
        "",
    ]
    for name, pv in sorted(doc["source"]["pins"].items()):
        lines.append("- `%s`: %d bytes, sha256 `%s`, pin match %s"
                     % (name, pv["size"], pv["sha256"], str(pv["pin_match"]).lower()))
    p = cs["push"]
    lines += ["", "## Call site (raw literal)", "",
              "- bytes `%s` at GAME.OVR 0x%05x" % (cs["bytes_hex"], cs["file_offset"]),
              "- seg word in overlay fixup table: %s; off word in fixup table: %s"
              % (cs["seg_word_in_fixup_table"], cs["off_word_in_fixup_table"]),
              "- word pushed before the call: %s; immediate SP adjust follows the call: %s"
              " (only the next bytes are checked; the whole routine is not inspected)"
              % (p["pushed_word_hex"], str(p["immediate_sp_adjust_follows"]).lower()),
              "", "## Candidate mappings (START.EXE file offsets)", "",
              "| id | status | file offset | bytes | stub | prologue | instruction start after return | clean |",
              "| --- | --- | ---: | --- | --- | --- | --- | --- |"]
    for r in doc["candidates"]:
        ch = r["chain"]
        lines.append("| %s | %s | 0x%05x | `%s` | %s | %s | %s | %s |" % (
            r["id"], r["status"], r["file_offset"], r["bytes_hex"] or "-",
            "yes" if r["stub"] else "no", str(r["prologue"]).lower(),
            str(ch["instruction_start"]).lower() if ch else "-", str(r["clean"]).lower()))
    lines += ["", "## Verdict", "", v["statement"], "",
              "- clean code identification (defensible): %s" % str(v["clean_code_identification"]).lower(),
              "- promising conditional candidates: %s" % (", ".join(v["promising_conditional_candidates"]) or "none"),
              "- runtime target resolved: %s (%s)" % (str(v["runtime_target_resolved"]).lower(),
                                                      v["runtime_target_resolved_reason"]),
              "- promoted targets: %s" % (", ".join(v["promoted_targets"]) or "none"), ""]
    cr = next(r for r in doc["candidates"] if r["id"] == CONDITIONAL_ID)
    lines += ["## Conditional candidate (routine B segment)", "",
              "- %s" % cr["reason"],
              "- live CS 0x%04X = seg 0x%04X + load segment 0x%04X; CS match: %s"
              % (cr["live_cs"], cs["seg"], cr["load_segment"], str(cr["cs_match"]).lower()),
              "- file offset 0x%05x (base 0x%05X + 0x%04X); outside verified window: %s"
              % (cr["file_offset"], ROUTINE_B["file_base"], cs["off"],
                 str(cr["outside_verified_window"]).lower()),
              "- bytes `%s`; prologue: %s; identification: %s"
              % (cr["bytes_hex"] or "-", str(cr["prologue"]).lower(), cr["identification"]), ""]
    cw = doc["conditional_walk"]
    if cw:
        lines += ["## Bounded linear walk from the conditional candidate (branches not followed)", "",
                  "- instructions: %d; reaches return: %s; return flow: %s; return imm: %s; push ds: %d; pop ds: %d"
                  % (cw["count"], str(cw["reaches_return"]).lower(), cw["return_flow"], cw["return_imm"],
                     cw["push_ds"], cw["pop_ds"]), ""]
        lines += _walk_lines(cw)
        lines.append("")
    zrow = next(r for r in doc["candidates"] if r["id"] == "zero-skew-mz-load")
    st = zrow["chain"]["straddling"] if zrow["chain"] else None
    if st:
        lines += ["## Direct zero-skew candidate", "",
                  "- zero-skew target 0x%05x falls inside the instruction at 0x%05x `%s` (%s) "
                  "of the walk from the inferred boundary" % (
                      zrow["file_offset"], st["file_offset"], st["bytes_hex"], st["text"]),
                  "- it differs from the conditional candidate by 0x%X bytes"
                  % abs(zrow["file_offset"] - cr["file_offset"]), ""]
    zw = doc["zero_skew_walk"]
    if zw:
        lines += ["## Bounded walk from the zero-skew target", "",
                  "- instructions: %d; reaches return: %s; return imm: %s; push ds: %d; pop ds: %d"
                  % (zw["count"], str(zw["reaches_return"]).lower(), zw["return_imm"],
                     zw["push_ds"], zw["pop_ds"]), ""]
        lines += _walk_lines(zw)
        lines.append("")
    cwk = doc["chain_walk"]
    if cwk:
        lines += ["## Bounded walk from the inferred boundary", "",
                  "- start 0x%05x; instructions: %d; reaches return: %s; push ds: %d; pop ds: %d"
                  % (cwk["start"], cwk["count"], str(cwk["reaches_return"]).lower(),
                     cwk["push_ds"], cwk["pop_ds"]), ""]
        lines += _walk_lines(cwk)
        lines.append("")
    ra = doc["runtime_alignment"]
    lines += ["## Runtime cross-check (quoted)", "",
              "- extra assumption (not made on the capture's behalf): %s" % ra["extra_assumption"],
              "- routine A base 0x%05x, residue mod 16 = %d" % (
                  ra["routine_a"]["implied_cs_file_base"], ra["routine_a"]["residue_mod_16"]),
              "- routine B byte-window base 0x%05x, residue mod 16 = %d" % (
                  ra["routine_b"]["byte_window_file_base"], ra["routine_b"]["residue_mod_16"]),
              "- direct map base for CS 0x%04X = 0x%05x; differs from the window base by 0x%X"
              % (ROUTINE_B["live_cs"], ra["direct_map_base_routine_b"],
                 ra["difference_direct_minus_window_base"]),
              "- %s" % ra["note"], ""]
    lines += ["## Diagnostics", ""]
    lines += ["- %s" % d for d in doc["diagnostics"]] or ["- none"]
    lines += ["", "## Not established", ""] + ["- %s" % x for x in doc["not_established"]]
    return "\n".join(lines) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_ecl_target_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "por_ecl_target_probe_report.md").write_text(render_report(doc), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--install", required=True, help="user-supplied PoR install folder (read-only)")
    ap.add_argument("-o", "--out", required=True, help="output folder (outside the install)")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="probe files that do not match the pinned size/SHA-256 (not retail evidence)")
    args = ap.parse_args(argv)
    try:
        out = validate_output_dir(Path(args.install), Path(args.out))
        doc, code = probe(Path(args.install), out, allow_unpinned=args.allow_unpinned)
    except PorSourceError as exc:
        print("por_ecl_target_probe: error: %s" % exc, file=sys.stderr)
        return 2
    v = doc["verdict"]
    print("wrote %s and %s (static-probe-only, playable=false; clean identification: %s; "
          "promising conditional: %s; runtime target resolved: false; diagnostics %d)"
          % (out / "por_ecl_target_probe.json", out / "por_ecl_target_probe_report.md",
             str(v["clean_code_identification"]).lower(),
             ", ".join(v["promising_conditional_candidates"]) or "none",
             len(doc["diagnostics"])))
    return code


if __name__ == "__main__":
    sys.exit(main())
