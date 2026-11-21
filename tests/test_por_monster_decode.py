"""Tests for tools/por_monster_decode.py (Pool of Radiance monster catalogue, hypothesis layout).

Fixtures are synthetic: 285-byte records packed into MONnCHA.DAX containers with the documented DAX
container (9-byte TOC entries, signed-byte RLE). The tests pin the tool's decoding, its checks, its
controls and its refusals. They do not prove the candidate layout against retail data. The one
real-install test asserts structure only and skips without the install.
"""
import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_monster_decode as pm  # noqa: E402

REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))
REC = 285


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


def make_rec(name: bytes = b"ORC", **over) -> bytes:
    """A 285-byte record with every candidate field set to a plausible value.

    Defaults: name ORC; STR..CHA 10; THAC0 byte 39 (THAC0 21); hp 10; icon 1; saves 12 each;
    hit dice 1; damage 1d6+0; AC byte 55 (AC 5).
    """
    r = bytearray(REC)
    r[0] = len(name)
    r[1:1 + len(name)] = name
    for i in range(16, 22):
        r[i] = 10
    r[45] = 39
    r[50] = 10
    r[108] = 1
    for i in range(109, 114):
        r[i] = 12
    r[115] = 1
    r[163] = 1
    r[165] = 6
    r[167] = 0
    r[169] = 55
    named = {"hp": 50, "thac0": 45, "hit_dice": 115, "ac": 169}
    for k, v in over.items():
        r[named[k] if k in named else int(k)] = v
    return bytes(r)


def write_install(root: Path, per_file: dict | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for n in range(1, 9):
        name = "MON%dCHA.DAX" % n
        blocks = per_file[name] if per_file and name in per_file else \
            [make_rec(b"ORC", hp=10) for _ in range(3)]
        (root / name).write_bytes(make_dax(blocks))
    return root


def write_catalog(path: Path, payloads: list[dict]) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"schema": "openua.por-ecl-text-catalog", "payloads": payloads}),
                    encoding="utf-8")
    return path


def do_run(inst: Path, tmp_path: Path, catalog: Path | None = None, layout: Path | None = None):
    cat = catalog if catalog is not None else tmp_path / "absent-catalog.json"
    return pm.run(str(inst), str(tmp_path / "data" / "out"),
                  str(layout) if layout else None, str(cat))


def payload(archive: str, text: str, cls: str = "readable") -> dict:
    return {"archive": archive, "class": cls, "text": text}


def write_layout(tmp_path: Path, obj: dict) -> Path:
    p = tmp_path / "layout.json"
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


def field_of(result: dict, name: str) -> dict:
    return next(r for r in result["plausibility"] if r["field"] == name)


def rec_of(result: dict, i: int) -> dict:
    return result["records"][i]


# ---- the candidate table ---------------------------------------------------

def test_candidate_table_offsets_match_monster_ts_pool_layout():
    by = {f["name"]: f for f in pm.POOL_LAYOUT_CANDIDATE["fields"]}
    assert by["name"]["offset"] == 0 and by["name"]["type"] == "pascal"
    assert by["hp"]["offset"] == 50
    assert by["thac0"]["offset"] == 45 and by["thac0"]["transform"] == "invert60"
    assert by["hit_dice"]["offset"] == 115
    assert by["ac"]["offset"] == 169 and by["ac"]["transform"] == "invert60"
    assert by["dmg_dice"]["offset"] == 163
    assert by["dmg_die"]["offset"] == 165
    assert by["dmg_bonus"]["offset"] == 167
    assert by["icon_size"]["offset"] == 108
    assert by["source_footprint"]["offset"] == 108 and by["source_footprint"]["transform"] == "and7"
    assert [by[n]["offset"] for n in ("str", "int", "wis", "dex", "con", "cha")] == list(range(16, 22))
    assert [by[n]["offset"] for n in ("save_paralyze_poison_death", "save_petrify_polymorph",
                                      "save_rod_staff_wand", "save_breath", "save_spell")] == \
        list(range(109, 114))


def test_candidate_field_names_are_exactly_the_pool_layout_fields():
    names = {f["name"] for f in pm.POOL_LAYOUT_CANDIDATE["fields"]}
    assert names == {"name", "str", "int", "wis", "dex", "con", "cha", "thac0", "hp", "icon_size",
                     "source_footprint", "save_paralyze_poison_death", "save_petrify_polymorph",
                     "save_rod_staff_wand", "save_breath", "save_spell", "hit_dice", "dmg_dice",
                     "dmg_die", "dmg_bonus", "ac"}


