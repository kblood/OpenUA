"""Tests for tools/gfx_a8_strings.py (G-ART A8 / P8 research, static, read only).

Synthetic tests build small fake executables under tmp_path; they need no retail data.
The real-install test reads CKIT.EXE from the FRUA install and SKIPS when it is absent.
Nothing here writes to an install: output goes only to tmp_path or a folder named data.
"""
import hashlib
import json
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import gfx_a8_strings as g8  # noqa: E402

REAL_FRUA = Path(g8.DEFAULT_FRUA)


def fake_exe(tmp_path, name, strings, pad=b"\x00\x01\x02\x03"):
    """A fake binary: each string NUL-terminated, separated by non-printable pad bytes."""
    data = bytearray(b"MZ" + b"\x90" * 14)
    for s in strings:
        data += pad + s.encode("ascii") + b"\x00"
    p = tmp_path / name
    p.write_bytes(bytes(data))
    return p


def test_format_strings_are_classified_as_format(tmp_path):
    fake_exe(tmp_path, "CKIT.EXE", ["CPIC1%03d.tlb", "PIC%c1%03d.tlb", "%s%d%03d.tlb"])
    rep = g8.build_report(tmp_path, ["CKIT.EXE"], 4)
    by = {s["text"]: s for s in rep["strings"]}
    assert by["CPIC1%03d.tlb"]["kind"] == "format"
    assert by["CPIC1%03d.tlb"]["families"] == ["CPIC"]
    assert by["PIC%c1%03d.tlb"]["families"] == ["PIC"]
    assert by["%s%d%03d.tlb"]["families"] == []  # a generic library format names no family


def test_literal_file_names_and_offsets(tmp_path):
    fake_exe(tmp_path, "CKIT.EXE", ["ITEMS.DAT", "back1"])
    rep = g8.build_report(tmp_path, ["CKIT.EXE"], 4)
    by = {s["text"]: s for s in rep["strings"]}
    assert by["ITEMS.DAT"]["kind"] == "file"
    assert by["ITEMS.DAT"]["families"] == ["ITEM"]
    assert by["back1"]["families"] == ["BACK"]
    # offsets are real file offsets: the first string starts after the 16-byte header + pad
    raw = (tmp_path / "CKIT.EXE").read_bytes()
    off = by["ITEMS.DAT"]["offset"]
    assert raw[off:off + 9] == b"ITEMS.DAT"


def test_prose_does_not_name_a_family(tmp_path):
    # Prose with spaces must not count as HEAD / ICON / BODY, and must be dropped.
    fake_exe(tmp_path, "CKIT.EXE", ["is beheaded", "Combat icon", "'s body for valuables."])
    rep = g8.build_report(tmp_path, ["CKIT.EXE"], 4)
    assert rep["strings"] == []
    assert "HEAD" in rep["absent_families"]
    assert "ICON" in rep["absent_families"]
    assert "BODY" in rep["absent_families"]


def test_cbody_is_not_a_standalone_body(tmp_path):
    fake_exe(tmp_path, "CKIT.EXE", ["CBODYS"])
    rep = g8.build_report(tmp_path, ["CKIT.EXE"], 4)
    assert rep["by_family"]["CBODY"]["count"] == 1
    assert "BODY" in rep["absent_families"]


def test_min_len_drops_short_runs(tmp_path):
    fake_exe(tmp_path, "CKIT.EXE", ["cpic", "CPIC1%03d.tlb"])
    rep3 = g8.build_report(tmp_path, ["CKIT.EXE"], 3)
    rep8 = g8.build_report(tmp_path, ["CKIT.EXE"], 8)
    assert len(rep3["strings"]) >= 2
    assert all(len(s["text"]) >= 8 for s in rep8["strings"])


def test_family_hits_count_all_runs_not_only_kept(tmp_path):
    fake_exe(tmp_path, "CKIT.EXE", ["cpic", "CPIC1%03d.tlb"])
    rep = g8.build_report(tmp_path, ["CKIT.EXE"], 4)
    hits = rep["files"][0]["family_hits_all_runs"]
    assert hits["CPIC"] == 2
    assert hits["HEAD"] == 0


def test_missing_exe_is_reported_not_fatal(tmp_path):
    fake_exe(tmp_path, "CKIT.EXE", ["TITLE"])
    rep = g8.build_report(tmp_path, ["CKIT.EXE", "NOPE.EXE"], 4)
    assert rep["missing"] == ["NOPE.EXE"]
    assert [f["name"] for f in rep["files"]] == ["CKIT.EXE"]


def test_refuses_output_inside_install(tmp_path, capsys):
    install = tmp_path / "Unlimited Adventures"
    install.mkdir()
    fake_exe(install, "CKIT.EXE", ["TITLE"])
    before = sorted(p.name for p in install.iterdir())
    rc = g8.main(["--frua", str(install), "--out", str(install / "strings.json")])
    assert rc == 2
    assert sorted(p.name for p in install.iterdir()) == before  # nothing written


def test_writes_under_data_folder_outside_install(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    fake_exe(install, "CKIT.EXE", ["CPIC1%03d.tlb", "TITLE"])
    before = hashlib.sha256((install / "CKIT.EXE").read_bytes()).hexdigest()
    out = tmp_path / "data" / "gfx-a8" / "strings.json"
    rc = g8.main(["--frua", str(install), "--out", str(out)])
    assert rc == 0
    doc = json.loads(out.read_text(encoding="ascii"))
    assert doc["playable"] is False
    assert doc["schema"] == "openua.gfx-a8-strings"
    assert hashlib.sha256((install / "CKIT.EXE").read_bytes()).hexdigest() == before


def test_missing_install_folder_is_an_error(tmp_path):
    rc = g8.main(["--frua", str(tmp_path / "nowhere")])
    assert rc == 1


def test_no_executable_is_an_error(tmp_path):
    rc = g8.main(["--frua", str(tmp_path)])
    assert rc == 1


@pytest.mark.skipif(not (REAL_FRUA / "CKIT.EXE").is_file(), reason="FRUA install not present")
def test_real_ckit_exe_formats_and_absences():
    rep = g8.build_report(REAL_FRUA, list(g8.DEFAULT_EXES), g8.DEFAULT_MIN_LEN)
    texts = {s["text"] for s in rep["strings"]}
    # The per-id formats the notes rely on (docs/gfx-a4b-dos-resolver.md section 2).
    for want in ["CPIC1%03d.tlb", "PIC%c1%03d.tlb", "SPRI0%03d.tlb", "BIGP0%03d.tlb",
                 "%s%d%03d.tlb", "%s.tlb", "8x8d%c%d", "DungCom1", "WildCom1", "CBODYS",
                 "ITEMS.DAT", "back1", "back2"]:
        assert want in texts, want
    # No FRUA string names these classes: the evidence for "no FRUA slot" (HYPOTHESIS).
    for absent in ["HEAD", "CHEAD", "BODY", "ICON", "FINAL", "RANDCOM", "SQRPAC", "BACPAC"]:
        assert absent in rep["absent_families"], absent
    ckit = [f for f in rep["files"] if f["name"] == "CKIT.EXE"][0]
    assert ckit["bytes"] == 587843
    assert ckit["sha256"] == hashlib.sha256((REAL_FRUA / "CKIT.EXE").read_bytes()).hexdigest()
