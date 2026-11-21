#!/usr/bin/env python3
"""Pool of Radiance: static probe for the WALLDEF -> 8X8D render path.

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, playable: false, mappings: [].

Question this probe narrows (it does not answer it): do the pinned retail DOS
bytes establish the path from a WALLDEF record byte (or wall slot) through
dungeon rendering to an 8X8D DAX tile index, including any set/bank
relocation?

What it measures, from the retail bytes only:

  * pinned hashes of GAME.OVR and START.EXE, and of the WALLDEF1..8 and
    8X8D1..8 archives, taken before and after the run (source immutability);
  * the TOC of each WALLDEF and 8X8D archive (tools/por_map.parse_dax), with
    each WALLDEF block's raw size checked against the 780-byte record;
  * every case-insensitive occurrence of "WALLDEF" and "8X8D" (with an optional
    trailing digit) in GAME.OVR and START.EXE, scanned at every byte offset,
    and whether each is a Turbo Pascal length-prefixed piece;
  * for each Pascal piece, a layout owner: the procedure whose first ret/retf
    ends exactly at the piece's length byte, found by a decoded walk from each
    prologue in a fixed window. The walk cap is larger than the cap used by
    por_area_evidence (MAX_WALK 800), which hides some owners;
  * the owner's decoded argument compares, return width and outgoing calls;
  * byte-pattern near calls (E8) and far-call literals (9A) that target the
    owner, reported with their decode status at the call site only;
  * pointer candidates: `mov r16,imm` (B8+r) followed by `push cs`, whose
    immediate equals the piece's offset under each pointer model that is
    stated in the output. A model that is not applicable (for example, a
    target outside the CS segment) is reported as such, not tested;
  * 780 and 156 immediates (the WALLDEF record and row sizes) at `mov r16,imm`
    sites, as stride candidates.

It binds no WALLDEF slot to an 8X8D tile, selects no set or bank, and writes no
mapping. Its output lists every edge the bytes do not settle under
`unresolved_edges`.

Usage
  python tools/por_wall_render_probe.py --install "PATH/TO/POOLRAD" \
      -o data/work/por-wall-render-probe/retail [--allow-unpinned]

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_wall_render_probe.json        schema openua.por-wall-render-probe, playable: false
  por_wall_render_probe_report.md   the readable summary

Exit codes
  0  every pin matched, every archive parsed, every scan completed
  1  output written with a diagnostic (a pin or archive did not match, or a
     decode error was met); with --allow-unpinned, the output is not retail evidence
  2  named refusal: missing or ambiguous install files, an unsafe output
     location, or a file not matching its pin without --allow-unpinned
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

import por_farcall_resolve as farcall
import por_loadpieces_handler as h
from por_convert import PorSourceError, validate_output_dir
from por_map import PorMapError, parse_dax

SCHEMA = "openua.por-wall-render-probe"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_wall_render_probe.py"

OVR_NAME = farcall.OVR_NAME
EXE_NAME = farcall.EXE_NAME

# (size, sha256) of the retail DOS files, pinned from the 2026-11-17 GOG DOS install.
# GAME.OVR and START.EXE pins are shared with por_farcall_resolve.
WALLDEF_PINS = {
    "WALLDEF1.DAX": (2147, "7a6102b9a38b2400f38d3c3d66460ab889ab7b35bc684c9ac282b80de028ec5a"),
    "WALLDEF2.DAX": (4044, "bfbd4106d6207ea22d0e5862074ddef582ae24772656b9e47251f1b00933995d"),
    "WALLDEF3.DAX": (4289, "86a8b136b0254398c03c31fdf13ebe2d23cf571d473a4f38718578f1479f661e"),
    "WALLDEF4.DAX": (4956, "e1729459c867048b25553beea4681808c958a5501291b9bf931def3463fe70ed"),
    "WALLDEF5.DAX": (2121, "26d2dbab7054fc22fb4ce44019b6e5cb0d981a05d082a4a22b085dbafd0b4802"),
    "WALLDEF6.DAX": (3492, "d1b1ebc727dca3e65d86d4ccbf7f461dca59b64cce173d51bd46f024e5121010"),
    "WALLDEF7.DAX": (3176, "cbb055cf16e516cdfc58cae66fdff21ceaa2f33adbe17321fb57c47f589238aa"),
    "WALLDEF8.DAX": (4998, "1fc950ad158ef1542f13efc1d7ace02e61ba8e49b8042850098386648285bca2"),
}
X8D_PINS = {
    "8X8D1.DAX": (9711, "cce9313f23a600200fec60b5d46cd08aa9535a6143eee5d5d768a1d4e0415021"),
    "8X8D2.DAX": (12190, "418fc6cfa448646d3f0b590b53d1c926a0b308a521260469c0d06d05a7869cf4"),
    "8X8D3.DAX": (12967, "379aea0e70fe2f74512a2845176b3fb65d2d1f883abf661e7c8a9813e319c223"),
    "8X8D4.DAX": (14343, "02dbb15f007e8609d365dcbf47b1ae850bff577569e5b844931f9312569fa032"),
    "8X8D5.DAX": (5847, "90698c59d65d38b5cd4fb80c7ec8e9ad90f7ecce087d66dc47f5cf5b56ff3a2f"),
    "8X8D6.DAX": (10285, "f24577eec17af3bbfe0ee8517391157b4b655a35082429d2618de223c2021083"),
    "8X8D7.DAX": (9820, "d8086eb6b52f8a0b04156d67d2cfc16d4aefc571aad440285a55a601236bf0a2"),
    "8X8D8.DAX": (14510, "05590e593534715f26790a82f9dbaf1ee73e29e7b71a038ee039a3d64651c4d5"),
}

WALLDEF_RECORD = 780            # 5 rows x 156 columns (one WALLDEF record)
WALLDEF_ROW = 156
PROLOGUES = (b"\x55\x89\xe5", b"\x55\x8b\xec")
PROLOGUE_WINDOW = 0x2000        # bytes searched backward from a literal's length byte
MAX_WALK = 4000                 # instructions decoded per candidate procedure
RET_FLOWS = ("ret", "retf")
NAME_RE = re.compile(rb"(?i)walldef|8x8d\d?")
DAX_TAIL = re.compile(rb"\x04\.da[xt]", re.IGNORECASE)
MOV_IMM_OPCODES = range(0xB8, 0xC0)   # mov r16, imm16 (B8+r)
PUSH_CS = 0x0E
STRIDES = {780: "walldef-record", 156: "walldef-row"}

ANSWER = "not-established"

NOT_ESTABLISHED = [
    "Which GAME.OVR or START.EXE procedure reads a WALLDEF or 8X8D archive.",
    "Which WALLDEF block, record or wall slot a dungeon cell selects.",
    "Which 8X8D block, bank or item a WALLDEF cell draws (set and bank choice).",
    "Whether any set offset or relocation is applied, and which constant it uses.",
    "How the facet rows (5 x 156 bytes) are read, drawn or indexed.",
    "The meaning of the bare '8x8d' piece: the digit is assembled at run time.",
]

UNRESOLVED_LIMITS = [
    "Layout owners are candidates: they match a procedure whose first ret/retf ends at the literal, not a reference from its body.",
    "Pointer and call matches are byte-pattern candidates. Only the site itself is decode-checked; the file's instruction boundaries are not proven.",
    "Overlay group bases are not established for the regions that hold the literals; the group-base model is a hypothesis only.",
    "A procedure that is not in a layout-unique position, or whose walk meets an unsupported opcode, has no owner and is not searched further.",
    "No runtime capture was taken: no DOSBox, GameLink, or codewheel step is used or implied.",
    "Imul immediates, shifts, table-driven multiplies and indexed addressing are not scanned for the stride constants.",
]


class ProbeError(PorSourceError):
    """A named refusal or diagnostic. The CLI prints it and exits with 2."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def resolve_folder(install: Path) -> Path:
    """The folder that holds GAME.OVR and START.EXE: the given folder, or its POOLRAD child."""
    for cand in (install, install / "POOLRAD"):
        if (cand / OVR_NAME).is_file() and (cand / EXE_NAME).is_file():
            return cand
    raise ProbeError("no %s and %s pair found in %s or its POOLRAD folder"
                     % (OVR_NAME, EXE_NAME, install))


