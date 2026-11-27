"""Tests for tools/por_ecl_cell_flow.py (T12.22; hypothesis H-F, playable: false).

Synthetic ECL blocks are assembled in memory: header, qualifying ANDs, SAVE/ADD/COMPARE/IF_*, counter
searches, ON_GOTO tables, PRINT strings. They test the Stage A rules (direct selector, copied selector,
bounded search, overwritten variable, unresolved), the variants, the Stage B verdict thresholds and the
stage separation. The real-install tests run only when OPENUA_POR_INSTALL names a PoR install folder,
and they are skipped otherwise. Nothing here writes into the install.
"""
import inspect
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl as pe  # noqa: E402
import por_ecl_cell_flow as F  # noqa: E402

VB = 0x98FE
V_ADDR = 0x6E79
V2_ADDR = 0x6E82
S_ADDR = 0x9800
C04F = 0xC04F


# ---- synthetic assembler (test only) ---------------------------------------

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
    nbytes = 3 * len(vals) // 4
    return bits.to_bytes(nbytes, "big")


def lit(v):
    return bytes([0x00, v & 0xFF])


def word(v):
    return bytes([0x02, v & 0xFF, (v >> 8) & 0xFF])


def addr(a):
    return bytes([0x01, a & 0xFF, (a >> 8) & 0xFF])


def op_text(s):
    payload = encode_text(s)
    return bytes([0x80, len(payload)]) + payload


class Asm:
    """Two-pass assembler: labels are resolved to block offsets (targets are fixed-size)."""

    def __init__(self):
        self.items = []

    def label(self, name):
        self.items.append(("label", name))

    def ins(self, fn):
        self.items.append(("bytes", fn))

    def build(self) -> bytes:
        labels: dict = {}

        class _Any(dict):
            def __missing__(self, k):
                return HDR_LEN

        def emit(lbls):
            out = bytearray()
            for kind, val in self.items:
                if kind == "bytes":
                    out += val(lbls)
            return bytes(out)

        def offsets(lbls):
            off = HDR_LEN
            where = {}
            for kind, val in self.items:
                if kind == "label":
                    where[val] = off
                else:
                    off += len(val(lbls))
            return where

        first = offsets(_Any())
        labels.update(first)
        body = emit(labels)
        header = bytearray(HDR_LEN)
        header[0:2] = (0x1388).to_bytes(2, "little")
        for k in range(5):
            base = 2 + 4 * k
            header[base:base + 2] = (0x0101).to_bytes(2, "little")
            header[base + 2:base + 4] = ((VB + labels["entry"]) & 0xFFFF).to_bytes(2, "little")
        return bytes(header) + body


HDR_LEN = pe.ECL_HEADER_LEN


def jump(op, name):
    """An opcode with one target operand (GOTO 0x01, GOSUB 0x02)."""
    return lambda lbls: bytes([op]) + addr((VB + lbls[name]) & 0xFFFF)


def fixed(b):
    return lambda lbls: b


def on_gosub_or_goto(op, sel, names):
    return lambda lbls: (bytes([op]) + addr(sel) + lit(len(names)) +
                         b"".join(addr((VB + lbls[n]) & 0xFFFF) for n in names))


def and_pattern(dest, lit_first=False):
    if lit_first:
        return fixed(bytes([0x2F]) + lit(0x7F) + addr(C04F) + addr(dest))
    return fixed(bytes([0x2F]) + addr(C04F) + lit(0x7F) + addr(dest))


def rec_block(block_bytes: bytes, key="ECLT/1", block_id=1):
    # the tests check every plane-2 byte, so ask for all 256 values (synthetic blocks have no GEO pair)
    return F.analyse_block(block_bytes, key, "ECLT.DAX", block_id, pair_values=range(256))


def value_of(rec, variant, b):
    return rec["variants"][variant]["values"][str(b)]


def identity_block(n_entries: int, dest=V_ADDR, lit_first=False):
    """AND C04F,7F -> dest; ON_GOTO dest with n entries; each entry prints its own text then EXIT."""
    a = Asm()
    a.label("entry")
    a.ins(and_pattern(dest, lit_first))
    a.ins(on_gosub_or_goto(0x25, dest, ["h%d" % i for i in range(n_entries)]))
    a.ins(fixed(bytes([0x00])))  # fall-through after an out-of-range index: EXIT
    for i in range(n_entries):
        a.label("h%d" % i)
        a.ins(fixed(bytes([0x11]) + op_text("HANDLER %d WORDS" % i)))
        a.ins(fixed(bytes([0x00])))
    return a.build()


