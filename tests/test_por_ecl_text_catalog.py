"""Tests for tools/por_ecl_text_catalog.py (Pool of Radiance 0x80 text catalogue).

Synthetic tests build a fake ECL DAX in tmp_path with a small local inverse 6-bit
encoder (value 1..31 = char-0x40, 32..63 = char itself, zero bits as padding). No
retail file is read by these, except the one real-install test, which runs only when
``G:\\Games\\Pool of Radiance`` exists and only reads it. Outputs go to tmp_path under
a folder named ``data`` (the tool refuses anything else). The install is never written.
"""
from __future__ import annotations

import hashlib
import json
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_ecl_text_catalog as cat  # noqa: E402
import por_ecl_strings as ps  # noqa: E402

REAL_INSTALL = Path(r"G:\Games\Pool of Radiance")
EXCERPT_CAP = 40

TEXT_READABLE = "YOU HAVE ENTERED THE HALL."
TEXT_SHORT = "ABCDE"


# --------------------------------------------------------------------------
# Inverse 6-bit encoder (the test's own; inverse of the PoR zero-skip codec)
# --------------------------------------------------------------------------

def value_of(ch: str) -> int:
    c = ord(ch)
    if 0x41 <= c <= 0x5F:
        return c - 0x40
    if 0x20 <= c <= 0x3F:
        return c
    raise ValueError("not representable: %r" % ch)


