"""Tests for tools/por_monster_layout_check.py (Pool of Radiance monster layout hypothesis check).

Fixtures are synthetic. An 8-byte made-up record layout (name 4 bytes, hp, ac, level, pad) is
written into MONnCHA.DAX containers that use the documented DAX container (9-byte TOC entries,
signed-byte RLE; GoldBox docs/dax-format.md). The 285-byte Pool layout is also exercised with
synthetic records. These tests pin the tool's arithmetic and refusals. They do not prove any
layout against retail data. The one real-data test asserts structure only and skips without the
install.
"""
import json
import os
import re
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_monster_layout_check as pm  # noqa: E402

REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance"))


# ---- synthetic writers (test-only) -----------------------------------------

def rle_literal(raw: bytes) -> bytes:
    """Encode as signed-byte RLE literal runs (control = run length - 1, max 128 per run)."""
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks: list[bytes]) -> bytes:
    """A DAX container: 2-byte TOC size, 9-byte entries, contiguous data chain to EOF."""
    toc = bytearray()
    data = bytearray()
    for i, raw in enumerate(blocks):
        comp = rle_literal(raw)
        toc.append(i + 1)                                   # block id
        toc += len(data).to_bytes(4, "little")              # data offset
        toc += len(raw).to_bytes(2, "little")               # raw size
        toc += len(comp).to_bytes(2, "little")              # comp size
        data += comp
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


def rec8(name: bytes = b"GOB", hp: int = 10, ac: int = 2, level: int = 3) -> bytes:
    """Made-up 8-byte layout: name 4 bytes NUL-padded, hp u8, ac i8, level u8, pad u8."""
    return name.ljust(4, b"\0")[:4] + bytes([hp, ac & 0xFF, level, 0])


def write_install(root: Path, per_file: dict | None = None, skip: str | None = None) -> Path:
    """Write MON1CHA..MON8CHA.DAX into root. per_file maps a name to its block list."""
    root.mkdir(parents=True, exist_ok=True)
    for n in range(1, 9):
        name = "MON%dCHA.DAX" % n
        if name == skip:
            continue
        blocks = per_file.get(name) if per_file and name in per_file else \
            [rec8(b"ORC", 10 + i, 2, 3) for i in range(3)]
        (root / name).write_bytes(make_dax(blocks))
    return root


def layout_file(tmp_path: Path, obj: dict) -> Path:
    p = tmp_path / "layout.json"
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


EIGHT_BYTE_LAYOUT = {
    "record_size": 8,
    "fields": [
        {"name": "name", "offset": 0, "size": 4, "type": "ascii", "role": "name"},
        {"name": "hp", "offset": 4, "size": 1, "type": "u8", "role": "hp"},
        {"name": "ac", "offset": 5, "size": 1, "type": "i8", "role": "ac"},
        {"name": "level", "offset": 6, "size": 1, "type": "u8", "role": "level"},
        {"name": "pad", "offset": 7, "size": 1, "type": "u8", "role": "none"},
    ],
}


def run_main(install: Path, out: Path, layout: Path | None = None) -> int:
    argv = ["--install", str(install), "--out", str(out)]
    if layout is not None:
        argv += ["--layout", str(layout)]
    return pm.main(argv)


def load_json(out: Path) -> dict:
    return json.loads((out / "monster-layout-check.json").read_text(encoding="utf-8"))


def find_row(layout: dict, field: str) -> dict:
    return next(r for r in layout["fields"] if r["field"] == field)


def snapshot(root: Path) -> dict:
    return {p.name: (p.stat().st_size, p.read_bytes()) for p in sorted(root.iterdir()) if p.is_file()}


# ---- divisibility ----------------------------------------------------------

def test_gcd_per_file_and_across_for_8_byte_blocks(tmp_path):
    install = write_install(tmp_path / "install")
    out = tmp_path / "data" / "out"
    assert run_main(install, out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT)) == 0
    d = load_json(out)
    assert all(fr["gcd"] == 8 for fr in d["files"])
    assert d["across_files"]["gcd"] == 8
    assert d["across_files"]["block_count"] == 24
    assert 8 in d["across_files"]["divides_all_blocks"]


def test_pool_285_size_divides_synthetic_285_blocks(tmp_path):
    per = {}
    for n in range(1, 9):
        per["MON%dCHA.DAX" % n] = [bytes(285), bytes(285)]
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    assert run_main(install, out) == 0
    d = load_json(out)
    assert 285 in d["across_files"]["divides_all_blocks"]
    assert d["across_files"]["gcd"] == 285
    assert d["layouts"][0]["id"] == "pool-285"
    assert d["layouts"][0]["divides_every_file"] == pm.FILES