# ---- Stage A: the rules on synthetic blocks ---------------------------------

def test_direct_selector_identity_and_mask():
    rec = rec_block(identity_block(4))
    assert rec["status"] == "resolved"
    v = rec["variants"]["A-dest-op2"]
    assert v["derivation"]["pattern"] == "direct"
    assert v["mask_invariant"] is True
    assert v["form"]["form"] == "identity: index = V"
    # b = 2 and b = 130 share V = 2 (the 0x7F mask); index 2 is the third entry
    for b in (2, 130):
        r = value_of(rec, "A-dest-op2", b)
        assert r["kind"] == "dispatch" and r["index"] == 2
    # V = 5 is beyond the 4-entry table: a no-handler, index out of range
    r = value_of(rec, "A-dest-op2", 5)
    assert r["kind"] == "no-handler" and r["reason"] == "index-out-of-range"
    tbl = list(v["tables"].values())[0]
    assert tbl["count"] == 4
    assert tbl["entries"][2]["texts"] == ["HANDLER 2 WORDS"]


def test_copied_selector_is_followed():
    a = Asm()
    a.label("entry")
    a.ins(and_pattern(V_ADDR))
    a.ins(fixed(bytes([0x09]) + addr(V_ADDR) + addr(0x6E7B)))  # SAVE V -> W (copy)
    a.ins(on_gosub_or_goto(0x25, 0x6E7B, ["h0", "h1", "h2"]))
    a.ins(fixed(bytes([0x00])))
    for i in range(3):
        a.label("h%d" % i)
        a.ins(fixed(bytes([0x11]) + op_text("COPY %d WORDS" % i)))
        a.ins(fixed(bytes([0x00])))
    rec = rec_block(a.build())
    assert rec["status"] == "resolved"
    assert value_of(rec, "A-dest-op2", 1)["index"] == 1
    assert value_of(rec, "A-dest-op2", 1)["kind"] == "dispatch"
    assert rec["variants"]["A-dest-op2"]["derivation"]["pattern"] == "copied-selector"


def search_block(bound: int, n_entries: int, lit_first=False):
    """The ECL2/20 shape: counter S from 0, COMPARE S with V (IF_EQ -> GOTO on), COMPARE S with
    the bound (IF_GT -> EXIT), ADD 1 to S, GOTO the compare; then ON_GOTO on S."""
    a = Asm()
    a.label("entry")
    a.ins(and_pattern(V2_ADDR, lit_first))
    a.ins(fixed(bytes([0x09]) + lit(0) + addr(S_ADDR)))            # SAVE 0 -> S
    a.label("loop")
    a.ins(fixed(bytes([0x03]) + addr(S_ADDR) + addr(V2_ADDR)))     # COMPARE S, V
    a.ins(fixed(bytes([0x16])))                                    # IF_EQ
    a.ins(jump(0x01, "dispatch"))                                  #   GOTO dispatch (taken arm)
    a.ins(fixed(bytes([0x03]) + addr(S_ADDR) + lit(bound)))        # COMPARE S, bound
    a.ins(fixed(bytes([0x19])))                                    # IF_GT
    a.ins(fixed(bytes([0x00])))                                    #   EXIT (taken arm)
    a.ins(fixed(bytes([0x04]) + lit(1) + addr(S_ADDR) + addr(S_ADDR)))  # ADD 1 -> S
    a.ins(jump(0x01, "loop"))                                      # GOTO loop
    a.label("dispatch")
    a.ins(on_gosub_or_goto(0x25, S_ADDR, ["h%d" % i for i in range(n_entries)]))
    a.ins(fixed(bytes([0x00])))
    for i in range(n_entries):
        a.label("h%d" % i)
        a.ins(fixed(bytes([0x11]) + op_text("SEARCH %d WORDS" % i)))
        a.ins(fixed(bytes([0x00])))
    return a.build()