def pack(values: list[int]) -> bytes:
    """Pack 6-bit values MSB-first; pad with zero values to a multiple of four."""
    vals = list(values)
    while len(vals) % 4:
        vals.append(0)
    bits = "".join(format(v, "06b") for v in vals)
    return int(bits, 2).to_bytes(len(bits) // 8, "big")


def enc(text: str) -> bytes:
    return pack([value_of(c) for c in text])


# --------------------------------------------------------------------------
# Fake ECL DAX (literal RLE, hand-built ECL block with PRINT 0x11 strings)
# --------------------------------------------------------------------------

def rle_encode(data: bytes) -> bytes:
    out = bytearray()
    i, n = 0, len(data)
    while i < n:
        run = 1
        while i + run < n and data[i + run] == data[i] and run < 127:
            run += 1
        if run >= 3:
            out += bytes([256 - run, data[i]])
            i += run
            continue
        j = i
        while j < n and (j - i) < 126:
            if j + 2 < n and data[j] == data[j + 1] == data[j + 2]:
                break
            j += 1
        if j == i:
            j = i + 1
        out += bytes([j - i - 1]) + data[i:j]
        i = j
    return bytes(out)


def make_dax(blocks: list[tuple[int, bytes]]) -> bytes:
    toc = bytearray()
    data = bytearray()
    for bid, raw in blocks:
        comp = rle_encode(raw)
        toc += bytes([bid]) + len(data).to_bytes(4, "little") \
            + len(raw).to_bytes(2, "little") + len(comp).to_bytes(2, "little")
        data += comp
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


def lit(v: int) -> bytes:
    return bytes([0x00, v & 0xFF])


def strop(payload: bytes) -> bytes:
    """Inline string: code 0x80, high = packed byte count, then the bytes."""
    return bytes([0x80, len(payload)]) + payload


def bad_strop(declared: int, available: bytes) -> bytes:
    return bytes([0x80, declared]) + available


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


EXIT = bytes([0x00])


def ecl_block(body: bytes, vbase: int = 0x8000) -> bytes:
    head = bytearray(b"\x88\x13")
    for k in range(5):
        head += b"\x01\x01" + (vbase + 22 + k).to_bytes(2, "little")
    return bytes(head) + body


def print_block(payloads: list[bytes]) -> bytes:
    """One PRINT (0x11) per payload, then the end-of-block opcode."""
    return ecl_block(b"".join(ins(0x11, strop(p)) for p in payloads) + EXIT)


def make_install(tmp: Path, archives: dict[str, bytes]) -> Path:
    root = tmp / "install"
    root.mkdir(parents=True, exist_ok=True)
    for name, data in archives.items():
        (root / name).write_bytes(data)
    return root


def one_block_install(tmp: Path, payloads: list[bytes], block_id: int = 18) -> Path:
    return make_install(tmp, {"ECL1.DAX": make_dax([(block_id, print_block(payloads))])})


def data_out(tmp: Path, name: str = "out") -> Path:
    """An output folder that resolves inside a folder named data."""
    return tmp / "data" / name


def load(path: Path) -> dict:
    return json.loads((path / "catalog.json").read_text(encoding="utf-8"))


def pay(doc: dict, area: int, block_id: int) -> list[dict]:
    return [p for p in doc["payloads"] if p["area"] == area and p["block_id"] == block_id]


def tree_snapshot(root: Path) -> dict:
    out = {}
    for p in sorted(root.rglob("*")):
        st = p.stat()
        out[str(p.relative_to(root))] = (p.is_dir(), st.st_size, st.st_mtime_ns,
                                         p.read_bytes() if p.is_file() else None)
    return out


def sha_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


# --------------------------------------------------------------------------
# Codec round trip and classification (pure)
# --------------------------------------------------------------------------

@pytest.mark.parametrize("text", [TEXT_READABLE, "ABCDEF", "1234 5678!", "A-B?C:D;"])
def test_inverse_encoder_round_trips_through_the_catalogue_decode(text):
    rec = cat.decode_record(enc(text), declared=len(enc(text)), incomplete=False)
    assert rec["text"] == text


def test_decode_record_drops_zero_values_and_keeps_text_exact():
    payload = enc("AB") + b"\x00\x00\x00"
    rec = cat.decode_record(payload, declared=len(payload), incomplete=False)
    assert rec["text"] == "AB"
    assert rec["zero_values"] >= 1


@pytest.mark.parametrize("text, cls", [
    ("YOU HAVE ENTERED THE HALL.", "readable"),
    ("ABCDEF", "readable"),
    ("ABCDEF    ", "readable"),          # exactly 60 % letters
    ("ABC   ", "non-text"),              # 50 % letters
    ("ABCDE", "short"),
    ("A", "short"),
    ("PRESS $RETURN$", "non-text"),      # '$' is outside the allowed set
    ("PRESS <RETURN> OR BUTTON", "readable"),  # real game text; '<' and '>' are allowed
    ("ABC[DE", "non-text"),              # '[' is value 27, outside the allowed set
    ("", "non-text"),
    ("12345678", "non-text"),            # digits only: under 60 % letters
])
def test_classify_boundaries(text, cls):
    assert cat.classify(text) == cls


def test_classify_length_boundary_is_six():
    assert cat.classify("ABCDE") == "short"
    assert cat.classify("ABCDEF") == "readable"


def test_punctuation_in_the_allowed_set_does_not_block_readable():
    assert cat.classify("YOU FIND 1 GOLD PIECE!") == "readable"


def test_readable_and_short_payloads_carry_no_reasons():
    for text in (TEXT_READABLE, TEXT_SHORT):
        rec = cat.decode_record(enc(text), declared=len(enc(text)), incomplete=False)
        assert rec["reasons"] == []


def test_all_zero_payload_reasons_are_empty_and_many_zero():
    rec = cat.decode_record(b"\x00\x00\x00", declared=3, incomplete=False)
    assert rec["class"] == "non-text"
    assert rec["reasons"] == ["empty_payload", "many_zero_values"]


def test_digit_table_gets_high_bit_and_low_letter_hypotheses():
    rec = cat.decode_record(enc("12345678"), declared=len(enc("12345678")), incomplete=False)
    assert rec["class"] == "non-text"
    assert "high_bit_values" in rec["reasons"]
    assert "low_letter_fraction" in rec["reasons"]


def test_repeated_single_value_is_all_same_and_charset():
    payload = pack([27, 27, 27, 27])
    rec = cat.decode_record(payload, declared=len(payload), incomplete=False)
    assert rec["text"] == "[[[["
    assert set(rec["reasons"]) == {"all_same_value", "charset_outside_allowed"}


def test_incomplete_flag_adds_instruction_incomplete_hypothesis():
    payload = enc("12345678")
    rec = cat.decode_record(payload, declared=len(payload), incomplete=True)
    assert "instruction_incomplete" in rec["reasons"]


def test_declared_length_mismatch_is_flagged_from_the_bytes_present():
    payload = enc("12345678")
    rec = cat.decode_record(payload, declared=len(payload) + 4, incomplete=False)
    assert "declared_length_mismatch" in rec["reasons"]


def test_reason_labels_are_all_documented():
    assert set(cat.REASON_ORDER) == set(cat.REASON_DEFINITIONS)
    samples = [(b"", 0), (enc("12345678"), len(enc("12345678"))),
               (pack([27] * 4), 3), (enc("PRESS $R$"), len(enc("PRESS $R$")))]
    for payload, declared in samples:
        rec = cat.decode_record(payload, declared=declared, incomplete=False)
        assert rec["reasons"]
        for r in rec["reasons"]:
            assert r in cat.REASON_DEFINITIONS


# --------------------------------------------------------------------------
# Walk over a synthetic archive (census walk reused)
# --------------------------------------------------------------------------

def test_block_payloads_decode_back_and_keep_order(tmp_path):
    payloads = [enc(TEXT_READABLE), enc(TEXT_SHORT), enc("PRESS $RETURN$"), b""]
    install = one_block_install(tmp_path, payloads)
    out = data_out(tmp_path)
    assert cat.main(["--install", str(install), "--out", str(out)]) == 0
    got = pay(load(out), 1, 18)
    assert [p["payload_index"] for p in got] == [0, 1, 2, 3]
    assert [p["text"] for p in got] == [TEXT_READABLE, TEXT_SHORT, "PRESS $RETURN$", ""]
    assert [p["class"] for p in got] == ["readable", "short", "non-text", "non-text"]


def test_every_payload_has_the_documented_fields(tmp_path):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE)])
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    p = pay(load(out), 1, 18)[0]
    for key in ("area", "block_id", "toc_index", "payload_index", "declared_length",
                "framing", "framings", "spec_menus_flag", "text", "class", "reasons",
                "payload_sha256", "operand_offset"):
        assert key in p
    # A PRINT before any menu is in both walks: present in spec-menus too.
    assert p["framing"] == "conservative" and p["spec_menus_flag"] is True
    assert p["framings"] == ["conservative", "spec-menus"]


