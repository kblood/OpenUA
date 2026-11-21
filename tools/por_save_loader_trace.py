#!/usr/bin/env python3
"""Pool of Radiance save-loader trace: the `savgam` owner at GAME.OVR:0x1F42C.

Static, read-only probe. It decodes the routine at file offset 0x1F42C to its
`retf` (reusing the 16-bit decoder in por_loadpieces_handler.py), classifies every
memory operand, and reports what the instructions prove:

  - the record fields the routine reads and writes (ES-relative, via far pointer),
  - the DGROUP far-pointer globals it uses,
  - the three far-call literals, and what each one can and cannot be resolved to,
  - the slot-index bound and the 8-byte flag array it fills and indexes,
  - an aliasing hazard in the flag store, derived from the instruction bytes.

It does NOT read SAVGAMA.DAT or SAVGAMJ.DAT beyond hashing them. It claims no save
offset, no save length, no area and no start entry. Every such field stays unknown.

Usage:
    python tools/por_save_loader_trace.py --install "G:/Games/Pool of Radiance/POOLRAD"

Output (default data/work/por-save-loader-trace/retail):
    por_save_loader_trace.json          schema openua.por-save-loader-trace v1
    por_save_loader_trace_report.md

Exit: 0 clean trace, 1 trace diagnostic (output still written), 2 named refusal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import por_loadpieces_handler as lph  # noqa: E402  (repo decoder, reused)

SCHEMA = "openua.por-save-loader-trace"
SCHEMA_VERSION = 1
STATUS = "static-trace-only"
TOOL = "tools/por_save_loader_trace.py"
REPO = HERE.parent
DATA_WORK = REPO / "data" / "work"
INSTALL_ENV = "OPENUA_POR_INSTALL"
DEFAULT_INSTALL = "G:/Games/Pool of Radiance/POOLRAD"

# Pinned install identity: (size, sha256). Hashes are the retail values recorded in
# docs/por-save-wheel-check.md and docs/por-area-evidence.md.
PINS = {
    "GAME.OVR": (206105, "872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614"),
    "START.EXE": (65231, "d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd"),
    "SAVGAMA.DAT": (13137, "abca248371287c43c99e1b34e03394819fca3cf406bed184e7e4fbfe4f0c08f1"),
    "SAVGAMJ.DAT": (13137, "4b64213a9d19d082af6a075b7aa54407c5cfe3883f6ade1f3862283c130d6ca9"),
}
HASH_ONLY = ("START.EXE", "SAVGAMA.DAT", "SAVGAMJ.DAT")

ENTRY = 0x1F42C              # push bp; mov bp,sp
LITERAL_BLOCK = 0x1F565      # layout-only neighbour: \x06savgam (not referenced; see report)
MAX_WALK = 400               # the owner is 55 instructions; the bound only stops runaway decode
STRING_CS_IMM = 0x1426       # `mov di, imm` + `push cs` pass CS:0x1426 as a string pointer
RECORD_SLOT = 0xBF           # ES-relative byte: slot index
RECORD_NEXT = 0x104          # ES-relative far pointer: next record (offset @0x104, seg @0x106)
COUNTER_FIELD = 0x67C        # ES-relative word inside the block at DGROUP 0x49D6

# Phrase-level names used only for the report. They describe what an operand does in
# this routine, not what the save file means. Each carries its evidence offset.
GLOBAL_NAMES = {
    0x5D92: "last-registered record (far ptr, offset word)",
    0x5D94: "last-registered record (far ptr, segment word)",
    0x5D96: "list head (far ptr, offset word)",
    0x5D98: "list head (far ptr, segment word)",
    0x49D6: "far ptr to counter block (offset word)",
    0x49D8: "far ptr to counter block (segment word)",
}

OPS_WRITE_MOV = {0x88, 0x89, 0xA3, 0xC6, 0xC7, 0x8C}
PROBE_LIMIT_NOTE = "no caller, callee body, or save-file read is decoded by this probe"


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _file_sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _access(ins: lph.Insn) -> str:
    if ins.name in ("inc", "dec"):
        return "write"
    if ins.name == "mov" and ins.op in OPS_WRITE_MOV:
        return "write"
    if ins.name == "les":
        return "read"
    if ins.name == "lea":
        return "address"
    return "read"


def _operands(ins: lph.Insn) -> list[dict]:
    """Structured operand facts for one decoded instruction."""
    out: list[dict] = []
    acc = _access(ins)
    if ins.name == "les" and ins.direct is not None:
        out.append({"kind": "dgroup-far-ptr", "addr": ins.direct, "access": "read"})
    elif ins.direct is not None:
        out.append({"kind": "dgroup", "addr": ins.direct, "access": acc})
    if ins.bp_disp is not None:
        out.append({"kind": "bp-local", "disp": ins.bp_disp, "access": acc})
    mem = ins.mem or ""
    m = re.search(r"\[di\+(\d+)\]", mem)
    if m and 0x26 in ins.prefixes:
        out.append({"kind": "es-record-field", "disp": int(m.group(1)), "access": acc})
    m = re.search(r"\[bp\+di(-?\d+)\]", mem)
    if m:
        out.append({"kind": "bp-di-index", "disp": int(m.group(1)), "access": acc})
    if ins.far is not None:
        out.append({"kind": "far-call-literal", "seg": ins.far[0], "off": ins.far[1]})
    if ins.target is not None:
        out.append({"kind": "branch-target", "target": ins.target})
    return out


def _row(ins: lph.Insn) -> dict:
    return {
        "off": ins.off,
        "hex": ins.raw.hex(" "),
        "text": ins.text(),
        "flow": ins.flow,
        "operands": _operands(ins),
    }


def trace(data: bytes, entry: int = ENTRY) -> dict:
    """Decode the routine at `entry` to its retf and collect the facts. Pure: no I/O."""
    diags: list[str] = []
    insns, err = lph.linear(data, entry, MAX_WALK, stop_on_ret=True)
    if err is not None:
        diags.append("decode-error: %s" % err)
    ends_retf = bool(insns) and insns[-1].flow in ("ret", "retf")
    if not ends_retf:
        diags.append("routine did not reach a ret/retf within %d instructions" % MAX_WALK)
    if not insns or insns[0].raw != b"\x55":
        diags.append("entry is not push bp")

    rows = [_row(i) for i in insns]
    fields: dict[int, list[dict]] = {}
    globals_: dict[int, list[dict]] = {}
    bp_refs: dict[int, list[int]] = {}
    calls: list[dict] = []
    imms_by_index: list[tuple[int, int]] = []

    for idx, ins in enumerate(insns):
        for op in _operands(ins):
            k = op["kind"]
            if k == "es-record-field":
                fields.setdefault(op["disp"], []).append(
                    {"off": ins.off, "mnemonic": ins.name, "access": op["access"]})
            elif k in ("dgroup", "dgroup-far-ptr"):
                globals_.setdefault(op["addr"], []).append(
                    {"off": ins.off, "mnemonic": ins.name, "access": op["access"]})
            elif k == "bp-local":
                bp_refs.setdefault(op["disp"], []).append(ins.off)
        if ins.far is not None:
            # The next instruction after a far call: is the return consumed by a branch
            # with no AL test in between? That is a ZF-convention reading, not a proof.
            nxt = insns[idx + 1] if idx + 1 < len(insns) else None
            # Pointer arguments: a `lea` with a bp displacement in the prior 8 instructions.
            buf = None
            for prev in insns[max(0, idx - 8):idx]:
                if prev.name == "lea" and prev.bp_disp is not None:
                    buf = prev.bp_disp
            count = None
            for prev in insns[max(0, idx - 8):idx]:
                if prev.name == "mov ax" and prev.imm is not None:
                    count = prev.imm
            calls.append({
                "off": ins.off,
                "seg": ins.far[0],
                "off16": ins.far[1],
                "resolution": "unresolved: image-relative literal, no load-segment fixup in this probe",
                "buffer_bp_disp": buf,
                "buffer_count_imm": count,
                "return_consumed_by": nxt.name if nxt is not None and nxt.flow in ("jcc",) else None,
            })
        if ins.name == "cmp" and any(o["kind"] == "es-record-field" and o["disp"] == RECORD_SLOT
                                     for o in _operands(ins)) and ins.imm is not None:
            imms_by_index.append((ins.off, ins.imm))

    slot_cap = imms_by_index[0][1] if imms_by_index else None
    flag_store = []
    for ins in insns:
        for op in _operands(ins):
            if op["kind"] == "bp-di-index" and op["access"] == "write":
                flag_store.append({"off": ins.off, "text": ins.text(), "disp": op["disp"]})

    hazards = []
    for call in calls:
        if call["buffer_bp_disp"] is None or call["buffer_count_imm"] is None or slot_cap is None:
            continue
        size = call["buffer_count_imm"]
        base = call["buffer_bp_disp"]
        for st in flag_store:
            if st["disp"] != base:
                continue  # store is not into this buffer's index form
            for i in range(size, slot_cap + 1):
                addr = base + i
                hazards.append({
                    "store_off": st["off"],
                    "index": i,
                    "bp_disp": addr,
                    "aliased_bp_refs": sorted(set(bp_refs.get(addr, []))),
                    "note": "index reachable from the slot cap; writes past the buffer",
                })

    lit_refs = []
    for ins in insns:
        vals = [ins.imm, ins.direct, ins.bp_disp, ins.target]
        for v in vals:
            if v is not None and (v == LITERAL_BLOCK or v == LITERAL_BLOCK - ENTRY):
                lit_refs.append({"off": ins.off, "value": v})

    return {
        "entry": entry,
        "ends_at_retf": ends_retf,
        "last_off": insns[-1].off if insns else None,
        "last_imm": insns[-1].imm if insns else None,
        "instruction_count": len(insns),
        "rows": rows,
        "record_fields": {("0x%X" % k): v for k, v in sorted(fields.items())},
        "dgroup_globals": {("0x%04X" % k): {"name": GLOBAL_NAMES.get(k, "unnamed"), "refs": v}
                           for k, v in sorted(globals_.items())},
        "bp_locals": {str(k): v for k, v in sorted(bp_refs.items())},
        "far_calls": calls,
        "slot_cap": slot_cap,
        "slot_cap_off": imms_by_index[0][0] if imms_by_index else None,
        "flag_stores": flag_store,
        "flag_store_hazards": hazards,
        "literal_block_refs": lit_refs,
        "string_cs_imm": STRING_CS_IMM if any(
            i.imm == STRING_CS_IMM for i in insns) else None,
        "diagnostics": diags,
    }


def _snapshot(install: Path) -> dict:
    out = {}
    for name in PINS:
        p = install / name
        st = p.stat()
        out[name] = {"size": st.st_size, "mtime_ns": st.st_mtime_ns, "sha256": _file_sha(p)}
    return out


def find_install(arg: Optional[str]) -> Path:
    raw = arg or os.environ.get(INSTALL_ENV) or DEFAULT_INSTALL
    return Path(raw)


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    for name in PINS:
        if not (install / name).is_file():
            raise FileNotFoundError("missing install file: %s" % name)
    before = _snapshot(install)
    pin_ok = {}
    for name, (size, sha) in PINS.items():
        pin_ok[name] = before[name]["size"] == size and before[name]["sha256"] == sha
    if not allow_unpinned and not all(pin_ok.values()):
        bad = [n for n, ok in pin_ok.items() if not ok]
        raise ValueError("pin mismatch: %s (use --allow-unpinned to override)" % ", ".join(bad))

    data = (install / "GAME.OVR").read_bytes()
    result = trace(data, ENTRY)
    after = _snapshot(install)
    unchanged = before == after

    diag = list(result["diagnostics"])
    if not unchanged:
        diag.append("install changed during the run")
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "tool": TOOL,
        "playable": False,
        "mappings": [],
        "save_offsets_proven": [],
        "save_lengths_proven": [],
        "area_fields": "unknown",
        "start_entry_fields": "unknown",
        "not_claimed": PROBE_LIMIT_NOTE,
        "pins_match": pin_ok,
        "install_unchanged": unchanged,
        "hashes_before": before,
        "hashes_after": after,
        "trace": result,
        "literal_block": {
            "file_off": LITERAL_BLOCK,
            "text": "savgam (layout neighbour; no operand of the routine references it)",
        },
        "diagnostics": diag,
    }
    clean = result["ends_at_retf"] and not result["diagnostics"] and unchanged
    return doc, (0 if clean else 1)


def render_report(doc: dict) -> str:
    t = doc["trace"]
    L = []
    L.append("# Pool of Radiance save loader trace (GAME.OVR:0x%05X)" % ENTRY)
    L.append("")
    L.append("**Status: %s. `playable: false`. `mappings: []`. No save offset or length is proven.**" % doc["status"])
    L.append("")
    L.append("Install unchanged across the run: **%s**. Pins match: %s." % (
        doc["install_unchanged"], ", ".join("%s=%s" % (k, v) for k, v in doc["pins_match"].items())))
    L.append("")
    L.append("## Control flow")
    L.append("")
    L.append("- Instructions: %d, from 0x%05X to the `retf` at 0x%05X (imm %s)." % (
        t["instruction_count"], ENTRY, t["last_off"], t["last_imm"]))
    L.append("- Diagnostics: %s" % (", ".join(t["diagnostics"]) or "none"))
    L.append("")
    L.append("## Record fields (ES-relative, through the far pointer argument)")
    L.append("")
    L.append("| Field | Refs |")
    L.append("| --- | --- |")
    for k, refs in t["record_fields"].items():
        L.append("| `%s` | %s |" % (k, "; ".join("0x%05X %s (%s)" % (r["off"], r["mnemonic"], r["access"]) for r in refs)))
    L.append("")
    L.append("## DGROUP globals")
    L.append("")
    L.append("| Address | Role (instruction-derived, not a save field) | Refs |")
    L.append("| --- | --- | --- |")
    for k, v in t["dgroup_globals"].items():
        L.append("| `%s` | %s | %s |" % (k, v["name"], "; ".join("0x%05X %s (%s)" % (r["off"], r["mnemonic"], r["access"]) for r in v["refs"])))
    L.append("")
    L.append("## Far calls (unresolved)")
    L.append("")
    for c in t["far_calls"]:
        buf = ("buffer at bp%+d, count %s" % (c["buffer_bp_disp"], c["buffer_count_imm"])
               if c["buffer_bp_disp"] is not None else "no buffer argument found")
        L.append("- `0x%05X`: `call 0x%04X:0x%04X`, %s, return consumed by `%s`. %s" % (
            c["off"], c["seg"], c["off16"], buf,
            c["return_consumed_by"] or "no branch", c["resolution"]))
    L.append("")
    L.append("## Slot index and flag store")
    L.append("")
    L.append("- Slot cap: `cmp byte [record+0xBF], %s` at 0x%05X." % (t["slot_cap"], t["slot_cap_off"] or 0))
    L.append("- Flag-store instructions: %s" % (", ".join("0x%05X `%s`" % (s["off"], s["text"]) for s in t["flag_stores"]) or "none"))
    L.append("")
    if t["flag_store_hazards"]:
        L.append("**Aliasing hazard (instruction-derived).** Index domain 0..%s; the flag buffer is %s bytes. "
                 "Indices past the buffer write into the caller's locals:" % (
                     t["slot_cap"], t["far_calls"][0]["buffer_count_imm"] if t["far_calls"] else "?"))
        L.append("")
        for h in t["flag_store_hazards"]:
            L.append("- store 0x%05X index %d -> bp%+d, aliased refs %s" % (
                h["store_off"], h["index"], h["bp_disp"],
                ", ".join("0x%05X" % r for r in h["aliased_bp_refs"]) or "none"))
        L.append("")
        L.append("Reachability and the runtime effect are not established. The store needs a registered node "
                 "whose slot byte is 8, which the allocator assigns only when all eight slots are already "
                 "flagged, and a non-zero callee result (the `jz` after the call at 0x%05X) for that node." % (
                     next((c["off"] for c in t["far_calls"] if c["return_consumed_by"] == "jz"), -1)))
        L.append("")
    L.append("## Literal and string operands")
    L.append("")
    L.append("- Operands equal to the layout literal `0x%05X` (or its offset from the entry): %s." % (
        LITERAL_BLOCK, "none" if not t["literal_block_refs"] else str(t["literal_block_refs"])))
    L.append("- CS-relative string pointer `CS:0x%04X` (from `mov di, imm` then `push cs`): %s." % (
        STRING_CS_IMM, "present" if t["string_cs_imm"] is not None else "absent"))
    L.append("")
    L.append("## Not claimed")
    L.append("")
    L.append("- No save-file offset or length. `SAVGAMA.DAT` and `SAVGAMJ.DAT` are hashed, not read.")
    L.append("- No area, block, or start-entry field. No `playable` module.")
    L.append("- The three far callees are not decoded, so their semantics, including the flag-array fill, are unknown.")
    L.append("")
    return "\n".join(L)


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_save_loader_trace.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    (out / "por_save_loader_trace_report.md").write_text(render_report(doc), encoding="utf-8")


def _refuse_out(out: Path, install: Path) -> Optional[str]:
    o = out.resolve()
    if o == install.resolve() or install.resolve() in o.parents or o in install.resolve().parents:
        return "output must not be inside or contain the install"
    dw = DATA_WORK.resolve()
    if dw not in o.parents and o != dw:
        return "output must be under data/work"
    return None


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--install", help="PoR install folder (default: $%s or %s)" % (INSTALL_ENV, DEFAULT_INSTALL))
    ap.add_argument("-o", "--output", default=str(DATA_WORK / "por-save-loader-trace" / "retail"))
    ap.add_argument("--allow-unpinned", action="store_true")
    args = ap.parse_args(argv)
    install = find_install(args.install)
    out = Path(args.output)
    if not out.is_absolute():
        out = (REPO / out).resolve()
    why = _refuse_out(out, install)
    if why:
        print("refused: %s" % why, file=sys.stderr)
        return 2
    try:
        doc, code = probe(install, out, args.allow_unpinned)
    except (FileNotFoundError, ValueError) as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    print("trace: %d instructions, retf at 0x%05X, far calls %d, hazards %d, install unchanged %s" % (
        doc["trace"]["instruction_count"], doc["trace"]["last_off"], len(doc["trace"]["far_calls"]),
        len(doc["trace"]["flag_store_hazards"]), doc["install_unchanged"]))
    print("wrote %s" % out)
    return code


if __name__ == "__main__":
    raise SystemExit(main())
