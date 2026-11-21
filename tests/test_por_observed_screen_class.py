"""Tests for tools/por_observed_screen_class.py.

Synthetic by default: tiny EGA frames built in code, PNGs written to a temp folder, and tiny run
folders with events.json. The real-data test reads data/work/por-text and the retail install only
when both exist, and skips otherwise. Nothing here launches an emulator or writes outside tmp_path.
"""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
import zlib
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
TOOLS = ROOT / "tools"
sys.path.insert(0, str(TOOLS))

import por_observed_screen_class as sc  # noqa: E402
import por_view_tiles as vt  # noqa: E402

INDEX_TO_RGB = {v: k for k, v in vt.EGA_RGB_TO_INDEX.items()}
REAL_DATA = ROOT / "data" / "work" / "por-text"
REAL_INSTALL = Path("G:/Games/Pool of Radiance/POOLRAD")


# --------------------------------------------------------------------------
# Synthetic frames and PNGs
# --------------------------------------------------------------------------

def blank() -> list[list[int]]:
    return [[0] * 320 for _ in range(200)]


def bar(bg: int, seed: int) -> list[list[int]]:
    """A bottom bar: ink on a background, in a pattern that differs with the seed."""
    f = blank()
    for y in range(192, 200):
        for x in range(320):
            f[y][x] = bg
            if (x * 7 + y * 3 + seed) % 5 == 0:
                f[y][x] = 15
    return f


def refs_from_bars() -> dict[str, bytes]:
    return {
        "AREA": sc.bar_bytes(bar(0, 1))[0],
        "MOVE": sc.bar_bytes(bar(8, 2))[0],
        "CMD": sc.bar_bytes(bar(0, 3))[0],
        "PRESS": sc.bar_bytes(bar(0, 4))[0],
    }


def frame_with_bar(kind: str) -> list[list[int]]:
    seeds = {"AREA": (0, 1), "MOVE": (8, 2), "CMD": (0, 3), "PRESS": (0, 4)}
    bg, seed = seeds[kind]
    f = blank()
    b = bar(bg, seed)
    for y in range(192, 200):
        f[y] = b[y][:]
    return f


def paint(frame, rows, cols, colour):
    for y in rows:
        for x in cols:
            frame[y][x] = colour


def text_in_pane(frame):
    paint(frame, range(140, 144), range(10, 110), 10)


def grey_panes(frame):
    paint(frame, sc.RIGHT_ROWS, sc.RIGHT_COLS, sc.GREY)


def _chunk(tag: bytes, data: bytes) -> bytes:
    return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)


