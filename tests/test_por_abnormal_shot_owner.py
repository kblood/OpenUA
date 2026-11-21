"""Checks for tools/por_abnormal_shot_owner.py (T9.9). Synthetic run folders first: real PNG files
(pixel-doubled EGA frames), events.json records and mtimes set with os.utime. The real-data tests read
data/work/por-text read only and skip when the run folders or the reference shots are absent."""
from __future__ import annotations

import hashlib
import json
import os
import struct
import sys
import zlib
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parent.parent
TOOLS = REPO / "tools"
sys.path.insert(0, str(TOOLS))

import por_abnormal_shot_owner as M  # noqa: E402
import por_observed_screen_class as pocs  # noqa: E402

REAL = REPO / "data" / "work" / "por-text"
EGA = [(0, 0, 0), (0, 0, 170), (0, 170, 0), (0, 170, 170), (170, 0, 0), (170, 0, 170), (170, 85, 0),
       (170, 170, 170), (85, 85, 85), (85, 85, 255), (85, 255, 85), (85, 255, 255), (255, 85, 85),
       (255, 85, 255), (255, 255, 85), (255, 255, 255)]
REFS = {"AREA": bytes(8 * 320)}      # one reference bar: a uniform bar gives distance 0 (not a test verdict)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _frame(fill=0, marks=()):
    f = [[fill] * 320 for _ in range(200)]
    for x, y, v in marks:
        f[y][x] = v
    return f


def _png_bytes(frame):
    """A 648 x 451 RGB PNG: the 320x200 frame pixel-doubled at the client origin (8, 51)."""
    width, height = 8 + 2 * 320, 51 + 2 * 200
    black = bytes(3 * width)
    lines = {}
    for y in range(200):
        line = bytearray(3 * width)
        for x in range(320):
            r, g, b = EGA[frame[y][x]]
            for dx in (0, 1):
                px = 8 + 2 * x + dx
                line[3 * px:3 * px + 3] = bytes((r, g, b))
        lines[y] = bytes(line)
    raw = bytearray()
    for sy in range(height):
        raw.append(0)
        if 51 <= sy < 51 + 400:
            y = (sy - 51) // 2
            raw += lines[y]
        else:
            raw += black
    def chunk(tag, data):
        return struct.pack(">I", len(data)) + tag + data + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", zlib.compress(bytes(raw), 6))
            + chunk(b"IEND", b""))


def _sha(data):
    return hashlib.sha256(data).hexdigest()


def _write_shot(run, rel, frame, mtime_s):
    """Write one shot with its mtime in whole seconds (Windows rounds finer times, so the tests use seconds)."""
    path = run / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    data = _png_bytes(frame)
    path.write_bytes(data)
    ns = int(mtime_s) * 10 ** 9
    os.utime(path, ns=(ns, ns))
    return {"file": rel, "bytes": len(data), "sha256": _sha(data)}


def _rec(index, x, y, *, after=None, baseline=None, after_keys=None, recovery=None, status="ok",
         reason=None, note="plane2=143"):
    return {"index": index, "block": "GEO2.DAX/20", "x": x, "y": y, "facing": 0, "note": note,
            "status": status, "reason": reason, "baseline": baseline, "after": after,
            "after_keys": after_keys, "recovery": recovery}


def _chain(n, presses, *, ok=False, png=None, after_pngs=None, detail="stuck"):
    d = {"n": n, "ok": ok, "presses": presses}
    if ok:
        d.update(png=png, after_pngs=after_pngs or [], events=[], pos_after={"x": 0, "y": 0, "facing": 0})
    else:
        d["detail"] = detail
    return d


def _run(root, name, records):
    run = root / name
    (run / "shots").mkdir(parents=True, exist_ok=True)
    (run / "events.json").write_text(json.dumps({"records": records}), encoding="utf-8")
    return run


@pytest.fixture
def root(tmp_path):
    r = tmp_path / "data" / "runs"
    r.mkdir(parents=True)
    return r


def _analyse(root, name):
    return M.analyse_run(root, name, REFS)


