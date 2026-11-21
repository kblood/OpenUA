#!/usr/bin/env python3
"""Verify a DOSBox-X runtime capture of the PoR INT 3Fh vector against the pinned START.EXE.

playable: false. This tool does not launch DOSBox-X. It reads debugger snapshot text files that
were written by the recipe in docs/por-int3f-runtime-capture.md (data view rows of the form
``SEG:OFF hh hh ... hh``) and the user-supplied START.EXE, then:

1. Places each captured live code window in the file. It searches the pinned file for an
   offset where every live byte matches, except 16-bit immediates of ``mov reg,imm16`` that the
   loader relocated by the load segment. No file base is assumed; a window must match at exactly
   one file offset.
2. Decodes the handler at the live IVT target from the matched bytes, using the 8086 decoder in
   ``por_loadpieces_handler``.

It emits no game data beyond decoded instructions and offsets, and never writes into the install.
Exit 0 clean, 1 a window did not place uniquely, 2 named refusal (unpinned or missing input).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import asdict
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_loadpieces_handler as h  # noqa: E402

SCHEMA = "openua.por-int3f-runtime-capture"
SCHEMA_VERSION = 1
START_PIN = {
    "size": 65231,
    "sha256": "d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd",
}
IMAGE_ENTRY_CS = 0x0F72  # MZ entry CS in the resident image (static, pinned START)
ROW = re.compile(r"^([0-9A-F]{4}):([0-9A-F]{8})((?:\s[0-9A-F]{2}){16})\s")


class CaptureError(Exception):
    """Named refusal or unplaceable capture; the message says which input failed."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_start(path: Path, allow_unpinned: bool) -> tuple[bytes, bool]:
    data = path.read_bytes()
    pinned = len(data) == START_PIN["size"] and sha256(data) == START_PIN["sha256"]
    if not pinned and not allow_unpinned:
        raise CaptureError(f"START.EXE does not match its pin (size {len(data)}); refusing")
    return data, pinned


def parse_snapshot_window(text: str, seg: int) -> dict[int, int]:
    """Return {offset: byte} for every 16-byte data-view row of ``seg`` in a debugger snapshot."""
    out: dict[int, int] = {}
    for line in text.splitlines():
        m = ROW.match(line.strip())
        if not m or int(m.group(1), 16) != seg:
            continue
        base = int(m.group(2), 16)
        for i, tok in enumerate(m.group(3).split()):
            out[base + i] = int(tok, 16)
    if not out:
        raise CaptureError(f"no data-view rows for segment {seg:04X} in snapshot")
    return out


def ivt_target(four: bytes) -> tuple[int, int]:
    """Decode a 4-byte IVT entry (stored offset then segment, little-endian) as (segment, offset)."""
    return (four[2] | (four[3] << 8), four[0] | (four[1] << 8))


def _reloc_ok(file_b: bytes, live: dict[int, int], base: int, lo: int, hi: int, load_seg: int) -> bool:
    """True when every mismatching byte in [lo, hi) is part of a relocated mov reg,imm16."""
    for o in range(lo, hi):
        if live[o] == file_b[base + o]:
            continue
        ok = False
        for s in (o - 1, o):  # 16-bit immediate words that could hold this byte
            if s - 1 < lo or s + 1 >= hi:  # needs its opcode byte and both immediate bytes in the window
                continue
            if not 0xB8 <= file_b[base + s - 1] <= 0xBF:  # mov reg16, imm16
                continue
            fw = file_b[base + s] | (file_b[base + s + 1] << 8)
            lw = live[s] | (live[s + 1] << 8)
            if lw == ((fw + load_seg) & 0xFFFF):
                ok = True
                break
        if not ok:
            return False
    return True


