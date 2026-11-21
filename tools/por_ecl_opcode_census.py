#!/usr/bin/env python3
"""Pool of Radiance ECL opcode census: read-only, census-only.

Status: CENSUS-ONLY. ``playable: false``, ``runtime_verified: false``. This tool
assigns NO semantics. It records what the existing framing decoder
(``tools/por_ecl.py``, ``walk_block``) SEES in every decoded ECL block of
ECL1.DAX through ECL8.DAX, under both framings the decoder supports
(``conservative`` and ``spec-menus``). It is the data half of an evidence ledger
for translating the PoR event script (ECL) later; it is not that translation.

Walk: every TOC entry of every archive is decoded with the decoder's own
``parse_dax``, ``rle_decode`` and ``parse_header`` (the same path as
``tools/por_ecl_strings.py``'s ``census_archive``), then walked from byte 22 with
``por_ecl.walk_block``. Blocks are keyed by (area, TOC index), because block ids
can repeat. Blocks whose container, RLE, magic or header check fails are counted
in ``block_status`` and not walked. This tool never hashes or copies payload
bytes; the output holds opcode counts, operand-code counts, offsets and hashes of
the archives only.

Per framing, per area (1-8) and overall, for every opcode (the instruction code
byte):
  * instruction count and the number of blocks it occurs in;
  * operand-count distribution (fixed plus count-driven operand slots the walk
    assigned, as ``por_ecl`` assigned them);
  * operand codes seen per slot. The class labels are the decoder's own
    partition, taken from ``por_ecl``: ``string`` (code 0x80), ``three-byte``
    (codes in ``THREE_BYTE_CODES``) and ``two-byte`` (all others). They are not
    semantic kinds;
  * the mnemonic the decoder assigns (its ``OPCODES`` / ``SPEC_MENU_FRAMING``
    table);
  * occurrences in walks that reached end-of-block (``complete``) versus walks
    that stopped later, so the instruction is in the decoded prefix of a stopped
    walk;
  * linear successor and predecessor context (top 5 opcodes, plus the boundary
    counts ``<start>``, ``<end>``, ``<stop>``; the full tables for the overall
    scope are in the JSON, and ``--opcode`` prints the full tables);
  * the first few locators (ECL area, TOC index, block id, instruction offset).

Also: the walk-stop reasons per block (histogram by framing), decoded-byte
coverage per area, the opcodes seen in only one block (rare), and the opcodes
seen under ``spec-menus`` but never under ``conservative`` (flagged
``framing-dependent``, because their counts rest on an unproven framing).

Usage
  python3 tools/por_ecl_opcode_census.py --install "G:/Games/Pool of Radiance" \\
      --out data/work/por-ecl-opcodes
  python3 tools/por_ecl_opcode_census.py --install "G:/Games/Pool of Radiance" \\
      --opcode 0x11 [--area 2]

``--opcode`` prints that opcode's locators and context tables to stdout for the
overall scope, or for one area with ``--area``. ``--area`` is refused without
``--opcode``: it filters the stdout query and never changes the written census.
``--out`` may be given with ``--opcode`` as well. ``--out`` must sit under a
folder named ``data`` (git-ignored) and never inside the install.

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  opcode-census.json   schema openua.por-ecl-opcode-census, version 1
  opcode-census.md     top 40 by count per framing, framing-dependent and rare
                       opcodes, coverage per area, walk-stop histogram, caveats

Outputs hold no payload bytes and no copyrighted text. Keep them under ``data/``.

Exit codes: 0 outputs written (or the --opcode query printed); 2 named refusal
(bad install or arguments, a missing or unreadable ECL archive, or an unsafe
output location). Nothing is written to the install.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as pe  # noqa: E402
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
from por_map import PorMapError  # noqa: E402
from por_walls import resolve_archive  # noqa: E402

SCHEMA = "openua.por-ecl-opcode-census"
SCHEMA_VERSION = 1
STATUS = "census-only"
TOOL = "tools/por_ecl_opcode_census.py"
ARCHIVE_STEM = "ECL"
AREAS = tuple(range(1, 9))
FRAMINGS = pe.FRAMINGS
ALL = "all"
END_KIND = "end-of-block"
BOUND_START = "<start>"
BOUND_END = "<end>"
BOUND_STOP = "<stop>"
BOUNDARIES = (BOUND_START, BOUND_END, BOUND_STOP)
TOP_CONTEXT = 5
TOP_MD = 40
LOCATOR_CAP = 5
RARE_MAX_BLOCKS = 1
OUT_JSON = "opcode-census.json"
OUT_MD = "opcode-census.md"

CLASS_STRING = "string"
CLASS_THREE = "three-byte"
CLASS_TWO = "two-byte"

FRAMING_DEFINITIONS = {
    "conservative": "stops at the two menu opcodes 0x15 and 0x2B (ambiguous-framing); "
                    "the rest of the block is not decoded",
    "spec-menus": "decodes 0x15 and 0x2B with the count-driven framing of the second "
                  "GoldBox source; everything after a menu depends on that framing",
}

CAVEATS = [
    "The census assigns no semantics. Mnemonics are the decoder's GoldBox-derived "
    "names (docs/por-ecl-decoder.md), not checked against the game.",
    "Nothing here is runtime-verified. No walk is shown to be the code the game "
    "executes, and no opcode is shown to do what its name says.",
    "Walks are linear from byte 22. Successor and predecessor are linear neighbours "
    "in the walk, not control flow. Code after a walk stop is not counted.",
    "'complete' means the walk reached the end of the block under that framing. It "
    "is not evidence that the framing is right.",
    "Framing-dependent opcodes are seen only under spec-menus. Their counts rest on "
    "an unproven framing and must not be presented as established.",
    "Operand classes (string, three-byte, two-byte) are the decoder's width and "
    "payload partition. The census does not claim immediate, variable or any other "
    "semantic kind.",
    "Operand counts are slots the walk assigned (fixed plus count-driven). They are "
    "not a claim about arguments.",
    "Rare opcodes (one block) may be real rarities or artefacts of a walk stop. A "
    "walk that stops early can hide opcodes that would follow it.",
]

NOT_CLAIMED = [
    "no opcode semantics, no FRUA event or message mapping, no playable module",
    "no runtime reachability or execution order is shown",
    "a count is an observation of the linear walk, not a count of what the game runs",
    "an opcode absent from the census is not shown to be absent from the game",
]


class CensusError(Exception):
    """A named refusal: bad install or arguments, or an unsafe output location."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def op_label(op: int) -> str:
    return "0x%02X" % op


