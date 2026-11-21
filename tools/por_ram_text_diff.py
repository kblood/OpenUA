#!/usr/bin/env python3
"""Pool of Radiance RAM text diff: observation only, hypothesis check.

Status: OBSERVATION-ONLY. ``playable: false``, ``accepted: false``. This tool
does not verify the text codec and does not map anything to a FRUA message.
It asks one narrow question: does any NEW printable run in guest RAM (a dump
taken after an event fired, compared with one taken before) equal a candidate
decode of the ECL inline-string payloads of one block?

Inputs (read only, never written):
  * ``--before`` / ``--after``: two guest RAM dumps, 1 MiB each (1048576 bytes)
    unless ``--allow-size``.
  * ``--install``: the Pool of Radiance install folder (``ECL<area>.DAX`` here
    or in its POOLRAD subfolder). Read through ``tools/por_ecl_strings.py``
    (``census_archive``), which is the census's own walk.
  * ``--area N`` (1..8) and ``--block B`` (a block id; a repeated id is refused).

Steps
  1. Printable runs: maximal runs of 0x20..0x7E (optionally also 0x0D/0x0A) of
     length >= ``--min-len`` in each dump.
  2. Changed runs: a run in AFTER that differs from BEFORE at the same offset.
     Each one is tagged ``moved_from`` when its exact bytes occur in BEFORE at
     another offset (old text that shifted), else it is fresh content. Both
     groups are reported separately and both are matched. Unchanged runs are
     counted and skipped.
  3. Payloads: every 0x80 inline-string payload of the block, from the census
     walk. Two candidate decodes per payload (labelled):
       * ``6bit-zero-skip``      : PoR codec; value 0 is skipped (the retail rule,
                                   via ``por_ecl_text_diagnostic.decode_payload``).
       * ``6bit-stop-at-zero``   : the same values, read up to the first zero.
     Title-case forms of the uppercase decode compare equal to it under case
     folding, so the case-insensitive pass covers them; no separate variant.
  4. Matching: a changed run matches a decode when one contains the other and
     the shorter of the two is at least ``--min-overlap`` (default 8) characters.
     Exact (case-sensitive) matches come first. Case-insensitive matches (both
     sides casefolded) are reported separately as weaker.

Verdict (top line): ``exact-match-found`` / ``case-insensitive-only`` / ``none``.
Every verdict is a HYPOTHESIS CHECK. The codec is not verified until at least 20
distinct strings match byte for byte across different cells. One dump pair shows
at most one event's text, so this run can never meet that bar on its own.

Output (deterministic: sorted keys, no timestamps, no absolute paths, file names
and SHA-256 only):
  * ``--out-json``: schema ``openua.por-ram-text-diff``. Holds the full RAM run
    text and the full decoded candidates, because it is the only place they go.
  * ``--out-md``: counts, verdict and tables. Every plaintext string is cut to
    120 characters here, and no payload bytes appear.
Both outputs hold copyrighted game text. Keep them under ``data/`` (git-ignored).

Refusals (exit 2, named message, nothing written): missing dump or install,
dumps of unexpected size (unless ``--allow-size``) or of different sizes, an area
or block id out of range, a missing, undecodable or ambiguous block, and an
output folder inside the install or outside ``data/`` when inside the repository.

Usage
  python3 tools/por_ram_text_diff.py --before BEFORE.bin --after AFTER.bin \\
      --install "G:/Games/Pool of Radiance/POOLRAD" --area 2 --block 20 \\
      --out-json data/work/por-ram-text-diff/run1/por_ram_text_diff.json \\
      --out-md data/work/por-ram-text-diff/run1/por_ram_text_diff.md

Exit codes: 0 outputs written (or verdict printed); 2 named refusal.
"""
from __future__ import annotations