# --------------------------------------------------------------------------
# Name literals
# --------------------------------------------------------------------------

def name_literals(data: bytes) -> dict:
    """Every case-insensitive WALLDEF / 8X8D occurrence, scanned at every offset.

    ``pascal`` is True when the byte before the match equals the match length,
    i.e. the occurrence is a Turbo Pascal length-prefixed piece. ``block_start``
    is that length byte. ``tail`` names the extension when ``\\x04.dax`` or
    ``\\x04.dat`` follows the piece directly."""
    rows = []
    for m in NAME_RE.finditer(data):
        p, end = m.start(), m.end()
        text = data[p:end].decode("ascii")
        pascal = p >= 1 and data[p - 1] == len(text)
        tail = None
        t = DAX_TAIL.match(data, end)
        if t:
            tail = t.group(0)[1:].decode("ascii").lower()
        rows.append({
            "piece_offset": p,
            "text": text,
            "pascal": pascal,
            "block_start": p - 1 if pascal else None,
            "tail_extension": tail,
            "family": "WALLDEF" if text.upper().startswith("WALLDEF") else "8X8D",
        })
    return {"scanned_bytes": len(data), "occurrences": rows}


def layout_owner(data: bytes, block_start: Optional[int]) -> dict:
    """The procedure whose first ret/retf ends exactly at ``block_start``.

    Each prologue in the window is walked with a decoded linear sweep that stops
    at its first ret/retf. A prologue whose walk meets an unsupported opcode, or
    reaches the walk cap, is counted, not ignored."""
    if block_start is None:
        return {"status": "no-block-start", "owner": None, "matches": [], "cut": {}}
    matches = []
    cut = {"walk-limit": 0, "decode-error": 0, "ret-elsewhere": 0}
    for p in range(max(0, block_start - PROLOGUE_WINDOW), block_start):
        if data[p:p + 3] not in PROLOGUES:
            continue
        insns, err = h.linear(data, p, MAX_WALK)
        if not insns:
            cut["decode-error"] += 1
            continue
        last = insns[-1]
        if last.flow in RET_FLOWS:
            if last.end == block_start:
                matches.append(p)
            else:
                cut["ret-elsewhere"] += 1
        elif err is not None:
            cut["decode-error"] += 1
        else:
            cut["walk-limit"] += 1
    if len(matches) == 1:
        status = "layout-unique"
        owner = matches[0]
    elif len(matches) > 1:
        status, owner = "ambiguous", None
    elif cut["walk-limit"] or cut["decode-error"]:
        status, owner = "no-decodable-owner", None
    else:
        status, owner = "no-layout-match", None
    return {"status": status, "owner": owner, "matches": matches, "cut": cut}


