#!/usr/bin/env python3
"""Pool of Radiance ECL menu walk: read-only, HYPOTHESIS, playable: false.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.
This tool walks one ECL block from byte 22 with the decoder's own framing
(``tools/por_ecl.py``, ``walk_block``) under the ``spec-menus`` framing, which
decodes the menu opcodes 0x15 VERTICAL_MENU and 0x2B HORIZONTAL_MENU with a
count-driven operand layout, and under the ``conservative`` framing, which stops
at those opcodes. For each instruction it reports the offset, opcode, mnemonic
and operand list. For each menu it reports the decoded item count and the item
strings (candidate text from the PoR 6-bit codec, not accepted text). It also
reports where and why each walk stops, and how far the walk got as a share of
the block length.

It assigns NO semantics. Branches are listed as the decoder sees them (GOTO,
GOSUB, ON_GOTO, ON_GOSUB edges with raw target vaddrs); control flow, menu
choice meaning and runtime reachability are not established.

Inputs: an explicit ``ECL<n>.DAX`` (``--dax``) or ``ECL<n>.DAX`` in a PoR install
folder or its ``POOLRAD`` subfolder (``--install DIR --ecl N``). The source is
opened read-only; nothing is written under it. Outputs go to ``-o OUT`` (under
``data/`` when inside the repository), as ``por_ecl_menu_walk.json`` (schema
``openua.por-ecl-menu-walk`` v1) and ``por_ecl_menu_walk.md``. Output has no
absolute paths and no timestamps.

Usage:
  python tools/por_ecl_menu_walk.py --install "PATH/TO/POOLRAD" --ecl 1 --block 18 \\
      -o data/work/por-ecl-menu-walk/ecl1-18 --expect "STRIDE BOLDLY FORWARD!" \\
      --expect "DISGUISE PARTY AS MONSTERS." --expect "SNEAK, REMAINING UNSEEN"

Exit: 0 written; 2 named refusal (bad container, bad block, unsafe output, bad args).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

TOOLS = Path(__file__).resolve().parent
sys.path.insert(0, str(TOOLS))

import por_ecl as E  # noqa: E402

SCHEMA = "openua.por-ecl-menu-walk"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
HEADER_LEN = E.ECL_HEADER_LEN
JSON_NAME = "por_ecl_menu_walk.json"
MD_NAME = "por_ecl_menu_walk.md"
PRIMARY = "spec-menus"
COMPARE = "conservative"

STOP_WHY = {
    "end-of-block": "the walk consumed every byte of the block",
    "unknown-opcode": "the byte at the stop is not in the decoder's opcode table (data, a "
                      "framing gap, or an opcode the table lacks); its length is unknown, so "
                      "the walk cannot go on",
    "truncated-operand": "an operand, or a count-driven menu item, runs past the end of the block",
    "ambiguous-count": "a count-driven menu's count operand is not a literal (codes 0x00 or "
                       "0x02), so the item count is unknown",
    "ambiguous-framing": "the conservative framing refuses to walk a menu opcode (0x15, 0x2B)",
}

NOT_CLAIMED = [
    "no opcode semantics (mnemonics are the decoder's GoldBox-derived labels)",
    "no control flow: branch edges are listed, not followed; the walk is linear from byte 22",
    "no meaning of menu choices, no selector or result handling",
    "no runtime reachability, no on-screen binding of an item to a game action",
    "no accepted or playable text; item strings are candidate decodes only",
    "no FRUA event mapping and no module generation",
]

NOT_ESTABLISHED = [
    "that the spec-menus count-driven framing is the game's framing (it is a census-supported reading)",
    "that the items are the choices the player sees, or in the same order",
    "where the walk goes after a branch, or whether the instructions after a stop are code",
    "that a branch target resolves to an instruction start (no vbase is applied here)",
]


def _hex(v: int) -> str:
    return "0x%02X" % v


def _operand_view(o: dict) -> dict:
    v = {"offset": o["offset"], "code": _hex(o["code"]), "high": o["high"], "size": o["size"]}
    if "val" in o:
        v["val"] = o["val"]
        v["word"] = o["word"]
    if "string_len" in o:
        v["string_len"] = o["string_len"]
    rec = o.get("por_decoded")
    if rec is not None:
        v["candidate_status"] = rec["status"]
        if "candidate_text" in rec:
            v["candidate_text"] = rec["candidate_text"]
    return v


def _inst_view(i: E.Instruction) -> dict:
    return {
        "offset": i.offset,
        "opcode": i.opcode,
        "opcode_hex": _hex(i.opcode),
        "mnemonic": i.mnemonic,
        "length": i.length,
        "operands": [_operand_view(o) for o in i.operands],
        "count_operands": [_operand_view(o) for o in i.count_operands],
    }


def _menu_view(i: E.Instruction) -> Optional[dict]:
    """Decoded item count and item strings for a 0x15 or 0x2B under the spec framing."""
    if i.opcode not in E.SPEC_MENU_FRAMING:
        return None
    _, wordset, count_at = E.SPEC_MENU_FRAMING[i.opcode]
    src = i.operands[count_at]
    count = src["word"] if src["code"] == 0x02 else src["high"]
    prompts = [{"operand_index": k, "candidate_text": o["por_decoded"].get("candidate_text")}
               for k, o in enumerate(i.operands) if o["code"] == E.STRING_CODE]
    items = []
    for o in i.count_operands:
        rec = o.get("por_decoded", {})
        items.append({"offset": o["offset"], "string_len": o.get("string_len"),
                      "candidate_status": rec.get("status"),
                      "candidate_text": rec.get("candidate_text")})
    return {
        "offset": i.offset,
        "opcode_hex": _hex(i.opcode),
        "mnemonic": i.mnemonic,
        "fixed_operands": wordset,
        "count_operand_index": count_at,
        "count_code": _hex(src["code"]),
        "count_value": count,
        "item_count": len(items),
        "count_matches_items": len(items) == count,
        "prompts": prompts,
        "items": items,
        "item_texts": [it["candidate_text"] for it in items],
    }


def _stop_view(stop: E.Stop, block_len: int) -> dict:
    return {
        "kind": stop.kind,
        "offset": stop.offset,
        "opcode_hex": None if stop.opcode is None else _hex(stop.opcode),
        "detail": stop.detail,
        "why": STOP_WHY.get(stop.kind, "unrecognised stop kind"),
        "is_end_of_block": stop.kind == "end-of-block",
        "distance": _distance(stop.offset, block_len),
    }


def _distance(end: int, block_len: int) -> dict:
    walked = end - HEADER_LEN
    return {
        "walk_end_offset": end,
        "walked_bytes": walked,
        "block_length": block_len,
        "share_of_block_length": round(walked / block_len, 4) if block_len else 0.0,
        "unwalked_bytes": block_len - end,
    }


def walk_view(block: bytes, framing: str) -> dict:
    insts, edges, stop = E.walk_block(block, framing, por_strings=True)
    end = stop.offset
    decoded = sum(i.length for i in insts)
    if decoded != end - HEADER_LEN:
        raise E.EclError("internal: decoded length %d does not match walk end %d"
                         % (decoded, end))
    return {
        "framing": framing,
        "instructions": [_inst_view(i) for i in insts],
        "instruction_count": len(insts),
        "edges": [{"source": e.source, "kind": e.kind, "target_vaddr": e.target_vaddr,
                   "indirect": e.indirect, "operand_offset": e.operand_offset} for e in edges],
        "stop": _stop_view(stop, len(block)),
        "menus": [m for m in (_menu_view(i) for i in insts) if m is not None],
    }


def _after_menus(spec: dict) -> list[dict]:
    """The next instructions after each menu in the spec walk (linear, not control flow)."""
    insts = spec["instructions"]
    out = []
    for m in spec["menus"]:
        idx = next(k for k, i in enumerate(insts) if i["offset"] == m["offset"])
        nxt = insts[idx + 1: idx + 9]
        out.append({"menu_offset": m["offset"], "next": [
            {"offset": i["offset"], "mnemonic": i["mnemonic"], "opcode_hex": i["opcode_hex"]}
            for i in nxt]})
    return out


def _histogram_after_first_menu(spec: dict) -> list[dict]:
    if not spec["menus"]:
        return []
    first = spec["menus"][0]["offset"]
    c = Counter(i["mnemonic"] for i in spec["instructions"] if i["offset"] > first)
    return [{"mnemonic": k, "count": v} for k, v in sorted(c.items(), key=lambda kv: (-kv[1], kv[0]))]


def _branches(spec: dict) -> list[dict]:
    return [e for e in spec["edges"]]


def _prefix_identical(a: dict, b: dict) -> bool:
    """True when the conservative walk is a prefix of the spec walk (same offset, opcode, length)."""
    ca = [(i["offset"], i["opcode"], i["length"]) for i in a["instructions"]]
    sb = [(i["offset"], i["opcode"], i["length"]) for i in b["instructions"]]
    return sb[:len(ca)] == ca


def _expect_check(menus: list[dict], expect: list[str]) -> Optional[dict]:
    if not expect:
        return None
    rows = []
    for m in menus:
        texts = m["item_texts"]
        rows.append({
            "menu_offset": m["offset"],
            "expected_count": len(expect),
            "item_count": len(texts),
            "in_order": texts == expect,
            "same_set": sorted(t or "" for t in texts) == sorted(expect),
            "per_position": [t == e for t, e in zip(texts, expect)],
        })
    return {"expected": expect, "menus": rows}


def run(source: bytes, source_name: str, block_id: Optional[int], index: Optional[int],
        expect: list[str]) -> dict:
    entries, data_base = E.parse_dax(source)
    entry = E.select_entry(entries, block_id, index)
    comp = source[data_base + entry.data_offset:data_base + entry.data_offset + entry.comp_size]
    block = E.rle_decode(comp, entry.raw_size)
    header = E.parse_header(block)
    spec = walk_view(block, PRIMARY)
    cons = walk_view(block, COMPARE)
    n = len(block)
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "accepted": False,
        "runtime_verified": False,
        "source": {"file": source_name, "sha256": hashlib.sha256(source).hexdigest(),
                   "size": len(source)},
        "block": {"toc_index": entry.index, "block_id": entry.block_id,
                  "raw_size": entry.raw_size, "comp_size": entry.comp_size,
                  "length": n, "header_length": HEADER_LEN,
                  "magic": "0x%04X" % header["magic"],
                  "segments_all_expected": header["segment_all_expected"]},
        "primary_framing": PRIMARY,
        "spec_menus": spec,
        "conservative": {
            "framing": COMPARE,
            "instruction_count": cons["instruction_count"],
            "stop": cons["stop"],
            "prefix_of_spec_walk": _prefix_identical(cons, spec),
        },
        "menus": spec["menus"],
        "after_menus": _after_menus(spec),
        "histogram_after_first_menu": _histogram_after_first_menu(spec),
        "branch_edges": _branches(spec),
        "expect": _expect_check(spec["menus"], expect),
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
        "block_length": n,
    }


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _op_summary(o: dict) -> str:
    if o["code"] == "0x80":
        txt = o.get("candidate_text")
        body = "'%s'" % txt if txt is not None else "(%s)" % o.get("candidate_status", "?")
        return "str %dB %s" % (o.get("string_len", 0), body)
    if "val" in o:
        return "%s:%02X:%02X" % (o["code"][2:], o["high"], o["val"])
    return "%s:%02X" % (o["code"][2:], o["high"])


def render_md(doc: dict) -> str:
    spec, cons = doc["spec_menus"], doc["conservative"]
    stop, cstop = spec["stop"], cons["stop"]
    L = []
    a = L.append
    a("# Pool of Radiance ECL menu walk (%s)" % doc["schema"])
    a("")
    a("**Status: HYPOTHESIS. `playable: false`. `accepted: false`. `runtime_verified: false`.** "
      "Linear walk from byte 22 with the decoder's framing. No control flow, no semantics.")
    a("")
    a("- source: `%s` (sha256 `%s`, %d bytes)" % (doc["source"]["file"], doc["source"]["sha256"],
                                                doc["source"]["size"]))
    a("- block: TOC index %d, block id %d, length %d bytes (header %d)"
      % (doc["block"]["toc_index"], doc["block"]["block_id"], doc["block"]["length"],
         doc["block"]["header_length"]))
    a("")
    a("## Walk summary")
    a("")
    a("| framing | instructions | stop | stop offset | why | walked bytes | share of block |")
    a("| --- | ---: | --- | ---: | --- | ---: | ---: |")
    for name, inst_count, st in ((PRIMARY, spec["instruction_count"], stop),
                                 (COMPARE, cons["instruction_count"], cstop)):
        d = st["distance"]
        a("| %s | %d | %s%s | %d | %s | %d | %.4f |"
          % (name, inst_count, st["kind"], " (%s)" % st["opcode_hex"] if st["opcode_hex"] else "",
             st["offset"], _md(st["why"]), d["walked_bytes"], d["share_of_block_length"]))
    a("")
    a("The conservative walk is a prefix of the spec walk: **%s**."
      % ("yes" if cons["prefix_of_spec_walk"] else "no"))
    a("")
    a("Stop detail (spec): `%s`" % _md(stop["detail"]))
    a("")
    a("## Menus (spec-menus framing)")
    a("")
    if not doc["menus"]:
        a("No menu decoded.")
    else:
        a("| offset | opcode | fixed operands | count (operand, value) | items | count matches | items (candidate text) |")
        a("| ---: | --- | ---: | --- | ---: | --- | --- |")
        for m in doc["menus"]:
            a("| %d | %s %s | %d | %d, %d | %d | %s | %s |"
              % (m["offset"], m["opcode_hex"], m["mnemonic"], m["fixed_operands"],
                 m["count_operand_index"], m["count_value"], m["item_count"],
                 "yes" if m["count_matches_items"] else "no",
                 _md("; ".join("%d: %s" % (it["offset"], it["candidate_text"])
                               for it in m["items"]))))
        if doc["expect"]:
            rows = doc["expect"]["menus"]
            hit = [r for r in rows if r["same_set"] or any(r["per_position"])]
            a("")
            a("Expected strings (from the caller, `--expect`): " + _md(doc["expect"]["expected"]))
            a("")
            a("%d of %d menus share an expected item; the rest share none." % (len(hit), len(rows)))
            for r in hit:
                a("")
                a("- menu @%d: in order %s, same set %s, per position %s"
                  % (r["menu_offset"], r["in_order"], r["same_set"], r["per_position"]))
    a("")
    a("## What follows the menus")
    a("")
    for af in doc["after_menus"]:
        a("- after menu @%d: %s" % (af["menu_offset"],
                                     ", ".join("@%d %s" % (x["offset"], x["mnemonic"]) for x in af["next"])
                                     or "(walk ends)"))
    a("")
    a("Mnemonic counts after the first menu: " + (", ".join(
        "%s %d" % (h["mnemonic"], h["count"]) for h in doc["histogram_after_first_menu"]) or "none"))
    a("")
    a("Branch edges in the spec walk (raw target vaddr; no base applied):")
    a("")
    if not doc["branch_edges"]:
        a("none")
    else:
        a("| source | kind | target vaddr | indirect |")
        a("| ---: | --- | --- | --- |")
        for e in doc["branch_edges"]:
            tv = "-" if e["target_vaddr"] is None else "0x%04X" % e["target_vaddr"]
            a("| %d | %s | %s | %s |" % (e["source"], e["kind"], tv, e["indirect"]))
    a("")
    a("## Instruction listing (spec-menus, from byte 22)")
    a("")
    a("Operands: `code:high[:val]`, `str NB 'text'` for an inline string (candidate text, not accepted).")
    a("")
    a("| offset | opcode | mnemonic | len | operands | count operands |")
    a("| ---: | --- | --- | ---: | --- | --- |")
    for i in spec["instructions"]:
        a("| %d | %s | %s | %d | %s | %s |"
          % (i["offset"], i["opcode_hex"], i["mnemonic"], i["length"],
             _md(" ; ".join(_op_summary(o) for o in i["operands"])),
             _md(" ; ".join(_op_summary(o) for o in i["count_operands"]))))
    a("")
    a("Stop: %s at %d (%s). %s" % (stop["kind"], stop["offset"],
                                    stop["opcode_hex"] or "no opcode", stop["why"]))
    a("")
    a("## Not claimed")
    a("")
    for x in doc["not_claimed"]:
        a("- " + x)
    a("")
    a("## Not established")
    a("")
    for x in doc["not_established"]:
        a("- " + x)
    a("")
    return "\n".join(L) + "\n"


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def resolve_source(dax: Optional[str], install: Optional[str], ecl: Optional[int]) -> Path:
    return E.resolve_source(dax, install, ecl)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL menu walk (hypothesis, playable: false).")
    ap.add_argument("--dax", help="explicit path to an ECL DAX file")
    ap.add_argument("--install", help="PoR install folder (ECL<n>.DAX here or in POOLRAD/)")
    ap.add_argument("--ecl", type=int, help="ECL archive number with --install (1..8)")
    ap.add_argument("--block", type=int, help="block id (must be unique in the TOC)")
    ap.add_argument("--index", type=int, help="TOC index (required when the id repeats)")
    ap.add_argument("--expect", action="append", default=[],
                    help="expected item text (repeatable); compared with the candidate item strings")
    ap.add_argument("-o", "--out", required=True, help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    try:
        src = resolve_source(args.dax, args.install, args.ecl)
        data = src.read_bytes()
        # Refuse an output inside the install folder (the --install path, not only the
        # file), and inside the folder holding the source (POOLRAD when --install is its parent).
        guards = ([Path(args.install)] if args.install else []) + [src.parent]
        for folder in guards:
            out = E.validate_output_dir(folder, Path(args.out))
        doc = run(data, src.name, args.block, args.index, args.expect)
    except E.EclError as exc:
        print("por_ecl_menu_walk: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    s = doc["spec_menus"]["stop"]
    print("wrote %s and %s (%s, playable=false); spec stop %s @%d, menus %d"
          % (JSON_NAME, MD_NAME, STATUS, s["kind"], s["offset"], len(doc["menus"])))
    return 0


if __name__ == "__main__":
    sys.exit(main())
