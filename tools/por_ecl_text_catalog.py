#!/usr/bin/env python3
"""Pool of Radiance inline-string catalogue: every 0x80 payload, decoded and classified.

Status: CATALOGUE-ONLY. ``playable: false``, ``accepted: false``. The 6-bit codec is
the diagnostic one (``tools/por_ecl_text_diagnostic.py``, not verified as the game's
text). Nothing here maps a payload to a screen, message, event or STRG resource. The
catalogue exists so a later step can pick on-screen events whose text can be matched
byte for byte. Read-only on the install; outputs go under a ``data`` folder only.

Inputs (read only, never written)
  * ``--install``: the Pool of Radiance folder (``ECL<n>.DAX`` here or in POOLRAD).
    Walked through ``tools/por_ecl_strings.py`` (``census_archive``), the census's
    own walk, and decoded through ``decode_payload`` in the diagnostic tool.

Walk
  For every TOC entry of ECL1..ECL8.DAX (duplicate block ids are kept as separate
  entries, never merged). Payloads of one block are the union of the string frames of
  the ``conservative`` and ``spec-menus`` walks, deduplicated by operand offset. The
  primary framing is ``conservative`` when the offset appears there, else
  ``spec-menus-only``. Each payload also records ``spec_menus_flag`` (the offset
  appears in the spec-menus walk) and ``spec_menus_framing_status``. A malformed string
  (declared length runs past the block end) is kept as a payload with the bytes that
  were actually available, flagged ``malformed``; it is never completed.

Classes (deterministic; ``text`` is the zero-skip decode)
  * ``readable``: decoded length >= 6, every char in the allowed set, and at least
    60 % of the chars are A-Z.
  * ``short``: decoded length 1..5, every char in the allowed set.
  * ``non-text``: anything else (including an empty decode).
  Allowed set: A-Z 0-9 space and . , ' ! ? : ; - " # & ( ) / * < >

Reasons (non-text only; labelled HYPOTHESES computed from the data, never causes)
  * ``empty_payload``: the decode has no characters.
  * ``high_bit_values``: over 50 % of the nonzero 6-bit values lie in 32..63 (space,
    digits, punctuation), so the data may be a number or symbol table, or misaligned.
  * ``many_zero_values``: zero values are over 25 % of all 6-bit values.
  * ``declared_length_mismatch``: the stored length differs from the bytes present.
  * ``instruction_incomplete``: the census marked the instruction incomplete or the
    string malformed (its instruction stopped before the walk could finish it).
  * ``all_same_value``: two or more nonzero values, all identical.
  * ``charset_outside_allowed``: a decoded char is outside the allowed set (for
    example '@' or '[' from values 27..31), which may mean a different alignment.
  * ``low_letter_fraction``: decoded length >= 6 and under 60 % A-Z.
  * ``unclassified``: non-text and none of the above applies. By construction the
    rules above always give at least one reason for non-text, so this is a fallback.

Outputs under OUT (deterministic: sorted keys, no timestamps, no absolute paths)
  catalog.json   schema openua.por-ecl-text-catalog, version 1. Per-payload records
                 with the full decoded text (retail text: keep under data/).
  catalog.md     short report: totals per area, reason histogram, top 10 readable
                 blocks, blocks under 50 % readable, 40-char example excerpts.

OUT must resolve to a path INSIDE a folder named ``data`` (any parent), and must not
be inside the install. Otherwise the run is refused and nothing is written.

Usage
  python3 tools/por_ecl_text_catalog.py --install "G:/Games/Pool of Radiance" \\
      --out data/work/por-text
  python3 tools/por_ecl_text_catalog.py --install "G:/Games/Pool of Radiance" \\
      --list-readable --area 2 --block 20

Exit codes: 0 written (or listing printed); 2 named refusal (nothing written).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import string
import sys
from pathlib import Path
from typing import Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
import por_ecl as pe  # noqa: E402
import por_ecl_strings as ps  # noqa: E402
import por_ecl_text_diagnostic as diag  # noqa: E402
from por_convert import PorSourceError  # noqa: E402
from por_map import PorMapError  # noqa: E402
from por_walls import resolve_archive  # noqa: E402

SCHEMA = "openua.por-ecl-text-catalog"
SCHEMA_VERSION = 1
STATUS = "catalogue-only"
TOOL = "tools/por_ecl_text_catalog.py"
GENERATED_BY = TOOL + " (schema v1)"
ARCHIVE_STEM = "ECL"
AREAS = tuple(range(1, 9))
FRAMING_CONS = "conservative"
FRAMING_SPEC = "spec-menus"
FRAMING_SPEC_ONLY = "spec-menus-only"
ALLOWED_CHARS = frozenset(string.ascii_uppercase + string.digits + " .,'!?:;-\"#&()/*<>")
LETTERS = frozenset(string.ascii_uppercase)
MIN_READABLE_LEN = 6
MAX_SHORT_LEN = 5
READABLE_LETTER_FRACTION = 0.6
HIGH_VALUE_FRACTION = 0.5
MANY_ZERO_FRACTION = 0.25
TOP_N = 10
EXCERPT_LEN = 40
REPORT_REASON_EXAMPLES = 3

CLASS_READABLE = "readable"
CLASS_SHORT = "short"
CLASS_NON_TEXT = "non-text"
CLASSES = (CLASS_READABLE, CLASS_SHORT, CLASS_NON_TEXT)

R_EMPTY = "empty_payload"
R_HIGH = "high_bit_values"
R_ZERO = "many_zero_values"
R_LEN = "declared_length_mismatch"
R_INCOMPLETE = "instruction_incomplete"
R_SAME = "all_same_value"
R_CHARSET = "charset_outside_allowed"
R_LETTERS = "low_letter_fraction"
R_UNCLASSIFIED = "unclassified"
REASON_ORDER = (R_EMPTY, R_HIGH, R_ZERO, R_LEN, R_INCOMPLETE, R_SAME, R_CHARSET,
                R_LETTERS, R_UNCLASSIFIED)
REASON_DEFINITIONS = {
    R_EMPTY: "hypothesis: the decode has no characters (all values zero, or no values)",
    R_HIGH: "hypothesis: over 50 % of nonzero 6-bit values are 32..63 (space, digits, "
            "punctuation); a number or symbol table, or a misaligned read",
    R_ZERO: "hypothesis: zero values exceed 25 % of all 6-bit values; a padded or "
            "binary field rather than packed text",
    R_LEN: "hypothesis: the stored length differs from the bytes present; a truncated "
           "or overrunning string",
    R_INCOMPLETE: "hypothesis: the census marked the instruction incomplete or the string "
                  "malformed; the walk stopped inside it",
    R_SAME: "hypothesis: two or more nonzero values, all identical; a fill or pad pattern",
    R_CHARSET: "hypothesis: a decoded char is outside the allowed set (e.g. values 27..31 "
               "give '@' or '[' ..'_'); a different alignment or non-text data",
    R_LETTERS: "hypothesis: at least 6 chars, all allowed, but under 60 % A-Z; mostly "
               "digits or punctuation",
    R_UNCLASSIFIED: "non-text and none of the reasons above applies",
}
CLASS_DEFINITIONS = {
    CLASS_READABLE: "decoded length >= 6, all chars in the allowed set, >= 60 % A-Z",
    CLASS_SHORT: "decoded length 1..5, all chars in the allowed set",
    CLASS_NON_TEXT: "anything else, including an empty decode",
}
UNRESOLVED = [
    "the 6-bit codec is the diagnostic one; it is not verified as the game's text",
    "classes and reasons are mechanical; a 'readable' class does not show the text is shown on screen",
    "reasons are hypotheses computed from the bytes, not causes",
    "runtime reach of a payload (whether the game decodes it) is not shown",
]
NOT_CLAIMED = [
    "no payload is mapped to a screen, message, event, or STRG resource",
    "no decoded string is accepted as Pool of Radiance text",
    "no playable module, conversion, or route is produced",
    "a 'non-text' class does not show that the payload holds no text",
]


class Refusal(Exception):
    """A named refusal: bad input, bad arguments, or unsafe output location."""


def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pct(num: int, den: int) -> float:
    return round(num / den, 4) if den else 0.0


# --------------------------------------------------------------------------
# Pure classification
# --------------------------------------------------------------------------

def _letter_ratio(text: str) -> float:
    """Exact A-Z ratio (unrounded, so the 60 % test is not moved by rounding)."""
    return sum(1 for c in text if c in LETTERS) / len(text) if text else 0.0


def letter_fraction(text: str) -> float:
    """A-Z share for the record, rounded for output only."""
    return round(_letter_ratio(text), 4)


def classify(text: str) -> str:
    if not text or any(c not in ALLOWED_CHARS for c in text):
        return CLASS_NON_TEXT
    if len(text) <= MAX_SHORT_LEN:
        return CLASS_SHORT
    if len(text) >= MIN_READABLE_LEN and _letter_ratio(text) >= READABLE_LETTER_FRACTION:
        return CLASS_READABLE
    return CLASS_NON_TEXT


def reasons_for(text: str, nonzero: list[int], zero_values: int, total_values: int,
                payload_len: int, declared: int, incomplete: bool) -> list[str]:
    """Hypothesis labels for one non-text payload; ``unclassified`` when none applies."""
    out: list[str] = []
    if not text:
        out.append(R_EMPTY)
    if nonzero:
        hi = sum(1 for v in nonzero if 32 <= v <= 63)
        if hi / len(nonzero) > HIGH_VALUE_FRACTION:
            out.append(R_HIGH)
        if len(set(nonzero)) == 1 and len(nonzero) >= 2:
            out.append(R_SAME)
    if total_values and zero_values / total_values > MANY_ZERO_FRACTION:
        out.append(R_ZERO)
    if payload_len != declared:
        out.append(R_LEN)
    if incomplete:
        out.append(R_INCOMPLETE)
    if text and any(c not in ALLOWED_CHARS for c in text):
        out.append(R_CHARSET)
    elif len(text) >= MIN_READABLE_LEN and _letter_ratio(text) < READABLE_LETTER_FRACTION:
        out.append(R_LETTERS)
    return [r for r in REASON_ORDER if r in out] or [R_UNCLASSIFIED]


def decode_record(payload: bytes, declared: int, incomplete: bool) -> dict:
    """Zero-skip decode and class of one payload, with reasons for non-text ones."""
    dec = diag.decode_payload(payload)
    text = dec["text"]
    cls = classify(text)
    rec = {
        "text": text,
        "text_length": len(text),
        "class": cls,
        "letter_fraction": letter_fraction(text),
        "zero_values": dec["zero_values_skipped"],
        "total_values": dec["values_total"],
        "reasons": [],
    }
    if cls == CLASS_NON_TEXT:
        rec["reasons"] = reasons_for(text, dec["values"], dec["zero_values_skipped"],
                                     dec["values_total"], len(payload), declared, incomplete)
    return rec


# --------------------------------------------------------------------------
# Walk one archive (census walk, reused) into payload and block records
# --------------------------------------------------------------------------

def _framing_key(framing: str) -> int:
    return 0 if framing == FRAMING_CONS else 1


def catalog_archive(path: Path, name: str, area: int) -> tuple[dict, list[dict], list[str]]:
    """Return (archive record, block records, diagnostic messages) for one DAX."""
    rec, frames, skipped, diags = ps.census_archive(path, name)
    arch = {
        "archive": name,
        "area": area,
        "present": True,
        "file_bytes": rec["file_bytes"],
        "sha256": rec["file_sha256"],
        "container": rec["container"],
        "blocks_total": len(rec["blocks"]),
        "blocks_ok": sum(1 for b in rec["blocks"] if b.get("status") == "ok"),
    }
    messages = [d["message"] for d in diags]
    if rec["container"] != "ok":
        return arch, [], messages

    by_toc_frames: dict[int, list[dict]] = {}
    for f in frames:
        by_toc_frames.setdefault(f["toc_index"], []).append(f)
    by_toc_skip: dict[int, list[dict]] = {}
    for s in skipped:
        by_toc_skip.setdefault(s["toc_index"], []).append(s)

    blocks: list[dict] = []
    for b in rec["blocks"]:
        toc = b["toc_index"]
        brec = {
            "archive": name,
            "area": area,
            "toc_index": toc,
            "block_id": b["block_id"],
            "block_id_repeated": b["block_id_repeated"],
            "status": b.get("status", "undecoded"),
            "walk_complete": {fr: b["walks"][fr]["complete"]
                              for fr in ps.FRAMINGS if fr in b.get("walks", {})},
            "payloads": [],
        }
        if brec["status"] == "ok":
            brec["payloads"] = _block_payloads(by_toc_frames.get(toc, []),
                                               by_toc_skip.get(toc, []), name, area,
                                               toc, b["block_id"])
        blocks.append(brec)
    return arch, blocks, messages


def _block_payloads(frames: list[dict], skipped: list[dict], name: str, area: int,
                    toc: int, block_id: int) -> list[dict]:
    """Union of the framings, deduplicated by operand offset (the RAM diff's rule)."""
    by_off: dict[int, dict] = {}
    for f in frames:
        slot = by_off.setdefault(f["operand_offset"], {"frames": {}, "malformed": {}})
        slot["frames"].setdefault(f["framing"], f)
    for s in skipped:
        if not s.get("malformed_string_frame"):
            continue
        m = s["malformed"]
        slot = by_off.setdefault(m["block_offset"], {"frames": {}, "malformed": {}})
        slot["malformed"].setdefault(s["framing"], (s, m))

    out: list[dict] = []
    for off in sorted(by_off):
        slot = by_off[off]
        if slot["frames"]:
            primary_name = FRAMING_CONS if FRAMING_CONS in slot["frames"] else FRAMING_SPEC
            fr = slot["frames"][primary_name]
            payload = bytes.fromhex(fr["payload_hex"])
            if len(payload) != fr["declared_length"]:
                raise Refusal("internal: census frame at 0x%04X fails its length check" % off)
            framing = FRAMING_CONS if primary_name == FRAMING_CONS else FRAMING_SPEC_ONLY
            spec = slot["frames"].get(FRAMING_SPEC)
            complete = bool(fr["instruction_complete"])
            malformed = False
            status = fr["framing_status"]
            declared = fr["declared_length"]
            framings = sorted(slot["frames"], key=_framing_key)
            sha = fr["payload_sha256"]
        else:
            name_m = min(slot["malformed"], key=_framing_key)
            _s, m = slot["malformed"][name_m]
            payload = bytes.fromhex(m["partial_payload_hex"])
            framing = name_m
            spec = None
            complete = False
            malformed = True
            status = None
            declared = m["declared_length"]
            framings = sorted(slot["malformed"], key=_framing_key)
            sha = _sha(payload)
        dec = decode_record(payload, declared, incomplete=not complete)
        out.append({
            "archive": name,
            "area": area,
            "toc_index": toc,
            "block_id": block_id,
            "operand_offset": off,
            "declared_length": declared,
            "payload_length": len(payload),
            "framing": framing,
            "framings": framings,
            "framing_status": status,
            "spec_menus_flag": spec is not None or FRAMING_SPEC in slot["malformed"],
            "spec_menus_framing_status": spec["framing_status"] if spec else None,
            "instruction_complete": complete,
            "malformed": malformed,
            "payload_sha256": sha,
            "text": dec["text"],
            "text_length": dec["text_length"],
            "class": dec["class"],
            "letter_fraction": dec["letter_fraction"],
            "zero_values": dec["zero_values"],
            "total_values": dec["total_values"],
            "reasons": dec["reasons"],
        })
    for i, p in enumerate(out):
        p["payload_index"] = i
    return out


def _find_block(blocks: list[dict], block_id: int, name: str) -> dict:
    matches = [b for b in blocks if b["block_id"] == block_id]
    if not matches:
        raise Refusal("%s has no TOC entry with block id %d" % (name, block_id))
    if len(matches) > 1:
        raise Refusal("block id %d is repeated in %s (TOC indices %s); refusing to choose"
                      % (block_id, name, ", ".join(str(b["toc_index"]) for b in matches)))
    blk = matches[0]
    if blk["status"] != "ok":
        raise Refusal("block %d in %s did not decode (status %s)" % (block_id, name, blk["status"]))
    return blk


# --------------------------------------------------------------------------
# Install walk and summaries
# --------------------------------------------------------------------------

def _check_install(install: Path) -> None:
    if not install.is_dir():
        raise Refusal("install folder not found")


def walk_install(install: Path, areas=AREAS) -> tuple[list[dict], list[dict], list[str]]:
    _check_install(install)
    archives: list[dict] = []
    blocks: list[dict] = []
    messages: list[str] = []
    for area in areas:
        name = "%s%d.DAX" % (ARCHIVE_STEM, area)
        path = resolve_archive(install, ARCHIVE_STEM, area)
        if path is None:
            archives.append({"archive": name, "area": area, "present": False})
            messages.append("%s not found in the install or its POOLRAD folder" % name)
            continue
        arch, bl, msgs = catalog_archive(path, name, area)
        archives.append(arch)
        blocks.extend(bl)
        messages.extend(msgs)
    return archives, blocks, messages


def _count_classes(payloads: list[dict]) -> dict:
    counts = {c: 0 for c in CLASSES}
    for p in payloads:
        counts[p["class"]] += 1
    return counts


def _reason_hist(payloads: list[dict]) -> dict:
    hist = {r: 0 for r in REASON_ORDER}
    for p in payloads:
        for r in p["reasons"]:
            hist[r] += 1
    return {r: n for r, n in hist.items() if n}


def summarize_blocks(blocks: list[dict]) -> list[dict]:
    out = []
    for b in blocks:
        pays = b["payloads"]
        cls = _count_classes(pays)
        out.append({
            "archive": b["archive"],
            "area": b["area"],
            "toc_index": b["toc_index"],
            "block_id": b["block_id"],
            "block_id_repeated": b["block_id_repeated"],
            "status": b["status"],
            "walk_complete": b["walk_complete"],
            "payloads": len(pays),
            "readable": cls[CLASS_READABLE],
            "short": cls[CLASS_SHORT],
            "non_text": cls[CLASS_NON_TEXT],
            "readable_fraction": _pct(cls[CLASS_READABLE], len(pays)),
            "reasons": _reason_hist(pays),
        })
    return out


def summarize_areas(archives: list[dict], blocks: list[dict]) -> list[dict]:
    out = []
    for a in archives:
        mine = [b for b in blocks if b["area"] == a["area"]]
        pays = [p for b in mine for p in b["payloads"]]
        cls = _count_classes(pays)
        out.append({
            "archive": a["archive"],
            "area": a["area"],
            "present": a["present"],
            "blocks_total": a.get("blocks_total", 0),
            "blocks_ok": a.get("blocks_ok", 0),
            "payloads": len(pays),
            "readable": cls[CLASS_READABLE],
            "short": cls[CLASS_SHORT],
            "non_text": cls[CLASS_NON_TEXT],
            "readable_fraction": _pct(cls[CLASS_READABLE], len(pays)),
            "reasons": _reason_hist(pays),
        })
    return out


def build_catalog(install: Path, areas=AREAS) -> tuple[dict, list[dict]]:
    """Return (catalogue document, block summaries) for the whole install."""
    archives, blocks, messages = walk_install(install, areas)
    payloads = [p for b in blocks for p in b["payloads"]]
    cls = _count_classes(payloads)
    block_sums = summarize_blocks(blocks)
    area_sums = summarize_areas(archives, blocks)
    readable_blocks = [b for b in block_sums if b["readable"] > 0]
    top = sorted(readable_blocks, key=lambda b: (-b["readable"], b["area"], b["toc_index"]))[:TOP_N]
    under_half = [b for b in block_sums
                  if b["payloads"] > 0 and b["readable"] * 2 < b["payloads"]]
    doc = {
        "schema": SCHEMA,
        "schema_version": SCHEMA_VERSION,
        "status": STATUS,
        "playable": False,
        "accepted": False,
        "generated_by": GENERATED_BY,
        "codec": "pool-of-radiance-0x80-6bit (zero-skip, diagnostic, unverified)",
        "framing_rule": ("union of conservative and spec-menus string frames per block, "
                         "deduplicated by operand offset; primary framing conservative when "
                         "present"),
        "sources": [{"archive": a["archive"], "present": a["present"],
                     "file_bytes": a.get("file_bytes"), "sha256": a.get("sha256")}
                    for a in archives],
        "messages": messages,
        "totals": {
            "payloads": len(payloads),
            "readable": cls[CLASS_READABLE],
            "short": cls[CLASS_SHORT],
            "non_text": cls[CLASS_NON_TEXT],
            "reasons": _reason_hist(payloads),
        },
        "class_definitions": CLASS_DEFINITIONS,
        "reason_definitions": REASON_DEFINITIONS,
        "areas": area_sums,
        "blocks": block_sums,
        "top_readable_blocks": [{"archive": b["archive"], "block_id": b["block_id"],
                                 "toc_index": b["toc_index"], "readable": b["readable"],
                                 "payloads": b["payloads"]} for b in top],
        "blocks_under_50_percent_readable": [{"archive": b["archive"], "block_id": b["block_id"],
                                              "toc_index": b["toc_index"],
                                              "readable": b["readable"],
                                              "payloads": b["payloads"]} for b in under_half],
        "payloads": payloads,
        "unresolved": UNRESOLVED,
        "not_claimed": NOT_CLAIMED,
    }
    return doc, block_sums


# --------------------------------------------------------------------------
# Output
# --------------------------------------------------------------------------

def check_outdir(install: Path, out: Path) -> Path:
    resolved = out.resolve()
    if not any(p.name.lower() == "data" for p in resolved.parents):
        raise Refusal("output %s is not inside a folder named 'data'; nothing written "
                      "(retail text must stay under data/, which is git-ignored)" % out)
    inst = install.resolve()
    if resolved == inst or inst in resolved.parents:
        raise Refusal("output is inside the install folder; refusing to write there")
    if resolved.exists() and not resolved.is_dir():
        raise Refusal("output path exists and is not a folder")
    return resolved


def render_markdown(doc: dict) -> str:
    L: list[str] = []
    L.append("# Pool of Radiance inline-string catalogue")
    L.append("")
    L.append("Status: CATALOGUE-ONLY. `playable: false`, `accepted: false`. The codec is the "
             "diagnostic 6-bit zero-skip decode, not verified as game text. Classes and reasons "
             "are mechanical; reasons are hypotheses, not causes.")
    L.append("")
    L.append("## Totals per area")
    L.append("")
    L.append("| Area | Archive | Blocks ok | Payloads | Readable | Short | Non-text | Readable % |")
    L.append("|---|---|---|---|---|---|---|---|")
    for a in doc["areas"]:
        if not a["present"]:
            L.append("| %d | %s | absent | - | - | - | - | - |" % (a["area"], a["archive"]))
            continue
        L.append("| %d | %s | %d/%d | %d | %d | %d | %d | %.1f |"
                 % (a["area"], a["archive"], a["blocks_ok"], a["blocks_total"], a["payloads"],
                    a["readable"], a["short"], a["non_text"], 100 * a["readable_fraction"]))
    t = doc["totals"]
    L.append("| all | | | %d | %d | %d | %d | %.1f |"
             % (t["payloads"], t["readable"], t["short"], t["non_text"],
                100 * _pct(t["readable"], t["payloads"])))
    L.append("")
    L.append("## Reason histogram (non-text payloads; a payload can carry several)")
    L.append("")
    L.append("| Reason (hypothesis) | Payloads |")
    L.append("|---|---|")
    for r, n in sorted(t["reasons"].items(), key=lambda kv: (-kv[1], REASON_ORDER.index(kv[0]))):
        L.append("| %s | %d |" % (r, n))
    if not t["reasons"]:
        L.append("| (none) | 0 |")
    L.append("")
    L.append("## Top %d readable blocks" % TOP_N)
    L.append("")
    L.append("| Archive | Block id | TOC | Readable | Payloads |")
    L.append("|---|---|---|---|---|")
    for b in doc["top_readable_blocks"]:
        L.append("| %s | %d | %d | %d | %d |" % (b["archive"], b["block_id"], b["toc_index"],
                                                   b["readable"], b["payloads"]))
    if not doc["top_readable_blocks"]:
        L.append("| (none) | | | 0 | 0 |")
    L.append("")
    L.append("## Blocks under 50 % readable (blocks with payloads)")
    L.append("")
    under = doc["blocks_under_50_percent_readable"]
    L.append("%d block(s)." % len(under))
    L.append("")
    if under:
        L.append("| Archive | Block id | TOC | Readable | Payloads |")
        L.append("|---|---|---|---|---|")
        for b in under:
            L.append("| %s | %d | %d | %d | %d |" % (b["archive"], b["block_id"], b["toc_index"],
                                                       b["readable"], b["payloads"]))
        L.append("")
    L.append("## Example excerpts (first payload per top reason; %d chars max)"
             % EXCERPT_LEN)
    L.append("")
    shown = 0
    for r, _n in sorted(t["reasons"].items(), key=lambda kv: (-kv[1], REASON_ORDER.index(kv[0]))):
        if shown >= REPORT_REASON_EXAMPLES:
            break
        ex = next((p for p in doc["payloads"] if r in p["reasons"]), None)
        if ex is None:
            continue
        shown += 1
        excerpt = ex["text"][:EXCERPT_LEN].replace("`", "'").replace("|", "/") or "(empty)"
        L.append("- `%s`: %s block %d, payload %d, class %s, excerpt `%s`"
                 % (r, ex["archive"], ex["block_id"], ex["payload_index"], ex["class"], excerpt))
    if shown == 0:
        L.append("- (no non-text payloads)")
    L.append("")
    L.append("## Not claimed")
    L.append("")
    for item in doc["not_claimed"]:
        L.append("- %s" % item)
    L.append("")
    return "\n".join(L)


def write_outputs(doc: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / "catalog.json").write_text(
        json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n")
    (out / "catalog.md").write_text(render_markdown(doc), encoding="utf-8", newline="\n")


def list_readable(install: Path, area: int, block_id: int) -> list[str]:
    if area not in AREAS:
        raise Refusal("area must be 1..8")
    _check_install(install)
    name = "%s%d.DAX" % (ARCHIVE_STEM, area)
    path = resolve_archive(install, ARCHIVE_STEM, area)
    if path is None:
        raise Refusal("%s not found in the install or its POOLRAD folder" % name)
    arch, blocks, _msgs = catalog_archive(path, name, area)
    if arch["container"] != "ok":
        raise Refusal("%s container error" % name)
    blk = _find_block(blocks, block_id, name)
    lines = []
    for p in blk["payloads"]:
        if p["class"] == CLASS_READABLE:
            lines.append("%d\t%d\t%s" % (p["payload_index"], p["text_length"], p["text"]))
    return lines


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Catalogue and classify every Pool of Radiance 0x80 inline string (read-only).")
    ap.add_argument("--install", required=True,
                    help="PoR install folder (ECL<n>.DAX here or in its POOLRAD subfolder)")
    ap.add_argument("--out", help="output folder; must be inside a folder named 'data'")
    ap.add_argument("--list-readable", action="store_true",
                    help="print the readable strings of one block (needs --area and --block)")
    ap.add_argument("--area", type=int, help="area 1..8 (with --list-readable)")
    ap.add_argument("--block", type=int, help="block id (with --list-readable)")
    args = ap.parse_args(argv)
    install = Path(args.install)
    try:
        if args.list_readable:
            if args.area is None or args.block is None:
                raise Refusal("--list-readable needs --area and --block")
            for line in list_readable(install, args.area, args.block):
                print(line)
            return 0
        if not args.out:
            raise Refusal("--out is required (unless --list-readable)")
        if args.area is not None or args.block is not None:
            raise Refusal("--area and --block are only used with --list-readable")
        out = check_outdir(install, Path(args.out))
        doc, _blocks = build_catalog(install)
        write_outputs(doc, out)
    except (Refusal, PorSourceError, PorMapError, pe.EclError) as exc:
        print("por_ecl_text_catalog: refused: %s" % exc, file=sys.stderr)
        return 2
    t = doc["totals"]
    print("wrote %s and %s (%s, playable=false; payloads %d: readable %d, short %d, non-text %d)"
          % (out / "catalog.json", out / "catalog.md", STATUS, t["payloads"],
             t["readable"], t["short"], t["non_text"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