def sweep_reach(data: bytes, block_start: Optional[int]) -> dict:
    """Coverage statement: for each prologue in the window, walk decoded
    instructions WITHOUT stopping at ret/retf, and count the walks that reach
    the literal's length byte on an instruction boundary, and those that meet
    an unsupported opcode before it. Not an owner test; it shows why the
    ret-stopped owner test can differ from a plain decode of the region."""
    out = {"prologues": 0, "reach_block_start": 0, "decode_error_before_block": 0}
    if block_start is None:
        return out
    for p in range(max(0, block_start - PROLOGUE_WINDOW), block_start):
        if data[p:p + 3] not in PROLOGUES:
            continue
        out["prologues"] += 1
        insns, err = h.linear(data, p, MAX_WALK, stop_on_ret=False)
        ends = {i.end for i in insns}
        if block_start in ends:
            out["reach_block_start"] += 1
        elif err is not None:
            out["decode_error_before_block"] += 1
    return out


def owner_walk_offsets(data: bytes, owner: Optional[int]) -> set:
    """Instruction start offsets of the ret-stopped owner walk (decoded boundaries)."""
    if owner is None:
        return set()
    insns, _err = h.linear(data, owner, MAX_WALK)
    return {i.off for i in insns}


def proc_facts(data: bytes, entry: int) -> dict:
    insns, err = h.linear(data, entry, MAX_WALK)
    if not insns:
        return {"entry": entry, "status": "decode-failed", "reason": err}
    last = insns[-1]
    arg_cmps, far, near, cs_ptrs = [], 0, 0, []
    for a, b in zip(insns, insns[1:]):
        if a.name.startswith("mov ") and a.imm is not None and a.length == 3 and b.name == "push cs":
            cs_ptrs.append({"offset": a.off, "imm": a.imm})
    for ins in insns:
        if ins.name == "cmp" and ins.bp_disp is not None and ins.imm is not None:
            arg_cmps.append({"offset": ins.off, "bp_disp": ins.bp_disp, "imm": ins.imm})
        if ins.flow == "call_far":
            far += 1
        elif ins.flow == "call":
            near += 1
    return {
        "entry": entry,
        "status": "decoded" if err is None or last.flow in RET_FLOWS else "walk-incomplete",
        "instructions": len(insns),
        "ret_offset": last.off,
        "ret_flow": last.flow,
        "ret_imm": last.imm,
        "arg_compares": arg_cmps,
        "far_calls_out": far,
        "near_calls_out": near,
        "cs_pointer_operands": cs_ptrs,
    }


