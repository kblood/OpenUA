#!/usr/bin/env python3
"""Pool of Radiance translation-wheel prompt: static byte probe (GAME.OVR 0xAA9 region).

Status: STATIC-PROBE-ONLY. playable: false. Read-only, stdlib-only, and it reuses the 8086
length/flow decoder in tools/por_loadpieces_handler.py. It reads the pinned retail GAME.OVR and
START.EXE and writes only under data/work/. It never runs DOSBox, GameLink, or codewheel.exe, and
it never writes into the install.

What it checks (each line of the report is derived from the bytes; nothing is hardcoded except the
two file pins):

  1. Pascal prompt block. The wheel prompt text is a run of length-prefixed strings in GAME.OVR,
     starting at 0x9AD. The probe walks the run and requires every length byte to be 1..0x7F with
     printable text, and the walk to land exactly on a 55 89 E5 (push bp; mov bp,sp) prologue. That
     prologue is the routine the probe then sweeps.
  2. Rune names. The run contains the two rune names as literal text. The probe counts every
     occurrence of "RUNE" in both pinned binaries, so a rune-name table elsewhere would show up.
  3. Routine skeleton. A linear sweep of the routine from its prologue to the first RETF after the
     last backward branch. It records far calls (literal seg:off), near calls, the loop-counter
     init/compare pattern, backward-branch candidates, and RETF sites. This linear sweep does not
     establish that a branch is reachable from the entry or how many iterations run. Far-call
     targets are NOT resolved.
  4. CS-relative string pointers. The pattern MOV DI,imm16 ; PUSH CS ; PUSH DI passes a far
     pointer CS:imm16. The probe reports each such K and the file bytes at GAME.OVR offset K, so a
     later reader can test whether K is a file offset at all. The probe does not assume it is.
  5. Immediate references. Candidate 16-bit immediates (MOV r16,imm / PUSH imm16) equal to a prompt
     string offset, in both binaries. Reported as candidates, never as a proven reference.

What this does NOT establish (also listed in the JSON under "not_established"):
  - what the far calls 0AF8:xxxx, 0709:xxxx, 03F1:xxxx, 0899:xxxx and 002B:xxxx do;
  - whether the value stored from the call with argument 0x0D is random, seeded, or table-driven;
  - which rune/path symbols each value selects, or what the path markers look like;
  - the expected answer for any path, or whether the candidate comparison at 0x0CD3 checks that answer;
  - the runtime owner of any code, or any runtime segment value.

Usage:
  python tools/por_wheel_prompt_probe.py --install "PATH/TO/POOLRAD" -o data/work/por-wheel-prompt-probe

Exit 0 every structural check holds; 1 a check does not hold (reported); 2 named refusal.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import struct
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_loadpieces_handler as dec  # noqa: E402

SCHEMA = "openua.por-wheel-prompt-probe"
SCHEMA_VERSION = 2
STATUS = "static-probe-only"
TOOL = "tools/por_wheel_prompt_probe.py"

PINS = {
    "GAME.OVR": {"size": 206105,
                 "sha256": "872964a32cef0fc32bbf83bab68b15e04ad36d59076f37b00a179dfee7928614"},
    "START.EXE": {"size": 65231,
                  "sha256": "d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd"},
}

PROMPT_START = 0x9AD          # first length byte of the prompt run (GAME.OVR)
PROLOGUE = bytes([0x55, 0x89, 0xE5])
MAX_STRING = 0x7F
SWEEP_LIMIT = 0x0400          # bytes of routine swept past the prologue at most
# This prompt routine is inside the GAME.OVR block beginning at 0x09AC. Its
# descriptor gives codesz=0x35E, so the code region ends at 0x0D0A; the fixup
# table starts there. Keep the sweep inside that region so the next procedure
# cannot contribute unrelated calls or back edges.
PROMPT_GROUP_CODE_END = 0x0D0A
COUNTER_DISP = -43            # [bp-43]: the loop-like counter pattern in the routine (byte)
INDEX_DISP = -42              # [bp-42]: the value stored after the 0x0D call (byte)
RANDOM_LIKE_ARG = 0x0D        # push imm before the far call at 0xABD (argument value only)
RECORD_STRIDE = 0x15          # MOV DX,0x15 before MUL: a 21-byte record index (structure only)

NOT_ESTABLISHED = [
    "what the far calls 0AF8:xxxx, 0709:xxxx, 03F1:xxxx, 0899:xxxx, 002B:xxxx do "
    "(VROOMM loader-fixed selectors; the overlay manager's tables are not parsed here)",
    "whether the value stored after the call with argument 0x0D is random, seeded, or table-driven",
    "which rune or path symbol each stored value selects, or what the path markers look like",
    "the expected answer for any path, or whether the comparison candidate at 0x0CD3 tests it",
    "whether the counter and backward-branch pattern is reachable as a loop from the routine entry; "
    "a linear sweep does not establish this",
    "the meaning of the CS:K pointers in section 4 (K is not shown to be a GAME.OVR file offset)",
    "the runtime owner (CS, DS, overlay segment) of any code in this report",
]


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _u16(data: bytes, off: int) -> int:
    return struct.unpack_from("<H", data, off)[0]


def pascal_run(ovr: bytes, start: int = PROMPT_START) -> dict:
    """Walk length-prefixed strings from `start` until the next byte is the routine prologue."""
    strings = []
    off = start
    ok = True
    reason = ""
    while True:
        if off + 3 <= len(ovr) and ovr[off:off + 3] == PROLOGUE:
            break
        if off >= len(ovr):
            ok, reason = False, "run passes the end of the file at 0x%05x" % off
            break
        n = ovr[off]
        if n == 0 or n > MAX_STRING:
            ok, reason = False, "length byte 0x%02x at 0x%05x outside 1..0x7F" % (n, off)
            break
        raw = ovr[off + 1:off + 1 + n]
        if len(raw) != n or any(not (0x20 <= b <= 0x7E) for b in raw):
            ok, reason = False, "non-printable or truncated text at 0x%05x" % off
            break
        strings.append({"off": off, "len": n, "text": raw.decode("ascii")})
        off += 1 + n
    prologue_at = off if ok else None
    return {
        "start": start,
        "strings": strings,
        "string_count": len(strings),
        "prologue_offset": prologue_at,
        "ok": ok and prologue_at is not None,
        "reason": reason or ("" if prologue_at is not None else "no prologue reached"),
    }


def rune_names(ovr: bytes, exe: bytes) -> dict:
    """Every 'RUNE' occurrence in each binary, with the preceding word (ASCII only)."""
    out = {}
    for name, data in (("GAME.OVR", ovr), ("START.EXE", exe)):
        hits = []
        for m in re.finditer(rb"RUNE", data):
            lo = max(0, m.start() - 40)
            ctx = data[lo:m.start()]
            words = re.findall(rb"[A-Z]{3,}", ctx)
            hits.append({"off": m.start(), "preceding_word": words[-1].decode() if words else None})
        out[name] = hits
    return out


def sweep_routine(ovr: bytes, start: int, group_code_end: Optional[int] = None) -> dict:
    """Linear sweep from the prologue to the first RETF after the last backward branch."""
    insns = []
    off = start
    limit = min(len(ovr), start + SWEEP_LIMIT,
                group_code_end if group_code_end is not None else len(ovr))
    stop_reason = "sweep limit"
    decode_error = None
    while off < limit:
        try:
            i = dec.decode(ovr, off)
        except dec.DecodeError as e:
            decode_error = {"off": off, "reason": e.reason}
            stop_reason = "decode error"
            break
        insns.append(i)
        off = i.end
        if i.flow == "ret" or i.flow == "retf":
            pass
    back_edges = []
    for i in insns:
        if i.flow in ("jcc", "jmp") and i.target is not None and start <= i.target < i.off:
            back_edges.append({"site": i.off, "target": i.target, "flow": i.flow})
    last_back = max((b["site"] for b in back_edges), default=start)
    end = None
    for i in insns:
        if i.flow == "retf" and i.off > last_back:
            end = i.end
            break
    if end is not None:
        insns = [i for i in insns if i.off < end]
        stop_reason = "first retf after last backward branch"
        # A decode error past the routine's end is the sweep running on into other code, not a
        # defect in the routine. Only an error before `end` counts against the routine.
        if decode_error is not None and decode_error["off"] >= end:
            decode_error = None
            stop_reason += " (sweep stopped; later bytes not decoded)"
    far_calls = [{"site": i.off, "far": "0x%04x:0x%04x" % i.far} for i in insns
                 if i.flow == "call_far" and i.far is not None]
    near_calls = [{"site": i.off, "target": i.target} for i in insns
                  if i.flow == "call" and i.target is not None]
    counter_cmps = [{"site": i.off, "imm": i.imm, "text": i.text()} for i in insns
                    if i.name == "cmp" and i.bp_disp == COUNTER_DISP and i.imm is not None]
    counter_inits = [{"site": i.off, "imm": i.imm, "text": i.text()} for i in insns
                    if i.name == "mov" and i.bp_disp == COUNTER_DISP and i.imm is not None]
    index_stores = [{"site": i.off, "text": i.text()} for i in insns
                    if i.bp_disp == INDEX_DISP]
    # Record-table reads: a DI-relative memory operand (DS-based, no segment prefix in the bytes).
    di_reads = [{"site": i.off, "text": i.text()} for i in insns
                if i.mem and "[di+" in i.mem]
    strides = [{"site": i.off, "imm": i.imm} for i in insns
               if i.name.startswith("mov") and i.imm == RECORD_STRIDE]
    retfs = [i.off for i in insns if i.flow == "retf"]
    return {
        "start": start,
        "end": (insns[-1].end if insns else start),
        "stop_reason": stop_reason,
        "decode_error": decode_error,
        "instruction_count": len(insns),
        "far_calls": far_calls,
        "near_calls": near_calls,
        "back_edges": back_edges,
        "pass_counter_inits": counter_inits,
        "pass_counter_compares": counter_cmps,
        "index_byte_refs": index_stores,
        "record_stride_immediates": strides,
        "di_relative_reads": di_reads,
        "retf_sites": retfs,
        "arg_0x0d_before_first_random_like_call": _arg_check(ovr, start),
    }


def _arg_check(ovr: bytes, start: int) -> dict:
    """Confirms the byte pattern `B8 0D 00 / 50 / 9A` (mov ax,0x0d; push ax; call far) at 0xAB9."""
    at = start + 0x10
    pat = bytes([0xB8, RANDOM_LIKE_ARG, 0x00, 0x50, 0x9A])
    return {"offset": at, "matches": ovr[at:at + len(pat)] == pat,
            "bytes": ovr[at:at + len(pat)].hex(" ")}


def cs_pointers(ovr: bytes, start: int, end: int) -> list[dict]:
    """MOV DI,imm16 ; PUSH CS ; PUSH DI  ->  far pointer CS:imm16 (section 4)."""
    out = []
    off = start
    while off < end:
        if ovr[off] == 0xBF and off + 4 <= end and ovr[off + 3] == 0x0E and ovr[off + 4] == 0x57:
            k = _u16(ovr, off + 1)
            tail = ovr[k:k + 24] if k < len(ovr) else b""
            out.append({"site": off, "K": k,
                        "file_bytes_at_K_hex": tail[:8].hex(" "),
                        "file_printable_at_K": bytes(b if 0x20 <= b <= 0x7E else 0x2E
                                                     for b in tail).decode("ascii")})
            off += 5
            continue
        off += 1
    return out


def immediate_candidates(data: bytes, offsets: list[int], opcodes: tuple) -> list[dict]:
    """Candidate 16-bit immediates equal to a prompt string offset (never proven references)."""
    targets = {o: struct.pack("<H", o) for o in offsets}
    out = []
    for o, pat in targets.items():
        for i in range(len(data) - 2):
            if data[i:i + 2] == pat and i >= 1 and data[i - 1] in opcodes:
                out.append({"string_off": o, "at": i, "opcode": data[i - 1]})
    return out


def analyze(ovr: bytes, exe: bytes) -> dict:
    run = pascal_run(ovr)
    rune = rune_names(ovr, exe)
    routine = (sweep_routine(ovr, run["prologue_offset"], PROMPT_GROUP_CODE_END)
               if run["ok"] else None)
    cs_ptrs = cs_pointers(ovr, run["prologue_offset"], routine["end"]) if routine else []
    str_offs = [s["off"] for s in run["strings"]]
    candidates = {
        "GAME.OVR": immediate_candidates(ovr, str_offs, (0xB8, 0xB9, 0xBA, 0xBB, 0xBE, 0xBF, 0x68)),
        "START.EXE": immediate_candidates(exe, str_offs, (0xB8, 0xB9, 0xBA, 0xBB, 0xBE, 0xBF, 0x68)),
    }
    checks = {
        "pascal_run_walks_to_prologue": run["ok"],
        "routine_sweep_clean": bool(routine) and routine["decode_error"] is None,
        "arg_0x0d_pattern_present": bool(routine) and routine["arg_0x0d_before_first_random_like_call"]["matches"],
        "counter_init_compare_pattern": bool(routine)
            and sorted({c["imm"] for c in routine["pass_counter_inits"]}) == [1]
            and sorted({c["imm"] for c in routine["pass_counter_compares"]}) == [3],
        "record_stride_0x15_present": bool(routine) and len(routine["record_stride_immediates"]) > 0,
        "rune_names_only_in_prompt_run": (
            all(PROMPT_START <= h["off"] < routine["start"] for h in rune["GAME.OVR"])
            if routine else False) and not rune["START.EXE"],
    }
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS,
        "tool": TOOL, "playable": False,
        "pins_checked": {k: {"size": len(d), "sha256": sha256(d),
                             "pin_match": (len(d) == PINS[k]["size"] and sha256(d) == PINS[k]["sha256"])}
                         for k, d in (("GAME.OVR", ovr), ("START.EXE", exe))},
        "prompt_run": run,
        "rune_name_occurrences": rune,
        "routine": routine,
        "cs_relative_pointers": cs_ptrs,
        "immediate_candidates": candidates,
        "checks": checks,
        "not_established": NOT_ESTABLISHED,
    }


def find_files(install: Path) -> tuple[Optional[Path], Optional[Path]]:
    for base in (install, install / "POOLRAD"):
        g, s = base / "GAME.OVR", base / "START.EXE"
        if g.is_file() and s.is_file():
            return g, s
    return None, None


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    g, s = find_files(install)
    if g is None:
        raise PorSourceError("GAME.OVR and START.EXE not found under %s" % install)
    ovr, exe = g.read_bytes(), s.read_bytes()
    for name, data in (("GAME.OVR", ovr), ("START.EXE", exe)):
        pin = PINS[name]
        if (len(data) != pin["size"] or sha256(data) != pin["sha256"]) and not allow_unpinned:
            raise PorSourceError("%s does not match its pin (size or SHA-256); refusing" % name)
    doc = analyze(ovr, exe)
    doc["pinned_inputs"] = not allow_unpinned
    code = 0 if all(doc["checks"].values()) else 1
    return doc, code


def render_report(doc: dict) -> str:
    run, rt = doc["prompt_run"], doc["routine"]
    lines = ["# PoR wheel prompt: static byte probe", "",
             "Status: static-probe-only. playable: false. Retail bytes only; no runtime evidence.", "",
             "## Pins", ""]
    for k, v in doc["pins_checked"].items():
        lines.append("- %s: %d bytes, sha256 `%s`, pin match %s" % (k, v["size"], v["sha256"], v["pin_match"]))
    lines += ["", "## Prompt run (GAME.OVR)", "",
              "| Offset | Len | Text |", "| --- | ---: | --- |"]
    for s in run["strings"]:
        lines.append("| 0x%05x | %d | %s |" % (s["off"], s["len"], s["text"]))
    lines += ["", "Prologue (routine start): %s. Walk ok: %s."
              % ("0x%05x" % run["prologue_offset"] if run["prologue_offset"] is not None else "none",
                 run["ok"])]
    if rt:
        lines += ["", "## Routine skeleton (linear sweep, not a verified CFG)", "",
                  "- instructions: %d, sweep ends at 0x%05x (%s)"
                  % (rt["instruction_count"], rt["end"], rt["stop_reason"]),
                  "- back edges: %s" % ", ".join("0x%05x->0x%05x" % (b["site"], b["target"]) for b in rt["back_edges"]),
                  "- loop-counter pattern [bp-43] (linear sweep only; iteration count not established): "
                  "init %s; compare %s"
                  % (", ".join(c["text"] for c in rt["pass_counter_inits"]),
                     ", ".join(c["text"] for c in rt["pass_counter_compares"])),
                  "- record stride 0x15 (mov dx,imm) at: %s"
                  % ", ".join("0x%05x" % s["site"] for s in rt["record_stride_immediates"]),
                  "- DI-relative reads ([di+k]): %s"
                  % ", ".join("0x%05x %s" % (d["site"], d["text"]) for d in rt["di_relative_reads"]),
                  "- far calls (targets not resolved): %s" % ", ".join("0x%05x %s" % (c["site"], c["far"]) for c in rt["far_calls"]),
                  "- RETF sites: %s" % ", ".join("0x%05x" % r for r in rt["retf_sites"]),
                  "- arg 0x0D pattern at 0x%05x: %s" % (rt["arg_0x0d_before_first_random_like_call"]["offset"],
                                                        rt["arg_0x0d_before_first_random_like_call"]["bytes"])]
    lines += ["", "## CS-relative pointers (section 4; K not shown to be a file offset)", ""]
    for p in doc["cs_relative_pointers"]:
        lines.append("- site 0x%05x: CS:0x%04x -> file bytes `%s` / `%s`"
                     % (p["site"], p["K"], p["file_bytes_at_K_hex"], p["file_printable_at_K"]))
    lines += ["", "## Checks", ""]
    for k, v in doc["checks"].items():
        lines.append("- %s: %s" % (k, v))
    lines += ["", "## Not established", ""] + ["- " + n for n in doc["not_established"]]
    return "\n".join(lines) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_wheel_prompt_probe.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "por_wheel_prompt_probe_report.md").write_text(render_report(doc), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--install", required=True, help="PoR install folder (or its POOLRAD subfolder)")
    ap.add_argument("-o", "--out", required=True, help="output folder under data/work/")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="analyse files that do not match the pins; marks output as not evidence")
    args = ap.parse_args(argv)
    try:
        out = validate_output_dir(Path(args.install), Path(args.out))
        doc, code = probe(Path(args.install), out, allow_unpinned=args.allow_unpinned)
    except PorSourceError as e:
        print("refused: %s" % e, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    print("wrote %s (checks: %s)" % (out, "all ok" if code == 0 else "some failed"))
    return code


if __name__ == "__main__":
    sys.exit(main())
