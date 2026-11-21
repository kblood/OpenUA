"""Tests for tools/por_plane3_field_layout_probe.py (the PoR plane-3 direction-field bit layout).

Synthetic tests hand-encode small 8086 routines in the same shape as the decoded PoR code (frame
bytes at [bp+6]/[bp+8]/[bp+10], row*16+col index, es [di+disp] plane access) and need no install.
Each one has a falsifier: a changed byte must change the reported fact. The retail tests run only
when a pinned PoR install is present (OPENUA_POR_INSTALL, or data/work/por-geo-run/POOLRAD) and pin
the byte facts the probe reports. They test no PoR semantics beyond those bytes. Nothing here writes
a file (the probe is called, never its CLI).
"""
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_plane3_field_layout_probe as pf  # noqa: E402
import por_loadpieces_handler as lh  # noqa: E402
import por_door_caller_probe as dcp  # noqa: E402

REPO = Path(__file__).resolve().parents[1]
RETAIL_INSTALL = Path(os.environ["OPENUA_POR_INSTALL"]) if os.environ.get("OPENUA_POR_INSTALL") \
    else REPO / "data" / "work" / "por-geo-run" / "POOLRAD"
HAVE_RETAIL = (RETAIL_INSTALL / "GAME.OVR").is_file() and (RETAIL_INSTALL / "START.EXE").is_file()
needs_retail = pytest.mark.skipif(not HAVE_RETAIL, reason="pinned PoR install not present")


def _h(s: str) -> bytes:
    return bytes.fromhex(s.replace(" ", ""))


# row = [bp+8], col = [bp+10]; index = row*16 + col (mov al,[bp+10]; cbw; mov dx,ax; mov al,[bp+8]; cbw;
# mov cl,4; shl ax,cl; les di,[0x6a5c]; add di,ax; add di,dx)
IDX = "8a460a 98 8bd0 8a4608 98 b104 d3e0 c43e5c6a 03f8 03fa"
P3_LOAD = "268a850003"           # es mov al,[di+0x300]
P3_STORE_BL = "26889d0003"       # es mov [di+0x300],bl
PROLOGUE = "55 89e5"
EPILOGUE = "5d ca0600"           # pop bp; retf 6


def set_arm(d, and_m, or_k=None, store=True):
    s = "3c%02x" % d + IDX + P3_LOAD + "24%02x" % and_m
    if or_k is not None:
        s += "0c%02x" % or_k
    s += "8ad8"                  # mov bl,al
    if store:
        s += P3_STORE_BL
    return _h(s)


def writer_fn(arms):
    return _h(PROLOGUE) + b"".join(arms) + _h(EPILOGUE)


def clear_arm(d, and_m, store=True):
    return set_arm(d, and_m, None, store)


def field_arm(d, mask, shift=None, cx=False):
    s = "3c%02x" % d + IDX + P3_LOAD + "24%02x" % mask
    if shift:
        s += ("b9%02x00" % shift if cx else "b1%02x" % shift) + "d3e8"
    s += "8846fe"                # mov [bp-2],al
    return _h(s)


def reader_fn(arms):
    return _h(PROLOGUE) + b"".join(arms) + _h("c646fe01") + _h(EPILOGUE)


def gate_arm(d, load_code, mask, shift):
    s = "3c%02x" % d + IDX + "268a" + load_code + "24%02x" % mask
    if shift:
        s += "b9%02x00" % shift + "d3e8"
    s += "8846ff"               # mov [bp-1],al
    return _h(s)


def gate_fn(arms):
    return _h(PROLOGUE) + b"".join(arms) + _h(EPILOGUE)


PLANE0_LOAD = "05"              # es mov al,[di]
PLANE1_LOAD = "850001"          # es mov al,[di+0x100]


# the PoR layout, rebuilt synthetically (mask, value) per direction
GOOD_WRITER = [(6, 0x3F, 0x40), (4, 0xCF, 0x10), (2, 0xF3, 0x04), (0, 0xFC, 0x01)]
GOOD_CLEAR = [(6, 0x3F), (4, 0xCF), (2, 0xF3), (0, 0xFC)]
GOOD_READ = [(6, 0xC0, 6), (4, 0x30, 4), (2, 0x0C, 2), (0, 0x03, 0)]