def near_callers(data: bytes, target: int) -> list[dict]:
    """E8 rel16 byte-pattern sites whose target is ``target``; the site is decode-checked."""
    out = []
    for i in range(len(data) - 2):
        if data[i] != 0xE8:
            continue
        rel = struct.unpack_from("<h", data, i + 1)[0]
        if i + 3 + rel != target:
            continue
        try:
            ins = h.decode(data, i)
            status = ins.flow
        except h.DecodeError as exc:
            status = "decode-error:%s" % exc.reason
        out.append({"offset": i, "site_decode": status})
    return out


def far_callers(data: bytes, target: int) -> list[dict]:
    """9A off16 seg16 literals whose offset is ``target``. The segment is not
    resolved to a file offset, so the caller is a candidate only."""
    return [{"offset": c["at"], "segment_literal": "0x%04x" % c["seg"]}
            for c in h.far_call_literal_candidates(data, target)]


def pointer_sites(data: bytes, imm_targets: dict) -> dict:
    """``mov r16,imm16`` (B8+r) followed directly by ``push cs`` whose immediate
    equals one of ``imm_targets`` (value -> label). The mov site is decoded, so
    its length and immediate are confirmed; the rest of the file is not."""
    hits = {label: [] for label in imm_targets.values()}
    for i in range(len(data) - 3):
        op = data[i]
        if op not in MOV_IMM_OPCODES or data[i + 3] != PUSH_CS:
            continue
        imm = struct.unpack_from("<H", data, i + 1)[0]
        if imm not in imm_targets:
            continue
        try:
            ins = h.decode(data, i)
        except h.DecodeError:
            continue
        if ins.length != 3 or not ins.name.startswith("mov ") or ins.imm != imm:
            continue
        hits[imm_targets[imm]].append({"offset": i, "imm": imm, "site_decode": "mov-imm16"})
    return hits


def stride_sites(data: bytes) -> list[dict]:
    """``mov r16,imm16`` with an immediate equal to a WALLDEF stride (780 or 156)."""
    out = []
    for i in range(len(data) - 2):
        if data[i] not in MOV_IMM_OPCODES:
            continue
        imm = struct.unpack_from("<H", data, i + 1)[0]
        if imm not in STRIDES:
            continue
        try:
            ins = h.decode(data, i)
        except h.DecodeError:
            continue
        if ins.length == 3 and ins.name.startswith("mov ") and ins.imm == imm:
            out.append({"offset": i, "imm": imm, "meaning_candidate": STRIDES[imm]})
    return out


# --------------------------------------------------------------------------
# Archives (TOC only; no tile bytes)
# --------------------------------------------------------------------------

def archive_toc(path: Path, pin: tuple, allow_unpinned: bool) -> dict:
    data = path.read_bytes()
    size, sha = pin
    row = {"bytes": len(data), "sha256": _sha(data),
           "pin_match": len(data) == size and _sha(data) == sha}
    if not row["pin_match"] and not allow_unpinned:
        raise ProbeError("%s does not match its pinned size and SHA-256" % path.name)
    try:
        entries, _base = parse_dax(data)
    except PorMapError as exc:
        row["toc_error"] = str(exc)
        return row
    row["toc_entries"] = len(entries)
    row["blocks"] = [{"toc_index": e.index, "block_id": e.block_id,
                      "raw_size": e.raw_size,
                      "raw_size_multiple_of_780": (e.raw_size % WALLDEF_RECORD == 0)
                      if path.name.upper().startswith("WALLDEF") else None}
                     for e in entries]
    return row