def test_bounded_search_gives_identity_within_bound():
    rec = rec_block(search_block(bound=2, n_entries=3))
    v = rec["variants"]["A-dest-op2"]
    assert v["derivation"]["pattern"] == "bounded-search"
    assert v["mask_invariant"] is True
    for b in (0, 1, 2, 128, 129):
        r = value_of(rec, "A-dest-op2", b)
        assert r["kind"] == "dispatch" and r["index"] == (b & 0x7F), b
    # V = 3 (one past the bound) matches the counter at 3: out of range for a 3-entry table
    assert value_of(rec, "A-dest-op2", 3)["kind"] == "no-handler"
    # V >= 4: the bound check exits first
    r = value_of(rec, "A-dest-op2", 9)
    assert r["kind"] == "no-handler" and r["reason"] == "exit"


def test_if_arm_swap_changes_the_search_outcome():
    blob = search_block(bound=2, n_entries=3)
    rec = rec_block(blob)
    swapped = rec["variants"]["C-if-arms-swapped"]
    assert swapped["form"]["form"] != "identity: index = V"
    assert rec["variants"]["A-dest-op2"]["form"]["form"] == "identity: index = V"


def test_overwritten_variable_is_not_a_dispatch():
    a = Asm()
    a.label("entry")
    a.ins(and_pattern(V_ADDR))
    a.ins(fixed(bytes([0x09]) + lit(9) + addr(V_ADDR)))           # SAVE 9 -> V (overwrites)
    a.ins(on_gosub_or_goto(0x25, V_ADDR, ["h%d" % i for i in range(12)]))
    a.ins(fixed(bytes([0x00])))
    for i in range(12):
        a.label("h%d" % i)
        a.ins(fixed(bytes([0x11]) + op_text("OVER %d WORDS" % i)))
        a.ins(fixed(bytes([0x00])))
    rec = rec_block(a.build())
    for b in (0, 3, 9, 130):
        r = value_of(rec, "A-dest-op2", b)
        assert r["kind"] != "dispatch", b
    assert rec["variants"]["A-dest-op2"]["status"] != "resolved"


def test_unresolved_unknown_tainted_selector():
    a = Asm()
    a.label("entry")
    a.ins(and_pattern(V_ADDR))
    # GETTABLE (not modelled): its address operands are written with an unknown value
    a.ins(fixed(bytes([0x2A]) + addr(0xB255) + addr(V_ADDR) + addr(0x4A35)))
    a.ins(on_gosub_or_goto(0x25, V_ADDR, ["h0", "h1"]))
    a.ins(fixed(bytes([0x00])))
    for i in range(2):
        a.label("h%d" % i)
        a.ins(fixed(bytes([0x11]) + op_text("UNK %d WORDS" % i)))
        a.ins(fixed(bytes([0x00])))
    rec = rec_block(a.build())
    r = value_of(rec, "A-dest-op2", 1)
    assert r["kind"] == "unresolved"
    assert "unknown-selector" in r["reason"]
    assert rec["variants"]["A-dest-op2"]["status"] == "unresolved"


def test_no_and_gives_no_and_status():
    a = Asm()
    a.label("entry")
    a.ins(fixed(bytes([0x09]) + lit(1) + addr(V_ADDR)))
    a.ins(fixed(bytes([0x00])))
    rec = rec_block(a.build())
    assert rec["status"] == "no-and"


def test_dest_in_place_reading_is_a_labelled_variant():
    rec = rec_block(identity_block(4))
    assert rec["variants"]["A-dest-op2"]["status"] == "resolved"
    b = rec["variants"]["B-dest-in-place"]
    assert b["status"] != "resolved"  # the ON reads [0x6E79], which the in-place write never sets
    assert b["dest_mode"] == "inplace"


def test_two_dispatch_tables_for_one_value_are_ambiguous():
    # COMPARE_AND leaves the flags unknown, so IF_EQ explores both arms: one arm reaches the ON at
    # "first", the other the ON at "second". Both select on V, so one value has two dispatch outcomes.
    a = Asm()
    a.label("entry")
    a.ins(and_pattern(V_ADDR))
    a.ins(fixed(bytes([0x14]) + lit(0) + lit(0) + lit(0) + lit(0)))  # COMPARE_AND: flags unknown
    a.ins(fixed(bytes([0x16])))                                      # IF_EQ: both arms
    a.ins(jump(0x01, "second"))
    a.label("first")
    a.ins(on_gosub_or_goto(0x25, V_ADDR, ["x0", "x1"]))
    a.ins(fixed(bytes([0x00])))
    a.label("second")
    a.ins(on_gosub_or_goto(0x25, V_ADDR, ["y0", "y1"]))
    a.ins(fixed(bytes([0x00])))
    for n in ("x0", "x1", "y0", "y1"):
        a.label(n)
        a.ins(fixed(bytes([0x11]) + op_text("AMB %s WORDS" % n.upper())))
        a.ins(fixed(bytes([0x00])))
    rec = rec_block(a.build())
    r = value_of(rec, "A-dest-op2", 0)
    assert r["kind"] == "ambiguous", r
    assert r["reason"].startswith("distinct-dispatch-outcomes=2")