def operand_class(code: int) -> str:
    if code == pe.STRING_CODE:
        return CLASS_STRING
    if code in pe.THREE_BYTE_CODES:
        return CLASS_THREE
    return CLASS_TWO


def slot_key(od: dict) -> str:
    return "%s 0x%02X" % (operand_class(od["code"]), od["code"])


def _ranked(counter: Counter) -> list[tuple[str, int]]:
    return sorted(counter.items(), key=lambda kv: (-kv[1], kv[0]))


# --------------------------------------------------------------------------
# Walk records (one per decoded block per framing)
# --------------------------------------------------------------------------


@dataclass(frozen=True)
class Inst:
    offset: int
    opcode: int
    mnemonic: str
    length: int
    slots: tuple  # ((slot label, slot key), ...) in walk order


@dataclass
class WalkRec:
    framing: str
    insts: list
    stop_kind: str
    stop_opcode: Optional[int]
    decoded: int

    @property
    def complete(self) -> bool:
        return self.stop_kind == END_KIND


@dataclass
class BlockRec:
    area: int
    archive: str
    toc_index: int
    block_id: int
    body_bytes: int
    walks: dict  # framing -> WalkRec


def inst_record(inst: pe.Instruction) -> Inst:
    slots = [("op[%d]" % i, slot_key(od)) for i, od in enumerate(inst.operands)]
    slots += [("cnt[%d]" % k, slot_key(od)) for k, od in enumerate(inst.count_operands)]
    return Inst(inst.offset, inst.opcode, inst.mnemonic, inst.length, tuple(slots))


