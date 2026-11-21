#!/usr/bin/env python3
"""Pool of Radiance: WALLDEF layout candidate, GAME.OVR group 29, target 0x05FD.

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, playable: false.

Question this probe narrows (it does not answer it): does the WALLDEF layout candidate
at GAME.OVR file 0x2EEF4 have a discoverable entry or call edge under the overlay placement
that group 29 takes at run time?

Group 29 is the overlay whose descriptor records fileofs 0x2E8F7 and codesz 0x120B. The
group-relative target of the candidate is therefore 0x2EEF4 - 0x2E8F7 = 0x05FD, and the
observed read of 0x120B bytes covers it. The probe checks the retail bytes for:

  * descriptor ownership: the VROOMM header in START.EXE whose fileofs and codesz match
    the group, and its stub run. The stub run is aligned by testing both header+0x16 (the
    alignment the existing tools/por_farcall_resolve.py scanner assumes) and header+0x17;
    a control group (fileofs 0x74D3) is scored the same way. The shared scanner
    (por_farcall_resolve.scan_all) lists group 29 only as a PARTIAL candidate (7 of 8 at +0x17,
    slot 7 malformed). That row is cross-checked field by field against this probe's own parse;
    a disagreement is a diagnostic, never a silent choice. Group 29 is not an accepted group;
  * stub edges: a stub whose proc word is 0x05FD, and the Borland prologue at that proc;
  * near edges: E8/E9 (rel16), 0F 8x (rel16) and EB/7x (rel8) sites in the group body whose
    target is 0x05FD. Each is reported as a byte-pattern hit and as a decoded hit (its start
    is reachable by tools/por_loadpieces_handler.walk from one of the group's own stubs);
  * far edges: literal 9A sites whose offset word is 0x05FD (byte-pattern, any group), and
    the stub-call necessary filter (below) applied to every 9A in GAME.OVR;
  * fixup entries: whether any entry equals 0x05FD, and which entries lie next to it;
  * indirect words: every byte-pattern occurrence of the word 0x05FD in GAME.OVR and
    START.EXE, classified by region (a word inside group 29's body would be a table entry
    candidate).

Relocation. A far call's segment word is link-time and is fixed up by the loader, so its
runtime value is the link-time value plus a load-time delta that this probe does NOT know.
Offsets are not relocated. The probe therefore uses only delta-free tests:
  - a call to a resident stub at image offset S (file offset S + header) must have
    offset == S (mod 16), because seg*16 + off = base*16 + S for any seg and any base;
  - the segment word of such a call is observed in the handler's calls to be listed in the
    containing group's fixup table (docs/por-farcall-resolve.md item 8). This is a filter
    taken from that observation, not a proof.
Nothing here predicts a segment value.

Runtime-quoted evidence (one DOSBox-X run, docs/por-geo-run-capture-2026-11-17.md) is kept in
its own section and labelled. Its segment 0x33E7 is a runtime value, not a retail byte, and
the probe uses it only to print a predicted runtime CS:IP that the run did not observe.

Outputs keep ``mappings: []``, ``playable: false`` and ``events_emitted: 0``. No emulator
is launched, no input is sent, and the install is never written.

Usage
  python tools/por_wall_group29_target_probe.py --install "PATH/TO/POOLRAD" \
      -o data/work/por-wall-group29-target-probe/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_wall_group29_target_probe.json          schema openua.por-wall-group29-target-probe
  por_wall_group29_target_probe_report.md     the readable summary

Exit codes
  0  every pin matched, the install was unchanged, and every check ran with no diagnostic
  1  output written with a diagnostic (for example a stub failed its structural check, or
     a pin did not match under --allow-unpinned)
  2  named refusal: missing install files, unsafe output location, a file not matching its
     pin without --allow-unpinned, or the install changed during the run
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Optional

TOOLS_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS_DIR))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_farcall_resolve as fc  # noqa: E402
import por_loadpieces_handler as lh  # noqa: E402

SCHEMA = "openua.por-wall-group29-target-probe"
SCHEMA_VERSION = 2                   # v2: scanner row is the shared scan_all row (partial, not accepted)
STATUS = "static-probe-only"
TOOL = "tools/por_wall_group29_target_probe.py"
OVR_NAME = fc.OVR_NAME
EXE_NAME = fc.EXE_NAME
PINNED = fc.PINNED

GROUP = {"descriptor": 29, "fileofs": 0x2E8F7, "codesz": 0x120B}
CONTROL_FILEOFS = 0x74D3            # an accepted group (25 of 25 prologues), used as a control
TARGET_REL = 0x05FD                  # group-relative candidate target
TARGET_FILE = GROUP["fileofs"] + TARGET_REL    # 0x2EEF4, the WALLDEF layout owner candidate
WALLDEF_LITERAL = 0x2F6AB            # Pascal "WALLDEF" length byte, GAME.OVR (render probe)
DESC_MAGIC = b"\xcd\x3f\x00\x00"
STUB_OPCODE = b"\xcd\x3f"
STUB_LEN = 5
HEADER_LEN = 14                      # magic(4) fileofs(4) codesz(2) fixupsz(2) jmpcnt(2)
STUB_DELTAS = (0x16, 0x17)           # candidate header-to-stub distances
PROLOGUES = fc.PROLOGUES
MAX_WALK = lh.MAX_WALK
IMAGE_BASE = 0x200                   # MZ header size of START.EXE (cparhdr 32), see por_farcall_resolve

# Runtime-quoted evidence. Kept apart from every retail byte. Not re-observed here.
RUNTIME_QUOTED = {
    "source": "docs/por-geo-run-capture-2026-11-17.md (one DOSBox-X debugger run)",
    "evidence_class": "runtime-quoted-not-retail",
    "seek_quoted": 0x2E8F7,
    "read_count_quoted": 0x120B,
    "load_segment_quoted": 0x33E7,
    "buffer_offset_quoted": 0x0000,
    "dump_matches_retail_at_seek": True,
    "owner_quoted_cs_ip": "33E7:0E08",
    "owner_stop_observed": False,
    "target_stop_observed": False,
}

DIAG_NOT_ALL_STUBS_WELL_FORMED = "descriptor-stub-run-not-fully-well-formed"
DIAG_PIN = "pin-mismatch"
DIAG_SHARED_ABSENT = "shared-scanner-row-absent"            # scan_all lists no row at this fileofs
DIAG_SHARED_AMBIGUOUS = "shared-scanner-row-ambiguous"      # scan_all lists more than one row
DIAG_SHARED_MISMATCH = "shared-scanner-row-disagrees-with-probe-parse"

UNRESOLVED = [
    {"edge": "caller -> stub 5 (group 29, START file 0x3E07, proc 0x05FD)",
     "status": "unresolved",
     "reason": "No decoded near call into group-relative 0x05FD and no far literal that names "
               "the stub's image address was found. The far-call segment word of a stub call is "
               "loader-fixed and its delta is unknown, so the census of far literals is a "
               "necessary-condition filter only."},
    {"edge": "resident segment / fixup delta",
     "status": "unknown",
     "reason": "The value a far call's segment word takes at run time (the resident image "
               "segment plus the loader's delta) is not established. No segment value is "
               "predicted."},
    {"edge": "proc 0x0E08 (stub 6) and proc 0x10C7 (stub 7)",
     "status": "not-probed-here",
     "reason": "Stub 6 names the WALLDEF wrapper (0x2F6FF, not a GEO loader), which the runtime breakpoint targeted (33E7:0E08). Its "
               "callers and stub 7's trailer byte 0x27 are outside this probe."},
    {"edge": "runtime entry at 33E7:05FD",
     "status": "not-observed",
     "reason": "The one recorded run stopped at the title phase after the overlay sequence. No "
               "input route was verified, so no stop at the target was seen."},
]

MISSING_EVIDENCE = [
    "A decoded caller in retail bytes: an E8/E9/0F 8x/EB/7x site in group 29 whose target is "
    "group-relative 0x05FD, or a 9A site whose seg:off reaches stub 5 once the loader's segment "
    "delta is known. Neither exists in the pinned bytes as far as this probe can decode.",
    "The loader's resident segment for the START image in the run that loads group 29, so that "
    "the 9A seg words listed in the fixup tables can be given run-time values.",
    "A runtime stop at 33E7:05FD (under the observed buffer-0 placement) with the entry bytes "
    "55 89 E5 83 EC 18 and the caller's return CS:IP from the stack. Needs an in-game route "
    "that reaches the WALLDEF code path, which the recorded run did not have.",
    "The dispatch that selects the WALLDEF load (which opcode or ECL call requests it). Not "
    "identified in the handler or the dispatch map used here.",
    "The meaning of the stub trailer byte (0x00 in every accepted stub; 0x27 in stub 7 of group "
    "29). Until that is known, stub 7 cannot be assigned to group 29 with certainty.",
]


class ProbeError(PorSourceError):
    """A named refusal (exit 2)."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _u16(data: bytes, p: int) -> int:
    return struct.unpack_from("<H", data, p)[0]


