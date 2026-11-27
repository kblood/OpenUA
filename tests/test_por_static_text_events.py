"""Tests for tools/por_static_text_events.py (T12.25, hypothesis H-T2; playable: false).

Synthetic ECL blocks are assembled in memory (header, PRINT, IF_*, GOTO, and the opcodes the S3
categories name). The install reads (hashes, ECL blocks, observed triples) are replaced by
monkeypatched stand-ins, so select, score and design run end to end in tmp_path with no retail data.
Output folders are redirected by monkeypatching the module's DATA_DIR to tmp_path, so the git-ignored
data/ tree is never written. The real-run tests read the recorded outputs under
data/work/por-static-text-events/ and skip when those files are absent. The one install-reproduction
test also needs OPENUA_POR_INSTALL (it is skipped otherwise). Nothing here writes into an install.
"""
import json
import os
import sys
from collections import defaultdict
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import geo as G  # noqa: E402
import por_ecl as pe  # noqa: E402
import por_ecl_cell_dispatch as cd  # noqa: E402
import por_ecl_cell_flow as pcf  # noqa: E402
import por_static_text_events as T  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
REAL_DIR = REPO / "data" / "work" / "por-static-text-events"
REAL_SELECTION = REAL_DIR / "selection.json"
REAL_SIDECAR = REAL_DIR / "selection.sha256"
REAL_SCORE = REAL_DIR / "score" / "score.json"
REAL_DESIGN = REAL_DIR / "design" / "design-events.json"
REAL_PRED_DIR = REPO / "data" / "work" / "por-ecl-cell-flow"
ENV_INSTALL = "OPENUA_POR_INSTALL"

VB = pe.POR_VBASE
HDR = pe.ECL_HEADER_LEN
KEY = "ECL1/5"
GEO_KEY = "GEO1/18"        # paired GEO block of KEY; (1, 18) is FRUA area 5 in MODULE_TABLE
AREA = 5
DAX_ECL = "ECL1.DAX"
DAX_GEO = "GEO1.DAT"
ECL_SHA = "e" * 64
GEO_SHA = "f" * 64


# ---- synthetic assembler (test only) -----------------------------------------------------