def write_window_png(path: Path, frame, *, break_uniform: bool = False) -> Path:
    """A 656x459 window PNG: the 320x200 frame pixel-doubled at client origin (8, 51)."""
    w, h = 656, 459
    rows = []
    for sy in range(h):
        row = bytearray([0])
        for sx in range(w):
            if 8 <= sx < 648 and 51 <= sy < 451:
                idx = frame[(sy - 51) // 2][(sx - 8) // 2]
            else:
                idx = 0
            row += bytes(INDEX_TO_RGB[idx])
        rows.append(bytes(row))
    raw = bytearray(b"".join(rows))
    if break_uniform:
        # one byte of one 2x2 block changed (row 52, column 9): not pixel-doubled
        pos = 52 * (1 + w * 3) + 1 + 9 * 3
        raw[pos] = 255 - raw[pos]
    data = b"\x89PNG\r\n\x1a\n"
    data += _chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
    data += _chunk(b"IDAT", zlib.compress(bytes(raw)))
    data += _chunk(b"IEND", b"")
    path.write_bytes(data)
    return path


# --------------------------------------------------------------------------
# Bar masks and cues
# --------------------------------------------------------------------------

def test_bar_background_is_the_most_common_colour():
    mask, bg = sc.bar_bytes(bar(8, 2))
    assert bg == 8
    assert len(mask) == 8 * 320
    assert sum(mask) > 0 and sum(mask) < len(mask)


def test_name_bar_exact_match_and_refusal_to_guess():
    refs = refs_from_bars()
    assert sc.name_bar(sc.bar_bytes(bar(8, 2))[0], refs) == ("MOVE", 0)
    # seeds repeat every 5 (the ink pattern is (x*7 + y*3 + seed) % 5), so seed 0 is a fifth bar
    scrambled = sc.bar_bytes(bar(0, 0))[0]
    name, dist = sc.name_bar(scrambled, refs)
    assert name is None and dist > sc.BAR_TOLERANCE


def test_grey_share_and_message_ink_cues():
    f = blank()
    assert sc.grey_share(f) == 0.0
    grey_panes(f)
    # the share is over the right-hand panel and the message pane together
    right = len(sc.RIGHT_ROWS) * len(sc.RIGHT_COLS)
    total = right + len(sc.MSG_ROWS) * len(sc.MSG_COLS)
    assert abs(sc.grey_share(f) - right / total) < 1e-12
    g = blank()
    paint(g, sc.MSG_ROWS, sc.MSG_COLS, sc.GREY)
    assert sc.grey_share(g) > 0.0
    assert sc.message_ink(blank()) == 0.0


def test_border_red_is_not_message_ink():
    f = blank()
    paint(f, sc.MSG_ROWS, sc.MSG_COLS, 4)      # red border colour
    paint(f, sc.MSG_ROWS, sc.MSG_COLS, 12)
    assert sc.message_ink(f) == 0.0
    text_in_pane(f)
    assert sc.message_ink(f) > sc.MESSAGE_INK_CUT


# --------------------------------------------------------------------------
# Classes
# --------------------------------------------------------------------------

def test_classes_on_synthetic_screens():
    refs = refs_from_bars()
    # normal bar, empty pane -> map-view
    assert sc.classify_frame(frame_with_bar("AREA"), refs)["class"] == "map-view"
    # normal bar, text in the pane -> message
    f = frame_with_bar("AREA")
    text_in_pane(f)
    assert sc.classify_frame(f, refs)["class"] == "message"
    # encounter command bar -> menu
    assert sc.classify_frame(frame_with_bar("CMD"), refs)["class"] == "menu"
    # continue prompt -> message
    assert sc.classify_frame(frame_with_bar("PRESS"), refs)["class"] == "message"
    # grey panes and the MOVE bar -> combat, the battlefield reason
    f = frame_with_bar("MOVE")
    grey_panes(f)
    got = sc.classify_frame(f, refs)
    assert (got["class"], got["reason"]) == ("combat", "grey-battlefield-move-bar")
    # grey panes with no known bar -> combat, a different reason
    f = blank()
    grey_panes(f)
    got = sc.classify_frame(f, refs)
    assert (got["class"], got["reason"]) == ("combat", "grey-no-known-bar")
    # a MOVE bar on a black pane is still combat
    got = sc.classify_frame(frame_with_bar("MOVE"), refs)
    assert (got["class"], got["reason"]) == ("combat", "move-bar")
    # an unknown bar on a black pane -> other (seed 0 is not one of the four references)
    f = bar(0, 0)
    got = sc.classify_frame(f, refs)
    assert got["class"] == "other" and got["bar"] == "unknown"


def test_combat_cut_is_between_the_known_gaps():
    # Black panes read 0.0 and the battlefield panes read near 0.86 to 0.95 on the real data.
    assert 0.0 < sc.GREY_CUT < 0.86


# --------------------------------------------------------------------------
# PNG path
# --------------------------------------------------------------------------

def test_png_round_trip_decodes_the_frame(tmp_path):
    f = frame_with_bar("AREA")
    text_in_pane(f)
    p = write_window_png(tmp_path / "shot.png", f)
    assert sc.decode_frame(p) == f


def test_png_that_is_not_pixel_doubled_is_undecodable(tmp_path):
    p = write_window_png(tmp_path / "bad.png", frame_with_bar("AREA"), break_uniform=True)
    assert sc.decode_frame(p) is None


def test_classify_through_png(tmp_path):
    refs = refs_from_bars()
    f = frame_with_bar("MOVE")
    grey_panes(f)
    p = write_window_png(tmp_path / "combat.png", f)
    assert sc.classify_frame(sc.decode_frame(p), refs)["class"] == "combat"


def test_build_refs_refuses_a_missing_reference(tmp_path):
    with pytest.raises(sc.Refusal):
        sc.build_refs(tmp_path)


# --------------------------------------------------------------------------
# Runs: attribution and SHA checks
# --------------------------------------------------------------------------

def _record(index, block, x, y, *, status="ok", reason=None, approach=(1, 2), after=None, after_keys=None,
            baseline=None, note="plane2=5"):
    rec = {"index": index, "block": block, "x": x, "y": y, "facing": 0, "note": note, "status": status,
           "reason": reason, "approach": {"x": approach[0], "y": approach[1], "facing": 0}}
    for key, val in (("baseline", baseline), ("after", after), ("after_keys", after_keys)):
        if val is not None:
            rec[key] = val
    return rec


def _png_entry(run: Path, rel: str, png_bytes: bytes) -> dict:
    (run / rel).parent.mkdir(parents=True, exist_ok=True)
    (run / rel).write_bytes(png_bytes)
    entry = {"file": rel, "bytes": len(png_bytes), "sha256": hashlib.sha256(png_bytes).hexdigest()}
    return {"png": entry}


def _make_run(tmp: Path, records: list, extra_files=()) -> Path:
    run = tmp / "ev-test"
    (run / "shots").mkdir(parents=True, exist_ok=True)
    for rel in extra_files:
        (run / rel).write_bytes(b"\x89PNG-placeholder")
    doc = {"schema": "openua.por-event-probe", "install": "install-folder", "records": records}
    (run / "events.json").write_text(json.dumps(doc), encoding="utf-8")
    return run


def test_abnormal_first_record_finds_the_first_abnormal_one():
    recs = [
        _record(1, "GEO2.DAX/20", 1, 0),
        _record(2, "GEO2.DAX/20", 2, 0, status="failed", reason="abnormal-stuck"),
        _record(3, "GEO2.DAX/20", 3, 0, status="failed", reason="abnormal-stuck"),
    ]
    assert sc.abnormal_first_record(recs) == 2
    assert sc.abnormal_first_record([_record(1, "GEO2.DAX/20", 1, 0)]) is None


def test_run_shots_before_uses_the_approach_cell(tmp_path):
    png = b"\x89PNG-b"
    before = _png_entry(tmp_path / "ev-test", "shots/cell001-before.png", png)
    after = _png_entry(tmp_path / "ev-test", "shots/cell001-after.png", b"\x89PNG-a")
    rec = _record(1, "GEO2.DAX/20", 11, 0, baseline=before, after=after, approach=(11, 1))
    run = _make_run(tmp_path, [rec])
    shots = sc.run_shots(run)
    by_kind = {s["kind"]: s for s in shots}
    assert by_kind["before"]["x"] == 11 and by_kind["before"]["y"] == 1
    assert by_kind["after"]["x"] == 11 and by_kind["after"]["y"] == 0
    assert by_kind["before"]["attributed"] is False


def test_run_shots_refuses_a_changed_shot(tmp_path):
    from por_ceiling_walked import Refusal as WalkRefusal
    run = tmp_path / "ev-test"
    entry = _png_entry(run, "shots/cell001-after.png", b"\x89PNG-original")
    entry["png"]["sha256"] = "0" * 64
    _make_run(tmp_path, [_record(1, "GEO2.DAX/20", 1, 0, after=entry)])
    with pytest.raises(WalkRefusal):
        sc.run_shots(run)


# T9.10: the abnormal-NN files are attributed by tools/por_abnormal_shot_owner.py, not by the
# first abnormal record. The old pin (abnormal files of a run go to the first abnormal record) is
# retired. Here record 2 is abnormal but ran no chain, so no chain claims the number and the
# file is unattributed.

def test_abnormal_files_with_no_chain_are_unattributed(tmp_path):
    rec1 = _record(1, "GEO2.DAX/20", 1, 0)
    rec2 = _record(2, "GEO2.DAX/20", 2, 0, status="failed", reason="abnormal-stuck")
    run = _make_run(tmp_path, [rec1, rec2], extra_files=("shots/abnormal-01.png",
                                                         "shots/abnormal-01-after-e3.png"))
    shots = sc.run_shots(run)
    kinds = {(s["file"], s["kind"]): s for s in shots}
    before = kinds[("shots/abnormal-01.png", "abnormal-before")]
    after = kinds[("shots/abnormal-01-after-e3.png", "abnormal-after")]
    assert before["index"] is None and before["x"] is None and before["attributed"] is False
    assert after["index"] is None and after["attributed"] is False
    assert before["first_abnormal_record"] == 2          # the old rule's answer, kept for comparison
    assert before["attribution_method"] == "no-chain-claims-this-number"


# --------------------------------------------------------------------------
# T9.10: owner of the abnormal-NN files (failed chains overwrite the names)
# --------------------------------------------------------------------------

def _chain_record(tmp: Path, index: int, x: int, y: int, start_bytes: bytes, n: int, presses: list,
                  start_mtime: int) -> dict:
    """A failed recovery chain whose AFTER shot is abnormal: the chain starts on cellNNN-after.png."""
    name = "shots/cell%03d-after.png" % index
    entry = _png_entry(tmp / "ev-test", name, start_bytes)
    after = dict(entry, abnormal=True)
    rec = _record(index, "GEO2.DAX/20", x, y, status="failed", reason="abnormal-stuck", after=after)
    rec["recovery"] = {"n": n, "ok": False, "presses": presses, "detail": "synthetic", "after_pngs": [],
                       "png": None}
    os.utime(tmp / "ev-test" / name, ns=(start_mtime, start_mtime))
    return rec


def _write_names(run: Path, rel: str, data: bytes, mtime: int) -> None:
    (run / rel).write_bytes(data)
    os.utime(run / rel, ns=(mtime, mtime))


def test_failed_chains_overwrite_names_and_the_owner_is_the_last_failed_record(tmp_path):
    # Records 1 and 2 both fail with n = 1, so both write abnormal-01*. Record 2 runs last and its
    # chain overwrites the names; its start shot has the bytes of the head file.
    T1, T2 = 1_000_000_000_000, 2_000_000_000_000
    rec1 = _chain_record(tmp_path, 1, 1, 0, b"\x89PNG-start-one", 1, ["e1"], T1)
    rec2 = _chain_record(tmp_path, 2, 2, 0, b"\x89PNG-start-two", 1, ["e1"], T2)
    run = _make_run(tmp_path, [rec1, rec2])
    _write_names(run, "shots/abnormal-01.png", b"\x89PNG-start-two", T2 + 500)
    _write_names(run, "shots/abnormal-01-after-e1.png", b"\x89PNG-key-try", T2 + 600)
    shots = sc.run_shots(run)
    kinds = {(s["file"], s["kind"]): s for s in shots}
    head = kinds[("shots/abnormal-01.png", "abnormal-before")]
    key = kinds[("shots/abnormal-01-after-e1.png", "abnormal-after")]
    assert head["index"] == 2 and head["x"] == 2 and head["attributed"] is True
    assert head["attribution_method"] == "byte-identical-start"
    assert key["index"] == 2 and key["attributed"] is True
    assert head["first_abnormal_record"] == 1            # the T9.8 answer, now shown as not the owner
    assert head["first_x"] == 1 and head["first_y"] == 0


def test_head_bytes_of_the_earlier_chain_still_give_that_chain(tmp_path):
    # The earlier chain's start has the head bytes and the later chain's start differs: the
    # head file belongs to the earlier record, even though a later chain also ran.
    T1, T2 = 1_000_000_000_000, 2_000_000_000_000
    rec1 = _chain_record(tmp_path, 1, 1, 0, b"\x89PNG-start-one", 1, [], T1)
    rec2 = _chain_record(tmp_path, 2, 2, 0, b"\x89PNG-start-two", 1, [], T2)
    run = _make_run(tmp_path, [rec1, rec2])
    _write_names(run, "shots/abnormal-01.png", b"\x89PNG-start-one", T2 + 500)
    shots = sc.run_shots(run)
    head = next(s for s in shots if s["file"] == "shots/abnormal-01.png")
    assert head["index"] == 1 and head["attributed"] is True


def test_undecidable_owner_is_unattributed_and_listed_apart(tmp_path):
    # Records 1 and 2 start on identical bytes at the same mtime: byte identity cannot separate
    # them and the mtime order ties, so the owner is undecidable. The frame must not get a value.
    T = 1_000_000_000_000
    rec1 = _chain_record(tmp_path, 1, 1, 0, b"\x89PNG-same", 1, [], T)
    rec2 = _chain_record(tmp_path, 2, 2, 0, b"\x89PNG-same", 1, [], T)
    run = _make_run(tmp_path, [rec1, rec2])
    _write_names(run, "shots/abnormal-01.png", b"\x89PNG-same", T + 500)
    shots = sc.run_shots(run)
    head = next(s for s in shots if s["file"] == "shots/abnormal-01.png")
    assert head["index"] is None and head["x"] is None and head["attributed"] is False
    assert head["attribution_method"] == "tied-start-times"
    summary = sc.attribution_summary([{"run": "ev-test", "file": head["file"], "kind": head["kind"],
                                        "method": head["attribution_method"],
                                        "first_abnormal_record": head["first_abnormal_record"],
                                        "owner_record": None, "attributed": False, "changed": True,
                                        "value_first": 5, "value_owner": None, "value_changed": True,
                                        "class": "message", "reason": "press-prompt"}], ["ev-test"])
    assert summary["unattributed"] == 1 and summary["attributed"] == 0
    assert [e["file"] for e in summary["unattributed_files"]] == ["shots/abnormal-01.png"]
    assert summary["runs"]["ev-test"]["unattributed"] == 1 and summary["runs_changed"] == ["ev-test"]


def test_undecidable_owner_rows_are_left_out_of_the_value_counts():
    # An unattributed frame has value None and must not reach any per-value count.
    rows = [_row(9, "after", "map-view"),
            dict(_row(None, "abnormal-after", "combat", index=None), block=None, x=None, y=None,
                 attributed=False)]
    agg = sc.aggregate(rows, {})
    assert [t["value"] for t in agg["values"]] == [9]
    assert agg["unattributed_shots"] == 1 and agg["flagged_values"] == []


def test_head_of_a_baseline_chain_uses_the_approach_cell(tmp_path):
    # A chain that started on the BEFORE shot shows the party at the approach cell (as the named
    # BEFORE shot does), so the head file takes the approach cell, not the target.
    T = 1_000_000_000_000
    name = "shots/cell001-before.png"
    entry = _png_entry(tmp_path / "ev-test", name, b"\x89PNG-before")
    rec = _record(1, "GEO2.DAX/20", 11, 0, status="failed", reason="abnormal-stuck", approach=(11, 1),
                  baseline=dict(entry, abnormal=True))
    rec["recovery"] = {"n": 1, "ok": False, "presses": [], "detail": "synthetic", "after_pngs": [],
                       "png": None}
    os.utime(tmp_path / "ev-test" / name, ns=(T, T))
    run = _make_run(tmp_path, [rec])
    _write_names(run, "shots/abnormal-01.png", b"\x89PNG-before", T + 500)
    head = next(s for s in sc.run_shots(run) if s["file"] == "shots/abnormal-01.png")
    assert head["index"] == 1 and head["x"] == 11 and head["y"] == 1 and head["attributed"] is True


# --------------------------------------------------------------------------
# Aggregation, validation, outputs
# --------------------------------------------------------------------------

def _row(value, kind, cls, index=1, run="ev-a", block="GEO2.DAX/20", reason="x"):
    return {"run": run, "file": "shots/x.png", "kind": kind, "index": index, "block": block, "x": 1, "y": 0,
            "attributed": False, "value": value, "note_value": None, "class": cls, "reason": reason,
            "bar": "AREA", "bar_distance": 0, "bar_bg": 0, "grey_share": 0.0, "message_ink": 0.0}


def test_aggregate_flags_only_after_screens():
    rows = [
        _row(7, "before", "combat"),          # BEFORE alone does not flag
        _row(7, "after", "message"),
        _row(8, "after", "menu", reason="encounter-command-bar"),
        _row(8, "after-keys", "combat", index=2),
        _row(9, "abnormal-after", "combat", run="ev-b"),
        _row(9, "after", "map-view"),
    ]
    agg = sc.aggregate(rows, {8: "A STRING"})
    assert agg["flagged_values"] == [8, 9]
    t8 = next(t for t in agg["values"] if t["value"] == 8)
    assert t8["string"] == "A STRING" and t8["after_menu"] == 1 and t8["after_combat"] == 1
    assert {e["index"] for e in t8["flagged_episodes"]} == {1, 2}
    t7 = next(t for t in agg["values"] if t["value"] == 7)
    assert t7["flag"] is False and t7["classes"]["combat"] == 1


def test_cue_agreement_counts_grey_and_move():
    base = _row(1, "after", "combat")
    rows = [dict(base, grey_share=0.9, bar="MOVE"), dict(base, grey_share=0.9, bar="unknown"),
            dict(base, grey_share=0.0, bar="MOVE"), dict(base, grey_share=0.0, bar="AREA", **{"class": "map-view"})]
    got = sc.cue_agreement(rows)
    assert got == {"grey_and_move": 1, "grey_only": 1, "move_only": 1, "neither": 1}


def test_validation_splits_reference_shots_from_independent_ones():
    known = [
        {"run": "ev-t228p", "file": "shots/abnormal-01-after-e3.png", "expect": "combat", "class": "combat"},
        {"run": "ev-reload1", "file": "shots/cell030-after.png", "expect": "message", "class": "message"},
        {"run": "ev-reload1", "file": "shots/cell030-after.png", "expect": "menu", "class": "message"},
    ]
    v = sc.validation(known, {"grey_and_move": 0, "grey_only": 0, "move_only": 0, "neither": 0})
    assert v["n"] == 3 and v["correct"] == 2
    assert v["independent_n"] == 2 and v["independent_correct"] == 1
    assert v["wrong"] == [{"run": "ev-reload1", "file": "shots/cell030-after.png", "expect": "menu", "got": "message"}]


def test_check_out_refuses_bad_places(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    data = tmp_path / "data" / "work" / "por-text"
    with pytest.raises(sc.Refusal):
        sc.check_out(tmp_path / "elsewhere", data, install)          # no data ancestor
    with pytest.raises(sc.Refusal):
        sc.check_out(install / "data" / "x", data, install)           # inside the install
    with pytest.raises(sc.Refusal):
        sc.check_out(data / "ev-reload1" / "data", data, install)     # inside a run folder
    sc.check_out(tmp_path / "data" / "out", data, install)            # allowed


def test_load_strings_reads_only_the_block(tmp_path):
    p = tmp_path / "table.json"
    p.write_text(json.dumps({"blocks": {"GEO2.DAX/20": {"values": [
        {"value": 129, "strings": [{"text": "ORCS", "generic_prompt": False},
                                   {"text": "(WHAT DO YOU DO?)", "generic_prompt": True}]},
        {"value": 149, "strings": []}]}}}), encoding="utf-8")
    assert sc.load_strings(p) == {129: "ORCS"}
    assert sc.load_strings(tmp_path / "missing.json") == {}


def test_note_plane2_and_from_root():
    assert sc.note_plane2("GEO2 cell, plane2=131 hypothesis") == 131
    assert sc.note_plane2("no value here") is None
    assert sc._from_root("data/x").is_absolute()
    assert sc._from_root(str(ROOT / "data" / "x")) == ROOT / "data" / "x"


def test_render_md_has_no_absolute_paths_and_keeps_limits():
    rows = [_row(8, "after", "menu", reason="encounter-command-bar")]
    agg = sc.aggregate(rows, {8: "S"})
    validation = sc.validation([], {"grey_and_move": 0, "grey_only": 0, "move_only": 0, "neither": 0})
    doc = {"values": agg["values"], "flagged_values": agg["flagged_values"],
           "unattributed_shots": 0, "validation": validation, "references": [],
           # T9.10: render_md reads the attribution section (empty here: no abnormal files).
           "attribution": sc.attribution_summary([], [])}
    text = sc.render_md(doc)
    assert "WHAT DO YOU DO" in text and "## Limits" in text and "playable: false" in text
    assert str(ROOT) not in text and "C:\\" not in text and "G:/" not in text


def test_main_refuses_an_output_outside_data(tmp_path):
    install = tmp_path / "install"
    install.mkdir()
    rc = sc.main(["--install", str(install), "--data", str(tmp_path), "--out", str(tmp_path / "out")])
    assert rc == 2


def test_missing_run_folder_is_refused(tmp_path):
    with pytest.raises(sc.Refusal):
        sc.build(tmp_path, tmp_path / "data", ["ev-nope"], {})


# --------------------------------------------------------------------------
# Real data (skips when the run folders or the install are absent)
# --------------------------------------------------------------------------

def _real_ready() -> bool:
    need = ["ev-reload1", "ev-reload2", "ev-geo2-9", "ev-oos-ceiling", "ev-t227b", "ev-t228p", "ev-t228q"]
    return REAL_INSTALL.is_dir() and all((REAL_DATA / r / "events.json").is_file() for r in need)


@pytest.mark.skipif(not _real_ready(), reason="run folders in data/work/por-text or the retail install are absent")
def test_real_data_flags_only_128_and_129(tmp_path):
    out = tmp_path / "data" / "out"
    rc = sc.main(["--install", str(REAL_INSTALL), "--data", str(REAL_DATA), "--out", str(out)])
    assert rc == 0
    doc = json.loads((out / sc.JSON_NAME).read_text(encoding="utf-8"))
    assert doc["playable"] is False
    assert doc["flagged_values"] == [128, 129]
    assert doc["validation"]["correct"] == doc["validation"]["n"]
    assert doc["unattributed_shots"] == 0
    text = (out / sc.JSON_NAME).read_text(encoding="utf-8") + (out / sc.MD_NAME).read_text(encoding="utf-8")
    assert str(ROOT) not in text and "C:\\" not in text and "G:/" not in text and "G:\\" not in text