def _group(run, nn):
    return next(g for g in run["groups"] if g["nn"] == nn)


P = _frame(0, [(10, 10, 15)])      # picture-like frame
Q = _frame(0, [(20, 20, 14)])      # the award-like frame (shared start of record 3)
R = _frame(0, [(30, 30, 9)])       # a key-try frame
S = _frame(0, [(40, 40, 12)])      # an unrelated frame


# ---------------------------------------------------------------------------
# the probe's start-shot rule
# ---------------------------------------------------------------------------

def test_chain_start_prefers_after_keys_then_after_then_baseline():
    ak = {"abnormal": True, "png": {"file": "shots/cell001-after-keys.png", "sha256": "a"}}
    aft = {"abnormal": True, "png": {"file": "shots/cell001-after.png", "sha256": "b"}}
    base = {"abnormal": True, "png": {"file": "shots/cell001-before.png", "sha256": "c"}}
    assert M.chain_start(_rec(1, 0, 0, after_keys=ak, after=aft))["source"] == "after-keys"
    assert M.chain_start(_rec(1, 0, 0, after=aft))["source"] == "after"
    assert M.chain_start(_rec(1, 0, 0, baseline=base))["source"] == "baseline"


def test_chain_start_none_when_keys_left_a_normal_screen():
    aft = {"abnormal": True, "png": {"file": "shots/cell001-after.png", "sha256": "b"}}
    keys = {"abnormal": False, "png": {"file": "shots/cell001-after-keys.png", "sha256": "k"}}
    assert M.chain_start(_rec(1, 0, 0, after=aft, after_keys=keys)) is None


def test_normal_record_has_no_episode(root):
    run = _run(root, "ev-ok", [_rec(1, 0, 0, after={"abnormal": False, "png": None})])
    _write_shot(run, "shots/cell001-after.png", P, 1_000)
    out = _analyse(root, "ev-ok")
    assert out["episodes"] == [] and out["files"] == []


# ---------------------------------------------------------------------------
# ownership: byte identity and mtime order
# ---------------------------------------------------------------------------

def _two_stuck_records(root, head_ns=3_001, label_ns=(3_500, 3_600)):
    """Record 1 (cell 3,10) and record 3 (cell 0,0) both fail as abnormal-stuck with number 1, the way
    the probe names them. Record 3 starts later and its head file has record 3's start bytes."""
    run = root / "ev-stuck"
    run.mkdir(parents=True)
    a1 = _write_shot(run, "shots/cell001-after.png", P, 1_000)
    a3 = _write_shot(run, "shots/cell003-after.png", Q, 3_000)
    _write_shot(run, "shots/abnormal-01.png", Q, head_ns)
    _write_shot(run, "shots/abnormal-01-after-f1.png", R, label_ns[0])
    _write_shot(run, "shots/abnormal-01-after-e1.png", R, label_ns[1])
    recs = [
        _rec(1, 3, 10, after={"abnormal": True, "png": a1}, status="failed", reason="abnormal-stuck",
             note="plane2=143", recovery=_chain(1, ["f1", "e1"])),
        _rec(2, 3, 11, after={"abnormal": False, "png": None}),
        _rec(3, 0, 0, after={"abnormal": True, "png": a3}, status="failed", reason="abnormal-stuck",
             note="plane2=140", recovery=_chain(1, ["f1", "e1"])),
    ]
    (run / "events.json").write_text(json.dumps({"records": recs}), encoding="utf-8")
    return run


def test_byte_identical_head_goes_to_the_record_whose_start_it_repeats(root):
    _two_stuck_records(root)
    out = _analyse(root, "ev-stuck")
    g = _group(out, 1)
    assert g["head_owner"] == 3
    assert g["head_method"] == "byte-identical-start"
    assert g["head_candidates"] == [1, 3]
    assert g["label_owners"] == {"e1": 3, "f1": 3}