def test_no_candidate_divides_reports_none(tmp_path):
    per = {"MON%dCHA.DAX" % n: [bytes(7)] for n in range(1, 9)}
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    assert run_main(install, out) == 0
    d = load_json(out)
    assert d["across_files"]["divides_all_blocks"] == []
    assert "no candidate record size divides every block" in d["verdict"]
    assert d["across_files"]["gcd"] == 7


def test_partial_divisibility_is_reported(tmp_path):
    per = {"MON%dCHA.DAX" % n: [rec8()] for n in range(1, 9)}
    per["MON2CHA.DAX"] = [rec8(), bytes(7)]          # 8 divides one block of MON2, not both
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    assert run_main(install, out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT)) == 0
    d = load_json(out)
    lay = next(x for x in d["layouts"] if x["id"].startswith("custom-"))
    assert lay["divides_some_blocks_only"] == ["MON2CHA.DAX"]
    assert "MON2CHA.DAX" not in lay["divides_every_file"]


def test_every_candidate_size_has_a_source():
    for c in pm.CANDIDATE_SIZES:
        assert c["source"].strip(), c
        assert ":" in c["source"] or ".md" in c["source"], c
    for lay in pm.BUILTIN_LAYOUTS:
        assert lay["source"].strip()
        assert lay.get("short")


# ---- field plausibility ----------------------------------------------------

def test_custom_layout_fields_all_plausible_for_synthetic_data(tmp_path):
    install = write_install(tmp_path / "install")
    out = tmp_path / "data" / "out"
    assert run_main(install, out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT)) == 0
    lay = next(x for x in load_json(out)["layouts"] if x["id"].startswith("custom-"))
    assert lay["records_evaluated"] == 24
    assert find_row(lay, "name")["fraction"] == 1.0
    assert find_row(lay, "hp")["fraction"] == 1.0
    assert find_row(lay, "ac")["fraction"] == 1.0
    assert find_row(lay, "level")["fraction"] == 1.0
    assert find_row(lay, "pad")["plausible"] is None


def test_shuffled_control_is_clearly_lower(tmp_path):
    install = write_install(tmp_path / "install")
    out = tmp_path / "data" / "out"
    assert run_main(install, out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT)) == 0
    lay = next(x for x in load_json(out)["layouts"] if x["id"].startswith("custom-"))
    name = find_row(lay, "name")
    ac = find_row(lay, "ac")
    assert name["control_fraction"] < 0.5
    assert ac["control_fraction"] < 0.5
    assert name["separation"] > 0.5
    assert ac["separation"] > 0.5


def test_control_is_deterministic(tmp_path):
    install = write_install(tmp_path / "install")
    a = tmp_path / "data" / "a"
    b = tmp_path / "data" / "b"
    lay = layout_file(tmp_path, EIGHT_BYTE_LAYOUT)
    run_main(install, a, lay)
    run_main(install, b, lay)
    ja = load_json(a)
    jb = load_json(b)
    assert [find_row(x, "name")["control_fraction"] for x in ja["layouts"] if x["fields"]] == \
        [find_row(x, "name")["control_fraction"] for x in jb["layouts"] if x["fields"]]


def test_hp_zero_is_implausible(tmp_path):
    per = {"MON%dCHA.DAX" % n: [rec8(hp=0), rec8(hp=5)] for n in range(1, 9)}
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    run_main(install, out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT))
    lay = next(x for x in load_json(out)["layouts"] if x["id"].startswith("custom-"))
    assert find_row(lay, "hp")["fraction"] == 0.5


def test_ac_outside_minus10_to_10_is_implausible(tmp_path):
    per = {"MON%dCHA.DAX" % n: [rec8(ac=2), rec8(ac=-11), rec8(ac=10), rec8(ac=-10)] for n in range(1, 9)}
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    run_main(install, out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT))
    lay = next(x for x in load_json(out)["layouts"] if x["id"].startswith("custom-"))
    assert find_row(lay, "ac")["fraction"] == 0.75


def test_level_outside_0_to_20_is_implausible(tmp_path):
    per = {"MON%dCHA.DAX" % n: [rec8(level=20), rec8(level=21)] for n in range(1, 9)}
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    run_main(install, out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT))
    lay = next(x for x in load_json(out)["layouts"] if x["id"].startswith("custom-"))
    assert find_row(lay, "level")["fraction"] == 0.5