import argparse
import hashlib
import itertools
import json
import re
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as pe  # noqa: E402
import por_ecl_strings as ps  # noqa: E402
import por_ecl_text_diagnostic as diag  # noqa: E402
from por_convert import PorSourceError, validate_output_dir  # noqa: E402
from por_map import PorMapError  # noqa: E402
from por_walls import resolve_archive  # noqa: E402

SCHEMA = "openua.por-ram-text-diff"
SCHEMA_VERSION = 1
STATUS = "observation-only"
TOOL = "tools/por_ram_text_diff.py"
DUMP_SIZE = 1048576
AREAS = tuple(range(1, 9))
BLOCK_ID_MAX = 255
DEFAULT_MIN_LEN = 8
DEFAULT_MIN_OVERLAP = 8
MD_TEXT_CAP = 120
DISTINCT_THRESHOLD = 20
ARCHIVE_STEM = "ECL"
FRAMING_ORDER = ("conservative", "spec-menus")

VERDICT_EXACT = "exact-match-found"
VERDICT_CI = "case-insensitive-only"
VERDICT_NONE = "none"
KIND_EXACT = "exact"
KIND_CI = "case-insensitive"
VARIANTS = ("6bit-zero-skip", "6bit-stop-at-zero")

UNRESOLVED = {
    "codec-unverified": (
        "the 6-bit codec is a hypothesis for this check; an exact match is one "
        "byte-for-byte equality, not a verified codec (needs >= 20 distinct strings "
        "across different cells)"),
    "runtime-binding-unshown": (
        "nothing shows that a changed run is the text the game displays for that event"),
    "payload-reach-unshown": (
        "the census lists every 0x80 payload the static walk reaches; whether the game "
        "reaches and decodes them at run time is not shown"),
}

NOT_CLAIMED = [
    "no codec is verified and no decoded string is accepted as Pool of Radiance text",
    "no changed run is mapped to a message, event, or STRG resource",
    "a match does not show which payload produced the run; it shows equal bytes",
    "a 'none' verdict does not show that the block holds no displayed text",
    "no playable module, conversion, or route is produced",
]


