#!/usr/bin/env python3
"""ecl_por_e1.py -- check the PoR ECL framing against observed original-game text (goal G-ECL, E1).

Status: ANALYSIS OF ALREADY-OBSERVED EVIDENCE. ``playable: false``, ``runtime_verified:
false``. No game is run here; the DOS PoR game is not launched (copy-protection codeword
is never guessed or automated).

Inputs (all read-only)
  * the PoR ECL blocks (ECL1-8.DAX) from the install, via tools/por_ecl_framing_fit.py;
  * the observed on-screen strings: data/work/por-text/gate-*/text-gate.json, produced
    by tools/por_text_gate.py from observed DOS PoR runs (RAM dumps before/after an
    event, exact string matches). Each observed string names the block and the operand
    offset it matched under the gate's framing;
  * optionally the E2 trace (data/work/ecl-por/trace.tsv) for the dynamic check.

What it answers (each is reported with the numbers, nothing is rounded up)
  1. Framing check: does the PoR walk (fitted table: upstream gen1 with ECL_CLOCK
     0x34 at one operand, vbase 0x98FE) place every observed string at an operand of a
     PRINT/PRINTCLEAR (or another owner), and does its decoded text equal the observed
     text? Also the same for two comparison tables (the gate's spec-menus table and
     upstream gen1 as is). Observed strings that fail are listed.
  2. Walk-decoded PRINT/PRINTCLEAR sites: how many there are, how many decode to
     printable text, how many have an observed string at the same operand.
  3. Weak opcodes: 0x34, 0x9D, 0x0F, 0x1E, 0x38, 0x3B. Sites, linear neighbours, and
     observed text within the next few walked instructions (owner evidence only).
     0x9D is checked as a byte: is it an instruction start, an operand byte, or unreached.
  4. Unreached bytes: the spans no walk reaches, classified by (a) whether a 16-bit word
     in the block points into the span (address-referenced), (b) whether the span decodes
     linearly to a terminal opcode (code-shaped), (c) otherwise (data-shaped or
     undecodable). ON_GOTO/ON_GOSUB targets are checked against the walk.

Usage
    python tools/ecl_por_e1.py --out data/work/ecl-por/e1 [--install DIR] [--trace data/work/ecl-por/trace.tsv]
"""
from __future__ import annotations

import argparse
import glob
import json
import os
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import por_ecl as P  # noqa: E402
import por_ecl_framing_fit as FIT  # noqa: E402
import ecl_por_host_run as HOST  # noqa: E402  (resolve_install: parent or POOLRAD folder)

SCHEMA = "openua.ecl-por-e1"
SCHEMA_VERSION = 1
STATUS = "observation-analysis"
TEXT_OWNERS = (0x11, 0x12)                  # PRINT, PRINTCLEAR (CoK mnemonics, label only)
WEAK_OPS = (0x34, 0x9D, 0x0F, 0x1E, 0x38, 0x3B)
TERMINALS = (0x00, 0x01, 0x13, 0x20)        # EXIT, GOTO, RETURN, NEWECL end a linear run
NEIGHBOUR_WINDOW = 4
VBASE = FIT.VBASE_POR
TABLES = {
    "por-fitted": FIT.POR_FITTED_TABLE,
    "spec-menus": FIT.CANDIDATE_TABLES["por-decoder-spec-menus"],
    "upstream-gen1": FIT.CANDIDATE_TABLES["upstream-gen1"],
}
DEFAULT_GATES = ROOT / "data" / "work" / "por-text"
DEFAULT_INSTALL = FIT.DEFAULT_INSTALL


class E1Error(Exception):
    pass


# ---- instruction layout (mirrors FIT.decode_at, but keeps operand positions) -----

def operand_layout(raw: bytes, off: int, table: dict):
    """(size, [(operand_pos, code, value), ...]) for the instruction at off, or None."""
    op = raw[off]
    if op not in table:
        return None
    fixed, count_at = table[op]
    pos = off + 1
    ops = []

    def read(n: int) -> bool:
        nonlocal pos
        for _ in range(n):
            if pos + 2 > len(raw):
                return False
            code, val = raw[pos], raw[pos + 1]
            start = pos
            pos += 2
            if code in FIT.WORD_CODES:
                if pos >= len(raw):
                    return False
                val |= raw[pos] << 8
                pos += 1
            elif code == FIT.STRING_CODE:
                if pos + val > len(raw):
                    return False
                pos += val
            ops.append((start, code, val))
        return True

    if not read(fixed):
        return None
    if count_at is not None:
        if count_at >= len(ops) or not read(ops[count_at][2]):
            return None
    return pos - off, ops