def encode_text(s: str) -> bytes:
    s = s.ljust((len(s) + 3) // 4 * 4)
    vals = []
    for ch in s:
        c = ord(ch)
        if 0x41 <= c <= 0x5F:
            vals.append(c - 0x40)
        elif 0x20 <= c <= 0x3F:
            vals.append(c)
        else:
            raise ValueError("unsupported character for the test codec")
    bits = 0
    for v in vals:
        bits = (bits << 6) | v
    return bits.to_bytes(3 * len(vals) // 4, "big")


def lit(v: int) -> bytes:
    return bytes([0x00, v & 0xFF])


def addr(a: int) -> bytes:
    return bytes([0x01, a & 0xFF, (a >> 8) & 0xFF])


def p_text(s: str) -> bytes:
    """PRINT with a string literal (opcode 0x11, operand code 0x80)."""
    payload = encode_text(s)
    return bytes([0x11, 0x80, len(payload)]) + payload


EXIT = bytes([0x00])


class Asm:
    def __init__(self):
        self.items = []

    def label(self, name):
        self.items.append(("label", name, None))

    def raw(self, b: bytes):
        self.items.append(("raw", None, lambda lbls, b=b: b))

    def jump(self, op: int, name: str):
        self.items.append(("raw", None,
                           lambda lbls, op=op, name=name: bytes([op]) + addr((VB + lbls[name]) & 0xFFFF)))

    def build(self, slots):
        """Header pointer slots name labels (the first label fills unused slots). Returns the
        block bytes and the label offsets within the block."""
        sizes = defaultdict(int)  # lengths never depend on label values: a first pass sizes them
        first = {}
        off = HDR
        for kind, name, fn in self.items:
            if kind == "label":
                first[name] = off
            else:
                off += len(fn(sizes))
        labels = dict(first)
        body = b"".join(fn(labels) for kind, _n, fn in self.items if kind == "raw")
        header = bytearray(HDR)
        header[0:2] = (0x1388).to_bytes(2, "little")
        for k in range(5):
            name = slots[k] if k < len(slots) else slots[0]
            base = 2 + 4 * k
            header[base:base + 2] = (pe.ECL_SEGMENT_EXPECTED).to_bytes(2, "little")
            header[base + 2:base + 4] = ((VB + labels[name]) & 0xFFFF).to_bytes(2, "little")
        return bytes(header) + body, labels


def handlers_block():
    """Five handlers, one per behaviour the selection rules sort:
    h_sel    PRINT HELLO, EXIT                      -> selected (HELLO)
    h_multi  PRINT ONE, PRINT TWO, EXIT             -> multiple-texts
    h_combat PRINT HI, COMBAT, EXIT                 -> combat (excluded)
    h_none   EXIT                                   -> no-text
    h_sel2   PRINT WORLD, EXIT                      -> selected (WORLD)"""
    a = Asm()
    a.label("h_sel")
    a.raw(p_text("HELLO"))
    a.raw(EXIT)
    a.label("h_multi")
    a.raw(p_text("ONE"))
    a.raw(p_text("TWO"))
    a.raw(EXIT)
    a.label("h_combat")
    a.raw(p_text("HI"))
    a.raw(bytes([0x24]))
    a.raw(EXIT)
    a.label("h_none")
    a.raw(EXIT)
    a.label("h_sel2")
    a.raw(p_text("WORLD"))
    a.raw(EXIT)
    return a.build(["h_sel", "h_multi", "h_combat", "h_none", "h_sel2"])


def handler_block(*items, slot="entry"):
    """A one-entry block: `items` are raw byte strings or ("jump", op, label) / ("label", name)."""
    a = Asm()
    a.label(slot)
    for it in items:
        if isinstance(it, tuple) and it[0] == "label":
            a.label(it[1])
        elif isinstance(it, tuple) and it[0] == "jump":
            a.jump(it[1], it[2])
        else:
            a.raw(it)
    return a.build([slot])


# ---- the synthetic world: one block, a Stage A prediction, install stand-ins -------------

def make_pred(labels: dict) -> dict:
    def ent(name, texts):
        return {"offset": "0x%04X" % labels[name], "texts": texts}

    entries = [
        ent("h_sel", ["HELLO"]),
        ent("h_multi", ["ONE", "TWO"]),
        ent("h_combat", ["HI"]),
        ent("h_none", []),
        ent("h_sel2", ["WORLD"]),
        {"offset": None, "texts": []},  # index 5: an entry with no decoded offset
    ]
    dispatch = lambda idx: {"kind": "dispatch", "on": "T1", "index": idx}  # noqa: E731
    values = {
        "10": dispatch(0), "11": dispatch(1), "12": dispatch(2),
        "13": dispatch(3), "14": dispatch(4), "16": dispatch(5),
        "15": {"kind": "unresolved"},
    }
    cells = {"10": [[0, 0]], "11": [[3, 3]], "12": [[0, 3]], "13": [[2, 0]],
             "14": [[1, 1], [2, 2]], "16": [[3, 0]]}
    return {
        "schema": pcf.SCHEMA + ".predictions", "playable": False,
        "input_sha256": {"ecl": {DAX_ECL: ECL_SHA}, "geo": {DAX_GEO: GEO_SHA}},
        "variants": {pcf.PRIMARY: {"blocks": {KEY: {
            "values": values, "tables": {"T1": {"entries": entries}}}}}},
        "blocks": {KEY: {"pair_geo": GEO_KEY, "dax": DAX_ECL}},
        "geo": {GEO_KEY: {"cells": cells}},
    }


def write_pred(folder: Path, pred: dict) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "predictions.json"
    text = json.dumps(pred, indent=2, sort_keys=True) + "\n"
    path.write_text(text, encoding="utf-8", newline="\n")
    (folder / "predictions.sha256").write_text(
        "%s  predictions.json\n" % T._sha_text(text), encoding="utf-8")
    return path


def write_design(folder: Path) -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / ("GEO%03d.DAT" % AREA)).write_bytes(G.Geo.blank(4, 4).build())
    (folder / "GAME001.DAT").write_bytes(b"game-data-untouched")
    return folder


@pytest.fixture
def world(tmp_path, monkeypatch):
    block, labels = handlers_block()
    blocks_full = {KEY: {"dax": DAX_ECL, "block_id": 5, "block": block, "prog": cd.Program(block)}}
    hashes = {DAX_ECL: ECL_SHA, DAX_GEO: GEO_SHA}
    install = tmp_path / "POOLRAD"
    install.mkdir()
    data = tmp_path / "data"
    state = {"triples": [], "fail_build": False}

    def fake_build(obs, blocks):
        if state["fail_build"]:
            raise AssertionError("observed triples must not be read here")
        return list(state["triples"]), [], {"observed": "stub"}

    monkeypatch.setattr(T, "DATA_DIR", data)
    monkeypatch.setattr(pcf, "install_hashes", lambda inst: dict(hashes))
    monkeypatch.setattr(pcf, "load_ecl", lambda inst: ({KEY: {"dax": DAX_ECL, "block_id": 5,
                                                              "block": block}}, {}))
    monkeypatch.setattr(cd, "load_install", lambda inst: (blocks_full, {}, {}, {}))
    monkeypatch.setattr(cd, "build_triples", fake_build)
    pred = make_pred(labels)
    pred_path = write_pred(tmp_path / "work" / "por-ecl-cell-flow", pred)
    return {"tmp": tmp_path, "data": data, "install": install, "pred": pred, "pred_path": pred_path,
            "block": block, "labels": labels, "state": state, "obs": tmp_path / "work"}


def run_select(w, expected=None):
    out = w["data"] / "work" / "por-static-text-events"
    res = T.run_select(w["install"], w["pred_path"], expected, out)
    return out, res


def run_score(w, out, triples):
    w["state"]["triples"] = triples
    score_dir = out / "score"
    doc = T.run_score(w["install"], w["obs"], w["pred_path"], None, out / "selection.json", None,
                      score_dir)
    return score_dir, doc


def run_design(w, out, triples, name="design", design_src=None):
    """Returns (input folder, the copy's folder, doc). The copy is out/<name>/<design folder name>."""
    w["state"]["triples"] = triples
    src = design_src if design_src is not None else write_design(w["tmp"] / "PORSLICE.DSN")
    dst = out / name
    doc = T.run_design(w["install"], w["obs"], w["pred_path"], None, out / "selection.json", None,
                       src, dst)
    return src, dst / src.name, doc


# ---- rule S: the handler walk, the exclusion reasons, the selection ----------------------

def _classify(*items):
    block, labels = handler_block(*items)
    return T.classify_handler(pcf.Prog(block), labels["entry"])


def test_single_literal_print_is_selected():
    r = _classify(p_text("HELLO"), EXIT)
    assert r["selected"] is True
    assert r["reasons"] == []
    assert r["texts"] == ["HELLO"]


def test_two_arms_printing_the_same_text_still_give_one_string():
    # IF_EQ: the true arm prints SAME, the false arm skips it and reaches the same EXIT.
    r = _classify(bytes([0x16]), p_text("SAME"), EXIT)
    assert r["selected"] is True and r["texts"] == ["SAME"]


def test_no_text_is_excluded_with_its_reason():
    r = _classify(EXIT)
    assert r["selected"] is False
    assert r["reasons"] == ["no-text"]


def test_two_distinct_texts_are_multiple_texts():
    r = _classify(p_text("ONE"), p_text("TWO"), EXIT)
    assert r["selected"] is False
    assert r["reasons"] == ["multiple-texts"]
    assert r["texts"] == ["ONE", "TWO"]


@pytest.mark.parametrize("opcode, operands, reason", [
    (0x24, b"", "combat:COMBAT(0x24)"),
    (0x0B, lit(0) + lit(0) + lit(0), "combat:LOAD_MONSTER(0x0B)"),
    (0x09, lit(0) + lit(0), "flag-write:SAVE(0x09)"),
    (0x08, lit(1) + lit(2), "random:RANDOM(0x08)"),
    (0x15, lit(0) + lit(0) + lit(0), "menu:VERTICAL_MENU(0x15)"),  # 3 operands, count at 2
    (0x2B, lit(0) + lit(0), "menu:HORIZONTAL_MENU(0x2B)"),          # 2 operands, count at 1
    (0x0F, lit(0) + lit(0), "input:INPUT_NUMBER(0x0F)"),
    (0x21, lit(0) + lit(0) + lit(0), "area-load:LOAD_FILES(0x21)"),
    (0x0E, lit(3), "unverified-op:PICTURE(0x0E)"),
    (0x33, b"", "unverified-op:PRINT_RETURN(0x33)"),
])
def test_each_excluded_category_names_its_opcode(opcode, operands, reason):
    r = _classify(p_text("HI"), bytes([opcode]) + operands, EXIT)
    assert r["selected"] is False
    assert reason in r["reasons"], r["reasons"]


def test_print_of_a_non_literal_operand_is_refused_as_such():
    # PRINT with a plain value (operand code 0x00), not a string literal (0x80)
    r = _classify(bytes([0x11]) + lit(5), EXIT)
    assert r["selected"] is False
    assert "print-not-literal" in r["reasons"]


def test_goto_outside_the_block_is_walk_incomplete():
    r = _classify(p_text("HI"), bytes([0x01]) + addr(VB + 0xFFF0))
    assert r["selected"] is False
    assert r["reasons"] == ["walk-incomplete"]
    assert r["texts"] == ["HI"]


def test_build_selection_reports_entry_not_decoded_and_stage_a_agreement(world):
    sel = T.build_selection(world["pred"], {KEY: {"dax": DAX_ECL, "block": world["block"]}})
    rows = {r["value"]: r for r in sel["rows"]}
    assert rows[16]["reason"] == "entry-not-decoded"
    assert rows[16]["selected"] is False
    assert rows[11]["reason"] == "multiple-texts"
    assert rows[12]["reason"].startswith("combat:COMBAT(0x24)")
    assert rows[13]["reason"] == "no-text"
    assert sel["not_dispatch"] == {"unresolved": 1}
    assert sel["agree"] == {"checked": 5, "mismatch": 0}
    assert sorted(r["value"] for r in sel["selected"]) == [10, 14]
    assert {r["value"]: r["text"] for r in sel["selected"]} == {10: "HELLO", 14: "WORLD"}


def test_stage_a_disagreement_refuses_the_run(world):
    pred = json.loads(json.dumps(world["pred"]))
    pred["variants"][pcf.PRIMARY]["blocks"][KEY]["tables"]["T1"]["entries"][0]["texts"] = ["NOT IT"]
    with pytest.raises(T.ToolError, match="walk disagrees with Stage A"):
        T.build_selection(pred, {KEY: {"dax": DAX_ECL, "block": world["block"]}})


def test_selection_summary_counts_by_category(world):
    sel = T.build_selection(world["pred"], {KEY: {"dax": DAX_ECL, "block": world["block"]}})
    s = T.selection_summary(sel)
    assert s["dispatch_values"] == 6
    assert s["selected_values"] == 2
    assert s["excluded_by_category"] == {"combat": 1, "entry-not-decoded": 1,
                                         "multiple-texts": 1, "no-text": 1}
    assert s["per_block"] == {KEY: {"dispatch": 6, "selected": 2}}


# ---- select: the run, the sha checks, and the enforced absence of an observed source ----

def test_select_writes_selection_sidecar_and_md(world):
    out, res = run_select(world)
    sel = json.loads((out / "selection.json").read_text(encoding="utf-8"))
    assert sel["playable"] is False and sel["accepted"] is False and sel["runtime_verified"] is False
    assert sel["rule"] == "S-v1"
    assert sel["predictions_sha256"] == T._sha_text(world["pred_path"].read_text(encoding="utf-8"))
    side = (out / "selection.sha256").read_text(encoding="utf-8").split()
    assert side[0] == T._sha_text((out / "selection.json").read_text(encoding="utf-8"))
    assert res["sha256"] == side[0]
    assert "`playable: false`" in (out / "selection.md").read_text(encoding="utf-8")


def test_select_never_reads_observed_triples(world):
    world["state"]["fail_build"] = True  # any call to build_triples raises
    out, _ = run_select(world)
    assert (out / "selection.json").is_file()


def test_select_parser_has_no_observed_source_option(capsys):
    with pytest.raises(SystemExit) as exc:
        T.main(["select", "--help"])
    assert exc.value.code == 0
    help_text = capsys.readouterr().out
    for flag in ("--observed-dir", "--observed", "--triples", "--text", "--observed-text"):
        assert flag not in help_text
    with pytest.raises(SystemExit) as exc:
        T.main(["select", "--observed-dir", "x", "--predictions", "p", "-o", "o"])
    assert exc.value.code == 2


def test_select_refuses_a_changed_predictions_file(world):
    bad = world["pred_path"].read_text(encoding="utf-8").replace('"WORLD"', '"WORLDX"')
    world["pred_path"].write_text(bad, encoding="utf-8", newline="\n")
    with pytest.raises(pcf.ToolError, match="differs from the recorded"):
        run_select(world)


def test_select_needs_a_recorded_hash_when_none_is_given(world):
    (world["pred_path"].parent / "predictions.sha256").unlink()
    with pytest.raises(pcf.ToolError, match="no recorded hash"):
        run_select(world)


def test_select_accepts_an_explicit_expected_hash_without_a_sidecar(world):
    (world["pred_path"].parent / "predictions.sha256").unlink()
    expected = T._sha_text(world["pred_path"].read_text(encoding="utf-8"))
    _out, res = run_select(world, expected=expected)
    assert res["doc"]["summary"]["selected_values"] == 2


def test_select_refuses_predictions_without_playable_false(world):
    pred = dict(world["pred"], playable=True)
    path = write_pred(world["tmp"] / "other", pred)
    world["pred_path"] = path
    with pytest.raises(T.ToolError, match="playable: false"):
        run_select(world)


def test_select_refuses_when_the_install_changed_since_predict(world, monkeypatch):
    monkeypatch.setattr(pcf, "install_hashes", lambda inst: {DAX_ECL: "0" * 64, DAX_GEO: GEO_SHA})
    with pytest.raises(T.ToolError, match="changed since predict ran"):
        run_select(world)


def test_select_cli_success_and_refusal_exit_codes(world, capsys):
    out = world["data"] / "work" / "por-static-text-events"
    argv = ["select", "--install", str(world["install"]), "--predictions", str(world["pred_path"]),
            "-o", str(out)]
    assert T.main(argv) == 0
    assert "selected=2 of dispatch=6" in capsys.readouterr().out
    world["pred_path"].write_text("{}", encoding="utf-8", newline="\n")
    assert T.main(argv) == 2
    assert "error" in capsys.readouterr().err


# ---- output folders: under data/ only, never inside the install, no foreign files -------

def test_output_must_lie_under_data(world):
    outside = world["tmp"] / "elsewhere"
    with pytest.raises(T.ToolError, match="under data/"):
        T.run_select(world["install"], world["pred_path"], None, outside)


def test_output_must_not_be_inside_the_install(world, monkeypatch):
    monkeypatch.setattr(T, "DATA_DIR", world["install"])  # the install itself is "under data"
    with pytest.raises(T.ToolError, match="inside the install"):
        T.run_select(world["install"], world["pred_path"], None, world["install"] / "x")


def test_output_folder_with_a_foreign_file_is_refused(world):
    out = world["data"] / "work" / "por-static-text-events"
    out.mkdir(parents=True)
    (out / "notes.txt").write_text("not ours", encoding="utf-8")
    with pytest.raises(T.ToolError, match="did not write"):
        run_select(world)


def test_output_folder_with_only_our_files_is_reused(world):
    out, _ = run_select(world)
    _out2, res = run_select(world)
    assert res["sha256"] == T._sha_text((out / "selection.json").read_text(encoding="utf-8"))


# ---- score: sha checks, the bound selection, and the scoring rule ------------------------

def test_score_refuses_a_tampered_selection(world):
    out, _ = run_select(world)
    sel_path = out / "selection.json"
    sel_path.write_text(sel_path.read_text(encoding="utf-8") + " ", encoding="utf-8", newline="\n")
    with pytest.raises(T.ToolError, match="hash .* differs from the recorded"):
        T.run_score(world["install"], world["obs"], world["pred_path"], None, sel_path, None,
                    out / "score")


def test_score_refuses_a_selection_made_from_other_predictions(world):
    out, _ = run_select(world)
    doc = json.loads((out / "selection.json").read_text(encoding="utf-8"))
    doc["predictions_sha256"] = "0" * 64
    text = T._dump(doc)
    (out / "selection.json").write_text(text, encoding="utf-8", newline="\n")
    (out / "selection.sha256").write_text("%s  selection.json\n" % T._sha_text(text), encoding="utf-8")
    with pytest.raises(T.ToolError, match="other predictions"):
        T.run_score(world["install"], world["obs"], world["pred_path"], None, out / "selection.json",
                    None, out / "score")


def test_score_refuses_a_selection_without_playable_false(world):
    out, _ = run_select(world)
    doc = json.loads((out / "selection.json").read_text(encoding="utf-8"))
    doc["playable"] = True
    text = T._dump(doc)
    (out / "selection.json").write_text(text, encoding="utf-8", newline="\n")
    (out / "selection.sha256").write_text("%s  selection.json\n" % T._sha_text(text), encoding="utf-8")
    with pytest.raises(T.ToolError, match="playable: false"):
        T.run_score(world["install"], world["obs"], world["pred_path"], None, out / "selection.json",
                    None, out / "score")


def test_score_refuses_when_the_install_changed_since_select(world, monkeypatch):
    out, _ = run_select(world)
    doc = json.loads((out / "selection.json").read_text(encoding="utf-8"))
    doc["install_sha256"] = {DAX_ECL: "1" * 64, DAX_GEO: GEO_SHA}
    text = T._dump(doc)
    (out / "selection.json").write_text(text, encoding="utf-8", newline="\n")
    (out / "selection.sha256").write_text("%s  selection.json\n" % T._sha_text(text), encoding="utf-8")
    with pytest.raises(T.ToolError, match="install changed since select ran"):
        T.run_score(world["install"], world["obs"], world["pred_path"], None, out / "selection.json",
                    None, out / "score")


def test_score_end_to_end_counts_and_exclusions(world):
    out, _ = run_select(world)
    triples = [
        {"block": KEY, "value": 10, "text": "HELLO", "group": "primary"},      # scoreable hit
        {"block": KEY, "value": 14, "text": "NOT IN BLOCK", "group": "primary"},  # string-not-in-block
        {"block": KEY, "value": 14, "text": "WORLD", "group": "partial"},     # partial-group
        {"block": "ECL9/9", "value": 1, "text": "X", "group": "primary"},     # outside the selection
    ]
    score_dir, doc = run_score(world, out, triples)
    c = doc["counts"]
    assert c["triples_total"] == 4
    assert c["triples_outside_selection"] == 1
    assert c["triples_on_selection"] == 3
    assert c["scoreable"] == 1 and c["unscoreable"] == 2
    assert c["unscoreable_by_reason"] == {"partial-group": 1, "string-not-in-block": 1}
    assert c["observed_selected_values"] == 2 and c["held_out_values"] == 0
    # one scoreable row, one scoreable value: below C5's five-row floor, so inconclusive
    assert doc["verdict"]["verdict"] == "inconclusive"
    assert doc["verdict"]["hits"] == 1
    assert doc["playable"] is False
    assert (score_dir / "score.md").is_file()


def test_score_controls_use_the_neighbouring_entries(world):
    sel = T.build_selection(world["pred"], {KEY: {"dax": DAX_ECL, "block": world["block"]}})
    triple = {"id": "T001", "group": "primary", "block": KEY, "value": 14, "text": "HELLO"}
    res = T.score_selection(world["pred"], sel, [triple], {"T001": True})
    row = res["rows"][0]
    assert row["status"] == "scoreable" and row["hit"] is False
    # index 4 (value 14) has neighbours at 3 (no text) and 5 (undecoded): HELLO is neither
    assert row["controls"]["index_plus_1"] is False and row["controls"]["index_minus_1"] is False
    assert res["constant_text_basis"].startswith("most frequent selected text")


def test_score_control_hits_when_the_observed_text_is_the_neighbour(world):
    sel = T.build_selection(world["pred"], {KEY: {"dax": DAX_ECL, "block": world["block"]}})
    triple = {"id": "T001", "group": "primary", "block": KEY, "value": 10, "text": "ONE"}
    res = T.score_selection(world["pred"], sel, [triple], {"T001": True})
    row = res["rows"][0]
    # value 10 is index 0; index+1 is h_multi, which prints ONE and TWO
    assert row["controls"]["index_plus_1"] is True
    assert row["controls"]["index_minus_1"] is False  # out of range is a miss


def test_held_out_values_are_counted_not_scored(world):
    sel = T.build_selection(world["pred"], {KEY: {"dax": DAX_ECL, "block": world["block"]}})
    res = T.score_selection(world["pred"], sel, [], {})
    assert res["counts"]["held_out_values"] == 2
    assert [h["value"] for h in res["held_out"]] == [10, 14]
    assert res["verdict"]["verdict"] == "inconclusive"


def _row(block, value, hit, controls=(False, False, False), group="primary"):
    names = ("index_plus_1", "index_minus_1", "constant_text")
    return {"status": "scoreable", "block": block, "value": value, "hit": hit,
            "controls": dict(zip(names, controls)), "group": group}


def test_verdict_supported_needs_five_rows_five_values_and_two_blocks():
    rows = [_row("ECL1/5", v, True) for v in range(5)]
    rows[0] = dict(rows[0], block="ECL2/20")
    v = T.verdict_of_rows(rows)
    assert v["verdict"] == "supported"
    assert v["distinct_values"] == 5 and sorted(v["blocks"]) == ["ECL1/5", "ECL2/20"]


def test_verdict_one_block_is_not_supported_but_is_not_contradicted():
    rows = [_row("ECL1/5", v, True) for v in range(5)]
    assert T.verdict_of_rows(rows)["verdict"] == "inconclusive"


def test_verdict_control_at_thirty_percent_passes_above_fails():
    # ten scoreable rows, all hits, over two blocks and ten values; the index+1 control hits k rows
    def rows_with_control(k):
        rows = []
        for v in range(10):
            block = "ECL1/5" if v < 8 else "ECL2/20"
            rows.append(_row(block, v, True, controls=(v < k, False, False)))
        return rows
    assert T.verdict_of_rows(rows_with_control(3))["verdict"] == "supported"    # exactly 30 %: passes
    assert T.verdict_of_rows(rows_with_control(4))["verdict"] == "inconclusive"  # 40 %: fails


def test_verdict_contradicted_needs_five_scoreable_and_at_most_thirty_percent():
    rows = [_row("ECL1/5", v, False) for v in range(5)]
    rows[0]["hit"] = True
    assert T.verdict_of_rows(rows)["verdict"] == "contradicted"  # 1 of 5 = 20 %
    assert T.verdict_of_rows(rows[:4])["verdict"] == "inconclusive"  # four rows is below the floor


def test_zero_scoreable_is_inconclusive():
    v = T.verdict_of_rows([])
    assert v["verdict"] == "inconclusive"
    assert v["scoreable"] == 0 and v["fraction"] is None


def test_non_primary_rows_stay_outside_the_verdict(world):
    sel = T.build_selection(world["pred"], {KEY: {"dax": DAX_ECL, "block": world["block"]}})
    triples = [{"id": "T%03d" % i, "group": "partial", "block": KEY, "value": 10, "text": "HELLO"}
               for i in range(1, 8)]
    res = T.score_selection(world["pred"], sel, triples, {t["id"]: True for t in triples})
    assert res["counts"]["unscoreable_by_reason"] == {"partial-group": 7}
    assert res["verdict"]["scoreable"] == 0


# ---- design: a COPY only, held-out values only, the copy checks ---------------------------

def test_design_plan_skips_observed_values_entry_values_and_no_geo(world):
    pred = json.loads(json.dumps(world["pred"]))
    pred["blocks"]["ECL3/9"] = {"pair_geo": None, "dax": DAX_ECL}
    pred["blocks"]["ECL2/20"] = {"pair_geo": "GEO2/20", "dax": DAX_ECL}
    pred["geo"]["GEO2/20"] = {"cells": {"128": [[0, 0]]}}
    sel = {"selected": [
        {"block": KEY, "value": 10, "text": "HELLO", "entry": "0x0001", "index": 0, "on": "T1"},
        {"block": KEY, "value": 14, "text": "WORLD", "entry": "0x0002", "index": 4, "on": "T1"},
        {"block": "ECL2/20", "value": 128, "text": "ENTRY", "entry": "0x0003", "index": 0, "on": "T1"},
        {"block": "ECL3/9", "value": 7, "text": "NOWHERE", "entry": "0x0004", "index": 0, "on": "T1"},
    ]}
    plan, skipped = T.design_plan(pred, sel, {(KEY, 10)})
    assert [p["value"] for p in plan] == [14]
    assert plan[0]["cells"] == [[1, 1], [2, 2]] and plan[0]["area"] == AREA
    reasons = {(s["block"], s["value"]): s["reason"] for s in skipped}
    assert reasons[(KEY, 10)].startswith("observed text exists")
    assert reasons[("ECL2/20", 128)].startswith("area-entry value")
    assert reasons[("ECL3/9", 7)] == "no paired GEO block"


def test_design_plan_skips_the_slice_area_entry_value(world):
    pred = json.loads(json.dumps(world["pred"]))
    pred["blocks"]["ECL2/20"] = {"pair_geo": "GEO2/20", "dax": DAX_ECL}
    pred["geo"]["GEO2/20"] = {"cells": {"128": [[0, 0]]}}
    sel = {"selected": [{"block": "ECL2/20", "value": 128, "text": "ENTRY", "entry": "0x0003",
                         "index": 0, "on": "T1"}]}
    plan, skipped = T.design_plan(pred, sel, set())
    assert plan == []
    assert skipped[0]["reason"].startswith("area-entry value")


def test_design_plan_refuses_nothing_and_skips_text_that_does_not_fit(world):
    sel = {"selected": [{"block": KEY, "value": 14, "text": "a{b}", "entry": "0x0002", "index": 4,
                         "on": "T1"}]}
    plan, skipped = T.design_plan(world["pred"], sel, set())
    assert plan == []
    assert skipped and skipped[0]["reason"].startswith("text does not fit")


def test_design_writes_a_copy_with_hypothesis_message_events(world):
    out, _ = run_select(world)
    design_src, dst, doc = run_design(world, out, [])
    assert doc["verdict"] == "pass"
    assert doc["design"]["changed_files"] == [("GEO%03d.DAT" % AREA)]
    labels = {(e["block"], e["value"], tuple(e["por_cell"])) for e in doc["events"]}
    assert labels == {(KEY, 10, (0, 0)), (KEY, 14, (1, 1)), (KEY, 14, (2, 2))}
    assert all(e["label"] == "hypothesis" and e["playable"] is False for e in doc["events"])
    g = G.Geo.parse((dst / ("GEO%03d.DAT" % AREA)).read_bytes())
    for e in doc["events"]:
        col, row = e["frua_cell"]
        assert g.cell_special(col, row) == e["event_index"] + 1
        assert g.message(e["event_index"])["lines"] == [e["string_index"] + 1]
    assert (dst / "GAME001.DAT").read_bytes() == b"game-data-untouched"
    assert (out / "design" / "design-events.json").is_file()


def test_design_never_touches_its_input(world):
    out, _ = run_select(world)
    design_src = write_design(world["tmp"] / "PORSLICE.DSN")
    before = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in design_src.iterdir()}
    _src, dst, _doc = run_design(world, out, [], design_src=design_src)
    after = {p.name: (p.read_bytes(), p.stat().st_mtime_ns) for p in design_src.iterdir()}
    assert before == after
    assert dst.is_dir() and dst != design_src
    assert (dst / ("GEO%03d.DAT" % AREA)).read_bytes() != before[("GEO%03d.DAT" % AREA)][0]


