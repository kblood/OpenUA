"""Tests for tools/por_event_prelude_compare.py (T9.3, hypothesis P, playable: false).

Synthetic fixtures run everywhere: a DAX container and an ECL block are built here (signed-byte
RLE, 9-byte TOC entries, the 22-byte ECL header), and the event strings use the PoR 6-bit codec
in reverse. The event list is replaced with synthetic texts (monkeypatch), so each verdict
branch is exercised. The one real-data test runs on the retail ECL2.DAX when the install is
present (OPENUA_POR_INSTALL, default G:/Games/Pool of Radiance) and skips otherwise. Nothing is
written outside tmp_path, except the real test's output, which goes to tmp_path too.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as E  # noqa: E402
import por_event_prelude_compare as P  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
RETAIL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))
RETAIL_READY = (RETAIL / "POOLRAD" / "ECL2.DAX").is_file() or (RETAIL / "ECL2.DAX").is_file()
retail = pytest.mark.skipif(not RETAIL_READY,
                            reason="retail install with ECL2.DAX absent (set OPENUA_POR_INSTALL)")

DARK_TEXT = ["SEVERAL ORCS ARE ARGUING OVER SOME PAPERS.",
             "A LARGE ORC RAISES HIS HEAD AND SNARLS.",
             "GUARDS RUN TO INTERCEPT YOU."]
CTRL_TEXT = ["YOU ARE JUST NORTH OF THE ENTRY TO THE OLD ROPE GUILD.",
             "THIS LARGE ROOM IS APPARENTLY EMPTY."]
FILLER = 16
AFTER_FILLER = 6


# ---- synthetic writers (test-only) ------------------------------------------

def rle_encode(data: bytes) -> bytes:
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


def ecl_block(body: bytes, vbase: int = 0x8000) -> bytes:
    head = bytearray(b"\x88\x13")
    for k in range(5):
        head += b"\x01\x01" + (vbase + 22 + k).to_bytes(2, "little")
    return bytes(head) + body


def encode6(text: str) -> bytes:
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


def ins(op: int, *operands: bytes) -> bytes:
    return bytes([op]) + b"".join(operands)


def save_word(n: int) -> bytes:
    """SAVE literal 0 into word ref n (code 0x01: high, val)."""
    return ins(0x09, lit(0), bytes([0x01, n & 0xFF, 0x20]))


def event_block(setup_args, text: str) -> bytes:
    """Filler, then (optionally) SETUP_MONSTER(a,1,a) and APPROACH, then the PRINTCLEAR text."""
    out = b"".join(save_word(k) for k in range(FILLER))
    if setup_args is not None:
        out += ins(0x0C, lit(setup_args), lit(1), lit(setup_args))
    out += ins(0x0D)
    out += ins(0x12, txt(text))
    out += b"".join(save_word(40 + k) for k in range(AFTER_FILLER))
    return out


def body_for(spec) -> bytes:
    """spec: list of (setup_args or None, text)."""
    return b"".join(event_block(a, t) for a, t in spec) + ins(0x00)


def dax_for(tmp_path: Path, spec, block_id: int = 20, name: str = "ECL2.DAX") -> Path:
    p = tmp_path / "src" / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(make_dax([(block_id, ecl_block(body_for(spec)))]))
    return p


def use_events(monkeypatch, dark_setup, ctrl_setup, dark_texts=DARK_TEXT, ctrl_texts=CTRL_TEXT):
    """Replace the retail event list with synthetic texts; returns the spec for dax_for."""
    events = []
    spec = []
    for t in dark_texts:
        events.append({"plane2": [1], "role": "dark", "colour": "dark", "tag": "encounter",
                       "text": t})
        spec.append((dark_setup, t))
    for t in ctrl_texts:
        events.append({"plane2": [2], "role": "control", "colour": "white", "tag": "interior",
                       "text": t})
        spec.append((ctrl_setup, t))
    monkeypatch.setattr(P, "EVENTS", events)
    return spec


def run_synth(tmp_path, monkeypatch, dark_setup=4, ctrl_setup=6, **kw):
    spec = use_events(monkeypatch, dark_setup, ctrl_setup, **kw)
    src = dax_for(tmp_path, spec)
    return P.run(src.read_bytes(), src.name, 20, None)


# ---- unit: text matching, windows, tokens -----------------------------------

def test_key_collapses_whitespace_and_takes_forty_characters():
    assert P.key_of("A  B") == "A B"
    assert len(P.key_of("X" * 80)) == P.KEY_LEN


def test_locate_matches_one_string_by_prefix_and_reports_ambiguity():
    insts = [
        {"offset": 10, "opcode_hex": "0x12", "mnemonic": "PRINTCLEAR", "length": 3,
         "operands": [{"offset": 11, "code": "0x80", "candidate_status": "candidate",
                       "candidate_text": "YOU  HAVE ENTERED A SMALL STORAGE ROOM. MORE"}],
         "count_operands": []},
    ]
    key, hits = P.locate(insts, "YOU HAVE ENTERED A SMALL STORAGE ROOM.")
    assert len(hits) == 1 and hits[0]["operand_offset"] == 11 and hits[0]["insn_index"] == 0
    _, none = P.locate(insts, "YOU HAVE ENTERED A SMALL SHOP.")
    assert none == []


def test_window_since_break_cuts_after_the_last_exit():
    def ins_(off, mn, length=1):
        return {"offset": off, "opcode_hex": "0x00", "mnemonic": mn, "length": length,
                "operands": [], "count_operands": []}
    insts = [ins_(k, "SAVE") for k in range(3)] + [ins_(3, "EXIT"), ins_(4, "SAVE"),
             ins_(5, "APPROACH"), ins_(6, "PRINTCLEAR")]
    w = P.window(insts, 6)
    assert w["before_count"] == 6 and w["since_break_count"] == 2
    assert w["break_mnemonic"] == "EXIT" and w["flow_breaks_before"] == 1
    assert w["gaps"] == 0


def test_window_counts_gaps_between_consecutive_instructions():
    insts = [{"offset": 0, "length": 2, "mnemonic": "SAVE", "operands": [], "count_operands": [],
              "opcode_hex": "0x09"},
             {"offset": 5, "length": 1, "mnemonic": "EXIT", "operands": [], "count_operands": [],
              "opcode_hex": "0x00"}]
    assert P.window(insts, 1)["gaps"] == 1


def test_insn_token_names_literals_word_refs_and_strings():
    i = {"mnemonic": "SETUP_MONSTER", "operands": [
            {"code": "0x00", "high": 4, "size": 2},
            {"code": "0x01", "high": 3, "val": 1, "word": 259, "size": 3},
            {"code": "0x80", "high": 2, "size": 4}],
         "count_operands": [{"code": "0x00", "high": 9, "size": 2}]}
    assert P.insn_tok(i) == "SETUP_MONSTER(0x00:#4,0x01:w259,S)[0x00:#9]"


def test_feature_set_families():
    i = {"mnemonic": "SAVE", "operands": [{"code": "0x00", "high": 0, "size": 2},
                                          {"code": "0x01", "high": 3, "val": 1, "word": 259, "size": 3}],
         "count_operands": []}
    assert P.feature_set([i], "mnem") == {"M:SAVE"}
    assert P.feature_set([i], "wordref") == {"W:259"}
    assert P.feature_set([i], "insn") == {"SAVE(0x00:#0,0x01:w259)"}


# ---- synthetic runs: each verdict branch ------------------------------------

def test_literal_argument_template_separates_dark_from_control_supported(tmp_path, monkeypatch):
    doc = run_synth(tmp_path, monkeypatch, dark_setup=4, ctrl_setup=6)
    assert doc["verdict"]["verdict"] == "supported"
    robust = [r["token"] for r in doc["verdict"]["robust"]]
    assert robust == ["SETUP_MONSTER(0x00:#4,0x00:#1,0x00:#4)"]
    assert all(e["status"] == "ok" for e in doc["events"])
    assert doc["hypothesis"]["id"] == "P" and doc["hypothesis"]["label"] == "hypothesis"
    assert doc["playable"] is False


def test_same_template_in_dark_and_control_is_contradicted(tmp_path, monkeypatch):
    doc = run_synth(tmp_path, monkeypatch, dark_setup=4, ctrl_setup=4)
    assert doc["verdict"]["verdict"] == "contradicted"
    assert doc["verdict"]["robust"] == [] and doc["verdict"]["candidates"] == []


def test_discriminator_behind_a_flow_break_is_inconclusive(tmp_path, monkeypatch):
    # Dark events: SETUP sits before an EXIT, so it is in the 15 but not in the since-break window.
    spec = []
    events = []
    for t in DARK_TEXT:
        events.append({"plane2": [1], "role": "dark", "colour": "dark", "tag": "encounter",
                       "text": t})
        spec.append((None, t))
    for t in CTRL_TEXT:
        events.append({"plane2": [2], "role": "control", "colour": "white", "tag": "interior",
                       "text": t})
        spec.append((None, t))
    monkeypatch.setattr(P, "EVENTS", events)
    blocks = []
    for k, (a, t) in enumerate(spec):
        blk = b"".join(save_word(j) for j in range(FILLER))
        if k < len(DARK_TEXT):
            blk += ins(0x0C, lit(4), lit(1), lit(4)) + ins(0x00)  # SETUP then EXIT
        blk += ins(0x0D) + ins(0x12, txt(t)) + b"".join(save_word(40 + j) for j in range(AFTER_FILLER))
        blocks.append(blk)
    src = tmp_path / "src" / "ECL2.DAX"
    src.parent.mkdir(parents=True, exist_ok=True)
    src.write_bytes(make_dax([(20, ecl_block(b"".join(blocks) + ins(0x00)))]))
    doc = P.run(src.read_bytes(), src.name, 20, None)
    assert doc["verdict"]["robust"] == []
    assert doc["verdict"]["verdict"] == "inconclusive"


def test_missing_scored_event_makes_the_verdict_inconclusive(tmp_path, monkeypatch):
    spec = use_events(monkeypatch, 4, 6, ctrl_texts=CTRL_TEXT + ["THIS TEXT IS NOT IN THE BLOCK."])
    src = dax_for(tmp_path, spec[:-1])  # the last control text is absent from the block
    doc = P.run(src.read_bytes(), src.name, 20, None)
    assert doc["verdict"]["verdict"] == "inconclusive"
    assert any("missing" in p for p in doc["verdict"]["problems"])


def test_duplicate_string_is_ambiguous_and_inconclusive(tmp_path, monkeypatch):
    spec = use_events(monkeypatch, 4, 6)
    spec = spec + [(6, DARK_TEXT[0])]  # the same dark string twice in the walk
    src = dax_for(tmp_path, spec)
    doc = P.run(src.read_bytes(), src.name, 20, None)
    dark0 = [e for e in doc["events"] if e["key"] == P.key_of(DARK_TEXT[0])]
    assert dark0 and dark0[0]["status"] == "ambiguous"
    assert doc["verdict"]["verdict"] == "inconclusive"


def test_setup_census_lists_each_setup_and_the_event_within_three(tmp_path, monkeypatch):
    doc = run_synth(tmp_path, monkeypatch, dark_setup=4, ctrl_setup=6)
    census = doc["setup_monster_census"]
    assert len(census) == len(DARK_TEXT) + len(CTRL_TEXT)
    dark_rows = [c for c in census if "#4" in c["insn"]]
    assert all(c["event_within_3"] and c["event_within_3"][0]["role"] == "dark" for c in dark_rows)


def test_unscored_prediction_uses_the_discriminator_only(tmp_path, monkeypatch):
    spec = use_events(monkeypatch, 4, 6)
    events = P.EVENTS + [{"plane2": [9], "role": "unscored", "colour": None, "tag": "other",
                          "text": "SOME TEXT WITHOUT A MEASURED COLOUR."}]
    monkeypatch.setattr(P, "EVENTS", events)
    spec = spec + [(4, "SOME TEXT WITHOUT A MEASURED COLOUR.")]
    src = dax_for(tmp_path, spec)
    doc = P.run(src.read_bytes(), src.name, 20, None)
    pred = doc["unscored_prediction"]
    assert len(pred) == 1 and pred[0]["predicted_dark"] is True


def test_outputs_have_no_absolute_paths_and_keep_the_marks(tmp_path, monkeypatch):
    doc = run_synth(tmp_path, monkeypatch, dark_setup=4, ctrl_setup=6)
    md = P.render_md(doc)
    blob = json.dumps(doc, sort_keys=True) + md
    assert str(tmp_path) not in blob
    assert not re.search(r"[A-Za-z]:[\\/]", blob)
    assert doc["playable"] is False and doc["accepted"] is False
    assert "HYPOTHESIS" in md and "playable: false" in md
    assert "## Verdict on P: SUPPORTED" in md


def test_cli_writes_json_and_markdown_under_out(tmp_path, monkeypatch, capsys):
    spec = use_events(monkeypatch, 4, 6)
    src = dax_for(tmp_path, spec)
    out = tmp_path / "out"
    rc = P.main(["--dax", str(src), "--out", str(out)])
    assert rc == 0
    assert (out / P.JSON_NAME).is_file() and (out / P.MD_NAME).is_file()
    assert json.loads((out / P.JSON_NAME).read_text(encoding="utf-8"))["verdict"]["verdict"] == "supported"


def test_cli_refuses_output_inside_repository_outside_data(tmp_path, monkeypatch, capsys):
    spec = use_events(monkeypatch, 4, 6)
    src = dax_for(tmp_path, spec)
    rc = P.main(["--dax", str(src), "--out", str(REPO / "docs" / "should-not-exist")])
    assert rc == 2
    assert not (REPO / "docs" / "should-not-exist").exists()
    assert "data" in capsys.readouterr().err


def test_cli_refuses_missing_container(tmp_path, capsys):
    rc = P.main(["--install", str(tmp_path / "nope"), "--ecl", "2", "--out", str(tmp_path / "o")])
    assert rc == 2
    assert "not found" in capsys.readouterr().err


# ---- real install (skipped when absent) -------------------------------------

@retail
def test_real_ecl2_block20_hypothesis_p_verdict(tmp_path):
    install = RETAIL / "POOLRAD" if (RETAIL / "POOLRAD" / "ECL2.DAX").is_file() else RETAIL
    out = tmp_path / "out"
    # The retail event list; the tool writes only under the given out folder.
    rc = P.main(["--install", str(install), "--ecl", "2", "--block", "20", "--out", str(out)])
    assert rc == 0
    doc = json.loads((out / P.JSON_NAME).read_text(encoding="utf-8"))
    assert doc["block"]["block_id"] == 20 and doc["walk"]["framing"] == "spec-menus"
    by = {tuple(e["plane2"]) + (e["role"],): e for e in doc["events"]}
    for v in (129, 137, 141):
        assert by[(v, "dark")]["status"] == "ok"
    scored = [e for e in doc["events"] if e["role"] in ("dark", "control")]
    assert len(scored) == 14 and all(e["status"] == "ok" for e in scored)
    assert [by[(v, "dark")]["hits"][0]["insn_offset"] for v in (129, 137, 141)] == [1324, 4263, 4699]
    assert doc["verdict"]["comparable"] is True
    assert [r["token"] for r in doc["verdict"]["robust"]] == ["SETUP_MONSTER(0x00:#4,0x00:#1,0x00:#4)"]
    assert doc["verdict"]["verdict"] == "supported"
    census_4 = [c["offset"] for c in doc["setup_monster_census"] if "(0x00:#4,0x00:#1,0x00:#4)" in c["insn"]]
    assert census_4 == [1316, 4255, 4691]
    blob = json.dumps(doc, sort_keys=True)
    assert str(install) not in blob and str(tmp_path) not in blob
    assert doc["playable"] is False