class BlockIndex:
    """One block under one table: walked instructions, operand positions, text operands."""

    def __init__(self, label: str, raw: bytes, table: dict):
        self.label = label
        self.raw = raw
        self.table = table
        self.walk = FIT.walk(raw, table, VBASE)
        self.insts = {}
        self.text_operands = {}           # operand pos -> (instruction offset, opcode)
        for off in sorted(self.walk.seen):
            lay = operand_layout(raw, off, table)
            if lay is None:
                continue
            size, ops = lay
            self.insts[off] = (raw[off], size, ops)
            for pos, code, _ in ops:
                if code == FIT.STRING_CODE:
                    self.text_operands[pos] = (off, raw[off])
        self.end_of = {off + size: off for off, (_, size, _) in self.insts.items()}

    def next_off(self, off: int) -> Optional[int]:
        _, size, _ = self.insts[off]
        return off + size if (off + size) in self.insts else None


def index_all(blocks, table: dict) -> dict:
    return {label: BlockIndex(label, raw, table) for label, raw in blocks}


# ---- observed strings -------------------------------------------------------

def load_observed(gate_root: Path) -> list[dict]:
    """Distinct (block, operand offset, text) triples from the text-gate JSON files."""
    seen = {}
    files = sorted(glob.glob(str(gate_root / "gate-*" / "text-gate.json")))
    for path in files:
        doc = json.loads(Path(path).read_text(encoding="utf-8"))
        for s in doc.get("strings", []):
            text = s.get("text")
            for src in s.get("sources", []):
                if src.get("match") not in ("full", None):
                    continue
                label = "%s#%d" % (src["archive"], int(src["block_id"]))
                key = (label, int(src["operand_offset"]), text)
                if key not in seen:
                    seen[key] = {"label": label, "off": int(src["operand_offset"]),
                                 "text": text, "text_length": src.get("text_length"),
                                 "gate_framings": set(), "gate_files": set()}
                seen[key]["gate_framings"].add(src.get("framing"))
                seen[key]["gate_files"].add(os.path.basename(os.path.dirname(path)))
    out = []
    for v in seen.values():
        v["gate_framings"] = sorted(x for x in v["gate_framings"] if x)
        v["gate_files"] = sorted(v["gate_files"])
        out.append(v)
    out.sort(key=lambda v: (v["label"], v["off"]))
    return out


def decode_at(raw: bytes, pos: int) -> Optional[dict]:
    """The PoR candidate decode (tools/por_ecl.py, 6-bit zero-skip) of a 0x80 operand."""
    try:
        op = P.read_operand(raw, pos)
    except P.EclError:
        return None
    if op.code != FIT.STRING_CODE:
        return None
    return P.por_string_record(raw, op)


# ---- E2 trace (dynamic owners) ----------------------------------------------

TEXT_OFF = re.compile(r"t(\d+):")


def dynamic_text_sites(trace: Optional[Path]) -> dict:
    """(label, operand pos) -> set of opcodes whose host request carried that text.
    The trace records text_off = operand pos + 2 (see tests/ecl_por_host.c opnd_read)."""
    out = defaultdict(set)
    if trace is None or not trace.exists():
        return out
    for line in trace.read_text(encoding="utf-8").splitlines():
        if not line.startswith("H\t"):
            continue
        parts = line.split("\t")
        label, op, sig = parts[1], int(parts[3], 16), parts[7] if len(parts) > 7 else ""
        for m in TEXT_OFF.finditer(sig):
            out[(label, int(m.group(1)) - 2)].add(op)
    return out


# ---- 1. framing check -------------------------------------------------------

def check_observed(indexes: dict, blocks_raw: dict, observed: list, dyn: dict) -> list[dict]:
    rows = []
    for o in observed:
        idx = indexes.get(o["label"])
        row = {"block": o["label"], "operand_offset": o["off"], "text_length": o["text_length"],
               "gate_framings": o["gate_framings"], "gate_files": o["gate_files"],
               "text": o["text"]}
        if idx is None:
            row.update(status="block-missing", reached=False)
        elif o["off"] not in idx.text_operands:
            row.update(status="not-reached", reached=False, owner=None)
        else:
            inst, op = idx.text_operands[o["off"]]
            rec = decode_at(idx.raw, o["off"]) or {}
            decoded = rec.get("candidate_text")
            row.update(status="reached", reached=True, owner=op, owner_name=P.OPCODES.get(op, ("?",))[0],
                       owner_is_print=op in TEXT_OWNERS,
                       decoded=decoded, exact=(decoded == o["text"]),
                       decode_status=rec.get("status"),
                       declared_length_ok=(rec.get("count") == o["text_length"])
                       if o["text_length"] is not None else None,
                       dynamic_owners=["0x%02X" % x for x in sorted(dyn.get((o["label"], o["off"]), []))])
        rows.append(row)
    return rows