def test_inverted_ac_uses_60_minus_byte(tmp_path):
    layout = {"record_size": 8, "fields": [
        {"name": "ac_inv", "offset": 5, "size": 1, "type": "u8", "role": "ac", "inverted": True}]}
    # stored 58 -> AC 2 (plausible); stored 10 -> AC 50 (implausible)
    per = {"MON%dCHA.DAX" % n: [bytes([0, 0, 0, 0, 0, 58, 0, 0]), bytes([0, 0, 0, 0, 0, 10, 0, 0])]
           for n in range(1, 9)}
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    run_main(install, out, layout_file(tmp_path, layout))
    lay = next(x for x in load_json(out)["layouts"] if x["id"].startswith("custom-"))
    row = find_row(lay, "ac_inv")
    assert row["fraction"] == 0.5
    assert row["inverted"] is True


def test_pascal_name_rejects_bad_length_byte(tmp_path):
    layout = {"record_size": 8, "fields": [
        {"name": "name", "offset": 0, "size": 8, "type": "pascal", "role": "name"}]}
    good = bytes([3]) + b"ORC" + bytes(4)
    zero_len = bytes([0]) + b"ORC" + bytes(4)
    too_long = bytes([8]) + b"ORCORCO"  # length 8 exceeds size-1 = 7
    per = {"MON%dCHA.DAX" % n: [good, zero_len, too_long] for n in range(1, 9)}
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    run_main(install, out, layout_file(tmp_path, layout))
    lay = next(x for x in load_json(out)["layouts"] if x["id"].startswith("custom-"))
    row = find_row(lay, "name")
    assert row["records"] == 24
    assert row["fraction"] == round(1 / 3, 4)


def test_ascii_name_rejects_nonprintable_and_dirty_padding(tmp_path):
    layout = {"record_size": 8, "fields": [
        {"name": "name", "offset": 0, "size": 4, "type": "ascii", "role": "name"}]}
    ok = b"ORC\0" + bytes(4)
    nonprint = b"O\x01C\0" + bytes(4)
    dirty = b"OR" + bytes([0]) + b"C" + bytes(4)  # printable text after the NUL terminator
    per = {"MON%dCHA.DAX" % n: [ok, nonprint, dirty] for n in range(1, 9)}
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    run_main(install, out, layout_file(tmp_path, layout))
    lay = next(x for x in load_json(out)["layouts"] if x["id"].startswith("custom-"))
    assert find_row(lay, "name")["fraction"] == round(1 / 3, 4)


def test_untyped_numeric_field_is_not_scored(tmp_path):
    layout = {"record_size": 8, "fields": [
        {"name": "pad", "offset": 7, "size": 1, "type": "u8", "role": "none"}]}
    install = write_install(tmp_path / "install")
    out = tmp_path / "data" / "out"
    run_main(install, out, layout_file(tmp_path, layout))
    lay = next(x for x in load_json(out)["layouts"] if x["id"].startswith("custom-"))
    row = find_row(lay, "pad")
    assert row["plausible"] is None
    assert row["fraction"] is None
    assert lay["verdict"].startswith("no-checkable-fields")


def test_field_status_marks_candidate_never_verified(tmp_path):
    install = write_install(tmp_path / "install")
    out = tmp_path / "data" / "out"
    run_main(install, out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT))
    text = (out / "monster-layout-check.json").read_text(encoding="utf-8")
    assert '"verified"' not in text
    for lay in load_json(out)["layouts"]:
        for row in lay["fields"]:
            assert row["status"].startswith("candidate (from ")


# ---- custom layout validation ----------------------------------------------

def test_layout_refuses_field_past_record(tmp_path):
    bad = {"record_size": 8, "fields": [{"name": "x", "offset": 6, "size": 4, "type": "ascii"}]}
    rc = run_main(write_install(tmp_path / "install"), tmp_path / "data" / "out", layout_file(tmp_path, bad))
    assert rc == 2


def test_layout_refuses_unknown_type(tmp_path):
    bad = {"record_size": 8, "fields": [{"name": "x", "offset": 0, "size": 1, "type": "f32"}]}
    rc = run_main(write_install(tmp_path / "install"), tmp_path / "data" / "out", layout_file(tmp_path, bad))
    assert rc == 2


def test_layout_refuses_inverted_on_text(tmp_path):
    bad = {"record_size": 8, "fields": [{"name": "n", "offset": 0, "size": 4, "type": "ascii",
                                         "inverted": True}]}
    rc = run_main(write_install(tmp_path / "install"), tmp_path / "data" / "out", layout_file(tmp_path, bad))
    assert rc == 2


def test_layout_refuses_missing_or_non_json_file(tmp_path):
    missing = tmp_path / "nope.json"
    assert run_main(write_install(tmp_path / "install"), tmp_path / "data" / "out", missing) == 2
    junk = tmp_path / "junk.json"
    junk.write_text("{not json", encoding="utf-8")
    assert run_main(write_install(tmp_path / "install"), tmp_path / "data" / "out", junk) == 2


# ---- refusals --------------------------------------------------------------