def test_design_copy_leaves_unchanged_files_byte_identical(world):
    out, _ = run_select(world)
    src, dst, doc = run_design(world, out, [])
    for p in src.iterdir():
        if p.name == "GEO%03d.DAT" % AREA:
            continue
        assert (dst / p.name).read_bytes() == p.read_bytes()
    checks = {c["id"]: c["status"] for c in doc["checks"]}
    assert checks["GAME001.DAT-copied-identical"] == "pass"
    assert checks["GEO005.DAT-round-trip"] == "pass"
    assert checks["GEO005.DAT-walls-zone-flags-kept"] == "pass"
    assert checks["GEO005.DAT-strings-kept"] == "pass"


def test_design_skips_values_that_carry_observed_text(world):
    out, _ = run_select(world)
    observed = [{"block": KEY, "value": 10, "text": "HELLO", "group": "primary"}]
    _src, _dst, doc = run_design(world, out, observed)
    assert {e["value"] for e in doc["events"]} == {14}
    skipped = [s for s in doc["skipped"] if s["value"] == 10]
    assert skipped and skipped[0]["reason"].startswith("observed text exists")


def test_design_refuses_an_output_under_the_design_or_outside_data(world):
    out, _ = run_select(world)
    design_src = write_design(world["tmp"] / "PORSLICE.DSN")
    with pytest.raises(T.ToolError, match="under data/"):
        T.run_design(world["install"], world["obs"], world["pred_path"], None, out / "selection.json",
                     None, design_src, world["tmp"] / "nowhere")
    with pytest.raises(T.ToolError, match="not empty"):
        busy = world["data"] / "busy"
        busy.mkdir(parents=True)
        (busy / "x").write_text("x", encoding="utf-8")
        T.run_design(world["install"], world["obs"], world["pred_path"], None, out / "selection.json",
                     None, design_src, busy)