def _decode_block(comp: bytes, raw_size: int) -> tuple[str, Optional[bytes]]:
    try:
        block = pe.rle_decode(comp, raw_size)
    except pe.EclError:
        return "rle-error", None
    if len(block) < 2 or int.from_bytes(block[0:2], "little") != pe.ECL_MAGIC:
        return "non-ecl", None
    try:
        pe.parse_header(block)
    except pe.EclError:
        return "header-error", None
    return "ok", block


def load_census(install: Path, areas: tuple = AREAS) -> tuple[list[dict], list[BlockRec]]:
    """Walk every TOC entry of every ECL archive in both framings. Read only.
    Refuses when an archive is absent or its container is malformed; a partial
    census would read as coverage it does not have."""
    archives: list[dict] = []
    blocks: list[BlockRec] = []
    for area in areas:
        name = "%s%d.DAX" % (ARCHIVE_STEM, area)
        try:
            path = resolve_archive(install, ARCHIVE_STEM, area)
        except PorMapError as exc:
            raise CensusError(str(exc)) from exc
        if path is None:
            raise CensusError("%s not found in the install or its POOLRAD folder" % name)
        data = path.read_bytes()
        try:
            entries, base = pe.parse_dax(data)
        except pe.EclError as exc:
            raise CensusError("%s container error: %s" % (name, exc)) from exc
        status_count: Counter = Counter()
        for e in entries:
            start = base + e.data_offset
            status, block = _decode_block(data[start:start + e.comp_size], e.raw_size)
            status_count[status] += 1
            if block is None:
                continue
            walks = {}
            for framing in FRAMINGS:
                insts, _edges, stop = pe.walk_block(block, framing)
                walks[framing] = WalkRec(
                    framing, [inst_record(i) for i in insts], stop.kind, stop.opcode,
                    sum(i.length for i in insts))
            blocks.append(BlockRec(area, name, e.index, e.block_id,
                                   len(block) - pe.ECL_HEADER_LEN, walks))
        archives.append({"archive": name, "area": area, "file_bytes": len(data),
                         "file_sha256": _sha(data), "toc_entries": len(entries),
                         "block_status": dict(sorted(status_count.items()))})
    return archives, blocks


# --------------------------------------------------------------------------
# Aggregation: one scope (overall or one area) under one framing
# --------------------------------------------------------------------------


@dataclass
class OpAcc:
    count: int = 0
    blocks: set = field(default_factory=set)
    mnemonics: Counter = field(default_factory=Counter)
    nops: Counter = field(default_factory=Counter)
    slots: dict = field(default_factory=dict)  # slot label -> Counter(slot key)
    complete: int = 0
    stopped: int = 0
    succ: Counter = field(default_factory=Counter)
    pred: Counter = field(default_factory=Counter)
    locators: list = field(default_factory=list)


@dataclass
class ScopeAgg:
    framing: str
    scope: object  # ALL or an area number
    ops: dict = field(default_factory=dict)  # opcode -> OpAcc
    blocks_walked: int = 0
    complete_walks: int = 0
    instructions: int = 0
    stop_reasons: Counter = field(default_factory=Counter)
    stop_opcodes: Counter = field(default_factory=Counter)
    decoded: int = 0
    body: int = 0