def test_out_without_data_ancestor_refused(tmp_path):
    install = write_install(tmp_path / "install")
    assert run_main(install, tmp_path / "out") == 2
    assert not (tmp_path / "out").exists()


def test_validate_out_accepts_data_ancestor(tmp_path):
    got = pm.validate_out(tmp_path / "install", str(tmp_path / "data" / "deep" / "x"))
    assert got.name == "x"


def test_missing_install_file_refused(tmp_path):
    install = write_install(tmp_path / "install", skip="MON3CHA.DAX")
    out = tmp_path / "data" / "out"
    assert run_main(install, out) == 2
    assert not out.exists()


def test_missing_install_folder_refused(tmp_path):
    assert run_main(tmp_path / "nowhere", tmp_path / "data" / "out") == 2


def test_out_inside_install_refused(tmp_path):
    install = write_install(tmp_path / "data" / "install")
    assert run_main(install, install / "out") == 2


def test_unparseable_dax_refused(tmp_path):
    install = write_install(tmp_path / "install")
    (install / "MON5CHA.DAX").write_bytes(b"\x07\x00garbage-not-a-dax")
    assert run_main(install, tmp_path / "data" / "out") == 2


def test_install_resolved_from_poolrad_subfolder(tmp_path):
    root = tmp_path / "install"
    write_install(root / "POOLRAD")
    out = tmp_path / "data" / "out"
    assert run_main(root, out) == 0
    assert load_json(out)["install_subfolder"] == "POOLRAD"


# ---- outputs, determinism, install never written ---------------------------

def test_install_is_never_written(tmp_path):
    install = write_install(tmp_path / "install")
    before = snapshot(install)
    run_main(install, tmp_path / "data" / "out", layout_file(tmp_path, EIGHT_BYTE_LAYOUT))
    assert snapshot(install) == before


def test_outputs_are_deterministic(tmp_path):
    install = write_install(tmp_path / "install")
    lay = layout_file(tmp_path, EIGHT_BYTE_LAYOUT)
    a = tmp_path / "data" / "a"
    b = tmp_path / "data" / "b"
    run_main(install, a, lay)
    run_main(install, b, lay)
    assert (a / "monster-layout-check.json").read_bytes() == (b / "monster-layout-check.json").read_bytes()
    assert (a / "monster-layout-check.md").read_bytes() == (b / "monster-layout-check.md").read_bytes()


def test_json_header_keys(tmp_path):
    out = tmp_path / "data" / "out"
    run_main(write_install(tmp_path / "install"), out)
    d = load_json(out)
    assert d["schema"] == "openua.por-monster-layout-check"
    assert d["schema_version"] == 1
    assert d["status"] == "HYPOTHESIS-CHECK"
    assert d["playable"] is False
    assert "negative_control" in d and d["negative_control"]["seed"] == pm.SHUFFLE_SEED


def test_md_has_playable_false_and_at_most_five_names(tmp_path):
    per = {"MON%dCHA.DAX" % n: [rec8(b"N%02d" % i) for i in range(9)] for n in range(1, 9)}
    install = write_install(tmp_path / "install", per)
    out = tmp_path / "data" / "out"
    run_main(install, out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT))
    md = (out / "monster-layout-check.md").read_text(encoding="utf-8")
    assert "HYPOTHESIS-CHECK" in md and "`playable: false`" in md
    for names in load_json(out)["sample_names"].values():
        assert len(names) <= 5


def test_md_contains_no_long_hex_dump(tmp_path):
    out = tmp_path / "data" / "out"
    run_main(write_install(tmp_path / "install"), out, layout_file(tmp_path, EIGHT_BYTE_LAYOUT))
    md = (out / "monster-layout-check.md").read_text(encoding="utf-8")
    assert not re.search(r"(?:[0-9A-Fa-f]{2} ){8,}", md)


def test_refuses_without_writing_outputs(tmp_path):
    out = tmp_path / "out"
    run_main(write_install(tmp_path / "install"), out)
    assert not (out / "monster-layout-check.json").exists()


# ---- real install (skipped without it) -------------------------------------

@pytest.mark.skipif(not (REAL_INSTALL / "POOLRAD").is_dir() and not REAL_INSTALL.is_dir(),
                    reason="Pool of Radiance install not present")
def test_real_install_structure(tmp_path):
    out = tmp_path / "data" / "real"
    rc = pm.main(["--install", str(REAL_INSTALL), "--out", str(out)])
    assert rc == 0
    d = load_json(out)
    assert len(d["files"]) == 8
    assert [f["file"] for f in d["files"]] == pm.FILES
    for key in ("schema", "schema_version", "status", "playable", "files", "across_files",
                "candidate_sizes", "layouts", "negative_control", "sample_names", "verdict"):
        assert key in d
    assert d["playable"] is False