def rates(rows: list[dict]) -> dict:
    n = len(rows)
    reached = [r for r in rows if r["reached"]]
    print_owner = [r for r in reached if r["owner_is_print"]]
    exact = [r for r in reached if r.get("exact")]
    exact_print = [r for r in print_owner if r.get("exact")]
    texts = {r["text"] for r in rows}
    texts_reached = {r["text"] for r in reached}
    texts_exact = {r["text"] for r in reached if r.get("exact")}
    owners = Counter(r["owner_name"] for r in reached)

    def pct(a, b):
        return round(100.0 * a / b, 1) if b else None

    return {
        "observations": n, "distinct_texts": len(texts),
        "reached": len(reached), "reached_pct": pct(len(reached), n),
        "owner_print_or_printclear": len(print_owner), "owner_print_pct_of_reached": pct(len(print_owner), len(reached)),
        "decode_exact": len(exact), "decode_exact_pct_of_reached": pct(len(exact), len(reached)),
        "decode_exact_print": len(exact_print), "decode_exact_print_pct_of_print_owner": pct(len(exact_print), len(print_owner)),
        "distinct_texts_reached": len(texts_reached), "distinct_texts_exact": len(texts_exact),
        "distinct_texts_exact_pct": pct(len(texts_exact), len(texts)),
        "owners": dict(owners),
        "not_reached": n - len(reached),
        "mismatches": [{"block": r["block"], "operand_offset": r["operand_offset"],
                        "owner": r["owner_name"], "observed": r["text"], "decoded": r.get("decoded")}
                       for r in reached if not r.get("exact")],
    }


def walk_text_sites(indexes: dict, observed_keys: set) -> dict:
    """Every PRINT/PRINTCLEAR text operand the walk decodes."""
    sites, printable, candidates, with_obs, exact_obs = 0, 0, 0, 0, 0
    per_op = Counter()
    for label, idx in indexes.items():
        for pos, (inst, op) in idx.text_operands.items():
            if op not in TEXT_OWNERS:
                continue
            sites += 1
            per_op[P.OPCODES.get(op, ("?",))[0]] += 1
            rec = decode_at(idx.raw, pos) or {}
            if rec.get("status") == "candidate":
                candidates += 1
                txt = rec.get("candidate_text") or ""
                if txt and all(0x20 <= ord(c) <= 0x7E for c in txt):
                    printable += 1
            if (label, pos) in observed_keys:
                with_obs += 1
    return {"print_text_sites": sites, "per_opcode": dict(per_op),
            "candidate_decode": candidates,
            "printable_decode": printable,
            "printable_pct": round(100.0 * printable / sites, 1) if sites else None,
            "with_observed_string_at_same_operand": with_obs}


# ---- 3. weak opcodes --------------------------------------------------------

def weak_report(indexes: dict, observed: list, raw_by_label: dict, dyn: dict) -> dict:
    obs_keys = {(o["label"], o["off"]) for o in observed}
    out = {}
    for op in WEAK_OPS:
        sites = []
        for label, idx in indexes.items():
            for off, (o, size, ops) in idx.insts.items():
                if o != op:
                    continue
                prev = idx.end_of.get(off)
                prev_op = idx.insts[prev][0] if prev in idx.insts else None
                chain, cur, near_text, obs_window = [], off, [], 0
                for _ in range(NEIGHBOUR_WINDOW):
                    nxt = idx.next_off(cur) if cur in idx.insts else None
                    if nxt is None:
                        break
                    chain.append(idx.insts[nxt][0])
                    if any(pos in idx.text_operands for pos, _, _ in idx.insts[nxt][2]):
                        near_text.append(P.OPCODES.get(idx.insts[nxt][0], ("?",))[0])
                        obs_window += sum(1 for pos, _, _ in idx.insts[nxt][2]
                                          if (label, pos) in obs_keys)
                    cur = nxt
                obs_here = [pos for pos, _, _ in ops if (label, pos) in obs_keys]
                sites.append({
                    "block": label, "offset": off, "size": size,
                    "operands": [[code, val] for _, code, val in ops],
                    "previous_opcode": None if prev_op is None else "0x%02X" % prev_op,
                    "next_opcodes": ["0x%02X" % c for c in chain],
                    "text_within_window": near_text,
                    "observed_text_within_window": obs_window,
                    "observed_text_on_this_instruction": len(obs_here),
                    "dynamic_requests_on_this_instruction": sorted(
                        {o2 for pos, _, _ in ops for o2 in dyn.get((label, pos), [])}),
                })
        out["0x%02X" % op] = {"name": P.OPCODES.get(op, ("?",))[0], "sites": len(sites),
                              "detail": sites}
    out["0x9D_as_byte"] = byte_report(indexes, raw_by_label, 0x9D)
    return out


