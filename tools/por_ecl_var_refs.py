#!/usr/bin/env python3
"""Pool of Radiance ECL variable-reference check for guest linear 0x01B4B1 (T2.17).

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.

Question: the event-variable finder (docs/por-event-var-finder.md, T2.16) found that the 1 MiB
guest RAM byte at linear 0x01B4B1 follows the plane-2 byte of the cell just entered. Could that
byte be the ECL variable an event script reads? This tool maps the linear address into the
ECL operand address space using ONLY facts written in the repository's notes, then lists every
ECL2/20 and ECL1/18 instruction (spec-menus linear walk, tools/por_ecl.py) whose address-like
operand slot names one of the candidate words.

Chain of documented facts (each one with its source doc; nothing here is measured again):

  1. Party x, y, facing are linear 0x1B4AD, 0x1B4AE, 0x1B4AF in the live guest RAM
     (docs/por-runtime-observations.md; tools/por_explore.py POS_ADDRESS).
  2. The same three bytes are DGROUP 0x6AAD, 0x6AAE, 0x6AAF in GAME.OVR code
     (docs/por-door-reader-branch-probe.md: `DS:6AAD`, `DS:6AAE`, `DS:6AAF`).
  3. The live DS of that code is 0x14A0 (quoted from the live capture in
     docs/por-door-indirect-probe.md (`DS=0x14A0`) and docs/por-door-ds-entry-probe.md; the
     static START.EXE literal is 0x0C7C, and the note says the two differ by 0x0824 from the
     load-segment relocation). Linear = DS * 16 + offset.
  4. The ECL memory getter (GAME.OVR:0x82DF) takes an ECL address in the range 0xC04B and up.
     Its guard is `cmp [bp+6],0xC04B` at 0x837A. The five documented cases are
     ECL 0xC04B -> DGROUP 0x6AAD, 0xC04C -> 0x6AAE, 0xC04D -> 0x6AAF, 0xC04E -> 0x6AB0 and
     0xC04F -> 0x6AB1 (docs/por-geo-descriptor-probe.md, getter table; the same pairs in
     docs/por-ecl-opcode2d-probe.md). So ECL word = DGROUP offset + 0x559E.
  5. The decoder reads a 3-byte memory-reference operand (codes 0x01 and 0x03) and a
     runtime pointer (0x81) as a little-endian word (tools/por_ecl.py `read_operand`; operand
     classes in docs/por-loadpieces-trace.md "Operand kinds"). The word is taken to be the ECL
     address. That reading is the decoder's and the getter's, not a checked fact of this run.

Derived: linear 0x01B4B1 = DS 0x14A0 * 16 + 0x6AB1, and DGROUP 0x6AB1 = ECL 0xC04F. Under the
live base, the position bytes land on the documented party offsets 0x6AAD..0x6AAF (the base
check below); under the static base 0x0C7C they do not, so that base is rejected by the check.

Candidate words (primary and neighbours; the neighbour labels say which are documented):
  * primary: linear 0x01B4B1, DS 0x6AB1, ECL word 0xC04F (documented getter case 4);
  * -2 / -1: linear 0x01B4AF / 0x01B4B0, ECL 0xC04D / 0xC04E (documented getter cases 2 and 3);
  * +1 / +2: linear 0x01B4B2 / 0x01B4B3, ECL 0xC050 / 0xC051 (EXTRAPOLATED past the five documented
    cases);
  * control: party x / y, ECL 0xC04B / 0xC04C (documented, not candidates; a hit here would show
    the ECL side reads party bytes at all).

Walk: ``spec-menus`` framing from the header end, linear (no branch edge followed). Coverage and
stop reason are reported per block. The framing is census-supported, not proven
(docs/por-ecl-decoder.md). The hits are references, not identifications: a reference to 0xC04F
in a compare does not show the compared value is the event id.

Pre-registered verdict (fixed here, before the run):
  * ``inconclusive`` if no base passes the position check;
  * ``found`` if the primary word 0xC04F is an address-like operand of a compare-like instruction
    (COMPARE, COMPARE_AND, IF_EQ..IF_GE) in either block's walk;
  * ``inconclusive`` if the primary word appears only in other instructions, or if a walk covers
    less than 90 % of its body;
  * ``not found`` otherwise (no primary-word operand in walks that cover at least 90 % of the body).
Neighbour hits are listed and never change the verdict.

Inputs: ``--install DIR`` (ECL1.DAX and ECL2.DAX in DIR or DIR/POOLRAD), read only.
Outputs (``-o OUT``): ``por_ecl_var_refs.json`` (schema ``openua.por-ecl-var-refs`` v1) and
``por_ecl_var_refs.md``. Deterministic: no timestamps, no absolute paths.

Usage:
  python tools/por_ecl_var_refs.py --install "PATH/TO/POOLRAD" -o data/work/por-ecl-var-refs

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

SCHEMA = "openua.por-ecl-var-refs"
SCHEMA_VERSION = 1
STATUS = "hypothesis"
FRAMING = "spec-menus"
JSON_NAME = "por_ecl_var_refs.json"
MD_NAME = "por_ecl_var_refs.md"
COVERAGE_MIN = 0.90
NEXT_COUNT = 4

TARGET_LINEAR = 0x01B4B1
POSITION_LINEAR = {"x": 0x1B4AD, "y": 0x1B4AE, "facing": 0x1B4AF}
# Documented DGROUP offsets of the party bytes (docs/por-door-reader-branch-probe.md).
POSITION_DS = {"x": 0x6AAD, "y": 0x6AAE, "facing": 0x6AAF}
# ECL getter: ECL word 0xC04B maps to DGROUP 0x6AAD (docs/por-geo-descriptor-probe.md).
ECL_GETTER_BASE_ECL = 0xC04B
ECL_GETTER_BASE_DS = 0x6AAD
ECL_TO_DS_DELTA = ECL_GETTER_BASE_DS - ECL_GETTER_BASE_ECL  # DS = ECL + delta (mod 65536)

# Bases. Each has its source doc. The position check decides whether it is accepted.
BASES = [
    {"id": "live-DS-0x14A0", "ds": 0x14A0,
     "source": "docs/por-door-indirect-probe.md (DS=0x14A0 quoted from the live capture); "
               "docs/por-door-ds-entry-probe.md (live DS 14A0 quoted, static 0C7C)",
     "note": "live run value; the only base under which the position bytes land on the documented "
             "party offsets"},
    {"id": "static-DS-0x0C7C", "ds": 0x0C7C,
     "source": "docs/por-door-ds-entry-probe.md (START dispatcher `mov ax,0x0C7C; mov ds,ax`, "
               "static literal); docs/por-ecl-fixup-probe.md (file 0C7C, live 14A0, difference 0x0824)",
     "note": "link-time literal; the notes say the live value differs, so it is listed to be rejected"},
]

COMPARE_LIKE = ("COMPARE", "COMPARE_AND", "IF_EQ", "IF_NE", "IF_LT", "IF_GT", "IF_LE", "IF_GE")
ADDRESS_CODES = (0x01, 0x03, 0x81)     # memory-ref-3byte (x2) and runtime-pointer: a word address
LITERAL_CODES = (0x00, 0x02)           # literal-imm8 / literal-imm16: a value, never an address
OPERAND_KIND = {0x00: "literal-imm8", 0x02: "literal-imm16", 0x01: "memory-ref-3byte",
                0x03: "memory-ref-3byte", 0x7F: "memory-ref-2byte", 0x81: "runtime-pointer",
                0x80: "string"}

# Named ECL blocks the check reads: (ECL archive, block id, label).
BLOCKS = [(2, 20, "ECL2/20"), (1, 18, "ECL1/18")]

NOT_CLAIMED = [
    "no identification of the variable: a reference is not the event id",
    "no opcode semantics: mnemonics are the decoder's GoldBox-derived labels",
    "no control flow: each walk is linear, and branch edges are not followed",
    "no runtime reachability, no accepted or playable text, no FRUA event mapping, no module",
]
NOT_ESTABLISHED = [
    "that the decoder's word for a 0x01/0x03/0x81 operand is the ECL address the getter receives",
    "that the ECL memory array is the DGROUP bytes at 0x6AAD..0x6AB1 for every ECL script",
    "that the live DS is 0x14A0 in every run (one quoted capture, per the notes)",
    "that the plane-2 byte written to 0x6AB1 is the event id (docs/por-geo-descriptor-probe.md)",
    "the ECL words 0xC04D..0xC051 beyond the five documented getter cases (+1/+2 are extrapolated)",
    "the spec-menus framing, and the walk coverage, of the two blocks (census-supported)",
]


def candidate_table() -> list[dict]:
    """The candidate words (primary and neighbours) with their DS and linear offsets."""
    rows = []
    labels = {0: "primary", -2: "neighbour -2", -1: "neighbour -1", 1: "neighbour +1", 2: "neighbour +2"}
    basis = {
        0: "documented getter case 4 (ECL 0xC04F -> DS 0x6AB1)",
        -2: "documented getter case 2 = the party FACING byte (linear 0x1B4AF, DS 0x6AAF): "
            "a hit here is a facing reference, not evidence for 0x01B4B1",
        -1: "documented getter case 3 (ECL 0xC04E -> DS 0x6AB0)",
        1: "extrapolated past the five documented getter cases",
        2: "extrapolated past the five documented getter cases",
    }
    for delta in (-2, -1, 0, 1, 2):
        lin = TARGET_LINEAR + delta
        ecl = (0xC04F + delta) & 0xFFFF
        rows.append({
            "label": labels[delta], "delta": delta, "linear": lin, "linear_hex": "0x%06X" % lin,
            "ds_offset": 0x6AB1 + delta, "ds_offset_hex": "0x%04X" % (0x6AB1 + delta),
            "ecl_word": ecl, "ecl_word_hex": "0x%04X" % ecl, "basis": basis[delta],
        })
    return rows


def control_table() -> list[dict]:
    rows = []
    for name in ("x", "y", "facing"):
        ds = POSITION_DS[name]
        ecl = (ds - ECL_TO_DS_DELTA) & 0xFFFF  # DS = ECL + ECL_TO_DS_DELTA (documented getter)
        rows.append({"label": "control: party %s" % name, "linear": POSITION_LINEAR[name],
                     "linear_hex": "0x%06X" % POSITION_LINEAR[name], "ds_offset": ds,
                     "ds_offset_hex": "0x%04X" % ds, "ecl_word": ecl,
                     "ecl_word_hex": "0x%04X" % ecl,
                     "basis": "documented party byte (not a candidate)"})
    return rows


def base_check(base: dict) -> dict:
    """Does this DS base place the three position bytes on the documented party offsets?"""
    linear_base = base["ds"] << 4
    mapped = {}
    ok = True
    for name in ("x", "y", "facing"):
        off = (POSITION_LINEAR[name] - linear_base) & 0xFFFFF
        mapped[name] = {"ds_offset": off, "ds_offset_hex": "0x%04X" % off,
                        "documented": POSITION_DS[name],
                        "matches": off == POSITION_DS[name]}
        ok = ok and off == POSITION_DS[name]
    target_off = (TARGET_LINEAR - linear_base) & 0xFFFFF
    return {"id": base["id"], "ds": base["ds"], "ds_hex": "0x%04X" % base["ds"],
            "linear_base": linear_base, "linear_base_hex": "0x%05X" % linear_base,
            "source": base["source"], "note": base["note"],
            "position_bytes": mapped, "accepted": ok,
            "target_ds_offset": target_off, "target_ds_offset_hex": "0x%04X" % target_off
            if target_off <= 0xFFFF else "outside 16-bit DS"}


def op_text(d: dict) -> str:
    code = d["code"]
    kind = OPERAND_KIND.get(code, "unknown-code")
    if code in ADDRESS_CODES:
        return "%s %s 0x%04X" % ("0x%02X" % code, kind, d["word"])
    if code == 0x00:
        return "0x00 literal-imm8 %d" % d["high"]
    if code == 0x02:
        return "0x02 literal-imm16 %d" % d["word"]
    if code == 0x80:
        return "0x80 string (%d bytes)" % d.get("string_len", 0)
    return "0x%02X %s" % (code, kind)


def first_string_after(insts: list, k: int) -> Optional[dict]:
    for j in range(k + 1, len(insts)):
        i = insts[j]
        for d in i.operands + i.count_operands:
            if d["code"] != 0x80:
                continue
            rec = d.get("por_decoded") or {}
            if rec.get("status") not in ("candidate", "empty"):
                continue
            return {"distance": j - k, "offset_hex": "0x%04X" % i.offset, "mnemonic": i.mnemonic,
                    "candidate_text": rec.get("candidate_text", ""), "accepted": False}
    return None


def scan_block(label: str, block: bytes) -> dict:
    header = E.parse_header(block)
    insts, _edges, stop = E.walk_block(block, FRAMING, por_strings=True)
    decoded_end = E.ECL_HEADER_LEN + sum(i.length for i in insts)
    body = len(block) - E.ECL_HEADER_LEN
    coverage = round((decoded_end - E.ECL_HEADER_LEN) / body, 4) if body > 0 else 0.0
    words = {c["ecl_word"]: c for c in candidate_table()}
    controls = {c["ecl_word"]: c for c in control_table()}
    literal_equal = 0
    hits = []
    for k, i in enumerate(insts):
        slots = [("operand", s, d) for s, d in enumerate(i.operands)] + \
                [("count", s, d) for s, d in enumerate(i.count_operands)]
        for role, s, d in slots:
            if d["code"] in LITERAL_CODES:
                value = d["high"] if d["code"] == 0x00 else d.get("word")
                if value in words:
                    literal_equal += 1
                continue
            if d["code"] not in ADDRESS_CODES or d.get("word") not in words:
                continue
            cand = words[d["word"]]
            nxt = []
            for j in range(k + 1, min(k + 1 + NEXT_COUNT, len(insts))):
                n = insts[j]
                nxt.append({"offset_hex": "0x%04X" % n.offset, "mnemonic": n.mnemonic,
                            "operands": [op_text(x) for x in n.operands + n.count_operands]})
            hits.append({
                "block": label, "walk_index": k, "offset_hex": "0x%04X" % i.offset,
                "opcode": "0x%02X" % i.opcode, "mnemonic": i.mnemonic,
                "compare_like": i.mnemonic in COMPARE_LIKE,
                "slot_role": role, "slot": s, "operand": op_text(d),
                "match": cand["label"], "delta": cand["delta"],
                "candidate_linear_hex": cand["linear_hex"], "candidate_ds_hex": cand["ds_offset_hex"],
                "candidate_ecl_hex": cand["ecl_word_hex"], "basis": cand["basis"],
                "next": nxt, "first_string_after": first_string_after(insts, k),
            })
    control_hits = sum(1 for i in insts for d in i.operands + i.count_operands
                       if d["code"] in ADDRESS_CODES and d.get("word") in controls)
    counts: dict[str, int] = {}
    for h in hits:
        counts[h["match"]] = counts.get(h["match"], 0) + 1
    # Compare-like instructions with a literal id in 128..141: which memory word do they read?
    id_compares = []
    for k, i in enumerate(insts):
        if i.mnemonic not in COMPARE_LIKE:
            continue
        lits = [d["high"] if d["code"] == 0x00 else d["word"] for d in i.operands
                if d["code"] in LITERAL_CODES]
        ids = [v for v in lits if 128 <= v <= 141]
        if not ids:
            continue
        mems = [d["word"] for d in i.operands if d["code"] in ADDRESS_CODES]
        id_compares.append({"offset_hex": "0x%04X" % i.offset, "mnemonic": i.mnemonic,
                            "literal_ids": ids,
                            "memory_words": ["0x%04X" % w for w in mems],
                            "reads_candidate_word": any(w == 0xC04F for w in mems)})
    return {
        "label": label, "ecl_block_header_pointers": [
            {"slot": p["slot"], "segment": "0x%04X" % p["segment"], "vaddr": "0x%04X" % p["vaddr"]}
            for p in header["pointers"]],
        "instructions": len(insts), "decoded_end": decoded_end, "body_bytes": body,
        "coverage": coverage, "stop": {"kind": stop.kind, "offset_hex": "0x%04X" % stop.offset,
                                       "detail": stop.detail},
        "address_like_hits": len(hits), "hits_by_match": dict(sorted(counts.items())),
        "compare_like_primary_hits": sum(1 for h in hits if h["match"] == "primary" and h["compare_like"]),
        "primary_hits": sum(1 for h in hits if h["match"] == "primary"),
        "literal_equal_excluded": literal_equal, "control_hits": control_hits,
        "id_range_compares": id_compares,
        "id_range_compares_on_candidate": sum(1 for c in id_compares if c["reads_candidate_word"]),
        "hits": hits,
    }


def verdict(bases_ok: list[str], blocks: list[dict]) -> dict:
    if not bases_ok:
        return {"label": "inconclusive", "reason": "no base passes the position-byte check"}
    primary_cmp = sum(b["compare_like_primary_hits"] for b in blocks)
    primary_any = sum(b["primary_hits"] for b in blocks)
    low = [b["label"] for b in blocks if b["coverage"] < COVERAGE_MIN]
    if primary_cmp:
        return {"label": "found", "reason": "the primary word 0xC04F is an address-like operand of a "
                "compare-like instruction (%d hit(s)); this is a reference, not an identification "
                "of the event variable" % primary_cmp}
    if primary_any:
        return {"label": "inconclusive", "reason": "the primary word appears only in non-compare "
                "instructions (%d hit(s))" % primary_any}
    if low:
        return {"label": "inconclusive", "reason": "walk coverage below 90 %: " + ", ".join(low)}
    return {"label": "not found", "reason": "no address-like operand equals the primary word 0xC04F "
            "in the linear walks, which cover at least 90 % of each body"}


def run(blocks_in: list[tuple[str, bytes, int, Optional[int]]]) -> dict:
    """blocks_in: (label, DAX bytes, block id, TOC index). Returns the result document."""
    bases = [base_check(b) for b in BASES]
    bases_ok = [b["id"] for b in bases if b["accepted"]]
    scanned = []
    for label, data, bid, index in blocks_in:
        entries, data_base = E.parse_dax(data)
        entry = E.select_entry(entries, bid, index)
        comp = data[data_base + entry.data_offset:data_base + entry.data_offset + entry.comp_size]
        block = E.rle_decode(comp, entry.raw_size)
        scanned.append(scan_block(label, block))
    v = verdict(bases_ok, scanned)
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
        "playable": False, "accepted": False, "runtime_verified": False,
        "target": {"linear": TARGET_LINEAR, "linear_hex": "0x%06X" % TARGET_LINEAR,
                   "source": "docs/por-event-var-finder.md (T2.16 candidate, eq relation)"},
        "chain": [
            "party x/y/facing at linear 0x1B4AD..0x1B4AF (docs/por-runtime-observations.md)",
            "the same bytes are DGROUP 0x6AAD..0x6AAF (docs/por-door-reader-branch-probe.md)",
            "live DS 0x14A0 (docs/por-door-indirect-probe.md, quoted); linear = DS*16 + offset",
            "ECL getter 0xC04B..0xC04F maps to DGROUP 0x6AAD..0x6AB1 (docs/por-geo-descriptor-probe.md)",
            "decoder reads 0x01/0x03/0x81 operands as a little-endian word (tools/por_ecl.py)",
        ],
        "bases": bases, "bases_accepted": bases_ok,
        "candidates": candidate_table(), "controls": control_table(),
        "blocks": scanned, "verdict": v,
        "framing": FRAMING, "coverage_min": COVERAGE_MIN,
        "not_claimed": NOT_CLAIMED, "not_established": NOT_ESTABLISHED,
    }


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def render_md(doc: dict) -> str:
    lines = []
    a = lines.append
    a("# Pool of Radiance ECL variable-reference check (T2.17)")
    a("")
    a("Status: HYPOTHESIS. `playable: false`, `accepted: false`, `runtime_verified: false`.")
    a("")
    v = doc["verdict"]
    a("## Verdict: %s" % v["label"])
    a("")
    a(v["reason"])
    a("")
    a("## Chain of documented facts")
    a("")
    for c in doc["chain"]:
        a("- %s" % c)
    a("")
    a("## DS bases (position-byte check)")
    a("")
    a("| Base | DS | Linear base | x / y / facing DS offsets | Accepted | Source |")
    a("| --- | --- | --- | --- | --- | --- |")
    for b in doc["bases"]:
        pb = b["position_bytes"]
        a("| %s | %s | %s | %s / %s / %s | %s | %s |" % (
            _md(b["id"]), b["ds_hex"], b["linear_base_hex"], pb["x"]["ds_offset_hex"],
            pb["y"]["ds_offset_hex"], pb["facing"]["ds_offset_hex"],
            "yes" if b["accepted"] else "no", _md(b["source"])))
    a("")
    a("Accepted bases: %s." % (", ".join(doc["bases_accepted"]) or "none"))
    a("")
    a("## Candidate words")
    a("")
    a("| Match | Linear | DS offset | ECL word | Basis |")
    a("| --- | --- | --- | --- | --- |")
    for c in doc["candidates"]:
        a("| %s | %s | %s | %s | %s |" % (_md(c["label"]), c["linear_hex"], c["ds_offset_hex"],
                                         c["ecl_word_hex"], _md(c["basis"])))
    for c in doc["controls"]:
        a("| %s | %s | %s | %s | %s |" % (_md(c["label"]), c["linear_hex"], c["ds_offset_hex"],
                                         c["ecl_word_hex"], _md(c["basis"])))
    a("")
    a("## Walks and counts")
    a("")
    a("| Block | Instructions | Coverage | Stop | Address-like hits | Primary | Primary in compare-like | Neighbour and other | Literal-equal (excluded) | Control hits |")
    a("| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |")
    for b in doc["blocks"]:
        other = b["address_like_hits"] - b["primary_hits"]
        a("| %s | %d | %.4f | %s at %s | %d | %d | %d | %d | %d | %d |" % (
            b["label"], b["instructions"], b["coverage"], _md(b["stop"]["kind"]),
            b["stop"]["offset_hex"], b["address_like_hits"], b["primary_hits"],
            b["compare_like_primary_hits"], other, b["literal_equal_excluded"], b["control_hits"]))
    a("")
    a("Control hits count the party x / y / facing words (ECL 0xC04B..0xC04D). The facing word 0xC04D is"
      " also the -2 neighbour, so a -2 hit is a facing reference.")
    a("")
    a("## Compare-like instructions with a literal id 128..141")
    a("")
    for b in doc["blocks"]:
        a("### %s: %d such compare(s), %d reading the candidate word 0xC04F" % (
            b["label"], len(b["id_range_compares"]), b["id_range_compares_on_candidate"]))
        a("")
        if not b["id_range_compares"]:
            a("None.")
            a("")
            continue
        a("| Offset | Mnemonic | Literal id(s) | Memory word(s) | Reads 0xC04F |")
        a("| --- | --- | --- | --- | --- |")
        for c in b["id_range_compares"]:
            a("| %s | %s | %s | %s | %s |" % (c["offset_hex"], c["mnemonic"],
                                             ", ".join(str(x) for x in c["literal_ids"]),
                                             ", ".join(c["memory_words"]) or "-",
                                             "yes" if c["reads_candidate_word"] else "no"))
        a("")
    for b in doc["blocks"]:
        a("### %s: address-like hits" % b["label"])
        a("")
        if not b["hits"]:
            a("None.")
            a("")
            continue
        a("| Match | Walk | Offset | Opcode | Mnemonic | Role | Operand | Next %d | First string after |" % NEXT_COUNT)
        a("| --- | --- | --- | --- | --- | --- | --- | --- | --- |")
        for h in b["hits"]:
            nxt = "; ".join("%s %s" % (n["offset_hex"], n["mnemonic"]) for n in h["next"]) or "-"
            fs = h["first_string_after"]
            fs_txt = ("+%d %s: %s (candidate, not accepted)" % (fs["distance"], fs["offset_hex"],
                                                              fs["candidate_text"][:60])
                      if fs else "none")
            a("| %s | %d | %s | %s | %s | %s %s | %s | %s | %s |" % (
                _md(h["match"]), h["walk_index"], h["offset_hex"], h["opcode"], h["mnemonic"],
                h["slot_role"], h["slot"], _md(h["operand"]), _md(nxt), _md(fs_txt)))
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
    a("Hypothesis labels: H-DS (linear 0x01B4B1 = DS 0x14A0 : 0x6AB1, live base, one quoted capture); "
      "H-ECL (DGROUP 0x6AB1 is ECL word 0xC04F, getter table); H-REF (a compare-like operand names "
      "0xC04F, reference only). None is promoted.")
    a("")
    return "\n".join(lines)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL variable-reference check "
                                             "for linear 0x01B4B1 (T2.17; playable: false).")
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
        print("por_ecl_var_refs: error: %s" % exc, file=sys.stderr)
        return 2
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")
    print("wrote %s and %s (%s, playable=false); verdict %s"
          % (JSON_NAME, MD_NAME, STATUS, doc["verdict"]["label"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
