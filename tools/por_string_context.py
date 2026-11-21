#!/usr/bin/env python3
"""Pool of Radiance on-screen string context: which ECL opcode owns each string.

Status: OBSERVATION-ONLY EVIDENCE TABLE. ``playable: false``, ``accepted: false``,
``runtime_verified: false``. This tool assigns NO semantics. For every distinct exact
on-screen string in one or more ``openua.por-text-gate`` JSON files it decodes the ECL
block the gate names, finds the inline-string operand (code 0x80) at the recorded
``operand_offset``, and reports the instruction that owns that operand under BOTH
decoder framings (``conservative`` and ``spec-menus``), with its neighbours in the walk.

What the owner means
  An inline string on screen is consumed by some opcode. When the walk puts a
  string operand under opcode X, that is EVIDENCE that X takes an inline string
  operand shown on screen. It is NOT proof of what X does: it might print, add to a
  log, ask a question, or something else. Only the operand placement is shown.

What "not reached" means
  A string that no framing's walk reaches shows that the framing is wrong for that
  part of the block (or that the block is not the one the gate names). It is not
  evidence about the string. Walk stops are reported; the walk is never extended or
  repaired here. Operands of an instruction the walk stopped inside are not counted.

Inputs (read only)
  * ``--install``: the Pool of Radiance folder (``ECL<n>.DAX`` here or in POOLRAD).
    Decoded through ``tools/por_ecl.py`` (``decode_block``, ``walk_block``): the same
    container, RLE, header and walk code as the other ECL tools.
  * ``--gate-json`` (repeatable): ``openua.por-text-gate`` files. Strings are the
    union over the files, keyed by (archive, block id, operand offset). The same key
    with two different texts is refused.

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths)
  string-context.json   schema openua.por-string-context, version 1. Full string text
                        (retail text: keep under data/). Raw bytes limited to the 12
                        bytes before each operand and its 2 header bytes; payload
                        bytes are never written.
  string-context.md     opcode summary table, owner differences and one row per
                        string. Text is cut to 40 characters; no payload bytes.

Byte display: in the 12-byte window before an operand, a byte inside a walked string
payload shows as ``--``, a byte at or past the end of the framing's decoded region (no
walk covers it) shows as ``??``. Other bytes are shown in hex.

OUT must sit under a folder named ``data`` (git-ignored), must not be inside the
install, and must not be inside the folder that holds a gate JSON (its run folders).
Otherwise the run is refused and nothing is written.

Usage
  python3 tools/por_string_context.py --install "G:/Games/Pool of Radiance" \\
      --gate-json data/work/por-text/gate-reload1/text-gate.json \\
      --out data/work/por-ecl-context

Stdlib only. Exit codes: 0 outputs written; 2 named refusal (bad install, archive,
gate JSON or output location).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as pe  # noqa: E402
from por_walls import resolve_archive  # noqa: E402
from por_map import PorMapError  # noqa: E402

SCHEMA = "openua.por-string-context"
SCHEMA_VERSION = 1
STATUS = "observation-only"
TOOL = "tools/por_string_context.py"
GATE_SCHEMA = "openua.por-text-gate"
OUT_JSON = "string-context.json"
OUT_MD = "string-context.md"
FRAMINGS = pe.FRAMINGS
STRING_CODE = pe.STRING_CODE
HEADER_LEN = pe.ECL_HEADER_LEN
WINDOW_BEFORE = 12
MD_TEXT_CAP = 40
AREA_RE = re.compile(r"^ECL([1-8])\.DAX$", re.IGNORECASE)
ARCHIVE_STEM = "ECL"
AREAS = tuple(range(1, 9))
DATA_FOLDER = "data"

ST_OWNED = "owned"
ST_OPERAND_NOT_STRING = "operand-not-string"
ST_INSIDE = "inside-instruction"
ST_NOT_REACHED = "not-reached"
ST_UNDECODABLE = "block-undecodable"
NOT_OWNED_STATUSES = (ST_OPERAND_NOT_STRING, ST_INSIDE, ST_NOT_REACHED, ST_UNDECODABLE)
BYTE_MASK_PAYLOAD = "--"
BYTE_MASK_UNDECODED = "??"

CAVEATS = [
    "Owner = the instruction whose operand list holds the string's operand at the gate's "
    "operand offset, under one framing. It is evidence that the opcode takes an inline "
    "string operand shown on screen. It is NOT proof of the opcode's semantics: it might "
    "print, add to a log, ask a question, or do something else.",
    "A string that no framing reaches shows that the framing is wrong for that part of the "
    "block (or that the block is not the one the gate names). It is not evidence about the "
    "string's meaning.",
    "The walk is linear from byte 22 and is the decoder's own (tools/por_ecl.py walk_block). "
    "Neighbours are linear neighbours in that walk, not control flow.",
    "The ECL block for each gate string is the gate's assumption (GEO<n>.DAX/<id> -> "
    "ECL<n>.DAX/<id>). It is not verified against the game here.",
    "Strings are taken from the gate JSON; they are not re-decoded or re-matched here.",
    "The framings are hypotheses. conservative stops at the menu opcodes 0x15 and 0x2B; "
    "spec-menus decodes them with a count-driven framing that is less certain.",
    "Nothing here is runtime-verified and no event, module or route is produced.",
]
NOT_CLAIMED = [
    "no opcode semantics (names are the decoder's GoldBox-derived labels)",
    "no runtime reachability or on-screen binding of an opcode to a string",
    "no playable text, no FRUA event mapping, no module generation",
]


class Refusal(Exception):
    """A named refusal: bad install, archive, gate JSON or output location."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _hex(v: Optional[int]) -> Optional[str]:
    return None if v is None else "0x%02X" % v


