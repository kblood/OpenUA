#!/usr/bin/env python3
"""Pool of Radiance START.EXE INT 3Fh handler locator: static byte probe.

Status: STATIC-PROBE-ONLY. Read-only, stdlib-only, playable: false.

The VROOMM far-call stubs in the resident START.EXE are ``CD 3F <proc_off> 00``,
so every overlay call that reaches a stub enters the resident through INT 3Fh.
This probe asks which START.EXE code installs the INT 3Fh vector, which routine
does it, and what that routine stores beside it. It reports:

  * every ``mov ax,253Fh`` (AH=25h set vector 3Fh) followed by ``int 21h``, with
    the handler offset loaded into DX just before the call;
  * every ``mov ah,35h`` (AH=35h get vector) with its file offset, as the save
    side of the install/restore pattern (the vector number is loaded by
    ``mov al,3Fh``, so only the AH=35h sites are counted, not matched to 3Fh);
  * for each install site, the nearest preceding ``push bp; mov bp,sp``
    prologue (byte pattern, alignment not verified), the first ``ret``/``retf``
    after the site, and the routine's DOS file calls and far-pointer stores;
  * a naive segment-base scan (paragraph bases where the handler offsets reach
    IRET). It is reported as a non-discriminating count and selects no base.

It does NOT establish the handler's code segment (the CS value the install runs
with is not fixed by the bytes), so it does not decode the handler body and
does not establish the handler's stack effect. It does not give opcode 0x37 a
meaning, does not name a runtime callee, does not bind WALLDEF, and emits no
module.

Usage
  python3 tools/por_int3f_handler.py --install "PATH/TO/POOLRAD" \
      -o data/work/por-int3f-handler/retail

Outputs in OUT (deterministic: sorted keys, no timestamps, no absolute paths):
  por_int3f_handler.json        schema openua.por-int3f-handler, playable: false
  por_int3f_handler_report.md   the install sites, routines and open questions

Exit codes
  0  pins match and at least one INT 3Fh install site was located
  1  output written with a diagnostic (no install site found, or a site has no
     enclosing return)
  2  named refusal: bad install, a file not matching its pin (without
     --allow-unpinned), or unsafe output location
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_loadpieces_handler as handler  # noqa: E402
import por_farcall_resolve as farcall  # noqa: E402

SCHEMA = "openua.por-int3f-handler"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_int3f_handler.py"
EXE_NAME = "START.EXE"
OVR_NAME = "GAME.OVR"
PINNED = farcall.PINNED

VECTOR = 0x3F
SET_AX = b"\xb8\x3f\x25"        # mov ax,253Fh  (AH=25h set, AL=3Fh)
GET_AH = b"\xb4\x35"            # mov ah,35h    (AH=35h get vector)
INT21 = b"\xcd\x21"
PROLOGUES = (b"\x55\x8b\xec", b"\x55\x89\xe5")
PROLOGUE_WINDOW = 0x400         # bytes searched backward for the enclosing prologue
PROLOGUE_TRUST_DISTANCE = 0x100  # a prologue farther back than this does not establish the entry
ROUTINE_WINDOW = 0x300          # instructions decoded forward to the first return
MAX_RET_INSNS = 400
PUSH_CS_POP_DS = b"\x0e\x1f"
DOS_FILE_AH = {0x3D: "open", 0x3E: "close", 0x3F: "read", 0x42: "lseek"}


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _decode(data: bytes, p: int):
    """Decode one instruction; any decode failure (incl. unsupported forms) returns None."""
    try:
        return handler.decode(data, p)
    except Exception:  # decoder raises DecodeError or IndexError on invalid forms
        return None


def _chain_to(data: bytes, start: int, stop: int):
    """Linear decode from start; return the instruction list if it ends exactly at stop."""
    out = []
    p = start
    while p < stop:
        ins = _decode(data, p)
        if ins is None:
            return None
        out.append(ins)
        p = ins.end
    return out if p == stop else None


def _dx_load_before(data: bytes, at: int, back: int = 12) -> Optional[int]:
    """Handler offset from the nearest ``mov dx,imm16`` whose chain ends exactly at ``at``."""
    for q in range(at - 3, max(0, at - back) - 1, -1):
        if data[q:q + 1] != b"\xba":
            continue
        chain = _chain_to(data, q, at)
        if chain is not None:
            return int.from_bytes(data[q + 1:q + 3], "little")
    return None


def _find_all(data: bytes, pat: bytes, lo: int, hi: int) -> list[int]:
    out = []
    i = data.find(pat, lo, hi)
    while i != -1:
        out.append(i)
        i = data.find(pat, i + 1, hi)
    return out


def _nearest_prologue_before(data: bytes, at: int) -> Optional[int]:
    best = None
    for pat in PROLOGUES:
        i = data.rfind(pat, max(0, at - PROLOGUE_WINDOW), at)
        if i != -1 and (best is None or i > best):
            best = i
    return best


def _first_return_after(data: bytes, at: int) -> Optional[dict]:
    """Linear decode forward from ``at`` to the first ret/retf/iret (bounded)."""
    p = at
    for _ in range(MAX_RET_INSNS):
        ins = _decode(data, p)
        if ins is None:
            return None
        if ins.flow in ("ret", "retf") or ins.raw == b"\xcf":
            return {"at": ins.off, "text": ins.text(), "imm": ins.imm, "kind": ins.flow}
        if p - at > ROUTINE_WINDOW:
            return None
        p = ins.end
    return None


def find_install_sites(data: bytes, hdr: int) -> list[dict]:
    """Every ``mov ax,253Fh; int 21h`` in the resident image, with its DX handler offset."""
    sites = []
    for at in _find_all(data, SET_AX, hdr, len(data) - 5):
        if data[at + 3:at + 5] != INT21:
            continue
        dx_imm = _dx_load_before(data, at)
        window = data[max(hdr, at - 64):at]
        ds_pair = window.rfind(PUSH_CS_POP_DS)
        sites.append({
            "at": at,
            "image_offset": at - hdr,
            "int21_at": at + 3,
            "dx_handler_offset": dx_imm,
            "dx_load_chain_exact": dx_imm is not None,
            "push_cs_pop_ds_within_64_before": ds_pair != -1,
            "ds_cs_pair_at": (max(hdr, at - 64) + ds_pair) if ds_pair != -1 else None,
        })
    return sites


def find_get_sites(data: bytes, hdr: int) -> list[int]:
    """File offsets of ``mov ah,35h`` followed by ``int 21h`` (AH=35h get vector)."""
    return [at for at in _find_all(data, GET_AH, hdr, len(data) - 4)
            if data[at + 2:at + 4] == INT21]


def routine_context(data: bytes, hdr: int, site: dict) -> dict:
    """Enclosing prologue, first return after the site, and the routine's DOS and store facts."""
    at = site["at"]
    entry = _nearest_prologue_before(data, at)
    ret = _first_return_after(data, at)
    ctx: dict = {
        "prologue_at": entry,
        "prologue_image_offset": (entry - hdr) if entry is not None else None,
        "prologue_distance": (at - entry) if entry is not None else None,
        "first_return_after_site": ret,
        "dos_file_calls": [],
        "far_pointer_stores": [],
        "mov_word_stores": [],
    }
    if entry is None or ret is None:
        return ctx
    stop = ret["at"]
    p = entry
    pending_off: Optional[tuple] = None
    while p < stop:
        ins = _decode(data, p)
        if ins is None:
            break
        raw = ins.raw
        if raw[:1] == b"\xb4" and len(raw) == 2 and raw[1] in DOS_FILE_AH:
            ctx["dos_file_calls"].append({"at": p, "ah": raw[1], "name": DOS_FILE_AH[raw[1]]})
        if raw[:3] == b"\xb8\x00\x42":
            ctx["dos_file_calls"].append({"at": p, "ah": 0x42, "name": "lseek"})
        if raw[:2] == b"\xc7\x06" and len(raw) == 6:
            disp = int.from_bytes(raw[2:4], "little")
            imm = int.from_bytes(raw[4:6], "little")
            ctx["mov_word_stores"].append({"at": p, "disp": disp, "imm": imm})
            pending_off = (p, disp, imm)
        elif raw[:2] == b"\x8c\x0e" and len(raw) == 4:
            disp = int.from_bytes(raw[2:4], "little")
            ctx["mov_word_stores"].append({"at": p, "disp": disp, "seg_is_cs": True})
            if pending_off is not None and disp == pending_off[1] + 2 and p - pending_off[0] <= 8:
                ctx["far_pointer_stores"].append({
                    "off_at": pending_off[0], "seg_at": p,
                    "disp": pending_off[1], "offset_value": pending_off[2],
                    "seg_value": "CS (runtime segment, not literal)",
                })
            pending_off = None
        p = ins.end
    return ctx


