"""Tests for tools/por_ecl_cell_dispatch.py (T12.19; hypothesis H-T, playable: false).

Synthetic ECL blocks are assembled in memory (header, ANDs, ON_GOTO/ON_GOSUB tables, PRINT strings,
branches). The real-install tests run only when OPENUA_POR_INSTALL names a PoR install folder, and they
are skipped otherwise. Nothing here writes into the install.
"""
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as pe  # noqa: E402
import por_ecl_cell_dispatch as C  # noqa: E402

HDR = pe.ECL_HEADER_LEN
VB = 0x98FE
V = 0x6E79
C04F = 0xC04F


# ---- synthetic assembler (test-only) --------------------------------------

def encode_text(s: str) -> bytes:
    vals = []
    for ch in s:
        c = ord(ch)
        if 0x40 <= c <= 0x5F:
            vals.append(c - 0x40)
        elif 0x20 <= c <= 0x3F:
            vals.append(c)
        else:
            raise ValueError("test text outside the codec's range: %r" % ch)
    while len(vals) % 4:
        vals.append(0)
    out = bytearray()
    for i in range(0, len(vals), 4):
        a, b, c, d = vals[i:i + 4]
        out += ((a << 18) | (b << 12) | (c << 6) | d).to_bytes(3, "big")
    return bytes(out)


def string_op(s: str) -> bytes:
    payload = encode_text(s)
    return bytes([0x80, len(payload)]) + payload


def lit(v: int) -> bytes:
    return bytes([0x00, v & 0xFF])


def addr(w: int) -> bytes:
    return bytes([0x01, w & 0xFF, (w >> 8) & 0xFF])


def PRINT(s: str) -> bytes:
    return bytes([0x11]) + string_op(s)


def PRINTCLEAR(s: str) -> bytes:
    return bytes([0x12]) + string_op(s)


def AND(a: bytes, b: bytes, dst: bytes) -> bytes:
    return bytes([0x2F]) + a + b + dst


def SAVE(v: int, w: int) -> bytes:
    return bytes([0x09]) + lit(v) + addr(w)


def COMPARE(w: int, v: int) -> bytes:
    return bytes([0x03]) + addr(w) + lit(v)


def label(name):
    return ("label", name)


def target(name):
    return ("target", name)


def vtarget(name, delta=0):
    return ("vtarget", name, delta)


def assemble(items) -> tuple:
    """items: bytes | ('label', n) | ('target', n) | ('vtarget', n, delta). Returns (block, labels)."""
    off = HDR
    labels = {}
    for it in items:
        if isinstance(it, tuple):
            if it[0] == "label":
                labels[it[1]] = off
            else:
                off += 3
        else:
            off += len(it)
    body = bytearray()
    for it in items:
        if isinstance(it, tuple):
            if it[0] == "label":
                continue
            if it[0] == "target":
                v = labels[it[1]] + VB
            else:
                v = labels[it[1]] + it[2] + VB
            body += bytes([0x01, v & 0xFF, (v >> 8) & 0xFF])
        else:
            body += it
    ptr = (0x0101).to_bytes(2, "little") + (0x9914).to_bytes(2, "little")
    header = (0x1388).to_bytes(2, "little") + ptr * 5
    assert len(header) == HDR
    return header + bytes(body), labels


def program(items):
    block, labels = assemble(items)
    return C.Program(block), labels


def dispatch_block(n_entries=3):
    """AND on 0xC04F with literal 0x7F into V, then ON_GOTO on V; handler k prints one text."""
    names = ["h%d" % k for k in range(n_entries)]
    texts = ["ZERO ONE", "ONE TWO", "TWO THREE", "THREE FOUR"] + ["ENTRY %d X" % k for k in range(20)]
    items = [AND(addr(C04F), lit(0x7F), addr(V)),
             bytes([0x25]) + addr(V) + lit(n_entries)]
    items += [target(n) for n in names]
    for k, n in enumerate(names):
        items += [label(n), PRINT(texts[k]), bytes([0x00])]
    return items, texts[:n_entries]


# ---- codec and assembler sanity ----------------------------------------------

def test_codec_roundtrip_matches_decoder():
    s = "YOU HAVE ENTERED, SOMEWHERE!"
    payload = encode_text(s)
    assert C.decode_text(payload) == s


def test_string_operand_is_read_back_by_the_walk():
    prog, _ = program([PRINT("HELLO THERE."), bytes([0x00])])
    assert prog.n == 2
    assert prog.string_text(prog.insts[0]) == "HELLO THERE."


# ---- positive dispatch ---------------------------------------------------------