def _md_cell(text: str, cap: Optional[int] = None) -> str:
    t = text if cap is None or len(text) <= cap else text[:cap] + "..."
    return t.replace("|", "/").replace("<", "&lt;").replace(">", "&gt;").replace("\n", " ")


def _text_cell(text: str) -> str:
    return _md_cell(text, MD_TEXT_CAP)


# --------------------------------------------------------------------------
# Gate JSON input
# --------------------------------------------------------------------------


def load_gate(path: Path) -> dict:
    if not path.is_file():
        raise Refusal("gate JSON not found: %s" % path.name)
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise Refusal("gate JSON %s is not readable JSON: %s" % (path.name, exc)) from exc
    if not isinstance(doc, dict) or doc.get("schema") != GATE_SCHEMA:
        raise Refusal("%s is not an %s file" % (path.name, GATE_SCHEMA))
    strings = doc.get("strings")
    if not isinstance(strings, list):
        raise Refusal("%s has no strings list" % path.name)
    return {"file": path.name, "sha256": _sha(path.read_bytes()), "strings": strings}


def union_strings(gates: list[dict]) -> dict[tuple, dict]:
    """Union over the gate files, keyed by (archive, block_id, operand_offset)."""
    units: dict[tuple, dict] = {}
    for g in gates:
        for s in g["strings"]:
            if not isinstance(s, dict) or not isinstance(s.get("text"), str):
                raise Refusal("%s: a string entry has no text" % g["file"])
            srcs = s.get("sources")
            if not isinstance(srcs, list) or not srcs:
                raise Refusal("%s: string %r has no sources" % (g["file"], s["text"][:40]))
            for src in srcs:
                archive = src.get("archive") if isinstance(src, dict) else None
                block_id = src.get("block_id") if isinstance(src, dict) else None
                off = src.get("operand_offset") if isinstance(src, dict) else None
                if not isinstance(archive, str) or not AREA_RE.match(archive):
                    raise Refusal("%s: bad archive name %r" % (g["file"], archive))
                if not isinstance(block_id, int) or not isinstance(off, int) or off < 0:
                    raise Refusal("%s: bad block id or operand offset for %r"
                                  % (g["file"], s["text"][:40]))
                key = (archive.upper(), block_id, off)
                rec = units.setdefault(key, {"text": s["text"], "cells": set(),
                                             "gate_framings": set(), "catalogue_framings": set(),
                                             "gate_files": set()})
                if rec["text"] != s["text"]:
                    raise Refusal("conflicting texts for %s block %d offset %d across gate files"
                                  % (archive, block_id, off))
                rec["cells"].update(str(c) for c in s.get("cells", []) if isinstance(c, str))
                if isinstance(s.get("framing"), str):
                    rec["gate_framings"].add(s["framing"])
                rec["catalogue_framings"].update(
                    f for f in src.get("framings", []) if isinstance(f, str))
                rec["gate_files"].add(g["file"])
    return units