def byte_report(indexes: dict, raw_by_label: dict, value: int) -> dict:
    """Where the byte `value` sits in the walk: instruction start, operand, or unreached."""
    res = {"occurrences": 0, "instruction_start": 0, "operand_byte": 0, "unreached": 0,
           "examples": []}
    for label, raw in raw_by_label.items():
        idx = indexes[label]
        covered = {}
        for off, (o, size, ops) in idx.insts.items():
            for k in range(off, off + size):
                covered[k] = (off, o)
        for k, b in enumerate(raw):
            if b != value:
                continue
            res["occurrences"] += 1
            if k in idx.insts:
                res["instruction_start"] += 1
            elif k in covered:
                res["operand_byte"] += 1
                if len(res["examples"]) < 8:
                    res["examples"].append({"block": label, "offset": k,
                                            "covered_by": {"offset": covered[k][0],
                                                           "opcode": "0x%02X" % covered[k][1]}})
            else:
                res["unreached"] += 1
    return res


def gosub_target_check(indexes: dict) -> dict:
    """ECL7#17 GOSUB at 0x43C (see docs/por-ecl-framing-fit.md): its target word read as an
    offset under the fitted vbase. Reports whether the target is a walked instruction start."""
    label = "ECL7.DAX#17"
    idx = indexes.get(label)
    if idx is None:
        return {"block": label, "status": "missing"}
    res = {"block": label}
    for off in (0x43C,):
        if off not in idx.insts:
            res["gosub_0x43C"] = "not an instruction start under the fitted table"
            continue
        o, size, ops = idx.insts[off]
        word = ops[0][2] if ops else None
        t = ((word - VBASE) & 0xFFFF) if word is not None else None
        res["gosub_0x43C"] = {"opcode": "0x%02X" % o, "size": size,
                              "target_word": None if word is None else "0x%04X" % word,
                              "target_offset": None if t is None else "0x%04X" % t,
                              "target_is_walked_start": t in idx.insts if t is not None else None,
                              "target_in_block": (FIT.HEADER_LEN <= t < len(idx.raw)) if t is not None else None}
    prior = [(k, v) for k, v in idx.insts.items() if k <= 0x43F < k + v[1]]
    res["covering_0x43F"] = [{"offset": k, "opcode": "0x%02X" % v[0]} for k, v in prior]
    res["byte_0x43F"] = "0x%02X" % idx.raw[0x43F] if len(idx.raw) > 0x43F else None
    return res


# ---- 4a. reach extension: ON_GOTO fall-through ------------------------------

def walk_model(raw: bytes, table: dict, on_fallthrough: bool) -> dict:
    """The fit walk's rules (tools/por_ecl_framing_fit.py walk), with one switch: whether
    an ON_GOTO (0x25) that takes no target falls through. Upstream's core does
    (ecl.c: 'Out of range takes none', then break); the fit walk does not add that path.
    With on_fallthrough=False this must reproduce FIT.walk exactly (checked in the tests)."""
    n = len(raw)
    seen, halts, bad_targets = {}, [], 0
    work = [((FIT.header_vaddrs(raw)[i] - VBASE) & 0xFFFF) for i in range(5)]
    while work:
        off = work.pop()
        if off in seen:
            continue
        if not (FIT.HEADER_LEN <= off < n):
            halts.append(off)
            continue
        lay = operand_layout(raw, off, table)
        if lay is None:
            halts.append(off)
            continue
        size, ops = lay
        op = raw[off]
        seen[off] = (op, size, ops)
        nxt = off + size

        def target(val):
            nonlocal bad_targets
            t = (val - VBASE) & 0xFFFF
            if FIT.HEADER_LEN <= t < n:
                work.append(t)
            else:
                bad_targets += 1

        if op in FIT.IF_OPS:
            work.append(nxt)
            g = operand_layout(raw, nxt, table) if nxt < n else None
            if g is not None:
                work.append(nxt + g[0])
        elif op in FIT.TERMINAL_OPS:
            pass
        elif op == 0x01:
            target(ops[0][2])
        elif op == 0x02:
            target(ops[0][2])
            work.append(nxt)
        elif op in (0x25, 0x26):
            for _, _, val in ops[2:]:
                target(val)
            if op == 0x26 or on_fallthrough:
                work.append(nxt)
        else:
            work.append(nxt)
    return {"seen": seen, "halts": halts, "bad_targets": bad_targets}