def build_scope(blocks: list[BlockRec], framing: str, scope: object) -> ScopeAgg:
    sc = ScopeAgg(framing=framing, scope=scope)
    for b in blocks:
        if scope != ALL and b.area != scope:
            continue
        w = b.walks[framing]
        sc.blocks_walked += 1
        sc.complete_walks += 1 if w.complete else 0
        sc.instructions += len(w.insts)
        sc.stop_reasons[w.stop_kind] += 1
        if w.stop_opcode is not None:
            sc.stop_opcodes[op_label(w.stop_opcode)] += 1
        sc.decoded += w.decoded
        sc.body += b.body_bytes
        seq = w.insts
        key = (b.area, b.toc_index)
        for i, ins in enumerate(seq):
            acc = sc.ops.get(ins.opcode)
            if acc is None:
                acc = sc.ops[ins.opcode] = OpAcc()
            acc.count += 1
            acc.blocks.add(key)
            acc.mnemonics[ins.mnemonic] += 1
            acc.nops[len(ins.slots)] += 1
            for label, skey in ins.slots:
                acc.slots.setdefault(label, Counter())[skey] += 1
            if w.complete:
                acc.complete += 1
            else:
                acc.stopped += 1
            pred = op_label(seq[i - 1].opcode) if i > 0 else BOUND_START
            if i + 1 < len(seq):
                succ = op_label(seq[i + 1].opcode)
            else:
                succ = BOUND_END if w.complete else BOUND_STOP
            acc.pred[pred] += 1
            acc.succ[succ] += 1
            if len(acc.locators) < LOCATOR_CAP:
                acc.locators.append({"area": b.area, "toc_index": b.toc_index,
                                     "block_id": b.block_id, "offset": ins.offset})
    return sc


# --------------------------------------------------------------------------
# JSON
# --------------------------------------------------------------------------


def _context_top(counter: Counter) -> list[dict]:
    return [{"opcode": lab, "count": n} for lab, n in _ranked(counter)
            if lab not in BOUNDARIES][:TOP_CONTEXT]


def _context_boundary(counter: Counter) -> dict:
    return {lab: n for lab, n in _ranked(counter) if lab in BOUNDARIES}


def op_json(op: int, acc: OpAcc, framing_dependent: bool, full: bool) -> dict:
    d = {
        "opcode": op_label(op),
        "mnemonic": acc.mnemonics.most_common(1)[0][0],
        "mnemonics_seen": sorted(acc.mnemonics),
        "instructions": acc.count,
        "blocks": len(acc.blocks),
        "framing_dependent": framing_dependent,
        "operand_count_distribution": {str(k): v for k, v in sorted(acc.nops.items())},
        "operand_slots": {lab: dict(sorted(c.items())) for lab, c in sorted(acc.slots.items())},
        "walk_outcome": {
            "in_complete_walk": acc.complete,
            "in_stopped_walk": acc.stopped,
            "fraction_complete": round(acc.complete / acc.count, 6),
        },
        "following_top": _context_top(acc.succ),
        "preceding_top": _context_top(acc.pred),
        "following_boundary": _context_boundary(acc.succ),
        "preceding_boundary": _context_boundary(acc.pred),
        "locators": acc.locators,
    }
    if full:
        d["following_all"] = [{"label": lab, "count": n} for lab, n in _ranked(acc.succ)]
        d["preceding_all"] = [{"label": lab, "count": n} for lab, n in _ranked(acc.pred)]
    return d


def scope_json(sc: ScopeAgg, fd: set, full: bool) -> dict:
    ops = {op_label(op): op_json(op, acc, op_label(op) in fd, full)
           for op, acc in sorted(sc.ops.items())}
    return {
        "walk": {
            "blocks_walked": sc.blocks_walked,
            "complete_walks": sc.complete_walks,
            "incomplete_walks": sc.blocks_walked - sc.complete_walks,
            "instructions": sc.instructions,
            "stop_reasons": dict(sorted(sc.stop_reasons.items())),
            "stop_opcodes": dict(sorted(sc.stop_opcodes.items())),
        },
        "coverage": {
            "body_bytes": sc.body,
            "decoded_bytes": sc.decoded,
            "fraction": round(sc.decoded / sc.body, 6) if sc.body else None,
        },
        "distinct_opcodes": len(ops),
        "opcodes": ops,
    }


def scope_key(scope: object) -> str:
    return ALL if scope == ALL else str(scope)