def place_window(start: bytes, live: dict[int, int], load_seg: int) -> dict:
    """Find file offsets where the live window matches with relocation allowed.

    Returns {"file_base_candidates": [...], "window": [lo, hi)} where a candidate base is the file
    offset that corresponds to live offset 0 of the window's segment.
    """
    lo, hi = min(live), max(live) + 1
    length = hi - lo
    hits = []
    for pos in range(0, len(start) - length + 1):
        base = pos - lo  # file offset of live segment offset 0
        if base < 0:
            continue
        if _reloc_ok(start, live, base, lo, hi, load_seg):
            hits.append(base)
    return {"file_base_candidates": hits, "window": [lo, hi]}


def decode_handler(start: bytes, file_off: int, count: int) -> list[dict]:
    insns, err = h.linear(start, file_off, count, stop_on_ret=False)
    rows = [{"file": f"0x{i.off:05x}", "bytes": i.raw.hex(" "), "text": i.text(), "flow": i.flow}
            for i in insns]
    if err:
        rows.append({"error": err})
    return rows


def run(install: Path, routines: list[dict], load_seg: int, allow_unpinned: bool, out: Optional[Path]) -> dict:
    start, pinned = load_start(install / "START.EXE" if install.is_dir() else install, allow_unpinned)
    report = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "playable": False,
        "start_pinned": pinned,
        "start_sha256": sha256(start),
        "load_segment": f"0x{load_seg:04x}",
        "routines": [],
        "status": "ok",
    }
    overall_ok = True
    for spec in routines:
        snap = Path(spec["snapshot"]).read_text(encoding="utf-8", errors="replace")
        seg = int(spec["live_seg"], 16)
        live = parse_snapshot_window(snap, seg)
        placed = place_window(start, live, load_seg)
        entry = {"name": spec["name"], "live_seg": spec["live_seg"], "install_mov_dx": spec["mov_dx"],
                 "window": [f"0x{placed['window'][0]:04x}", f"0x{placed['window'][1]:04x}"],
                 "file_base_candidates": [f"0x{b:05x}" for b in placed["file_base_candidates"]]}
        if len(placed["file_base_candidates"]) != 1:
            entry["placed"] = False
            overall_ok = False
            report["routines"].append(entry)
            continue
        base = placed["file_base_candidates"][0]
        entry["placed"] = True
        entry["file_base"] = f"0x{base:05x}"
        handler_off = int(spec["ivt_offset"], 16)
        entry["handler_live_offset"] = f"0x{handler_off:04x}"
        entry["handler_file_offset"] = f"0x{base + handler_off:05x}"
        entry["handler_listing"] = decode_handler(start, base + handler_off, 40)
        report["routines"].append(entry)
    report["status"] = "ok" if overall_ok else "unplaced-window"
    if out is not None:
        out.mkdir(parents=True, exist_ok=True)
        (out / "por_int3f_runtime_capture.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--install", required=True, type=Path, help="retail folder or START.EXE path (read only)")
    ap.add_argument("--entry-cs", required=True, help="live CS at the DEBUGBOX entry stop, e.g. 1796")
    ap.add_argument("--routine", action="append", default=[],
                    help="NAME|SNAPSHOT|LIVE_SEG|IVT_OFFSET|MOV_DX (repeatable; '|' because paths hold ':')")
    ap.add_argument("-o", "--out", type=Path, default=None)
    ap.add_argument("--allow-unpinned", action="store_true")
    args = ap.parse_args(argv)
    try:
        load_seg = int(args.entry_cs, 16) - IMAGE_ENTRY_CS
        routines = []
        for spec in args.routine:
            name, snap, seg, ivt, movdx = spec.split("|")
            routines.append({"name": name, "snapshot": snap, "live_seg": seg, "ivt_offset": ivt, "mov_dx": movdx})
        if not routines:
            raise CaptureError("no --routine given")
        report = run(args.install, routines, load_seg, args.allow_unpinned, args.out)
    except CaptureError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({k: report[k] for k in ("status", "start_pinned", "load_segment")}, indent=2))
    for r in report["routines"]:
        print(r["name"], r.get("placed"), r.get("file_base", r["file_base_candidates"]))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
