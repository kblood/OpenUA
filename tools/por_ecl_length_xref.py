#!/usr/bin/env python3
"""Pool of Radiance ECL 0x80 length column: static cross-reference search (retail bytes).

Status: STATIC-XREF-ONLY. Read-only, stdlib-only, ``playable: false``. The retail
GAME.OVR and START.EXE are pinned (by size and SHA-256, via por_ecl_codec_static) and
opened read-only. Nothing is written under the install.

Question. The 0x80 unpacker (GAME.OVR:0x8626) takes its byte count from the DGROUP
column at [di+0x7085] (the caller's ``[bp-6]``). The earlier probe searched only the
``[di+disp16]`` form with reg=AL and found no store. This tool widens the search to
every encoding of a memory operand whose displacement is 0x7085 (any base register,
the absolute ``[0x7085]`` form, the ``A0..A3`` moffs form, and ``lea``/immediate
materialisations of 0x7085 that could seed a base pointer), for every byte offset.

Two evidence tiers are kept apart:

  * ``reached``: the instruction start is inside the near-call closure of the seed
    entries (``por_loadpieces_handler.walk``). Far calls are not followed.
  * ``unreached``: the bytes decode, but no reached walk visits them. They may be
    data, or code behind a far call or an indirect jump. They are never evidence.

``DS == DGROUP`` is assumed (the caller addresses the column through DS). Operands
based on BP are reported with ``seg: ss`` and are not treated as the column.

Not established by this tool: the value flowing into a writer (the tool gives the
source operand; tracing it is manual), block copies or string stores whose
destination is computed at run time (counted, not resolved), DGROUP's initial data
image, and any runtime path from the ECL walk to these instructions.

Usage
  python3 tools/por_ecl_length_xref.py --install "PATH/TO/POOLRAD" \\
      -o data/work/por-ecl-length-xref/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_ecl_length_xref.json          schema openua.por-ecl-length-xref, playable: false
  por_ecl_length_xref_report.md     concise Markdown summary of the same

Exit codes: 0 outputs written; 2 named refusal (missing or unpinned install file,
unsafe output location).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_loadpieces_handler as H  # noqa: E402
import por_ecl_codec_static as C  # noqa: E402

SCHEMA = "openua.por-ecl-length-xref"
SCHEMA_VERSION = 1
STATUS = "static-xref-only"
TOOL = "tools/por_ecl_length_xref.py"
OVR_NAME = C.OVR_NAME
EXE_NAME = C.EXE_NAME

# name -> DGROUP displacement. The length column is the one under test.
TARGETS = {
    "len-column": C.COLUMN_LEN,      # 0x7085: read into [bp-6] (the byte count)
    "type-column": C.COLUMN_TYPE,    # 0x7005: compared to 0x80 at 0x07569
    "aux-column": C.COLUMN_AUX,      # 0x7045
}
PRIMARY = "len-column"

# Seed entries for the reachability closure, in file-offset space (GAME.OVR) or
# load-image space (START.EXE, via the MZ header entry point).
OVR_SEEDS = (H.PARSER_ENTRY, C.UNPACK, C.CHAR_MAP, H.HANDLER_0X37, H.DISPATCH_ENTRY)

RM_BASE = {0: ("bx", "si"), 1: ("bx", "di"), 2: ("bp", "si"), 3: ("bp", "di"),
           4: ("si",), 5: ("di",), 6: ("bp",), 7: ("bx",)}
SEG_NAMES = {0x26: "es", 0x2E: "cs", 0x36: "ss", 0x3E: "ds"}
MOFFS_OPS = (0xA0, 0xA1, 0xA2, 0xA3)
# Opcodes whose operand is an implicit memory access (no modrm). Destination ES:DI
# or source DS:SI/BX; the address depends on runtime registers, so it is counted only.
IMPLICIT_WRITE = (0xA4, 0xA5, 0xAA, 0xAB, 0x6C, 0x6D)
IMPLICIT_READ = (0xA6, 0xA7, 0xAC, 0xAD, 0xAE, 0xAF, 0xD7, 0x6E, 0x6F)
ALU_CMP = 7


def _u16(b: bytes) -> int:
    return int.from_bytes(b, "little", signed=False)


def mem_access(op: int, reg: int) -> Optional[tuple[str, Optional[int]]]:
    """(rw, width) of the r/m memory operand of a modrm opcode, or None if unknown.

    rw is one of read, write, rmw (read-modify-write), address (lea, no access),
    or unknown (x87 escape). Width is in bytes (None when not a plain access).
    """
    if op < 0x40 and (op & 7) < 4:
        alu, sub = op >> 3, op & 7
        width = 1 if sub % 2 == 0 else 2
        if alu == ALU_CMP:
            return "read", width
        return ("rmw" if sub < 2 else "read"), width
    if op in (0x80, 0x82):
        return ("read" if reg == ALU_CMP else "rmw"), 1
    if op in (0x81, 0x83):
        return ("read" if reg == ALU_CMP else "rmw"), 2
    table = {
        0x84: ("read", 1), 0x85: ("read", 2), 0x86: ("rmw", 1), 0x87: ("rmw", 2),
        0x88: ("write", 1), 0x89: ("write", 2), 0x8A: ("read", 1), 0x8B: ("read", 2),
        0x8C: ("write", 2), 0x8E: ("read", 2), 0x8F: ("write", 2), 0x8D: ("address", None),
        0xC0: ("rmw", 1), 0xC1: ("rmw", 2), 0xD0: ("rmw", 1), 0xD1: ("rmw", 2),
        0xD2: ("rmw", 1), 0xD3: ("rmw", 2),
        0xC4: ("read", 4), 0xC5: ("read", 4), 0xC6: ("write", 1), 0xC7: ("write", 2),
        0x62: ("read", 4),
    }
    if op in table:
        return table[op]
    if op in (0xF6, 0xF7):
        w = 1 if op == 0xF6 else 2
        if reg in (0, 1):
            return "read", w
        if reg in (2, 3):
            return "rmw", w
        return "read", w
    if op == 0xFE:
        return ("rmw", 1) if reg in (0, 1) else None
    if op == 0xFF:
        if reg in (0, 1):
            return "rmw", 2
        if reg in (2, 4, 6):
            return "read", 2
        if reg in (3, 5):
            return "read", 4
        return None
    if 0xD8 <= op <= 0xDF:
        return "unknown", None
    return None


def mem_operand(img: bytes, ins: H.Insn) -> Optional[dict]:
    """Decode the r/m memory operand of ``ins`` (None if register or no modrm)."""
    if ins.modrm is None or ins.modrm[0] == 3:
        return None
    mod, reg, rm = ins.modrm
    pos = ins.off + len(ins.prefixes) + 1     # the modrm byte follows the 1-byte opcode
    direct = mod == 0 and rm == 6
    if direct:
        disp: Optional[int] = _u16(img[pos + 1:pos + 3])
        base: tuple = ()
    elif mod == 1:
        disp = img[pos + 1]
        if disp & 0x80:
            disp -= 256
        disp &= 0xFFFF
        base = RM_BASE[rm]
    elif mod == 2:
        disp = _u16(img[pos + 1:pos + 3])
        base = RM_BASE[rm]
    else:
        disp = None
        base = RM_BASE[rm]
    seg_override = [SEG_NAMES[p] for p in ins.prefixes if p in SEG_NAMES]
    if seg_override:
        seg = seg_override[0]
    elif base and base[0] == "bp":
        seg = "ss"
    else:
        seg = "ds"
    acc = mem_access(ins.op, reg)
    rw, width = acc if acc is not None else ("unknown", None)
    return {"reg": reg, "rm": rm, "mod": mod, "disp": disp, "direct": direct,
            "base": "+".join(base) if base else "direct", "seg": seg,
            "rw": rw, "width": width}


def _source(ins: H.Insn, m: Optional[dict]) -> Optional[str]:
    op = ins.op
    if m is None:
        return None
    if op in (0x88, 0x86, 0x89, 0x87) or (op < 0x40 and (op & 7) in (0, 1)):
        return (H.REG8 if op % 2 == 0 else H.REG16)[m["reg"]]
    if op == 0x8C:
        return H.SREG[m["reg"]]
    if ins.imm is not None:
        return "imm 0x%x" % ins.imm
    return None


def insn_refs(img: bytes, ins: H.Insn, target: int) -> list[dict]:
    """Every way instruction ``ins`` can touch ``target`` (a DGROUP displacement)."""
    out: list[dict] = []
    m = mem_operand(img, ins)
    if m is not None and m["disp"] is not None and m["disp"] == target:
        out.append({"kind": "direct" if m["direct"] else "indexed", "base": m["base"],
                    "seg": m["seg"], "rw": m["rw"], "width": m["width"],
                    "src": _source(ins, m)})
    if ins.op in MOFFS_OPS and ins.direct == target:
        write = ins.op in (0xA2, 0xA3)
        out.append({"kind": "moffs", "base": "direct", "seg": "ds",
                    "rw": "write" if write else "read",
                    "width": 1 if ins.op % 2 == 0 else 2,
                    "src": ("AL" if ins.op == 0xA2 else "AX") if write else None})
    # An immediate equal to the target is a candidate base pointer (mov reg,imm16 /
    # mov [mem],imm16 / ALU with imm16 / push imm16). Imm8 cannot reach 0x7085.
    if ins.op not in MOFFS_OPS and ins.imm == target:
        out.append({"kind": "imm", "base": "-", "seg": "-", "rw": "materialize",
                    "width": 2, "src": None})
    return out


def _implicit(op: int) -> Optional[str]:
    if op in IMPLICIT_WRITE:
        return "write"
    if op in IMPLICIT_READ:
        return "read"
    return None


def reach_closure(img: bytes, seeds) -> tuple[set, list]:
    """Instruction starts reachable from ``seeds`` through fall-through, branches and
    near calls (each near-call target becomes a new entry). Far calls are not followed."""
    starts: set[int] = set()
    walks: list[dict] = []
    queue = [s for s in seeds if 0 <= s < len(img)]
    done: set[int] = set()
    while queue:
        entry = queue.pop(0)
        if entry in done:
            continue
        done.add(entry)
        w = H.walk(img, entry)
        starts.update(row["at"] for row in w["listing"])
        walks.append({"entry": entry, "instruction_count": w["instruction_count"],
                      "complete": w["complete"],
                      "incomplete": [i["code"] for i in w["incomplete"]],
                      "far_calls": len(w["far_calls"]),
                      "indirect": len(w["indirect"])})
        for c in w["near_calls"]:
            if c["target"] is not None and 0 <= c["target"] < len(img):
                queue.append(c["target"])
    return starts, walks


def exe_image(exe: bytes) -> tuple[bytes, int, int]:
    """(load image, header bytes, entry offset in the load image) from the MZ header."""
    if exe[:2] != b"MZ" or len(exe) < 0x20:
        raise PorSourceError("START.EXE is not an MZ executable")
    hdr = int.from_bytes(exe[8:10], "little") * 16
    ip = int.from_bytes(exe[0x14:0x16], "little")
    cs = int.from_bytes(exe[0x16:0x18], "little")
    if hdr <= 0 or hdr >= len(exe):
        raise PorSourceError("START.EXE header size is out of range")
    entry = ((cs << 4) + ip) & 0xFFFFF
    return exe[hdr:], hdr, entry


def scan(img: bytes, seeds, targets: dict, file_base: int = 0) -> dict:
    """Decode at every byte offset and collect each reference to each target.

    Every offset is tried as an instruction start (superset: a true instruction is
    always among the candidates), so ``reached`` is what separates code from data.
    """
    starts, walks = reach_closure(img, seeds)
    refs: dict[str, list[dict]] = {k: [] for k in targets}
    undecodable: dict[str, int] = {}
    decodable = 0
    mem_seen: dict[str, dict] = {"reached": {}, "unreached": {}}
    implicit = {"reached": {"write": 0, "read": 0}, "unreached": {"write": 0, "read": 0}}
    unknown_rw_reached = 0
    reached_len = 0
    for o in range(len(img)):
        try:
            ins = H.decode(img, o)
        except (H.DecodeError, IndexError) as exc:
            reason = getattr(exc, "reason", "index-past-end")
            undecodable[reason] = undecodable.get(reason, 0) + 1
            continue
        decodable += 1
        tag = "reached" if o in starts else "unreached"
        if tag == "reached":
            reached_len += ins.length
        m = mem_operand(img, ins)
        if m is not None:
            key = "0x%02x" % ins.op
            mem_seen[tag][key] = mem_seen[tag].get(key, 0) + 1
            if tag == "reached" and m["rw"] == "unknown":
                unknown_rw_reached += 1
        imp = _implicit(ins.op)
        if imp is not None:
            implicit[tag][imp] += 1
        for name, t in targets.items():
            for ref in insn_refs(img, ins, t):
                row = dict(ref)
                row.update({"target": name, "disp": t, "disp_hex": "0x%04x" % t,
                            "offset": file_base + o, "mnemonic": ins.name,
                            "bytes": ins.raw.hex(" "), "text": ins.text(),
                            "reached": tag == "reached"})
                refs[name].append(row)
    for name in refs:
        refs[name].sort(key=lambda r: (r["offset"], r["kind"]))
    # DS-based or direct forms only: these are candidates for the column itself.
    writers = {name: [r for r in rows if r["rw"] in ("write", "rmw") and r["seg"] == "ds"]
               for name, rows in refs.items()}
    readers = {name: [r for r in rows if r["rw"] == "read" and r["seg"] == "ds"]
               for name, rows in refs.items()}
    closed = all(w["complete"] for w in walks)
    far_total = sum(w["far_calls"] for w in walks)
    indirect_total = sum(w["indirect"] for w in walks)
    return {
        "scan": {
            "offsets": len(img), "decodable": decodable,
            "undecodable": dict(sorted(undecodable.items())),
            "undecodable_total": sum(undecodable.values()),
            "reached_instruction_starts": len(starts),
            "reached_bytes": reached_len,
            "reached_fraction": round(reached_len / len(img), 6) if img else 0.0,
            "walks": walks,
            "mem_operand_opcodes": {k: sorted_dict(v) for k, v in mem_seen.items()},
            "implicit_string_ops": implicit,
            "reached_unknown_rw_mem_ops": unknown_rw_reached,
        },
        "closure": {
            "walks": len(walks),
            "all_walks_complete": closed,
            "far_calls_in_walks": far_total,
            "indirect_calls_or_jumps_in_walks": indirect_total,
            "closed_under_near_and_no_far": closed and far_total == 0 and indirect_total == 0,
        },
        "refs": refs,
        "writers_ds": writers,
        "readers_ds": readers,
    }


def sorted_dict(d: dict) -> dict:
    return {k: d[k] for k in sorted(d)}


def classify(refs: list[dict]) -> dict:
    """Count references by (reached, kind, rw, seg). Only DS-based or direct forms count
    as the column; SS-based forms are listed separately, not as the column."""
    out: dict[str, int] = {}
    for r in refs:
        key = "%s|%s|%s|%s" % ("reached" if r["reached"] else "unreached",
                               r["kind"], r["rw"], r["seg"])
        out[key] = out.get(key, 0) + 1
    return {k: out[k] for k in sorted(out)}


def analyze(ovr: bytes, exe: bytes) -> dict:
    exe_img, exe_hdr, exe_entry = exe_image(exe)
    ovr_res = scan(ovr, OVR_SEEDS, TARGETS)
    exe_res = scan(exe_img, (exe_entry,), TARGETS, file_base=exe_hdr)
    return {
        "targets": TARGETS,
        "primary_target": PRIMARY,
        "seeds": {OVR_NAME: list(OVR_SEEDS), EXE_NAME: [exe_entry]},
        "files": {OVR_NAME: ovr_res, EXE_NAME: exe_res},
        "summary": {
            OVR_NAME: {name: classify(ovr_res["refs"][name]) for name in TARGETS},
            EXE_NAME: {name: classify(exe_res["refs"][name]) for name in TARGETS},
        },
    }


ASSUMPTIONS = [
    "DS equals DGROUP: the caller addresses the length column through DS ([di+0x7085]).",
    "Reached = near-call closure from the seed entries via por_loadpieces_handler.walk. "
    "Far calls, indirect calls and indirect jumps are counted but not followed.",
    "EXE entry is taken from the MZ header (CS:IP) in load-image space.",
    "Displacement match is exact (disp16 == target) for register-based operands. "
    "The base register value is unknown, so register-based matches are candidates, not proof.",
]

NOT_ESTABLISHED = [
    "Writer attribution is manual. The tool lists matches; the reached writer of 0x7085 "
    "(GAME.OVR:0x07526) is recorded by hand in docs/por-ecl-length-xref.md, not by this tool.",
    "Register-based stores whose base is computed (add/sub/shl on a base register, or a "
    "block copy with DI/ES) are not resolved. Implicit string stores are counted only.",
    "The value written is not traced. The source operand is recorded; tracing it is manual.",
    "DGROUP's initial data image (the EXE load image's data, or a file read into DS:DX) "
    "is not mapped to segment offsets.",
    "No runtime execution: nothing shows the ECL walk reaches these instructions.",
    "Exhaustive proof is claimed only when closure.closed_under_near_and_no_far is true, "
    "and even then only for near-call reachability from the stated seeds.",
]


def probe(install: Path, out: Path) -> dict:
    ovr = C.read_pinned(install, OVR_NAME)
    exe = C.read_pinned(install, EXE_NAME)
    validate_output_dir(install, out)
    res = analyze(ovr, exe)
    doc = {
        "schema": SCHEMA,
        "version": SCHEMA_VERSION,
        "status": STATUS,
        "tool": TOOL,
        "playable": False,
        "sources": {
            OVR_NAME: {"size": len(ovr), "sha256": C._sha(ovr)},
            EXE_NAME: {"size": len(exe), "sha256": C._sha(exe)},
        },
        "assumptions": ASSUMPTIONS,
        "not_established": NOT_ESTABLISHED,
        "result": res,
    }
    write_outputs(doc, out)
    return doc


def render_report(doc: dict) -> str:
    r = doc["result"]
    lines = [
        "# Pool of Radiance ECL 0x80 length column: cross-reference search",
        "",
        "**Status: static-xref-only. `playable: false`.** Read-only. Retail bytes only.",
        "",
        "## Sources (pinned)",
        "",
    ]
    for name, meta in doc["sources"].items():
        lines.append("- `%s`: %d bytes, sha256 `%s`" % (name, meta["size"], meta["sha256"]))
    lines += ["", "## Scan coverage", "",
              "| File | Offsets | Decodable | Undecodable | Reached starts | Reached fraction |",
              "| --- | --- | --- | --- | --- | --- |"]
    for name, f in r["files"].items():
        s = f["scan"]
        lines.append("| %s | %d | %d | %d | %d | %.4f |" % (
            name, s["offsets"], s["decodable"], s["undecodable_total"],
            s["reached_instruction_starts"], s["reached_fraction"]))
    lines += ["", "## Closure", ""]
    for name, f in r["files"].items():
        c = f["closure"]
        lines.append("- %s: walks %d, all complete: %s, far calls: %d, indirect: %d, "
                     "closed (near-only, no far/indirect): %s" % (
                         name, c["walks"], "yes" if c["all_walks_complete"] else "no",
                         c["far_calls_in_walks"], c["indirect_calls_or_jumps_in_walks"],
                         "yes" if c["closed_under_near_and_no_far"] else "no"))
    lines += ["", "## References to the primary target (`len-column`, 0x%04x)" % TARGETS[PRIMARY],
              ""]
    for name, f in r["files"].items():
        rows = f["refs"][PRIMARY]
        lines.append("### %s (%d references)" % (name, len(rows)))
        lines += ["", "| Offset | Bytes | Instruction | Kind | Base | Seg | rw | Width | Reached |",
                  "| --- | --- | --- | --- | --- | --- | --- | --- | --- |"]
        for row in rows:
            if row["kind"] == "imm":
                operand = "imm %s" % row["disp_hex"]
            elif row["kind"] == "direct" or row["kind"] == "moffs":
                operand = "[%s]" % row["disp_hex"]
            else:
                operand = "[%s+%s]" % (row["base"], row["disp_hex"])
            lines.append("| 0x%05x | `%s` | %s %s | %s | %s | %s | %s | %s | %s |" % (
                row["offset"], row["bytes"], row["mnemonic"], operand, row["kind"], row["base"],
                row["seg"], row["rw"], row["width"] if row["width"] is not None else "-",
                "yes" if row["reached"] else "no"))
        lines.append("")
    lines += ["## Not established", ""]
    for item in doc["not_established"]:
        lines.append("- " + item)
    lines.append("")
    return "\n".join(lines)


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_ecl_length_xref.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "por_ecl_length_xref_report.md").write_text(
        render_report(doc), encoding="utf-8", newline="\n")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--install", required=True, type=Path, help="POOLRAD folder (read-only)")
    ap.add_argument("-o", "--out", required=True, type=Path, help="output folder")
    args = ap.parse_args(argv)
    try:
        probe(args.install, args.out)
    except PorSourceError as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    print("written -", args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