# --------------------------------------------------------------------------
# Probe
# --------------------------------------------------------------------------

def _literal_record(data: bytes, file_name: str, lit: dict, start: bytes, groups: list,
                    imgbase: int, cs_seg: int) -> dict:
    rec = {"file": file_name, "text": lit["text"], "piece_offset": lit["piece_offset"],
           "block_start": lit["block_start"], "tail_extension": lit["tail_extension"],
           "family": lit["family"]}
    if lit["block_start"] is None:
        rec["owner"] = {"status": "not-a-pascal-piece", "owner": None, "matches": [], "cut": {}}
        rec["pointer_models"] = {}
        rec["near_callers"] = []
        rec["far_callers"] = []
        return rec
    owner = layout_owner(data, lit["block_start"])
    rec["owner"] = owner
    rec["sweep_reach"] = sweep_reach(data, lit["block_start"])
    if owner["owner"] is not None:
        rec["owner_facts"] = proc_facts(data, owner["owner"])
        rec["near_callers"] = near_callers(data, owner["owner"])
        rec["far_callers"] = far_callers(data, owner["owner"])
    else:
        rec["near_callers"] = []
        rec["far_callers"] = []
    targets = {lit["block_start"]: "length-byte", lit["piece_offset"]: "text"}
    models = {}
    # zero-base model: CS-relative offset equals the file offset (overlay-free image)
    models["zero-base"] = pointer_sites(data, {t: "%s@%s" % ("zero-base", lbl)
                                                for t, lbl in targets.items()})
    if file_name == EXE_NAME:
        seg_base = imgbase + cs_seg * 16
        rel = {t - seg_base: lbl for t, lbl in targets.items() if 0 <= t - seg_base < 0x10000}
        if rel:
            models["start-cs-resident"] = pointer_sites(
                data, {k: "start-cs-resident@%s" % v for k, v in rel.items()})
        else:
            models["start-cs-resident"] = {"status": "not-in-cs-segment",
                                           "cs_base_file_offset": seg_base}
    else:
        grp_models = {}
        g = farcall.group_containing_code(groups, lit["piece_offset"])
        grp_models["covering-group"] = ("0x%x" % g["fileofs"]) if g else "uncovered"
        models["overlay-group"] = grp_models
    rec["pointer_models"] = models
    return rec


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    folder = resolve_folder(install)
    out = validate_output_dir(folder, out)
    ovr_path, exe_path = folder / OVR_NAME, folder / EXE_NAME
    archives = [folder / n for n in list(WALLDEF_PINS) + list(X8D_PINS)]
    for p in archives:
        if not p.is_file():
            raise ProbeError("%s not found in the install folder" % p.name)
    watched = [ovr_path, exe_path] + archives
    before = {p.name: _sha(p.read_bytes()) for p in watched}

    ovr = ovr_path.read_bytes()
    start = exe_path.read_bytes()
    diagnostics: list[str] = []
    pins = {}
    for name, data in ((OVR_NAME, ovr), (EXE_NAME, start)):
        size, sha = farcall.PINNED[name]
        ok = len(data) == size and _sha(data) == sha
        pins[name] = {"bytes": len(data), "sha256": _sha(data), "pin_match": ok}
        if not ok:
            if not allow_unpinned:
                raise ProbeError("%s does not match its pinned size and SHA-256 "
                                 "(use --allow-unpinned to probe it anyway; the output "
                                 "will not be retail evidence)" % name)
            diagnostics.append("%s does not match its pin" % name)

    wall = {}
    for p in archives:
        pin = WALLDEF_PINS.get(p.name) or X8D_PINS[p.name]
        wall[p.name] = archive_toc(p, pin, allow_unpinned)
        if not wall[p.name]["pin_match"]:
            diagnostics.append("%s does not match its pin" % p.name)
        if "toc_error" in wall[p.name]:
            diagnostics.append("%s TOC: %s" % (p.name, wall[p.name]["toc_error"]))

    names = {OVR_NAME: name_literals(ovr), EXE_NAME: name_literals(start)}
    groups = farcall.scan_groups(start, ovr)
    try:
        imgbase = farcall.mz_image_base(start)
    except ValueError as exc:
        raise ProbeError(str(exc))
    cs_seg = struct.unpack_from("<H", start, 0x16)[0]

    literals = []
    for name, data in ((OVR_NAME, ovr), (EXE_NAME, start)):
        for occ in names[name]["occurrences"]:
            if not occ["pascal"]:
                continue
            literals.append(_literal_record(data, name, occ, start, groups, imgbase, cs_seg))

    # Stride candidates: every mov r16,imm in both files with 780 or 156
    strides = {OVR_NAME: stride_sites(ovr), EXE_NAME: stride_sites(start)}
    owner_walks = {}   # owner entry -> decoded instruction starts of its walk
    for lit in literals:
        own = lit["owner"]["owner"]
        if lit["file"] == OVR_NAME and own is not None:
            owner_walks[own] = owner_walk_offsets(ovr, own)
    owner_ranges = {}  # owner entry -> (entry, literal length-byte offset)
    for lit in literals:
        own = lit["owner"]["owner"]
        if lit["file"] == OVR_NAME and own is not None:
            owner_ranges[own] = lit["block_start"]
    for site in strides[OVR_NAME]:
        hits = sorted("0x%x" % o for o, offs in owner_walks.items() if site["offset"] in offs)
        inrange = [o for o, end in owner_ranges.items() if o <= site["offset"] < end]
        if hits:
            site["in_layout_owner_walk"] = hits
            site["owner_walk_class"] = "instruction-start-in-owner-walk"
        elif inrange:
            site["in_layout_owner_walk"] = []
            site["owner_walk_class"] = "inside-owner-range-not-an-instruction-start"
        else:
            site["in_layout_owner_walk"] = []
            site["owner_walk_class"] = "outside-owner-range"

    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "tool": TOOL,
        "playable": False,
        "events_emitted": 0,
        "mappings": [],
        "answer": ANSWER,
        "pins": pins,
        "archives": wall,
        "name_scan": {
            name: {"scanned_bytes": names[name]["scanned_bytes"],
                   "occurrences": len(names[name]["occurrences"]),
                   "pascal_pieces": sum(1 for o in names[name]["occurrences"] if o["pascal"]),
                   "rows": names[name]["occurrences"]}
            for name in names},
        "overlay_groups_recognised": len(groups),
        "start_exe": {"image_base": imgbase, "cs_field": cs_seg,
                      "cs_file_offset": imgbase + cs_seg * 16},
        "literals": literals,
        "stride_candidates": {
            name: {"count": len(strides[name]),
                   "classes": _count_classes(strides[name]),
                   "sites": strides[name][:50]}
            for name in strides},
        "unresolved_edges": _unresolved(literals, strides),
        "not_established": NOT_ESTABLISHED,
        "limits": UNRESOLVED_LIMITS,
        "diagnostics": diagnostics,
        "source_hashes_before": before,
    }
    after = {p.name: _sha(p.read_bytes()) for p in watched}
    doc["source_hashes_after"] = after
    doc["source_unchanged"] = before == after
    if not doc["source_unchanged"]:
        raise ProbeError("a source file changed during the run")
    code = 0 if not diagnostics else 1
    write_outputs(doc, out)
    return doc, code