def build_census(install: Path, areas: tuple = AREAS) -> tuple[dict, dict]:
    archives, blocks = load_census(install, areas)
    scopes: dict = {}
    for framing in FRAMINGS:
        for scope in (ALL,) + tuple(areas):
            scopes[(framing, scope)] = build_scope(blocks, framing, scope)
    seen = {f: set(scopes[(f, ALL)].ops) for f in FRAMINGS}
    fd_ops = sorted(seen["spec-menus"] - seen["conservative"])
    fd = {op_label(o) for o in fd_ops}
    spec_all = scopes[("spec-menus", ALL)]
    framing_dependent = [{
        "opcode": op_label(o),
        "mnemonic": spec_all.ops[o].mnemonics.most_common(1)[0][0],
        "instructions_spec_menus": spec_all.ops[o].count,
        "blocks_spec_menus": len(spec_all.ops[o].blocks),
    } for o in fd_ops]
    framings: dict = {}
    for framing in FRAMINGS:
        rare = []
        for o, acc in sorted(scopes[(framing, ALL)].ops.items()):
            if len(acc.blocks) <= RARE_MAX_BLOCKS:
                rare.append({"opcode": op_label(o), "mnemonic": acc.mnemonics.most_common(1)[0][0],
                             "instructions": acc.count, "block": acc.locators[0]})
        framings[framing] = {
            "rare_opcodes": rare,
            "scopes": {scope_key(s): scope_json(scopes[(framing, s)], fd, s == ALL)
                       for s in (ALL,) + tuple(areas)},
        }
    result = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "runtime_verified": False,
        "assigns_semantics": False,
        "tool": TOOL,
        "areas": list(areas),
        "framing_definitions": FRAMING_DEFINITIONS,
        "archives": archives,
        "framing_dependent_opcodes": framing_dependent,
        "framings": framings,
        "caveats": CAVEATS,
        "not_claimed": NOT_CLAIMED,
    }
    return result, scopes


# --------------------------------------------------------------------------
# Markdown
# --------------------------------------------------------------------------


def _md_cell(text: str) -> str:
    return text.replace("|", "\\|") if text else "-"


def _top_str(items: list[dict]) -> str:
    return ", ".join("%s (%d)" % (x["opcode"], x["count"]) for x in items) or "-"


def _loc_str(loc: dict) -> str:
    return "ECL%d toc %d id %d @0x%04X" % (loc["area"], loc["toc_index"],
                                           loc["block_id"], loc["offset"])


