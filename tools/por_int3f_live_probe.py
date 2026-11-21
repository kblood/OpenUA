#!/usr/bin/env python3
"""Verify live INT 3Fh dispatch observations against the pinned START.EXE.

playable: false. This tool does NOT launch DOSBox-X. It reads debugger snapshot text files that
a logged run wrote (the recipe is in docs/por-int3f-live-dispatch.md), checks each event against
the pinned install, and reports what the live bytes show. It never writes into the install.

Event kinds (each is one debugger stop plus the dumps taken there):

  entry   REGS|FRAME|CALLER   Stop at the INT 3Fh handler entry (routine A, 12C6:02E6).
                              FRAME = `D SS:SP` dump (the INT frame: IP, CS, FLAGS).
                              CALLER = `D CS:(IP-16)` dump of the interrupted code.
                              Checks the frame, that the caller holds CD 3F before its inline
                              word, and the inline word (the proc word routine A pushes). The
                              inline word is also looked up among START.EXE's static `CD 3F`
                              sites (static cross-reference only).
  callf   REGS|PTR|TARGET     Stop at routine A's `callf [43F0h]` (12C6:032A).
                              PTR = `D DS:43F0` dump (the far pointer).
                              TARGET = `D seg:off` dump of the pointer's target, or `-`.
                              Classifies the target: `retf-noop` when its first byte is CB.

Every REGS file is a register panel as printed by DOSBox-X. The stop address must be the one
named above; a stop elsewhere is reported as a mismatch, not accepted.

Usage:
  python tools/por_int3f_live_probe.py --install PATH/TO/POOLRAD --snapshots SNAPDIR \
      --event "entry|regs-1.txt|frame-1.txt|caller-1.txt" \
      --event "callf|regs-2.txt|ptr-2.txt|target-2.txt" -o out/

Exit 0 every event matched; 1 an event did not match (reported); 2 named refusal (unpinned or
missing input, bad event spec).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_int3f_runtime_capture as cap  # noqa: E402

SCHEMA = "openua.por-int3f-live-probe"
SCHEMA_VERSION = 1
PINS = {
    "START.EXE": {"size": 65231,
                  "sha256": "d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd"},
    "GAME.OVR": {"size": 206105,
                 "sha256": "872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614"},
}
HANDLER_SEG = 0x12C6      # routine A's code segment, live (retail capture)
HANDLER_ENTRY = 0x02E6    # live IVT 3Fh target (12C6:02E6)
CALLF = 0x032A            # `callf [43F0h]` (FF 1E F0 43) in routine A
PTR_OFF = 0x43F0          # far pointer that the callf reads, in routine A's DS
NOOP_RETF_OFF = 0x02E5    # the value routine A's install stores; its live byte is CB (retf)
CD_3F = bytes.fromhex("CD3F")

REG_RE = {
    "CS": re.compile(r"\bCS=([0-9A-F]{4})\s+EIP=([0-9A-F]{8})"),
    "DS": re.compile(r"\bDS=([0-9A-F]{4})\b"),
    "ES": re.compile(r"\bES=([0-9A-F]{4})\b"),
    "SS": re.compile(r"\bSS=([0-9A-F]{4})\b"),
    "ESP": re.compile(r"\bESP=([0-9A-F]{8})"),
    "EAX": re.compile(r"\bEAX=([0-9A-F]{8})"),
    "EBX": re.compile(r"\bEBX=([0-9A-F]{8})"),
    "cc": re.compile(r"\bcc=(\d+)"),
}


class ProbeError(Exception):
    """Named refusal: an input is missing, unpinned, or malformed."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_pinned(install: Path, allow_unpinned: bool) -> dict:
    """Read START.EXE and GAME.OVR read-only; refuse unpinned files unless allowed."""
    folder = install if install.is_dir() else install.parent
    out = {}
    for name, pin in PINS.items():
        path = folder / name
        if not path.is_file():
            raise ProbeError(f"{name} not found under {folder}")
        data = path.read_bytes()
        pinned = len(data) == pin["size"] and sha256(data) == pin["sha256"]
        if not pinned and not allow_unpinned:
            raise ProbeError(f"{name} does not match its pin (size {len(data)}); refusing")
        out[name] = {"data": data, "pinned": pinned, "size": len(data), "sha256": sha256(data)}
    return out


def parse_registers(text: str) -> dict:
    """Parse a DOSBox-X register panel. Values are ints; a missing field is a named refusal."""
    m = REG_RE["CS"].search(text)
    if not m:
        raise ProbeError("register panel has no CS/EIP line")
    out = {"CS": int(m.group(1), 16), "EIP": int(m.group(2), 16)}
    for key in ("DS", "ES", "SS", "ESP", "EAX", "EBX"):
        mm = REG_RE[key].search(text)
        if not mm:
            raise ProbeError(f"register panel has no {key}")
        out[key] = int(mm.group(1), 16)
    mm = REG_RE["cc"].search(text)
    out["cc"] = int(mm.group(1)) if mm else None
    return out


def _read(snap_dir: Path, name: str) -> str:
    p = snap_dir / name
    if not p.is_file():
        raise ProbeError(f"snapshot not found: {name}")
    return p.read_text(encoding="utf-8", errors="replace")


def _mem(text: str, seg: int) -> dict:
    """{offset: byte} for every data-view row the snapshot holds for segment ``seg``."""
    try:
        return cap.parse_snapshot_window(text, seg)
    except cap.CaptureError as exc:
        raise ProbeError(str(exc)) from exc