def test_every_candidate_field_is_marked_candidate_and_cites_monster_ts():
    for f in pm.POOL_LAYOUT_CANDIDATE["fields"]:
        assert f["status"] == "candidate"
        assert "monster.ts" in f["source"]
    assert pm.POOL_LAYOUT_CANDIDATE["status"] == "candidate"


def test_fields_fit_the_record_and_do_not_overlap():
    used = set()
    for f in pm.POOL_LAYOUT_CANDIDATE["fields"]:
        span = set(range(f["offset"], f["offset"] + f["size"]))
        assert max(span) < REC
        if f["name"] in ("source_footprint", "icon_size"):
            continue  # both read byte 108 by design (monster.ts iconSize and coabSourceSize)
        assert not (span & used), f["name"]
        used |= span


def test_xp_category_and_morale_are_listed_absent_not_decoded():
    absent = " ".join(pm.POOL_LAYOUT_CANDIDATE["absent_in_source"])
    for word in ("xp", "category", "control_morale"):
        assert word in absent
    assert not any(f["name"] in ("xp", "category", "control_morale")
                   for f in pm.POOL_LAYOUT_CANDIDATE["fields"])


# ---- decoding at offsets and the inversions --------------------------------

def test_fields_decode_at_their_offsets(tmp_path):
    rec = make_rec(b"GOBLIN", hp=33, hit_dice=0)
    r = bytearray(rec)
    r[50] = 33
    r[115] = 4
    r[163] = 2
    r[165] = 8
    r[167] = 3
    r[108] = 129
    r[109] = 7
    r[113] = 20
    r[16] = 18
    r[21] = 15
    inst = write_install(tmp_path / "data" / "inst", {"MON1CHA.DAX": [bytes(r)]})
    res, _ = do_run(inst, tmp_path)
    f = rec_of(res, 0)["fields"]
    assert f["name"] == "GOBLIN"
    assert f["hp"] == 33
    assert f["hit_dice"] == 4
    assert (f["dmg_dice"], f["dmg_die"], f["dmg_bonus"]) == (2, 8, 3)
    assert f["icon_size"] == 129
    assert f["source_footprint"] == 129 & 7
    assert f["save_paralyze_poison_death"] == 7
    assert f["save_spell"] == 20
    assert (f["str"], f["cha"]) == (18, 15)


def test_ac_is_inverted_as_sixty_minus_byte(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"MON1CHA.DAX": [
        make_rec(b"A", **{"169": 60}), make_rec(b"B", **{"169": 61}), make_rec(b"C", **{"169": 55})]})
    res, _ = do_run(inst, tmp_path)
    assert [rec_of(res, i)["fields"]["ac"] for i in range(3)] == [0, -1, 5]


def test_thac0_is_inverted_as_sixty_minus_byte(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"MON1CHA.DAX": [make_rec(b"A", **{"45": 39})]})
    res, _ = do_run(inst, tmp_path)
    assert rec_of(res, 0)["fields"]["thac0"] == 21


def test_pascal_name_decodes_length_prefixed_text(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"MON1CHA.DAX": [make_rec(b"ORC LEADER")]})
    res, _ = do_run(inst, tmp_path)
    assert rec_of(res, 0)["fields"]["name"] == "ORC LEADER"
    assert rec_of(res, 0)["failed_checks"] == []


# ---- refusals and bad data reported, not crashed ---------------------------

def test_bad_name_length_byte_is_reported_not_crashed(tmp_path):
    bad = bytearray(make_rec(b"ORC"))
    bad[0] = 0xF0  # length 240
    inst = write_install(tmp_path / "data" / "inst", {"MON1CHA.DAX": [bytes(bad)]})
    res, _ = do_run(inst, tmp_path)
    rec = rec_of(res, 0)
    assert rec["fields"]["name"].startswith("ORC")
    reasons = [x["reason"] for x in rec["failed_checks"] if x["field"] == "name"]
    assert reasons and "length byte 240 exceeds 15" in reasons[0]


def test_zero_name_length_is_reported(tmp_path):
    bad = bytearray(make_rec(b"ORC"))
    bad[0] = 0
    inst = write_install(tmp_path / "data" / "inst", {"MON1CHA.DAX": [bytes(bad)]})
    res, _ = do_run(inst, tmp_path)
    assert any(x["field"] == "name" and "length byte 0" in x["reason"]
               for x in rec_of(res, 0)["failed_checks"])


def test_non_printable_name_byte_is_flagged_and_escaped(tmp_path):
    name = bytearray(b"ORC")
    name[1] = 0x01
    inst = write_install(tmp_path / "data" / "inst", {"MON1CHA.DAX": [make_rec(bytes(name))]})
    res, _ = do_run(inst, tmp_path)
    rec = rec_of(res, 0)
    assert rec["fields"]["name"] == "O\\x01C"
    assert any("non-printable" in x["reason"] for x in rec["failed_checks"] if x["field"] == "name")
    assert any("non-printable" in f for f in field_of(res, "name")["flags"])


