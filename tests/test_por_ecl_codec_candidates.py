"""Tests for tools/por_ecl_codec_candidates.py (GoldBox 6-bit codec candidates for PoR 0x80).

Vector provenance, stated once so no test reads as Pool of Radiance validation:

  * OTHER-TITLE VECTORS. The byte vectors below come from GoldBox
    docs/engine/research/decompile-ovr008-ecl-strings.md ("Verification"). That doc
    is COAB (Curse of the Azure Bonds) ovr008 arithmetic. They pin the ARITHMETIC of
    the documented codec. They cannot validate Pool of Radiance text, its framing,
    or its string table, and no test here claims that they do.
  * DOC RULES. The inflate and deflate ranges are stated in the same doc and in
    GoldBox packages/engine/src/ecl/disassemble.ts. They are rules, not byte vectors.
  * SYNTHETIC. Census fixtures are built by the test-only writer below.
  * RETAIL SNAPSHOT (optional). When data/work/por-ecl-strings/retail/por_ecl_strings.json
    exists, one test pins the 2026-11-17 census counts. That is a regression snapshot
    of this repo's own census, not an independent check of PoR's string format.
"""
import hashlib
import json
import os
import random
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl_codec_candidates as pc  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
RETAIL_CENSUS = REPO_ROOT / "data" / "work" / "por-ecl-strings" / "retail" / "por_ecl_strings.json"

# OTHER-TITLE vector (COAB ovr008 doc). Not Pool of Radiance.
COAB_TEXT = "A BATTLE BEGINS"
COAB_BYTES = bytes.fromhex("06 00 81 51 43 05 80 21 47 24 e4 c0")
COAB_VALUES = [1, 32, 2, 1, 20, 20, 12, 5, 32, 2, 5, 7, 9, 14, 19, 0]
# OTHER-TITLE vector (COAB ovr008 doc): "ABCD" packs to 04 20 c4, buffer pad 00.
COAB_ABCD_BYTES = bytes.fromhex("04 20 c4 00")


# ---- synthetic census writer (test-only) ----------------------------------

def payload_for(text: str) -> bytes:
    """Pack text with a terminator value and right padding, as a census payload."""
    return pc.pack_six_bit(pc.encode_text(text) + [0])


def make_frame(index: int, payload: bytes, *, framing="spec-menus",
               framing_status="spec-menu-frame", declared=None, sha=None) -> dict:
    frame_id = "ECL9.DAX/toc%d/%s/0x%04X" % (index, framing, 0x100 + index)
    return {
        "frame_id": frame_id,
        "archive": "ECL9.DAX",
        "toc_index": index,
        "block_id": 40 + index,
        "source_sha256": "ab" * 32,
        "decoded_sha256": "cd" * 32,
        "framing": framing,
        "framing_status": framing_status,
        "opcode": "0x80",
        "mnemonic": "PRINT",
        "instruction_index": index,
        "instruction_offset": 0x20 + index,
        "instruction_complete": True,
        "operand_kind": "operand",
        "operand_slot": 1,
        "operand_offset": 0x100 + index,
        "operand_total_length": 2 + len(payload),
        "declared_length": len(payload) if declared is None else declared,
        "payload_offset": 0x102 + index,
        "payload_length": len(payload),
        "payload_hex": payload.hex(),
        "payload_base64": "",
        "payload_sha256": sha or hashlib.sha256(payload).hexdigest(),
        "raw_size": 100,
        "comp_size": 50,
        "data_offset": 0,
        "source_sha256_file": "",
        "zero_length": len(payload) == 0,
    }


def census_doc(frames, **over) -> dict:
    doc = {
        "schema": "openua.por-ecl-strings",
        "version": 1,
        "status": "census-only",
        "playable": False,
        "string_frames": frames,
        "skipped_frames": [],
        "diagnostics": [],
        "not_claimed": [],
        "summary": {},
        "archives": [],
        "scope": "synthetic",
        "classification_basis": "synthetic",
        "tool": "test",
    }
    doc.update(over)
    return doc


