#!/usr/bin/env python3
"""Pool of Radiance ECL selector scan (T2.21, experiment E1): HYPOTHESIS, read-only, playable: false.

Status: HYPOTHESIS. ``playable: false``, ``accepted: false``, ``runtime_verified: false``.

Question under test (from docs/por-event-dispatch-synthesis.md, claim C8 and experiment E1):
the ECL2/20 ON_GOTO selector is the variable [0x9800], described in docs/por-ecl-decoder.md as
"a bounded linear search". Hypothesis S: the ON_GOTO selector scans keys 128..141 (script-side
control flow). The notes never say which instruction reads or writes 0x9800, so this tool lists
them.

What it does, statically, for ECL2 block 20 and ECL1 block 18 (both read from one install):
  * walks each block with the decoder's ``spec-menus`` framing (a LINEAR walk; ``tools/por_ecl.py``);
  * lists every ON_GOTO / ON_GOSUB (table-branch) and every GETTABLE (lookup) with its selector
    operand (address or literal), its count, its table entries and the raw entry words;
  * for each ON_GOTO / ON_GOSUB: the preceding 6 instructions, and whether a compare-class,
    GETTABLE or AND instruction in the 6 (and in the 12) before it touches the word 0xC04F or
    carries a literal in 128..141 or in 0..13. The base rate of small literals over the whole
    walk is reported next to it, because literal 0 is common;
  * lists every instruction with an ADDRESS-like operand (3-byte codes 0x01, 0x03, 0x81) whose
    word equals 0x9800, with the operand slot and role. The decoder does not label operand
    roles, so the direction (read or write) is UNVERIFIED for every hit;
  * applies the pre-registered verdict below to ECL2 block 20 (the block the notes name).

Pre-registered verdict for hypothesis S (fixed here, before the first run on the install):
  * ``inconclusive`` if the ECL2/20 walk has no ON_GOTO / ON_GOSUB whose selector is the address
    0x9800 (nothing to test);
  * ``supported`` if some instruction that reads 0x9800 in a compare-class, GETTABLE or AND
    instruction also carries a literal in 128..141, OR some ON_GOTO / ON_GOSUB selector 0x9800
    has such a literal in its preceding 6 compare-class / GETTABLE / AND instructions. This is
    CO-OCCURRENCE in the linear walk, not a demonstrated scan;
  * ``contradicted`` if the 0x9800 selector exists, NO compare-class, GETTABLE or AND
    instruction in the walk reads 0x9800, and the walk decodes at least 99% of the body. Form of
    the contradiction: a script-side compare scan over 0x9800 would be visible as such reads in
    the decoded body, and none is;
  * ``inconclusive`` otherwise.

Limits: linear walks only (no branch edge is followed, and an ON_GOTO's targets are never
executed); nothing here proves control flow; the decoder's operand roles (read or write, key or
target) are unverified; the entry-vaddr base 0x98FE is conditional and is used only for the
instruction-start check; the walk stops early in some blocks (the stop kind is recorded).

Inputs: ``--install DIR`` (folder with ECL2.DAX and ECL1.DAX, or DIR/POOLRAD), read only.
Outputs (``-o OUT``, must be under data/ inside the repository): ``por_ecl_selector_scan.json``
(schema ``openua.por-ecl-selector-scan`` v1) and ``por_ecl_selector_scan.md``. Deterministic:
no timestamps, no absolute paths; the source is named by file name only.

Usage:
  python tools/por_ecl_selector_scan.py --install "PATH/TO/POOLRAD" \\
      -o data/work/por-ecl-selector-scan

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

SCHEMA = "openua.por-ecl-selector-scan"
SCHEMA_VERSION = 1
TOOL = "por_ecl_selector_scan/1"
STATUS = "hypothesis"
FRAMING = "spec-menus"
VBASE = E.POR_VBASE  # conditional base, used only for the instruction-start check
JSON_NAME = "por_ecl_selector_scan.json"
MD_NAME = "por_ecl_selector_scan.md"

SELECTOR_WORD = 0x9800
KEY_WORD = 0xC04F
KEY_RANGE = (128, 141)
SMALL_RANGE = (0, 13)
NEAR = 6
WIDE = 12
COVERAGE_MIN = 0.99
TARGETS = [(2, 20), (1, 18)]  # (ECL archive number, block id); ECL2/20 is the tested block

ADDRESS_CODES = (0x01, 0x03, 0x81)  # 3-byte operands: word = address or pointer value
LITERAL_CODES = (0x00, 0x02)        # 0x00 imm8 (value = high byte), 0x02 imm16 (value = word)
TARGET_CODES = (0x01, 0x02, 0x81)   # the decoder's own edge rule for jump-table entries
KIND = {0x00: "literal-imm8", 0x02: "literal-imm16", 0x01: "memory-ref-3byte",
        0x03: "memory-ref-3byte", 0x7F: "memory-ref-2byte", 0x81: "runtime-pointer",
        0x80: "string"}

COMPARE_CLASS = ("COMPARE", "COMPARE_AND", "IF_EQ", "IF_NE", "IF_LT", "IF_GT", "IF_LE", "IF_GE")
SELECTOR_MNEMONICS = ("ON_GOTO", "ON_GOSUB")
LOOKUP_MNEMONICS = ("GETTABLE",)
WINDOW_MNEMONICS = set(COMPARE_CLASS) | set(LOOKUP_MNEMONICS) | {"AND"}

NOT_CLAIMED = [
    "no control flow: each walk is linear; ON_GOTO / ON_GOSUB targets are listed, never followed",
    "no opcode semantics; mnemonics are the decoder's labels (AND, GETTABLE and the table-branch class "
    "are the decoder's reading)",
    "no read or write direction for any 0x9800 operand; the decoder does not label operand roles",
    "no mapping of a key to a game event, cell, text or screen; no runtime reachability",
]
NOT_ESTABLISHED = [
    "that ON_GOTO selects by key value (the index reading is an observation, not a result)",
    "that the spec-menus framing is the game's framing (census-supported, not proven)",
    "that the conditional base 0x98FE is the game's entry base",
    "that a co-occurring literal 128..141 is a key the selector is compared against",
    "that the engine (GAME.OVR or START) does not do the search instead of the script",
]


# --------------------------------------------------------------------------
# Operand views
# --------------------------------------------------------------------------


def _view(d: dict, slot: int, role: str) -> dict:
    code = d["code"]
    v = {"slot": slot, "role": role, "code": "0x%02X" % code, "kind": KIND.get(code, "unknown-code")}
    if code == 0x00:
        v["value"] = d["high"]
    elif code == 0x02:
        v["value"] = d["word"]
    elif code in ADDRESS_CODES:
        v["word"] = d["word"]
        v["word_hex"] = "0x%04X" % d["word"]
    return v


def _literal(v: dict) -> Optional[int]:
    return v.get("value") if v["code"] in ("0x00", "0x02") else None


def _address(v: dict) -> Optional[int]:
    return v.get("word") if v["code"] in ("0x01", "0x03", "0x81") else None


def _all_views(i: E.Instruction) -> list[dict]:
    out = [_view(d, s, "operand") for s, d in enumerate(i.operands)]
    out += [_view(d, s, "count-or-entry") for s, d in enumerate(i.count_operands)]
    return out


def _brief(i: E.Instruction, k: int) -> dict:
    return {"walk_index": k, "offset_hex": "0x%04X" % i.offset, "mnemonic": i.mnemonic,
            "opcode": "0x%02X" % i.opcode, "operands": _all_views(i)}


def _window_flags(insts: list, lo: int, hi: int) -> dict:
    """Flags over the compare-class / GETTABLE / AND instructions at walk indices lo..hi-1."""
    hits = []
    touches_c04f = literal_key = literal_small = False
    for j in range(max(0, lo), hi):
        i = insts[j]
        if i.mnemonic not in WINDOW_MNEMONICS:
            continue
        views = _all_views(i)
        words = [a for a in (_address(v) for v in views) if a is not None]
        lits = [x for x in (_literal(v) for v in views) if x is not None]
        keys = [x for x in lits if KEY_RANGE[0] <= x <= KEY_RANGE[1]]
        smalls = [x for x in lits if SMALL_RANGE[0] <= x <= SMALL_RANGE[1]]
        c04f = KEY_WORD in words
        touches_c04f = touches_c04f or c04f
        literal_key = literal_key or bool(keys)
        literal_small = literal_small or bool(smalls)
        hits.append({"walk_index": j, "offset_hex": "0x%04X" % i.offset, "mnemonic": i.mnemonic,
                     "touches_c04f": c04f, "key_literals": keys, "small_literals": smalls,
                     "address_words": ["0x%04X" % w for w in words]})
    return {"touches_c04f": touches_c04f, "literal_key_128_141": literal_key,
            "literal_small_0_13": literal_small, "hits": hits}


def _base_rates(insts: list) -> dict:
    cc = [i for i in insts if i.mnemonic in WINDOW_MNEMONICS]
    small = sum(1 for i in cc if any(
        _literal(v) is not None and SMALL_RANGE[0] <= _literal(v) <= SMALL_RANGE[1]
        for v in _all_views(i)))
    key = sum(1 for i in cc if any(
        _literal(v) is not None and KEY_RANGE[0] <= _literal(v) <= KEY_RANGE[1]
        for v in _all_views(i)))
    c04f = sum(1 for i in cc if KEY_WORD in [a for a in (_address(v) for v in _all_views(i)) if a])
    return {"window_instructions": len(cc), "with_small_literal_0_13": small,
            "with_key_literal_128_141": key, "with_address_c04f": c04f}


# --------------------------------------------------------------------------
# One block
# --------------------------------------------------------------------------


def scan_block(block: bytes, ecl: Optional[int], block_id: int, toc_index: int) -> dict:
    header = E.parse_header(block)
    insts, _edges, stop = E.walk_block(block, FRAMING, por_strings=False)
    starts = {i.offset for i in insts}
    cov = E.decoded_coverage(insts, len(block))

    # Jump edges, for the incoming-edge check: a GOTO/GOSUB word, or an ON_* entry word, is a
    # target under the conditional base only (the decoder's own edge rule, TARGET_CODES).
    incoming: dict[int, list] = {}
    for k, i in enumerate(insts):
        cands = []
        if i.mnemonic in ("GOTO", "GOSUB") and i.operands:
            cands = [i.operands[0]]
        elif i.mnemonic in SELECTOR_MNEMONICS:
            cands = list(i.count_operands)
        for d in cands:
            if d["code"] in TARGET_CODES and d.get("word") is not None:
                cond = (d["word"] - VBASE) & 0xFFFF
                incoming.setdefault(cond, []).append({"from_walk_index": k,
                                                      "from_offset_hex": "0x%04X" % i.offset,
                                                      "from_mnemonic": i.mnemonic})

    selectors, lookups, hits = [], [], []
    c04f_refs = []
    literal_9800 = 0
    census: dict[str, int] = {}
    for k, i in enumerate(insts):
        views = _all_views(i)
        for v in views:
            if _literal(v) == SELECTOR_WORD:
                literal_9800 += 1
            a = _address(v)
            if a == KEY_WORD:
                c04f_refs.append({"walk_index": k, "offset_hex": "0x%04X" % i.offset,
                                  "mnemonic": i.mnemonic, "slot": v["slot"], "role": v["role"]})
            if a == SELECTOR_WORD:
                same_lits = [x for x in (_literal(w) for w in views) if x is not None]
                hits.append({"walk_index": k, "offset_hex": "0x%04X" % i.offset,
                             "mnemonic": i.mnemonic, "slot": v["slot"], "role": v["role"],
                             "code": v["code"], "word_hex": v["word_hex"],
                             "compare_class": i.mnemonic in COMPARE_CLASS,
                             "lookup_class": i.mnemonic in LOOKUP_MNEMONICS,
                             "and_class": i.mnemonic == "AND",
                             "literals_in_same_instruction": same_lits,
                             "direction": "unverified"})
        if i.mnemonic in SELECTOR_MNEMONICS and views and _address(views[0]) is not None:
            census["0x%04X" % _address(views[0])] = census.get("0x%04X" % _address(views[0]), 0) + 1
        if i.mnemonic in SELECTOR_MNEMONICS:
            sel = views[0] if views else None
            count_view = views[1] if len(views) > 1 else None
            entries = []
            for n, d in enumerate(i.count_operands):
                ev = _view(d, n, "entry")
                word = d.get("word")
                cond_off = None
                cond_start = None
                if d["code"] in TARGET_CODES and word is not None:
                    cond_off = (word - VBASE) & 0xFFFF
                    cond_start = cond_off in starts
                entries.append({"index": n, "code": ev["code"], "kind": ev["kind"],
                                "raw_word_hex": None if word is None else "0x%04X" % word,
                                "conditional_offset_hex": None if cond_off is None else "0x%04X" % cond_off,
                                "conditional_start": cond_start})
            declared = count_view.get("value") if count_view and _literal(count_view) is not None else None
            sel_addr = _address(sel) if sel else None
            near = _window_flags(insts, k - NEAR, k)
            wide = _window_flags(insts, k - WIDE, k)
            selectors.append({
                "walk_index": k, "offset_hex": "0x%04X" % i.offset, "mnemonic": i.mnemonic,
                "selector": sel, "selector_kind": "address" if sel_addr is not None else
                ("literal" if sel and _literal(sel) is not None else "other"),
                "selector_address_hex": None if sel_addr is None else "0x%04X" % sel_addr,
                "selector_is_9800": sel_addr == SELECTOR_WORD,
                "count_operand": count_view, "declared_count": declared,
                "entry_count": len(i.count_operands), "entries": entries,
                "preceding": [_brief(insts[j], j) for j in range(max(0, k - NEAR), k)],
                "near_window": {"size": NEAR, **{kk: near[kk] for kk in (
                    "touches_c04f", "literal_key_128_141", "literal_small_0_13")}, "hits": near["hits"]},
                "wide_window": {"size": WIDE, **{kk: wide[kk] for kk in (
                    "touches_c04f", "literal_key_128_141", "literal_small_0_13")}},
                "incoming_edges": incoming.get(i.offset, []),
            })
        elif i.mnemonic in LOOKUP_MNEMONICS:
            lookups.append({"walk_index": k, "offset_hex": "0x%04X" % i.offset,
                            "mnemonic": i.mnemonic, "operands": views})

    # Pre-registered verdict (see module docstring), evaluated on this block.
    rd_window = [h for h in hits if h["compare_class"] or h["lookup_class"] or h["and_class"]]
    rd_with_key = []
    for h in rd_window:
        inst = insts[h["walk_index"]]
        lits = [x for x in (_literal(v) for v in _all_views(inst)) if x is not None]
        if any(KEY_RANGE[0] <= x <= KEY_RANGE[1] for x in lits):
            rd_with_key.append(h["walk_index"])
    sel_9800 = [s for s in selectors if s["selector_is_9800"]]
    sel_with_key = [s["walk_index"] for s in sel_9800 if s["near_window"]["literal_key_128_141"]]
    return {
        "ecl": ecl, "block_id": block_id, "toc_index": toc_index,
        "magic": "0x%04X" % header["magic"], "segment_all_expected": header["segment_all_expected"],
        "walk": {"framing": FRAMING, "instruction_count": len(insts), "decoded_bytes": cov["decoded_bytes"],
                 "body_bytes": cov["body_bytes"], "decoded_fraction": cov["fraction"],
                 "stop": {"kind": stop.kind, "offset_hex": "0x%04X" % stop.offset,
                          "opcode": None if stop.opcode is None else "0x%02X" % stop.opcode}},
        "counts": {"selectors_on_goto_on_gosub": len(selectors),
                   "selectors_with_address_9800": len(sel_9800),
                   "gettable": len(lookups),
                   "instructions_with_address_9800": len(hits),
                   "compare_class_or_lookup_or_and_reading_9800": len(rd_window),
                   "those_with_key_literal_128_141_in_same_instruction": len(rd_with_key),
                   "literal_operands_equal_9800": literal_9800,
                   "address_operands_equal_c04f": len(c04f_refs)},
        "base_rates": _base_rates(insts),
        "selector_word_census": dict(sorted(census.items())),
        "selectors": selectors,
        "gettable": lookups,
        "hits_9800": hits,
        "c04f_refs": c04f_refs,
        "selectors_9800_key_cooccurrence_walk_indices": sel_with_key,
        "reads_9800_key_same_instruction_walk_indices": rd_with_key,
    }


def verdict_for(ecl2_block: dict) -> dict:
    c = ecl2_block["counts"]
    coverage = ecl2_block["walk"]["decoded_fraction"]
    if c["selectors_with_address_9800"] == 0:
        label = "inconclusive"
        why = "no ON_GOTO / ON_GOSUB selector equal to 0x9800 in the ECL2/20 walk; nothing to test"
    elif ecl2_block["reads_9800_key_same_instruction_walk_indices"] or \
            ecl2_block["selectors_9800_key_cooccurrence_walk_indices"]:
        label = "supported"
        why = ("a compare-class, GETTABLE or AND instruction reads 0x9800 next to a literal in 128..141 "
               "(co-occurrence in the linear walk; not a demonstrated scan)")
    elif c["compare_class_or_lookup_or_and_reading_9800"] == 0 and coverage >= COVERAGE_MIN:
        label = "contradicted"
        why = ("the 0x9800 selector exists, no compare-class, GETTABLE or AND instruction in the walk "
               "reads 0x9800, and the walk decodes %.4f of the body (>= %.2f): a script-side compare "
               "scan over 0x9800 would appear as such reads" % (coverage, COVERAGE_MIN))
    else:
        label = "inconclusive"
        why = ("the selector exists, but reads of 0x9800 carry no literal in 128..141 nearby, and the "
               "walk coverage (%.4f) or the reads do not settle the form" % coverage)
    return {"label": label, "why": why, "tested_block": "ECL2/20",
            "rule": "inconclusive if no 0x9800 selector; supported on co-occurrence of a 128..141 literal "
                    "with a 0x9800 read or selector; contradicted if no 0x9800 read in a compare-class, "
                    "GETTABLE or AND instruction and coverage >= 0.99; otherwise inconclusive",
            "observations": {
                "selector_entry_counts": [s["entry_count"] for s in ecl2_block["selectors"]
                                          if s["selector_is_9800"]],
                "note_index_reading": "under an index reading (unverified), a selector value of 128..141 "
                                      "selects an entry only if the entry count exceeds 128"}}


def build(sources: dict) -> dict:
    """sources: {ecl_number: (file_name, bytes)}. Returns the full document."""
    blocks = []
    file_info = []
    for ecl, bid in TARGETS:
        if ecl not in sources:
            raise E.EclError("ECL%d.DAX is needed for block %d" % (ecl, bid))
        name, data = sources[ecl]
        entries_toc, data_base = E.parse_dax(data)
        entry = E.select_entry(entries_toc, bid, None)
        comp = data[data_base + entry.data_offset:data_base + entry.data_offset + entry.comp_size]
        block = E.rle_decode(comp, entry.raw_size)
        blocks.append(scan_block(block, ecl, bid, entry.index))
        if not any(f["file"] == name for f in file_info):
            file_info.append({"file": name, "sha256": hashlib.sha256(data).hexdigest(),
                              "size": len(data)})
    ecl2 = next(b for b in blocks if (b["ecl"], b["block_id"]) == (2, 20))
    verdict = verdict_for(ecl2)
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL, "status": STATUS,
        "playable": False, "accepted": False, "runtime_verified": False,
        "hypothesis": "S: the ON_GOTO selector [0x9800] scans keys 128..141 (script-side control flow)",
        "parameters": {"framing": FRAMING, "conditional_base": "0x%04X" % VBASE,
                       "selector_word": "0x%04X" % SELECTOR_WORD, "key_word": "0x%04X" % KEY_WORD,
                       "key_range": list(KEY_RANGE), "small_range": list(SMALL_RANGE),
                       "near_window": NEAR, "wide_window": WIDE, "coverage_min": COVERAGE_MIN},
        "sources": file_info,
        "blocks": blocks,
        "verdict": verdict,
        "not_claimed": NOT_CLAIMED,
        "not_established": NOT_ESTABLISHED,
    }


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------


def _h(x) -> str:
    return "-" if x is None else str(x)


def _md(s: object) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def _view_text(v: Optional[dict]) -> str:
    if v is None:
        return "-"
    if "value" in v:
        return "%s=%d" % (v["kind"], v["value"])
    if "word_hex" in v:
        return "%s(%s)" % (v["kind"], v["word_hex"])
    return "%s(%s)" % (v["kind"], v["code"])


def _ops_text(ins: dict) -> str:
    return "; ".join(_view_text(v) for v in ins["operands"]) or "-"


def render_md(doc: dict) -> str:
    L = []
    a = L.append
    a("# Pool of Radiance ECL selector scan (T2.21, E1)")
    a("")
    a("Status: HYPOTHESIS, static, read-only. `playable: false`, `accepted: false`, `runtime_verified: false`.")
    a("Tool: `tools/por_ecl_selector_scan.py`. Output (git-ignored): `data/work/por-ecl-selector-scan/`.")
    a("")
    v = doc["verdict"]
    a("## Verdict on hypothesis S")
    a("")
    a("Hypothesis S: the ON_GOTO selector `[0x9800]` in ECL2/20 scans keys 128..141 (script-side control flow).")
    a("")
    a("**%s.** %s" % (v["label"], v["why"]))
    a("")
    a("Rule (pre-registered in the tool): %s." % v["rule"])
    a("")
    for b in doc["blocks"]:
        c = b["counts"]
        w = b["walk"]
        a("## ECL%d block %d (TOC index %d)" % (b["ecl"], b["block_id"], b["toc_index"]))
        a("")
        a("| quantity | value |")
        a("|---|---:|")
        a("| instructions in the spec-menus walk | %d |" % w["instruction_count"])
        a("| walk stop | %s at %s |" % (w["stop"]["kind"], w["stop"]["offset_hex"]))
        a("| decoded fraction of the body | %.4f |" % w["decoded_fraction"])
        a("| ON_GOTO / ON_GOSUB | %d |" % c["selectors_on_goto_on_gosub"])
        a("| ... with selector address 0x9800 | %d |" % c["selectors_with_address_9800"])
        a("| GETTABLE | %d |" % c["gettable"])
        a("| instructions with an address operand 0x9800 (direction unverified) | %d |"
          % c["instructions_with_address_9800"])
        a("| ... of which compare-class, GETTABLE or AND | %d |"
          % c["compare_class_or_lookup_or_and_reading_9800"])
        a("| ... of which also carry a literal 128..141 | %d |"
          % c["those_with_key_literal_128_141_in_same_instruction"])
        a("| literal operands equal to 0x9800 | %d |" % c["literal_operands_equal_9800"])
        a("| address operands equal to 0xC04F | %d |" % c["address_operands_equal_c04f"])
        br = b["base_rates"]
        a("| base rate: compare-class/GETTABLE/AND instructions | %d |" % br["window_instructions"])
        a("| base rate: ... with a small literal 0..13 | %d |" % br["with_small_literal_0_13"])
        a("| base rate: ... with a key literal 128..141 | %d |" % br["with_key_literal_128_141"])
        a("")
        if b["selector_word_census"]:
            a("Selector words of the ON_GOTO / ON_GOSUB instructions (count): %s."
              % ", ".join("`%s` x%d" % (k, n) for k, n in b["selector_word_census"].items()))
            a("")
        if b["selectors"]:
            a("### ON_GOTO / ON_GOSUB selectors")
            a("")
            a("| walk | offset | mnemonic | selector | count | entries (raw word, conditional offset, start?) | near 6: 0xC04F / key 128..141 / small 0..13 | wide 12: same |")
            a("|---:|---:|---|---|---:|---|---|---|")
            for s in b["selectors"]:
                ents = "; ".join("%s %s -> %s %s" % (e["kind"], _h(e["raw_word_hex"]),
                                                    _h(e["conditional_offset_hex"]),
                                                    _h(e["conditional_start"])) for e in s["entries"]) or "-"
                nw, ww = s["near_window"], s["wide_window"]
                a("| %d | %s | %s | %s | %s (entries %d) | %s | %s / %s / %s | %s / %s / %s |" % (
                    s["walk_index"], s["offset_hex"], s["mnemonic"], _view_text(s["selector"]),
                    _h(s["declared_count"]), s["entry_count"], _md(ents),
                    "yes" if nw["touches_c04f"] else "no", "yes" if nw["literal_key_128_141"] else "no",
                    "yes" if nw["literal_small_0_13"] else "no",
                    "yes" if ww["touches_c04f"] else "no", "yes" if ww["literal_key_128_141"] else "no",
                    "yes" if ww["literal_small_0_13"] else "no"))
            a("")
            a("Preceding 6 instructions of each selector (walk order, oldest first):")
            a("")
            for s in b["selectors"]:
                inc = ", ".join("`%s` %s" % (e["from_offset_hex"], e["from_mnemonic"])
                                for e in s["incoming_edges"]) or "none in the walk"
                a("- `%s` %s (walk %d); incoming jump edges (conditional base): %s:"
                  % (s["offset_hex"], s["mnemonic"], s["walk_index"], inc))
                for p in s["preceding"]:
                    a("  - `%s` %s: %s" % (p["offset_hex"], p["mnemonic"], _md(_ops_text(p))))
                if not s["preceding"]:
                    a("  - (no preceding instructions)")
            a("")
        if b["hits_9800"]:
            a("### Instructions with an address operand 0x9800 (direction unverified)")
            a("")
            a("| walk | offset | mnemonic | slot | role | code | class | literals in same instruction |")
            a("|---:|---:|---|---:|---|---|---|---|")
            for h in b["hits_9800"]:
                cls = "compare" if h["compare_class"] else ("GETTABLE" if h["lookup_class"] else
                                                            ("AND" if h["and_class"] else "other"))
                lits = ", ".join(str(x) for x in h["literals_in_same_instruction"]) or "-"
                a("| %d | %s | %s | %d | %s | %s | %s | %s |" % (h["walk_index"], h["offset_hex"],
                                                               h["mnemonic"], h["slot"], h["role"],
                                                               h["code"], cls, lits))
            a("")
        else:
            a("No instruction in this walk has an address operand 0x9800.")
            a("")
        if b["c04f_refs"]:
            a("Address operands equal to 0xC04F (ECL word of the primary event variable): %s."
              % ", ".join("`%s` %s" % (r["offset_hex"], r["mnemonic"]) for r in b["c04f_refs"]))
            a("")
    a("## Not claimed")
    a("")
    for item in doc["not_claimed"]:
        a("- %s" % item)
    a("")
    a("## Not established")
    a("")
    for item in doc["not_established"]:
        a("- %s" % item)
    a("")
    a("Limits: linear walks; nothing proves control flow; operand roles (read or write, key or target)")
    a("are unverified; the conditional base 0x98FE is used only for the instruction-start check.")
    a("")
    return "\n".join(L)


def validate_output_dir(sources: list[Path], out: Path) -> Path:
    dst = Path(out).resolve()
    for src in sources:
        s = Path(src).resolve()
        if dst == s or dst.is_relative_to(s):
            raise E.EclError("output folder must not be inside the source folder")
    repo = E.REPO_ROOT.resolve()
    if dst.is_relative_to(repo) and not dst.is_relative_to(E.DATA_DIR.resolve()):
        raise E.EclError("output folder inside the repository must be under data/ "
                         "(git-ignored); choose another location")
    return dst


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / JSON_NAME).write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                                 encoding="utf-8", newline="\n")
    (out / MD_NAME).write_text(render_md(doc), encoding="utf-8", newline="\n")


def resolve_install(install: str, ecl: int) -> Path:
    root = Path(install)
    for cand in (root / ("ECL%d.DAX" % ecl), root / "POOLRAD" / ("ECL%d.DAX" % ecl)):
        if cand.is_file():
            return cand
    raise E.EclError("ECL%d.DAX not found in the install folder or its POOLRAD subfolder" % ecl)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL selector scan "
                                             "(hypothesis S, playable: false).")
    ap.add_argument("--install", required=True,
                    help="PoR install folder (ECL1.DAX and ECL2.DAX here or in POOLRAD/), read only")
    ap.add_argument("-o", "--out", required=True, help="output folder (under data/ inside the repo)")
    args = ap.parse_args(argv)
    try:
        srcs = {}
        guards = [Path(args.install)]
        for ecl in (1, 2):
            p = resolve_install(args.install, ecl)
            srcs[ecl] = (p.name, p.read_bytes())
            guards.append(p.parent)
        out = validate_output_dir(guards, Path(args.out))
        doc = build(srcs)
    except E.EclError as exc:
        print("por_ecl_selector_scan: error: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    print("wrote %s and %s (%s, playable=false); ECL2/20 verdict %s"
          % (JSON_NAME, MD_NAME, STATUS, doc["verdict"]["label"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
