#!/usr/bin/env python3
"""Pool of Radiance ECL base probe: which buffer origin the vaddr arithmetic implies.

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, ``playable: false``. This probe
does NOT promote a vbase. It pins the retail bytes that fix the VM's fetch
arithmetic, derives the vbase each candidate buffer origin would imply, and states
the one link it cannot establish from PoR code: where the decoded DAX block sits
relative to the far pointer ``[0x49DE]``.

Sources (PoR-owned, read-only, pinned by size and SHA-256 in
``por_ecl_codec_static``): ``GAME.OVR`` for the code bytes. The optional ECL DAX
(``--dax``) is read only for the header-pointer check; it is not pinned.

What the retail bytes establish (see docs/por-ecl-base-probe.md):

  * The dispatcher step at GAME.OVR:0x03EB7 stores its argument ``[bp+6]`` directly
    into the stream index ``[0x49ED]`` (``mov [0x49ed],ax`` at 0x03EBD). The same
    function then fetches the opcode with ``les di,[0x49de]; add di,ax;
    mov al,es:[di+0x6700]``. So the byte for ECL vaddr ``v`` is at offset
    ``(X + 0x6700 + v) mod 65536`` from the segment of ``[0x49DE]``, where ``X`` is
    the offset stored in ``[0x49DE]``. The 16-bit ``add``/``mov`` wraps mod 65536.
  * The far pointer ``[0x49DE]:[0x49E0]`` is stored from the ``DX:AX`` returned by
    a far call (GAME.OVR:0x0E637..0x0E643). The caller loads ``AX = 0x1E00``,
    pushes it (0x0E63A), and far-calls ``0x0AF8:0x023F``. The far target's bytes
    are not in GAME.OVR. Its behaviour, whether it allocates anything, and the
    origin of the returned ``DX:AX`` are NOT established here.
  * The literal ``mov [0x49ed],0x9900`` (GAME.OVR:0x076C8 and 0x0E993) is the
    fetch of ``X + 0`` under this arithmetic. It is an unreached store in the static
    closure of the parser seeds and its meaning is not established.

What it derives (arithmetic, not evidence of the origin):

  * If decoded block byte 0 sits at ``X + s``, then block offset ``b`` for vaddr
    ``v`` is ``(v - vbase) mod 65536`` with ``vbase = (s - 0x6700) mod 65536``.
    ``s = 0`` gives ``0x9900``. ``s = -2`` gives ``0x98FE`` (the GoldBox candidate,
    whose "two-byte prefix" is this ``-2``). CoK's ``0x7FFE`` would need
    ``s = -0x1902``, which is not a two-byte prefix.
  * Header check (structural, optional ``--dax``): under each ``s``, where do the
    block-20 header pointers land? This uses the header's own convention (body
    starts at byte 22). It is a consistency check, not proof of the origin.

The gap the probe cannot close: no PoR code in the static closure, and no code at
the far target, shows whether the DAX member decoder writes the decoded block at
``X`` (``s = 0``) or two bytes before it (``s = -2``). The buffer origin of the
far call's returned ``DX:AX`` was not located.

Usage
  python3 tools/por_ecl_base_probe.py --install "PATH/TO/POOLRAD" \\
      [--dax PATH/TO/ECL2.DAX] -o data/work/por-ecl-base-probe/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_ecl_base_probe.json   schema openua.por-ecl-base-probe, playable: false

Exit codes: 0 every byte check passed; 1 outputs written but a byte check failed;
2 named refusal (missing or unpinned install file, unsafe output, bad DAX).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl_codec_static as C  # noqa: E402
import por_ecl_length_xref as X  # noqa: E402
import por_ecl as pe  # noqa: E402
from por_convert import PorSourceError, validate_output_dir  # noqa: E402

SCHEMA = "openua.por-ecl-base-probe"
SCHEMA_VERSION = 2
STATUS = "static-probe-only"
TOOL = "tools/por_ecl_base_probe.py"
OVR_NAME = C.OVR_NAME
ADDEND = 0x6700
STREAM_FAR = 0x49DE
STREAM_IDX = 0x49ED
HEADER_LEN = 22
ECL_BLOCK_ID = 20          # ECL2.DAX block 20, the block the decoder anchors on
ECL_FRAMING = "spec-menus"

# (name, GAME.OVR file offset, expected bytes, disassembly text)
CHAIN = [
    ("ip-arg-load", 0x03EBA, "8b 46 06", "mov ax,[bp+6]"),
    ("ip-store", 0x03EBD, "a3 ed 49", "mov [0x49ed],ax"),
    ("fetch-ip", 0x03ED9, "a1 ed 49", "mov ax,[0x49ed]"),
    ("fetch-far", 0x03EDC, "c4 3e de 49", "les di,[0x49de]"),
    ("fetch-add", 0x03EE0, "03 f8", "add di,ax"),
    ("fetch-byte", 0x03EE2, "26 8a 85 00 67", "mov al,es:[di+0x6700]"),
    ("far-arg-ax", 0x0E637, "b8 00 1e", "mov ax,0x1e00"),
    ("far-arg-push", 0x0E63A, "50", "push ax"),
    ("far-call", 0x0E63B, "9a 3f 02 f8 0a", "call 0x0af8:0x023f"),
    ("far-store-off", 0x0E640, "a3 de 49", "mov [0x49de],ax"),
    ("far-store-seg", 0x0E643, "89 16 e0 49", "mov [0x49e0],dx"),
]
# Literal stores of the stream index (value 0x9900 = fetch at X + 0).
LITERALS = [
    ("literal-index-a", 0x076C8, "c7 06 ed 49 00 99", "mov [0x49ed],0x9900"),
    ("literal-index-b", 0x0E993, "c7 06 ed 49 00 99", "mov [0x49ed],0x9900"),
]
FAR_CALL_AX = 0x1E00         # AX value loaded and pushed before the far call
FAR_TARGET = (0x0AF8, 0x023F)  # behaviour unresolved; no evidence it allocates

# Candidate buffer origins s: decoded block byte 0 at X + s.
CANDIDATES = [
    ("buffer-start", 0, "block[0] at the far pointer offset X"),
    ("two-byte-prefix", -2, "block[0] two bytes before X (GoldBox prefix claim)"),
    ("prefix-plus-two", 2, "block[0] two bytes after X (control)"),
]
COK_VBASE = 0x7FFE          # title-specific CoK rule; not PoR evidence


def vbase_for_origin(s: int) -> int:
    return (s - ADDEND) & 0xFFFF


def origin_for_vbase(vbase: int) -> int:
    """Signed origin shift implied by a vbase (inverse of vbase_for_origin)."""
    s = (vbase + ADDEND) & 0xFFFF
    return s - 0x10000 if s >= 0x8000 else s


def block_offset(vaddr: int, vbase: int) -> int:
    return (vaddr - vbase) & 0xFFFF


def check_bytes(ovr: bytes, off: int, expect_hex: str) -> dict:
    want = bytes.fromhex(expect_hex)
    got = ovr[off:off + len(want)]
    return {"offset": "0x%05x" % off, "expected": expect_hex, "actual": got.hex(" "),
            "match": got == want}


def chain_checks(ovr: bytes, starts: set) -> list[dict]:
    rows = []
    for name, off, hx, text in CHAIN:
        row = check_bytes(ovr, off, hx)
        row.update({"name": name, "text": text, "reached": off in starts})
        rows.append(row)
    for name, off, hx, text in LITERALS:
        row = check_bytes(ovr, off, hx)
        row.update({"name": name, "text": text, "reached": off in starts})
        rows.append(row)
    return rows


def arithmetic_table() -> list[dict]:
    rows = []
    for name, s, note in CANDIDATES:
        rows.append({"candidate": name, "origin_shift": s, "vbase": "0x%04X" % vbase_for_origin(s),
                     "note": note})
    rows.append({"candidate": "coab-cok-0x7FFE", "origin_shift": origin_for_vbase(COK_VBASE),
                 "vbase": "0x%04X" % COK_VBASE,
                 "note": "CoK title rule; needs a shift that is not a two-byte prefix"})
    return rows


def header_check(dax_bytes: bytes) -> dict:
    res = pe.decode_block(dax_bytes, ECL_BLOCK_ID, None, ECL_FRAMING, None)
    starts = {i.offset for i in res["instructions"]}
    decoded_end = res["decoded_end"]
    slots = [p["vaddr"] for p in res["header"]["pointers"]]
    out = []
    for name, s, _note in CANDIDATES:
        vb = vbase_for_origin(s)
        cells = []
        for k, v in enumerate(slots):
            b = block_offset(v, vb)
            if b < HEADER_LEN:
                cls = "inside-header"
            elif b in starts:
                cls = "instruction-start"
            elif b < decoded_end:
                cls = "mid-instruction"
            else:
                cls = "beyond-decoded"
            cells.append({"slot": k, "vaddr": "0x%04X" % v, "offset": b, "class": cls})
        out.append({"candidate": name, "vbase": "0x%04X" % vb, "slots": cells})
    return {"block_id": ECL_BLOCK_ID, "framing": ECL_FRAMING,
            "header_vaddrs": ["0x%04X" % v for v in slots],
            "body_start_offset": HEADER_LEN, "by_candidate": out}


def mutation_check(ovr: bytes, starts: set) -> dict:
    """Falsifier: NOP the store to [0x49ED] at the dispatcher and the byte check must fail."""
    mut = bytearray(ovr)
    mut[0x03EBD:0x03EBD + 3] = b"\x90\x90\x90"
    rows = chain_checks(bytes(mut), starts)
    failed = [r["name"] for r in rows if not r["match"]]
    return {"mutation": "NOP GAME.OVR:0x03EBD..0x03EBF (store to [0x49ED])",
            "failed_checks": failed, "detected": "ip-store" in failed}


def probe(install: Path, out: Path, dax: Optional[Path]) -> tuple[dict, int]:
    validate_output_dir(install, out)
    ovr = C.read_pinned(install, OVR_NAME)
    starts, _walks = X.reach_closure(ovr, X.OVR_SEEDS)
    checks = chain_checks(ovr, starts)
    chain_ok = all(r["match"] for r in checks)
    doc = {
        "schema": SCHEMA, "version": SCHEMA_VERSION, "status": STATUS, "playable": False,
        "tool": TOOL,
        "source": {OVR_NAME: {"sha256": C._sha(ovr), "size": len(ovr)}},
        "addend": "0x%04X" % ADDEND,
        "stream_slots": {"far_pointer": "0x%04X" % STREAM_FAR, "index": "0x%04X" % STREAM_IDX},
        "fetch_rule": "opcode for vaddr v is at (X + 0x6700 + v) mod 65536, X = offset of [0x49DE]",
        "far_target_unresolved": "0x%04X:0x%04X" % FAR_TARGET,
        "far_call": {
            "ax_pushed": "0x%04X" % FAR_CALL_AX,
            "target": "0x%04X:0x%04X" % FAR_TARGET,
            "target_behaviour": "not established",
            "returns_stored_to": ["0x%04X" % STREAM_FAR, "0x%04X" % (STREAM_FAR + 2)],
        },
        "byte_checks": checks,
        "byte_checks_all_match": chain_ok,
        "mutation_falsifier": mutation_check(ovr, starts),
        "arithmetic": arithmetic_table(),
        "header_check": None,
        "base_promoted": False,
        "promotion_reason": ("the origin shift s (is block[0] at X, or at X-2?) is not established by "
                             "PoR code reached here; the code that writes the DAX block was not located"),
        "established": [
            "vaddr-to-buffer fetch arithmetic at GAME.OVR:0x03EB7..0x03EE2 (16-bit, wraps mod 65536)",
            "[0x49DE]:[0x49E0] stored from DX:AX returned by a far call at 0x0E63B, with AX=0x1E00 pushed at 0x0E63A",
            "for block origin s, vbase = (s - 0x6700) mod 65536 (arithmetic, not origin evidence)",
        ],
        "not_established": [
            "the origin shift s: whether the DAX member decoder writes block[0] at X or X-2",
            "the two-byte prefix claim for PoR (GoldBox pool doc; CoK doc uses it for another file)",
            "the far target 0x0AF8:0x023F's behaviour, whether it allocates a buffer, and the origin of its returned DX:AX",
            "the caller of 0x0E600 (no direct near or far caller in GAME.OVR bytes)",
            "runtime: that any ECL vaddr is fetched through this path during play",
        ],
    }
    if dax is not None:
        doc["header_check"] = header_check(Path(dax).read_bytes())
    return doc, (0 if chain_ok else 1)


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_ecl_base_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Pool of Radiance ECL base probe (static, read-only)")
    ap.add_argument("--install", required=True, help="POOLRAD folder (GAME.OVR, pinned)")
    ap.add_argument("--dax", help="optional ECL2.DAX for the header-pointer check (not pinned)")
    ap.add_argument("-o", "--out", required=True, help="output folder (not inside the install)")
    args = ap.parse_args(argv)
    try:
        doc, code = probe(Path(args.install), Path(args.out), args.dax)
    except (PorSourceError, OSError) as exc:
        print("refused: %s" % exc, file=sys.stderr)
        return 2
    write_outputs(doc, Path(args.out))
    print("byte checks: %s" % ("all match" if code == 0 else "MISMATCH"))
    for row in doc["arithmetic"]:
        print("  %-18s s=%+d vbase=%s" % (row["candidate"], row["origin_shift"], row["vbase"]))
    print("base promoted: no")
    return code


if __name__ == "__main__":
    sys.exit(main())
