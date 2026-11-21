#!/usr/bin/env python3
"""Offline identity check: a pinned START.EXE entry window against one raw RAM dump.

playable: false. This is a memory-dump identity validator. It reads a raw linear memory dump and a
user-supplied START.EXE, both read-only. It never connects to GameLink, DOSBox or any emulator,
never interacts with a running process, and never writes into the install. Its only output is one
JSON report under data/work/.

Checks, in order (each is derived from the inputs, nothing is hardcoded except the START.EXE pin):

  1. START.EXE is the pinned build (size + SHA-256). Unpinned input is refused, with no override.
  2. Its MZ header is well formed (signature, page count against file size, entry in range).
     The entry file offset is header_paragraphs*16 + CS*16 + IP, read from the header.
  3. The 16-byte window at that entry offset occurs EXACTLY ONCE in the dump. Zero hits is a
     refusal (absent); more than one is a refusal (ambiguous). One hit at linear E gives the copy's
     entry as D:IP with D = (E - IP) / 16, which must be paragraph aligned, else mismatch.
  4. Optional PSP relation. The caller names a PSP segment P. The PSP must begin CD 20. Optionally
     the caller names an offset (--link-off) inside the copy segment D; the word there must equal
     P + 10h (the DOS convention that an EXE image loads at PSP+10h). The offset is the caller's
     choice; the tool does not know where that word lives.
  5. Self-relocation (PoR-proven entry code, read from the PINNED FILE, not the dump). The 16-byte
     entry window at file 0xF932 is, in order:
         mov ax,es ; add ax,imm16 ; push cs ; pop ds ; mov [disp16],ax ; add ax,[disp16] ; mov es,ax
     Each opcode span is byte-checked against the expected bytes, and the add at entry+0Ah is
     also checked as the exact four bytes 03 06 0C 00 (opcode plus disp16 000Ch). Operands are
     decoded from the same bytes: imm16 must be 10h, the store disp16 must equal --link-off, and
     the add disp16 must be 000Ch (the copy offset stored at DS:000C). Then the memory equation
     is checked in the dump, with D the single-hit copy segment from step 3 and L = P + 10h:
         word[D:store] == L                   (the load segment the code stored)
         D == (L + word[D:000C]) mod 10000h   (the copy segment is L plus the copy offset word)
     This assumes DS = D when the add runs (push cs / pop ds with CS = D). That is NOT established
     and is listed under "not_established". The check is a memory-content relation only.
  6. Optional raw words at caller-named SEG:OFF, labelled as candidates, never as observations.

What this does NOT establish (also listed under "not_established" in the report):
  - the live CPU DS register, or what DS points at, at any instant;
  - the contents of DS:0x4422, or of any location, at the fixup routine;
  - that the dump was taken at any particular execution point;
  - that bytes beyond the 16-byte entry window equal START.EXE (only the window is compared);
  - that segment D is the segment the running program executes from, beyond the single-hit window;
  - that the self-relocation code ran (CS = DS = D) at any instant; the equation is memory only.

Usage:
  python tools/por_live_dump_identity.py --start PATH/TO/START.EXE --dump data/work/.../ram-000000-100000.bin \
      --psp 1856 --link-off 4 [--word SEG:OFF ...] [--dump-base HEX] [-o data/work/OUTDIR]

Exit 0 every requested check holds; 1 a check does not hold (reported); 2 named refusal.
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

SCHEMA = "openua.por-live-dump-identity"
SCHEMA_VERSION = 1
# Retail START.EXE pin. Same build and hash as tools/por_int3f_live_probe.py PINS["START.EXE"];
# tests/test_por_live_dump_identity.py cross-checks the two so they cannot drift apart silently.
START_PIN = {"size": 65231,
             "sha256": "d825df2b174675c9088ba1489488bdeebe66ad2a22943f17d3a198e60b6a07bd"}
WINDOW = 16                      # bytes of entry code compared against the dump
PARA = 16
PSP_SIGNATURE = bytes([0xCD, 0x20])  # INT 20h at PSP offset 0
PSP_TO_IMAGE = 0x10              # DOS: an EXE image loads at PSP segment + 10h
CANDIDATE_LABEL = "candidate, not register observation"
NOT_ESTABLISHED = [
    "live CPU DS register value, at any instant",
    "contents of DS:0x4422 (or any location) at the fixup routine",
    "the execution point at which the dump was taken",
    "that bytes beyond the 16-byte entry window equal START.EXE",
    "that the copy segment is the segment the running program executes from",
    "that the self-relocation code ran with CS = DS = D at any instant (memory relation only)",
]
# Self-relocation (see check_self_reloc). Opcode spans of the pinned 16-byte entry window, as
# (offset in window, expected opcode bytes, meaning). Operands are decoded separately.
SELF_RELOC_OPCODES = [
    (0, b"\x8C\xC0", "mov ax,es"),
    (2, b"\x05", "add ax,imm16"),
    (5, b"\x0E", "push cs"),
    (6, b"\x1F", "pop ds"),
    (7, b"\xA3", "mov [disp16],ax"),
    (10, b"\x03\x06", "add ax,[disp16]"),
    (14, b"\x8E\xC0", "mov es,ax"),
]
SELF_RELOC_COPY_OFFSET = 0x000C  # disp16 of the add: the copy offset stored at DS:000C
# The add ax,[disp16] instruction at window offset 0xA, exactly as pinned: opcode 03 06, then the
# disp16 0C 00 (little-endian 000C). Checked as one four-byte span so the offset is pinned too.
SELF_RELOC_ADD_SPAN_OFF = 10
SELF_RELOC_ADD_BYTES = bytes([0x03, 0x06, 0x0C, 0x00])

REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_WORK = REPO_ROOT / "data" / "work"
DEFAULT_OUT = DATA_WORK / "por-live-dump-identity"
DUMP_NAME_RE = re.compile(r"ram-([0-9a-fA-F]+)-([0-9a-fA-F]+)\.bin$")


class Refusal(Exception):
    """Named refusal: an input is missing, unpinned, ambiguous, malformed, or unsafe to write."""


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def load_start(path: Path, pin: dict) -> bytes:
    """Read START.EXE read-only. Refuse anything that does not match the pin exactly."""
    if not path.is_file():
        raise Refusal(f"START.EXE not found: {path}")
    data = path.read_bytes()
    if len(data) != pin["size"] or sha256(data) != pin["sha256"]:
        raise Refusal(f"START.EXE does not match the pin (size {len(data)}); refusing unpinned input")
    return data


def parse_mz(data: bytes) -> dict:
    """Read the MZ header fields the check needs. Refuse anything that is not a sane MZ image."""
    if len(data) < 0x1C or data[:2] not in (b"MZ", b"ZM"):
        raise Refusal("START.EXE is not an MZ executable")
    cblp, cp, crlc, cparhdr = struct.unpack_from("<HHHH", data, 2)
    _ss, _sp, _csum, ip, cs = struct.unpack_from("<HHHHH", data, 0x0E)
    if cp == 0:
        raise Refusal("MZ page count is zero")
    expected = (cp - 1) * 512 + cblp if cblp else cp * 512
    if expected != len(data):
        raise Refusal(f"MZ page count implies {expected} bytes, file is {len(data)}")
    header = cparhdr * PARA
    entry = header + cs * PARA + ip
    if header == 0 or header > len(data):
        raise Refusal("MZ header size is outside the file")
    if entry + WINDOW > len(data):
        raise Refusal("MZ entry window runs past the end of the file")
    return {"header_bytes": header, "relocations": crlc, "cs": cs, "ip": ip,
            "entry_file_offset": entry}


def resolve_dump_base(path: Path, data_len: int, base_arg: Optional[int]) -> int:
    """Dump base from the caller or from the ram-LO-HI.bin name. Refuse when they disagree."""
    name_base = None
    m = DUMP_NAME_RE.search(path.name)
    if m:
        lo, hi = int(m.group(1), 16), int(m.group(2), 16)
        if hi - lo != data_len:
            raise Refusal(f"dump is {data_len} bytes but its name says {hi - lo}")
        name_base = lo
    if base_arg is not None and name_base is not None and base_arg != name_base:
        raise Refusal(f"--dump-base {base_arg:X} disagrees with the file name base {name_base:X}")
    base = base_arg if base_arg is not None else name_base
    if base is None:
        raise Refusal("dump base unknown: name the file ram-LO-HI.bin or pass --dump-base")
    return base


class Dump:
    """A raw linear memory dump covering [base, base+len)."""

    def __init__(self, data: bytes, base: int):
        self.data, self.base = data, base

    def covers(self, lin: int, n: int) -> bool:
        return lin >= self.base and lin + n <= self.base + len(self.data)

    def read(self, lin: int, n: int) -> bytes:
        if not self.covers(lin, n):
            raise Refusal(f"dump does not cover linear 0x{lin:X}+{n}")
        off = lin - self.base
        return self.data[off:off + n]

    def find_all(self, needle: bytes) -> list[int]:
        hits, pos = [], self.data.find(needle)
        while pos != -1:
            hits.append(self.base + pos)
            pos = self.data.find(needle, pos + 1)
        return hits


def parse_seg_off(text: str) -> tuple[int, int]:
    m = re.fullmatch(r"([0-9A-Fa-f]{1,4}):([0-9A-Fa-f]{1,4})", text)
    if not m:
        raise Refusal(f"bad --word {text!r}; want SEG:OFF in hex")
    return int(m.group(1), 16), int(m.group(2), 16)


def check_copy(start: bytes, dump: Dump) -> tuple[dict, dict]:
    """Single-hit identity of the entry window; returns (mz info, copy info)."""
    mz = parse_mz(start)
    window = start[mz["entry_file_offset"]:mz["entry_file_offset"] + WINDOW]
    hits = dump.find_all(window)
    if not hits:
        raise Refusal("entry window does not occur in the dump (absent)")
    if len(hits) > 1:
        raise Refusal("entry window occurs %d times in the dump (ambiguous): %s"
                      % (len(hits), ", ".join(f"0x{h:X}" for h in hits)))
    lin = hits[0]
    ip = mz["ip"]
    copy = {"window_hex": window.hex().upper(), "hit_count": len(hits), "linear": f"0x{lin:X}",
            "ip": f"{ip:04X}", "segment": None, "paragraph_aligned": False}
    if lin - ip >= 0 and (lin - ip) % PARA == 0 and (lin - ip) // PARA <= 0xFFFF:
        copy["segment"] = f"{(lin - ip) // PARA:04X}"
        copy["paragraph_aligned"] = True
    return mz, copy


def check_psp(dump: Dump, psp: int) -> dict:
    lin = psp * PARA
    if not dump.covers(lin, 2):
        raise Refusal(f"PSP segment {psp:04X} is not covered by the dump")
    first = dump.read(lin, 2)
    return {"seg": f"{psp:04X}", "linear": f"0x{lin:X}", "first_bytes": first.hex().upper(),
            "int20_signature": first == PSP_SIGNATURE,
            "image_segment_expected": f"{(psp + PSP_TO_IMAGE) & 0xFFFF:04X}"}


def check_self_reloc(start: bytes, mz: dict, copy: dict, dump: Dump, psp: int, link_off: int) -> dict:
    """Self-relocation: opcode evidence from the pinned file, then the memory equation in the dump.

    The opcode bytes come from START.EXE at the entry file offset, never from the dump. The
    equation is evaluated only when the copy segment D is paragraph aligned (single-hit step 3).
    """
    entry = mz["entry_file_offset"]
    window = start[entry:entry + WINDOW]
    rows = []
    for rel, want, meaning in SELF_RELOC_OPCODES:
        got = window[rel:rel + len(want)]
        rows.append({"at": f"0x{entry + rel:X}", "got": got.hex().upper(),
                     "want": want.hex().upper(), "meaning": meaning, "ok": got == want})
    add_got = window[SELF_RELOC_ADD_SPAN_OFF:SELF_RELOC_ADD_SPAN_OFF + len(SELF_RELOC_ADD_BYTES)]
    rows.append({"at": f"0x{entry + SELF_RELOC_ADD_SPAN_OFF:X}", "got": add_got.hex().upper(),
                 "want": SELF_RELOC_ADD_BYTES.hex().upper(),
                 "meaning": "add ax,[000C] (opcode 03 06 + disp16 0C 00, exact)",
                 "ok": add_got == SELF_RELOC_ADD_BYTES})
    imm = struct.unpack_from("<H", window, 3)[0]
    store_disp = struct.unpack_from("<H", window, 8)[0]
    add_disp = struct.unpack_from("<H", window, 12)[0]
    fields = {"add_imm": f"{imm:04X}", "add_imm_is_psp_to_image": imm == PSP_TO_IMAGE,
              "store_disp": f"{store_disp:04X}", "store_disp_is_link_off": store_disp == link_off,
              "add_disp": f"{add_disp:04X}",
              "add_disp_is_copy_offset": add_disp == SELF_RELOC_COPY_OFFSET}
    pattern_ok = (all(r["ok"] for r in rows) and fields["add_imm_is_psp_to_image"]
                  and fields["store_disp_is_link_off"] and fields["add_disp_is_copy_offset"])

    # With L = P + 10h (the load segment), the relation is:
    #   word[D:store] == L   and   D == (L + word[D:000C]) mod 10000h
    equation = {"status": "not_evaluated: copy segment not paragraph aligned"}
    equation_ok = False
    if copy["paragraph_aligned"]:
        d = int(copy["segment"], 16)
        stored = struct.unpack("<H", dump.read(d * PARA + store_disp, 2))[0]
        copy_word = struct.unpack("<H", dump.read(d * PARA + SELF_RELOC_COPY_OFFSET, 2))[0]
        load_l = (psp + PSP_TO_IMAGE) & 0xFFFF
        store_is_load = stored == load_l
        expected_seg = (load_l + copy_word) & 0xFFFF
        equation = {"copy_seg": f"{d:04X}", "load_seg_L": f"{load_l:04X}",
                    "store_disp": f"{store_disp:04X}", "store_word": f"{stored:04X}",
                    "store_word_is_load_seg": store_is_load,
                    "copy_offset_word": f"{copy_word:04X}",
                    "computed_seg": f"{expected_seg:04X}",
                    "match": store_is_load and expected_seg == d}
        equation_ok = equation["match"]
    return {"opcode_evidence": rows, "fields": fields, "pattern_ok": pattern_ok,
            "equation": equation, "equation_ok": equation_ok}


def run(start_path: Path, dump_path: Path, *, dump_base: Optional[int], psp: Optional[int],
        link_off: Optional[int], words: list[str], out_dir: Path,
        pin: Optional[dict] = None) -> dict:
    pin = START_PIN if pin is None else pin  # resolved at call time, so a pin can be swapped
    out_dir = out_dir.resolve()
    if DATA_WORK.resolve() not in out_dir.parents:
        raise Refusal(f"output must be a folder under {DATA_WORK.as_posix()}; got {out_dir}")
    if psp is None or not 0 <= psp <= 0xFFFF:
        raise Refusal("--psp is required (the PSP segment the caller names, 0..FFFF hex)")
    if not dump_path.is_file():
        raise Refusal(f"dump not found: {dump_path}")
    if link_off is None:
        raise Refusal("--link-off is required: the PSP/load-segment relation is part of the check")
    if not 0 <= link_off <= 0xFFFE:
        raise Refusal("--link-off must be 0..FFFE")

    start = load_start(start_path, pin)
    start_before = sha256(start)
    dump_bytes = dump_path.read_bytes()
    dump = Dump(dump_bytes, resolve_dump_base(dump_path, len(dump_bytes), dump_base))

    # check_copy refuses unless the entry window occurs exactly once, so a reported copy is unique.
    mz, copy = check_copy(start, dump)
    psp_info = check_psp(dump, psp)
    checks = {
        "entry_window_unique": True,
        "copy_segment_paragraph_aligned": copy["paragraph_aligned"],
        "psp_int20_signature": psp_info["int20_signature"],
    }
    if copy["paragraph_aligned"]:
        seg = int(copy["segment"], 16)
        lin = seg * PARA + link_off
        word = struct.unpack("<H", dump.read(lin, 2))[0]
        expect = (psp + PSP_TO_IMAGE) & 0xFFFF
        link = {"copy_seg": f"{seg:04X}", "offset": f"{link_off:04X}",
                "linear": f"0x{lin:X}", "word": f"{word:04X}", "expected": f"{expect:04X}",
                "match": word == expect}
        checks["psp_image_word_at_copy_offset"] = link["match"]
    else:
        link = {"status": "not_evaluated: copy segment not paragraph aligned"}
        checks["psp_image_word_at_copy_offset"] = False

    self_reloc = check_self_reloc(start, mz, copy, dump, psp, link_off)
    checks["self_reloc_opcode_pattern"] = self_reloc["pattern_ok"]
    checks["self_reloc_equation"] = self_reloc["equation_ok"]

    word_rows = []
    for text in words:
        seg, off = parse_seg_off(text)
        lin = seg * PARA + off
        raw = struct.unpack("<H", dump.read(lin, 2))[0]
        word_rows.append({"seg": f"{seg:04X}", "off": f"{off:04X}", "linear": f"0x{lin:X}",
                          "word": f"{raw:04X}", "label": CANDIDATE_LABEL})

    start_after = sha256(start_path.read_bytes())
    if start_after != start_before:
        raise Refusal("START.EXE changed during the run; report discarded")

    status = "ok" if all(checks.values()) else "mismatch"
    report = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "playable": False,
        "status": status,
        "inputs": {
            "start": {"size": len(start), "sha256_before": start_before,
                      "sha256_after": start_after, "pinned": True,
                      "unchanged": start_after == start_before},
            "dump": {"name": dump_path.name, "size": len(dump_bytes), "sha256": sha256(dump_bytes),
                     "base": f"0x{dump.base:X}"},
        },
        "mz": {"header_bytes": f"0x{mz['header_bytes']:X}", "cs": f"{mz['cs']:04X}",
               "ip": f"{mz['ip']:04X}", "entry_file_offset": f"0x{mz['entry_file_offset']:X}",
               "relocations": mz["relocations"]},
        "copy": copy,
        "psp": psp_info,
        "link": link,
        "self_reloc": self_reloc,
        "words": word_rows,
        "checks": checks,
        "not_established": NOT_ESTABLISHED,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "por_live_dump_identity.json").write_text(json.dumps(report, indent=2) + "\n",
                                                         encoding="utf-8")
    return report


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[1])
    ap.add_argument("--start", required=True, type=Path, help="user-supplied START.EXE (read only)")
    ap.add_argument("--dump", required=True, type=Path, help="raw linear RAM dump")
    ap.add_argument("--dump-base", type=lambda s: int(s, 16), default=None,
                    help="linear base of the dump, hex (default: from ram-LO-HI.bin name)")
    ap.add_argument("--psp", type=lambda s: int(s, 16), default=None,
                    help="PSP segment the caller names, hex")
    ap.add_argument("--link-off", type=lambda s: int(s, 16), default=None, required=True,
                    help="offset inside the copy segment where the load-segment word is checked "
                         "(caller's choice; the tool does not know where that word lives)")
    ap.add_argument("--word", action="append", default=[],
                    help="SEG:OFF raw word to report as a candidate (repeatable)")
    ap.add_argument("-o", "--out", type=Path, default=DEFAULT_OUT,
                    help="output folder; must be under data/work")
    args = ap.parse_args(argv)
    try:
        report = run(args.start, args.dump, dump_base=args.dump_base, psp=args.psp,
                     link_off=args.link_off, words=args.word, out_dir=args.out)
    except Refusal as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(json.dumps({"status": report["status"], "checks": report["checks"],
                      "copy_linear": report["copy"]["linear"],
                      "copy_segment": report["copy"]["segment"],
                      "start_unchanged": report["inputs"]["start"]["unchanged"]}, indent=2))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