def _s16(data: bytes, p: int) -> int:
    return struct.unpack_from("<h", data, p)[0]


# --------------------------------------------------------------------------
# Descriptor ownership and stub-run alignment (pure functions, synthetic-testable)
# --------------------------------------------------------------------------

def find_descriptors(start: bytes, fileofs: int, codesz: int) -> list[dict]:
    """VROOMM headers (CD 3F 00 00) whose fileofs and codesz equal the given group."""
    out = []
    for p in range(len(start) - HEADER_LEN + 1):
        if start[p:p + 4] != DESC_MAGIC:
            continue
        fo, cs, fxs, jc = struct.unpack_from("<IHHH", start, p + 4)
        if fo == fileofs and cs == codesz:
            out.append({"header_offset": p, "fixupsz": fxs, "jmpcnt": jc})
    return out


def stub_run(start: bytes, header: int, delta: int, count: int) -> list[dict]:
    """The ``count`` stubs at ``header + delta``, five bytes each, with their structural check.

    A stub is well formed when it is ``CD 3F <word> 00``. The trailing byte is recorded and
    not interpreted; every stub of the groups the existing scanner accepts has 0x00 there."""
    base = header + delta
    stubs = []
    for k in range(count):
        p = base + STUB_LEN * k
        b = start[p:p + STUB_LEN]
        if len(b) < STUB_LEN:
            stubs.append({"index": k, "file_off": p, "bytes": b.hex(" "), "proc": None,
                          "trailer": None, "well_formed": False})
            continue
        stubs.append({
            "index": k,
            "file_off": p,
            "bytes": b.hex(" "),
            "proc": _u16(start, p + 2),
            "trailer": b[4],
            "well_formed": b[:2] == STUB_OPCODE and b[4] == 0,
        })
    return stubs


