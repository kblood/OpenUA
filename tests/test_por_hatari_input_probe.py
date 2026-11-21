"""Tests for tools/por_hatari_input_probe.py — Hatari key-input plan generator.

All fixtures are synthetic and written into pytest's tmp_path; DATA_ROOT is
redirected there so nothing lands in the repo's data/ folder. No emulator is
started, no FIFO is opened, and subprocess / os.system are replaced with
guards that fail the test if called. The one test that reads a real Hatari
binary is skipped unless a local extraction exists, and it only reads bytes.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools"))
import por_hatari_input_probe as probe  # noqa: E402


@pytest.fixture
def data_root(tmp_path, monkeypatch):
    root = tmp_path / "data"
    root.mkdir()
    monkeypatch.setattr(probe, "DATA_ROOT", root.resolve())
    return root.resolve()


@pytest.fixture
def no_processes(monkeypatch):
    def boom(*a, **k):
        raise AssertionError("the probe tool must not spawn processes")
    monkeypatch.setattr(subprocess, "Popen", boom)
    monkeypatch.setattr(subprocess, "run", boom)
    monkeypatch.setattr(subprocess, "call", boom)
    monkeypatch.setattr(subprocess, "check_output", boom)
    monkeypatch.setattr(os, "system", boom)


def write_spec(tmp_path, obj, name="spec.json"):
    p = tmp_path / name
    p.write_text(json.dumps(obj), encoding="utf-8")
    return p


SAMPLE = {
    "name": "menu-walk",
    "steps": [
        {"key": "P", "note": "Play"},
        {"key": "return", "mode": "press", "wait_s": 2.0},
        {"key": "down", "mode": "down_up", "hold_s": 0.25, "wait_s": 1.5},
        {"key": "B"},
    ],
}


# --- key resolution -------------------------------------------------------

@pytest.mark.parametrize("key, wire, kind", [
    ("p", "P", "char"),
    ("P", "P", "char"),
    ("7", "7", "char"),
    ("return", "28", "scancode"),
    ("Return", "28", "scancode"),
    ("space", "57", "scancode"),
    ("down", "80", "scancode"),
    ("f1", "59", "scancode"),
    ("f10", "68", "scancode"),
    (28, "28", "scancode"),
    (10, "10", "scancode"),
    (127, "127", "scancode"),
])
def test_resolve_key_accepts(key, wire, kind):
    got_wire, _label, got_kind = probe.resolve_key(key)
    assert (got_wire, got_kind) == (wire, kind)


@pytest.mark.parametrize("key", [
    "escape",   # scancode 1 is a single digit: ambiguous with an ASCII char
    1, 5, 9,    # bare single-digit scancodes refused
    128, 0, -3,
    True,
    "",
    "no-such-key",
    "ab",
    "!",
    None,
    3.5,
])
def test_resolve_key_refuses(key):
    with pytest.raises(ValueError):
        probe.resolve_key(key)


def test_named_scancodes_match_hconsole_table():
    # Values from Hatari's shipped hconsole example-commands comment block.
    assert probe.NAMED_SCANCODES["tab"] == 15
    assert probe.NAMED_SCANCODES["return"] == 28
    assert probe.NAMED_SCANCODES["enter"] == 114
    assert probe.NAMED_SCANCODES["space"] == 57
    assert probe.NAMED_SCANCODES["delete"] == 83
    assert probe.NAMED_SCANCODES["backspace"] == 14
    assert probe.NAMED_SCANCODES["up"] == 72
    assert probe.NAMED_SCANCODES["down"] == 80
    assert probe.NAMED_SCANCODES["left"] == 75
    assert probe.NAMED_SCANCODES["right"] == 77


# --- spec validation ------------------------------------------------------

@pytest.mark.parametrize("obj", [
    {"steps": []},
    {"steps": "P"},
    {"steps": [{"mode": "press"}]},                    # no key
    {"steps": [{"key": "P", "mode": "tap"}]},          # bad mode
    {"steps": [{"key": "P", "wait_s": 61}]},           # too long
    {"steps": [{"key": "P", "wait_s": -1}]},
    {"steps": [{"key": "P", "wait_s": True}]},
    {"steps": [{"key": "P", "hold_s": 0.1}]},          # hold without down_up
    {"steps": [{"key": "P", "mode": "down_up", "hold_s": 3}]},
    {"steps": [{"key": "P", "bogus": 1}]},             # unknown field
    {"steps": [{"key": "P", "note": "x" * 201}]},
    {"steps": [{"key": "escape"}]},
    {"steps": [{"key": "P"}], "extra": 1},
    ["not", "an", "object"],
])
def test_spec_rejects(tmp_path, obj):
    spec = write_spec(tmp_path, obj)
    with pytest.raises(ValueError):
        probe.load_spec(spec)


def test_spec_step_limit(tmp_path):
    spec = write_spec(tmp_path, {"steps": [{"key": "P"}] * (probe.MAX_STEPS + 1)})
    with pytest.raises(ValueError):
        probe.load_spec(spec)


# --- generated FIFO lines and schedule -----------------------------------

def test_fifo_lines_exact(tmp_path, data_root, no_processes):
    spec = write_spec(tmp_path, SAMPLE)
    out = data_root / "work" / "walk"
    res = probe.generate(spec, str(out))
    assert res["executed"] is False and res["status"] == probe.STATUS
    fifo = (out / probe.FIFO_NAME).read_text(encoding="utf-8")
    assert fifo == (
        "hatari-event keypress P\n"
        "hatari-event keypress 28\n"
        "hatari-event keydown 80\n"
        "hatari-event keyup 80\n"
        "hatari-event keypress B\n"
    )
    assert res["command_count"] == 5


def test_schedule_delays_follow_steps(tmp_path, data_root, no_processes):
    spec = write_spec(tmp_path, SAMPLE)
    out = data_root / "w"
    probe.generate(spec, str(out))
    plan = json.loads((out / probe.PLAN_NAME).read_text(encoding="utf-8"))
    delays = [c["delay_before_s"] for c in plan["commands"]]
    # P: 0 before. Return: after P's default 1.0 wait. Down: after Return's 2.0
    # wait. KeyUp: hold 0.25. B: after down_up's 1.5 wait.
    assert delays == [0.0, 1.0, 2.0, 0.25, 1.5]
    assert plan["scheduled_min_duration_s"] == 4.75


def test_plan_claims_nothing(tmp_path, data_root, no_processes):
    spec = write_spec(tmp_path, SAMPLE)
    out = data_root / "w"
    probe.generate(spec, str(out))
    plan = json.loads((out / probe.PLAN_NAME).read_text(encoding="utf-8"))
    assert plan["status"] == "generated-not-executed"
    assert plan["claims"] == {"executed": False, "keys_reached_emulator": False, "runtime_success": False}
    assert plan["fifo_file"] == probe.FIFO_NAME
    assert plan["driver_requirements"] and plan["limits"]


def test_fifo_hash_recorded(tmp_path, data_root, no_processes):
    import hashlib
    spec = write_spec(tmp_path, SAMPLE)
    out = data_root / "w"
    probe.generate(spec, str(out))
    plan = json.loads((out / probe.PLAN_NAME).read_text(encoding="utf-8"))
    raw = (out / probe.FIFO_NAME).read_bytes()
    assert plan["fifo_lines_sha256"] == hashlib.sha256(raw).hexdigest()


# --- output location and overwrite rules ---------------------------------

def test_out_must_be_inside_data(tmp_path, data_root, no_processes):
    spec = write_spec(tmp_path, SAMPLE)
    outside = tmp_path / "elsewhere"
    with pytest.raises(ValueError):
        probe.generate(spec, str(outside))
    assert not outside.exists()


def test_out_cannot_be_data_root(tmp_path, data_root, no_processes):
    spec = write_spec(tmp_path, SAMPLE)
    with pytest.raises(ValueError):
        probe.generate(spec, str(data_root))


def test_refuses_existing_nonempty_dir(tmp_path, data_root, no_processes):
    spec = write_spec(tmp_path, SAMPLE)
    out = data_root / "w"
    out.mkdir()
    (out / "keep.txt").write_text("x", encoding="utf-8")
    with pytest.raises(ValueError):
        probe.generate(spec, str(out))
    assert (out / "keep.txt").read_text(encoding="utf-8") == "x"


def test_refuses_to_overwrite_artifact(tmp_path, data_root, no_processes):
    spec = write_spec(tmp_path, SAMPLE)
    out = data_root / "w"
    probe.generate(spec, str(out))
    with pytest.raises(ValueError):
        probe.generate(spec, str(out))


def test_invalid_spec_writes_nothing(tmp_path, data_root, no_processes):
    spec = write_spec(tmp_path, {"steps": [{"key": "escape"}]})
    out = data_root / "w"
    with pytest.raises(ValueError):
        probe.generate(spec, str(out))
    assert not out.exists()


# --- validation -----------------------------------------------------------

def _fresh(tmp_path, data_root):
    spec = write_spec(tmp_path, SAMPLE)
    out = data_root / "w"
    probe.generate(spec, str(out))
    return out


def test_validate_passes_fresh_artifact(tmp_path, data_root, no_processes):
    out = _fresh(tmp_path, data_root)
    res = probe.validate(out)
    assert res["valid"] is True
    assert res["executed"] is False
    assert all(c["ok"] for c in res["checks"])


def test_validate_detects_edited_fifo(tmp_path, data_root, no_processes):
    out = _fresh(tmp_path, data_root)
    fifo = out / probe.FIFO_NAME
    fifo.write_text(fifo.read_text(encoding="utf-8").replace("keypress P", "keypress Q"), encoding="utf-8")
    res = probe.validate(out)
    assert res["valid"] is False
    failed = {c["check"] for c in res["checks"] if not c["ok"]}
    assert "fifo-file-matches-steps" in failed


def test_validate_detects_claim_flipped(tmp_path, data_root, no_processes):
    out = _fresh(tmp_path, data_root)
    plan = json.loads((out / probe.PLAN_NAME).read_text(encoding="utf-8"))
    plan["claims"]["runtime_success"] = True
    (out / probe.PLAN_NAME).write_text(json.dumps(plan), encoding="utf-8")
    res = probe.validate(out)
    assert res["valid"] is False
    assert any(c["check"] == "claims-all-false" and not c["ok"] for c in res["checks"])


def test_validate_detects_edited_steps(tmp_path, data_root, no_processes):
    out = _fresh(tmp_path, data_root)
    plan = json.loads((out / probe.PLAN_NAME).read_text(encoding="utf-8"))
    plan["steps"][0]["key"] = "L"
    (out / probe.PLAN_NAME).write_text(json.dumps(plan), encoding="utf-8")
    res = probe.validate(out)
    assert res["valid"] is False


def test_validate_missing_plan(tmp_path, no_processes):
    res = probe.validate(tmp_path / "nothing")
    assert res["valid"] is False


def test_validate_unparseable_plan(tmp_path, no_processes):
    d = tmp_path / "bad"
    d.mkdir()
    (d / probe.PLAN_NAME).write_text("{not json", encoding="utf-8")
    res = probe.validate(d)
    assert res["valid"] is False


# --- binary probe ---------------------------------------------------------

SYNTH_BINARY = (
    b"\x00\x01garbage Hatari v2.3.1 banner\x00"
    b"- hatari-event <event to simulate>\n"
    b"- keypress <key>\n- keydown <key>\n- keyup <key>\n"
    b"<key> can be either a single ASCII character or an ST scancode\n"
    b"--cmd-fifo <path>\n--control-socket <path>\n"
    b"- hatari-shortcut <shortcut name>\n"
)


def test_probe_synthetic_binary_present(tmp_path, no_processes):
    b = tmp_path / "hatari"
    b.write_bytes(SYNTH_BINARY)
    res = probe.probe_binary(b)
    assert res["route_strings_present"] is True
    assert res["version_banner"] == "2.3.1"
    assert res["note"].startswith("static string check")


def test_probe_reports_missing_string(tmp_path, no_processes):
    b = tmp_path / "hatari"
    b.write_bytes(SYNTH_BINARY.replace(b"- keyup <key>\n", b""))
    res = probe.probe_binary(b)
    assert res["route_strings_present"] is False
    assert res["capabilities"]["- keyup <key>"] is False


def test_probe_rejects_directory(tmp_path, no_processes):
    with pytest.raises(ValueError):
        probe.probe_binary(tmp_path)


def test_probe_real_extracted_binary_if_present(no_processes):
    real = probe.REPO / "data" / "work" / "por-hatari-input-probe-deb" / "usr" / "bin" / "hatari"
    if not real.is_file():
        pytest.skip("no local Hatari extraction under data/work")
    res = probe.probe_binary(real)
    assert res["route_strings_present"] is True
    assert res["version_banner"] == "2.3.1"


# --- module-level guarantees ----------------------------------------------

def test_module_imports_no_process_or_fifo_api():
    src = Path(probe.__file__).read_text(encoding="utf-8")
    for banned in ("import subprocess", "from subprocess", "os.system", "os.startfile", "os.mkfifo", "os.popen"):
        assert banned not in src, banned


def test_keys_table_has_named_keys():
    table = probe.keys_table()
    assert table["named"]["return"] == 28
    assert "int_range" in table


def test_cli_validate_exit_codes(tmp_path, data_root, no_processes, capsys):
    out = _fresh(tmp_path, data_root)
    assert probe.main(["validate", "--dir", str(out)]) == 0
    (out / probe.FIFO_NAME).write_text("tampered\n", encoding="utf-8")
    assert probe.main(["validate", "--dir", str(out)]) == 1


def test_cli_generate_error_exit(tmp_path, data_root, no_processes, capsys):
    spec = write_spec(tmp_path, SAMPLE)
    assert probe.main(["generate", "--spec", str(spec), "--out", str(tmp_path / "nope")]) == 2