# --------------------------------------------------------------------------
# Install (read only)
# --------------------------------------------------------------------------


def load_archives(install: Path, areas: set[int]) -> dict[str, dict]:
    """Read and validate each needed ECL archive once. Returns name -> {sha256, bytes}."""
    out: dict[str, dict] = {}
    for area in sorted(areas):
        try:
            path = resolve_archive(install, ARCHIVE_STEM, area)
        except PorMapError as exc:
            raise Refusal(str(exc)) from exc
        if path is None:
            raise Refusal("ECL%d.DAX not found in the install folder or its POOLRAD subfolder"
                          % area)
        data = path.read_bytes()
        try:
            pe.parse_dax(data)
        except pe.EclError as exc:
            raise Refusal("ECL%d.DAX container refused: %s" % (area, exc)) from exc
        out["ECL%d.DAX" % area] = {"sha256": _sha(data), "bytes": data}
    return out


class BlockCache:
    """Decode each (archive, block id) once; walk it under both framings."""

    def __init__(self, archives: dict[str, dict]):
        self.archives = archives
        self.cache: dict[tuple, dict] = {}

    def get(self, archive: str, block_id: int) -> dict:
        key = (archive, block_id)
        if key not in self.cache:
            self.cache[key] = self._decode(archive, block_id)
        return self.cache[key]

    def _decode(self, archive: str, block_id: int) -> dict:
        try:
            res = pe.decode_block(self.archives[archive]["bytes"], block_id, None,
                                  "conservative", None)
        except pe.EclError as exc:
            return {"status": ST_UNDECODABLE, "reason": str(exc)}
        block = res["block"]
        walks = {}
        for f in FRAMINGS:
            insts, _edges, stop = pe.walk_block(block, f)
            decoded_end = HEADER_LEN + sum(i.length for i in insts)
            mask: set[int] = set()
            for inst in insts:
                for od in inst.operands + inst.count_operands:
                    if od["code"] == STRING_CODE:
                        n = od["string_len"]
                        mask.update(range(od["offset"] + 2, od["offset"] + 2 + n))
            walks[f] = {"insts": insts, "stop": stop, "decoded_end": decoded_end,
                        "payload_mask": mask}
        return {"status": "ok", "block": block, "sha256": _sha(block), "walks": walks}


# --------------------------------------------------------------------------
# Per-string, per-framing location
# --------------------------------------------------------------------------


def _neighbour(inst: Optional[pe.Instruction]) -> Optional[dict]:
    if inst is None:
        return None
    return {"offset": inst.offset, "opcode": "0x%02X" % inst.opcode, "mnemonic": inst.mnemonic}


def _window(block: bytes, off: int, walk: dict) -> str:
    parts = []
    for p in range(max(0, off - WINDOW_BEFORE), off):
        if p in walk["payload_mask"]:
            parts.append(BYTE_MASK_PAYLOAD)
        elif p >= walk["decoded_end"]:
            parts.append(BYTE_MASK_UNDECODED)
        else:
            parts.append("%02x" % block[p])
    return " ".join(parts)


def _walk_info(walk: dict) -> dict:
    stop = walk["stop"]
    return {"instructions": len(walk["insts"]), "decoded_end": walk["decoded_end"],
            "stop_kind": stop.kind, "stop_offset": stop.offset,
            "stop_opcode": _hex(stop.opcode), "stop_detail": stop.detail}