def choose_alignment(start: bytes, header: int, count: int) -> dict:
    """Score each candidate header-to-stub distance by how many stubs are well formed."""
    runs = {d: stub_run(start, header, d, count) for d in STUB_DELTAS}
    scores = {d: sum(1 for s in runs[d] if s["well_formed"]) for d in STUB_DELTAS}
    best = max(STUB_DELTAS, key=lambda d: (scores[d], -d))
    return {
        "candidates": {"0x%02X" % d: {"well_formed": scores[d], "of": count} for d in STUB_DELTAS},
        "chosen_delta": best,
        "chosen_delta_hex": "0x%02X" % best,
        "stubs": runs[best],
        "fully_well_formed": scores[best] == count,
    }


SHARED_LISTS = ("groups", "partial_groups")     # accepted first; partial is never promoted


def shared_row_check(scan: dict, fo: int, cs: int, hdr: int, delta: int, fxs: int,
                     stubs: list[dict]) -> tuple[dict, list[dict]]:
    """Cross-check the shared scanner's row at fileofs ``fo`` against this probe's own parse.

    ``scan`` is the output of por_farcall_resolve.scan_all. The shared row's header offset,
    stub delta, stub count, codesz, fixupsz, proc words, per-slot validity and valid count are
    compared with the values this probe read itself. The summary keeps the shared list name, so
    a partial row stays "partial" and is never reported as accepted. On any field that differs,
    or when the row is absent or ambiguous, a diagnostic is returned and no side is chosen."""
    rows = [(name, g) for name in SHARED_LISTS for g in scan[name] if g["fileofs"] == fo]
    if not rows:
        return ({"list": "absent", "scanner_accepted": False, "proven": False},
                [{"code": DIAG_SHARED_ABSENT, "detail": "scan_all lists no row at fileofs 0x%05X" % fo}])
    if len(rows) > 1:
        return ({"list": "ambiguous", "scanner_accepted": False, "proven": False},
                [{"code": DIAG_SHARED_AMBIGUOUS, "count": len(rows)}])
    name, g = rows[0]
    probe_valid = [s["well_formed"] for s in stubs]
    want = {
        "header_offset": hdr,
        "stub_delta": delta,
        "stub_count": len(stubs),
        "codesz": cs,
        "fixupsz": fxs,
        "procs": [s["proc"] for s in stubs],
        "stub_valid": probe_valid,
        "valid_stub_count": sum(probe_valid),
    }
    mismatches = [{"field": k, "shared": g.get(k), "probe": v}
                  for k, v in want.items() if g.get(k) != v]
    summary = {
        "list": name,
        "status": g["status"],
        "scanner_accepted": name == "groups",
        "proven": False,
        "header_offset": "0x%05X" % hdr,
        "stub_delta": "0x%02X" % delta,
        "stub_count": len(stubs),
        "valid": "%d of %d" % (sum(probe_valid), len(stubs)),
        "malformed_slots": [s["index"] for s in stubs if not s["well_formed"]],
        "agrees_with_probe_parse": not mismatches,
    }
    diags = []
    if mismatches:
        diags.append({"code": DIAG_SHARED_MISMATCH, "fields": mismatches})
    return summary, diags


def prologue_at(ovr: bytes, fileofs: int, codesz: int, proc: int) -> dict:
    f = fileofs + proc
    b = ovr[f:f + 3]
    inside = proc < codesz
    return {
        "proc": "0x%04X" % proc,
        "file_off": "0x%05X" % f,
        "bytes": b.hex(" "),
        "inside_codesz": inside,
        "prologue": inside and b in PROLOGUES,
    }


def stub_edges(stubs: list[dict], target_rel: int) -> list[dict]:
    """Stubs of this group whose proc word is the target. Structural status is carried along."""
    return [dict(s) for s in stubs if s["proc"] == target_rel]