def test_overwritten_episode_shows_its_start_but_not_the_key_frames(root):
    _two_stuck_records(root)
    out = _analyse(root, "ev-stuck")
    ep1 = next(e for e in out["episodes"] if e["record"] == 1)
    ep3 = next(e for e in out["episodes"] if e["record"] == 3)
    assert ep1["key_frames_overwritten_by_other_records"] == [3]
    assert ep3["key_frames_overwritten_by_other_records"] == []
    assert ep1["frames"][0]["label"] == "before-keys" and ep1["frames"][0]["shown_for_this_episode"]
    keys1 = [f for f in ep1["frames"] if f["label"] != "before-keys"]
    assert keys1 and all(f["owner_record"] == 3 and not f["shown_for_this_episode"] for f in keys1)
    keys3 = [f for f in ep3["frames"] if f["label"] != "before-keys"]
    # In this fixture the key-try frame (R) is a different picture from the start (Q): not the same frame.
    assert keys3 and all(f["shown_for_this_episode"] and f["same_frame_as_start"] is False for f in keys3)


def test_classifier_attribution_is_compared_with_the_owner(root):
    _two_stuck_records(root)
    out = _analyse(root, "ev-stuck")
    assert out["classifier_first_abnormal_record"] == 1
    assert out["files_by_owner"] == {"record-3": 3}
    assert sorted(out["files_disagreeing_with_classifier_attribution"]) == [
        "shots/abnormal-01-after-e1.png", "shots/abnormal-01-after-f1.png", "shots/abnormal-01.png"]


def test_identical_start_bytes_are_decided_by_mtime_and_reported_as_such(root):
    run = root / "ev-shared"
    run.mkdir(parents=True)
    a1 = _write_shot(run, "shots/cell001-after.png", Q, 1_000)
    a3 = _write_shot(run, "shots/cell003-after.png", Q, 3_000)
    _write_shot(run, "shots/abnormal-01.png", Q, 3_001)
    recs = [
        _rec(1, 3, 10, after={"abnormal": True, "png": a1}, status="failed", reason="abnormal-stuck",
             recovery=_chain(1, ["f1"])),
        _rec(3, 0, 0, after={"abnormal": True, "png": a3}, status="failed", reason="abnormal-stuck",
             recovery=_chain(1, ["f1"])),
    ]
    (run / "events.json").write_text(json.dumps({"records": recs}), encoding="utf-8")
    g = _group(_analyse(root, "ev-shared"), 1)
    assert g["head_owner"] == 3
    assert g["head_method"] == "identical-start-bytes-shared: mtime order decides"


def test_identical_start_bytes_follow_the_mtime_when_the_head_was_written_between_starts(root):
    run = root / "ev-between"
    run.mkdir(parents=True)
    a1 = _write_shot(run, "shots/cell001-after.png", Q, 1_000)
    a3 = _write_shot(run, "shots/cell003-after.png", Q, 3_000)
    _write_shot(run, "shots/abnormal-01.png", Q, 2_000)       # written after record 1, before record 3
    recs = [
        _rec(1, 3, 10, after={"abnormal": True, "png": a1}, status="failed", reason="abnormal-stuck",
             recovery=_chain(1, ["f1"])),
        _rec(3, 0, 0, after={"abnormal": True, "png": a3}, status="failed", reason="abnormal-stuck",
             recovery=_chain(1, ["f1"])),
    ]
    (run / "events.json").write_text(json.dumps({"records": recs}), encoding="utf-8")
    assert _group(_analyse(root, "ev-between"), 1)["head_owner"] == 1


def test_head_with_no_byte_match_is_owned_by_mtime_and_marked_unconfirmed(root):
    run = root / "ev-nomatch"
    run.mkdir(parents=True)
    a1 = _write_shot(run, "shots/cell001-after.png", P, 1_000)
    _write_shot(run, "shots/abnormal-01.png", S, 2_000)
    recs = [_rec(1, 3, 10, after={"abnormal": True, "png": a1}, status="failed", reason="abnormal-stuck",
                 recovery=_chain(1, ["f1"]))]
    (run / "events.json").write_text(json.dumps({"records": recs}), encoding="utf-8")
    g = _group(_analyse(root, "ev-nomatch"), 1)
    assert g["head_owner"] == 1
    assert "unconfirmed" in g["head_method"]


