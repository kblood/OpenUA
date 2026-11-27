"""Tests for tools/por_opcode_coverage.py (ECL opcode coverage table).

Synthetic fixtures only, built in the test under tmp_path (no retail data, no
processes). Block A (id 1) is in every ECL archive; block B (id 2) is in ECL1 only.
A small ledger is written to tmp_path. Hand counts are in the comments.

Real-data tests run only when OPENUA_POR_INSTALL names a Pool of Radiance install.
"""
from __future__ import annotations

import json
import os
import sys
from pathlib import Path

import pytest

TOOLS = str(Path(__file__).resolve().parents[1] / "tools")
sys.path.insert(0, TOOLS)
import por_ecl_opcode_census as oc  # noqa: E402
import por_opcode_coverage as cov  # noqa: E402

REAL_ENV = os.environ.get("OPENUA_POR_INSTALL")
needs_real = pytest.mark.skipif(not REAL_ENV, reason="OPENUA_POR_INSTALL not set")

AREAS = tuple(range(1, 9))


# --------------------------------------------------------------------------
# Synthetic DAX packer (literal-only RLE, as in the census tests)
# --------------------------------------------------------------------------


def rle_literal(raw: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def make_dax(blocks: list[tuple[int, bytes]]) -> bytes:
    toc = bytearray()
    data = bytearray()
    off = 0
    for bid, raw in blocks:
        comp = rle_literal(raw)
        toc.append(bid)
        toc += off.to_bytes(4, "little")
        toc += len(raw).to_bytes(2, "little")
        toc += len(comp).to_bytes(2, "little")
        data += comp
        off += len(comp)
    return len(toc).to_bytes(2, "little") + bytes(toc) + bytes(data)


HEADER = b"\x88\x13" + (b"\x01\x01\x00\x00" * 5)

# Block A, body 13 bytes, walks completely under both framings:
#   0D APPROACH | 03 00 05 00 01 COMPARE | 11 80 02 AA BB PRINT (inline string)
#   00 EXIT | 0D APPROACH
# 5 instructions, offsets 22, 23, 28, 33, 34; decoded 13 of 13 bytes.
BLOCK_A = HEADER + bytes([0x0D, 0x03, 0x00, 0x05, 0x00, 0x01, 0x11, 0x80, 0x02, 0xAA, 0xBB,
                          0x00, 0x0D])
A_BODY = 13

# Block B, body 11 bytes:
#   15 00 00 00 00 00 01 00 07   VERTICAL_MENU (count at operand 2 = 1)
#   13                            RETURN
#   41                            not in the opcode table
# conservative: stops at the menu (ambiguous-framing), no instructions, 11 uncovered.
# spec-menus:   15 (9 bytes) and 13, decoded 10 bytes; stops at 41 (unknown-opcode,
#               offset 32): 1 uncovered byte.
BLOCK_B = HEADER + bytes([0x15, 0x00, 0x00, 0x00, 0x00, 0x00, 0x01, 0x00, 0x07, 0x13, 0x41])
B_BODY = 11

# Ledger rows. 0x11 and 0x15 are observed (Evidence cites a run). 0x13 says
# 'observed' but has NO evidence, so under the rule it is NOT observed.
LEDGER = """# Synthetic ledger

## Opcode table

| Opcode | Decoder mnemonic | Count conservative | Count spec-menus | Blocks | Framing-dependent | Operand shape | Semantics | Evidence | Notes |
|---|---|---:|---:|---|---|---|---|---|---|
| 0x00 | EXIT | 1 | 1 | c:1 / s:1 | no | 0 fixed | unverified |  | synthetic |
| 0x03 | COMPARE | 1 | 1 | c:1 / s:1 | no | 2 fixed | unverified |  | synthetic |
| 0x0D | APPROACH | 2 | 2 | c:1 / s:1 | no | 0 fixed | unverified |  | synthetic |
| 0x11 | PRINT | 1 | 1 | c:1 / s:1 | no | 1 fixed | observed owning an on-screen string | `synthetic/run1` | synthetic |
| 0x13 | RETURN | 0 | 1 | c:0 / s:1 | no | 0 fixed | observed (no evidence cited) |  | synthetic |
| 0x15 | VERTICAL_MENU | 0 | 1 | c:0 / s:1 | yes | 3 fixed | observed owning on-screen strings | `synthetic/run2` | synthetic |
| 0x41 | (none) | 0 | 0 | | | | unverified | | not in the decoder table |

## Operand codes (not opcodes)

| Operand code | Role | Semantics | Evidence | Notes |
|---|---|---|---|---|
| 0x80 | inline string | observed | `synthetic/run1` | not an opcode row |
"""


def build_install(tmp: Path, overrides: dict | None = None) -> Path:
    """Eight archives. ECL1 = [A id 1, B id 2]; ECL2..8 = [A id 1]."""
    install = tmp / "install"
    install.mkdir(parents=True, exist_ok=True)
    per_area = {n: [(1, BLOCK_A)] for n in AREAS}
    per_area[1] = [(1, BLOCK_A), (2, BLOCK_B)]
    per_area.update(overrides or {})
    for n, blocks in per_area.items():
        (install / ("ECL%d.DAX" % n)).write_bytes(make_dax(blocks))
    return install


def write_ledger(tmp: Path, text: str = LEDGER) -> Path:
    p = tmp / "ledger.md"
    p.write_text(text, encoding="utf-8")
    return p


def run_main(argv: list[str]) -> int:
    return cov.main(argv)


def coverage(tmp: Path, install: Path, name: str = "run1", ledger: Path | None = None):
    out = tmp / "data" / name
    argv = ["--install", str(install), "--out", str(out)]
    if ledger is not None:
        argv += ["--ledger", str(ledger)]
    return run_main(argv), out


def load(out: Path) -> dict:
    return json.loads((out / "opcode-coverage.json").read_text(encoding="utf-8"))


@pytest.fixture
def res(tmp_path):
    install = build_install(tmp_path)
    rc, out = coverage(tmp_path, install, ledger=write_ledger(tmp_path))
    assert rc == 0
    return load(out)


def sc(res: dict, framing: str, key: str = "all") -> dict:
    return res["scopes"][framing][key]


def cls(s: dict) -> tuple:
    c = s["classes"]
    return (c["translated"], c["observed-not-translated"], c["unsupported"], c["unknown"])


# --------------------------------------------------------------------------
# Hand counts
# --------------------------------------------------------------------------


def test_block_a_classes_by_hand(res):
    # Block A: APPROACH, COMPARE, PRINT(string), EXIT, APPROACH.
    # PRINT with an inline string is translated; 0x11 is observed but the string is
    # emitted, so it is translated, not observed-not-translated. The rest are unsupported.
    s = sc(res, "spec-menus", "2")
    assert s["blocks_walked"] == 1
    assert s["instructions"] == 5
    assert cls(s) == (1, 0, 4, 0)
    assert s["opcodes"]["0x11"]["classes"]["translated"] == 1
    assert s["opcodes"]["0x0D"]["count"] == 2
    assert s["opcodes"]["0x0D"]["classes"]["unsupported"] == 2


def test_block_b_spec_menus_by_hand(res):
    # spec-menus area 1: block A (5 instructions) + block B (15 observed-not-translated,
    # 13 unsupported). Ledger 0x13 has no evidence, so RETURN is unsupported.
    s = sc(res, "spec-menus", "1")
    assert s["instructions"] == 7
    assert cls(s) == (1, 1, 5, 0)
    assert s["opcodes"]["0x15"]["classes"]["observed-not-translated"] == 1
    assert s["opcodes"]["0x13"]["classes"]["unsupported"] == 1


def test_block_b_conservative_stops_at_menu(res):
    s = sc(res, "conservative", "1")
    assert s["instructions"] == 5          # block A only
    assert s["stop_reasons"] == {"ambiguous-framing": 1, "end-of-block": 1}
    assert "0x15" not in s["opcodes"]


def test_uncovered_bytes_are_not_handled(res):
    # Block B under spec-menus: body 11, decoded 10, one uncovered byte (0x41 stop).
    s = sc(res, "spec-menus", "1")
    assert s["body_bytes"] == A_BODY + B_BODY
    assert s["decoded_bytes"] == A_BODY + 10
    assert s["uncovered_bytes"] == 1
    assert sum(s["classes"].values()) == s["instructions"]
    # Conservative: block B contributes 11 uncovered bytes and no instructions.
    c = sc(res, "conservative", "1")
    assert c["uncovered_bytes"] == 11


def test_overall_totals(res):
    # Eight blocks of A and one block of B; B only contributes in spec-menus.
    cons = sc(res, "conservative")
    spec = sc(res, "spec-menus")
    assert cons["blocks_walked"] == spec["blocks_walked"] == 9
    assert cons["instructions"] == 40
    assert cls(cons) == (8, 0, 32, 0)
    assert spec["instructions"] == 42
    assert cls(spec) == (8, 1, 33, 0)
    assert spec["stop_reasons"] == {"end-of-block": 8, "unknown-opcode": 1}
    assert spec["stop_opcodes"] == {"0x41": 1}
    assert cons["stop_reasons"] == {"end-of-block": 8, "ambiguous-framing": 1}


def test_unknown_class_is_structurally_zero(res):
    for f in cov.FRAMINGS:
        for key in ["all"] + [str(a) for a in AREAS]:
            assert sc(res, f, key)["classes"]["unknown"] == 0
    # The unknown byte is reported as a walk stop instead.
    assert "0x41" in sc(res, "spec-menus")["stop_opcodes"]


def test_percent_denominators_are_stated(res):
    s = sc(res, "spec-menus")
    assert s["class_share_of_instructions"]["translated"] == round(8 / 42, 6)
    assert s["covered_share_of_body_bytes"] == round((8 * A_BODY + 10) / (8 * A_BODY + B_BODY), 6)


# --------------------------------------------------------------------------
# Ledger rule
# --------------------------------------------------------------------------


def test_ledger_observed_needs_a_cited_run(tmp_path):
    led = cov.load_ledger(write_ledger(tmp_path))
    assert led["observed"] == [0x11, 0x15]
    assert 0x13 not in led["observed"]
    assert 0x00 not in led["observed"]


def test_ledger_mnemonic_mismatch_fails_check(tmp_path):
    bad = LEDGER.replace("| 0x03 | COMPARE |", "| 0x03 | SUBTRACT |")
    install = build_install(tmp_path)
    rc, out = coverage(tmp_path, install, ledger=write_ledger(tmp_path, bad))
    assert rc == 1
    checks = {c["id"]: c for c in load(out)["checks"]}
    assert checks["ledger-mnemonics"]["status"] == "fail"


def test_refuse_ledger_missing(tmp_path, capsys):
    install = build_install(tmp_path)
    rc, out = coverage(tmp_path, install, ledger=tmp_path / "nope.md")
    assert rc == 2
    assert not out.exists()


def test_refuse_ledger_without_opcode_table(tmp_path, capsys):
    install = build_install(tmp_path)
    rc, out = coverage(tmp_path, install, ledger=write_ledger(tmp_path, "# nothing\n"))
    assert rc == 2
    assert not out.exists()


# --------------------------------------------------------------------------
# Checks, outputs, determinism
# --------------------------------------------------------------------------


def test_all_checks_pass_on_fixture(res):
    assert res["checks_passed"] is True
    assert {c["id"] for c in res["checks"]} == {
        "block-class-sums", "converter-agreement", "translated-only-text-opcodes",
        "census-totals", "ledger-covers-walk", "ledger-mnemonics"}
    assert all(c["status"] == "pass" for c in res["checks"])


def test_failed_census_check_exits_1(tmp_path, monkeypatch):
    install = build_install(tmp_path)
    real = oc.build_census

    def skewed(install_path, areas=oc.AREAS):
        result, scopes = real(install_path, areas)
        result["framings"]["spec-menus"]["scopes"]["all"]["walk"]["instructions"] += 1
        return result, scopes

    monkeypatch.setattr(oc, "build_census", skewed)
    rc, out = coverage(tmp_path, install, ledger=write_ledger(tmp_path))
    assert rc == 1
    res = load(out)
    assert res["checks_passed"] is False
    failed = [c for c in res["checks"] if c["status"] == "fail"]
    assert [c["id"] for c in failed] == ["census-totals"]


def test_focus_sections_by_hand(res):
    m4 = res["focus"][0]
    assert m4["archive"] == "ECL2.DAX" and m4["block_id"] == 20
    assert m4["present"] is False          # the fixture has no block 20 in ECL2
    e1 = res["focus"][1]
    assert e1["present"] is False          # block 18 is absent from the fixture
    assert e1["frua_area"] == 5            # GEO1 block 18 -> area 5 (MODULE_TABLE)
    assert e1["blocks"] == []


def test_block_id_18_focus_when_present(tmp_path):
    install = build_install(tmp_path, overrides={1: [(18, BLOCK_A), (2, BLOCK_B)]})
    rc, out = coverage(tmp_path, install, ledger=write_ledger(tmp_path))
    assert rc == 0
    e1 = load(out)["focus"][1]
    assert e1["present"] is True
    assert [b["toc_index"] for b in e1["blocks"]] == [0]
    assert e1["framings"]["spec-menus"]["instructions"] == 5


def test_no_text_or_payload_in_outputs(res, tmp_path):
    def keys(o):
        if isinstance(o, dict):
            for k, v in o.items():
                yield k
                yield from keys(v)
        elif isinstance(o, list):
            for v in o:
                yield from keys(v)
    assert "text" not in set(keys(res))
    install = build_install(tmp_path)
    _rc, out = coverage(tmp_path, install, "payload", ledger=write_ledger(tmp_path))
    raw = (out / "opcode-coverage.md").read_bytes() + (out / "opcode-coverage.json").read_bytes()
    assert b"\xaa\xbb" not in raw


def test_status_lines_and_statement(tmp_path):
    install = build_install(tmp_path)
    _rc, out = coverage(tmp_path, install, ledger=write_ledger(tmp_path))
    md = (out / "opcode-coverage.md").read_text(encoding="utf-8")
    head = "\n".join(md.splitlines()[:8])
    assert "playable: false" in head
    assert "runtime_verified: false" in head
    assert "'translated' means only that the converter emits FRUA message text" in head
    assert "does NOT mean the behaviour matches the original game" in head
    doc = load(out)
    assert doc["playable"] is False and doc["runtime_verified"] is False


def test_outputs_are_deterministic(tmp_path):
    install = build_install(tmp_path)
    led = write_ledger(tmp_path)
    rc1, out1 = coverage(tmp_path, install, "run1", ledger=led)
    rc2, out2 = coverage(tmp_path, install, "run2", ledger=led)
    assert rc1 == rc2 == 0
    for name in ("opcode-coverage.json", "opcode-coverage.md"):
        assert (out1 / name).read_bytes() == (out2 / name).read_bytes()


def test_outputs_hold_no_absolute_paths(res, tmp_path):
    install = build_install(tmp_path)
    _rc, out = coverage(tmp_path, install, "paths", ledger=write_ledger(tmp_path))
    raw = (out / "opcode-coverage.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in raw


# --------------------------------------------------------------------------
# Refusals and read-only behaviour
# --------------------------------------------------------------------------


def test_refuse_output_outside_data(tmp_path, capsys):
    install = build_install(tmp_path)
    out = tmp_path / "cov"
    rc = run_main(["--install", str(install), "--out", str(out),
                   "--ledger", str(write_ledger(tmp_path))])
    assert rc == 2
    assert "data" in capsys.readouterr().err
    assert not out.exists()


def test_refuse_output_inside_install(tmp_path, capsys):
    install = build_install(tmp_path)
    rc = run_main(["--install", str(install), "--out", str(install / "data" / "x"),
                   "--ledger", str(write_ledger(tmp_path))])
    assert rc == 2
    assert not (install / "data").exists()


def test_refuse_non_empty_output(tmp_path, capsys):
    install = build_install(tmp_path)
    out = tmp_path / "data" / "busy"
    out.mkdir(parents=True)
    (out / "keep.txt").write_text("x", encoding="utf-8")
    rc = run_main(["--install", str(install), "--out", str(out),
                   "--ledger", str(write_ledger(tmp_path))])
    assert rc == 2
    assert (out / "keep.txt").exists()
    assert not (out / cov.OUT_JSON).exists()


def test_empty_existing_output_is_accepted(tmp_path):
    install = build_install(tmp_path)
    out = tmp_path / "data" / "empty"
    out.mkdir(parents=True)
    rc = run_main(["--install", str(install), "--out", str(out),
                   "--ledger", str(write_ledger(tmp_path))])
    assert rc == 0


def test_refuse_missing_archive(tmp_path, capsys):
    install = build_install(tmp_path)
    (install / "ECL5.DAX").unlink()
    rc, out = coverage(tmp_path, install, ledger=write_ledger(tmp_path))
    assert rc == 2
    assert not out.exists()


def test_refuse_bad_container(tmp_path, capsys):
    install = build_install(tmp_path)
    (install / "ECL3.DAX").write_bytes(b"\x00")
    rc, out = coverage(tmp_path, install, ledger=write_ledger(tmp_path))
    assert rc == 2
    assert not out.exists()


def test_refuse_missing_install(tmp_path, capsys):
    rc = run_main(["--install", str(tmp_path / "nope"), "--out", str(tmp_path / "data" / "x"),
                   "--ledger", str(write_ledger(tmp_path))])
    assert rc == 2


def test_install_is_never_written(tmp_path):
    install = build_install(tmp_path)
    before = sorted((p.name, p.stat().st_mtime_ns) for p in install.iterdir())
    coverage(tmp_path, install, ledger=write_ledger(tmp_path))
    assert sorted((p.name, p.stat().st_mtime_ns) for p in install.iterdir()) == before


# --------------------------------------------------------------------------
# Real install (skipped unless OPENUA_POR_INSTALL is set)
# --------------------------------------------------------------------------


@needs_real
def test_real_install_structure_and_checks(tmp_path):
    install = Path(REAL_ENV)
    rc, out = coverage(tmp_path, install, "real")
    assert rc == 0
    res = load(out)
    assert res["checks_passed"] is True
    assert res["playable"] is False
    assert [a["area"] for a in res["archives"]] == list(AREAS)
    for f in cov.FRAMINGS:
        assert sc(res, f)["instructions"] > 0
        for a in AREAS:
            assert sc(res, f, str(a))["blocks_walked"] > 0
    assert res["focus"][0]["present"] is True
    assert res["focus"][0]["block_id"] == 20