def test_decode_refusals_are_recorded_not_raised():
    block = bytearray(identity_block(2))
    block[HDR_LEN] = 0xFE  # an opcode outside the table at the entry (replaces the AND)
    prog = F.Prog(bytes(block))
    assert HDR_LEN in prog.err and prog.err[HDR_LEN].startswith("unknown-opcode")
    rec = F.analyse_block(bytes(block), "ECLT/9", "ECLT.DAX", 9)
    assert rec["decode_errors"]


def test_walk_follows_gosub_and_stops_at_exit():
    a = Asm()
    a.label("entry")
    a.ins(jump(0x02, "sub"))                                       # GOSUB sub
    a.ins(fixed(bytes([0x11]) + op_text("AFTER THE CALL")))        # return site
    a.ins(fixed(bytes([0x00])))
    a.label("sub")
    a.ins(fixed(bytes([0x11]) + op_text("INSIDE THE CALL")))
    a.ins(fixed(bytes([0x13])))                                    # RETURN
    prog = F.Prog(a.build())
    w = F.walk_texts(prog, prog.roots[0]["offset"])
    assert w["texts"] == ["INSIDE THE CALL", "AFTER THE CALL"]
    assert F.straight_first(prog, prog.roots[0]["offset"]) is None  # the first op branches


# ---- Stage B: verdict thresholds (pure functions) ------------------------------

def _row(block, value, hit, controls=(False, False, False), group="primary"):
    ctl = {name: {"index": 0, "hit": c} for name, c in zip(F.CONTROLS, controls)}
    return {"status": "scoreable", "block": block, "value": value, "hit": hit, "group": group,
            "controls": ctl, "first_string_matches": False}


def test_verdict_supported_needs_two_blocks_and_five_values():
    rows = [_row("ECLA/1", v, True) for v in range(6)] + [_row("ECLB/2", v, True) for v in range(6, 12)]
    assert F.verdict_of(rows)["verdict"] == "supported"


def test_verdict_one_block_needs_ten_values():
    rows = [_row("ECLA/1", v, True) for v in range(10)]
    v = F.verdict_of(rows)
    assert v["verdict"] == "supported-one-block" and v["one_block"] == "ECLA/1"
    rows9 = [_row("ECLA/1", x, True) for x in range(9)]
    assert F.verdict_of(rows9)["verdict"] != "supported-one-block"


def test_control_exactly_thirty_percent_passes_and_above_fails():
    rows = [_row("ECLA/1", x, True, controls=(False, False, False)) for x in range(10)]
    rows[0]["controls"]["index_plus_1"]["hit"] = True
    rows[1]["controls"]["index_plus_1"]["hit"] = True
    rows[2]["controls"]["index_plus_1"]["hit"] = True            # 3 of 10 = 30 %: passes
    assert F.verdict_of(rows)["verdict"] == "supported-one-block"
    rows[3]["controls"]["index_plus_1"]["hit"] = True            # 4 of 10 = 40 %: fails
    assert F.verdict_of(rows)["verdict"] != "supported-one-block"


def test_contradicted_needs_five_scoreable_and_at_most_thirty_percent():
    rows = [_row("ECLA/1", x, x < 1) for x in range(6)]          # 1 of 6 = 16.7 %
    assert F.verdict_of(rows)["verdict"] == "contradicted"
    rows4 = [_row("ECLA/1", x, False) for x in range(4)]
    assert F.verdict_of(rows4)["verdict"] == "inconclusive"


def test_zero_scoreable_is_inconclusive():
    assert F.verdict_of([])["verdict"] == "inconclusive"


def test_non_primary_rows_stay_outside_the_verdict():
    rows = [_row("ECLA/1", x, True, group="partial") for x in range(12)]
    assert F.verdict_of(rows)["verdict"] == "inconclusive"


# ---- stage separation and refusals ---------------------------------------------

def test_stage_a_takes_no_observed_input():
    params = list(inspect.signature(F.predict).parameters)
    assert params == ["install"]
    for fn in (F.predict, F.analyse_block, F.run_predict):
        src = inspect.getsource(fn)
        assert "build_triples" not in src
        assert "observed_dir" not in src