def segment_base_scan(data: bytes, hdr: int, offsets: list[int], max_base: int) -> dict:
    """Naive scan: paragraph bases whose handler offsets all reach IRET within 40 instructions.

    This is a count, not a selection. Each base is a candidate for the install
    routine's CS; the decode test only checks for IRET within a short window and
    cannot tell code from data, so no base is chosen from it.
    """
    passing: list[int] = []
    for P in range(0, max_base + 1):
        base = hdr + P * 16
        if base >= len(data):
            break
        ok = True
        for off in offsets:
            p = base + off
            reached = False
            for _ in range(40):
                ins = _decode(data, p)
                if ins is None or ins.flow in ("ret", "retf", "jmp", "jmp_far",
                                               "indirect_jmp", "indirect_jmpf"):
                    break
                if ins.raw == b"\xcf":
                    reached = True
                    break
                p = ins.end
            if not reached:
                ok = False
                break
        if ok:
            passing.append(P)
    if passing:
        reason = ("the IRET window test passes %d base(s) and cannot tell code from data; "
                  "none is selected" % len(passing))
    else:
        reason = ("no tested base reaches IRET for every tested offset within the window; "
                  "the scan selects no base and gives no segment for the install routine")
    return {
        "offsets_tested": offsets,
        "max_base_tested": max_base,
        "passing_base_count": len(passing),
        "passing_bases": ["0x%x" % P for P in passing[:64]],
        "selected_base": None,
        "reason_not_selected": reason,
    }