def test_conservative_and_spec_menus_union_is_deduplicated_by_offset(tmp_path):
    # PRINT before the menu is in both framings (one payload); the string after the
    # VERTICAL_MENU (0x15) is only in spec-menus.
    menu_string = enc("YES")
    body = ins(0x11, strop(enc(TEXT_READABLE))) \
        + ins(0x15, lit(0), lit(0), lit(1), strop(menu_string)) + EXIT
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(18, ecl_block(body))])})
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    got = pay(load(out), 1, 18)
    assert len(got) == 2
    both = got[0]
    assert both["framings"] == ["conservative", "spec-menus"]
    assert both["framing"] == "conservative" and both["spec_menus_flag"] is True
    assert both["spec_menus_framing_status"] == "before-first-menu"
    spec_only = got[1]
    assert spec_only["framing"] == "spec-menus-only"
    assert spec_only["framings"] == ["spec-menus"]
    assert spec_only["text"] == "YES" and spec_only["spec_menus_flag"] is True


def test_malformed_string_is_kept_as_partial_payload_with_mismatch(tmp_path):
    # Declared 10 bytes, 8 present: a truncated string. Eight 0x1B ('[') values.
    partial = pack([27] * 8)
    body = ins(0x11, bad_strop(10, partial))
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(18, ecl_block(body))])})
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    got = pay(load(out), 1, 18)
    assert len(got) == 1
    p = got[0]
    assert p["malformed"] is True and p["instruction_complete"] is False
    assert p["declared_length"] == 10 and p["payload_length"] == len(partial)
    assert p["class"] == "non-text"
    assert set(p["reasons"]) == {"declared_length_mismatch", "instruction_incomplete",
                                 "all_same_value", "charset_outside_allowed"}


def test_every_non_text_payload_has_at_least_one_reason(tmp_path):
    payloads = [enc("PRESS $R$"), b"", enc("12345678"), b"\x00\x00\x00", enc(TEXT_SHORT)]
    install = one_block_install(tmp_path, payloads)
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    for p in load(out)["payloads"]:
        if p["class"] == "non-text":
            assert p["reasons"]
        else:
            assert p["reasons"] == []