def test_number_is_not_the_record_index_when_a_chain_succeeded_first(root):
    run = root / "ev-counter"
    run.mkdir(parents=True)
    a1 = _write_shot(run, "shots/cell001-after.png", P, 1_000)
    head1 = _write_shot(run, "shots/abnormal-01.png", P, 1_001)
    f1 = _write_shot(run, "shots/abnormal-01-after-f1.png", R, 1_500)
    a3 = _write_shot(run, "shots/cell003-after.png", Q, 3_000)
    _write_shot(run, "shots/abnormal-02.png", Q, 3_001)
    _write_shot(run, "shots/abnormal-02-after-f1.png", S, 3_500)
    recs = [
        _rec(1, 3, 10, after={"abnormal": True, "png": a1}, status="abnormal-recovered",
             recovery=_chain(1, ["f1"], ok=True, png=head1, after_pngs=[f1])),
        _rec(3, 0, 0, after={"abnormal": True, "png": a3}, status="failed", reason="abnormal-stuck",
             recovery=_chain(2, ["f1"])),
    ]
    (run / "events.json").write_text(json.dumps({"records": recs}), encoding="utf-8")
    out = _analyse(root, "ev-counter")
    assert out["n_equals_record_index_for_every_chain"] is False
    assert _group(out, 1)["head_owner"] == 1
    assert _group(out, 2)["head_owner"] == 3
    ok_label = next(f for f in out["files"] if f["file"] == "shots/abnormal-01-after-f1.png")
    assert "recorded-digest-match" in ok_label["method"]


def test_cleared_by_after_keys_has_no_episode_files_or_start(root):
    run = root / "ev-keys"
    run.mkdir(parents=True)
    a1 = _write_shot(run, "shots/cell001-after.png", P, 1_000)
    keys = {"abnormal": False, "png": {"file": "shots/cell001-after-keys.png", "sha256": "k"}}
    recs = [_rec(1, 3, 10, after={"abnormal": True, "png": a1}, after_keys=keys, status="abnormal-recovered",
                 recovery={"ok": True, "by": "after-keys", "presses": []})]
    (run / "events.json").write_text(json.dumps({"records": recs}), encoding="utf-8")
    out = _analyse(root, "ev-keys")
    assert out["episodes"][0]["outcome"] == "cleared-by-after-keys"
    assert out["episodes"][0]["start"] is None and out["episodes"][0]["frames"] == []


def test_frames_are_classified_with_a_description(root):
    _two_stuck_records(root)
    out = _analyse(root, "ev-stuck")
    row = next(f for f in out["episodes"][1]["frames"] if f["label"] == "before-keys")
    assert row["classifier"] in pocs.CLASSES
    assert row["description"].startswith(row["classifier"])
    assert isinstance(row["red_top_px"], int)


def test_timeline_orders_cell_shots_and_abnormal_files_by_mtime(root):
    _two_stuck_records(root)
    tl = _analyse(root, "ev-stuck")["timeline"]
    names = [t["name"] for t in tl]
    assert names.index("shots/cell001-after.png") < names.index("shots/cell003-after.png") < names.index(
        "shots/abnormal-01.png")
    assert [t["mtime_ns"] for t in tl] == sorted(t["mtime_ns"] for t in tl)


def test_no_absolute_path_in_the_output(root, tmp_path):
    _two_stuck_records(root)
    doc = {"runs": [_analyse(root, "ev-stuck")]}
    text = json.dumps(doc) + M.render_md(dict(doc, question="q", runs=doc["runs"]))
    assert str(tmp_path) not in text
    assert str(REPO) not in text


# ---------------------------------------------------------------------------
# refusals and the command line
# ---------------------------------------------------------------------------