# --------------------------------------------------------------------------
# Decoded reachability (walks from this group's own stubs)
# --------------------------------------------------------------------------

def reachable_starts(ovr: bytes, entries: list[int]) -> set[int]:
    starts: set[int] = set()
    for e in entries:
        if not (0 <= e < len(ovr)):
            continue
        w = lh.walk(ovr, e)
        for item in w["listing"]:
            starts.add(item["at"])
    return starts


# --------------------------------------------------------------------------
# Near edges
# --------------------------------------------------------------------------

def near_byte_hits(ovr: bytes, fileofs: int, codesz: int, target_rel: int) -> list[dict]:
    """Byte-pattern branch sites in the group body whose target is the group-relative target.
    Not boundary checked. Covers E8/E9 (rel16), 0F 80..8F (rel16) and EB/70..7F (rel8)."""
    end = fileofs + codesz
    hits = []
    for p in range(fileofs, end - 1):
        op = ovr[p]
        if op in (0xE8, 0xE9) and p + 3 <= end:
            n, rel, kind = 3, _s16(ovr, p + 1), ("call" if op == 0xE8 else "jmp")
        elif op == 0x0F and p + 4 <= end and 0x80 <= ovr[p + 1] <= 0x8F:
            n, rel, kind = 4, _s16(ovr, p + 2), "jcc"
        elif (op == 0xEB or 0x70 <= op <= 0x7F) and p + 2 <= end:
            n, rel, kind = 2, struct.unpack_from("<b", ovr, p + 1)[0], "jcc8" if op != 0xEB else "jmp8"
        else:
            continue
        tgt = (p - fileofs + n + rel) & 0xFFFF
        if tgt == target_rel:
            hits.append({"site_group_rel": "0x%04X" % (p - fileofs), "site_file": "0x%05X" % p,
                         "kind": kind, "target_group_rel": "0x%04X" % tgt})
    return hits


def near_decoded_hits(ovr: bytes, reachable: set[int], target_file: int) -> list[dict]:
    hits = []
    for at in sorted(reachable):
        try:
            ins = lh.decode(ovr, at)
        except lh.DecodeError:
            continue
        if ins.flow in ("call", "jmp", "jcc") and ins.target == target_file:
            hits.append({"site_file": "0x%05X" % at, "flow": ins.flow,
                         "text": ins.text()})
    return hits


# --------------------------------------------------------------------------
# Far edges
# --------------------------------------------------------------------------

def containing_group(groups: list[dict], p: int) -> Optional[dict]:
    for g in groups:
        if g["fileofs"] <= p < g["fileofs"] + g["codesz"]:
            return g
    return None


def far_offset_hits(ovr: bytes, target_rel: int) -> list[dict]:
    """Byte-pattern 9A sites whose offset word equals the target. Not boundary checked."""
    out = []
    for p in range(len(ovr) - 4):
        if ovr[p] == 0x9A and _u16(ovr, p + 1) == target_rel:
            out.append({"site_file": "0x%05X" % p, "seg": "0x%04X" % _u16(ovr, p + 3)})
    return out


def stub_call_candidates(ovr: bytes, groups: list[dict], stub_file: int, image_base: int) -> dict:
    """Necessary-condition census for a call to a resident stub at file offset ``stub_file``.

    ``image_base`` is the file offset of the resident image (the MZ header size, 0x200 here).
    Stages (counts reported in order):
      byte_9a_total       every 0x9A byte in GAME.OVR
      in_known_group      inside a group from the scanner or group 29 (fileofs/codesz)
      fixup_listed        the seg word's group-relative location is in that group's fixup table
      mod16_match         offset == stub image offset (mod 16); delta-free for any segment base
      decoded_reachable   the site is a decoded instruction start reachable from its group's stubs
    Only the decoded candidates are listed. ``zero_skew_hits_stub`` is reported for information
    only: it assumes seg*16 + off is the resident address, which is the model
    por_farcall_resolve found to fit 2 of 11 calls."""
    stub_image = stub_file - image_base
    want_mod16 = stub_image % 16
    counts = {"byte_9a_total": 0, "in_known_group": 0, "fixup_listed": 0,
              "mod16_match": 0, "decoded_reachable": 0}
    cands: list[dict] = []
    walk_cache: dict[int, set[int]] = {}
    fixup_cache: dict[int, set[int]] = {}
    for p in range(len(ovr) - 4):
        if ovr[p] != 0x9A:
            continue
        counts["byte_9a_total"] += 1
        g = containing_group(groups, p)
        if g is None:
            continue
        counts["in_known_group"] += 1
        key = g["fileofs"]
        if key not in fixup_cache:
            base = g["fileofs"] + g["codesz"]
            n = g["fixupsz"] // 2
            fixup_cache[key] = (set(struct.unpack_from("<%dH" % n, ovr, base))
                                if n and base + 2 * n <= len(ovr) else set())
        seg_loc = (p + 3) - g["fileofs"]
        if seg_loc not in fixup_cache[key]:
            continue
        counts["fixup_listed"] += 1
        off = _u16(ovr, p + 1)
        if off % 16 != want_mod16:
            continue
        counts["mod16_match"] += 1
        if key not in walk_cache:
            walk_cache[key] = reachable_starts(ovr, [g["fileofs"] + pr for pr in g["procs"]])
        if p not in walk_cache[key]:
            continue
        counts["decoded_reachable"] += 1
        seg = _u16(ovr, p + 3)
        cands.append({
            "site_file": "0x%05X" % p,
            "group_fileofs": "0x%05X" % g["fileofs"],
            "site_group_rel": "0x%04X" % (p - g["fileofs"]),
            "seg_word": "0x%04X" % seg,
            "offset_word": "0x%04X" % off,
            "zero_skew_linear": "0x%05X" % (seg * 16 + off),
            "zero_skew_hits_stub": (seg * 16 + off) == stub_image,
        })
    grouped: dict[str, int] = {}
    for c in cands:
        key = "%s:%s" % (c["seg_word"], c["offset_word"])
        grouped[key] = grouped.get(key, 0) + 1
    return {"stage_counts": counts, "candidates": cands,
            "candidates_by_seg_off": {k: grouped[k] for k in sorted(grouped)},
            "necessary_condition": "offset == stub image offset (mod 16); seg word fixup-listed",
            "delta_free": True}


