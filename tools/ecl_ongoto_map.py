#!/usr/bin/env python3
"""ECL ON_GOTO map: the static selector map of one ECL block, checked against observed texts.

Status: STATIC ANALYSIS. ``playable: false``. Nothing is run in the game.

Pre-registered rule: ``docs/ecl-ongoto-map.md`` (section 1, written before the first run).
Reading tested: 0-based, entry ``a[2+s]`` for selector ``s = plane2 & 0x7F``.

What it does, per requested ECL block
  * Decodes the block with ``tools/por_ecl.py`` (``parse_dax``, ``rle_decode``,
    ``select_entry``, ``parse_header``, ``walk_block`` in ``spec-menus`` framing with
    the PoR 6-bit string candidate decode). Nothing in ``por_ecl.py`` is changed.
  * Finds every ON_GOTO and classifies its selector chain:
    - ``direct``: an AND with literal ``0x7F`` whose destination is the ON_GOTO selector
      word, and which sits before the ON_GOTO (ECL1#18: AND at 0x1B9, ON_GOTO at 0x1C2).
    - ``loop``: the selector is a counter, a COMPARE of the counter with an AND-0x7F
      destination is followed by IF_EQ and a GOTO to the ON_GOTO (ECL2#20: COMPARE at
      0xAA, IF_EQ 0xB1, GOTO 0xB2 to 0xCB). The counter then equals the masked value.
    - ``not-established``: neither pattern is found. Such an ON_GOTO is not scored.
  * For each entry ``s`` of an established ON_GOTO, follows the target and returns the
    first PRINT or PRINTCLEAR string reached. Walk rules (``WALK_BOUND`` instructions):
    - GOTO is followed (its vaddr target, resolved as ``(vaddr - vbase) mod 65536``).
    - IF_xx and COMPARE are passed linearly: the guarded instruction is the next one.
      Both branches are not explored; the walk takes the fall-through path.
    - GOSUB, CALL and ON_GOSUB are not entered; the walk continues after them.
    - EXIT and RETURN end the walk with no text. A nested ON_GOTO ends it too.
    - A target that is not an instruction start, a GOTO to an unresolved target, or a
      walk that runs past the decoded region stops the walk and is reported with the
      decoder's stop kind. An undecodable opcode is reported; the walk does not guess.
  * Scores observed units (plane-2 value and observed text) from the two derived
    observed-text tables. Matches compare the first 40 characters after upper-casing and
    whitespace collapse.

CLI
  python3 tools/ecl_ongoto_map.py --install DIR --ecl ECL1 --block 18 --out DIR
  python3 tools/ecl_ongoto_map.py --install DIR --ecl ECL1 --block 18 --ecl ECL2 --block 20 --out DIR
  python3 tools/ecl_ongoto_map.py --install DIR --scan --out DIR

``--out`` must have a folder named ``data`` in its path (for example
``data/work/ecl-ongoto-map``). Output: ``ecl_ongoto_map.json`` and ``ecl_ongoto_map.md``.
Stdlib only; reuses tools/por_ecl.py.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import random
import sys
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import por_ecl as E  # noqa: E402

SCHEMA = "openua.ecl-ongoto-map"
SCHEMA_VERSION = 1
PLAYABLE = False
VBASE = 0x98FE          # conditional base, docs/gfx-ecl-ongoto-test.md T1 (not promoted)
MASK = 0x7F
WALK_BOUND = 40
SHUFFLES = 10000
SEED = 20261124
TEXT_PREFIX = 40
ALPHA = 0.05
MIN_N = 5
REPO_ROOT = HERE.parent

OP_EXIT, OP_GOTO, OP_GOSUB = 0x00, 0x01, 0x02
OP_COMPARE, OP_ADD, OP_SAVE = 0x03, 0x04, 0x09
OP_PRINT, OP_PRINTCLEAR, OP_RETURN = 0x11, 0x12, 0x13
OP_IF = set(range(0x16, 0x1C))          # IF_EQ .. IF_GE
OP_IF_EQ = 0x16
OP_AND = 0x2F
OP_ON_GOTO, OP_ON_GOSUB, OP_CALL = 0x25, 0x26, 0x2D
CALL_OPS = {OP_GOSUB, OP_CALL, OP_ON_GOSUB}
MEM, LIT = 0x01, 0x00

OBSERVED_GEO2 = REPO_ROOT / "data/work/por-observed-text-table/observed-text-table.json"
OBSERVED_GEO1 = REPO_ROOT / "data/work/por-observed-text-table-a1/observed-text-table-a1.json"


class ToolError(Exception):
    pass


# --------------------------------------------------------------------------
# Output guard
# --------------------------------------------------------------------------


def check_out(out: Path, install_root: Optional[Path]) -> Path:
    dst = Path(out).resolve()
    if "data" not in dst.parts:
        raise ToolError("output folder must have a folder named 'data' in its path "
                        "(for example data/work/ecl-ongoto-map)")
    if install_root is not None:
        src = Path(install_root).resolve()
        if dst == src or dst.is_relative_to(src):
            raise ToolError("output folder must not be inside the install folder")
    return dst


# --------------------------------------------------------------------------
# Block decode
# --------------------------------------------------------------------------


def decode_entry(dax: bytes, entries, data_base: int, entry) -> dict:
    comp = dax[data_base + entry.data_offset:data_base + entry.data_offset + entry.comp_size]
    block = E.rle_decode(comp, entry.raw_size)
    header = E.parse_header(block)
    insts, _edges, stop = E.walk_block(block, "spec-menus", por_strings=True)
    decoded_end = E.ECL_HEADER_LEN + sum(i.length for i in insts)
    return {"block": block, "header": header, "insts": insts, "stop": stop,
            "decoded_end": decoded_end, "tail_len": len(block) - decoded_end}


def _mem(op: dict) -> Optional[int]:
    return op["word"] if op.get("code") == MEM else None


def _lit(op: dict) -> Optional[int]:
    return op["high"] if op.get("code") == LIT else None


def _target_offset(word: int, vbase: int) -> int:
    return (word - vbase) & 0xFFFF


DIRECT_WINDOW = 4   # instructions between the AND-0x7F and its ON_GOTO (amendment 1)
# Branch rule for an IF_xx (its guarded instruction is the next one; the bytes do not give
# the condition, so the walk must pick a branch). "skip-exit" = decisive rule (amendment 1):
# skip a guarded EXIT/RETURN, run any other guarded instruction. "run" = run every guarded
# instruction (run-1 walk, sensitivity). "skip-all" = skip every guarded instruction
# (sensitivity; the branch the gfx note's T2 path takes at IF_NE 0x15E3 over GOTO 0x15E4).
IF_RULES = ("skip-exit", "run", "skip-all")
IF_RULE = "skip-exit"


def _nearest_writer(insts: list, k: int, sel: int):
    """Nearest preceding instruction (stream order) that names ``sel`` as a memory operand,
    ignoring COMPARE and ON_GOTO, which read the selector without writing it."""
    for j in range(k - 1, -1, -1):
        ins = insts[j]
        if ins.opcode in (OP_COMPARE, OP_ON_GOTO):
            continue
        if any(_mem(o) == sel for o in ins.operands):
            return ins
    return None


def near_index(insts: list, ins) -> int:
    for j, x in enumerate(insts):
        if x is ins:
            return j
    return -1


def and_offsets(ands: list, sel: int) -> set:
    return {a[0] for a in ands if a[1] == sel}


def find_chains(insts: list, vbase: int) -> list[dict]:
    """Classify every ON_GOTO selector chain. Returns one record per ON_GOTO."""
    ands = []  # (offset, dst_word, src_word or None)
    for i in insts:
        if i.opcode != OP_AND or len(i.operands) != 3:
            continue
        lit_pos = [k for k, o in enumerate(i.operands) if _lit(o) == MASK]
        dst = _mem(i.operands[2])
        if len(lit_pos) == 1 and lit_pos[0] in (0, 1) and dst is not None:
            other = i.operands[1 - lit_pos[0]]
            ands.append((i.offset, dst, _mem(other)))
    idx = {i.offset: k for k, i in enumerate(insts)}
    out = []
    for k, i in enumerate(insts):
        if i.opcode != OP_ON_GOTO:
            continue
        sel = _mem(i.operands[0]) if i.operands else None
        rec = {"offset": i.offset, "selector_word": sel,
               "count": (i.operands[1]["high"] if len(i.operands) > 1 else None),
               "entries": [o.get("word") for o in i.count_operands],
               "chain": "not-established", "detail": {}}
        if sel is None:
            rec["detail"] = {"reason": "selector is not a memory word"}
            out.append(rec)
            continue
        near = _nearest_writer(insts, k, sel)
        if near is not None and near.opcode == OP_AND and near.offset in and_offsets(ands, sel):
            a = next(a for a in ands if a[0] == near.offset)
            if k - near_index(insts, near) <= DIRECT_WINDOW:
                rec["chain"] = "direct"
                rec["detail"] = {"and_offset": a[0], "and_source_word": a[2]}
                out.append(rec)
                continue
        loop = _loop_chain(insts, idx, k, sel, ands, vbase)
        if loop is not None:
            rec["chain"] = "loop"
            rec["detail"] = loop
        out.append(rec)
    return out


def _loop_chain(insts: list, idx: dict, k: int, sel: int, ands: list, vbase: int) -> Optional[dict]:
    dsts = {a[1]: a for a in ands}
    on_off = insts[k].offset
    for c in range(len(insts)):
        ci = insts[c]
        if ci.opcode != OP_COMPARE or len(ci.operands) != 2 or c + 2 >= len(insts):
            continue
        words = {_mem(ci.operands[0]), _mem(ci.operands[1])}
        if sel not in words:
            continue
        other = (words - {sel})
        if len(other) != 1:
            continue
        d = other.pop()
        if d not in dsts or dsts[d][0] >= ci.offset:
            continue
        nxt, nxt2 = insts[c + 1], insts[c + 2]
        if nxt.opcode != OP_IF_EQ or nxt2.opcode != OP_GOTO or not nxt2.operands:
            continue
        if _target_offset(nxt2.operands[0].get("word", -1), vbase) != on_off:
            continue
        writes = [w.offset for w in insts if w.opcode in (OP_SAVE, OP_ADD)
                  and any(_mem(o) == sel for o in w.operands)]
        return {"compare_offset": ci.offset, "compare_mask_dst": d,
                "and_offset": dsts[d][0], "counter_write_offsets": writes[:4]}
    return None


def walk_first_text(insts: list, idx: dict, start_off: int, vbase: int) -> dict:
    """Bounded linear walk from a target; first PRINT/PRINTCLEAR string or a named stop."""
    if start_off not in idx:
        return {"status": "no-instruction-at-target", "text": None, "steps": 0, "path": []}
    cur = idx[start_off]
    path = []
    passed_ifs = gotos = calls_skipped = guarded_exits_skipped = 0
    for step in range(WALK_BOUND):
        if cur >= len(insts):
            return {"status": "end-of-decoded-region", "text": None, "steps": step,
                    "path": path, "passed_ifs": passed_ifs, "gotos": gotos,
                    "calls_skipped": calls_skipped, "guarded_exits_skipped": guarded_exits_skipped}
        i = insts[cur]
        path.append("%04X %s" % (i.offset, i.mnemonic))
        base = {"passed_ifs": passed_ifs, "gotos": gotos, "calls_skipped": calls_skipped,
                "guarded_exits_skipped": guarded_exits_skipped, "path": path, "steps": step + 1}
        if i.opcode in (OP_PRINT, OP_PRINTCLEAR):
            rec = i.operands[0].get("por_decoded") if i.operands else None
            if rec and rec.get("status") == "candidate":
                return dict(base, status="text", text=rec["candidate_text"],
                            text_offset=i.offset, mnemonic=i.mnemonic)
            return dict(base, status="non-literal-print", text=None, text_offset=i.offset)
        if i.opcode in (OP_EXIT, OP_RETURN):
            return dict(base, status="exit", text=None)
        if i.opcode == OP_ON_GOTO:
            return dict(base, status="nested-on-goto", text=None)
        if i.opcode == OP_GOTO:
            if not i.operands or "word" not in i.operands[0]:
                return dict(base, status="unresolved-goto", text=None)
            tgt = _target_offset(i.operands[0]["word"], vbase)
            if tgt not in idx:
                return dict(base, status="unresolved-goto", text=None, goto_target=tgt)
            gotos += 1
            cur = idx[tgt]
            continue
        if i.opcode in OP_IF:
            passed_ifs += 1
            guarded = insts[cur + 1] if cur + 1 < len(insts) else None
            skip = guarded is not None and (
                IF_RULE == "skip-all"
                or (IF_RULE == "skip-exit" and guarded.opcode in (OP_EXIT, OP_RETURN)))
            if skip:
                guarded_exits_skipped += 1
                path.append("%04X (skip guarded %s)" % (guarded.offset, guarded.mnemonic))
                cur += 2
                continue
        if i.opcode in CALL_OPS:
            calls_skipped += 1
        cur += 1
    return {"status": "bound", "text": None, "steps": WALK_BOUND, "path": path,
            "passed_ifs": passed_ifs, "gotos": gotos, "calls_skipped": calls_skipped}


def block_map(dec: dict, chain: dict, vbase: int) -> dict:
    """Entry table for one established ON_GOTO, with the first text reached from each entry."""
    insts = dec["insts"]
    idx = {i.offset: k for k, i in enumerate(insts)}
    entries = []
    for s, word in enumerate(chain["entries"]):
        if word is None:
            entries.append({"selector": s, "target_word": None, "target_offset": None,
                            "target_is_instruction_start": False,
                            "walk": {"status": "non-address-entry", "text": None,
                                     "steps": 0, "path": []}})
            continue
        tgt = _target_offset(word, vbase)
        if tgt not in idx and tgt >= dec["decoded_end"]:
            walk = {"status": "beyond-decoded-region", "text": None, "steps": 0, "path": [],
                    "decoder_stop": dec["stop"].kind}
        else:
            walk = walk_first_text(insts, idx, tgt, vbase)
        entries.append({"selector": s, "target_word": word, "target_offset": tgt,
                        "target_is_instruction_start": tgt in idx,
                        "walk": walk})
    return entries


# --------------------------------------------------------------------------
# Observed units (from the two derived tables)
# --------------------------------------------------------------------------


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_observed(geo2: Optional[Path], geo1: Optional[Path], rule: str = "doc") -> list[dict]:
    """Units: one per (area, block, value) with exactly one distinct specific string.

    rule="doc": GEO2 strings after excluding PRESS and the WHAT prompt (the scored rule).
    rule="literal": GEO2 strings with only PRESS excluded (sensitivity case).
    """
    units = []
    if geo2 is not None and geo2.is_file():
        d = json.loads(geo2.read_text(encoding="utf-8"))
        for key, blk in d["blocks"].items():
            if not key.startswith("GEO2.DAX/"):
                continue
            bid = int(key.split("/")[1])
            for v in blk["values"]:
                if rule == "doc":
                    rec = v.get("doc_rule", {})
                    strings = rec.get("strings", [])
                    conflict = rec.get("conflict", False)
                else:
                    # The table records no PRESS entry (149 has an empty list), so the
                    # literal rule is every recorded text, WHAT prompt included.
                    strings = [s["text"] for s in v.get("strings", [])]
                    conflict = v.get("conflict", False)
                if v.get("status") != "specific" or conflict or len(set(strings)) != 1:
                    continue
                units.append({"area": "GEO2", "block": bid, "value": v["value"],
                              "observed": strings[0], "source": "GEO2 table (%s rule)" % rule})
    if geo1 is not None and geo1.is_file() and rule == "doc":
        d = json.loads(geo1.read_text(encoding="utf-8"))
        bid = d["geo"]["block"]
        for v in d["values"]:
            strs = [s["text"] for s in v.get("strings", [])]
            if v.get("status") != "own-specific" or v.get("conflict") or len(set(strs)) != 1:
                continue
            units.append({"area": "GEO1", "block": bid, "value": v["value"],
                          "observed": strs[0], "source": "GEO1 table (OWN walks)"})
    return units


def norm(text: Optional[str]) -> Optional[str]:
    if text is None:
        return None
    return " ".join(text.upper().split())[:TEXT_PREFIX]


# --------------------------------------------------------------------------
# Scoring and verdict
# --------------------------------------------------------------------------


def score(units: list[dict], key: str) -> dict:
    """units: dicts with prediction ``key`` ("pred_0" 0-based, "pred_1" 1-based) and observed text."""
    comp = [u for u in units if u[key] is not None]
    preds = [norm(u[key]) for u in comp]
    obs = [norm(u["observed"]) for u in comp]
    matches = sum(1 for p, o in zip(preds, obs) if p == o)
    rng = random.Random(SEED)
    shuffled = list(obs)
    counts = []
    for _ in range(SHUFFLES):
        rng.shuffle(shuffled)
        counts.append(sum(1 for p, o in zip(preds, shuffled) if p == o))
    n = len(comp)
    if n == 0:
        p, mean = None, None
    else:
        mean = sum(counts) / len(counts)
        p = (1 + sum(1 for c in counts if c >= matches)) / (1 + len(counts))
    return {"n": n, "matches": matches, "shuffle_mean": mean, "shuffle_p": p,
            "shuffles": len(counts)}


def verdict(sc: dict) -> str:
    n, m, mean, p = sc["n"], sc["matches"], sc["shuffle_mean"], sc["shuffle_p"]
    if n < MIN_N or p is None:
        return "INCONCLUSIVE"
    if m >= math.ceil(n / 2) and p <= ALPHA:
        return "PASS"
    if m < mean:
        return "FAIL"
    return "INCONCLUSIVE"


# --------------------------------------------------------------------------
# Driver
# --------------------------------------------------------------------------


def run_block(dax: bytes, entries, data_base, ecl: int, block_id: int, vbase: int,
              units: list[dict]) -> dict:
    entry = E.select_entry(entries, block_id, None)
    dec = decode_entry(dax, entries, data_base, entry)
    chains = find_chains(dec["insts"], vbase)
    out = {"ecl": ecl, "block": block_id, "block_id_toc": entry.block_id,
           "raw_size": entry.raw_size, "decoder_stop": {
               "kind": dec["stop"].kind, "offset": dec["stop"].offset,
               "detail": dec["stop"].detail},
           "decoded_end": dec["decoded_end"], "undecoded_tail_bytes": dec["tail_len"],
           "on_goto": [], "maps": []}
    for ch in chains:
        rec = {"offset": ch["offset"], "selector_word": ch["selector_word"],
               "count": ch["count"], "entries_declared": len(ch["entries"]),
               "chain": ch["chain"], "chain_detail": ch["detail"]}
        out["on_goto"].append(rec)
    est = [c for c in chains if c["chain"] != "not-established"]
    if len(est) == 1:
        ch = est[0]
        ent = block_map(dec, ch, vbase)
        out["maps"].append({"on_goto_offset": ch["offset"], "chain": ch["chain"],
                            "entries": ent})
    elif len(est) > 1:
        out["maps"].append({"status": "multiple-established-on-goto", "count": len(est)})
    out["scored_units"] = []
    for u in units:
        if u["block"] != block_id or u["area"] != "GEO%d" % ecl:
            continue
        s = u["value"] & MASK
        rec = dict(u, selector=s)
        if not est or len(est) != 1:
            rec.update(pred_0=None, pred_1=None, status="chain-not-established")
            out["scored_units"].append(rec)
            continue
        ent = out["maps"][0]["entries"]
        if s < len(ent):
            rec["pred_0"] = ent[s]["walk"].get("text")
            rec["walk_0"] = ent[s]["walk"]["status"]
        else:
            rec["pred_0"] = None
            rec["walk_0"] = "selector-out-of-range"
        if 1 <= s <= len(ent):
            rec["pred_1"] = ent[s - 1]["walk"].get("text")
            rec["walk_1"] = ent[s - 1]["walk"]["status"]
        else:
            rec["pred_1"] = None
            rec["walk_1"] = "selector-out-of-range-1based"
        rec["status"] = "scored"
        out["scored_units"].append(rec)
    return out


def scan_install(install: Path, vbase: int) -> dict:
    """Count ECL1 to ECL8 blocks with an AND-0x7F and an ON_GOTO, and the chain status."""
    summary = {"files": [], "blocks_with_and7f_and_on_goto": 0,
               "of_which_chain_established": 0, "of_which_direct": 0, "of_which_loop": 0,
               "blocks_with_on_goto_only": 0, "blocks_refused": 0}
    listed = []
    for n in range(1, 9):
        try:
            path = E.resolve_source(None, str(install), n)
        except E.EclError:
            summary["files"].append({"ecl": n, "status": "missing"})
            continue
        dax = path.read_bytes()
        entries, data_base = E.parse_dax(dax)
        f = {"ecl": n, "toc": len(entries), "scanned": 0, "not_ecl": 0, "refused": 0}
        for entry in entries:
            try:
                dec = decode_entry(dax, entries, data_base, entry)
            except E.EclError:
                f["refused"] += 1
                summary["blocks_refused"] += 1
                continue
            f["scanned"] += 1
            insts = dec["insts"]
            has_and = any(i.opcode == OP_AND and any(_lit(o) == MASK for o in i.operands)
                          for i in insts)
            has_on = any(i.opcode == OP_ON_GOTO for i in insts)
            if not has_on:
                continue
            chains = find_chains(insts, vbase)
            kinds = [c["chain"] for c in chains]
            if not has_and:
                summary["blocks_with_on_goto_only"] += 1
                continue
            summary["blocks_with_and7f_and_on_goto"] += 1
            if any(k != "not-established" for k in kinds):
                summary["of_which_chain_established"] += 1
                if "direct" in kinds:
                    summary["of_which_direct"] += 1
                if "loop" in kinds:
                    summary["of_which_loop"] += 1
            listed.append({"ecl": n, "toc_index": entry.index, "block_id": entry.block_id,
                           "on_goto": [{"offset": c["offset"], "chain": c["chain"],
                                        "entries": len(c["entries"])} for c in chains]})
        summary["files"].append(f)
    return {"summary": summary, "listed": listed}


def run_all(install: Path, pairs: list[tuple[int, int]], vbase: int,
            geo2: Optional[Path], geo1: Optional[Path]) -> dict:
    units_all = load_observed(geo2, geo1, "doc")
    literal_all = load_observed(geo2, None, "literal")
    results = []
    per_block_inputs = {}
    for ecl, bid in pairs:
        path = E.resolve_source(None, str(install), ecl)
        dax = path.read_bytes()
        entries, data_base = E.parse_dax(dax)
        per_block_inputs["ECL%d" % ecl] = {"sha256": hashlib.sha256(dax).hexdigest()}
        results.append(run_block(dax, entries, data_base, ecl, bid, vbase, units_all))
    # combined verdict over scored units from all requested blocks
    scored = [u for r in results for u in r["scored_units"] if u["status"] == "scored"]
    sc0 = score(scored, "pred_0")
    sc1 = score(scored, "pred_1")
    v0 = verdict(sc0)
    v1 = verdict(sc1)
    lit_scored = []
    for r in results:
        for lu in literal_all:
            if lu["block"] != r["block"] or lu["area"] != "GEO%d" % r["ecl"]:
                continue
            match = [u for u in r["scored_units"] if u["value"] == lu["value"]]
            if match and match[0]["status"] == "scored":
                lit_scored.append(dict(match[0], observed=lu["observed"]))
    sc_lit = score(lit_scored, "pred_0") if lit_scored else None
    return {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "playable": PLAYABLE,
            "rule": "docs/ecl-ongoto-map.md section 1 (pre-registered)",
            "reading": "0-based: entry s = plane2 & 0x7F",
            "vbase": vbase, "vbase_status": "conditional (docs/gfx-ecl-ongoto-test.md T1)",
            "walk_bound": WALK_BOUND, "shuffles": SHUFFLES, "seed": SEED,
            "walk_rule": {"if_rule": IF_RULE, "direct_window": DIRECT_WINDOW},
            "blocks": results, "inputs": per_block_inputs,
            "observed_tables": {"geo2_sha256": _sha(geo2) if geo2 and geo2.is_file() else None,
                                "geo1_sha256": _sha(geo1) if geo1 and geo1.is_file() else None},
            "scoring": {"zero_based": dict(sc0, verdict=v0),
                        "one_based_reported_not_decisive": dict(sc1, verdict=v1),
                        "literal_rule_sensitivity": (dict(sc_lit, verdict=verdict(sc_lit))
                                                    if sc_lit else None)},
            "verdict": v0}


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------


def render_md(doc: dict) -> str:
    L = ["# ECL ON_GOTO map against observed texts", "",
         "Status: STATIC. `playable: false`. Rule: `docs/ecl-ongoto-map.md` section 1 (pre-registered).",
         "Reading: 0-based, entry `s = plane2 & 0x7F`. vbase `0x%04X` (%s)." % (doc["vbase"], doc["vbase_status"]),
         "", "## Verdict", "",
         "- **0-based (decisive): %s**" % doc["verdict"],
         "- n = %d, matches = %d, shuffle mean = %s, shuffle p = %s"
         % (doc["scoring"]["zero_based"]["n"], doc["scoring"]["zero_based"]["matches"],
            _f(doc["scoring"]["zero_based"]["shuffle_mean"]), _f(doc["scoring"]["zero_based"]["shuffle_p"])),
         "- 1-based (reported only): %s, n = %d, matches = %d, p = %s"
         % (doc["scoring"]["one_based_reported_not_decisive"]["verdict"],
            doc["scoring"]["one_based_reported_not_decisive"]["n"],
            doc["scoring"]["one_based_reported_not_decisive"]["matches"],
            _f(doc["scoring"]["one_based_reported_not_decisive"]["shuffle_p"])),
         ""]
    lit = doc["scoring"]["literal_rule_sensitivity"]
    if lit:
        L.append("- Literal-rule sensitivity (GEO2 only PRESS excluded): %s, n = %d, matches = %d, p = %s"
                 % (lit["verdict"], lit["n"], lit["matches"], _f(lit["shuffle_p"])))
        L.append("")
    for b in doc["blocks"]:
        L += ["## ECL%d#%d" % (b["ecl"], b["block"]), "",
              "- decoder stop: `%s` at `0x%04X` (%s); undecoded tail %d bytes"
              % (b["decoder_stop"]["kind"], b["decoder_stop"]["offset"], b["decoder_stop"]["detail"],
                 b["undecoded_tail_bytes"])]
        for o in b["on_goto"]:
            L.append("- ON_GOTO at `0x%04X`: selector `0x%04X`, count %s, declared entries %d, chain **%s** %s"
                     % (o["offset"], o["selector_word"] or 0, o["count"], o["entries_declared"],
                        o["chain"], json.dumps(o["chain_detail"], sort_keys=True)))
        for m in b["maps"]:
            if "entries" in m:
                L += ["", "| sel | target | first text reached | walk status |", "| ---: | --- | --- | --- |"]
                for e in m["entries"]:
                    L.append("| %d | %s | %s | %s |" % (
                        e["selector"], ("`0x%04X`" % e["target_word"]) if e["target_word"] is not None else "-",
                        ("`" + e["walk"]["text"] + "`") if e["walk"].get("text") else "-",
                        e["walk"]["status"]))
            else:
                L.append("- %s" % m)
        L.append("")
    L += ["## Scored units", "", "| unit | value | sel | observed (40) | pred 0-based | status | match |",
          "| --- | ---: | ---: | --- | --- | --- | --- |"]
    for b in doc["blocks"]:
        for u in b["scored_units"]:
            p0 = norm(u["pred_0"])
            ok = (p0 == norm(u["observed"])) if p0 is not None else None
            L.append("| %s#%d | %d | %d | `%s` | %s | %s | %s |" % (
                u["area"], u["block"], u["value"], u["selector"],
                norm(u["observed"]), ("`" + p0 + "`") if p0 else "-",
                u.get("walk_0", u["status"]), "-" if ok is None else ("yes" if ok else "no")))
    L.append("")
    return "\n".join(L)


def _f(x) -> str:
    return "-" if x is None else ("%.4f" % x if isinstance(x, float) else str(x))


def render_scan_md(scan: dict) -> str:
    s = scan["summary"]
    L = ["# ECL1-8 scan: AND-0x7F plus ON_GOTO (count only)", "",
         "Counts only, no claims. `playable: false`.", "",
         "- blocks with an AND-0x7F and an ON_GOTO: %d" % s["blocks_with_and7f_and_on_goto"],
         "  - chain established (direct or loop): %d (direct in %d, loop in %d)"
         % (s["of_which_chain_established"], s["of_which_direct"], s["of_which_loop"]),
         "- blocks with an ON_GOTO and no AND-0x7F: %d" % s["blocks_with_on_goto_only"],
         "- blocks refused by the decoder: %d" % s["blocks_refused"], "",
         "| ECL | TOC | scanned | refused |", "| ---: | ---: | ---: | ---: |"]
    for f in scan["summary"]["files"]:
        if f.get("status") == "missing":
            L.append("| %d | missing | - | - |" % f["ecl"])
        else:
            L.append("| %d | %d | %d | %d |" % (f["ecl"], f["toc"], f["scanned"], f["refused"]))
    L += ["", "## Listed blocks", "", "| ECL | toc index | block id | ON_GOTO chains |", "| ---: | ---: | ---: | --- |"]
    for r in scan["listed"]:
        ch = ", ".join("0x%04X %s (%d)" % (o["offset"], o["chain"], o["entries"]) for o in r["on_goto"])
        L.append("| %d | %d | %d | %s |" % (r["ecl"], r["toc_index"], r["block_id"], ch))
    L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------


def _parse_ecl(text: str) -> int:
    t = text.upper().replace("ECL", "").replace(".DAX", "").strip()
    return int(t)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="ECL ON_GOTO static map against observed texts.")
    ap.add_argument("--install", required=True, help="POOLRAD folder (or its parent)")
    ap.add_argument("--ecl", action="append", default=[], help="ECL1..ECL8 (repeat with --block)")
    ap.add_argument("--block", action="append", default=[], type=int, help="ECL block id")
    ap.add_argument("--scan", action="store_true", help="count AND-0x7F + ON_GOTO blocks in ECL1-8")
    ap.add_argument("--out", required=True, help="output folder; must have a 'data' folder in its path")
    ap.add_argument("--vbase", default=hex(VBASE), help="vaddr base (default conditional 0x98FE)")
    ap.add_argument("--observed-geo2", default=str(OBSERVED_GEO2))
    ap.add_argument("--observed-geo1", default=str(OBSERVED_GEO1))
    ap.add_argument("--if-rule", choices=IF_RULES, default="skip-exit",
                    help="IF branch rule (default skip-exit, the decisive rule); others are sensitivity")
    args = ap.parse_args(argv)
    global IF_RULE
    IF_RULE = args.if_rule
    try:
        install = Path(args.install)
        out = check_out(Path(args.out), install)
        vbase = int(args.vbase, 0)
        out.mkdir(parents=True, exist_ok=True)
        if args.scan:
            scan = scan_install(install, vbase)
            (out / "ecl_ongoto_scan.json").write_text(
                json.dumps(scan, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
            (out / "ecl_ongoto_scan.md").write_text(render_scan_md(scan), encoding="utf-8", newline="\n")
            print(json.dumps(scan["summary"], sort_keys=True))
            return 0
        if not args.ecl or len(args.ecl) != len(args.block):
            raise ToolError("give --ecl and --block in pairs (for example --ecl ECL1 --block 18)")
        pairs = [(_parse_ecl(e), b) for e, b in zip(args.ecl, args.block)]
        doc = run_all(install, pairs, vbase,
                      Path(args.observed_geo2) if args.observed_geo2 else None,
                      Path(args.observed_geo1) if args.observed_geo1 else None)
        (out / "ecl_ongoto_map.json").write_text(
            json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
        (out / "ecl_ongoto_map.md").write_text(render_md(doc), encoding="utf-8", newline="\n")
        print("verdict (0-based): %s  n=%d matches=%d p=%s" % (
            doc["verdict"], doc["scoring"]["zero_based"]["n"],
            doc["scoring"]["zero_based"]["matches"], _f(doc["scoring"]["zero_based"]["shuffle_p"])))
        return 0
    except (ToolError, E.EclError) as exc:
        print("error: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
