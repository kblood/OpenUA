"""Tests for tools/por_monster_pic_link.py (monster record -> same-numbered picture block hypothesis).

Fixtures are synthetic: MONnCHA.DAX records (285 bytes), PIC<n>/CPIC<n>/SPRIT<n>.DAX archives with
known block ids, all written with the documented DAX container. The tests pin the tool's matching,
its shuffled control, its refusals and its determinism. They do not prove a link against retail
data. The one real-install test asserts structure only and skips without the install.
"""
import hashlib
import json
import os
import random
import struct
import sys
from pathlib import Path

import pytest

TOOLS = os.path.join(os.path.dirname(__file__), "..", "tools")
sys.path.insert(0, TOOLS)
import por_monster_pic_link as mpl  # noqa: E402
import por_monster_decode as md  # noqa: E402

REAL_INSTALL = Path(os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance/POOLRAD"))
REAL_MONSTERS = Path(__file__).resolve().parents[1] / "data" / "work" / "por-monsters" / "decode" / "monsters.json"
REC = 285
NUMBERS = (1, 2, 3, 4)
ICON = 108


# ---- synthetic writers (test-only) -----------------------------------------

def rle_literal(raw: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks):
    """blocks: list of (block_id, raw). Returns DAX bytes with a literal-RLE body."""
    toc = bytearray()
    data = bytearray()
    off = 0
    for bid, raw in blocks:
        comp = rle_literal(raw)
        toc += bytes([bid]) + off.to_bytes(4, "little") + len(raw).to_bytes(2, "little") + len(comp).to_bytes(2, "little")
        data += comp
        off += len(comp)
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


PIX = bytes([0x12]) * 32   # 4 rows x 16 px, 4 bits per pixel


def cpic_block():
    return struct.pack("<HHHH", 4, 2, 0, 0) + bytes([1]) + bytes(8) + PIX          # 49 bytes


def anim_block():
    return bytes([1]) + struct.pack("<IHHHH", 0, 4, 2, 0, 0) + bytes([0]) + bytes(8) + PIX   # 54 bytes


def fam_ids(family, n):
    if family == "PIC":
        return [10 * n + 1, 10 * n + 2]
    if family == "CPIC":
        return [10 * n + 3, 10 * n + 4, 10 * n + 5]
    return [10 * n + 6]   # SPRIT


def fam_block(family):
    return cpic_block() if family == "CPIC" else anim_block()


def write_archives(folder: Path, numbers=NUMBERS):
    for n in numbers:
        for fam in ("PIC", "CPIC", "SPRIT"):
            blocks = [(bid, fam_block(fam)) for bid in fam_ids(fam, n)]
            (folder / ("%s%d.DAX" % (fam, n))).write_bytes(make_dax(blocks))


def make_record(rng, name, value):
    raw = bytearray(rng.randrange(256) for _ in range(REC))
    raw[0] = len(name)
    raw[1:1 + len(name)] = name.encode("ascii")
    raw[ICON] = value
    return bytes(raw)


def build_world(tmp_path: Path, specs, seed=7, drop=None):
    """specs: list of dicts {number, name, value}. Writes install/ and monsters.json.

    Returns (install_dir, monsters_json_path, out_dir). The out dir sits under tmp_path/data.
    """
    rng = random.Random(seed)
    inst = tmp_path / "install"
    inst.mkdir()
    write_archives(inst)
    per_file = {}
    for s in specs:
        per_file.setdefault(s["number"], []).append(s)
    files, records = [], []
    for n in sorted(per_file):
        name = "MON%dCHA.DAX" % n
        blocks = []
        raws = []
        for i, s in enumerate(per_file[n]):
            raw = make_record(rng, s["name"], s["value"])
            raws.append(raw)
            blocks.append((i + 1, raw))
        dax = make_dax(blocks)
        (inst / name).write_bytes(dax)
        files.append({"file": name, "sha256": hashlib.sha256(dax).hexdigest(), "block_count": len(blocks),
                      "block_ids": [b for b, _ in blocks]})
        for i, (s, raw) in enumerate(zip(per_file[n], raws)):
            records.append({"index": len(records), "archive": name, "block_id": i + 1, "toc_index": i,
                            "failed_checks": [], "raw_sha256": hashlib.sha256(raw).hexdigest(),
                            "fields": {"name": s["name"], "icon_size": s["value"]}})
    if drop:
        (inst / drop).unlink()
    monsters = {"schema": md.SCHEMA, "schema_version": md.SCHEMA_VERSION, "status": "HYPOTHESIS-LAYOUT",
                "playable": False, "layout": {"id": md.POOL_LAYOUT_CANDIDATE["id"], "record_size": REC},
                "files": files, "records": records, "record_count": len(records)}
    mp = tmp_path / "monsters.json"
    mp.write_text(json.dumps(monsters), encoding="utf-8")
    return inst, mp, tmp_path / "data" / "out"


def planted_specs(seed=1, per_number=10, family=None):
    rng = random.Random(seed)
    out = []
    for n in NUMBERS:
        for k in range(per_number):
            fam = family or rng.choice(("PIC", "CPIC", "SPRIT"))
            out.append({"number": n, "name": "M%d_%d" % (n, k), "value": rng.choice(fam_ids(fam, n))})
    return out


def random_specs(seed=2, per_number=10):
    rng = random.Random(seed)
    return [{"number": n, "name": "R%d_%d" % (n, k), "value": rng.randrange(256)}
            for n in NUMBERS for k in range(per_number)]


def load(out_dir: Path):
    return json.loads((out_dir / mpl.JSON_NAME).read_text(encoding="utf-8"))


def icon_series(rep):
    return next(s for s in rep["candidate_fields"] if s["offset"] == ICON)


# ---- detection --------------------------------------------------------------

def test_planted_link_detected(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    s = icon_series(rep)
    assert s["same_number"]["fraction"] >= 0.90
    assert s["consistent"] is True
    assert rep["link"] is not None
    assert rep["verdict"].startswith("consistent link found")


def test_planted_link_is_the_icon_byte_candidate(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    assert rep["link"]["offset"] == ICON
    assert "icon_size" in rep["link"]["label"]
    assert rep["link"]["unlabelled"] is False


def test_planted_link_writes_contact_png(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    png = (out / mpl.CONTACT_NAME).read_bytes()
    assert png.startswith(b"\x89PNG\r\n\x1a\n")
    assert rep["contact"]["images"] == 24      # 40 linked records, first 24 rendered


def test_contact_limited_to_first_24_linked(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs(per_number=12))
    rep = mpl.run(str(inst), str(mp), str(out))
    assert len(rep["contact"]["items"]) == 24
    assert [i["row_index"] for i in rep["contact"]["items"]] == sorted(i["row_index"] for i in rep["contact"]["items"])


def test_table_rows_follow_record_order_and_pictures(tmp_path):
    specs = planted_specs(family="SPRIT")
    inst, mp, out = build_world(tmp_path, specs)
    rep = mpl.run(str(inst), str(mp), str(out))
    assert [r["name"] for r in rep["table"]] == [s["name"] for s in specs]
    for r, s in zip(rep["table"], specs):
        assert r["picture"]["archive"] == "SPRIT%d.DAX" % s["number"]
        assert r["picture"]["block_id"] == s["value"]


# ---- rejection --------------------------------------------------------------

def test_random_values_not_detected(tmp_path):
    inst, mp, out = build_world(tmp_path, random_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    assert rep["link"] is None
    assert rep["consistent_series"] == []
    assert rep["verdict"] == "no consistent link found"


def test_random_report_says_no_consistent_link_found(tmp_path):
    inst, mp, out = build_world(tmp_path, random_specs())
    mpl.run(str(inst), str(mp), str(out))
    md_text = (out / mpl.MD_NAME).read_text(encoding="utf-8")
    assert "No consistent link found" in md_text
    assert "Consistent link found" not in md_text


def test_no_contact_png_without_link(tmp_path):
    inst, mp, out = build_world(tmp_path, random_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    assert not (out / mpl.CONTACT_NAME).exists()
    assert rep["contact"] is None
    assert rep["table"] == [] and rep["duplicates"] == []


def test_stale_contact_png_removed_when_no_link(tmp_path):
    inst, mp, out = build_world(tmp_path, random_specs())
    out.mkdir(parents=True)
    (out / mpl.CONTACT_NAME).write_bytes(b"stale")
    mpl.run(str(inst), str(mp), str(out))
    assert not (out / mpl.CONTACT_NAME).exists()


def test_single_archive_number_is_not_a_link(tmp_path):
    specs = [{"number": 1, "name": "A%d" % k, "value": fam_ids("CPIC", 1)[k % 3]} for k in range(20)]
    inst, mp, out = build_world(tmp_path, specs)
    rep = mpl.run(str(inst), str(mp), str(out))
    s = icon_series(rep)
    assert s["same_number"]["fraction"] == 1.0
    assert s["consistent"] is False
    assert rep["link"] is None


# ---- the control and the baseline -------------------------------------------

def test_control_lower_than_fraction(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    s = icon_series(rep)
    assert s["control"]["mean_same_number"] < s["same_number"]["fraction"] - 0.5
    assert s["separation"] >= 0.5


def test_control_is_deterministic():
    numbers = [1, 2, 3, 4] * 10
    union = {n: frozenset(fam_ids("PIC", n) + fam_ids("CPIC", n) + fam_ids("SPRIT", n)) for n in NUMBERS}
    values = [random.Random(5).randrange(256) for _ in numbers]
    a = mpl.control_means(values, numbers, union)
    b = mpl.control_means(values, numbers, union)
    assert a == b
    assert len(a) == mpl.CONTROL_PERMUTATIONS


def test_baseline_is_block_density(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    s = icon_series(rep)
    # per number: PIC 2 + CPIC 3 + SPRIT 1 = 6 block ids, so the uniform baseline is 6/256
    assert s["baseline_same_number"] == round(6 / 256, 4)


def test_control_drops_when_values_move_between_numbers(tmp_path):
    # every MON1 record holds a MON1 id and every MON2 record a MON2 id, so the fraction is 1.0; the
    # shuffle moves values across numbers, so its mean must fall well below 1.0
    specs = [{"number": n, "name": "S%d_%d" % (n, k), "value": fam_ids("SPRIT", n)[0]}
             for n in (1, 2) for k in range(15)]
    inst, mp, out = build_world(tmp_path, specs)
    rep = mpl.run(str(inst), str(mp), str(out))
    s = icon_series(rep)
    assert s["same_number"]["fraction"] == 1.0
    assert s["control"]["mean_same_number"] < 0.9


# ---- per-archive and any-archive counts --------------------------------------

def test_per_archive_family_counts(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs(family="SPRIT"))
    rep = mpl.run(str(inst), str(mp), str(out))
    s = icon_series(rep)
    assert s["by_family"] == {"CPIC": 0, "PIC": 0, "SPRIT": s["records"]}


def test_wrong_number_counts_only_in_any_archive(tmp_path):
    specs = []
    for n in NUMBERS:
        other = n % 4 + 1
        for k in range(10):
            specs.append({"number": n, "name": "W%d_%d" % (n, k), "value": fam_ids("CPIC", other)[0]})
    inst, mp, out = build_world(tmp_path, specs)
    rep = mpl.run(str(inst), str(mp), str(out))
    s = icon_series(rep)
    assert s["same_number"]["count"] == 0
    assert s["any_archive"]["fraction"] == 1.0
    assert s["consistent"] is False


def test_planted_any_archive_fraction_at_least_same_number(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    s = icon_series(rep)
    assert s["any_archive"]["count"] >= s["same_number"]["count"]


# ---- duplicates ---------------------------------------------------------------

def test_duplicates_reported(tmp_path):
    # the first 8 planted records are MON1; make three of them share one combat picture block
    specs = planted_specs(per_number=8)
    dup_id = fam_ids("CPIC", 1)[0]
    for s in specs[:3]:
        s["value"] = dup_id
    specs[0]["name"], specs[1]["name"], specs[2]["name"] = "GOBLIN", "GOBLIN GUARD", "GOBLIN LEADER"
    inst, mp, out = build_world(tmp_path, specs)
    rep = mpl.run(str(inst), str(mp), str(out))
    assert rep["link"] is not None
    groups = [d for d in rep["duplicates"] if d["archive"] == "CPIC1.DAX" and d["block_id"] == dup_id]
    assert len(groups) == 1
    assert groups[0]["count"] >= 3
    joined = " ".join(groups[0]["records"])
    assert "GOBLIN GUARD" in joined and "GOBLIN LEADER" in joined and "GOBLIN (" in joined


def test_no_duplicates_when_every_picture_is_unique(tmp_path):
    specs = []
    for n in NUMBERS:
        for k, fam in enumerate(("PIC", "CPIC", "SPRIT")):
            specs.append({"number": n, "name": "U%d_%d" % (n, k), "value": fam_ids(fam, n)[0]})
    inst, mp, out = build_world(tmp_path, specs)
    rep = mpl.run(str(inst), str(mp), str(out))
    assert rep["link"] is not None
    assert rep["duplicates"] == []


# ---- scan and fields ---------------------------------------------------------

def test_scan_covers_all_285_offsets(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    assert [r["offset"] for r in rep["raw_scan"]] == list(range(REC))


def test_candidate_fields_come_from_the_pool_layout(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    rep = mpl.run(str(inst), str(mp), str(out))
    labels = " ".join(s["label"] for s in rep["candidate_fields"])
    assert "icon_size" in labels and "hp" in labels and "ac" in labels
    assert "name" not in labels      # pascal field, not a u8 candidate
    assert len({s["offset"] for s in rep["candidate_fields"]}) == len(rep["candidate_fields"])


# ---- refusals ----------------------------------------------------------------

def test_refuse_output_without_data_ancestor(tmp_path):
    inst, mp, _ = build_world(tmp_path, planted_specs())
    with pytest.raises(mpl.Refusal, match="data"):
        mpl.run(str(inst), str(mp), str(tmp_path / "out"))


def test_refuse_output_inside_install(tmp_path):
    inst, mp, _ = build_world(tmp_path, planted_specs())
    with pytest.raises(mpl.Refusal, match="install"):
        mpl.run(str(inst), str(mp), str(inst / "data" / "x"))


def test_refuse_missing_archive(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs(), drop="CPIC2.DAX")
    with pytest.raises(mpl.Refusal, match="CPIC2.DAX"):
        mpl.run(str(inst), str(mp), str(out))


def test_refuse_wrong_schema(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    d = json.loads(mp.read_text(encoding="utf-8"))
    d["schema"] = "something.else"
    mp.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(mpl.Refusal, match="schema"):
        mpl.run(str(inst), str(mp), str(out))


def test_refuse_wrong_layout_id(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    d = json.loads(mp.read_text(encoding="utf-8"))
    d["layout"]["id"] = "other-layout"
    mp.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(mpl.Refusal, match="layout"):
        mpl.run(str(inst), str(mp), str(out))


def test_refuse_raw_sha_mismatch(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    d = json.loads(mp.read_text(encoding="utf-8"))
    d["records"][0]["raw_sha256"] = "0" * 64
    mp.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(mpl.Refusal, match="raw_sha256"):
        mpl.run(str(inst), str(mp), str(out))


def test_refuse_install_file_differs_from_json(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    d = json.loads(mp.read_text(encoding="utf-8"))
    d["files"][0]["sha256"] = "1" * 64
    mp.write_text(json.dumps(d), encoding="utf-8")
    with pytest.raises(mpl.Refusal, match="sha256"):
        mpl.run(str(inst), str(mp), str(out))


def test_refuse_missing_monsters_file(tmp_path):
    inst, _, out = build_world(tmp_path, planted_specs())
    with pytest.raises(mpl.Refusal, match="unreadable"):
        mpl.run(str(inst), str(tmp_path / "nope.json"), str(out))


def test_main_returns_2_on_refusal(tmp_path, capsys):
    inst, _, out = build_world(tmp_path, planted_specs())
    rc = mpl.main(["--install", str(inst), "--monsters", str(tmp_path / "nope.json"), "--out", str(out)])
    assert rc == 2
    assert "refused" in capsys.readouterr().err


# ---- determinism, read-only, shape -------------------------------------------

def test_determinism_json_md_and_png(tmp_path):
    inst, mp, _ = build_world(tmp_path, planted_specs())
    a = tmp_path / "data" / "a"
    b = tmp_path / "data" / "b"
    mpl.run(str(inst), str(mp), str(a))
    mpl.run(str(inst), str(mp), str(b))
    for name in (mpl.JSON_NAME, mpl.MD_NAME, mpl.CONTACT_NAME):
        assert (a / name).read_bytes() == (b / name).read_bytes()


def test_install_never_written(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())

    def snap(folder):
        return {p.name: (hashlib.sha256(p.read_bytes()).hexdigest(), p.stat().st_mtime_ns)
                for p in sorted(folder.iterdir()) if p.is_file()}

    before = snap(inst)
    mpl.run(str(inst), str(mp), str(out))
    assert snap(inst) == before


def test_json_schema_and_playable_false(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    mpl.run(str(inst), str(mp), str(out))
    rep = load(out)
    assert rep["schema"] == "openua.por-monster-pic-link"
    assert rep["schema_version"] == 1
    assert rep["playable"] is False
    assert rep["status"].startswith("HYPOTHESIS CHECK")
    assert rep["inputs"]["monster_records"] == len(planted_specs())


def test_md_has_status_line(tmp_path):
    inst, mp, out = build_world(tmp_path, planted_specs())
    mpl.run(str(inst), str(mp), str(out))
    text = (out / mpl.MD_NAME).read_text(encoding="utf-8")
    assert "HYPOTHESIS CHECK" in text and "playable: false" in text


# ---- real data (skips without the install and the monsters JSON) -------------

@pytest.mark.skipif(not (REAL_INSTALL.is_dir() and REAL_MONSTERS.is_file()),
                    reason="needs the retail install and data/work/por-monsters/decode/monsters.json")
def test_real_data_structure(tmp_path):
    out = tmp_path / "data" / "real"
    rep = mpl.run(str(REAL_INSTALL), str(REAL_MONSTERS), str(out))
    assert rep["playable"] is False
    assert rep["inputs"]["monster_records"] == 172
    assert len(rep["raw_scan"]) == REC
    assert len(rep["archives"]) == 24
    assert rep["verdict"]
    assert (out / mpl.JSON_NAME).is_file() and (out / mpl.MD_NAME).is_file()
    assert (out / mpl.CONTACT_NAME).is_file() == (rep["link"] is not None)