# --------------------------------------------------------------------------
# Fixup entries and indirect words
# --------------------------------------------------------------------------

def decode_class(ovr: bytes, reachable: set[int], p: int) -> str:
    """Boundary class of a byte-pattern word at ``p`` against the decoded reachable starts.

    decoded-start: ``p`` begins a reachable instruction. inside-decoded-insn: ``p`` lies inside
    a reachable instruction that starts earlier (an operand or immediate, not a table entry).
    not-decoded: no reachable instruction covers ``p``; the bytes are unknown to this probe."""
    if p in reachable:
        return "decoded-start"
    for s0 in reachable:
        if s0 < p:
            try:
                ins = lh.decode(ovr, s0)
            except lh.DecodeError:
                continue
            if s0 <= p < ins.end:
                return "inside-decoded-insn"
    return "not-decoded"


def fixup_entries(ovr: bytes, fileofs: int, codesz: int, fixupsz: int) -> list[int]:
    base = fileofs + codesz
    n = fixupsz // 2
    if base + 2 * n > len(ovr) or n == 0:
        return []
    return list(struct.unpack_from("<%dH" % n, ovr, base))


def fixup_neighbours(entries: list[int], target_rel: int, radius: int = 4) -> list[dict]:
    return [{"entry_group_rel": "0x%04X" % e, "delta_to_target": e - target_rel}
            for e in entries if abs(e - target_rel) <= radius]


def word_occurrences(data: bytes, value: int) -> list[int]:
    pat = struct.pack("<H", value)
    return [m.start() for m in re.finditer(re.escape(pat), data)]


def classify_word(p: int, groups: list[dict], start_run: Optional[tuple[int, int]],
                  in_start: bool) -> dict:
    if in_start:
        if start_run and start_run[0] <= p < start_run[1]:
            return {"region": "START stub run of group 29", "in_group": None}
        return {"region": "START outside group 29 stub run", "in_group": None}
    g = containing_group(groups, p)
    if g is None:
        return {"region": "GAME.OVR outside every known group", "in_group": None}
    return {"region": "GAME.OVR group body", "in_group": g["fileofs"]}


# --------------------------------------------------------------------------
# Probe
# --------------------------------------------------------------------------

def load_pinned(install: Path, allow_unpinned: bool) -> tuple[bytes, bytes, dict]:
    ovr_path = fc.find_file(install, OVR_NAME)
    exe_path = fc.find_file(install, EXE_NAME)
    ovr = ovr_path.read_bytes()
    start = exe_path.read_bytes()
    pins = {}
    for name, data in ((OVR_NAME, ovr), (EXE_NAME, start)):
        size, sha = PINNED[name]
        ok = len(data) == size and _sha(data) == sha
        pins[name] = {"size": len(data), "sha256": _sha(data), "pin_match": ok}
        if not ok and not allow_unpinned:
            raise ProbeError("%s does not match its pinned size and SHA-256 (use --allow-unpinned "
                             "to probe it anyway; the output will not be retail evidence)" % name)
    return ovr, start, pins


