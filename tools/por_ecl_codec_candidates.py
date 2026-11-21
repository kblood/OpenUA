"""Opt-in candidate decoder for Pool of Radiance inline-string payloads (0x80).

Reads the census written by tools/por_ecl_strings.py and applies the 6-bit ECL
string codec that GoldBox documents for OTHER titles. Two documented readings of
the same bytes are reproduced separately:

  * ``engine-terminator``: GoldBox ``packages/engine/src/ecl/disassemble.ts``
    ``decodeEclString`` -- read 6-bit values MSB-first, stop at the first value 0.
  * ``coab-skip-zero``: GoldBox ``docs/engine/research/decompile-ovr008-ecl-strings.md``
    -- the documented four-state unpacker (the inverse of ``compressString``),
    which skips value 0 instead of stopping on it. The C# source is not in this
    repository; this is the documented arithmetic, not a transcription of it.

Both readings map value v in 1..31 to ``chr(v + 64)`` and keep 32..63 as-is.

What this tool does NOT do:

  * It never sets a status other than ``hypothesis-unverified``. Plausible English
    is a diagnostic (``diagnostic_only: true``); it is not an acceptance gate.
  * It writes no DSN, DAT, STRG, OpenUA resource, or module. Its outputs are one
    JSON file and one counts-only Markdown report under an output folder.
  * It never writes the census. The census is read once, hashed, and re-hashed
    after the run; a change is a hard error.
  * Candidate text is emitted only with ``--decode-candidates``.

Exit codes: ``0`` outputs written, every payload hash matched; ``1`` outputs written
but a payload hash or the two unpackers disagreed (a tool or census fault, listed in
the summary); ``2`` named refusal (bad census, unsafe output location).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import string
import sys
from pathlib import Path
from typing import Optional

from por_convert import PorSourceError, REPO_ROOT, validate_output_dir

SCHEMA_IN = "openua.por-ecl-strings"
VERSION_IN = 1
CENSUS_STATUS = "census-only"

SCHEMA_OUT = "openua.por-ecl-codec-candidates"
VERSION_OUT = 1
STATUS = "hypothesis-unverified"
ACCEPTANCE = "unverified"

DEFAULT_CENSUS = REPO_ROOT / "data" / "work" / "por-ecl-strings" / "retail" / "por_ecl_strings.json"
DEFAULT_OUT = REPO_ROOT / "data" / "work" / "por-ecl-codec-candidates"
OUT_JSON = "por_ecl_codec_candidates.json"
OUT_REPORT = "por_ecl_codec_candidates_report.md"

# Diagnostic only: characters a GoldBox-style Gold Box string commonly uses.
# Used to flag outliers for a human reader. Never used to set a status.
STANDARD_CHARS = frozenset(
    string.ascii_uppercase + string.digits + " .,!?'\"-:;()&/%"
)

CODEC_SOURCES = [
    {"role": "engine-terminator",
     "path": "GoldBox packages/engine/src/ecl/disassemble.ts (decodeEclString)",
     "title_scope": "stated as verified against EclDump output for Krynn-family and "
                    "later GoldBox titles; no Pool of Radiance byte vector is cited"},
    {"role": "coab-skip-zero",
     "path": "GoldBox docs/engine/research/decompile-ovr008-ecl-strings.md",
     "title_scope": "COAB (Curse of the Azure Bonds) ovr008 arithmetic, round-trip checked "
                    "on COAB strings; not a Pool of Radiance vector"},
]

ACCEPTANCE_REQUIRES = [
    "a matched original-runtime screen: a Pool of Radiance run that shows the candidate text "
    "on screen, tied to the exact (archive, block, operand offset) it was decoded from",
    "for menu frames: the on-screen menu labels and their order matching the decoded items at "
    "the same operand offset",
    "for spec-menus frames: a runtime or static proof that the menu framing lands on real "
    "instruction boundaries (the census framing is unproven)",
    "an explanation of zero-length payloads (empty string, padding, or absent)",
    "an explanation of the '<' and '>' values (decoded from 6-bit values 60 and 62)",
    "an independent Pool of Radiance source for the string codec (for example its own "
    "print routine disassembled and its table read) so the codec is not inherited only",
]

NOT_CLAIMED = [
    "no string is accepted as Pool of Radiance text",
    "no string is mapped to a screen, message, FRUA STRG resource, or event",
    "no DSN, DAT, or OpenUA module output is produced",
    "the codec's title scope is GoldBox's, not Pool of Radiance's",
    "plausible English is a diagnostic, not evidence that a string is the game's text",
    "the terminator-versus-skip-zero choice is not decided by this tool",
    "the spec-menus framing is inherited, not verified; the 0x80 byte count is code-evidenced "
    "for PoR (docs/por-ecl-length-xref.md), and its run-time reach is not shown",
]


class CandidateError(Exception):
    """A named refusal: bad census or unusable output."""


# ---------------------------------------------------------------------------
# Codec arithmetic (pure functions; the tests pin these against doc vectors)
# ---------------------------------------------------------------------------

def char_of(value: int) -> str:
    """Documented inflate rule: 1..31 -> ASCII + 64; 32..63 as-is; 0 is not a char."""
    return chr(value + 64) if 1 <= value <= 31 else chr(value)


def unpack_bitstream(payload: bytes) -> list[int]:
    """floor(8*len/6) six-bit values, MSB-first (the engine reading's bit order)."""
    acc = 0
    bits = 0
    out: list[int] = []
    for byte in payload:
        acc = ((acc << 8) | byte) & 0xFFFF
        bits += 8
        while bits >= 6:
            bits -= 6
            out.append((acc >> bits) & 0x3F)
    return out


def unpack_quartets(payload: bytes) -> list[int]:
    """The documented four-state unpacker, one 3-byte group at a time.

    The four states are the inverse of compressString: byte n gets c0<<2 | c1>>4,
    byte n+1 gets (c1&0xF)<<4 | c2>>2, byte n+2 gets (c2&3)<<6 | c3. A trailing
    partial group yields only the values whose bits are present, which matches
    floor(8*len/6).
    """
    out: list[int] = []
    n = len(payload)
    i = 0
    while i < n:
        b0 = payload[i]
        out.append(b0 >> 2)
        if i + 1 >= n:
            break
        b1 = payload[i + 1]
        out.append(((b0 & 0x03) << 4) | (b1 >> 4))
        if i + 2 >= n:
            break
        b2 = payload[i + 2]
        out.append(((b1 & 0x0F) << 2) | (b2 >> 6))
        out.append(b2 & 0x3F)
        i += 3
    return out


def decode_engine_terminator(values: list[int]) -> tuple[str, Optional[int]]:
    """Engine reading: stop at the first value 0. Returns (text, index of the 0 or None)."""
    chars: list[str] = []
    for index, value in enumerate(values):
        if value == 0:
            return "".join(chars), index
        chars.append(char_of(value))
    return "".join(chars), None


def decode_coab_skip_zero(values: list[int]) -> str:
    """COAB reading: value 0 is never emitted; the whole buffer is consumed."""
    return "".join(char_of(value) for value in values if value != 0)


def pack_six_bit(values: list[int]) -> bytes:
    """Inverse of unpack_bitstream: MSB-first, final byte zero-padded on the right."""
    acc = 0
    bits = 0
    out = bytearray()
    for value in values:
        acc = ((acc << 6) | (value & 0x3F)) & 0xFFFF
        bits += 6
        while bits >= 8:
            bits -= 8
            out.append((acc >> bits) & 0xFF)
    if bits:
        out.append((acc << (8 - bits)) & 0xFF)
    return bytes(out)


def encode_text(text: str) -> list[int]:
    """Documented deflate rule: ASCII 32..63 kept, 64..95 minus 64 (1..31).

    '@' (64) would map to 0, which is the terminator in the engine reading, so it is
    refused rather than encoded. Lowercase is refused, not folded.
    """
    values: list[int] = []
    for ch in text:
        code = ord(ch)
        if 32 <= code <= 63:
            values.append(code)
        elif 65 <= code <= 95:
            values.append(code - 64)
        else:
            raise CandidateError("character %r has no six-bit code in this codec" % ch)
    return values


# ---------------------------------------------------------------------------
# Per-frame analysis
# ---------------------------------------------------------------------------

def _sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _rule_ratios(text: str) -> dict:
    if not text:
        return {"printable_ratio": None, "letter_ratio": None}
    printable = sum(1 for ch in text if ch in STANDARD_CHARS)
    letters = sum(1 for ch in text if "A" <= ch <= "Z")
    return {"printable_ratio": round(printable / len(text), 4),
            "letter_ratio": round(letters / len(text), 4)}


def analyse_frame(frame: dict, decode_candidates: bool) -> tuple[dict, list[str]]:
    """Return (record, internal_faults). Internal faults are tool or census defects.

    Without ``decode_candidates`` the record is structural only: lengths, zero
    positions and whether the two readings agree. No decoded text is written.
    """
    faults: list[str] = []
    payload = bytes.fromhex(frame["payload_hex"])
    payload_ok = _sha(payload) == frame["payload_sha256"]
    if not payload_ok:
        faults.append("payload-hash-mismatch:" + frame["frame_id"])

    values = unpack_bitstream(payload)
    quartets = unpack_quartets(payload)
    if values != quartets:
        faults.append("unpacker-disagreement:" + frame["frame_id"])

    zeros = [i for i, v in enumerate(values) if v == 0]
    first_zero = zeros[0] if zeros else None
    zero_tail_only = first_zero is not None and all(v == 0 for v in values[first_zero:])
    nonzero_after_terminator = first_zero is not None and not zero_tail_only

    total_bits = 8 * len(payload)
    leftover_bits = total_bits - 6 * len(values)
    leftover_value = int.from_bytes(payload, "big") & ((1 << leftover_bits) - 1) if leftover_bits else 0

    engine_text, terminator_index = decode_engine_terminator(values)
    coab_text = decode_coab_skip_zero(values)
    rules_agree = engine_text == coab_text

    outside = sorted({ch for ch in engine_text if ch not in STANDARD_CHARS}) if decode_candidates else None
    reasons: list[str] = []
    if not payload:
        reasons.append("zero-length-payload")
    if frame["framing_status"] != "before-first-menu":
        reasons.append("framing-" + frame["framing_status"])
    if nonzero_after_terminator:
        reasons.append("nonzero-after-terminator")
    if not rules_agree:
        reasons.append("terminator-vs-skip-zero-disagree")
    if outside:
        reasons.append("nonstandard-characters")
    if leftover_value:
        reasons.append("nonzero-partial-value")
    reasons.append("no-pool-of-radiance-oracle")

    candidate = None
    if not decode_candidates:
        candidate_state = "not-requested"
    elif not payload:
        candidate_state = "no-payload"
    elif not (payload_ok and rules_agree and not nonzero_after_terminator):
        candidate_state = "withheld"
    else:
        candidate_state = "emitted"
        candidate = engine_text

    record = {
        "frame_id": frame["frame_id"],
        "archive": frame["archive"],
        "toc_index": frame["toc_index"],
        "block_id": frame["block_id"],
        "source_sha256": frame["source_sha256"],
        "decoded_sha256": frame["decoded_sha256"],
        "framing": frame["framing"],
        "framing_status": frame["framing_status"],
        "opcode": frame["opcode"],
        "mnemonic": frame["mnemonic"],
        "instruction_offset": frame["instruction_offset"],
        "operand_offset": frame["operand_offset"],
        "declared_length": frame["declared_length"],
        "payload_offset": frame["payload_offset"],
        "payload_length": frame["payload_length"],
        "payload_sha256": frame["payload_sha256"],
        "payload_hex": frame["payload_hex"],
        "status": STATUS,
        "acceptance": ACCEPTANCE,
        "six_bit_values": len(values),
        "leftover_bits": leftover_bits,
        "zero_positions": zeros,
        "terminator_index": terminator_index,
        "zero_tail_only": zero_tail_only,
        "nonzero_after_terminator": nonzero_after_terminator,
        "length_readings": {
            "declared_bytes": len(payload),
            "six_bit_values": len(values),
            "engine_terminator_chars": len(engine_text),
            "coab_skip_zero_chars": len(coab_text),
        },
        "rules": {
            "engine-terminator": {"terminator_index": terminator_index,
                                  "chars": len(engine_text)},
            "coab-skip-zero": {"chars": len(coab_text)},
            "rules_agree": rules_agree,
        },
        "candidate": {"state": candidate_state, "text": candidate,
                      "status": STATUS if candidate is not None else None},
        "unresolved_reasons": reasons,
        "diagnostics": {
            "diagnostic_only": True,
            "requested": decode_candidates,
        },
    }
    if decode_candidates:
        # Decoded text and text-derived metrics exist only on explicit opt-in.
        record["rules"]["engine-terminator"]["text"] = engine_text
        record["rules"]["coab-skip-zero"]["text"] = coab_text
        record["diagnostics"]["chars_outside_standard_set"] = outside
        record["diagnostics"].update(_rule_ratios(engine_text))
    return record, faults


# ---------------------------------------------------------------------------
# Census input and outputs
# ---------------------------------------------------------------------------

def load_census(path: Path) -> tuple[dict, str]:
    """Read the census once. Returns (parsed, sha256 of the bytes read)."""
    try:
        raw = path.read_bytes()
    except OSError as exc:
        raise CandidateError("cannot read census: %s" % exc.strerror)
    try:
        data = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CandidateError("census is not JSON: %s" % exc)
    if not isinstance(data, dict):
        raise CandidateError("census top level is not an object")
    if data.get("schema") != SCHEMA_IN or data.get("version") != VERSION_IN:
        raise CandidateError("census schema/version is not %s v%d"
                             % (SCHEMA_IN, VERSION_IN))
    if data.get("status") != CENSUS_STATUS or data.get("playable") is not False:
        raise CandidateError("census is not a census-only, non-playable file")
    frames = data.get("string_frames")
    if not isinstance(frames, list):
        raise CandidateError("census has no string_frames list")
    needed = ("frame_id", "archive", "toc_index", "block_id", "source_sha256",
              "decoded_sha256", "framing", "framing_status", "opcode", "mnemonic",
              "instruction_offset", "operand_offset", "declared_length",
              "payload_offset", "payload_length", "payload_sha256", "payload_hex")
    for frame in frames:
        missing = [k for k in needed if k not in frame]
        if missing:
            raise CandidateError("string frame %r lacks %s"
                                 % (frame.get("frame_id", "?"), ", ".join(missing)))
    return data, _sha(raw)


def build_result(census: dict, census_sha: str, decode_candidates: bool) -> tuple[dict, list[str]]:
    frames = sorted(census["string_frames"], key=lambda f: f["frame_id"])
    records: list[dict] = []
    faults: list[str] = []
    for frame in frames:
        record, frame_faults = analyse_frame(frame, decode_candidates)
        records.append(record)
        faults.extend(frame_faults)

    by_state: dict[str, int] = {}
    by_framing: dict[str, int] = {}
    for record in records:
        by_state[record["candidate"]["state"]] = by_state.get(record["candidate"]["state"], 0) + 1
        by_framing[record["framing_status"]] = by_framing.get(record["framing_status"], 0) + 1

    unique = {}
    for record in records:
        key = (record["archive"], record["toc_index"], record["operand_offset"])
        unique.setdefault(key, record["payload_sha256"])
    payload_differs = sum(1 for r in records
                          if r["payload_sha256"] != unique[(r["archive"], r["toc_index"], r["operand_offset"])])

    summary = {
        "frames": len(records),
        "unique_operands": len(unique),
        "frames_by_framing_status": dict(sorted(by_framing.items())),
        "frames_by_candidate_state": dict(sorted(by_state.items())),
        "zero_length_payloads": sum(1 for r in records if r["declared_length"] == 0),
        "payloads_with_zero_value": sum(1 for r in records if r["zero_positions"]),
        "zero_values_followed_by_nonzero": sum(1 for r in records if r["nonzero_after_terminator"]),
        "rules_disagree": sum(1 for r in records if not r["rules"]["rules_agree"]),
        "nonzero_partial_value": sum(1 for r in records
                                     if "nonzero-partial-value" in r["unresolved_reasons"]),
        "frames_with_nonstandard_characters": (
            sum(1 for r in records if r["diagnostics"]["chars_outside_standard_set"])
            if decode_candidates else None),
        "same_operand_payload_differs_across_framings": payload_differs,
        "payload_hash_or_unpacker_faults": len(faults),
    }
    result = {
        "schema": SCHEMA_OUT,
        "version": VERSION_OUT,
        "status": STATUS,
        "acceptance": ACCEPTANCE,
        "playable": False,
        "tool": "tools/por_ecl_codec_candidates.py",
        "scope": "Pool of Radiance inline-string (0x80) payloads read with a GoldBox 6-bit "
                 "codec documented for other titles",
        "codec_sources": CODEC_SOURCES,
        "input": {
            "census_file": "por_ecl_strings.json",
            "census_sha256": census_sha,
            "census_schema": census["schema"],
            "census_version": census["version"],
            "census_status": census["status"],
        },
        "candidate_decoding": "opt-in" if decode_candidates else "off",
        "acceptance_gate": {"accepted": False, "requires": ACCEPTANCE_REQUIRES},
        "summary": summary,
        "strings": records,
        "not_claimed": NOT_CLAIMED,
    }
    return result, faults


def render_report(result: dict) -> str:
    s = result["summary"]
    lines = [
        "# Pool of Radiance 6-bit codec candidates: counts only",
        "",
        "Status: **%s** (acceptance: %s). `playable: false`." % (result["status"], result["acceptance"]),
        "Candidate decoding: %s. This report holds counts only; the JSON holds raw bytes and text." %
        result["candidate_decoding"],
        "",
        "## Counts",
        "",
        "| Measure | Value |",
        "|---|---|",
        "| frames (census, all framings) | %d |" % s["frames"],
        "| unique operands | %d |" % s["unique_operands"],
        "| zero-length payloads | %d |" % s["zero_length_payloads"],
        "| payloads containing a 6-bit zero | %d |" % s["payloads_with_zero_value"],
        "| zero followed by a nonzero value | %d |" % s["zero_values_followed_by_nonzero"],
        "| engine-terminator vs skip-zero disagree | %d |" % s["rules_disagree"],
        "| frames with nonzero partial trailing value | %d |" % s["nonzero_partial_value"],
        "| frames with characters outside the standard set (diagnostic) | %s |" %
        ("not requested" if s["frames_with_nonstandard_characters"] is None
         else s["frames_with_nonstandard_characters"]),
        "| same operand, payload differs across framings | %d |" %
        s["same_operand_payload_differs_across_framings"],
        "| payload hash or unpacker faults | %d |" % s["payload_hash_or_unpacker_faults"],
        "",
        "## Frames by framing status",
        "",
    ]
    for key, value in s["frames_by_framing_status"].items():
        lines.append("- %s: %d" % (key, value))
    lines += ["", "## Frames by candidate state", ""]
    for key, value in s["frames_by_candidate_state"].items():
        lines.append("- %s: %d" % (key, value))
    lines += ["", "## Acceptance requires", ""]
    for item in result["acceptance_gate"]["requires"]:
        lines.append("- " + item)
    lines += ["", "## Not claimed", ""]
    for item in result["not_claimed"]:
        lines.append("- " + item)
    return "\n".join(lines) + "\n"


def write_outputs(result: dict, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    (out / OUT_JSON).write_text(json.dumps(result, indent=2, sort_keys=True) + "\n",
                                encoding="utf-8", newline="\n")
    (out / OUT_REPORT).write_text(render_report(result), encoding="utf-8", newline="\n")


def run(census_path: Path, out: Path, decode_candidates: bool) -> tuple[dict, int]:
    census_path = Path(census_path)
    try:
        validate_output_dir(census_path.parent, out)
    except PorSourceError as exc:
        raise CandidateError(str(exc))
    census, census_sha = load_census(census_path)
    result, faults = build_result(census, census_sha, decode_candidates)
    write_outputs(result, out)
    if _sha(census_path.read_bytes()) != census_sha:
        raise CandidateError("census changed during the run; outputs are not trustworthy")
    return result, (1 if faults else 0)


def main(argv: Optional[list[str]] = None) -> int:
    ap = argparse.ArgumentParser(
        description="Opt-in GoldBox 6-bit codec candidates for PoR 0x80 payloads. "
                    "Every result is hypothesis-unverified.")
    ap.add_argument("--census", default=str(DEFAULT_CENSUS),
                    help="por_ecl_strings.json from tools/por_ecl_strings.py (read-only)")
    ap.add_argument("-o", "--out", default=str(DEFAULT_OUT),
                    help="output folder (outside the census folder; under data/ inside the repo)")
    ap.add_argument("--decode-candidates", action="store_true",
                    help="emit candidate text (labelled hypothesis-unverified); off by default")
    args = ap.parse_args(argv)
    try:
        result, code = run(Path(args.census), Path(args.out), args.decode_candidates)
    except CandidateError as exc:
        print("por_ecl_codec_candidates: error: %s" % exc, file=sys.stderr)
        return 2
    s = result["summary"]
    print("wrote %s and %s (%s, acceptance=%s; %d frames; %d candidates emitted)"
          % (Path(args.out) / OUT_JSON, Path(args.out) / OUT_REPORT, STATUS,
             ACCEPTANCE, s["frames"], s["frames_by_candidate_state"].get("emitted", 0)))
    return code


if __name__ == "__main__":
    sys.exit(main())
