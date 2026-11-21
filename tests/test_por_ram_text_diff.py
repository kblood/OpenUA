"""Tests for tools/por_ram_text_diff.py (RAM text diff, observation only).

All inputs are synthetic: 1 MiB dumps built in the test, and a fake ``ECL2.DAX``
built in the test with a hand-made ECL block whose PRINT (0x11) operands carry
0x80 payloads encoded by an inverse 6-bit encoder written here. No retail file is
read. Outputs go to tmp_path. Nothing is written under the repository.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_ram_text_diff as d  # noqa: E402
import por_ecl_text_diagnostic as diag  # noqa: E402
import por_ecl_strings as ps  # noqa: E402
import por_ecl as pe  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
DUMP = d.DUMP_SIZE

# --------------------------------------------------------------------------
# Inverse 6-bit encoder (the test's own; inverse of the PoR codec)
# --------------------------------------------------------------------------


def value_of(ch: str) -> int:
    """Inverse of char_of: 'A'..'_' (0x41..0x5F) -> 1..31; ' '..'?' (0x20..0x3F) -> 32..63."""
    c = ord(ch)
    if 0x41 <= c <= 0x5F:
        return c - 0x40
    if 0x20 <= c <= 0x3F:
        return c
    raise ValueError("not representable by the codec: %r" % ch)


def pack(values: list[int]) -> bytes:
    """Pack 6-bit values MSB-first. Pads with zero values to a multiple of four so the
    byte count gives exactly len(values) decoded values (no dropped tail bits)."""
    vals = list(values)
    while len(vals) % 4:
        vals.append(0)
    bits = "".join(format(v, "06b") for v in vals)
    assert len(bits) % 8 == 0
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


def enc(text: str) -> bytes:
    return pack([value_of(c) for c in text])


def enc_values(values: list[int]) -> bytes:
    return pack(values)


# --------------------------------------------------------------------------
# Fake ECL DAX (literal-only RLE, hand-built block)
# --------------------------------------------------------------------------


def rle_literal(raw: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks: list[tuple[int, bytes]]) -> bytes:
    toc = bytearray()
    data = bytearray()
    off = 0
    for bid, raw in blocks:
        comp = rle_literal(raw)
        toc.append(bid)
        toc += off.to_bytes(4, "little")
        toc += len(raw).to_bytes(2, "little")
        toc += len(comp).to_bytes(2, "little")
        data += comp
        off += len(comp)
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


def make_block(payloads: list[bytes]) -> bytes:
    """ECL block: 22-byte header (magic 0x1388, five segment 0x0101 pointers), then one
    PRINT (0x11) per payload: opcode, operand 0x80 with high = byte count, payload."""
    header = b"\x88\x13" + (b"\x01\x01\x00\x00" * 5)
    body = b"".join(bytes([0x11, 0x80, len(p)]) + p for p in payloads)
    return header + body


def make_install(tmp: Path, blocks: list[tuple[int, bytes]], name: str = "ECL2.DAX") -> Path:
    install = tmp / "install"
    install.mkdir(parents=True, exist_ok=True)
    (install / name).write_bytes(make_dax(blocks))
    return install


TEXT_A = "THE DRAGON ATTACKS YOU"
TEXT_B = "YOU FIND 1 GOLD PIECE"
TEXT_C = "A DOOR OPENS TO THE NORTH!"
PAYLOADS = [enc(TEXT_A), enc(TEXT_B), enc(TEXT_C)]
BLOCK_ID = 20


def standard_install(tmp: Path) -> Path:
    return make_install(tmp, [(BLOCK_ID, make_block(PAYLOADS))])


def plant_dump(plants: dict[int, bytes]) -> bytes:
    arr = bytearray(DUMP)
    for off, b in plants.items():
        arr[off:off + len(b)] = b
    return bytes(arr)


def write(path: Path, data: bytes) -> Path:
    path.write_bytes(data)
    return path


def run_main(argv: list[str]) -> int:
    return d.main(argv)


def base_argv(before: Path, after: Path, install: Path, extra: list[str] | None = None) -> list[str]:
    argv = ["--before", str(before), "--after", str(after), "--install", str(install),
            "--area", "2", "--block", str(BLOCK_ID)]
    return argv + (extra or [])


def load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def payload_by_text(doc_or_payloads, text: str) -> dict:
    plist = doc_or_payloads["payloads"] if isinstance(doc_or_payloads, dict) else doc_or_payloads
    for p in plist:
        if p["candidates"]["6bit-zero-skip"] == text:
            return p
    raise AssertionError("no payload decodes to %r" % text)


# --------------------------------------------------------------------------
# Codec and candidates
# --------------------------------------------------------------------------


@pytest.mark.parametrize("text", [
    TEXT_A, TEXT_B, TEXT_C, "0123456789", " !\"#$%&'()*+,-./:;<=>?",
    "ABCDEFGHIJKLMNOPQRSTUVWXYZ[\\]^_", "X",
])
def test_inverse_encoder_round_trips_through_decode_payload(text):
    payload = enc(text)
    assert diag.decode_payload(payload)["text"] == text


def test_candidates_zero_skip_and_stop_at_zero_differ_only_with_an_interior_zero():
    payload = enc_values([1, 2, 0, 3])  # 'A', 'B', zero, 'C' (exactly four values)
    cand = d.candidates(payload)
    assert cand["6bit-zero-skip"] == "ABC"
    assert cand["6bit-stop-at-zero"] == "AB"
    plain = enc(TEXT_A)
    cand2 = d.candidates(plain)
    assert cand2["6bit-zero-skip"] == cand2["6bit-stop-at-zero"] == TEXT_A


def test_candidates_agree_with_por_ecl_six_bit_split():
    payload = enc_values([1, 0, 33, 40, 0, 2, 5, 63])
    vals = pe.por_6bit_values(payload)
    assert [pe.por_char(v) for v in vals if v] == [ord(c) for c in d.candidates(payload)["6bit-zero-skip"]]


def test_distinct_decodes_collapse_identical_variants():
    p = {"candidates": {"6bit-zero-skip": TEXT_A, "6bit-stop-at-zero": TEXT_A}}
    assert d.distinct_decodes(p) == [("6bit-zero-skip", TEXT_A)]


# --------------------------------------------------------------------------
# Runs
# --------------------------------------------------------------------------


def test_find_runs_respects_min_len_and_newline_option():
    data = b"\x00" + b"ABCDEFG" + b"\x00" + b"ABCDEFGH" + b"\x01AB\r\nCDEFGHIJ"
    short = d.find_runs(data, 8, False)
    assert [r for _, r in short] == [b"ABCDEFGH", b"CDEFGHIJ"]
    assert [o for o, _ in short] == [9, 22]
    assert [r for _, r in d.find_runs(data, 7, False)][0] == b"ABCDEFG"
    with_nl = d.find_runs(data, 8, True)
    assert b"AB\r\nCDEFGHIJ" in [r for _, r in with_nl]
    assert b"AB\r\nCDEFGHIJ" not in [r for _, r in short]


def test_classify_splits_unchanged_moved_and_fresh():
    before = plant_dump({1000: TEXT_B.encode(), 500: TEXT_C.encode()})
    after = plant_dump({2000: TEXT_B.encode(), 3000: b"HELLO THERE TRAVELLER", 500: TEXT_C.encode()})
    cls = d.classify_changes(before, after, 8, False)
    assert cls["unchanged_runs"] == 1  # TEXT_C at 500 is identical in both dumps
    by_off = {r["offset"]: r for r in cls["changed"]}
    assert set(by_off) == {2000, 3000}
    assert by_off[2000]["moved_from"] == 1000
    assert by_off[3000]["moved_from"] is None


def test_changed_offset_run_with_no_other_copy_is_fresh():
    before = plant_dump({100: b"OLD TEXT IN THIS PLACE"})
    after = plant_dump({100: b"NEW TEXT IN THIS PLACE"})
    cls = d.classify_changes(before, after, 8, False)
    assert len(cls["changed"]) == 1
    assert cls["changed"][0]["moved_from"] is None
    assert cls["changed"][0]["text"] == "NEW TEXT IN THIS PLACE"


# --------------------------------------------------------------------------
# Matching and verdicts (end to end through main)
# --------------------------------------------------------------------------


def test_exact_match_verdict(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: TEXT_A.encode("ascii")}))
    out = tmp_path / "out"
    rc = run_main(base_argv(before, after, install,
                            ["--out-json", str(out / "r.json"), "--out-md", str(out / "r.md")]))
    assert rc == 0
    doc = load_json(out / "r.json")
    assert doc["verdict"]["result"] == "exact-match-found"
    assert doc["verdict"]["codec_status"] == "hypothesis"
    assert doc["verdict"]["threshold_met"] is False
    assert doc["summary"]["changed_runs"] == 1
    run = doc["new_runs"][0]
    hit = run["matches"][0]
    assert hit["kind"] == "exact" and hit["weaker"] is False
    assert hit["decoded_text"] == TEXT_A
    assert hit["variant"] == "6bit-zero-skip"
    assert hit["payload_index"] == payload_by_text(doc, TEXT_A)["index"]
    assert doc["playable"] is False and doc["accepted"] is False


def test_case_insensitive_only_verdict(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: TEXT_B.lower().encode()}))
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install, ["--out-json", str(out / "r.json")])) == 0
    doc = load_json(out / "r.json")
    assert doc["verdict"]["result"] == "case-insensitive-only"
    assert doc["verdict"]["exact_hits"] == 0 and doc["verdict"]["case_insensitive_hits"] >= 1
    hit = doc["new_runs"][0]["matches"][0]
    assert hit["kind"] == "case-insensitive" and hit["weaker"] is True
    assert hit["decoded_text"] == TEXT_B


def test_none_verdict_and_unmatched_run(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: b"HELLO THERE TRAVELLER"}))
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install, ["--out-json", str(out / "r.json")])) == 0
    doc = load_json(out / "r.json")
    assert doc["verdict"]["result"] == "none"
    assert doc["summary"]["runs_without_match"] == 1
    assert doc["new_runs"][0]["matches"] == []


def test_run_contained_in_decode_matches_with_its_length_as_overlap(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    # The RAM run is a 10-character slice of the decoded string.
    after = write(tmp_path / "after.bin", plant_dump({4096: TEXT_A[4:14].encode()}))
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install, ["--out-json", str(out / "r.json")])) == 0
    doc = load_json(out / "r.json")
    assert doc["verdict"]["result"] == "exact-match-found"
    assert doc["new_runs"][0]["matches"][0]["overlap"] == 10


def test_decode_contained_in_run_matches_with_decode_length_as_overlap(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: b"xx" + TEXT_A.encode() + b"yy"}))
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install, ["--out-json", str(out / "r.json")])) == 0
    doc = load_json(out / "r.json")
    assert doc["verdict"]["result"] == "exact-match-found"
    assert doc["new_runs"][0]["matches"][0]["overlap"] == len(TEXT_A)


def test_min_overlap_option_blocks_a_short_containment(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: TEXT_A[4:14].encode()}))  # 10 chars
    out_a = tmp_path / "a"
    out_b = tmp_path / "b"
    assert run_main(base_argv(before, after, install,
                              ["--out-json", str(out_a / "r.json"), "--min-overlap", "12"])) == 0
    assert load_json(out_a / "r.json")["verdict"]["result"] == "none"
    assert run_main(base_argv(before, after, install, ["--out-json", str(out_b / "r.json")])) == 0
    assert load_json(out_b / "r.json")["verdict"]["result"] == "exact-match-found"


def test_moved_and_changed_runs_are_reported_separately(tmp_path):
    install = standard_install(tmp_path)
    old = b"HELLO THERE TRAVELLER"
    before = write(tmp_path / "before.bin", plant_dump({1000: old, 500: TEXT_C.encode()}))
    after = write(tmp_path / "after.bin", plant_dump({2000: old, 3000: TEXT_A.encode(),
                                                      500: TEXT_C.encode()}))
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install, ["--out-json", str(out / "r.json")])) == 0
    doc = load_json(out / "r.json")
    moved = {r["offset"]: r for r in doc["moved_runs"]}
    fresh = {r["offset"]: r for r in doc["new_runs"]}
    assert set(moved) == {2000} and moved[2000]["moved_from"] == 1000
    assert set(fresh) == {3000} and fresh[3000]["moved_from"] is None
    assert doc["summary"]["unchanged_runs"] == 1
    assert doc["verdict"]["result"] == "exact-match-found"


def test_only_new_runs_are_matched_not_unchanged_ones(tmp_path):
    install = standard_install(tmp_path)
    same = plant_dump({700: TEXT_A.encode()})
    before = write(tmp_path / "before.bin", same)
    after = write(tmp_path / "after.bin", same)
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install, ["--out-json", str(out / "r.json")])) == 0
    doc = load_json(out / "r.json")
    assert doc["verdict"]["result"] == "none"
    assert doc["summary"]["changed_runs"] == 0 and doc["summary"]["unchanged_runs"] == 1


def test_adapter_matches_census_walk(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({}))
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install, ["--out-json", str(out / "r.json")])) == 0
    doc = load_json(out / "r.json")
    census, _code = ps.census(install, tmp_path / "census")
    # The census lists a payload once per framing; the tool keeps one record per offset.
    want = sorted({(f["operand_offset"], f["payload_sha256"]) for f in census["string_frames"]
                   if f["archive"] == "ECL2.DAX" and f["toc_index"] == 0})
    got = sorted((p["operand_offset"], p["payload_sha256"]) for p in doc["payloads"])
    assert got == want and len(got) == 3
    assert {tuple(p["framings"]) for p in doc["payloads"]} <= {("conservative", "spec-menus"),
                                                              ("conservative",), ("spec-menus",)}


def test_repeated_block_id_is_refused(tmp_path):
    install = make_install(tmp_path, [(BLOCK_ID, make_block(PAYLOADS)),
                                      (BLOCK_ID, make_block(PAYLOADS[:1]))])
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({}))
    assert run_main(base_argv(before, after, install)) == 2


# --------------------------------------------------------------------------
# Refusals
# --------------------------------------------------------------------------


def test_missing_dump_is_refused(tmp_path, capsys):
    install = standard_install(tmp_path)
    after = write(tmp_path / "after.bin", plant_dump({}))
    rc = run_main(base_argv(tmp_path / "nope.bin", after, install))
    assert rc == 2
    assert "before dump not found" in capsys.readouterr().err


def test_unexpected_dump_size_is_refused_unless_allowed(tmp_path, capsys):
    install = standard_install(tmp_path)
    small = write(tmp_path / "small.bin", b"A" * 4096)
    assert run_main(base_argv(small, small, install)) == 2
    assert "expected 1048576" in capsys.readouterr().err
    assert run_main(base_argv(small, small, install, ["--allow-size"])) == 0


def test_mismatched_dump_sizes_are_refused_even_with_allow_size(tmp_path, capsys):
    install = standard_install(tmp_path)
    a = write(tmp_path / "a.bin", b"A" * 4096)
    b = write(tmp_path / "b.bin", b"A" * 8192)
    assert run_main(base_argv(a, b, install, ["--allow-size"])) == 2
    assert "differ in size" in capsys.readouterr().err


def test_area_and_block_out_of_range_are_refused(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({}))
    argv = base_argv(before, after, install)
    bad_area = list(argv)
    bad_area[bad_area.index("--area") + 1] = "9"
    assert run_main(bad_area) == 2
    bad_block = list(argv)
    bad_block[bad_block.index("--block") + 1] = "300"
    assert run_main(bad_block) == 2


def test_missing_block_and_missing_archive_are_refused(tmp_path, capsys):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({}))
    argv = base_argv(before, after, install)
    no_block = list(argv)
    no_block[no_block.index("--block") + 1] = "99"
    assert run_main(no_block) == 2
    assert "no TOC entry with block id 99" in capsys.readouterr().err
    empty = tmp_path / "empty-install"
    empty.mkdir()
    assert run_main(base_argv(before, after, empty)) == 2
    assert "not found in the install" in capsys.readouterr().err


def test_output_inside_install_is_refused_and_nothing_written(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({}))
    target = install / "leak.json"
    assert run_main(base_argv(before, after, install, ["--out-json", str(target)])) == 2
    assert not target.exists()


def test_output_inside_repo_but_outside_data_is_refused(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({}))
    target = REPO / "tests" / "_should_never_exist_por_ram_text_diff.json"
    assert run_main(base_argv(before, after, install, ["--out-json", str(target)])) == 2
    assert not target.exists()


def test_output_path_that_is_an_input_dump_is_refused(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({}))
    before_sha = sha_file(before)
    assert run_main(base_argv(before, after, install, ["--out-json", str(before)])) == 2
    assert sha_file(before) == before_sha


# --------------------------------------------------------------------------
# Determinism, no-write, and output discipline
# --------------------------------------------------------------------------


def test_outputs_are_deterministic_and_hold_no_absolute_paths(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: TEXT_A.encode()}))
    texts = []
    for name in ("one", "two"):
        out = tmp_path / name
        assert run_main(base_argv(before, after, install,
                                  ["--out-json", str(out / "r.json"),
                                   "--out-md", str(out / "r.md")])) == 0
        texts.append(((out / "r.json").read_bytes(), (out / "r.md").read_bytes()))
    assert texts[0] == texts[1]
    blob = texts[0][0].decode("utf-8")
    assert str(tmp_path) not in blob
    assert tmp_path.as_posix() not in blob


def test_inputs_and_install_are_not_modified(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: TEXT_A.encode()}))
    shas = [sha_file(before), sha_file(after), sha_file(install / "ECL2.DAX")]
    assert run_main(base_argv(before, after, install,
                              ["--out-json", str(tmp_path / "o" / "r.json")])) == 0
    assert [sha_file(before), sha_file(after), sha_file(install / "ECL2.DAX")] == shas
    assert sorted(p.name for p in install.iterdir()) == ["ECL2.DAX"]


def test_markdown_caps_plaintext_at_120_characters_and_json_keeps_it(tmp_path):
    install = standard_install(tmp_path)
    long_run = ("QZ" * 150).encode()  # 300 printable characters, matches nothing
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: long_run}))
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install,
                              ["--out-json", str(out / "r.json"), "--out-md", str(out / "r.md")])) == 0
    md = (out / "r.md").read_text(encoding="utf-8")
    doc = load_json(out / "r.json")
    full = long_run.decode("ascii")
    assert full not in md
    assert full[:120] in md
    assert full[:121] not in md
    assert doc["new_runs"][0]["text"] == full
    assert "300 chars; 120 shown" in md


def test_markdown_holds_no_payload_bytes(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: b"NOTHING HERE AT ALL"}))
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install,
                              ["--out-json", str(out / "r.json"), "--out-md", str(out / "r.md")])) == 0
    md = (out / "r.md").read_text(encoding="utf-8")
    for p in PAYLOADS:
        assert p.hex() not in md


def test_stdout_prints_counts_and_verdict_only(tmp_path, capsys):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({4096: TEXT_A.encode()}))
    assert run_main(base_argv(before, after, install)) == 0
    out = capsys.readouterr().out
    assert "verdict exact-match-found" in out
    assert TEXT_A not in out


def test_schema_and_status_fields(tmp_path):
    install = standard_install(tmp_path)
    before = write(tmp_path / "before.bin", plant_dump({}))
    after = write(tmp_path / "after.bin", plant_dump({}))
    out = tmp_path / "out"
    assert run_main(base_argv(before, after, install, ["--out-json", str(out / "r.json")])) == 0
    doc = load_json(out / "r.json")
    assert doc["schema"] == "openua.por-ram-text-diff"
    assert doc["version"] == 1
    assert doc["status"] == "observation-only"
    assert doc["playable"] is False and doc["accepted"] is False
    assert doc["verdict"]["result"] == "none"
    assert doc["inputs"]["before"]["file"] == "before.bin"
    assert {u["code"] for u in doc["unresolved"]} == set(d.UNRESOLVED)