def analyse(ovr: bytes, start: bytes, group: dict = GROUP, target_rel: int = TARGET_REL,
            image_base: int = IMAGE_BASE) -> dict:
    """All structural checks on bytes in memory. Pure; the synthetic tests call it directly.

    ``group`` and ``target_rel`` default to the retail group 29 and 0x05FD. Only the retail
    run uses the defaults."""
    diagnostics: list[dict] = []
    fo, cs = group["fileofs"], group["codesz"]
    target_file = fo + target_rel

    headers = find_descriptors(start, fo, cs)
    desc = {"headers": headers, "unique": len(headers) == 1}
    if len(headers) != 1:
        diagnostics.append({"code": "descriptor-not-unique", "count": len(headers)})
        return {"descriptor": desc, "diagnostics": diagnostics}
    hdr = headers[0]["header_offset"]
    jmpcnt = headers[0]["jmpcnt"]
    align = choose_alignment(start, hdr, jmpcnt)
    desc.update({
        "header_offset": "0x%05X" % hdr,
        "fileofs": "0x%05X" % fo,
        "codesz": "0x%04X" % cs,
        "fixupsz": "0x%04X" % headers[0]["fixupsz"],
        "jmpcnt": jmpcnt,
        "stub_run_start_candidates": align["candidates"],
        "chosen_delta": align["chosen_delta_hex"],
        "fully_well_formed": align["fully_well_formed"],
    })
    if not align["fully_well_formed"]:
        bad = [s for s in align["stubs"] if not s["well_formed"]]
        diagnostics.append({"code": DIAG_NOT_ALL_STUBS_WELL_FORMED,
                            "stubs": [{"index": s["index"], "bytes": s["bytes"]} for s in bad]})

    # Control: the same scoring on an accepted group (fileofs 0x74D3) must pick +0x16, 25/25.
    ctl_hdr = find_descriptors(start, CONTROL_FILEOFS, 0x221A)
    control = None
    if len(ctl_hdr) == 1:
        ca = choose_alignment(start, ctl_hdr[0]["header_offset"], ctl_hdr[0]["jmpcnt"])
        control = {"fileofs": "0x%05X" % CONTROL_FILEOFS, "chosen_delta": ca["chosen_delta_hex"],
                   "well_formed": "%d of %d" % (sum(1 for s in ca["stubs"] if s["well_formed"]),
                                                ctl_hdr[0]["jmpcnt"])}

    stubs = align["stubs"]
    scan = fc.scan_all(start, ovr)
    groups = scan["groups"]                  # accepted rows only; group 29 is not among them
    scanner_29, scan_diags = shared_row_check(scan, fo, cs, hdr, align["chosen_delta"],
                                              headers[0]["fixupsz"], stubs)
    diagnostics.extend(scan_diags)
    # Group 29 as a scanner group, for containment and walks. Only WELL-FORMED stubs are entries:
    # a malformed slot (stub 7, trailer 0x27) is never a stub.
    g29 = {"fileofs": fo, "codesz": cs, "fixupsz": headers[0]["fixupsz"],
           "procs": [s["proc"] for s in stubs if s["well_formed"]],
           "stub_start": hdr + align["chosen_delta"], "stub_count": jmpcnt}
    all_groups = [g for g in groups if g["fileofs"] != fo] + [g29]

    stub_hits = stub_edges(stubs, target_rel)
    stub_out = []
    for s in stub_hits:
        pr = prologue_at(ovr, fo, cs, s["proc"])
        stub_out.append({"index": s["index"], "file_off": "0x%05X" % s["file_off"],
                         "bytes": s["bytes"], "well_formed": s["well_formed"],
                         "prologue": pr["prologue"], "target_check": pr})
    pairs = [(s, prologue_at(ovr, fo, cs, s["proc"])) for s in stubs if s["proc"] is not None]
    prologues = [dict(pr, stub_valid=s["well_formed"]) for s, pr in pairs]
    valid_pro = [pr for s, pr in pairs if s["well_formed"]]
    target_stub_ok = any(s["well_formed"] and s["prologue"] for s in stub_out)

    # Reachability from the group's own stubs (in file-offset space).
    entries = [fo + s["proc"] for s in stubs if s["well_formed"]]
    reach = reachable_starts(ovr, entries)

    near_b = near_byte_hits(ovr, fo, cs, target_rel)
    near_d = near_decoded_hits(ovr, reach, target_file)
    far_b = far_offset_hits(ovr, target_rel)
    usable = [s for s in stub_hits if s["well_formed"]]
    if usable:
        far_cands = stub_call_candidates(ovr, all_groups, usable[0]["file_off"], image_base)
    else:
        far_cands = {"stage_counts": None, "candidates": [], "delta_free": True,
                     "necessary_condition": "not computed: no well-formed target stub"}

    fx = fixup_entries(ovr, fo, cs, headers[0]["fixupsz"])
    fixup = {"entries": len(fx), "equal_to_target": target_rel in fx,
             "neighbours": fixup_neighbours(fx, target_rel)}

    words_ovr = [classify_word(p, all_groups, None, False)
                 | {"file_off": "0x%05X" % p, "context": ovr[p - 3:p + 4].hex(" ")}
                 for p in word_occurrences(ovr, target_rel)]
    for w in words_ovr:
        if w["in_group"] == fo:
            w["decode"] = decode_class(ovr, reach, int(w["file_off"], 16))
    run_range = (hdr + align["chosen_delta"], hdr + align["chosen_delta"] + STUB_LEN * jmpcnt)
    words_start = [classify_word(p, all_groups, run_range, True)
                   | {"file_off": "0x%05X" % p, "context": start[p - 3:p + 4].hex(" ")}
                   for p in word_occurrences(start, target_rel)]
    group_body_words = [w for w in words_ovr if w["in_group"] == fo]
    table_candidates = [w for w in group_body_words if w["decode"] != "inside-decoded-insn"]

    # Byte-pattern CD 3F FD 05 in START: stub-shaped occurrences of the target.
    stub_shape = [{"file_off": "0x%05X" % m.start()}
                  for m in re.finditer(re.escape(STUB_OPCODE + struct.pack("<H", target_rel)), start)]

    other_targets = {}
    for label, rel in (("layout_owner_0x0E08", 0x0E08), ("wall_target_0x05FD", target_rel)):
        hits = [s for s in stubs if s["proc"] == rel]
        other_targets[label] = [{"index": s["index"], "well_formed": s["well_formed"],
                                 "prologue": prologue_at(ovr, fo, cs, rel)["prologue"]} for s in hits]
    site_hits = len(near_d) + len(far_b)
    survivors = len(far_cands["candidates"])
    if not stub_out:
        status = "no-stub-entry"
    elif not target_stub_ok:
        status = "stub-entry-not-structurally-consistent"
    elif site_hits:
        status = ("stub-entry-candidate; caller-site candidates present (%d), path not confirmed"
                  % site_hits)
    else:
        status = ("stub-entry-candidate; no caller established (%d delta-free necessary-condition "
                  "survivors, unconfirmed)" % survivors)

    return {
        "descriptor": desc,
        "control": control,
        "scanner_group_29": scanner_29,
        "stub_run": [{"index": s["index"], "file_off": "0x%05X" % s["file_off"], "bytes": s["bytes"],
                      "proc": "0x%04X" % s["proc"], "trailer": "0x%02X" % s["trailer"],
                      "well_formed": s["well_formed"]} for s in stubs],
        "prologues": prologues,
        "prologue_hits": "%d of %d" % (sum(1 for p in valid_pro if p["prologue"]), len(valid_pro)),
        "prologue_scope": "well-formed stubs only; a malformed slot's proc is listed with stub_valid false",
        "target_stub_edges": stub_out,
        "near": {
            "byte_pattern_hits": near_b,
            "decoded_hits": near_d,
            "decoded_reachable_sites": len(reach),
        },
        "far": {
            "offset_equal_byte_hits": far_b,
            "offset_equal_decoded_hits": [h for h in far_b if int(h["site_file"], 16) in reach],
            "stub_call_candidates": far_cands,
        },
        "fixups": fixup,
        "indirect_words": {
            "game_ovr": words_ovr,
            "start": words_start,
            "group_body_hits": len(group_body_words),
            "group_body_table_candidates": len(table_candidates),
            "stub_shaped_start_hits": stub_shape,
        },
        "target": {"group_rel": "0x%04X" % target_rel, "file_off": "0x%05X" % target_file},
        "stub_edges_by_proc": other_targets,
        "status": status,
        "structural_target_ok": target_stub_ok,
        "diagnostics": diagnostics,
    }