def test_positive_dispatch_hits_and_controls_miss():
    items, texts = dispatch_block(3)
    prog, _ = program(items)
    d = prog.dispatch()
    assert len(d["ands"]) == 1 and d["ands"][0]["qualifying"] and d["ands"][0]["V"] == V
    assert len(d["pairs"]) == 1
    pair = d["pairs"][0]
    assert pair["selector_word"] == V and len(pair["entries"]) == 3
    primary = C.choose_primary(d["pairs"])
    assert primary is pair
    # value 129 -> index 1 -> handler h1 -> "ONE TWO"
    res = C.score_triple(prog, d["pairs"], {"value": 129, "text": texts[1]}, primary)
    assert res["status"] == "scoreable" and res["hit"] is True and res["index"] == 1
    assert res["specificity_other_entries"] == 0
    assert res["straight_first_is_observed"] is True
    for name in C.CONTROLS:
        assert res["controls"][name]["result"] == "miss"


def test_index_is_value_and_0x7f():
    items, texts = dispatch_block(3)
    prog, _ = program(items)
    d = prog.dispatch()
    res = C.score_triple(prog, d["pairs"], {"value": 0x80 | 2, "text": texts[2]}, d["pairs"][0])
    assert res["index"] == 2 and res["hit"] is True


def test_out_of_range_index_is_a_miss_not_dropped():
    items, texts = dispatch_block(3)
    prog, _ = program(items)
    d = prog.dispatch()
    res = C.score_triple(prog, d["pairs"], {"value": 0x80 | 13, "text": texts[0]}, d["pairs"][0])
    assert res["status"] == "scoreable" and res["hit"] is False and res["index"] == 13


def test_wrong_text_is_a_miss():
    items, texts = dispatch_block(3)
    prog, _ = program(items)
    d = prog.dispatch()
    res = C.score_triple(prog, d["pairs"], {"value": 128, "text": "NOT IN THE TABLE"}, d["pairs"][0])
    assert res["hit"] is False


def test_controls_hit_when_text_sits_on_neighbour():
    # the text belongs to entry 1, but the value selects entry 0: the k+1 control hits it
    items, texts = dispatch_block(3)
    prog, _ = program(items)
    d = prog.dispatch()
    res = C.score_triple(prog, d["pairs"], {"value": 128, "text": texts[1]}, d["pairs"][0])
    assert res["hit"] is False
    assert res["controls"]["index_plus_1"]["result"] == "hit"


# ---- V overwritten / read-only use ----------------------------------------------

def test_v_overwritten_between_and_and_on_breaks_the_dispatch():
    items, _ = dispatch_block(3)
    items = [items[0], SAVE(5, V)] + items[1:]
    prog, _ = program(items)
    d = prog.dispatch()
    assert d["pairs"] == []
    assert d["ands"][0]["overwritten_at"]


def test_read_only_compare_on_v_does_not_break_the_dispatch():
    items, _ = dispatch_block(3)
    items = [items[0], COMPARE(V, 3)] + items[1:]
    prog, _ = program(items)
    assert len(prog.dispatch()["pairs"]) == 1


# ---- refusals and bounds ---------------------------------------------------------

def test_bad_target_is_refused_as_unresolved():
    items = [AND(addr(C04F), lit(0x7F), addr(V)), label("on"),
             bytes([0x25]) + addr(V) + lit(2), vtarget("on", 2), target("ok"),
             label("ok"), PRINT("FINE"), bytes([0x00])]
    prog, _ = program(items)
    d = prog.dispatch()
    pair = d["pairs"][0]
    assert pair["entries"][0]["idx"] is None
    assert pair["entries"][0]["reason"] == "not-instruction-start"
    res = C.score_triple(prog, d["pairs"], {"value": 128, "text": "FINE"}, pair)
    assert res["status"] == "unscoreable" and res["reason"].startswith("handler-unresolved")


def test_no_and_gives_no_pattern():
    prog, _ = program([PRINT("ALONE"), bytes([0x00])])
    d = prog.dispatch()
    assert d["ands"] == [] and d["pairs"] == []
    assert C._unscoreable_reason({"and_pattern": 0, "qualifying_ands": 0, "pairs": []}, True, True) == "no-and"


def test_destination_not_address_is_recorded_and_unused():
    items = [AND(addr(C04F), lit(0x7F), lit(5)), bytes([0x25]) + addr(V) + lit(1), target("h"),
             label("h"), PRINT("X"), bytes([0x00])]
    prog, _ = program(items)
    d = prog.dispatch()
    assert d["ands"][0]["qualifying"] is False and d["ands"][0]["reason"] == "destination-not-address"
    assert d["pairs"] == []
    info = {"and_pattern": 1, "qualifying_ands": 0, "pairs": []}
    assert C._unscoreable_reason(info, True, True) == "destination-not-address"


