"""Tests for tools/por_item_decode.py (Pool of Radiance item catalogue, hypothesis layout).

Fixtures are synthetic: 63-byte records packed into ITEMn.DAX / MONnITM.DAX containers with the
documented DAX container (9-byte TOC entries, signed-byte RLE). The tests pin the decoding at the
item.ts offsets, the suspect rules, the block-error handling, the anchor and control checks, the
refusals and the outputs. They do not prove the candidate layout against retail data. The one
real-install test asserts structure only and skips without the install.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_ecl  # noqa: E402
import por_item_decode as pi  # noqa: E402

REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))
REC = 63


# ---- synthetic writers (test-only) -----------------------------------------

def rle_literal(raw: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks: list[bytes]) -> bytes:
    toc = bytearray()
    data = bytearray()
    for i, raw in enumerate(blocks):
        comp = rle_literal(raw)
        toc.append(i + 1)
        toc += len(data).to_bytes(4, "little")
        toc += len(raw).to_bytes(2, "little")
        toc += len(comp).to_bytes(2, "little")
        data += comp
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


def make_rec(name: bytes = b"Dagger", item_type: int = 0, base: int = 0, count: int = 0,
             name_len: int | None = None) -> bytes:
    """A 63-byte item record: length byte, NUL-padded name, base @42, type @46, count @57."""
    r = bytearray(REC)
    r[0] = len(name) if name_len is None else name_len
    r[1:1 + len(name)] = name[:41]
    r[42] = base
    r[46] = item_type
    r[57] = count
    return bytes(r)


def write_install(root: Path, per_file: dict | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    per_file = per_file or {}
    for n in range(1, 9):
        name = "ITEM%d.DAX" % n
        blocks = per_file.get(name, [make_rec(b"Dagger", base=0)])
        (root / name).write_bytes(make_dax(blocks))
        mon = "MON%dITM.DAX" % n
        (root / mon).write_bytes(make_dax(per_file.get(mon, [make_rec(b"Dagger")])))
    return root


def do_run(inst: Path, tmp_path: Path, layout: Path | None = None):
    return pi.run(str(inst), str(tmp_path / "data" / "out"), str(layout) if layout else None)


def write_layout(tmp_path: Path, obj: dict) -> Path:
    p = tmp_path / "layout.json"
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


def item_recs(result: dict, archive: str = "ITEM1.DAX") -> list[dict]:
    return [r for r in result["records"] if r["archive"] == archive]


def plaus(result: dict, name: str) -> dict:
    return next(r for r in result["plausibility"] if r["field"] == name)


# ---- the candidate table ---------------------------------------------------

def test_candidate_table_offsets_match_item_ts():
    by = {f["name"]: f for f in pi.ITEM_LAYOUT_CANDIDATE["fields"]}
    assert (by["name_len"]["offset"], by["name_len"]["size"], by["name_len"]["type"]) == (0, 1, "u8")
    assert (by["name"]["offset"], by["name"]["size"], by["name"]["type"]) == (1, 41, "ascii")
    assert (by["base_type_id"]["offset"], by["base_type_id"]["type"]) == (42, "u8")
    assert (by["item_type"]["offset"], by["item_type"]["type"]) == (46, "u8")
    assert (by["count"]["offset"], by["count"]["type"]) == (57, "u8")


def test_candidate_field_names_are_exactly_the_item_ts_fields():
    names = [f["name"] for f in pi.ITEM_LAYOUT_CANDIDATE["fields"]]
    assert names == ["name_len", "name", "base_type_id", "item_type", "count"]
    assert pi.ITEM_LAYOUT_CANDIDATE["record_size"] == 63


def test_every_candidate_field_is_marked_candidate_and_cites_item_ts():
    for f in pi.ITEM_LAYOUT_CANDIDATE["fields"]:
        assert f["status"] == "candidate"
        assert "item.ts" in f["source"]
    assert pi.ITEM_LAYOUT_CANDIDATE["status"] == "candidate"


def test_fields_fit_the_record_and_do_not_overlap():
    used: set = set()
    for f in pi.ITEM_LAYOUT_CANDIDATE["fields"]:
        span = set(range(f["offset"], f["offset"] + f["size"]))
        assert max(span) < REC
        assert not (span & used), f["name"]
        used |= span


def test_name_size_stops_before_the_base_type_byte():
    by = {f["name"]: f for f in pi.ITEM_LAYOUT_CANDIDATE["fields"]}
    assert by["name"]["offset"] + by["name"]["size"] == by["base_type_id"]["offset"]


# ---- decoding at offsets --------------------------------------------------

def test_fields_decode_at_their_offsets(tmp_path):
    rec = bytearray(make_rec(b"Long Sword", item_type=36, base=10, count=0))
    rec[42] = 10
    rec[46] = 36
    rec[57] = 3
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [bytes(rec)]})
    res, _ = do_run(inst, tmp_path)
    f = item_recs(res)[0]["fields"]
    assert f == {"name_len": 10, "name": "Long Sword", "base_type_id": 10,
                 "item_type": 36, "count": 3}


def test_name_stops_at_nul_and_control_bytes_are_escaped(tmp_path):
    inst = write_install(tmp_path / "data" / "inst",
                         {"ITEM1.DAX": [make_rec(b"Bracers\r\nWriteln", name_len=7)]})
    res, _ = do_run(inst, tmp_path)
    r = item_recs(res)[0]
    assert r["fields"]["name"] == "Bracers\\x0d\\x0aWriteln"
    assert r["fields"]["name_len"] == 7


def test_raw_sha256_is_the_sha256_of_the_63_bytes(tmp_path):
    import hashlib
    rec = make_rec(b"Potion", item_type=70)
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [rec]})
    res, _ = do_run(inst, tmp_path)
    assert item_recs(res)[0]["raw_sha256"] == hashlib.sha256(rec).hexdigest()


def test_records_are_split_in_block_order_with_block_indices(tmp_path):
    blk = make_rec(b"A") + make_rec(b"B") + make_rec(b"C")
    inst = write_install(tmp_path / "data" / "inst", {"ITEM2.DAX": [blk, make_rec(b"D")]})
    res, _ = do_run(inst, tmp_path)
    rows = item_recs(res, "ITEM2.DAX")
    assert [r["fields"]["name"] for r in rows] == ["A", "B", "C", "D"]
    assert [r["block_record_index"] for r in rows] == [0, 1, 2, 0]
    assert [r["index"] for r in res["records"]][:4] == [0, 1, 2, 3]


# ---- suspect records ------------------------------------------------------

def test_clean_name_is_not_suspect(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [make_rec(b"Dagger")]})
    res, _ = do_run(inst, tmp_path)
    r = item_recs(res)[0]
    assert r["suspect"] is False and r["suspect_reasons"] == []
    assert res["suspect_count"] == 0 and res["suspect_records"] == []


def test_source_text_with_cr_lf_is_suspect_and_kept(tmp_path):
    src = make_rec(b"Bracersntitems;\r\n    Writeln", name_len=7)
    inst = write_install(tmp_path / "data" / "inst", {"ITEM8.DAX": [src]})
    res, _ = do_run(inst, tmp_path)
    r = item_recs(res, "ITEM8.DAX")[0]
    assert r["suspect"] is True
    assert any("control character" in x and "0x0d" in x and "0x0a" in x for x in r["suspect_reasons"])
    assert res["record_count"] == 8 and res["suspect_count"] == 1  # 1 here + 7 default filler records
    assert res["suspect_records"][0]["archive"] == "ITEM8.DAX"


def test_non_printable_high_byte_is_suspect(tmp_path):
    name = bytearray(b"Sword")
    name[2] = 0xE9
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [make_rec(bytes(name))]})
    res, _ = do_run(inst, tmp_path)
    r = item_recs(res)[0]
    assert r["suspect"] is True
    assert any("not printable" in x and "0xe9" in x for x in r["suspect_reasons"])


def test_bytes_after_the_terminator_must_be_zero(tmp_path):
    rec = bytearray(make_rec(b"Dagger"))
    rec[20] = 0x41  # stray byte after the NUL
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [bytes(rec)]})
    res, _ = do_run(inst, tmp_path)
    assert any("not zero" in x for x in item_recs(res)[0]["suspect_reasons"])


def test_name_without_terminator_is_suspect(tmp_path):
    rec = bytearray(b"A" * REC)
    rec[0] = 41
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [bytes(rec)]})
    res, _ = do_run(inst, tmp_path)
    assert any("no NUL terminator" in x for x in item_recs(res)[0]["suspect_reasons"])


def test_empty_name_is_suspect(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [make_rec(b"")]})
    res, _ = do_run(inst, tmp_path)
    assert "name is empty" in item_recs(res)[0]["suspect_reasons"]


def test_suspect_records_do_not_drop_clean_neighbours(tmp_path):
    blk = make_rec(b"Dagger") + make_rec(b"Bad\r\nName") + make_rec(b"Sling")
    inst = write_install(tmp_path / "data" / "inst", {"ITEM3.DAX": [blk]})
    res, _ = do_run(inst, tmp_path)
    rows = item_recs(res, "ITEM3.DAX")
    assert [r["suspect"] for r in rows] == [False, True, False]
    assert res["record_count"] == 10  # 3 here + 7 default filler records


# ---- block errors do not abort -------------------------------------------

def test_block_with_bad_length_is_an_error_entry_and_run_continues(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"ITEM3.DAX": [
        make_rec(b"Dagger") * 2, b"\x01" * 100, make_rec(b"Sling")]})
    res, _ = do_run(inst, tmp_path)
    assert len(res["errors"]) == 1
    e = res["errors"][0]
    assert (e["archive"], e["block_id"], e["length"]) == ("ITEM3.DAX", 2, 100)
    assert "not a positive multiple of 63" in e["reason"]
    assert [r["fields"]["name"] for r in item_recs(res, "ITEM3.DAX")] == ["Dagger", "Dagger", "Sling"]


def test_zero_length_block_is_an_error_entry(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"ITEM4.DAX": [b"", make_rec(b"Sling")]})
    res, _ = do_run(inst, tmp_path)
    assert [e["length"] for e in res["errors"]] == [0]
    assert res["record_count"] == 8  # 1 here + 7 default filler records


def test_block_errors_are_listed_in_the_block_table(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"ITEM5.DAX": [b"\x02" * 64]})
    res, _ = do_run(inst, tmp_path)
    f = next(x for x in res["files"] if x["file"] == "ITEM5.DAX")
    assert f["blocks"][0]["error"] and f["blocks"][0]["records"] == 0


# ---- anchors and name uniqueness -----------------------------------------

def test_anchor_counts_type_name_and_both(tmp_path):
    blk = (make_rec(b"6 Leather Holy Symbol", item_type=74)      # both
           + make_rec(b"Dagger", item_type=74)                    # type only
           + make_rec(b"Leather Holy Symbol copy", item_type=10)  # name only
           + make_rec(b"Pass", item_type=91))                     # 91 both
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [blk]})
    res, _ = do_run(inst, tmp_path)
    by = {a["type"]: a for a in res["anchors"]}
    assert (by[74]["records_with_type"], by[74]["records_with_name"], by[74]["records_with_both"]) == (2, 2, 1)
    assert (by[91]["records_with_type"], by[91]["records_with_name"], by[91]["records_with_both"]) == (1, 1, 1)
    assert (by[75]["records_with_type"], by[75]["records_with_name"], by[75]["records_with_both"]) == (0, 0, 0)
    assert by[74]["documented_location"] == "ITEM1#22"
    assert by[74]["both_at"] == ["ITEM1#1/0"]


def test_anchor_both_is_reported_by_block_and_record(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"ITEM6.DAX": [make_rec(b"Pass", item_type=91)]})
    res, _ = do_run(inst, tmp_path)
    a = next(x for x in res["anchors"] if x["type"] == 91)
    assert a["both_at"] == ["ITEM6#1/0"]


def test_name_uniqueness_counts_all_and_non_suspect(tmp_path):
    blk = make_rec(b"Dagger") + make_rec(b"Dagger") + make_rec(b"Sling") + make_rec(b"Sling\r\n")
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [blk]})
    res, _ = do_run(inst, tmp_path)
    nu = res["name_uniqueness"]
    assert nu["records"] == 11  # 4 here + 7 default filler records
    assert nu["distinct_names"] == 3
    assert nu["distinct_names_excluding_suspects"] == 2


# ---- plausibility and the shuffled control --------------------------------

def test_shuffled_control_is_lower_than_planted_name_and_count(tmp_path):
    blk = b"".join(make_rec(b"ORC %d" % i, count=i % 5) for i in range(30))
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [blk]})
    res, _ = do_run(inst, tmp_path)
    name = plaus(res, "name")
    assert name["fraction"] == 1.0 and name["control"]["fraction"] < 0.5
    assert name["separation"] >= 0.5
    assert plaus(res, "count")["fraction"] == 1.0


def test_name_length_check_matches_the_nul_terminated_name(tmp_path):
    blk = make_rec(b"Dagger") + make_rec(b"Sling", name_len=9)
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [blk]})
    res, _ = do_run(inst, tmp_path)
    row = plaus(res, "name_len")
    assert row["records"] == 9 and row["plausible"] == 8  # 2 here + 7 filler, one mismatch
    assert row["fraction"] == round(8 / 9, 4)


def test_item_type_is_listed_not_scored(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    res, _ = do_run(inst, tmp_path)
    row = plaus(res, "item_type")
    assert row["check"] == "none" and row["records"] == 0 and row["fraction"] is None
    assert any("not range-checked" in f for f in row["flags"])


def test_a_check_that_accepts_everything_is_flagged_weak(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    lay = write_layout(tmp_path, {"record_size": REC, "fields": [
        {"name": "anybyte", "offset": 50, "size": 1, "type": "u8",
         "check": {"kind": "ranges", "ranges": [[0, 255]]}}]})
    res, _ = do_run(inst, tmp_path, layout=lay)
    row = plaus(res, "anybyte")
    assert row["fraction"] == 1.0 and row["control"]["fraction"] == 1.0
    assert any(f.startswith("weak") for f in row["flags"])


def test_shuffled_control_is_fixed_seed_and_same_size():
    recs = [make_rec(b"ORC", count=i) for i in range(1, 6)]
    a = pi.pm.shuffled_records(recs, REC)
    b = pi.pm.shuffled_records(recs, REC)
    assert a == b
    assert len(a) == len(recs) and all(len(x) == REC for x in a)


# ---- MON*ITM: counts and first byte only -----------------------------------

def test_mon_itm_counts_records_per_block_and_first_byte(tmp_path):
    mon = [make_rec(b"X"), make_rec(b"Y"), make_rec(b"Z")]
    inst = write_install(tmp_path / "data" / "inst", {"MON2ITM.DAX": [mon[0] + mon[1], mon[2]]})
    res, _ = do_run(inst, tmp_path)
    m = res["mon_itm"]
    f = next(x for x in m["files"] if x["file"] == "MON2ITM.DAX")
    assert [b["records"] for b in f["blocks"]] == [2, 1]
    assert m["record_count"] == 3 + 7 * 1
    assert m["first_byte_distribution"]["0x01"] == 3  # length byte of X, Y, Z
    assert m["errors"] == [] and m["note"].startswith("record counts")


def test_mon_itm_bad_block_length_is_an_error_entry(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"MON5ITM.DAX": [b"\x00" * 70, make_rec(b"Q")]})
    res, _ = do_run(inst, tmp_path)
    assert [e["archive"] for e in res["mon_itm"]["errors"]] == ["MON5ITM.DAX"]
    assert res["mon_itm"]["record_count"] == 8  # MON5 keeps its one good record; seven others hold one each


# ---- layout override -------------------------------------------------------

def test_layout_override_replaces_the_table_and_is_candidate(tmp_path):
    rec = bytearray(make_rec(b"Dagger"))
    rec[60] = 77
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [bytes(rec)]})
    lay = write_layout(tmp_path, {"record_size": REC, "source": "test", "fields": [
        {"name": "alt", "offset": 60, "size": 1, "type": "u8",
         "check": {"kind": "ranges", "ranges": [[1, 200]]}}]})
    res, _ = do_run(inst, tmp_path, layout=lay)
    assert res["layout"]["id"].startswith("custom-")
    assert item_recs(res)[0]["fields"] == {"alt": 77}
    assert all(f["status"] == "candidate" for f in res["layout"]["fields"])


def test_layout_override_forces_candidate_status(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    lay = write_layout(tmp_path, {"record_size": REC, "fields": [
        {"name": "a", "offset": 0, "size": 1, "type": "u8", "status": "verified"}]})
    res, _ = do_run(inst, tmp_path, layout=lay)
    assert res["layout"]["fields"][0]["status"] == "candidate"


def test_layout_record_size_changes_the_split(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [bytes(range(63))]})
    lay = write_layout(tmp_path, {"record_size": 21, "fields": [
        {"name": "b0", "offset": 0, "size": 1, "type": "u8"}]})
    res, _ = do_run(inst, tmp_path, layout=lay)
    assert [r["fields"]["b0"] for r in item_recs(res)] == [0, 21, 42]


def test_layout_name_length_check_needs_a_named_ascii_field(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    lay = write_layout(tmp_path, {"record_size": REC, "fields": [
        {"name": "len", "offset": 0, "size": 1, "type": "u8",
         "check": {"kind": "name_length", "of": "nothere"}}]})
    with pytest.raises(pi.Refusal, match="name_length check needs an ascii field"):
        do_run(inst, tmp_path, layout=lay)


def test_malformed_layout_is_refused(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(pi.Refusal, match="layout must be a JSON object"):
        do_run(inst, tmp_path, layout=bad)


def test_layout_field_past_the_record_is_refused(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    lay = write_layout(tmp_path, {"record_size": REC, "fields": [
        {"name": "x", "offset": 62, "size": 2, "type": "ascii"}]})
    with pytest.raises(pi.Refusal, match="runs past the record"):
        do_run(inst, tmp_path, layout=lay)


# ---- refusals and outputs ---------------------------------------------------

def test_missing_install_file_is_refused_by_name(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    (inst / "ITEM7.DAX").unlink()
    with pytest.raises(pi.Refusal, match="ITEM7.DAX"):
        do_run(inst, tmp_path)


def test_unparseable_dax_is_refused(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    (inst / "ITEM2.DAX").write_bytes(b"\x09\x00")
    with pytest.raises(pi.Refusal, match="ITEM2.DAX does not parse"):
        do_run(inst, tmp_path)


def test_outdir_without_data_ancestor_is_refused(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    with pytest.raises(pi.Refusal, match="named data"):
        pi.run(str(inst), str(tmp_path / "out"), None)


def test_outdir_inside_install_is_refused_even_under_data(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    with pytest.raises(pi.Refusal, match="inside, or contain"):
        pi.run(str(inst), str(inst / "out"), None)


def test_install_is_never_written(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")

    def snap(root: Path) -> dict:
        return {str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in sorted(root.rglob("*")) if p.is_file()}

    before = snap(inst)
    pi.main(["--install", str(inst), "--out", str(tmp_path / "data" / "out")])
    assert snap(inst) == before
    assert (tmp_path / "data" / "out" / "items.json").is_file()


def test_main_refusal_returns_2_and_writes_nothing(tmp_path, capsys):
    inst = write_install(tmp_path / "data" / "inst")
    rc = pi.main(["--install", str(inst), "--out", str(tmp_path / "out")])
    assert rc == 2
    assert "REFUSED" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_main_writes_both_outputs_and_returns_0(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    rc = pi.main(["--install", str(inst), "--out", str(tmp_path / "data" / "out"),
                  "--layout", str(write_layout(tmp_path, {"record_size": REC, "fields": [
                      {"name": "b", "offset": 0, "size": 1, "type": "u8"}]}))])
    assert rc == 0
    assert (tmp_path / "data" / "out" / "items.md").is_file()
    doc = json.loads((tmp_path / "data" / "out" / "items.json").read_text(encoding="utf-8"))
    assert doc["layout"]["id"].startswith("custom-")


def test_json_schema_status_and_no_raw_dump(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"ITEM1.DAX": [make_rec(b"Dagger")]})
    res, out = do_run(inst, tmp_path)
    pi.write_outputs(res, out)
    doc = json.loads((out / "items.json").read_text(encoding="utf-8"))
    assert doc["schema"] == "openua.por-item-catalog" and doc["schema_version"] == 1
    assert doc["status"] == "HYPOTHESIS-LAYOUT" and doc["playable"] is False
    assert doc["record_count"] == 8  # 1 here + 7 default filler records
    for r in doc["records"]:
        assert set(r) == {"archive", "toc_index", "block_id", "block_record_index", "index",
                          "fields", "raw_sha256", "suspect", "suspect_reasons"}
        assert len(r["raw_sha256"]) == 64
    assert '"raw"' not in json.dumps(doc)


def test_markdown_shows_first_60_rows_and_the_count(tmp_path):
    inst = write_install(tmp_path / "data" / "inst",
                         {"ITEM1.DAX": [b"".join(make_rec(b"Item %d" % i) for i in range(70))]})
    res, out = do_run(inst, tmp_path)
    pi.write_outputs(res, out)
    md = (out / "items.md").read_text(encoding="utf-8")
    assert "first 60 of 77 records" in md  # 70 here + 7 filler
    items = md.split("## Items")[1].split("## MON")[0]
    rows = [ln for ln in items.splitlines() if ln.startswith("| ITEM")]
    assert len(rows) == 60
    assert "HYPOTHESIS-LAYOUT" in md and "playable: false" in md


def test_output_is_deterministic(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"ITEM8.DAX": [make_rec(b"A\r\nB")]})
    res1, out1 = do_run(inst, tmp_path)
    pi.write_outputs(res1, out1)
    b1 = ((out1 / "items.json").read_bytes(), (out1 / "items.md").read_bytes())
    res2, out2 = do_run(inst, tmp_path)
    pi.write_outputs(res2, out2)
    assert b1 == ((out2 / "items.json").read_bytes(), (out2 / "items.md").read_bytes())


def test_module_docstring_declares_status_and_not_playable():
    doc = pi.__doc__
    assert "Status: HYPOTHESIS-LAYOUT DECODER" in doc
    assert "playable: false" in doc


# ---- the real install (skipped without it) --------------------------------

def _real_folder() -> Path | None:
    for folder in (REAL_INSTALL / "POOLRAD", REAL_INSTALL):
        if (folder / "ITEM1.DAX").is_file():
            return folder
    return None


@pytest.mark.skipif(_real_folder() is None, reason="Pool of Radiance install not present")
def test_real_install_record_count_is_sum_of_block_lengths_over_63(tmp_path):
    folder = _real_folder()
    expected = 0
    for n in range(1, 9):
        data = (folder / ("ITEM%d.DAX" % n)).read_bytes()
        entries, base = por_ecl.parse_dax(data)
        for e in entries:
            start = base + e.data_offset
            expected += len(por_ecl.rle_decode(data[start:start + e.comp_size], e.raw_size)) // REC
    res, _ = pi.run(str(REAL_INSTALL), str(tmp_path / "data" / "real"), None)
    assert res["record_count"] == expected
    assert len(res["records"]) == expected
    assert [f["file"] for f in res["files"]] == ["ITEM%d.DAX" % n for n in range(1, 9)]
