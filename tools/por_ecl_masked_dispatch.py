#!/usr/bin/env python3
"""Pool of Radiance masked-id dispatch check (T2.18): HYPOTHESIS M, read-only, playable: false.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.

Hypothesis M under test: the GEO cell's plane-2 byte is copied to ECL word 0xC04F (the candidate
of docs/por-ecl-var-refs.md, T2.17). The script then ANDs that word with the literal 0x7F, and the
masked value (plane-2 & 0x7F: 128 -> 0, 129 -> 1, 130 -> 2, 137 -> 9, 141 -> 13) is compared with
small literals. If so, the branch for literal L would lead to the string shown live for plane-2
128+L. The literal compares for 128..141 themselves do not appear (docs/por-ecl-event-dispatch.md,
T2.15), so this tool looks for compares on the masked range 0..13.

What this tool does, statically, for ECL2/20 and ECL1/18:
  * walks each block with the decoder's ``spec-menus`` framing from the header end (a LINEAR walk,
    no control flow; ``tools/por_ecl.py``), reusing the walk and operand classes of
    ``tools/por_ecl_var_refs.py`` and ``tools/por_ecl_event_dispatch.py`` by import;
  * finds every AND (opcode 0x2F, decoder label) with an operand slot that is the word 0xC04F
    (memory reference 0x01 / 0x03 or runtime pointer 0x81) AND an operand slot that is the literal
    0x7F (code 0x00 with value 0x7F, or code 0x02 with value 0x7F). The decoder labels no operand
    roles, so the destination slot is NOT established; every slot is reported positionally;
  * takes the next WINDOW (40) instructions after each such AND. In that window every compare-like
    instruction (COMPARE, COMPARE_AND, IF_EQ..IF_GE, ON_GOTO, ON_GOSUB) is listed with its literal
    operands (ON_GOTO: the selector only; the count is not a comparison);
  * for each literal L in 0..13: the FIRST compare in the window that holds L, its walk distance
    from the AND, and the first string operand reached after that compare in walk order (with its
    distance). For the five known ids the live string for 128+L is compared with that string by
    prefix (``equal``) and the string must sit within MATCH_MAX_DISTANCE instructions;
  * lists the GOTO / GOSUB / ON_GOTO / ON_GOSUB targets in the window (raw vaddr and the
    conditional offset ``(vaddr - 0x98FE) mod 65536``, see docs/por-ecl-decoder.md).

Pre-registered verdict (fixed here, before the run; applies to both blocks together):
  * ``inconclusive`` if no AND reads 0xC04F with literal 0x7F in either walk;
  * ``inconclusive`` if a block holding such an AND covers less than 90 % of its body;
  * ``inconclusive`` if no known literal (0, 1, 2, 9, 13) has a compare in any such window;
  * ``supported`` if at least 3 of the 5 known ids match their live string (``equal``, within
    MATCH_MAX_DISTANCE instructions of the compare) in some window;
  * ``contradicted`` if at least 3 known literals have a compare in a window but fewer than 3 match;
  * ``inconclusive`` otherwise (fewer than 3 known literals have a compare in a window).

Limits: linear walks only (a window is the next instructions in walk order, not a path); 28 of 29
retail blocks stop early under spec-menus (docs/por-ecl-opcode-ledger.md); the framing is
census-supported, not proven; strings are 6-bit-codec CANDIDATE text; a text match is string
equality, not a link between a compare and the text it selects.

Inputs: ``--install DIR`` (ECL1.DAX and ECL2.DAX in DIR or DIR/POOLRAD), read only.
Outputs (``-o OUT``): ``por_ecl_masked_dispatch.json`` (schema ``openua.por-ecl-masked-dispatch``
v1) and ``por_ecl_masked_dispatch.md``. Deterministic: no timestamps, no absolute paths.

Usage:
  python tools/por_ecl_masked_dispatch.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-masked-dispatch

Exit: 0 written; 2 named refusal (bad container, bad arguments, unsafe output folder).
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
import por_ecl_var_refs as V  # noqa: E402
import por_ecl_event_dispatch as D  # noqa: E402

SCHEMA = "openua.por-ecl-masked-dispatch"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
FRAMING = "spec-menus"
JSON_NAME = "por_ecl_masked_dispatch.json"
MD_NAME = "por_ecl_masked_dispatch.md"

TARGET_WORD = 0xC04F  # ECL word of the T2.17 primary candidate (docs/por-ecl-var-refs.md)
MASK = 0x7F
AND_OPCODE = 0x2F
WINDOW = 40
LITERALS = tuple(range(0, 14))
MATCH_MAX_DISTANCE = 10
MATCH_NEEDED = 3
MIN_TESTED = 3
COVERAGE_MIN = V.COVERAGE_MIN
VBASE = E.POR_VBASE
ADDRESS_CODES = (0x01, 0x03, 0x81)
LITERAL_CODES = (0x00, 0x02)
COMPARE_LIKE = ("COMPARE", "COMPARE_AND", "IF_EQ", "IF_NE", "IF_LT", "IF_GT", "IF_LE", "IF_GE",
                "ON_GOTO", "ON_GOSUB")
BRANCH_MNEMONICS = ("GOTO", "GOSUB", "ON_GOTO", "ON_GOSUB")
BLOCKS = [(2, 20, "ECL2/20"), (1, 18, "ECL1/18")]

# Known ids: the five live strings (D.OBSERVED, ECL2/20). Masked literal = id & 0x7F.
KNOWN_ROWS = [(oid, label, text) for oid, label, text in D.OBSERVED[(2, 20)] if oid is not None]
KNOWN_BY_LITERAL = {oid & MASK: (oid, label, text) for oid, label, text in KNOWN_ROWS}

NOT_CLAIMED = [
    "no control flow: each window is the next instructions in walk order; no branch is followed",
    "no opcode semantics: mnemonics are the decoder's GoldBox-derived labels; AND operand roles are unlabeled",
    "no link between a compare and the string it may select: a string match is text equality",
    "no identification of the variable at 0xC04F and no plane-2 to ECL mapping",
    "no runtime reachability, no accepted or playable text, no FRUA event mapping, no module",
]
NOT_ESTABLISHED = [
    "which operand slot of the AND is the destination (the decoder labels no operand roles)",
    "that the AND result, or any copy of it, is what the window's compares read",
    "that the plane-2 byte reaches word 0xC04F at all (T2.17 chain, one quoted live DS)",
    "that the window's first compare on literal L is the compare the script takes for L",
    "that a branch target in the window is taken, or that the first string after it is shown",
    "the spec-menus framing and the walk coverage of the two blocks (census-supported, not proven)",
]
HYPOTHESIS_LABELS = [
    "H-M (the AND with 0x7F on 0xC04F feeds a compare on the masked value 0..13, then a branch per literal)",
    "H-M-id (a masked literal L reaches the live string for 128+L): tested per known literal, not promoted",
]


# ---- operand helpers (positional; no roles are assumed) ----------------------

def literal_value(d: dict) -> Optional[int]:
    if d["code"] == 0x00:
        return d["high"]
    if d["code"] == 0x02:
        return d.get("word")
    return None


def memory_word(d: dict) -> Optional[int]:
    if d["code"] in ADDRESS_CODES:
        return d.get("word")
    return None


def _slot_text(d: dict) -> str:
    lit = literal_value(d)
    if lit is not None:
        return "literal %d" % lit
    mw = memory_word(d)
    if mw is not None:
        return "memory 0x%04X" % mw
    if d["code"] == 0x80:
        return "string"
    return "code 0x%02X" % d["code"]


def branch_entry(n: E.Instruction, j: int, k: int, d: dict, after: Optional[str]) -> dict:
    word = memory_word(d)
    rec = {"walk_index": j, "distance": j - k, "offset_hex": "0x%04X" % n.offset,
           "mnemonic": n.mnemonic, "operand_code": "0x%02X" % d["code"]}
    if word is None:
        rec.update({"target_vaddr_hex": None, "conditional_offset_hex": None, "indirect": True})
    else:
        rec.update({"target_vaddr_hex": "0x%04X" % word,
                    "conditional_offset_hex": "0x%04X" % ((word - VBASE) & 0xFFFF),
                    "indirect": False})
    if after:
        rec["after"] = after
    return rec


# ---- per-AND window scan ------------------------------------------------------

def and_record(label: str, insts: list, k: int) -> dict:
    i = insts[k]
    slots = []
    target_slots, mask_slots, other_words = [], [], []
    for s, d in enumerate(i.operands):
        slots.append({"slot": s, "text": _slot_text(d), "code": "0x%02X" % d["code"]})
        if memory_word(d) == TARGET_WORD:
            target_slots.append(s)
        elif literal_value(d) == MASK:
            mask_slots.append(s)
        elif memory_word(d) is not None:
            other_words.append("0x%04X" % memory_word(d))

    end = min(len(insts), k + 1 + WINDOW)
    window_complete = (k + 1 + WINDOW) <= len(insts)
    compares = []
    branches = []
    for j in range(k + 1, end):
        n = insts[j]
        if n.mnemonic in COMPARE_LIKE:
            cls = D.MNEMONIC_CLASS.get(n.mnemonic)
            lits = []
            for s in D.compare_slots(cls, n.operands):
                v = literal_value(n.operands[s])
                if v is not None and v in LITERALS:
                    lits.append({"slot": s, "value": v})
            compares.append({"walk_index": j, "distance": j - k, "offset_hex": "0x%04X" % n.offset,
                             "mnemonic": n.mnemonic, "literals": lits,
                             "first_string": D.first_string_after(insts, j)})
        if n.mnemonic in ("GOTO", "GOSUB") and n.operands:
            prev = insts[j - 1].mnemonic if j - 1 >= 0 and insts[j - 1].mnemonic.startswith("IF_") else None
            branches.append(branch_entry(n, j, k, n.operands[0], prev))
        elif n.mnemonic in ("ON_GOTO", "ON_GOSUB"):
            for c in n.count_operands:
                branches.append(branch_entry(n, j, k, c, None))

    table = []
    for L in LITERALS:
        occ = [c for c in compares if any(x["value"] == L for x in c["literals"])]
        row = {"literal": L, "compares_in_window": len(occ), "first_compare": None,
               "known_id": None, "live_label": None, "live_text": None, "level": None,
               "string_distance": None, "matched": False}
        if occ:
            first = occ[0]
            fs = first["first_string"]
            row["first_compare"] = {"offset_hex": first["offset_hex"], "mnemonic": first["mnemonic"],
                                    "distance": first["distance"]}
            if fs:
                row["first_string"] = {"offset_hex": fs["offset_hex"], "mnemonic": fs["mnemonic"],
                                       "distance": fs["distance"], "text": fs["candidate_text"]}
                row["string_distance"] = fs["distance"]
        if L in KNOWN_BY_LITERAL:
            oid, lab, text = KNOWN_BY_LITERAL[L]
            row["known_id"] = oid
            row["live_label"] = lab
            row["live_text"] = text
            fs = row.get("first_string")
            if fs is None:
                row["level"] = "none"
            else:
                row["level"] = D.match_level(fs["text"], text)
                row["matched"] = (row["level"] == "equal"
                                  and fs["distance"] <= MATCH_MAX_DISTANCE)
                row["equal_any_distance"] = row["level"] == "equal"
        table.append(row)

    return {
        "block": label, "walk_index": k, "offset_hex": "0x%04X" % i.offset,
        "opcode": "0x%02X" % i.opcode, "mnemonic": i.mnemonic, "slots": slots,
        "target_slots": target_slots, "mask_slots": mask_slots,
        "other_memory_words": other_words,
        "destination": "not established (positional slots only)",
        "window": {"length": WINDOW, "instructions": end - (k + 1), "complete": window_complete},
        "compare_like_in_window": len(compares), "compares": compares,
        "branches": branches, "literal_table": table,
        "matched_ids": sorted(r["known_id"] for r in table if r["matched"]),
        "equal_any_distance_ids": sorted(r["known_id"] for r in table
                                         if r.get("equal_any_distance")),
        "tested_ids": sorted(r["known_id"] for r in table
                             if r["known_id"] is not None and r["compares_in_window"] > 0),
    }


def scan_block(label: str, block: bytes) -> dict:
    insts, _edges, stop = E.walk_block(block, FRAMING, por_strings=True)
    decoded_end = E.ECL_HEADER_LEN + sum(i.length for i in insts)
    body = len(block) - E.ECL_HEADER_LEN
    coverage = round((decoded_end - E.ECL_HEADER_LEN) / body, 4) if body > 0 else 0.0
    and_total = and_target = and_mask = 0
    ands = []
    for k, i in enumerate(insts):
        if i.opcode != AND_OPCODE:
            continue
        and_total += 1
        has_t = any(memory_word(d) == TARGET_WORD for d in i.operands)
        has_m = any(literal_value(d) == MASK for d in i.operands)
        and_target += int(has_t)
        and_mask += int(has_m)
        if has_t and has_m:
            ands.append(and_record(label, insts, k))
    return {
        "label": label, "instructions": len(insts), "decoded_end": decoded_end, "body_bytes": body,
        "coverage": coverage,
        "stop": {"kind": stop.kind, "offset_hex": "0x%04X" % stop.offset, "detail": stop.detail},
        "and_total": and_total, "and_reading_target": and_target, "and_with_literal_7f": and_mask,
        "and_hits": len(ands), "ands": ands,
    }


def verdict(blocks: list[dict]) -> dict:
    qual = [(b, a) for b in blocks for a in b["ands"]]
    if not qual:
        return {"label": "inconclusive",
                "reason": "no AND in either walk reads word 0xC04F with literal 0x7F"}
    short = [b["label"] for b in blocks if b["ands"] and b["coverage"] < COVERAGE_MIN]
    if short:
        return {"label": "inconclusive",
                "reason": "walk coverage below 90 %% in a block with such an AND: %s" % ", ".join(short)}
    tested = sorted({t for _, a in qual for t in a["tested_ids"]})
    matched = sorted({m for _, a in qual for m in a["matched_ids"]})
    anyd = sorted({m for _, a in qual for m in a["equal_any_distance_ids"]})
    if not tested:
        return {"label": "inconclusive",
                "reason": "no compare on a known literal (0, 1, 2, 9, 13) in any window after such an AND"}
    label = _label(tested, matched)
    # Sensitivity only (not the verdict): the same rule with the distance cap removed.
    sens = _label(tested, anyd)
    txt = ("%d known literal(s) have a compare in a window (ids %s); %d match their live string "
           "within %d instructions of the compare (%s); %d match at any distance (%s)"
           % (len(tested), ", ".join(str(x) for x in tested), len(matched), MATCH_MAX_DISTANCE,
              ", ".join(str(x) for x in matched) or "none", len(anyd),
              ", ".join(str(x) for x in anyd) or "none"))
    if label == "supported":
        reason = ("supported: " + txt + ". A text match, not a proven branch.")
    elif label == "contradicted":
        reason = "contradicted: " + txt + "."
    else:
        reason = "inconclusive: " + txt + "; %d needed to test." % MIN_TESTED
    return {"label": label, "reason": reason,
            "sensitivity_no_distance_cap": {"label": sens, "matched_ids": anyd}}


def _label(tested: list, matched: list) -> str:
    if len(matched) >= MATCH_NEEDED:
        return "supported"
    if len(tested) >= MIN_TESTED:
        return "contradicted"
    return "inconclusive"


def run(blocks_in: list[tuple[str, bytes, int, Optional[int]]]) -> dict:
    """blocks_in: (label, DAX bytes, block id, TOC index). Returns the result document."""
    scanned = []
    for label, data, bid, index in blocks_in:
        entries, data_base = E.parse_dax(data)
        entry = E.select_entry(entries, bid, index)
        comp = data[data_base + entry.data_offset:data_base + entry.data_offset + entry.comp_size]
        block = E.rle_decode(comp, entry.raw_size)
        scanned.append(scan_block(label, block))
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": "por_ecl_masked_dispatch/1",
        "status": STATUS, "playable": False, "accepted": False, "runtime_verified": False,
        "framing": FRAMING, "window": WINDOW, "match_max_distance": MATCH_MAX_DISTANCE,
        "target": {"word": TARGET_WORD, "word_hex": "0x%04X" % TARGET_WORD,
                   "source": "docs/por-ecl-var-refs.md (T2.17 primary candidate, ECL word 0xC04F)"},
        "mask": {"value": MASK, "value_hex": "0x%02X" % MASK,
                 "source": "GoldBox note: ECL1#18 reads [C04F] AND #7F (cited in docs/por-ecl-var-refs.md)"},
        "known_map": [{"id": oid, "id_hex": "0x%02X" % oid, "literal": oid & MASK, "label": lab,
                       "live_text": text} for oid, lab, text in KNOWN_ROWS],
        "vbase": {"value": VBASE, "value_hex": "0x%04X" % VBASE,
                  "label": "conditional (docs/por-ecl-entry-origin-probe.md)"},
        "blocks": scanned, "verdict": verdict(scanned),
        "hypothesis_labels": HYPOTHESIS_LABELS,
        "not_claimed": NOT_CLAIMED, "not_established": NOT_ESTABLISHED,
    }


# ---- rendering ----------------------------------------------------------------

def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_md(doc: dict) -> str:
    L = []
    a = L.append
    a("# Pool of Radiance masked-id dispatch check (T2.18)")
    a("")
    a("Status: HYPOTHESIS (hypothesis M). `playable: false`, `accepted: false`, `runtime_verified: false`.")
    a("")
    v = doc["verdict"]
    a("## Verdict: %s" % v["label"])
    a("")
    a(v["reason"])
    a("")
    if "sensitivity_no_distance_cap" in v:
        s = v["sensitivity_no_distance_cap"]
        a("Sensitivity (not the verdict): with the distance cap removed the same rule gives `%s` "
          "(matched ids %s)." % (s["label"], ", ".join(str(x) for x in s["matched_ids"]) or "none"))
        a("")
    a("The walk is linear (spec-menus framing, no branch followed). Nothing here proves control flow.")
    a("")
    a("## Walks")
    a("")
    a("| Block | Instructions | Coverage | Stop | AND total | AND reading 0xC04F | AND with literal 0x7F | Windows |")
    a("| --- | ---: | ---: | --- | ---: | ---: | ---: | ---: |")
    for b in doc["blocks"]:
        a("| %s | %d | %.4f | %s at %s | %d | %d | %d | %d |" % (
            b["label"], b["instructions"], b["coverage"], _md(b["stop"]["kind"]), b["stop"]["offset_hex"],
            b["and_total"], b["and_reading_target"], b["and_with_literal_7f"], b["and_hits"]))
    a("")
    a("## Known ids and their masked literals")
    a("")
    a("| Id | Masked literal (id & 0x7F) | Live text (prefix) |")
    a("| --- | ---: | --- |")
    for k in doc["known_map"]:
        a("| %d | %d | %s |" % (k["id"], k["literal"], _md(k["live_text"])))
    a("")
    a("## ANDs reading 0xC04F with literal 0x7F")
    a("")
    any_and = False
    for b in doc["blocks"]:
        for h in b["ands"]:
            any_and = True
            a("### %s %s at %s (walk %d)" % (h["block"], h["mnemonic"], h["offset_hex"], h["walk_index"]))
            a("")
            a("- slots: " + "; ".join("%d: %s" % (s["slot"], s["text"]) for s in h["slots"]))
            a("- target slot(s) (0xC04F): %s; mask slot(s) (0x7F): %s; other memory word(s): %s"
              % (", ".join(str(x) for x in h["target_slots"]), ", ".join(str(x) for x in h["mask_slots"]),
                 ", ".join(h["other_memory_words"]) or "none"))
            a("- destination: %s" % h["destination"])
            a("- window: %d instructions after the AND (%s); compare-like: %d; branch entries: %d"
              % (h["window"]["instructions"], "complete" if h["window"]["complete"] else "walk ended early",
                 h["compare_like_in_window"], len(h["branches"])))
            a("")
            a("| Literal | Compares in window | First compare (offset, distance from AND) | First string after it (offset, distance from compare) | Text | Known id | Live text | Level | Matched |")
            a("| ---: | ---: | --- | --- | --- | ---: | --- | --- | --- |")
            for r in h["literal_table"]:
                fc = r["first_compare"]
                fs = r.get("first_string")
                a("| %d | %d | %s | %s | %s | %s | %s | %s | %s |" % (
                    r["literal"], r["compares_in_window"],
                    ("%s %s, +%d" % (fc["offset_hex"], fc["mnemonic"], fc["distance"])) if fc else "-",
                    ("%s %s, +%d" % (fs["offset_hex"], fs["mnemonic"], fs["distance"])) if fs else "-",
                    _md(fs["text"][:50]) if fs else "-",
                    r["known_id"] if r["known_id"] is not None else "-",
                    _md(r["live_text"][:40]) if r["live_text"] else "-",
                    r["level"] or "-",
                    "yes" if r["matched"] else ("no" if r["known_id"] is not None else "-")))
            a("")
            if h["branches"]:
                a("Branch entries in the window (raw vaddr; conditional offset under 0x98FE):")
                a("")
                for br in h["branches"]:
                    tgt = ("%s -> offset %s" % (br["target_vaddr_hex"], br["conditional_offset_hex"])
                           if not br["indirect"] else "indirect (code %s)" % br["operand_code"])
                    a("- +%d %s %s: %s%s" % (br["distance"], br["offset_hex"], br["mnemonic"], tgt,
                                             (" (after %s)" % br["after"]) if br.get("after") else ""))
                a("")
            a("Compares in window:")
            a("")
            if not h["compares"]:
                a("None.")
            for c in h["compares"]:
                lits = ", ".join("%d (slot %d)" % (x["value"], x["slot"]) for x in c["literals"]) or "none"
                a("- +%d %s %s: literals %s" % (c["distance"], c["offset_hex"], c["mnemonic"], lits))
            a("")
    if not any_and:
        a("None in either walk.")
        a("")
    a("## Hypothesis labels")
    a("")
    for x in doc["hypothesis_labels"]:
        a("- %s" % x)
    a("")
    a("## Not claimed")
    a("")
    for x in doc["not_claimed"]:
        a("- %s" % x)
    a("")
    a("## Not established")
    a("")
    for x in doc["not_established"]:
        a("- %s" % x)
    a("")
    return "\n".join(L)


# ---- CLI ----------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance masked-id dispatch check "
                                             "(hypothesis M, T2.18; playable: false).")
    ap.add_argument("--install", required=True, help="PoR install folder (ECL1.DAX and ECL2.DAX "
                                                     "here or in POOLRAD/), read only")
    ap.add_argument("-o", "--out", required=True, help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    try:
        blocks_in = []
        sources = []
        out = Path(args.out)
        for ecl, bid, label in BLOCKS:
            src = E.resolve_source(None, args.install, ecl)
            data = src.read_bytes()
            entries, _ = E.parse_dax(data)
            E.select_entry(entries, bid, None)  # refuses a missing or repeated id
            blocks_in.append((label, data, bid, None))
            sources.append({"file": src.name, "sha256": hashlib.sha256(data).hexdigest()})
            out = E.validate_output_dir(src.parent, out)
        out = E.validate_output_dir(Path(args.install), out)
        doc = run(blocks_in)
        doc["sources"] = sources
    except E.EclError as exc:
        print("por_ecl_masked_dispatch: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    print("wrote %s and %s (%s, playable=false); AND hits %d; verdict %s"
          % (JSON_NAME, MD_NAME, STATUS, sum(b["and_hits"] for b in doc["blocks"]),
             doc["verdict"]["label"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