def render_md(result: dict) -> str:
    fdset = {x["opcode"] for x in result["framing_dependent_opcodes"]}
    L: list[str] = []
    L.append("# Pool of Radiance ECL opcode census")
    L.append("")
    L.append("**Status: census only. `playable: false`, `runtime_verified: false`, "
             "`assigns_semantics: false`.** The counts are what the framing decoder "
             "(`tools/por_ecl.py`, `walk_block`) sees in ECL1-8 under each framing. "
             "Nothing here is a verified reading of the event script.")
    L.append("")
    L.append("## Sources")
    L.append("")
    L.append("| Archive | TOC entries | Block status | File SHA-256 |")
    L.append("|---|---:|---|---|")
    for a in result["archives"]:
        st = ", ".join("%s %d" % (k, v) for k, v in a["block_status"].items())
        L.append("| %s | %d | %s | `%s` |" % (a["archive"], a["toc_entries"], st, a["file_sha256"]))
    L.append("")
    L.append("## Totals per framing (overall)")
    L.append("")
    L.append("| Framing | Blocks walked | Complete walks | Instructions | Distinct opcodes |")
    L.append("|---|---:|---:|---:|---:|")
    for f in FRAMINGS:
        s = result["framings"][f]["scopes"][ALL]
        L.append("| %s | %d | %d | %d | %d |" % (f, s["walk"]["blocks_walked"],
                                                 s["walk"]["complete_walks"],
                                                 s["walk"]["instructions"],
                                                 s["distinct_opcodes"]))
    L.append("")
    L.append("## Framing-dependent opcodes")
    L.append("")
    L.append("Seen under `spec-menus` and never under `conservative`. Their counts depend on "
             "the unproven menu framing; do not present them as established.")
    L.append("")
    if result["framing_dependent_opcodes"]:
        L.append("| Opcode | Mnemonic | Instructions (spec-menus) | Blocks (spec-menus) |")
        L.append("|---|---|---:|---:|")
        for x in result["framing_dependent_opcodes"]:
            L.append("| %s | %s | %d | %d |" % (x["opcode"], x["mnemonic"],
                                                 x["instructions_spec_menus"],
                                                 x["blocks_spec_menus"]))
    else:
        L.append("None.")
    L.append("")
    for f in FRAMINGS:
        s_all = result["framings"][f]["scopes"][ALL]
        L.append("## Top %d opcodes by count: %s (overall)" % (TOP_MD, f))
        L.append("")
        L.append("%s" % result["framing_definitions"][f])
        L.append("")
        L.append("| Opcode | Mnemonic | Instructions | Blocks | In complete walk | Operand counts "
                 "| Following (top 5) | Preceding (top 5) | First locator | Framing-dependent |")
        L.append("|---|---|---:|---:|---:|---|---|---|---|---|")
        ranked = sorted(s_all["opcodes"].values(), key=lambda o: (-o["instructions"], o["opcode"]))
        for o in ranked[:TOP_MD]:
            counts = ", ".join("%s: %d" % (k, v) for k, v in o["operand_count_distribution"].items())
            L.append("| %s | %s | %d | %d | %.1f%% | %s | %s | %s | %s | %s |" % (
                o["opcode"], o["mnemonic"], o["instructions"], o["blocks"],
                100.0 * o["walk_outcome"]["fraction_complete"], _md_cell(counts),
                _md_cell(_top_str(o["following_top"])), _md_cell(_top_str(o["preceding_top"])),
                _loc_str(o["locators"][0]) if o["locators"] else "-",
                "yes" if o["opcode"] in fdset else "no"))
        L.append("")
    L.append("## Rare opcodes (one block only)")
    L.append("")
    for f in FRAMINGS:
        rare = result["framings"][f]["rare_opcodes"]
        L.append("### %s" % f)
        L.append("")
        if rare:
            L.append("| Opcode | Mnemonic | Instructions | Only block |")
            L.append("|---|---|---:|---|")
            for r in rare:
                L.append("| %s | %s | %d | %s |" % (r["opcode"], r["mnemonic"], r["instructions"],
                                                     _loc_str(r["block"])))
        else:
            L.append("None.")
        L.append("")
    L.append("## Coverage per area (decoded bytes / block body bytes)")
    L.append("")
    L.append("| Area | " + " | ".join("%s decoded" % f for f in FRAMINGS) + " |")
    L.append("|---|" + "---:|" * len(FRAMINGS))
    for key in [str(a) for a in result["areas"]] + [ALL]:
        cells = []
        for f in FRAMINGS:
            c = result["framings"][f]["scopes"][key]["coverage"]
            frac = "-" if c["fraction"] is None else "%.2f%%" % (100.0 * c["fraction"])
            cells.append("%d / %d (%s)" % (c["decoded_bytes"], c["body_bytes"], frac))
        L.append("| %s | %s |" % (key, " | ".join(cells)))
    L.append("")
    L.append("## Walk-stop reasons per block (overall)")
    L.append("")
    reasons = sorted({r for f in FRAMINGS
                      for r in result["framings"][f]["scopes"][ALL]["walk"]["stop_reasons"]})
    L.append("| Stop reason | " + " | ".join(FRAMINGS) + " |")
    L.append("|---|" + "---:|" * len(FRAMINGS))
    for r in reasons:
        L.append("| %s | %s |" % (r, " | ".join(
            str(result["framings"][f]["scopes"][ALL]["walk"]["stop_reasons"].get(r, 0))
            for f in FRAMINGS)))
    L.append("")
    L.append("## Caveats")
    L.append("")
    for c in result["caveats"]:
        L.append("- %s" % c)
    L.append("")
    L.append("Not claimed:")
    L.append("")
    for c in result["not_claimed"]:
        L.append("- %s" % c)
    L.append("")
    return "\n".join(L)