def locate(block: bytes, walk: dict, framing: str, off: int) -> dict:
    """Where the operand at ``off`` sits in this framing's walk. Never extends the walk."""
    insts = walk["insts"]
    stop = walk["stop"]
    rec: dict = {"framing": framing, "walk": _walk_info(walk), "owner": None,
                 "slot": None, "operand": None, "before": None, "after": None}
    rec["window_before"] = _window(block, off, walk)
    hit = None
    for idx, inst in enumerate(insts):
        for kind, lst in (("operand", inst.operands), ("count", inst.count_operands)):
            for slot, od in enumerate(lst):
                if od["offset"] == off and hit is None:
                    hit = (idx, inst, kind, slot, od)
    if hit is not None:
        idx, inst, kind, slot, od = hit
        status = ST_OWNED if od["code"] == STRING_CODE else ST_OPERAND_NOT_STRING
    else:
        idx = None
        for i, inst in enumerate(insts):
            if inst.offset <= off < inst.offset + inst.length:
                idx, inst = i, inst
                break
        if idx is None:
            rec["status"] = ST_NOT_REACHED
            rec["reason"] = ("no walked instruction covers this offset; walk stopped (%s) at "
                             "offset %d (opcode %s): %s"
                             % (stop.kind, stop.offset, _hex(stop.opcode) or "-", stop.detail))
            return rec
        status = ST_INSIDE
        kind = slot = None
    rec["status"] = status
    rec["owner"] = {"offset": inst.offset, "opcode": "0x%02X" % inst.opcode,
                    "mnemonic": inst.mnemonic, "length": inst.length}
    if kind is not None:
        rec["slot"] = {"kind": kind, "index": slot}
    rec["operand"] = {"offset": off, "header_hex": " ".join("%02x" % b for b in block[off:off + 2]),
                      "declared_length": block[off + 1] if off + 1 < len(block) else None}
    if idx > 0:
        rec["before"] = _neighbour(insts[idx - 1])
    else:
        rec["before"] = {"reached": False, "reason": "owner is the first instruction the walk produced"}
    if idx + 1 < len(insts):
        rec["after"] = _neighbour(insts[idx + 1])
    elif stop.kind == "end-of-block":
        rec["after"] = {"reached": False,
                        "reason": "owner is the last instruction; the walk reached the end of the block"}
    else:
        rec["after"] = {"reached": False,
                        "reason": "owner is the last instruction the walk produced; walk stopped "
                                  "(%s) at offset %d (opcode %s)"
                                  % (stop.kind, stop.offset, _hex(stop.opcode) or "-")}
    return rec


def unit_record(cache: BlockCache, key: tuple) -> dict:
    archive, block_id, off = key
    blk = cache.get(archive, block_id)
    if blk["status"] != "ok":
        return {"block_status": blk["status"], "block_reason": blk["reason"],
                "block_sha256": None,
                "by_framing": {f: {"framing": f, "status": ST_UNDECODABLE,
                                   "reason": blk["reason"]} for f in FRAMINGS}}
    block = blk["block"]
    by_framing = {}
    for f in FRAMINGS:
        if off >= len(block):
            rec = {"framing": f, "status": ST_NOT_REACHED,
                   "reason": "operand offset %d is outside the %d-byte block" % (off, len(block)),
                   "walk": _walk_info(blk["walks"][f])}
        else:
            rec = locate(block, blk["walks"][f], f, off)
        by_framing[f] = rec
    return {"block_status": "ok", "block_reason": None, "block_sha256": blk["sha256"],
            "by_framing": by_framing}


def owner_key(rec: dict) -> tuple:
    if rec["status"] not in (ST_OWNED, ST_OPERAND_NOT_STRING, ST_INSIDE):
        return (rec["status"],)
    slot = rec["slot"]
    return (rec["status"], rec["owner"]["offset"], rec["owner"]["opcode"],
            slot["kind"] if slot else None, slot["index"] if slot else None)


def owner_text(rec: dict) -> str:
    if rec["status"] == ST_NOT_REACHED:
        return "not-reached (walk stopped %s at %d, opcode %s)" % (
            rec["walk"]["stop_kind"], rec["walk"]["stop_offset"],
            rec["walk"]["stop_opcode"] or "-")
    if rec["status"] == ST_UNDECODABLE:
        return "block-undecodable"
    o = rec["owner"]
    return "%s %s @%d (%s)" % (o["opcode"], o["mnemonic"], o["offset"], rec["status"])