class RamDiffError(Exception):
    """A named refusal: bad input, bad arguments, or unsafe output location."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _cap(text: str) -> str:
    return text[:MD_TEXT_CAP]


def _md_cell(text: str) -> str:
    text = _cap(text).replace("|", "\\|").replace("`", "'")
    return text if text else "(empty)"


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------

def load_dump(path: Path, label: str, allow_size: bool) -> bytes:
    if not path.is_file():
        raise RamDiffError("%s dump not found: %s" % (label, path.name))
    data = path.read_bytes()
    if not allow_size and len(data) != DUMP_SIZE:
        raise RamDiffError("%s dump %s is %d bytes; expected %d (use --allow-size)"
                           % (label, path.name, len(data), DUMP_SIZE))
    if not data:
        raise RamDiffError("%s dump %s is empty" % (label, path.name))
    return data


def find_runs(data: bytes, min_len: int, include_newlines: bool) -> list[tuple[int, bytes]]:
    """Maximal runs of printable ASCII (0x20..0x7E, optionally CR and LF) of at least
    ``min_len`` bytes. Returns (offset, bytes) in offset order."""
    body = b"\\x20-\\x7e\\x0d\\x0a" if include_newlines else b"\\x20-\\x7e"
    pat = re.compile(b"[" + body + b"]{%d,}" % min_len)
    return [(m.start(), m.group(0)) for m in pat.finditer(data)]


def classify_changes(before: bytes, after: bytes, min_len: int,
                     include_newlines: bool) -> dict:
    """Split the AFTER runs into unchanged, and changed (differ at their offset).
    A changed run is tagged with ``moved_from`` when its bytes occur in BEFORE at
    another offset; otherwise its content is fresh."""
    after_runs = find_runs(after, min_len, include_newlines)
    unchanged = 0
    changed: list[dict] = []
    for off, s in after_runs:
        if before[off:off + len(s)] == s:
            unchanged += 1
            continue
        at = before.find(s)
        changed.append({
            "offset": off,
            "length": len(s),
            "text": s.decode("ascii"),
            "moved_from": at if at >= 0 else None,
            "matches": [],
        })
    return {
        "before_runs": len(find_runs(before, min_len, include_newlines)),
        "after_runs": len(after_runs),
        "unchanged_runs": unchanged,
        "changed": changed,
    }


# --------------------------------------------------------------------------
# Payloads (the census walk, reused) and candidate decodes
# --------------------------------------------------------------------------

def candidates(payload: bytes) -> dict[str, str]:
    """The two labelled decodes of one payload. The zero-skip text comes from the
    diagnostic tool; the stop-at-zero text is built from the same MSB-first values."""
    vals = pe.por_6bit_values(payload)
    zero_skip = diag.decode_payload(payload)["text"]
    cross = "".join(chr(pe.por_char(v)) for v in vals if v != 0)
    if zero_skip != cross:
        raise RamDiffError("internal: zero-skip decodes disagree (diagnostic vs por_ecl)")
    stop = "".join(chr(pe.por_char(v)) for v in itertools.takewhile(lambda v: v != 0, vals))
    return {"6bit-zero-skip": zero_skip, "6bit-stop-at-zero": stop}


def block_payloads(install: Path, area: int, block_id: int) -> tuple[dict, list[dict]]:
    """Return (archive and block provenance, payload records) for one block.
    Uses the census walk unchanged (por_ecl_strings.census_archive), reads only."""
    name = "%s%d.DAX" % (ARCHIVE_STEM, area)
    path = resolve_archive(install, ARCHIVE_STEM, area)
    if path is None:
        raise RamDiffError("%s not found in the install or its POOLRAD folder" % name)
    rec, frames, _skipped, _diags = ps.census_archive(path, name)
    if rec["container"] != "ok":
        raise RamDiffError("%s container error: %s" % (name, rec.get("container_error", "?")))
    matches = [b for b in rec["blocks"] if b["block_id"] == block_id]
    if not matches:
        raise RamDiffError("%s has no TOC entry with block id %d" % (name, block_id))
    if len(matches) > 1:
        raise RamDiffError("block id %d is repeated in %s (TOC indices %s); refusing to choose"
                           % (block_id, name, ", ".join(str(b["toc_index"]) for b in matches)))
    blk = matches[0]
    if blk.get("status") != "ok":
        raise RamDiffError("block %d in %s did not decode (status %s)"
                           % (block_id, name, blk.get("status")))
    mine = [f for f in frames if f["toc_index"] == blk["toc_index"]]
    mine.sort(key=lambda f: (f["operand_offset"], FRAMING_ORDER.index(f["framing"])))
    by_offset: dict[int, dict] = {}
    for f in mine:
        if f["operand_offset"] in by_offset:
            by_offset[f["operand_offset"]]["framings"].append(f["framing"])
            continue
        payload = bytes.fromhex(f["payload_hex"])
        if _sha(payload) != f["payload_sha256"] or len(payload) != f["declared_length"]:
            raise RamDiffError("internal: census frame at 0x%04X fails its own checks"
                               % f["operand_offset"])
        by_offset[f["operand_offset"]] = {
            "operand_offset": f["operand_offset"],
            "declared_length": f["declared_length"],
            "payload_sha256": f["payload_sha256"],
            "framings": [f["framing"]],
            "framing_status": f["framing_status"],
            "instruction_complete": f["instruction_complete"],
            "candidates": candidates(payload),
        }
    payloads = []
    for i, off in enumerate(sorted(by_offset)):
        rec_p = dict(by_offset[off], index=i)
        payloads.append(rec_p)
    provenance = {
        "archive": name,
        "file_bytes": rec["file_bytes"],
        "file_sha256": rec["file_sha256"],
        "toc_index": blk["toc_index"],
        "block_id": block_id,
        "decoded_sha256": blk.get("decoded_sha256"),
        "walks_complete": {fr: blk["walks"][fr]["complete"] for fr in FRAMING_ORDER},
        "string_frames_census": len(mine),
    }
    return provenance, payloads


# --------------------------------------------------------------------------
# Matching
# --------------------------------------------------------------------------

def contained_overlap(a: str, b: str, min_overlap: int) -> int:
    """Length of the shorter string when one contains the other and it is at least
    ``min_overlap`` long; otherwise 0."""
    short, long_ = (a, b) if len(a) <= len(b) else (b, a)
    if len(short) >= min_overlap and short in long_:
        return len(short)
    return 0


def distinct_decodes(p: dict) -> list[tuple[str, str]]:
    """(variant, text) pairs of one payload, non-empty, with identical decodes
    collapsed onto the first label (stop-at-zero equals zero-skip when no zero
    value is present, and that is one decode, not two)."""
    out: list[tuple[str, str]] = []
    seen: set[str] = set()
    for variant in VARIANTS:
        text = p["candidates"][variant]
        if not text or text in seen:
            continue
        seen.add(text)
        out.append((variant, text))
    return out


def match_changes(changed: list[dict], payloads: list[dict], min_overlap: int) -> None:
    for run in changed:
        exact_keys: set[int] = set()
        hits: list[dict] = []
        for p in payloads:
            for variant, text in distinct_decodes(p):
                ov = contained_overlap(run["text"], text, min_overlap)
                if ov:
                    exact_keys.add(p["index"])
                    hits.append(_hit(p, variant, text, KIND_EXACT, ov))
        for p in payloads:
            if p["index"] in exact_keys:
                continue
            for variant, text in distinct_decodes(p):
                ov = contained_overlap(run["text"].casefold(), text.casefold(), min_overlap)
                if ov:
                    hits.append(_hit(p, variant, text, KIND_CI, ov))
        hits.sort(key=lambda h: (h["kind"] != KIND_EXACT, h["payload_index"], h["variant"]))
        run["matches"] = hits


def _hit(p: dict, variant: str, text: str, kind: str, overlap: int) -> dict:
    return {
        "kind": kind,
        "weaker": kind != KIND_EXACT,
        "payload_index": p["index"],
        "payload_operand_offset": p["operand_offset"],
        "payload_declared_length": p["declared_length"],
        "variant": variant,
        "decoded_text": text,
        "overlap": overlap,
    }


def verdict_of(changed: list[dict]) -> dict:
    exact = [h for r in changed for h in r["matches"] if h["kind"] == KIND_EXACT]
    ci = [h for r in changed for h in r["matches"] if h["kind"] == KIND_CI]
    if exact:
        result = VERDICT_EXACT
    elif ci:
        result = VERDICT_CI
    else:
        result = VERDICT_NONE
    distinct_payloads = {h["payload_index"] for h in exact}
    distinct_strings = {h["decoded_text"] for h in exact}
    return {
        "result": result,
        "codec_status": "hypothesis",
        "exact_hits": len(exact),
        "case_insensitive_hits": len(ci),
        "distinct_exact_payloads": len(distinct_payloads),
        "distinct_exact_strings": len(distinct_strings),
        "threshold": DISTINCT_THRESHOLD,
        "threshold_met": len(distinct_strings) >= DISTINCT_THRESHOLD,
        "note": ("Hypothesis check, not a verified codec. Codec verified only after at least "
                 "%d distinct strings match byte for byte across different cells; one dump "
                 "pair shows at most one event's text." % DISTINCT_THRESHOLD),
    }


# --------------------------------------------------------------------------
# Document and report
# --------------------------------------------------------------------------

def build_doc(inputs: dict, provenance: dict, cls: dict, payloads: list[dict],
              verdict: dict) -> dict:
    changed = cls["changed"]
    fresh = [r for r in changed if r["moved_from"] is None]
    moved = [r for r in changed if r["moved_from"] is not None]
    matched_runs = [r for r in changed if r["matches"]]
    return {
        "schema": SCHEMA,
        "version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "accepted": False,
        "tool": TOOL,
        "copyright_note": "outputs hold copyrighted game text; keep them under data/",
        "verdict": verdict,
        "inputs": inputs,
        "archive": provenance,
        "summary": {
            "before_runs": cls["before_runs"],
            "after_runs": cls["after_runs"],
            "unchanged_runs": cls["unchanged_runs"],
            "changed_runs": len(changed),
            "changed_fresh_content": len(fresh),
            "changed_moved_content": len(moved),
            "runs_with_any_match": len(matched_runs),
            "runs_without_match": len(changed) - len(matched_runs),
            "payloads": len(payloads),
            "payloads_zero_length": sum(1 for p in payloads if p["declared_length"] == 0),
        },
        "new_runs": fresh,
        "moved_runs": moved,
        "payloads": payloads,
        "unresolved": [{"code": k, "message": v} for k, v in sorted(UNRESOLVED.items())],
        "not_claimed": list(NOT_CLAIMED),
    }


def render_report(doc: dict) -> str:
    v = doc["verdict"]
    s = doc["summary"]
    inp = doc["inputs"]
    arc = doc["archive"]
    lines = [
        "# Pool of Radiance RAM text diff (observation only)",
        "",
        "**Status: observation-only. `playable: false`, `accepted: false`.** A hypothesis "
        "check of the 6-bit codec, not a verified codec. Outputs hold copyrighted game "
        "text; this report shows at most %d characters of any string." % MD_TEXT_CAP,
        "",
        "**Verdict: `%s`** (hypothesis check; %d exact hits, %d case-insensitive hits; "
        "%d distinct exact strings, threshold %d, met: %s)"
        % (v["result"], v["exact_hits"], v["case_insensitive_hits"],
           v["distinct_exact_strings"], v["threshold"], "yes" if v["threshold_met"] else "no"),
        "",
        v["note"],
        "",
        "## Inputs",
        "",
        "| Input | File | Bytes | SHA-256 |",
        "|---|---|---|---|",
        "| before | %s | %d | `%s` |" % (inp["before"]["file"], inp["before"]["bytes"],
                                       inp["before"]["sha256"]),
        "| after | %s | %d | `%s` |" % (inp["after"]["file"], inp["after"]["bytes"],
                                       inp["after"]["sha256"]),
        "| archive | %s | %d | `%s` |" % (arc["archive"], arc["file_bytes"], arc["file_sha256"]),
        "",
        "Area %d, block id %d (TOC index %d). Walks complete: conservative %s, spec-menus %s."
        % (inp["area"], arc["block_id"], arc["toc_index"],
           "yes" if arc["walks_complete"]["conservative"] else "no",
           "yes" if arc["walks_complete"]["spec-menus"] else "no"),
        "",
        "## Counts",
        "",
        "| Quantity | Value |",
        "|---|---:|",
    ]
    for label, key in (
        ("printable runs, before", "before_runs"),
        ("printable runs, after", "after_runs"),
        ("unchanged runs (same bytes at same offset)", "unchanged_runs"),
        ("changed runs (differ at their offset)", "changed_runs"),
        ("  of which fresh content (absent from before)", "changed_fresh_content"),
        ("  of which moved (same bytes in before, other offset)", "changed_moved_content"),
        ("changed runs with at least one match", "runs_with_any_match"),
        ("changed runs with no match", "runs_without_match"),
        ("0x80 payloads in the block (census walk)", "payloads"),
    ):
        lines.append("| %s | %d |" % (label, s[key]))
    lines += ["", "## Changed runs with fresh content", ""]
    lines += _runs_table(doc["new_runs"])
    lines += ["", "## Changed runs that moved", ""]
    lines += _runs_table(doc["moved_runs"], moved=True)
    lines += ["", "## Payloads (zero-skip decode, capped)", "",
              "| Index | Operand offset | Declared | Framing status | Decoded (zero-skip) |",
              "|---:|---:|---:|---|---|"]
    for p in doc["payloads"]:
        zs = p["candidates"]["6bit-zero-skip"]
        lines.append("| %d | 0x%04X | %d | %s | %s |" % (
            p["index"], p["operand_offset"], p["declared_length"], p["framing_status"],
            _md_cell(zs) if zs else "(empty)"))
    lines += ["", "## Candidate variants", "",
              "- `6bit-zero-skip`: PoR codec, zero values skipped (retail rule).",
              "- `6bit-stop-at-zero`: same values, read up to the first zero.",
              "- Case-insensitive matches compare both sides casefolded; a title-case "
              "decode compares equal under that fold, so it needs no separate variant.",
              "", "## Unresolved", ""]
    for u in doc["unresolved"]:
        lines.append("- `%s`: %s" % (u["code"], u["message"]))
    lines += ["", "## Not claimed", ""]
    for item in doc["not_claimed"]:
        lines.append("- " + item)
    lines.append("")
    return "\n".join(lines)


def _runs_table(runs: list[dict], moved: bool = False) -> list[str]:
    head = ["| Offset | Length | Matches | Best match | Run text (capped) |",
            "|---:|---:|---:|---|---|"]
    if moved:
        head = ["| Offset | Before offset | Length | Matches | Best match | Run text (capped) |",
                "|---:|---:|---:|---|---|---|"]
    if not runs:
        return ["None."]
    out = list(head)
    for r in runs:
        best = r["matches"][0] if r["matches"] else None
        best_s = ("none" if best is None else "%s, payload %d, %s, overlap %d" % (
            best["kind"], best["payload_index"], best["variant"], best["overlap"]))
        text = _md_cell(r["text"])
        if len(r["text"]) > MD_TEXT_CAP:
            text += " (%d chars; %d shown)" % (len(r["text"]), MD_TEXT_CAP)
        if moved:
            out.append("| 0x%05X | 0x%05X | %d | %d | %s | %s |" % (
                r["offset"], r["moved_from"], r["length"], len(r["matches"]), best_s, text))
        else:
            out.append("| 0x%05X | %d | %d | %s | %s |" % (
                r["offset"], r["length"], len(r["matches"]), best_s, text))
    return out


# --------------------------------------------------------------------------
# Output and run
# --------------------------------------------------------------------------

def check_out(path: Optional[Path], install: Path, inputs: list[Path]) -> None:
    if path is None:
        return
    dst = path.resolve()
    if any(dst == p.resolve() for p in inputs):
        raise RamDiffError("output path would overwrite an input dump")
    if dst.exists() and dst.is_dir():
        raise RamDiffError("output path is a folder: %s" % path.name)
    validate_output_dir(install, dst.parent)


def write_outputs(doc: dict, out_json: Optional[Path], out_md: Optional[Path]) -> None:
    if out_json is not None:
        out_json.parent.mkdir(parents=True, exist_ok=True)
        out_json.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n",
                            encoding="utf-8", newline="\n")
    if out_md is not None:
        out_md.parent.mkdir(parents=True, exist_ok=True)
        out_md.write_text(render_report(doc), encoding="utf-8", newline="\n")


def run(args: argparse.Namespace) -> dict:
    if args.area not in AREAS:
        raise RamDiffError("--area must be 1..8 (got %d)" % args.area)
    if not 0 <= args.block <= BLOCK_ID_MAX:
        raise RamDiffError("--block must be a block id 0..255 (got %d)" % args.block)
    if args.min_len < 1 or args.min_overlap < 1:
        raise RamDiffError("--min-len and --min-overlap must be at least 1")
    install = Path(args.install)
    if not install.is_dir():
        raise RamDiffError("install folder not found")
    before_p, after_p = Path(args.before), Path(args.after)
    out_json = Path(args.out_json) if args.out_json else None
    out_md = Path(args.out_md) if args.out_md else None
    check_out(out_json, install, [before_p, after_p])
    check_out(out_md, install, [before_p, after_p])

    before = load_dump(before_p, "before", args.allow_size)
    after = load_dump(after_p, "after", args.allow_size)
    if len(before) != len(after):
        raise RamDiffError("dumps differ in size (%d and %d bytes)" % (len(before), len(after)))

    provenance, payloads = block_payloads(install, args.area, args.block)
    cls = classify_changes(before, after, args.min_len, args.include_newlines)
    match_changes(cls["changed"], payloads, args.min_overlap)
    verdict = verdict_of(cls["changed"])
    inputs = {
        "before": {"file": before_p.name, "bytes": len(before), "sha256": _sha(before)},
        "after": {"file": after_p.name, "bytes": len(after), "sha256": _sha(after)},
        "area": args.area,
        "block_id": args.block,
        "min_len": args.min_len,
        "min_overlap": args.min_overlap,
        "include_newlines": bool(args.include_newlines),
        "allow_size": bool(args.allow_size),
        "dump_size_expected": DUMP_SIZE,
    }
    doc = build_doc(inputs, provenance, cls, payloads, verdict)
    write_outputs(doc, out_json, out_md)
    return doc


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Pool of Radiance RAM text diff: find NEW printable runs between two guest "
                    "RAM dumps and test them against the candidate decodes of one ECL block "
                    "(observation only; hypothesis check).")
    ap.add_argument("--before", required=True, help="RAM dump before the event (1 MiB)")
    ap.add_argument("--after", required=True, help="RAM dump after the event (1 MiB)")
    ap.add_argument("--install", required=True,
                    help="PoR install folder (ECL<n>.DAX here or in POOLRAD); read only")
    ap.add_argument("--area", required=True, type=int, help="ECL archive number, 1..8")
    ap.add_argument("--block", required=True, type=int, help="ECL block id (TOC id), 0..255")
    ap.add_argument("--min-len", type=int, default=DEFAULT_MIN_LEN,
                    help="minimum printable run length (default %d)" % DEFAULT_MIN_LEN)
    ap.add_argument("--min-overlap", type=int, default=DEFAULT_MIN_OVERLAP,
                    help="minimum contained overlap for a match (default %d)" % DEFAULT_MIN_OVERLAP)
    ap.add_argument("--include-newlines", action="store_true",
                    help="treat 0x0D and 0x0A as printable inside runs")
    ap.add_argument("--allow-size", action="store_true",
                    help="accept dumps whose size is not 1048576 bytes")
    ap.add_argument("--out-json", help="JSON output (full strings; keep under data/)")
    ap.add_argument("--out-md", help="markdown output (strings capped at 120 characters)")
    args = ap.parse_args(argv)
    try:
        doc = run(args)
    except (RamDiffError, PorSourceError, PorMapError, pe.EclError, ps.StringCensusError,
            OSError) as exc:
        print("por_ram_text_diff: refused: %s" % exc, file=sys.stderr)
        return 2
    s = doc["summary"]
    print("verdict %s (hypothesis check): changed runs %d (fresh %d, moved %d), "
          "exact hits %d, case-insensitive hits %d, payloads %d"
          % (doc["verdict"]["result"], s["changed_runs"], s["changed_fresh_content"],
             s["changed_moved_content"], doc["verdict"]["exact_hits"],
             doc["verdict"]["case_insensitive_hits"], s["payloads"]))
    if args.out_json:
        print("wrote %s" % args.out_json)
    if args.out_md:
        print("wrote %s" % args.out_md)
    return 0


if __name__ == "__main__":
    sys.exit(main())