def test_out_of_range_hit_dice_is_reported_and_value_not_corrected(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"MON1CHA.DAX": [make_rec(b"X", **{"115": 200})]})
    res, _ = do_run(inst, tmp_path)
    rec = rec_of(res, 0)
    assert rec["fields"]["hit_dice"] == 200
    assert any(x["field"] == "hit_dice" and "value 200 outside 0..20" in x["reason"]
               for x in rec["failed_checks"])
    row = field_of(res, "hit_dice")
    assert row["fraction"] == round(21 / 22, 4)  # 1 bad of 22 records - above the 90% flag line
    assert not any(f.startswith("under 90%") for f in row["flags"])


def test_block_of_wrong_length_is_refused_with_a_named_error(tmp_path):
    inst = write_install(tmp_path / "data" / "inst",
                         {"MON3CHA.DAX": [make_rec(b"ORC"), make_rec(b"ORC") + b"\0"]})
    with pytest.raises(pm.Refusal, match=r"MON3CHA\.DAX block 2 .*286 bytes.*record size is 285"):
        do_run(inst, tmp_path)


def test_unparseable_dax_is_refused(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    (inst / "MON2CHA.DAX").write_bytes(b"\x09\x00")
    with pytest.raises(pm.Refusal, match="MON2CHA.DAX does not parse"):
        do_run(inst, tmp_path)


def test_missing_install_file_is_refused_by_name(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    (inst / "MON5CHA.DAX").unlink()
    with pytest.raises(pm.Refusal, match="MON5CHA.DAX"):
        do_run(inst, tmp_path)


def test_outdir_without_data_ancestor_is_refused(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    with pytest.raises(pm.Refusal, match="named data"):
        pm.run(str(inst), str(tmp_path / "out"), None, str(tmp_path / "x.json"))


def test_outdir_inside_install_is_refused_even_under_data(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    with pytest.raises(pm.Refusal, match="inside, or contain"):
        pm.run(str(inst), str(inst / "out"), None, str(tmp_path / "x.json"))


def test_main_refusal_returns_2_and_writes_nothing(tmp_path, capsys):
    inst = write_install(tmp_path / "data" / "inst")
    rc = pm.main(["--install", str(inst), "--out", str(tmp_path / "out")])
    assert rc == 2
    assert "REFUSED" in capsys.readouterr().err
    assert not (tmp_path / "out").exists()


def test_malformed_layout_file_is_refused(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    bad = tmp_path / "bad.json"
    bad.write_text("[1, 2]", encoding="utf-8")
    with pytest.raises(pm.Refusal, match="layout must be a JSON object"):
        do_run(inst, tmp_path, layout=bad)


def test_layout_field_past_record_end_is_refused(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    lay = write_layout(tmp_path, {"record_size": REC, "fields": [
        {"name": "x", "offset": 284, "size": 2, "type": "pascal"}]})
    with pytest.raises(pm.Refusal, match="runs past the record"):
        do_run(inst, tmp_path, layout=lay)


def test_layout_unknown_transform_is_refused(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    lay = write_layout(tmp_path, {"record_size": REC, "fields": [
        {"name": "x", "offset": 3, "size": 1, "type": "u8", "transform": "times2"}]})
    with pytest.raises(pm.Refusal, match="transform must be one of"):
        do_run(inst, tmp_path, layout=lay)


# ---- shuffled control, weak checks, domains ---------------------------------

def test_shuffled_control_is_clearly_lower_than_planted_data(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    res, _ = do_run(inst, tmp_path)
    name = field_of(res, "name")
    ac = field_of(res, "ac")
    assert name["fraction"] == 1.0 and name["control"]["fraction"] < 0.5
    assert ac["fraction"] == 1.0 and ac["control"]["fraction"] < 0.5
    assert name["separation"] >= 0.5 and ac["separation"] >= 0.5


def test_check_that_passes_everything_is_flagged_weak(tmp_path):
    # A check that accepts any byte passes the planted data and the control alike.
    inst = write_install(tmp_path / "data" / "inst")
    lay = write_layout(tmp_path, {"record_size": REC, "fields": [
        {"name": "anybyte", "offset": 50, "size": 1, "type": "u8",
         "check": {"kind": "ranges", "ranges": [[0, 255]]}}]})
    res, _ = do_run(inst, tmp_path, layout=lay)
    row = field_of(res, "anybyte")
    assert row["fraction"] == 1.0 and row["control"]["fraction"] == 1.0
    assert row["separation"] == 0.0
    assert any(f.startswith("weak") for f in row["flags"])


def test_control_is_a_byte_shuffle_so_mostly_zero_records_fail_it(tmp_path):
    # The control keeps the byte histogram: the synthetic records are mostly zero, so a
    # 1..200 HP check fails most control records (2 of 24 here) while the planted HP passes.
    inst = write_install(tmp_path / "data" / "inst")
    res, _ = do_run(inst, tmp_path)
    hp = field_of(res, "hp")
    assert hp["fraction"] == 1.0
    assert hp["control"]["fraction"] < 0.5


def test_control_is_fixed_seed_and_same_size(tmp_path):
    recs = [make_rec(b"ORC", hp=i) for i in range(1, 6)]
    a = pm.shuffled_records(recs, REC)
    b = pm.shuffled_records(recs, REC)
    assert a == b
    assert len(a) == len(recs) and all(len(x) == REC for x in a)


def test_range_outside_the_value_domain_is_flagged(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    lay = write_layout(tmp_path, {"record_size": REC, "fields": [
        {"name": "wide", "offset": 115, "size": 1, "type": "u8",
         "check": {"kind": "ranges", "ranges": [[0, 300]]}}]})
    res, _ = do_run(inst, tmp_path, layout=lay)
    assert any("exceeds the value domain" in f for f in field_of(res, "wide")["flags"])


# ---- layout override ------------------------------------------------------

def test_layout_override_replaces_the_field_table(tmp_path):
    rec = bytearray(make_rec(b"ORC"))
    rec[60] = 77
    inst = write_install(tmp_path / "data" / "inst", {"MON1CHA.DAX": [bytes(rec)]})
    lay = write_layout(tmp_path, {"record_size": REC, "source": "test", "fields": [
        {"name": "hp_alt", "offset": 60, "size": 1, "type": "u8",
         "check": {"kind": "ranges", "ranges": [[1, 200]]}}]})
    res, _ = do_run(inst, tmp_path, layout=lay)
    assert res["layout"]["id"].startswith("custom-")
    assert rec_of(res, 0)["fields"] == {"hp_alt": 77}
    assert res["layout"]["status"] == "candidate"
    assert all(f["status"] == "candidate" for f in res["layout"]["fields"])


def test_layout_override_forces_candidate_status_on_every_field(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    lay = write_layout(tmp_path, {"record_size": REC, "fields": [
        {"name": "a", "offset": 0, "size": 1, "type": "u8", "status": "verified"}]})
    res, _ = do_run(inst, tmp_path, layout=lay)
    assert res["layout"]["fields"][0]["status"] == "candidate"


# ---- cross-checks -------------------------------------------------------

def test_name_cross_check_counts_plural_and_full_names(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {
        "MON1CHA.DAX": [make_rec(b"ORC")],
        "MON2CHA.DAX": [make_rec(b"GOBLIN")] * 2,
    })
    cat = write_catalog(tmp_path / "cat.json", [
        payload("ECL1.DAX", "THE ORCS ARE COMING"),
        payload("ECL2.DAX", "A GOBLIN WARNS YOU"),
    ])
    res, _ = do_run(inst, tmp_path, catalog=cat)
    cc = res["cross_checks"]
    assert cc["status"] == "ok"
    assert cc["per_file"]["MON1CHA.DAX"]["plural"] == 1
    assert cc["per_file"]["MON2CHA.DAX"]["full_name"] == 2
    assert cc["totals"]["names"] == 21


def test_name_cross_check_first_word_fallback(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"MON3CHA.DAX": [make_rec(b"ORC LEADER")]})
    cat = write_catalog(tmp_path / "cat.json", [payload("ECL3.DAX", "THE ORC IS ANGRY")])
    res, _ = do_run(inst, tmp_path, catalog=cat)
    assert res["cross_checks"]["per_file"]["MON3CHA.DAX"]["first_word_only"] == 1


def test_name_cross_check_ignores_non_readable_payloads(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    cat = write_catalog(tmp_path / "cat.json", [payload("ECL1.DAX", "ORC", cls="short")])
    res, _ = do_run(inst, tmp_path, catalog=cat)
    assert res["cross_checks"]["per_file"]["MON1CHA.DAX"]["full_name"] == 0
    assert res["cross_checks"]["per_file"]["MON1CHA.DAX"]["unmatched"] == 3


def test_name_cross_check_is_skipped_without_the_catalogue(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    res, _ = do_run(inst, tmp_path)
    assert res["cross_checks"]["status"] == "skipped"
    assert "absent" in res["cross_checks"]["catalogue"]


def test_onscreen_names_are_checked_in_text_and_in_mon_names(tmp_path):
    inst = write_install(tmp_path / "data" / "inst", {"MON4CHA.DAX": [make_rec(b"KOBOLD")]})
    cat = write_catalog(tmp_path / "cat.json", [payload("ECL5.DAX", "KOBOLDS LAUGH")])
    res, _ = do_run(inst, tmp_path, catalog=cat)
    by = {s["term"]: s for s in res["cross_checks"]["onscreen_names"]}
    assert by["KOBOLD"]["in_readable_text_archives"] == ["ECL5.DAX"]
    assert by["KOBOLD"]["in_monster_names"] == [{"archive": "MON4CHA.DAX", "name": "KOBOLD"}]
    assert by["KOBOLD"]["consistent"] is True
    assert by["BUGBEAR"]["consistent"] is False


# ---- outputs, determinism, install untouched ------------------------------

def test_json_schema_and_no_raw_dump(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    res, out = do_run(inst, tmp_path)
    pm.write_outputs(res, out)
    doc = json.loads((out / "monsters.json").read_text(encoding="utf-8"))
    assert doc["schema"] == "openua.por-monster-catalog" and doc["schema_version"] == 1
    assert doc["status"] == "HYPOTHESIS-LAYOUT" and doc["playable"] is False
    assert doc["record_count"] == 24
    for r in doc["records"]:
        assert set(r) == {"archive", "toc_index", "block_id", "index", "fields", "raw_sha256",
                          "failed_checks"}
        assert len(r["raw_sha256"]) == 64
    assert "raw" not in json.dumps(doc).lower().replace("raw_sha256", "")


def test_markdown_truncates_monster_table_to_60_rows_and_states_count(tmp_path):
    per = {"MON%dCHA.DAX" % n: [make_rec(b"ORC", hp=n + i) for i in range(1, 23)] for n in range(1, 9)}
    inst = write_install(tmp_path / "data" / "inst", per)
    res, out = do_run(inst, tmp_path)
    pm.write_outputs(res, out)
    md = (out / "monsters.md").read_text(encoding="utf-8")
    assert "Showing the first 60 of 176 records" in md
    table = md.split("## Monster table")[1]
    rows = [ln for ln in table.splitlines() if ln.startswith("| MON")]
    assert len(rows) == 60
    assert "HYPOTHESIS-LAYOUT" in md and "playable: false" in md


def test_output_is_deterministic(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    res1, out1 = do_run(inst, tmp_path)
    pm.write_outputs(res1, out1)
    b1 = ((out1 / "monsters.json").read_bytes(), (out1 / "monsters.md").read_bytes())
    res2, out2 = do_run(inst, tmp_path)
    pm.write_outputs(res2, out2)
    assert b1 == ((out2 / "monsters.json").read_bytes(), (out2 / "monsters.md").read_bytes())


def test_install_is_never_written(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")

    def snap(root: Path) -> dict:
        return {str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns)
                for p in sorted(root.rglob("*")) if p.is_file()}

    before = snap(inst)
    pm.main(["--install", str(inst), "--out", str(tmp_path / "data" / "out"),
             "--text-catalog", str(tmp_path / "none.json")])
    assert snap(inst) == before
    assert (tmp_path / "data" / "out" / "monsters.json").is_file()


def test_main_writes_both_outputs_under_data(tmp_path):
    inst = write_install(tmp_path / "data" / "inst")
    rc = pm.main(["--install", str(inst), "--out", str(tmp_path / "data" / "out"),
                  "--text-catalog", str(tmp_path / "none.json")])
    assert rc == 0
    assert (tmp_path / "data" / "out" / "monsters.md").is_file()


def test_module_docstring_declares_status_and_not_playable():
    doc = pm.__doc__
    assert "Status: HYPOTHESIS-LAYOUT DECODER" in doc
    assert "playable: false" in doc


# ---- the real install (skipped without it) --------------------------------

@pytest.mark.skipif(not (REAL_INSTALL / "POOLRAD" / "MON1CHA.DAX").is_file()
                    and not (REAL_INSTALL / "MON1CHA.DAX").is_file(),
                    reason="Pool of Radiance install not present")
def test_real_install_decodes_172_records(tmp_path):
    res, _ = pm.run(str(REAL_INSTALL), str(tmp_path / "data" / "real"), None,
                    str(tmp_path / "absent.json"))
    assert res["record_count"] == 172
    assert [f["block_count"] for f in res["files"]] == [15, 28, 20, 26, 19, 22, 24, 18]