# --------------------------------------------------------------------------
# Units, summary and outputs
# --------------------------------------------------------------------------


def unit_id(key: tuple) -> str:
    return "%s/%d@%d" % (key[0], key[1], key[2])


def build_units(cache: BlockCache, units: dict[tuple, dict]) -> list[dict]:
    out = []
    for key in sorted(units, key=lambda k: (int(AREA_RE.match(k[0]).group(1)), k[1], k[2])):
        meta = units[key]
        rec = unit_record(cache, key)
        bf = rec["by_framing"]
        keys = [owner_key(bf[f]) for f in FRAMINGS]
        differs = keys[0] != keys[1]
        out.append({
            "id": unit_id(key),
            "archive": key[0],
            "block": "%s/%d" % (key[0], key[1]),
            "block_id": key[1],
            "operand_offset": key[2],
            "text": meta["text"],
            "text_length": len(meta["text"]),
            "cells": sorted(meta["cells"]),
            "gate_framing": "+".join(sorted(meta["gate_framings"])) or None,
            "catalogue_framings": sorted(meta["catalogue_framings"]),
            "gate_files": sorted(meta["gate_files"]),
            "block_status": rec["block_status"],
            "block_reason": rec["block_reason"],
            "block_sha256": rec["block_sha256"],
            "by_framing": {f: bf[f] for f in FRAMINGS},
            "owner_differs": differs,
            "owner_difference": _difference_text(bf) if differs else None,
        })
    return out


def _difference_text(bf: dict) -> str:
    return "; ".join("%s: %s" % (f, owner_text(bf[f])) for f in FRAMINGS)


def summarise(unit_list: list[dict]) -> dict:
    rows: dict[str, dict] = {}
    counts = {f: {} for f in FRAMINGS}
    for u in unit_list:
        for f in FRAMINGS:
            rec = u["by_framing"][f]
            counts[f][rec["status"]] = counts[f].get(rec["status"], 0) + 1
            if rec["status"] != ST_OWNED:
                continue
            op = rec["owner"]["opcode"]
            row = rows.setdefault(op, {"opcode": op, "mnemonic": rec["owner"]["mnemonic"],
                                       "units": set(), "blocks": set(),
                                       "per_framing": {g: 0 for g in FRAMINGS}})
            row["units"].add(u["id"])
            row["blocks"].add(u["block"])
            row["per_framing"][f] += 1
    table = []
    for op in sorted(rows, key=lambda s: int(s, 16)):
        r = rows[op]
        table.append({"opcode": op, "mnemonic": r["mnemonic"],
                      "strings_owned": len(r["units"]),
                      "distinct_blocks": len(r["blocks"]),
                      "per_framing": dict(r["per_framing"]),
                      "framings_reaching": [f for f in FRAMINGS if r["per_framing"][f] > 0]})
    return {"opcode_table": table, "status_counts": counts,
            "units": len(unit_list),
            "distinct_texts": len({u["text"] for u in unit_list}),
            "owner_differs": sum(1 for u in unit_list if u["owner_differs"]),
            "blocks": len({u["block"] for u in unit_list})}


def build_doc(install: Path, gates: list[dict], unit_list: list[dict], archives: dict) -> dict:
    summary = summarise(unit_list)
    return {
        "schema": SCHEMA,
        "version": SCHEMA_VERSION,
        "status": STATUS,
        "tool": TOOL,
        "playable": False,
        "accepted": False,
        "runtime_verified": False,
        "inputs": {
            "archives": [{"archive": n, "sha256": archives[n]["sha256"]} for n in sorted(archives)],
            "gate_json": [{"file": g["file"], "sha256": g["sha256"],
                           "strings": len(g["strings"])} for g in gates],
            "framings": list(FRAMINGS),
        },
        "counts": {"units": summary["units"], "distinct_texts": summary["distinct_texts"],
                   "blocks": summary["blocks"], "owner_differs": summary["owner_differs"],
                   "status": summary["status_counts"]},
        "opcode_table": summary["opcode_table"],
        "owner_differs": [u["id"] for u in unit_list if u["owner_differs"]],
        "strings": unit_list,
        "caveats": list(CAVEATS),
        "not_claimed": list(NOT_CLAIMED),
    }


