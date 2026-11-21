#!/usr/bin/env python3
"""Pool of Radiance: do the exact-absent far-call target windows match a pinned file once the
far-call segment words are masked? A DIAGNOSTIC HYPOTHESIS TEST, read-only, stdlib-only.

Status: MASKED-OPERAND-HYPOTHESIS-ONLY. playable: false.

Inputs (all read-only; nothing is written into the install or into any running process):
  * the pinned retail GAME.OVR and START.EXE (exact size + SHA-256, via the overlay-group probe);
  * one raw linear memory dump, named ram-LO-HI.bin (default: the local wheel capture).

What it does:
  1. Reuses tools/por_overlay_group_map.py UNCHANGED (imported, not copied): maps the VROOMM group
     and classifies every far-call target window by exact 32-byte match. The sites whose exact
     status is "absent" are the in-scope set (12 sites, 6 distinct targets on the retail dump).
  2. For each distinct absent target, takes its 32 live bytes from the dump and MASKS ONLY the
     2-byte segment word of each embedded far-call operand: a 9A opcode at window index i with
     i+4 inside the window masks bytes i+3 and i+4. Everything else, including the 9A opcode and
     the 2-byte offset word, must match exactly.
  3. Guards against broad masking (see the constants below). A window with too many operands is
     refused; a window whose longest unmasked run is short, or whose unmasked bytes carry too few
     distinct values, is "not-evaluable" rather than tested.
  4. Searches GAME.OVR and START.EXE for every offset where all unmasked bytes match. The target is
     "masked-unique-<file>" only if exactly one such offset exists across both files.
  5. Reports, per target, the masked-byte count, the exact unmasked anchor length, the candidates
     in each file, and the segment-word deltas (live minus file). For each live segment, the
     displacement (file offset minus segment offset) of each unique candidate is checked for
     agreement across that segment's targets. That is a consistency observation, not a gate.

What it does NOT establish, and the report says so in "not_established":
  * that the mask is the right model: masking the segment word is an assumption that the loader
    rewrote it, not a proof of why the bytes differ;
  * that the matched file bytes are the code that was loaded or that any target ran or was called;
  * the origin of any routine, its reachability, or any PoR meaning.
GoldBox is never used as evidence here.

Exit codes: 0 every absent target has a unique masked candidate; 1 at least one target is not
unique (absent, ambiguous, or not-evaluable) or the probe ran but could not confirm all of them
(diagnostic); 2 named refusal.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
import por_overlay_group_map as ogm  # noqa: E402  (read-only reuse, not modified)

SCHEMA = "openua.por-target-mask-probe"
SCHEMA_VERSION = 1
STATUS_SCOPE = "masked-operand-hypothesis-only"
TOOL = "tools/por_target_mask_probe.py"
REPO_ROOT = Path(__file__).resolve().parents[1]
DATA_WORK = REPO_ROOT / "data" / "work"
DEFAULT_OUT = DATA_WORK / "por-target-mask-probe"
DEFAULT_DUMP = DATA_WORK / "por-wheel-live-capture" / "ram-000000-100000.bin"
FAR_CALL = ogm.FAR_CALL
WINDOW = ogm.WINDOW
PINS = ogm.PINS
REFUSAL = ogm.Refusal

# Broad-mask guards. Each masked operand hides 2 bytes; the budget caps the total masked bytes
# at 8 of 32 (a quarter of the window). The anchor is the longest contiguous unmasked run and
# must be long enough to be a real byte sequence, and must carry enough distinct byte values
# that padding or a repeated fill cannot match many places by chance.
MAX_MASKED_OPERANDS = 4
MIN_ANCHOR = 8
MIN_DISTINCT = 8

CLAIMS = {
    "masked_window_hypothesis": "tested on the retail dump; diagnostic only, not a result",
    "exact_match": "not claimed: these windows have no exact pinned match by definition",
    "memory_present": "not_established by this tool (a masked candidate is not an exact copy)",
    "executed": "not_established",
    "called": "not_established",
    "origin": "not_established",
    "goldbox_used": False,
}
NOT_ESTABLISHED = [
    "that the segment-word mask is the right model of the loader's rewrite (it is an assumption)",
    "that a masked candidate is the code that was loaded, or the file a routine came from",
    "that any target routine was executed, was reached by control flow, or was called",
    "that the dump is an atomic snapshot (caller metadata is not used here)",
    "what any target routine does, and any PoR meaning of the group, its callees, or the wheel",
    "the answer table, the input comparison, or the prompt state of any screen",
]


def operand_spans(window: bytes) -> tuple[list[int], list[int]]:
    """Greedy left-to-right scan. A 9A at i with i+4 inside the window is a far-call opcode:
    its segment word (i+3, i+4) is masked, and the scan resumes at i+5 so the 2-byte offset word
    is not read as an opcode. A 9A whose segment word would fall past the window is a tail opcode:
    reported, not masked."""
    n = len(window)
    ops, tail = [], []
    i = 0
    while i < n:
        if window[i] == FAR_CALL:
            if i + 4 < n:
                ops.append(i)
                i += 5
                continue
            tail.append(i)
        i += 1
    return ops, tail


def classify_masked_window(window: bytes, files: dict[str, bytes]) -> dict:
    """Masked search of one 32-byte window across the pinned files. Pure function, no I/O."""
    n = len(window)
    ops, tail = operand_spans(window)
    out: dict = {
        "masked_operands": ["0x%X" % i for i in ops],
        "masked_operand_count": len(ops),
        "tail_0x9a": ["0x%X" % i for i in tail],
    }
    if len(ops) > MAX_MASKED_OPERANDS:
        out.update({"status": "refused-broad-mask", "reason":
                    "%d masked operands exceed the budget of %d" % (len(ops), MAX_MASKED_OPERANDS),
                    "masked_bytes": 2 * len(ops), "unmasked_bytes": n - 2 * len(ops),
                    "anchor_offset": None, "anchor_length": 0, "hits": {}, "hit_count": 0,
                    "candidates": []})
        return out
    masked = set()
    for i in ops:
        masked.update((i + 3, i + 4))
    keep = [i for i in range(n) if i not in masked]
    # Longest contiguous run of unmasked positions (the exact anchor).
    best_s, best_l, s = 0, 0, None
    for i in range(n + 1):
        ok = i < n and i not in masked
        if ok and s is None:
            s = i
        if (not ok) and s is not None:
            if i - s > best_l:
                best_s, best_l = s, i - s
            s = None
    distinct = len({window[i] for i in keep})
    out.update({"masked_bytes": len(masked), "unmasked_bytes": len(keep),
                "anchor_offset": "0x%X" % best_s, "anchor_length": best_l,
                "distinct_unmasked_values": distinct})
    if best_l < MIN_ANCHOR:
        out.update({"status": "not-evaluable", "reason":
                    "longest unmasked run %d is below %d" % (best_l, MIN_ANCHOR),
                    "hits": {}, "hit_count": 0, "candidates": []})
        return out
    if distinct < MIN_DISTINCT:
        out.update({"status": "not-evaluable", "reason":
                    "unmasked bytes carry %d distinct values (below %d)" % (distinct, MIN_DISTINCT),
                    "hits": {}, "hit_count": 0, "candidates": []})
        return out
    anchor = window[best_s:best_s + best_l]
    hits: dict[str, list[str]] = {}
    candidates = []
    for name, data in files.items():
        starts = set()
        pos = data.find(anchor)
        while pos != -1:
            start = pos - best_s
            if start >= 0 and start + n <= len(data):
                starts.add(start)
            pos = data.find(anchor, pos + 1)
        for start in sorted(starts):
            if not all(data[start + i] == window[i] for i in keep):
                continue
            seg_words = []
            all_differ = True
            for i in ops:
                live_seg = window[i + 3] | (window[i + 4] << 8)
                file_seg = data[start + i + 3] | (data[start + i + 4] << 8)
                seg_words.append({"operand": "0x%X" % i, "live_seg": "0x%04X" % live_seg,
                                  "file_seg": "0x%04X" % file_seg,
                                  "delta": "0x%04X" % ((live_seg - file_seg) & 0xFFFF)})
                if live_seg == file_seg:
                    all_differ = False
            hits.setdefault(name, []).append("0x%X" % start)
            candidates.append({"file": name, "offset": "0x%X" % start,
                               "masked_seg_words": seg_words,
                               "all_masked_words_differ": all_differ})
    total = sum(len(v) for v in hits.values())
    if total == 0:
        status = "masked-absent"
    elif total > 1:
        status = "masked-ambiguous"
    else:
        status = "masked-unique-" + next(k for k, v in hits.items() if v)
    out.update({"status": status, "hits": hits, "hit_count": total, "candidates": candidates})
    return out


def evaluate(ovr: bytes, exe: bytes, dump_data: bytes, dump_base: int, descriptor_off: int, *,
             dump_name: str = "", pins: dict = PINS) -> dict:
    """Run the overlay-group probe (unchanged), then the masked test for each absent target."""
    doc = ogm.analyze(ovr, exe, dump_data, dump_base, descriptor_off, dump_name=dump_name,
                      pins=pins)
    dump = ogm.Dump(dump_data, dump_base)
    files = {"GAME.OVR": ovr, "START.EXE": exe}
    rel = doc["relocation"]
    group_delta = rel["seg_deltas"][0] if rel["uniform_delta"] else None
    absent = [r for r in doc["far_call_sites"] if r["window"]["status"] == "absent"]
    other = len(doc["far_call_sites"]) - len(absent)
    by_target: dict[str, dict] = {}
    for r in absent:
        entry = by_target.setdefault(r["target"], {"target_linear": r["target_linear"], "sites": []})
        entry["sites"].append(r["site_group_offset"])
    targets = []
    for tgt, info in by_target.items():
        window = dump.read(int(info["target_linear"], 16), WINDOW)
        res = classify_masked_window(window, files)
        off_v = int(tgt.split(":")[1], 16)
        if res["status"].startswith("masked-unique-"):
            cand = res["candidates"][0]
            disp = int(cand["offset"], 16) - off_v
            res["displacement"] = ("0x%X" % disp) if disp >= 0 else ("-0x%X" % -disp)
        res["masked_deltas_equal_group_delta"] = (
            None if group_delta is None or not res["candidates"] else
            all(w["delta"] == group_delta for c in res["candidates"] for w in c["masked_seg_words"]))
        targets.append({"target": tgt, "target_linear": info["target_linear"],
                        "sites": info["sites"], "site_count": len(info["sites"]),
                        "window_live_hex": window.hex(" "), "result": res})
    per_seg: dict[str, dict] = {}
    for t in targets:
        res = t["result"]
        if not res.get("status", "").startswith("masked-unique-"):
            continue
        seg = t["target"].split(":")[0]
        e = per_seg.setdefault(seg, {"targets": [], "displacements": set(), "files": set()})
        e["targets"].append(t["target"])
        e["displacements"].add(res["displacement"])
        e["files"].add(res["status"].replace("masked-unique-", ""))
    segments = {seg: {"targets": e["targets"], "files": sorted(e["files"]),
                      "displacements": sorted(e["displacements"]),
                      "uniform": len(e["displacements"]) == 1}
                for seg, e in sorted(per_seg.items())}
    counts: dict[str, int] = {}
    for t in targets:
        counts[t["result"]["status"]] = counts.get(t["result"]["status"], 0) + 1
    all_unique = bool(targets) and all(t["result"]["status"].startswith("masked-unique-")
                                       for t in targets)
    return {
        "schema": SCHEMA, "schema_version": SCHEMA_VERSION, "tool": TOOL,
        "status_scope": STATUS_SCOPE, "playable": False,
        # This status records uniqueness only. Per-segment displacement checks are
        # deliberately diagnostics and can fail (as they do for segment 20FF).
        "status": "masked-candidates-unique" if all_unique else "diagnostic",
        "inputs": {
            "GAME.OVR": {"size": len(ovr), "sha256": ogm.sha256(ovr), "pinned": True},
            "START.EXE": {"size": len(exe), "sha256": ogm.sha256(exe), "pinned": True},
            "dump": {"name": dump_name, "size": len(dump_data), "sha256": ogm.sha256(dump_data),
                     "base": "0x%X" % dump_base, "end": "0x%X" % dump.end},
        },
        "source_probe": {"tool": "tools/por_overlay_group_map.py", "imported_unchanged": True,
                         "group_base_linear": doc["group"]["base_linear"],
                         "far_call_sites": len(doc["far_call_sites"]),
                         "exact_absent_sites": len(absent), "other_sites": other,
                         "distinct_absent_targets": len(by_target)},
        "guards": {"max_masked_operands": MAX_MASKED_OPERANDS, "min_anchor": MIN_ANCHOR,
                   "min_distinct_unmasked": MIN_DISTINCT,
                   "mask": "bytes i+3,i+4 after each 9A opcode at window index i (i+4 in window)"},
        "targets": targets,
        "counts": counts,
        "segment_displacements": segments,
        "checks": {
            "absent_sites_found": bool(absent),
            "all_absent_targets_masked_unique": all_unique,
        },
        "claims": dict(CLAIMS),
        "not_established": list(NOT_ESTABLISHED),
    }


def probe(install: Optional[Path], dump_path: Path, *, descriptor_off: int, out: Path,
          dump_base: Optional[int]) -> tuple[dict, int]:
    folder = ogm.find_install(install)
    try:
        out_dir = validate_output_dir(folder, out)
    except PorSourceError as exc:
        raise REFUSAL(str(exc))
    if DATA_WORK.resolve() not in out_dir.parents:
        raise REFUSAL("output must be a folder under data/work; got %s" % out_dir)
    if not dump_path.is_file():
        raise REFUSAL("dump not found: %s" % dump_path)
    ovr = (folder / "GAME.OVR").read_bytes()
    exe = (folder / "START.EXE").read_bytes()
    dump_bytes = dump_path.read_bytes()
    base = ogm.resolve_dump_base(dump_path.name, len(dump_bytes), dump_base)
    doc = evaluate(ovr, exe, dump_bytes, base, descriptor_off, dump_name=dump_path.name)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "por_target_mask_probe.json").write_text(json.dumps(doc, indent=2) + "\n",
                                                        encoding="utf-8")
    return doc, (0 if doc["status"] == "masked-candidates-unique" else 1)


def _int(text: str) -> int:
    return int(text, 16)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(description="Masked-operand target test (read-only diagnostic).")
    ap.add_argument("--install", type=Path, default=None,
                    help="PoR install folder (or POOLRAD inside it); default $%s" % ogm.INSTALL_ENV)
    ap.add_argument("--dump", type=Path, default=DEFAULT_DUMP, help="raw dump, named ram-LO-HI.bin")
    ap.add_argument("--dump-base", type=_int, default=None, help="hex base if not in the name")
    ap.add_argument("--descriptor", type=_int, default=ogm.DEFAULT_DESCRIPTOR,
                    help="START.EXE offset of the group header (hex; default 0x39E)")
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT, help="output folder under data/work")
    args = ap.parse_args(argv)
    try:
        doc, code = probe(args.install, args.dump, descriptor_off=args.descriptor, out=args.out,
                          dump_base=args.dump_base)
    except REFUSAL as exc:
        print("REFUSED: %s" % exc, file=sys.stderr)
        return 2
    print("status=%s targets=%d counts=%s" % (doc["status"], len(doc["targets"]), doc["counts"]))
    return code


if __name__ == "__main__":
    sys.exit(main())