def test_missing_events_json_is_refused(root):
    (root / "ev-empty" / "shots").mkdir(parents=True)
    with pytest.raises(M.Refusal):
        M.read_events(root / "ev-empty")


def test_events_without_records_is_refused(root):
    run = root / "ev-bad"
    run.mkdir(parents=True)
    (run / "events.json").write_text(json.dumps({"records": []}), encoding="utf-8")
    with pytest.raises(M.Refusal):
        M.read_events(run)


def test_out_must_sit_under_data(root, tmp_path):
    with pytest.raises(M.Refusal):
        M.check_out(tmp_path / "out", root)


def test_out_must_not_sit_inside_the_runs_folder(root):
    with pytest.raises(M.Refusal):
        M.check_out(root / "out", root)


def _reference_shots(root):
    """The four bar-reference shots the classifier reads (synthetic copies, same relative paths)."""
    for run, rel in (("ev-reload2", "shots/cell001-after.png"), ("ev-t228p", "shots/abnormal-01-after-e3.png"),
                     ("ev-t227b", "shots/cell004-after.png"), ("ev-reload1", "shots/abnormal-01.png")):
        _write_shot(root / run, rel, P, 1_000)


def test_cli_end_to_end_on_synthetic_tree(root, tmp_path):
    _reference_shots(root)
    _two_stuck_records(root)
    out = tmp_path / "data" / "out"
    code = M.main(["--runs-root", str(root), "--run", "ev-stuck", "--out", str(out)])
    assert code == 0
    doc = json.loads((out / M.JSON_NAME).read_text(encoding="utf-8"))
    assert doc["playable"] is False and doc["status"] == "HYPOTHESIS"
    assert (out / M.MD_NAME).is_file()
    assert str(tmp_path) not in (out / M.JSON_NAME).read_text(encoding="utf-8")


def test_cli_refuses_with_exit_2(root, tmp_path):
    _reference_shots(root)
    assert M.main(["--runs-root", str(root), "--run", "ev-missing", "--out", str(tmp_path / "data" / "o")]) == 2


# ---------------------------------------------------------------------------
# real data (read only; skipped when the run folders or the reference shots are absent)
# ---------------------------------------------------------------------------

REAL_NEEDED = ["ev-t97", "ev-t228q", "ev-t227", "ev-reload1", "ev-reload2", "ev-t228p", "ev-t227b"]


def _real_or_skip():
    missing = [n for n in REAL_NEEDED if not (REAL / n / "events.json").is_file()]
    if missing:
        pytest.skip("real run folders absent: " + ", ".join(missing))


def test_real_ev_t97_abnormal_01_belongs_to_record_3():
    _real_or_skip()
    refs, _ = pocs.build_refs(REAL)
    out = M.analyse_run(REAL, "ev-t97", refs)
    g = _group(out, 1)
    assert g["head_owner"] == 3
    assert g["head_method"] == "byte-identical-start"
    assert g["head_candidates"] == [1, 3]
    ep3 = next(e for e in out["episodes"] if e["record"] == 3)
    ep1 = next(e for e in out["episodes"] if e["record"] == 1)
    assert ep3["start"]["file"] == "shots/cell003-after.png" and ep3["start"]["sha256"].startswith("1f8f5428")
    assert ep1["key_frames_overwritten_by_other_records"] == [3]
    assert all(f["same_frame_as_start"] for f in ep3["frames"] if f["label"] != "before-keys")


def test_real_ev_t228q_identical_start_bytes_decided_by_mtime():
    _real_or_skip()
    refs, _ = pocs.build_refs(REAL)
    out = M.analyse_run(REAL, "ev-t228q", refs)
    g = _group(out, 1)
    assert g["head_owner"] == 3
    assert g["head_method"].startswith("identical-start-bytes-shared")
    assert g["head_candidates"] == [1, 2, 3]


def test_real_ev_t227_has_no_abnormal_files():
    _real_or_skip()
    refs, _ = pocs.build_refs(REAL)
    out = M.analyse_run(REAL, "ev-t227", refs)
    assert out["files"] == [] and out["episodes"] == []