def good_writer(over=None):
    over = over or {}
    return writer_fn([set_arm(d, over.get(d, (m, k))[0], over.get(d, (m, k))[1]) for d, m, k in GOOD_WRITER])


def good_clearer():
    return writer_fn([clear_arm(d, m) for d, m in GOOD_CLEAR])


def good_reader():
    return reader_fn([field_arm(d, m, s, cx=(s == 6)) for d, m, s in GOOD_READ])


def good_gate():
    return gate_fn([gate_arm(0, PLANE0_LOAD, 0xF0, 4), gate_arm(2, PLANE0_LOAD, 0x0F, 0),
                    gate_arm(4, PLANE1_LOAD, 0xF0, 4), gate_arm(6, PLANE1_LOAD, 0x0F, 0)])


def facts(data, kind):
    return pf.routine(data, 0, kind)


def by_dir(routine_doc):
    return {a["dir"]: a for a in routine_doc["arms"]}


# ---------------------------------------------------------------- synthetic: writer and clearer


def test_writer_arms_give_one_aligned_pair_per_direction():
    w = by_dir(facts(good_writer(), "set"))
    assert {d: (w[d]["pair_mask"], w[d]["pair_shift"], w[d]["value"]) for d in w} == {
        6: (0xC0, 6, 1), 4: (0x30, 4, 1), 2: (0x0C, 2, 1), 0: (0x03, 0, 1)}
    assert all(a["ok"] and a["problems"] == [] for a in w.values())


def test_writer_falsifier_non_pair_mask_is_refused():
    # and 0xF7 clears 0x08 as well as 0x04: not a 2-bit pair
    w = by_dir(facts(good_writer({2: (0xF7, 0x04)}), "set"))
    assert w[2]["ok"] is False
    assert any("not an aligned 2-bit pair" in p for p in w[2]["problems"])


def test_writer_falsifier_or_outside_pair_is_refused():
    w = by_dir(facts(good_writer({2: (0xF3, 0x05)}), "set"))
    assert w[2]["ok"] is False
    assert any("sets bits outside the pair" in p for p in w[2]["problems"])


def test_writer_falsifier_direction_compare_changes_the_set():
    arms = [set_arm(3, 0xF3, 0x04) if d == 2 else set_arm(d, m, k) for d, m, k in GOOD_WRITER]
    doc = facts(writer_fn(arms), "set")
    assert sorted(doc["dirs"]) != [0, 2, 4, 6]
    assert 3 in doc["dirs"] and 2 not in doc["dirs"]


def test_writer_falsifier_missing_store_is_refused():
    arms = [set_arm(d, m, k, store=(d != 4)) for d, m, k in GOOD_WRITER]
    w = by_dir(facts(writer_fn(arms), "set"))
    assert w[4]["ok"] is False
    assert any("es store of BL" in p for p in w[4]["problems"])


def test_writer_falsifier_load_from_plane_two_is_refused():
    # same shape, but the plane byte is +0x200 (not plane 3)
    arm = _h("3c02" + IDX + "268a850002" + "24f3" + "0c04" + "8ad8" + "26889d0002")
    w = by_dir(facts(writer_fn([arm]), "set"))
    assert w[2]["ok"] is False
    assert any("not plane 3" in p for p in w[2]["problems"])


def test_clearer_arms_clear_to_zero_and_do_not_or():
    c = by_dir(facts(good_clearer(), "clear"))
    assert {d: (c[d]["pair_mask"], c[d]["value"]) for d in c} == {
        6: (0xC0, 0), 4: (0x30, 0), 2: (0x0C, 0), 0: (0x03, 0)}
    bad = by_dir(facts(writer_fn([_h("3c02" + IDX + P3_LOAD + "24f3" + "0c04" + "8ad8" + P3_STORE_BL)]), "clear"))
    assert bad[2]["ok"] is False and any("clearer has an or" in p for p in bad[2]["problems"])


