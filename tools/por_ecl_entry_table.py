#!/usr/bin/env python3
"""Pool of Radiance ECL entry table probe: HYPOTHESIS, read-only, playable: false.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.
Question (T2.13): the GEO plane-2 value (ids 128..141) is hypothesised to be an event id
looked up in the loaded ECL body's entry table. This tool decodes one ECL block's header
(magic plus five 4-byte far-pointer records, ``tools/por_ecl.py``) and, for each id,
reports where candidate mappings would start the walk, the next instructions of a linear
``spec-menus`` walk from that offset, whether a target string appears among them, and which
opcodes are flagged as plausibly display- or store-related (by mnemonic only).

What the notes establish (docs/por-ecl-entry-origin-probe.md, docs/por-ecl-decoder.md):
the header has FIVE slots. Nothing in the notes maps an event id to a slot or to a body
offset. So every id-to-offset rule here is a labelled HYPOTHESIS (H1-H4), and H5 is only
a byte-match report on the 22-byte prelude.

Candidates (all HYPOTHESIS):
  H1 header slot, index = id - slot_base (slot_base is an assumption, default 128);
     offset = (vaddr - vbase) mod 65536 with the conditional vbase 0x98FE.
  H2 header slot, index = id directly (only ids 0..4 can match).
  H3 raw block offset = id (the id as a byte offset into the decoded block).
  H4 the id as a vaddr: offset = (id - vbase) mod 65536 (a falsifier: out of block for all ids).
  H5 prelude byte match: prelude byte positions 0..21 whose value equals the id (report only).

Limits: each walk is LINEAR (no control flow). "Reaches" means reached in the linear walk
from the candidate offset, not on any path the game takes. Mnemonics are the decoder's
GoldBox-derived labels. Flags are plausibility by mnemonic, not evidence of colour effects.

Inputs: an explicit ``ECL<n>.DAX`` (``--dax``) or ``ECL<n>.DAX`` in a PoR install folder or
its ``POOLRAD`` subfolder (``--install DIR --ecl N``). Opened read-only. Outputs go to
``-o OUT`` (under ``data/`` when inside the repository): ``por_ecl_entry_table.json``
(schema ``openua.por-ecl-entry-table`` v1) and ``por_ecl_entry_table.md``. No timestamps,
no absolute paths; string operands carry candidate text only.

Usage:
  python tools/por_ecl_entry_table.py --install "PATH/TO/POOLRAD" --ecl 2 --block 20 \\
      -o data/work/por-ecl-entry-table/ecl2-20

Exit: 0 written; 2 named refusal (bad container, bad block, bad arguments, unsafe output).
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

SCHEMA = "openua.por-ecl-entry-table"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
FRAMING = "spec-menus"
HEADER_LEN = E.ECL_HEADER_LEN
JSON_NAME = "por_ecl_entry_table.json"
MD_NAME = "por_ecl_entry_table.md"
TARGET_TEXT = "A HEALTHY-LOOKING GOBLIN IS INSTRUCTING"
DEFAULT_IDS = list(range(128, 142))
DEFAULT_DARK = [129, 137, 141]
DEFAULT_CONTROL = [128, 130]
DEFAULT_WINDOW = 12
DEFAULT_SLOT_BASE = 128
SLOT_COUNT = 5

CANDIDATES: dict[str, dict] = {
    "H1": {
        "name": "header slot, id - slot_base",
        "label": "HYPOTHESIS",
        "basis": "The id-to-slot rule is not in the notes. slot_base 128 is an assumption; "
                 "the vbase 0x98FE is conditional (docs/por-ecl-entry-origin-probe.md).",
    },
    "H2": {
        "name": "header slot, id direct",
        "label": "HYPOTHESIS (falsifier)",
        "basis": "Tests whether the id can index the five slots without an offset. Only ids "
                 "0..4 can match.",
    },
    "H3": {
        "name": "raw block offset = id",
        "label": "HYPOTHESIS (weakest)",
        "basis": "The id read as a byte offset into the decoded block. No note supports it.",
    },
    "H4": {
        "name": "vaddr = id under vbase",
        "label": "HYPOTHESIS (falsifier)",
        "basis": "Treats the id as a vaddr. A small id under 0x98FE wraps to an offset past "
                 "the block, so every id should be out-of-block.",
    },
}

# Plausibility by mnemonic only. Not evidence that the opcode changes the view or colour.
DISPLAY_OPS = {
    0x0E: "PICTURE draws a picture into the view area",
    0x11: "PRINT writes text on the screen",
    0x12: "PRINTCLEAR clears the text area, then writes text",
    0x31: "SPRITE_OFF turns off a sprite",
    0x33: "PRINT_RETURN writes text and returns",
    0x3D: "CLEAR_BOX clears a screen box; a fill could leave a colour",
    0x21: "LOAD_FILES loads files, which could include view art",
    0x37: "LOAD_PIECES loads wall art pieces for the view",
}
STORE_OPS = {
    0x04: "ADD writes a variable",
    0x05: "SUBTRACT writes a variable",
    0x06: "DIVIDE writes a variable",
    0x07: "MULTIPLY writes a variable",
    0x08: "RANDOM writes a variable",
    0x09: "SAVE writes a variable; the target is not decoded here",
    0x2A: "GETTABLE writes a variable from a table",
    0x2F: "AND writes a variable",
    0x30: "OR writes a variable",
    0x35: "SAVE_TABLE writes a table",
}
NO_SEMANTICS_OPS = {
    0x1F: "UNKNOWN_1F has no known semantics; it can be neither ruled in nor out",
}
BLOCK_SWITCH_OPS = {
    0x20: "NEWECL switches to another ECL block",
}

NOT_CLAIMED = [
    "no id-to-offset mapping: H1-H4 are hypotheses, and none is established",
    "no control flow: each walk is linear from its candidate offset",
    "no opcode semantics; mnemonics are GoldBox-derived labels",
    "no colour or view effect of any opcode; flags are plausibility by mnemonic",
    "no runtime reachability, no accepted or playable text, no FRUA event mapping",
]

NOT_ESTABLISHED = [
    "that plane-2 values are event ids, or that any ECL block is keyed by them",
    "that the slot_base 128 for H1 is the game's id origin",
    "that the header slots are the only entry table the game reads for event ids",
    "that the conditional vbase 0x98FE is the game's (see docs/por-ecl-entry-origin-probe.md)",
    "that the spec-menus framing is the game's framing (census-supported, not proven)",
]


def parse_ids(text: str) -> list[int]:
    """'128-141' or '128,130,137' -> sorted unique ints. Refuses anything else."""
    out: set[int] = set()
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if "-" in part:
                a, b = part.split("-", 1)
                lo, hi = int(a, 0), int(b, 0)
                if lo > hi or hi - lo > 4096:
                    raise _bad_ids(text)
                out.update(range(lo, hi + 1))
            else:
                out.add(int(part, 0))
        except ValueError:
            raise _bad_ids(text)
    if not out:
        raise _bad_ids(text)
    return sorted(out)


def _bad_ids(text: str) -> E.EclError:
    return E.EclError("bad id list %r (use 128-141 or 128,130)" % text)


def _hex(v: Optional[int]) -> Optional[str]:
    return None if v is None else "0x%04X" % v


def _op_view(d: dict) -> dict:
    v = {"code": "0x%02X" % d["code"], "high": d["high"], "size": d["size"]}
    if "val" in d:
        v["val"] = d["val"]
        v["word"] = d["word"]
    if "string_len" in d:
        v["string_len"] = d["string_len"]
    rec = d.get("por_decoded")
    if rec is not None:
        v["candidate_status"] = rec["status"]
        if rec["status"] in ("candidate", "empty"):
            v["candidate_text"] = rec.get("candidate_text", "")
    return v


def _op_text(v: dict) -> str:
    if v["code"] == "0x80":
        txt = v.get("candidate_text")
        if txt is None:
            return "str(%d) [%s]" % (v.get("string_len", 0), v.get("candidate_status", "none"))
        return "str(%d) %r" % (v.get("string_len", 0), txt)
    s = "%s:%d" % (v["code"], v["high"])
    if "val" in v:
        s += " val=%d word=%d" % (v["val"], v["word"])
    return s


def _inst_view(i: E.Instruction) -> dict:
    return {
        "offset": i.offset,
        "offset_hex": _hex(i.offset),
        "opcode": "0x%02X" % i.opcode,
        "mnemonic": i.mnemonic,
        "length": i.length,
        "operands": [_op_view(d) for d in i.operands],
        "count_operands": [_op_view(d) for d in i.count_operands],
    }


def _flag(opcode: int) -> Optional[tuple[str, str]]:
    if opcode in DISPLAY_OPS:
        return "display", DISPLAY_OPS[opcode]
    if opcode in STORE_OPS:
        return "store", STORE_OPS[opcode]
    if opcode in NO_SEMANTICS_OPS:
        return "no-semantics", NO_SEMANTICS_OPS[opcode]
    if opcode in BLOCK_SWITCH_OPS:
        return "block-switch", BLOCK_SWITCH_OPS[opcode]
    return None


def _contains_target(i: E.Instruction, target: str) -> bool:
    for d in i.operands + i.count_operands:
        rec = d.get("por_decoded")
        if rec and target in rec.get("candidate_text", ""):
            return True
    return False


def walk_from(block: bytes, start: int) -> tuple[list[E.Instruction], E.Stop]:
    """Linear spec-menus walk that begins at block offset ``start``.

    Reuses the decoder's walk unchanged: the header is replaced by the 22 bytes of the
    original block, followed by ``block[start:]``, so the walk begins at ``start``.
    Instruction offsets are shifted back to block coordinates. Reads only go forward, so
    the copy is exact for every decoded byte. ``start`` must be >= 22 and < len(block).
    """
    if start == HEADER_LEN:
        insts, _, stop = E.walk_block(block, FRAMING, por_strings=True)
        return insts, stop
    sub = block[:HEADER_LEN] + block[start:]
    insts, _, stop = E.walk_block(sub, FRAMING, por_strings=True)
    shift = start - HEADER_LEN
    for i in insts:
        i.offset += shift
    stop.offset += shift
    return insts, stop


def resolve_candidate(cand: str, ident: int, header: dict, block_len: int,
                      vbase: int, slot_base: int) -> dict:
    """Map one id to a block offset under one HYPOTHESIS. Returns status and offset."""
    slot: Optional[int] = None
    offset: Optional[int] = None
    if cand in ("H1", "H2"):
        slot = ident - slot_base if cand == "H1" else ident
        if 0 <= slot < SLOT_COUNT:
            vaddr = header["pointers"][slot]["vaddr"]
            offset = (vaddr - vbase) & 0xFFFF if cand == "H1" else None
            if cand == "H2":
                return {"slot": slot, "offset": None, "status": "slot-only",
                        "basis": "id indexes header slot %d; the slot holds a vaddr, not an offset"
                                 % slot}
        else:
            return {"slot": None, "offset": None, "status": "no-entry",
                    "basis": "index %d is outside the five header slots 0..4" % slot}
    elif cand == "H3":
        offset = ident
    elif cand == "H4":
        offset = (ident - vbase) & 0xFFFF
    else:
        raise E.EclError("unknown candidate %r" % cand)
    if offset is None:
        return {"slot": slot, "offset": None, "status": "no-entry", "basis": "no offset"}
    if offset < HEADER_LEN:
        status = "in-header"
    elif offset >= block_len:
        status = "out-of-block"
    else:
        status = "walked"
    return {"slot": slot, "offset": offset, "status": status, "basis": CANDIDATES[cand]["basis"]}


def candidate_result(block: bytes, header: dict, cand: str, ident: int, vbase: int,
                     slot_base: int, window: int, linear_starts: set[int], target: str) -> dict:
    res = resolve_candidate(cand, ident, header, len(block), vbase, slot_base)
    out = {"slot": res["slot"], "offset": res["offset"], "offset_hex": _hex(res["offset"]),
           "status": res["status"]}
    if res["status"] != "walked":
        out.update({"window": [], "window_opcodes": [], "target_in_window": False,
                    "target_instruction_index": None, "walk_stop": None, "flags": [],
                    "linear_start": None})
        return out
    off = res["offset"]
    out["linear_start"] = off in linear_starts
    insts, stop = walk_from(block, off)
    head = insts[:window]
    hit = next((k for k, i in enumerate(insts) if _contains_target(i, target)), None)
    flags = []
    for i in head:
        f = _flag(i.opcode)
        if f is not None:
            flags.append({"offset": i.offset, "offset_hex": _hex(i.offset),
                          "opcode": "0x%02X" % i.opcode, "mnemonic": i.mnemonic,
                          "class": f[0], "reason": f[1]})
    out.update({
        "window": [_inst_view(i) for i in head],
        "window_opcodes": sorted({"0x%02X" % i.opcode for i in head}),
        "target_in_window": hit is not None and hit < window,
        "target_instruction_index": hit,
        "walk_stop": {"kind": stop.kind, "offset": stop.offset, "offset_hex": _hex(stop.offset),
                      "opcode": None if stop.opcode is None else "0x%02X" % stop.opcode},
        "flags": flags,
    })
    return out


def group_name(ident: int, dark: list[int], control: list[int]) -> str:
    if ident in dark:
        return "dark"
    if ident in control:
        return "control"
    return "other"


def group_summary(entries: list[dict], cand: str, dark: list[int], control: list[int]) -> dict:
    dark_ops: set[str] = set()
    ctrl_ops: set[str] = set()
    dark_flags: dict[str, dict] = {}
    for e in entries:
        c = e["candidates"][cand]
        if e["group"] == "dark":
            dark_ops |= set(c["window_opcodes"])
            for f in c["flags"]:
                dark_flags.setdefault(f["opcode"], {"mnemonic": f["mnemonic"], "class": f["class"],
                                                    "reason": f["reason"], "ids": []})
                dark_flags[f["opcode"]]["ids"].append(e["id"])
        elif e["group"] == "control":
            ctrl_ops |= set(c["window_opcodes"])
    return {
        "dark_ids_walked": [e["id"] for e in entries
                            if e["group"] == "dark" and e["candidates"][cand]["status"] == "walked"],
        "control_ids_walked": [e["id"] for e in entries
                               if e["group"] == "control"
                               and e["candidates"][cand]["status"] == "walked"],
        "dark_opcodes": sorted(dark_ops),
        "control_opcodes": sorted(ctrl_ops),
        "dark_only_opcodes": sorted(dark_ops - ctrl_ops),
        "control_only_opcodes": sorted(ctrl_ops - dark_ops),
        "dark_flagged": [dict(opcode=k, **v) for k, v in sorted(dark_flags.items())],
    }


def run(source: bytes, source_name: str, block_id: Optional[int], index: Optional[int],
        ids: list[int], window: int, vbase: int, slot_base: int,
        dark: list[int], control: list[int], target: str) -> dict:
    entries_toc, data_base = E.parse_dax(source)
    entry = E.select_entry(entries_toc, block_id, index)
    comp = source[data_base + entry.data_offset:data_base + entry.data_offset + entry.comp_size]
    block = E.rle_decode(comp, entry.raw_size)
    header = E.parse_header(block)
    full, _, full_stop = E.walk_block(block, FRAMING, por_strings=True)
    linear_starts = {i.offset for i in full}
    target_loci = [{"offset": i.offset, "offset_hex": _hex(i.offset), "instruction_index": k}
                   for k, i in enumerate(full) if _contains_target(i, target)]
    prelude = list(block[:HEADER_LEN])
    rows = []
    for ident in ids:
        cands = {c: candidate_result(block, header, c, ident, vbase, slot_base, window,
                                     linear_starts, target) for c in CANDIDATES}
        hits = [k for k, b in enumerate(prelude) if b == ident]
        rows.append({"id": ident, "id_hex": "0x%02X" % ident,
                     "group": group_name(ident, dark, control),
                     "prelude_hits": hits, "candidates": cands})
    summaries = {c: group_summary(rows, c, dark, control) for c in CANDIDATES}
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": "por_ecl_entry_table/1",
        "status": STATUS,
        "playable": False,
        "accepted": False,
        "runtime_verified": False,
        "source": {"file": source_name, "sha256": hashlib.sha256(source).hexdigest(),
                   "size": len(source)},
        "block": {"toc_index": entry.index, "block_id": entry.block_id,
                  "raw_size": entry.raw_size, "comp_size": entry.comp_size,
                  "length": len(block), "header_length": HEADER_LEN,
                  "magic": "0x%04X" % header["magic"],
                  "pointers": [{"slot": p["slot"], "segment": "0x%04X" % p["segment"],
                                "vaddr": p["vaddr"], "vaddr_hex": _hex(p["vaddr"]),
                                "offset_under_vbase": (p["vaddr"] - vbase) & 0xFFFF}
                               for p in header["pointers"]]},
        "prelude": {"length": HEADER_LEN, "bytes_hex": " ".join("%02X" % b for b in prelude)},
        "framing": FRAMING,
        "vbase": {"value": vbase, "value_hex": _hex(vbase),
                  "label": "conditional (docs/por-ecl-entry-origin-probe.md)"
                  if vbase == E.POR_VBASE else "user-supplied"},
        "slot_base": slot_base,
        "window": window,
        "ids": ids,
        "dark": dark,
        "control": control,
        "candidates": [dict(id=c, **{k: v for k, v in CANDIDATES[c].items()})
                       for c in CANDIDATES],
        "target": {"text": target, "linear_locations": target_loci,
                   "matched_on": "candidate text of a 0x80 operand (6-bit codec, not accepted text)"},
        "linear_walk": {"stop": {"kind": full_stop.kind, "offset": full_stop.offset,
                                 "opcode": None if full_stop.opcode is None
                                 else "0x%02X" % full_stop.opcode},
                        "instruction_count": len(full)},
        "entries": rows,
        "group_summary": summaries,
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_md(doc: dict) -> str:
    L = []
    L.append("# Pool of Radiance ECL entry table probe (%s, playable: false)" % STATUS)
    L.append("")
    L.append("Source `%s` (SHA-256 `%s`), TOC index %d, block id %d, length %d. Framing `%s`. "
             "vbase %s (%s). Window %d instructions. Linear walks only; no control flow."
             % (doc["source"]["file"], doc["source"]["sha256"], doc["block"]["toc_index"],
                doc["block"]["block_id"], doc["block"]["length"], doc["framing"],
                doc["vbase"]["value_hex"], doc["vbase"]["label"], doc["window"]))
    L.append("")
    L.append("Header pointers: " + ", ".join(
        "slot %d %s (offset %s under vbase)" % (p["slot"], p["vaddr_hex"],
                                               "0x%04X" % p["offset_under_vbase"])
        for p in doc["block"]["pointers"]))
    L.append("")
    L.append("Prelude (22 bytes): `%s`" % doc["prelude"]["bytes_hex"])
    L.append("")
    L.append("Target `%s`: linear locations %s" % (
        doc["target"]["text"],
        ", ".join("%s (index %d)" % (t["offset_hex"], t["instruction_index"])
                  for t in doc["target"]["linear_locations"]) or "none"))
    L.append("")
    L.append("## Candidates (all HYPOTHESIS)")
    L.append("")
    L.append("| Id | Name | Label | Basis |")
    L.append("|---|---|---|---|")
    for c in doc["candidates"]:
        L.append("| %s | %s | %s | %s |" % (c["id"], _md(c["name"]), _md(c["label"]), _md(c["basis"])))
    L.append("")
    L.append("## Per id")
    L.append("")
    L.append("Cells: status, offset, and whether the target is among the first %d instructions "
             "(`yes`/`no`). Window opcodes follow." % doc["window"])
    L.append("")
    L.append("| Id | Group | Prelude hits | H1 slot | H2 | H3 raw | H4 vaddr |")
    L.append("|---|---|---|---|---|---|---|")
    for e in doc["entries"]:
        def cell(c: str) -> str:
            r = e["candidates"][c]
            if r["status"] != "walked":
                return _md(r["status"])
            return "walked %s, target %s, ops %s" % (
                r["offset_hex"], "yes" if r["target_in_window"] else "no",
                ",".join(r["window_opcodes"]) or "-")
        L.append("| %d | %s | %s | %s | %s | %s | %s |" % (
            e["id"], e["group"], ",".join(str(h) for h in e["prelude_hits"]) or "-",
            cell("H1"),
            _md(e["candidates"]["H2"]["status"]) if e["candidates"]["H2"]["status"] != "walked"
            else cell("H2"),
            cell("H3"), cell("H4")))
    L.append("")
    L.append("## H1 windows (header slot, id - %d)" % doc["slot_base"])
    L.append("")
    for e in doc["entries"]:
        r = e["candidates"]["H1"]
        if r["status"] != "walked":
            continue
        L.append("### id %d (%s), %s, slot %s, linear start: %s, walk stop %s %s"
                 % (e["id"], e["group"], r["offset_hex"], r["slot"], r["linear_start"],
                    r["walk_stop"]["kind"], r["walk_stop"]["offset_hex"]))
        L.append("")
        if not r["window"]:
            L.append("(no instructions)")
        for k, ins in enumerate(r["window"]):
            ops = "; ".join(_op_text(o) for o in ins["operands"] + ins["count_operands"])
            L.append("%d. %s %s %s" % (k, ins["offset_hex"], ins["opcode"] + " " + ins["mnemonic"],
                                       _md(ops)))
        L.append("")
    L.append("## Group summary (opcodes in each id's window)")
    L.append("")
    for c in CANDIDATES:
        s = doc["group_summary"][c]
        L.append("- %s: dark walked %s; control walked %s. Dark-only opcodes: %s. Control-only: %s."
                 % (c, s["dark_ids_walked"] or "none", s["control_ids_walked"] or "none",
                    ", ".join(s["dark_only_opcodes"]) or "none",
                    ", ".join(s["control_only_opcodes"]) or "none"))
        for f in s["dark_flagged"]:
            L.append("  - dark flag %s %s (%s): %s; ids %s" % (
                f["opcode"], f["mnemonic"], f["class"], _md(f["reason"]),
                ",".join(str(i) for i in f["ids"])))
    L.append("")
    L.append("## Not claimed")
    L.append("")
    for n in doc["not_claimed"]:
        L.append("- " + n)
    L.append("")
    L.append("## Not established")
    L.append("")
    for n in doc["not_established"]:
        L.append("- " + n)
    L.append("")
    return "\n".join(L)


def resolve_source(dax: Optional[str], install: Optional[str], ecl: Optional[int]) -> Path:
    return E.resolve_source(dax, install, ecl)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL entry table probe "
                                             "(hypothesis, playable: false).")
    ap.add_argument("--dax", help="explicit path to an ECL DAX file")
    ap.add_argument("--install", help="PoR install folder (ECL<n>.DAX here or in POOLRAD/)")
    ap.add_argument("--ecl", type=int, help="ECL archive number with --install (1..8)")
    ap.add_argument("--block", type=int, help="block id (must be unique in the TOC)")
    ap.add_argument("--index", type=int, help="TOC index (required when the id repeats)")
    ap.add_argument("--ids", default="128-141", help="ids to probe, e.g. 128-141 or 128,130 (default 128-141)")
    ap.add_argument("--window", type=int, default=DEFAULT_WINDOW,
                    help="instructions to report per walk (default %d)" % DEFAULT_WINDOW)
    ap.add_argument("--vbase", default=None,
                    help="vbase for H1/H4, hex or decimal (default 0x98FE, conditional)")
    ap.add_argument("--slot-base", type=int, default=DEFAULT_SLOT_BASE,
                    help="H1 maps id to slot id - slot_base (assumption; default %d)" % DEFAULT_SLOT_BASE)
    ap.add_argument("--dark", default=",".join(str(i) for i in DEFAULT_DARK),
                    help="ids in the dark-top-row group (default 129,137,141)")
    ap.add_argument("--control", default=",".join(str(i) for i in DEFAULT_CONTROL),
                    help="control ids (default 128,130)")
    ap.add_argument("--target", default=TARGET_TEXT, help="target text to search for")
    ap.add_argument("-o", "--out", required=True, help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    try:
        if args.window < 1 or args.window > 200:
            raise E.EclError("--window must be 1..200")
        src = resolve_source(args.dax, args.install, args.ecl)
        data = src.read_bytes()
        guards = ([Path(args.install)] if args.install else []) + [src.parent]
        for folder in guards:
            out = E.validate_output_dir(folder, Path(args.out))
        vbase = E.parse_vbase(args.vbase) if args.vbase is not None else E.POR_VBASE
        if vbase is None:
            raise E.EclError("bad --vbase")
        ids = parse_ids(args.ids)
        dark = parse_ids(args.dark)
        control = parse_ids(args.control)
        doc = run(data, src.name, args.block, args.index, ids, args.window, vbase,
                  args.slot_base, dark, control, args.target)
    except E.EclError as exc:
        print("por_ecl_entry_table: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    print("wrote %s and %s (%s, playable=false); ids %d"
          % (JSON_NAME, MD_NAME, STATUS, len(doc["ids"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
