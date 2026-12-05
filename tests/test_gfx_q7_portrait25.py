"""Tests for tools/gfx_q7_portrait25.py (G-ART round Q, T-Q7): text 136 event lookup and portrait read-back.

Synthetic tests need no retail data. Real-data tests read the PoR install (OPENUA_POR_INSTALL, the folder that
holds POOLRAD) and the D5e backup walls GEO010 under data/work, and SKIP when either is absent. Outputs go to a
temporary folder under a folder named data; the backup and the install are never written.
"""
import os
import sys
from pathlib import Path

import pytest

TOOLS = Path(__file__).resolve().parent.parent / "tools"
sys.path.insert(0, str(TOOLS))

import geo  # noqa: E402
import gfx_q7_portrait25 as q7  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
_ENV = os.environ.get("OPENUA_POR_INSTALL", "G:/Games/Pool of Radiance")
REAL_INSTALL = Path(_ENV) / "POOLRAD"
NEEDS_INSTALL = pytest.mark.skipif(not (REAL_INSTALL / "HEAD2.DAX").is_file(),
                                   reason="PoR install not present (OPENUA_POR_INSTALL)")
BACKUP_DESIGN = REPO / "data" / "work" / "frua-dos-backup-D5e" / "PORSLICE.DSN"
BACKUP_GEO = BACKUP_DESIGN / "GEO010.DAT"
NEEDS_GEO = pytest.mark.skipif(not BACKUP_GEO.is_file(), reason="D5e backup GEO010 (data/work) absent")
BACKUP_GEO_SHA = "63ef63de71fc0de0144e41041a8077a89e2cbc628f63e120754683cd42aa96cc"


def _out(tmp_path, name):
    p = tmp_path / "data" / name
    p.mkdir(parents=True)
    return p / "out"


def _synthetic_geo(message_events=(3,), strings=None, hook=(5, 3), hook_event=None):
    g = geo.Geo.blank(width=8, height=8)
    texts = strings or ["A HEALTHY GOBLIN.", "SEATED AT A TABLE IS A RAGGED OLD WOMAN. SHE GREETS YOU."]
    g.strg_write(texts)
    for idx in message_events:
        g.set_message(idx, [2])
    ev = message_events[0] if hook_event is None else hook_event
    g.set_cell(hook[0], hook[1], special=ev + 1)
    return g.build()


# --------------------------------------------------------------------------
# Synthetic: the text-136 three-way record
# --------------------------------------------------------------------------


def test_finds_the_one_message_event_that_shows_the_woman_text():
    found = q7.find_text_event(_synthetic_geo(message_events=(3,), hook=(5, 3)))
    assert found["event_0based"] == 3
    assert found["strg_1based"] == 2
    assert found["special_byte_for_event"] == 4
    assert found["hook_cells_col_row"] == [(5, 3)]
    assert found["message_lines"] == [2]


def test_refuses_when_the_text_is_missing():
    with pytest.raises(q7.Refusal, match="matches 0 STRG"):
        q7.find_text_event(_synthetic_geo(strings=["NOTHING HERE.", "A GOBLIN."]))


def test_refuses_when_two_events_show_the_text():
    with pytest.raises(q7.Refusal, match="need 1"):
        q7.find_text_event(_synthetic_geo(message_events=(3, 4)))


def test_refuses_when_the_event_has_no_hook_cell():
    g = geo.Geo.blank(width=8, height=8)
    g.strg_write(["A GOBLIN.", "SEATED AT A TABLE IS A RAGGED OLD WOMAN."])
    g.set_message(3, [2])
    with pytest.raises(q7.Refusal, match="no hook cell"):
        q7.find_text_event(g.build())


# --------------------------------------------------------------------------
# Synthetic: the guards
# --------------------------------------------------------------------------


def test_live_dos_copy_is_refused(tmp_path):
    live = tmp_path / "data" / "work" / "frua-dos" / "game" / "PORSLICE.DSN"
    with pytest.raises(q7.Refusal, match="live DOS work copy"):
        q7.guard_design(live)


def test_non_backup_folder_is_refused(tmp_path):
    with pytest.raises(q7.Refusal, match="not under a frua-dos backup"):
        q7.guard_design(tmp_path / "data" / "elsewhere" / "PORSLICE.DSN")


def test_backup_folder_is_accepted():
    assert q7.guard_design(REPO / "data" / "work" / "frua-dos-backup-D5e" / "PORSLICE.DSN").name == "PORSLICE.DSN"


def test_output_must_sit_under_data(tmp_path):
    with pytest.raises(q7.Refusal, match="folder named data"):
        q7.guard_out(tmp_path / "out", tmp_path / "install")


def test_output_may_not_overlap_the_install(tmp_path):
    install = tmp_path / "data" / "install"
    install.mkdir(parents=True)
    with pytest.raises(q7.Refusal, match="overlaps the install"):
        q7.guard_out(install / "x", install)


# --------------------------------------------------------------------------
# Real data: stage the variant from the D5e backup and read it back
# --------------------------------------------------------------------------


@NEEDS_INSTALL
@NEEDS_GEO
def test_real_text_136_is_event_8_on_hook_5_3():
    found = q7.find_text_event(BACKUP_GEO.read_bytes())
    assert found["event_0based"] == 8
    assert found["strg_1based"] == 9
    assert found["special_byte_for_event"] == 9
    assert found["hook_cells_col_row"] == [(5, 3)]
    assert found["message_lines"] == [9]


@NEEDS_INSTALL
@NEEDS_GEO
def test_stage_and_read_back_passes(tmp_path):
    out_dir = _out(tmp_path, "t-q7")
    staged = q7.stage(REAL_INSTALL, BACKUP_DESIGN, out_dir)
    assert staged["entry"] == {"row": 3, "col": 5, "facing": q7.PORTRAIT_FACING}
    rb = q7.readback(REAL_INSTALL, staged["variant"], staged["found"])
    failed = [k for k, v in rb["checks"].items() if not v]
    assert rb["ok"], failed
    assert rb["pic_file"] == "PICF1234.TLB"


@NEEDS_INSTALL
@NEEDS_GEO
def test_readback_detects_a_wrong_event_index(tmp_path):
    out_dir = _out(tmp_path, "t-q7")
    staged = q7.stage(REAL_INSTALL, BACKUP_DESIGN, out_dir)
    wrong = dict(staged["found"], event_0based=7)
    rb = q7.readback(REAL_INSTALL, staged["variant"], wrong)
    assert rb["ok"] is False
    assert rb["checks"]["event_lines_unchanged"] is False


@NEEDS_INSTALL
@NEEDS_GEO
def test_backup_design_is_not_written(tmp_path):
    before = BACKUP_GEO.read_bytes()
    q7.stage(REAL_INSTALL, BACKUP_DESIGN, _out(tmp_path, "t-q7"))
    assert BACKUP_GEO.read_bytes() == before
    assert q7.gpk.sha256(before) == BACKUP_GEO_SHA