def _count_classes(sites: list[dict]) -> dict:
    out: dict = {}
    for s in sites:
        k = s.get("owner_walk_class", "not-classified")
        out[k] = out.get(k, 0) + 1
    return out


def _unresolved(literals: list[dict], strides: dict) -> list[dict]:
    rows = []
    for lit in literals:
        tag = "%s@0x%x" % (lit["file"], lit["piece_offset"])
        st = lit["owner"]["status"]
        rows.append({"edge": "literal-to-owner:%s" % tag, "status": st,
                     "reason": "layout candidate only; no reference from the body is shown"
                     if st == "layout-unique" else "no decodable owner for this literal"})
        n_near = len(lit.get("near_callers", []))
        n_far = len(lit.get("far_callers", []))
        rows.append({"edge": "callers-to-owner:%s" % tag,
                     "status": "candidates-found" if (n_near or n_far) else "none-found",
                     "reason": "%d near E8 and %d far 9A byte-pattern candidates; their "
                               "callers are not traced" % (n_near, n_far)})
        models = lit.get("pointer_models", {})
        zb = models.get("zero-base", {})
        hits = sum(len(v) for v in zb.values() if isinstance(v, list))
        rows.append({"edge": "pointer-to-literal:%s" % tag,
                     "status": "zero-base-hits-%d" % hits,
                     "reason": "no CS-relative pointer matches under the stated models"
                     if hits == 0 else "byte-pattern pointer candidates under zero-base"})
    for name, sites in strides.items():
        cls = _count_classes(sites)
        rows.append({"edge": "record-stride:%s" % name,
                     "status": "candidates-%d" % len(sites),
                     "reason": "780/156 immediates at mov sites; of these, %s; "
                               "no record indexing is shown" % ", ".join(
                                   "%d %s" % (v, k) for k, v in sorted(cls.items()))
                               if cls else "no 780/156 immediates at mov sites"})
    rows.append({"edge": "set-bank-relocation", "status": "unresolved",
                 "reason": "no set argument or symbol_set_fix constant is established for PoR"})
    rows.append({"edge": "facet-render-path", "status": "unresolved",
                 "reason": "no renderer procedure is identified in the probed bytes"})
    return rows


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def render_report(doc: dict) -> str:
    L = ["# Pool of Radiance WALLDEF -> 8X8D render path: static probe", "",
         "**Status: %s. `playable: false`. `mappings: []`. `events_emitted: 0`.**" % doc["status"],
         "", "Answer: **%s** (no path from a WALLDEF byte to an 8X8D index is established)." % doc["answer"],
         "", "## Pins and source immutability", ""]
    for name, row in doc["pins"].items():
        L.append("- `%s`: %d bytes, `%s`, pin match %s" % (name, row["bytes"], row["sha256"], row["pin_match"]))
    L.append("- Source unchanged across the run: %s" % doc["source_unchanged"])
    L += ["", "## Archives (TOC only)", ""]
    for name, row in doc["archives"].items():
        L.append("- `%s`: %d bytes, pin %s, TOC entries %s" % (
            name, row["bytes"], row["pin_match"], row.get("toc_entries", "n/a")))
    L += ["", "## Name scan", ""]
    for name, row in doc["name_scan"].items():
        L.append("- `%s`: %d bytes scanned; %d WALLDEF/8X8D occurrences, %d Pascal pieces"
                 % (name, row["scanned_bytes"], row["occurrences"], row["pascal_pieces"]))
    L += ["", "## Literals (Pascal pieces only)", ""]
    for lit in doc["literals"]:
        L.append("- `%s` %r at 0x%x (ext %s): owner %s%s" % (
            lit["file"], lit["text"], lit["block_start"], lit["tail_extension"],
            lit["owner"]["status"],
            (" 0x%x" % lit["owner"]["owner"]) if lit["owner"]["owner"] is not None else ""))
    L += ["", "## Unresolved edges", ""]
    for e in doc["unresolved_edges"]:
        L.append("- `%s`: %s. %s" % (e["edge"], e["status"], e["reason"]))
    L += ["", "## Not established", ""] + ["- " + x for x in doc["not_established"]]
    L += ["", "## Limits", ""] + ["- " + x for x in doc["limits"]]
    if doc["diagnostics"]:
        L += ["", "## Diagnostics", ""] + ["- " + x for x in doc["diagnostics"]]
    return "\n".join(L) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_wall_render_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "por_wall_render_probe_report.md").write_text(
        render_report(doc), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance WALLDEF -> 8X8D static render probe.")
    ap.add_argument("--install", required=True, type=Path,
                    help="the DOS install folder or its POOLRAD folder (read-only)")
    ap.add_argument("-o", "--out", required=True, type=Path, help="output folder")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="probe files that do not match their pins (output is not retail evidence)")
    args = ap.parse_args(argv)
    try:
        doc, code = probe(args.install, args.out, args.allow_unpinned)
    except PorSourceError as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    print("wrote %s and %s (answer=%s, playable=false, mappings=%d)" % (
        args.out / "por_wall_render_probe.json", args.out / "por_wall_render_probe_report.md",
        doc["answer"], len(doc["mappings"])))
    return code


if __name__ == "__main__":
    sys.exit(main())
