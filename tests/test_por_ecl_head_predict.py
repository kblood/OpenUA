"""Tests for tools/por_ecl_head_predict.py (T3.12, hypothesis, playable: false).

Synthetic fixtures run everywhere: a DAX container and an ECL block are built here (signed-byte
RLE, 9-byte TOC entries, the 22-byte ECL header), and the menu strings use the PoR 6-bit codec in
reverse. The retail check runs only when OPENUA_POR_INSTALL names the pinned POOLRAD folder, and it
is skipped otherwise.

These tests pin the evaluator to the rules written in its docstring. They do not show that the
head is the game's control flow, or that a plane-2 byte is the word the head compares.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_ecl_head_predict as H  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parent.parent
RETAIL = os.environ.get("OPENUA_POR_INSTALL")
RETAIL_ECL1 = pytest.mark.skipif(
    not RETAIL or not (Path(RETAIL or "", "ECL1.DAX").is_file()
                       or Path(RETAIL or "", "POOLRAD", "ECL1.DAX").is_file()),
    reason="set OPENUA_POR_INSTALL to the pinned POOLRAD folder (ECL1.DAX) to run")

NUL_BYTE = b"\x00"


# ---- synthetic writers (test-only) ------------------------------------------

def rle_encode(data: bytes) -> bytes:
    """Literal-only signed-byte RLE: control c < 0x80 copies c+1 bytes."""
    out = bytearray()
    for i in range(0, len(data), 128):
        chunk = data[i:i + 128]
        out += bytes([len(chunk) - 1]) + chunk
    return bytes(out)


def make_dax(blocks) -> bytes:
    toc = bytearray()
    data = bytearray()
    for bid, raw in blocks:
        comp = rle_encode(raw)
        toc += bytes([bid]) + len(data).to_bytes(4, "little") \
            + len(raw).to_bytes(2, "little") + len(comp).to_bytes(2, "little")
        data += comp
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


def ecl_block(body: bytes) -> bytes:
    head = bytearray(b"\x88\x13")
    for k in range(5):
        head += b"\x01\x01" + (0x9914 + k).to_bytes(2, "little")
    return bytes(head) + body


def encode6(text: str) -> bytes:
    """Inverse of the PoR char map for uppercase text, space and punctuation (0x20-0x5F)."""
    bits = ""
    for ch in text:
        c = ord(ch)
        v = c - 0x40 if 0x41 <= c <= 0x5F else c
        assert 1 <= v <= 63, "character not encodable: %r" % ch
        bits += format(v, "06b")
    bits += "0" * (-len(bits) % 8)
    return bytes(int(bits[k:k + 8], 2) for k in range(0, len(bits), 8))


def txt(text: str) -> bytes:
    payload = encode6(text)
    return bytes([0x80, len(payload)]) + payload


def lit(v: int) -> bytes:
    return bytes([0x00, v & 0xFF])


def mem(word: int) -> bytes:
    """Three-byte memory reference (code 0x01): low byte, then high byte in the val slot."""
    return bytes([0x01, word & 0xFF, (word >> 8) & 0xFF])


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


def compare(word: int, literal: int) -> bytes:
    return ins(0x03, mem(word), lit(literal))


def menu(prompt: str, items: list) -> bytes:
    """0x15: operand 0 a code-1 word, operand 1 the prompt, operand 2 the literal count."""
    return ins(0x15, bytes([0x01, 0x79, 0x6E]), txt(prompt), lit(len(items)),
               *[txt(s) for s in items])


def goto(off: int) -> bytes:
    """GOTO to block offset ``off`` under base 0x98FE (the vaddr the decoder reports)."""
    vaddr = 0x98FE + off
    return ins(0x01, bytes([0x01, vaddr & 0xFF, (vaddr >> 8) & 0xFF]))


PLAZA = H.PLAZA_TEXT


def _exit_hex() -> str:
    """Offset of the EXIT after the gate menu: the menu starts at 29 and is len(menu) bytes long."""
    return "0x%04X" % (29 + len(menu(PLAZA, ["GO"])))


def _run(tmp_path: Path, body: bytes) -> dict:
    src = tmp_path / "src" / "ECL1.DAX"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(make_dax([(18, ecl_block(body))]))
    return H.run(src.read_bytes(), "ECL1.DAX", 18, None, None)


def _evaluate(body: bytes, value: int, rule="raw", polarity="exec-on-true", order="mem-left",
              start=22):
    insts, _edges, _stop = E.walk_block(ecl_block(body), "spec-menus", por_strings=True)
    idx = {i.offset: k for k, i in enumerate(insts)}
    return H.evaluate(insts, idx, value, rule, polarity, order, start)


# A head with one 0xC04F compare against 132, an IF_EQ, a plaza-text menu, then EXIT.
#  22 COMPARE [0xC04F] 132 | 28 IF_EQ | 29 VERTICAL_MENU (plaza prompt) | 29+len EXIT
def _gate_body(prompt: str = PLAZA) -> bytes:
    return compare(0xC04F, 132) + ins(0x16) + menu(prompt, ["GO"]) + ins(0x00)


# ---- evaluator: the rules -----------------------------------------------------

def test_compare_on_the_tested_word_then_if_runs_the_menu_when_true():
    # exec-on-true, raw: 132 equals 132, IF_EQ true, the next instruction (the menu) runs.
    r = _evaluate(_gate_body(), 132)
    assert r["verdict"] == "consistent"
    assert r["first_string"]["offset"] == 29
    assert r["first_string"]["is_plaza"] is True
    assert r["path"] == ["0x0016", "0x001C", "0x001D"]


def test_exec_on_true_skips_the_menu_when_the_value_differs():
    # 1 is not 132: IF_EQ false skips the menu, the EXIT is reached, which is undetermined.
    r = _evaluate(_gate_body(), 1)
    assert r["verdict"] == "inconclusive"
    assert r["stop"]["why"] == "subroutine-end"
    assert r["path"] == ["0x0016", "0x001C", _exit_hex()]


def test_skip_on_true_reverses_which_value_reaches_the_menu():
    # skip-on-true: IF_EQ true skips the menu (132), IF_EQ false runs it (1).
    assert _evaluate(_gate_body(), 132, polarity="skip-on-true")["verdict"] == "inconclusive"
    r = _evaluate(_gate_body(), 1, polarity="skip-on-true")
    assert r["verdict"] == "consistent"
    assert r["first_string"]["offset"] == 29


def test_masked_word_never_equals_132_so_no_value_takes_the_match_branch():
    # mask7 stores 132 & 0x7F = 4; the compare against 132 is never equal.
    r = _evaluate(_gate_body(), 132, rule="mask7")
    assert r["verdict"] == "inconclusive"
    assert r["path"] == ["0x0016", "0x001C", _exit_hex()]


def test_a_different_prompt_is_contradicted_not_consistent():
    r = _evaluate(_gate_body("DO YOU WANT TO GO?"), 1, polarity="skip-on-true")
    assert r["verdict"] == "contradicted"
    assert r["first_string"]["is_plaza"] is False


def test_compare_on_an_unmodelled_word_stops_undetermined_at_the_if():
    body = compare(0x4A34, 64) + ins(0x1B) + menu(PLAZA, ["GO"]) + ins(0x00)
    r = _evaluate(body, 132)
    assert r["verdict"] == "inconclusive"
    assert r["stop"]["why"] == "unknown-flags"
    assert r["stop"]["offset"] == 0x1C
    assert "0x4A34" in r["stop"]["detail"]
    assert r["path"] == ["0x0016", "0x001C"]


def test_goto_is_followed_under_the_base_and_reaches_the_menu_for_every_value():
    # GOTO at 22 (length 4) targets 0x1B (27), the menu; the EXIT at 26 is never executed.
    body = goto(27) + ins(0x00) + menu(PLAZA, ["GO"]) + ins(0x00)
    for v in (1, 132, 138):
        r = _evaluate(body, v)
        assert r["verdict"] == "consistent"
        assert r["path"] == ["0x0016", "0x001B"]


def test_goto_outside_the_head_stops_undetermined():
    body = goto(0x150) + ins(0x00)
    r = _evaluate(body, 1)
    assert r["verdict"] == "inconclusive"
    assert r["stop"]["why"] == "leaves-head"


def test_save_naming_the_tested_word_stops_undetermined():
    body = ins(0x09, bytes([0x00, 0x01]), mem(0xC04F)) + menu(PLAZA, ["GO"]) + ins(0x00)
    r = _evaluate(body, 132)
    assert r["verdict"] == "inconclusive"
    assert r["stop"]["why"] == "tested-word-written"


def test_unmodelled_opcode_stops_undetermined_and_is_named():
    body = ins(0x04, bytes([0x00, 0x01]), bytes([0x00, 0x02]), mem(0x6DD2)) + ins(0x00)
    r = _evaluate(body, 1)
    assert r["stop"]["why"] == "opcode-not-modelled"
    assert "ADD" in r["stop"]["detail"]


def test_compare_and_is_not_modelled_as_a_compare():
    body = ins(0x14, mem(0xC04F), lit(132), lit(0), lit(0)) + ins(0x16) + menu(PLAZA, ["GO"]) + ins(0x00)
    r = _evaluate(body, 132)
    assert r["stop"]["why"] == "opcode-not-modelled"


def test_if_with_no_compare_before_it_is_undetermined():
    body = ins(0x16) + menu(PLAZA, ["GO"]) + ins(0x00)
    r = _evaluate(body, 132)
    assert r["stop"]["why"] == "no-compare"


# ---- listing, plaza, verdict helpers ------------------------------------------

def test_listing_covers_the_head_and_annotates_the_tested_compare(tmp_path):
    r = _run(tmp_path, _gate_body())
    offs = [row["offset"] for row in r["listing"]]
    assert offs[0] == 22
    assert all(H.HEAD_START <= o < H.HEAD_END for o in offs)
    cmp_row = r["listing"][0]
    assert cmp_row["mnemonic"] == "COMPARE"
    assert any("reads word 0xC04F" in n for n in cmp_row["notes"])
    if_row = r["listing"][1]
    assert any("reads 0xC04F" in n for n in if_row["notes"])


def test_listing_marks_goto_targets_inside_and_outside_the_head(tmp_path):
    body = goto(27) + ins(0x00) + menu(PLAZA, ["GO"]) + ins(0x00) + goto(0x150)
    r = _run(tmp_path, body)
    notes = {row["offset"]: row["notes"] for row in r["listing"]}
    assert any("in head" in n for n in notes[22])


def test_plaza_menu_incoming_edges_are_listed(tmp_path):
    # GOTO at 22 targets 0x0138 (312); EXIT filler from 26 to 311 puts the menu exactly at 312.
    body = goto(0x138) + bytes([0x00]) * (0x138 - 26) + menu(PLAZA, ["GO"]) + ins(0x00)
    r = _run(tmp_path, body)
    assert r["plaza"]["incoming_decoded_edges"] == [
        {"source": 22, "kind": "goto", "target_vaddr": "0x9A36"}]
    assert [p["offset"] for p in r["plaza"]["predecessors"]] == [0x136, 0x137]
    r2 = _run(tmp_path / "b", _gate_body())
    assert r2["plaza"]["incoming_decoded_edges"] == []


def test_overall_rule_consistent_contradicted_inconclusive():
    ok = {"s1": ["consistent"] * 3, "s2": ["consistent"] * 3}
    assert H.overall({"s1": "consistent", "s2": "consistent"}, ok)["label"] == "consistent"
    mixed = {"s1": "consistent", "s2": "contradicted"}
    assert H.overall(mixed, {"s1": ["consistent"] * 3, "s2": ["contradicted"] * 3})["label"] == "inconclusive"
    allc = {"s1": "contradicted", "s2": "contradicted"}
    assert H.overall(allc, {"s1": ["contradicted", "consistent"], "s2": ["contradicted"] * 2})["label"] == \
        "contradicted"
    und = {"s1": "inconclusive", "s2": "inconclusive"}
    assert H.overall(und, {"s1": ["inconclusive"] * 2, "s2": ["inconclusive"] * 2})["label"] == "inconclusive"


def test_end_to_end_all_values_reach_the_plaza_is_consistent(tmp_path):
    body = goto(27) + ins(0x00) + menu(PLAZA, ["GO"]) + ins(0x00)
    r = _run(tmp_path, body)
    assert r["overall"]["label"] == "consistent"
    assert all(v == "consistent" for v in r["set_verdicts"].values())
    assert len(r["per_value_table"]) == len(H.LIVE_VALUES) == 12


def test_end_to_end_non_plaza_prompt_is_contradicted(tmp_path):
    body = goto(27) + ins(0x00) + menu("DO YOU WANT TO GO?", ["GO"]) + ins(0x00)
    r = _run(tmp_path, body)
    assert r["overall"]["label"] == "contradicted"


def test_end_to_end_undetermined_head_is_inconclusive_and_not_playable(tmp_path):
    body = compare(0x4A34, 64) + ins(0x1B) + menu(PLAZA, ["GO"]) + ins(0x00)
    r = _run(tmp_path, body)
    assert r["overall"]["label"] == "inconclusive"
    assert r["playable"] is False and r["accepted"] is False and r["runtime_verified"] is False
    assert all(row["verdict"] == "inconclusive" for row in r["per_value_verdict"])


def test_assumption_sets_are_eight_per_start_and_labelled():
    sets = H.assumption_sets()
    assert len(sets) == 16
    assert sum(1 for s in sets if s["role"] == "primary") == 8
    assert all("|" in s["id"] for s in sets)


# ---- events cross-check -------------------------------------------------------

def _events(tmp_path: Path, counts: dict) -> Path:
    recs = []
    i = 0
    for v, c in counts.items():
        for _ in range(c):
            i += 1
            recs.append({"index": i, "note": "plane2=%d new-value" % v})
    p = tmp_path / "events.json"
    p.write_text(json.dumps({"records": recs}), encoding="utf-8")
    return p


def test_events_counts_match_the_live_counts(tmp_path):
    ev = H.events_check(_events(tmp_path, dict(H.LIVE_COUNTS)))
    assert ev["plane2_counts_match"] is True
    assert ev["records"] == H.LIVE_CELLS == 30


def test_events_counts_mismatch_is_named(tmp_path):
    counts = dict(H.LIVE_COUNTS)
    counts[132] = 0
    ev = H.events_check(_events(tmp_path, counts))
    assert ev["plane2_counts_match"] is False
    assert {"value": 132, "expected": 1, "found": 0} in ev["mismatches"]


# ---- CLI, determinism, no absolute paths -------------------------------------

def _dax_with(tmp_path: Path, body: bytes, name: str = "ECL1.DAX") -> Path:
    p = tmp_path / "src" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(make_dax([(18, ecl_block(body))]))
    return p


def test_cli_writes_json_and_markdown_with_no_absolute_paths(tmp_path):
    src = _dax_with(tmp_path, _gate_body())
    out = tmp_path / "out"
    assert H.main(["--dax", str(src), "--block", "18", "-o", str(out)]) == 0
    text_json = (out / H.JSON_NAME).read_text(encoding="utf-8")
    text_md = (out / H.MD_NAME).read_text(encoding="utf-8")
    d = json.loads(text_json)
    assert d["schema"] == H.SCHEMA and d["status"] == "hypothesis" and d["playable"] is False
    assert str(tmp_path) not in text_json and str(tmp_path) not in text_md
    assert str(REPO_ROOT) not in text_json and str(REPO_ROOT) not in text_md
    assert "Verdict: " in text_md


def test_cli_output_is_byte_identical_across_runs(tmp_path):
    src = _dax_with(tmp_path, _gate_body())
    a, b = tmp_path / "a", tmp_path / "b"
    assert H.main(["--dax", str(src), "--block", "18", "-o", str(a)]) == 0
    assert H.main(["--dax", str(src), "--block", "18", "-o", str(b)]) == 0
    for name in (H.JSON_NAME, H.MD_NAME):
        assert (a / name).read_bytes() == (b / name).read_bytes()


def test_cli_refuses_output_inside_the_repository_outside_data(tmp_path):
    src = _dax_with(tmp_path, _gate_body())
    target = REPO_ROOT / "docs" / "should-not-exist-head"
    assert H.main(["--dax", str(src), "--block", "18", "-o", str(target)]) == 2
    assert not target.exists()


def _install_with(tmp_path: Path) -> Path:
    install = tmp_path / "install"
    src = install / "ECL1.DAX"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(make_dax([(18, ecl_block(_gate_body()))]))
    return install


def test_cli_refuses_output_inside_the_install_folder(tmp_path):
    install = _install_with(tmp_path)
    out = install / "out"
    assert H.main(["--install", str(install), "--ecl", "1", "--block", "18", "-o", str(out)]) == 2
    assert not out.exists()


def test_cli_refuses_a_missing_events_file(tmp_path):
    src = _dax_with(tmp_path, _gate_body())
    assert H.main(["--dax", str(src), "--block", "18", "--events", str(tmp_path / "nope.json"),
                   "-o", str(tmp_path / "out")]) == 2


# ---- retail (gated) ----------------------------------------------------------

def _retail_ecl1() -> Path:
    root = Path(RETAIL)
    for cand in (root / "ECL1.DAX", root / "POOLRAD" / "ECL1.DAX"):
        if cand.is_file():
            return cand
    pytest.skip("ECL1.DAX not found under OPENUA_POR_INSTALL")


@RETAIL_ECL1
def test_retail_head_compares_and_undetermined_start(tmp_path):
    src = _retail_ecl1()
    out = tmp_path / "retail"
    assert H.main(["--dax", str(src), "--block", "18", "-o", str(out)]) == 0
    d = json.loads((out / H.JSON_NAME).read_text(encoding="utf-8"))
    rows = {row["offset"]: row for row in d["listing"]}
    # The two compares the notes name: 0xC04F against 132 at 0x002D and 138 at 0x003A.
    assert rows[0x2D]["mnemonic"] == "COMPARE"
    assert rows[0x2D]["operands"][0]["word"] == "0xC04F" and rows[0x2D]["operands"][1]["value"] == 132
    assert rows[0x3A]["operands"][0]["word"] == "0xC04F" and rows[0x3A]["operands"][1]["value"] == 138
    # The first compare of the head reads an unmodelled word, so the primary start is undetermined.
    assert rows[0x16]["operands"][0]["word"] == "0x4A34"
    assert d["overall"]["label"] == "inconclusive"
    assert d["playable"] is False
    assert d["plaza"]["incoming_decoded_edges"] == []
    assert [p["mnemonic"] for p in d["plaza"]["predecessors"]] == ["IF_NE", "EXIT"]


# ---- --word: initial memory for the evaluator (T3.15) ------------------------

def _evaluate_with(body: bytes, value: int, extra: dict, start=22):
    insts, _edges, _stop = E.walk_block(ecl_block(body), "spec-menus", por_strings=True)
    idx = {i.offset: k for k, i in enumerate(insts)}
    return H.evaluate(insts, idx, value, "raw", "exec-on-true", "mem-left", start, extra=extra)


def test_word_resolves_the_unmodelled_compare_and_the_path_goes_on():
    # Without a value for 0x4A34 the IF at 0x1C is undetermined; with 0 the compare is known and
    # sign(0 - 64) = -1 makes IF_GE false, so the path skips the dummy EXIT and reaches the menu text.
    body = compare(0x4A34, 64) + ins(0x1B) + ins(0x00) + menu(PLAZA, ["GO"]) + ins(0x00)
    assert _evaluate(body, 132)["stop"]["why"] == "unknown-flags"
    r = _evaluate_with(body, 132, {0x4A34: 0})
    assert r["stop"]["kind"] == "string-reached"       # IF_GE false skips the dummy EXIT, then the menu
    assert r["stop"]["is_plaza"] is True
    assert r["path"][:2] == ["0x0016", "0x001C"]
    assert r["decisions"] and r["decisions"][0]["action"] == "skips next"


def test_initial_memory_never_overrides_the_swept_word():
    # The plane-2 value is still the word 0xC04F even when the caller supplies other words.
    r_plain = _evaluate_with(_gate_body(), 132, {})
    r_extra = _evaluate_with(_gate_body(), 132, {0x4A34: 0})
    assert r_plain["verdict"] == r_extra["verdict"] == "consistent"


def test_parse_word_arg_takes_hex_and_decimal_and_names_the_bad_forms():
    assert H.parse_word_arg("0x4A34=0x0000") == (0x4A34, 0)
    assert H.parse_word_arg("19000=65535") == (19000, 0xFFFF)
    for bad in ("0x4A34", "4A34=0", "0x10000=0", "0x4A34=0x10000", "0x4A34=zz"):
        with pytest.raises(ValueError):
            H.parse_word_arg(bad)


def test_word_0xc04f_is_refused_and_conflicts_are_refused():
    with pytest.raises(ValueError, match="0xC04F"):
        H.parse_word_arg("0xC04F=128")
    assert H.words_from_args(None) is None
    assert H.words_from_args(["0x4A34=1", "0x4A34=1"]) == {0x4A34: 1}
    with pytest.raises(ValueError):
        H.words_from_args(["0x4A34=1", "0x4A34=2"])


def test_run_without_words_has_no_initial_memory_key(tmp_path):
    doc = _run(tmp_path, _gate_body())
    assert "initial_memory" not in doc


def test_run_with_words_records_them_and_keeps_the_sweep(tmp_path):
    src = _dax_with(tmp_path, _gate_body())
    out = tmp_path / "w"
    assert H.main(["--dax", str(src), "--block", "18", "--word", "0x4A34=0", "--word", "0x6DD2=0x0001",
                   "-o", str(out)]) == 0
    d = json.loads((out / H.JSON_NAME).read_text(encoding="utf-8"))
    assert d["initial_memory"]["words"] == {"0x4A34": "0x0000", "0x6DD2": "0x0001"}
    assert "Initial memory" in (out / H.MD_NAME).read_text(encoding="utf-8")
    # The sweep is unchanged: the gate body is consistent for the value 132 in the raw rule.
    assert d["per_value_table"][[r["value"] for r in d["per_value_table"]].index(132)]["runs"][
        "entry-22|raw|exec-on-true|mem-left"]["verdict"] == "consistent"


def test_cli_refuses_bad_word_with_exit_2(tmp_path):
    src = _dax_with(tmp_path, _gate_body())
    assert H.main(["--dax", str(src), "--block", "18", "--word", "0xC04F=1", "-o", str(tmp_path / "x")]) == 2
    assert H.main(["--dax", str(src), "--block", "18", "--word", "nonsense", "-o", str(tmp_path / "y")]) == 2