def analyze(start: bytes) -> dict:
    hdr = farcall.mz_image_base(start)
    sites = find_install_sites(start, hdr)
    gets = find_get_sites(start, hdr)
    contexts = []
    for s in sites:
        c = routine_context(start, hdr, s)
        s_out = dict(s)
        s_out["routine"] = c
        contexts.append(s_out)
    diagnostics: list[str] = []
    if not sites:
        diagnostics.append("no INT 3Fh install site (mov ax,253Fh; int 21h) found in START.EXE")
    for s in contexts:
        dist = s["routine"]["prologue_distance"]
        if dist is None:
            diagnostics.append("install site at 0x%x has no preceding prologue within %d bytes"
                               % (s["at"], PROLOGUE_WINDOW))
        elif dist > PROLOGUE_TRUST_DISTANCE:
            diagnostics.append("install site at 0x%x: nearest prologue is %d bytes earlier; "
                               "the routine entry is not established" % (s["at"], dist))
        if s["routine"]["first_return_after_site"] is None:
            diagnostics.append("install site at 0x%x has no return within the routine window" % s["at"])
        if not s["dx_load_chain_exact"]:
            diagnostics.append("install site at 0x%x: no mov dx,imm16 whose chain ends at the site"
                               % s["at"])
    offsets = sorted({s["dx_handler_offset"] for s in contexts if s["dx_handler_offset"] is not None})
    max_site = max((s["at"] for s in sites), default=hdr)
    scan = segment_base_scan(start, hdr, offsets, max(0, (max_site - hdr) // 16)) if offsets else None
    return {
        "image_base": hdr,
        "install_sites": contexts,
        "get_vector_sites": [{"at": g, "image_offset": g - hdr} for g in gets],
        "handler_offsets": offsets,
        "segment_base_scan": scan,
        "diagnostics": diagnostics,
    }


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    exe_path = install / EXE_NAME
    ovr_path = install / OVR_NAME
    if not exe_path.is_file():
        raise PorSourceError("%s not found in the install folder" % EXE_NAME)
    if not ovr_path.is_file():
        raise PorSourceError("%s not found in the install folder" % OVR_NAME)
    start = exe_path.read_bytes()
    ovr = ovr_path.read_bytes()
    pin_status = {}
    for name, data in ((OVR_NAME, ovr), (EXE_NAME, start)):
        size, sha = PINNED[name]
        ok = len(data) == size and _sha(data) == sha
        pin_status[name] = {"size": len(data), "sha256": _sha(data), "pin_match": ok}
        if not ok and not allow_unpinned:
            raise PorSourceError("%s does not match its pinned size and SHA-256 "
                                 "(use --allow-unpinned to probe it anyway; the output "
                                 "will not be retail evidence)" % name)
    result = analyze(start)
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "tool": TOOL,
        "status": STATUS,
        "playable": False,
        "source": {"pins": pin_status,
                   "all_pins_match": all(v["pin_match"] for v in pin_status.values())},
        "assumptions": [
            "START.EXE is the VROOMM resident; its MZ header has nreloc 0.",
            "An install site's DX immediately before int 21h is the handler offset relative to the install routine's CS.",
            "The install routine's CS is not established by these bytes (see not_established).",
        ],
        "established_by_bytes": [
            "START.EXE contains mov ax,253Fh; int 21h sites that set INT 3Fh (see install_sites).",
            "Each install site's DX load gives a handler offset relative to the routine's CS.",
            "Each install routine's far-pointer stores (mov word, then mov seg,cs) are listed (see routines).",
        ],
        "not_established": [
            "The code segment (CS value) each install routine runs with, so the handler's file offset is not fixed.",
            "The handler body, its stack effect on the INT 3Fh frame and the caller's argument words.",
            "Which install site is live at runtime, or whether both run in one session.",
            "How the handler maps a stub's proc_off to an overlay entry.",
            "Opcode 0x37 semantics, a runtime callee, and any WALLDEF binding.",
        ],
        "arity_comparison": {
            "document": "docs/por-candidate-procs.md",
            "status": "conditional",
            "reason": "the arity comparison assumes the INT 3Fh path preserves caller argument words; "
                      "the handler's stack effect is not decoded here, so neither validity nor invalidity follows.",
        },
        **result,
    }
    write_outputs(doc, out)
    if doc["diagnostics"] or not doc["source"]["all_pins_match"] or not doc["install_sites"]:
        return doc, 1
    return doc, 0


def render_report(doc: dict) -> str:
    lines = [
        "# PoR START.EXE INT 3Fh handler locator (static probe)",
        "",
        "Status: %s, playable: %s." % (doc["status"], str(doc["playable"]).lower()),
        "",
        "## Pins",
        "",
    ]
    for name, v in sorted(doc["source"]["pins"].items()):
        lines.append("- `%s`: %d bytes, sha256 `%s`, pin match %s"
                     % (name, v["size"], v["sha256"], str(v["pin_match"]).lower()))
    lines += ["", "## INT 3Fh install sites", "",
              "| site (file) | image | DX handler offset | push cs/pop ds within 64 bytes | prologue | first return | DOS file calls |",
              "| --- | --- | --- | --- | --- | --- | --- |"]
    for s in doc["install_sites"]:
        r = s["routine"]
        ret = r["first_return_after_site"]
        lines.append("| 0x%x | 0x%x | %s | %s | %s | %s | %d |" % (
            s["at"], s["image_offset"],
            ("0x%x" % s["dx_handler_offset"]) if s["dx_handler_offset"] is not None else "-",
            str(s["push_cs_pop_ds_within_64_before"]).lower(),
            ("0x%x (%d bytes earlier)" % (r["prologue_at"], r["prologue_distance"]))
            if r["prologue_at"] is not None else "-",
            ("0x%x %s" % (ret["at"], ret["text"])) if ret else "-",
            len(r["dos_file_calls"])))
    lines += ["", "## Far-pointer stores in each install routine", ""]
    for s in doc["install_sites"]:
        fps = s["routine"]["far_pointer_stores"]
        lines.append("- site 0x%x: %s" % (s["at"], "; ".join(
            "[0x%x] = 0x%x, seg = CS (stored at 0x%x)" % (f["disp"], f["offset_value"], f["off_at"])
            for f in fps) or "none"))
    lines += ["", "## Get-vector (AH=35h) sites", ""]
    lines += ["- 0x%x (image 0x%x)" % (g["at"], g["image_offset"]) for g in doc["get_vector_sites"]] or ["- none"]
    sb = doc["segment_base_scan"]
    lines += ["", "## Segment-base scan (not a selection)", ""]
    if sb is None:
        lines.append("- not run (no handler offsets)")
    else:
        lines.append("- offsets tested %s; naive passing bases %d; selected base: %s"
                     % (", ".join("0x%x" % o for o in sb["offsets_tested"]),
                        sb["passing_base_count"], sb["selected_base"] or "none"))
        lines.append("- %s" % sb["reason_not_selected"])
    lines += ["", "## Arity comparison", "",
              "- `docs/por-candidate-procs.md`: %s. %s" % (doc["arity_comparison"]["status"],
                                                           doc["arity_comparison"]["reason"])]
    lines += ["", "## Diagnostics", ""]
    lines += ["- %s" % d for d in doc["diagnostics"]] or ["- none"]
    lines += ["", "## Established by bytes", ""] + ["- %s" % x for x in doc["established_by_bytes"]]
    lines += ["", "## Not established", ""] + ["- %s" % x for x in doc["not_established"]]
    return "\n".join(lines) + "\n"


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_int3f_handler.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    (out / "por_int3f_handler_report.md").write_text(render_report(doc), encoding="utf-8")


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    ap.add_argument("--install", required=True, help="user-supplied PoR install folder (read-only)")
    ap.add_argument("-o", "--out", required=True, help="output folder (outside the install)")
    ap.add_argument("--allow-unpinned", action="store_true",
                    help="probe files that do not match the pinned size/SHA-256 (not retail evidence)")
    args = ap.parse_args(argv)
    try:
        out = validate_output_dir(Path(args.install), Path(args.out))
        doc, code = probe(Path(args.install), out, allow_unpinned=args.allow_unpinned)
    except PorSourceError as exc:
        print("por_int3f_handler: error: %s" % exc, file=sys.stderr)
        return 2
    print("wrote %s and %s (static-probe-only, playable=false; install sites %d; diagnostics %d)"
          % (out / "por_int3f_handler.json", out / "por_int3f_handler_report.md",
             len(doc["install_sites"]), len(doc["diagnostics"])))
    return code


if __name__ == "__main__":
    sys.exit(main())