def walk_check(blocks: list) -> dict:
    """walk_model(on_fallthrough=False) against FIT.walk, block by block."""
    same = differ = 0
    for label, raw in blocks:
        ours = walk_model(raw, FIT.POR_FITTED_TABLE, False)
        ref = FIT.walk(raw, FIT.POR_FITTED_TABLE, VBASE)
        if set(ours["seen"]) == set(ref.seen) and len(ours["halts"]) == len(ref.halts):
            same += 1
        else:
            differ += 1
    return {"blocks_equal": same, "blocks_differ": differ}


def reach_extension(blocks: list) -> dict:
    """Reach with the ON_GOTO fall-through: bytes newly walked, spans closed, consistency."""
    base_bytes = ext_bytes = 0
    halts = bad = overlaps = 0
    newly = []
    for label, raw in blocks:
        b = walk_model(raw, FIT.POR_FITTED_TABLE, False)
        e = walk_model(raw, FIT.POR_FITTED_TABLE, True)
        base_bytes += sum(sz for _, sz, _ in b["seen"].values())
        ext_bytes += sum(sz for _, sz, _ in e["seen"].values())
        halts += len(e["halts"])
        bad += e["bad_targets"]
        own = [0] * len(raw)
        for off, (_, sz, _) in e["seen"].items():
            for k in range(off, min(len(raw), off + sz)):
                own[k] += 1
        overlaps += sum(1 for c in own if c > 1)
        gained = [k for k in e["seen"] if k not in b["seen"]]
        if gained:
            newly.append({"block": label, "new_instructions": len(gained),
                          "new_opcodes": dict(Counter("0x%02X" % e["seen"][k][0] for k in gained))})
    return {"walked_bytes_fit": base_bytes, "walked_bytes_with_on_fallthrough": ext_bytes,
            "halts": halts, "bad_targets": bad, "overlapping_bytes": overlaps,
            "blocks_gaining_instructions": newly}


# ---- 4. unreached spans -----------------------------------------------------

def linear_cover(raw: bytes, start: int, length: int) -> tuple[int, Optional[int]]:
    """Bytes decoded linearly from `start` before the first undecodable byte, the span end
    or an overrun, and the last opcode decoded. Random bytes decode for a few instructions;
    a real code run decodes to its end."""
    ptr, last = start, None
    end = start + length
    while ptr < end:
        lay = operand_layout(raw, ptr, FIT.POR_FITTED_TABLE)
        if lay is None:
            break
        size, _ = lay
        if ptr + size > end:
            break
        last = raw[ptr]
        ptr += size
    return ptr - start, last


def random_baseline(lengths: list[int], trials: int = 5, seed: int = 1) -> dict:
    """Shape classes of uniformly random bytes at the same span lengths (fixed seed)."""
    import random
    rng = random.Random(seed)
    c = Counter()
    for _ in range(trials):
        for length in lengths:
            raw = bytes(rng.randrange(256) for _ in range(length))
            covered, last = linear_cover(raw, 0, length)
            c[shape(covered, length, last)] += 1
    total = sum(c.values()) or 1
    return {k: round(100.0 * v / total, 1) for k, v in sorted(c.items())}


def shape(covered: int, length: int, last: Optional[int]) -> str:
    frac = covered / length
    if frac == 1.0 and last in TERMINALS:
        return "linear-to-terminal"
    if frac == 1.0:
        return "linear-no-terminal"
    if frac >= 0.5:
        return "linear-partial"
    return "linear-short"


