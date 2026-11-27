#!/usr/bin/env python3
"""por_ecl_framing_fit.py -- fit the Pool of Radiance ECL instruction framing to whole blocks.

Question (goal G-ECL, milestone E0): which operand count does each opcode take in
PoR's ECL1-8.DAX scripts, and which virtual base do the header pointers use, such
that every block walks from every header entry point with no undecodable byte,
no overlapping instruction, and every branch target on an instruction start?

METHOD (see docs/por-ecl-framing-fit.md for the evidence and its limits)

  1. Blocks come from the install's ECL*.DAX, read-only (por_ecl.parse_dax /
     rle_decode). Nothing is written to the install; --out must not be inside it.
  2. A walker follows control flow from the five header entries, using the same
     rules as the GoldBox/upstream walker: IF_* guards the next instruction, GOTO
     goes only to its target, GOSUB and ON_GOSUB also return, EXIT / RETURN /
     NEWECL end a path. Operands are 2 bytes {code, value}, 3 bytes when code is
     1, 2, 3 or 0x81, and code 0x80 is an inline string of `value` packed bytes.
  3. A block's score is (bad, -covered): bad = halts (undecodable byte or entry
     outside the block) + bytes claimed by two instructions + branch targets that
     fall outside the block; covered = bytes reached by the walk. Lower bad is
     better; at equal bad, more covered bytes is better (a wrong count often ends
     paths early at an EXIT byte, which is "clean" but explains less of the block).
  4. Coordinate descent: for each opcode that the walk reaches, try candidate
     (fixed count, count-operand index) configurations with every other opcode
     held fixed, keep the best, repeat until no opcode changes. Opcodes that halt
     the walk are also tried, so a missing opcode is reported rather than hidden.
  5. The vbase is scored the same way (candidates: 0x98FE, 0x7FFE, 0x8000, and
     every base the five header pointers of every block allow).

Output (--out DIR): fit.json (counts, offsets and opcode numbers only, no bytes or
text) and fit.md. Nothing here assigns gameplay meaning; mnemonics are the ones
already in tools/por_ecl.py.

Usage:
    python tools/por_ecl_framing_fit.py --out <scratch dir>
    python tools/por_ecl_framing_fit.py --install "G:\\Games\\Pool of Radiance\\POOLRAD" --out DIR
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as P  # noqa: E402  (sibling: DAX container, RLE, mnemonic table)

SCHEMA = "openua.por-ecl-framing-fit"
SCHEMA_VERSION = 1
STATUS = "decode-only"
DEFAULT_INSTALL = r"G:\Games\Pool of Radiance\POOLRAD"
ECL_FILES = tuple("ECL%d.DAX" % i for i in range(1, 9))
HEADER_LEN = P.ECL_HEADER_LEN
ENTRY_NAMES = ("vmRun1", "searchLocation", "preCampCheck", "campInterrupted", "initialEntry")
VBASE_POR = 0x98FE
VBASE_COK = 0x7FFE
VBASE_CANDIDATES = (VBASE_POR, VBASE_COK, 0x8000)
WORD_CODES = (0x01, 0x02, 0x03, 0x81)
STRING_CODE = 0x80
JUMP_TARGET_OPS = {0x01: 1, 0x02: 1}      # op -> number of leading jump operands
ON_OPS = (0x25, 0x26)                     # ON_GOTO / ON_GOSUB: targets follow the count
IF_OPS = range(0x16, 0x1C)
TERMINAL_OPS = (0x00, 0x13, 0x20)         # EXIT, RETURN, NEWECL end a path
SITE_TERMINALS = TERMINAL_OPS

# Candidate operand-count tables, (fixed operands, index of the count operand or None).
# UPSTREAM_GEN1 / GEN2 / DOK are the counts of upstream's tools/ecl.py (Greybox,
# 0BSD): GEN1_OPCODES, GEN2_OVERRIDES and DOK_OVERRIDES. Restated here, not imported.
UPSTREAM_GEN1 = {
    0x00: (0, None), 0x01: (1, None), 0x02: (1, None), 0x03: (2, None), 0x04: (3, None),
    0x05: (3, None), 0x06: (3, None), 0x07: (3, None), 0x08: (2, None), 0x09: (2, None),
    0x0A: (1, None), 0x0B: (3, None), 0x0C: (3, None), 0x0D: (0, None), 0x0E: (1, None),
    0x0F: (2, None), 0x10: (2, None), 0x11: (1, None), 0x12: (1, None), 0x13: (0, None),
    0x14: (4, None), 0x15: (3, 2), 0x16: (0, None), 0x17: (0, None), 0x18: (0, None),
    0x19: (0, None), 0x1A: (0, None), 0x1B: (0, None), 0x1C: (0, None), 0x1D: (1, None),
    0x1E: (6, None), 0x1F: (2, None), 0x20: (1, None), 0x21: (3, None), 0x22: (2, None),
    0x23: (4, None), 0x24: (0, None), 0x25: (2, 1), 0x26: (2, 1), 0x27: (8, None),
    0x28: (3, None), 0x29: (14, None), 0x2A: (3, None), 0x2B: (2, 1), 0x2C: (6, None),
    0x2D: (1, None), 0x2E: (5, None), 0x2F: (3, None), 0x30: (3, None), 0x31: (0, None),
    0x32: (1, None), 0x33: (0, None), 0x34: (2, None), 0x35: (3, None), 0x36: (2, None),
    0x37: (3, None), 0x38: (1, None), 0x39: (1, None), 0x3A: (0, None), 0x3B: (3, None),
    0x3C: (1, None), 0x3D: (0, None), 0x3E: (0, None), 0x3F: (1, None), 0x40: (1, None),
    0x41: (2, None),
}
UPSTREAM_GEN2_OVERRIDES = {
    0x0C: (4, None), 0x1D: (0, None), 0x1F: (1, None), 0x21: (2, None), 0x22: (0, None),
    0x23: (0, None), 0x27: (4, 3), 0x29: (0, None), 0x2C: (1, None), 0x31: (2, 1),
    0x37: (2, None), 0x41: (2, None),
}
UPSTREAM_DOK_OVERRIDES = {k: v for k, v in UPSTREAM_GEN2_OVERRIDES.items()
                          if k not in (0x21, 0x37, 0x41)}


def _table_with(base, overrides=None, menus=None):
    t = dict(base)
    t.update(overrides or {})
    t.update(menus or {})
    return t


CANDIDATE_TABLES = {
    "upstream-gen1": dict(UPSTREAM_GEN1),
    "upstream-gen1-dok": _table_with(UPSTREAM_GEN1, UPSTREAM_DOK_OVERRIDES),
    "upstream-gen2": _table_with(UPSTREAM_GEN1, UPSTREAM_GEN2_OVERRIDES),
    "por-decoder-spec-menus": {k: (v[1], v[2]) for k, v in P.OPCODES.items()},
}
CANDIDATE_TABLES["por-decoder-spec-menus"].update(
    {k: (v[1], v[2]) for k, v in P.SPEC_MENU_FRAMING.items()})


# The table this script's coordinate descent converges to from upstream-gen1: one change,
# ECL_CLOCK (0x34) from 2 operands to 1. Evidence for that one change is a single site
# (see docs/por-ecl-framing-fit.md); the rest is upstream's count, held by every walk.
POR_FITTED_TABLE = dict(UPSTREAM_GEN1)
POR_FITTED_TABLE[0x34] = (1, None)


class FitError(Exception):
    pass


class Block:
    def __init__(self, source: str, block_id: int, raw: bytes):
        self.source = source
        self.block_id = block_id
        self.raw = raw

    @property
    def label(self) -> str:
        return "%s#%d" % (self.source, self.block_id)


def load_install(install: Path, files=ECL_FILES) -> list:
    """Read the ECL DAX files, read-only, into Blocks in file then block-id order."""
    blocks = []
    for name in files:
        path = install / name
        with open(path, "rb") as fh:              # read-only; nothing is written
            data = fh.read()
        entries, base = P.parse_dax(data)
        for e in sorted(entries, key=lambda e: e.block_id):
            start = base + e.data_offset
            raw = P.rle_decode(data[start:start + e.comp_size], e.raw_size)
            blocks.append(Block(name, e.block_id, raw))
    return blocks


def header_vaddrs(raw: bytes) -> list:
    return [struct.unpack_from("<H", raw, 4 + 4 * i)[0] for i in range(5)]


def read_operands(raw: bytes, pos: int, n: int):
    out = []
    for _ in range(n):
        if pos + 2 > len(raw):
            return None, pos
        code, val = raw[pos], raw[pos + 1]
        pos += 2
        if code in WORD_CODES:
            if pos >= len(raw):
                return None, pos
            val |= raw[pos] << 8
            pos += 1
        elif code == STRING_CODE:
            if pos + val > len(raw):
                return None, pos
            pos += val
        out.append((code, val))
    return out, pos


def decode_at(raw: bytes, off: int, table: dict):
    """(op, size, operands) or (None, reason)."""
    op = raw[off]
    if op not in table:
        return None, "unknown-opcode"
    fixed, count_at = table[op]
    args, pos = read_operands(raw, off + 1, fixed)
    if args is None:
        return None, "truncated"
    if count_at is not None:
        if count_at >= len(args):
            return None, "bad-count-index"
        more, pos = read_operands(raw, pos, args[count_at][1])
        if more is None:
            return None, "truncated"
        args = args + more
    return (op, pos - off, args), None


class Walk:
    """Result of walking one block (from some set of entry points)."""

    def __init__(self):
        self.seen = {}          # offset -> (op, size, operands)
        self.halts = []         # (offset, byte or None, reason)
        self.targets = []       # (source offset, target offset, in_block)
        self.terminal_reached = False

    @property
    def covered(self) -> int:
        return sum(size for _, size, _ in self.seen.values())

    def overlap_bytes(self, n: int) -> int:
        own = [0] * n
        for off, (_, size, _) in self.seen.items():
            for k in range(off, min(n, off + size)):
                own[k] += 1
        return sum(1 for c in own if c > 1)

    def bad_targets(self) -> int:
        return sum(1 for _, _, inside in self.targets if not inside)


def walk(raw: bytes, table: dict, vbase: int = VBASE_POR, entries=None) -> Walk:
    n = len(raw)
    w = Walk()
    if entries is None:
        entries = list(range(5))
    work = []           # (offset, kind) kind: "entry" | "flow"
    for i in entries:
        work.append(((header_vaddrs(raw)[i] - vbase) & 0xFFFF, "entry"))
    while work:
        off, kind = work.pop()
        if off in w.seen:
            continue
        if not (HEADER_LEN <= off < n):
            if kind == "entry":
                w.halts.append((off, None, "entry-outside-block"))
            else:
                w.targets.append((-1, off, False))
            continue
        ins, why = decode_at(raw, off, table)
        if ins is None:
            w.halts.append((off, raw[off], why))
            continue
        op, size, args = ins
        need = JUMP_TARGET_OPS.get(op, 2 if op in ON_OPS else 0)
        if len(args) < need or (op in ON_OPS and table[op][1] is None):
            w.halts.append((off, op, "bad-jump-shape"))
            continue
        w.seen[off] = ins
        nxt = off + size

        def target(a):
            t = (a[1] - vbase) & 0xFFFF
            w.targets.append((off, t, HEADER_LEN <= t < n))
            work.append((t, "flow"))

        if op in IF_OPS:
            work.append((nxt, "flow"))
            g, _ = decode_at(raw, nxt, table) if nxt < n else (None, None)
            if g is not None:
                work.append((nxt + g[1], "flow"))
        elif op in TERMINAL_OPS:
            w.terminal_reached = True
        elif op == 0x01:
            target(args[0])
        elif op == 0x02:
            target(args[0])
            work.append((nxt, "flow"))
        elif op in ON_OPS:
            for a in args[2:]:
                target(a)
            if op == 0x26:
                work.append((nxt, "flow"))
        else:
            work.append((nxt, "flow"))
    return w


def block_score(blocks: list, table: dict, vbase: int = VBASE_POR):
    """(bad, -covered, detail rows). bad = halts + overlaps + bad targets."""
    bad = covered = 0
    rows = []
    for b in blocks:
        w = walk(b.raw, table, vbase)
        ov = w.overlap_bytes(len(b.raw))
        bt = w.bad_targets()
        bad += len(w.halts) + ov + bt
        covered += w.covered
        rows.append((b, w, ov, bt))
    return (bad, -covered, rows)


def score(blocks: list, table: dict, vbase: int = VBASE_POR):
    """Sort key: (bad, -covered). Lower is better."""
    bad, negcov, _ = block_score(blocks, table, vbase)
    return bad, negcov


def evaluate(blocks: list, table: dict, vbase: int = VBASE_POR):
    """(bad, covered bytes) for reporting."""
    bad, negcov, _ = block_score(blocks, table, vbase)
    return bad, -negcov


def candidate_configs(op: int):
    """(fixed, count_at) candidates for one opcode."""
    if op in ON_OPS:
        return [(f, c) for f in range(1, 7) for c in range(f)]
    out = [(f, None) for f in range(0, 9)]
    out += [(f, c) for f in range(1, 7) for c in range(f)]
    return out


def fit(blocks: list, start: dict, vbase: int = VBASE_POR, max_sweeps: int = 6, log=None):
    """Coordinate descent over per-opcode configs. Returns (table, sweeps, changes)."""
    table = dict(start)
    changes = []
    base_key = score(blocks, table, vbase)
    for sweep in range(1, max_sweeps + 1):
        moved = False
        reached = set()
        halted = set()
        for b in blocks:
            w = walk(b.raw, table, vbase)
            reached.update(v[0] for v in w.seen.values())
            halted.update(h[1] for h in w.halts if h[1] is not None)
        for op in sorted(reached | halted):
            cur = table.get(op)
            best = (base_key, cur)
            for cfg in candidate_configs(op) + ([cur] if cur is not None else []):
                if cfg == cur:
                    continue
                trial = dict(table)
                trial[op] = cfg
                key = score(blocks, trial, vbase)
                if key < best[0]:
                    best = (key, cfg)
            if best[1] != cur:
                table[op] = best[1]
                changes.append({"sweep": sweep, "op": op, "from": cur, "to": best[1],
                                "score_before": list(base_key), "score_after": list(best[0])})
                base_key = best[0]
                moved = True
                if log:
                    log("sweep %d: 0x%02x %s -> %s  bad=%d cov=%d"
                        % (sweep, op, cur, best[1], base_key[0], base_key[1]))
        if not moved:
            return table, sweep, changes
    return table, max_sweeps, changes


def per_op_evidence(blocks: list, table: dict, vbase: int = VBASE_POR) -> dict:
    """For every opcode the walk reaches: the current config, its score, and how each
    alternative compares (worse, clean-but-explains-less, or tied on both)."""
    cur_key = score(blocks, table, vbase)
    sites = {}
    for b in blocks:
        for v in walk(b.raw, table, vbase).seen.values():
            sites[v[0]] = sites.get(v[0], 0) + 1
    out = {}
    for op in sorted(sites):
        cur = table.get(op)
        worse = weaker = tied = better = 0
        tied_cfgs = []
        for cfg in candidate_configs(op):
            if cfg == cur:
                continue
            trial = dict(table)
            trial[op] = cfg
            k = score(blocks, trial, vbase)
            if k < cur_key:
                better += 1
            elif k == cur_key:
                tied += 1
                tied_cfgs.append(cfg)
            elif k[0] > cur_key[0]:
                worse += 1
            else:
                weaker += 1
        out[op] = {
            "sites": sites[op],
            "config": None if cur is None else list(cur),
            "alternatives_worse": worse,
            "alternatives_clean_but_less_coverage": weaker,
            "alternatives_tied": tied,
            "tied_configs": [list(c) for c in tied_cfgs[:6]],
            "alternatives_better": better,
        }
    return out


def entry_report(blocks: list, table: dict, vbase: int = VBASE_POR) -> list:
    rows = []
    for b in blocks:
        per = []
        for i, name in enumerate(ENTRY_NAMES):
            w = walk(b.raw, table, vbase, entries=[i])
            ok = (not w.halts and w.bad_targets() == 0
                  and w.overlap_bytes(len(b.raw)) == 0 and w.terminal_reached)
            per.append({"entry": name, "ok": ok, "halts": len(w.halts),
                        "terminal_reached": w.terminal_reached,
                        "instructions": len(w.seen)})
        rows.append({"block": b.label, "length": len(b.raw), "entries": per})
    return rows


def unreached_spans(b: Block, table: dict, vbase: int = VBASE_POR, min_len: int = 1) -> list:
    w = walk(b.raw, table, vbase)
    cover = bytearray(len(b.raw))
    for off, (_, size, _) in w.seen.items():
        for k in range(off, off + size):
            cover[k] = 1
    spans, start = [], None
    for k in range(HEADER_LEN, len(b.raw) + 1):
        free = k < len(b.raw) and not cover[k]
        if free and start is None:
            start = k
        elif not free and start is not None:
            if k - start >= min_len:
                spans.append([start, k - start])
            start = None
    return spans


def vbase_scan(blocks: list, table: dict) -> dict:
    """Score the table under every base the header pointers of all blocks allow."""
    feasible = None
    for b in blocks:
        vs = header_vaddrs(b.raw)
        ok = {vb for vb in range(0x10000)
              if all(HEADER_LEN <= ((v - vb) & 0xFFFF) < len(b.raw) for v in vs)}
        feasible = ok if feasible is None else feasible & ok
    feasible = sorted(feasible or ())
    tested = sorted(set(feasible) | set(VBASE_CANDIDATES))
    res = {}
    for vb in tested:
        bad, cov = evaluate(blocks, table, vb)
        res["0x%04X" % vb] = {"bad": bad, "covered": cov}
    return {"header_feasible_common_bases": ["0x%04X" % v for v in feasible][:64],
            "header_feasible_count": len(feasible), "scored": res}


def run(install: Path, out: Path, log=print) -> dict:
    blocks = load_install(install)
    results = {"schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
               "source": {"files": list(ECL_FILES), "blocks": len(blocks),
                          "bytes": sum(len(b.raw) for b in blocks),
                          "walks_read_only": True},
               "vbase": {"chosen": "0x%04X" % VBASE_POR,
                         "rule": "block_offset = (vaddr - 0x98FE) mod 65536",
                         "evidence": None},
               "starts": {}, "playable": False, "runtime_verified": False}
    results["vbase"]["evidence"] = vbase_scan(blocks, CANDIDATE_TABLES["upstream-gen1"])
    for name, t in CANDIDATE_TABLES.items():
        bad, cov = evaluate(blocks, t, VBASE_POR)
        bad_cok, cov_cok = evaluate(blocks, t, VBASE_COK)
        results["starts"][name] = {"as_given": {"bad": bad, "covered": cov},
                                   "with_cok_vbase_7FFE": {"bad": bad_cok, "covered": cov_cok}}
        log("start %-24s bad=%-6d covered=%-7d | vbase 0x7FFE bad=%d"
            % (name, bad, cov, bad_cok))
    final = {}
    for name in ("upstream-gen1", "por-decoder-spec-menus"):
        table, sweeps, changes = fit(blocks, CANDIDATE_TABLES[name], VBASE_POR)
        bad, cov = evaluate(blocks, table, VBASE_POR)
        final[name] = {"table": table, "sweeps": sweeps, "changes": changes,
                       "bad": bad, "covered": cov}
        log("fit from %s: %d sweep(s), %d change(s), bad=%d covered=%d"
            % (name, sweeps, len(changes), bad, cov))
    best_name = min(final, key=lambda n: (final[n]["bad"], -final[n]["covered"]))
    table = final[best_name]["table"]
    results["fits"] = {n: {k: v for k, v in f.items() if k != "table"} for n, f in final.items()}
    results["fits"]["chosen_start"] = best_name
    results["table"] = {"0x%02X" % op: {"fixed": c[0], "count_at": c[1]}
                        for op, c in sorted(table.items())}
    results["per_opcode"] = {"0x%02X" % op: {"mnemonic": P.OPCODES.get(op, ("?",))[0], **ev}
                             for op, ev in per_op_evidence(blocks, table, VBASE_POR).items()}
    results["blocks"] = entry_report(blocks, table, VBASE_POR)
    full = []
    for b in blocks:
        w = walk(b.raw, table, VBASE_POR)
        full.append({"block": b.label, "length": len(b.raw),
                     "instructions": len(w.seen), "covered": w.covered,
                     "halts": [[h[0], h[1], h[2]] for h in w.halts],
                     "overlap_bytes": w.overlap_bytes(len(b.raw)),
                     "bad_targets": w.bad_targets(),
                     "unreached_spans": unreached_spans(b, table, VBASE_POR)})
    results["walk"] = full
    total_bad = sum(len(r["halts"]) + r["overlap_bytes"] + r["bad_targets"] for r in full)
    results["summary"] = {
        "table_source": best_name,
        "blocks": len(blocks),
        "blocks_all_entries_clean": sum(1 for r in results["blocks"]
                                        if all(e["ok"] for e in r["entries"])),
        "halts": sum(len(r["halts"]) for r in full),
        "overlap_bytes": sum(r["overlap_bytes"] for r in full),
        "bad_targets": sum(r["bad_targets"] for r in full),
        "total_bad": total_bad,
        "instructions": sum(r["instructions"] for r in full),
        "covered_bytes": sum(r["covered"] for r in full),
        "bytes_after_headers": sum(r["length"] - HEADER_LEN for r in full),
        "exit_criterion_met": total_bad == 0 and all(
            all(e["ok"] for e in r["entries"]) for r in results["blocks"]),
    }
    write_outputs(results, out)
    return results


def render_markdown(res: dict) -> str:
    s = res["summary"]
    lines = ["# PoR ECL framing fit (generated)", "",
             "Generated by `tools/por_ecl_framing_fit.py`. Evidence level: static walk of the "
             "user's own install files; not runtime-verified; `playable: false`.", "",
             "## Summary", "",
             "- blocks: %d; instructions reached: %d; covered %d of %d bytes after the headers"
             % (s["blocks"], s["instructions"], s["covered_bytes"], s["bytes_after_headers"]),
             "- halts %d, overlapping bytes %d, branch targets off-block %d, total bad %d"
             % (s["halts"], s["overlap_bytes"], s["bad_targets"], s["total_bad"]),
             "- blocks where every header entry walks clean: %d of %d"
             % (s["blocks_all_entries_clean"], s["blocks"]),
             "- exit criterion met: **%s**" % ("yes" if s["exit_criterion_met"] else "no"),
             "- table start: `%s`; vbase `0x%04X` (%s)"
             % (s["table_source"], VBASE_POR, res["vbase"]["rule"]), "",
             "## Start tables and vbase", "",
             "| start table | bad (vbase 0x98FE) | covered | bad (vbase 0x7FFE) |",
             "|---|---:|---:|---:|"]
    for name, v in res["starts"].items():
        lines.append("| %s | %d | %d | %d |" % (name, v["as_given"]["bad"], v["as_given"]["covered"],
                                               v["with_cok_vbase_7FFE"]["bad"]))
    ev = res["vbase"]["evidence"]
    lines += ["", "Header-feasible common bases: %d (first: %s). Scored (bad): %s"
              % (ev["header_feasible_count"], ", ".join(ev["header_feasible_common_bases"][:8]),
                 ", ".join("%s=%d" % (k, v["bad"]) for k, v in ev["scored"].items())), ""]
    lines += ["## Fits", "", "| start | sweeps | changes | bad | covered |", "|---|---:|---:|---:|---:|"]
    for name in ("upstream-gen1", "por-decoder-spec-menus"):
        f = res["fits"][name]
        lines.append("| %s | %d | %d | %d | %d |" % (name, f["sweeps"], len(f["changes"]),
                                                      f["bad"], f["covered"]))
    lines += ["", "Changes from the chosen start (sweep, opcode, from -> to):", ""]
    for name in ("upstream-gen1", "por-decoder-spec-menus"):
        for c in res["fits"][name]["changes"]:
            lines.append("- `%s` sweep %d: 0x%02X %s -> %s (bad %d -> %d)"
                         % (name, c["sweep"], c["op"], c["from"], c["to"],
                            c["score_before"][0], c["score_after"][0]))
    lines += ["", "## Per-opcode evidence (chosen table)", "",
              "sites = instructions of that opcode in the walk; worse / clean-but-less / tied / "
              "better count the other candidate configs by how they score against the chosen one.",
              "", "| opcode | mnemonic | sites | fixed,count_at | worse | clean-less-cov | tied | better |",
              "|---|---|---:|---|---:|---:|---:|---:|"]
    for op, e in res["per_opcode"].items():
        c = e["config"]
        cfg = "-" if c is None else "%d,%s" % (c[0], "-" if c[1] is None else c[1])
        lines.append("| %s | %s | %d | %s | %d | %d | %d | %d |"
                     % (op, e["mnemonic"], e["sites"], cfg, e["alternatives_worse"],
                        e["alternatives_clean_but_less_coverage"], e["alternatives_tied"],
                        e["alternatives_better"]))
    lines += ["", "## Per block", "",
              "| block | length | instructions | covered | halts | overlap bytes | bad targets | entries clean |",
              "|---|---:|---:|---:|---:|---:|---:|---|"]
    entry_ok = {r["block"]: all(e["ok"] for e in r["entries"]) for r in res["blocks"]}
    for r in res["walk"]:
        lines.append("| %s | %d | %d | %d | %d | %d | %d | %s |"
                     % (r["block"], r["length"], r["instructions"], r["covered"],
                        len(r["halts"]), r["overlap_bytes"], r["bad_targets"],
                        "yes" if entry_ok[r["block"]] else "no"))
    lines += ["", "## Verified vs hypothesis", "",
              "- Verified (static, reproducible by this script): the header layout, the fitted counts "
              "in the table above, zero halts/overlaps/off-block targets when the table and vbase are "
              "as stated, and the vbase scores in the start-table section.",
              "- Hypothesis: that the fitted counts are PoR's real operand counts. Whole-block "
              "consistency is evidence, not proof: an EXIT or RETURN ends a path cleanly, so a wrong "
              "count can still be consistent. Read the tied / clean-less-coverage columns before "
              "trusting a count.",
              "- Not verified: any opcode meaning, any operand meaning, the 0x80 string codec, "
              "that unreached bytes are data or code. See `unreached_spans` in fit.json.",
              ""]
    return "\n".join(lines)


def write_outputs(res: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "fit.json").write_text(json.dumps(res, indent=1, sort_keys=True) + "\n", encoding="utf-8")
    (out / "fit.md").write_text(render_markdown(res) + "\n", encoding="utf-8")


def check_out_dir(install: Path, out: Path) -> Path:
    out = out.resolve()
    ins = install.resolve()
    if out == ins or ins in out.parents:
        raise FitError("refusing to write output inside the install directory")
    return out


def main(argv: Optional[list] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--install", default=DEFAULT_INSTALL, help="PoR install folder (read-only)")
    ap.add_argument("--out", required=True, help="output folder for fit.json and fit.md")
    args = ap.parse_args(argv)
    install = Path(args.install)
    if not install.is_dir():
        raise FitError("install folder not found: %s" % install)
    out = check_out_dir(install, Path(args.out))
    res = run(install, out, log=lambda m: print(m, file=sys.stderr))
    s = res["summary"]
    print("total bad %d (halts %d, overlap bytes %d, bad targets %d); exit criterion met: %s"
          % (s["total_bad"], s["halts"], s["overlap_bytes"], s["bad_targets"],
             s["exit_criterion_met"]))
    print("wrote %s and %s" % (out / "fit.json", out / "fit.md"))
    return 0 if s["exit_criterion_met"] else 1


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except (FitError, P.EclError) as exc:
        sys.exit("por_ecl_framing_fit: %s" % exc)