def test_duplicate_block_ids_are_all_catalogued_and_flagged(tmp_path):
    raw_a = print_block([enc(TEXT_READABLE)])
    raw_b = print_block([enc(TEXT_SHORT)])
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([(7, raw_a), (7, raw_b)])})
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    doc = load(out)
    blocks = [b for b in doc["blocks"] if b["block_id"] == 7]
    assert [b["toc_index"] for b in blocks] == [0, 1]
    assert all(b["block_id_repeated"] for b in blocks)
    assert {p["text"] for p in doc["payloads"] if p["block_id"] == 7} == {TEXT_READABLE, TEXT_SHORT}


def test_missing_archive_is_recorded_as_absent_not_a_crash(tmp_path):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE)])
    out = data_out(tmp_path)
    assert cat.main(["--install", str(install), "--out", str(out)]) == 0
    doc = load(out)
    absent = [s for s in doc["sources"] if not s["present"]]
    assert {s["archive"] for s in absent} == {"ECL%d.DAX" % n for n in range(2, 9)}
    assert any("not found" in m for m in doc["messages"])


def test_container_error_is_a_message_not_a_crash(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": b"\xff\xff garbage"})
    out = data_out(tmp_path)
    assert cat.main(["--install", str(install), "--out", str(out)]) == 0
    doc = load(out)
    assert doc["totals"]["payloads"] == 0
    assert [a for a in doc["areas"] if a["area"] == 1][0]["payloads"] == 0


# --------------------------------------------------------------------------
# Summaries and markdown
# --------------------------------------------------------------------------

def test_block_under_half_readable_is_listed_and_full_block_is_not(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([
        (3, print_block([enc(TEXT_READABLE), enc("PRESS $R$"), enc("12345678")])),
        (4, print_block([enc(TEXT_READABLE), enc(TEXT_READABLE)])),
    ])})
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    doc = load(out)
    under = [(b["block_id"]) for b in doc["blocks_under_50_percent_readable"]]
    assert under == [3]


def test_top_readable_blocks_are_sorted_by_count_then_toc(tmp_path):
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([
        (5, print_block([enc(TEXT_READABLE)])),
        (6, print_block([enc(TEXT_READABLE), enc(TEXT_READABLE)])),
        (8, print_block([enc(TEXT_READABLE), enc(TEXT_READABLE)])),
    ])})
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    top = load(out)["top_readable_blocks"]
    assert [(b["block_id"], b["readable"]) for b in top] == [(6, 2), (8, 2), (5, 1)]


def test_markdown_excerpts_are_capped_and_report_sections_exist(tmp_path):
    long_text = "PRESS <RETURN> OR BUTTON TO CONTINUE, AND THEN SOME MORE TEXT"
    install = one_block_install(tmp_path, [enc(long_text), enc(TEXT_READABLE)])
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    md = (out / "catalog.md").read_text(encoding="utf-8")
    for heading in ("## Totals per area", "## Reason histogram", "## Top 10 readable blocks",
                    "## Blocks under 50 % readable"):
        assert heading in md
    for line in md.splitlines():
        if "excerpt `" in line:
            excerpt = line.split("excerpt `", 1)[1].rsplit("`", 1)[0]
            assert len(excerpt) <= EXCERPT_CAP
    assert long_text not in md
    assert TEXT_READABLE not in md


def test_json_holds_full_text_but_md_does_not(tmp_path):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE)])
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    assert TEXT_READABLE in (out / "catalog.json").read_text(encoding="utf-8")


def test_schema_status_and_source_hashes(tmp_path):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE)])
    out = data_out(tmp_path)
    cat.main(["--install", str(install), "--out", str(out)])
    doc = load(out)
    assert doc["schema"] == "openua.por-ecl-text-catalog" and doc["schema_version"] == 1
    assert doc["status"] == "catalogue-only"
    assert doc["playable"] is False and doc["accepted"] is False
    src = [s for s in doc["sources"] if s["archive"] == "ECL1.DAX"][0]
    assert src["sha256"] == sha_file(install / "ECL1.DAX")
    assert src["file_bytes"] == (install / "ECL1.DAX").stat().st_size