def probe(install: Path, out: Path, allow_unpinned: bool = False, group: dict = GROUP,
          target_rel: int = TARGET_REL, image_base: int = IMAGE_BASE) -> tuple[dict, int]:
    if not install.is_dir():
        raise ProbeError("install folder not found")
    out_dir = validate_output_dir(install, out)
    ovr, start, pins = load_pinned(install, allow_unpinned)
    before = {n: _sha(d) for n, d in ((OVR_NAME, ovr), (EXE_NAME, start))}
    result = analyse(ovr, start, group=group, target_rel=target_rel, image_base=image_base)
    after_ovr = fc.find_file(install, OVR_NAME).read_bytes()
    after_exe = fc.find_file(install, EXE_NAME).read_bytes()
    after = {OVR_NAME: _sha(after_ovr), EXE_NAME: _sha(after_exe)}
    if after != before:
        raise ProbeError("the install changed during the run; output refused")
    diagnostics = list(result.pop("diagnostics"))
    if not all(v["pin_match"] for v in pins.values()):
        diagnostics.append({"code": DIAG_PIN, "detail": "not retail evidence"})
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "mappings": [],
        "events_emitted": 0,
        "retail_evidence": all(v["pin_match"] for v in pins.values()),
        "source": {
            "pins": pins,
            "all_pins_match": all(v["pin_match"] for v in pins.values()),
            "unchanged_during_run": after == before,
            "sha256": before,
        },
        "group": {"descriptor": group.get("descriptor"), "fileofs": "0x%05X" % group["fileofs"],
                  "codesz": "0x%04X" % group["codesz"]},
        "relocation": {
            "offsets_relocated": False,
            "segment_words": "link-time values, fixed up by the loader; delta unknown; never predicted",
            "delta_free_tests_only": True,
        },
        "runtime_quoted": dict(
            RUNTIME_QUOTED,
            owner_group_rel_if_buffer_zero="0x%04X" % 0x0E08,
            owner_file_if_buffer_zero="0x%05X" % (group["fileofs"] + 0x0E08),
            owner_file_matches_capture_doc=(group["fileofs"] + 0x0E08 == 0x2F6FF),
            predicted_cs_ip_if_buffer_zero="33E7:%04X" % target_rel,
            predicted_is_observed=False),
        # Kept apart: the observed group-29 LOAD (a runtime quote) and the PREDICTED placement of
        # the target code inside it. The load was seen; the target's placement was not.
        "placement": {
            "observed_load": {
                "evidence_class": "runtime-quoted-not-retail",
                "seek": "0x%05X" % RUNTIME_QUOTED["seek_quoted"],
                "read_count": "0x%04X" % RUNTIME_QUOTED["read_count_quoted"],
                "load_segment": "0x%04X" % RUNTIME_QUOTED["load_segment_quoted"],
                "observed": True,
            },
            "predicted_target_placement": {
                "basis": "buffer-zero placement held for the whole group (assumed, not observed)",
                "group_rel": "0x%04X" % target_rel,
                "cs_ip": "33E7:%04X" % target_rel,
                "observed": False,
            },
        },
        "unresolved_edges": UNRESOLVED,
        "missing_evidence": MISSING_EVIDENCE,
        "call_path_established": False,
        "diagnostics": diagnostics,
        **result,
    }
    write_outputs(doc, out_dir)
    if doc["diagnostics"] or not doc["source"]["all_pins_match"]:
        return doc, 1
    return doc, 0