def _word(mem: dict, off: int) -> Optional[int]:
    lo, hi = mem.get(off), mem.get(off + 1)
    if lo is None or hi is None:
        return None
    return lo | (hi << 8)


def static_cd3f_sites(start: bytes, word: int) -> list[str]:
    """File offsets where `CD 3F <word, little-endian>` occurs in START.EXE (static only)."""
    needle = CD_3F + bytes([word & 0xFF, word >> 8])
    hits, pos = [], start.find(needle)
    while pos != -1:
        hits.append(f"0x{pos:05x}")
        pos = start.find(needle, pos + 1)
    return hits


def check_entry(spec: list[str], snap: Path, start: bytes) -> dict:
    regs = parse_registers(_read(snap, spec[1]))
    res = {"kind": "entry", "regs": f"{regs['CS']:04X}:{regs['EIP']:08X}",
           "handler_entry_stop": (regs["CS"], regs["EIP"]) == (HANDLER_SEG, HANDLER_ENTRY)}
    ss, sp = regs["SS"], regs["ESP"]
    frame = _mem(_read(snap, spec[2]), ss)
    ip, cs, flags = _word(frame, sp), _word(frame, sp + 2), _word(frame, sp + 4)
    if None in (ip, cs, flags):
        raise ProbeError("frame dump does not cover SS:SP")
    res["frame"] = {"ss_sp": f"{ss:04X}:{sp:08X}", "ip": f"{ip:04X}", "cs": f"{cs:04X}",
                    "flags": f"{flags:04X}"}
    caller = _mem(_read(snap, spec[3]), cs)
    prefix = [caller.get(ip - 2), caller.get(ip - 1)]
    inline = _word(caller, ip)
    if None in prefix or inline is None:
        raise ProbeError("caller dump does not cover the interrupted instruction")
    res["caller_cd3f"] = bytes(prefix) == CD_3F
    res["inline_word"] = f"{inline:04X}"
    res["static_cd3f_sites_with_word"] = static_cd3f_sites(start, inline)
    res["ok"] = res["handler_entry_stop"] and res["caller_cd3f"]
    return res


def check_callf(spec: list[str], snap: Path) -> dict:
    regs = parse_registers(_read(snap, spec[1]))
    res = {"kind": "callf", "regs": f"{regs['CS']:04X}:{regs['EIP']:08X}",
           "ds": f"{regs['DS']:04X}", "ebx_proc_word": f"{regs['EBX'] & 0xFFFF:04X}",
           "callf_stop": (regs["CS"], regs["EIP"]) == (HANDLER_SEG, CALLF)}
    ds = regs["DS"]
    ptr = _mem(_read(snap, spec[2]), ds)
    off, seg = _word(ptr, PTR_OFF), _word(ptr, PTR_OFF + 2)
    if off is None or seg is None:
        raise ProbeError("pointer dump does not cover DS:43F0")
    res["ptr_43f0"] = f"{seg:04X}:{off:04X}"
    if spec[3] == "-":
        res["target"] = None
        res["classification"] = "not-read"
    else:
        first = _mem(_read(snap, spec[3]), seg).get(off)
        if first is None:
            raise ProbeError("target dump does not cover the pointer target")
        res["target"] = {"first_byte": f"{first:02X}"}
        res["classification"] = "retf-noop" if first == 0xCB else "non-retf"
    res["ok"] = res["callf_stop"]
    return res


def run(install: Path, snap: Path, events: list[str], out: Optional[Path],
        allow_unpinned: bool) -> dict:
    if not snap.is_dir():
        raise ProbeError(f"snapshot folder not found: {snap}")
    pinned = load_pinned(install, allow_unpinned)
    start = pinned["START.EXE"]["data"]
    results = []
    for raw in events:
        spec = raw.split("|")
        if len(spec) != 4 or spec[0] not in ("entry", "callf"):
            raise ProbeError(f"bad event spec (want kind|a|b|c): {raw!r}")
        if spec[0] == "entry":
            results.append(check_entry(spec, snap, start))
        else:
            results.append(check_callf(spec, snap))
    report = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "playable": False,
        "inputs": {k: {"size": v["size"], "sha256": v["sha256"], "pinned": v["pinned"]}
                   for k, v in pinned.items()},
        "events": results,
        "status": "ok" if all(r["ok"] for r in results) else "mismatch",
    }
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        (out / "por_int3f_live_probe.json").write_text(json.dumps(report, indent=2) + "\n",
                                                       encoding="utf-8")
    return report


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--install", required=True, type=Path, help="retail folder (read only)")
    ap.add_argument("--snapshots", required=True, type=Path, help="folder holding the snapshot files")
    ap.add_argument("--event", action="append", default=[],
                    help="entry|REGS|FRAME|CALLER or callf|REGS|PTR|TARGET (repeatable)")
    ap.add_argument("-o", "--out", type=Path, default=None)
    ap.add_argument("--allow-unpinned", action="store_true")
    args = ap.parse_args(argv)
    try:
        if not args.event:
            raise ProbeError("no --event given")
        report = run(args.install, args.snapshots, args.event, args.out, args.allow_unpinned)
    except ProbeError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": report["status"], "inputs": report["inputs"]}, indent=2))
    for r in report["events"]:
        print(r["kind"], "ok" if r["ok"] else "MISMATCH", r["regs"])
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