def classify_spans(blocks: list, indexes: dict) -> dict:
    """Shape of each unreached span under the fitted table. The word-coincidence count is
    reported against its chance expectation, not used as a class: a 16-bit word that happens
    to equal an address is not a reference."""
    by_class = Counter()
    bytes_by = Counter()
    refs_obs = refs_exp = 0.0
    top = []
    for label, raw in blocks:
        spans = FIT.unreached_spans(FIT.Block(label.split("#")[0], int(label.split("#")[1]), raw),
                                    FIT.POR_FITTED_TABLE, VBASE)
        words = [((raw[k] | (raw[k + 1] << 8)) - VBASE) & 0xFFFF for k in range(len(raw) - 1)]
        for start, length in spans:
            covered, last = linear_cover(raw, start, length)
            cls = shape(covered, length, last)
            refs = sum(1 for t in words if start <= t < start + length)
            expected = len(words) * length / 65536.0
            refs_obs += refs
            refs_exp += expected
            by_class[cls] += 1
            bytes_by[cls] += length
            idx = indexes[label]
            prev = idx.end_of.get(start)
            preceded = "none" if prev is None else "0x%02X" % idx.insts[prev][0]
            top.append({"block": label, "start": start, "bytes": length, "class": cls,
                        "preceded_by": preceded,
                        "linear_bytes": covered, "last_opcode": None if last is None else "0x%02X" % last,
                        "word_coincidences": refs, "chance_expectation": round(expected, 1)})
    top.sort(key=lambda r: -r["bytes"])
    baseline = random_baseline([t["bytes"] for t in top])
    code = [t for t in top if t["class"] == "linear-to-terminal"]
    after_term = Counter(t["preceded_by"] for t in code)
    return {"spans": sum(by_class.values()), "bytes": sum(bytes_by.values()),
            "linear_to_terminal_preceded_by": dict(after_term),
            "random_baseline_pct": baseline,
            "by_class": {k: {"spans": by_class[k], "bytes": bytes_by[k]} for k in by_class},
            "word_coincidences_observed": int(refs_obs),
            "word_coincidences_chance_expectation": round(refs_exp, 1),
            "largest": top[:12]}


# ---- ON_GOTO / ON_GOSUB targets ---------------------------------------------

def on_targets(indexes: dict) -> dict:
    """ON_GOTO/ON_GOSUB: the walk takes every operand after the count as a target
    (tools/por_ecl_framing_fit.py walk), whatever its code. Checked against walked starts."""
    sites = targets = walked = unwalked = out_of_block = 0
    for label, idx in indexes.items():
        for off, (o, size, ops) in idx.insts.items():
            if o not in (0x25, 0x26):
                continue
            sites += 1
            for _, _, val in ops[2:]:
                targets += 1
                t = (val - VBASE) & 0xFFFF
                if not (FIT.HEADER_LEN <= t < len(idx.raw)):
                    out_of_block += 1
                elif t in idx.insts:
                    walked += 1
                else:
                    unwalked += 1
    return {"on_sites": sites, "target_operands": targets, "walked_starts": walked,
            "not_walked_starts": unwalked, "out_of_block": out_of_block}


# ---- E3 input: static host-op sites ------------------------------------------

CORE_OPS = {0x00, 0x01, 0x02, 0x03, 0x04, 0x05, 0x06, 0x07, 0x08, 0x13, 0x14,
            0x16, 0x17, 0x18, 0x19, 0x1A, 0x1B, 0x20, 0x25, 0x26, 0x2A, 0x2F, 0x30, 0x35}


def static_host_sites(indexes: dict) -> list[dict]:
    """Walked instruction sites (all paths, fitted table) whose opcode the core does not run
    itself, i.e. the ones upstream's core hands to the host. SAVE (0x09) is excluded: the
    core runs it and also calls the host only when an operand is text (counted separately)."""
    sites, blocks = Counter(), defaultdict(set)
    text_save = 0
    for label, idx in indexes.items():
        for off, (op, size, ops) in idx.insts.items():
            if op == 0x09 and any(c == FIT.STRING_CODE for _, c, _ in ops):
                text_save += 1
            if op in CORE_OPS or op == 0x09:
                continue
            sites[op] += 1
            blocks[op].add(label)
    rows = [{"op": "0x%02X" % op, "name": P.OPCODES.get(op, ("?",))[0], "static_sites": n,
             "blocks": len(blocks[op])} for op, n in sorted(sites.items(), key=lambda kv: -kv[1])]
    rows.append({"op": "0x09", "name": "SAVE (text operand only)", "static_sites": text_save,
                 "blocks": None})
    return rows


# ---- driver -----------------------------------------------------------------