def render_md(doc: dict) -> str:
    L: list[str] = []
    a = L.append
    c = doc["counts"]
    a("# Pool of Radiance on-screen string context (M5, observation only)")
    a("")
    a("**Status: OBSERVATION-ONLY EVIDENCE TABLE. `playable: false`, `accepted: false`, "
      "`runtime_verified: false`.** For each exact on-screen string, the ECL opcode that owns "
      "its inline-string operand under each decoder framing. Owner is evidence of an operand "
      "slot, not of the opcode's meaning. Text is cut to %d characters here; the JSON holds "
      "the full text." % MD_TEXT_CAP)
    a("")
    a("## Inputs")
    a("")
    a("| Quantity | Value |")
    a("|---|---:|")
    a("| distinct strings (texts) | %d |" % c["distinct_texts"])
    a("| units (archive, block, operand offset) | %d |" % c["units"])
    a("| distinct ECL blocks | %d |" % c["blocks"])
    a("| units whose owner differs between framings | %d |" % c["owner_differs"])
    a("| gate JSON files | %s |" % ", ".join(g["file"] for g in doc["inputs"]["gate_json"]))
    a("")
    a("## Caveats")
    a("")
    for item in doc["caveats"]:
        a("- %s" % item)
    a("")
    a("## Summary by owner opcode")
    a("")
    a("Owner = the instruction whose operand holds the string under that framing. Each row is "
      "evidence that the opcode takes an inline string operand shown on screen, not what it does.")
    a("")
    a("| opcode | mnemonic | strings owned | distinct blocks | framing(s) reaching it |")
    a("|---|---|---:|---:|---|")
    for r in doc["opcode_table"]:
        pf = ", ".join("%s %d" % (f, r["per_framing"][f]) for f in FRAMINGS
                       if r["per_framing"][f] > 0)
        a("| %s | %s | %d | %d | %s |" % (r["opcode"], r["mnemonic"], r["strings_owned"],
                                        r["distinct_blocks"], pf))
    a("")
    a("Walk status per framing (units): " + "; ".join(
        "%s: %s" % (f, ", ".join("%s %d" % (k, v) for k, v in sorted(c["status"][f].items())))
        for f in FRAMINGS))
    a("")
    a("## Owner differs between framings")
    a("")
    if not doc["owner_differs"]:
        a("None.")
    else:
        for u in doc["strings"]:
            if u["owner_differs"]:
                a("- `%s` %s: %s" % (u["id"], _text_cell(u["text"]), u["owner_difference"]))
    a("")
    a("## Strings")
    a("")
    a("One row per unit. `before`/`after` are the neighbouring instructions in the same walk.")
    a("")
    a("| unit | text | conservative owner | cons. before | cons. after | spec-menus owner | "
      "spec. before | spec. after |")
    a("|---|---|---|---|---|---|---|---|")
    for u in doc["strings"]:
        cells = [u["id"], _text_cell(u["text"])]
        for f in FRAMINGS:
            r = u["by_framing"][f]
            cells.append(_owner_short(r))
            cells.append(_nb_short(r, "before"))
            cells.append(_nb_short(r, "after"))
        a("| " + " | ".join(cells) + " |")
    a("")
    a("## Operand detail per string and framing")
    a("")
    a("`header` is the operand's code byte and declared length. `12 bytes before` shows the 12 "
      "bytes preceding the operand; `--` is a walked string payload byte, `??` is a byte no "
      "walk covers. No payload bytes are shown.")
    a("")
    a("| unit | framing | status | owner | slot | header | 12 bytes before |")
    a("|---|---|---|---|---|---|---|")
    for u in doc["strings"]:
        for f in FRAMINGS:
            r = u["by_framing"][f]
            if r["status"] == ST_UNDECODABLE:
                a("| %s | %s | %s | %s | - | - | - |" % (u["id"], f, r["status"],
                                                       _md_cell(r["reason"], 80)))
                continue
            owner = _owner_short(r)
            slot = "-"
            if r.get("slot"):
                slot = "%s[%d]" % (r["slot"]["kind"], r["slot"]["index"])
            header = r["operand"]["header_hex"] if r.get("operand") else "-"
            before = r.get("window_before", "-") or "-"
            a("| %s | %s | %s | %s | %s | %s | %s |" % (u["id"], f, r["status"], owner, slot,
                                                   header, before))
    a("")
    a("## Not claimed")
    a("")
    for item in doc["not_claimed"]:
        a("- %s" % item)
    a("")
    return "\n".join(L)