def test_index_is_row_times_16_plus_col_and_falsifier_swaps_it():
    doc = facts(good_writer(), "set")
    assert doc["index"] == {"ok": True, "row": "bp+8", "col": "bp+10", "scale": 16}
    swapped = IDX.replace("8a460a 98 8bd0 8a4608", "8a4608 98 8bd0 8a460a")
    data = _h(PROLOGUE) + b"".join(
        _h("3c%02x" % d + swapped + P3_LOAD + "24%02x" % m + "0c%02x" % k + "8ad8" + P3_STORE_BL)
        for d, m, k in GOOD_WRITER) + _h(EPILOGUE)
    doc2 = facts(data, "set")
    assert doc2["index"]["row"] == "bp+10" and doc2["index"]["col"] == "bp+8"


def test_gate_compares_are_extracted_and_falsifier_changes_bound():
    gate = _h(PROLOGUE + "807e0a00 7c00" + "807e0a0f 7f00" + "807e0800 7c00" + "807e080f 7e00" + EPILOGUE)
    g = facts(gate, "clear")["gates"]
    assert [(x["arg"], x["imm"]) for x in g] == [("col", 0), ("col", 15), ("row", 0), ("row", 15)]
    assert g[0]["next"].startswith("jl ")
    g2 = facts(_h(PROLOGUE + "807e0a0e 7c00" + EPILOGUE), "clear")["gates"]
    assert g2[0]["imm"] == 14


def test_es_access_decodes_plane_byte_and_refuses_other_modrm():
    assert pf._es_access(_h("26889d0003")) == {"ev": "es", "kind": "store", "reg": 3, "disp": 0x300}
    assert pf._es_access(_h("268a05")) == {"ev": "es", "kind": "load", "reg": 0, "disp": 0}
    assert pf._es_access(_h("268a850001"))["disp"] == 0x100
    # rm 4 (si) is not the [di] form: refused
    assert pf._es_access(_h("268a8400 03")) is None


# ---------------------------------------------------------------- synthetic: reader


def test_reader_masks_and_shifts_agree_with_writer():
    r = by_dir(facts(good_reader(), "field"))
    assert {d: (r[d]["pair_mask"], r[d]["pair_shift"]) for d in r} == {
        6: (0xC0, 6), 4: (0x30, 4), 2: (0x0C, 2), 0: (0x03, 0)}
    assert all(a["ok"] for a in r.values())


def test_reader_falsifier_shift_must_match_mask():
    arms = [field_arm(6, 0xC0, 6, cx=True), field_arm(4, 0x30, 2), field_arm(2, 0x0C, 2), field_arm(0, 0x03)]
    r = by_dir(facts(reader_fn(arms), "field"))
    assert r[4]["ok"] is False and any("not 0x03 << 2" in p for p in r[4]["problems"])


def test_reader_falsifier_result_must_go_to_bp_minus_2():
    arm = _h("3c00" + IDX + P3_LOAD + "2403" + "8846ff")          # stores to [bp-1], not [bp-2]
    r = by_dir(facts(reader_fn([arm]), "field"))
    assert r[0]["ok"] is False and any("[bp-2]" in p for p in r[0]["problems"])


def test_reader_default_is_a_constant_one_at_bp_minus_2():
    doc = facts(good_reader(), "field")
    defaults = [c for c in doc["const_bp"] if c["disp"] == -2]
    assert len(defaults) == 1 and defaults[0]["imm"] == 1


# ---------------------------------------------------------------- synthetic: gate helper


def test_gate_nibbles_by_plane_and_direction():
    g = by_dir(facts(good_gate(), "nibble"))
    assert {d: (g[d]["plane_disp"], g[d]["nibble_mask"], g[d]["nibble_shift"]) for d in g} == {
        0: (0x000, 0xF0, 4), 2: (0x000, 0x0F, 0), 4: (0x100, 0xF0, 4), 6: (0x100, 0x0F, 0)}


def test_gate_falsifier_mask_must_be_a_nibble():
    g = by_dir(facts(gate_fn([gate_arm(2, PLANE0_LOAD, 0x3C, 0)]), "nibble"))
    assert g[2]["ok"] is False and any("does not match" in p for p in g[2]["problems"])