def test_design_refuses_an_existing_copy(world):
    out, _ = run_select(world)
    run_design(world, out, [], name="design")
    with pytest.raises(T.ToolError, match="not empty"):
        run_design(world, out, [], name="design")


# ---- real-run checks: the recorded outputs under data/work, skipped when absent ----------

def _need(path: Path):
    if not path.is_file():
        pytest.skip("recorded output absent: %s" % path.relative_to(REPO))


def _load(path: Path):
    _need(path)
    return json.loads(path.read_text(encoding="utf-8"))


def test_real_selection_sidecar_matches_its_file():
    _need(REAL_SELECTION)
    _need(REAL_SIDECAR)
    got = T._sha_text(REAL_SELECTION.read_text(encoding="utf-8"))
    assert got == REAL_SIDECAR.read_text(encoding="utf-8").split()[0]


def test_real_selection_was_made_from_the_recorded_predictions():
    sel = _load(REAL_SELECTION)
    pred_path = REAL_PRED_DIR / "predictions.json"
    _need(pred_path)
    assert sel["predictions_sha256"] == T._sha_text(pred_path.read_text(encoding="utf-8"))
    assert sel["playable"] is False and sel["accepted"] is False and sel["runtime_verified"] is False


def test_real_selection_counts_match_the_recorded_run():
    sel = _load(REAL_SELECTION)
    s = sel["summary"]
    assert s["dispatch_values"] == 370
    assert s["selected_values"] == 16
    assert s["stage_a_agreement"] == {"checked": 370, "mismatch": 0}
    assert len(sel["selected"]) == 16
    assert sum(s["excluded_by_category"].values()) == s["dispatch_values"] - s["selected_values"]