def render_report(doc: dict) -> str:
    d = doc["descriptor"]
    lines = [
        "# Pool of Radiance: WALLDEF layout candidate, group 29 target 0x05FD",
        "",
        "Status: %s. `playable: false`. `mappings: []`. `events_emitted: 0`." % doc["status"],
        "Retail evidence: %s. Call path established: %s." % (doc["retail_evidence"], doc["call_path_established"]),
        "",
        "## Verdict",
        "",
        "- Status: %s" % doc["status"],
        "- Target: group-relative %s = file %s" % (doc["target"]["group_rel"], doc["target"]["file_off"]),
        "- Descriptor unique: %s; chosen stub delta %s; fully well formed: %s"
        % (d.get("unique"), d.get("chosen_delta"), d.get("fully_well_formed")),
        "- Structural target stub ok: %s" % doc["structural_target_ok"],
        "- Shared scanner row for group 29: %s, %s (%s); accepted: %s; proven: %s"
        % (doc["scanner_group_29"]["list"], doc["scanner_group_29"].get("status"),
           doc["scanner_group_29"].get("valid"), doc["scanner_group_29"].get("scanner_accepted"),
           doc["scanner_group_29"].get("proven")),
        "- Near hits (byte / decoded): %d / %d" % (len(doc["near"]["byte_pattern_hits"]), len(doc["near"]["decoded_hits"])),
        "- Far offset hits (byte): %d" % len(doc["far"]["offset_equal_byte_hits"]),
        "- Necessary-condition far survivors (decoded, unconfirmed): %d"
        % len(doc["far"]["stub_call_candidates"]["candidates"]),
        "- Fixup equal to target: %s" % doc["fixups"]["equal_to_target"],
        "- Indirect words in group body: %d" % doc["indirect_words"]["group_body_hits"],
        "",
        "## Diagnostics",
        "",
    ]
    for dg in doc["diagnostics"] or [{"code": "none"}]:
        lines.append("- `%s`" % dg.get("code"))
    lines += ["", "## Unresolved edges", ""]
    for u in doc["unresolved_edges"]:
        lines.append("- %s: %s. %s" % (u["edge"], u["status"], u["reason"]))
    lines += ["", "## Missing evidence", ""]
    for m in doc["missing_evidence"]:
        lines.append("- %s" % m)
    lines.append("")
    return "\n".join(lines)


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_wall_group29_target_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "por_wall_group29_target_probe_report.md").write_text(
        render_report(doc), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--install", required=True, help="folder holding GAME.OVR and START.EXE")
    ap.add_argument("-o", "--out", required=True, help="output folder (under data/ in the repo)")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="probe files that do not match their pin; output is not retail evidence")
    args = ap.parse_args(argv)
    try:
        _doc, code = probe(Path(args.install), Path(args.out), args.allow_unpinned)
    except PorSourceError as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 2
    print("status: %s" % _doc["status"])
    return code


if __name__ == "__main__":
    sys.exit(main())