def test_cli_predict_refuses_observed_dir(tmp_path):
    with pytest.raises(SystemExit) as exc:
        F.main(["predict", "--install", str(tmp_path), "-o", str(tmp_path / "out"),
                "--observed-dir", str(tmp_path)])
    assert exc.value.code == 2


def test_stage_b_refuses_a_changed_predictions_file(tmp_path):
    pred_path = tmp_path / "predictions.json"
    pred_path.write_text('{"schema": "openua.por-ecl-cell-flow.predictions"}\n', encoding="utf-8")
    good = F.hashlib.sha256(pred_path.read_bytes()).hexdigest()
    (tmp_path / F.SIDECAR).write_text(good + "  predictions.json\n", encoding="utf-8")
    F._load_predictions(pred_path, None)  # the recorded hash matches: accepted
    pred_path.write_text('{"schema": "openua.por-ecl-cell-flow.predictions", "x": 1}\n', encoding="utf-8")
    with pytest.raises(F.ToolError, match="differs"):
        F._load_predictions(pred_path, None)
    with pytest.raises(F.ToolError, match="differs"):
        F._load_predictions(pred_path, "0" * 64)


def test_stage_b_needs_a_recorded_hash(tmp_path):
    pred_path = tmp_path / "predictions.json"
    pred_path.write_text("{}\n", encoding="utf-8")
    with pytest.raises(F.ToolError, match="no recorded hash"):
        F._load_predictions(pred_path, None)


def test_output_refused_inside_install(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    with pytest.raises(F.ToolError, match="inside the install"):
        F.validate_output(install, install / "out")


def test_output_refused_when_foreign_files_present(tmp_path):
    out = tmp_path / "out"
    out.mkdir()
    (out / "notes.txt").write_text("x", encoding="utf-8")
    with pytest.raises(F.ToolError, match="did not write"):
        F.validate_output(tmp_path / "install", out)


def test_predictions_sidecar_matches_its_file_when_present():
    folder = Path(__file__).resolve().parent.parent / "data" / "work" / "por-ecl-cell-flow"
    side = folder / F.SIDECAR
    if not side.is_file():
        pytest.skip("no Stage A output in data/work (run predict first)")
    digest = side.read_text(encoding="utf-8").split()[0]
    assert F.hashlib.sha256((folder / F.PREDICTIONS).read_bytes()).hexdigest() == digest


# ---- real install (skipped without OPENUA_POR_INSTALL) ---------------------------

INSTALL_ENV = os.environ.get("OPENUA_POR_INSTALL")
needs_install = pytest.mark.skipif(not INSTALL_ENV, reason="OPENUA_POR_INSTALL is not set")


@needs_install
def test_real_predict_is_byte_identical_across_two_runs(tmp_path):
    install = Path(INSTALL_ENV)
    a = F.run_predict(install, tmp_path / "run1")
    b = F.run_predict(install, tmp_path / "run2")
    assert a["sha256"] == b["sha256"]
    assert (tmp_path / "run1" / F.PREDICTIONS).read_bytes() == (tmp_path / "run2" / F.PREDICTIONS).read_bytes()


@needs_install
def test_real_predict_leaves_the_install_untouched(tmp_path):
    install = Path(INSTALL_ENV)
    before = F.install_hashes(install)
    F.run_predict(install, tmp_path / "run")
    assert F.install_hashes(install) == before


@needs_install
def test_real_predict_refuses_output_inside_install():
    install = Path(INSTALL_ENV)
    with pytest.raises(F.ToolError):
        F.run_predict(install, install / "por-ecl-cell-flow")


@needs_install
def test_real_known_structure(tmp_path):
    install = Path(INSTALL_ENV)
    pred = F.predict(install)
    assert pred["blocks"]["ECL1/18"]["status"] == "resolved"
    a = pred["variants"]["A-dest-op2"]["blocks"]
    assert a["ECL1/18"]["values"]["3"]["index"] == 3
    assert a["ECL2/20"]["derivation"]["pattern"] == "bounded-search"
    assert a["ECL2/20"]["values"]["17"]["index"] == 17
    assert a["ECL2/20"]["values"]["149"]["kind"] == "no-handler"  # 149 & 0x7F = 21, past the 21-entry table
    assert pred["playable"] is False