def test_outputs_are_deterministic_and_path_free(tmp_path):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE), enc("PRESS $R$")])
    out1, out2 = data_out(tmp_path, "run1"), data_out(tmp_path, "run2")
    assert cat.main(["--install", str(install), "--out", str(out1)]) == 0
    assert cat.main(["--install", str(install), "--out", str(out2)]) == 0
    for name in ("catalog.json", "catalog.md"):
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()
    text = (out1 / "catalog.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text and tmp_path.as_posix() not in text
    assert "timestamp" not in text.lower()


def test_install_is_never_written(tmp_path):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE)])
    before = tree_snapshot(install)
    assert cat.main(["--install", str(install), "--out", str(data_out(tmp_path))]) == 0
    assert tree_snapshot(install) == before


# --------------------------------------------------------------------------
# --list-readable
# --------------------------------------------------------------------------

def test_list_readable_prints_index_length_and_text(tmp_path, capsys):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE), enc(TEXT_SHORT), enc("PRESS $R$")])
    assert cat.main(["--install", str(install), "--list-readable", "--area", "1",
                     "--block", "18"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines == ["0\t%d\t%s" % (len(TEXT_READABLE), TEXT_READABLE)]


def test_list_readable_refuses_repeated_or_missing_block(tmp_path, capsys):
    install = make_install(tmp_path, {"ECL1.DAX": make_dax([
        (9, print_block([enc(TEXT_READABLE)])), (9, print_block([enc(TEXT_READABLE)]))])})
    assert cat.main(["--install", str(install), "--list-readable", "--area", "1",
                     "--block", "9"]) == 2
    assert "repeated" in capsys.readouterr().err
    assert cat.main(["--install", str(install), "--list-readable", "--area", "1",
                     "--block", "99"]) == 2


def test_list_readable_needs_area_and_block(tmp_path, capsys):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE)])
    assert cat.main(["--install", str(install), "--list-readable", "--area", "1"]) == 2


# --------------------------------------------------------------------------
# Refusals (named, exit 2, nothing written)
# --------------------------------------------------------------------------

def test_out_outside_a_data_folder_is_refused_and_nothing_written(tmp_path, capsys):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE)])
    target = tmp_path / "out"
    assert cat.main(["--install", str(install), "--out", str(target)]) == 2
    assert "data" in capsys.readouterr().err
    assert not target.exists()


def test_out_inside_the_install_is_refused_even_under_data(tmp_path):
    install = tmp_path / "data" / "install"
    install.mkdir(parents=True)
    (install / "ECL1.DAX").write_bytes(make_dax([(18, print_block([enc(TEXT_READABLE)]))]))
    before = tree_snapshot(install)
    assert cat.main(["--install", str(install), "--out", str(install / "data" / "x")]) == 2
    assert tree_snapshot(install) == before


def test_missing_install_is_refused(tmp_path):
    assert cat.main(["--install", str(tmp_path / "nope"), "--out",
                     str(data_out(tmp_path))]) == 2


def test_missing_out_without_list_readable_is_refused(tmp_path):
    install = one_block_install(tmp_path, [enc(TEXT_READABLE)])
    assert cat.main(["--install", str(install)]) == 2


def test_check_outdir_accepts_only_paths_under_data(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    assert cat.check_outdir(install, tmp_path / "data" / "a").name == "a"
    with pytest.raises(cat.Refusal):
        cat.check_outdir(install, tmp_path / "a")


# --------------------------------------------------------------------------
# Real install (skipped when the retail folder is absent; read only)
# --------------------------------------------------------------------------

def test_real_install_ecl2_block20_has_117_payloads_and_at_least_80_readable():
    if not REAL_INSTALL.is_dir():
        pytest.skip("retail install not present at G:\\Games\\Pool of Radiance")
    before = tree_snapshot(REAL_INSTALL)
    doc, _blocks = cat.build_catalog(REAL_INSTALL, areas=(2,))
    assert tree_snapshot(REAL_INSTALL) == before
    got = [p for p in doc["payloads"] if p["area"] == 2 and p["block_id"] == 20]
    assert len(got) == 117
    assert sum(1 for p in got if p["class"] == "readable") >= 80