def test_gate_falsifier_plane_must_be_zero_or_one():
    g = by_dir(facts(gate_fn([gate_arm(2, "850002", 0x0F, 0)]), "nibble"))
    assert g[2]["ok"] is False and any("plane" in p for p in g[2]["problems"])


# ---------------------------------------------------------------- synthetic: agreement table


def _table(writer_data, clearer_data, reader_data, gate_data):
    return pf._table(facts(writer_data, "set"), facts(clearer_data, "clear"),
                     facts(reader_data, "field"), facts(gate_data, "nibble"))


def test_table_agrees_for_the_consistent_layout():
    t = _table(good_writer(), good_clearer(), good_reader(), good_gate())
    assert all(t[d]["agree"] for d in (0, 2, 4, 6))
    assert {d: t[d]["pair_mask"] for d in t} == {0: 0x03, 2: 0x0C, 4: 0x30, 6: 0xC0}


def test_table_falsifier_clearer_on_another_pair_breaks_agreement():
    # dir 4: the clearer's and 0xF3 clears the 0x0C pair, not the 0x30 pair the writer sets
    clr_bad = writer_fn([clear_arm(d, 0xF3 if d == 4 else m) for d, m in GOOD_CLEAR])
    assert _table(good_writer(), good_clearer(), good_reader(), good_gate())[4]["agree"] is True
    t_bad = _table(good_writer(), clr_bad, good_reader(), good_gate())
    assert t_bad[4]["agree"] is False and t_bad[0]["agree"] is True


def test_table_falsifier_reader_mask_breaks_agreement():
    # dir 2: the reader's mask 0x0F with shift 2 is not the 0x0C pair: its arm is refused
    arms = [field_arm(6, 0xC0, 6, cx=True), field_arm(4, 0x30, 4, cx=True),
            field_arm(2, 0x0F, 2), field_arm(0, 0x03)]
    t = _table(good_writer(), good_clearer(), reader_fn(arms), good_gate())
    assert t[2]["agree"] is False and t[0]["agree"] is True


def test_callers_slots_from_pushes_in_order():
    # push DS:6AAD, DS:6AAE, DS:6AAF; push cs; call 0x10 (the call site is at 13, its target at 16)
    code = _h("a0ad6a 50 a0ae6a 50 a0af6a 50 0e e8 00 00 5d cb")
    w = lh.walk(code, 0)
    index = {r["at"]: (w, i) for i, r in enumerate(w["listing"])}
    c = pf.callers(index, (13,), 16)[0]
    assert c["found"] and c["target_ok"]
    assert c["slots"]["bp+10"]["producer"]["addr"] == "0x6AAD"
    assert c["slots"]["bp+8"]["producer"]["addr"] == "0x6AAE"
    assert c["slots"]["bp+6"]["producer"]["addr"] == "0x6AAF"


def test_callers_falsifier_swapped_pushes_change_the_slot_owner():
    code = _h("a0af6a 50 a0ae6a 50 a0ad6a 50 0e e8 00 00 5d cb")   # first push is now DS:6AAF
    w = lh.walk(code, 0)
    index = {r["at"]: (w, i) for i, r in enumerate(w["listing"])}
    c = pf.callers(index, (13,), 16)[0]
    assert c["slots"]["bp+10"]["producer"]["addr"] == "0x6AAF"
    assert c["slots"]["bp+6"]["producer"]["addr"] == "0x6AAD"


def test_callers_two_pushes_leave_the_first_slot_unresolved():
    code = _h("a0ae6a 50 a0af6a 50 0e e8 00 00 5d cb")   # call site at 9, target 12
    w = lh.walk(code, 0)
    index = {r["at"]: (w, i) for i, r in enumerate(w["listing"])}
    c = pf.callers(index, (9,), 12)[0]
    assert c["slots"]["bp+10"] == {"kind": "unresolved"}
    assert c["slots"]["bp+6"]["producer"]["addr"] == "0x6AAF"


def test_callers_site_not_in_index_is_reported_not_guessed():
    c = pf.callers({}, (0x16B5C,), 0x167D4)[0]
    assert c == {"site": "0x16B5C", "found": False}