def run(install: Path, gate_root: Path, trace: Optional[Path], out: Path, log=print) -> dict:
    blocks = [(b.label, b.raw) for b in FIT.load_install(install)]
    raw_by_label = dict(blocks)
    observed = load_observed(gate_root)
    dyn = dynamic_text_sites(trace)
    doc = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
           "playable": False, "runtime_verified": False,
           "vbase": "0x%04X" % VBASE,
           "inputs": {"blocks": len(blocks), "gate_files": len(glob.glob(str(gate_root / "gate-*" / "text-gate.json"))),
                      "observed_observations": len(observed),
                      "dynamic_trace": str(trace) if trace and trace.exists() else None},
           "caveats": [
               "Observed strings are the gate's exact matches of RAM text against candidate decodes; the 6-bit codec is a hypothesis.",
               "A reached operand with a matching decode shows the framing places that text at that operand; it does not prove the owning opcode's meaning (only that it takes an inline string on screen).",
               "Walk is the all-paths static walk; the dynamic trace is one path per entry with empty script memory.",
           ]}
    observed_keys = {(o["label"], o["off"]) for o in observed}
    doc["framing_check"] = {}
    indexes_fitted = None
    for name, table in TABLES.items():
        idx = index_all(blocks, table)
        if name == "por-fitted":
            indexes_fitted = idx
        rows = check_observed(idx, raw_by_label, observed, dyn)
        doc["framing_check"][name] = {"rates": rates(rows), "rows": rows}
        log("%-14s observations %d reached %d owner-print %d decode-exact %d"
            % (name, len(rows), sum(1 for r in rows if r["reached"]),
               sum(1 for r in rows if r.get("owner_is_print")),
               sum(1 for r in rows if r.get("exact"))))
    doc["walk_print_sites"] = walk_text_sites(indexes_fitted, observed_keys)
    doc["weak_opcodes"] = weak_report(indexes_fitted, observed, raw_by_label, dyn)
    doc["gosub_0x43C_check"] = gosub_target_check(indexes_fitted)
    doc["static_host_sites"] = static_host_sites(indexes_fitted)
    doc["walk_model_check"] = walk_check(blocks)
    doc["reach_extension"] = reach_extension(blocks)
    doc["unreached"] = classify_spans(blocks, indexes_fitted)
    doc["on_targets"] = on_targets(indexes_fitted)
    doc["dynamic_check"] = {"observations_with_dynamic_request": sum(
        1 for o in observed if (o["label"], o["off"]) in dyn),
        "dynamic_sites": len(dyn)}
    return doc