def test_no_qualifying_on_selecting_v():
    items = [AND(addr(C04F), lit(0x7F), addr(V)), SAVE(1, 0x1234), bytes([0x00])]
    prog, _ = program(items)
    assert prog.dispatch()["pairs"] == []


def test_gosub_and_return_reach_both_strings():
    items = [bytes([0x02]), target("sub"), PRINT("AFTER CALL"), bytes([0x00]),
             label("sub"), PRINT("IN SUB"), bytes([0x13])]
    prog, _ = program(items)
    w = prog.walk(0)
    assert set(w["texts"]) == {"AFTER CALL", "IN SUB"}
    assert [t["why"] for t in w["terminals"]] == ["EXIT"]


def test_return_with_empty_stack_ends_the_path():
    prog, _ = program([bytes([0x13]), PRINT("UNREACHED"), bytes([0x00])])
    w = prog.walk(0)
    assert w["texts"] == {}
    assert w["terminals"] == [{"offset": 22, "why": "return-empty-stack"}]


def test_if_arms_both_followed():
    items = [bytes([0x16]), bytes([0x01]), target("far"), PRINT("AFTER GOTO"), bytes([0x00]),
             label("far"), PRINT("FAR"), bytes([0x00])]
    prog, _ = program(items)
    w = prog.walk(0)
    assert set(w["texts"]) == {"FAR", "AFTER GOTO"}


def test_goto_cycle_terminates_with_no_texts():
    items = [label("loop"), bytes([0x01]), target("loop")]
    prog, _ = program(items)
    w = prog.walk(0)
    assert w["states"] == 1 and w["cap_hit"] is False and w["frontier"] == [] and w["texts"] == {}


def test_recursive_gosub_is_bounded_by_stack_depth():
    items = [label("r"), bytes([0x02]), target("r"), PRINT("NEVER"), bytes([0x00])]
    prog, _ = program(items)
    w = prog.walk(0)
    assert w["cap_hit"] is False
    assert any(f["reason"] == "stack-depth" for f in w["frontier"])
    assert w["states"] <= C.MAX_STACK + 3


def test_straight_path_first_string_and_branch_stop():
    prog, _ = program([PRINT("FIRST"), PRINT("SECOND"), bytes([0x00])])
    s = prog.straight(0)
    assert s["text"] == "FIRST" and s["stop"] == "string"
    prog2, _ = program([bytes([0x01]), target("x"), label("x"), PRINT("LATER"), bytes([0x00])])
    s2 = prog2.straight(0)
    assert s2["text"] is None and s2["stop"] == "branch:GOTO"


def test_primary_is_nearest_following_on():
    pairs = [{"and_offset": 100, "on_offset": 90}, {"and_offset": 100, "on_offset": 140},
             {"and_offset": 100, "on_offset": 120}]
    assert C.choose_primary(pairs)["on_offset"] == 120
    assert C.choose_primary([{"and_offset": 100, "on_offset": 90}]) is None


def test_control_index_rules():
    assert C.control_index("index_plus_1", 11, 12) is None
    assert C.control_index("index_minus_1", 0, 12) is None
    assert C.control_index("index_plus_1", 1, 12) == 2
    assert C.control_index("cyclic_shift", 5, 12) == 11
    assert all(C.cyclic_shift(k, 12) != k for k in range(12))
    assert sorted(C.cyclic_shift(k, 12) for k in range(12)) == list(range(12))


# ---- verdict rule (pre-registered) ------------------------------------------------

def _row(block, value, hit, controls_hit=False):
    ctrl = {name: {"result": "hit" if controls_hit else "miss"} for name in C.CONTROLS}
    return {"status": "scoreable", "block": block, "value": value, "hit": hit, "controls": ctrl}


def test_verdict_supported_requires_everything():
    rows = [_row("A", v, True) for v in range(5)] + [_row("B", v, True) for v in range(5, 10)]
    assert C.verdict_of(rows)["verdict"] == "supported"


def test_verdict_supported_fails_when_a_control_is_high():
    rows = [_row("A", v, True) for v in range(5)] + [_row("B", v, True) for v in range(5, 10)]
    for r in rows[:4]:  # 4 of 10 controls hit = 40 %, above the 30 % line
        r["controls"]["index_plus_1"]["result"] = "hit"
    assert C.verdict_of(rows)["verdict"] == "inconclusive"


def test_verdict_supported_fails_with_one_block():
    rows = [_row("A", v, True) for v in range(10)]
    assert C.verdict_of(rows)["verdict"] == "inconclusive"


