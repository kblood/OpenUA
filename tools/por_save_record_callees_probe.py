#!/usr/bin/env python3
"""Pool of Radiance record-routine callees: resolve the far targets of GAME.OVR:0x1F42C.

Static, read-only probe. Companion to docs/por-save-loader-trace.md, which left the three
far calls of the record routine unresolved. For each call it asks what the retail bytes
establish about the target, under three kinds of evidence kept apart:

  - Bytes: the call literal, the overlay fixup table that lists its seg word, the target
    file bytes under each candidate placement.
  - Residue law (bytes only): for a paragraph-aligned placement of a code image, a code
    address seg:off sits at file offset F with F mod 16 == off mod 16, whatever seg is.
    A placement that breaks this cannot be a paragraph-aligned load of that image.
  - Quoted (not derived here): the load-segment delta 0x0824 and routine B's live CS
    0x131C at file 0xAC76 come from the runtime capture cited in
    docs/por-ecl-target-probe.md. They are used only to name the window candidate.

It does not decide which placement is true, does not claim a save-file read or write,
and reads no save file beyond hashing it. Save offsets and lengths stay unknown.

Usage:
    python tools/por_save_record_callees_probe.py --install "G:/Games/Pool of Radiance/POOLRAD"

Output (default data/work/por-save-record-callees/retail):
    por_save_record_callees_probe.json       schema openua.por-save-record-callees v1
    por_save_record_callees_probe_report.md

Exit: 0 every callee resolved to one placement that the residue law allows and whose
bytes are read, 1 unresolved (the gap is the result), 2 named refusal.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Optional

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import por_loadpieces_handler as dec  # noqa: E402
import por_farcall_resolve as frs  # noqa: E402
import por_save_loader_trace as slt  # noqa: E402

REPO = HERE.parent
DATA_WORK = REPO / "data" / "work"
SCHEMA = "openua.por-save-record-callees"
SCHEMA_VERSION = 1
STATUS = "static-probe-only"
TOOL = "tools/por_save_record_callees_probe.py"
INSTALL_ENV = "OPENUA_POR_INSTALL"
DEFAULT_INSTALL = "G:/Games/Pool of Radiance/POOLRAD"

ENTRY = 0x1F42C
# The three far calls in the record routine (GAME.OVR). Literal = seg:off as written.
CALLS = (
    {"at": 0x1F4B0, "seg": 0x0AF8, "off": 0x16A8, "role": "fill (8-byte buffer, count 8, byte 0)",
     "bytes": "9a a8 16 f8 0a"},
    {"at": 0x1F4D8, "seg": 0x0AF8, "off": 0x0DC0, "role": "per-node flag test (slot byte, CS:0x1426)",
     "bytes": "9a c0 0d f8 0a"},
    {"at": 0x1F55A, "seg": 0x00AC, "off": 0x0025, "role": "append/register P",
     "bytes": "9a 25 00 ac 00"},
)

# Quoted by docs/por-ecl-target-probe.md and docs/por-ecl-fixup-probe.md (runtime capture).
LOAD_SEG_QUOTED = 0x0824         # PSP 0x0814 + 0x10; NOT derived from the bytes here
ROUTINE_B_CS_QUOTED = 0x131C     # live CS of the ECL far target 0AF8:023F
ROUTINE_B_FILE = 0xAC76          # file offset quoted as 131C:0000 (window placement)
IMAGE_BASE = 0x200               # START MZ image base (cparhdr 32)
DELTA_DI_ADD = 0x10              # fixup loop: DI = word[DS:0x4422] + 0x10 (value not established)

# Memset interface shape of the fill callee (from the caller's stack and the window body).
MEMSET_RE = re.compile(rb"\x8b\xdc.{1,24}?\xf3\xaa\xca\x08\x00", re.DOTALL)
RETF8_RE = re.compile(rb"\xca\x08\x00")


def _sha(data: bytes) -> str:
    import hashlib
    return hashlib.sha256(data).hexdigest()


def window_file(raw_seg: int, off: int) -> int:
    """Quoted window placement: file = 0xAC76 + (raw + LOAD_SEG - 131C) * 16 + off."""
    return ROUTINE_B_FILE + (raw_seg + LOAD_SEG_QUOTED - ROUTINE_B_CS_QUOTED) * 16 + off


def zero_skew_file(raw_seg: int, off: int) -> int:
    """Paragraph-aligned family with the image at file 0x200 (DI = load segment): file = 0x200 + raw*16 + off."""
    return IMAGE_BASE + raw_seg * 16 + off


def residue_ok(file_off: int, off: int) -> bool:
    return file_off % 16 == off % 16


def inspect_bytes(st: bytes, f: int, n: int = 24) -> dict:
    row = {"file": f, "in_image": f >= IMAGE_BASE and f < len(st),
           "bytes": st[f:f + n].hex(" ") if 0 <= f < len(st) else ""}
    if 0 <= f < len(st):
        row["prologue"] = st[f:f + 3] in (b"\x55\x89\xe5", b"\x55\x8b\xec")
        # A boundary is a return just before f: `ret` (c3), `retf` (cb), `ret n` / `retf n` (c2/ca + 2 bytes).
        row["after_return"] = (f >= 1 and st[f - 1] in (0xC3, 0xCB)) or (f >= 3 and st[f - 3] in (0xC2, 0xCA))
        row["stub_cd3f"] = st[f:f + 2] == b"\xcd\x3f"
    return row


def decode_summary(st: bytes, f: int, limit: int = 400) -> dict:
    if not (IMAGE_BASE <= f < len(st)):
        return {"decoded": False, "reason": "outside START image"}
    insns, err = dec.linear(st, f, limit, stop_on_ret=True)
    if not insns:
        return {"decoded": False, "reason": err or "no instruction"}
    last = insns[-1]
    return {"decoded": err is None, "insn_count": len(insns), "error": err,
            "terminal": last.name, "terminal_at": last.off}


def memset_candidates(st: bytes) -> dict:
    """Every START body that ends `rep stosb ; retf 8` (the fill interface), with its residue."""
    rows = []
    for m in MEMSET_RE.finditer(st):
        rows.append({"start_candidate": m.start(), "end": m.end(), "residue_mod16": m.start() % 16})
    retf8 = [m.start() for m in RETF8_RE.finditer(st)]
    return {
        "rep_stosb_retf8_bodies": rows,
        "retf8_count": len(retf8),
        "retf8_at_residue_8_count": sum(1 for f in retf8 if f % 16 == 8),
    }


def analyze(ovr: bytes, st: bytes) -> dict:
    groups = frs.scan_groups(st, ovr)
    grp = frs.group_containing_code(groups, ENTRY)
    fixups = frs.fixup_table(ovr, grp) if grp else set()
    site_rows = []
    for c in CALLS:
        at = c["at"]
        seg_word_rel = (at + 3) - (grp["fileofs"] if grp else 0)
        row = {
            "at": at, "seg": c["seg"], "off": c["off"], "role": c["role"],
            "bytes_ok": ovr[at:at + 5].hex(" ") == c["bytes"],
            "bytes": ovr[at:at + 5].hex(" "),
            "seg_word_overlay_rel": seg_word_rel,
            "seg_word_fixup_listed": seg_word_rel in fixups,
            "delta_chain": "DI = word[DS:0x4422] + 0x10 (value not established)",
        }
        # Candidate placements, each checked against the residue law and the target bytes.
        cands = []
        w = window_file(c["seg"], c["off"])
        cands.append({"name": "window-quoted", "file": w, "residue_ok": residue_ok(w, c["off"]),
                      "status": "quoted placement; not paragraph-consistent" if not residue_ok(w, c["off"])
                      else "quoted placement; residue-consistent",
                      "target": inspect_bytes(st, w), "decode": decode_summary(st, w)})
        z = zero_skew_file(c["seg"], c["off"])
        cands.append({"name": "zero-skew-DI-equals-load", "file": z, "residue_ok": residue_ok(z, c["off"]),
                      "status": "paragraph-consistent family member (k = 0); k is not fixed by the bytes",
                      "target": inspect_bytes(st, z), "decode": decode_summary(st, z)})
        row["candidates"] = cands
        row["window_minus_zero_skew"] = w - z
        site_rows.append(row)
    ms = memset_candidates(st)
    fill = site_rows[0]
    # Residue-consistent memset: a rep-stosb body must start at file residue == 0x16A8 mod 16 (= 8).
    res_consistent_memset = [r for r in ms["rep_stosb_retf8_bodies"]
                             if residue_ok(r["start_candidate"], CALLS[0]["off"])]
    fill_verdict = {
        "window_candidate_is_memset_shape": any(
            r["start_candidate"] == fill["candidates"][0]["file"] for r in ms["rep_stosb_retf8_bodies"]),
        "residue_consistent_memset_bodies": res_consistent_memset,
        "retf8_bodies_at_residue_8": ms["retf8_at_residue_8_count"],
    }
    resolved = False
    diagnostics = [
        "load-segment delta value is not derived; 0x0824 and 131C:0000 = 0xAC76 are quoted",
        "a placement is an assumption until a paragraph-consistent origin fixes k",
    ]
    if not res_consistent_memset:
        diagnostics.append("no residue-consistent rep-stosb/retf-8 body exists in START: the window fill fails the residue law")
    return {
        "group": {"fileofs": grp["fileofs"], "codesz": grp["codesz"], "fixupsz": grp["fixupsz"],
                  "stub_delta": grp["stub_delta"], "overlay_rel_entry": ENTRY - grp["fileofs"]} if grp else None,
        "sites": site_rows,
        "fill_verdict": fill_verdict,
        "memset_scan": {k: v for k, v in ms.items() if k != "rep_stosb_retf8_bodies"},
        "memset_bodies": ms["rep_stosb_retf8_bodies"],
        "resolved": resolved,
        "diagnostics": diagnostics,
    }


def find_install(arg: Optional[str]) -> Path:
    return Path(arg or os.environ.get(INSTALL_ENV) or DEFAULT_INSTALL)


def probe(install: Path, out: Path, allow_unpinned: bool = False) -> tuple[dict, int]:
    for name in slt.PINS:
        if not (install / name).is_file():
            raise FileNotFoundError("missing install file: %s" % name)
    before = slt._snapshot(install)
    pin_ok = {n: before[n]["size"] == s and before[n]["sha256"] == h for n, (s, h) in slt.PINS.items()
              if n in ("GAME.OVR", "START.EXE")}
    if not allow_unpinned and not all(pin_ok.values()):
        raise ValueError("pin mismatch: %s" % ", ".join(n for n, ok in pin_ok.items() if not ok))
    ovr = (install / "GAME.OVR").read_bytes()
    st = (install / "START.EXE").read_bytes()
    res = analyze(ovr, st)
    after = slt._snapshot(install)
    unchanged = before == after
    diag = list(res["diagnostics"])
    if not unchanged:
        diag.append("install changed during the run")
    doc = {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "status": STATUS, "tool": TOOL,
        "playable": False,
        "entry": ENTRY,
        "save_offsets_proven": [], "save_lengths_proven": [],
        "pins_match": pin_ok,
        "install_unchanged": unchanged,
        "hashes_before": before, "hashes_after": after,
        "result": res,
        "diagnostics": diag,
    }
    clean = res["resolved"] and unchanged
    return doc, (0 if clean else 1)


def render_report(doc: dict) -> str:
    r = doc["result"]
    lines = [
        "# PoR record-routine callees (GAME.OVR:0x1F42C): static probe",
        "",
        "Status: %s. `playable: %s`. Resolved: %s. Install unchanged: %s." % (
            doc["status"], str(doc["playable"]).lower(), str(r["resolved"]).lower(),
            str(doc["install_unchanged"]).lower()),
        "",
        "## Overlay group",
        "",
    ]
    g = r["group"]
    if g:
        lines.append("- fileofs `0x%X`, codesz `0x%X`, fixupsz `0x%X`; entry at overlay-relative `0x%X`." % (
            g["fileofs"], g["codesz"], g["fixupsz"], g["overlay_rel_entry"]))
    lines += ["", "## Call sites", "",
              "| Site | Literal | Bytes ok | Seg word fixup-listed | Window file | Residue (window) | Zero-skew file | Residue (zero-skew) |",
              "| --- | --- | --- | --- | ---: | --- | ---: | --- |"]
    for s in r["sites"]:
        w, z = s["candidates"]
        lines.append("| `0x%X` | `%04X:%04X` | %s | %s | `0x%X` | %s | `0x%X` | %s |" % (
            s["at"], s["seg"], s["off"], s["bytes_ok"], s["seg_word_fixup_listed"],
            w["file"], "ok" if w["residue_ok"] else "**fails**", z["file"], "ok" if z["residue_ok"] else "fails"))
    lines += ["", "## Fill callee (`0AF8:16A8`)", ""]
    fv = r["fill_verdict"]
    lines.append("- Window candidate has the rep-stosb/retf-8 fill shape: %s." % fv["window_candidate_is_memset_shape"])
    lines.append("- Residue-consistent rep-stosb/retf-8 bodies in START: %d." % len(fv["residue_consistent_memset_bodies"]))
    lines.append("- Bodies ending `retf 8` at file residue 8 (all shapes): %d." % fv["retf8_bodies_at_residue_8"])
    lines += ["", "## Diagnostics", ""]
    lines += ["- " + d for d in doc["diagnostics"]]
    lines.append("")
    return "\n".join(lines)


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "por_save_record_callees_probe.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
    (out / "por_save_record_callees_probe_report.md").write_text(render_report(doc), encoding="utf-8")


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
    ap.add_argument("-o", "--output", default=str(DATA_WORK / "por-save-record-callees" / "retail"))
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
    except (FileNotFoundError, ValueError) as e:
        print("refused: %s" % e, file=sys.stderr)
        return 2
    write_outputs(doc, out)
    print("wrote %s" % out)
    return code


if __name__ == "__main__":
    sys.exit(main())