def render_md(doc: dict) -> str:
    fc = doc["framing_check"]
    lines = ["# PoR ECL E1: framing against observed text", "",
             "Status: observation analysis. `playable: false`, `runtime_verified: false`. "
             "Text is game text: this summary holds counts and hashes only.", "",
             "## 1. Observed strings under each table", "",
             "| Table | Observations | Reached | Owner PRINT/PRINTCLEAR | Decode exact (of reached) | Distinct texts exact |",
             "|---|---:|---:|---:|---:|---:|"]
    for name, body in fc.items():
        r = body["rates"]
        lines.append("| %s | %d | %d (%s%%) | %d (%s%%) | %d (%s%%) | %d/%d (%s%%) |" % (
            name, r["observations"], r["reached"], r["reached_pct"], r["owner_print_or_printclear"],
            r["owner_print_pct_of_reached"], r["decode_exact"], r["decode_exact_pct_of_reached"],
            r["distinct_texts_exact"], r["distinct_texts"], r["distinct_texts_exact_pct"]))
    r = fc["por-fitted"]["rates"]
    lines += ["", "Owners under the fitted table: %s." % ", ".join(
        "%s %d" % (k, v) for k, v in sorted(r["owners"].items())), "",
        "Mismatches under the fitted table (reached, decode differs): %d. Hashes only:" % len(r["mismatches"])]
    import hashlib
    for m in r["mismatches"]:
        h = hashlib.sha256(m["observed"].encode("utf-8")).hexdigest()[:12]
        d = hashlib.sha256((m["decoded"] or "").encode("utf-8")).hexdigest()[:12]
        lines.append("- %s operand %d owner %s: observed sha %s, decoded sha %s" % (
            m["block"], m["operand_offset"], m["owner"], h, d))
    w = doc["walk_print_sites"]
    lines += ["", "## 2. Walk-decoded PRINT/PRINTCLEAR sites (fitted table)", "",
              "| Quantity | Value |", "|---|---:|",
              "| text sites | %d |" % w["print_text_sites"],
              "| candidate decodes | %d |" % w["candidate_decode"],
              "| printable decodes | %d (%s%%) |" % (w["printable_decode"], w["printable_pct"]),
              "| with an observed string at the same operand | %d |" % w["with_observed_string_at_same_operand"]]
    lines += ["", "## 3. Weak opcodes (fitted table)", ""]
    for op in WEAK_OPS:
        k = "0x%02X" % op
        e = doc["weak_opcodes"][k]
        lines.append("- %s %s: %d sites; observed text on the instruction: %d; a walked text "
                     "operand (any owner) within the next %d instructions: %d; observed text "
                     "within that window: %d"
                     % (k, e["name"], e["sites"],
                        sum(s["observed_text_on_this_instruction"] for s in e["detail"]),
                        NEIGHBOUR_WINDOW, sum(1 for s in e["detail"] if s["text_within_window"]),
                        sum(s["observed_text_within_window"] for s in e["detail"])))
    b9 = doc["weak_opcodes"]["0x9D_as_byte"]
    lines.append("- byte 0x9D: %d occurrences; instruction start %d; operand byte %d; unreached %d"
                 % (b9["occurrences"], b9["instruction_start"], b9["operand_byte"], b9["unreached"]))
    g = doc["gosub_0x43C_check"]
    lines.append("- ECL7#17 GOSUB check: %s" % json.dumps(g.get("gosub_0x43C"), sort_keys=True))
    u = doc["unreached"]
    lines += ["", "## 4. Unreached spans (fitted table)", "",
              "Spans: %d, bytes: %d." % (u["spans"], u["bytes"]), "",
              "| Class | Spans | Bytes |", "|---|---:|---:|"]
    for k, v in sorted(u["by_class"].items()):
        lines.append("| %s | %d | %d |" % (k, v["spans"], v["bytes"]))
    lines += ["", "Shape of unreached spans against uniformly random bytes of the same lengths "
              "(baseline, %%): %s. Linear-to-terminal spans preceded by: %s." % (
                  ", ".join("%s %s" % (k, v) for k, v in u["random_baseline_pct"].items()),
                  ", ".join("%s %d" % (k, v) for k, v in sorted(u["linear_to_terminal_preceded_by"].items()))),
              "Word coincidences (16-bit words naming an address in a span): observed %d, chance %s. "
              "Not used as evidence." % (u["word_coincidences_observed"], u["word_coincidences_chance_expectation"])]
    wm = doc["walk_model_check"]
    re_ = doc["reach_extension"]
    lines += ["", "## 5. ON_GOTO fall-through (reach extension, not adopted)", "",
              "walk_model with fall-through off equals FIT.walk on %d of %d blocks. "
              "With fall-through on: walked bytes %d -> %d, halts %d, overlaps %d, jump operands "
              "outside the block %d."
              % (wm["blocks_equal"], wm["blocks_equal"] + wm["blocks_differ"], re_["walked_bytes_fit"],
                 re_["walked_bytes_with_on_fallthrough"], re_["halts"], re_["overlapping_bytes"],
                 re_["bad_targets"]), ""]
    lines += ["", "## 6. Static host-op sites (E3 input, all paths, fitted table)", "",
              "| Opcode | Name (CoK table) | Static sites | Blocks |", "|---|---|---:|---:|"]
    for r in doc["static_host_sites"]:
        lines.append("| %s | %s | %d | %s |" % (r["op"], r["name"], r["static_sites"],
                                             "-" if r["blocks"] is None else r["blocks"]))
    o = doc["on_targets"]
    lines += ["ON_GOTO/ON_GOSUB: %d sites, %d target operands; %d walked starts, %d not walked, "
              "%d out of block." % (o["on_sites"], o["target_operands"], o["walked_starts"],
                                    o["not_walked_starts"], o["out_of_block"]), ""]
    return "\n".join(lines) + "\n"


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", default=None, help="PoR install (parent or POOLRAD folder)")
    ap.add_argument("--gates", default=str(DEFAULT_GATES), help="folder with gate-*/text-gate.json")
    ap.add_argument("--trace", default=str(ROOT / "data" / "work" / "ecl-por" / "trace.tsv"))
    ap.add_argument("--out", default=str(ROOT / "data" / "work" / "ecl-por" / "e1"))
    args = ap.parse_args(argv)
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    doc = run(HOST.resolve_install(args.install), Path(args.gates), Path(args.trace), out)
    (out / "ecl-por-e1.json").write_text(json.dumps(doc, indent=2, sort_keys=True), encoding="utf-8")
    (out / "ecl-por-e1.md").write_text(render_md(doc), encoding="utf-8")
    print("wrote", out / "ecl-por-e1.json", "and", out / "ecl-por-e1.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