def write_census(path: Path, doc: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return path


def sample_frames():
    return [
        make_frame(1, payload_for("HELLO THERE")),
        make_frame(2, payload_for("PRESS ON")),
        make_frame(3, b"", framing="before-first-menu", framing_status="before-first-menu"),
    ]


# ---- OTHER-TITLE vectors: codec arithmetic --------------------------------

def test_other_title_vector_coab_unpacks_and_decodes():
    # OTHER TITLE (COAB ovr008 doc). Arithmetic only.
    values = pc.unpack_bitstream(COAB_BYTES)
    assert values == COAB_VALUES
    assert pc.unpack_quartets(COAB_BYTES) == values
    engine_text, term = pc.decode_engine_terminator(values)
    assert (engine_text, term) == (COAB_TEXT, 15)
    assert pc.decode_coab_skip_zero(values) == COAB_TEXT


def test_other_title_vector_coab_packs_to_documented_bytes():
    # OTHER TITLE (COAB ovr008 doc). Packing the text plus its terminator reproduces the bytes.
    assert pc.pack_six_bit(pc.encode_text(COAB_TEXT) + [0]) == COAB_BYTES


def test_other_title_vector_abcd_packs_and_decodes():
    # OTHER TITLE (COAB ovr008 doc). The documented 4-byte buffer is 3 bytes plus a 00 pad.
    assert pc.pack_six_bit([1, 2, 3, 4]) == COAB_ABCD_BYTES[:3]
    values = pc.unpack_bitstream(COAB_ABCD_BYTES)
    assert values == [1, 2, 3, 4, 0]
    assert pc.decode_engine_terminator(values) == ("ABCD", 4)
    assert pc.decode_coab_skip_zero(values) == "ABCD"


def test_doc_rule_inflate_ranges_are_not_vectors():
    # DOC RULE (inflate, stated in the COAB doc and in disassemble.ts). Not a byte vector.
    assert pc.char_of(1) == "A"
    assert pc.char_of(26) == "Z"
    assert pc.char_of(27) == "["
    assert pc.char_of(31) == "_"
    assert pc.char_of(32) == " "
    assert pc.char_of(63) == "?"


def test_doc_rule_at_sign_and_lowercase_have_no_code():
    # DOC RULE: '@' (64) deflates to 0, which is the terminator in the engine reading, so
    # the tool refuses it. Lowercase is refused rather than folded. Not a byte vector.
    with pytest.raises(pc.CandidateError):
        pc.encode_text("@")
    with pytest.raises(pc.CandidateError):
        pc.encode_text("a")


def test_quartet_and_bitstream_unpackers_agree_on_every_length():
    rng = random.Random(20261117)
    for n in range(0, 41):
        for _ in range(40):
            payload = bytes(rng.randrange(256) for _ in range(n))
            values = pc.unpack_bitstream(payload)
            assert values == pc.unpack_quartets(payload)
            assert len(values) == (8 * n) // 6


def test_pack_unpack_round_trip_for_printable_codec_text():
    text = "THE UNDEAD ARE CROSSING THE RIVER, 2 TO 1!"
    values = pc.encode_text(text) + [0]
    payload = pc.pack_six_bit(values)
    assert pc.unpack_bitstream(payload)[: len(values)] == values


# ---- framing rivals on a single payload -----------------------------------

def test_interior_zero_makes_the_two_readings_disagree():
    payload = pc.pack_six_bit([1, 0, 2, 0])  # 'A', then 0, then 'B'
    values = pc.unpack_bitstream(payload)
    record, faults = pc.analyse_frame(make_frame(5, payload), decode_candidates=True)
    assert faults == []
    assert pc.decode_engine_terminator(values) == ("A", 1)
    assert pc.decode_coab_skip_zero(values) == "AB"
    assert record["rules"]["rules_agree"] is False
    assert "terminator-vs-skip-zero-disagree" in record["unresolved_reasons"]
    assert record["candidate"]["state"] == "withheld"
    assert record["candidate"]["text"] is None


def test_nonzero_after_terminator_is_flagged_and_withheld():
    payload = pc.pack_six_bit([1, 0, 2])
    record, _ = pc.analyse_frame(make_frame(6, payload), decode_candidates=True)
    assert record["nonzero_after_terminator"] is True
    assert record["candidate"]["state"] == "withheld"


def test_zero_tail_only_is_padding_and_candidate_is_emitted():
    payload = payload_for("HI")
    record, _ = pc.analyse_frame(make_frame(7, payload), decode_candidates=True)
    assert record["zero_tail_only"] is True
    assert record["nonzero_after_terminator"] is False
    assert record["rules"]["rules_agree"] is True
    assert record["candidate"]["state"] == "emitted"
    assert record["candidate"]["text"] == "HI"


def test_nonzero_partial_trailing_value_is_reported():
    # One byte 0x05 gives one six-bit value (1) and two leftover bits of value 1.
    record, _ = pc.analyse_frame(make_frame(8, bytes([0x05])), decode_candidates=False)
    assert record["six_bit_values"] == 1
    assert record["leftover_bits"] == 2
    assert "nonzero-partial-value" in record["unresolved_reasons"]
    clean, _ = pc.analyse_frame(make_frame(9, bytes([0x04])), decode_candidates=False)
    assert "nonzero-partial-value" not in clean["unresolved_reasons"]


def test_zero_length_payload_is_kept_not_dropped():
    record, _ = pc.analyse_frame(
        make_frame(10, b"", framing="before-first-menu", framing_status="before-first-menu"),
        decode_candidates=True)
    assert record["declared_length"] == 0
    assert record["candidate"]["state"] == "no-payload"
    assert "zero-length-payload" in record["unresolved_reasons"]


def test_framing_status_is_carried_as_an_unresolved_reason():
    record, _ = pc.analyse_frame(make_frame(11, payload_for("X")), decode_candidates=False)
    assert "framing-spec-menu-frame" in record["unresolved_reasons"]
    assert "no-pool-of-radiance-oracle" in record["unresolved_reasons"]


def test_payload_hash_mismatch_is_a_fault_not_a_silent_pass():
    frame = make_frame(12, payload_for("OK"), sha="00" * 32)
    _, faults = pc.analyse_frame(frame, decode_candidates=False)
    assert any(f.startswith("payload-hash-mismatch") for f in faults)


# ---- census input and the acceptance gate ---------------------------------

def test_default_run_writes_no_decoded_text(tmp_path, capsys):
    census = write_census(tmp_path / "src" / "census.json", census_doc(sample_frames()))
    out = tmp_path / "out"
    assert pc.main(["--census", str(census), "-o", str(out)]) == 0
    text = (out / pc.OUT_JSON).read_text(encoding="utf-8")
    report = (out / pc.OUT_REPORT).read_text(encoding="utf-8")
    for needle in ("HELLO THERE", "PRESS ON"):
        assert needle not in text
        assert needle not in report
    data = json.loads(text)
    assert all(r["candidate"]["state"] in ("not-requested", "no-payload") for r in data["strings"])
    assert all(r["candidate"]["text"] is None for r in data["strings"])
    assert data["summary"]["frames_with_nonstandard_characters"] is None
    assert "not requested" in report


def test_opt_in_run_emits_candidates_labelled_unverified(tmp_path):
    census = write_census(tmp_path / "src" / "census.json", census_doc(sample_frames()))
    out = tmp_path / "out"
    assert pc.main(["--census", str(census), "-o", str(out), "--decode-candidates"]) == 0
    data = json.loads((out / pc.OUT_JSON).read_text(encoding="utf-8"))
    texts = {r["candidate"]["text"] for r in data["strings"] if r["candidate"]["text"]}
    assert texts == {"HELLO THERE", "PRESS ON"}
    for r in data["strings"]:
        assert r["status"] == "hypothesis-unverified"
        if r["candidate"]["text"] is not None:
            assert r["candidate"]["status"] == "hypothesis-unverified"


def test_acceptance_gate_never_accepts_in_either_mode(tmp_path):
    census = write_census(tmp_path / "src" / "census.json", census_doc(sample_frames()))
    for flag in ([], ["--decode-candidates"]):
        out = tmp_path / ("out" + ("-opt" if flag else ""))
        assert pc.main(["--census", str(census), "-o", str(out)] + flag) == 0
        data = json.loads((out / pc.OUT_JSON).read_text(encoding="utf-8"))
        assert data["status"] == "hypothesis-unverified"
        assert data["acceptance"] == "unverified"
        assert data["acceptance_gate"]["accepted"] is False
        assert data["acceptance_gate"]["requires"] == pc.ACCEPTANCE_REQUIRES
        statuses = {r["status"] for r in data["strings"]}
        assert statuses <= {"hypothesis-unverified"}
        assert {r["candidate"]["status"] for r in data["strings"]} <= {"hypothesis-unverified", None}


def test_acceptance_requires_name_the_evidence_needed():
    joined = " ".join(pc.ACCEPTANCE_REQUIRES).lower()
    assert "runtime screen" in joined or "original-runtime screen" in joined
    assert "menu" in joined
    assert "zero-length" in joined


def test_result_preserves_raw_bytes_hashes_and_offsets(tmp_path):
    frames = sample_frames()
    census = write_census(tmp_path / "src" / "census.json", census_doc(frames))
    out = tmp_path / "out"
    pc.main(["--census", str(census), "-o", str(out)])
    data = json.loads((out / pc.OUT_JSON).read_text(encoding="utf-8"))
    by_id = {r["frame_id"]: r for r in data["strings"]}
    for f in frames:
        r = by_id[f["frame_id"]]
        assert r["payload_hex"] == f["payload_hex"]
        assert hashlib.sha256(bytes.fromhex(r["payload_hex"])).hexdigest() == r["payload_sha256"]
        assert r["operand_offset"] == f["operand_offset"]
        assert r["payload_offset"] == f["payload_offset"]
        assert r["decoded_sha256"] == f["decoded_sha256"]
        assert r["source_sha256"] == f["source_sha256"]


def test_output_folder_holds_only_the_two_reports(tmp_path):
    census = write_census(tmp_path / "src" / "census.json", census_doc(sample_frames()))
    out = tmp_path / "out"
    pc.main(["--census", str(census), "-o", str(out), "--decode-candidates"])
    assert sorted(p.name for p in out.iterdir()) == sorted([pc.OUT_JSON, pc.OUT_REPORT])


def test_report_holds_counts_only_not_payload_or_text(tmp_path):
    frames = sample_frames()
    census = write_census(tmp_path / "src" / "census.json", census_doc(frames))
    out = tmp_path / "out"
    pc.main(["--census", str(census), "-o", str(out), "--decode-candidates"])
    report = (out / pc.OUT_REPORT).read_text(encoding="utf-8")
    assert frames[0]["payload_hex"] not in report
    assert "HELLO THERE" not in report


def test_runs_are_byte_identical(tmp_path):
    census = write_census(tmp_path / "src" / "census.json", census_doc(sample_frames()))
    for flag in ([], ["--decode-candidates"]):
        a = tmp_path / ("a" + ("o" if flag else ""))
        b = tmp_path / ("b" + ("o" if flag else ""))
        pc.main(["--census", str(census), "-o", str(a)] + flag)
        pc.main(["--census", str(census), "-o", str(b)] + flag)
        for name in (pc.OUT_JSON, pc.OUT_REPORT):
            assert (a / name).read_bytes() == (b / name).read_bytes()


def test_census_is_not_modified_by_a_run(tmp_path):
    census = write_census(tmp_path / "src" / "census.json", census_doc(sample_frames()))
    before = census.read_bytes()
    pc.main(["--census", str(census), "-o", str(tmp_path / "out"), "--decode-candidates"])
    assert census.read_bytes() == before


# ---- refusals --------------------------------------------------------------

@pytest.mark.parametrize("over", [
    {"schema": "something-else"},
    {"version": 2},
    {"status": "playable"},
    {"playable": True},
])
def test_refuses_census_that_is_not_the_census_contract(tmp_path, capsys, over):
    census = write_census(tmp_path / "src" / "census.json", census_doc(sample_frames(), **over))
    assert pc.main(["--census", str(census), "-o", str(tmp_path / "out")]) == 2
    assert not (tmp_path / "out").exists()


def test_refuses_census_that_is_not_json(tmp_path, capsys):
    census = tmp_path / "src" / "census.json"
    census.parent.mkdir(parents=True, exist_ok=True)
    census.write_text("not json", encoding="utf-8")
    assert pc.main(["--census", str(census), "-o", str(tmp_path / "out")]) == 2


def test_refuses_output_inside_the_census_folder(tmp_path, capsys):
    census = write_census(tmp_path / "src" / "census.json", census_doc(sample_frames()))
    assert pc.main(["--census", str(census), "-o", str(census.parent)]) == 2
    assert pc.main(["--census", str(census), "-o", str(census.parent / "sub")]) == 2
    assert json.loads(census.read_text(encoding="utf-8"))["schema"] == "openua.por-ecl-strings"


def test_refuses_output_in_the_repo_outside_data(tmp_path, capsys):
    census = write_census(tmp_path / "src" / "census.json", census_doc(sample_frames()))
    target = REPO_ROOT / "tools" / "_should_not_exist_codec_candidates"
    assert pc.main(["--census", str(census), "-o", str(target)]) == 2
    assert not target.exists()


def test_refuses_missing_census(tmp_path, capsys):
    assert pc.main(["--census", str(tmp_path / "nope.json"), "-o", str(tmp_path / "out")]) == 2


# ---- retail snapshot (optional; skipped when the local census is absent) ---

@pytest.mark.skipif(not RETAIL_CENSUS.exists(),
                    reason="local retail census not present under data/work")
def test_retail_snapshot_counts_are_pinned_not_validated(tmp_path):
    # SNAPSHOT of this repo's 2026-11-17 census. It pins counts, not PoR's string format.
    out = tmp_path / "out"
    code = pc.main(["--census", str(RETAIL_CENSUS), "-o", str(out)])
    assert code == 0
    s = json.loads((out / pc.OUT_JSON).read_text(encoding="utf-8"))["summary"]
    assert s["frames"] == 1841
    assert s["unique_operands"] == 1656
    assert s["zero_length_payloads"] == 145
    assert s["payloads_with_zero_value"] == 414
    assert s["zero_values_followed_by_nonzero"] == 0
    assert s["rules_disagree"] == 0
    assert s["payload_hash_or_unpacker_faults"] == 0