def test_real_selected_rows_have_one_text_and_a_complete_walk():
    sel = _load(REAL_SELECTION)
    for r in sel["selected"]:
        assert r["text"]
        assert r["block"] in sel["summary"]["per_block"]
    for r in sel["rows"]:
        if r["selected"]:
            assert r["reasons"] == [] and len(r["texts"]) == 1


def test_real_score_is_inconclusive_with_no_scoreable_row():
    score = _load(REAL_SCORE)
    assert score["verdict"]["verdict"] == "inconclusive"
    assert score["counts"]["scoreable"] == 0
    assert score["counts"]["held_out_values"] == 16
    assert score["counts"]["triples_total"] == 32
    assert score["counts"]["triples_outside_selection"] == 32
    assert score["playable"] is False


def test_real_design_copy_checks_pass_and_events_are_hypotheses():
    doc = _load(REAL_DESIGN)
    assert doc["verdict"] == "pass"
    assert doc["playable"] is False and doc["label"] == "hypothesis"
    assert len(doc["events"]) == 53
    assert all(e["label"] == "hypothesis" for e in doc["events"])
    assert doc["design"]["changed_files"] == sorted(doc["events_by_area"])
    copy = REAL_DESIGN.parent / doc["design"]["copy"]
    if not copy.is_dir():
        pytest.skip("design copy absent: %s" % copy.relative_to(REPO))
    for name in doc["design"]["changed_files"]:
        assert (copy / name).is_file()


@pytest.mark.skipif(not os.environ.get(ENV_INSTALL), reason="needs %s (a PoR install)" % ENV_INSTALL)
def test_real_select_reproduces_the_recorded_selection(tmp_path, monkeypatch):
    _need(REAL_SELECTION)
    install = Path(os.environ[ENV_INSTALL])
    monkeypatch.setattr(T, "DATA_DIR", tmp_path / "data")
    out = tmp_path / "data" / "work" / "por-static-text-events"
    res = T.run_select(install, REAL_PRED_DIR / "predictions.json", None, out)
    assert res["sha256"] == REAL_SIDECAR.read_text(encoding="utf-8").split()[0]