# --------------------------------------------------------------------------
# --opcode query (stdout)
# --------------------------------------------------------------------------


def _print_opcode(scopes: dict, op: int, area: Optional[int]) -> None:
    scope = area if area is not None else ALL
    label = "area %d" % area if area is not None else "overall"
    fd = {o for o in scopes[("spec-menus", ALL)].ops} - set(scopes[("conservative", ALL)].ops)
    print("opcode %s, scope %s" % (op_label(op), label))
    if op in fd:
        print("FRAMING-DEPENDENT: seen only under spec-menus (unproven framing)")
    for f in FRAMINGS:
        sc = scopes[(f, scope)]
        print("")
        print("[%s]" % f)
        acc = sc.ops.get(op)
        if acc is None:
            print("  not present in this scope under this framing")
            continue
        print("  mnemonic %s; instructions %d; blocks %d; in complete walk %d; in stopped walk %d"
              % (acc.mnemonics.most_common(1)[0][0], acc.count, len(acc.blocks),
                 acc.complete, acc.stopped))
        print("  operand counts: " + ", ".join("%d: %d" % kv for kv in sorted(acc.nops.items())))
        print("  locators (first %d):" % len(acc.locators))
        for loc in acc.locators:
            print("    " + _loc_str(loc))
        print("  following:")
        for lab, n in _ranked(acc.succ):
            print("    %s  %d" % (lab, n))
        print("  preceding:")
        for lab, n in _ranked(acc.pred):
            print("    %s  %d" % (lab, n))


# --------------------------------------------------------------------------
# Output guard and CLI
# --------------------------------------------------------------------------


def check_out(install: Path, out: Path) -> Path:
    try:
        dst = validate_output_dir(install, out)
    except PorSourceError as exc:
        raise CensusError(str(exc)) from exc
    if "data" not in [p.name for p in dst.parents]:
        raise CensusError("output folder must sit under a folder named 'data' (git-ignored); "
                          "got %s" % out.name)
    return dst


def parse_opcode(text: str) -> int:
    try:
        v = int(text, 0)
    except ValueError as exc:
        raise CensusError("--opcode must be a byte such as 0x11, got %r" % text) from exc
    if not 0 <= v <= 0xFF:
        raise CensusError("--opcode must be 0x00..0xFF, got %r" % text)
    return v


def write_outputs(result: dict, md: str, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / OUT_JSON).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                encoding="utf-8", newline="\n")
    (out / OUT_MD).write_text(md, encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--install", required=True,
                    help="Pool of Radiance install folder (ECL<n>.DAX here or in POOLRAD)")
    ap.add_argument("--out", help="output folder (must sit under a folder named data)")
    ap.add_argument("--opcode", help="print this opcode's locators and context (e.g. 0x11)")
    ap.add_argument("--area", type=int, choices=AREAS,
                    help="with --opcode: restrict the stdout query to one area")
    args = ap.parse_args(argv)
    try:
        install = Path(args.install)
        if not install.is_dir():
            raise CensusError("install folder not found")
        if args.area is not None and args.opcode is None:
            raise CensusError("--area filters the --opcode query; give --opcode too")
        op = parse_opcode(args.opcode) if args.opcode is not None else None
        if args.out is None and op is None:
            raise CensusError("give --out OUTDIR (or --opcode 0xNN for a stdout query)")
        dst = check_out(install, Path(args.out)) if args.out is not None else None
        result, scopes = build_census(install)
        if dst is not None:
            write_outputs(result, render_md(result), dst)
            print("wrote %s and %s to %s" % (OUT_JSON, OUT_MD, args.out))
        if op is not None:
            _print_opcode(scopes, op, args.area)
        return 0
    except CensusError as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