def _owner_short(r: dict) -> str:
    if r["status"] == ST_NOT_REACHED:
        return "not-reached (stop %s @%d)" % (r["walk"]["stop_kind"], r["walk"]["stop_offset"])
    if r["status"] == ST_UNDECODABLE:
        return "block-undecodable"
    o = r["owner"]
    return "%s %s @%d" % (o["opcode"], o["mnemonic"], o["offset"])


def _nb_short(r: dict, which: str) -> str:
    if r["status"] in (ST_NOT_REACHED, ST_UNDECODABLE):
        return "-"
    nb = r[which]
    if nb is None or "opcode" not in nb:
        return "none"
    return "%s %s" % (nb["opcode"], nb["mnemonic"])


# --------------------------------------------------------------------------
# Output location and CLI
# --------------------------------------------------------------------------


def check_out(install: Path, gate_paths: list[Path], out: Path) -> Path:
    dst = Path(out).resolve()
    if DATA_FOLDER not in [p.name for p in dst.parents]:
        raise Refusal("output folder must sit under a folder named 'data' (git-ignored); got %s"
                      % out.name)
    inst = Path(install).resolve()
    if dst == inst or dst.is_relative_to(inst):
        raise Refusal("output folder must not be inside the install folder")
    for g in gate_paths:
        gdir = g.resolve().parent
        if dst == gdir or dst.is_relative_to(gdir):
            raise Refusal("output folder must not be inside the folder that holds a gate JSON "
                          "(its run folders)")
    return dst


def write_outputs(doc: dict, md: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / OUT_JSON).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                encoding="utf-8", newline="\n")
    (out / OUT_MD).write_text(md, encoding="utf-8", newline="\n")


def run(install_arg: str, gate_args: list[str], out_arg: str) -> dict:
    install = Path(install_arg)
    if not install.is_dir():
        raise Refusal("install folder not found")
    gate_paths = [Path(g) for g in gate_args]
    out = check_out(install, gate_paths, Path(out_arg))
    gates = [load_gate(p) for p in gate_paths]
    units = union_strings(gates)
    areas = {int(AREA_RE.match(k[0]).group(1)) for k in units}
    archives = load_archives(install, areas)
    cache = BlockCache(archives)
    unit_list = build_units(cache, units)
    doc = build_doc(install, gates, unit_list, archives)
    write_outputs(doc, render_md(doc), out)
    return {"out": out, "doc": doc}


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Which ECL opcode owns each on-screen string (observation only, playable=false).")
    ap.add_argument("--install", required=True, help="PoR install folder (ECL<n>.DAX here or in POOLRAD/)")
    ap.add_argument("--gate-json", action="append", required=True, dest="gate_json",
                    help="openua.por-text-gate JSON file (repeatable; union of strings)")
    ap.add_argument("--out", required=True, help="output folder under a data/ folder")
    args = ap.parse_args(argv)
    try:
        res = run(args.install, args.gate_json, args.out)
    except Refusal as exc:
        print("por_string_context: error: %s" % exc, file=sys.stderr)
        return 2
    doc = res["doc"]
    print("wrote %s and %s (%d units, %d texts; %s, playable=false)"
          % (res["out"] / OUT_JSON, res["out"] / OUT_MD, doc["counts"]["units"],
             doc["counts"]["distinct_texts"], STATUS))
    return 0


if __name__ == "__main__":
    sys.exit(main())