def test_refuses_unpinned_install(tmp_path):
    (tmp_path / "GAME.OVR").write_bytes(b"not the pinned file")
    (tmp_path / "START.EXE").write_bytes(b"not the pinned file")
    with pytest.raises(dcp.Refusal):
        pf.probe(tmp_path)


def test_main_refuses_output_outside_data_work(tmp_path):
    assert pf.main(["--install", str(tmp_path), "-o", str(tmp_path / "out")]) == 2


# ---------------------------------------------------------------- retail-gated


@needs_retail
def test_retail_checks_all_pass_and_layout_is_the_expected_one():
    doc = pf.probe(RETAIL_INSTALL)
    for k in ("writer_dirs_ok", "clearer_dirs_ok", "reader_dirs_ok", "gate_dirs_ok",
              "writer_clearer_reader_gate_agree", "reader_call_chain_ok", "reader_default_one",
              "plane3_stores_only_in_group_0x166CB"):
        assert doc["checks"][k] is True, k
    assert doc["checks"]["reader_default_at"] == "0x2EC9A"
    lay = doc["layout_by_dir"]
    assert {d: (lay[d]["pair_mask"], lay[d]["pair_shift"]) for d in lay} == {
        "0": (0x03, 0), "2": (0x0C, 2), "4": (0x30, 4), "6": (0xC0, 6)}
    assert {d: lay[d]["writer"]["value"] for d in lay} == {"0": 1, "2": 1, "4": 1, "6": 1}
    assert {d: lay[d]["clearer"]["value"] for d in lay} == {"0": 0, "2": 0, "4": 0, "6": 0}
    assert {d: lay[d]["gate_plane_disp"] for d in lay} == {"0": 0, "2": 0, "4": 0x100, "6": 0x100}
    assert {d: lay[d]["gate_nibble_mask"] for d in lay} == {"0": 0xF0, "2": 0x0F, "4": 0xF0, "6": 0x0F}


@needs_retail
def test_retail_plane3_census_is_writer_and_clearer_stores_plus_reader_loads():
    doc = pf.probe(RETAIL_INSTALL)
    p3 = doc["plane_census"]["plane3_sites"]
    stores = [s for s in p3 if s["kind"] == "store"]
    loads = [s for s in p3 if s["kind"] == "load"]
    # writer and clearer both read-modify-write the byte (4 loads each); the reader loads it 4 times
    assert len(stores) == 8
    assert {s["fn"]: sum(1 for x in stores if x["fn"] == s["fn"]) for s in stores} == {"0x166CB": 4, "0x167D4": 4}
    assert len(loads) == 12
    assert {s["fn"]: sum(1 for x in loads if x["fn"] == s["fn"]) for s in loads} == {
        "0x166CB": 4, "0x167D4": 4, "0x2EC47": 4}


@needs_retail
def test_retail_writer_and_clearer_callers_pin_party_bytes_and_computed_neighbour():
    doc = pf.probe(RETAIL_INSTALL)
    by = {c["site"]: c for c in doc["callers"]["writer"] + doc["callers"]["clearer"]}
    own = by["0x16B5C"]["slots"]
    assert (own["bp+6"]["producer"]["addr"], own["bp+8"]["producer"]["addr"],
            own["bp+10"]["producer"]["addr"]) == ("0x6AAF", "0x6AAE", "0x6AAD")
    assert by["0x17558"]["slots"]["bp+6"]["producer"]["addr"] == "0x6AAF"
    # the neighbour write takes its direction from an arithmetic result, not from DS:6AAF directly
    assert by["0x16B9A"]["slots"]["bp+6"]["producer"]["kind"] == "expr"
    assert by["0x16B9A"]["slots"]["bp+6"]["producer"]["text"] == "xchg ax, dx"


@needs_retail
def test_retail_reader_identity_is_carried_not_proven():
    doc = pf.probe(RETAIL_INSTALL)
    assert doc["identity"]["evidence"] == "E4"
    assert doc["identity"]["literal"] == "03D5:002F"
    assert doc["identity"]["reader_entry"] == "0x2EC47"


@needs_retail
def test_retail_probe_is_deterministic():
    a = pf.probe(RETAIL_INSTALL)
    b = pf.probe(RETAIL_INSTALL)
    assert a == b