def test_verdict_contradicted_at_or_below_30_percent_on_five_or_more():
    rows = [_row("A", v, False) for v in range(5)] + [_row("B", 9, True)]
    assert C.verdict_of(rows)["verdict"] == "contradicted"


def test_verdict_just_above_30_percent_is_inconclusive():
    rows = [_row("ECL1/18", 3, True), _row("ECL1/18", 5, True)] + [_row("ECL1/18", 128, False)] * 4
    v = C.verdict_of(rows)
    assert v["scoreable"] == 6 and v["hits"] == 2
    assert v["verdict"] == "inconclusive"


def test_verdict_under_five_scoreable_is_never_contradicted():
    rows = [_row("A", v, False) for v in range(4)]
    assert C.verdict_of(rows)["verdict"] == "inconclusive"
    assert C.verdict_of([])["verdict"] == "inconclusive"


# ---- refusals in the CLI and output -----------------------------------------------

def test_output_inside_install_is_refused(tmp_path):
    inst = tmp_path / "install"
    inst.mkdir()
    with pytest.raises(C.ToolError):
        C.validate_output(inst, inst / "out")


def test_output_in_repo_outside_data_is_refused():
    with pytest.raises(C.ToolError):
        C.validate_output(Path("C:/nowhere-install-xyz"), C.REPO_ROOT / "tools" / "x-out")


def test_missing_install_is_a_named_refusal(tmp_path, monkeypatch):
    monkeypatch.delenv("OPENUA_POR_INSTALL", raising=False)
    assert C.main(["-o", str(tmp_path / "o")]) == 2
    assert not (tmp_path / "o").exists()


def test_missing_observed_source_is_refused(tmp_path):
    with pytest.raises(C.ToolError):
        C.build_triples(tmp_path, {})


def test_output_folder_must_be_empty(tmp_path):
    inst = tmp_path / "install"
    inst.mkdir()
    out = tmp_path / "out"
    out.mkdir()
    (out / "old.txt").write_text("x", encoding="utf-8")
    with pytest.raises(C.ToolError):
        C.validate_output(inst, out)


def test_hypothesis_text_is_pre_registered_verbatim():
    doc = C.__doc__
    assert "H-T: In an ECL block, find every AND reading word 0xC04F with literal 0x7F; let V be its destination variable." in doc
    assert "supported: hits >= 90%" in doc and "contradicted: hits <= 30%" in doc


# ---- real install (skipped without OPENUA_POR_INSTALL) -----------------------------

INSTALL = os.environ.get("OPENUA_POR_INSTALL")
needs_install = pytest.mark.skipif(not INSTALL, reason="set OPENUA_POR_INSTALL to a PoR install folder")
OBSERVED = C.DEFAULT_OBSERVED
needs_observed = pytest.mark.skipif(
    not (OBSERVED / C.SOURCE_TABLE_GEO2).is_file() or not (OBSERVED / C.SOURCE_NEWPHLAN).is_file(),
    reason="observed-text sources not present under data/work")


@needs_install
@needs_observed
def test_real_two_runs_are_byte_identical(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    assert C.main(["--install", INSTALL, "-o", str(a)]) == 0
    assert C.main(["--install", INSTALL, "-o", str(b)]) == 0
    for name in ("por_ecl_cell_dispatch.json", "por_ecl_cell_dispatch.md"):
        assert (a / name).read_bytes() == (b / name).read_bytes()


@needs_install
@needs_observed
def test_real_output_is_outside_install_and_install_untouched(tmp_path):
    inst = Path(INSTALL)
    before = sorted(p.name for p in inst.rglob("*"))[:5000]
    out = tmp_path / "out"
    assert C.main(["--install", INSTALL, "-o", str(out)]) == 0
    assert not out.resolve().is_relative_to(inst.resolve())
    assert sorted(p.name for p in inst.rglob("*"))[:5000] == before


@needs_install
def test_real_refuses_output_inside_install(tmp_path):
    inst = Path(INSTALL)
    target_dir = inst / "por-ecl-cell-dispatch-test-refused"
    assert not target_dir.exists()
    assert C.main(["--install", INSTALL, "-o", str(target_dir)]) == 2
    assert not target_dir.exists()


@needs_install
@needs_observed
def test_real_primary_numbers_are_as_recorded(tmp_path):
    import json
    assert C.main(["--install", INSTALL, "-o", str(tmp_path / "r")]) == 0
    res = json.loads((tmp_path / "r" / "por_ecl_cell_dispatch.json").read_text(encoding="utf-8"))
    v = res["primary_verdict"]
    assert (v["verdict"], v["hits"], v["scoreable"]) == ("inconclusive", 2, 6)
    assert res["playable"] is False
