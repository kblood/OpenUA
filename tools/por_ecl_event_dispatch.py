#!/usr/bin/env python3
"""Pool of Radiance ECL event-dispatch check (T2.15): HYPOTHESIS, read-only, playable: false.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.

Hypothesis D under test: an ECL entry slot runs on each step, and the script compares the
cell's event id (a game variable) with constants 128..141 through COMPARE / IF_* / ON_GOTO /
GETTABLE, then branches to that event's code. Live evidence (2026-11-20, T2.14): GEO plane-2
values 128, 129, 130, 137 and 141, with the ECL2/20 body loaded, produced ECL2/20 strings.

What this tool does, statically, for one ECL block:
  * walks the block with the decoder's ``spec-menus`` framing from the header end (a LINEAR
    walk, no control flow; ``tools/por_ecl.py``);
  * lists every comparison-like instruction (compare, branch-table, lookup and branch
    mnemonics, as the decoder labels them) with its operands;
  * flags a compare-like instruction when one of its NUMERIC operand slots holds a constant in
    the id range. Only literal operand codes count: 0x00 (imm8, value = high byte) and 0x02
    (imm16, value = word). A 0x80 string operand, a memory reference (0x01, 0x03, 0x7F), a
    runtime pointer (0x81) and an opcode byte are never constants. For ON_GOTO / ON_GOSUB only
    the selector (operand 0) is checked; the count and the entry vaddrs are not comparisons.
    GOTO / GOSUB are listed but never checked, since their operand is a jump target;
  * for each flagged instruction: the walk position, the header entry slot whose linear range
    contains it (conditional base 0x98FE, see docs/por-ecl-entry-origin-probe.md), the next
    instructions, and the first string operand reached after it in walk order;
  * compares that first string with the observed on-screen text, by prefix (``equal``), by
    substring (``contains``) or not at all (``no``).

Pre-registered verdict rule (fixed here, before any run):
  * ``inconclusive`` if the block has no observed id to test;
  * ``contradicted`` if an observed id has NO flagged literal comparison anywhere in the
    linear walk (the constant never appears where D needs it);
  * ``supported`` if every observed id has at least one flagged comparison whose first string
    after it equals the observed text;
  * ``inconclusive`` otherwise.

Limits: linear walks only (no branch edges followed); 28 of 29 retail blocks stop early under
spec-menus (see docs/por-ecl-opcode-ledger.md); the framing is census-supported, not proven;
the entry-slot base 0x98FE is conditional; strings are 6-bit-codec CANDIDATE text.

Inputs: ``--dax`` or ``--install DIR --ecl N`` (ECL<n>.DAX in DIR or DIR/POOLRAD), read only.
Outputs (``-o OUT``): ``por_ecl_event_dispatch.json`` (schema ``openua.por-ecl-event-dispatch``
v1) and ``por_ecl_event_dispatch.md``. Deterministic: no timestamps, no absolute paths.

Usage:
  python tools/por_ecl_event_dispatch.py --install "PATH/TO/POOLRAD" --ecl 2 --block 20 \\
      -o data/work/por-ecl-event-dispatch/ecl2-20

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
import por_ecl_entry_table as T  # noqa: E402

SCHEMA = "openua.por-ecl-event-dispatch"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
FRAMING = "spec-menus"
VBASE = E.POR_VBASE
HEADER_LEN = E.ECL_HEADER_LEN
JSON_NAME = "por_ecl_event_dispatch.json"
MD_NAME = "por_ecl_event_dispatch.md"
DEFAULT_IDS = "128-141"
DEFAULT_NEXT = 6

CLASS_MNEMONICS = {
    "compare": ("COMPARE", "COMPARE_AND", "IF_EQ", "IF_NE", "IF_LT", "IF_GT", "IF_LE", "IF_GE"),
    "table-branch": ("ON_GOTO", "ON_GOSUB"),
    "lookup": ("GETTABLE",),
    "branch": ("GOTO", "GOSUB"),
}
MNEMONIC_CLASS = {m: c for c, ms in CLASS_MNEMONICS.items() for m in ms}

# Operand classes, as used by docs/por-loadpieces-trace.md (decoder codes).
OPERAND_KIND = {
    0x00: "literal-imm8",
    0x02: "literal-imm16",
    0x01: "memory-ref-3byte",
    0x03: "memory-ref-3byte",
    0x7F: "memory-ref-2byte",
    0x81: "runtime-pointer",
    0x80: "string",
}
LITERAL_CODES = (0x00, 0x02)

# Observed on-screen text (user-supplied live evidence, 2026-11-20). Each row:
# (id or None, label, text). The text is the observed prefix; ellipses are dropped.
OBSERVED = {
    (2, 20): [
        (128, "monster-crawling slums", "YOU HAVE ENTERED THE MONSTER-CRAWLING SLUMS OF PHLAN"),
        (129, "orcs arguing", "SEVERAL ORCS ARE ARGUING OVER SOME PAPERS."),
        (130, "goblin instructing", "A HEALTHY-LOOKING GOBLIN IS INSTRUCTING A GROUP OF YOUNG WARRIORS"),
        (137, "large orc snarls", "A LARGE ORC RAISES HIS HEAD AND SNARLS,"),
        (141, "guards intercept", "GUARDS RUN TO INTERCEPT YOU."),
    ],
    (1, 18): [
        (None, "plaza ahead (first up)", "THE PLAZA AHEAD IS CROWDED WITH MONSTERS"),
    ],
}
OBSERVED_IDS_BY_BLOCK_NOTE = {
    (2, 20): "five ids with observed text (live, T2.14)",
    (1, 18): "no id known: the plaza fired on the first `up` in every cell",
}

NOT_CLAIMED = [
    "no control flow: each walk is linear; branch edges are listed, never followed",
    "no opcode semantics; mnemonics are the decoder's GoldBox-derived labels",
    "no mapping from a comparison to a game event, cell, or on-screen result",
    "no runtime reachability, no accepted or playable text, no FRUA event mapping",
]
NOT_ESTABLISHED = [
    "that the plane-2 value is the variable the comparisons read",
    "that the spec-menus framing is the game's framing (census-supported, not proven)",
    "that the conditional base 0x98FE is the game's entry base (docs/por-ecl-entry-origin-probe.md)",
    "that the 6-bit candidate text equals the text the game displays",
    "that the first string after a comparison is the string that comparison selects",
]


def operand_view(d: dict, slot: int, role: str) -> dict:
    code = d["code"]
    kind = OPERAND_KIND.get(code, "unknown-code")
    v = {"slot": slot, "role": role, "code": "0x%02X" % code, "kind": kind, "size": d["size"]}
    if kind == "literal-imm8":
        v["value"] = d["high"]
    elif kind == "literal-imm16":
        v["value"] = d["word"]
    if kind == "string":
        rec = d.get("por_decoded") or {}
        v["string_len"] = d.get("string_len", 0)
        v["candidate_status"] = rec.get("status", "none")
        if rec.get("status") in ("candidate", "empty"):
            v["candidate_text"] = rec.get("candidate_text", "")
    return v


def is_numeric_literal(v: dict) -> bool:
    return v["kind"] in ("literal-imm8", "literal-imm16") and "value" in v


def compare_slots(mnemonic_class: str, operands: list) -> list[int]:
    """Operand slots that are compared values (numeric slots of the compare-like class)."""
    if mnemonic_class in ("compare", "lookup"):
        return list(range(len(operands)))
    if mnemonic_class == "table-branch":
        return [0] if operands else []  # selector only; count and entry vaddrs are not compared
    return []  # branch: the operand is a jump target


def slot_offsets(header: dict, vbase: int) -> list[tuple[int, int]]:
    """(slot index, block offset) for the five header slots under vbase, sorted by offset."""
    out = [(p["slot"], (p["vaddr"] - vbase) & 0xFFFF) for p in header["pointers"]]
    return sorted(out, key=lambda t: (t[1], t[0]))


def entry_slot_range(pos: int, slots: list[tuple[int, int]]) -> dict:
    """The header slot whose linear range [offset, next offset) contains ``pos``."""
    best = None
    for k, off in slots:
        if off <= pos and (best is None or off > best[1]):
            best = (k, off)
    if best is None:
        return {"slot": None, "slot_offset": None, "range_end": None, "label": "before-slots"}
    later = sorted(off for _, off in slots if off > best[1])
    return {"slot": best[0], "slot_offset": best[1],
            "range_end": later[0] if later else None,
            "label": "in-slot"}


def _inst_brief(i: E.Instruction) -> dict:
    ops = []
    for s, d in enumerate(i.operands):
        ops.append(operand_view(d, s, "operand"))
    cnt = []
    for s, d in enumerate(i.count_operands):
        cnt.append(operand_view(d, s, "count-or-entry"))
    return {"offset": i.offset, "offset_hex": "0x%04X" % i.offset, "opcode": "0x%02X" % i.opcode,
            "mnemonic": i.mnemonic, "length": i.length, "operands": ops, "count_operands": cnt}


def first_string_after(insts: list, k: int) -> Optional[dict]:
    """First 0x80 string operand in the instructions after position k (walk order)."""
    for j in range(k + 1, len(insts)):
        i = insts[j]
        for s, d in enumerate(i.operands + i.count_operands):
            if d["code"] != 0x80:
                continue
            rec = d.get("por_decoded") or {}
            if rec.get("status") not in ("candidate", "empty"):
                continue
            return {"instruction_index": j, "offset": i.offset, "offset_hex": "0x%04X" % i.offset,
                    "mnemonic": i.mnemonic, "distance": j - k,
                    "candidate_text": rec.get("candidate_text", "")}
    return None


def match_level(candidate: Optional[str], observed: str) -> str:
    if not candidate:
        return "no"
    key = observed.strip()
    if candidate.startswith(key):
        return "equal"
    if key in candidate:
        return "contains"
    return "no"


def run(source: bytes, source_name: str, block_id: Optional[int], index: Optional[int],
        ids: list[int], nxt: int, vbase: int, observed_rows: list, note: str = "") -> dict:
    entries_toc, data_base = E.parse_dax(source)
    entry = E.select_entry(entries_toc, block_id, index)
    comp = source[data_base + entry.data_offset:data_base + entry.data_offset + entry.comp_size]
    block = E.rle_decode(comp, entry.raw_size)
    header = E.parse_header(block)
    insts, _, stop = E.walk_block(block, FRAMING, por_strings=True)
    slots = slot_offsets(header, vbase)
    id_set = set(ids)

    # Counts over the whole walk.
    class_counts = {c: 0 for c in CLASS_MNEMONICS}
    mnemonic_counts: dict[str, int] = {}
    for i in insts:
        mnemonic_counts[i.mnemonic] = mnemonic_counts.get(i.mnemonic, 0) + 1
        cls = MNEMONIC_CLASS.get(i.mnemonic)
        if cls:
            class_counts[cls] += 1

    # Every compare-like instruction, with its operands.
    listing = []
    flagged = []
    literal_hits_any: dict[str, int] = {}  # id-range literals by mnemonic, any instruction
    for k, i in enumerate(insts):
        cls = MNEMONIC_CLASS.get(i.mnemonic)
        for s, d in enumerate(i.operands):
            v = operand_view(d, s, "operand")
            if is_numeric_literal(v) and v["value"] in id_set:
                literal_hits_any[i.mnemonic] = literal_hits_any.get(i.mnemonic, 0) + 1
        if cls is None:
            continue
        brief = _inst_brief(i)
        slot_idx = compare_slots(cls, i.operands)
        consts = []
        for s in slot_idx:
            v = operand_view(i.operands[s], s, "operand")
            if is_numeric_literal(v) and v["value"] in id_set:
                consts.append({"slot": s, "value": v["value"], "kind": v["kind"]})
        rec = {"walk_index": k, "offset": i.offset, "offset_hex": "0x%04X" % i.offset,
               "mnemonic": i.mnemonic, "class": cls, "instruction": brief,
               "constants": consts, "flagged": bool(consts),
               "entry_slot": entry_slot_range(i.offset, slots)}
        listing.append({"walk_index": k, "offset_hex": rec["offset_hex"], "mnemonic": i.mnemonic,
                        "class": cls, "flagged": bool(consts)})
        if consts:
            rec["next"] = [_inst_brief(x) for x in insts[k + 1:k + 1 + nxt]]
            rec["first_string_after"] = first_string_after(insts, k)
            fs = rec["first_string_after"]
            rec["observed_matches"] = []
            for oid, label, text in observed_rows:
                if oid is not None and oid not in {c["value"] for c in consts}:
                    continue
                level = match_level(fs["candidate_text"] if fs else None, text)
                rec["observed_matches"].append({"id": oid, "label": label, "level": level})
            flagged.append(rec)

    # Where each observed text sits in the walk (any string operand, any instruction).
    observed_locations = []
    for oid, label, text in observed_rows:
        locs = []
        for k, i in enumerate(insts):
            for d in i.operands + i.count_operands:
                if d["code"] != 0x80:
                    continue
                rec = d.get("por_decoded") or {}
                lvl = match_level(rec.get("candidate_text"), text)
                if lvl != "no":
                    locs.append({"walk_index": k, "offset_hex": "0x%04X" % i.offset,
                                 "mnemonic": i.mnemonic, "level": lvl})
        observed_locations.append({"id": oid, "label": label, "text": text, "locations": locs})

    # Per id.
    per_id = []
    for ident in ids:
        obs = [o for o in observed_rows if o[0] == ident]
        occ = [r for r in flagged if any(c["value"] == ident for c in r["constants"])]
        equal = 0
        contains = 0
        for r in occ:
            # An observed row with an id counts for that id only; a row with no id (the ECL1/18
            # plaza) counts for every id that the record compares against.
            const_ids = {c["value"] for c in r["constants"]}
            levels = [m["level"] for m in r["observed_matches"]
                      if m["id"] == ident or (m["id"] is None and ident in const_ids)]
            if "equal" in levels:
                equal += 1
            elif "contains" in levels:
                contains += 1
        per_id.append({
            "id": ident, "id_hex": "0x%02X" % ident,
            "observed_label": obs[0][1] if obs else None,
            "observed_text": obs[0][2] if obs else None,
            "literal_compare_occurrences": len(occ),
            "first_string_equal": equal,
            "first_string_contains": contains,
            "observed_located_in_walk": any(
                ol["locations"] for ol in observed_locations if ol["id"] == ident),
            "walk_indices": [r["walk_index"] for r in occ],
        })

    # Pre-registered verdict.
    tested = [p for p in per_id if p["observed_text"] is not None]
    if not tested:
        verdict, why = "inconclusive", "no observed id for this block (see the block note)"
    elif any(p["literal_compare_occurrences"] == 0 for p in tested):
        missing = [p["id"] for p in tested if p["literal_compare_occurrences"] == 0]
        verdict = "contradicted"
        why = ("no flagged literal comparison for observed id(s) %s anywhere in the linear walk"
               % ", ".join(str(x) for x in missing))
    elif all(p["first_string_equal"] > 0 for p in tested):
        verdict = "supported"
        why = "every observed id has a flagged comparison whose first string after it equals the text"
    else:
        verdict = "inconclusive"
        why = ("every observed id has a flagged comparison, but not every one is followed "
               "by its observed text")

    decoded_end = HEADER_LEN + sum(i.length for i in insts)
    return {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": "por_ecl_event_dispatch/1",
        "status": STATUS,
        "playable": False,
        "accepted": False,
        "runtime_verified": False,
        "source": {"file": source_name, "sha256": hashlib.sha256(source).hexdigest(),
                   "size": len(source)},
        "block": {"toc_index": entry.index, "block_id": entry.block_id,
                  "raw_size": entry.raw_size, "length": len(block), "header_length": HEADER_LEN,
                  "magic": "0x%04X" % header["magic"]},
        "framing": FRAMING,
        "vbase": {"value": vbase, "value_hex": "0x%04X" % vbase,
                  "label": "conditional (docs/por-ecl-entry-origin-probe.md)"
                  if vbase == VBASE else "user-supplied"},
        "entry_slots": [{"slot": k, "offset": off, "offset_hex": "0x%04X" % off}
                        for k, off in slots],
        "ids": ids,
        "walk": {"instruction_count": len(insts), "decoded_end": decoded_end,
                 "decoded_fraction": round((decoded_end - HEADER_LEN) / max(1, len(block) - HEADER_LEN), 6),
                 "stop": {"kind": stop.kind, "offset": stop.offset, "offset_hex": "0x%04X" % stop.offset,
                          "opcode": None if stop.opcode is None else "0x%02X" % stop.opcode}},
        "counts": {"compare_like": class_counts,
                   "compare_like_total": sum(class_counts.values()),
                   "flagged_instructions": len(flagged),
                   "literal_id_range_by_mnemonic_any_instruction": dict(sorted(literal_hits_any.items())),
                   "mnemonic_totals": dict(sorted(mnemonic_counts.items()))},
        "listing": listing,
        "flagged": flagged,
        "per_id": per_id,
        "observed_locations": observed_locations,
        "verdict": {"label": verdict, "why": why,
                    "rule": "contradicted if an observed id has no flagged literal comparison; "
                            "supported if each observed id's first string after a comparison equals its text; "
                            "otherwise inconclusive"},
        "block_note": note,
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _ops_text(ins: dict) -> str:
    parts = []
    for o in ins["operands"] + ins["count_operands"]:
        if o["kind"] == "string":
            t = o.get("candidate_text")
            parts.append("str(%d) %r" % (o["string_len"], t) if t is not None
                         else "str(%d) [%s]" % (o["string_len"], o["candidate_status"]))
        elif "value" in o:
            parts.append("%s=%d" % (o["kind"], o["value"]))
        else:
            parts.append("%s(%s)" % (o["kind"], o["code"]))
    return "; ".join(parts) or "-"


def render_md(doc: dict) -> str:
    L = []
    L.append("# Pool of Radiance ECL event-dispatch check (%s, playable: false)" % STATUS)
    L.append("")
    L.append("Source `%s` (SHA-256 `%s`), TOC index %d, block id %d, length %d. Framing `%s`. "
             "Entry-slot base %s (%s). Linear walk; no control flow."
             % (doc["source"]["file"], doc["source"]["sha256"], doc["block"]["toc_index"],
                doc["block"]["block_id"], doc["block"]["length"], doc["framing"],
                doc["vbase"]["value_hex"], doc["vbase"]["label"]))
    L.append("")
    w = doc["walk"]
    L.append("Walk: %d instructions, decoded fraction %.4f, stop `%s` at %s."
             % (w["instruction_count"], w["decoded_fraction"], w["stop"]["kind"],
                w["stop"]["offset_hex"]))
    L.append("")
    L.append("Entry slots: " + ", ".join("slot %d at %s" % (s["slot"], s["offset_hex"])
                                         for s in doc["entry_slots"]))
    L.append("")
    c = doc["counts"]
    L.append("## Counts")
    L.append("")
    L.append("- compare-like instructions (decoder labels): %d (%s)"
             % (c["compare_like_total"], ", ".join("%s %d" % (k, v) for k, v in c["compare_like"].items())))
    L.append("- flagged (a numeric literal operand in the id range): %d" % c["flagged_instructions"])
    L.append("- id-range literal operands by mnemonic, any instruction: %s"
             % (", ".join("%s %d" % (k, v) for k, v in c["literal_id_range_by_mnemonic_any_instruction"].items())
                or "none"))
    L.append("")
    L.append("## Per id")
    L.append("")
    L.append("| Id | Observed text | Literal compares | First string equal | Contains | Observed text located in walk |")
    L.append("|---|---|---:|---:|---:|---|")
    for p in doc["per_id"]:
        if p["observed_text"] is None and p["literal_compare_occurrences"] == 0:
            continue
        L.append("| %d | %s | %d | %d | %d | %s |" % (
            p["id"], _md(p["observed_text"] or "-"), p["literal_compare_occurrences"],
            p["first_string_equal"], p["first_string_contains"],
            "yes" if p["observed_located_in_walk"] else "no"))
    L.append("")
    L.append("Ids with no observed text and no literal compare are omitted from this table; "
             "all ids are in the JSON.")
    L.append("")
    L.append("## Flagged instructions")
    L.append("")
    if not doc["flagged"]:
        L.append("(none)")
    for r in doc["flagged"]:
        es = r["entry_slot"]
        L.append("### %s %s (walk %d), constants %s, entry slot %s (%s)"
                 % (r["offset_hex"], r["mnemonic"], r["walk_index"],
                    ", ".join("%d in slot-operand %d" % (x["value"], x["slot"]) for x in r["constants"]),
                    es["slot"], es["label"]))
        L.append("")
        L.append("- operands: " + _md(_ops_text(r["instruction"])))
        fs = r["first_string_after"]
        if fs is None:
            L.append("- first string after: none in the walk")
        else:
            L.append("- first string after: %s at walk %d (distance %d): %r"
                     % (fs["offset_hex"], fs["instruction_index"], fs["distance"], fs["candidate_text"]))
        L.append("- observed matches: " + ("; ".join(
            "%s %s" % (m["label"], m["level"]) for m in r["observed_matches"]) or "none"))
        L.append("- next instructions:")
        for k, n in enumerate(r["next"]):
            L.append("  %d. %s %s %s" % (k + 1, n["offset_hex"], n["mnemonic"], _md(_ops_text(n))))
        L.append("")
    L.append("## Observed text in the walk (any string operand)")
    L.append("")
    for ol in doc["observed_locations"]:
        locs = ", ".join("%s %s %s" % (x["offset_hex"], x["mnemonic"], x["level"]) for x in ol["locations"])
        L.append("- %s (%s): %s" % (ol["label"], ol["id"] if ol["id"] is not None else "no id",
                                    locs or "not found"))
    L.append("")
    v = doc["verdict"]
    L.append("## Verdict")
    L.append("")
    L.append("**%s.** %s" % (v["label"], v["why"]))
    L.append("")
    L.append("Rule: %s" % v["rule"])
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


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL event-dispatch check "
                                             "(hypothesis D, playable: false).")
    ap.add_argument("--dax", help="explicit path to an ECL DAX file")
    ap.add_argument("--install", help="PoR install folder (ECL<n>.DAX here or in POOLRAD/)")
    ap.add_argument("--ecl", type=int, help="ECL archive number with --install (1..8)")
    ap.add_argument("--block", type=int, help="block id (must be unique in the TOC)")
    ap.add_argument("--index", type=int, help="TOC index (required when the id repeats)")
    ap.add_argument("--ids", default=DEFAULT_IDS, help="ids to test, e.g. 128-141 (default 128-141)")
    ap.add_argument("--next", type=int, default=DEFAULT_NEXT,
                    help="instructions to list after each flagged one (default %d)" % DEFAULT_NEXT)
    ap.add_argument("-o", "--out", required=True, help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    try:
        if args.next < 1 or args.next > 50:
            raise E.EclError("--next must be 1..50")
        src = E.resolve_source(args.dax, args.install, args.ecl)
        data = src.read_bytes()
        guards = ([Path(args.install)] if args.install else []) + [src.parent]
        for folder in guards:
            out = E.validate_output_dir(folder, Path(args.out))
        ids = T.parse_ids(args.ids)
        ecl = args.ecl if args.ecl is not None else _ecl_from_name(src)
        entries_toc, _ = E.parse_dax(data)
        entry = E.select_entry(entries_toc, args.block, args.index)
        key = (ecl, entry.block_id)
        observed = OBSERVED.get(key, [])
        note = OBSERVED_IDS_BY_BLOCK_NOTE.get(key, "no observed text for this block")
        doc = run(data, src.name, args.block, args.index, ids, args.next, VBASE, observed, note)
    except E.EclError as exc:
        print("por_ecl_event_dispatch: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    print("wrote %s and %s (%s, playable=false); flagged %d; verdict %s"
          % (JSON_NAME, MD_NAME, STATUS, len(doc["flagged"]), doc["verdict"]["label"]))
    return 0


def _ecl_from_name(src: Path) -> int:
    name = src.name.upper()
    if name.startswith("ECL") and name.endswith(".DAX") and name[3:-4].isdigit():
        return int(name[3:-4])
    return -1


if __name__ == "__main__":
    sys.exit(main())
